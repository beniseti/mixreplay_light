"""Lista de controles de Rekordbox: lectura por nombre, saltos con su origen y lo que se guarda."""

import json
import struct
import time
from dataclasses import replace
from datetime import datetime, timedelta

import pytest

from rkbx_practice.config import AppConfig, SessionConfig
from rkbx_practice.detection import JumpDetector
from rkbx_practice.events import BeatFxEvent, ButtonEvent, JumpEvent, PadFxEvent, TrackLoaded, TransitionEvent
from rkbx_practice.history.recorder import SessionRecorder, summarize
from rkbx_practice.library.camelot import parse_key
from rkbx_practice.library.memory_library import InMemoryLibrary
from rkbx_practice.library.models import Track
from rkbx_practice.live.enrich import SnapshotEnricher
from rkbx_practice.live.pipeline import LivePipeline
from rkbx_practice.memory import FakeMemory, OffsetTable
from rkbx_practice.memory.controls import (Control, ControlReader, ControlsLayout, NamedDeckData, apply_controls,
                                           deck_controls, find_class_vtable)
from rkbx_practice.memory.deck_reader import DeckReader, ReadResult
from rkbx_practice.memory.offset_store import add_named_fields, find_controls, find_table
from rkbx_practice.memory.rtti import class_of
from rkbx_practice.state import DeckControls, DeckState, LiveSnapshot, MixerState

LAYOUT = {"vtable": "0x2000", "class": "DeviceComponent@djplay", "deck": "0x8", "name": "0x10",
          "light": "0x94", "value": "0x98", "number": "0x9C", "updated": "0xB0"}
VT = 0x2000


class Heap:
    """Rekordbox simulado: un módulo con la información de tipos y los objetos de los controles."""

    def __init__(self, vtable=VT):
        self.mem = mem = FakeMemory(module_size=0x10000)
        mem.map(mem.module_base, 0x10000)
        mem.map(0x5000000, 0x40000)
        mem.write(mem.module_base + 0x1010, b".?AVDeviceComponent@djplay@@\0")          # tipo en 0x1000
        mem.write(mem.module_base + 0x1800, struct.pack("<6I", 1, 0, 0, 0x1000, 0, 0x1800))
        mem.write_ptr(mem.module_base + vtable - 8, mem.module_base + 0x1800)
        self.vtable, self.at = vtable, 0x5000000
        self.objs = {}

    def add(self, name, deck, light=3, value=0, number=0, updated=1000):
        obj, text = self.at, self.at + 0xC0
        self.at += 0x100
        self.mem.write(text, name.encode() + b"\0")
        self.mem.write(obj + 8, struct.pack("<i", deck))
        self.mem.write_ptr(obj + 0x10, text)
        self.mem.write_ptr(obj, self.mem.module_base + self.vtable)
        self.objs.setdefault((name, deck), []).append(obj)
        self.set(obj, light, value, number, updated)
        return obj

    def set(self, obj, light=3, value=0, number=0, updated=1000):
        self.mem.write(obj + 0x94, struct.pack("<iBxxxi", light, value, number))
        self.mem.write(obj + 0xB0, struct.pack("<q", updated))

    def basics(self):
        for deck in (1, 2):
            self.add("@PlayStatus", deck, value=1)
            self.add("@TempoPercentage", deck, number=10430)
            self.add("Sync", deck, light=1)
            self.add("Master", deck, light=int(deck == 2))
        return self


def reader(heap, **changes):
    return ControlReader(heap.mem, ControlsLayout.from_dict(LAYOUT | changes), sync=True)


def read(r):
    r.read()                     # la primera lectura busca los objetos
    return r.read()


def test_controls_are_found_by_name():
    h = Heap().basics()
    h.add("@CurrentKeyValue", 1, value=18)
    h.add("@OriginalKeyValue", 1, value=16)
    h.add("GetLoopActive", 1, light=0)
    h.add("@LoopInTime", 1, number=1500)
    h.add("@LoopOutTime", 1, number=3000)
    h.add("SomethingElse", 1, value=9)
    c = deck_controls(read(reader(h)), 1)
    assert (c.status, c.tempo_pct, c.key_shift) == (1, 4.3, 1)
    assert (c.sync, c.master, c.loop, c.loop_in_s, c.loop_out_s) == (False, True, True, 1.5, 3.0)
    assert c.slip is None and c.phones is None           # no están: no se sabe


