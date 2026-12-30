"""Tests for the action manager module."""

import logging
from datetime import UTC, datetime

import pytest
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir
from pytest_homeassistant.common import MockConfigEntry

from custom_components.abode_security.action_manager import (
    REPAIR_ISSUE_CORRUPT_ACTIONS,
    STORAGE_KEY_V2,
    STORAGE_VERSION,
    AbodeAction,
    ActionManager,
    ActionStore,
    ActionTarget,
)
from custom_components.abode_security.const import DOMAIN, MAX_TARGETS
from custom_components.abode_security.helpers import alarm_switch_entity_id

from .common import register_alarm_switch, target


async def _inject_stored_action(
    manager: ActionManager,
    *,
    id: str,  # noqa: A002 - matches the AbodeAction field name
    name: str,
    targets: list[dict],
) -> None:
    """Write a record straight to the store, bypassing manager validation.

    `async_create` rejects alarm targets that can never fire (#193), so the
    only way to get one into storage is the way a real one gets there: a
    restored backup, a hand-edited storage file, or an account whose switch
    went away after the action was saved. Kept in one place so the
    private-attribute reach isn't scattered across tests.
    """
    await manager._store.async_add(
        AbodeAction(
            id=id,
            name=name,
            sensor_entity_ids=["binary_sensor.motion"],
            targets=[ActionTarget.from_dict(t) for t in targets],
        )
    )


def _last_target(**overrides) -> dict:
    """Return one stored per-target result, as the event reports it."""
    return {
        "config_entry_id": "entry-a",
        "panel_entity_id": "alarm_control_panel.abode_alarm",
        "mode": "away",
        "alarm_type": "PANIC",
        "outcome": "armed",
        **overrides,
    }


def _entry(hass, entry_id: str) -> MockConfigEntry:
    """Return the Abode config entry with this id, adding it if absent."""
    if (existing := hass.config_entries.async_get_entry(entry_id)) is not None:
        return existing
    entry = MockConfigEntry(domain=DOMAIN, entry_id=entry_id)
    entry.add_to_hass(hass)
    return entry


@pytest.fixture
def abode_entries(hass) -> None:
    """Configure the accounts targets name; create rejects unknown ones."""
    for entry_id in ("entry-a", "entry-b"):
        _entry(hass, entry_id)


def _targets(alarm_type: str | None = "PANIC", modes: list[str] | None = None):
    """Build entry-a's one-target list as AbodeAction takes it."""
    return [ActionTarget.from_dict(target("entry-a", alarm_type, modes=modes))]


class TestAbodeAction:
    """Tests for AbodeAction dataclass."""

    def test_action_creation_defaults(self) -> None:
        """Test AbodeAction creation with default values."""
        action = AbodeAction(
            id="uuid-1",
            name="Test Action",
            sensor_entity_ids=["binary_sensor.door"],
            targets=_targets(modes=["home"]),
        )
        assert action.enabled is True
        assert action.delay_seconds == 0
        assert action.last_triggered is None
        assert action.trigger_count == 0

    def test_action_creation_all_fields(self) -> None:
        """Test AbodeAction creation with all fields specified."""
        now = datetime.now(UTC)
        action = AbodeAction(
            id="uuid-2",
            name="Full Action",
            sensor_entity_ids=["binary_sensor.door", "binary_sensor.window"],
            targets=[
                ActionTarget("entry-a", "PANIC", ["home", "away"]),
                ActionTarget("entry-a", "MEDICAL", ["home", "away"]),
            ],
            enabled=False,
            delay_seconds=30,
            last_triggered=now,
            trigger_count=5,
        )
        assert action.id == "uuid-2"
        assert action.name == "Full Action"
        assert action.sensor_entity_ids == [
            "binary_sensor.door",
            "binary_sensor.window",
        ]
        assert [t.alarm_type for t in action.targets] == ["PANIC", "MEDICAL"]
        assert action.targets[0].modes == ["home", "away"]
        assert action.enabled is False
        assert action.delay_seconds == 30
        assert action.last_triggered == now
        assert action.trigger_count == 5

    def test_action_to_dict(self) -> None:
        """Test AbodeAction serialization to dict."""
        action = AbodeAction(
            id="uuid-1",
            name="Test Action",
            sensor_entity_ids=["binary_sensor.door"],
            targets=_targets(modes=["home", "away"]),
        )
        d = action.to_dict()
        assert d["id"] == "uuid-1"
        assert d["name"] == "Test Action"
        assert "modes" not in d
        assert "alarm_entity_ids" not in d
        assert d["targets"] == [target("entry-a", "PANIC", modes=["home", "away"])]
        assert d["sensor_entity_ids"] == ["binary_sensor.door"]
        assert d["enabled"] is True
        assert d["delay_seconds"] == 0
        assert d["last_triggered"] is None
        assert d["trigger_count"] == 0

    def test_action_to_dict_with_datetime(self) -> None:
        """Test AbodeAction serialization with datetime converts to ISO format."""
        now = datetime.now(UTC)
        action = AbodeAction(
            id="uuid-1",
            name="Test Action",
            sensor_entity_ids=["binary_sensor.door"],
            targets=_targets(modes=["home"]),
            last_triggered=now,
        )
        d = action.to_dict()
        assert isinstance(d["last_triggered"], str)
        assert d["last_triggered"] == now.isoformat()

    def test_action_from_dict(self) -> None:
        """Test AbodeAction deserialization from dict."""
        d = {
            "id": "uuid-1",
            "name": "Test Action",
            "sensor_entity_ids": ["binary_sensor.door"],
            "targets": [target("entry-a", "PANIC", modes=["home", "away"])],
            "enabled": True,
            "delay_seconds": 10,
            "last_triggered": None,
            "trigger_count": 3,
        }
        action = AbodeAction.from_dict(d)
        assert action.id == "uuid-1"
        assert action.name == "Test Action"
        assert action.targets == _targets(modes=["home", "away"])
        assert action.sensor_entity_ids == ["binary_sensor.door"]
        assert action.enabled is True
        assert action.delay_seconds == 10
        assert action.last_triggered is None
        assert action.trigger_count == 3

    def test_action_from_dict_with_datetime_string(self) -> None:
        """Test AbodeAction deserialization parses ISO datetime string."""
        now = datetime.now(UTC)
        d = {
            "id": "uuid-1",
            "name": "Test Action",
            "sensor_entity_ids": ["binary_sensor.door"],
            "targets": [target("entry-a", "PANIC", modes=["home"])],
            "enabled": True,
            "delay_seconds": 0,
            "last_triggered": now.isoformat(),
            "trigger_count": 0,
        }
        action = AbodeAction.from_dict(d)
        assert action.last_triggered is not None
        assert isinstance(action.last_triggered, datetime)
        # Compare timestamps (allowing for microsecond precision differences)
        assert abs((action.last_triggered - now).total_seconds()) < 0.001

    def test_action_round_trip(self) -> None:
        """Test AbodeAction serialization round-trip (to_dict then from_dict)."""
        now = datetime.now(UTC)
        original = AbodeAction(
            id="uuid-roundtrip",
            name="Roundtrip Test",
            sensor_entity_ids=["binary_sensor.door", "binary_sensor.motion"],
            targets=_targets(modes=["standby", "home", "away"]),
            enabled=False,
            delay_seconds=45,
            last_triggered=now,
            trigger_count=10,
        )
        restored = AbodeAction.from_dict(original.to_dict())
        assert restored.id == original.id
        assert restored.name == original.name
        assert restored.sensor_entity_ids == original.sensor_entity_ids
        assert restored.targets == original.targets
        assert restored.enabled == original.enabled
        assert restored.delay_seconds == original.delay_seconds
        assert restored.trigger_count == original.trigger_count
        # Compare timestamps
        assert original.last_triggered is not None
        assert restored.last_triggered is not None
        assert (
            abs((restored.last_triggered - original.last_triggered).total_seconds())
            < 0.001
        )


