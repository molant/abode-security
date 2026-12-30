"""Service routing across several Abode accounts.

Each entry gets its own Mock client rather than the ``mock_abode`` fixture,
which patches the one ``Client`` class and would let every entry share a mock.
"""

from __future__ import annotations

from collections.abc import Generator
from typing import Any
from unittest.mock import AsyncMock, Mock, patch

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from pytest_homeassistant.common import MockConfigEntry

from custom_components.abode_security.const import DOMAIN
from custom_components.abode_security.services import (
    SERVICE_ACKNOWLEDGE_ALARM,
    SERVICE_CAPTURE_IMAGE,
    SERVICE_DISABLE_TEST_MODE,
    SERVICE_DISMISS_ALARM,
    SERVICE_ENABLE_TEST_MODE,
    SERVICE_SETTINGS,
    SERVICE_TRIGGER_ALARM,
    SERVICE_TRIGGER_AUTOMATION,
    setup_services,
)

# Service -> (call data, the mock on one account's runtime that it must await).
ACCOUNT_SERVICES: dict[str, tuple[dict[str, Any], str]] = {
    SERVICE_SETTINGS: ({"setting": "beeper_mute", "value": "1"}, "abode.set_setting"),
    SERVICE_TRIGGER_ALARM: ({"alarm_type": "PANIC"}, "alarm.trigger_manual_alarm"),
    SERVICE_ACKNOWLEDGE_ALARM: (
        {"timeline_id": "1"},
        "abode.acknowledge_timeline_event",
    ),
    SERVICE_DISMISS_ALARM: ({"timeline_id": "1"}, "abode.dismiss_timeline_event"),
    SERVICE_ENABLE_TEST_MODE: ({}, "set_test_mode"),
    SERVICE_DISABLE_TEST_MODE: ({}, "set_test_mode"),
}


def _runtime(entity_ids: set[str]) -> Mock:
    """Build one account's runtime_data with its own client mocks."""
    alarm = Mock(trigger_manual_alarm=AsyncMock())
    abode = Mock(
        set_setting=AsyncMock(),
        acknowledge_timeline_event=AsyncMock(),
        dismiss_timeline_event=AsyncMock(),
    )
    abode.get_alarm.return_value = alarm
    return Mock(
        abode=abode, alarm=alarm, set_test_mode=AsyncMock(), entity_ids=entity_ids
    )


def _awaited(runtime: Mock, path: str) -> AsyncMock:
    target: Any = runtime
    for name in path.split("."):
        target = getattr(target, name)
    return target  # type: ignore[no-any-return]


def _add_entry(
    hass: HomeAssistant,
    title: str,
    entity_ids: set[str] | None = None,
    state: ConfigEntryState = ConfigEntryState.LOADED,
) -> MockConfigEntry:
    entry = MockConfigEntry(domain=DOMAIN, state=state, title=title)
    entry.add_to_hass(hass)
    entry.runtime_data = _runtime(entity_ids or set())
    return entry


@pytest.fixture
def services(hass: HomeAssistant) -> Generator[None]:
    setup_services(hass)
    yield
    # Otherwise HA's shutdown unloads these entries through async_unload_entry,
    # which cannot await the Mock runtime.
    for entry in hass.config_entries.async_entries(DOMAIN):
        entry.mock_state(hass, ConfigEntryState.NOT_LOADED)


@pytest.mark.usefixtures("services")
@pytest.mark.parametrize("service", list(ACCOUNT_SERVICES))
async def test_config_entry_id_routes_to_that_account(
    hass: HomeAssistant, service: str
) -> None:
    entry_a = _add_entry(hass, "a@example.com")
    entry_b = _add_entry(hass, "b@example.com")
    data, path = ACCOUNT_SERVICES[service]

    await hass.services.async_call(
        DOMAIN,
        service,
        {**data, "config_entry_id": entry_b.entry_id},
        blocking=True,
    )

    _awaited(entry_b.runtime_data, path).assert_awaited_once()
    _awaited(entry_a.runtime_data, path).assert_not_called()


