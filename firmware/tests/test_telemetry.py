import json

from agrisync import telemetry
from agrisync.clock import parse_iso_utc
from agrisync.domain import modes, rules
from agrisync.domain.model import sync_zone_sensors
from helpers import blocks_for, healthy_state, run_cycle, set_soil

T0 = parse_iso_utc("2026-12-17T08:30:00Z")


def ctx(seq=1, synced=True):
    return {
        "device_id": "fl-esp32-001",
        "hardware_rev": "B",
        "fw": "h0-0.1.0",
        "boot_id": "a3f91c2e",
        "seq": seq,
        "now_utc_s": T0 + 1234.0 if synced else None,
        "uptime_ms": 1234567,
        "clock_synced": synced,
        "wifi_rssi": -66,
    }


def assert_invariants(snap):
    """Invariants from doc 05 section 4.2."""
    assert snap["schema"] == 1
    assert snap["source"] == "device"
    assert len(snap["sensors"]["soil"]) == 4
    assert len(snap["sensors"]["ir"]) == 4
    assert len(snap["actuators"]["irrigation"]) == 4
    for z in snap["actuators"]["irrigation"]:
        assert not (z["on"] and z["source"] == "off")
        assert not (z["on"] and z["blocked_by"] is not None)
        assert z["remaining_s"] >= 0
        assert z["today_runtime_s"] >= 0
    m = snap["actuators"]["mist"]
    assert not (m["on"] and m["source"] == "off")
    assert not (m["on"] and m["blocked_by"] is not None)
    rp = snap["actuators"]["return_pump"]
    assert rp["source"] in ("auto", "maintenance", "off")
    assert not (rp["on"] and rp["blocked_by"] is not None)
    aer = snap["actuators"]["aerator"]
    if not aer["on"]:
        assert aer["paused"] is True
        assert snap["mode"] == "MAINTENANCE"
        assert snap["livestock_mode"] == "model"
        assert aer["remaining_s"] > 0
    if snap["sensors"]["rain_tank"]["low"]:
        for z in snap["actuators"]["irrigation"]:
            assert z["on"] is False
            assert z["blocked_by"] in ("LOW_RAIN_WATER", "E_STOP_ENGAGED", "IO_EXPANDER_FAULT")
    estop = snap["sensors"]["estop"]
    if estop["engaged"] or not estop["valid"]:
        for z in snap["actuators"]["irrigation"]:
            assert z["on"] is False
        assert m["on"] is False
        assert rp["on"] is False
    # JSON serializable and modest size
    text = json.dumps(snap, separators=(",", ":"))
    assert len(text) < 2500


def test_snapshot_shape_and_content(cfg):
    st = healthy_state()
    st["day"] = "2026-12-17"
    run_cycle(st, cfg, 10.0)
    snap = telemetry.build_snapshot(st, cfg, ctx())
    assert set(snap.keys()) >= {
        "schema", "source", "device_id", "hardware_rev", "fw", "boot_id", "seq",
        "ts_utc", "uptime_ms", "clock_synced", "day", "mode", "livestock_mode",
        "config_version", "config_hash", "wifi", "sensors", "actuators", "alarms",
    }
    assert snap["ts_utc"] == "2026-12-17T08:50:34Z"
    assert snap["day"] == "2026-12-17"
    assert snap["wifi"] == {"rssi_dbm": -66}
    assert snap["actuators"]["return_pump"]["on"] is True
    assert snap["actuators"]["return_pump"]["source"] == "auto"
    assert snap["actuators"]["aerator"] == {"on": True, "paused": False, "remaining_s": 0}
    assert snap["sensors"]["air"] == {"temp_c": 28.0, "rh_pct": 50.0, "valid": True}
    assert_invariants(snap)


def test_snapshot_unsynced_clock_has_null_time(cfg):
    st = healthy_state()
    run_cycle(st, cfg, 0.0)
    snap = telemetry.build_snapshot(st, cfg, ctx(synced=False))
    assert snap["ts_utc"] is None
    assert snap["clock_synced"] is False
    assert snap["day"] is None
    assert_invariants(snap)


