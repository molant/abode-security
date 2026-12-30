"""Tests for the Abode Security config flow."""

from http import HTTPStatus
from unittest.mock import patch

import pytest
from aiohttp import CookieJar
from homeassistant.config_entries import SOURCE_USER, ConfigFlowResult
from homeassistant.const import CONF_PASSWORD, CONF_USERNAME
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from requests.exceptions import ConnectTimeout
from yarl import URL

from custom_components.abode_security.abode.exceptions import (
    AuthenticationException as AbodeAuthenticationException,
)
from custom_components.abode_security.abode.helpers import urls
from custom_components.abode_security.abode.helpers.errors import MFA_CODE_REQUIRED
from custom_components.abode_security.const import (
    CONF_DEBUG_LOGGING,
    CONF_POLLING,
    CONF_POLLING_INTERVAL,
    CONF_RETRY_COUNT,
    CONF_SNAPSHOT_RETENTION_DAYS,
    DOMAIN,
)
from custom_components.abode_security.cookie_store import CookieStore
from tests.common import MockConfigEntry

pytestmark = pytest.mark.usefixtures("mock_setup_entry")


async def _add_account(hass: HomeAssistant, username: str) -> ConfigFlowResult:
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    with patch("custom_components.abode_security.abode.client.Client"):
        return await hass.config_entries.flow.async_configure(
            result["flow_id"],
            user_input={CONF_USERNAME: username, CONF_PASSWORD: "password"},
        )


async def test_second_account_creates_an_entry(hass: HomeAssistant) -> None:
    """A different Abode login is a second account (#325)."""
    MockConfigEntry(
        domain=DOMAIN,
        unique_id="test@example.com",
        data={CONF_USERNAME: "test@example.com", CONF_PASSWORD: "password"},
    ).add_to_hass(hass)

    result = await _add_account(hass, "test2@example.com")

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["result"].unique_id == "test2@example.com"
    assert len(hass.config_entries.async_entries(DOMAIN)) == 2


async def test_same_account_in_another_spelling_aborts(hass: HomeAssistant) -> None:
    MockConfigEntry(
        domain=DOMAIN,
        unique_id="test@example.com",
        data={CONF_USERNAME: "test@example.com", CONF_PASSWORD: "password"},
    ).add_to_hass(hass)

    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    with patch("custom_components.abode_security.abode.client.Client") as client:
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            user_input={CONF_USERNAME: " Test@Example.com", CONF_PASSWORD: "pw"},
        )

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"
    assert len(hass.config_entries.async_entries(DOMAIN)) == 1
    client.assert_not_called()


async def test_new_entry_keeps_the_username_as_typed(hass: HomeAssistant) -> None:
    """Only the unique_id is normalised; Abode may care about case at login."""
    result = await _add_account(hass, "Test@Example.com")

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["result"].unique_id == "test@example.com"
    assert result["data"][CONF_USERNAME] == "Test@Example.com"
    assert result["title"] == "Test@Example.com"


