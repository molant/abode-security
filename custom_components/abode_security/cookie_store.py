"""Persist Abode authentication cookies in Home Assistant storage."""

from __future__ import annotations

import hashlib
import time
from email.utils import formatdate
from http.cookies import Morsel
from typing import Any

from aiohttp import CookieJar
from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store
from yarl import URL

from .const import DOMAIN

# Skip a write that would only extend expiry times by less than this: a server
# that extends them on every reply would otherwise cause a write per request.
_EXPIRY_TOLERANCE = 300


def _same_cookies(old: list[dict[str, Any]], new: list[dict[str, Any]]) -> bool:
    """Compare snapshots, ignoring small expiry extensions."""
    if len(old) != len(new):
        return False
    for before, after in zip(old, new, strict=True):
        if before | {"expires": None} != after | {"expires": None}:
            return False
        if before["expires"] is None or after["expires"] is None:
            if before["expires"] != after["expires"]:
                return False
        elif not 0 <= after["expires"] - before["expires"] < _EXPIRY_TOLERANCE:
            return False
    return True


class CookieStore:
    """Store one account's cookie jar with private file permissions."""

    def __init__(self, hass: HomeAssistant, username: str) -> None:
        account = hashlib.sha256(username.casefold().encode()).hexdigest()
        self._store: Store[dict[str, Any]] = Store(
            hass, 1, f"{DOMAIN}.cookies.{account}", private=True, atomic_writes=True
        )
        self._saved: list[dict[str, Any]] | None = None

    async def async_load(self) -> CookieJar:
        """Restore cookies, respecting host-only scope and absolute expiry."""
        jar = CookieJar()
        data = await self._store.async_load()
        if data is None:
            return jar

        for cookie in data["cookies"]:
            expiration = cookie["expires"]
            if expiration is not None and expiration <= time.time():
                continue
            morsel: Morsel[str] = Morsel()
            morsel.set(cookie["name"], cookie["value"], cookie["coded_value"])
            for name, value in cookie["attributes"].items():
                morsel[name] = value
            if cookie["host_only"]:
                morsel["domain"] = ""
            if expiration is not None:
                morsel["expires"] = formatdate(expiration, usegmt=True)
            domain = cookie["domain"]
            origin = URL.build(scheme="https", host=domain) if domain else URL()
            jar.update_cookies({morsel.key: morsel}, origin)
        return jar

    async def async_save(self, jar: CookieJar) -> None:
        """Save a snapshot of the jar without resetting relative expirations."""
        cookies = []
        # Iterating the jar expires stale cookies before taking the snapshot.
        list(jar)
        host_only = jar.host_only_cookies
        for (domain, path), group in jar.cookies.items():
            for name, morsel in group.items():
                key = (domain, path, name)
                cookies.append(
                    {
                        "domain": domain,
                        "name": name,
                        "value": morsel.value,
                        "coded_value": morsel.coded_value,
                        "attributes": {
                            attr: value
                            for attr, value in morsel.items()
                            if value and attr not in ("expires", "max-age")
                        },
                        "host_only": key in host_only,
                        # aiohttp has no public accessor for absolute expiry.
                        "expires": jar._expirations.get(key),
                    }
                )
        if self._saved is not None and _same_cookies(self._saved, cookies):
            return
        await self._store.async_save({"cookies": cookies})
        self._saved = cookies

    async def async_remove(self) -> None:
        """Remove cookies when the config entry is removed."""
        await self._store.async_remove()
        self._saved = None
