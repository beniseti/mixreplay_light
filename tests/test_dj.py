"""Programas de DJ (dj/): Mixxx, Serato DJ, VirtualDJ y la elección del programa."""

from __future__ import annotations

import json
import shutil
import sqlite3
import struct
import subprocess
from pathlib import Path

import pytest

from rkbx_practice.config import AppConfig, config_from_dict
from rkbx_practice.dj import detect_running, get_backend, resolve_backend
from rkbx_practice.dj import osc
from rkbx_practice.dj.controllers import ControllerState, profile
from rkbx_practice.dj.mixxx import (MixxxMatcher, MixxxSource, decode_beats, mapping_dir,
                                    open_mixxx_library)
from rkbx_practice.dj.mixxx_protocol import MixxxDeckData, encode_deck, encode_text, parse
from rkbx_practice.dj.serato import SeratoHistory, SeratoSource
from rkbx_practice.dj.serato_files import open_serato_v2
from rkbx_practice.dj.virtualdj import VirtualDjSource, open_vdj_library
from rkbx_practice.library.memory_library import InMemoryLibrary, file_key
from rkbx_practice.library.models import Track


# --- utilidades ---------------------------------------------------------------------------

def _pb_varint(v: int) -> bytes:
    out = b""
    while True:
        b = v & 0x7F
        v >>= 7
        if v:
            out += bytes([b | 0x80])
        else:
            return out + bytes([b])


def _pb_len(num: int, data: bytes) -> bytes:
    return _pb_varint((num << 3) | 2) + _pb_varint(len(data)) + data


def _beatgrid_blob(bpm: float, first_frame: int) -> bytes:
    bpm_msg = _pb_varint((1 << 3) | 1) + struct.pack("<d", bpm)
    first = _pb_varint(1 << 3) + _pb_varint(first_frame)
    return _pb_len(1, bpm_msg) + _pb_len(2, first)


class FakeMidi:
    def __init__(self, cb):
        self.cb = cb
        self.opened = False

    def open(self):
        self.opened = True
        return "MixReplay 1"

    def is_open(self):
        return self.opened

    def close(self):
        self.opened = False


class Clock:
    def __init__(self):
        self.t = 100.0

    def __call__(self):
        return self.t


# --- elección del programa ----------------------------------------------------------------

def test_resolve_backend_auto_and_fixed():
    cfg = AppConfig()
    assert resolve_backend(cfg, lambda: {"mixxx.exe", "explorer.exe"}).id == "mixxx"
    assert resolve_backend(cfg, lambda: {"virtualdj.exe"}).id == "virtualdj"
    assert resolve_backend(cfg, lambda: set()).id == "rekordbox"
    cfg.dj.last_used = "serato"
    assert resolve_backend(cfg, lambda: set()).id == "serato"
    cfg.dj.software = "virtualdj"
    assert resolve_backend(cfg, lambda: {"rekordbox.exe"}).id == "virtualdj"
    assert [b.id for b in detect_running(lambda: {"serato dj pro.exe"})] == ["serato"]


def test_dj_config_validation():
    with pytest.raises(ValueError):
        config_from_dict({"dj": {"software": "traktor"}})
    assert get_backend("rekordbox").capabilities.calibration
    assert not get_backend("serato").capabilities.position


def test_file_key_and_lookup_without_drive():
    lib = InMemoryLibrary([Track.build(id="1", title="A", path="C:\\Music\\Set\\A.mp3")], [], {})
    assert file_key("file:///C:/Music/Set/A.mp3") == "c:/music/set/a.mp3"
    assert lib.track_by_file_path("c:/music/set/a.mp3").id == "1"
    assert lib.track_by_file_path("Music/Set/A.mp3").id == "1"       # Serato: sin letra de unidad
    assert lib.track_by_file_path("Other/A.mp3") is None


# --- Mixxx --------------------------------------------------------------------------------

