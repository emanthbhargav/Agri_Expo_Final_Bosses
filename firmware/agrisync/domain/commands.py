"""Remote command validation and dispatch (doc 05 section 7).

Pure logic: the same processor will be driven by the MQTT service once the
bridge/broker is connected, and is fully unit-tested on CPython now.

Order of validation follows doc 03 section 7.8:
  parse -> schema/fields -> clock synced -> expiry -> dedupe -> rules -> blocks
"""
from agrisync.clock import parse_iso_utc
from agrisync.domain import modes, rules

DEDUPE_MAX = 32
IRRIGATION_MANUAL_MAX_S = 60
MIST_MANUAL_MAX_S = 30
PAUSE_MIN_S = 60
PAUSE_MAX_S = 600


def parse_target(target):
    """Return ('zone', n) / ('mist', None) / ('aerator', None) / ('return_pump', None) or None."""
    if not isinstance(target, str):
        return None
    if target == "mist":
        return ("mist", None)
    if target == "aerator":
        return ("aerator", None)
    if target == "return_pump":
        return ("return_pump", None)
    prefix = "irrigation.zone."
    if target.startswith(prefix):
        rest = target[len(prefix):]
        if rest in ("1", "2", "3", "4"):
            return ("zone", int(rest))
    return None


def _is_int(v):
    return isinstance(v, int) and not isinstance(v, bool)


