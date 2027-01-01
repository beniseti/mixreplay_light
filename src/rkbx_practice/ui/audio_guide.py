"""«Configurar el audio para grabar»: guía paso a paso y aviso si la sesión se va a quedar sin audio.

Pedido del usuario (1 enero 2027): una sesión de 80 minutos en directo se quedó sin audio porque Rekordbox tenía la
controladora en modo exclusivo, y el aviso de la barra de abajo no se vio. Se abre sola al empezar a grabar si eso va
a pasar (:mod:`..audio.output_mode`), o a los pocos segundos si un deck suena y no llega nada, y desde Ayuda.

Va suelta, encima de todo y sin quitarle el teclado al programa de DJ: quien pincha está mirando ese programa, y la
ventana de la app puede estar minimizada. Abajo dice en directo si el sonido ya llega.
"""

from __future__ import annotations

import logging
import threading

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QApplication, QDialog, QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

from ..audio.output_mode import EXCLUSIVE, SHARED
from .i18n import tr

log = logging.getLogger(__name__)

TEST_S = 4.0
_LOOK_EVERY_S = 2.0


class _Background:
    """Lo que tarda (preguntar a Windows, grabar una prueba), fuera del hilo de la ventana y sin objetos de Qt."""

    def __init__(self, look, measure):
        self.mode: str | None = None
        self.testing = False
        self.result: dict | None = None
        self._look, self._measure = look, measure
        self._closed = threading.Event()

    def start(self) -> None:
        threading.Thread(target=self._watch, name="audio-guide", daemon=True).start()

    def _watch(self) -> None:
        while not self._closed.is_set():
            self.mode = self._look()
            self._closed.wait(_LOOK_EVERY_S)

    def test(self) -> None:
        self.testing, self.result = True, None
        threading.Thread(target=self._test, name="audio-test", daemon=True).start()

    def _test(self) -> None:
        try:
            self.result = self._measure()
        except Exception as exc:  # noqa: BLE001  (sin librerías de audio, sin salida…)
            log.warning("Prueba de audio: %s", exc)
            self.result = {"error": str(exc)}
        finally:
            self.testing = False

    def close(self) -> None:
        self._closed.set()


def steps(program_id: str, program: str) -> list[str]:
    if program_id == "rekordbox":
        return [
            tr("Conecta la controladora y abre Rekordbox."),
            tr("Activa <b>PC MASTER OUT</b>: es un botón arriba a la derecha de Rekordbox, y también está en "
               "Preferencias → Audio. El máster saldrá además por el PC, que es de donde se graba."),
            tr("Si Rekordbox pide cambiar el tamaño del búfer, súbelo en Preferencias → Audio."),
            tr("Pon un tema y mira aquí abajo si llega el sonido."),
        ]
    return [
        tr("Conecta la controladora y abre los ajustes de audio de {program}.", program=program),
        tr("Elige una salida que no sea <b>ASIO</b> ni de <b>modo exclusivo</b>: con ellas el sonido va directo a la "
           "controladora."),
        tr("Pon un tema y mira aquí abajo si llega el sonido."),
    ]


