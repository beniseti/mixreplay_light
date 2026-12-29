"""Actualizar la app instalada sin reinstalarla a mano (pedido del usuario, 28 diciembre 2026).

La app pregunta al servidor cuál es el último instalador de su edición (``GET /api/v1/app/latest``), lo descarga, comprueba
que está entero (SHA-256) y lo lanza en silencio: sustituye el programa en su carpeta y lo vuelve a abrir. Los ajustes, la
cuenta y las grabaciones no se tocan (están fuera de la carpeta del programa).

El instalador avisa creando un archivo (``/UPDATE=<ruta>``, en ``packaging/installer.iss``) cuando ya tiene permiso de
Windows; hasta entonces la app sigue abierta, así que decir que no al permiso no deja al usuario sin programa.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import subprocess
import sys
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Callable
from urllib.parse import urlsplit

from . import paths
from .branding import APP_VERSION, EDITION
from .cloud.client import net_reason
from .config import AppConfig
from .ui.i18n import tr

log = logging.getLogger(__name__)

GUIDS = {"mixlight": "544EE438-0347-416E-B83E-7475602065A0"}                 # los mismos que en installer.iss
GUID = GUIDS.get(EDITION, "DE78B4DE-8944-4BF0-B377-90E16EE6287D")
_NAME = re.compile(r"^(MixReplay|Mixlight)(-Completo)?-Setup-[0-9.]{3,20}\.exe$")
_HEADERS = {"User-Agent": "rkbx-practice", "Accept": "application/json"}
MAX_BYTES = 1_500_000_000


class UpdateError(Exception):
    pass


@dataclass(frozen=True)
class Update:
    version: str
    url: str
    name: str
    size: int
    sha256: str


def version_key(v: str) -> tuple[int, ...]:
    parts = [int(x) for x in re.findall(r"\d+", v)[:4]]
    return tuple(parts + [0] * (4 - len(parts)))


def check(cfg: AppConfig, current: str = APP_VERSION, opener=urllib.request.urlopen) -> Update | None:
    """La versión publicada, si es más nueva que esta. ``None`` = estás al día (o el servidor no ofrece ninguna)."""
    base = (cfg.cloud.url or "").rstrip("/")
    host = urlsplit(base)
    if host.scheme != "https" and host.hostname not in ("127.0.0.1", "localhost"):
        return None                                                         # nunca un programa por http
    req = urllib.request.Request(f"{base}/api/v1/app/latest?edition={EDITION}", headers=_HEADERS)
    try:
        with opener(req, timeout=10) as r:
            d = json.loads(r.read(100_000)).get("latest")
    except OSError as exc:
        raise UpdateError(net_reason(exc)) from exc
    if not d:
        return None
    up = Update(str(d["version"]), str(d["url"]), str(d["name"]), int(d["size"]), str(d["sha256"]).lower())
    u = urlsplit(up.url)
    if (u.scheme, u.netloc) != (host.scheme, host.netloc) or not _NAME.match(up.name) or \
            not re.fullmatch(r"[0-9a-f]{64}", up.sha256) or not 0 < up.size <= MAX_BYTES:
        raise UpdateError(tr("respuesta no válida del servidor"))
    return up if version_key(up.version) > version_key(current) else None


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def folder() -> Path:
    return paths.user_data_dir() / "updates"


def clean(keep: str | None = None) -> None:
    """Borra los instaladores ya usados o a medias de la carpeta de actualizaciones."""
    d = folder()
    for f in d.iterdir() if d.is_dir() else ():
        if f.is_file() and f.name != keep and (_NAME.match(f.name.removesuffix(".part")) or f.name == "ready"):
            try:
                f.unlink()
            except OSError:
                pass


def download(up: Update, progress: Callable[[float], None] | None = None, cancelled: Callable[[], bool] = lambda: False,
             opener=urllib.request.urlopen) -> Path:
    """Descarga el instalador y comprueba su suma. Si ya estaba descargado y entero, no lo repite."""
    d = folder()
    d.mkdir(parents=True, exist_ok=True)
    clean(keep=up.name)
    dest = d / up.name
    if dest.is_file() and dest.stat().st_size == up.size and _sha256(dest) == up.sha256:
        return dest
    part, h, got = d / (up.name + ".part"), hashlib.sha256(), 0
    try:
        with opener(urllib.request.Request(up.url, headers=_HEADERS), timeout=30) as r, part.open("wb") as f:
            while block := r.read(256 * 1024):
                if cancelled():
                    raise UpdateError("cancelada")
                got += len(block)
                if got > up.size:
                    break
                h.update(block)
                f.write(block)
                if progress:
                    progress(got / up.size)
        if got != up.size or h.hexdigest() != up.sha256:
            raise UpdateError(tr("el archivo no llegó entero"))
        part.replace(dest)
    except OSError as exc:                                                   # sin red o sin sitio en el disco
        raise UpdateError(net_reason(exc)) from exc
    finally:
        part.unlink(missing_ok=True)
    return dest


def install_scope() -> str | None:
    """Cómo se instaló este programa: ``/ALLUSERS``, ``/CURRENTUSER`` o ``None`` (no es una copia instalada)."""
    if not paths.is_frozen() or sys.platform != "win32":
        return None
    import winreg
    key = rf"Software\Microsoft\Windows\CurrentVersion\Uninstall\{{{GUID}}}_is1"
    for root, scope in ((winreg.HKEY_CURRENT_USER, "/CURRENTUSER"), (winreg.HKEY_LOCAL_MACHINE, "/ALLUSERS")):
        try:
            with winreg.OpenKey(root, key, 0, winreg.KEY_READ | winreg.KEY_WOW64_64KEY) as k:
                where = str(winreg.QueryValueEx(k, "InstallLocation")[0])
        except OSError:
            continue
        if where and os.path.normcase(os.path.abspath(where)) == os.path.normcase(str(paths.app_dir())):
            return scope
    return None


def can_update(cfg: AppConfig) -> bool:
    return bool(cfg.cloud.url) and install_scope() is not None


def launch(installer: Path, up: Update, popen=subprocess.Popen):
    """Lanza el instalador en silencio. Devuelve el proceso y el archivo que crea cuando ya puede instalar."""
    scope = install_scope()
    if scope is None:
        raise UpdateError(tr("esta copia no está instalada"))
    if _sha256(installer) != up.sha256:                                      # justo antes de ejecutarlo
        raise UpdateError(tr("el archivo no llegó entero"))
    ready = folder() / "ready"
    ready.unlink(missing_ok=True)
    # PyInstaller pone sus carpetas en el entorno; el programa nuevo no debe heredarlas
    env = {k: v for k, v in os.environ.items() if not k.startswith("_PYI") and k != "_MEIPASS2"}
    proc = popen([str(installer), "/SILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/CLOSEAPPLICATIONS", scope,
                  f"/LOG={folder() / 'update.log'}", f"/UPDATE={ready}"], env=env, close_fds=True)
    return proc, ready
