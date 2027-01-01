"""Base común de los programas de DJ (Rekordbox, Mixxx, Serato DJ, VirtualDJ).

Cada programa es un :class:`DjBackend` que sabe:

- si está abierto (`process_names`) y dónde está su biblioteca;
- abrir la biblioteca en SOLO LECTURA → :class:`InMemoryLibrary`;
- crear la fuente en vivo → :class:`DeckSource` (live/sources.py);
- leer la rejilla de beats de un tema a partir de la clave que deja la fuente en
  ``DeckState.track_path`` (ruta ANLZ en Rekordbox, ruta del audio en Serato y VirtualDJ,
  «mixxx:<id>» en Mixxx).

Regla común (CLAUDE.md §3): nunca se escribe en ningún archivo del programa de DJ; las
bases de datos se abren en solo lectura y, si se puede, sobre una copia temporal.
"""

from __future__ import annotations

import logging
import os
import shutil
import sqlite3
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from ..config import AppConfig
from ..library.anlz import BeatGrid
from ..library.memory_library import InMemoryLibrary
from ..library.rekordbox_db import LibraryError
from ..ui.i18n import tr

log = logging.getLogger(__name__)


class DjLibraryError(LibraryError):
    """No se pudo abrir la biblioteca del programa de DJ."""


@dataclass(frozen=True)
class Capabilities:
    """Qué datos da cada programa (para avisar en la ventana y en la web)."""
    track: bool = True              # tema cargado en cada deck
    bpm: bool = True
    position: bool = True           # posición exacta (False = estimada)
    fader: bool = True
    eq: bool = True
    gain: bool = True
    crossfader: bool = True
    calibration: bool = False       # necesita offsets y calibrar (solo Rekordbox)


class DjBackend:
    id: str = ""
    name: str = ""
    process_names: tuple[str, ...] = ()
    capabilities = Capabilities()

    def default_library_path(self, cfg: AppConfig) -> Path | None:
        return None

    def open_library(self, cfg: AppConfig) -> InMemoryLibrary:
        raise NotImplementedError

    def make_source(self, cfg: AppConfig, library: InMemoryLibrary | None):
        raise NotImplementedError

    def grid_reader(self, cfg: AppConfig, library: InMemoryLibrary) -> Callable[[Path], BeatGrid | None] | None:
        """Lector de rejillas para BeatGridCache (None = el de Rekordbox por ruta ANLZ)."""
        return None

    def read_track(self, cfg: AppConfig, key: str):
        """El tema con esta clave leído ahora de la base de datos del programa: el que se añade o se analiza con la
        app abierta. None si no está, o si el programa no lo necesita."""
        return None

    def grid_key(self, track) -> str | None:
        """Clave del tema en BeatGridCache (la misma que `DeckState.track_path` de este programa).
        Por defecto, la ruta del audio (Serato, VirtualDJ)."""
        return track.path or None


# --- utilidades comunes ---------------------------------------------------------------

def env_path(var: str, *parts: str) -> Path | None:
    base = os.environ.get(var)
    return Path(base, *parts) if base else None


def music_dir() -> Path:
    try:
        from ..paths import music_dir as _music
        return _music() or Path.home() / "Music"
    except Exception:  # noqa: BLE001
        return Path.home() / "Music"


def documents_dir() -> Path:
    try:
        from ..paths import documents_dir as _docs
        return _docs()
    except Exception:  # noqa: BLE001
        return Path.home() / "Documents"


def open_sqlite_readonly(path: Path, copy: bool = True) -> tuple[sqlite3.Connection, Path | None]:
    """Abre una base SQLite de otro programa sin poder escribir en ella.

    Con ``copy`` se trabaja sobre una copia temporal (con -wal/-shm), como master.db: ni un
    checkpoint puede tocar el original. Devuelve la conexión y la carpeta temporal (o None).
    """
    if not path.exists():
        raise DjLibraryError(tr("No existe {path}", path=path))
    tmp: Path | None = None
    target = path
    if copy:
        tmp = Path(tempfile.mkdtemp(prefix="mixreplay-db-"))
        target = tmp / path.name
        shutil.copy2(path, target)
        for ext in ("-wal", "-shm"):
            side = path.with_name(path.name + ext)
            if side.exists():
                shutil.copy2(side, target.with_name(target.name + ext))
        conn = sqlite3.connect(target)
    else:
        conn = sqlite3.connect(f"file:{target.as_posix()}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    return conn, tmp


def close_sqlite(conn: sqlite3.Connection, tmp: Path | None) -> None:
    try:
        conn.close()
    finally:
        if tmp is not None:
            shutil.rmtree(tmp, ignore_errors=True)


def columns(conn: sqlite3.Connection, table: str) -> set[str]:
    try:
        return {r[1] for r in conn.execute(f'PRAGMA table_info("{table}")')}
    except sqlite3.Error:
        return set()


def tables(conn: sqlite3.Connection) -> set[str]:
    return {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
