"""Biblioteca de Rekordbox: master.db (solo lectura), ANLZ y normalización Camelot."""

from __future__ import annotations

from pathlib import Path

from ..config import AppConfig
from .camelot import Camelot, KeyRelation, parse_key, relation
from .memory_library import InMemoryLibrary
from .models import LibrarySource, NodeKind, PlaylistNode, Track, find_node_by_name, normalize_bpm

__all__ = [
    "Camelot", "KeyRelation", "parse_key", "relation", "InMemoryLibrary", "LibrarySource",
    "NodeKind", "PlaylistNode", "Track", "find_node_by_name", "normalize_bpm", "load_library",
]


def load_library(cfg: AppConfig, json_path: str | Path | None = None) -> InMemoryLibrary:
    """Carga la biblioteca desde un JSON exportado o desde el programa de DJ (dj/: master.db de
    Rekordbox, mixxxdb.sqlite, Serato, database.xml de VirtualDJ)."""
    if json_path:
        return InMemoryLibrary.load_json(json_path)
    from ..dj import remember, resolve_backend
    backend = resolve_backend(cfg)
    lib = backend.open_library(cfg)
    lib.dj_backend = backend.id
    remember(cfg, backend)
    return lib
