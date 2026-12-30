"""Tests for the one-time import of v1 actions into the v2 targets store."""

import copy
from datetime import UTC, datetime
from unittest.mock import MagicMock, patch

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.abode_security.action_manager import (
    STORAGE_KEY,
    STORAGE_KEY_V2,
    STORAGE_VERSION,
    ActionManager,
    ActionTarget,
)
from custom_components.abode_security.action_migration import convert_v1_records
from custom_components.abode_security.const import DOMAIN, MAX_TARGETS
from custom_components.abode_security.shared_runtime import MigrationsStore

from .common import register_alarm_switch

PANIC_SWITCH = "switch.abode_alarm_panic_alarm"
ISSUE_UNRESOLVED = "action_migration_alarm_unresolved"
ISSUE_DROPPED = "action_migration_records_dropped"
ISSUE_TRUNCATED = "action_migration_targets_truncated"


def _v1_record(
    action_id: str,
    *,
    modes: list[str],
    alarm_entity_ids: list[str],
    name: str | None = None,
) -> dict:
    """Build an action record in the v1 storage shape."""
    return {
        "id": action_id,
        "name": name or f"Action {action_id}",
        "modes": modes,
        "sensor_entity_ids": ["binary_sensor.door"],
        "alarm_entity_ids": alarm_entity_ids,
        "enabled": False,
        "delay_seconds": 15,
        "last_triggered": "2026-01-02T03:04:05+00:00",
        "trigger_count": 7,
        "last_outcome": "partial",
    }


def _seed_legacy(hass_storage, *records: dict) -> None:
    hass_storage[STORAGE_KEY] = {
        "version": STORAGE_VERSION,
        "key": STORAGE_KEY,
        "data": {"actions": {record["id"]: record for record in records}},
    }


@pytest.fixture
def entry_a(hass: HomeAssistant) -> MockConfigEntry:
    """Account A, owning the panic switch under today's unique_id format."""
    entry = MockConfigEntry(domain=DOMAIN, entry_id="entry-a")
    entry.add_to_hass(hass)
    register_alarm_switch(
        hass, entry, "PANIC", entity_id=PANIC_SWITCH, unique_id_prefix="area_1"
    )
    return entry


async def _migrations(hass: HomeAssistant) -> MigrationsStore:
    migrations = MigrationsStore(hass)
    await migrations.async_load()
    return migrations


