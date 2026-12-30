"""Action management for Abode Security custom automation rules."""

from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any

from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.storage import Store

from .action_repair import (
    async_clear_alarm_failed_issue,
    async_clear_no_targets_issue,
    async_clear_untriggerable_alarm_issue,
    async_raise_migration_dropped_issue,
    async_raise_migration_truncated_issue,
    async_raise_migration_unresolved_issue,
    async_raise_no_targets_issue,
    async_raise_untriggerable_alarm_issue,
)
from .const import DOMAIN, MAX_TARGETS, TRIGGERABLE_ALARM_TYPES
from .helpers import alarm_switch_entity_id

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

    from .action_trigger import ActionTriggerCoordinator
    from .shared_runtime import MigrationsStore

_LOGGER = logging.getLogger(__name__)

# Legacy v1 key; the v2 store never writes it.
STORAGE_KEY = "abode_security_actions"
STORAGE_KEY_V2 = "abode_security_actions_v2"
STORAGE_VERSION = 1
# Marker name in the shared MigrationsStore.
MIGRATION_ACTIONS = "actions"
VALID_MODES = {"standby", "home", "away"}
# VALID_MODES has no order; stored modes follow this one.
MODE_ORDER = ("standby", "home", "away")

REPAIR_ISSUE_CORRUPT_ACTIONS = "corrupt_action_records"
MAX_DELAY_SECONDS = 60
MAX_NAME_LENGTH = 100

# Alarm outcomes the panel knows how to render. Anything else read from
# storage is normalised to None rather than shown, since the UI treats an
# unrecognised value as a failure.
VALID_OUTCOMES = frozenset({"armed", "partial", "failed", "none"})
# What one target can do when its action runs; see action_trigger.TargetResult.
TARGET_OUTCOMES = ("armed", "failed", "event_only", "skipped")


@dataclass
class ActionTarget:
    """One account's panel an action acts on, and the modes it acts in."""

    config_entry_id: str
    # One of TRIGGERABLE_ALARM_TYPES, or None for an event-only target.
    alarm_type: str | None
    modes: list[str]

    @property
    def label(self) -> str:
        """Identify the target where it has no entity_id to go by."""
        return f"{self.config_entry_id}:{self.alarm_type or 'event only'}"

    def to_dict(self) -> dict[str, Any]:
        """Serialize the target for storage and the WebSocket API."""
        return {
            "config_entry_id": self.config_entry_id,
            "alarm_type": self.alarm_type,
            "modes": list(self.modes),
        }

    @classmethod
    def from_dict(cls, data: Any) -> ActionTarget:
        """Validate a raw target; raises ``ValueError`` naming the bad field."""
        if not isinstance(data, dict):
            raise ValueError("target must be a dict")

        entry_id = data.get("config_entry_id")
        if not isinstance(entry_id, str) or not entry_id:
            raise ValueError("target config_entry_id must be a non-empty string")

        alarm_type = data.get("alarm_type")
        if alarm_type is not None and alarm_type not in TRIGGERABLE_ALARM_TYPES:
            raise ValueError(
                f"target alarm_type {alarm_type!r} cannot be raised on request; "
                f"use one of {sorted(TRIGGERABLE_ALARM_TYPES)!r} or null"
            )

        modes = data.get("modes")
        if (
            not isinstance(modes, list)
            or not modes
            or not all(isinstance(m, str) for m in modes)
        ):
            raise ValueError("target modes must be a non-empty list of strings")
        invalid_modes = [m for m in modes if m not in VALID_MODES]
        if invalid_modes:
            raise ValueError(
                f"target modes contains invalid value(s) {invalid_modes!r}; "
                f"valid modes are {list(MODE_ORDER)!r}"
            )

        return cls(
            config_entry_id=entry_id,
            alarm_type=alarm_type,
            modes=[mode for mode in MODE_ORDER if mode in modes],
        )


