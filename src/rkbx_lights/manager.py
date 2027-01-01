"""Gestor de luces: caché de archivos de eventos, generación automática y motor en directo.

El bucle en vivo solo consulta la caché (nunca el disco). Si un tema no tiene archivo de eventos,
se genera en segundo plano a partir del análisis de Rekordbox y las reglas de `lights.rules`.
"""

from __future__ import annotations

import logging
import sys
import threading
from pathlib import Path

from rkbx_practice.config import AppConfig
from rkbx_practice.library.anlz import BeatGridCache
from rkbx_practice.library.memory_library import InMemoryLibrary
from rkbx_practice.library.models import Track
from .analysis import TrackAnalysis, read_track_analysis
from .engine import LightsEngine
from .show import LightShow, ShowStore, generate_show
from .udp import UdpSender
from rkbx_practice.ui.i18n import tr

log = logging.getLogger(__name__)


def _timer_resolution(on: bool) -> None:
    """Relojes de Windows a 1 ms (de serie van a 15,6 y los efectos salían hasta 20 ms tarde, medido).
    Cada encendido lleva su apagado, así solo se pide mientras hay un efecto esperando su momento."""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        (ctypes.windll.winmm.timeBeginPeriod if on else ctypes.windll.winmm.timeEndPeriod)(1)
    except (OSError, AttributeError):
        log.debug("Sin precisión de 1 ms en los temporizadores")


def run_at(delay_s: float, fn) -> threading.Timer:
    """Llama a ``fn`` dentro de ``delay_s`` segundos, en su hilo, con 1-2 ms de error como mucho."""
    def fire():
        try:
            fn()
        finally:
            _timer_resolution(False)

    timer = threading.Timer(delay_s, fire)
    timer.daemon = True
    _timer_resolution(True)
    try:
        timer.start()
    except RuntimeError:                         # sin hilos libres: se manda ya, mejor que perderlo
        fire()
    return timer


