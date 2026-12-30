"""Integration tests for Actions functionality.

These tests verify the full action system including:
- WebSocket API through actual HA WebSocket client
- ActionTriggerCoordinator with real state changes
- End-to-end action trigger flow

These tests require the mock Abode server to be running.
"""

from pathlib import Path
from unittest.mock import patch

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import STATE_OFF, STATE_ON
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.abode_security.action_manager import ActionManager
from custom_components.abode_security.action_trigger import ActionTriggerCoordinator
from custom_components.abode_security.config_store import ConfigStore
from custom_components.abode_security.const import DOMAIN
from custom_components.abode_security.websocket_api import (
    async_register_websocket_commands,
)

from .common import (
    install_shared_runtime,
    register_abode_panel,
    register_alarm_switch,
    target,
)

# Every key `abode_security.action_triggered` carries. Kept as one set so a
# payload change has to be made deliberately in both tests below rather than
# only in whichever one happened to be updated.
EXPECTED_EVENT_KEYS = {
    # 7 original
    "action_id",
    "action_name",
    "triggered_by",
    "mode",
    "alarms_triggered",
    "alarms_failed",
    "timestamp",
    # 6 sensor context
    "sensor_friendly_name",
    "sensor_device_class",
    "previous_state",
    "new_state",
    "sensor_area_id",
    "sensor_area_name",
    # 3 snapshot
    "camera_entity_id",
    "snapshot_path",
    "snapshot_error",
    # 3 outcome
    "alarm_outcome",
    "alarm_failures",
    "severity",
    # 1 per-target outcome
    "targets",
}


def _register_manual_alarm(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    alarm_type: str,
    object_id: str,
    name: str,
) -> str:
    """Register a manual alarm switch the way switch.py does.

    `entities/alarms` resolves through the entity registry by unique_id
    (``{alarm_id}-manual-alarm-{type}``) rather than by entity_id pattern, so
    tests have to register rather than just set a state.
    """
    registry = er.async_get(hass)
    entry = registry.async_get_or_create(
        domain="switch",
        platform=DOMAIN,
        unique_id=f"1-manual-alarm-{alarm_type}",
        suggested_object_id=object_id,
        config_entry=config_entry,
    )
    hass.states.async_set(entry.entity_id, STATE_OFF, {"friendly_name": name})
    return entry.entity_id


@pytest.fixture
def abode_entry(hass: HomeAssistant) -> MockConfigEntry:
    """The loaded Abode account the tests' action targets point at.

    Loaded because `modes/list` counts only the resolved account's targets.
    """
    entry = MockConfigEntry(domain=DOMAIN, title="Abode", state=ConfigEntryState.LOADED)
    entry.add_to_hass(hass)
    return entry


@pytest.fixture
async def integration_action_manager(hass: HomeAssistant):
    """Create an ActionManager for integration testing."""
    manager = ActionManager(hass)
    await manager.async_setup()
    return manager


@pytest.fixture
async def integration_config_store(hass: HomeAssistant):
    """Create a ConfigStore for integration testing."""
    store = ConfigStore(hass)
    await store.async_load()
    return store


@pytest.fixture
async def integration_setup(
    hass: HomeAssistant,
    integration_action_manager: ActionManager,
    integration_config_store: ConfigStore,
    abode_entry: MockConfigEntry,
):
    """Set up the full integration environment for testing."""
    # Register WebSocket commands
    async_register_websocket_commands(hass)

    # Create and start the coordinator
    coordinator = ActionTriggerCoordinator(
        hass, integration_action_manager, integration_config_store
    )
    await coordinator.async_start()
    install_shared_runtime(
        hass,
        action_manager=integration_action_manager,
        config_store=integration_config_store,
        trigger=coordinator,
    )

    yield {
        "action_manager": integration_action_manager,
        "config_store": integration_config_store,
        "coordinator": coordinator,
        "entry": abode_entry,
    }

    # Cleanup
    await coordinator.async_stop()


