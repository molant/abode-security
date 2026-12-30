"""Two Abode accounts against the mock server (#325).

The mock's second account reuses account 1's device ids (`SR:PIR`, `ZB:*`)
under its own panel MAC, so these tests fail if any id or call is not scoped
to its account.
"""

import asyncio
import json
from collections import Counter
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from typing import Any

import aiohttp
import pytest
from homeassistant.components.alarm_control_panel import AlarmControlPanelState
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import CONF_USERNAME, STATE_OFF, STATE_ON, STATE_UNAVAILABLE
from homeassistant.core import Event, HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant.common import MockConfigEntry

from custom_components.abode_security.abode.socketio import SocketIO
from custom_components.abode_security.const import DOMAIN
from custom_components.abode_security.services import SERVICE_ENABLE_TEST_MODE

from .common import MOCK_ACCOUNTS, load_fixture

ACCOUNT_1, ACCOUNT_2 = MOCK_ACCOUNTS
_ACCOUNT_1_LOGIN = json.loads(load_fixture("login.json"))
_ACCOUNT_2_LOGIN = json.loads(load_fixture("login_account2.json"))
ACCOUNT_1_API_KEY = _ACCOUNT_1_LOGIN["token"]
ACCOUNT_2_API_KEY = _ACCOUNT_2_LOGIN["token"]
ACCOUNT_2_MAC = _ACCOUNT_2_LOGIN["panel"]["mac"]
ACCOUNT_2_OAUTH_TOKEN = json.loads(load_fixture("oauth_claims_account2.json"))[
    "access_token"
]
ACCOUNT_1_REPORT_ACCOUNT = json.loads(load_fixture("panel.json"))["report_account"]
# `alarm.uuid`: the login response's panel MAC without colons, lower-cased.
ACCOUNT_1_PANEL_MAC = _ACCOUNT_1_LOGIN["panel"]["mac"].replace(":", "").lower()
ACCOUNT_2_PANEL_MAC = ACCOUNT_2_MAC.replace(":", "").lower()
SENSOR = "binary_sensor.multi_account_door"

Accounts = tuple[MockConfigEntry, MockConfigEntry]


async def _mock_state(base_url: str, username: str) -> dict[str, Any]:
    async with (
        aiohttp.ClientSession() as session,
        session.get(
            f"{base_url}/api/test/state", params={"username": username}
        ) as resp,
    ):
        resp.raise_for_status()
        return await resp.json()


def _panel_entity_id(hass: HomeAssistant, entry: MockConfigEntry) -> str:
    panels = [
        e.entity_id
        for e in er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)
        if e.domain == "alarm_control_panel"
    ]
    assert len(panels) == 1, panels
    return panels[0]


def _panic_switch_entity_id(hass: HomeAssistant, panel_mac: str) -> str:
    entity_id = er.async_get(hass).async_get_entity_id(
        "switch", DOMAIN, f"{panel_mac}-manual-alarm-panic"
    )
    assert entity_id is not None
    return entity_id


async def _wait_for(
    hass: HomeAssistant, predicate: Callable[[], object], message: str
) -> None:
    deadline = asyncio.get_running_loop().time() + 10
    while not predicate():
        if asyncio.get_running_loop().time() > deadline:
            pytest.fail(message)
        await asyncio.sleep(0.05)
        await hass.async_block_till_done()


