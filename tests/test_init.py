"""Tests for the Abode Security module."""

import asyncio
import logging
from datetime import timedelta
from http import HTTPStatus
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, Mock, patch

import pytest
from aiohttp import CookieJar
from homeassistant.components.alarm_control_panel import DOMAIN as ALARM_DOMAIN
from homeassistant.components.alarm_control_panel import (
    SCAN_INTERVAL as ALARM_SCAN_INTERVAL,
)
from homeassistant.config_entries import ConfigEntryDisabler, ConfigEntryState
from homeassistant.const import CONF_PASSWORD, CONF_USERNAME
from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.entity_platform import async_get_platforms
from homeassistant.util import dt as dt_util
from pytest_homeassistant.common import MockConfigEntry, async_fire_time_changed
from yarl import URL

from custom_components.abode_security import (
    _async_register_frontend,
    async_migrate_entry,
)
from custom_components.abode_security.abode.exceptions import (
    AuthenticationException as AbodeAuthenticationException,
)
from custom_components.abode_security.abode.exceptions import (
    Exception as AbodeException,
)
from custom_components.abode_security.abode.helpers import urls
from custom_components.abode_security.action_manager import STORAGE_KEY_V2
from custom_components.abode_security.const import (
    CONF_ENABLE_EVENTS,
    CONF_POLLING,
    CONF_POLLING_INTERVAL,
    CONF_RETRY_COUNT,
    DATA_FRONTEND_REGISTERED,
    DEFAULT_ENABLE_EVENTS,
    DEFAULT_RETRY_COUNT,
    DEFAULT_SNAPSHOT_RETENTION_DAYS,
    DOMAIN,
    REPAIR_ISSUE_CORRUPT_SCHEDULES,
    STORAGE_KEY_SCHEDULES,
)
from custom_components.abode_security.cookie_store import CookieStore
from custom_components.abode_security.scheduling.manager import ScheduleManager
from custom_components.abode_security.services import SERVICE_SETTINGS
from custom_components.abode_security.shared_runtime import DATA_SHARED

from .common import setup_platform


async def test_change_settings(hass: HomeAssistant, mock_abode) -> None:
    """Test change_setting service."""
    await setup_platform(hass, ALARM_DOMAIN)

    await hass.services.async_call(
        DOMAIN,
        SERVICE_SETTINGS,
        {"setting": "confirm_snd", "value": "loud"},
        blocking=True,
    )
    await hass.async_block_till_done()
    mock_abode.set_setting.assert_called_once()


async def test_add_unique_id(hass: HomeAssistant, mock_abode) -> None:
    """Test unique_id is set to the normalised Abode username."""
    del mock_abode  # Fixture dependency, not used directly
    mock_entry = await setup_platform(
        hass, ALARM_DOMAIN, data={CONF_USERNAME: "Test@Example.com"}
    )
    # Set unique_id to None to match previous config entries
    hass.config_entries.async_update_entry(entry=mock_entry, unique_id=None)
    await hass.async_block_till_done()

    assert mock_entry.unique_id is None

    await hass.config_entries.async_reload(mock_entry.entry_id)
    await hass.async_block_till_done()

    assert mock_entry.unique_id == "test@example.com"
    assert mock_entry.data[CONF_USERNAME] == "Test@Example.com"


def _v1_1_entry(unique_id: str | None, username: str) -> MockConfigEntry:
    return MockConfigEntry(
        domain=DOMAIN,
        unique_id=unique_id,
        data={CONF_USERNAME: username, CONF_PASSWORD: "password", CONF_POLLING: False},
        version=1,
        minor_version=1,
    )


async def test_migrate_entry_normalises_the_unique_id(hass: HomeAssistant) -> None:
    entry = _v1_1_entry("Test@Example.com", "Test@Example.com")
    entry.add_to_hass(hass)

    assert await async_migrate_entry(hass, entry)

    assert entry.unique_id == "test@example.com"
    assert entry.minor_version == 2
    assert entry.data[CONF_USERNAME] == "Test@Example.com"


async def test_migrate_entry_keeps_a_clashing_unique_id(
    hass: HomeAssistant, caplog: pytest.LogCaptureFixture
) -> None:
    """A duplicate account added before normalisation keeps its id and loads."""
    MockConfigEntry(
        domain=DOMAIN,
        unique_id="test@example.com",
        data={CONF_USERNAME: "test@example.com", CONF_PASSWORD: "password"},
        minor_version=2,
    ).add_to_hass(hass)
    entry = _v1_1_entry("Test@Example.com", "Test@Example.com")
    entry.add_to_hass(hass)

    with caplog.at_level(logging.WARNING, logger="custom_components.abode_security"):
        assert await async_migrate_entry(hass, entry)

    assert entry.unique_id == "Test@Example.com"
    assert entry.minor_version == 2
    assert "test@example.com" in caplog.text


