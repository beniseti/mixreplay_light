"""¿Se puede grabar el sonido del programa de DJ tal como está puesto ahora? Solo mira, no cambia nada.

Un programa que abre la controladora en **modo exclusivo** (Rekordbox lo hace con la DDJ-FLX4 y parecidas) se la
queda para él y Windows no deja grabar lo que sale por ahí (error 0x8889000A). Windows dice en qué salidas tiene
sonido abierto cada programa, así que se sabe al empezar a grabar, antes de que suene nada:

- ``SHARED``: tiene abierta alguna salida que se puede grabar (con PC MASTER OUT, los altavoces del PC).
- ``EXCLUSIVE``: todas las que tiene abiertas son en modo exclusivo. La sesión se quedaría sin audio.
- ``None``: no se sabe (programa cerrado, ASIO, que no aparece en ninguna salida, o Windows no contesta). Entonces
  lo descubre la ventana cuando un deck suena y no llega nada.
"""

from __future__ import annotations

import ctypes
import logging
import sys
from ctypes import POINTER, byref, c_int, c_int64, c_uint32, c_void_p

from .process_capture import _ICLIENT, ProcessCaptureError, _call, _check, _guid

log = logging.getLogger(__name__)

SHARED, EXCLUSIVE = "shared", "exclusive"

_CLSID_ENUMERATOR = "bcde0395-e52f-467c-8e3d-c4579291692e"
_IENUMERATOR = "a95664d2-9614-4f35-a746-de8db63617e6"
_ISESSIONS = "77aa99a0-1bd6-484f-8bc7-2c654c9a9b6f"
_ISESSION2 = "bfb7ff88-7239-4fc9-8fa2-07c950be9c6d"
_DEVICE_IN_USE = 0x8889000A
_ACTIVE = 1                     # AudioSessionStateActive


def output_mode(processes, outputs=None, family=None) -> str | None:
    """Cómo saca el sonido el programa con esos ejecutables. `outputs` y `family` se sustituyen en las pruebas."""
    if outputs is None and sys.platform != "win32":
        return None
    try:
        pids = (family or _family)(processes)
        if not pids:
            return None
        busy = [exclusive for owners, exclusive in (outputs or _outputs)() if owners & pids]
    except (OSError, ProcessCaptureError) as exc:
        log.info("No se pudo mirar por dónde saca el sonido: %s", exc)
        return None
    if not busy:
        return None
    return EXCLUSIVE if all(busy) else SHARED


def _family(processes) -> set[int]:
    """El programa y los procesos que ha abierto él (la captura también los incluye)."""
    from ..dj.processes import _windows_processes
    wanted, running = {n.lower() for n in processes}, _windows_processes()
    pids = {pid for name, pid, _parent in running if name in wanted}
    while more := {pid for _name, pid, parent in running if parent in pids} - pids:
        pids |= more
    return pids


def _outputs() -> list[tuple[set[int], bool]]:
    """De cada salida conectada: los procesos que la tienen sonando y si está en modo exclusivo."""
    ole = ctypes.windll.ole32
    started = ole.CoInitializeEx(None, 0) >= 0      # si el hilo ya tenía COM de otra forma, sirve igual
    held: list = []                                 # objetos COM que soltar, del último al primero

    def get(ptr, index: int, *args) -> c_void_p:
        out = c_void_p()
        _check(_call(ptr, index, *args, (POINTER(c_void_p), byref(out))), "salidas de audio")
        held.append(out)
        return out

    def activate(device, iid: str) -> c_void_p:
        g = _guid(iid)
        return get(device, 3, (c_void_p, ctypes.addressof(g)), (c_uint32, 23), (c_void_p, None))

    def number(ptr, index: int) -> int:
        n = c_uint32()
        _check(_call(ptr, index, (POINTER(c_uint32), byref(n))), "salidas de audio")
        return n.value

    def owners(device) -> set[int]:
        sessions, pids = get(activate(device, _ISESSIONS), 5), set()
        for i in range(number(sessions, 3)):
            session = get(sessions, 4, (c_int, i))
            if number(session, 3) != _ACTIVE:
                continue
            g = _guid(_ISESSION2)
            pids.add(number(get(session, 0, (c_void_p, ctypes.addressof(g))), 14))
        return pids

    def exclusive(device) -> bool:
        client, fmt = activate(device, _ICLIENT), c_void_p()
        _check(_call(client, 8, (POINTER(c_void_p), byref(fmt))), "salidas de audio")
        try:                                        # abrirla compartida, sin llegar a usarla
            hr = _call(client, 3, (c_int, 0), (c_uint32, 0), (c_int64, 0), (c_int64, 0), (c_void_p, fmt),
                       (c_void_p, None))
        finally:
            ole.CoTaskMemFree(fmt)
        return hr & 0xFFFFFFFF == _DEVICE_IN_USE

    try:
        clsid, iid, enum = _guid(_CLSID_ENUMERATOR), _guid(_IENUMERATOR), c_void_p()
        _check(ole.CoCreateInstance(byref(clsid), None, 23, byref(iid), byref(enum)), "salidas de audio")
        held.append(enum)
        devices, found = get(enum, 3, (c_int, 0), (c_uint32, 1)), []       # salidas, solo las conectadas
        for i in range(number(devices, 3)):
            device = get(devices, 4, (c_uint32, i))
            try:
                if pids := owners(device):
                    found.append((pids, exclusive(device)))
            except ProcessCaptureError as exc:                              # se desconecta mientras se mira
                log.info("Salida de audio sin leer: %s", exc)
        return found
    finally:
        for ptr in reversed(held):
            _call(ptr, 2)
        if started:
            ole.CoUninitialize()
