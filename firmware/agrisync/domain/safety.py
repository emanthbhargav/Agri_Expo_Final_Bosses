"""Safety blocks and sensor validity helpers (pure logic)."""

# Soil raw ADC counts outside this window are treated as invalid (open/short).
SOIL_RAW_MIN = 500
SOIL_RAW_MAX = 4000
SOIL_MIN_SEPARATION = 300   # abs(dry_raw - wet_raw) must be at least this


def clamp(value, lo, hi):
    if value < lo:
        return lo
    if value > hi:
        return hi
    return value


def calibration_valid(dry_raw, wet_raw):
    if not _is_int(dry_raw) or not _is_int(wet_raw):
        return False
    if not (0 <= dry_raw <= 4095 and 0 <= wet_raw <= 4095):
        return False
    return abs(dry_raw - wet_raw) >= SOIL_MIN_SEPARATION


def _is_int(v):
    return isinstance(v, int) and not isinstance(v, bool)


def soil_eval(raw, dry_raw, wet_raw):
    """Convert one soil ADC median to (pct, valid).

    pct = clamp(100 * (raw - dry_raw) / (wet_raw - dry_raw), 0, 100)
    Works for either probe polarity as long as dry_raw != wet_raw.
    """
    if not _is_int(raw):
        return 0.0, False
    if not calibration_valid(dry_raw, wet_raw):
        return 0.0, False
    if raw < SOIL_RAW_MIN or raw > SOIL_RAW_MAX:
        return 0.0, False
    pct = 100.0 * (raw - dry_raw) / (wet_raw - dry_raw)
    pct = clamp(pct, 0.0, 100.0)
    return round(pct, 1), True


def estop_blocked(state):
    estop = state["sensors"]["estop"]
    return bool(estop["engaged"] or not estop["valid"])


def compute_blocks(state, expander_ok):
    """Hard blocks computed every control cycle, highest priority first.

    Priority (doc 05 section 4.3):
      IO_EXPANDER_FAULT > E_STOP_ENGAGED > LOW_RAIN_WATER/SUMP_LOW
      > SENSOR_INVALID (auto irrigation) / DHT_INVALID (mist) > DAILY_LIMIT
    """
    s = state["sensors"]
    estop = bool(s["estop"]["engaged"] or not s["estop"]["valid"])
    rain_low = bool(s["rain_tank"]["low"])
    sump_low = bool(s["sump"]["low"])
    dht_invalid = not bool(s["air"]["valid"])

    expander_fault = not expander_ok

    if expander_fault:
        irrigation = "IO_EXPANDER_FAULT"
        mist = "IO_EXPANDER_FAULT"
        return_pump = "IO_EXPANDER_FAULT"
        spare = "IO_EXPANDER_FAULT"
    elif estop:
        irrigation = "E_STOP_ENGAGED"
        mist = "E_STOP_ENGAGED"
        return_pump = "E_STOP_ENGAGED"
        spare = "E_STOP_ENGAGED"
    else:
        spare = None
        irrigation = "LOW_RAIN_WATER" if rain_low else None
        return_pump = "SUMP_LOW" if sump_low else None
        mist = "DHT_INVALID" if dht_invalid else None

    return {
        "irrigation": irrigation,
        "mist": mist,
        "return_pump": return_pump,
        "spare": spare,
    }
