"""Tests for the 16x2 I2C LCD: page formatting, PCF8574 driver, display service, CLI."""
from types import SimpleNamespace

from agrisync import lcd_format
from agrisync.clock import Clock
from agrisync.hal.lcd1602 import BL, EN, RS, PCF8574LCD
from agrisync.services.display import DisplayService, PAGE_PERIOD_MS, REFRESH_MS, RETRY_MS
from agrisync.services.serial_cli import SerialCLI
from helpers import healthy_state, run_cycle


# ---------------------------------------------------------------------------
# formatting
# ---------------------------------------------------------------------------

def _assert_lines(lines):
    assert len(lines) == 2
    for line in lines:
        assert len(line) == 16, repr(line)
        assert all(32 <= ord(ch) <= 126 for ch in line), repr(line)


def test_all_pages_are_16_ascii_chars(cfg, state):
    run_cycle(state, cfg, 1.0)
    for page in range(lcd_format.PAGE_COUNT):
        _assert_lines(lcd_format.render_page(state, page))
    assert len(lcd_format.pages(state)) == lcd_format.PAGE_COUNT


def test_system_page_mode_and_alarm_summary(cfg, state):
    state["alarms"] = set()
    l1, l2 = lcd_format.render_page(state, 0)
    assert l1 == "AGRI_SYNC MANUAL"
    assert l2 == "ALM: none".ljust(16)
    state["mode"] = "AUTO"
    assert lcd_format.render_page(state, 0)[0] == "AGRI_SYNC AUTO  "
    state["mode"] = "MAINTENANCE"
    assert lcd_format.render_page(state, 0)[0] == "AGRI_SYNC MAINT "


def test_alarm_line_priority_and_more_count():
    assert lcd_format.alarm_line(set()) == "ALM: none".ljust(16)
    assert lcd_format.alarm_line({"LOW_RAIN_WATER"}) == "ALM: RAIN LOW".ljust(16)
    line = lcd_format.alarm_line({"LOW_RAIN_WATER", "IO_EXPANDER_FAULT", "DHT_FAULT"})
    assert line == "ALM: EXP FAULT+2"
    line = lcd_format.alarm_line({"SUMP_LOW", "E_STOP_ENGAGED"})
    assert line == "ALM: E-STOP+1".ljust(16)
    line = lcd_format.alarm_line({"DHT_FAULT", "SOIL_SENSOR_FAULT"})
    assert line == "ALM: DHT FAULT+1"


def test_alarm_line_unknown_long_code_truncated():
    line = lcd_format.alarm_line({"SOME_VERY_LONG_CODE"})
    _assert_lines([line, line])
    assert line.startswith("ALM: SOME_VER")


def test_soil_page_values_and_invalid(cfg, state):
    state["sensors"]["soil"][0] = {"zone": 1, "raw": 1840, "pct": 72.5, "valid": True}
    state["sensors"]["soil"][1] = {"zone": 2, "raw": 2200, "pct": 50.0, "valid": True}
    state["sensors"]["soil"][2] = {"zone": 3, "raw": 0, "pct": 0.0, "valid": False}
    state["sensors"]["soil"][3] = {"zone": 4, "raw": 3000, "pct": 0.0, "valid": True}
    l1, l2 = lcd_format.render_page(state, 1)
    assert l1 == "Z1: 72% Z2: 50%".ljust(16)
    assert l2 == "Z3: --% Z4:  0%".ljust(16)


def test_soil_page_clamps_pct(cfg, state):
    state["sensors"]["soil"][0]["pct"] = 120.0
    state["sensors"]["soil"][1]["pct"] = -5.0
    l1, _ = lcd_format.render_page(state, 1)
    assert "Z1:100%" in l1 and "Z2:  0%" in l1


