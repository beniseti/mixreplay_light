"""Serato DJ: tema cargado por el historial y todo lo demás por su memoria.

Serato no tiene SDK ni salida de datos (docs/app/otros_programas_dj.md).

- **Tema cargado**: el historial. Serato DJ 4.x lo guarda en ``master.sqlite`` (``history_entry``: ``deck``,
  ``file_name``, ``location_id``, ``bpm``, ``key``, ``start_time``, ``end_time`` = −1/0 mientras sigue
  cargado). Se lee en solo lectura cada ``dj.serato.history_poll_ms``. Retraso ~1 s.
- **Posición, BPM, mandos, efectos y botones**: los controles de Serato, buscados por su nombre en su memoria
  (`serato_memory.py`, solo lectura). No hay que calibrar nada. Visto en real con Serato DJ Pro 5.2.0.646.
- **Si no se encuentran** (otra versión, permisos): la tabla calibrada de esa versión, si la hay
  (`memory_position.py`), y los mensajes MIDI de la controladora (dj/controllers.py; en Windows 10 el puerto
  suele tenerlo Serato). Sin tabla, la posición se ESTIMA contando el tiempo en play × el tempo del slider
  (``dj.serato.pitch_range_pct``): no ve loops, hot cues ni saltos.
- **Biblioteca**: 4.x ``master.sqlite`` (lectura por nombres de columna) o, si no, 3.x
  ``_Serato_/database V2`` + ``Subcrates``.
"""

from __future__ import annotations

import logging
import re
import sqlite3
import threading
import time
from dataclasses import replace
from pathlib import Path
from typing import Callable

from ..config import AppConfig
from ..library.memory_library import InMemoryLibrary, file_key
from ..library.models import NodeKind, PlaylistNode, Track
from ..memory.controls import apply_slots
from ..memory.deck_reader import ReadResult
from ..state import ConnectionMode, ConnectionStatus, DeckState, MixerState
from .base import (Capabilities, DjBackend, DjLibraryError, close_sqlite, columns, env_path,
                   music_dir, open_sqlite_readonly, tables)
from .controllers import ControllerState, profile
from .midi import MidiInput, MidiUnavailable
from .serato_memory import CHANNEL_FX, SeratoMemory, fx_slots
from ..ui.i18n import tr

log = logging.getLogger(__name__)


def default_db_path(cfg: AppConfig) -> Path | None:
    if cfg.dj.serato.db_path:
        return Path(cfg.dj.serato.db_path)
    for p in (env_path("APPDATA", "Serato", "Library", "master.sqlite"),
              env_path("LOCALAPPDATA", "Serato", "Library", "master.sqlite")):
        if p is not None and p.exists():
            return p
    return env_path("APPDATA", "Serato", "Library", "master.sqlite")


def default_v2_dir(cfg: AppConfig) -> Path:
    return Path(cfg.dj.serato.library_dir) if cfg.dj.serato.library_dir else music_dir() / "_Serato_"


def _pick(cols: set[str], *names: str) -> str | None:
    for n in names:
        if n in cols:
            return n
    return None


def _join_path(root: str | None, name: str | None) -> str:
    """Ruta completa a partir de ``location.path`` (raíz del disco) y ``file_name``."""
    name = (name or "").replace("\\", "/")
    if not root or re.match(r"^[a-zA-Z]:/", name) or name.startswith("/"):
        return name
    return root.replace("\\", "/").rstrip("/") + "/" + name.lstrip("/")


