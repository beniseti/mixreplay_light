"""El comprobador sin instalar (ui/check_tool.py y packaging/check.spec)."""
from __future__ import annotations

import json
import os
from types import SimpleNamespace

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6.QtWidgets")
from PySide6.QtWidgets import QApplication  # noqa: E402

from rkbx_practice.config import AppConfig  # noqa: E402
from rkbx_practice.dj import Capabilities  # noqa: E402
from rkbx_practice.library.memory_library import InMemoryLibrary  # noqa: E402
from rkbx_practice.live import ScriptedSource  # noqa: E402
from rkbx_practice.state import ConnectionMode, ConnectionStatus, DeckState, MixerState  # noqa: E402
from rkbx_practice.ui import check_tool, i18n, setup_check  # noqa: E402

from test_setup_check import FULL, Gear  # noqa: E402


class Backend:
    capabilities = Capabilities()

    def __init__(self, name, broken=False):
        self.name, self.id, self.broken = name, name.lower(), broken

    def open_library(self, cfg):
        if self.broken:
            raise OSError("biblioteca cerrada")
        return InMemoryLibrary([], [], {})

    def make_source(self, cfg, library):
        return ScriptedSource([((DeckState(1, fader=.5), DeckState(2, fader=.5)), MixerState())])


@pytest.fixture
def live():
    checks = []

    def make(running):
        checks.append(check_tool.LiveCheck(AppConfig(), running=running))
        return checks[-1]
    yield make
    for c in checks:
        if c._poller is not None:
            c._poller.stop()


def test_it_waits_for_a_program_and_follows_the_open_one(live):
    a, b, found = Backend("Rekordbox", broken=True), Backend("Mixxx"), []
    c = live(lambda: found)
    c.look()
    assert c.ctl.backend is None and c.live_status() is None
    found[:] = [a]                          # aunque su biblioteca no se pueda abrir
    c.look()
    first = c._poller
    assert c.ctl.backend is a and first is not None and c.opening is None
    found[:] = [b, a]                       # sigue abierto: no se cambia
    c.look()
    assert c.ctl.backend is a and c._poller is first
    found[:] = [b]
    c.look()
    assert c.ctl.backend is b and c._poller is not first and not first._thread.is_alive()


@pytest.fixture
def window(monkeypatch):
    app = QApplication.instance() or QApplication([])
    opened = []
    monkeypatch.setattr(setup_check.QDesktopServices, "openUrl", lambda u: opened.append(u.toString()))
    win = SimpleNamespace(cfg=AppConfig(), ctl=SimpleNamespace(backend=None), library=None, opening=None,
                          status=None, _last_snapshot=None)
    win.live_status = lambda: win.status
    dlg = setup_check.SetupCheckDialog(win, standalone=True)
    dlg.timer.stop()
    yield win, dlg, opened
    dlg.timer.stop()
    del app


def test_window_without_the_app(window, tmp_path):
    win, dlg, opened = window
    assert "programa de DJ" in dlg.rows["program"][1].text()
    assert "Rekordbox" not in dlg.rows["version"][1].text()       # aún no se sabe cuál usa
    win.opening = "Rekordbox"
    dlg.tick()
    assert "Conectando con Rekordbox" in dlg.rows["program"][1].text()
    win.opening, win.ctl.backend = None, Backend("Rekordbox")
    win.status = ConnectionStatus(ConnectionMode.LIMITED, "7.9.0")
    dlg.tick()
    assert dlg.check.capabilities is Backend.capabilities
    assert "7.9.0" in dlg.rows["version"][2].text() and dlg.calibrate_btn.isHidden() and not dlg.versions_btn.isHidden()
    win.status, g = FULL, Gear()
    for moves in (g.play(1), g.sweep(1, "fader"), g.play(2), g.sweep(2, "fader"), g.sweep(1, "eq_low"), g.sweep(2, "eq_low")):
        for s in moves:
            win._last_snapshot = s
            dlg.tick()
    assert dlg.ok_btn.isEnabled()
    dlg.bad_btn.click()
    assert opened[-1].startswith("mailto:") and "7.3.0" in QApplication.clipboard().text()
    dlg.ok_btn.click()                          # dice el resultado y no se cierra ni guarda nada
    dlg.tick()
    assert "funciona con Mixlight" in dlg.result.text() and dlg.ok_btn.isHidden() and dlg.timer is not None


def test_autotest_and_nothing_left_behind(tmp_path, monkeypatch):
    monkeypatch.delenv("RKBX_DATA_DIR", raising=False)
    monkeypatch.setattr(check_tool.tempfile, "mkdtemp", lambda prefix: str((tmp_path / "datos").absolute()))
    (tmp_path / "datos").mkdir()
    monkeypatch.setattr("rkbx_practice.dj.detect_installed", lambda cfg: [Backend("Rekordbox")])
    monkeypatch.setattr("rkbx_practice.dj.midi.input_names", lambda: [])
    lang = i18n.language()
    try:
        code = check_tool.main(["--autotest", str(tmp_path / "r.json")])
    finally:
        i18n.set_language(lang)
    res = json.loads((tmp_path / "r.json").read_text(encoding="utf-8"))
    assert res["window"] is True and res["programs"] == 4
    if os.name == "nt":
        assert code == 0 and not res["errors"]
    assert not (tmp_path / "datos").exists() and "RKBX_DATA_DIR" not in os.environ
