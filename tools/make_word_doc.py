"""Generate AGRI_SYNC_Robotics_Summary.docx (robotics + firmware reference).

Run:  .\\.venv\\Scripts\\python.exe tools\\make_word_doc.py
Output: AGRI_SYNC_Robotics_Summary.docx in the project root.
"""
import os

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "AGRI_SYNC_Robotics_Summary.docx")

ACCENT = RGBColor(0x0B, 0x6B, 0x4F)      # deep green
ACCENT2 = RGBColor(0x1F, 0x4E, 0x79)     # water blue
GREY = RGBColor(0x59, 0x59, 0x59)
CODE_FILL = "F2F4F1"
HEAD_FILL = "DCEBE3"

doc = Document()

# --- base styles -----------------------------------------------------------
normal = doc.styles["Normal"]
normal.font.name = "Calibri"
normal.font.size = Pt(10.5)
normal.paragraph_format.space_after = Pt(4)
normal.paragraph_format.line_spacing = 1.08

for sec in doc.sections:
    sec.left_margin = Cm(2.0)
    sec.right_margin = Cm(2.0)
    sec.top_margin = Cm(1.8)
    sec.bottom_margin = Cm(1.8)

for name, size, color in [("Heading 1", 16, ACCENT), ("Heading 2", 13, ACCENT2), ("Heading 3", 11.5, ACCENT2)]:
    st = doc.styles[name]
    st.font.name = "Calibri"
    st.font.size = Pt(size)
    st.font.bold = True
    st.font.color.rgb = color
    st.paragraph_format.space_before = Pt(10 if name == "Heading 1" else 8)
    st.paragraph_format.space_after = Pt(4)
    st.paragraph_format.keep_with_next = True


def shade(cell_or_par, fill):
    el = OxmlElement("w:shd")
    el.set(qn("w:val"), "clear")
    el.set(qn("w:color"), "auto")
    el.set(qn("w:fill"), fill)
    if hasattr(cell_or_par, "_tc"):
        cell_or_par._tc.get_or_add_tcPr().append(el)
    else:
        cell_or_par._p.get_or_add_pPr().append(el)


def h1(text):
    doc.add_heading(text, level=1)


def h2(text):
    doc.add_heading(text, level=2)


def h3(text):
    doc.add_heading(text, level=3)


def p(text="", bold=False, italic=False, size=None, color=None):
    par = doc.add_paragraph()
    if text:
        run = par.add_run(text)
        run.bold = bold
        run.italic = italic
        if size:
            run.font.size = Pt(size)
        if color:
            run.font.color.rgb = color
    return par


def rich(parts):
    """parts: list of (text, bold) tuples."""
    par = doc.add_paragraph()
    for text, bold in parts:
        run = par.add_run(text)
        run.bold = bold
    return par


def bullet(text, level=0):
    par = doc.add_paragraph(style="List Bullet" if level == 0 else "List Bullet 2")
    par.add_run(text)
    par.paragraph_format.space_after = Pt(2)
    return par


def numbered(text):
    par = doc.add_paragraph(style="List Number")
    par.add_run(text)
    par.paragraph_format.space_after = Pt(2)
    return par


def code(text):
    par = doc.add_paragraph()
    par.paragraph_format.left_indent = Cm(0.3)
    par.paragraph_format.space_before = Pt(2)
    par.paragraph_format.space_after = Pt(6)
    shade(par, CODE_FILL)
    lines = text.strip("\n").split("\n")
    for i, line in enumerate(lines):
        run = par.add_run(line)
        run.font.name = "Consolas"
        run.font.size = Pt(8.5)
        rpr = run._element.get_or_add_rPr()
        rfonts = OxmlElement("w:rFonts")
        rfonts.set(qn("w:ascii"), "Consolas")
        rfonts.set(qn("w:hAnsi"), "Consolas")
        rfonts.set(qn("w:cs"), "Consolas")
        rpr.append(rfonts)
        if i < len(lines) - 1:
            run.add_break()
    return par


def table(headers, rows, widths=None, font_size=8.8):
    t = doc.add_table(rows=1, cols=len(headers))
    try:
        t.style = "Table Grid"
    except Exception:
        pass
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    hdr = t.rows[0].cells
    for i, htxt in enumerate(headers):
        hdr[i].text = ""
        par = hdr[i].paragraphs[0]
        run = par.add_run(htxt)
        run.bold = True
        run.font.size = Pt(font_size)
        run.font.color.rgb = RGBColor(0x10, 0x2A, 0x20)
        shade(hdr[i], HEAD_FILL)
    for row in rows:
        cells = t.add_row().cells
        for i, val in enumerate(row):
            cells[i].text = ""
            par = cells[i].paragraphs[0]
            run = par.add_run(str(val))
            run.font.size = Pt(font_size)
            par.paragraph_format.space_after = Pt(1)
    if widths:
        for row in t.rows:
            for i, w in enumerate(widths):
                if i < len(row.cells):
                    row.cells[i].width = Cm(w)
    doc.add_paragraph().paragraph_format.space_after = Pt(2)
    return t


def kv_table(pairs, key_w=4.0, val_w=12.5):
    return table(["Item", "Detail"], pairs, widths=[key_w, val_w])


def page_break():
    doc.add_page_break()


# ===========================================================================
# TITLE
# ===========================================================================
tp = doc.add_paragraph()
tp.alignment = WD_ALIGN_PARAGRAPH.CENTER
r = tp.add_run("AGRI_SYNC")
r.bold = True
r.font.size = Pt(34)
r.font.color.rgb = ACCENT

sp = doc.add_paragraph()
sp.alignment = WD_ALIGN_PARAGRAPH.CENTER
r = sp.add_run("Robotics, Sensors, Actuators & ESP32 Firmware — Detailed Summary")
r.font.size = Pt(15)
r.font.color.rgb = ACCENT2
r.bold = True

sp2 = doc.add_paragraph()
sp2.alignment = WD_ALIGN_PARAGRAPH.CENTER
r = sp2.add_run("Farm Loop Control Unit Rev B  •  ESP32-WROOM-32 + MCP23017  •  MicroPython firmware h0-0.1.0")
r.font.size = Pt(10.5)
r.font.color.rgb = GREY

doc.add_paragraph()
kv_table([
    ("Project name", "AGRI_SYNC (implementation of the Farm Loop Rev B robotics plan; docs 03, 04 and 05 of the planning pack)"),
    ("Scope of this document", "All robotics hardware in Rev B and the complete ESP32 MicroPython firmware: every module, every function, and why it exists."),
    ("Current milestone", "Edge firmware running on the physical ESP32 (COM5, ESP32-D0WD-V3, 4 MB flash, MicroPython v1.29.0). Breadboard wiring and water loads not attached yet."),
    ("Controller", "One classic ESP32-WROOM-32 DevKit + one MCP23017 16-bit I²C I/O expander + one 8-channel relay/driver board (K1–K8)."),
    ("Toolchain", "VS Code on Windows; MicroPython on the board; CPython 3.11 in .venv for flashing, deployment, serial monitor and 112 automated tests."),
    ("Safety authority", "The ESP32 edge owns every interlock. The mobile app / cloud (later) may request actions but can never override a safety block."),
    ("LCD add-on", "16x2 HD44780 LCD on PCF8574 I2C backpack (0x27/0x3F auto-detect) with 5 rotating status pages; code written and unit-tested, screen not yet connected during the bench run (lcd=none, i2c: no devices)."),
    ("Status of verification", "Logic: 112/112 CPython tests pass. On-board: boot, safe outputs, serial telemetry, serial CLI, NVS persistence and fail-safe fault behaviour verified. Physical HITL tests (TP-01…TP-13) pending breadboard."),
], key_w=3.6, val_w=13.0)

p("Source documents: 03-robotics-plan.md (requirements, safety rules, sensor/actuator logic, firmware architecture), "
  "04-robotics-blueprints.md (BP-01…BP-09 wiring, power, pinout, harness, test points), "
  "05-api-data-and-firmware-contract.md (state snapshot, MQTT topics, commands, config, alarms).",
  italic=True, size=9, color=GREY)

page_break()

# ===========================================================================
# 1. EXECUTIVE SUMMARY
# ===========================================================================
h1("1. Executive Summary")
p("AGRI_SYNC is a small, sensor-driven, water-reusing farm model controlled by a single ESP32 at the edge. "
  "It coordinates three material loops — rainwater irrigation, an aquaponics fish-to-crop loop, and a manual "
  "compost loop — through 8 relay channels and 12 sensor inputs. The edge controller samples sensors every 100 ms–2 s, "
  "evaluates hard safety interlocks before any rule, drives pumps/mist/return pump/aerator through a relay board, "
  "and reports a structured state snapshot that the future mobile app and Supabase backend will consume over MQTT/TLS.")
p("Four design ideas run through the whole system and through this document:")
bullet("The edge owns safety. Water level, sump level, E-stop, expander health and DHT validity are evaluated locally every cycle. "
       "No remote command, mode change or automatic rule can bypass them.")
bullet("Fail-safe by construction. The aerator relay K7 uses its NC contact and is energised only to pause aeration; "
       "floats and the E-stop feedback are wired so that an open wire or broken connection means LOW_WATER / SUMP_LOW / E_STOP. "
       "All relay inputs have 10 kΩ pull-downs so reset/power-up leaves pumps off and the aerator on.")
bullet("Pure logic, thin hardware layer. All control, safety, command, alarm and telemetry logic is pure Python "
       "(agrisync.domain, clock, config, telemetry) that runs unchanged on CPython for tests and on MicroPython on the ESP32. "
       "Only agrisync.hal and agrisync.store touch `machine`, `esp32`, `dht` or NVS.")
bullet("Everything in VS Code and Python. Firmware is MicroPython (edited in VS Code, deployed over USB with mpremote); "
       "flashing (esptool), deployment, the serial monitor and the test suite are CPython scripts in the same workspace.")

h2("1.1 What currently runs on the ESP32")
kv_table([
    ("Flashed firmware", "MicroPython v1.29.0 (ESP32_GENERIC build of 2026-08-24) at flash offset 0x1000; verified with mpremote."),
    ("Deployed firmware", "AGRI_SYNC h0-0.1.0 — 32 files from firmware/ (boot.py, main.py, config/defaults.json, agrisync package)."),
    ("Boot log", "AGRI_SYNC h0-0.1.0, reset_cause logged, mode=MANUAL, store=nvs, expander status, telemetry every 5 s, serial CLI ready."),
    ("Without wiring", "IO_EXPANDER_FAULT is raised because no MCP23017 answers at 0x20; DHT_FAULT and TANK_TEMP_SENSOR_FAULT appear after 3 failed "
                        "DHT reads / 2 failed DS18B20 reads. All actuation commands are rejected with IO_EXPANDER_FAULT; aerator is reported ON."),
    ("Verified on hardware", "Boot banner and telemetry; serial CLI (help, status, json, mode, run, stop, cal); hard-block rejection; "
                             "NVS persistence of soil calibration across reset; I²C scan returns empty with no expander; ADC and watchdog modules present."),
    ("Not yet implemented", "MQTT/TLS publish/subscribe transport and remote config apply handler; physical HITL verification; final calibration of real probes."),
], key_w=3.6, val_w=13.0)

# ===========================================================================
# 2. ARCHITECTURE
# ===========================================================================
h1("2. System Architecture & Why the Edge Owns Safety")
p("The controller is one ESP32-WROOM-32 DevKit plus one MCP23017 I²C expander. The ESP32 has just enough safe pins "
  "for the legacy layout (4 soil ADC inputs on ADC1, 4 IR inputs, DHT11, DS18B20, rain float, 5 direct relay drivers), "
  "while the MCP23017 adds the aquaponics return pump (K6), the fail-safe aerator (K7), a spare channel (K8), the sump float "
  "(GPB0) and E-stop feedback (GPB1). One controller keeps a single firmware image, a single safety state machine and a single "
  "config/telemetry contract. The trade-off — I²C as a single point of failure for the expander channels — is mitigated by "
  "fail-safe defaults (K7 NC + pull-downs) and the IO_EXPANDER_FAULT supervisor that retries every 5 s and requires 3 good reads to recover.")
p("Signal path per 100 ms control cycle:")
code("""
Sensors (soil ×4, IR ×4, DHT11, DS18B20, rain float, sump float, E-stop NC2, MCP health)
        │  SensorHub: scheduling, debounce, validity, calibration
        ▼
compute_blocks()  ── hard safety blocks, highest priority first:
        │            IO_EXPANDER_FAULT > E_STOP_ENGAGED > LOW_RAIN_WATER / SUMP_LOW > DHT_INVALID
        ▼
apply_hard_blocks() + complete_timed_runs()   (safety stops before any rule)
        ▼
Mode rules: AUTO irrigation/mist (only in AUTO) → aquaponics (return pump, aerator pause timers) → blocked_by
        ▼
Outputs.apply(): direct GPIO 16–19, 23 → K1–K5 ; MCP23017 GPA0–GPA2 → K6–K8 (K7 energised ONLY when paused)
        ▼
Alarms (raise/clear with hysteresis) → runtime counters → serial telemetry / snapshot → NVS persist → watchdog feed
""")
p("Why this order matters: safety blocks are always computed before rules and before outputs, so a manual command or an "
  "AUTO rule can never energise an actuator that is blocked. Hard blocks immediately stop active actuators and cancel pauses.")

