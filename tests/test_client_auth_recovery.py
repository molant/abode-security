"""Recover rejected API credentials without a periodic login."""

import asyncio
from unittest.mock import AsyncMock, MagicMock

import aiohttp
import pytest

from custom_components.abode_security.abode.client import Client
from custom_components.abode_security.abode.devices.alarm import Alarm
from custom_components.abode_security.abode.exceptions import (
    AuthenticationException,
    RateLimitException,
)
from custom_components.abode_security.abode.exceptions import (
    Exception as AbodeException,
)
from custom_components.abode_security.abode.helpers import urls


class _Response:
    def __init__(self, status, barrier=None):
        self.status = status
        self.headers = {"Content-Type": "application/json"}
        self._barrier = barrier

    async def __aenter__(self):
        if self._barrier:
            await self._barrier()
        return self

    async def __aexit__(self, *_args):
        return False

    async def json(self):
        return {"message": "expired"} if self.status == 401 else {"ok": True}

    async def text(self):
        return '{"message":"expired"}' if self.status == 401 else '{"ok":true}'


def _client(**kwargs):
    client = Client("user@example.com", "password", **kwargs)
    client._initialized = True
    client._token = "old-token"
    client._oauth_token = "old-oauth"
    client._session = MagicMock()

    async def login():
        client._token = "new-token"
        client._oauth_token = "new-oauth"

    client.login = AsyncMock(side_effect=login)
    return client


@pytest.mark.parametrize("raise_on_error", [True, False])
async def test_unauthorized_request_refreshes_once_and_retries(raise_on_error):
    client = _client()
    seen = []

    def post(_url, *, headers, json):
        seen.append((dict(headers), json))
        return _Response(401 if len(seen) == 1 else 200)

    client._session.post.side_effect = post
    headers = {"X-Custom": "value"}
    response = await client.send_request(
        "post", "/control", headers, {"on": True}, raise_on_error=raise_on_error
    )

    assert response.status == 200
    client.login.assert_awaited_once()
    assert [item[0]["ABODE-API-KEY"] for item in seen] == ["old-token", "new-token"]
    assert seen[1][0]["Authorization"] == "Bearer new-oauth"
    assert seen[0][1] == seen[1][1] == {"on": True}
    assert headers == {"X-Custom": "value"}


@pytest.mark.parametrize("raise_on_error", [True, False])
async def test_second_unauthorized_response_does_not_retry_again(raise_on_error):
    client = _client()
    client._session.get.side_effect = lambda *_a, **_kw: _Response(401)

    if raise_on_error:
        with pytest.raises(AuthenticationException) as exc:
            await client.send_request("get", "/panel")
        assert exc.value.errcode == 401
    else:
        response = await client.send_request("get", "/panel", raise_on_error=False)
        assert response.status == 401
        assert await response.text() == '{"message":"expired"}'

    assert client._session.get.call_count == 2
    client.login.assert_awaited_once()


async def test_expired_login_is_refreshed_with_retries_turned_off():
    client = _client(retry_count=0)
    client._session.get.side_effect = [_Response(401), _Response(200)]

    response = await client.send_request("get", "/panel")

    assert response.status == 200
    client.login.assert_awaited_once()


async def test_concurrent_unauthorized_responses_share_refresh():
    client = _client()
    ready = asyncio.Event()
    arrivals = 0

    async def barrier():
        nonlocal arrivals
        arrivals += 1
        if arrivals == 2:
            ready.set()
        await ready.wait()

    def get(_url, *, headers, json):
        assert json is None
        if headers["ABODE-API-KEY"] == "old-token":
            return _Response(401, barrier)
        return _Response(200)

    client._session.get.side_effect = get
    responses = await asyncio.gather(
        client.send_request("get", "/one"),
        client.send_request("get", "/two"),
    )

    assert [response.status for response in responses] == [200, 200]
    client.login.assert_awaited_once()


async def test_failed_login_propagates_without_retrying_request():
    client = _client()
    client._session.get.return_value = _Response(401)
    client.login.side_effect = AuthenticationException((400, "invalid credentials"))

    with pytest.raises(AuthenticationException) as exc:
        await client.send_request("get", "/panel")

    assert exc.value.errcode == 400
    assert client._session.get.call_count == 1
    client.login.assert_awaited_once()


async def test_malformed_unauthorized_body_still_triggers_refresh():
    client = _client()
    rejected = _Response(401)
    rejected.text = AsyncMock(return_value="not json")
    client._session.get.side_effect = [rejected, _Response(200)]

    response = await client.send_request("get", "/panel")

    assert response.status == 200
    client.login.assert_awaited_once()


