from agrisync.domain.safety import (
    calibration_valid, compute_blocks, soil_eval,
)
from agrisync.hal.float_switch import DebouncedLevel
from agrisync.crc import crc8
from helpers import blocks_for, healthy_state


def test_soil_eval_formula_and_clamp():
    assert soil_eval(3000, 3000, 1400) == (0.0, True)
    assert soil_eval(1400, 3000, 1400) == (100.0, True)
    assert soil_eval(2200, 3000, 1400) == (50.0, True)
    assert soil_eval(2600, 3000, 1400) == (25.0, True)
    # beyond dry/wet ends -> clamped
    assert soil_eval(3500, 3000, 1400) == (0.0, True)
    assert soil_eval(1300, 3000, 1400) == (100.0, True)
    # inverted polarity works
    assert soil_eval(2200, 1400, 3000) == (50.0, True)


def test_soil_eval_invalid_conditions():
    # raw outside 500..4000
    assert soil_eval(499, 3000, 1400) == (0.0, False)
    assert soil_eval(4001, 3000, 1400) == (0.0, False)
    # calibration separation < 300
    assert soil_eval(2200, 3000, 2800) == (0.0, False)
    assert not calibration_valid(3000, 2800)
    assert not calibration_valid(True, 1400)
    assert soil_eval(None, 3000, 1400) == (0.0, False)


def test_blocks_priority():
    st = healthy_state()
    st["sensors"]["rain_tank"]["low"] = True
    st["sensors"]["sump"]["low"] = True
    st["sensors"]["air"]["valid"] = False
    b = blocks_for(st)
    assert b["irrigation"] == "LOW_RAIN_WATER"
    assert b["mist"] == "DHT_INVALID"
    assert b["return_pump"] == "SUMP_LOW"
    assert b["spare"] is None

    st["sensors"]["estop"]["engaged"] = True
    b = blocks_for(st)
    assert b["irrigation"] == "E_STOP_ENGAGED"
    assert b["mist"] == "E_STOP_ENGAGED"
    assert b["return_pump"] == "E_STOP_ENGAGED"
    assert b["spare"] == "E_STOP_ENGAGED"

    b = compute_blocks(st, expander_ok=False)
    assert b["irrigation"] == "IO_EXPANDER_FAULT"
    assert b["mist"] == "IO_EXPANDER_FAULT"
    assert b["return_pump"] == "IO_EXPANDER_FAULT"
    # invalid estop (expander fault) is treated as engaged
    st2 = healthy_state()
    st2["sensors"]["estop"] = {"engaged": False, "valid": False}
    assert blocks_for(st2)["irrigation"] == "E_STOP_ENGAGED"


def test_debounce_assert_and_clear():
    d = DebouncedLevel(3000, 5000, initial=False)
    assert d.update(True, 0) is False
    assert d.update(True, 2999) is False
    assert d.update(True, 3000) is True
    # brief OK blip during low does not clear before 5 s
    assert d.update(False, 4000) is True
    assert d.update(False, 8999) is True
    assert d.update(True, 9100) is True
    assert d.update(False, 9500) is True
    assert d.update(False, 14499) is True
    assert d.update(False, 14500) is False


def test_debounce_initial_prime():
    d = DebouncedLevel(3000, 5000, initial=True)
    assert d.stable is True
    assert d.update(True, 100) is True
    assert d.update(False, 200) is True
    assert d.update(False, 5200) is False


def test_ds18b20_crc8_known_scratchpad():
    # Datasheet power-on scratchpad: 85 C, CRC byte 0x1C
    data = [0x50, 0x05, 0x4B, 0x46, 0x7F, 0xFF, 0x0C, 0x10]
    assert crc8(data) == 0x1C
    bad = list(data)
    bad[0] ^= 0xFF
    assert crc8(bad) != 0x1C