def test_sync_blinking_counts_as_on():
    h = Heap().basics()
    h.set(h.objs[("Sync", 1)][0], light=2)
    assert deck_controls(read(reader(h)), 1).sync is True


def test_the_object_in_use_wins_and_unused_ones_are_ignored():
    h = Heap().basics()
    h.add("Quantize", 1, light=1, updated=0)             # sin estrenar: basura
    h.add("Quantize", 1, light=0, updated=500)
    h.add("Quantize", 1, light=1, updated=400)
    h.add("Slip", 1, light=0, updated=0)
    c = deck_controls(read(reader(h)), 1)
    assert c.quantize is True and c.slip is None


def test_pad_counts_only_after_being_seen_dimmed():
    h = Heap().basics()
    pad = h.add("PAD2_BeatJump", 1, value=101)
    h.add("PAD15_BeatJump", 1, value=63)                 # visto en real: este nunca se atenúa
    r = reader(h)
    assert deck_controls(read(r), 1).jump_pad is None
    h.set(pad, value=37)
    assert deck_controls(r.read(), 1).jump_pad == 2


def test_vtable_of_another_version_is_found_by_class_name():
    h = Heap(vtable=0x3000).basics()
    assert find_class_vtable(h.mem, "DeviceComponent@djplay") == 0x3000
    r = reader(h)                                        # la tabla dice 0x2000
    assert deck_controls(read(r), 1).tempo_pct == 4.3 and r.vtable == 0x3000


def test_nothing_is_used_when_it_does_not_fit():
    assert read(reader(Heap())) == {}                    # hay clase, pero ningún control
    h = Heap().basics()
    assert read(reader(h, number="0x10")) == {}          # con la forma cambiada, el tempo sale imposible
    h = Heap().basics()
    h.mem.write(h.mem.module_base + 0x1010, b"X" * 8)
    assert read(reader(h)) == {}                         # la clase no existe en esta versión
    assert ControlsLayout.from_dict({"vtable": "0x1"}) is None


def test_reader_searches_again_when_objects_go_away():
    h = Heap().basics()
    r = reader(h)
    read(r)
    for objs in h.objs.values():
        h.mem.write_ptr(objs[0], 0)
    assert r.read() == {}
    r.mem._vtable_cache.instances.clear()
    h.basics()
    assert deck_controls(read(r), 2).status == 1


def res(*decks, mixer=MixerState()):
    return ReadResult(tuple(decks), mixer, [], 1)


def test_beat_fx_from_the_list_only_fills_what_is_missing():
    on, half = Control(0, 0, 0, 1), Control(0, 64, 0, 1)
    controls = {("FX1-1On", 0): on, ("FX1-1", 0): half, ("FX1Assign1", 0): on, ("FX1Assign2", 0): Control(1, 0, 0, 1)}
    out = apply_controls(res(DeckState(1), DeckState(2)), controls)
    assert out.mixer.beat_fx_on is True and out.mixer.beat_fx_level == pytest.approx(0.504)
    assert [d.beat_fx_on for d in out.decks] == [True, False]
    off = {**controls, ("FX1-1On", 0): Control(1, 0, 0, 1)}
    kept = apply_controls(res(DeckState(1), mixer=MixerState(beat_fx_level=0.2)), off)
    assert kept.decks[0].beat_fx_on is False and kept.mixer.beat_fx_level == 0.2
    assert apply_controls(kept, {}) is kept


@pytest.mark.parametrize("key,shift,sounds", [("Em", 1, "4A"), ("Em", -1, "2A"), ("C", 1, "3B"), ("8A", 0, "8A")])
def test_key_that_sounds(key, shift, sounds):
    assert str(parse_key(key).transposed(shift)) == sounds


