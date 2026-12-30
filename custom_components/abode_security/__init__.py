"""Support for the Abode Security System."""

from __future__ import annotations

import asyncio
import hashlib
from functools import partial
from pathlib import Path
from typing import TYPE_CHECKING, Any

import aiohttp
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import (
    ATTR_DATE,
    ATTR_DEVICE_ID,
    ATTR_TIME,
    CONF_PASSWORD,
    CONF_USERNAME,
    EVENT_HOMEASSISTANT_STOP,
    Platform,
)
from homeassistant.core import Event, HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed, ConfigEntryNotReady
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.storage import Store
from homeassistant.helpers.typing import ConfigType

from .const import (
    CONF_POLLING,
    DATA_FRONTEND_LOCK,
    DATA_FRONTEND_REGISTERED,
    DOMAIN,
    LOGGER,
    STORAGE_VERSION_SCHEDULES,
)
from .helpers import normalize_username, setup_options
from .registry_migration import async_migrate_registry
from .services import setup_services
from .shared_runtime import (
    DATA_SHARED,
    SharedRuntime,
    _async_teardown_step,
    _teardown_step,
    async_acquire_shared,
    async_release_shared,
)

if TYPE_CHECKING:
    from .models import AbodeSystem

ATTR_DEVICE_NAME = "device_name"
ATTR_DEVICE_TYPE = "device_type"
ATTR_EVENT_CODE = "event_code"
ATTR_EVENT_NAME = "event_name"
ATTR_EVENT_TYPE = "event_type"
ATTR_EVENT_UTC = "event_utc"
ATTR_USER_NAME = "user_name"
ATTR_APP_TYPE = "app_type"
ATTR_EVENT_BY = "event_by"

CONFIG_SCHEMA = cv.removed(DOMAIN, raise_if_present=False)

PANEL_BUNDLE = Path(__file__).parent / "www" / "abode-security-panel.js"


