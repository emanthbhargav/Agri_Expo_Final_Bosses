"""DHT11 air temperature / humidity sensor wrapper (GPIO4)."""
import dht
from machine import Pin


class DHT11Sensor:
    def __init__(self, pin_no):
        self._d = dht.DHT11(Pin(pin_no))

    def read(self):
        """Returns (temp_c, rh_pct) or None on any error / out-of-range reading."""
        try:
            self._d.measure()
            t = self._d.temperature()
            h = self._d.humidity()
        except Exception:
            return None
        try:
            t = float(t)
            h = float(h)
        except Exception:
            return None
        if not (-10.0 <= t <= 60.0 and 5.0 <= h <= 95.0):
            return None
        return (round(t, 1), round(h, 1))