def test_mixxx_protocol_roundtrip():
    d = MixxxDeckData(deck=2, playing=True, loaded=True, loop_enabled=True, position_s=61.234,
                      bpm=127.5, volume=0.75, eq_low=0.2, duration_s=300.5, file_bpm=125.0,
                      key_id=22, loop_start_s=60.0, loop_end_s=61.9)
    kind, got = parse(encode_deck(d))
    assert kind == "deck"
    assert got.deck == 2 and got.playing and got.loaded and got.loop_enabled
    assert got.position_s == pytest.approx(61.234) and got.bpm == pytest.approx(127.5)
    assert got.volume == pytest.approx(0.75, abs=1e-4) and got.eq_low == pytest.approx(0.2, abs=1e-4)
    assert got.loop_end_s == pytest.approx(61.9)
    assert parse(encode_text(1, 2, "Ñandú – Café")) == ("text", (1, "artist", "Ñandú – Café"))
    assert parse([0xF0, 0x7E, 1, 0xF7]) is None


@pytest.mark.skipif(shutil.which("node") is None, reason="sin Node.js")
def test_mixxx_mapping_js_matches_python_protocol(tmp_path):
    """Ejecuta MixReplay.js con un Mixxx simulado y decodifica lo que envía con Python."""
    js = (mapping_dir() / "MixReplay.js").read_text(encoding="utf-8")
    harness = js + r"""
var values = {
  "[App]|num_decks": 2, "[App]|samplerate": 44100,
  "[Channel1]|track_loaded": 1, "[Channel1]|duration": 200, "[Channel1]|playposition": 0.25,
  "[Channel1]|play": 1, "[Channel1]|bpm": 124.5, "[Channel1]|file_bpm": 124, "[Channel1]|file_key": 22,
  "[Channel1]|loop_enabled": 1, "[Channel1]|loop_start_position": 44100*2*10, "[Channel1]|loop_end_position": 44100*2*12
};
var params = {"[Channel1]|volume": 0.8, "[EqualizerRack1_[Channel1]_Effect1]|parameter1": 0.1,
  "[Master]|crossfader": 0.5};
var sent = [];
var engine = {
  getValue: function (g, k) { return values[g + "|" + k] || 0; },
  getParameter: function (g, k) { var v = params[g + "|" + k]; return v === undefined ? 0.5 : v; },
  makeConnection: function () { return {disconnect: function () {}}; },
  beginTimer: function () { return 1; }, stopTimer: function () {},
  getPlayer: function (g) { return {title: "Tema Ñ", artist: "Alguien"}; }
};
var midi = { sendSysexMsg: function (d, n) { sent.push(d.slice(0, n)); } };
MixReplay.init("MixReplay", false);
MixReplay.tick();
MixReplay.tick();          // sin cambios: no se reenvía
MixReplay.sendTrackInfo(1);
console.log(JSON.stringify(sent));
"""
    f = tmp_path / "h.js"
    f.write_text(harness, encoding="utf-8")
    out = subprocess.run(["node", str(f)], capture_output=True, text=True, check=True).stdout
    msgs = [parse(m) for m in json.loads(out)]
    decks = [v for k, v in msgs if k == "deck"]
    assert [d.deck for d in decks] == [1, 2]
    d1 = decks[0]
    assert d1.loaded and d1.playing and d1.position_s == pytest.approx(50.0)
    assert d1.bpm == pytest.approx(124.5) and d1.file_bpm == pytest.approx(124) and d1.key_id == 22
    assert d1.volume == pytest.approx(0.8, abs=1e-4) and d1.eq_low == pytest.approx(0.1, abs=1e-4)
    assert d1.loop_enabled and d1.loop_start_s == pytest.approx(10.0) and d1.loop_end_s == pytest.approx(12.0)
    assert not decks[1].loaded
    texts = [v for k, v in msgs if k == "text"]
    assert (1, "title", "Tema Ñ") in texts and (1, "artist", "Alguien") in texts


def test_mixxx_mapping_xml_is_valid():
    import xml.etree.ElementTree as ET
    root = ET.parse(mapping_dir() / "MixReplay.midi.xml").getroot()
    assert root.find("controller/scriptfiles/file").get("functionprefix") == "MixReplay"


