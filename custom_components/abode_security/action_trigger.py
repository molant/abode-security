"""Action Trigger Coordinator for Abode Security.

Listens to Home Assistant state changes and triggers matching actions
when binary sensors activate.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any

from homeassistant.const import EVENT_STATE_CHANGED, STATE_UNAVAILABLE
from homeassistant.core import (
    CALLBACK_TYPE,
    Event,
    EventStateChangedData,
    HomeAssistant,
    callback,
)
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.event import async_call_later

from . import action_repair, snapshot
from .const import ALARM_SWITCH_DOMAIN
from .helpers import alarm_switch_entity_id, find_abode_alarm_panel

if TYPE_CHECKING:
    from .action_manager import AbodeAction, ActionManager, ActionTarget
    from .config_store import ConfigStore


@dataclass(frozen=True)
class _SensorTriggerContext:
    """Immutable snapshot of sensor state captured at the moment of trigger."""

    entity_id: str
    friendly_name: str | None
    device_class: str | None
    previous_state: str | None
    new_state: str | None
    area_id: str | None
    area_name: str | None


_LOGGER = logging.getLogger(__name__)

# Mapping from alarm_control_panel states to mode IDs
STATE_TO_MODE = {
    "disarmed": "standby",
    "armed_home": "home",
    "armed_away": "away",
}


@dataclass
class TargetResult:
    """What one target did when its action ran."""

    target: ActionTarget
    panel_entity_id: str | None
    # The panel's mode at evaluation time, None if there is no panel.
    mode: str | None
    outcome: str  # "armed" | "failed" | "event_only" | "skipped"

    def as_event(self) -> dict[str, Any]:
        """Return this result as an item of the event's ``targets``."""
        return {
            "config_entry_id": self.target.config_entry_id,
            "panel_entity_id": self.panel_entity_id,
            "mode": self.mode,
            "alarm_type": self.target.alarm_type,
            "outcome": self.outcome,
        }


def _panel(hass: HomeAssistant, entry_id: str) -> tuple[str | None, str | None]:
    """Return one account's panel entity_id and mode, each None if unknown."""
    state = find_abode_alarm_panel(hass, entry_id)
    if state is None:
        return None, None
    return state.entity_id, STATE_TO_MODE.get(state.state)


def _pair(target: ActionTarget) -> tuple[str, str | None]:
    return target.config_entry_id, target.alarm_type


def matching_targets(
    hass: HomeAssistant, action: AbodeAction
) -> list[tuple[ActionTarget, str]]:
    """Targets whose panel is currently in one of their modes, paired with that mode, in stored order."""
    matched = []
    for target in action.targets:
        _, mode = _panel(hass, target.config_entry_id)
        if mode is not None and mode in target.modes:
            matched.append((target, mode))
    return matched


def _alarm_outcome(triggered: list[str], failed: list[str]) -> str:
    """Summarise what actually happened to the action's alarms.

    Exists because `alarms_triggered` / `alarms_failed` were on the event from
    the start and nothing ever read them, so a notification for an action whose
    alarm failed outright was indistinguishable from a successful one.
    """
    if failed and triggered:
        return "partial"
    if failed:
        return "failed"
    if triggered:
        return "armed"
    return "none"


def _severity(triggered: list[str], failed: list[str], mode: str) -> str:
    """Decide how loudly this event deserves to be announced.

    Computed here rather than in the notification blueprint so custom
    automations get the same escalation. A promised alarm that did *not* fire
    is treated as critical, not as a lesser event — the user believes their
    monitoring service was contacted when it was not.
    """
    if triggered or failed:
        return "critical"
    if mode == "away":
        return "high"
    return "normal"


