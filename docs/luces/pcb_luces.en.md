# Lights PCB (to order)

The same electronics as the stripboard that already works ([placa_luces.md](placa_luces.md)), but on a real PCB
of **90 × 70 mm**, 2 layers, to order from JLCPCB, PCBWay or similar. You only need to solder the parts in place.

- **File for the manufacturer:** [`pcb/mixreplay_luces_gerbers.zip`](pcb/mixreplay_luces_gerbers.zip)
- Top side view: [`pcb/pcb_luces_top.png`](pcb/pcb_luces_top.png) · bottom side: [`pcb/pcb_luces_bottom.png`](pcb/pcb_luces_bottom.png)
- Generated with `python docs/luces/src/pcb_luces.py` (it checks clearances and that all of GND is connected before writing the files).

![Top side](pcb/pcb_luces_top.png)

## What changes compared with the stripboard

| | Stripboard | PCB |
|---|---|---|
| 12 V | Off the board (Wago junctions and a separate fuse) | **Comes into the board** through a round 5.5 × 2.1 mm DC jack (centre positive), goes through a resettable fuse and is shared out to the 4 strips |
| Strips | Only the data wire left the board | **One 3-screw terminal per strip: +12 · DAT · GND**. The mating half of each strip's JST-SM connector is screwed in there (red wire +12, green/white data, white/black GND: check this on your strip) |
| 5 V | Regulator off the board, 5 V terminal | **R-78E5.0-1.0** regulator **soldered on the board** (fed from the same 12 V) |
| GND | Wires | The whole bottom side is GND (ground plane) |

Strip pins **the same as in the app** (Lights → My strips): strip 1 = GPIO 32, strip 2 = 33, strip 3 = 27, strip 4 = 14.
On the board the terminals run, left to right: 12 V DC jack · STRIP 4 · STRIP 3 · STRIP 2 · STRIP 1 (so no tracks cross).

The silkscreen has a **QR code to https://mixreplay.com** (bottom left, 22 × 22 mm with its white margin). It has been
checked to scan from the silkscreen file itself. It looks best with a green, black, blue or red mask (the ink is white):
with a white mask it would not be visible.

## 12 V power supply

Consumption (12 V WS2811 strips, 60 LED/m, about 14.4 W/m at full white):

| | Current at 12 V |
|---|---|
| 1 strip of 70 cm at full white | ≈ 0.85 A |
| 4 strips at full white | ≈ 3.4 A |
| ESP32 + regulator | ≈ 0.1-0.2 A |
| **Total, worst case** | **≈ 3.6 A (≈ 43 W)** |

With normal effects (colours, blackouts, maximum brightness below 100 %) it uses quite a bit less.

- **A 12 V / 150 W one (12.5 A) is fine**, with plenty to spare. The board's 5 A PTC fuse protects the tracks even though the
  supply can deliver much more.