# ===========================================================================
# 3. PIN MAP / HARDWARE INVENTORY
# ===========================================================================
h1("3. Hardware Inventory & Pin Map (Rev B)")
h2("3.1 Pin map implemented in firmware/agrisync/hal/board.py")
table(["Function", "ESP32 / MCP pin", "Electrical / wiring notes", "Why this pin"], [
    ("Soil probe Z1–Z4 AOUT", "GPIO 32, 33, 34, 35 (ADC1_CH4–CH7)", "Analog 0–3.3 V; 10 kΩ series + 100 nF to GND; 12-bit; median of 7", "ADC1 stays usable while Wi-Fi is active; ADC2 is shared with Wi-Fi on classic ESP32. 34/35 are input-only, which is fine for analog"),
    ("DHT11 DATA", "GPIO 4", "1-wire bidirectional, 3.3 V, 10 kΩ pull-up", "Legacy pin, safe non-strapping GPIO"),
    ("DS18B20 DQ", "GPIO 5", "1-Wire, 3-wire powered, 4.7 kΩ pull-up DQ–3.3 V", "Safe GPIO, decoupled from ADC pins"),
    ("IR zone 1–3 OUT", "GPIO 25, 26, 27", "Digital in, active-low, internal pull-up enabled", "Legacy pins; active-low modules"),
    ("IR zone 4 OUT", "GPIO 39", "Digital in, active-low, EXTERNAL 10 kΩ pull-up + 100 nF", "Moved off GPIO 14 (strapping pin that emits PWM at boot); 39 is input-only so external pull-up is mandatory"),
    ("Rain-cistern low float", "GPIO 36", "External 10 kΩ pull-up + 100 nF; switch to GND when water OK; HIGH = LOW_WATER/open", "Input-only fail-safe pin; open/broken wire reads LOW_WATER"),
    ("I²C SDA / SCL", "GPIO 21 / 22", "100 kHz, 4.7 kΩ pull-ups to 3.3 V", "Default ESP32 I²C pins; short traces to MCP23017"),
    ("Irrigation pump drivers K1–K4", "GPIO 16, 17, 18, 19", "→ relay board IN1–IN4; 10 kΩ pull-down on each IN; active-high board", "Kept from Rev A; available on WROOM-32 (not WROVER)"),
    ("Mist maker driver K5", "GPIO 23", "→ relay IN5; 10 kΩ pull-down", "Legacy pin"),
    ("Return pump driver K6", "MCP23017 GPA0", "→ relay IN6; NO contact; 10 kΩ pull-down", "Expander output adds aquaponics life-support without using risky ESP32 pins"),
    ("Aerator driver K7", "MCP23017 GPA1", "→ relay IN7; NC contact; 10 kΩ pull-down; relay de-energised = aerator ON", "Fail-safe: reset, power loss or expander fault leaves aerator running"),
    ("Spare driver K8", "MCP23017 GPA2", "→ relay IN8; disabled, always LOW", "Future use (refill/aux) without rewiring"),
    ("Sump low float", "MCP23017 GPB0", "External 10 kΩ pull-up to 3.3 V + 100 nF; HIGH = SUMP_LOW/open; internal weak pull-up also enabled", "Expander input; fail-safe open = SUMP_LOW"),
    ("E-stop feedback (NC2)", "MCP23017 GPB1", "3.3 V → 10 kΩ → GPB1 → NC2 → GND; HIGH = E_STOP engaged/open; 200 ms debounce", "Second NC contact senses the latching E-stop without loading the power circuit"),
], widths=[3.4, 3.3, 5.6, 4.5], font_size=8.2)

h2("3.2 Pins deliberately left unconnected")
p("GPIO 0, 2, 12, 15 (strapping/boot behaviour), GPIO 14 (legacy strapping IR pin), GPIO 13 (boot glitch risk), "
  "GPIO 1/3 (UART0 USB serial service), GPIO 6–11 (internal SPI flash). Using them risks boot failures, false outputs "
  "or losing the USB serial console. On a WROVER module GPIO 16/17 are reserved for PSRAM, so the plan is WROOM-only; "
  "if a WROVER is ever used, K1–K4 move to MCP GPA3–GPA6 and the firmware constants change.")

h2("3.3 Bill of materials (Rev B)")
table(["Item", "Qty", "Role & why"], [
    ("ESP32-WROOM-32 DevKit (ESP32-D0WD-V3, 4 MB)", "1", "Edge controller: sampling, safety logic, rules, MQTT client, telemetry"),
    ("MCP23017 breakout (address 0x20)", "1", "16 extra I/O over I²C: return pump, aerator, spare, sump float, E-stop feedback"),
    ("8-channel relay/driver board, 3.3 V-compatible, active-high, with flyback diodes", "1", "K1–K8; isolates 12 V loads from 3.3 V logic; never drive a relay coil or load from a GPIO"),
    ("Capacitive soil moisture probes", "4", "Relative soil moisture per bed; capacitive type resists corrosion (resistive probes only for short demo)"),
    ("IR obstacle/proximity modules", "4", "Movement/entry events at row boundaries; informational only, never actuates"),
    ("DHT11 module", "1", "Air temperature and relative humidity for the mist hysteresis rule (indicative, not safety-grade)"),
    ("DS18B20 waterproof probe", "1", "Fish-tank water temperature, ±0.5 °C class after offset; informational + high/low warning band"),
    ("Float switches", "2", "Rain cistern low-water fail-safe (GPIO36) and sump low-level fail-safe (GPB0)"),
    ("Latching E-stop, 2NC contacts", "1", "NC1 cuts +12 V to pump/mist/return bus in hardware; NC2 feeds GPB1 sense; aerator branch stays powered"),
    ("12 V SELV PSU (~8 A) + buck 12 V→5 V ≥5 A + fuses F0–F9", "1 set", "Power tree per BP-02: E-stop-switched bus for K1–K6, always-hot fused branch for K7 aerator, 5 V for relay coils and ESP32"),
    ("Resistors/caps: 10 kΩ pull-downs ×8, 10 kΩ pull-ups (DHT, rain, IR4, sump, E-stop, MCP RESET), 4.7 kΩ (I²C, DS18B20), 100 nF (ADC/floats/IR4/MCP)", "set", "Signal conditioning, defined reset states, noise immunity"),
    ("Loads: 4 irrigation pumps, mist maker, aquaponics return pump, aerator", "1 each", "Controlled through K1–K7; aerator on K7 NC fail-safe branch"),
    ("Service jumper JP1", "1", "Open before USB is connected when the 5 V buck is present, so buck and USB 5 V do not fight"),
], widths=[5.2, 1.2, 10.4], font_size=8.2)

# ===========================================================================
# 4. THE THREE LOOPS
# ===========================================================================
h1("4. The Three Loops & Material Flow (BP-01 / BP-07)")
table(["Loop", "Path", "Electronics involved", "Automation / note"], [
    ("1. Water loop", "Roof/funnel → leaf screen → first-flush → covered rain cistern → K1–K4 pumps → drip lines in soil beds 1–4", "Rain float S-RAIN (GPIO36), soil probes S-SOIL-1..4 (ADC1 32/33/34/35), pumps via K1–K4", "AUTO irrigation with hysteresis (on ≤35 %, off ≥55 %), max 8 s, 300 s cooldown, 360 s/day cap; blocked by LOW_RAIN_WATER, E-stop, expander fault, invalid probe"),
    ("2. Fish-to-crop loop", "Fish tank → solids filter → biofilter → grow bed → sump → K6 return pump → fish tank; aerator → air stone", "DS18B20 S-TANK (GPIO5), sump float S-SUMP (GPB0), return pump K6 (GPA0), aerator K7 (GPA1, NC fail-safe)", "Return pump default ON (blocked by SUMP_LOW, E-stop, expander fault); aerator always ON unless a bounded MAINTENANCE pause in model mode"),
    ("3. Waste-to-soil loop", "Grow-bed trimmings + settled filter solids → compost/worm bin → finished compost → soil beds", "None (manual, labels/arrows only)", "No automation; app records notes in a later phase"),
    ("Safety path", "E-stop NC1 in series with +12 V feed to K1–K6 loads; NC2 to GPB1", "2NC latching E-stop; aerator branch on separate always-hot fused feed F8", "Pressing E-stop removes power from irrigation, mist and return pump in hardware; aerator and ESP32 logic keep running; firmware detects E_STOP_ENGAGED within 200 ms and blocks commands"),
], widths=[2.2, 4.4, 4.4, 5.8], font_size=8.2)
p("Critical non-connections: rainwater is never automatically plumbed to the fish tank (rainwater is not fish-ready); "
  "soil-bed runoff stays separate from the fish circuit; raw manure/solids never go directly to fish or soil; IR motion "
  "never triggers any actuator; the mist cup is manually filled/self-contained in the baseline (if plumbed from the cistern "
  "it must also be blocked by LOW_RAIN_WATER).")

# ===========================================================================
# 5. SENSORS
# ===========================================================================
h1("5. Sensors — What, Why, Wiring, Firmware Behaviour")
p("Each sensor has a defined sampling cadence, validity check, failure behaviour and alert. All sensor logic lives in "
  "services/sensors.py (SensorHub) with pure conversion/validity helpers in domain/safety.py and alarm hysteresis in "
  "domain/alarms.py.")

h2("5.1 Capacitive soil moisture probes ×4")
kv_table([
    ("Measures / why", "Relative soil moisture index 0–100 % per bed, used by AUTO irrigation hysteresis. Capacitive probes are specified because resistive probes corrode under continuous DC bias."),
    ("Wiring", "3.3 V only; AOUT → 10 kΩ series → GPIO 32/33/34/35; 100 nF from pin to GND. Never feed a 5 V analog output into the ESP32."),
    ("Sampling (how)", "One zone per 500 ms tick (each zone every 2 s): discard first conversion, read 7 samples ~4 ms apart, sort, take the median (rejects relay-switching spikes). ADC 11 dB attenuation, 12-bit (0–4095). Implemented in hal/adc.py SoilADC.read_zone() and SensorHub._read_soil_zone()."),
    ("Conversion (how)", "safety.soil_eval(raw, dry_raw, wet_raw): pct = clamp(100 × (raw − dry_raw) / (wet_raw − dry_raw), 0, 100), rounded to 0.1. Works for either probe polarity as long as dry ≠ wet. Defaults dry=3000, wet=1400 (placeholders until calibrated)."),
    ("Validity rules (why)", "raw must be 500–4000 (rejects open circuit/short/rail stuck); |dry_raw − wet_raw| ≥ 300 and both 0–4095 (rejects inverted/bad calibration). Invalid → pct 0, valid=false."),
    ("Failure behaviour", "Invalid zone: no automatic watering for that zone; a running AUTO pump for that zone stops. Manual watering still allowed if no other hard block (SAFE-09). Alert SOIL_SENSOR_FAULT after any zone invalid ≥ 30 s; clears when all zones valid for 10 s."),
    ("Calibration", "Dry: probe in dry media 5 min, record median raw → dry_raw. Wet: saturate, drain 10 min, same insertion → wet_raw. Save per zone with serial CLI `cal <zone> <dry> <wet>` (persisted to NVS). Verify dry ≤10 %, saturated ≥90 %, mid soil 40–60 %."),
    ("Placement", "Root zone, 50–70 mm deep in model bed, midway between stem and drip outlet, not beside the emitter or against the container wall."),
], key_w=3.6, val_w=13.0)

h2("5.2 IR proximity sensors ×4 (informational only)")
kv_table([
    ("Why", "Movement/entry events at the model entrance and crop-row boundaries for the app's activity log. By requirement ROB-F-09 they never start pumps, stop aeration, trigger mist or raise a critical alert."),
    ("Wiring", "3.3 V, GND, OUT active-low. Zones 1–3 on GPIO 25/26/27 with internal pull-up. Zone 4 on GPIO 39 with EXTERNAL 10 kΩ pull-up + 100 nF (input-only pin)."),
    ("Firmware behaviour", "SensorHub._read_fast() reads every 100 ms; DebouncedLevel(100 ms, 100 ms) per sensor; rising edge queues an ir.detected event with rate_limited flag (events limited to one per 10 s per sensor). ControlLoop emits EVENT ir.detected lines. Low-trust data: valid is always true when the pin is readable."),
    ("Why moved from GPIO 14", "GPIO 14 is a strapping pin that outputs PWM at boot and caused false triggers in Rev A; GPIO 14 is now left unconnected (LEG-01)."),
], key_w=3.6, val_w=13.0)

h2("5.3 DHT11 air temperature & humidity")
kv_table([
    ("Why", "Drives the AUTO mist hysteresis rule (mist ON at RH ≤ 55 %, OFF at RH ≥ 65 %, max 30 s run, 60 s cooldown, 1200 s/day cap). Indicative only: DHT11 accuracy (±2 °C, ±5 % RH) is not safety-grade."),
    ("Wiring / placement", "GPIO 4, 3.3 V, GND, 10 kΩ DATA–3.3 V pull-up (usually on module). Shaded, ventilated at canopy height, away from mist stream, pumps and the electronics box."),
    ("Sampling (how)", "SensorHub._read_air() every 2 s (DHT11 minimum interval 1 s); hal/dht11.py DHT11Sensor.read() catches every exception and validates −10…60 °C and 5…95 % RH. Invalid readings store temp_c/rh_pct = null, valid=false."),
    ("Failure behaviour (why)", "Any invalid reading immediately blocks/stops mist (blocks.mist = DHT_INVALID; SAFE-08), both auto and manual, until valid again. AlarmManager.note_dht(): DHT_FAULT raised after 3 consecutive failures, cleared after 3 consecutive valid reads (hysteresis prevents flapping)."),
], key_w=3.6, val_w=13.0)

