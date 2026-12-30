"""Runtime shared by every Abode account on one Home Assistant instance."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import CALLBACK_TYPE, HomeAssistant
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util
from homeassistant.util.hass_dict import HassKey

from . import snapshot
from .action_manager import ActionManager
from .action_trigger import ActionTriggerCoordinator
from .config_store import ConfigStore, valid_retention_days
from .const import CONF_SNAPSHOT_RETENTION_DAYS, DOMAIN, LOGGER

STORAGE_KEY_MIGRATIONS = "abode_security_migrations"
STORAGE_VERSION_MIGRATIONS = 1
MIGRATION_RETENTION = "retention"


class MigrationsStore:
    """Records which one-shot storage migrations have run.

    A legacy file is imported at most once, so a removed-then-re-added account
    does not bring back data from before the split.
    """

    def __init__(self, hass: HomeAssistant) -> None:
        """Initialize the store."""
        self._store: Store[Any] = Store(
            hass, STORAGE_VERSION_MIGRATIONS, STORAGE_KEY_MIGRATIONS
        )
        self._done: list[str] = []
        # Held by a migration across its is_done check and mark, which await.
        self.lock = asyncio.Lock()

    async def async_load(self) -> None:
        """Load the markers; missing or malformed data counts as none done."""
        data = await self._store.async_load()
        done = data.get("done") if isinstance(data, dict) else None
        if isinstance(done, list) and all(isinstance(name, str) for name in done):
            self._done = list(done)
            return
        if data is not None:
            LOGGER.warning("Ignoring malformed Abode migrations marker store")
        self._done = []

    def is_done(self, name: str) -> bool:
        """Return whether the named migration has run."""
        return name in self._done

    async def async_mark_done(self, name: str) -> None:
        """Record the named migration as run and persist immediately."""
        if name in self._done:
            return
        self._done.append(name)
        await self._store.async_save({"done": self._done})


@dataclass
class SharedRuntime:
    """Objects one per HA instance, held while any entry is set up."""

    action_manager: ActionManager
    trigger: ActionTriggerCoordinator
    config_store: ConfigStore
    migrations: MigrationsStore
    unsub_purge: CALLBACK_TYPE | None
    entry_ids: set[str] = field(default_factory=set)


DATA_SHARED: HassKey[SharedRuntime] = HassKey(DOMAIN)
DATA_SHARED_LOCK: HassKey[asyncio.Lock] = HassKey(f"{DOMAIN}_shared_lock")


def _teardown_step(description: str, step: Callable[[], object]) -> None:
    """Run one synchronous teardown step, logging instead of raising.

    See :func:`_async_teardown_step` for why nothing here may propagate.
    """
    try:
        step()
    except Exception:
        LOGGER.warning("Error during Abode teardown: %s", description, exc_info=True)


async def _async_teardown_step(description: str, step: Awaitable[object]) -> None:
    """Run one awaited teardown step, logging instead of raising.

    No step may skip the ones after it: ``cleanup()`` is what closes the aiohttp
    session, and the shared-runtime release is the last chance to drop the
    coordinator and purge timer. On the async_remove_entry path an escaping
    exception is worse than useless — HA swallows it and deletes the entry
    anyway, leaving a ghost schedule manager, action coordinator, SocketIO
    stream and purge timer behind with one ERROR line to show for it and no
    remaining exit short of a restart (#206).
    """
    try:
        await step
    except Exception:
        LOGGER.warning("Error during Abode teardown: %s", description, exc_info=True)


async def _async_migrate_retention(
    entry: ConfigEntry, config_store: ConfigStore, migrations: MigrationsStore
) -> None:
    """Copy the creating entry's legacy retention option into the ConfigStore once.

    entry.options keeps the value, so a downgrade still finds it.
    """
    if migrations.is_done(MIGRATION_RETENTION):
        return
    value = entry.options.get(CONF_SNAPSHOT_RETENTION_DAYS)
    # NumberSelector stored it as a float.
    if valid_retention_days(value):
        await config_store.async_set("snapshot_retention_days", int(value))
    await migrations.async_mark_done(MIGRATION_RETENTION)


def _async_start_purge_timer(
    hass: HomeAssistant, config_store: ConfigStore
) -> CALLBACK_TYPE:
    """Purge old snapshots daily and once now."""

    async def _purge_callback(now: datetime) -> None:
        # Read at each run so a config/set change applies without a reload.
        retention = int(config_store.get_config()["snapshot_retention_days"])
        snapshot_dir = Path(hass.config.path("www/abode_security_snapshots"))
        deleted = await snapshot.async_purge_old(
            snapshot_dir, retention_days=retention, now=now
        )
        if deleted:
            LOGGER.info("Purged %d snapshot(s) older than %d days", deleted, retention)

    unsub = async_track_time_interval(
        hass, _purge_callback, timedelta(days=1), cancel_on_shutdown=True
    )
    # Run once on startup so a long-offline instance doesn't wait 24h for first purge.
    hass.async_create_background_task(
        _purge_callback(dt_util.utcnow()), "abode_security_purge_startup"
    )
    return unsub


async def async_acquire_shared(
    hass: HomeAssistant, entry: ConfigEntry
) -> SharedRuntime:
    """Return the shared runtime, building it on first use, and hold a reference."""
    async with hass.data.setdefault(DATA_SHARED_LOCK, asyncio.Lock()):
        existing: SharedRuntime | None = hass.data.get(DATA_SHARED)
        if existing is not None:
            existing.entry_ids.add(entry.entry_id)
            return existing

        migrations = MigrationsStore(hass)
        await migrations.async_load()

        action_manager = ActionManager(hass)
        await action_manager.async_setup(migrations, entry.entry_id)

        config_store = ConfigStore(hass)
        await config_store.async_load()
        await _async_migrate_retention(entry, config_store, migrations)

        coordinator = ActionTriggerCoordinator(hass, action_manager, config_store)
        action_manager.set_trigger_coordinator(coordinator)
        await coordinator.async_start()

        shared = SharedRuntime(
            action_manager=action_manager,
            trigger=coordinator,
            config_store=config_store,
            migrations=migrations,
            unsub_purge=_async_start_purge_timer(hass, config_store),
            entry_ids={entry.entry_id},
        )
        hass.data[DATA_SHARED] = shared
        return shared


async def async_release_shared(hass: HomeAssistant, entry_id: str) -> None:
    """Drop an entry's reference; tear the runtime down after the last one.

    Safe to call for an id that holds no reference.
    """
    async with hass.data.setdefault(DATA_SHARED_LOCK, asyncio.Lock()):
        if (shared := hass.data.get(DATA_SHARED)) is None:
            return
        shared.entry_ids.discard(entry_id)
        if shared.entry_ids:
            return

        await _async_teardown_step(
            "action trigger coordinator stop", shared.trigger.async_stop()
        )
        if shared.unsub_purge is not None:
            _teardown_step("purge timer cancel", shared.unsub_purge)
        hass.data.pop(DATA_SHARED, None)
