"""Tests for the WebSocket API module."""

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import CONF_PASSWORD, CONF_USERNAME
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant.common import MockConfigEntry

from custom_components.abode_security.action_manager import (
    MAX_NAME_LENGTH,
    ActionManager,
)
from custom_components.abode_security.action_trigger import ActionTriggerCoordinator
from custom_components.abode_security.config_store import ConfigStore
from custom_components.abode_security.const import CONTEXT_ID_PREFIX, DOMAIN
from custom_components.abode_security.scheduling.mode_changer import HAModeChanger
from custom_components.abode_security.shared_runtime import DATA_SHARED
from custom_components.abode_security.websocket_api import (
    async_register_websocket_commands,
)

from .common import (
    install_loaded_entry,
    install_shared_runtime,
    register_abode_panel,
    register_alarm_switch,
    target,
)


@pytest.fixture
async def action_manager(hass):
    """Create an ActionManager for testing."""
    manager = ActionManager(hass)
    await manager.async_setup()
    return manager


@pytest.fixture
async def config_store(hass):
    """Create a ConfigStore for testing."""
    store = ConfigStore(hass)
    await store.async_load()
    return store


@pytest.fixture
async def setup_websocket_api(hass, action_manager, config_store):
    """Set up WebSocket API with a shared runtime and one loaded account."""
    # `actions/test` arms alarms through the coordinator's verified helper
    # rather than its own copy of the service call, so the fixture has to
    # provide one — as integration setup does in shared_runtime.py.
    install_shared_runtime(
        hass,
        action_manager=action_manager,
        config_store=config_store,
        trigger=ActionTriggerCoordinator(hass, action_manager, config_store),
    )
    entry = install_loaded_entry(hass)
    entry.runtime_data.mode_changer = HAModeChanger(hass, entry.entry_id)
    register_abode_panel(hass, entry)
    async_register_websocket_commands(hass)
    return action_manager


def _loaded_entry(hass):
    """The one loaded account the fixture installs."""
    (entry,) = hass.config_entries.async_loaded_entries(DOMAIN)
    return entry


def _alarm_target(
    hass,
    modes: list[str],
    alarm_type: str = "PANIC",
    entity_id: str = "switch.panic_alarm",
) -> dict:
    """Register the loaded account's ``alarm_type`` switch; return a target on it."""
    entry = _loaded_entry(hass)
    register_alarm_switch(hass, entry, alarm_type, entity_id=entity_id)
    return target(entry.entry_id, alarm_type, modes=modes)


def _get_manager(hass):
    """Get the shared ActionManager."""
    return hass.data[DATA_SHARED].action_manager


def _get_config_store(hass):
    """Get the shared ConfigStore."""
    return hass.data[DATA_SHARED].config_store


