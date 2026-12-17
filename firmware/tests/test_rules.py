from agrisync.domain import modes, rules
from agrisync.domain.safety import compute_blocks
from helpers import blocks_for, healthy_state, run_cycle, set_soil


def _auto(state, cfg, now_s, expander_ok=True):
    """Put state in AUTO through the domain path (clock synced simulated)."""
    ok, reason = modes.set_mode(state, "AUTO", now_s, clock_synced=True)
    assert ok, reason
    return run_cycle(state, cfg, now_s, expander_ok)


def test_boot_defaults(state, cfg):
    assert state["mode"] == "MANUAL"
    assert state["aerator"]["on"] is True
    assert state["aerator"]["paused"] is False
    blocks = run_cycle(state, cfg, 0.0)
    assert state["return_pump"]["on"] is True
    assert state["return_pump"]["source"] == "auto"
    assert state["zones"][0]["on"] is False


def test_auto_irrigation_start_stop_hysteresis(state, cfg):
    set_soil(state, 1, 30.0)
    _auto(state, cfg, 0.0)
    z = state["zones"][0]
    assert z["on"] and z["source"] == "auto"
    assert z["remaining_s"] == 8
    assert z["blocked_by"] is None
    # still below off threshold, within max run
    set_soil(state, 1, 45.0)
    run_cycle(state, cfg, 3.0)
    assert z["on"]
    # reaches off threshold (55) -> stop
    set_soil(state, 1, 55.0)
    run_cycle(state, cfg, 4.0)
    assert not z["on"] and z["source"] == "off"
    assert z["last_stop_s"] == 4.0


def test_auto_irrigation_max_run(state, cfg):
    set_soil(state, 1, 20.0)
    _auto(state, cfg, 0.0)
    z = state["zones"][0]
    assert z["on"]
    run_cycle(state, cfg, 7.9)
    assert z["on"]
    run_cycle(state, cfg, 8.0)
    assert not z["on"]


def test_auto_irrigation_cooldown_default_300(state, cfg):
    set_soil(state, 1, 20.0)
    _auto(state, cfg, 0.0)
    z = state["zones"][0]
    run_cycle(state, cfg, 8.0)       # max run stop -> last_stop_s = 8
    assert not z["on"]
    run_cycle(state, cfg, 100.0)     # still dry, cooldown active
    assert not z["on"]
    assert z["blocked_by"] == "COOLDOWN"
    run_cycle(state, cfg, 307.9)
    assert not z["on"]
    run_cycle(state, cfg, 308.0)     # 300 s elapsed
    assert z["on"] and z["source"] == "auto"


def test_auto_irrigation_daily_cap(state, cfg):
    set_soil(state, 1, 20.0)
    _auto(state, cfg, 0.0)
    z = state["zones"][0]
    z["today_runtime_s"] = 360.0
    rules.stop_zone(state, 1, 5.0)
    run_cycle(state, cfg, 500.0)
    assert not z["on"]
    assert z["blocked_by"] == "DAILY_LIMIT"


def test_invalid_soil_blocks_auto_not_manual(state, cfg):
    set_soil(state, 1, 20.0, valid=False, raw=0)
    _auto(state, cfg, 0.0)
    z = state["zones"][0]
    assert not z["on"]
    assert z["blocked_by"] == "SENSOR_INVALID"
    blocks = blocks_for(state)
    ok, reason = rules.start_zone_manual(state, 1, 10, 1.0, blocks)
    assert ok, reason
    assert z["on"] and z["source"] == "manual"


def test_running_auto_pump_stops_when_sensor_invalid(state, cfg):
    set_soil(state, 1, 20.0)
    _auto(state, cfg, 0.0)
    z = state["zones"][0]
    assert z["on"]
    set_soil(state, 1, 0.0, valid=False, raw=0)
    run_cycle(state, cfg, 1.0)
    assert not z["on"]
    assert z["blocked_by"] == "SENSOR_INVALID"