async def test_backfill_leaves_a_clashing_missing_unique_id(
    hass: HomeAssistant, mock_abode
) -> None:
    """Setup's backfill must not undo the migration's clash guard."""
    del mock_abode  # Fixture dependency, not used directly
    MockConfigEntry(
        domain=DOMAIN,
        unique_id="test@example.com",
        data={CONF_USERNAME: "test@example.com", CONF_PASSWORD: "password"},
        minor_version=2,
        disabled_by=ConfigEntryDisabler.USER,
    ).add_to_hass(hass)
    entry = _v1_1_entry(None, "Test@Example.com")
    entry.add_to_hass(hass)

    await _setup_entry_again(hass, entry.entry_id)

    assert entry.state is ConfigEntryState.LOADED
    assert entry.unique_id is None
    assert entry.minor_version == 2


async def test_migrated_entry_still_finds_its_cookies(
    hass: HomeAssistant, mock_abode
) -> None:
    """The cookie file is keyed on the stored username, not the unique_id."""
    username = " Test@Example.com"
    entry = _v1_1_entry(username, username)
    entry.add_to_hass(hass)
    jar = CookieJar()
    jar.update_cookies({"uuid": "device"}, URL(urls.BASE))
    await CookieStore(hass, username).async_save(jar)

    with patch(
        "custom_components.abode_security.abode.client.Client",
        return_value=mock_abode,
    ) as client_cls:
        await _setup_entry_again(hass, entry.entry_id)

    assert entry.unique_id == "test@example.com"
    assert entry.minor_version == 2
    store = client_cls.call_args.kwargs["cookie_store"]
    restored = await store.async_load()
    assert restored.filter_cookies(URL(urls.BASE))["uuid"].value == "device"

    assert await hass.config_entries.async_remove(entry.entry_id)
    assert await CookieStore(hass, username)._store.async_load() is None


async def test_unload_entry(hass: HomeAssistant, mock_abode) -> None:
    """Test unloading the Abode Security entry."""
    mock_entry = await setup_platform(hass, ALARM_DOMAIN)

    assert await hass.config_entries.async_unload(mock_entry.entry_id)
    mock_abode.logout.assert_called_once()
    mock_abode.events.stop.assert_called_once()


async def _setup_entry_again(hass: HomeAssistant, entry_id: str) -> None:
    """Set an unloaded entry up again with the same patches setup_platform uses."""
    mock_sio = MagicMock()
    mock_sio.SocketIO.return_value.stop = AsyncMock()
    with (
        patch("custom_components.abode_security.PLATFORMS", [ALARM_DOMAIN]),
        patch("custom_components.abode_security.abode.event_controller.sio", mock_sio),
    ):
        assert await hass.config_entries.async_setup(entry_id)
    await hass.async_block_till_done()


async def test_frontend_registered_once_across_reload(
    hass: HomeAssistant,
    mock_abode,  # noqa: ARG001
) -> None:
    """The sidebar panel and static route register once per process."""
    hass.http = Mock(async_register_static_paths=AsyncMock())
    with patch(
        "homeassistant.components.frontend.async_register_built_in_panel"
    ) as register_panel:
        mock_entry = await setup_platform(hass, ALARM_DOMAIN)
        assert await hass.config_entries.async_unload(mock_entry.entry_id)
        await _setup_entry_again(hass, mock_entry.entry_id)

    assert mock_entry.state is ConfigEntryState.LOADED
    register_panel.assert_called_once()
    hass.http.async_register_static_paths.assert_awaited_once()


async def test_panel_url_changes_with_the_bundle(
    hass: HomeAssistant, tmp_path: Path
) -> None:
    """Browsers cache the bundle by URL, so each build needs its own."""
    bundle = tmp_path / "abode-security-panel.js"

    async def registered_url(content: str) -> str:
        bundle.write_text(content)
        hass.data.pop(DATA_FRONTEND_REGISTERED, None)
        hass.http = Mock(async_register_static_paths=AsyncMock())
        with (
            patch("custom_components.abode_security.PANEL_BUNDLE", bundle),
            patch(
                "homeassistant.components.frontend.async_register_built_in_panel"
            ) as register_panel,
        ):
            await _async_register_frontend(hass)
        config = register_panel.call_args.kwargs["config"]
        return config["_panel_custom"]["module_url"]

    old = await registered_url("old build")
    new = await registered_url("new build")

    assert URL(old).path == "/abode_security_panel/abode-security-panel.js"
    assert URL(new).path == URL(old).path
    assert new != old
    assert await registered_url("old build") == old