h2("5.4 DS18B20 fish-tank water temperature")
kv_table([
    ("Why", "Monitors fish-tank temperature against a configurable warning band (default 22–30 °C, 0.5 °C hysteresis, 10 s persistence). Informational only — no heating/cooling automation in Rev B."),
    ("Wiring / placement", "3-wire powered (VDD 3.3 V, GND, DQ → GPIO 5) with 4.7 kΩ DQ–3.3 V pull-up; not parasite power. ≥50 mm below lowest water level, away from wall, return outlet and aerator bubbles; strain-relieved."),
    ("Driver (how)", "hal/ds18b20.py DS18B20 is a minimal 1-Wire bit-bang driver using open-drain timing: reset/presence, Skip-ROM 0xCC, Convert T 0x44, Read Scratchpad 0xBE, 9 bytes, CRC8 check (crc.py, poly 0x31 reflected 0x8C). Conversion is asynchronous: SensorHub calls request_tank_temp() every 5 s, waits 800 ms (12-bit conversion needs 750 ms) then reads the scratchpad so the control loop never blocks for 750 ms."),
    ("Validity / offset", "CRC must match; raw temperature must be −5…50 °C (also rejects the 85 °C power-on value); then offset_c from config (clamp ±3 °C) is added and rounded to 0.1 °C. Out-of-range/CRC error → invalid, temp null."),
    ("Failure / alarms", "AlarmManager.note_tank(): TANK_TEMP_SENSOR_FAULT raised after 2 consecutive failed reads, cleared after 3 valid reads. TANK_TEMP_HIGH: temp > max_c for 10 s, clears when < max_c − 0.5 for 10 s. TANK_TEMP_LOW: < min_c for 10 s, clears when > min_c + 0.5 for 10 s. Temperature alarms are not evaluated while invalid."),
], key_w=3.6, val_w=13.0)

h2("5.5 Rain-cistern low-water float switch (fail-safe)")
kv_table([
    ("Why", "Protects irrigation pumps from dry running and blocks watering when the rain tank is empty (SAFE-01)."),
    ("Wiring (fail-safe orientation)", "3.3 V → 10 kΩ → GPIO 36 node; 100 nF to GND; float switch closes node to GND when water is above the low mark. LOW = water OK; HIGH = LOW_WATER or broken/unplugged wire. GPIO36 has no internal pull-up, so the external 10 kΩ is mandatory."),
    ("Debounce", "hal/float_switch.py DebouncedLevel(assert 3000 ms, clear 5000 ms). At boot, the debouncer is primed with the first raw reading so a low tank blocks immediately (no free 3 s window)."),
    ("Effect (how)", "blocks.irrigation = LOW_RAIN_WATER → all running irrigation pumps stop within the next 100 ms cycle and all manual/auto irrigation starts are rejected; calibration-independent. Does not stop return pump, mist (separate cup) or aerator. Alarm LOW_RAIN_WATER (critical) mirrors the debounced state; clears after 5 s stable OK."),
    ("Serial / CLI check", "With no float wired, GPIO36 floats but reads are treated as OK/HIGH per the pull-up orientation; test with a jumper from GPIO36 to GND (OK) and open (LOW_WATER)."),
], key_w=3.6, val_w=13.0)

h2("5.6 Sump low-level float switch (fail-safe)")
kv_table([
    ("Why", "Protects the aquaponics return pump from dry running and blocks it when the sump is empty (SAFE-02)."),
    ("Wiring", "Same orientation as rain float but read through MCP23017 GPB0 (bit 0): 3.3 V → 10 kΩ → GPB0; 100 nF to GND; switch closes to GND when water OK; HIGH = SUMP_LOW/open. Internal GPB0 weak pull-up also enabled via GPPUB."),
    ("Effect", "blocks.return_pump = SUMP_LOW → return pump off, commands rejected, any active maintenance pause cancelled; irrigation/mist/aerator unaffected. Alarm SUMP_LOW (critical) mirrors the debounced state (3 s assert / 5 s clear). If the expander is faulty, sump.valid=false and IO_EXPANDER_FAULT takes over."),
], key_w=3.6, val_w=13.0)

h2("5.7 E-stop feedback (second NC contact, fail-safe)")
kv_table([
    ("Why", "Lets the firmware know the emergency stop is pressed or its sense wire is broken, so every pump/mist/return command is refused with E_STOP_ENGAGED even after reset, while the first NC contact independently removes +12 V from those loads (SAFE-03)."),
    ("Wiring", "3.3 V → 10 kΩ → MCP23017 GPB1 (bit 1) → 100 nF to GND; E-stop NC2 between GPB1 and GND. Released = closed = LOW = OK; pressed/latched or broken wire = HIGH = ENGAGED."),
    ("Debounce / effect", "DebouncedLevel(200 ms, 200 ms) in SensorHub._read_fast(). blocks for irrigation, mist, return pump and spare = E_STOP_ENGAGED; active maintenance pauses are cancelled so the aerator returns to ON. Alarm E_STOP_ENGAGED (critical). After release 200 ms stable LOW clears the alarm; interrupted manual commands never resume."),
    ("Hardware note", "NC1 cuts +12 V to K1–K6 loads in hardware. The aerator branch is fed from an always-hot fused branch through K7 NC so aeration continues while the E-stop is pressed. If the mist maker is not a 12 V load, its supply must also be cut by an additional NC contact/contactor before use."),
], key_w=3.6, val_w=13.0)

h2("5.8 Sampling schedule and debounce summary")
table(["Input", "Cadence", "Debounce / validation", "Where in firmware"], [
    ("Rain float (GPIO36)", "Every 100 ms", "Assert 3 s, clear 5 s; primed at boot", "SensorHub._read_fast + DebouncedLevel"),
    ("Sump float (GPB0)", "Every 100 ms", "Assert 3 s, clear 5 s; invalid during expander fault", "SensorHub._read_fast + DebouncedLevel"),
    ("E-stop sense (GPB1)", "Every 100 ms", "200 ms both directions; invalid during expander fault", "SensorHub._read_fast + DebouncedLevel"),
    ("IR ×4 (25/26/27/39)", "Every 100 ms", "100 ms both directions; event gap 10 s", "SensorHub._read_fast"),
    ("Soil ×4 (32/33/34/35)", "One zone every 500 ms (= 2 s per zone)", "Median of 7 samples; raw 500–4000; calibration separation ≥300", "SensorHub._read_soil_zone"),
    ("DHT11 (GPIO4)", "Every 2 s (first at ~1 s)", "−10…60 °C, 5…95 % RH; 3-fail / 3-ok alarm hysteresis", "SensorHub._read_air"),
    ("DS18B20 (GPIO5)", "Start every ~5 s, read 800 ms later", "CRC8, −5…50 °C; 2-fail / 3-ok alarm; temp alarms 10 s + 0.5 °C hysteresis", "SensorHub._poll_tank"),
    ("MCP23017 health", "Every 100 ms", "Fault on any I²C error; retry init every 5 s; clear after 3 good reads", "ExpanderHealth.poll"),
], widths=[3.4, 4.3, 5.2, 3.9], font_size=8.2)

# ===========================================================================
# 6. ACTUATORS / RELAYS / POWER
# ===========================================================================
h1("6. Actuators, Relays, Power & Fail-Safe Design")
h2("6.1 Relay channel table (implemented in hal/outputs.py)")
table(["Channel", "Relay board input", "Driven by", "Contact", "Load", "Safe state at reset", "Rule"], [
    ("K1", "IN1", "GPIO 16", "NO", "Irrigation pump Z1", "OFF", "AUTO/manual timed, max 8 s auto / 60 s manual, blocked by hard blocks"),
    ("K2", "IN2", "GPIO 17", "NO", "Irrigation pump Z2", "OFF", "Same, independent zone"),
    ("K3", "IN3", "GPIO 18", "NO", "Irrigation pump Z3", "OFF", "Same"),
    ("K4", "IN4", "GPIO 19", "NO", "Irrigation pump Z4", "OFF", "Same"),
    ("K5", "IN5", "GPIO 23", "NO", "Mist maker supply", "OFF", "AUTO hysteresis on RH, max 30 s, 60 s cooldown; blocked by DHT_INVALID/E-stop/expander fault"),
    ("K6", "IN6", "MCP GPA0", "NO", "Aquaponics return pump", "OFF", "ON by default in AUTO/MANUAL/MAINTENANCE unless SUMP_LOW/E-stop/expander fault or a maintenance pause"),
    ("K7", "IN7", "MCP GPA1", "NC (fail-safe)", "Aerator", "ON", "Relay energised ONLY while paused: MAINTENANCE + livestock_mode=model + 60–600 s pause; auto-resume on expiry/mode exit/E-stop/expander fault/reboot"),
    ("K8", "IN8", "MCP GPA2", "NO", "Spare (disabled)", "OFF", "Always LOW; reserved for future refill/aux"),
], widths=[1.3, 1.9, 1.9, 1.5, 2.6, 1.9, 5.7], font_size=8.0)

h2("6.2 Why the electrical design is safe")
bullet("Active-high driver board (config driver.active_high = true): logical HIGH at an input energises the relay. Outputs.level(energise, active_high) computes the electrical level, so an active-low board can be supported by one flag without touching logic — but bench verification TP-04/TP-05 is mandatory before connecting loads.")
bullet("10 kΩ pull-downs on IN1–IN8 hold every relay input LOW whenever the ESP32 is in reset or its pins float, so K1–K6/K8 are open and K7 is de-energised (NC closed → aerator ON). boot.py and main.py also actively drive GPIO 16–19, 23 LOW before anything else.")
bullet("MCP23017 init order (hal/mcp23017.py MCP23017.init): IOCON=0x00 (banked sequential registers, auto-increment), OLATA/OLATB=0x00 first, then IODIRA=0xF0 (GPA0–GPA3 outputs), IODIRB=0xFF (inputs), GPPUB=0x03 (weak pull-ups on GPB0/GPB1), then read-back verification of both direction registers. Latches are written before pins become outputs, so the return pump and aerator pause can never glitch on at init.")
bullet("K7 inversion is centralised in Outputs.apply(): the bit for GPA1 is set from state['aerator']['paused'] — not from 'on'. Therefore aerator logical ON corresponds to IN7 de-energised. This is the single place the NC fail-safe is implemented and the reason the snapshot can report aerator.on=true while the relay is off.")
bullet("Expander fault (SAFE-07): if any I²C read/write fails or the read-back mismatches, ExpanderHealth sets fault=true → IO_EXPANDER_FAULT. Outputs.apply() then forces direct outputs LOW and makes a best-effort write of 0 to the MCP latches (de-energising K6/K7 as soon as the bus answers); it keeps retrying init every 5 s and clears the fault only after 3 consecutive good GPIOB reads, with latches written LOW first.")
bullet("Watchdog (SAFE-14): machine.WDT(30 s) is created in HardwareHAL and fed only by ControlLoop.step() after a full healthy cycle. A hung loop resets the ESP32; boot always restores MANUAL and safe outputs.")
bullet("E-stop and load bus: the first NC contact is in series with the +12 V feed to K1–K6 loads (rated 5 A bus fuse F2 after E-stop, branch fuses F3–F7/F9). The aerator is fed from F8 always-hot through the K7 NC contact. The 5 V buck powers relay coils and (via service jumper JP1) the ESP32 5 V pin; open JP1 before connecting USB. Star ground at PSU negative. Never connect mains inside the enclosure; use a certified 12 V SELV adapter.")

h2("6.3 Actuator default logic and limits")
table(["Actuator", "AUTO mode", "MANUAL mode", "MAINTENANCE mode", "Hard limits & safety"], [
    ("Irrigation Z1–Z4", "Rule: start if enabled, sensor valid, pct ≤ on_below (35 %), cooldown 300 s elapsed, runtime today < 360 s; stop at pct ≥ off_above (55 %), max_run 8 s, sensor invalid or hard block", "Timed manual runs only (command/CLI 5–60 s; CLI allows 1 s for quick bench tests); auto rules do not start", "All irrigation stopped on entry; new runs rejected MODE_NOT_ALLOWED", "SAFE-10 clamp, SAFE-11 cooldown + daily cap, SAFE-01 low water, SAFE-03 E-stop, SAFE-07 expander fault"),
    ("Mist maker", "Rule: RH ≤ 55 % start; RH ≥ 65 % stop; max 30 s; cooldown 60 s; daily cap 1200 s", "Timed manual run 5–30 s (CLI 1–30 s); rejected if DHT invalid/blocked", "Stopped on entry; runs rejected", "SAFE-08 DHT invalid → off, E-stop, expander fault, max run clamp"),
    ("Return pump", "ON unless blocked", "ON unless blocked (mode change to MANUAL does not stop it)", "ON unless explicitly paused (model only, 60–600 s) or blocked; pause auto-resumes", "SAFE-02 SUMP_LOW, SAFE-03 E-stop, SAFE-07 expander fault, SAFE-15 pause only in maintenance + model"),
    ("Aerator", "ON (relay de-energised)", "ON", "ON unless explicitly paused in model mode 60–600 s; auto-resumes on expiry/mode exit/E-stop/expander fault", "SAFE-04 / SAFE-05: on=false only while paused in MAINTENANCE + model with remaining_s > 0"),
], widths=[2.2, 4.2, 3.8, 3.4, 3.2], font_size=8.0)

