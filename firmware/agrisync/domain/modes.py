"""System mode transitions: AUTO <-> MANUAL, MAINTENANCE.

Rules (doc 05 section 7.2):
- AUTO requires a synchronised clock on the remote command path. The wired
  serial service CLI may pass allow_bench=True during bench bring-up.
- Entering MANUAL from AUTO stops auto-sourced irrigation/mist only.
- Entering MAINTENANCE stops all irrigation and mist; return pump and aerator
  stay ON until explicitly paused. The previous mode is remembered.
- Exit MAINTENANCE clears pauses and restores the previous mode.
- A stored MAINTENANCE is never restored on boot (boot always starts MANUAL).
"""
from agrisync.domain import rules

VALID_MODES = ("AUTO", "MANUAL", "MAINTENANCE")


def _stop_auto_runs(state, now_s):
    for z in state["zones"]:
        if z["on"] and z["source"] == "auto":
            rules.stop_zone(state, z["zone"], now_s)
    m = state["mist"]
    if m["on"] and m["source"] == "auto":
        rules.stop_mist(state, now_s)


def _clear_pauses(state):
    state["return_pump"]["pause_until_s"] = None
    state["return_pump"]["remaining_s"] = 0
    state["aerator"]["pause_until_s"] = None
    state["aerator"]["paused"] = False
    state["aerator"]["remaining_s"] = 0


def set_mode(state, new_mode, now_s, clock_synced=True, allow_bench=False):
    """Change mode. Returns (ok, reason_code)."""
    if new_mode not in VALID_MODES:
        return False, "INVALID_PARAMS"
    if state["mode"] == new_mode:
        return True, None
    if state["mode"] == "MAINTENANCE":
        # Leaving MAINTENANCE must go through exit_maintenance so pauses clear
        # and the previous mode is restored.
        return False, "MODE_NOT_ALLOWED"
    if new_mode == "AUTO":
        if not clock_synced and not allow_bench:
            return False, "CLOCK_UNSYNCED"
        state["mode"] = "AUTO"
        return True, None
    if new_mode == "MANUAL":
        if state["mode"] == "AUTO":
            _stop_auto_runs(state, now_s)
        state["mode"] = "MANUAL"
        return True, None
    # new_mode == MAINTENANCE from AUTO or MANUAL
    state["prev_mode"] = state["mode"]
    rules.stop_all_irrigation(state, now_s)
    state["mode"] = "MAINTENANCE"
    return True, None


def enter_maintenance(state, now_s):
    if state["mode"] == "MAINTENANCE":
        return False, "MODE_NOT_ALLOWED"
    return set_mode(state, "MAINTENANCE", now_s)


def exit_maintenance(state, now_s):
    if state["mode"] != "MAINTENANCE":
        return False, "MODE_NOT_ALLOWED"
    restore = state["prev_mode"] or "MANUAL"
    if restore not in ("AUTO", "MANUAL"):
        restore = "MANUAL"
    _clear_pauses(state)
    state["mode"] = restore
    state["prev_mode"] = None
    return True, None
