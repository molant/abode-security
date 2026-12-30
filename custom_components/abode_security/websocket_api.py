"""WebSocket API for Abode Security frontend panel."""

from __future__ import annotations

import logging
import re
from typing import TYPE_CHECKING, Any

import probatio as vol
from homeassistant.components import websocket_api
from homeassistant.components.websocket_api.decorators import (
    async_response,
    require_admin,
    websocket_command,
)
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import CONF_USERNAME
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er

from .action_manager import (
    MAX_DELAY_SECONDS,
    MAX_NAME_LENGTH,
    VALID_MODES,
)
from .config_store import MAX_SNAPSHOT_RETENTION_DAYS, MIN_SNAPSHOT_RETENTION_DAYS
from .const import CONF_DEBUG_LOGGING, DOMAIN, MAX_TARGETS, TRIGGERABLE_ALARM_TYPES
from .helpers import (
    ENTRY_ID,
    alarm_switch_entity_id,
    alarm_type_from_unique_id,
    find_abode_alarm_panel,
    loaded_abode_entries,
    resolve_ws_entry,
)
from .scheduling.mode_changer import ModeChangeFailed, ModeChanger
from .scheduling.models import ChangeSource
from .shared_runtime import DATA_SHARED
from .websocket_schedules import (
    websocket_schedules_create,
    websocket_schedules_delete,
    websocket_schedules_get,
    websocket_schedules_list,
    websocket_schedules_update,
)

# Defense-in-depth upper bounds for websocket action payloads. The frontend is
# trusted but not assumed correct — these caps stop a buggy or hostile client
# from submitting payloads that pass schema and then blow up JSON serialization
# or HA storage. Sized for a generous residential install (a typical Abode
# deployment has well under 20 binary sensors and a handful of alarm switches);
# raise them if a real user genuinely hits the ceiling.
_MAX_SENSOR_ENTITY_IDS = 64

# Shape only; ActionManager rejects duplicate (account, alarm type) pairs and
# alarms that do not resolve, as `validation_error`.
_TARGETS_SCHEMA = vol.All(
    [
        {
            vol.Required("config_entry_id"): vol.All(str, vol.Length(min=1)),
            vol.Required("alarm_type"): vol.Any(
                None, vol.In(sorted(TRIGGERABLE_ALARM_TYPES))
            ),
            vol.Required("modes"): vol.All(
                [vol.In(VALID_MODES)], vol.Length(min=1, max=len(VALID_MODES))
            ),
        }
    ],
    vol.Length(min=1, max=MAX_TARGETS),
)

# Curated mapping from camera-style `translation_key`s (UniFi Protect, Reolink,
# and similar) to a stable "semantic category" used by the picker. Entities in
# HA with NO `device_class` would otherwise all collapse into the generic
# "other" bucket; this gives person/vehicle/smoke-alarm/etc. their own group
# so users can pick them as action triggers (#135).
#
# Keys are matched case-insensitively against `entity_registry.translation_key`.
# When two integrations use different conventions for the same concept (e.g.
# UniFi's `person_detected` vs Reolink's `person`), both map to the same
# semantic key (`person`).
_TRANSLATION_KEY_TO_CATEGORY: dict[str, str] = {
    # Person
    "person": "person",
    "person_detected": "person",
    "crossline_person": "person",
    "intrusion_person": "person",
    "linger_person": "person",
    # Vehicle
    "vehicle": "vehicle",
    "vehicle_detected": "vehicle",
    "non-motor_vehicle": "vehicle",
    "crossline_vehicle": "vehicle",
    "intrusion_vehicle": "vehicle",
    "linger_vehicle": "vehicle",
    # Animal / pet
    "animal": "animal",
    "animal_detected": "animal",
    "pet": "animal",
    # Object (generic camera smart-detect)
    "object_detected": "object",
    "audio_object_detected": "object",
    # Package
    "package": "package",
    "package_detected": "package",
    # Smoke / CO
    "smoke_alarm_detected": "smoke_alarm",
    "co_alarm_detected": "co_alarm",
    # Audio
    "speaking_detected": "speaking",
    "barking_detected": "barking",
    "baby_cry_detected": "baby_cry",
    "cry": "baby_cry",
    "glass_break_detected": "glass_break",
    "siren_detected": "siren",
    # Misc
    "face": "face",
    "visitor": "visitor",
}

