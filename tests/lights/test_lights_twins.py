"""Pedido del usuario: si el tema ya tiene archivo de efectos hecho con otro programa, se usa ese."""

from rkbx_practice.library.memory_library import InMemoryLibrary
from rkbx_practice.library.models import Track


class Sender:
    targets = []

    def send(self, *a, **k):
        return True


def _manager(tmp_path, own, analyzer):
    from rkbx_practice.config import load_config
    from rkbx_practice.library.anlz import BeatGridCache
    from rkbx_lights.config import ensure_config
    from rkbx_lights.manager import LightsManager
    cfg = load_config(None)
    ensure_config(cfg)
    cfg.lights.events_dir = str(tmp_path / "l")
    return cfg, LightsManager(cfg, own, BeatGridCache(raw_keys=True, reader=lambda k: None), sender=Sender(),
                              analyzer=analyzer)


def test_serato_track_uses_the_rekordbox_light_show(tmp_path, monkeypatch):
    from rkbx_lights import manager as mgr_mod
    from rkbx_lights.show import LightShow, LightEvent
    from rkbx_lights.twins import TwinFinder
    serato = InMemoryLibrary([Track.build(id="s4:2", title="369 (Fake I.D)", artist="Stretch", bpm=155.0,
                                          path="Users/me/Music/369.wav")], [], {})
    serato.dj_backend = "serato"
    rb_track = Track.build(id="100", title="369 (Fake I.D)", artist="Stretch", bpm=155.0,
                           path="C:/Users/me/Music/369.wav", analysis_path="/PIONEER/USBANLZ/P1/0001/ANLZ0000.DAT")
    rekordbox = InMemoryLibrary([rb_track], [], {})
    cfg, mgr = _manager(tmp_path, serato, analyzer=lambda p: None)
    mgr.twins = TwinFinder(cfg, "serato", {"rekordbox": rekordbox})
    grid = object()
    monkeypatch.setattr("rkbx_practice.library.anlz.read_beat_grid", lambda p: grid)
    mgr.store.save(LightShow("100", "Stretch - 369", [LightEvent(beat=33, label="drop", fx="chase", params={})]))
    track = serato.track("s4:2")
    show = mgr.load_or_generate(track)
    assert show is not None and show.track_id == "100" and show.events[0].fx == "chase"
    assert not (tmp_path / "l" / "s4_2.json").exists() and not (tmp_path / "l" / "s42.json").exists()
    # Los beats son los de la rejilla de Rekordbox: el directo usa esa (la ruta de Serato no tiene unidad)
    assert mgr.grid_now("Users/me/Music/369.wav") is grid
    assert mgr.problems.get("s4:2") is None
    # Desactivado: no se busca en otros programas
    cfg2, other = _manager(tmp_path, serato, analyzer=lambda p: None)
    cfg2.lights.share_between_programs = False
    cfg2.lights.audio_fallback = False
    other.twins = mgr.twins
    assert other.load_or_generate(track) is None
    assert "master.db" not in other.problems["s4:2"]          # fuera de Rekordbox no se habla de master.db
    assert mgr_mod  # noqa


def test_twin_by_title_only_when_unique(tmp_path):
    from rkbx_lights.twins import TwinFinder
    a = Track.build(id="1", title="Uno", artist="A", bpm=120.0)
    b = Track.build(id="2", title="Uno", artist="A", bpm=124.0)
    lib = InMemoryLibrary([a], [], {})
    t = Track.build(id="x", title=" uno ", artist="a", bpm=120.0)
    assert [w.track.id for w in TwinFinder(None, "serato", {"mixxx": lib}).find(t)] == ["1"]
    assert TwinFinder(None, "serato", {"mixxx": InMemoryLibrary([a, b], [], {})}).find(t) == []


def test_repeated_effects_are_simplified():
    """Pedido del usuario: «si hay dos efectos iguales, simplifica y no mandes dos a la vez»."""
    from rkbx_lights.show import BaseTracker, LightEvent, simplify
    alt = {"color": "#f00", "bpm": "live"}
    evs = [LightEvent(1, "Groove", "phrase", "alternate", alt),
           LightEvent(33, "Groove 2", "phrase", "alternate", dict(alt)),        # mismo fondo → fuera
           LightEvent(49, "Golpe", "phrase", "flash", {"dur_ms": 250}),          # encima: no cambia el fondo
           LightEvent(49, "Golpe", "energy", "flash", {"dur_ms": 250}),          # igual en el mismo beat → fuera
           LightEvent(57, "Strobe", "phrase", "strobe", {"dur_ms": 500}),        # pone el fondo en negro
           LightEvent(61, "Vuelve", "phrase", "alternate", dict(alt)),           # hay que volver a ponerlo
           LightEvent(65, "A mano", "manual", "alternate", dict(alt))]           # a mano: se queda
    assert [e.beat for e in simplify(evs)] == [1, 49, 57, 61, 65]
    b = BaseTracker()
    assert not b.repeats("chase", {"beats": 1}) and b.repeats("chase", {"beats": 1, "phase": 0.3})
    assert not b.repeats("chase", {"beats": 1, "zones": "odd"}) and not b.repeats("chase", {"beats": 1})