async def _arm_away(hass: HomeAssistant, base_url: str, entry: MockConfigEntry) -> None:
    """Arm `entry`'s panel to Away and wait for its entity to show it.

    The mock only records the mode; like real Abode, the entity learns it from
    the `com.goabode.gateway.mode` push, which goes to that account's clients.
    """
    panel = _panel_entity_id(hass, entry)
    await _wait_for(
        hass,
        lambda: entry.runtime_data.abode.events.connected,
        f"{entry.title} Socket.IO never connected",
    )
    await hass.services.async_call(
        "alarm_control_panel", "alarm_arm_away", {"entity_id": panel}, blocking=True
    )
    async with (
        aiohttp.ClientSession() as session,
        session.post(
            f"{base_url}/api/test/emit",
            params={"username": entry.data[CONF_USERNAME]},
            json={"event": "com.goabode.gateway.mode", "data": "away"},
        ) as resp,
    ):
        resp.raise_for_status()
    await _wait_for(
        hass,
        lambda: (
            (s := hass.states.get(panel)) is not None
            and s.state == AlarmControlPanelState.ARMED_AWAY
        ),
        f"{panel} never showed armed_away",
    )


async def _create_panic_action(
    hass: HomeAssistant, hass_ws_client: Any, entry: MockConfigEntry
) -> None:
    """Create an action that raises `entry`'s Panic when SENSOR opens in Away."""
    hass.states.async_set(SENSOR, STATE_OFF)
    client = await hass_ws_client(hass)
    await client.send_json(
        {
            "id": 1,
            "type": "abode_security/actions/create",
            "name": f"{entry.title} panic",
            "sensor_entity_ids": [SENSOR],
            "targets": [
                {
                    "config_entry_id": entry.entry_id,
                    "alarm_type": "PANIC",
                    "modes": ["away"],
                }
            ],
        }
    )
    resp = await client.receive_json()
    assert resp["success"], resp


async def _trip_sensor(hass: HomeAssistant) -> list[dict[str, Any]]:
    """Open SENSOR and return the action_triggered events it caused."""
    events: list[dict[str, Any]] = []

    def _record(event: Event) -> None:
        events.append(dict(event.data))

    unsub = hass.bus.async_listen("abode_security.action_triggered", _record)
    hass.states.async_set(SENSOR, STATE_ON)
    await hass.async_block_till_done(wait_background_tasks=True)
    unsub()
    return events


