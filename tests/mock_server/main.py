import asyncio
import json
import logging
from dataclasses import dataclass, field
from http.cookies import SimpleCookie
from pathlib import Path
from typing import Any

import socketio
import uvicorn
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from socketio.asyncio_manager import AsyncManager as _AsyncManager


# python-socketio 4.6.1's AsyncManager.emit passes raw coroutines to
# asyncio.wait. Support for that was deprecated in 3.8 and REMOVED in 3.11
# (asyncio/tasks.py raises TypeError("Passing coroutines is forbidden, use
# tasks explicitly.")), so every emit -- including emit_state_change for
# REST-driven device/panel updates -- returns 500 on every supported runtime
# (Docker mock and local both run python:3.14-slim / Py3.14). Apply the
# coroutine-to-task shim unconditionally; it's a no-op on the rare Python
# <3.11 runtime and required everywhere else. Upstream fix is in
# python-socketio 5.x, but we're stuck on 4.x for Engine.IO v3 compatibility
# (#105).
async def _emit_wrapping_coroutines_in_tasks(self, event, data, namespace, **kwargs):
    if namespace not in self.rooms or kwargs.get("room") not in self.rooms[namespace]:
        return
    skip_sid = kwargs.get("skip_sid")
    if not isinstance(skip_sid, list):
        skip_sid = [skip_sid]
    callback = kwargs.get("callback")
    tasks = []
    for sid in self.get_participants(namespace, kwargs.get("room")):
        if sid in skip_sid:
            continue
        ack_id = (
            self._generate_ack_id(sid, namespace, callback)
            if callback is not None
            else None
        )
        tasks.append(
            asyncio.ensure_future(
                self.server._emit_internal(sid, event, data, namespace, ack_id)
            )
        )
    if tasks:
        await asyncio.wait(tasks)


_AsyncManager.emit = _emit_wrapping_coroutines_in_tasks

# Configure logging
logging.basicConfig(level=logging.INFO)
log = logging.getLogger(__name__)

app = FastAPI(title="Abode Mock API", version="1.0.0")

# Create Socket.IO server
sio = socketio.AsyncServer(
    async_mode="asgi", cors_allowed_origins="*", logger=True, engineio_logger=False
)

# Load fixtures from existing test fixtures.
# In Docker, docker compose mounts `./tests/fixtures` at
# `/app/fixtures` (== `Path(__file__).parent / "fixtures"`).
# Outside Docker (local dev / CI alternatives), the volume mount is absent
# and the fixtures live next to this file's parent directory, at
# `tests/fixtures`. Search both so the mock works in either layout without
# needing a symlink.
_FIXTURES_CANDIDATES = (
    Path(__file__).parent / "fixtures",
    Path(__file__).parent.parent / "fixtures",
)


def load_fixture(name: str) -> Any:
    """Load a JSON fixture file. May return a dict or a list at top level."""
    for base in _FIXTURES_CANDIDATES:
        fixture_path = base / f"{name}.json"
        if fixture_path.exists():
            with open(fixture_path) as f:
                return json.load(f)
    raise FileNotFoundError(f"Fixture not found: {name}.json")


def _default_cms_settings() -> dict[str, bool]:
    return {
        "testModeActive": False,
        "monitoringActive": True,
        "sendMedia": True,
        "dispatchWithoutVerification": False,
        "dispatchPolice": True,
        "dispatchFire": True,
        "dispatchMedical": True,
    }


def _load_devices(name: str) -> list[dict[str, Any]]:
    try:
        devices_data = load_fixture(name)
    except FileNotFoundError:
        log.warning(f"{name}.json fixture not found, using empty device list")
        return []
    return devices_data if isinstance(devices_data, list) else []


