"""Real ESP32 hardware abstraction layer.

Assembles every device driver behind the duck-typed HAL interface used by
SensorHub and ControlLoop. Remember: call safe_boot_direct_pins() (boot.py /
main.py) BEFORE constructing this class.
"""
from machine import I2C, Pin

from agrisync.hal.adc import SoilADC
from agrisync.hal.board import (
    HalClock, MCP_ADDR, PIN_DHT, PIN_IR, PIN_MIST, PIN_PUMP, PIN_RAIN,
    PIN_SCL, PIN_SDA, PIN_SOIL, PIN_TANK, make_watchdog,
)
from agrisync.hal.dht11 import DHT11Sensor
from agrisync.hal.ds18b20 import DS18B20
from agrisync.hal.lcd1602 import PCF8574LCD
from agrisync.hal.mcp23017 import ExpanderHealth, MCP23017
from agrisync.hal.outputs import Outputs

LCD_CANDIDATE_ADDRS = (0x27, 0x3F)   # PCF8574 / PCF8574A backpacks


class HardwareHAL:
    def __init__(self, enable_watchdog=True):
        self.clock = HalClock()
        self.wdt = make_watchdog(30000) if enable_watchdog else None

        # I2C0 on SDA21/SCL22, 100 kHz for noisy breadboard wiring.
        self.i2c = None
        self.mcp = None
        try:
            self.i2c = I2C(0, sda=Pin(PIN_SDA), scl=Pin(PIN_SCL), freq=100000)
            self.mcp = MCP23017(self.i2c, MCP_ADDR)
        except Exception:
            self.mcp = None
        self.expander = ExpanderHealth(self.mcp)
        self.outputs = Outputs(PIN_PUMP, PIN_MIST, self.expander)

        # Optional 16x2 I2C LCD on the same bus (PCF8574 backpack at 0x27/0x3F,
        # or secrets.LCD_I2C_ADDR). Missing LCD is not an error.
        self.lcd = None
        self.lcd_addr = None
        self._init_lcd()

        self.soil = None
        try:
            self.soil = SoilADC(PIN_SOIL)
        except Exception:
            self.soil = None

        self.dht = None
        try:
            self.dht = DHT11Sensor(PIN_DHT)
        except Exception:
            self.dht = None

        self.ds = None
        try:
            self.ds = DS18B20(PIN_TANK)
        except Exception:
            self.ds = None

        # GPIO36 is input-only and needs the external 10k pull-up on the breadboard.
        self.rain_pin = Pin(PIN_RAIN, Pin.IN)
        # IR 1-3 use the internal pull-up; IR4 on GPIO39 uses an external 10k pull-up.
        self.ir_pins = [
            Pin(PIN_IR[0], Pin.IN, Pin.PULL_UP),
            Pin(PIN_IR[1], Pin.IN, Pin.PULL_UP),
            Pin(PIN_IR[2], Pin.IN, Pin.PULL_UP),
            Pin(PIN_IR[3], Pin.IN),
        ]

    # -- optional I2C LCD ---------------------------------------------------

    def _init_lcd(self):
        if self.i2c is None:
            return
        override = None
        try:
            import secrets
            override = getattr(secrets, "LCD_I2C_ADDR", None)
        except Exception:
            override = None
        if override == 0:
            return   # LCD explicitly disabled in secrets.py
        try:
            found = self.i2c.scan()
        except Exception:
            found = []
        addr = None
        if override is not None:
            if override in found:
                addr = override
        else:
            for cand in LCD_CANDIDATE_ADDRS:
                if cand in found:
                    addr = cand
                    break
        if addr is None:
            return
        try:
            self.lcd = PCF8574LCD(self.i2c, addr)
            self.lcd_addr = addr
        except Exception:
            self.lcd = None
            self.lcd_addr = None

    # -- expander -----------------------------------------------------------

    def poll_expander(self, now_ms):
        data = self.expander.poll(now_ms)
        return (not self.expander.fault, data)

    # -- raw sensor reads ---------------------------------------------------

    def read_rain_raw(self):
        # HIGH = open / low water (fail-safe); LOW = water OK.
        return self.rain_pin.value() == 1

    def read_ir_raw(self):
        # Active-low outputs: LOW = motion detected.
        return [p.value() == 0 for p in self.ir_pins]

    def read_soil_zone(self, i):
        if self.soil is None:
            return None
        return self.soil.read_zone(i)

    def read_dht(self):
        if self.dht is None:
            return None
        return self.dht.read()

    def request_tank_temp(self):
        if self.ds is None or not self.ds.present:
            return False
        try:
            return bool(self.ds.start_conversion())
        except Exception:
            return False

    def read_tank_temp(self):
        if self.ds is None:
            return None
        try:
            return self.ds.read_temp_c()
        except Exception:
            return None

    # -- outputs / watchdog -------------------------------------------------

    def apply_outputs(self, state, active_high, expander_ok):
        self.outputs.apply(state, active_high, expander_ok)

    def feed_watchdog(self):
        if self.wdt is not None:
            self.wdt.feed()
