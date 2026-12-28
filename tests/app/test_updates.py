"""Actualización de la app instalada (updates.py y ui/update_dialog.py), con un servidor y un instalador de mentira."""
from __future__ import annotations

import hashlib
import io
import json
import os
from types import SimpleNamespace

import pytest

from rkbx_practice import updates
from rkbx_practice.config import AppConfig

DATA = b"MZ" + b"x" * 700_000
URL = "https://mixreplay.com"


def server(**kw):
    d = {"version": "9.0.0", "name": "MixReplay-Completo-Setup-9.0.0.exe", "size": len(DATA), "sha256": hashlib.sha256(DATA).hexdigest(),
         "url": f"{URL}/descargas/MixReplay-Completo-Setup-9.0.0.exe"} | kw
    calls = []

    def opener(req, timeout=None):
        calls.append(req.full_url)
        return io.BytesIO(json.dumps({"latest": d}).encode() if "/api/" in req.full_url else DATA)
    opener.calls = calls
    return opener


@pytest.fixture
def cfg(tmp_path, monkeypatch):
    monkeypatch.setenv("RKBX_DATA_DIR", str(tmp_path / "data"))
    c = AppConfig()
    c.cloud.url = URL
    return c


def test_check(cfg):
    assert updates.check(cfg, "0.1.0", server()).version == "9.0.0"
    assert updates.check(cfg, "9.0.0", server()) is None
    assert updates.check(cfg, "0.9.0", server(version="0.10.0")).version == "0.10.0"
    for bad in ({"url": "https://otro.com/MixReplay-Setup-9.0.0.exe"}, {"url": "http://mixreplay.com/x.exe"}, {"name": "..\\x.exe"}, {"sha256": "x"},
                {"size": 0}):
        with pytest.raises(updates.UpdateError):
            updates.check(cfg, "0.1.0", server(**bad))
    cfg.cloud.url = "http://mixreplay.com"
    assert updates.check(cfg, "0.1.0", server()) is None                      # nunca un programa sin https


def test_download(cfg):
    op = server()
    up = updates.check(cfg, "0.1.0", op)
    updates.folder().mkdir(parents=True)
    old, mine = updates.folder() / "MixReplay-Setup-0.1.0.exe", updates.folder() / "otra cosa.txt"
    old.write_bytes(b"MZ"), mine.write_bytes(b"")
    seen = []
    path = updates.download(up, seen.append, opener=op)
    assert path.read_bytes() == DATA and seen[-1] == 1 and not old.exists() and mine.exists()
    n = len(op.calls)
    assert updates.download(up, opener=op) == path and len(op.calls) == n      # ya estaba entero
    path.unlink()
    bad = updates.Update(up.version, up.url, up.name, up.size, "0" * 64)
    with pytest.raises(updates.UpdateError):
        updates.download(bad, opener=op)
    with pytest.raises(updates.UpdateError):
        updates.download(up, cancelled=lambda: True, opener=op)
    assert [f.name for f in updates.folder().iterdir()] == ["otra cosa.txt"]


def test_launch(cfg, monkeypatch):
    up = updates.check(cfg, "0.1.0", server())
    path = updates.download(up, opener=server())
    assert updates.install_scope() is None and not updates.can_update(cfg)     # desde el código no se actualiza
    with pytest.raises(updates.UpdateError):
        updates.launch(path, up, popen=None)
    monkeypatch.setattr(updates, "install_scope", lambda: "/ALLUSERS")
    ran = []
    _, ready = updates.launch(path, up, popen=lambda args, **kw: ran.append(args))
    assert ran[0][0] == str(path) and {"/SILENT", "/ALLUSERS", f"/UPDATE={ready}"} <= set(ran[0])
    path.write_bytes(b"MZ cambiado")                                           # nunca ejecutar otro archivo
    with pytest.raises(updates.UpdateError):
        updates.launch(path, up, popen=lambda *a, **k: ran.append(a))
    assert len(ran) == 1


def test_guids_match_the_installer():
    iss = (updates.paths.PROJECT_ROOT / "packaging/installer.iss").read_text(encoding="utf-8-sig")
    assert updates.GUID in iss and updates.GUIDS["mixlight"] in iss


def test_dialog(cfg, monkeypatch, tmp_path):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PySide6.QtWidgets")
    from PySide6.QtWidgets import QApplication, QWidget
    from rkbx_practice.ui.update_dialog import UpdateDialog
    app = QApplication.instance() or QApplication([])
    up = updates.check(cfg, "0.1.0", server())
    ready, proc = tmp_path / "ready", SimpleNamespace(poll=lambda: 1)
    monkeypatch.setattr(updates, "launch", lambda p, u: (proc, ready))
    win = QWidget()
    d = UpdateDialog(win, up)
    quits = []
    monkeypatch.setattr(d, "_quit", lambda: quits.append(1))
    d._downloaded(tmp_path / "x.exe")
    d._wait()                                                                  # sin permiso: sigue como estaba
    assert "sigue como estaba" in d.text.text() and d.go.isEnabled() and not quits
    proc.poll = lambda: None
    d._downloaded(tmp_path / "x.exe")
    d._wait()
    d.reject()
    assert not quits and not d._stop                                           # instalando no se cancela
    ready.write_text("ok")
    d._wait()
    app.processEvents()
    assert quits == [1]
    d.deleteLater(), win.deleteLater()


def test_notice_comes_first_and_nothing_covers_it(cfg, monkeypatch):
    """Visto por el usuario: el tutorial del equipo se abría encima del botón «Actualizar»."""
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PySide6.QtWidgets")
    import time

    from PySide6.QtWidgets import QApplication
    from rkbx_practice.ui.login_window import LoginWindow
    app = QApplication.instance() or QApplication([])
    up = updates.check(cfg, "0.1.0", server())
    monkeypatch.setattr(updates, "can_update", lambda c: True)
    monkeypatch.setattr(updates, "clean", lambda: None)

    def run(result):
        def check(_cfg):
            if isinstance(result, Exception):
                raise result
            return result
        app._rkbx_update = None
        monkeypatch.setattr(updates, "check", check)
        lw, opened = LoginWindow(cfg, check_first=False), []            # antes de entrar en la cuenta
        lw.updater.unless_found(lambda: opened.append(1))
        end = time.monotonic() + 1.5
        while time.monotonic() < end:
            app.processEvents()
            time.sleep(0.01)
        seen = (not lw.update_btn.isHidden(), bool(opened))
        lw._build()                                                     # cambio de idioma: el botón sigue
        assert (not lw.update_btn.isHidden()) == seen[0]
        lw.close(), lw.deleteLater()
        return seen
    try:
        assert run(up) == (True, False)
        assert run(None) == (False, True)
        assert run(OSError("sin red")) == (False, True)
    finally:
        app._rkbx_update = None
