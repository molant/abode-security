"""Tests for scheduling/store.py."""

from __future__ import annotations

import asyncio
import json
from datetime import UTC, datetime
from unittest.mock import patch

import pytest

from custom_components.abode_security.const import (
    DOMAIN,
    MAX_SCHEDULES,
    REPAIR_ISSUE_CORRUPT_SCHEDULES,
)
from custom_components.abode_security.scheduling.models import ScheduledPair
from custom_components.abode_security.shared_runtime import MigrationsStore

from .common import make_schedules_store as _store

_NOW = datetime(2026, 5, 26, 21, 59, 0, tzinfo=UTC)
_ENTRY_A = "test-entry"  # make_schedules_store's default
_ENTRY_B = "entry-b"
_ISSUE_A = f"{REPAIR_ISSUE_CORRUPT_SCHEDULES}_{_ENTRY_A}"
_LEGACY_KEY = "abode_security_schedules"


def _legacy_file(*pairs: ScheduledPair) -> dict:
    return {
        "version": 1,
        "minor_version": 1,
        "key": _LEGACY_KEY,
        "data": {"schedules": {p.id: p.to_dict() for p in pairs}},
    }


def _pair(
    pair_id: str = "test-id", arm: str = "22:00", disarm: str = "06:00"
) -> ScheduledPair:
    return ScheduledPair(
        id=pair_id,
        name="Test",
        weekdays=["mon"],
        arm_time=arm,
        disarm_time=disarm,
        created_at=_NOW,
    )


@pytest.mark.usefixtures("mock_abode")
class TestSchedulesStore:
    async def test_save_and_reload(self, hass) -> None:
        """Save → reload preserves state."""
        store = _store(hass)
        await store.async_load()
        pair = _pair()
        await store.async_add(pair)

        store2 = _store(hass)
        await store2.async_load()
        result = store2.get("test-id")
        assert result is not None
        assert result.id == "test-id"
        assert result.arm_time == "22:00"

    async def test_whole_file_corruption(self, hass) -> None:
        """Root is a list → empty store + repair issue with count=None."""
        store = _store(hass)
        with patch.object(store._store, "async_load", return_value=[1, 2, 3]):
            await store.async_load()

        assert store.get_all() == []

        from homeassistant.helpers import issue_registry as ir

        issues = ir.async_get(hass)
        assert issues.async_get_issue(DOMAIN, _ISSUE_A) is not None

    async def test_per_record_corruption(self, hass) -> None:
        """One bad record in a 3-record file → 2 loaded, repair issue with count=1."""
        good1 = _pair("id-1")
        good2 = _pair("id-2", arm="08:00", disarm="17:00")
        bad = {"id": "id-3", "broken": True}

        fake_data = {
            "schedules": {
                "id-1": good1.to_dict(),
                "id-2": good2.to_dict(),
                "id-3": bad,
            }
        }
        store = _store(hass)
        with patch.object(store._store, "async_load", return_value=fake_data):
            await store.async_load()

        assert len(store.get_all()) == 2
        ids = {p.id for p in store.get_all()}
        assert ids == {"id-1", "id-2"}

        from homeassistant.helpers import issue_registry as ir

        issues = ir.async_get(hass)
        issue = issues.async_get_issue(DOMAIN, _ISSUE_A)
        assert issue is not None
        assert issue.translation_placeholders == {"count": "1"}

    async def test_clean_load_clears_issue(self, hass) -> None:
        """A clean load after a corrupt load deletes the repair issue."""
        store = _store(hass)
        with patch.object(store._store, "async_load", return_value=[1, 2, 3]):
            await store.async_load()

        from homeassistant.helpers import issue_registry as ir

        issues = ir.async_get(hass)
        assert issues.async_get_issue(DOMAIN, _ISSUE_A) is not None

        store2 = _store(hass)
        pair = _pair()
        # Manually set internal state to simulate a prior save with valid data.
        store2._schedules = {pair.id: pair}
        await store2.async_save()

        store3 = _store(hass)
        await store3.async_load()
        assert issues.async_get_issue(DOMAIN, _ISSUE_A) is None

    async def test_max_schedules_cap(self, hass) -> None:
        """Adding beyond MAX_SCHEDULES raises ValueError."""
        store = _store(hass)
        await store.async_load()

        for i in range(MAX_SCHEDULES):
            arm_h = i % 12
            disarm_h = (arm_h + 1) % 24
            arm_t = f"{arm_h:02d}:00"
            disarm_t = f"{disarm_h:02d}:30"
            if arm_t == disarm_t:
                disarm_t = f"{disarm_h:02d}:45"
            p = _pair(f"id-{i}", arm=arm_t, disarm=disarm_t)
            await store.async_add(p)

        assert len(store.get_all()) == MAX_SCHEDULES

        with pytest.raises(ValueError, match="limit"):
            await store.async_add(_pair("id-overflow", arm="23:00", disarm="23:30"))

    async def test_cap_edge_update_at_capacity_succeeds(self, hass) -> None:
        """Updating an existing record at capacity does not raise."""
        store = _store(hass)
        await store.async_load()

        for i in range(MAX_SCHEDULES):
            arm_h = i % 12
            disarm_h = (arm_h + 1) % 24
            arm_t = f"{arm_h:02d}:00"
            disarm_t = f"{disarm_h:02d}:30"
            p = _pair(f"id-{i}", arm=arm_t, disarm=disarm_t)
            await store.async_add(p)

        existing = store.get("id-0")
        assert existing is not None
        updated = ScheduledPair(
            id="id-0",
            name="Updated",
            weekdays=["tue"],
            arm_time=existing.arm_time,
            disarm_time=existing.disarm_time,
            created_at=existing.created_at,
        )
        await store.async_add(updated)  # Should not raise because id already exists
        assert store.get("id-0").name == "Updated"


