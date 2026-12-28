"""Primera vez que se entra con la cuenta (pedido del usuario): cuántos decks usa (elección visual: 2, 3 o 4),
con qué programa de DJ pincha (el abierto o instalado en el PC sale marcado), qué controladora usa (detectada en los dispositivos del PC si se puede) y su nivel de DJ. Los decks se guardan
en ``config.local.json``; el perfil va al servidor para conocer a los usuarios (``POST /api/v1/me/profile``)."""
from __future__ import annotations

import logging
import threading

from PySide6.QtCore import QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (QButtonGroup, QComboBox, QDialog, QGridLayout, QHBoxLayout, QLabel, QLineEdit,
                               QPushButton, QSizePolicy, QToolButton, QVBoxLayout)

from .i18n import tr

log = logging.getLogger(__name__)

LEVELS = [("beginner", "Principiante", "Estoy empezando"),
          ("amateur", "Amateur", "Pincho por afición"),
          ("pro", "Profesional", "Pincho en clubes o eventos")]
MUSIC = [("energia", "Energía", "Techno, hard techno, música con drops"),
         ("ambiente", "Ambiente", "House, lounge, algo más tranquilo")]
SOFTWARE = [("rekordbox", "Rekordbox"), ("serato", "Serato DJ"), ("mixxx", "Mixxx"), ("virtualdj", "VirtualDJ"),
            ("other", "Otro")]
DECK_HINTS = {2: "Lo habitual (DDJ-FLX4, DDJ-400…)", 3: "Dos decks y uno de apoyo",
              4: "Mesas de 4 canales"}


def decks_pixmap(n: int, size: QSize = QSize(168, 84)) -> QPixmap:
    """Dibujo de n platos (diseño propio, como los de la revisión)."""
    pm = QPixmap(size * 2)
    pm.setDevicePixelRatio(2)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    w, h = size.width(), size.height()
    gap = 6
    d = min(h - 8, (w - gap * (n + 1)) / n)
    x0 = (w - (n * d + (n - 1) * gap)) / 2
    for i in range(n):
        r = QRectF(x0 + i * (d + gap), (h - d) / 2, d, d)
        color = QColor("#22E5FF") if i % 2 == 0 else QColor("#FF2BD6")
        p.setPen(QPen(color, 2.2))
        p.setBrush(QColor("#14111F"))
        p.drawEllipse(r)
        p.setPen(QPen(QColor("#2A2638"), 1))
        for k in (0.72, 0.5):
            p.drawEllipse(r.center(), d * k / 2, d * k / 2)
        p.setPen(Qt.NoPen)
        p.setBrush(color)
        p.drawEllipse(r.center(), d * 0.08, d * 0.08)
    p.end()
    return pm