class AudioGuideDialog(QDialog):
    def __init__(self, win, warning: str = ""):
        super().__init__(None)
        from . import neon, theme
        self.ctl, backend = win.ctl, win.ctl.backend
        self.program = backend.name
        self.setWindowTitle(tr("Configurar el audio para grabar"))
        self.setWindowFlag(Qt.WindowStaysOnTopHint, True)
        self.setAttribute(Qt.WA_ShowWithoutActivating, bool(warning))
        self.setMinimumWidth(520)
        root = QVBoxLayout(self)
        root.setContentsMargins(22, 18, 22, 16)
        root.setSpacing(10)

        self.warning = QLabel()
        self.warning.setProperty("role", "error")
        self.warning.setWordWrap(True)
        root.addWidget(self.warning)
        heading = tr("Cómo configurar el audio para grabar")
        root.addWidget(neon.title(heading, 15) if theme.is_neon() else QLabel(f"<h3>{heading}</h3>"))
        root.addWidget(self._text(tr(
            "La app graba lo que {program} saca por Windows. Si {program} se queda la controladora para él solo (modo "
            "exclusivo o ASIO), la música suena en la mesa pero Windows no deja grabarla.", program=self.program), "soft"))
        for n, text in enumerate(steps(backend.id, self.program), 1):
            row = QHBoxLayout()
            number = QLabel(f"<b>{n}</b>")
            number.setFixedWidth(20)
            number.setAlignment(Qt.AlignTop)
            row.addWidget(number)
            step = self._text(text)
            step.setAlignment(Qt.AlignTop)
            row.addWidget(step, 1)
            root.addLayout(row)
        if backend.id == "rekordbox":
            root.addWidget(self._text(tr(
                "La mesa sigue sonando igual. También sonarán los altavoces del PC: si los bajas o los silencias, "
                "vuelve a comprobar aquí que el sonido llega."), "dim"))

        line = QFrame()
        line.setFrameShape(QFrame.HLine)
        root.addWidget(line)
        self.state = self._text("")
        root.addWidget(self.state)
        row = QHBoxLayout()
        self.test_btn = QPushButton(tr("Comprobar ahora"))
        self.test_btn.clicked.connect(self.test)
        row.addWidget(self.test_btn)
        row.addStretch(1)
        close = QPushButton(tr("Cerrar"))
        close.clicked.connect(self.close)
        row.addWidget(close)
        root.addLayout(row)

        ctl = self.ctl
        self.back = _Background(ctl.output_mode, lambda: ctl.test_audio(TEST_S))
        self.back.start()
        self.warn(warning)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(300)
        self.tick()

    @staticmethod
    def _text(text: str, role: str | None = None) -> QLabel:
        label = QLabel(text)
        label.setWordWrap(True)
        if role:
            label.setProperty("role", role)
        return label

    def warn(self, text: str) -> None:
        self.warning.setText(f"<b>{text}</b>" if text else "")
        self.warning.setVisible(bool(text))

    def test(self) -> None:
        self.back.test()
        self.tick()

    def status(self) -> tuple[str, str]:
        """(color, texto) de cómo está ahora: lo que de verdad llega manda sobre cómo está puesto."""
        audio, back = self.ctl.audio, self.back
        if self.ctl.recorder.recording and audio is not None and audio.started_wall is not None:
            return "ok", tr("Llega el sonido: la sesión se está grabando con audio.")
        if self.ctl.recorder.recording and audio is not None and audio.error:       # no vuelve a intentarlo sola
            return "error", tr("Esta grabación no tiene audio. Sigue los pasos, párala y empieza otra.")
        if back.testing:
            return "warn", tr("Escuchando {s:g} segundos… Pon un tema en {program}.", s=TEST_S, program=self.program)
        if back.result is not None and not self.ctl.recorder.recording:
            if back.result.get("error"):
                return "error", tr("No se pudo comprobar: {error}", error=back.result["error"])
            if not back.result["silent"]:
                return "ok", tr("Llega el sonido: las sesiones se grabarán con audio.")
            if back.mode != EXCLUSIVE:
                return "error", tr("No ha llegado nada. ¿Sonaba un tema? Repasa los pasos y vuelve a comprobarlo.")
        if back.mode == EXCLUSIVE:
            return "error", tr("Ahora mismo no se puede grabar: {program} saca el sonido solo por la controladora.",
                               program=self.program)
        if back.mode == SHARED:
            return "warn", tr("{program} ya saca el sonido por Windows. Pon un tema para confirmarlo.", program=self.program)
        return "warn", tr("Aún no llega sonido. Abre {program} y pon un tema.", program=self.program)

    def tick(self) -> None:
        role, text = self.status()
        if role == "ok" or not self.ctl.recorder.recording:       # el aviso es de la grabación en marcha
            self.warn("")
        mark = "✓ " if role == "ok" else "● "
        if self.state.text() != mark + text:
            self.state.setText(mark + text)
            self.state.setProperty("role", role)
            self.state.style().unpolish(self.state)
            self.state.style().polish(self.state)
        self.test_btn.setVisible(not self.ctl.recorder.recording)     # grabando ya se ve solo
        self.test_btn.setEnabled(not self.back.testing)

    def done(self, r: int) -> None:             # Cerrar, Esc y la X
        self.timer.stop()
        self.back.close()
        super().done(r)


def show_audio_guide(win, warning: str = "") -> AudioGuideDialog:
    """Abre la guía (una sola). Con `warning`, como aviso: encima de todo y parpadeando en la barra de tareas."""
    dlg = getattr(win, "audio_guide", None)
    if dlg is None or not dlg.isVisible():
        dlg = win.audio_guide = AudioGuideDialog(win, warning)
        dlg.show()
    elif warning:
        dlg.warn(warning)
    if warning:
        QApplication.alert(dlg)
    else:
        dlg.activateWindow()
    dlg.raise_()
    return dlg
