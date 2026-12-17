# AGRI_SYNC — ESP32 Firmware & VS Code Guide

**Project:** AGRI_SYNC (implemented from the *Farm Loop Control Unit Rev B* robotics plan, docs 03/04/05)
**Controller:** ESP32-WROOM-32 DevKit (ESP32-D0WD-V3, 4 MB flash) + MCP23017 I²C expander
**Firmware:** MicroPython v1.29.0 (`firmware/`, version `h0-0.1.0`) — runs on the board
**Host tools / tests:** CPython 3.11 in `.venv` — 112 unit tests pass
**Optional display:** 16×2 HD44780 LCD on a PCF8574 I²C backpack (auto-detected at 0x27/0x3F, 5 rotating status pages)

> **Bench status right now:** MicroPython is flashed and AGRI_SYNC firmware is deployed on **COM5**.
> No sensors/relays are wired yet, so the board correctly boots in `MANUAL`, reports
> `IO_EXPANDER_FAULT` (MCP23017 not present) plus `DHT_FAULT` / `TANK_TEMP_SENSOR_FAULT`
> (no probes yet), blocks every pump/mist/return command, and keeps the aerator logically **ON**
> via the fail-safe relay path. That is the designed safe state, not a bug.

---

## 1. What AGRI_SYNC is (30-second version)

The ESP32 is the **edge controller** for a water-reusing farm model with three loops:

1. **Water loop** — rain cistern (`GPIO36` float) → 4 irrigation pumps (`K1–K4`) → 4 soil beds (4 soil probes on ADC1).
2. **Fish-to-crop loop** — fish tank (`DS18B20`) → biofilter/grow bed → sump (`MCP GPB0` float) → return pump (`K6`) → fish tank; aerator on `K7` (NC, fail-safe ON).
3. **Waste-to-soil loop** — manual compost path (no electronics).

Supporting sensors: DHT11 air temp/humidity (mist maker `K5` rule), 4 IR motion sensors (informational only),
latching E-stop with 2NC contacts (cuts pump/mist/return power in hardware + `MCP GPB1` feedback).

The cloud/app can request actions later, but **the ESP32 owns every safety interlock** and keeps running
when Wi-Fi/MQTT is down.

---

## 2. Quick start in VS Code

1. Open this folder in VS Code (`File → Open Folder… → Agri_Robotics`).
2. Accept the recommended Python extension; the interpreter is already set to
   `.venv\Scripts\python.exe` via `.vscode/settings.json`.
3. `Terminal → Run Task…`:
   - **AGRI_SYNC: Board doctor (find ESP32 port)** — lists serial ports (finds `COM5`).
   - **AGRI_SYNC: Flash MicroPython** — only needed once (already done on this board).
   - **AGRI_SYNC: Deploy firmware to ESP32** — copies `firmware/` to the board and resets it.
   - **AGRI_SYNC: Serial monitor + CLI** — live telemetry; type `help` + Enter, or `status`, `json`, `mode auto`, `run z1 10`, `stop all`, `cal`.
   - **AGRI_SYNC: Run CPython tests** — runs `pytest firmware/tests`.
   - **AGRI_SYNC: Install Python tools into .venv** — recreates the venv on a new PC.

From a terminal instead:

```powershell
.\.venv\Scripts\python.exe tools\board_doctor.py
.\.venv\Scripts\python.exe tools\flash_micropython.py     # once; auto-detects port + latest image
.\.venv\Scripts\python.exe tools\deploy.py                # deploy current firmware
.\.venv\Scripts\python.exe tools\monitor.py               # telemetry + CLI (Ctrl-C quits)
.\.venv\Scripts\python.exe -m pytest firmware/tests -q    # unit + integration tests (CPython)
```

Tests cover: clock/ISO parsing, config validation, soil conversion, safety blocks, AUTO/manual rules, modes, the full command contract, alarms/hysteresis, telemetry invariants, the control loop with a fake HAL, the serial CLI, and the 16×2 LCD formatter/driver/service.

If you add `firmware/secrets.py` with your 2.4 GHz Wi-Fi (copy `secrets.example.py`), the board also
connects to Wi-Fi and syncs UTC via SNTP on boot. Without it, the firmware is fully functional offline
over USB.

---

## 3. "Can everything be in VS Code and Python?"

