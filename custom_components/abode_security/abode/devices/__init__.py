# Importing every device module registers its Device subclasses at import
# time, so Device.new never imports on the event loop (see #323).
from . import (  # noqa: F401
    alarm,
    binary_sensor,
    camera,
    cover,
    light,
    lock,
    sensor,
    switch,
    valve,
)