async def test_frontend_registration_concurrent_calls_register_once(
    hass: HomeAssistant,
) -> None:
    """Two setups racing through the awaited static step register it once."""
    release = asyncio.Event()

    async def slow_register(_configs) -> None:
        await release.wait()

    hass.http = Mock(async_register_static_paths=AsyncMock(side_effect=slow_register))
    with patch(
        "homeassistant.components.frontend.async_register_built_in_panel"
    ) as register_panel:
        first = asyncio.ensure_future(_async_register_frontend(hass))
        second = asyncio.ensure_future(_async_register_frontend(hass))
        await asyncio.sleep(0)
        release.set()
        await asyncio.gather(first, second)

    hass.http.async_register_static_paths.assert_awaited_once()
    register_panel.assert_called_once()


async def test_frontend_registration_retried_after_failure(
    hass: HomeAssistant,
    mock_abode,  # noqa: ARG001
) -> None:
    """A failed panel registration is retried; the static route is not re-added."""
    hass.http = Mock(async_register_static_paths=AsyncMock())
    with patch(
        "homeassistant.components.frontend.async_register_built_in_panel",
        side_effect=[RuntimeError("boom"), None],
    ) as register_panel:
        mock_entry = await setup_platform(hass, ALARM_DOMAIN)
        assert mock_entry.state is ConfigEntryState.LOADED
        assert await hass.config_entries.async_unload(mock_entry.entry_id)
        await _setup_entry_again(hass, mock_entry.entry_id)

    assert register_panel.call_count == 2
    hass.http.async_register_static_paths.assert_awaited_once()


async def test_unload_quiesces_schedules_before_the_session(
    hass: HomeAssistant, mock_abode
) -> None:
    """The schedule manager must be shut down before the Abode session is.

    Otherwise an in-flight arm/disarm spends the rest of its retry window
    issuing panel commands against a logged-out session, and a failure that
    resolves inside that window still fires schedule_failed and raises the
    repair issue (#201).  Ordering is the whole point of the fix, so assert the
    order and not merely that shutdown was called.
    """
    mock_entry = await setup_platform(hass, ALARM_DOMAIN)

    order: list[str] = []
    real_shutdown = ScheduleManager.async_shutdown

    async def _tracked_shutdown(self: ScheduleManager) -> None:
        order.append("schedules")
        await real_shutdown(self)

    # Both are awaited with no arguments by async_unload_entry.
    mock_abode.events.stop.side_effect = lambda: order.append("events")
    mock_abode.logout.side_effect = lambda: order.append("logout")

    with patch.object(ScheduleManager, "async_shutdown", _tracked_shutdown):
        assert await hass.config_entries.async_unload(mock_entry.entry_id)

    assert order == ["schedules", "events", "logout"]


async def test_invalid_credentials(hass: HomeAssistant) -> None:
    """Test Abode Security credentials changing."""
    with patch(
        "custom_components.abode_security.abode.client.Client",
        side_effect=AbodeAuthenticationException(
            (HTTPStatus.BAD_REQUEST, "auth error")
        ),
    ):
        config_entry = await setup_platform(hass, ALARM_DOMAIN)
        await hass.async_block_till_done()

    assert config_entry.state is ConfigEntryState.SETUP_ERROR

    flows = hass.config_entries.flow.async_progress()
    assert len(flows) == 1
    assert flows[0]["step_id"] == "reauth_confirm"

    hass.config_entries.flow.async_abort(flows[0]["flow_id"])
    assert not hass.config_entries.flow.async_progress()


async def test_raise_config_entry_not_ready_when_offline(hass: HomeAssistant) -> None:
    """Config entry state is SETUP_RETRY when abode is offline."""
    with patch(
        "custom_components.abode_security.abode.client.Client",
        side_effect=AbodeException("any"),
    ):
        config_entry = await setup_platform(hass, ALARM_DOMAIN)
        await hass.async_block_till_done()

    assert config_entry.state is ConfigEntryState.SETUP_RETRY

    assert hass.config_entries.flow.async_progress() == []


async def test_purge_task_fires_after_daily_interval(
    hass: HomeAssistant, mock_abode: object
) -> None:
    """Daily purge callback invokes async_purge_old after the interval elapses."""
    del mock_abode
    purge_mock = AsyncMock(return_value=0)
    with patch("custom_components.abode_security.snapshot.async_purge_old", purge_mock):
        await setup_platform(hass, ALARM_DOMAIN)
        await hass.async_block_till_done()
        # Startup call already ran; reset so we only count the timer-fired call.
        purge_mock.reset_mock()

        async_fire_time_changed(hass, dt_util.utcnow() + timedelta(hours=25))
        await hass.async_block_till_done()

    purge_mock.assert_called_once()
    _kw = purge_mock.call_args.kwargs
    assert _kw["retention_days"] == DEFAULT_SNAPSHOT_RETENTION_DAYS