def test_low_rain_stops_running_and_blocks_manual(state, cfg):
    set_soil(state, 1, 20.0)
    _auto(state, cfg, 0.0)
    z = state["zones"][0]
    ok, _ = rules.start_zone_manual(state, 2, 30, 1.0, blocks_for(state))
    assert ok
    state["sensors"]["rain_tank"]["low"] = True
    blocks = run_cycle(state, cfg, 2.0)
    assert blocks["irrigation"] == "LOW_RAIN_WATER"
    assert not z["on"]
    assert not state["zones"][1]["on"]
    assert state["zones"][1]["blocked_by"] == "LOW_RAIN_WATER"
    ok, reason = rules.start_zone_manual(state, 3, 10, 3.0, blocks_for(state))
    assert not ok and reason == "LOW_RAIN_WATER"


def test_estop_stops_everything_except_aerator(state, cfg):
    set_soil(state, 1, 20.0)
    state["sensors"]["air"] = {"temp_c": 28.0, "rh_pct": 40.0, "valid": True}
    _auto(state, cfg, 0.0)
    rules.start_mist_manual(state, 10, 1.0, blocks_for(state))
    assert state["zones"][0]["on"] and state["mist"]["on"]
    assert state["return_pump"]["on"]
    state["sensors"]["estop"]["engaged"] = True
    blocks = run_cycle(state, cfg, 2.0)
    assert blocks["spare"] == "E_STOP_ENGAGED"
    assert not state["zones"][0]["on"]
    assert not state["mist"]["on"]
    assert not state["return_pump"]["on"]
    assert state["return_pump"]["blocked_by"] == "E_STOP_ENGAGED"
    assert state["aerator"]["on"] is True
    assert state["aerator"]["paused"] is False


def test_sump_low_only_blocks_return_pump(state, cfg):
    set_soil(state, 1, 20.0)
    _auto(state, cfg, 0.0)
    state["sensors"]["sump"]["low"] = True
    run_cycle(state, cfg, 1.0)
    assert state["zones"][0]["on"]
    assert not state["return_pump"]["on"]
    assert state["return_pump"]["blocked_by"] == "SUMP_LOW"


def test_expander_fault_blocks_all(state, cfg):
    set_soil(state, 1, 20.0)
    _auto(state, cfg, 0.0)
    blocks = run_cycle(state, cfg, 1.0, expander_ok=False)
    assert blocks["irrigation"] == "IO_EXPANDER_FAULT"
    assert not state["zones"][0]["on"]
    assert not state["return_pump"]["on"]
    assert state["return_pump"]["blocked_by"] == "IO_EXPANDER_FAULT"
    assert state["aerator"]["on"] is True


def test_aerator_logical_on_even_while_return_blocked(state, cfg):
    # expander fault: aerator must be reported ON (relay de-energised, NC closed)
    run_cycle(state, cfg, 0.0, expander_ok=False)
    assert state["aerator"]["on"] is True
    assert state["aerator"]["paused"] is False


def test_manual_zone_timed_run_and_cooldown(state, cfg):
    ok, reason = rules.start_zone_manual(state, 1, 30, 10.0, blocks_for(state))
    assert ok, reason
    z = state["zones"][0]
    assert z["on"] and z["source"] == "manual"
    run_cycle(state, cfg, 39.9)
    assert z["on"]
    run_cycle(state, cfg, 40.0)
    assert not z["on"]
    assert z["last_stop_s"] == 40.0
    # switch to AUTO: dry zone cannot start before 300 s after manual stop
    set_soil(state, 1, 20.0)
    _auto(state, cfg, 41.0)
    assert not z["on"]
    run_cycle(state, cfg, 340.0)
    assert z["on"]


def test_manual_run_requires_not_already_running(state, cfg):
    ok, _ = rules.start_zone_manual(state, 1, 10, 1.0, blocks_for(state))
    assert ok
    ok, reason = rules.start_zone_manual(state, 1, 10, 2.0, blocks_for(state))
    assert not ok and reason == "ALREADY_RUNNING"


def test_manual_duration_zero_is_not_stored_as_automatic(state, cfg):
    # manual completion must never restart an automatic run in MANUAL
    ok, _ = rules.start_zone_manual(state, 1, 5, 1.0, blocks_for(state))
    assert ok
    run_cycle(state, cfg, 6.0)
    assert not state["zones"][0]["on"]


# ---------------------------------------------------------------------------
# mist
# ---------------------------------------------------------------------------