def parse_targets(raw: Any, *, allow_empty: bool = False) -> list[ActionTarget]:
    """Validate an action's raw target list; raises ``ValueError``.

    ``allow_empty`` is for a disabled action whose account was removed.
    """
    minimum = 0 if allow_empty else 1
    if not isinstance(raw, list) or not minimum <= len(raw) <= MAX_TARGETS:
        raise ValueError(
            f"targets must be a list of {minimum} to {MAX_TARGETS} targets"
        )
    targets = [ActionTarget.from_dict(item) for item in raw]
    pairs = [(t.config_entry_id, t.alarm_type) for t in targets]
    if len(set(pairs)) != len(pairs):
        raise ValueError("targets must not repeat the same account and alarm type pair")
    return targets


def _parse_last_targets(raw: Any) -> list[dict[str, Any]] | None:
    """Return stored per-target results, or None if any of them is malformed.

    Display metadata like ``last_outcome``, so a bad value never drops the action.
    """
    if not isinstance(raw, list):
        return None
    for item in raw:
        if (
            not isinstance(item, dict)
            or not isinstance(item.get("config_entry_id"), str)
            or item.get("outcome") not in TARGET_OUTCOMES
            or item.get("mode") not in (None, *MODE_ORDER)
            or item.get("alarm_type") not in (None, *TRIGGERABLE_ALARM_TYPES)
        ):
            return None
    return raw


def parse_common_fields(data: Any) -> dict[str, Any]:
    """Validate the fields v1 and v2 action records share.

    Returns them as AbodeAction keyword arguments; raises ``ValueError``.
    """
    if not isinstance(data, dict):
        raise ValueError("record must be a dict")

    action_id = data.get("id")
    if not isinstance(action_id, str) or not action_id:
        raise ValueError("id must be a non-empty string")

    name = data.get("name")
    if not isinstance(name, str) or not name.strip():
        raise ValueError("name must be a non-empty string")

    sensors = data.get("sensor_entity_ids")
    if (
        not isinstance(sensors, list)
        or not sensors
        or not all(isinstance(s, str) for s in sensors)
    ):
        raise ValueError("sensor_entity_ids must be a non-empty list of strings")

    enabled = data.get("enabled", True)
    if not isinstance(enabled, bool):
        raise ValueError("enabled must be a boolean")

    delay_seconds = data.get("delay_seconds", 0)
    # ``bool`` is a subclass of ``int``; exclude it explicitly so a stored
    # ``True``/``False`` does not pass the range check.
    if (
        not isinstance(delay_seconds, int)
        or isinstance(delay_seconds, bool)
        or delay_seconds < 0
        or delay_seconds > MAX_DELAY_SECONDS
    ):
        raise ValueError(f"delay_seconds must be an int in [0, {MAX_DELAY_SECONDS}]")

    trigger_count = data.get("trigger_count", 0)
    if (
        not isinstance(trigger_count, int)
        or isinstance(trigger_count, bool)
        or trigger_count < 0
    ):
        raise ValueError("trigger_count must be a non-negative int")

    raw_last_triggered = data.get("last_triggered")
    last_triggered: datetime | None
    if raw_last_triggered is None:
        last_triggered = None
    elif isinstance(raw_last_triggered, str):
        try:
            last_triggered = datetime.fromisoformat(raw_last_triggered)
        except ValueError as exc:
            raise ValueError(
                f"last_triggered is not a valid ISO 8601 string: {exc}"
            ) from exc
    else:
        raise ValueError("last_triggered must be null or an ISO 8601 string")

    # Tolerated rather than validated strictly: an unknown or absent
    # outcome is display metadata, and dropping the whole action over it
    # would lose a working security rule. But it must be *normalised*, not
    # merely type-checked — the panel renders any value outside the known
    # set as a red "alarm failed" badge, so a corrupt or future-version
    # string would invent a failure that never happened.
    last_outcome = data.get("last_outcome")
    if last_outcome is not None and last_outcome not in VALID_OUTCOMES:
        _LOGGER.debug(
            "Ignoring unrecognised last_outcome %r for action %s",
            last_outcome,
            action_id,
        )
        last_outcome = None

    return {
        "id": action_id,
        "name": name,
        "sensor_entity_ids": sensors,
        "enabled": enabled,
        "delay_seconds": delay_seconds,
        "last_triggered": last_triggered,
        "trigger_count": trigger_count,
        "last_outcome": last_outcome,
    }