# --- saltos ------------------------------------------------------------------
class Deck:
    """Un deck que suena a 120 BPM; `go` avanza y `jump` cambia la posición y los botones."""

    def __init__(self, fader=1.0):
        self.det = JumpDetector(AppConfig().detection, AppConfig().mixer)
        self.t, self.pos, self.c = 0.0, 10.0, DeckControls(status=1)
        self.fader, self.events = fader, []

    def go(self, seconds, **c):
        self.c = replace(self.c, **c)
        for _ in range(round(seconds / 0.02)):
            self.t += 0.02
            self.pos += 0.02
            self._send()
        return self

    def jump(self, to, **c):
        self.pos, self.c = to, replace(self.c, **c)
        self.t += 0.02
        self._send()
        return self

    def _send(self):
        d = DeckState(1, track_id="A", bpm=120.0, position_s=self.pos, fader=self.fader, playing=True, controls=self.c)
        self.events += self.det.update(LiveSnapshot(self.t, datetime(2026, 1, 1) + timedelta(seconds=self.t), (d,)))

    def kinds(self):
        return [(e.kind, e.pad, e.beats) for e in self.events + self.det.flush()]


def test_hot_cue_beat_jump_and_by_hand():
    d = Deck().go(1).jump(40.0, last_cue_s=40.0, last_cue_is_hot=True, near_hot_cue=3).go(1)
    assert d.kinds() == [("hot_cue", 3, pytest.approx(58, abs=0.1))]
    d = Deck().go(1).go(0.04, jump_pad=2)
    assert d.jump(d.pos + 2.0).go(1, jump_pad=None).kinds() == [("beat_jump", 2, 4.0)]
    d = Deck().go(1).jump(40.0).go(1)
    assert [k[0] for k in d.kinds()] == ["manual"]


def test_button_seen_after_the_jump():
    d = Deck().go(1).jump(40.0).go(0.06).go(1, last_cue_s=40.0, last_cue_is_hot=True, near_hot_cue=1)
    assert d.kinds()[0][:2] == ("hot_cue", 1)


def test_an_old_hot_cue_does_not_name_a_later_jump():
    d = Deck().go(1).jump(40.0, last_cue_s=40.0, last_cue_is_hot=True, near_hot_cue=1).go(2).jump(40.4).go(1)
    assert [k[0] for k in d.kinds()] == ["hot_cue", "manual"]


def test_loop_laps_are_not_jumps():
    d = Deck().go(1, loop=True, loop_in_s=10.0, loop_out_s=12.0)
    for _ in range(4):
        d.go(12.0 - d.pos - 0.02).jump(10.0)
    assert d.kinds() == []


def test_dragging_is_one_jump_and_a_stall_is_none():
    d = Deck().go(1)
    for i in range(5):
        d.jump(30.0 + i * 3).go(0.2)
    assert len(d.kinds()) == 1
    d = Deck().go(1)
    d.t += 0.5                                           # medio segundo sin avanzar y sigue donde estaba
    assert d.go(1).kinds() == []


def test_jumps_nobody_hears_or_without_buttons_are_not_kept():
    assert Deck(fader=0.0).go(1).jump(40.0).go(1).kinds() == []
    d = Deck()
    d.c = None
    for t, pos in ((0, 1.0), (0.02, 1.02), (0.04, 30.0), (1.0, 31.0)):
        d.t, d.pos = t, pos
        d._send()
    assert d.kinds() == []


# --- sesión ------------------------------------------------------------------
def library():
    t = [Track.build(id=i, title=f"T{i}", bpm=128, key=k, analysis_path=f"/pioneer/usbanlz/{i}/anlz0000.dat")
         for i, k in (("1", "8A"), ("2", "9A"))]
    return InMemoryLibrary(t, [], {})


def test_pipeline_gives_live_key_and_pad_fx():
    lib = library()
    enr, pipe, out = SnapshotEnricher(lib), LivePipeline(AppConfig()), []
    for i in range(200):
        c = DeckControls(status=1, key_shift=1, pad_fx=3 if 50 <= i < 100 else None)
        d = DeckState(1, track_id="1", bpm=128.0, position_s=i * 0.02, fader=1.0, controls=c)
        snap = enr.enrich(res(d), i * 0.02)
        out += pipe.process(snap)
    assert snap.decks[0].key_live == "3A"
    pads = [e for e in out if isinstance(e, PadFxEvent)]
    assert len(pads) == 1 and pads[0].pad == 3 and pads[0].duration_s == pytest.approx(1.0)


