"""Register-level MCP23017 I/O expander driver + health supervisor.

Wiring (doc 04 BP-04):
  GPA0 -> IN6 K6 return pump   (NO, energise = pump ON)
  GPA1 -> IN7 K7 aerator       (NC, energise = aerator PAUSED)
  GPA2 -> IN8 K8 spare         (NO, disabled)
  GPA3 -> spare output
  GPB0 <- sump low float       (HIGH = SUMP_LOW/open, 10k pull-up + 100 nF)
  GPB1 <- E-stop NC2 feedback  (HIGH = E_STOP engaged/open, 10k pull-up)
"""
IOCON = 0x05
IODIRA = 0x00
IODIRB = 0x01
GPPUB = 0x0D
GPIOB = 0x13
OLATA = 0x14
OLATB = 0x15


class MCP23017:
    def __init__(self, i2c, addr=0x20):
        self.i2c = i2c
        self.addr = addr

    def probe(self):
        return self.addr in self.i2c.scan()

    def _w(self, reg, val):
        self.i2c.writeto_mem(self.addr, reg, bytes([val & 0xFF]))

    def _r(self, reg):
        return self.i2c.readfrom_mem(self.addr, reg, 1)[0]

    def init(self):
        # IOCON: BANK=0 (sequential regs), SEQOP=0 (auto-increment), MIRROR=0, ODR=0
        self._w(IOCON, 0x00)
        # Latches LOW BEFORE enabling outputs -> K6 off, K7 de-energised (aerator ON)
        self._w(OLATA, 0x00)
        self._w(OLATB, 0x00)
        # GPA0-GPA3 outputs (0), GPA4-GPA7 inputs (1)
        self._w(IODIRA, 0xF0)
        # GPB0-GPB7 inputs
        self._w(IODIRB, 0xFF)
        # Weak pull-ups on GPB0/GPB1 (external 10k pull-ups are primary)
        self._w(GPPUB, 0x03)
        if self._r(IODIRA) != 0xF0 or self._r(IODIRB) != 0xFF:
            raise OSError("MCP23017 readback mismatch")

    def write_outputs(self, value):
        """Write electrical levels for GPA0..GPA3 via OLATA and verify readback."""
        v = value & 0x0F
        self._w(OLATA, v)
        if (self._r(OLATA) & 0x0F) != v:
            raise OSError("MCP23017 OLATA readback mismatch")

    def read_gpiob(self):
        return self._r(GPIOB)


class ExpanderHealth:
    """Tracks I2C/MCP health with fail-safe recovery.

    - Any read/write failure sets ``fault=True`` (IO_EXPANDER_FAULT).
    - While faulted, bring-up is retried every RETRY_MS; ``init()`` writes
      OLAT=0 before enabling outputs so the aerator is ON during recovery.
    - Fault clears only after OK_READS_TO_CLEAR consecutive good reads.
    """

    RETRY_MS = 5000
    OK_READS_TO_CLEAR = 3

    def __init__(self, mcp):
        self.mcp = mcp
        self.fault = True
        self._initialised = False
        self._ok_streak = 0
        self._last_retry_ms = None

    def mark_fault(self):
        self.fault = True
        self._initialised = False
        self._ok_streak = 0

    def _try_init(self, now_ms):
        if self.mcp is None:
            return False
        self._last_retry_ms = now_ms
        try:
            if not self.mcp.probe():
                return False
            self.mcp.init()
            self._initialised = True
            return True
        except Exception:
            self._initialised = False
            return False

    def poll(self, now_ms):
        """Returns GPIOB byte when readable, else None. Updates self.fault."""
        if not self._initialised:
            self.fault = True
            if self.mcp is None:
                return None
            if self._last_retry_ms is not None and now_ms - self._last_retry_ms < self.RETRY_MS:
                return None
            if not self._try_init(now_ms):
                return None

        try:
            data = self.mcp.read_gpiob()
        except Exception:
            self.mark_fault()
            return None

        if self.fault:
            self._ok_streak += 1
            if self._ok_streak >= self.OK_READS_TO_CLEAR:
                self.fault = False
                self._ok_streak = 0
        else:
            self._ok_streak = 0
        return data
