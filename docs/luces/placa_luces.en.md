# Stripboard for the lights' ESP32 (5 × 7 cm, 38-pin ESP32, 74AHCT125)

> Would you rather have a manufactured PCB instead of a stripboard? See [pcb_luces.md](pcb_luces.md).

A simple **5 × 7 cm** board with the **38-pin ESP32 DevKit** and a **74AHCT125** chip as the level shifter
(3.3 V → 5 V). The strips stay off the board: **only the data lines leave this board**. Nothing goes under the
ESP32.

- Wiring diagram: [`esquema_luces.png`](esquema_luces.png) (and `.svg`)
- Board seen from above and from below: [`placa_luces.png`](placa_luces.png) (and `.svg`)
- The images are generated with `python docs/luces/src/placa_luces.py`.

![Wiring diagram](esquema_luces.png)

![Stripboard](placa_luces.png)

**To try it first with a single strip** (strip 2, pin 33): [`placa_luces_t2.png`](placa_luces_t2.png) (generated with `PLACA_SOLO=T2 python docs/luces/src/placa_luces.py`).

**Why the 74AHCT125 and not the I2C module (seen in practice):** the I2C module (BSS138) is meant for
slow buses. At the strips' 800 kHz its output never got up to 5 V (about 2.5 V was measured) and the strips
flickered or stayed white. The 74AHCT125 drives the signal up and down firmly and is the usual choice
for LED strips.

## 1. Overall layout

```
Supply +12 V ── F1 (5 A) ── +12 V junction ─┬─ +12 V of strips 1, 2, 3, 4
                                            └─ regulator IN+
Supply GND ──────────────── GND junction ───┬─ GND of strips 1, 2, 3, 4
                                            └─ regulator IN−
Regulator OUT+ (5 V) ── 5 V terminal «+5V»     Regulator OUT− ── 5 V terminal «GND»

Board: data terminal T1 → DIN strip 1 · T2 → DIN strip 2 · T3 → DIN strip 3 · T4 → DIN strip 4
```

Strip pins **as already set in the app** (Lights → My strips): strip 1 = **32**, strip 2 = **33**,
strip 3 = **27**, strip 4 = **14**. Nothing needs changing in the app.

## 2. Parts list

| Part | Qty | Notes |
|---|---|---|
| **5 × 7 cm** perfboard (18 × 24 holes), individual pads | 1 | |
| 1×19 female header strip | 2 | ESP32 sockets |
| **74AHCT125** in DIP-14 (or 74HCT125; **with the T**) | 1 | |
| DIP-14 socket | 1 | |
| **330 Ω** resistor (orange-orange-brown) | 4 | Laid flat |
| **100 µF electrolytic capacitor, 10 V or more** | 2 | C3a and C3b |
| 100 nF ceramic capacitor («104») | 1 | C4, **optional** |
| 2-pin screw terminal, 5.08 mm pitch | 1 | 5 V terminal |
| 4-pin screw terminal, **2.54 mm pitch** | 1 | Data terminal. If you don't have one: male pins + dupont |
| Thin **insulated** wire (wire-wrap or network cable) | ~30 cm | The 4 wires from the pins to the chip |
| Solid wire or cut resistor legs | — | Tracks underneath |
| Off the board: 5 A slow-blow fuse, 2 junctions (Wago or terminal block), 12 → 5 V regulator | | As before |

## 3. How to read the holes

Hole = **row (A–X, top to bottom) + column (1–18)**, looking at the board **from above** with the ESP32's
USB **facing down** and the ESP32 on the right. From below it is mirrored (the drawing on the right already
is). The terminals are called «5 V terminal» and «data terminal» (not to be confused with the holes).

Easy reference: column **8** is the row of ESP32 pins labelled `3V3 EN VP VN 34 35 32 33 25 26
27 14 12 GND 13 SD2 SD3 CMD 5V`; row **G** is the one with pin **32**.

## 4. Where each part goes

| Part | Holes |
|---|---|
| Left ESP32 socket | column **8**, rows A–S (3V3 at A8 … 5V at S8) |
| Right ESP32 socket | column **18**, rows A–S |
| 74AHCT125 socket, **notch facing DOWN** | columns **2** and **5**, rows **H–N**; **pin 1 at N5** |
| R1 (strip 1), laid flat | C1 – G1 |
| R2 (strip 2), laid flat | C2 – G2 |
| R3 (strip 3), laid flat | C6 – G6 |
| R4 (strip 4), laid flat | C7 – G7 |
| Data terminal (4 pins, 2.54 mm), opening towards the top edge | T1 **A1**, T2 **A2**, T3 **A3**, T4 **A4** |
| 5 V terminal (2 pins, 5.08 mm), opening towards the bottom edge | GND **W5**, +5V **W7** |
| C4 100 nF (optional) | O5 – O7 |
| C3b 100 µF | **− at Q5**, + at Q7 |
| C3a 100 µF | **− at T5**, + at T7 |

74AHCT125 pins on the board (with the notch facing down, pin 1 ends up bottom right):

