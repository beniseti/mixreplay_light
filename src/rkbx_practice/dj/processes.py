"""Nombres de los procesos abiertos (para saber qué programa de DJ está en marcha).

En Windows con la API de instantáneas de procesos (ctypes, sin dependencias); en otros
sistemas, /proc (solo sirve para pruebas).
"""

from __future__ import annotations

import ctypes
import os
import sys
from pathlib import Path


def find_pid(names) -> int | None:
    """Proceso abierto con uno de esos ejecutables. Si hay varios (un programa que se lanza a sí mismo), el
    padre: captar su sonido incluye a los hijos."""
    if sys.platform != "win32":
        return None
    wanted = {n.lower() for n in names}
    found = {pid: parent for name, pid, parent in _windows_processes() if name in wanted}
    return next((pid for pid, parent in found.items() if parent not in found), None)


def running_process_names() -> set[str]:
    """Nombres de ejecutable en minúsculas (``rekordbox.exe``, ``mixxx.exe``…)."""
    if sys.platform == "win32":
        try:
            return _windows()
        except Exception:  # noqa: BLE001
            return set()
    names: set[str] = set()
    proc = Path("/proc")
    if proc.is_dir():
        for d in proc.iterdir():
            if d.name.isdigit():
                try:
                    names.add((d / "comm").read_text().strip().lower())
                except OSError:
                    pass
    return names


def _windows() -> set[str]:  # pragma: no cover - solo Windows
    return {name for name, _pid, _parent in _windows_processes()}


def _windows_processes() -> list[tuple[str, int, int]]:  # pragma: no cover - solo Windows
    """(ejecutable en minúsculas, pid, pid del padre) de cada proceso."""
    from ctypes import wintypes

    TH32CS_SNAPPROCESS = 0x2

    class PROCESSENTRY32W(ctypes.Structure):
        _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD),
                    ("th32ProcessID", wintypes.DWORD), ("th32DefaultHeapID", ctypes.c_size_t),
                    ("th32ModuleID", wintypes.DWORD), ("cntThreads", wintypes.DWORD),
                    ("th32ParentProcessID", wintypes.DWORD), ("pcPriClassBase", ctypes.c_long),
                    ("dwFlags", wintypes.DWORD), ("szExeFile", ctypes.c_wchar * 260)]

    k32 = ctypes.windll.kernel32  # type: ignore[attr-defined]
    k32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    snap = k32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
    found: list[tuple[str, int, int]] = []
    entry = PROCESSENTRY32W()
    entry.dwSize = ctypes.sizeof(PROCESSENTRY32W)
    try:
        ok = k32.Process32FirstW(snap, ctypes.byref(entry))
        while ok:
            found.append((entry.szExeFile.lower(), entry.th32ProcessID, entry.th32ParentProcessID))
            ok = k32.Process32NextW(snap, ctypes.byref(entry))
    finally:
        k32.CloseHandle(snap)
    return found


__all__ = ["find_pid", "running_process_names"]
_ = os