class ProfileDialog(QDialog):
    """Tres preguntas cortas. ``result_profile()`` → {decks, controller, detected, level} o None."""
    controllers_found = Signal(object)
    software_found = Signal(object)

    def __init__(self, parent=None, decks: int = 2, detector=None, software_detector=None):
        super().__init__(parent)
        self.setWindowTitle(tr("Cuéntanos un poco de ti"))
        self.setMinimumWidth(760)
        from . import neon, theme
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 20, 24, 18)
        lay.setSpacing(10)
        if theme.is_neon():
            lay.addWidget(neon.kicker(tr("Bienvenida"), "kickerCyan"))
            lay.addWidget(neon.title(tr("Cuéntanos un poco de ti"), 15))
        intro = QLabel(tr("Cinco preguntas rápidas para preparar la app (y conocerte un poco). Puedes cambiar los "
                          "decks cuando quieras en Ver → Decks."))
        intro.setWordWrap(True)
        lay.addWidget(intro)

        # --- decks (visual) ---
        lay.addWidget(QLabel("<b>1. " + tr("¿Cuántos decks usas?") + "</b>"))
        row = QHBoxLayout()
        self.decks_group = QButtonGroup(self)
        for n in (2, 3, 4):
            b = QToolButton()                     # dibujo arriba y texto debajo
            b.setText(f"{n} decks\n{tr(DECK_HINTS[n])}")
            b.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
            b.setCheckable(True)
            b.setIcon(QIcon(decks_pixmap(n)))
            b.setIconSize(QSize(168, 84))
            b.setMinimumSize(220, 160)
            b.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            b.setStyleSheet("QToolButton { padding: 10px; border-radius: 16px; border: 1px solid #3A3550;"
                            " background: #14111F; color: #F4F2FF; font-weight: 600; }"
                            "QToolButton:checked { border: 2px solid #22E5FF; background: #102530; }")
            self.decks_group.addButton(b, n)
            row.addWidget(b)
        if self.decks_group.button(decks) is not None:
            self.decks_group.button(decks).setChecked(True)
        lay.addLayout(row)
        lay.addSpacing(10)

        # --- programa de DJ ---
        lay.addWidget(QLabel("<b>2. " + tr("¿Con qué programa de DJ pinchas?") + "</b>"))
        srow = QHBoxLayout()
        self.software_group = QButtonGroup(self)
        for i, (key, name) in enumerate(SOFTWARE):
            b = QToolButton()
            b.setText(tr(name))
            b.setCheckable(True)
            b.setMinimumHeight(44)
            b.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            b.setStyleSheet("QToolButton { padding: 8px; border-radius: 12px; border: 1px solid #3A3550;"
                            " background: #14111F; color: #F4F2FF; font-weight: 600; }"
                            "QToolButton:checked { border: 2px solid #22E5FF; background: #102530; }")
            b.setProperty("software", key)
            self.software_group.addButton(b, i)
            srow.addWidget(b)
        lay.addLayout(srow)
        self.software_other = QLineEdit()
        self.software_other.setPlaceholderText(tr("¿Cuál? (Traktor, Engine DJ, djay…)"))
        self.software_other.setMaxLength(60)
        self.software_other.setVisible(False)
        lay.addWidget(self.software_other)
        self.software_label = QLabel("… " + tr("Buscando programas de DJ en el PC…"))
        self.software_label.setProperty("role", "dim")
        lay.addWidget(self.software_label)
        self.software_detected: list[str] = []
        self.software_group.buttonToggled.connect(lambda *_: self._update())
        lay.addSpacing(6)

        # --- controladora ---
        lay.addWidget(QLabel("<b>3. " + tr("¿Qué controladora usas casi siempre?") + "</b>"))
        self.controller = QComboBox()
        self.controller.setEditable(True)
        from ..devices import COMMON_CONTROLLERS
        self._common = [tr(x) if x == "Otra" else x for x in COMMON_CONTROLLERS]
        self.controller.addItems(self._common)
        self.controller.setCurrentIndex(-1)
        self.controller.lineEdit().setPlaceholderText(tr("Elige o escribe el modelo"))
        lay.addWidget(self.controller)
        self.detect_label = QLabel("… " + tr("Buscando controladoras conectadas al PC…"))
        self.detect_label.setProperty("role", "dim")
        lay.addWidget(self.detect_label)
        self.detected = ""

        # --- nivel ---
        lay.addWidget(QLabel("<b>4. " + tr("¿Qué nivel de DJ tienes?") + "</b>"))
        grid = QGridLayout()
        self.level_group = QButtonGroup(self)
        for i, (key, name, hint) in enumerate(LEVELS):
            b = QToolButton()
            b.setText(f"{tr(name)}\n{tr(hint)}")
            b.setToolButtonStyle(Qt.ToolButtonTextOnly)
            b.setCheckable(True)
            b.setMinimumSize(220, 72)
            b.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            b.setStyleSheet("QToolButton { padding: 10px; border-radius: 14px; border: 1px solid #3A3550;"
                            " background: #14111F; color: #F4F2FF; font-weight: 600; }"
                            "QToolButton:checked { border: 2px solid #FF2BD6; background: #2A1030; }")
            b.setProperty("level", key)
            self.level_group.addButton(b, i)
            grid.addWidget(b, 0, i)
        lay.addLayout(grid)
        self.level_group.buttonToggled.connect(lambda *_: self._update())

        # --- música (estilo de las luces de Mixlight; 20 dic 2026) ---
        lay.addWidget(QLabel("<b>5. " + tr("¿Qué música pinchas?") + "</b>"))
        mrow = QHBoxLayout()
        self.music_group = QButtonGroup(self)
        for i, (key, name, hint) in enumerate(MUSIC):
            b = QToolButton()
            b.setText(f"{tr(name)}\n{tr(hint)}")
            b.setToolButtonStyle(Qt.ToolButtonTextOnly)
            b.setCheckable(True)
            b.setMinimumSize(220, 64)
            b.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            b.setStyleSheet("QToolButton { padding: 10px; border-radius: 14px; border: 1px solid #3A3550;"
                            " background: #14111F; color: #F4F2FF; font-weight: 600; }"
                            "QToolButton:checked { border: 2px solid #22E5FF; background: #102530; }")
            b.setProperty("music", key)
            self.music_group.addButton(b, i)
            mrow.addWidget(b)
        self.music_group.button(0).setChecked(True)
        lay.addLayout(mrow)
        self.decks_group.buttonToggled.connect(lambda *_: self._update())

        brow = QHBoxLayout()
        self.skip_btn = QPushButton(tr("Ahora no"))
        self.skip_btn.clicked.connect(self.reject)
        self.ok_btn = QPushButton(tr("Guardar y empezar"))
        self.ok_btn.setProperty("role", "primary")
        self.ok_btn.clicked.connect(self.accept)
        brow.addStretch(1)
        brow.addWidget(self.skip_btn)
        brow.addWidget(self.ok_btn)
        lay.addLayout(brow)
        self._update()

        from ..devices import detect_controllers
        self.controllers_found.connect(self._on_found)
        det = detector or detect_controllers
        threading.Thread(target=lambda: self.controllers_found.emit(det()), daemon=True,
                         name="detect-controllers").start()
        self.software_found.connect(self._on_software)
        if software_detector is not None:
            def find():
                try:
                    self.software_found.emit(software_detector())
                except Exception:  # noqa: BLE001
                    self.software_found.emit(None)
            threading.Thread(target=find, daemon=True, name="detect-dj-software").start()
        else:
            self.software_label.setVisible(False)

    def _software_button(self, key: str):
        for b in self.software_group.buttons():
            if b.property("software") == key:
                return b
        return None

    def _on_software(self, found) -> None:
        """found = (abiertos, instalados) por id; se marca el abierto o, si no, el único instalado."""
        if not found:
            self.software_label.setText(tr("No se pudo saber qué programas de DJ tienes: elígelo tú."))
            return
        running, installed = found
        names = dict(SOFTWARE)
        self.software_detected = list(running) + list(installed)
        pick = running[0] if running else (installed[0] if len(installed) == 1 else None)
        if pick and self.software_group.checkedButton() is None and self._software_button(pick):
            self._software_button(pick).setChecked(True)
        parts = []
        if running:
            parts.append(tr("Abierto ahora: {name}", name=", ".join(names.get(x, x) for x in running)))
        if installed:
            parts.append(tr("Instalado: {name}", name=", ".join(names.get(x, x) for x in installed)))
        self.software_label.setText(("✅ " + " · ".join(parts)) if parts else
                                    tr("No hemos encontrado ningún programa de DJ en el PC: elígelo tú."))

    def _on_found(self, found) -> None:
        if found:
            self.detected = found[0]
            for name in reversed(found):
                if self.controller.findText(name) < 0:
                    self.controller.insertItem(0, name)
            if not self.controller.currentText():
                self.controller.setCurrentText(found[0])
            self.detect_label.setText("✅ " + tr("Detectada en tu PC: {name}", name=", ".join(found)))
        elif found is None:
            self.detect_label.setText(tr("No se pudo buscar en los dispositivos del PC: elígela de la lista."))
        else:
            self.detect_label.setText(tr("No hay ninguna controladora conectada ahora: elígela de la lista."))

    def software(self) -> str:
        b = self.software_group.checkedButton()
        return b.property("software") if b is not None else ""

    def _update(self) -> None:
        self.software_other.setVisible(self.software() == "other")
        self.ok_btn.setEnabled(self.decks_group.checkedId() in (2, 3, 4) and self.level_group.checkedButton()
                               is not None and bool(self.software()))

    def result_profile(self) -> dict | None:
        b = self.level_group.checkedButton()
        if b is None or self.decks_group.checkedId() not in (2, 3, 4) or not self.software():
            return None
        return {"decks": self.decks_group.checkedId(), "controller": self.controller.currentText().strip(),
                "detected": self.detected, "level": b.property("level"), "software": self.software(),
                "software_other": self.software_other.text().strip() if self.software() == "other" else "",
                "software_detected": ",".join(self.software_detected),
                "music": self.music_group.checkedButton().property("music")}


