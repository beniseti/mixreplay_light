"""PCB de las luces para 80 W (6,67 A a 12 V) con jack redondo, para montar a mano con el ESP32 DevKit.

Uso:  python docs/luces/src/pcb_luces_80w.py      (necesita numpy y scipy)
Salida: docs/luces/pcb/luces_80w/  (gerbers/*, zip, BOM, CPL y vistas SVG)

Decisión del usuario (21 diciembre 2026): tiene que ser plug and play, con jack DC redondo. El límite lo pone
la fuente con clavija redonda más grande de marca (Mean Well GST90A12-P1J: 12 V, 6,67 A, 80 W, 5,5 × 2,1 mm);
para llevar hasta 10 m de tira, el firmware limita la potencia de cada imagen a 80 W.
Es la placa de 150 W (`pcb_luces_150w.py`) con otra entrada:
- jack JXTCONN DC-007B-20 (8 A, 24 V, clavija de 2,1 mm), huella de su plano con agujeros redondos (este script
  no hace ranuras);
- conector para el módulo de micrófono MAX9814 (decisión del usuario, 20 diciembre 2026: en la placa solo los pines
  para soldar el módulo): OUT a GPIO34 (ADC1, funciona con el Wi-Fi), VDD a 3V3 del DevKit; GAIN y AR sin
  conectar (60 dB y relación 1:4000 del control automático de ganancia);
- sin fusible general (decisión del usuario, 20 diciembre 2026: un corto en la placa lo corta la protección de la
  fuente, que tiene que ser de marca y con protección contra cortos);
- un fusible rearmable de 4 A por tira (MF-RG400), que protege su cable y su JST-SM de 3 A;
- 12 V por una pista de 9 mm y el GND por un plano sin cortes: basta cobre normal de 1 oz;
- diodo en serie para la electrónica: con la polaridad al revés no se queman el regulador ni el ESP32.
"""
from __future__ import annotations

import numpy as np
from scipy import ndimage, sparse
from scipy.sparse.linalg import spsolve

import pcb_luces as b

for _l in (b.PADS, b.TRACKS, b.NPTH, b.SILK):
    _l.clear()
b.PARTS.clear()
b.W, b.H, b.NAME = 100.0, 84.0, "mixlight_80w"
b.OUT = b.OUT / "luces_80w"
DX, DY = 10.0, 14.0                       # la electrónica, respecto a la placa de 5 A
b.ESP_BOX = (37.8 + DX, 38.7 + DY, 93.5 + DX, 66.7 + DY)
pad, track, sline, srect, stext, scircle, PARTS = b.pad, b.track, b.sline, b.srect, b.stext, b.scircle, b.PARTS
AMPS = 8.0                                # lo que aguanta el jack (la fuente da 6,67 A)

# ------------------------------------------------------------------ entrada y tiras
# Jack JXTCONN DC-007B-20 (decisión del usuario, 21 diciembre 2026; 8 A, 24 V, clavija de 2,1 mm), con la boca hacia el
# borde de arriba, metida 1 mm. Plano del fabricante («PCB welding drawing»), medido desde la cara de atrás del jack
# (13,05 mm de fondo): patilla 5 (centro, +12 V) Ø1,70 a 2,85; patilla 4 (manguito, GND) ranura 1,9 × 0,7 y pestañas
# traseras del blindaje (ranuras 1,13 × 1,9, a ±4,73) a 5,75; pestañas delanteras a 10,45; patilla 3 (interruptor, sin
# conectar) Ø1,50 a 12,23. Este script no hace ranuras: agujeros redondos que caben la patilla (diagonal 2,02 mm).
JX = 9.0
J0 = 1.0                                   # boca del jack
JBACK = J0 + 13.05
JY = JBACK - 2.85                          # patilla 5: de aquí sale la pista de 12 V
pad("J1", 5, JX, JY, "12V", d=2.8, drill=1.7, solid=True)
pad("J1", 4, JX, JBACK - 5.75, "GND", d=2.5, drill=2.1, solid=True)
pad("J1", 3, JX, JBACK - 12.23, "NC_J1", d=2.3, drill=1.5)
for k, (dx, y) in enumerate(((-4.73, JBACK - 5.75), (4.73, JBACK - 5.75), (-4.73, JBACK - 10.45), (4.73, JBACK - 10.45))):
    pad("J1", f"S{k + 1}", JX + dx, y, "NC_J1", d=3.0, drill=2.2)
