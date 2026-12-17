"""USB serial service CLI (wired local interface for bench bring-up).

This is a local service interface, not the remote MQTT command contract:
it calls the same domain functions directly so the operator can exercise
outputs and modes while wiring the breadboard. Remote commands (future MQTT
service, ControlLoop.handle_command) enforce clock sync, TTL and dedupe.

``handle_line`` is pure: it takes a line + monotonic ms and returns text, so
it is unit-testable on CPython.
"""
from agrisync.domain import modes, rules, safety
from agrisync.domain.safety import calibration_valid

HELP = """AGRI_SYNC serial service CLI (USB)
  help                        this text
  status                      human-readable status
  json                        schema-1 state snapshot (JSON)
  mode auto | mode manual     change mode (bench allows AUTO while unsynced)
  maint                       enter MAINTENANCE
  exit-maint                  exit MAINTENANCE, restore previous mode
  run <z1..z4|mist> <sec>     timed manual run (zone 1-60 s, mist 1-30 s)
  stop <z1..z4|mist|all>      stop zone / mist; all = all irrigation + mist
  pause aerator|return <sec>  maintenance pause (60-600 s, model mode only)
  cal                         show soil calibration
  cal <zone> <dry> <wet>      save soil probe calibration override (NVS)
  lcd                         show 16x2 LCD state (optional add-on)
  lcd page <0-4>              freeze the LCD on one page (0 system, 1 soil,
                              2 air/water, 3 zones, 4 life support)
  lcd auto                    resume automatic page rotation every 3 s
  i2c                         scan the shared I2C bus (MCP 0x20, LCD 0x27/0x3F)
"""


def _parse_target(tok):
    t = (tok or "").lower()
    if t == "mist":
        return ("mist", None)
    if t in ("z1", "z2", "z3", "z4"):
        return ("zone", int(t[1]))
    if t in ("zone1", "zone2", "zone3", "zone4"):
        return ("zone", int(t[4:]))
    if t in ("1", "2", "3", "4"):
        return ("zone", int(t))
    return None


def _to_int(tok):
    try:
        return int(tok)
    except Exception:
        return None


