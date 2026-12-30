"""Tests for the in-place unique_id and device identifier migration."""

from __future__ import annotations

import logging
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from homeassistant.components.switch import DOMAIN as SWITCH_DOMAIN
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import CONF_PASSWORD, CONF_USERNAME
from homeassistant.core import HomeAssistant
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.setup import async_setup_component
from pytest_homeassistant.common import MockConfigEntry

from custom_components.abode_security.const import CONF_POLLING, DOMAIN
from custom_components.abode_security.helpers import (
    alarm_switch_entity_id,
    manual_alarm_type_for_entity,
)
from custom_components.abode_security.registry_migration import (
    async_migrate_registry,
)

from .common import register_alarm_switch

MAC_A = "aabbccddeeff"
MAC_B = "112233445566"
PANIC_ENTITY_ID = "switch.abode_alarm_panic_alarm"


def _entry(hass: HomeAssistant, username: str = "a@example.com") -> MockConfigEntry:
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id=username,
        data={CONF_USERNAME: username, CONF_PASSWORD: "pw", CONF_POLLING: False},
    )
    entry.add_to_hass(hass)
    return entry


def _switch(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    unique_id: str,
    object_id: str,
    device_id: str | None = None,
) -> str:
    registered = er.async_get(hass).async_get_or_create(
        domain="switch",
        platform=DOMAIN,
        unique_id=unique_id,
        suggested_object_id=object_id,
        config_entry=entry,
        device_id=device_id,
    )
    entity_id: str = registered.entity_id
    return entity_id


def _device(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    *identifiers: tuple[str, str],
) -> dr.DeviceEntry:
    return dr.async_get(hass).async_get_or_create(
        config_entry_id=entry.entry_id, identifiers=set(identifiers)
    )


def _our_warnings(caplog: pytest.LogCaptureFixture) -> list[str]:
    """Warnings from this integration; HA's registry logs entity_ids too."""
    return [
        r.getMessage()
        for r in caplog.records
        if r.levelno == logging.WARNING
        and r.name.startswith("custom_components.abode_security")
    ]


async def test_rename_keeps_entity_id_and_customisations(hass: HomeAssistant) -> None:
    entry = _entry(hass)
    entity_reg = er.async_get(hass)
    garage = ar.async_get(hass).async_create("Garage")
    entity_id = _switch(
        hass, entry, "area_1-manual-alarm-panic", "abode_alarm_panic_alarm"
    )
    entity_reg.async_update_entity(entity_id, name="Custom", area_id=garage.id)

    await async_migrate_registry(hass, entry, MAC_A, set())

    migrated = entity_reg.async_get(PANIC_ENTITY_ID)
    assert migrated is not None
    assert migrated.unique_id == f"{MAC_A}-manual-alarm-panic"
    assert migrated.name == "Custom"
    assert migrated.area_id == garage.id


async def test_second_run_changes_nothing(hass: HomeAssistant) -> None:
    entry = _entry(hass)
    panel = _device(hass, entry, (DOMAIN, "area_1"))
    _switch(hass, entry, "area_1-test-mode", "abode_alarm_test_mode", panel.id)
    _switch(hass, entry, "7", "abode_automation", None)
    await async_migrate_registry(hass, entry, MAC_A, {"7"})

    entity_reg = er.async_get(hass)
    device_reg = dr.async_get(hass)
    with (
        patch.object(
            entity_reg, "async_update_entity", wraps=entity_reg.async_update_entity
        ) as update_entity,
        patch.object(
            device_reg, "async_update_device", wraps=device_reg.async_update_device
        ) as update_device,
    ):
        await async_migrate_registry(hass, entry, MAC_A, {"7"})

    update_entity.assert_not_called()
    update_device.assert_not_called()
    device = device_reg.async_get(panel.id)
    assert device is not None
    assert device.identifiers == {(DOMAIN, MAC_A)}


