"""Descarga (y guarda) la sesión de la demo pública para el acceso limitado de Mixlight.

Es la misma sesión que se ve en ``<cloud.url>/demo/`` (la elige el administrador en «Mi cuenta»).
Se guarda en la carpeta del usuario; sin red se usa la última copia.
"""

from __future__ import annotations

import json
import logging
import urllib.request
from pathlib import Path
from typing import Callable

from .replay import SessionReplay
from rkbx_practice.ui.i18n import tr

log = logging.getLogger(__name__)

MAX_BYTES = 20 * 1024 * 1024


def cache_dir(cfg) -> Path:
    from rkbx_practice import paths
    if paths.installed_mode():
        return paths.user_data_dir() / "mixlight_demo"
    return cfg.resolve_path("data/mixlight_demo")


def _get_json(url: str, opener: Callable = urllib.request.urlopen, timeout: float = 15.0):
    req = urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": "Mixlight"})
    with opener(req, timeout=timeout) as resp:
        data = resp.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError("respuesta demasiado grande")
    return json.loads(data.decode("utf-8"))


def download(cfg, opener: Callable = urllib.request.urlopen) -> tuple[dict, dict]:
    base = (getattr(cfg.cloud, "url", None) or "").rstrip("/")
    if not base:
        raise RuntimeError(tr("sin servidor (cloud.url)"))
    info = _get_json(f"{base}/api/v1/demo", opener)
    if not info.get("available"):
        raise RuntimeError(tr("el servidor no tiene sesión de demostración"))
    items = _get_json(f"{base}/demo/api/sessions", opener)
    if not items:
        raise RuntimeError(tr("el servidor no tiene sesión de demostración"))
    sid = items[0]["id"]
    session = _get_json(f"{base}/demo/api/session/{sid}", opener)
    mix = _get_json(f"{base}/demo/mixer/{sid}", opener)
    return session, mix


def load_demo(cfg, opener: Callable = urllib.request.urlopen) -> SessionReplay:
    """Baja la demo (o usa la copia guardada) y la prepara para reproducirla."""
    folder = cache_dir(cfg)
    s_path, m_path = folder / "session.json", folder / "session.mix.json"
    try:
        session, mix = download(cfg, opener)
        folder.mkdir(parents=True, exist_ok=True)
        s_path.write_text(json.dumps(session), encoding="utf-8")
        m_path.write_text(json.dumps(mix), encoding="utf-8")
    except Exception as exc:  # noqa: BLE001
        if not (s_path.exists() and m_path.exists()):
            raise RuntimeError(tr("No se pudo bajar la sesión de ejemplo: {error}", error=exc)) from exc
        log.info("Mixlight: sin red (%s); se usa la sesión de ejemplo guardada", exc)
        session = json.loads(s_path.read_text(encoding="utf-8"))
        mix = json.loads(m_path.read_text(encoding="utf-8"))
    replay = SessionReplay(session, mix, cfg.lights.rules)
    if not replay.playable:
        raise RuntimeError(tr("La sesión de ejemplo no lleva el análisis de los temas para las luces (hay que "
                              "grabarla con Mixlight instalado)."))
    return replay