def record(tmp_path, controls):
    rec = SessionRecorder(tmp_path, library(), SessionConfig(), decks=2)
    rec.start("x")
    t0 = rec.mixer.started
    at = lambda s: t0 + timedelta(seconds=s)      # noqa: E731
    for i in range(0, 400):
        t = i * 0.1
        decks = tuple(DeckState(n, track_id=str(n), track_path=f"p{n}", bpm=128.0, position_s=t, fader=1.0,
                                playing=True, controls=controls(n, t)) for n in (1, 2))
        rec.sample(LiveSnapshot(t, at(t), decks))
    rec.handle([TrackLoaded(2, "2", "p2", at(1), 1.0),
                TransitionEvent(1, 2, "1", "2", 128.0, 128.0, at(20), at(30), 20.0, 30.0),
                JumpEvent(1, "1", "hot_cue", 3, 16.0, 1.0, 8.5, at(5), 5.0),
                PadFxEvent(1, "1", 2, at(6), at(7), 6.0, 7.0)])
    path = rec.stop()
    data = json.loads(path.read_text(encoding="utf-8"))
    return data, json.loads((tmp_path / data["mixer_file"]).read_text(encoding="utf-8"))


def test_session_keeps_the_key_that_sounded(tmp_path):
    # el entrante suena un semitono más alto casi toda la mezcla: 9A → 4A, que con 8A no va
    data, mix = record(tmp_path, lambda n, t: DeckControls(status=1, key_shift=int(n == 2 and t < 28),
                                                           sync=n == 2, phones=n == 2 and 10 <= t < 15))
    tr = data["transitions"][0]
    assert (tr["out"]["camelot_live"], tr["in"]["camelot"], tr["in"]["camelot_live"]) == ("8A", "9A", "4A")
    assert tr["compatibility"]["compatible"] is True and tr["compatibility"]["live"]["compatible"] is False
    assert tr["sync"] is True and tr["phones_s"] == pytest.approx(5.0, abs=0.2)
    assert data["jumps"][0]["kind"] == "hot_cue" and data["pad_fx"][0]["pad"] == 2
    assert "d2_shift" in mix["columns"] and all(len(s) == len(mix["columns"]) for s in mix["samples"])
    text = summarize(data)
    assert "8A→4A  NO compatible  con SYNC" in text and "hot cue 3  +16 beats" in text and "Pad FX: 1" in text


def test_without_buttons_everything_stays_as_before(tmp_path):
    data, mix = record(tmp_path, lambda n, t: None)
    tr = data["transitions"][0]
    assert "camelot_live" not in tr["in"] and "sync" not in tr and "phones_s" not in tr
    assert "live" not in tr["compatibility"]
    assert not any(c.endswith(("_shift", "_sync", "_phones")) for c in mix["columns"])
    assert all(len(s) == len(mix["columns"]) for s in mix["samples"])


# --- tablas --------------------------------------------------------------------
def test_block_of_the_nearest_version(tmp_path, monkeypatch):
    monkeypatch.setattr("rkbx_practice.memory.offset_store.search_dirs", lambda cfg: [tmp_path])
    for v, block in (("7.2.9", {"vtable": "0x1"}), ("7.3.0", {"vtable": "0x2"}), ("7.3.4", {"vtable": "0x3"})):
        (tmp_path / f"{v}.json").write_text(json.dumps({"version": v, "controls": block}))
    empty = OffsetTable("7.3.5")
    assert find_controls(None, empty, "7.3.5") == {"vtable": "0x3"}
    assert find_controls(None, empty, "7.1.0") == {"vtable": "0x1"}        # va por nombre: vale de otra serie
    own = OffsetTable.from_dict({"version": "7.3.5", "controls": {"vtable": "0x9"}})
    assert find_controls(None, own, "7.3.5") == {"vtable": "0x9"}


def test_published_table_has_a_valid_block():
    from rkbx_practice.memory.offset_store import find_controls as fc
    table = OffsetTable.from_dict(json.loads(open("data/offsets/7.3.0.json", encoding="utf-8").read()))
    assert ControlsLayout.from_dict(fc(None, table, "7.3.0")).number == 0x9C


# --- FX1 y FX2, y los botones ----------------------------------------------------
T0 = datetime(2026, 12, 28, 20, 0, 0)
ON, OFF = Control(0, 0, 0, 1), Control(1, 0, 0, 1)


