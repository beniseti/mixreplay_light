"""Ventana «Compartir» de una sesión del Histórico (ver `rkbx_practice/share.py`)."""

from __future__ import annotations

import json
import subprocess
import sys
import webbrowser
from pathlib import Path

from PySide6.QtWidgets import (QApplication, QDialog, QGridLayout, QHBoxLayout, QLabel, QLineEdit,
                               QPushButton, QVBoxLayout)

from .. import share
from . import neon, theme
from .i18n import tr


def open_folder(path: Path) -> None:
    try:
        if sys.platform.startswith("win"):
            subprocess.Popen(["explorer", "/select,", str(path)])
        elif sys.platform == "darwin":
            subprocess.Popen(["open", "-R", str(path)])
        else:
            subprocess.Popen(["xdg-open", str(path.parent)])
    except OSError:
        pass


def _wrap(text: str) -> QLabel:
    lab = QLabel(text)
    lab.setWordWrap(True)
    return lab


class ShareDialog(QDialog):
    def __init__(self, json_path, site: str | None = None, parent=None, open_review=None):
        super().__init__(parent)
        self._open_review = open_review       # arranca la página de revisión y devuelve su dirección
        self.path = Path(json_path)
        self.data = json.loads(self.path.read_text(encoding="utf-8"))
        self.site = (site or share.SITE).rstrip("/")
        self.setWindowTitle(tr("Compartir sesión"))
        self.setMinimumWidth(520)
        self.setMaximumWidth(640)
        lay = QVBoxLayout(self)
        if theme.is_neon():
            lay.setContentsMargins(20, 18, 20, 16)
            lay.addWidget(neon.kicker(tr("Compartir"), "kickerCyan"))
            lay.addWidget(neon.title(share.session_name(self.data), 14))

        if open_review is not None and (self.data.get("audio") or {}).get("file"):
            lay.addWidget(_wrap(tr("<b>Resumen en vídeo</b> de 30 o 60 segundos con lo más intenso de tus temas, para "
                                   "historias y redes. Sale montado solo y lo puedes retocar en el navegador.")))
            b = QPushButton(tr("Crear resumen"))
            b.setProperty("role", "primary")
            b.clicked.connect(self._summary)
            lay.addWidget(b)

        lay.addWidget(_wrap(tr("<b>1. Publica el audio</b> en SoundCloud o Mixcloud. Se copia la "
                                "descripción con la tracklist y se abren su página de subida y la carpeta "
                                "del archivo de audio: arrástralo a la página y pega la descripción.")))
        row = QHBoxLayout()
        for key, label in (("soundcloud", "SoundCloud"), ("mixcloud", "Mixcloud")):
            b = QPushButton(tr("Publicar en {site}", site=label))
            b.clicked.connect(lambda _=False, k=key: self._publish(k))
            row.addWidget(b)
        lay.addLayout(row)

        lay.addWidget(_wrap(tr("<b>2. Pega aquí el enlace de tu mezcla</b> cuando esté publicada: es el que "
                                "se comparte en las redes (sin él, se comparte la web de la app).")))
        self.url = QLineEdit(self.data.get("published_url") or "")
        self.url.setPlaceholderText("https://soundcloud.com/… · https://www.mixcloud.com/…")
        self.url.editingFinished.connect(self._save_url)
        lay.addWidget(self.url)

        lay.addWidget(_wrap(tr("<b>3. Compártela</b>")))
        grid = QGridLayout()
        for i, (label, fn) in enumerate(((tr("X (Twitter)"), self._x), ("Facebook", self._facebook),
                                         ("Instagram", self._instagram))):
            b = QPushButton(label)
            b.clicked.connect(fn)
            grid.addWidget(b, 0, i)
        lay.addLayout(grid)
        self.msg = QLabel("")
        self.msg.setWordWrap(True)
        lay.addWidget(self.msg)
        close = QPushButton(tr("Cerrar"))
        close.clicked.connect(self.accept)
        lay.addWidget(close)

    # ------------------------------------------------------------------
    def _save_url(self) -> None:
        url = self.url.text().strip()
        if url and not url.startswith(("http://", "https://")):
            url = "https://" + url
        if (self.data.get("published_url") or "") == url:
            return
        self.data["published_url"] = url or None
        try:
            stored = json.loads(self.path.read_text(encoding="utf-8"))
            stored["published_url"] = self.data["published_url"]
            self.path.write_text(json.dumps(stored, ensure_ascii=False, indent=2), encoding="utf-8")
        except OSError:
            pass

    def _summary(self) -> None:
        try:
            webbrowser.open(f"{self._open_review()}?s={self.path.stem}&resumen=1")
        except OSError as exc:
            self.msg.setText(tr("No se pudo abrir la página de revisión: {error}", error=exc))

    def _publish(self, key: str) -> None:
        QApplication.clipboard().setText(share.description(self.data, self.site))
        webbrowser.open(share.UPLOAD_PAGES[key])
        audio = (self.data.get("audio") or {}).get("file")
        if audio:
            open_folder(self.path.parent / audio)
        self.msg.setText(tr("Descripción copiada. Arrastra el archivo de audio a la página y pega la descripción "
                            "(Ctrl+V)."))

    def _x(self) -> None:
        self._save_url()
        webbrowser.open(share.x_url(self.data, self.site))

    def _facebook(self) -> None:
        self._save_url()
        webbrowser.open(share.facebook_url(self.data, self.site))

    def _instagram(self) -> None:
        self._save_url()
        QApplication.clipboard().setText(share.instagram_text(self.data, self.site))
        webbrowser.open("https://www.instagram.com/")
        self.msg.setText(tr("Instagram no deja compartir desde fuera de su app: el texto con el enlace está "
                            "copiado, pégalo en tu publicación o historia."))
