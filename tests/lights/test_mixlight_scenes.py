"""Subescenas: capas de efectos por zonas que se repiten en un trozo del tema."""

from __future__ import annotations

import json

from rkbx_practice.library.anlz import BeatGrid
from rkbx_lights.engine import beat_time
from rkbx_lights.show import LightEvent, LightShow, Scene, SceneClip, SceneLibrary


def scene():
    return Scene.from_dict({"id": "golpes", "name": "Golpes", "length_beats": 4, "layers": [
        {"name": "fondo", "zones": "odd", "steps": [{"at": 0, "fx": "chase", "params": {"color": "rojo"}}]},
        {"name": "golpe", "zones": "even", "steps": [{"at": 0, "fx": "flash", "params": {}},
                                                       {"at": 2.5, "fx": "flash", "params": {"zones": "all"}}]}]})


def show():
    return LightShow("7", "x", events=[
        LightEvent(1, "Intro", "phrase", "wave", {"color": "azul"}),
        LightEvent(9, "Chorus", "phrase", "pulse", {}),
        LightEvent(10, "mío", "manual", "strobe", {}),
        LightEvent(17, "Down", "phrase", "twinkle", {})],
        scenes=[scene()], clips=[SceneClip("golpes", 5, 14, "Mi trozo")])


def test_timeline_expands_clip_and_replaces_auto_events():
    tl = show().timeline()
    beats = [(e.beat, e.fx, e.params.get("zones"), e.source) for e in tl]
    # Automáticos dentro del trozo [5, 14) fuera; el manual se queda
    assert (9, "pulse", None, "phrase") not in beats
    assert (10, "strobe", None, "manual") in beats
    # Repeticiones cada 4 beats: 5, 9, 13 (y 7.5, 11.5; 15.5 queda fuera)
    assert [b for b, fx, z, s in beats if fx == "chase"] == [5, 9, 13]
    assert [b for b, fx, z, s in beats if fx == "flash" and z == "all"] == [7.5, 11.5]
    assert all(z == "even" for b, fx, z, s in beats if fx == "flash" and b in (5, 9, 13))
    # Al acabar, vuelve el fondo automático que tocaba (pulse del Chorus en el beat 9)
    assert (14, "pulse", None, "scene_end") in beats
    assert (17, "twinkle", None, "phrase") in beats


def test_show_roundtrip_and_library(tmp_path):
    s = show()
    d = json.loads(json.dumps(s.to_dict()))
    assert d["scenes"][0]["layers"][1]["steps"][1]["at"] == 2.5
    s2 = LightShow.from_dict(d)
    assert [ (e.beat, e.fx) for e in s2.timeline()] == [(e.beat, e.fx) for e in s.timeline()]
    assert not s2.outdated
    lib = SceneLibrary(tmp_path)
    assert lib.load() == []
    lib.save([scene()])
    assert lib.load()[0].layers[1].zones == "even"
    # Un archivo sin subescenas no cambia de formato
    assert "scenes" not in LightShow("1").to_dict()


def test_fractional_beat_time():
    g = BeatGrid.uniform(120.0, n_beats=8)
    assert beat_time(g, 1) == 0.0
    assert abs(beat_time(g, 2.5) - 0.75) < 1e-9
    assert abs(beat_time(g, 8.5) - 3.75) < 1e-9      # último beat: con el periodo anterior
