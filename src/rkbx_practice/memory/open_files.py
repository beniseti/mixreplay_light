"""¿Qué programas tienen abierto un archivo? (Windows, Restart Manager; sin dependencias).

Mixxx mantiene abierto el audio de cada deck, así que sirve para saber cuál de dos temas que duran lo
mismo es el cargado. Solo se consulta: nunca se cierra ni se reinicia ningún programa. También
funciona con unidades de red. Cada consulta tarda ~40 ms: no llamarla desde el bucle en vivo.
"""

from __future__ import annotations

import ctypes
import sys


def users_of(path: str) -> set[int] | None:
    """Identificadores (pid) de los procesos que tienen `path` abierto; None si no se puede saber."""
    if sys.platform != "win32" or not path:
        return None
    from ctypes import wintypes as w

    class Unique(ctypes.Structure):
        _fields_ = [("pid", w.DWORD), ("started", w.FILETIME)]

    class Info(ctypes.Structure):
        _fields_ = [("process", Unique), ("app", w.WCHAR * 256), ("service", w.WCHAR * 64),
                    ("type", ctypes.c_int), ("status", w.ULONG), ("session", w.DWORD),
                    ("restartable", w.BOOL)]

    try:
        rm = ctypes.WinDLL("rstrtmgr")
    except OSError:
        return None
    handle = w.DWORD()
    if rm.RmStartSession(ctypes.byref(handle), 0, ctypes.create_unicode_buffer(33)):
        return None
    try:
        files = (w.LPCWSTR * 1)(str(path).replace("/", "\\"))
        if rm.RmRegisterResources(handle, 1, files, 0, None, 0, None):
            return None
        need, n, why = w.UINT(), w.UINT(32), w.DWORD()
        infos = (Info * 32)()
        if rm.RmGetList(handle, ctypes.byref(need), ctypes.byref(n), infos, ctypes.byref(why)):
            return None
        return {int(infos[i].process.pid) for i in range(n.value)}
    finally:
        rm.RmEndSession(handle)
