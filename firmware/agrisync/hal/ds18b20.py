"""Minimal DS18B20 1-Wire driver for GPIO5 (3-wire, external 4.7k pull-up).

Conversion is split into start_conversion() and read_temp_c() so the 750 ms
conversion time runs asynchronously (SensorHub polls after 800 ms). CRC8 is
verified on every scratchpad read. Use 3-wire power (VDD 3.3 V), not parasite.
"""
import time
from machine import Pin

from agrisync.crc import crc8


class DS18B20:
    def __init__(self, pin_no):
        self.pin = Pin(pin_no, Pin.OPEN_DRAIN)
        try:
            self.pin.init(Pin.OPEN_DRAIN, Pin.PULL_UP)
        except Exception:
            pass
        self.present = self.reset()

    def reset(self):
        pin = self.pin
        pin.value(0)
        time.sleep_us(480)
        pin.value(1)
        time.sleep_us(70)
        r = pin.value()
        time.sleep_us(410)
        return r == 0

    def _write_bit(self, bit):
        pin = self.pin
        if bit:
            pin.value(0)
            time.sleep_us(6)
            pin.value(1)
            time.sleep_us(64)
        else:
            pin.value(0)
            time.sleep_us(60)
            pin.value(1)
            time.sleep_us(10)

    def _read_bit(self):
        pin = self.pin
        pin.value(0)
        time.sleep_us(3)
        pin.value(1)
        time.sleep_us(10)
        v = pin.value()
        time.sleep_us(53)
        return v

    def _write_byte(self, byte):
        for _ in range(8):
            self._write_bit(byte & 1)
            byte >>= 1

    def _read_byte(self):
        byte = 0
        for i in range(8):
            if self._read_bit():
                byte |= (1 << i)
        return byte

    def start_conversion(self):
        if not self.reset():
            self.present = False
            return False
        self.present = True
        self._write_byte(0xCC)   # Skip ROM (single drop)
        self._write_byte(0x44)   # Convert T
        return True

    def read_temp_c(self):
        if not self.reset():
            self.present = False
            return None
        self._write_byte(0xCC)
        self._write_byte(0xBE)   # Read scratchpad
        data = []
        for _ in range(9):
            data.append(self._read_byte())
        if crc8(data[:8]) != data[8]:
            return None
        raw = data[0] | (data[1] << 8)
        if raw & 0x8000:
            raw -= 0x10000
        return raw / 16.0