@pytest.mark.usefixtures("mock_abode", "setup_websocket_api")
class TestWebSocketActionsAPI:
    """Tests for WebSocket actions API."""

    # --- List Actions ---

    async def test_ws_actions_list_empty(self, hass, hass_ws_client) -> None:
        """Test listing actions when none exist."""
        client = await hass_ws_client(hass)
        await client.send_json({"id": 1, "type": "abode_security/actions/list"})
        response = await client.receive_json()

        assert response["success"]
        assert response["result"]["actions"] == []

    async def test_ws_actions_list_with_data(self, hass, hass_ws_client) -> None:
        """Test listing actions with existing data."""
        manager = _get_manager(hass)
        await manager.async_create(
            name="Test Action",
            sensor_entity_ids=["binary_sensor.door"],
            targets=[_alarm_target(hass, ["home"])],
        )

        client = await hass_ws_client(hass)
        await client.send_json({"id": 1, "type": "abode_security/actions/list"})
        response = await client.receive_json()

        assert response["success"]
        assert len(response["result"]["actions"]) == 1
        assert response["result"]["actions"][0]["name"] == "Test Action"

    # --- Get Action ---

    async def test_ws_actions_get(self, hass, hass_ws_client) -> None:
        """Test getting a single action by ID."""
        manager = _get_manager(hass)
        action = await manager.async_create(
            name="Test Action",
            sensor_entity_ids=["binary_sensor.door"],
            targets=[_alarm_target(hass, ["home"])],
        )

        client = await hass_ws_client(hass)
        await client.send_json(
            {
                "id": 1,
                "type": "abode_security/actions/get",
                "action_id": action.id,
            }
        )
        response = await client.receive_json()

        assert response["success"]
        assert response["result"]["id"] == action.id
        assert response["result"]["name"] == "Test Action"

    async def test_ws_actions_get_not_found(self, hass, hass_ws_client) -> None:
        """Test getting a non-existent action returns error."""
        client = await hass_ws_client(hass)
        await client.send_json(
            {
                "id": 1,
                "type": "abode_security/actions/get",
                "action_id": "non-existent",
            }
        )
        response = await client.receive_json()

        assert not response["success"]
        assert response["error"]["code"] == "not_found"

    # --- Create Action ---

    async def test_ws_actions_create(self, hass, hass_ws_client) -> None:
        """Test creating a new action."""
        client = await hass_ws_client(hass)
        await client.send_json(
            {
                "id": 1,
                "type": "abode_security/actions/create",
                "name": "New Action",
                "sensor_entity_ids": ["binary_sensor.door"],
                "targets": [_alarm_target(hass, ["home"])],
            }
        )
        response = await client.receive_json()

        assert response["success"]
        assert response["result"]["name"] == "New Action"
        assert "id" in response["result"]
        assert response["result"]["enabled"] is True

    async def test_ws_actions_create_with_targets_lists_them(
        self, hass, hass_ws_client
    ) -> None:
        panic = _alarm_target(hass, ["away"])
        event_only = target(_loaded_entry(hass).entry_id, None, modes=["home"])
        client = await hass_ws_client(hass)
        await client.send_json(
            {
                "id": 1,
                "type": "abode_security/actions/create",
                "name": "Two targets",
                "sensor_entity_ids": ["binary_sensor.door"],
                "targets": [panic, event_only],
            }
        )
        assert (await client.receive_json())["success"]

        await client.send_json({"id": 2, "type": "abode_security/actions/list"})
        response = await client.receive_json()

        (action,) = response["result"]["actions"]
        assert action["targets"] == [panic, event_only]
        assert "modes" not in action
        assert "alarm_entity_ids" not in action

    async def test_ws_actions_create_with_the_old_shape_is_a_schema_error(
        self, hass, hass_ws_client
    ) -> None:
        client = await hass_ws_client(hass)
        await client.send_json(
            {
                "id": 1,
                "type": "abode_security/actions/create",
                "name": "Old shape",
                "sensor_entity_ids": ["binary_sensor.door"],
                "modes": ["away"],
                "alarm_entity_ids": [],
            }
        )
        response = await client.receive_json()

        assert not response["success"]
        assert response["error"]["code"] == "invalid_format"
        assert await _get_manager(hass).async_get_all() == []

    async def test_ws_actions_create_with_delay(self, hass, hass_ws_client) -> None:
        """Test creating an action with delay."""
        client = await hass_ws_client(hass)
        await client.send_json(
            {
                "id": 1,
                "type": "abode_security/actions/create",
                "name": "Delayed Action",
                "sensor_entity_ids": ["binary_sensor.motion"],
                "targets": [_alarm_target(hass, ["away"])],
                "delay_seconds": 30,
            }
        )
        response = await client.receive_json()

        assert response["success"]
        assert response["result"]["delay_seconds"] == 30

    async def test_ws_actions_create_with_enabled_false(
        self, hass, hass_ws_client
    ) -> None:
        """`actions/create` honours an explicit `enabled: False` payload.

        Mirrors the `async_update` contract; without this, the only way
        to create a disabled action was to create-then-toggle, which races
        the `ActionTriggerCoordinator` on entity transitions during the
        gap (#103).
        """
        client = await hass_ws_client(hass)
        await client.send_json(
            {
                "id": 1,
                "type": "abode_security/actions/create",
                "name": "Disabled at create",
                "sensor_entity_ids": ["binary_sensor.door"],
                "targets": [_alarm_target(hass, ["home"])],
                "enabled": False,
            }
        )
        response = await client.receive_json()

        assert response["success"]
        assert response["result"]["enabled"] is False

    async def test_ws_actions_create_validation_error(
        self, hass, hass_ws_client
    ) -> None:
        """An empty `name` is a business-rule violation, not a shape error.

        The voluptuous schema only enforces *shape* bounds (type and the
        upper-length cap). The `"name must not be empty"` rule lives in
        `ActionManager._validate_action` so the error message is richer
        than voluptuous's generic `expected str with length >= 1`. We
        check both whitespace-only and empty-string here to lock down
        the runtime-validation boundary against accidental schema
        tightening (#102).
        """
        client = await hass_ws_client(hass)
        for msg_id, bad_name in ((1, ""), (2, "   ")):
            await client.send_json(
                {
                    "id": msg_id,
                    "type": "abode_security/actions/create",
                    "name": bad_name,
                    "sensor_entity_ids": ["binary_sensor.door"],
                    "targets": [_alarm_target(hass, ["home"])],
                }
            )
            response = await client.receive_json()

            assert not response["success"]
            assert response["error"]["code"] == "validation_error"

    async def test_ws_actions_create_invalid_mode_schema(
        self, hass, hass_ws_client
    ) -> None:
        """Test creating an action with invalid mode fails schema validation."""
        client = await hass_ws_client(hass)
        await client.send_json(
            {
                "id": 1,
                "type": "abode_security/actions/create",
                "name": "Test",
                "sensor_entity_ids": ["binary_sensor.door"],
                "targets": [_alarm_target(hass, ["invalid_mode"])],  # Invalid mode
            }
        )
        response = await client.receive_json()

        # Schema validation should reject invalid modes
        assert not response["success"]

    # --- Oversize payload guards (defense in depth, see issue #55) ---

    async def test_ws_actions_create_name_too_long(self, hass, hass_ws_client) -> None:
        """Schema rejects names longer than MAX_NAME_LENGTH."""
        client = await hass_ws_client(hass)
        await client.send_json(
            {
                "id": 1,
                "type": "abode_security/actions/create",
                "name": "x" * (MAX_NAME_LENGTH + 1),
                "sensor_entity_ids": ["binary_sensor.door"],
                "targets": [_alarm_target(hass, ["home"])],
            }
        )
        response = await client.receive_json()

        assert not response["success"]
        assert response["error"]["code"] == "invalid_format"

    async def test_ws_actions_create_too_many_modes(self, hass, hass_ws_client) -> None:
        """Schema rejects a target's mode list larger than VALID_MODES.

        VALID_MODES has 3 entries and the element validator already rejects
        unknown modes, so the only way to exceed the length cap is to include
        a duplicate — which is exactly what this case tests.
        """
        client = await hass_ws_client(hass)
        await client.send_json(
            {
                "id": 1,
                "type": "abode_security/actions/create",
                "name": "Test",
                "sensor_entity_ids": ["binary_sensor.door"],
                "targets": [_alarm_target(hass, ["home", "away", "standby", "home"])],
            }
        )
        response = await client.receive_json()

        assert not response["success"]
        assert response["error"]["code"] == "invalid_format"

    async def test_ws_actions_create_too_many_sensors(
        self, hass, hass_ws_client
    ) -> None:
        """Schema rejects sensor_entity_ids lists longer than 64."""
        client = await hass_ws_client(hass)
        await client.send_json(
            {
                "id": 1,
                "type": "abode_security/actions/create",
                "name": "Test",
                "sensor_entity_ids": [f"binary_sensor.door_{i}" for i in range(65)],
                "targets": [_alarm_target(hass, ["home"])],
            }
        )
        response = await client.receive_json()

        assert not response["success"]
        assert response["error"]["code"] == "invalid_format"

    async def test_ws_actions_create_rejects_bool_delay(
        self, hass, hass_ws_client
    ) -> None:
        """Schema rejects ``delay_seconds=True``/``False`` (bool is an int).

        ActionStore.from_dict rejects bools for delay_seconds and would drop
        the record as corrupt on next load — the schema must reject them too
        to keep all three layers consistent.
        """
        client = await hass_ws_client(hass)
        await client.send_json(
            {
                "id": 1,
                "type": "abode_security/actions/create",
                "name": "Test",
                "sensor_entity_ids": ["binary_sensor.door"],
                "targets": [_alarm_target(hass, ["home"])],
                "delay_seconds": True,
            }
        )
        response = await client.receive_json()

        assert not response["success"]
        assert response["error"]["code"] == "invalid_format"

    async def test_ws_actions_create_too_many_alarms(
        self, hass, hass_ws_client
    ) -> None:
        """Schema rejects target lists longer than 8."""
        client = await hass_ws_client(hass)
        await client.send_json(
            {
                "id": 1,
                "type": "abode_security/actions/create",
                "name": "Test",
                "sensor_entity_ids": ["binary_sensor.door"],
                "targets": [_alarm_target(hass, ["home"])] * 9,
            }
        )
        response = await client.receive_json()

        assert not response["success"]
        assert response["error"]["code"] == "invalid_format"

    # --- Update Action ---

    async def test_ws_actions_update(self, hass, hass_ws_client) -> None:
        """Test updating an action."""
        manager = _get_manager(hass)
        action = await manager.async_create(
            name="Original",
            sensor_entity_ids=["binary_sensor.door"],
            targets=[_alarm_target(hass, ["home"])],
        )

        client = await hass_ws_client(hass)
        await client.send_json(
            {
                "id": 1,
                "type": "abode_security/actions/update",
                "action_id": action.id,
                "name": "Updated",
            }
        )
        response = await client.receive_json()

        assert response["success"]
        assert response["result"]["name"] == "Updated"
        assert response["result"]["id"] == action.id

    async def test_ws_actions_update_not_found(self, hass, hass_ws_client) -> None:
        """Test updating a non-existent action returns error."""
        client = await hass_ws_client(hass)
        await client.send_json(
            {
                "id": 1,
                "type": "abode_security/actions/update",
                "action_id": "non-existent",
                "name": "Updated",
            }
        )
        response = await client.receive_json()

        assert not response["success"]
        assert response["error"]["code"] == "not_found"

    async def test_ws_actions_update_validation_error(
        self, hass, hass_ws_client
    ) -> None:
        """Empty / whitespace `name` on update is a business-rule violation.

        Mirrors the create-path contract (#102): the schema only enforces
        shape and the upper-length cap; emptiness is rejected by
        `_validate_action` so the error code is `validation_error`, not
        `invalid_format`.
        """
        manager = _get_manager(hass)
        action = await manager.async_create(
            name="Original",
            sensor_entity_ids=["binary_sensor.door"],
            targets=[_alarm_target(hass, ["home"])],
        )

        client = await hass_ws_client(hass)
        for msg_id, bad_name in ((1, ""), (2, "   ")):
            await client.send_json(
                {
                    "id": msg_id,
                    "type": "abode_security/actions/update",
                    "action_id": action.id,
                    "name": bad_name,
                }
            )
            response = await client.receive_json()

            assert not response["success"]
            assert response["error"]["code"] == "validation_error"

    async def test_ws_actions_update_name_too_long(self, hass, hass_ws_client) -> None:
        """Update schema applies the same oversize guards as create."""
        manager = _get_manager(hass)
        action = await manager.async_create(
            name="Original",
            sensor_entity_ids=["binary_sensor.door"],
            targets=[_alarm_target(hass, ["home"])],
        )

        client = await hass_ws_client(hass)
        await client.send_json(
            {
                "id": 1,
                "type": "abode_security/actions/update",
                "action_id": action.id,
                "name": "x" * (MAX_NAME_LENGTH + 1),
            }
        )
        response = await client.receive_json()

        assert not response["success"]
        assert response["error"]["code"] == "invalid_format"

    # --- Delete Action ---

    async def test_ws_actions_delete(self, hass, hass_ws_client) -> None:
        """Test deleting an action."""
        manager = _get_manager(hass)
        action = await manager.async_create(
            name="To Delete",
            sensor_entity_ids=["binary_sensor.door"],
            targets=[_alarm_target(hass, ["home"])],
        )

        client = await hass_ws_client(hass)
        await client.send_json(
            {
                "id": 1,
                "type": "abode_security/actions/delete",
                "action_id": action.id,
            }
        )
        response = await client.receive_json()

        assert response["success"]
        assert response["result"]["success"] is True

        # Verify deleted
        assert await manager.async_get(action.id) is None

    async def test_ws_actions_delete_not_found(self, hass, hass_ws_client) -> None:
        """Test deleting a non-existent action returns error."""
        client = await hass_ws_client(hass)
        await client.send_json(
            {
                "id": 1,
                "type": "abode_security/actions/delete",
                "action_id": "non-existent",
            }
        )
        response = await client.receive_json()

        assert not response["success"]
        assert response["error"]["code"] == "not_found"

    # --- Toggle Action ---

    async def test_ws_actions_toggle(self, hass, hass_ws_client) -> None:
        """Test toggling an action's enabled state."""
        manager = _get_manager(hass)
        action = await manager.async_create(
            name="Test",
            sensor_entity_ids=["binary_sensor.door"],
            targets=[_alarm_target(hass, ["home"])],
        )
        assert action.enabled is True

        client = await hass_ws_client(hass)
        await client.send_json(
            {
                "id": 1,
                "type": "abode_security/actions/toggle",
                "action_id": action.id,
            }
        )
        response = await client.receive_json()

        assert response["success"]
        assert response["result"]["enabled"] is False

        # Toggle again
        await client.send_json(
            {
                "id": 2,
                "type": "abode_security/actions/toggle",
                "action_id": action.id,
            }
        )
        response = await client.receive_json()

        assert response["success"]
        assert response["result"]["enabled"] is True

    async def test_ws_actions_toggle_not_found(self, hass, hass_ws_client) -> None:
        """Test toggling a non-existent action returns error."""
        client = await hass_ws_client(hass)
        await client.send_json(
            {
                "id": 1,
                "type": "abode_security/actions/toggle",
                "action_id": "non-existent",
            }
        )
        response = await client.receive_json()

        assert not response["success"]
        assert response["error"]["code"] == "not_found"

    async def test_ws_actions_toggle_refuses_an_action_with_no_targets(
        self, hass, hass_ws_client
    ) -> None:
        """Its accounts were removed; enabling it is a validation error."""
        manager = _get_manager(hass)
        action = await manager.async_create(
            name="Orphan",
            sensor_entity_ids=["binary_sensor.door"],
            targets=[_alarm_target(hass, ["home"])],
        )
        await manager.async_drop_entry_targets(action.targets[0].config_entry_id)

        client = await hass_ws_client(hass)
        await client.send_json(
            {"id": 1, "type": "abode_security/actions/toggle", "action_id": action.id}
        )
        response = await client.receive_json()

        assert not response["success"]
        assert response["error"]["code"] == "validation_error"

    # --- Test Action (Manual Trigger) ---

    async def test_ws_actions_test_reports_failure_as_a_protocol_error(
        self, hass, hass_ws_client
    ) -> None:
        """The Test button must not show success when no alarm was raised.

        A nested `result.success: false` is still a successful WS response,
        and the panel's `testAction()` discards the result body — so the user
        saw nothing at all. Fail the call instead.
        """
        manager = _get_manager(hass)
        # Registered (so create accepts it) but with no state: arming fails.
        action = await manager.async_create(
            name="Call the police",
            sensor_entity_ids=["binary_sensor.door"],
            targets=[_alarm_target(hass, ["away"], entity_id="switch.gone_missing")],
        )

        client = await hass_ws_client(hass)
        await client.send_json(
            {"id": 1, "type": "abode_security/actions/test", "action_id": action.id}
        )
        response = await client.receive_json()

        assert response["success"] is False
        assert response["error"]["code"] == "alarm_failed"
        assert "switch.gone_missing" in response["error"]["message"]
        assert "No alarm was raised" in response["error"]["message"]

    async def test_ws_actions_test_reports_a_switch_disabled_after_save(
        self, hass, hass_ws_client
    ) -> None:
        """A switch that no longer resolves fails under the target's label."""
        manager = _get_manager(hass)
        alarm = _alarm_target(hass, ["away"])
        action = await manager.async_create(
            name="Call the police",
            sensor_entity_ids=["binary_sensor.door"],
            targets=[alarm],
        )
        er.async_get(hass).async_update_entity(
            "switch.panic_alarm", disabled_by=er.RegistryEntryDisabler.USER
        )

        client = await hass_ws_client(hass)
        await client.send_json(
            {"id": 1, "type": "abode_security/actions/test", "action_id": action.id}
        )
        response = await client.receive_json()

        assert response["success"] is False
        assert response["error"]["code"] == "alarm_failed"
        label = f"{alarm['config_entry_id']}:PANIC"
        assert f"{label} (switch_not_found)" in response["error"]["message"]

    async def test_ws_actions_test_skips_event_only_targets(
        self, hass, hass_ws_client
    ) -> None:
        """Only alarm targets are fired; an event-only one has nothing to arm."""
        calls = []

        async def mock_turn_on(call) -> None:
            calls.append(call.data["entity_id"])

        hass.services.async_register("switch", "turn_on", mock_turn_on)
        manager = _get_manager(hass)
        alarm = _alarm_target(hass, ["away"])
        hass.states.async_set("switch.panic_alarm", "off")
        action = await manager.async_create(
            name="Panic and notify",
            sensor_entity_ids=["binary_sensor.door"],
            targets=[alarm, target(alarm["config_entry_id"], None, ["home"])],
        )

        client = await hass_ws_client(hass)
        await client.send_json(
            {"id": 1, "type": "abode_security/actions/test", "action_id": action.id}
        )
        response = await client.receive_json()

        assert response["success"] is True
        assert response["result"]["alarms_triggered"] == ["switch.panic_alarm"]
        assert calls == ["switch.panic_alarm"]

    async def test_ws_actions_test_partial_failure_does_not_claim_total_failure(
        self, hass, hass_ws_client
    ) -> None:
        """When one alarm arms and another fails, say so precisely.

        Reporting "No alarm was raised" while one actually did is the same
        class of inaccuracy this change set removes, just in the other
        direction — and the operator needs to know what fired so they can
        dismiss it.
        """
        manager = _get_manager(hass)
        action = await manager.async_create(
            name="Two alarms",
            sensor_entity_ids=["binary_sensor.door"],
            targets=[
                _alarm_target(hass, ["away"], "PANIC", "switch.works"),
                _alarm_target(hass, ["away"], "SILENT_PANIC", "switch.gone_missing"),
            ],
        )

        # After registration: an existing state would push the id to _2.
        hass.states.async_set("switch.works", "off")

        async def mock_service(_call):
            hass.states.async_set("switch.works", "on")

        hass.services.async_register("switch", "turn_on", mock_service)

        client = await hass_ws_client(hass)
        await client.send_json(
            {"id": 1, "type": "abode_security/actions/test", "action_id": action.id}
        )
        response = await client.receive_json()

        assert response["success"] is False
        message = response["error"]["message"]
        assert "No alarm was raised" not in message, message
        assert "1 of 2 alarms failed" in message
        assert "switch.works" in message, "must name what did fire"

    async def test_ws_actions_test(self, hass, hass_ws_client) -> None:
        """Test manually triggering an action."""
        manager = _get_manager(hass)
        action = await manager.async_create(
            name="Test",
            sensor_entity_ids=["binary_sensor.door"],
            targets=[_alarm_target(hass, ["home"])],
        )

        # Create a mock switch entity so the service call can succeed
        hass.states.async_set("switch.panic_alarm", "off")

        calls = []

        async def mock_service(call):
            calls.append(call)

        hass.services.async_register("switch", "turn_on", mock_service)

        client = await hass_ws_client(hass)
        await client.send_json(
            {
                "id": 1,
                "type": "abode_security/actions/test",
                "action_id": action.id,
            }
        )
        response = await client.receive_json()

        assert response["success"]
        assert "alarms_triggered" in response["result"]
        assert "switch.panic_alarm" in response["result"]["alarms_triggered"]

        # Verify service was called
        assert len(calls) == 1
        assert calls[0].data["entity_id"] == "switch.panic_alarm"

    async def test_ws_actions_test_not_found(self, hass, hass_ws_client) -> None:
        """Test triggering a non-existent action returns error."""
        client = await hass_ws_client(hass)
        await client.send_json(
            {
                "id": 1,
                "type": "abode_security/actions/test",
                "action_id": "non-existent",
            }
        )
        response = await client.receive_json()

        assert not response["success"]
        assert response["error"]["code"] == "not_found"

    async def test_ws_actions_test_multiple_alarms(self, hass, hass_ws_client) -> None:
        """Test triggering an action with multiple alarms."""
        manager = _get_manager(hass)
        action = await manager.async_create(
            name="Multi-alarm",
            sensor_entity_ids=["binary_sensor.door"],
            targets=[
                _alarm_target(hass, ["away"]),
                _alarm_target(hass, ["away"], "MEDICAL", "switch.fire_alarm"),
            ],
        )

        # Create mock switch entities
        hass.states.async_set("switch.panic_alarm", "off")
        hass.states.async_set("switch.fire_alarm", "off")

        calls = []

        async def mock_service(call):
            calls.append(call)

        hass.services.async_register("switch", "turn_on", mock_service)

        client = await hass_ws_client(hass)
        await client.send_json(
            {
                "id": 1,
                "type": "abode_security/actions/test",
                "action_id": action.id,
            }
        )
        response = await client.receive_json()

        assert response["success"]
        assert len(response["result"]["alarms_triggered"]) == 2
        assert len(calls) == 2


