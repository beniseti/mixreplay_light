"""Posición por memoria para programas de DJ que no la dan (Serato), tras calibrarla."""

from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

from rkbx_practice.config import AppConfig
from rkbx_practice.dj.memory_position import MemoryPosition, find_table
from rkbx_practice.memory import process as proc_mod
from rkbx_practice.memory.reader import FakeMemory

BASE = 0x140000000


def table(version: str) -> dict:
    return {"version": version, "module": "Serato DJ Pro.exe", "pointer_size": 8,
            "decks": {"1": {"position": {"chain": ["0x1000"], "type": "f64"}},
                      "2": {"position": {"chain": ["0x1008"], "type": "f64"}}}}


def fake_attach(mem, version="3.2.4"):
    def attach(name):
        if name.lower() != "serato dj pro.exe":
            raise proc_mod.ProcessNotFound(name)
        return SimpleNamespace(access=mem, version=version, close=lambda: None)
    return attach


def make_mem():
    mem = FakeMemory(module_base=BASE, module_size=0x10000)
    mem.map(BASE, 0x10000)
    return mem


def test_find_table_exact_and_same_series(tmp_path):
    (tmp_path / "3.2.4.json").write_text(json.dumps(table("3.2.4")))
    (tmp_path / "3.2.9.json").write_text(json.dumps(table("3.2.9")))
    assert find_table(tmp_path, "3.2.4.0")[1] == "3.2.4"
    assert find_table(tmp_path, "3.2.5")[1] == "3.2.4"          # la más cercana (empate: la anterior)
    assert find_table(tmp_path, "3.3.0") is None                 # nunca de otra serie
    assert find_table(tmp_path / "no", "3.2.4") is None


def test_memory_position_reads_each_deck(tmp_path):
    (tmp_path / "3.2.4.json").write_text(json.dumps(table("3.2.4")))
    mem = make_mem()
    mem.write_f64(BASE + 0x1000, 12.5)
    mem.write_f64(BASE + 0x1008, 3.25)
    mp = MemoryPosition("serato", ("Serato DJ.exe", "Serato DJ Pro.exe"), 2, tmp_path, attach=fake_attach(mem))
    assert mp.connect() and mp.active and mp.fields[1] == ("position",)
    assert mp.read() == {1: {"position": 12.5}, 2: {"position": 3.25}}
    # Sin tabla para la versión: no lee nada y dice cómo calibrar
    mp2 = MemoryPosition("serato", ("Serato DJ Pro.exe",), 2, tmp_path, attach=fake_attach(mem, "4.0.1"))
    assert not mp2.connect() and "dj calibrate --software serato" in mp2.message and mp2.read() == {}


def test_serato_uses_calibrated_position_and_unlocks_mixlight(tmp_path, monkeypatch):
    from rkbx_practice.dj import memory_position as mpmod
    from rkbx_practice.dj.serato import SeratoHistory, SeratoSource
    from rkbx_practice.library.memory_library import InMemoryLibrary
    from rkbx_practice.library.models import Track
    from rkbx_lights import requirements as req
    from tests.app.test_dj import FakeMidi, _serato4_history

    off = tmp_path / "offsets"
    off.mkdir()
    (off / "3.2.4.json").write_text(json.dumps(table("3.2.4")))
    mem = make_mem()
    monkeypatch.setattr(mpmod, "offsets_dir", lambda _sid: off)
    monkeypatch.setattr(proc_mod, "attach", fake_attach(mem))
    db = _serato4_history(tmp_path / "master.sqlite")
    db.execute("INSERT INTO history_entry (location_id, file_name, name, artist, bpm, session_id, deck) "
               "VALUES (1, 'Users/me/Music/a.mp3', 'Uno', 'A', 120, 1, '1')")
    db.commit()
    lib = InMemoryLibrary([Track.build(id="s:1", title="Uno", artist="A", bpm=120.0,
                                       path="C:/Users/me/Music/a.mp3")], [], {})
    cfg = AppConfig()
    cfg.dj.serato.history_poll_ms = 0

    class Clock:
        t = 100.0

        def __call__(self):
            return self.t
    clock = Clock()
    src = SeratoSource(cfg, lib, history=SeratoHistory(tmp_path / "master.sqlite"), midi_factory=FakeMidi, clock=clock)
    st = src.connect()
    assert "memoria" in st.message and "position" in dict(st.deck_fields)[1]
    assert req.check(st).state == req.OK                         # posición exacta + fader (MIDI)
    mem.write_f64(BASE + 0x1000, 61.0)
    d1 = src.read().decks[0]
    assert d1.position_s == 61.0
    clock.t += 0.1
    mem.write_f64(BASE + 0x1000, 61.1)
    assert src.read().decks[0].playing is True                   # la posición avanza → suena
    clock.t += 0.5
    assert src.read().decks[0].playing is False                  # quieta > 0,3 s → parado
    # Sin calibrar (o desactivado): estimada, y Mixlight en acceso limitado
    cfg.dj.serato.memory_position = False
    src2 = SeratoSource(cfg, lib, history=SeratoHistory(tmp_path / "master.sqlite"), midi_factory=FakeMidi, clock=clock)
    st2 = src2.connect()
    assert "estimada" in st2.message and req.check(st2).state == req.LIMITED


