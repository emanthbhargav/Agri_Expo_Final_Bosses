# AGRI_SYNC — Breadboard Wiring Guide (Rev B)

**Goal:** connect the ESP32-WROOM-32, MCP23017, 16×2 I²C LCD, sensors, relay board and power to a breadboard in a safe order, then bring it up with the firmware that is already flashed.

> **Golden rules**
> 1. **Unplug USB and 12 V before changing any wiring.**
> 2. **ESP32 pins are 3.3 V only.** Never feed 5 V or 12 V into a GPIO. Check sensor outputs with a multimeter if unsure.
> 3. **Common ground everywhere:** ESP32 GND, MCP23017 GND, LCD GND, sensors GND, relay board GND, 5 V buck GND and 12 V PSU negative all meet at one ground rail/star point.
> 4. **Never power relay coils or pumps from ESP32 pins or the 3.3 V rail.** ESP32 pins only go to relay *inputs* (IN1–IN8). Relay coils get 5 V from the buck. Loads get 12 V through relay contacts.
> 5. **Keep 12 V off the breadboard rails.** Do the 12 V / E-stop / fuse / load wiring on screw terminals or WAGO connectors next to the relay board.
> 6. **Wire and verify in the order of section 8.** The firmware is fail-safe: until each piece is wired you will see specific alarms — they are expected.

---

## 1. Parts you need for the logic side

| Part | Qty | Notes |
|---|---|---|
| ESP32-WROOM-32 DevKit | 1 | 30- or 38-pin. Use silkscreen pin labels |
| MCP23017 breakout (0x20) | 1 | PCF-style module labelled VCC/VDD, GND, SDA, SCL, A0–A2, RESET, GPA0–7, GPB0–7 |
| 16×2 LCD with PCF8574 I²C backpack | 1 | Address 0x27 or 0x3F |
| Resistors 10 kΩ | 6 | 2× I²C pull-up (if not on modules), 2× pull-up for GPB0/GPB1, 2× pull-up for GPIO36/GPIO39 (plus 8× for relay inputs IN1–IN8 if the relay board has none) |
| Resistors 10 kΩ | 4 | series resistors for soil probe AOUT → GPIO32–35 |
| Resistor 4.7 kΩ | 1 | DS18B20 DQ pull-up to 3.3 V |
| Resistor 10 kΩ | 1 | DHT11 DATA pull-up to 3.3 V (if module has none) |
| Capacitors 100 nF ceramic | 8 | one at each ADC pin 32–35, GPIO36, GPIO39, GPB0, GPB1 (from node to GND) |
| Breadboard(s) + jumper wires | — | If the DevKit is too wide to straddle the centre channel, place it beside the breadboard and use female–male jumpers |
| 8-channel relay board, active-high, 3.3 V-compatible | 1 | IN1–IN8, VCC, GND. Must be verified in step 7 before loads |

Sensors: 4× capacitive soil probes (3.3 V), 4× IR modules (3.3 V-safe output), DHT11 module, DS18B20 waterproof probe, 2 float switches, 1 latching E-stop with **2NC** contacts.

---

## 2. Breadboard power rails

```
ESP32 DevKit  3V3 pin ─────► red rail #1   = 3.3 V (sensors, MCP23017, LCD, pull-ups)
ESP32 DevKit  GND   pin ───► blue rail #1  = GND
ESP32 DevKit  GND   pin ───► blue rail #2  = GND (same ground, second rail)
5 V buck (+)  ─────────────► red rail #2   = 5 V (relay board coils only)   [NOT connected to ESP32 5V while USB is plugged]
5 V buck (−)  ─────────────► blue rail #2  = GND
```

- During bench bring-up (steps 1–6) you only need the **ESP32 on USB** and the 3.3 V rail. Do not connect the 5 V buck to the ESP32 5 V pin yet.
- When loads are added: keep **service jumper JP1 open** while USB is connected (so USB 5 V and buck 5 V never fight), or leave the ESP32 powered from USB and only take 5 V from the buck for the relay board (common ground!).
- Never route 12 V on these rails.

