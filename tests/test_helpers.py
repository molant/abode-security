"""Tests for the per-account lookups in helpers.py."""

from __future__ import annotations

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.abode_security.const import DOMAIN
from custom_components.abode_security.helpers import (
    alarm_type_from_unique_id,
    find_abode_alarm_panel,
    loaded_abode_entries,
    resolve_entry,
)

from .common import register_abode_panel


def _entry(
    hass: HomeAssistant,
    state: ConfigEntryState = ConfigEntryState.LOADED,
    domain: str = DOMAIN,
) -> MockConfigEntry:
    entry = MockConfigEntry(domain=domain, state=state)
    entry.add_to_hass(hass)
    return entry


class TestResolveEntry:
    async def test_id_of_loaded_entry_returns_it(self, hass: HomeAssistant) -> None:
        entry = _entry(hass)
        _entry(hass)
        assert resolve_entry(hass, entry.entry_id) is entry

    async def test_id_of_retrying_entry_returns_none(self, hass: HomeAssistant) -> None:
        entry = _entry(hass, ConfigEntryState.SETUP_RETRY)
        assert resolve_entry(hass, entry.entry_id) is None

    async def test_id_of_other_domain_returns_none(self, hass: HomeAssistant) -> None:
        other = _entry(hass, domain="other_domain")
        assert resolve_entry(hass, other.entry_id) is None

    async def test_unknown_id_returns_none(self, hass: HomeAssistant) -> None:
        _entry(hass)
        assert resolve_entry(hass, "no-such-entry") is None

    async def test_none_with_one_loaded_entry_returns_it(
        self, hass: HomeAssistant
    ) -> None:
        entry = _entry(hass)
        _entry(hass, ConfigEntryState.NOT_LOADED)
        assert resolve_entry(hass, None) is entry

    async def test_none_with_two_loaded_entries_returns_none(
        self, hass: HomeAssistant
    ) -> None:
        _entry(hass)
        _entry(hass)
        assert resolve_entry(hass, None) is None

    async def test_none_with_no_loaded_entry_returns_none(
        self, hass: HomeAssistant
    ) -> None:
        _entry(hass, ConfigEntryState.SETUP_RETRY)
        assert resolve_entry(hass, None) is None


async def test_loaded_abode_entries_lists_only_loaded_abode_entries(
    hass: HomeAssistant,
) -> None:
    a = _entry(hass)
    b = _entry(hass)
    _entry(hass, ConfigEntryState.SETUP_RETRY)
    _entry(hass, domain="other_domain")
    assert loaded_abode_entries(hass) == [a, b]


class TestFindAbodeAlarmPanelByEntry:
    async def test_returns_the_entrys_own_panel(self, hass: HomeAssistant) -> None:
        """A is registered first, so a lookup that ignores the entry finds A."""
        a = _entry(hass)
        b = _entry(hass)
        register_abode_panel(hass, a, "alarm_control_panel.abode_alarm")
        register_abode_panel(hass, b, "alarm_control_panel.abode_alarm_b")
        hass.states.async_set("alarm_control_panel.abode_alarm", "disarmed")
        hass.states.async_set("alarm_control_panel.abode_alarm_b", "armed_home")

        state = find_abode_alarm_panel(hass, entry_id=b.entry_id)

        assert state is not None
        assert state.entity_id == "alarm_control_panel.abode_alarm_b"

    async def test_no_prefix_fallback_for_an_entry(self, hass: HomeAssistant) -> None:
        """Only A's panel exists: B gets None, never A's panel."""
        a = _entry(hass)
        b = _entry(hass)
        register_abode_panel(hass, a, "alarm_control_panel.abode_alarm")
        hass.states.async_set("alarm_control_panel.abode_alarm", "disarmed")
        hass.states.async_set("alarm_control_panel.abode_unregistered", "disarmed")

        assert find_abode_alarm_panel(hass, entry_id=b.entry_id) is None

    async def test_registered_panel_without_state_returns_none(
        self, hass: HomeAssistant
    ) -> None:
        a = _entry(hass)
        register_abode_panel(hass, a)
        assert find_abode_alarm_panel(hass, entry_id=a.entry_id) is None


@pytest.mark.parametrize(
    ("unique_id", "expected"),
    [
        ("area_1-manual-alarm-panic", "PANIC"),
        ("aabbccddeeff-manual-alarm-silent_panic", "SILENT_PANIC"),
        ("area_1-manual-alarm-smoke", "SMOKE"),
        ("area_1-alarm", None),
        (None, None),
    ],
)
def test_alarm_type_from_unique_id(unique_id: str | None, expected: str | None) -> None:
    """Either unique_id format; the type is returned whether triggerable or not."""
    assert alarm_type_from_unique_id(unique_id) == expected
