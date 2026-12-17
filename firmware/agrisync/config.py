"""Configuration loading and validation (doc 05 section 6).

Pure Python; runs on CPython and MicroPython.
"""
import json


def load_json_file(path):
    with open(path, "r") as f:
        return json.load(f)


def _is_int(v):
    return isinstance(v, int) and not isinstance(v, bool)


def _is_num(v):
    return (isinstance(v, int) or isinstance(v, float)) and not isinstance(v, bool)


def _is_bool(v):
    return isinstance(v, bool)


class _Checker:
    """Collects the first validation failure code."""

    def __init__(self):
        self.code = None

    def fail(self, code):
        if self.code is None:
            self.code = code
        return False

    def int_in(self, v, lo, hi, code="CONFIG_OUT_OF_RANGE"):
        if not _is_int(v):
            return self.fail("CONFIG_INVALID")
        if v < lo or v > hi:
            return self.fail(code)
        return True

    def num_in(self, v, lo, hi):
        if not _is_num(v):
            return self.fail("CONFIG_INVALID")
        if v < lo or v > hi:
            return self.fail("CONFIG_OUT_OF_RANGE")
        return True

    def boolean(self, v):
        if not _is_bool(v):
            return self.fail("CONFIG_INVALID")
        return True

    def dict_at(self, obj, key):
        if not isinstance(obj, dict):
            return None
        v = obj.get(key)
        if not isinstance(v, dict):
            self.fail("CONFIG_INVALID")
            return None
        return v