@pytest.mark.usefixtures("mock_abode")
class TestActionStore:
    """Tests for ActionStore class."""

    async def test_store_init(self, hass) -> None:
        """Test ActionStore initialization and loading empty store."""
        store = ActionStore(hass)
        await store.async_load()
        assert store.get_all() == []

    async def test_store_add_and_get(self, hass) -> None:
        """Test adding an action and retrieving it."""
        store = ActionStore(hass)
        await store.async_load()

        action = AbodeAction(
            id="test-1",
            name="Test Action",
            sensor_entity_ids=["binary_sensor.door"],
            targets=_targets(modes=["home"]),
        )
        await store.async_add(action)

        retrieved = store.get("test-1")
        assert retrieved is not None
        assert retrieved.id == "test-1"
        assert retrieved.name == "Test Action"

    async def test_store_persistence(self, hass) -> None:
        """Test that actions persist across store instances."""
        # First store instance - add an action
        store1 = ActionStore(hass)
        await store1.async_load()

        action = AbodeAction(
            id="persist-1",
            name="Persistent Action",
            sensor_entity_ids=["binary_sensor.motion"],
            targets=_targets("MEDICAL"),
        )
        await store1.async_add(action)

        # Second store instance - should load the same action
        store2 = ActionStore(hass)
        await store2.async_load()

        retrieved = store2.get("persist-1")
        assert retrieved is not None
        assert retrieved.name == "Persistent Action"

    async def test_store_remove(self, hass) -> None:
        """Test removing an action."""
        store = ActionStore(hass)
        await store.async_load()

        action = AbodeAction(
            id="remove-1",
            name="To Remove",
            sensor_entity_ids=["binary_sensor.door"],
            targets=_targets(modes=["home"]),
        )
        await store.async_add(action)
        assert store.get("remove-1") is not None

        result = await store.async_remove("remove-1")
        assert result is True
        assert store.get("remove-1") is None

    async def test_store_remove_not_found(self, hass) -> None:
        """Test removing a non-existent action returns False."""
        store = ActionStore(hass)
        await store.async_load()

        result = await store.async_remove("non-existent")
        assert result is False

    async def test_store_get_all(self, hass) -> None:
        """Test getting all actions as a list."""
        store = ActionStore(hass)
        await store.async_load()

        action1 = AbodeAction(
            id="list-1",
            name="Action 1",
            sensor_entity_ids=["binary_sensor.door"],
            targets=_targets(modes=["home"]),
        )
        action2 = AbodeAction(
            id="list-2",
            name="Action 2",
            sensor_entity_ids=["binary_sensor.motion"],
            targets=_targets("MEDICAL"),
        )
        await store.async_add(action1)
        await store.async_add(action2)

        all_actions = store.get_all()
        assert len(all_actions) == 2
        assert isinstance(all_actions, list)
        action_ids = [a.id for a in all_actions]
        assert "list-1" in action_ids
        assert "list-2" in action_ids


