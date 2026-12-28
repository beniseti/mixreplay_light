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
        self.buf = bytearray(max(0x40000, len(values) * 0x200))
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
    pid = 42

    def __init__(self, access):
        self.access, self.alive = access, True

    def is_alive(self):
        return self.alive

    def close(self):
        self.alive = False


def _source(mem, tracks=None, users_of=lambda path: None):
    lib = InMemoryLibrary(tracks or [Track.build(id="95", title="Hey Baby", path="Z:/a.wav",
                                                 duration_s=220.804)], [], {})
    cfg = AppConfig()
    cfg.rekordbox.decks = 2
    proc = FakeProc(mem)
    return MixxxMemorySource(cfg, lib, attach=lambda name: proc, users_of=users_of), proc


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


def _wait(src, deck=0):
    import time
    for _ in range(200):
        d = src.read().decks[deck]
        if d.track_path:
            return d
        time.sleep(0.01)
    raise AssertionError("no se ha reconocido el tema")


def test_same_length_tracks_are_told_apart_by_the_open_file():
    """Visto en real: dos temas de la misma duración, sin BPM en Mixxx, y las luces en el efecto básico."""
    tracks = [Track.build(id="1", title="Uno", path="Z:/uno.mp3", duration_s=220.80),
              Track.build(id="2", title="Dos", path="Z:/dos.mp3", duration_s=220.80),
              Track.build(id="3", title="Tres", path="Z:/tres.mp3", duration_s=221.40)]
    opened = {"Z:/dos.mp3"}
    mem = FakeMixxx(_controls())
    src, _ = _source(mem, tracks, users_of=lambda p: {42} if p in opened else {7})
    src.connect()
    assert src.read().decks[0].track_id == "2"           # al conectar, en la primera lectura
    # Mixxx analiza el tema (llega la tonalidad): sigue siendo el mismo, sin huecos
    mem.set("[Channel1]", "file_key", 6.0)
    assert src.read().decks[0].track_id == "2"
    # Otro tema que dura lo mismo: se vuelve a mirar qué archivo está abierto
    mem.set("[Channel1]", "track_loaded", 0.0)
    assert src.read().decks[0].track_path is None
    opened.clear()
    opened.add("Z:/uno.mp3")
    mem.set("[Channel1]", "track_loaded", 1.0)
    assert _wait(src).track_id == "1"
    # La duración guardada de un MP3 puede no ser exacta: vale si el archivo está abierto
    opened.clear()
    opened.add("Z:/tres.mp3")
    mem.set("[Channel1]", "duration", 221.0)
    assert _wait(src).track_id == "3"


def test_without_open_file_data_the_exact_length_wins():
    tracks = [Track.build(id="588", title="AEREA", path="Z:/a.wav", duration_s=269.869),
              Track.build(id="497", title="Avant", path="Z:/b.mp4", duration_s=269.862)]
    mem = FakeMixxx(_controls())
    mem.set("[Channel1]", "duration", 269.868639)
    src, _ = _source(mem, tracks)
    src.connect()
    assert src.read().decks[0].track_id == "588"


def test_open_files_of_this_process(tmp_path):
    import os
    import sys
    from rkbx_practice.memory.open_files import users_of
    f = tmp_path / "ñandú 1.wav"
    f.write_bytes(b"x")
    if sys.platform != "win32":
        assert users_of(str(f)) is None
        return
    assert os.getpid() not in users_of(str(f))
    with open(f, "rb"):
        assert os.getpid() in users_of(str(f))


# --- botones y efectos ---------------------------------------------------------------------
G1, U1 = "[Channel1]", "[EffectRack1_EffectUnit1]"


def _full(tmp_path):
    """Un Mixxx con todos sus botones y efectos, y su `effects.xml`."""
    from rkbx_practice.dj.mixxx_memory import _wanted
    (tmp_path / "effects.xml").write_text("""<?xml version='1.0' encoding='utf-8'?>
<MixxxEffects><QuickEffectPresetList><ChainPresetName>Moog</ChainPresetName><ChainPresetName>Filtro</ChainPresetName>
</QuickEffectPresetList><VisibleEffects>
<Effect><Id>org.mixxx.effects.tremolo</Id></Effect><Effect><Id>org.mixxx.effects.whitenoise</Id></Effect>
<Effect><Id>org.mixxx.effects.nuevo Built-In</Id></Effect></VisibleEffects></MixxxEffects>""", encoding="utf-8")
    values = {k: 0.0 for k in _wanted(2)}
    values.update(_controls())
    values.update({(f"[Channel{n}]", f"hotcue_{p}_{x}"): 0.0 for n in (1, 2) for p in (1, 2)
                   for x in ("position", "activate", "gotoandplay")})
    values.update({(G1, "file_key"): 24.0, (G1, "key"): 24.0, (G1, "rate_ratio"): 1.02, (G1, "cue_point"): 88200.0,
                   (G1, "hotcue_1_position"): 882000.0, (G1, "hotcue_2_position"): 1764000.0})
    for u in (1, 2, 3, 4):
        values.update({(f"[EffectRack1_EffectUnit{u}]", "enabled"): 1.0, (f"[EffectRack1_EffectUnit{u}]", "mix"): 1.0})
    for n in (1, 2):
        g = f"[QuickEffectRack1_[Channel{n}]]"
        values.update({(g, "enabled"): 1.0, (g, "loaded_chain_preset"): 2.0, (g, "num_chain_presets"): 3.0})
    mem = FakeMixxx(values)
    src, _ = _source(mem)
    src.cfg.dj.mixxx.db_path = str(tmp_path / "mixxxdb.sqlite")
    src.connect()
    return mem, src