class TestPerAccountStore:
    """Each account has its own file; the legacy file is imported once."""

    async def test_legacy_file_imported_once_and_left_untouched(
        self, hass, hass_storage
    ) -> None:
        hass_storage[_LEGACY_KEY] = _legacy_file(_pair("legacy-1"))
        legacy_before = json.dumps(hass_storage[_LEGACY_KEY], sort_keys=True)
        migrations = MigrationsStore(hass)
        await migrations.async_load()

        store = _store(hass, migrations=migrations)
        await store.async_load()

        assert [p.id for p in store.get_all()] == ["legacy-1"]
        per_entry = hass_storage[f"{_LEGACY_KEY}.{_ENTRY_A}"]["data"]
        assert list(per_entry["schedules"]) == ["legacy-1"]
        assert json.dumps(hass_storage[_LEGACY_KEY], sort_keys=True) == legacy_before
        assert migrations.is_done("schedules")

    async def test_legacy_file_not_reimported_once_marked(
        self, hass, hass_storage
    ) -> None:
        """Remove-then-re-add: without the marker the old pairs would return."""
        hass_storage[_LEGACY_KEY] = _legacy_file(_pair("legacy-1"))
        migrations = MigrationsStore(hass)
        await migrations.async_load()
        await migrations.async_mark_done("schedules")

        store = _store(hass, migrations=migrations)
        await store.async_load()

        assert store.get_all() == []
        assert f"{_LEGACY_KEY}.{_ENTRY_A}" not in hass_storage

    async def test_concurrent_first_loads_import_legacy_once(
        self, hass, hass_storage
    ) -> None:
        hass_storage[_LEGACY_KEY] = _legacy_file(_pair("legacy-1"))
        migrations = MigrationsStore(hass)
        await migrations.async_load()
        store_a = _store(hass, _ENTRY_A, migrations)
        store_b = _store(hass, _ENTRY_B, migrations)

        # The mocked storage never suspends; a real save does disk I/O, and
        # that suspension is where the other account could slip in.
        def _yielding(store):
            real_save = store._store.async_save

            async def _save(data):
                await asyncio.sleep(0)
                await real_save(data)

            return _save

        with (
            patch.object(store_a._store, "async_save", _yielding(store_a)),
            patch.object(store_b._store, "async_save", _yielding(store_b)),
        ):
            await asyncio.gather(store_a.async_load(), store_b.async_load())

        assert len(store_a.get_all()) + len(store_b.get_all()) == 1

    async def test_clean_load_of_one_account_keeps_the_others_issue(self, hass) -> None:
        from homeassistant.helpers import issue_registry as ir

        store_a = _store(hass, _ENTRY_A)
        with patch.object(store_a._store, "async_load", return_value=[1, 2, 3]):
            await store_a.async_load()
        await _store(hass, _ENTRY_B).async_load()

        assert ir.async_get(hass).async_get_issue(DOMAIN, _ISSUE_A) is not None

    async def test_clean_load_clears_the_pre_upgrade_issue(self, hass) -> None:
        from homeassistant.helpers import issue_registry as ir

        ir.async_create_issue(
            hass,
            DOMAIN,
            REPAIR_ISSUE_CORRUPT_SCHEDULES,
            is_fixable=False,
            severity=ir.IssueSeverity.ERROR,
            translation_key=REPAIR_ISSUE_CORRUPT_SCHEDULES,
        )
        await _store(hass).async_load()

        issues = ir.async_get(hass)
        assert issues.async_get_issue(DOMAIN, REPAIR_ISSUE_CORRUPT_SCHEDULES) is None
