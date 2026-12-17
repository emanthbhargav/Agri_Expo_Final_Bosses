"""16x2 HD44780 LCD on a PCF8574 I2C backpack (4-bit mode).

Backpack bit map (standard):
  P0 = RS, P1 = RW (tied low), P2 = E, P3 = backlight, P4..P7 = D4..D7

Shares the ESP32 I2C bus with the MCP23017 (SDA 21 / SCL 22). Typical
backpack addresses are 0x27 (PCF8574) and 0x3F (PCF8574A).

The module has no `machine` dependency and uses time.sleep_us/sleep_ms on
MicroPython (with CPython fallbacks), so it can be unit-tested with a fake
I2C object.
"""
import time

try:
    _sleep_ms = time.sleep_ms
    _sleep_us = time.sleep_us
except AttributeError:
    def _sleep_ms(ms):
        time.sleep(ms / 1000.0)

    def _sleep_us(us):
        time.sleep(us / 1000000.0)

RS = 0x01
RW = 0x02
EN = 0x04
BL = 0x08


class PCF8574LCD:
    def __init__(self, i2c, addr=0x27, cols=16, rows=2):
        self.i2c = i2c
        self.addr = addr
        self.cols = cols
        self.rows = rows
        self._bl = BL
        self._last_lines = [None] * rows
        self.init()

    # -- low-level PCF8574 writes ------------------------------------------

    def _raw(self, value):
        self.i2c.writeto(self.addr, bytes([value & 0xFF]))

    def _pulse(self, value):
        self._raw(value | EN)
        _sleep_us(2)
        self._raw(value & ~EN)
        _sleep_us(60)

    def _nibble(self, high_nibble, rs):
        base = (high_nibble & 0xF0) | rs | self._bl
        self._pulse(base)

    def _send(self, value, rs):
        self._nibble(value & 0xF0, rs)
        self._nibble((value << 4) & 0xF0, rs)

    def _command(self, cmd):
        self._send(cmd, 0)

    def _write_data(self, val):
        self._send(val, RS)

    # -- public API ---------------------------------------------------------

    def init(self):
        """HD44780 8-bit -> 4-bit reset sequence, then 2-line display setup."""
        self._raw(self._bl)      # all control/data lines low, backlight on
        _sleep_ms(50)
        self._nibble(0x30, 0)
        _sleep_ms(5)
        self._nibble(0x30, 0)
        _sleep_us(150)
        self._nibble(0x30, 0)
        _sleep_us(150)
        self._nibble(0x20, 0)    # switch to 4-bit interface
        _sleep_ms(1)
        self._command(0x28)      # 4-bit, 2 lines, 5x8 dots
        self._command(0x0C)      # display ON, cursor OFF, blink OFF
        self._command(0x06)      # entry mode: increment, no display shift
        self._command(0x01)      # clear display
        _sleep_ms(3)
        self._last_lines = [None] * self.rows

    def clear(self):
        self._command(0x01)
        _sleep_ms(2)
        self._last_lines = [None] * self.rows

    def set_cursor(self, row, col):
        offsets = (0x00, 0x40)
        if row < 0:
            row = 0
        elif row >= self.rows:
            row = self.rows - 1
        if col < 0:
            col = 0
        elif col >= self.cols:
            col = self.cols - 1
        self._command(0x80 | (col + offsets[row]))

    def _put_row(self, row, text):
        self.set_cursor(row, 0)
        text = (text or "")[:self.cols]
        for ch in text:
            code = ord(ch)
            self._write_data(code if 32 <= code <= 126 else 0x3F)
        for _ in range(self.cols - len(text)):
            self._write_data(0x20)

    def show_lines(self, line1, line2=""):
        """Write two padded 16-char lines; unchanged rows are skipped."""
        lines = [line1 or "", line2 or ""]
        for r in range(self.rows):
            if r >= len(lines):
                break
            text = lines[r]
            if text != self._last_lines[r]:
                self._put_row(r, text)
                self._last_lines[r] = text

    def backlight(self, on):
        self._bl = BL if on else 0
        self._raw(self._bl)
