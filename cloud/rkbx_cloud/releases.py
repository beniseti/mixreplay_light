"""Instaladores publicados: cuál es el último de cada edición (la app se actualiza con él).

Publicar una versión es copiar a ``DOWNLOADS_DIR`` el ``.exe`` y su ``.sha256.txt`` (los hace ``packaging/build.bat``). Un
instalador sin esa suma, o que no coincide con ella, no se ofrece: aún se está copiando, o es de otra versión.
"""

from __future__ import annotations

import hashlib
import re
import threading
from pathlib import Path
from urllib.parse import urlsplit

from .settings import Settings

PREFIX = {"full": "MixReplay-Completo-Setup-", "mixreplay": "MixReplay-Setup-", "mixlight": "Mixlight-Setup-"}
_VERSION = re.compile(r"^\d{1,4}(?:\.\d{1,4}){1,3}$")
_sums: dict[tuple, str] = {}
_lock = threading.Lock()


def _key(version: str) -> tuple[int, ...]:
    parts = [int(x) for x in version.split(".")]
    return tuple(parts + [0] * (4 - len(parts)))


def _sha256(path: Path) -> str:
    st = path.stat()
    key = (str(path), st.st_size, st.st_mtime_ns)
    with _lock:                                                             # una sola vez por archivo
        if key not in _sums:
            h = hashlib.sha256()
            with path.open("rb") as f:
                for block in iter(lambda: f.read(1 << 20), b""):
                    h.update(block)
            _sums[key] = h.hexdigest()
        return _sums[key]


def _published(path: Path) -> str | None:
    """Su SHA-256, si coincide con el del ``.sha256.txt`` de al lado."""
    try:
        said = path.with_name(path.name + ".sha256.txt").read_text(encoding="ascii", errors="replace").split()
        return said[0].lower() if said and said[0].lower() == _sha256(path) else None
    except OSError:
        return None


def latest(s: Settings, edition: str) -> dict | None:
    """``{version, url, name, size, sha256}`` del último instalador de una edición."""
    prefix, folder = PREFIX.get(edition), Path(s.downloads_dir)
    if not prefix or not folder.is_dir():
        return None
    found = [(v, p) for p in folder.glob(prefix + "*.exe") if _VERSION.match(v := p.name[len(prefix):-4])]
    for version, path in sorted(found, key=lambda x: _key(x[0]), reverse=True):
        if sha := _published(path):
            return {"version": version, "name": path.name, "size": path.stat().st_size, "sha256": sha,
                    "url": f"{s.base_url.rstrip('/')}/descargas/{path.name}"}
    return None


def latest_url(s: Settings, url: str | None) -> str | None:
    """La dirección de descarga de ``.env``; si es un instalador de esta web, la del último publicado de su edición."""
    if not url:
        return url
    u, own = urlsplit(url), urlsplit(s.base_url)
    if u.netloc == own.netloc and u.path.startswith("/descargas/"):
        for edition, prefix in PREFIX.items():
            if u.path[len("/descargas/"):].startswith(prefix):
                return (latest(s, edition) or {}).get("url") or url
    return url
