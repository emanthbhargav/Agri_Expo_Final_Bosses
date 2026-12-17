"""AGRI_SYNC (Farm Loop Rev B) ESP32 MicroPython firmware.

Domain logic in ``agrisync.domain`` is pure Python and runs on both CPython
(for unit tests) and MicroPython on the ESP32. Hardware access lives in
``agrisync.hal``.
"""

FW_VERSION = "h0-0.1.0"
HARDWARE_REV = "B"
DEVICE_ID = "fl-esp32-001"