def open_serato4_library(path: Path, copy: bool = True) -> InMemoryLibrary:
    """Biblioteca de Serato 4 (master.sqlite), por nombres de columna: el esquema completo no
    está publicado y puede cambiar entre versiones. Lo que no se reconoce se ignora."""
    conn, tmp = open_sqlite_readonly(path, copy)
    try:
        have = tables(conn)
        table = next((t for t in ("asset", "track", "tracks", "media") if t in have), None)
        if table is None:
            raise DjLibraryError(tr("{path}: no se reconoce la tabla de temas (hay: {have})", path=path,
                                    have=", ".join(sorted(have))))
        cols = columns(conn, table)
        c_file = _pick(cols, "file_name", "path", "location")
        if c_file is None:
            raise DjLibraryError(tr("{path}: la tabla {table} no tiene ruta de archivo", path=path, table=table))
        c_title = _pick(cols, "name", "title")
        c_artist = _pick(cols, "artist")
        c_bpm = _pick(cols, "bpm")
        c_key = _pick(cols, "key")
        c_ms = _pick(cols, "length_ms")
        c_sec = _pick(cols, "length_sec", "length")
        c_loc = _pick(cols, "location_id")
        locs = {}
        if c_loc and "location" in have:
            locs = {r[0]: r[1] for r in conn.execute("SELECT id, path FROM location")}
        tracks = []
        for r in conn.execute(f'SELECT * FROM "{table}"'):
            fpath = _join_path(locs.get(r[c_loc]) if c_loc else None, r[c_file])
            if not fpath:
                continue
            dur = (r[c_ms] / 1000.0) if c_ms and r[c_ms] else (r[c_sec] if c_sec else None)
            tracks.append(Track.build(id=f"s4:{r['id']}", title=(r[c_title] if c_title else "") or Path(fpath).stem,
                                      artist=(r[c_artist] if c_artist else "") or "", path=fpath,
                                      bpm=r[c_bpm] if c_bpm else None, key=(r[c_key] if c_key else None) or None,
                                      duration_s=dur))
        nodes: list[PlaylistNode] = []
        contents: dict[str, list[str]] = {}
        crate_table = next((t for t in ("container", "crate", "crates") if t in have), None)
        if crate_table:
            ccols = columns(conn, crate_table)
            c_name = _pick(ccols, "name", "title")
            c_parent = _pick(ccols, "parent_id")
            link = next((t for t in have if t.startswith(crate_table) and t != crate_table
                         and _pick(columns(conn, t), "asset_id", "track_id")), None)
            if c_name and link:
                lcols = columns(conn, link)
                l_crate = _pick(lcols, f"{crate_table}_id", "container_id", "crate_id")
                l_track = _pick(lcols, "asset_id", "track_id")
                rows = conn.execute(f'SELECT * FROM "{crate_table}"').fetchall()
                ids = {r["id"] for r in rows}
                for r in rows:
                    parent = r[c_parent] if c_parent else None
                    nodes.append(PlaylistNode(f"c4:{r['id']}", r[c_name] or "?", NodeKind.PLAYLIST,
                                              f"c4:{parent}" if parent in ids else None))
                if l_crate and l_track:
                    for r in conn.execute(f'SELECT "{l_crate}", "{l_track}" FROM "{link}"'):
                        contents.setdefault(f"c4:{r[0]}", []).append(f"s4:{r[1]}")
    finally:
        close_sqlite(conn, tmp)
    log.info("Biblioteca de Serato 4: %d temas, %d crates", len(tracks), len(nodes))
    return InMemoryLibrary(tracks, nodes, contents)


# --- historial: tema cargado en cada deck ---------------------------------------------

class SeratoHistory:
    """Lee el historial de master.sqlite (solo lectura, sin copiar: se consulta a menudo)."""

    def __init__(self, path: Path, connect: Callable[[Path], sqlite3.Connection] | None = None):
        self.path = path
        self._connect = connect or (lambda p: sqlite3.connect(f"file:{p.as_posix()}?mode=ro",
                                                              uri=True, timeout=0.2))
        self._conn: sqlite3.Connection | None = None
        self._locs: dict[int, str] = {}

    def loaded(self) -> dict[int, dict]:
        """{deck: {"id", "path", "title", "artist", "bpm", "key"}} de los temas aún cargados en la
        última sesión del historial."""
        if self._conn is None:
            self._conn = self._connect(self.path)
            self._conn.row_factory = sqlite3.Row
            try:
                self._locs = {r[0]: r[1] for r in self._conn.execute("SELECT id, path FROM location")}
            except sqlite3.Error:
                self._locs = {}
        rows = self._conn.execute(
            "SELECT id, deck, file_name, location_id, name, artist, bpm, key, end_time FROM history_entry "
            "WHERE session_id = (SELECT MAX(id) FROM history_session) ORDER BY id").fetchall()
        out: dict[int, dict] = {}
        for r in rows:
            m = re.search(r"\d+", str(r["deck"] or ""))
            if not m:
                continue
            deck = int(m.group())
            if r["end_time"] in (None, -1, 0):
                loc = r["location_id"]
                if loc is not None and loc not in self._locs:
                    try:
                        row = self._conn.execute("SELECT path FROM location WHERE id = ?", (loc,)).fetchone()
                        self._locs[loc] = row[0] if row else None
                    except sqlite3.Error:
                        pass
                out[deck] = {"id": r["id"], "path": _join_path(self._locs.get(loc), r["file_name"]),
                             "title": r["name"] or "", "artist": r["artist"] or "",
                             "bpm": r["bpm"], "key": r["key"]}
            else:
                out.pop(deck, None)
        return out

    def close(self) -> None:
        if self._conn is not None:
            self._conn.close()
        self._conn = None