async def test_setup_reads_tuning_from_entry_options(
    hass: HomeAssistant, mock_abode: object
) -> None:
    """Options-flow values win over entry.data; NumberSelector floats become ints."""
    del mock_abode
    mock_entry = await setup_platform(
        hass,
        ALARM_DOMAIN,
        data={CONF_POLLING_INTERVAL: 45, CONF_RETRY_COUNT: 2},
        options={
            CONF_POLLING_INTERVAL: 90.0,
            CONF_ENABLE_EVENTS: False,
            CONF_RETRY_COUNT: 5.0,
        },
    )

    system = mock_entry.runtime_data
    assert system.polling_interval == 90
    assert isinstance(system.polling_interval, int)
    assert system.enable_events is False
    assert system.retry_count == 5
    assert isinstance(system.retry_count, int)


async def test_setup_builds_client_with_configured_retry_count(
    hass: HomeAssistant, mock_abode: Mock
) -> None:
    """The client gets the option at construction, before its first request."""
    with patch(
        "custom_components.abode_security.abode.client.Client",
        return_value=mock_abode,
    ) as client_class:
        await setup_platform(
            hass,
            ALARM_DOMAIN,
            data={CONF_RETRY_COUNT: 2},
            options={CONF_RETRY_COUNT: 5.0},
        )

    client_class.assert_called_once()
    assert client_class.call_args.kwargs["retry_count"] == 5


async def test_setup_falls_back_to_entry_data_then_defaults(
    hass: HomeAssistant, mock_abode: object
) -> None:
    """Entries without options keep their entry.data values, else the defaults."""
    del mock_abode
    mock_entry = await setup_platform(
        hass, ALARM_DOMAIN, data={CONF_POLLING_INTERVAL: 45}
    )

    system = mock_entry.runtime_data
    assert system.polling_interval == 45
    assert system.enable_events == DEFAULT_ENABLE_EVENTS
    assert system.retry_count == DEFAULT_RETRY_COUNT


async def test_setup_skips_non_finite_tuning_values(
    hass: HomeAssistant, mock_abode: object
) -> None:
    """A NaN or infinite option falls back to entry.data, then the default."""
    del mock_abode
    mock_entry = await setup_platform(
        hass,
        ALARM_DOMAIN,
        data={CONF_POLLING_INTERVAL: 45},
        options={
            CONF_POLLING_INTERVAL: float("nan"),
            CONF_RETRY_COUNT: float("inf"),
        },
    )

    assert mock_entry.state is ConfigEntryState.LOADED
    system = mock_entry.runtime_data
    assert system.polling_interval == 45
    assert system.retry_count == DEFAULT_RETRY_COUNT


@pytest.mark.parametrize(
    ("interval", "quiet_until", "refreshed_by"),
    [
        pytest.param(90, 85, 91, id="slower-than-ha-default"),
        pytest.param(15, 10, 16, id="faster-than-ha-default"),
    ],
)
async def test_devices_refresh_at_configured_polling_interval(
    hass: HomeAssistant,
    mock_abode: Mock,
    interval: int,
    quiet_until: int,
    refreshed_by: int,
) -> None:
    """In polling mode the option, not HA's 30 s default, times device refreshes."""
    refresh = AsyncMock()
    mock_abode.get_alarm.return_value.refresh = refresh
    await setup_platform(
        hass,
        ALARM_DOMAIN,
        data={CONF_POLLING: True},
        options={CONF_POLLING_INTERVAL: interval},
    )

    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=quiet_until))
    await hass.async_block_till_done(wait_background_tasks=True)
    refresh.assert_not_awaited()

    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=refreshed_by))
    await hass.async_block_till_done(wait_background_tasks=True)
    refresh.assert_awaited_once()


async def test_push_mode_keeps_default_platform_interval(
    hass: HomeAssistant, mock_abode: Mock
) -> None:
    """Without polling mode the option leaves HA's platform timer alone."""
    del mock_abode
    await setup_platform(
        hass,
        ALARM_DOMAIN,
        data={CONF_POLLING: False},
        options={CONF_POLLING_INTERVAL: 90},
    )

    (platform,) = async_get_platforms(hass, DOMAIN)
    assert platform.scan_interval == ALARM_SCAN_INTERVAL
    assert platform.scan_interval_seconds == ALARM_SCAN_INTERVAL.total_seconds()


async def test_disabling_events_polls_instead_of_push(
    hass: HomeAssistant, mock_abode: Mock
) -> None:
    """Enable Events off leaves SocketIO down and refreshes devices by polling."""
    refresh = AsyncMock()
    mock_abode.get_alarm.return_value.refresh = refresh
    await setup_platform(
        hass,
        ALARM_DOMAIN,
        data={CONF_POLLING: False},
        options={CONF_ENABLE_EVENTS: False, CONF_POLLING_INTERVAL: 90},
    )

    mock_abode.events.start.assert_not_called()

    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=85))
    await hass.async_block_till_done(wait_background_tasks=True)
    refresh.assert_not_awaited()

    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=91))
    await hass.async_block_till_done(wait_background_tasks=True)
    refresh.assert_awaited_once()


