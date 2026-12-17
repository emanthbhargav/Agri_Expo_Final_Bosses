"""Control loop: sample -> hard blocks -> mode rules -> outputs -> alarms.

Portable: the HAL is injected (duck-typed), so CPython tests can drive
``step(now_ms)`` with a fake HAL and fake clock. Runs on the ESP32 under
asyncio at a 100 ms period.
"""
from agrisync import telemetry
from agrisync.domain import counters, rules, safety
from agrisync.domain.commands import CommandProcessor
from agrisync.domain.model import sync_zone_sensors


class ControlLoop:
    def __init__(self, cfg, state, hal, hub, clock, alarm_mgr, store=None,
                 device_id="fl-esp32-001", fw="h0-0.1.0", boot_id="00000000",
                 emit=None, network=None):
        self.cfg = cfg
        self.state = state
        self.hal = hal
        self.hub = hub
        self.clock = clock
        self.alarms = alarm_mgr
        self.store = store
        self.device_id = device_id
        self.fw = fw
        self.boot_id = boot_id
        self.network = network
        self.network_enabled = bool(network is not None and network.enabled)
        self.wifi_rssi = None
        self.expander_ok = True
        self.seq = 0
        self.commands = CommandProcessor(device_id)
        self._emit = emit if emit is not None else (lambda line: print(line))
        self._last_step_s = None
        self._last_telemetry_s = None
        self._last_persist_s = None
        self._prev_sig = None
        state["alarms"] = alarm_mgr.active

    # -- helpers ------------------------------------------------------------

    def emit(self, line):
        try:
            self._emit(line)
        except Exception:
            pass

    def _outputs_sig(self):
        st = self.state
        parts = [st["mode"]]
        for z in st["zones"]:
            parts.append("%d:%s" % (1 if z["on"] else 0, z["source"]))
        m = st["mist"]
        parts.append("m%d:%s" % (1 if m["on"] else 0, m["source"]))
        rp = st["return_pump"]
        parts.append("r%d:%s" % (1 if rp["on"] else 0, rp["source"]))
        aer = st["aerator"]
        parts.append("a%d:%d" % (1 if aer["on"] else 0, 1 if aer["paused"] else 0))
        parts.append("x%d" % (1 if self.expander_ok else 0))
        return "|".join(parts)

    def _blocks(self):
        return safety.compute_blocks(self.state, self.expander_ok)

    # -- one control cycle --------------------------------------------------

    def step(self, now_ms):
        now_s = now_ms / 1000.0
        if self.network is not None:
            self.network.poll(now_ms)
            self.wifi_rssi = self.network.rssi()
        self.hub.poll(now_ms)
        sync_zone_sensors(self.state)
        expander_ok = bool(self.hub.expander_ok)
        self.expander_ok = expander_ok

        blocks = safety.compute_blocks(self.state, expander_ok)

        # Hard overrides first (never bypassed by any mode or manual command).
        rules.apply_hard_blocks(self.state, blocks, now_s)
        rules.complete_timed_runs(self.state, now_s)

        # Mode rules.
        if self.state["mode"] == "AUTO":
            rules.run_irrigation_auto(self.state, self.cfg, now_s, blocks)
            rules.run_mist_auto(self.state, self.cfg, now_s, blocks)
        rules.update_aquaponics(self.state, self.cfg, now_s, blocks)
        rules.update_blocked_by(self.state, self.cfg, now_s, blocks)

        # Drive outputs (safe state on expander fault handled in the HAL).
        try:
            self.hal.apply_outputs(self.state, self.cfg["driver"]["active_high"], expander_ok)
        except Exception:
            pass

        # Alarms.
        self._update_alarms(now_s, expander_ok)

        # IR informational events.
        try:
            for ev in self.hub.drain_ir_events():
                self.emit("EVENT ir.detected zone=%d rate_limited=%s" % (
                    ev["zone"], "true" if ev["rate_limited"] else "false"))
        except Exception:
            pass

        # Runtime counters.
        if self._last_step_s is None:
            dt = 0.0
        else:
            dt = now_s - self._last_step_s
            if dt < 0.0:
                dt = 0.0
            elif dt > 5.0:
                dt = 5.0
        day = self.clock.day(self.cfg["site"]["timezone"]) if self.clock.synced else None
        counters.update_counters(self.state, dt, day)
        self._last_step_s = now_s

        # Important state transitions -> event + immediate telemetry.
        sig = self._outputs_sig()
        if sig != self._prev_sig:
            if self._prev_sig is not None:
                self._log_transitions(now_s)
                self._emit_telemetry(now_s)
            self._prev_sig = sig
            self._maybe_persist(now_s, force=True)

        self._maybe_telemetry(now_s)
        self._maybe_persist(now_s)

        # Watchdog is fed only here, after a full healthy cycle.
        try:
            self.hal.feed_watchdog()
        except Exception:
            pass

    def _update_alarms(self, now_s, expander_ok):
        s = self.state["sensors"]
        estop_cond = bool(s["estop"]["engaged"]) if s["estop"]["valid"] else None
        sump_cond = bool(s["sump"]["low"]) if s["sump"]["valid"] else None
        if self.network_enabled:
            clock_unsynced = (not self.clock.synced) and now_s > 30.0
        else:
            clock_unsynced = False
        conds = {
            "expander_fault": not expander_ok,
            "rain_low": bool(s["rain_tank"]["low"]),
            "sump_low": sump_cond,
            "estop": estop_cond,
            "soil_valid": [bool(x["valid"]) for x in s["soil"]],
            "tank_valid": bool(s["tank_water"]["valid"]),
            "tank_temp": s["tank_water"]["temp_c"],
            "tank_min": self.cfg["tank_temp"]["min_c"],
            "tank_max": self.cfg["tank_temp"]["max_c"],
            "clock_unsynced": clock_unsynced,
        }
        self.alarms.update(now_s, conds)
        self.state["alarms"] = self.alarms.active
        for ev in self.alarms.drain_events():
            self.emit("EVENT %s %s severity=%s" % (
                ev["type"], ev["code"], ev["severity"]))

    def _log_transitions(self, now_s):
        st = self.state
        bits = []
        for z in st["zones"]:
            bits.append("Z%d=%s%s" % (
                z["zone"], "ON" if z["on"] else "off",
                ("(" + z["source"] + ")") if z["on"] else ""))
        m = st["mist"]
        bits.append("mist=%s%s" % ("ON" if m["on"] else "off",
                                   ("(" + m["source"] + ")") if m["on"] else ""))
        rp = st["return_pump"]
        bits.append("return=" + ("ON" if rp["on"] else "off"))
        aer = st["aerator"]
        bits.append("aerator=" + ("PAUSED" if aer["paused"] else "ON"))
        self.emit("STATE t=%.1fs mode=%s %s" % (now_s, st["mode"], " ".join(bits)))

    # -- telemetry ----------------------------------------------------------

    def snapshot(self):
        self.seq += 1
        now_s = self.clock.mono_s()
        clock_synced = bool(self.clock.synced)
        ctx = {
            "device_id": self.device_id,
            "hardware_rev": "B",
            "fw": self.fw,
            "boot_id": self.boot_id,
            "seq": self.seq,
            "now_utc_s": self.clock.now_utc_s(),
            "uptime_ms": int(now_s * 1000),
            "clock_synced": clock_synced,
            "wifi_rssi": self.wifi_rssi,
        }
        return telemetry.build_snapshot(self.state, self.cfg, ctx)

    def _emit_telemetry(self, now_s):
        self._last_telemetry_s = now_s
        now = self.clock.mono_s()
        day = self.clock.day(self.cfg["site"]["timezone"]) if self.clock.synced else None
        self.emit(telemetry.pretty_status(
            self.state, now, self.clock.synced, self.expander_ok, day))

    def _maybe_telemetry(self, now_s):
        period = self.cfg["sampling"]["state_publish_s"]
        if self._last_telemetry_s is None or now_s - self._last_telemetry_s >= period:
            self._emit_telemetry(now_s)

    def _maybe_persist(self, now_s, force=False):
        if self.store is None or not self.store.available:
            return
        if not force:
            if self._last_persist_s is not None and now_s - self._last_persist_s < 60.0:
                return
        self._last_persist_s = now_s
        self.store.set_json("counters", counters.counters_to_store(self.state))

    # -- remote contract entry point (used later by MQTT service) -----------

    def handle_command(self, cmd):
        now_s = self.clock.mono_s()
        acks = self.commands.handle(
            cmd, self.state, self.cfg,
            self.clock.now_utc_s(), self.clock.synced, now_s, self._blocks())
        return acks
