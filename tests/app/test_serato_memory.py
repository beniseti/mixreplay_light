"""Serato DJ leído por el nombre de sus controles (dj/serato_memory.py), con un Serato simulado en memoria."""

import struct
from types import SimpleNamespace

import pytest

pytest.importorskip("numpy")

from rkbx_practice.config import AppConfig
from rkbx_practice.dj.serato import SeratoHistory, SeratoSource
from rkbx_practice.dj.serato_memory import (_DECK_FAST, _DECK_SLOW, SeratoControls, SeratoMemory, SeratoNotReadable,
                                            find_names, fx_slots)
from rkbx_practice.library.memory_library import InMemoryLibrary
from rkbx_practice.library.models import Track
from rkbx_practice.live.enrich import SnapshotEnricher
from rkbx_practice.live.pipeline import LivePipeline
from rkbx_practice.live.sources import SourceError
from rkbx_practice.memory import FakeMemory
from rkbx_practice.memory.process import ProcessNotFound
from rkbx_practice.state import FxSlot

KINDS = {"Int": 0x100, "Float": 0x200, "String": 0x300}
PAD_VT = 0x400
GLOBAL = ("quantize", "crossfader", "cue_point", "effect_select", "effect_level_1_slot_enable",
          "effect_level_1_slot_parameter_1", "effect_bank_channel_assign", "effect_bank_beats_multiplier_info",
          "channel_effects_select")


class Serato:
    """El diccionario de nombres, los registros de los controles y sus mensajes, como en Serato DJ Pro 5.2."""

    def __init__(self, decks=4):
        self.mem = mem = FakeMemory(module_size=0x4000)
        mem.map(mem.module_base, 0x4000)
        mem.map(0x5000000, 0x80000)
        self.at, self.values = 0x5000000, {}
        for i, (vt, cls) in enumerate([*((v, f"UserIO_{k}MessageData@data@message@serato") for k, v in KINDS.items()),
                                       (PAD_VT, "DualControlledController")]):
            td, col = 0x1000 + 0x100 * i, 0x2000 + 0x40 * i
            mem.write(mem.module_base + td + 16, b".?AV" + cls.encode() + b"@@\0")
            mem.write(mem.module_base + col, struct.pack("<6I", 1, 0, 0, td, 0, col))
            mem.write_ptr(mem.module_base + vt - 8, mem.module_base + col)
        names = [*_DECK_FAST, *_DECK_SLOW, *GLOBAL]
        self.ids = {n: 100 + 7 * i for i, n in enumerate(names)}
        nodes = [self.alloc(0x40) for _ in range(len(names) + 1)]            # el último, el centinela, sin nombre
        for i, node in enumerate(nodes):
            mem.write_ptr(node, nodes[(i + 1) % len(nodes)])
            if i < len(names):
                self.string(node + 16, names[i])
                mem.write(node + 0x30, struct.pack("<i", self.ids[names[i]]))
        for d in range(decks):
            for n, v in {"song_loaded": 0, "is_play": 0, "playhead_position": 0.0, "bpm": 0.0, "pitch": 0.0, "upfader": 1.0,
                         "deck_eq_level_hi": .5, "deck_eq_level_mid": .5, "deck_eq_level_lo": .5}.items():
                self.set(n, d, v)
        self.pad = self.alloc(0x200)
        mem.write_ptr(self.pad, mem.module_base + PAD_VT)
        for d in range(decks):
            self.pads(d)

    def alloc(self, size):
        self.at, out = self.at + size, self.at
        return out

    def string(self, addr, text):
        raw = text.encode()
        where = addr if len(raw) < 16 else self.alloc(0x40)
        if where != addr:
            self.mem.write_ptr(addr, where)
        self.mem.write(where, raw + b"\0" * (16 - len(raw)))
        self.mem.write(addr + 16, struct.pack("<QQ", len(raw), max(15, len(raw))))

    def pads(self, deck, fader=1.0, trim=.5, hi=.5, mid=.5, low=.5, color=.5):
        for off, v in zip((0, 8, 0x10, 0x18, 0x20, 0x28), (fader, trim, hi, mid, low, color)):
            self.mem.write_f32(self.pad + 0x54 + 0x34 * deck + off, v)

    def set(self, name, a, value, group=0, slot=0):
        """Llega un mensaje nuevo de ese control (cada uno en su sitio, como en Serato)."""
        msg = self.alloc(0x60)
        kind = {int: "Int", float: "Float", str: "String"}[type(value)]
        self.mem.write_ptr(msg, self.mem.module_base + KINDS[kind])
        self.mem.write(msg + 0xC, struct.pack("<4i", self.ids[name], a, group, slot))
        if kind == "String":
            self.string(msg + 0x38, value)
        else:
            self.mem.write(msg + 0x38, struct.pack("<i" if kind == "Int" else "<f", value))
        key = (name, a, group, slot)
        if key not in self.values:
            self.values[key] = rec = self.alloc(0x40)
            self.mem.write(rec + 0x10, struct.pack("<4iQ", self.ids[name], a, group, slot, 0x5000000))
        self.mem.write_ptr(self.values[key] + 0x30, msg)

    def play(self, deck, pos, bpm=128.0):
        for n, v in {"song_loaded": 1, "is_play": 1, "playhead_position": pos, "bpm": bpm}.items():
            self.set(n, deck, v)

    def source(self, clock, cfg=None, rows=()):
        proc = SimpleNamespace(access=self.mem, version="5.2.0", close=lambda: None)
        cfg = cfg or AppConfig()
        cfg.rekordbox.decks, cfg.dj.serato.history_poll_ms = 4, 0
        lib = InMemoryLibrary([Track.build(id="s:1", title="Uno", artist="A", bpm=128.0, key="8A", path="C:/m/a.mp3")], [], {})
        history = SeratoHistory("no.sqlite")
        history.loaded = lambda: dict(rows)
        memory = SeratoMemory(("Serato DJ Pro.exe",), 4, attach=lambda _n: proc, clock=clock)
        return SeratoSource(cfg, lib, history=history, clock=clock, memory=memory), lib


