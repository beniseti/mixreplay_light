"""«Comprobar mi equipo»: el tutorial tras instalar la app (setup_check.py)."""
from __future__ import annotations

import os
from datetime import datetime
from types import SimpleNamespace

import pytest

from rkbx_practice.state import ConnectionMode, ConnectionStatus, DeckState, LiveSnapshot

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6.QtWidgets")
from PySide6.QtWidgets import QApplication, QWidget  # noqa: E402

from rkbx_practice.config import AppConfig  # noqa: E402
from rkbx_practice.ui import setup_check as sc  # noqa: E402

ALL = ("bpm", "eq_high", "eq_low", "eq_mid", "fader", "position", "track_path")
FULL = ConnectionStatus(ConnectionMode.FULL, "7.3.0", deck_fields=((1, ALL), (2, ALL)))


class Gear:
    """Un DJ con dos decks: cada llamada es una lectura."""

    def __init__(self):
        self.t, self.d = 0.0, {n: {"fader": 0.5, "eq_low": 0.5} for n in (1, 2)}

    def snap(self, n=1, **kw):
        self.t += 0.1
        self.d[n].update(kw)
        return LiveSnapshot(self.t, datetime.now(), tuple(DeckState(k, **v) for k, v in self.d.items()))

    def play(self, n):
        for i in range(20):
            yield self.snap(n, track_path=f"/x/{n}", bpm=140.0, position_s=30 + i * .1)

    def sweep(self, n, field):
        for v in (.5, .2, 0.0, .5, 1.0):
            yield self.snap(n, **{field: v})


def test_steps_tick_when_the_gear_moves():
    c, g = sc.SetupCheck(), Gear()
    assert c.current() == "program"
    c.feed(ConnectionStatus(ConnectionMode.DISCONNECTED), None)
    assert c.current() == "program"
    c.feed(FULL, g.snap())
    assert c.current() == "play1"
    for step, moves in (("play1", g.play(1)), ("fader1", g.sweep(1, "fader")), ("play2", g.play(2)), ("fader2", g.sweep(2, "fader"))):
        assert c.current() == step
        for s in moves:
            c.feed(FULL, s)
    assert c.current() == "eq"
    for s in g.sweep(1, "eq_low"):
        c.feed(FULL, s)
    assert c.current() == "eq"                          # falta el del otro deck
    for s in g.sweep(2, "eq_low"):
        c.feed(FULL, s)
    assert c.current() is None


def test_a_jump_or_the_other_deck_does_not_count():
    c, g = sc.SetupCheck(), Gear()
    for pos in (10.0, 90.0, 20.0, 80.0):                # saltos: no es reproducir
        c.feed(FULL, g.snap(1, track_path="/x", bpm=140.0, position_s=pos))
    assert c.current() == "play1"
    for s in g.sweep(2, "fader"):
        c.feed(FULL, s)
    assert not c.done("fader1") and c.done("fader2")


def test_version_step():
    c = sc.SetupCheck()
    c.feed(ConnectionStatus(ConnectionMode.LIMITED, "7.9.0"), None)
    assert c.current() == "version"
    no_pos = tuple(f for f in ALL if f != "position")
    c.feed(ConnectionStatus(ConnectionMode.FULL, None, software="Serato DJ", deck_fields=((1, no_pos), (2, no_pos))), None)
    assert c.current() == "version"
    # Sin EQ también sirve: solo desempatan
    c.feed(ConnectionStatus(ConnectionMode.FULL, "1", deck_fields=((1, ("position", "fader")), (2, ("position", "fader")))), None)
    assert c.done("version") and c.done("eq") and c.current() == "play1"
    # Un programa que no declara sus datos: lo que diga su ficha
    c = sc.SetupCheck(SimpleNamespace(position=False, fader=True))
    c.feed(ConnectionStatus(ConnectionMode.FULL), None)
    assert c.current() == "version"


@pytest.fixture
def dialog(tmp_path, monkeypatch):
    app = QApplication.instance() or QApplication([])
    opened = []
    monkeypatch.setattr(sc.QDesktopServices, "openUrl", lambda u: opened.append(u.toString()))
    win = QWidget()
    win.cfg = AppConfig()
    win.cfg.source_path = tmp_path / "config.json"
    win.ctl, win.library = SimpleNamespace(backend=None), None
    win.status, win._last_snapshot, win.calibrated, now = None, None, [], [0.0]
    win.live_status = lambda: win.status
    win.show_calibrate = lambda: win.calibrated.append(1)
    dlg = sc.SetupCheckDialog(win, clock=lambda: now[0])
    dlg.timer.stop()
    yield win, dlg, opened, now
    dlg.timer.stop()
    del app


def test_dialog_walks_through_and_remembers(dialog, tmp_path):
    win, dlg, opened, now = dialog
    assert not dlg.ok_btn.isEnabled()
    win.status = ConnectionStatus(ConnectionMode.LIMITED, "7.9.0")
    dlg.tick()
    assert not dlg.fix_row.isHidden() and "7.9.0" in dlg.rows["version"][2].text()
    dlg.calibrate_btn.click()
    dlg.versions_btn.click()
    assert win.calibrated and opened[-1].endswith("/mixlight/#requisitos")
    win.status, g = FULL, Gear()
    dlg.tick()
    assert dlg.fix_row.isHidden() and "7.3.0" in dlg.rows["version"][1].text()
    now[0] += sc.HELP_AFTER_S + 1
    dlg.tick()
    assert "Algo no cuadra" in dlg.rows["play1"][2].text()
    for moves in (g.play(1), g.sweep(1, "fader"), g.play(2), g.sweep(2, "fader"), g.sweep(1, "eq_low"), g.sweep(2, "eq_low")):
        for s in moves:
            win._last_snapshot = s
            dlg.tick()
    assert dlg.ok_btn.isEnabled() and dlg.result.text()
    assert not dlg.grab().isNull()
    dlg.bad_btn.click()
    assert opened[-1].startswith("mailto:soporte@mixreplay.com") and "7.3.0" in opened[-1]
    dlg.ok_btn.click()
    assert win.cfg.ui.setup_check == "done" and "done" in (tmp_path / "config.local.json").read_text(encoding="utf-8")


def test_it_opens_by_itself_only_once_and_only_installed(dialog, monkeypatch):
    win, dlg, _opened, _now = dialog
    monkeypatch.setenv("RKBX_INSTALLED", "0")
    assert not sc.should_offer(win.cfg)
    monkeypatch.setenv("RKBX_INSTALLED", "1")
    assert sc.should_offer(win.cfg)
    dlg.reject()                                        # «Ahora no», Esc o la X
    assert win.cfg.ui.setup_check == "later" and not sc.should_offer(win.cfg)