**Yes — with the right kinds of Python:**

| Layer | Language / runtime | Where it runs |
|---|---|---|
| ESP32 firmware | **MicroPython** (Python 3.4 syntax subset) | On the ESP32. Edited in VS Code, deployed over USB |
| Tests, deploy/flash tools, serial monitor | **CPython 3.11** | On your PC in VS Code's terminal/tasks |
| Future MQTT bridge worker / simulator | CPython | PC/server (separate from this firmware) |

Caveats of MicroPython on ESP32 (why it is not 100% desktop Python):

- No full standard library: no `dataclasses`, `datetime.strptime`, `typing` runtime, threads on all builds, etc. The firmware therefore uses plain dicts/classes and a small ISO-8601 parser (`agrisync/clock.py`).
- Hardware is accessed through MicroPython modules (`machine`, `esp32`, `dht`, `network`, `ntptime`) that only exist on the board; all of it is isolated in `firmware/agrisync/hal/` and `store/`.
- MicroPython is interpreted and slower than C, but a 100 ms control loop with the sampling schedule here is comfortable on a 240 MHz ESP32 (verified running on the board).
- MQTT over TLS on classic ESP32 needs care with RAM (CA cert, `umqtt`, minimal JSON). That transport layer is the next step; the state/command/config logic and tests are already in place.

VS Code is the single IDE: editing, tasks for flash/deploy/monitor, and pytest integration all work in it.

---

## 4. What was built

```text
Agri_Robotics/
├─ firmware/                      # MicroPython firmware (deployed to the ESP32)
│  ├─ boot.py                     # early safe-boot: K1–K5 driver inputs LOW
│  ├─ main.py                     # boot sequence, asyncio control + serial CLI tasks, WDT
│  ├─ config/defaults.json        # H0 config contract defaults (doc 05 §6.1)
│  ├─ secrets.example.py          # optional Wi-Fi for SNTP (copy to secrets.py, never commit)
│  ├─ agrisync/
│  │  ├─ clock.py                 # UTC helpers, Clock, SNTP sync
│  │  ├─ config.py                # load/validate config + calibration overrides
│  │  ├─ crc.py                   # Dallas CRC8 for DS18B20
│  │  ├─ lcd_format.py            # pure 16x2 LCD page formatter (5 pages)
│  │  ├─ telemetry.py             # schema-1 snapshot + serial status formatter
│  │  ├─ domain/                  # PURE logic, runs on CPython + MicroPython
│  │  │  ├─ model.py              # state containers
│  │  │  ├─ safety.py             # soil conversion, hard blocks, priority
│  │  │  ├─ rules.py              # AUTO irrigation/mist, manual runs, aquaponics
│  │  │  ├─ modes.py              # AUTO / MANUAL / MAINTENANCE transitions
│  │  │  ├─ commands.py           # remote command validation, TTL, dedupe (doc 05 §7)
│  │  │  ├─ counters.py           # daily runtime counters + day rollover
│  │  │  └─ alarms.py             # alarm catalog, debounce/hysteresis state machine
│  │  ├─ services/
│  │  │  ├─ sensors.py            # sampling scheduler, debouncers, validity, calibration
│  │  │  ├─ control.py            # ControlLoop.step(): sample → blocks → rules → outputs → alarms
│  │  │  ├─ display.py            # rotating LCD pages, change-only writes, I2C fault recovery
│  │  │  ├─ serial_cli.py         # wired bench service CLI
│  │  │  └─ net.py                # optional Wi-Fi + SNTP (MQTT not wired yet)
│  │  ├─ hal/                     # hardware only (imports `machine`)
│  │  │  ├─ board.py              # pin map, HalClock, safe boot, watchdog factory
│  │  │  ├─ mcp23017.py           # MCP23017 driver + ExpanderHealth fault/recovery
│  │  │  ├─ outputs.py            # K1–K8 mapping, active-high/low, K7 inversion, fault safe state
│  │  │  ├─ adc.py                # soil ADC median-of-7
│  │  │  ├─ dht11.py              # DHT11 wrapper
│  │  │  ├─ ds18b20.py            # 1-Wire DS18B20 driver (CRC8, async conversion)
│  │  │  ├─ lcd1602.py            # PCF8574 I2C backpack + HD44780 4-bit driver
│  │  │  ├─ float_switch.py       # DebouncedLevel (assert/clear hysteresis)
│  │  │  └─ hardware.py           # HardwareHAL assembling everything
│  │  └─ store/nvs.py             # NVS persistence (counters, calibration) via esp32.NVS
│  └─ tests/                      # 112 pytest tests (fake HAL, domain + control loop + CLI + LCD)
├─ tools/                         # PC-side CPython scripts (board_doctor, flash, deploy, monitor, hw_smoke)
├─ .vscode/                       # tasks.json, settings.json, extensions.json
├─ firmware_downloads/            # cached ESP32_GENERIC-20260824-v1.29.0.bin
├─ requirements.txt               # esptool, mpremote, pyserial, pytest, python-docx
├─ AGRI_SYNC_Robotics_Summary.docx  # detailed robotics + module/function reference
└─ README_AGRI_SYNC.md            # this guide
```

