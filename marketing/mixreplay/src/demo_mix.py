"""La mezcla de los reels de MixReplay, 1/2: música propia, mezclada dos veces y analizada por la app.

  python marketing/mixreplay/src/demo_mix.py [toma …]  → build/sesiones (dos sesiones que abre la página de revisión)

Los dos temas salen de marketing/mixlight/src/make_tracks.py (sin derechos de nadie). Los faders y los EQ están escritos aquí
(`TAKES`); las marcas que se ven en el vídeo, no: salen de los detectores de verdad (`LivePipeline`, `SessionRecorder`).
Toma 1: los graves de los dos temas a la vez. Toma 2: la misma mezcla con el cambio de graves en el compás.
"""
import json
import shutil
import subprocess
import sys
import wave
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

import numpy as np
from scipy.signal import butter, sosfiltfilt

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
BUILD = HERE / "build"
OUT = BUILD / "sesiones"
sys.path[:0] = [str(ROOT / "marketing/mixlight/src"), str(ROOT / "src")]
import make_tracks as mt  # noqa: E402
from rkbx_practice.config import AppConfig  # noqa: E402
from rkbx_practice.history import recorder as rec  # noqa: E402
from rkbx_practice.library.anlz import BeatGrid  # noqa: E402
from rkbx_practice.library.audio_analysis import band_columns  # noqa: E402
from rkbx_practice.library.memory_library import InMemoryLibrary  # noqa: E402
from rkbx_practice.library.models import Track  # noqa: E402
from rkbx_practice.library.waveform import encode  # noqa: E402
from rkbx_practice.live.pipeline import LivePipeline  # noqa: E402
from rkbx_practice.state import DeckState, LiveSnapshot  # noqa: E402

SR, BPM = mt.SR, 150.0
BEAT = 60 / BPM
BAR = 4 * BEAT
BARS = 22
# «at»: compás de la grabación en el que empieza el tema
TRACKS = {"a": dict(title="Night Shift", key="1A", at=-12, root=41.2, seed=7, form=[("Verse", 8), ("Chorus", 16), ("Outro", 8)]),
          "b": dict(title="Afterglow", key="12A", at=4, root=46.25, seed=21, form=[("Verse", 8), ("Chorus", 16), ("Outro", 8)]),
          # los de la tonalidad: la etiqueta es la nota de verdad (mi, fa y la menor)
          "em": dict(title="Cold Signal", key="9A", at=-12, root=41.2, seed=11, form=[("Verse", 8), ("Chorus", 16), ("Outro", 8)]),
          "fm": dict(title="Paper Moon", key="4A", at=4, root=43.65, seed=5, form=[("Down", 8), ("Chorus", 16), ("Outro", 8)]),
          "am": dict(title="Slow Tide", key="8A", at=4, root=55.0, seed=5, form=[("Down", 8), ("Chorus", 16), ("Outro", 8)]),
          # los otros cuatro de la sesión larga
          "s1": dict(title="Platform 9", key="9A", root=41.2, seed=3, form=[("Verse", 8), ("Chorus", 16), ("Outro", 8)]),
          "s2": dict(title="Red Lines", key="10A", root=61.74, seed=13, form=[("Verse", 8), ("Chorus", 16), ("Outro", 8)]),
          "s3": dict(title="Glasshouse", key="9A", root=41.2, seed=29, form=[("Down", 8), ("Chorus", 16), ("Outro", 8)]),
          "s4": dict(title="Last Bus Home", key="8A", root=55.0, seed=31, form=[("Verse", 8), ("Chorus", 16), ("Outro", 8)])}
FADERS = {"f1": [(0, 1), (14, 1), (16.5, 0)], "f2": [(0, 0), (6, 0), (8, 1)]}
TAKES = {"clash": {**FADERS, "l1": [(0, .5)], "l2": [(0, .5)], "h2": [(0, .5)]},
         "clean": {**FADERS, "l1": [(0, .5), (11.9, .5), (12.08, 0)], "l2": [(0, 0), (11.9, 0), (12.08, .5)], "h2": [(0, .3), (9, .3), (11.5, .5)]}}


def cuts(late_ms):
    """Cortes de fader en los tiempos 2, 3 y 4 de los compases 8 a 10, a tiempo o tarde."""
    pts = [(0, 1)]
    for b in (bar * 4 + k for bar in (8, 9, 10) for k in (1, 2, 3)):
        b += late_ms / 1000 / BEAT
        pts += [((b - .03) / 4, 1), (b / 4, 0), ((b + .42) / 4, 0), ((b + .47) / 4, 1)]
    return {"f1": pts, "f2": [(0, 0)], "l1": [(0, .5)], "l2": [(0, .5)]}


