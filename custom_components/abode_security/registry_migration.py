"""Rename old-format unique_ids and device identifiers to panel-MAC ones.

Old formats repeat across accounts (`area_1-…`, bare automation ids,
`abode_system`, Abode device ids). Entries are renamed in place so entity_ids,
names, areas and history survive.
"""

from __future__ import annotations

import re
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er

from .const import DOMAIN, LOGGER

_OLD_AREA_PREFIX = re.compile(r"^area_\d+-")
_OLD_AREA_ID = re.compile(r"^area_\d+$")
_OLD_SYSTEM_ID = "abode_system"


def _new_unique_id(
    entity: er.RegistryEntry, panel_mac: str, automation_ids: set[str]
) -> str | None:
    """Return the new unique_id for an old-format switch, else None."""
    if entity.domain != "switch" or entity.platform != DOMAIN:
        return None
    if _OLD_AREA_PREFIX.match(entity.unique_id):
        return _OLD_AREA_PREFIX.sub(f"{panel_mac}-", entity.unique_id, count=1)
    if entity.unique_id in automation_ids:
        return f"{panel_mac}-automation-{entity.unique_id}"
    return None


def _new_device_id(device_id: str, panel_mac: str) -> str:
    """Return the panel-MAC form of one of our device ids (rules are ordered)."""
    if _OLD_AREA_ID.match(device_id):
        return panel_mac
    if device_id == _OLD_SYSTEM_ID:
        return f"{panel_mac}-system"
    # Already migrated: without this a second run nests the prefix.
    if device_id == panel_mac or device_id.startswith(f"{panel_mac}-"):
        return device_id
    return f"{panel_mac}-{device_id}"


async def async_migrate_registry(
    hass: HomeAssistant, entry: ConfigEntry, panel_mac: str, automation_ids: set[str]
) -> None:
    """Rename this entry's old-format unique_ids and device identifiers. Idempotent."""
    entity_reg = er.async_get(hass)

    def _migrate_entity(entity: er.RegistryEntry) -> dict[str, Any] | None:
        new_unique_id = _new_unique_id(entity, panel_mac, automation_ids)
        if new_unique_id is None:
            return None
        if existing := entity_reg.async_get_entity_id(
            entity.domain, DOMAIN, new_unique_id
        ):
            LOGGER.warning(
                "[%s] Not renaming %s to unique_id %s: %s already has it",
                entry.title,
                entity.entity_id,
                new_unique_id,
                existing,
            )
            return None
        LOGGER.debug(
            "[%s] Renaming %s unique_id %s -> %s",
            entry.title,
            entity.entity_id,
            entity.unique_id,
            new_unique_id,
        )
        return {"new_unique_id": new_unique_id}

    await er.async_migrate_entries(hass, entry.entry_id, _migrate_entity)

    device_reg = dr.async_get(hass)
    for device in dr.async_entries_for_config_entry(device_reg, entry.entry_id):
        new_identifiers = {
            (domain, _new_device_id(value, panel_mac))
            if domain == DOMAIN
            else (domain, value)
            for domain, value in device.identifiers
        }
        if new_identifiers == device.identifiers:
            continue
        try:
            device_reg.async_update_device(device.id, new_identifiers=new_identifiers)
        except dr.DeviceIdentifierCollisionError as err:
            LOGGER.warning(
                "[%s] Not renaming device %s (%s) identifiers: %s",
                entry.title,
                device.id,
                device.name_by_user or device.name,
                err,
            )