Firmware architecture follows doc 03 §9: **domain** is pure and unit-tested on CPython, **services** coordinate,
**HAL** hides hardware, and `ControlLoop.step()` runs the safety-ordered cycle
(`sample → hard blocks → timed completion → mode rules → aquaponics → blocked_by → drive outputs → alarms → counters → telemetry → persist → watchdog`).

---

## 5. Pin map (Rev B, implemented in `hal/board.py`)

| Function | Pin | Notes |
|---|---|---|
| Soil probes Z1–Z4 | GPIO 32, 33, 34, 35 (ADC1) | 12-bit, median of 7, 10 kΩ series + 100 nF to GND |
| DHT11 data | GPIO 4 | 10 kΩ pull-up to 3.3 V (module often has it) |
| DS18B20 DQ | GPIO 5 | 3-wire, 4.7 kΩ pull-up DQ–3.3 V |
| IR 1–4 OUT | GPIO 25, 26, 27, 39 | active-low, 100 ms debounce; GPIO39 needs **external 10 kΩ pull-up** + 100 nF (input-only, no internal pull-up) |
| Rain float | GPIO 36 | external 10 kΩ pull-up + 100 nF; LOW = water OK, HIGH = LOW_WATER/open |
| I²C SDA / SCL | GPIO 21 / 22 | 100 kHz, 4.7 kΩ pull-ups on the MCP23017 breakout |
| Irrigation pumps K1–K4 | GPIO 16, 17, 18, 19 | → relay IN1–IN4, active-high board, 10 kΩ pulldowns at relay inputs |
| Mist maker K5 | GPIO 23 | → relay IN5 |
| Return pump K6 | MCP23017 GPA0 | → IN6, NO contact |
| Aerator K7 | MCP23017 GPA1 | → IN7, **NC** contact, relay de-energised = aerator ON |
| Spare K8 | MCP23017 GPA2 | → IN8, disabled |
| Sump float | MCP23017 GPB0 | 10 kΩ pull-up; HIGH = SUMP_LOW/open |
| E-stop feedback (NC2) | MCP23017 GPB1 | 10 kΩ pull-up; LOW = released/OK, HIGH = ENGAGED/open |

Deliberately unused: GPIO 0, 2, 12, 13, 14, 15 (strapping/boot), 1/3 (UART0 USB), 6–11 (SPI flash).

---

## 5b. Optional 16×2 LCD on I²C backpack

A 16×2 HD44780 LCD with a PCF8574 I²C backpack plugs onto the **same I²C bus as the MCP23017**: SDA → GPIO 21, SCL → GPIO 22, plus VCC and GND. The firmware scans for the backpack at **0x27** (PCF8574) and **0x3F** (PCF8574A) on boot; `i2c` in the CLI shows what answered. If yours uses another address (0x20–0x27 / 0x38–0x3F range), add `LCD_I2C_ADDR = 0x26` (your value) to `firmware/secrets.py` and redeploy; set `LCD_I2C_ADDR = 0` to disable it. No LCD is an error-free `lcd=none` at boot.

**Power / wiring notes**
- The MCP23017 and LCD share the bus; the 4.7 kΩ pull-ups to **3.3 V** at the ESP32 end are the bus pull-ups. The backpack's I/O pins are 5 V-tolerant open-drain, but **do not let SDA/SCL be pulled up to 5 V** — check the backpack with a multimeter if you power it from 5 V.
- Recommended: try backpack **VCC at 3.3 V** first (adjust the contrast potentiometer); if the characters are too faint, power VCC at 5 V and make sure the I²C pull-ups go to 3.3 V, not 5 V. GND common with the ESP32.
- Wire it while the board is unplugged; then plug USB, deploy (if you changed `secrets.py`), and reset.