def fx_controls(on=(), units=None, beats=5):
    """Como en Rekordbox 7.3.0: FX1 = Echo, Delay, Reverb en los decks 1 y 3; FX2 = Echo, Phaser, Enigma Jet en la salida."""
    out = {}
    for name, fx in zip(("FX1-1", "FX1-2", "FX1-3", "FX2-1", "FX2-2", "FX2-3"), (1, 0, 3, 1, 12, 18)):
        out[f"{name}On", 0] = ON if name in on else OFF
        out[name, 0] = Control(1, 62, 0, 1)
        out[f"@{name}Select", 0], out[f"@{name}Beat", 0] = Control(1, fx, 0, 1), Control(1, beats, 0, 1)
    for unit, where in (units or {1: (1, 3), 2: ("Master",)}).items():
        for n in (1, 2, 3, 4, "Master"):
            out[f"FX{unit}Assign{n}", 0] = ON if n in where else OFF
    return out


def test_the_six_effects_are_read():
    out = apply_controls(res(DeckState(1), DeckState(2), mixer=MixerState(beat_fx_type="Echo", beat_fx_level=0.9)),
                         fx_controls(on=("FX1-3", "FX2-2")))
    slots = {s.name: s for s in out.mixer.fx_slots}
    assert [s.fx for s in out.mixer.fx_slots] == ["Echo", "Delay", "Reverb", "Echo", "Phaser", "Enigma Jet"]
    assert [n for n, s in slots.items() if s.on] == ["FX1-3", "FX2-2"]
    assert slots["FX1-3"].decks == (1, 3) and slots["FX1-3"].beat == "1" and slots["FX2-2"].master
    # lo de siempre dice el que está encendido, no el primero
    assert out.mixer.beat_fx_type == "Reverb" and out.mixer.beat_fx_level == pytest.approx(0.488)
    assert [d.beat_fx_on for d in out.decks] == [True, False]


def play_fx(steps):
    pipe, out, t = LivePipeline(AppConfig()), [], 0.0
    for secs, controls in steps:
        for _ in range(int(secs / 0.02)):
            decks = [DeckState(n, track_id=str(n), track_path=f"p{n}", bpm=128.0, position_s=t, fader=1.0, playing=n < 3)
                     for n in (1, 2, 3)]
            r = apply_controls(res(*decks), controls)
            out += pipe.process(LiveSnapshot(t, T0 + timedelta(seconds=t), r.decks, r.mixer))
            t += 0.02
    return [e for e in out + pipe.flush() if isinstance(e, BeatFxEvent)]


def test_one_event_for_each_effect_that_is_on():
    evs = play_fx([(1, fx_controls()), (2, fx_controls(on=("FX1-2",))), (2, fx_controls(on=("FX1-2", "FX2-2"))),
                   (1, fx_controls())])
    got = sorted((e.slot, e.fx, e.channel, e.deck, round(e.duration_s)) for e in evs)
    assert got == [("FX1-2", "Delay", "1", 1, 4), ("FX2-2", "Phaser", "MASTER", None, 2)]      # el deck 3 no suena
    # encendido, pero en ningún canal: no se oye
    assert play_fx([(2, fx_controls(on=("FX1-1",), units={1: (), 2: (2,)}))]) == []


def press(steps):
    """steps: (segundos, {deck: controles}) → pulsaciones."""
    pipe, out, t = LivePipeline(AppConfig()), [], 0.0
    for secs, by_deck in steps:
        for _ in range(int(round(secs / 0.02))):
            decks = tuple(DeckState(n, track_id=str(n), bpm=128.0, position_s=t,
                                    fader=1.0, controls=c) for n, c in by_deck.items())
            out += pipe.process(LiveSnapshot(t, T0 + timedelta(seconds=t), decks))
            t += 0.02
    return [(e.deck, e.button, e.on, round(e.t)) for e in out + pipe.flush() if isinstance(e, ButtonEvent)]


def buttons(**kw):
    return DeckControls(**{**dict(status=1, sync=False, key_sync=False, master=False, master_tempo=False, slip=False,
                                  quantize=True, phones=False), **kw})


def test_buttons_count_when_pressed_not_while_on():
    a, b = buttons(master=True), buttons()
    assert press([(3, {1: a, 2: b})]) == []                      # QUANTIZE y MASTER ya estaban puestos
    got = press([(2, {1: a, 2: b}), (3, {1: a, 2: buttons(sync=True)}), (2, {1: buttons(), 2: buttons(sync=True, master=True)}),
                 (2, {1: buttons(quantize=False), 2: buttons(master=True)})])
    assert got == [(2, "sync", True, 2), (2, "master", True, 5), (1, "quantize", False, 7), (2, "sync", False, 7)]


