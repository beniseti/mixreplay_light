"""Soportes imprimibles en 3D (STL) para las tiras LED: módulos genéricos de 15 cm.

Sin dependencias: geometría y STL binario escritos aquí.

- **Colgadas = la misma columna que la vertical** (decisión del usuario, 21 dic 2026) con un
  **gancho aparte** (`column_hook_mesh`) que la abraza y se cuelga del cable tensado. Las piezas
  colgadas anteriores (impresas de pie, `hanging_module`) siguen en el código pero no se exportan.
- `vertical`: **columna** con un canal para la tira (se imprime tumbada) y una **base cónica**. La
  columna entra en una sola posición, con los LEDs hacia delante, y el cable sale por detrás. Las
  columnas se apilan con su propia unión (cola de milano): no encajan con las piezas colgadas.

Detrás de la tira, **ranuras de ventilación**. Delante, un **difusor** (plástico transparente).
Medidas en mm.
"""
from __future__ import annotations

import math
import struct
from dataclasses import dataclass, field
from pathlib import Path

from .layout import StripLayout, path_m


@dataclass
class StlOptions:
    strip_width: float = 12.0     # ancho de la tira LED (10 mm la mayoría de 12 V; 12 deja margen)
    wall: float = 1.6             # paredes laterales de las piezas colgadas
    back: float = 2.4             # espalda de las piezas colgadas (detrás de la tira)
    hook_hole: float = 7.0        # hueco del gancho y de su entrada (cable ya tensado)
    hook_width: float = 12.0      # largo del gancho a lo largo de la pieza
    bed_mm: float = 180.0         # lado útil de la cama de la impresora
    base_diameter: float = 160.0  # base cónica de la columna (más ancha = aguanta mejor de pie)
    base_height: float = 28.0
    base_wall: float = 4.0        # paredes del encaje de la columna
    cable_slot: float = 12.0      # ranura y canaleta del cable de la tira, detrás de la columna
    socket_depth: float = 35.0    # cuánto entra la columna en la base
    clearance: float = 0.3        # holgura de los encajes
    diffuser: bool = True         # difusor que encaja delante de la tira
    diffuser_thick: float = 1.2   # grosor del difusor (más grueso = luz más repartida, menos brillo)
    diffuser_gap: float = 8.0     # distancia de la tira al difusor (más = luz más difuminada)
    diffuser_rib_pitch: float = 2.5   # nervios por dentro del difusor (0 = lisa)
    diffuser_rib_width: float = 1.0
    diffuser_rib_depth: float = 0.8
    # Centro del difusor más fino, como el que dio buen resultado en PLA blanco: los bordes que
    # entran en las ranuras con todo el grosor y el centro rebajado en curva (más luz, sin puntos).
    diffuser_center: float = 0.4     # grosor en el centro (= diffuser_thick: plano)
    diffuser_edge: float = 1.0       # borde plano a cada lado
    diffuser_curve: float = 2.4      # transición en curva del borde al centro
    clip_len: float = 15.0        # unión de la columna vertical (cola de milano)
    joint_len: float = 12.0       # tramo recto en cada extremo de las piezas colgadas
    tongue_len: float = 15.0      # lengüeta de la unión de las piezas colgadas
    # Grapa de las piezas colgadas (visto al imprimir, 20 dic 2026: la pestaña de la lengüeta, impresa
    # de pie, se doblaba separando capas y se rompía): pieza aparte impresa de pie, sus brazos se
    # doblan dentro de la capa y saltan sobre unos resaltes de las paredes de las dos piezas.
    clip_bump: float = 0.5        # lo que sale cada resalte de la pared
    clip_arm: float = 1.4         # grosor de los brazos de la grapa
    clip_spine: float = 1.6       # grosor del lomo (tapa la lengüeta por detrás)
    diffuser_fit: float = 0.05    # holgura de los raíles del difusor de la columna (visto: con 0,3 y 0,15 resbalaba)
    column_fit: float = 0.12      # holgura de la cola de milano de la vertical (visto: entraba floja)
    column_snap: float = 0.4      # resalte del macho de la vertical que salta en el hueco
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

# ------------------------------------------------------------------ recorridos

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


# ------------------------------------------------------------------ piezas

@dataclass
class Part:
    name: str
    mesh: Mesh
    count: int = 1
    note: str = ""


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


# ------------------------------------------------------------------ piezas colgadas: perfil

def hang_dims(o: StlOptions) -> dict:
    """Medidas del perfil colgado (u = a lo ancho, v = de la tira hacia el difusor; la espalda en
    v < 0) y de la unión (lengüeta, hueco y ventana)."""
    c, t, S, Tb = o.clearance, o.diffuser_thick, o.diffuser_gap, o.back
    r = (o.strip_width + 0.4) / 2                # media anchura del canal de la tira
    pw = r + 1.5                                 # media anchura del difusor (entra 1,5 mm por lado)
    uo = pw + c + o.wall                         # cara de fuera de las paredes
    g0, g1 = S - c, S + t + c                    # ranura del difusor
    vt = g1 + 1.6                                # pestaña de delante del difusor
    e = r - 2.0                                  # media anchura de la ranura de ventilación
    # Unión: la lengüeta es el centro de la espalda que sigue más allá del final (no sobresale:
    # así se imprime también en el extremo inclinado de las curvas), en cola de milano (más ancha
    # por fuera) para que no se salga hacia la tira; un dedo en medio lleva el diente.
    tw = min(3.6, e - c - 0.3)                   # media anchura de la lengüeta, por fuera
    twi = tw - 0.8                               # y por dentro (lado de la tira)
    fu, slot = min(1.4, twi - 1.4), 0.5          # dedo y corte a cada lado
    vb0 = -Tb - c - 1.6                          # cara de fuera del bloque hembra (con la ventana)
    b0 = o.tongue_len - 6.0                      # el diente: cara que engancha
    return dict(c=c, Tb=Tb, r=r, pw=pw, uo=uo, g0=g0, g1=g1, vt=vt, e=e, tw=tw, twi=twi, fu=fu,
                slot=slot, vb0=vb0, bu=e + 1.0,
                b0=b0, b1=b0 + 2.0, b2=o.tongue_len - 1.0,       # diente: engancha, plano, rampa
                w0=b0 - c, w1=o.tongue_len - 0.5, ww=fu + c,      # ventana de la hembra
                female=o.tongue_len + 2.0)                       # largo del bloque hembra


