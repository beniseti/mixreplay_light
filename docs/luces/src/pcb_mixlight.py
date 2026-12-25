"""PCB del controlador Mixlight (versión para fabricar y montar en JLCPCB).

Uso:  python docs/luces/src/pcb_mixlight.py
Salida: docs/luces/pcb/historico/  (gerbers/*, mixlight_controlador_gerbers.zip, *_bom.csv, *_cpl.csv, vistas SVG)

Decisión del usuario (15 diciembre 2026): módulo ESP32-WROOM-32E soldado (sin DevKit), USB-C con
conversor CH340C y reinicio automático (se programa enchufándolo al PC, como un DevKit), regulador
3,3 V AMS1117 y 74AHCT125 en SOIC-14. Se mantienen: 12 V por borna con fusible PTC, R-78E5.0 para 5 V
y una borna +12 V · DATOS · GND por tira. Pines: tira 1 = GPIO 32, 2 = 33, 3 = 27, 4 = 14 (como en la app).

Huellas tomadas de la librería oficial de KiCad (posiciones de pads): RF_Module/ESP32-WROOM-32E,
Connector_USB/USB_C_Receptacle_HRO_TYPE-C-31-M-12, Package_SO/SOIC-16 (y SOIC-14 con el mismo paso),
Package_TO_SOT_SMD/SOT-223-3_TabPin2 y SOT-23; 0805 y SMA estándar.

Coordenadas en mm, origen arriba a la izquierda, y hacia abajo (en los Gerbers se invierte).
Las pistas las traza un enrutador propio en rejilla (A*, dos caras, vías) y después se comprueba todo:
separaciones exactas entre cobre, que cada red quede unida y que el plano de GND (cara de abajo) no se parta.
"""
from __future__ import annotations

import csv
import heapq
import math
import zipfile
from pathlib import Path

import numpy as np
from scipy import ndimage

OUT = Path(__file__).resolve().parents[1] / "pcb" / "historico"
NAME = "mixlight_controlador"
W, H = 90.0, 70.0
CLR = 0.2              # separación mínima entre cobre de redes distintas
EDGE = 0.4             # cobre a borde de placa
VIA_D, VIA_DRILL = 0.6, 0.3
PLANE_CLR = 0.25

PADS = []     # dict(ref, pin, net, x, y, w, h, shape: rect|circle|oval, drill, slot, layers, solid)
TRACKS = []   # dict(layer, net, w, pts)
NPTH = []     # (x, y, d)
SILK = []
PARTS = {}    # ref -> dict(x, y, rot, value, footprint, mpn, smd)
KEEPOUT = [(50.3, 63.0, 69.7, H)]   # antena del ESP32: sin cobre en ninguna cara


def part(ref, x, y, rot, value, footprint, mpn="", smd=True):
    PARTS[ref] = dict(x=x, y=y, rot=rot, value=value, footprint=footprint, mpn=mpn, smd=smd)


def tf(x0, y0, rot, lx, ly):
    """Local (huella de KiCad, y hacia abajo) → placa. rot en grados, sentido horario en pantalla."""
    r = rot % 360
    if r == 0:
        return x0 + lx, y0 + ly
    if r == 90:
        return x0 - ly, y0 + lx
    if r == 180:
        return x0 - lx, y0 - ly
    if r == 270:
        return x0 + ly, y0 - lx
    raise ValueError(rot)


def smd(ref, pin, net, x, y, w, h):
    PADS.append(dict(ref=ref, pin=str(pin), net=net, x=x, y=y, w=w, h=h, shape="rect", drill=0,
                     slot=None, layers=("top",), solid=False))


def tht(ref, pin, net, x, y, d, drill, shape="circle", solid=False, w=None, h=None, slot=None):
    PADS.append(dict(ref=ref, pin=str(pin), net=net, x=x, y=y, w=w or d, h=h or d, shape=shape, drill=drill,
                     slot=slot, layers=("top", "bottom"), solid=solid))


def via(net, x, y, solid=True):
    PADS.append(dict(ref="VIA", pin="", net=net, x=x, y=y, w=VIA_D, h=VIA_D, shape="circle", drill=VIA_DRILL,
                     slot=None, layers=("top", "bottom"), solid=solid))


def place(ref, x0, y0, rot, pads):
    """pads: [(pin, net, lx, ly, w, h)] en coordenadas de la huella."""
    for pin, net, lx, ly, w, h in pads:
        x, y = tf(x0, y0, rot, lx, ly)
        if rot % 180:
            w, h = h, w
        smd(ref, pin, net, x, y, w, h)


def track(layer, net, w, *pts):
    TRACKS.append(dict(layer=layer, net=net, w=w, pts=[tuple(p) for p in pts]))


def sline(w, *pts):
    SILK.append(("line", list(pts), w))


def srect(x1, y1, x2, y2, w=0.15):
    sline(w, (x1, y1), (x2, y1), (x2, y2), (x1, y2), (x1, y1))


def stext(x, y, s, size=1.0, anchor="middle"):
    SILK.append(("text", x, y, s, size, anchor))


# ============================================================================ componentes
# --- bornas (paso 5,08) y entrada de 12 V ------------------------------------------------
TY = 5.0


def terminal(ref, xs, nets, labels, title):
    for i, (x, n) in enumerate(zip(xs, nets)):
        tht(ref, i + 1, n, x, TY, 2.5, 1.3, shape="rect" if i == 0 else "circle", solid=(n == "GND"))
    srect(xs[0] - 2.54, 1.4, xs[-1] + 2.54, 9.0)
    for x, lab in zip(xs, labels):
        stext(x, 8.2, lab, 0.8)
    stext((xs[0] + xs[-1]) / 2, 0.9, title, 0.8)
    part(ref, sum(xs) / len(xs), TY, 0, f"Borna {len(xs)} polos paso 5,08 mm",
         f"TerminalBlock_P5.08mm_1x0{len(xs)}", f"KF128-5.08-{len(xs)}P", smd=False)


# Entrada de 12 V: conector DC redondo 5,5 × 2,1 mm, centro positivo (decisión del usuario, 16 diciembre 2026:
# solo el jack, sin borna). Huella BarrelJack_Horizontal de KiCad, boca hacia el borde de arriba.
JX, JY = 8.0, 13.8
for pin, net, lx, ly, w, h, slot_along in ((1, "12V_IN", 0, 0, 3.5, 3.5, "x"), (2, "GND", -6.0, 0, 3.5, 3.0, "x"),
                                           (3, "GND", -3.0, 4.7, 3.4, 3.5, "y")):
    x, y = tf(JX, JY, 90, lx, ly)
    tht("J1", pin, net, x, y, 0, 1.0, shape="rect", solid=(net == "GND"), w=w, h=h, slot=3.0)
srect(JX - 4.6, 0.2, JX + 4.6, JY + 0.9)
stext(JX, 16.0, "12V DC  + CENTRO", 0.7)
part("J1", JX, JY, 90, "Conector DC 5,5 x 2,1 mm 5 A", "BarrelJack_Horizontal", "DC-005-5A-2.0", smd=False)
STRIPS = [("J2", 22.0, 4, 14), ("J3", 39.5, 3, 27), ("J4", 57.0, 2, 33), ("J5", 74.5, 1, 32)]
for ref, x0, tira, gpio in STRIPS:
    terminal(ref, [x0, x0 + 5.08, x0 + 10.16], ["12V", f"T{tira}", "GND"], ["+12", "DAT", "GND"],
             f"TIRA {tira} GPIO{gpio}")

tht("F1", 1, "12V_IN", 15.5, 15.0, 2.0, 1.0)
tht("F1", 2, "12V", 15.5, 9.92, 2.0, 1.0)
srect(14.0, 8.5, 17.0, 16.4)
stext(15.5, 7.4, "F1", 0.8)
part("F1", 15.5, 12.46, 90, "Fusible PTC 5 A 16 V radial", "Fuse_Radial_P5.08mm", "MF-R500", smd=False)