@pytest.mark.usefixtures("mock_abode", "setup_websocket_api")
class TestWebSocketAdminGating:
    """Verify admin-gating on WebSocket commands matches the policy in
    websocket_api.py's `async_register_websocket_commands` docstring.

    Non-admin users (HA "read-only" group) must be rejected with
    `unauthorized` for:
      - All mutating commands.
      - Topology-exposing read-only commands: actions/{list,get},
        entities/{sensors,alarms}.

    Non-admin users must be allowed for the two non-sensitive read-only
    commands: modes/list, config/get.
    """

    @pytest.mark.parametrize(
        ("command_type", "extra_payload"),
        [
            # Topology-exposing read-only commands.
            ("abode_security/actions/list", {}),
            ("abode_security/actions/get", {"action_id": "any"}),
            ("abode_security/entities/sensors", {}),
            ("abode_security/entities/alarms", {}),
            ("abode_security/entities/cameras", {}),
            # Mutating commands. Payloads are schema-valid so the request
            # reaches the @require_admin check rather than failing
            # earlier in @websocket_command's schema validator.
            (
                "abode_security/actions/create",
                {
                    "name": "x",
                    "sensor_entity_ids": ["binary_sensor.door"],
                    "targets": [target("any", "PANIC", modes=["home"])],
                },
            ),
            ("abode_security/actions/update", {"action_id": "any"}),
            ("abode_security/actions/delete", {"action_id": "any"}),
            ("abode_security/actions/toggle", {"action_id": "any"}),
            ("abode_security/actions/test", {"action_id": "any"}),
            ("abode_security/modes/set", {"mode_id": "home"}),
            ("abode_security/config/set", {}),
        ],
        ids=[
            "actions/list",
            "actions/get",
            "entities/sensors",
            "entities/alarms",
            "entities/cameras",
            "actions/create",
            "actions/update",
            "actions/delete",
            "actions/toggle",
            "actions/test",
            "modes/set",
            "config/set",
        ],
    )
    async def test_admin_gated_commands_reject_non_admin(
        self,
        hass,
        hass_ws_client,
        hass_read_only_access_token,
        command_type,
        extra_payload,
    ) -> None:
        """Non-admin users get `unauthorized` from admin-gated commands."""
        client = await hass_ws_client(hass, hass_read_only_access_token)
        await client.send_json({"id": 1, "type": command_type, **extra_payload})
        response = await client.receive_json()

        assert not response["success"]
        assert response["error"]["code"] == "unauthorized"

    async def test_modes_list_allowed_for_non_admin(
        self, hass, hass_ws_client, hass_read_only_access_token
    ) -> None:
        """`modes/list` returns mode metadata and current active state,
        which HA's state APIs already expose; non-admin users may call it."""
        client = await hass_ws_client(hass, hass_read_only_access_token)
        await client.send_json({"id": 1, "type": "abode_security/modes/list"})
        response = await client.receive_json()

        assert response["success"]

    async def test_config_get_allowed_for_non_admin(
        self, hass, hass_ws_client, hass_read_only_access_token
    ) -> None:
        """`config/get` exposes only non-sensitive settings; non-admin OK."""
        client = await hass_ws_client(hass, hass_read_only_access_token)
        await client.send_json({"id": 1, "type": "abode_security/config/get"})
        response = await client.receive_json()

        assert response["success"]


@pytest.mark.usefixtures("mock_abode")
class TestWebSocketActionsNotReady:
    """Tests for WebSocket API when action manager is not initialized."""

    async def test_ws_actions_list_not_ready(self, hass, hass_ws_client) -> None:
        """Test listing actions when manager not initialized."""
        # Register commands but don't set up action_manager
        async_register_websocket_commands(hass)

        client = await hass_ws_client(hass)
        await client.send_json({"id": 1, "type": "abode_security/actions/list"})
        response = await client.receive_json()

        assert not response["success"]
        assert response["error"]["code"] == "not_ready"


# --- Sub-Phase B: Entity Query Endpoints ---