---

## 3. ESP32 pin map (the only pins you use)

| ESP32 pin | Connect to | Resistor / capacitor |
|---|---|---|
| **3V3** | 3.3 V rail | — |
| **GND** | GND rail | — |
| **GPIO 21** (SDA) | MCP23017 SDA **and** LCD SDA | 4.7 kΩ to 3.3 V (one pair for the whole bus; modules may already have it) |
| **GPIO 22** (SCL) | MCP23017 SCL **and** LCD SCL | 4.7 kΩ to 3.3 V |
| **GPIO 4** | DHT11 DATA | 10 kΩ to 3.3 V if module lacks it |
| **GPIO 5** | DS18B20 DQ | 4.7 kΩ to 3.3 V |
| **GPIO 16** | Relay IN1 (K1 pump Z1) | 10 kΩ IN1→GND |
| **GPIO 17** | Relay IN2 (K2 pump Z2) | 10 kΩ IN2→GND |
| **GPIO 18** | Relay IN3 (K3 pump Z3) | 10 kΩ IN3→GND |
| **GPIO 19** | Relay IN4 (K4 pump Z4) | 10 kΩ IN4→GND |
| **GPIO 23** | Relay IN5 (K5 mist) | 10 kΩ IN5→GND |
| **GPIO 25** | IR zone 1 OUT | internal pull-up used |
| **GPIO 26** | IR zone 2 OUT | internal pull-up used |
| **GPIO 27** | IR zone 3 OUT | internal pull-up used |
| **GPIO 32** | Soil Z1 AOUT via 10 kΩ series | 100 nF from GPIO32 to GND |
| **GPIO 33** | Soil Z2 AOUT via 10 kΩ series | 100 nF from GPIO33 to GND |
| **GPIO 34** | Soil Z3 AOUT via 10 kΩ series | 100 nF from GPIO34 to GND |
| **GPIO 35** | Soil Z4 AOUT via 10 kΩ series | 100 nF from GPIO35 to GND |
| **GPIO 36** | Rain float node | 10 kΩ from node to 3.3 V; 100 nF node→GND; **input-only, no internal pull-up** |
| **GPIO 39** | IR zone 4 OUT | 10 kΩ from node to 3.3 V; 100 nF node→GND; **input-only, no internal pull-up** |

**Do not connect:** GPIO 0, 2, 12, 13, 14, 15 (boot/strapping), GPIO 1, 3 (USB serial), GPIO 6–11 (flash).

---

## 4. MCP23017 breakout (0x20)

| MCP23017 pin | Connect to | Notes |
|---|---|---|
| VCC / VDD | 3.3 V rail | 100 nF VCC–GND + 10 µF VCC–GND near the chip |
| GND / VSS | GND rail | |
| SDA (chip pin 13) | GPIO 21 | shared with LCD |
| SCL (chip pin 12) | GPIO 22 | shared with LCD |
| A0, A1, A2 | GND (all three) | sets I²C address **0x20** |
| RESET (pin 18) | 3.3 V through 10 kΩ | 100 nF RESET→GND; never leave floating |
| GPA0 (pin 21) | Relay IN6 (K6 return pump) | 10 kΩ IN6→GND |
| GPA1 (pin 22) | Relay IN7 (K7 aerator, NC fail-safe) | 10 kΩ IN7→GND |
| GPA2 (pin 23) | Relay IN8 (K8 spare) | 10 kΩ IN8→GND; stays LOW |
| GPA3–GPA7 | not connected | |
| GPB0 (pin 1) | Sump float node | 10 kΩ to 3.3 V; 100 nF to GND; float switch between GPB0 and GND (closed when sump OK) |
| GPB1 (pin 2) | E-stop sense node | 10 kΩ to 3.3 V; 100 nF to GND; E-stop **NC2** between GPB1 and GND (closed when released) |
| GPB2–GPB7, INTA, INTB | not connected | |

**Float / E-stop logic (fail-safe):** LOW at the pin = OK (switch closed to GND). HIGH = LOW_WATER / SUMP_LOW / E_STOP_ENGAGED (switch open, wire broken or unplugged).