def test_auto_mist_hysteresis_max_run_cooldown(state, cfg):
    state["sensors"]["air"] = {"temp_c": 28.0, "rh_pct": 50.0, "valid": True}
    _auto(state, cfg, 0.0)
    m = state["mist"]
    assert m["on"] and m["source"] == "auto"
    assert m["remaining_s"] == 30
    # above on threshold but below off threshold -> keeps running
    state["sensors"]["air"] = {"temp_c": 28.0, "rh_pct": 60.0, "valid": True}
    run_cycle(state, cfg, 5.0)
    assert m["on"]
    # reaches off threshold
    state["sensors"]["air"] = {"temp_c": 28.0, "rh_pct": 65.0, "valid": True}
    run_cycle(state, cfg, 6.0)
    assert not m["on"]
    # cooldown 60 s
    state["sensors"]["air"] = {"temp_c": 28.0, "rh_pct": 50.0, "valid": True}
    run_cycle(state, cfg, 65.9)
    assert not m["on"]
    run_cycle(state, cfg, 66.0)
    assert m["on"]


def test_auto_mist_max_run_30(state, cfg):
    state["sensors"]["air"] = {"temp_c": 28.0, "rh_pct": 40.0, "valid": True}
    _auto(state, cfg, 0.0)
    m = state["mist"]
    run_cycle(state, cfg, 29.9)
    assert m["on"]
    run_cycle(state, cfg, 30.0)
    assert not m["on"]


def test_dht_invalid_stops_and_blocks_mist(state, cfg):
    state["sensors"]["air"] = {"temp_c": 28.0, "rh_pct": 40.0, "valid": True}
    _auto(state, cfg, 0.0)
    m = state["mist"]
    assert m["on"]
    state["sensors"]["air"] = {"temp_c": None, "rh_pct": None, "valid": False}
    blocks = run_cycle(state, cfg, 1.0)
    assert blocks["mist"] == "DHT_INVALID"
    assert not m["on"]
    assert m["blocked_by"] == "DHT_INVALID"
    ok, reason = rules.start_mist_manual(state, 10, 2.0, blocks_for(state))
    assert not ok and reason == "DHT_INVALID"


def test_manual_mist_timed(state, cfg):
    ok, reason = rules.start_mist_manual(state, 5, 100.0, blocks_for(state))
    assert ok, reason
    m = state["mist"]
    assert m["on"] and m["source"] == "manual"
    run_cycle(state, cfg, 105.0)
    assert not m["on"]


# ---------------------------------------------------------------------------
# modes / maintenance / aquaponics
# ---------------------------------------------------------------------------

def test_set_mode_auto_requires_clock(state, cfg):
    ok, reason = modes.set_mode(state, "AUTO", 0.0, clock_synced=False)
    assert not ok and reason == "CLOCK_UNSYNCED"
    ok, reason = modes.set_mode(state, "AUTO", 0.0, clock_synced=True)
    assert ok


def test_manual_exit_stops_auto_but_not_manual_runs(state, cfg):
    set_soil(state, 1, 20.0)
    set_soil(state, 2, 50.0)
    _auto(state, cfg, 0.0)
    assert state["zones"][0]["on"] and state["zones"][0]["source"] == "auto"
    # start a manual run on zone 2 while in AUTO
    ok, reason = rules.start_zone_manual(state, 2, 30, 1.0, blocks_for(state))
    assert ok, reason
    ok, reason = modes.set_mode(state, "MANUAL", 2.0, clock_synced=True)
    assert ok, reason
    assert state["mode"] == "MANUAL"
    assert not state["zones"][0]["on"]        # auto run stopped
    assert state["zones"][1]["on"]            # manual timed run continues
    assert state["return_pump"]["on"]         # never stopped by mode change
    assert state["aerator"]["on"]
    # auto rules no longer start anything in MANUAL
    set_soil(state, 1, 20.0)
    run_cycle(state, cfg, 500.0)
    assert not state["zones"][0]["on"]


def test_enter_maintenance_stops_all_irrigation_and_mist_keeps_aquaponics(state, cfg):
    set_soil(state, 1, 20.0)
    _auto(state, cfg, 0.0)
    rules.start_zone_manual(state, 2, 30, 1.0, blocks_for(state))
    rules.start_mist_manual(state, 10, 1.0, blocks_for(state))
    ok, reason = modes.enter_maintenance(state, 2.0)
    assert ok, reason
    assert state["mode"] == "MAINTENANCE"
    assert state["prev_mode"] == "AUTO"
    assert not any(z["on"] for z in state["zones"])
    assert not state["mist"]["on"]
    run_cycle(state, cfg, 3.0)
    assert state["return_pump"]["on"] is True
    assert state["aerator"]["on"] is True
    assert state["aerator"]["paused"] is False


