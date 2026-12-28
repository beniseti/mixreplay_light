"""Grabar solo el sonido del programa de DJ (pedido del usuario: «si suena una notificación se cuela»)."""

import sys
import time
from types import SimpleNamespace

import numpy as np
import pytest

from rkbx_practice.audio import capture, process_capture, program_helper
from rkbx_practice.audio.process_capture import ProcessCaptureError, ProgramSource
from rkbx_practice.audio.recorder import AudioRecorder
from rkbx_practice.config import AudioConfig

RATE = 1000


class Clock:
    t = 100.0

    def __call__(self):
        return self.t

    def sleep(self, s):
        self.t += s


class FakeStream:
    """Cada `packets` entrega 10 ms: el máster a 0,5 y los auriculares (canales 3-4) a 0,9."""

    def __init__(self, pid, clock, quiet=False):
        self.pid, self.clock, self.quiet, self.open, self.fail = pid, clock, quiet, True, False

    def alive(self):
        return self.open

    def packets(self, wait_s):
        if self.fail:
            raise ProcessCaptureError("se cortó")
        if self.quiet:
            self.clock.t += wait_s
            return []
        self.clock.t += 0.01
        return [np.tile(np.float32([.5, .5, .9, .9]), (10, 1))]

    def close(self):
        self.open = False


def _source(pids, **kw):
    clock, streams = Clock(), []

    def opener(pid, rate):
        streams.append(FakeStream(pid, clock, **kw))
        return streams[-1]
    return ProgramSource("Rekordbox", ("rekordbox.exe",), RATE, opener=opener, finder=lambda _n: pids[0],
                         clock=clock, sleep=clock.sleep), clock, streams


def test_only_the_master_channels_are_kept():
    src, _, _ = _source([7])
    data = src.read(105)
    assert data.shape == (105, 2) and set(np.unique(data)) == {np.float32(.5)}
    assert len(src.read(100)) == 100


def test_silence_keeps_the_time_while_the_program_is_quiet():
    src, clock, _ = _source([7], quiet=True)
    t = clock.t
    n = sum(len(src.read(100)) for _ in range(50))
    assert n == 5000 and clock.t - t == pytest.approx(5, abs=.4) and not src.read(100).any()


def test_it_waits_for_the_program_and_follows_it_if_it_is_reopened():
    pids = [None]
    src, clock, streams = _source(pids)
    t = clock.t
    assert not np.concatenate([src.read(100) for _ in range(20)]).any() and clock.t - t == pytest.approx(2, abs=.1)
    pids[0] = 7
    assert np.concatenate([src.read(100) for _ in range(20)])[-100:].all()
    streams[-1].open, pids[0] = False, 8                         # se cierra y se vuelve a abrir
    assert np.concatenate([src.read(100) for _ in range(20)])[-100:].all() and streams[-1].pid == 8
    streams[-1].fail = True                                       # la captura se corta: se abre otra
    assert np.concatenate([src.read(100) for _ in range(20)])[-100:].all() and len(streams) == 3


def test_what_is_recorded_depends_on_the_settings(monkeypatch):
    made = []
    monkeypatch.setattr(process_capture, "supported", lambda: True)
    monkeypatch.setattr(program_helper, "HelperSource", lambda name, processes, rate: made.append((name, processes)) or "programa")
    monkeypatch.setattr(capture, "SoundcardSource", lambda *a: "salida")
    program = ("Rekordbox", ("rekordbox.exe",))
    assert capture.open_source(AudioConfig(), program) == ("programa", "program") and made == [program]
    assert capture.open_source(AudioConfig(only_program=False), program) == ("salida", "output")
    assert capture.open_source(AudioConfig(loopback=False), program) == ("salida", "input")
    assert capture.open_source(AudioConfig(), None) == ("salida", "output")            # la simulación
    monkeypatch.setattr(process_capture, "supported", lambda: False)                    # Windows antiguo
    assert capture.open_source(AudioConfig(), program) == ("salida", "output")


def test_the_window_is_told_when_everything_is_recorded(monkeypatch):
    def fails(*_a):
        raise program_helper.HelperError("no")
    monkeypatch.setattr(process_capture, "supported", lambda: True)
    monkeypatch.setattr(program_helper, "HelperSource", fails)
    monkeypatch.setattr(capture, "SoundcardSource", lambda *a: SimpleNamespace(name="Altavoces"))
    rec = AudioRecorder(AudioConfig(), program=("Rekordbox", ("rekordbox.exe",)))
    assert rec._open_source().name == "Altavoces" and rec.whole_output and rec.info()["source"] == "output"
    rec = AudioRecorder(AudioConfig(only_program=False), program=("Rekordbox", ("rekordbox.exe",)))
    rec._open_source()
    assert not rec.whole_output                                                          # lo ha pedido así


def test_a_hiccup_of_the_app_is_not_filled_twice(tmp_path):
    """La fuente ya va cuadrada con la hora: si la app se atasca, lo que falta está en la cola y llega después."""
    from test_audio_review import FakeClock, FakeSource, FakeWriter
    clock, writer = FakeClock(), FakeWriter()
    src = FakeSource(clock, stall_after=5, stall_s=2.0, blocks=20)
    src.keeps_time = True
    rec = AudioRecorder(AudioConfig(sample_rate=RATE, block_ms=100), source_factory=lambda: src,
                        writer_factory=lambda *a: writer, clock=clock)
    clock.stop_event = rec._stop
    rec.start(tmp_path / "s.flac")
    rec._thread.join(5)
    assert rec.padded_frames == 0 and writer.frames == 2100


def test_no_sound_from_the_program_while_a_deck_plays(tmp_path):
    from rkbx_practice.app import PracticeController
    ctl = PracticeController.__new__(PracticeController)
    ctl.audio = SimpleNamespace(error=None, started_wall=None, source_kind="program")
    deck = lambda **k: SimpleNamespace(decks=[SimpleNamespace(**{"playing": True, "fader": 1.0, **k})])
    assert ctl.no_sound_from_program(deck())
    assert not ctl.no_sound_from_program(deck(fader=0.0)) and not ctl.no_sound_from_program(deck(playing=False))
    ctl.audio.started_wall = 1.0
    assert not ctl.no_sound_from_program(deck())


@pytest.mark.skipif(not process_capture.supported(), reason="solo Windows 10 2004 o posterior")
def test_the_real_helper_delivers_sound_at_the_right_pace():
    """Contra Windows de verdad: abre la captura de un proceso (el de las pruebas, que no suena) y va con el reloj."""
    from pathlib import Path
    names = (Path(sys.executable).name,)
    src = program_helper.HelperSource("Pruebas", names, 44100)
    try:
        t = time.monotonic()
        time.sleep(0.7)                                     # más de lo que guarda Windows
        data = np.concatenate([src.read(4410) for _ in range(12)])
        assert data.shape == (52920, 2) and time.monotonic() - t == pytest.approx(1.2, abs=.4)
        src._proc.kill()                                    # se cae: se lanza otro y no se pierde la hora
        n, t0 = 0, src._t0
        while n < 44100:
            n += len(src.read(4410))
        assert (time.monotonic() - t0) * 44100 - src._frames < 44100 * .5
    finally:
        src.close()


def test_the_helper_says_why_it_failed():
    code = "import sys; sys.stdout.write('ERROR no se puede\\n')"
    with pytest.raises(program_helper.HelperError, match="no se puede"):
        program_helper.HelperSource("X", (), 44100, command=[sys.executable, "-c", code])
