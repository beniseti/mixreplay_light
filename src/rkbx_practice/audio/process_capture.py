"""Captura en Windows de lo que emite **un solo programa** (el de DJ), sin avisos ni otros programas.

Usa el «process loopback» de WASAPI (Windows 10 2004, compilación 19041, o posterior) con ctypes, sin
dependencias nuevas: Windows entrega la mezcla de los flujos de sonido de ese proceso y de sus hijos,
salgan por la salida que salgan. No toca el programa ni su memoria.

- Se piden **4 canales** y se guardan los dos primeros: una controladora lleva el máster por las salidas
  1-2 y los auriculares por las 3-4; pidiendo 2, Windows las mezclaría y se oiría la preescucha.
- Windows no entrega nada mientras el programa no suena: se rellena con silencio según el reloj.
- Si el programa se cierra y se vuelve a abrir, se engancha solo al nuevo proceso.
- Lo que no se recoge en unos 40 ms se pierde: por eso se usa desde un proceso aparte (program_helper.py).
- Igual que la captura de la salida, no ve el sonido que va por ASIO o en modo exclusivo.
"""

from __future__ import annotations

import ctypes
import logging
import sys
import threading
import time
from ctypes import POINTER, byref, c_int, c_int64, c_long, c_uint16, c_uint32, c_uint64, c_ulong, c_void_p, c_wchar_p

log = logging.getLogger(__name__)

MIN_BUILD = 19041
STREAM_CHANNELS = 4
_IDLE_S = 0.25                  # sin paquetes en este tiempo: el programa no suena
_RETRY_S = 1.0


class ProcessCaptureError(RuntimeError):
    pass


def supported() -> bool:
    return sys.platform == "win32" and sys.getwindowsversion().build >= MIN_BUILD


class _GUID(ctypes.Structure):
    _fields_ = [("a", c_uint32), ("b", c_uint16), ("c", c_uint16), ("d", ctypes.c_ubyte * 8)]


def _guid(text: str) -> _GUID:
    import uuid
    return _GUID.from_buffer_copy(uuid.UUID(text).bytes_le)


_IUNKNOWN = "00000000-0000-0000-c000-000000000046"
_IAGILE = "94ea2b94-e9cc-49e0-c0ff-ee64ca8f5b90"
_IHANDLER = "41d949ab-9862-444a-80f6-c261334da5eb"
_ICLIENT = "1cb9ad4c-dbfa-4c32-b178-c2f568a703b2"
_ICAPTURE = "c8adbd64-e71e-48a0-a4de-185c395cd317"


class _Params(ctypes.Structure):          # AUDIOCLIENT_ACTIVATION_PARAMS
    _fields_ = [("type", c_int), ("pid", c_uint32), ("mode", c_int)]


class _PropVariant(ctypes.Structure):     # PROPVARIANT con un VT_BLOB
    _fields_ = [("vt", c_uint16), ("r1", c_uint16), ("r2", c_uint16), ("r3", c_uint16),
                ("size", c_uint32), ("data", c_void_p)]


class _WaveFormat(ctypes.Structure):      # WAVEFORMATEXTENSIBLE
    _pack_ = 1
    _fields_ = [("tag", c_uint16), ("channels", c_uint16), ("rate", c_uint32), ("bytes_s", c_uint32),
                ("align", c_uint16), ("bits", c_uint16), ("extra", c_uint16),
                ("valid_bits", c_uint16), ("mask", c_uint32), ("sub", _GUID)]


def _call(ptr, index: int, *args):
    """Llama al método `index` de la tabla de un objeto COM. args = (tipo, valor)…"""
    table = ctypes.cast(ptr, POINTER(POINTER(c_void_p))).contents
    kind = ctypes.WINFUNCTYPE(c_long, c_void_p, *[t for t, _ in args])
    return kind(table[index])(ptr, *[v for _, v in args])


def _check(hr: int, what: str) -> None:
    if hr < 0:
        raise ProcessCaptureError(f"{what} (0x{hr & 0xFFFFFFFF:08X})")