class Clock:
    t = 100.0

    def __call__(self):
        return self.t


def test_finds_controls_by_name_and_reads_the_last_value():
    s = Serato()
    s.play(1, 12.5)
    assert find_names(s.mem) == s.ids
    found = SeratoControls.discover(s.mem, 4)
    assert found.value(("playhead_position", 1, 0, 0)) == 12.5 and found.value(("is_play", 1, 0, 0)) == 1
    s.set("playhead_position", 1, 13.0)                                  # mensaje nuevo, en otra dirección
    assert found.value(("playhead_position", 1, 0, 0)) == 13.0
    assert found.value(("keylock", 1, 0, 0)) is None                       # nunca ha llegado: no se inventa
    # Si donde estaba el valor hay otra cosa, no se lee
    s.mem.write_ptr(s.values[("playhead_position", 1, 0, 0)] + 0x30, s.pad)
    assert found.value(("playhead_position", 1, 0, 0)) is None


def test_without_names_it_is_not_read():
    mem = FakeMemory(module_size=0x1000)
    mem.map(mem.module_base, 0x1000)
    mem.map(0x5000000, 0x1000)
    with pytest.raises(SeratoNotReadable):
        SeratoControls.discover(mem, 2)


def test_trim_and_filter_only_if_the_controller_object_agrees():
    s = Serato()
    s.pads(0, trim=.7, color=.9)
    assert SeratoControls.discover(s.mem, 4).pads(4)[1]["color_fx"] == pytest.approx(.9)
    s.pads(2, fader=.2)                                                  # dice otro fader que Serato: no es ese objeto
    assert SeratoControls.discover(s.mem, 4).pads(4) == {}


def test_source_gives_mixer_effects_and_buttons():
    s, clock = Serato(), Clock()
    s.play(1, 30.0)
    s.pads(1, trim=.6, color=.2)
    for name, v in {"pitch": .0323, "sync": 1, "keylock": 1, "slip_mode": 0, "pfl": 1, "absolute_key_shift": 2, "loop": 1,
                    "loop_start_point": 28125, "loop_end_point": 30000}.items():
        s.set(name, 1, v)
    s.set("quantize", 0, 1)
    s.set("cue_point", 1, 1, slot=2)
    for i, name in enumerate(("LPF", "Delay", "Reverb")):
        s.set("effect_select", 0, name, 4, i + 1)
        s.set("effect_level_1_slot_enable", 0, int(name == "Delay"), 4, i + 1)
        s.set("effect_level_1_slot_parameter_1", 0, .25 * (i + 1), 4, i + 1)
    s.set("effect_bank_channel_assign", 0, 1, 4, 0)
    s.set("effect_bank_channel_assign", 0, 1, 4, 2)
    s.set("effect_bank_beats_multiplier_info", 0, "1/2", 4)
    s.set("channel_effects_select", 0, 1, slot=1)
    src, lib = s.source(clock, rows={2: {"id": 1, "path": "C:/m/a.mp3"}})
    st = src.connect()
    assert st.version == "5.2.0" and {"position", "fader", "color_fx"} <= set(dict(st.deck_fields)[2])
    res = src.read()
    d1, d2 = res.decks[:2]
    assert d1.track_path is None and d1.controls.status == 0
    assert SnapshotEnricher(lib, .25).enrich(res, clock.t).decks[0].playing is False        # vacío: sus efectos no se oyen
    assert (d2.track_id, d2.position_s, d2.bpm, d2.playing) == ("s:1", 30.0, 128.0, True)
    assert d2.gain == pytest.approx(.6) and d2.color_fx == pytest.approx(.2) and d2.fader == 1.0
    c = d2.controls
    assert (c.tempo_pct, c.key_shift, c.sync, c.master_tempo, c.slip, c.phones, c.quantize) == (
        3.23, 2, True, True, False, True, True)
    assert (c.loop, c.loop_in_s, c.loop_out_s, c.hot_pad, c.jump_pad) == (True, 28.125, 30.0, 3, None)
    assert res.mixer.color_fx_type == "Dub Echo" and res.mixer.crossfader is None
    assert res.mixer.fx_slots[1] == FxSlot(1, 2, True, "Delay", "1/2", .5, (2,), True)
    assert len(res.mixer.fx_slots) == 3 and fx_slots({}) is None


