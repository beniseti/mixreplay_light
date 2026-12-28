"""La mezcla de los reels de MixReplay, 1/2: música propia, mezclada dos veces y analizada por la app.

  python marketing/mixreplay/src/demo_mix.py      → build/sesiones (dos sesiones que abre la página de revisión)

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
          "b": dict(title="Afterglow", key="12A", at=4, root=46.25, seed=21, form=[("Verse", 8), ("Chorus", 16), ("Outro", 8)])}
FADERS = {"f1": [(0, 1), (14, 1), (16.5, 0)], "f2": [(0, 0), (6, 0), (8, 1)]}
TAKES = {"clash": {**FADERS, "l1": [(0, .5)], "l2": [(0, .5)], "h2": [(0, .5)]},
         "clean": {**FADERS, "l1": [(0, .5), (11.9, .5), (12.08, 0)], "l2": [(0, 0), (11.9, 0), (12.08, .5)], "h2": [(0, .3), (9, .3), (11.5, .5)]}}
STEMS = {"clash": ("20270101-190000", "Take 1"), "clean": ("20270101-200000", "Take 2")}


def control(take, name, bar):
    pts = TAKES[take].get(name, [(0, .5)])
    return np.interp(bar, [p[0] for p in pts], [p[1] for p in pts])


def main():
    shutil.rmtree(OUT, ignore_errors=True)
    OUT.mkdir(parents=True)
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

    N = int(BARS * BAR * SR)
    bar = np.arange(N) / SR / BAR
    lo, hi = (butter(2, f, b, fs=SR, output="sos") for f, b in ((180, "low"), (2500, "high")))
    parts = {}
    for k, t in TRACKS.items():
        x = np.zeros((N, 2), np.float32)
        s = int(round(-t["at"] * BAR * SR))
        i0, src = max(0, -s), audio[k][max(0, s):]
        m = min(N - i0, len(src))
        x[i0:i0 + m] = src[:m]
        low, high = sosfiltfilt(lo, x, axis=0), sosfiltfilt(hi, x, axis=0)
        parts[k] = (low, x - low - high, high)

    for take, (stamp, name) in STEMS.items():
        stem = f"session-{stamp}"
        t0 = datetime.strptime(stamp, "%Y%m%d-%H%M%S")
        mix = np.zeros((N, 2), np.float32)
        for k, d in (("a", 1), ("b", 2)):
            low, mid, high = parts[k]
            y = low * 2 * control(take, f"l{d}", bar)[:, None] + mid + high * 2 * control(take, f"h{d}", bar)[:, None]
            mix += (y * control(take, f"f{d}", bar)[:, None] ** 1.5).astype(np.float32)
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
        with mock.patch.object(rec, "datetime", wraps=datetime) as dt, mock.patch.object(rec, "_track_waves", lambda _: waves), \
                mock.patch.object(r, "_reserve_stem", lambda _: stem):
            dt.now.return_value = t0
            r.start(None)
            for i in range(int(BARS * BAR / .02)):
                s = i * .02
                b = s / BAR
                decks = tuple(DeckState(d, k, k, BPM, s - TRACKS[k]["at"] * BAR if s >= TRACKS[k]["at"] * BAR else 0.0, None, float(control(take, f"f{d}", b)),
                                        float(control(take, f"l{d}", b)), .5, float(control(take, f"h{d}", b)),
                                        playing=b >= TRACKS[k]["at"]) for d, k in ((1, "a"), (2, "b")))
                snap = LiveSnapshot(s, t0 + timedelta(seconds=s), decks)
                r.sample(snap)
                ev = pipe.process(snap)
                if ev:
                    r.handle(ev)
            dt.now.return_value = t0 + timedelta(seconds=BARS * BAR)
            path = r.stop(pipe.flush(), audio=dict(file=f"{stem}.flac", started_at=t0.isoformat(timespec="milliseconds"), duration_s=BARS * BAR, sample_rate=SR,
                                                   channels=2, format="flac", device=None, peaks_file=f"{stem}.peaks", peaks_per_s=20, error=None))
        d = json.loads(path.read_text(encoding="utf-8"))
        d["name"] = name
        path.write_text(json.dumps(d), encoding="utf-8")
        print(take, "transiciones", [(x["start"][-9:], round(x["duration_s"], 1)) for x in d["transitions"]],
              "graves", [(x["at"][-9:], x["on_bar"], x["on_phrase"]) for x in d["bass_swaps"]], "cortes", len(d["fader_cuts"]), "loops", len(d["loops"]), "pico", round(float(np.abs(mix).max()), 2))


if __name__ == "__main__":
    main()