JGND = JBACK - 5.75
srect(JX - 5.0, J0, JX + 5.0, JBACK)
stext(JX + 6.6, 3.2, "12V DC", 0.9, anchor="start")
stext(JX + 6.6, 5.0, "+ CENTRO", 0.8, anchor="start")
stext(JX + 6.6, 6.6, "5.5x2.1", 0.8, anchor="start")
PARTS["J1"] = ("JXTCONN DC-007B-20 (jack 5.5x2.1, 8A)", "DC-007B-20", 90, "C52125078")

STRIPS = [("J2", "F2", 27.0, 4, 14), ("J3", "F3", 46.0, 3, 27), ("J4", "F4", 65.0, 2, 33), ("J5", "F5", 84.0, 1, 32)]
RX = {}
for ref, fus, x0, tira, gpio in STRIPS:
    RX[tira] = x0 + 5.08
    b.terminal(ref, [x0, x0 + 5.08, x0 + 10.16], [f"V{tira}", f"T{tira}", "GND"], ["+12", "DAT", "GND"],
               f"TIRA {tira} (GPIO {gpio})")
    PARTS[ref] = ("KF128-5.08-3P", "TerminalBlock_P5.08mm_1x03", 0, "C474953")
    # MF-RG400 (huella de KiCad): patas a 5,1 mm con 1,2 de desvío
    pad(fus, 1, x0 - 3.0, 12.0, f"V{tira}", d=2.2, drill=1.05)
    pad(fus, 2, x0 + 2.1, 13.2, "12V", d=2.2, drill=1.05)
    srect(x0 - 5.5, 11.0, x0 + 4.6, 14.2)
    stext(x0 - 0.5, 15.2, f"{fus} 4A", 0.8)
    PARTS[fus] = ("PTC 16V 4A P5.1 (BH16-400 o MF-RG400-0)", "Fuse_Bourns_MF-RG400", 0, "C22399928")

# ------------------------------------------------------------------ 5 V (tras un diodo)
pad("D1", 1, 10.84, 34.3, "12V_L", d=1.8, drill=1.1, shape="rect")
pad("D1", 2, 21.0, 34.3, "12V", d=1.8, drill=1.1)
srect(13.3, 32.95, 18.5, 35.65)
sline(0.4, (14.2, 33.0), (14.2, 35.6))
stext(15.9, 32.0, "D1 1N5819", 0.8)
PARTS["D1"] = ("1N5819", "D_DO-41_P10.16mm", 0, "C402218")
for k, (x, net) in enumerate(((6.0, "12V_L"), (8.54, "GND"), (11.08, "5V"))):
    pad("U1", k + 1, x, 40.0, net, d=1.8, drill=1.0, shape="circle" if k else "rect")
srect(2.8, 38.2, 14.3, 43.0)
stext(4.2, 44.2, "U1 5V", 0.9)
stext(6.0, 41.9, "IN", 0.7)
stext(11.08, 41.9, "OUT", 0.7)
PARTS["U1"] = ("K7805M-1000R3", "SIP-3_P2.54mm", 0, "C5378003")
b.ecap("C1", 20.0, 40.0, "12V_L", "100uF 25V", r=4.0)
b.ecap("C2", 33.0 + DX, 36.0 + DY, "5V", "100uF", label_dy=-4.4)
b.ecap("C3", 33.0 + DX, 44.0 + DY, "5V", "100uF")
PARTS["C1"] = ("100uF 25V radial 6.3x11", "CP_Radial_D8.0mm_P2.54mm", 0, "C432344")
for ref in ("C2", "C3"):
    PARTS[ref] = ("100uF 25V radial 6.3x11", "CP_Radial_D6.3mm_P2.54mm", 0, "C432344")