def hang_profile(o: StlOptions, part: str = "full") -> list[tuple[float, float]]:
    """Perfil colgado. `full` entero; `left`/`right` las mitades sin el centro de la espalda (ahí van
    las ranuras de ventilación); `center` ese centro."""
    d = hang_dims(o)
    r, pw, c, uo, g0, g1, vt, e, Tb = (d[k] for k in ("r", "pw", "c", "uo", "g0", "g1", "vt", "e", "Tb"))
    left = [(-uo, -Tb), (-e, -Tb), (-e, 0.0), (-r, 0.0), (-r, g0), (-pw - c, g0), (-pw - c, g1),
            (-r, g1), (-r, vt), (-uo, vt)]
    if part == "left":
        return left
    if part == "right":
        return [(-u, v) for u, v in reversed(left)]
    if part == "center":
        return [(-e - 0.2, -Tb), (e + 0.2, -Tb), (e + 0.2, 0.0), (-e - 0.2, 0.0)]
    right = [(-u, v) for u, v in reversed(left)]
    return [left[0], right[-1]] + right[:-3] + left[3:]    # espalda entera


def hook_profile(o: StlOptions) -> list[list[tuple[float, float]]]:
    """Gancho en «∩» encima de la espalda para el cable YA tensado: un poste sale de la espalda,
    el arco pasa por encima y la otra pata baja hasta dejar debajo una entrada de `hook_hole`, igual
    que el hueco (antes la entrada era más estrecha y no servía). El cable entra de lado por debajo
    de la pata, sube al arco y la pieza cuelga de él por gravedad."""
    Tb = o.back
    ri = o.hook_hole / 2
    ro = ri + 2.4
    leg = Tb + o.hook_hole                   # altura del final de la pata libre
    vc = leg + ri                            # centro del arco
    seg = 24
    out = [(ro * math.cos(math.radians(180 * k / seg)), -(vc + ro * math.sin(math.radians(180 * k / seg))))
           for k in range(seg + 1)]
    inn = [(ri * math.cos(math.radians(180 * k / seg)), -(vc + ri * math.sin(math.radians(180 * k / seg))))
           for k in range(seg, -1, -1)]
    poly = ([(ro, -leg)] + out + [(-ro, -(Tb - 0.4)), (-ri, -(Tb - 0.4))] + inn + [(ri, -leg)])
    return [poly]


def hook_top(o: StlOptions) -> float:
    return max(-v for p in hook_profile(o) for _, v in p)


def _hook_ramp(o: StlOptions) -> float:
    """Largo de la parte de abajo del gancho, que crece a menos de 45° (sin soportes)."""
    return 1.15 * hook_top(o)


# ------------------------------------------------------------------ piezas colgadas: recorrido

MODULE_MM = 150.0


def _unit(a, b):
    dx, dz = b[0] - a[0], b[1] - a[1]
    n = math.hypot(dx, dz) or 1.0
    return dx / n, dz / n


def frames_vertical(pts, side: float) -> list[tuple[Vec, Vec, Vec]]:
    """Marcos para barrer el perfil por un recorrido en el plano XZ (la pieza de pie): u = eje Y,
    v = normal del recorrido (a la derecha si side = 1). En los vértices, inglete."""
    out = []
    n = len(pts)
    for i in range(n):
        ts = []
        if i > 0:
            ts.append(_unit(pts[i - 1], pts[i]))
        if i < n - 1:
            ts.append(_unit(pts[i], pts[i + 1]))
        t = _unit((0.0, 0.0), (sum(v[0] for v in ts), sum(v[1] for v in ts)))
        nu = (t[1] * side, -t[0] * side)
        if len(ts) == 2:
            n1 = (ts[0][1] * side, -ts[0][0] * side)
            c = max(0.25, nu[0] * n1[0] + nu[1] * n1[1])
            nu = (nu[0] / c, nu[1] / c)
        out.append(((pts[i][0], 0.0, pts[i][1]), (0.0, 1.0, 0.0), (nu[0], 0.0, nu[1])))
    return out


def _at(pts, s: float):
    """Punto y dirección del recorrido a `s` mm del principio (más allá del final, lo prolonga)."""
    d = _cum(pts)
    for i in range(1, len(pts)):
        if s <= d[i] + 1e-9 or i == len(pts) - 1:
            a, b = pts[i - 1], pts[i]
            L = (d[i] - d[i - 1]) or 1.0
            f = (s - d[i - 1]) / L
            return (a[0] + f * (b[0] - a[0]), a[1] + f * (b[1] - a[1])), _unit(a, b)
    return pts[-1], _unit(pts[-2], pts[-1])


def _sweep_k(prof, pts, side: float, steps: list[tuple[float, float]], v0: float = 0.0) -> list:
    """Barrido por tramos rectos con el perfil escalado en v (k) alrededor de v = v0: rampas que
    crecen a menos de 45° para imprimir sin soportes."""
    fr = []
    for s, k in steps:
        p, t = _at(pts, s)
        n = (t[1] * side, -t[0] * side)
        fr.append(((p[0] + n[0] * v0, 0.0, p[1] + n[1] * v0), (0.0, 1.0, 0.0), (n[0] * k, 0.0, n[1] * k)))
    return sweep([(u, v - v0) for u, v in prof], fr)


def _seg(m: Mesh, prof, pts, side: float, s0: float, s1: float) -> None:
    m.add(sweep(prof, frames_vertical(sub_path(pts, s0, s1), side)))


def _straight_start(o: StlOptions) -> float:
    """Tramo recto del principio de las curvas: unión + gancho (así se imprimen en vertical)."""
    return hang_dims(o)["female"] + 1.0 + _hook_ramp(o) + o.hook_width + 1.0


