"""Análisis propio del audio de un tema, como **último recurso** (pedido del usuario, 14 diciembre
2026: «si no hay análisis del espectro de onda, realizarlo tú como fallback»).

Se usa solo cuando el programa de DJ no da la forma de onda por bandas (temas de Mixxx, Serato o
VirtualDJ, o un tema de Rekordbox sin `PWV7`/`PWV5`). Saca lo mismo que la forma de onda de
Rekordbox: 150 columnas por segundo con la energía de graves (< 200 Hz), medios (200-2500 Hz) y
agudos (> 2500 Hz), de 0 a 1. Si además falta la rejilla de beats (Serato), la estima: tempo (el BPM
de la biblioteca o, si no hay, por autocorrelación de los ataques) y fase (donde caen los golpes),
con el primer tiempo de compás donde más graves hay.

Sin dependencias nuevas: numpy (ya en los extras `audio`/`tools`) y, para leer el archivo, `wave`
de la biblioteca estándar (WAV), `soundfile` si está instalado (FLAC, OGG, MP3…) o `ffmpeg` si está
en el PATH (cualquier formato, también M4A/AAC). Nunca modifica el archivo de audio.
"""

from __future__ import annotations

import logging
import shutil
import subprocess
import wave
from pathlib import Path

from .anlz import BeatGrid

log = logging.getLogger(__name__)

COLUMNS_PER_SECOND = 150          # como PWV5/PWV7 de Rekordbox
TARGET_SR = 22050
MAX_SECONDS = 20 * 60
BANDS = (("low", 20.0, 200.0), ("mid", 200.0, 2500.0), ("high", 2500.0, 11000.0))


class AudioAnalysisError(RuntimeError):
    pass


# --- leer el audio ------------------------------------------------------------------------
def _read_wav(path: Path):
    import numpy as np
    with wave.open(str(path), "rb") as w:
        n, ch, width, sr = w.getnframes(), w.getnchannels(), w.getsampwidth(), w.getframerate()
        raw = w.readframes(min(n, int(MAX_SECONDS * sr)))
    if width == 2:
        x = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
    elif width == 4:
        x = np.frombuffer(raw, dtype="<i4").astype(np.float32) / 2147483648.0
    elif width == 1:
        x = (np.frombuffer(raw, dtype=np.uint8).astype(np.float32) - 128.0) / 128.0
    else:
        raise AudioAnalysisError(f"WAV de {width * 8} bits no admitido")
    return x.reshape(-1, ch).mean(axis=1), sr


def _read_soundfile(path: Path):
    import soundfile  # opcional (extra «audio»)
    x, sr = soundfile.read(str(path), dtype="float32", always_2d=True,
                           frames=int(MAX_SECONDS * soundfile.info(str(path)).samplerate))
    return x.mean(axis=1), sr


def _read_ffmpeg(path: Path):
    import numpy as np
    exe = shutil.which("ffmpeg")
    if exe is None:
        raise AudioAnalysisError("ffmpeg no está instalado")
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    res = subprocess.run([exe, "-v", "error", "-nostdin", "-i", str(path), "-t", str(MAX_SECONDS),
                          "-ac", "1", "-ar", str(TARGET_SR), "-f", "f32le", "-"],
                         capture_output=True, timeout=180, creationflags=flags)
    if res.returncode != 0 or not res.stdout:
        raise AudioAnalysisError(f"ffmpeg no pudo leer el archivo: {res.stderr.decode(errors='replace')[:200]}")
    return np.frombuffer(res.stdout, dtype="<f4").astype(np.float32), TARGET_SR


def read_mono(path: str | Path):
    """(muestras mono float32, frecuencia de muestreo). Prueba WAV, soundfile y ffmpeg, en ese orden."""
    p = Path(path)
    if not p.is_file():
        raise AudioAnalysisError(f"No existe el archivo de audio: {p}")
    errors = []
    readers = ([_read_wav] if p.suffix.lower() in (".wav", ".wave") else []) + [_read_soundfile, _read_ffmpeg]
    for reader in readers:
        try:
            x, sr = reader(p)
            if len(x):
                return x, sr
        except Exception as exc:  # noqa: BLE001
            errors.append(f"{reader.__name__.strip('_')}: {exc}")
    raise AudioAnalysisError("No se pudo leer el audio (" + "; ".join(errors) + ")")