| Column 2 | | Column 5 | |
|---|---|---|---|
| H2 | 8 · 3Y (strip 2 output) | H5 | 7 · GND |
| I2 | 9 · 3A (strip 2 input) | I5 | 6 · 2Y (strip 3 output) |
| J2 | 10 · 3OE → GND | J5 | 5 · 2A (strip 3 input) |
| K2 | 11 · 4Y (strip 1 output) | K5 | 4 · 2OE → GND |
| L2 | 12 · 4A (strip 1 input) | L5 | 3 · 1Y (strip 4 output) |
| M2 | 13 · 4OE → GND | M5 | 2 · 1A (strip 4 input) |
| N2 | 14 · VCC → 5 V | N5 | 1 · 1OE → GND |

## 5. Wires and tracks underneath

**The 4 insulated wires** (underneath, from one pin's solder joint to the other's):

| Wire | From (ESP32 pin) | To (chip pin) |
|---|---|---|
| Strip 1 | **G8** (pin 32) | **L2** (pin 12, 4A) |
| Strip 2 | **H8** (pin 33) | **I2** (pin 9, 3A) |
| Strip 3 | **K8** (pin 27) | **J5** (pin 5, 2A) |
| Strip 4 | **L8** (pin 14) | **M5** (pin 2, 1A) |

**Tracks** (with wire or cut legs, hole to hole):

| What | Tracks |
|---|---|
| Strip 1 | K2–K1 and column 1 from K1 to G1 (R1) · C1–A1 (terminal T1) |
| Strip 2 | H2–G2 (R2) · C2–A2 (terminal T2) |
| Strip 3 | I5–I6 and column 6 from I6 to G6 (R3) · C6–B6, row B from B6 to B3, B3–A3 (terminal T3) |
| Strip 4 | L5–L7 and column 7 from L7 to G7 (R4) · C7–A7, row A from A7 to A4 (terminal T4) |
| GND under the chip | column 4 from H4 to N4 · H5–H4 · K5–K4 · N5–N4 · J2–J3–J4 · M2–M3–M4 |
| GND to the ESP32 and the terminal | row N from N5 to N8 (ESP32 GND) · column 5 from N5 to W5 (5 V terminal, GND) |
| +5 V | column 2 from N2 to X2 · row X from X2 to X7 · column 7 from X7 to O7 · S7–S8 (ESP32 5V pin) |

The tracks in the chip area (column 4, J3 and M3) run underneath, so they can be done before or after the socket. Only if you pass a wire through those holes from above, do it first: once the socket is in, they are covered from above.

**Watch the solder on these neighbouring holes:**
- **A7 and B7** (strip 4 track) are next to the ESP32's **A8 (3V3)** and **B8 (EN)**.
- **K7 and L7** (strip 4 track) are next to **K8 (27)** and **L8 (14)**.
- **N7** (GND) is next to **O7** (+5 V).

## 6. Soldering order

1. Tracks in the chip area (column 4 from H to N, J3, M3), if you make them with wire passed from above.
2. Chip socket (**notch facing down**) and the ESP32 female headers (with the ESP32 plugged in).
3. Flat resistors and their tracks to the data terminal.
4. GND and +5 V tracks.
5. C3a, C3b (**short leg / stripe = −, in column 5**) and C4 if you have it.
6. Terminals.
7. The 4 insulated wires.

## 7. Multimeter checks (without the chip or the ESP32 fitted)

**With nothing plugged in** (continuity, the beeping mode):

1. **W7 ↔ W5** (+5 V to GND): must not beep (a very short beep from the capacitors is normal).
2. **GND**: W5, N8, H5, N5, J2, M2 and K5 beep.
3. **+5 V**: W7, S8 and N2 beep.
4. **Wires**: G8↔L2, H8↔I2, K8↔J5, L8↔M5 beep, and do not beep with each other.
5. **Resistors** (in Ω): K2↔terminal T1, H2↔T2, I5↔T3 and L5↔T4 read ≈ 330.
6. **A8 (3V3) and B8 (EN)** do not beep with anything on the board.

**With the supply plugged in** (V⎓, black probe on W5), without the chip or the ESP32: **5.0–5.1 V** at W7, S8 and N2.

**First power-up:**
1. Unplug, fit the **74AHCT125** (notch down, pin 1 at N5) and the **ESP32** (USB down).
2. Plug in: **A8 (3V3)** ≈ 3.3 V and **N2** ≈ 5 V.
3. Before connecting each strip, check its data wire: it beeps with **DIN** and **not** with **+12V**.
4. Connect one strip, type `rojo` in the serial monitor and it should turn fully red.

## 8. Notes

- The chip runs at **5 V** (pin 14), not 3.3 V: that way its outputs give the strips 5 V and its inputs
  understand the ESP32's 3.3 V.
- The 4 OE pins (1, 4, 10 and 13) go to GND: that way the 4 outputs are always enabled.
- If you use fewer than 4 strips, the remaining channels can be left without a strip; that's fine.
- USB and 5 V at the same time: on most DevKits this is fine; if yours has no diode on the USB,
  disconnect the 5 V terminal to program it.
- Current draw: the strips are powered from the junctions; less than 0.5 A goes through the board.
