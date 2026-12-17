import json

from agrisync.clock import Clock, parse_iso_utc
from agrisync.domain import modes
from agrisync.services.serial_cli import SerialCLI
from helpers import healthy_state, run_cycle


class FakeLoop:
    def __init__(self, state):
        self.expander_ok = True
        self.state = state

    def snapshot(self):
        return {"schema": 1, "mode": self.state["mode"], "alarms": sorted(self.state["alarms"])}


def make_cli(cfg, synced=True):
    st = healthy_state()
    t = [10.0]
    clock = Clock(lambda: t[0])
    if synced:
        clock.sync_to_epoch(parse_iso_utc("2026-12-17T08:30:00Z"))
    loop = FakeLoop(st)
    cli = SerialCLI(loop, st, cfg, clock, store=None)
    return cli, st, loop, t


def test_help_and_unknown(cfg):
    cli, st, loop, t = make_cli(cfg)
    assert "help" in cli.handle_line("help", 10000).lower()
    assert cli.handle_line("", 10000) is None
    assert cli.handle_line("   ", 10000) is None
    assert cli.handle_line("banana", 10000).startswith("ERR")


def test_status_and_json(cfg):
    cli, st, loop, t = make_cli(cfg)
    run_cycle(st, cfg, 10.0)
    out = cli.handle_line("status", 10000)
    assert "mode=MANUAL" in out and "AGRI_SYNC" in out
    js = json.loads(cli.handle_line("json", 10000))
    assert js["schema"] == 1 and js["mode"] == "MANUAL"


def test_mode_commands_bench_and_sync(cfg):
    cli, st, loop, t = make_cli(cfg, synced=False)
    out = cli.handle_line("mode auto", 10000)
    assert out.startswith("OK mode=AUTO")
    assert "bench" in out
    assert st["mode"] == "AUTO"
    assert cli.handle_line("mode manual", 10000).startswith("OK mode=MANUAL")
    assert cli.handle_line("mode banana", 10000).startswith("ERR")
    assert cli.handle_line("maint", 10000).startswith("OK mode=MAINTENANCE")
    assert cli.handle_line("maint", 10000).startswith("REJECTED MODE_NOT_ALLOWED")
    assert cli.handle_line("exit-maint", 10000).startswith("OK mode=MANUAL")


def test_run_and_stop(cfg):
    cli, st, loop, t = make_cli(cfg)
    assert cli.handle_line("run z1 30", 10000).startswith("OK")
    z = st["zones"][0]
    assert z["on"] and z["source"] == "manual" and z["stop_at_s"] == 40.0
    assert "ALREADY_RUNNING" in cli.handle_line("run 1 10", 11000)
    assert "DURATION_EXCEEDS_LIMIT" in cli.handle_line("run z2 61", 11000)
    assert cli.handle_line("run mist 20", 11000).startswith("OK")
    assert st["mist"]["on"]
    assert "DHT_INVALID" not in cli.handle_line("run mist 5", 11000)  # already running
    assert "ALREADY_RUNNING" in cli.handle_line("run mist 5", 11000)
    assert cli.handle_line("stop z1", 12000).startswith("OK")
    assert not z["on"]
    assert cli.handle_line("stop all", 12000).startswith("OK")
    assert not st["mist"]["on"]
    # unknown target
    assert "UNKNOWN_TARGET" in cli.handle_line("stop z9", 12000)


def test_low_water_rejects_cli_run(cfg):
    cli, st, loop, t = make_cli(cfg)
    st["sensors"]["rain_tank"]["low"] = True
    assert "LOW_RAIN_WATER" in cli.handle_line("run z1 10", 10000)


def test_pause_requires_maintenance_and_bounds(cfg):
    cli, st, loop, t = make_cli(cfg)
    assert "MAINTENANCE_REQUIRED" in cli.handle_line("pause aerator 60", 10000)
    cli.handle_line("maint", 10000)
    assert "INVALID_DURATION" in cli.handle_line("pause aerator 59", 10000)
    assert "DURATION_EXCEEDS_LIMIT" in cli.handle_line("pause aerator 601", 10000)
    assert cli.handle_line("pause aerator 60", 10000).startswith("OK")
    aer = st["aerator"]
    assert aer["paused"] is True and aer["on"] is False and aer["remaining_s"] == 60
    assert "ALREADY_PAUSED" in cli.handle_line("pause aerator 60", 11000)
    assert cli.handle_line("pause return 120", 11000).startswith("OK")
    rp = st["return_pump"]
    assert rp["on"] is False and rp["source"] == "maintenance"
    # exit maintenance clears everything
    assert cli.handle_line("exit-maint", 12000).startswith("OK")
    assert st["aerator"]["paused"] is False and st["aerator"]["on"] is True
    assert st["return_pump"]["on"] is True


def test_pause_live_mode_rejected(cfg):
    cli, st, loop, t = make_cli(cfg)
    cli.handle_line("maint", 10000)
    cfg["site"]["livestock_mode"] = "live"
    assert "LIVESTOCK_PROTECTED" in cli.handle_line("pause aerator 60", 10000)


def test_cal_show_and_set(cfg):
    cli, st, loop, t = make_cli(cfg)
    out = cli.handle_line("cal", 10000)
    assert "Z1 dry=3000 wet=1400" in out
    assert "invalid calibration" in cli.handle_line("cal 1 2000 1900", 10000)
    assert cli.handle_line("cal 1 3100 1500", 10000).startswith("OK")
    cal = cfg["irrigation"]["zones"][0]["calibration"]
    assert (cal["dry_raw"], cal["wet_raw"]) == (3100, 1500)
    assert "zone must be 1-4" in cli.handle_line("cal 5 3100 1500", 10000)
