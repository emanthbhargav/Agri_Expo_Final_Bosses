"""End-to-end portable test: SensorHub + ControlLoop with a fake HAL."""
from agrisync.clock import Clock, parse_iso_utc
from agrisync.domain import modes
from agrisync.domain.alarms import AlarmManager
from agrisync.domain.model import new_state
from agrisync.services.control import ControlLoop
from agrisync.services.sensors import SensorHub
from helpers import FakeHal


class Rig:
    def __init__(self, cfg):
        self.cfg = cfg
        self.hal = FakeHal()
        self.state = new_state()
        self.alarms = AlarmManager()
        self.t = [0.0]
        self.clock = Clock(lambda: self.t[0])
        self.lines = []
        self.hub = SensorHub(self.hal, self.state, cfg, self.alarms, 0)
        self.loop = ControlLoop(
            cfg, self.state, self.hal, self.hub, self.clock, self.alarms,
            emit=self.lines.append, boot_id="test0001")

    def seconds(self, start_ms, end_ms, step_ms=100):
        ms = start_ms
        while ms <= end_ms:
            self.t[0] = ms / 1000.0
            self.loop.step(ms)
            ms += step_ms

    def snapshot(self):
        return self.loop.snapshot()


def test_healthy_boot_telemetry_and_outputs(cfg):
    rig = Rig(cfg)
    rig.seconds(0, 2500)
    st = rig.state
    assert st["mode"] == "MANUAL"
    assert st["return_pump"]["on"] is True
    assert st["aerator"]["on"] is True and st["aerator"]["paused"] is False
    assert st["alarms"] == set()
    snap = rig.snapshot()
    assert snap["mode"] == "MANUAL"
    assert snap["sensors"]["rain_tank"] == {"low": False, "valid": True}
    assert snap["sensors"]["sump"] == {"low": False, "valid": True}
    assert snap["sensors"]["estop"] == {"engaged": False, "valid": True}
    assert snap["sensors"]["air"]["valid"] is True
    assert snap["sensors"]["tank_water"]["valid"] is True
    assert all(z["valid"] for z in snap["sensors"]["soil"])
    assert snap["sensors"]["soil"][0]["pct"] == 50.0
    last = rig.hal.applied[-1]
    assert last["expander_ok"] is True
    assert last["active_high"] is True
    assert last["zones"] == [False, False, False, False]
    assert last["mist"] is False
    assert last["return_pump"] is True      # K6 energised
    assert last["aerator_paused"] is False  # K7 de-energised -> NC -> aerator ON
    assert rig.hal.fed == len(rig.hal.applied)
    assert any("AGRI_SYNC mode=MANUAL" in line for line in rig.lines)


def test_auto_irrigation_and_low_water_block_in_loop(cfg):
    rig = Rig(cfg)
    rig.clock.sync_to_epoch(parse_iso_utc("2026-12-17T08:30:00Z"))
    rig.hal.soil_raw[0] = 2800   # 12.5% -> below 35% on threshold
    modes.set_mode(rig.state, "AUTO", 0.0, clock_synced=True)
    rig.seconds(0, 1000)
    z1 = rig.state["zones"][0]
    assert z1["on"] and z1["source"] == "auto"
    assert rig.hal.applied[-1]["zones"] == [True, False, False, False]

    # low water raw asserted at t=3.5 s -> 3 s debounce -> block at t=6.5 s
    rig.seconds(1100, 3400)
    assert rig.state["sensors"]["rain_tank"]["low"] is False
    assert "LOW_RAIN_WATER" not in rig.state["alarms"]
    assert rig.state["zones"][0]["on"] is True
    rig.hal.rain_raw = True
    rig.seconds(3500, 6400)
    assert rig.state["sensors"]["rain_tank"]["low"] is False
    assert rig.state["zones"][0]["on"] is True
    rig.seconds(6500, 6500)
    assert rig.state["sensors"]["rain_tank"]["low"] is True
    assert "LOW_RAIN_WATER" in rig.state["alarms"]
    assert rig.state["zones"][0]["on"] is False
    assert rig.hal.applied[-1]["zones"][0] is False
    snap = rig.snapshot()
    assert snap["alarms"] == ["LOW_RAIN_WATER"]
    assert snap["actuators"]["irrigation"][0]["blocked_by"] == "LOW_RAIN_WATER"
    assert any("EVENT alarm.raised LOW_RAIN_WATER severity=critical" in l for l in rig.lines)

    # recovery needs 5 s stable OK: flip OK at 6.6 s -> clears at 11.6 s
    rig.hal.rain_raw = False
    rig.seconds(6600, 11500)
    assert rig.state["sensors"]["rain_tank"]["low"] is True
    assert "LOW_RAIN_WATER" in rig.state["alarms"]
    rig.seconds(11600, 11600)
    assert rig.state["sensors"]["rain_tank"]["low"] is False
    assert "LOW_RAIN_WATER" not in rig.state["alarms"]
    assert any("EVENT alarm.cleared LOW_RAIN_WATER severity=critical" in l for l in rig.lines)
    snap = rig.snapshot()
    # zone is in 300 s cooldown after safety stop, so it is off but not blocked by water
    assert snap["actuators"]["irrigation"][0]["on"] is False
    assert snap["actuators"]["irrigation"][0]["blocked_by"] == "COOLDOWN"