@pytest.mark.usefixtures("mock_abode", "abode_entries")
class TestActionManager:
    """Tests for ActionManager class."""

    # --- Alarm-outcome bookkeeping ---

    async def test_update_preserves_last_outcome(self, hass) -> None:
        """Editing an action must not clear its failure badge.

        `last_outcome` is run history like `last_triggered` / `trigger_count`.
        Dropping it on update meant a rename — or a disable/enable through
        `async_toggle`, which routes through `async_update` — silently cleared
        the "alarm failed" badge while the misconfiguration persisted.
        """
        manager = ActionManager(hass)
        await manager.async_setup()
        action = await manager.async_create(
            name="Call the police",
            sensor_entity_ids=["binary_sensor.motion"],
            targets=[target("entry-a", None)],
        )
        await manager.async_record_trigger(action.id, "failed")

        renamed = await manager.async_update(action.id, name="Call the cops")
        assert renamed is not None
        assert renamed.last_outcome == "failed"

        toggled = await manager.async_toggle(action.id)
        assert toggled is not None
        assert toggled.last_outcome == "failed"

    async def test_record_trigger_keeps_prior_outcome_when_unspecified(
        self, hass
    ) -> None:
        """An outcome-less record must not erase the previous verdict."""
        manager = ActionManager(hass)
        await manager.async_setup()
        action = await manager.async_create(
            name="A",
            sensor_entity_ids=["binary_sensor.motion"],
            targets=[target("entry-a", None)],
        )
        await manager.async_record_trigger(action.id, "failed")
        await manager.async_record_trigger(action.id)

        stored = await manager.async_get(action.id)
        assert stored is not None
        assert stored.last_outcome == "failed"
        assert stored.trigger_count == 2

    @pytest.mark.parametrize("stored", ["armed", "partial", "failed", "none"])
    def test_known_outcomes_survive_a_round_trip(self, stored) -> None:
        action = AbodeAction.from_dict(
            {
                "id": "uuid-1",
                "name": "A",
                "sensor_entity_ids": ["binary_sensor.door"],
                "targets": [target("entry-a", None, modes=["home"])],
                "last_outcome": stored,
            }
        )
        assert action.last_outcome == stored

    @pytest.mark.parametrize("stored", ["", "ARMED", "bogus", 42, None, True])
    def test_unknown_outcomes_normalize_to_none(self, stored) -> None:
        """An unrecognised value must not invent a failure.

        The panel renders anything outside the known set as a red "alarm
        failed" badge, so a corrupt record or a value written by a future
        version would report a failure that never happened. Normalise rather
        than drop — the action itself is still a valid security rule.
        """
        action = AbodeAction.from_dict(
            {
                "id": "uuid-1",
                "name": "A",
                "sensor_entity_ids": ["binary_sensor.door"],
                "targets": [target("entry-a", None, modes=["home"])],
                "last_outcome": stored,
            }
        )
        assert action.last_outcome is None
        assert action.name == "A", "the action must survive, not be dropped"

    async def test_last_targets_survive_an_edit_and_a_reload(self, hass) -> None:
        manager = ActionManager(hass)
        await manager.async_setup()
        action = await manager.async_create(
            name="A",
            sensor_entity_ids=["binary_sensor.motion"],
            targets=[target("entry-a", None)],
        )
        results = [_last_target(), _last_target(outcome="skipped", mode=None)]
        await manager.async_record_trigger(action.id, "armed", results)
        await manager.async_update(action.id, name="B")

        reloaded = ActionManager(hass)
        await reloaded.async_setup()
        stored = await reloaded.async_get(action.id)
        assert stored is not None
        assert stored.name == "B"
        assert stored.last_targets == results

    @pytest.mark.parametrize(
        "stored",
        [
            None,
            "bogus",
            {},
            ["bogus"],
            [_last_target(), _last_target(outcome="bogus")],
            [_last_target(outcome=[])],
            [_last_target(mode="bogus")],
            [_last_target(alarm_type="BURGLAR")],
            [_last_target(config_entry_id=None)],
        ],
    )
    def test_malformed_last_targets_normalize_to_none(self, stored) -> None:
        """Bad display metadata must not cost the user the action."""
        action = AbodeAction.from_dict(
            {
                "id": "uuid-1",
                "name": "A",
                "sensor_entity_ids": ["binary_sensor.door"],
                "targets": [target("entry-a", None, modes=["home"])],
                "last_targets": stored,
            }
        )
        assert action.last_targets is None
        assert action.name == "A"

    async def test_audit_reports_every_action_with_a_duplicate_name(self, hass) -> None:
        """Action names aren't unique; both offenders must be reported.

        Keying the summary by name alone meant two broken actions sharing one
        hid each other from the repair issue.

        The records are injected through the store rather than created through
        the manager because `async_create` rejects them (#193) — this is
        what a restored backup or a hand-edited storage file looks like.
        """
        manager = ActionManager(hass)
        await manager.async_setup()
        for index in range(2):
            await _inject_stored_action(
                manager,
                id=f"uuid-{index}",
                name="Call the police",
                targets=[target("entry-a", "PANIC")],
            )

        offenders = manager.async_audit_alarm_targets()
        assert len(offenders) == 2, f"both actions must be reported, got {offenders}"
        assert all("Call the police" in label for label in offenders)

    async def test_audit_flags_alarm_target_without_a_switch(self, hass) -> None:
        """A target whose switch doesn't resolve fails every trigger; say so now.

        Arming it would fail as `switch_not_found` at trigger time, but the
        point of the audit is to say so before the sensor ever trips.
        """
        manager = ActionManager(hass)
        await manager.async_setup()
        await _inject_stored_action(
            manager,
            id="uuid-no-switch",
            name="No switch",
            targets=[target("entry-a", "PANIC")],
        )

        offenders = manager.async_audit_alarm_targets()

        assert len(offenders) == 1
        assert next(iter(offenders.values())) == ["entry-a:PANIC"]

    async def test_audit_leaves_resolvable_and_event_only_targets_alone(
        self, hass
    ) -> None:
        """Only targets whose alarm cannot be raised are guaranteed failures."""
        entry = _entry(hass, "entry-a")
        register_alarm_switch(hass, entry, "PANIC")

        manager = ActionManager(hass)
        await manager.async_setup()
        await manager.async_create(
            name="Panic and notify",
            sensor_entity_ids=["binary_sensor.motion"],
            targets=[target("entry-a", "PANIC"), target("entry-b", None)],
        )

        assert manager.async_audit_alarm_targets() == {}

    # --- #193: reject untriggerable targets at write time ---

    async def test_create_rejects_an_untriggerable_alarm_type(self, hass) -> None:
        """Abode refuses BURGLAR on request, so the action can never fire.

        Before #193 this was only *detected* — the action was stored, flagged
        by the audit, and failed on every trigger for the rest of its life.
        """
        manager = ActionManager(hass)
        await manager.async_setup()

        with pytest.raises(ValueError, match="BURGLAR") as excinfo:
            await manager.async_create(
                name="Call the police",
                sensor_entity_ids=["binary_sensor.motion"],
                targets=[target("entry-a", "BURGLAR")],
            )

        assert "PANIC" in str(excinfo.value), "the message must name what to use"
        assert await manager.async_get_all() == [], "nothing may be persisted"

    async def test_create_rejects_a_target_without_a_switch(self, hass) -> None:
        """No enabled switch on that account means nothing would be raised."""
        manager = ActionManager(hass)
        await manager.async_setup()

        with pytest.raises(ValueError, match="no enabled PANIC alarm switch"):
            await manager.async_create(
                name="No switch",
                sensor_entity_ids=["binary_sensor.motion"],
                targets=[target("entry-a", "PANIC")],
            )

        assert await manager.async_get_all() == []

    async def test_create_reports_every_bad_target_at_once(self, hass) -> None:
        """One round-trip per bad target would make a fix a guessing game."""
        manager = ActionManager(hass)
        await manager.async_setup()

        with pytest.raises(ValueError) as excinfo:
            await manager.async_create(
                name="Everything wrong",
                sensor_entity_ids=["binary_sensor.motion"],
                targets=[target("entry-a", "PANIC"), target("entry-b", "MEDICAL")],
            )

        message = str(excinfo.value)
        assert "entry-a:PANIC" in message
        assert "entry-b:MEDICAL" in message

    async def test_create_accepts_triggerable_and_event_only_targets(
        self, hass
    ) -> None:
        """The guard must not narrow what legitimately works."""
        entry = _entry(hass, "entry-a")
        register_alarm_switch(hass, entry, "PANIC")

        manager = ActionManager(hass)
        await manager.async_setup()
        action = await manager.async_create(
            name="Panic",
            sensor_entity_ids=["binary_sensor.motion"],
            targets=[target("entry-a", "PANIC"), target("entry-a", None)],
        )

        assert [t.alarm_type for t in action.targets] == ["PANIC", None]
        assert manager.async_audit_alarm_targets() == {}

    async def test_update_rejects_swapping_in_an_unresolvable_alarm(self, hass) -> None:
        """A working action must not be editable into a broken one."""
        manager = ActionManager(hass)
        await manager.async_setup()
        action = await manager.async_create(
            name="Panic",
            sensor_entity_ids=["binary_sensor.motion"],
            targets=[target("entry-a", None)],
        )

        with pytest.raises(ValueError, match="no enabled PANIC alarm switch"):
            await manager.async_update(action.id, targets=[target("entry-a", "PANIC")])

        stored = await manager.async_get(action.id)
        assert stored is not None
        assert stored.targets == _targets(None), "no partial write"

    async def test_update_rejects_a_non_list_targets(self, hass) -> None:
        """`None` must not be a back door around the target check.

        Absence of the key means "leave the targets alone"; an explicit `None`
        is a caller mistake.
        """
        manager = ActionManager(hass)
        await manager.async_setup()
        action = await manager.async_create(
            name="Panic",
            sensor_entity_ids=["binary_sensor.motion"],
            targets=[target("entry-a", None)],
        )

        with pytest.raises(ValueError, match="must be a list"):
            await manager.async_update(action.id, targets=None)

        stored = await manager.async_get(action.id)
        assert stored is not None
        assert stored.targets == _targets(None)

    async def test_stored_bad_action_can_still_be_disabled(self, hass) -> None:
        """A restored backup's dud must stay defusable.

        Validating the *stored* targets on every update would trap the user:
        the Actions panel's enable/disable switch sends `enabled` alone, so a
        bad record could not even be turned off without hand-editing storage.
        Only updates that actually supply `targets` are checked — which the
        panel's *editor* always does, so saving from there still requires
        fixing the target.
        """
        manager = ActionManager(hass)
        await manager.async_setup()
        await _inject_stored_action(
            manager,
            id="uuid-restored",
            name="Call the police",
            targets=[target("entry-a", "PANIC")],
        )

        toggled = await manager.async_toggle("uuid-restored")

        assert toggled is not None
        assert toggled.enabled is False
        assert toggled.targets == _targets("PANIC"), "targets untouched"

        renamed = await manager.async_update("uuid-restored", name="Was broken")
        assert renamed is not None
        assert renamed.name == "Was broken"

    async def test_delete_clears_the_alarm_failed_repair_issue(self, hass) -> None:
        """Otherwise a permanent ERROR issue names an action that's gone."""
        from custom_components.abode_security import action_repair

        manager = ActionManager(hass)
        await manager.async_setup()
        action = await manager.async_create(
            name="Call the police",
            sensor_entity_ids=["binary_sensor.motion"],
            targets=[target("entry-a", None, modes=["away"])],
        )
        action_repair.async_raise_alarm_failed_issue(
            hass,
            action_id=action.id,
            action_name=action.name,
            entity_ids=["switch.panic_alarm"],
            reason="api_error: (400, ...)",
        )
        registry = ir.async_get(hass)
        issue_id = f"action_alarm_failed_{action.id}"
        assert registry.async_get_issue(DOMAIN, issue_id) is not None

        assert await manager.async_delete(action.id) is True
        assert registry.async_get_issue(DOMAIN, issue_id) is None

    # --- Sub-Phase A: Core CRUD ---

    async def test_manager_create_valid(self, hass) -> None:
        """Test creating an action with valid data."""
        manager = ActionManager(hass)
        await manager.async_setup()

        action = await manager.async_create(
            name="Motion Alert",
            sensor_entity_ids=["binary_sensor.motion"],
            targets=[target("entry-a", None, modes=["away"])],
        )
        assert action.id is not None
        assert action.name == "Motion Alert"
        assert action.targets[0].modes == ["away"]
        assert action.enabled is True

    async def test_manager_create_empty_name(self, hass) -> None:
        """Test creating action with empty name raises ValueError."""
        manager = ActionManager(hass)
        await manager.async_setup()

        with pytest.raises(ValueError, match="name"):
            await manager.async_create(
                name="",
                sensor_entity_ids=["binary_sensor.door"],
                targets=[target("entry-a", None, modes=["home"])],
            )

    async def test_manager_create_whitespace_name(self, hass) -> None:
        """Test creating action with whitespace-only name raises ValueError."""
        manager = ActionManager(hass)
        await manager.async_setup()

        with pytest.raises(ValueError, match="name"):
            await manager.async_create(
                name="   ",
                sensor_entity_ids=["binary_sensor.door"],
                targets=[target("entry-a", None, modes=["home"])],
            )

    async def test_manager_create_name_too_long(self, hass) -> None:
        """Test creating action with name over 100 chars raises ValueError."""
        manager = ActionManager(hass)
        await manager.async_setup()

        with pytest.raises(ValueError, match="name"):
            await manager.async_create(
                name="x" * 101,
                sensor_entity_ids=["binary_sensor.door"],
                targets=[target("entry-a", None, modes=["home"])],
            )

    async def test_manager_create_empty_modes(self, hass) -> None:
        """Test creating action with empty modes raises ValueError."""
        manager = ActionManager(hass)
        await manager.async_setup()

        with pytest.raises(ValueError, match="mode"):
            await manager.async_create(
                name="Test",
                sensor_entity_ids=["binary_sensor.door"],
                targets=[target("entry-a", None, modes=[])],
            )

    async def test_manager_create_invalid_mode(self, hass) -> None:
        """Test creating action with invalid mode raises ValueError."""
        manager = ActionManager(hass)
        await manager.async_setup()

        with pytest.raises(ValueError, match="mode"):
            await manager.async_create(
                name="Test",
                sensor_entity_ids=["binary_sensor.door"],
                targets=[target("entry-a", None, modes=["invalid"])],
            )

    async def test_manager_create_empty_sensors(self, hass) -> None:
        """Test creating action with empty sensors raises ValueError."""
        manager = ActionManager(hass)
        await manager.async_setup()

        with pytest.raises(ValueError, match="sensor"):
            await manager.async_create(
                name="Test",
                sensor_entity_ids=[],
                targets=[target("entry-a", None, modes=["home"])],
            )

    async def test_manager_create_empty_alarms_is_allowed(self, hass) -> None:
        """A target with no alarm type creates a notification-only action."""
        manager = ActionManager(hass)
        await manager.async_setup()

        action = await manager.async_create(
            name="Notify Only",
            sensor_entity_ids=["binary_sensor.door"],
            targets=[target("entry-a", None, modes=["home"])],
        )

        assert [t.alarm_type for t in action.targets] == [None]
        assert action.name == "Notify Only"

    async def test_manager_create_invalid_delay(self, hass) -> None:
        """Test creating action with delay > 60 raises ValueError."""
        manager = ActionManager(hass)
        await manager.async_setup()

        with pytest.raises(ValueError, match="delay"):
            await manager.async_create(
                name="Test",
                sensor_entity_ids=["binary_sensor.door"],
                targets=[target("entry-a", None, modes=["home"])],
                delay_seconds=100,
            )

    async def test_manager_create_negative_delay(self, hass) -> None:
        """Test creating action with negative delay raises ValueError."""
        manager = ActionManager(hass)
        await manager.async_setup()

        with pytest.raises(ValueError, match="delay"):
            await manager.async_create(
                name="Test",
                sensor_entity_ids=["binary_sensor.door"],
                targets=[target("entry-a", None, modes=["home"])],
                delay_seconds=-1,
            )

    async def test_manager_create_missing_entity_warning(self, hass, caplog) -> None:
        """Test creating action with non-existent entity logs warning."""
        manager = ActionManager(hass)
        await manager.async_setup()

        # Entity doesn't exist in hass.states
        action = await manager.async_create(
            name="Test",
            sensor_entity_ids=["binary_sensor.nonexistent"],
            targets=[target("entry-a", None, modes=["home"])],
        )
        # Should succeed but log warning
        assert action is not None
        assert "not found" in caplog.text

    async def test_manager_get(self, hass) -> None:
        """Test getting an action by ID."""
        manager = ActionManager(hass)
        await manager.async_setup()

        created = await manager.async_create(
            name="Test",
            sensor_entity_ids=["binary_sensor.door"],
            targets=[target("entry-a", None, modes=["home"])],
        )
        retrieved = await manager.async_get(created.id)
        assert retrieved is not None
        assert retrieved.id == created.id
        assert retrieved.name == created.name

    async def test_manager_get_not_found(self, hass) -> None:
        """Test getting a non-existent action returns None."""
        manager = ActionManager(hass)
        await manager.async_setup()

        result = await manager.async_get("non-existent")
        assert result is None

    async def test_manager_get_all(self, hass) -> None:
        """Test getting all actions."""
        manager = ActionManager(hass)
        await manager.async_setup()

        await manager.async_create(
            name="Action 1",
            sensor_entity_ids=["binary_sensor.door"],
            targets=[target("entry-a", None, modes=["home"])],
        )
        await manager.async_create(
            name="Action 2",
            sensor_entity_ids=["binary_sensor.motion"],
            targets=[target("entry-a", None, modes=["away"])],
        )

        all_actions = await manager.async_get_all()
        assert len(all_actions) == 2

    async def test_manager_update(self, hass) -> None:
        """Test updating an action."""
        manager = ActionManager(hass)
        await manager.async_setup()

        action = await manager.async_create(
            name="Original",
            sensor_entity_ids=["binary_sensor.door"],
            targets=[target("entry-a", None, modes=["home"])],
        )
        updated = await manager.async_update(action.id, name="Updated")
        assert updated is not None
        assert updated.name == "Updated"
        assert updated.id == action.id

    async def test_manager_update_partial(self, hass) -> None:
        """Test updating only some fields of an action."""
        manager = ActionManager(hass)
        await manager.async_setup()

        action = await manager.async_create(
            name="Test",
            sensor_entity_ids=["binary_sensor.door"],
            targets=[target("entry-a", None, modes=["home"])],
        )
        updated = await manager.async_update(
            action.id, targets=[target("entry-a", None, modes=["home", "away"])]
        )
        assert updated is not None
        assert updated.name == "Test"  # unchanged
        assert updated.targets[0].modes == ["home", "away"]

    async def test_manager_update_not_found(self, hass) -> None:
        """Test updating a non-existent action returns None."""
        manager = ActionManager(hass)
        await manager.async_setup()

        result = await manager.async_update("non-existent", name="New")
        assert result is None

    async def test_manager_update_validation_error(self, hass) -> None:
        """Test updating an action with invalid data raises ValueError."""
        manager = ActionManager(hass)
        await manager.async_setup()

        action = await manager.async_create(
            name="Test",
            sensor_entity_ids=["binary_sensor.door"],
            targets=[target("entry-a", None, modes=["home"])],
        )
        with pytest.raises(ValueError):
            await manager.async_update(action.id, name="")

    async def test_manager_delete(self, hass) -> None:
        """Test deleting an action."""
        manager = ActionManager(hass)
        await manager.async_setup()

        action = await manager.async_create(
            name="To Delete",
            sensor_entity_ids=["binary_sensor.door"],
            targets=[target("entry-a", None, modes=["home"])],
        )
        result = await manager.async_delete(action.id)
        assert result is True
        assert await manager.async_get(action.id) is None

    async def test_manager_delete_not_found(self, hass) -> None:
        """Test deleting a non-existent action returns False."""
        manager = ActionManager(hass)
        await manager.async_setup()

        result = await manager.async_delete("non-existent")
        assert result is False

    # --- Sub-Phase B: Helper Methods ---

    async def test_manager_get_for_sensor(self, hass) -> None:
        """Test getting actions by sensor (mode gating moved to the trigger)."""
        manager = ActionManager(hass)
        await manager.async_setup()

        await manager.async_create(
            name="Door Action",
            sensor_entity_ids=["binary_sensor.door"],
            targets=[target("entry-a", None, modes=["home"])],
        )
        await manager.async_create(
            name="Motion Action",
            sensor_entity_ids=["binary_sensor.motion"],
            targets=[target("entry-a", None, modes=["away"])],
        )
        await manager.async_create(
            name="Both Action",
            sensor_entity_ids=["binary_sensor.door", "binary_sensor.motion"],
            targets=[target("entry-a", None, modes=["home", "away"])],
        )

        door_actions = await manager.async_get_for_sensor("binary_sensor.door")
        assert len(door_actions) == 2

        motion_actions = await manager.async_get_for_sensor("binary_sensor.motion")
        assert len(motion_actions) == 2

    async def test_manager_get_for_sensor_excludes_disabled(self, hass) -> None:
        """Test get_for_sensor excludes disabled actions."""
        manager = ActionManager(hass)
        await manager.async_setup()

        action = await manager.async_create(
            name="Test",
            sensor_entity_ids=["binary_sensor.door"],
            targets=[target("entry-a", None, modes=["home"])],
        )
        await manager.async_update(action.id, enabled=False)

        door_actions = await manager.async_get_for_sensor("binary_sensor.door")
        assert len(door_actions) == 0

    async def test_manager_get_enabled(self, hass) -> None:
        """Test getting only enabled actions."""
        manager = ActionManager(hass)
        await manager.async_setup()

        await manager.async_create(
            name="Enabled",
            sensor_entity_ids=["binary_sensor.door"],
            targets=[target("entry-a", None, modes=["home"])],
        )
        action2 = await manager.async_create(
            name="To Disable",
            sensor_entity_ids=["binary_sensor.motion"],
            targets=[target("entry-a", None, modes=["away"])],
        )
        await manager.async_update(action2.id, enabled=False)

        enabled = await manager.async_get_enabled()
        assert len(enabled) == 1
        assert enabled[0].name == "Enabled"

    async def test_manager_toggle(self, hass) -> None:
        """Test toggling an action's enabled state."""
        manager = ActionManager(hass)
        await manager.async_setup()

        action = await manager.async_create(
            name="Test",
            sensor_entity_ids=["binary_sensor.door"],
            targets=[target("entry-a", None, modes=["home"])],
        )
        assert action.enabled is True

        toggled = await manager.async_toggle(action.id)
        assert toggled is not None
        assert toggled.enabled is False

        toggled_again = await manager.async_toggle(action.id)
        assert toggled_again is not None
        assert toggled_again.enabled is True

    async def test_manager_toggle_not_found(self, hass) -> None:
        """Test toggling a non-existent action returns None."""
        manager = ActionManager(hass)
        await manager.async_setup()

        result = await manager.async_toggle("non-existent")
        assert result is None

    async def test_manager_record_trigger(self, hass) -> None:
        """Test recording a trigger updates timestamp and count."""
        manager = ActionManager(hass)
        await manager.async_setup()

        action = await manager.async_create(
            name="Test",
            sensor_entity_ids=["binary_sensor.door"],
            targets=[target("entry-a", None, modes=["home"])],
        )
        assert action.last_triggered is None
        assert action.trigger_count == 0

        await manager.async_record_trigger(action.id)

        updated = await manager.async_get(action.id)
        assert updated is not None
        assert updated.last_triggered is not None
        assert updated.trigger_count == 1

    async def test_manager_record_trigger_increments(self, hass) -> None:
        """Test recording multiple triggers increments count."""
        manager = ActionManager(hass)
        await manager.async_setup()

        action = await manager.async_create(
            name="Test",
            sensor_entity_ids=["binary_sensor.door"],
            targets=[target("entry-a", None, modes=["home"])],
        )

        await manager.async_record_trigger(action.id)
        await manager.async_record_trigger(action.id)
        await manager.async_record_trigger(action.id)

        updated = await manager.async_get(action.id)
        assert updated is not None
        assert updated.trigger_count == 3

    async def test_manager_record_trigger_not_found(self, hass) -> None:
        """Test recording trigger for non-existent action does nothing."""
        manager = ActionManager(hass)
        await manager.async_setup()

        # Should not raise, just silently return
        await manager.async_record_trigger("non-existent")


