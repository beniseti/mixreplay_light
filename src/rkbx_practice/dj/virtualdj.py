"""VirtualDJ: biblioteca de ``database.xml`` y datos en vivo por su OSC nativo.

- En vivo (decisión del usuario: OSC primero; si no basta, un plugin C++ del SDK 8): al conectar
  se envía ``/vdj/subscribe/deck/N/<vdjscript>`` por cada dato y VirtualDJ manda el valor cada vez
  que cambia al puerto de respuesta (``dj.virtualdj.reply_port``). Si un dato no llega, se
  pregunta con ``/vdj/query/…`` 10 veces por segundo. Los VDJScript de cada dato se pueden
  corregir en ``dj.virtualdj.scripts`` sin tocar el código. VirtualDJ trae el OSC apagado: hay que
  poner ``oscPort`` y ``oscPortBack`` en sus opciones y **hace falta su licencia Pro** (lista oficial
  de opciones). Las respuestas están sin comprobar en real.
- Biblioteca: ``database.xml`` de su carpeta (registro ``HKCU\\Software\\VirtualDJ\\HomeFolder``; visto
  en real en ``%LOCALAPPDATA%\\VirtualDJ``, antes Documentos) **y uno por cada disco con música**
  (``Z:\\VirtualDJ\\database.xml``). Un ``<Song FilePath>`` por tema; ``Bpm`` (en ``Scan`` y en ``Tags``) =
  segundos por beat → BPM = 60 / valor; primer beat en ``Scan Phase`` si VirtualDJ lo ha analizado
  (``Scan Version``) o en ``<Poi Type="beatgrid" Pos>``. Listas ``Playlists\\*.m3u`` y
  ``MyLists``/``Playlists`` ``*.vdjfolder``.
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
from .base import Capabilities, DjBackend, DjLibraryError, documents_dir, env_path
from ..ui.i18n import tr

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


def _bpm(v: float | None) -> float | None:
    """VirtualDJ guarda segundos por beat (0,387 = 155 BPM); por si acaso, un valor grande ya es BPM."""
    if not v or v <= 0:
        return None
    return round(60.0 / v, 2) if v < 5 else round(v, 2)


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
        bpm = _bpm(spb) or _bpm(_float(tags.get("Bpm")) if tags is not None else None)
        key = (scan.get("Key") if scan is not None else None) or (tags.get("Key") if tags is not None else None)
        length = _float(infos.get("SongLength")) if infos is not None else None
        tid = _tid(fpath)
        tracks.append(Track.build(id=tid, title=(tags.get("Title") if tags is not None else None) or Path(fpath).stem,
                                  artist=(tags.get("Author") if tags is not None else "") or "",
                                  path=fpath, bpm=bpm, key=key or None, duration_s=length))
        # Sin `Version` no lo ha analizado VirtualDJ: son datos de las etiquetas, con Phase = 0
        if spb and scan.get("Version") and scan.get("Phase") is not None:
            grids[tid] = (_float(scan.get("Phase")) or 0.0, spb, length or 600.0)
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


def vdj_home() -> Path:
    """Carpeta de datos de VirtualDJ: la que dice el registro de Windows o las habituales."""
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\VirtualDJ") as key:
            home = Path(str(winreg.QueryValueEx(key, "HomeFolder")[0]))
            if home.is_dir():
                return home
    except (ImportError, OSError):
        pass
    docs = documents_dir() / "VirtualDJ"
    local = env_path("LOCALAPPDATA", "VirtualDJ")
    return local if local is not None and local.is_dir() and not docs.is_dir() else docs


def _drive_roots() -> list[Path]:
    import sys
    if sys.platform != "win32":
        return []
    import ctypes
    k32 = ctypes.windll.kernel32
    mask = k32.GetLogicalDrives()
    roots = [f"{chr(65 + i)}:\\" for i in range(26) if mask >> i & 1]
    return [Path(r) for r in roots if k32.GetDriveTypeW(r) in (2, 3, 4)]      # extraíble, fijo o de red


def vdj_databases(home: Path, roots: list[Path] | None = None, wait_s: float = 2.0) -> list[Path]:
    """Los ``database.xml`` que existen: el de su carpeta y el de cada disco. Un disco de red caído
    tarda mucho en contestar: se mira cada uno en un hilo y no se espera más de `wait_s`."""
    cands = [home / "database.xml"] + [r / "VirtualDJ" / "database.xml"
                                       for r in (_drive_roots() if roots is None else roots)]
    found: dict[Path, bool] = {}

    def look(p: Path) -> None:
        try:
            found[p] = p.is_file()
        except OSError:
            found[p] = False
    threads = [threading.Thread(target=look, args=(p,), daemon=True) for p in cands]
    for t in threads:
        t.start()
    end = time.monotonic() + wait_s
    for t in threads:
        t.join(max(0.0, end - time.monotonic()))
    return [p for p in dict.fromkeys(cands) if found.get(p)]


def open_vdj_library(db: Path, home: Path | None = None, others: list[Path] | None = None) -> VdjLibrary:
    """Biblioteca de `db` y de los demás discos (`others`). Las listas salen de `home`."""
    if not db.exists():
        raise DjLibraryError(tr("No existe {db}", db=db))
    return _build_library([db, *(others or [])], home or db.parent)


def _build_library(dbs: list[Path], base: Path) -> VdjLibrary:
    tracks, grids = [], {}
    seen: set[str] = set()
    for db in dbs:
        try:
            more, more_grids = read_database_xml(db)
        except (ET.ParseError, OSError) as exc:          # VirtualDJ lo está escribiendo, disco caído…
            log.warning("VirtualDJ: no se pudo leer %s: %s", db, exc)
            continue
        tracks += [t for t in more if t.id not in seen]
        seen.update(t.id for t in more)
        grids.update({k: v for k, v in more_grids.items() if k not in grids})
    by_key = {file_key(t.path): t.id for t in tracks}
    nodes: list[PlaylistNode] = []
    contents: dict[str, list[str]] = {}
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
    ANSWER_S = 1.5         # al conectar: sin ninguna respuesta en este tiempo, el OSC está apagado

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
                raise SourceError(tr("No se puede escuchar el puerto {reply_port} para VirtualDJ: {error}", reply_port=self.vcfg.reply_port, error=exc)) from exc
            self._sock = s
            self._stop.clear()
            self._thread = threading.Thread(target=self._listen, name="vdj-osc", daemon=True)
            self._thread.start()
        for a in self._addresses("subscribe"):
            self._send(a)
        self._opened_at = self._clock()
        if self._thread is not None and not self._answers():
            self.close()
            raise SourceError(
                tr("VirtualDJ no envía datos. En VirtualDJ, Ajustes → Opciones: oscPort = {osc_port} y "
                   "oscPortBack = {reply_port} (VirtualDJ pide su licencia Pro para esto: con una LE no "
                   "contesta)", osc_port=self.vcfg.osc_port, reply_port=self.vcfg.reply_port))
        return ConnectionStatus(
            ConnectionMode.FULL, None,
            tr("OSC con VirtualDJ ({osc_host}:{osc_port}, respuestas en el {reply_port}).", osc_host=self.vcfg.osc_host, osc_port=self.vcfg.osc_port, reply_port=self.vcfg.reply_port), software="VirtualDJ")

    def _answers(self) -> bool:
        end = time.monotonic() + self.ANSWER_S
        while time.monotonic() < end:
            for script in ("get_bpm", "get_position"):
                self._send(f"/vdj/query/deck/1/{script}")
            time.sleep(0.1)
            if self._last_msg is not None:
                return True
        return False

    def _track(self, path: str | None) -> Track | None:
        """Tema de la biblioteca; si es nuevo (VirtualDJ aún no lo ha guardado) se añade por su ruta."""
        if not path or self.library is None:
            return None
        track = self.library.track_by_file_path(path)
        if track is None:
            track = Track.build(id=_tid(path), title=Path(path.replace("\\", "/")).stem, path=path)
            self.library.add_track(track)
        return track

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
            raise SourceError(tr("No conectado"))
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
                errors.append(tr("VirtualDJ ha dejado de responder por OSC (¿se ha cerrado?)"))
            decks = []
            for n in range(1, self.decks + 1):
                path = self._values.get((n, "path"))
                path = path if isinstance(path, str) and path.strip() else None
                loaded = self._num(n, "loaded")
                if loaded == 0.0:
                    path = None
                frac, length = self._num(n, "position"), self._num(n, "length")
                pos = frac * length if frac is not None and length else None
                track = self._track(path)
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
        home = vdj_home()
        return next(iter(vdj_databases(home)), home / "database.xml")

    def open_library(self, cfg: AppConfig) -> InMemoryLibrary:
        if cfg.dj.virtualdj.db_path:
            return open_vdj_library(Path(cfg.dj.virtualdj.db_path))
        # Recién instalado puede no haber ninguno: biblioteca vacía (los temas se añaden al cargarlos)
        home = vdj_home()
        dbs = vdj_databases(home)
        if not dbs:
            log.warning("VirtualDJ aún no ha guardado su biblioteca (%s)", home)
        return _build_library(dbs, home)

    def make_source(self, cfg: AppConfig, library: InMemoryLibrary | None):
        return VirtualDjSource(cfg, library)

    def grid_reader(self, cfg: AppConfig, library: InMemoryLibrary):
        grids = getattr(library, "grids", {})

        def reader(key):
            t = library.track_by_file_path(str(key))
            return vdj_grid(grids.get(t.id)) if t else None
        return reader
