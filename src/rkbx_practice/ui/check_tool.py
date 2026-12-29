"""«Comprobar mi equipo» en un solo .exe, sin instalar nada (pedido del usuario, 27 diciembre 2026).

Abre directamente la ventana de :mod:`.setup_check`, sin cuenta ni ventana principal: espera a que se abra un
programa de DJ, se conecta en solo lectura y va marcando los pasos. No deja nada en el PC: las tablas de offsets
que descarga van a una carpeta temporal que se borra al cerrar (``RKBX_DATA_DIR``). Si no encuentra los controles de
esa versión, avisa al servidor de cuál es (:mod:`rkbx_practice.compat_report`).

El .exe lo hace ``packaging/build_check.bat``. Desde el código: ``python packaging/check_launcher.py``.
``--autotest ARCHIVO`` comprueba que el .exe lleva todo lo que necesita (lo usa ese .bat) y escribe el resultado.
"""

from __future__ import annotations

import json
import logging
import os
import shutil
import tempfile
import threading
from pathlib import Path
from types import SimpleNamespace

from .. import compat_report
from ..config import AppConfig, load_config
from ..dj import detect_running
from ..library.memory_library import InMemoryLibrary
from ..live import LivePipeline, LivePoller, SnapshotEnricher

log = logging.getLogger(__name__)

LOOK_EVERY_S = 1.0


class LiveCheck:
    """Lo que la ventana necesita de la app: configuración, programa de DJ, biblioteca y lectura en vivo."""

    def __init__(self, cfg: AppConfig, running=detect_running):
        self.cfg, self.running = cfg, running
        self.ctl = SimpleNamespace(backend=None)
        self.library: InMemoryLibrary | None = None
        self.opening: str | None = None         # programa ya abierto, leyendo su biblioteca
        self._status = None
        self._last_snapshot = None
        self._poller: LivePoller | None = None
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, name="check", daemon=True)

    def live_status(self):
        return self._status

    # --- lo que avisa la lectura en vivo (en su hilo) -----------------------------
    def on_status(self, status) -> None:
        self._status = status

    def on_snapshot(self, snap) -> None:
        self._last_snapshot = snap

    def on_events(self, events) -> None:
        pass

    # --- buscar el programa abierto -------------------------------------------------
    def start(self) -> None:
        compat_report.install(self.cfg, checker=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._thread.join(2.0)
        if self._poller is not None:
            self._poller.stop()

    def _run(self) -> None:
        while not self._stop.is_set():
            try:
                self.look()
            except Exception:  # noqa: BLE001  (se vuelve a intentar)
                log.exception("Buscando el programa de DJ")
                self.opening = None
            self._stop.wait(LOOK_EVERY_S)

    def look(self) -> None:
        """Se queda con el programa que ya usaba mientras siga abierto; si no, con el que haya."""
        found = self.running()
        if not found or self.ctl.backend in found:
            return
        backend = found[0]
        self.opening = backend.name
        if self._poller is not None:
            self._poller.stop()
        self._poller = self._status = self._last_snapshot = None
        try:
            library = backend.open_library(self.cfg)
        except Exception:  # noqa: BLE001  (sin biblioteca solo faltan los títulos)
            log.exception("Biblioteca de %s", backend.name)
            library = InMemoryLibrary([], [], {})
        if self._stop.is_set():
            return
        self.library, self.ctl.backend = library, backend
        enricher = SnapshotEnricher(library, self.cfg.live.position_jump_tolerance_s,
                                    empty_without_bpm=self.cfg.live.empty_deck_without_bpm)
        self._poller = LivePoller(self.cfg, lambda: backend.make_source(self.cfg, library), enricher,
                                  LivePipeline(self.cfg), self, software=backend.name)
        self._poller.start()
        self.opening = None


def make_app(lang: str | None = None):
    from PySide6.QtCore import QLocale
    from PySide6.QtGui import QIcon
    from PySide6.QtWidgets import QApplication
    from ..branding import APP_NAME, ICON_FILE
    from . import collector, theme
    from .i18n import set_language
    app = QApplication.instance() or QApplication([])
    collector.install(app)
    if lang is None:
        lang = "es" if QLocale.system().name().split("_")[0] in ("es", "ca", "gl", "eu") else "en"
    set_language(lang)
    app.setStyle("Fusion")
    app.setApplicationName(APP_NAME)
    theme.install(app, "neon")
    icon = Path(__file__).resolve().parent / "assets" / ICON_FILE
    if icon.is_file():
        app.setWindowIcon(QIcon(str(icon)))
    return app


def autotest(cfg: AppConfig, out: Path) -> int:
    """¿Lleva el .exe todo lo que hace falta? Solo números y errores: nada de la biblioteca de nadie."""
    from ..dj import all_backends, detect_installed
    from ..dj.midi import input_names
    from ..memory.offset_store import search_dirs
    from ..memory.process import ProcessNotFound, attach
    from .setup_check import SetupCheckDialog
    res: dict = {"errors": []}

    def attempt(name, fn):
        try:
            res[name] = fn()
        except Exception as exc:  # noqa: BLE001
            res["errors"].append(f"{name}: {type(exc).__name__}: {exc}")

    def window():
        make_app()
        dlg = SetupCheckDialog(LiveCheck(cfg, running=lambda: []), standalone=True)
        dlg.timer.stop()
        return not dlg.grab().isNull()

    def no_process():
        import pymem  # noqa: F401
        try:
            attach("no-existe.exe")
        except ProcessNotFound:
            return True

    def tables():
        n = sum(1 for d in search_dirs(cfg) for _ in Path(d).glob("[0-9]*.json"))
        if not n:
            raise FileNotFoundError("sin tablas de offsets")
        return n

    attempt("window", window)
    attempt("memory", no_process)
    attempt("numpy", lambda: __import__("numpy").__version__)
    attempt("midi", lambda: len(input_names()))
    attempt("offset_tables", tables)
    for b in detect_installed(cfg):
        attempt(b.id, lambda b=b: len(b.open_library(cfg).all_tracks()))
    res["programs"] = len(all_backends())
    out.write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    return 1 if res["errors"] else 0


def main(argv: list[str]) -> int:
    own = "RKBX_DATA_DIR" not in os.environ
    if own:
        os.environ["RKBX_DATA_DIR"] = tempfile.mkdtemp(prefix="mixlight-check-")
    try:
        cfg = load_config()
        cfg.source_path = None                  # no se guarda ningún ajuste
        cfg.dj.software = "auto"
        if argv[:1] == ["--autotest"]:
            return autotest(cfg, Path(argv[1]))
        from .setup_check import SetupCheckDialog
        app = make_app(argv[1] if argv[:1] == ["--lang"] else None)
        live = LiveCheck(cfg)
        dlg = SetupCheckDialog(live, standalone=True)
        live.start()
        dlg.show()
        try:
            return app.exec()
        finally:
            live.stop()
    finally:
        if own:
            shutil.rmtree(os.environ.pop("RKBX_DATA_DIR"), ignore_errors=True)


__all__ = ["LiveCheck", "autotest", "main", "make_app"]