tht("U1", 1, "12V", 6.0, 22.0, 1.8, 1.0, shape="rect")
tht("U1", 2, "GND", 8.54, 22.0, 1.8, 1.0)
tht("U1", 3, "5V_R", 11.08, 22.0, 1.8, 1.0)
srect(2.8, 20.2, 14.3, 25.0)
# U1: K7805M-1000R3 (JETEKPS), mismo patillaje que el R-78E (1 Vin, 2 GND, 3 Vout) y unas 3 veces más barato en JLCPCB
stext(8.54, 26.2, "U1 R-78E5.0", 0.8)
part("U1", 8.54, 22.0, 0, "Regulador 5 V 1 A", "SIP-3_P2.54mm", "K7805M-1000R3", smd=False)

# C1: electrolítico SMD 100 µF 25 V, 6,3 × 7,7 mm (elegido por el usuario en JLCPCB; huella CP_Elec_6.3x7.7)
place("C1", 21.5, 19.0, 0, [(1, "12V", -2.7, 0, 3.5, 1.6), (2, "GND", 2.7, 0, 3.5, 1.6)])
part("C1", 21.5, 19.0, 0, "100uF 25V electrolítico SMD", "CP_Elec_6.3x7.7", "")
srect(18.2, 15.7, 24.8, 22.3)
stext(17.6, 17.4, "+", 0.9)
stext(21.5, 23.3, "C1", 0.8)

# --- resistencias de 330 de los datos (0805 en vertical) -------------------------------------
R0805 = [(1, None, 0.0, -0.95, 1.35, 1.0), (2, None, 0.0, 0.95, 1.35, 1.0)]


def r0805(ref, x, y, rot, n1, n2, value, mpn=""):
    place(ref, x, y, rot, [(1, n1, -0.95, 0, 1.0, 1.35), (2, n2, 0.95, 0, 1.0, 1.35)])
    part(ref, x, y, rot, value, "R_0805" if ref[0] == "R" else "C_0805", mpn)
    stext(x + (1.9 if rot % 180 else 0), y + (0 if rot % 180 else -1.6), ref, 0.7,
          anchor="start" if rot % 180 else "middle")


RX = {4: 27.08, 3: 44.58, 2: 62.08, 1: 79.58}
for tira, x in RX.items():
    r0805(f"R{tira}", x, 16.0, 90, f"T{tira}", f"T{tira}_OUT", "330R 1%")

# --- ESP32-WROOM-32E (girado 180°: antena en el borde de abajo) ------------------------------
CX, CY = 60.0, 57.25
ESP_PINS = {1: "GND", 2: "3V3", 3: "EN", 8: "T1_IN", 9: "T2_IN", 12: "T3_IN", 13: "T4_IN", 15: "GND",
            25: "IO0", 34: "TXD", 35: "RXD", 38: "GND"}
esp = []
for k in range(1, 15):
    esp.append((k, -8.75, -5.26 + 1.27 * (k - 1), 1.5, 0.9))
for k in range(15, 25):
    esp.append((k, -5.715 + 1.27 * (k - 15), 12.5, 0.9, 1.5))
for k in range(25, 39):
    esp.append((k, 8.75, 11.25 - 1.27 * (k - 25), 1.5, 0.9))
for k, lx, ly, w, h in esp:
    x, y = tf(CX, CY, 180, lx, ly)
    smd("U5", k, ESP_PINS.get(k, f"NC_U5_{k}"), x, y, w, h)
ex, ey = tf(CX, CY, 180, -1.5, 2.46)
smd("U5", 39, "GND", ex, ey, 3.7, 3.7)
for dx in (-0.9, 0.9):
    for dy in (-0.9, 0.9):
        via("GND", ex + dx, ey + dy)
part("U5", CX, CY, 180, "ESP32-WROOM-32E 4 MB", "ESP32-WROOM-32E", "ESP32-WROOM-32E-N4")
srect(CX - 9, CY - 12.75, CX + 9, CY + 12.75)
stext(CX, 50.0, "ESP32-WROOM-32E", 1.0)
stext(CX, 66.2, "ANTENA", 0.9)

# --- 74AHCT125 (SOIC-14) ----------------------------------------------------------------------
U2X, U2Y = 80.0, 40.0
U2N = {1: "GND", 2: "T3_IN", 3: "T3_OUT", 4: "GND", 5: "T4_IN", 6: "T4_OUT", 7: "GND",
       8: "T1_OUT", 9: "T1_IN", 10: "GND", 11: "T2_OUT", 12: "T2_IN", 13: "GND", 14: "5V"}
soic14 = [(k, U2N[k], -2.475, -3.81 + 1.27 * (k - 1), 1.95, 0.6) for k in range(1, 8)]
soic14 += [(k, U2N[k], 2.475, 3.81 - 1.27 * (k - 8), 1.95, 0.6) for k in range(8, 15)]
place("U2", U2X, U2Y, 0, soic14)
part("U2", U2X, U2Y, 0, "74AHCT125 (4 búferes, 5 V)", "SOIC-14_3.9x8.7mm_P1.27mm", "74AHCT125D")
srect(U2X - 1.95, U2Y - 4.5, U2X + 1.95, U2Y + 4.5)
SILK.append(("circle", U2X - 1.2, U2Y - 3.7, 0.25, 0.15))
stext(U2X, U2Y - 5.5, "U2", 0.8)
r0805("C5", 85.0, 35.6, 90, "5V", "GND", "100nF")

# --- USB-C (HRO TYPE-C-31-M-12), boca hacia el borde izquierdo -------------------------------
UX0, UY0, UROT = 2.9, 40.0, 90       # local v=+2,9 queda en el borde de la placa
usb = [("A1", "GND", -3.25, 0.6), ("A4", "VBUS", -2.45, 0.6), ("B8", "NC_SBU2", -1.75, 0.3),
       ("A5", "CC1", -1.25, 0.3), ("B7", "D-", -0.75, 0.3), ("A6", "D+", -0.25, 0.3),
       ("A7", "D-", 0.25, 0.3), ("B6", "D+", 0.75, 0.3), ("A8", "NC_SBU1", 1.25, 0.3),
       ("B5", "CC2", 1.75, 0.3), ("A9", "VBUS", 2.45, 0.6), ("A12", "GND", 3.25, 0.6)]
place("J6", UX0, UY0, UROT, [(p, n, u, -4.045, w, 1.45) for p, n, u, w in usb])
for u, v, w, h, sl in ((-4.32, -3.13, 1.0, 2.1, 1.7), (-4.32, 1.05, 1.0, 1.6, 1.2),
                       (4.32, -3.13, 1.0, 2.1, 1.7), (4.32, 1.05, 1.0, 1.6, 1.2)):
    x, y = tf(UX0, UY0, UROT, u, v)
    tht("J6", "SH", "GND", x, y, 0, 0.6, shape="oval", solid=True, w=h, h=w, slot=sl)
for u in (-2.89, 2.89):
    NPTH.append(tf(UX0, UY0, UROT, u, -2.6) + (0.65,))
part("J6", UX0, UY0, UROT, "USB-C 16 pines (solo USB 2.0)", "USB_C_Receptacle_HRO_TYPE-C-31-M-12",
     "TYPE-C-31-M-12")
stext(4.5, 46.6, "USB", 0.9)


def U(u, v):
    return tf(UX0, UY0, UROT, u, v)


SW = 0.15   # pistas finas solo junto a los pads de 0,5 mm del USB-C
track("top", "D-", SW, U(-0.75, -4.6), U(-0.75, -4.95), U(-1.15, -5.35), U(-1.15, -6.9), U(0.65, -6.9),
      U(0.65, -5.35), U(0.25, -4.95), U(0.25, -4.6))
track("top", "CC1", SW, U(-1.25, -4.6), U(-1.25, -4.95), U(-1.7, -5.4), U(-1.7, -7.6))
track("top", "D+", SW, U(-0.25, -4.6), U(-0.25, -6.0))
via("D+", *U(-0.25, -6.0), solid=False)
track("top", "D+", SW, U(0.75, -4.6), U(0.75, -4.95), U(1.15, -5.35), U(1.15, -7.6))
via("D+", *U(1.15, -7.6), solid=False)
track("bottom", "D+", 0.25, U(-0.25, -6.0), U(-0.25, -7.6), U(1.15, -7.6))
track("top", "CC2", SW, U(1.75, -4.6), U(1.75, -8.0))
for u, sh in ((-3.25, -4.32), (3.25, 4.32)):
    track("top", "GND", 0.5, U(u, -4.3), U(sh, -3.13))
