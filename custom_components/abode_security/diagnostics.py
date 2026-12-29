"""Diagnostics support for Abode Security."""

from __future__ import annotations

from typing import Any, cast

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .models import AbodeSystem

# unique_id is the user's Abode username (an email) — see config_flow.py.
# Other keys are listed defensively for future additions to the payload.
TO_REDACT = {"unique_id", "email", "username", "phone", "cookie", "token", "password"}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant,  # noqa: ARG001 - HA's diagnostics signature
    entry: ConfigEntry,
) -> dict[str, Any]:
    """Return diagnostics for a config entry."""
    abode_system: AbodeSystem = entry.runtime_data

    # Collect device information
    try:
        devices = await abode_system.abode.get_devices()
        device_count = len(devices) if devices else 0
        device_types: dict[str, int] = {}
        if devices:
            for device in devices:
                device_type = getattr(device, "type", "unknown")
                device_types[device_type] = device_types.get(device_type, 0) + 1
    except (AttributeError, TypeError, ValueError, KeyError):
        device_count = 0
        device_types = {}

    # Collect automation information
    try:
        automations = await abode_system.abode.get_automations()
        automation_count = len(automations) if automations else 0
    except (AttributeError, TypeError, ValueError, KeyError):
        automation_count = 0

    # Collect alarm information
    try:
        alarm = abode_system.abode.get_alarm()
        alarm_status = {
            "status": "available",
            "type": getattr(alarm, "type", "unknown"),
            "battery": getattr(alarm, "battery", "unknown"),
        }
    except (AttributeError, TypeError, ValueError):
        alarm_status = {"status": "unavailable"}

    # Collect connectivity status
    try:
        is_connected = abode_system.abode.events.connected
        connection_status = "connected" if is_connected else "disconnected"
    except (AttributeError, TypeError):
        connection_status = "unknown"

    # Collect event capability information
    has_event_support = False
    has_timeline_support = False
    try:
        has_event_support = hasattr(abode_system.abode.events, "add_event_callback")
        # Check for timeline support
        try:
            from .abode.helpers.timeline import Groups  # noqa: F401

            has_timeline_support = True
        except ImportError:
            has_timeline_support = False
    except AttributeError:
        pass

    # Collect connection health diagnostics
    connection_diagnostics = {}
    try:
        connection_diagnostics = abode_system.abode.connection_diagnostics
    except (AttributeError, TypeError):
        connection_diagnostics = {"status": "unavailable"}

    payload: dict[str, Any] = {
        "polling": abode_system.polling,
        "polling_interval": abode_system.polling_interval,
        "enable_events": abode_system.enable_events,
        "retry_count": abode_system.retry_count,
        "connection_status": connection_status,
        "connection_diagnostics": connection_diagnostics,
        "device_count": device_count,
        "device_types": device_types,
        "automation_count": automation_count,
        "alarm": alarm_status,
        "capabilities": {
            "event_callbacks": has_event_support,
            "timeline_support": has_timeline_support,
        },
        "unique_id": entry.unique_id,
    }

    socketio_inst = getattr(
        getattr(abode_system.abode, "events", None),
        "socketio",
        None,
    )
    if socketio_inst is not None:
        payload["socketio"] = {
            "consecutive_connect_failures": socketio_inst.consecutive_connect_failures,
            "last_packet_age_seconds": socketio_inst.last_packet_age_seconds,
        }

    # Schedule stats (high-level only; no names/times to respect privacy).
    schedule_mgr = abode_system.schedule_manager
    if schedule_mgr is not None:
        try:
            pairs = await schedule_mgr.async_get_all()
            payload["schedules"] = {
                "count": len(pairs),
                "enabled_count": sum(1 for p in pairs if p.enabled),
            }
        except (AttributeError, TypeError):
            payload["schedules"] = {"status": "unavailable"}

    return cast(dict[str, Any], async_redact_data(payload, TO_REDACT))
