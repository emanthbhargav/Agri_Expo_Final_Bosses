"""Tiny NVS-backed JSON store for the ESP32.

Uses MicroPython's ESP32 `esp32.NVS` class (namespace + commit) or the
top-level `nvs` module on ports that provide it. Every call fails soft: a
missing/corrupt entry or unsupported build returns None/False rather than
raising, so the controller can always boot on safe compiled defaults.
NVS keys are limited to 15 characters.
"""
import json

KEY_COUNTERS = "counters"
KEY_CAL = "cal"
NAMESPACE = "agrisync"


class _Esp32NvsAdapter:
    """Adapter for `esp32.NVS` (MicroPython ESP32 port).

    - set_blob(key, value) + commit()
    - get_blob(key, buf) fills the caller buffer and returns the byte count
    """

    BUF_SIZE = 1024   # config/counter/calibration JSON blobs are a few hundred bytes

    def __init__(self):
        from esp32 import NVS
        self._nvs = NVS(NAMESPACE)

    def get_blob(self, key):
        buf = bytearray(self.BUF_SIZE)
        n = self._nvs.get_blob(key, buf)
        return bytes(buf[:n])

    def set_blob(self, key, value):
        self._nvs.set_blob(key, value)
        self._nvs.commit()


class Store:
    def __init__(self):
        self._nvs = None
        try:
            self._nvs = _Esp32NvsAdapter()
        except Exception:
            try:
                import nvs as _nvs
                self._nvs = _nvs
            except Exception:
                self._nvs = None

    @property
    def available(self):
        return self._nvs is not None

    def get_json(self, key):
        if self._nvs is None:
            return None
        try:
            raw = self._nvs.get_blob(key)
            if raw is None:
                return None
            return json.loads(bytes(raw).decode())
        except Exception:
            return None

    def set_json(self, key, obj):
        if self._nvs is None:
            return False
        try:
            self._nvs.set_blob(key, json.dumps(obj).encode())
            return True
        except Exception:
            return False