def _good_record(action_id: str = "good-1", name: str = "Good") -> dict:
    """Build a well-formed action record for store-load tests."""
    return {
        "id": action_id,
        "name": name,
        "sensor_entity_ids": ["binary_sensor.door"],
        "targets": [target("entry-a", "PANIC", modes=["home"])],
        "enabled": True,
        "delay_seconds": 0,
        "last_triggered": None,
        "trigger_count": 0,
    }


def _seed_storage(hass_storage, actions: dict) -> None:
    """Seed hass_storage with a well-formed ``{"actions": {...}}`` payload.

    Use :func:`_seed_raw` for non-dict root or non-dict ``actions`` cases.
    """
    hass_storage[STORAGE_KEY_V2] = {
        "version": STORAGE_VERSION,
        "data": {"actions": actions},
    }


def _seed_raw(hass_storage, raw_data) -> None:
    """Seed hass_storage with an arbitrary payload (e.g. non-dict root)."""
    hass_storage[STORAGE_KEY_V2] = {"version": STORAGE_VERSION, "data": raw_data}


def _get_repair_issue(hass) -> ir.IssueEntry | None:
    """Return the repair issue entry for corrupt action records (or None)."""
    registry = ir.async_get(hass)
    return registry.async_get_issue(DOMAIN, REPAIR_ISSUE_CORRUPT_ACTIONS)