def remember_software(cfg, software: str) -> None:
    """El programa elegido pasa a ser el «último usado»: es el que se abre si no hay ninguno en marcha
    (con ``dj.software: auto`` sigue mandando el que esté abierto)."""
    try:
        from ..dj import all_backends, remember
        if software in all_backends():
            remember(cfg, all_backends()[software])
    except Exception:  # noqa: BLE001
        log.warning("No se pudo guardar el programa de DJ", exc_info=True)


def remember_music(cfg, music: str) -> None:
    """El estilo elegido es el de las luces de Mixlight (`lights.mode`), si está instalado o se instala luego."""
    if music not in ("energia", "ambiente") or cfg.source_path is None:
        return
    try:
        from ..config import save_value
        save_value(cfg.source_path, ["lights", "mode"], music)
        lights = getattr(cfg, "lights", None)
        if lights is not None and hasattr(lights, "mode"):
            lights.mode = music
    except Exception:  # noqa: BLE001
        log.warning("No se pudo guardar el estilo de música", exc_info=True)


def remember_controller(cfg, name: str) -> None:
    """La controladora del perfil, también en el PC: la página de revisión enseña ese equipo."""
    if not name or name == cfg.ui.controller:
        return
    cfg.ui.controller = name
    if cfg.source_path is None:
        return
    try:
        from ..config import save_value
        save_value(cfg.source_path, ["ui", "controller"], name)
    except Exception:  # noqa: BLE001
        log.warning("No se pudo guardar la controladora", exc_info=True)


