"""Soportes imprimibles en 3D (STL) para las tiras LED, según la forma de cada tira del montaje.

Sin dependencias: geometría y STL binario escritos aquí.

- `line`, `arc`, `circle`, `corner`, `rect`: **perfil de pared** que sigue la forma vista desde
  arriba. La tira va pegada a la cara de delante de la pared (la de fuera en arcos, círculos,
  esquinas y marcos), entre un reborde abajo y una pestaña arriba. Detrás, **ganchos abiertos**
  (anillo a media altura con la abertura hacia fuera) para colgarlo del techo de un cable que pasa
  a lo largo, con los LEDs mirando hacia abajo. Se imprime tal cual, la base en la cama, sin soportes.
- `vline`: **columna** con un canal delante para la tira (se imprime tumbada, de espaldas) y una
  **base cónica** con un encaje para apoyarla en la mesa o en el suelo. La columna entra en una
  sola posición, con los LEDs hacia delante, y el cable sale por detrás (el lado contrario).

Lo que no cabe en la cama (`bed_mm`) se parte en trozos iguales, **modulares**: cada trozo lleva al
final un clip que encaja a presión en el siguiente. Detrás de la tira, **ranuras de ventilación**.
Encima de la tira encaja un **difusor** (plástico transparente).
Medidas en mm.
"""
from __future__ import annotations

import math
import struct
from dataclasses import dataclass, field
from pathlib import Path

from .layout import StripLayout, path_m, shape_local


@dataclass
class StlOptions:
    strip_width: float = 12.0     # ancho de la tira LED (10 mm la mayoría de 12 V; 12 deja margen)
    wall: float = 2.0             # grosor de la pared
    hook_hole: float = 7.0        # diámetro del agujero del gancho (cable de hasta ~6 mm)
    hook_every: float = 120.0     # un gancho cada tanto (mm), como poco uno por trozo
    hook_width: float = 12.0      # largo de cada gancho a lo largo de la tira
    bed_mm: float = 220.0         # lado útil de la cama de la impresora
    base_diameter: float = 160.0  # base cónica de la columna (más ancha = aguanta mejor de pie)
    base_height: float = 28.0
    base_wall: float = 4.0        # paredes del encaje de la columna
    cable_slot: float = 12.0      # ranura y canaleta del cable de la tira, detrás de la columna
    socket_depth: float = 35.0    # cuánto entra la columna en la base
    clearance: float = 0.3        # holgura de los encajes
    diffuser: bool = True         # difusor que encaja delante de la tira
    diffuser_thick: float = 1.2   # grosor del difusor (más grueso = luz más repartida, menos brillo)
    diffuser_gap: float = 8.0     # distancia de la tira al difusor (más = luz más difuminada)
    diffuser_rib_pitch: float = 2.5   # nervios verticales por dentro del difusor (0 = lisa)
    diffuser_rib_width: float = 1.0
    diffuser_rib_depth: float = 0.8
    clip_len: float = 15.0        # largo del clip que encaja un trozo en el siguiente
    vents: bool = True            # ranuras de ventilación detrás de la tira
    vent_len: float = 12.0        # largo de cada ranura
    vent_rib: float = 6.0         # nervio entre ranuras


# ------------------------------------------------------------------ malla y STL

Vec = tuple[float, float, float]


@dataclass
class Mesh:
    shells: list[list[tuple[Vec, Vec, Vec]]] = field(default_factory=list)

    def add(self, tris: list[tuple[Vec, Vec, Vec]]) -> None:
        """Añade una pieza cerrada; le da la vuelta si quedó del revés (volumen negativo)."""
        vol = sum(_dot(a, _cross(b, c)) for a, b, c in tris)
        if vol < 0:
            tris = [(a, c, b) for a, b, c in tris]
        self.shells.append(tris)

    def triangles(self):
        for s in self.shells:
            yield from s

    def bounds(self) -> tuple[Vec, Vec]:
        pts = [p for t in self.triangles() for p in t]
        lo = tuple(min(p[i] for p in pts) for i in range(3))
        hi = tuple(max(p[i] for p in pts) for i in range(3))
        return lo, hi  # type: ignore[return-value]

    def placed(self) -> "Mesh":
        """Copia apoyada en z = 0 y con la esquina en el origen (lo que espera el laminador)."""
        (x0, y0, z0), _ = self.bounds()
        m = Mesh()
        for s in self.shells:
            m.shells.append([tuple((p[0] - x0, p[1] - y0, p[2] - z0) for p in t) for t in s])  # type: ignore[misc]
        return m

    def write(self, path: Path, name: str = "rkbx") -> None:
        tris = list(self.placed().triangles())
        with open(path, "wb") as f:
            f.write(name.encode("ascii", "replace")[:80].ljust(80, b" "))
            f.write(struct.pack("<I", len(tris)))
            for a, b, c in tris:
                n = _norm(_cross(_sub(b, a), _sub(c, a)))
                f.write(struct.pack("<12fH", *n, *a, *b, *c, 0))


def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _norm(a):
    n = math.sqrt(_dot(a, a)) or 1.0
    return (a[0] / n, a[1] / n, a[2] / n)


def _area(poly):
    return sum(poly[i][0] * poly[(i + 1) % len(poly)][1] - poly[(i + 1) % len(poly)][0] * poly[i][1]
               for i in range(len(poly))) / 2


def triangulate(poly: list[tuple[float, float]]) -> list[tuple[int, int, int]]:
    """Recorte de orejas de un polígono simple en sentido antihorario → triángulos (índices)."""
    idx = list(range(len(poly)))
    out = []

    def inside(p, a, b, c):
        def s(p1, p2, p3):
            return (p1[0] - p3[0]) * (p2[1] - p3[1]) - (p2[0] - p3[0]) * (p1[1] - p3[1])
        d1, d2, d3 = s(p, a, b), s(p, b, c), s(p, c, a)
        return not ((d1 < 0 or d2 < 0 or d3 < 0) and (d1 > 0 or d2 > 0 or d3 > 0))

    guard = 0
    while len(idx) > 3 and guard < 10000:
        guard += 1
        for k in range(len(idx)):
            i0, i1, i2 = idx[k - 1], idx[k], idx[(k + 1) % len(idx)]
            a, b, c = poly[i0], poly[i1], poly[i2]
            if (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]) <= 1e-12:
                continue  # vértice cóncavo o plano
            if any(inside(poly[j], a, b, c) for j in idx if j not in (i0, i1, i2)):
                continue
            out.append((i0, i1, i2))
            idx.pop(k)
            break
        else:
            break
    if len(idx) == 3:
        out.append((idx[0], idx[1], idx[2]))
    return out