@pytest.mark.parametrize(
    ("polling", "push_starts"),
    [
        pytest.param(False, 1, id="push"),
        pytest.param(True, 0, id="polling-flag-wins"),
    ],
)
async def test_enabled_events_start_push_unless_polling(
    hass: HomeAssistant, mock_abode: Mock, polling: bool, push_starts: int
) -> None:
    """Enable Events on starts SocketIO, except for an entry set up to poll."""
    mock_entry = await setup_platform(
        hass,
        ALARM_DOMAIN,
        data={CONF_POLLING: polling},
        options={CONF_ENABLE_EVENTS: True},
    )

    assert mock_abode.events.start.call_count == push_starts
    assert mock_entry.runtime_data.polling is polling


async def test_purge_task_uses_configured_retention(
    hass: HomeAssistant, mock_abode: object
) -> None:
    """Purge reads the shared ConfigStore's retention at each run."""
    del mock_abode
    purge_mock = AsyncMock(return_value=0)
    with patch("custom_components.abode_security.snapshot.async_purge_old", purge_mock):
        await setup_platform(hass, ALARM_DOMAIN)
        await hass.data[DATA_SHARED].config_store.async_set(
            "snapshot_retention_days", 60
        )
        await hass.async_block_till_done()
        purge_mock.reset_mock()

        async_fire_time_changed(hass, dt_util.utcnow() + timedelta(hours=25))
        await hass.async_block_till_done()

    purge_mock.assert_called_once()
    assert purge_mock.call_args.kwargs["retention_days"] == 60


async def test_purge_timer_cancelled_on_unload(
    hass: HomeAssistant, mock_abode: object
) -> None:
    """Purge timer is cancelled when the config entry is unloaded."""
    del mock_abode
    purge_mock = AsyncMock(return_value=0)
    with patch("custom_components.abode_security.snapshot.async_purge_old", purge_mock):
        mock_entry = await setup_platform(hass, ALARM_DOMAIN)
        await hass.async_block_till_done()
        purge_mock.reset_mock()

        assert await hass.config_entries.async_unload(mock_entry.entry_id)
        await hass.async_block_till_done()

        # After unload the timer must not fire.
        async_fire_time_changed(hass, dt_util.utcnow() + timedelta(hours=25))
        await hass.async_block_till_done()

    purge_mock.assert_not_called()


async def test_failed_platform_unload_leaves_runtime_intact(
    hass: HomeAssistant, mock_abode, caplog: pytest.LogCaptureFixture
) -> None:
    """A failed platform unload must not tear the Abode runtime down.

    HA marks the entry FAILED_UNLOAD but its platforms keep holding live
    entities, so logging the session out, stopping the SocketIO stream or
    popping the runtime objects would leave those entities pointing at a dead
    session (#206).  The success path is covered by ``test_unload_entry`` and
    ``test_unload_quiesces_schedules_before_the_session``; the pair is what
    covers the gate.
    """
    mock_entry = await setup_platform(hass, ALARM_DOMAIN)
    shared_before = hass.data[DATA_SHARED]
    holders_before = set(shared_before.entry_ids)
    schedule_manager_before = mock_entry.runtime_data.schedule_manager
    assert schedule_manager_before is not None
    assert hass.states.get("alarm_control_panel.test_alarm") is not None

    shutdown = AsyncMock()
    with (
        patch.object(
            hass.config_entries, "async_unload_platforms", AsyncMock(return_value=False)
        ),
        patch.object(ScheduleManager, "async_shutdown", shutdown),
        caplog.at_level(logging.WARNING, logger="custom_components.abode_security"),
    ):
        assert not await hass.config_entries.async_unload(mock_entry.entry_id)

    assert mock_entry.state is ConfigEntryState.FAILED_UNLOAD
    assert "Platform unload failed" in caplog.text

    shutdown.assert_not_called()
    mock_abode.events.stop.assert_not_called()
    mock_abode.logout.assert_not_called()
    mock_abode.cleanup.assert_not_called()

    # The entity the fix exists for is still alive, and so is everything it
    # talks to — the entry still holds its shared reference and its own
    # schedule manager.
    assert hass.states.get("alarm_control_panel.test_alarm") is not None
    assert hass.data[DATA_SHARED] is shared_before
    assert shared_before.entry_ids == holders_before
    assert mock_entry.runtime_data.schedule_manager is schedule_manager_before
    assert hass.config_entries.async_get_entry(mock_entry.entry_id) is not None
    assert mock_entry.runtime_data is not None


