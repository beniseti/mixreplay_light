"""Piezas visuales de la web en la ventana: fondo, logo, etiquetas pequeñas y títulos.

Diseño «Cabina» (diciembre 2026, skill unslop; decisión del usuario: la app igual que la web): fondo
grafito liso, sin cuadrícula ni brillos, etiquetas en tipo normal (sin mayúsculas espaciadas). Los
nombres (`NeonBackground`, `glow`…) se conservan para no tocar todas las ventanas; `glow` ya no hace nada.
"""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPolygonF
from PySide6.QtWidgets import (QButtonGroup, QFrame, QHBoxLayout, QLabel,
                               QPushButton, QSizePolicy, QVBoxLayout, QWidget)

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
MIXLIGHT_CROSS = ("#FFF3EA", "#B23A10")   # donde se cruzan los haces: sobre fondo oscuro y sobre claro
# Logo de Mixlight (dos haces de luz que forman una M), en una caja de 100 x 72: igual que web/logo.svg
BEAMS_BOX = (100.0, 72.0)
BEAMS = (((24, 0), (38, 0), (70, 72), (0, 72)), ((76, 0), (62, 0), (30, 72), (100, 72)), ((50, 27), (70, 72), (30, 72)))


def logo_colors() -> tuple[str, str]:
    """Colores de las barras «cyan» y «pink» del logo de MixReplay."""
    return theme.CYAN or "#22E5FF", theme.PINK or "#FF2BD6"


def paint_beams(p: QPainter, rect: QRectF, left: float = 1.0, right: float = 1.0, grow: float = 1.0,
                on_light: bool = False) -> None:
    """Logo de Mixlight dentro de `rect`. `left`/`right`: luz de cada haz (0..1); `grow`: cuánto ha bajado."""
    k = min(rect.width() / BEAMS_BOX[0], rect.height() / BEAMS_BOX[1])
    x0 = rect.center().x() - BEAMS_BOX[0] * k / 2
    y0 = rect.center().y() - BEAMS_BOX[1] * k / 2
    p.save()
    p.setRenderHint(QPainter.Antialiasing, True)
    p.setPen(Qt.NoPen)
    if grow < 1.0:
        p.setClipRect(QRectF(x0, y0, BEAMS_BOX[0] * k, BEAMS_BOX[1] * k * max(0.0, grow)))
    for pts, color, alpha in zip(BEAMS, (MIXLIGHT_LIGHT, MIXLIGHT, MIXLIGHT_CROSS[on_light]),
                                 (left, right, min(left, right))):
        c = QColor(color)
        c.setAlphaF(min(1.0, max(0.0, alpha)))
        p.setBrush(c)
        p.drawPolygon(QPolygonF([QPointF(x0 + x * k, y0 + y * k) for x, y in pts]))
    p.restore()


class LogoMark(QWidget):
    """Logo de la web: cuatro barras redondeadas cian / magenta de distinta altura (en Mixlight, dos haces)."""

    BARS = ((0.40, "cyan"), (1.0, "pink"), (0.65, "cyan"), (0.85, "pink"))

    def __init__(self, height: int = 24, parent=None):
        super().__init__(parent)
        self._h = height
        bar = max(3, round(height / 6))
        gap = max(2, round(height / 8))
        self._bar, self._gap = bar, gap
        if is_mixlight():
            self.setFixedSize(round(height * BEAMS_BOX[0] / BEAMS_BOX[1]), height)
        else:
            self.setFixedSize(4 * bar + 3 * gap, height)

    def paintEvent(self, _ev) -> None:  # noqa: N802 (Qt)
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setPen(Qt.NoPen)
        if is_mixlight():
            light = theme.current == "system" and self.palette().window().color().lightness() > 128
            paint_beams(p, QRectF(self.rect()), on_light=light)
            return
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
    lab = QLabel(text)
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


class Tile(QPushButton):
    """Botón con título y una línea que dice qué hace, que se parte si no cabe. Un QPushButton normal no
    parte el texto: con frases largas obligaba a toda la ventana a medir más de 900 px de ancho."""

    def __init__(self, title: str, text: str, parent=None):
        super().__init__(parent)
        self.setProperty("role", "tile")
        self.setAccessibleName(title)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 12, 16, 12)
        lay.setSpacing(3)
        name, what = QLabel(title), QLabel(text)
        f = name.font()
        f.setWeight(QFont.DemiBold)
        name.setFont(f)
        what.setProperty("role", "dim")
        for lab in (name, what):
            lab.setWordWrap(True)
            lab.setAttribute(Qt.WA_TransparentForMouseEvents)     # el clic es del botón
            lay.addWidget(lab)
        lay.addStretch(1)
        policy = QSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        policy.setHeightForWidth(True)
        self.setSizePolicy(policy)

    def hasHeightForWidth(self) -> bool:  # noqa: N802 (Qt)
        return True

    def heightForWidth(self, width: int) -> int:  # noqa: N802 (Qt)
        return self.layout().heightForWidth(width)

    def sizeHint(self) -> QSize:  # noqa: N802 (Qt)
        return QSize(210, self.heightForWidth(210))

    def minimumSizeHint(self) -> QSize:  # noqa: N802 (Qt)
        return QSize(180, self.heightForWidth(210))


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