CX, YT, YB = 56.52 + DX, 28.0 + DY, 35.62 + DY
pad("C4", 1, CX - 4.02, YT + 2, "5V", d=1.6, drill=0.8)
pad("C4", 2, CX - 4.02, YT + 7.08, "GND", d=1.6, drill=0.8)
srect(CX - 5.22, YT + 3, CX - 2.82, YT + 6.1)
stext(CX - 5.7, YT + 4.9, "C4", 0.8, anchor="end")
PARTS["C4"] = ("100nF 50V ceramic P5.08", "C_Disc_P5.08mm", 90, "C5375966")

# ------------------------------------------------------------------ 74AHCT125, resistencias y ESP32
for i in range(7):
    pad("U2", i + 1, CX + 2.54 * i, YB, b.U2[i + 1], d=1.6, drill=0.8, shape="circle" if i else "rect")
    pad("U2", 14 - i, CX + 2.54 * i, YT, b.U2[14 - i], d=1.6, drill=0.8)
srect(CX - 1.9, YT - 1.3, CX + 17.14, YB + 1.3)
sline(0.15, (CX - 1.9, YT + 3.0), (CX - 0.9, YT + 3.81), (CX - 1.9, YT + 4.62))
stext(CX + 7.62, YT + 4.35, "U2 74AHCT125", 0.9)
stext(CX - 0.2, YB + 2.6, "1", 0.8)
PARTS["U2"] = ("DIP-14 IC socket", "DIP-14_W7.62mm_Socket", 0, "C72126")
for tira, x in RX.items():
    pad(f"R{tira}", 1, x, 14.0 + DY, f"T{tira}", d=1.6, drill=0.8)
    pad(f"R{tira}", 2, x, 24.16 + DY, f"T{tira}_OUT", d=1.6, drill=0.8)
    srect(x - 1.3, 15.8 + DY, x + 1.3, 22.36 + DY)
    stext(x + 1.8, 19.5 + DY, f"R{tira}", 0.8, anchor="start")
    stext(x + 1.8, 21.0 + DY, "330", 0.8, anchor="start")
    PARTS[f"R{tira}"] = ("330R 1/4W axial", "R_Axial_P10.16mm", 90, "C1369900")
ROW_T, ROW_B, X5V = b.ROW_T + DY, b.ROW_B + DY, b.X5V + DX
b.ESP_NET = {**b.ESP_NET, "D34": "MIC", "3V3": "3V3"}
for row, labels, y in (("T", b.TOP_ROW, ROW_T), ("B", b.BOT_ROW, ROW_B)):
    for i, lab in enumerate(labels):
        pad("ESP", f"{row}{i}", X5V + 2.54 * i, y, b.ESP_NET.get(lab, f"NC_{row}{i}"),
            shape="rect" if (row, i) == ("T", 0) else "circle")
        if row == "T" and lab in ("5V", "GND", "D14", "D27", "D33", "D32", "3V3"):
            stext(X5V + 2.54 * i, y + 3.0, lab, 0.75)
    srect(X5V - 1.6, y - 1.4, X5V + 47.32, y + 1.4)
    PARTS[f"ESP_{row}"] = ("Female header 1x19 2.54mm", "PinSocket_1x19_P2.54mm", 0, "C2932678")
# Micrófono: módulo MAX9814 de 26 × 14 mm (pines AR, OUT, GAIN, VDD, GND en el lado corto) TUMBADO en la esquina de
# abajo a la izquierda, entre los dos agujeros de tornillo: tira hembra vertical en x = MX y el módulo hacia la derecha.
# Visto por el usuario: de pie no tiene sentido; junto al GPIO34 no cabía tumbado (encima de R1 y F5).
X34, X33V = X5V + 2.54 * b.TOP_ROW.index("D34"), X5V + 2.54 * b.TOP_ROW.index("3V3")
MX, MY0 = 8.6, 71.42                      # pin 1 (AR); los demás hacia abajo cada 2,54 mm
MOD_W, MOD_H = 26.0, 14.0
for k, (lab, net) in enumerate((("AR", "NC_AR"), ("OUT", "MIC"), ("GAIN", "NC_GAIN"), ("VDD", "3V3"), ("GND", "GND"))):
    pad("MIC", k + 1, MX, MY0 + 2.54 * k, net, shape="rect" if k == 0 else "circle", solid=(net == "GND"))
    stext(MX + 1.6, MY0 + 2.54 * k + 0.3, lab, 0.6, anchor="start")