async def test_two_accounts_get_distinct_unique_ids(hass: HomeAssistant) -> None:
    """The registry holds one `area_1-test-mode` at a time, so seed B after A."""
    entry_a = _entry(hass, "a@example.com")
    entry_b = _entry(hass, "b@example.com")
    entity_reg = er.async_get(hass)
    entity_a = _switch(hass, entry_a, "area_1-test-mode", "a_test_mode")
    await async_migrate_registry(hass, entry_a, MAC_A, set())
    entity_b = _switch(hass, entry_b, "area_1-test-mode", "b_test_mode")
    await async_migrate_registry(hass, entry_b, MAC_B, set())

    migrated_a = entity_reg.async_get(entity_a)
    migrated_b = entity_reg.async_get(entity_b)
    assert migrated_a is not None
    assert migrated_b is not None
    assert migrated_a.unique_id == f"{MAC_A}-test-mode"
    assert migrated_b.unique_id == f"{MAC_B}-test-mode"
    assert migrated_a.config_entry_id == entry_a.entry_id
    assert migrated_b.config_entry_id == entry_b.entry_id


async def test_device_identifiers_renamed_in_place(hass: HomeAssistant) -> None:
    entry = _entry(hass)
    device_reg = dr.async_get(hass)
    panel = _device(hass, entry, (DOMAIN, "area_1"))
    system = _device(hass, entry, (DOMAIN, "abode_system"))
    pir = _device(hass, entry, (DOMAIN, "SR:PIR"), ("other_domain", "SR:PIR"))
    entity_id = _switch(
        hass, entry, "area_1-test-mode", "abode_alarm_test_mode", panel.id
    )

    await async_migrate_registry(hass, entry, MAC_A, set())

    migrated_panel = device_reg.async_get(panel.id)
    migrated_system = device_reg.async_get(system.id)
    migrated_pir = device_reg.async_get(pir.id)
    assert migrated_panel is not None
    assert migrated_system is not None
    assert migrated_pir is not None
    assert migrated_panel.identifiers == {(DOMAIN, MAC_A)}
    assert migrated_system.identifiers == {(DOMAIN, f"{MAC_A}-system")}
    assert migrated_pir.identifiers == {
        (DOMAIN, f"{MAC_A}-SR:PIR"),
        ("other_domain", "SR:PIR"),
    }
    assert len(dr.async_entries_for_config_entry(device_reg, entry.entry_id)) == 3
    entity = er.async_get(hass).async_get(entity_id)
    assert entity is not None
    assert entity.device_id == panel.id


async def test_entity_collision_is_logged_and_skipped(
    hass: HomeAssistant, caplog: pytest.LogCaptureFixture
) -> None:
    entry = _entry(hass)
    old = _switch(hass, entry, "area_1-manual-alarm-panic", "old_panic")
    new = _switch(hass, entry, f"{MAC_A}-manual-alarm-panic", "new_panic")

    with caplog.at_level(logging.WARNING):
        await async_migrate_registry(hass, entry, MAC_A, set())

    old_entry = er.async_get(hass).async_get(old)
    assert old_entry is not None
    assert old_entry.unique_id == "area_1-manual-alarm-panic"
    warnings = _our_warnings(caplog)
    assert any(old in w and new in w for w in warnings), warnings


async def test_device_collision_is_logged_and_skipped(
    hass: HomeAssistant, caplog: pytest.LogCaptureFixture
) -> None:
    entry = _entry(hass)
    old = _device(hass, entry, (DOMAIN, "area_1"))
    _device(hass, entry, (DOMAIN, MAC_A))

    with caplog.at_level(logging.WARNING):
        await async_migrate_registry(hass, entry, MAC_A, set())

    old_device = dr.async_get(hass).async_get(old.id)
    assert old_device is not None
    assert old_device.identifiers == {(DOMAIN, "area_1")}
    warnings = _our_warnings(caplog)
    assert any(old.id in w for w in warnings), warnings


