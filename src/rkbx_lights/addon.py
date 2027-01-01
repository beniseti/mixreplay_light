"""Enganche del complemento de luces con la app (ver ``rkbx_practice/addons.py``)."""

from __future__ import annotations

import logging

from .config import ensure_config
from rkbx_practice.ui.i18n import tr

log = logging.getLogger(__name__)

ID = "lights"
NAME = "Luces"


def setup(cfg) -> None:
    ensure_config(cfg)
    from rkbx_practice import paths
    if paths.installed_mode():
        # Instalada: los archivos de efectos por tema van con los datos del usuario.
        from pathlib import Path
        if not Path(cfg.lights.events_dir).is_absolute():
            cfg.lights.events_dir = str(paths.user_data_dir() / "lights")
    from .i18n_en import EN as LIGHTS_EN
    from rkbx_practice.ui import i18n
    for k, v in LIGHTS_EN.items():
        i18n.EN.setdefault(k, v)


class LightsExtension:
    """Lo que el complemento añade al controlador: ``ctl.lights`` (motor y envío) y
    ``ctl.set_lights_enabled``. El gestor (abre un socket UDP) se crea al usarlo."""

    provides = ("lights", "_lights", "set_lights_enabled", "lights_requirement",
                "start_lights_demo", "stop_lights_demo")

    def __init__(self, ctl):
        self.ctl = ctl
        self._lights = None
        from .requirements import check
        # ¿Hay posición y fader? (CLAUDE.md §19). Se rehace con cada cambio de estado de la conexión.
        self.lights_requirement = check(None)

    @property
    def lights(self):
        if self._lights is None:
            from .manager import LightsManager
            self._lights = LightsManager(self.ctl.cfg, self.ctl.library, self.ctl.grids)
        return self._lights

    def set_lights_enabled(self, on: bool) -> None:
        self.lights.engine.enabled = on
        if on:
            self.lights.send_layout()     # el ESP32 siempre con el montaje de config.json
            self.lights.send_brightness()

    def on_status(self, status) -> None:
        from .requirements import check
        poller = getattr(self.ctl, "poller", None)
        backend = getattr(self.ctl, "backend", None)
        self.lights_requirement = check(status, getattr(poller, "_disabled", ()),
                                        getattr(backend, "capabilities", None))

    def start_lights_demo(self) -> None:
        """Acceso limitado: las luces siguen la sesión de ejemplo de la web (puede tardar: red)."""
        from .demo_session import load_demo
        replay = load_demo(self.ctl.cfg)
        self.lights.start_replay(replay)

    def stop_lights_demo(self) -> None:
        if self._lights is not None:
            self._lights.stop_replay()

    def on_snapshot(self, snap) -> None:
        lights = self._lights
        if lights is None or not lights.engine.enabled:
            return
        req = self.lights_requirement
        # Acceso limitado: las placas con micrófono siguen la música que oyen (salvo con la sesión de ejemplo).
        mic = req.state in ("limited", "calibrate") and not lights.replaying and self.ctl.cfg.lights.mic_when_limited
        lights.set_mic("on" if mic else "auto")
        if lights.replaying:
            return
        if not req.live_allowed:
            # Sin posición o fader (o sin offsets) no se sigue el directo: acceso limitado.
            lights.engine.status = req.message or tr("Esperando al programa de DJ…")
            if mic:
                lights.engine.status += tr(" Las placas con micrófono siguen la música que oyen.")
            return
        try:
            lights.engine.update(snap)
        except Exception as exc:  # noqa: BLE001  (las luces nunca deben parar el bucle)
            log.exception("Error en el motor de luces")
            lights.engine.status = tr("Error en el motor de luces: {error}", error=repr(exc))

    def on_track(self, track) -> None:
        if self._lights is not None:
            self._lights.track_updated(track)

    def on_live_start(self) -> None:
        if self.ctl.cfg.lights.enabled:
            self.set_lights_enabled(True)


def attach(ctl) -> None:
    setup(ctl.cfg)
    ext = LightsExtension(ctl)
    ctl.extensions[ID] = ext
    ctl.snapshot_hooks.append(ext.on_snapshot)
    ctl.live_start_hooks.append(ext.on_live_start)
    ctl.status_hooks.append(ext.on_status)
    ctl.track_hooks.append(ext.on_track)
    # Cada sesión grabada lleva el análisis de sus temas (para la sesión de ejemplo y la vista previa).
    recorder = getattr(ctl, "recorder", None)
    if recorder is not None and hasattr(recorder, "mix_extras"):
        from .analysis import read_track_analysis
        from .replay import LIGHTS_KEY, session_lights_block

        def show_for(track: dict, analysis):
            # El archivo de efectos del usuario (con sus subescenas); si no, el automático con sus reglas.
            from .palette import palette_for
            from .show import ShowStore, generate_show
            tid = str(track.get("id") or "")
            old = ShowStore(ctl.cfg.resolve_path(ctl.cfg.lights.events_dir)).load(tid) if tid else None
            if old is not None and not old.stale(ctl.cfg.lights.mode):
                return old
            return generate_show(tid, "", analysis, ctl.cfg.lights.active_rules(),
                                 palette_for(track.get("camelot"), tid or None),
                                 chorus_min_beats=ctl.cfg.lights.chorus_min_beats, mode=ctl.cfg.lights.mode).keep_manual_from(old)
        def analyze(path: str):
            a = read_track_analysis(path)
            if (a is None or not a.bands) and ctl.cfg.lights.audio_fallback and ctl.library is not None:
                t = ctl.library.track_by_file_path(path) if hasattr(ctl.library, "track_by_file_path") else None
                t = t or next((x for x in ctl.library.all_tracks() if x.analysis_path and x.analysis_path in path), None)
                if t is not None:
                    a = ctl.lights.audio_analysis(t, a) or a     # análisis propio del audio
            return a
        recorder.mix_extras[LIGHTS_KEY] = lambda tracks: session_lights_block(tracks, analyze, show_for)


def register_cli(sub) -> None:
    from .cli import register
    register(sub)


def before_app() -> None:
    """El navegador integrado (panel lateral de luces) debe cargarse antes de la QApplication."""
    try:
        from PySide6.QtCore import QCoreApplication, Qt
        QCoreApplication.setAttribute(Qt.AA_ShareOpenGLContexts)
        import PySide6.QtWebEngineWidgets  # noqa: F401
    except ImportError:
        pass


def install_ui(window):
    from .ui.page import LightsUi
    return LightsUi(window)