@pytest.mark.usefixtures("mock_abode", "setup_websocket_api")
class TestWebSocketModesAPI:
    """Tests for WebSocket modes API."""

    async def test_ws_modes_list(self, hass, hass_ws_client) -> None:
        """Test listing modes returns all three modes."""
        client = await hass_ws_client(hass)
        await client.send_json({"id": 1, "type": "abode_security/modes/list"})
        response = await client.receive_json()

        assert response["success"]
        modes = response["result"]["modes"]
        assert len(modes) == 3

        mode_ids = {m["id"] for m in modes}
        assert mode_ids == {"standby", "home", "away"}

    async def test_ws_modes_list_with_active_mode(self, hass, hass_ws_client) -> None:
        """Test listing modes shows correct active mode."""
        # Set alarm panel to armed_home
        hass.states.async_set("alarm_control_panel.abode_alarm", "armed_home")

        client = await hass_ws_client(hass)
        await client.send_json({"id": 1, "type": "abode_security/modes/list"})
        response = await client.receive_json()

        assert response["success"]
        modes = response["result"]["modes"]

        home_mode = next(m for m in modes if m["id"] == "home")
        assert home_mode["active"] is True

        standby_mode = next(m for m in modes if m["id"] == "standby")
        assert standby_mode["active"] is False

        away_mode = next(m for m in modes if m["id"] == "away")
        assert away_mode["active"] is False

    async def test_ws_modes_list_disarmed(self, hass, hass_ws_client) -> None:
        """Test disarmed state maps to standby mode."""
        hass.states.async_set("alarm_control_panel.abode_alarm", "disarmed")

        client = await hass_ws_client(hass)
        await client.send_json({"id": 1, "type": "abode_security/modes/list"})
        response = await client.receive_json()

        assert response["success"]
        standby_mode = next(
            m for m in response["result"]["modes"] if m["id"] == "standby"
        )
        assert standby_mode["active"] is True

    async def test_ws_modes_list_with_action_count(self, hass, hass_ws_client) -> None:
        """Test modes include action counts."""
        manager = _get_manager(hass)
        await manager.async_create(
            name="Home Action",
            sensor_entity_ids=["binary_sensor.door"],
            targets=[_alarm_target(hass, ["home"])],
        )
        await manager.async_create(
            name="Away Action",
            sensor_entity_ids=["binary_sensor.motion"],
            targets=[_alarm_target(hass, ["away"])],
        )

        client = await hass_ws_client(hass)
        await client.send_json({"id": 1, "type": "abode_security/modes/list"})
        response = await client.receive_json()

        assert response["success"]
        modes = response["result"]["modes"]
        home_mode = next(m for m in modes if m["id"] == "home")
        assert home_mode["action_count"] == 1

        away_mode = next(m for m in modes if m["id"] == "away")
        assert away_mode["action_count"] == 1

        standby_mode = next(m for m in modes if m["id"] == "standby")
        assert standby_mode["action_count"] == 0

    async def test_ws_modes_list_counts_only_this_accounts_targets(
        self, hass, hass_ws_client
    ) -> None:
        """Another account's target is gated by its own panel, not this one."""
        other = MockConfigEntry(domain=DOMAIN, entry_id="other-account")
        other.add_to_hass(hass)
        manager = _get_manager(hass)
        await manager.async_create(
            name="Other house, away",
            sensor_entity_ids=["binary_sensor.door"],
            targets=[target("other-account", None, modes=["away"])],
        )
        await manager.async_create(
            name="Both houses, home",
            sensor_entity_ids=["binary_sensor.door"],
            targets=[
                target("other-account", None, modes=["away"]),
                target(_loaded_entry(hass).entry_id, None, modes=["home"]),
            ],
        )

        client = await hass_ws_client(hass)
        await client.send_json({"id": 1, "type": "abode_security/modes/list"})
        response = await client.receive_json()

        counts = {m["id"]: m["action_count"] for m in response["result"]["modes"]}
        assert counts == {"standby": 0, "home": 1, "away": 0}

    async def test_ws_modes_list_disabled_action_count(
        self, hass, hass_ws_client
    ) -> None:
        """Modes report disabled actions separately so the UI can surface them (#123).

        A disabled action belongs to its mode logically — it just won't fire.
        Counting only enabled actions makes disabled actions invisible in the
        mode card, so users assume nothing is configured.
        """
        manager = _get_manager(hass)
        await manager.async_create(
            name="Away Enabled",
            sensor_entity_ids=["binary_sensor.door"],
            targets=[_alarm_target(hass, ["away"])],
        )
        await manager.async_create(
            name="Away Disabled",
            sensor_entity_ids=["binary_sensor.motion"],
            targets=[_alarm_target(hass, ["away"])],
            enabled=False,
        )
        await manager.async_create(
            name="Home Disabled",
            sensor_entity_ids=["binary_sensor.window"],
            targets=[_alarm_target(hass, ["home"])],
            enabled=False,
        )

        client = await hass_ws_client(hass)
        await client.send_json({"id": 1, "type": "abode_security/modes/list"})
        response = await client.receive_json()

        assert response["success"]
        modes = response["result"]["modes"]

        away_mode = next(m for m in modes if m["id"] == "away")
        assert away_mode["action_count"] == 1
        assert away_mode["disabled_action_count"] == 1

        home_mode = next(m for m in modes if m["id"] == "home")
        assert home_mode["action_count"] == 0
        assert home_mode["disabled_action_count"] == 1

        standby_mode = next(m for m in modes if m["id"] == "standby")
        assert standby_mode["action_count"] == 0
        assert standby_mode["disabled_action_count"] == 0

    async def test_ws_modes_list_has_metadata(self, hass, hass_ws_client) -> None:
        """Test modes include name and icon metadata."""
        client = await hass_ws_client(hass)
        await client.send_json({"id": 1, "type": "abode_security/modes/list"})
        response = await client.receive_json()

        assert response["success"]
        for mode in response["result"]["modes"]:
            assert "name" in mode
            assert "icon" in mode
            assert mode["icon"].startswith("mdi:")

    async def test_ws_modes_list_includes_panel_entity_id(
        self, hass, hass_ws_client
    ) -> None:
        """Response includes `panel_entity_id` so the frontend can watch
        `hass.states[panel].state` for live reactivity (#124).

        Without this, the Modes tab reads the active mode from a stale
        snapshot returned at `modes/list` time and never reflects the
        SocketIO-driven state updates that follow an arm/disarm.
        """
        hass.states.async_set("alarm_control_panel.abode_alarm", "disarmed")

        client = await hass_ws_client(hass)
        await client.send_json({"id": 1, "type": "abode_security/modes/list"})
        response = await client.receive_json()

        assert response["success"]
        assert (
            response["result"]["panel_entity_id"] == "alarm_control_panel.abode_alarm"
        )

    async def test_ws_modes_list_panel_entity_id_none_when_no_panel(
        self, hass, hass_ws_client
    ) -> None:
        """`panel_entity_id` is None when no abode alarm panel is registered.

        The frontend treats None as "no live source" and falls back to the
        cached `active` flag, so the regression mode (pre-#124) still works
        for accounts without an alarm device.
        """
        # No alarm_control_panel state set — find_abode_alarm_panel returns None.
        client = await hass_ws_client(hass)
        await client.send_json({"id": 1, "type": "abode_security/modes/list"})
        response = await client.receive_json()

        assert response["success"]
        assert response["result"]["panel_entity_id"] is None

    # --- Set mode (#1) ---

    async def test_ws_modes_set_home(self, hass, hass_ws_client) -> None:
        """Setting mode=home calls alarm_arm_home on the abode panel.

        The service call's context.id must NOT start with CONTEXT_ID_PREFIX —
        user-initiated changes carry a default (non-schedule) context so Phase 3
        can distinguish them from schedule-initiated changes.
        """
        hass.states.async_set("alarm_control_panel.abode_alarm", "disarmed")

        calls = []

        async def mock_service(call):
            calls.append(call)

        hass.services.async_register(
            "alarm_control_panel", "alarm_arm_home", mock_service
        )

        client = await hass_ws_client(hass)
        await client.send_json(
            {
                "id": 1,
                "type": "abode_security/modes/set",
                "mode_id": "home",
            }
        )
        response = await client.receive_json()

        assert response["success"]
        assert response["result"]["mode_id"] == "home"
        assert len(calls) == 1
        assert calls[0].data["entity_id"] == "alarm_control_panel.abode_alarm"
        # User-initiated: context.id must not carry the schedule prefix
        assert not calls[0].context.id.startswith(CONTEXT_ID_PREFIX)

    async def test_ws_modes_set_away(self, hass, hass_ws_client) -> None:
        """Setting mode=away calls alarm_arm_away on the abode panel."""
        hass.states.async_set("alarm_control_panel.abode_alarm", "disarmed")

        calls = []

        async def mock_service(call):
            calls.append(call)

        hass.services.async_register(
            "alarm_control_panel", "alarm_arm_away", mock_service
        )

        client = await hass_ws_client(hass)
        await client.send_json(
            {
                "id": 1,
                "type": "abode_security/modes/set",
                "mode_id": "away",
            }
        )
        response = await client.receive_json()

        assert response["success"]
        assert len(calls) == 1
        assert calls[0].data["entity_id"] == "alarm_control_panel.abode_alarm"

    async def test_ws_modes_set_standby(self, hass, hass_ws_client) -> None:
        """Setting mode=standby calls alarm_disarm on the abode panel."""
        hass.states.async_set("alarm_control_panel.abode_alarm", "armed_home")

        calls = []

        async def mock_service(call):
            calls.append(call)

        hass.services.async_register(
            "alarm_control_panel", "alarm_disarm", mock_service
        )

        client = await hass_ws_client(hass)
        await client.send_json(
            {
                "id": 1,
                "type": "abode_security/modes/set",
                "mode_id": "standby",
            }
        )
        response = await client.receive_json()

        assert response["success"]
        assert len(calls) == 1
        assert calls[0].data["entity_id"] == "alarm_control_panel.abode_alarm"

    async def test_ws_modes_set_invalid_mode(self, hass, hass_ws_client) -> None:
        """Schema validation rejects unknown mode_id."""
        client = await hass_ws_client(hass)
        await client.send_json(
            {
                "id": 1,
                "type": "abode_security/modes/set",
                "mode_id": "intruder",
            }
        )
        response = await client.receive_json()

        assert not response["success"]
        # voluptuous schema validation surfaces as invalid_format
        assert response["error"]["code"] == "invalid_format"

    async def test_ws_modes_set_no_panel(self, hass, hass_ws_client) -> None:
        """No abode alarm_control_panel registered → set_mode_failed error.

        Panel lookup moved into HAModeChanger, so the error code is now
        set_mode_failed (wrapping ModeChangeFailed) rather than not_found.
        """
        # Intentionally no alarm_control_panel.abode_* state set.
        client = await hass_ws_client(hass)
        await client.send_json(
            {
                "id": 1,
                "type": "abode_security/modes/set",
                "mode_id": "home",
            }
        )
        response = await client.receive_json()

        assert not response["success"]
        assert response["error"]["code"] == "set_mode_failed"

    async def test_ws_modes_set_finds_renamed_entity_via_registry(
        self, hass, hass_ws_client
    ) -> None:
        """Renamed entity_id (e.g. alarm_control_panel.house) still resolves
        via entity registry lookup by platform=abode_security (#44).

        The pre-fix prefix heuristic (`startswith("alarm_control_panel.abode")`)
        misses any user-renamed entity. Registering with a non-standard entity_id
        in the entity registry simulates a rename: the registry entry retains
        platform=abode_security regardless of what the user renames it to.
        """
        registry = er.async_get(hass)
        # Register an Abode alarm panel under a non-prefix entity_id.
        registry.async_get_or_create(
            domain="alarm_control_panel",
            platform=DOMAIN,
            unique_id="abode-test-uid",
            suggested_object_id="house",  # → alarm_control_panel.house
            config_entry=_loaded_entry(hass),
        )
        hass.states.async_set("alarm_control_panel.house", "disarmed")

        calls = []

        async def mock_service(call):
            calls.append(call)

        hass.services.async_register(
            "alarm_control_panel", "alarm_arm_home", mock_service
        )

        client = await hass_ws_client(hass)
        await client.send_json(
            {
                "id": 1,
                "type": "abode_security/modes/set",
                "mode_id": "home",
            }
        )
        response = await client.receive_json()

        assert response["success"]
        assert len(calls) == 1
        assert calls[0].data["entity_id"] == "alarm_control_panel.house"

    async def test_ws_modes_list_finds_renamed_entity_via_registry(
        self, hass, hass_ws_client
    ) -> None:
        """Active-mode flag must resolve correctly even after entity rename (#44)."""
        registry = er.async_get(hass)
        registry.async_get_or_create(
            domain="alarm_control_panel",
            platform=DOMAIN,
            unique_id="abode-test-uid-list",
            suggested_object_id="my_security_system",
            config_entry=_loaded_entry(hass),
        )
        hass.states.async_set("alarm_control_panel.my_security_system", "armed_home")

        client = await hass_ws_client(hass)
        await client.send_json({"id": 1, "type": "abode_security/modes/list"})
        response = await client.receive_json()

        assert response["success"]
        home_mode = next(m for m in response["result"]["modes"] if m["id"] == "home")
        assert home_mode["active"] is True


