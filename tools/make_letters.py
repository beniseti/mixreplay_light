"""Genera `src/rkbx_lights/letters_data.json` (letras LED del elemento TEXTO) a partir de los STL de
las letras que se imprimen, `stl_luces/letras_led_v7` (decisión del usuario, 27 diciembre 2026; las hace
Claude 3D Builds y no están en el repositorio): contorno de cada letra, por dónde va la tira (el centro de
su carril) y dónde están los agujeros de los puentes que unen unas letras con otras.

    python tools/make_letters.py stl_luces/letras_led_v7
    python -m rkbx_lights.letters

Solo hace falta si cambian las letras. La tipografía es Archivo Black (SIL OFL 1.1, Omnibus-Type), que deja
vender piezas hechas con sus contornos. Unidades del archivo: las de letters.py (alto de las mayúsculas = 6).
"""

from __future__ import annotations

import json
import struct
import sys
from pathlib import Path

import numpy as np

OUT = Path(__file__).resolve().parents[1] / "src" / "rkbx_lights" / "letters_data.json"
GRID_H = 6
CAP_MM = 100.0      # alto de las mayúsculas en los STL
U = GRID_H / CAP_MM
GAP_MM = 8.0        # hueco entre dos letras
SPACE_MM = 35.0     # ancho de un espacio
RES = 0.02          # rejilla para el recorrido, en unidades (0,33 mm)
Z_WALL, Z_LANE, Z_HOLE = 15.0, 12.3, 6.0      # paredes, carril de la tira y puentes (mm)
LANE_MM = 12.6      # ancho del carril
BRIDGE_Y = (16.0, 84.0)      # altura del centro de los agujeros de los puentes (mm)
NAMES = {**{c: c for c in "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"}, "Ñ": "ENE", "!": "exclamacion_cierre",
         "¡": "exclamacion_apertura", "?": "interrogacion_cierre", "¿": "interrogacion_apertura"}


def load(path: Path) -> np.ndarray:
    raw = path.read_bytes()
    n = struct.unpack("<I", raw[80:84])[0]
    assert len(raw) == 84 + 50 * n, f"{path.name}: no es un STL binario"
    return np.frombuffer(raw[84:], dtype=np.dtype([("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")]))["v"].astype(float)


def section(tris: np.ndarray, z: float) -> list[list[tuple[float, float]]]:
    """Contornos cerrados de la pieza cortada a esa altura (mm)."""
    segs = []
    for t in tris[(tris[..., 2].min(1) < z) & (tris[..., 2].max(1) > z)]:
        up = t[:, 2] > z
        k = int(np.argmax(up)) if up.sum() == 1 else int(np.argmin(up))
        cut = []
        for j in ((k + 1) % 3, (k + 2) % 3):
            lo, hi = sorted((tuple(t[k]), tuple(t[j])))         # siempre en el mismo orden: la arista vecina da el mismo punto
            f = (z - lo[2]) / (hi[2] - lo[2])
            cut.append((round(lo[0] + f * (hi[0] - lo[0]), 3), round(lo[1] + f * (hi[1] - lo[1]), 3)))
        if cut[0] != cut[1]:
            segs.append(cut)
    ends: dict = {}
    for i, (p, q) in enumerate(segs):
        ends.setdefault(p, []).append(i)
        ends.setdefault(q, []).append(i)
    used, loops = set(), []
    for i in range(len(segs)):
        if i in used:
            continue
        used.add(i)
        loop = list(segs[i])
        while loop[-1] != loop[0]:
            nxt = next((j for j in ends[loop[-1]] if j not in used), None)
            if nxt is None:
                break
            used.add(nxt)
            p, q = segs[nxt]
            loop.append(q if p == loop[-1] else p)
        if len(loop) > 3:
            loops.append(loop[:-1])
    return loops


def inside(p, poly) -> bool:
    n = 0
    for a, b in zip(poly, poly[1:] + poly[:1]):
        if (a[1] <= p[1] < b[1]) or (b[1] <= p[1] < a[1]):
            n += a[0] + (p[1] - a[1]) * (b[0] - a[0]) / (b[1] - a[1]) > p[0]
    return n % 2 == 1