**LCD pages** (rotate every 3 s; content refreshes at most once per second and only changed rows are written):

| Page | Line 1 | Line 2 |
|---|---|---|
| 0 System | `AGRI_SYNC MANUAL` (or `AUTO  ` / `MAINT `) | `ALM: none` or `ALM: EXP FAULT+2` (highest-priority alarm + count) |
| 1 Soil | `Z1: 50% Z2: 50%` | `Z3: 50% Z4: 50%` (`--%` when invalid) |
| 2 Air / water | `AIR 28.0C  50%` | `T:25.0 R:OK S:OK` (tank °C, rain float, sump float; `LO`/`--`) |
| 3 Zones | `Z1:AUT Z2:MAN` (OFF/AUT/MAN) | `Z3:OFF Z4:OFF` |
| 4 Life support | `MIST:ON  RET:ON` | `AER:ON` or `AER:PAUSED 59s` |

Test pages from the serial CLI: `lcd page 0` … `lcd page 4`, then `lcd auto` to resume rotation. I²C errors are swallowed by the display task (separate from the control loop); after 3 failures the display is marked absent and re-initialised every 10 s.

---

## 6. Serial service CLI (USB, 115200)

Telemetry prints every 5 s (`sampling.state_publish_s`). Type a command + Enter in the monitor:

| Command | Effect |
|---|---|
| `help` | command list |
| `status` / `json` | human status / schema-1 state snapshot JSON |
| `mode auto` / `mode manual` | change mode. Local bench CLI allows AUTO while unsynced (prints a warning); the remote command validator still enforces `CLOCK_UNSYNCED`. |
| `maint` / `exit-maint` | enter MAINTENANCE (stops all irrigation + mist, keeps return pump & aerator ON) / restore previous mode and clear pauses |
| `run z1..z4 <sec>` (1–60 s), `run mist <sec>` (1–30 s) | timed manual run; respects all hard blocks, auto-expires |
| `stop z1..z4`, `stop mist`, `stop all` | stop target; `all` = all irrigation + mist (never return pump/aerator) |
| `pause aerator <sec>` / `pause return <sec>` (60–600 s) | MAINTENANCE + `livestock_mode=model` only; auto-resumes on expiry/mode exit/reboot |
| `cal` / `cal <zone> <dry_raw> <wet_raw>` | show / save per-zone soil calibration (persisted in NVS; validity: 0–4095 and `|dry−wet| ≥ 300`) |
| `lcd` / `lcd page <0-4>` / `lcd auto` | show 16×2 LCD status, freeze a page, resume automatic rotation |
| `i2c` | scan the shared I²C bus (shows `0x20` MCP23017, `0x27`/`0x3F` LCD backpack) |

Safety rules enforced identically from CLI and (future) MQTT commands:
- `IO_EXPANDER_FAULT` / `E_STOP_ENGAGED` block all irrigation, mist and return pump; aerator stays ON.
- `LOW_RAIN_WATER` blocks/stops all irrigation. `SUMP_LOW` blocks/stops the return pump. `DHT_INVALID` blocks/stops mist.
- Manual zone run max 60 s, mist max 30 s; auto irrigation max 8 s + 300 s cooldown + 360 s/day per zone; auto mist max 30 s + 60 s cooldown.
- Boot is always `MANUAL` (stored MAINTENANCE/AUTO is never restored on reboot).

---

## 7. When the breadboard arrives — bring-up order

Follow doc 04 BP-09 "Safe power-on mantra":
**Inspect → Logic only → Flash & verify boot states → Inputs → Indicators → Water loads → Network → Soak.**

