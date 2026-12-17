"""Shared helpers for CPython tests (fake HAL, healthy state, domain cycle)."""
from agrisync.domain import rules, safety
from agrisync.domain.model import new_state, sync_zone_sensors


def healthy_state():
    st = new_state()
    st["sensors"]["rain_tank"] = {"low": False, "valid": True}
    st["sensors"]["sump"] = {"low": False, "valid": True}
    st["sensors"]["estop"] = {"engaged": False, "valid": True}
    st["sensors"]["air"] = {"temp_c": 28.0, "rh_pct": 50.0, "valid": True}
    st["sensors"]["tank_water"] = {"temp_c": 25.0, "valid": True}
    for i in range(4):
        st["sensors"]["soil"][i] = {"zone": i + 1, "raw": 2200, "pct": 50.0, "valid": True}
    sync_zone_sensors(st)
    return st


def set_soil(state, zone, pct, valid=True, raw=None):
    rec = {
        "zone": zone,
        "raw": raw if raw is not None else max(0, min(4095, int(1400 + pct * 16))),
        "pct": pct if valid else 0.0,
        "valid": bool(valid),
    }
    state["sensors"]["soil"][zone - 1] = rec
    sync_zone_sensors(state)


def blocks_for(state, expander_ok=True):
    return safety.compute_blocks(state, expander_ok)


def run_cycle(state, cfg, now_s, expander_ok=True):
    """Domain-only cycle mirroring ControlLoop.step ordering (no HAL/sensors)."""
    blocks = safety.compute_blocks(state, expander_ok)
    rules.apply_hard_blocks(state, blocks, now_s)
    rules.complete_timed_runs(state, now_s)
    if state["mode"] == "AUTO":
        rules.run_irrigation_auto(state, cfg, now_s, blocks)
        rules.run_mist_auto(state, cfg, now_s, blocks)
    rules.update_aquaponics(state, cfg, now_s, blocks)
    rules.update_blocked_by(state, cfg, now_s, blocks)
    return blocks


class FakeHal:
    """Duck-typed HAL used to drive SensorHub + ControlLoop on CPython."""

    def __init__(self):
        self.expander_ok = True
        self.gpiob = 0x00
        self.rain_raw = False
        self.ir_raw = [False, False, False, False]
        self.soil_raw = [2200, 2200, 2200, 2200]
        self.dht = (28.0, 50.0)
        self.tank = 25.0
        self.applied = []
        self.fed = 0

    def poll_expander(self, now_ms):
        return (self.expander_ok, self.gpiob if self.expander_ok else None)

    def read_rain_raw(self):
        return self.rain_raw

    def read_ir_raw(self):
        return list(self.ir_raw)

    def read_soil_zone(self, i):
        return self.soil_raw[i]

    def read_dht(self):
        return self.dht

    def request_tank_temp(self):
        return self.tank is not None

    def read_tank_temp(self):
        return self.tank

    def apply_outputs(self, state, active_high, expander_ok):
        self.applied.append({
            "expander_ok": expander_ok,
            "active_high": active_high,
            "zones": [z["on"] for z in state["zones"]],
            "mist": state["mist"]["on"],
            "return_pump": state["return_pump"]["on"],
            "aerator_paused": state["aerator"]["paused"],
        })

    def feed_watchdog(self):
        self.fed += 1