KEYS = {**FADERS, "l1": TAKES["clean"]["l1"], "l2": TAKES["clean"]["l2"]}
TAKES |= {"late": {**TAKES["clean"], "l1": [(0, .5), (12.4, .5), (12.58, 0)], "l2": [(0, 0), (12.4, 0), (12.58, .5)]},      # dos tiempos tarde
          "blend": {"f1": [(0, 1), (11, 1), (16, 0)], "f2": [(0, 0), (5, 0), (11, 1)], "l1": [(0, .5), (10, .5), (14, 0)], "l2": [(0, 0), (10, 0), (14, .5)],
                    "h2": [(0, .2), (5, .2), (11, .5)]},
          "hardcut": {"f1": [(0, 1), (11.97, 1), (12, 0)], "f2": [(0, 0), (11.97, 0), (12, 1)]},
          "swap": {**TAKES["clean"], "f1": [(0, 1), (13, 1), (14, 0)], "f2": [(0, 0), (9, 0), (10, 1)]},
          "badkey": KEYS, "goodkey": KEYS, "cuts_late": cuts(110), "cuts_on": cuts(0),
          "forgot": {**TAKES["clean"], "f1": [(0, 1), (13, 1), (14, .4)]}}
DECKS = {"badkey": ("em", "fm"), "goodkey": ("em", "am")}      # los demás, a y b
# la sesión larga (la del resumen): un tema cada 16 compases, alternando deck, con el bass swap en el drop del que entra
SET = [(k, i % 2 + 1, i * 16) for i, k in enumerate(("em", "am", "s1", "s2", "s3", "s4"))]
SET_BARS = 16 * 5 + 30


def _set():
    out = {n: [(0, 0)] for n in ("f1", "f2", "l1", "l2")}
    for i, (_, d, at) in enumerate(SET):
        last = i == len(SET) - 1
        out[f"f{d}"] += [(at + 2, 1)] if not i else [(at + 2, 0), (at + 4, 1)]
        out[f"l{d}"] += [(at + 1, .5)] if not i else [(at + 7.9, 0), (at + 8.08, .5)]
        out[f"f{d}"] += [] if last else [(at + 26, 1), (at + 28.5, 0)]
        out[f"l{d}"] += [] if last else [(at + 23.9, .5), (at + 24.08, 0)]
    out["f1"][0], out["l1"][0] = (0, 1), (0, .5)
    return out


TAKES["set"] = _set()


def plan(take):
    """Qué tema va en cada deck y desde qué compás."""
    return SET if take == "set" else [(k, d, TRACKS[k]["at"]) for k, d in zip(DECKS.get(take, ("a", "b")), (1, 2))]


STEMS = {"clash": ("20270101-190000", "Take 1"), "clean": ("20270101-200000", "Take 2"), "late": ("20270101-201000", "Take 3"), "blend": ("20270101-202000", "Take 4"),
         "hardcut": ("20270101-203000", "Take 5"), "badkey": ("20270101-204000", "Take 6"), "goodkey": ("20270101-205000", "Take 7"),
         "cuts_late": ("20270101-210000", "Take 8"), "cuts_on": ("20270101-211000", "Take 9"), "forgot": ("20270101-212000", "Take 10"),
         "swap": ("20270101-213000", "Take 11"), "set": ("20270101-220000", "Friday set")}


def control(take, name, bar):
    pts = TAKES[take].get(name, [(0, .5)])
    return np.interp(bar, [p[0] for p in pts], [p[1] for p in pts])