class ActionTriggerCoordinator:
    """Coordinates action triggers based on sensor state changes."""

    def __init__(
        self,
        hass: HomeAssistant,
        action_manager: ActionManager,
        config_store: ConfigStore,
    ) -> None:
        """Initialize the coordinator.

        Args:
            hass: Home Assistant instance
            action_manager: ActionManager for querying actions
            config_store: ConfigStore read for debounce_seconds at each trigger
        """
        self._hass = hass
        self._action_manager = action_manager
        self._config_store = config_store
        self._unsub_state_change: Any = None
        self._pending_delays: dict[str, CALLBACK_TYPE] = {}
        self._last_trigger_times: dict[str, float] = {}

    async def async_start(self) -> None:
        """Start listening for state changes."""
        self._unsub_state_change = self._hass.bus.async_listen(
            EVENT_STATE_CHANGED, self._handle_state_change
        )
        _LOGGER.info("ActionTriggerCoordinator started")

    async def async_stop(self) -> None:
        """Stop listening and cancel pending delays."""
        if self._unsub_state_change:
            self._unsub_state_change()
            self._unsub_state_change = None

        # Cancel all pending delayed triggers
        for unsub in self._pending_delays.values():
            unsub()
        self._pending_delays.clear()
        self._last_trigger_times.clear()

        _LOGGER.info("ActionTriggerCoordinator stopped")

    @callback
    def _handle_state_change(self, event: Event[EventStateChangedData]) -> None:
        """Handle state change events.

        Filters for binary_sensor entities transitioning to 'on' state.
        """
        entity_id = event.data.get("entity_id", "")

        # Only process binary_sensor entities
        if not entity_id.startswith("binary_sensor."):
            return

        new_state = event.data.get("new_state")
        old_state = event.data.get("old_state")

        # Only process genuine "off" -> "on" transitions.
        # Rejecting any other old_state (None, "unavailable", "unknown", "on") avoids
        # spurious triggers on HA restart, where a currently-open sensor transitions
        # "unavailable" -> "on" and would otherwise fire the alarm.
        if new_state is None or new_state.state != "on":
            return
        if old_state is None or old_state.state != "off":
            return

        # Capture sensor context at trigger time. Area resolution uses the
        # entity → device fallback chain so a sensor without a direct area
        # still gets area context from its device.
        area_id: str | None = None
        entity_entry = er.async_get(self._hass).async_get(entity_id)
        if entity_entry is not None:
            area_id = entity_entry.area_id
            if area_id is None and entity_entry.device_id is not None:
                device_entry = dr.async_get(self._hass).async_get(
                    entity_entry.device_id
                )
                if device_entry is not None:
                    area_id = device_entry.area_id

        area_name: str | None = None
        if area_id is not None:
            area_entry = ar.async_get(self._hass).async_get_area(area_id)
            if area_entry is not None:
                area_name = area_entry.name

        context = _SensorTriggerContext(
            entity_id=entity_id,
            friendly_name=new_state.attributes.get("friendly_name"),
            device_class=new_state.attributes.get("device_class"),
            previous_state=old_state.state,
            new_state=new_state.state,
            area_id=area_id,
            area_name=area_name,
        )

        # Schedule processing (don't block event loop)
        self._hass.async_create_task(
            self._process_sensor_activation(context),
            f"action_trigger_{entity_id}",
        )

    async def _process_sensor_activation(self, context: _SensorTriggerContext) -> None:
        """Process a sensor activation and trigger matching actions.

        Args:
            context: Snapshot of sensor state captured at the moment of trigger
        """
        actions = await self._action_manager.async_get_for_sensor(context.entity_id)

        for action in actions:
            matched = matching_targets(self._hass, action)
            if not matched:
                _LOGGER.debug(
                    "No target of action '%s' is in its panel's mode; skipping for %s",
                    action.name,
                    context.entity_id,
                )
                continue

            # Check debounce
            if not self._should_trigger(action.id, context.entity_id):
                _LOGGER.debug(
                    "Debouncing action %s for sensor %s", action.name, context.entity_id
                )
                continue

            await self._trigger_action(action, context, matched)

    def _should_trigger(self, action_id: str, sensor_id: str) -> bool:
        """Check if an action should trigger based on debounce settings.

        Args:
            action_id: The action ID
            sensor_id: The sensor entity ID

        Returns:
            True if the action should trigger, False if debounced
        """
        key = f"{action_id}:{sensor_id}"
        now = datetime.now(UTC).timestamp()

        debounce_seconds = self._config_store.get_config()["debounce_seconds"]

        last_trigger = self._last_trigger_times.get(key, 0)
        if now - last_trigger < debounce_seconds:
            return False

        self._last_trigger_times[key] = now
        return True

    async def _trigger_action(
        self,
        action: AbodeAction,
        context: _SensorTriggerContext,
        matched: list[tuple[ActionTarget, str]],
    ) -> None:
        """Trigger an action, potentially with delay.

        Args:
            action: The action to trigger
            context: Snapshot of sensor state captured at the moment of trigger;
                     carried into the closure so delayed callbacks use trigger-time data
            matched: The targets whose panel is in one of their modes
        """
        _LOGGER.info(
            "Action '%s' triggered by %s for %s",
            action.name,
            context.entity_id,
            ", ".join(f"{target.label} in {mode}" for target, mode in matched),
        )

        if action.delay_seconds > 0:
            # Schedule delayed execution using HA's async_call_later
            task_key = f"{action.id}:{context.entity_id}"
            _LOGGER.debug(
                "Delaying action '%s' for %d seconds", action.name, action.delay_seconds
            )

            @callback
            def delayed_callback(_now: datetime) -> None:
                """Execute the delayed action."""
                self._pending_delays.pop(task_key, None)
                self._hass.async_create_task(
                    self._delayed_execute(action, context),
                    f"action_delay_exec_{task_key}",
                )

            # If a delay is already pending for this (action, sensor) pair, cancel
            # it before scheduling a new one. Otherwise the prior unsub is lost and
            # the action double-fires.
            if existing := self._pending_delays.pop(task_key, None):
                existing()
            unsub = async_call_later(self._hass, action.delay_seconds, delayed_callback)
            self._pending_delays[task_key] = unsub
        else:
            await self._execute_action(action, context, matched)

    async def _delayed_execute(
        self, action: AbodeAction, context: _SensorTriggerContext
    ) -> None:
        """Execute an action after delay timer fires.

        Args:
            action: The action to execute
            context: Snapshot of sensor state captured at the moment of trigger
        """
        # Re-check if action is still enabled
        current_action = await self._action_manager.async_get(action.id)
        if current_action is None:
            _LOGGER.debug("Action '%s' was deleted during delay", action.name)
            return
        if not current_action.enabled:
            _LOGGER.debug("Action '%s' was disabled during delay", action.name)
            return

        # A panel may have been disarmed (or otherwise changed mode) during the
        # delay window; firing a target that no longer applies would surprise
        # the user. The re-read action also carries any edit made meanwhile.
        matched = matching_targets(self._hass, current_action)
        if not matched:
            _LOGGER.info(
                "No target of action '%s' is in its panel's mode after the delay; "
                "skipping",
                action.name,
            )
            return

        await self._execute_action(current_action, context, matched)

    async def _execute_action(
        self,
        action: AbodeAction,
        context: _SensorTriggerContext,
        matched: list[tuple[ActionTarget, str]],
    ) -> None:
        """Arm each matched target's alarm and fire the event.

        Args:
            action: The action to execute
            context: Snapshot of sensor state captured at the moment of trigger
            matched: From `matching_targets`, in stored order
        """
        alarms_triggered: list[str] = []
        alarms_failed: list[str] = []
        alarm_failures: dict[str, str] = {}
        matched_modes = {_pair(target): mode for target, mode in matched}
        results: list[TargetResult] = []

        for target in action.targets:
            panel_entity_id, panel_mode = _panel(self._hass, target.config_entry_id)
            mode = matched_modes.get(_pair(target))
            if mode is None:
                results.append(
                    TargetResult(target, panel_entity_id, panel_mode, "skipped")
                )
                continue
            if target.alarm_type is None:
                results.append(
                    TargetResult(target, panel_entity_id, mode, "event_only")
                )
                continue
            alarm_entity_id = alarm_switch_entity_id(
                self._hass, target.config_entry_id, target.alarm_type
            )
            failure: str | None
            if alarm_entity_id is None:
                # No entity to key the failure by.
                key, failure = target.label, "switch_not_found"
            else:
                key = alarm_entity_id
                failure = await self.async_arm_alarm(alarm_entity_id, action.name)
            if failure is None:
                alarms_triggered.append(key)
            else:
                alarms_failed.append(key)
                alarm_failures[key] = failure
            results.append(
                TargetResult(
                    target, panel_entity_id, mode, "failed" if failure else "armed"
                )
            )

        outcome = _alarm_outcome(alarms_triggered, alarms_failed)
        await self._action_manager.async_record_trigger(
            action.id, outcome, [result.as_event() for result in results]
        )

        if alarms_failed:
            action_repair.async_raise_alarm_failed_issue(
                self._hass,
                action_id=action.id,
                action_name=action.name,
                entity_ids=alarms_failed,
                reason="; ".join(f"{k}: {v}" for k, v in alarm_failures.items()),
            )
        elif alarms_triggered:
            # Only clear on a genuinely successful arm — a notification-only
            # action must not silently resolve a real prior failure.
            action_repair.async_clear_alarm_failed_issue(self._hass, action.id)

        await self._capture_and_fire(
            action=action,
            context=context,
            modes=[mode for _, mode in matched],
            targets=results,
            alarms_triggered=alarms_triggered,
            alarms_failed=alarms_failed,
            alarm_failures=alarm_failures,
            force_snapshot=False,
            outcome=outcome,
        )

        log = _LOGGER.error if alarms_failed else _LOGGER.info
        log(
            "Action '%s' executed: %d alarms triggered, %d failed",
            action.name,
            len(alarms_triggered),
            len(alarms_failed),
        )

    async def async_arm_alarm(
        self, alarm_entity_id: str, action_name: str
    ) -> str | None:
        """Turn on one alarm switch. Returns None on success, else a reason.

        Public because the panel's Test button goes through it too — that path
        previously had its own copy of the service call and reported success
        whenever `switch.turn_on` didn't raise.

        A returning `switch.turn_on` does not by itself mean an alarm was
        raised. Home Assistant drops missing, *unavailable*, and out-of-domain
        entities before dispatching an entity service call, logging rather than
        raising (`helpers/service.py`: `entity_candidates = [e for e in
        entity_candidates if e.available]`). Each case used to be recorded as a
        successful arm. All three are checked up front here.
        """
        # Defensive: callers pass switches from `alarm_switch_entity_id`, but
        # `switch.turn_on` on any other domain would return without raising —
        # the same silent no-op as a missing entity.
        if alarm_entity_id.split(".")[0] != ALARM_SWITCH_DOMAIN:
            _LOGGER.error(
                "Alarm entity %s for action '%s' is not in the switch domain — "
                "switch.turn_on cannot dispatch to it, so no alarm was raised",
                alarm_entity_id,
                action_name,
            )
            return "entity_wrong_domain"

        state = self._hass.states.get(alarm_entity_id)
        if state is None:
            _LOGGER.error(
                "Alarm entity %s for action '%s' does not exist — no alarm raised",
                alarm_entity_id,
                action_name,
            )
            return "entity_missing"

        # Abode entities track the SocketIO connection
        # (AbodeEntity._update_connection_status), which drops and reconnects
        # in normal use, so this is a routine state — not an edge case. Checked
        # before the call, so unlike an after-the-fact state re-read there is no
        # await for a concurrent callback to slip into.
        if state.state == STATE_UNAVAILABLE:
            _LOGGER.error(
                "Alarm entity %s for action '%s' is unavailable — Home Assistant "
                "will not dispatch to it, so no alarm was raised",
                alarm_entity_id,
                action_name,
            )
            return "entity_unavailable"

        try:
            await self._hass.services.async_call(
                ALARM_SWITCH_DOMAIN,
                "turn_on",
                {"entity_id": alarm_entity_id},
                blocking=True,
            )
        except Exception as err:
            _LOGGER.warning(
                "Failed to trigger alarm %s for action '%s': %s",
                alarm_entity_id,
                action_name,
                err,
            )
            return f"api_error: {err}"[:200]

        # Deliberately no post-call state re-check. Two earlier revisions had
        # one and both were wrong in the same direction — reporting a raised
        # alarm as failed, which is the worst error this module can make:
        #
        #  - Re-reading on/off races `_alarm_end_callback`, which clears
        #    `_attr_is_on` on *every* manual alarm switch, so a dismissal for a
        #    previous alarm lands as a false failure.
        #  - Re-reading availability looks race-free but isn't: a successful
        #    `async_turn_on` ends in `async_write_ha_state()`, and HA's
        #    `_stringify_state` stamps `unavailable` if availability flipped at
        #    any point during the call. That window used to be ~70s wide (the
        #    inline timeline lookup); #194 moved that lookup off this path, so
        #    it is now roughly one round-trip — but a SocketIO drop inside it
        #    would still report a successfully dispatched alarm as failed.
        #
        # The pre-call checks above carry nearly all the value at none of that
        # cost. What remains is a sub-millisecond window between the pre-check
        # and HA's own `entity_candidates` filter; erring toward "armed" there
        # is the right trade against reporting a raised alarm as failed.
        return None

    async def _capture_and_fire(
        self,
        *,
        action: AbodeAction,
        context: _SensorTriggerContext,
        modes: list[str],
        targets: list[TargetResult],
        alarms_triggered: list[str],
        alarms_failed: list[str],
        alarm_failures: dict[str, str] | None = None,
        force_snapshot: bool,
        outcome: str | None = None,
    ) -> None:
        """Resolve the co-located camera, optionally snapshot, and fire the event.

        Args:
            modes: The matched targets' modes in stored order; the first is
                the event's ``mode``.
            force_snapshot: When True, capture regardless of mode (used by the
                debug fire_test_notification path so callers can exercise the
                snapshot pipeline without arming the panel). When False, only
                a home/away match triggers a capture.
        """
        current_mode = modes[0]
        severity_mode = "away" if "away" in modes else current_mode
        camera_entity_id = snapshot.resolve_co_located_camera(
            self._hass, context.entity_id
        )
        snapshot_path: str | None = None
        snapshot_error: str | None = None
        should_capture = camera_entity_id is not None and (
            force_snapshot or any(mode in ("home", "away") for mode in modes)
        )
        if should_capture and camera_entity_id is not None:
            fs_path, url = snapshot.build_snapshot_path(
                action.id,
                context.entity_id,
                datetime.now(UTC),
                Path(self._hass.config.path("www")),
            )
            capture_err = await snapshot.async_capture(
                self._hass,
                camera_entity_id=camera_entity_id,
                filesystem_path=fs_path,
            )
            if capture_err is None:
                snapshot_path = url
            else:
                snapshot_error = capture_err

        event_data = {
            "action_id": action.id,
            "action_name": action.name,
            "triggered_by": context.entity_id,
            "mode": current_mode,
            "alarms_triggered": alarms_triggered,
            "alarms_failed": alarms_failed,
            "alarm_outcome": outcome
            if outcome is not None
            else _alarm_outcome(alarms_triggered, alarms_failed),
            "alarm_failures": alarm_failures or {},
            "severity": _severity(alarms_triggered, alarms_failed, severity_mode),
            "targets": [result.as_event() for result in targets],
            "timestamp": datetime.now(UTC).isoformat(),
            # Sensor context captured at trigger time — not re-fetched here so
            # delayed actions carry the state that caused the trigger, not the
            # current state which may have changed.
            "sensor_friendly_name": context.friendly_name,
            "sensor_device_class": context.device_class,
            "previous_state": context.previous_state,
            "new_state": context.new_state,
            "sensor_area_id": context.area_id,
            "sensor_area_name": context.area_name,
            "camera_entity_id": camera_entity_id,
            "snapshot_path": snapshot_path,
            "snapshot_error": snapshot_error,
        }
        self._hass.bus.async_fire("abode_security.action_triggered", event_data)

    async def async_fire_test_notification(
        self,
        action_id: str,
        sensor_entity_id: str,
        mode: str = "home",
    ) -> bool:
        """Fire `abode_security.action_triggered` for an action without arming.

        Debug helper used by the `abode_security.fire_test_notification`
        service. Runs the same snapshot + event-fire path as a real trigger
        but skips the alarm switch.turn_on calls, the mode gate, and the
        debounce. Snapshot capture is forced so the blueprint receives a
        real `snapshot_path` whenever a co-located camera exists.

        Returns True when the event was fired, False on lookup failure.
        """
        action = await self._action_manager.async_get(action_id)
        if action is None:
            _LOGGER.warning("fire_test_notification: action %s not found", action_id)
            return False
        if mode not in ("standby", "home", "away"):
            _LOGGER.warning("fire_test_notification: invalid mode %s", mode)
            return False

        # Synthesize a payload that matches what a real "off"→"on" transition
        # would produce. Pulling new_state from the sensor's *current* value
        # would surprise users testing while their door is already open (they'd
        # see new_state="on" but no transition), and pulling previous_state
        # from history is overkill for a debug helper.
        state = self._hass.states.get(sensor_entity_id)
        friendly_name: str | None = None
        device_class: str | None = None
        previous_state: str | None = "off"
        new_state: str | None = "on"
        if state is not None:
            friendly_name = state.attributes.get("friendly_name")
            device_class = state.attributes.get("device_class")

        area_id: str | None = None
        entity_entry = er.async_get(self._hass).async_get(sensor_entity_id)
        if entity_entry is not None:
            area_id = entity_entry.area_id
            if area_id is None and entity_entry.device_id is not None:
                device_entry = dr.async_get(self._hass).async_get(
                    entity_entry.device_id
                )
                if device_entry is not None:
                    area_id = device_entry.area_id

        area_name: str | None = None
        if area_id is not None:
            area_entry = ar.async_get(self._hass).async_get_area(area_id)
            if area_entry is not None:
                area_name = area_entry.name

        context = _SensorTriggerContext(
            entity_id=sensor_entity_id,
            friendly_name=friendly_name,
            device_class=device_class,
            previous_state=previous_state,
            new_state=new_state,
            area_id=area_id,
            area_name=area_name,
        )

        _LOGGER.info(
            "fire_test_notification: action='%s' sensor=%s mode=%s",
            action.name,
            sensor_entity_id,
            mode,
        )
        await self._capture_and_fire(
            action=action,
            context=context,
            modes=[mode],
            targets=[
                TargetResult(
                    target,
                    _panel(self._hass, target.config_entry_id)[0],
                    mode,
                    "event_only",
                )
                for target in action.targets
            ],
            alarms_triggered=[],
            alarms_failed=[],
            force_snapshot=True,
        )
        return True

    def cancel_pending_for_action(self, action_id: str) -> None:
        """Cancel all pending delayed triggers for an action.

        Called by ActionManager when an action is deleted or disabled.

        Args:
            action_id: The action ID to cancel pending triggers for
        """
        to_cancel = [
            key for key in self._pending_delays if key.startswith(f"{action_id}:")
        ]
        for key in to_cancel:
            unsub = self._pending_delays.pop(key, None)
            if unsub:
                unsub()
                _LOGGER.debug("Cancelled pending delay for action %s", action_id)