def sweep(profile: list[tuple[float, float]], frames: list[tuple[Vec, Vec, Vec]]) -> list:
    """Extruye el perfil (u, v) por una serie de marcos (origen, eje u, eje v) → pieza cerrada."""
    if _area(profile) < 0:
        profile = profile[::-1]
    rings = [[(o[0] + u * eu[0] + v * ev[0], o[1] + u * eu[1] + v * ev[1], o[2] + u * eu[2] + v * ev[2])
              for u, v in profile] for o, eu, ev in frames]
    n = len(profile)
    tris = []
    for r0, r1 in zip(rings, rings[1:]):
        for i in range(n):
            a, b = r0[i], r0[(i + 1) % n]
            c, d = r1[(i + 1) % n], r1[i]
            tris += [(a, b, c), (a, c, d)]
    caps = triangulate(profile)
    tris += [(rings[-1][a], rings[-1][b], rings[-1][c]) for a, b, c in caps]
    tris += [(rings[0][a], rings[0][c], rings[0][b]) for a, b, c in caps]
    return tris


def box(x0, y0, z0, x1, y1, z1) -> list:
    o, eu, ev = (0.0, y0, 0.0), (1.0, 0.0, 0.0), (0.0, 0.0, 1.0)
    prof = [(x0, z0), (x1, z0), (x1, z1), (x0, z1)]
    return sweep(prof, [(o, eu, ev), ((0.0, y1, 0.0), eu, ev)])


def frustum(r0: float, r1: float, h: float, z0: float = 0.0, seg: int = 96) -> list:
    """Tronco de cono macizo (círculo de radio r0 abajo, r1 arriba)."""
    ring = lambda r, z: [(r * math.cos(2 * math.pi * i / seg), r * math.sin(2 * math.pi * i / seg), z)
                         for i in range(seg)]
    lo, hi = ring(r0, z0), ring(r1, z0 + h)
    c0, c1 = (0.0, 0.0, z0), (0.0, 0.0, z0 + h)
    tris = []
    for i in range(seg):
        j = (i + 1) % seg
        tris += [(lo[i], lo[j], hi[j]), (lo[i], hi[j], hi[i]), (c1, hi[i], hi[j]), (c0, lo[j], lo[i])]
    return tris


# ------------------------------------------------------------------ perfiles

def _wall_dims(o: StlOptions) -> dict:
    """Medidas del perfil de pared con raíles para el difusor (mm)."""
    T, B, D, c, t, S = o.wall, 1.6, 3.0, o.clearance, o.diffuser_thick, o.diffuser_gap
    z1 = B + D + o.strip_width + 0.6            # fin del hueco de la tira (arriba)
    zs = z1 + (S - c)                           # boca del raíl de arriba (chaflán de 45°)
    uf = S + t + c + 1.6                        # cara de delante de los raíles
    return dict(T=T, B=B, D=D, c=c, t=t, S=S, z0=B + D, z1=z1, zs=zs, uf=uf, h=zs + D + 1.6)


def wall_profile(o: StlOptions) -> tuple[list[tuple[float, float]], float]:
    """Perfil de pared en (u = hacia delante, v = altura) y su altura total. Abajo y arriba lleva un
    raíl (ranura de 3 mm) a `diffuser_gap` mm de la tira por donde entra el difusor deslizándolo
    desde un extremo. El de arriba se abre hacia abajo con chaflanes de 45°: sin soportes."""
    d = _wall_dims(o)
    T, B, D, c, t, S, z1, zs, uf, h = (d[k] for k in ("T", "B", "D", "c", "t", "S", "z1", "zs", "uf", "h"))
    return [(-T, 0), (uf, 0), (uf, B + D), (S + t + c, B + D), (S + t + c, B), (S - c, B),
            (S - c, B + D), (0, B + D), (0, z1), (S - c, zs), (S - c, zs + D), (S + t + c, zs + D),
            (S + t + c, zs), (uf, zs + 1.6), (uf, h), (-T, h)], h


def hook_profiles(o: StlOptions, top: float) -> list[list[tuple[float, float]]]:
    """Gancho DETRÁS de la pared (pedido del usuario: se cuelga del techo con los LEDs mirando
    hacia abajo, así la espalda queda arriba). Anillo a media altura, unido a la pared por un
    brazo y apoyado en la cama por un pie (se imprime sin soportes); la abertura mira hacia
    fuera de la pared (hacia arriba al colgarlo): el cable entra por ahí y la pieza cuelga."""
    T = o.wall
    r_in = o.hook_hole / 2
    r_out = r_in + 2.4
    uc = -T - 1.5 - r_out                  # centro del anillo, detrás de la pared
    zc = max(r_out + 1.0, top * 0.45)      # a media altura: cuelga casi recta
    au = uc + r_in + 0.6                    # el brazo empieza en el aro (no tapa el agujero)
    arm = [(au, zc - 2.5), (-T + 0.3, zc - 2.5), (-T + 0.3, zc + 2.5), (au, zc + 2.5)]
    d = _wall_dims(o)                       # la pared, maciza donde va el gancho (sin ranura)
    patch = [(-T, d["z0"]), (0, d["z0"]), (0, d["z1"]), (-T, d["z1"])]
    post = [(uc - 1.6, 0), (uc + 1.6, 0), (uc + 1.6, zc - r_in - 0.5), (uc - 1.6, zc - r_in - 0.5)]
    a0, a1, seg = math.radians(210), math.radians(150 + 360), 28
    angs = [a0 + (a1 - a0) * i / seg for i in range(seg + 1)]
    ring = [(uc + r_out * math.cos(a), zc + r_out * math.sin(a)) for a in angs]
    ring += [(uc + r_in * math.cos(a), zc + r_in * math.sin(a)) for a in reversed(angs)]
    return [arm, post, ring, patch]


