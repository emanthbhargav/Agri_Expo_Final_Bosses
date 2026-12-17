from datetime import datetime, timezone

from agrisync.clock import (
    Clock, civil_from_days, days_from_civil, format_day, format_iso_utc,
    parse_iso_utc, tz_offset_s,
)


def test_days_from_civil_epoch_and_roundtrip():
    assert days_from_civil(1970, 1, 1) == 0
    for y, m, d in [(1970, 1, 1), (2000, 2, 29), (2026, 12, 17), (2024, 2, 29), (1999, 12, 31)]:
        z = days_from_civil(y, m, d)
        assert civil_from_days(z) == (y, m, d)


def test_parse_iso_utc_matches_datetime():
    s = "2026-12-17T08:30:12Z"
    expected = datetime(2026, 12, 17, 8, 30, 12, tzinfo=timezone.utc).timestamp()
    assert parse_iso_utc(s) == expected
    assert parse_iso_utc("2026-12-17T08:30:12.123Z") == expected
    assert parse_iso_utc("2026-12-17T08:30:12+00:00") == expected


def test_parse_iso_utc_rejects_malformed():
    for bad in [None, "", "2026-12-17", "2026-12-17 08:30:12Z",
                "2026-12-17T08:30:12", "2026-12-17T08:30:12+05:30",
                "2026-13-17T08:30:12Z", "abcd-ef-ghTij:kl:mnZ"]:
        assert parse_iso_utc(bad) is None


def test_format_roundtrip():
    for s in ["1970-01-01T00:00:00Z", "2026-12-17T08:30:12Z", "2024-02-29T23:59:59Z"]:
        assert format_iso_utc(parse_iso_utc(s)) == s
    assert format_iso_utc(None) is None


def test_day_format_ist():
    # 2026-12-17T20:00:00Z is 2026-12-18 01:30 IST
    e = parse_iso_utc("2026-12-17T20:00:00Z")
    assert tz_offset_s("Asia/Kolkata") == 19800
    assert format_day(e, tz_offset_s("Asia/Kolkata")) == "2026-12-18"
    assert format_day(e, 0) == "2026-12-17"


def test_clock_sync_and_day():
    t = [10.0]
    clock = Clock(lambda: t[0])
    assert not clock.synced
    assert clock.now_utc_s() is None
    assert clock.day("Asia/Kolkata") is None
    assert not clock.sync_to_epoch(1000)  # implausible pre-2025
    epoch = parse_iso_utc("2026-12-17T08:30:00Z")
    assert clock.sync_to_epoch(epoch)
    assert clock.synced
    t[0] = 15.0
    assert abs(clock.now_utc_s() - (epoch + 5.0)) < 1e-6
    assert clock.day("Asia/Kolkata") == "2026-12-17"