def test_expander_fault_and_recovery_in_loop(cfg):
    rig = Rig(cfg)
    rig.seconds(0, 500)
    assert rig.state["return_pump"]["on"] is True
    assert rig.state["alarms"] == set()

    rig.hal.expander_ok = False
    rig.seconds(600, 700)
    assert "IO_EXPANDER_FAULT" in rig.state["alarms"]
    assert rig.state["return_pump"]["on"] is False
    assert rig.state["return_pump"]["blocked_by"] == "IO_EXPANDER_FAULT"
    assert rig.state["aerator"]["on"] is True
    assert rig.state["sensors"]["estop"]["valid"] is False
    assert rig.state["sensors"]["sump"]["valid"] is False
    last = rig.hal.applied[-1]
    assert last["expander_ok"] is False
    assert last["zones"] == [False, False, False, False]
    assert last["mist"] is False

    rig.hal.expander_ok = True
    rig.hal.gpiob = 0x00
    rig.seconds(800, 1000)
    assert rig.state["alarms"] == set()
    assert rig.state["return_pump"]["on"] is True
    assert rig.state["sensors"]["estop"] == {"engaged": False, "valid": True}
    assert rig.hal.applied[-1]["expander_ok"] is True
    assert any("EVENT alarm.cleared IO_EXPANDER_FAULT" in l for l in rig.lines)


def test_dht_failure_alarm_and_mist_shutdown_in_loop(cfg):
    rig = Rig(cfg)
    rig.clock.sync_to_epoch(parse_iso_utc("2026-12-17T08:30:00Z"))
    modes.set_mode(rig.state, "AUTO", 0.0, clock_synced=True)
    rig.hal.dht = (28.0, 40.0)
    rig.seconds(0, 1100)
    assert rig.state["mist"]["on"] is True
    assert rig.hal.applied[-1]["mist"] is True
    # DHT starts failing; reads every 2 s -> 3rd failure raises DHT_FAULT
    rig.hal.dht = None
    rig.seconds(1200, 7400)
    assert rig.state["mist"]["on"] is False
    assert "DHT_FAULT" in rig.state["alarms"]
    assert rig.hal.applied[-1]["mist"] is False
    snap = rig.snapshot()
    assert snap["sensors"]["air"] == {"temp_c": None, "rh_pct": None, "valid": False}
    assert snap["actuators"]["mist"]["blocked_by"] == "DHT_INVALID"


def test_estop_gpio_bit_in_loop(cfg):
    rig = Rig(cfg)
    rig.seconds(0, 300)
    assert rig.state["sensors"]["estop"] == {"engaged": False, "valid": True}
    rig.hal.gpiob = 0x02   # GPB1 HIGH = E-stop engaged/open
    rig.seconds(400, 600)
    assert rig.state["sensors"]["estop"]["engaged"] is True
    assert "E_STOP_ENGAGED" in rig.state["alarms"]
    assert rig.state["return_pump"]["on"] is False
    assert rig.state["aerator"]["on"] is True
    rig.hal.gpiob = 0x00
    rig.seconds(700, 900)
    # 200 ms debounce -> cleared by 900 ms
    assert rig.state["sensors"]["estop"]["engaged"] is False
    assert "E_STOP_ENGAGED" not in rig.state["alarms"]
    assert rig.state["return_pump"]["on"] is True


def test_handle_command_requires_synced_clock(cfg):
    rig = Rig(cfg)
    rig.seconds(0, 200)
    cmd = {
        "schema": 1, "cmd_id": "c1", "device_id": "fl-esp32-001",
        "type": "run_actuator", "target": "irrigation.zone.1",
        "params": {"duration_s": 10},
        "expires_at": "2026-12-17T08:31:30Z",
    }
    acks = rig.loop.handle_command(cmd)
    assert acks[0]["reason_code"] == "CLOCK_UNSYNCED"
    assert rig.state["zones"][0]["on"] is False

    rig.clock.sync_to_epoch(parse_iso_utc("2026-12-17T08:31:00Z"))
    rig.t[0] = 10.0
    rig.loop.step(10000)
    acks = rig.loop.handle_command(cmd)
    assert acks[0]["status"] == "accepted"
    assert rig.state["zones"][0]["on"] is True
    # timed completion via the control loop: started at 10 s -> stops at 20 s
    rig.seconds(10100, 19900)
    assert rig.state["zones"][0]["on"] is True
    rig.seconds(20000, 20000)
    assert rig.state["zones"][0]["on"] is False
    snap = rig.snapshot()
    assert snap["actuators"]["irrigation"][0]["today_runtime_s"] in (9, 10)