def test_buttons_that_change_by_themselves_do_not_count():
    a, b = buttons(master=True), buttons()
    # al parar el deck master, Rekordbox pasa el MASTER al otro
    assert press([(2, {1: a, 2: b}), (0.1, {1: buttons(status=2, master=True), 2: b}),
                  (2, {1: buttons(status=2), 2: buttons(master=True)})]) == []
    # al vaciar un deck o cargar otro tema, los botones se colocan solos
    empty = buttons(status=0, quantize=False)
    assert press([(2, {1: a, 2: b}), (1, {1: a, 2: empty}), (2, {1: a, 2: buttons(sync=True, slip=True)})]) == []
    # sin controladora no se sabe cómo están; al conectarla no se ha pulsado nada
    assert press([(2, {1: DeckControls(status=1)}), (2, {1: buttons(phones=True)})]) == []


def test_session_keeps_effects_and_buttons(tmp_path):
    rec = SessionRecorder(tmp_path, library(), SessionConfig(), decks=2)
    rec.start("x")
    t0 = rec.mixer.started
    at = lambda s: t0 + timedelta(seconds=s)      # noqa: E731
    for i in range(100):
        r = apply_controls(res(*(DeckState(n, track_id=str(n), track_path=f"p{n}", fader=1.0) for n in (1, 2))),
                           fx_controls(on=("FX2-2",) if i > 50 else ()))
        rec.sample(LiveSnapshot(i * 0.1, at(i * 0.1), r.decks, r.mixer))
    rec.handle([BeatFxEvent("Phaser", ("4",), "MASTER", None, None, 0.5, at(5), at(9), 5.0, 9.0, slot="FX2-2"),
                ButtonEvent(1, "1", "slip", True, at(3), 3.0)])
    data = json.loads(rec.stop().read_text(encoding="utf-8"))
    mix = json.loads((tmp_path / data["mixer_file"]).read_text(encoding="utf-8"))
    assert data["beat_fx"][0]["slot"] == "FX2-2" and data["buttons"][0]["button"] == "slip" and data["buttons"][0]["on"]
    assert [c for c in mix["columns"] if c.startswith("FX")] == ["FX2-2_level"]                  # solo los usados
    assert all(len(s) == len(mix["columns"]) for s in mix["samples"])
    row = mix["samples"][-1]
    assert row[mix["columns"].index("FX2-2_level")] == pytest.approx(0.488) and row[mix["columns"].index("fx_on")] == 1
    text = summarize(data)
    assert "FX2-2  Phaser" in text and "deck 1  SLIP  encendido" in text


# --- que valga para otras versiones: clases por su nombre, y BPM y posición de la lista ----------
EQ = {"vtable": "0x2000", "class": {"name": "EqControlComp", "base": "0x200"},
      "vtable_match": {"at": "0x68", "value": 0}, "chain": ["0x80"], "type": "f64", "map": [0.0, 1.0]}


def eq_memory(vtable, base=0x200, name=b"EqControlComp"):
    """Módulo con una clase de dos vtables (la heredada en 0 y la suya en ``base``) y un objeto EQ del deck 1."""
    mem = FakeMemory(module_size=0x10000)
    mem.vtable_scan_sync = True
    mem.map(mem.module_base, 0x10000)
    mem.map(0x5000000, 0x1000)
    mem.write(mem.module_base + 0x1010, b".?AV" + name + b"@@\0")
    for col, at, vt in ((0x1800, 0, 0x4000), (0x1900, base, vtable)):
        mem.write(mem.module_base + col, struct.pack("<6I", 1, at, 0, 0x1000, 0, col))
        mem.write_ptr(mem.module_base + vt - 8, mem.module_base + col)
    mem.write_ptr(0x5000000, mem.module_base + vtable)
    mem.write_f64(0x5000080, 0.75)
    return mem


def eq_of(mem):
    table = OffsetTable.from_dict({"version": "7.3.0", "decks": {"1": {"eq_low": EQ}}})
    return DeckReader(mem, table, decks=1).read().decks[0].eq_low