@dataclass
class AbodeAction:
    """A rule: when one of these sensors turns on, act on these targets.

    Each target is gated by its own panel's mode (see action_trigger).
    """

    id: str
    name: str
    sensor_entity_ids: list[str]
    targets: list[ActionTarget]
    enabled: bool = True
    delay_seconds: int = 0
    last_triggered: datetime | None = None
    trigger_count: int = 0
    # Alarm outcome of the most recent execution: "armed", "partial",
    # "failed", "none" (no alarm target fired), or None for actions that
    # have never fired.
    last_outcome: str | None = None
    # The event's ``targets`` from the most recent execution, None if not known.
    last_targets: list[dict[str, Any]] | None = None

    def to_dict(self) -> dict:
        """Serialize action to dictionary for JSON storage."""
        return {
            "id": self.id,
            "name": self.name,
            "sensor_entity_ids": self.sensor_entity_ids,
            "targets": [target.to_dict() for target in self.targets],
            "enabled": self.enabled,
            "delay_seconds": self.delay_seconds,
            "last_triggered": self.last_triggered.isoformat()
            if self.last_triggered
            else None,
            "trigger_count": self.trigger_count,
            "last_outcome": self.last_outcome,
            "last_targets": self.last_targets,
        }

    @classmethod
    def from_dict(cls, data: Any) -> AbodeAction:
        """Deserialize and validate an action from a raw v2 dict.

        Raises ``ValueError`` with a field-specific message if the record is
        structurally invalid. Callers in load paths treat a ``ValueError`` as
        "skip this record, keep loading the rest"; see ``ActionStore.async_load``.
        """
        fields = parse_common_fields(data)
        # Removing an account can leave a disabled action with no targets.
        targets = parse_targets(data.get("targets"), allow_empty=not fields["enabled"])
        return cls(
            **fields,
            targets=targets,
            last_targets=_parse_last_targets(data.get("last_targets")),
        )


