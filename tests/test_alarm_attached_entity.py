"""Unit tests for the shared alarm-attached entity base and device identifiers.

These tests construct entities directly without `hass`.

Regression coverage for issue #8: `AbodeTestModeSwitch.device_info` previously
omitted `sw_version`, drifting from the other two alarm-attached switches.
"""

from __future__ import annotations

from unittest.mock import MagicMock

from homeassistant.helpers.device_registry import DeviceInfo

from custom_components.abode_security.alarm_control_panel import AbodeAlarm
from custom_components.abode_security.const import DOMAIN
from custom_components.abode_security.sensor import AbodeConnectionStatusSensor
from custom_components.abode_security.switch import (
    AbodeCMSSettingSwitch,
    AbodeManualAlarmSwitch,
    AbodeSwitch,
    AbodeTestModeSwitch,
)

from .test_constants import PANEL_MAC

ALARM_ID = "area_1"
ALARM_TYPE = "Alarm"
ALARM_NAME = "Abode Alarm"


def _make_alarm() -> MagicMock:
    alarm = MagicMock()
    alarm.id = ALARM_ID
    alarm.type = ALARM_TYPE
    alarm.name = ALARM_NAME
    return alarm


def _make_data() -> MagicMock:
    data = MagicMock()
    data.polling = False
    data.panel_mac = PANEL_MAC
    return data


def _assert_canonical_alarm_device_info(info: DeviceInfo | None, label: str) -> None:
    assert info is not None, f"{label}: device_info missing"
    assert info.identifiers == {(DOMAIN, PANEL_MAC)}, label
    assert info.manufacturer == "Abode", label
    assert info.model == ALARM_TYPE, label
    assert info.name == ALARM_NAME, label
    assert info.sw_version == "1.0.0", (
        f"{label}: device_info must include sw_version (issue #8)"
    )


def test_alarm_attached_device_info_consistent_manual_alarm() -> None:
    """AbodeManualAlarmSwitch.device_info exposes the canonical alarm shape."""
    switch = AbodeManualAlarmSwitch(_make_data(), _make_alarm(), "PANIC")
    _assert_canonical_alarm_device_info(switch.device_info, "manual_alarm")


def test_alarm_attached_device_info_consistent_cms() -> None:
    """AbodeCMSSettingSwitch instances expose the canonical alarm shape."""
    switch = AbodeCMSSettingSwitch(
        _make_data(),
        _make_alarm(),
        name="Monitoring Active",
        icon="mdi:shield-check",
        getter_name="get_monitoring_active",
        setter_name="set_monitoring_active",
    )
    _assert_canonical_alarm_device_info(switch.device_info, "cms_monitoring_active")


def test_alarm_attached_device_info_consistent_test_mode() -> None:
    """AbodeTestModeSwitch.device_info must include sw_version (issue #8 regression)."""
    switch = AbodeTestModeSwitch(_make_data(), _make_alarm())
    _assert_canonical_alarm_device_info(switch.device_info, "test_mode")


def test_alarm_panel_shares_the_alarm_attached_device() -> None:
    """The panel entity and the alarm-attached switches land on one device."""
    panel = AbodeAlarm(_make_data(), _make_alarm())
    assert panel.device_info is not None
    assert panel.device_info.identifiers == {(DOMAIN, PANEL_MAC)}


def test_abode_device_identifier_is_prefixed_with_panel_mac() -> None:
    """Abode device ids such as `SR:PIR` repeat across accounts."""
    device = MagicMock()
    device.id = "SR:PIR"
    device.type = "Motion Camera"
    device.name = "Built-in motion"
    switch = AbodeSwitch(_make_data(), device)
    assert switch.device_info is not None
    assert switch.device_info.identifiers == {(DOMAIN, f"{PANEL_MAC}-SR:PIR")}


def test_connection_status_device_identifier_is_per_panel() -> None:
    sensor = AbodeConnectionStatusSensor(_make_data(), "uid-connection-status")
    assert sensor.device_info is not None
    assert sensor.device_info.identifiers == {(DOMAIN, f"{PANEL_MAC}-system")}
