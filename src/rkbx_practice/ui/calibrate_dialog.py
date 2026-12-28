"""Calibrar el programa de DJ desde la ventana (menú Opciones → «Calibrar o probar el programa de DJ…»).

Pedido del usuario (14 diciembre 2026): la ventana elige sola qué programa calibra (el que está abierto;
si hay varios, un desplegable). Rekordbox calibra todo; Serato DJ, posición, BPM, fader, EQ y TRIM
(el tema sale de su historial) moviendo la controladora (no tiene mezclador en pantalla) y se guarda en
``offsets/serato/<versión>.json``; Mixxx y VirtualDJ no lo necesitan. Desde el 28 de diciembre de 2026
Serato tampoco: Serato y Mixxx se leen por el nombre de sus controles, y «Probar» enseña todo lo que dan.

Pedido del usuario: que quien tenga una versión de Rekordbox sin offsets pueda calibrarla él
mismo, **probar** el resultado y **guardarlo**, sin consola. Es el mismo asistente que
``python -m tools.offset_detect`` (``rkbx_practice.offset_detect.wizard``), con su consola
sustituida por :class:`GuiConsole`:

- ``action(texto)`` muestra la instrucción en grande y espera al botón «Hecho»;
- ``ask(texto)`` / ``ask_float(texto)`` piden un valor en un campo de texto («Aceptar»);
- ``say(texto)`` va al registro.

El asistente corre en otro hilo; la consola lo bloquea hasta que el usuario responde.
«Cancelar» hace que la siguiente llamada a la consola lance :class:`CalibrationCancelled`.
Los mensajes del asistente siguen en español (son de diagnóstico).

Qué calibrar se elige en una tabla **deck × dato** que marca lo que ya hay (✓) y lo que falta;
«Marcar lo que falta» lo selecciona solo (pedido del usuario). **Cada dato se guarda en cuanto
termina** en ``paths.user_offsets_dir()/<versión>.json`` (decisión del usuario: no se pierde lo
hecho si se cancela; volver a calibrar un dato lo sustituye, los demás no se tocan). Al acabar o
cancelar, si se guardó algo, se pide a la ventana que vuelva a conectar.
Solo se LEE la memoria de Rekordbox: nunca se escribe en ella.
"""

from __future__ import annotations

import copy
import json
import logging
import shutil
import sys
import threading
from pathlib import Path
from typing import Callable

from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import (QCheckBox, QDialog, QFrame, QGroupBox, QHBoxLayout, QHeaderView,
                               QLabel, QLineEdit, QMessageBox, QPlainTextEdit, QPushButton, QScrollArea,
                               QProgressBar, QSizePolicy, QSplitter, QWidget,
                               QTableWidget, QTableWidgetItem, QVBoxLayout)

from .i18n import tr
from .live_mixer import clock_text
from .step_picture import StepPicture
from ..config import AppConfig
from ..offset_detect.visual import step_visual

log = logging.getLogger(__name__)

# Tabla «Qué calibrar»: filas por deck y filas globales. El deck master no se pide (CLAUDE.md §13).
CAL_DECK_ROWS = [("track_path", "Tema cargado"), ("bpm", "BPM"), ("position", "Posición"),
                 ("fader", "Fader"), ("eq_high", "EQ agudos (HI)"), ("eq_mid", "EQ medios (MID)"),
                 ("eq_low", "EQ graves (LOW)"), ("gain", "TRIM"), ("color_fx", "COLOR")]
CAL_GLOBAL_ROWS = [("crossfader", "Crossfader"), ("color_fx_type", "Tipo de Color FX"),
                   ("beat_fx_on", "Beat FX encendido"), ("beat_fx_type", "Beat FX (efecto)"),
                   ("beat_fx_beat", "Beat FX (beat)"), ("beat_fx_channel", "Beat FX (canal)"),
                   ("beat_fx_level", "Beat FX (nivel)")]
# Lo que se marca al abrir si falta (lo necesario para tachar temas y detectar transiciones).
BASIC_FIELDS = ["track_path", "bpm", "position", "fader", "eq_low"]

# Filas de la tabla de «Probar»: (campo de offsets, atributo de DeckState/MixerState, etiqueta)
DECK_ROWS = [("track_path", "track_path", "Tema cargado"), ("bpm", "bpm", "BPM"),
             ("position", "position_s", "Posición"), ("fader", "fader", "Fader"),
             ("eq_high", "eq_high", "EQ agudos"), ("eq_mid", "eq_mid", "EQ medios"),
             ("eq_low", "eq_low", "EQ graves"), ("gain", "gain", "TRIM"),
             ("color_fx", "color_fx", "COLOR"), ("is_master", "is_master", "Master")]
GLOBAL_ROWS = [("crossfader", "Crossfader"), ("color_fx_type", "Tipo de Color FX"),
               ("beat_fx_on", "Beat FX encendido"), ("beat_fx_type", "Beat FX (efecto)"),
               ("beat_fx_beat", "Beat FX (beat)"), ("beat_fx_level", "Beat FX (nivel)"),
               ("beat_fx_channel", "Beat FX (canal)")]
# Botones de cada deck (lista de controles de Rekordbox, `DeckControls`): se leen por su nombre, no se calibran
CONTROL_ROWS = [("status", "Estado del deck"), ("tempo_pct", "Tempo"), ("key_shift", "Cambio de clave (semitonos)"),
                ("master", "MASTER"), ("sync", "SYNC"), ("key_sync", "KEY SYNC"), ("master_tempo", "MASTER TEMPO"),
                ("slip", "SLIP"), ("quantize", "QUANTIZE"), ("phones", "Cascos (CUE del canal)"), ("loop", "Loop puesto"),
                ("cue_s", "Punto CUE"), ("near_hot_cue", "Hot cue anterior más cercano"), ("hot_pad", "Hot cue pulsado"),
                ("jump_pad", "Pad de beat jump pulsado"), ("pad_fx", "Pad de Pad FX pulsado")]
# Lo que cada programa no da: su fila no sale
NOT_GIVEN = {"rekordbox": {"hot_pad"}, "mixxx": {"key_sync", "pad_fx"},
             "serato": {"master", "cue_s", "near_hot_cue", "pad_fx"}}
# Programas que se leen por el nombre de sus controles, sin calibrar: «Probar» enseña lo mismo que lee la app en vivo
BY_NAME = ("serato", "mixxx")
# Los seis efectos de Rekordbox (`MixerState.fx_slots`), de la misma lista
FX_ROWS = [f"FX{u}-{s}" for u in (1, 2) for s in (1, 2, 3)]
PERCENT_FIELDS = {"fader", "eq_high", "eq_mid", "eq_low", "gain", "color_fx", "crossfader",
                  "beat_fx_level"}


class CalibrationCancelled(Exception):
    """El usuario pulsó «Cancelar»: el asistente se detiene en el siguiente paso."""


class CalibrationUnavailable(RuntimeError):
    """No se puede calibrar aquí (no es Windows, Rekordbox cerrado, falta numpy…)."""


# ---------------------------------------------------------------------------
# Consola del asistente → ventana
# ---------------------------------------------------------------------------
class GuiConsole(QObject):
    """Misma interfaz que ``wizard.Console``, pero responde el usuario desde la ventana.

    Se llama desde el hilo del asistente; las señales llegan al hilo de la ventana.
    """
    said = Signal(str)
    action_requested = Signal(str)
    ask_requested = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._answered = threading.Event()
        self._cancelled = threading.Event()
        self._answer: str | None = None

    # --- desde la ventana ---
    def answer(self, value: str | None = None) -> None:
        self._answer = value
        self._answered.set()

    def cancel(self) -> None:
        self._cancelled.set()
        self._answered.set()

    @property
    def cancelled(self) -> bool:
        return self._cancelled.is_set()

    # --- desde el asistente ---
    def _check(self) -> None:
        if self._cancelled.is_set():
            raise CalibrationCancelled()

    def _wait(self, signal, text: str) -> str:
        self._check()
        self._answered.clear()
        self._answer = None
        signal.emit(text)
        self._answered.wait()
        self._check()
        return self._answer or ""

    def say(self, text: str) -> None:
        self._check()
        self.said.emit(text)

    def action(self, text: str) -> None:
        self._wait(self.action_requested, text)

    def ask(self, text: str) -> str:
        return self._wait(self.ask_requested, text).strip()

    def ask_float(self, text: str) -> float:
        from ..offset_detect.wizard import parse_time_or_float
        while True:
            raw = self.ask(text).replace(",", ".")
            try:
                return parse_time_or_float(raw)
            except ValueError:
                self.say("    Valor no válido, prueba otra vez (ej.: 128.00 o 1:05.3)")