async def test_concurrent_failed_refresh_is_shared():
    client = _client()
    ready = asyncio.Event()
    arrivals = 0

    async def barrier():
        nonlocal arrivals
        arrivals += 1
        if arrivals == 2:
            ready.set()
        await ready.wait()

    client._session.get.side_effect = lambda *_a, **_kw: _Response(401, barrier)
    client.login.side_effect = AuthenticationException((400, "invalid credentials"))
    results = await asyncio.gather(
        client.send_request("get", "/one"),
        client.send_request("get", "/two"),
        return_exceptions=True,
    )

    assert all(
        isinstance(result, AuthenticationException) and result.errcode == 400
        for result in results
    )
    client.login.assert_awaited_once()


@pytest.mark.parametrize("status", [403, 429])
async def test_other_errors_do_not_trigger_authentication(status):
    client = _client()
    client._session.get.return_value = _Response(status)

    with pytest.raises(
        RateLimitException if status == 429 else AuthenticationException
    ):
        await client._send_request("get", "/panel")

    client.login.assert_not_awaited()


async def test_waiting_request_uses_credentials_after_session_swap():
    client = _client()
    client._ensure_session_swap_primitives()
    client._session_ready.clear()
    client._session.get.return_value = _Response(200)

    request = asyncio.create_task(client.send_request("get", "/panel"))
    await asyncio.sleep(0)
    client._token = "new-token"
    client._oauth_token = "new-oauth"
    client._auth_generation += 1
    client._session_ready.set()
    await request

    headers = client._session.get.call_args.kwargs["headers"]
    assert headers["ABODE-API-KEY"] == "new-token"
    assert headers["Authorization"] == "Bearer new-oauth"


class _EmptyResponse(_Response):
    def __init__(self):
        super().__init__(200)

    async def json(self):
        return None


def _requests(client, reply):
    """Route every verb through ``reply(method, path, token)`` and log it."""
    seen = []

    def handler(method):
        def call(url, *, headers, json):  # noqa: ARG001
            path = url.removeprefix(urls.BASE)
            seen.append((method, path, headers["ABODE-API-KEY"]))
            return reply(method, path, headers["ABODE-API-KEY"])

        return call

    for method in ("get", "post", "put", "head"):
        getattr(client._session, method).side_effect = handler(method)
    return seen


async def test_empty_reply_from_expired_session_logs_in_and_retries():
    client = _client()
    seen = _requests(
        client,
        lambda _m, _p, token: (
            _EmptyResponse() if token == "old-token" else _Response(200)
        ),
    )

    response = await client.send_request("put", "/control")

    assert await response.json() == {"ok": True}
    client.login.assert_awaited_once()
    assert seen == [
        ("put", "/control", "old-token"),
        ("get", urls.PANEL, "old-token"),
        ("put", "/control", "new-token"),
    ]


async def test_empty_reply_from_live_session_is_not_replayed():
    client = _client()
    seen = _requests(
        client,
        lambda _m, path, _t: _EmptyResponse() if path == "/apply" else _Response(200),
    )

    response = await client.send_request("post", "/apply")

    assert response.status == 200
    client.login.assert_not_awaited()
    assert [item[0] for item in seen] == ["post", "get"]


async def test_failed_probe_does_not_replay_command():
    client = _client()
    seen = _requests(
        client,
        lambda _m, path, _t: _EmptyResponse() if path == "/apply" else _Response(429),
    )

    await client.send_request("post", "/apply")

    client.login.assert_not_awaited()
    assert [item[0] for item in seen] == ["post", "get"]


async def test_head_reply_is_never_treated_as_expired():
    client = _client()
    seen = _requests(client, lambda *_a: _EmptyResponse())

    await client.send_request("head", "/image")

    assert len(seen) == 1
    client.login.assert_not_awaited()


async def test_concurrent_empty_replies_share_login_and_both_retry():
    client = _client()
    seen = _requests(
        client,
        lambda _m, _p, token: (
            _EmptyResponse() if token == "old-token" else _Response(200)
        ),
    )

    responses = await asyncio.gather(
        client.send_request("put", "/one"), client.send_request("put", "/two")
    )

    assert [await item.json() for item in responses] == [{"ok": True}] * 2
    client.login.assert_awaited_once()
    assert ("put", "/one", "new-token") in seen
    assert ("put", "/two", "new-token") in seen


async def test_endpoint_rejecting_fresh_credentials_does_not_login_each_call():
    client = _client()
    _requests(
        client,
        lambda _m, path, _t: _Response(401 if path == "/forbidden" else 200),
    )

    for _ in range(3):
        response = await client.send_request("get", "/forbidden", raise_on_error=False)
        assert response.status == 401
    client.login.assert_awaited_once()

    client._rejected_paths = dict.fromkeys(client._rejected_paths, 0)
    await client.send_request("get", "/forbidden", raise_on_error=False)
    assert client.login.await_count == 2