@pytest.mark.usefixtures("mock_abode")
class TestActionStoreLoadResilience:
    """Regression tests for #54 — load must survive corrupt records."""

    async def test_load_skips_record_missing_required_key(
        self, hass, hass_storage, caplog
    ) -> None:
        """A record missing ``name`` is dropped; siblings still load."""
        bad = _good_record(action_id="bad-1")
        del bad["name"]
        _seed_storage(
            hass_storage,
            {
                "good-1": _good_record(action_id="good-1", name="Good"),
                "bad-1": bad,
            },
        )

        store = ActionStore(hass)
        with caplog.at_level(logging.WARNING):
            await store.async_load()

        ids = {a.id for a in store.get_all()}
        assert ids == {"good-1"}
        assert "bad-1" in caplog.text
        assert _get_repair_issue(hass) is not None

    async def test_load_skips_record_with_wrong_type(self, hass, hass_storage) -> None:
        """A record whose target ``modes`` is a string, not a list, is dropped."""
        bad = _good_record(action_id="bad-2")
        bad["targets"][0]["modes"] = "away"
        _seed_storage(
            hass_storage,
            {
                "good-2": _good_record(action_id="good-2", name="Good"),
                "bad-2": bad,
            },
        )

        store = ActionStore(hass)
        await store.async_load()

        assert {a.id for a in store.get_all()} == {"good-2"}
        assert _get_repair_issue(hass) is not None

    async def test_load_empty_file_no_regression(self, hass, hass_storage) -> None:
        """Missing storage key loads empty without raising a repair issue."""
        # Do not seed anything — store returns None.
        assert STORAGE_KEY_V2 not in hass_storage

        store = ActionStore(hass)
        await store.async_load()

        assert store.get_all() == []
        assert _get_repair_issue(hass) is None

    async def test_load_non_dict_root(self, hass, hass_storage) -> None:
        """Non-dict root payload yields empty store and raises repair issue."""
        _seed_raw(hass_storage, ["not", "a", "dict"])

        store = ActionStore(hass)
        await store.async_load()

        assert store.get_all() == []
        assert _get_repair_issue(hass) is not None

    async def test_load_non_dict_actions(self, hass, hass_storage) -> None:
        """``actions`` not being a dict yields empty store and repair issue."""
        _seed_raw(hass_storage, {"actions": ["nope"]})

        store = ActionStore(hass)
        await store.async_load()

        assert store.get_all() == []
        assert _get_repair_issue(hass) is not None

    async def test_load_duplicate_ids(self, hass, hass_storage, caplog) -> None:
        """Two records with the same ``id`` field: first wins, second dropped."""
        first = _good_record(action_id="dup", name="First")
        second = _good_record(action_id="dup", name="Second")
        # Use different map keys so the dict itself can hold both records.
        # Python dict literals preserve insertion order, so "key-a" / "First"
        # is the one the loader will see first.
        _seed_storage(hass_storage, {"key-a": first, "key-b": second})

        store = ActionStore(hass)
        with caplog.at_level(logging.WARNING):
            await store.async_load()

        all_actions = store.get_all()
        assert len(all_actions) == 1
        assert all_actions[0].name == "First"
        assert "duplicate" in caplog.text.lower()
        assert _get_repair_issue(hass) is not None

    async def test_load_clears_repair_issue_on_clean_reload(
        self, hass, hass_storage
    ) -> None:
        """A subsequent clean load removes a prior repair issue."""
        bad = _good_record(action_id="bad-3")
        bad["targets"][0]["modes"] = "away"
        _seed_storage(hass_storage, {"bad-3": bad})

        store = ActionStore(hass)
        await store.async_load()
        assert _get_repair_issue(hass) is not None

        # Now reseed with only good data and reload.
        _seed_storage(
            hass_storage, {"good-3": _good_record(action_id="good-3", name="Good")}
        )
        store2 = ActionStore(hass)
        await store2.async_load()

        assert {a.id for a in store2.get_all()} == {"good-3"}
        assert _get_repair_issue(hass) is None

    async def test_load_invalid_delay_seconds(self, hass, hass_storage) -> None:
        """``delay_seconds`` out of [0, 60] is dropped."""
        bad = _good_record(action_id="bad-delay")
        bad["delay_seconds"] = 999
        _seed_storage(hass_storage, {"bad-delay": bad})

        store = ActionStore(hass)
        await store.async_load()

        assert store.get_all() == []
        assert _get_repair_issue(hass) is not None

    async def test_load_invalid_mode_value(self, hass, hass_storage) -> None:
        """A target ``modes`` entry not in VALID_MODES is dropped."""
        bad = _good_record(action_id="bad-mode")
        bad["targets"][0]["modes"] = ["bogus"]
        _seed_storage(hass_storage, {"bad-mode": bad})

        store = ActionStore(hass)
        await store.async_load()

        assert store.get_all() == []
        assert _get_repair_issue(hass) is not None

    async def test_load_invalid_last_triggered(self, hass, hass_storage) -> None:
        """Unparseable ``last_triggered`` string is dropped."""
        bad = _good_record(action_id="bad-time")
        bad["last_triggered"] = "not-a-date"
        _seed_storage(hass_storage, {"bad-time": bad})

        store = ActionStore(hass)
        await store.async_load()

        assert store.get_all() == []
        assert _get_repair_issue(hass) is not None

    async def test_load_last_triggered_wrong_type(self, hass, hass_storage) -> None:
        """``last_triggered`` of an unexpected type (int) is dropped.

        Pins the branch that rejects non-null, non-string values — distinct
        from the unparseable-string branch above.
        """
        bad = _good_record(action_id="bad-time-type")
        bad["last_triggered"] = 12345  # not None, not str
        _seed_storage(hass_storage, {"bad-time-type": bad})

        store = ActionStore(hass)
        await store.async_load()

        assert store.get_all() == []
        assert _get_repair_issue(hass) is not None

    async def test_load_missing_optional_keys_uses_defaults(
        self, hass, hass_storage
    ) -> None:
        """Records that omit ``enabled``/``delay_seconds``/``trigger_count`` load.

        These optional fields default in ``from_dict``; this is a deliberate
        backward-compat affordance for records written by older versions.
        """
        record = _good_record(action_id="legacy", name="Legacy")
        for optional in ("enabled", "delay_seconds", "trigger_count", "last_triggered"):
            del record[optional]
        _seed_storage(hass_storage, {"legacy": record})

        store = ActionStore(hass)
        await store.async_load()

        loaded = store.get("legacy")
        assert loaded is not None
        assert loaded.enabled is True
        assert loaded.delay_seconds == 0
        assert loaded.trigger_count == 0
        assert loaded.last_triggered is None
        assert _get_repair_issue(hass) is None


