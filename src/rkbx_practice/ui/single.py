"""Abrir la app desde la web: enlace ``mixreplay://…`` (botón «Grabar una nueva sesión» de «Mis sesiones»).

El instalador registra el enlace en Windows y Windows lanza el programa con él. Si ya había una ventana abierta, se
trae delante en vez de abrir otra. Del enlace no se lee nada: cualquier web puede lanzarlo.
"""

from __future__ import annotations

import getpass
import logging

from PySide6.QtNetwork import QLocalServer, QLocalSocket

from ..branding import APP_ID

log = logging.getLogger(__name__)
SCHEME = "mixreplay:"


def is_link(args: list[str]) -> bool:
    return bool(args) and args[0].lower().startswith(SCHEME)


def _name() -> str:
    return f"{APP_ID}-window-{getpass.getuser()}"


def raise_running() -> bool:
    """Pide a la app ya abierta que se ponga delante. False = no hay ninguna."""
    try:
        import ctypes
        ctypes.windll.user32.AllowSetForegroundWindow(-1)       # si no, Windows solo la haría parpadear en la barra
    except (AttributeError, OSError):                           # fuera de Windows
        pass
    sock = QLocalSocket()
    sock.connectToServer(_name())
    if not sock.waitForConnected(500):
        return False
    sock.waitForDisconnected(1500)                              # la otra cierra cuando ya está delante
    return True


def _bring_forward(app) -> None:
    for name in ("_main_window", "_login_window"):
        win = getattr(app, name, None)
        if win is not None and win.isVisible():
            if win.isMinimized():
                win.showNormal()
            win.raise_()
            win.activateWindow()
            return


def listen(app) -> None:
    """La app abierta escucha a las que se lancen después desde la web."""
    server = QLocalServer(app)
    server.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)

    def connected() -> None:
        sock = server.nextPendingConnection()
        _bring_forward(app)
        sock.disconnectFromServer()
        sock.deleteLater()
    server.newConnection.connect(connected)
    if not server.listen(_name()):
        log.info("No se puede escuchar el enlace de la web: %s", server.errorString())
    app._single_server = server