def diffuser_profile(o: StlOptions, h: float = 0.0) -> list[tuple[float, float]]:
    """Placa del difusor (plástico transparente): entra por los raíles de la pared."""
    d = _wall_dims(o)
    return [(d["S"], d["B"] + d["c"]), (d["S"] + d["t"], d["B"] + d["c"]),
            (d["S"] + d["t"], d["zs"] + d["D"] - d["c"]), (d["S"], d["zs"] + d["D"] - d["c"])]


def diffuser_meshes(piece, side: float, o: StlOptions) -> list[Mesh]:
    """Difusor de un trozo: placa + nervios verticales por dentro (reparten la luz de cada LED a lo
    largo de la tira). En las esquinas vivas se parte (no podría entrar deslizando)."""
    d = _wall_dims(o)
    S = d["S"]
    rib = [(S - o.diffuser_rib_depth, d["z0"] + 0.4), (S + 0.1, d["z0"] + 0.4),
           (S + 0.1, d["z1"] + S - 1.6), (S - o.diffuser_rib_depth, d["z1"] + S - 1.6)]
    dist = _cum(piece)
    cuts = [0.0]
    for i in range(1, len(piece) - 1):
        a = (piece[i][0] - piece[i - 1][0], piece[i][1] - piece[i - 1][1])
        b = (piece[i + 1][0] - piece[i][0], piece[i + 1][1] - piece[i][1])
        ang = abs(math.atan2(a[0] * b[1] - a[1] * b[0], a[0] * b[0] + a[1] * b[1]))
        if ang > math.radians(20):
            cuts.append(dist[i])
    cuts.append(dist[-1])
    out = []
    for k, (s0, s1) in enumerate(zip(cuts, cuts[1:])):
        s0 += 0.0 if k == 0 else 0.5
        s1 -= 0.0 if k == len(cuts) - 2 else 0.5
        seg = sub_path(piece, s0, s1)
        m = Mesh()
        m.add(sweep(diffuser_profile(o), frames_along(seg, side)))
        L = _cum(seg)[-1]
        if o.diffuser_rib_pitch > 0:
            x = o.diffuser_rib_pitch / 2
            while x + o.diffuser_rib_width / 2 < L:
                m.add(sweep(rib, frames_along(sub_path(seg, x - o.diffuser_rib_width / 2,
                                                       x + o.diffuser_rib_width / 2), side)))
                x += o.diffuser_rib_pitch
        out.append(m)
    return out


def _diffuser_parts(piece, side, o: StlOptions, name: str, note: str, count: int = 1) -> list["Part"]:
    ms = diffuser_meshes(piece, side, o)
    if len(ms) == 1:
        return [Part(name, ms[0], count=count, note=note)]
    return [Part(f"{name}_{chr(97 + i)}", m, count=count, note=note + f" (parte {i + 1} de {len(ms)})")
            for i, m in enumerate(ms)]


def _col_dims(o: StlOptions) -> dict:
    """Columna con raíles: paredes a los lados que suben por delante y sujetan el difusor a
    `diffuser_gap` mm de la tira (misma idea que la pared de las demás formas)."""
    wb, d = column_size(o)
    c, t, S = o.clearance, o.diffuser_thick, o.diffuser_gap
    r = (o.strip_width + 0.4) / 2
    ui = r + 0.5                       # cara de dentro de las paredes
    pw = ui + 1.5                      # media anchura del difusor (entra 1,5 mm en cada raíl)
    vp = d + S                         # cara de dentro del difusor
    vg0, vg1 = vp - c, vp + t + c
    vch = vg1 + (pw + c - ui)          # techo del raíl con chaflán de 45° (sin soportes)
    uo = pw + c + 1.6
    return dict(wb=wb, d=d, c=c, t=t, ui=ui, pw=pw, vp=vp, vg0=vg0, vg1=vg1, vch=vch,
                vtop=vch + 0.8, uo=uo)


def column_rail(o: StlOptions, sign: float) -> list[tuple[float, float]]:
    """Pared lateral de la columna con su raíl (sign = 1 derecha, −1 izquierda)."""
    k = _col_dims(o)
    pts = [(k["wb"] / 2 - 0.2, 0), (k["uo"], 0), (k["uo"], k["vtop"]), (k["ui"], k["vtop"]),
           (k["ui"], k["vch"]), (k["pw"] + k["c"], k["vg1"]), (k["pw"] + k["c"], k["vg0"]),
           (k["ui"], k["vg0"]), (k["ui"], k["d"] - 0.2), (k["wb"] / 2 - 0.2, k["d"] - 0.2)]
    return [(sign * u, v) for u, v in pts]


def column_outer(o: StlOptions) -> tuple[float, float]:
    """Ancho y fondo totales de la columna con los raíles (para el encaje de la base)."""
    k = _col_dims(o)
    return 2 * k["uo"], k["vtop"]


def column_diffuser_mesh(o: StlOptions, length: float) -> Mesh:
    """Difusor de la columna: placa plana que entra por los raíles, con nervios por dentro."""
    k = _col_dims(o)
    m = Mesh()
    m.add(sweep([(-k["pw"], k["vp"]), (k["pw"], k["vp"]), (k["pw"], k["vp"] + k["t"]),
                 (-k["pw"], k["vp"] + k["t"])], frames_along([(0.0, 0.0), (length, 0.0)], 1.0)))
    if o.diffuser_rib_pitch > 0:
        rib = [(-k["ui"] + 0.3, k["vp"] - o.diffuser_rib_depth), (k["ui"] - 0.3, k["vp"] - o.diffuser_rib_depth),
               (k["ui"] - 0.3, k["vp"] + 0.1), (-k["ui"] + 0.3, k["vp"] + 0.1)]
        x, hw = o.diffuser_rib_pitch / 2, o.diffuser_rib_width / 2
        while x + hw < length:
            m.add(sweep(rib, frames_along([(x - hw, 0.0), (x + hw, 0.0)], 1.0)))
            x += o.diffuser_rib_pitch
    return m


def column_size(o: StlOptions) -> tuple[float, float]:
    return o.strip_width + 2 * 2.4, 8.0