def _mixxx_db(path: Path) -> Path:
    db = sqlite3.connect(path)
    db.executescript("""
    CREATE TABLE track_locations (id INTEGER PRIMARY KEY, location TEXT, fs_deleted INTEGER);
    CREATE TABLE library (id INTEGER PRIMARY KEY, artist TEXT, title TEXT, bpm REAL, key TEXT,
      key_id INTEGER, duration REAL, location INTEGER, samplerate INTEGER, beats BLOB,
      beats_version TEXT, mixxx_deleted INTEGER);
    CREATE TABLE Playlists (id INTEGER PRIMARY KEY, name TEXT, position INTEGER, hidden INTEGER);
    CREATE TABLE PlaylistTracks (id INTEGER PRIMARY KEY, playlist_id INTEGER, track_id INTEGER, position INTEGER);
    CREATE TABLE crates (id INTEGER PRIMARY KEY, name TEXT);
    CREATE TABLE crate_tracks (crate_id INTEGER, track_id INTEGER);
    """)
    db.executemany("INSERT INTO track_locations VALUES (?,?,0)",
                   [(1, "C:/Music/a.mp3"), (2, "C:/Music/b.mp3"), (3, "C:/Music/c.mp3")])
    db.executemany("INSERT INTO library VALUES (?,?,?,?,?,?,?,?,44100,?,?,?)", [
        (1, "Art A", "Uno", 124.0, "Am", 22, 200.0, 1, _beatgrid_blob(124.0, 441), "BeatGrid-2.0", 0),
        (2, "Art B", "Dos", 126.0, "C", 1, 180.0, 2, None, None, 0),
        (3, "Art C", "Tres", 126.0, "Em", 17, 180.0, 3, None, None, 1),       # borrado
    ])
    db.executemany("INSERT INTO Playlists VALUES (?,?,?,?)", [(1, "Set", 1, 0), (2, "Historial", 2, 2)])
    db.executemany("INSERT INTO PlaylistTracks (playlist_id, track_id, position) VALUES (?,?,?)",
                   [(1, 2, 1), (1, 1, 2), (2, 1, 1)])
    db.execute("INSERT INTO crates VALUES (5, 'Techno')")
    db.execute("INSERT INTO crate_tracks VALUES (5, 1)")
    db.commit()
    db.close()
    return path


def test_mixxx_library_and_grid(tmp_path):
    lib = open_mixxx_library(_mixxx_db(tmp_path / "mixxxdb.sqlite"))
    assert sorted(t.title for t in lib.all_tracks()) == ["Dos", "Uno"]
    names = [n.name for root in lib.tree() for _, n in root.walk()]
    assert "Set" in names and "Techno" in names and "Historial" not in names
    assert [t.title for t in lib.tracks_of("pl:1")] == ["Dos", "Uno"]
    assert lib.track("1").camelot is not None and lib.key_ids["1"] == 22
    grid = get_backend("mixxx").grid_reader(AppConfig(), lib)("mixxx:1")
    assert grid.times[0] == pytest.approx(0.01)
    assert grid.times[1] - grid.times[0] == pytest.approx(60 / 124)
    assert grid.times[-1] >= 200.0 and grid.phrase_start_beats == []
    blob = _pb_len(1, _pb_varint(1 << 3) + _pb_varint(4410)) + \
        _pb_len(1, _pb_varint(1 << 3) + _pb_varint(8820))
    assert decode_beats(blob, "BeatMap-1.0", 44100, 10).times == pytest.approx([0.1, 0.2])


def test_mixxx_matcher_is_cautious():
    lib = InMemoryLibrary([
        Track.build(id="1", title="Uno", artist="A", bpm=124, duration_s=200.0),
        Track.build(id="2", title="Dos", artist="B", bpm=124, duration_s=200.0),
        Track.build(id="3", title="Uno", artist="A", bpm=124, duration_s=200.0, path="C:/x/uno.mp3"),
    ], [], {})
    m = MixxxMatcher(lib)
    d = MixxxDeckData(deck=1, loaded=True, duration_s=200.0, file_bpm=124)
    assert m.match(d, {}) is None                         # dos temas distintos: no se elige
    assert m.match(d, {"title": "Dos"}).id == "2"
    assert m.match(d, {"title": "Uno", "artist": "A"}).id in ("1", "3")   # duplicado del mismo tema
    assert m.match(d, {"location": "c:/X/UNO.mp3"}).id == "3"