def outline(tris: np.ndarray) -> list:
    """El contorno de la letra y sus huecos. En las paredes van uno dentro de otro: letra, canal, canal por dentro
    y hueco (el de la O); los signos y la Ñ tienen dos cuerpos, unidos solo por el fondo."""
    wall = section(tris, Z_WALL)
    return [p for i, p in enumerate(wall) if sum(inside(p[0], q) for j, q in enumerate(wall) if j != i) % 4 in (0, 3)]


def opened(img: np.ndarray, r: int) -> np.ndarray:
    """Quita lo más estrecho que 2 r (números y flechas grabados fuera del carril)."""
    yy, xx = np.mgrid[-r:r + 1, -r:r + 1]
    disc = (xx ** 2 + yy ** 2 <= r * r).astype(float)
    size = [img.shape[0] + 2 * r, img.shape[1] + 2 * r]
    fd = np.fft.rfft2(disc, size)
    conv = lambda a: np.fft.irfft2(np.fft.rfft2(a.astype(float), size) * fd, size)[r:-r, r:-r]
    eroded = conv(img) > disc.sum() - 0.5
    return conv(eroded) > 0.5


def fill(polys, w: int, h: int) -> np.ndarray:
    """Relleno par-impar de los contornos (en unidades) sobre una rejilla de RES."""
    img = np.zeros((h, w), bool)
    ys = (np.arange(h) + 0.5) * RES
    for j, y in enumerate(ys):
        xs = []
        for p in polys:
            for (x0, y0), (x1, y1) in zip(p, p[1:] + p[:1]):
                if (y0 <= y < y1) or (y1 <= y < y0):
                    xs.append(x0 + (y - y0) * (x1 - x0) / (y1 - y0))
        xs.sort()
        for a, b in zip(xs[0::2], xs[1::2]):
            i0, i1 = int(np.ceil(a / RES - 0.5)), int(np.floor(b / RES - 0.5))
            img[j, max(0, i0):max(0, min(w, i1 + 1))] = True
    return img


def thin(img: np.ndarray) -> np.ndarray:
    """Adelgazamiento de Zhang-Suen."""
    im = img.copy().astype(np.uint8)
    while True:
        changed = False
        for step in (0, 1):
            p = np.pad(im, 1)
            P2, P3, P4, P5 = p[:-2, 1:-1], p[:-2, 2:], p[1:-1, 2:], p[2:, 2:]
            P6, P7, P8, P9 = p[2:, 1:-1], p[2:, :-2], p[1:-1, :-2], p[:-2, :-2]
            nb = [P2, P3, P4, P5, P6, P7, P8, P9]
            B = sum(n.astype(int) for n in nb)
            A = sum(((nb[k] == 0) & (nb[(k + 1) % 8] == 1)).astype(int) for k in range(8))
            c1 = (P2 * P4 * P6 == 0) if step == 0 else (P2 * P4 * P8 == 0)
            c2 = (P4 * P6 * P8 == 0) if step == 0 else (P2 * P6 * P8 == 0)
            rm = (im == 1) & (B >= 2) & (B <= 6) & (A == 1) & c1 & c2
            if rm.any():
                im[rm] = 0
                changed = True
        if not changed:
            return im.astype(bool)


NB = [(-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1)]
RING = [(-1, 0), (-1, 1), (0, 1), (1, 1), (1, 0), (1, -1), (0, -1), (-1, -1)]