@pytest.mark.usefixtures("mock_abode", "setup_websocket_api")
class TestWebSocketSensorsAPI:
    """Tests for WebSocket sensors API."""

    async def test_ws_entities_sensors_empty(self, hass, hass_ws_client) -> None:
        """Test listing sensors when none exist."""
        client = await hass_ws_client(hass)
        await client.send_json({"id": 1, "type": "abode_security/entities/sensors"})
        response = await client.receive_json()

        assert response["success"]
        assert response["result"]["sensors"] == {}

    async def test_ws_entities_sensors_grouped_by_device_class(
        self, hass, hass_ws_client
    ) -> None:
        """Test sensors are grouped by device_class."""
        hass.states.async_set(
            "binary_sensor.front_door",
            "off",
            {"device_class": "door", "friendly_name": "Front Door"},
        )
        hass.states.async_set(
            "binary_sensor.back_door",
            "on",
            {"device_class": "door", "friendly_name": "Back Door"},
        )
        hass.states.async_set(
            "binary_sensor.living_room_motion",
            "off",
            {"device_class": "motion", "friendly_name": "Living Room Motion"},
        )

        client = await hass_ws_client(hass)
        await client.send_json({"id": 1, "type": "abode_security/entities/sensors"})
        response = await client.receive_json()

        assert response["success"]
        sensors = response["result"]["sensors"]

        assert "door" in sensors
        assert len(sensors["door"]) == 2

        assert "motion" in sensors
        assert len(sensors["motion"]) == 1

    async def test_ws_entities_sensors_includes_state(
        self, hass, hass_ws_client
    ) -> None:
        """Test sensor info includes state."""
        hass.states.async_set(
            "binary_sensor.door",
            "on",
            {"device_class": "door", "friendly_name": "Door"},
        )

        client = await hass_ws_client(hass)
        await client.send_json({"id": 1, "type": "abode_security/entities/sensors"})
        response = await client.receive_json()

        assert response["success"]
        door_sensor = response["result"]["sensors"]["door"][0]
        assert door_sensor["state"] == "on"
        assert door_sensor["entity_id"] == "binary_sensor.door"
        assert door_sensor["name"] == "Door"

    async def test_ws_entities_sensors_no_device_class(
        self, hass, hass_ws_client
    ) -> None:
        """Test sensors without device_class go to 'other'."""
        hass.states.async_set(
            "binary_sensor.unknown",
            "off",
            {"friendly_name": "Unknown Sensor"},
        )

        client = await hass_ws_client(hass)
        await client.send_json({"id": 1, "type": "abode_security/entities/sensors"})
        response = await client.receive_json()

        assert response["success"]
        assert "other" in response["result"]["sensors"]
        assert len(response["result"]["sensors"]["other"]) == 1

    async def test_ws_entities_sensors_includes_area_from_entity(
        self, hass, hass_ws_client
    ) -> None:
        """Sensor payload exposes the entity's area name (#120).

        The user couldn't tell from "Intrusion" alone which room/device a
        sensor came from. Surfacing the HA area gives the panel UI a hint
        to render next to the sensor name.
        """
        from homeassistant.helpers import area_registry as ar
        from homeassistant.helpers import entity_registry as er

        area_reg = ar.async_get(hass)
        area = area_reg.async_create("Living Room")

        entity_reg = er.async_get(hass)
        entity_reg.async_get_or_create(
            "binary_sensor",
            "abode",
            "front_door_sensor_unique",
            suggested_object_id="front_door",
        )
        entity_reg.async_update_entity("binary_sensor.front_door", area_id=area.id)

        hass.states.async_set(
            "binary_sensor.front_door",
            "off",
            {"device_class": "door", "friendly_name": "Front Door"},
        )

        client = await hass_ws_client(hass)
        await client.send_json({"id": 1, "type": "abode_security/entities/sensors"})
        response = await client.receive_json()

        assert response["success"]
        door = response["result"]["sensors"]["door"][0]
        assert door["area"] == "Living Room"

    async def test_ws_entities_sensors_falls_back_to_device_area(
        self, hass, hass_ws_client
    ) -> None:
        """When the entity has no area, fall back to its device's area (#120)."""
        from homeassistant.helpers import area_registry as ar
        from homeassistant.helpers import device_registry as dr
        from homeassistant.helpers import entity_registry as er

        area_reg = ar.async_get(hass)
        area = area_reg.async_create("Garage")

        # Register a config entry so device_registry has something to attach
        # the device to (HA requires it for async_get_or_create).
        from pytest_homeassistant.common import MockConfigEntry

        mock_entry = MockConfigEntry(domain="abode_security", data={})
        mock_entry.add_to_hass(hass)

        device_reg = dr.async_get(hass)
        device = device_reg.async_get_or_create(
            config_entry_id=mock_entry.entry_id,
            identifiers={("abode_security", "garage-door-device")},
            name="Garage Door",
        )
        device_reg.async_update_device(device.id, area_id=area.id)

        entity_reg = er.async_get(hass)
        entity_reg.async_get_or_create(
            "binary_sensor",
            "abode",
            "garage_sensor_unique",
            suggested_object_id="garage",
            device_id=device.id,
        )

        hass.states.async_set(
            "binary_sensor.garage",
            "off",
            {"device_class": "door", "friendly_name": "Garage"},
        )

        client = await hass_ws_client(hass)
        await client.send_json({"id": 1, "type": "abode_security/entities/sensors"})
        response = await client.receive_json()

        assert response["success"]
        garage = response["result"]["sensors"]["door"][0]
        assert garage["area"] == "Garage"

    async def test_ws_entities_sensors_area_is_null_when_unassigned(
        self, hass, hass_ws_client
    ) -> None:
        """Sensors without entity- or device-level area report `area: None` (#120)."""
        hass.states.async_set(
            "binary_sensor.unregistered_door",
            "off",
            {"device_class": "door", "friendly_name": "Unregistered"},
        )

        client = await hass_ws_client(hass)
        await client.send_json({"id": 1, "type": "abode_security/entities/sensors"})
        response = await client.receive_json()

        assert response["success"]
        door = response["result"]["sensors"]["door"][0]
        assert door["area"] is None

    async def test_ws_entities_sensors_source(self, hass, hass_ws_client) -> None:
        """`source` is the entry title for our sensors, else the platform."""
        entry = MockConfigEntry(domain=DOMAIN, title="Garage", data={})
        entry.add_to_hass(hass)
        entity_reg = er.async_get(hass)
        entity_reg.async_get_or_create(
            "binary_sensor",
            DOMAIN,
            "ours",
            suggested_object_id="ours",
            config_entry=entry,
        )
        entity_reg.async_get_or_create(
            "binary_sensor", "zha", "theirs", suggested_object_id="theirs"
        )
        for entity_id in (
            "binary_sensor.ours",
            "binary_sensor.theirs",
            "binary_sensor.unregistered",
        ):
            hass.states.async_set(entity_id, "off", {"device_class": "door"})

        client = await hass_ws_client(hass)
        await client.send_json({"id": 1, "type": "abode_security/entities/sensors"})
        response = await client.receive_json()

        assert response["success"]
        sources = {
            s["entity_id"]: s["source"] for s in response["result"]["sensors"]["door"]
        }
        assert sources == {
            "binary_sensor.ours": "Garage",
            "binary_sensor.theirs": "zha",
            "binary_sensor.unregistered": "other",
        }

    @pytest.mark.parametrize(
        "hider",
        [
            er.RegistryEntryHider.USER,
            er.RegistryEntryHider.INTEGRATION,
        ],
    )
    async def test_ws_entities_sensors_omits_hidden_entities(
        self, hass, hass_ws_client, hider
    ) -> None:
        """Sensors hidden in the entity registry must not surface in the picker.

        The picker is the only place users discover sensors to wire
        into actions; surfacing a hidden one re-introduces the same
        trap as the original "Home Test" bug — a sensor that looks
        pickable but won't fire reliably (the user hid it for a
        reason). Disabled entities are already excluded since they
        don't get a state at all; this test covers the hidden case.

        Parametrized across `RegistryEntryHider` variants so a future
        refactor that narrows the predicate to e.g. `hidden_by ==
        USER` (instead of the documented `is not None`) breaks the
        INTEGRATION arm loudly.
        """
        entity_reg = er.async_get(hass)

        # Visible sensor — should appear in the response.
        entity_reg.async_get_or_create(
            "binary_sensor",
            "abode",
            "visible_unique",
            suggested_object_id="visible",
        )
        hass.states.async_set(
            "binary_sensor.visible",
            "off",
            {"device_class": "door", "friendly_name": "Visible"},
        )

        # Hidden sensor — should be filtered out regardless of which
        # actor hid it (user via entity-settings, or an integration
        # marking the entity diagnostic). Source code checks
        # `hidden_by is not None`, so every non-None hider hits the
        # same skip branch.
        entity_reg.async_get_or_create(
            "binary_sensor",
            "abode",
            "hidden_unique",
            suggested_object_id="hidden",
        )
        entity_reg.async_update_entity(
            "binary_sensor.hidden",
            hidden_by=hider,
        )
        hass.states.async_set(
            "binary_sensor.hidden",
            "off",
            {"device_class": "door", "friendly_name": "Hidden"},
        )

        client = await hass_ws_client(hass)
        await client.send_json({"id": 1, "type": "abode_security/entities/sensors"})
        response = await client.receive_json()

        assert response["success"]
        door_entity_ids = [
            s["entity_id"] for s in response["result"]["sensors"]["door"]
        ]
        assert "binary_sensor.visible" in door_entity_ids
        assert "binary_sensor.hidden" not in door_entity_ids

    async def test_ws_entities_sensors_sorts_by_friendly_name(
        self, hass, hass_ws_client
    ) -> None:
        """Sensors within a device_class are returned alphabetically by name.

        `hass.states.async_all()` returns entities in registration order,
        which shifts on restart and after new entities register. Sorting
        case-insensitively by friendly_name gives the picker a
        deterministic layout the frontend partition can rely on (live
        sensors before unavailable ones, stable order within each half).
        """
        # Register intentionally out-of-order so a no-op pass-through
        # would produce a non-alphabetical result.
        for object_id, friendly_name in (
            ("zulu_door", "Zulu Door"),
            ("alpha_door", "alpha door"),  # lowercase to exercise case-fold
            ("mike_door", "Mike Door"),
        ):
            hass.states.async_set(
                f"binary_sensor.{object_id}",
                "off",
                {"device_class": "door", "friendly_name": friendly_name},
            )

        client = await hass_ws_client(hass)
        await client.send_json({"id": 1, "type": "abode_security/entities/sensors"})
        response = await client.receive_json()

        assert response["success"]
        names = [s["name"] for s in response["result"]["sensors"]["door"]]
        assert names == ["alpha door", "Mike Door", "Zulu Door"]

    @pytest.mark.parametrize(
        ("translation_key", "expected_category"),
        [
            # UniFi Protect smart-detect translation_keys
            ("person_detected", "person"),
            ("vehicle_detected", "vehicle"),
            ("animal_detected", "animal"),
            ("object_detected", "object"),
            ("audio_object_detected", "object"),
            ("package_detected", "package"),
            ("smoke_alarm_detected", "smoke_alarm"),
            ("co_alarm_detected", "co_alarm"),
            ("speaking_detected", "speaking"),
            ("barking_detected", "barking"),
            ("baby_cry_detected", "baby_cry"),
            ("glass_break_detected", "glass_break"),
            ("siren_detected", "siren"),
            # Reolink-style short keys
            ("person", "person"),
            ("vehicle", "vehicle"),
            ("animal", "animal"),
            ("pet", "animal"),
            ("package", "package"),
            ("face", "face"),
            ("visitor", "visitor"),
            ("cry", "baby_cry"),
            # Reolink crossline/intrusion/linger variants
            ("crossline_person", "person"),
            ("intrusion_vehicle", "vehicle"),
            ("linger_person", "person"),
            ("non-motor_vehicle", "vehicle"),
        ],
    )
    async def test_ws_entities_sensors_classifies_by_translation_key(
        self,
        hass,
        hass_ws_client,
        translation_key,
        expected_category,
    ) -> None:
        """Camera detection entities (no device_class) map to semantic category.

        UniFi Protect / Reolink / similar camera integrations expose binary
        sensors like "person detected" or "smoke alarm detected" with a
        recognizable `translation_key` but no `device_class`. The picker
        previously dumped them all into "other"; now they get a category of
        their own so users can find them.

        Uses a neutral `suggested_object_id` (no substring that
        `_ENTITY_ID_KEYWORDS` would catch) so this test isolates the
        translation_key branch — the keyword fallback gets its own test.
        Without this isolation, the `translation_key="person"` case would
        also be satisfied by the keyword fallback hitting "camera_person",
        masking a regression in the translation_key path.
        """
        from homeassistant.helpers import entity_registry as er

        entity_reg = er.async_get(hass)
        # 7-digit hash → unique per case, and never contains a keyword.
        neutral_id = f"neutral_{abs(hash(translation_key)) % 10_000_000:07d}"
        entry = entity_reg.async_get_or_create(
            "binary_sensor",
            "unifiprotect",
            f"unique_{translation_key}",
            suggested_object_id=neutral_id,
            translation_key=translation_key,
        )
        hass.states.async_set(
            entry.entity_id,
            "off",
            {"friendly_name": translation_key.replace("_", " ").title()},
        )

        client = await hass_ws_client(hass)
        await client.send_json({"id": 1, "type": "abode_security/entities/sensors"})
        response = await client.receive_json()

        assert response["success"]
        sensors = response["result"]["sensors"]
        assert expected_category in sensors, (
            f"expected category {expected_category!r}, got: {list(sensors)}"
        )
        assert any(
            s["entity_id"] == entry.entity_id for s in sensors[expected_category]
        )
        assert "other" not in sensors

    async def test_ws_entities_sensors_device_class_wins_over_translation_key(
        self, hass, hass_ws_client
    ) -> None:
        """If both device_class and a recognizable translation_key are set,
        device_class still drives the grouping. This protects integrations
        that already get the device_class right (e.g. UniFi Protect's
        motion entities, which have device_class=motion AND a translation_key).
        """
        from homeassistant.helpers import entity_registry as er

        entity_reg = er.async_get(hass)
        entry = entity_reg.async_get_or_create(
            "binary_sensor",
            "unifiprotect",
            "motion_with_translation_key",
            suggested_object_id="camera_motion",
            translation_key="person_detected",
        )
        hass.states.async_set(
            entry.entity_id,
            "off",
            {"device_class": "motion", "friendly_name": "Camera Motion"},
        )

        client = await hass_ws_client(hass)
        await client.send_json({"id": 1, "type": "abode_security/entities/sensors"})
        response = await client.receive_json()

        assert response["success"]
        sensors = response["result"]["sensors"]
        assert "motion" in sensors
        assert any(s["entity_id"] == entry.entity_id for s in sensors["motion"])
        assert "person" not in sensors

    async def test_ws_entities_sensors_keyword_fallback_from_entity_id(
        self, hass, hass_ws_client
    ) -> None:
        """No translation_key → fall back to entity_id keyword match.

        Catches integrations (Frigate, some templates) that don't use
        translation_key but follow the same `<location>_<type>_detected`
        naming convention HA-wide.
        """
        hass.states.async_set(
            "binary_sensor.front_yard_person_detected",
            "off",
            {"friendly_name": "Front Yard Person"},
        )
        hass.states.async_set(
            "binary_sensor.driveway_vehicle",
            "off",
            {"friendly_name": "Driveway Vehicle"},
        )

        client = await hass_ws_client(hass)
        await client.send_json({"id": 1, "type": "abode_security/entities/sensors"})
        response = await client.receive_json()

        assert response["success"]
        sensors = response["result"]["sensors"]

        assert "person" in sensors
        assert (
            sensors["person"][0]["entity_id"]
            == "binary_sensor.front_yard_person_detected"
        )

        assert "vehicle" in sensors
        assert sensors["vehicle"][0]["entity_id"] == "binary_sensor.driveway_vehicle"

    @pytest.mark.parametrize(
        ("object_id", "expected_category"),
        [
            # Pet at start of object_id (PR #143 review feedback) — the
            # previous "_pet" anchor missed these.
            ("pet_detected", "animal"),
            ("pet", "animal"),
            ("living_room_pet", "animal"),
            # Object keyword (PR #143 review feedback) — was missing
            # entirely, so backyard_object_detected fell to "other".
            ("backyard_object_detected", "object"),
            ("object_detected", "object"),
            ("object", "object"),
            # Other tokens still work in all positions.
            ("front_yard_person", "person"),
            ("person_at_door", "person"),
            ("vehicle_in_driveway", "vehicle"),
        ],
    )
    async def test_ws_entities_sensors_keyword_fallback_token_positions(
        self,
        hass,
        hass_ws_client,
        object_id,
        expected_category,
    ) -> None:
        """Keyword fallback must work whether the token is at the start, middle,
        or end of the object_id, or is the entire object_id (PR #143 review).
        """
        hass.states.async_set(
            f"binary_sensor.{object_id}",
            "off",
            {"friendly_name": object_id.replace("_", " ").title()},
        )

        client = await hass_ws_client(hass)
        await client.send_json({"id": 1, "type": "abode_security/entities/sensors"})
        response = await client.receive_json()

        assert response["success"]
        sensors = response["result"]["sensors"]
        assert expected_category in sensors, (
            f"expected category {expected_category!r} for {object_id!r}, "
            f"got: {list(sensors)}"
        )
        assert (
            sensors[expected_category][0]["entity_id"] == f"binary_sensor.{object_id}"
        )

    @pytest.mark.parametrize(
        "object_id",
        [
            # The old "_pet" substring would NOT mismatch these (no leading
            # underscore), but a naive switch to bare "pet" would land them
            # all in "animal" incorrectly. Tracked here as regression guards.
            "carpet_cleaner_active",
            "front_room_carpet",
            "puppet_show_running",
            # Bare "person" must not match these (they're not person sensors).
            "personal_assistant_active",
            "personnel_present",
            # Bare "object" must not match these.
            "subject_open",
            "objective_complete",
        ],
    )
    async def test_ws_entities_sensors_keyword_fallback_no_false_positives(
        self, hass, hass_ws_client, object_id
    ) -> None:
        """Keyword fallback must use token boundaries (PR #143 review).

        Switching to boundary-aware matching to fix the start-of-string gap
        must not regress to substring matching, which would land "carpet" in
        "animal", "personal_*" in "person", or "subject" in "object".
        """
        hass.states.async_set(
            f"binary_sensor.{object_id}",
            "off",
            {"friendly_name": object_id.replace("_", " ").title()},
        )

        client = await hass_ws_client(hass)
        await client.send_json({"id": 1, "type": "abode_security/entities/sensors"})
        response = await client.receive_json()

        assert response["success"]
        sensors = response["result"]["sensors"]
        # The entity should fall through to "other" — no semantic category
        # should claim it.
        for cat in ("animal", "person", "vehicle", "object"):
            entity_ids = [s["entity_id"] for s in sensors.get(cat, [])]
            assert f"binary_sensor.{object_id}" not in entity_ids, (
                f"{object_id!r} unexpectedly landed in {cat!r}"
            )

    async def test_ws_entities_sensors_unrecognized_still_goes_to_other(
        self, hass, hass_ws_client
    ) -> None:
        """Entities with no device_class, no matching translation_key, and no
        recognizable entity_id keyword keep landing in 'other'.
        """
        hass.states.async_set(
            "binary_sensor.misc_thing",
            "off",
            {"friendly_name": "Misc Thing"},
        )

        client = await hass_ws_client(hass)
        await client.send_json({"id": 1, "type": "abode_security/entities/sensors"})
        response = await client.receive_json()

        assert response["success"]
        sensors = response["result"]["sensors"]
        assert "other" in sensors
        assert sensors["other"][0]["entity_id"] == "binary_sensor.misc_thing"