async def test_cookie_save_failure_does_not_fail_request():
    client = _client()
    client._cookie_store = MagicMock()
    client._cookie_store.async_save = AsyncMock(side_effect=OSError("disk full"))
    reply = _Response(200)
    reply.headers["Set-Cookie"] = "a=b"
    _requests(client, lambda *_a: reply)

    response = await client.send_request("put", "/control")

    assert response.status == 200
    client._cookie_store.async_save.assert_awaited_once()


async def test_plain_string_reply_is_returned_unchanged():
    client = _client()
    reply = _Response(200)
    reply.json = AsyncMock(return_value="done")
    seen = _requests(client, lambda *_a: reply)

    response = await client.send_request("post", "/apply")

    assert await response.text() == "done"
    assert len(seen) == 1


@pytest.mark.parametrize("path", [urls.PANEL, "/apply"])
async def test_persistent_empty_replies_do_not_login_each_call(path):
    client = _client()
    _requests(client, lambda *_a: _EmptyResponse())

    for _ in range(5):
        await client.send_request("get", path)
    client.login.assert_awaited_once()

    client._empty_reply_cooldown = 0
    await client.send_request("get", path)
    assert client.login.await_count == 2


async def test_empty_reply_is_retried_when_a_401_refresh_wins_the_race():
    client = _client()

    def reply(_method, path, token):
        if token == "new-token":
            return _Response(200)
        return _Response(401) if path == "/two" else _EmptyResponse()

    seen = _requests(client, reply)
    send_once = client._send_request_once

    async def refresh_before_probe(method, path, *args, **kwargs):
        if path == urls.PANEL:
            await client.send_request("get", "/two")
        return await send_once(method, path, *args, **kwargs)

    client._send_request_once = refresh_before_probe
    response = await client.send_request("put", "/one")

    assert await response.json() == {"ok": True}
    assert ("put", "/one", "new-token") in seen
    client.login.assert_awaited_once()


@pytest.mark.parametrize("body", [b"", b"<html></html>"])
async def test_reply_without_json_content_type(body):
    client = _client()

    def reply(_method, _path, token):
        response = _Response(200)
        if token == "old-token":
            response.json = AsyncMock(
                side_effect=aiohttp.ContentTypeError(MagicMock(), ())
            )
            response.read = AsyncMock(return_value=body)
        return response

    _requests(client, reply)

    if body:
        with pytest.raises(AbodeException):
            await client.send_request("put", "/control")
        client.login.assert_not_awaited()
    else:
        response = await client.send_request("put", "/control")
        assert await response.json() == {"ok": True}
        client.login.assert_awaited_once()


@pytest.mark.parametrize(
    "command", [("set_mode", "away"), ("trigger_manual_alarm", "PANIC")]
)
async def test_empty_reply_to_alarm_command_raises_abode_error(command):
    client = _client()
    _requests(
        client,
        lambda _m, path, _t: _Response(200) if path == urls.PANEL else _EmptyResponse(),
    )
    alarm = Alarm({"id": "area_1", "area": "1", "mode": {}}, client)
    name, argument = command

    with pytest.raises(AbodeException):
        await getattr(alarm, name)(argument)
    client.login.assert_not_awaited()


async def test_empty_cms_reply_keeps_other_settings():
    client = _client()
    _requests(
        client,
        lambda _m, path, _t: (
            _EmptyResponse() if path == urls.SECURITY_PANEL else _Response(200)
        ),
    )

    assert await client._fetch_cms_from_security_panel() == {}


async def test_empty_list_replies_mean_no_items():
    client = _client()
    _requests(
        client,
        lambda _m, path, _t: _Response(200) if path == urls.PANEL else _EmptyResponse(),
    )

    assert await client.get_automations() == []
    assert await client.get_timeline_events() == []


@pytest.mark.parametrize("retry_status", [200, 401])
async def test_empty_reply_waits_for_a_401_recovery_in_flight(retry_status):
    client = _client()
    retry_started = asyncio.Event()
    probed = asyncio.Event()

    async def hold_retry():
        retry_started.set()
        await probed.wait()

    def reply(_method, path, token):
        if path == "/two":
            if token == "old-token":
                return _Response(401)
            return _Response(retry_status, hold_retry)
        return _EmptyResponse() if token == "old-token" else _Response(200)

    seen = _requests(client, reply)
    send_once = client._send_request_once
    recovering = []

    async def probe_during_retry(method, path, *args, **kwargs):
        if path != urls.PANEL:
            return await send_once(method, path, *args, **kwargs)
        recovering.append(
            asyncio.create_task(
                client.send_request("get", "/two", raise_on_error=False)
            )
        )
        await retry_started.wait()
        result = await send_once(method, path, *args, **kwargs)
        asyncio.get_running_loop().call_later(0.01, probed.set)
        return result

    client._send_request_once = probe_during_retry
    await asyncio.wait_for(client.send_request("put", "/one"), 5)
    await recovering[0]

    replayed = ("put", "/one", "new-token") in seen
    assert replayed is (retry_status == 200)
    client.login.assert_awaited_once()
    assert client._recoveries == {}