# ===========================================================================
# 7. SAFETY MODEL
# ===========================================================================
h1("7. Safety Model")
h2("7.1 Hard safety requirements and where they are enforced in code")
table(["Rule", "Requirement (condensed)", "Firmware enforcement"], [
    ("SAFE-01", "Low rain water blocks all irrigation; running irrigation stops within one cycle; new commands rejected LOW_RAIN_WATER", "DebouncedLevel(3 s/5 s) in SensorHub; compute_blocks → apply_hard_blocks; CommandProcessor/CLI reject with LOW_RAIN_WATER"),
    ("SAFE-02", "Sump low blocks return pump and stops it within one cycle", "DebouncedLevel on GPB0 bit 0; blocks.return_pump = SUMP_LOW; update_aquaponics stops pump and cancels pause"),
    ("SAFE-03", "E-stop cuts pump/mist/return power in hardware (NC1); edge detects via NC2 on GPB1 and blocks commands E_STOP_ENGAGED", "Hardware wiring + DebouncedLevel(200 ms) + compute_blocks + alarm E_STOP_ENGAGED"),
    ("SAFE-04", "Aerator fail-safe ON via K7 NC; only energise to pause, only in MAINTENANCE + model, 60–600 s, auto-resume on expiry/mode exit/E-stop/expander fault/reboot", "Outputs.apply drives K7 from aerator.paused; update_aquaponics/apply_hard_blocks/modes clear pause; boot starts MANUAL with paused=false"),
    ("SAFE-05", "Aeration pause not possible from ordinary manual-run path or stale/replayed command", "Command contract only accepts pause_aerator in MAINTENANCE; TTL + cmd_id dedupe in CommandProcessor; CLI checks the same mode/model/duration rules"),
    ("SAFE-06", "All relay inputs pulled inactive at reset/power-up; firmware asserts outputs LOW before enabling", "10 kΩ hardware pull-downs; boot.py/main.py safe_boot_direct_pins(); Outputs pins initialised value=0; MCP OLAT=0 before IODIR"),
    ("SAFE-07", "Any I²C/MCP fault blocks irrigation, mist, return pump, spare; aerator stays ON via hardware; report IO_EXPANDER_FAULT", "ExpanderHealth.poll/mark_fault; Outputs.apply fault branch; SensorHub marks sump/estop invalid; compute_blocks priority 1"),
    ("SAFE-08", "DHT invalid → mist off immediately; mist automation stays disabled until valid", "SensorHub._read_air marks air invalid; blocks.mist = DHT_INVALID; apply_hard_blocks stops mist; CommandProcessor rejects"),
    ("SAFE-09", "Soil sensor invalid → no automatic watering for that zone; manual watering still allowed if no other block", "run_irrigation_auto skips/stops invalid zones; start_zone_manual ignores SENSOR_INVALID; blocked_by shows SENSOR_INVALID"),
    ("SAFE-10", "Auto run clamped to max_run_s (8 s), manual to 60 s; no path can latch a pump on", "stop_at_s set at start; run_irrigation_auto/run_mist_auto stop at max_run_s; complete_timed_runs stops manual runs; CommandProcessor duration validation"),
    ("SAFE-11", "Auto irrigation start needs soak cooldown (300 s) elapsed and daily runtime below cap (360 s)", "last_stop_s cooldown check and today_runtime_s cap in run_irrigation_auto; counters.update_counters"),
    ("SAFE-12", "Commands expire (30 s TTL); unsynced clock rejects commands with CLOCK_UNSYNCED; duplicate cmd_id not re-executed", "CommandProcessor.handle order: schema → clock → expiry (parse_iso_utc) → dedupe cache (last 32) → rules/blocks"),
    ("SAFE-13", "No automatic or remote path connects rain cistern to fish tank", "No such command/target exists; product/plumbing rule"),
    ("SAFE-14", "Watchdog resets a hung controller; boot outputs safe, aerator on, mode MANUAL; no auto/manual pump until loop healthy", "WDT(30 s) fed only in ControlLoop.step; new_state() boot MANUAL; ControlLoop handles everything after safe boot"),
    ("SAFE-15", "Return-pump pause only in MAINTENANCE + livestock_mode=model, max 600 s, auto-resume; rejected when live", "CommandProcessor pause_return_pump checks; update_aquaponics auto-resumes; CLI mirrors checks"),
], widths=[1.6, 6.4, 8.8], font_size=8.0)

h2("7.2 Block priority (doc 05 §4.3)")
code("""
1. IO_EXPANDER_FAULT          (everything blocked: irrigation, mist, return pump, spare; aerator ON)
2. E_STOP_ENGAGED             (same targets; E-stop invalid counts as engaged)
3. LOW_RAIN_WATER             (irrigation only)   / SUMP_LOW (return pump only)
4. SENSOR_INVALID             (automatic irrigation for that zone only; manual still allowed)
   DHT_INVALID                (mist only)
5. DAILY_LIMIT
6. COOLDOWN                   (reported when the zone/mist is dry/humid enough but waiting)
""")
p("compute_blocks() in domain/safety.py implements priorities 1–3 and DHT_INVALID; priorities 4–6 for irrigation/mist are "
  "computed per actuator in rules.update_blocked_by(). Invariant enforced by tests and telemetry: an actuator that is ON "
  "always has source in {auto, manual/maintenance} and blocked_by = null; blocked_by != null implies off.")

h2("7.3 Alarm catalog (domain/alarms.py AlarmManager)")
table(["Alarm code", "Severity", "Raised when", "Cleared when", "Blocks"], [
    ("LOW_RAIN_WATER", "critical", "Debounced rain float low (3 s)", "Float OK for 5 s stable", "All irrigation auto + manual"),
    ("SUMP_LOW", "critical", "Debounced sump float low (3 s)", "Float OK for 5 s stable", "Return pump"),
    ("E_STOP_ENGAGED", "critical", "Debounced GPB1 high/unknown (200 ms)", "GPB1 low for 200 ms", "Irrigation, mist, return pump, spare"),
    ("IO_EXPANDER_FAULT", "critical", "I²C/MCP read or write error / read-back mismatch", "3 consecutive OK GPIOB reads after re-init", "All actuation except aerator fail-safe ON"),
    ("DHT_FAULT", "warning", "3 consecutive failed/invalid DHT11 reads", "3 consecutive valid reads", "Mist auto + manual (DHT_INVALID)"),
    ("SOIL_SENSOR_FAULT", "warning", "Any soil zone invalid ≥ 30 s", "All zones valid for 10 s", "Auto irrigation for invalid zone(s)"),
    ("TANK_TEMP_HIGH", "warning", "Water temp > max_c for 10 s", "Temp < max_c − 0.5 °C for 10 s", "None (muted while sensor invalid)"),
    ("TANK_TEMP_LOW", "warning", "Water temp < min_c for 10 s", "Temp > min_c + 0.5 °C for 10 s", "None (muted while sensor invalid)"),
    ("TANK_TEMP_SENSOR_FAULT", "warning", "2 consecutive failed/invalid DS18B20 reads", "3 consecutive valid reads", "None (tank temp warnings muted)"),
    ("CLOCK_UNSYNCED", "warning", "Network enabled and clock not synced > 30 s after boot", "SNTP synced", "Remote commands rejected CLOCK_UNSYNCED"),
], widths=[3.2, 1.5, 4.2, 3.8, 4.1], font_size=8.0)

# ===========================================================================
# 8. FIRMWARE ARCHITECTURE
# ===========================================================================
h1("8. Firmware Architecture")
h2("8.1 Layering and why it is built this way")
table(["Layer", "Location", "Contains", "Why separated"], [
    ("Pure logic (domain)", "agrisync/domain/, agrisync/clock.py, config.py, telemetry.py, crc.py", "State containers, safety blocks, AUTO rules, mode transitions, command validation, counters, alarms, snapshot builder, config validation", "No hardware imports → runs byte-for-byte on CPython and MicroPython; 112 pytest tests exercise every safety rule and scenario without a board"),
    ("Services", "agrisync/services/", "SensorHub (scheduling/debounce), ControlLoop (cycle order), SerialCLI (bench interface), Network (optional Wi-Fi/SNTP)", "Coordinates domain + HAL; duck-typed HAL injection lets ControlLoop run in CPython tests with FakeHal"),
    ("HAL (hardware)", "agrisync/hal/", "Pin constants, MCP23017 driver, relay output mapping, ADC, DHT11, DS18B20, debouncer, HardwareHAL", "Only these files import `machine`, `dht`, `esp32`; hardware bugs stay isolated from tested logic"),
    ("Store", "agrisync/store/nvs.py", "JSON blobs in ESP32 NVS (counters, calibration)", "Persists across power loss; fails soft to defaults"),
    ("Entry points", "firmware/boot.py, firmware/main.py", "Early safe pins; boot sequence; asyncio tasks; watchdog; safe shutdown handler", "Boot.py runs on every reset before imports; main.py wires everything together"),
], widths=[2.6, 3.8, 5.0, 5.4], font_size=8.0)

h2("8.2 Control loop order (ControlLoop.step, every 100 ms)")
code("""
step(now_ms):
  1. network.poll(now_ms)                   # optional Wi-Fi + SNTP (no blocking)
  2. hub.poll(now_ms)                       # fast: expander health, E-stop, sump, rain, IR
                                            # due: soil zone (500 ms), DHT11 (2 s), DS18B20 state machine
  3. expander_ok = hub.expander_ok
  4. blocks = safety.compute_blocks(state, expander_ok)
  5. rules.apply_hard_blocks(state, blocks, now_s)      # stop blocked actuators, cancel pauses
  6. rules.complete_timed_runs(state, now_s)            # stop manual runs at stop_at_s
  7. if mode == AUTO: rules.run_irrigation_auto(...); rules.run_mist_auto(...)
  8. rules.update_aquaponics(state, cfg, now_s, blocks) # return pump default ON, aerator pause timers
  9. rules.update_blocked_by(state, cfg, now_s, blocks) # per-actuator blocked_by for telemetry
 10. hal.apply_outputs(state, active_high, expander_ok) # direct GPIO + MCP latches; fault → safe levels
 11. alarms.update(...) + drain events → EVENT lines     # raise/clear with hysteresis
 12. drain IR events → EVENT ir.detected lines
 13. counters.update_counters(state, dt, day)            # daily runtime, rollover at local midnight
 14. transition signature changed? → STATE line + immediate telemetry + persist counters
 15. telemetry every sampling.state_publish_s (5 s) → pretty_status lines
 16. persist counters to NVS at most every 60 s
 17. hal.feed_watchdog()                   # only after a full healthy cycle
""")
p("Wall-clock time comes from Clock: monotonic seconds for all durations/timeouts, UTC epoch only after SNTP "
  "(or a test injection). Without Wi-Fi the clock stays unsynced: day=null, ts_utc=null, schedules/remote commands are "
  "rejected with CLOCK_UNSYNCED, and runtime counters still accumulate (boot-relative) until the first sync.")

h2("8.3 Boot sequence (firmware/main.py boot() + boot.py)")
numbered("boot.py (and the first lines of main.py) import hal.board and drive GPIO 16, 17, 18, 19, 23 LOW. The MCP pins are still inputs held LOW by 10 kΩ pull-downs, so K7 is de-energised and the aerator runs through the NC contact.")
numbered("main.py loads /config/defaults.json, validates it against the doc 05 bounds (validate_config). Invalid/missing config aborts to a safe stop.")
numbered("Store() opens NVS namespace 'agrisync' via esp32.NVS; saved soil calibration overrides are validated and applied; saved counters are restored.")
numbered("new_state() starts in MANUAL with fail-safe sensor defaults (rain low, estop engaged, sump/estop invalid).")
numbered("HardwareHAL(enable_watchdog=True) starts the 30 s watchdog, configures I²C0 (SDA21/SCL22, 100 kHz), creates MCP23017 + ExpanderHealth, Outputs, ADC channels, DHT11, DS18B20, rain and IR pins.")
numbered("Clock is wrapped around HalClock.now_s; AlarmManager, SensorHub (primes all debouncers with live raw readings), Network (optional Wi-Fi) and ControlLoop are created.")
numbered("Two asyncio tasks start: control_task (calls loop.step every 100 ms, catches exceptions and forces direct outputs LOW on any loop error) and cli_task (polls USB stdin for serial CLI lines every 50 ms).")
numbered("On KeyboardInterrupt/Ctrl-C the finally block forces direct pins LOW and writes 0 to the MCP latches before returning to the REPL.")

# ===========================================================================
# 9. MODULE & FUNCTION REFERENCE
# ===========================================================================
h1("9. Module & Function Reference (How and Why Each Piece Is Used)")
p("This section walks through every file in firmware/agrisync plus boot.py and main.py. Function names match the source. "
  "The 'why' column explains the design reason, not just the mechanics.")

