"""Tests for how many times Client.send_request retries a failed request."""

from __future__ import annotations

from unittest.mock import AsyncMock

import aiohttp
import pytest

from custom_components.abode_security.abode.client import Client
from custom_components.abode_security.abode.exceptions import RateLimitException

CONNECTION_ERROR = aiohttp.ClientError("boom")
RATE_LIMIT_ERROR = RateLimitException((429, "slow down"))


@pytest.fixture(autouse=True)
def _no_backoff(monkeypatch: pytest.MonkeyPatch) -> None:
    """Skip the backoff waits."""
    monkeypatch.setattr(
        "custom_components.abode_security.abode.client.asyncio.sleep", AsyncMock()
    )


def _failing_client(error: BaseException, **kwargs: int) -> tuple[Client, AsyncMock]:
    """Return a client whose every request raises `error`, and its request mock."""
    client = Client("user@example.com", "hunter2", **kwargs)
    request = AsyncMock(side_effect=error)
    client._send_request = request
    client.login = AsyncMock()
    client._recreate_session = AsyncMock()
    return client, request


@pytest.mark.parametrize("error", [CONNECTION_ERROR, RATE_LIMIT_ERROR])
@pytest.mark.parametrize(
    ("kwargs", "attempts"),
    [
        pytest.param({"retry_count": 0}, 1, id="none"),
        pytest.param({"retry_count": 1}, 2, id="one"),
        pytest.param({"retry_count": 5}, 6, id="five"),
        pytest.param({"retry_count": -1}, 1, id="negative"),
        pytest.param({}, 4, id="default"),
    ],
)
async def test_retry_count_caps_retries_after_first_attempt(
    error: BaseException, kwargs: dict[str, int], attempts: int
) -> None:
    """The request is tried once plus retry_count times, then the error surfaces."""
    client, request = _failing_client(error, **kwargs)

    with pytest.raises(type(error)) as raised:
        await client.send_request("get", "/some/path")

    assert raised.value is error
    assert request.await_count == attempts