class CommandProcessor:
    def __init__(self, device_id):
        self.device_id = device_id
        self._order = []
        self._acks = {}

    def _ack(self, cmd_id, status, reason=None):
        return {
            "schema": 1,
            "device_id": self.device_id,
            "cmd_id": cmd_id,
            "status": status,
            "reason_code": reason,
        }

    def _remember(self, cmd_id, acks):
        if cmd_id not in self._acks:
            self._order.append(cmd_id)
            if len(self._order) > DEDUPE_MAX:
                old = self._order.pop(0)
                self._acks.pop(old, None)
        self._acks[cmd_id] = acks
        return acks

    def _reject(self, cmd_id, code, remember=True):
        acks = [self._ack(cmd_id, "rejected", code)]
        if remember and cmd_id is not None:
            self._remember(cmd_id, acks)
        return acks

    def _done(self, cmd_id):
        return self._remember(cmd_id, [
            self._ack(cmd_id, "accepted", None),
            self._ack(cmd_id, "completed", None),
        ])

    # ------------------------------------------------------------------

    def handle(self, cmd, state, cfg, now_utc_s, clock_synced, now_s, blocks):
        if not isinstance(cmd, dict):
            return [self._ack(None, "rejected", "INVALID_COMMAND")]
        cmd_id = cmd.get("cmd_id")
        if not isinstance(cmd_id, str) or not cmd_id:
            return [self._ack(None, "rejected", "INVALID_COMMAND")]
        if cmd.get("schema") != 1:
            return self._reject(cmd_id, "INVALID_COMMAND", remember=False)
        ctype = cmd.get("type")
        if not isinstance(ctype, str):
            return self._reject(cmd_id, "INVALID_COMMAND", remember=False)
        if "device_id" in cmd and cmd.get("device_id") != self.device_id:
            return self._reject(cmd_id, "INVALID_COMMAND", remember=False)
        if not clock_synced or now_utc_s is None:
            return self._reject(cmd_id, "CLOCK_UNSYNCED", remember=False)
        expires = parse_iso_utc(cmd.get("expires_at"))
        if expires is None:
            return self._reject(cmd_id, "INVALID_COMMAND", remember=False)
        if now_utc_s > expires:
            return self._reject(cmd_id, "COMMAND_EXPIRED", remember=False)
        if cmd_id in self._acks:
            return self._acks[cmd_id]

        params = cmd.get("params")
        if params is None:
            params = {}
        if not isinstance(params, dict):
            return self._reject(cmd_id, "INVALID_PARAMS")
        target = cmd.get("target")
        model_mode = cfg["site"]["livestock_mode"] == "model"

        if ctype == "set_mode":
            mode = params.get("mode")
            if mode not in ("AUTO", "MANUAL", "MAINTENANCE"):
                return self._reject(cmd_id, "INVALID_PARAMS")
            if mode == "MAINTENANCE":
                ok, reason = modes.enter_maintenance(state, now_s)
            else:
                ok, reason = modes.set_mode(state, mode, now_s, clock_synced=True)
            if not ok:
                return self._reject(cmd_id, reason)
            return self._done(cmd_id)

        if ctype == "run_actuator":
            pt = parse_target(target)
            if pt is None or pt[0] not in ("zone", "mist"):
                return self._reject(cmd_id, "UNKNOWN_TARGET")
            dur = params.get("duration_s")
            if not _is_int(dur):
                return self._reject(cmd_id, "INVALID_DURATION")
            limit = IRRIGATION_MANUAL_MAX_S if pt[0] == "zone" else MIST_MANUAL_MAX_S
            if dur > limit:
                return self._reject(cmd_id, "DURATION_EXCEEDS_LIMIT")
            if dur < 5:
                return self._reject(cmd_id, "INVALID_DURATION")
            if state["mode"] == "MAINTENANCE":
                return self._reject(cmd_id, "MODE_NOT_ALLOWED")
            tgt = state["zones"][pt[1] - 1] if pt[0] == "zone" else state["mist"]
            if tgt["on"]:
                return self._reject(cmd_id, "ALREADY_RUNNING")
            if pt[0] == "zone":
                ok, reason = rules.start_zone_manual(state, pt[1], dur, now_s, blocks)
            else:
                ok, reason = rules.start_mist_manual(state, dur, now_s, blocks)
            if not ok:
                return self._reject(cmd_id, reason)
            # accepted now; completion is emitted by the control loop when done
            acks = [self._ack(cmd_id, "accepted", None)]
            return self._remember(cmd_id, acks)

        if ctype == "stop_actuator":
            pt = parse_target(target)
            if pt is None or pt[0] not in ("zone", "mist"):
                return self._reject(cmd_id, "UNKNOWN_TARGET")
            if pt[0] == "zone":
                rules.stop_zone(state, pt[1], now_s)
            else:
                rules.stop_mist(state, now_s)
            return self._done(cmd_id)

        if ctype == "stop_irrigation":
            rules.stop_all_irrigation(state, now_s)
            return self._done(cmd_id)

        if ctype == "enter_maintenance":
            ok, reason = modes.enter_maintenance(state, now_s)
            if not ok:
                return self._reject(cmd_id, reason)
            return self._done(cmd_id)

        if ctype == "exit_maintenance":
            ok, reason = modes.exit_maintenance(state, now_s)
            if not ok:
                return self._reject(cmd_id, reason)
            return self._done(cmd_id)

        if ctype in ("pause_aerator", "pause_return_pump"):
            want = "aerator" if ctype == "pause_aerator" else "return_pump"
            pt = parse_target(target)
            if pt is None or pt[0] != want:
                return self._reject(cmd_id, "UNKNOWN_TARGET")
            dur = params.get("duration_s")
            if not _is_int(dur):
                return self._reject(cmd_id, "INVALID_DURATION")
            if dur > PAUSE_MAX_S:
                return self._reject(cmd_id, "DURATION_EXCEEDS_LIMIT")
            if dur < PAUSE_MIN_S:
                return self._reject(cmd_id, "INVALID_DURATION")
            if state["mode"] != "MAINTENANCE":
                return self._reject(cmd_id, "MAINTENANCE_REQUIRED")
            if not model_mode:
                return self._reject(cmd_id, "LIVESTOCK_PROTECTED")
            obj = state[want]
            if obj.get("pause_until_s") is not None:
                return self._reject(cmd_id, "ALREADY_PAUSED")
            if want == "aerator":
                if blocks["spare"]:
                    return self._reject(cmd_id, blocks["spare"])
            else:
                if blocks["return_pump"]:
                    return self._reject(cmd_id, blocks["return_pump"])
            obj["pause_until_s"] = now_s + dur
            rules.update_aquaponics(state, cfg, now_s, blocks)
            return self._done(cmd_id)

        return self._reject(cmd_id, "UNKNOWN_COMMAND")