h2("9.1 agrisync/__init__.py")
p("Constants shared across modules: FW_VERSION='h0-0.1.0', HARDWARE_REV='B', DEVICE_ID='fl-esp32-001'. Kept here so telemetry, "
  "the command processor and boot log all report the same values.")

h2("9.2 agrisync/clock.py — time without datetime")
table(["Function / class", "What it does", "Why it exists / how it is used"], [
    ("days_from_civil(y, m, d), civil_from_days(z)", "Convert a date to days since 1970-01-01 and back (Hinnant's algorithm)", "MicroPython has no datetime.strptime; gives exact UTC conversion and local day keys in a few lines, testable on CPython"),
    ("parse_iso_utc(text)", "Parse 'YYYY-MM-DDTHH:MM:SSZ' (optional .fff, +00:00) to epoch seconds; returns None on anything malformed", "Command TTL check compares expires_at with now; strict parsing rejects malformed commands (INVALID_COMMAND)"),
    ("format_iso_utc(epoch)", "Format epoch seconds to 'YYYY-MM-DDTHH:MM:SSZ' or None", "state.ts_utc / event timestamps in the snapshot contract; None when clock unsynced"),
    ("format_day(epoch, tz_offset_s)", "Local 'YYYY-MM-DD' at a fixed UTC offset", "day key for daily runtime counters and midnight rollover"),
    ("tz_offset_s(timezone_name)", "Fixed offset lookup (Asia/Kolkata = 19800, UTC = 0, fallback IST)", "H0 uses fixed India time; avoids shipping a tz database on the microcontroller"),
    ("Clock(mono_s_fn)", "Wraps a monotonic-seconds source; holds synced flag and base epoch", "Injected into ControlLoop/SensorHub; tests use a mutable fake time instead of machine ticks"),
    ("Clock.sync_to_epoch(epoch_s)", "Anchor wall time if epoch ≥ 2025-01-01; records current monotonic time", "SNTP result / test injection; implausible times are rejected so TLS and day keys never use 1970"),
    ("Clock.now_utc_s()", "None if unsynced, else base epoch + monotonic elapsed", "Command expiry and ts_utc; returning None makes the unsynced case explicit"),
    ("Clock.day(timezone)", "Local day string or None", "Counters and telemetry day field"),
    ("Clock.sync_sntp()", "Calls ntptime.settime() + time.time() on the ESP32 and syncs; returns False on CPython/offline", "Optional Wi-Fi time sync; failures leave clock_synced=false rather than blocking"),
], widths=[4.4, 5.8, 6.6], font_size=8.0)

h2("9.3 agrisync/config.py — configuration contract")
table(["Function / class", "What it does", "Why"], [
    ("load_json_file(path)", "Open + json.load a file", "Loads config/defaults.json on the device or in tests"),
    ("validate_config(cfg)", "Checks schema, version, hash format, all bounds from doc 05 §6.2 (hysteresis ≥10/≥5 points, run/cooldown/daily ranges, calibration 0–4095 and |dry−wet| ≥ 300, fixed manual_max 60 / TTL 30 / debounce constants, stock+spare pause 60–600, tank band, sampling periods, driver.active_high bool). Returns (ok, 'CONFIG_INVALID'|'CONFIG_OUT_OF_RANGE')", "Prevents a bad config payload (future MQTT config channel or edited defaults.json) from entering the controller; rejects keep previous valid config"),
    ("apply_calibration_overrides(cfg, overrides)", "Applies {'1': [dry, wet], ...} to zone calibrations only if calibration_valid()", "Lets the operator save per-probe calibration in NVS via CLI `cal` without changing config version/hash; bad values ignored"),
    ("copy_config(cfg)", "Deep copy through JSON", "Tests and future config application work on a copy before committing"),
], widths=[4.4, 5.8, 6.6], font_size=8.0)

h2("9.4 agrisync/crc.py & agrisync/telemetry.py")
table(["Function / class", "What it does", "Why"], [
    ("crc8(data)", "Dallas/Maxim CRC8 (reflected 0x8C)", "Verifies DS18B20 scratchpad bytes; pure Python so tested on CPython (datasheet 85 °C example → 0x1C)"),
    ("build_snapshot(state, cfg, ctx)", "Builds the exact schema-1 state payload of doc 05 §4.1: identifiers, boot_id/seq, ts_utc/uptime/clock_synced/day, mode, livestock_mode, config version/hash, Wi-Fi RSSI, sensors (soil/air/tank/rain/sump/estop/ir), actuators (irrigation×4, mist, return_pump, aerator), sorted alarms", "Single source of truth for the MQTT state topic (next phase) and for tests that assert contract invariants (on⇒source≠off, on⇒no block, aerator off only when paused in maintenance/model, low water ⇒ all irrigation off & blocked)"),
    ("pretty_status(state, uptime_s, clock_synced, expander_ok, day)", "Formats the compact multi-line human status printed over USB", "Immediate visibility during bench bring-up without any app or broker"),
], widths=[4.4, 5.8, 6.6], font_size=8.0)

h2("9.5 agrisync/domain/model.py — state containers")
table(["Function", "What it does", "Why"], [
    ("new_zone(zone_no)", "Dict for one irrigation zone: on, source, remaining_s, today_runtime_s, blocked_by, started_s, stop_at_s, last_stop_s, mirror of sensor raw/pct/valid", "Plain mutable state shared by rules, telemetry and tests; timestamps are monotonic seconds"),
    ("new_state()", "Full controller state: mode 'MANUAL', prev_mode, day, 4 zones, mist, return_pump, aerator, sensors dict with fail-safe initial values, alarms set, extra runtimes", "One object graph passed to every domain function; initial values are intentionally conservative (rain low, estop engaged, sump/estop invalid) so nothing can run before real readings arrive"),
    ("sync_zone_sensors(state)", "Copies latest state['sensors']['soil'] records onto the zone dicts", "Keeps rule code simple while telemetry keeps the contract sensor array separate"),
], widths=[4.4, 5.8, 6.6], font_size=8.0)

h2("9.6 agrisync/domain/safety.py — validity and hard blocks")
table(["Function", "What it does", "Why"], [
    ("clamp(value, lo, hi)", "Bounds a number", "Soil percent clamping"),
    ("calibration_valid(dry_raw, wet_raw)", "True if both ints 0–4095 and |dry−wet| ≥ 300", "Rejects placeholder/inverted calibration before computing percentages (UT-01)"),
    ("soil_eval(raw, dry_raw, wet_raw)", "Returns (pct 0–100 rounded 1 decimal, valid). Invalid if raw not int, raw outside 500–4000, or calibration invalid; formula works for either polarity", "Converts ADC counts to relative moisture and blocks auto-watering on unplugged/shorted probes"),
    ("estop_blocked(state)", "True if estop.engaged or not estop.valid", "Convenience predicate for safety checks/tests"),
    ("compute_blocks(state, expander_ok)", "Returns {'irrigation','mist','return_pump','spare'} → highest-priority block code or None: expander fault > estop (engaged or invalid) > LOW_RAIN_WATER / SUMP_LOW, DHT_INVALID for mist", "The hard interlock layer: recomputed every cycle before any rule or command; priority order matches doc 05 §4.3"),
], widths=[4.4, 5.8, 6.6], font_size=8.0)

h2("9.7 agrisync/domain/rules.py — automatic and manual control")
table(["Function", "What it does", "Why"], [
    ("_stop_zone / stop_zone / _stop_mist / stop_mist", "Turn an actuator off, clear timers, record last_stop_s", "last_stop_s starts the soak cooldown from ANY stop (auto, manual, or safety) so manual runs cannot cause immediate auto re-trigger"),
    ("stop_all_irrigation(state, now_s)", "Stops all 4 zones and mist", "Used by stop_irrigation, entry into MANUAL/MAINTENANCE; never touches return pump or aerator"),
    ("apply_hard_blocks(state, blocks, now_s)", "Stops irrigation/mist if blocked or DHT invalid; cancels return-pump pause on block/mode exit and aerator pause on E-stop/expander fault/mode exit", "Hard overrides run before any mode rule; cancelling pauses ensures the aerator returns ON immediately"),
    ("complete_timed_runs(state, now_s)", "Stops manual zone/mist runs when now ≥ stop_at_s", "Guarantees every manual command self-expires (SAFE-10) even if no stop message arrives"),
    ("start_zone_manual(state, zone, duration, now_s, blocks)", "Validates mode (not MAINTENANCE), not already running, not hard-blocked; sets source='manual', started_s, stop_at_s, remaining_s", "Shared by the command processor and serial CLI; returns (ok, reason_code) for acks/telemetry. Sensor invalid does not block manual (SAFE-09)"),
    ("start_mist_manual(state, duration, now_s, blocks)", "Same for mist, blocked by blocks.mist (including DHT_INVALID)", "Mist manual runs are 5–30 s (command contract) and blocked whenever DHT is invalid"),
    ("run_irrigation_auto(state, cfg, now_s, blocks)", "Per zone in AUTO: stops auto run when elapsed ≥ max_run_s, pct ≥ off_above_pct or sensor invalid; starts when enabled, valid, pct ≤ on_below_pct, cooldown elapsed, daily runtime < cap, not blocked; updates remaining_s", "Implements hysteresis, max run, 300 s soak, daily cap (SAFE-10/11) and invalid-sensor stop in one place; manual runs are left to complete_timed_runs"),
    ("run_mist_auto(state, cfg, now_s, blocks)", "AUTO mist: stop at RH ≥ off_above_rh, max_run_s or invalid; start at RH ≤ on_below_rh with cooldown, daily cap, not blocked", "Same structure as irrigation for predictable behaviour and tests"),
    ("update_aquaponics(state, cfg, now_s, blocks)", "Return pump: expired/invalid pause cleared; blocked → off with reason; paused → off source maintenance remaining; else ON (source maintenance in maintenance, auto otherwise). Aerator: pause cleared on expiry, mode exit, non-model, E-stop/expander fault; paused → on=false; else on=true", "Keeps life-support defaults safe: return pump defaults ON, aerator logically ON unless a valid bounded pause exists (SAFE-04)"),
    ("update_blocked_by(state, cfg, now_s, blocks)", "For off actuators computes the reported block reason in priority order (hard block > SENSOR_INVALID > DAILY_LIMIT > COOLDOWN; mist similar with DHT_INVALID); clears remaining_s when off; sets blocked_by=None for running actuators", "Maintains the snapshot invariants the app relies on and makes waiting reasons visible to the operator"),
], widths=[4.4, 5.8, 6.6], font_size=8.0)

h2("9.8 agrisync/domain/modes.py — system modes")
table(["Function", "What it does", "Why"], [
    ("set_mode(state, new_mode, now_s, clock_synced=True, allow_bench=False)", "Rejects invalid mode; same mode is an idempotent OK; leaving MAINTENANCE directly is rejected MODE_NOT_ALLOWED. AUTO requires synced clock unless allow_bench. AUTO→MANUAL stops auto-sourced irrigation/mist only. AUTO/MANUAL→MAINTENANCE remembers prev_mode and stops ALL irrigation + mist", "Encodes doc 05 §7.2 mode semantics; the allow_bench flag exists only for the wired serial service CLI (remote CommandProcessor always passes synced=False/True truthfully)"),
    ("enter_maintenance(state, now_s)", "Calls set_mode MAINTENANCE; rejects if already in MAINTENANCE", "Command/CLI entry point; return pump and aerator keep running until explicitly paused"),
    ("exit_maintenance(state, now_s)", "Clears all pauses, restores prev_mode (or MANUAL), rejects if not in MAINTENANCE", "Guarantees aerator/return pump resume and previous automation is restored"),
], widths=[4.4, 5.8, 6.6], font_size=8.0)

h2("9.9 agrisync/domain/commands.py — remote command contract")
table(["Function / class", "What it does", "Why"], [
    ("parse_target(target)", "Maps 'irrigation.zone.1..4', 'mist', 'aerator', 'return_pump' to tuples or None", "Single place target strings from MQTT are validated"),
    ("CommandProcessor(device_id)", "Validation pipeline: parse envelope → schema/type/device_id → clock synced (CLOCK_UNSYNCED, not cached) → expires_at parse + expiry (COMMAND_EXPIRED, not cached) → cmd_id dedupe (last 32 stored acks re-sent) → params/target/duration/mode/block validation → ack accepted/completed or rejected(reason)", "Implements doc 05 §7 and SAFE-12: stale or replayed commands can never actuate; exact reason codes let the app explain failures"),
    ("CommandProcessor.handle(...)", "Dispatches set_mode, run_actuator (zone 5–60 s, mist 5–30 s, not MAINTENANCE, not blocked, not ALREADY_RUNNING), stop_actuator (always succeeds, idempotent), stop_irrigation (all zones + mist only), enter/exit_maintenance, pause_aerator / pause_return_pump (MAINTENANCE + model + 60–600 s + not already paused + block checks)", "The complete H0 command table; short commands ack accepted+completed, run_actuator acks accepted and the control loop stops it at duration (completion ack is added when MQTT is wired)"),
    ("_ack / _reject / _done / _remember", "Build schema-1 ack dicts; reject with or without remembering; remember accepted/completed acks in a bounded ordered cache", "Keeps ack format uniform and the dedupe cache bounded in RAM"),
], widths=[4.4, 5.8, 6.6], font_size=8.0)

