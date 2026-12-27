"""Un trozo del audio de una sesión en WAV: con él, el navegador monta los vídeos (el resumen de la
revisión y los de la vista previa de Mixlight) sin bajarse la grabación entera."""

from __future__ import annotations

import io
import math
from pathlib import Path


def wav_clip(path: Path, start_s: float, length_s: float, max_s: float = 60.0) -> bytes:
    """WAV de 16 bits con ``[start_s, start_s + length_s]``. ValueError si ahí no hay audio.
    El mismo de `cloud/rkbx_cloud/clip.py`, que lee del almacenamiento."""
    import soundfile as sf
    if not (math.isfinite(start_s) and math.isfinite(length_s)) or length_s <= 0:
        raise ValueError("ahí no hay audio")
    with sf.SoundFile(str(path)) as f:
        f.seek(min(f.frames, int(max(0.0, start_s) * f.samplerate)))
        data = f.read(int(min(length_s, max_s) * f.samplerate), dtype="int16", always_2d=True)[:, :2]
        rate = f.samplerate
    if not len(data):
        raise ValueError("ahí no hay audio")
    out = io.BytesIO()
    sf.write(out, data, rate, format="WAV", subtype="PCM_16")
    return out.getvalue()
