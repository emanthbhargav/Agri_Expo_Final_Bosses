from agrisync.clock import format_iso_utc, parse_iso_utc
from agrisync.domain import modes, rules
from agrisync.domain.commands import CommandProcessor
from helpers import blocks_for, healthy_state, run_cycle, set_soil

BASE = parse_iso_utc("2026-12-17T08:31:00Z")
NOW = BASE + 10.0  # 10 s into the 30 s TTL


_cmd_seq = [0]


def make_cmd(ctype, target=None, params=None, issued=BASE, expires=None,
             cmd_id=None, **extra):
    if expires is None:
        expires = issued + 30
    if cmd_id is None:
        _cmd_seq[0] += 1
        cmd_id = "auto-cmd-%d" % _cmd_seq[0]
    cmd = {
        "schema": 1,
        "cmd_id": cmd_id,
        "device_id": "fl-esp32-001",
        "type": ctype,
        "target": target,
        "params": params or {},
        "issued_at": format_iso_utc(issued),
        "expires_at": format_iso_utc(expires),
    }
    cmd.update(extra)
    return cmd


def handle(proc, cmd, state, cfg, now_utc=NOW, synced=True, now_s=10.0, blocks=None):
    if blocks is None:
        blocks = blocks_for(state)
    return proc.handle(cmd, state, cfg, now_utc, synced, now_s, blocks)


def test_run_actuator_accepted_and_starts_manual(state, cfg):
    proc = CommandProcessor("fl-esp32-001")
    acks = handle(proc, make_cmd("run_actuator", "irrigation.zone.1", {"duration_s": 30}), state, cfg)
    assert [a["status"] for a in acks] == ["accepted"]
    assert acks[0]["reason_code"] is None
    z = state["zones"][0]
    assert z["on"] and z["source"] == "manual" and z["stop_at_s"] == 40.0


def test_expired_command_rejected_without_actuation(state, cfg):
    proc = CommandProcessor("fl-esp32-001")
    cmd = make_cmd("run_actuator", "irrigation.zone.1", {"duration_s": 30},
                   issued=BASE - 60, expires=BASE - 1)
    acks = handle(proc, cmd, state, cfg)
    assert acks[0]["status"] == "rejected"
    assert acks[0]["reason_code"] == "COMMAND_EXPIRED"
    assert not state["zones"][0]["on"]


def test_command_at_exact_expiry_is_rejected(state, cfg):
    proc = CommandProcessor("fl-esp32-001")
    cmd = make_cmd("stop_irrigation", expires=BASE + 5)
    acks = handle(proc, cmd, state, cfg, now_utc=BASE + 5.001)
    assert acks[0]["reason_code"] == "COMMAND_EXPIRED"


def test_clock_unsynced_rejects_all_commands(state, cfg):
    proc = CommandProcessor("fl-esp32-001")
    acks = handle(proc, make_cmd("run_actuator", "irrigation.zone.1", {"duration_s": 10}),
                  state, cfg, synced=False)
    assert acks[0]["status"] == "rejected"
    assert acks[0]["reason_code"] == "CLOCK_UNSYNCED"
    assert not state["zones"][0]["on"]


def test_duplicate_cmd_id_returns_stored_ack_and_does_not_reexecute(state, cfg):
    proc = CommandProcessor("fl-esp32-001")
    cmd = make_cmd("run_actuator", "irrigation.zone.1", {"duration_s": 30}, cmd_id="dup-1")
    first = handle(proc, cmd, state, cfg)
    assert first[0]["status"] == "accepted"
    # re-delivery while the pump is running: must return the stored ack,
    # not ALREADY_RUNNING and not restart the timer
    second = handle(proc, cmd, state, cfg, now_s=20.0)
    assert second == first
    assert state["zones"][0]["stop_at_s"] == 40.0


def test_dedupe_cache_bounded(state, cfg):
    proc = CommandProcessor("fl-esp32-001")
    for i in range(40):
        cmd = make_cmd("stop_irrigation", cmd_id="c-%d" % i)
        handle(proc, cmd, state, cfg)
    assert len(proc._order) == 32
    # oldest evicted id can be processed again (new command, same id)
    acks = handle(proc, make_cmd("stop_irrigation", cmd_id="c-0"), state, cfg)
    assert acks[0]["status"] == "accepted"


