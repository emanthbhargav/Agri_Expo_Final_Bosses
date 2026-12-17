"""Automatic rules, manual timed runs, and aquaponics logic (pure logic).

All functions take ``now_s`` (monotonic seconds since boot) and the hard
``blocks`` dict produced by safety.compute_blocks().
"""
from agrisync.domain.model import sync_zone_sensors


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------

def _stop_zone(z, now_s):
    z["on"] = False
    z["source"] = "off"
    z["remaining_s"] = 0
    z["started_s"] = None
    z["stop_at_s"] = None
    z["last_stop_s"] = now_s


def stop_zone(state, zone_no, now_s):
    _stop_zone(state["zones"][zone_no - 1], now_s)


def _stop_mist(state, now_s):
    m = state["mist"]
    m["on"] = False
    m["source"] = "off"
    m["remaining_s"] = 0
    m["started_s"] = None
    m["stop_at_s"] = None
    m["last_stop_s"] = now_s


def stop_mist(state, now_s):
    _stop_mist(state, now_s)


def stop_all_irrigation(state, now_s):
    """Stop all four irrigation pumps and the mist maker (never return/aerator)."""
    for z in state["zones"]:
        if z["on"]:
            _stop_zone(z, now_s)
    if state["mist"]["on"]:
        _stop_mist(state, now_s)


def _zone_cfg(cfg):
    return cfg["irrigation"]["zones"]


# ---------------------------------------------------------------------------
# hard safety overrides (run before any mode rule)
# ---------------------------------------------------------------------------

def apply_hard_blocks(state, blocks, now_s):
    """Stop every actuator whose hard block is active and cancel pauses."""
    if blocks["irrigation"]:
        for z in state["zones"]:
            if z["on"]:
                _stop_zone(z, now_s)
    if blocks["mist"] or not state["sensors"]["air"]["valid"]:
        if state["mist"]["on"]:
            _stop_mist(state, now_s)

    # Return-pump pause is not allowed to survive a block or leaving MAINTENANCE.
    rp = state["return_pump"]
    if rp["pause_until_s"] is not None:
        if blocks["return_pump"] or state["mode"] != "MAINTENANCE":
            rp["pause_until_s"] = None

    # Aerator pause must resume on E-stop / expander fault / mode exit.
    aer = state["aerator"]
    if aer["pause_until_s"] is not None:
        if blocks["spare"] or state["mode"] != "MAINTENANCE":
            aer["pause_until_s"] = None


def complete_timed_runs(state, now_s):
    """Stop manual timed runs whose duration has elapsed."""
    for z in state["zones"]:
        if z["on"] and z["source"] == "manual" and now_s >= z["stop_at_s"]:
            _stop_zone(z, now_s)
    m = state["mist"]
    if m["on"] and m["source"] == "manual" and now_s >= m["stop_at_s"]:
        _stop_mist(state, now_s)


# ---------------------------------------------------------------------------
# manual runs (used by commands and the serial service CLI)
# ---------------------------------------------------------------------------

def start_zone_manual(state, zone_no, duration_s, now_s, blocks):
    """Returns (ok, reason_code)."""
    if state["mode"] == "MAINTENANCE":
        return False, "MODE_NOT_ALLOWED"
    if not (1 <= zone_no <= 4):
        return False, "UNKNOWN_TARGET"
    z = state["zones"][zone_no - 1]
    if z["on"]:
        return False, "ALREADY_RUNNING"
    if blocks["irrigation"]:
        return False, blocks["irrigation"]
    z["on"] = True
    z["source"] = "manual"
    z["started_s"] = now_s
    z["stop_at_s"] = now_s + duration_s
    z["remaining_s"] = int(duration_s)
    z["blocked_by"] = None
    return True, None


def start_mist_manual(state, duration_s, now_s, blocks):
    if state["mode"] == "MAINTENANCE":
        return False, "MODE_NOT_ALLOWED"
    m = state["mist"]
    if m["on"]:
        return False, "ALREADY_RUNNING"
    if blocks["mist"]:
        return False, blocks["mist"]
    m["on"] = True
    m["source"] = "manual"
    m["started_s"] = now_s
    m["stop_at_s"] = now_s + duration_s
    m["remaining_s"] = int(duration_s)
    m["blocked_by"] = None
    return True, None


# ---------------------------------------------------------------------------
# AUTO irrigation
# ---------------------------------------------------------------------------

def run_irrigation_auto(state, cfg, now_s, blocks):
    sync_zone_sensors(state)
    zones_cfg = _zone_cfg(cfg)
    for i, z in enumerate(state["zones"]):
        zc = zones_cfg[i]
        if z["on"]:
            if z["source"] == "auto":
                elapsed = now_s - z["started_s"]
                if (not z["valid"]
                        or z["pct"] >= zc["off_above_pct"]
                        or elapsed >= zc["max_run_s"]):
                    _stop_zone(z, now_s)
                    continue
            # remaining time estimate (both auto and manual)
            z["remaining_s"] = int(max(0.0, z["stop_at_s"] - now_s) + 0.999)
            continue

        # not running: try to start an automatic run
        if blocks["irrigation"]:
            continue
        if not zc["enabled"] or not z["valid"]:
            continue
        if z["pct"] > zc["on_below_pct"]:
            continue
        if z["today_runtime_s"] >= zc["max_runtime_per_day_s"]:
            continue
        if (z["last_stop_s"] is not None
                and (now_s - z["last_stop_s"]) < zc["cooldown_s"]):
            continue
        z["on"] = True
        z["source"] = "auto"
        z["started_s"] = now_s
        z["stop_at_s"] = now_s + zc["max_run_s"]
        z["remaining_s"] = int(zc["max_run_s"])
        z["blocked_by"] = None