@dataclass
class AccountState:
    """One mock Abode login, with its own panel, devices and Socket.IO clients.

    `api_key` and `session_cookie` are fixed per account rather than issued
    per login, so a client still holding them after a logout or a server
    reset resolves to the same account.
    """

    username: str
    password: str
    login_fixture: str
    panel_fixture: str
    devices_fixture: str
    claims_fixture: str
    session_cookie: str
    api_key: str = field(init=False)
    session_token: str | None = None
    oauth_token: str | None = None
    panel_mode: str = "standby"
    devices: list[dict[str, Any]] = field(default_factory=list)
    timeline: list[dict[str, Any]] = field(default_factory=list)
    cms_settings: dict[str, bool] = field(default_factory=_default_cms_settings)
    sids: set[str] = field(default_factory=set)

    def __post_init__(self) -> None:
        self.api_key = load_fixture(self.login_fixture)["token"]
        self.reset()

    def reset(self) -> None:
        self.session_token = None
        self.oauth_token = None
        self.panel_mode = "standby"
        self.timeline = []
        self.cms_settings = _default_cms_settings()
        self.devices = _load_devices(self.devices_fixture)


DEFAULT_USERNAME = "test@example.com"

# Account 2 reuses account 1's device ids (SR:PIR, ZB:*) with its own uuids
# and panel MAC, reproducing the cross-account id collision of #325.
accounts: dict[str, AccountState] = {
    account.username: account
    for account in (
        AccountState(
            username=DEFAULT_USERNAME,
            password="testpassword",
            login_fixture="login",
            panel_fixture="panel",
            devices_fixture="devices",
            claims_fixture="oauth_claims",
            session_cookie="mock-session-token-12345",
        ),
        AccountState(
            username="test2@example.com",
            password="testpassword2",
            login_fixture="login_account2",
            panel_fixture="panel_account2",
            devices_fixture="devices_account2",
            claims_fixture="oauth_claims_account2",
            session_cookie="mock-session-token-account2",
        ),
    )
}
for _account in accounts.values():
    log.info(f"Loaded {len(_account.devices)} devices for {_account.username}")


def _account_for_session(session: str | None) -> AccountState:
    """Account owning a SESSION cookie value; account 1 when unrecognised."""
    for account in accounts.values():
        if session is not None and account.session_cookie == session:
            return account
    return accounts[DEFAULT_USERNAME]


def account_from_api_key(request: Request) -> AccountState:
    """Resolve the account from the ABODE-API-KEY header.

    A missing header means account 1: test helpers (test_socketio_push.py,
    the E2E mock-api.ts) call the mock without one.
    """
    api_key = request.headers.get("ABODE-API-KEY")
    if api_key is None:
        return accounts[DEFAULT_USERNAME]
    for account in accounts.values():
        if account.api_key == api_key:
            return account
    raise HTTPException(status_code=401, detail="Invalid session")


def account_from_username(username: str = DEFAULT_USERNAME) -> AccountState:
    """Resolve the `username` query parameter of the /api/test/* hooks."""
    account = accounts.get(username)
    if account is None:
        raise HTTPException(status_code=404, detail=f"Unknown account: {username}")
    return account


# ===== Socket.IO Event Handlers =====


@sio.event
async def connect(sid, environ):
    """Handle client connection, binding the sid to its SESSION's account."""
    cookie = SimpleCookie(environ.get("HTTP_COOKIE", ""))
    session = cookie["SESSION"].value if "SESSION" in cookie else None
    account = _account_for_session(session)
    account.sids.add(sid)
    log.info(f"Socket.IO client connected: {sid} ({account.username})")
    return True


@sio.event
async def disconnect(sid):
    """Handle client disconnection."""
    for account in accounts.values():
        account.sids.discard(sid)
    log.info(f"Socket.IO client disconnected: {sid}")


@sio.event
async def subscribe(sid, data):
    """
    Handle subscription requests.

    Abode clients subscribe to device/panel updates.
    """
    log.info(f"Socket.IO client {sid} subscribed to: {data}")
    # In real Abode, this would register interest in specific device updates
    # For mock, we'll just acknowledge
    return {"status": "subscribed"}