@pytest.mark.usefixtures("mock_abode", "setup_websocket_api")
class TestWebSocketAlarmsAPI:
    """Tests for WebSocket alarms API."""

    async def test_ws_entities_alarms_empty(self, hass, hass_ws_client) -> None:
        """Test listing alarms when none exist."""
        client = await hass_ws_client(hass)
        await client.send_json({"id": 1, "type": "abode_security/entities/alarms"})
        response = await client.receive_json()

        assert response["success"]
        assert response["result"]["alarms"] == []

    @staticmethod
    def _register_manual_alarm(hass, alarm_type: str, object_id: str, name: str) -> str:
        """Register a manual alarm switch the way switch.py does.

        The picker resolves alarms through the entity registry by unique_id
        (``{alarm_id}-manual-alarm-{type}``), not by entity_id pattern, so
        tests have to register rather than just set a state.
        """
        registry = er.async_get(hass)
        entry = registry.async_get_or_create(
            domain="switch",
            platform=DOMAIN,
            unique_id=f"1-manual-alarm-{alarm_type}",
            suggested_object_id=object_id,
            config_entry=_loaded_entry(hass),
        )
        hass.states.async_set(entry.entity_id, "off", {"friendly_name": name})
        return entry.entity_id

    async def test_ws_entities_alarms_name_their_account(
        self, hass, hass_ws_client
    ) -> None:
        """A target is (account, type), so the picker has to say which account."""
        self._register_manual_alarm(hass, "panic", "abode_panic_alarm", "Panic")
        account = _loaded_entry(hass)

        client = await hass_ws_client(hass)
        await client.send_json({"id": 1, "type": "abode_security/entities/alarms"})
        response = await client.receive_json()

        assert response["success"]
        (alarm,) = response["result"]["alarms"]
        assert alarm["config_entry_id"] == account.entry_id
        assert alarm["account_title"] == account.title
        assert alarm["type"] == "panic"

    async def test_ws_entities_alarms_skips_a_switch_with_no_account(
        self, hass, hass_ws_client
    ) -> None:
        er.async_get(hass).async_get_or_create(
            domain="switch",
            platform=DOMAIN,
            unique_id="1-manual-alarm-panic",
            suggested_object_id="orphan_panic_alarm",
        )

        client = await hass_ws_client(hass)
        await client.send_json({"id": 1, "type": "abode_security/entities/alarms"})
        response = await client.receive_json()

        assert response["result"]["alarms"] == []

    async def test_ws_entities_alarms_filters_abode_alarms(
        self, hass, hass_ws_client
    ) -> None:
        """Test only Abode manual alarm switches are returned."""
        panic = self._register_manual_alarm(
            hass, "panic", "abode_alarm_panic_alarm", "Abode Alarm Panic Alarm"
        )
        medical = self._register_manual_alarm(
            hass, "medical", "abode_alarm_medical_alarm", "Abode Alarm Medical Alarm"
        )

        # Another integration's switch, and one of ours that isn't a manual
        # alarm — both must be excluded.
        registry = er.async_get(hass)
        registry.async_get_or_create(
            domain="switch",
            platform="demo",
            unique_id="not-ours",
            suggested_object_id="living_room_light",
        )
        registry.async_get_or_create(
            domain="switch",
            platform=DOMAIN,
            unique_id="1-cms-dispatch_police",
            suggested_object_id="abode_alarm_dispatch_police",
        )

        client = await hass_ws_client(hass)
        await client.send_json({"id": 1, "type": "abode_security/entities/alarms"})
        response = await client.receive_json()

        assert response["success"]
        entity_ids = {a["entity_id"] for a in response["result"]["alarms"]}
        assert entity_ids == {panic, medical}

    async def test_ws_entities_alarms_excludes_untriggerable_types(
        self, hass, hass_ws_client
    ) -> None:
        """Alarm types Abode rejects on /panel/alarm must not be offered.

        Regression test for the incident where a "Call the police" action was
        wired to the BURGLAR switch and failed with 400 errorCode 16013 on
        every one of its ten triggers.
        """
        panic = self._register_manual_alarm(
            hass, "panic", "abode_alarm_panic_alarm", "Abode Alarm Panic Alarm"
        )
        for untriggerable in ("burglar", "co", "smoke", "smoke_co"):
            self._register_manual_alarm(
                hass,
                untriggerable,
                f"abode_alarm_{untriggerable}_alarm",
                f"Abode Alarm {untriggerable.title()} Alarm",
            )

        client = await hass_ws_client(hass)
        await client.send_json({"id": 1, "type": "abode_security/entities/alarms"})
        response = await client.receive_json()

        assert response["success"]
        entity_ids = {a["entity_id"] for a in response["result"]["alarms"]}
        assert entity_ids == {panic}

    async def test_ws_entities_alarms_excludes_disabled_but_keeps_hidden(
        self, hass, hass_ws_client
    ) -> None:
        """Disabled entities are unusable; hidden ones are perfectly fine.

        A disabled entity survives in the registry but is never added to hass
        ("Not adding entity ... because it's disabled"), so offering it yields
        an action that fails immediately as `entity_missing`.

        `hidden_by` is different: it only affects auto-dashboard visibility.
        The entity is set up and `switch.turn_on` works, so hiding the alarm
        switches to declutter must not silently remove the ability to build an
        alarm-raising action.
        """
        registry = er.async_get(hass)
        live = self._register_manual_alarm(
            hass, "panic", "abode_alarm_panic_alarm", "Abode Alarm Panic Alarm"
        )
        disabled = registry.async_get_or_create(
            domain="switch",
            platform=DOMAIN,
            unique_id="1-manual-alarm-medical",
            suggested_object_id="abode_alarm_medical_alarm",
            config_entry=_loaded_entry(hass),
        )
        registry.async_update_entity(
            disabled.entity_id, disabled_by=er.RegistryEntryDisabler.USER
        )

        hidden = registry.async_get_or_create(
            domain="switch",
            platform=DOMAIN,
            unique_id="1-manual-alarm-silent_panic",
            suggested_object_id="abode_alarm_silent_panic_alarm",
            config_entry=_loaded_entry(hass),
        )
        registry.async_update_entity(
            hidden.entity_id, hidden_by=er.RegistryEntryHider.USER
        )
        hass.states.async_set(hidden.entity_id, "off")

        client = await hass_ws_client(hass)
        await client.send_json({"id": 1, "type": "abode_security/entities/alarms"})
        response = await client.receive_json()

        assert response["success"]
        entity_ids = {a["entity_id"] for a in response["result"]["alarms"]}
        assert entity_ids == {live, hidden.entity_id}
        assert disabled.entity_id not in entity_ids

    async def test_ws_entities_alarms_includes_type(self, hass, hass_ws_client) -> None:
        """Test alarm info includes type, and survives a renamed entity_id."""
        panic = self._register_manual_alarm(
            hass, "panic", "abode_alarm_panic_alarm", "Abode Alarm Panic Alarm"
        )
        # Simulate a user renaming the panel device (and its entity_ids): the
        # old entity_id-prefix match would have dropped this from the picker.
        renamed = self._register_manual_alarm(
            hass, "silent_panic", "house_quiet_alert", "House Quiet Alert"
        )

        client = await hass_ws_client(hass)
        await client.send_json({"id": 1, "type": "abode_security/entities/alarms"})
        response = await client.receive_json()

        assert response["success"]
        alarms = {a["entity_id"]: a for a in response["result"]["alarms"]}

        assert alarms[panic]["type"] == "panic"
        assert alarms[panic]["name"] == "Abode Alarm Panic Alarm"
        assert alarms[renamed]["type"] == "silent_panic"


