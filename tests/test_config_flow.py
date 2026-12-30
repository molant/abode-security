"""Tests for the Abode Security config flow."""

from http import HTTPStatus
from unittest.mock import patch

import pytest
from homeassistant.config_entries import SOURCE_USER
from homeassistant.const import CONF_PASSWORD, CONF_USERNAME
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from requests.exceptions import ConnectTimeout

from custom_components.abode_security.abode.exceptions import (
    AuthenticationException as AbodeAuthenticationException,
)
from custom_components.abode_security.abode.helpers.errors import MFA_CODE_REQUIRED
from custom_components.abode_security.const import (
    CONF_POLLING,
    CONF_POLLING_INTERVAL,
    CONF_RETRY_COUNT,
    CONF_SNAPSHOT_RETENTION_DAYS,
    DEFAULT_SNAPSHOT_RETENTION_DAYS,
    DOMAIN,
)
from tests.common import MockConfigEntry

pytestmark = pytest.mark.usefixtures("mock_setup_entry")


async def test_one_config_allowed(hass: HomeAssistant) -> None:
    """Test that only one Abode Security configuration is allowed.

    The framework must abort before any login attempt — otherwise the
    hass.data[DOMAIN][...] writes in async_setup_entry would clobber the
    existing entry's ActionManager / ConfigStore / coordinator (issue #5).
    """
    MockConfigEntry(
        domain=DOMAIN,
        data={CONF_USERNAME: "user@email.com", CONF_PASSWORD: "password"},
    ).add_to_hass(hass)

    with patch("custom_components.abode_security.abode.client.Client") as mock_client:
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": SOURCE_USER}
        )

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "single_instance_allowed"
    # No login should be attempted — manifest's single_config_entry contract.
    mock_client.assert_not_called()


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


async def test_options_flow_includes_snapshot_retention(hass: HomeAssistant) -> None:
    """Options flow schema includes snapshot_retention_days with correct defaults."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_USERNAME: "user@email.com", CONF_PASSWORD: "password"},
    )
    entry.add_to_hass(hass)

    result = await hass.config_entries.options.async_init(entry.entry_id)

    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "init"
    schema = result["data_schema"].schema
    field_names = [k.schema if hasattr(k, "schema") else k for k in schema]
    assert CONF_SNAPSHOT_RETENTION_DAYS in field_names

    # Default is 30 days (DEFAULT_SNAPSHOT_RETENTION_DAYS).
    retention_field = next(
        k
        for k in schema
        if (k.schema if hasattr(k, "schema") else k) == CONF_SNAPSHOT_RETENTION_DAYS
    )
    assert retention_field.default() == DEFAULT_SNAPSHOT_RETENTION_DAYS


async def test_options_flow_persists_snapshot_retention(hass: HomeAssistant) -> None:
    """Submitting options form with snapshot_retention_days=60 persists to entry options.

    HA's config flow framework applies schema validation before calling async_step_init,
    so all optional fields receive their defaults. entry.options therefore contains all
    fields. We assert only the new field's value here; the rest are schema defaults.
    """
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_USERNAME: "user@email.com", CONF_PASSWORD: "password"},
    )
    entry.add_to_hass(hass)

    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] is FlowResultType.FORM

    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        user_input={CONF_SNAPSHOT_RETENTION_DAYS: 60},
    )

    assert result["type"] is FlowResultType.CREATE_ENTRY
    # NumberSelector returns float; 60 == 60.0 so both pass.
    assert entry.options[CONF_SNAPSHOT_RETENTION_DAYS] == 60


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
        result["flow_id"], user_input={CONF_SNAPSHOT_RETENTION_DAYS: 60}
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
    """Options read live (retention, debug logging) save without a reload."""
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
            user_input={CONF_POLLING_INTERVAL: 45, CONF_SNAPSHOT_RETENTION_DAYS: 60},
        )

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options[CONF_SNAPSHOT_RETENTION_DAYS] == 60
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
