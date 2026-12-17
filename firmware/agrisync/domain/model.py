"""Plain state containers for the AGRI_SYNC controller.

Pure data + small helpers; no hardware and no timing imports so the same code
runs on CPython (tests) and MicroPython (ESP32).
"""


def new_zone(zone_no):
    return {
        "zone": zone_no,
        "on": False,
        "source": "off",            # off | auto | manual
        "remaining_s": 0,
        "today_runtime_s": 0.0,
        "blocked_by": None,
        "started_s": None,
        "stop_at_s": None,
        "last_stop_s": None,
        # latest sensor view (mirrored from state["sensors"]["soil"][zone_no-1])
        "raw": 0,
        "pct": 0.0,
        "valid": False,
    }


def new_state():
    return {
        "mode": "MANUAL",           # boot safe default: MANUAL
        "prev_mode": None,          # mode to restore when leaving MAINTENANCE
        "day": None,                # local day key for runtime counters
        "zones": [new_zone(1), new_zone(2), new_zone(3), new_zone(4)],
        "mist": {
            "on": False,
            "source": "off",        # off | auto | manual
            "remaining_s": 0,
            "today_runtime_s": 0.0,
            "blocked_by": None,
            "started_s": None,
            "stop_at_s": None,
            "last_stop_s": None,
        },
        "return_pump": {
            "on": False,
            "source": "off",        # off | auto | maintenance
            "remaining_s": 0,
            "blocked_by": None,
            "pause_until_s": None,
        },
        "aerator": {
            "on": True,             # logical ON; relay de-energised = NC closed
            "paused": False,
            "remaining_s": 0,
            "pause_until_s": None,
        },
        "sensors": {
            "soil": [
                {"zone": 1, "raw": 0, "pct": 0.0, "valid": False},
                {"zone": 2, "raw": 0, "pct": 0.0, "valid": False},
                {"zone": 3, "raw": 0, "pct": 0.0, "valid": False},
                {"zone": 4, "raw": 0, "pct": 0.0, "valid": False},
            ],
            "air": {"temp_c": None, "rh_pct": None, "valid": False},
            "tank_water": {"temp_c": None, "valid": False},
            # Fail-safe initial values: until the first real reading arrives,
            # assume low water / engaged E-stop (blocks everything) and
            # unknown expander inputs.
            "rain_tank": {"low": True, "valid": True},
            "sump": {"low": True, "valid": False},
            "estop": {"engaged": True, "valid": False},
            "ir": [
                {"zone": 1, "detected": False, "valid": True},
                {"zone": 2, "detected": False, "valid": True},
                {"zone": 3, "detected": False, "valid": True},
                {"zone": 4, "detected": False, "valid": True},
            ],
        },
        "alarms": set(),            # active device alarm codes
        # counters for actuators not shown in the snapshot runtime fields
        "return_runtime_s": 0.0,
        "aerator_runtime_s": 0.0,
    }


def sync_zone_sensors(state):
    """Copy the latest soil sensor readings onto zone objects for rules."""
    soil = state["sensors"]["soil"]
    for i, z in enumerate(state["zones"]):
        s = soil[i]
        z["raw"] = s["raw"]
        z["pct"] = s["pct"]
        z["valid"] = s["valid"]