h2("9.10 agrisync/domain/counters.py & alarms.py")
table(["Function / class", "What it does", "Why"], [
    ("update_counters(state, dt, day)", "Rolls runtimes to 0 when the local day changes; adds dt to each ON zone, mist, return pump, aerator", "Daily caps (360 s zone, 1200 s mist) rely on these counters; also evidence for the water trial"),
    ("reset_day_totals(state)", "Zero all runtimes and day", "Helper for tests/future manual reset"),
    ("counters_to_store(state) / counters_from_store(state, data)", "Serialize/restore day + runtimes as a small JSON dict", "Persisted in NVS ≤ every 60 s and on transitions, restored at boot so power loss does not erase daily runtime"),
    ("AlarmManager()", "Holds active set, event queue, threshold timers and consecutive-failure counters", "Central alarm state machine driving state.alarms and EVENT lines (and later MQTT events)"),
    ("AlarmManager.note_dht(ok) / note_tank(ok)", "Consecutive counters: DHT fault after 3 fails, clear after 3 OK; tank sensor fault after 2 fails, clear after 3 OK", "Hysteresis prevents alarm chatter from a noisy sensor; called by SensorHub at each reading"),
    ("AlarmManager.update(now_s, conds)", "Direct mirror for expander/rain/sump/E-stop/clock alarms (None=unknown holds state); soil alarm opens when any zone invalid ≥30 s and clears when all valid 10 s; tank high/low open after 10 s and clear after 10 s with 0.5 °C hysteresis; temp alarms muted when invalid", "Encodes doc 05 §11 timing; pure function of conditions + time so it is fully tested with simulated time"),
    ("_raise / _clear / drain_events", "Idempotent state changes that append {'type': 'alarm.raised'|'alarm.cleared', 'code', 'severity'} events", "ControlLoop prints/logs them and will publish them on the MQTT events topic"),
], widths=[4.4, 5.8, 6.6], font_size=8.0)

h2("9.11 agrisync/services/sensors.py — SensorHub")
table(["Method / attribute", "What it does", "Why"], [
    ("SensorHub.__init__(hal, state, cfg, alarm_mgr, now_ms)", "Reads expander once, primes rain/sump/E-stop/IR debouncers with the live raw state, sets up sampling timers", "Priming is a safety decision: a low tank or engaged E-stop at boot blocks immediately instead of waiting 3 s. Unknown expander inputs start invalid/engaged"),
    ("drain_ir_events()", "Returns and clears queued IR detection events", "Decouples IR debouncing from logging/telemetry"),
    ("_read_fast(now_ms)", "Every tick: polls expander health + GPIOB; if healthy updates E-stop (200 ms) and sump (3 s/5 s) debouncers; if faulty marks estop engaged/invalid and sump invalid; reads rain float through its debouncer; reads IR pins through 100 ms debouncers and queues rising-edge events (rate_limited flag if <10 s since last)", "Fast inputs must react within one 100 ms cycle after debounce; flags/validity reflect whether the expander could actually be read"),
    ("_read_soil_zone()", "Reads next zone round-robin via hal.read_soil_zone; applies cfg calibration through safety.soil_eval; stores record and syncs zone mirrors", "Spreading 4 zones over 500 ms ticks keeps each control cycle short (~30 ms blocking worst case) while each probe is still sampled every 2 s"),
    ("_read_air()", "Reads DHT11 via hal.read_dht(); validates ranges; stores temp/rh or nulls; calls alarms.note_dht(valid)", "One place defines air validity; DHT_FAULT hysteresis tied to actual readings"),
    ("_poll_tank(now_ms)", "State machine: every ~5.8 s start conversion; 800 ms later read scratchpad; validate −5…50 °C; apply offset_c; store temp or invalid; alarms.note_tank(ok). No sensor/start failure counts as a failed reading", "Non-blocking 750 ms conversion keeps the 100 ms control loop responsive"),
    ("poll(now_ms)", "Calls _read_fast, then soil when due (500 ms), DHT when due (2 s), and _poll_tank; returns expander_ok", "Single scheduler entry used by ControlLoop.step"),
], widths=[4.4, 5.8, 6.6], font_size=8.0)

h2("9.12 agrisync/services/control.py — ControlLoop")
table(["Method / attribute", "What it does", "Why"], [
    ("ControlLoop.__init__(...)", "Stores cfg/state/hal/hub/clock/alarms/optional store/network, creates CommandProcessor, telemetry timer, persistence timer, emit callback", "Everything is injected → CPython integration tests construct it with FakeHal and a fake clock (see tests/test_control_loop.py)"),
    ("step(now_ms)", "Runs the 17-step control cycle described in §8.2; counts dt clamped 0–5 s; detects state-signature changes to print STATE lines, emit immediate telemetry and persist counters; feeds watchdog at the end", "The single authoritative periodic loop; ordering guarantees safety-before-rules; watchdog fed only after a complete healthy cycle"),
    ("_update_alarms(now_s, expander_ok)", "Builds the conds dict from sensor state and config (E-stop/sump unknown → None to hold alarm state; CLOCK_UNSYNCED only if network enabled), calls AlarmManager.update, emits EVENT alarm.* lines", "Alarm decisions stay in the pure AlarmManager; the service just supplies current conditions"),
    ("_log_transitions(now_s)", "Prints a STATE line summarising mode and all actuator states when the signature changes", "Makes bench logs easy to read and gives evidence of actuator history"),
    ("snapshot()", "Increments seq, gathers clock/uptime/UTC/day and calls telemetry.build_snapshot()", "Produces the schema-1 state JSON on demand (serial `json`, future MQTT publish + retained-state change detection)"),
    ("_emit_telemetry / _maybe_telemetry", "Prints pretty_status every cfg.sampling.state_publish_s (5 s) and on important changes", "Live serial feedback for bring-up"),
    ("_maybe_persist(now_s, force=False)", "Writes counters JSON to NVS at most every 60 s, or immediately on transitions/mode changes", "Bounded flash wear (SAFE/risk table) while keeping runtime accounting within 60 s of power loss"),
    ("handle_command(cmd)", "Passes a remote cmd dict to CommandProcessor with the current clock and blocks", "Integration seam for the future MQTT service"),
], widths=[4.4, 5.8, 6.6], font_size=8.0)

h2("9.13 agrisync/services/serial_cli.py — wired service CLI")
p("SerialCLI.handle_line(line, now_ms) is pure (takes text + time, returns reply text) so it is unit-tested on CPython and reused "
  "verbatim on the ESP32. It is a local service interface for bench work, not the remote MQTT command path: it calls domain functions "
  "directly, allows `mode auto` while the clock is unsynced (prints a bench warning), and allows 1 s minimum manual runs for quick tests.")
table(["Command", "Implementation / why"], [
    ("help / status / json", "Prints HELP, pretty_status, or json.dumps(loop.snapshot()) — inspect everything without a broker"),
    ("mode auto|manual", "modes.set_mode(..., allow_bench=True); AUTO stays blocked in the remote contract until SNTP sync"),
    ("maint / exit-maint", "modes.enter_maintenance / exit_maintenance; stops irrigation + mist, clears pauses on exit"),
    ("run <target> <sec>", "_parse_target accepts z1..z4, zone1..zone4, 1..4, mist; zone 1–60 s (DURATION_EXCEEDS_LIMIT above 60), mist 1–30 s; calls start_zone_manual/start_mist_manual with current blocks — same rejection reasons as auto"),
    ("stop <target>|all", "rules.stop_zone / stop_mist / stop_all_irrigation; idempotent; never touches return pump/aerator"),
    ("pause aerator|return <sec>", "Validates 60–600 s, MAINTENANCE, livestock_mode=model, not already paused, not blocked; sets pause_until_s then rules.update_aquaponics() so state updates immediately"),
    ("cal [zone dry wet]", "Shows calibration or validates/saves an override (calibration_valid) into cfg and NVS key 'cal'; restored at boot"),
], widths=[4.0, 12.6], font_size=8.0)

h2("9.14 agrisync/services/net.py — optional Wi-Fi + SNTP")
p("Network inspects secrets.py for WIFI_SSID/WIFI_PASSWORD. If present, start() activates station mode; poll(now_ms) (called at the top "
  "of ControlLoop.step) connects/reconnects every 10 s and calls clock.sync_sntp() when connected and unsynced; rssi() feeds "
  "state.wifi.rssi_dbm. If secrets.py is absent the network is disabled, the controller stays offline and CLOCK_UNSYNCED is not raised. "
  "MQTT/TLS is intentionally not in this module yet: it needs broker credentials and a CA certificate, and will be added as an "
  "asyncio task using the same snapshot()/handle_command() seams without blocking the control loop.")

h2("9.15 agrisync/hal/ — hardware abstraction layer")
table(["Module / symbol", "What it does", "Why / notes"], [
    ("board.py constants", "PIN_SOIL, PIN_DHT, PIN_TANK, PIN_IR, PIN_RAIN, PIN_SDA/SCL, MCP_ADDR=0x20, PIN_PUMP, PIN_MIST", "Single source for the Rev B pin map; changing wiring means changing only this file"),
    ("board.py HalClock", "now_ms() accumulates ticks_diff() deltas so it never wraps; now_s() = ms/1000", "MicroPython ticks_ms wraps; accrued monotonic time keeps all timers correct over long soaks"),
    ("board.py safe_boot_direct_pins()", "Configures GPIO 16–19 and 23 as outputs LOW", "SAFE-06 belt-and-braces; called from boot.py before main imports and again at top of main.py"),
    ("board.py make_watchdog(timeout_ms)", "Returns machine.WDT(timeout) or None", "30 s watchdog (SAFE-14)"),
    ("mcp23017.py MCP23017", "probe() (I²C scan for 0x20); init() (IOCON, OLAT=0, IODIRA=0xF0, IODIRB=0xFF, GPPUB=0x03, read-back verify); write_outputs(v) writes OLATA and verifies read-back; read_gpiob() reads 0x13", "Register-level driver avoids external library dependencies; ordered init prevents glitches; read-back detects a wedged bus"),
    ("mcp23017.py ExpanderHealth", "poll(now_ms) returns GPIOB or None; fault=true on any error; retries init every 5 s; clears fault after 3 consecutive good reads; mark_fault() called by Outputs on write failure", "Implements SAFE-07 with recovery hysteresis so a flaky bus cannot rapidly flap actuators"),
    ("outputs.py Outputs", "level(energise, active_high) maps logical relay request to electrical level; direct_low() forces K1–K5 off; apply(state, active_high, expander_ok) writes direct pins when changed and MCP latches when changed; on expander_ok=false forces direct pins low and best-effort writes 0 to MCP", "Only place electrical polarity and K7 inversion live; write-on-change minimises I²C trafic; fault branch implements fail-safe states"),
    ("adc.py SoilADC", "__init__ creates 4 ADC channels with 11 dB attenuation / 12-bit; read_zone(i) discards one read, samples 7 values 4 ms apart, returns median", "Median-of-7 rejects spikes from relay switching; ADC1 avoids Wi-Fi conflict"),
    ("dht11.py DHT11Sensor", "Wraps dht.DHT11(Pin(4)); read() returns (temp, rh) or None; range-checks −10…60 °C / 5…95 % RH", "Catches every OSError/timing error so a missing sensor never crashes the loop"),
    ("ds18b20.py DS18B20", "Bit-bang 1-Wire on open-drain Pin(5): reset(), _write_bit/_read_bit/_write_byte/_read_byte, start_conversion() (0xCC 0x44), read_temp_c() (0xCC 0xBE ×9, CRC8 check, sign extension, /16)", "No external library needed; split start/read gives async conversion; CRC rejects corrupted reads"),
    ("float_switch.py DebouncedLevel", "update(raw, now_ms): assert edge waits assert_ms, release edge waits clear_ms; supports initial priming", "Used for rain/sump floats, E-stop, IR; hysteresis is mandatory to avoid chatter and false alarms"),
    ("hardware.py HardwareHAL", "Builds watchdog, I²C/MCP/ExpanderHealth/Outputs, ADC, DHT11, DS18B20, rain pin, IR pins; exposes poll_expander, read_rain_raw, read_ir_raw, read_soil_zone, read_dht, request_tank_temp, read_tank_temp, apply_outputs, feed_watchdog", "The single duck-typed HAL object the services talk to; SensorHub/ControlLoop never import `machine`"),
], widths=[4.0, 6.6, 6.0], font_size=8.0)