@pytest.mark.integration
class TestActionsIntegration:
    """Integration tests for the actions system."""

    async def test_full_action_crud_flow(
        self,
        hass: HomeAssistant,
        hass_ws_client,
        integration_setup,
    ) -> None:
        """Test complete CRUD flow through WebSocket API."""
        entry = integration_setup["entry"]
        register_alarm_switch(hass, entry, "PANIC")
        client = await hass_ws_client(hass)

        # 1. List actions (should be empty)
        await client.send_json({"id": 1, "type": "abode_security/actions/list"})
        response = await client.receive_json()
        assert response["success"]
        assert response["result"]["actions"] == []

        # 2. Create an action
        await client.send_json(
            {
                "id": 2,
                "type": "abode_security/actions/create",
                "name": "Integration Test Action",
                "targets": [target(entry.entry_id, "PANIC", ["home", "away"])],
                "sensor_entity_ids": ["binary_sensor.front_door"],
                "delay_seconds": 5,
            }
        )
        response = await client.receive_json()
        assert response["success"]
        action = response["result"]
        assert action["name"] == "Integration Test Action"
        assert action["targets"] == [target(entry.entry_id, "PANIC", ["home", "away"])]
        assert action["enabled"] is True
        action_id = action["id"]

        # 3. Get the action
        await client.send_json(
            {
                "id": 3,
                "type": "abode_security/actions/get",
                "action_id": action_id,
            }
        )
        response = await client.receive_json()
        assert response["success"]
        assert response["result"]["name"] == "Integration Test Action"

        # 4. Update the action
        await client.send_json(
            {
                "id": 4,
                "type": "abode_security/actions/update",
                "action_id": action_id,
                "name": "Updated Action Name",
                "delay_seconds": 10,
            }
        )
        response = await client.receive_json()
        assert response["success"]
        assert response["result"]["name"] == "Updated Action Name"
        assert response["result"]["delay_seconds"] == 10

        # 5. Toggle the action
        await client.send_json(
            {
                "id": 5,
                "type": "abode_security/actions/toggle",
                "action_id": action_id,
            }
        )
        response = await client.receive_json()
        assert response["success"]
        assert response["result"]["enabled"] is False

        # 6. Delete the action
        await client.send_json(
            {
                "id": 6,
                "type": "abode_security/actions/delete",
                "action_id": action_id,
            }
        )
        response = await client.receive_json()
        assert response["success"]

        # 7. Verify deletion
        await client.send_json({"id": 7, "type": "abode_security/actions/list"})
        response = await client.receive_json()
        assert response["success"]
        assert response["result"]["actions"] == []

    async def test_modes_list_returns_correct_format(
        self,
        hass: HomeAssistant,
        hass_ws_client,
        integration_setup,  # noqa: ARG002
    ) -> None:
        """Test that modes list returns properly formatted response."""
        client = await hass_ws_client(hass)

        await client.send_json({"id": 1, "type": "abode_security/modes/list"})
        response = await client.receive_json()

        assert response["success"]
        # Response should have 'modes' key containing list
        assert "modes" in response["result"]
        modes = response["result"]["modes"]

        # Should have 3 modes
        assert len(modes) == 3

        # Each mode should have required fields
        for mode in modes:
            assert "id" in mode
            assert "name" in mode
            assert "icon" in mode
            assert "action_count" in mode
            assert "active" in mode

        # Verify specific modes exist
        mode_ids = [m["id"] for m in modes]
        assert "standby" in mode_ids
        assert "home" in mode_ids
        assert "away" in mode_ids

    async def test_sensors_list_returns_correct_format(
        self,
        hass: HomeAssistant,
        hass_ws_client,
        integration_setup,  # noqa: ARG002
    ) -> None:
        """Test that sensors list returns properly formatted response."""
        # Add some test binary sensors
        hass.states.async_set(
            "binary_sensor.test_door",
            STATE_OFF,
            {"device_class": "door", "friendly_name": "Test Door"},
        )
        hass.states.async_set(
            "binary_sensor.test_motion",
            STATE_OFF,
            {"device_class": "motion", "friendly_name": "Test Motion"},
        )

        client = await hass_ws_client(hass)

        await client.send_json({"id": 1, "type": "abode_security/entities/sensors"})
        response = await client.receive_json()

        assert response["success"]
        # Response should have 'sensors' key
        assert "sensors" in response["result"]
        sensors = response["result"]["sensors"]

        # Sensors should be grouped by device class
        assert isinstance(sensors, dict)

        # Our test sensors should be in appropriate groups
        assert "door" in sensors
        assert "motion" in sensors

        # Each sensor should have required fields
        for device_class, sensor_list in sensors.items():
            for sensor in sensor_list:
                assert "entity_id" in sensor
                assert "name" in sensor
                assert "state" in sensor

    async def test_alarms_list_returns_correct_format(
        self,
        hass: HomeAssistant,
        hass_ws_client,
        integration_setup,
    ) -> None:
        """Test that alarms list returns properly formatted response.

        Registered rather than state-set, and deliberately under object_ids
        that do *not* match the old `switch.abode_*_alarm` pattern: the picker
        resolves through the entity registry by unique_id precisely so that
        renaming the panel device (which HA offers to do to the entity_ids
        too) stops emptying the list. Naming them `abode_*_alarm` here would
        pass under the old implementation as well and pin nothing.
        """
        entry = integration_setup["entry"]
        panic = _register_manual_alarm(
            hass, entry, "panic", "front_hall_panel_panic", "Front Hall Panel Panic"
        )
        silent = _register_manual_alarm(
            hass,
            entry,
            "silent_panic",
            "front_hall_panel_silent",
            "Front Hall Panel Silent",
        )
        medical = _register_manual_alarm(
            hass,
            entry,
            "medical",
            "front_hall_panel_medical",
            "Front Hall Panel Medical",
        )
        # BURGLAR is one of the four types `switch.py:MANUAL_ALARM_TYPES`
        # really does create a switch for, and one Abode rejects on
        # /panel/alarm with 400 errorCode 16013 — so it must be excluded here
        # rather than offered as an action that silently fails.
        _register_manual_alarm(
            hass,
            entry,
            "burglar",
            "front_hall_panel_burglar",
            "Front Hall Panel Burglar",
        )

        client = await hass_ws_client(hass)

        await client.send_json({"id": 1, "type": "abode_security/entities/alarms"})
        response = await client.receive_json()

        assert response["success"]
        # Response should have 'alarms' key
        assert "alarms" in response["result"]
        alarms = response["result"]["alarms"]

        # Each alarm should have required fields
        for alarm in alarms:
            assert "entity_id" in alarm
            assert "name" in alarm
            assert "type" in alarm

        # Every triggerable type, and only those, resolved by unique_id.
        assert {a["entity_id"] for a in alarms} == {panic, silent, medical}
        alarm_types = {a["type"] for a in alarms}
        assert alarm_types == {"panic", "silent_panic", "medical"}

    async def test_config_get_and_set(
        self,
        hass: HomeAssistant,
        hass_ws_client,
        integration_setup,  # noqa: ARG002
    ) -> None:
        """Test config get and set through WebSocket."""
        client = await hass_ws_client(hass)

        # Get initial config
        await client.send_json({"id": 1, "type": "abode_security/config/get"})
        response = await client.receive_json()
        assert response["success"]
        assert "debounce_seconds" in response["result"]

        # Update config
        new_debounce = 3.5
        await client.send_json(
            {
                "id": 2,
                "type": "abode_security/config/set",
                "debounce_seconds": new_debounce,
            }
        )
        response = await client.receive_json()
        assert response["success"]
        assert response["result"]["debounce_seconds"] == new_debounce

        # Verify change persisted
        await client.send_json({"id": 3, "type": "abode_security/config/get"})
        response = await client.receive_json()
        assert response["success"]
        assert response["result"]["debounce_seconds"] == new_debounce

    async def test_action_validation_errors(
        self,
        hass: HomeAssistant,
        hass_ws_client,
        integration_setup,
    ) -> None:
        """Test that validation errors are returned properly."""
        entry = integration_setup["entry"]
        register_alarm_switch(hass, entry, "PANIC")
        client = await hass_ws_client(hass)

        # Try to create action with empty name
        await client.send_json(
            {
                "id": 1,
                "type": "abode_security/actions/create",
                "name": "",
                "targets": [target(entry.entry_id, "PANIC", ["home"])],
                "sensor_entity_ids": ["binary_sensor.door"],
            }
        )
        response = await client.receive_json()
        assert not response["success"]
        assert response["error"]["code"] == "validation_error"

        # Try to create action with no modes (should fail voluptuous validation)
        await client.send_json(
            {
                "id": 2,
                "type": "abode_security/actions/create",
                "name": "Test",
                "targets": [target(entry.entry_id, "PANIC", [])],
                "sensor_entity_ids": ["binary_sensor.door"],
            }
        )
        response = await client.receive_json()
        assert not response["success"]

    async def test_untriggerable_alarm_target_is_rejected_over_websocket(
        self,
        hass: HomeAssistant,
        hass_ws_client,
        integration_setup,
    ) -> None:
        """The picker can't offer BURGLAR, but a raw WS call could still ask.

        The frontend filter, the `ServiceValidationError` at arm time, and the
        audit repair issue all leave the record creatable. This is the check
        that makes it unreachable through the supported API (#193).

        The switch exists, so only the alarm type itself can be what's refused.
        """
        entry = integration_setup["entry"]
        _register_manual_alarm(
            hass,
            entry,
            "burglar",
            "front_hall_panel_burglar",
            "Front Hall Panel Burglar",
        )
        client = await hass_ws_client(hass)

        await client.send_json(
            {
                "id": 1,
                "type": "abode_security/actions/create",
                "name": "Call the police",
                "targets": [target(entry.entry_id, "BURGLAR", ["away"])],
                "sensor_entity_ids": ["binary_sensor.door"],
            }
        )
        response = await client.receive_json()

        assert not response["success"]
        # The targets schema only admits triggerable types, so the refusal
        # comes from voluptuous rather than ActionManager.
        assert response["error"]["code"] == "invalid_format"
        assert "BURGLAR" in response["error"]["message"]

        # And nothing was stored.
        await client.send_json({"id": 2, "type": "abode_security/actions/list"})
        response = await client.receive_json()
        assert response["success"]
        assert response["result"]["actions"] == []

    async def test_modes_action_count_updates(
        self,
        hass: HomeAssistant,
        hass_ws_client,
        integration_setup,
    ) -> None:
        """Test that mode action counts update when actions are added/removed."""
        entry = integration_setup["entry"]
        register_alarm_switch(hass, entry, "PANIC")
        client = await hass_ws_client(hass)

        # Get initial mode counts
        await client.send_json({"id": 1, "type": "abode_security/modes/list"})
        response = await client.receive_json()
        initial_counts = {
            m["id"]: m["action_count"] for m in response["result"]["modes"]
        }

        # Create an action for 'home' mode
        await client.send_json(
            {
                "id": 2,
                "type": "abode_security/actions/create",
                "name": "Count Test Action",
                "targets": [target(entry.entry_id, "PANIC", ["home"])],
                "sensor_entity_ids": ["binary_sensor.door"],
            }
        )
        response = await client.receive_json()
        assert response["success"]
        action_id = response["result"]["id"]

        # Check mode counts updated
        await client.send_json({"id": 3, "type": "abode_security/modes/list"})
        response = await client.receive_json()
        new_counts = {m["id"]: m["action_count"] for m in response["result"]["modes"]}

        assert new_counts["home"] == initial_counts["home"] + 1
        assert new_counts["away"] == initial_counts["away"]
        assert new_counts["standby"] == initial_counts["standby"]

        # Delete the action
        await client.send_json(
            {
                "id": 4,
                "type": "abode_security/actions/delete",
                "action_id": action_id,
            }
        )
        await client.receive_json()

        # Verify count went back down
        await client.send_json({"id": 5, "type": "abode_security/modes/list"})
        response = await client.receive_json()
        final_counts = {m["id"]: m["action_count"] for m in response["result"]["modes"]}
        assert final_counts["home"] == initial_counts["home"]


