"""Mixlight, fase 1: requisitos (posición y fader), análisis dentro de la sesión y sesión pregrabada."""

from __future__ import annotations

import json
from datetime import datetime, timedelta

from rkbx_practice.state import ConnectionMode, ConnectionStatus
from rkbx_lights import requirements as req
from rkbx_lights.analysis import analysis_from_dict, analysis_to_dict
from rkbx_lights.replay import SessionReplay, session_lights_block
from rkbx_lights.show import generate_show

from tests.lights.test_lights import techno_analysis


def full(deck_fields):
    return ConnectionStatus(ConnectionMode.FULL, "7.3.0", "ok", deck_fields=deck_fields)


BOTH = ("bpm", "fader", "position", "track_path")


def test_requirements_states():
    assert req.check(None).state == req.WAITING
    assert req.check(ConnectionStatus(ConnectionMode.DISCONNECTED)).state == req.WAITING
    calib = req.check(ConnectionStatus(ConnectionMode.LIMITED, "7.9.1"))
    assert calib.state == req.CALIBRATE and "7.9.1" in calib.message and not calib.live_allowed
    # Fuente que no declara sus datos (demo, otros programas): se supone completa
    assert req.check(ConnectionStatus(ConnectionMode.FULL)).state == req.OK
    assert req.check(full(((1, BOTH), (2, BOTH)))).live_allowed
    # Sin posición en el deck 2: solo un deck útil → acceso limitado
    lim = req.check(full(((1, BOTH), (2, ("bpm", "fader", "track_path")))))
    assert lim.state == req.LIMITED and lim.missing == ("deck 2: posición",)
    # Con 4 decks basta con dos completos
    four = req.check(full(((1, BOTH), (2, BOTH), (3, ("bpm",)), (4, ()))))
    assert four.state == req.OK and "deck 3: fader" in four.missing


def test_requirements_disabled_fields():
    st = full(((1, BOTH), (2, BOTH)))
    r = req.check(st, disabled=("deck2.fader", "deck1.eq_low"))
    assert r.state == req.LIMITED and r.missing == ("deck 2: fader",)


def test_analysis_roundtrip_keeps_show():
    a = techno_analysis()
    d = json.loads(json.dumps(analysis_to_dict(a)))
    b = analysis_from_dict(d)
    assert b is not None and len(b.grid.times) == len(a.grid.times)
    assert [s.role for s in b.sections] == [s.role for s in a.sections]
    ev_a = [(e.beat, e.fx) for e in generate_show("1", "x", a).events]
    ev_b = [(e.beat, e.fx) for e in generate_show("1", "x", b).events]
    assert ev_a == ev_b
    assert analysis_from_dict({"beats_ms": "roto"}) is None


def _session(analysis):
    started = "2026-12-13T20:00:00.000"
    session = {"started_at": started, "tracks": [
        {"at": "2026-12-13T20:00:01.000", "deck": 1, "id": "11", "title": "Uno", "anlz_path": "/a/ANLZ1.DAT"},
        {"at": "2026-12-13T20:00:20.000", "deck": 2, "id": "22", "title": "Dos", "anlz_path": "/a/ANLZ2.DAT"}]}
    cols = ["t", "d1_fader", "d1_playing", "d1_pos", "d1_bpm", "d2_fader", "d2_playing", "d2_pos", "d2_bpm"]
    samples = [[0.0, 1.0, 1, 10.0, 120.0, 0.0, 0, 0.0, 120.0],
               [2.0, 1.0, 1, 12.0, 120.0, 0.0, 0, 0.0, 120.0],
               [30.0, 0.0, 1, 40.0, 120.0, 1.0, 1, 5.0, 120.0]]
    block = session_lights_block(session["tracks"], lambda p: analysis)
    mix = {"format_version": 3, "started_at": started, "decks": 2, "columns": cols,
           "samples": samples, "lights": block}
    return session, mix