h2("9.16 agrisync/store/nvs.py, boot.py, main.py")
table(["Module / symbol", "What it does", "Why"], [
    ("store/nvs.py Store", "Opens esp32.NVS('agrisync') through _Esp32NvsAdapter (get_blob with caller buffer, set_blob + commit); get_json/set_json catch all errors", "Persists counters and calibration across resets; fails soft if NVS is unavailable. Verified on hardware: calibration survives reset and restores defaults cleanly"),
    ("boot.py", "Imports hal.board, calls safe_boot_direct_pins(), gc.collect()", "Runs on every reset before main; makes relay inputs safe as early as possible"),
    ("main.py boot()", "Banner, config load/validate, Store, calibration overrides, counters restore, new_state (MANUAL), HardwareHAL, Clock, AlarmManager, SensorHub, Network, ControlLoop, SerialCLI; prints boot summary incl. reset_cause/store/expander", "Explicit, ordered, logged boot makes bench diagnosis simple"),
    ("main.py _new_boot_id()", "4 random bytes as 8 hex chars via uos.urandom", "boot_id used with seq by the backend to dedupe retained state"),
    ("main.py control_task / cli_task / _runner", "asyncio tasks: step every 100 ms (exceptions force direct outputs LOW and print LOOP ERROR); poll USB stdin via select.poll every 50 ms and print CLI replies; _runner sleeps forever", "Cooperative scheduling keeps CLI responsive while the control loop runs; matches doc 03 §9 design"),
    ("main.py main()", "try asyncio.run(_runner); except KeyboardInterrupt pass; finally force direct pins LOW + MCP write 0 if interrupted", "Leaving the REPL (Ctrl-C) cannot leave a pump latched on"),
], widths=[4.0, 6.6, 6.0], font_size=8.0)

h2("9.17 Optional 16x2 I2C LCD add-on (lcd_format.py, lcd1602.py, display.py)")
p("A 16x2 HD44780 character LCD with a PCF8574 I2C backpack shares the existing I2C bus with the MCP23017 (SDA 21, SCL 22). "
  "The firmware auto-detects the backpack at 0x27 (PCF8574) or 0x3F (PCF8574A) on boot, or uses secrets.LCD_I2C_ADDR if set "
  "(0 disables it). Without an LCD the firmware logs lcd=none and runs normally; display failures never affect the control loop "
  "because the display runs in its own asyncio task and swallows I2C errors.")
table(["Symbol", "What it does", "Why / how it is used"], [
    ("lcd_format.render_page(state, page)", "Pure formatter returning two 16-character ASCII strings for page 0..4: system (mode + alarm summary), soil (Z1-Z4 %), air/water (DHT11 temp/RH, tank temp, rain and sump floats), zones (OFF/AUT/MAN), life support (mist, return pump, aerator ON or PAUSED with remaining seconds)", "No hardware imports, so all page layouts and edge cases (invalid readings, alarms, paused aerator) are unit-tested on CPython"),
    ("lcd_format.alarm_line(alarms)", "Builds 'ALM: none' or 'ALM: <short name>[+N]' using a priority order and 9-character short names (e.g. EXP FAULT, E-STOP, RAIN LOW, TANK COLD)", "Fits the 16-column display while showing the most important alarm first and how many more are active"),
    ("lcd_format.pages(state)", "Returns all five (line1, line2) screens", "Handy for tests and for the CLI page command"),
    ("hal/lcd1602.py PCF8574LCD", "I2C backpack driver: _raw/_pulse/_nibble/_send generate the PCF8574 bit pattern (P0 RS, P2 E, P3 backlight, P4-P7 D4-D7); init() runs the HD44780 4-bit wake-up sequence and sets 2-line, display-on, cursor-off, increment mode, clear; set_cursor(row,col) maps DDRAM offsets 0x00/0x40; _put_row writes ASCII (non-ASCII becomes '?') padded to 16; show_lines writes only rows whose text changed; backlight(on)", "Register-level 4-bit driver with no library dependency; write-on-change keeps I2C traffic low on the shared 100 kHz bus; module has no `machine` import so it is tested with a fake I2C object on CPython"),
    ("services/display.py DisplayService", "Owns page rotation (PAGE_PERIOD_MS = 3 s), content re-render limit (REFRESH_MS = 1 s), change detection, manual page override, and fault handling (after 3 consecutive I2C errors present=false; re-init retried every 10 s)", "Runs in a separate 250 ms asyncio task (main.display_task) so LCD writes never extend the 100 ms control cycle; a blank or unplugged LCD degrades gracefully"),
    ("hal/hardware.py HardwareHAL._init_lcd()", "Scans the I2C bus, honours secrets.LCD_I2C_ADDR override, constructs PCF8574LCD and stores lcd_addr; boot log prints lcd=0x27/0x3F/none", "Optional peripheral discovery stays isolated in the HAL; boot log immediately shows whether the screen was found"),
    ("main.py display_task()", "Polls DisplayService every 250 ms with the HAL clock; returns immediately when no LCD is fitted", "Keeps display I/O off the critical control path"),
    ("serial_cli.py lcd commands", "'lcd' shows OK/FAULT, page and manual page; 'lcd page 0-4' freezes a page for inspection; 'lcd auto' resumes rotation; 'i2c' scans the shared bus and lists addresses (e.g. 0x20 0x27)", "Lets the operator test each screen and verify wiring/address without re-flashing"),
], widths=[3.8, 6.6, 6.2], font_size=8.0)
table(["Page", "Line 1 example", "Line 2 example"], [
    ("0 System", "AGRI_SYNC MANUAL", "ALM: EXP FAULT+2"),
    ("1 Soil", "Z1: 50% Z2: 50%", "Z3: --% Z4: 50%"),
    ("2 Air / water", "AIR 28.0C  50%", "T:25.0 R:OK S:OK"),
    ("3 Zones", "Z1:AUT Z2:MAN", "Z3:OFF Z4:OFF"),
    ("4 Life support", "MIST:ON  RET:ON", "AER:PAUSED 59s"),
], widths=[2.6, 6.5, 7.5], font_size=8.2)

# ===========================================================================
# 10. CONTROLS, CONFIG, COMMANDS
# ===========================================================================
h1("10. Modes, Commands & Default Configuration")
h2("10.1 Mode transitions")
table(["From → To", "How", "Effect on actuators"], [
    ("BOOT → MANUAL", "Always on boot (stored AUTO/MAINTENANCE is never restored, SAFE-14)", "Pumps/mist off, return pump ON if expander healthy and no block, aerator ON"),
    ("MANUAL → AUTO", "set_mode AUTO (remote requires clock synced)", "Auto irrigation/mist rules begin; return pump/aerator unchanged (ON)"),
    ("AUTO → MANUAL", "set_mode MANUAL", "Running auto irrigation/mist stops; manual timed runs continue; return pump and aerator stay ON"),
    ("AUTO/MANUAL → MAINTENANCE", "set_mode MAINTENANCE / enter_maintenance / CLI maint", "ALL irrigation + mist stopped; previous mode stored; return pump and aerator stay ON until explicitly paused (60–600 s, model only)"),
    ("MAINTENANCE → previous", "exit_maintenance only (direct set_mode rejected)", "Pauses cleared → aerator and return pump ON; previous AUTO/MANUAL restored"),
], widths=[3.6, 5.0, 8.0], font_size=8.2)

h2("10.2 Command types (schema 1, TTL 30 s)")
table(["Type", "Target / params", "Allowed modes", "Edge rules and reason codes"], [
    ("set_mode", "params.mode AUTO|MANUAL|MAINTENANCE", "AUTO↔MANUAL; →MAINTENANCE", "AUTO needs synced clock (CLOCK_UNSYNCED); leaving maintenance via exit_maintenance (MODE_NOT_ALLOWED)"),
    ("run_actuator", "target irrigation.zone.1..4 (5–60 s) or mist (5–30 s); params.duration_s int", "AUTO, MANUAL (not MAINTENANCE)", "UNKNOWN_TARGET, INVALID_DURATION, DURATION_EXCEEDS_LIMIT, ALREADY_RUNNING, MODE_NOT_ALLOWED, block reason (LOW_RAIN_WATER / E_STOP_ENGAGED / IO_EXPANDER_FAULT / DHT_INVALID); auto-stops at duration"),
    ("stop_actuator", "same targets, params {}", "any", "Always completes (idempotent); UNKNOWN_TARGET only for bad target"),
    ("stop_irrigation", "target null", "any", "Stops all 4 zones and mist; never return pump/aerator"),
    ("enter_maintenance / exit_maintenance", "—", "AUTO/MANUAL → MAINT; MAINT → back", "MODE_NOT_ALLOWED if already in/out of MAINTENANCE"),
    ("pause_aerator", "target 'aerator', duration_s 60–600", "MAINTENANCE only", "INVALID_DURATION, DURATION_EXCEEDS_LIMIT, MAINTENANCE_REQUIRED, LIVESTOCK_PROTECTED (live), ALREADY_PAUSED, E_STOP_ENGAGED/IO_EXPANDER_FAULT"),
    ("pause_return_pump", "target 'return_pump', duration_s 60–600", "MAINTENANCE only", "Same + SUMP_LOW; auto-resume on expiry/mode exit"),
], widths=[3.4, 4.2, 2.8, 6.2], font_size=8.0)

h2("10.3 Default configuration (firmware/config/defaults.json, doc 05 §6.1)")
table(["Parameter", "Default", "Meaning"], [
    ("site.timezone / livestock_mode", "Asia/Kolkata / model", "Local day key; model disables live-fish protections (live blocks pauses)"),
    ("irrigation.manual_max_s", "60", "Fixed H0 manual run upper bound"),
    ("zone.on_below_pct / off_above_pct", "35 / 55", "AUTO start ≤ 35 %, stop ≥ 55 % (hysteresis ≥ 10 points)"),
    ("zone.max_run_s / cooldown_s / max_runtime_per_day_s", "8 / 300 / 360", "SAFE-10/11 limits per zone; cooldown raised from legacy 30 s"),
    ("zone.calibration", "dry 3000, wet 1400", "Placeholders replaced per probe via `cal` or future config"),
    ("mist.on_below_rh / off_above_rh", "55 / 65", "AUTO mist hysteresis on DHT11 RH (≥ 5 point difference)"),
    ("mist.max_run_s / cooldown_s / max_runtime_per_day_s / manual_max_s", "30 / 60 / 1200 / 30", "Mist run limits"),
    ("aquaponics.return_pump_mode", "on", "Return pump default ON (only value allowed in H0)"),
    ("aerator_pause_max_s / return_pump_pause_max_s", "600 / 600", "Upper bound for maintenance pauses (60–600)"),
    ("tank_temp.min_c / max_c / offset_c", "22 / 30 / 0.0", "Warning band and calibration offset (±3 °C); confirm per species"),
    ("sampling.sensor_ms / temp_ms", "2000 / 5000", "Declared sampling periods (SensorHub uses 2 s DHT, 2 s per soil zone, 5 s tank)"),
    ("sampling.state_publish_s / state_retain_s", "5 / 30", "Telemetry cadence; retained publish cadence for the future MQTT state topic"),
    ("safety.command_ttl_s / float_debounce_ms / estop_debounce_ms", "30 / 3000 / 200", "Fixed safety constants in H0"),
    ("driver.active_high", "true", "Must match the relay board; verify TP-04/TP-05 before connecting loads"),
], widths=[5.2, 2.2, 9.2], font_size=8.0)

# ===========================================================================
# 11. DEV ENVIRONMENT / TESTING / VERIFICATION
# ===========================================================================
h1("11. Development Environment, Tooling & Verification")
h2("11.1 VS Code workflow (all in one workspace)")
table(["Task / tool", "File", "Purpose"], [
    ("AGRI_SYNC: Board doctor", "tools/board_doctor.py", "Lists COM ports with VID/PID, queries Windows PnP, identifies CP210x/CH340/Espressif ports, prints driver/cable troubleshooting"),
    ("AGRI_SYNC: Flash MicroPython", "tools/flash_micropython.py", "Auto-detects port; uses cached firmware_downloads/ESP32_GENERIC-20260824-v1.29.0.bin (or downloads latest from micropython.org); esptool erase_flash + write_flash -z 0x1000; verifies with mpremote"),
    ("AGRI_SYNC: Deploy firmware to ESP32", "tools/deploy.py", "Checks MicroPython REPL; parks old main.py as main.py.bak and resets so the 30 s watchdog cannot fire mid-copy; creates directories; copies 32 files with mpremote fs cp; removes backup; resets board"),
    ("AGRI_SYNC: Serial monitor + CLI", "tools/monitor.py", "115200 baud pyserial terminal; --capture N for scripted captures; interactive typing sends CLI lines"),
    ("AGRI_SYNC: Run CPython tests", "firmware/tests/", "pytest -q → 112 tests"),
    ("AGRI_SYNC: Install Python tools", "requirements.txt", "Creates .venv if missing and installs esptool, mpremote, pyserial, pytest, python-docx"),
    ("Hardware smoke test", "tools/hw_smoke.py", "Pulses reset and sends help/status/mode/run/stop/cal to the running board, printing replies — used to verify the deployed firmware"),
], widths=[4.0, 3.4, 9.2], font_size=8.0)

