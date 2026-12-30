"""
An Abode alarm Python library.
"""

import asyncio
import builtins
import json as json_module
import logging
import time
import uuid
from datetime import datetime, timedelta
from typing import Any

import aiohttp
from yarl import URL

from . import settings
from ._itertools import always_iterable
from .automation import Automation
from .devices import alarm as alarm
from .devices.base import Device, Unknown
from .event_controller import EventController
from .exceptions import AuthenticationException, Exception, RateLimitException
from .helpers import errors, urls

log = logging.getLogger(__name__)

# One poll reads the CMS settings back to back, so 1 s covers it (see #328).
CMS_SHARE_SECONDS = 1
# How far a poll's timer, or the gap between a poll's own reads, drifts (#337).
POLL_JITTER_SECONDS = 0.25


# Keys whose values must never appear in DEBUG logs. Compared case-insensitively
# against dict keys at every level of nested response bodies. See issue #49.
_REDACT_KEYS = frozenset(
    {
        "token",
        "access_token",
        "refresh_token",
        "id_token",
        "password",
        "cookie",
        "set-cookie",
        "email",
        "phone",
        "uuid",
        "mfa_code",
    }
)


def _redact(payload: Any) -> Any:
    """Return a copy of ``payload`` with secret-looking values masked.

    Walks dicts and lists recursively, masking values whose key matches
    ``_REDACT_KEYS`` (case-insensitive). Primitives are returned unchanged.
    The input is not mutated.
    """
    if isinstance(payload, dict):
        return {
            k: ("<redacted>" if k.lower() in _REDACT_KEYS else _redact(v))
            for k, v in payload.items()
        }
    if isinstance(payload, list):
        return [_redact(x) for x in payload]
    return payload


def _redact_text(raw: str) -> str:
    """Redact a raw response-body string before logging.

    If ``raw`` parses as JSON, apply :func:`_redact` and re-serialize so the
    log line stays readable. Otherwise, log a structural summary (length only)
    rather than the body itself — opaque bodies can still contain secrets.
    """
    try:
        return json_module.dumps(_redact(json_module.loads(raw)))
    except (ValueError, TypeError):
        return f"<non-json body len={len(raw) if raw is not None else 0}>"


class Everything:
    """A set that contains everything for membership testing."""

    def __contains__(self, item):
        return True


class ResponseWrapper:
    """Wrapper to provide response-like interface with cached body."""

    def __init__(self, response_data, status, headers_dict, auth_generation=None):
        """Initialize wrapper with response data extracted from context manager.

        Args:
            response_data: Cached response body (dict, str, or bytes)
            status: HTTP status code
            headers_dict: Response headers as dict
            auth_generation: Login the request was sent with
        """
        self.auth_generation = auth_generation
        self._body = response_data
        self._status = status
        self._headers = headers_dict

    @property
    def status(self):
        """Get response status code."""
        return self._status

    @property
    def headers(self):
        """Get response headers."""
        return self._headers

    @property
    def is_empty(self):
        """Whether the server sent no usable body (empty, or JSON null)."""
        return self._body is None

    async def json(self):
        """Return cached JSON body, or raise the Abode error if there is none."""
        if self.is_empty:
            raise Exception(errors.REQUEST)
        if isinstance(self._body, dict):
            return self._body
        if isinstance(self._body, str):
            return json_module.loads(self._body)
        # If body is already parsed, return as-is
        return self._body

    async def text(self):
        """Return cached text body."""
        if isinstance(self._body, str):
            return self._body
        if isinstance(self._body, dict):
            return json_module.dumps(self._body)
        return str(self._body)


# How long to hold off another login after one that did not help. Every login
# risks a "new device" email from Abode.
_LOGIN_COOLDOWN = 300


class _Unauthorized(AuthenticationException):
    """An API request rejected the credentials it actually used."""

    def __init__(self, message, generation, response):
        super().__init__((401, message))
        self.generation = generation
        self.response = response


