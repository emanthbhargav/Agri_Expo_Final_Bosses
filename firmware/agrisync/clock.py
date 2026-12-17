"""Pure-Python UTC / monotonic clock helpers.

Works on CPython and MicroPython. No hardware imports.
"""

# First plausible UTC timestamp accepted as "synced": 2025-01-01T00:00:00Z
MIN_PLAUSIBLE_EPOCH = 1735689600

# H0 supports the fixed-offset timezones used by the config contract.
TZ_OFFSETS_S = {
    "Asia/Kolkata": 19800,   # UTC+05:30
    "UTC": 0,
    "Etc/UTC": 0,
}


def is_leap(year):
    return (year % 4 == 0 and year % 100 != 0) or (year % 400 == 0)


def days_from_civil(y, m, d):
    """Days since 1970-01-01 (Howard Hinnant's algorithm)."""
    y -= 1 if m <= 2 else 0
    era = (y if y >= 0 else y - 399) // 400
    yoe = y - era * 400
    doy = (153 * (m + (-3 if m > 2 else 9)) + 2) // 5 + d - 1
    doe = yoe * 365 + yoe // 4 - yoe // 100 + doy
    return era * 146097 + doe - 719468


def civil_from_days(z):
    """Inverse of days_from_civil -> (year, month, day)."""
    z += 719468
    era = (z if z >= 0 else z - 146096) // 146097
    doe = z - era * 146097
    yoe = (doe - doe // 1460 + doe // 36524 - doe // 146096) // 365
    y = yoe + era * 400
    doy = doe - (365 * yoe + yoe // 4 - yoe // 100)
    mp = (5 * doy + 2) // 153
    d = doy - (153 * mp + 2) // 5 + 1
    m = mp + (3 if mp < 10 else -9)
    y += 1 if m <= 2 else 0
    return y, m, d


def _digits(s):
    for ch in s:
        if ch < "0" or ch > "9":
            return False
    return len(s) > 0


def parse_iso_utc(text):
    """Parse 'YYYY-MM-DDTHH:MM:SSZ' (optional .fff, optional +00:00) -> epoch s.

    Returns None when malformed. Only UTC timestamps are accepted.
    """
    if not isinstance(text, str) or len(text) < 20:
        return None
    if text[4] != "-" or text[7] != "-" or text[10] not in ("T", "t"):
        return None
    if text[13] != ":" or text[16] != ":":
        return None
    ys, ms, ds = text[0:4], text[5:7], text[8:10]
    hs, mins, ss = text[11:13], text[14:16], text[17:19]
    for part in (ys, ms, ds, hs, mins, ss):
        if not _digits(part):
            return None
    year, month, day = int(ys), int(ms), int(ds)
    hour, minute, second = int(hs), int(mins), int(ss)
    if not (1970 <= year <= 9999 and 1 <= month <= 12 and 1 <= day <= 31):
        return None
    if hour > 23 or minute > 59 or second > 60:
        return None
    rest = text[19:]
    if rest.startswith("."):
        i = 1
        while i < len(rest) and "0" <= rest[i] <= "9":
            i += 1
        rest = rest[i:]
    if rest not in ("Z", "z", "+00:00", "-00:00"):
        return None
    days = days_from_civil(year, month, day)
    return days * 86400 + hour * 3600 + minute * 60 + second


def _pad2(n):
    return "0" + str(n) if n < 10 else str(n)


def format_iso_utc(epoch_s):
    """Epoch seconds -> 'YYYY-MM-DDTHH:MM:SSZ' (None passes through)."""
    if epoch_s is None:
        return None
    secs = int(epoch_s)
    days = secs // 86400
    rem = secs - days * 86400
    y, m, d = civil_from_days(days)
    hh = rem // 3600
    mm = (rem - hh * 3600) // 60
    ss = rem - hh * 3600 - mm * 60
    return "%04d-%02d-%02dT%s:%s:%sZ" % (y, m, d, _pad2(hh), _pad2(mm), _pad2(ss))


def format_day(epoch_s, tz_offset_s=0):
    """Local calendar date 'YYYY-MM-DD' for epoch seconds at a fixed UTC offset."""
    secs = int(epoch_s) + int(tz_offset_s)
    days = secs // 86400
    y, m, d = civil_from_days(days)
    return "%04d-%02d-%02d" % (y, m, d)


def tz_offset_s(timezone_name):
    """Fixed UTC offset for the H0 timezone names. Unknown names fall back to IST."""
    if timezone_name in TZ_OFFSETS_S:
        return TZ_OFFSETS_S[timezone_name]
    return 19800


class Clock:
    """Monotonic + wall clock with SNTP sync.

    ``mono_s_fn`` returns monotonic seconds since boot (from HalClock on the
    ESP32, or a fake in tests). Wall time is only valid after ``synced`` is True.
    """

    def __init__(self, mono_s_fn):
        self._mono_s_fn = mono_s_fn
        self.synced = False
        self._base_epoch_s = None
        self._base_mono_s = None

    def mono_s(self):
        return self._mono_s_fn()

    def sync_to_epoch(self, epoch_s):
        """Anchor wall time to a known UTC epoch second (e.g. from SNTP)."""
        if epoch_s is None or epoch_s < MIN_PLAUSIBLE_EPOCH:
            return False
        self._base_epoch_s = float(epoch_s)
        self._base_mono_s = self.mono_s()
        self.synced = True
        return True

    def now_utc_s(self):
        if not self.synced:
            return None
        return self._base_epoch_s + (self.mono_s() - self._base_mono_s)

    def day(self, timezone_name):
        now = self.now_utc_s()
        if now is None:
            return None
        return format_day(now, tz_offset_s(timezone_name))

    def sync_sntp(self):
        """Sync from NTP on the ESP32 (no-op failure on CPython/offline)."""
        try:
            import ntptime
            import time as _time
            ntptime.settime()
            return self.sync_to_epoch(_time.time())
        except Exception:
            return False