# Fallback token match against the entity_id's object portion (e.g.
# `binary_sensor.front_yard_person_detected` → object portion
# `front_yard_person_detected`). Only consulted when `translation_key` produced
# no hit, so integrations that DO use translation_key always win.
#
# Matching is *token-aware*: each entry matches when the token appears at a
# `_` / start-of-string / end-of-string boundary, so `pet` lands `pet_detected`
# and `front_yard_pet` but NOT `carpet` or `puppet`. This is the boundary fix
# from PR #143 review — a previous bare-substring version both over-matched
# (carpet → animal) and under-matched (pet_detected → other).
#
# Order matters: the first token that matches decides the category, so list
# multi-word tokens (e.g. `smoke_alarm`) before single-word tokens that share
# a prefix.
_ENTITY_ID_KEYWORDS: tuple[tuple[str, str], ...] = (
    ("smoke_alarm", "smoke_alarm"),
    ("co_alarm", "co_alarm"),
    ("glass_break", "glass_break"),
    ("baby_cry", "baby_cry"),
    ("siren_detected", "siren"),
    ("face_detected", "face"),
    ("speaking", "speaking"),
    ("barking", "barking"),
    ("visitor", "visitor"),
    ("package", "package"),
    ("person", "person"),
    ("vehicle", "vehicle"),
    ("animal", "animal"),
    ("pet", "animal"),
    ("object", "object"),
)

# Compiled once at module load — each entry matches the token at a `_` or
# string boundary. The token itself is `re.escape`d so any future hyphen /
# regex-meta token (e.g. `non-motor`) stays literal.
_ENTITY_ID_KEYWORD_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = tuple(
    (re.compile(rf"(?:^|_){re.escape(token)}(?:$|_)"), category)
    for token, category in _ENTITY_ID_KEYWORDS
)


def _categorize_sensor(
    entity_id: str,
    device_class: str | None,
    translation_key: str | None,
) -> str:
    """Pick a picker-category for a binary_sensor.

    Priority:
      1. A real `device_class` (door, motion, smoke, …) — never overridden.
      2. `translation_key` (UniFi Protect / Reolink and similar HA-native
         naming) mapped via `_TRANSLATION_KEY_TO_CATEGORY`.
      3. A keyword in the entity_id's object portion (Frigate, templates that
         don't bother with translation_key).
      4. "other" — the existing catch-all.
    """
    if device_class:
        return device_class

    if translation_key:
        category = _TRANSLATION_KEY_TO_CATEGORY.get(translation_key.lower())
        if category is not None:
            return category

    # entity_id format is `<domain>.<object_id>` — match only against the
    # object_id so a domain rename can't accidentally trigger a keyword.
    object_id = (
        entity_id.split(".", 1)[1].lower() if "." in entity_id else entity_id.lower()
    )
    for pattern, category in _ENTITY_ID_KEYWORD_PATTERNS:
        if pattern.search(object_id):
            return category

    return "other"