# ---------------------------------------------------------------------------
# AUTO mist
# ---------------------------------------------------------------------------

def run_mist_auto(state, cfg, now_s, blocks):
    mc = cfg["mist"]
    m = state["mist"]
    air = state["sensors"]["air"]
    if m["on"]:
        if m["source"] == "auto":
            elapsed = now_s - m["started_s"]
            rh = air["rh_pct"]
            if (not air["valid"]
                    or (rh is not None and rh >= mc["off_above_rh"])
                    or elapsed >= mc["max_run_s"]):
                _stop_mist(state, now_s)
                return
        m["remaining_s"] = int(max(0.0, m["stop_at_s"] - now_s) + 0.999)
        return

    if blocks["mist"] or not mc["enabled"] or not air["valid"]:
        return
    rh = air["rh_pct"]
    if rh is None or rh > mc["on_below_rh"]:
        return
    if m["today_runtime_s"] >= mc["max_runtime_per_day_s"]:
        return
    if m["last_stop_s"] is not None and (now_s - m["last_stop_s"]) < mc["cooldown_s"]:
        return
    m["on"] = True
    m["source"] = "auto"
    m["started_s"] = now_s
    m["stop_at_s"] = now_s + mc["max_run_s"]
    m["remaining_s"] = int(mc["max_run_s"])
    m["blocked_by"] = None


# ---------------------------------------------------------------------------
# aquaponics: return pump (default ON) and fail-safe aerator
# ---------------------------------------------------------------------------

def update_aquaponics(state, cfg, now_s, blocks):
    model_mode = cfg["site"]["livestock_mode"] == "model"

    rp = state["return_pump"]
    if rp["pause_until_s"] is not None:
        if (now_s >= rp["pause_until_s"]
                or state["mode"] != "MAINTENANCE"
                or not model_mode
                or blocks["return_pump"] in ("IO_EXPANDER_FAULT", "E_STOP_ENGAGED")):
            rp["pause_until_s"] = None

    if blocks["return_pump"]:
        rp["on"] = False
        rp["source"] = "off"
        rp["remaining_s"] = 0
        rp["blocked_by"] = blocks["return_pump"]
    elif rp["pause_until_s"] is not None:
        rp["on"] = False
        rp["source"] = "maintenance"
        rp["blocked_by"] = None
        rp["remaining_s"] = int(max(0.0, rp["pause_until_s"] - now_s) + 0.999)
    else:
        rp["on"] = True
        rp["source"] = "maintenance" if state["mode"] == "MAINTENANCE" else "auto"
        rp["blocked_by"] = None
        rp["remaining_s"] = 0

    aer = state["aerator"]
    if aer["pause_until_s"] is not None:
        if (now_s >= aer["pause_until_s"]
                or state["mode"] != "MAINTENANCE"
                or not model_mode
                or blocks["spare"]):
            aer["pause_until_s"] = None

    if aer["pause_until_s"] is not None:
        aer["paused"] = True
        aer["on"] = False
        aer["remaining_s"] = int(max(0.0, aer["pause_until_s"] - now_s) + 0.999)
    else:
        # Fail-safe ON: relay K7 de-energised, NC contact closed.
        aer["paused"] = False
        aer["on"] = True
        aer["remaining_s"] = 0


# ---------------------------------------------------------------------------
# blocked_by reporting (state snapshot invariants)
# ---------------------------------------------------------------------------

def _zone_blocked_by(z, zc, now_s, blocks_irrigation):
    if blocks_irrigation:
        return blocks_irrigation
    if not z["valid"]:
        return "SENSOR_INVALID"
    dry_enough = z["pct"] <= zc["on_below_pct"]
    if dry_enough and z["today_runtime_s"] >= zc["max_runtime_per_day_s"]:
        return "DAILY_LIMIT"
    if (dry_enough
            and z["last_stop_s"] is not None
            and (now_s - z["last_stop_s"]) < zc["cooldown_s"]):
        return "COOLDOWN"
    return None


def update_blocked_by(state, cfg, now_s, blocks):
    sync_zone_sensors(state)
    zones_cfg = _zone_cfg(cfg)
    for i, z in enumerate(state["zones"]):
        if z["on"]:
            z["blocked_by"] = None
        else:
            z["remaining_s"] = 0
            z["blocked_by"] = _zone_blocked_by(
                z, zones_cfg[i], now_s, blocks["irrigation"])

    mc = cfg["mist"]
    m = state["mist"]
    if m["on"]:
        m["blocked_by"] = None
    else:
        m["remaining_s"] = 0
        if blocks["mist"]:
            m["blocked_by"] = blocks["mist"]
        else:
            air = state["sensors"]["air"]
            rh = air["rh_pct"]
            humid_enough = air["valid"] and rh is not None and rh <= mc["on_below_rh"]
            if humid_enough and m["today_runtime_s"] >= mc["max_runtime_per_day_s"]:
                m["blocked_by"] = "DAILY_LIMIT"
            elif (humid_enough and m["last_stop_s"] is not None
                    and (now_s - m["last_stop_s"]) < mc["cooldown_s"]):
                m["blocked_by"] = "COOLDOWN"
            else:
                m["blocked_by"] = None
