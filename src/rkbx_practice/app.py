"""Controlador de la práctica: une biblioteca, sesión, bucle en vivo e histórico.

Lo usan la CLI y la ventana. Los eventos del bucle llegan en el hilo de
sondeo: el histórico los registra ahí mismo (tiene su propio cerrojo) y la
sesión se actualiza con :meth:`apply_events`, que la UI llama desde su hilo.
"""

from __future__ import annotations

import logging
import random
import threading
from typing import Callable

from . import compat_report
from .config import AppConfig, SessionConfig
from .devices import detect_controllers
from .events import LiveEvent, TrackLoaded
from .history import SessionRecorder
from .library.anlz import BeatGridCache
from .library.late import LateTracks
from .library.memory_library import InMemoryLibrary
from .library.models import NodeKind, Track
from .live import LivePipeline, LivePoller, SnapshotEnricher
from .live.poller import LiveListener
from .live.sources import DeckSource
from .session import PracticeSession, generate_session

log = logging.getLogger(__name__)


def _backend_for(cfg: AppConfig, library: InMemoryLibrary):
    """Programa de DJ de esta biblioteca (dj/); una biblioteca JSON usa el de la configuración."""
    from .dj import get_backend
    if getattr(library, "dj_backend", None):
        return get_backend(library.dj_backend)
    if cfg.dj.software != "auto":
        return get_backend(cfg.dj.software)
    return get_backend("rekordbox")