async def test_unproven_login_change_warns_and_does_not_replay(caplog):
    client = _client()
    seen = _requests(
        client,
        lambda _m, path, _t: _Response(200) if path == urls.PANEL else _EmptyResponse(),
    )
    send_once = client._send_request_once

    async def login_before_probe(method, path, *args, **kwargs):
        if path == urls.PANEL:
            await client._reauthenticate(client._auth_generation)
        return await send_once(method, path, *args, **kwargs)

    client._send_request_once = login_before_probe
    await client.send_request("post", "/apply")

    assert [item[0] for item in seen] == ["post", "get"]
    assert "it may not have run" in caplog.text


async def test_panel_401_after_empty_reply_logs_in_and_replays():
    client = _client()

    def reply(_method, path, token):
        if token == "new-token":
            return _Response(200)
        return _Response(401) if path == urls.PANEL else _EmptyResponse()

    seen = _requests(client, reply)
    await client.send_request("put", "/control")

    assert seen[-1] == ("put", "/control", "new-token")
    client.login.assert_awaited_once()


async def test_healthy_probe_is_final_despite_another_recovery():
    client = _client()

    def reply(_method, path, token):
        if path == "/two" and token == "old-token":
            return _Response(401)
        return _EmptyResponse() if path == "/apply" else _Response(200)

    seen = _requests(client, reply)
    send_once = client._send_request_once

    async def recover_after_probe(method, path, *args, **kwargs):
        result = await send_once(method, path, *args, **kwargs)
        if path == urls.PANEL:
            await client.send_request("get", "/two")
        return result

    client._send_request_once = recover_after_probe
    await client.send_request("post", "/apply")

    client.login.assert_awaited_once()
    assert [item for item in seen if item[1] == "/apply"] == [
        ("post", "/apply", "old-token")
    ]


@pytest.mark.parametrize(
    ("method", "retry", "proves_expiry", "starts_cooldown"),
    [
        ("get", lambda: _Response(200), True, False),
        ("get", lambda: _Response(403), False, False),
        ("get", lambda: _Response(500), False, False),
        ("get", _EmptyResponse, False, True),
        ("head", _EmptyResponse, True, False),
    ],
)
async def test_only_a_successful_retry_proves_the_old_login_expired(
    method, retry, proves_expiry, starts_cooldown
):
    client = _client()
    _requests(
        client,
        lambda _m, _p, token: _Response(401) if token == "old-token" else retry(),
    )

    await client.send_request(method, "/two", raise_on_error=False)

    assert (0 in client._expired_generations) is proves_expiry
    assert (client._empty_reply_cooldown > 0) is starts_cooldown


async def test_cooldown_does_not_block_resending_after_a_proven_expiry():
    client = _client()

    async def recover_first():
        await client.send_request("get", "/two")
        await client.send_request("get", "/empty")

    def reply(_method, path, token):
        if token == "new-token":
            return _EmptyResponse() if path == "/empty" else _Response(200)
        if path != "/one":
            return _Response(401)
        response = _EmptyResponse()
        response._barrier = recover_first
        return response

    seen = _requests(client, reply)
    client._empty_reply_cooldown = float("inf")
    response = await client.send_request("put", "/one")

    assert await response.json() == {"ok": True}
    assert ("put", "/one", "new-token") in seen
    client.login.assert_awaited_once()


async def test_expiry_proof_survives_a_second_recovery():
    client = _client()
    valid = "token-2"
    logins = iter(["token-1", "token-2"])

    async def login():
        client._token = next(logins)

    client.login.side_effect = login

    async def recover_twice():
        nonlocal valid
        for valid in ("token-1", "token-2"):
            await client.send_request("get", "/two")

    def reply(_method, path, token):
        if path == "/one" and token == "old-token":
            response = _EmptyResponse()
            response._barrier = recover_twice
            return response
        return _Response(200 if token == valid else 401)

    seen = _requests(client, reply)
    response = await client.send_request("put", "/one")

    assert await response.json() == {"ok": True}
    assert seen[-1] == ("put", "/one", "token-2")
    assert client.login.await_count == 2
