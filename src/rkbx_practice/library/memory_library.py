"""Biblioteca en memoria: base común para master.db y para el formato JSON.

La biblioteca se carga una vez (snapshot) y luego se consulta sin tocar la BD.
"""

from __future__ import annotations

import json
from pathlib import Path

from .anlz_path import normalize_anlz_key
from .models import NodeKind, PlaylistNode, Track


def file_key(path: str | None) -> str | None:
    """Ruta de un archivo de audio normalizada para comparar (barras, mayúsculas, file://)."""
    if not path:
        return None
    p = str(path).strip()
    if p.lower().startswith("file://"):
        from urllib.parse import unquote
        p = unquote(p[7:]).lstrip("/") if p[7:].lstrip("/")[1:2] == ":" else unquote(p[7:])
    p = p.replace("\\", "/").lower()
    while "//" in p:
        p = p.replace("//", "/")
    return p


class InMemoryLibrary:
    def __init__(self, tracks: list[Track], nodes: list[PlaylistNode],
                 playlist_tracks: dict[str, list[str]]):
        self._tracks: dict[str, Track] = {t.id: t for t in tracks}
        self._nodes: dict[str, PlaylistNode] = {}
        self._playlist_tracks = playlist_tracks
        # Carpeta `share` de Rekordbox (para resolver rutas ANLZ relativas).
        self.share_dir: Path | None = None
        # Programa de DJ del que sale (dj/: "rekordbox", "mixxx"…; None = JSON / demo)
        self.dj_backend: str | None = None
        self.error = ""                # por qué está vacía: no se pudo leer la del programa de DJ
        self._roots: list[PlaylistNode] = []
        for n in nodes:
            n.children = []
            self._nodes[n.id] = n
        for n in nodes:
            parent = self._nodes.get(n.parent_id) if n.parent_id else None
            (parent.children if parent else self._roots).append(n)
        self._by_anlz: dict[str, str] = {}
        self._by_file: dict[str, str] = {}
        self.changes = 0               # sube cada vez que se corrige un tema (update_track)
        for t in tracks:
            key = normalize_anlz_key(t.analysis_path)
            if key:
                self._by_anlz[key] = t.id
            fkey = file_key(t.path)
            if fkey:
                self._by_file.setdefault(fkey, t.id)

    def add_track(self, track: Track) -> None:
        """Añade un tema que el programa de DJ tiene cargado y que aún no estaba en su biblioteca."""
        self._tracks.setdefault(track.id, track)
        fkey = file_key(track.path)
        if fkey:
            self._by_file.setdefault(fkey, track.id)

    def update_track(self, track: Track) -> None:
        """Pone un tema nuevo, o los datos nuevos de uno que ya estaba (analizado con la app abierta)."""
        self._tracks[track.id] = track
        for index, key in ((self._by_anlz, normalize_anlz_key(track.analysis_path)),
                           (self._by_file, file_key(track.path))):
            if key:
                index[key] = track.id
        self.changes += 1

    def live_path(self, track: Track) -> str | None:
        """Ruta de análisis entera, como la da la memoria de Rekordbox (en master.db va sin la carpeta `share`)."""
        p = track.analysis_path
        if not p or self.share_dir is None or ":" in p:
            return p or None
        return f"{self.share_dir.as_posix()}/{p.lstrip('/')}"

    # --- LibrarySource -------------------------------------------------
    def tree(self) -> list[PlaylistNode]:
        return self._roots

    def node(self, node_id: str) -> PlaylistNode | None:
        return self._nodes.get(str(node_id))

    def track(self, track_id: str) -> Track | None:
        return self._tracks.get(str(track_id))

    def all_tracks(self) -> list[Track]:
        return list(self._tracks.values())

    def tracks_of(self, node_id: str) -> list[Track]:
        node = self.node(node_id)
        if node is None:
            raise KeyError(f"No existe la carpeta/playlist {node_id}")
        seen: set[str] = set()
        result: list[Track] = []
        for _, n in node.walk():
            if n.kind == NodeKind.FOLDER:
                continue
            for tid in self._playlist_tracks.get(n.id, []):
                if tid in seen:
                    continue
                t = self._tracks.get(tid)
                if t is not None:
                    seen.add(tid)
                    result.append(t)
        return result

    def track_by_analysis_path(self, path: str | None) -> Track | None:
        key = normalize_anlz_key(path)
        if not key:
            return None
        tid = self._by_anlz.get(key)
        return self._tracks.get(tid) if tid else None

    def track_by_file_path(self, path: str | None) -> Track | None:
        """Tema por la ruta de su archivo de audio (Serato, VirtualDJ, Mixxx)."""
        key = file_key(path)
        if not key:
            return None
        tid = self._by_file.get(key)
        if tid is None and key[1:2] == ":":
            # Ruta con letra de unidad contra una guardada sin ella (Serato)
            rest = key[2:].lstrip("/")
            tid = self._by_file.get(rest) or self._by_file.get("/" + rest)
        if tid is None and ":" not in key[:3]:
            # Serato guarda rutas sin la letra de unidad: se compara por el final
            tail = "/" + key.lstrip("/")
            for k, v in self._by_file.items():
                if k.endswith(tail):
                    tid = v
                    break
        return self._tracks.get(tid) if tid else None

    # --- Serialización (exportar/importar snapshot) --------------------
    def to_dict(self) -> dict:
        nodes = []
        for root in self._roots:
            for _, n in root.walk():
                nodes.append({
                    "id": n.id, "name": n.name, "kind": n.kind.value,
                    "parent_id": n.parent_id,
                    "track_ids": self._playlist_tracks.get(n.id, []),
                })
        return {"tracks": [t.to_dict() for t in self._tracks.values()], "playlists": nodes}

    def save_json(self, path: str | Path) -> None:
        Path(path).write_text(json.dumps(self.to_dict(), ensure_ascii=False, indent=2),
                              encoding="utf-8")

    @classmethod
    def from_dict(cls, data: dict) -> "InMemoryLibrary":
        tracks = [
            Track.build(id=t["id"], title=t.get("title", ""), artist=t.get("artist", ""),
                        path=t.get("path", ""), bpm=t.get("bpm"), key=t.get("key"),
                        duration_s=t.get("duration_s"), analysis_path=t.get("analysis_path"))
            for t in data.get("tracks", [])
        ]
        nodes, contents = [], {}
        for p in data.get("playlists", []):
            nodes.append(PlaylistNode(id=str(p["id"]), name=p["name"],
                                      kind=NodeKind(p.get("kind", "playlist")),
                                      parent_id=str(p["parent_id"]) if p.get("parent_id") else None))
            contents[str(p["id"])] = [str(x) for x in p.get("track_ids", [])]
        return cls(tracks, nodes, contents)

    @classmethod
    def load_json(cls, path: str | Path) -> "InMemoryLibrary":
        return cls.from_dict(json.loads(Path(path).read_text(encoding="utf-8")))