---

## 5. 16×2 LCD with I²C backpack

| LCD backpack | Connect to |
|---|---|
| GND | GND rail |
| VCC | **3.3 V rail first** (turn the contrast potentiometer until text shows). If the display stays blank/dim at 3.3 V, ask before switching to 5 V — SDA/SCL must never be pulled above 3.3 V |
| SDA | GPIO 21 (same node as MCP23017 SDA) |
| SCL | GPIO 22 (same node as MCP23017 SCL) |

- Address is auto-detected at **0x27** or **0x3F**. Check with the `i2c` command in the monitor after reset.
- If your backpack uses another address, put `LCD_I2C_ADDR = 0x26` (your value) in `firmware/secrets.py` and redeploy.
- After wiring: reset the board → boot line should show `lcd=0x27` (or `0x3F`), and the screen cycles 5 pages every 3 s.

---

## 6. Sensors

### 6.1 Soil probes ×4 (capacitive, 3.3 V)
Each probe: VCC → 3.3 V rail, GND → GND rail, AOUT → **10 kΩ series resistor** → ESP32 pin. Put **100 nF from the ESP32 pin to GND**.

| Zone | Probe AOUT via 10 kΩ → | Calibration command later |
|---|---|---|
| Z1 | GPIO 32 | `cal 1 <dry_raw> <wet_raw>` |
| Z2 | GPIO 33 | `cal 2 <dry_raw> <wet_raw>` |
| Z3 | GPIO 34 | `cal 3 <dry_raw> <wet_raw>` |
| Z4 | GPIO 35 | `cal 4 <dry_raw> <wet_raw>` |

### 6.2 DHT11
VCC → 3.3 V, GND → GND, DATA → GPIO 4, plus 10 kΩ DATA→3.3 V if the module has no built-in pull-up.

### 6.3 DS18B20 waterproof probe (3-wire)
VDD → 3.3 V, GND → GND, DQ → GPIO 5, plus **4.7 kΩ between DQ and 3.3 V**. Optional 100 nF VDD–GND near the probe.

### 6.4 IR sensors ×4 (active-low)
VCC → 3.3 V, GND → GND, OUT → pin:

| Zone | OUT → | Extra |
|---|---|---|
| IR1 | GPIO 25 | internal pull-up |
| IR2 | GPIO 26 | internal pull-up |
| IR3 | GPIO 27 | internal pull-up |
| IR4 | GPIO 39 | **10 kΩ from GPIO39 to 3.3 V + 100 nF GPIO39→GND** (input-only pin) |

IR is informational only (never starts pumps).

### 6.5 Rain cistern float switch (GPIO 36)
```
3.3 V ──[10 kΩ]──┬── GPIO 36
                 ├──[100 nF]── GND
                 └── float wire 1
                     float wire 2 ── GND
```
The float contact must be **closed when the float is up (water OK)** and open when down. Check with a multimeter: in the normal/up position the two float wires should show continuity.

### 6.6 Sump float switch (MCP GPB0)
Same circuit on GPB0: 3.3 V → 10 kΩ → GPB0; 100 nF GPB0→GND; float between GPB0 and GND, closed when sump OK/up.

### 6.7 E-stop feedback NC2 (MCP GPB1)
3.3 V → 10 kΩ → GPB1; 100 nF GPB1→GND; **NC2** contact between GPB1 and GND (closed when the mushroom is released, open when pressed/latched).
Use a multimeter on the 2NC switch to identify the two NC pairs: one pair (NC1) will later cut the 12 V pump/mist/return bus; the other pair (NC2) goes to GPB1.

---

## 7. Relay board (logic side first, no loads)