class _Handler:
    """IActivateAudioInterfaceCompletionHandler mínimo: Windows avisa cuando la captura está lista."""

    def __init__(self):
        self.done = threading.Event()
        ok = {bytes(_guid(g)) for g in (_IUNKNOWN, _IAGILE, _IHANDLER)}

        def query(this, iid, out):
            if ctypes.string_at(iid, 16) in ok:
                out[0] = this
                return 0
            out[0] = None
            return -2147467262            # E_NOINTERFACE

        def completed(_this, _op):
            self.done.set()
            return 0

        F = ctypes.WINFUNCTYPE
        self._keep = (F(c_long, c_void_p, c_void_p, POINTER(c_void_p))(query), F(c_ulong, c_void_p)(lambda _t: 2),
                      F(c_ulong, c_void_p)(lambda _t: 1), F(c_long, c_void_p, c_void_p)(completed))
        self._table = (c_void_p * 4)(*[ctypes.cast(f, c_void_p).value for f in self._keep])
        self._object = c_void_p(ctypes.addressof(self._table))
        self.ptr = ctypes.addressof(self._object)


_ALIVE: list = []       # Windows puede soltar el aviso algo más tarde: los objetos no se liberan antes de tiempo


class _Stream:
    """Una captura abierta sobre un proceso."""

    def __init__(self, pid: int, rate: int):
        self.pid = pid
        self._client = self._capture = None
        k32 = ctypes.windll.kernel32
        k32.OpenProcess.restype = c_void_p
        k32.CreateEventW.restype = c_void_p
        self._process = k32.OpenProcess(0x00100000, False, pid)          # SYNCHRONIZE: solo saber si sigue abierto
        self._event = k32.CreateEventW(None, False, False, None)
        try:
            self._open(pid, rate)
        except BaseException:
            self.close()
            raise

    def _open(self, pid: int, rate: int) -> None:
        params = _Params(1, pid, 0)                                      # proceso y sus hijos
        prop = _PropVariant(vt=65, size=ctypes.sizeof(params), data=ctypes.addressof(params))
        handler, op = _Handler(), c_void_p()
        _ALIVE.append((handler, params, prop))
        del _ALIVE[:-8]
        activate = ctypes.windll.Mmdevapi.ActivateAudioInterfaceAsync
        activate.argtypes = [c_wchar_p, c_void_p, c_void_p, c_void_p, POINTER(c_void_p)]
        activate.restype = c_long
        iid = _guid(_ICLIENT)
        _check(activate("VAD\\Process_Loopback", byref(iid), byref(prop), handler.ptr, byref(op)),
               "Windows no deja grabar el programa")
        try:
            if not handler.done.wait(5):
                raise ProcessCaptureError("Windows no respondió al abrir la captura")
            result, client = c_long(), c_void_p()
            _check(_call(op, 3, (POINTER(c_long), byref(result)), (POINTER(c_void_p), byref(client))), "captura")
            _check(result.value, "Windows no deja grabar el programa")
        finally:
            _call(op, 2)
        self._client = client
        bits, align = 32, STREAM_CHANNELS * 4
        fmt = _WaveFormat(0xFFFE, STREAM_CHANNELS, rate, rate * align, align, bits, 22, bits, 0x33,   # FL FR BL BR
                          _guid("00000003-0000-0010-8000-00aa00389b71"))                              # float
        flags = 0x00020000 | 0x00040000 | 0x80000000 | 0x08000000       # loopback, evento, conversión de Windows
        _check(_call(client, 3, (c_int, 0), (c_uint32, flags), (c_int64, 2_000_000), (c_int64, 0),
                     (c_void_p, ctypes.addressof(fmt)), (c_void_p, None)), "formato de audio")
        _check(_call(client, 13, (c_void_p, self._event)), "captura")
        cap, iid = c_void_p(), _guid(_ICAPTURE)
        _check(_call(client, 14, (c_void_p, ctypes.addressof(iid)), (POINTER(c_void_p), byref(cap))), "captura")
        self._capture = cap
        _check(_call(client, 10), "no empezó la captura")

    def alive(self) -> bool:
        return bool(self._process) and ctypes.windll.kernel32.WaitForSingleObject(c_void_p(self._process), 0) == 258

    def packets(self, wait_s: float) -> list:
        """Lo que haya llegado (n × 4, float32). Espera como mucho `wait_s`."""
        import numpy as np
        ctypes.windll.kernel32.WaitForSingleObject(c_void_p(self._event), int(wait_s * 1000))
        out = []
        while True:
            data, frames, flags = c_void_p(), c_uint32(), c_uint32()
            hr = _call(self._capture, 3, (POINTER(c_void_p), byref(data)), (POINTER(c_uint32), byref(frames)),
                       (POINTER(c_uint32), byref(flags)), (POINTER(c_uint64), None), (POINTER(c_uint64), None))
            _check(hr, "la captura se cortó")
            n = frames.value
            if hr == 0x08890001 or not n:                               # AUDCLNT_S_BUFFER_EMPTY
                return out
            block = np.zeros((n, STREAM_CHANNELS), np.float32)
            if not flags.value & 2 and data.value:                       # 2 = SILENT
                ctypes.memmove(block.ctypes.data, data, block.nbytes)
            _check(_call(self._capture, 4, (c_uint32, n)), "la captura se cortó")
            out.append(block)

    def close(self) -> None:
        if self._capture:
            _call(self._client, 11)
            _call(self._capture, 2)
        if self._client:
            _call(self._client, 2)
        self._capture = self._client = None
        for h in (self._event, self._process):
            if h:
                ctypes.windll.kernel32.CloseHandle(c_void_p(h))
        self._event = self._process = None