@pytest.mark.integration
class TestTwoAccounts:
    async def test_both_entries_load_without_unique_id_collisions(
        self, hass: HomeAssistant, two_mock_accounts: Accounts
    ) -> None:
        entry_1, entry_2 = two_mock_accounts
        assert entry_1.state is ConfigEntryState.LOADED
        assert entry_2.state is ConfigEntryState.LOADED
        assert _panel_entity_id(hass, entry_1) != _panel_entity_id(hass, entry_2)

        registry = er.async_get(hass)
        ours = [e for e in registry.entities.values() if e.platform == DOMAIN]
        # Catches a unique_id shared across entity domains only: within one
        # domain the registry refuses the second entity instead of storing it.
        duplicates = [
            uid for uid, n in Counter(e.unique_id for e in ours).items() if n > 1
        ]
        assert duplicates == []

        # The real collision check: a refused entity shows up as account 2
        # owning fewer entities than account 1 over the same device ids.
        per_entry = Counter(e.config_entry_id for e in ours)
        assert per_entry[entry_1.entry_id] > 0
        assert per_entry[entry_1.entry_id] == per_entry[entry_2.entry_id]

    async def test_panels_and_shared_device_ids_are_separate_devices(
        self, hass: HomeAssistant, two_mock_accounts: Accounts
    ) -> None:
        entry_1, entry_2 = two_mock_accounts
        registry = dr.async_get(hass)

        def device(identifier: str, entry: MockConfigEntry) -> dr.DeviceEntry:
            found = registry.async_get_devices(identifiers={(DOMAIN, identifier)})
            assert len(found) == 1, found
            assert found[0].config_entry_id == entry.entry_id
            return found[0]

        panel_1 = device(ACCOUNT_1_PANEL_MAC, entry_1)
        panel_2 = device(ACCOUNT_2_PANEL_MAC, entry_2)
        assert panel_1.id != panel_2.id

        pir_1 = device(f"{ACCOUNT_1_PANEL_MAC}-SR:PIR", entry_1)
        pir_2 = device(f"{ACCOUNT_2_PANEL_MAC}-SR:PIR", entry_2)
        assert pir_1.id != pir_2.id

    async def test_arm_away_changes_only_that_accounts_panel(
        self,
        hass: HomeAssistant,
        two_mock_accounts: Accounts,
        mock_server_client: dict[str, str],
    ) -> None:
        entry_1, entry_2 = two_mock_accounts
        base_url = mock_server_client["base_url"]

        await _arm_away(hass, base_url, entry_2)

        assert (await _mock_state(base_url, ACCOUNT_2[0]))["panel_mode"] == "away"
        assert (await _mock_state(base_url, ACCOUNT_1[0]))["panel_mode"] == "standby"
        panel_1 = hass.states.get(_panel_entity_id(hass, entry_1))
        assert panel_1 is not None
        assert panel_1.state == AlarmControlPanelState.DISARMED

    async def test_action_raises_only_the_targeted_accounts_alarm(
        self,
        hass: HomeAssistant,
        two_mock_accounts: Accounts,
        mock_server_client: dict[str, str],
        hass_ws_client: Any,
    ) -> None:
        _, entry_2 = two_mock_accounts
        base_url = mock_server_client["base_url"]
        await _create_panic_action(hass, hass_ws_client, entry_2)
        await _arm_away(hass, base_url, entry_2)

        events = await _trip_sensor(hass)

        assert len(events) == 1
        assert events[0]["alarms_triggered"] == [
            _panic_switch_entity_id(hass, ACCOUNT_2_PANEL_MAC)
        ]
        assert [t["config_entry_id"] for t in events[0]["targets"]] == [
            entry_2.entry_id
        ]
        assert (await _mock_state(base_url, ACCOUNT_2[0]))["timeline_count"] == 1
        assert (await _mock_state(base_url, ACCOUNT_1[0]))["timeline_count"] == 0

    async def test_schedule_created_on_account_1_lists_only_there(
        self,
        hass: HomeAssistant,
        two_mock_accounts: Accounts,
        hass_ws_client: Any,
    ) -> None:
        entry_1, entry_2 = two_mock_accounts
        client = await hass_ws_client(hass)
        await client.send_json(
            {
                "id": 1,
                "type": "abode_security/schedules/create",
                "entry_id": entry_1.entry_id,
                "weekdays": ["mon"],
                "arm_time": "22:00",
                "disarm_time": "06:00",
            }
        )
        resp = await client.receive_json()
        assert resp["success"], resp
        schedule_id = resp["result"]["id"]

        listed = {}
        for msg_id, entry in ((2, entry_1), (3, entry_2)):
            await client.send_json(
                {
                    "id": msg_id,
                    "type": "abode_security/schedules/list",
                    "entry_id": entry.entry_id,
                }
            )
            resp = await client.receive_json()
            assert resp["success"], resp
            listed[entry.entry_id] = [s["id"] for s in resp["result"]["schedules"]]

        assert listed == {entry_1.entry_id: [schedule_id], entry_2.entry_id: []}

    async def test_unloading_account_1_keeps_account_2_running(
        self,
        hass: HomeAssistant,
        two_mock_accounts: Accounts,
        mock_server_client: dict[str, str],
        hass_ws_client: Any,
    ) -> None:
        entry_1, entry_2 = two_mock_accounts
        base_url = mock_server_client["base_url"]
        await _create_panic_action(hass, hass_ws_client, entry_2)

        assert await hass.config_entries.async_unload(entry_1.entry_id)
        await hass.async_block_till_done()

        panel_2 = _panel_entity_id(hass, entry_2)
        state = hass.states.get(panel_2)
        assert state is not None
        assert state.state != STATE_UNAVAILABLE

        await _arm_away(hass, base_url, entry_2)
        events = await _trip_sensor(hass)

        assert len(events) == 1
        assert events[0]["alarms_triggered"] == [
            _panic_switch_entity_id(hass, ACCOUNT_2_PANEL_MAC)
        ]
        assert (await _mock_state(base_url, ACCOUNT_2[0]))["timeline_count"] == 1

    async def test_test_mode_service_needs_and_respects_config_entry_id(
        self,
        hass: HomeAssistant,
        two_mock_accounts: Accounts,
        mock_server_client: dict[str, str],
    ) -> None:
        _, entry_2 = two_mock_accounts
        base_url = mock_server_client["base_url"]

        with pytest.raises(ServiceValidationError) as err:
            await hass.services.async_call(
                DOMAIN, SERVICE_ENABLE_TEST_MODE, {}, blocking=True
            )
        assert err.value.translation_key == "config_entry_required"

        await hass.services.async_call(
            DOMAIN,
            SERVICE_ENABLE_TEST_MODE,
            {"config_entry_id": entry_2.entry_id},
            blocking=True,
        )

        assert (await _mock_state(base_url, ACCOUNT_2[0]))["test_mode_active"] is True
        assert (await _mock_state(base_url, ACCOUNT_1[0]))["test_mode_active"] is False


