"""Las manos del DJ en cada compás, la cámara y la proyección, comunes al render y al montaje."""
import json, math
from pathlib import Path
import numpy as np
from gear import CDJ, EYE, MIX, POS, TABLE
from mix import BAR, BARS, BPM, FPS, control

HERE = Path(__file__).resolve().parent; W, H = EYE["size"]; N = round(BARS * BAR * FPS); O = np.array(EYE["from"]); F = H / 2 / math.tan(math.radians(EYE["fov"] / 2))
ss = lambda u: (lambda v: v * v * (3 - 2 * v))(min(1., max(0., u)))


def basis(pitch, yaw=0.):
    p, y = math.radians(pitch), math.radians(yaw); f = np.array([math.sin(y) * math.cos(p), math.cos(y) * math.cos(p), math.sin(p)]); r = np.array([math.cos(y), -math.sin(y), 0]); return r, np.cross(r, f), f


def project(P):                                          # mundo → píxel de la imagen grande
    r, u, f = basis(EYE["pitch"]); d = np.asarray(P, float) - O; z = d @ f; return np.stack([W / 2 + F * (d @ r) / z, H / 2 - F * (d @ u) / z], -1)


T = TABLE + MIX["h"]; Tc = TABLE + CDJ["h"]; mx = lambda c: MIX["ch"][c]
fad = lambda c: lambda b: (mx(c), POS["mix"][1] + MIX["fader"]["y"] + (float(control(f"f{c + 1}", b)) - .5) * MIX["fader"]["len"], T + .009)
low = lambda c: lambda b: (mx(c), POS["mix"][1] + MIX["knobs"]["low"], T + .008)
sel = lambda b: (POS["cdj2"][0] + CDJ["sel"][0], POS["cdj2"][1] + CDJ["sel"][1], Tc + .008 - .003 * ss((b - 1.42) / .04) * ss((1.56 - b) / .04))
play = lambda b: (POS["cdj2"][0] + CDJ["play"][0] - .009, POS["cdj2"][1] + CDJ["play"][1], Tc + .014 - .011 * ss((b - 3.92) / .07) * ss((4.16 - b) / .08))
rest = lambda s: lambda b: (s * .30, 1.0, 1.60)
# (llega, se va, dónde)
KEYS = {1: [(-1, .75, rest(1)), (1.15, 1.6, sel), (2.1, 3.35, rest(1)), (3.85, 4.2, play), (4.5, 6.75, fad(1)), (7.15, 8.2, low(1)), (8.75, 99, rest(1))],
        -1: [(-1, 6.6, rest(-1)), (7.15, 8.2, low(0)), (8.7, 11.35, fad(0)), (11.95, 99, rest(-1))]}


def hands(bar):
    out = []
    for s, K in KEYS.items():
        for i, (a, b, f) in enumerate(K):
            if a <= bar <= b: p = np.array(f(bar)); break
            if b < bar < K[i + 1][0]: u = (bar - b) / (K[i + 1][0] - b); q, r = np.array(f(bar)), np.array(K[i + 1][2](bar)); p = q + (r - q) * ss(u); p[2] += .05 * math.sin(math.pi * u) * min(1, np.linalg.norm(r - q) / .15); break
        if p[1] < 1.02: continue
        tw = (float(control("l1" if s < 0 else "l2", bar)) - (.5 if s < 0 else 0)) * -1.3 * ss((bar - 7) / .3) * ss((8.8 - bar) / .5)
        out.append({"kind": "pinch", "side": s, "to": [round(float(v), 5) for v in p], "rot": round(tw + (.0 if s > 0 else 0), 4), "e": [s * .29, .80, 1.53]})
    return out


def state(bar): return {"fader": [round(float(control(k, bar)), 4) for k in ("f1", "f2")], "low": [round(float(control(k, bar)), 4) for k in ("l1", "l2")]}


POSES = [0., 7.0, 8.4, 12.]                               # compases en los que la mesa está quieta entre un gesto y otro
def pose(bar): return 0 if bar < 4.6 else 1 if bar < 7.55 else 2 if bar < 8.9 else 3


def rect(P, pad):
    q = project(P); a, b = q.min(0) - pad, q.max(0) + pad; x0, y0 = max(0, int(a[0])), max(0, int(a[1])); return [x0, y0, min(W, int(b[0])) - x0, min(H, int(b[1])) - y0]


face = lambda k, w, d, z: [(POS[k][0] + i * w / 2, POS[k][1] + j * d / 2, z) for i in (-1, 1) for j in (-1, 1)]
MIXR = rect(face("mix", MIX["w"], MIX["d"], T) + face("mix", MIX["w"], MIX["d"], T + .02), 8)


def hand_rect(bar):                                       # lo que tapan las manos y la zona de los mandos
    P = [tuple(np.array(h["to"]) + [i * .09, j * .1, k]) for h in hands(bar) for i in (-1, 1) for j in (-1, 1) for k in (-.01, .08)]
    for h in hands(bar): t, e = np.array(h["to"]), np.array(h["e"]); P += [tuple(t + (e - t) * u + [i * .08, 0, k]) for u in (.3, .55, .75) for i in (-1, 1) for k in (.0, .10)]
    if 4.6 <= bar <= 11.3: P += face("mix", MIX["w"] * .9, MIX["d"] * .9, T)
    x, y, w, h = rect(P, 26); return [x, y, w, min(h, 1500 - y)]


HANDF = [f for f in range(N) if hands(f / FPS / BAR)]
if __name__ == "__main__":
    a = [hand_rect(f / FPS / BAR) for f in HANDF]; print(N, "fotogramas;", len(HANDF), "con manos;", round(sum(r[2] * r[3] for r in a) / len(a) / 1e6, 2), "Mpx de media; mesa", MIXR)
