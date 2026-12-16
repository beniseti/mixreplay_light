"""PCB de las luces para 150 W (12,5 A a 12 V), para montar a mano con el ESP32 DevKit en zócalos.

Uso:  python docs/src/pcb_luces_150w.py      (necesita numpy y scipy)
Salida: docs/pcb/luces_150w/  (gerbers/*, zip, BOM, CPL y vistas SVG)

Decisión del usuario (16 diciembre 2026): la placa que monta él con el DevKit tiene que aguantar 150 W.
Misma electrónica y mismos pines que `pcb_luces.py` (de ahí salen las comprobaciones y los Gerbers); cambia
todo lo que lleva corriente:
- entrada por borna de 30 A (un conector DC redondo solo aguanta 5 A);
- fusible de coche mini de 20 A en portafusibles (12,5 A seguidos piden uno de 20: se usan al 75 %);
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
b.W, b.H, b.NAME = 100.0, 84.0, "mixlight_150w"
b.OUT = b.OUT / "luces_150w"
DX, DY = 10.0, 14.0                       # la electrónica, respecto a la placa de 5 A
b.ESP_BOX = (37.8 + DX, 38.7 + DY, 93.5 + DX, 66.7 + DY)
pad, track, sline, srect, stext, scircle, PARTS = b.pad, b.track, b.sline, b.srect, b.stext, b.scircle, b.PARTS
AMPS = 12.5

# ------------------------------------------------------------------ entrada, fusible y tiras
JX, JY = 8.0, 5.5
pad("J1", 1, JX, JY, "12V_IN", d=4.0, drill=1.8, shape="rect", solid=True)
pad("J1", 2, JX + 7.62, JY, "GND", d=4.0, drill=1.8, solid=True)
srect(JX - 3.9, 0.3, JX + 11.5, 12.6)
stext(JX, 10.0, "+12V", 1.2)
stext(JX + 7.62, 10.0, "GND", 1.2)
PARTS["J1"] = ("JL636-76202G01", "TerminalBlock_P7.62mm_1x02", 0, "C2913257")
# Portafusibles Keystone 3568 (huella de KiCad, en vertical): dos patas por polo
for k, (y, net) in enumerate(((17.0, "12V_IN"), (26.92, "12V"))):
    for x in (6.3, 9.7):
        pad("F1", k + 1, x, y, net, d=2.78, drill=1.78)
srect(4.6, 13.96, 11.4, 29.96)
stext(8.0, 22.6, "F1 20A", 1.0)
PARTS["F1"] = ("3568", "Fuseholder_Blade_Mini_Keystone_3568", 90, "C3205378")

STRIPS = [("J2", "F2", 27.0, 4, 14), ("J3", "F3", 46.0, 3, 27), ("J4", "F4", 65.0, 2, 33), ("J5", "F5", 84.0, 1, 32)]
RX = {}
for ref, fus, x0, tira, gpio in STRIPS:
    RX[tira] = x0 + 5.08
    b.terminal(ref, [x0, x0 + 5.08, x0 + 10.16], [f"V{tira}", f"T{tira}", "GND"], ["+12", "DAT", "GND"],
               f"TIRA {tira} (GPIO {gpio})")
    PARTS[ref] = ("KF128-5.08-3P", "TerminalBlock_P5.08mm_1x03", 0, "")
    # MF-RG400 (huella de KiCad): patas a 5,1 mm con 1,2 de desvío
    pad(fus, 1, x0 - 3.0, 12.0, f"V{tira}", d=2.2, drill=1.05)
    pad(fus, 2, x0 + 2.1, 13.2, "12V", d=2.2, drill=1.05)
    srect(x0 - 5.5, 11.0, x0 + 4.6, 14.2)
    stext(x0 - 0.5, 15.2, f"{fus} 4A", 0.8)
    PARTS[fus] = ("MF-RG400", "Fuse_Bourns_MF-RG400", 0, "")

# ------------------------------------------------------------------ 5 V (tras un diodo)
pad("D1", 1, 10.84, 34.3, "12V_L", d=1.8, drill=1.1, shape="rect")
pad("D1", 2, 21.0, 34.3, "12V", d=1.8, drill=1.1)
srect(13.3, 32.95, 18.5, 35.65)
sline(0.4, (14.2, 33.0), (14.2, 35.6))
stext(15.9, 32.0, "D1 1N5819", 0.8)
PARTS["D1"] = ("1N5819", "D_DO-41_P10.16mm", 0, "")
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
PARTS["C1"] = ("100uF 25V radial 8mm", "CP_Radial_D8.0mm_P2.54mm", 0, "")
for ref in ("C2", "C3"):
    PARTS[ref] = ("100uF 16V radial 6.3mm", "CP_Radial_D6.3mm_P2.54mm", 0, "")
CX, YT, YB = 56.52 + DX, 28.0 + DY, 35.62 + DY
pad("C4", 1, CX - 4.02, YT + 2, "5V", d=1.6, drill=0.8)
pad("C4", 2, CX - 4.02, YT + 7.08, "GND", d=1.6, drill=0.8)
srect(CX - 5.22, YT + 3, CX - 2.82, YT + 6.1)
stext(CX - 5.7, YT + 4.9, "C4", 0.8, anchor="end")
PARTS["C4"] = ("100nF 50V ceramic P5.08", "C_Disc_P5.08mm", 90, "")

# ------------------------------------------------------------------ 74AHCT125, resistencias y ESP32
for i in range(7):
    pad("U2", i + 1, CX + 2.54 * i, YB, b.U2[i + 1], d=1.6, drill=0.8, shape="circle" if i else "rect")
    pad("U2", 14 - i, CX + 2.54 * i, YT, b.U2[14 - i], d=1.6, drill=0.8)
srect(CX - 1.9, YT - 1.3, CX + 17.14, YB + 1.3)
sline(0.15, (CX - 1.9, YT + 3.0), (CX - 0.9, YT + 3.81), (CX - 1.9, YT + 4.62))
stext(CX + 7.62, YT + 4.35, "U2 74AHCT125", 0.9)
stext(CX - 0.2, YB + 2.6, "1", 0.8)
PARTS["U2"] = ("DIP-14 IC socket", "DIP-14_W7.62mm_Socket", 0, "")
for tira, x in RX.items():
    pad(f"R{tira}", 1, x, 14.0 + DY, f"T{tira}", d=1.6, drill=0.8)
    pad(f"R{tira}", 2, x, 24.16 + DY, f"T{tira}_OUT", d=1.6, drill=0.8)
    srect(x - 1.3, 15.8 + DY, x + 1.3, 22.36 + DY)
    stext(x + 1.8, 19.5 + DY, f"R{tira}", 0.8, anchor="start")
    stext(x + 1.8, 21.0 + DY, "330", 0.8, anchor="start")
    PARTS[f"R{tira}"] = ("330R 1/4W axial", "R_Axial_P10.16mm", 90, "")
ROW_T, ROW_B, X5V = b.ROW_T + DY, b.ROW_B + DY, b.X5V + DX
for row, labels, y in (("T", b.TOP_ROW, ROW_T), ("B", b.BOT_ROW, ROW_B)):
    for i, lab in enumerate(labels):
        pad("ESP", f"{row}{i}", X5V + 2.54 * i, y, b.ESP_NET.get(lab, f"NC_{row}{i}"),
            shape="rect" if (row, i) == ("T", 0) else "circle")
        if row == "T" and lab in ("5V", "GND", "D14", "D27", "D33", "D32", "3V3"):
            stext(X5V + 2.54 * i, y + 3.0, lab, 0.75)
    srect(X5V - 1.6, y - 1.4, X5V + 47.32, y + 1.4)
    PARTS[f"ESP_{row}"] = ("Female header 1x19 2.54mm", "PinSocket_1x19_P2.54mm", 0, "")
stext(74.0, 64.5, "ESP32 DEVKIT 38 PINES", 1.3)
stext(74.0, 67.0, "USB A LA IZQUIERDA - ANTENA FUERA DE LA PLACA", 0.85)
sline(0.2, (52.5, 71.5), (48.5, 71.5))
sline(0.2, (49.6, 70.8), (48.5, 71.5), (49.6, 72.2))
stext(54.0, 72.0, "USB", 0.9, anchor="start")

for x, y in ((3.5, 48.0), (3.5, 80.5), (44.5, 80.5), (96.5, 30.0)):
    b.NPTH.append((x, y, 3.2))
    scircle(x, y, 2.9)
for x1, y1, x2, y2 in b.qr_light_rects():
    b.SILK.append(("rect", x1, y1 + DY, x2, y2 + DY))
stext(b.QR_X0 + 11.1, b.QR_Y0 + DY + 23.5, "MIXREPLAY.COM", 1.1)
stext(19.0, 76.0, "MIXLIGHT 150W", 1.3)
stext(19.0, 78.4, "12V 12.5A MAX  V1  2026", 0.9)

# ------------------------------------------------------------------ pistas
P12 = 9.0
track("top", "12V_IN", 6.0, (JX, JY), (8.0, 17.0))
track("top", "12V_IN", 2.4, (6.3, 17.0), (9.7, 17.0))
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
    gnd = lab == lab[int(JY / res), int((JX + 7.62) / res)]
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
            ("GND", gnd, [(x0 + 10.16, b.TY, 1.25, each) for _, _, x0, _, _ in STRIPS], (JX + 7.62, JY, 2.0)),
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


if __name__ == "__main__":
    b.OUT.mkdir(parents=True, exist_ok=True)
    problems = b.drc() + b.check_plane() + check_current()
    print("\n".join(problems) if problems else "DRC y corriente: sin problemas")
    if problems:
        raise SystemExit(1)
    z = b.build_gerbers()
    for side in ("top", "bottom"):
        (b.OUT / f"luces_150w_{side}.svg").write_text(b.preview(side), encoding="utf-8")
    b.write_assembly()
    print("ok:", z)