class Client:
    """Client to an Abode system."""

    def __init__(
        self,
        username=None,
        password=None,
        auto_login=False,
        get_devices=False,
        get_automations=False,
        cookie_jar=None,
        cookie_store=None,
        retry_count=3,
    ):
        self._session = None
        self._token = None
        self._oauth_token = None
        self._panel = None
        self._user = None
        self._username = username
        self._password = password
        self._retry_count = max(0, retry_count)

        self._event_controller = EventController(self)

        self._default_alarm_mode = "away"

        self._devices = None
        self._automations = None

        self._cookies = {}
        self._cookie_jar = cookie_jar
        self._cookie_store = cookie_store
        self._cookie_save_lock = asyncio.Lock()

        # Connection diagnostics
        self._connection_status = "disconnected"
        self._last_error = None
        self._test_mode_supported = True
        self._cms_cache: dict[str, bool] | None = None
        self._cms_cache_time: datetime | None = None
        self._cms_fetch_started: datetime | None = None
        self._cms_lock: asyncio.Lock | None = None

        # Auth and session health tracking
        self._auth_count = 0  # Total authentications
        self._auth_generation = 0
        self._auth_failure = None
        self._expired_generations: set[int] = set()
        # 401 recoveries still in flight, by the login that was rejected
        self._recoveries: dict[int, set[asyncio.Future[None]]] = {}
        self._rejected_paths: dict[tuple[str, str], float] = {}
        self._empty_reply_cooldown = 0.0
        self._last_auth_time: datetime | None = None  # Last successful auth
        self._last_successful_request: datetime | None = (
            None  # Last successful API call
        )
        self._consecutive_failures = 0  # Track failures for session health
        self._session_recreate_count = 0  # Track session recreations
        self._session_created_time: datetime | None = None  # When session was created

        # Session swap synchronization (issue #3). All three are lazily
        # initialized in `_ensure_session_swap_primitives` because asyncio
        # primitives must be created on the running event loop.
        # - _session_swap_lock: serializes concurrent _recreate_session calls.
        # - _session_ready: cleared while a swap is in progress; new
        #   _send_request calls wait on it before incrementing inflight.
        # - _inflight_zero_event: set whenever _inflight_requests == 0 so
        #   _recreate_session can drain in-flight requests before closing.
        self._session_swap_lock: asyncio.Lock | None = None
        self._session_ready: asyncio.Event | None = None
        self._inflight_zero_event: asyncio.Event | None = None
        self._inflight_requests = 0
        # Bumped when a drain timeout forces the in-flight counter to be
        # reset out from under a hung request. Each request captures the
        # generation at registration; if the generation has moved by the
        # time the request's finally runs, its decrement is skipped (the
        # swap already accounted for it). Without this, a hung request
        # that eventually completes after a forced reset would decrement
        # an unrelated request's slot and falsely signal "no in flight."
        self._session_swap_generation = 0
        # Drain timeout: don't wait forever on a stuck request before
        # forcing the swap. Production aiohttp requests should complete
        # within the per-request 30 s timeout configured below.
        self._session_drain_timeout = 35.0

        # These will be initialized during async initialization
        self._initialized = False
        # Set by `cleanup()` to mark the client terminal so a stray request
        # can't undo cleanup by re-running `_async_initialize` (issue #14).
        self._closed = False
        self._auto_login = auto_login
        self._get_devices = get_devices
        self._get_automations = get_automations

    async def _async_initialize(self):
        """Initialize async session and perform initial login/device fetch."""
        if self._initialized:
            return

        # Create aiohttp session with cookies and timeout configuration
        timeout = aiohttp.ClientTimeout(total=30, connect=10, sock_read=10)
        cookie_jar = self._cookie_jar
        if cookie_jar is None:
            cookie_jar = (
                await self._cookie_store.async_load()
                if self._cookie_store is not None
                else aiohttp.CookieJar()
            )
        connector = aiohttp.TCPConnector(limit=10, limit_per_host=5)
        self._session = aiohttp.ClientSession(
            timeout=timeout, connector=connector, cookie_jar=cookie_jar
        )
        self._session_created_time = datetime.now()
        self._initialized = True

        if self._auto_login:
            await self.login()

        if self._get_devices:
            await self.get_devices()

        if self._get_automations:
            await self.get_automations()

    async def __aenter__(self):
        """Async context manager entry."""
        await self._async_initialize()
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Async context manager exit."""
        await self.cleanup()

    async def cleanup(self):
        """Clean up async resources, draining in-flight requests first.

        Reuses the same swap primitives as `_recreate_session` so HA
        shutdown / config-entry reload can't close the session out from
        under an in-flight `_send_request` (issue #14). After cleanup the
        client is terminal: `_closed` blocks new requests so a late caller
        can't silently allocate a fresh session.
        """
        self._ensure_session_swap_primitives()
        assert self._session_swap_lock is not None
        assert self._session_ready is not None
        assert self._inflight_zero_event is not None

        # Idempotent: a concurrent second caller queues on the swap lock,
        # observes `_closed=True` once the first cleanup releases the lock,
        # and returns. Both `await cleanup()` calls then resolve only after
        # the actual teardown has completed.
        async with self._session_swap_lock:
            if self._closed:
                return

            self._closed = True
            self._session_ready.clear()

            try:
                await asyncio.wait_for(
                    self._inflight_zero_event.wait(),
                    timeout=self._session_drain_timeout,
                )
            except TimeoutError:
                log.warning(
                    "Cleanup drain timed out after %.1fs (%d still in flight)"
                    " - closing session anyway",
                    self._session_drain_timeout,
                    self._inflight_requests,
                )
                # Same generation-bump + counter reset as `_recreate_session`
                # so a hung request's eventual finally clause skips its
                # decrement instead of zeroing an unrelated slot.
                self._session_swap_generation += 1
                self._inflight_requests = 0
                self._inflight_zero_event.set()

            if self._session:
                try:
                    await self._session.close()
                except builtins.Exception:
                    # `Exception` is shadowed by the abode-namespaced
                    # exception class imported at the top of this module,
                    # so we use `builtins.Exception` to actually catch
                    # aiohttp/asyncio/OSError errors and keep cleanup
                    # idempotent (the half-torn-down state from a raised
                    # close() would otherwise leave `_session` set even
                    # though `_closed` is True).
                    log.warning(
                        "Error closing session during cleanup", exc_info=True
                    )
                self._session = None

            self._initialized = False
            # Wake any caller still parked on `_session_ready.wait()` so it
            # observes `_closed` and raises rather than hanging forever.
            self._session_ready.set()

    async def login(self, username=None, password=None, mfa_code=None):
        """Explicit Abode login."""
        await self._async_initialize()

        self._token = None

        username = username or self._username
        password = password or self._password

        if not isinstance(username, str):
            raise AuthenticationException(errors.USERNAME)

        if not isinstance(password, str):
            raise AuthenticationException(errors.PASSWORD)

        cookie_jar = self._session.cookie_jar
        saved_uuid = cookie_jar.filter_cookies(URL(urls.BASE)).get("uuid")
        login_data = {
            "id": username,
            "password": password,
            "uuid": (
                saved_uuid.value if saved_uuid else self._cookies.get("uuid")
            ) or str(uuid.uuid1()),
        }

        if mfa_code is not None:
            login_data["mfa_code"] = mfa_code
            login_data["remember_me"] = 1

        async with self._session.post(
            f"{urls.BASE}{urls.LOGIN}", json=login_data
        ) as response:
            await AuthenticationException.raise_for(response)
            response_object = await response.json()

        saved_uuid = cookie_jar.filter_cookies(URL(urls.BASE)).get("uuid")
        self._cookies["uuid"] = saved_uuid.value if saved_uuid else login_data["uuid"]
        if not saved_uuid:
            cookie_jar.update_cookies({"uuid": self._cookies["uuid"]}, URL(urls.BASE))
        await self._save_cookies()

        # Check for multi-factor authentication
        if "mfa_type" in response_object:
            if response_object["mfa_type"] == "google_authenticator":
                raise AuthenticationException(errors.MFA_CODE_REQUIRED)

            raise AuthenticationException(errors.UNKNOWN_MFA_TYPE)

        async with self._session.get(
            f"{urls.BASE}{urls.OAUTH_TOKEN}"
        ) as oauth_response:
            await AuthenticationException.raise_for(oauth_response)
            oauth_response_object = await oauth_response.json()

        log.debug("Login URL: %s", urls.LOGIN)
        log.debug("Login Response: %s", _redact(response_object))

        self._token = response_object["token"]
        self._panel = response_object["panel"]
        self._user = response_object["user"]
        self._oauth_token = oauth_response_object["access_token"]

        await self._save_cookies()

        # Track authentication
        self._auth_count += 1
        self._auth_generation += 1
        self._auth_failure = None
        self._last_auth_time = datetime.now()
        self._consecutive_failures = 0

        log.info("Login successful (auth count: %d)", self._auth_count)
        self._set_connection_status("connected")

        # Sync cookies to SocketIO after successful login
        try:
            await self._sync_socketio_cookies()
        except Exception as exc:
            log.warning("Failed to sync cookies after login: %s", exc)

    async def _save_cookies(self):
        if self._cookie_store is None:
            return
        async with self._cookie_save_lock:
            try:
                await self._cookie_store.async_save(self._session.cookie_jar)
            except builtins.Exception:
                # Abode has already accepted the request at this point.
                log.warning("Could not save authentication cookies", exc_info=True)

    async def logout(self):
        """Explicit Abode logout."""
        if not self._token:
            return

        header_data = {"ABODE-API-KEY": self._token}

        self._token = None
        self._oauth_token = None
        self._panel = None
        self._user = None
        self._devices = None
        self._automations = None

        try:
            async with self._session.post(
                f"{urls.BASE}{urls.LOGOUT}", headers=header_data
            ) as response:
                await AuthenticationException.raise_for(response)
                log.debug("Logout URL: %s", urls.LOGOUT)
                log.debug("Logout Response: %s", _redact_text(await response.text()))
        except (aiohttp.ClientError, OSError) as exc:
            log.warning("Caught exception during logout: %s", exc)
            return

        log.info("Logout successful")
        self._set_connection_status("disconnected")

    def _ensure_session_swap_primitives(self) -> None:
        """Lazily create asyncio primitives bound to the running loop."""
        if self._session_swap_lock is None:
            self._session_swap_lock = asyncio.Lock()
        if self._session_ready is None:
            self._session_ready = asyncio.Event()
            self._session_ready.set()
        if self._inflight_zero_event is None:
            self._inflight_zero_event = asyncio.Event()
            if self._inflight_requests == 0:
                self._inflight_zero_event.set()

    async def _reauthenticate(self, generation):
        """Refresh rejected credentials once, sharing the result with waiters."""
        self._ensure_session_swap_primitives()
        assert self._session_swap_lock is not None
        assert self._session_ready is not None
        async with self._session_swap_lock:
            if self._closed:
                raise Exception(errors.REQUEST)
            if generation != self._auth_generation:
                if self._token:
                    return
                if self._auth_failure is not None:
                    raise self._auth_failure

            self._session_ready.clear()
            try:
                await self.login()
            except builtins.Exception as exc:
                self._token = None
                self._oauth_token = None
                self._auth_generation += 1
                self._auth_failure = exc
                raise
            else:
                self._auth_generation += 1
                self._auth_failure = None
            finally:
                self._session_ready.set()

    async def _recreate_session(self):
        """Recreate aiohttp session, draining in-flight requests first.

        Concurrent callers serialize on `_session_swap_lock` so two failure
        paths can't race two `login()` calls. New `_send_request` callers
        block on `_session_ready` while the swap is in progress, and the
        existing in-flight requests are drained via `_inflight_zero_event`
        before the old session is closed (see issue #3).
        """
        self._ensure_session_swap_primitives()
        assert self._session_swap_lock is not None
        assert self._session_ready is not None
        assert self._inflight_zero_event is not None

        async with self._session_swap_lock:
            # Don't resurrect a torn-down client. A late retry path
            # (e.g. `_handle_empty_response_and_retry`) could otherwise
            # allocate a fresh session after `cleanup()` has run, leaking
            # the new session and re-opening the shutdown race (issue #14).
            if self._closed:
                return

            log.info("Recreating aiohttp session due to connection issues")
            self._session_recreate_count += 1

            # Block new requests and wait for in-flight ones to finish.
            self._session_ready.clear()
            try:
                try:
                    await asyncio.wait_for(
                        self._inflight_zero_event.wait(),
                        timeout=self._session_drain_timeout,
                    )
                except TimeoutError:
                    log.warning(
                        "Session drain timed out after %.1fs (%d still in flight)"
                        " - proceeding with swap anyway",
                        self._session_drain_timeout,
                        self._inflight_requests,
                    )
                    # Bump the generation so the hung request's eventual
                    # finally clause won't decrement a slot it no longer
                    # owns, and clear the counter so a subsequent recreate
                    # doesn't wait on the orphaned in-flight slot.
                    self._session_swap_generation += 1
                    self._inflight_requests = 0
                    self._inflight_zero_event.set()

                cookie_jar = self._session.cookie_jar if self._session else None
                if self._session:
                    try:
                        await self._session.close()
                    except Exception as exc:
                        log.warning("Error closing old session: %s", exc)

                # Create fresh session
                timeout = aiohttp.ClientTimeout(total=30, connect=10, sock_read=10)
                connector = aiohttp.TCPConnector(limit=10, limit_per_host=5)
                self._session = aiohttp.ClientSession(
                    timeout=timeout, connector=connector, cookie_jar=cookie_jar
                )
                self._session_created_time = datetime.now()

                # Clear token to force fresh auth
                self._token = None
                self._oauth_token = None

                # Clear CMS cache to force fresh fetch after session recreation
                self._cms_cache = None
                self._cms_cache_time = None

                # `login()` calls `self._session.post/get` directly, not
                # `_send_request`, so it doesn't deadlock on the cleared
                # ready event.
                await self.login()

                # Reset failure counter on a successful recreate so the
                # threshold doesn't trip again on the very next failure.
                self._consecutive_failures = 0
            finally:
                # Always re-open the gate, even if login() raised, so that
                # callers waiting on _session_ready don't stall forever.
                self._session_ready.set()

            # Sync cookies to SocketIO if available
            try:
                await self._sync_socketio_cookies()
            except Exception as exc:
                log.warning(
                    "Failed to sync cookies after session recreation: %s", exc
                )

    async def _handle_empty_response_and_retry(
        self,
        url: str,
        context: str,
    ) -> dict | None:
        """Handle empty response by recreating session and retrying.

        When an endpoint returns an empty response, it indicates the session
        is stale. Recreate the session and retry the request with fresh auth.

        Args:
            url: The endpoint URL to retry
            context: Context string for logging (e.g., "security panel", "CMS")

        Returns:
            Parsed JSON response dict, or None if retry failed
        """
        log.warning(
            "Empty %s response detected - session likely stale, recreating session",
            context,
        )
        try:
            await self._recreate_session()
            retry_response = await self.send_request("get", url, raise_on_error=False)
            if retry_response:
                try:
                    return await retry_response.json()
                except Exception:
                    pass
        except Exception as exc:
            log.error(
                "Session recreation or %s fetch retry failed: %s", context, exc
            )
        return None

    async def refresh(self):
        """Do a full refresh of all devices and automations."""
        await self.get_devices(refresh=True)
        await self.get_automations(refresh=True)

    async def get_devices(self, refresh=False, generic_type=None):
        """Get all devices from Abode."""
        if refresh or self._devices is None:
            await self._load_devices()

        spec_types = (
            Everything() if generic_type is None else set(always_iterable(generic_type))
        )

        return [
            device
            for device in self._devices.values()
            if device.generic_type in spec_types
        ]

    async def _load_devices(self):
        if self._devices is None:
            self._devices = {}

        log.info("Updating all devices...")
        response = await self.send_request("get", urls.DEVICES)
        devices_data = await response.json()
        devices = always_iterable(devices_data)

        log.debug("Get Devices URL (get): %s", urls.DEVICES)
        log.debug("Get Devices Response: %s", _redact(devices_data))

        for device_doc in devices:
            await self._load_device(device_doc)

        # We will be treating the Abode panel itself as an armable device.
        panel_response = await self.send_request("get", urls.PANEL)
        panel_data = await panel_response.json()

        self._panel.update(panel_data)

        log.debug("Get Mode Panel URL (get): %s", urls.PANEL)
        log.debug("Get Mode Panel Response: %s", _redact(panel_data))

        alarm_device = self._devices.get(alarm.id(1))

        if alarm_device:
            alarm_device.update(self._panel)
        else:
            alarm_device = alarm.create_alarm(self._panel, self)
            self._devices[alarm_device.id] = alarm_device

    async def _load_device(self, doc):
        self._reuse_device(doc) or self._create_new_device(doc)

    def _reuse_device(self, doc):
        device = self._devices.get(doc["id"])

        if not device:
            return

        device.update(doc)
        return device

    def _create_new_device(self, doc):
        device = Device.new(doc, self)

        if isinstance(device, Unknown):
            log.debug("Skipping unknown device: %s", doc)
            return

        self._devices[device.id] = device

    def get_device(self, device_id, refresh=False):
        """Get a single device.

        Note: Devices must be loaded via await get_devices() before calling this method.
        """
        assert self._devices is not None, (
            "Devices not loaded. Call await get_devices() or await get_automations() first"
        )

        device = self._devices.get(device_id)

        if device and refresh:
            # Note: refresh would need to be async
            pass

        return device

    async def get_automations(self, refresh=False):
        """Get all automations."""
        if refresh or self._automations is None:
            await self._update_all()

        return list(self._automations.values())

    async def _update_all(self):
        if self._automations is None:
            # Set up the device libraries
            self._automations = {}

        log.info("Updating all automations...")
        resp = await self.send_request("get", urls.AUTOMATION, raise_on_error=False)
        if resp is None or resp.status == 404:
            log.info(
                "Automations endpoint unavailable (status=%s); treating as zero automations",
                getattr(resp, "status", "unknown"),
            )
            resp_data = []
        else:
            resp_data = [] if resp.is_empty else await resp.json()
        log.debug("Get Automations URL (get): %s", urls.AUTOMATION)
        log.debug("Get Automations Response: %s", _redact(resp_data))

        for state in always_iterable(resp_data):
            # Attempt to reuse an existing automation object
            automation = self._automations.get(str(state["id"]))

            # No existing automation, create a new one
            if automation:
                automation.update(state)
            else:
                automation = Automation(state, self)
                self._automations[automation.id] = automation

    def get_automation(self, automation_id):
        """Get a single automation."""
        if self._automations is None:
            # Note: Must be loaded async first
            return None

        automation = self._automations.get(str(automation_id))

        return automation

    def get_alarm(self, area="1", refresh=False):
        """Shortcut method to get the alarm device."""
        return self.get_device(alarm.id(area), refresh)

    def set_default_mode(self, default_mode):
        """Set the default mode when alarms are turned 'on'."""
        if default_mode.lower() not in ("away", "home"):
            raise Exception(errors.INVALID_DEFAULT_ALARM_MODE)

        self._default_alarm_mode = default_mode.lower()

    async def set_setting(self, name, value, area="1"):
        """Set an abode system setting to a given value."""
        setting = settings.Setting.load(name.lower(), value, area)
        return await self.send_request(
            method="put", path=setting.path, data=setting.data
        )

    async def acknowledge_timeline_event(self, timeline_id):
        """Acknowledge/verify a timeline alarm event."""
        return await self._process_timeline_event(
            timeline_id,
            urls.timeline_verify_alarm,
            "acknowledged",
        )

    async def dismiss_timeline_event(self, timeline_id):
        """Dismiss/ignore a timeline alarm event."""
        return await self._process_timeline_event(
            timeline_id,
            urls.timeline_ignore_alarm,
            "dismissed",
        )

    async def _process_timeline_event(self, timeline_id, url_func, action):
        """Process a timeline event (acknowledge or dismiss).

        Args:
            timeline_id: ID of the timeline event to process
            url_func: Function to generate the URL (e.g., urls.timeline_verify_alarm)
            action: Action description for logging ('acknowledged' or 'dismissed')

        Returns:
            True if successful, raises exception otherwise
        """
        if not timeline_id:
            raise Exception(errors.MISSING_TIMELINE_ID)

        timeline_id = str(timeline_id)
        url = url_func(timeline_id)

        response = await self._send_request("post", url, raise_on_error=False)

        if response is None:
            raise Exception(errors.REQUEST)

        log.debug("Timeline Event URL (post): %s", url)
        log.debug(
            "Timeline Event Response: %s", _redact_text(await response.text())
        )

        # Check if request was successful
        if response.status < 400:
            response_object = await response.json()

            if not all(key in response_object for key in ("code", "message", "tid")):
                raise Exception(errors.ACK_TIMELINE_RESPONSE)

            if str(response_object.get("tid")) != timeline_id:
                raise Exception(errors.ACK_TIMELINE_RESPONSE)

            log.info("Timeline event %s %s", timeline_id, action)
            return True

        # Handle error responses
        try:
            error_response = await response.json()
            error_code = error_response.get("errorCode")
            error_message = error_response.get("message", "Unknown error")

            if error_code == errors.TIMELINE_EVENT_ALREADY_PROCESSED:
                log.info(
                    "Timeline event %s already %s: %s",
                    timeline_id,
                    action,
                    error_message,
                )
                return True

            log.error(
                "Failed to %s timeline event %s (code %s): %s",
                action.rstrip("ed"),
                timeline_id,
                error_code,
                error_message,
            )
            raise Exception(errors.REQUEST)
        except (ValueError, KeyError):
            log.error(
                "Failed to %s timeline event %s: unexpected response format",
                action.rstrip("ed"),
                timeline_id,
            )
            raise Exception(errors.REQUEST)

    async def get_timeline_events(self, size=10):
        """Fetch recent timeline events.

        Args:
            size (int): Number of recent events to fetch (default 10)

        Returns:
            list: List of timeline event dictionaries
        """
        response = await self.send_request("get", f"{urls.TIMELINE}?size={size}")

        log.debug("Get Timeline Events URL (get): %s", urls.TIMELINE)

        timeline_events = [] if response.is_empty else await response.json()

        log.debug("Get Timeline Events Response: %s", _redact(timeline_events))

        if not isinstance(timeline_events, list):
            log.warning(
                "Unexpected timeline response format: %s", type(timeline_events)
            )
            return []

        log.info("Fetched %d recent timeline events", len(timeline_events))
        return timeline_events

    async def get_test_mode(
        self, ttl_seconds: int | None = 300, poll_interval: int | None = None
    ):
        """Get the current test mode status using unified CMS settings fetch.

        Uses get_cms_settings() to avoid code duplication and ensure consistent
        caching behavior across all CMS setting reads.
        """
        if not self._test_mode_supported:
            raise Exception(errors.REQUEST)

        try:
            cms_settings = await self.get_cms_settings(ttl_seconds, poll_interval)
            test_mode_active = cms_settings.get("testModeActive", False)
            log.info(
                "Test mode is currently: %s",
                "enabled" if test_mode_active else "disabled",
            )
            return bool(test_mode_active)
        except Exception:
            # If CMS settings unavailable, disable test mode support
            log.info("Test mode endpoint unavailable; disabling test mode support")
            self._test_mode_supported = False
            return False

    async def set_test_mode(self, enabled):
        """Set the test mode for the monitoring service.

        When enabled, any triggered alarms will not be dispatched to monitoring service.
        Test mode automatically turns off after 30 minutes.

        Args:
            enabled: Boolean, True to enable test mode, False to disable

        Returns:
            Dict with the updated CMS settings
        """
        if not isinstance(enabled, bool):
            raise Exception(errors.INVALID_TEST_MODE_VALUE)

        try:
            response_object = await self.set_cms_setting("testModeActive", enabled)
            log.info("Test mode set to: %s", "enabled" if enabled else "disabled")
            return response_object
        except Exception as err:
            # If the error is specifically about test mode, wrap it appropriately
            if "testModeActive" in str(err):
                raise Exception(errors.SET_TEST_MODE_RESPONSE)
            raise

    async def get_cms_settings(
        self, ttl_seconds: int | None = 300, poll_interval: int | None = None
    ):
        """Get all CMS settings from the panel.

        Returns a dictionary with all available CMS settings:
        - monitoringActive
        - testModeActive
        - sendMedia
        - dispatchWithoutVerification
        - dispatchPolice
        - dispatchFire
        - dispatchMedical

        poll_interval, in polling mode, measures the cache's age from the start
        of its fetch rather than the end, so a slow fetch does not delay the
        next one. A fetch that just ended is still shared, even if it outlasted
        the TTL, unless a new poll has begun since: it started about a whole
        poll interval ago and the read comes too long after it ended to belong
        to its poll (see #337). None means push mode.
        """
        # Lazily initialize a lock to dedupe concurrent fetches
        if self._cms_lock is None:
            self._cms_lock = asyncio.Lock()

        async with self._cms_lock:
            ttl = ttl_seconds or 300
            # Return cached CMS if fresh to avoid hammering Abode
            if self._cms_cache and self._cms_cache_time and self._cms_fetch_started:
                now = datetime.now()
                age = (now - self._cms_cache_time).total_seconds()
                just_fetched = age < CMS_SHARE_SECONDS
                if poll_interval:
                    since_end = age
                    age = (now - self._cms_fetch_started).total_seconds()
                    # HA gives no poll id. A poll's own reads arrive within
                    # ms of its fetch ending; the next poll about an interval
                    # after it started. Within the jitter of both it is
                    # ambiguous: share rather than refetch for every switch.
                    new_poll = (
                        since_end >= POLL_JITTER_SECONDS
                        and age >= poll_interval - POLL_JITTER_SECONDS
                    )
                    just_fetched = just_fetched and not new_poll
                if age < ttl or just_fetched:
                    log.debug("Using cached CMS settings (age=%.1fs)", age)
                    return self._cms_cache

            fetch_started = datetime.now()
            combined: dict[str, bool] = {}

            # Cached panel CMS values (may be incomplete)
            if isinstance(self._panel, dict):
                panel_cms = self._panel.get("attributes", {}).get("cms", {})
                panel_norm = self._normalize_cms_settings(panel_cms)
                log.debug("CMS settings (panel cache): %s", panel_norm)
                combined.update(panel_norm)

            # Primary: dedicated CMS settings endpoint
            cms_resp = await self._fetch_cms_settings()
            cms_norm = self._normalize_cms_settings(cms_resp)
            log.debug("CMS settings (cms/settings): %s", cms_norm)
            combined.update(cms_norm)

            # Secondary: SECURITY_PANEL endpoint (fallback)
            sec_panel = await self._fetch_cms_from_security_panel()
            if sec_panel:
                sec_norm = self._normalize_cms_settings(sec_panel)
                log.debug("CMS settings (security-panel): %s", sec_norm)
                for key, value in sec_norm.items():
                    combined.setdefault(key, value)

            log.info("CMS settings (combined): %s", combined)
            self._cms_cache = combined
            self._cms_fetch_started = fetch_started
            self._cms_cache_time = datetime.now()
            return combined

    async def _fetch_cms_from_security_panel(self):
        response = await self.send_request(
            "get", urls.SECURITY_PANEL, raise_on_error=False
        )
        if response is None or response.status == 404:
            log.debug(
                "CMS settings endpoint unavailable (status=%s)",
                getattr(response, "status", "unknown"),
            )
            return {}

        try:
            response_data = await response.json()
        except Exception as exc:
            raw_text = await response.text()
            log.warning(
                "Security panel response not JSON (status=%s): %s (exc=%s)",
                getattr(response, "status", "unknown"),
                raw_text[:100] if raw_text else "<empty>",
                exc,
            )

            # Empty response indicates stale session - recreate entire session
            if not raw_text or raw_text.strip() == "":
                result = await self._handle_empty_response_and_retry(
                    urls.SECURITY_PANEL, "security panel"
                )
                if result is not None:
                    return result

            return {}

        log.debug("Get CMS Settings URL (get): %s", urls.SECURITY_PANEL)
        log.debug("Get CMS Settings Response (parsed): %s", _redact(response_data))

        return response_data.get("attributes", {}).get("cms", {}) or {}

    async def _fetch_cms_settings(self):
        """Fetch CMS settings from dedicated endpoint."""
        response = await self.send_request(
            "get", urls.CMS_SETTINGS, raise_on_error=False
        )
        if response is None:
            log.warning("CMS settings endpoint returned no response object")
            return {}

        status = getattr(response, "status", "unknown")
        if status == 404:
            log.warning("CMS settings endpoint unavailable (status=404)")
            return {}

        # Attempt JSON, fall back to raw text for debugging
        try:
            response_data = await response.json()
        except Exception as exc:
            raw_text = await response.text()
            log.warning(
                "CMS settings response not JSON (status=%s): %s (exc=%s)",
                status,
                raw_text[:100] if raw_text else "<empty>",
                exc,
            )

            # Empty response indicates stale session - recreate entire session
            if not raw_text or raw_text.strip() == "":
                result = await self._handle_empty_response_and_retry(
                    urls.CMS_SETTINGS, "CMS"
                )
                if result is not None:
                    return result

            # A non-empty, non-JSON body used to fall through to the log line
            # below with `response_data` never assigned, raising
            # UnboundLocalError out of the whole CMS read. Bail out the same
            # way _fetch_cms_from_security_panel does.
            return {}

        log.debug("Get CMS Settings URL (get): %s", urls.CMS_SETTINGS)
        log.debug("Get CMS Settings Response (parsed): %s", _redact(response_data))
        return response_data if isinstance(response_data, dict) else {}

    @staticmethod
    def _normalize_cms_settings(raw):
        """Normalize CMS settings keys to camelCase booleans."""
        if not isinstance(raw, dict):
            return {}

        key_map = {
            "monitoringactive": "monitoringActive",
            "monitoring_active": "monitoringActive",
            "monitoringActive": "monitoringActive",
            "testmodeactive": "testModeActive",
            "test_mode_active": "testModeActive",
            "testModeActive": "testModeActive",
            "sendmedia": "sendMedia",
            "send_media": "sendMedia",
            "sendMedia": "sendMedia",
            "dispatchwithoutverification": "dispatchWithoutVerification",
            "dispatch_without_verification": "dispatchWithoutVerification",
            "dispatchWithoutVerification": "dispatchWithoutVerification",
            "dispatchpolice": "dispatchPolice",
            "dispatch_police": "dispatchPolice",
            "dispatchPolice": "dispatchPolice",
            "dispatchfire": "dispatchFire",
            "dispatch_fire": "dispatchFire",
            "dispatchFire": "dispatchFire",
            "dispatchmedical": "dispatchMedical",
            "dispatch_medical": "dispatchMedical",
            "dispatchMedical": "dispatchMedical",
        }

        normalized = {}
        for key, value in raw.items():
            norm_key = key_map.get(str(key))
            if not norm_key:
                continue
            normalized[norm_key] = bool(value)

        return normalized

    async def set_cms_setting(self, key, value):
        """Set a specific CMS setting.

        Args:
            key: The CMS setting key (e.g., 'monitoringActive', 'sendMedia')
            value: The value to set (typically boolean)

        Returns:
            Dict with all updated CMS settings from the API response
        """
        if not isinstance(value, bool):
            log.error("CMS setting value must be boolean, got %s", type(value))
            raise Exception(errors.REQUEST)

        log.debug("Set CMS Setting Request - key=%s, value=%s", key, value)
        response = await self.send_request("post", urls.CMS_SETTINGS, data={key: value})
        response_object = await response.json()

        log.debug("Set CMS Setting URL (post): %s", urls.CMS_SETTINGS)
        log.debug("Set CMS Setting Response (parsed): %s", _redact(response_object))

        response_object = response_object if isinstance(response_object, dict) else {}

        # Validate response contains the setting we just changed
        if key not in response_object:
            log.error("%s field missing from response: %s", key, response_object)
            raise Exception(errors.REQUEST)

        if response_object.get(key) != value:
            log.error(
                "Set %s failed - expected %s, got %s",
                key,
                value,
                response_object.get(key),
            )
            raise Exception(errors.REQUEST)

        log.info("CMS setting %s set to: %s", key, value)

        # Invalidate cache to ensure fresh data on next read
        self._cms_cache = None
        self._cms_cache_time = None

        return response_object

    async def send_request(
        self, method, path, headers=None, data=None, raise_on_error=True
    ):
        """Send requests to Abode with retry and exponential backoff.

        Args:
            method: HTTP method (get, post, etc.)
            path: API endpoint path
            headers: Optional HTTP headers
            data: Optional request data
            raise_on_error: Whether to raise on HTTP errors

        Returns:
            ResponseWrapper with response data

        Raises:
            Exception: If all retries are exhausted or authentication fails
        """
        max_attempts = self._retry_count + 1
        retry_delay = 1  # seconds (for generic network retries)

        for attempt in range(max_attempts):
            auth_generation = self._auth_generation
            try:
                return await self._send_request(
                    method, path, headers, data, raise_on_error=raise_on_error
                )
            except RateLimitException as exc:
                # Start rate-limit backoff at 30s (or Retry-After if provided)
                wait_seconds = max(30, exc.retry_after or 30)
                log.warning(
                    "Abode rate limit (429). Waiting %s seconds before retry %d/%d",
                    wait_seconds,
                    attempt + 1,
                    max_attempts,
                )
                self._set_connection_status("rate_limited", str(exc))
                # Final attempt: re-raise so the caller sees rate-limit state
                # rather than receiving a silent None.
                if attempt == max_attempts - 1:
                    raise
                await asyncio.sleep(wait_seconds)
                retry_delay = min(wait_seconds * 2, 300)
            except (TimeoutError, aiohttp.ClientError) as exc:
                # Track consecutive failures to detect session staleness
                self._consecutive_failures += 1
                log.info(
                    "Abode connection error (consecutive failures: %d): %s",
                    self._consecutive_failures,
                    exc,
                )

                # If 3+ consecutive failures, session likely stale - recreate it
                if self._consecutive_failures >= 3:
                    log.warning("Multiple consecutive failures - recreating session")
                    try:
                        await self._recreate_session()
                    except Exception as recreate_exc:
                        log.error("Session recreation failed: %s", recreate_exc)

                # Only retry on connection errors, not on auth errors
                if attempt == max_attempts - 1:
                    # Last attempt failed
                    log.error(
                        "Request failed after %d attempts: %s %s",
                        max_attempts,
                        method.upper(),
                        path,
                    )
                    raise

                # Attempt to relogin and retry
                log.warning(
                    "Request attempt %d/%d failed (%s), retrying in %d seconds: %s",
                    attempt + 1,
                    max_attempts,
                    type(exc).__name__,
                    retry_delay,
                    exc,
                )

                try:
                    # Wait before retry (with exponential backoff)
                    await asyncio.sleep(retry_delay)
                    # Reuse a refresh already performed by another request.
                    await self._reauthenticate(auth_generation)
                except Exception as login_exc:
                    log.error("Relogin attempt %d failed: %s", attempt + 1, login_exc)
                    if attempt == max_attempts - 1:
                        raise

                # Exponential backoff for next retry
                retry_delay = min(retry_delay * 2, 30)  # Max 30 seconds

        # Defensive: if the loop exits without returning or raising (should be
        # unreachable given the branches above), surface a clear error rather
        # than returning None and letting callers crash on attribute access.
        raise Exception(errors.REQUEST)

    async def _send_request(
        self, method, path, headers=None, data=None, raise_on_error=True
    ):
        recovery = asyncio.get_running_loop().create_future()
        rejected_generation = None

        def track(generation):
            nonlocal rejected_generation
            rejected_generation = generation
            self._recoveries.setdefault(generation, set()).add(recovery)

        try:
            return await self._send_request_with_recovery(
                method, path, headers, data, raise_on_error, track
            )
        finally:
            if rejected_generation is not None:
                pending = self._recoveries[rejected_generation]
                pending.discard(recovery)
                if not pending:
                    del self._recoveries[rejected_generation]
            recovery.cancel()

    async def _send_request_with_recovery(
        self, method, path, headers, data, raise_on_error, track_recovery
    ):
        key = (method, path)
        rejected_generation = None
        for attempt in range(2):
            try:
                response = await self._send_request_once(
                    method, path, headers, data, raise_on_error=raise_on_error
                )
            except _Unauthorized as exc:
                if attempt:
                    self._rejected_paths[key] = (
                        time.monotonic() + _LOGIN_COOLDOWN
                    )
                if attempt or self._rejected_paths.get(key, 0) > time.monotonic():
                    if raise_on_error:
                        raise AuthenticationException((401, exc.message)) from exc
                    return exc.response
                rejected_generation = exc.generation
                track_recovery(rejected_generation)
                await self._reauthenticate(exc.generation)
                continue

            self._rejected_paths.pop(key, None)
            if attempt:
                if self._is_unexpectedly_empty(method, response):
                    self._empty_reply_cooldown = time.monotonic() + _LOGIN_COOLDOWN
                elif rejected_generation is not None and 200 <= response.status < 400:
                    self._expired_generations.add(rejected_generation)
                return response
            if not await self._session_expired(method, path, response):
                return response
            await self._reauthenticate(response.auth_generation)

    @staticmethod
    def _is_unexpectedly_empty(method, response):
        return method != "head" and response.status == 200 and response.is_empty

    async def _session_expired(self, method, path, response):
        """Tell an expired session from an endpoint that replies with no body.

        Abode can answer an expired session with an empty 200. Some commands
        may do so on success, and replaying those would run them twice, so
        only a panel read that also fails counts as proof of expiry.
        """
        if not self._is_unexpectedly_empty(method, response):
            return False
        generation = response.auth_generation
        # Before the cooldown: a newer login exists, so resending needs none.
        if generation in self._expired_generations:
            return True
        if self._empty_reply_cooldown > time.monotonic():
            return False
        if path == urls.PANEL:
            self._expired_generations.add(generation)
            return True

        try:
            probe = await self._send_request_once("get", urls.PANEL)
            expired = probe.is_empty
            probed_generation = probe.auth_generation
        except _Unauthorized as exc:
            expired = True
            probed_generation = exc.generation
        except builtins.Exception as exc:
            log.debug("Could not check the session after an empty reply: %s", exc)
            return False

        if probed_generation == generation:
            if expired:
                self._expired_generations.add(generation)
            return expired
        # Another request logged in during the probe. Its retry is what proves
        # the old login had expired, so wait for that.
        while generation not in self._expired_generations and (
            pending := self._recoveries.get(generation)
        ):
            await asyncio.wait(pending, return_when=asyncio.FIRST_COMPLETED)
        if generation in self._expired_generations:
            return True
        log.warning(
            "%s %s got an empty reply while the login changed; it may not have run",
            method.upper(),
            path,
        )
        return False

    async def _send_request_once(
        self, method, path, headers=None, data=None, raise_on_error=True
    ):
        # Cleanup is terminal: don't let a late caller re-allocate a session
        # we just tore down (issue #14).
        if self._closed:
            raise Exception(errors.REQUEST)

        await self._async_initialize()

        # Block while a session swap is in progress and register this
        # request with the in-flight counter so `_recreate_session` can
        # drain (issue #3). asyncio is single-threaded so the counter
        # updates don't need a lock. The captured generation token is
        # checked in the finally clause so a forced drain-timeout reset
        # can't be undone by this request's eventual decrement.
        self._ensure_session_swap_primitives()
        assert self._session_ready is not None
        assert self._inflight_zero_event is not None
        auth_generation = self._auth_generation
        await self._session_ready.wait()
        # Cleanup may have run while we were parked on the gate; if so the
        # session is gone and we must raise instead of advancing.
        if self._closed:
            raise Exception(errors.REQUEST)
        if not self._token:
            await self._reauthenticate(auth_generation)
            await self._session_ready.wait()
            if self._closed:
                raise Exception(errors.REQUEST)
        auth_generation = self._auth_generation
        headers = dict(headers) if headers else {}
        headers["Authorization"] = (
            f"Bearer {self._oauth_token}" if self._oauth_token else ""
        )
        headers["ABODE-API-KEY"] = self._token
        my_swap_generation = self._session_swap_generation
        self._inflight_requests += 1
        self._inflight_zero_event.clear()

        try:
            url = f"{urls.BASE}{path}"
            log.debug("API Request - method=%s, path=%s, data=%s", method, url, data)

            async with getattr(self._session, method)(
                url, headers=headers, json=data
            ) as response:
                log.debug("API Response - status=%s", response.status)
                if "Set-Cookie" in response.headers:
                    await self._save_cookies()

                # Extract all data INSIDE the context manager before response is closed
                status = response.status
                headers_dict = dict(response.headers)

                if status < 400:
                    await AuthenticationException.raise_for(response)
                    # Extract body while response is still valid
                    try:
                        body = await response.json()
                    except aiohttp.ContentTypeError:
                        if await response.read():
                            raise
                        body = None
                    except Exception as exc:
                        # JSON parsing failure - check if it's an auth issue
                        raw_text = await response.text()
                        log.warning(
                            "Response JSON decode failed for %s %s (status=%s, text=%s): %s",
                            method.upper(),
                            path,
                            status,
                            raw_text[:100] if raw_text else "<empty>",
                            exc,
                        )

                        # Empty or minimal response often indicates expired auth
                        if not raw_text or len(raw_text.strip()) < 10:
                            log.error(
                                "Empty/minimal response detected - expired auth likely"
                            )
                            # Clear token and raise auth exception to trigger retry with re-login
                            self._token = None
                            self._oauth_token = None
                            raise AuthenticationException(
                                (
                                    status,
                                    "Empty response - authentication likely expired",
                                )
                            )

                        # Not an auth issue - return text as fallback
                        body = raw_text
                    # Return wrapper with extracted data (safe to use outside context)
                    self._set_connection_status("connected")
                    self._last_successful_request = datetime.now()
                    self._consecutive_failures = 0
                    return ResponseWrapper(body, status, headers_dict, auth_generation)

                if status == 429:
                    retry_after_header = response.headers.get("Retry-After")
                    retry_after = (
                        int(retry_after_header)
                        if retry_after_header and retry_after_header.isdigit()
                        else None
                    )
                    message = await AuthenticationException.best_message(response)
                    raise RateLimitException((status, message), retry_after)

                if status == 401:
                    body = await response.text()
                    message = body
                    if response.headers.get("Content-Type") == "application/json":
                        try:
                            payload = json_module.loads(body)
                        except ValueError:
                            payload = None
                        message = (
                            payload.get("message", "Authentication rejected")
                            if isinstance(payload, dict)
                            else "Authentication rejected"
                        )
                    raise _Unauthorized(
                        message,
                        auth_generation,
                        ResponseWrapper(body, status, headers_dict),
                    )

                if not raise_on_error:
                    # For error responses, avoid JSON parsing failures on HTML bodies
                    body = await response.text()
                    return ResponseWrapper(body, status, headers_dict)

                # status >= 400 (non-429) with raise_on_error=True: raise a
                # typed exception carrying the status and message.
                message = await AuthenticationException.best_message(response)
                raise AuthenticationException((status, message))
        except aiohttp.ClientError as exc:
            log.info("Abode connection error: %s", exc)
            if not raise_on_error:
                status = getattr(exc, "status", 0) or 0
                return ResponseWrapper(str(exc), status, {})
        finally:
            # Drop in-flight registration so a pending _recreate_session can
            # observe the drain. Skip the decrement if our slot was already
            # reset by a drain timeout (generation moved) — otherwise we'd
            # falsely zero the counter while another request is in flight
            # against a freshly swapped session.
            if my_swap_generation == self._session_swap_generation:
                self._inflight_requests -= 1
                if self._inflight_requests <= 0:
                    self._inflight_requests = 0
                    self._inflight_zero_event.set()

        raise Exception(errors.REQUEST)

    @property
    def default_mode(self):
        """Get the default mode."""
        return self._default_alarm_mode

    @property
    def events(self):
        """Get the event controller."""
        return self._event_controller

    @property
    def uuid(self):
        """Get the UUID."""
        return self._cookies.get("uuid", "")

    @property
    def connection_status(self) -> str:
        """Get connection status for diagnostics."""
        return self._connection_status

    @property
    def last_error(self) -> str | None:
        """Get last connection error message."""
        return self._last_error

    @property
    def test_mode_supported(self) -> bool:
        """Return whether test mode endpoints are available."""
        return self._test_mode_supported

    def _set_connection_status(self, status: str, error: str | None = None) -> None:
        """Update connection status and last error."""
        self._connection_status = status
        self._last_error = error

    async def _get_session(self):
        """Get the session after ensuring login."""
        await self.send_request("get", urls.PANEL)
        return self._session

    async def _sync_socketio_cookies(self):
        """Sync cookies from main session to SocketIO."""
        if not self._session or not hasattr(self._session, "cookie_jar"):
            log.debug("No session or cookie jar available for sync")
            return

        try:
            cookie_str = ""
            cookies = self._session.cookie_jar.filter_cookies(urls.BASE)
            cookie_str = "; ".join(
                f"{name}={morsel.value}" for name, morsel in cookies.items()
            )

            if (
                cookie_str
                and self._event_controller
                and hasattr(self._event_controller, "_socketio")
            ):
                log.info("Syncing cookies to SocketIO (%d chars)", len(cookie_str))
                # Update SocketIO with fresh cookies
                self._event_controller._socketio.set_cookie(cookie_str)
            else:
                log.debug("No cookies to sync to SocketIO or SocketIO not available")
        except Exception as exc:
            log.warning("Failed to sync cookies to SocketIO: %s", exc)

    @property
    def connection_diagnostics(self):
        """Get connection health diagnostics."""
        session_age = None
        if self._session_created_time:
            session_age = int(
                (datetime.now() - self._session_created_time).total_seconds()
            )

        return {
            "connection_status": self._connection_status,
            "authenticated": bool(self._token or self._oauth_token),
            "auth_count": self._auth_count,
            "last_auth_time": self._last_auth_time.isoformat()
            if self._last_auth_time
            else None,
            "last_successful_request": self._last_successful_request.isoformat()
            if self._last_successful_request
            else None,
            "consecutive_failures": self._consecutive_failures,
            "session_recreate_count": self._session_recreate_count,
            "session_age_seconds": session_age,
            "socketio_connected": self._event_controller._socketio_connected
            if self._event_controller
            else False,
        }