MYC = MY0 + 2.54 * 2
srect(MX - 1.3, MY0 - 1.3, MX + 1.3, MY0 + 2.54 * 4 + 1.3)
srect(MX - 1.4, MYC - MOD_H / 2, MX - 1.4 + MOD_W, MYC + MOD_H / 2)    # contorno del módulo tumbado
stext(MX + 13.0, MYC - 1.0, "MIC MAX9814", 0.9)
stext(MX + 13.0, MYC + 1.2, "TUMBADO, MICRO A LA DERECHA", 0.6)
PARTS["MIC"] = ("Female header 1x5 2.54mm (modulo MAX9814)", "PinSocket_1x05_P2.54mm", 0, "C50950")
stext(74.0, 64.5, "ESP32 DEVKIT 38 PINES", 1.3)
stext(74.0, 67.0, "USB A LA IZQUIERDA - ANTENA FUERA DE LA PLACA", 0.85)
sline(0.2, (52.5, 71.5), (48.5, 71.5))
sline(0.2, (49.6, 70.8), (48.5, 71.5), (49.6, 72.2))
stext(54.0, 72.0, "USB", 0.9, anchor="start")

for x, y in ((3.5, 48.0), (3.5, 80.5), (44.5, 80.5), (96.5, 30.0)):
    b.NPTH.append((x, y, 3.2))
    scircle(x, y, 2.9)
# Sin QR (decisión del usuario, 21 dic 2026): en su sitio, el nombre de la placa.
stext(20.0, 56.0, "MIXLIGHT 80W", 1.6)
stext(20.0, 59.5, "12V 6.7A  V1  2026", 0.9)
stext(20.0, 62.5, "MIXREPLAY.COM", 0.9)

# ------------------------------------------------------------------ pistas
P12 = 9.0
track("top", "12V", 4.6, (JX, JY + 1.2), (JX, 20.0), (8.0, 26.92))
track("top", "12V", 8.0, (8.0, 26.92), (19.0, 26.92), (24.0, 22.0))
track("top", "12V", 8.0, (14.0, 25.0), (22.0, 22.0))          # codo más ancho: ahí pasa toda la corriente
track("top", "12V", 6.0, (20.0, 27.5), (27.0, 23.6))
track("top", "12V", P12, (24.0, 22.0), (86.1, 22.0))
for ref, fus, x0, tira, gpio in STRIPS:
    track("top", "12V", 4.0, (x0 + 2.1, 13.2), (x0 + 2.1, 20.0))
    track("top", f"V{tira}", 2.6, (x0, b.TY), (x0, 8.0), (x0 - 3.0, 11.0), (x0 - 3.0, 12.0))
    track("bottom", f"T{tira}", 0.5, (RX[tira], b.TY), (RX[tira], 28.0))      # único corte del plano bajo los 12 V
track("top", "12V", 1.5, (21.0, 27.0), (21.0, 34.3))
track("top", "12V_L", 1.0, (10.84, 34.3), (10.84, 36.6), (6.0, 36.6), (6.0, 40.0))
track("top", "12V_L", 1.0, (10.84, 36.6), (20.0, 36.6), (20.0, 40.0))
track("top", "5V", 1.0, (11.08, 40.0), (11.08, 45.5), (25.0, 45.5), (26.5, 44.0), (CX, 44.0), (CX, YT))
track("top", "5V", 1.0, (X5V, 44.0), (X5V, ROW_T))
track("top", "5V", 1.0, (43.0, ROW_T), (X5V, ROW_T))
track("top", "5V", 1.0, (43.0, 50.0), (43.0, 58.0))
PS = 0.3
# OUT por arriba hasta debajo del DevKit y sube entre sus dos filas al GPIO34; 3V3 por abajo hasta el pin 3V3.
track("top", "MIC", 0.4, (MX, MY0 + 2.54), (X34, MY0 + 2.54), (X34, ROW_T))
track("bottom", "3V3", 0.6, (MX, MY0 + 2.54 * 3), (MX + 2.54, MYC), (X33V, MYC), (X33V, ROW_T))