def module_path(kind: str, deg: float, o: StlOptions,
                length: float = MODULE_MM) -> tuple[list[tuple[float, float]], float]:
    """Recorrido del módulo en el plano XZ tal como se imprime, y hacia dónde gira (1 derecha,
    −1 izquierda). Recta y curvas empiezan en vertical; las curvas tienen los extremos rectos
    (la unión es la misma en todas) y acaban inclinadas `deg`. La esquina, en «V» con las patas a 45°."""
    L, J = length, o.joint_len
    if kind == "line":
        return [(0.0, 0.0), (0.0, L)], 1.0
    if kind == "corner":
        a = L / 2 / math.sqrt(2)
        return [(-a, a), (0.0, 0.0), (a, a)], -1.0
    s0 = _straight_start(o)
    th = math.radians(deg)
    R = (L - s0 - J) / th
    n = max(8, int(deg / 2))
    pts = [(0.0, 0.0)] + [(R - R * math.cos(th * i / n), s0 + R * math.sin(th * i / n)) for i in range(n + 1)]
    end = pts[-1]
    pts.append((end[0] + J * math.sin(th), end[1] + J * math.cos(th)))
    return pts, 1.0


def _extended(pts, extra: float):
    t = _unit(pts[-2], pts[-1])
    return pts + [(pts[-1][0] + t[0] * extra, pts[-1][1] + t[1] * extra)]


def _back_spans(solid: list[tuple[float, float]], L: float, o: StlOptions) -> tuple[list, int]:
    """Tramos macizos del centro de la espalda: las zonas `solid` y, entre ellas, nervios con
    ranuras de ventilación. Devuelve (tramos, nº de ranuras)."""
    if not o.vents:
        return [(0.0, L)], 0
    zones = sorted(solid)
    spans, vents, pos = [], 0, 0.0
    for a, b in zones + [(L, L)]:
        if a > pos:
            gap = _vent_spans(a - pos, 1.0, o)
            spans += [(pos + x, pos + y) for x, y in gap]
            vents += len(gap) - 1
        if b > a:
            spans.append((a, b))
        pos = max(pos, b)
    return spans, vents


def _female(m: Mesh, pts, side: float, o: StlOptions) -> None:
    """Principio de la pieza: en la espalda, el hueco en cola de milano donde entra la lengüeta
    (abierto hacia abajo, en la cama). Por detrás lo tapa el gancho, que va encima."""
    d = hang_dims(o)
    c, Tb, e, ww, vb0 = d["c"], d["Tb"], d["e"], d["ww"], d["vb0"]
    # Ajuste apretado como la vertical (visto: con 0,3 las colgadas no se quedaban sujetas).
    f = o.column_fit
    po, pi = d["tw"] + f, d["twi"] + f          # medias anchuras del hueco: por fuera y por dentro
    side_l = [(-e - 0.2, -Tb - c), (-po, -Tb - c), (-pi, 0.0), (-e - 0.2, 0.0)]
    side_r = [(-u, v) for u, v in reversed(side_l)]
    for prof in (side_l, side_r):
        _seg(m, prof, pts, side, 0.0, d["female"])


def _male(m: Mesh, pts, side: float, o: StlOptions, L: float) -> None:
    """Lengüeta del final: el centro de la espalda sigue `tongue_len` mm en cola de milano (maciza y
    justa: entra a presión; la grapa es un refuerzo opcional)."""
    d = hang_dims(o)
    Tb, tw, twi = d["Tb"], d["tw"], d["twi"]
    ext = _extended(pts, o.tongue_len + 5.0)
    _seg(m, [(-tw, -Tb), (tw, -Tb), (twi, 0.0), (-twi, 0.0)], ext, side, L - 0.5, L + o.tongue_len)


CLIP_HALF = 12.0          # lo que la grapa cubre de cada pieza (= tramo recto del final)
BUMP_S = (4.0, 10.0)      # resaltes, desde el extremo de cada pieza


def bump_profile(o: StlOptions, sign: float = 1.0) -> list[tuple[float, float]]:
    """Resalte en la cara de fuera de una pared, cerca de delante: cara plana hacia la espalda
    (ahí engancha la grapa) y rampa hacia delante (por donde entra)."""
    d = hang_dims(o)
    uo, vt, b = d["uo"], d["vt"], o.clip_bump
    pts = [(uo - 0.2, vt - 4.5), (uo + b, vt - 4.5), (uo + b, vt - 3.0), (uo - 0.2, vt - 1.0)]
    return [(sign * u, v) for u, v in (pts if sign > 0 else reversed(pts))]


def _bumps(m: Mesh, pts, side: float, o: StlOptions, s0: float, s1: float) -> None:
    for sg in (1.0, -1.0):
        _seg(m, bump_profile(o, sg), pts, side, s0, s1)


def clip_mesh(o: StlOptions | None = None) -> Mesh:
    """Grapa de unión de las piezas colgadas, en la posición de imprimir (de pie: el perfil en la
    cama, el largo hacia arriba; así los brazos se doblan dentro de la capa). Lomo sobre la espalda
    de las dos piezas (tapa la lengüeta) y dos brazos con ventanas donde saltan los resaltes. Se
    pone desde delante empujando hacia la espalda; se quita tirando de las orejas hacia fuera."""
    o = o or StlOptions()
    d = hang_dims(o)
    c, uo, vt, Tb = d["c"], d["uo"], d["vt"], d["Tb"]
    ui = uo + c                       # cara de dentro de los brazos
    ua = ui + o.clip_arm
    vs0, vs1 = -Tb - c - o.clip_spine, -Tb - c
    w0, w1 = vt - 4.5 - 0.05, vt - 1.0 + c          # ventana (en v)
    L = 2 * CLIP_HALF
    m = Mesh()
    m.add(box(-ua, vs0, 0.0, ua, vs1, CLIP_HALF))   # lomo: solo sobre la pieza con lengüeta (en la
                                                    # otra está el gancho, que ya tapa la lengüeta)
    wins = [(BUMP_S[0] - c, BUMP_S[1] + c), (L - BUMP_S[1] - c, L - BUMP_S[0] + c)]
    for sg in (1.0, -1.0):
        a, b = sorted((sg * ui, sg * ua))
        m.add(box(a, vs1 - 0.1, 0.0, b, w0, L))     # brazo hasta la ventana
        m.add(box(a, w1, 0.0, b, vt + 0.6, L))      # brazo después de la ventana
        z = 0.0
        for z0, z1 in wins + [(L, L)]:              # entre ventanas
            if z0 > z:
                m.add(box(a, w0 - 0.1, z, b, w1 + 0.1, z0))
            z = z1
        e0, e1 = sorted((sg * ui, sg * (ua + 1.8)))
        m.add(box(e0, vt + 0.5, 0.0, e1, vt + 1.9, L))   # oreja para soltarla
    return m