def trace(sk: np.ndarray, min_spur: float = 0.8) -> list[list[tuple[int, int]]]:
    """Esqueleto → polilíneas: nudos por número de cruce (puntas y cruces de verdad, no los
    escalones de las diagonales), ramitas cortas fuera y tramos unidos en los nudos de dos."""
    pts = set(zip(*np.nonzero(sk)))
    nbs = lambda p: [(p[0] + a, p[1] + b) for a, b in NB if (p[0] + a, p[1] + b) in pts]

    def cn(p):
        ring = [(p[0] + a, p[1] + b) in pts for a, b in RING]
        return sum(1 for k in range(8) if not ring[k] and ring[(k + 1) % 8])
    node_px = {p for p in pts if cn(p) != 2}
    cluster, cid = {}, 0                                      # nudos juntos = un nudo
    for p in node_px:
        if p in cluster:
            continue
        stack = [p]
        while stack:
            q = stack.pop()
            if q in cluster:
                continue
            cluster[q] = cid
            stack += [r for r in nbs(q) if r in node_px and r not in cluster]
        cid += 1
    edges, seen = [], set()
    for s in node_px:
        for n in nbs(s):
            if n in node_px or (s, n) in seen:
                continue
            line, prev, cur = [s], s, n
            while cur not in node_px:
                seen.add(cur)
                line.append(cur)
                nxt = [q for q in nbs(cur) if q != prev and q not in line and (q not in seen or q in node_px)]
                if not nxt:
                    break
                nxt.sort(key=lambda q: (q not in node_px, abs(q[0] - cur[0]) + abs(q[1] - cur[1])))
                prev, cur = cur, nxt[0]
            line.append(cur)
            seen.add((s, n))
            if cur in node_px:
                seen.add((cur, line[-2]))
            a, b = cluster.get(s), cluster.get(cur, -1 - len(edges))
            if not any(e[2] == line[::-1] for e in edges):
                edges.append([a, b, line])
    if not edges and pts:                                     # anillo sin nudos (la O)
        s = min(pts); line, prev, cur = [s], None, s
        while True:
            nxt = [q for q in nbs(cur) if q != prev and q not in line]
            if not nxt:
                break
            prev, cur = cur, nxt[0]; line.append(cur)
        return [line + [s]]
    plen = lambda ln: sum(np.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(ln, ln[1:])) * RES
    def degree():
        d = {}
        for a, b, _ in edges:
            d[a] = d.get(a, 0) + 1; d[b] = d.get(b, 0) + 1
        return d
    changed = True
    while changed:                                            # ramitas cortas hacia las esquinas
        changed = False
        d = degree()
        for e in list(edges):
            a, b, ln = e
            if plen(ln) < min_spur and ((d[a] == 1 and d[b] >= 3) or (d[b] == 1 and d[a] >= 3)):
                edges.remove(e); changed = True; break
    changed = True
    while changed:                                            # unir en los nudos de dos tramos
        changed = False
        d = degree()
        for node, k in d.items():
            if k != 2:
                continue
            two = [e for e in edges if node in (e[0], e[1])]
            if len(two) != 2 or two[0] is two[1]:
                continue
            e1, e2 = two
            l1 = e1[2] if e1[1] == node else e1[2][::-1]
            l2 = e2[2] if e2[0] == node else e2[2][::-1]
            a = e1[0] if e1[1] == node else e1[1]
            b = e2[1] if e2[0] == node else e2[0]
            edges.remove(e1); edges.remove(e2)
            edges.append([a, b, l1 + l2[1:]])
            changed = True
            break
    return [e[2] for e in edges]


def simplify(pts, tol: float):
    if len(pts) < 3:
        return pts
    a, b = np.array(pts[0]), np.array(pts[-1])
    d = b - a
    n = np.hypot(*d)
    arr = np.array(pts)
    dist = (np.abs(d[0] * (arr[:, 1] - a[1]) - d[1] * (arr[:, 0] - a[0])) / n if n > 1e-9
            else np.hypot(*(arr - a).T))
    i = int(np.argmax(dist))
    if dist[i] > tol:
        return simplify(pts[:i + 1], tol)[:-1] + simplify(pts[i:], tol)
    return [pts[0], pts[-1]]


def order(lines):
    """Une las polilíneas en el orden en que iría la tira: siempre la más cercana a donde acabó."""
    left, out, pos = list(lines), [], None
    while left:
        if pos is None:
            k, rev = min(range(len(left)), key=lambda i: (-max(p[1] for p in left[i]), min(p[0] for p in left[i]))), False
        else:
            k, rev = min(((i, r) for i in range(len(left)) for r in (False, True)),
                         key=lambda t: np.hypot(*np.subtract(left[t[0]][-1 if t[1] else 0], pos)))
        ln = left.pop(k)
        ln = ln[::-1] if rev else ln
        out.append(ln)
        pos = ln[-1]
    return out


def smooth(p: list) -> list:
    """Un contorno cerrado con menos puntos (0,1 mm de diferencia como mucho)."""
    k = max(range(len(p)), key=lambda i: np.hypot(*np.subtract(p[i], p[0])))
    return simplify(p[:k + 1], 0.006)[:-1] + simplify(p[k:] + p[:1], 0.006)[:-1]


