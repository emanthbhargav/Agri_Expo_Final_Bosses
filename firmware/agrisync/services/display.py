"""Rotating 16x2 LCD status display service (portable, no hardware imports).

Polled from its own asyncio task every ~250 ms so I2C LCD writes never extend
the 100 ms control cycle. Pages rotate every PAGE_PERIOD_MS; content is
re-rendered at most once per REFRESH_MS and only changed rows are written.
I2C errors are swallowed; after MAX_FAILS consecutive failures the display is
marked absent and re-initialised every RETRY_MS.
"""
from agrisync import lcd_format

PAGE_PERIOD_MS = 3000
REFRESH_MS = 1000
RETRY_MS = 10000
MAX_FAILS = 3


class DisplayService:
    def __init__(self, lcd, state, now_ms):
        self.lcd = lcd
        self.state = state
        self.present = lcd is not None
        self.page = 0
        self.manual_page = None
        self._last_rotate_ms = now_ms
        self._last_render_ms = None
        self._last_lines = None
        self._fail_count = 0
        self._retry_ms = None

    # -- CLI helpers --------------------------------------------------------

    def set_manual_page(self, page):
        self.manual_page = int(page) % lcd_format.PAGE_COUNT
        self.page = self.manual_page
        self._last_render_ms = None

    def set_auto(self):
        self.manual_page = None
        self._last_rotate_ms = None
        self._last_render_ms = None

    # -- periodic work ------------------------------------------------------

    def poll(self, now_ms):
        if self.lcd is None:
            return
        if not self.present:
            if self._retry_ms is not None and now_ms - self._retry_ms >= RETRY_MS:
                self._try_recover(now_ms)
            return

        if self.manual_page is not None:
            page = self.manual_page
        else:
            if self._last_rotate_ms is None:
                self._last_rotate_ms = now_ms
            if now_ms - self._last_rotate_ms >= PAGE_PERIOD_MS:
                steps = (now_ms - self._last_rotate_ms) // PAGE_PERIOD_MS
                self._last_rotate_ms += steps * PAGE_PERIOD_MS
                self.page = (self.page + steps) % lcd_format.PAGE_COUNT
            page = self.page

        if (self._last_render_ms is not None
                and now_ms - self._last_render_ms < REFRESH_MS):
            return
        self._last_render_ms = now_ms

        try:
            line1, line2 = lcd_format.render_page(self.state, page)
        except Exception:
            return
        if (line1, line2) == self._last_lines:
            return
        try:
            self.lcd.show_lines(line1, line2)
            self._last_lines = (line1, line2)
            self._fail_count = 0
        except Exception:
            self._fail_count += 1
            if self._fail_count >= MAX_FAILS:
                self.present = False
                self._retry_ms = now_ms

    def _try_recover(self, now_ms):
        try:
            self.lcd.init()
            self.present = True
            self._fail_count = 0
            self._last_lines = None
            self._last_render_ms = None
            self._retry_ms = None
        except Exception:
            self._retry_ms = now_ms
