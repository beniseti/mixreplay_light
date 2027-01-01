"""Rekordbox: master.db (pyrekordbox) + lectura de memoria con offsets (lo de siempre)."""

from __future__ import annotations

from pathlib import Path

from ..config import AppConfig
from ..library.memory_library import InMemoryLibrary
from .base import Capabilities, DjBackend, env_path


class RekordboxBackend(DjBackend):
    id = "rekordbox"
    name = "Rekordbox"
    process_names = ("rekordbox.exe",)

    def grid_key(self, track):
        return track.analysis_path or None
    capabilities = Capabilities(calibration=True)

    def default_library_path(self, cfg: AppConfig) -> Path | None:
        if cfg.library.master_db_path:
            return Path(cfg.library.master_db_path)
        return env_path("APPDATA", "Pioneer", "rekordbox", "master.db")

    def open_library(self, cfg: AppConfig) -> InMemoryLibrary:
        from ..library.rekordbox_db import open_rekordbox_library
        return open_rekordbox_library(cfg.library)

    def read_track(self, cfg: AppConfig, key: str):
        from ..library.rekordbox_db import read_track
        return read_track(cfg.library, key)

    def make_source(self, cfg: AppConfig, library: InMemoryLibrary | None):
        from ..live.sources import MemorySource
        return MemorySource(cfg)