@pytest.mark.usefixtures("entry_a")
class TestConvertV1Records:
    """convert_v1_records maps each v1 action onto targets."""

    async def test_alarm_entity_becomes_a_target_on_its_own_entry(self, hass) -> None:
        raw = {
            "actions": {
                "a1": _v1_record("a1", modes=["away"], alarm_entity_ids=[PANIC_SWITCH])
            }
        }

        actions, unresolved, _, _ = convert_v1_records(hass, raw, "default-entry")

        assert unresolved == []
        assert [a.targets for a in actions] == [
            [ActionTarget("entry-a", "PANIC", ["away"])]
        ]

    async def test_notification_only_action_becomes_an_event_only_target(
        self, hass
    ) -> None:
        raw = {
            "actions": {
                "n1": _v1_record("n1", modes=["home", "away"], alarm_entity_ids=[])
            }
        }

        actions, unresolved, _, _ = convert_v1_records(hass, raw, "default-entry")

        assert unresolved == []
        assert actions[0].targets == [
            ActionTarget("default-entry", None, ["home", "away"])
        ]

    async def test_unresolved_alarm_falls_back_to_event_only(self, hass) -> None:
        raw = {
            "actions": {
                "u1": _v1_record(
                    "u1",
                    name="Gone",
                    modes=["away"],
                    alarm_entity_ids=["switch.not_registered"],
                )
            }
        }

        actions, unresolved, _, _ = convert_v1_records(hass, raw, "default-entry")

        assert unresolved == ["Gone"]
        assert actions[0].targets == [ActionTarget("default-entry", None, ["away"])]

    async def test_resolved_alarms_are_kept_and_deduplicated(self, hass) -> None:
        raw = {
            "actions": {
                "d1": _v1_record(
                    "d1",
                    name="Mixed",
                    modes=["away"],
                    alarm_entity_ids=[PANIC_SWITCH, "switch.siren", PANIC_SWITCH],
                )
            }
        }

        actions, unresolved, _, _ = convert_v1_records(hass, raw, "default-entry")

        assert unresolved == ["Mixed"]
        assert actions[0].targets == [ActionTarget("entry-a", "PANIC", ["away"])]

    async def test_targets_beyond_max_are_cut_and_reported(self, hass) -> None:
        """The v2 loader drops a record over MAX_TARGETS, so never write one."""
        switches = []
        for index in range(MAX_TARGETS + 1):
            entry = MockConfigEntry(domain=DOMAIN, entry_id=f"many-{index}")
            entry.add_to_hass(hass)
            switches.append(register_alarm_switch(hass, entry, "PANIC"))
        raw = {
            "actions": {
                "m1": _v1_record(
                    "m1", name="Many", modes=["away"], alarm_entity_ids=switches
                )
            }
        }

        actions, unresolved, truncated, _ = convert_v1_records(hass, raw, "x")

        assert len(actions[0].targets) == MAX_TARGETS
        assert truncated == ["Many"]
        assert unresolved == []

    async def test_run_history_fields_are_carried_over(self, hass) -> None:
        record = _v1_record("h1", modes=["away"], alarm_entity_ids=[PANIC_SWITCH])

        actions, _, _, _ = convert_v1_records(hass, {"actions": {"h1": record}}, "x")

        action = actions[0]
        assert action.id == "h1"
        assert action.name == record["name"]
        assert action.sensor_entity_ids == ["binary_sensor.door"]
        assert action.enabled is False
        assert action.delay_seconds == 15
        assert action.last_triggered == datetime(2026, 1, 2, 3, 4, 5, tzinfo=UTC)
        assert action.trigger_count == 7
        assert action.last_outcome == "partial"

    async def test_records_failing_v1_validation_are_skipped(self, hass) -> None:
        bad = _v1_record("bad", modes=["bogus"], alarm_entity_ids=[])
        good = _v1_record("good", modes=["home"], alarm_entity_ids=[])

        actions, _, _, dropped = convert_v1_records(
            hass, {"actions": {"bad": bad, "good": good}}, "x"
        )

        assert [a.id for a in actions] == ["good"]
        assert dropped == "1"


