"""Mixxx en vivo leyendo su memoria: contra un «Mixxx» simulado con sus controles por nombre."""

import struct

import pytest

from rkbx_practice.config import AppConfig
from rkbx_practice.dj.mixxx_memory import ControlMap, ControlsNotFound, MixxxMemorySource, eq_unit, fader_unit
from rkbx_practice.library.memory_library import InMemoryLibrary
from rkbx_practice.library.models import Track

MODULE, HEAP = 0x7FF600000000, 0x20000000
VTABLE = MODULE + 0x67D078


class FakeMixxx:
    """Memoria con objetos como ControlDoublePrivate: vtable, d_ptr, grupo y control (QString) y valor."""

    module_base, module_size = MODULE, 0x1000000

    def __init__(self, values: dict[tuple[str, str], float], value_offset: int = 0xB0):
        self.buf = bytearray(0x40000)
        self.off = value_offset
        self.values: dict[tuple[str, str], int] = {}
        self._next = 0x100
        for (group, item), v in values.items():
            strings = [self._string(group), self._string(item)]
            obj = self._alloc(0x140)
            struct.pack_into("<QQ", self.buf, obj, VTABLE, 0)
            for k, (ptr, n) in enumerate(strings):
                struct.pack_into("<QQq", self.buf, obj + 16 + 24 * k, 0, ptr, n)
            # El resto del objeto, con basura que no puede pasar por el valor
            for o in range(0x40, 0x140, 8):
                struct.pack_into("<d", self.buf, obj + o, -12345.0)
            self.values[(group, item)] = obj + value_offset
            self.set(group, item, v)

    def _alloc(self, n: int) -> int:
        at, self._next = self._next, (self._next + n + 15) & ~15
        return at

    def _string(self, s: str) -> tuple[int, int]:
        raw = s.encode("utf-16-le") + b"\0\0"
        at = self._alloc(len(raw))
        self.buf[at:at + len(raw)] = raw
        return HEAP + at, len(s)

    def set(self, group: str, item: str, v: float) -> None:
        struct.pack_into("<d", self.buf, self.values[(group, item)], v)

    def regions(self):
        return [(HEAP, len(self.buf))]

    def read_bytes(self, address: int, size: int) -> bytes:
        i = address - HEAP
        if not 0 <= i <= len(self.buf) - size:
            raise OSError("dirección no válida")
        return bytes(self.buf[i:i + size])


def _controls(loaded_deck: int = 1) -> dict[tuple[str, str], float]:
    out = {("[Master]", "crossfader"): 0.0}
    for n in (1, 2):
        g, on = f"[Channel{n}]", n == loaded_deck
        out.update({(g, "track_loaded"): float(on), (g, "play"): float(on),
                    (g, "playposition"): 0.25 if on else 0.0, (g, "duration"): 220.8 if on else 0.0,
                    (g, "bpm"): 150.0 if on else 0.0, (g, "file_bpm"): 150.0 if on else 0.0,
                    (g, "file_key"): 0.0, (g, "volume"): 1.0, (g, "pregain"): 1.0, (g, "loop_enabled"): 0.0,
                    (g, "loop_start_position"): -1.0, (g, "loop_end_position"): -1.0,
                    (g, "track_samplerate"): 44100.0 if on else 0.0})
        for k in (1, 2, 3):
            out[(f"[EqualizerRack1_{g}_Effect1]", f"parameter{k}")] = 1.0
        out[(f"[QuickEffectRack1_{g}]", "super1")] = 0.5
    return out


class FakeProc:
    version = "2.5.6.0"

    def __init__(self, access):
        self.access, self.alive = access, True

    def is_alive(self):
        return self.alive

    def close(self):
        self.alive = False


def _source(mem):
    lib = InMemoryLibrary([Track.build(id="95", title="Hey Baby", path="Z:/a.wav", duration_s=220.804)], [], {})
    cfg = AppConfig()
    cfg.rekordbox.decks = 2
    proc = FakeProc(mem)
    return MixxxMemorySource(cfg, lib, attach=lambda name: proc), proc


@pytest.mark.parametrize("offset", [0xB0, 0xC8])      # el de 2.5.6 y otro (versión distinta)
def test_reads_decks_by_control_name(offset):
    mem = FakeMixxx(_controls(), offset)
    mem.set("[Channel1]", "duration", 220.804)
    src, proc = _source(mem)
    status = src.connect()
    assert status.software == "Mixxx" and "position" in status.deck_fields[0][1]
    d1, d2 = src.read().decks
    assert (d1.track_id, d1.track_path, d1.playing) == ("95", "mixxx:95", True)
    assert d1.bpm == 150.0 and d1.position_s == pytest.approx(55.2, abs=0.01) and d1.fader == 1.0
    assert d2.track_id is None and d2.track_path is None
    proc.alive = False
    from rkbx_practice.live.sources import SourceError
    with pytest.raises(SourceError):
        src.read()


def test_a_knob_at_zero_is_zero_not_the_centre():
    """Con los graves quitados se leía 0,5 (centro) y no se veían los bass swaps."""
    mem = FakeMixxx(_controls())
    src, _ = _source(mem)
    src.connect()
    assert src.read().decks[0].eq_low == 0.5
    mem.set("[EqualizerRack1_[Channel1]_Effect1]", "parameter1", 0.0)
    mem.set("[QuickEffectRack1_[Channel1]]", "super1", 0.0)
    mem.set("[Channel1]", "pregain", 0.0)
    mem.set("[Channel1]", "volume", 0.0)
    d = src.read().decks[0]
    assert (d.eq_low, d.color_fx, d.gain, d.fader) == (0.0, 0.0, 0.0, 0.0) and d.eq_mid == 0.5


def test_units():
    assert (eq_unit(0.0), eq_unit(1.0), eq_unit(4.0), eq_unit(None)) == (0.0, 0.5, 1.0, None)
    assert (fader_unit(1.0), fader_unit(0.0), fader_unit(None)) == (1.0, 0.0, None)


def test_without_controls_it_says_so():
    from rkbx_practice.live.sources import SourceError
    mem = FakeMixxx({("[Master]", "crossfader"): 0.0})
    with pytest.raises(ControlsNotFound):
        ControlMap.discover(mem, 2)
    src, proc = _source(mem)
    with pytest.raises(SourceError):
        src.connect()
    assert not proc.alive