class _DeckClock:
    """Posición estimada de un deck: avanza en play según el tempo."""

    def __init__(self):
        self.entry_id = None
        self.position = 0.0
        self.presses_at_load = 0
        self.last_t: float | None = None
        self.mem_pos: float | None = None   # última posición leída de la memoria
        self.mem_t: float | None = None     # cuándo cambió por última vez


class SeratoSource:
    def __init__(self, cfg: AppConfig, library: InMemoryLibrary | None,
                 history: SeratoHistory | None = None,
                 midi_factory: Callable[[Callable], MidiInput] | None = None,
                 clock: Callable[[], float] = time.monotonic, memory: SeratoMemory | None = None):
        self.cfg = cfg
        self.scfg = cfg.dj.serato
        self.library = library
        self.decks = cfg.rekordbox.decks
        self._history = history
        self._midi_factory = midi_factory
        self._midi: MidiInput | None = None
        self.controls = ControllerState(profile(self.scfg.controller))
        self._clock = clock
        self._loaded: dict[int, dict] = {}
        self._last_poll = -1e9
        self._clocks = {n: _DeckClock() for n in range(1, self.decks + 1)}
        self._connected = False
        self.version = None
        self._mempos = None          # posición por memoria (si se ha calibrado; memory_position.py)
        self._last_named: ReadResult | None = None      # última lectura por el nombre de los controles
        self._memory = memory or SeratoMemory(SeratoBackend.process_names, self.decks, clock=clock)

    def connect(self) -> ConnectionStatus:
        from ..live.sources import SourceError
        if self._history is None:
            path = default_db_path(self.cfg)
            if path is None or not path.exists():
                raise SourceError(tr("No se encuentra el historial de Serato (master.sqlite de Serato DJ 4). "
                                     "Indícalo en dj.serato.db_path."))
            self._history = SeratoHistory(path)
        if self.scfg.memory_position and self._memory.connect():
            return self._connected_by_name()
        notes = []
        if self.scfg.controller_port:
            factory = self._midi_factory or (lambda cb: MidiInput(self.scfg.controller_port, cb))
            try:
                self._midi = factory(self.controls.feed)
                self._midi.open()
            except MidiUnavailable as exc:
                self._midi = None
                notes.append(tr("Sin mandos de la controladora: {error}", error=exc))
        self._connected = True
        exact = False
        if self.scfg.memory_position:
            from .memory_position import MemoryPosition
            if self._mempos is None:
                self._mempos = MemoryPosition("serato", SeratoBackend.process_names, self.decks)
            exact = self._mempos.connect()
            notes.append(tr("Controles de Serato: {controls}. Posición: {position}.", controls=self._memory.message,
                            position=self._mempos.message))
        mem_fields = {f for fs in self._mempos.fields.values() for f in fs} if exact else set()
        mixer = (tr("por la memoria") if "fader" in mem_fields else tr("por la controladora") if self._midi is not None
                 else tr("sin leer"))
        msg = tr("Serato: tema por el historial; fader y EQ {mixer}; posición {position}.", mixer=mixer,
                 position=tr("leída de la memoria") if "position" in mem_fields else tr("estimada (sin loops ni hot cues)"))
        # Qué da cada deck (Mixlight necesita posición exacta y fader, sección 19)
        deck_fields = tuple(
            (n, tuple(sorted({"track_path", "bpm"} | ({"fader", "eq_low", "eq_mid", "eq_high", "gain"}
                                                     if self._midi is not None else set())
                             | (set(self._mempos.fields.get(n, ())) if exact else set()))))
            for n in range(1, self.decks + 1))
        # Sin controladora sigue viendo qué tema se carga (tachado): no es el modo limitado
        return ConnectionStatus(ConnectionMode.FULL, self._mempos.version if exact else None,
                                " ".join([msg] + notes), software="Serato DJ", deck_fields=deck_fields,
                                offsets_from=self._mempos.from_version if exact else None)

    def _connected_by_name(self) -> ConnectionStatus:
        self._connected = True
        fields = tuple(sorted({"track_path", "bpm", "position", "fader", "eq_low", "eq_mid", "eq_high"}
                              | ({"gain", "color_fx"} if self._memory.pads() else set())))
        return ConnectionStatus(ConnectionMode.FULL, self._memory.version,
                                tr("Serato: tema por el historial; posición, mandos, efectos y botones leídos "
                                   "de Serato."),
                                software="Serato DJ",
                                deck_fields=tuple((n, fields) for n in range(1, self.decks + 1)))

    def _read_by_name(self, values: dict, errors: list[str]) -> ReadResult:
        """Una lectura con los controles de Serato por su nombre (serato_memory.py)."""
        pads = self._memory.pads()
        decks = []
        for n in range(1, self.decks + 1):
            v = lambda name, n=n: values.get((name, n - 1, 0, 0))      # noqa: E731
            controls = self._memory.deck_controls(values, n)
            pad = pads.get(n, {})
            deck = DeckState(deck=n, fader=v("upfader"), eq_low=v("deck_eq_level_lo"), eq_mid=v("deck_eq_level_mid"),
                             eq_high=v("deck_eq_level_hi"), gain=pad.get("gain"), color_fx=pad.get("color_fx"),
                             controls=controls)
            entry = self._loaded.get(n)
            if entry is not None and (controls is None or controls.status != 0):
                track = self._track(entry)
                deck = deck.with_(track_path=entry["path"] or f"serato:{entry['id']}",
                                  track_id=track.id if track else None,
                                  bpm=v("bpm") or (track.bpm if track else None) or entry.get("bpm"),
                                  position_s=v("playhead_position"), playing=bool(v("is_play")))
            decks.append(deck)
        xf = values.get(("crossfader", 0, 0, 0)) if self.cfg.mixer.crossfader_enabled else None
        kind = next((name for i, name in enumerate(CHANNEL_FX)
                     if (values.get(("channel_effects_select", 0, 0, i)) or 0) > 0), None)
        res = ReadResult(tuple(decks), MixerState(crossfader=xf, color_fx_type=kind), errors, len(self._loaded))
        return apply_slots(res, fx_slots(values))

    def _poll_history(self, now: float, errors: list[str]) -> None:
        if now - self._last_poll < self.scfg.history_poll_ms / 1000.0:
            return
        self._last_poll = now
        try:
            self._loaded = self._history.loaded()
        except sqlite3.Error as exc:
            errors.append(tr("Historial de Serato: {error}", error=exc))
            self._history.close()

    def _track(self, entry: dict) -> Track | None:
        lib = self.library
        if lib is None:
            return None
        t = lib.track_by_file_path(entry["path"])
        if t is None and entry.get("title"):
            title, artist = entry["title"].lower(), (entry.get("artist") or "").lower()
            t = next((x for x in lib.all_tracks()
                      if x.title.lower() == title and x.artist.lower() == artist), None)
        return t

    def read(self) -> ReadResult:
        from ..live.sources import SourceError
        if not self._connected:
            raise SourceError(tr("No conectado"))
        now = self._clock()
        errors: list[str] = []
        self._poll_history(now, errors)
        if self._memory.found_late:              # Serato se abrió después: al reconectar ya se usan
            raise SourceError(tr("Ya se pueden leer los controles de Serato"))
        values = self._memory.read() if self.scfg.memory_position else None
        if values is not None:
            self._last_named = self._read_by_name(values, errors)
            return self._last_named
        if self._last_named is not None:         # una lectura suelta que falla no pasa a la posición estimada
            if self._memory.active:
                return replace(self._last_named, errors=["Serato: lectura incompleta"])
            raise SourceError(tr("Serato se ha cerrado"))
        mem = self._mempos.read() if self._mempos is not None and self.scfg.memory_position else {}
        decks = []
        range_pct = self.scfg.pitch_range_pct
        for n in range(1, self.decks + 1):
            c = self._clocks[n]
            entry = self._loaded.get(n)
            m = mem.get(n, {})

            def ctl(name, m=m, n=n):
                """Mando del mezclador: de la memoria si está calibrado; si no, del MIDI."""
                return m[name] if name in m else self.controls.get(n, name)
            tempo = self.controls.get(n, "tempo")
            factor = 1.0 + (tempo or 0.0) * range_pct / 100.0
            if entry is None:
                c.entry_id, c.last_t = None, None
                decks.append(DeckState(deck=n, fader=ctl("fader"), eq_low=ctl("eq_low"), eq_mid=ctl("eq_mid"),
                                       eq_high=ctl("eq_high"), gain=ctl("gain")))
                continue
            presses = self.controls.presses(n)
            if c.entry_id != entry["id"]:
                c.entry_id, c.position, c.presses_at_load, c.last_t = entry["id"], 0.0, presses, now
                c.mem_pos = c.mem_t = None
            playing = (presses - c.presses_at_load) % 2 == 1 if self._midi is not None else None
            if playing and c.last_t is not None:
                c.position += (now - c.last_t) * factor
            c.last_t = now
            track = self._track(entry)
            base_bpm = (track.bpm if track and track.bpm else None) or entry.get("bpm")
            if "position" in m:                    # exacta (memoria): también vale para saber si suena
                if c.mem_pos is not None and abs(m["position"] - c.mem_pos) > 1e-3:
                    playing = True
                elif c.mem_pos is not None and c.mem_t is not None and now - c.mem_t > 0.3:
                    playing = False
                if c.mem_pos is None or abs(m["position"] - c.mem_pos) > 1e-3:
                    c.mem_pos, c.mem_t = m["position"], now
                c.position = m["position"]
            bpm = m.get("bpm") or (round(base_bpm * factor, 2) if base_bpm else None)
            decks.append(DeckState(
                deck=n, track_path=entry["path"] or f"serato:{entry['id']}",
                track_id=track.id if track else None,
                bpm=bpm,
                position_s=c.position if (self._midi is not None or "position" in m) else None,
                fader=ctl("fader"), eq_low=ctl("eq_low"), eq_mid=ctl("eq_mid"), eq_high=ctl("eq_high"),
                gain=ctl("gain"), playing=playing))
        xf = self.controls.get(0, "crossfader") if self.cfg.mixer.crossfader_enabled else None
        return ReadResult(tuple(decks), MixerState(crossfader=xf), errors, len(self._loaded))

    def is_alive(self) -> bool:
        return self._connected

    def close(self) -> None:
        if self._midi is not None:
            self._midi.close()
        if self._history is not None:
            self._history.close()
        self._midi = None
        if self._mempos is not None:
            self._mempos.close()
        self._memory.close()
        self._last_named = None
        self._connected = False


