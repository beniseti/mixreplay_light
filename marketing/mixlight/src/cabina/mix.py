"""Vídeo de la cabina, 1/4: la mezcla. Dos temas propios, un DJ que los mezcla y lo que manda Mixlight.

  python marketing/mixlight/src/cabina/mix.py      → build/mix.wav y build/mix.json

La música sale de make_tracks.py (sin derechos de nadie). Los faders y los graves de `CONTROLS` pasan por
`LightsEngine`, el motor de verdad de Mixlight, y `mix.json` guarda los comandos que habría mandado a las luces.
"""
import json, sys, wave
from datetime import datetime
from pathlib import Path
import numpy as np
from scipy.signal import butter, sosfiltfilt

HERE = Path(__file__).resolve().parent; ROOT = HERE.parents[3]; BUILD = HERE / "build"
sys.path[:0] = [str(HERE.parent), str(ROOT / "src")]
import make_tracks as mt
from rkbx_lights.analysis import Phrase, analyze_audio
from rkbx_lights.config import LightsConfig
from rkbx_lights.engine import LightsEngine
from rkbx_lights.palette import palette_for
from rkbx_lights.show import generate_show
from rkbx_practice.config import DetectionConfig, MixerConfig
from rkbx_practice.library.anlz import BeatGrid
from rkbx_practice.state import DeckState, LiveSnapshot

BPM, FPS = 150.0, 30; BEAT = 60 / BPM; BAR = 4 * BEAT; BARS = 44; SR = mt.SR           # 12 fotogramas por beat, justos
# «at» = compás del vídeo en el que cae el principio del tema
TRACKS = {"a": {"name": "Night Shift", "key": "1A", "at": -20, "root": 41.2, "form": [("Verse", 8), ("Chorus", 16), ("Outro", 8)]},
          "b": {"name": "Afterglow", "key": "8A", "at": 4, "root": 46.25, "form": [("Verse", 8), ("Down", 4), ("Up", 4), ("Chorus", 8), ("Down", 4), ("Up", 4), ("Chorus", 9)]}}
# Lo que hace el DJ: (compás, valor), unidos con una curva suave
CONTROLS = {"f1": [(8.9, 1), (11.2, 0)], "f2": [(4.6, 0), (6.6, 1)], "l1": [(7.9, .5), (8.05, 0)], "l2": [(7.9, 0), (8.05, .5)]}
CONTROLS["l1"] = [(7.55, .5), (8.05, 0)]; CONTROLS["l2"] = [(7.55, 0), (8.05, .5)]
LOAD, PLAY = 1.5, 4.0                                                                    # el tema 2 se carga y arranca
# A 30 fotogramas por segundo, 16 destellos salen a saltos: 7,5 son dos fotogramas con luz y dos sin ella. Los riffs seguidos, sin
# destellos en cada nota: los parpadeos rápidos, solo en el strobe y los redobles, que duran segundo y pico.
STROBE_HZ = 7.5
RULES = {f"style_{k}": {"fx": None, "params": {}} for k in ("riff", "offbeat")}


def control(name, bar):
    k = CONTROLS[name]; (a, va), (b, vb) = k[0], k[1]; u = np.clip((np.asarray(bar, float) - a) / (b - a), 0, 1); return va + (vb - va) * u * u * (3 - 2 * u)


