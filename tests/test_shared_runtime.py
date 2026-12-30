"""Tests for the reference-counted shared runtime."""

from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, MagicMock, Mock, patch

import pytest
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.abode_security.config_store import ConfigStore
from custom_components.abode_security.const import DOMAIN
from custom_components.abode_security.shared_runtime import (
    DATA_SHARED,
    MigrationsStore,
    async_acquire_shared,
    async_release_shared,
)

_MODULE = "custom_components.abode_security.shared_runtime"


def _entry(hass: HomeAssistant, options: dict | None = None) -> MockConfigEntry:
    entry = MockConfigEntry(domain=DOMAIN, data={}, options=options or {})
    entry.add_to_hass(hass)
    return entry


@pytest.fixture(autouse=True)
def no_purge():
    """Keep the startup purge run off the filesystem."""
    with patch(f"{_MODULE}.snapshot.async_purge_old", AsyncMock(return_value=0)):
        yield


@pytest.fixture
def fake_coordinator():
    """Replace the coordinator class so its start/stop calls can be asserted."""
    instance = MagicMock()
    instance.async_start = AsyncMock()
    instance.async_stop = AsyncMock()
    with patch(f"{_MODULE}.ActionTriggerCoordinator", return_value=instance):
        yield instance


async def test_concurrent_acquires_build_one_runtime(hass: HomeAssistant) -> None:
    """Two entries setting up at once share one ActionManager."""

    async def _yielding_setup(*_args: object) -> None:
        # Yield so the second acquire runs while the first is mid-build.
        await asyncio.sleep(0)

    manager = MagicMock()
    manager.async_setup = AsyncMock(side_effect=_yielding_setup)
    with (
        patch(f"{_MODULE}.ActionManager", return_value=manager) as manager_cls,
        patch(f"{_MODULE}.ActionTriggerCoordinator") as coordinator_cls,
    ):
        coordinator_cls.return_value.async_start = AsyncMock()
        first, second = await asyncio.gather(
            async_acquire_shared(hass, _entry(hass)),
            async_acquire_shared(hass, _entry(hass)),
        )

    assert manager_cls.call_count == 1
    assert first is second
    assert len(first.entry_ids) == 2
    assert first.unsub_purge is not None
    first.unsub_purge()


@pytest.mark.usefixtures("fake_coordinator")
async def test_acquire_imports_legacy_actions_onto_the_creating_entry(
    hass: HomeAssistant,
) -> None:
    """The action manager gets the marker store and the creating entry's id."""
    manager = MagicMock()
    manager.async_setup = AsyncMock()
    entry = _entry(hass)
    with patch(f"{_MODULE}.ActionManager", return_value=manager):
        shared = await async_acquire_shared(hass, entry)

    manager.async_setup.assert_awaited_once_with(shared.migrations, entry.entry_id)
    await async_release_shared(hass, entry.entry_id)


async def test_release_stops_coordinator_only_after_last_entry(
    hass: HomeAssistant, fake_coordinator: MagicMock
) -> None:
    """The coordinator outlives the first release and stops on the last."""
    entry_a, entry_b = _entry(hass), _entry(hass)
    await async_acquire_shared(hass, entry_a)
    await async_acquire_shared(hass, entry_b)

    await async_release_shared(hass, entry_a.entry_id)
    fake_coordinator.async_stop.assert_not_called()
    assert DATA_SHARED in hass.data

    await async_release_shared(hass, entry_b.entry_id)
    fake_coordinator.async_stop.assert_awaited_once()
    assert DATA_SHARED not in hass.data


async def test_double_release_keeps_other_holder(
    hass: HomeAssistant, fake_coordinator: MagicMock
) -> None:
    """Releasing one id twice must not drop the reference another id holds."""
    entry_a, entry_b = _entry(hass), _entry(hass)
    await async_acquire_shared(hass, entry_a)
    shared = await async_acquire_shared(hass, entry_b)

    await async_release_shared(hass, entry_a.entry_id)
    await async_release_shared(hass, entry_a.entry_id)

    fake_coordinator.async_stop.assert_not_called()
    assert hass.data[DATA_SHARED] is shared
    assert shared.entry_ids == {entry_b.entry_id}

    await async_release_shared(hass, entry_b.entry_id)


