"""Las manos del DJ (build/hand_*.json): dedos y palma con distancias suavizadas, pasadas a malla. Metros.

El origen es lo que se toca; la mano llega desde −y (el DJ) y desde arriba. La izquierda es la derecha en espejo."""
import json
from pathlib import Path
import numpy as np
from scipy.ndimage import gaussian_filter

B = Path(__file__).resolve().parent / "build"
PINCH = {"thumb": [(-.0095, -.005, .004), (-.021, -.024, .026), (-.017, -.053, .042), (.004, -.088, .050)],
         "index": [(.0095, .001, .004), (.0165, .003, .028), (.022, -.014, .056), (.014, -.056, .069)],
         "middle": [(.022, -.006, .009), (.0305, -.007, .032), (.038, -.023, .056), (.034, -.062, .068)],
         "ring": [(.041, -.024, .015), (.048, -.024, .035), (.055, -.037, .053), (.052, -.070, .063)],
         "pinky": [(.060, -.043, .020), (.064, -.043, .036), (.068, -.054, .049), (.067, -.080, .055)], "wrist": (.034, -.142, .056)}
POINT = {"thumb": [(-.012, -.047, .018), (-.018, -.063, .031), (-.013, -.084, .043), (.006, -.112, .050)],
         "index": [(0, 0, .003), (.002, -.018, .021), (.005, -.040, .040), (.008, -.082, .061)],
         "middle": [(.017, -.050, .012), (.025, -.035, .024), (.028, -.045, .050), (.029, -.088, .062)],
         "ring": [(.036, -.058, .014), (.044, -.045, .025), (.047, -.055, .049), (.048, -.095, .058)],
         "pinky": [(.052, -.070, .016), (.060, -.059, .026), (.063, -.068, .045), (.064, -.103, .051)], "wrist": (.032, -.165, .050)}
RAD = {"thumb": (.0088, .0098, .0112, .015), "index": (.0070, .0077, .0088, .0105), "middle": (.0072, .0079, .0090, .0108), "ring": (.0068, .0075, .0085, .0102), "pinky": (.0060, .0066, .0075, .0092)}


def cone(P, a, b, ra, rb):
    a, b = np.array(a), np.array(b); d = b - a; t = np.clip(((P - a) @ d) / (d @ d), 0, 1); return np.linalg.norm(P - a - t[..., None] * d, axis=-1) - (ra + (rb - ra) * t)


def smin(a, b, k): h = np.clip(.5 + .5 * (b - a) / k, 0, 1); return b + (a - b) * h - k * h * (1 - h)


def hand(H, step=.002):
    lo, hi = np.array([-.045, -.215, -.008]), np.array([.095, .02, .10]); g = [np.arange(l, h, step) for l, h in zip(lo, hi)]; P = np.stack(np.meshgrid(*g, indexing="ij"), -1).astype(np.float32); w = np.array(H["wrist"]); d = None
    for f, r in RAD.items():
        q = H[f]; x = None
        for i in range(3): c = cone(P, q[i], q[i + 1], r[i], r[i + 1]); x = c if x is None else smin(x, c, .003)
        off = {"thumb": -.016, "index": -.013, "middle": -.003, "ring": .007, "pinky": .015}[f]; c = cone(P, q[3], w + [off, 0, 0], r[3] * 1.08, .0165); x = smin(x, c, .008); d = x if d is None else smin(d, x, .0075 if f != "index" else .006)
    for s in (-.011, .011): d = smin(d, cone(P, w + [s, 0, 0], w + [s * .9, -.03, -.002], .0165, .0185), .012)
    return d, lo, step


def mesh(d, lo, step):
    from skimage.measure import marching_cubes
    v, f, n, _ = marching_cubes(gaussian_filter(d, .6), 0, spacing=(step,) * 3); v = v + lo; tri = v[f]; m = n[f]; c = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]); out = np.einsum("ij,ij->i", c, m.mean(1)) < 0; tri[out] = tri[out][:, ::-1]; m[out] = m[out][:, ::-1]
    return tri, m


if __name__ == "__main__":
    for n, H in (("pinch", PINCH), ("point", POINT)):
        t, m = mesh(*hand(H)); print(n, len(t)); json.dump({"pos": np.round(t, 5).ravel().tolist(), "nor": np.round(m, 3).ravel().tolist(), "wrist": H["wrist"]}, open(B / f"hand_{n}.json", "w"))