def column_profile(o: StlOptions) -> list[tuple[float, float]]:
    """Columna tumbada: espalda en la cama (v = 0) y canal de la tira arriba (la cara de delante)."""
    w, d = column_size(o)
    r = (o.strip_width + 0.4) / 2
    return [(-w / 2, 0), (w / 2, 0), (w / 2, d), (r, d), (r, d - 1.2), (-r, d - 1.2), (-r, d), (-w / 2, d)]


# ------------------------------------------------------------------ recorridos

def strip_polyline(strip: StripLayout, length_mm: float) -> tuple[list[tuple[float, float]], bool]:
    """Recorrido de la tira visto desde arriba (mm), muestreado; y si es cerrado (círculo, marco)."""
    closed = strip.shape in ("circle", "rect")
    if strip.shape == "line":
        n = 1
    elif strip.shape in ("arc", "circle"):
        n = max(8, int(length_mm / 4))
    else:
        n = 400
    pts = [shape_local(strip, i / n, length_mm) for i in range(n + 1)]
    if strip.shape in ("corner", "rect"):   # solo los vértices
        pts = _keep_corners(pts)
    if closed:
        pts[-1] = pts[0]
    return pts, closed


def _keep_corners(pts):
    out = [pts[0]]
    for a, b, c in zip(pts, pts[1:], pts[2:]):
        if abs((b[0] - a[0]) * (c[1] - b[1]) - (b[1] - a[1]) * (c[0] - b[0])) > 1e-6:
            out.append(b)
    out.append(pts[-1])
    return out


def _cum(pts):
    d = [0.0]
    for a, b in zip(pts, pts[1:]):
        d.append(d[-1] + math.dist(a, b))
    return d


def sub_path(pts, s0: float, s1: float):
    """Trozo del recorrido entre las distancias s0 y s1 (mm desde el principio)."""
    d = _cum(pts)

    def at(s):
        for i in range(1, len(pts)):
            if s <= d[i] + 1e-9 or i == len(pts) - 1:
                f = 0.0 if d[i] == d[i - 1] else (s - d[i - 1]) / (d[i] - d[i - 1])
                f = min(1.0, max(0.0, f))
                return i, (pts[i - 1][0] + f * (pts[i][0] - pts[i - 1][0]),
                           pts[i - 1][1] + f * (pts[i][1] - pts[i - 1][1]))
        return len(pts) - 1, pts[-1]

    i0, p0 = at(s0)
    i1, p1 = at(s1)
    mid = [pts[k] for k in range(i0, i1) if s0 < d[k] < s1]
    return [p0, *mid, p1]


def frames_along(pts, side: float) -> list[tuple[Vec, Vec, Vec]]:
    """Marcos para barrer un perfil por un recorrido en planta: u = normal (hacia delante,
    a la izquierda si side = 1), v = arriba. En los vértices, inglete."""
    out = []
    n = len(pts)
    for i in range(n):
        ts = []
        if i > 0:
            ts.append(_norm((pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1], 0.0)))
        if i < n - 1:
            ts.append(_norm((pts[i + 1][0] - pts[i][0], pts[i + 1][1] - pts[i][1], 0.0)))
        t = _norm((sum(v[0] for v in ts), sum(v[1] for v in ts), 0.0))
        nu = (-t[1] * side, t[0] * side, 0.0)
        if len(ts) == 2:
            n1 = (-ts[0][1] * side, ts[0][0] * side, 0.0)
            c = max(0.25, _dot(nu, n1))
            nu = (nu[0] / c, nu[1] / c, 0.0)
        out.append(((pts[i][0], pts[i][1], 0.0), nu, (0.0, 0.0, 1.0)))
    return out


def _front_side(pts) -> float:
    """1 si la izquierda del recorrido es «fuera» (lejos del centro de la forma), si no −1."""
    cx = sum(p[0] for p in pts) / len(pts)
    cy = sum(p[1] for p in pts) / len(pts)
    acc = 0.0
    for a, b in zip(pts, pts[1:]):
        t = (b[0] - a[0], b[1] - a[1])
        m = ((a[0] + b[0]) / 2 - cx, (a[1] + b[1]) / 2 - cy)
        acc += -t[1] * m[0] + t[0] * m[1]
    return 1.0 if acc >= -1e-9 else -1.0


def _fits(pts, bed: float) -> bool:
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    return max(xs) - min(xs) <= bed and max(ys) - min(ys) <= bed


# ------------------------------------------------------------------ piezas

@dataclass
class Part:
    name: str
    mesh: Mesh
    count: int = 1
    note: str = ""