def test_air_water_page(cfg, state):
    l1, l2 = lcd_format.render_page(state, 2)
    assert l1 == "AIR 28.0C  50%  "
    assert l2 == "T:25.0 R:OK S:OK"
    state["sensors"]["air"] = {"temp_c": 9.5, "rh_pct": 100.0, "valid": True}
    state["sensors"]["tank_water"] = {"temp_c": None, "valid": False}
    state["sensors"]["rain_tank"] = {"low": True, "valid": True}
    state["sensors"]["sump"] = {"low": False, "valid": False}
    l1, l2 = lcd_format.render_page(state, 2)
    assert l1 == "AIR  9.5C 100%".ljust(16)
    assert l2 == "T:  -- R:LO S:--"


def test_air_water_page_invalid_air(cfg, state):
    state["sensors"]["air"] = {"temp_c": None, "rh_pct": None, "valid": False}
    l1, l2 = lcd_format.render_page(state, 2)
    _assert_lines([l1, l2])
    assert l1.startswith("AIR  --")
    state["sensors"]["sump"] = {"low": True, "valid": True}
    l1, l2 = lcd_format.render_page(state, 2)
    assert l2.endswith("S:LO")


def test_zone_page_sources(cfg, state):
    state["zones"][0].update(on=True, source="auto")
    state["zones"][1].update(on=True, source="manual")
    l1, l2 = lcd_format.render_page(state, 3)
    assert l1 == "Z1:AUT Z2:MAN".ljust(16)
    assert l2 == "Z3:OFF Z4:OFF".ljust(16)


def test_life_page(cfg, state):
    run_cycle(state, cfg, 1.0)
    state["mist"]["on"] = True
    l1, l2 = lcd_format.render_page(state, 4)
    assert l1 == "MIST:ON  RET:ON".ljust(16)
    assert l2 == "AER:ON".ljust(16)
    state["aerator"].update(paused=True, on=False, remaining_s=59)
    l1, l2 = lcd_format.render_page(state, 4)
    assert l2 == "AER:PAUSED 59s".ljust(16)
    state["return_pump"]["on"] = False
    state["mist"]["on"] = False
    l1, l2 = lcd_format.render_page(state, 4)
    assert l1 == "MIST:OFF RET:OFF"


def test_render_page_non_ascii_sanitised(cfg, state):
    state["mode"] = "WEIRD\u00b0"
    l1, l2 = lcd_format.render_page(state, 0)
    _assert_lines([l1, l2])


# ---------------------------------------------------------------------------
# PCF8574 LCD driver with fake I2C
# ---------------------------------------------------------------------------

class FakeI2C:
    def __init__(self):
        self.writes = []

    def writeto(self, addr, data):
        self.writes.append((addr, list(bytes(data))))


def _nibbles_en_off(i2c):
    """Return the values written with EN low (the settled states)."""
    return [d[0] for _, d in i2c.writes if not (d[0] & EN)]


def test_driver_init_sequence_and_backlight():
    i2c = FakeI2C()
    lcd = PCF8574LCD(i2c, 0x27)
    vals = [d[0] for _, d in i2c.writes]
    # first write: backlight on, all control/data low
    assert vals[0] == BL
    # 0x30 nibble sent three times during wake-up
    assert vals.count(0x30 | BL) >= 3
    # final clear command 0x01: high nibble 0x00, low nibble 0x10
    settled = _nibbles_en_off(i2c)
    assert (0x00 | BL) in settled and (0x10 | BL) in settled
    # 2-line/4-bit function set 0x28: high nibble 0x20, low nibble 0x80
    assert (0x20 | BL) in settled and (0x80 | BL) in settled
    # display on 0x0C: low nibble 0xC0
    assert (0xC0 | BL) in settled
    # all writes go to the LCD address
    assert all(addr == 0x27 for addr, _ in i2c.writes)