async def test_automation_switch_matched_by_the_accounts_automation_ids(
    hass: HomeAssistant,
) -> None:
    entry = _entry(hass)
    entity_id = _switch(hass, entry, "7", "abode_automation")
    entity_reg = er.async_get(hass)

    await async_migrate_registry(hass, entry, MAC_A, set())
    untouched = entity_reg.async_get(entity_id)
    assert untouched is not None
    assert untouched.unique_id == "7"

    await async_migrate_registry(hass, entry, MAC_A, {"7"})
    migrated = entity_reg.async_get(entity_id)
    assert migrated is not None
    assert migrated.unique_id == f"{MAC_A}-automation-7"


async def test_only_switches_are_renamed(hass: HomeAssistant) -> None:
    """The connection sensor's legacy ids belong to sensor.py's migration."""
    entry = _entry(hass)
    sensor = er.async_get(hass).async_get_or_create(
        domain="sensor",
        platform=DOMAIN,
        unique_id="area_1-connection-status",
        config_entry=entry,
    )

    await async_migrate_registry(hass, entry, MAC_A, set())

    after = er.async_get(hass).async_get(sensor.entity_id)
    assert after is not None
    assert after.unique_id == "area_1-connection-status"


async def test_action_target_still_resolves_after_migration(
    hass: HomeAssistant,
) -> None:
    """Targets find the switch by suffix, so the prefix rename keeps them."""
    entry = _entry(hass)
    register_alarm_switch(
        hass, entry, "PANIC", entity_id=PANIC_ENTITY_ID, unique_id_prefix="area_1"
    )
    assert alarm_switch_entity_id(hass, entry.entry_id, "PANIC") == PANIC_ENTITY_ID

    await async_migrate_registry(hass, entry, MAC_A, set())

    migrated = er.async_get(hass).async_get(PANIC_ENTITY_ID)
    assert migrated is not None
    assert migrated.unique_id == f"{MAC_A}-manual-alarm-panic"
    assert alarm_switch_entity_id(hass, entry.entry_id, "PANIC") == PANIC_ENTITY_ID
    assert manual_alarm_type_for_entity(hass, PANIC_ENTITY_ID) == "PANIC"


@pytest.mark.usefixtures("mock_abode")
async def test_setup_migrates_before_platforms_register(hass: HomeAssistant) -> None:
    """An old-format entity is renamed, not duplicated, by entry setup."""
    entry = _entry(hass, "user@email.com")
    entity_id = _switch(hass, entry, "area_1-test-mode", "my_test_mode")
    mock_sio = MagicMock()
    mock_sio.SocketIO.return_value.stop = AsyncMock()

    with (
        patch("custom_components.abode_security.PLATFORMS", [SWITCH_DOMAIN]),
        patch("custom_components.abode_security.abode.event_controller.sio", mock_sio),
    ):
        assert await async_setup_component(hass, DOMAIN, {})
        await hass.async_block_till_done()

    entity_reg = er.async_get(hass)
    migrated = entity_reg.async_get(entity_id)
    assert migrated is not None
    assert migrated.unique_id == "test_alarm_uuid-test-mode"
    test_mode_entities = [
        e.entity_id
        for e in er.async_entries_for_config_entry(entity_reg, entry.entry_id)
        if e.unique_id.endswith("-test-mode")
    ]
    assert test_mode_entities == [entity_id]


async def test_setup_retries_without_an_alarm_panel(
    hass: HomeAssistant, mock_abode: MagicMock
) -> None:
    """No panel MAC means no safe ids: retry rather than register anything."""
    mock_abode.get_alarm.return_value = None
    entry = _entry(hass, "user@email.com")
    old = _switch(hass, entry, "area_1-test-mode", "my_test_mode")

    with patch("custom_components.abode_security.PLATFORMS", [SWITCH_DOMAIN]):
        assert await async_setup_component(hass, DOMAIN, {})
        await hass.async_block_till_done()

    assert entry.state is ConfigEntryState.SETUP_RETRY
    untouched = er.async_get(hass).async_get(old)
    assert untouched is not None
    assert untouched.unique_id == "area_1-test-mode"
