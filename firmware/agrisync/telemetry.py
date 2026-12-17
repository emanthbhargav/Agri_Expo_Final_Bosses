"""State snapshot and human-readable status formatting (doc 05 section 4).

Pure Python; shared by the serial telemetry and the future MQTT service.
"""
from agrisync.clock import format_iso_utc

SOIL_ZONES = 4


def _r(v, nd=1):
    if v is None:
        return None
    return round(float(v), nd)


def _int_s(v):
    if v is None:
        return 0
    if v < 0:
        return 0
    return int(v + 0.999)


def build_snapshot(state, cfg, ctx):
    """Build the schema-1 state snapshot exactly as specified in doc 05 section 4.1.

    ctx keys: device_id, hardware_rev, fw, boot_id, seq, now_utc_s,
              uptime_ms, clock_synced, wifi_rssi
    """
    s = state["sensors"]
    clock_synced = bool(ctx.get("clock_synced"))
    day = state.get("day") if clock_synced else None

    soil = []
    for rec in s["soil"]:
        valid = bool(rec["valid"])
        soil.append({
            "zone": rec["zone"],
            "raw": int(rec["raw"]) if valid or rec["raw"] else 0,
            "pct": _r(rec["pct"]) if valid else 0,
            "valid": valid,
        })

    air = {
        "temp_c": _r(s["air"]["temp_c"]) if s["air"]["valid"] else None,
        "rh_pct": _r(s["air"]["rh_pct"]) if s["air"]["valid"] else None,
        "valid": bool(s["air"]["valid"]),
    }
    tank = {
        "temp_c": _r(s["tank_water"]["temp_c"]) if s["tank_water"]["valid"] else None,
        "valid": bool(s["tank_water"]["valid"]),
    }
    ir = [{"zone": rec["zone"], "detected": bool(rec["detected"]), "valid": bool(rec["valid"])}
          for rec in s["ir"]]

    irr = []
    for z in state["zones"]:
        on = bool(z["on"])
        irr.append({
            "zone": z["zone"],
            "on": on,
            "source": z["source"] if on else "off",
            "remaining_s": _int_s(z["remaining_s"]) if on else 0,
            "today_runtime_s": int(round(z["today_runtime_s"])),
            "blocked_by": None if on else z["blocked_by"],
        })

    m = state["mist"]
    mist = {
        "on": bool(m["on"]),
        "source": m["source"] if m["on"] else "off",
        "remaining_s": _int_s(m["remaining_s"]) if m["on"] else 0,
        "today_runtime_s": int(round(m["today_runtime_s"])),
        "blocked_by": None if m["on"] else m["blocked_by"],
    }

    rp = state["return_pump"]
    return_pump = {
        "on": bool(rp["on"]),
        "source": rp["source"],
        "remaining_s": _int_s(rp["remaining_s"]) if not rp["on"] and rp["source"] == "maintenance" else 0,
        "blocked_by": rp["blocked_by"],
    }

    aer = state["aerator"]
    paused = bool(aer["paused"])
    aerator = {
        "on": bool(aer["on"]) and not paused,
        "paused": paused,
        "remaining_s": _int_s(aer["remaining_s"]) if paused else 0,
    }

    return {
        "schema": 1,
        "source": "device",
        "device_id": ctx.get("device_id", "fl-esp32-001"),
        "hardware_rev": ctx.get("hardware_rev", "B"),
        "fw": ctx.get("fw", "h0-0.1.0"),
        "boot_id": ctx.get("boot_id", "00000000"),
        "seq": int(ctx.get("seq", 0)),
        "ts_utc": format_iso_utc(ctx.get("now_utc_s")) if clock_synced else None,
        "uptime_ms": int(ctx.get("uptime_ms", 0)),
        "clock_synced": clock_synced,
        "day": day,
        "mode": state["mode"],
        "livestock_mode": cfg["site"]["livestock_mode"],
        "config_version": int(cfg.get("config_version", 0)),
        "config_hash": cfg.get("config_hash", "00000000"),
        "wifi": {"rssi_dbm": ctx.get("wifi_rssi")},
        "sensors": {
            "soil": soil,
            "air": air,
            "tank_water": tank,
            "rain_tank": {"low": bool(s["rain_tank"]["low"]), "valid": bool(s["rain_tank"]["valid"])},
            "sump": {"low": bool(s["sump"]["low"]), "valid": bool(s["sump"]["valid"])},
            "estop": {"engaged": bool(s["estop"]["engaged"]), "valid": bool(s["estop"]["valid"])},
            "ir": ir,
        },
        "actuators": {
            "irrigation": irr,
            "mist": mist,
            "return_pump": return_pump,
            "aerator": aerator,
        },
        "alarms": sorted(state["alarms"]),
    }


def pretty_status(state, uptime_s, clock_synced, expander_ok, day=None):
    """Compact multi-line status string for the USB serial console."""
    s = state["sensors"]
    parts = []
    parts.append("[%7.1fs] AGRI_SYNC mode=%s clock=%s day=%s" % (
        uptime_s, state["mode"], "SYNCED" if clock_synced else "unsynced", day or "-"))

    soil_txt = []
    for rec in s["soil"]:
        if rec["valid"]:
            soil_txt.append("Z%d %.1f%%" % (rec["zone"], rec["pct"]))
        else:
            soil_txt.append("Z%d --" % rec["zone"])
    air = s["air"]
    if air["valid"]:
        air_txt = "%.1fC %.0f%%" % (air["temp_c"], air["rh_pct"])
    else:
        air_txt = "--"
    tank = s["tank_water"]
    tank_txt = ("%.1fC" % tank["temp_c"]) if tank["valid"] else "--"
    rain_txt = ("LOW" if s["rain_tank"]["low"] else "OK")
    sump_txt = ("LOW" if s["sump"]["low"] else "OK") if s["sump"]["valid"] else "?"
    estop_txt = ("ENGAGED" if s["estop"]["engaged"] else "OK") if s["estop"]["valid"] else "?"
    parts.append("  soil: %s | air: %s | tank: %s | rain: %s sump: %s estop: %s" % (
        "  ".join(soil_txt), air_txt, tank_txt, rain_txt, sump_txt, estop_txt))

    act = []
    for z in state["zones"]:
        if z["on"]:
            act.append("Z%d ON(%s %ds)" % (z["zone"], z["source"], _int_s(z["remaining_s"])))
        else:
            blk = ("!" + z["blocked_by"]) if z["blocked_by"] else ""
            act.append("Z%d off%s" % (z["zone"], blk))
    m = state["mist"]
    if m["on"]:
        act.append("mist ON(%s %ds)" % (m["source"], _int_s(m["remaining_s"])))
    else:
        act.append("mist off%s" % (("!" + m["blocked_by"]) if m["blocked_by"] else ""))
    rp = state["return_pump"]
    act.append("return %s(%s%s)" % (
        "ON" if rp["on"] else "off", rp["source"],
        "" if rp["blocked_by"] is None else "!" + rp["blocked_by"]))
    aer = state["aerator"]
    if aer["paused"]:
        act.append("aerator PAUSED(%ds)" % _int_s(aer["remaining_s"]))
    else:
        act.append("aerator ON")
    parts.append("  " + " | ".join(act))

    alarms_txt = ", ".join(sorted(state["alarms"])) if state["alarms"] else "-"
    parts.append("  alarms: %s | expander: %s" % (
        alarms_txt, "OK" if expander_ok else "FAULT"))
    return "\n".join(parts)