async def test_user_flow(hass: HomeAssistant) -> None:
    """Test user flow, with various errors."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"

    # Test that invalid credentials throws an error.
    with patch(
        "custom_components.abode_security.abode.client.Client",
        side_effect=AbodeAuthenticationException(
            (HTTPStatus.BAD_REQUEST, "auth error")
        ),
    ):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            user_input={CONF_USERNAME: "user@email.com", CONF_PASSWORD: "password"},
        )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"
    assert result["errors"] == {"base": "invalid_auth"}

    # Test other than invalid credentials throws an error.
    with patch(
        "custom_components.abode_security.abode.client.Client",
        side_effect=AbodeAuthenticationException(
            (HTTPStatus.INTERNAL_SERVER_ERROR, "connection error")
        ),
    ):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            user_input={CONF_USERNAME: "user@email.com", CONF_PASSWORD: "password"},
        )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"
    assert result["errors"] == {"base": "cannot_connect"}

    # Test login throws an error if connection times out.
    with patch(
        "custom_components.abode_security.abode.client.Client",
        side_effect=ConnectTimeout,
    ):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            user_input={CONF_USERNAME: "user@email.com", CONF_PASSWORD: "password"},
        )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"
    assert result["errors"] == {"base": "cannot_connect"}

    # Test success
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )

    with patch("custom_components.abode_security.abode.client.Client"):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            user_input={CONF_USERNAME: "user@email.com", CONF_PASSWORD: "password"},
        )

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "user@email.com"
    assert result["data"] == {
        CONF_USERNAME: "user@email.com",
        CONF_PASSWORD: "password",
        CONF_POLLING: False,
    }


async def test_step_mfa(hass: HomeAssistant) -> None:
    """Test that the MFA step works."""

    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )

    with patch(
        "custom_components.abode_security.abode.client.Client",
        side_effect=AbodeAuthenticationException(MFA_CODE_REQUIRED),
    ):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            user_input={CONF_USERNAME: "user@email.com", CONF_PASSWORD: "password"},
        )

    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "mfa"

    with patch(
        "custom_components.abode_security.abode.client.Client",
        side_effect=AbodeAuthenticationException(
            (HTTPStatus.BAD_REQUEST, "invalid mfa")
        ),
    ):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], user_input={"mfa_code": "123456"}
        )

    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "mfa"
    assert result["errors"] == {"base": "invalid_mfa_code"}

    with patch("custom_components.abode_security.abode.client.Client"):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], user_input={"mfa_code": "123456"}
        )

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "user@email.com"
    assert result["data"] == {
        CONF_USERNAME: "user@email.com",
        CONF_PASSWORD: "password",
        CONF_POLLING: False,
    }


async def test_step_reauth(hass: HomeAssistant) -> None:
    """Test the reauth flow."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="user@email.com",
        data={CONF_USERNAME: "user@email.com", CONF_PASSWORD: "password"},
    )
    entry.add_to_hass(hass)

    result = await entry.start_reauth_flow(hass)

    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "reauth_confirm"

    with (
        patch("custom_components.abode_security.abode.client.Client"),
    ):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            user_input={
                CONF_USERNAME: "user@email.com",
                CONF_PASSWORD: "new_password",
            },
        )

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reauth_successful"

    assert len(hass.config_entries.async_entries()) == 1
    assert entry.data[CONF_PASSWORD] == "new_password"


async def test_step_reauth_username_change_aborts(hass: HomeAssistant) -> None:
    """Reauth with a different username must abort, not create a duplicate entry."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="alice@example.com",
        data={CONF_USERNAME: "alice@example.com", CONF_PASSWORD: "password"},
    )
    entry.add_to_hass(hass)

    result = await entry.start_reauth_flow(hass)

    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "reauth_confirm"

    with patch("custom_components.abode_security.abode.client.Client"):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            user_input={
                CONF_USERNAME: "bob@example.com",
                CONF_PASSWORD: "new_password",
            },
        )

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reauth_wrong_account"

    # Original entry untouched, no duplicate created.
    entries = hass.config_entries.async_entries(DOMAIN)
    assert len(entries) == 1
    assert entries[0].unique_id == "alice@example.com"
    assert entries[0].data[CONF_USERNAME] == "alice@example.com"
    assert entries[0].data[CONF_PASSWORD] == "password"


async def test_reauth_matches_a_mixed_case_unique_id(hass: HomeAssistant) -> None:
    """An entry whose id kept its case (a migration clash) can still reauth."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="Test@Example.com",
        data={CONF_USERNAME: "Test@Example.com", CONF_PASSWORD: "password"},
        minor_version=2,
    )
    entry.add_to_hass(hass)

    result = await entry.start_reauth_flow(hass)
    with patch("custom_components.abode_security.abode.client.Client"):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            user_input={
                CONF_USERNAME: "test@example.com",
                CONF_PASSWORD: "new_password",
            },
        )

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reauth_successful"
    assert entry.unique_id == "Test@Example.com"
    assert entry.data[CONF_USERNAME] == "Test@Example.com"
    assert entry.data[CONF_PASSWORD] == "new_password"


async def test_reauth_without_a_unique_id_matches_the_username(
    hass: HomeAssistant,
) -> None:
    """A clashing legacy entry keeps no unique_id; it must still reauth."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id=None,
        data={CONF_USERNAME: "Test@Example.com", CONF_PASSWORD: "password"},
        minor_version=2,
    )
    entry.add_to_hass(hass)

    result = await entry.start_reauth_flow(hass)
    with patch("custom_components.abode_security.abode.client.Client"):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            user_input={
                CONF_USERNAME: "test@example.com",
                CONF_PASSWORD: "new_password",
            },
        )

    assert result["reason"] == "reauth_successful"
    assert entry.unique_id is None
    assert entry.data[CONF_PASSWORD] == "new_password"


async def test_reauth_in_another_spelling_uses_the_entry_cookies(
    hass: HomeAssistant,
) -> None:
    """Setup and removal key the cookie file on the stored username."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="test@example.com",
        data={CONF_USERNAME: "Test@Example.com", CONF_PASSWORD: "password"},
        minor_version=2,
    )
    entry.add_to_hass(hass)
    jar = CookieJar()
    jar.update_cookies({"uuid": "device"}, URL(urls.BASE))
    await CookieStore(hass, "Test@Example.com").async_save(jar)

    result = await entry.start_reauth_flow(hass)
    with patch("custom_components.abode_security.abode.client.Client") as client:
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            user_input={
                CONF_USERNAME: " test@example.com ",
                CONF_PASSWORD: "new_password",
            },
        )

    assert result["reason"] == "reauth_successful"
    login_jar = client.call_args.kwargs["cookie_jar"]
    assert login_jar.filter_cookies(URL(urls.BASE))["uuid"].value == "device"
    saved = await CookieStore(hass, "Test@Example.com").async_load()
    assert saved.filter_cookies(URL(urls.BASE))["uuid"].value == "device"
    assert await CookieStore(hass, " test@example.com ")._store.async_load() is None


