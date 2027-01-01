"""Completa las lecturas crudas: ID del tema, reproducción y saltos de posición."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from ..library.late import LateTracks, incomplete
from ..library.memory_library import InMemoryLibrary, file_key
from ..memory.deck_reader import ReadResult
from ..state import DeckState, LiveSnapshot


@dataclass
class _Prev:
    t: float
    position: float | None
    track_key: str | None
    last_advance: float | None = None


class SnapshotEnricher:
    """Convierte un ReadResult en LiveSnapshot.

    - `track_id`: si la memoria no da el ID, se cruza la ruta ANLZ con master.db.
    - `playing`: la posición avanza entre lecturas.
    - `jumped`: la posición cambia de forma distinta a lo esperado por el tempo
      (loops, hot cues, arrastre). Los detectores lo usan para no disparar
      eventos dos veces o a destiempo.
    """

    def __init__(self, library: InMemoryLibrary | None, jump_tolerance_s: float = 0.25,
                 stop_after_s: float = 0.3, empty_without_bpm: bool = True,
                 late: LateTracks | None = None):
        self.library = library
        self.jump_tolerance_s = jump_tolerance_s
        # La posición en memoria puede no refrescarse en cada sondeo: un deck se
        # considera parado solo si no avanza durante `stop_after_s`.
        self.stop_after_s = stop_after_s
        self.empty_without_bpm = empty_without_bpm
        self._prev: dict[int, _Prev] = {}
        self._resolve_cache: dict[str, str | None] = {}
        self._changes = 0
        self.late = late                     # busca los temas añadidos o analizados con la app abierta
        self._asked: dict[int, tuple] = {}

    def reset(self) -> None:
        self._prev.clear()

    def _resolve(self, path: str | None, by_file: bool = False) -> str | None:
        if not path or self.library is None:
            return None
        changes = getattr(self.library, "changes", 0)
        if changes != self._changes:
            self._resolve_cache, self._changes = {}, changes
        if path not in self._resolve_cache:
            t = self.library.track_by_file_path(path) if by_file else self.library.track_by_analysis_path(path)
            self._resolve_cache[path] = t.id if t else None
        return self._resolve_cache[path]

    def _by_file(self, d: DeckState) -> DeckState:
        """Un tema cargado sin analizar se queda sin ruta de análisis en la memoria, aunque Rekordbox lo analice
        después (visto en real, 7.2.6): se reconoce por su archivo de audio."""
        if d.track_path or d.track_id or not d.file_path:
            return d
        if not (d.controls.status if d.controls is not None else d.bpm):
            return d                         # deck vacío
        track_id = self._resolve(d.file_path, by_file=True)
        track = self.library.track(track_id) if track_id else None
        path = self.library.live_path(track) if track is not None else None
        return d.with_(track_path=path or d.file_path, track_id=track_id)

    def _not_analysed(self, d: DeckState) -> bool:
        """Sin BPM, pero Rekordbox dice que hay tema: aún no está analizado. Si el de la ruta ya tiene BPM en la
        biblioteca, la ruta es la del tema anterior."""
        if d.controls is None or not d.controls.status:
            return False
        track_id = d.track_id or self._resolve(d.track_path)
        known = self.library.track(track_id) if track_id and self.library is not None else None
        if known is not None and d.file_path and file_key(known.path) == file_key(d.file_path):
            return True                      # es el suyo: el BPM llega a la biblioteca antes que al deck
        return known is None or known.bpm is None

    def _look_for(self, d: DeckState, track_id: str | None) -> None:
        """Pide buscar el tema si falta en la biblioteca o está sin analizar: al cargarlo y al llegar su BPM."""
        if self.late is None:
            return
        ask = (d.track_path, d.bpm is not None)
        if ask == self._asked.get(d.deck):
            return
        self._asked[d.deck] = ask
        if d.track_path and incomplete(self.library.track(track_id) if track_id else None):
            self.late.request(d.track_path)

    def _key_live(self, track_id: str | None, d: DeckState) -> str | None:
        """Clave que suena: la del tema subida o bajada los semitonos que dice Rekordbox."""
        shift = d.controls.key_shift if d.controls is not None else None
        tr = self.library.track(track_id) if shift is not None and track_id and self.library else None
        return str(tr.camelot.transposed(shift)) if tr is not None and tr.camelot else None

    def enrich(self, res: ReadResult, t: float, wall: datetime | None = None) -> LiveSnapshot:
        decks = []
        for d in map(self._by_file, res.decks):
            if self.empty_without_bpm and d.bpm is None and (d.track_path or d.track_id) \
                    and not self._not_analysed(d):
                # Visto en 7.2.3: con el deck vacío la ruta conserva un valor antiguo, pero el
                # BPM sí sale vacío. Sin BPM = deck vacío.
                d = d.with_(track_path=None, track_id=None)
            track_id = d.track_id or self._resolve(d.track_path)
            self._look_for(d, track_id)
            key = d.file_path or d.track_path or track_id       # la ruta no cambia cuando se encuentra el tema
            prev = self._prev.get(d.deck)
            # Vacío = parado (sus efectos no se oyen). Sin posición y con tema, no se sabe
            playing, jumped = False if d.controls is not None and d.controls.status == 0 else None, False
            last_advance = None
            if d.position_s is not None and prev is not None and prev.position is not None \
                    and prev.track_key == key:
                dt = t - prev.t
                delta = d.position_s - prev.position
                advanced = delta > 1e-4
                last_advance = t if advanced else prev.last_advance
                playing = last_advance is not None and t - last_advance <= self.stop_after_s
                rate = 1.0
                if d.bpm and self.library is not None and track_id:
                    tr = self.library.track(track_id)
                    if tr is not None and tr.bpm:
                        rate = d.bpm / tr.bpm
                # Si la posición no se refrescó en los sondeos anteriores, el avance
                # esperado cubre todo el tiempo desde el último avance.
                was_playing = (prev.last_advance is not None
                               and prev.t - prev.last_advance <= self.stop_after_s)
                since = (t - prev.last_advance) if was_playing else dt
                expected = since * rate if advanced else 0.0
                if advanced and abs(delta - expected) > self.jump_tolerance_s + dt * rate:
                    jumped = True
                if delta < -1e-4:
                    jumped = True
            self._prev[d.deck] = _Prev(t, d.position_s, key, last_advance)
            decks.append(d.with_(track_id=track_id, playing=playing, jumped=jumped,
                                 key_live=self._key_live(track_id, d)))
        return LiveSnapshot(t=t, wall=wall or datetime.now(), decks=tuple(decks), mixer=res.mixer)