async def emit_state_change(account: AccountState, event_type: str, data: Any = None):
    """
    Emit a Socket.IO event to the given account's connected clients only.

    Args:
        account: Account whose clients receive the event
        event_type: Type of event (e.g., 'com.goabode.states')
        data: Event data; None emits a frame without a body
    """
    log.info(f"Emitting Socket.IO event to {account.username}: {event_type} - {data}")
    for sid in list(account.sids):
        if data is None:
            await sio.emit(event_type, room=sid)
        else:
            await sio.emit(event_type, data, room=sid)


# ===== Authentication Endpoints =====


@app.post("/api/auth2/login")
async def login(request: Request):
    """
    Login endpoint - validates credentials and returns session token.

    Test credentials: see `accounts` (test@example.com / testpassword,
    test2@example.com / testpassword2).
    """
    body = await request.json()

    account = accounts.get(body.get("id"))
    if account is not None and body.get("password") == account.password:
        login_data = load_fixture(account.login_fixture)

        account.session_token = account.session_cookie

        # Return login response with session cookie
        response = JSONResponse(login_data)
        response.set_cookie(
            key="SESSION",
            value=account.session_cookie,
            httponly=True,
            secure=False,  # For local dev
        )
        log.info(f"User {account.username} logged in successfully")
        return response

    raise HTTPException(status_code=401, detail="Invalid credentials")


@app.get("/api/auth2/claims")
async def oauth_claims(request: Request):
    """
    OAuth token endpoint - returns the SESSION cookie's account's Bearer token.
    """
    account = _account_for_session(request.cookies.get("SESSION"))
    oauth_data = load_fixture(account.claims_fixture)
    account.oauth_token = oauth_data.get("access_token")
    return oauth_data


@app.post("/api/v1/logout")
async def logout(account: AccountState = Depends(account_from_api_key)):
    """Logout and clear session."""
    account.session_token = None
    account.oauth_token = None
    log.info(f"User {account.username} logged out")
    return {"success": True}


# ===== Panel Endpoints =====


@app.get("/api/v1/panel")
async def get_panel(account: AccountState = Depends(account_from_api_key)):
    """
    Get panel status including current alarm mode.
    """
    panel_data = load_fixture(account.panel_fixture)

    # Update with current state
    panel_data["mode"]["area_1"] = account.panel_mode

    return panel_data


@app.put("/api/v1/panel/mode/{area}/{mode}")
async def set_panel_mode(
    area: str, mode: str, account: AccountState = Depends(account_from_api_key)
):
    """
    Set alarm panel mode.

    Valid modes: standby, home, away
    Valid areas: 1, 2 (what the client sends), and area_1, area_2
    (what the E2E helper sends)
    """
    valid_modes = ["standby", "home", "away"]
    valid_areas = ["1", "2", "area_1", "area_2"]

    if area not in valid_areas:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid area. Must be one of: {', '.join(valid_areas)}",
        )

    if mode not in valid_modes:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid mode. Must be one of: {', '.join(valid_modes)}",
        )

    account.panel_mode = mode
    log.info(f"Panel mode changed to {mode} for {area} ({account.username})")

    # Emit Socket.IO event for panel mode change
    await emit_state_change(
        account,
        "com.goabode.states",
        {
            "id": "alarm1",
            "type_tag": "device_type.alarm",
            "mode": mode,
            "area": area,
        },
    )

    return {
        "success": True,
        "area": area,
        "mode": mode,
    }


# Abode only accepts these three on triggerAlarm. The other alarm types it
# defines (CO, SMOKE, SMOKE_CO, BURGLAR) are inbound classifications reported
# by sensors, and the real API rejects them with 400 errorCode 16013.
#
# The mock used to accept *any* type unconditionally, which is why an action
# wired to the BURGLAR switch passed every unit, integration, and E2E run
# while failing on every single real trigger.
TRIGGERABLE_ALARM_TYPES = {"PANIC", "SILENT_PANIC", "MEDICAL"}