# --- forma de onda por bandas ----------------------------------------------------------------
def band_columns(x, sr: int, per_s: int = COLUMNS_PER_SECOND) -> dict[str, list[float]]:
    """Energía de cada banda en columnas de 1/`per_s` s, de 0 a 1 (escala de Rekordbox: el
    percentil 99 del tema = 1)."""
    import numpy as np
    x = np.asarray(x, dtype=np.float32)
    hop = max(1, int(round(sr / per_s)))
    win = 1
    while win < 2 * hop:
        win *= 2
    n = max(0, (len(x) - win) // hop + 1)
    if n == 0:
        return {name: [] for name, _lo, _hi in BANDS}
    freqs = np.fft.rfftfreq(win, 1.0 / sr)
    masks = [(name, (freqs >= lo) & (freqs < min(hi, sr / 2))) for name, lo, hi in BANDS]
    window = np.hanning(win).astype(np.float32)
    out = {name: np.empty(n, dtype=np.float32) for name, _m in masks}
    step = 4096
    for a in range(0, n, step):
        b = min(n, a + step)
        idx = (np.arange(a, b)[:, None] * hop) + np.arange(win)[None, :]
        spec = np.abs(np.fft.rfft(x[idx] * window, axis=1)) ** 2
        for name, m in masks:
            out[name][a:b] = spec[:, m].sum(axis=1) if m.any() else 0.0
    return {name: scale_band(v) for name, v in out.items()}


def scale_band(v) -> list[float]:
    """Energía de una banda → columnas de 0 a 1 (logaritmo; el percentil 99 = 1)."""
    import numpy as np
    v = np.log1p(v / (np.median(v[v > 0]) + 1e-12) if (v > 0).any() else v)
    top = float(np.percentile(v, 99)) or 1.0
    return [round(float(c), 3) for c in np.clip(v / top, 0.0, 1.0)]


# --- rejilla estimada --------------------------------------------------------------------------
def onset_envelope(cols: dict[str, list[float]]):
    """Ataques: subida de graves + medios entre columnas."""
    import numpy as np
    low = np.asarray(cols.get("low") or [], dtype=np.float32)
    mid = np.asarray(cols.get("mid") or [], dtype=np.float32)
    e = low + 0.5 * mid if len(mid) == len(low) else low
    if len(e) < 2:
        return e
    d = np.diff(e, prepend=e[0])
    return np.maximum(d, 0.0)


def estimate_bpm(env, per_s: int = COLUMNS_PER_SECOND, lo: float = 70.0, hi: float = 180.0) -> float | None:
    import numpy as np
    env = np.asarray(env, dtype=np.float64)
    if len(env) < per_s * 8:
        return None
    env = env - env.mean()
    n = len(env)
    spec = np.fft.rfft(env, 2 * n)
    ac = np.fft.irfft(spec * np.conj(spec))[:n]
    lags = np.arange(n)
    ok = (lags >= per_s * 60.0 / hi) & (lags <= per_s * 60.0 / lo)
    if not ok.any():
        return None
    # Peso a la octava: el doble y la mitad suman (prefiere el tempo que encaja con los dos)
    score = np.zeros(n)
    score[ok] = ac[ok]
    for k in (2,):
        half = lags[ok] * k
        inside = half < n
        score[np.where(ok)[0][inside]] += 0.5 * ac[half[inside]]
    lag = int(np.argmax(score))
    if lag <= 0:
        return None
    # Afinar con interpolación parabólica
    if 0 < lag < n - 1:
        y0, y1, y2 = ac[lag - 1], ac[lag], ac[lag + 1]
        den = y0 - 2 * y1 + y2
        lag = lag + (0.5 * (y0 - y2) / den if den else 0.0)
    return round(60.0 * per_s / lag, 2)


def estimate_grid(cols: dict[str, list[float]], bpm: float | None = None,
                  per_s: int = COLUMNS_PER_SECOND) -> BeatGrid | None:
    """Rejilla a tempo fijo: BPM dado (biblioteca) o estimado; fase por los ataques; compás por los
    graves. Para temas de tempo constante (lo normal en música de baile)."""
    import numpy as np
    env = onset_envelope(cols)
    if len(env) < per_s * 4:
        return None
    bpm = bpm or estimate_bpm(env, per_s)
    if not bpm or bpm <= 0:
        return None
    period = 60.0 * per_s / bpm                                     # columnas por beat
    n = len(env)
    phases = np.arange(0.0, period, 0.25)
    best, best_score = 0.0, -1.0
    for ph in phases:
        idx = np.round(np.arange(ph, n, period)).astype(int)
        idx = idx[idx < n]
        s = float(env[idx].sum()) if len(idx) else 0.0
        if s > best_score:
            best, best_score = float(ph), s
    times = [(best + i * period) / per_s for i in range(int((n - best) / period) + 1)]
    low = np.asarray(cols.get("low") or env, dtype=np.float32)
    bar_score = []
    for off in range(4):
        idx = np.round(np.arange(best + off * period, n, 4 * period)).astype(int)
        idx = idx[idx < len(low)]
        bar_score.append(float(low[idx].mean()) if len(idx) else 0.0)
    first_down = int(np.argmax(bar_score))
    numbers = [((i - first_down) % 4) + 1 for i in range(len(times))]
    phrase_starts = [i + 1 for i in range(first_down, len(times), 32)]
    return BeatGrid(times, numbers, phrase_starts)


def analyze_file(path: str | Path, bpm: float | None = None):
    """(columnas por banda, rejilla estimada o None). Puede tardar unos segundos por tema."""
    x, sr = read_mono(path)
    if sr > TARGET_SR * 1.5:                     # menos trabajo: media de bloques (≈ 22 kHz)
        import numpy as np
        k = int(sr // TARGET_SR)
        x = x[: len(x) // k * k].reshape(-1, k).mean(axis=1)
        sr = sr // k
    cols = band_columns(x, sr)
    return cols, estimate_grid(cols, bpm)