class SeratoBackend(DjBackend):
    id = "serato"
    name = "Serato DJ"
    process_names = ("serato dj pro.exe", "serato dj lite.exe", "serato dj.exe")
    capabilities = Capabilities(position=False)

    def default_library_path(self, cfg: AppConfig) -> Path | None:
        return default_db_path(cfg)

    def open_library(self, cfg: AppConfig) -> InMemoryLibrary:
        path = default_db_path(cfg)
        errors = []
        if path is not None and path.exists():
            try:
                return open_serato4_library(path, cfg.dj.serato.copy_before_open)
            except (DjLibraryError, sqlite3.Error) as exc:
                errors.append(str(exc))
                log.warning("Biblioteca de Serato 4 no reconocida: %s; se prueba la de Serato 3", exc)
        v2 = default_v2_dir(cfg)
        try:
            from .serato_files import open_serato_v2
            return open_serato_v2(v2)
        except (OSError, ValueError) as exc:
            errors.append(str(exc))
        raise DjLibraryError(tr("No se pudo abrir la biblioteca de Serato: {error}", error="; ".join(errors)))

    def make_source(self, cfg: AppConfig, library: InMemoryLibrary | None):
        return SeratoSource(cfg, library)

    def grid_reader(self, cfg: AppConfig, library: InMemoryLibrary):
        def reader(key):
            # Rejilla en las etiquetas GEOB del archivo (Serato BeatGrid): pendiente. Sin rejilla
            # los cortes y bass swaps se guardan sin «a tiempo» / compás.
            return None
        return reader


