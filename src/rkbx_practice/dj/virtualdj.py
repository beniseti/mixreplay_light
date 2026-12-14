"""VirtualDJ: biblioteca de ``database.xml`` y datos en vivo por su OSC nativo.

- En vivo (decisión del usuario: OSC primero; si no basta, un plugin C++ del SDK 8): al conectar
  se envía ``/vdj/subscribe/deck/N/<vdjscript>`` por cada dato y VirtualDJ manda el valor cada vez
  que cambia al puerto de respuesta (``dj.virtualdj.reply_port``). Si un dato no llega, se
  pregunta con ``/vdj/query/…`` 10 veces por segundo. Los VDJScript de cada dato se pueden
  corregir en ``dj.virtualdj.scripts`` sin tocar el código. **Sin comprobar en real**: puerto,
  forma de las respuestas y si hace falta la licencia Pro.
- Biblioteca: ``Documentos\\VirtualDJ\\database.xml`` (un ``<Song FilePath>`` por tema;
  ``Scan Bpm`` = segundos por beat → BPM = 60 / valor; rejilla en ``<Poi Type="beatgrid" Pos>``),
  listas ``Playlists\\*.m3u`` y ``MyLists``/``Playlists`` ``*.vdjfolder``.
"""

from __future__ import annotations

import hashlib
import logging
import re
import socket
import threading
import time
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Callable

from ..config import AppConfig
from ..library.anlz import BeatGrid
from ..library.memory_library import InMemoryLibrary, file_key
from ..library.models import NodeKind, PlaylistNode, Track
from ..memory.deck_reader import ReadResult
from ..state import ConnectionMode, ConnectionStatus, DeckState, MixerState
from . import osc
from .base import Capabilities, DjBackend, DjLibraryError, documents_dir

log = logging.getLogger(__name__)

# dato → VDJScript (por deck salvo los globales)
DEFAULT_SCRIPTS = {
    "loaded": "loaded",
    "path": "get_filepath",
    "bpm": "get_bpm",
    "position": "get_position",          # 0..1
    "length": "get_songlength",          # segundos
    "play": "play",
    "fader": "level",
    "eq_high": "eq_high",
    "eq_mid": "eq_mid",
    "eq_low": "eq_low",
    "gain": "gain",
}
GLOBAL_SCRIPTS = {"crossfader": "crossfader"}


def _tid(path: str) -> str:
    return "v:" + hashlib.sha1((file_key(path) or "").encode("utf-8")).hexdigest()[:16]


class VdjLibrary(InMemoryLibrary):
    def __init__(self, tracks, nodes, contents, grids: dict[str, tuple[float, float, float]]):
        super().__init__(tracks, nodes, contents)
        self.grids = grids          # id → (primer beat s, periodo s, duración s)


def _float(v) -> float | None:
    try:
        return float(str(v).replace(",", ".")) if v not in (None, "") else None
    except ValueError:
        return None


def read_database_xml(path: Path) -> tuple[list[Track], dict[str, tuple[float, float, float]]]:
    tracks, grids = [], {}
    for _ev, el in ET.iterparse(path, events=("end",)):
        if el.tag != "Song":
            continue
        fpath = el.get("FilePath") or ""
        if not fpath:
            el.clear()
            continue
        tags = el.find("Tags")
        infos = el.find("Infos")
        scan = el.find("Scan")
        spb = _float(scan.get("Bpm")) if scan is not None else None
        bpm = round(60.0 / spb, 2) if spb else _float(tags.get("Bpm") if tags is not None else None)
        key = (scan.get("Key") if scan is not None else None) or (tags.get("Key") if tags is not None else None)
        length = _float(infos.get("SongLength")) if infos is not None else None
        tid = _tid(fpath)
        tracks.append(Track.build(id=tid, title=(tags.get("Title") if tags is not None else None) or Path(fpath).stem,
                                  artist=(tags.get("Author") if tags is not None else "") or "",
                                  path=fpath, bpm=bpm, key=key or None, duration_s=length))
        for poi in el.findall("Poi"):
            if (poi.get("Type") or "").lower() == "beatgrid" and spb:
                grids[tid] = (_float(poi.get("Pos")) or 0.0, spb, length or 600.0)
                break
        el.clear()
    return tracks, grids


def _list_paths(f: Path) -> list[str]:
    if f.suffix.lower() == ".m3u" or f.suffix.lower() == ".m3u8":
        return [line.strip() for line in f.read_text(encoding="utf-8", errors="replace").splitlines()
                if line.strip() and not line.startswith("#")]
    try:
        root = ET.parse(f).getroot()
    except ET.ParseError:
        return []
    return [s.get("path") or s.get("FilePath") or "" for s in root.iter() if s.tag.lower() == "song"]