def test_driver_show_lines_writes_ascii_nibbles_and_skips_unchanged():
    i2c = FakeI2C()
    lcd = PCF8574LCD(i2c, 0x27)
    start = len(i2c.writes)
    lcd.show_lines("A", "")
    new = [d[0] for _, d in i2c.writes[start:]]
    # cursor to row 0 col 0: command 0x80 -> high nibble 0x80, low nibble 0x00
    assert (0x80 | BL) in new
    # 'A' = 0x41 with RS: high nibble 0x40 -> pulse 0x40|RS|BL|EN then without EN
    assert (0x40 | RS | BL | EN) in new
    assert (0x40 | RS | BL) in new
    assert (0x10 | RS | BL | EN) in new   # low nibble 0x10
    assert (0x10 | RS | BL) in new
    # spaces (0x20) with RS follow
    assert (0x20 | RS | BL | EN) in new
    # second identical call writes nothing (dirty-row skipping)
    before = len(i2c.writes)
    lcd.show_lines("A", "")
    assert len(i2c.writes) == before
    # changing only line 1 rewrites only row 0, not row 1 (cursor 0xC0 not sent)
    before = len(i2c.writes)
    lcd.show_lines("AB", "")
    new2 = [d[0] for _, d in i2c.writes[before:]]
    assert (0x40 | RS | BL | EN) in new2
    assert (0xC0 | BL) not in new2


def test_driver_sanitises_non_ascii_and_truncates():
    i2c = FakeI2C()
    lcd = PCF8574LCD(i2c, 0x27)
    start = len(i2c.writes)
    lcd.show_lines("\u00b0" * 20, None)
    new = [d[0] for _, d in i2c.writes[start:]]
    # '?' = 0x3F with RS: high nibble 0x30, low nibble 0xF0
    assert (0x30 | RS | BL | EN) in new
    assert (0xF0 | RS | BL | EN) in new
    # exactly 16 data chars written for the truncated row + 16 spaces for row 2
    data_pulses = sum(1 for v in new if (v & EN) and (v & RS))
    assert data_pulses == 2 * (16 + 16)


def test_driver_cursor_row_offset():
    i2c = FakeI2C()
    lcd = PCF8574LCD(i2c, 0x27)
    i2c.writes.clear()
    lcd.set_cursor(1, 3)
    new = [d[0] for _, d in i2c.writes]
    # DDRAM set command 0x80 | (0x40 + 3) = 0xC3 -> high nibble 0xC0, low nibble 0x30
    assert (0xC0 | BL) in new and (0x30 | BL) in new


def test_driver_backlight_off():
    i2c = FakeI2C()
    lcd = PCF8574LCD(i2c, 0x27)
    i2c.writes.clear()
    lcd.backlight(False)
    assert i2c.writes[-1][1] == [0x00]
    lcd.backlight(True)
    assert i2c.writes[-1][1] == [BL]


# ---------------------------------------------------------------------------
# DisplayService
# ---------------------------------------------------------------------------

class FakeLCD:
    def __init__(self):
        self.shown = []
        self.fail = False
        self.inits = 0

    def show_lines(self, l1, l2):
        if self.fail:
            raise OSError("i2c nack")
        self.shown.append((l1, l2))

    def init(self):
        self.inits += 1


def test_display_service_rotation_and_change_only(cfg):
    state = healthy_state()
    run_cycle(state, cfg, 0.0)
    lcd = FakeLCD()
    disp = DisplayService(lcd, state, 0)
    assert disp.present is True
    disp.poll(0)
    assert len(lcd.shown) == 1
    assert lcd.shown[0][0] == "AGRI_SYNC MANUAL"
    disp.poll(500)                       # within REFRESH_MS -> nothing
    assert len(lcd.shown) == 1
    disp.poll(REFRESH_MS)                # same page, same lines -> skipped
    assert len(lcd.shown) == 1
    disp.poll(PAGE_PERIOD_MS)            # rotates to page 1 (soil)
    assert len(lcd.shown) == 2
    assert lcd.shown[1][0].startswith("Z1:")
    disp.poll(PAGE_PERIOD_MS * 2)         # page 2
    assert lcd.shown[2][0].startswith("AIR")
    disp.poll(PAGE_PERIOD_MS * 5)         # wraps to page 0
    assert lcd.shown[3][0] == "AGRI_SYNC MANUAL"


