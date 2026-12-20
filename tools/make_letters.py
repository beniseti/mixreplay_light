"""Genera `src/rkbx_lights/letters_data.json` (letras LED del elemento TEXTO) a partir de una
tipografía con licencia libre: contorno de cada letra (la caja) y su esqueleto (por dónde va la tira,
por el centro de cada trazo, en el fondo).

Solo hace falta para volver a generarlo; la app no lo usa. Tipografía elegida por el usuario
(20 diciembre 2026): Archivo Black (SIL OFL 1.1, https://github.com/Omnibus-Type/ArchivoBlack; la OFL
deja vender piezas hechas con sus contornos). Necesita fontTools (no es dependencia del proyecto):

    pip install --target <carpeta> fonttools
    PYTHONPATH=<carpeta> python tools/make_letters.py ArchivoBlack-Regular.ttf

Unidades del archivo: las de la fuente de letters.py (alto de las mayúsculas = 6).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

CHARS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-!? "
OUT = Path(__file__).resolve().parents[1] / "src" / "rkbx_lights" / "letters_data.json"
GRID_H = 6
RES = 0.02          # rejilla para el esqueleto, en unidades (6 = alto de letra → 300 px)


def flatten(glyph_set, name: str, steps: int = 8) -> list[list[tuple[float, float]]]:
    from fontTools.pens.recordingPen import RecordingPen
    pen = RecordingPen()
    glyph_set[name].draw(pen)
    out, cur = [], []
    for op, args in pen.value:
        if op == "moveTo":
            cur = [args[0]]
        elif op == "lineTo":
            cur.append(args[0])
        elif op == "qCurveTo":
            pts = list(args)
            p0 = cur[-1]
            # puntos implícitos entre controles seguidos (TrueType)
            ctrls, end = pts[:-1], pts[-1]
            segs = []
            for k, c in enumerate(ctrls):
                nxt = end if k == len(ctrls) - 1 else ((c[0] + ctrls[k + 1][0]) / 2, (c[1] + ctrls[k + 1][1]) / 2)
                segs.append((c, nxt))
            for c, e in segs:
                for i in range(1, steps + 1):
                    t = i / steps
                    cur.append(((1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * c[0] + t * t * e[0],
                                (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * c[1] + t * t * e[1]))
                p0 = e
        elif op == "curveTo":
            c1, c2, e = args
            p0 = cur[-1]
            for i in range(1, steps + 1):
                t = i / steps
                cur.append(tuple((1 - t) ** 3 * p0[j] + 3 * (1 - t) ** 2 * t * c1[j] + 3 * (1 - t) * t * t * c2[j]
                                 + t ** 3 * e[j] for j in range(2)))
        elif op in ("closePath", "endPath"):
            if len(cur) > 2:
                out.append(cur)
            cur = []
    return out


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


def main(font_path: str) -> None:
    from fontTools.ttLib import TTFont
    f = TTFont(font_path)
    cap = f["OS/2"].sCapHeight
    k = GRID_H / cap
    gs, cmap, hmtx = f.getGlyphSet(), f.getBestCmap(), f["hmtx"]
    data = {"font": "Archivo Black (SIL OFL 1.1, Omnibus-Type)", "advance": {}, "outline": {}, "strokes": {}}
    for ch in CHARS:
        name = cmap[ord(ch)]
        adv, lsb = hmtx[name]
        polys = [[(x * k, y * k) for x, y in p] for p in flatten(gs, name)]
        data["advance"][ch] = round(adv * k, 4)
        data["outline"][ch] = [[[round(x, 4), round(y, 4)] for x, y in p] for p in polys]
        if not polys:
            data["strokes"][ch] = []
            continue
        xmax = max(x for p in polys for x, _ in p) + 0.1
        ymax = max(y for p in polys for _, y in p) + 0.1
        ymin = min(0.0, min(y for p in polys for _, y in p))
        shifted = [[(x, y - ymin) for x, y in p] for p in polys]
        img = fill(shifted, int(xmax / RES) + 2, int((ymax - ymin) / RES) + 2)
        lines = trace(thin(img))
        strokes = []
        for ln in order(lines):
            pts = [((c + 0.5) * RES, (r + 0.5) * RES + ymin) for r, c in ln]
            pts = simplify(pts, 0.05)
            if len(pts) >= 2 and sum(np.hypot(*np.subtract(b, a)) for a, b in zip(pts, pts[1:])) > 0.2:
                strokes.append([[round(x, 3), round(y, 3)] for x, y in pts])
        data["strokes"][ch] = strokes
        print(ch, len(polys), "contornos ·", len(strokes), "trazos")
    OUT.write_text(json.dumps(data, separators=(",", ":")), encoding="utf-8")
    print("Escrito", OUT)


if __name__ == "__main__":
    main(sys.argv[1])