def hanging_module(kind: str, deg: float, bend: str, o: StlOptions | None = None,
                   tongue: bool = True, length: float = MODULE_MM) -> tuple[Mesh, int]:
    """Un módulo colgado de 15 cm, en la posición de imprimir. `bend`: «baja» (gira hacia donde miran
    los LEDs) o «sube» (hacia la espalda). Devuelve la malla y el nº de ranuras de ventilación."""
    o = o or StlOptions()
    d = hang_dims(o)
    L = length if kind == "line" else MODULE_MM
    pts, turn = module_path(kind, deg, o, L)
    side = turn if bend == "baja" else -turn
    m = Mesh()
    fr = frames_vertical(pts, side)
    m.add(sweep(hang_profile(o, "left"), fr))
    m.add(sweep(hang_profile(o, "right"), fr))
    solid = [(0.0, d["female"] + 1.0), (L - o.joint_len - 1.0, L)]
    if kind == "corner":
        solid.append((L / 2 - 15.0, L / 2 + 15.0))
    else:
        # El gancho sale de la cama (principio de la pieza): sin rampa, así el paso del cable queda
        # abierto de punta a punta (visto: la rampa de 45° lo tapaba). Encima del hueco de la
        # unión: tapa la lengüeta de la pieza anterior por detrás (por eso la grapa solo lleva lomo
        # en la otra mitad).
        solid.append((0.0, o.hook_width))
        for hp in hook_profile(o):
            _seg(m, hp, pts, side, 0.0, o.hook_width)
    spans, vents = _back_spans(solid, L, o)
    spans = [(max(a, d["female"]), b) for a, b in spans if b > d["female"]]   # ahí va el hueco
    for a, b in spans:
        _seg(m, hang_profile(o, "center"), pts, side, a, b)
    _female(m, pts, side, o)
    _bumps(m, pts, side, o, *BUMP_S)
    _bumps(m, pts, side, o, L - BUMP_S[1], L - BUMP_S[0])
    if tongue:
        _male(m, pts, side, o, L)
    if kind == "corner":      # pie bajo el vértice: sin él, la «V» se apoyaría en una arista
        (_, _, z0), _ = m.bounds()
        m.add(box(-4.0, -d["uo"], z0, 4.0, d["uo"], z0 + 4.0))
    return m, vents


def diffuser_section(o: StlOptions, hw: float, v0: float, sign: float = 1.0) -> list[tuple[float, float]]:
    """Sección del difusor (media anchura `hw`): cara de dentro en `v0`, la de fuera a
    `diffuser_thick` en los bordes y rebajada en curva hasta `diffuser_center` en medio.
    `sign` = −1 la da hacia el otro lado (v decreciente)."""
    t, tc = o.diffuser_thick, min(o.diffuser_thick, max(0.2, o.diffuser_center))
    e, f = o.diffuser_edge, o.diffuser_curve
    v = lambda dv: v0 + sign * dv
    if tc >= t - 1e-6 or hw <= e + f + 0.5:
        top = [(hw, v(t)), (-hw, v(t))]
    else:
        right = [(hw, v(t)), (hw - e, v(t))]
        for i in range(1, 7):
            k = i / 6
            right.append((hw - e - f * k, v(t - (t - tc) * (1 - (1 - k) ** 2))))
        top = right + [(-u, w) for u, w in reversed(right)]
    pts = [(-hw, v(0.0)), (hw, v(0.0))] + top
    return pts if sign > 0 else list(reversed(pts))


def _diffuser_strip(o: StlOptions, hw: float, rib_hw: float, length: float) -> Mesh:
    """Difusor recto tumbado: nervios en la cama (cara de dentro) y la placa encima con el centro
    rebajado arriba (así se imprimió el de prueba, sin soportes)."""
    rd = o.diffuser_rib_depth if o.diffuser_rib_pitch > 0 else 0.0
    m = Mesh()
    m.add(sweep(diffuser_section(o, hw, rd), frames_along([(0.0, 0.0), (length, 0.0)], 1.0)))
    if rd:
        x, w = o.diffuser_rib_pitch / 2, o.diffuser_rib_width / 2
        while x + w < length:
            m.add(box(x - w, -rib_hw, 0.0, x + w, rib_hw, rd + 0.1))
            x += o.diffuser_rib_pitch
    return m


def diffuser_flat(o: StlOptions, length: float) -> Mesh:
    """Difusor de las piezas colgadas: tira con nervios por dentro (se imprime tumbada, con los
    nervios en la cama). Es fino: entra por las ranuras y se dobla con las curvas."""
    d = hang_dims(o)
    return _diffuser_strip(o, d["pw"], d["r"] - 0.3, length)


# ------------------------------------------------------------------ columna vertical

def _col_dims(o: StlOptions) -> dict:
    """Columna con raíles: paredes a los lados que suben por delante y sujetan el difusor a
    `diffuser_gap` mm de la tira (misma idea que la pared de las demás formas)."""
    wb, d = column_size(o)
    c, t, S = o.diffuser_fit, o.diffuser_thick, o.diffuser_gap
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
    return _diffuser_strip(o, k["pw"], k["ui"] - 0.3, length)


def column_size(o: StlOptions) -> tuple[float, float]:
    return o.strip_width + 2 * 2.4, 8.0


def column_profile(o: StlOptions) -> list[tuple[float, float]]:
    """Columna tumbada: espalda en la cama (v = 0) y canal de la tira arriba (la cara de delante)."""
    w, d = column_size(o)
    r = (o.strip_width + 0.4) / 2
    return [(-w / 2, 0), (w / 2, 0), (w / 2, d), (r, d), (r, d - 1.2), (-r, d - 1.2), (-r, d), (-w / 2, d)]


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
        x1, x2 = SNAP_POCKET
        for xa, xb, wide in ((0.0, x1, 0.0), (x1, x2, o.column_snap + 0.05), (x2, x0 + 0.2, 0.0)):
            m.add(sweep([(-w / 2, 0), *_pocket_profile(o, wide), (w / 2, 0), (w / 2, d), (r, d), (r, d - 1.2),
                         (-r, d - 1.2), (-r, d), (-w / 2, d)], frames_along([(xa, 0.0), (xb, 0.0)], 1.0)))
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
    mid = top - (pw + o.column_fit - flat)
    return pw - mid * math.tan(math.radians(30)), pw, flat, mid, top


