"""Mixxx: biblioteca de ``mixxxdb.sqlite`` y datos en vivo de un mapeo propio por MIDI.

- Biblioteca (solo lectura, sobre una copia): tablas ``library``, ``track_locations``,
  ``Playlists`` (``hidden`` 0 = normales; 1 Auto DJ y 2 historial no se muestran),
  ``PlaylistTracks``, ``crates`` y ``crate_tracks``. Rejilla: BLOB ``beats`` en protobuf
  (``BeatGrid-2.0``: BPM + primer beat; ``BeatMap-1.0``: lista de beats; src/proto/beats.proto
  de Mixxx). Sin frases (Mixxx no las analiza) y el compás se cuenta desde el primer beat.
- En vivo: el mapeo ``dj/mixxx_mapping/MixReplay.js`` (cargado en Mixxx en un puerto MIDI virtual,
  p. ej. loopMIDI «MixReplay») envía cada 20 ms el estado de cada deck (dj/mixxx_protocol.py).
  En Mixxx 2.5 el mapeo no sabe qué tema hay cargado: se identifica por duración + BPM del archivo
  + tonalidad (``MixxxMatcher``); en 2.7 llegan además título y artista.
"""

from __future__ import annotations

import logging
import struct
import threading
import time
from pathlib import Path
from typing import Callable

from ..config import AppConfig
from ..library.anlz import BeatGrid
from ..library.memory_library import InMemoryLibrary
from ..library.models import NodeKind, PlaylistNode, Track
from ..memory.deck_reader import ReadResult
from ..state import ConnectionMode, ConnectionStatus, DeckState, MixerState
from .base import (Capabilities, DjBackend, DjLibraryError, close_sqlite, columns, env_path,
                   open_sqlite_readonly, tables)
from .midi import MidiInput, MidiUnavailable
from .mixxx_protocol import MixxxDeckData, parse
from ..ui.i18n import tr

log = logging.getLogger(__name__)

# ChromaticKey de Mixxx (key_id) → nombre que entiende library/camelot.parse_key
KEY_NAMES = {1: "C", 2: "Db", 3: "D", 4: "Eb", 5: "E", 6: "F", 7: "F#", 8: "G", 9: "Ab", 10: "A",
             11: "Bb", 12: "B", 13: "Cm", 14: "C#m", 15: "Dm", 16: "Ebm", 17: "Em", 18: "Fm",
             19: "F#m", 20: "Gm", 21: "G#m", 22: "Am", 23: "Bbm", 24: "Bm"}

TRACK_PREFIX = "mixxx:"


# --- protobuf mínimo (sin dependencia) -------------------------------------------------

def _varint(buf: bytes, i: int) -> tuple[int, int]:
    shift = v = 0
    while True:
        b = buf[i]
        i += 1
        v |= (b & 0x7F) << shift
        if not b & 0x80:
            return v, i
        shift += 7


def pb_fields(buf: bytes) -> list[tuple[int, object]]:
    """(número de campo, valor) de un mensaje protobuf: int, float (64 bits) o bytes."""
    out, i = [], 0
    while i < len(buf):
        key, i = _varint(buf, i)
        num, wt = key >> 3, key & 7
        if wt == 0:
            v, i = _varint(buf, i)
        elif wt == 1:
            v = struct.unpack_from("<d", buf, i)[0]
            i += 8
        elif wt == 2:
            n, i = _varint(buf, i)
            v = bytes(buf[i:i + n])
            i += n
        elif wt == 5:
            v = struct.unpack_from("<f", buf, i)[0]
            i += 4
        else:
            raise ValueError(f"tipo protobuf {wt} no admitido")
        out.append((num, v))
    return out


def _first(fields_: list[tuple[int, object]], num: int, default=None):
    for n, v in fields_:
        if n == num:
            return v
    return default