class LightsManager:
    def __init__(self, cfg: AppConfig, library: InMemoryLibrary, grids: BeatGridCache,
                 sender=None, analyzer=read_track_analysis):
        self.cfg = cfg
        self.library = library
        self.grids = grids
        self.store = ShowStore(cfg.resolve_path(cfg.lights.events_dir))
        self.analyzer = analyzer
        self._shows: dict[str, LightShow | None] = {}
        self._audio_grids: dict[str, object] = {}   # rejillas estimadas del audio (sin la del programa)
        # Rejillas del mismo tema en otro programa: un archivo de efectos hecho allí va en sus beats
        self._twin_grids: dict[str, object] = {}
        self.twins = None                            # TwinFinder (se crea al primer tema sin archivo)
        self._pending: set[str] = set()
        self.problems: dict[str, str] = {}   # track_id -> por qué no hay archivo de luces
        self._lock = threading.Lock()
        if sender is None:
            from .layout import controllers_from
            from .layout import controller_targets
            sender = UdpSender(cfg.lights.esp32_ip, cfg.lights.esp32_port,
                               groups=controller_targets(controllers_from(cfg.lights.layout,
                                                                          cfg.lights.esp32_ip)))
        self.sender = sender
        if cfg.lights.send_to_simulator and hasattr(self.sender, "add_target"):
            self.sender.add_target("127.0.0.1", cfg.lights.simulator_port)
        self.simulator = None
        self.external_simulator = False
        self.web = None                  # servidor de las páginas de Mixlight (webserver.py)
        from .palette import palette_for

        def track_palette(tid):
            t = library.track(tid) if tid else None
            return palette_for(t.camelot_str if t and t.camelot else None, tid) if tid else None

        self.engine = LightsEngine(
            cfg.lights, cfg.mixer, cfg.detection, shows=self.cached_show,
            grids=self.grid_now, send=self.sender.send,
            track_bpm=lambda tid: (library.track(tid).bpm if tid and library.track(tid) else None),
            track_palette=track_palette, schedule=run_at,
            poll_s=cfg.live.poll_interval_ms / 1000.0)

    # --- análisis y archivos ----------------------------------------
    def anlz_path(self, track: Track) -> str | None:
        if not track.analysis_path:
            return None
        share = self.library.share_dir
        return str(share / track.analysis_path.lstrip("/\\")) if share else track.analysis_path

    # --- rejillas: las del programa de DJ y, si no tiene, las estimadas del audio -------
    def grid_now(self, key: str | None):
        """Para el bucle en vivo (sin esperar). Primero la rejilla con la que se hizo el archivo de
        efectos (sus eventos van en beats de ESA rejilla): la de otro programa o la estimada del audio,
        aunque el programa de DJ tenga la suya (p. ej. Mixxx analiza el tema más tarde). Si no, la suya."""
        for grids in (self._twin_grids, self._audio_grids):
            g = self._lookup_grid(grids, key)
            if g is not None:
                return g
        return self.grids.get_nowait(key)

    def _lookup_grid(self, grids: dict[str, object], key: str | None):
        if not key or not grids:
            return None
        g = grids.get(_norm_key(key))
        if g is None:                         # rutas de Serato sin letra de unidad, file://…
            finder = getattr(self.library, "track_by_file_path", None)
            t = finder(key) if finder is not None else None
            g = grids.get(_norm_key(t.id)) if t is not None else None
        return g

    def _live_keys(self, track: Track) -> list[str]:
        """Claves con las que el directo puede pedir la rejilla de un tema. Incluye la del programa de
        DJ (`mixxx:<id>`): sin ella, con Mixxx no se encontraba nunca (visto en real)."""
        backend = self._backend()
        own = backend.grid_key(track) if backend is not None else None
        return [_norm_key(k) for k in (track.path, track.id, track.analysis_path, own) if k]

    def _backend(self):
        from rkbx_practice.dj import get_backend
        name = getattr(self.library, "dj_backend", None)
        try:
            return get_backend(name) if name else None
        except Exception:  # noqa: BLE001
            return None

    def _backend_grid(self, track: Track):
        backend = self._backend()
        key = backend.grid_key(track) if backend is not None else None
        if not key:
            return None
        try:
            return self.grids.get(key)
        except Exception:  # noqa: BLE001
            log.exception("No se pudo leer la rejilla de %s", track.display)
            return None

    def audio_analysis(self, track: Track, base: TrackAnalysis | None = None) -> TrackAnalysis | None:
        """Análisis propio del audio (caché en `<events_dir>/_audio/<id>.json`)."""
        import json
        from .analysis import ANALYSIS_VERSION, analysis_from_dict, analysis_to_dict, analyze_audio
        if not track.path:
            return None
        cache = self.store.dir / "_audio" / (self.store.path(track.id).name)
        try:
            st = Path(track.path).stat()
            stamp = [st.st_size, int(st.st_mtime)]
        except OSError:
            stamp = None
        try:
            data = json.loads(cache.read_text(encoding="utf-8"))
            if data.get("stamp") == stamp and data["analysis"].get("v") == ANALYSIS_VERSION:
                a = analysis_from_dict(data["analysis"])
                if a is not None:
                    self._remember_audio_grid(track, a.grid, base)
                    return a
        except (OSError, ValueError, KeyError):
            pass
        grid = base.grid if base is not None else self._backend_grid(track)
        try:
            a = analyze_audio(track.path, track.bpm, grid, base.phrases if base is not None else None)
        except Exception as exc:  # noqa: BLE001  (formato no admitido, sin ffmpeg…)
            log.warning("Luces: no se pudo analizar el audio de %s: %s", track.display, exc)
            self.problems[track.id] = tr("no se pudo analizar el audio ({error})", error=exc)
            return None
        if a is None:
            return None
        try:
            cache.parent.mkdir(parents=True, exist_ok=True)
            cache.write_text(json.dumps({"stamp": stamp, "analysis": analysis_to_dict(a)}), encoding="utf-8")
        except OSError:
            pass
        self._remember_audio_grid(track, a.grid, base)
        return a

    def _remember_audio_grid(self, track: Track, grid, base) -> None:
        if base is not None:
            return                                   # ya hay rejilla del programa
        for key in self._live_keys(track):
            self._audio_grids[key] = grid

    def _cached_audio_grid(self, track_id: str):
        import json
        from .analysis import analysis_from_dict
        try:
            data = json.loads((self.store.dir / "_audio" / self.store.path(track_id).name)
                              .read_text(encoding="utf-8"))
            a = analysis_from_dict(data["analysis"])
        except (OSError, ValueError, KeyError):
            return None
        return a.grid if a is not None else None

    def _restore_audio_grid(self, track: Track) -> None:
        """Archivo de efectos ya guardado de un tema sin análisis del programa: se recupera la rejilla
        estimada del audio con la que se hizo (si no, tras reiniciar la app no habría rejilla)."""
        if self.anlz_path(track) or not self.cfg.lights.audio_fallback:
            return
        cache = self.store.dir / "_audio" / self.store.path(track.id).name
        if cache.exists() or self._backend_grid(track) is None:
            self.audio_analysis(track)

    def analyze(self, track: Track) -> TrackAnalysis | None:
        path = self.anlz_path(track)
        analysis = self.analyzer(path) if path else None
        if (analysis is None or not analysis.bands) and self.cfg.lights.audio_fallback:
            # Sin forma de onda (otro programa de DJ, o ANLZ sin PWV7/PWV5): la sacamos del audio.
            own = self.audio_analysis(track, analysis)
            analysis = own or analysis
        if analysis is not None and self.cfg.lights.hit_detection:
            from .structure import detect_hits
            analysis.hits = detect_hits(analysis, self.cfg.lights.hit_detection)
        return analysis

    def generate(self, track: Track, analysis: TrackAnalysis | None = None) -> LightShow | None:
        analysis = analysis or self.analyze(track)
        if analysis is None:
            return None
        from .palette import palette_for
        return generate_show(track.id, track.display, analysis, self.cfg.lights.active_rules(),
                             palette_for(track.camelot_str if track.camelot else None, track.id),
                             chorus_min_beats=self.cfg.lights.chorus_min_beats, mode=self.cfg.lights.mode)

    def regenerate(self, track: Track, analysis: TrackAnalysis | None = None,
                   old: LightShow | None = None) -> LightShow | None:
        """Vuelve a generar desde el análisis conservando los eventos hechos a mano (de `old` o,
        si no se da, del archivo guardado). No guarda."""
        if old is None:
            old = self.store.load(track.id)
        show = self.generate(track, analysis)
        return show.keep_manual_from(old) if show is not None else None

    def _twin_finder(self):
        if self.twins is None:
            from .twins import TwinFinder
            self.twins = TwinFinder(self.cfg, getattr(self.library, "dj_backend", None))
        return self.twins

    def _use_twin_grid(self, track: Track, twin) -> None:
        """Los eventos del archivo de otro programa van en beats de SU rejilla: se usa esa (la de
        Rekordbox o, si no, la estimada del audio que se guardó con ese archivo)."""
        from rkbx_practice.library.anlz import read_beat_grid
        try:
            grid = read_beat_grid(twin.anlz) if twin.anlz else self._cached_audio_grid(str(twin.track.id))
        except Exception:  # noqa: BLE001
            grid = None
        if grid is not None:
            for key in self._live_keys(track):
                self._twin_grids[key] = grid

    def from_other_program(self, track: Track, save: bool = True, files_only: bool = False) -> LightShow | None:
        """Archivo de efectos del mismo tema hecho con otro programa o, si no hay, generado con el
        análisis de Rekordbox de ese tema (mejor que el propio del audio)."""
        try:
            twins = self._twin_finder().find(track)
        except Exception:  # noqa: BLE001
            log.exception("Luces: no se pudo buscar %s en otros programas", track.display)
            return None
        for tw in twins:
            show = self.store.load(str(tw.track.id))
            if show is not None and not show.stale(self.cfg.lights.mode):
                log.info("Luces: %s usa el archivo de efectos de %s", track.display, tw.software)
                self._use_twin_grid(track, tw)
                return show
        if files_only:
            return None
        for tw in twins:
            if not tw.anlz:
                continue
            analysis = self.analyzer(tw.anlz)
            if analysis is None or not analysis.bands:
                continue
            if self.cfg.lights.hit_detection:
                from .structure import detect_hits
                analysis.hits = detect_hits(analysis, self.cfg.lights.hit_detection)
            show = self.generate(tw.track, analysis)
            if show is not None:
                if save:
                    self.store.save(show)            # con el ID de Rekordbox: lo comparten los dos
                self._use_twin_grid(track, tw)
                return show
        return None

    def load_or_generate(self, track: Track, save: bool = True) -> LightShow | None:
        show = self.store.load(track.id)
        if show is None and self.cfg.lights.share_between_programs:
            # 1) archivo del mismo tema hecho con otro programa; 2) si este programa no tiene análisis,
            # el de Rekordbox de ese tema (antes que el propio del audio)
            show = self.from_other_program(track, save, files_only=True)
            if show is None:
                path = self.anlz_path(track)
                own = self.analyzer(path) if path else None
                if own is None or not own.bands:
                    show = self.from_other_program(track, save)
            if show is not None:
                with self._lock:
                    self._shows[track.id] = show
                return show
        old = None
        if show is not None and show.stale(self.cfg.lights.mode):
            log.info("Luces: regenerando %s (archivo de una versión anterior o de otro estilo; se conservan "
                     "los eventos a mano)", track.display)
            old, show = show, None
            if old.outdated:
                self.store.backup(old)                  # por si había eventos generados cambiados a mano
        if show is None:
            show = self.regenerate(track, old=old) if old is not None else self.generate(track)
            if show is not None and save:
                self.store.save(show)
            if show is None:
                path = self.anlz_path(track)
                rekordbox = (getattr(self.library, "dj_backend", None) or "rekordbox") == "rekordbox"
                if path:
                    self.problems[track.id] = tr("no se pudo leer el análisis de Rekordbox ({path})", path=path)
                elif track.id not in self.problems:   # el análisis del audio ya dice su motivo
                    self.problems[track.id] = (tr("el tema no tiene ruta de análisis en la biblioteca de Rekordbox") if rekordbox
                                               else tr("el tema no tiene análisis ni se pudo analizar su audio"))
                log.warning("Luces: %s: %s", track.display, self.problems[track.id])
        else:
            self._restore_audio_grid(track)
        with self._lock:
            self._shows[track.id] = show
        return show

    def save(self, show: LightShow) -> Path:
        path = self.store.save(show)
        with self._lock:
            self._shows[show.track_id] = show
        return path

    # --- montaje (tiras, píxeles, segmentos) ---------------------------
    @property
    def layout(self):
        from .layout import normalize_layout
        return normalize_layout(self.cfg.lights.layout)

    @property
    def stage(self) -> tuple[float, float]:
        from .layout import stage_size
        return stage_size(self.cfg.lights.layout)

    @property
    def objects(self):
        """Cabina del DJ y altavoces del escenario (solo para ver; no cambian los efectos)."""
        from .layout import stage_objects
        return stage_objects(self.cfg.lights.layout)

    @property
    def controllers(self):
        """Placas ESP32 (al menos una: la de `lights.esp32_ip`)."""
        from .layout import controllers_from
        return controllers_from(self.cfg.lights.layout, self.cfg.lights.esp32_ip)

    def send_layout(self) -> bool:
        """Envía el montaje a cada placa (sus tiras y la numeración común de zonas) y el montaje
        completo al simulador. Cada placa lo guarda y lo aplica sin reiniciar."""
        from .layout import board_commands, layout_command
        try:
            strips, stage, boards = self.layout, self.stage, len(self.controllers)
            if boards <= 1 or not hasattr(self.sender, "groups"):
                return bool(self.sender.send(layout_command(strips, stage)))
            ok = False
            for board, cmd in board_commands(strips, stage, boards):
                ok = bool(self.sender.send(cmd, group=board)) or ok
            self.sender.send(layout_command(strips, stage), group="extra")   # simulador: todo
            return ok
        except Exception:  # noqa: BLE001
            log.exception("No se pudo enviar el montaje")
            return False

    def send_brightness(self) -> bool:
        """Envía la intensidad máxima (%) y la de los destellos al ESP32 y al simulador."""
        from .commands import LightCommand
        level = max(0, min(100, int(self.cfg.lights.brightness)))
        flash = max(0, min(100, int(self.cfg.lights.flash_brightness)))
        try:
            return bool(self.sender.send(LightCommand("brightness", {"level": level, "flash": flash})))
        except Exception:  # noqa: BLE001
            log.exception("No se pudo enviar la intensidad")
            return False

    def set_mic(self, mode: str, every_s: float = 10.0) -> bool:
        """Modo micrófono de las placas: «on» (siguen lo que oyen), «off» o «auto». Se envía al cambiar y,
        como el UDP puede perder un paquete, se repite cada `every_s` segundos."""
        import time
        from .commands import LightCommand
        now = time.monotonic()
        if mode == getattr(self, "_mic_mode", None) and now - getattr(self, "_mic_sent", 0.0) < every_s:
            return False
        self._mic_mode, self._mic_sent = mode, now
        try:
            return bool(self.sender.send(LightCommand("mic", {"mode": mode})))
        except Exception:  # noqa: BLE001
            log.exception("No se pudo enviar el modo micrófono")
            return False

    def set_brightness(self, level: int, save: bool = True) -> bool:
        """Cambia la intensidad máxima (0-100 %): la envía y, si `save`, la guarda (config.local.json)."""
        from rkbx_practice.config import save_value
        self.cfg.lights.brightness = max(0, min(100, int(level)))
        if save and self.cfg.source_path is not None:
            save_value(self.cfg.source_path, ["lights", "brightness"], self.cfg.lights.brightness)
        return self.send_brightness()

    def set_mode(self, mode: str, save: bool = True) -> str:
        """Cambia el estilo de las luces («energia» o «ambiente»). Los temas se rehacen con él al volver
        a sonar (los eventos a mano se conservan)."""
        from rkbx_practice.config import save_value
        mode = "ambiente" if str(mode).lower() in ("ambiente", "ambient") else "energia"
        if mode != self.cfg.lights.mode:
            self.cfg.lights.mode = mode
            with self._lock:
                self._shows.clear()
        if save and self.cfg.source_path is not None:
            save_value(self.cfg.source_path, ["lights", "mode"], mode)
        return mode

    def set_flash_brightness(self, level: int, save: bool = True) -> bool:
        """Cambia la intensidad de los destellos (flash, strobe, golpe del drop), 0-100 %."""
        from rkbx_practice.config import save_value
        self.cfg.lights.flash_brightness = max(0, min(100, int(level)))
        if save and self.cfg.source_path is not None:
            save_value(self.cfg.source_path, ["lights", "flash_brightness"], self.cfg.lights.flash_brightness)
        return self.send_brightness()

    def set_layout(self, strips, save: bool = True, stage: tuple[float, float] | None = None,
                   controllers=None, objects=None) -> bool:
        """Cambia el montaje (y, si se dan, el tamaño de la sala y las placas): config (si `save`),
        simulador y placas ESP32."""
        from rkbx_practice.config import save_value
        from .layout import add_missing, layout_to_config, needs_restart, normalize_layout
        controllers = list(controllers) if controllers is not None else self.controllers
        strips = normalize_layout(layout_to_config(strips, controllers=controllers))
        controllers = add_missing(controllers, strips)      # más de 4 tiras en una placa: placas nuevas
        restart = needs_restart(self.layout, strips)
        objects = list(objects) if objects is not None else self.objects
        self.cfg.lights.layout = layout_to_config(strips, stage or self.stage, controllers, objects)
        if hasattr(self.sender, "set_groups"):
            from .layout import controller_targets
            self.sender.set_groups(controller_targets(controllers))
        if save and self.cfg.source_path is not None:
            save_value(self.cfg.source_path, ["lights", "layout"], self.cfg.lights.layout)
        if self.simulator is not None:
            self.simulator.layout = self.cfg.lights.layout
        ok = self.send_layout()
        # Al cambiar el montaje, el ESP32 (y el simulador) vacían las zonas y, si cambian pines o
        # el nº de tiras, el ESP32 se reinicia: hay que volver a mandar el efecto que toca ahora
        # (visto en real: una tira nueva no se encendía hasta el siguiente cambio de sección).
        self.engine.resync()
        if restart and self.engine.schedule is not None:
            for delay in (4.0, 8.0):             # cuando el ESP32 ya ha vuelto a la Wi-Fi
                self.engine.schedule(delay, self.engine.resync)
        return ok

    # --- simulador en el navegador -----------------------------------
    def start_simulator(self) -> str:
        """Arranca el simulador dentro de la app y envía también a él. Devuelve la URL."""
        from .simulator import LightSimulator
        lc = self.cfg.lights
        if self.simulator is None:
            sim = LightSimulator(udp_port=lc.simulator_port, http_port=lc.simulator_http_port,
                                 leds=lc.simulator_leds, effects=lc.effects, layout=lc.layout,
                                 language=lambda: self.cfg.ui.language)
            try:
                sim.start()
            except OSError:
                # Puerto ocupado: ya hay un simulador abierto (p. ej. `lights simulate`). Antes esto
                # daba error y no se le enviaba nada; ahora se usa ese simulador.
                sim.stop()
                log.info("Simulador ya en marcha en el puerto %s: se usa ese", lc.simulator_port)
                if hasattr(self.sender, "add_target"):
                    self.sender.add_target("127.0.0.1", lc.simulator_port)
                self.external_simulator = True
                return f"http://127.0.0.1:{lc.simulator_http_port}/"
            self.simulator = sim
            sim.forward = self.forward_to_boards           # botones de prueba → también a las luces
            if hasattr(self.sender, "add_target"):
                self.sender.add_target("127.0.0.1", sim.udp_addr[1])
        return self.simulator.url

    def forward_to_boards(self, cmd: dict) -> bool:
        """Envía un comando (dict con «fx») solo a las placas, no al simulador (ya lo tiene)."""
        from .commands import LightCommand
        params = dict(cmd)
        fx = str(params.pop("fx", ""))
        if not fx:
            return False
        try:
            if hasattr(self.sender, "groups"):
                return bool(self.sender.send(LightCommand(fx, params), group="boards"))
            return bool(self.sender.send(LightCommand(fx, params)))
        except Exception:  # noqa: BLE001
            log.exception("No se pudo enviar a las luces")
            return False

    # --- sesión pregrabada (acceso limitado, replay.py) ---------------
    def start_replay(self, replay, on_status=None) -> None:
        """Las luces siguen una sesión grabada en vez del programa de DJ: el motor de siempre, con
        el espectáculo y la rejilla que lleva la propia sesión."""
        from .replay import ReplayPlayer
        self.stop_replay()
        eng = self.engine
        self._live_lookups = (eng.shows, eng.grids, eng.track_bpm, eng.track_palette)
        from .palette import palette_for
        eng.shows, eng.grids, eng.track_bpm = replay.show, replay.grid, replay.track_bpm
        eng.track_palette = lambda tid: palette_for(None, tid) if tid else None
        eng.enabled = True
        self.send_layout()
        self.send_brightness()
        self.replay_player = ReplayPlayer(replay, eng.update, poll_s=self.cfg.live.poll_interval_ms / 1000.0)
        self.replay_player.start()

    def stop_replay(self) -> None:
        player = getattr(self, "replay_player", None)
        if player is not None:
            player.stop()
            self.replay_player = None
        lookups = getattr(self, "_live_lookups", None)
        if lookups is not None:
            eng = self.engine
            eng.shows, eng.grids, eng.track_bpm, eng.track_palette = lookups
            self._live_lookups = None

    @property
    def replaying(self) -> bool:
        player = getattr(self, "replay_player", None)
        return player is not None and player.running

    # --- páginas web de Mixlight en el PC (Escenario, Mis tiras) ---------------
    def start_web(self, lang: str = "es") -> "LightsWebServer":
        """Arranca (una vez) el servidor local de las páginas de Mixlight. Devuelve el servidor."""
        from .webserver import LightsWebServer
        if self.web is None:
            web = LightsWebServer(self.cfg, self, lang=lang)
            web.start()
            self.web = web
        self.web.lang = lang if lang in ("es", "en") else "es"
        return self.web

    def web_url(self, page: str, lang: str = "es") -> str:
        """Dirección de una página de Mixlight («escenario», «tiras») para abrirla en el navegador."""
        return self.start_web(lang).url(page)

    def stop_web(self) -> None:
        if self.web is not None:
            self.web.stop()
            self.web = None

    def stop_simulator(self) -> None:
        if self.simulator is not None:
            if hasattr(self.sender, "remove_target"):
                self.sender.remove_target("127.0.0.1", self.simulator.udp_addr[1])
            self.simulator.stop()
            self.simulator = None

    # --- para el bucle en vivo (sin bloquear) -------------------------
    def track_updated(self, track: Track) -> None:
        """El tema se acaba de añadir o analizar: si no se le pudo hacer el archivo de luces, se intenta otra vez."""
        with self._lock:
            if self._shows.get(track.id, True) is None:
                del self._shows[track.id]
                self.problems.pop(track.id, None)

    def cached_show(self, track_id: str | None) -> LightShow | None:
        if not track_id:
            return None
        with self._lock:
            if track_id in self._shows:
                return self._shows[track_id]
            if track_id in self._pending:
                return None
            self._pending.add(track_id)
        track = self.library.track(track_id)

        def work() -> None:
            try:
                if track is not None:
                    self.load_or_generate(track)
            except Exception:  # noqa: BLE001
                log.exception("No se pudo preparar el archivo de luces de %s", track_id)
                with self._lock:
                    self._shows[track_id] = None
            finally:
                with self._lock:
                    self._pending.discard(track_id)

        threading.Thread(target=work, name="lights-show", daemon=True).start()
        return None


def _norm_key(key: str) -> str:
    """Rutas iguales aunque cambien las barras o las mayúsculas (Windows)."""
    k = str(key).strip()
    if k.lower().startswith("file://"):
        k = k[7:]
    return k.replace("\\", "/").lower()