class SerialCLI:
    def __init__(self, loop, state, cfg, clock, store=None, display=None):
        self.loop = loop
        self.state = state
        self.cfg = cfg
        self.clock = clock
        self.store = store
        self.display = display

    def _blocks(self):
        return safety.compute_blocks(self.state, self.loop.expander_ok)

    def _refresh(self, now_s, blocks):
        rules.update_aquaponics(self.state, self.cfg, now_s, blocks)
        rules.update_blocked_by(self.state, self.cfg, now_s, blocks)

    def handle_line(self, line, now_ms):
        text = (line or "").strip()
        if not text:
            return None
        parts = text.split()
        cmd = parts[0].lower()
        now_s = now_ms / 1000.0
        state = self.state
        cfg = self.cfg
        blocks = self._blocks()

        if cmd in ("help", "?"):
            return HELP.rstrip()

        if cmd == "status":
            from agrisync.telemetry import pretty_status
            day = self.clock.day(cfg["site"]["timezone"]) if self.clock.synced else None
            return pretty_status(state, now_s, self.clock.synced, self.loop.expander_ok, day)

        if cmd == "json":
            import json
            return json.dumps(self.loop.snapshot())

        if cmd == "mode":
            if len(parts) < 2:
                return "ERR usage: mode auto|manual"
            want = parts[1].upper()
            if want not in ("AUTO", "MANUAL"):
                return "ERR usage: mode auto|manual (use 'maint' for MAINTENANCE)"
            ok, reason = modes.set_mode(
                state, want, now_s,
                clock_synced=self.clock.synced, allow_bench=True)
            if not ok:
                return "REJECTED %s" % reason
            self._refresh(now_s, self._blocks())
            note = ""
            if want == "AUTO" and not self.clock.synced:
                note = " (bench: clock unsynced; remote commands still rejected)"
            return "OK mode=%s%s" % (state["mode"], note)

        if cmd in ("maint", "maintenance", "enter-maint"):
            ok, reason = modes.enter_maintenance(state, now_s)
            if not ok:
                return "REJECTED %s" % reason
            self._refresh(now_s, self._blocks())
            return "OK mode=%s" % state["mode"]

        if cmd in ("exit-maint", "exit-maintenance"):
            ok, reason = modes.exit_maintenance(state, now_s)
            if not ok:
                return "REJECTED %s" % reason
            self._refresh(now_s, self._blocks())
            return "OK mode=%s" % state["mode"]

        if cmd == "run":
            if len(parts) != 3:
                return "ERR usage: run <z1..z4|mist> <sec>"
            tgt = _parse_target(parts[1])
            dur = _to_int(parts[2])
            if tgt is None:
                return "REJECTED UNKNOWN_TARGET"
            if dur is None or dur < 1:
                return "REJECTED INVALID_DURATION"
            if tgt[0] == "zone":
                if dur > 60:
                    return "REJECTED DURATION_EXCEEDS_LIMIT"
                ok, reason = rules.start_zone_manual(state, tgt[1], dur, now_s, blocks)
            else:
                if dur > 30:
                    return "REJECTED DURATION_EXCEEDS_LIMIT"
                ok, reason = rules.start_mist_manual(state, dur, now_s, blocks)
            if not ok:
                return "REJECTED %s" % reason
            self._refresh(now_s, self._blocks())
            return "OK started %s for %ds" % (parts[1], dur)

        if cmd == "stop":
            if len(parts) != 2:
                return "ERR usage: stop <z1..z4|mist|all>"
            tok = parts[1].lower()
            if tok == "all":
                rules.stop_all_irrigation(state, now_s)
                self._refresh(now_s, self._blocks())
                return "OK stopped all irrigation + mist"
            tgt = _parse_target(tok)
            if tgt is None:
                return "REJECTED UNKNOWN_TARGET"
            if tgt[0] == "zone":
                rules.stop_zone(state, tgt[1], now_s)
            else:
                rules.stop_mist(state, now_s)
            self._refresh(now_s, self._blocks())
            return "OK stopped %s" % tok

        if cmd == "pause":
            if len(parts) != 3:
                return "ERR usage: pause aerator|return <sec>"
            what = parts[1].lower()
            dur = _to_int(parts[2])
            if what not in ("aerator", "return", "return_pump"):
                return "REJECTED UNKNOWN_TARGET"
            want = "aerator" if what == "aerator" else "return_pump"
            if dur is None or dur < 60:
                return "REJECTED INVALID_DURATION"
            if dur > 600:
                return "REJECTED DURATION_EXCEEDS_LIMIT"
            if state["mode"] != "MAINTENANCE":
                return "REJECTED MAINTENANCE_REQUIRED"
            if cfg["site"]["livestock_mode"] != "model":
                return "REJECTED LIVESTOCK_PROTECTED"
            obj = state[want]
            if obj["pause_until_s"] is not None:
                return "REJECTED ALREADY_PAUSED"
            if want == "aerator":
                if blocks["spare"]:
                    return "REJECTED %s" % blocks["spare"]
            elif blocks["return_pump"]:
                return "REJECTED %s" % blocks["return_pump"]
            obj["pause_until_s"] = now_s + dur
            self._refresh(now_s, blocks)
            return "OK paused %s for %ds" % (want, dur)

        if cmd == "cal":
            zones = cfg["irrigation"]["zones"]
            if len(parts) == 1:
                out = []
                for z in zones:
                    c = z["calibration"]
                    out.append("Z%d dry=%d wet=%d" % (z["zone"], c["dry_raw"], c["wet_raw"]))
                return "cal " + " | ".join(out)
            if len(parts) != 4:
                return "ERR usage: cal <zone 1-4> <dry_raw> <wet_raw>"
            zone = _to_int(parts[1])
            dry = _to_int(parts[2])
            wet = _to_int(parts[3])
            if zone is None or zone not in (1, 2, 3, 4):
                return "ERR zone must be 1-4"
            if dry is None or wet is None:
                return "ERR raw values must be integers"
            if not calibration_valid(dry, wet):
                return "ERR invalid calibration (0-4095 and |dry-wet| >= 300 required)"
            zones[zone - 1]["calibration"] = {"dry_raw": dry, "wet_raw": wet}
            self._refresh(now_s, self._blocks())
            if self.store is not None and self.store.available:
                overrides = {}
                for z in zones:
                    c = z["calibration"]
                    overrides[str(z["zone"])] = [c["dry_raw"], c["wet_raw"]]
                self.store.set_json("cal", overrides)
            return "OK zone %d calibration dry=%d wet=%d" % (zone, dry, wet)

        if cmd == "lcd":
            from agrisync import lcd_format
            disp = self.display
            if disp is None or disp.lcd is None:
                return "lcd: not found (optional 16x2 I2C LCD at 0x27/0x3F)"
            if len(parts) == 1:
                return "lcd: %s page=%d/%d manual=%s" % (
                    "OK" if disp.present else "FAULT",
                    disp.page, lcd_format.PAGE_COUNT,
                    "--" if disp.manual_page is None else str(disp.manual_page))
            sub = parts[1].lower()
            if sub == "auto":
                disp.set_auto()
                return "OK lcd rotation"
            if sub == "page" and len(parts) == 3:
                n = _to_int(parts[2])
                if n is None or not (0 <= n < lcd_format.PAGE_COUNT):
                    return "ERR page must be 0-%d" % (lcd_format.PAGE_COUNT - 1)
                disp.set_manual_page(n)
                return "OK lcd page=%d" % n
            return "ERR usage: lcd | lcd page <0-4> | lcd auto"

        if cmd == "i2c":
            try:
                found = sorted(self.loop.hal.i2c.scan())
            except Exception as exc:
                return "ERR i2c scan failed: %s" % exc
            if not found:
                return "i2c: no devices"
            return "i2c: " + " ".join("0x%02X" % a for a in found)

        return "ERR unknown command '%s' (type help)" % cmd