# --- Sub-Phase C: Config Endpoints ---


@pytest.mark.usefixtures("mock_abode", "setup_websocket_api")
class TestWebSocketConfigAPI:
    """Tests for WebSocket config API."""

    async def test_ws_config_get(self, hass, hass_ws_client) -> None:
        """Test getting config returns default values."""
        client = await hass_ws_client(hass)
        await client.send_json({"id": 1, "type": "abode_security/config/get"})
        response = await client.receive_json()

        assert response["success"]
        assert "debounce_seconds" in response["result"]
        assert response["result"]["debounce_seconds"] == 1.0  # default

    async def test_ws_config_get_debug_logging_false_by_default(
        self, hass, hass_ws_client
    ) -> None:
        """debug_logging is False when no config entry has the option enabled."""
        client = await hass_ws_client(hass)
        await client.send_json({"id": 1, "type": "abode_security/config/get"})
        response = await client.receive_json()

        assert response["success"]
        assert response["result"]["debug_logging"] is False

    async def test_ws_config_get_debug_logging_true_when_option_enabled(
        self, hass, hass_ws_client
    ) -> None:
        """debug_logging mirrors the config entry option, regardless of source key location."""
        from pytest_homeassistant.common import MockConfigEntry

        mock_entry = MockConfigEntry(
            domain="abode_security",
            data={},
            options={"debug_logging": True},
        )
        mock_entry.add_to_hass(hass)

        client = await hass_ws_client(hass)
        await client.send_json({"id": 1, "type": "abode_security/config/get"})
        response = await client.receive_json()

        assert response["success"]
        assert response["result"]["debug_logging"] is True
        # The merge must not displace the existing config_store keys.
        assert "debounce_seconds" in response["result"]
        assert response["result"]["snapshot_retention_days"] == 30

    async def test_ws_config_set(self, hass, hass_ws_client) -> None:
        """Test setting config value."""
        client = await hass_ws_client(hass)
        await client.send_json(
            {
                "id": 1,
                "type": "abode_security/config/set",
                "debounce_seconds": 2.5,
            }
        )
        response = await client.receive_json()

        assert response["success"]
        assert response["result"]["debounce_seconds"] == 2.5

        # The coordinator reads the store, so the store must hold the new value
        assert _get_config_store(hass).get_config()["debounce_seconds"] == 2.5

    async def test_ws_config_set_min_value(self, hass, hass_ws_client) -> None:
        """Test setting config to minimum value."""
        client = await hass_ws_client(hass)
        await client.send_json(
            {
                "id": 1,
                "type": "abode_security/config/set",
                "debounce_seconds": 0.1,
            }
        )
        response = await client.receive_json()

        assert response["success"]
        assert response["result"]["debounce_seconds"] == 0.1

    async def test_ws_config_set_max_value(self, hass, hass_ws_client) -> None:
        """Test setting config to maximum value."""
        client = await hass_ws_client(hass)
        await client.send_json(
            {
                "id": 1,
                "type": "abode_security/config/set",
                "debounce_seconds": 10.0,
            }
        )
        response = await client.receive_json()

        assert response["success"]
        assert response["result"]["debounce_seconds"] == 10.0

    async def test_ws_config_set_below_min(self, hass, hass_ws_client) -> None:
        """Test setting config below minimum is rejected."""
        client = await hass_ws_client(hass)
        await client.send_json(
            {
                "id": 1,
                "type": "abode_security/config/set",
                "debounce_seconds": 0.05,  # Below 0.1 minimum
            }
        )
        response = await client.receive_json()

        assert not response["success"]

    async def test_ws_config_set_above_max(self, hass, hass_ws_client) -> None:
        """Test setting config above maximum is rejected."""
        client = await hass_ws_client(hass)
        await client.send_json(
            {
                "id": 1,
                "type": "abode_security/config/set",
                "debounce_seconds": 15.0,  # Above 10.0 maximum
            }
        )
        response = await client.receive_json()

        assert not response["success"]

    async def test_ws_config_set_no_fields(self, hass, hass_ws_client) -> None:
        """Test calling set with no fields returns current config."""
        client = await hass_ws_client(hass)
        await client.send_json(
            {
                "id": 1,
                "type": "abode_security/config/set",
            }
        )
        response = await client.receive_json()

        assert response["success"]
        assert "debounce_seconds" in response["result"]

    async def test_ws_config_persistence(self, hass, hass_ws_client) -> None:
        """Test config is persisted to store."""
        config_store = _get_config_store(hass)

        client = await hass_ws_client(hass)
        await client.send_json(
            {
                "id": 1,
                "type": "abode_security/config/set",
                "debounce_seconds": 3.0,
            }
        )
        await client.receive_json()

        # Verify config store has the value
        stored_config = config_store.get_config()
        assert stored_config["debounce_seconds"] == 3.0


@pytest.mark.usefixtures("mock_abode")
class TestWebSocketConfigNotReady:
    """Tests for WebSocket config API when store is not initialized."""

    async def test_ws_config_get_not_ready(self, hass, hass_ws_client) -> None:
        """Test getting config when store not initialized."""
        # Register commands but don't set up config_store
        async_register_websocket_commands(hass)

        client = await hass_ws_client(hass)
        await client.send_json({"id": 1, "type": "abode_security/config/get"})
        response = await client.receive_json()

        assert not response["success"]
        assert response["error"]["code"] == "not_ready"

    async def test_ws_config_set_not_ready(self, hass, hass_ws_client) -> None:
        """Test setting config when store not initialized."""
        async_register_websocket_commands(hass)

        client = await hass_ws_client(hass)
        await client.send_json(
            {
                "id": 1,
                "type": "abode_security/config/set",
                "debounce_seconds": 2.0,
            }
        )
        response = await client.receive_json()

        assert not response["success"]
        assert response["error"]["code"] == "not_ready"


# --- Phase 4: Cameras Endpoint ---


@pytest.mark.usefixtures("mock_abode", "setup_websocket_api")
class TestWebSocketCamerasAPI:
    """Tests for the abode_security/entities/cameras WebSocket endpoint."""

    def _make_abode_entry(self, hass):
        """Create and register a MockConfigEntry for abode_security."""
        from pytest_homeassistant.common import MockConfigEntry

        entry = MockConfigEntry(domain="abode_security", data={})
        entry.add_to_hass(hass)
        return entry

    def _make_device(self, hass, entry, identifier: str, name: str = "Test Device"):
        """Register a device under the given config entry."""
        from homeassistant.helpers import device_registry as dr

        device_reg = dr.async_get(hass)
        return device_reg.async_get_or_create(
            config_entry_id=entry.entry_id,
            identifiers={("abode_security", identifier)},
            name=name,
        )

    def _make_entity(
        self,
        hass,
        domain: str,
        platform: str,
        unique_id: str,
        entry=None,
        device_id=None,
        suggested_object_id=None,
        hidden_by=None,
        disabled_by=None,
    ):
        """Register an entity in the entity registry."""
        entity_reg = er.async_get(hass)
        kwargs: dict = {}
        if entry is not None:
            kwargs["config_entry"] = entry
        if device_id is not None:
            kwargs["device_id"] = device_id
        if suggested_object_id is not None:
            kwargs["suggested_object_id"] = suggested_object_id
        if hidden_by is not None:
            kwargs["hidden_by"] = hidden_by
        if disabled_by is not None:
            kwargs["disabled_by"] = disabled_by
        return entity_reg.async_get_or_create(domain, platform, unique_id, **kwargs)

    async def test_ws_entities_cameras_empty(self, hass, hass_ws_client) -> None:
        """No camera entities registered → empty list."""
        client = await hass_ws_client(hass)
        await client.send_json({"id": 1, "type": "abode_security/entities/cameras"})
        response = await client.receive_json()

        assert response["success"]
        assert response["result"]["cameras"] == []

    async def test_ws_entities_cameras_lists_abode_motion_cameras(
        self, hass, hass_ws_client
    ) -> None:
        """Camera registered under abode_security is returned with friendly name."""
        abode_entry = self._make_abode_entry(hass)
        device = self._make_device(hass, abode_entry, "motion-cam-device")

        self._make_entity(
            hass,
            "camera",
            "abode_security",
            "front_cam_unique",
            entry=abode_entry,
            device_id=device.id,
            suggested_object_id="front_cam",
        )
        hass.states.async_set(
            "camera.front_cam", "idle", {"friendly_name": "Front Camera"}
        )

        client = await hass_ws_client(hass)
        await client.send_json({"id": 1, "type": "abode_security/entities/cameras"})
        response = await client.receive_json()

        assert response["success"]
        cameras = response["result"]["cameras"]
        assert len(cameras) == 1
        cam = cameras[0]
        assert cam["entity_id"] == "camera.front_cam"
        assert cam["name"] == "Front Camera"

    async def test_ws_entities_cameras_lists_unrelated_cameras(
        self, hass, hass_ws_client
    ) -> None:
        """Camera on a device with no Abode entities is still returned (source-agnostic)."""
        from homeassistant.helpers import device_registry as dr
        from pytest_homeassistant.common import MockConfigEntry

        other_entry = MockConfigEntry(domain="generic", data={})
        other_entry.add_to_hass(hass)
        device_reg = dr.async_get(hass)
        other_device = device_reg.async_get_or_create(
            config_entry_id=other_entry.entry_id,
            identifiers={("generic", "unrelated-cam-device")},
        )
        self._make_entity(
            hass,
            "camera",
            "generic",
            "unrelated_cam_unique",
            entry=other_entry,
            device_id=other_device.id,
            suggested_object_id="unrelated_cam",
        )
        hass.states.async_set(
            "camera.unrelated_cam", "idle", {"friendly_name": "Unrelated Cam"}
        )

        client = await hass_ws_client(hass)
        await client.send_json({"id": 1, "type": "abode_security/entities/cameras"})
        response = await client.receive_json()

        assert response["success"]
        cameras = response["result"]["cameras"]
        assert len(cameras) == 1
        assert cameras[0]["entity_id"] == "camera.unrelated_cam"

    async def test_ws_entities_cameras_lists_camera_with_no_device(
        self, hass, hass_ws_client
    ) -> None:
        """Camera without a device_id is returned."""
        self._make_entity(
            hass,
            "camera",
            "generic",
            "no_device_cam_unique",
            suggested_object_id="no_device_cam",
        )
        hass.states.async_set(
            "camera.no_device_cam", "idle", {"friendly_name": "No Device Cam"}
        )

        client = await hass_ws_client(hass)
        await client.send_json({"id": 1, "type": "abode_security/entities/cameras"})
        response = await client.receive_json()

        assert response["success"]
        cameras = response["result"]["cameras"]
        assert len(cameras) == 1
        assert cameras[0]["entity_id"] == "camera.no_device_cam"

    async def test_ws_entities_cameras_includes_third_party_camera_co_located_with_abode_sensor(
        self, hass, hass_ws_client
    ) -> None:
        """Third-party camera on a device with an Abode sensor is returned."""
        from pytest_homeassistant.common import MockConfigEntry

        abode_entry = self._make_abode_entry(hass)
        device = self._make_device(hass, abode_entry, "mixed-device")

        self._make_entity(
            hass,
            "binary_sensor",
            "abode_security",
            "mixed_sensor_unique",
            entry=abode_entry,
            device_id=device.id,
            suggested_object_id="mixed_sensor",
        )
        other_entry = MockConfigEntry(domain="reolink", data={})
        other_entry.add_to_hass(hass)
        self._make_entity(
            hass,
            "camera",
            "reolink",
            "third_party_cam_unique",
            entry=other_entry,
            device_id=device.id,
            suggested_object_id="third_party_cam",
        )
        hass.states.async_set(
            "camera.third_party_cam", "idle", {"friendly_name": "Third Party Camera"}
        )

        client = await hass_ws_client(hass)
        await client.send_json({"id": 1, "type": "abode_security/entities/cameras"})
        response = await client.receive_json()

        assert response["success"]
        cameras = response["result"]["cameras"]
        assert len(cameras) == 1
        assert cameras[0]["entity_id"] == "camera.third_party_cam"

    async def test_ws_entities_cameras_excludes_hidden_and_disabled(
        self, hass, hass_ws_client
    ) -> None:
        """Hidden and disabled cameras are excluded from the response."""
        from homeassistant.helpers.entity_registry import (
            RegistryEntryDisabler,
            RegistryEntryHider,
        )

        abode_entry = self._make_abode_entry(hass)
        device = self._make_device(hass, abode_entry, "hide-disable-device")

        self._make_entity(
            hass,
            "binary_sensor",
            "abode_security",
            "hd_sensor_unique",
            entry=abode_entry,
            device_id=device.id,
            suggested_object_id="hd_sensor",
        )
        self._make_entity(
            hass,
            "camera",
            "abode_security",
            "hidden_cam_unique",
            entry=abode_entry,
            device_id=device.id,
            suggested_object_id="hidden_cam",
            hidden_by=RegistryEntryHider.USER,
        )
        self._make_entity(
            hass,
            "camera",
            "abode_security",
            "disabled_cam_unique",
            entry=abode_entry,
            device_id=device.id,
            suggested_object_id="disabled_cam",
            disabled_by=RegistryEntryDisabler.USER,
        )

        client = await hass_ws_client(hass)
        await client.send_json({"id": 1, "type": "abode_security/entities/cameras"})
        response = await client.receive_json()

        assert response["success"]
        # Both cameras are excluded, leaving an empty list.
        assert response["result"]["cameras"] == []

    async def test_ws_entities_cameras_sorted_by_name(
        self, hass, hass_ws_client
    ) -> None:
        """Cameras are returned in case-insensitive alphabetical order by name."""
        abode_entry = self._make_abode_entry(hass)
        device = self._make_device(hass, abode_entry, "sort-device")

        self._make_entity(
            hass,
            "binary_sensor",
            "abode_security",
            "sort_sensor_unique",
            entry=abode_entry,
            device_id=device.id,
            suggested_object_id="sort_sensor",
        )
        for uid, obj_id, friendly in (
            ("zeta_cam_unique", "zeta_cam", "Zeta Camera"),
            ("alpha_cam_unique", "alpha_cam", "alpha camera"),
            ("mu_cam_unique", "mu_cam", "Mu Camera"),
        ):
            self._make_entity(
                hass,
                "camera",
                "abode_security",
                uid,
                entry=abode_entry,
                device_id=device.id,
                suggested_object_id=obj_id,
            )
            hass.states.async_set(
                f"camera.{obj_id}", "idle", {"friendly_name": friendly}
            )

        client = await hass_ws_client(hass)
        await client.send_json({"id": 1, "type": "abode_security/entities/cameras"})
        response = await client.receive_json()

        assert response["success"]
        names = [c["name"] for c in response["result"]["cameras"]]
        assert names == ["alpha camera", "Mu Camera", "Zeta Camera"]

    async def test_ws_entities_cameras_requires_admin(
        self, hass, hass_ws_client, hass_read_only_access_token
    ) -> None:
        """Non-admin users are rejected with unauthorized."""
        client = await hass_ws_client(hass, hass_read_only_access_token)
        await client.send_json({"id": 1, "type": "abode_security/entities/cameras"})
        response = await client.receive_json()

        assert not response["success"]
        assert response["error"]["code"] == "unauthorized"