class _Runner(QObject):
    """Ejecuta el asistente en otro hilo y devuelve el final al hilo de la ventana."""
    done = Signal(object)
    failed = Signal(str)
    cancelled = Signal()

    def run(self, fn: Callable[[], object]) -> threading.Thread:
        def target():
            try:
                self.done.emit(fn())
            except CalibrationCancelled:
                self.cancelled.emit()
            except Exception as exc:  # noqa: BLE001  (se muestra en la ventana)
                log.exception("Error en la calibración")
                self.failed.emit(f"{type(exc).__name__}: {exc}")
        t = threading.Thread(target=target, name="rkbx-calibrate", daemon=True)
        t.start()
        return t


# ---------------------------------------------------------------------------
# Acceso a Rekordbox (inyectable para los tests)
# ---------------------------------------------------------------------------
def _process_names(cfg: AppConfig, software_id: str) -> tuple[str, ...]:
    if software_id == "rekordbox":
        return (cfg.rekordbox.process_name,)
    from ..dj import get_backend
    return tuple(get_backend(software_id).process_names)


def _program_name(software_id: str) -> str:
    from ..dj import get_backend
    try:
        return get_backend(software_id).name
    except ValueError:
        return software_id


def default_memory_factory(cfg: AppConfig, software_id: str = "rekordbox"):
    """Memoria del proceso para el escáner (``memscan.Memory``) o CalibrationUnavailable."""
    program = _program_name(software_id)
    if sys.platform != "win32":
        raise CalibrationUnavailable(tr("La calibración solo funciona en Windows, con {program} abierto.",
                                        program=program))
    try:
        import numpy  # noqa: F401
        import pymem  # noqa: F401
    except ImportError as exc:
        raise CalibrationUnavailable(tr("Falta una dependencia para calibrar ({name}). Instálala con: "
                                        "pip install numpy pymem", name=exc.name or "numpy")) from exc
    from ..offset_detect.memscan import WinProcessMemory
    last = None
    for name in _process_names(cfg, software_id):
        try:
            return WinProcessMemory(name)
        except Exception as exc:  # noqa: BLE001
            last = exc
    raise CalibrationUnavailable(tr("{program} no está abierto (o no se puede leer su memoria). "
                                    "Ábrelo y pulsa «Buscar de nuevo».", program=program)) from last


def default_access_factory(cfg: AppConfig, software_id: str = "rekordbox"):
    from ..memory.process import ProcessNotFound, attach
    last = None
    for name in _process_names(cfg, software_id):
        try:
            return attach(name)
        except ProcessNotFound as exc:
            last = exc
    raise last or ProcessNotFound(software_id)


def detect_software(lister=None) -> tuple[list[str], list[str]]:
    """(calibrables abiertos, otros programas de DJ abiertos que no lo necesitan), por id."""
    from ..dj import detect_running
    from ..dj.memory_position import CALIBRATABLE
    try:
        running = [b.id for b in detect_running(lister)]
    except Exception:  # noqa: BLE001  (no se puede listar procesos: se supone Rekordbox)
        return [], []
    return [s for s in CALIBRATABLE if s in running], [s for s in running if s not in CALIBRATABLE]


def _close(obj) -> None:
    for target, name in ((obj, "close"), (getattr(obj, "pm", None), "close_process")):
        fn = getattr(target, name, None) if target is not None else None
        if callable(fn):
            try:
                fn()
            except Exception:  # noqa: BLE001
                pass
            return


def _version_of(mem) -> str | None:
    from ..memory.offsets import normalize_version
    v = getattr(mem, "version", None)
    try:
        v = v() if callable(v) else v
    except Exception:  # noqa: BLE001
        v = None
    return normalize_version(v) if v else None


def _fmt(field: str, value) -> str:
    if value is None:
        return "—"
    if field == "status":
        return tr({0: "vacío", 1: "sonando", 2: "en pausa", 3: "en el cue"}.get(value, "—"))
    if field == "tempo_pct":
        return f"{value:+.2f} %"
    if field == "key_shift":
        return f"{value:+d}" if value else "0"
    if field == "cue_s":
        field = "position"
    if isinstance(value, bool):
        return tr("sí") if value else tr("no")
    if field == "track_path":
        parts = [p for p in str(value).replace("\\", "/").split("/") if p]
        return "…/" + "/".join(parts[-3:-1]) if len(parts) > 2 else str(value)
    if field == "position":
        return clock_text(float(value))
    if field == "bpm":
        return f"{float(value):.2f}"
    if field in PERCENT_FIELDS and isinstance(value, (int, float)):
        return f"{float(value) * 100:.0f} %"
    if isinstance(value, float):
        return f"{value:.3g}"
    return str(value)


class _LiveSource:
    """La lectura en vivo de un programa (`DeckSource`), con la forma que espera «Probar»."""
    live = True

    def __init__(self, cfg: AppConfig, software_id: str, library=None):
        from ..dj import get_backend
        from ..state import ConnectionMode
        cfg = copy.deepcopy(cfg)
        cfg.mixer.crossfader_enabled = True
        cfg.rekordbox.decks = 4                       # los que tenga el programa, aunque la app use menos
        backend = get_backend(software_id)
        if getattr(getattr(library, "dj_backend", None), "id", None) != software_id:
            try:
                library = backend.open_library(cfg)
            except Exception as exc:  # noqa: BLE001  (sin biblioteca no salen los nombres; lo demás sí)
                log.info("«Probar» sin la biblioteca de %s: %s", backend.name, exc)
                library = None
        self.library = library
        self.decks = 4
        self.source = backend.make_source(cfg, library)
        try:
            self.status = self.source.connect()
        except Exception:
            self.source.close()
            raise
        if software_id == "rekordbox" and self.status.mode != ConnectionMode.FULL:
            self.source.close()
            raise RuntimeError(self.status.message)
        self._fields = dict(self.status.deck_fields or ())
        self.globals = {"crossfader", "color_fx_type"}

    def deck_fields(self, n: int):
        return self._fields.get(n, ())

    def title(self, deck) -> str | None:
        track = self.library.track(deck.track_id) if self.library is not None and deck.track_id else None
        if track is None and self.library is not None and deck.track_path:
            track = self.library.track_by_analysis_path(deck.track_path)
        if track is not None:
            return " - ".join(x for x in (track.artist, track.title) if x)
        return tr("(tema fuera de la biblioteca)") if (deck.track_path or "").startswith("mixxx:?") else None

    def read(self):
        return self.source.read()

    def close(self) -> None:
        self.source.close()