async def test_removing_an_entry_after_a_failed_unload_tears_the_runtime_down(
    hass: HomeAssistant, mock_abode
) -> None:
    """Removal is the only exit from FAILED_UNLOAD short of a restart (#206).

    The entities go with the entry, so the runtime kept alive for them must not
    outlive it — otherwise a remove-then-re-add without a restart leaves a
    second schedule manager and SocketIO stream running alongside the new ones.
    """
    mock_entry = await setup_platform(hass, ALARM_DOMAIN)

    with patch.object(
        hass.config_entries, "async_unload_platforms", AsyncMock(return_value=False)
    ):
        assert not await hass.config_entries.async_unload(mock_entry.entry_id)

    assert mock_entry.state is ConfigEntryState.FAILED_UNLOAD
    # Pin the precondition: the runtime is still up at this point, so the
    # assertions below can only be satisfied by async_remove_entry.
    mock_abode.logout.assert_not_called()

    assert await hass.config_entries.async_remove(mock_entry.entry_id) == {
        "require_restart": True
    }
    await hass.async_block_till_done()

    mock_abode.events.stop.assert_called_once()
    mock_abode.logout.assert_called_once()
    mock_abode.cleanup.assert_called_once()
    assert DATA_SHARED not in hass.data

    # HA runs async_on_unload callbacks only on a successful unload — never on
    # this path — so the shared-runtime release has to cancel the purge timer.
    purge_mock = AsyncMock(return_value=0)
    with patch("custom_components.abode_security.snapshot.async_purge_old", purge_mock):
        async_fire_time_changed(hass, dt_util.utcnow() + timedelta(hours=25))
        await hass.async_block_till_done()
    purge_mock.assert_not_called()


async def test_removing_a_cleanly_unloaded_entry_is_a_no_op(
    hass: HomeAssistant, mock_abode, caplog: pytest.LogCaptureFixture
) -> None:
    """async_remove_entry must tolerate an entry whose runtime is already gone.

    A normal remove unloads first, which deletes ``runtime_data`` and empties
    hass.data, so the teardown helper runs a second time against nothing.
    """
    mock_entry = await setup_platform(hass, ALARM_DOMAIN)

    # ConfigEntry.async_remove swallows exceptions from async_remove_entry and
    # only logs them, so a helper that blew up on the already-empty runtime
    # would leave every other assertion here green.  Watch the log instead.
    with caplog.at_level(logging.ERROR, logger="homeassistant.config_entries"):
        assert await hass.config_entries.async_remove(mock_entry.entry_id) == {
            "require_restart": False
        }
        await hass.async_block_till_done()

    assert "Error calling entry remove callback" not in caplog.text
    mock_abode.logout.assert_called_once()
    assert not hasattr(mock_entry, "runtime_data")


async def test_removing_an_entry_whose_setup_failed_late_is_safe(
    hass: HomeAssistant, mock_abode, caplog: pytest.LogCaptureFixture
) -> None:
    """Removal after a setup that failed late tears nothing down twice.

    HA keeps ``runtime_data`` when ``async_unload`` short-circuits on a
    non-LOADED state, so the failed-setup branch tears the half-built runtime
    down itself — closing the aiohttp session — and drops ``runtime_data``.
    Removal then finds nothing; anything it raised would be swallowed by HA
    (#206).
    """
    with patch.object(
        hass.config_entries,
        "async_forward_entry_setups",
        AsyncMock(side_effect=RuntimeError("boom")),
    ):
        mock_entry = await setup_platform(hass, ALARM_DOMAIN)

    assert mock_entry.state is ConfigEntryState.SETUP_ERROR
    mock_abode.cleanup.assert_called_once()
    assert not hasattr(mock_entry, "runtime_data")

    with caplog.at_level(logging.ERROR, logger="homeassistant.config_entries"):
        await hass.config_entries.async_remove(mock_entry.entry_id)
        await hass.async_block_till_done()

    # Not just "it did not raise" — the teardown has to have run to completion.
    assert "Error calling entry remove callback" not in caplog.text
    mock_abode.cleanup.assert_called_once()
    assert DATA_SHARED not in hass.data


async def test_teardown_completes_when_the_abode_session_fails_to_close(
    hass: HomeAssistant, mock_abode, caplog: pytest.LogCaptureFixture
) -> None:
    """One failing teardown step must not strand the rest of the teardown.

    ``logout()`` only swallows ClientError/OSError, so a 429 from Abode's
    rate-limited API raises through.  On the async_remove_entry path HA swallows
    whatever escapes and deletes the entry anyway, so an abort there would leave
    a ghost runtime and purge timer with no exit short of a restart (#206).
    """
    mock_entry = await setup_platform(hass, ALARM_DOMAIN)
    mock_abode.logout.side_effect = AbodeException("rate limited")

    with patch.object(
        hass.config_entries, "async_unload_platforms", AsyncMock(return_value=False)
    ):
        assert not await hass.config_entries.async_unload(mock_entry.entry_id)

    with caplog.at_level(logging.WARNING, logger="custom_components.abode_security"):
        assert await hass.config_entries.async_remove(mock_entry.entry_id) == {
            "require_restart": True
        }
        await hass.async_block_till_done()

    assert "Error during Abode teardown: session logout" in caplog.text

    # Everything after the failing step still ran.
    mock_abode.cleanup.assert_called_once()
    assert DATA_SHARED not in hass.data

    purge_mock = AsyncMock(return_value=0)
    with patch("custom_components.abode_security.snapshot.async_purge_old", purge_mock):
        async_fire_time_changed(hass, dt_util.utcnow() + timedelta(hours=25))
        await hass.async_block_till_done()
    purge_mock.assert_not_called()


