"""Shared helpers for the Abode Security integration."""

from __future__ import annotations

import math
from collections.abc import Mapping
from typing import TYPE_CHECKING, Any, NamedTuple

from homeassistant.config_entries import ConfigEntry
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
    LOGGER,
)

if TYPE_CHECKING:
    from .models import AbodeSystem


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


def sole_loaded_system(hass: HomeAssistant) -> AbodeSystem | None:
    """Return the runtime of the only loaded Abode entry, or None.

    None with zero loaded entries, and with more than one: callers that need a
    specific account must say which (an ``entry_id`` parameter, Phase 3).
    """
    entries = hass.config_entries.async_loaded_entries(DOMAIN)
    if len(entries) == 1:
        system: AbodeSystem = entries[0].runtime_data
        return system
    if entries:
        LOGGER.debug("%d Abode entries loaded; no single account", len(entries))
    return None


def find_abode_alarm_panel(hass: HomeAssistant) -> State | None:
    """Return the State of the Abode alarm_control_panel, or None.

    Resolves via the entity registry first (matches platform=DOMAIN
    + domain="alarm_control_panel"), so a user-renamed entity_id still
    resolves correctly.

    Falls back to a `state.entity_id.startswith("alarm_control_panel.abode")`
    scan for two cases:
      1. Older installs that pre-date config-entry registration with the
         current platform name.
      2. Test scenarios that set states directly via `hass.states.async_set`
         without going through the entity registry.

    Both `websocket_api` (modes/list, modes/set) and `action_trigger` use
    this helper to resolve the panel — keeping the lookup in one place
    eliminates the prefix-match drift that was previously duplicated
    between the two modules (#44).
    """
    registry = er.async_get(hass)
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
    Reads the unique_id rather than pattern-matching the entity_id so a
    renamed panel device doesn't break the lookup.
    """
    registry = er.async_get(hass)
    entry = registry.async_get(entity_id)
    if entry is None or entry.platform != DOMAIN or entry.domain != "switch":
        return None

    unique_id = entry.unique_id or ""
    marker_at = unique_id.find(MANUAL_ALARM_UNIQUE_ID_MARKER)
    if marker_at == -1:
        return None

    return unique_id[marker_at + len(MANUAL_ALARM_UNIQUE_ID_MARKER) :].upper()