def test_malformed_envelopes(state, cfg):
    proc = CommandProcessor("fl-esp32-001")
    assert handle(proc, "not-a-dict", state, cfg)[0]["reason_code"] == "INVALID_COMMAND"
    bad = make_cmd("stop_irrigation")
    bad["schema"] = 2
    assert handle(proc, bad, state, cfg)[0]["reason_code"] == "INVALID_COMMAND"
    bad = make_cmd("stop_irrigation")
    bad["device_id"] = "other-device"
    assert handle(proc, bad, state, cfg)[0]["reason_code"] == "INVALID_COMMAND"
    bad = make_cmd("stop_irrigation")
    bad["expires_at"] = "tomorrow"
    assert handle(proc, bad, state, cfg)[0]["reason_code"] == "INVALID_COMMAND"
    bad = make_cmd("stop_irrigation")
    bad["params"] = []
    assert handle(proc, bad, state, cfg)[0]["reason_code"] == "INVALID_PARAMS"
    assert handle(proc, make_cmd("do_something"), state, cfg)[0]["reason_code"] == "UNKNOWN_COMMAND"
    assert handle(proc, make_cmd("run_actuator", "irrigation.zone.9", {"duration_s": 10}), state, cfg)[0]["reason_code"] == "UNKNOWN_TARGET"
    assert handle(proc, make_cmd("run_actuator", "return_pump", {"duration_s": 10}), state, cfg)[0]["reason_code"] == "UNKNOWN_TARGET"


def test_duration_validation(state, cfg):
    proc = CommandProcessor("fl-esp32-001")
    cid = [0]

    def send(target, dur):
        cid[0] += 1
        return handle(proc, make_cmd("run_actuator", target, {"duration_s": dur}, cmd_id="d%d" % cid[0]), state, cfg)[0]

    assert send("irrigation.zone.1", 61)["reason_code"] == "DURATION_EXCEEDS_LIMIT"
    assert send("irrigation.zone.1", 4)["reason_code"] == "INVALID_DURATION"
    assert send("irrigation.zone.1", True)["reason_code"] == "INVALID_DURATION"
    assert send("irrigation.zone.1", "30")["reason_code"] == "INVALID_DURATION"
    assert send("mist", 31)["reason_code"] == "DURATION_EXCEEDS_LIMIT"
    assert send("mist", 4)["reason_code"] == "INVALID_DURATION"
    # boundary values accepted
    assert send("irrigation.zone.2", 5)["status"] == "accepted"
    assert send("irrigation.zone.3", 60)["status"] == "accepted"
    assert send("mist", 30)["status"] == "accepted"


def test_already_running_and_blocked_reasons(state, cfg):
    proc = CommandProcessor("fl-esp32-001")
    ok, _ = rules.start_zone_manual(state, 1, 30, 5.0, blocks_for(state))
    assert ok
    assert handle(proc, make_cmd("run_actuator", "irrigation.zone.1", {"duration_s": 10}), state, cfg)[0]["reason_code"] == "ALREADY_RUNNING"
    state["sensors"]["rain_tank"]["low"] = True
    acks = handle(proc, make_cmd("run_actuator", "irrigation.zone.2", {"duration_s": 10}), state, cfg)
    assert acks[0]["reason_code"] == "LOW_RAIN_WATER"
    state["sensors"]["rain_tank"]["low"] = False
    state["sensors"]["air"]["valid"] = False
    acks = handle(proc, make_cmd("run_actuator", "mist", {"duration_s": 10}), state, cfg)
    assert acks[0]["reason_code"] == "DHT_INVALID"