# --- Multi-account scoping ---

# Every command that takes `entry_id`, with the smallest valid payload.
_SCOPED_COMMANDS = [
    ("abode_security/modes/list", {}),
    ("abode_security/modes/set", {"mode_id": "home"}),
    ("abode_security/schedules/list", {}),
    ("abode_security/schedules/get", {"schedule_id": "x"}),
    (
        "abode_security/schedules/create",
        {"weekdays": ["mon"], "arm_time": "22:00", "disarm_time": "06:00"},
    ),
    ("abode_security/schedules/update", {"schedule_id": "x", "enabled": False}),
    ("abode_security/schedules/delete", {"schedule_id": "x"}),
]


def _account(
    hass,
    title: str,
    username: str,
    state: ConfigEntryState = ConfigEntryState.LOADED,
) -> MockConfigEntry:
    return install_loaded_entry(
        hass,
        state=state,
        title=title,
        data={CONF_USERNAME: username, CONF_PASSWORD: "secret"},
    )


async def _send(hass_ws_client, hass, msg_type: str, payload: dict) -> dict:
    client = await hass_ws_client(hass)
    await client.send_json({"id": 1, "type": msg_type, **payload})
    return await client.receive_json()


@pytest.mark.usefixtures("mock_abode")
class TestAccountsList:
    @pytest.fixture(autouse=True)
    def _register(self, hass) -> None:
        async_register_websocket_commands(hass)

    async def test_lists_every_account_sorted_by_title(
        self, hass, hass_ws_client
    ) -> None:
        """Sorted ignoring case: "alpha cabin" comes before "Zeta house"."""
        loaded = _account(hass, "Zeta house", "zeta@example.com")
        retrying = _account(
            hass, "alpha cabin", "alpha@example.com", ConfigEntryState.SETUP_RETRY
        )
        register_abode_panel(hass, loaded)
        hass.states.async_set("alarm_control_panel.abode_alarm", "disarmed")

        response = await _send(hass_ws_client, hass, "abode_security/accounts/list", {})

        assert response["success"]
        assert response["result"]["accounts"] == [
            {
                "config_entry_id": retrying.entry_id,
                "title": "alpha cabin",
                "username": "alpha@example.com",
                "panel_entity_id": None,
                "loaded": False,
            },
            {
                "config_entry_id": loaded.entry_id,
                "title": "Zeta house",
                "username": "zeta@example.com",
                "panel_entity_id": "alarm_control_panel.abode_alarm",
                "loaded": True,
            },
        ]

    async def test_non_admin_gets_no_usernames(
        self, hass, hass_ws_client, hass_read_only_access_token
    ) -> None:
        _account(hass, "A", "a@example.com")
        _account(hass, "B", "b@example.com", ConfigEntryState.NOT_LOADED)

        client = await hass_ws_client(hass, hass_read_only_access_token)
        await client.send_json({"id": 1, "type": "abode_security/accounts/list"})
        response = await client.receive_json()

        assert response["success"]
        accounts = response["result"]["accounts"]
        assert [a["title"] for a in accounts] == ["A", "B"]
        assert all(a["username"] is None for a in accounts)


@pytest.mark.usefixtures("mock_abode")
class TestEntryScopedCommands:
    @pytest.fixture(autouse=True)
    def _register(self, hass) -> None:
        async_register_websocket_commands(hass)

    @pytest.mark.parametrize(("msg_type", "payload"), _SCOPED_COMMANDS)
    async def test_omitted_entry_id_with_two_loaded_entries_is_entry_required(
        self, hass, hass_ws_client, msg_type, payload
    ) -> None:
        _account(hass, "A", "a@example.com")
        _account(hass, "B", "b@example.com")

        response = await _send(hass_ws_client, hass, msg_type, payload)

        assert not response["success"]
        assert response["error"]["code"] == "entry_required"

    @pytest.mark.parametrize(("msg_type", "payload"), _SCOPED_COMMANDS)
    async def test_entry_id_of_another_integration_is_not_found(
        self, hass, hass_ws_client, msg_type, payload
    ) -> None:
        _account(hass, "A", "a@example.com")
        other = MockConfigEntry(domain="other_domain", state=ConfigEntryState.LOADED)
        other.add_to_hass(hass)

        response = await _send(
            hass_ws_client, hass, msg_type, {**payload, "entry_id": other.entry_id}
        )

        assert not response["success"]
        assert response["error"]["code"] == "not_found"

    @pytest.mark.parametrize(("msg_type", "payload"), _SCOPED_COMMANDS)
    async def test_entry_id_of_unloaded_account_is_not_found(
        self, hass, hass_ws_client, msg_type, payload
    ) -> None:
        _account(hass, "A", "a@example.com")
        retrying = _account(hass, "B", "b@example.com", ConfigEntryState.SETUP_RETRY)

        response = await _send(
            hass_ws_client, hass, msg_type, {**payload, "entry_id": retrying.entry_id}
        )

        assert not response["success"]
        assert response["error"]["code"] == "not_found"

    @pytest.mark.parametrize(("msg_type", "payload"), _SCOPED_COMMANDS)
    async def test_omitted_entry_id_with_no_loaded_entry(
        self, hass, hass_ws_client, msg_type, payload
    ) -> None:
        """not_ready, except modes/list, which answers with no panel."""
        _account(hass, "A", "a@example.com", ConfigEntryState.SETUP_RETRY)

        response = await _send(hass_ws_client, hass, msg_type, payload)

        if msg_type == "abode_security/modes/list":
            assert response["success"]
            assert response["result"]["panel_entity_id"] is None
        else:
            assert not response["success"]
            assert response["error"]["code"] == "not_ready"

    async def test_modes_list_reads_the_addressed_accounts_panel(
        self, hass, hass_ws_client
    ) -> None:
        a = _account(hass, "A", "a@example.com")
        b = _account(hass, "B", "b@example.com")
        register_abode_panel(hass, a, "alarm_control_panel.abode_alarm")
        register_abode_panel(hass, b, "alarm_control_panel.abode_alarm_b")
        hass.states.async_set("alarm_control_panel.abode_alarm", "disarmed")
        hass.states.async_set("alarm_control_panel.abode_alarm_b", "armed_away")

        response = await _send(
            hass_ws_client,
            hass,
            "abode_security/modes/list",
            {"entry_id": b.entry_id},
        )

        assert response["success"]
        result = response["result"]
        assert result["panel_entity_id"] == "alarm_control_panel.abode_alarm_b"
        assert [m["id"] for m in result["modes"] if m["active"]] == ["away"]

    async def test_modes_set_uses_the_addressed_accounts_mode_changer(
        self, hass, hass_ws_client
    ) -> None:
        a = _account(hass, "A", "a@example.com")
        b = _account(hass, "B", "b@example.com")
        for entry, object_id in ((a, "abode_alarm"), (b, "abode_alarm_b")):
            register_abode_panel(hass, entry, f"alarm_control_panel.{object_id}")
            hass.states.async_set(f"alarm_control_panel.{object_id}", "disarmed")
            entry.runtime_data.mode_changer = HAModeChanger(hass, entry.entry_id)
        calls = []

        async def mock_service(call):
            calls.append(call)

        hass.services.async_register(
            "alarm_control_panel", "alarm_arm_home", mock_service
        )

        response = await _send(
            hass_ws_client,
            hass,
            "abode_security/modes/set",
            {"mode_id": "home", "entry_id": b.entry_id},
        )

        assert response["success"]
        assert [c.data["entity_id"] for c in calls] == [
            "alarm_control_panel.abode_alarm_b"
        ]