def strip_parts(strip: StripLayout, label: str, o: StlOptions | None = None) -> list[Part]:
    o = o or StlOptions()
    length = path_m(strip) * 1000.0
    if strip.shape == "vline":
        return _column_parts(length, label, o)
    pts, closed = strip_polyline(strip, length)
    if strip.shape == "rect":   # empezar a mitad de un lado: el cierre no cae en una esquina
        off = math.dist(pts[0], pts[1]) / 2
        tot = _cum(pts)[-1]
        pts = _keep_corners(sub_path(pts, off, tot) + sub_path(pts, 0.0, off)[1:])
    side = _front_side(pts)
    usable = o.bed_mm - 20.0 - o.clip_len
    total = _cum(pts)[-1]
    corners = _cum(pts)[1:-1] if strip.shape in ("corner", "rect") else []
    k = 1
    while k < 200:
        cuts = [total * i / k for i in range(k + 1)]
        for i in range(1, k):            # nunca cortar en una esquina: queda un hueco por fuera
            for v in corners:
                if abs(cuts[i] - v) < 30.0:
                    cuts[i] = v + 30.0 if cuts[i] >= v else v - 30.0
        pieces = [sub_path(pts, a, b) for a, b in zip(cuts, cuts[1:])]
        if all(_fits(p, usable) and _cum(p)[-1] <= usable * 1.6 for p in pieces):
            break
        k += 1
    prof, h = wall_profile(o)
    hooks = hook_profiles(o, h)
    same = strip.shape in ("line", "arc", "circle")   # trozos iguales: un archivo, imprimir varios
    n = len(pieces)
    parts: list[Part] = []
    diffusers: list[Part] = []
    by_kind: dict[str, Part] = {}
    for i, piece in enumerate(pieces):
        clip = n > 1 and (closed or i < n - 1)       # encaja en el trozo siguiente
        kind = ("clip" if clip else "final") if same else str(i)
        if kind in by_kind:
            by_kind[kind].count += 1
            continue
        m = Mesh()
        plen = _cum(piece)[-1]
        vents = _wall(m, piece, side, o)
        nh = max(1, round(plen / o.hook_every))
        for j in range(nh):
            c = plen * (j + 0.5) / nh
            hp = sub_path(piece, max(0.0, c - o.hook_width / 2), min(plen, c + o.hook_width / 2))
            for hpro in hooks:
                m.add(sweep(hpro, frames_along(hp, side)))
        if clip:
            end = cuts[i + 1]
            _wall_clip(m, sub_path(pts, end - o.clip_len, end),
                       sub_path(pts, 0.0, o.clip_len) if closed and i == n - 1 else
                       sub_path(pts, end, end + o.clip_len), side, o, h)
        if n == 1:
            name = label
        elif same:
            name = f"{label}_trozo" if clip else f"{label}_trozo_final"
        else:
            name = f"{label}_trozo{i + 1}de{n}"
        note = f"{plen:.0f} mm de tira, {nh} gancho(s), {vents} ranuras"
        note += ", con clip para el siguiente" if clip else ""
        part = Part(name, m, note=note)
        by_kind[kind] = part
        parts.append(part)
        if o.diffuser and (not same or not diffusers):
            dname = f"{label}_difusor" if same or n == 1 else f"{label}_difusor{i + 1}de{n}"
            diffusers += _diffuser_parts(piece, side, o, dname, "difusor (transparente): entra por los raíles")
    if same and diffusers:
        diffusers[0].count = n
    return parts + diffusers