def test_eq_is_found_by_its_class_in_another_version():
    assert eq_of(eq_memory(0x2000)) == 0.75              # la versión de la tabla
    assert eq_of(eq_memory(0x3000)) == 0.75              # otra: la vtable está en otra dirección
    assert eq_of(eq_memory(0x3000, base=0x210)) == 0.75  # y la clase ha crecido
    assert class_of(eq_memory(0x3000), 0x3000) == ("EqControlComp", 0x200)


def test_a_class_that_is_gone_reads_nothing():
    assert eq_of(eq_memory(0x3000, name=b"Other")) is None


def named(deck=1, bpm=12800, ms=30000, status=1):
    return {("@PlayStatus", deck): Control(None, status, 0, 1), ("@BPM", deck): Control(None, 0, bpm, 1),
            ("@CurrentTime", deck): Control(None, 0, ms, 1)}


def test_list_gives_bpm_and_position_when_the_table_does_not():
    r = ReadResult((DeckState(1),), MixerState(), ["deck1.bpm: puntero", "deck1.fader: puntero"], 1,
                   ("deck1.position", "deck2.bpm"))
    out = NamedDeckData().apply(r, named())
    assert (out.decks[0].bpm, out.decks[0].position_s) == (128.0, 30.0)
    assert out.errors == ["deck1.fader: puntero"] and out.disabled == ("deck2.bpm",)


def test_empty_deck_or_missing_list_changes_nothing():
    r = res(DeckState(1, bpm=None, position_s=5.0))
    assert NamedDeckData().apply(r, {}) is r
    assert NamedDeckData().apply(r, named(status=0)).decks[0].position_s == 5.0


def test_table_is_used_while_it_agrees_and_the_list_when_it_does_not():
    n = NamedDeckData()
    good = res(DeckState(1, bpm=128.004, position_s=30.0126))
    bad = res(DeckState(1, bpm=99.0, position_s=812.0))
    assert n.apply(good, named()).decks[0].position_s == 30.0126
    outs = [n.apply(bad, named()).decks[0] for _ in range(12)]
    assert outs[0].position_s == 812.0                   # un salto suelto no cuenta
    assert (outs[-1].bpm, outs[-1].position_s) == (128.0, 30.0)
    assert n.apply(good, named()).decks[0].bpm == 128.004
    # tabla de otra versión: no se le da ese margen
    assert NamedDeckData(trust_table=False).apply(bad, named()).decks[0].position_s == 30.0


def test_calibrating_only_part_keeps_what_is_found_by_class(tmp_path, monkeypatch):
    monkeypatch.setattr("rkbx_practice.memory.offset_store.search_dirs", lambda cfg: [tmp_path])
    bpm = {"chain": ["0x10"], "type": "f32"}
    (tmp_path / "7.3.0.json").write_text(json.dumps({"version": "7.3.0", "decks": {"1": {"eq_low": EQ, "bpm": bpm}}}))
    own = OffsetTable.from_dict({"version": "7.3.1", "decks": {"1": {"fader": {"chain": ["0x20"], "type": "f64"}}}})
    full = add_named_fields(None, own, "7.3.1")
    assert sorted(full.deck_fields(1)) == ["eq_low", "fader"]          # las cadenas de otra versión, no
    assert sorted(own.deck_fields(1)) == ["fader"]
    other_series = add_named_fields(None, own, "7.4.0").deck_fields(1)
    assert other_series.keys() == {"eq_low", "fader"}                  # lo que va por nombre, también a otra serie


# --- versión de otra serie sin tabla: solo por nombre --------------------------------------------
@pytest.fixture
def series(tmp_path, monkeypatch):
    """7.3.0 con el tema, el fader y el EQ por clase; 7.2.9, solo con direcciones."""
    monkeypatch.setattr("rkbx_practice.memory.offset_store.search_dirs", lambda cfg: [tmp_path])
    klass = lambda: {"vtable": "0x2000", "class": {"name": "EqControlComp", "base": "0x200"},      # noqa: E731
                     "chain": ["0x80"], "type": "f64"}
    deck = {"track_path": dict(chain=["0x10"], type="utf8", by_class=klass()), "eq_low": EQ,
            "fader": dict(chain=["0x20"], type="f64", by_class=klass()), "bpm": {"chain": ["0x30"], "type": "f32"}}
    (tmp_path / "7.3.0.json").write_text(json.dumps({"version": "7.3.0", "decks": {"1": deck, "2": deck}}))
    plain = {"fader": {"chain": ["0x40"], "type": "f64"}, "track_path": {"chain": ["0x50"], "type": "utf8"}}
    (tmp_path / "7.2.9.json").write_text(json.dumps({"version": "7.2.9", "decks": {"1": plain, "2": plain}}))
    cfg = AppConfig()
    cfg.rekordbox.download_offsets = cfg.rekordbox.use_signatures = False
    return cfg