def test_mixxx_source_from_midi(tmp_path):
    lib = open_mixxx_library(_mixxx_db(tmp_path / "m.sqlite"))
    cfg = AppConfig()
    cfg.mixer.crossfader_enabled = True
    clock = Clock()
    src = MixxxSource(cfg, lib, midi_factory=FakeMidi, clock=clock)
    assert src.connect().software == "Mixxx"
    res = src.read()
    assert res.errors == [] and res.decks[0].track_path is None     # aún no llega nada
    src.feed(encode_deck(MixxxDeckData(deck=1, playing=True, loaded=True, position_s=12.5, bpm=124,
                                       volume=0.9, duration_s=200.0, file_bpm=124.0, key_id=22,
                                       crossfader=0.25)))
    res = src.read()
    d1 = res.decks[0]
    assert d1.track_id == "1" and d1.track_path == "mixxx:1" and d1.position_s == pytest.approx(12.5)
    assert d1.fader == pytest.approx(0.9, abs=1e-4) and res.mixer.crossfader == pytest.approx(0.25, abs=1e-4)
    assert res.decks[1].track_path is None
    clock.t += 5
    assert src.read().errors                              # Mixxx dejó de enviar


# --- Serato -------------------------------------------------------------------------------

def _blk(tag: str, data: bytes) -> bytes:
    return tag.encode("latin-1") + struct.pack(">I", len(data)) + data


def _txt(tag: str, s: str) -> bytes:
    return _blk(tag, s.encode("utf-16-be"))


def test_serato_v2_library(tmp_path):
    d = tmp_path / "_Serato_"
    (d / "Subcrates").mkdir(parents=True)
    tracks = [("Users/me/Music/a.mp3", "Uno", "A", "124.00", "Am", "03:20.50"),
              ("Users/me/Music/b.mp3", "Dos", "B", "126", "8B", "04:00")]
    body = _txt("vrsn", "2.0/Serato Scratch LIVE Database")
    for p, t, a, bpm, key, ln in tracks:
        body += _blk("otrk", _txt("pfil", p) + _txt("tsng", t) + _txt("tart", a) + _txt("tbpm", bpm)
                     + _txt("tkey", key) + _txt("tlen", ln))
    (d / "database V2").write_bytes(body)
    (d / "Subcrates" / "House%%Deep.crate").write_bytes(
        _txt("vrsn", "1.0/Serato ScratchLive Crate") + _blk("otrk", _txt("ptrk", "Users/me/Music/b.mp3")))
    lib = open_serato_v2(d)
    uno = next(t for t in lib.all_tracks() if t.title == "Uno")
    assert uno.bpm == 124.0 and uno.duration_s == pytest.approx(200.5) and str(uno.camelot) == "8A"
    house = next(n for n in lib.tree() if n.name == "House")
    assert [t.title for t in lib.tracks_of(house.id)] == ["Dos"]
    assert lib.track_by_file_path("C:/Users/me/Music/a.mp3").title == "Uno"


def _serato4_history(path: Path) -> sqlite3.Connection:
    db = sqlite3.connect(path)
    db.executescript("""
    CREATE TABLE history_session (id INTEGER PRIMARY KEY AUTOINCREMENT, start_time INTEGER);
    CREATE TABLE location (id INTEGER PRIMARY KEY, path TEXT);
    CREATE TABLE history_entry (id INTEGER PRIMARY KEY AUTOINCREMENT, location_id INTEGER,
      file_name TEXT, name TEXT, artist TEXT, bpm REAL, key TEXT, session_id INTEGER,
      start_time INTEGER, end_time INTEGER DEFAULT -1, played INTEGER DEFAULT 0, deck TEXT);
    INSERT INTO history_session (start_time) VALUES (1);
    INSERT INTO location VALUES (1, 'C:');
    """)
    db.commit()
    return db