- If you buy one: **12 V, 5 A (60 W)** at least, from a known brand (Mean Well or another with CE and short-circuit protection).
  - **The easiest and safest: a closed desktop power adapter** (like a laptop's), e.g. **Mean Well GST60A12**
    (12 V, 5 A) or similar. You don't touch the mains: it plugs into the wall and its round plug (5.5 × 2.1 mm, centre positive)
    goes straight into the board's DC jack.
  - If you prefer a metal-case unit: **Mean Well LRS-75-12** (6 A) or **LRS-100-12** (8.5 A). These have the
    mains on exposed terminals: they must be enclosed in a box and earthed. To bring their 12 V to the board,
    use a lead with a 5.5 × 2.1 mm male plug (centre +).
- If one day you add more or longer strips: allow **1.2 A per metre of strip** and leave a 20-30 % margin. Above 5 A
  the fuse F1 must be changed (and the board is designed for about 5 A at most).

## Parts list

| Ref. | Part | Quantity | Notes |
|---|---|---|---|
| U2 | **74AHCT125** DIP-14 | 1 | The same one as on the stripboard (with the «T») |
| — | DIP-14 socket | 1 | Notch to the **left**, as in the drawing |
| U1 | **R-78E5.0-1.0** (RECOM) or **K7805-1000R3** (Mornsun) | 1 | 12 → 5 V switching regulator, 1 A, same pinout. Pin 1 (IN) in the square pad |
| F1 | Resettable fuse (PTC) **5 A, ≥ 16 V**, radial, **leads 5.08 mm apart** | 1 | E.g. Bourns MF-RG500. The MF-R500 does not fit: its leads are 10.2 mm apart. If your strips draw little, 3 A is also fine |
| C1 | Electrolytic capacitor **100 µF, ≥ 25 V** | 1 | On the 12 V: **it must be rated 25 V or more** |
| C2, C3 | Electrolytic capacitor 100 µF (≥ 10 V) | 2 | On the 5 V, next to the ESP32 (the ones from the stripboard) |
| C4 | 100 nF ceramic capacitor | 1 | Optional but recommended, next to the chip |
| R1-R4 | 330 Ω resistor, ¼ W | 4 | The same as on the stripboard |
| J1 | Round DC jack, **5.5 × 2.1 mm** (DC-005 type), straight legs | 1 | 12 V input, centre positive |
| J2-J5 | 3-pin screw terminal, **5.08 mm** pitch | 4 | One per strip (or interlocking 2 + 3 terminals if you can only find 2-pin ones) |
| — | 1 × 19 female header strip, 2.54 mm pitch | 2 | To plug in the ESP32 (the ESP32 is not soldered) |
| — | M3 screws + standoffs | 4 | Optional (3.2 mm holes in the corners) |

**Before ordering, check your ESP32:** the two rows of pins must be **25.4 mm** apart (10 stripboard holes,
as in the current build). If your board is one of the narrow ones (22.9 mm), the spacing has to be changed in the design.

## How to order it (JLCPCB; PCBWay is the same)

1. Go to the manufacturer's website and click **«Order now» / «Quote now»** → **«Add gerber file»** and upload the file
   `docs/luces/pcb/mixreplay_luces_gerbers.zip` **as it is** (do not unzip it). Within a few seconds the board should be drawn,
   with the size **90 × 70 mm** and **2 layers**.
2. Leave everything else as default: 1.6 mm thickness, 1 oz copper, «HASL» (leaded or lead-free, either is fine), any colour.
   Minimum quantity (5 boards).
3. Do **not** tick «PCB Assembly»: you solder the parts yourself.
4. Pay and wait (a few days of manufacturing + shipping).

What's in the zip (in case the manufacturer asks): `.GTL` top copper, `.GBL` bottom copper (GND plane),
`.GTS`/`.GBS` masks, `.GTO` silkscreen (white text), `.GKO` outline, `-PTH.DRL` plated drills and `-NPTH.DRL`
the 4 screw holes.

## Assembly order (lowest to tallest)

1. Resistors R1-R4 (either way round).
2. C4 (ceramic, either way round).
3. DIP-14 socket with the **notch to the left** (without the chip yet).
4. The ESP32 female headers (fit them with the ESP32 plugged in so they end up straight, and remove it after soldering).
5. Fuse F1 (either way round).
6. Regulator U1: the side with the text facing you (bottom in the drawing), **pin 1 (IN) in the square hole**.
7. Capacitors C1, C2, C3: **long leg (+) in the square hole**, marked «+». The capacitor's stripe
   (the −) towards the other hole.
8. DC jack J1 and terminals J2-J5, with the openings **facing off the board** (up).

The ESP32 plugs in with the **USB to the left** (the silkscreen says so): the antenna sticks out slightly on the right, which is how it should be
(the antenna must not sit over copper).

## Checks before connecting anything (multimeter)

Without the ESP32, without the chip and unpowered:

| Measure | Mode | Should read |
|---|---|---|
| DC jack J1: centre (+12 V) ↔ outside (GND) | Continuity | **No beep** (if it beeps there is a short: do not power it) |
| U1 IN pin ↔ any «+12» on the terminals | Continuity | Beeps |
| U1 OUT pin ↔ «5V» pin of the ESP32 socket | Continuity | Beeps |
| U1 OUT pin ↔ GND | Continuity | No beep |
| «GND» of each terminal ↔ ESP32 «GND» pin | Continuity | Beeps |
| GPIO 32 pin of the ESP32 socket ↔ pin 9 of the DIP socket | Continuity | Beeps (likewise 33 ↔ 5, 27 ↔ 12, 14 ↔ 2) |
| DIP pin 8 ↔ «DAT» of STRIP 1 | Resistance | **≈ 330 Ω** (likewise 6 → STRIP 2, 11 → STRIP 3, 3 → STRIP 4) |

Then, with **12 V on J1** and still without the ESP32 or the chip:

| Measure (black on GND) | Should read |
|---|---|
| Any «+12» on the terminals | ~12 V |
| «5V» pin of the ESP32 socket | **5.0 V** |
| Pin 14 of the DIP socket | **5.0 V** |

If everything checks out: disconnect the 12 V, fit the 74AHCT125 (notch to the left) and the ESP32 (USB to the left), connect the strips
and apply 12 V again. To test, in the serial monitor (VS Code → PlatformIO → plug icon, or
`pio device monitor -b 115200` in a terminal inside `esp32/rkbx_lights`) type `rojo`, `verde`, `azul` and `negro` (red, green, blue, black):
every strip should change colour cleanly. `info` shows how many strips are configured and on which pins.

**Careful with the USB:** if the ESP32 is plugged into the PC by USB **and** the board has 12 V, both feed the 5V pin at once.
It's the same as on the stripboard (it works with normal DevKits, which have a diode on the USB), but to be on the
safe side, disconnect the 12 V before programming it with the board powered, or the other way round.

## Design notes

- 2.5 mm wide 12 V tracks (more than enough for what 4 strips of 70 cm draw, about 2 A at full white); fuse at the input.
- Common ground for everything: GND plane on the bottom side, joined to the terminals' GND without thermal relief (more current) and to the rest
  with relief (easier to solder).
- Data: GPIO → 74AHCT125 (at 5 V, inputs compatible with 3.3 V) → 330 Ω → terminal. 0.3 mm data tracks.
- Minimum track clearance 0.2 mm and annular rings of at least 0.35 mm: within what any cheap service manufactures.
- Not yet checked with a manufactured board.