def test_exit_maintenance_restores_previous_mode(state, cfg):
    _auto(state, cfg, 0.0)
    modes.enter_maintenance(state, 1.0)
    ok, reason = modes.exit_maintenance(state, 2.0)
    assert ok, reason
    assert state["mode"] == "AUTO"
    assert state["prev_mode"] is None
    ok, reason = modes.set_mode(state, "AUTO", 3.0, clock_synced=True)
    assert ok  # idempotent no-op
    ok, reason = modes.exit_maintenance(state, 4.0)
    assert not ok and reason == "MODE_NOT_ALLOWED"


def test_set_mode_cannot_leave_maintenance_directly(state, cfg):
    modes.enter_maintenance(state, 0.0)
    ok, reason = modes.set_mode(state, "AUTO", 1.0, clock_synced=True)
    assert not ok and reason == "MODE_NOT_ALLOWED"
    ok, reason = modes.set_mode(state, "MANUAL", 1.0, clock_synced=True)
    assert not ok and reason == "MODE_NOT_ALLOWED"


def test_enter_maintenance_rejects_when_already_there(state, cfg):
    modes.enter_maintenance(state, 0.0)
    ok, reason = modes.enter_maintenance(state, 1.0)
    assert not ok and reason == "MODE_NOT_ALLOWED"


def test_aerator_pause_and_auto_resume(state, cfg):
    modes.enter_maintenance(state, 0.0)
    run_cycle(state, cfg, 0.0)
    aer = state["aerator"]
    aer["pause_until_s"] = 60.0   # what the command layer sets (60 s pause)
    run_cycle(state, cfg, 1.0)
    assert aer["paused"] is True and aer["on"] is False
    assert aer["remaining_s"] == 59
    run_cycle(state, cfg, 59.9)
    assert aer["paused"] is True
    run_cycle(state, cfg, 60.0)
    assert aer["paused"] is False and aer["on"] is True


def test_aerator_pause_resumes_on_mode_exit_estop_and_expander_fault(state, cfg):
    modes.enter_maintenance(state, 0.0)
    aer = state["aerator"]
    aer["pause_until_s"] = 1000.0
    run_cycle(state, cfg, 1.0)
    assert aer["paused"]
    # E-stop: pause cleared, aerator ON
    state["sensors"]["estop"]["engaged"] = True
    run_cycle(state, cfg, 2.0)
    assert aer["paused"] is False and aer["on"] is True
    state["sensors"]["estop"]["engaged"] = False
    run_cycle(state, cfg, 3.0)
    # expander fault
    aer["pause_until_s"] = 1000.0
    run_cycle(state, cfg, 4.0)
    assert aer["paused"]
    run_cycle(state, cfg, 5.0, expander_ok=False)
    assert aer["paused"] is False and aer["on"] is True
    run_cycle(state, cfg, 6.0)
    # mode exit
    aer["pause_until_s"] = 1000.0
    run_cycle(state, cfg, 7.0)
    assert aer["paused"]
    modes.exit_maintenance(state, 8.0)
    run_cycle(state, cfg, 8.0)
    assert aer["paused"] is False and aer["on"] is True


def test_return_pump_pause_resume_and_blocks(state, cfg):
    modes.enter_maintenance(state, 0.0)
    rp = state["return_pump"]
    rp["pause_until_s"] = 60.0
    run_cycle(state, cfg, 1.0)
    assert rp["on"] is False and rp["source"] == "maintenance"
    assert rp["remaining_s"] == 59 and rp["blocked_by"] is None
    run_cycle(state, cfg, 60.0)
    assert rp["on"] is True
    # sump low overrides pause
    rp["pause_until_s"] = 60.0
    state["sensors"]["sump"]["low"] = True
    run_cycle(state, cfg, 61.0)
    assert rp["on"] is False and rp["blocked_by"] == "SUMP_LOW"
    assert rp["pause_until_s"] is None
    state["sensors"]["sump"]["low"] = False
    run_cycle(state, cfg, 62.0)
    assert rp["on"] is True
