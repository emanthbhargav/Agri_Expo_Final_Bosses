from agrisync.config import (
    apply_calibration_overrides, copy_config, validate_config,
)


def test_defaults_valid(cfg):
    ok, reason = validate_config(cfg)
    assert ok, reason


def _bad(cfg, mutate):
    c = copy_config(cfg)
    mutate(c)
    return validate_config(c)


def test_structural_failures(cfg):
    assert _bad(cfg, lambda c: c.update(schema=2))[1] == "CONFIG_INVALID"
    assert _bad(cfg, lambda c: c.update(config_version=0))[1] == "CONFIG_INVALID"
    assert _bad(cfg, lambda c: c.update(config_hash="XYZ"))[1] == "CONFIG_INVALID"
    assert _bad(cfg, lambda c: c["site"].update(livestock_mode="fish"))[1] == "CONFIG_INVALID"
    assert _bad(cfg, lambda c: c["irrigation"].update(manual_max_s=30))[1] == "CONFIG_INVALID"
    assert _bad(cfg, lambda c: c["irrigation"]["zones"].pop())[1] == "CONFIG_INVALID"
    assert _bad(cfg, lambda c: c["irrigation"]["zones"][0].update(zone=2))[1] == "CONFIG_INVALID"
    assert _bad(cfg, lambda c: c["driver"].update(active_high="yes"))[1] == "CONFIG_INVALID"
    assert _bad(cfg, lambda c: c["aquaponics"].update(return_pump_mode="off"))[1] == "CONFIG_INVALID"
    assert _bad(cfg, lambda c: c["safety"].update(float_debounce_ms=1000))[1] == "CONFIG_INVALID"


def test_bound_failures(cfg):
    z = lambda c: c["irrigation"]["zones"][0]
    assert _bad(cfg, lambda c: z(c).update(on_below_pct=19))[1] == "CONFIG_OUT_OF_RANGE"
    assert _bad(cfg, lambda c: z(c).update(on_below_pct=51))[1] == "CONFIG_OUT_OF_RANGE"
    assert _bad(cfg, lambda c: z(c).update(on_below_pct=35, off_above_pct=40))[1] == "CONFIG_OUT_OF_RANGE"
    assert _bad(cfg, lambda c: z(c).update(max_run_s=31))[1] == "CONFIG_OUT_OF_RANGE"
    assert _bad(cfg, lambda c: z(c).update(cooldown_s=29))[1] == "CONFIG_OUT_OF_RANGE"
    assert _bad(cfg, lambda c: z(c).update(max_runtime_per_day_s=59))[1] == "CONFIG_OUT_OF_RANGE"
    assert _bad(cfg, lambda c: z(c)["calibration"].update(wet_raw=2800))[1] == "CONFIG_OUT_OF_RANGE"
    assert _bad(cfg, lambda c: z(c)["calibration"].update(dry_raw=5000))[1] == "CONFIG_OUT_OF_RANGE"
    assert _bad(cfg, lambda c: c["mist"].update(off_above_rh=58))[1] == "CONFIG_OUT_OF_RANGE"
    assert _bad(cfg, lambda c: c["mist"].update(manual_max_s=40))[1] == "CONFIG_OUT_OF_RANGE"
    assert _bad(cfg, lambda c: c["mist"].update(max_run_s=61))[1] == "CONFIG_OUT_OF_RANGE"
    assert _bad(cfg, lambda c: c["aquaponics"].update(aerator_pause_max_s=601))[1] == "CONFIG_OUT_OF_RANGE"
    assert _bad(cfg, lambda c: c["tank_temp"].update(min_c=30, max_c=31))[1] == "CONFIG_OUT_OF_RANGE"
    assert _bad(cfg, lambda c: c["tank_temp"].update(offset_c=3.5))[1] == "CONFIG_OUT_OF_RANGE"
    assert _bad(cfg, lambda c: c["sampling"].update(state_publish_s=10, state_retain_s=5))[1] == "CONFIG_OUT_OF_RANGE"
    assert _bad(cfg, lambda c: c["sampling"].update(sensor_ms=500))[1] == "CONFIG_OUT_OF_RANGE"


def test_calibration_overrides(cfg):
    assert apply_calibration_overrides(cfg, {"1": [3100, 1500]})
    assert cfg["irrigation"]["zones"][0]["calibration"] == {"dry_raw": 3100, "wet_raw": 1500}
    # invalid separation ignored, previous value kept
    assert not apply_calibration_overrides(cfg, {"1": [2000, 1900]})
    assert cfg["irrigation"]["zones"][0]["calibration"]["dry_raw"] == 3100