def test_display_service_manual_page_and_auto(cfg):
    state = healthy_state()
    lcd = FakeLCD()
    disp = DisplayService(lcd, state, 0)
    disp.set_manual_page(4)
    disp.poll(100)
    assert lcd.shown[-1][0].startswith("MIST:")
    disp.poll(PAGE_PERIOD_MS * 3 + 100)   # stays on manual page
    assert disp.page == 4
    disp.set_auto()
    disp.poll(20000)
    assert disp.manual_page is None


def test_display_service_fault_and_recovery(cfg):
    state = healthy_state()
    lcd = FakeLCD()
    disp = DisplayService(lcd, state, 0)
    lcd.fail = True
    disp.poll(0)                # fail 1
    disp.poll(REFRESH_MS)       # fail 2
    assert disp.present is True
    disp.poll(REFRESH_MS * 2)   # fail 3 -> absent
    assert disp.present is False
    disp.poll(REFRESH_MS * 2 + 100)
    assert lcd.inits == 0       # not yet time to retry
    lcd.fail = False
    disp.poll(REFRESH_MS * 2 + RETRY_MS)
    assert lcd.inits == 1
    assert disp.present is True
    disp.poll(REFRESH_MS * 3 + RETRY_MS)
    assert len(lcd.shown) == 1


def test_display_service_without_lcd_is_noop(cfg, state):
    disp = DisplayService(None, state, 0)
    assert disp.present is False
    disp.poll(1234)
    disp.poll(99999)


# ---------------------------------------------------------------------------
# Serial CLI lcd command
# ---------------------------------------------------------------------------

class _FakeLoop:
    def __init__(self, state):
        self.expander_ok = True
        self.state = state

    def snapshot(self):
        return {"schema": 1}


def test_cli_lcd_commands(cfg):
    state = healthy_state()
    clock = Clock(lambda: 10.0)
    loop = _FakeLoop(state)
    lcd = FakeLCD()
    disp = DisplayService(lcd, state, 0)
    cli = SerialCLI(loop, state, cfg, clock, store=None, display=disp)
    assert "lcd: OK page=0/5 manual=--" == cli.handle_line("lcd", 10000)
    assert cli.handle_line("lcd page 4", 10000) == "OK lcd page=4"
    assert disp.manual_page == 4
    assert "ERR page must be 0-4" in cli.handle_line("lcd page 9", 10000)
    assert "ERR" in cli.handle_line("lcd page x", 10000)
    assert cli.handle_line("lcd auto", 10000) == "OK lcd rotation"
    assert disp.manual_page is None
    assert "help" in cli.handle_line("help", 10000).lower()
    assert "lcd" in cli.handle_line("help", 10000).lower()


def test_cli_i2c_scan(cfg):
    state = healthy_state()
    clock = Clock(lambda: 10.0)

    class _I2C:
        def __init__(self):
            self.found = [0x27, 0x20]
            self.fail = False

        def scan(self):
            if self.fail:
                raise OSError("bus error")
            return self.found

    loop = _FakeLoop(state)
    loop.hal = SimpleNamespace(i2c=_I2C())
    cli = SerialCLI(loop, state, cfg, clock, store=None, display=None)
    assert cli.handle_line("i2c", 10000) == "i2c: 0x20 0x27"
    loop.hal.i2c.found = []
    assert cli.handle_line("i2c", 10000) == "i2c: no devices"
    loop.hal.i2c.fail = True
    assert cli.handle_line("i2c", 10000).startswith("ERR i2c scan failed")


def test_cli_lcd_missing(cfg):
    state = healthy_state()
    clock = Clock(lambda: 10.0)
    cli = SerialCLI(_FakeLoop(state), state, cfg, clock, store=None, display=None)
    assert cli.handle_line("lcd", 10000).startswith("lcd: not found")
    disp = DisplayService(None, state, 0)
    cli2 = SerialCLI(_FakeLoop(state), state, cfg, clock, store=None, display=disp)
    assert cli2.handle_line("lcd", 10000).startswith("lcd: not found")