@app.post("/integrations/v1/panel/alarm")
async def trigger_alarm(
    request: Request, account: AccountState = Depends(account_from_api_key)
):
    """
    Trigger manual alarm.

    Accepts PANIC, SILENT_PANIC, MEDICAL. Anything else reproduces the real
    API's rejection.
    """
    body = await request.json()
    alarm_type = body.get("type", "PANIC")

    if alarm_type not in TRIGGERABLE_ALARM_TYPES:
        log.warning(f"Rejecting untriggerable alarm type: {alarm_type}")
        return JSONResponse(
            status_code=400,
            content={
                "errorCode": 16013,
                "message": "invalid {{param}} value.",
                "errorProperties": {"action": "triggerAlarm", "type": alarm_type},
            },
        )

    # Add to timeline
    account.timeline.insert(
        0,
        {
            "id": f"timeline_{len(account.timeline) + 1}",
            "event_type": "Alarm",
            "event_name": f"Manual {alarm_type} Alarm",
            "is_alarm": "1",
        },
    )

    log.info(f"Manual {alarm_type} alarm triggered ({account.username})")

    # Return format expected by alarm.py:117
    return {
        "code": 200,
        "message": f"Manual {alarm_type} alarm triggered",
        "type": alarm_type,
    }


# ===== Device Endpoints =====


@app.get("/api/v1/devices")
async def get_devices(account: AccountState = Depends(account_from_api_key)):
    """
    Get all devices.
    """
    return account.devices


@app.get("/api/v1/devices/{device_id}")
async def get_device(
    device_id: str, account: AccountState = Depends(account_from_api_key)
):
    """
    Get specific device by ID.
    """
    device = next((d for d in account.devices if d.get("id") == device_id), None)

    if not device:
        raise HTTPException(status_code=404, detail="Device not found")

    return device


@app.put("/api/v1/devices/{device_id}")
async def update_device(
    device_id: str,
    request: Request,
    account: AccountState = Depends(account_from_api_key),
):
    """
    Update device status (e.g., turn on/off light, lock/unlock door).
    """
    body = await request.json()

    # Find and update device
    for device in account.devices:
        if device.get("id") == device_id:
            device.update(body)
            log.info(f"Device {device_id} updated ({account.username})")

            # Emit Socket.IO event for device update
            await emit_state_change(account, "com.goabode.states", device)

            return device

    raise HTTPException(status_code=404, detail="Device not found")


# ===== Timeline Endpoints =====


@app.get("/api/v1/timeline")
async def get_timeline(
    size: int = 10, account: AccountState = Depends(account_from_api_key)
):
    """
    Get recent timeline events.
    """
    return account.timeline[:size]


# ===== CMS Settings Endpoints =====


@app.get("/integrations/v1/cms/settings")
async def get_cms_settings(account: AccountState = Depends(account_from_api_key)):
    """
    Get Central Monitoring Service settings.
    """
    return account.cms_settings


@app.post("/integrations/v1/cms/settings")
async def update_cms_settings(
    request: Request, account: AccountState = Depends(account_from_api_key)
):
    """
    Update CMS settings.
    """
    body = await request.json()
    account.cms_settings.update(body)
    log.info(f"CMS settings updated ({account.username}): {body}")
    return account.cms_settings


@app.get("/integrations/v1/security-panel")
async def get_security_panel(account: AccountState = Depends(account_from_api_key)):
    """
    Get enhanced panel info with CMS settings.
    """
    panel_data = load_fixture(account.panel_fixture)
    panel_data["mode"]["area_1"] = account.panel_mode
    panel_data["attributes"] = {"cms": account.cms_settings}
    return panel_data


# ===== Automation Endpoints =====


@app.get("/integrations/v1/automations/", dependencies=[Depends(account_from_api_key)])
async def get_automations():
    """
    Get all automations.

    Both accounts share `automation.json`; resolving the account only
    rejects an unknown API key, like every other Abode endpoint.

    `automation.json` is already a JSON array of automations, so we return
    it directly. Wrapping it in another list would produce ``[[...]]``,
    which `Client._update_all` cannot iterate -- it expects each element
    to be an automation dict.
    """
    try:
        return load_fixture("automation")
    except FileNotFoundError:
        return []