def _vent_spans(length: float, keep: float, o: StlOptions) -> list[tuple[float, float]]:
    """Tramos macizos (nervios) entre las ranuras de ventilación; los extremos quedan macizos."""
    if not o.vents or length < 2 * keep + o.vent_len:
        return [(0.0, length)]
    inner = length - 2 * keep
    k = max(1, int((inner + o.vent_rib) // (o.vent_len + o.vent_rib)))
    rib = (inner - k * o.vent_len) / (k + 1) if k > 0 else inner
    spans, pos = [(0.0, keep + rib)], keep + rib
    for _ in range(k):
        pos += o.vent_len
        spans.append((pos, min(length, pos + rib)))
        pos += rib
    spans[-1] = (spans[-1][0], length)
    return spans


def _wall(m: Mesh, piece, side: float, o: StlOptions) -> int:
    """Pared con ranuras de ventilación detrás de la tira: barra de abajo y de arriba continuas y
    nervios entre las ranuras. Devuelve el número de ranuras."""
    prof, h = wall_profile(o)
    plen = _cum(piece)[-1]
    spans = _vent_spans(plen, o.clip_len + 5.0, o)
    if len(spans) == 1:
        m.add(sweep(prof, frames_along(piece, side)))
        return 0
    d = _wall_dims(o)
    T = d["T"]
    z0, z1 = d["z0"] + 2.0, d["z1"] - 2.0           # la ranura de ventilación
    full = prof
    k = full.index((0, d["z0"]))
    low = full[:k + 1] + [(0, z0), (-T, z0)]
    high = [(-T, z1), (0, z1)] + full[k + 2:]
    fr = frames_along(piece, side)
    m.add(sweep(low, fr))
    m.add(sweep(high, fr))
    rib = [(-T, z0 - 0.2), (0, z0 - 0.2), (0, z1 + 0.2), (-T, z1 + 0.2)]
    for a, b in spans:
        m.add(sweep(rib, frames_along(sub_path(piece, a, b), side)))
    return len(spans) - 1


def _wall_clip(m: Mesh, own, nxt, side: float, o: StlOptions, h: float) -> None:
    """Clip del final de un trozo: pletina pegada a su espalda que sigue por detrás del trozo
    siguiente y se engancha por encima de su pared (encaja a presión, sin pegamento)."""
    T, c, t = o.wall, o.clearance, 1.6
    m.add(sweep([(-T - c - t, 0), (-T, 0), (-T, h), (-T - c - t, h)], frames_along(own, side)))
    ui = -T + 1.2
    m.add(sweep([(-T - c - t, 0), (-T - c, 0), (-T - c, h + c), (ui, h + c), (ui, h + c + t),
                 (-T - c - t, h + c + t)], frames_along(nxt, side)))


def _column_parts(length: float, label: str, o: StlOptions) -> list[Part]:
    usable = o.bed_mm - 20.0
    total = length + o.socket_depth
    k = max(1, math.ceil(total / (usable - o.clip_len)))
    plen = total / k
    straight = lambda a, b: [(a, 0.0), (b, 0.0)]
    parts = []
    for clip in ([True, False] if k > 1 else [False]):
        col = Mesh()
        vents = _column(col, plen, o, pocket=k > 1)
        if clip:
            _column_clip(col, plen, o)
        name = f"{label}_columna" if k == 1 else (f"{label}_columna" if clip else f"{label}_columna_final")
        note = f"{plen:.0f} mm, {vents} ranuras" + (", con clip para el siguiente" if clip else "")
        parts.append(Part(name, col, count=(k - 1) if clip else 1, note=note))
    parts[0].note += f" (los {o.socket_depth:.0f} mm de abajo del primero entran en la base)"
    if o.diffuser:
        parts.append(Part(f"{label}_difusor", column_diffuser_mesh(o, plen), count=k,
                          note="difusor (transparente): entra por los raíles"))
    parts.append(Part(f"{label}_base", base_mesh(o), note="base cónica con encaje para la columna"))
    return parts


def _column(m: Mesh, plen: float, o: StlOptions, pocket: bool = False) -> int:
    """Columna tumbada con ranuras de ventilación detrás del canal de la tira. Con `pocket`,
    los primeros `clip_len` mm llevan el hueco donde entra el macho de la columna anterior."""
    x0 = o.clip_len if pocket else 0.0
    fr = frames_along([(x0, 0.0), (plen, 0.0)], 1.0)
    whole = frames_along([(0.0, 0.0), (plen, 0.0)], 1.0)
    for sg in (1.0, -1.0):                            # paredes con los raíles del difusor
        m.add(sweep(column_rail(o, sg), whole))
    w, d = column_size(o)
    r = (o.strip_width + 0.4) / 2
    if pocket:
        seg = frames_along([(0.0, 0.0), (x0 + 0.2, 0.0)], 1.0)
        m.add(sweep([(-w / 2, 0), *_pocket_profile(o), (w / 2, 0), (w / 2, d), (r, d), (r, d - 1.2),
                     (-r, d - 1.2), (-r, d), (-w / 2, d)], seg))
    spans = _vent_spans(plen - x0, (0.0 if pocket else o.clip_len) + 5.0, o)
    if len(spans) == 1:
        m.add(sweep(column_profile(o), fr))
        return 0
    e = r - 2.0                                       # media anchura de la ranura
    m.add(sweep([(-w / 2, 0), (-e, 0), (-e, d - 1.2), (-r, d - 1.2), (-r, d), (-w / 2, d)], fr))
    m.add(sweep([(e, 0), (w / 2, 0), (w / 2, d), (r, d), (r, d - 1.2), (e, d - 1.2)], fr))
    for a, b in spans:
        m.add(sweep([(-e - 0.2, 0), (e + 0.2, 0), (e + 0.2, d - 1.2), (-e - 0.2, d - 1.2)],
                    frames_along([(x0 + a, 0.0), (x0 + b, 0.0)], 1.0)))
    return len(spans) - 1


def _dovetail(o: StlOptions) -> tuple[float, float, float, float, float]:
    """Unión de la columna: (media anchura abajo, en lo más ancho, del techo plano, alto de lo más
    ancho, alto del techo). Se ensancha a 30° (cola de milano: abierta por detrás, pero solo sale
    deslizando a lo largo) y se cierra a dos aguas a 45°: visto al imprimir, un techo plano de
    13 mm colgaba; ahora solo quedan 4 mm planos, que salen sin soportes."""
    w, d = column_size(o)
    pw, flat = min(5.0, w / 2 - 3.4), 2.0
    top = d - 1.2 - 1.2                               # deja 1,2 mm bajo el canal de la tira
    mid = top - (pw + o.clearance - flat)
    return pw - mid * math.tan(math.radians(30)), pw, flat, mid, top


def _pocket_profile(o: StlOptions) -> list[tuple[float, float]]:
    """Contorno del hueco del principio de la columna, de izquierda a derecha (abierto abajo)."""
    bw, pw, flat, mid, top = _dovetail(o)
    c = o.clearance
    return [(-bw - c, 0), (-pw - c, mid), (-flat, top), (flat, top), (pw + c, mid), (bw + c, 0)]


def _clip_profile(o: StlOptions) -> list[tuple[float, float]]:
    """Contorno del macho: el del hueco con holgura (0,1 mm más en el techo, por si cuelga algo)."""
    bw, pw, flat, mid, top = _dovetail(o)
    return [(-bw, 0), (bw, 0), (pw, mid - 0.1), (flat, top - o.clearance - 0.1),
            (-flat, top - o.clearance - 0.1), (-pw, mid - 0.1)]


def _column_clip(m: Mesh, plen: float, o: StlOptions) -> None:
    """Macho en cola de milano al final de la columna: entra deslizando en el hueco del principio
    de la siguiente, así las dos quedan en línea, con el mismo ancho y sin poder separarse."""
    # Apoyado en la cama (sin soportes) y metido 4 mm en la columna para que no se parta.
    m.add(sweep(_clip_profile(o),
                frames_along([(plen - 4.0, 0.0), (plen + o.clip_len - 0.5, 0.0)], 1.0)))


def frustum_side(r0: float, r1: float, h: float, a: float, z0: float = 0.0, sign: float = 1.0,
                 seg: int = 48) -> list:
    """Tronco de cono cortado por el plano x = sign·a: se queda la parte de fuera."""
    al0, al1 = math.acos(a / r0), math.acos(a / r1)
    B = [(sign * r0 * math.cos(-al0 + 2 * al0 * i / seg), r0 * math.sin(-al0 + 2 * al0 * i / seg), z0)
         for i in range(seg + 1)]
    T = [(sign * r1 * math.cos(-al1 + 2 * al1 * i / seg), r1 * math.sin(-al1 + 2 * al1 * i / seg), z0 + h)
         for i in range(seg + 1)]
    tris = []
    for i in range(seg):
        tris += [(B[i], B[i + 1], T[i + 1]), (B[i], T[i + 1], T[i])]
        if i:
            tris += [(B[0], B[i + 1], B[i]), (T[0], T[i], T[i + 1])]
    tris += [(B[seg], B[0], T[0]), (B[seg], T[0], T[seg])]
    return tris


def _socket(o: StlOptions) -> dict:
    """Medidas del encaje de la base (y = −: delante, donde miran los LEDs; y = +: detrás, el cable)."""
    w, d = column_outer(o)
    k = _col_dims(o)
    c = o.clearance + 0.3                    # el encaje profundo necesita más holgura
    iw, idp, t = w + 2 * c, d + 2 * c, o.base_wall
    return dict(w=w, d=d, c=c, iw=iw, idp=idp, ow=iw + 2 * t, od=idp + 2 * t,
                a=o.cable_slot / 2,           # media anchura de la ranura y la canaleta del cable
                tw=k["ui"] - 0.4,            # media anchura de la lengüeta de delante
                ty=d / 2 - (k["vg1"] + 0.3),  # hasta dónde llega la lengüeta (entra entre los raíles)
                rib=c - 0.15,                # nervios que se aplastan al meter la columna
                yf=d / 2 - k["vp"] - 0.6)    # pared de delante de la canaleta (justo ante el difusor)


def _socket_outline(o: StlOptions) -> list[tuple[float, float]]:
    """Planta de las paredes del encaje: abiertas detrás por la ranura del cable y con una lengüeta
    delante que entra entre los raíles del difusor, así la columna solo entra con los LEDs delante."""
    s = _socket(o)
    ow, od, iw, idp, a, tw, ty = s["ow"] / 2, s["od"] / 2, s["iw"] / 2, s["idp"] / 2, s["a"], s["tw"], s["ty"]
    return [(-ow, -od), (ow, -od), (ow, od), (a, od), (a, idp), (iw, idp), (iw, -idp), (tw, -idp), (tw, ty),
            (-tw, ty), (-tw, -idp), (-iw, -idp), (-iw, idp), (-a, idp), (-a, od), (-ow, od)]


def _rib(x: float, y: float, n: tuple[float, float], h: float, z0: float, z1: float) -> list:
    """Nervio vertical de sección triangular que sale `h` mm de una pared (normal `n`, hacia dentro)
    y se afila en los últimos 4 mm para que la columna entre guiada."""
    ev = (n[0], n[1], 0.0)
    eu = (n[1], -n[0], 0.0)                  # eu × ev = +z
    prof = [(-0.8, -0.4), (0.8, -0.4), (0.0, h)]
    fr = []
    for z, k in ((z0, 1.0), (z1 - 4.0, 1.0), (z1 - 0.2, 0.05)):
        fr.append(((x, y, z), tuple(k * v for v in eu), tuple(k * v for v in ev)))
    return sweep(prof, fr)


def base_mesh(o: StlOptions) -> Mesh:
    """Base cónica con encaje para la columna. Pedido del usuario (16 diciembre 2026): más ancha,
    que la columna encaje mejor y con los LEDs al lado contrario del cable. La columna entra en una
    sola posición (lengüeta delante) y se sujeta con nervios que se aplastan; el cable baja por la
    ranura de la pared de detrás, abierta de arriba abajo, y sigue por una canaleta abierta por
    debajo de la columna hasta el borde: se mete desde arriba, sin enhebrar, con el conector fuera."""
    s = _socket(o)
    R0, hb, a = o.base_diameter / 2, o.base_height, s["a"]
    r_top = math.hypot(s["ow"] / 2, s["od"] / 2) + 1.5
    m = Mesh()
    for sg in (1.0, -1.0):                   # el cono menos la franja de la canaleta
        m.add(frustum_side(R0, R0, 3.0, a, sign=sg))
        m.add(frustum_side(R0, r_top, hb - 3.0, a, z0=3.0, sign=sg))
    Y0, Yt = math.sqrt(R0 ** 2 - a ** 2), math.sqrt(max(r_top ** 2 - a ** 2, 1.0))
    floor, yf = 3.0, s["yf"]
    R = min(16.0, hb - floor - 4.0)          # curva por la que el cable pasa de bajar a ir hacia atrás
    cy, cz = yf + R, floor + R
    arc = [(cy + R * math.cos(t), cz + R * math.sin(t))
           for t in [math.pi * (1.5 - 0.5 * i / 12) for i in range(13)]]   # de (yf+R, suelo) a (yf, suelo+R)
    fr = [((-a - 0.2, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0)),
          ((a + 0.2, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))]
    m.add(sweep([(-Y0, 0), (Y0, 0), (Y0, floor)] + arc + [(yf, hb), (-Yt, hb), (-Y0, 3.0)], fr))
    z1 = hb + o.socket_depth
    m.add(sweep(_socket_outline(o), [((0.0, 0.0, hb - 1.0), (1.0, 0.0, 0.0), (0.0, 1.0, 0.0)),
                                     ((0.0, 0.0, z1), (1.0, 0.0, 0.0), (0.0, 1.0, 0.0))]))
    iw, idp, h = s["iw"] / 2, s["idp"] / 2, s["rib"]
    xb = (a + iw) / 2                        # nervios: 2 por pared, en los lados y en las esquinas
    xf = (s["tw"] + iw) / 2
    ribs = [(-iw, -idp / 2, (1, 0)), (-iw, idp / 2, (1, 0)), (iw, -idp / 2, (-1, 0)), (iw, idp / 2, (-1, 0)),
            (-xb, idp, (0, -1)), (xb, idp, (0, -1)), (-xf, -idp, (0, 1)), (xf, -idp, (0, 1))]
    for x, y, n in ribs:
        m.add(_rib(x, y, n, h, hb, z1))
    return m


# ------------------------------------------------------------------ módulos genéricos

MODULE_MM = 150.0

# nombre → (forma, grados, descripción). Todos miden 15 cm de tira y encajan con el clip.
MODULES = {
    "recta": ("line", 0.0, "recta de 15 cm"),
    "curva45": ("arc", 45.0, "curva de 45° (8 = un círculo de ~38 cm de diámetro)"),
    "curva22": ("arc", 22.5, "curva suave de 22,5° (16 = un círculo de ~76 cm)"),
    "esquina90": ("corner", 90.0, "esquina de 90° (7,5 + 7,5 cm), la tira por fuera"),
}


def _module_paths(shape: str, deg: float, o: StlOptions):
    """Recorrido del módulo (15 cm) y su continuación (donde va el clip, misma curvatura)."""
    L = MODULE_MM + o.clip_len
    if shape == "corner":
        st = StripLayout(leds=1, segments=1, shape="corner", bend=deg, split=(MODULE_MM / 2) / L)
        pts = _keep_corners([shape_local(st, i / 400, L) for i in range(401)])
    elif shape == "arc":
        st = StripLayout(leds=1, segments=1, shape="arc", bend=deg * L / MODULE_MM)
        pts = [shape_local(st, i / 60, L) for i in range(61)]
    else:
        pts = [(0.0, 0.0), (L, 0.0)]
    return sub_path(pts, 0.0, MODULE_MM), sub_path(pts, MODULE_MM, L), _front_side(sub_path(pts, 0.0, MODULE_MM))


def module_parts(o: StlOptions | None = None) -> list[Part]:
    """Juego de módulos genéricos de 15 cm: cada forma con clip (encaja en el siguiente) y su
    versión «final» sin clip, su difusor, y la columna vertical con su base cónica."""
    o = o or StlOptions()
    prof, h = wall_profile(o)
    hooks = hook_profiles(o, h)
    parts: list[Part] = []
    for name, (shape, deg, desc) in MODULES.items():
        piece, nxt, side = _module_paths(shape, deg, o)
        for clip in (True, False):
            m = Mesh()
            vents = _wall(m, piece, side, o)
            hp = sub_path(piece, MODULE_MM / 2 - o.hook_width / 2, MODULE_MM / 2 + o.hook_width / 2)
            if shape == "corner":   # el gancho no puede ir en el vértice
                hp = sub_path(piece, MODULE_MM / 4 - o.hook_width / 2, MODULE_MM / 4 + o.hook_width / 2)
            for hpro in hooks:
                m.add(sweep(hpro, frames_along(hp, side)))
            if clip:
                _wall_clip(m, sub_path(piece, MODULE_MM - o.clip_len, MODULE_MM), nxt, side, o, h)
            parts.append(Part(f"{name}" if clip else f"{name}_final", m,
                              note=f"{desc}, {vents} ranuras" + (", con clip" if clip else ", sin clip (el último)")))
        if o.diffuser:
            parts += _diffuser_parts(piece, side, o, f"{name}_difusor",
                                     f"difusor de la {desc.split(' (')[0]}, entra por los raíles")
    for clip in (True, False):
        col = Mesh()
        vents = _column(col, MODULE_MM, o, pocket=True)
        if clip:
            _column_clip(col, MODULE_MM, o)
        parts.append(Part("vertical" if clip else "vertical_final", col,
                          note=f"columna de 15 cm, {vents} ranuras" + (", con clip" if clip else ", sin clip (la de arriba)")))
    if o.diffuser:
        parts.append(Part("vertical_difusor", column_diffuser_mesh(o, MODULE_MM),
                          note="difusor de la columna, entra por los raíles"))
    parts.append(Part("vertical_base", base_mesh(o), note=f"base cónica; la primera columna entra {o.socket_depth:.0f} mm"))
    return parts


def export_modules(out: Path, o: StlOptions | None = None) -> list[str]:
    o = o or StlOptions()
    out.mkdir(parents=True, exist_ok=True)
    lines = [f"Módulos de 15 cm para las tiras LED (tira de {o.strip_width:.0f} mm de ancho)", ""]
    for p in module_parts(o):
        p.mesh.write(out / f"{p.name}.stl", p.name)
        lo, hi = p.mesh.bounds()
        size = " × ".join(f"{hi[i] - lo[i]:.0f}" for i in range(3))
        lines.append(f"  {p.name}.stl  ({size} mm)  {p.note}")
    lines += ["", *_HOW]
    (out / "LEEME.txt").write_text("\n".join(lines), encoding="utf-8")
    return lines


_HOW = [
    "Cómo montar: cada módulo cubre 15 cm de tira; se encadenan con el clip del final (encaja a",
    "presión por detrás y por encima del siguiente). Imprime tantos como haga falta para el largo",
    "de tu tira y, para el último de cada tira, la versión «_final» (sin clip). Mezcla rectas,",
    "curvas y esquinas para hacer la forma (8 curvas de 45° = un círculo).",
    "Ganchos detrás: se cuelga del techo de un cable con los LEDs mirando hacia abajo.",
    "Cómo imprimir: PLA o PETG, capa 0,2 mm, 3 perímetros, sin soportes, tal como salen.",
    "Difusor: plástico transparente (mejor PETG), nervios hacia dentro; entra por los raíles",
    "deslizándolo desde un extremo, antes de encajar el módulo siguiente. En la esquina, dos",
    "piezas (_a y _b), una por cada lado. Encajes duros o flojos: --clearance.",
    "Columna: tumbada, de espaldas; el macho del final entra en el hueco del principio de la",
    "siguiente. La base, con la parte ancha en la cama. La columna entra en la base con los LEDs",
    "hacia delante (solo entra así) y apretada: los nervios del encaje se aplastan. El cable se",
    "mete desde arriba por la ranura de detrás y sale por la canaleta, al lado contrario de la luz.",
]


SAMPLE = {
    "recta": dict(shape="line"),
    "arco": dict(shape="arc"),
    "circulo": dict(shape="circle"),
    "esquina": dict(shape="corner"),
    "marco": dict(shape="rect"),
    "vertical": dict(shape="vline"),
}


def sample_strips(length_cm: float = 70.0) -> list[tuple[str, StripLayout]]:
    return [(name, StripLayout(leds=14, segments=3, length_cm=length_cm, **kw)) for name, kw in SAMPLE.items()]


def export(strips: list[tuple[str, StripLayout]], out: Path, o: StlOptions | None = None) -> list[str]:
    """Escribe los STL en `out` y un LEEME.txt con qué imprimir; devuelve las líneas del resumen."""
    o = o or StlOptions()
    out.mkdir(parents=True, exist_ok=True)
    lines = [f"Soportes para las tiras LED (cama de {o.bed_mm:.0f} mm, tira de {o.strip_width:.0f} mm de ancho)", ""]
    for label, strip in strips:
        lines.append(f"{label} ({strip.shape}, {path_m(strip) * 100:.0f} cm):")
        for p in strip_parts(strip, label, o):
            p.mesh.write(out / f"{p.name}.stl", p.name)
            (lo, hi) = p.mesh.bounds()
            size = " × ".join(f"{hi[i] - lo[i]:.0f}" for i in range(3))
            lines.append(f"  {p.name}.stl  ×{p.count}  ({size} mm)  {p.note}")
        lines.append("")
    lines += [
        "Cómo imprimir: PLA o PETG, capa 0,2 mm, 3 perímetros, sin soportes, tal como salen",
        "(la base en la cama). La tira va pegada a la cara de delante, entre el reborde y la pestaña.",
        "Ganchos detrás: se cuelga del techo con los LEDs hacia abajo; el cable entra por la abertura.",
        "Modular: cada trozo lleva al final un clip",
        "que encaja a presión en el siguiente (por detrás y por encima); sin pegamento.",
        "Ventilación: ranuras detrás de la tira. Columna: imprimir tumbada, de espaldas. En la",
        "base entra con los LEDs delante (solo así) y el cable sale por la ranura de detrás.",
        "Difusor: en el plástico transparente (PETG mejor que PLA), tal como sale, con los nervios",
        "hacia dentro; entra deslizándolo por los raíles desde un extremo (antes de encajar el",
        "siguiente trozo). Si va duro o flojo: --clearance (0,3 mm).",
    ]
    (out / "LEEME.txt").write_text("\n".join(lines), encoding="utf-8")
    return lines
