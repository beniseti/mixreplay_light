"""Luces de una **sesión entera** a partir de su audio (la demo de la web: «sube tu sesión»).

Un tema suelto se analiza con `analysis.analyze_audio`, que supone tempo fijo. En una sesión el BPM
cambia de un tema a otro, así que aquí:

1. El audio se lee por bloques (una hora no cabe cómodamente en memoria) y se reduce a las mismas
   columnas de graves, medios y agudos que usa el resto (`library/audio_analysis`).
2. El tempo se sigue ventana a ventana (autocorrelación + el camino más suave) y los beats se colocan
   uno a uno (programación dinámica), así la rejilla sigue los cambios de pitch.
3. Cada 32 compases empieza una sección (además de los cambios de energía); el resto es lo de siempre:
   papeles (`structure`) y reglas (`show.generate_show`).
4. Los colores cambian cada pocos minutos, porque sin el programa de DJ no se sabe qué tema suena ni
   su tonalidad.

Solo numpy y soundfile (WAV, FLAC, MP3 y OGG). El servidor lo ejecuta en un proceso aparte:

    python -m rkbx_lights.set_show ENTRADA SALIDA.json [--mode energia|ambiente] [--max-seconds 3600]

Si falla, escribe en SALIDA.json `{"error": "unreadable" | "too_short" | "no_beat"}` y sale con 2.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

from rkbx_practice.library.anlz import BeatGrid
from rkbx_practice.library.audio_analysis import (BANDS, COLUMNS_PER_SECOND, TARGET_SR, onset_envelope,
                                                  scale_band)
from .analysis import Phrase, analysis_to_dict, build_analysis
from .palette import apply_palette, palette_for
from .show import BACKGROUND, LightEvent, LightShow, generate_show
from .structure import ROLE_NAMES_ES

MIN_SECONDS = 30
SECTION_BEATS = 128             # 32 compases
PALETTE_MIN_S = 210             # los colores duran como poco esto (3,5 min)
BPM_LO, BPM_HI, BPM_STEP = 75.0, 185.0, 0.5
SET_PATH = "set"                # clave del «tema» único en el registro


class SetError(RuntimeError):
    def __init__(self, code: str, detail: str = ""):
        super().__init__(detail or code)
        self.code = code


# --- audio → columnas ----------------------------------------------------------------------------
def read_columns(path: str | Path, max_seconds: float,
                 trimmed: str | Path | None = None) -> tuple[dict[str, list[float]], float, bool]:
    """(columnas por banda, segundos analizados, si el archivo era más largo). De una grabación más larga se
    usa solo el final (se recorta por delante) y, con ``trimmed``, ese trozo se guarda en FLAC."""
    import numpy as np
    import soundfile as sf
    parts: dict[str, list] = {name: [] for name, _lo, _hi in BANDS}
    out = None
    try:
        with sf.SoundFile(str(path)) as f:
            sr0 = f.samplerate
            if not 8000 <= sr0 <= 192000 or f.channels > 8:
                raise SetError("unreadable", f"{sr0} Hz, {f.channels} canales")
            k = max(1, sr0 // TARGET_SR)
            sr = sr0 / k
            win = 256
            while win < 2 * sr / COLUMNS_PER_SECOND:
                win *= 2
            freqs = np.fft.rfftfreq(win, 1.0 / sr)
            masks = {name: (freqs >= lo) & (freqs < hi) for name, lo, hi in BANDS}
            window = np.hanning(win).astype(np.float32)
            limit = int(max_seconds * sr0)
            block = k * 262144
            total = f.frames
            if not 0 <= total <= 48 * 3600 * sr0:          # la cabecera no lo dice bien: se cuenta
                total = 0
                while n := len(f.read(block, dtype="float32", always_2d=True)):
                    total += n
                f.seek(0)
            longer = total > limit
            if longer:
                f.seek(total - limit)
                if trimmed is not None:
                    out = sf.SoundFile(str(trimmed), "w", sr0, f.channels, format="FLAC", subtype="PCM_16")
            buf = np.zeros(0, dtype=np.float32)
            buf_start = 0                                  # muestra (ya reducida) del principio de buf
            col = done = 0
            while done < limit:
                x = f.read(min(block, limit - done), dtype="float32", always_2d=True)
                if not len(x):
                    break
                done += len(x)
                x = np.nan_to_num(x)
                if out is not None:
                    out.write(np.clip(x, -1.0, 1.0))
                x = x.mean(axis=1)
                x = x[: len(x) // k * k].reshape(-1, k).mean(axis=1) if k > 1 else x
                buf = np.concatenate([buf, x])
                last = int((buf_start + len(buf) - win) * COLUMNS_PER_SECOND / sr)   # última columna entera
                if last < col:
                    continue
                # el inicio de cada columna se calcula con su tiempo exacto: así no se desvía en una hora
                starts = np.floor(np.arange(col, last + 1) * sr / COLUMNS_PER_SECOND).astype(np.int64) - buf_start
                for a in range(0, len(starts), 4096):
                    idx = starts[a:a + 4096, None] + np.arange(win)[None, :]
                    spec = np.abs(np.fft.rfft(buf[idx] * window, axis=1)) ** 2
                    for name, m in masks.items():
                        parts[name].append(spec[:, m].sum(axis=1).astype(np.float32))
                col = last + 1
                keep = int(math.floor(col * sr / COLUMNS_PER_SECOND)) - buf_start
                buf, buf_start = buf[keep:], buf_start + keep
    except SetError:
        raise
    except Exception as exc:  # noqa: BLE001  (archivo dañado o formato que libsndfile no conoce)
        raise SetError("unreadable", str(exc)) from exc
    finally:
        if out is not None:
            out.close()
    seconds = done / sr0
    if seconds < MIN_SECONDS or not parts["low"]:
        raise SetError("too_short", f"{seconds:.1f} s")
    return {name: scale_band(np.concatenate(v)) for name, v in parts.items()}, seconds, longer


# --- rejilla con tempo variable ------------------------------------------------------------------
def tempo_curve(env, per_s: int = COLUMNS_PER_SECOND, win_s: float = 12.0, hop_s: float = 3.0):
    """(centros en segundos, BPM en cada uno). Entre ventanas el tempo cambia poco a poco."""
    import numpy as np
    env = np.asarray(env, dtype=np.float64)
    win, hop = int(win_s * per_s), int(hop_s * per_s)
    if len(env) < win:
        return np.zeros(0), np.zeros(0)
    bpms = np.arange(BPM_LO, BPM_HI + BPM_STEP / 2, BPM_STEP)
    starts = np.arange(0, len(env) - win + 1, hop)
    prior = -0.5 * (np.log2(bpms / 135.0) / 0.6) ** 2 * 0.1        # desempata entre un tempo y su mitad
    scores = np.zeros((len(starts), len(bpms)))
    lags = 60.0 * per_s / bpms
    for i, a in enumerate(starts):
        x = env[a:a + win] - env[a:a + win].mean()
        spec = np.fft.rfft(x, 2 * win)
        ac = np.fft.irfft(spec * np.conj(spec))[:win]
        if ac[0] <= 1e-9:
            continue                                               # silencio: decide lo de alrededor
        ac = ac / ac[0] / (1.0 - np.arange(win) / win * 0.98)
        for k in (1, 2, 4, 8):
            scores[i] += np.interp(lags * k, np.arange(win), ac) / 4
    scores += prior
    # Camino más suave (Viterbi): saltar de BPM cuesta, pero menos que seguir uno que no encaja
    jump = np.minimum(0.04 * np.abs(bpms[:, None] - bpms[None, :]), 0.8)
    total, back = scores[0].copy(), np.zeros((len(starts), len(bpms)), dtype=np.int32)
    for i in range(1, len(starts)):
        cand = total[None, :] - jump
        back[i] = cand.argmax(axis=1)
        total = cand[np.arange(len(bpms)), back[i]] + scores[i]
    path = np.zeros(len(starts), dtype=np.int32)
    path[-1] = int(total.argmax())
    for i in range(len(starts) - 1, 0, -1):
        path[i - 1] = back[i][path[i]]
    return (starts + win / 2) / per_s, bpms[path]


def track_beats(env, centers, bpms, per_s: int = COLUMNS_PER_SECOND) -> list[float]:
    """Segundos de cada beat: los que mejor caen en los ataques sin salirse del tempo."""
    import numpy as np
    env = np.asarray(env, dtype=np.float64)
    n = len(env)
    # Cada tramo cuenta igual aunque suene más flojo
    k = 8 * per_s
    pad = np.pad(env ** 2, (k // 2, k - k // 2 - 1), mode="reflect") if n > k else env ** 2
    level = np.sqrt(np.convolve(pad, np.ones(k) / k, mode="valid")) if n > k else np.sqrt(pad.mean())
    x = np.convolve(env / (level + 1e-3), [0.25, 0.5, 1.0, 0.5, 0.25], mode="same")
    period = 60.0 * per_s / np.interp(np.arange(n) / per_s, centers, bpms)
    score, prev = x.copy(), np.full(n, -1, dtype=np.int64)
    tight = 5000.0                     # firme: con menos, algún tramo se iba al contratiempo (visto con sesiones reales)
    cache: dict[int, tuple] = {}
    for t in range(int(period[0] * 1.2) + 1, n):
        p = period[t]
        key = int(p * 4)
        if key not in cache:
            taus = np.arange(int(p * 0.85), int(p * 1.15) + 2)
            cache[key] = (taus, tight * np.log(taus / p) ** 2)
        taus, cost = cache[key]
        if taus[-1] > t:
            continue
        c = score[t - taus] - cost
        j = int(c.argmax())
        score[t] = x[t] + c[j]
        prev[t] = t - taus[j]
    tail = int(n - period[-1])
    t = tail + int(score[tail:].argmax())
    beats = []
    while t >= 0:
        beats.append(t)
        t = int(prev[t])
    b = np.asarray(beats[::-1], dtype=np.float64)
    if len(b) < 32:
        return []
    # Las columnas van de 6,7 en 6,7 ms: recta por los ±8 beats de alrededor
    out = np.empty(len(b))
    for i in range(len(b)):
        a, z = max(0, i - 8), min(len(b), i + 9)
        idx = np.arange(a, z) - i
        slope, base = np.polyfit(idx, b[a:z], 1)
        out[i] = base if abs(base - b[i]) <= 3 else b[i]
    return [float(v) for v in np.maximum.accumulate(out) / per_s]


def number_beats(times: list[float], cols: dict[str, list[float]], per_s: int = COLUMNS_PER_SECOND) -> list[int]:
    """1..4 de cada beat. El compás empieza donde cambia la energía (los temas cambian en el 1); se
    revisa por tramos y solo se mueve si está claro (el DJ puede entrar con otro compás)."""
    import numpy as np
    edges = np.minimum((np.asarray(times + [times[-1] + 0.4]) * per_s).astype(int), len(cols["low"]))
    per_beat = []
    for v in cols.values():
        acc = np.concatenate([[0.0], np.cumsum(np.asarray(v, dtype=np.float64))])
        per_beat.append((acc[edges[1:]] - acc[edges[:-1]]) / np.maximum(1, edges[1:] - edges[:-1]))
    m = np.stack(per_beat)
    n = len(times)
    change = np.zeros(n)
    for i in range(4, n - 4):
        change[i] = np.abs(m[:, i:i + 4].mean(axis=1) - m[:, i - 4:i].mean(axis=1)).sum()
    change = np.maximum(0.0, change - np.median(change)) ** 1.5
    numbers = [1] * n
    cur = None
    for a in range(0, n, 128):
        lo, hi = max(0, a - 64), min(n, a + 192)
        s = np.array([change[[i for i in range(lo, hi) if i % 4 == off]].sum() for off in range(4)])
        best = int(s.argmax())
        if cur is None or (best != cur and s[best] > 1.5 * s[cur] + 1e-6):
            cur = best
        for i in range(a, min(n, a + 128)):
            numbers[i] = (i - cur) % 4 + 1
    return numbers


# --- luces ---------------------------------------------------------------------------------------
def _palette(k: int, seed: int) -> dict[str, str]:
    return palette_for(f"{(seed + 5 * k) % 12 + 1}A")          # de 5 en 5: tonos vecinos muy distintos


def color_parts(show: LightShow, analysis, seed: int) -> LightShow:
    """Pone los colores (`$primary`…): una paleta nueva cada `PALETTE_MIN_S`, al empezar una sección."""
    times = analysis.grid.times
    starts, last = [1], 0.0
    prev_role = None
    for sec in analysis.sections:
        t = times[sec.start - 1]
        # nunca a mitad de una subida: el cambio de color llega con el drop
        if t - last >= PALETTE_MIN_S and not (sec.role == "buildup" and prev_role == "buildup"):
            starts.append(sec.start)
            last = t
        prev_role = sec.role
    events = {e.beat: e for e in show.sorted_events()}
    for b in starts[1:]:
        if b in events:
            continue
        before = [e for e in events.values() if e.beat < b and e.fx]
        cur = max(before, key=lambda e: e.beat, default=None)
        if cur is not None and cur.fx in BACKGROUND and cur.fx != "off":
            events[b] = LightEvent(b, cur.label, "structure", cur.fx, dict(cur.params))
    out, k = [], 0
    for e in sorted(events.values(), key=lambda e: e.beat):
        while k + 1 < len(starts) and starts[k + 1] <= e.beat:
            k += 1
        out.append(LightEvent(e.beat, e.label, e.source, e.fx, apply_palette(e.params, _palette(k, seed))))
    show.events = out
    return show


def analyze_set(path: str | Path, mode: str = "energia", max_seconds: float = 900.0,
                trimmed: str | Path | None = None) -> dict:
    """Todo lo que necesita la vista previa (`mix`, como una sesión grabada) y el archivo de luces."""
    cols, seconds, longer = read_columns(path, max_seconds, trimmed)
    env = onset_envelope(cols)
    centers, bpms = tempo_curve(env)
    # Los beats se buscan sobre todo en los graves (el bombo); el resto solo ayuda cuando no hay
    kick = onset_envelope({"low": cols["low"]}) + 0.15 * env
    times = track_beats(kick, centers, bpms) if len(centers) and float(env.max()) > 0 else []
    if len(times) < 32:
        raise SetError("no_beat")
    numbers = number_beats(times, cols)
    first = numbers.index(1)
    starts = [i + 1 for i in range(first, len(times), SECTION_BEATS) if numbers[i] == 1]
    grid = BeatGrid(times, numbers, starts)
    a = build_analysis(grid, [Phrase(b, "") for b in starts], cols, "audio")
    seed = int(sum(cols["mid"][::997]) * 1000) % 12            # mismo archivo, mismos colores
    show = color_parts(generate_show(SET_PATH, "", a, None, None, mode=mode), a, seed)
    info = analysis_to_dict(a)
    info["phrases"] = [[s.start, ROLE_NAMES_ES.get(s.role, s.role)] for s in a.sections]
    roles: dict[str, int] = {}
    for s in a.sections:
        roles[s.role] = roles.get(s.role, 0) + 1
    timeline = [{"beat": e.beat, "fx": e.fx, "params": e.params} for e in show.timeline() if e.fx]
    lo, hi = _bpm_range(times)
    dur = round(seconds, 2)
    return {
        "mix": {"v": 3, "decks": 1, "columns": ["t", "d1_fader", "d1_playing", "d1_pos", "d1_bpm"],
                "samples": [[0, 1, 1, 0, lo], [dur, 1, 1, dur, hi]],
                "initial": [{"t": 0, "deck": 1, "id": SET_PATH, "title": "", "anlz_path": SET_PATH}],
                "lights": {"v": 1, "tracks": {SET_PATH: {"id": SET_PATH, "title": "", "analysis": info,
                                                         "timeline": timeline}}}},
        "show": show.to_dict(),
        "summary": {"duration_s": dur, "truncated": longer, "bpm_min": lo, "bpm_max": hi, "beats": len(times),
                    "events": len(timeline), "drops": roles.get("drop", 0), "sections": len(a.sections),
                    "mode": show.mode},
    }


def _bpm_range(times: list[float]) -> tuple[float, float]:
    """BPM más bajo y más alto (medidos cada 64 beats, sin los extremos sueltos)."""
    step = min(64, len(times) - 1)
    v = sorted(60.0 * step / (times[i + step] - times[i]) for i in range(0, len(times) - step, step))
    k = len(v) // 10
    return round(v[k], 1), round(v[-1 - k], 1)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="rkbx_lights.set_show")
    p.add_argument("input")
    p.add_argument("output")
    p.add_argument("--mode", choices=("energia", "ambiente"), default="energia")
    p.add_argument("--max-seconds", type=float, default=900.0, help="de una grabación más larga se usa el final")
    p.add_argument("--trimmed", help="FLAC donde guardar el trozo usado si se recorta")
    a = p.parse_args(argv)
    code = 0
    try:
        out = analyze_set(a.input, a.mode, a.max_seconds, a.trimmed)
    except SetError as exc:
        print(f"{exc.code}: {exc}", file=sys.stderr)
        out, code = {"error": exc.code}, 2
    Path(a.output).write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    return code


if __name__ == "__main__":
    sys.exit(main())