# Resalte del macho de la vertical (desde el final de la columna) y escalón del hueco donde salta.
SNAP_X = (8.5, 9.3, 11.5, 13.5)       # sube (enganche), lleno, lleno, baja (entrada)
SNAP_POCKET = (8.4, 13.7)


def _pocket_profile(o: StlOptions, wide: float = 0.0) -> list[tuple[float, float]]:
    """Contorno del hueco del principio de la columna, de izquierda a derecha (abierto abajo).
    `wide`: el escalón donde salta el resalte del macho (más ancho y, arriba, a 45°)."""
    bw, pw, flat, mid, top = _dovetail(o)
    c = o.column_fit
    return [(-bw - c - wide, 0), (-pw - c - wide, mid - wide), (-flat, top), (flat, top),
            (pw + c + wide, mid - wide), (bw + c + wide, 0)]


def _clip_profile(o: StlOptions) -> list[tuple[float, float]]:
    """Contorno del macho: el del hueco con holgura (0,1 mm más en el techo, por si cuelga algo)."""
    bw, pw, flat, mid, top = _dovetail(o)
    return [(-bw, 0), (bw, 0), (pw, mid - 0.1), (flat, top - o.column_fit - 0.1),
            (-flat, top - o.column_fit - 0.1), (-pw, mid - 0.1)]


def _prong(o: StlOptions, sign: float, wide: float) -> list[tuple[float, float]]:
    """Medio macho (sign = −1 izquierda), separado del otro por una ranura: se dobla hacia dentro
    (en la capa: la columna se imprime tumbada) para que el resalte pase y salte en el escalón."""
    bw, pw, flat, mid, top = _dovetail(o)
    sl = 0.6
    t = top - o.column_fit - 0.1
    pts = [(sl, 0), (bw + wide, 0), (pw + wide, mid - 0.1 - wide), (flat, t), (sl, t)]
    return [(sign * u, v) for u, v in (pts if sign > 0 else reversed(pts))]


def _loft_x(profiles: list, xs: list[float]) -> list:
    """Como sweep a lo largo de x, pero con un perfil (mismo nº de puntos) en cada x."""
    if _area(profiles[0]) < 0:
        profiles = [p[::-1] for p in profiles]
    rings = [[(x, u, v) for u, v in prof] for prof, x in zip(profiles, xs)]
    n = len(profiles[0])
    tris = []
    for r0, r1 in zip(rings, rings[1:]):
        for i in range(n):
            a, b = r0[i], r0[(i + 1) % n]
            c, d = r1[(i + 1) % n], r1[i]
            tris += [(a, b, c), (a, c, d)]
    caps = triangulate(profiles[0])
    tris += [(rings[-1][a], rings[-1][b], rings[-1][c]) for a, b, c in caps]
    tris += [(rings[0][a], rings[0][c], rings[0][b]) for a, b, c in caps]
    return tris


def _column_clip(m: Mesh, plen: float, o: StlOptions) -> None:
    """Macho en cola de milano al final de la columna: entra deslizando en el hueco del principio
    de la siguiente, así las dos quedan en línea, con el mismo ancho y sin poder separarse. Visto al
    imprimir: entraba flojo y se salía → más justo (`column_fit`) y partido en dos con un resalte
    que salta en un escalón del hueco (clic); se separa tirando fuerte."""
    # Apoyado en la cama (sin soportes) y metido 4 mm en la columna para que no se parta.
    m.add(sweep(_clip_profile(o), frames_along([(plen - 4.0, 0.0), (plen + 2.0, 0.0)], 1.0)))
    tip = o.clip_len - 0.5
    b = o.column_snap
    a, f0, f1, e = SNAP_X
    for sg in (1.0, -1.0):
        xs = [2.0 - 0.1, a, f0, f1, e, tip]
        ws = [0.0, 0.0, b, b, 0.0, 0.0]
        m.add(_loft_x([_prong(o, sg, w) for w in ws], [plen + x for x in xs]))


# ------------------------------------------------------------------ curvas y esquinas de la columna

# Pedido del usuario (21 dic 2026): curvas de 22,5° y 45° y esquina de 90° que giran A LOS LADOS
# (vistas desde arriba, colgadas con los LEDs abajo). La tira va soldada a trozos, así que no tiene
# que doblarse de canto. Misma columna, mismo encaje con clic y mismos raíles: la curva queda en el
# plano de la cama y se imprime tumbada, sin soportes.
TURNS = {"curva22": ("arc", 22.5), "curva45": ("arc", 45.0), "esquina90": ("corner", 90.0)}
SIDES = {"derecha": 1.0, "izquierda": -1.0}   # vista desde arriba, colgada (impresa, es al revés)


def turn_path(kind: str, deg: float, turn: float, length: float = MODULE_MM) -> list[tuple[float, float]]:
    """Recorrido del eje de la columna en la cama (sale de (0, 0) hacia +x). `turn` = +1 gira hacia
    +y en la cama, que colgada (dada la vuelta) es a la derecha vista desde arriba."""
    if kind == "corner":
        h = length / 2
        a = math.radians(deg)
        return [(0.0, 0.0), (h, 0.0), (h + h * math.cos(a), turn * h * math.sin(a))]
    R = length / math.radians(deg)
    n = max(8, int(length / 2))
    return [(R * math.sin(length * i / n / R), turn * R * (1 - math.cos(length * i / n / R))) for i in range(n + 1)]


def _transformed(tris, p, ang: float) -> list:
    c, s = math.cos(ang), math.sin(ang)
    return [tuple((p[0] + c * v[0] - s * v[1], p[1] + s * v[0] + c * v[1], v[2]) for v in t) for t in tris]


