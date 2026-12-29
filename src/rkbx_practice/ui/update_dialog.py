"""Aviso de versión nueva en la ventana y su actualización con un clic (:mod:`rkbx_practice.updates`)."""

from __future__ import annotations

import logging

from PySide6.QtCore import QObject, Qt, QTimer
from PySide6.QtWidgets import QApplication, QDialog, QHBoxLayout, QLabel, QMessageBox, QProgressBar, QPushButton, QVBoxLayout

from .. import updates
from ..branding import APP_NAME, APP_VERSION
from .cloud_dialog import _Worker, uploading
from .i18n import tr

log = logging.getLogger(__name__)


class Updater(QObject):
    """Busca una versión nueva al abrir (sin molestar si no hay red) y enseña el botón de la cabecera. La ventana,
    la principal o la de entrar en la cuenta, tiene ``cfg`` y ``update_btn``."""

    def __init__(self, win):
        super().__init__(win)
        self.win, self._worker, self.asked = win, None, False
        self._then = None

    @property
    def found(self):
        return getattr(QApplication.instance(), "_rkbx_update", None)       # se conserva si la ventana se rehace

    def start(self) -> None:
        self.show_button()
        if self.found is None and updates.can_update(self.win.cfg):
            updates.clean()                                                 # el instalador de la última actualización
            if self.win.cfg.ui.check_updates:
                self.look()

    def unless_found(self, then) -> None:
        """Llama a ``then`` cuando se sepa que no hay versión nueva, o si la búsqueda tarda: nada debe abrirse encima
        del aviso (visto por el usuario: el tutorial del equipo lo tapaba)."""
        self._then = then
        if self._worker is None:
            QTimer.singleShot(800, self._go_on)
        else:
            QTimer.singleShot(5000, self._go_on)

    def _go_on(self) -> None:
        then, self._then = self._then, None
        if then is not None and self.found is None:
            QTimer.singleShot(0, then)

    def look(self, asked: bool = False) -> None:
        self.asked = self.asked or asked
        if self._worker is not None:
            return
        self._worker = w = _Worker()
        w.finished.connect(self._done)
        w.failed.connect(self._failed)
        w.run(updates.check, self.win.cfg)

    def _done(self, up) -> None:
        self._worker, asked, self.asked = None, self.asked, False
        QApplication.instance()._rkbx_update = up
        self.show_button()
        if asked and up is None:
            QMessageBox.information(self.win, APP_NAME, tr("Tienes la última versión ({v}).", v=APP_VERSION))
        elif asked:
            self.open()
        self._go_on()

    def _failed(self, msg: str) -> None:
        self._worker, asked, self.asked = None, self.asked, False
        log.info("No se pudo buscar una versión nueva: %s", msg)
        if asked:
            QMessageBox.warning(self.win, APP_NAME, tr("No se pudo buscar una versión nueva: {error}", error=msg))
        self._go_on()

    def show_button(self) -> None:
        up = self.found
        self.win.update_btn.setVisible(up is not None)
        if up is not None:
            self.win.update_btn.setText(tr("Actualizar a {v}", v=up.version))

    def ask(self) -> None:
        """Ayuda → «Buscar actualizaciones…»."""
        if not updates.can_update(self.win.cfg):
            QMessageBox.information(self.win, APP_NAME, tr("Esta copia no se instaló con el instalador, así que no se "
                                                           "actualiza sola. Versión {v}.", v=APP_VERSION))
            return
        self.look(asked=True)

    def open(self) -> None:
        if self.found is None:
            return
        ctl = getattr(self.win, "ctl", None)                               # al entrar en la cuenta aún no hay
        if ctl is not None and ctl.recorder.recording:
            QMessageBox.information(self.win, APP_NAME, tr("Estás grabando. Para la grabación y actualiza después."))
            return
        if uploading():
            QMessageBox.information(self.win, APP_NAME, tr("Se está subiendo una sesión a la nube. Actualiza cuando acabe."))
            return
        UpdateDialog(self.win, self.found).exec()


