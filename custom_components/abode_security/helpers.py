"""Shared helpers for the Abode Security integration."""

from __future__ import annotations

import math
from collections.abc import Mapping
from typing import TYPE_CHECKING, Any, NamedTuple

from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.core import HomeAssistant, State
from homeassistant.helpers import entity_registry as er

from .const import (
    CONF_ENABLE_EVENTS,
    CONF_POLLING_INTERVAL,
    CONF_RETRY_COUNT,
    DEFAULT_ENABLE_EVENTS,
    DEFAULT_POLLING_INTERVAL,
    DEFAULT_RETRY_COUNT,
    DOMAIN,
)

if TYPE_CHECKING:
    from homeassistant.components.websocket_api.connection import ActiveConnection


def entry_option(entry: ConfigEntry, key: str, default: Any) -> Any:
    """Return an option from entry.options, then entry.data, then the default.

    entry.data covers entries created before the options flow existed (#326).
    """
    if key in entry.options:
        return entry.options[key]
    return entry.data.get(key, default)


class SetupOptions(NamedTuple):
    """The options async_setup_entry applies; changing one needs a reload."""

    polling_interval: int
    enable_events: bool
    retry_count: int


def setup_options(options: Mapping[str, Any], data: Mapping[str, Any]) -> SetupOptions:
    """Resolve the setup options as async_setup_entry will apply them.

    NumberSelector stores floats and checks only min/max, so a value is
    truncated to int, and one that is not a finite number is skipped.
    """

    def _int(key: str, default: int) -> int:
        for source in (options, data):
            value = source.get(key)
            if isinstance(value, int | float) and math.isfinite(value):
                return int(value)
        return default

    enable_events = options.get(
        CONF_ENABLE_EVENTS, data.get(CONF_ENABLE_EVENTS, DEFAULT_ENABLE_EVENTS)
    )
    return SetupOptions(
        polling_interval=_int(CONF_POLLING_INTERVAL, DEFAULT_POLLING_INTERVAL),
        enable_events=bool(enable_events),
        retry_count=_int(CONF_RETRY_COUNT, DEFAULT_RETRY_COUNT),
    )


def loaded_abode_entries(hass: HomeAssistant) -> list[ConfigEntry]:
    """Return every abode_security entry whose state is LOADED."""
    entries: list[ConfigEntry] = hass.config_entries.async_loaded_entries(DOMAIN)
    return entries


def resolve_entry(hass: HomeAssistant, entry_id: str | None) -> ConfigEntry | None:
    """Return the loaded abode_security entry a request addresses, or None.

    Given an id: that entry if it is ours and loaded. Given None: the sole
    loaded entry, else None for both zero and several; callers that must tell
    those apart check ``len(loaded_abode_entries(hass))``.
    """
    if entry_id is None:
        entries = loaded_abode_entries(hass)
        return entries[0] if len(entries) == 1 else None
    entry = hass.config_entries.async_get_entry(entry_id)
    if entry is None or entry.domain != DOMAIN:
        return None
    return entry if entry.state is ConfigEntryState.LOADED else None


# WebSocket request field naming the account a command addresses.
ENTRY_ID = "entry_id"


def resolve_ws_entry(
    hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]
) -> ConfigEntry | None:
    """Return the account a WebSocket command addresses, else send the error.

    Errors: ``not_found`` for an id that is not a loaded abode_security entry,
    ``entry_required`` for no id while several entries are loaded, and
    ``not_ready`` for no id while none is.
    """
    entry_id = msg.get(ENTRY_ID)
    entry = resolve_entry(hass, entry_id)
    if entry is not None:
        return entry
    if entry_id is not None:
        connection.send_error(
            msg["id"], "not_found", f"No loaded Abode account {entry_id}"
        )
    elif loaded_abode_entries(hass):
        connection.send_error(
            msg["id"], "entry_required", "Several Abode accounts; pass entry_id"
        )
    else:
        connection.send_error(msg["id"], "not_ready", "No Abode account loaded")
    return None


def find_abode_alarm_panel(
    hass: HomeAssistant, entry_id: str | None = None
) -> State | None:
    """Return the State of the Abode alarm_control_panel, or None.

    With ``entry_id``, only the panel registered to that config entry, and no
    entity_id fallback: the prefix scan cannot tell accounts apart, and arming
    the wrong base unit is worse than finding no panel.

    Without it, resolves via the entity registry first (matches
    platform=DOMAIN + domain="alarm_control_panel"), so a user-renamed
    entity_id still resolves correctly.

    Falls back to a `state.entity_id.startswith("alarm_control_panel.abode")`
    scan for two cases:
      1. Older installs that pre-date config-entry registration with the
         current platform name.
      2. Test scenarios that set states directly via `hass.states.async_set`
         without going through the entity registry.

    Only `action_trigger` still calls it without an id; #325 scopes it too.
    """
    registry = er.async_get(hass)
    if entry_id is not None:
        for entry in er.async_entries_for_config_entry(registry, entry_id):
            if entry.domain == "alarm_control_panel" and entry.platform == DOMAIN:
                state = hass.states.get(entry.entity_id)
                if state is not None:
                    return state
        return None

    for entry in registry.entities.values():
        if entry.domain == "alarm_control_panel" and entry.platform == DOMAIN:
            state = hass.states.get(entry.entity_id)
            if state is not None:
                return state

    for state in hass.states.async_all("alarm_control_panel"):
        if state.entity_id.startswith("alarm_control_panel.abode"):
            return state
    return None


# Marker embedded in every manual alarm switch's unique_id, which is built as
# f"{alarm.id}-manual-alarm-{alarm_type.lower()}" in switch.py.
MANUAL_ALARM_UNIQUE_ID_MARKER = "-manual-alarm-"


def manual_alarm_type_for_entity(hass: HomeAssistant, entity_id: str) -> str | None:
    """Return the upper-case alarm type behind a manual alarm switch entity.

    Returns None when the entity isn't one of ours, or isn't registered.
    """
    entry = er.async_get(hass).async_get(entity_id)
    if entry is None or entry.platform != DOMAIN or entry.domain != "switch":
        return None

    unique_id = entry.unique_id or ""
    marker_at = unique_id.find(MANUAL_ALARM_UNIQUE_ID_MARKER)
    if marker_at == -1:
        return None

    return unique_id[marker_at + len(MANUAL_ALARM_UNIQUE_ID_MARKER) :].upper()


def alarm_switch_entity_id(
    hass: HomeAssistant, entry_id: str, alarm_type: str
) -> str | None:
    """Return the enabled manual-alarm switch of ``alarm_type`` on one account.

    Matches the unique_id suffix after the marker, never its prefix, which
    differs between unique_id formats.
    """
    suffix = MANUAL_ALARM_UNIQUE_ID_MARKER + alarm_type.lower()
    for entry in er.async_entries_for_config_entry(er.async_get(hass), entry_id):
        if (
            entry.domain == "switch"
            and entry.platform == DOMAIN
            and entry.disabled_by is None
            and (entry.unique_id or "").endswith(suffix)
        ):
            entity_id: str = entry.entity_id
            return entity_id
    return None