def decode_beats(blob: bytes | None, version: str | None, sample_rate: float | None,
                 duration_s: float | None) -> BeatGrid | None:
    """BLOB ``library.beats`` → BeatGrid (tiempos en segundos; compás contado desde el 1.er beat)."""
    if not blob or not sample_rate:
        return None
    sr = float(sample_rate)
    try:
        if version and version.startswith("BeatMap"):
            frames = []
            for n, v in pb_fields(blob):
                if n == 1 and isinstance(v, bytes):
                    beat = pb_fields(v)
                    if _first(beat, 2, 1) != 0:          # enabled (por defecto sí)
                        frames.append(int(_first(beat, 1, 0)))
            times = [f / sr for f in sorted(frames)]
        else:
            f = pb_fields(blob)
            bpm_msg = _first(f, 1)
            first_msg = _first(f, 2)
            bpm = _first(pb_fields(bpm_msg), 1) if isinstance(bpm_msg, bytes) else None
            first = _first(pb_fields(first_msg), 1, 0) if isinstance(first_msg, bytes) else 0
            if not bpm or bpm <= 0:
                return None
            start = int(first) / sr
            period = 60.0 / float(bpm)
            end = (duration_s or 600.0) + period
            n = max(1, int((end - start) / period) + 1)
            times = [start + k * period for k in range(n)]
    except (ValueError, IndexError, struct.error) as exc:
        log.warning("Rejilla de Mixxx ilegible: %s", exc)
        return None
    if not times:
        return None
    return BeatGrid(times, [(k % 4) + 1 for k in range(len(times))], [])


# --- biblioteca --------------------------------------------------------------------------

class MixxxLibrary(InMemoryLibrary):
    """Biblioteca de Mixxx con lo necesario para reconocer el tema cargado."""

    def __init__(self, tracks, nodes, contents, key_ids: dict[str, int], db_path: Path):
        super().__init__(tracks, nodes, contents)
        self.key_ids = key_ids
        self.db_path = db_path


def default_db_path() -> Path | None:
    return env_path("LOCALAPPDATA", "Mixxx", "mixxxdb.sqlite")


def open_mixxx_library(path: Path, copy: bool = True) -> MixxxLibrary:
    conn, tmp = open_sqlite_readonly(path, copy)
    try:
        have = tables(conn)
        if "library" not in have:
            raise DjLibraryError(tr("{path} no parece una biblioteca de Mixxx (falta la tabla library)", path=path))
        lib_cols = columns(conn, "library")
        deleted = "AND (l.mixxx_deleted IS NULL OR l.mixxx_deleted = 0)" if "mixxx_deleted" in lib_cols else ""
        key_id = "l.key_id" if "key_id" in lib_cols else "NULL"
        rows = conn.execute(
            f"SELECT l.id, l.title, l.artist, l.bpm, l.key, {key_id} AS key_id, l.duration, "
            f"tl.location AS path FROM library l LEFT JOIN track_locations tl ON tl.id = l.location "
            f"WHERE 1=1 {deleted}").fetchall()
        tracks, key_ids = [], {}
        for r in rows:
            kid = int(r["key_id"] or 0)
            key = KEY_NAMES.get(kid) or (r["key"] or None)
            tracks.append(Track.build(id=r["id"], title=r["title"] or Path(r["path"] or "").stem,
                                      artist=r["artist"] or "", path=r["path"] or "",
                                      bpm=r["bpm"] or None, key=key, duration_s=r["duration"]))
            key_ids[str(r["id"])] = kid
        nodes: list[PlaylistNode] = []
        contents: dict[str, list[str]] = {}
        if "Playlists" in have:
            nodes.append(PlaylistNode("pl", "Playlists", NodeKind.FOLDER))
            for p in conn.execute("SELECT id, name FROM Playlists WHERE hidden = 0 ORDER BY position, name"):
                nid = f"pl:{p['id']}"
                nodes.append(PlaylistNode(nid, p["name"] or "?", NodeKind.PLAYLIST, "pl"))
                contents[nid] = [str(t[0]) for t in conn.execute(
                    "SELECT track_id FROM PlaylistTracks WHERE playlist_id = ? ORDER BY position", (p["id"],))]
        if "crates" in have:
            nodes.append(PlaylistNode("cr", "Crates", NodeKind.FOLDER))
            for c in conn.execute("SELECT id, name FROM crates ORDER BY name"):
                nid = f"cr:{c['id']}"
                nodes.append(PlaylistNode(nid, c["name"] or "?", NodeKind.PLAYLIST, "cr"))
                contents[nid] = [str(t[0]) for t in conn.execute(
                    "SELECT track_id FROM crate_tracks WHERE crate_id = ?", (c["id"],))]
    finally:
        close_sqlite(conn, tmp)
    log.info("Biblioteca de Mixxx: %d temas, %d listas", len(tracks), len(nodes))
    return MixxxLibrary(tracks, nodes, contents, key_ids, path)


