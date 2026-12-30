"""Check the action pickers declared in `services.yaml`."""

from pathlib import Path
from typing import Any

import pytest
import yaml

from custom_components.abode_security.const import DOMAIN

SERVICES_YAML = (
    Path(__file__).parent.parent
    / "custom_components"
    / "abode_security"
    / "services.yaml"
)


def _entity_selectors() -> list[tuple[str, str, dict[str, Any]]]:
    services = yaml.safe_load(SERVICES_YAML.read_text())
    return [
        (service, field, spec["selector"]["entity"])
        for service, definition in services.items()
        for field, spec in (definition.get("fields") or {}).items()
        if "integration" in ((spec.get("selector") or {}).get("entity") or {})
    ]


def test_services_yaml_has_integration_filtered_selectors() -> None:
    assert {service for service, _, _ in _entity_selectors()} >= {
        "capture_image",
        "trigger_automation",
    }


@pytest.mark.parametrize(
    ("service", "field", "selector"),
    _entity_selectors(),
    ids=lambda value: value if isinstance(value, str) else "",
)
def test_entity_selector_filters_on_this_integration(
    service: str, field: str, selector: dict[str, Any]
) -> None:
    # The core integration's domain is `abode`; filtering on it hides this
    # integration's entities from the picker (#356).
    assert selector["integration"] == DOMAIN, f"{service}.{field}"