def _v2_record(action_id: str, targets: list[dict]) -> dict:
    """Build a v2 action record with the given targets."""
    return {
        "id": action_id,
        "name": f"Action {action_id}",
        "sensor_entity_ids": ["binary_sensor.door"],
        "targets": targets,
        "enabled": True,
        "delay_seconds": 0,
        "last_triggered": None,
        "trigger_count": 0,
    }


_BAD_TARGET_LISTS = {
    "zero_targets": [],
    "too_many_targets": [
        target(f"entry-{index}", None) for index in range(MAX_TARGETS + 1)
    ],
    "duplicate_pair": [target("entry-a", "PANIC"), target("entry-a", "PANIC")],
    "empty_modes": [target("entry-a", "PANIC", modes=[])],
    "untriggerable_type": [target("entry-a", "SMOKE")],
}


@pytest.mark.usefixtures("mock_abode", "abode_entries")
class TestActionTargets:
    """Targets replace an action's modes and alarm_entity_ids (#325)."""

    async def test_two_targets_on_different_entries_round_trip_in_order(
        self, hass
    ) -> None:
        register_alarm_switch(hass, _entry(hass, "entry-a"), "PANIC")
        manager = ActionManager(hass)
        await manager.async_setup()
        targets = [
            target("entry-b", None, modes=["away", "home"]),
            target("entry-a", "PANIC", modes=["away"]),
        ]

        created = await manager.async_create(
            name="Both houses",
            sensor_entity_ids=["binary_sensor.door"],
            targets=targets,
        )

        reloaded = ActionStore(hass)
        await reloaded.async_load()
        action = reloaded.get(created.id)
        assert action is not None
        assert [t.to_dict() for t in action.targets] == [
            # Modes are stored in MODE_ORDER, whatever order they came in.
            target("entry-b", None, modes=["home", "away"]),
            target("entry-a", "PANIC", modes=["away"]),
        ]

    @pytest.mark.parametrize("case", sorted(_BAD_TARGET_LISTS))
    async def test_invalid_targets_are_dropped_on_load(
        self, hass, hass_storage, case
    ) -> None:
        hass_storage[STORAGE_KEY_V2] = {
            "version": STORAGE_VERSION,
            "data": {"actions": {"bad": _v2_record("bad", _BAD_TARGET_LISTS[case])}},
        }

        store = ActionStore(hass)
        await store.async_load()

        assert store.get_all() == []
        assert _get_repair_issue(hass) is not None

    @pytest.mark.parametrize("case", sorted(_BAD_TARGET_LISTS))
    async def test_invalid_targets_are_rejected_by_create(self, hass, case) -> None:
        manager = ActionManager(hass)
        await manager.async_setup()

        with pytest.raises(ValueError):
            await manager.async_create(
                name="Bad",
                sensor_entity_ids=["binary_sensor.door"],
                targets=_BAD_TARGET_LISTS[case],
            )

        assert await manager.async_get_all() == []

    async def test_target_on_an_unknown_account_is_rejected(self, hass) -> None:
        """Its panel is never found, so an event-only target would never match."""
        manager = ActionManager(hass)
        await manager.async_setup()

        with pytest.raises(ValueError, match="not configured"):
            await manager.async_create(
                name="Typo",
                sensor_entity_ids=["binary_sensor.door"],
                targets=[target("no-such-entry", None)],
            )

    async def test_two_alarm_types_on_one_entry_are_accepted(self, hass) -> None:
        entry = _entry(hass, "entry-a")
        register_alarm_switch(hass, entry, "PANIC")
        register_alarm_switch(hass, entry, "MEDICAL")
        manager = ActionManager(hass)
        await manager.async_setup()

        action = await manager.async_create(
            name="Panic and medical",
            sensor_entity_ids=["binary_sensor.door"],
            targets=[target("entry-a", "PANIC"), target("entry-a", "MEDICAL")],
        )

        assert [t.alarm_type for t in action.targets] == ["PANIC", "MEDICAL"]

    async def test_alarm_switch_entity_id_matches_on_the_marker(self, hass) -> None:
        """Today's area_1 prefix and the Phase 6 MAC prefix both resolve."""
        entry_a, entry_b = _entry(hass, "entry-a"), _entry(hass, "entry-b")
        old = register_alarm_switch(hass, entry_a, "PANIC", unique_id_prefix="area_1")
        new = register_alarm_switch(
            hass, entry_b, "PANIC", unique_id_prefix="aabbccddeeff"
        )

        assert alarm_switch_entity_id(hass, "entry-a", "PANIC") == old
        assert alarm_switch_entity_id(hass, "entry-b", "PANIC") == new
        assert alarm_switch_entity_id(hass, "entry-a", "MEDICAL") is None

    async def test_alarm_switch_entity_id_skips_disabled_switches(self, hass) -> None:
        entry = _entry(hass, "entry-a")
        entity_id = register_alarm_switch(hass, entry, "PANIC")
        er.async_get(hass).async_update_entity(
            entity_id, disabled_by=er.RegistryEntryDisabler.USER
        )

        assert alarm_switch_entity_id(hass, "entry-a", "PANIC") is None

    async def test_get_for_sensor_returns_enabled_actions_watching_it(
        self, hass
    ) -> None:
        manager = ActionManager(hass)
        await manager.async_setup()
        watching = await manager.async_create(
            name="Door",
            sensor_entity_ids=["binary_sensor.door"],
            targets=[target("entry-a", None)],
        )
        await manager.async_create(
            name="Door, disabled",
            sensor_entity_ids=["binary_sensor.door"],
            targets=[target("entry-a", None)],
            enabled=False,
        )
        await manager.async_create(
            name="Window",
            sensor_entity_ids=["binary_sensor.window"],
            targets=[target("entry-a", None)],
        )

        found = await manager.async_get_for_sensor("binary_sensor.door")

        assert [action.id for action in found] == [watching.id]