def test_session_lights_block_and_replay():
    a = techno_analysis()
    session, mix = _session(a)
    assert set(mix["lights"]["tracks"]) == {"/a/ANLZ1.DAT", "/a/ANLZ2.DAT"}
    assert mix["lights"]["tracks"]["/a/ANLZ1.DAT"]["timeline"]          # lo que se disparó, para la web
    rp = SessionReplay(json.loads(json.dumps(session)), json.loads(json.dumps(mix)))
    assert rp.playable and rp.duration == 30.0
    s = rp.snapshot_at(1.0)
    d1 = s.deck(1)
    assert d1.track_id == "11" and d1.fader == 1.0 and abs(d1.position_s - 11.0) < 1e-6
    assert s.deck(2).track_id is None                   # el deck 2 aún no tiene tema
    s = rp.snapshot_at(10.0)                            # entre muestras lejanas, sonando: avanza
    assert abs(s.deck(1).position_s - 20.0) < 1e-6
    s = rp.snapshot_at(31.0)
    assert s.deck(2).track_id == "22" and s.deck(2).fader == 1.0 and s.deck(1).fader == 0.0
    assert s.wall == datetime(2026, 12, 13, 20, 0, 31)
    assert rp.show("11") is not None and rp.grid("/a/ANLZ1.DAT") is not None
    assert abs(rp.track_bpm("22") - 120.0) < 0.01


def test_replay_drives_engine():
    """La sesión pregrabada mueve el motor de luces de siempre: se envían efectos."""
    from rkbx_practice.config import load_config
    from rkbx_lights.config import ensure_config
    from rkbx_lights.engine import LightsEngine
    a = techno_analysis()
    session, mix = _session(a)
    rp = SessionReplay(session, mix)
    cfg = load_config(None)
    ensure_config(cfg)
    sent = []
    eng = LightsEngine(cfg.lights, cfg.mixer, cfg.detection, shows=rp.show, grids=rp.grid,
                       send=sent.append, track_bpm=rp.track_bpm)
    eng.enabled = True
    t = 0.0
    while t < 30.0:
        eng.update(rp.snapshot_at(t))
        t += 0.05
    assert eng.lead_deck == 1 and sent


def test_recorder_mix_extras(tmp_path):
    from rkbx_practice.config import SessionConfig
    from rkbx_practice.history.recorder import SessionRecorder
    rec = SessionRecorder(tmp_path, None, SessionConfig(), decks=2)
    rec.mix_extras["lights"] = lambda tracks: {"v": 1, "n": len(tracks)}
    rec.mix_extras["roto"] = lambda tracks: 1 / 0          # un complemento roto no impide guardar
    rec.start("prueba")

    class Snap:
        wall = datetime.now()
        decks = ()
        mixer = None

        def deck(self, n):
            return None
    rec.sample(Snap())
    path = rec.stop([])
    data = json.loads(path.read_text(encoding="utf-8"))
    mix = json.loads((path.parent / data["mixer_file"]).read_text(encoding="utf-8"))
    assert mix["lights"] == {"v": 1, "n": 0}


def test_addon_blocks_live_without_requirements():
    from rkbx_practice.app import PracticeController
    from rkbx_practice.config import load_config
    from rkbx_practice.library.memory_library import InMemoryLibrary
    cfg = load_config(None)
    ctl = PracticeController(cfg, InMemoryLibrary([], [], {}))
    ext = ctl.extensions.get("lights")
    if ext is None:
        import pytest
        pytest.skip("complemento de luces desactivado")
    assert "lights" in ctl.recorder.mix_extras
    for hook in ctl.status_hooks:
        hook(full(((1, ("bpm", "track_path")), (2, ("bpm", "track_path")))))
    assert ctl.lights_requirement.state == req.LIMITED
    for hook in ctl.status_hooks:
        hook(ConnectionStatus(ConnectionMode.LIMITED, "7.9.9"))
    assert ctl.lights_requirement.state == req.CALIBRATE


def test_mic_mode_when_limited():
    """Acceso limitado → las placas siguen el micrófono («mic on»); con posición y fader, «auto»."""
    from rkbx_practice.app import PracticeController
    from rkbx_practice.config import load_config
    from rkbx_practice.library.memory_library import InMemoryLibrary
    cfg = load_config(None)
    ctl = PracticeController(cfg, InMemoryLibrary([], [], {}))
    ext = ctl.extensions.get("lights")
    if ext is None:
        import pytest
        pytest.skip("complemento de luces desactivado")
    sent = []

    class Sender:
        def send(self, cmd, group=None):
            sent.append(json.loads(cmd.to_json()))
            return True

    ctl.lights.sender = Sender()
    ctl.lights.engine.enabled = True
    for hook in ctl.status_hooks:
        hook(full(((1, ("bpm",)), (2, ("bpm",)))))
    ext.on_snapshot(None)
    ext.on_snapshot(None)                     # no se repite enseguida
    mics = [c for c in sent if c.get("fx") == "mic"]
    assert mics == [{"fx": "mic", "mode": "on"}]
    assert "micrófono" in ctl.lights.engine.status
    for hook in ctl.status_hooks:
        hook(full(((1, BOTH), (2, BOTH))))
    sent.clear()
    try:
        ext.on_snapshot(None)
    except Exception:  # noqa: BLE001  (el motor con una lectura vacía; aquí solo importa el modo)
        pass
    assert [c for c in sent if c.get("fx") == "mic"] == [{"fx": "mic", "mode": "auto"}]


