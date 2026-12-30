"""Programas de DJ compatibles (Rekordbox, Mixxx, Serato DJ, VirtualDJ). Ver dj/base.py.

``dj.software`` en config.json: ``auto`` (por defecto) usa el programa que esté abierto; si no hay
ninguno, el último que se usó (``dj.last_used``) o Rekordbox.
"""

from __future__ import annotations

import logging
from typing import Callable

from ..config import AppConfig
from .base import Capabilities, DjBackend, DjLibraryError

log = logging.getLogger(__name__)


def _registry() -> dict[str, DjBackend]:
    from .mixxx import MixxxBackend
    from .rekordbox import RekordboxBackend
    from .serato import SeratoBackend
    from .virtualdj import VirtualDjBackend
    return {b.id: b for b in (RekordboxBackend(), MixxxBackend(), SeratoBackend(), VirtualDjBackend())}


BACKENDS: dict[str, DjBackend] = {}


def all_backends() -> dict[str, DjBackend]:
    if not BACKENDS:
        BACKENDS.update(_registry())
    return BACKENDS


def get_backend(backend_id: str) -> DjBackend:
    try:
        return all_backends()[backend_id]
    except KeyError as exc:
        raise ValueError(f"Programa de DJ desconocido: {backend_id}") from exc


def detect_running(lister: Callable[[], set[str]] | None = None) -> list[DjBackend]:
    """Programas de DJ abiertos ahora mismo (por nombre de proceso)."""
    if lister is None:
        from .processes import running_process_names
        lister = running_process_names
    names = lister()
    return [b for b in all_backends().values() if any(p in names for p in b.process_names)]


def detect_installed(cfg: AppConfig) -> list[DjBackend]:
    """Programas de DJ con biblioteca en este PC (su archivo de biblioteca existe)."""
    found = []
    for b in all_backends().values():
        try:
            path = b.default_library_path(cfg)
        except Exception:  # noqa: BLE001
            path = None
        if path is not None and path.exists():
            found.append(b)
    return found


def no_dj_program(cfg: AppConfig, lister: Callable[[], set[str]] | None = None) -> bool:
    """En «auto», no hay ningún programa de DJ abierto ni instalado: no se sabe cuál usa."""
    return cfg.dj.software == "auto" and not detect_running(lister) and not detect_installed(cfg)


def detect_for_profile(cfg: AppConfig, lister: Callable[[], set[str]] | None = None) -> tuple[list[str], list[str]]:
    """(abiertos, instalados) por id, para proponer el programa en el perfil del usuario."""
    running = [b.id for b in detect_running(lister)]
    installed = [b.id for b in detect_installed(cfg) if b.id not in running]
    return running, installed


def resolve_backend(cfg: AppConfig, lister: Callable[[], set[str]] | None = None) -> DjBackend:
    """El programa de DJ que usa la app con esta configuración."""
    choice = cfg.dj.software
    if choice != "auto":
        return get_backend(choice)
    running = detect_running(lister)
    if running:
        if len(running) > 1:
            log.info("Hay varios programas de DJ abiertos (%s): se usa %s",
                     ", ".join(b.name for b in running), running[0].name)
        return running[0]
    if cfg.dj.last_used and cfg.dj.last_used in all_backends():
        return get_backend(cfg.dj.last_used)
    installed = [b.id for b in detect_installed(cfg)]       # la primera vez y sin ninguno abierto
    return get_backend(installed[0] if installed and "rekordbox" not in installed else "rekordbox")


def remember(cfg: AppConfig, backend: DjBackend) -> None:
    """Guarda en config.local.json el último programa usado (para «auto» sin ninguno abierto)."""
    if cfg.dj.last_used == backend.id:
        return
    cfg.dj.last_used = backend.id
    if cfg.source_path is None:
        return
    try:
        from ..config import save_value
        save_value(cfg.source_path, ["dj", "last_used"], backend.id)
    except Exception:  # noqa: BLE001
        log.debug("No se pudo guardar dj.last_used", exc_info=True)


__all__ = ["Capabilities", "DjBackend", "DjLibraryError", "all_backends", "get_backend",
           "detect_running", "no_dj_program", "resolve_backend", "remember"]
