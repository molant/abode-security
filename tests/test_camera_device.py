"""Unit tests for the Abode camera device's image location handling."""

from unittest.mock import AsyncMock, MagicMock

import pytest

from custom_components.abode_security.abode.devices.camera import Camera
from custom_components.abode_security.abode.helpers import timeline

IMAGE_LOCATION = "https://s3.example/capture.jpg"


def _capture_event() -> dict:
    return {
        "event_code": getattr(timeline, "CAPTURE_IMAGE")["event_code"],  # noqa: B009
        "file_path": "/api/storage/capture.jpg",
    }


def _camera() -> Camera:
    response = MagicMock(status=302, headers={"location": IMAGE_LOCATION})
    client = MagicMock(send_request=AsyncMock(return_value=response))
    return Camera({"id": "ZB:cam", "type_tag": "device_type.ipcam"}, client)


@pytest.mark.parametrize(
    "payload",
    [_capture_event(), [_capture_event()]],
    ids=["socketio-event-dict", "http-timeline-list"],
)
async def test_update_image_location_accepts_dict_and_list(payload) -> None:
    camera = _camera()

    assert await camera.update_image_location(payload) is True
    assert camera.image_url == IMAGE_LOCATION