async def test_release_without_runtime_is_a_no_op(hass: HomeAssistant) -> None:
    """Release tolerates a runtime that was never built or already dropped."""
    await async_release_shared(hass, "missing")
    assert DATA_SHARED not in hass.data


async def test_coordinator_stop_failure_still_cancels_purge(
    hass: HomeAssistant, fake_coordinator: MagicMock
) -> None:
    """A failing teardown step must not skip the purge-timer cancel."""
    entry = _entry(hass)
    shared = await async_acquire_shared(hass, entry)
    real_unsub = shared.unsub_purge
    assert real_unsub is not None
    unsub = Mock(side_effect=real_unsub)
    shared.unsub_purge = unsub
    fake_coordinator.async_stop.side_effect = RuntimeError("boom")

    await async_release_shared(hass, entry.entry_id)

    unsub.assert_called_once()
    assert DATA_SHARED not in hass.data


class TestMigrationsStore:
    """The marker store that records which one-shot migrations ran."""

    async def test_missing_file_counts_as_empty(self, hass: HomeAssistant) -> None:
        store = MigrationsStore(hass)
        await store.async_load()
        assert not store.is_done("schedules")

    async def test_mark_done_persists(self, hass: HomeAssistant, hass_storage) -> None:
        store = MigrationsStore(hass)
        await store.async_load()
        await store.async_mark_done("schedules")
        await store.async_mark_done("schedules")

        assert hass_storage["abode_security_migrations"]["data"] == {
            "done": ["schedules"]
        }
        reloaded = MigrationsStore(hass)
        await reloaded.async_load()
        assert reloaded.is_done("schedules")
        assert not reloaded.is_done("retention")

    @pytest.mark.parametrize(
        "data", [["schedules"], {"done": "schedules"}, {"done": [1, "x"]}]
    )
    async def test_corrupt_data_counts_as_empty(
        self,
        hass: HomeAssistant,
        hass_storage,
        caplog: pytest.LogCaptureFixture,
        data: object,
    ) -> None:
        hass_storage["abode_security_migrations"] = {
            "version": 1,
            "key": "abode_security_migrations",
            "data": data,
        }
        store = MigrationsStore(hass)
        await store.async_load()

        assert not store.is_done("schedules")
        assert "migrations" in caplog.text


class TestRetentionMigration:
    """snapshot_retention_days moves from entry.options to the ConfigStore once."""

    async def test_options_value_copied_once(self, hass: HomeAssistant) -> None:
        entry = _entry(hass, options={"snapshot_retention_days": 7.0})
        shared = await async_acquire_shared(hass, entry)

        assert shared.config_store.get_config()["snapshot_retention_days"] == 7
        assert shared.migrations.is_done("retention")
        assert entry.options == {"snapshot_retention_days": 7.0}

        # Restart: the runtime is rebuilt and the options now say 14.
        await async_release_shared(hass, entry.entry_id)
        hass.config_entries.async_update_entry(
            entry, options={"snapshot_retention_days": 14}
        )
        shared = await async_acquire_shared(hass, entry)

        assert shared.config_store.get_config()["snapshot_retention_days"] == 7
        await async_release_shared(hass, entry.entry_id)

    @pytest.mark.parametrize("value", [None, "7", 0, 400, float("nan")])
    async def test_unusable_options_value_keeps_the_default(
        self, hass: HomeAssistant, value: object
    ) -> None:
        options = {} if value is None else {"snapshot_retention_days": value}
        shared = await async_acquire_shared(hass, _entry(hass, options=options))

        assert shared.config_store.get_config()["snapshot_retention_days"] == 30
        assert shared.migrations.is_done("retention")
        await async_release_shared(hass, next(iter(shared.entry_ids)))


class TestConfigStoreRetention:
    @pytest.mark.parametrize("days", [0, 366])
    async def test_out_of_range_rejected(self, hass: HomeAssistant, days: int) -> None:
        store = ConfigStore(hass)
        await store.async_load()

        with pytest.raises(ValueError, match="snapshot_retention_days"):
            await store.async_set("snapshot_retention_days", days)
        with pytest.raises(ValueError, match="snapshot_retention_days"):
            await store.async_update(snapshot_retention_days=days)
        assert store.get_config()["snapshot_retention_days"] == 30
