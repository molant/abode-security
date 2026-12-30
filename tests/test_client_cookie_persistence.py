"""Authentication cookies survive client restarts and MFA setup."""

from contextlib import contextmanager
from http.cookies import SimpleCookie
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from aiohttp import CookieJar
from yarl import URL

from custom_components.abode_security.abode.client import Client
from custom_components.abode_security.abode.exceptions import AuthenticationException
from custom_components.abode_security.abode.helpers import urls
from custom_components.abode_security.cookie_store import CookieStore
from tests.common import MockConfigEntry


class _Response:
    def __init__(self, data):
        self.data = data
        self.status = 200
        self.headers = {}

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return False

    async def json(self):
        return self.data


@contextmanager
def _mock_login(client, calls, *, mfa_required=False):
    def post(_url, *, json):
        calls.append((json, client._session.cookie_jar.filter_cookies(URL(urls.BASE))))
        client._session.cookie_jar.update_cookies(
            {"remember": "remembered-device"}, URL(urls.BASE)
        )
        return _Response(
            {"mfa_type": "google_authenticator"}
            if mfa_required
            else {"token": "token", "panel": {}, "user": {}}
        )

    with (
        patch.object(client._session, "post", side_effect=post),
        patch.object(
            client._session,
            "get",
            return_value=_Response({"access_token": "access-token"}),
        ),
        patch.object(client, "_sync_socketio_cookies", new=AsyncMock()),
    ):
        yield


async def test_login_restores_device_identity_and_cookies(hass):
    calls = []
    store = CookieStore(hass, "first@example.com")
    first = Client("first@example.com", "password", cookie_store=store)
    await first._async_initialize()
    try:
        with _mock_login(first, calls):
            await first.login()
    finally:
        await first.cleanup()

    second = Client(
        "first@example.com",
        "password",
        cookie_store=CookieStore(hass, "first@example.com"),
    )
    await second._async_initialize()
    try:
        assert not second._session.cookie_jar.filter_cookies(
            URL("https://sub.my.goabode.com/")
        )
        with _mock_login(second, calls):
            await second.login()
    finally:
        await second.cleanup()

    assert calls[0][0]["uuid"] == calls[1][0]["uuid"]
    assert calls[1][1]["remember"].value == "remembered-device"

    other = Client(
        "other@example.com",
        "password",
        cookie_store=CookieStore(hass, "other@example.com"),
    )
    await other._async_initialize()
    try:
        assert not other._session.cookie_jar.filter_cookies(URL(urls.BASE))
    finally:
        await other.cleanup()


async def test_cookie_file_is_private_and_written_atomically(hass):
    with patch("custom_components.abode_security.cookie_store.Store") as store_cls:
        CookieStore(hass, "first@example.com")

    assert store_cls.call_args.kwargs == {"private": True, "atomic_writes": True}


async def test_mfa_challenge_cookies_survive_config_flow_client(hass):
    calls = []
    jar = CookieJar()
    first = Client("first@example.com", "password", cookie_jar=jar)
    await first._async_initialize()
    try:
        with (
            _mock_login(first, calls, mfa_required=True),
            pytest.raises(AuthenticationException),
        ):
            await first.login()
    finally:
        await first.cleanup()

    store = CookieStore(hass, "first@example.com")
    assert await store._store.async_load() is None
    mfa_client = Client("first@example.com", "password", cookie_jar=jar)
    await mfa_client._async_initialize()
    try:
        with _mock_login(mfa_client, calls):
            await mfa_client.login(mfa_code="123456")
    finally:
        await mfa_client.cleanup()

    assert calls[0][0]["uuid"] == calls[1][0]["uuid"]
    assert calls[1][0]["remember_me"] == 1
    assert calls[1][1]["remember"].value == "remembered-device"


async def test_response_cookie_updates_are_persisted(hass):
    client = Client(
        "first@example.com",
        "password",
        cookie_store=CookieStore(hass, "first@example.com"),
    )
    await client._async_initialize()
    try:
        with _mock_login(client, []):
            await client.login()

        def get(*_args, **_kwargs):
            client._session.cookie_jar.update_cookies(
                {"remember": "updated-device"}, URL(urls.BASE)
            )
            response = _Response({"ok": True})
            response.headers["Set-Cookie"] = "remember=updated-device"
            return response

        with patch.object(client._session, "get", side_effect=get):
            await client._send_request("get", "/test")
    finally:
        await client.cleanup()

    restarted = Client(
        "first@example.com",
        "password",
        cookie_store=CookieStore(hass, "first@example.com"),
    )
    await restarted._async_initialize()
    try:
        cookies = restarted._session.cookie_jar.filter_cookies(URL(urls.BASE))
        assert cookies["remember"].value == "updated-device"
    finally:
        await restarted.cleanup()


async def test_recreation_keeps_cookies(hass):
    client = Client(
        "first@example.com",
        "password",
        cookie_store=CookieStore(hass, "first@example.com"),
    )
    await client._async_initialize()
    try:
        client._session.cookie_jar.update_cookies(
            {"remember": "remembered-device"}, URL(urls.BASE)
        )
        with (
            patch.object(client, "login", new=AsyncMock()),
            patch.object(client, "_sync_socketio_cookies", new=AsyncMock()),
        ):
            await client._recreate_session()
        cookies = client._session.cookie_jar.filter_cookies(URL(urls.BASE))
        assert cookies["remember"].value == "remembered-device"
    finally:
        await client.cleanup()