def test_serato_mixer_from_memory_when_midi_is_busy(tmp_path, monkeypatch):
    """Visto en real (Serato DJ Pro 5.2 + DDJ-FLX6, Windows 10): Serato tiene el puerto MIDI de la
    controladora y nadie más puede abrirlo. Fader y EQ calibrados en la memoria lo sustituyen."""
    from rkbx_practice.dj import memory_position as mpmod
    from rkbx_practice.dj.midi import MidiUnavailable
    from rkbx_practice.dj.serato import SeratoHistory, SeratoSource
    from rkbx_practice.library.memory_library import InMemoryLibrary
    from rkbx_lights import requirements as req
    from tests.app.test_dj import _serato4_history

    data = table("5.2.0")
    for d, base in (("1", 0x2000), ("2", 0x2100)):
        data["decks"][d].update({
            "fader": {"chain": [hex(base)], "type": "f64", "map": [0.0, 1.0]},
            "eq_low": {"chain": [hex(base + 8)], "type": "f64", "map": [0.0, 1.0]}})
    off = tmp_path / "offsets"
    off.mkdir()
    (off / "5.2.0.json").write_text(json.dumps(data))
    mem = make_mem()
    mem.write_f64(BASE + 0x2000, 0.8)
    mem.write_f64(BASE + 0x2008, 0.25)
    monkeypatch.setattr(mpmod, "offsets_dir", lambda _sid: off)
    monkeypatch.setattr(proc_mod, "attach", fake_attach(mem, "5.2.0"))
    _serato4_history(tmp_path / "master.sqlite").commit()

    class BusyMidi:
        def __init__(self, _cb):
            pass

        def open(self):
            raise MidiUnavailable("error creating Windows MM MIDI input port")

        def close(self):
            pass

    cfg = AppConfig()
    cfg.dj.serato.history_poll_ms = 0
    src = SeratoSource(cfg, InMemoryLibrary([], [], {}), history=SeratoHistory(tmp_path / "master.sqlite"),
                       midi_factory=BusyMidi)
    st = src.connect()
    assert "fader y EQ por la memoria" in st.message
    assert {"fader", "position"} <= set(dict(st.deck_fields)[1])
    assert req.check(st).state == req.OK
    d1 = src.read().decks[0]
    assert d1.fader == pytest.approx(0.8) and d1.eq_low == pytest.approx(0.25)


def test_controller_hint_instead_of_mouse():
    from rkbx_practice.offset_detect.wizard import CONTROLLER_HINT, _Tracked

    class Rec:
        texts = []

        def action(self, t):
            Rec.texts.append(t)
    c = _Tracked(Rec(), mouse=False)
    c.action("Gira el EQ de graves (LOW) del deck 1 al máximo")
    c.action("Carga un tema en el deck 1")
    assert Rec.texts == ["Gira el EQ de graves (LOW) del deck 1 al máximo" + CONTROLLER_HINT,
                         "Carga un tema en el deck 1"]