def grow(line: list, img: np.ndarray, back: float) -> list:
    """Alarga las dos puntas de un trazo hasta el final de su carril: al adelgazarlo se quedan cortas."""
    pts = [np.array(p, float) for p in line]
    for end in (0, -1):
        p, q = pts[end], pts[1 if end == 0 else -2]
        d = (p - q) / max(1e-9, np.hypot(*(p - q)))
        s = 0.0
        while s < 1.2:
            x, y = p + d * (s + RES)
            r, c = int(y / RES), int(x / RES)
            if not (0 <= r < img.shape[0] and 0 <= c < img.shape[1]) or not img[r, c]:
                break
            s += RES
        pts[end] = p + d * max(0.0, s - back)
    return [tuple(p) for p in pts]


def edges(tris: np.ndarray) -> list:
    """[izquierda, derecha] de la letra a la altura de cada puente (mm), o None si ahí no hay agujero."""
    out = []
    wall, low = section(tris, Z_WALL), section(tris, Z_HOLE)
    def cross(polys, y):
        return sorted(p[0] + (y - p[1]) * (q[0] - p[0]) / (q[1] - p[1])
                      for poly in polys for p, q in zip(poly, poly[1:] + poly[:1]) if (p[1] <= y < q[1]) or (q[1] <= y < p[1]))
    for y in BRIDGE_Y:
        a, b = cross(wall, y + 0.01), cross(low, y + 0.01)
        side = [] if a else [None, None]             # ahí no hay letra: el «¡» no llega tan alto
        for k in (0, -1) if a else ():
            hole = not b or abs(b[k] - a[k]) > 1.0        # con agujero, la pared empieza más adentro
            side.append(round(float(a[k]) * U, 4) if hole else None)
        out.append(side)
    return out


def main(folder: str) -> None:
    data = {"font": "Archivo Black (SIL OFL 1.1, Omnibus-Type)", "advance": {" ": round(SPACE_MM * U, 4)},
            "outline": {" ": []}, "strokes": {" ": []}, "bridge": {}}
    for ch, name in NAMES.items():
        tris = load(Path(folder) / "cuerpos_negros" / f"{name}_cuerpo.stl")
        polys = [smooth([(x * U, y * U) for x, y in p[::-1]]) for p in outline(tris)]     # fuera como las agujas del reloj y los huecos al revés: así lo quiere Three.js
        data["advance"][ch] = round((tris[..., 0].max() + GAP_MM) * U, 4)
        data["outline"][ch] = [[[round(x, 4), round(y, 4)] for x, y in p] for p in polys]
        ymin = min(y for p in polys for _, y in p)
        cut = [[(x * U, y * U - ymin) for x, y in p] for p in section(tris, Z_LANE)]
        full = [[(x, y - ymin) for x, y in p] for p in polys]
        w, h = (int(max(p[i] for q in full for p in q) / RES) + 3 for i in (0, 1))
        lane = opened(fill(full, w, h) & ~fill(cut, w, h), int(LANE_MM * U / 2 / RES) - 2)
        strokes = []
        for ln in order(trace(thin(lane), 0.55)):
            pts = simplify([((c + 0.5) * RES, (r + 0.5) * RES) for r, c in ln], 0.05)
            if len(pts) >= 2 and sum(np.hypot(*np.subtract(b, a)) for a, b in zip(pts, pts[1:])) > 0.2:
                strokes.append([[round(x, 3), round(y + ymin, 3)] for x, y in (grow(pts, lane, 0.05) if pts[0] != pts[-1] else pts)])
        data["strokes"][ch] = strokes
        data["bridge"][ch] = edges(tris)
        run = sum(np.hypot(*np.subtract(b, a)) for s in strokes for a, b in zip(s, s[1:])) / U
        print(f"{ch} {len(polys)} contornos · {len(strokes)} trazos · {run:.0f} mm de tira (por área, {lane.sum() * (RES / U) ** 2 / LANE_MM:.0f}) · {data['bridge'][ch]}")
    OUT.write_text(json.dumps(data, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")
    print("Escrito", OUT)


if __name__ == "__main__":
    main(sys.argv[1])
