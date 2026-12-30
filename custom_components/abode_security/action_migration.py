"""One-time import of v1 actions (modes + alarm_entity_ids) into targets.

The only module that knows the v1 record shape. The legacy file is read with
a read-only Store and never written, so a downgrade still finds it.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any, NamedTuple

from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.storage import Store

from .action_manager import (
    STORAGE_KEY,
    STORAGE_VERSION,
    VALID_MODES,
    AbodeAction,
    ActionTarget,
    parse_common_fields,
)
from .const import MAX_TARGETS, TRIGGERABLE_ALARM_TYPES
from .helpers import manual_alarm_type_for_entity

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

_LOGGER = logging.getLogger(__name__)


def _parse_v1_record(data: Any) -> tuple[dict[str, Any], list[str], list[str]]:
    """Validate a v1 record; return its common fields, modes and alarm ids.

    Raises ``ValueError`` with the v1 loader's rules.
    """
    fields = parse_common_fields(data)

    modes = data.get("modes")
    if (
        not isinstance(modes, list)
        or not modes
        or not all(isinstance(m, str) for m in modes)
    ):
        raise ValueError("modes must be a non-empty list of strings")
    invalid_modes = [m for m in modes if m not in VALID_MODES]
    if invalid_modes:
        raise ValueError(
            f"modes contains invalid value(s) {invalid_modes!r}; "
            f"valid modes are {sorted(VALID_MODES)!r}"
        )

    # Empty is allowed: a notification-only action.
    alarms = data.get("alarm_entity_ids")
    if not isinstance(alarms, list) or not all(isinstance(a, str) for a in alarms):
        raise ValueError("alarm_entity_ids must be a list of strings")

    return fields, modes, alarms


def _alarm_target(
    hass: HomeAssistant, entity_id: str, modes: list[str]
) -> ActionTarget | None:
    """Map a v1 alarm entity onto its account's target, or None if it can't be."""
    alarm_type = manual_alarm_type_for_entity(hass, entity_id)
    if alarm_type not in TRIGGERABLE_ALARM_TYPES:
        return None
    # Registered, or manual_alarm_type_for_entity would have returned None.
    entry = er.async_get(hass).async_get(entity_id)
    if entry is None or entry.config_entry_id is None:
        return None
    return ActionTarget.from_dict(
        {
            "config_entry_id": entry.config_entry_id,
            "alarm_type": alarm_type,
            "modes": modes,
        }
    )


class V1Conversion(NamedTuple):
    """What the import produced, and what it has to report."""

    actions: list[AbodeAction]
    # Names of actions with an alarm that could not be resolved.
    unresolved: list[str]
    # Names of actions cut down to MAX_TARGETS.
    truncated: list[str]
    # Records failing v1 validation: a count, "all" for an unreadable file, or None.
    dropped: str | None


def convert_v1_records(
    hass: HomeAssistant, raw: Any, default_entry_id: str
) -> V1Conversion:
    """Convert the legacy file's records into v2 actions."""
    actions_data = raw.get("actions") if isinstance(raw, dict) else None
    if not isinstance(actions_data, dict):
        _LOGGER.warning("Legacy action storage is unreadable; nothing imported")
        return V1Conversion([], [], [], "all")

    actions: list[AbodeAction] = []
    unresolved: list[str] = []
    truncated: list[str] = []
    seen: set[str] = set()
    skipped = 0
    for key, record in actions_data.items():
        try:
            fields, modes, alarm_entity_ids = _parse_v1_record(record)
        except (ValueError, TypeError) as exc:
            _LOGGER.warning("Not importing corrupt legacy action %s: %s", key, exc)
            skipped += 1
            continue
        if fields["id"] in seen:
            _LOGGER.warning("Not importing duplicate legacy action id %s", key)
            skipped += 1
            continue
        seen.add(fields["id"])

        targets: list[ActionTarget] = []
        pairs: set[tuple[str, str | None]] = set()
        missed = False
        for entity_id in alarm_entity_ids:
            target = _alarm_target(hass, entity_id, modes)
            if target is None:
                missed = True
                continue
            pair = (target.config_entry_id, target.alarm_type)
            if pair not in pairs:
                pairs.add(pair)
                targets.append(target)
        if len(targets) > MAX_TARGETS:
            # The v2 loader would drop the whole record otherwise.
            targets = targets[:MAX_TARGETS]
            truncated.append(fields["name"])
        if missed:
            unresolved.append(fields["name"])
        if not targets:
            # What a notification-only v1 action was, and the fallback for one
            # whose alarms all failed to resolve.
            targets = [
                ActionTarget.from_dict(
                    {
                        "config_entry_id": default_entry_id,
                        "alarm_type": None,
                        "modes": modes,
                    }
                )
            ]
        actions.append(AbodeAction(**fields, targets=targets))

    return V1Conversion(
        actions, unresolved, truncated, str(skipped) if skipped else None
    )


async def async_load_legacy(hass: HomeAssistant) -> Any:
    """Read the v1 file, or None if it does not exist. Never writes it."""
    return await Store(hass, STORAGE_VERSION, STORAGE_KEY).async_load()