def _no_targets_issue(hass, action_id: str):
    return ir.async_get(hass).async_get_issue(DOMAIN, f"action_no_targets_{action_id}")


@pytest.mark.usefixtures("mock_abode", "abode_entries")
class TestDropEntryTargets:
    """Removing an account drops its targets from every action."""

    @pytest.fixture
    async def manager(self, hass) -> ActionManager:
        manager = ActionManager(hass)
        await manager.async_setup()
        return manager

    async def _only_b(self, manager: ActionManager) -> AbodeAction:
        return await manager.async_create(
            name="Only B",
            sensor_entity_ids=["binary_sensor.door"],
            targets=[target("entry-b", None)],
        )

    async def test_an_action_left_empty_is_disabled_kept_and_reported(
        self, hass, manager
    ) -> None:
        both = await manager.async_create(
            name="Both",
            sensor_entity_ids=["binary_sensor.door"],
            targets=[target("entry-a", None), target("entry-b", None)],
        )
        only_b = await self._only_b(manager)

        await manager.async_drop_entry_targets("entry-b")

        kept = await manager.async_get(both.id)
        assert kept is not None
        assert [t.config_entry_id for t in kept.targets] == ["entry-a"]
        assert kept.enabled is True
        assert _no_targets_issue(hass, both.id) is None
        emptied = await manager.async_get(only_b.id)
        assert emptied is not None
        assert emptied.targets == []
        assert emptied.enabled is False
        issue = _no_targets_issue(hass, only_b.id)
        assert issue is not None
        assert issue.severity is ir.IssueSeverity.WARNING
        assert not issue.is_fixable
        # Raised only at removal, so it has to survive a restart.
        assert issue.is_persistent
        assert issue.translation_placeholders == {"action_name": "Only B"}

    async def test_the_emptied_action_survives_a_reload(self, hass, manager) -> None:
        """Otherwise the next load would drop it as corrupt, issue and all."""
        only_b = await self._only_b(manager)
        await manager.async_drop_entry_targets("entry-b")

        reloaded = ActionStore(hass)
        await reloaded.async_load()

        action = reloaded.get(only_b.id)
        assert action is not None
        assert action.targets == []
        assert _get_repair_issue(hass) is None

    async def test_an_emptied_action_cannot_be_enabled(self, manager) -> None:
        only_b = await self._only_b(manager)
        await manager.async_drop_entry_targets("entry-b")

        with pytest.raises(ValueError, match="target"):
            await manager.async_toggle(only_b.id)

    async def test_saving_with_a_target_clears_the_issue(self, hass, manager) -> None:
        only_b = await self._only_b(manager)
        await manager.async_drop_entry_targets("entry-b")

        await manager.async_update(
            only_b.id, targets=[target("entry-a", None)], enabled=True
        )

        assert _no_targets_issue(hass, only_b.id) is None

    async def test_deleting_clears_the_issue(self, hass, manager) -> None:
        only_b = await self._only_b(manager)
        await manager.async_drop_entry_targets("entry-b")

        await manager.async_delete(only_b.id)

        assert _no_targets_issue(hass, only_b.id) is None

    async def test_nothing_to_drop_does_not_write(self, hass, hass_storage) -> None:
        """Removing an account with no actions must not create the v2 file."""
        store = ActionStore(hass)
        await store.async_load()

        assert await store.async_drop_entry_targets("entry-b") == []
        await hass.async_block_till_done()

        assert STORAGE_KEY_V2 not in hass_storage
