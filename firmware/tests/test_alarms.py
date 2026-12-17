from agrisync.domain.alarms import AlarmManager, SEVERITY


def base_conds(**over):
    c = {
        "expander_fault": False,
        "rain_low": False,
        "sump_low": False,
        "estop": False,
        "soil_valid": [True, True, True, True],
        "tank_valid": True,
        "tank_temp": 25.0,
        "tank_min": 22.0,
        "tank_max": 30.0,
        "clock_unsynced": False,
    }
    c.update(over)
    return c


def raised_events(mgr):
    return [e["code"] for e in mgr.events if e["type"] == "alarm.raised"]


def cleared_events(mgr):
    return [e["code"] for e in mgr.events if e["type"] == "alarm.cleared"]


def test_low_rain_and_sump_direct_mirror():
    m = AlarmManager()
    m.update(1.0, base_conds(rain_low=True))
    assert "LOW_RAIN_WATER" in m.active
    ev = m.drain_events()
    assert ev[0] == {"type": "alarm.raised", "code": "LOW_RAIN_WATER", "severity": "critical"}
    m.update(2.0, base_conds(rain_low=True))
    assert m.events == []          # no duplicate raised
    m.update(3.0, base_conds(rain_low=False))
    assert "LOW_RAIN_WATER" not in m.active
    assert cleared_events(m) == ["LOW_RAIN_WATER"]

    m.update(4.0, base_conds(sump_low=True))
    assert "SUMP_LOW" in m.active
    # None = unknown (expander fault): hold existing state
    m.update(5.0, base_conds(sump_low=None))
    assert "SUMP_LOW" in m.active
    m.update(6.0, base_conds(sump_low=False))
    assert "SUMP_LOW" not in m.active


def test_estop_expander_clock_direct():
    m = AlarmManager()
    m.update(1.0, base_conds(estop=True, expander_fault=True, clock_unsynced=True))
    assert m.active == {"E_STOP_ENGAGED", "IO_EXPANDER_FAULT", "CLOCK_UNSYNCED"}
    assert SEVERITY["E_STOP_ENGAGED"] == "critical"
    assert SEVERITY["IO_EXPANDER_FAULT"] == "critical"
    assert SEVERITY["CLOCK_UNSYNCED"] == "warning"
    m.update(2.0, base_conds(estop=False, expander_fault=False, clock_unsynced=None))
    assert m.active == {"CLOCK_UNSYNCED"}   # None holds CLOCK_UNSYNCED


def test_dht_fault_three_failures_three_ok():
    m = AlarmManager()
    m.note_dht(False)
    m.note_dht(False)
    assert "DHT_FAULT" not in m.active
    m.note_dht(False)
    assert "DHT_FAULT" in m.active
    assert m.drain_events()[0]["code"] == "DHT_FAULT"
    m.note_dht(True)
    m.note_dht(True)
    assert "DHT_FAULT" in m.active
    m.note_dht(True)
    assert "DHT_FAULT" not in m.active
    # intermittent failures reset the OK streak
    m.note_dht(False)
    m.note_dht(False)
    m.note_dht(False)
    assert "DHT_FAULT" in m.active
    m.drain_events()
    m.note_dht(True)
    m.note_dht(True)
    m.note_dht(False)
    m.note_dht(True)
    m.note_dht(True)
    assert "DHT_FAULT" in m.active


def test_tank_sensor_fault_two_failures_three_ok():
    m = AlarmManager()
    m.note_tank(False)
    assert "TANK_TEMP_SENSOR_FAULT" not in m.active
    m.note_tank(False)
    assert "TANK_TEMP_SENSOR_FAULT" in m.active
    m.note_tank(True)
    m.note_tank(True)
    assert "TANK_TEMP_SENSOR_FAULT" in m.active
    m.note_tank(True)
    assert "TANK_TEMP_SENSOR_FAULT" not in m.active


def test_soil_sensor_fault_30s_open_10s_clear():
    m = AlarmManager()
    bad = [True, False, True, True]
    m.update(0.0, base_conds(soil_valid=bad))
    m.update(29.9, base_conds(soil_valid=bad))
    assert "SOIL_SENSOR_FAULT" not in m.active
    m.update(30.0, base_conds(soil_valid=bad))
    assert "SOIL_SENSOR_FAULT" in m.active
    m.update(31.0, base_conds(soil_valid=[True, True, True, True]))
    m.update(40.9, base_conds(soil_valid=[True, True, True, True]))
    assert "SOIL_SENSOR_FAULT" in m.active
    m.update(41.0, base_conds(soil_valid=[True, True, True, True]))
    assert "SOIL_SENSOR_FAULT" not in m.active


def test_tank_high_alarm_with_hysteresis():
    m = AlarmManager()
    hot = base_conds(tank_temp=31.0)
    m.update(0.0, hot)
    m.update(9.9, hot)
    assert "TANK_TEMP_HIGH" not in m.active
    m.update(10.0, hot)
    assert "TANK_TEMP_HIGH" in m.active
    # 29.8 is below max 30 but NOT below max-0.5 -> keep alarm, reset clear timer
    m.update(11.0, base_conds(tank_temp=29.8))
    m.update(25.0, base_conds(tank_temp=29.8))
    assert "TANK_TEMP_HIGH" in m.active
    # below 29.5 for 10 s clears
    cool = base_conds(tank_temp=29.4)
    m.update(26.0, cool)
    m.update(35.9, cool)
    assert "TANK_TEMP_HIGH" in m.active
    m.update(36.0, cool)
    assert "TANK_TEMP_HIGH" not in m.active


def test_tank_low_alarm_with_hysteresis():
    m = AlarmManager()
    cold = base_conds(tank_temp=21.0)
    m.update(0.0, cold)
    m.update(10.0, cold)
    assert "TANK_TEMP_LOW" in m.active
    # 22.3 is above min 22 but not above min+0.5 -> keep
    m.update(11.0, base_conds(tank_temp=22.3))
    m.update(25.0, base_conds(tank_temp=22.3))
    assert "TANK_TEMP_LOW" in m.active
    warm = base_conds(tank_temp=22.6)
    m.update(26.0, warm)
    m.update(36.0, warm)
    assert "TANK_TEMP_LOW" not in m.active


def test_tank_alarm_not_evaluated_when_sensor_invalid():
    m = AlarmManager()
    m.update(0.0, base_conds(tank_valid=False, tank_temp=None))
    m.update(100.0, base_conds(tank_valid=False, tank_temp=None))
    assert "TANK_TEMP_HIGH" not in m.active
    assert "TANK_TEMP_LOW" not in m.active