class UpdateDialog(QDialog):
    def __init__(self, win, up):
        super().__init__(win)
        self.win, self.up = win, up
        self._stop = self._leaving = False
        self._proc = self._ready = None
        self.setWindowTitle(tr("Actualizar {app}", app=APP_NAME))
        self.setMinimumWidth(420)
        root = QVBoxLayout(self)
        root.setContentsMargins(22, 20, 22, 18)
        root.setSpacing(12)
        self.text = QLabel(tr("Hay una versión nueva, la {new}. Tienes la {old}.\n\nSe descargan {mb} MB, la app se cierra, se "
                              "actualiza y se vuelve a abrir. Tus ajustes y tus grabaciones no cambian. Si Windows te pide "
                              "permiso, acéptalo.", new=up.version, old=APP_VERSION, mb=max(1, round(up.size / 1e6))))
        self.text.setWordWrap(True)
        root.addWidget(self.text)
        self.bar = QProgressBar()
        self.bar.setRange(0, 1000)
        self.bar.setTextVisible(False)
        self.bar.hide()
        root.addWidget(self.bar)
        row = QHBoxLayout()
        row.addStretch(1)
        self.no = QPushButton(tr("Ahora no"))
        self.no.clicked.connect(self.reject)
        self.go = QPushButton(tr("Actualizar"))
        self.go.setProperty("role", "primary")
        self.go.clicked.connect(self.begin)
        row.addWidget(self.no)
        row.addWidget(self.go)
        root.addLayout(row)
        self._timer = QTimer(self, interval=200, timeout=self._wait)

    def begin(self) -> None:
        self._stop = False
        self.go.setEnabled(False)
        self.no.setText(tr("Cancelar"))
        self.text.setText(tr("Descargando la versión {v}… Puedes seguir usando el programa de DJ.", v=self.up.version))
        self.bar.setValue(0)
        self.bar.show()
        self._worker = w = _Worker()
        w.progress.connect(lambda _t, f: self.bar.setValue(int(f * 1000)), Qt.QueuedConnection)
        w.finished.connect(self._downloaded)
        w.failed.connect(self._failed)
        w.run(updates.download, self.up, lambda f: w.progress.emit("", f), lambda: self._stop)

    def _downloaded(self, path) -> None:
        if self._stop:
            return
        self.bar.setRange(0, 0)
        self.text.setText(tr("Instalando la versión {v}… Si Windows te pide permiso, acéptalo.", v=self.up.version))
        self.no.setEnabled(False)
        try:
            self._proc, self._ready = updates.launch(path, self.up)
        except (updates.UpdateError, OSError) as exc:
            self._failed(str(exc))
            return
        self._timer.start()

    def _wait(self) -> None:
        """El instalador ya tiene permiso → cerrar la app. Si acaba antes, no se aceptó: todo sigue como estaba."""
        if self._ready.exists():
            self._timer.stop()
            self._leaving = True
            self.accept()
            QTimer.singleShot(0, self._quit)
        elif self._proc.poll() is not None:
            self._timer.stop()
            self._failed(tr("no se dio permiso o el instalador no arrancó"))

    def _quit(self) -> None:
        log.info("Se cierra para actualizar a %s", self.up.version)
        self.win.close()                                                     # guarda y para la lectura en vivo
        QApplication.instance().quit()

    def _failed(self, msg: str) -> None:
        if self._stop:
            return
        log.warning("No se pudo actualizar: %s", msg)
        self.bar.setRange(0, 1000)
        self.bar.hide()
        self.text.setText(tr("No se pudo actualizar: {error}. La app sigue como estaba.", error=tr(msg)))
        self.go.setText(tr("Reintentar"))
        self.go.setEnabled(True)
        self.no.setEnabled(True)
        self.no.setText(tr("Cerrar"))

    def reject(self) -> None:
        if self._timer.isActive():                                           # instalando: ya no se puede parar
            return
        self._stop = True
        super().reject()