def test_load_demo_downloads_and_caches(tmp_path, monkeypatch):
    import io
    from rkbx_practice.config import load_config
    from rkbx_lights import demo_session
    from rkbx_lights.config import ensure_config
    cfg = load_config(None)
    ensure_config(cfg)
    cfg.cloud.url = "https://ejemplo.test"
    monkeypatch.setattr(demo_session, "cache_dir", lambda _cfg: tmp_path / "demo")
    session, mix = _session(techno_analysis())
    answers = {"/api/v1/demo": {"available": True, "url": "/demo/"},
               "/demo/api/sessions": [{"id": "abc"}],
               "/demo/api/session/abc": session, "/demo/mixer/abc": mix}
    seen = []

    class Resp(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def opener(req, timeout=0):
        path = req.full_url.replace("https://ejemplo.test", "")
        seen.append(path)
        return Resp(json.dumps(answers[path]).encode())
    rp = demo_session.load_demo(cfg, opener)
    assert rp.playable and seen[-1] == "/demo/mixer/abc"

    def offline(req, timeout=0):
        raise OSError("sin red")
    assert demo_session.load_demo(cfg, offline).playable      # copia guardada
    monkeypatch.setattr(demo_session, "cache_dir", lambda _cfg: tmp_path / "vacia")
    import pytest
    with pytest.raises(RuntimeError):
        demo_session.load_demo(cfg, offline)


def test_requirements_follow_dj_software_capabilities():
    from rkbx_practice.dj.base import Capabilities
    st = ConnectionStatus(ConnectionMode.FULL, None, "ok", software="Serato DJ")
    r = req.check(st, capabilities=Capabilities(position=False))
    assert r.state == req.LIMITED and "Serato DJ" in r.message and r.missing == ("Serato DJ: posición",)
    assert req.check(st, capabilities=Capabilities()).state == req.OK          # Mixxx, VirtualDJ


def test_tracks_loaded_before_recording(tmp_path):
    """El tema que ya estaba en un deck al empezar a grabar también lleva sus datos (sin ser una carga)."""
    from rkbx_practice.config import SessionConfig
    from rkbx_practice.events import TrackLoaded
    from rkbx_practice.history.recorder import SessionRecorder
    from rkbx_practice.state import DeckState, LiveSnapshot, MixerState
    a = techno_analysis()
    rec = SessionRecorder(tmp_path, None, SessionConfig(), decks=2)
    rec.mix_extras["lights"] = lambda tracks: session_lights_block(tracks, lambda p: a)
    rec.start("prueba")
    t0 = rec.mixer.started

    def snap(s, path2):
        return LiveSnapshot(s, t0 + timedelta(seconds=s), (
            DeckState(1, track_path="/a/ANLZ1.DAT", track_id="11", bpm=120.0, position_s=s, fader=1.0, playing=True),
            DeckState(2, track_path=path2, fader=0.0)), MixerState())
    rec.sample(snap(0.1, None))
    rec.handle([TrackLoaded(2, "22", "/a/ANLZ2.DAT", t0 + timedelta(seconds=1), 1.0)])
    rec.sample(snap(2.0, "/a/ANLZ2.DAT"))
    path = rec.stop([])
    data = json.loads(path.read_text(encoding="utf-8"))
    mix = json.loads((path.parent / data["mixer_file"]).read_text(encoding="utf-8"))
    assert [(x["deck"], x["id"]) for x in mix["initial"]] == [(1, "11")]
    assert [x["deck"] for x in data["tracks"]] == [2]
    assert set(mix["lights"]["tracks"]) == {"/a/ANLZ1.DAT", "/a/ANLZ2.DAT"}
    assert SessionReplay(data, mix).snapshot_at(0.5).deck(1).track_id == "11"