track("top", "VBUS", 0.5, U(-2.45, -4.6), U(-2.45, -5.0), U(-2.6, -5.8))
via("VBUS", *U(-2.6, -5.8), solid=False)
track("top", "VBUS", 0.5, U(2.45, -4.6), U(2.45, -5.0), U(2.6, -5.8))
via("VBUS", *U(2.6, -5.8), solid=False)
r0805("R8", 12.6, 36.6, 0, "CC1", "GND", "5.1k 1%")
r0805("R9", 12.6, 44.2, 0, "CC2", "GND", "5.1k 1%")

# --- diodos (SMA) y regulador de 3,3 V -----------------------------------------------------
def sma(ref, x, y, rot, anode, cathode):
    place(ref, x, y, rot, [(1, cathode, -2.0, 0, 2.4, 1.7), (2, anode, 2.0, 0, 2.4, 1.7)])
    part(ref, x, y, rot, "Diodo Schottky 40 V 1 A", "D_SMA", "SS14")
    cx, cy = tf(x, y, rot, -3.6, 0)
    stext(cx, cy - 1.4 if rot % 180 == 0 else cy, ref, 0.7)


sma("D1", 14.5, 49.5, 90, "VBUS", "5V")        # USB → 5 V
sma("D2", 15.0, 27.0, 0, "5V_R", "5V")        # R-78E → 5 V (no se alimentan entre sí)
place("U3", 22.0, 34.0, 0, [(1, "GND", -3.15, -2.3, 2.0, 1.5), (2, "3V3", -3.15, 0, 2.0, 1.5),
                           (3, "5V", -3.15, 2.3, 2.0, 1.5), ("4", "3V3", 3.15, 0, 2.0, 3.8)])
part("U3", 22.0, 34.0, 0, "Regulador 3,3 V 1 A", "SOT-223-3_TabPin2", "AMS1117-3.3")
srect(18.0, 30.5, 26.0, 37.5)
stext(22.0, 29.5, "U3 3V3", 0.7)
r0805("C2", 15.0, 33.6, 90, "5V", "GND", "10uF")
r0805("C3", 28.4, 34.0, 90, "3V3", "GND", "10uF")

# --- CH340C (SOIC-16): USB ↔ serie ---------------------------------------------------------
U4X, U4Y = 26.0, 48.0
U4N = {1: "GND", 2: "TXD", 3: "RXD", 4: "3V3", 5: "D+", 6: "D-", 13: "DTR", 14: "RTS", 16: "3V3"}
soic16 = [(k, U4N.get(k, f"NC_U4_{k}"), -2.475, -4.445 + 1.27 * (k - 1), 1.95, 0.6) for k in range(1, 9)]
soic16 += [(k, U4N.get(k, f"NC_U4_{k}"), 2.475, 4.445 - 1.27 * (k - 9), 1.95, 0.6) for k in range(9, 17)]
place("U4", U4X, U4Y, 90, soic16)
part("U4", U4X, U4Y, 90, "Conversor USB-serie (sin cristal)", "SOIC-16_3.9x9.9mm_P1.27mm", "CH340C")
srect(U4X - 5.0, U4Y - 1.95, U4X + 5.0, U4Y + 1.95)
SILK.append(("circle", U4X + 4.2, U4Y - 1.2, 0.25, 0.15))
stext(U4X, U4Y, "CH340C", 0.7)
r0805("C6", 33.0, 51.5, 90, "3V3", "GND", "100nF")

# --- reinicio automático (como un DevKit): DTR/RTS → EN / IO0 --------------------------------
def sot23(ref, x, y, rot, b, e, c):
    place(ref, x, y, rot, [(1, b, -0.9375, -0.95, 1.475, 0.6), (2, e, -0.9375, 0.95, 1.475, 0.6),
                           (3, c, 0.9375, 0, 1.475, 0.6)])
    part(ref, x, y, rot, "Transistor NPN", "SOT-23", "MMBT3904")
    stext(x, y - 2.0, ref, 0.7)


sot23("Q1", 40.0, 63.0, 0, "Q1B", "RTS", "EN")
sot23("Q2", 44.0, 41.5, 0, "Q2B", "DTR", "IO0")
r0805("R5", 36.0, 63.0, 90, "DTR", "Q1B", "10k")
r0805("R6", 40.0, 41.5, 90, "RTS", "Q2B", "10k")
r0805("R7", 73.0, 57.0, 90, "3V3", "EN", "10k")
r0805("C8", 75.6, 57.0, 90, "EN", "GND", "1uF")
r0805("C4", 73.0, 62.0, 90, "3V3", "GND", "10uF")
r0805("C7", 75.6, 62.0, 90, "3V3", "GND", "100nF")

# --- agujeros M3 ----------------------------------------------------------------------------
for x, y in ((3.5, 66.5), (86.5, 66.5), (86.5, 21.0), (3.5, 29.0)):
    NPTH.append((x, y, 3.2))
    SILK.append(("circle", x, y, 2.9, 0.15))

# ============================================================================ pistas fijas
P12 = 2.5
track("top", "12V_IN", P12, (JX, JY), (15.5, 15.0))
track("top", "12V", P12, (15.5, 9.92), (15.5, 10.5), (74.5, 10.5))
for ref, x0, tira, gpio in STRIPS:
    track("top", "12V", 2.0, (x0, TY), (x0, 10.5))
track("top", "12V", 1.5, (18.0, 10.5), (18.0, 18.2), (6.0, 18.2), (6.0, 22.0))
track("top", "12V", 1.5, (18.0, 18.2), (18.0, 19.0))
for tira, x in RX.items():
    track("bottom", f"T{tira}", 0.5, (x, TY), (x, 13.3))
    via(f"T{tira}", x, 13.3, solid=False)
    track("top", f"T{tira}", 0.4, (x, 13.3), (x, 15.05))


# ============================================================================ geometría exacta
def seg_dist(p, q, a, b):
    def pt_seg(c, s1, s2):
        dx, dy = s2[0] - s1[0], s2[1] - s1[1]
        L = dx * dx + dy * dy
        t = 0.0 if L == 0 else max(0.0, min(1.0, ((c[0] - s1[0]) * dx + (c[1] - s1[1]) * dy) / L))
        return math.hypot(c[0] - s1[0] - t * dx, c[1] - s1[1] - t * dy)

    def cross(o, a1, b1):
        return (a1[0] - o[0]) * (b1[1] - o[1]) - (a1[1] - o[1]) * (b1[0] - o[0])

    d1, d2, d3, d4 = cross(a, b, p), cross(a, b, q), cross(p, q, a), cross(p, q, b)
    if ((d1 > 0) != (d2 > 0)) and ((d3 > 0) != (d4 > 0)) and d1 and d2 and d3 and d4:
        return 0.0
    return min(pt_seg(p, a, b), pt_seg(q, a, b), pt_seg(a, p, q), pt_seg(b, p, q))


def shape_of(p):
    """('rect', cx, cy, hw, hh) o ('seg', a, b, r)."""
    if p["shape"] == "circle":
        return ("seg", (p["x"], p["y"]), (p["x"], p["y"]), p["w"] / 2)
    return ("rect", p["x"], p["y"], p["w"] / 2, p["h"] / 2)


def rect_edges(r):
    _, cx, cy, hw, hh = r
    c = [(cx - hw, cy - hh), (cx + hw, cy - hh), (cx + hw, cy + hh), (cx - hw, cy + hh)]
    return [(c[i], c[(i + 1) % 4]) for i in range(4)]


def inside(r, p):
    return abs(p[0] - r[1]) <= r[3] and abs(p[1] - r[2]) <= r[4]


