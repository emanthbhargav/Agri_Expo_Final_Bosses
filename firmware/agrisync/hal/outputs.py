"""Logical actuator state -> relay driver board electrical levels.

Relay channel map (doc 04 BP-04):
  K1 GPIO16 zone 1   K2 GPIO17 zone 2   K3 GPIO18 zone 3   K4 GPIO19 zone 4
  K5 GPIO23 mist     K6 MCP GPA0 return pump (NO)
  K7 MCP GPA1 aerator (NC fail-safe: relay de-energised = aerator ON)
  K8 MCP GPA2 spare (always off)
"""
from machine import Pin


class Outputs:
    def __init__(self, pump_pins, mist_pin, expander):
        self.pump_pins = [Pin(p, Pin.OUT, value=0) for p in pump_pins]
        self.mist_pin = Pin(mist_pin, Pin.OUT, value=0)
        self.expander = expander
        self._last_direct = None
        self._last_mcp = None

    @staticmethod
    def level(energise, active_high):
        """Electrical level for a logical 'relay energised' request.

        active_high=True  (Rev B board): energise -> 1, release -> 0
        active_high=False (active-low board): energise -> 0, release -> 1
        """
        return 1 if bool(energise) == bool(active_high) else 0

    def direct_low(self):
        for p in self.pump_pins:
            p.value(0)
        self.mist_pin.value(0)
        self._last_direct = None

    def apply(self, state, active_high, expander_ok):
        if not expander_ok:
            # SAFE-07: stop all direct outputs; best-effort de-energise the
            # expander latches (K7 de-energised = aerator ON).
            self.direct_low()
            self._last_mcp = None
            if self.expander is not None and self.expander.mcp is not None:
                try:
                    self.expander.mcp.write_outputs(0)
                except Exception:
                    pass
            return

        zones = state["zones"]
        desired = (zones[0]["on"], zones[1]["on"], zones[2]["on"], zones[3]["on"],
                   state["mist"]["on"])
        levels = (
            self.level(desired[0], active_high),
            self.level(desired[1], active_high),
            self.level(desired[2], active_high),
            self.level(desired[3], active_high),
            self.level(desired[4], active_high),
        )
        if levels != self._last_direct:
            for i in range(4):
                self.pump_pins[i].value(levels[i])
            self.mist_pin.value(levels[4])
            self._last_direct = levels

        # Expander: energise K6 for return pump ON; energise K7 ONLY while paused.
        aerator = state["aerator"]
        energies = (
            state["return_pump"]["on"],
            aerator["paused"],
            False,   # K8 spare
            False,   # GPA3 unused
        )
        mcp_val = 0
        for i in range(4):
            if self.level(energies[i], active_high):
                mcp_val |= (1 << i)

        if mcp_val != self._last_mcp:
            try:
                self.expander.mcp.write_outputs(mcp_val)
                self._last_mcp = mcp_val
            except Exception:
                self.expander.mark_fault()
                self.direct_low()
                self._last_mcp = None
