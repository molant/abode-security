"""Tests for the device-class registration audit log in devices/base.py."""

import logging
import subprocess
import sys
from pathlib import Path

import pytest

from custom_components.abode_security.abode.devices import base
from custom_components.abode_security.abode.devices.base import (
    Device,
    _log_registered_classes_once,
)

EXPECTED_DEVICE_MODULES = {
    "custom_components.abode_security.abode.devices.alarm",
    "custom_components.abode_security.abode.devices.binary_sensor",
    "custom_components.abode_security.abode.devices.camera",
    "custom_components.abode_security.abode.devices.cover",
    "custom_components.abode_security.abode.devices.light",
    "custom_components.abode_security.abode.devices.lock",
    "custom_components.abode_security.abode.devices.sensor",
    "custom_components.abode_security.abode.devices.switch",
    "custom_components.abode_security.abode.devices.valve",
}

_AUDIT_KEY = "abode_security.audit.registered_device_classes="


class TestAuditLog:
    def setup_method(self) -> None:
        base._AUDIT_LOGGED = False

    def test_emits_exactly_one_record(self, caplog: pytest.LogCaptureFixture) -> None:
        with caplog.at_level(logging.INFO, logger=base.log.name):
            _log_registered_classes_once()

        matching = [r for r in caplog.records if _AUDIT_KEY in r.getMessage()]
        assert len(matching) == 1

    def test_all_nine_known_modules_registered(
        self, caplog: pytest.LogCaptureFixture
    ) -> None:
        with caplog.at_level(logging.INFO, logger=base.log.name):
            _log_registered_classes_once()

        record = next(r for r in caplog.records if _AUDIT_KEY in r.getMessage())
        suffix = record.getMessage().split(_AUDIT_KEY, 1)[1]
        registered = set(suffix.split(",")) if suffix else set()

        missing = EXPECTED_DEVICE_MODULES - registered
        assert not missing, f"Missing modules in audit log: {missing}"

    def test_iter_subclasses_returns_at_least_nine(self) -> None:
        from custom_components.abode_security.abode.devices._ancestry import (
            iter_subclasses,
        )

        subclasses = list(iter_subclasses(Device))
        modules = {cls.__module__ for cls in subclasses}
        missing = EXPECTED_DEVICE_MODULES - modules
        assert not missing, f"iter_subclasses missing modules: {missing}"

    def test_sentinel_prevents_second_emission(
        self, caplog: pytest.LogCaptureFixture
    ) -> None:
        with caplog.at_level(logging.INFO, logger=base.log.name):
            _log_registered_classes_once()
            _log_registered_classes_once()

        matching = [r for r in caplog.records if _AUDIT_KEY in r.getMessage()]
        assert len(matching) == 1

    def test_module_names_are_unique(self, caplog: pytest.LogCaptureFixture) -> None:
        """Modules defining multiple Device subclasses must appear once in the audit log."""
        with caplog.at_level(logging.INFO, logger=base.log.name):
            _log_registered_classes_once()

        record = next(r for r in caplog.records if _AUDIT_KEY in r.getMessage())
        suffix = record.getMessage().split(_AUDIT_KEY, 1)[1]
        parts = suffix.split(",") if suffix else []
        assert len(parts) == len(set(parts)), (
            f"audit log contains duplicate module names: {parts}"
        )


def test_importing_base_registers_every_device_module() -> None:
    """Device classes register at import time, so Device.new never imports on the event loop (#323)."""
    code = (
        "import sys\n"
        "import custom_components.abode_security.abode.devices.base\n"
        f"missing = {sorted(EXPECTED_DEVICE_MODULES)!r}\n"
        "print(','.join(m for m in missing if m not in sys.modules))\n"
    )
    result = subprocess.run(
        [sys.executable, "-c", code],
        capture_output=True,
        text=True,
        check=True,
        cwd=Path(__file__).resolve().parents[1],
    )
    assert result.stdout.strip() == ""


def test_every_device_file_is_expected() -> None:
    """A new device module must be imported in devices/__init__.py and listed above."""
    devices_dir = Path(base.__file__).parent
    infrastructure = {"__init__", "_ancestry", "base", "status"}
    on_disk = {
        f"custom_components.abode_security.abode.devices.{p.stem}"
        for p in devices_dir.glob("*.py")
        if p.stem not in infrastructure
    }
    assert on_disk == EXPECTED_DEVICE_MODULES
