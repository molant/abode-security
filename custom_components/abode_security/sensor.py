"""Support for Abode Security System sensors."""

from __future__ import annotations

import contextlib
from collections.abc import Callable
from dataclasses import dataclass
from typing import cast

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_USERNAME, LIGHT_LUX, PERCENTAGE, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .abode.devices.sensor import Sensor
from .const import DOMAIN, LOGGER
from .entity import AbodeDevice
from .models import AbodeSystem

PARALLEL_UPDATES = 1

ABODE_TEMPERATURE_UNIT_HA_UNIT = {
    "°F": UnitOfTemperature.FAHRENHEIT,
    "°C": UnitOfTemperature.CELSIUS,
}


def _abode_temp_unit(device: Sensor) -> str:
    """Resolve the HA unit for a temperature sensor.

    Abode's `temp_unit` is typed `Literal["°F", "°C"] | None`. The None case
    shouldn't be reachable for an active temperature sensor, but fall back to
    Celsius rather than crashing — a wrong unit is recoverable, a NoneType
    indexing error during entity refresh is not.
    """
    unit = device.temp_unit
    # `UnitOfTemperature` is a StrEnum, so the str() conversion is a no-op at
    # runtime; it's there to satisfy mypy, which reports HA's stub enum values
    # as `Any` rather than the StrEnum subclass.
    if unit is None:
        LOGGER.warning(
            "Temperature sensor %s reported temp_unit=None; defaulting to Celsius",
            device.id,
        )
        return str(UnitOfTemperature.CELSIUS)
    return str(ABODE_TEMPERATURE_UNIT_HA_UNIT[unit])


@dataclass(frozen=True, kw_only=True)
class AbodeSensorDescription(SensorEntityDescription):
    """Class describing Abode sensor entities."""

    value_fn: Callable[[Sensor], float]
    native_unit_of_measurement_fn: Callable[[Sensor], str]


SENSOR_TYPES: tuple[AbodeSensorDescription, ...] = (
    AbodeSensorDescription(
        key="temperature",
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement_fn=_abode_temp_unit,
        value_fn=lambda device: cast(float, device.temp),
    ),
    AbodeSensorDescription(
        key="humidity",
        device_class=SensorDeviceClass.HUMIDITY,
        native_unit_of_measurement_fn=lambda _: PERCENTAGE,
        value_fn=lambda device: cast(float, device.humidity),
    ),
    AbodeSensorDescription(
        key="lux",
        device_class=SensorDeviceClass.ILLUMINANCE,
        native_unit_of_measurement_fn=lambda _: LIGHT_LUX,
        value_fn=lambda device: cast(float, device.lux),
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up Abode sensor devices."""
    from homeassistant.helpers import entity_registry as er

    data: AbodeSystem = entry.runtime_data

    devices = await data.abode.get_devices(generic_type="sensor")
    entities: list[SensorEntity] = []

    # Only add connection status sensor if it doesn't already exist
    entity_registry = er.async_get(hass)
    base_unique_id = data.abode.uuid or entry.data.get(CONF_USERNAME) or "abode"
    connection_unique_id = f"{base_unique_id}-connection-status"

    # Migrate legacy unique IDs (older versions used alarm ID or username)
    legacy_unique_ids: list[str] = []
    with contextlib.suppress(Exception):
        alarm = data.abode.get_alarm()
        if alarm:
            legacy_unique_ids.append(f"{alarm.id}-connection-status")
    if entry.data.get(CONF_USERNAME):
        legacy_unique_ids.append(f"{entry.data[CONF_USERNAME]}-connection-status")

    # Collapse any duplicate connection sensors by unique_id heuristic
    all_connection_entities = [
        entity
        for entity in entity_registry.entities.values()
        if entity.config_entry_id == entry.entry_id
        and entity.platform == DOMAIN
        and (
            entity.unique_id.endswith("connection-status")
            or "connection_status" in entity.entity_id
        )
    ]

    # Attempt migration of legacy unique IDs
    migrated = False
    for legacy_uid in legacy_unique_ids:
        if legacy_uid == connection_unique_id:
            continue
        if entity_id := entity_registry.async_get_entity_id(
            "sensor", DOMAIN, legacy_uid
        ):
            entity_registry.async_update_entity(
                entity_id, new_unique_id=connection_unique_id
            )
            migrated = True
            break

    # Remove any extra duplicate entities beyond the canonical one
    for entity in all_connection_entities:
        if entity.unique_id != connection_unique_id:
            entity_registry.async_remove(entity.entity_id)

    if not migrated:
        entities.append(AbodeConnectionStatusSensor(data, connection_unique_id))

    for description in SENSOR_TYPES:
        for device in devices:
            if description.key in device.get_value("statuses"):
                entities.append(AbodeSensor(data, device, description))

    async_add_entities(entities)


class AbodeSensor(AbodeDevice, SensorEntity):
    """A sensor implementation for Abode devices."""

    _device: Sensor

    def __init__(
        self,
        data: AbodeSystem,
        device: Sensor,
        description: AbodeSensorDescription,
    ) -> None:
        """Initialize a sensor for an Abode device."""
        # Set the description before super().__init__ so that `_sync_attrs`
        # (invoked from the base) can read it to compute native_value / unit.
        self.entity_description = description
        super().__init__(data, device)
        self._attr_unique_id = f"{device.uuid}-{description.key}"

    def _sync_attrs(self) -> None:
        """Mirror the description-derived sensor reading into `_attr_*`."""
        super()._sync_attrs()
        description = self.entity_description
        if isinstance(description, AbodeSensorDescription):
            self._attr_native_value = description.value_fn(self._device)
            self._attr_native_unit_of_measurement = (
                description.native_unit_of_measurement_fn(self._device)
            )


class AbodeConnectionStatusSensor(SensorEntity):
    """Sensor reporting Abode connection status."""

    _attr_icon = "mdi:lan-connect"
    _attr_should_poll = True
    _unique_id: str

    def __init__(self, data: AbodeSystem, unique_id: str) -> None:
        """Initialize the connection status sensor."""
        self._data = data
        self._unique_id = unique_id
        self._attr_unique_id = unique_id
        self._attr_name = "Abode Connection Status"
        self._attr_native_value = data.abode.connection_status
        self._attr_extra_state_attributes: dict[str, str] = {}
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, f"{data.panel_mac}-system")},
            name="Abode System",
            manufacturer="Abode",
        )

    async def async_update(self) -> None:
        """Update connection status."""
        self._attr_native_value = self._data.abode.connection_status
        if (last_error := self._data.abode.last_error) is not None:
            self._attr_extra_state_attributes = {"last_error": last_error}
        else:
            self._attr_extra_state_attributes = {}