| Relay board | From | Pull-down |
|---|---|---|
| IN1 | ESP32 GPIO 16 | 10 kΩ IN1→GND |
| IN2 | ESP32 GPIO 17 | 10 kΩ IN2→GND |
| IN3 | ESP32 GPIO 18 | 10 kΩ IN3→GND |
| IN4 | ESP32 GPIO 19 | 10 kΩ IN4→GND |
| IN5 | ESP32 GPIO 23 | 10 kΩ IN5→GND |
| IN6 | MCP GPA0 | 10 kΩ IN6→GND |
| IN7 | MCP GPA1 (aerator NC fail-safe: energised = PAUSED) | 10 kΩ IN7→GND |
| IN8 | MCP GPA2 (spare) | 10 kΩ IN8→GND |
| VCC / coil supply | **5 V rail from the 12 V→5 V buck** (not from the ESP32 3.3 V pin) | |
| GND | GND rail (common with ESP32) | |

- Relay board must be **active-high** (HIGH at IN = relay energised). If toggling shows the opposite (relay clicks when the command is off), stop and tell me — `driver.active_high` in `config/defaults.json` needs to be flipped and the inputs need pull-ups.
- 8 relays need ~0.5 A at 5 V. Do **not** power them all from the ESP32 5 V pin through USB for long; use the 5 V buck fed from the 12 V adapter (with common GND).
- With the board in reset/boot: IN1–IN8 should all be LOW, K1–K6/K8 open, K7 de-energised (NC closed = aerator would run).

### 7.1 Load side (12 V) — wire last, power off
```
12 V adapter (+) → F0 8 A → +12 V node
+12 V node → E-stop NC1 → F2 5 A → SWITCHED BUS
SWITCHED BUS → F3 → K1 COM/NO → Pump Z1+     Pump Z1− → star GND
             → F4 → K2 COM/NO → Pump Z2+     Pump Z2− → star GND
             → F5 → K3 COM/NO → Pump Z3+     Pump Z3− → star GND
             → F6 → K4 COM/NO → Pump Z4+     Pump Z4− → star GND
             → F9 → K5 COM/NO → Mist maker + Mist −    → star GND
             → F7 → K6 COM/NO → Return pump + Return − → star GND
+12 V node → F8 2 A (ALWAYS HOT, before E-stop) → K7 COM
K7 NC (closed when de-energised) → Aerator +    Aerator − → star GND
K8 = spare, unused
+12 V node → F1 2 A → 12 V→5 V buck (≥5 A) → +5 V rail → relay VCC/JD-VCC
                                                   (ESP32 5V only via service jumper JP1, OPEN while USB connected)
```
- Star ground: PSU negative is the star point; pump/mist/aerator negatives, buck GND, relay board GND and ESP32 GND all return there.
- Fuses on the + side, as close to the source as possible; branch fuses right at the bus.
- E-stop NC1 cuts the pump/mist/return bus in hardware; the aerator branch (F8 → K7) stays powered so the aerator keeps running when the E-stop is pressed.
- Never connect mains inside the box; use a certified 12 V SELV adapter.

---

## 8. Bring-up order (do it in this order, watch `tools/monitor.py`)

**Command to watch the board:**
```powershell
.\.venv\Scripts\python.exe tools\monitor.py
```