@pytest.mark.integration
class TestActionTriggerIntegration:
    """Integration tests for action triggering."""

    async def test_coordinator_triggers_on_sensor_change(
        self, hass: HomeAssistant, integration_setup
    ) -> None:
        """Test that coordinator triggers actions when sensors change state."""
        action_manager = integration_setup["action_manager"]
        entry = integration_setup["entry"]

        # Set up test entities
        register_abode_panel(hass, entry)
        hass.states.async_set(
            "alarm_control_panel.abode_alarm",
            "armed_home",  # This maps to 'home' mode
        )
        hass.states.async_set(
            "binary_sensor.test_sensor",
            STATE_OFF,
        )
        register_alarm_switch(hass, entry, "PANIC", "switch.abode_panic_alarm")
        hass.states.async_set(
            "switch.abode_panic_alarm",
            STATE_OFF,
        )

        # Create an action that should trigger
        action = await action_manager.async_create(
            name="Trigger Test",
            targets=[target(entry.entry_id, "PANIC", ["home"])],
            sensor_entity_ids=["binary_sensor.test_sensor"],
            delay_seconds=0,
        )

        # Verify initial state
        assert action.trigger_count == 0

        # Trigger the sensor
        hass.states.async_set(
            "binary_sensor.test_sensor",
            STATE_ON,
        )

        # Give the coordinator time to process
        await hass.async_block_till_done()

        # Check that action was triggered
        updated_action = await action_manager.async_get(action.id)
        assert updated_action is not None
        assert updated_action.trigger_count == 1
        assert updated_action.last_triggered is not None

    async def test_coordinator_respects_mode_filter(
        self, hass: HomeAssistant, integration_setup
    ) -> None:
        """Test that coordinator only triggers for matching modes."""
        action_manager = integration_setup["action_manager"]
        entry = integration_setup["entry"]

        # Set up test entities - alarm is in 'away' mode
        register_abode_panel(hass, entry)
        hass.states.async_set(
            "alarm_control_panel.abode_alarm",
            "armed_away",  # This maps to 'away' mode
        )
        hass.states.async_set(
            "binary_sensor.mode_test_sensor",
            STATE_OFF,
        )
        register_alarm_switch(hass, entry, "PANIC")

        # Create an action only for 'home' mode
        action = await action_manager.async_create(
            name="Mode Filter Test",
            # Only triggers in home mode
            targets=[target(entry.entry_id, "PANIC", ["home"])],
            sensor_entity_ids=["binary_sensor.mode_test_sensor"],
        )

        # Trigger the sensor
        hass.states.async_set(
            "binary_sensor.mode_test_sensor",
            STATE_ON,
        )
        await hass.async_block_till_done()

        # Action should NOT have triggered (wrong mode)
        updated_action = await action_manager.async_get(action.id)
        assert updated_action is not None
        assert updated_action.trigger_count == 0

    async def test_coordinator_respects_enabled_state(
        self, hass: HomeAssistant, integration_setup
    ) -> None:
        """Test that disabled actions are not triggered."""
        action_manager = integration_setup["action_manager"]
        entry = integration_setup["entry"]

        # Set up test entities
        register_abode_panel(hass, entry)
        hass.states.async_set(
            "alarm_control_panel.abode_alarm",
            "armed_home",
        )
        hass.states.async_set(
            "binary_sensor.enabled_test_sensor",
            STATE_OFF,
        )
        register_alarm_switch(hass, entry, "PANIC")

        # Create a disabled action
        action = await action_manager.async_create(
            name="Disabled Action Test",
            targets=[target(entry.entry_id, "PANIC", ["home"])],
            sensor_entity_ids=["binary_sensor.enabled_test_sensor"],
            enabled=False,
        )

        # Trigger the sensor
        hass.states.async_set(
            "binary_sensor.enabled_test_sensor",
            STATE_ON,
        )
        await hass.async_block_till_done()

        # Action should NOT have triggered (disabled)
        updated_action = await action_manager.async_get(action.id)
        assert updated_action is not None
        assert updated_action.trigger_count == 0

    async def test_coordinator_fires_event(
        self, hass: HomeAssistant, integration_setup
    ) -> None:
        """Test that coordinator fires HA event when action triggers."""
        action_manager = integration_setup["action_manager"]
        events_fired = []

        # Listen for events
        def event_listener(event):
            events_fired.append(event)

        hass.bus.async_listen("abode_security.action_triggered", event_listener)
        entry = integration_setup["entry"]

        # Set up test entities
        register_abode_panel(hass, entry)
        hass.states.async_set(
            "alarm_control_panel.abode_alarm",
            "armed_home",
        )
        hass.states.async_set(
            "binary_sensor.event_test_sensor",
            STATE_OFF,
        )
        register_alarm_switch(hass, entry, "PANIC")

        # Create an action
        action = await action_manager.async_create(
            name="Event Test Action",
            targets=[target(entry.entry_id, "PANIC", ["home"])],
            sensor_entity_ids=["binary_sensor.event_test_sensor"],
            delay_seconds=0,
        )

        # Trigger the sensor
        hass.states.async_set(
            "binary_sensor.event_test_sensor",
            STATE_ON,
        )
        await hass.async_block_till_done()

        # Verify event was fired
        assert len(events_fired) == 1
        event_data = events_fired[0].data
        assert event_data["action_id"] == action.id
        assert event_data["action_name"] == "Event Test Action"
        assert event_data["triggered_by"] == "binary_sensor.event_test_sensor"
        assert event_data["mode"] == "home"

    async def test_multiple_actions_can_trigger(
        self, hass: HomeAssistant, integration_setup
    ) -> None:
        """Test that multiple actions can trigger from the same sensor."""
        action_manager = integration_setup["action_manager"]
        entry = integration_setup["entry"]

        # Set up test entities
        register_abode_panel(hass, entry)
        hass.states.async_set(
            "alarm_control_panel.abode_alarm",
            "armed_home",
        )
        hass.states.async_set(
            "binary_sensor.multi_test_sensor",
            STATE_OFF,
        )
        register_alarm_switch(hass, entry, "PANIC")
        register_alarm_switch(hass, entry, "MEDICAL")

        # Create two actions for the same sensor
        action1 = await action_manager.async_create(
            name="Multi Test 1",
            targets=[target(entry.entry_id, "PANIC", ["home"])],
            sensor_entity_ids=["binary_sensor.multi_test_sensor"],
        )
        action2 = await action_manager.async_create(
            name="Multi Test 2",
            targets=[target(entry.entry_id, "MEDICAL", ["home"])],
            sensor_entity_ids=["binary_sensor.multi_test_sensor"],
        )

        # Trigger the sensor
        hass.states.async_set(
            "binary_sensor.multi_test_sensor",
            STATE_ON,
        )
        await hass.async_block_till_done()

        # Both actions should have triggered
        updated1 = await action_manager.async_get(action1.id)
        updated2 = await action_manager.async_get(action2.id)

        assert updated1.trigger_count == 1
        assert updated2.trigger_count == 1

    async def test_enriched_event_payload_all_20_keys(
        self, hass: HomeAssistant, integration_setup
    ) -> None:
        """Fired event includes 7 original + 6 context + 3 snapshot + 3 outcome + 1 targets keys."""
        action_manager = integration_setup["action_manager"]
        events_fired = []

        def event_listener(event):
            events_fired.append(event)

        hass.bus.async_listen("abode_security.action_triggered", event_listener)

        entry = integration_setup["entry"]

        # Set up sensor state with known friendly_name and device_class
        register_abode_panel(hass, entry)
        hass.states.async_set("alarm_control_panel.abode_alarm", "armed_home")
        hass.states.async_set(
            "binary_sensor.enriched_sensor",
            STATE_OFF,
            {"friendly_name": "Enriched Door", "device_class": "door"},
        )
        # Registered, so the target passes create-time validation, but never
        # given a state: the switch entity was never added to hass.
        register_alarm_switch(hass, entry, "PANIC", "switch.abode_panic_alarm")

        action = await action_manager.async_create(
            name="Enriched Payload Test",
            targets=[target(entry.entry_id, "PANIC", ["home"])],
            sensor_entity_ids=["binary_sensor.enriched_sensor"],
            delay_seconds=0,
        )

        # Trigger the sensor
        hass.states.async_set(
            "binary_sensor.enriched_sensor",
            STATE_ON,
            {"friendly_name": "Enriched Door", "device_class": "door"},
        )
        await hass.async_block_till_done()

        assert len(events_fired) == 1
        event_data = events_fired[0].data

        # All 20 keys must be present
        # (7 original + 6 Phase 1 context + 3 Phase 2 snapshot + 3 outcome + 1 targets)
        assert set(event_data.keys()) == EXPECTED_EVENT_KEYS

        # Original 7 keys
        assert event_data["action_id"] == action.id
        assert event_data["action_name"] == "Enriched Payload Test"
        assert event_data["triggered_by"] == "binary_sensor.enriched_sensor"
        assert event_data["mode"] == "home"
        assert isinstance(event_data["alarms_triggered"], list)
        assert isinstance(event_data["alarms_failed"], list)
        assert isinstance(event_data["timestamp"], str)

        # 3 outcome keys. The action's alarm switch has no state, so nothing
        # was armed — the payload has to say so rather than look like a
        # successful trigger.
        assert event_data["alarms_triggered"] == []
        assert event_data["alarms_failed"] == ["switch.abode_panic_alarm"]
        assert event_data["alarm_outcome"] == "failed"
        assert event_data["alarm_failures"] == {
            "switch.abode_panic_alarm": "entity_missing"
        }
        assert event_data["severity"] == "critical"

        # 6 Phase 1 context keys
        assert event_data["sensor_friendly_name"] == "Enriched Door"
        assert event_data["sensor_device_class"] == "door"
        assert event_data["previous_state"] == "off"
        assert event_data["new_state"] == "on"
        assert event_data["sensor_area_id"] is None  # no area assigned
        assert event_data["sensor_area_name"] is None

        # 3 Phase 2 snapshot keys — sensor not in device registry, so no camera
        assert event_data["camera_entity_id"] is None
        assert event_data["snapshot_path"] is None
        assert event_data["snapshot_error"] is None

    async def test_snapshot_capture_with_co_located_camera_all_20_keys(
        self, hass: HomeAssistant, integration_setup, tmp_path: Path
    ) -> None:
        """Snapshot is captured and the full 20-key event payload is present.

        Registers a camera on the same device as the triggering sensor, patches
        camera.snapshot to write a tiny JPEG, triggers in home mode, and asserts:
        - snapshot_path points at an existing file
        - all 20 keys are present
        - the 7 original backwards-compat keys keep their types

        The 3 outcome keys are only checked for presence here; their values are
        asserted in `test_enriched_event_payload_all_20_keys`.
        """
        action_manager = integration_setup["action_manager"]
        events_fired = []

        def event_listener(event):
            events_fired.append(event)

        hass.bus.async_listen("abode_security.action_triggered", event_listener)

        # Register binary_sensor and camera on the same device
        config_entry = MockConfigEntry(domain="test_snap_integ")
        config_entry.add_to_hass(hass)
        device_reg = dr.async_get(hass)
        device = device_reg.async_get_or_create(
            config_entry_id=config_entry.entry_id,
            identifiers={("test_snap_integ", "snap_integ_dev")},
        )
        entity_reg = er.async_get(hass)
        sensor_entry = entity_reg.async_get_or_create(
            "binary_sensor", "test_snap_integ", "integ_door", device_id=device.id
        )
        camera_entry = entity_reg.async_get_or_create(
            "camera", "test_snap_integ", "integ_cam", device_id=device.id
        )
        sensor_entity_id = sensor_entry.entity_id
        camera_entity_id = camera_entry.entity_id

        # Patch hass.config.path so snapshot writes under tmp_path
        orig_config_path = hass.config.path

        def patched_config_path(arg: str) -> str:
            if arg == "www":
                return str(tmp_path)
            return orig_config_path(arg)

        abode_entry = integration_setup["entry"]
        register_alarm_switch(hass, abode_entry, "PANIC")
        action = await action_manager.async_create(
            name="Snapshot Integ Test",
            targets=[target(abode_entry.entry_id, "PANIC", ["home"])],
            sensor_entity_ids=[sensor_entity_id],
            delay_seconds=0,
        )

        register_abode_panel(hass, abode_entry)
        hass.states.async_set("alarm_control_panel.abode_alarm", "armed_home")
        hass.states.async_set(sensor_entity_id, STATE_OFF)
        await hass.async_block_till_done()

        # Patch camera.snapshot service to write a minimal JPEG payload
        async def fake_snapshot_service(service_call):
            filename = service_call.data["filename"]

            def _write():
                dest = Path(filename)
                dest.parent.mkdir(parents=True, exist_ok=True)
                # Minimal valid JPEG: SOI + EOI markers
                dest.write_bytes(b"\xff\xd8\xff\xd9")

            await hass.async_add_executor_job(_write)

        hass.services.async_register("camera", "snapshot", fake_snapshot_service)

        with patch.object(hass.config, "path", side_effect=patched_config_path):
            hass.states.async_set(sensor_entity_id, STATE_ON)
            await hass.async_block_till_done()

        assert len(events_fired) == 1
        event_data = events_fired[0].data

        # All 20 keys must be present
        assert set(event_data.keys()) == EXPECTED_EVENT_KEYS

        # Original 7 keys — types unchanged for backwards-compat
        assert event_data["action_id"] == action.id
        assert event_data["action_name"] == "Snapshot Integ Test"
        assert event_data["triggered_by"] == sensor_entity_id
        assert event_data["mode"] == "home"
        assert isinstance(event_data["alarms_triggered"], list)
        assert isinstance(event_data["alarms_failed"], list)
        assert isinstance(event_data["timestamp"], str)

        # Phase 2 snapshot keys
        assert event_data["camera_entity_id"] == camera_entity_id
        assert event_data["snapshot_path"] is not None
        assert event_data["snapshot_path"].startswith(
            "/local/abode_security_snapshots/"
        )
        assert event_data["snapshot_error"] is None

        # File exists on disk under tmp_path
        relative = event_data["snapshot_path"].removeprefix("/local/")
        snapshot_file = tmp_path / relative
        assert snapshot_file.exists(), f"Snapshot file not found: {snapshot_file}"
        assert snapshot_file.read_bytes()[:2] == b"\xff\xd8"  # JPEG SOI marker