async def test_failed_setup_runs_the_full_teardown(
    hass: HomeAssistant, mock_abode
) -> None:
    """HA never unloads an entry whose setup raised, so setup tears down itself.

    Otherwise an entry stuck in SETUP_RETRY leaks a client session per retry
    and keeps the coordinator and purge timer alive after every other account
    unloads.
    """
    stop = AsyncMock()
    with (
        patch.object(
            ScheduleManager, "async_setup", AsyncMock(side_effect=RuntimeError("boom"))
        ),
        patch(
            "custom_components.abode_security.shared_runtime."
            "ActionTriggerCoordinator.async_stop",
            stop,
        ),
    ):
        mock_entry = await setup_platform(hass, ALARM_DOMAIN)

    assert mock_entry.state is ConfigEntryState.SETUP_ERROR
    assert DATA_SHARED not in hass.data
    stop.assert_awaited_once()
    mock_abode.logout.assert_awaited_once()
    mock_abode.cleanup.assert_awaited_once()


async def test_removing_an_entry_deletes_only_its_schedules_store(
    hass: HomeAssistant,
    mock_abode,  # noqa: ARG001
    hass_storage,
) -> None:
    """The account's own store goes; the legacy file never does."""
    hass_storage[STORAGE_KEY_SCHEDULES] = {
        "version": 1,
        "key": STORAGE_KEY_SCHEDULES,
        "data": {"schedules": {}},
    }
    mock_entry = await setup_platform(hass, ALARM_DOMAIN)
    per_entry_key = f"{STORAGE_KEY_SCHEDULES}.{mock_entry.entry_id}"
    assert per_entry_key in hass_storage
    issue_id = f"{REPAIR_ISSUE_CORRUPT_SCHEDULES}_{mock_entry.entry_id}"
    ir.async_create_issue(
        hass,
        DOMAIN,
        issue_id,
        is_fixable=False,
        severity=ir.IssueSeverity.ERROR,
        translation_key=REPAIR_ISSUE_CORRUPT_SCHEDULES,
    )

    await hass.config_entries.async_remove(mock_entry.entry_id)
    await hass.async_block_till_done()

    assert per_entry_key not in hass_storage
    assert STORAGE_KEY_SCHEDULES in hass_storage
    # Nothing would ever load this entry's store again to clear its issue.
    assert ir.async_get(hass).async_get_issue(DOMAIN, issue_id) is None


async def test_late_setup_failure_unloads_the_forwarded_platforms(
    hass: HomeAssistant, mock_abode
) -> None:
    """No entity is left holding the client the failed-setup teardown closes."""
    with patch(
        "custom_components.abode_security._enable_abode_entities",
        AsyncMock(side_effect=RuntimeError("boom")),
    ):
        mock_entry = await setup_platform(hass, ALARM_DOMAIN)

    assert mock_entry.state is ConfigEntryState.SETUP_ERROR
    mock_abode.cleanup.assert_awaited_once()
    state = hass.states.get("alarm_control_panel.test_alarm")
    assert state is None or state.state == "unavailable"


async def _setup_entries_without_platforms(
    hass: HomeAssistant, *entry_ids: str
) -> list[MockConfigEntry]:
    """Load several entries at once.

    They share the one mock_abode client, so platforms are not forwarded:
    their unique_ids would collide until Phase 6.
    """
    entries = [
        MockConfigEntry(
            domain=DOMAIN,
            entry_id=entry_id,
            data={
                CONF_USERNAME: f"{entry_id}@example.com",
                CONF_PASSWORD: "password",
                CONF_POLLING: False,
            },
        )
        for entry_id in entry_ids
    ]
    for entry in entries:
        entry.add_to_hass(hass)
    mock_sio = MagicMock()
    mock_sio.SocketIO.return_value.stop = AsyncMock()
    with (
        patch("custom_components.abode_security.PLATFORMS", []),
        patch("custom_components.abode_security.abode.event_controller.sio", mock_sio),
    ):
        for entry in entries:
            if entry.state is not ConfigEntryState.LOADED:
                assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    assert all(e.state is ConfigEntryState.LOADED for e in entries)
    return entries


