"""Aviso y guía cuando la sesión se quedaría sin audio (la controladora en modo exclusivo)."""

from __future__ import annotations

import os
import sys
import threading
from types import SimpleNamespace

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
try:
    from PySide6.QtWidgets import QLabel
except ImportError:
    pytest.skip("PySide6 no disponible", allow_module_level=True)

from rkbx_practice.audio import output_mode as om  # noqa: E402
from rkbx_practice.audio.process_capture import ProcessCaptureError  # noqa: E402
from rkbx_practice.ui import audio_guide  # noqa: E402
from test_main_window import cfg, spin, window  # noqa: E402,F401  (fixtures)

REKORDBOX = ("rekordbox.exe",)


@pytest.mark.parametrize("outputs, expected", [
    ([({7}, True)], om.EXCLUSIVE),                          # solo la controladora, y para él solo
    ([({7}, True), ({7, 9}, False)], om.SHARED),            # con PC MASTER OUT
    ([({7}, False)], om.SHARED),
    ([({9}, True)], None),                                  # la tiene otro programa
    ([], None),                                             # ASIO: no sale en ninguna
])
def test_output_mode(outputs, expected):
    assert om.output_mode(REKORDBOX, outputs=lambda: outputs, family=lambda _p: {7, 8}) == expected


def test_output_mode_without_an_answer():
    def fails():
        raise ProcessCaptureError("no")
    assert om.output_mode(REKORDBOX, outputs=fails, family=lambda _p: {7}) is None
    assert om.output_mode(REKORDBOX, outputs=fails, family=lambda _p: set()) is None      # cerrado: ni pregunta


def test_children_of_the_program_count(monkeypatch):
    from rkbx_practice.dj import processes
    monkeypatch.setattr(processes, "_windows_processes",
                        lambda: [("rekordbox.exe", 7, 1), ("audio.exe", 8, 7), ("nieto.exe", 9, 8), ("otro.exe", 10, 1)])
    assert om._family(("Rekordbox.exe",)) == {7, 8, 9}


@pytest.mark.skipif(sys.platform != "win32", reason="solo Windows")
def test_windows_answers():
    """Contra Windows de verdad: recorre las salidas de este PC sin fallar (puede no haber ninguna sonando)."""
    assert all(isinstance(pids, set) and isinstance(exclusive, bool) for pids, exclusive in om._outputs())


@pytest.fixture
def recording(window, monkeypatch):  # noqa: F811
    """Graba con un audio de mentira; `start(modo)` dice cómo tiene Rekordbox la salida."""
    ctl = window.ctl
    audio = SimpleNamespace(error=None, started_wall=None, source_kind="program", level_db=None, device_name="Rekordbox",
                            whole_output=False, auto_stopped=False, limit_reached=False, remaining_s=None,
                            stop=lambda: {"file": None, "error": "no sonó nada"})

    def start(mode, error=None):
        audio.error = error
        monkeypatch.setattr(type(ctl), "output_mode", lambda _s: mode)
        begin = ctl.start_recording

        def started():
            begin()
            ctl.audio = audio
        monkeypatch.setattr(ctl, "start_recording", started)
        window.set_recording(True)
        for _ in range(40):
            spin(0.05)
            window._refresh()
            if window.audio_guide is not None:
                spin(0.4)                                   # que se ponga al día
                break
        return window.audio_guide
    yield start, audio
    if window.audio_guide is not None:
        window.audio_guide.close()
    ctl.audio = None
    if ctl.recorder.recording:
        ctl.recorder.discard()


def _texts(dlg):
    return " ".join(w.text() for w in dlg.findChildren(QLabel) if w.isVisible())


def test_the_warning_comes_up_before_any_track_plays(recording):
    start, audio = recording
    dlg = start(om.EXCLUSIVE)
    text = _texts(dlg)
    assert dlg.isVisible() and "no se guardará" in text and "PC MASTER OUT" in text
    assert "no se puede grabar" in dlg.state.text() and not dlg.test_btn.isVisible()
    audio.started_wall = 1.0                                # se activa PC MASTER OUT y suena un tema
    spin(0.5)
    assert "se está grabando con audio" in dlg.state.text() and not dlg.warning.isVisible()


@pytest.mark.parametrize("mode", [om.SHARED, None])
def test_no_warning_if_it_can_be_recorded_or_is_unknown(recording, mode):
    assert recording[0](mode) is None


def test_a_failed_recording_says_to_start_another(recording):
    dlg = recording[0](None, error="Error 0x8889000a")
    assert "0x8889000a" in dlg.warning.text() and "empieza otra" in dlg.state.text()


def test_a_warning_closed_does_not_come_back_in_the_same_recording(recording, window):  # noqa: F811
    dlg = recording[0](om.EXCLUSIVE)
    dlg.close()
    window.practice._mute_since = 0.0                       # lleva rato sonando sin que llegue nada
    for _ in range(4):
        window._refresh()
        spin(0.05)
    assert window.audio_guide is dlg and not dlg.isVisible()


def test_the_guide_checks_the_sound_without_recording(window, monkeypatch):  # noqa: F811
    go, answer = threading.Event(), {"silent": True}

    def measured(_s, _seconds):
        go.wait(3)
        return dict(answer)
    monkeypatch.setattr(type(window.ctl), "output_mode", lambda _s: om.SHARED)
    monkeypatch.setattr(type(window.ctl), "test_audio", measured)
    window.show_audio_guide()
    dlg = window.audio_guide
    assert dlg.isVisible() and not dlg.warning.isVisible() and dlg.test_btn.isVisible()
    dlg.test()
    assert "Escuchando" in dlg.state.text() and not dlg.test_btn.isEnabled()
    go.set()
    spin(0.6)
    assert "No ha llegado nada" in dlg.state.text() and dlg.test_btn.isEnabled()
    answer["silent"] = False
    dlg.test()
    spin(0.6)
    assert dlg.state.text().startswith("✓")
    window.show_audio_guide()
    assert window.audio_guide is dlg                        # una sola
    window.close()
    assert not dlg.isVisible()                              # no deja la app abierta


def test_other_programs_get_their_own_steps():
    serato = " ".join(audio_guide.steps("serato", "Serato DJ"))
    assert "Serato DJ" in serato and "ASIO" in serato and "PC MASTER OUT" not in serato