def test_engine_does_not_send_the_same_effect_twice():
    from rkbx_lights.engine import LightsEngine
    from rkbx_lights.show import LightCommand
    sent = []
    from rkbx_lights.config import LightsConfig
    from rkbx_practice.config import DetectionConfig, MixerConfig
    eng = LightsEngine(LightsConfig(), MixerConfig(), DetectionConfig(), shows=lambda _t: None,
                       grids=lambda _p: None, send=sent.append)
    cmd = LightCommand("wave", {"color": "#00f", "beats": 4})
    assert eng._dispatch(cmd, when=10.0) and not eng._dispatch(LightCommand("wave", dict(cmd.params)), when=10.0)
    assert not eng._dispatch(LightCommand("wave", dict(cmd.params)), when=20.0)   # el fondo ya está
    assert eng._dispatch(LightCommand("flash", {"dur_ms": 80}), when=20.0)
    assert eng._dispatch(LightCommand("flash", {"dur_ms": 80}), when=21.0)        # destellos: cada uno
    assert [c.fx for c in sent] == ["wave", "flash", "flash"]


def test_editor_api_decodes_track_ids_with_colon():
    """Visto en real: los ids de Serato («s4:91») llegan como s4%3A91 y daban 404."""
    from rkbx_lights.editor_api import EditorApi
    api = EditorApi.__new__(EditorApi)
    seen = []
    api._track = lambda tid: seen.append(tid)
    api.handle("GET", "/api/show/s4%3A91")
    assert seen == ["s4:91"]


def test_mixxx_track_without_grid_uses_the_grid_of_the_light_show(tmp_path, monkeypatch):
    """Visto en real: con Mixxx (tema sin analizar allí) las luces se quedaban en «leyendo la rejilla
    de beats»: la rejilla de Rekordbox se guardaba por la ruta y el directo la pide como `mixxx:<id>`."""
    from rkbx_lights.show import LightEvent, LightShow
    from rkbx_lights.twins import TwinFinder
    path = "Z:/Musica/Hey Baby.wav"
    mixxx = InMemoryLibrary([Track.build(id="95", title="Hey Baby", path=path)], [], {})
    mixxx.dj_backend = "mixxx"
    rekordbox = InMemoryLibrary([Track.build(id="100", title="Hey Baby", path=path, bpm=134.0,
                                             analysis_path="/PIONEER/USBANLZ/P1/0001/ANLZ0000.DAT")], [], {})
    cfg, mgr = _manager(tmp_path, mixxx, analyzer=lambda p: None)
    mgr.twins = TwinFinder(cfg, "mixxx", {"rekordbox": rekordbox})
    grid = object()
    monkeypatch.setattr("rkbx_practice.library.anlz.read_beat_grid", lambda p: grid)
    mgr.store.save(LightShow("100", "Hey Baby", [LightEvent(beat=33, label="drop", fx="chase", params={})]))
    assert mgr.load_or_generate(mixxx.track("95")) is not None
    assert mgr.grid_now("mixxx:95") is grid
    # Aunque Mixxx lo analice después: los eventos van en beats de la rejilla de Rekordbox
    mgr.grids._cache["mixxx:95"] = object()
    assert mgr.grid_now("mixxx:95") is grid


def test_mixxx_keeps_the_audio_grid_after_restarting(tmp_path):
    from tests.app.test_audio_analysis import synth_track
    wav = synth_track(tmp_path / "Tema.wav")
    mixxx = InMemoryLibrary([Track.build(id="7", title="Tema", path=str(wav))], [], {})
    mixxx.dj_backend = "mixxx"
    for _ in range(2):                                   # la segunda vez, el archivo ya está guardado
        cfg, mgr = _manager(tmp_path, mixxx, analyzer=lambda p: None)
        cfg.lights.share_between_programs = False
        assert mgr.load_or_generate(mixxx.track("7")) is not None
        assert mgr.grid_now("mixxx:7") is not None


def test_empty_deck_with_the_fader_up_does_not_lead():
    """En Mixxx los faders están arriba al abrir: un deck vacío no puede quitar el mando al que suena."""
    from datetime import datetime
    from rkbx_practice.config import load_config
    from rkbx_practice.state import DeckState, LiveSnapshot
    from rkbx_lights.config import ensure_config
    from rkbx_lights.engine import LightsEngine
    cfg = load_config(None)
    ensure_config(cfg)
    eng = LightsEngine(cfg.lights, cfg.mixer, cfg.detection, shows=lambda t: None, grids=lambda p: None,
                       send=lambda c: True)
    eng.enabled = True
    playing = DeckState(deck=1, track_path="mixxx:95", track_id="95", bpm=150.0, position_s=10.0, fader=1.0,
                        playing=True)
    empty = [DeckState(deck=n, fader=1.0, eq_low=1.0) for n in (2, 3, 4)]
    for k in range(3):
        eng.update(LiveSnapshot(k * 0.02, datetime.now(), (playing, *empty)))
    assert eng.lead_deck == 1