def spice(k, x):
    """Lo que le pasa al tema 2 en su segunda parte: golpes sueltos, dos huecos (uno con redoble) y una melodía. Beats desde su principio."""
    if k != "b": return x
    x = x.copy(); rng = np.random.default_rng(5); n = lambda b: int(round(b * BEAT * SR)); root = TRACKS["b"]["root"]; mt.rng = rng
    def fade(a, b, g, tail=.05): u = np.arange(len(x)) / SR / BEAT; e = np.interp(u, [a - .02, a + tail, b - .02, b], [1, g, g, 1]).astype(np.float32); x[:] = x * e[:, None]
    def put(b, y, g): i = n(b); m = min(len(y), len(x) - i); x[i:i + m] += (y[:m] * g).astype(np.float32).reshape(m, -1)
    def stab(secs=.5):
        m = int(secs * SR); t = np.arange(m) / SR; c = sum(mt.saw(root * 8 * 2 ** (q / 12), m, d) for q in (0, 3, 7, 12) for d in (-.005, .004)); y = mt.filt(c, "bandpass", [250, 6500]) * np.exp(-t * 13); y[:len(CL)] += CL * 1.6; return y / np.abs(y).max()
    def pluck(f):
        m = int(BEAT * .9 * SR); t = np.arange(m) / SR; return mt.filt(mt.saw(f, m) + mt.saw(f * 1.005, m), "lowpass", 3600) * np.exp(-t * 7) * np.minimum(1, t * 300)
    CL = mt.clap(); fade(32, 48, .8, .4)
    for b in HITS: put(b + .04, stab(), .8)
    fade(78, 80, 0.); fade(96, 112, .3, .4)
    for i, q in enumerate(MELODY): put(96 + i * .5, pluck(root * 8 * 2 ** (q / 12)), .30 * (.55 + .45 * np.sin(np.pi * (i % 8) / 7))) if q is not None else 0
    fade(136.98, 140, .02)
    for b in ROLL: put(b + .04, CL, .62 + .1 * (b - 137))
    fade(150, 152, 0.)
    return np.tanh(x * 1.05)


HITS = (40, 42, 44, 46); ROLL = tuple(137 + i / 4 for i in range(12))
MELODY = [0, 7, 12, 15, 19, None, None, None, -4, 3, 8, 12, 15, None, None, None, -2, 5, 10, 14, 17, None, None, None, 3, 8, 12, 15, 17, 15, 12, 8]


