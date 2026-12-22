"""Música propia para los reels de Mixlight: dos temas hechos con código (sin derechos de nadie).

    python marketing\\mixlight\\src\\make_tracks.py      (numpy y scipy)

Escribe `build/<tema>.wav` y `build/<tema>.json` (rejilla, frases y las luces que genera Mixlight de
verdad: el mismo análisis y las mismas reglas que la app). Para usar otra música, ver README.md.
"""
from __future__ import annotations

import json
import sys
import wave
from pathlib import Path

import numpy as np
from scipy.signal import butter, fftconvolve, sosfilt

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
BUILD = HERE / "build"
SR = 44100
rng = np.random.default_rng(7)

# Frases como las que da Rekordbox: (nombre, compases)
TRACKS = {
    "warehouse": {"bpm": 145.0, "key": "7A", "mode": "energia", "root": 41.2,      # Mi
                  "form": [("Intro", 8), ("Verse", 16), ("Down", 8), ("Up", 8), ("Chorus", 16),
                           ("Down", 8), ("Up", 8), ("Chorus", 16), ("Outro", 8)]},
    "bedroom": {"bpm": 126.0, "key": "8A", "mode": "energia", "root": 49.0,        # Sol
                "form": [("Intro", 8), ("Verse", 16), ("Down", 8), ("Up", 8), ("Chorus", 16),
                         ("Down", 8), ("Up", 8), ("Chorus", 16), ("Outro", 8)]},
}


def filt(x, kind, f, order=2):
    return sosfilt(butter(order, np.asarray(f) / (SR / 2), kind, output="sos"), x)


def saw(f, n, detune=0.0):
    ph = np.cumsum(np.full(n, f * (1 + detune)) / SR) + rng.random()
    return 2 * (ph % 1) - 1


def kick(hard):
    n = int(0.42 * SR); t = np.arange(n) / SR
    f = 46 + 170 * np.exp(-t * 38) + 500 * np.exp(-t * 260)
    x = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * (6.5 if hard else 9))
    x = np.tanh(x * (4.2 if hard else 1.8))
    x[-400:] *= np.linspace(1, 0, 400)
    return x


def clap():
    n = int(0.22 * SR); t = np.arange(n) / SR
    env = sum(np.where(t >= d, np.exp(-(t - d) * 90), 0) for d in (0, 0.011, 0.022)) + 0.6 * np.exp(-t * 22)
    return filt(rng.standard_normal(n), "bandpass", [900, 5200]) * env * 0.5


def hat(length):
    n = int(length * SR); t = np.arange(n) / SR
    return filt(rng.standard_normal(n), "highpass", 7500, 4) * np.exp(-t * (5.0 / length)) * 0.55


def reverb(x, secs, lp):
    n = int(secs * SR); t = np.arange(n) / SR
    out = []
    for _ in range(2):
        ir = filt(rng.standard_normal(n) * np.exp(-t * 6.0 / secs), "lowpass", lp)
        out.append(fftconvolve(x, ir / np.sqrt(np.sum(ir ** 2)))[:len(x)])
    return np.stack(out)


def acid(freqs, step, cut):
    """Línea ácida: sierra con filtro resonante que se abre en cada nota."""
    out = np.zeros(int(step * len(freqs)) + SR)
    for i, f in enumerate(freqs):
        if not f:
            continue
        n = int(step * 0.92); t = np.arange(n) / SR
        x, y = saw(f, n), np.zeros(n)
        lo = bp = 0.0
        fc = np.clip(cut[i] * (0.35 + np.exp(-t * 16)), 80, 7000)
        k = 2 * np.sin(np.pi * fc / SR)
        for j in range(n):                                  # filtro de estado variable
            lo += k[j] * bp
            bp += k[j] * (x[j] - lo - 0.28 * bp)
            y[j] = lo
        y *= np.minimum(1, (n - np.arange(n)) / 300) * np.minimum(1, np.arange(n) / 60)
        s = int(i * step)
        out[s:s + n] += np.tanh(y * 1.6)
    return out


