"""Archivos de Serato DJ 3.x: ``_Serato_/database V2`` y ``_Serato_/Subcrates/*.crate``.

Formato (documentado por Holzhaus/serato-tags y serato-tools, MIT): bloques ``etiqueta(4 bytes)
+ longitud(4 bytes, big endian) + datos``. Las etiquetas que empiezan por ``o`` contienen más
bloques; las de ``t`` y ``p`` son texto UTF-16BE; ``u`` entero sin signo de 4 bytes; ``b`` 1 byte.
En la base: un ``otrk`` por tema con ``pfil`` (ruta sin letra de unidad), ``tsng`` (título),
``tart`` (artista), ``tbpm``, ``tkey``, ``tlen`` («04:13.45»). En una crate: ``otrk`` → ``ptrk``.
Nombre de la crate = nombre del archivo; ``%%`` separa las subcrates («Padre%%Hija.crate»).
"""

from __future__ import annotations

import hashlib
import struct
from pathlib import Path

from ..library.memory_library import InMemoryLibrary, file_key
from ..library.models import NodeKind, PlaylistNode, Track
from ..ui.i18n import tr


def iter_blocks(buf: bytes):
    i = 0
    while i + 8 <= len(buf):
        tag = buf[i:i + 4].decode("latin-1")
        (n,) = struct.unpack_from(">I", buf, i + 4)
        yield tag, buf[i + 8:i + 8 + n]
        i += 8 + n


def _value(tag: str, data: bytes):
    if tag[0] in "tp":
        return data.decode("utf-16-be", "replace").rstrip("\x00")
    if tag[0] == "u" and len(data) == 4:
        return struct.unpack(">I", data)[0]
    if tag[0] == "b" and len(data) == 1:
        return data[0]
    return data


def parse_record(data: bytes) -> dict[str, object]:
    return {tag: _value(tag, d) for tag, d in iter_blocks(data)}


def parse_length(text: str | None) -> float | None:
    if not text:
        return None
    try:
        parts = [float(p) for p in str(text).replace(",", ".").split(":")]
    except ValueError:
        return None
    total = 0.0
    for p in parts:
        total = total * 60 + p
    return total or None


def _track_id(path: str) -> str:
    return "s:" + hashlib.sha1((file_key(path) or "").encode("utf-8")).hexdigest()[:16]


def read_database_v2(path: Path) -> list[Track]:
    tracks = []
    for tag, data in iter_blocks(path.read_bytes()):
        if tag != "otrk":
            continue
        r = parse_record(data)
        fpath = str(r.get("pfil") or "")
        if not fpath:
            continue
        bpm = r.get("tbpm")
        try:
            bpm_f = float(str(bpm).replace(",", ".")) if bpm else None
        except ValueError:
            bpm_f = None
        tracks.append(Track.build(id=_track_id(fpath), title=str(r.get("tsng") or Path(fpath).stem),
                                  artist=str(r.get("tart") or ""), path=fpath, bpm=bpm_f,
                                  key=str(r.get("tkey") or "") or None,
                                  duration_s=parse_length(r.get("tlen"))))
    return tracks


def read_crate(path: Path) -> list[str]:
    paths = []
    for tag, data in iter_blocks(path.read_bytes()):
        if tag == "otrk":
            p = parse_record(data).get("ptrk")
            if p:
                paths.append(str(p))
    return paths


def open_serato_v2(serato_dir: Path) -> InMemoryLibrary:
    db = serato_dir / "database V2"
    if not db.exists():
        raise FileNotFoundError(tr("No existe {db}", db=db))
    tracks = read_database_v2(db)
    by_key = {file_key(t.path): t.id for t in tracks}
    nodes: list[PlaylistNode] = []
    contents: dict[str, list[str]] = {}
    sub = serato_dir / "Subcrates"
    if sub.is_dir():
        seen: set[str] = set()
        for f in sorted(sub.glob("*.crate")):
            parts = f.stem.split("%%")
            for depth in range(len(parts)):
                nid = "crate:" + "%%".join(parts[:depth + 1])
                if nid in seen:
                    continue
                seen.add(nid)
                parent = "crate:" + "%%".join(parts[:depth]) if depth else None
                nodes.append(PlaylistNode(nid, parts[depth], NodeKind.PLAYLIST, parent))
            nid = "crate:" + f.stem
            ids = []
            for p in read_crate(f):
                tid = by_key.get(file_key(p))
                if tid is None:            # ruta con otra forma: se compara por el final
                    tail = "/" + (file_key(p) or "").lstrip("/")
                    tid = next((v for k, v in by_key.items() if k and k.endswith(tail)), None)
                if tid:
                    ids.append(tid)
            contents[nid] = ids
        # Una crate con subcrates incluye también los temas de sus subcrates (tracks_of recorre
        # los hijos de un nodo PLAYLIST igual que los de una carpeta).
    return InMemoryLibrary(tracks, nodes, contents)
