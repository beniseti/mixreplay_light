"""Soportes imprimibles en 3D (STL) para las tiras LED, según la forma de cada tira del montaje.

Sin dependencias: geometría y STL binario escritos aquí.

- `line`, `arc`, `circle`, `corner`, `rect`: **perfil de pared** que sigue la forma vista desde
  arriba. La tira va pegada a la cara de delante de la pared (la de fuera en arcos, círculos,
  esquinas y marcos), entre un reborde abajo y una pestaña arriba. Encima, **ganchos abiertos**
  (anillo con una abertura hacia atrás) para colgarlo de un cable que pasa a lo largo o atarlo con
  un hilo. Se imprime tal cual, la base en la cama, sin soportes.
- `vline`: **columna** con un canal delante para la tira (se imprime tumbada, de espaldas) y una
  **base cónica** con un encaje rectangular para apoyarla en la mesa o en el suelo.

Lo que no cabe en la cama (`bed_mm`) se parte en trozos iguales; para unir dos trozos se imprime
una **pletina** (pared) o un **manguito** (columna) que se pega por detrás.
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
    ledge: float = 3.0            # cuánto sobresalen el reborde y la pestaña (tira + difusor fino)
    hook_hole: float = 7.0        # diámetro del agujero del gancho (cable de hasta ~6 mm)
    hook_every: float = 120.0     # un gancho cada tanto (mm), como poco uno por trozo
    hook_width: float = 12.0      # largo de cada gancho a lo largo de la tira
    bed_mm: float = 220.0         # lado útil de la cama de la impresora
    joint_len: float = 40.0       # largo de la pletina / manguito de unión
    base_diameter: float = 120.0  # base cónica de la columna
    base_height: float = 28.0
    socket_depth: float = 35.0    # cuánto entra la columna en la base
    clearance: float = 0.3        # holgura de los encajes
    diffuser: bool = True         # difusor que encaja delante de la tira
    diffuser_thick: float = 1.2   # grosor del difusor (más grueso = luz más repartida, menos brillo)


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

def wall_profile(o: StlOptions) -> tuple[list[tuple[float, float]], float]:
    """Perfil de pared en (u = hacia delante, v = altura) y su altura total."""
    T, D, B = o.wall, o.ledge, 1.6
    zl = B + o.strip_width + 0.6           # hueco para la tira
    h = zl + D + 1.2                        # pestaña de arriba con chaflán a 45° (sin soportes)
    return [(-T, 0), (D, 0), (D, B), (0, B), (0, zl), (D, zl + D), (D, h), (-T, h)], h


def hook_profiles(o: StlOptions, top: float) -> list[list[tuple[float, float]]]:
    """Gancho: pie sobre la pared y anillo abierto hacia atrás (se mete el cable por detrás)."""
    uc = -o.wall / 2                       # encima de la pared: deja sitio al clip del difusor
    r_in = o.hook_hole / 2
    r_out = r_in + 2.4
    zc = top + 2.0 + r_out
    stem = [(uc - 2.5, top - 0.5), (uc + 2.5, top - 0.5), (uc + 2.5, zc - r_in), (uc - 2.5, zc - r_in)]
    a0, a1, seg = math.radians(215), math.radians(155 + 360), 28
    angs = [a0 + (a1 - a0) * i / seg for i in range(seg + 1)]
    ring = [(uc + r_out * math.cos(a), zc + r_out * math.sin(a)) for a in angs]
    ring += [(uc + r_in * math.cos(a), zc + r_in * math.sin(a)) for a in reversed(angs)]
    return [stem, ring]


def diffuser_profile(o: StlOptions, h: float) -> list[tuple[float, float]]:
    """Difusor (plástico transparente) delante de la tira: se encaja abrazando el reborde de abajo
    y la pestaña de arriba. Se imprime con la tapa de abajo en la cama."""
    D, c, t = o.ledge, o.clearance, o.diffuser_thick
    u0, u1 = D + c, D + c + t               # placa de delante
    ui = D - 1.2                             # cuánto abraza (deja holgura con el pie del gancho)
    zb, zt = -c, h + c
    return [(ui, zb - t), (u1, zb - t), (u1, zt + t), (ui, zt + t), (ui, zt), (u0, zt),
            (u0, zb), (ui, zb)]


def column_diffuser_profile(o: StlOptions) -> list[tuple[float, float]]:
    """Difusor de la columna: tapa delante del canal con dos alas que abrazan los lados.
    Se imprime con la tapa en la cama (alas hacia arriba)."""
    w, _ = column_size(o)
    a, t = w / 2 + o.clearance, o.diffuser_thick
    return [(-a - t, 0), (a + t, 0), (a + t, t + 4.0), (a, t + 4.0), (a, t), (-a, t),
            (-a, t + 4.0), (-a - t, t + 4.0)]


def strap_profile(o: StlOptions, h: float) -> list[tuple[float, float]]:
    """Pletina de unión: va pegada a la cara de atrás de la pared."""
    T = o.wall
    return [(-T - 1.6, 1.0), (-T, 1.0), (-T, h - 1.0), (-T - 1.6, h - 1.0)]


def column_size(o: StlOptions) -> tuple[float, float]:
    return o.strip_width + 2 * 2.4, 8.0


def column_profile(o: StlOptions) -> list[tuple[float, float]]:
    """Columna tumbada: espalda en la cama (v = 0) y canal de la tira arriba (la cara de delante)."""
    w, d = column_size(o)
    r = (o.strip_width + 0.4) / 2
    return [(-w / 2, 0), (w / 2, 0), (w / 2, d), (r, d), (r, d - 1.2), (-r, d - 1.2), (-r, d), (-w / 2, d)]


def sleeve_profile(o: StlOptions) -> list[tuple[float, float]]:
    """Manguito de unión de la columna: U que abraza espalda y lados (delante queda libre)."""
    w, d = column_size(o)
    a, c = w / 2 + o.clearance, w / 2 + o.clearance + 2.0
    return [(-c, 0), (c, 0), (c, d), (a, d), (a, 2.0), (-a, 2.0), (-a, d), (-c, d)]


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
    usable = o.bed_mm - 20.0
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
    parts = []
    diffusers: list[Part] = []
    dprof = diffuser_profile(o, h)
    same = strip.shape in ("line", "arc", "circle")   # trozos iguales: un archivo, imprimir varios
    for i, piece in enumerate(pieces):
        if same and i > 0:
            parts[0].count += 1
            continue
        m = Mesh()
        m.add(sweep(prof, frames_along(piece, side)))
        plen = _cum(piece)[-1]
        nh = max(1, round(plen / o.hook_every))
        for j in range(nh):
            c = plen * (j + 0.5) / nh
            hp = sub_path(piece, max(0.0, c - o.hook_width / 2), min(plen, c + o.hook_width / 2))
            for hpro in hooks:
                m.add(sweep(hpro, frames_along(hp, side)))
        name = (f"{label}_trozo" if same else f"{label}_trozo{i + 1}de{len(pieces)}") if len(pieces) > 1 else label
        parts.append(Part(name, m, note=f"{plen:.0f} mm de tira, {nh} gancho(s)"))
        if o.diffuser:
            dm = Mesh()
            dm.add(sweep(dprof, frames_along(piece, side)))
            diffusers.append(Part(name.replace("_trozo", "_difusor") if "_trozo" in name else f"{label}_difusor",
                                  dm, note="difusor (transparente): encaja delante de la tira"))
    if diffusers and same:
        diffusers[0].count = parts[0].count
    parts += diffusers
    joints = len(pieces) if closed and len(pieces) > 1 else len(pieces) - 1
    if joints > 0:
        sp = strap_profile(o, h)
        seen: dict[int, int] = {}
        for jn in range(joints):
            c = cuts[jn + 1] if jn + 1 < len(cuts) - 1 else total
            if closed and jn + 1 == len(cuts) - 1:   # la unión del cierre: final + principio
                a = sub_path(pts, total - o.joint_len / 2, total)
                b = sub_path(pts, 0.0, o.joint_len / 2)
                seg = a[:-1] + b
            else:
                seg = sub_path(pts, c - o.joint_len / 2, c + o.joint_len / 2)
            m = Mesh()
            m.add(sweep(sp, frames_along(seg, side)))
            key = 0 if strip.shape in ("line", "arc", "circle") else jn   # en curvas constantes, todas iguales
            if key in seen:
                parts[seen[key]].count += 1      # pletinas iguales: una sola, imprimir varias
                continue
            seen[key] = len(parts)
            parts.append(Part(f"{label}_union" if key == 0 else f"{label}_union{jn + 1}", m, note="pletina: se pega por detrás de la unión"))
    return parts


def _column_parts(length: float, label: str, o: StlOptions) -> list[Part]:
    usable = o.bed_mm - 20.0
    total = length + o.socket_depth
    k = max(1, math.ceil(total / usable))
    plen = total / k
    prof = column_profile(o)
    parts = []
    col = Mesh()
    col.add(sweep(prof, frames_along([(0.0, 0.0), (plen, 0.0)], 1.0)))
    parts.append(Part(f"{label}_columna", col, count=k,
                      note=f"{k} × {plen:.0f} mm (los {o.socket_depth:.0f} mm de abajo entran en la base)"))
    if k > 1:
        sl = Mesh()
        sl.add(sweep(sleeve_profile(o), frames_along([(0.0, 0.0), (o.joint_len, 0.0)], 1.0)))
        parts.append(Part(f"{label}_manguito", sl, count=k - 1, note="une dos trozos de columna (pegar)"))
    if o.diffuser:
        dm = Mesh()
        dm.add(sweep(column_diffuser_profile(o), frames_along([(0.0, 0.0), (plen, 0.0)], 1.0)))
        parts.append(Part(f"{label}_difusor", dm, count=k, note="difusor (transparente): encaja en la cara de delante"))
    parts.append(Part(f"{label}_base", base_mesh(o), note="base cónica con encaje para la columna"))
    return parts


def base_mesh(o: StlOptions) -> Mesh:
    w, d = column_size(o)
    iw, idp, t = w + 2 * o.clearance, d + 2 * o.clearance, 2.4
    ow, od = iw + 2 * t, idp + 2 * t
    r_top = math.hypot(ow / 2, od / 2) + 1.5
    m = Mesh()
    hb = o.base_height
    m.add(frustum(o.base_diameter / 2, o.base_diameter / 2, 3.0))
    m.add(frustum(o.base_diameter / 2, r_top, hb - 3.0, z0=3.0))
    z1 = hb + o.socket_depth
    m.add(box(-ow / 2, -od / 2, hb, ow / 2, -idp / 2, z1))
    m.add(box(-ow / 2, idp / 2, hb, ow / 2, od / 2, z1))
    m.add(box(-ow / 2, -idp / 2, hb, -iw / 2, idp / 2, z1))
    m.add(box(iw / 2, -idp / 2, hb, ow / 2, idp / 2, z1))
    return m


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
        "Ganchos: el cable entra por la abertura de atrás. Uniones: pegar la pletina o el manguito",
        "por detrás (cianoacrilato o epoxi). Columna: imprimir tumbada, de espaldas.",
        "Difusor: en el plástico transparente (PETG mejor que PLA), tal como sale; se encaja a",
        "presión delante de la tira. Si queda flojo o no entra, cambiar --clearance (0,3 mm).",
    ]
    (out / "LEEME.txt").write_text("\n".join(lines), encoding="utf-8")
    return lines