def test_serato_history_and_estimated_position(tmp_path, monkeypatch):
    from rkbx_practice.dj import memory_position as mpmod
    monkeypatch.setattr(mpmod, "offsets_dir", lambda _sid: tmp_path / "sin_offsets")   # sin la del PC
    path = tmp_path / "master.sqlite"
    db = _serato4_history(path)
    lib = InMemoryLibrary([Track.build(id="s:1", title="Uno", artist="A", bpm=120.0,
                                       path="C:/Users/me/Music/a.mp3")], [], {})
    cfg = AppConfig()
    cfg.dj.serato.history_poll_ms = 0
    clock = Clock()
    src = SeratoSource(cfg, lib, history=SeratoHistory(path), midi_factory=FakeMidi, clock=clock)
    st = src.connect()
    assert st.software == "Serato DJ"
    assert src.read().decks[0].track_path is None
    db.execute("INSERT INTO history_entry (location_id, file_name, name, artist, bpm, session_id, deck) "
               "VALUES (1, 'Users/me/Music/a.mp3', 'Uno', 'A', 120, 1, '1')")
    db.commit()
    d1 = src.read().decks[0]
    assert d1.track_id == "s:1" and d1.position_s == 0.0 and d1.bpm == 120.0
    # Fader y EQ por MIDI (14 bits: MSB 0x13 + LSB 0x33), PLAY y tempo +50 % del recorrido (±8 %)
    src.controls.feed([0xB0, 0x13, 0x7F])
    src.controls.feed([0xB0, 0x33, 0x7F])
    src.controls.feed([0xB0, 0x00, 0x60])
    src.controls.feed([0xB0, 0x20, 0x00])
    src.controls.feed([0x90, 0x0B, 0x7F])
    clock.t += 2.0
    d1 = src.read().decks[0]
    assert d1.fader == pytest.approx(1.0) and d1.playing
    assert d1.bpm == pytest.approx(120 * 1.04, abs=0.01)
    assert d1.position_s == pytest.approx(2.0 * 1.04, abs=0.01)
    src.controls.feed([0x90, 0x0B, 0x7F])                 # pausa
    clock.t += 2.0
    assert src.read().decks[0].position_s == pytest.approx(2.0 * 1.04, abs=0.01)
    db.execute("UPDATE history_entry SET end_time = 50")
    db.commit()
    assert src.read().decks[0].track_path is None          # expulsado


def test_controller_profile_crossfader():
    c = ControllerState(profile("ddj-flx4"))
    c.feed([0xB6, 0x1F, 0x40])
    c.feed([0xB6, 0x3F, 0x00])
    assert c.get(0, "crossfader") == pytest.approx(0.5, abs=0.001)
    with pytest.raises(ValueError):
        profile("xdj-1000")


# --- VirtualDJ ----------------------------------------------------------------------------

def test_vdj_library(tmp_path):
    (tmp_path / "Playlists").mkdir()
    (tmp_path / "database.xml").write_text("""<?xml version="1.0" encoding="UTF-8"?>
<VirtualDJ_Database Version="2024">
 <Song FilePath="C:\\Music\\a.mp3" FileSize="1">
  <Tags Author="A" Title="Uno" />
  <Infos SongLength="200.5" />
  <Scan Version="801" Bpm="0.483871" Key="Am" />
  <Poi Pos="0.25" Type="beatgrid" />
 </Song>
 <Song FilePath="C:\\Music\\b.mp3"><Tags Author="B" Title="Dos" /><Scan Bpm="0.5" Key="C" /></Song>
</VirtualDJ_Database>""", encoding="utf-8")
    (tmp_path / "Playlists" / "Set.m3u").write_text("#EXTM3U\nC:\\Music\\b.mp3\nC:\\Music\\a.mp3\n",
                                                      encoding="utf-8")
    lib = open_vdj_library(tmp_path / "database.xml")
    uno = next(t for t in lib.all_tracks() if t.title == "Uno")
    assert uno.bpm == pytest.approx(124.0, abs=0.01) and uno.duration_s == 200.5
    set_node = next(n for root in lib.tree() for _, n in root.walk() if n.name == "Set")
    assert [t.title for t in lib.tracks_of(set_node.id)] == ["Dos", "Uno"]
    grid = get_backend("virtualdj").grid_reader(AppConfig(), lib)("C:/Music/a.mp3")
    assert grid.times[0] == pytest.approx(0.25) and grid.times[1] - grid.times[0] == pytest.approx(0.483871)


