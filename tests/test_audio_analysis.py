"""Análisis propio del audio (último recurso sin forma de onda del programa de DJ)."""

from __future__ import annotations

import wave

import pytest

np = pytest.importorskip("numpy")

from rkbx_practice.library.audio_analysis import analyze_file, band_columns, estimate_bpm, onset_envelope  # noqa: E402


def synth_track(path, bpm=126.0, dur=40.0, first=0.37, sr=44100):
    rng = np.random.default_rng(1)
    t = np.zeros(int(sr * dur), dtype=np.float64)
    period = 60 / bpm
    for i in range(int((dur - first) / period)):
        s = first + i * period
        n0, n = int(s * sr), int(0.12 * sr)
        tt = np.arange(n) / sr
        t[n0:n0 + n] += (1.0 if i % 4 == 0 else 0.6) * np.sin(2 * np.pi * 55 * tt) * np.exp(-tt * 25)
        h0 = int((s + period / 2) * sr)
        t[h0:h0 + int(0.03 * sr)] += 0.2 * rng.standard_normal(int(0.03 * sr))
    t /= np.abs(t).max()
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(np.repeat((t * 30000).astype("<i2"), 2).tobytes())
    return path


def test_bands_and_estimated_grid(tmp_path):
    p = synth_track(tmp_path / "tema.wav")
    cols, grid = analyze_file(p)
    assert set(cols) == {"low", "mid", "high"} and len(cols["low"]) == pytest.approx(40 * 150, abs=10)
    assert max(cols["low"]) <= 1.0 and min(cols["low"]) >= 0.0
    bpm = 60 / (grid.times[1] - grid.times[0])
    assert bpm == pytest.approx(126.0, abs=0.5)
    assert grid.times[0] == pytest.approx(0.37, abs=0.03)
    assert grid.beat_numbers[:4] == [1, 2, 3, 4]               # el golpe más fuerte = tiempo 1
    # Con el BPM de la biblioteca se usa ese tempo
    _cols, g2 = analyze_file(p, bpm=126.0)
    assert 60 / (g2.times[1] - g2.times[0]) == pytest.approx(126.0, abs=0.01)


def test_silence_and_short_audio():
    sr = 22050
    cols = band_columns(np.zeros(sr * 2, dtype=np.float32), sr)
    assert all(v == 0 for v in cols["low"])
    assert estimate_bpm(onset_envelope(cols)) is None


def test_lights_manager_uses_audio_when_no_waveform(tmp_path):
    from rkbx_practice.config import load_config
    from rkbx_practice.library.anlz import BeatGridCache
    from rkbx_practice.library.memory_library import InMemoryLibrary
    from rkbx_practice.library.models import Track
    from rkbx_lights.config import ensure_config
    from rkbx_lights.manager import LightsManager

    class Sender:
        targets = []

        def send(self, *a, **k):
            return True
    cfg = load_config(None)
    ensure_config(cfg)
    cfg.lights.events_dir = str(tmp_path / "l")
    wav = synth_track(tmp_path / "Tema.wav")
    track = Track.build(id="7", title="Sin ANLZ", artist="X", bpm=126.0, path=str(wav))
    lib = InMemoryLibrary([track], [], {})
    mgr = LightsManager(cfg, lib, BeatGridCache(raw_keys=True, reader=lambda k: None), sender=Sender(),
                        analyzer=lambda p: None)
    a = mgr.analyze(track)
    assert a is not None and a.source == "audio" and a.bands["low"] and a.sections
    assert (tmp_path / "l" / "_audio" / "7.json").exists()           # caché
    # El bucle en vivo encuentra la rejilla estimada por la ruta del audio (otras barras/mayúsculas)
    assert mgr.grid_now(str(wav).upper().replace("/", "\\")) is a.grid
    assert mgr.generate(track) is not None
    # Segunda vez: desde la caché, mismo resultado
    b = LightsManager(cfg, lib, BeatGridCache(raw_keys=True, reader=lambda k: None), sender=Sender(),
                      analyzer=lambda p: None).analyze(track)
    assert len(b.grid.times) == len(a.grid.times)
    cfg.lights.audio_fallback = False
    assert LightsManager(cfg, lib, BeatGridCache(), sender=Sender(), analyzer=lambda p: None).analyze(track) is None
