"""Enlace mixreplay:// de la web: abre la app o trae delante la que ya está abierta."""

from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
try:
    from PySide6.QtWidgets import QApplication, QWidget
except ImportError:
    pytest.skip("PySide6 no disponible", allow_module_level=True)

from rkbx_practice.ui import single  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]


def test_only_our_link():
    assert single.is_link(["mixreplay://grabar"]) and single.is_link(["MixReplay:"])
    assert not single.is_link([]) and not single.is_link(["ui"])


def test_second_launch_raises_the_open_window(monkeypatch):
    name = f"mixreplay-test-{os.getpid()}"
    monkeypatch.setattr(single, "_name", lambda: name)
    code = f"import sys; from rkbx_practice.ui import single; single._name = lambda: {name!r}; sys.exit(0 if single.raise_running() else 3)"
    env = os.environ | {"PYTHONPATH": str(ROOT / "src")}

    def launch():
        return subprocess.Popen([sys.executable, "-c", code], env=env)
    assert launch().wait(30) == 3                       # no hay ninguna abierta
    app = QApplication.instance() or QApplication([])
    win = QWidget()
    monkeypatch.setattr(app, "_main_window", win, raising=False)
    win.showMinimized()
    single.listen(app)
    try:
        for _ in range(2):                              # vale para más de una vez
            win.showMinimized()
            other, end = launch(), time.time() + 30
            while other.poll() is None and time.time() < end:
                app.processEvents()
                time.sleep(0.01)
            assert other.returncode == 0 and not win.isMinimized()
    finally:
        app._single_server.close()
        win.close()


def test_installer_registers_the_link():
    text = (ROOT / "packaging" / "installer.iss").read_text(encoding="utf-8-sig")
    assert r"Software\Classes\mixreplay\shell\open\command" in text and '"%1"' in text
    assert 'location.href = "mixreplay://' in (ROOT / "cloud/rkbx_cloud/web/sessions.html").read_text(encoding="utf-8")
