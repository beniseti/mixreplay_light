"""Gramos de filamento estimados de cada módulo impreso en 3D, a partir de su geometría STL.

    python cloud/tools/estimate_print_grams.py [--infill 15] [--voxel 0.15] [archivo.stl …]

Hace lo mismo que un laminador, en pequeño: pasa la pieza a vóxeles (las partes que se solapan
cuentan una vez), deja macizos los perímetros y las capas de arriba y abajo, y el resto al % de
relleno. La tienda usa 25 g cada 15 cm (dato del usuario); de aquí solo sale la base de la vertical
(``printing.base_grams``) y, con los STL de los ganchos como argumentos, los suyos (``hook_grams``…). Se cambia en «Perfil impreso en 3D» del panel de costes.
"""

from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

PERIMETERS_MM = 3 * 0.45          # 3 perímetros (como dice el LEEME de los STL)
SKIN_MM = 4 * 0.2                 # 4 capas macizas arriba y abajo
DENSITY = {"body": 1.24, "diffuser": 1.27}     # g/cm³: PLA y PETG
WASTE = 1.03                      # falda y purga


class StlMesh:
    """Un STL binario, apoyado en la cama, con lo que usa :func:`voxelize`."""

    def __init__(self, path: Path):
        raw = path.read_bytes()
        n = int.from_bytes(raw[80:84], "little")
        rec = np.dtype([("normal", "<3f4"), ("v", "<9f4"), ("attr", "<u2")])
        self.tris = np.frombuffer(raw, dtype=rec, count=n, offset=84)["v"].reshape(-1, 3, 3).astype(float)

    def placed(self):
        self.tris = self.tris - self.tris.reshape(-1, 3).min(axis=0)
        return self

    def triangles(self):
        return self.tris


def voxelize(mesh, step: float) -> np.ndarray:
    """Vóxeles dentro de la pieza (número de vueltas > 0 a lo largo de z)."""
    tris = np.array(list(mesh.placed().triangles()), dtype=float)
    nx, ny, nz = (int(math.ceil(v / step)) + 1 for v in tris.reshape(-1, 3).max(axis=0))
    delta = np.zeros((nx, ny, nz + 1), dtype=np.int16)
    off = np.array([0.5 + 1.7e-4, 0.5 + 2.3e-4]) * step      # evita caer justo en una arista
    for a, b, c in tris:
        det = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
        if abs(det) < 1e-12:
            continue
        lo = np.floor((np.minimum(np.minimum(a, b), c)[:2] - off) / step).astype(int)
        hi = np.ceil((np.maximum(np.maximum(a, b), c)[:2] - off) / step).astype(int)
        i = np.arange(max(0, lo[0]), min(nx - 1, hi[0]) + 1)
        j = np.arange(max(0, lo[1]), min(ny - 1, hi[1]) + 1)
        x, y = np.meshgrid(i * step + off[0], j * step + off[1], indexing="ij")
        u = ((x - a[0]) * (c[1] - a[1]) - (y - a[1]) * (c[0] - a[0])) / det
        v = ((b[0] - a[0]) * (y - a[1]) - (b[1] - a[1]) * (x - a[0])) / det
        hit = (u >= 0) & (v >= 0) & (u + v <= 1)
        if not hit.any():
            continue
        z = a[2] + u * (b[2] - a[2]) + v * (c[2] - a[2])
        k = np.clip(np.ceil(z / step - 0.5), 0, nz).astype(int)
        ii, jj = np.nonzero(hit)
        np.add.at(delta, (i[ii], j[jj], k[ii, jj]), -1 if det > 0 else 1)   # entra por abajo, sale por arriba
    return np.cumsum(delta, axis=2)[:, :, :nz] > 0


def _erode(a: np.ndarray, shifts) -> np.ndarray:
    """Vóxeles que siguen dentro al mover la pieza cada uno de los desplazamientos."""
    pad = max(max(abs(v) for v in s) for s in shifts)
    p = np.pad(a, pad)
    out = p.copy()
    for s in shifts:
        out &= np.roll(p, s, axis=(0, 1, 2))
    return out[pad:-pad, pad:-pad, pad:-pad]


def grams(mesh, density: float, infill: float = 0.15, step: float = 0.15) -> tuple[float, float]:
    """(gramos estimados, gramos si fuera maciza)."""
    inside = voxelize(mesh, step)
    r, h = PERIMETERS_MM / step, max(1, round(SKIN_MM / step))
    disc = {(round(q * r * math.cos(t)), round(q * r * math.sin(t)), 0)
            for q in (0.5, 1.0) for t in np.linspace(0, 2 * math.pi, 16, endpoint=False)}
    skin = {(0, 0, s * round(h * q)) for q in (0.5, 1.0) for s in (1, -1)}
    core = _erode(inside, sorted(disc | skin))
    solid, full = int(inside.sum()) - int(core.sum()), int(inside.sum())
    g = step ** 3 / 1000 * density
    return (solid + infill * int(core.sum())) * g * WASTE, full * g


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--infill", type=float, default=15.0, help="relleno en %%")
    ap.add_argument("--voxel", type=float, default=0.15, help="tamaño del vóxel en mm")
    ap.add_argument("stl", nargs="*", type=Path, help="archivos STL (sin ninguno, los módulos de rkbx_lights.stl)")
    a = ap.parse_args(argv)
    for f in a.stl:
        est, full = grams(StlMesh(f), DENSITY["diffuser" if "difusor" in f.name else "body"], a.infill / 100, a.voxel)
        print(f"{f.stem:22s} {est:6.1f} g   (maciza {full:6.1f} g)")
    if a.stl:
        return
    from rkbx_lights.stl import module_parts
    for p in module_parts():
        kind = "diffuser" if "difusor" in p.name else "body"
        est, full = grams(p.mesh, DENSITY[kind], a.infill / 100, a.voxel)
        print(f"{p.name:22s} {est:6.1f} g   (maciza {full:6.1f} g)")


if __name__ == "__main__":
    main()