# ===== Test Utilities =====


@app.post("/api/test/reset")
async def reset_state():
    """
    Reset every account's state to defaults.

    Use this between tests to ensure clean state.
    """
    for account in accounts.values():
        account.reset()

    log.info("State reset to defaults")
    return {"status": "reset", "message": "State reset to defaults"}


@app.get("/api/test/state")
async def get_state(account: AccountState = Depends(account_from_username)):
    """
    Get one account's mock server state (`?username=`, default account 1).
    """
    return {
        "has_session": account.session_token is not None,
        "panel_mode": account.panel_mode,
        "device_count": len(account.devices),
        "timeline_count": len(account.timeline),
        "test_mode_active": account.cms_settings["testModeActive"],
    }


@app.post("/api/test/disconnect_all")
async def disconnect_all():
    """Force-disconnect every connected Socket.IO client.

    Used by integration tests to exercise the vendored client's reconnect
    path: it closes the underlying websocket, which the client treats as a
    transient disconnect and re-establishes after backoff. Unlike
    `/api/v1/logout` (which only clears REST session state without touching
    the websocket), this hook actually delivers a CLOSE frame.
    """
    # sio.manager.rooms maps namespace → room → {sid: bool}. python-socketio
    # uses None as the default broadcast room key (NOT an empty string), so
    # every connected sid in the default namespace lives under rooms["/"][None].
    # Iterate over a snapshot since sio.disconnect mutates rooms.
    sids = list(sio.manager.rooms.get("/", {}).get(None, {}).keys())
    for sid in sids:
        await sio.disconnect(sid)
    log.info(f"Disconnected {len(sids)} Socket.IO client(s)")
    return {"status": "disconnected", "count": len(sids)}


@app.post("/api/test/emit")
async def emit_event(
    request: Request, account: AccountState = Depends(account_from_username)
):
    """Send an arbitrary Socket.IO frame to one account's connected clients.

    `?username=` picks the account, default account 1.

    Tests use this to exercise EventController's push-event handlers
    (com.goabode.device.update, com.goabode.gateway.mode,
    com.goabode.gateway.timeline, com.goabode.automation) without driving them
    indirectly through REST mutations -- the REST endpoints emit
    `com.goabode.states`, which the integration does not listen for.

    Request body must include `event` (str). `data` is optional; when present
    it's forwarded verbatim as the SocketIO frame payload. The endpoint does
    not mutate any REST-side state -- callers that need a coherent
    REST/push pair (e.g. device.update tests) should PUT the REST update first
    and then POST here.
    """
    try:
        body = await request.json()
    except json.JSONDecodeError as exc:
        raise HTTPException(
            status_code=400, detail=f"Invalid JSON body: {exc.msg}"
        ) from exc
    if not isinstance(body, dict):
        raise HTTPException(
            status_code=400, detail="Request body must be a JSON object"
        )
    event = body.get("event")
    if not isinstance(event, str) or not event:
        raise HTTPException(
            status_code=400, detail="'event' must be a non-empty string"
        )

    await emit_state_change(account, event, body.get("data"))
    log.info(f"Test-emitted Socket.IO event: {event}")
    return {"status": "emitted", "event": event}


# ===== Server Setup =====


@app.get("/health")
async def health():
    """Health check endpoint."""
    return {"status": "ok"}


@app.get("/")
async def root():
    """
    Root endpoint - shows API info.
    """
    return {
        "name": "Abode Mock API Server",
        "version": "1.0.0",
        "docs": "/docs",
        "endpoints": {
            "auth": "/api/auth2/login",
            "panel": "/api/v1/panel",
            "devices": "/api/v1/devices",
            "test": "/api/test/reset",
            "test_emit": "/api/test/emit",
        },
        "websocket": "Socket.IO available at /socket.io/",
    }


# Wrap FastAPI app with Socket.IO
socket_app = socketio.ASGIApp(sio, app)

if __name__ == "__main__":
    uvicorn.run(socket_app, host="0.0.0.0", port=8000, log_level="info")