def main():
    pick = sys.argv[1:]                           # solo esas tomas, sin borrar las demás
    if not pick:
        shutil.rmtree(OUT, ignore_errors=True)
    OUT.mkdir(parents=True, exist_ok=True)
    mt.BUILD, mt.lights = BUILD, lambda *a: None
    audio, waves, grids = {}, {}, {}
    for k, t in TRACKS.items():
        f = BUILD / f"{k}.wav"
        if not f.exists():
            mt.rng = np.random.default_rng(t["seed"])
            mt.make(k, dict(bpm=BPM, key=t["key"], mode="energia", root=t["root"], form=t["form"]))
        with wave.open(str(f)) as w:
            audio[k] = np.frombuffer(w.readframes(w.getnframes()), "<i2").reshape(-1, 2).astype(np.float32) / 32768
        cols = band_columns(audio[k].mean(1), SR)
        waves[k] = encode({b: bytes(int(min(1, v) * 255) for v in cols[b]) for b in ("low", "mid", "high")}, 50, "audio")
        n = sum(b for _, b in t["form"]) * 4
        ph, at = [], 1
        for _, b in t["form"]:
            ph.append(at)
            at += b * 4
        grids[k] = BeatGrid([i * BEAT for i in range(n)], [i % 4 + 1 for i in range(n)], ph)
    lib = InMemoryLibrary([Track.build(id=k, title=t["title"], bpm=BPM, key=t["key"], duration_s=len(audio[k]) / SR) for k, t in TRACKS.items()], [], {})

    lo, hi = (butter(2, f, b, fs=SR, output="sos") for f, b in ((180, "low"), (2500, "high")))
    parts = {}
    for k in {k for t in STEMS if not pick or t in pick for k, _, _ in plan(t)}:
        x = audio[k]
        low, high = sosfiltfilt(lo, x, axis=0), sosfiltfilt(hi, x, axis=0)
        parts[k] = (low, x - low - high, high)

    for take, (stamp, name) in STEMS.items():
        if pick and take not in pick:
            continue
        stem = f"session-{stamp}"
        t0 = datetime.strptime(stamp, "%Y%m%d-%H%M%S")
        bars = SET_BARS if take == "set" else BARS
        N = int(bars * BAR * SR)
        mix = np.zeros((N, 2), np.float32)
        decks_ = plan(take)
        for k, d, at in decks_:
            i0, j0 = max(0, int(round(at * BAR * SR))), max(0, int(round(-at * BAR * SR)))
            m = min(N - i0, len(audio[k]) - j0)
            bar = (i0 + np.arange(m)) / SR / BAR
            low, mid, high = (p[j0:j0 + m] for p in parts[k])
            y = low * 2 * control(take, f"l{d}", bar)[:, None] + mid + high * 2 * control(take, f"h{d}", bar)[:, None]
            mix[i0:i0 + m] += (y * control(take, f"f{d}", bar)[:, None] ** 1.5).astype(np.float32)
        mix = np.tanh(mix * .8)
        with wave.open(str(BUILD / f"{take}.wav"), "wb") as w:
            w.setnchannels(2), w.setsampwidth(2), w.setframerate(SR)
            w.writeframes((mix * 30000).astype("<i2").tobytes())
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(BUILD / f"{take}.wav"), str(OUT / f"{stem}.flac")], check=True)
        peaks = np.abs(mix).max(1)[:N // (SR // 20) * (SR // 20)].reshape(-1, SR // 20).max(1)
        (OUT / f"{stem}.peaks").write_bytes(bytes((peaks * 255).astype(int).tolist()))

        cfg = AppConfig()
        pipe = LivePipeline(cfg, grids=lambda p: grids.get(p))
        r = rec.SessionRecorder(OUT, lib, cfg.session, 2)
        with mock.patch.object(rec, "datetime", wraps=datetime) as dt, mock.patch.object(rec, "_track_waves", lambda _, w={k: waves[k] for k, _, _ in decks_}: w), \
                mock.patch.object(r, "_reserve_stem", lambda _: stem):
            dt.now.return_value = t0
            r.start(None)
            for i in range(int(bars * BAR / .02)):
                s = i * .02
                b = s / BAR
                # el que toca en cada deck: el último cargado (el siguiente se carga con el fader ya cerrado)
                now = {d: next(((k, at) for k, dd, at in reversed(decks_) if dd == d and at <= b + 2), next((k, at) for k, dd, at in decks_ if dd == d)) for d in (1, 2)}
                decks = tuple(DeckState(d, k, k, BPM, max(0.0, s - at * BAR), None, float(control(take, f"f{d}", b)),
                                        float(control(take, f"l{d}", b)), .5, float(control(take, f"h{d}", b)), playing=b >= at) for d, (k, at) in sorted(now.items()))
                snap = LiveSnapshot(s, t0 + timedelta(seconds=s), decks)
                r.sample(snap)
                ev = pipe.process(snap)
                if ev:
                    r.handle(ev)
            dt.now.return_value = t0 + timedelta(seconds=bars * BAR)
            path = r.stop(pipe.flush(), audio=dict(file=f"{stem}.flac", started_at=t0.isoformat(timespec="milliseconds"), duration_s=bars * BAR, sample_rate=SR,
                                                   channels=2, format="flac", device=None, peaks_file=f"{stem}.peaks", peaks_per_s=20, error=None))
        d = json.loads(path.read_text(encoding="utf-8"))
        d["name"] = name
        path.write_text(json.dumps(d), encoding="utf-8")
        print(take, "transiciones", [(x["start"][-9:], round(x["duration_s"], 1)) for x in d["transitions"]],
              "graves", [(x["at"][-9:], x["on_bar"], x["on_phrase"]) for x in d["bass_swaps"]], "cortes", [(c.get("error_ms", c.get("beat_offset_ms")), c["on_beat"]) for b in d["fader_cuts"] for c in b["cuts"]], "loops", len(d["loops"]), "pico", round(float(np.abs(mix).max()), 2))


if __name__ == "__main__":
    main()
