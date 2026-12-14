"""El mismo tema en otros programas de DJ (pedido del usuario, 14 diciembre 2026: «si ya existe un
Lightset generado en otra plataforma, que se elija ese»).

Los archivos de efectos van por ID del tema (`data/lights/<id>.json`) y cada programa tiene sus IDs:
un tema pinchado en Serato no encontraba el archivo hecho con Rekordbox. `TwinFinder` busca el tema en
las bibliotecas de los demás programas instalados (solo lectura, se abren una vez y en segundo plano):
primero por la ruta del audio y, si no, por título + artista (solo si hay uno). Con el gemelo de
Rekordbox también se puede usar su análisis (ANLZ) y su rejilla: los eventos van en beats de la
rejilla con que se generaron, así que un archivo de otro programa se reproduce con la rejilla de ese
programa.
"""

from __future__ import annotations

import logging
import threading
from dataclasses import dataclass
from pathlib import Path

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Twin:
    software: str          # id del programa (rekordbox, mixxx…)
    track: object          # Track de esa biblioteca
    anlz: str | None       # ruta ANLZ completa (solo Rekordbox)


def _text(s) -> str:
    return " ".join(str(s or "").lower().split())


class TwinFinder:
    def __init__(self, cfg, own_software: str | None, libraries: dict | None = None):
        self.cfg = cfg
        self.own = own_software or "rekordbox"
        self._libs: dict | None = dict(libraries) if libraries is not None else None
        self._lock = threading.Lock()

    def libraries(self) -> dict:
        """{programa: biblioteca} de los demás programas instalados (se abren la primera vez)."""
        with self._lock:
            if self._libs is None:
                self._libs = {}
                try:
                    from rkbx_practice.dj import detect_installed
                    backends = [b for b in detect_installed(self.cfg) if b.id != self.own]
                except Exception:  # noqa: BLE001
                    backends = []
                for b in backends:
                    try:
                        self._libs[b.id] = b.open_library(self.cfg)
                    except Exception as exc:  # noqa: BLE001  (bloqueada, cifrada, sin permiso…)
                        log.info("Luces: no se pudo abrir la biblioteca de %s: %s", b.name, exc)
            return self._libs

    def find(self, track) -> list[Twin]:
        out: list[Twin] = []
        for sid, lib in self.libraries().items():
            t = None
            if getattr(track, "path", None):
                try:
                    t = lib.track_by_file_path(track.path)
                except Exception:  # noqa: BLE001
                    t = None
            if t is None and track.title:
                key = (_text(track.title), _text(track.artist))
                same = [x for x in lib.all_tracks() if (_text(x.title), _text(x.artist)) == key]
                t = same[0] if len(same) == 1 else None
            if t is None:
                continue
            anlz = None
            if sid == "rekordbox" and getattr(t, "analysis_path", None):
                share = getattr(lib, "share_dir", None)
                anlz = str(Path(share) / t.analysis_path.lstrip("/\\")) if share else t.analysis_path
            out.append(Twin(sid, t, anlz))
        out.sort(key=lambda w: w.software != "rekordbox")      # Rekordbox primero: tiene análisis
        return out