h2("11.2 Test suite (112 tests, all passing on CPython)")
table(["Test file", "Covers"], [
    ("test_clock.py", "Date/epoch algorithms, strict ISO-8601 parsing, formatting, IST day rollover, clock sync plausibility and monotonic drift"),
    ("test_config.py", "Defaults valid; structural and bound violations produce CONFIG_INVALID / CONFIG_OUT_OF_RANGE; calibration overrides accepted/rejected"),
    ("test_safety.py", "Soil formula both polarities, clamping, invalid raw/calibration; block priority order; DebouncedLevel assert/clear timing and priming; DS18B20 CRC8 datasheet vector"),
    ("test_rules.py", "AUTO irrigation hysteresis/8 s max/300 s cooldown/daily cap/invalid sensor; low water stops & blocks; E-stop/sump/expander blocks; aerator ON; manual timed runs & cooldown; mist hysteresis/30 s/cooldown/DHT invalid; mode transitions; maintenance stops irrigation only; aerator pause auto-resume on expiry/mode exit/E-stop/expander fault; return pump pause & sump override"),
    ("test_commands.py", "Accepted run, expiry at TTL, CLOCK_UNSYNCED (not cached), dedupe + bounded cache, malformed envelopes, duration bounds, ALREADY_RUNNING/blocked reasons, stop idempotency, stop_irrigation scope, mode commands, enter/exit maintenance, pause rules incl. live mode and sump low, E-stop rejects pauses"),
    ("test_alarms.py", "Direct low water/sump/E-stop/expander/clock alarms with unknown holding, DHT 3-fail/3-ok, tank sensor 2-fail/3-ok, soil 30 s open / 10 s clear, tank high/low 10 s + 0.5 °C hysteresis, muted while invalid"),
    ("test_telemetry.py", "Schema-1 snapshot shape, JSON size < 2.5 KB, unsynced nulls, contract invariants across low-water/invalid-soil/E-stop/expander-fault/aerator-pause scenarios, pretty status"),
    ("test_control_loop.py", "Full SensorHub + ControlLoop integration with FakeHal and simulated time: healthy boot telemetry/outputs, AUTO irrigation then low-water debounce block and 5 s recovery with cooldown, expander fault/recovery, DHT failures stopping mist, E-stop GPB1 bit, handle_command clock sync + timed completion"),
    ("test_cli.py", "Serial CLI help/status/json, bench mode switching, run/stop validation and blocks, pause rules, calibration validation and application"),
], widths=[3.8, 12.8], font_size=8.0)

h2("11.3 Physical verification already performed (on COM5)")
table(["Check", "Result"], [
    ("Chip / flash probe (esptool flash-id)", "ESP32-D0WD-V3 rev v3.1, 4 MB flash, MAC 38:3e:51:6e:34:b8, flash voltage 3.3 V strapping"),
    ("MicroPython flash", "ESP32_GENERIC-20260824-v1.29.0.bin written at 0x1000; hash verified; REPL reports MicroPython v1.29.0 (ESP32_GENERIC, _mpy 11014)"),
    ("Firmware deploy", "32 files copied; board resets and prints AGRI_SYNC boot banner; store=nvs; mode=MANUAL; expander=not-ready/fault"),
    ("Telemetry (no wiring)", "EVENT alarm.raised IO_EXPANDER_FAULT / DHT_FAULT / TANK_TEMP_SENSOR_FAULT; status lines every 5 s; all zones/mist/return off with IO_EXPANDER_FAULT; aerator ON"),
    ("Serial CLI", "help, status, json, mode auto/manual (with bench warning), run rejected with IO_EXPANDER_FAULT, stop all, cal all behave as specified"),
    ("NVS persistence", "cal 1 3100 1500 → reset → boot line 'per-zone soil calibration loaded from NVS' → cal shows 3100/1500; restored to 3000/1400"),
    ("Driver availability", "ADC ATTN_11DB/WIDTH_12BIT present; I²C scan returns [] without expander (expected); esp32.NVS and machine.WDT available"),
    ("Pending (needs breadboard)", "Every electrical measurement and HITL test point TP-01…TP-13; live sensor reads; relay/load behaviour; E-stop/float fail-safe wiring; 24 h soak"),
], widths=[4.4, 12.2], font_size=8.0)

# ===========================================================================
# 12. BRING-UP
# ===========================================================================
h1("12. Bring-Up Playbook When the Breadboard Arrives")
p("Order matters because the firmware is fail-safe by default: until the MCP23017 answers, IO_EXPANDER_FAULT blocks all actuation. "
  "Wire and verify in this sequence, watching `tools/monitor.py` after each step.")
numbered("USB only, no 12 V/loads: board boots MANUAL; IO_EXPANDER_FAULT expected.")
numbered("Wire MCP23017: VDD 3.3 V, VSS GND, SDA→GPIO21, SCL→GPIO22, A0–A2→GND, RESET→10 kΩ→3.3 V, 4.7 kΩ pull-ups SDA/SCL, 10 kΩ pull-ups GPB0/GPB1 to 3.3 V, 100 nF decoupling. Fit 10 kΩ pull-downs on relay board IN1–IN8. Reset → IO_EXPANDER_FAULT must clear, expander: OK, estop/sump show OK (closed to GND) or LOW/? (open).")
numbered("Wire rain float GPIO36 (10 kΩ to 3.3 V + 100 nF, switch to GND = OK), sump float GPB0 and E-stop NC2 GPB1 similarly. Test lifting each float and disconnecting a wire → alarm within ~5 s; press E-stop → E_STOP_ENGAGED within 200 ms; release → clears.")
numbered("Wire DHT11 GPIO4, DS18B20 GPIO5 (4.7 kΩ pull-up), soil probes 32/33/34/35 (10 kΩ series + 100 nF), IR 25/26/27 and 39 (external 10 kΩ pull-up + 100 nF on GPIO39). Confirm air/tank/soil readings and IR events appear; calibrate probes with `cal`.")
numbered("Power 12 V PSU + 5 V buck with JP1 OPEN for USB; relay board logic only (no loads). Reset and verify IN1–IN8 LOW, K7 NC closed. Toggle channels one at a time in MANUAL with `run z1 5` etc. and verify only the commanded relay energises; K7 must energise only for `maint` + `pause aerator 60` (TP-04, TP-05).")
numbered("Connect loads in water last: irrigation pumps K1–K4, mist K5, return pump K6 on E-stop-switched bus; aerator on K7 NC always-hot branch; verify E-stop cuts K1–K6 and leaves K7/aerator running; verify low-water stops pumps; check leaks/priming.")
numbered("Optional network: copy firmware/secrets.py (2.4 GHz Wi-Fi), deploy; clock=SYNCED and UTC timestamps appear. MQTT broker integration follows after broker credentials/CA exist.")
numbered("24 h soak with Wi-Fi/power/broker interruptions (TP-13); record results. Never stock live fish on Rev B.")

h2("12.1 HITL test points (doc 04 BP-09)")
table(["TP", "Test", "Expected"], [
    ("TP-01", "12 V input under load", "12 V ±5 % with all loads on; no sag below load minimum"),
    ("TP-02", "5 V rail with 8 relays energised", "4.75–5.25 V; buck not overheating"),
    ("TP-03", "3.3 V rail with Wi-Fi connected", "3.20–3.50 V; no brownout resets"),
    ("TP-04", "Boot output state (ESP32 held in reset)", "IN1–IN8 all LOW; K1–K6/K8 open; K7 NC closed (aerator on)"),
    ("TP-05", "Active-high polarity, one channel at a time", "Only commanded relay energises; K7 energised = aerator paused (maintenance test only)"),
    ("TP-06", "Float fail-safe (lift float + disconnect wire)", "LOW state within 5 s; pump stops; alert; clear after refill + 5 s"),
    ("TP-07", "E-stop with irrigation running", "Pump/mist/return stop immediately; aerator keeps running; E_STOP_ENGAGED shown; clears on release"),
    ("TP-08", "Aerator pause/resume in MAINTENANCE + model", "K7 energises, aerator stops, auto-resumes on expiry/mode exit/reboot; rejected in AUTO/MANUAL or live"),
    ("TP-09", "Expander fault (disconnect SDA/SCL briefly)", "Irrigation/mist/return stop; aerator continues; IO_EXPANDER_FAULT; commands blocked; recovers safely"),
    ("TP-10", "DS18B20 accuracy vs reference thermometer", "Error ≤ 0.5 °C after offset; invalid flag on disconnect"),
    ("TP-11", "MQTT/telemetry (future)", "TLS MQTT connected; retained state; LWT offline; reconnect within 60 s"),
    ("TP-12", "Command TTL + low-water + duplicate", "COMMAND_EXPIRED; LOW_RAIN_WATER rejection; duplicate executed once"),
    ("TP-13", "24-hour soak", "No stuck outputs; safe recovery; counters persisted; no watchdog loop"),
], widths=[1.2, 5.4, 10.0], font_size=8.0)

# ===========================================================================
# 13. LIMITATIONS / ROADMAP
# ===========================================================================
h1("13. Limitations, Risks & Next Steps")
bullet("MQTT/TLS transport is not wired yet: topics state/status/events/cmd/ack/config/config_ack, LWT, QoS/retain and CA validation (doc 05 §3–7) need broker credentials and an umqtt-based async task that uses ControlLoop.snapshot() and handle_command(). Keep publishing non-blocking with bounded queues so the control loop never stalls.")
bullet("Config channel: config payload validation (validate_config) and calibration overrides exist, but the remote config apply with version/hash conflict handling and NVS persistence is pending.")
bullet("Watchdog behavior at the REPL: the 30 s WDT is fed only by the control loop, so sitting in the raw REPL after Ctrl-C will reset the board after 30 s. Use tools/monitor.py; deploy.py parks main.py so copies never race the WDT.")
bullet("DS18B20 driver is a custom bit-bang implementation verified only by unit-level CRC/logic tests so far; confirm timing with a real probe at bring-up (TP-10). If timing proves marginal on long cables, switch to the standard micropython-lib onewire/ds18x20 drivers.")
bullet("Soil probes with nothing connected can float to any ADC value; validity catches only rails 0–500/4000–4095 and bad calibration. Always calibrate and rely on IO_EXPANDER_FAULT/manual mode during bench work; do not leave AUTO enabled on an unwired rig.")
bullet("No current/airflow feedback on pumps or aerator in Rev B: aerator.on=true means power is supplied via the fail-safe path, not measured airflow. Live fish require the doc 03 §14.1 checklist (feedback sensors, backup power, redesigned E-stop strategy for live mode, water testing protocol) — not allowed on Rev B hardware.")
bullet("Single I²C expander is a shared failure point for return pump, aerator pause, sump float and E-stop sense; mitigated by NC fail-safe K7, pull-downs and IO_EXPANDER_FAULT handling, but a second ESP32 or certified hardware is the path for live livestock.")
bullet("H0 UI exposes only set_mode, run_actuator (zones), stop_actuator, stop_irrigation; firmware supports the full H0 command table so tests and future screens work without firmware changes.")
bullet("No OTA, no RTC, no display, no BLE provisioning in Rev B; fixed-offset timezone (IST) only; schedules that need wall-clock time are H1 and require clock sync.")

# ===========================================================================
# 14. GLOSSARY
# ===========================================================================
h1("14. Glossary")
table(["Term", "Meaning"], [
    ("Edge / controller", "The ESP32 + MCP23017 assembly that reads sensors and drives actuators locally; owns safety."),
    ("MCP23017", "16-bit I²C GPIO expander at address 0x20; GPA0–GPA2 drive K6–K8, GPB0/GPB1 read sump float and E-stop feedback."),
    ("K1–K8", "Eight relay channels: K1–K4 irrigation pumps, K5 mist, K6 return pump, K7 aerator (NC fail-safe), K8 spare."),
    ("NO / NC", "Normally-open / normally-closed relay contact. K7 uses NC so de-energised = aerator powered."),
    ("Hard block", "A safety condition that stops and forbids actuation regardless of mode or command (expander fault, E-stop, low water, sump low, DHT invalid)."),
    ("blocked_by", "Snapshot field explaining why an actuator is off (priority-ordered code) or null."),
    ("AUTO / MANUAL / MAINTENANCE", "System modes: automatic rules; manual timed runs only; paused automation with bounded life-support pauses."),
    ("Hysteresis", "Two-threshold rule (e.g., mist ON at ≤55 % RH, OFF at ≥65 % RH; alarms clear only after a stable opposite period) that prevents rapid toggling."),
    ("Debounce", "Requiring a raw input to stay stable for a set time before accepting a state change (3 s/5 s floats, 200 ms E-stop, 100 ms IR)."),
    ("Cooldown / soak", "Wait period after a pump/mist stop before an automatic restart (300 s irrigation, 60 s mist) so water can equalise in soil."),
    ("TTL / cmd_id", "Remote commands expire 30 s after issue; a unique command id makes re-delivery idempotent."),
    ("Fail-safe", "A wiring/firmware arrangement where loss of power, wire break, reset or fault leaves the system in the safer state (aerator ON, pumps OFF, floats read LOW)."),
    ("Snapshot / schema 1", "JSON state document defined in doc 05 §4.1 published by the device/firmware to describe sensors, actuators, alarms and config version."),
    ("NVS", "ESP32 non-volatile storage; stores runtime counters and soil calibration across resets."),
    ("HITL / TP", "Human-in-the-loop physical verification; test points TP-01…TP-13 in doc 04 BP-09."),
], widths=[3.6, 13.0], font_size=8.5)

# --- footer -----------------------------------------------------------------
footer = doc.sections[0].footer
fp = footer.paragraphs[0]
fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
fr = fp.add_run("AGRI_SYNC — Robotics, Sensors, Actuators & ESP32 Firmware Summary  •  Farm Loop Rev B  •  firmware h0-0.1.0")
fr.font.size = Pt(8)
fr.font.color.rgb = GREY

doc.save(OUT)
print("Wrote", OUT, "(%d bytes)" % os.path.getsize(OUT))
