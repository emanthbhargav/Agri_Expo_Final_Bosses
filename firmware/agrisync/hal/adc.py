"""Capacitive soil probe ADC sampling (ADC1 pins 32/33/34/35, 12-bit)."""
import time
from machine import ADC, Pin


class SoilADC:
    def __init__(self, pins):
        self.adcs = []
        for p in pins:
            a = ADC(Pin(p))
            try:
                a.atten(ADC.ATTN_11DB)   # 0-3.3 V full range
                a.width(ADC.WIDTH_12BIT)  # 0-4095
            except Exception:
                pass
            self.adcs.append(a)

    def read_zone(self, i):
        """Discard one conversion, take 7 samples ~4 ms apart, return median."""
        a = self.adcs[i]
        try:
            a.read()
            vals = []
            for _ in range(7):
                vals.append(a.read())
                time.sleep_ms(4)
            vals.sort()
            return vals[3]
        except Exception:
            return None