def column_turn_mesh(kind: str, deg: float, turn: float, o: StlOptions | None = None) -> tuple[Mesh, int]:
    """Columna curva o en esquina: hueco al principio (recto, como el de la columna), raíles y
    cuerpo siguiendo el recorrido (con ranuras de ventilación) y el macho al final, en la
    dirección del último tramo: encaja con las columnas rectas y con las demás curvas."""
    o = o or StlOptions()
    pts = turn_path(kind, deg, turn)
    L = _cum(pts)[-1]
    m = Mesh()
    x0 = o.clip_len
    for sg in (1.0, -1.0):
        m.add(sweep(column_rail(o, sg), frames_along(pts, 1.0)))
    w, d = column_size(o)
    r = (o.strip_width + 0.4) / 2
    x1, x2 = SNAP_POCKET
    for xa, xb, wide in ((0.0, x1, 0.0), (x1, x2, o.column_snap + 0.05), (x2, x0 + 0.2, 0.0)):
        m.add(sweep([(-w / 2, 0), *_pocket_profile(o, wide), (w / 2, 0), (w / 2, d), (r, d), (r, d - 1.2),
                     (-r, d - 1.2), (-r, d), (-w / 2, d)], frames_along([(xa, 0.0), (xb, 0.0)], 1.0)))
    # El hueco va en recto (el macho de la anterior es recto) y los raíles siguen la curva: en la
    # curva de 45° se separan ~0,6 mm al final del hueco. Unos laterales macizos por la curva tapan
    # esa rendija (el hueco, de ~5,6 mm de media anchura, no llega a ellos).
    e0 = max(u for u, _ in _pocket_profile(o, o.column_snap + 0.05)) + 1.2
    for sg in (1.0, -1.0):
        m.add(sweep([(sg * e0, 0), (sg * w / 2, 0), (sg * w / 2, d), (sg * e0, d)],
                    frames_along(sub_path(pts, 0.0, x0 + 0.2), 1.0)))
    body = sub_path(pts, x0, L)
    spans = _vent_spans(L - x0, 5.0 + o.clip_len, o)
    if kind == "corner":                       # el vértice, macizo (la ventilación sigue en cada pata)
        spans = [sp for sp in spans if not (sp[0] < L / 2 - x0 < sp[1])] if len(spans) > 1 else spans
    if len(spans) <= 1:
        m.add(sweep(column_profile(o), frames_along(body, 1.0)))
        vents = 0
    else:
        e = r - 2.0
        fr = frames_along(body, 1.0)
        m.add(sweep([(-w / 2, 0), (-e, 0), (-e, d - 1.2), (-r, d - 1.2), (-r, d), (-w / 2, d)], fr))
        m.add(sweep([(e, 0), (w / 2, 0), (w / 2, d), (r, d), (r, d - 1.2), (e, d - 1.2)], fr))
        for a, b in spans:
            m.add(sweep([(-e - 0.2, 0), (e + 0.2, 0), (e + 0.2, d - 1.2), (-e - 0.2, d - 1.2)],
                        frames_along(sub_path(pts, x0 + a, x0 + b), 1.0)))
        vents = len(spans) - 1
    # Macho: se hace en recto al final de una columna de largo 0 y se lleva al final del recorrido.
    clip = Mesh()
    _column_clip(clip, 0.0, o)
    bx, by = pts[-1]
    ang = turn * math.radians(deg)               # dirección del final (la de la curva, exacta)
    for sh in clip.shells:
        m.add(_transformed(sh, (bx, by), ang))
    return m, vents


def _ribbed(o: StlOptions, path, hw: float, rib_hw: float) -> Mesh:
    rd = o.diffuser_rib_depth if o.diffuser_rib_pitch > 0 else 0.0
    m = Mesh()
    m.add(sweep(diffuser_section(o, hw, rd), frames_along(path, 1.0)))
    if rd:
        L = _cum(path)[-1]
        x, w = o.diffuser_rib_pitch / 2, o.diffuser_rib_width / 2
        prof = [(-rib_hw, 0.0), (rib_hw, 0.0), (rib_hw, rd + 0.1), (-rib_hw, rd + 0.1)]
        while x + w < L:
            m.add(sweep(prof, frames_along(sub_path(path, x - w, x + w), 1.0)))
            x += o.diffuser_rib_pitch
    return m


def turn_diffuser(kind: str, deg: float, turn: float, o: StlOptions | None = None) -> tuple[Mesh, int]:
    """Difusor de la curva: curvo, del mismo radio, entra deslizándolo por los raíles desde un
    extremo. En la esquina, dos trozos rectos (deslizando no pasaría el vértice): uno por pata,
    hasta el inglete por dentro."""
    o = o or StlOptions()
    k = _col_dims(o)
    if kind == "corner":
        leg = MODULE_MM / 2 - k["pw"] * math.tan(math.radians(deg) / 2) - 0.5
        return _ribbed(o, [(0.0, 0.0), (leg, 0.0)], k["pw"], k["ui"] - 0.3), 2
    path = sub_path(turn_path(kind, deg, turn), 0.25, MODULE_MM - 0.25)
    return _ribbed(o, path, k["pw"], k["ui"] - 0.3), 1