def test_invariants_when_low_water_running_and_invalid_soil(cfg):
    st = healthy_state()
    set_soil(st, 1, 20.0)
    modes.set_mode(st, "AUTO", 0.0, clock_synced=True)
    run_cycle(st, cfg, 0.0)
    assert st["zones"][0]["on"]
    st["sensors"]["rain_tank"]["low"] = True
    set_soil(st, 3, 0.0, valid=False, raw=0)
    run_cycle(st, cfg, 1.0)
    snap = telemetry.build_snapshot(st, cfg, ctx())
    assert_invariants(snap)
    assert snap["sensors"]["soil"][2]["valid"] is False
    assert snap["sensors"]["soil"][2]["pct"] == 0
    assert snap["actuators"]["irrigation"][0]["blocked_by"] == "LOW_RAIN_WATER"
    assert snap["actuators"]["irrigation"][2]["blocked_by"] == "LOW_RAIN_WATER" or \
        snap["actuators"]["irrigation"][2]["blocked_by"] == "LOW_RAIN_WATER"


def test_invariants_estop_and_expander_fault(cfg):
    st = healthy_state()
    modes.set_mode(st, "AUTO", 0.0, clock_synced=True)
    run_cycle(st, cfg, 0.0)
    st["sensors"]["estop"]["engaged"] = True
    run_cycle(st, cfg, 1.0)
    snap = telemetry.build_snapshot(st, cfg, ctx())
    assert_invariants(snap)
    assert snap["actuators"]["aerator"]["on"] is True
    assert all(z["blocked_by"] == "E_STOP_ENGAGED" for z in snap["actuators"]["irrigation"])
    assert snap["actuators"]["return_pump"]["blocked_by"] == "E_STOP_ENGAGED"

    st = healthy_state()
    modes.set_mode(st, "AUTO", 0.0, clock_synced=True)
    run_cycle(st, cfg, 1.0, expander_ok=False)
    st["sensors"]["sump"]["valid"] = False
    st["sensors"]["estop"]["valid"] = False
    st["sensors"]["estop"]["engaged"] = True
    snap = telemetry.build_snapshot(st, cfg, ctx())
    assert_invariants(snap)
    assert snap["actuators"]["aerator"]["on"] is True
    assert snap["actuators"]["return_pump"]["blocked_by"] == "IO_EXPANDER_FAULT"


def test_invariants_aerator_paused_only_in_maintenance(cfg):
    st = healthy_state()
    modes.enter_maintenance(st, 0.0)
    st["aerator"]["pause_until_s"] = 60.0
    run_cycle(st, cfg, 1.0)
    snap = telemetry.build_snapshot(st, cfg, ctx())
    assert_invariants(snap)
    aer = snap["actuators"]["aerator"]
    assert aer["on"] is False and aer["paused"] is True and aer["remaining_s"] == 59
    # leaving maintenance clears pause
    modes.exit_maintenance(st, 2.0)
    run_cycle(st, cfg, 2.0)
    snap = telemetry.build_snapshot(st, cfg, ctx())
    assert snap["actuators"]["aerator"] == {"on": True, "paused": False, "remaining_s": 0}
    assert_invariants(snap)


def test_pretty_status_contains_key_fields(cfg):
    st = healthy_state()
    run_cycle(st, cfg, 0.0)
    text = telemetry.pretty_status(st, 12.4, False, True, None)
    assert "AGRI_SYNC" in text
    assert "mode=MANUAL" in text
    assert "soil" in text and "alarms" in text
    assert "aerator ON" in text


def test_soil_snapshot_rounding(cfg):
    st = healthy_state()
    st["sensors"]["soil"][0] = {"zone": 1, "raw": 1840, "pct": 72.5, "valid": True}
    sync_zone_sensors(st)
    snap = telemetry.build_snapshot(st, cfg, ctx())
    assert snap["sensors"]["soil"][0] == {"zone": 1, "raw": 1840, "pct": 72.5, "valid": True}
