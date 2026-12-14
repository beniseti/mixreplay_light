"""Ajuste de la latencia de las luces (metrónomo). El editor de efectos está en la web (CLAUDE.md §19)."""

from __future__ import annotations

from PySide6.QtCore import QTimer
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QDialog, QHBoxLayout, QLabel, QPushButton, QSpinBox, QVBoxLayout)


from rkbx_practice.ui.i18n import tr

NO_FX = tr("(ninguno)")

# Nombres para el usuario (pedido: «más amigable»); el nombre técnico va entre paréntesis.
FX_NAMES = {
    "flash": tr("Destello"), "strobe": tr("Estroboscopio"), "color": tr("Color fijo"), "off": tr("Apagón"),
    "pulse": tr("Latido al ritmo"), "breathe": tr("Respiración"), "alternate": tr("Pares / impares"),
    "chase": tr("Persecución"), "wave": tr("Ola"), "twinkle": tr("Destellos sueltos"),
    "rainbow": tr("Arcoíris"), "build": tr("Subida (tensión)"), "build_light": tr("Subida suave"),
    "prebuild": tr("Carga de las tiras"),
}
MANUAL_MARK = "✋"







# Colores de las frases (inspirados en los de Rekordbox).
PHRASE_COLORS = {
    "intro": "#2f6fd6", "up": "#e0a020", "down": "#7b52d9", "chorus": "#e04545",
    "outro": "#2fa88a", "verse": "#3a9fb0", "bridge": "#c062c0",
}
ENERGY_CHANGE_COLORS = {"drop": "#ffffff", "break": "#7fb0ff"}
ROLE_COLORS = {"intro": "#2f6fd6", "groove": "#7b52d9", "peak": "#e08a20", "breakdown": "#2a4f80",
               "buildup": "#d8c020", "drop": "#e03030", "outro": "#2fa88a"}
# Colores de las 3 bandas como en la forma de onda de 3 bandas de Rekordbox.
BAND_COLORS = {"low": QColor(30, 110, 255, 150), "mid": QColor(255, 160, 40, 120),
               "high": QColor(240, 240, 240, 110)}






class LatencyDialog(QDialog):
    """Calibración de la latencia de las luces a oído/vista: metrónomo + ajuste en vivo."""

    def __init__(self, controller, parent=None):
        super().__init__(parent)
        from PySide6.QtWidgets import QCheckBox
        self.ctl = controller
        self.engine = controller.lights.engine
        self.cfg = controller.cfg
        self.setWindowTitle(tr("Calibrar latencia de las luces"))
        lay = QVBoxLayout(self)
        help_ = QLabel(tr(
            "1. Pon un tema con bombo claro a sonar (fader arriba) y marca «Metrónomo».\n"
            "2. Las luces darán un destello en cada beat. Mira las luces reales (ESP32) mientras escuchas.\n"
            "3. Si el destello llega DESPUÉS del bombo, sube la latencia; si llega ANTES, bájala.\n"
            "4. Guarda cuando coincidan."))
        help_.setWordWrap(True)
        lay.addWidget(help_)
        self.metro = QCheckBox(tr("Metrónomo (destello en cada beat; silencia los efectos del tema)"))
        self.metro.setChecked(self.engine.metronome)
        self.metro.toggled.connect(self._toggle)
        lay.addWidget(self.metro)
        row = QHBoxLayout()
        self.spin = QSpinBox()
        self.spin.setRange(-500, 1000)
        self.spin.setSingleStep(5)
        self.spin.setSuffix(" ms")
        self.spin.setValue(int(self.cfg.lights.latency_compensation_ms))
        self.spin.valueChanged.connect(self._changed)
        for delta in (-20, -5):
            b = QPushButton(f"{delta}")
            b.clicked.connect(lambda _=False, d=delta: self.spin.setValue(self.spin.value() + d))
            row.addWidget(b)
        row.addWidget(QLabel(tr("Adelanto:")))
        row.addWidget(self.spin)
        for delta in (5, 20):
            b = QPushButton(f"+{delta}")
            b.clicked.connect(lambda _=False, d=delta: self.spin.setValue(self.spin.value() + d))
            row.addWidget(b)
        lay.addLayout(row)
        self.status = QLabel("")
        self.status.setProperty("role", "dim")
        self.status.setWordWrap(True)
        lay.addWidget(self.status)
        buttons = QHBoxLayout()
        save = QPushButton(tr("Guardar en config.json"))
        save.clicked.connect(self._save)
        close = QPushButton(tr("Cerrar"))
        close.clicked.connect(self.accept)
        buttons.addStretch(1)
        buttons.addWidget(save)
        buttons.addWidget(close)
        lay.addLayout(buttons)
        self._timer = QTimer(self)
        self._timer.timeout.connect(lambda: self.status.setText(self.engine.status))
        self._timer.start(200)

    def _toggle(self, on: bool) -> None:
        self.engine.metronome = on
        if on:
            self.ctl.set_lights_enabled(True)

    def _changed(self, value: int) -> None:
        self.cfg.lights.latency_compensation_ms = int(value)   # se aplica en vivo

    def _save(self) -> None:
        from rkbx_practice.config import DEFAULT_CONFIG_PATH, save_value
        path = self.cfg.source_path or DEFAULT_CONFIG_PATH
        save_value(path, ["lights", "latency_compensation_ms"], int(self.spin.value()))
        self.status.setText(tr("Guardado: {ms} ms en {path}", ms=self.spin.value(), path=path))

    def done(self, r: int) -> None:  # noqa: D401  (al cerrar, apagar el metrónomo)
        self.engine.metronome = False
        super().done(r)