def make(name, spec):
    bpm, hard = spec["bpm"], spec["bpm"] > 135
    beat = 60 / bpm * SR
    bars = sum(b for _, b in spec["form"])
    N = int(bars * 4 * beat) + SR
    drums, low, music, wet = (np.zeros(N) for _ in range(4))

    def put(buf, pos, x, g=1.0):
        a = int(round(pos * beat))
        if a < N:
            m = min(len(x), N - a)
            buf[a:a + m] += x[:m] * g

    K, C, H, O = kick(hard), clap(), hat(0.05), hat(0.16)
    root = spec["root"]
    minor = [0, 3, 7, 10, 12, 7, 3, 15]
    kicks = []
    bar = 0
    for part, (label, length) in enumerate(spec["form"]):
        b0 = bar * 4
        beats = length * 4
        last_beat = b0 + beats - 1
        drop_next = label == "Up"
        for i in range(beats):
            b = b0 + i
            if drop_next and b == last_beat:
                continue                                    # un beat de silencio antes del drop
            full = label in ("Verse", "Chorus", "Outro") or (label == "Intro" and i >= 0)
            if full and not (label == "Verse" and i == 31):
                put(drums, b, K, 0.95); kicks.append(b)
            if label in ("Verse", "Chorus") and i % 2 == 1:
                put(drums, b, C, 0.5); put(wet, b, C, 0.25)
            if label in ("Verse", "Chorus") or (label in ("Intro", "Outro") and 8 <= i < beats - 8):
                put(drums, b + 0.5, O, 0.42)
                if label == "Chorus":
                    for q in (0.25, 0.75):
                        put(drums, b + q, H, 0.3)
        if drop_next:                                       # redoble que se cierra + ruido que sube
            i = 0.0
            while i < beats - 1:
                put(drums, b0 + i, C, 0.10 + 0.42 * (i / beats) ** 1.5)
                i += 1.0 if i < beats / 2 else 0.5 if i < beats * 0.75 else 0.25
            n = int((beats - 1) * beat); t = np.linspace(0, 1, n)
            noise = rng.standard_normal(n)
            rise = np.zeros(n); seg = n // 24
            for k in range(24):
                a, z = k * seg, n if k == 23 else (k + 1) * seg
                fc = 300 * (24 ** (k / 23))
                rise[a:z] = filt(noise[max(0, a - 2000):z], "bandpass", [fc, min(fc * 2.2, 20000)])[-(z - a):]
            tone = np.sin(2 * np.pi * np.cumsum(root * 4 * 2 ** (t * 2)) / SR) * 0.25
            put(music, b0, (rise * 0.5 + tone) * t ** 2, 0.55)
        if label == "Chorus":                               # golpe de entrada
            n = int(2.5 * SR); t = np.arange(n) / SR
            put(wet, b0, filt(rng.standard_normal(n), "lowpass", 5000) * np.exp(-t * 3), 0.7)
        if label in ("Down", "Up") or (label == "Chorus" and not hard) or (label == "Verse" and not hard):
            for c in range(0, length, 4):                   # acordes largos
                n = int(16 * beat); shift = [0, -4, -2, 3][(c // 4) % 4]
                chord = sum(saw(root * 4 * 2 ** ((s + shift) / 12), n, d) for s in (0, 3, 7, 10) for d in (-0.004, 0.003))
                env = np.minimum(1, np.arange(n) / (0.5 * SR)) * np.minimum(1, (n - np.arange(n)) / (0.3 * SR))
                top = 900 if label == "Down" else 1600 if label == "Up" else 1300
                put(music, b0 + c * 4, filt(chord, "lowpass", top) * env, {"Down": 0.13, "Up": 0.09}.get(label, 0.045))
                put(wet, b0 + c * 4, filt(chord, "lowpass", top) * env, 0.03)
        if label in ("Verse", "Chorus", "Up"):
            steps = length * 16 - (4 if drop_next else 0)
            pat = rng.choice(minor, 16) if part < 2 else pat_main
            if part < 2:
                pat_main = pat
            gate = (rng.random(16) > (0.3 if hard else 0.5))
            freqs = [root * (4 if hard else 8) * 2 ** (pat[s % 16] / 12) if gate[s % 16] else 0 for s in range(steps)]
            prog = np.linspace(0, 1, steps)
            cut = (500 + 2600 * prog) if label == "Up" else np.full(steps, 2600.0 if label == "Chorus" else 1100.0)
            line = acid(freqs, beat / 4, cut)
            g = 0.30 if label == "Chorus" else 0.17
            put(music, b0, line, g); put(wet, b0, line, g * 0.35)
        if label in ("Verse", "Chorus", "Outro", "Intro"):   # bajo a contratiempo
            for i in range(beats):
                n = int(beat * 0.45)
                x = filt(saw(root * (1 if hard else 1), n) + saw(root * 2, n) * 0.5, "lowpass", 240) * np.minimum(1, (n - np.arange(n)) / 800)
                put(low, b0 + i + 0.5, x, 0.5 if label in ("Verse", "Chorus") else 0.3)
        bar += length

    duck = np.ones(N)                                       # todo baja con cada bombo
    d = int(beat * 0.6); shape = 1 - 0.8 * (1 - np.linspace(0, 1, d)) ** 1.5
    for b in kicks:
        a = int(round(b * beat)); m = min(d, N - a)
        duck[a:a + m] = np.minimum(duck[a:a + m], shape[:m])
    rumble = filt(reverb(np.where(np.abs(drums) > 0, drums, 0), 0.6, 160)[0], "highpass", 32) * (0.30 if hard else 0.12)
    room = reverb(wet, 1.8, 6500)
    mix = np.stack([drums + (low + music + rumble) * duck] * 2) + room * duck * 0.8
    mix = np.tanh(mix / np.percentile(np.abs(mix), 99.7) * 1.15) * 0.89
    mix[:, -SR:] *= np.linspace(1, 0, SR)

    BUILD.mkdir(exist_ok=True)
    wav = BUILD / f"{name}.wav"
    with wave.open(str(wav), "wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes((mix.T * 32767).astype("<i2").tobytes())
    lights(name, wav, spec["bpm"], spec["form"], spec["key"], spec["mode"])


def lights(name, wav, bpm, form, key, mode):
    """Las luces del tema, con el análisis y las reglas de la app."""
    sys.path.insert(0, str(ROOT / "src"))
    from rkbx_lights.analysis import Phrase, analyze_audio
    from rkbx_lights.palette import palette_for
    from rkbx_lights.show import generate_show
    from rkbx_practice.library.anlz import BeatGrid
    beats = sum(b for _, b in form) * 4
    grid = BeatGrid([i * 60 / bpm for i in range(beats)], [i % 4 + 1 for i in range(beats)], [])
    phrases, at = [], 1
    for label, length in form:
        phrases.append(Phrase(at, label)); at += length * 4
    a = analyze_audio(str(wav), bpm, grid, phrases)
    show = generate_show(name, name, a, None, palette_for(key), mode=mode)
    data = {"bpm": bpm, "beats": beats,
            "sections": [{"start": s.start, "end": s.end, "role": s.role, "label": s.label} for s in a.sections],
            "timeline": [{"beat": e.beat, "fx": e.fx, "params": e.params} for e in show.timeline() if e.fx],
            "low": [round(v, 3) for v in a.bands["low"]],
            "level": [round(max(l, m, h), 3) for l, m, h in zip(a.bands["low"], a.bands["mid"], a.bands["high"])]}
    (BUILD / f"{name}.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    print(name, f"{beats} beats")
    for s in data["sections"]:
        print(f"   {s['start']:4d}-{s['end']:4d} {s['role']}")
    for e in data["timeline"]:
        print("     ", e["beat"], e["fx"], {k: v for k, v in e["params"].items() if k in ("color", "beats", "dur_ms", "floor", "punch")})


if __name__ == "__main__":
    for n in (sys.argv[1:] or TRACKS):
        make(n, TRACKS[n])
