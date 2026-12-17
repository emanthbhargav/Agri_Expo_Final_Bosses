"""Alarm state machine with debounce / hysteresis (pure logic).

Alarm catalog and thresholds follow doc 05 section 11. Events are queued in
``events`` for the caller to log / publish, then drained with drain_events().
"""

SEVERITY = {
    "LOW_RAIN_WATER": "critical",
    "SUMP_LOW": "critical",
    "E_STOP_ENGAGED": "critical",
    "IO_EXPANDER_FAULT": "critical",
    "DHT_FAULT": "warning",
    "SOIL_SENSOR_FAULT": "warning",
    "TANK_TEMP_HIGH": "warning",
    "TANK_TEMP_LOW": "warning",
    "TANK_TEMP_SENSOR_FAULT": "warning",
    "CLOCK_UNSYNCED": "warning",
}

DHT_FAIL_LIMIT = 3
DHT_OK_LIMIT = 3
TANK_FAIL_LIMIT = 2
TANK_OK_LIMIT = 3
SOIL_INVALID_OPEN_S = 30.0
SOIL_VALID_CLEAR_S = 10.0
TANK_TEMP_OPEN_S = 10.0
TANK_TEMP_CLEAR_S = 10.0
TANK_TEMP_HYSTERESIS_C = 0.5


class AlarmManager:
    def __init__(self):
        self.active = set()
        self.events = []
        self._since = {}
        self._clear_since = {}
        self._dht_fail = 0
        self._dht_ok = 0
        self._tank_fail = 0
        self._tank_ok = 0
        self._soil_since = [None, None, None, None]
        self._soil_clear_since = None

    # -- event helpers -----------------------------------------------------

    def _raise(self, code):
        if code not in self.active:
            self.active.add(code)
            self.events.append({
                "type": "alarm.raised",
                "code": code,
                "severity": SEVERITY.get(code, "warning"),
            })

    def _clear(self, code):
        if code in self.active:
            self.active.remove(code)
            self.events.append({
                "type": "alarm.cleared",
                "code": code,
                "severity": SEVERITY.get(code, "warning"),
            })

    def drain_events(self):
        out = self.events
        self.events = []
        return out

    # -- reading-driven counters (DHT11, DS18B20) ---------------------------

    def note_dht(self, ok):
        if ok:
            self._dht_ok += 1
            self._dht_fail = 0
        else:
            self._dht_fail += 1
            self._dht_ok = 0
        if self._dht_fail >= DHT_FAIL_LIMIT:
            self._raise("DHT_FAULT")
        if "DHT_FAULT" in self.active and self._dht_ok >= DHT_OK_LIMIT:
            self._clear("DHT_FAULT")

    def note_tank(self, ok):
        if ok:
            self._tank_ok += 1
            self._tank_fail = 0
        else:
            self._tank_fail += 1
            self._tank_ok = 0
        if self._tank_fail >= TANK_FAIL_LIMIT:
            self._raise("TANK_TEMP_SENSOR_FAULT")
        if "TANK_TEMP_SENSOR_FAULT" in self.active and self._tank_ok >= TANK_OK_LIMIT:
            self._clear("TANK_TEMP_SENSOR_FAULT")

    # -- update from control loop -------------------------------------------

    def _direct(self, code, cond):
        """cond True=asserted, False=clear, None=unknown (hold state)."""
        if cond is None:
            return
        if cond:
            self._raise(code)
        else:
            self._clear(code)

    def _timed(self, code, cond, open_s, clear_cond, clear_s, now_s):
        if code not in self.active:
            self._clear_since.pop(code, None)
            if cond:
                t = self._since.get(code)
                if t is None:
                    self._since[code] = now_s
                    t = now_s
                if now_s - t >= open_s:
                    self._raise(code)
            else:
                self._since.pop(code, None)
        else:
            self._since.pop(code, None)
            if clear_cond:
                t = self._clear_since.get(code)
                if t is None:
                    self._clear_since[code] = now_s
                    t = now_s
                if now_s - t >= clear_s:
                    self._clear(code)
                    self._clear_since.pop(code, None)
            else:
                self._clear_since.pop(code, None)

    def update(self, now_s, conds):
        """Evaluate all alarms.

        conds keys:
          expander_fault (bool), rain_low (bool), sump_low (bool|None),
          estop (bool|None), soil_valid ([bool x4] | None),
          tank_valid (bool), tank_temp (float|None), tank_min, tank_max,
          clock_unsynced (bool|None)
        """
        self._direct("IO_EXPANDER_FAULT", bool(conds.get("expander_fault")))
        self._direct("LOW_RAIN_WATER", bool(conds.get("rain_low")))
        self._direct("SUMP_LOW", conds.get("sump_low"))
        self._direct("E_STOP_ENGAGED", conds.get("estop"))
        self._direct("CLOCK_UNSYNCED", conds.get("clock_unsynced"))

        soil_valid = conds.get("soil_valid")
        if soil_valid is not None:
            for i in range(4):
                if i < len(soil_valid) and soil_valid[i]:
                    self._soil_since[i] = None
                elif i < len(soil_valid) and self._soil_since[i] is None:
                    self._soil_since[i] = now_s
            if "SOIL_SENSOR_FAULT" not in self.active:
                self._soil_clear_since = None
                for t in self._soil_since:
                    if t is not None and now_s - t >= SOIL_INVALID_OPEN_S:
                        self._raise("SOIL_SENSOR_FAULT")
                        break
            else:
                if all(soil_valid):
                    if self._soil_clear_since is None:
                        self._soil_clear_since = now_s
                    if now_s - self._soil_clear_since >= SOIL_VALID_CLEAR_S:
                        self._clear("SOIL_SENSOR_FAULT")
                        self._soil_clear_since = None
                        self._soil_since = [None, None, None, None]
                else:
                    self._soil_clear_since = None

        tank_valid = bool(conds.get("tank_valid"))
        tank_temp = conds.get("tank_temp")
        tank_min = conds.get("tank_min")
        tank_max = conds.get("tank_max")
        has_temp = tank_valid and tank_temp is not None
        if tank_min is not None and tank_max is not None:
            self._timed(
                "TANK_TEMP_HIGH",
                has_temp and tank_temp > tank_max,
                TANK_TEMP_OPEN_S,
                has_temp and tank_temp < tank_max - TANK_TEMP_HYSTERESIS_C,
                TANK_TEMP_CLEAR_S,
                now_s,
            )
            self._timed(
                "TANK_TEMP_LOW",
                has_temp and tank_temp < tank_min,
                TANK_TEMP_OPEN_S,
                has_temp and tank_temp > tank_min + TANK_TEMP_HYSTERESIS_C,
                TANK_TEMP_CLEAR_S,
                now_s,
            )