def main():
    BUILD.mkdir(exist_ok=True); mt.BUILD = BUILD; mt.lights = lambda *a: None; info, audio = {}, {}
    for k, t in TRACKS.items():
        w = BUILD / f"{k}.wav"
        if not w.exists(): mt.rng = np.random.default_rng(7 if k == "a" else 21); mt.make(k, {"bpm": BPM, "key": t["key"], "mode": "energia", "root": t["root"], "form": t["form"]}); fresh = True
        else: fresh = False
        with wave.open(str(w)) as f: audio[k] = np.frombuffer(f.readframes(f.getnframes()), "<i2").reshape(-1, 2).astype(np.float32) / 32768
        if fresh and k == "b":
            audio[k] = spice(k, audio[k])
            with wave.open(str(w), "wb") as f: f.setnchannels(2); f.setsampwidth(2); f.setframerate(SR); f.writeframes((audio[k] * 32000).astype("<i2").tobytes())
        n = sum(b for _, b in t["form"]) * 4; grid = BeatGrid([i * BEAT for i in range(n)], [i % 4 + 1 for i in range(n)], []); ph, at = [], 1
        for lab, b in t["form"]: ph.append(Phrase(at, lab)); at += b * 4
        a = analyze_audio(str(w), BPM, grid, ph); pal = palette_for(t["key"])
        info[k] = {"grid": grid, "analysis": a, "palette": pal, "show": generate_show(k, t["name"], a, RULES, pal)}
        print(t["name"], [(s.start, s.end, s.role) for s in a.sections])
    # el motor, leyendo los decks cada 20 ms como con el programa de DJ abierto
    out, now = [], [0.0]; send = lambda c: out.append((now[0], c)); later = lambda d, fn: out.append((now[0] + d, fn.__defaults__[0]))
    eng = LightsEngine(LightsConfig(enabled=True), MixerConfig(), DetectionConfig(), lambda i: info[i]["show"] if i else None, lambda p: info[p]["grid"] if p else None, send, lambda i: BPM, lambda i: info[i]["palette"] if i else None, later)
    lead = []
    for i in range(int(BARS * BAR / .02) + 1):
        t = now[0] = i * .02; bar = t / BAR; pa = t - TRACKS["a"]["at"] * BAR; pb = max(0.0, t - PLAY * BAR); on = bar >= LOAD
        d1 = DeckState(1, "a", "a", BPM, pa, None, float(control("f1", bar)), float(control("l1", bar)), .5, .5, playing=True)
        d2 = DeckState(2, "b" if on else None, "b" if on else None, BPM if on else None, pb if on else None, None, float(control("f2", bar)), float(control("l2", bar)), .5, .5, playing=bar >= PLAY)
        eng.update(LiveSnapshot(t, datetime.now(), (d1, d2)))
        if not lead or lead[-1][1] != eng.lead_deck: lead.append((round(bar, 3), eng.lead_deck))
    for i, (t, c) in enumerate(out):                      # las manos se dibujaron con este azul: el del motor sale un 8 % más oscuro con el tema largo
        if 7.7 * BAR < t < 11.9 * BAR and c.params.get("color"): c.params.update(color="#006dd9", color2="#1316b8")
    print("manda:", lead); cmds = [{"t": round(t, 4), **({"n": c.n} if c.n else {}), "fx": c.fx, **c.params, **({"hz": STROBE_HZ} if c.fx == "strobe" else {})} for t, c in sorted(out, key=lambda q: q[0])]
    for c in cmds:
        if c["fx"] != "sync": print(f"  {c['t'] / BAR:6.2f}", {k: (v if len(str(v)) < 30 else "…") for k, v in c.items() if k not in "tn"})
    # el sonido de la mezcla
    N = int(BARS * BAR * SR); mix = np.zeros((N, 2), np.float32); bar = np.arange(N) / SR / BAR; lp = butter(2, 170 / (SR / 2), "low", output="sos")
    for k, f, l in (("a", "f1", "l1"), ("b", "f2", "l2")):
        x = np.zeros((N, 2), np.float32); s = int(round(-TRACKS[k]["at"] * BAR * SR)); src = audio[k]; i0 = max(0, -s); m = min(N - i0, len(src) - max(0, s)); x[i0:i0 + m] = src[max(0, s):max(0, s) + m]
        low = sosfiltfilt(lp, x, axis=0); mix += ((x - low) + low * (control(l, bar) * 2)[:, None]) * (control(f, bar) ** 1.5)[:, None]
    p = np.abs(mix).max(1); g = np.minimum(1, 1.0 / np.maximum(p, 1e-6)); mix = np.tanh(mix * .8); fo = int(1.5 * SR); mix[-fo:] *= np.linspace(1, 0, fo)[:, None] ** 1.5; mix[:200] *= np.linspace(0, 1, 200)[:, None]
    with wave.open(str(BUILD / "mix.wav"), "wb") as w: w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR); w.writeframes((np.clip(mix, -1, 1) * 30000).astype("<i2").tobytes())
    J = {"bpm": BPM, "bars": BARS, "lead": lead, "cmds": cmds, "tracks": {}}
    for k, t in TRACKS.items():
        a = info[k]["analysis"]; x = audio[k].mean(1); h = SR // 150; n = len(x) // h                                       # onda de 3 bandas, 150 columnas/s
        bands = [np.abs(sosfiltfilt(butter(2, f, b, fs=SR, output="sos"), x))[:n * h].reshape(n, h).max(1) for f, b in ((200, "low"), ((200, 2500), "band"), (2500, "high"))]
        J["tracks"][k] = {**{q: t[q] for q in ("name", "key", "at")}, "palette": info[k]["palette"], "beats": len(a.grid.times), "sections": [[s.start, s.end, s.role] for s in a.sections], "wave": [np.round(b / np.percentile(b, 99.5) * 99).clip(0, 99).astype(int).tolist() for b in bands]}
    (BUILD / "mix.json").write_text(json.dumps(J), encoding="utf-8")


if __name__ == "__main__": main()