def open_vdj_library(db: Path) -> VdjLibrary:
    if not db.exists():
        raise DjLibraryError(f"No existe {db}")
    tracks, grids = read_database_xml(db)
    by_key = {file_key(t.path): t.id for t in tracks}
    nodes: list[PlaylistNode] = []
    contents: dict[str, list[str]] = {}
    base = db.parent
    for top in ("Playlists", "MyLists"):
        root = base / top
        if not root.is_dir():
            continue
        nodes.append(PlaylistNode(top, top, NodeKind.FOLDER))
        for p in sorted(root.rglob("*")):
            rel = p.relative_to(root)
            nid = f"{top}/{rel.as_posix()}"
            parent = f"{top}/{rel.parent.as_posix()}" if rel.parent != Path(".") else top
            if p.is_dir():
                nodes.append(PlaylistNode(nid, p.name, NodeKind.FOLDER, parent))
            elif p.suffix.lower() in (".m3u", ".m3u8", ".vdjfolder"):
                nodes.append(PlaylistNode(nid, p.stem, NodeKind.PLAYLIST, parent))
                contents[nid] = [by_key[k] for k in (file_key(x) for x in _list_paths(p)) if k in by_key]
    log.info("Biblioteca de VirtualDJ: %d temas, %d listas", len(tracks), len(nodes))
    return VdjLibrary(tracks, nodes, contents, grids)


def vdj_grid(entry: tuple[float, float, float] | None) -> BeatGrid | None:
    if not entry:
        return None
    first, period, length = entry
    n = max(1, int((length + period - first) / period) + 1)
    times = [first + k * period for k in range(n)]
    return BeatGrid(times, [(k % 4) + 1 for k in range(n)], [])


# --- fuente en vivo por OSC ---------------------------------------------------------------

_DECK_RE = re.compile(r"deck/(\d+)/(.+)$")