def _non_bool_int(value: object) -> int:
    """Voluptuous validator: accept ints, reject bools.

    ``bool`` is a subclass of ``int``, so a plain ``int`` schema would accept
    ``True``/``False`` and silently coerce them to 1/0 on persistence. That
    diverges from ``ActionStore.from_dict``, which explicitly rejects bools
    for ``delay_seconds`` and would later drop the record as corrupt. Reject
    here so the three layers (schema / manager validate / load) agree.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise vol.Invalid("expected int (not bool)")
    return value


if TYPE_CHECKING:
    from homeassistant.components.websocket_api.connection import ActiveConnection

    from .action_manager import ActionManager
    from .action_trigger import ActionTriggerCoordinator
    from .config_store import ConfigStore

_LOGGER = logging.getLogger(__name__)


def async_register_websocket_commands(hass: HomeAssistant) -> None:
    """Register WebSocket commands for Abode Security.

    Admin-gating policy (per #52 audit):

    - All mutating commands require admin: `actions/{create,update,delete,
      toggle,test}`, `modes/set`, `config/set`.
    - Read-only commands that expose alarm-system topology (which sensors
      trigger which alarms in which modes) also require admin:
      `actions/{list,get}`, `entities/{sensors,alarms}`. Non-admin users
      should not be able to enumerate the alarm wiring even read-only.
    - Read-only commands that expose only non-sensitive metadata are
      open to any authenticated HA user:
      - `modes/list` returns `{id, name, icon, action_count,
        disabled_action_count, active}` per mode. `active` discloses the
        current armed state, which HA's standard state APIs already
        expose for the Abode `alarm_control_panel` entity (resolved
        dynamically by `find_abode_alarm_panel`), so gating here would
        be security theater. The two counts are counts only, not the
        actions themselves (those go through the gated `actions/*`).
      - `accounts/list` returns each account's `config_entry_id`, title,
        panel entity_id and loaded flag. Its `username` (the Abode login
        email) is `None` for non-admins.
      - `config/get` (currently just `debounce_seconds`). If you add a
        sensitive field to `ConfigStore`, either gate `config/get` or
        split the schema — don't quietly widen what non-admins can
        read.

    If you add a new command, check `@require_admin` matches one of the
    three buckets above. New mutating commands or topology-exposing reads
    MUST add `@require_admin`.
    """
    # Action CRUD endpoints
    websocket_api.async_register_command(hass, websocket_actions_list)
    websocket_api.async_register_command(hass, websocket_actions_get)
    websocket_api.async_register_command(hass, websocket_actions_create)
    websocket_api.async_register_command(hass, websocket_actions_update)
    websocket_api.async_register_command(hass, websocket_actions_delete)
    websocket_api.async_register_command(hass, websocket_actions_toggle)
    websocket_api.async_register_command(hass, websocket_actions_test)
    # Entity query endpoints
    websocket_api.async_register_command(hass, websocket_accounts_list)
    websocket_api.async_register_command(hass, websocket_modes_list)
    websocket_api.async_register_command(hass, websocket_modes_set)
    websocket_api.async_register_command(hass, websocket_entities_sensors)
    websocket_api.async_register_command(hass, websocket_entities_alarms)
    websocket_api.async_register_command(hass, websocket_entities_cameras)
    # Config endpoints
    websocket_api.async_register_command(hass, websocket_config_get)
    websocket_api.async_register_command(hass, websocket_config_set)
    # Schedule CRUD endpoints
    websocket_api.async_register_command(hass, websocket_schedules_list)
    websocket_api.async_register_command(hass, websocket_schedules_get)
    websocket_api.async_register_command(hass, websocket_schedules_create)
    websocket_api.async_register_command(hass, websocket_schedules_update)
    websocket_api.async_register_command(hass, websocket_schedules_delete)


def _get_action_manager(hass: HomeAssistant) -> ActionManager | None:
    """Get the shared ActionManager, or None when no entry is set up."""
    shared = hass.data.get(DATA_SHARED)
    return shared.action_manager if shared else None


def _get_trigger_coordinator(hass: HomeAssistant) -> ActionTriggerCoordinator | None:
    """Get the shared ActionTriggerCoordinator, or None when no entry is set up."""
    shared = hass.data.get(DATA_SHARED)
    return shared.trigger if shared else None


def _get_mode_changer(
    hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]
) -> ModeChanger | None:
    """Return the addressed account's ModeChanger, else send the error."""
    entry = resolve_ws_entry(hass, connection, msg)
    if entry is None:
        return None
    mode_changer: ModeChanger | None = entry.runtime_data.mode_changer
    if mode_changer is None:
        connection.send_error(msg["id"], "not_ready", "Mode changer not initialized")
    return mode_changer


# --- Action CRUD Endpoints ---


@websocket_command(
    {
        vol.Required("type"): "abode_security/actions/list",
    }
)
@require_admin
@async_response
async def websocket_actions_list(
    hass: HomeAssistant,
    connection: ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Handle listing all actions."""
    action_manager = _get_action_manager(hass)
    if action_manager is None:
        connection.send_error(msg["id"], "not_ready", "Action manager not initialized")
        return

    actions = await action_manager.async_get_all()
    connection.send_result(
        msg["id"],
        {"actions": [action.to_dict() for action in actions]},
    )


@websocket_command(
    {
        vol.Required("type"): "abode_security/actions/get",
        vol.Required("action_id"): str,
    }
)
@require_admin
@async_response
async def websocket_actions_get(
    hass: HomeAssistant,
    connection: ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Handle getting a single action by ID."""
    action_manager = _get_action_manager(hass)
    if action_manager is None:
        connection.send_error(msg["id"], "not_ready", "Action manager not initialized")
        return

    action = await action_manager.async_get(msg["action_id"])
    if action is None:
        connection.send_error(
            msg["id"], "not_found", f"Action {msg['action_id']} not found"
        )
        return

    connection.send_result(msg["id"], action.to_dict())


@websocket_command(
    {
        vol.Required("type"): "abode_security/actions/create",
        # Voluptuous validates shape and the upper-length cap; the
        # "name must not be empty" business rule lives in
        # ActionManager._validate_action so the WS error code stays
        # `validation_error` rather than `invalid_format` (#102).
        vol.Required("name"): vol.All(str, vol.Length(max=MAX_NAME_LENGTH)),
        vol.Required("sensor_entity_ids"): vol.All(
            [cv.entity_id],
            vol.Length(min=1, max=_MAX_SENSOR_ENTITY_IDS),
        ),
        vol.Required("targets"): _TARGETS_SCHEMA,
        vol.Optional("delay_seconds", default=0): vol.All(
            _non_bool_int, vol.Range(min=0, max=MAX_DELAY_SECONDS)
        ),
        vol.Optional("enabled", default=True): bool,
    }
)
@require_admin
@async_response
async def websocket_actions_create(
    hass: HomeAssistant,
    connection: ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Handle creating a new action."""
    action_manager = _get_action_manager(hass)
    if action_manager is None:
        connection.send_error(msg["id"], "not_ready", "Action manager not initialized")
        return

    try:
        action = await action_manager.async_create(
            name=msg["name"],
            sensor_entity_ids=msg["sensor_entity_ids"],
            targets=msg["targets"],
            delay_seconds=msg.get("delay_seconds", 0),
            enabled=msg.get("enabled", True),
        )
        _LOGGER.info("Action %s created by user %s", action.id, connection.user.id)
        connection.send_result(msg["id"], action.to_dict())
    except ValueError as err:
        connection.send_error(msg["id"], "validation_error", str(err))


@websocket_command(
    {
        vol.Required("type"): "abode_security/actions/update",
        vol.Required("action_id"): str,
        # Same shape-vs-business-rule split as the create schema: emptiness
        # is checked at the manager level so the error code is
        # `validation_error` (#102).
        vol.Optional("name"): vol.All(str, vol.Length(max=MAX_NAME_LENGTH)),
        vol.Optional("sensor_entity_ids"): vol.All(
            [cv.entity_id],
            vol.Length(min=1, max=_MAX_SENSOR_ENTITY_IDS),
        ),
        vol.Optional("targets"): _TARGETS_SCHEMA,
        vol.Optional("delay_seconds"): vol.All(
            _non_bool_int, vol.Range(min=0, max=MAX_DELAY_SECONDS)
        ),
        vol.Optional("enabled"): bool,
    }
)
@require_admin
@async_response
async def websocket_actions_update(
    hass: HomeAssistant,
    connection: ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Handle updating an existing action."""
    action_manager = _get_action_manager(hass)
    if action_manager is None:
        connection.send_error(msg["id"], "not_ready", "Action manager not initialized")
        return

    action_id = msg["action_id"]

    # Build update kwargs from optional fields
    update_fields = {}
    for field in [
        "name",
        "sensor_entity_ids",
        "targets",
        "delay_seconds",
        "enabled",
    ]:
        if field in msg:
            update_fields[field] = msg[field]

    try:
        action = await action_manager.async_update(action_id, **update_fields)
        if action is None:
            connection.send_error(
                msg["id"], "not_found", f"Action {action_id} not found"
            )
            return

        _LOGGER.info("Action %s updated by user %s", action.id, connection.user.id)
        connection.send_result(msg["id"], action.to_dict())
    except ValueError as err:
        connection.send_error(msg["id"], "validation_error", str(err))


@websocket_command(
    {
        vol.Required("type"): "abode_security/actions/delete",
        vol.Required("action_id"): str,
    }
)
@require_admin
@async_response
async def websocket_actions_delete(
    hass: HomeAssistant,
    connection: ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Handle deleting an action."""
    action_manager = _get_action_manager(hass)
    if action_manager is None:
        connection.send_error(msg["id"], "not_ready", "Action manager not initialized")
        return

    action_id = msg["action_id"]
    result = await action_manager.async_delete(action_id)

    if not result:
        connection.send_error(msg["id"], "not_found", f"Action {action_id} not found")
        return

    _LOGGER.info("Action %s deleted by user %s", action_id, connection.user.id)
    connection.send_result(msg["id"], {"success": True})


@websocket_command(
    {
        vol.Required("type"): "abode_security/actions/toggle",
        vol.Required("action_id"): str,
    }
)
@require_admin
@async_response
async def websocket_actions_toggle(
    hass: HomeAssistant,
    connection: ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Handle toggling an action's enabled state."""
    action_manager = _get_action_manager(hass)
    if action_manager is None:
        connection.send_error(msg["id"], "not_ready", "Action manager not initialized")
        return

    action_id = msg["action_id"]
    try:
        action = await action_manager.async_toggle(action_id)
    except ValueError as err:
        # An action whose accounts were all removed cannot be enabled.
        connection.send_error(msg["id"], "validation_error", str(err))
        return

    if action is None:
        connection.send_error(msg["id"], "not_found", f"Action {action_id} not found")
        return

    _LOGGER.info(
        "Action %s toggled to %s by user %s",
        action.id,
        action.enabled,
        connection.user.id,
    )
    connection.send_result(msg["id"], action.to_dict())


@websocket_command(
    {
        vol.Required("type"): "abode_security/actions/test",
        vol.Required("action_id"): str,
    }
)
@require_admin
@async_response
async def websocket_actions_test(
    hass: HomeAssistant,
    connection: ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Handle testing an action (manually trigger alarms)."""
    action_manager = _get_action_manager(hass)
    if action_manager is None:
        connection.send_error(msg["id"], "not_ready", "Action manager not initialized")
        return

    action_id = msg["action_id"]
    action = await action_manager.async_get(action_id)

    if action is None:
        connection.send_error(msg["id"], "not_found", f"Action {action_id} not found")
        return

    _LOGGER.info("Action %s tested by user %s", action_id, connection.user.id)

    # Reuse the coordinator's arming helper rather than re-implementing the
    # service call: this path used to report every entity as triggered as long
    # as `switch.turn_on` didn't raise, which is not the same thing as an alarm
    # having been raised. A "test" that reports success while doing nothing is
    # worse than no test at all.
    coordinator = _get_trigger_coordinator(hass)
    if coordinator is None:
        connection.send_error(msg["id"], "not_ready", "Trigger coordinator not ready")
        return

    alarms_triggered: list[str] = []
    alarms_failed: dict[str, str] = {}
    # Every alarm target fires, whatever its panel's mode.
    for target in action.targets:
        if target.alarm_type is None:
            continue
        alarm_entity_id = alarm_switch_entity_id(
            hass, target.config_entry_id, target.alarm_type
        )
        if alarm_entity_id is None:
            alarms_failed[target.label] = "switch_not_found"
            continue
        failure = await coordinator.async_arm_alarm(alarm_entity_id, action.name)
        if failure is None:
            alarms_triggered.append(alarm_entity_id)
        else:
            alarms_failed[alarm_entity_id] = failure

    if alarms_failed:
        # A protocol error, not a nested `success: false`. The panel's
        # testAction() discards the result body, so a nested flag showed the
        # user a silent success while every alarm failed — the same class of
        # lie this whole change set exists to remove. `_confirmTest` already
        # catches a rejected call and surfaces it.
        detail = "; ".join(f"{k} ({v})" for k, v in alarms_failed.items())
        if alarms_triggered:
            # Don't claim nothing fired when something did — that's the same
            # inaccuracy in the other direction. Name what did arm, because
            # the operator may need to dismiss it.
            message = (
                f"{len(alarms_failed)} of "
                f"{len(alarms_failed) + len(alarms_triggered)} alarms failed: "
                f"{detail}. Raised: {', '.join(alarms_triggered)}"
            )
        else:
            message = f"No alarm was raised: {detail}"
        connection.send_error(msg["id"], "alarm_failed", message)
        return

    connection.send_result(
        msg["id"],
        {
            "success": True,
            "alarms_triggered": alarms_triggered,
            "alarms_failed": {},
        },
    )


# --- Entity Query Endpoints ---

# Mode metadata for display
MODE_METADATA = {
    "standby": {"name": "Standby", "icon": "mdi:lock-open"},
    "home": {"name": "Home", "icon": "mdi:home"},
    "away": {"name": "Away", "icon": "mdi:shield-check"},
}

# Mapping from alarm_control_panel states to mode IDs
STATE_TO_MODE = {
    "disarmed": "standby",
    "armed_home": "home",
    "armed_away": "away",
}


@websocket_command(
    {
        vol.Required("type"): "abode_security/accounts/list",
    }
)
@callback
def websocket_accounts_list(
    hass: HomeAssistant,
    connection: ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """List every Abode account, loaded or not, sorted by title.

    Login emails go to admins only; everyone else gets ``username: None``.
    """
    is_admin = connection.user.is_admin
    accounts = []
    entries = sorted(
        hass.config_entries.async_entries(DOMAIN), key=lambda e: e.title.casefold()
    )
    for entry in entries:
        panel_state = find_abode_alarm_panel(hass, entry.entry_id)
        accounts.append(
            {
                "config_entry_id": entry.entry_id,
                "title": entry.title,
                "username": entry.data.get(CONF_USERNAME) if is_admin else None,
                "panel_entity_id": panel_state.entity_id if panel_state else None,
                "loaded": entry.state is ConfigEntryState.LOADED,
            }
        )
    connection.send_result(msg["id"], {"accounts": accounts})


@websocket_command(
    {
        vol.Required("type"): "abode_security/modes/list",
        vol.Optional(ENTRY_ID): str,
    }
)
@async_response
async def websocket_modes_list(
    hass: HomeAssistant,
    connection: ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Handle listing available modes with metadata."""
    action_manager = _get_action_manager(hass)

    # With no id and no loaded account, answer with no panel rather than an
    # error, as before accounts were addressable; with no account to count
    # targets for, every count is then zero.
    panel_state = None
    entry_id: str | None = None
    if ENTRY_ID in msg or loaded_abode_entries(hass):
        entry = resolve_ws_entry(hass, connection, msg)
        if entry is None:
            return
        entry_id = entry.entry_id
        panel_state = find_abode_alarm_panel(hass, entry_id)
    active_mode = STATE_TO_MODE.get(panel_state.state) if panel_state else None

    # Fetch the full action list once, then bucket per mode below.
    # `action_count` stays enabled-only so existing consumers (and trigger
    # semantics) are unchanged; the UI uses `disabled_action_count` to
    # surface disabled actions per #123, which were previously invisible
    # in the mode card badge.
    all_actions = await action_manager.async_get_all() if action_manager else []

    modes = []
    for mode_id in VALID_MODES:
        metadata = MODE_METADATA.get(
            mode_id, {"name": mode_id.title(), "icon": "mdi:help"}
        )

        # Only this account's targets: another account's panel gates its own.
        in_mode = [
            action
            for action in all_actions
            if any(
                target.config_entry_id == entry_id and mode_id in target.modes
                for target in action.targets
            )
        ]
        action_count = sum(1 for action in in_mode if action.enabled)
        disabled_action_count = len(in_mode) - action_count

        modes.append(
            {
                "id": mode_id,
                "name": metadata["name"],
                "icon": metadata["icon"],
                "action_count": action_count,
                "disabled_action_count": disabled_action_count,
                "active": mode_id == active_mode,
            }
        )

    # Surface the panel entity_id so the frontend can derive the active
    # mode from `hass.states[panel].state` at render time instead of the
    # cached `active` flag (#124). The cached flag is read once at fetch
    # time; SocketIO-driven panel transitions during the 30–60s entry/exit
    # delay arrive later and never propagate to the snapshot.
    connection.send_result(
        msg["id"],
        {
            "modes": modes,
            "panel_entity_id": panel_state.entity_id if panel_state else None,
        },
    )


@websocket_command(
    {
        vol.Required("type"): "abode_security/modes/set",
        vol.Optional(ENTRY_ID): str,
        vol.Required("mode_id"): vol.In(VALID_MODES),
    }
)
@require_admin
@async_response
async def websocket_modes_set(
    hass: HomeAssistant,
    connection: ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Set the active Abode mode via HAModeChanger.

    All alarm_control_panel service calls route through HAModeChanger so Phase 3
    can distinguish schedule-initiated changes from user changes via Context.id.
    """
    mode_id = msg["mode_id"]
    mode_changer = _get_mode_changer(hass, connection, msg)
    if mode_changer is None:
        return
    try:
        await mode_changer.async_set_mode(mode_id, ChangeSource.USER_WS)
    except ValueError as err:
        connection.send_error(msg["id"], "validation_error", str(err))
        return
    except ModeChangeFailed as err:
        _LOGGER.warning("Failed to set mode %s: %s", mode_id, err)
        connection.send_error(msg["id"], "set_mode_failed", str(err))
        return

    _LOGGER.info("Mode set to %s by user %s", mode_id, connection.user.id)
    connection.send_result(msg["id"], {"success": True, "mode_id": mode_id})


@websocket_command(
    {
        vol.Required("type"): "abode_security/entities/sensors",
    }
)
@require_admin
@async_response
async def websocket_entities_sensors(
    hass: HomeAssistant,
    connection: ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Handle listing all binary sensors grouped by picker category.

    The grouping key is a derived "picker category" rather than a raw HA
    `device_class`: when an entity has a real `device_class`, that wins;
    otherwise the entity is classified by `translation_key` (UniFi Protect /
    Reolink smart-detect entities, see `_TRANSLATION_KEY_TO_CATEGORY`) or by
    a boundary-aware entity_id keyword (see `_ENTITY_ID_KEYWORDS`), falling
    back to `"other"`. See `_categorize_sensor` for the priority order.
    """
    sensors_by_class: dict[str, list[dict[str, Any]]] = {}

    # The area hint surfaced next to each sensor in the panel (#120) prefers
    # the entity-level area; if unset, fall back to the entity's device area.
    # Registries are looked up once up-front (cheap accessors) instead of per
    # sensor.
    entity_reg = er.async_get(hass)
    device_reg = dr.async_get(hass)
    area_reg = ar.async_get(hass)

    for state in hass.states.async_all("binary_sensor"):
        raw_device_class = state.attributes.get("device_class") or None
        friendly_name = state.attributes.get("friendly_name", state.entity_id)

        area_name: str | None = None
        translation_key: str | None = None
        source = "other"
        entry = entity_reg.async_get(state.entity_id)
        if entry is not None:
            # Respect entity-registry visibility: skip anything the user
            # (or an integration) has hidden. Disabled entities are
            # already excluded — they don't get a state, so async_all
            # skips them. Sensors without a registry entry (e.g. legacy
            # templates set directly via hass.states.async_set) have no
            # hidden_by signal and stay visible. ARCHITECTURE.md
            # documents the intentional asymmetry with action_trigger,
            # which does NOT filter hidden so existing automations keep
            # firing.
            if entry.hidden_by is not None:
                continue
            source = entry.platform
            if entry.platform == DOMAIN and entry.config_entry_id is not None:
                config_entry = hass.config_entries.async_get_entry(
                    entry.config_entry_id
                )
                if config_entry is not None:
                    source = config_entry.title
            translation_key = entry.translation_key
            area_id = entry.area_id
            if area_id is None and entry.device_id is not None:
                device = device_reg.async_get(entry.device_id)
                if device is not None:
                    area_id = device.area_id
            if area_id is not None:
                area = area_reg.async_get_area(area_id)
                if area is not None:
                    area_name = area.name

        # Camera smart-detect entities (UniFi Protect, Reolink, …) have no
        # device_class — they identify themselves via translation_key. Bucket
        # those into semantic categories instead of collapsing into "other"
        # (#135).
        category = _categorize_sensor(
            state.entity_id, raw_device_class, translation_key
        )

        sensor_info = {
            "entity_id": state.entity_id,
            "name": friendly_name,
            "state": state.state,
            "area": area_name,
            "source": source,
        }

        if category not in sensors_by_class:
            sensors_by_class[category] = []
        sensors_by_class[category].append(sensor_info)

    # Stable alphabetical order by friendly_name within each picker category.
    # `hass.states.async_all()` returns entities in registration order — fine
    # while the integration is loaded once, but the order shifts on restart
    # or after a new entity registers. Sorting here gives the picker a
    # deterministic layout across reloads, and lets the frontend partition
    # (live before unavailable) preserve a predictable in-half order. Sort
    # case-insensitively so "0x..." Zigbee identifiers don't all clump
    # before "Backyard" — they still come first as a natural consequence of
    # ASCII order, but mixed-case friendly_names interleave correctly.
    for sensors in sensors_by_class.values():
        sensors.sort(key=lambda s: (s["name"] or "").lower())

    connection.send_result(msg["id"], {"sensors": sensors_by_class})


# Display labels for the alarm types Abode will actually let us trigger.
# Keyed by the lowercased type embedded in the switch's unique_id
# (see AbodeManualAlarmSwitch.__init__: "{panel_mac}-manual-alarm-{type}").
# Labels only — membership is decided by `const.TRIGGERABLE_ALARM_TYPES`, which
# is also what `ActionManager` accepts on write. Re-declaring the set here
# would let the picker and the validator drift: a fourth triggerable type
# would be hidden by the picker while the API happily stored it.
ALARM_TYPES = {
    "panic": "Panic",
    "silent_panic": "Silent Panic",
    "medical": "Medical",
}


@websocket_command(
    {
        vol.Required("type"): "abode_security/entities/alarms",
    }
)
@require_admin
@async_response
async def websocket_entities_alarms(
    hass: HomeAssistant,
    connection: ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Handle listing the Abode alarm switches an action can actually trigger.

    Resolved through the entity registry rather than by matching
    `switch.abode_*_alarm` on the entity_id: renaming the panel device (which
    HA offers to do to the entity_ids too) used to empty this picker while
    stored actions kept pointing at the old ids.

    Only triggerable types are offered. The CO / SMOKE / SMOKE_CO / BURGLAR
    switches exist to reflect inbound alarm state, but Abode rejects them on
    `POST /panel/alarm` with 400 errorCode 16013, so offering them here only
    produces actions that silently fail.
    """
    entity_reg = er.async_get(hass)
    alarms = []

    for entry in entity_reg.entities.values():
        if entry.domain != "switch" or entry.platform != DOMAIN:
            continue
        # Disabled only — a disabled entity stays in the registry but is never
        # added to hass (`entity_platform`: "Not adding entity ... because
        # it's disabled"), so offering it produces an action that fails
        # immediately as `entity_missing`.
        #
        # Hidden entities are deliberately still offered. `hidden_by` only
        # affects auto-dashboard visibility; the entity is set up and
        # `switch.turn_on` works normally. Hiding the seven alarm switches to
        # declutter is common when they're driven from this panel, and
        # filtering them here would silently remove the user's ability to
        # build an alarm-raising action. (The camera picker filters both, but
        # that list is for display rather than for arming something.)
        if entry.disabled_by is not None:
            continue
        upper_type = alarm_type_from_unique_id(entry.unique_id)
        if upper_type is None or upper_type not in TRIGGERABLE_ALARM_TYPES:
            continue
        alarm_type = upper_type.lower()
        # A target names its account, so a switch with none can't be offered.
        config_entry = (
            hass.config_entries.async_get_entry(entry.config_entry_id)
            if entry.config_entry_id
            else None
        )
        if config_entry is None or config_entry.domain != DOMAIN:
            continue

        # Prefer the live friendly_name; fall back to the curated label rather
        # than a raw entity_id when the entity hasn't written state yet. A type
        # with no curated label still gets offered — the picker must not be the
        # thing that decides what is triggerable.
        state = hass.states.get(entry.entity_id)
        friendly_name = ALARM_TYPES.get(
            alarm_type, alarm_type.replace("_", " ").title()
        )
        if state is not None:
            friendly_name = state.attributes.get("friendly_name", friendly_name)

        alarms.append(
            {
                "entity_id": entry.entity_id,
                "name": friendly_name,
                "type": alarm_type,
                "config_entry_id": config_entry.entry_id,
                "account_title": config_entry.title,
            }
        )

    alarms.sort(key=lambda a: (a["name"] or "").lower())
    connection.send_result(msg["id"], {"alarms": alarms})


@websocket_command(
    {
        vol.Required("type"): "abode_security/entities/cameras",
    }
)
@require_admin
@async_response
async def websocket_entities_cameras(
    hass: HomeAssistant,
    connection: ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """List every camera entity in HA for the deep-link Cameras panel.

    The integration is camera-source-agnostic — any HA camera is a valid
    notification deep-link target. The tab renders each camera with HA's
    native <ha-camera-stream> element and opens the standard more-info
    dialog on tap (the same flow as picture-entity card with
    `camera_view: auto` and `tap_action: more-info`), so the response
    only needs identity + display metadata.
    """
    entity_reg = er.async_get(hass)
    device_reg = dr.async_get(hass)
    area_reg = ar.async_get(hass)

    cameras = []
    for entry in entity_reg.entities.values():
        if entry.domain != "camera":
            continue
        if entry.hidden_by is not None:
            continue
        if entry.disabled_by is not None:
            continue

        # Resolve friendly name from state, fall back to entity_id.
        state = hass.states.get(entry.entity_id)
        name: str = entry.entity_id
        if state is not None:
            name = state.attributes.get("friendly_name", entry.entity_id)

        # Area: prefer entity-level, fall back to device-level.
        area_name: str | None = None
        area_id = entry.area_id
        if area_id is None and entry.device_id is not None:
            device = device_reg.async_get(entry.device_id)
            if device is not None:
                area_id = device.area_id
        if area_id is not None:
            area = area_reg.async_get_area(area_id)
            if area is not None:
                area_name = area.name

        cameras.append(
            {
                "entity_id": entry.entity_id,
                "name": name,
                "area": area_name,
            }
        )

    cameras.sort(key=lambda c: (c["name"] or "").lower())
    connection.send_result(msg["id"], {"cameras": cameras})


# --- Config Endpoints ---


def _get_config_store(hass: HomeAssistant) -> ConfigStore | None:
    """Get the shared ConfigStore, or None when no entry is set up."""
    shared = hass.data.get(DATA_SHARED)
    return shared.config_store if shared else None


@websocket_command(
    {
        vol.Required("type"): "abode_security/config/get",
    }
)
@async_response
async def websocket_config_get(
    hass: HomeAssistant,
    connection: ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Handle getting the current configuration."""
    config_store = _get_config_store(hass)
    if config_store is None:
        connection.send_error(msg["id"], "not_ready", "Config store not initialized")
        return

    # Merge in `debug_logging` from the HA ConfigEntry options. It lives there
    # (set via the integration's options flow) rather than in config_store, but
    # the frontend benefits from one fetch — used to gate UI affordances like
    # the "copy action ID" button. Read-only over WS: changes go through HA's
    # options flow, not config/set.
    debug_logging = any(
        entry.options.get(CONF_DEBUG_LOGGING, False)
        for entry in hass.config_entries.async_entries(DOMAIN)
    )
    config = config_store.get_config()
    config["debug_logging"] = debug_logging
    connection.send_result(msg["id"], config)


@websocket_command(
    {
        vol.Required("type"): "abode_security/config/set",
        vol.Optional("debounce_seconds"): vol.All(
            vol.Coerce(float), vol.Range(min=0.1, max=10.0)
        ),
        vol.Optional("snapshot_retention_days"): vol.All(
            _non_bool_int,
            vol.Range(min=MIN_SNAPSHOT_RETENTION_DAYS, max=MAX_SNAPSHOT_RETENTION_DAYS),
        ),
    }
)
@require_admin
@async_response
async def websocket_config_set(
    hass: HomeAssistant,
    connection: ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Handle updating configuration settings."""
    config_store = _get_config_store(hass)
    if config_store is None:
        connection.send_error(msg["id"], "not_ready", "Config store not initialized")
        return

    # Build update kwargs from optional fields
    update_fields = {
        key: msg[key]
        for key in ("debounce_seconds", "snapshot_retention_days")
        if key in msg
    }

    if not update_fields:
        # No fields to update, just return current config
        connection.send_result(msg["id"], config_store.get_config())
        return

    try:
        config = await config_store.async_update(**update_fields)
        _LOGGER.info("Config updated by user %s: %s", connection.user.id, update_fields)
        connection.send_result(msg["id"], config)
    except ValueError as err:
        connection.send_error(msg["id"], "validation_error", str(err))