@pytest.mark.usefixtures("entry_a")
class TestLegacyImport:
    """ActionManager.async_setup imports the legacy file once and never writes it."""

    async def test_import_saves_v2_marks_done_and_leaves_legacy_untouched(
        self, hass, hass_storage
    ) -> None:
        _seed_legacy(
            hass_storage,
            _v1_record("a1", modes=["away"], alarm_entity_ids=[PANIC_SWITCH]),
        )
        legacy_before = copy.deepcopy(hass_storage[STORAGE_KEY])
        migrations = await _migrations(hass)

        manager = ActionManager(hass)
        await manager.async_setup(migrations, "entry-a")
        await hass.async_block_till_done()

        assert hass_storage[STORAGE_KEY] == legacy_before
        assert migrations.is_done("actions")
        stored = hass_storage[STORAGE_KEY_V2]["data"]["actions"]["a1"]
        assert stored["targets"] == [
            {"config_entry_id": "entry-a", "alarm_type": "PANIC", "modes": ["away"]}
        ]
        assert "modes" not in stored
        assert [a.id for a in await manager.async_get_all()] == ["a1"]

    async def test_unresolved_alarm_raises_the_migration_issue(
        self, hass, hass_storage
    ) -> None:
        _seed_legacy(
            hass_storage,
            _v1_record(
                "u1", name="Gone", modes=["away"], alarm_entity_ids=["switch.nope"]
            ),
        )

        manager = ActionManager(hass)
        await manager.async_setup(await _migrations(hass), "entry-a")

        issue = ir.async_get(hass).async_get_issue(DOMAIN, ISSUE_UNRESOLVED)
        assert issue is not None
        assert issue.severity is ir.IssueSeverity.WARNING
        assert not issue.is_fixable
        assert "Gone" in issue.translation_placeholders["actions"]

    async def test_cut_targets_raise_their_own_issue_not_the_unresolved_one(
        self, hass, hass_storage
    ) -> None:
        """Every alarm resolved, so "not a registered switch" would be wrong."""
        switches = []
        for index in range(MAX_TARGETS + 1):
            entry = MockConfigEntry(domain=DOMAIN, entry_id=f"many-{index}")
            entry.add_to_hass(hass)
            switches.append(register_alarm_switch(hass, entry, "PANIC"))
        _seed_legacy(
            hass_storage,
            _v1_record("m1", name="Many", modes=["away"], alarm_entity_ids=switches),
        )

        manager = ActionManager(hass)
        await manager.async_setup(await _migrations(hass), "entry-a")

        issues = ir.async_get(hass)
        assert issues.async_get_issue(DOMAIN, ISSUE_UNRESOLVED) is None
        issue = issues.async_get_issue(DOMAIN, ISSUE_TRUNCATED)
        assert issue is not None
        assert issue.severity is ir.IssueSeverity.WARNING
        assert not issue.is_fixable
        assert issue.translation_placeholders == {
            "actions": "Many",
            "max": str(MAX_TARGETS),
        }

    async def test_second_setup_does_not_read_the_legacy_file(
        self, hass, hass_storage
    ) -> None:
        _seed_legacy(
            hass_storage, _v1_record("a1", modes=["away"], alarm_entity_ids=[])
        )
        migrations = await _migrations(hass)
        await ActionManager(hass).async_setup(migrations, "entry-a")
        await hass.async_block_till_done()

        legacy_store = MagicMock()
        with patch(
            "custom_components.abode_security.action_migration.Store",
            return_value=legacy_store,
        ):
            manager = ActionManager(hass)
            await manager.async_setup(migrations, "entry-a")

        legacy_store.async_load.assert_not_called()
        assert [a.id for a in await manager.async_get_all()] == ["a1"]

    async def test_dropped_records_issue_survives_the_next_setup(
        self, hass, hass_storage
    ) -> None:
        """The clean v2 load must not clear the only notice of the loss."""
        _seed_legacy(
            hass_storage,
            _v1_record("bad", modes=["bogus"], alarm_entity_ids=[]),
            _v1_record("good", modes=["home"], alarm_entity_ids=[]),
        )
        migrations = await _migrations(hass)
        await ActionManager(hass).async_setup(migrations, "entry-a")
        await hass.async_block_till_done()

        manager = ActionManager(hass)
        await manager.async_setup(migrations, "entry-a")

        issue = ir.async_get(hass).async_get_issue(DOMAIN, ISSUE_DROPPED)
        assert issue is not None
        assert issue.translation_placeholders == {"count": "1"}
        assert [a.id for a in await manager.async_get_all()] == ["good"]

    @pytest.mark.parametrize("data", [["not", "a", "dict"], {"actions": ["nope"]}])
    async def test_unreadable_legacy_file_is_reported_and_not_retried(
        self, hass, hass_storage, data
    ) -> None:
        hass_storage[STORAGE_KEY] = {
            "version": STORAGE_VERSION,
            "key": STORAGE_KEY,
            "data": data,
        }
        migrations = await _migrations(hass)

        manager = ActionManager(hass)
        await manager.async_setup(migrations, "entry-a")
        await hass.async_block_till_done()

        assert migrations.is_done("actions")
        assert hass_storage[STORAGE_KEY_V2]["data"] == {"actions": {}}
        assert hass_storage[STORAGE_KEY]["data"] == data
        issue = ir.async_get(hass).async_get_issue(DOMAIN, ISSUE_DROPPED)
        assert issue is not None
        assert issue.translation_placeholders == {"count": "all"}

    async def test_marker_set_skips_import_even_without_v2(
        self, hass, hass_storage
    ) -> None:
        """A removed-then-re-added account must not resurrect legacy actions."""
        _seed_legacy(
            hass_storage, _v1_record("a1", modes=["away"], alarm_entity_ids=[])
        )
        migrations = await _migrations(hass)
        await migrations.async_mark_done("actions")

        manager = ActionManager(hass)
        await manager.async_setup(migrations, "entry-a")

        assert await manager.async_get_all() == []