@pytest.mark.integration
class TestMockServerAuth:
    """The mock resolves each call's account from its ABODE-API-KEY header."""

    async def _get_panel(
        self, mock_server_client: dict[str, str], headers: dict[str, str]
    ) -> tuple[int, dict]:
        async with (
            aiohttp.ClientSession() as session,
            session.get(
                f"{mock_server_client['base_url']}/api/v1/panel", headers=headers
            ) as resp,
        ):
            return resp.status, await resp.json()

    async def test_account_2_key_returns_account_2_panel(
        self, mock_server_client: dict[str, str]
    ) -> None:
        status, panel = await self._get_panel(
            mock_server_client, {"ABODE-API-KEY": ACCOUNT_2_API_KEY}
        )
        assert status == 200
        assert panel["mac"] == ACCOUNT_2_MAC

    async def test_unknown_key_is_rejected(
        self, mock_server_client: dict[str, str]
    ) -> None:
        status, body = await self._get_panel(
            mock_server_client, {"ABODE-API-KEY": "bogus"}
        )
        assert status == 401
        assert body == {"detail": "Invalid session"}

    async def test_missing_key_returns_account_1_panel(
        self, mock_server_client: dict[str, str]
    ) -> None:
        status, panel = await self._get_panel(mock_server_client, {})
        assert status == 200
        assert panel["report_account"] == ACCOUNT_1_REPORT_ACCOUNT

    async def test_claims_follow_the_session_cookie(
        self, mock_server_client: dict[str, str]
    ) -> None:
        base_url = mock_server_client["base_url"]
        # unsafe=True: the default jar drops cookies from IP hosts like 127.0.0.1.
        jar = aiohttp.CookieJar(unsafe=True)
        async with aiohttp.ClientSession(cookie_jar=jar) as session:
            async with session.post(
                f"{base_url}/api/auth2/login",
                json={"id": "test2@example.com", "password": "testpassword2"},
            ) as resp:
                assert resp.status == 200
            async with session.get(f"{base_url}/api/auth2/claims") as resp:
                assert resp.status == 200
                claims = await resp.json()
        assert claims["access_token"] == ACCOUNT_2_OAUTH_TOKEN


async def _session_cookie(base_url: str, account: tuple[str, str]) -> str:
    """Log in as `account` and return its `SESSION=...` cookie header value."""
    username, password = account
    # unsafe=True: the default jar drops cookies from IP hosts like 127.0.0.1.
    jar = aiohttp.CookieJar(unsafe=True)
    async with (
        aiohttp.ClientSession(cookie_jar=jar) as session,
        session.post(
            f"{base_url}/api/auth2/login", json={"id": username, "password": password}
        ) as resp,
    ):
        assert resp.status == 200
        return f"SESSION={resp.cookies['SESSION'].value}"