@pytest.mark.usefixtures("services")
@pytest.mark.parametrize("service", list(ACCOUNT_SERVICES))
async def test_two_accounts_without_config_entry_id_is_refused(
    hass: HomeAssistant, service: str
) -> None:
    entry_a = _add_entry(hass, "a@example.com")
    entry_b = _add_entry(hass, "b@example.com")
    data, path = ACCOUNT_SERVICES[service]

    with pytest.raises(ServiceValidationError) as err:
        await hass.services.async_call(DOMAIN, service, data, blocking=True)

    assert err.value.translation_key == "config_entry_required"
    _awaited(entry_a.runtime_data, path).assert_not_called()
    _awaited(entry_b.runtime_data, path).assert_not_called()


@pytest.mark.usefixtures("services")
@pytest.mark.parametrize("service", list(ACCOUNT_SERVICES))
async def test_one_account_without_config_entry_id_uses_it(
    hass: HomeAssistant, service: str
) -> None:
    entry = _add_entry(hass, "a@example.com")
    data, path = ACCOUNT_SERVICES[service]

    await hass.services.async_call(DOMAIN, service, data, blocking=True)

    _awaited(entry.runtime_data, path).assert_awaited_once()


@pytest.mark.usefixtures("services")
async def test_unknown_config_entry_id_is_not_loaded(hass: HomeAssistant) -> None:
    entry = _add_entry(hass, "a@example.com")

    with pytest.raises(ServiceValidationError) as err:
        await hass.services.async_call(
            DOMAIN,
            SERVICE_TRIGGER_ALARM,
            {"alarm_type": "PANIC", "config_entry_id": "no-such-entry"},
            blocking=True,
        )

    assert err.value.translation_key == "config_entry_not_loaded"
    entry.runtime_data.alarm.trigger_manual_alarm.assert_not_called()


@pytest.mark.usefixtures("services")
async def test_unloaded_config_entry_id_is_not_loaded(hass: HomeAssistant) -> None:
    _add_entry(hass, "a@example.com")
    unloaded = _add_entry(hass, "b@example.com", state=ConfigEntryState.NOT_LOADED)

    with pytest.raises(ServiceValidationError) as err:
        await hass.services.async_call(
            DOMAIN,
            SERVICE_TRIGGER_ALARM,
            {"alarm_type": "PANIC", "config_entry_id": unloaded.entry_id},
            blocking=True,
        )

    assert err.value.translation_key == "config_entry_not_loaded"


@pytest.mark.usefixtures("services")
@pytest.mark.parametrize("service", list(ACCOUNT_SERVICES))
async def test_no_loaded_account_is_not_loaded(
    hass: HomeAssistant, service: str
) -> None:
    data, _ = ACCOUNT_SERVICES[service]

    with pytest.raises(ServiceValidationError) as err:
        await hass.services.async_call(DOMAIN, service, data, blocking=True)

    assert err.value.translation_key == "config_entry_not_loaded"


@pytest.mark.usefixtures("services")
@pytest.mark.parametrize(
    ("service", "entity_id", "signal_prefix"),
    [
        (SERVICE_CAPTURE_IMAGE, "camera.b_cam", "abode_camera_capture_"),
        (
            SERVICE_TRIGGER_AUTOMATION,
            "switch.b_automation",
            "abode_trigger_automation_",
        ),
    ],
)
async def test_entity_services_reach_the_entity_on_any_account(
    hass: HomeAssistant, service: str, entity_id: str, signal_prefix: str
) -> None:
    _add_entry(hass, "a@example.com", {"camera.a_cam", "switch.a_automation"})
    _add_entry(hass, "b@example.com", {entity_id})

    with patch(
        "custom_components.abode_security.services.async_dispatcher_send"
    ) as send:
        await hass.services.async_call(
            DOMAIN, service, {"entity_id": entity_id}, blocking=True
        )

    send.assert_called_once_with(hass, f"{signal_prefix}{entity_id}")