def read_mixxx_grid(db_path: Path, track_id: str) -> BeatGrid | None:
    import sqlite3
    try:
        conn = sqlite3.connect(f"file:{Path(db_path).as_posix()}?mode=ro", uri=True, timeout=1.0)
        try:
            row = conn.execute("SELECT beats, beats_version, samplerate, duration FROM library WHERE id = ?",
                               (int(track_id),)).fetchone()
        finally:
            conn.close()
    except (sqlite3.Error, ValueError) as exc:
        log.warning("No se pudo leer la rejilla de Mixxx (%s): %s", track_id, exc)
        return None
    return decode_beats(row[0], row[1], row[2], row[3]) if row else None


class MixxxMatcher:
    """Reconoce el tema cargado: ruta o título+artista si llegan (Mixxx 2.7); si no, duración +
    BPM del archivo + tonalidad. Con varios que encajan (visto en real: muchos temas duran lo mismo y casi
    ninguno tiene BPM en Mixxx) manda el archivo que Mixxx tiene abierto (`is_open`, si se da) y, si no se
    sabe, el que dure exactamente lo mismo. Si aún hay varios temas distintos, no elige ninguno."""

    NEAR_S = 1.5          # la duración guardada de un MP3 puede no ser la real: solo vale si está abierto
    MAX_CHECKS = 40

    def __init__(self, library: InMemoryLibrary | None,
                 is_open: Callable[[str], bool | None] | None = None):
        self.library = library
        self.is_open = is_open

    def _opened(self, cands: list[Track], d: MixxxDeckData) -> list[Track]:
        if self.is_open is None:
            return []
        near = sorted(cands, key=lambda t: abs(t.duration_s - d.duration_s))[:self.MAX_CHECKS]
        return [t for t in near if t.path and self.is_open(t.path)]

    def match(self, d: MixxxDeckData, text: dict[str, str]) -> Track | None:
        lib = self.library
        if lib is None or not d.loaded:
            return None
        if text.get("location"):
            t = lib.track_by_file_path(text["location"])
            if t:
                return t
        cands = [t for t in lib.all_tracks()
                 if t.duration_s is not None and abs(t.duration_s - d.duration_s) <= 0.02]
        if d.file_bpm:
            cands = [t for t in cands if t.bpm is None or abs(t.bpm - d.file_bpm) <= 0.02]
        title = (text.get("title") or "").strip().lower()
        if title:
            by_title = [t for t in (cands or lib.all_tracks()) if t.title.strip().lower() == title]
            artist = (text.get("artist") or "").strip().lower()
            if artist:
                by_title = [t for t in by_title if t.artist.strip().lower() == artist] or by_title
            if by_title:
                cands = by_title
        keys = getattr(lib, "key_ids", {})
        if len(cands) > 1 and d.key_id:
            cands = [t for t in cands if keys.get(t.id) in (None, 0, d.key_id)] or cands
        if not cands and not text:
            cands = self._opened([t for t in lib.all_tracks() if t.duration_s is not None
                                  and abs(t.duration_s - d.duration_s) <= self.NEAR_S], d)
        elif len(cands) > 1:
            cands = self._opened(cands, d) or cands
        if len(cands) > 1:
            cands = [t for t in cands if t.duration_s is not None
                     and abs(t.duration_s - d.duration_s) <= 0.001] or cands
        if not cands:
            return None
        names = {(t.title.lower(), t.artist.lower()) for t in cands}
        if len(names) > 1:
            log.info("Mixxx: %d temas encajan con el deck %d; no se elige ninguno", len(cands), d.deck)
            return None
        return cands[0]