@asynccontextmanager
async def _socketio_client(
    base_url: str, account: tuple[str, str]
) -> AsyncIterator[asyncio.Queue[Any]]:
    """Connect the vendored Socket.IO client as `account`; yield its states frames."""
    frames: asyncio.Queue[Any] = asyncio.Queue()
    ws_url = base_url.replace("http://", "ws://", 1).rstrip("/") + "/socket.io/"
    client = SocketIO(url=ws_url, cookie=await _session_cookie(base_url, account))
    client.on("com.goabode.states", frames.put_nowait)
    client.start()
    try:
        async with asyncio.timeout(10):
            # Set once the mock accepts the connection, i.e. after its
            # connect() handler has bound the sid to the cookie's account.
            # The client fires no event for it, so poll.
            while not client._socketio_connected:  # noqa: ASYNC110
                await asyncio.sleep(0.05)
        yield frames
    finally:
        await client.stop()


async def _put_device(base_url: str, api_key: str, device_id: str) -> None:
    async with (
        aiohttp.ClientSession() as session,
        session.put(
            f"{base_url}/api/v1/devices/{device_id}",
            json={"status": "Open"},
            headers={"ABODE-API-KEY": api_key},
        ) as resp,
    ):
        assert resp.status == 200


@pytest.mark.integration
class TestMockServerSocketIORouting:
    """A device change on one account reaches only that account's Socket.IO clients."""

    @pytest.mark.parametrize(
        ("changed_key", "receiver_index"),
        [(ACCOUNT_2_API_KEY, 1), (ACCOUNT_1_API_KEY, 0)],
        ids=["account_2_change", "account_1_change"],
    )
    async def test_device_change_reaches_only_its_account(
        self,
        mock_server_client: dict[str, str],
        changed_key: str,
        receiver_index: int,
    ) -> None:
        base_url = mock_server_client["base_url"]
        async with (
            _socketio_client(base_url, ACCOUNT_1) as frames_1,
            _socketio_client(base_url, ACCOUNT_2) as frames_2,
        ):
            receiver, bystander = (
                (frames_1, frames_2) if receiver_index == 0 else (frames_2, frames_1)
            )

            # Both accounts have a device with this id.
            await _put_device(base_url, changed_key, "SR:PIR")

            async with asyncio.timeout(5):
                frame = await receiver.get()
            assert frame[0]["id"] == "SR:PIR"
            await asyncio.sleep(1)
            assert bystander.empty()


@pytest.mark.integration
class TestMockServerTestHooks:
    """`?username=` on the /api/test hooks picks the account."""

    async def _get_state(
        self, base_url: str, params: dict[str, str]
    ) -> tuple[int, dict[str, Any]]:
        async with (
            aiohttp.ClientSession() as session,
            session.get(f"{base_url}/api/test/state", params=params) as resp,
        ):
            return resp.status, await resp.json()

    async def test_username_selects_the_account(
        self, mock_server_client: dict[str, str]
    ) -> None:
        base_url = mock_server_client["base_url"]
        async with (
            aiohttp.ClientSession() as session,
            session.post(
                f"{base_url}/integrations/v1/cms/settings",
                json={"testModeActive": True},
                headers={"ABODE-API-KEY": ACCOUNT_2_API_KEY},
            ) as resp,
        ):
            assert resp.status == 200

        status, state_2 = await self._get_state(base_url, {"username": ACCOUNT_2[0]})
        assert status == 200
        assert state_2["test_mode_active"] is True

        status, state_1 = await self._get_state(base_url, {"username": ACCOUNT_1[0]})
        assert status == 200
        assert state_1["test_mode_active"] is False

        status, default = await self._get_state(base_url, {})
        assert status == 200
        assert default == state_1

    async def test_unknown_username_is_404(
        self, mock_server_client: dict[str, str]
    ) -> None:
        status, _ = await self._get_state(
            mock_server_client["base_url"], {"username": "nobody@example.com"}
        )
        assert status == 404