| Step | Wire | What you should see | Expected alarms / notes |
|---|---|---|---|
| 0 | Nothing | `mode=MANUAL`, `expander: FAULT` | `IO_EXPANDER_FAULT`, `DHT_FAULT`, `TANK_TEMP_SENSOR_FAULT` — normal with nothing connected |
| 1 | ESP32 on breadboard + USB | Boot banner, telemetry every 5 s, `help` works | `IO_EXPANDER_FAULT` still |
| 2 | MCP23017 (3.3 V, GND, SDA 21, SCL 22, A0–A2→GND, RESET→10 kΩ→3.3 V, pull-ups) | `i2c` → `0x20`; `expander: OK`; `IO_EXPANDER_FAULT` clears | Now `E_STOP_ENGAGED` and `SUMP_LOW` appear because GPB1/GPB0 are pulled HIGH (open = fault) — wire step 3 to clear them |
| 3 | E-stop NC2 (released → closed to GND) + sump float (up → closed to GND) | `estop: OK  sump: OK`, alarms clear | Press E-stop → `E_STOP_ENGAGED` + `return off`; release → clears. Pull sump float wire → `SUMP_LOW` + `return off` |
| 4 | Rain float on GPIO 36 | `rain: OK` | Lift float / disconnect wire → `LOW_RAIN_WATER` + all irrigation `blocked_by=LOW_RAIN_WATER`; reconnect → clears after 5 s |
| 5 | LCD on SDA 21 / SCL 22 / 3.3 V / GND | Boot line `lcd=0x27` (or `0x3F`); 5 pages rotating; `lcd` command shows OK | Blank? turn contrast pot, run `i2c`, check address |
| 6 | DHT11 (GPIO 4), DS18B20 (GPIO 5), 4 soil probes (32–35), 4 IR (25–27, 39) | `air`, `tank`, `soil` values appear; `DHT_FAULT` and `TANK_TEMP_SENSOR_FAULT` clear after ~6–10 s; wave hand at IR → `EVENT ir.detected` | Soil shows `--` if invalid; calibrate with `cal` |
| 7 | Relay board logic side (5 V from buck, GND common, 10 kΩ pull-downs, no loads) | At reset no relays click; `run z1 5` in MANUAL clicks K1 for 5 s; `run mist 5` clicks K5; `maint` then `pause aerator 60` clicks K7 (energises), `exit-maint` releases it | Check IN1–IN8 LOW at reset (TP-04) and one-at-a-time polarity (TP-05). `run` is rejected if a hard alarm is active |
| 8 | 12 V power tree, E-stop NC1, fuses, loads in water | Pumps run from `run z1 5`; pressing E-stop stops pump/mist/return instantly while aerator continues; low water stops pumps | Do not connect loads until steps 2–7 pass. Prime pumps, check for leaks |

### Useful serial CLI commands during bring-up
`status` · `json` · `i2c` · `lcd` · `lcd page 0..4` · `lcd auto` · `run z1 5` · `run mist 5` · `stop all` · `maint` · `exit-maint` · `pause aerator 60` · `cal`

---

## 9. Troubleshooting

| Problem | Likely cause / fix |
|---|---|
| `IO_EXPANDER_FAULT` stays | MCP23017 wiring: VCC 3.3 V, GND, A0–A2 GND, RESET 10 kΩ to 3.3 V, SDA 21, SCL 22, 4.7 kΩ pull-ups; run `i2c` — must list `0x20` |
| `E_STOP_ENGAGED` or `SUMP_LOW` won't clear | GPB1/GPB0 must be pulled LOW through the closed switch to GND; an open wire or open switch reads HIGH = alarm (intended fail-safe) |
| `LOW_RAIN_WATER` with float up | Float wires on the wrong contact, or open circuit; check continuity across the two float wires while float is up |
| LCD blank / no `lcd=` at boot | Run `i2c`; check address 0x27/0x3F (override in `secrets.py`), contrast pot, SDA/SCL swapped, VCC 3.3 V |
| `DHT_FAULT` won't clear | DHT11 VCC must be 3.3 V, DATA on GPIO 4, pull-up 10 kΩ; readings every 2 s → clears after 3 good reads (~6 s) |
| `TANK_TEMP_SENSOR_FAULT` | DS18B20 3-wire (not parasite): VDD 3.3 V, GND, DQ GPIO 5, **4.7 kΩ DQ–3.3 V** |
| Soil shows `--` | Probe must be 3.3 V-powered and capacitive; check 10 kΩ series to the GPIO; raw must be 500–4000 and calibration separation ≥ 300 (`cal` command) |
| Relay clicks opposite to command | Board is active-low, not active-high; stop and report — config/pull-ups need changing before loads are connected |
| Board resets or Wi-Fi garbled when relays switch | 5 V supply sagging / buck undersized or missing bulk capacitors; use a separate 5 V ≥5 A buck, 470 µF at buck output, 100 µF at relay board |
| Only `COM1` or port busy | Close any other monitor/IDE using COM5, use a data USB cable, check CP210x driver (`tools/board_doctor.py`) |