def turn_parts(o: StlOptions | None = None) -> list[Part]:
    o = o or StlOptions()
    parts = []
    for name, (kind, deg) in TURNS.items():
        for side, sg in SIDES.items():
            mesh, vents = column_turn_mesh(kind, deg, sg, o)
            what = "esquina de 90°" if kind == "corner" else f"curva de {deg:g}°".replace(".", ",")
            parts.append(Part(f"{name}_{side}", mesh,
                              note=f"{what} a la {side} (vista desde arriba, colgada), 15 cm, con clip"))
            if o.diffuser and kind == "arc":
                dm, _ = turn_diffuser(kind, deg, sg, o)
                parts.append(Part(f"{name}_difusor_{side}", dm, note=f"difusor curvo de la {name} a la {side}"))
        if o.diffuser and kind == "corner":
            dm, n = turn_diffuser(kind, deg, 1.0, o)
            parts.append(Part(f"{name}_difusor", dm, count=n, note="difusor de la esquina: uno por pata (las dos)"))
    return parts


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
    # Visto al imprimir (21 dic 2026): con 0,6 mm por lado y nervios de 0,45 la columna bailaba.
    c = o.clearance                          # 0,3 por lado (21 dic: con 0,4 seguiría holgada)
    iw, idp, t = w + 2 * c, d + 2 * c, o.base_wall
    return dict(w=w, d=d, c=c, iw=iw, idp=idp, ow=iw + 2 * t, od=idp + 2 * t,
                a=o.cable_slot / 2,           # media anchura de la ranura y la canaleta del cable
                tw=k["ui"] - 0.4,            # media anchura de la lengüeta de delante
                ty=d / 2 - (k["vg1"] + 0.3),  # hasta dónde llega la lengüeta (entra entre los raíles)
                rib=c - 0.05,                # nervios que se aplastan al meter la columna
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


def base_socket_cut(o: StlOptions, depth: float = 20.0) -> Mesh:
    """Recorte de prueba de la base: el encaje de la columna (paredes, lengüeta y nervios) sobre
    una placa de 2 mm, sin el cono. Para ver si la columna entra antes de imprimir 100 g."""
    s = _socket(o)
    m = Mesh()
    m.add(box(-s["ow"] / 2, -s["od"] / 2, 0.0, s["ow"] / 2, s["od"] / 2, 2.0))
    m.add(sweep(_socket_outline(o), [((0.0, 0.0, 1.9), (1.0, 0.0, 0.0), (0.0, 1.0, 0.0)),
                                     ((0.0, 0.0, 2.0 + depth), (1.0, 0.0, 0.0), (0.0, 1.0, 0.0))]))
    iw, idp, h = s["iw"] / 2, s["idp"] / 2, s["rib"]
    xb, xf = (s["a"] + iw) / 2, (s["tw"] + iw) / 2
    for x, y, n in [(-iw, -idp / 2, (1, 0)), (-iw, idp / 2, (1, 0)), (iw, -idp / 2, (-1, 0)),
                    (iw, idp / 2, (-1, 0)), (-xb, idp, (0, -1)), (xb, idp, (0, -1)),
                    (-xf, -idp, (0, 1)), (xf, -idp, (0, 1))]:
        m.add(_rib(x, y, n, h, 2.0, 2.0 + depth))
    return m


# ------------------------------------------------------------------ módulos genéricos

# nombre → (forma, grados, descripción). Todos miden 15 cm de tira y encajan entre sí.
MODULES = {
    "recta": ("line", 0.0, "recta de 15 cm"),
    "curva22": ("arc", 22.5, "curva de 22,5°"),
    "curva45": ("arc", 45.0, "curva de 45°"),
    "esquina90": ("corner", 90.0, "esquina de 90° (7,5 + 7,5 cm)"),
}

_BEND = {"baja": "gira hacia donde miran los LEDs", "sube": "gira hacia la espalda"}


def column_hook_mesh(o: StlOptions | None = None) -> Mesh:
    """Gancho aparte para colgar la columna (decisión del usuario, 21 dic 2026: «exactamente lo
    mismo que la vertical, pero con un gancho»). Abrazadera en «C» que abraza la columna: lomo por
    la espalda con el gancho en ∩ encima y dos brazos por los lados con un labio que se engancha
    delante, en lo alto de los raíles (sin tapar el difusor). Se imprime de pie, el perfil en la
    cama (los brazos se doblan dentro de la capa). Se cuelga primero del cable tensado y luego la
    columna se empuja desde abajo (LEDs abajo) hasta que hace clic; tantos como haga falta."""
    o = o or StlOptions()
    k = _col_dims(o)
    uo, vt = k["uo"], k["vtop"]
    a, t, sp = uo + 0.15, 1.8, 2.4
    y0 = -0.15                                   # cara de dentro del lomo
    lip = uo - 1.0                               # hasta dónde entra el labio (encima del raíl)
    g = 0.2                                      # holgura del labio sobre el raíl (0,1 no hacía clic)
    right = [(a, y0), (a + t, y0), (a + t, vt + g + 1.5), (a + 0.6, vt + g + 1.5),
             (lip, vt + g + 0.4), (lip, vt + g), (a, vt + g)]
    left = [(-u, v) for u, v in reversed(right)]
    fr = [((0.0, 0.0, 0.0), (1.0, 0.0, 0.0), (0.0, 1.0, 0.0)),
          ((0.0, 0.0, o.hook_width), (1.0, 0.0, 0.0), (0.0, 1.0, 0.0))]
    m = Mesh()
    m.add(box(-a - t, y0 - sp, 0.0, a + t, y0 + 0.05, o.hook_width))   # lomo
    for prof in (right, left):
        m.add(sweep(prof, fr))
    shift = o.back - (sp - y0) + 0.0                                     # el gancho, sobre el lomo
    for hp in hook_profile(o):
        m.add(sweep([(u, v + shift) for u, v in hp], fr))
    return m


def module_parts(o: StlOptions | None = None) -> list[Part]:
    """Juego de módulos genéricos de 15 cm: la columna (vertical y colgada, la misma pieza), su
    difusor, la base cónica (vertical) y el gancho aparte (colgada). Las piezas colgadas de antes
    (rectas y curvas impresas de pie) no se generan: no se quedaban sujetas entre ellas."""
    o = o or StlOptions()
    parts: list[Part] = []
    parts.append(Part("gancho", column_hook_mesh(o),
                      note="para colgar la columna del cable tensado (de pie, el perfil en la cama)"))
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
    parts += turn_parts(o)
    return parts


def test_cut_length(o: StlOptions | None = None) -> float:
    """Largo mínimo de una recta con todo: hueco, gancho y lengüeta."""
    o = o or StlOptions()
    return math.ceil(hang_dims(o)["female"] + 2.0 + _hook_ramp(o) + o.hook_width + o.joint_len + 4.0)


def test_cut_parts(o: StlOptions | None = None) -> list[Part]:
    """Recortes cortos para probar encajes antes de imprimir las piezas enteras: dos rectas cortas
    (unión, pestaña, gancho y ranuras del difusor), un trozo de difusor, dos columnas cortas (cola
    de milano y raíles) con su difusor, y la parte de arriba de la base (el encaje de la columna)."""
    o = o or StlOptions()
    parts = [Part("prueba_gancho", column_hook_mesh(o), note="el gancho: prueba si abraza la columna")]
    cl = o.clip_len * 2 + 10.0
    for clip in (True, False):
        col = Mesh()
        _column(col, cl, o, pocket=True)
        if clip:
            _column_clip(col, cl, o)
        parts.append(Part("prueba_columna" if clip else "prueba_columna_final", col,
                          note=f"columna corta de {cl:.0f} mm" + (", con macho" if clip else ", sin macho")))
    if o.diffuser:
        parts.append(Part("prueba_columna_difusor", column_diffuser_mesh(o, cl), note="difusor de la columna corta"))
    parts.append(Part("prueba_encaje_base", base_socket_cut(o),
                      note="el encaje de la base sin el cono: prueba si entra la columna"))
    return parts


def _write_parts(parts: list[Part], out: Path) -> list[str]:
    lines = []
    for p in parts:
        p.mesh.write(out / f"{p.name}.stl", p.name)
        lo, hi = p.mesh.bounds()
        size = " × ".join(f"{hi[i] - lo[i]:.0f}" for i in range(3))
        times = f"  ×{p.count}" if p.count > 1 else ""
        lines.append(f"  {p.name}.stl{times}  ({size} mm)  {p.note}")
    return lines


def export_modules(out: Path, o: StlOptions | None = None) -> list[str]:
    o = o or StlOptions()
    out.mkdir(parents=True, exist_ok=True)
    lines = [f"Módulos de 15 cm para las tiras LED (tira de {o.strip_width:.0f} mm de ancho)", ""]
    lines += _write_parts(module_parts(o), out)
    cuts = out / "recortes"
    cuts.mkdir(exist_ok=True)
    lines += ["", "Recortes para probar los encajes antes de imprimir las piezas enteras (carpeta recortes/):"]
    lines += _write_parts(test_cut_parts(o), cuts)
    lines += ["", *_HOW]
    (out / "LEEME.txt").write_text("\n".join(lines), encoding="utf-8")
    return lines


_HOW = [
    "Cómo imprimir: PLA o PETG, capa 0,2 mm, 3 perímetros, sin soportes.",
    "Columna: la misma pieza para las tiras verticales y para las colgadas. Tumbada, de espaldas;",
    "el macho del final entra en el hueco del principio de la siguiente hasta que hace clic (se",
    "separa tirando fuerte). La última de cada tira, «vertical_final» (sin macho).",
    "Colgadas del techo: cuelga los GANCHOS del cable ya tensado (el cable entra de lado por debajo",
    "de la pata libre y sube al arco) y después empuja la columna desde abajo, con los LEDs hacia",
    "abajo, dentro de cada gancho hasta que los labios hacen clic delante. Uno cerca de cada",
    "extremo y de cada unión. El gancho se imprime de pie, como sale.",
    "Vertical: la base, con la parte ancha en la cama. La columna entra en la base con los LEDs",
    "hacia delante (solo entra así) y apretada. El cable se mete desde arriba por la ranura de",
    "detrás y sale por la canaleta, al lado contrario de la luz.",
    "Curvas y esquinas (curva22, curva45, esquina90): giran a los lados, vistas desde arriba con",
    "la barra colgada (los LEDs abajo); «derecha»/«izquierda» es como gira vista desde arriba. Encajan",
    "con las columnas y entre ellas igual que las rectas. Tumbadas, como la columna. La tira va",
    "soldada a trozos en la curva. Los ganchos, en los tramos rectos. Difusor de la curva: curvo,",
    "entra deslizándolo desde un extremo; en la esquina, dos difusores rectos, uno por cada pata.",
    "Difusor: PLA blanco (o transparente), tumbado con los nervios en la cama; el centro es fino",
    "(0,4 mm). Nervios hacia la tira. Entra deslizándolo por los raíles desde un extremo, antes de",
    "encajar la columna siguiente. Encajes duros o flojos: --clearance.",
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


def strip_plan(strip: StripLayout, label: str, o: StlOptions | None = None) -> tuple[list[str], list[Part]]:
    """Qué imprimir para una tira del montaje: rectas → cuántos módulos; vertical → columnas y base
    a su medida; formas vistas desde arriba (arco, círculo, esquina, marco) → aviso: mirando hacia
    abajo, una tira normal tendría que doblarse de canto (se arruga)."""
    o = o or StlOptions()
    length = path_m(strip) * 1000.0
    head = f"{label} ({strip.shape}, {length / 10:.0f} cm):"
    if strip.shape == "vline":
        parts = _column_parts(length, label, o)
        return [head] + [f"  {p.name}.stl  ×{p.count}  {p.note}" for p in parts], parts
    if strip.shape == "line":
        n = max(1, math.ceil(length / MODULE_MM - 0.02))
        lines = [head, f"  vertical.stl ×{n - 1} + vertical_final.stl ×1 ({n * 15} cm, colgadas)",
                 f"  gancho.stl ×{n + 1} (uno cerca de cada extremo y de cada unión)"]
        if o.diffuser:
            lines.append(f"  vertical_difusor.stl ×{n}")
        return lines, []
    return [head, "  combina rectas (vertical.stl) con curva22_*/curva45_* (8 de 45° = un círculo de 1,2 m)",
            "  y esquina90_*; la tira va soldada a trozos en las curvas y esquinas."], []


def export(strips: list[tuple[str, StripLayout]], out: Path, o: StlOptions | None = None) -> list[str]:
    """Módulos genéricos + qué imprimir para cada tira del montaje (la vertical, a su medida).
    Escribe los STL y un LEEME.txt en `out`; devuelve las líneas del resumen."""
    o = o or StlOptions()
    out.mkdir(parents=True, exist_ok=True)
    lines = [f"Soportes para las tiras LED (cama de {o.bed_mm:.0f} mm, tira de {o.strip_width:.0f} mm de ancho)", ""]
    for label, strip in strips:
        plan, parts = strip_plan(strip, label, o)
        for p in parts:
            p.mesh.write(out / f"{p.name}.stl", p.name)
        lines += plan + [""]
    lines += ["Módulos:", *_write_parts(module_parts(o), out), "", *_HOW]
    (out / "LEEME.txt").write_text("\n".join(lines), encoding="utf-8")
    return lines
