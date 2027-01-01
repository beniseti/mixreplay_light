"""Temas que Rekordbox añade o analiza con la app ya abierta.

La biblioteca se lee una vez, al arrancar. Un tema cargado desde el disco entra en master.db al cargarlo, y su
BPM, clave y ruta de análisis se escriben unos segundos después (visto en real: 15 s). Cuando un deck lleva un tema
que no está en la biblioteca, o que está sin analizar, se vuelve a buscar solo ese, en un hilo aparte.
"""

from __future__ import annotations

import logging
import threading
from typing import Callable

from .memory_library import InMemoryLibrary
from .models import Track

log = logging.getLogger(__name__)

# Esperas entre intentos (s): casi siempre aparece en los primeros; un análisis en cola puede tardar minutos
DELAYS = (0.5, 2, 3, 5, 5, 10, 15, 30, 60, 60, 60)


def incomplete(track: Track | None) -> bool:
    return track is None or track.bpm is None or track.camelot is None


class LateTracks:
    def __init__(self, library: InMemoryLibrary, lookup: Callable[[str], Track | None],
                 on_found: Callable[[Track, str], None] | None = None, delays=DELAYS):
        self.library = library
        self.lookup = lookup                 # ruta ANLZ → tema leído ahora de la base de datos del programa
        self.on_found = on_found
        self.delays = tuple(delays)
        self._lock = threading.Lock()
        self._searching: dict[str, int] = {}         # ruta → intentos hechos
        self._stop = threading.Event()

    def searching(self, path: str | None) -> bool:
        return path in self._searching

    def request(self, path: str) -> None:
        """Busca el tema de esta ruta (no espera). Si ya se está buscando, vuelve a empezar los intentos."""
        with self._lock:
            running = path in self._searching
            self._searching[path] = 0
        if not running:
            threading.Thread(target=self._work, args=(path,), name="late-track", daemon=True).start()

    def close(self) -> None:
        self._stop.set()

    def _work(self, path: str) -> None:
        while True:
            with self._lock:
                n = self._searching[path]
                if n >= len(self.delays) or self._stop.is_set():
                    del self._searching[path]
                    return
                self._searching[path] = n + 1
            if self._stop.wait(self.delays[n]):
                continue
            try:
                track = self.lookup(path)
                if track is not None and track != self.library.track(track.id):
                    self.library.update_track(track)
                    log.info("Tema nuevo o analizado ahora: %s", track.display)
                    if self.on_found is not None:
                        self.on_found(track, path)
            except Exception as exc:  # noqa: BLE001  (Rekordbox puede estar escribiendo: se reintenta)
                log.warning("No se pudo buscar el tema de %s: %s", path, exc)
                continue
            if not incomplete(track):
                with self._lock:
                    del self._searching[path]
                return