async def test_user_flow_cleanup_on_success(hass: HomeAssistant) -> None:
    """Successful login must cleanup() the Abode client (issue #6)."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )

    with patch("custom_components.abode_security.abode.client.Client") as mock_client:
        instance = mock_client.return_value
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            user_input={CONF_USERNAME: "user@email.com", CONF_PASSWORD: "password"},
        )

    assert result["type"] is FlowResultType.CREATE_ENTRY
    instance.cleanup.assert_called_once()


async def test_user_flow_cleanup_on_login_failure(hass: HomeAssistant) -> None:
    """Failed login must still cleanup() the Abode client (issue #6).

    Simulates the realistic leak scenario: the Client instance is created
    (session opens), then .login() raises — without try/finally the session
    is orphaned.
    """
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )

    with patch("custom_components.abode_security.abode.client.Client") as mock_client:
        instance = mock_client.return_value
        instance.login.side_effect = AbodeAuthenticationException(
            (HTTPStatus.BAD_REQUEST, "auth error")
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            user_input={CONF_USERNAME: "user@email.com", CONF_PASSWORD: "password"},
        )

    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "invalid_auth"}
    instance.cleanup.assert_called_once()


async def test_step_mfa_cleanup(hass: HomeAssistant) -> None:
    """MFA flow must cleanup() each Abode client it creates (issue #6).

    The first client (login that triggers MFA_CODE_REQUIRED) and the second
    client (MFA code submission) must both be cleaned up.
    """
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )

    with patch("custom_components.abode_security.abode.client.Client") as mock_client:
        first_instance = mock_client.return_value
        first_instance.login.side_effect = AbodeAuthenticationException(
            MFA_CODE_REQUIRED
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            user_input={CONF_USERNAME: "user@email.com", CONF_PASSWORD: "password"},
        )

    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "mfa"
    first_instance.cleanup.assert_called_once()

    with patch(
        "custom_components.abode_security.abode.client.Client"
    ) as mock_mfa_client:
        mfa_instance = mock_mfa_client.return_value
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], user_input={"mfa_code": "123456"}
        )

    assert result["type"] is FlowResultType.CREATE_ENTRY
    mfa_instance.cleanup.assert_called_once()


async def test_step_reauth_preserves_polling(hass: HomeAssistant) -> None:
    """Reauth must merge into existing data so CONF_POLLING is not dropped."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="user@email.com",
        data={
            CONF_USERNAME: "user@email.com",
            CONF_PASSWORD: "password",
            CONF_POLLING: True,
        },
    )
    entry.add_to_hass(hass)

    result = await entry.start_reauth_flow(hass)

    with patch("custom_components.abode_security.abode.client.Client"):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            user_input={
                CONF_USERNAME: "user@email.com",
                CONF_PASSWORD: "new_password",
            },
        )

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reauth_successful"
    assert entry.data[CONF_PASSWORD] == "new_password"
    # CONF_POLLING must survive reauth — the bug overwrote entry.data wholesale.
    assert entry.data[CONF_POLLING] is True


async def test_options_flow_has_no_snapshot_retention(hass: HomeAssistant) -> None:
    """Retention is a shared setting now, changed through config/set."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_USERNAME: "user@email.com", CONF_PASSWORD: "password"},
    )
    entry.add_to_hass(hass)

    result = await hass.config_entries.options.async_init(entry.entry_id)

    assert result["type"] is FlowResultType.FORM
    schema = result["data_schema"].schema
    field_names = [k.schema if hasattr(k, "schema") else k for k in schema]
    assert CONF_SNAPSHOT_RETENTION_DAYS not in field_names


async def test_options_flow_keeps_a_legacy_retention_value(hass: HomeAssistant) -> None:
    """Saving options keeps the old retention value so a downgrade still finds it."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_USERNAME: "user@email.com", CONF_PASSWORD: "password"},
        options={CONF_SNAPSHOT_RETENTION_DAYS: 7.0},
    )
    entry.add_to_hass(hass)

    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], user_input={}
    )

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options[CONF_SNAPSHOT_RETENTION_DAYS] == 7.0