def validate_config(cfg):
    """Validate a full config payload. Returns (ok, reason_code_or_None)."""
    c = _Checker()
    if not isinstance(cfg, dict):
        return False, "CONFIG_INVALID"
    if cfg.get("schema") != 1:
        return False, "CONFIG_INVALID"
    if not _is_int(cfg.get("config_version")) or cfg.get("config_version") < 1:
        return False, "CONFIG_INVALID"
    ch = cfg.get("config_hash")
    if not isinstance(ch, str) or len(ch) != 8:
        return False, "CONFIG_INVALID"
    for x in ch:
        if x not in "0123456789abcdef":
            return False, "CONFIG_INVALID"

    site = c.dict_at(cfg, "site")
    if site is not None:
        if not isinstance(site.get("timezone"), str) or not site.get("timezone"):
            c.fail("CONFIG_INVALID")
        if site.get("livestock_mode") not in ("model", "live"):
            c.fail("CONFIG_INVALID")

    irr = c.dict_at(cfg, "irrigation")
    if irr is not None:
        if irr.get("manual_max_s") != 60 or not _is_int(irr.get("manual_max_s")):
            c.fail("CONFIG_INVALID")
        zones = irr.get("zones")
        if not isinstance(zones, list) or len(zones) != 4:
            c.fail("CONFIG_INVALID")
        else:
            seen = set()
            for z in zones:
                if not isinstance(z, dict):
                    c.fail("CONFIG_INVALID")
                    continue
                zn = z.get("zone")
                if not _is_int(zn) or zn not in (1, 2, 3, 4) or zn in seen:
                    c.fail("CONFIG_INVALID")
                    continue
                seen.add(zn)
                c.boolean(z.get("enabled"))
                c.int_in(z.get("on_below_pct"), 20, 50)
                c.int_in(z.get("off_above_pct"), 40, 80)
                if _is_int(z.get("on_below_pct")) and _is_int(z.get("off_above_pct")):
                    if z["off_above_pct"] - z["on_below_pct"] < 10:
                        c.fail("CONFIG_OUT_OF_RANGE")
                c.int_in(z.get("max_run_s"), 3, 30)
                c.int_in(z.get("cooldown_s"), 30, 3600)
                c.int_in(z.get("max_runtime_per_day_s"), 60, 1800)
                cal = z.get("calibration")
                if not isinstance(cal, dict):
                    c.fail("CONFIG_INVALID")
                else:
                    dry = cal.get("dry_raw")
                    wet = cal.get("wet_raw")
                    c.int_in(dry, 0, 4095)
                    c.int_in(wet, 0, 4095)
                    if _is_int(dry) and _is_int(wet) and abs(dry - wet) < 300:
                        c.fail("CONFIG_OUT_OF_RANGE")
            if seen != {1, 2, 3, 4}:
                c.fail("CONFIG_INVALID")

    mist = c.dict_at(cfg, "mist")
    if mist is not None:
        c.boolean(mist.get("enabled"))
        c.int_in(mist.get("on_below_rh"), 30, 70)
        c.int_in(mist.get("off_above_rh"), 50, 90)
        if _is_int(mist.get("on_below_rh")) and _is_int(mist.get("off_above_rh")):
            if mist["off_above_rh"] - mist["on_below_rh"] < 5:
                c.fail("CONFIG_OUT_OF_RANGE")
        c.int_in(mist.get("max_run_s"), 5, 60)
        c.int_in(mist.get("cooldown_s"), 30, 600)
        c.int_in(mist.get("max_runtime_per_day_s"), 60, 3600)
        c.int_in(mist.get("manual_max_s"), 5, 30)

    aqua = c.dict_at(cfg, "aquaponics")
    if aqua is not None:
        if aqua.get("return_pump_mode") != "on":
            c.fail("CONFIG_INVALID")
        c.int_in(aqua.get("aerator_pause_max_s"), 60, 600)
        c.int_in(aqua.get("return_pump_pause_max_s"), 60, 600)

    tank = c.dict_at(cfg, "tank_temp")
    if tank is not None:
        c.num_in(tank.get("min_c"), 5, 40)
        c.num_in(tank.get("max_c"), 10, 45)
        if _is_num(tank.get("min_c")) and _is_num(tank.get("max_c")):
            if tank["max_c"] - tank["min_c"] < 2:
                c.fail("CONFIG_OUT_OF_RANGE")
        c.num_in(tank.get("offset_c"), -3.0, 3.0)

    sampling = c.dict_at(cfg, "sampling")
    if sampling is not None:
        c.int_in(sampling.get("sensor_ms"), 1000, 5000)
        c.int_in(sampling.get("temp_ms"), 2000, 30000)
        c.int_in(sampling.get("state_publish_s"), 2, 60)
        c.int_in(sampling.get("state_retain_s"), 10, 300)
        if _is_int(sampling.get("state_retain_s")) and _is_int(sampling.get("state_publish_s")):
            if sampling["state_retain_s"] < sampling["state_publish_s"]:
                c.fail("CONFIG_OUT_OF_RANGE")

    safety = c.dict_at(cfg, "safety")
    if safety is not None:
        if safety.get("command_ttl_s") != 30 or not _is_int(safety.get("command_ttl_s")):
            c.fail("CONFIG_INVALID")
        if safety.get("float_debounce_ms") != 3000 or not _is_int(safety.get("float_debounce_ms")):
            c.fail("CONFIG_INVALID")
        if safety.get("estop_debounce_ms") != 200 or not _is_int(safety.get("estop_debounce_ms")):
            c.fail("CONFIG_INVALID")

    driver = c.dict_at(cfg, "driver")
    if driver is not None:
        c.boolean(driver.get("active_high"))

    if c.code is not None:
        return False, c.code
    return True, None


def apply_calibration_overrides(cfg, overrides):
    """Patch zone calibration from {"1": [dry, wet], ...} when valid. Returns True if any applied."""
    from agrisync.domain.safety import calibration_valid
    if not isinstance(overrides, dict):
        return False
    changed = False
    zones = cfg["irrigation"]["zones"]
    for i, z in enumerate(zones):
        key = str(i + 1)
        pair = overrides.get(key)
        if isinstance(pair, (list, tuple)) and len(pair) == 2:
            dry, wet = pair[0], pair[1]
            if _is_int(dry) and _is_int(wet) and calibration_valid(dry, wet):
                z["calibration"]["dry_raw"] = dry
                z["calibration"]["wet_raw"] = wet
                changed = True
    return changed


def copy_config(cfg):
    return json.loads(json.dumps(cfg))