class PracticeController:
    def __init__(self, cfg: AppConfig, library: InMemoryLibrary,
                 source_factory: Callable[[], DeckSource] | None = None):
        self.cfg = cfg
        self.library = library
        self.backend = _backend_for(cfg, library)
        self._demo = False
        self.source_factory = source_factory or (lambda: self.backend.make_source(cfg, library))
        reader = self.backend.grid_reader(cfg, library)
        self.grids = (BeatGridCache(reader=reader, raw_keys=True) if reader is not None
                      else BeatGridCache(library.share_dir))
        self.session: PracticeSession | None = None
        self.source_label: str | None = None
        self.recorder = SessionRecorder(cfg.resolve_path(cfg.history.dir), library,
                                        cfg.session, decks=cfg.rekordbox.decks)
        self.poller: LivePoller | None = None
        self.unknown_loads: list[TrackLoaded] = []
        self.audio = None     # AudioRecorder mientras se graba la sesión
        self._review = None   # servidor de la página de revisión
        # Complementos (p. ej. luces): cada uno se engancha aquí (ver addons.py)
        self.extensions: dict[str, object] = {}
        self.snapshot_hooks: list[Callable] = []     # se llaman con cada lectura en vivo
        self.live_start_hooks: list[Callable] = []   # al empezar la lectura en vivo
        self.status_hooks: list[Callable] = []       # con cada cambio de estado de la conexión
        self.track_hooks: list[Callable] = []        # con cada tema añadido o analizado con la app abierta
        self.late: LateTracks | None = None
        from . import addons
        addons.call_all("attach", self)

    def __getattr__(self, name):
        """Atributos que aporta un complemento (p. ej. ``ctl.lights`` con el de luces)."""
        for ext in self.__dict__.get("extensions", {}).values():
            if name in getattr(ext, "provides", ()):
                return getattr(ext, name)
        raise AttributeError(name)

    def open_review(self) -> str:
        """Arranca (una vez) la página de revisión de sesiones y devuelve su URL."""
        from .review import ReviewServer
        if self._review is None:
            self._review = ReviewServer(self.cfg.resolve_path(self.cfg.history.dir),
                                        port=self.cfg.audio.review_http_port,
                                        language=self.cfg.ui.language, equipment=self.cfg.ui.controller)
            self._review.start()
        return self._review.url

    def use_demo_source(self, track_s: float = 30.0, blend_s: float = 8.0) -> None:
        """Sustituye la memoria de Rekordbox por la simulación (ver live/demo.py)."""
        from .live.demo import DemoSource
        self._demo = True

        def next_track():
            s = self.session
            if s is not None and s.suggestion is not None:
                return s.suggestion.track
            tracks = [t for t in self.library.all_tracks() if t.bpm and t.camelot]
            return tracks[0] if tracks else None

        self.source_factory = lambda: DemoSource(self.library, next_track, track_s, blend_s)

    # --- sesiones -----------------------------------------------------
    def node_label(self, node_id: str) -> str:
        parts = []
        node = self.library.node(node_id)
        while node is not None:
            parts.append(node.name)
            node = self.library.node(node.parent_id) if node.parent_id else None
        return "/".join(reversed(parts))

    def generate(self, node_id: str, settings: SessionConfig | None = None,
                 seed: int | None = None, loaded: Track | None = None,
                 loaded_deck: int | None = None) -> PracticeSession:
        """Genera la sesión. Si hay un tema `loaded` ya cargado en un deck, la sesión empieza
        desde él (se tacha si está en la lista) y la primera sugerencia es compatible con él."""
        settings = settings or self.cfg.session
        node = self.library.node(node_id)
        if node is None:
            raise KeyError(node_id)
        tracks = self.library.tracks_of(node_id)
        start = None
        if loaded is not None and loaded.bpm and loaded.camelot:
            start = next((t for t in tracks if t.id == loaded.id), None) or loaded
        gen = generate_session(tracks, settings, start=start, rng=random.Random(seed))
        self.session = PracticeSession.from_generated(self.node_label(node_id), gen, settings,
                                                      rng=random.Random(seed))
        if loaded is not None:
            self.session.track_loaded(loaded, deck=loaded_deck)
        self.source_label = self.session.source_name
        log.info("Sesión generada desde %s (%s): %d temas, %d excluidos",
                 self.source_label, "carpeta" if node.kind == NodeKind.FOLDER else "playlist",
                 len(gen.entries), len(gen.excluded))
        return self.session

    def apply_events(self, events: list[LiveEvent]) -> list[TrackLoaded]:
        """Aplica a la sesión los temas cargados. Devuelve los que no están en la biblioteca."""
        unknown = []
        for ev in events:
            if not isinstance(ev, TrackLoaded):
                continue
            track = self.library.track(ev.track_id) if ev.track_id else None
            if track is None:
                unknown.append(ev)
                continue
            if self.session is not None:
                self.session.track_loaded(track, deck=ev.deck, at=ev.at)
        self.unknown_loads += unknown
        return unknown

    # --- grabación ----------------------------------------------------
    @property
    def audio_program(self) -> tuple[str, tuple[str, ...]] | None:
        """El programa cuyo sonido se graba (None con la simulación: no hay ninguno abierto)."""
        return None if self._demo else (self.backend.name, self.backend.process_names)

    def output_mode(self) -> str | None:
        """Cómo saca el sonido el programa de DJ: "shared", "exclusive" (no se puede grabar) o None si no se sabe.
        Tarda unas décimas: no llamarlo desde la ventana."""
        from .audio.output_mode import output_mode
        program = self.audio_program
        return output_mode(program[1]) if program else None

    def test_audio(self, seconds: float) -> dict:
        """Graba unos segundos sin guardar nada y dice si llega sonido (tarda lo que dura la prueba)."""
        from .audio import measure
        return measure(self.cfg.audio, seconds, program=self.audio_program)

    def no_sound_from_program(self, snap) -> bool:
        """Hay un deck en marcha con el fader arriba y del programa de DJ no llega nada: suena solo por la
        controladora (modo exclusivo o ASIO), donde Windows no deja grabarlo."""
        return (snap is not None and self._audio_running() and self.audio.started_wall is None
                and self.audio.source_kind == "program"
                and any(d.playing and (d.fader or 0) > 0.3 for d in snap.decks))

    def start_recording(self) -> None:
        settings = self.session.settings if self.session else self.cfg.session
        self.recorder.settings = settings
        extra = {"crossfader_enabled": self.cfg.mixer.crossfader_enabled}
        stem = self.recorder.start(self.source_label, extra)
        # Preguntar a Windows qué hay conectado tarda un par de segundos: aparte, sin retrasar la grabación
        threading.Thread(target=lambda: self.recorder.set_gear(detect_controllers()), name="gear", daemon=True).start()
        self.audio = None
        if self.cfg.audio.enabled:
            from .audio import AudioRecorder, extension
            directory = self.cfg.resolve_path(self.cfg.history.dir)
            directory.mkdir(parents=True, exist_ok=True)
            self.audio = AudioRecorder(self.cfg.audio, program=self.audio_program)
            self.audio.start(directory / f"{stem}{extension(self.cfg.audio.format)}")

    not_saved = ""                 # por qué no se guardó la última grabación

    def stop_recording(self):
        pending = self.poller.flush_pipeline() if self.poller else []
        audio_info, ended_at = None, None
        if self.audio is not None:
            audio_info = self.audio.stop()
            if (self.audio.auto_stopped or self.audio.limit_reached) and self.audio.ended_wall is not None:
                from datetime import datetime
                ended_at = datetime.fromtimestamp(self.audio.ended_wall)
        self.audio = None
        if self.cfg.history.require_audio and not (audio_info or {}).get("file"):
            # Pedido del usuario: sin audio no se guarda la sesión.
            self.not_saved = (audio_info or {}).get("error") or ""      # la ventana dice por qué
            self.recorder.discard()
            return None
        return self.recorder.stop(pending, audio=audio_info, ended_at=ended_at)

    @property
    def audio_auto_stopped(self) -> bool:
        """La grabación de audio se ha parado sola (silencio): hay que cerrar la sesión."""
        return self.audio is not None and self.audio.auto_stopped

    def _audio_running(self) -> bool:
        return self.audio is not None and not self.audio.error

    @property
    def recording_remaining_s(self) -> float | None:
        """Lo que queda hasta la duración máxima (3 h): del audio si se graba, si no del reloj."""
        limit = self.cfg.audio.max_duration_s
        if not self.recorder.recording or limit <= 0:
            return None
        if self._audio_running():
            return self.audio.remaining_s          # None mientras espera a que suene algo
        return max(0.0, limit - self.recorder.elapsed_s)

    @property
    def auto_stop_reason(self) -> str | None:
        """Hay que cerrar la sesión: "silence" (5 min sin sonido) o "limit" (duración máxima)."""
        if not self.recorder.recording:
            return None
        if self.audio is not None and self.audio.auto_stopped:
            return "silence"
        if self.audio is not None and self.audio.limit_reached:
            return "limit"
        if not self._audio_running() and self.cfg.audio.max_duration_s > 0 \
                and self.recorder.elapsed_s >= self.cfg.audio.max_duration_s:
            return "limit"
        return None

    # --- bucle en vivo ------------------------------------------------
    def start_live(self, listener: LiveListener) -> LivePoller:
        controller = self

        class _Tee:
            def on_status(self, s):
                for hook in controller.status_hooks:
                    try:
                        hook(s)
                    except Exception:  # noqa: BLE001
                        log.exception("Error en un complemento")
                listener.on_status(s)

            def on_snapshot(self, s):
                controller.recorder.sample(s)
                for hook in controller.snapshot_hooks:
                    try:
                        hook(s)
                    except Exception:  # noqa: BLE001  (un complemento nunca debe parar el bucle)
                        log.exception("Error en un complemento")
                listener.on_snapshot(s)

            def on_events(self, ev):
                controller.recorder.handle(ev)
                listener.on_events(ev)

        self._stop_late()
        if not self._demo and self.library.dj_backend == "rekordbox":
            self.late = LateTracks(self.library, lambda path: self.backend.read_track(self.cfg, path), self._track_found)
        enricher = SnapshotEnricher(self.library, self.cfg.live.position_jump_tolerance_s,
                                    empty_without_bpm=self.cfg.live.empty_deck_without_bpm, late=self.late)
        pipeline = LivePipeline(self.cfg, grids=self.grids.get_nowait, prefetch=self.grids.prefetch)
        for hook in self.live_start_hooks:
            try:
                hook()
            except Exception:  # noqa: BLE001
                log.exception("Error en un complemento")
        compat_report.install(self.cfg)
        self.poller = LivePoller(self.cfg, self.source_factory, enricher, pipeline, _Tee(),
                                 software=self.backend.name)
        self.poller.start()
        return self.poller

    def _track_found(self, track: Track, path: str) -> None:
        """Un tema que faltaba en la biblioteca, o que estaba sin analizar (llega desde otro hilo)."""
        if track.analysis_path and not self.library.track_by_analysis_path(path):
            path = self.library.live_path(track)         # se buscó por el archivo de audio
        self.grids.forget_missing(path)
        self.grids.prefetch(path)
        for hook in self.track_hooks:
            try:
                hook(track)
            except Exception:  # noqa: BLE001
                log.exception("Error en un complemento")

    def _stop_late(self) -> None:
        if self.late is not None:
            self.late.close()
            self.late = None

    def reconnect_live(self) -> None:
        """Vuelve a conectar con Rekordbox (recarga los offsets) sin parar el bucle en vivo."""
        if self.poller is not None:
            self.poller.reconnect()

    def stop_live(self) -> None:
        self._stop_late()
        if self.poller is not None:
            self.poller.stop()
            self.poller = None