def test_osc_roundtrip():
    msg = osc.encode("/vdj/deck/1/get_bpm", 124.5, 3, "hola", True)
    [(addr, args)] = osc.decode(msg)
    assert addr == "/vdj/deck/1/get_bpm"
    assert args[0] == pytest.approx(124.5) and args[1:] == [3, "hola", True]


class FakeSock:
    def __init__(self):
        self.sent = []

    def sendto(self, data, addr):
        self.sent.append((osc.decode(data)[0][0], addr))

    def close(self):
        pass


def test_vdj_source_subscribes_and_reads():
    lib = InMemoryLibrary([Track.build(id="v1", title="Uno", bpm=124, path="C:\\Music\\a.mp3")], [], {})
    cfg = AppConfig()
    sock = FakeSock()
    clock = Clock()
    src = VirtualDjSource(cfg, lib, sock=sock, clock=clock)
    assert src.connect().software == "VirtualDJ"
    sent = [a for a, _ in sock.sent]
    assert "/vdj/subscribe/deck/1/get_bpm" in sent and "/vdj/subscribe/crossfader" in sent
    for addr, val in [("/vdj/deck/1/get_filepath", "C:\\Music\\a.mp3"), ("/vdj/deck/1/get_bpm", 125.0),
                      ("/vdj/query/deck/1/get_position", 0.5), ("/vdj/deck/1/get_songlength", 200.0),
                      ("/vdj/deck/1/level", 0.7), ("/vdj/deck/1/play", True), ("/vdj/deck/1/eq_low", 0.3)]:
        src.feed(osc.encode(addr, val))
    sock.sent.clear()
    res = src.read()
    d1 = res.decks[0]
    assert d1.track_id == "v1" and d1.bpm == 125.0 and d1.position_s == pytest.approx(100.0)
    assert d1.fader == pytest.approx(0.7) and d1.eq_low == pytest.approx(0.3) and d1.playing
    queried = [a for a, _ in sock.sent]
    assert "/vdj/query/deck/1/get_bpm" not in queried       # ya llega por suscripción
    assert "/vdj/query/deck/2/get_bpm" in queried           # el deck 2 aún no ha dicho nada


# --- integración con el controlador -------------------------------------------------------

def test_controller_uses_library_backend(tmp_path):
    from rkbx_practice.app import PracticeController
    from rkbx_practice.events import TrackLoaded
    from rkbx_practice.library import load_library

    cfg = AppConfig()
    cfg.dj.software = "mixxx"
    cfg.dj.mixxx.live_source = "midi"            # el mapeo; por defecto se lee la memoria de Mixxx
    cfg.dj.mixxx.db_path = str(_mixxx_db(tmp_path / "mixxxdb.sqlite"))
    cfg.history.dir = str(tmp_path / "history")
    lib = load_library(cfg)
    assert lib.dj_backend == "mixxx" and cfg.dj.last_used == "mixxx"
    ctl = PracticeController(cfg, lib)
    assert ctl.backend.id == "mixxx"
    assert ctl.grids.get("mixxx:1").times[0] == pytest.approx(0.01)
    src = ctl.source_factory()
    assert isinstance(src, MixxxSource)

    # Del MIDI al tachado: una carga en el deck 1 llega como TrackLoaded con el ID de Mixxx
    from rkbx_practice.live import LivePipeline, SnapshotEnricher
    src._midi_factory = FakeMidi
    clock = Clock()
    src._clock = clock
    src.connect()
    enricher = SnapshotEnricher(lib)
    pipe = LivePipeline(cfg, grids=ctl.grids.get_nowait)
    events = []
    for k in range(40):
        clock.t += 0.02
        loaded = k >= 5
        src.feed(encode_deck(MixxxDeckData(deck=1, playing=loaded, loaded=loaded, position_s=k * 0.02,
                                           bpm=124, volume=1.0, duration_s=200.0, file_bpm=124.0,
                                           key_id=22)))
        events += pipe.process(enricher.enrich(src.read(), clock.t))
    loads = [e for e in events if isinstance(e, TrackLoaded)]
    assert loads and loads[0].track_id == "1" and loads[0].deck == 1