class ActionStore:
    """Persistent storage for AbodeAction configurations.

    Storage file: .storage/abode_security_actions_v2
    """

    def __init__(self, hass: HomeAssistant) -> None:
        """Initialize the action store."""
        self._hass = hass
        self._store: Store = Store(hass, STORAGE_VERSION, STORAGE_KEY_V2)
        self._actions: dict[str, AbodeAction] = {}

    async def async_load(self) -> bool:
        """Load actions from storage, skipping individually corrupt records.

        Returns whether the v2 file exists.

        A single bad record (missing key, wrong type, duplicate id, hand-edit,
        partial write) must not lose the rest of the user's actions or crash
        integration setup. Each record is validated independently via
        :meth:`AbodeAction.from_dict`. Bad records are logged at WARNING and
        skipped. If anything was dropped, a Home Assistant repair issue is
        raised so the user can see and resolve it; a subsequent clean load
        clears the issue automatically.
        """
        # Always start from a clean slate — any prior in-memory state is
        # superseded by what's on disk now.
        self._actions = {}

        whole_file_corrupt = False
        dropped = 0
        loaded: dict[str, AbodeAction] = {}

        data = await self._store.async_load()
        if data is not None and not isinstance(data, dict):
            _LOGGER.warning(
                "Action storage root is not a dict (%s); ignoring all records",
                type(data).__name__,
            )
            whole_file_corrupt = True
        elif data is not None:
            actions_data = data.get("actions", {})
            if not isinstance(actions_data, dict):
                _LOGGER.warning(
                    "Action storage 'actions' is not a dict (%s); ignoring all records",
                    type(actions_data).__name__,
                )
                whole_file_corrupt = True
            else:
                for key, raw in actions_data.items():
                    try:
                        action = AbodeAction.from_dict(raw)
                    except (ValueError, TypeError) as exc:
                        record_id = raw.get("id") if isinstance(raw, dict) else None
                        # First arg is the record's own id when present, else
                        # the storage map key — both refer to the same record.
                        _LOGGER.warning(
                            "Dropping corrupt action record %s: %s",
                            record_id or key,
                            exc,
                        )
                        dropped += 1
                        continue

                    if action.id in loaded:
                        _LOGGER.warning(
                            "Dropping duplicate action id %s (record key %s); "
                            "keeping first",
                            action.id,
                            key,
                        )
                        dropped += 1
                        continue

                    loaded[action.id] = action

        self._actions = loaded
        if whole_file_corrupt:
            self._raise_corrupt_issue(count=None)
        elif dropped:
            self._raise_corrupt_issue(count=dropped)
        else:
            # Only clear the prior repair issue once we know the current load
            # is clean — avoids momentarily exposing a "cleared" state if a
            # future caller awaits inside this method between the two writes.
            ir.async_delete_issue(self._hass, DOMAIN, REPAIR_ISSUE_CORRUPT_ACTIONS)
        return data is not None

    def _raise_corrupt_issue(self, count: int | None) -> None:
        """Create the repair issue.

        ``count`` is the number of per-record drops, or ``None`` if the whole
        file was unreadable (root not a dict, ``actions`` not a dict) and a
        count can't be derived — surfaced to the user as ``"unknown"``.
        """
        ir.async_create_issue(
            self._hass,
            DOMAIN,
            REPAIR_ISSUE_CORRUPT_ACTIONS,
            is_fixable=False,
            severity=ir.IssueSeverity.ERROR,
            translation_key=REPAIR_ISSUE_CORRUPT_ACTIONS,
            translation_placeholders={
                "count": str(count) if count is not None else "unknown"
            },
        )

    async def async_replace_all(self, actions: list[AbodeAction]) -> None:
        """Replace every stored action and persist once."""
        self._actions = {action.id: action for action in actions}
        await self.async_save()

    async def async_save(self) -> None:
        """Save all actions to storage."""
        data = {
            "actions": {
                action_id: action.to_dict()
                for action_id, action in self._actions.items()
            }
        }
        await self._store.async_save(data)

    async def async_add(self, action: AbodeAction) -> None:
        """Add an action to the store and persist."""
        self._actions[action.id] = action
        await self.async_save()

    async def async_remove(self, action_id: str) -> bool:
        """Remove an action from the store.

        Returns True if removed, False if not found.
        """
        if action_id not in self._actions:
            return False
        del self._actions[action_id]
        await self.async_save()
        return True

    async def async_drop_entry_targets(self, entry_id: str) -> list[AbodeAction]:
        """Remove one account's targets from every action; return those left empty.

        An action left with no target is disabled. Saves only if anything changed.
        """
        emptied: list[AbodeAction] = []
        changed = False
        for action in list(self._actions.values()):
            kept = [t for t in action.targets if t.config_entry_id != entry_id]
            if len(kept) == len(action.targets):
                continue
            changed = True
            updated = replace(
                action, targets=kept, enabled=action.enabled and bool(kept)
            )
            self._actions[action.id] = updated
            if not kept:
                emptied.append(updated)
        if changed:
            await self.async_save()
        return emptied

    def get(self, action_id: str) -> AbodeAction | None:
        """Get an action by ID from cache."""
        return self._actions.get(action_id)

    def get_all(self) -> list[AbodeAction]:
        """Get all actions as a list."""
        return list(self._actions.values())