async def _enable_abode_entities(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Enable all Abode entities that were created disabled by device."""
    from homeassistant.helpers import entity_registry as er

    entity_registry = er.async_get(hass)

    # Find all Abode entities and enable them if disabled by device
    updated_count = 0
    for entity in entity_registry.entities.values():
        if (
            entity.config_entry_id == entry.entry_id
            and entity.platform == DOMAIN
            and entity.disabled_by == er.RegistryEntryDisabler.DEVICE
        ):
            LOGGER.debug("Enabling entity: %s", entity.entity_id)
            entity_registry.async_update_entity(entity.entity_id, disabled_by=None)
            updated_count += 1

    if updated_count > 0:
        LOGGER.info(
            "Enabled %d Abode entities that were disabled by device", updated_count
        )


PLATFORMS = [
    Platform.ALARM_CONTROL_PANEL,
    Platform.BINARY_SENSOR,
    Platform.CAMERA,
    Platform.COVER,
    Platform.LIGHT,
    Platform.LOCK,
    Platform.SENSOR,
    Platform.SWITCH,
]


async def _async_register_frontend(hass: HomeAssistant) -> None:
    """Register the sidebar panel and its static route once per process.

    Runs from entry setup rather than async_setup because the manifest declares
    no dependency on http/frontend. The panel is never removed on unload.
    """
    # HA sets up a domain's entries concurrently; the static step awaits, so
    # without the lock two accounts could both pass its check.
    async with hass.data.setdefault(DATA_FRONTEND_LOCK, asyncio.Lock()):
        await _async_register_frontend_steps(hass)


async def _async_register_frontend_steps(hass: HomeAssistant) -> None:
    """Run each registration step that has not succeeded yet."""
    # Each step is tracked on its own: HA re-adds a static route on every call,
    # so a retry after a panel failure must not register the route twice.
    done: set[str] = hass.data.setdefault(DATA_FRONTEND_REGISTERED, set())
    panel_url = "/abode_security_panel"

    # Note: This may fail in test environments where http/frontend aren't available
    try:
        if "static" not in done:
            from homeassistant.components.http.server import StaticPathConfig

            await hass.http.async_register_static_paths(
                [
                    StaticPathConfig(
                        url_path=panel_url,
                        path=str(PANEL_BUNDLE.parent),
                        cache_headers=False,  # Disable caching during development
                    )
                ]
            )
            done.add("static")

        if "panel" not in done:
            # Local import: tests patch it at its source module.
            from homeassistant.components.frontend import (
                async_register_built_in_panel,
            )

            # HA serves the bundle without Cache-Control, so browsers may reuse
            # an old copy after an update unless its URL changes too.
            bundle = await hass.async_add_executor_job(PANEL_BUNDLE.read_bytes)
            version = hashlib.sha256(bundle).hexdigest()[:12]
            async_register_built_in_panel(
                hass,
                "custom",
                sidebar_title="Abode",
                sidebar_icon="mdi:shield-home",
                frontend_url_path="abode_security",
                config={
                    "_panel_custom": {
                        "name": "abode-configuration-panel",
                        "module_url": f"{panel_url}/{PANEL_BUNDLE.name}?v={version}",
                    }
                },
                require_admin=False,
            )
            done.add("panel")
            LOGGER.debug("Registered Abode frontend panel")
    except Exception as ex:
        # Panel registration is optional - don't fail setup if it fails
        LOGGER.warning("Could not register frontend panel: %s", ex)


async def async_setup(hass: HomeAssistant, _config: ConfigType) -> bool:
    """Set up the Abode component."""
    from .websocket_api import async_register_websocket_commands

    setup_services(hass)
    async_register_websocket_commands(hass)
    return True


def _unclaimed_unique_id(hass: HomeAssistant, entry: ConfigEntry) -> str | None:
    """Return the normalised username, or None if another entry holds it."""
    unique_id = normalize_username(entry.data[CONF_USERNAME])
    if any(
        other.unique_id == unique_id
        for other in hass.config_entries.async_entries(DOMAIN)
        if other.entry_id != entry.entry_id
    ):
        LOGGER.warning(
            "Another Abode entry already uses %s; leaving the unique id of %s as "
            "it is. Remove one of the two entries for this account",
            unique_id,
            entry.title,
        )
        return None
    return unique_id


async def async_migrate_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Normalise the unique_id; entry.data, which keys the cookie file, keeps it."""
    if entry.version == 1 and entry.minor_version < 2:
        if (unique_id := _unclaimed_unique_id(hass, entry)) is not None:
            hass.config_entries.async_update_entry(entry, unique_id=unique_id)
        hass.config_entries.async_update_entry(entry, minor_version=2)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up Abode integration from a config entry."""
    LOGGER.info(
        "Starting Abode integration setup for user: %s",
        entry.data.get(CONF_USERNAME, "unknown"),
    )

    # Import using relative imports (proper pattern for production code)
    from .abode.client import Client as Abode
    from .abode.exceptions import (
        AuthenticationException as AbodeAuthenticationException,
    )
    from .abode.exceptions import Exception as AbodeException
    from .abode.exceptions import (
        RateLimitException as AbodeRateLimitException,
    )
    from .cookie_store import CookieStore
    from .models import AbodeSystem  # Avoid circular import

    username = entry.data[CONF_USERNAME]
    password = entry.data[CONF_PASSWORD]
    options = setup_options(entry.options, entry.data)
    polling = entry.data[CONF_POLLING] or not options.enable_events

    # async_migrate_entry fills a free id in; what still reaches this clashed,
    # and the warning repeats each start until one of the entries is removed.
    if (
        entry.unique_id is None
        and (unique_id := _unclaimed_unique_id(hass, entry)) is not None
    ):
        hass.config_entries.async_update_entry(entry, unique_id=unique_id)

    abode_client = None
    try:
        # Create client with native async support
        abode_client = Abode(
            username,
            password,
            False,
            False,
            False,
            cookie_store=CookieStore(hass, username),
            retry_count=options.retry_count,
        )

        # Initialize async session and perform login + device/automation fetch
        await abode_client._async_initialize()
        if not abode_client._token:
            await abode_client.login()
        if not abode_client._devices:
            await abode_client.get_devices()
        if not abode_client._automations:
            await abode_client.get_automations()

    except AbodeRateLimitException as ex:
        if abode_client:
            await abode_client.cleanup()
        cooldown = max(ex.retry_after or 30, 30)
        LOGGER.warning(
            "Abode rate limited during setup: %s. Waiting %s seconds before retry.",
            ex,
            cooldown,
        )
        await asyncio.sleep(cooldown)
        raise ConfigEntryNotReady(
            "Rate limited by Abode; will retry configuration later"
        ) from ex

    except AbodeAuthenticationException as ex:
        if abode_client:
            await abode_client.cleanup()
        raise ConfigEntryAuthFailed(f"Invalid credentials: {ex}") from ex

    except (AbodeException, aiohttp.ClientError) as ex:
        if abode_client:
            await abode_client.cleanup()
        raise ConfigEntryNotReady(f"Unable to connect to Abode: {ex}") from ex

    except Exception as ex:
        if abode_client:
            await abode_client.cleanup()
        LOGGER.error("Unexpected error during Abode setup: %s", ex, exc_info=True)
        raise

    abode_system = AbodeSystem(
        abode_client,
        polling,
        polling_interval=options.polling_interval,
        enable_events=options.enable_events,
        retry_count=options.retry_count,
    )
    entry.runtime_data = abode_system

    # Set the Home Assistant event loop for thread-safe callback execution
    # This allows SocketIO callbacks to properly schedule entity updates
    loop = asyncio.get_event_loop()
    abode_client.events.set_event_loop(loop)

    shared = await async_acquire_shared(hass, entry)
    forwarding_started = False
    try:
        if abode_client.get_alarm() is None:
            # Every per-panel id is keyed by the panel MAC; with no panel
            # there is nothing safe to register under.
            raise ConfigEntryNotReady("Abode returned no alarm panel")
        await _async_build_schedule_stack(hass, entry, abode_system, shared)
        # Before the platforms: they would register the new ids next to the
        # old entries instead of taking them over.
        await async_migrate_registry(
            hass,
            entry,
            abode_system.panel_mac,
            {a.id for a in await abode_client.get_automations()},
        )
        forwarding_started = True
        await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
        await _async_finish_entry_setup(hass, entry, shared)
    except BaseException:
        # HA never calls async_unload_entry for an entry whose setup raised, so
        # without this a retry loop leaks a client session and pins the shared
        # runtime.  Platforms go first so no entity is left on a dead client.
        # Dropping runtime_data makes a later async_remove_entry a no-op.
        if forwarding_started:
            await _async_teardown_step(
                "platform unload",
                hass.config_entries.async_unload_platforms(entry, PLATFORMS),
            )
        await _async_teardown_runtime(hass, abode_system, entry.entry_id)
        del entry.runtime_data
        raise
    return True


async def _async_finish_entry_setup(
    hass: HomeAssistant, entry: ConfigEntry, shared: SharedRuntime
) -> None:
    """Audit actions, enable entities, and wire events and the panel."""
    # Flag any stored action wired to an alarm Abode won't let us trigger, so
    # it surfaces as a repair issue now rather than as a silent failure during
    # the incident the action was meant to escalate. Must run *after* the
    # platforms are forwarded: the audit resolves alarm switches through the
    # entity registry, and on a first setup (or after a registry purge) it
    # would otherwise find nothing and clear a valid issue.
    shared.action_manager.async_audit_alarm_targets()

    # Enable all Abode entities that were created
    await _enable_abode_entities(hass, entry)

    await async_setup_hass_events(hass, entry)
    # setup_abode_events is synchronous - just call it directly
    setup_abode_events(hass, entry)

    await _async_register_frontend(hass)


async def _async_build_schedule_stack(
    hass: HomeAssistant,
    entry: ConfigEntry,
    abode_system: AbodeSystem,
    shared: SharedRuntime,
) -> None:
    """Build and start the account's schedule manager and its clocks."""
    from .scheduling.clock import HAClock
    from .scheduling.manager import ScheduleManager
    from .scheduling.mode_changer import HAModeChanger
    from .scheduling.scheduler import HAScheduleClock
    from .scheduling.store import SchedulesStore

    abode_system.clock = HAClock(hass)
    abode_system.schedule_clock = HAScheduleClock(hass)
    abode_system.mode_changer = HAModeChanger(hass, entry.entry_id)

    schedule_store = SchedulesStore(hass, entry.entry_id, shared.migrations)
    schedule_manager = ScheduleManager(
        hass,
        schedule_store,
        abode_system.clock,
        abode_system.schedule_clock,
        abode_system.mode_changer,
        entry_id=entry.entry_id,
    )
    abode_system.schedule_manager = schedule_manager
    await schedule_manager.async_setup()


async def _async_teardown_runtime(
    hass: HomeAssistant, abode_system: AbodeSystem | None, entry_id: str
) -> None:
    """Close the Abode session and release the entry's shared-runtime reference.

    Idempotent: every step is guarded and ``abode_system`` may be ``None``, so
    running this against an entry that is already torn down is a no-op.  The
    caller resolves the runtime, which keeps the unload path strict — only
    async_remove_entry has a legitimate reason to pass ``None``.

    Every step runs through :func:`_async_teardown_step`, so one failing call
    cannot strand the rest.  Cancellation still propagates: ``CancelledError``
    is a BaseException and is not caught there.
    """
    # Quiesce the schedule manager before the Abode session is torn down.  An
    # in-flight arm/disarm would otherwise spend the rest of its retry window
    # issuing panel commands against a logged-out session, and a failure that
    # resolved in that window would still fire schedule_failed and raise the
    # repair issue (#201).  Cleared first so a second teardown skips it.
    if abode_system is not None and (schedule_mgr := abode_system.schedule_manager):
        abode_system.schedule_manager = None
        await _async_teardown_step(
            "schedule manager shutdown", schedule_mgr.async_shutdown()
        )

    if abode_system is not None:
        await _async_teardown_step(
            "event stream stop", abode_system.abode.events.stop()
        )
        # logout() only swallows ClientError/OSError, so a 4xx — a 429 from a
        # rate-limiting API being the realistic one — raises straight through.
        await _async_teardown_step("session logout", abode_system.abode.logout())
        await _async_teardown_step("client cleanup", abode_system.abode.cleanup())

        if abode_system.logout_listener is not None:
            _teardown_step("logout listener unsubscribe", abode_system.logout_listener)

    await async_release_shared(hass, entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if not unload_ok:
        # HA marks the entry FAILED_UNLOAD and leaves whatever platforms did not
        # unload holding live entities.  Tearing the session down here would
        # leave those entities pointing at a logged-out client with no SocketIO
        # stream feeding them, which is worse than staying up (#206).  The state
        # is terminal — async_unload short-circuits on it, so this function is
        # never re-entered for this entry; async_remove_entry does the cleanup
        # if the user removes the integration instead of restarting HA.
        LOGGER.warning(
            "Platform unload failed; leaving the Abode session and runtime in "
            "place so the entities still loaded keep working. Restart Home "
            "Assistant to complete the unload"
        )
        return False

    abode_system: AbodeSystem = entry.runtime_data
    await _async_teardown_runtime(hass, abode_system, entry.entry_id)
    return True


async def async_remove_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Tear down a failed unload's leftovers, delete the schedules, drop targets.

    FAILED_UNLOAD is not recoverable, so async_unload_entry is never called
    again for the entry and removal is its only exit short of a restart.  The
    entities go with the entry at that point, so the runtime that #206 keeps
    alive for them must not outlive it — otherwise a remove-then-re-add without
    a restart would leave a second schedule manager, action coordinator and
    SocketIO stream running alongside the new ones.

    runtime_data is absent when the entry unloaded cleanly before removal (HA
    deletes it on the success branch) and when setup failed (the failed-setup
    branch tears down and deletes it), which makes this a no-op.
    """
    await _async_teardown_runtime(
        hass, getattr(entry, "runtime_data", None), entry.entry_id
    )
    from .cookie_store import CookieStore

    await CookieStore(hass, entry.data[CONF_USERNAME]).async_remove()
    # Only this account's file; the legacy shared file is never touched.
    from .scheduling.repair import async_clear_corrupt_issue
    from .scheduling.store import schedules_storage_key

    schedules: Store[Any] = Store(
        hass, STORAGE_VERSION_SCHEDULES, schedules_storage_key(entry.entry_id)
    )
    await _async_teardown_step("schedules store removal", schedules.async_remove())
    # No later load of this entry's store would ever clear it.
    async_clear_corrupt_issue(hass, entry.entry_id)
    await _async_teardown_step(
        "action targets removal", _async_drop_action_targets(hass, entry.entry_id)
    )


async def _async_drop_action_targets(hass: HomeAssistant, entry_id: str) -> None:
    """Drop the account's targets, with or without the shared runtime."""
    if (shared := hass.data.get(DATA_SHARED)) is not None:
        await shared.action_manager.async_drop_entry_targets(entry_id)
        return
    # The last entry: async_release_shared already ran, so edit the store.
    # Like any save, this drops records the load found corrupt (already
    # reported by its repair issue).
    from .action_manager import ActionStore
    from .action_repair import async_raise_no_targets_issue

    store = ActionStore(hass)
    await store.async_load()
    for action in await store.async_drop_entry_targets(entry_id):
        async_raise_no_targets_issue(hass, action.id, action.name)


async def async_setup_hass_events(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Home Assistant start and stop callbacks."""
    abode_system: AbodeSystem = entry.runtime_data
    LOGGER.info("Setting up Home Assistant events (polling=%s)", abode_system.polling)

    async def logout(_event: Event) -> None:
        """Logout of Abode."""
        if not abode_system.polling:
            await abode_system.abode.events.stop()

        await abode_system.abode.logout()
        await abode_system.abode.cleanup()
        LOGGER.info("Logged out of Abode")

    if not abode_system.polling:
        # Start socket IO event listener (async task on the HA event loop)
        LOGGER.info("Starting SocketIO task for real-time events")
        abode_system.abode.events.start()

    abode_system.logout_listener = hass.bus.async_listen_once(
        EVENT_HOMEASSISTANT_STOP, logout
    )


def setup_abode_events(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Event callbacks."""
    from .abode.helpers.timeline import Groups as GROUPS  # noqa: N814

    abode_system: AbodeSystem = entry.runtime_data

    def event_callback(event: str, event_json: dict[str, str]) -> None:
        """Handle an event callback from Abode."""
        data = {
            ATTR_DEVICE_ID: event_json.get(ATTR_DEVICE_ID, ""),
            ATTR_DEVICE_NAME: event_json.get(ATTR_DEVICE_NAME, ""),
            ATTR_DEVICE_TYPE: event_json.get(ATTR_DEVICE_TYPE, ""),
            ATTR_EVENT_CODE: event_json.get(ATTR_EVENT_CODE, ""),
            ATTR_EVENT_NAME: event_json.get(ATTR_EVENT_NAME, ""),
            ATTR_EVENT_TYPE: event_json.get(ATTR_EVENT_TYPE, ""),
            ATTR_EVENT_UTC: event_json.get(ATTR_EVENT_UTC, ""),
            ATTR_USER_NAME: event_json.get(ATTR_USER_NAME, ""),
            ATTR_APP_TYPE: event_json.get(ATTR_APP_TYPE, ""),
            ATTR_EVENT_BY: event_json.get(ATTR_EVENT_BY, ""),
            ATTR_DATE: event_json.get(ATTR_DATE, ""),
            ATTR_TIME: event_json.get(ATTR_TIME, ""),
        }

        hass.bus.fire(event, data)

    events = [
        GROUPS.ALARM,
        GROUPS.ALARM_END,
        GROUPS.PANEL_FAULT,
        GROUPS.PANEL_RESTORE,
        GROUPS.AUTOMATION,
        GROUPS.DISARM,
        GROUPS.ARM,
        GROUPS.ARM_FAULT,
        GROUPS.TEST,
        GROUPS.CAPTURE,
        GROUPS.DEVICE,
    ]

    for event in events:
        abode_system.abode.events.add_event_callback(
            event, partial(event_callback, event)
        )
