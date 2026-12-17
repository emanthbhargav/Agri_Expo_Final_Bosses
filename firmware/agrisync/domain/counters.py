"""Daily runtime counters (pure logic)."""


def _reset_runtimes(state):
    for z in state["zones"]:
        z["today_runtime_s"] = 0.0
    state["mist"]["today_runtime_s"] = 0.0
    state["return_runtime_s"] = 0.0
    state["aerator_runtime_s"] = 0.0


def update_counters(state, dt_s, day):
    """Accumulate runtime for active actuators and roll over on a new local day.

    ``day`` is a local 'YYYY-MM-DD' string or None when the clock is not
    synced (boot-relative counting continues until the first sync).
    """
    if day is not None:
        if state["day"] is not None and day != state["day"]:
            _reset_runtimes(state)
        state["day"] = day
    if dt_s is None or dt_s <= 0:
        return
    for z in state["zones"]:
        if z["on"]:
            z["today_runtime_s"] += dt_s
    if state["mist"]["on"]:
        state["mist"]["today_runtime_s"] += dt_s
    if state["return_pump"]["on"]:
        state["return_runtime_s"] += dt_s
    if state["aerator"]["on"]:
        state["aerator_runtime_s"] += dt_s


def reset_day_totals(state):
    _reset_runtimes(state)
    state["day"] = None


def counters_to_store(state):
    return {
        "day": state["day"],
        "zones": [round(z["today_runtime_s"], 2) for z in state["zones"]],
        "mist": round(state["mist"]["today_runtime_s"], 2),
        "return": round(state["return_runtime_s"], 2),
        "aerator": round(state["aerator_runtime_s"], 2),
    }


def counters_from_store(state, data):
    if not isinstance(data, dict):
        return
    state["day"] = data.get("day")
    zones = data.get("zones") or []
    for i, z in enumerate(state["zones"]):
        if i < len(zones):
            try:
                z["today_runtime_s"] = float(zones[i])
            except (TypeError, ValueError):
                pass
    try:
        state["mist"]["today_runtime_s"] = float(data.get("mist", 0.0))
        state["return_runtime_s"] = float(data.get("return", 0.0))
        state["aerator_runtime_s"] = float(data.get("aerator", 0.0))
    except (TypeError, ValueError):
        pass