class ActionManager:
    """Manager for CRUD operations on AbodeAction configurations.

    Provides validation, entity existence warnings, and persistence.
    """

    def __init__(self, hass: HomeAssistant) -> None:
        """Initialize the action manager."""
        self._hass = hass
        self._store = ActionStore(hass)
        self._trigger_coordinator: ActionTriggerCoordinator | None = None

    async def async_setup(
        self, migrations: MigrationsStore | None = None, entry_id: str | None = None
    ) -> None:
        """Load the store, first importing the legacy v1 file once.

        The import needs ``migrations`` and the creating entry's id (the
        account an event-only fallback target belongs to); without them only
        the v2 store is loaded.
        """
        v2_exists = await self._store.async_load()
        if v2_exists or migrations is None or entry_id is None:
            return
        async with migrations.lock:
            if migrations.is_done(MIGRATION_ACTIONS):
                return
            # Imported here: action_migration builds on this module.
            from .action_migration import async_load_legacy, convert_v1_records

            legacy = await async_load_legacy(self._hass)
            if legacy is None:
                return
            result = convert_v1_records(self._hass, legacy, entry_id)
            await self._store.async_replace_all(result.actions)
            await migrations.async_mark_done(MIGRATION_ACTIONS)
        _LOGGER.info("Imported %d legacy action(s) into targets", len(result.actions))
        # Raised only once the import is saved and marked, since it never re-runs.
        if result.dropped is not None:
            async_raise_migration_dropped_issue(self._hass, result.dropped)
        if result.unresolved:
            async_raise_migration_unresolved_issue(self._hass, result.unresolved)
        if result.truncated:
            async_raise_migration_truncated_issue(self._hass, result.truncated)

    def set_trigger_coordinator(
        self, coordinator: ActionTriggerCoordinator | None
    ) -> None:
        """Set the trigger coordinator for cancellation callbacks.

        Args:
            coordinator: The ActionTriggerCoordinator instance, or None to clear
        """
        self._trigger_coordinator = coordinator

    def _validate_action(
        self,
        name: str,
        sensor_entity_ids: list[str],
        delay_seconds: int,
        targets: list[ActionTarget] | None = None,
    ) -> None:
        """Validate action fields. Raises ValueError if invalid.

        ``targets`` is ``None`` when the caller isn't setting them — see
        :meth:`async_update`. A stored action whose targets can never fire must
        still be disableable (`async_toggle`, and the panel's enable/disable
        switch, which sends `enabled` alone) and deletable, or a bad record
        left by a restored backup could only be cleared by hand-editing
        storage. The Actions panel's editor *does* resend the targets, so
        saving from there requires choosing a working alarm first.
        """
        if not name or not name.strip():
            raise ValueError("Action name cannot be empty")
        if len(name) > MAX_NAME_LENGTH:
            raise ValueError(f"Action name cannot exceed {MAX_NAME_LENGTH} characters")

        if not sensor_entity_ids:
            raise ValueError("At least one sensor entity ID must be specified")

        if delay_seconds < 0 or delay_seconds > MAX_DELAY_SECONDS:
            raise ValueError(f"delay_seconds must be between 0 and {MAX_DELAY_SECONDS}")

        # Refuse alarm targets that fail on every single trigger (#193). Every
        # offender goes in one message, so fixing a multi-target action isn't a
        # guessing game.
        if targets is not None:
            reasons = [
                reason
                for target in targets
                if (reason := self._alarm_target_failure_reason(target)) is not None
            ]
            if reasons:
                raise ValueError(" ".join(reasons))

    def _warn_missing_entities(self, sensor_entity_ids: list[str]) -> None:
        """Log warnings for sensors that don't exist in hass.states."""
        for entity_id in sensor_entity_ids:
            if self._hass.states.get(entity_id) is None:
                _LOGGER.warning(
                    "Entity %s not found, action may not trigger correctly", entity_id
                )

    def _alarm_target_failure_reason(self, target: ActionTarget) -> str | None:
        """Why is this target guaranteed never to act? None if it isn't.

        Its account must be an Abode config entry, or its panel is never found
        and the target never matches. A target with an alarm type also needs
        that account's manual-alarm switch registered and enabled: a disabled
        entity is never added to hass, so arming it fails every time as
        `switch_not_found`.

        The returned string is user-facing: it is the audit's log detail and
        the `validation_error` message the Actions panel shows when a
        create/update is rejected.
        """
        entry = self._hass.config_entries.async_get_entry(target.config_entry_id)
        if entry is None or entry.domain != DOMAIN:
            return (
                f"Target '{target.label}' names an Abode account that is not "
                f"configured, so this action would never act on it."
            )
        if target.alarm_type is None:
            return None
        if alarm_switch_entity_id(
            self._hass, target.config_entry_id, target.alarm_type
        ):
            return None
        return (
            f"Alarm target '{target.label}' has no enabled {target.alarm_type} "
            f"alarm switch on that Abode account, so nothing would happen when "
            f"this action fires."
        )

    def async_audit_alarm_targets(self) -> dict[str, list[str]]:
        """Flag stored actions whose alarm target will fail on every trigger.

        Returns a mapping of "{name} ({id-prefix})" → offending target labels
        — labelled rather than keyed by name alone, since action names aren't
        unique — and raises or clears the corresponding repair issue. Called
        after load and after any create/update so the problem surfaces before
        the sensor does, not as a log warning during the incident the action
        was supposed to escalate.
        """
        offenders: dict[str, list[str]] = {}
        for action in self._store.get_all():
            bad = {
                target.label: reason
                for target in action.targets
                if (reason := self._alarm_target_failure_reason(target)) is not None
            }
            if bad:
                # Keyed by id, not name: two broken actions sharing a name
                # would otherwise hide each other from the repair issue.
                offenders[f"{action.name} ({action.id[:8]})"] = list(bad)
                _LOGGER.error(
                    "Action '%s' (%s) targets alarm(s) that cannot be raised. "
                    "It will fail every time it fires. %s",
                    action.name,
                    action.id[:8],
                    " ".join(bad.values()),
                )

        if offenders:
            async_raise_untriggerable_alarm_issue(self._hass, offenders)
        else:
            async_clear_untriggerable_alarm_issue(self._hass)
        return offenders

    async def async_create(
        self,
        name: str,
        sensor_entity_ids: list[str],
        targets: list[dict[str, Any]],
        delay_seconds: int = 0,
        enabled: bool = True,
    ) -> AbodeAction:
        """Create a new action with validation.

        Args:
            name: User-friendly name for the action
            sensor_entity_ids: List of sensor entity IDs to monitor
            targets: Raw targets, as ``ActionTarget.from_dict`` takes them
            delay_seconds: Delay before triggering (0-60)
            enabled: Whether the action starts enabled (default True)

        Raises:
            ValueError: If validation fails
        """
        parsed = parse_targets(targets)
        self._validate_action(name, sensor_entity_ids, delay_seconds, parsed)
        self._warn_missing_entities(sensor_entity_ids)

        action = AbodeAction(
            id=str(uuid.uuid4()),
            name=name,
            sensor_entity_ids=sensor_entity_ids,
            targets=parsed,
            delay_seconds=delay_seconds,
            enabled=enabled,
        )
        await self._store.async_add(action)
        # Keeps the repair issue in sync with the store on every mutation.
        self.async_audit_alarm_targets()
        return action

    async def async_get(self, action_id: str) -> AbodeAction | None:
        """Get an action by ID."""
        return self._store.get(action_id)

    async def async_get_all(self) -> list[AbodeAction]:
        """Get all actions."""
        return self._store.get_all()

    async def async_update(self, action_id: str, **kwargs: Any) -> AbodeAction | None:
        """Update an action with the provided fields.

        Args:
            action_id: ID of the action to update
            **kwargs: Fields to update (name, sensor_entity_ids, targets,
                      delay_seconds, enabled)

        Returns:
            The updated AbodeAction, or None if not found

        Raises:
            ValueError: If validation fails after applying changes
        """
        action = self._store.get(action_id)
        if action is None:
            return None

        name = kwargs.get("name", action.name)
        sensor_entity_ids = kwargs.get("sensor_entity_ids", action.sensor_entity_ids)
        delay_seconds = kwargs.get("delay_seconds", action.delay_seconds)
        enabled = kwargs.get("enabled", action.enabled)

        # Targets are only validated when supplied: an unresolvable target
        # already in storage must not block a disable or `async_toggle`.
        targets: list[ActionTarget] | None = None
        if "targets" in kwargs:
            targets = parse_targets(kwargs["targets"])
        self._validate_action(name, sensor_entity_ids, delay_seconds, targets)
        new_targets = targets if targets is not None else action.targets
        if enabled and not new_targets:
            raise ValueError("an action needs at least one target to be enabled")
        self._warn_missing_entities(sensor_entity_ids)

        updated_action = replace(
            action,
            name=name,
            sensor_entity_ids=sensor_entity_ids,
            targets=new_targets,
            enabled=enabled,
            delay_seconds=delay_seconds,
        )
        await self._store.async_add(updated_action)
        if targets is not None:
            async_clear_no_targets_issue(self._hass, action_id)

        # Cancel pending delays if action was disabled
        if self._trigger_coordinator and not enabled and action.enabled:
            self._trigger_coordinator.cancel_pending_for_action(action_id)

        self.async_audit_alarm_targets()

        return updated_action

    async def async_delete(self, action_id: str) -> bool:
        """Delete an action.

        Returns True if deleted, False if not found.
        """
        # Cancel any pending delays for this action
        if self._trigger_coordinator:
            self._trigger_coordinator.cancel_pending_for_action(action_id)

        removed = await self._store.async_remove(action_id)
        if removed:
            # Otherwise a permanent, non-fixable ERROR repair issue is left
            # behind naming an action that no longer exists.
            async_clear_alarm_failed_issue(self._hass, action_id)
            async_clear_no_targets_issue(self._hass, action_id)
            self.async_audit_alarm_targets()
        return removed

    async def async_drop_entry_targets(self, entry_id: str) -> None:
        """Drop a removed account's targets; report each action left with none."""
        for action in await self._store.async_drop_entry_targets(entry_id):
            if self._trigger_coordinator:
                self._trigger_coordinator.cancel_pending_for_action(action.id)
            async_raise_no_targets_issue(self._hass, action.id, action.name)
        self.async_audit_alarm_targets()

    async def async_get_for_sensor(self, entity_id: str) -> list[AbodeAction]:
        """Get enabled actions that watch the given sensor."""
        return [
            action
            for action in self._store.get_all()
            if action.enabled and entity_id in action.sensor_entity_ids
        ]

    async def async_get_enabled(self) -> list[AbodeAction]:
        """Get all enabled actions."""
        return [action for action in self._store.get_all() if action.enabled]

    async def async_toggle(self, action_id: str) -> AbodeAction | None:
        """Toggle an action's enabled state.

        Returns the updated action, or None if not found.
        """
        action = self._store.get(action_id)
        if action is None:
            return None

        return await self.async_update(action_id, enabled=not action.enabled)

    async def async_record_trigger(
        self,
        action_id: str,
        outcome: str | None = None,
        targets: list[dict[str, Any]] | None = None,
    ) -> None:
        """Record that an action was triggered.

        Updates last_triggered to current UTC time, increments trigger_count,
        and stores the alarm outcome, which is what lets the Actions panel
        tell "fired ten times" from "failed ten times", and what each target did.
        """
        action = self._store.get(action_id)
        if action is None:
            return

        await self._store.async_add(
            replace(
                action,
                last_triggered=datetime.now(UTC),
                trigger_count=action.trigger_count + 1,
                last_outcome=outcome if outcome is not None else action.last_outcome,
                last_targets=targets,
            )
        )