def test_stop_actuator_and_stop_irrigation(state, cfg):
    proc = CommandProcessor("fl-esp32-001")
    rules.start_zone_manual(state, 1, 30, 1.0, blocks_for(state))
    rules.start_zone_manual(state, 2, 30, 1.0, blocks_for(state))
    rules.start_mist_manual(state, 20, 1.0, blocks_for(state))
    run_cycle(state, cfg, 2.0)
    assert state["return_pump"]["on"] and state["aerator"]["on"]

    acks = handle(proc, make_cmd("stop_actuator", "irrigation.zone.1", cmd_id="s1"), state, cfg, now_s=3.0)
    assert [a["status"] for a in acks] == ["accepted", "completed"]
    assert not state["zones"][0]["on"]
    assert state["zones"][1]["on"]

    # idempotent: stopping an already stopped zone completes
    acks = handle(proc, make_cmd("stop_actuator", "irrigation.zone.1", cmd_id="s1b"), state, cfg, now_s=3.5)
    assert acks[-1]["status"] == "completed"

    acks = handle(proc, make_cmd("stop_irrigation", cmd_id="s2"), state, cfg, now_s=4.0)
    assert acks[-1]["status"] == "completed"
    assert not any(z["on"] for z in state["zones"])
    assert not state["mist"]["on"]
    assert state["return_pump"]["on"] is True
    assert state["aerator"]["on"] is True
    assert state["mode"] == "MANUAL"


def test_stop_actuator_works_even_when_blocked(state, cfg):
    proc = CommandProcessor("fl-esp32-001")
    ok, _ = rules.start_zone_manual(state, 1, 30, 1.0, blocks_for(state))
    assert ok
    state["sensors"]["estop"]["engaged"] = True
    acks = handle(proc, make_cmd("stop_actuator", "irrigation.zone.1"), state, cfg, now_s=2.0)
    assert acks[-1]["status"] == "completed"
    assert not state["zones"][0]["on"]


def test_set_mode_commands(state, cfg):
    proc = CommandProcessor("fl-esp32-001")
    set_soil(state, 1, 20.0)
    acks = handle(proc, make_cmd("set_mode", params={"mode": "AUTO"}, cmd_id="m1"), state, cfg, now_s=1.0)
    assert acks[-1]["status"] == "completed"
    assert state["mode"] == "AUTO"
    run_cycle(state, cfg, 1.0)
    assert state["zones"][0]["on"] and state["zones"][0]["source"] == "auto"
    # set_mode MANUAL stops auto pump, keeps return pump/aerator on
    acks = handle(proc, make_cmd("set_mode", params={"mode": "MANUAL"}, cmd_id="m2"), state, cfg, now_s=2.0)
    assert acks[-1]["status"] == "completed"
    assert state["mode"] == "MANUAL"
    assert not state["zones"][0]["on"]
    assert state["return_pump"]["on"] and state["aerator"]["on"]
    # invalid mode
    acks = handle(proc, make_cmd("set_mode", params={"mode": "PARTY"}, cmd_id="m3"), state, cfg)
    assert acks[0]["reason_code"] == "INVALID_PARAMS"


def test_enter_exit_maintenance_via_commands(state, cfg):
    proc = CommandProcessor("fl-esp32-001")
    handle(proc, make_cmd("set_mode", params={"mode": "AUTO"}, cmd_id="m1"), state, cfg, now_s=1.0)
    set_soil(state, 1, 20.0)
    run_cycle(state, cfg, 1.0)
    rules.start_mist_manual(state, 20, 1.0, blocks_for(state))
    assert state["zones"][0]["on"] and state["mist"]["on"]

    acks = handle(proc, make_cmd("enter_maintenance", cmd_id="em"), state, cfg, now_s=2.0)
    assert acks[-1]["status"] == "completed"
    assert state["mode"] == "MAINTENANCE"
    assert not any(z["on"] for z in state["zones"]) and not state["mist"]["on"]
    assert state["return_pump"]["on"] and state["aerator"]["on"]

    acks = handle(proc, make_cmd("enter_maintenance", cmd_id="em2"), state, cfg, now_s=3.0)
    assert acks[0]["reason_code"] == "MODE_NOT_ALLOWED"

    # run_actuator forbidden in MAINTENANCE
    acks = handle(proc, make_cmd("run_actuator", "irrigation.zone.1", {"duration_s": 10}, cmd_id="run1"), state, cfg, now_s=4.0)
    assert acks[0]["reason_code"] == "MODE_NOT_ALLOWED"

    acks = handle(proc, make_cmd("exit_maintenance", cmd_id="xm"), state, cfg, now_s=5.0)
    assert acks[-1]["status"] == "completed"
    assert state["mode"] == "AUTO"
    acks = handle(proc, make_cmd("exit_maintenance", cmd_id="xm2"), state, cfg, now_s=6.0)
    assert acks[0]["reason_code"] == "MODE_NOT_ALLOWED"