class VirtualDjSource:
    STALE_S = 3.0
    QUERY_EVERY_S = 0.1

    def __init__(self, cfg: AppConfig, library: InMemoryLibrary | None,
                 sock: socket.socket | None = None, clock: Callable[[], float] = time.monotonic):
        self.cfg = cfg
        self.vcfg = cfg.dj.virtualdj
        self.library = library
        self.decks = cfg.rekordbox.decks
        self.scripts = {**DEFAULT_SCRIPTS, **{k: v for k, v in (self.vcfg.scripts or {}).items()
                                              if k in DEFAULT_SCRIPTS}}
        self.globals = {**GLOBAL_SCRIPTS, **{k: v for k, v in (self.vcfg.scripts or {}).items()
                                             if k in GLOBAL_SCRIPTS}}
        self._by_script = {v: k for k, v in self.scripts.items()}
        self._by_global = {v: k for k, v in self.globals.items()}
        self._sock = sock
        self._clock = clock
        self._lock = threading.Lock()
        self._values: dict[tuple[int, str], object] = {}
        self._seen: dict[tuple[int, str], float] = {}
        self._last_msg: float | None = None
        self._last_query = -1e9
        self._opened_at = 0.0
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self.version = None

    # --- red ---
    def _send(self, address: str) -> None:
        try:
            self._sock.sendto(osc.encode(address), (self.vcfg.osc_host, self.vcfg.osc_port))
        except OSError as exc:
            log.debug("OSC a VirtualDJ: %s", exc)

    def _addresses(self, verb: str) -> list[str]:
        out = [f"/vdj/{verb}/deck/{n}/{s}" for n in range(1, self.decks + 1) for s in self.scripts.values()]
        return out + [f"/vdj/{verb}/{s}" for s in self.globals.values()]

    def feed(self, packet: bytes) -> None:
        try:
            msgs = osc.decode(packet)
        except (ValueError, IndexError) as exc:
            log.debug("OSC no válido: %s", exc)
            return
        now = self._clock()
        with self._lock:
            for addr, args in msgs:
                value = args[0] if args else None
                path = re.sub(r"^/vdj/(query/|subscribe/)?", "", addr)
                m = _DECK_RE.search(path)
                if m:
                    key = (int(m.group(1)), self._by_script.get(m.group(2).replace("/", " ")))
                else:
                    key = (0, self._by_global.get(path.replace("/", " ")))
                if key[1] is None:
                    continue
                self._values[key] = value
                self._seen[key] = now
                self._last_msg = now

    def _listen(self) -> None:
        while not self._stop.is_set():
            try:
                data, _ = self._sock.recvfrom(65536)
            except socket.timeout:
                continue
            except OSError:
                break
            self.feed(data)

    def connect(self) -> ConnectionStatus:
        from ..live.sources import SourceError
        if self._sock is None:
            try:
                s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                s.bind(("127.0.0.1", self.vcfg.reply_port))
                s.settimeout(0.5)
            except OSError as exc:
                raise SourceError(f"No se puede escuchar el puerto {self.vcfg.reply_port} para VirtualDJ: {exc}") from exc
            self._sock = s
            self._stop.clear()
            self._thread = threading.Thread(target=self._listen, name="vdj-osc", daemon=True)
            self._thread.start()
        for a in self._addresses("subscribe"):
            self._send(a)
        self._opened_at = self._clock()
        return ConnectionStatus(
            ConnectionMode.FULL, None,
            f"OSC con VirtualDJ ({self.vcfg.osc_host}:{self.vcfg.osc_port}, respuestas en el "
            f"{self.vcfg.reply_port}). Si no llegan datos: en VirtualDJ, Opciones → OSC, activa el "
            "puerto y el de respuesta.", software="VirtualDJ")

    def _num(self, deck: int, name: str) -> float | None:
        v = self._values.get((deck, name))
        if isinstance(v, bool):
            return 1.0 if v else 0.0
        if isinstance(v, (int, float)):
            return float(v)
        if isinstance(v, str):
            try:
                return float(v.replace(",", ".").rstrip("%"))
            except ValueError:
                return {"on": 1.0, "true": 1.0, "off": 0.0, "false": 0.0}.get(v.strip().lower())
        return None

    def read(self) -> ReadResult:
        from ..live.sources import SourceError
        if self._sock is None:
            raise SourceError("No conectado")
        now = self._clock()
        errors: list[str] = []
        # Lo que no llega por suscripción se pregunta (10 veces por segundo)
        if now - self._last_query >= self.QUERY_EVERY_S:
            self._last_query = now
            for n in range(1, self.decks + 1):
                for name, script in self.scripts.items():
                    if now - self._seen.get((n, name), -1e9) > 1.0:
                        self._send(f"/vdj/query/deck/{n}/{script}")
            for name, script in self.globals.items():
                if now - self._seen.get((0, name), -1e9) > 1.0:
                    self._send(f"/vdj/query/{script}")
        with self._lock:
            if self._last_msg is not None and now - self._last_msg > self.STALE_S:
                errors.append("VirtualDJ ha dejado de responder por OSC (¿se ha cerrado?)")
            decks = []
            for n in range(1, self.decks + 1):
                path = self._values.get((n, "path"))
                path = path if isinstance(path, str) and path.strip() else None
                loaded = self._num(n, "loaded")
                if loaded == 0.0:
                    path = None
                frac, length = self._num(n, "position"), self._num(n, "length")
                pos = frac * length if frac is not None and length else None
                track = self.library.track_by_file_path(path) if (path and self.library) else None
                decks.append(DeckState(
                    deck=n, track_path=path, track_id=track.id if track else None,
                    bpm=self._num(n, "bpm") or None, position_s=pos, fader=self._num(n, "fader"),
                    eq_low=self._num(n, "eq_low"), eq_mid=self._num(n, "eq_mid"),
                    eq_high=self._num(n, "eq_high"), gain=self._num(n, "gain"),
                    playing=None if self._num(n, "play") is None else self._num(n, "play") > 0))
            xf = self._num(0, "crossfader") if self.cfg.mixer.crossfader_enabled else None
        return ReadResult(tuple(decks), MixerState(crossfader=xf), errors, len(self._values))

    def is_alive(self) -> bool:
        return self._sock is not None

    def close(self) -> None:
        self._stop.set()
        if self._sock is not None:
            try:
                self._sock.close()
            except OSError:
                pass
        self._sock = None


class VirtualDjBackend(DjBackend):
    id = "virtualdj"
    name = "VirtualDJ"
    process_names = ("virtualdj.exe", "virtualdj8.exe")
    capabilities = Capabilities()

    def default_library_path(self, cfg: AppConfig) -> Path | None:
        if cfg.dj.virtualdj.db_path:
            return Path(cfg.dj.virtualdj.db_path)
        return documents_dir() / "VirtualDJ" / "database.xml"

    def open_library(self, cfg: AppConfig) -> InMemoryLibrary:
        return open_vdj_library(self.default_library_path(cfg))

    def make_source(self, cfg: AppConfig, library: InMemoryLibrary | None):
        return VirtualDjSource(cfg, library)

    def grid_reader(self, cfg: AppConfig, library: InMemoryLibrary):
        grids = getattr(library, "grids", {})

        def reader(key):
            t = library.track_by_file_path(str(key))
            return vdj_grid(grids.get(t.id)) if t else None
        return reader