class ProgramSource:
    """Fuente de audio para la grabación: solo lo que emite el programa `name`. Se usa desde un único hilo.

    Si el programa no está abierto todavía espera en silencio; si Windows no deja capturarlo al empezar,
    lanza ProcessCaptureError. `opener` y `finder` se sustituyen en las pruebas.
    """

    def __init__(self, name: str, processes, rate: int, opener=None, finder=None, clock=time.monotonic,
                 sleep=time.sleep):
        self.name = name
        self.rate = rate
        self._processes = tuple(processes)
        self._open = opener or _Stream
        self._finder = finder
        self._clock, self._sleep = clock, sleep
        self._stream = None
        self._next_try = 0.0
        self._last: float | None = None         # hasta cuándo está cubierto el audio
        self._blocks: list = []
        self._have = 0
        self._com = opener is None and ctypes.windll.ole32.CoInitializeEx(None, 0) >= 0
        try:
            self._attach()
        except BaseException:
            self.close()
            raise

    def _find(self) -> int | None:
        if self._finder is not None:
            return self._finder(self._processes)
        from ..dj.processes import find_pid
        return find_pid(self._processes)

    def _attach(self) -> None:
        pid = self._find()
        self._stream = self._open(pid, self.rate) if pid else None
        self._next_try = self._clock() + _RETRY_S

    def _detach(self) -> None:
        stream, self._stream = self._stream, None
        if stream is not None:
            stream.close()

    def _add(self, block) -> None:
        self._blocks.append(block)
        self._have += len(block)

    def _silence(self) -> None:
        """Rellena lo que ha pasado desde lo último que llegó, para que el audio siga cuadrado con la hora."""
        import numpy as np
        now = self._clock()
        n = int((now - self._last) * self.rate)
        self._add(np.zeros((n, 2), np.float32))
        self._last += n / self.rate

    def read(self, frames: int):
        """`frames` × 2 en float32. Tarda lo que dura el bloque, suene o no el programa."""
        import numpy as np
        if self._last is None:
            self._last = self._clock()
        while self._have < frames:
            if self._stream is None or not self._stream.alive():
                self._detach()
                if self._clock() >= self._next_try:
                    try:
                        self._attach()
                    except (OSError, ProcessCaptureError) as exc:
                        log.warning("No se pudo volver a captar %s: %s", self.name, exc)
                if self._stream is None:
                    self._sleep(0.05)
                    self._silence()
                    continue
            try:
                blocks = self._stream.packets(0.05)
            except (OSError, ProcessCaptureError) as exc:
                log.warning("Se cortó la captura de %s, se vuelve a abrir: %s", self.name, exc)
                self._detach()
                continue
            for block in blocks:
                self._add(block[:, :2])                     # el máster; los auriculares van en los otros dos
            if blocks:
                self._last = self._clock()
            elif self._clock() - self._last > _IDLE_S:
                self._silence()
        data = np.concatenate(self._blocks)
        self._blocks = [data[frames:]] if len(data) > frames else []
        self._have = max(0, len(data) - frames)
        return data[:frames]

    def close(self) -> None:
        self._detach()
        if self._com:                    # soundcard no arranca en un hilo con COM ya iniciado
            self._com = False
            ctypes.windll.ole32.CoUninitialize()
