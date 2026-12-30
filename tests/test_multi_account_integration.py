"""Two Abode accounts against the mock server (#325).

The mock's second account reuses account 1's device ids (`SR:PIR`, `ZB:*`)
under its own panel MAC, so these tests fail if any id or call is not scoped
to its account.
"""

import asyncio
import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

import aiohttp
import pytest

from custom_components.abode_security.abode.socketio import SocketIO

from .common import load_fixture

ACCOUNT_1 = ("test@example.com", "testpassword")
ACCOUNT_2 = ("test2@example.com", "testpassword2")
_ACCOUNT_1_LOGIN = json.loads(load_fixture("login.json"))
_ACCOUNT_2_LOGIN = json.loads(load_fixture("login_account2.json"))
ACCOUNT_1_API_KEY = _ACCOUNT_1_LOGIN["token"]
ACCOUNT_2_API_KEY = _ACCOUNT_2_LOGIN["token"]
ACCOUNT_2_MAC = _ACCOUNT_2_LOGIN["panel"]["mac"]
ACCOUNT_2_OAUTH_TOKEN = json.loads(load_fixture("oauth_claims_account2.json"))[
    "access_token"
]
ACCOUNT_1_REPORT_ACCOUNT = json.loads(load_fixture("panel.json"))["report_account"]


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