def test_deck_buttons(tmp_path):
    mem, src = _full(tmp_path)
    c = src.read().decks[0].controls
    assert (c.status, c.tempo_pct, c.key_shift, c.cue_s) == (1, 2.0, 0, 1.0)
    assert (c.sync, c.slip, c.phones, c.loop, c.near_hot_cue, c.jump_pad) == (False, False, False, False, None, None)
    for item in ("sync_enabled", "keylock", "slip_enabled", "quantize", "pfl"):
        mem.set(G1, item, 1.0)
    mem.set(G1, "sync_mode", 2.0)
    mem.set(G1, "key", 13.0)                              # Bm → Cm: un semitono más
    c = src.read().decks[0].controls
    assert (c.sync, c.master_tempo, c.slip, c.quantize, c.phones, c.master, c.key_shift) == (True,) * 6 + (1,)
    mem.set(G1, "file_key", 12.0)                         # de mayor a menor no es subir la clave
    assert src.read().decks[0].controls.key_shift is None
    mem.set(G1, "hotcue_focus", 2.0)
    mem.set(G1, "beatjump_4_forward", 1.0)
    c = src.read().decks[0].controls
    assert (c.near_hot_cue, c.last_cue_s, c.hot_pad, c.jump_pad) == (2, 20.0, None, 0)
    mem.set(G1, "hotcue_2_activate", 1.0)
    assert src.read().decks[0].controls.hot_pad == 2
    mem.set(G1, "play", 0.0)
    assert src.read().decks[0].controls.status == 2
    mem.set(G1, "playposition", 1.0 / 220.8)
    assert src.read().decks[0].controls.status == 3
    mem.set(G1, "track_loaded", 0.0)
    assert src.read().decks[0].controls.status == 0


def test_effect_units(tmp_path):
    mem, src = _full(tmp_path)
    res = src.read()
    assert res.mixer.fx_slots is None and res.mixer.color_fx_type == "Filtro"
    e1, e2 = "[EffectRack1_EffectUnit1_Effect1]", "[EffectRack1_EffectUnit4_Effect3]"
    mem.set(e1, "loaded_effect", 2.0)
    mem.set(e1, "enabled", 1.0)
    mem.set(U1, "group_[Channel2]_enable", 1.0)
    mem.set(U1, "mix", 0.5)
    mem.set(e2, "loaded_effect", 3.0)
    res = src.read()
    a, b = res.mixer.fx_slots
    assert (a.name, a.on, a.fx, a.level, a.decks) == ("FX1-1", True, "White Noise", 0.5, (2,))
    assert (b.name, b.on, b.fx, b.decks) == ("FX4-3", False, "nuevo", ())
    assert [d.beat_fx_on for d in res.decks] == [False, True] and res.mixer.beat_fx_type == "White Noise"
    mem.set(U1, "mix", 0.0)                               # encendido, pero no se oye nada de él
    assert not src.read().mixer.fx_slots[0].on
    # el knob de filtro con su efecto apagado no hace nada
    mem.set("[QuickEffectRack1_[Channel1]]", "super1", 0.1)
    assert src.read().decks[0].color_fx == pytest.approx(0.1)
    mem.set("[QuickEffectRack1_[Channel1]]", "enabled", 0.0)
    assert src.read().decks[0].color_fx == 0.5


def test_recording_from_mixxx_has_buttons_jumps_and_effects(tmp_path):
    """Lo leído de Mixxx llega a los mismos eventos que lo de Rekordbox."""
    from rkbx_practice.live.enrich import SnapshotEnricher
    from rkbx_practice.live.pipeline import LivePipeline
    mem, src = _full(tmp_path)
    en, pipe, out = SnapshotEnricher(src.matcher.library), LivePipeline(src.cfg), []
    t, pos = 0.0, 30.0

    def run(seconds):
        nonlocal t, pos
        for _ in range(int(seconds / 0.02)):
            t, pos = t + 0.02, pos + 0.02 * 1.02
            mem.set(G1, "playposition", pos / 220.8)
            out.extend(pipe.process(en.enrich(src.read(), t)))

    run(2)
    mem.set(G1, "sync_enabled", 1.0)                      # SYNC en un deck solo: Mixxx lo hace líder
    mem.set(G1, "sync_mode", 2.0)
    run(1)
    pos += 1.6
    mem.set(G1, "beatjump_forward", 1.0)
    run(0.1)
    mem.set(G1, "beatjump_forward", 0.0)
    run(1)
    pos = 10.17                                           # con QUANTIZE no cae justo en el hot cue
    mem.set(G1, "hotcue_focus", 1.0)
    mem.set(G1, "hotcue_1_activate", 1.0)
    run(0.1)
    mem.set(G1, "hotcue_1_activate", 0.0)
    mem.set("[EffectRack1_EffectUnit3_Effect2]", "loaded_effect", 1.0)
    mem.set("[EffectRack1_EffectUnit3_Effect2]", "enabled", 1.0)
    mem.set("[EffectRack1_EffectUnit3]", "group_[Channel1]_enable", 1.0)
    run(1)
    out += pipe.flush()
    names = [type(e).__name__ for e in out]
    assert [(e.button, e.on) for e in out if type(e).__name__ == "ButtonEvent"] == [("sync", True)]
    assert [(e.kind, e.pad, e.beats) for e in out if type(e).__name__ == "JumpEvent"][0] == ("beat_jump", None, 4.0)
    assert [(e.kind, e.pad) for e in out if type(e).__name__ == "JumpEvent"][1:] == [("hot_cue", 1)]
    fx = next(e for e in out if type(e).__name__ == "BeatFxEvent")
    assert (fx.slot, fx.fx, fx.deck) == ("FX3-2", "Tremolo", 1), names