def needs_profile(account: dict | None) -> bool:
    return isinstance(account, dict) and bool(account) and not account.get("profile")


def ask_profile(cfg, parent=None, detector=None, software_detector=None) -> dict | None:
    """Enseña el cuestionario; guarda los decks en local y el perfil en el servidor (sin bloquear si falla)."""
    if software_detector is None:
        def software_detector():
            from ..dj import detect_for_profile
            return detect_for_profile(cfg)
    dlg = ProfileDialog(parent, decks=cfg.rekordbox.decks, detector=detector, software_detector=software_detector)
    if dlg.exec() != QDialog.Accepted:
        return None
    prof = dlg.result_profile()
    if prof is None:
        return None
    cfg.rekordbox.decks = prof["decks"]
    if cfg.source_path is not None:
        from ..config import save_value
        try:
            save_value(cfg.source_path, ["rekordbox", "decks"], prof["decks"])
        except OSError:
            log.exception("No se pudo guardar el número de decks")
    remember_software(cfg, prof.get("software", ""))
    remember_music(cfg, prof.get("music", ""))
    remember_controller(cfg, prof.get("controller", ""))

    def send():
        try:
            from ..cloud.client import client_for
            client = client_for(cfg)
            client.timeout = 8
            client.set_profile(prof)
        except Exception:  # noqa: BLE001 - sin red: se volverá a preguntar la próxima vez
            log.warning("No se pudo enviar el perfil", exc_info=True)
    threading.Thread(target=send, daemon=True, name="send-profile").start()
    return prof