def dist(s1, s2):
    if s1[0] == "seg" and s2[0] == "seg":
        return seg_dist(s1[1], s1[2], s2[1], s2[2]) - s1[3] - s2[3]
    if s1[0] == "rect" and s2[0] == "rect":
        gx = abs(s1[1] - s2[1]) - s1[3] - s2[3]
        gy = abs(s1[2] - s2[2]) - s1[4] - s2[4]
        return math.hypot(max(gx, 0), max(gy, 0)) if (gx > 0 or gy > 0) else min(gx, gy)
    if s1[0] == "seg":
        s1, s2 = s2, s1
    if inside(s1, s2[1]) or inside(s1, s2[2]):
        return -1.0
    return min(seg_dist(s2[1], s2[2], a, b) for a, b in rect_edges(s1)) - s2[3]


def copper(layer):
    """Lista (net, shape, origen) del cobre de una cara."""
    out = []
    for p in PADS:
        if layer in p["layers"]:
            out.append((p["net"], shape_of(p), p))
    for t in TRACKS:
        if t["layer"] == layer:
            for a, b in zip(t["pts"], t["pts"][1:]):
                out.append((t["net"], ("seg", a, b, t["w"] / 2), t))
    return out


def bbox(s):
    if s[0] == "rect":
        return s[1] - s[3], s[2] - s[4], s[1] + s[3], s[2] + s[4]
    (ax, ay), (bx, by), r = s[1], s[2], s[3]
    return min(ax, bx) - r, min(ay, by) - r, max(ax, bx) + r, max(ay, by) + r


def free_spot(shape, net, layers, clear=CLR):
    if not all(EDGE <= v for v in bbox(shape)[:2]) or bbox(shape)[2] > W - EDGE or bbox(shape)[3] > H - EDGE:
        return False
    for kx1, ky1, kx2, ky2 in KEEPOUT:
        b = bbox(shape)
        if b[2] > kx1 and b[0] < kx2 and b[3] > ky1 and b[1] < ky2:
            return False
    for x, y, d in NPTH:
        if dist(shape, ("seg", (x, y), (x, y), d / 2)) < 0.3:
            return False
    for layer in layers:
        for n, s, _ in copper(layer):
            if n != net and dist(shape, s) < clear:
                return False
    return True


