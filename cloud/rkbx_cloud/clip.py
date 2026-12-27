"""Un trozo corto del audio de una sesión, en WAV, para los vídeos (el resumen de la
revisión y los de la vista previa de Mixlight).

El navegador no puede sacar el sonido de un audio que está en otro dominio (el almacenamiento) sin CORS,
y bajarse el FLAC entero para usar 15 segundos no tiene sentido: el servidor lee solo esa parte.
"""

from __future__ import annotations

import io
import math

from .storage import Storage

MAX_CLIP_S = 60.0


class RangeFile(io.RawIOBase):
    """Archivo del almacenamiento leído a trozos (peticiones por rango)."""

    def __init__(self, storage: Storage, key: str, size: int):
        self._st, self._key, self._size, self._pos = storage, key, size, 0

    def readable(self):
        return True

    def seekable(self):
        return True

    def tell(self):
        return self._pos

    def seek(self, offset, whence=io.SEEK_SET):
        self._pos = max(0, offset + {io.SEEK_SET: 0, io.SEEK_CUR: self._pos, io.SEEK_END: self._size}[whence])
        return self._pos

    def readinto(self, b):
        n = min(len(b), self._size - self._pos)
        if n <= 0:
            return 0
        data = self._st.read(self._key, self._pos, self._pos + n - 1)
        b[:len(data)] = data
        self._pos += len(data)
        return len(data)


def wav_clip(storage: Storage, key: str, start_s: float, length_s: float, max_s: float = MAX_CLIP_S) -> bytes:
    """WAV de 16 bits con ``[start_s, start_s + length_s]``. ValueError si ahí no hay audio."""
    import soundfile as sf
    size = storage.size(key)
    if not size or not (math.isfinite(start_s) and math.isfinite(length_s)) or length_s <= 0:
        raise ValueError("sin audio")
    try:
        with sf.SoundFile(io.BufferedReader(RangeFile(storage, key, size), 512 * 1024)) as f:
            f.seek(min(f.frames, int(max(0.0, start_s) * f.samplerate)))
            data = f.read(int(min(length_s, max_s) * f.samplerate), dtype="int16", always_2d=True)[:, :2]
            rate = f.samplerate
    except sf.SoundFileError as exc:
        raise ValueError(str(exc)) from exc
    if not len(data):
        raise ValueError("sin audio")
    out = io.BytesIO()
    sf.write(out, data, rate, format="WAV", subtype="PCM_16")
    return out.getvalue()