1. **Do not connect pumps/mist/loads yet.** Power the ESP32 over USB only (12 V/buck disconnected).
2. **MCP23017 + I²C first** (SDA21/SCL22, 3.3 V, GND, A0/A1/A2 → GND, RESET → 10 kΩ to 3.3 V, 4.7 kΩ pull-ups on SDA/SCL and 10 kΩ pull-ups on GPB0/GPB1). Also fit 10 kΩ pull-downs on relay inputs IN1–IN8. After reset, telemetry should drop `IO_EXPANDER_FAULT`, show `expander: OK`, `estop: OK`, `sump: OK` (or `LOW` when the float is open — that is the fail-safe state), and `return ON`.
3. **Floats + E-stop feedback:** GPIO36 rain float (external 10 kΩ pull-up + 100 nF, switch to GND when water OK), GPB0 sump float, GPB1 E-stop NC2 (HIGH = engaged/open). Test: pull a float wire → `LOW_RAIN_WATER` / `SUMP_LOW` within ~5 s; press E-stop → `E_STOP_ENGAGED` within 200 ms; release → clears.
4. **DHT11 on GPIO4, DS18B20 on GPIO5, soil probes on 32/33/34/35, IR on 25/26/27/39** (external 10 kΩ pull-up + 100 nF on GPIO39). Expect `air`, `tank`, `soil` values and no `DHT_FAULT` / `TANK_TEMP_SENSOR_FAULT` / `SOIL_SENSOR_FAULT` after readings stabilise. Calibrate each soil probe dry/wet with `cal <zone> <dry> <wet>`.
5. **Relay board logic only (no loads), 12 V/buck powered:** verify TP-04/TP-05 with a multimeter/test lamp: at reset all IN1–IN8 LOW, only commanded relay energises, K7 energised **only** during a MAINTENANCE aerator pause. `run z1 5` in MANUAL should click K1 for 5 s and stop itself.
6. **Connect water loads last:** pumps/mist on the E-stop-switched 12 V bus via K1–K6; aerator on the always-hot fused branch via K7 **NC**; never power loads from the ESP32 3.3 V/5 V pins; star ground; open service jumper JP1 before USB when the 5 V buck is connected.
7. **Network (optional):** add `firmware/secrets.py` (2.4 GHz Wi-Fi), deploy, confirm `clock=SYNCED` in telemetry.
8. **24 h soak** with Wi-Fi/broker/power interruptions (TP-13). Do not keep live fish on Rev B.

---

## 8. Troubleshooting

| Symptom | Fix |
|---|---|
| `board_doctor.py` finds no port | Use a data USB cable; check Device Manager → Ports for CP210x/CH340; install CP210x VCP or CH340 driver; try another USB port. |
| Upload fails | Hold **BOOT**, tap **EN/RST**, release **BOOT**, retry; or lower baud (`--baud 115200` with `tools/flash_micropython.py` doesn't affect deploy). |
| Deploy fails mid-copy | Re-run `tools/deploy.py`; it parks the old `main.py` automatically. Worst case: `tools/flash_micropython.py` then deploy. |
| Serial error "port in use" | Close another monitor/IDE serial tab; only one program can hold COM5. |
| Board resets after ~30 s at the REPL | The 30 s watchdog is enabled in `main.py` and fed only by the control loop; that is intended in normal running. Don't sit in the raw REPL; use `tools/monitor.py`. |
| `IO_EXPANDER_FAULT` on a wired board | Check MCP23017 3.3 V/GND, A0–A2 low, RESET high, SDA/SCL continuity and 4.7 kΩ pull-ups; the firmware retries every 5 s and clears after 3 good reads. |
| `EVENT ir.detected zone=4` with nothing connected | GPIO39 is input-only and floats without the external 10 kΩ pull-up; IR is informational and triggers nothing. |
| `store=ram-only` in boot line | NVS couldn't be opened (should not happen on this build — verified `store=nvs`). |

---

## 9. Not done yet / next steps

- **MQTT over TLS** transport (`state`, `status` + LWT, `events`, `cmd`, `ack`, `config`, `config_ack`) — the contract logic (`CommandProcessor`, snapshot builder, config validator, alarms) exists and is tested; the network client needs broker URL/credentials/CA cert (doc 05 §3).
- **Config updates from backend** (`apply_config` with version/hash conflict checks + NVS persistence) — validation and defaults loading are implemented; the MQTT config handler is pending.
- **Physical verification** of every HITL test point (no rig yet); DS18B20 1-Wire bit-bang timing should be confirmed against a real probe at bring-up.
- **No live fish** on Rev B; `livestock_mode=live` only disables pauses; see doc 03 §14.1 before any live stocking.
- IR sensors are informational only by design; no automation is attached to them.
