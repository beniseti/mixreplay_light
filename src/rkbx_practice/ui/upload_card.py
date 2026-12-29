"""Tarjeta animada de subida a la nube (pedido del usuario: «animación de subir sesión al
servidor cuando acaba la grabación»). Una nube con una flecha que sube, barra de progreso y
el paso actual; al terminar enseña ✓ unos segundos y se oculta."""

from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QProgressBar, QPushButton, QVBoxLayout, QWidget

from . import theme
from .i18n import tr


class CloudIcon(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(64, 48)
        self.state = "busy"           # busy | done | error
        self.t = 0.0
        self._timer = QTimer(self, interval=30, timeout=self._tick)

    def start(self) -> None:
        self.state = "busy"
        self._timer.start()

    def finish(self, ok: bool) -> None:
        self.state = "done" if ok else "error"
        self._timer.stop()
        self.update()

    def _tick(self) -> None:
        self.t += 0.03
        self.update()

    def paintEvent(self, _ev) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w = self.width()
        cloud = QPainterPath()
        for r in (QRectF(6, 18, 22, 22), QRectF(18, 8, 28, 28), QRectF(36, 18, 22, 22)):
            part = QPainterPath()
            part.addEllipse(r)
            cloud = cloud.united(part)
        base = QPainterPath()
        base.addRect(QRectF(17, 26, 30, 14))
        cloud = cloud.united(base)
        color = {"busy": theme.ACCENT, "done": theme.OK, "error": theme.BAD}[self.state]
        glow = 0.55 + 0.45 * math.sin(self.t * 4) if self.state == "busy" else 1.0
        p.setPen(QPen(QColor(color), 2.2))
        c = QColor(color)
        c.setAlphaF(0.12 * glow)
        p.setBrush(c)
        p.drawPath(cloud)
        p.setPen(QPen(self.palette().windowText().color(), 2.4, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        cx = w / 2
        if self.state == "busy":
            # flecha que sube una y otra vez dentro de la nube
            k = (self.t * 1.2) % 1.0
            y = 38 - k * 20
            p.setOpacity(1.0 - k * 0.8)
            p.drawLine(QPointF(cx, y), QPointF(cx, y + 10))
            p.drawLine(QPointF(cx - 5, y + 5), QPointF(cx, y))
            p.drawLine(QPointF(cx + 5, y + 5), QPointF(cx, y))
        elif self.state == "done":
            p.drawLine(QPointF(cx - 8, 26), QPointF(cx - 2, 32))
            p.drawLine(QPointF(cx - 2, 32), QPointF(cx + 9, 20))
        else:
            p.drawLine(QPointF(cx - 6, 20), QPointF(cx + 6, 32))
            p.drawLine(QPointF(cx + 6, 20), QPointF(cx - 6, 32))
        p.end()


class UploadCard(QFrame):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("card")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(14, 10, 14, 10)
        self.icon = CloudIcon()
        lay.addWidget(self.icon)
        col = QVBoxLayout()
        self.title = QLabel()
        self.title.setStyleSheet("font-weight: 600;")
        self.detail = QLabel()
        self.detail.setWordWrap(True)
        self.detail.setOpenExternalLinks(True)
        self.bar = QProgressBar()
        self.bar.setRange(0, 1000)
        self.bar.setTextVisible(False)
        self.bar.setFixedHeight(6)
        col.addWidget(self.title)
        col.addWidget(self.bar)
        col.addWidget(self.detail)
        lay.addLayout(col, 1)
        self.close_btn = QPushButton("×")
        self.close_btn.setFixedSize(30, 30)
        self.close_btn.setStyleSheet("padding: 0; font-size: 16px; min-height: 0;")
        self.close_btn.clicked.connect(self.hide)
        lay.addWidget(self.close_btn, 0, Qt.AlignTop)
        self._hide_timer = QTimer(self, singleShot=True, timeout=self.hide)
        self.hide()

    def start(self) -> None:
        self._hide_timer.stop()
        self.title.setText(tr("Subiendo la sesión a la nube…"))
        self.detail.setText("")
        self.bar.setValue(0)
        self.bar.show()
        self.icon.start()
        self.show()

    def progress(self, text: str, frac: float) -> None:
        self.detail.setText(text)
        self.bar.setValue(int(max(0.0, min(1.0, frac)) * 1000))

    def done(self, url: str) -> None:
        self.icon.finish(True)
        self.bar.setValue(1000)
        self.title.setText(tr("Sesión subida a la nube"))
        self.detail.setText(f'<a href="{url}" style="color:{theme.ACCENT}">{tr("Abrir en la web")}</a>' if url else "")
        self._hide_timer.start(12000)

    def failed(self, msg: str) -> None:
        self.icon.finish(False)
        self.bar.hide()
        self.title.setText(tr("No se pudo subir a la nube"))
        self.detail.setText(msg)
