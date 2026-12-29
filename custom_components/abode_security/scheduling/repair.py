"""Repair-issue helpers for the scheduling subsystem."""

from __future__ import annotations

from typing import TYPE_CHECKING

from homeassistant.helpers import issue_registry as ir

from ..const import DOMAIN, REPAIR_ISSUE_CORRUPT_SCHEDULES

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant


def _issue_id(entry_id: str) -> str:
    return f"{REPAIR_ISSUE_CORRUPT_SCHEDULES}_{entry_id}"


def async_raise_corrupt_issue(
    hass: HomeAssistant, entry_id: str, count: int | None
) -> None:
    """Create one account's corrupt-schedule repair issue.

    ``count`` is the number of dropped records, or ``None`` when the whole
    file was unreadable (root not a dict / schedules not a dict).
    """
    ir.async_create_issue(
        hass,
        DOMAIN,
        _issue_id(entry_id),
        is_fixable=False,
        severity=ir.IssueSeverity.ERROR,
        translation_key=REPAIR_ISSUE_CORRUPT_SCHEDULES,
        translation_placeholders={
            "count": str(count) if count is not None else "unknown"
        },
    )


def async_clear_corrupt_issue(hass: HomeAssistant, entry_id: str) -> None:
    """Delete one account's corrupt-schedule issue (called on clean load)."""
    ir.async_delete_issue(hass, DOMAIN, _issue_id(entry_id))
    # Raised before schedules were per account, under the un-suffixed id.
    ir.async_delete_issue(hass, DOMAIN, REPAIR_ISSUE_CORRUPT_SCHEDULES)
