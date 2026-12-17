"""Sensor hub: scheduling, debouncing, validity and calibration (portable).

Talks to a HAL object by duck typing (HardwareHAL on the ESP32, a fake in
CPython tests). No `machine` imports here.
"""
from agrisync.domain import safety
from agrisync.domain.model import sync_zone_sensors
from agrisync.hal.float_switch import DebouncedLevel

FLOAT_DEBOUNCE_MS = 3000     # low asserted after 3 s
FLOAT_CLEAR_MS = 5000        # OK again only after 5 s stable
ESTOP_DEBOUNCE_MS = 200
IR_DEBOUNCE_MS = 100
IR_EVENT_GAP_MS = 10000
SOIL_ZONE_PERIOD_MS = 500    # one zone per 500 ms -> every zone every 2 s
AIR_PERIOD_MS = 2000
TANK_PERIOD_MS = 5000
TANK_CONVERSION_MS = 800     # 12-bit conversion needs 750 ms


class SensorHub:
    def __init__(self, hal, state, cfg, alarm_mgr, now_ms):
        self.hal = hal
        self.state = state
        self.cfg = cfg
        self.alarms = alarm_mgr
        self.expander_ok = True
        self._ir_events = []

        s = state["sensors"]
        gpiob = None
        try:
            exp_ok, gpiob = hal.poll_expander(now_ms)
            self.expander_ok = bool(exp_ok)
        except Exception:
            self.expander_ok = False
        try:
            rain_raw = bool(hal.read_rain_raw())
        except Exception:
            rain_raw = True

        if gpiob is not None and self.expander_ok:
            sump_raw = bool(gpiob & 0x01)
            estop_raw = bool(gpiob & 0x02)
            s["sump"] = {"low": sump_raw, "valid": True}
            s["estop"] = {"engaged": estop_raw, "valid": True}
        else:
            # Unknown expander inputs at boot: fail safe (valid=False, engaged True).
            sump_raw = True
            estop_raw = True
            s["sump"] = {"low": True, "valid": False}
            s["estop"] = {"engaged": True, "valid": False}

        # Prime debouncers with the first raw reading so fail-safe states apply
        # immediately at boot (no free 3 s window with low water).
        self.rain_deb = DebouncedLevel(FLOAT_DEBOUNCE_MS, FLOAT_CLEAR_MS, initial=rain_raw)
        self.sump_deb = DebouncedLevel(FLOAT_DEBOUNCE_MS, FLOAT_CLEAR_MS, initial=sump_raw)
        self.estop_deb = DebouncedLevel(ESTOP_DEBOUNCE_MS, ESTOP_DEBOUNCE_MS, initial=estop_raw)
        s["rain_tank"] = {"low": rain_raw, "valid": True}

        self.ir_debs = [DebouncedLevel(IR_DEBOUNCE_MS, IR_DEBOUNCE_MS, initial=False)
                        for _ in range(4)]
        self._ir_prev = [False, False, False, False]
        self._ir_last_event_ms = [None, None, None, None]

        self._soil_next = 0
        self._last_soil_ms = None
        self._last_air_ms = now_ms - (AIR_PERIOD_MS // 2)  # first DHT read after ~1 s
        self._tank_next_ms = now_ms + 1000
        self._tank_pending = False
        self._tank_req_ms = 0
        self._prime_tank = True

    # -- IR events ---------------------------------------------------------

    def drain_ir_events(self):
        out = self._ir_events
        self._ir_events = []
        return out

    # -- fast path: floats, E-stop, expander health, IR (every control tick) --

    def _read_fast(self, now_ms):
        s = self.state["sensors"]
        try:
            exp_ok, gpiob = self.hal.poll_expander(now_ms)
        except Exception:
            exp_ok, gpiob = False, None
        self.expander_ok = bool(exp_ok)

        if self.expander_ok and gpiob is not None:
            estop_raw = bool(gpiob & 0x02)
            sump_raw = bool(gpiob & 0x01)
            estop = self.estop_deb.update(estop_raw, now_ms)
            sump = self.sump_deb.update(sump_raw, now_ms)
            s["estop"] = {"engaged": estop, "valid": True}
            s["sump"] = {"low": sump, "valid": True}
        else:
            # Expander fault: GPB inputs are unreadable. Keep last stable float
            # values, mark invalid, and report E-stop engaged (blocks everything).
            s["estop"] = {"engaged": True, "valid": False}
            s["sump"] = {"low": self.sump_deb.stable, "valid": False}

        try:
            rain_raw = bool(self.hal.read_rain_raw())
            rain_low = self.rain_deb.update(rain_raw, now_ms)
            s["rain_tank"] = {"low": rain_low, "valid": True}
        except Exception:
            s["rain_tank"] = {"low": True, "valid": False}

        try:
            ir_raw = self.hal.read_ir_raw()
        except Exception:
            ir_raw = None
        if ir_raw is not None:
            for i in range(4):
                det = self.ir_debs[i].update(bool(ir_raw[i]), now_ms)
                if det and not self._ir_prev[i]:
                    last = self._ir_last_event_ms[i]
                    rate_limited = (last is not None
                                    and (now_ms - last) < IR_EVENT_GAP_MS)
                    self._ir_events.append({
                        "zone": i + 1,
                        "rate_limited": rate_limited,
                        "detected": True,
                    })
                    self._ir_last_event_ms[i] = now_ms
                self._ir_prev[i] = det
                s["ir"][i] = {"zone": i + 1, "detected": det, "valid": True}

    # -- soil (one zone per 500 ms, median of 7, per-probe calibration) ----

    def _read_soil_zone(self):
        i = self._soil_next
        self._soil_next = (i + 1) % 4
        raw = None
        try:
            raw = self.hal.read_soil_zone(i)
        except Exception:
            raw = None
        zc = self.cfg["irrigation"]["zones"][i]["calibration"]
        if raw is None:
            rec = {"zone": i + 1, "raw": 0, "pct": 0.0, "valid": False}
        else:
            pct, valid = safety.soil_eval(int(raw), zc["dry_raw"], zc["wet_raw"])
            rec = {
                "zone": i + 1,
                "raw": int(raw),
                "pct": pct if valid else 0.0,
                "valid": bool(valid),
            }
        self.state["sensors"]["soil"][i] = rec
        sync_zone_sensors(self.state)

    # -- DHT11 (every 2 s) --------------------------------------------------

    def _read_air(self):
        res = None
        try:
            res = self.hal.read_dht()
        except Exception:
            res = None
        valid = False
        temp_c = None
        rh = None
        if res is not None:
            try:
                t, h = res
                if (t is not None and h is not None
                        and -10.0 <= t <= 60.0 and 5.0 <= h <= 95.0):
                    temp_c = round(float(t), 1)
                    rh = round(float(h), 1)
                    valid = True
            except Exception:
                valid = False
        if valid:
            self.state["sensors"]["air"] = {"temp_c": temp_c, "rh_pct": rh, "valid": True}
        else:
            self.state["sensors"]["air"] = {"temp_c": None, "rh_pct": None, "valid": False}
        self.alarms.note_dht(valid)

    # -- DS18B20 (async conversion, every 5 s) ------------------------------

    def _poll_tank(self, now_ms):
        if self._tank_pending:
            if now_ms - self._tank_req_ms < TANK_CONVERSION_MS:
                return
            self._tank_pending = False
            raw = None
            try:
                raw = self.hal.read_tank_temp()
            except Exception:
                raw = None
            if raw is None or not (-5.0 <= raw <= 50.0):
                self.state["sensors"]["tank_water"] = {"temp_c": None, "valid": False}
                self.alarms.note_tank(False)
            else:
                offset = float(self.cfg["tank_temp"]["offset_c"])
                self.state["sensors"]["tank_water"] = {
                    "temp_c": round(float(raw) + offset, 1),
                    "valid": True,
                }
                self.alarms.note_tank(True)
            self._tank_next_ms = self._tank_req_ms + TANK_CONVERSION_MS + TANK_PERIOD_MS
            return

        if now_ms >= self._tank_next_ms:
            started = False
            try:
                started = bool(self.hal.request_tank_temp())
            except Exception:
                started = False
            if started:
                self._tank_pending = True
                self._tank_req_ms = now_ms
            else:
                self.state["sensors"]["tank_water"] = {"temp_c": None, "valid": False}
                self.alarms.note_tank(False)
                self._tank_next_ms = now_ms + TANK_PERIOD_MS

    # -- scheduler ----------------------------------------------------------

    def poll(self, now_ms):
        self._read_fast(now_ms)

        if self._last_soil_ms is None or now_ms - self._last_soil_ms >= SOIL_ZONE_PERIOD_MS:
            self._last_soil_ms = now_ms
            self._read_soil_zone()

        if now_ms - self._last_air_ms >= AIR_PERIOD_MS:
            self._last_air_ms = now_ms
            self._read_air()

        self._poll_tank(now_ms)
        return self.expander_ok