async def test_unloading_one_of_two_entries_keeps_the_other_running(
    hass: HomeAssistant,
    mock_abode,  # noqa: ARG001
) -> None:
    """The shared coordinator and the other account's schedules stay up."""
    first, second = await _setup_entries_without_platforms(hass, "entry-a", "entry-b")
    shared = hass.data[DATA_SHARED]
    second_manager = second.runtime_data.schedule_manager
    stop = AsyncMock()
    shutdown = AsyncMock()
    with (
        patch.object(shared.trigger, "async_stop", stop),
        patch.object(second_manager, "async_shutdown", shutdown),
    ):
        assert await hass.config_entries.async_unload(first.entry_id)

    stop.assert_not_called()
    shutdown.assert_not_called()
    assert hass.data[DATA_SHARED] is shared
    assert shared.entry_ids == {second.entry_id}
    assert second.runtime_data.schedule_manager is second_manager

    assert await hass.config_entries.async_unload(second.entry_id)
    assert DATA_SHARED not in hass.data


def _seed_actions(hass_storage, actions: dict[str, list[str]]) -> None:
    """Store event-only actions, each targeting the named entries."""
    hass_storage[STORAGE_KEY_V2] = {
        "version": 1,
        "key": STORAGE_KEY_V2,
        "data": {
            "actions": {
                action_id: {
                    "id": action_id,
                    "name": action_id,
                    "sensor_entity_ids": ["binary_sensor.door"],
                    "targets": [
                        {"config_entry_id": e, "alarm_type": None, "modes": ["away"]}
                        for e in entry_ids
                    ],
                    "enabled": True,
                    "delay_seconds": 0,
                    "last_triggered": None,
                    "trigger_count": 0,
                }
                for action_id, entry_ids in actions.items()
            }
        },
    }


def _stored_targets(hass_storage, action_id: str) -> list[str]:
    record = hass_storage[STORAGE_KEY_V2]["data"]["actions"][action_id]
    return [t["config_entry_id"] for t in record["targets"]]


async def test_removing_one_of_two_entries_drops_its_action_targets(
    hass: HomeAssistant,
    mock_abode,  # noqa: ARG001
    hass_storage,
) -> None:
    _seed_actions(hass_storage, {"both": ["entry-a", "entry-b"], "only-b": ["entry-b"]})
    await _setup_entries_without_platforms(hass, "entry-a", "entry-b")

    await hass.config_entries.async_remove("entry-b")
    await hass.async_block_till_done()

    manager = hass.data[DATA_SHARED].action_manager
    both = await manager.async_get("both")
    assert [t.config_entry_id for t in both.targets] == ["entry-a"]
    only_b = await manager.async_get("only-b")
    assert only_b.targets == []
    assert only_b.enabled is False
    assert ir.async_get(hass).async_get_issue(DOMAIN, "action_no_targets_only-b")


async def test_removing_the_last_entry_drops_its_targets_on_disk(
    hass: HomeAssistant,
    mock_abode,  # noqa: ARG001
    hass_storage,
) -> None:
    """The shared runtime is gone by then, so the store is edited directly."""
    _seed_actions(hass_storage, {"both": ["entry-a", "entry-x"], "only-a": ["entry-a"]})
    await _setup_entries_without_platforms(hass, "entry-a")

    await hass.config_entries.async_remove("entry-a")
    await hass.async_block_till_done()

    assert DATA_SHARED not in hass.data
    assert _stored_targets(hass_storage, "both") == ["entry-x"]
    assert _stored_targets(hass_storage, "only-a") == []
    assert hass_storage[STORAGE_KEY_V2]["data"]["actions"]["only-a"]["enabled"] is False
    assert ir.async_get(hass).async_get_issue(DOMAIN, "action_no_targets_only-a")


async def test_config_set_retention_applies_at_the_next_purge(
    hass: HomeAssistant,
    mock_abode,  # noqa: ARG001
    hass_ws_client,
) -> None:
    """Retention is validated by config/set and read at each purge run."""
    purge_sync = Mock(return_value=0)
    with patch("custom_components.abode_security.snapshot._purge_old_sync", purge_sync):
        await setup_platform(hass, ALARM_DOMAIN)
        client = await hass_ws_client(hass)

        for msg_id, days in ((1, 0), (2, 366)):
            await client.send_json(
                {
                    "id": msg_id,
                    "type": "abode_security/config/set",
                    "snapshot_retention_days": days,
                }
            )
            assert not (await client.receive_json())["success"]

        await client.send_json(
            {
                "id": 3,
                "type": "abode_security/config/set",
                "snapshot_retention_days": 10,
            }
        )
        response = await client.receive_json()
        assert response["success"]
        assert response["result"]["snapshot_retention_days"] == 10
        await hass.async_block_till_done()
        purge_sync.reset_mock()

        async_fire_time_changed(hass, dt_util.utcnow() + timedelta(hours=25))
        await hass.async_block_till_done(wait_background_tasks=True)

    purge_sync.assert_called_once()
    # Called positionally through the executor: (snapshot_dir, retention_days, now)
    assert purge_sync.call_args.args[1] == 10
