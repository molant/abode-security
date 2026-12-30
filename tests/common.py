"""Common methods used across tests for Abode Security."""

from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import CONF_PASSWORD, CONF_USERNAME
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.setup import async_setup_component
from pytest_homeassistant.common import MockConfigEntry

from custom_components.abode_security import DOMAIN
from custom_components.abode_security.const import CONF_POLLING
from custom_components.abode_security.scheduling.store import SchedulesStore
from custom_components.abode_security.shared_runtime import (
    DATA_SHARED,
    MigrationsStore,
    SharedRuntime,
)

# (username, password) of each mock server account, account 1 first.
MOCK_ACCOUNTS = (
    ("test@example.com", "testpassword"),
    ("test2@example.com", "testpassword2"),
)


def install_shared_runtime(
    hass: HomeAssistant, *, action_manager, config_store, trigger
) -> SharedRuntime:
    """Put a SharedRuntime in hass.data without setting up an entry."""
    shared = SharedRuntime(
        action_manager=action_manager,
        trigger=trigger,
        config_store=config_store,
        migrations=MigrationsStore(hass),
        unsub_purge=None,
    )
    hass.data[DATA_SHARED] = shared
    return shared


def make_schedules_store(
    hass: HomeAssistant,
    entry_id: str = "test-entry",
    migrations: MigrationsStore | None = None,
) -> SchedulesStore:
    """Build one account's SchedulesStore, by default with a fresh marker."""
    return SchedulesStore(hass, entry_id, migrations or MigrationsStore(hass))


def register_abode_panel(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    entity_id: str = "alarm_control_panel.abode_alarm",
) -> None:
    """Register an Abode alarm panel entity that belongs to ``entry``."""
    domain, object_id = entity_id.split(".", 1)
    registered = er.async_get(hass).async_get_or_create(
        domain=domain,
        platform=DOMAIN,
        unique_id=f"{entry.entry_id}-{object_id}",
        suggested_object_id=object_id,
        config_entry=entry,
    )
    assert registered.entity_id == entity_id


def register_alarm_switch(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    alarm_type: str = "PANIC",
    entity_id: str | None = None,
    unique_id_prefix: str | None = None,
) -> str:
    """Register ``entry``'s manual-alarm switch of ``alarm_type``; return its id.

    The unique_id prefix defaults to the entry id so two entries never collide.
    """
    prefix = unique_id_prefix or entry.entry_id
    object_id = (
        entity_id.split(".", 1)[1]
        if entity_id
        else f"{prefix}_{alarm_type.lower()}_alarm"
    )
    registered = er.async_get(hass).async_get_or_create(
        domain="switch",
        platform=DOMAIN,
        unique_id=f"{prefix}-manual-alarm-{alarm_type.lower()}",
        suggested_object_id=object_id,
        config_entry=entry,
    )
    if entity_id is not None:
        assert registered.entity_id == entity_id
    return registered.entity_id


def target(
    entry_id: str, alarm_type: str | None = "PANIC", modes: list[str] | None = None
) -> dict[str, Any]:
    """Build an action target dict as the WebSocket API and manager take it."""
    return {
        "config_entry_id": entry_id,
        "alarm_type": alarm_type,
        "modes": modes if modes is not None else ["away"],
    }


def install_loaded_entry(
    hass: HomeAssistant,
    *,
    schedule_manager=None,
    mode_changer=None,
    state: ConfigEntryState = ConfigEntryState.LOADED,
    **entry_kwargs: Any,
) -> MockConfigEntry:
    """Add an entry (LOADED by default) whose runtime_data is the schedule stack.

    ``entry_kwargs`` (title, data, ...) go to MockConfigEntry.
    """
    entry = MockConfigEntry(domain=DOMAIN, state=state, **entry_kwargs)
    entry.add_to_hass(hass)
    entry.runtime_data = SimpleNamespace(
        schedule_manager=schedule_manager, mode_changer=mode_changer
    )
    return entry


def load_fixture(filename: str, integration: str = "abode_security") -> str:  # noqa: ARG001
    """Load a fixture file."""
    fixtures_path = Path(__file__).resolve().parent / "fixtures"
    fixture_file = fixtures_path / filename
    return fixture_file.read_text(encoding="utf-8")


async def setup_platform(
    hass: HomeAssistant,
    platform: str,
    *,
    data: dict[str, Any] | None = None,
    options: dict[str, Any] | None = None,
) -> MockConfigEntry:
    """Set up the Abode Security platform."""
    mock_entry = MockConfigEntry(
        domain=DOMAIN,
        data={
            CONF_USERNAME: "user@email.com",
            CONF_PASSWORD: "password",
            CONF_POLLING: False,
            **(data or {}),
        },
        options=options or {},
    )
    mock_entry.add_to_hass(hass)

    # SocketIO.stop() is now async; configure the mock so await stop() works
    # inside EventController.stop() during test teardown.
    mock_sio = MagicMock()
    mock_sio.SocketIO.return_value.stop = AsyncMock()

    with (
        patch("custom_components.abode_security.PLATFORMS", [platform]),
        patch("custom_components.abode_security.abode.event_controller.sio", mock_sio),
    ):
        assert await async_setup_component(hass, DOMAIN, {})
    await hass.async_block_till_done()

    return mock_entry
