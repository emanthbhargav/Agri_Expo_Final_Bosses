"""Optional Wi-Fi + SNTP service (no MQTT yet).

If ``secrets.py`` on the device defines WIFI_SSID / WIFI_PASSWORD, the
controller connects as a station and syncs UTC via SNTP. Without secrets the
firmware runs offline on USB serial telemetry only, and the CLOCK_UNSYNCED
alarm / remote command path stay disabled for bench work.
"""
import gc
import time


class Network:
    def __init__(self):
        self._clock = None
        self.enabled = False
        self.ssid = None
        self.password = None
        self._wlan = None
        self._next_try_ms = None
        try:
            import secrets
            self.ssid = getattr(secrets, "WIFI_SSID", None)
            self.password = getattr(secrets, "WIFI_PASSWORD", None)
            self.enabled = bool(self.ssid and self.password)
        except Exception:
            self.enabled = False

    def attach_clock(self, clock):
        self._clock = clock

    def start(self):
        if not self.enabled:
            return False
        try:
            import network
            self._wlan = network.WLAN(network.STA_IF)
            self._wlan.active(True)
            return True
        except Exception:
            self.enabled = False
            self._wlan = None
            return False

    def poll(self, now_ms):
        if not self.enabled or self._wlan is None:
            return
        try:
            if self._wlan.isconnected():
                if self._clock is not None and not self._clock.synced:
                    if self._clock.sync_sntp():
                        gc.collect()
            else:
                if self._next_try_ms is None or now_ms >= self._next_try_ms:
                    self._next_try_ms = now_ms + 10000
                    try:
                        self._wlan.connect(self.ssid, self.password)
                    except Exception:
                        pass
        except Exception:
            pass

    def rssi(self):
        if self._wlan is None:
            return None
        try:
            if not self._wlan.isconnected():
                return None
            return int(self._wlan.status("rssi"))
        except Exception:
            return None
