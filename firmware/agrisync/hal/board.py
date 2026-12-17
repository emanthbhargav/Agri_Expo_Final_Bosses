"""ESP32-WROOM-32 DevKit pin map and boot-safe helpers (Rev B, doc 04 BP-03).

Do not change pin numbers here without updating doc 04/05 and the wiring.
"""
import time
from machine import Pin, WDT

# --- Sensors ---------------------------------------------------------------
PIN_SOIL = (32, 33, 34, 35)   # ADC1_CH4..CH7, input-only 34/35
PIN_DHT = 4                   # DHT11 data, 10k pull-up
PIN_TANK = 5                  # DS18B20 DQ, 4.7k pull-up, 3-wire
PIN_IR = (25, 26, 27, 39)     # active-low IR, 25/26/27 internal pull-up, 39 external
PIN_RAIN = 36                 # rain float, HIGH = LOW_WATER/open, external 10k pull-up

# --- I2C expander ----------------------------------------------------------
PIN_SDA = 21
PIN_SCL = 22
MCP_ADDR = 0x20

# --- Direct relay-board driver inputs (active-high board) ------------------
PIN_PUMP = (16, 17, 18, 19)   # K1..K4 irrigation zones 1..4
PIN_MIST = 23                 # K5 mist maker

# Pins deliberately left unconnected: 0, 2, 12, 13, 14, 15 (strapping/boot),
# 1, 3 (USB UART), 6-11 (SPI flash).


class HalClock:
    """Monotonic milliseconds since boot, immune to ticks_ms() wrap."""

    def __init__(self):
        self._last = time.ticks_ms()
        self._acc = 0

    def now_ms(self):
        cur = time.ticks_ms()
        self._acc += time.ticks_diff(cur, self._last)
        self._last = cur
        return self._acc

    def now_s(self):
        return self.now_ms() / 1000.0


def safe_boot_direct_pins():
    """Drive K1-K5 driver inputs LOW as early as possible (relays de-energised).

    Loads have 10 kOhm pulldowns too; this is belt-and-braces. K7 (aerator)
    is on the MCP23017 and is NC fail-safe ON until the expander is
    initialised with OLAT=0 (de-energised).
    """
    for p in PIN_PUMP + (PIN_MIST,):
        Pin(p, Pin.OUT, value=0)


def make_watchdog(timeout_ms=30000):
    try:
        return WDT(timeout=timeout_ms)
    except Exception:
        return None