async def test_options_flow_defaults_fall_back_to_entry_data(
    hass: HomeAssistant,
) -> None:
    """The form pre-fills the values an entry without options actually runs with."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={
            CONF_USERNAME: "user@email.com",
            CONF_PASSWORD: "password",
            CONF_POLLING_INTERVAL: 45,
            CONF_RETRY_COUNT: 2,
        },
    )
    entry.add_to_hass(hass)

    result = await hass.config_entries.options.async_init(entry.entry_id)

    defaults = {
        (k.schema if hasattr(k, "schema") else k): k.default()
        for k in result["data_schema"].schema
    }
    assert defaults[CONF_POLLING_INTERVAL] == 45
    assert defaults[CONF_RETRY_COUNT] == 2


async def test_options_flow_prefill_skips_malformed_stored_values(
    hass: HomeAssistant,
) -> None:
    """A stored null pre-fills the value setup uses, so the form can be saved."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={
            CONF_USERNAME: "user@email.com",
            CONF_PASSWORD: "password",
            CONF_POLLING_INTERVAL: 45,
            CONF_RETRY_COUNT: 2,
        },
        options={CONF_POLLING_INTERVAL: None, CONF_RETRY_COUNT: None},
    )
    entry.add_to_hass(hass)

    result = await hass.config_entries.options.async_init(entry.entry_id)

    defaults = {
        (k.schema if hasattr(k, "schema") else k): k.default()
        for k in result["data_schema"].schema
    }
    assert defaults[CONF_POLLING_INTERVAL] == 45
    assert defaults[CONF_RETRY_COUNT] == 2

    result = await hass.config_entries.options.async_configure(
        result["flow_id"], user_input={}
    )

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options[CONF_POLLING_INTERVAL] == 45
    assert entry.options[CONF_RETRY_COUNT] == 2


async def test_options_flow_reloads_entry_on_save(hass: HomeAssistant) -> None:
    """Saving the options dialog reloads the entry so new values apply at once."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_USERNAME: "user@email.com", CONF_PASSWORD: "password"},
    )
    entry.add_to_hass(hass)

    result = await hass.config_entries.options.async_init(entry.entry_id)
    with patch.object(
        hass.config_entries, "async_schedule_reload"
    ) as mock_schedule_reload:
        result = await hass.config_entries.options.async_configure(
            result["flow_id"], user_input={CONF_POLLING_INTERVAL: 60}
        )

    assert result["type"] is FlowResultType.CREATE_ENTRY
    mock_schedule_reload.assert_called_once_with(entry.entry_id)


async def test_options_flow_skips_reload_for_live_options(
    hass: HomeAssistant,
) -> None:
    """An option read live (debug logging) saves without a reload."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={
            CONF_USERNAME: "user@email.com",
            CONF_PASSWORD: "password",
            CONF_POLLING_INTERVAL: 45,
        },
    )
    entry.add_to_hass(hass)

    result = await hass.config_entries.options.async_init(entry.entry_id)
    with patch.object(
        hass.config_entries, "async_schedule_reload"
    ) as mock_schedule_reload:
        result = await hass.config_entries.options.async_configure(
            result["flow_id"],
            user_input={CONF_POLLING_INTERVAL: 45, CONF_DEBUG_LOGGING: True},
        )

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options[CONF_DEBUG_LOGGING] is True
    mock_schedule_reload.assert_not_called()


async def test_options_flow_skips_reload_when_setup_value_is_unchanged(
    hass: HomeAssistant,
) -> None:
    """60 -> 60.5 truncates to the same setup value, so it saves without a reload."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_USERNAME: "user@email.com", CONF_PASSWORD: "password"},
        options={CONF_POLLING_INTERVAL: 60.0},
    )
    entry.add_to_hass(hass)

    result = await hass.config_entries.options.async_init(entry.entry_id)
    with patch.object(
        hass.config_entries, "async_schedule_reload"
    ) as mock_schedule_reload:
        result = await hass.config_entries.options.async_configure(
            result["flow_id"], user_input={CONF_POLLING_INTERVAL: 60.5}
        )

    assert result["type"] is FlowResultType.CREATE_ENTRY
    mock_schedule_reload.assert_not_called()
