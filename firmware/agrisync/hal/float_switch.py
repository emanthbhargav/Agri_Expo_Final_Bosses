"""Debounced boolean level.

``raw=True`` means "asserted": low water, open E-stop, motion detected, etc.
Assert edge waits ``assert_ms`` of stable True; release waits ``clear_ms`` of
stable False. ``now_ms`` is a monotonic millisecond counter without wrap.
"""


class DebouncedLevel:
    def __init__(self, assert_ms, clear_ms, initial=False):
        self.assert_ms = assert_ms
        self.clear_ms = clear_ms
        self.stable = bool(initial)
        self._candidate = self.stable
        self._since = None

    def update(self, raw, now_ms):
        raw = bool(raw)
        if raw == self.stable:
            self._candidate = raw
            self._since = None
            return self.stable
        if self._since is None or self._candidate != raw:
            self._candidate = raw
            self._since = now_ms
            return self.stable
        need = self.assert_ms if raw else self.clear_ms
        if now_ms - self._since >= need:
            self.stable = raw
            self._since = None
        return self.stable