def col(i):
    return CX + 2.54 * i


track("top", "T4_IN", PS, (col(1), ROW_T), (col(1), YB))
track("top", "T2_IN", PS, (col(5), ROW_T), (col(5), YB + 2.58), (col(4), YB + 2.58), (col(4), YB))
track("bottom", "T3_IN", PS, (col(2), ROW_T), (col(2) + 1.27, ROW_T - 1.27), (col(2) + 1.27, YT + 1.27), (col(2), YT))
track("bottom", "T1_IN", PS, (col(6), ROW_T), (col(5) + 1.27, ROW_T - 1.27), (col(5) + 1.27, YT + 1.27), (col(5), YT))
track("bottom", "T4_OUT", PS, (col(2), YB), (col(1) + 1.27, YB - 1.27), (col(1) + 1.27, 40.8), (RX[4], 40.8), (RX[4], 38.16))
track("bottom", "T2_OUT", PS, (col(5), YB), (col(4) + 1.27, YB - 1.27), (col(4) + 1.27, 39.7), (RX[2], 39.7), (RX[2], 38.16))
track("top", "T3_OUT", PS, (col(3), YT), (col(3), 40.4), (RX[3], 40.4), (RX[3], 38.16))
track("top", "T1_OUT", PS, (col(6), YT), (col(6), 40.4), (RX[1], 40.4), (RX[1], 38.16))


# ------------------------------------------------------------------ corriente
def solve(mask, res, sinks, source):
    """Reparto de la corriente en una cara de cobre de 1 oz (ley de Ohm en una rejilla).
    sinks: [(x, y, r, A)], source: (x, y, r) a 0 V. Devuelve caída (mV), potencia (W) y A/mm por celda."""
    rs = 0.0000172 / 0.035 * 1.16                         # ohmios por cuadrado a ~60 °C
    ny, nx = mask.shape
    Y, X = np.mgrid[0:ny, 0:nx] * res

    def disk(x, y, r):
        return (X - x) ** 2 + (Y - y) ** 2 <= r * r
    mask = mask.copy()
    for x, y, r, *_ in sinks + [source]:
        mask |= disk(x, y, r)
    idx = -np.ones(mask.shape, int)
    idx[mask] = np.arange(mask.sum())
    n = mask.sum()
    rows, cols = [], []
    for a, c in ((idx[:, :-1], idx[:, 1:]), (idx[:-1], idx[1:])):
        ok = (a >= 0) & (c >= 0)
        rows += [a[ok], c[ok]]
        cols += [c[ok], a[ok]]
    rows, cols = np.concatenate(rows), np.concatenate(cols)
    lap = sparse.coo_matrix((np.ones(len(rows)), (rows, cols)), (n, n)).tocsr()
    A = sparse.diags(np.asarray(lap.sum(1)).ravel()) - lap
    rhs = np.zeros(n)
    for x, y, r, amps in sinks:
        cells = idx[disk(x, y, r)]
        rhs[cells] += amps * rs / len(cells)
    src = idx[disk(*source)]
    A = A + sparse.coo_matrix((np.full(len(src), 1e6), (src, src)), (n, n))
    lone = np.asarray(lap.sum(1)).ravel() == 0
    A = (A + sparse.diags(lone * 1.0)).tocsc()
    v = np.full(mask.shape, np.nan)
    v[mask] = spsolve(A, rhs)
    jx, jy = np.zeros(mask.shape), np.zeros(mask.shape)
    jx[:, :-1] = np.nan_to_num(v[:, 1:] - v[:, :-1]) / rs / res
    jy[:-1] = np.nan_to_num(v[1:] - v[:-1]) / rs / res
    power = sum(amps * v[disk(x, y, r)].mean() for x, y, r, amps in sinks)
    return max(v[disk(x, y, r)].mean() for x, y, r, _ in sinks) * 1000, power, np.hypot(jx, jy)