# --- fuente en vivo ----------------------------------------------------------------------

class MixxxSource:
    """DeckSource que escucha el mapeo de MixReplay en Mixxx."""

    STALE_S = 3.0      # sin mensajes en este tiempo: el mapeo no está activo o Mixxx se cerró

    def __init__(self, cfg: AppConfig, library: InMemoryLibrary | None,
                 midi_factory: Callable[[Callable], MidiInput] | None = None,
                 clock: Callable[[], float] = time.monotonic):
        self.cfg = cfg
        self.decks = cfg.rekordbox.decks
        self.matcher = MixxxMatcher(library)
        self._midi_factory = midi_factory or (lambda cb: MidiInput(cfg.dj.mixxx.midi_port, cb))
        self._midi: MidiInput | None = None
        self._clock = clock
        self._lock = threading.Lock()
        self._data: dict[int, MixxxDeckData] = {}
        self._text: dict[int, dict[str, str]] = {}
        self._track: dict[int, tuple[tuple, Track | None]] = {}
        self._last_msg: float | None = None
        self._opened_at = 0.0
        self.version = "Mixxx"

    def feed(self, data: list[int]) -> None:
        """Un mensaje MIDI (en el hilo de MIDI)."""
        msg = parse(data)
        if msg is None:
            return
        kind, value = msg
        with self._lock:
            self._last_msg = self._clock()
            if kind == "deck":
                prev = self._data.get(value.deck)
                if prev is None or prev.loaded != value.loaded or \
                        abs(prev.duration_s - value.duration_s) > 0.001:
                    self._text.pop(value.deck, None)       # tema nuevo: el texto anterior ya no vale
                self._data[value.deck] = value
            else:
                deck, tkind, text = value
                self._text.setdefault(deck, {})[tkind] = text
                self._track.pop(deck, None)

    def connect(self) -> ConnectionStatus:
        from .. import live  # noqa: F401  (para SourceError)
        from ..live.sources import SourceError
        try:
            self._midi = self._midi_factory(self.feed)
            port = self._midi.open()
        except MidiUnavailable as exc:
            raise SourceError(str(exc)) from exc
        self._opened_at = self._clock()
        return ConnectionStatus(
            ConnectionMode.FULL, None,
            tr("Escuchando el mapeo de MixReplay en «{port}». Si no llegan datos: en Mixxx, Preferencias → "
               "Controladores → ese puerto → mapeo «MixReplay» activado.", port=port), software="Mixxx")

    def _deck_state(self, n: int) -> DeckState:
        d = self._data.get(n)
        if d is None or not d.loaded:
            return DeckState(deck=n, fader=d.volume if d else None,
                             eq_low=d.eq_low if d else None, eq_mid=d.eq_mid if d else None,
                             eq_high=d.eq_high if d else None, gain=d.gain if d else None)
        text = self._text.get(n, {})
        sig = (round(d.duration_s, 3), d.file_bpm, d.key_id, tuple(sorted(text.items())))
        cached = self._track.get(n)
        if cached is None or cached[0] != sig:
            cached = (sig, self.matcher.match(d, text))
            self._track[n] = cached
        track = cached[1]
        key = f"{TRACK_PREFIX}{track.id}" if track else f"{TRACK_PREFIX}?{n}:{sig[0]}:{sig[1]}"
        return DeckState(deck=n, track_path=key, track_id=track.id if track else None,
                         bpm=d.bpm or None, position_s=d.position_s, fader=d.volume,
                         eq_low=d.eq_low, eq_mid=d.eq_mid, eq_high=d.eq_high, gain=d.gain,
                         color_fx=d.filter, playing=d.playing)

    def read(self) -> ReadResult:
        from ..live.sources import SourceError
        if self._midi is None:
            raise SourceError(tr("No conectado"))
        with self._lock:
            now = self._clock()
            errors = []
            # Mientras no llega nada (mapeo sin activar) no es un error: el estado ya lo explica.
            if self._last_msg is not None and now - self._last_msg > self.STALE_S:
                self._data.clear()
                errors.append(tr("Mixxx ha dejado de enviar datos (¿se ha cerrado?)"))
            decks = tuple(self._deck_state(n) for n in range(1, self.decks + 1))
            xf = next((d.crossfader for d in self._data.values()), None)
            mixer = MixerState(crossfader=xf if self.cfg.mixer.crossfader_enabled else None)
        return ReadResult(decks, mixer, errors, len(self._data))

    def is_alive(self) -> bool:
        return self._midi is not None and self._midi.is_open()

    def close(self) -> None:
        if self._midi is not None:
            self._midi.close()
        self._midi = None