def test_other_series_is_read_only_by_name(series):
    for version in ("7.2.0", "7.5.0"):                   # con una de su serie que solo tiene direcciones, y sin ninguna
        found = find_table(series, version, mem=eq_memory(0x3000))
        assert found.source == "nearby" and found.from_version == "7.3.0"
        fields = found.table.deck_fields(1)
        assert sorted(fields) == ["eq_low", "fader", "track_path"]     # el BPM va por dirección: no se usa
        assert all(f.vtable == 0x3000 for f in fields.values())        # la de esta versión
    series.rekordbox.use_nearby_versions = False
    assert find_table(series, "7.5.0", mem=eq_memory(0x3000)) is None


def test_without_those_names_it_stays_as_before(series):
    gone = eq_memory(0x3000, name=b"Other")
    assert find_table(series, "6.8.0", mem=gone) is None               # modo limitado
    assert find_table(series, "7.2.0", mem=gone).from_version == "7.2.9"


def test_published_mixer_fields_carry_their_class():
    table = OffsetTable.from_dict(json.loads(open("data/offsets/7.3.0.json", encoding="utf-8").read()))
    for deck in (1, 2, 3, 4):
        assert all(table.deck_fields(deck)[f].class_name for f in ("eq_low", "eq_mid", "eq_high", "gain", "color_fx"))


def test_other_versions_use_the_way_by_class_and_this_one_its_chain():
    chain = {"chain": ["0x7000"], "type": "f64", "map": [0.0, 1.0], "by_class": EQ}
    table = OffsetTable.from_dict({"version": "7.3.0", "decks": {"1": {"eq_low": chain, "bpm": {"chain": ["0x10"], "type": "f32"}}}})
    mem = eq_memory(0x3000)
    mem.write_f64(mem.module_base + 0x7000, 0.25)
    assert DeckReader(mem, table, decks=1).read().decks[0].eq_low == 0.25
    other = table.by_class()
    assert set(other.deck_fields(1)) == {"eq_low", "bpm"}
    assert DeckReader(eq_memory(0x3000), other, decks=1).read().decks[0].eq_low == 0.75


def test_connecting_to_another_version_waits_for_the_objects():
    """Si el tema apareciera segundos después de conectar, contaría como recién cargado."""
    mem = eq_memory(0x3000)
    mem.vtable_scan_sync = False                         # como en la app: buscar en otro hilo
    reader = DeckReader(mem, OffsetTable.from_dict({"version": "7.3.0", "decks": {"1": {"eq_low": EQ}}}), decks=1)
    reader.wait_objects(10)
    assert reader.read().decks[0].eq_low == 0.75
    gone = eq_memory(0x3000, name=b"Other")
    gone.vtable_scan_sync = False
    t0 = time.monotonic()
    DeckReader(gone, OffsetTable.from_dict({"version": "7.3.0", "decks": {"1": {"eq_low": EQ}}}), decks=1).wait_objects(10)
    assert time.monotonic() - t0 < 5                     # la clase no está: no se espera de más


def test_published_table_reads_everything_by_name_in_another_version():
    table = OffsetTable.from_dict(json.loads(open("data/offsets/7.3.0.json", encoding="utf-8").read())).by_class()
    for deck in (1, 2, 3, 4):
        for f in ("track_path", "fader", "eq_low", "eq_mid", "eq_high", "gain", "color_fx"):
            assert table.deck_fields(deck)[f].class_name, (deck, f)
        assert table.deck_fields(deck)["fader"].vtable_match == (0x30, deck - 1)
        assert table.deck_fields(deck)["track_path"].chain == (8 * deck, 0x3F0)
    assert table.globals["crossfader"].class_name