async def test_cookie_expiry_and_scope_survive_storage(hass):
    jar = CookieJar()
    origin = URL("https://my.goabode.com/")
    cookie = SimpleCookie()
    cookie["remember"] = "value"
    cookie["remember"]["max-age"] = "3600"
    cookie["remember"]["secure"] = True
    cookie["remember"]["path"] = "/"
    jar.update_cookies(cookie, origin)
    expiration = next(iter(jar._expirations.values()))

    store = CookieStore(hass, "first@example.com")
    await store.async_save(jar)
    restored = await CookieStore(hass, "first@example.com").async_load()

    assert restored.filter_cookies(origin)["remember"].value == "value"
    assert not restored.filter_cookies(URL("http://my.goabode.com/"))
    assert not restored.filter_cookies(URL("https://sub.my.goabode.com/"))
    assert abs(next(iter(restored._expirations.values())) - expiration) < 1

    with patch(
        "custom_components.abode_security.cookie_store.time.time",
        return_value=expiration + 1,
    ):
        expired = await CookieStore(hass, "first@example.com").async_load()
    assert not list(expired)


async def test_removing_entry_removes_cookies(hass):
    from custom_components.abode_security import async_remove_entry

    username = "first@example.com"
    store = CookieStore(hass, username)
    jar = CookieJar()
    jar.update_cookies({"uuid": "device"}, URL(urls.BASE))
    await store.async_save(jar)

    entry = MockConfigEntry(
        domain="abode_security", data={"username": username, "password": "password"}
    )
    await async_remove_entry(hass, entry)

    assert await CookieStore(hass, username)._store.async_load() is None


@pytest.mark.parametrize("finish_mfa", [False, True])
@pytest.mark.usefixtures("mock_setup_entry")
async def test_flow_keeps_unfinished_mfa_cookies_in_memory(hass, finish_mfa):
    from homeassistant.config_entries import SOURCE_USER
    from homeassistant.data_entry_flow import FlowResultType

    from custom_components.abode_security.abode.helpers.errors import MFA_CODE_REQUIRED

    username = "first@example.com"
    jars = []

    def make_client(*_args, cookie_jar):
        jars.append(cookie_jar)
        client = MagicMock()
        client._async_initialize = AsyncMock()
        client.cleanup = AsyncMock()

        async def login(*args):
            if not args:
                cookie_jar.update_cookies({"uuid": "device"}, URL(urls.BASE))
                raise AuthenticationException(MFA_CODE_REQUIRED)
            assert args[2] == "123456"

        client.login = login
        return client

    flow = await hass.config_entries.flow.async_init(
        "abode_security", context={"source": SOURCE_USER}
    )
    store = CookieStore(hass, username)
    with patch(
        "custom_components.abode_security.abode.client.Client",
        side_effect=make_client,
    ):
        result = await hass.config_entries.flow.async_configure(
            flow["flow_id"], user_input={"username": username, "password": "password"}
        )
        assert result["type"] is FlowResultType.FORM
        assert result["step_id"] == "mfa"
        assert await store._store.async_load() is None

        if finish_mfa:
            result = await hass.config_entries.flow.async_configure(
                flow["flow_id"], user_input={"mfa_code": "123456"}
            )
            assert result["type"] is FlowResultType.CREATE_ENTRY
            assert jars[0] is jars[1]
            restored = await CookieStore(hass, username).async_load()
            assert restored.filter_cookies(URL(urls.BASE))["uuid"].value == "device"
        else:
            hass.config_entries.flow.async_abort(flow["flow_id"])
            assert await store._store.async_load() is None


async def test_unchanged_cookies_are_not_rewritten(hass):
    jar = CookieJar()
    jar.update_cookies({"remember": "one"}, URL(urls.BASE))
    store = CookieStore(hass, "first@example.com")

    with patch.object(
        store._store, "async_save", wraps=store._store.async_save
    ) as save:
        await store.async_save(jar)
        await store.async_save(jar)
        assert save.await_count == 1

        jar.update_cookies({"remember": "two"}, URL(urls.BASE))
        await store.async_save(jar)
        assert save.await_count == 2


@pytest.mark.parametrize(
    ("before", "after", "writes"),
    [
        (10000, 10060, 1),
        (10000, 10300, 2),
        (10000, 9999, 2),
        (None, 10000, 2),
        (10000, None, 2),
    ],
)
async def test_expiry_change_is_written_only_past_tolerance(
    hass, before, after, writes
):
    store = CookieStore(hass, "first@example.com")
    key = ("my.goabode.com", "/", "remember")
    jar = MagicMock(host_only_cookies=frozenset())
    jar.__iter__.return_value = iter(())
    jar.cookies = {key[:2]: SimpleCookie({"remember": "one"})}

    with patch.object(store._store, "async_save", new=AsyncMock()) as save:
        for expires in (before, after):
            jar._expirations = {} if expires is None else {key: expires}
            await store.async_save(jar)

    assert save.await_count == writes
