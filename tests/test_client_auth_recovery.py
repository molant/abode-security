"""Recover rejected API credentials without a periodic login."""

import asyncio
from unittest.mock import AsyncMock, MagicMock

import pytest

from custom_components.abode_security.abode.client import Client
from custom_components.abode_security.abode.exceptions import (
    AuthenticationException,
    RateLimitException,
)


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


def _client():
    client = Client("user@example.com", "password")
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