def test_pause_aerator_rules(state, cfg):
    proc = CommandProcessor("fl-esp32-001")
    # not in maintenance
    acks = handle(proc, make_cmd("pause_aerator", "aerator", {"duration_s": 60}, cmd_id="p1"), state, cfg)
    assert acks[0]["reason_code"] == "MAINTENANCE_REQUIRED"
    # duration bounds outside maintenance still checked first
    acks = handle(proc, make_cmd("pause_aerator", "aerator", {"duration_s": 59}, cmd_id="p2"), state, cfg)
    assert acks[0]["reason_code"] == "INVALID_DURATION"
    acks = handle(proc, make_cmd("pause_aerator", "aerator", {"duration_s": 601}, cmd_id="p3"), state, cfg)
    assert acks[0]["reason_code"] == "DURATION_EXCEEDS_LIMIT"
    # live mode protected
    modes.enter_maintenance(state, 1.0)
    cfg["site"]["livestock_mode"] = "live"
    acks = handle(proc, make_cmd("pause_aerator", "aerator", {"duration_s": 60}, cmd_id="p4"), state, cfg, now_s=2.0)
    assert acks[0]["reason_code"] == "LIVESTOCK_PROTECTED"
    cfg["site"]["livestock_mode"] = "model"
    # wrong target
    acks = handle(proc, make_cmd("pause_aerator", "return_pump", {"duration_s": 60}, cmd_id="p5"), state, cfg, now_s=2.0)
    assert acks[0]["reason_code"] == "UNKNOWN_TARGET"
    # valid pause
    acks = handle(proc, make_cmd("pause_aerator", "aerator", {"duration_s": 60}, cmd_id="p6"), state, cfg, now_s=10.0)
    assert acks[-1]["status"] == "completed"
    aer = state["aerator"]
    assert aer["paused"] is True and aer["on"] is False and aer["remaining_s"] == 60
    # second pause rejected
    acks = handle(proc, make_cmd("pause_aerator", "aerator", {"duration_s": 60}, cmd_id="p7"), state, cfg, now_s=11.0)
    assert acks[0]["reason_code"] == "ALREADY_PAUSED"
    # auto resume at expiry (70 s pause started at 10 s)
    run_cycle(state, cfg, 69.9)
    assert aer["paused"] is True
    run_cycle(state, cfg, 70.0)
    assert aer["paused"] is False and aer["on"] is True


def test_pause_return_pump_rules(state, cfg):
    proc = CommandProcessor("fl-esp32-001")
    modes.enter_maintenance(state, 1.0)
    run_cycle(state, cfg, 1.0)
    state["sensors"]["sump"]["low"] = True
    run_cycle(state, cfg, 2.0)
    acks = handle(proc, make_cmd("pause_return_pump", "return_pump", {"duration_s": 60}, cmd_id="rp1"),
                  state, cfg, now_s=2.0, blocks=blocks_for(state))
    assert acks[0]["reason_code"] == "SUMP_LOW"
    state["sensors"]["sump"]["low"] = False
    blocks = run_cycle(state, cfg, 3.0)
    assert state["return_pump"]["on"]
    acks = handle(proc, make_cmd("pause_return_pump", "return_pump", {"duration_s": 120}, cmd_id="rp2"),
                  state, cfg, now_s=3.0, blocks=blocks)
    assert acks[-1]["status"] == "completed"
    rp = state["return_pump"]
    assert rp["on"] is False and rp["source"] == "maintenance" and rp["remaining_s"] == 120
    assert state["aerator"]["on"] is True
    run_cycle(state, cfg, 123.0)
    assert rp["on"] is True


def test_estop_block_rejects_pause(state, cfg):
    proc = CommandProcessor("fl-esp32-001")
    modes.enter_maintenance(state, 1.0)
    state["sensors"]["estop"]["engaged"] = True
    blocks = blocks_for(state)
    acks = handle(proc, make_cmd("pause_aerator", "aerator", {"duration_s": 60}, cmd_id="pe1"),
                  state, cfg, now_s=2.0, blocks=blocks)
    assert acks[0]["reason_code"] == "E_STOP_ENGAGED"