# ---------------------------------------------------------------------------
# Ventana
# ---------------------------------------------------------------------------
class CalibrateDialog(QDialog):
    #: (tipo, texto) cada vez que se muestra un paso: "action" o "ask" (útil para los tests).
    step_shown = Signal(str, str)
    #: Al terminar una ejecución: "done", "cancelled" o "failed".
    finished_run = Signal(str)
    #: Un dato encontrado y ya escrito en el archivo (desde el hilo del asistente).
    step_saved = Signal(str)
    #: Resultado de buscar controladoras (desde otro hilo)
    controllers_found = Signal(object)
    #: «Probar» sin tabla (Mixxx, Serato, Rekordbox): la lectura lista, o el error (desde otro hilo)
    source_ready = Signal(object)

    def __init__(self, cfg: AppConfig, parent=None, memory_factory=None, access_factory=None,
                 on_saved: Callable[[Path], None] | None = None,
                 library=None, simple: bool | None = None, controller_detector=None,
                 software: str | None = None, software_detector=None, source_factory=None):
        super().__init__(parent)
        self.cfg = cfg
        self.library = library             # para elegir los temas de calibración
        # Programa que se calibra (pedido del usuario): el que está abierto; si hay varios, desplegable.
        self.software_detector = software_detector or detect_software
        self.open_programs: list[str] = []
        self.other_programs: list[str] = []
        # Con una memoria inyectada (tests) y sin programa: Rekordbox, sin mirar los procesos del PC.
        if software is None and memory_factory is not None and software_detector is None:
            software = "rekordbox"
        self.software_id = software or "rekordbox"
        self._software_fixed = software is not None
        self.memory_factory = memory_factory or (lambda: default_memory_factory(cfg, self.software_id))
        self.access_factory = access_factory or (lambda: default_access_factory(cfg, self.software_id))
        self.source_factory = source_factory or (lambda sid: _LiveSource(cfg, sid, library))
        self._connecting = False          # «Probar» está buscando los controles del programa
        self.source_ready.connect(self._on_source)
        self.on_saved = on_saved
        # Modo sencillo (pedido del usuario: «más friendly para un usuario normal»): para los calibradores,
        # sin tabla ni registro técnico; calibra todo lo que falta, con barra de progreso.
        if simple is None:
            from ..cloud.account import should_submit_offsets
            try:
                simple = should_submit_offsets(cfg)
            except Exception:  # noqa: BLE001
                simple = False
        self.simple = bool(simple)
        self._plan_total = 0
        # Comprobación antes de empezar (modo sencillo): Rekordbox abierto y controladora conectada.
        from .. import devices
        self.controller_detector = controller_detector or devices.detect_controllers
        self.controllers: list[str] | None = None       # None = no se puede saber (no se bloquea)
        self._ctl_checked = False
        self._ctl_thread: threading.Thread | None = None
        self.version: str | None = None
        self.saved_in_run = False          # esta ejecución ya escribió algo en el archivo
        self.step_saved.connect(self._on_step_saved)
        self.controllers_found.connect(self._on_controllers)
        self.console: GuiConsole | None = None
        self._runner: _Runner | None = None
        self._thread: threading.Thread | None = None
        self._mode = "idle"                # "idle", "action", "ask", "busy"
        self._probe = None
        self._probe_timer = QTimer(self)
        self._probe_timer.timeout.connect(self._probe_tick)
        self._probe_hid: list[QWidget] = []            # lo que se quita de en medio mientras se prueba
        self._mem = None

        self.setWindowTitle(tr("Calibrar {program}", program=self.program))
        self.resize(860, 820)
        # Todo menos los botones va en una zona con desplazamiento: así los botones se ven siempre,
        # también en pantallas bajas (visto por el usuario: la ventana no cabía y no se veían).
        root = QVBoxLayout(self)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        body = QWidget()
        body.setObjectName("calBody")
        body.setStyleSheet("#calBody { background: transparent; }")
        scroll.viewport().setAutoFillBackground(False)
        scroll.setStyleSheet("QScrollArea { background: transparent; }")
        scroll.setWidget(body)
        root.addWidget(scroll, 1)
        self._scroll = scroll
        lay = QVBoxLayout(body)
        lay.setContentsMargins(0, 0, 6, 0)
        from . import neon, theme
        if theme.is_neon():                    # cabecera como la web
            root.setContentsMargins(20, 18, 20, 16)
            lay.setSpacing(10)
            self._kicker = neon.kicker(tr("Opciones"), "kickerCyan")
            self._title = neon.title(tr("Calibrar {program}", program=self.program), 15)
            lay.addWidget(self._kicker)
            lay.addWidget(self._title)

        intro = QLabel()
        intro.setWordWrap(True)
        lay.addWidget(intro)
        self._intro = intro
        # Modo sencillo: tres pasos en lenguaje llano en lugar del texto técnico
        self.simple_intro = QLabel()
        self.simple_intro.setWordWrap(True)
        self.simple_intro.setTextFormat(Qt.RichText)
        lay.addWidget(self.simple_intro)
        pre = QFrame()
        pre.setObjectName("card")
        pl = QVBoxLayout(pre)
        pl.addWidget(QLabel("<b>" + tr("Antes de empezar") + "</b>"))
        self.rb_check = QLabel()
        self.ctl_check = QLabel()
        for w in (self.rb_check, self.ctl_check):
            w.setWordWrap(True)
            w.setStyleSheet("font-size: 12pt;")
            pl.addWidget(w)
        self.decks_check = QLabel()
        self.decks_check.setWordWrap(True)
        self.decks_check.setProperty("role", "dim")
        pl.addWidget(self.decks_check)
        lay.addWidget(pre)
        self._precheck = pre
        self._pre_timer = QTimer(self)
        self._pre_timer.timeout.connect(self._precheck_tick)
        self.advanced_cb = QCheckBox(tr("Modo avanzado (elegir qué calibrar y ver los detalles técnicos)"))
        self.advanced_cb.setChecked(not self.simple)
        self.advanced_cb.toggled.connect(lambda on: self.set_simple(not on))
        lay.addWidget(self.advanced_cb)

        # --- versión ---
        row = QHBoxLayout()
        from PySide6.QtWidgets import QComboBox
        self.program_combo = QComboBox()
        self.program_combo.setToolTip(tr("Programa de DJ que se calibra"))
        self.program_combo.currentIndexChanged.connect(self._on_program_chosen)
        row.addWidget(self.program_combo)
        self.version_label = QLabel()
        self.version_label.setWordWrap(True)
        row.addWidget(self.version_label, 1)
        self.detect_btn = QPushButton(tr("Buscar de nuevo"))
        self.detect_btn.clicked.connect(self.detect)
        row.addWidget(self.detect_btn)
        lay.addLayout(row)

        # --- qué calibrar: tabla deck × dato ---
        box = QGroupBox(tr("Qué calibrar"))
        bl = QVBoxLayout(box)
        hint = QLabel(tr("Marca la casilla de lo que quieras calibrar. «✓ calibrado» = ya está (si lo marcas, se sustituye); «falta» = todavía no. Cada dato se guarda en cuanto termina. Lo que calibres en un deck se intenta también en los demás decks que falten (con unas pocas acciones)."))
        hint.setWordWrap(True)
        hint.setProperty("role", "dim")
        bl.addWidget(hint)
        self.n_decks = max(2, cfg.rekordbox.decks)
        self.grid = QTableWidget(len(CAL_DECK_ROWS) + len(CAL_GLOBAL_ROWS), self.n_decks)
        self.grid.setEditTriggers(QTableWidget.NoEditTriggers)
        self.grid.setSelectionMode(QTableWidget.NoSelection)
        self.grid.setHorizontalHeaderLabels([tr("Deck {n}", n=n) for n in range(1, self.n_decks + 1)])
        self.grid.setVerticalHeaderLabels([tr(lbl) for _f, lbl in CAL_DECK_ROWS]
                                          + [tr(lbl) + " · " + tr("global") for _f, lbl in CAL_GLOBAL_ROWS])
        self.grid.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        base = len(CAL_DECK_ROWS)
        for r in range(self.grid.rowCount()):
            cols = range(self.n_decks) if r < base else range(1)
            if r >= base:
                self.grid.setSpan(r, 0, 1, self.n_decks)
            for c in cols:
                it = QTableWidgetItem()
                it.setFlags(Qt.ItemIsEnabled | Qt.ItemIsUserCheckable)
                it.setCheckState(Qt.Unchecked)
                self.grid.setItem(r, c, it)
        self.grid.setMinimumHeight(240)
        bl.addWidget(self.grid)
        brow0 = QHBoxLayout()
        self.missing_btn = QPushButton(tr("Marcar lo que falta"))
        self.missing_btn.setToolTip(tr("Marca todo lo que aún no está calibrado (en todos los decks)"))
        self.missing_btn.clicked.connect(lambda: self.mark_missing(all_fields=True))
        self.clear_btn = QPushButton(tr("Desmarcar todo"))
        self.clear_btn.clicked.connect(self.clear_marks)
        brow0.addWidget(self.missing_btn)
        brow0.addWidget(self.clear_btn)
        brow0.addStretch(1)
        bl.addLayout(brow0)
        # El texto de ayuda ocupa varias líneas y el recuadro no lo cuenta al calcular su alto: sin
        # esto, los botones se pintaban encima de las últimas filas de la tabla.
        box.setMinimumHeight(self.grid.minimumHeight() + 170)
        lay.addWidget(box)
        self._grid_box = box

        # --- paso actual ---
        step = QFrame()
        step.setObjectName("suggestionPanel")
        # Texto del paso arriba y dibujo guía debajo (pedido del usuario)
        sl = QVBoxLayout(step)
        # Dibujo del control en la posición pedida (pedido del usuario: «que no sea texto»).
        self.picture = StepPicture()
        self.picture.setFixedSize(380, 320)           # más grande: es la guía principal
        self.step_label = QLabel(tr("Pulsa «Empezar calibración». Ten Rekordbox abierto y la controladora "
                                    "conectada."))
        self.step_label.setWordWrap(True)
        self.step_label.setMinimumHeight(70)
        self.step_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        # Con hoja de estilos (la del tema manda sobre setFont).
        self.step_label.setStyleSheet("font-size: 15pt; font-weight: 600;")
        self.step_label.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        sl.addWidget(self.step_label)
        sl.addWidget(self.picture, 0, Qt.AlignHCenter)
        self.progress = QProgressBar()
        self.progress.setTextVisible(True)
        self.progress.setVisible(False)
        sl.addWidget(self.progress)
        arow = QHBoxLayout()
        self.answer_edit = QLineEdit()
        self.answer_edit.setPlaceholderText(tr("Escribe aquí (p. ej. 128.00 o 1:05.3)"))
        self.answer_edit.returnPressed.connect(self._accept_answer)
        # «¿Qué tema has cargado?»: sugiere temas de la biblioteca mientras se escribe
        from PySide6.QtCore import QStringListModel
        from PySide6.QtWidgets import QCompleter
        self._track_model = QStringListModel(self)
        self.track_completer = QCompleter(self._track_model, self)
        self.track_completer.setCaseSensitivity(Qt.CaseInsensitive)
        self.track_completer.setFilterMode(Qt.MatchContains)
        self.track_completer.setMaxVisibleItems(12)
        arow.addWidget(self.answer_edit, 1)
        self.accept_btn = QPushButton(tr("Aceptar"))
        self.accept_btn.setProperty("role", "primary")
        self.accept_btn.clicked.connect(self._accept_answer)
        arow.addWidget(self.accept_btn)
        sl.addLayout(arow)
        self.done_btn = QPushButton(tr("Hecho"))
        self.done_btn.setProperty("role", "primary")
        self.done_btn.setMinimumHeight(48)
        self.done_btn.setStyleSheet("font-size: 13pt;")
        self.done_btn.clicked.connect(self._done)
        sl.addWidget(self.done_btn)
        lay.addWidget(step)
        self._step_panel = step

        self.log_view = QPlainTextEdit()
        self.log_view.setReadOnly(True)
        self.log_view.setMaximumBlockCount(5000)
        f = QFont("Consolas")
        f.setStyleHint(QFont.Monospace)
        self.log_view.setFont(f)
        self.split = QSplitter(Qt.Vertical)
        self.split.setChildrenCollapsible(False)
        self.split.addWidget(self.log_view)
        self.log_view.setMinimumHeight(120)
        self.details_btn = QPushButton(tr("Ver detalles técnicos"))
        self.details_btn.setCheckable(True)
        self.details_btn.toggled.connect(lambda on: (self.log_view.setVisible(on or not self.simple),
                                                     self.details_btn.setText(tr("Ocultar detalles técnicos")
                                                                              if on else tr("Ver detalles técnicos"))))
        lay.addWidget(self.details_btn, 0, Qt.AlignLeft)
        lay.addWidget(self.split, 1)

        # --- probar ---
        self.probe_table = QTableWidget(0, 1)
        self.probe_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.probe_table.verticalHeader().setVisible(True)
        self.probe_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.probe_table.setMinimumHeight(160)
        # Pedido del usuario: «Probar» visual, como la mesa de Rekordbox; la tabla queda en otra pestaña
        from PySide6.QtWidgets import QTabWidget
        from .live_mixer import LiveMixer
        self.probe_mixer = LiveMixer()
        self.probe_tabs = QTabWidget()
        self.probe_tabs.addTab(self.probe_mixer, tr("Mesa"))
        self.probe_tabs.addTab(self.probe_table, tr("Tabla"))
        self.probe_tabs.setVisible(False)
        self.probe_tabs.setMinimumHeight(400)
        self.split.addWidget(self.probe_tabs)

        self.status_label = QLabel()
        self.status_label.setWordWrap(True)
        self.status_label.setProperty("role", "dim")
        lay.addWidget(self.status_label)

        # --- botones ---
        brow = QHBoxLayout()
        self.start_btn = QPushButton(tr("Empezar calibración"))
        self.start_btn.setProperty("role", "primary")
        self.start_btn.clicked.connect(self.start)
        self.recheck_btn = QPushButton()
        self.recheck_btn.clicked.connect(self.start_recheck)
        self.probe_btn = QPushButton(tr("Probar"))
        self.probe_btn.setToolTip(tr("Lee los decks con lo calibrado: mueve faders, knobs y botones "
                                     "de la controladora y comprueba que los valores cambian."))
        self.probe_btn.clicked.connect(self.toggle_probe)
        self.cancel_btn = QPushButton(tr("Cancelar"))
        self.cancel_btn.clicked.connect(self.cancel)
        self.close_btn = QPushButton(tr("Cerrar"))
        self.close_btn.clicked.connect(self.close)
        for b in (self.start_btn, self.recheck_btn, self.probe_btn):
            brow.addWidget(b)
        brow.addStretch(1)
        brow.addWidget(self.cancel_btn)
        brow.addWidget(self.close_btn)
        root.addLayout(brow)

        self.unavailable: str | None = None
        self.published = False
        self._fill_programs()
        self._apply_program_texts()
        self.detect()
        self.mark_missing(all_fields=False)
        self.set_simple(self.simple)

    # --- programa de DJ -------------------------------------------------------------
    @property
    def program(self) -> str:
        return _program_name(self.software_id)

    @property
    def allowed_fields(self) -> set[str] | None:
        from ..dj.memory_position import calibration_fields
        return calibration_fields(self.software_id)

    @property
    def by_name(self) -> bool:
        """Se lee por el nombre de sus controles: no hace falta calibrarlo."""
        return self.software_id in BY_NAME

    @property
    def calibratable(self) -> bool:
        from ..dj.memory_position import CALIBRATABLE
        return self.software_id in CALIBRATABLE

    def _fill_programs(self) -> None:
        """Busca los programas abiertos y rellena el desplegable (solo se ve si hay que elegir)."""
        if self._software_fixed:
            self.open_programs, self.other_programs = [self.software_id], []
        else:
            self.open_programs, self.other_programs = self.software_detector()
        choices = self.open_programs + [s for s in self.other_programs if s in BY_NAME]
        if self.software_id not in choices and (not choices or self._software_fixed):
            choices.insert(0, self.software_id)
        if self.software_id not in choices:
            self._set_program(choices[0])
        combo = self.program_combo
        if [combo.itemData(i) for i in range(combo.count())] != choices:
            combo.blockSignals(True)
            combo.clear()
            for s in choices:
                combo.addItem(_program_name(s), s)
            combo.blockSignals(False)
        combo.setCurrentIndex(max(0, choices.index(self.software_id)))
        combo.setVisible(len(choices) > 1)

    def _on_program_chosen(self, index: int) -> None:
        sid = self.program_combo.itemData(index)
        if sid and sid != self.software_id and self._mode == "idle":
            self._set_program(sid)
            self.set_simple(self.simple)              # vuelve a enseñar lo que toca con este programa
            self.mark_missing(all_fields=self.simple)

    def _set_program(self, software_id: str) -> None:
        self.software_id = software_id
        self.version = None
        self._apply_program_texts()

    def _apply_program_texts(self) -> None:
        p = self.program
        allowed = self.allowed_fields
        for r, (f, _l) in enumerate(CAL_DECK_ROWS):
            self.grid.setRowHidden(r, allowed is not None and f not in allowed)
        for i, (f, _l) in enumerate(CAL_GLOBAL_ROWS):
            self.grid.setRowHidden(len(CAL_DECK_ROWS) + i, allowed is not None and f not in allowed)
        controller = allowed is not None        # sin mezclador en pantalla: con la controladora
        self._intro.setText(tr("Si tu versión de {program} no tiene offsets, la app no puede ver qué pasa en los "
                               "decks. Este asistente los busca: te pedirá acciones (cargar un tema, mover un "
                               "fader…) y leerá la memoria de {program} para encontrarlos. Solo lee: nunca "
                               "cambia nada de {program}.", program=p))
        self.simple_intro.setText(tr(
            "<b>Ayúdanos a que la app funcione con tu versión de {program}.</b> Tardarás unos 20 minutos y "
            "no se cambia nada de {program} ni de tu biblioteca.<br><br>"
            "<b>1.</b> Abre {program} y conecta la controladora.<br>"
            "<b>2.</b> Pulsa <b>«Empezar»</b> y haz lo que te enseña el dibujo: cargar un tema, mover un fader, "
            "girar un knob… Cuando lo hayas hecho, pulsa <b>«Hecho»</b>.<br>"
            "<b>3.</b> Al terminar, pulsa <b>«Probar»</b>, mueve la controladora y mira que los valores se "
            "mueven. Al cerrar la ventana podrás enviárnoslo.", program=p)
            + ("<br><br>" + tr("En {program} los faders y knobs se mueven <b>en la controladora</b>: no salen en "
                               "pantalla.", program=p) if controller else ""))
        self.recheck_btn.setText(tr("Comprobar tras reiniciar {program}", program=p))
        self.recheck_btn.setToolTip(tr(
            "Una dirección encontrada puede dejar de valer cuando {program} se cierra y se vuelve a abrir. "
            "Tras guardar, cierra y abre {program} y pulsa aquí: repetirás unas pocas acciones y solo se "
            "conservarán las direcciones que siguen funcionando. Repítelo tras otro reinicio para más "
            "seguridad.", program=p))
        if hasattr(self, "rb_check"):
            self.set_simple_texts()

    def set_simple_texts(self) -> None:
        title = (tr("Probar {program}", program=self.program) if not self.calibratable else
                 tr("Ayudar a calibrar {program}", program=self.program) if self.simple
                 else tr("Calibrar {program}", program=self.program))
        self.setWindowTitle(title)
        if getattr(self, "_title", None) is not None:
            self._title.setText(title)

    # --- modo sencillo -----------------------------------------------------------
    def set_simple(self, simple: bool) -> None:
        """Sencillo: sin tabla, sin registro ni «Comprobar tras reiniciar»; calibra todo lo que falta."""
        self.simple = simple
        for w in (self._intro, self._grid_box, self.recheck_btn, self.detect_btn):
            w.setVisible(not simple)
        self.simple_intro.setVisible(simple)
        self._precheck.setVisible(simple)
        self.advanced_cb.setVisible(True)
        self.version_label.setVisible(True)
        self._step_panel.setVisible(True)
        if simple:
            self._pre_timer.start(3000)
            self._refresh_precheck()
            self._check_controllers()
        else:
            self._pre_timer.stop()
        self.details_btn.setVisible(simple)
        self.log_view.setVisible(not simple or self.details_btn.isChecked())
        self.start_btn.setText(tr("Empezar") if simple else tr("Empezar calibración"))
        self.set_simple_texts()
        if getattr(self, "_title", None) is not None:
            self._kicker.setText((tr("Calibrador") if simple else tr("Opciones")).upper())
        if self._mode == "idle":
            self.step_label.setText(tr("Pulsa «Empezar». Ten {program} abierto y la controladora conectada.",
                                       program=self.program)
                                    if simple else tr("Pulsa «Empezar calibración». Ten {program} abierto y la "
                                                      "controladora conectada.", program=self.program))
        if simple:
            self.mark_missing(all_fields=True)
        self.detect()

    # --- comprobación previa (modo sencillo) -------------------------------------------
    def controller_ok(self) -> bool:
        return self.controllers is None or bool(self.controllers)

    def _simple_layout(self) -> None:
        """Modo sencillo: mientras se calibra solo se ve el paso (texto arriba, dibujo debajo)."""
        if not self.simple:
            return
        idle = self._mode == "idle"
        for w in (self.simple_intro, self._precheck, self.advanced_cb):
            w.setVisible(idle)
        self.version_label.setVisible(idle and self.unavailable is None)

    def ready_to_start(self) -> bool:
        return self.unavailable is None and self._ctl_checked and self.controller_ok()

    def _check_controllers(self) -> None:
        if self._ctl_thread is not None and self._ctl_thread.is_alive():
            return

        def work():
            found = self.controller_detector()
            self.controllers_found.emit(found)
        self._ctl_thread = threading.Thread(target=work, name="detect-controllers", daemon=True)
        self._ctl_thread.start()

    def _on_controllers(self, found) -> None:
        self.controllers = found
        self._ctl_checked = True
        self._refresh_precheck()
        self._update_buttons()

    def _precheck_tick(self) -> None:
        if self._mode != "idle" or not self.simple or not self.calibratable:
            return
        if self.unavailable is not None:
            self.detect()
        if not self.controller_ok() or not self._ctl_checked:
            self._check_controllers()
        if self.ready_to_start():
            self._pre_timer.setInterval(10000)
        self._refresh_precheck()

    def _refresh_precheck(self) -> None:
        ok, bad = "✅ ", "❌ "
        self.rb_check.setText((ok + tr("{program} {version} está abierto.", program=self.program,
                                       version=self.version))
                              if self.unavailable is None else
                              (bad + tr("{program} está cerrado. Ábrelo y espera a que cargue; esto se actualiza "
                                        "solo.", program=self.program)))
        if not self._ctl_checked:
            self.ctl_check.setText("… " + tr("Buscando la controladora en los dispositivos del PC…"))
        elif self.controllers is None:
            self.ctl_check.setText("ℹ️ " + tr("No se puede comprobar la controladora en este PC: asegúrate de que "
                                             "está conectada por USB y encendida."))
        elif self.controllers:
            self.ctl_check.setText(ok + tr("Controladora conectada: {name}.", name=", ".join(self.controllers)))
        else:
            self.ctl_check.setText(bad + tr("No encuentro ninguna controladora. Conéctala por USB (y enciéndela, "
                                            "si tiene interruptor); esto se actualiza solo."))
        n = self.n_decks
        self.decks_check.setText(tr("Se calibrarán {n} decks, los que tienes configurados en la app (Ver → Decks).",
                                    n=n))

    def _is_published(self) -> bool:
        """La versión ya tiene offsets publicados (descargados o incluidos), no calibrados en este PC."""
        path = self.saved_file()
        if path is None:
            return False
        try:
            return json.loads(path.read_text(encoding="utf-8")).get("_source") != "calibrated"
        except (OSError, ValueError):
            return False

    # --- entorno ---------------------------------------------------------------
    def _offsets_dirs(self) -> list[Path]:
        """Carpetas con offsets: primero la configurada y luego la del usuario (esta manda)."""
        from ..paths import user_offsets_dir
        if self.software_id != "rekordbox":
            from ..dj.memory_position import offsets_dir
            return [offsets_dir(self.software_id)]
        out: list[Path] = []
        for d in (self.cfg.resolve_path(self.cfg.rekordbox.offsets_dir), user_offsets_dir()):
            if d not in out:
                out.append(d)
        return out

    def saved_file(self) -> Path | None:
        if not self.version:
            return None
        for d in reversed(self._offsets_dirs()):
            p = d / f"{self.version}.json"
            if p.exists():
                return p
        return None

    def detect(self) -> None:  # noqa: C901
        """Comprueba que se puede calibrar y lee la versión del programa."""
        self.unavailable = None
        if not self._software_fixed and self._mode == "idle":
            self._fill_programs()
        try:
            import numpy  # noqa: F401
        except ImportError:
            self.unavailable = tr("Falta una dependencia para calibrar ({name}). Instálala con: "
                                  "pip install numpy pymem", name="numpy")
        mem = None
        if self.unavailable is None and self.calibratable:
            try:
                mem = self.memory_factory()
            except CalibrationUnavailable as exc:
                self.unavailable = str(exc)
            except Exception as exc:  # noqa: BLE001
                self.unavailable = tr("No se pudo abrir {program}: {error}", program=self.program, error=exc)
        if mem is not None:
            self.version = _version_of(mem) or self.version
            _close(mem)
            if not self.version:
                self.unavailable = tr("No se pudo leer la versión de {program}.", program=self.program)
        self.published = bool(self.version) and self._is_published()
        if self.by_name and (self.unavailable is None or not self.calibratable):
            text = tr("No hace falta calibrar {program}: la app lee sus controles por su nombre. Pulsa «Probar» para ver "
                      "todo lo que lee.", program=" ".join(x for x in (self.program, self.version) if x))
            if self.calibratable:
                text += " " + tr("Calíbralo solo si ahí falta algo.")
            self.version_label.setText("ℹ️ " + text)
        elif self.unavailable and not self.open_programs and self.other_programs:
            others = ", ".join(_program_name(s) for s in self.other_programs)
            self.version_label.setText("ℹ️ " + tr("No hace falta calibrar {program}: ya da a la app todo lo que "
                                                 "necesita.", program=others))
        elif self.unavailable:
            if self.simple:
                self.version_label.setText("⚠ " + tr("No encuentro {program}. Ábrelo (y espera a que cargue) y "
                                                     "vuelve a abrir esta ventana.", program=self.program)
                                           + "\n" + self.unavailable)
            else:
                self.version_label.setText("⚠ " + self.unavailable)
        elif self.simple:
            self.version_label.setText(
                tr("✓ Tu versión, {program} {version}, ya funciona con la app: no hace falta calibrarla. ¡Gracias!",
                   program=self.program, version=self.version) if self.published else
                tr("{program} {version} detectado. Esta versión todavía se lee de prueba: con tu ayuda quedará "
                   "comprobada para todos.", program=self.program, version=self.version))
        else:
            existing = self.saved_file()
            self.version_label.setText(
                tr("{program} {version} detectado.", program=self.program, version=self.version) + " "
                + (tr("Ya hay offsets para esta versión: lo que calibres se añadirá o sustituirá.")
                   if existing else tr("Esta versión no tiene tabla propia: la app busca los datos por su nombre. Pulsa «Probar» "
                                         "para verlos y calibra solo lo que falte.")))
        self.refresh_grid()
        if hasattr(self, "rb_check"):
            self._refresh_precheck()
        self._update_buttons()

    # --- estado de los botones -------------------------------------------------
    def running(self) -> bool:
        return self._mode != "idle" or (self._thread is not None and self._thread.is_alive())

    def _update_buttons(self) -> None:
        running = self._mode != "idle"
        if hasattr(self, "_precheck") and self._probe is None:
            self._simple_layout()
        ok = self.unavailable is None and self._probe is None
        self.start_btn.setEnabled(ok and not running and not (self.simple and getattr(self, "published", False))
                                  and (not self.simple or self.ready_to_start()))
        self.recheck_btn.setEnabled(ok and not running and self._has_candidates())
        self.probe_btn.setEnabled(not running and (self.version is not None or self.by_name and not self.calibratable))
        for w in (self.start_btn, self.recheck_btn):
            w.setVisible(self.calibratable and (w is self.start_btn or not self.simple))
        self.cancel_btn.setEnabled(running)
        self.detect_btn.setEnabled(not running)
        self.program_combo.setEnabled(not running)
        self.grid.setEnabled(not running)
        self.missing_btn.setEnabled(not running)
        self.clear_btn.setEnabled(not running)
        self.done_btn.setEnabled(self._mode == "action")
        self.done_btn.setVisible(self._mode in ("action", "busy"))
        self.answer_edit.setVisible(self._mode == "ask")
        self.accept_btn.setVisible(self._mode == "ask")
        if not self.calibratable:                     # Mixxx: solo se prueba
            self.start_btn.setEnabled(False)
            for w in (self._intro, self.simple_intro, self._precheck, self.advanced_cb, self._grid_box, self._step_panel,
                      self.details_btn, self.log_view):
                w.setVisible(False)

    def _has_candidates(self) -> bool:
        if not self.version:
            return False
        name = f"{self.version}.candidates.json"
        return any((d / name).exists() for d in self._offsets_dirs())

    # --- selección (tabla deck × dato) -----------------------------------------------
    @property
    def work_dir(self) -> Path:
        """Donde escribe el asistente: directamente la carpeta de offsets del usuario (la del programa)."""
        if self.software_id != "rekordbox":
            from ..dj.memory_position import offsets_dir
            return offsets_dir(self.software_id)
        from ..paths import user_offsets_dir
        return user_offsets_dir()

    def existing(self) -> set[tuple[str, int | None]]:
        """(dato, deck) que ya están en el archivo de offsets de esta versión."""
        path = self.saved_file()
        if path is None:
            return set()
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return set()
        out = {(f, int(d)) for d, fields in (data.get("decks") or {}).items() if str(d).isdigit()
               for f in fields}
        out |= {(f, None) for f in (data.get("global") or {})}
        return out

    def _cell(self, field: str, deck: int | None):
        for r, (f, _l) in enumerate(CAL_DECK_ROWS):
            if f == field and deck is not None:
                return self.grid.item(r, deck - 1)
        for i, (f, _l) in enumerate(CAL_GLOBAL_ROWS):
            if f == field and deck is None:
                return self.grid.item(len(CAL_DECK_ROWS) + i, 0)
        return None

    def _cells(self):
        allowed = self.allowed_fields
        for f, _l in CAL_DECK_ROWS:
            if allowed is not None and f not in allowed:
                continue
            for d in range(1, self.n_decks + 1):
                yield f, d, self._cell(f, d)
        for f, _l in CAL_GLOBAL_ROWS:
            if allowed is not None and f not in allowed:
                continue
            yield f, None, self._cell(f, None)

    def refresh_grid(self) -> None:
        have = self.existing()
        for f, d, it in self._cells():
            ok = (f, d) in have
            it.setText(tr("✓ calibrado") if ok else tr("falta"))
            it.setForeground(QColor("#3DFFA2") if ok else QColor("#FFC83D"))

    def clear_marks(self) -> None:
        for _f, _d, it in self._cells():
            it.setCheckState(Qt.Unchecked)

    def mark_missing(self, all_fields: bool = True) -> None:
        """Marca lo que falta: todo (botón) o, al abrir, solo lo básico de los decks 1 y 2."""
        have = self.existing()
        for f, d, it in self._cells():
            wanted = all_fields or (f in BASIC_FIELDS and d is not None and d <= 2)
            it.setCheckState(Qt.Checked if wanted and (f, d) not in have else Qt.Unchecked)

    def set_selection(self, plan: list[tuple[str, int | None]]) -> None:
        self.clear_marks()
        for f, d in plan:
            it = self._cell(f, d)
            if it is not None:
                it.setCheckState(Qt.Checked)

    def selected_plan(self) -> list[tuple[str, int | None]]:
        """(dato, deck) marcados, deck a deck y luego los globales (orden del asistente)."""
        from ..offset_detect.wizard import DECK_FIELDS
        rows = sorted((f for f, _l in CAL_DECK_ROWS), key=lambda f: DECK_FIELDS.index(f) if f in DECK_FIELDS else 99)
        allowed = self.allowed_fields
        rows = [f for f in rows if allowed is None or f in allowed]
        plan = [(f, d) for d in range(1, self.n_decks + 1) for f in rows
                if self._cell(f, d).checkState() == Qt.Checked]
        plan += [(f, None) for f, _l in CAL_GLOBAL_ROWS if (allowed is None or f in allowed)
                 and self._cell(f, None).checkState() == Qt.Checked]
        return plan

    def selected_fields(self) -> list[str]:
        return list(dict.fromkeys(f for f, _d in self.selected_plan()))

    def selected_decks(self) -> list[int]:
        return sorted({d for _f, d in self.selected_plan() if d is not None})

    # --- archivo del usuario ----------------------------------------------------------
    def _prepare_work_dir(self) -> None:
        """Si el usuario aún no tiene archivo propio, parte de los offsets que ya hubiera."""
        dest = self.work_dir
        for name in (f"{self.version}.json", f"{self.version}.candidates.json"):
            target = dest / name
            if target.exists():
                continue
            for d in self._offsets_dirs():
                src = d / name
                if src.exists() and src != target:
                    dest.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(src, target)

    def _mark_calibrated(self) -> None:
        """Calibrado en este PC: archivo propio (memory/offset_store.py prefiere los propios)."""
        p = self.work_dir / f"{self.version}.json"
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
            if data.get("_source") != "calibrated":
                data["_source"] = "calibrated"
                p.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
        except (OSError, ValueError):
            log.exception("No se pudo marcar %s como calibrado", p)

    # --- ejecutar el asistente ------------------------------------------------------
    def _launch(self, job: Callable[[object, GuiConsole], object], title: str) -> None:
        if self.running():
            return
        self._stop_probe()
        try:
            mem = self.memory_factory()
        except Exception as exc:  # noqa: BLE001
            self.unavailable = str(exc)
            self.version_label.setText("⚠ " + self.unavailable)
            self._update_buttons()
            return
        version = _version_of(mem)
        if version and version != self.version:
            self.version = version          # actualizó Rekordbox con la ventana abierta
        self._prepare_work_dir()
        self.saved_in_run = False
        console = GuiConsole(self)
        console.said.connect(self._on_say)
        console.action_requested.connect(self._on_action)
        console.ask_requested.connect(self._on_ask)
        self.console = console
        runner = _Runner(self)
        runner.done.connect(lambda _r: self._finished("done"))
        runner.failed.connect(lambda msg: self._finished("failed", msg))
        runner.cancelled.connect(lambda: self._finished("cancelled"))
        self._runner = runner
        self._mem = mem
        self._mode = "busy"
        self.log_view.appendPlainText(f"\n=== {title} ===")
        self.step_label.setText(tr("Trabajando…"))
        self.status_label.setText("")
        self._update_buttons()
        self._thread = runner.run(lambda: job(mem, console))

    def plan_with_other_decks(self) -> list[tuple[str, int | None]]:
        """Lo marcado + el mismo dato en los demás decks que falten (pedido del usuario: tras el deck 1,
        intentar todos los decks). Se deducen del deck ya hecho y se comprueban con pocas acciones."""
        plan = self.selected_plan()
        have = self.existing()
        chosen = set(plan)
        extra = []
        for f, d in plan:
            if d is None:
                continue
            for other in range(1, self.n_decks + 1):
                item = (f, other)
                if other != d and item not in chosen and item not in have:
                    chosen.add(item)
                    extra.append(item)
        if not extra:
            return plan
        from ..offset_detect.wizard import DECK_FIELDS
        order = {f: i for i, f in enumerate(DECK_FIELDS)}
        deck_items = sorted([x for x in plan + extra if x[1] is not None],
                            key=lambda x: (x[1], order.get(x[0], 99)))
        return deck_items + [x for x in plan if x[1] is None]

    # --- qué tema se carga (pedido del usuario: sustituye a «Elegir temas») -------------------
    def track_set(self):
        """Temas de la biblioteca para reconocer el que se carga en cada paso (Serato: del historial)."""
        from ..offset_detect.tracks import TrackSet, catalog_from_library
        if self.software_id == "serato":
            from ..dj.serato import calibration_track_set
            try:
                ts = calibration_track_set(self.cfg, self.library)
            except Exception:  # noqa: BLE001
                log.exception("No se pudo leer el historial de Serato")
                ts = None
        else:
            catalog = catalog_from_library(self.library, need_anlz=self.software_id == "rekordbox")
            ts = TrackSet(catalog) if catalog else None
        self._track_model.setStringList(sorted({t.label for t in ts.catalog}) if ts is not None else [])
        return ts

    def start(self) -> None:
        if self.simple:
            self.mark_missing(all_fields=True)
        plan = self.plan_with_other_decks()
        if not plan:
            QMessageBox.information(self, tr("Calibrar {program}", program=self.program),
                                    tr("Marca en la tabla al menos un dato que calibrar."))
            return
        from ..offset_detect import wizard
        work = self.work_dir

        def on_saved(path, items):            # hilo del asistente: el archivo ya está escrito
            self._mark_calibrated()
            self.step_saved.emit(", ".join(sorted({f.field for f in items})))

        tracks = self.track_set()
        self._plan = list(plan)
        self._plan_total = len(plan)
        self.progress.setRange(0, len(plan))
        self.progress.setValue(0)
        self.progress.setFormat(tr("%v de %m datos"))
        self.progress.setVisible(True)

        def job(mem, console):
            # Decisión del usuario: cada dato prueba primero la dirección de una versión cercana de la
            # misma serie (7.3.2 para 7.3.12), propia o descargada, con unas pocas acciones.
            near = None
            rekordbox = self.software_id == "rekordbox"
            if rekordbox:
                try:
                    from ..memory import offset_store
                    found = offset_store.nearby_offsets(self.cfg, self.version)
                    near = (found[0], found[1]) if found else None
                except Exception:  # noqa: BLE001 - sin versión cercana se calibra como siempre
                    log.exception("No se pudo buscar una versión cercana")
            from ..dj.memory_position import NO_SCREEN_MIXER
            return wizard.run(mem, self.version, self.selected_decks(), self.selected_fields(), console, work,
                              plan=plan, on_saved=on_saved, nearby=near, find_nearby=not rekordbox,
                              tracks=tracks, software=self.program,
                              mouse=self.software_id not in NO_SCREEN_MIXER)
        self._launch(job, tr("Calibración"))

    def _on_step_saved(self, what: str) -> None:
        self.saved_in_run = True
        self.refresh_grid()
        if self._plan_total:
            have = self.existing()
            self.progress.setValue(sum(1 for x in getattr(self, "_plan", []) if x in have))
        self.status_label.setText(tr("Guardado: {what}.", what=what))

    def start_recheck(self) -> None:
        from ..offset_detect import wizard
        work = self.work_dir
        fields = self.selected_fields() or None
        decks = self.selected_decks() or None
        if fields is not None and "eq_low" in fields:
            fields = fields + ["is_master", "master_deck"]   # también se comprueban si existen
        tracks = self.track_set()

        def job(mem, console):
            wizard.recheck(console, mem, self.version, work, fields, decks, tracks=tracks)
            self._mark_calibrated()
            self.saved_in_run = True
            return work / f"{self.version}.json"
        self._launch(job, tr("Comprobación tras reiniciar"))

    def cancel(self) -> None:
        if self.console is not None and self._mode != "idle":
            self.console.cancel()
            self.step_label.setText(tr("Cancelando…"))
            self.done_btn.setEnabled(False)
            self.cancel_btn.setEnabled(False)

    # --- señales de la consola (hilo de la ventana) ------------------------------
    def _on_say(self, text: str) -> None:
        self.log_view.appendPlainText(text)

    def _on_action(self, text: str) -> None:
        self.picture.show_step(step_visual(text))
        self._scroll.ensureWidgetVisible(self._step_panel, 0, 10)
        self._mode = "action"
        self.step_label.setText(text)
        self.log_view.appendPlainText(f">>> {text}")
        self._update_buttons()
        self.done_btn.setFocus()
        self.step_shown.emit("action", text)

    def _on_ask(self, text: str) -> None:
        from ..offset_detect.tracks import ASK_PREFIX
        self.answer_edit.setCompleter(self.track_completer if text.startswith(ASK_PREFIX) else None)
        self.answer_edit.setPlaceholderText(tr("Escribe parte del título o del artista y elige el tema")
                                            if text.startswith(ASK_PREFIX)
                                            else tr("Escribe aquí (p. ej. 128.00 o 1:05.3)"))
        self.picture.show_step(step_visual(text))
        self._scroll.ensureWidgetVisible(self._step_panel, 0, 10)
        self._mode = "ask"
        self.step_label.setText(text)
        self.log_view.appendPlainText(f">>> {text}")
        self.answer_edit.clear()
        self._update_buttons()
        self.answer_edit.setFocus()
        self.step_shown.emit("ask", text)

    def _done(self) -> None:
        if self._mode != "action" or self.console is None:
            return
        self._mode = "busy"
        self.step_label.setText(tr("Trabajando…"))
        self._update_buttons()
        self.console.answer()

    def _accept_answer(self) -> None:
        if self._mode != "ask" or self.console is None:
            return
        value = self.answer_edit.text()
        self.log_view.appendPlainText(f"    {value}")
        self._mode = "busy"
        self.step_label.setText(tr("Trabajando…"))
        self._update_buttons()
        self.console.answer(value)

    def _finished(self, how: str, message: str = "") -> None:
        self._mode = "idle"
        self.progress.setVisible(False)
        self.picture.show_step(None)
        mem = getattr(self, "_mem", None)
        if mem is not None:
            _close(mem)
            self._mem = None
        saved = self.saved_in_run
        if how == "done":
            self.step_label.setText(tr("Terminado y guardado. Pulsa «Probar» para ver si los valores se mueven.")
                                    if saved else tr("Terminado, pero no se encontró nada que guardar."))
        elif how == "cancelled":
            msg = (tr("Cancelado. Lo que ya habías terminado está guardado.") if saved
                   else tr("Cancelado. No se había terminado ningún dato."))
            self.step_label.setText(msg)
            self.log_view.appendPlainText(msg)
        else:
            self.step_label.setText(tr("Error en la calibración: {error}", error=message)
                                    + (" " + tr("Lo terminado antes está guardado.") if saved else ""))
            self.log_view.appendPlainText(message)
        self.refresh_grid()
        if saved:
            dest = self.work_dir / f"{self.version}.json"
            self.status_label.setText(tr("Guardado en {path}. La detección en vivo se reconecta para usarlo.",
                                         path=dest))
            if self.on_saved is not None:
                try:
                    self.on_saved(dest)
                except Exception:  # noqa: BLE001
                    log.exception("Error al reconectar tras guardar los offsets")
            self.saved_in_run = False
        self.console = None
        self._update_buttons()
        self.finished_run.emit(how)

    # --- probar ----------------------------------------------------------------
    def table_file(self) -> Path | None:
        return self.saved_file()

    def toggle_probe(self) -> None:
        if self._probe is not None:
            self._stop_probe()
            return
        if self._connecting:
            return
        if self.by_name or self.table_file() is None:        # Rekordbox sin tabla: también por nombre, como la app
            self._connect_source()
            return
        from ..memory.deck_reader import DeckReader
        from ..memory.offsets import OffsetTable
        path = self.table_file()
        try:
            table = OffsetTable.from_dict(json.loads(path.read_text(encoding="utf-8")), source=path)
        except (OSError, ValueError) as exc:
            self.status_label.setText(tr("Archivo de offsets no válido: {error}", error=exc))
            return
        try:
            handle = self.access_factory()
        except Exception as exc:  # noqa: BLE001
            self.status_label.setText(tr("No se pudo abrir {program}: {error}", program=self.program, error=exc))
            return
        access = getattr(handle, "access", handle)
        if self.software_id == "rekordbox":
            from ..memory.offset_store import add_named_fields
            table = add_named_fields(self.cfg, table, table.version)
        decks = max(table.supported_decks() or [2])
        reader = DeckReader(access, table, decks, crossfader_enabled=True)
        self._probe_controls = self._control_reader(access, table)
        self._show_probe(handle, reader, table, decks, 200)

    def _connect_source(self) -> None:
        """Mixxx, Serato y Rekordbox sin tabla: buscar sus controles tarda unos segundos, así que va en otro hilo."""
        self._connecting = True
        self.probe_btn.setEnabled(False)
        self.status_label.setText(tr("Buscando los controles de {program}: tarda unos segundos.", program=self.program))
        sid = self.software_id

        def work():
            try:
                found = self.source_factory(sid)
            except Exception as exc:  # noqa: BLE001  (programa cerrado, versión distinta…)
                found = exc
            try:
                self.source_ready.emit(found)
            except RuntimeError:                      # la ventana ya no existe
                if not isinstance(found, Exception):
                    _close(found)
        threading.Thread(target=work, name="probar-programa", daemon=True).start()

    def _on_source(self, found) -> None:
        wanted, self._connecting = self._connecting, False
        if isinstance(found, Exception) or not wanted:
            if not isinstance(found, Exception):
                _close(found)
            elif wanted:
                self.status_label.setText(tr("No se pudo abrir {program}: {error}", program=self.program, error=found))
            self._update_buttons()
            return
        self._probe_controls = None
        self._show_probe(found, found, found, found.decks, 50)       # rápido: un botón pulsado dura poco

    def _show_probe(self, handle, reader, table, decks: int, every_ms: int) -> None:
        self._probe = (handle, reader, table, decks)
        self._probe_frows = []
        self._build_probe_table(table, decks)
        # La mesa ocupa toda la ventana: debajo del resto quedaba fuera de la vista
        self._probe_hid = [w for w in (self._intro, self.simple_intro, self._precheck, self.advanced_cb, self._grid_box,
                                       self._step_panel, self.details_btn, self.log_view, self.detect_btn)
                           if not w.isHidden()]
        for w in self._probe_hid:
            w.setVisible(False)
        self.probe_tabs.setVisible(True)
        self.probe_btn.setText(tr("Parar"))
        self._update_buttons()
        self._probe_tick()
        self._probe_timer.start(every_ms)

    def _control_reader(self, access, table):
        """Los botones que se leen por su nombre (SYNC, SLIP, cascos, pads…): solo Rekordbox, y si su versión los tiene."""
        if self.software_id != "rekordbox":
            return None
        from ..memory.controls import ControlReader, ControlsLayout
        from ..memory.offset_store import find_controls
        layout = ControlsLayout.from_dict(find_controls(self.cfg, table, table.version))
        return ControlReader(access, layout) if layout else None

    def _build_probe_table(self, table, decks: int) -> None:
        # Todo lo que la app sabe leer, también lo que falta por calibrar (pedido del usuario)
        allowed = self.allowed_fields
        rows = [(f, a, label) for f, a, label in DECK_ROWS if any(f in table.deck_fields(n) for n in range(1, decks + 1))
                or (f != "is_master" and (allowed is None or f in allowed))]
        grows = [(f, label) for f, label in GLOBAL_ROWS if allowed is None or f in allowed or f in table.globals]
        live = getattr(table, "live", False)
        if live:
            rows = [r for r in DECK_ROWS if any(r[0] in table.deck_fields(n) for n in range(1, decks + 1))]
            grows = [r for r in GLOBAL_ROWS if r[0] in table.globals]
        crows = [r for r in CONTROL_ROWS if r[0] not in NOT_GIVEN[self.software_id]] if live or self._probe_controls else []
        self._probe_rows = rows
        self._probe_grows = grows
        self._probe_crows = crows
        if not live:
            self._probe_frows = FX_ROWS if crows else []
        t = self.probe_table
        cols = [tr("Deck {n}", n=n) for n in range(1, decks + 1)]
        t.clear()
        t.setColumnCount(len(cols))
        t.setHorizontalHeaderLabels(cols)
        t.setRowCount(len(rows) + len(crows) + len(grows) + len(self._probe_frows))
        t.setVerticalHeaderLabels([tr(label) for _f, _a, label in rows] + [tr(label) for _f, label in crows]
                                  + [tr(label) for _f, label in grows] + self._probe_frows)
        for r in range(t.rowCount()):
            for c in range(t.columnCount()):
                t.setItem(r, c, QTableWidgetItem("—"))

    def _probe_tick(self) -> None:
        if self._probe is None:
            return
        handle, reader, table, decks = self._probe
        try:
            res = reader.read()
        except Exception as exc:  # noqa: BLE001
            self.status_label.setText(tr("Error leyendo: {error}", error=exc))
            self._stop_probe()
            return
        found = None                                 # None: esta versión no tiene lista de botones; {}: buscándola
        if self._probe_controls is not None:
            from ..memory.controls import apply_controls
            try:
                found = self._probe_controls.read()
                res = apply_controls(res, found)
            except Exception as exc:  # noqa: BLE001  (los botones son un extra: lo calibrado se sigue viendo)
                self.log_view.appendPlainText(tr("Error leyendo: {error}", error=exc))
                self._probe_controls = None
        live = getattr(reader, "live", False)
        if live:
            if any(d.controls is not None for d in res.decks):
                found = res.decks
            new = sorted({s.name for s in res.mixer.fx_slots or ()} | set(self._probe_frows))
            if new != self._probe_frows:                  # en Mixxx los efectos se ponen y se quitan
                self._probe_frows = new
                self._build_probe_table(table, decks)
        errors = {e.split(":", 1)[0] for e in res.errors}
        t = self.probe_table
        for r, (f, attr, _label) in enumerate(self._probe_rows):
            for n in range(1, decks + 1):
                if f not in table.deck_fields(n):
                    text = tr("sin calibrar")
                elif f"deck{n}.{f}" in errors:
                    text = "✗"
                else:
                    text = _fmt(f, getattr(res.decks[n - 1], attr, None))
                    if live and f == "track_path":
                        text = reader.title(res.decks[n - 1]) or text
                t.item(r, n - 1).setText(text)
        from .live_mixer import ERROR, MISSING
        dvals = []
        for n in range(1, decks + 1):
            fields = table.deck_fields(n)
            d = {}
            for f, attr, _l in DECK_ROWS + [("fx_on", "beat_fx_on", "")]:
                if f not in fields:
                    d[f] = MISSING
                elif f"deck{n}.{f}" in errors:
                    d[f] = ERROR
                else:
                    d[f] = getattr(res.decks[n - 1], attr, None)
            if d["fx_on"] is MISSING and res.decks[n - 1].beat_fx_on is not None:
                d["fx_on"] = res.decks[n - 1].beat_fx_on             # de la lista de botones
            if found is not None:
                d["controls"] = res.decks[n - 1].controls
            if live:
                d["title"] = reader.title(res.decks[n - 1])
            dvals.append(d)
        # El ON y el LEVEL del Beat FX pueden salir de la lista de botones sin estar calibrados
        gvals = {}
        for f, _l in GLOBAL_ROWS:
            v = getattr(res.mixer, f, None)
            gvals[f] = v if v is not None else ERROR if f in errors else None if f in table.globals else MISSING
        gvals["fx_slots"] = res.mixer.fx_slots
        self.probe_mixer.set_values(decks, dvals, gvals, NOT_GIVEN[self.software_id])
        base = len(self._probe_rows)
        for i, (f, _label) in enumerate(self._probe_crows):
            for n in range(1, decks + 1):
                c = res.decks[n - 1].controls
                empty = c is None or (c.status == 0 and f in ("cue_s", "near_hot_cue"))     # sin tema, lo que quede no vale
                t.item(base + i, n - 1).setText(_fmt(f, None if empty else getattr(c, f)))
        base += len(self._probe_crows)
        for i, (f, _label) in enumerate(self._probe_grows):
            v = gvals[f]
            t.item(base + i, 0).setText("✗" if v is ERROR else tr("sin calibrar") if v is MISSING else _fmt(f, v))
        base += len(self._probe_grows)
        slots = {s.name: s for s in res.mixer.fx_slots or ()}
        for i, name in enumerate(self._probe_frows):
            s = slots.get(name)
            t.item(base + i, 0).setText("—" if s is None else f"{s.fx or '?'} · " + (tr("encendido") if s.on else tr("apagado")))
            t.item(base + i, 1).setText("" if s is None else " · ".join(
                x for x in (s.beat and f"beat {s.beat}", None if s.level is None else f"{s.level * 100:.0f} %",
                            "+".join([*map(str, s.decks), *(["M"] if s.master else [])])) if x))
        text = tr("Mueve los faders, los knobs y los botones de la controladora y mira si cambian "
                  "(✗ = no se puede leer).")
        if live:
            if found is None:
                text += " " + reader.status.message
        elif found is not None and not found:
            text += " " + tr("Buscando los botones de Rekordbox (SYNC, SLIP, cascos, pads…): tarda unos segundos.")
        elif found and all(d.controls is None or d.controls.sync is None for d in res.decks):
            text += " " + tr("Los botones (SYNC, SLIP, cascos, pads…) solo se ven con la controladora conectada.")
        self.status_label.setText(text)

    def _stop_probe(self) -> None:
        self._connecting = False
        self._probe_timer.stop()
        if self._probe is not None:
            _close(self._probe[0])
            self._probe = None
            self.probe_tabs.setVisible(False)
            for w in self._probe_hid:
                w.setVisible(True)
            self._probe_hid = []
            self.status_label.setText(tr("Prueba terminada."))
            self._update_buttons()
        self.probe_btn.setText(tr("Probar"))

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        if not self.calibratable and self._probe is None and self.probe_btn.isEnabled():
            QTimer.singleShot(0, self.toggle_probe)       # con Mixxx no hay nada más que hacer aquí

    # --- cerrar ----------------------------------------------------------------
    def done(self, r: int) -> None:  # noqa: D401  (QDialog.done: Cerrar, Esc o la X de la ventana)
        self._pre_timer.stop()
        if self._mode != "idle" and self.console is not None:
            ans = QMessageBox.question(self, tr("Calibrar {program}", program=self.program),
                                       tr("La calibración está en curso. ¿Cancelarla y cerrar?"))
            if ans != QMessageBox.Yes:
                return
            self.console.cancel()
        self._stop_probe()
        super().done(r)