def check_current():
    step, res = 4, b.RES * 4
    gnd = b.plane_mask()[0][::step, ::step]
    lab, _ = ndimage.label(gnd)
    gnd = lab == lab[int(JGND / res), int(JX / res)]
    top = np.zeros_like(gnd)
    Y, X = np.mgrid[0:gnd.shape[0], 0:gnd.shape[1]] * res
    for t in b.TRACKS:
        if t["net"] == "12V" and t["layer"] == "top":
            for p, q in zip(t["pts"], t["pts"][1:]):
                d = np.array(q) - p
                u = np.clip(((X - p[0]) * d[0] + (Y - p[1]) * d[1]) / (d @ d), 0, 1)
                top |= np.hypot(X - p[0] - u * d[0], Y - p[1] - u * d[1]) <= t["w"] / 2
    probs = []
    each = AMPS / 4
    for name, m, sinks, src in (
            ("GND", gnd, [(x0 + 10.16, b.TY, 1.25, each) for _, _, x0, _, _ in STRIPS], (JX, JGND, 1.25)),
            ("12 V", top, [(x0 + 2.1, 13.2, 1.1, each) for _, _, x0, _, _ in STRIPS], (8.0, 26.92, 3.0))):
        drop, watts, j = solve(m, res, sinks, src)
        far = np.ones_like(m)
        for x, y, r, *_ in sinks + [src]:
            far &= np.hypot(X - x, Y - y) > r + 1.0
        # Ancho equivalente de pista con esa densidad → calentamiento (IPC-2221, cara exterior, 1 oz)
        jmax = np.percentile(j[far & m], 99.9)
        width = AMPS / jmax
        rise = (AMPS / (0.048 * (width * 0.035 * 1550) ** 0.725)) ** (1 / 0.44)
        jy, jx = np.unravel_index(np.argmax(np.where(far & m, j, 0)), m.shape)
        print(f"({jx * res:.1f}, {jy * res:.1f}) {name}: caída {drop:.0f} mV, {watts:.2f} W en el cobre, punto más cargado como {width:.1f} mm "
              f"de pista con {AMPS} A (+{rise:.0f} °C)")
        if rise > 20:
            probs.append(f"{name}: se calienta demasiado (+{rise:.0f} °C)")
    return probs


# Lista de compra por placa para el «BOM Tool» de LCSC (la placa se monta a mano: todo de inserción). Además de lo que
# va en la placa: el 74AHCT125 (va en el zócalo U2). Lo que no vende LCSC va con su tienda en la nota.
EXTRA = [("SN74AHCT125N", "C354152", 1, "U2 (en el zócalo)")]
NOT_LCSC = [("ESP32 DevKit 38 pines (ESP32-WROOM-32D/E, filas a 25,4 mm)", 1, "Amazon/AliExpress"),
            ("Modulo microfono MAX9814 (opcional)", 1, "Amazon/AliExpress o Adafruit 1713"),
            ("Fuente Mean Well GST90A12-P1J (12 V 80 W, clavija 5,5 x 2,1 mm)", 1, "Mouser/DigiKey/RS"),
            ("Cable de red C13 para la fuente", 1, "cualquier tienda")]


def write_shopping():
    import csv
    rows = {}
    for ref, (val, _fp, _rot, lcsc) in PARTS.items():
        key = (lcsc, val)
        rows.setdefault(key, []).append(ref)
    with open(b.OUT / "compra_lcsc_80w.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["LCSC Part Number", "Quantity", "Comment", "Designator"])
        for (lcsc, val), refs in rows.items():
            w.writerow([lcsc, len(refs), val, ",".join(sorted(refs))])
        for val, lcsc, qty, ref in EXTRA:
            w.writerow([lcsc, qty, val, ref])
    with open(b.OUT / "compra_fuera_de_lcsc_80w.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["Pieza", "Cantidad por placa", "Donde"])
        for row in NOT_LCSC:
            w.writerow(row)


if __name__ == "__main__":
    b.OUT.mkdir(parents=True, exist_ok=True)
    problems = b.drc() + b.check_plane() + check_current()
    print("\n".join(problems) if problems else "DRC y corriente: sin problemas")
    if problems:
        raise SystemExit(1)
    z = b.build_gerbers()
    for side in ("top", "bottom"):
        (b.OUT / f"luces_80w_{side}.svg").write_text(b.preview(side), encoding="utf-8")
    b.write_assembly()
    write_shopping()
    print("ok:", z)