__all__ = ["SeratoBackend", "SeratoSource", "SeratoHistory", "open_serato4_library", "file_key"]


def calibration_track_set(cfg: AppConfig, library=None, history: "SeratoHistory | None" = None):
    """Para calibrar: el tema de cada deck sale del historial de Serato (no hay que escribirlo)."""
    from ..offset_detect.tracks import CalTrack, TrackSet, catalog_from_library
    catalog = catalog_from_library(library)
    if history is None:
        path = default_db_path(cfg)
        if path is None or not Path(path).exists():
            return TrackSet(catalog) if catalog else None
        history = SeratoHistory(Path(path))
    by_name = {(t.title.lower(), t.artist.lower()): t for t in catalog}

    def auto(deck: int):
        entry = history.loaded().get(deck)
        if not entry or not entry.get("title"):
            return None
        key = (str(entry["title"]).lower(), str(entry.get("artist") or "").lower())
        if key in by_name:
            return by_name[key]
        try:
            bpm = float(entry.get("bpm") or 0.0)
        except (TypeError, ValueError):
            bpm = 0.0
        if not 20.0 <= bpm <= 400.0:          # sin BPM no sirve: se pregunta
            return None
        return CalTrack(str(entry["title"]), str(entry.get("artist") or ""), bpm, "", f"serato:{entry.get('id')}")
    return TrackSet(catalog, auto=auto)
