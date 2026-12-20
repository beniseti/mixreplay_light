"""Letras LED imprimibles (elemento TEXTO): diseño propio a partir de la fuente de trazos de letters.py.

Cada letra es un canal que sigue sus trazos (la tira LED va pegada en el fondo, mirando hacia fuera)
con paredes alrededor, de pie sobre un zócalo. Se imprime tumbada, con la espalda en la cama: todo
sube recto, sin voladizos (se calcula como un mapa de alturas sobre una rejilla fina).

- Dos agujeros en el fondo, al principio del primer trazo y al final del último, para pasar los
  conectores JST-SM de 3 pines (entra y sale el cable de datos).
- Las letras se unen entre sí con machos: el zócalo lleva una cola de milano macho a la derecha y el
  hueco hembra a la izquierda; se encajan deslizándolas desde atrás.
- Difusor: tapa plana que entra a presión entre las paredes del canal.

Sin dependencias nuevas (numpy ya lo usa el proyecto).
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np

from . import letters as L
from .stl import Mesh, Part


@dataclass
class LetterOptions:
    strip_width: float = 12.0       # ancho de la tira LED (mm)
    wall: float = 2.0               # grosor de las paredes del canal
    floor: float = 2.0              # fondo (la espalda de la letra)
    depth: float = 20.0             # profundidad total de la letra (fondo + pared)
    clearance: float = 0.3          # holgura de difusor y machos
    res: float = 0.8                # rejilla (mm): el borde se interpola, así que no se ven escalones
    jst: tuple[float, float] = (13.0, 8.0)   # agujero para el conector JST-SM de 3 pines (mm)
    plinth_h: float = 14.0          # alto del zócalo (en el plano de la letra)
    diffuser: float = 1.2           # grosor de la tapa junto a las paredes (como los otros difusores)
    center: float = 0.4             # grosor en medio: lo justo para imprimir y que pase la luz (PLA blanco)
    border: float = 3.4             # ancho del borde grueso (1 mm plano + 2,4 de curva en los otros)
    rib_pitch: float = 2.5          # nervios por dentro, como los otros difusores
    rib_width: float = 1.0
    plug: float = 10.0              # lo que entra el faldón del difusor en la letra
    skirt: float = 1.2              # grosor del faldón

    @property
    def unit(self) -> float:        # mm por unidad de la rejilla de la fuente
        return L.LETTER_H_M * 1000 / L.GRID_H

    @property
    def inner(self) -> float:       # medio ancho del canal por dentro
        return self.strip_width / 2 + 1.0

    @property
    def outer(self) -> float:
        return self.inner + self.wall


def _segments(ch: str, u: float) -> np.ndarray:
    segs = [(a[0] * u, a[1] * u, b[0] * u, b[1] * u) for st in L.FONT[ch] for a, b in zip(st, st[1:])]
    return np.array(segs, dtype=float).reshape(-1, 4)


def _dist(px: np.ndarray, py: np.ndarray, segs: np.ndarray) -> np.ndarray:
    """Distancia de cada punto al trazo más cercano."""
    best = np.full(px.shape, np.inf)
    for x0, y0, x1, y1 in segs:
        dx, dy = x1 - x0, y1 - y0
        ll = dx * dx + dy * dy
        t = np.clip(((px - x0) * dx + (py - y0) * dy) / ll, 0, 1) if ll > 0 else 0.0
        best = np.minimum(best, np.hypot(px - (x0 + t * dx), py - (y0 + t * dy)))
    return best


def _inside(px, py, ch: str, u: float, grow: float = 0.0) -> np.ndarray:
    """Dentro del contorno de la letra (par-impar), ensanchado `grow` mm (negativo = encoger)."""
    inside = np.zeros(px.shape, bool)
    edges = []
    for poly in L.OUTLINE[ch]:
        pts = [(x * u, y * u) for x, y in poly]
        for (x0, y0), (x1, y1) in zip(pts, pts[1:] + pts[:1]):
            edges.append((x0, y0, x1, y1))
            if y0 == y1:
                continue
            cr = ((y0 <= py) & (py < y1)) | ((y1 <= py) & (py < y0))
            xi = x0 + (py - y0) * (x1 - x0) / (y1 - y0)
            inside ^= cr & (px < xi)
    if grow and edges:
        d = _dist(px, py, np.array(edges))
        inside = (inside | (d <= grow)) if grow > 0 else (inside & (d > -grow))
    return inside


def _dovetail(x, y, x_root: float, sign: float, yc: float, grow: float = 0.0) -> np.ndarray:
    """Cola de milano en planta: raíz en x_root, crece hacia `sign`, 10 mm de largo, 8→12 mm de ancho."""
    s = (x - x_root) * sign
    half = 4.0 + 2.0 * np.clip(s / 10.0, 0, 1) + grow
    return (s >= -grow) & (s <= 10.0 + grow) & (np.abs(y - yc) <= half)


def letter_heights(ch: str, o: LetterOptions | None = None) -> tuple[np.ndarray, float, float]:
    """Mapa de alturas de la letra (filas = y, columnas = x) y su origen (x0, y0) en mm."""
    o = o or LetterOptions()
    u, segs = o.unit, _segments(ch, o.unit)
    adv = L.ADV[ch] * u
    c = adv / 2                                               # centro de la letra en x
    pl_top, pl_bot = -o.outer + 3.0, -o.outer + 3.0 - o.plinth_h
    x0, x1 = c - adv / 2 - 0.5, c + adv / 2 + 11.0
    ys_ = [y for p in L.OUTLINE[ch] for _, y in p] or [0.0]
    y0, y1 = min(pl_bot, min(ys_) * u - o.outer) - 1.0, max(ys_) * u + o.outer + 1.0
    xs = np.arange(x0, x1, o.res) + o.res / 2
    ys = np.arange(y0, y1, o.res) + o.res / 2
    px, py = np.meshgrid(xs, ys)
    h = np.zeros(px.shape)
    body = _inside(px, py, ch, u)
    if body.any():
        d = _dist(px, py, segs) if len(segs) else np.full(px.shape, np.inf)
        h[body] = o.depth
        h[body & ~_inside(px, py, ch, u, -o.wall)] = o.depth          # paredes del contorno
        inner = _inside(px, py, ch, u, -o.wall)
        h[inner] = o.floor                                            # caja hueca: fondo + paredes
        # agujeros para los conectores: al principio del primer trazo y al final del último
        strokes = L.FONT[ch]
        for (hx, hy), (nx, ny) in ((strokes[0][0], strokes[0][1]), (strokes[-1][-1], strokes[-1][-2])):
            vx, vy = nx - hx, ny - hy
            n = max(1e-9, float(np.hypot(vx, vy)))
            vx, vy = vx / n, vy / n
            k = min(18.0, 0.45 * float(np.hypot(nx - hx, ny - hy)) * u)                   # dentro del trazo
            cx, cy = hx * u + vx * k, hy * u + vy * k
            a = (px - cx) * vx + (py - cy) * vy
            b = -(px - cx) * vy + (py - cy) * vx
            h[(np.abs(a) <= o.jst[0] / 2) & (np.abs(b) <= o.jst[1] / 2) & inner] = 0.0
    # zócalo con los machos: macho a la derecha, hueco a la izquierda
    yc, half = (pl_top + pl_bot) / 2, adv / 2 - o.clearance / 2
    plinth = (np.abs(px - c) <= half) & (py >= pl_bot) & (py <= pl_top)
    plinth |= _dovetail(px, py, c + half, 1.0, yc)
    plinth &= ~_dovetail(px, py, c - half, 1.0, yc, grow=o.clearance)
    h[plinth] = o.depth
    return h, float(xs[0] - o.res / 2), float(ys[0] - o.res / 2)


def diffuser_heights(ch: str, o: LetterOptions | None = None) -> tuple[np.ndarray, float, float]:
    o = o or LetterOptions()
    u, segs = o.unit, _segments(ch, o.unit)
    pad = o.outer + 1
    xs = np.arange(-pad, L.ADV[ch] * u + pad, o.res) + o.res / 2
    ys = np.arange(-pad, L.GRID_H * u + pad, o.res) + o.res / 2
    px, py = np.meshgrid(xs, ys)
    h = np.zeros(px.shape)
    h[_inside(px, py, ch, u, -(o.wall + o.clearance))] = o.diffuser
    return h, float(xs[0] - o.res / 2), float(ys[0] - o.res / 2)


def heightfield_mesh(h: np.ndarray, x0: float, y0: float, res: float) -> Mesh:
    """Sólido cerrado a partir de un mapa de alturas (columnas de 0 a h; 0 = vacío)."""
    tris: list = []
    ny, nx = h.shape

    def quad(a, b, c, d):
        tris.append((a, b, c)); tris.append((a, c, d))
    for j in range(ny):                                     # arriba y abajo, por tramos de la fila
        row, y, i = h[j], y0 + j * res, 0
        while i < nx:
            v = row[i]
            if v <= 0:
                i += 1; continue
            k = i
            while k + 1 < nx and row[k + 1] == v:
                k += 1
            xa, xb = x0 + i * res, x0 + (k + 1) * res
            quad((xa, y, v), (xb, y, v), (xb, y + res, v), (xa, y + res, v))
            quad((xa, y, 0.0), (xa, y + res, 0.0), (xb, y + res, 0.0), (xb, y, 0.0))
            i = k + 1
    pad = np.pad(h, 1)
    dx = pad[1:-1, 1:] - pad[1:-1, :-1]                     # entre columnas i-1 e i (bordes x)
    for j, i in zip(*np.nonzero(dx)):
        a, b = pad[j + 1, i], pad[j + 1, i + 1]             # izquierda, derecha
        x, y, lo, hi = x0 + i * res, y0 + j * res, min(a, b), max(a, b)
        if b > a:                                           # pared mirando a -x
            quad((x, y, lo), (x, y, hi), (x, y + res, hi), (x, y + res, lo))
        else:
            quad((x, y, lo), (x, y + res, lo), (x, y + res, hi), (x, y, hi))
    dy = pad[1:, 1:-1] - pad[:-1, 1:-1]
    for j, i in zip(*np.nonzero(dy)):
        a, b = pad[j, i + 1], pad[j + 1, i + 1]             # abajo, arriba
        x, y, lo, hi = x0 + i * res, y0 + j * res, min(a, b), max(a, b)
        if b > a:                                           # pared mirando a -y
            quad((x, y, lo), (x + res, y, lo), (x + res, y, hi), (x, y, hi))
        else:
            quad((x, y, lo), (x, y, hi), (x + res, y, hi), (x + res, y, lo))
    m = Mesh()
    m.shells.append(tris)
    return m


# ---- Bordes lisos (pedido del usuario: «líneas sin saltitos») ----
# El mapa de alturas de arriba sirve para comprobar medidas; la malla se hace con campos con signo
# (distancia al borde, + dentro) y «marching squares»: el borde se interpola dentro de cada celda,
# así las curvas y diagonales salen lisas en lugar de escalonadas.

def _poly_sdf(px, py, polys) -> np.ndarray:
    inside = np.zeros(px.shape, bool)
    edges = []
    for pts in polys:
        for (x0, y0), (x1, y1) in zip(pts, pts[1:] + pts[:1]):
            edges.append((x0, y0, x1, y1))
            if y0 == y1:
                continue
            cr = ((y0 <= py) & (py < y1)) | ((y1 <= py) & (py < y0))
            inside ^= cr & (px < x0 + (py - y0) * (x1 - x0) / (y1 - y0))
    if not edges:
        return np.full(px.shape, -1e9)
    d = _dist(px, py, np.array(edges))
    return np.where(inside, d, -d)


def _rect_sdf(px, py, cx, cy, vx, vy, hw, hh):
    a = (px - cx) * vx + (py - cy) * vy
    b = -(px - cx) * vy + (py - cy) * vx
    return -np.maximum(np.abs(a) - hw, np.abs(b) - hh)


def _dovetail_poly(x_root: float, yc: float, grow: float = 0.0):
    return [(x_root - grow, yc - 4 - grow), (x_root + 10 + grow, yc - 6 - grow),
            (x_root + 10 + grow, yc + 6 + grow), (x_root - grow, yc + 4 + grow)]


def letter_fields(ch: str, o: LetterOptions):
    """Rejilla y campos con signo: (xs, ys, fondo, pared). fondo = 0..floor, pared = floor..depth."""
    u = o.unit
    adv = L.ADV[ch] * u
    c = adv / 2
    pl_top, pl_bot = -o.outer + 3.0, -o.outer + 3.0 - o.plinth_h
    ys_ = [y for p in L.OUTLINE[ch] for _, y in p] or [0.0]
    x0, x1 = c - adv / 2 - 1.0, c + adv / 2 + 11.5
    y0, y1 = min(pl_bot, min(ys_) * u - o.outer) - 1.0, max(ys_) * u + o.outer + 1.0
    xs, ys = np.arange(x0, x1 + o.res, o.res), np.arange(y0, y1 + o.res, o.res)
    px, py = np.meshgrid(xs, ys)
    body = _poly_sdf(px, py, [[(x * u, y * u) for x, y in p] for p in L.OUTLINE[ch]])
    yc, half = (pl_top + pl_bot) / 2, adv / 2 - o.clearance / 2
    plinth = -np.maximum(np.abs(px - c) - half, np.maximum(py - pl_top, pl_bot - py))
    plinth = np.maximum(plinth, _poly_sdf(px, py, [_dovetail_poly(c + half, yc)]))
    plinth = np.minimum(plinth, -_poly_sdf(px, py, [_dovetail_poly(c - half, yc, o.clearance)]))
    holes = np.full(px.shape, -1e9)
    strokes = L.FONT[ch]
    if strokes:
        for (hx, hy), (nx, ny) in ((strokes[0][0], strokes[0][1]), (strokes[-1][-1], strokes[-1][-2])):
            vx, vy = nx - hx, ny - hy
            n = max(1e-9, float(np.hypot(vx, vy)))
            vx, vy = vx / n, vy / n
            k = min(18.0, 0.45 * n * u)
            r = _rect_sdf(px, py, hx * u + vx * k, hy * u + vy * k, vx, vy, o.jst[0] / 2, o.jst[1] / 2)
            holes = np.maximum(holes, np.minimum(r, body - o.wall))
    floor = np.minimum(np.maximum(body, plinth), -holes)
    wall = np.maximum(np.minimum(body, o.wall - body), plinth)
    return xs, ys, floor, wall, body


def _interp(pa, fa, pb, fb):
    if (pa[0], pa[1]) > (pb[0], pb[1]):                     # mismo punto desde las dos celdas
        pa, fa, pb, fb = pb, fb, pa, fa
    t = fa / (fa - fb)
    return (round(pa[0] + (pb[0] - pa[0]) * t, 5), round(pa[1] + (pb[1] - pa[1]) * t, 5))


def contour_solid(xs, ys, f, z0: float, z1: float) -> list:
    """Sólido cerrado {f > 0} × [z0, z1] con el borde interpolado (marching squares)."""
    f = np.where(f == 0, 1e-7, f)
    tris: list = []
    def cap(poly):
        for k in range(1, len(poly) - 1):
            a, b, c = poly[0], poly[k], poly[k + 1]
            tris.append(((*a, z1), (*b, z1), (*c, z1)))
            tris.append(((*a, z0), (*c, z0), (*b, z0)))
    pos = f > 0
    full = pos[:-1, :-1] & pos[1:, :-1] & pos[:-1, 1:] & pos[1:, 1:]
    nx = len(xs) - 1
    for j in range(len(ys) - 1):                            # celdas llenas, por tramos
        row, i = full[j], 0
        while i < nx:
            if not row[i]:
                i += 1; continue
            k = i
            while k + 1 < nx and row[k + 1]:
                k += 1
            ya, yb = round(float(ys[j]), 5), round(float(ys[j + 1]), 5)
            xa, xb = round(float(xs[i]), 5), round(float(xs[k + 1]), 5)
            mids = [(round(float(xs[m]), 5)) for m in range(i, k + 2)]
            # puntos de cada columna en los bordes para que casen con las celdas vecinas
            bot = [(x, ya) for x in mids]
            top = [(x, yb) for x in mids[::-1]]
            cap(bot + top)
            i = k + 1
    some = pos[:-1, :-1] | pos[1:, :-1] | pos[:-1, 1:] | pos[1:, 1:]
    for j, i in zip(*np.nonzero(some & ~full)):
        corners = [((round(float(xs[i]), 5), round(float(ys[j]), 5)), f[j, i]),
                   ((round(float(xs[i + 1]), 5), round(float(ys[j]), 5)), f[j, i + 1]),
                   ((round(float(xs[i + 1]), 5), round(float(ys[j + 1]), 5)), f[j + 1, i + 1]),
                   ((round(float(xs[i]), 5), round(float(ys[j + 1]), 5)), f[j + 1, i])]
        poly = []                                   # recorte de la celda (CCW) a f > 0
        for k in range(4):
            (pa, fa), (pb, fb) = corners[k], corners[(k + 1) % 4]
            if fa > 0:
                poly.append(pa)
            if (fa > 0) != (fb > 0):
                q = _interp(pa, fa, pb, fb)
                poly.append(q)
        if len(poly) < 3:
            continue
        pieces = [poly]                                      # (las sillas, casi nunca, quedan en un trozo)
        for pc in pieces:
            cap(pc)
            n = len(pc)
            for k in range(n):                               # paredes: lados que no son borde de celda
                a, b = pc[k], pc[(k + 1) % n]
                on_edge = (a[0] == b[0] and a[0] in (corners[0][0][0], corners[1][0][0])) or \
                          (a[1] == b[1] and a[1] in (corners[0][0][1], corners[2][0][1]))
                if not on_edge:
                    tris.append(((*a, z0), (*b, z0), (*b, z1)))
                    tris.append(((*a, z0), (*b, z1), (*a, z1)))
    return tris


def smooth_mesh(shells: list) -> Mesh:
    m = Mesh()
    for t in shells:
        if t:
            m.shells.append(t)
    return m


def letter_mesh(ch: str, o: LetterOptions) -> Mesh:
    xs, ys, floor, wall, body = letter_fields(ch, o)
    stop = o.depth - o.diffuser - o.plug                    # tope donde apoya el faldón del difusor
    ledge = np.minimum(body - o.wall + 0.2, o.wall + o.skirt + o.clearance + 0.8 - body)
    return smooth_mesh([contour_solid(xs, ys, np.maximum(floor, wall), 0.0, o.floor),
                        contour_solid(xs, ys, wall, o.floor, o.depth),
                        contour_solid(xs, ys, ledge, o.floor, stop)])


def diffuser_mesh(ch: str, o: LetterOptions) -> Mesh:
    u = o.unit
    pad = o.outer + 1
    xs = np.arange(-pad, L.ADV[ch] * u + pad + o.res, o.res)
    ys = np.arange(-pad - 40, L.GRID_H * u + pad + o.res, o.res)
    px, py = np.meshgrid(xs, ys)
    f = _poly_sdf(px, py, [[(x * u, y * u) for x, y in p] for p in L.OUTLINE[ch]]) - (o.wall + o.clearance)
    # tapa al ras de la letra + faldón de `plug` mm que entra en la letra pegado a las paredes
    # (pedido del usuario: «que encaje 1 cm dentro de la letra con un relieve y quede al ras»)
    # misma sección que los difusores de las tiras: fino en medio (0,4 mm), 1,2 mm en el borde y nervios
    m = (py % o.rib_pitch) - o.rib_pitch / 2
    rib = np.minimum(f, o.rib_width / 2 - np.abs(m))
    edge = np.minimum(f, o.border - f)
    return smooth_mesh([contour_solid(xs, ys, f, 0.0, o.center),
                        contour_solid(xs, ys, np.maximum(edge, rib), o.center, o.diffuser),
                        contour_solid(xs, ys, np.minimum(f, o.skirt - f), o.diffuser, o.diffuser + o.plug)])


def letter_parts(chars: str | None = None, o: LetterOptions | None = None) -> list[Part]:
    o = o or LetterOptions()
    names = {"-": "guion", "!": "exclamacion", "?": "interrogacion"}
    out = []
    for ch in (chars if chars is not None else "".join(c for c in L.FONT if c != " ")):
        if ch not in L.FONT or ch == " ":
            continue
        n = names.get(ch, ch)
        out.append(Part(f"letra_{n}", letter_mesh(ch, o),
                        note="tumbada, la espalda en la cama"))
        out.append(Part(f"difusor_{n}", diffuser_mesh(ch, o),
                        note="PLA blanco, plano"))
    return out


HOW = [
    "Letras LED (diseño propio, 11 cm de alto; todas caben en 18 × 18 × 18 cm). Una pieza por letra + su difusor.",
    "Imprimir: PLA o PETG negro, capa 0,2 mm, sin soportes, tumbada con la espalda en la cama.",
    "Difusor: PLA blanco, con la tapa en la cama. Su faldón entra 1 cm en la letra y la tapa queda al ras.",
    "Tira: se pega en el fondo del canal siguiendo el trazo, desde el agujero de entrada hasta el de salida.",
    "Los dos agujeros del fondo son para los conectores JST-SM de 3 pines (entrada y salida de datos).",
    "Unir letras: la cola de milano del zócalo (derecha) entra en el hueco de la siguiente (izquierda),",
    "deslizándola desde atrás. Si queda dura o floja, cambia --clearance.",
]


def export_letters(out: Path, chars: str | None = None, o: LetterOptions | None = None) -> list[str]:
    out.mkdir(parents=True, exist_ok=True)
    from .stl import _write_parts
    lines = ["Letras LED", ""] + _write_parts(letter_parts(chars, o), out) + ["", *HOW]
    (out / "LEEME.txt").write_text("\n".join(lines), encoding="utf-8")
    return lines