# --- vías de GND junto a cada pad SMD de GND (unen con el plano de abajo) --------------------
def add_gnd_vias():
    for p in [q for q in PADS if q["net"] == "GND" and q["layers"] == ("top",)]:
        if p["ref"] == "U5" and p["pin"] == "39" or p["ref"] == "J6":
            continue
        done = False
        hw, hh = p["w"] / 2, p["h"] / 2
        dirs = [(1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (-1, 1), (1, -1), (-1, -1)]
        # primero en la dirección del lado largo del pad (hacia fuera del componente)
        cx, cy = PARTS[p["ref"]]["x"], PARTS[p["ref"]]["y"]
        dirs.sort(key=lambda d: -((p["x"] - cx) * d[0] + (p["y"] - cy) * d[1]))
        for extra in (0.55, 0.8, 1.1, 1.5, 2.0, 2.6):
            for dx, dy in dirs:
                vx = p["x"] + dx * (hw + extra + VIA_D / 2) / max(1, abs(dx) + abs(dy) - 0.3)
                vy = p["y"] + dy * (hh + extra + VIA_D / 2) / max(1, abs(dx) + abs(dy) - 0.3)
                vs = ("seg", (vx, vy), (vx, vy), VIA_D / 2)
                st = ("seg", (p["x"], p["y"]), (vx, vy), 0.2)
                if free_spot(vs, "GND", ("top", "bottom")) and free_spot(st, "GND", ("top",)):
                    via("GND", vx, vy)
                    track("top", "GND", 0.4, (p["x"], p["y"]), (vx, vy))
                    done = True
                    break
            if done:
                break
        if not done:
            raise SystemExit(f"sin sitio para la vía de GND de {p['ref']}.{p['pin']}")


# ============================================================================ enrutador
G = 0.2
NX, NY = int(W / G) + 1, int(H / G) + 1
XS = np.arange(NX) * G
YS = np.arange(NY) * G
WIDTH = {"5V": 0.6, "5V_R": 0.6, "VBUS": 0.5, "3V3": 0.5, "D+": 0.25, "D-": 0.25}
LAYER_COST = (1.0, 4.0)
VIA_COST = 14.0


def raster(mask, s, infl):
    x1, y1, x2, y2 = bbox(s)
    i1, i2 = max(0, int((x1 - infl) / G) - 1), min(NX, int((x2 + infl) / G) + 2)
    j1, j2 = max(0, int((y1 - infl) / G) - 1), min(NY, int((y2 + infl) / G) + 2)
    if i1 >= i2 or j1 >= j2:
        return
    X, Y = np.meshgrid(XS[i1:i2], YS[j1:j2])
    if s[0] == "rect":
        dx = np.maximum(np.abs(X - s[1]) - s[3], 0)
        dy = np.maximum(np.abs(Y - s[2]) - s[4], 0)
        d = np.hypot(dx, dy)
    else:
        (ax, ay), (bx, by), r = s[1], s[2], s[3]
        vx, vy = bx - ax, by - ay
        L = vx * vx + vy * vy
        t = np.zeros_like(X) if L == 0 else np.clip(((X - ax) * vx + (Y - ay) * vy) / L, 0, 1)
        d = np.hypot(X - ax - t * vx, Y - ay - t * vy) - r
    mask[j1:j2, i1:i2] |= d <= infl


def static_block(infl):
    m = np.zeros((NY, NX), bool)
    X, Y = np.meshgrid(XS, YS)
    m |= (X < EDGE + infl) | (X > W - EDGE - infl) | (Y < EDGE + infl) | (Y > H - EDGE - infl)
    for kx1, ky1, kx2, ky2 in KEEPOUT:
        m |= (X > kx1 - infl) & (X < kx2 + infl) & (Y > ky1 - infl) & (Y < ky2 + infl)
    for x, y, d in NPTH:
        raster(m, ("seg", (x, y), (x, y), d / 2), infl + 0.3)
    return m


def route_net(net, w):
    pins = [p for p in PADS if p["net"] == net]
    infl = CLR + w / 2 + 0.05
    vinfl = CLR + VIA_D / 2 + 0.05
    base = static_block(w / 2)
    vbase = static_block(VIA_D / 2)
    block, vblock = [base.copy(), base.copy()], vbase.copy()
    for li, layer in enumerate(("top", "bottom")):
        for n, s, _ in copper(layer):
            if n != net:
                raster(block[li], s, infl)
                raster(vblock, s, vinfl)

    def own_mask():
        m = [np.zeros((NY, NX), bool), np.zeros((NY, NX), bool)]
        for li, layer in enumerate(("top", "bottom")):
            for n, s, _ in copper(layer):
                if n == net:
                    raster(m[li], s, 0.0)
        return m

    while True:
        comps = components(net)
        main = next(c for c in comps if any(src is pins[0] for _, _, src in c))
        rest = [c for c in comps if c is not main and any(src in PADS for _, _, src in c)]
        if not rest:
            return
        tmask = cells_of(main)
        def dmin(c):
            return min(math.hypot(src["x"] - pins[0]["x"], src["y"] - pins[0]["y"])
                       for _, _, src in c if src in PADS)
        rest.sort(key=dmin)
        sm = cells_of(rest[0])
        starts = [(li, j, i) for li in (0, 1) for j, i in zip(*np.nonzero(sm[li]))]
        path = astar(starts, tmask, block, vblock)
        if path is None:
            who = [f"{src['ref']}.{src['pin']}" for _, _, src in rest[0] if src in PADS]
            raise SystemExit(f"{net}: no encuentro camino para {who}")
        emit(net, w, path)


def components(net):
    items = [(l, s, src) for l in ("top", "bottom") for n, s, src in copper(l) if n == net]
    parent = list(range(len(items)))

    def find(k):
        while parent[k] != k:
            parent[k] = parent[parent[k]]
            k = parent[k]
        return k
    for i in range(len(items)):
        for j in range(i + 1, len(items)):
            if (items[i][2] is items[j][2] and items[i][2] in PADS) or \
               (items[i][0] == items[j][0] and dist(items[i][1], items[j][1]) <= 0.01):
                parent[find(i)] = find(j)
    out = {}
    for k, it in enumerate(items):
        out.setdefault(find(k), []).append(it)
    return list(out.values())


def cells_of(comp):
    m = [np.zeros((NY, NX), bool), np.zeros((NY, NX), bool)]
    for l, s, src in comp:
        li = 0 if l == "top" else 1
        before = m[li].sum()
        raster(m[li], s, -0.05 if s[0] == "rect" else 0.0)
        if m[li].sum() == before:
            raster(m[li], s, 0.1)
    return m


def _touches(t, p):
    s = shape_of(p)
    return any(dist(("seg", a, b, t["w"] / 2), s) <= 0.01 for a, b in zip(t["pts"], t["pts"][1:]))


def _linked(pad, connected):
    """Pad unido a alguno ya conectado a través de pistas fijas (USB, vías…)."""
    net = pad["net"]
    items = [(s, src) for layer in ("top", "bottom") for n, s, src in copper(layer) if n == net]
    seen = {id(pad)}
    stack = [pad]
    while stack:
        cur = stack.pop()
        if cur in connected and cur is not pad:
            return True
        cs = [shape_of(cur)] if cur in PADS else [("seg", a, b, cur["w"] / 2) for a, b in zip(cur["pts"], cur["pts"][1:])]
        for s, src in items:
            if id(src) in seen:
                continue
            if any(dist(c, s) <= 0.01 for c in cs):
                seen.add(id(src))
                stack.append(src)
    return False


def astar(starts, tmask, block, vblock):
    nl = 2
    size = nl * NY * NX
    g = np.full(size, np.inf, np.float32)
    prev = np.full(size, -1, np.int64)
    dt = [ndimage.distance_transform_edt(~tmask[0]) if tmask[0].any() else np.full((NY, NX), 1e6),
          ndimage.distance_transform_edt(~tmask[1]) if tmask[1].any() else np.full((NY, NX), 1e6)]
    h = np.minimum(dt[0], dt[1] + VIA_COST / 2)
    heap = []
    for li, j, i in starts:
        k = (li * NY + j) * NX + i
        g[k] = 0
        heapq.heappush(heap, (h[j, i], 0.0, k))
    nb = [(1, 0, 1.0), (-1, 0, 1.0), (0, 1, 1.0), (0, -1, 1.0),
          (1, 1, 1.4142), (1, -1, 1.4142), (-1, 1, 1.4142), (-1, -1, 1.4142)]
    while heap:
        f, gc, k = heapq.heappop(heap)
        if gc > g[k]:
            continue
        li, rem = divmod(k, NY * NX)
        j, i = divmod(rem, NX)
        if tmask[li][j, i]:
            path = []
            while k != -1:
                l2, r2 = divmod(k, NY * NX)
                path.append((l2,) + divmod(r2, NX))
                k = prev[k]
            return path[::-1]
        cost = LAYER_COST[li]
        for dj, di, c in nb:
            jj, ii = j + dj, i + di
            if 0 <= jj < NY and 0 <= ii < NX and (not block[li][jj, ii] or tmask[li][jj, ii]):
                if dj and di and (block[li][j, ii] and block[li][jj, i]):
                    continue
                kk = (li * NY + jj) * NX + ii
                ng = gc + c * cost
                if ng < g[kk]:
                    g[kk] = ng
                    prev[kk] = k
                    heapq.heappush(heap, (ng + h[jj, ii], ng, kk))
        if not vblock[j, i]:
            ol = 1 - li
            kk = (ol * NY + j) * NX + i
            ng = gc + VIA_COST
            if (not block[ol][j, i] or tmask[ol][j, i]) and ng < g[kk]:
                g[kk] = ng
                prev[kk] = k
                heapq.heappush(heap, (ng + h[j, i], ng, kk))
    return None


def simplify(pts):
    out = [pts[0]]
    for a, b in zip(pts[1:], pts[2:]):
        o = out[-1]
        if abs((a[0] - o[0]) * (b[1] - a[1]) - (a[1] - o[1]) * (b[0] - a[0])) > 1e-9:
            out.append(a)
    out.append(pts[-1])
    return out


def emit(net, w, path):
    seg = [path[0]]
    for node in path[1:]:
        if node[0] != seg[-1][0]:
            pts = [(n[2] * G, n[1] * G) for n in seg]
            if len(pts) > 1:
                track(("top", "bottom")[seg[0][0]], net, w, *simplify(pts))
            via(net, node[2] * G, node[1] * G, solid=False)
            seg = [node]
        else:
            seg.append(node)
    pts = [(n[2] * G, n[1] * G) for n in seg]
    if len(pts) > 1:
        track(("top", "bottom")[seg[0][0]], net, w, *simplify(pts))


# ============================================================================ comprobaciones
def drc():
    problems = []
    for layer in ("top", "bottom"):
        cu = copper(layer)
        boxes = [bbox(s) for _, s, _ in cu]
        for i in range(len(cu)):
            for j in range(i + 1, len(cu)):
                if cu[i][0] == cu[j][0]:
                    continue
                a, b = boxes[i], boxes[j]
                if a[0] - CLR > b[2] or b[0] - CLR > a[2] or a[1] - CLR > b[3] or b[1] - CLR > a[3]:
                    continue
                d = dist(cu[i][1], cu[j][1])
                lim = 0.149 if (cu[i][1][0] == "seg" and cu[i][1][3] <= 0.08) or (cu[j][1][0] == "seg" and cu[j][1][3] <= 0.08) else CLR - 0.005
                if d < lim:
                    problems.append(f"{layer}: {cu[i][0]} / {cu[j][0]} a {d:.3f} mm cerca de {bbox(cu[i][1])[:2]}")
    # cada red unida (GND: por el plano; aquí se mira que cada trozo de GND llegue a una vía/pad pasante)
    nets = {}
    allc = [(l, n, s, src) for l in ("top", "bottom") for n, s, src in copper(l)]
    parent = list(range(len(allc)))

    def find(k):
        while parent[k] != k:
            parent[k] = parent[parent[k]]
            k = parent[k]
        return k
    for i in range(len(allc)):
        for j in range(i + 1, len(allc)):
            if allc[i][1] != allc[j][1]:
                continue
            same_src = allc[i][3] is allc[j][3] and allc[i][3] in PADS
            if same_src or (allc[i][0] == allc[j][0] and dist(allc[i][2], allc[j][2]) <= 0.01):
                parent[find(i)] = find(j)
    for k, (l, n, s, src) in enumerate(allc):
        if n.startswith("NC_"):
            continue
        nets.setdefault(n, {}).setdefault(find(k), []).append(src)
    for n, comps in nets.items():
        if n == "GND":
            for members in comps.values():
                if not any(m in PADS and m["drill"] for m in members):
                    problems.append(f"GND sin vía: {[(m.get('ref'), m.get('pin')) for m in members if m in PADS]}")
        elif len(comps) > 1:
            problems.append(f"red {n} partida en {len(comps)} trozos")
    return problems


RES = 0.05


def plane_mask():
    nx, ny = int(W / RES) + 1, int(H / RES) + 1
    X, Y = np.meshgrid(np.arange(nx) * RES, np.arange(ny) * RES)
    m = (X > 0.5) & (X < W - 0.5) & (Y > 0.5) & (Y < H - 0.5)
    for kx1, ky1, kx2, ky2 in KEEPOUT:
        m &= ~((X > kx1) & (X < kx2) & (Y > ky1) & (Y < ky2))

    def cut(s, infl):
        x1, y1, x2, y2 = bbox(s)
        i1, i2 = max(0, int((x1 - infl) / RES) - 1), min(nx, int((x2 + infl) / RES) + 2)
        j1, j2 = max(0, int((y1 - infl) / RES) - 1), min(ny, int((y2 + infl) / RES) + 2)
        xx, yy = X[j1:j2, i1:i2], Y[j1:j2, i1:i2]
        if s[0] == "rect":
            d = np.hypot(np.maximum(np.abs(xx - s[1]) - s[3], 0), np.maximum(np.abs(yy - s[2]) - s[4], 0))
        else:
            (ax, ay), (bx, by), r = s[1], s[2], s[3]
            vx, vy = bx - ax, by - ay
            L = vx * vx + vy * vy
            t = np.zeros_like(xx) if L == 0 else np.clip(((xx - ax) * vx + (yy - ay) * vy) / L, 0, 1)
            d = np.hypot(xx - ax - t * vx, yy - ay - t * vy) - r
        return (slice(j1, j2), slice(i1, i2)), d <= infl

    for n, s, src in copper("bottom"):
        if n != "GND" or (src in PADS and not src["solid"]):
            sl, mm = cut(s, PLANE_CLR)
            m[sl] &= ~mm
    for x, y, d in NPTH:
        sl, mm = cut(("seg", (x, y), (x, y), d / 2), 0.5)
        m[sl] &= ~mm
    for n, s, src in copper("bottom"):
        if n == "GND":
            sl, mm = cut(s, 0.0)
            m[sl] |= mm
            if src in PADS and not src["solid"]:
                for a, b in thermal_spokes(src):
                    sl, mm = cut(("seg", a, b, 0.25), 0.0)
                    m[sl] |= mm
    return m


def thermal_spokes(p):
    L = max(p["w"], p["h"]) / 2 + PLANE_CLR + 0.35
    return [((p["x"], p["y"]), (p["x"] + L * math.cos(math.radians(a)), p["y"] + L * math.sin(math.radians(a))))
            for a in (45, 135, 225, 315)]


def check_plane():
    m = plane_mask()
    # cuello mínimo: el cobre del plano debe aguantar 0,25 mm (se erosiona y se vuelve a mirar)
    lab, n = ndimage.label(m)
    groups = {}
    for p in PADS:
        if p["net"] == "GND" and "bottom" in p["layers"]:
            groups.setdefault(lab[int(round(p["y"] / RES)), int(round(p["x"] / RES))], []).append(f'{p["ref"]}.{p["pin"]}')
    probs = []
    if len(groups) > 1 or 0 in groups:
        for gid, mem in groups.items():
            probs.append(f"plano GND: isla {gid} con {mem[:6]}{'…' if len(mem) > 6 else ''}")
    return probs


# ============================================================================ serigrafía: QR y texto
QR_URL = "https://mixreplay.com"
QR = """11111110001011101111001111111
10000010001011011010101000001
10111010101000110101101011101
10111010001010100011101011101
10111010100010010000001011101
10000010100011010011001000001
11111110101010101010101111111
00000000010001100110000000000
01001010100101111010010110100
11101100000110100001100010011
10110011111001001000110100101
10101000101101100100010101011
11000010101010101101100101001
11111101111010111110001010101
11011011101010001010100010011
10011100011110000000110101001
00111110011111101000111010001
10011001101110100011000011101
00001110000100010111000001101
00110000110111011111100011001
11010011111100000100111111010
00000000110100111001100010111
11111110001100011101101010001
10000010000110110111100011001
10111010100101110011111110000
10111010010001001000000100010
10111010000011001101110001111
10000010110010100101011101011
11111110000100110101110011010"""
FONT = {
    "A": "0,0 0,4 2,6 4,4 4,0|0,3 4,3", "B": "0,0 0,6 3,6 4,5 4,4 3,3 0,3|3,3 4,2 4,1 3,0 0,0",
    "C": "4,0 0,0 0,6 4,6", "D": "0,0 0,6 3,6 4,5 4,1 3,0 0,0", "E": "4,0 0,0 0,6 4,6|0,3 3,3",
    "F": "0,0 0,6 4,6|0,3 3,3", "G": "4,5 4,6 0,6 0,0 4,0 4,3 2,3", "H": "0,0 0,6|4,0 4,6|0,3 4,3",
    "I": "1,0 3,0|2,0 2,6|1,6 3,6", "J": "0,1 1,0 3,0 4,1 4,6", "K": "0,0 0,6|4,6 0,3 4,0",
    "L": "0,6 0,0 4,0", "M": "0,0 0,6 2,3 4,6 4,0", "N": "0,0 0,6 4,0 4,6", "O": "0,0 0,6 4,6 4,0 0,0",
    "P": "0,0 0,6 4,6 4,3 0,3", "Q": "0,0 0,6 4,6 4,1 3,0 0,0|2,2 4,0", "R": "0,0 0,6 4,6 4,3 0,3 4,0",
    "S": "4,6 0,6 0,3 4,3 4,0 0,0", "T": "0,6 4,6|2,6 2,0", "U": "0,6 0,0 4,0 4,6", "V": "0,6 2,0 4,6",
    "W": "0,6 1,0 2,3 3,0 4,6", "X": "0,0 4,6|0,6 4,0", "Y": "0,6 2,3 4,6|2,3 2,0", "Z": "0,6 4,6 0,0 4,0",
    "0": "0,0 0,6 4,6 4,0 0,0|0,0 4,6", "1": "1,5 2,6 2,0|1,0 3,0", "2": "0,6 4,6 4,3 0,3 0,0 4,0",
    "3": "0,6 4,6 4,0 0,0|1,3 4,3", "4": "0,6 0,3 4,3|3,6 3,0", "5": "4,6 0,6 0,3 4,3 4,0 0,0",
    "6": "4,6 0,6 0,0 4,0 4,3 0,3", "7": "0,6 4,6 2,0", "8": "0,0 0,6 4,6 4,0 0,0|0,3 4,3",
    "9": "0,0 4,0 4,6 0,6 0,3 4,3", "+": "2,1 2,5|0,3 4,3", "-": "0,3 4,3", ".": "2,0 2,0.4",
    "(": "3,6 2,5 2,1 3,0", ")": "1,6 2,5 2,1 1,0", "/": "0,0 4,6", ":": "2,1 2,1.4|2,4 2,4.4", " ": "",
}

QR_MOD, QR_QUIET = 0.36, 3
QR_X0, QR_Y0 = 1.0, 50.8


def add_qr():
    n = len(QR.split()) + 2 * QR_QUIET
    rows = QR.split()
    for r in range(n):
        row = [not (QR_QUIET <= r < n - QR_QUIET and QR_QUIET <= c < n - QR_QUIET
                    and rows[r - QR_QUIET][c - QR_QUIET] == "1") for c in range(n)]
        c = 0
        while c < n:
            if row[c]:
                k = c
                while k < n and row[k]:
                    k += 1
                SILK.append(("rect", QR_X0 + c * QR_MOD, QR_Y0 + r * QR_MOD, QR_X0 + k * QR_MOD, QR_Y0 + (r + 1) * QR_MOD))
                c = k
            else:
                c += 1
    qs = n * QR_MOD
    stext(QR_X0 + qs / 2, QR_Y0 + qs + 1.0, "MIXREPLAY.COM", 0.8)


def text_strokes(x, y, s, size, anchor):
    sc = size / 6.0
    adv = 5.4 * sc
    total = adv * len(s) - sc * 1.4
    x0 = x - (total / 2 if anchor == "middle" else total if anchor == "end" else 0)
    out = []
    for k, ch in enumerate(s.upper()):
        g = FONT.get(ch, "")
        for stroke in filter(None, g.split("|")):
            pts = [tuple(map(float, q.split(","))) for q in stroke.split()]
            out.append([(x0 + k * adv + px * sc, y - py * sc + size / 2) for px, py in pts])
    return out


# ============================================================================ Gerber y taladros
class Gerber:
    def __init__(self, name, function):
        self.lines, self.aps = [], {}
        self.head = [f"G04 Mixlight controlador - {name}*", f"%TF.FileFunction,{function}*%",
                     "%FSLAX46Y46*%", "%MOMM*%", "%LPD*%"]
        self.cur = None

    def ap(self, shape, a, b=None):
        key = (shape, round(a, 4), round(b, 4) if b else None)
        if key not in self.aps:
            code = 10 + len(self.aps)
            self.aps[key] = code
            self.head.append(f"%ADD{code}C,{a:.4f}*%" if shape == "C" else f"%ADD{code}{shape},{a:.4f}X{b:.4f}*%")
        code = self.aps[key]
        if self.cur != code:
            self.lines.append(f"D{code}*")
            self.cur = code

    @staticmethod
    def c(x, y):
        return f"X{int(round(x * 1e6))}Y{int(round((H - y) * 1e6))}"

    def flash(self, shape, x, y, a, b=None):
        self.ap(shape, a, b)
        self.lines.append(f"{self.c(x, y)}D03*")

    def path(self, pts, w):
        self.ap("C", w)
        self.lines.append(f"{self.c(*pts[0])}D02*")
        for q in pts[1:]:
            self.lines.append(f"{self.c(*q)}D01*")

    def region(self, pts):
        self.lines += ["G36*", f"{self.c(*pts[0])}D02*"] + [f"{self.c(*q)}D01*" for q in pts[1:]] + ["G37*"]

    def polarity(self, dark):
        self.lines.append("%LPD*%" if dark else "%LPC*%")

    def write(self, path):
        path.write_text("\n".join(self.head + ["G01*"] + self.lines + ["M02*"]) + "\n", encoding="ascii")


def flash_pad(g, p, grow=0.0):
    if p["shape"] == "circle":
        g.flash("C", p["x"], p["y"], p["w"] + grow)
    elif p["shape"] == "oval":
        g.flash("O", p["x"], p["y"], p["w"] + grow, p["h"] + grow)
    else:
        g.flash("R", p["x"], p["y"], p["w"] + grow, p["h"] + grow)


def build_gerbers():
    gdir = OUT / "gerbers_mixlight"
    gdir.mkdir(parents=True, exist_ok=True)
    for f in gdir.iterdir():
        f.unlink()
    files = {}
    g = Gerber("top", "Copper,L1,Top")
    for t in TRACKS:
        if t["layer"] == "top":
            g.path(t["pts"], t["w"])
    for p in PADS:
        flash_pad(g, p)
    files["GTL"] = g
    g = Gerber("bottom", "Copper,L2,Bot")
    g.region([(0.5, 0.5), (W - 0.5, 0.5), (W - 0.5, H - 0.5), (0.5, H - 0.5), (0.5, 0.5)])
    g.polarity(False)
    for kx1, ky1, kx2, ky2 in KEEPOUT:
        g.region([(kx1, ky1), (kx2, ky1), (kx2, min(ky2, H - 0.5)), (kx1, min(ky2, H - 0.5)), (kx1, ky1)])
    for p in PADS:
        if "bottom" in p["layers"] and (p["net"] != "GND" or not p["solid"]):
            flash_pad(g, p, 2 * PLANE_CLR)
    for t in TRACKS:
        if t["layer"] == "bottom" and t["net"] != "GND":
            g.path(t["pts"], t["w"] + 2 * PLANE_CLR)
    for x, y, d in NPTH:
        g.flash("C", x, y, d + 1.0)
    g.polarity(True)
    for p in PADS:
        if "bottom" in p["layers"] and p["net"] == "GND" and not p["solid"]:
            for a, b in thermal_spokes(p):
                g.path([a, b], 0.5)
    for t in TRACKS:
        if t["layer"] == "bottom":
            g.path(t["pts"], t["w"])
    for p in PADS:
        if "bottom" in p["layers"]:
            flash_pad(g, p)
    files["GBL"] = g
    g = Gerber("mask top", "Soldermask,Top")
    for p in PADS:
        if p["ref"] != "VIA":
            flash_pad(g, p, 0.1)
    files["GTS"] = g
    g = Gerber("mask bottom", "Soldermask,Bot")
    for p in PADS:
        if "bottom" in p["layers"] and p["ref"] != "VIA":
            flash_pad(g, p, 0.1)
    files["GBS"] = g
    g = Gerber("paste top", "Paste,Top")
    for p in PADS:
        if p["layers"] == ("top",):
            flash_pad(g, p, -0.05)
    files["GTP"] = g
    g = Gerber("silk top", "Legend,Top")
    for item in SILK:
        if item[0] == "line":
            g.path(item[1], item[2])
        elif item[0] == "rect":
            _, x1, y1, x2, y2 = item
            g.region([(x1, y1), (x2, y1), (x2, y2), (x1, y2), (x1, y1)])
        elif item[0] == "circle":
            _, x, y, r, w = item
            g.path([(x + r * math.cos(t), y + r * math.sin(t)) for t in np.linspace(0, 2 * math.pi, 49)], w)
        else:
            _, x, y, s, size, anchor = item
            for stroke in text_strokes(x, y, s, size, anchor):
                g.path(stroke if len(stroke) > 1 else stroke * 2, max(0.12, size * 0.13))
    files["GTO"] = g
    g = Gerber("outline", "Profile,NP")
    g.path([(0, 0), (W, 0), (W, H), (0, H), (0, 0)], 0.1)
    files["GKO"] = g
    for ext, gg in files.items():
        gg.write(gdir / f"{NAME}.{ext}")

    def excellon(path, holes, slots, plated):
        tools = sorted({round(d, 3) for *_, d in holes} | {round(s[4], 3) for s in slots})
        kind = "Plated,1,2,PTH" if plated else "NonPlated,1,2,NPTH"
        lines = ["M48", "; Mixlight controlador", f"; #@! TF.FileFunction,{kind}", "FMAT,2", "METRIC"]
        lines += [f"T{k}C{d:.3f}" for k, d in enumerate(tools, 1)] + ["%"]
        for k, d in enumerate(tools, 1):
            lines.append(f"T{k}")
            for x, y, dd in holes:
                if round(dd, 3) == d:
                    lines.append(f"X{x:.3f}Y{H - y:.3f}")
            for x1, y1, x2, y2, dd in slots:
                if round(dd, 3) == d:
                    lines.append(f"X{x1:.3f}Y{H - y1:.3f}G85X{x2:.3f}Y{H - y2:.3f}")
        lines.append("M30")
        path.write_text("\n".join(lines) + "\n", encoding="ascii")

    holes, slots = [], []
    for p in PADS:
        if not p["drill"]:
            continue
        if p["slot"]:
            half = (p["slot"] - p["drill"]) / 2
            if p["w"] > p["h"] or (p["w"] == p["h"]):
                slots.append((p["x"] - half, p["y"], p["x"] + half, p["y"], p["drill"]))
            else:
                slots.append((p["x"], p["y"] - half, p["x"], p["y"] + half, p["drill"]))
        else:
            holes.append((p["x"], p["y"], p["drill"]))
    excellon(gdir / f"{NAME}-PTH.DRL", holes, slots, True)
    excellon(gdir / f"{NAME}-NPTH.DRL", NPTH, [], False)
    zpath = OUT / f"{NAME}_gerbers.zip"
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(gdir.iterdir()):
            z.write(f, f.name)
    return zpath


# ============================================================================ BOM y CPL (JLCPCB)
# El buscador de JLCPCB empareja por el texto de «Comment»: solo la referencia del fabricante (o el valor
# en las pasivas), en ASCII (visto en real: con descripciones en español y tildes no encontraba nada y
# las tildes salían rotas). Nº de LCSC solo de los que JLCPCB ya emparejó en el pedido del usuario.
LCSC = {"10uF": "C15850", "100nF": "C49678", "1uF": "C28323", "10k": "C17414",
        "AMS1117-3.3": "C6186", "ESP32-WROOM-32E-N4": "C701341",
        # elegidos en el pedido del usuario del 16 diciembre 2026
        "100uF 25V electrolítico SMD": "C2836443", "SS14": "C2480", "MF-R500": "C208489",
        "TYPE-C-31-M-12": "C165948", "74AHCT125D": "C155176", "CH340C": "C7464026",
        "K7805M-1000R3": "C5378003", "DC-005-5A-2.0": "C381116"}
COMMENT = {"330R 1%": "330R 1% 0805", "5.1k 1%": "5.1k 1% 0805", "10k": "10k 1% 0805",
           "100uF 25V electrolítico SMD": "100uF 25V 6.3x7.7", "10uF": "10uF", "100nF": "100nF", "1uF": "1uF"}


# Giro extra para que el modelo 3D de JLCPCB quede como la huella (sus modelos no parten de la misma
# orientación que KiCad). Visto en la vista previa del usuario (16 diciembre 2026): ESP32 con la antena
# a la derecha, conector DC con la boca a la izquierda, AMS1117 y D1 al revés. Grados, antihorario.
JLC_ROT_FIX = {"U5": -90, "J1": -90, "U3": 180, "D1": 180,
               "U2": -90, "U4": 90, "Q1": 180, "Q2": 180}   # 2.ª vista previa


def bom_comment(val, mpn):
    c = mpn or COMMENT.get(val, val)
    assert c.isascii(), c
    return c


def write_assembly():
    """BOM y CPL completos y otra pareja «_smd» sin las piezas de inserción (bornas, conector DC,
    fusible, regulador), para pedir montado solo lo SMD y soldar el resto a mano (la web de JLCPCB
    no siempre deja desmarcar piezas: visto por el usuario, 16 diciembre 2026)."""
    for suffix, keep in (("", lambda pt: True), ("_smd", lambda pt: pt["smd"])):
        parts = {ref: pt for ref, pt in PARTS.items() if keep(pt)}
        with open(OUT / f"{NAME}{suffix}_cpl.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["Designator", "Mid X", "Mid Y", "Layer", "Rotation"])
            for ref, pt in parts.items():
                w.writerow([ref, f"{pt['x']:.3f}mm", f"{H - pt['y']:.3f}mm", "Top",
                            (pt["rot"] + JLC_ROT_FIX.get(ref, 0)) % 360])
        groups = {}
        for ref, pt in parts.items():
            groups.setdefault((pt["value"], pt["footprint"], pt["mpn"]), []).append(ref)
        with open(OUT / f"{NAME}{suffix}_bom.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["Comment", "Designator", "Footprint", "LCSC Part #"])
            for (val, fp, mpn), refs in groups.items():
                w.writerow([bom_comment(val, mpn), ",".join(refs), fp, LCSC.get(mpn or val, LCSC.get(val, ""))])


# ============================================================================ vista previa (SVG)
def preview(side):
    S, M = 9.0, 30
    Wpx, Hpx = W * S + 2 * M, H * S + 2 * M + 30
    mir = side == "bottom"
    X = (lambda x: M + (W - x) * S) if mir else (lambda x: M + x * S)
    Y = lambda y: M + 30 + y * S
    s = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {Wpx} {Hpx}" width="{Wpx}" height="{Hpx}" font-family="Arial">',
         f'<rect width="{Wpx}" height="{Hpx}" fill="#fff"/>',
         f'<text x="{M}" y="26" font-size="20" font-weight="bold">{"Cara de ARRIBA (componentes)" if not mir else "Cara de ABAJO (plano de GND, vista espejada)"}</text>',
         f'<rect x="{M}" y="{Y(0)}" width="{W*S}" height="{H*S}" fill="#1e6b3c" stroke="#0b3d20" stroke-width="2"/>']
    cu = "#d4a017"
    if mir:
        m = plane_mask()
        step = int(0.5 / RES)
        for j in range(0, m.shape[0], step):
            row = m[j, ::step]
            i = 0
            while i < len(row):
                if row[i]:
                    k = i
                    while k < len(row) and row[k]:
                        k += 1
                    xa, xb = sorted([X(i * 0.5), X(k * 0.5)])
                    s.append(f'<rect x="{xa}" y="{Y(j*RES)}" width="{xb-xa}" height="{0.5*S+0.5}" fill="#b98d22" opacity="0.55"/>')
                    i = k
                else:
                    i += 1
    for t in TRACKS:
        if t["layer"] == side:
            d = " ".join(f"{X(a)},{Y(b)}" for a, b in t["pts"])
            col = {"12V": "#e03131", "12V_IN": "#e03131", "5V": "#f08c00", "5V_R": "#f08c00", "3V3": "#1c7ed6"}.get(t["net"], cu)
            s.append(f'<polyline points="{d}" fill="none" stroke="{col}" stroke-width="{t["w"]*S}" stroke-linecap="round" stroke-linejoin="round"/>')
    for p in PADS:
        if side not in p["layers"]:
            continue
        if p["shape"] == "circle":
            s.append(f'<circle cx="{X(p["x"])}" cy="{Y(p["y"])}" r="{p["w"]/2*S}" fill="{cu}"/>')
        else:
            rx = min(p["w"], p["h"]) / 2 * S if p["shape"] == "oval" else 0
            s.append(f'<rect x="{X(p["x"])-p["w"]/2*S}" y="{Y(p["y"])-p["h"]/2*S}" width="{p["w"]*S}" height="{p["h"]*S}" rx="{rx}" fill="{cu}"/>')
        if p["drill"]:
            s.append(f'<circle cx="{X(p["x"])}" cy="{Y(p["y"])}" r="{p["drill"]/2*S}" fill="#222"/>')
    for x, y, d in NPTH:
        s.append(f'<circle cx="{X(x)}" cy="{Y(y)}" r="{d/2*S}" fill="#fff" stroke="#888"/>')
    for kx1, ky1, kx2, ky2 in KEEPOUT:
        s.append(f'<rect x="{min(X(kx1),X(kx2))}" y="{Y(ky1)}" width="{(kx2-kx1)*S}" height="{(min(ky2,H)-ky1)*S}" fill="none" stroke="#ff6b6b" stroke-dasharray="6 4"/>')
    if not mir:
        for item in SILK:
            if item[0] == "line":
                d = " ".join(f"{X(a)},{Y(b)}" for a, b in item[1])
                s.append(f'<polyline points="{d}" fill="none" stroke="#f8f9fa" stroke-width="{item[2]*S}"/>')
            elif item[0] == "rect":
                _, x1, y1, x2, y2 = item
                s.append(f'<rect x="{X(x1)}" y="{Y(y1)}" width="{(x2-x1)*S+0.3}" height="{(y2-y1)*S+0.3}" fill="#f8f9fa"/>')
            elif item[0] == "circle":
                _, x, y, r, w = item
                s.append(f'<circle cx="{X(x)}" cy="{Y(y)}" r="{r*S}" fill="none" stroke="#f8f9fa" stroke-width="{w*S}"/>')
            else:
                _, x, y, txt, size, anchor = item
                for st in text_strokes(x, y, txt, size, anchor):
                    d = " ".join(f"{X(a)},{Y(b)}" for a, b in (st if len(st) > 1 else st * 2))
                    s.append(f'<polyline points="{d}" fill="none" stroke="#f8f9fa" stroke-width="{max(0.12, size*0.13)*S}" stroke-linecap="round"/>')
    s.append("</svg>")
    return "\n".join(s)


ROUTE_ORDER = ["D+", "D-", "TXD", "RXD", "T4_IN", "T3_IN", "T2_IN", "T1_IN", "T4_OUT", "T3_OUT", "T2_OUT",
               "T1_OUT", "DTR", "RTS", "Q1B", "Q2B", "IO0", "EN", "CC1", "CC2", "3V3", "VBUS", "5V_R", "5V"]

if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    add_qr()
    stext(34.0, 67.3, "MIXLIGHT CONTROLADOR V2  2026", 1.0)
    add_gnd_vias()
    nets = {p["net"] for p in PADS}
    for n in ROUTE_ORDER + sorted(nets - set(ROUTE_ORDER) - {"GND"}):
        if n in nets and not n.startswith("NC_") and n not in ("12V", "12V_IN"):
            route_net(n, WIDTH.get(n, 0.25))
            print("enrutada", n, flush=True)
    probs = drc() + check_plane()
    print("\n".join(probs) if probs else "DRC: sin problemas")
    z = build_gerbers()
    write_assembly()
    for side in ("top", "bottom"):
        (OUT / f"{NAME}_{side}.svg").write_text(preview(side), encoding="utf-8")
    print("ok:", z, "vías:", sum(1 for p in PADS if p["ref"] == "VIA"))