def test_beat_jumps_are_told_apart_from_playing_and_hot_cues():
    s, clock = Serato(), Clock()
    s.play(0, 10.0, bpm=120.0)
    src, _ = s.source(clock)
    src.connect()

    def at(pos, after=.02):
        clock.t += after
        s.set("playhead_position", 0, pos)
        return src.read().decks[0].controls.jump_pad

    assert at(10.0) is None and at(10.02) is None
    assert at(12.04) == 0                                                 # 4 beats a 120 = 2 s
    assert at(12.04) is None and at(12.08) is None                        # sin refrescar, y sigue sonando
    assert at(8.10) == 0 and at(8.83) is None                             # 8 beats atrás; un salto que no es de beats


def test_events_from_serato_reach_the_session():
    """Lo que se pulsa en Serato acaba en los mismos eventos que con Rekordbox."""
    s, clock = Serato(), Clock()
    s.play(0, 10.0)
    s.set("slip_mode", 0, 0)
    s.set("effect_level_1_slot_enable", 0, 0, 4, 1)
    s.set("effect_select", 0, "Echo", 4, 1)
    s.set("effect_bank_channel_assign", 0, 1, 4, 1)
    src, lib = s.source(clock, rows={1: {"id": 1, "path": "C:/m/a.mp3"}})
    src.connect()
    enricher, pipe, events, pos = SnapshotEnricher(lib, .25), LivePipeline(AppConfig()), [], 10.0
    for i in range(200):
        clock.t += .02
        pos += .02
        if i == 70:
            s.set("slip_mode", 0, 1)
        if i in (90, 150):
            s.set("effect_level_1_slot_enable", 0, int(i == 90), 4, 1)
        s.set("playhead_position", 0, pos)
        events += pipe.process(enricher.enrich(src.read(), clock.t))
    kinds = {type(e).__name__: e for e in events}
    assert kinds["ButtonEvent"].button == "slip" and kinds["ButtonEvent"].on is True
    assert kinds["BeatFxEvent"].slot == "FX1-1" and kinds["BeatFxEvent"].fx == "Echo" and kinds["BeatFxEvent"].deck == 1


def test_serato_closed_and_opened_later():
    s, clock = Serato(), Clock()
    opened = []

    def attach(_name):
        if not opened:
            raise ProcessNotFound("cerrado")
        return SimpleNamespace(access=s.mem, version="5.2.0", close=lambda: None)
    memory = SeratoMemory(("Serato DJ Pro.exe",), 4, attach=attach, clock=clock)
    assert not memory.connect() and "abierto" in memory.message and memory.read() is None
    opened.append(1)
    memory._found = memory._discover()                                    # lo que hace el hilo al reintentar
    src, _ = s.source(clock)
    src._memory = memory
    src.scfg.controller_port = None
    with pytest.raises(SourceError):                                       # la app reconecta y ya los usa
        src.read()
    assert src.connect().version == "5.2.0" and src.read().decks[0].fader == 1.0


def test_serato_closing_never_falls_back_to_the_estimated_position():
    s, clock = Serato(), Clock()
    s.play(0, 30.0)
    src, _ = s.source(clock, rows={1: {"id": 1, "path": "C:/m/a.mp3"}})
    src.connect()
    assert src.read().decks[0].position_s == 30.0
    s.mem._regions.pop(0x5000000)                                          # Serato se cierra
    lost = src.read()
    assert lost.decks[0].position_s == 30.0 and lost.errors
    with pytest.raises(SourceError):
        for _ in range(40):
            src.read()