def test_detect_for_profile(tmp_path, monkeypatch):
    from rkbx_practice.config import load_config
    from rkbx_practice.dj import detect_for_profile
    cfg = load_config(None)
    vdj = tmp_path / "database.xml"
    vdj.write_text("<VirtualDJ_Database/>")
    cfg.dj.virtualdj.db_path = str(vdj)
    cfg.dj.mixxx.db_path = str(tmp_path / "no-existe.sqlite")
    cfg.dj.serato.db_path = str(tmp_path / "tampoco.sqlite")
    cfg.library.master_db_path = str(tmp_path / "master.db")
    running, installed = detect_for_profile(cfg, lambda: {"mixxx.exe"})
    assert running == ["mixxx"] and installed == ["virtualdj"]


# --- VirtualDJ visto en real (2026) ------------------------------------------------------

_VDJ_2026 = """<?xml version="1.0" encoding="UTF-8"?>
<VirtualDJ_Database Version="2026">
 <Song FilePath="Z:\\Musica\\solo_tags.mp3"><Tags Title="Tags" Bpm="0.387097" /></Song>
 <Song FilePath="Z:\\Musica\\importado.mp3"><Tags Title="Importado" />
  <Scan Bpm="0.4" Phase="0.0" Flag="32768" /></Song>
 <Song FilePath="Z:\\Musica\\analizado.mp3"><Tags Title="Analizado" /><Infos SongLength="100" />
  <Scan Version="801" Bpm="0.387098" Phase="0.326440" /></Song>
</VirtualDJ_Database>"""


def test_vdj_databases_of_every_drive(tmp_path, monkeypatch):
    from rkbx_practice.dj import virtualdj as vdj
    home, disk = tmp_path / "home", tmp_path / "disco"
    home.mkdir()
    (disk / "VirtualDJ").mkdir(parents=True)
    monkeypatch.setattr(vdj, "vdj_home", lambda: home)
    monkeypatch.setattr(vdj, "_drive_roots", lambda: [disk, tmp_path / "caido"])
    backend, cfg = get_backend("virtualdj"), AppConfig()
    # Recién instalado, sin ningún database.xml: antes la app no se abría
    assert backend.open_library(cfg).all_tracks() == []
    assert backend.default_library_path(cfg) == home / "database.xml"
    (disk / "VirtualDJ" / "database.xml").write_text(_VDJ_2026, encoding="utf-8")
    assert backend.default_library_path(cfg) == disk / "VirtualDJ" / "database.xml"
    (home / "database.xml").write_text("<VirtualDJ_Database>\n <Song FilePath='C:\\a.mp3'/>", encoding="utf-8")
    lib = backend.open_library(cfg)                     # el de casa, a medio escribir: el otro sí vale
    by = {t.title: t for t in lib.all_tracks()}
    assert by["Tags"].bpm == pytest.approx(155.0, abs=0.01)
    reader = backend.grid_reader(cfg, lib)
    assert reader("Z:/Musica/analizado.mp3").times[0] == pytest.approx(0.32644)
    assert reader("Z:/Musica/importado.mp3") is None    # sin analizar: Phase = 0 no es un dato


def test_vdj_loaded_track_not_in_the_library_yet():
    lib = InMemoryLibrary([], [], {})
    src = VirtualDjSource(AppConfig(), lib, sock=FakeSock(), clock=Clock())
    src.connect()
    src.feed(osc.encode("/vdj/deck/1/get_filepath", "Z:\\Musica\\Nuevo tema.flac"))
    d = src.read().decks[0]
    assert d.track_id and lib.track(d.track_id).title == "Nuevo tema"
    assert src.read().decks[0].track_id == d.track_id and len(lib.all_tracks()) == 1


def test_vdj_without_osc_says_what_to_turn_on(monkeypatch):
    import socket
    from rkbx_practice.live.sources import SourceError
    monkeypatch.setattr(VirtualDjSource, "ANSWER_S", 0.3)
    cfg = AppConfig()
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as vdj:      # un «VirtualDJ» que no contesta
        vdj.bind(("127.0.0.1", 0))
        cfg.dj.virtualdj.osc_port, cfg.dj.virtualdj.reply_port = vdj.getsockname()[1], 0
        with pytest.raises(SourceError, match="oscPort.*Pro"):
            VirtualDjSource(cfg, None).connect()