class MixxxBackend(DjBackend):
    id = "mixxx"
    name = "Mixxx"
    process_names = ("mixxx.exe", "mixxx")
    capabilities = Capabilities()

    def default_library_path(self, cfg: AppConfig) -> Path | None:
        return Path(cfg.dj.mixxx.db_path) if cfg.dj.mixxx.db_path else default_db_path()

    def open_library(self, cfg: AppConfig) -> InMemoryLibrary:
        path = self.default_library_path(cfg)
        if path is None or not path.exists():
            raise DjLibraryError(tr("No se encuentra la biblioteca de Mixxx ({path}). Indícala en dj.mixxx.db_path.", path=path or 'mixxxdb.sqlite'))
        return open_mixxx_library(path, cfg.dj.mixxx.copy_before_open)

    def make_source(self, cfg: AppConfig, library: InMemoryLibrary | None):
        if getattr(cfg.dj.mixxx, "live_source", "memory") == "midi":
            return MixxxSource(cfg, library)
        from .mixxx_memory import MixxxMemorySource
        return MixxxMemorySource(cfg, library)

    def grid_key(self, track):
        return f"{TRACK_PREFIX}{track.id}"

    def grid_reader(self, cfg: AppConfig, library: InMemoryLibrary):
        db = getattr(library, "db_path", None) or self.default_library_path(cfg)

        def reader(key) -> BeatGrid | None:
            key = str(key)
            if not key.startswith(TRACK_PREFIX) or key.startswith(TRACK_PREFIX + "?") or db is None:
                return None
            return read_mixxx_grid(db, key[len(TRACK_PREFIX):])
        return reader


def mapping_dir() -> Path:
    return Path(__file__).with_name("mixxx_mapping")


def install_mapping(target: Path | None = None) -> list[Path]:
    """Copia el mapeo a la carpeta de controladores del usuario de Mixxx
    (%LOCALAPPDATA%\\Mixxx\\controllers). Es nuestra carpeta de mapeos: no toca nada más."""
    import shutil
    target = target or env_path("LOCALAPPDATA", "Mixxx", "controllers")
    if target is None:
        raise DjLibraryError(tr("No se sabe dónde está la carpeta de mapeos de Mixxx"))
    target.mkdir(parents=True, exist_ok=True)
    out = []
    for f in sorted(mapping_dir().iterdir()):
        if f.suffix in (".xml", ".js"):
            shutil.copy2(f, target / f.name)
            out.append(target / f.name)
    return out
