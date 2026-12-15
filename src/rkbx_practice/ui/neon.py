"""Piezas visuales de la web en la ventana: fondo, logo de barras, etiquetas pequeñas y títulos.

Diseño «Cabina» (diciembre 2026, skill unslop; decisión del usuario: la app igual que la web): fondo
grafito liso, sin cuadrícula ni brillos, etiquetas en tipo normal (sin mayúsculas espaciadas). Los
nombres (`NeonBackground`, `glow`…) se conservan para no tocar todas las ventanas; `glow` ya no hace nada.
"""

from __future__ import annotations

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter
from PySide6.QtWidgets import (QButtonGroup, QFrame, QHBoxLayout, QLabel,
                               QPushButton, QSizePolicy, QWidget)

from . import theme
from ..branding import APP_NAME, is_mixlight

GRID_PX = 56


class NeonBackground(QWidget):
    """Fondo de la ventana: grafito liso, como la web. `glows` se acepta por compatibilidad y no se dibuja."""

    def __init__(self, parent=None, glows: list[tuple[float, float, float, str, float]] | None = None):
        super().__init__(parent)
        self.glows = glows or []
        self.setAttribute(Qt.WA_StyledBackground, False)
        self.setAutoFillBackground(False)

    def paintEvent(self, _ev) -> None:  # noqa: N802 (Qt)
        p = QPainter(self)
        r = self.rect()
        if theme.current == "system":            # estilo de Windows: el fondo normal de la ventana
            p.fillRect(r, self.palette().window())
            return
        p.fillRect(r, QColor(theme.BG or "#0D0D0F"))   # «Cabina»: liso (los brillos `glows` se ignoran)


MIXLIGHT = "#F0632F"           # logo de Mixlight: dos tonos de naranja (Pantone Exuberant Orange)
MIXLIGHT_LIGHT = "#FF9A6C"


def logo_colors() -> tuple[str, str]:
    """Colores de las barras «cyan» y «pink» del logo: cian/magenta en MixReplay, dos naranjas en Mixlight."""
    pink = theme.PINK or "#FF2BD6"
    return (MIXLIGHT_LIGHT, MIXLIGHT) if is_mixlight() else (theme.CYAN or "#22E5FF", pink)


class LogoMark(QWidget):
    """Logo de la web: cuatro barras redondeadas cian / magenta de distinta altura."""

    BARS = ((0.40, "cyan"), (1.0, "pink"), (0.65, "cyan"), (0.85, "pink"))

    def __init__(self, height: int = 24, parent=None):
        super().__init__(parent)
        self._h = height
        bar = max(3, round(height / 6))
        gap = max(2, round(height / 8))
        self._bar, self._gap = bar, gap
        self.setFixedSize(4 * bar + 3 * gap, height)

    def paintEvent(self, _ev) -> None:  # noqa: N802 (Qt)
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setPen(Qt.NoPen)
        for i, (frac, which) in enumerate(self.BARS):
            first, second = logo_colors()
            color = QColor(first if which == "cyan" else second)
            bh = self._h * frac
            x = i * (self._bar + self._gap)
            p.setBrush(color)
            p.drawRoundedRect(QRectF(x, (self._h - bh) / 2, self._bar, bh), self._bar / 2, self._bar / 2)


def brand(height: int = 24, text: str = APP_NAME) -> QWidget:
    """Logo + nombre del producto (Geist), como la cabecera de la web."""
    w = QWidget()
    lay = QHBoxLayout(w)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.setSpacing(max(8, height // 2))
    lay.addWidget(LogoMark(height))
    name = QLabel(text)
    name.setProperty("role", "brand")
    f = QFont(theme.title_family())
    f.setPixelSize(max(14, int(height * 0.8)))
    f.setWeight(QFont.DemiBold)
    name.setFont(f)
    lay.addWidget(name)
    return w


def kicker(text: str, role: str = "kicker") -> QLabel:
    """Etiqueta pequeña y apagada encima de un título, en tipo normal (sin mayúsculas ni espaciado)."""
    lab = QLabel(text[:1].upper() + text[1:].lower() if text.isupper() else text)
    lab.setProperty("role", role)
    f = QFont(theme.ui_family())
    f.setPointSizeF(9)
    f.setWeight(QFont.Medium)
    lab.setFont(f)
    return lab


def title(text: str, size_pt: float = 16, role: str = "title") -> QLabel:
    lab = QLabel(text)
    lab.setProperty("role", role)
    f = QFont(theme.title_family())
    f.setPointSizeF(size_pt)
    f.setWeight(QFont.Medium)
    lab.setFont(f)
    lab.setWordWrap(True)
    return lab


def glow(widget: QWidget, color: str | None = None, radius: int = 26) -> None:
    """Antes, brillo de color alrededor de los botones principales. El diseño «Cabina» no lleva brillos:
    solo quita un efecto que hubiera."""
    widget.setGraphicsEffect(None)


class Segmented(QFrame):
    """Selector de dos o más opciones como las pestañas de `entrar.html` (fondo hundido, la elegida un escalón más clara)."""

    def __init__(self, labels: list[str], parent=None):
        super().__init__(parent)
        self.setObjectName("segmented")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(3, 3, 3, 3)
        lay.setSpacing(2)
        self.group = QButtonGroup(self)
        self.group.setExclusive(True)
        self.buttons: list[QPushButton] = []
        for i, text in enumerate(labels):
            b = QPushButton(text)
            b.setProperty("role", "seg")
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            b.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            self.group.addButton(b, i)
            lay.addWidget(b)
            self.buttons.append(b)
        if self.buttons:
            self.buttons[0].setChecked(True)

    def set_current(self, i: int) -> None:
        self.buttons[i].setChecked(True)

    def current(self) -> int:
        return self.group.checkedId()
