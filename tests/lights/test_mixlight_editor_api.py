"""API del editor de secuencias en el PC (editor_api.py)."""

from __future__ import annotations

import json

from rkbx_practice.config import load_config
from rkbx_practice.library.anlz import BeatGridCache
from rkbx_practice.library.memory_library import InMemoryLibrary
from rkbx_practice.library.models import Track
from rkbx_lights.config import ensure_config
from rkbx_lights.editor_api import EditorApi
from rkbx_lights.manager import LightsManager

from tests.lights.test_lights import techno_analysis


class Sender:
    targets = []

    def send(self, *a, **k):
        return True


def make(tmp_path, audio=True):
    cfg = load_config(None)
    ensure_config(cfg)
    cfg.lights.events_dir = str(tmp_path / "lights")
    song = tmp_path / "tema.mp3"
    song.write_bytes(b"ID3fake")
    tracks = [Track.build(id="1", title="Uno", artist="Zeta", bpm=120, key="8A", analysis_path="/a/ANLZ1.DAT",
                          path=str(song) if audio else ""),
              Track.build(id="2", title="Sin análisis", artist="Alfa", bpm=120)]
    lib = InMemoryLibrary(tracks, [], {})
    mgr = LightsManager(cfg, lib, BeatGridCache(), sender=Sender(), analyzer=lambda p: techno_analysis())
    return EditorApi(mgr, lib)


def body(res):
    return json.loads(res[2].decode("utf-8"))


def test_tracks_and_analysis(tmp_path):
    api = make(tmp_path)
    tracks = body(api.handle("GET", "/api/tracks", {}))
    assert [t["id"] for t in tracks] == ["1"] and tracks[0]["camelot"] == "8A" and tracks[0]["has_audio"]
    assert body(api.handle("GET", "/api/tracks", {"q": ["nada"]})) == []
    a = body(api.handle("GET", "/api/analysis/1"))
    assert len(a["beats_ms"]) == 256 and a["sections"] and a["bands"]["low"]
    assert api.handle("GET", "/api/analysis/99")[0] == 404
    assert api.handle("GET", "/api/otra") is None


def test_show_get_put_with_scenes(tmp_path):
    api = make(tmp_path)
    show = body(api.handle("GET", "/api/show/1"))
    assert show["events"] and show["timeline"]
    assert not api.manager.store.path("1").exists()       # GET no guarda
    show["scenes"] = [{"id": "s1", "name": "Golpes", "length_beats": 4,
                       "layers": [{"zones": "even", "steps": [{"at": 0.5, "fx": "flash", "params": {}}]}]}]
    show["clips"] = [{"scene": "s1", "start": 33, "end": 41}]
    res = api.handle("PUT", "/api/show/1", {}, json.dumps(show).encode())
    assert res[0] == 200
    saved = body(res)
    assert [e["beat"] for e in saved["timeline"] if e["source"] == "scene"] == [33.5, 37.5]
    assert api.manager.store.path("1").exists()
    # Un trozo con una subescena que no existe no se guarda
    show["clips"] = [{"scene": "no", "start": 1, "end": 5}]
    assert api.handle("PUT", "/api/show/1", {}, json.dumps(show).encode())[0] == 400
    assert api.handle("PUT", "/api/show/1", {}, b"no es json")[0] == 400
    assert body(api.handle("POST", "/api/show/1/regenerate"))["events"]


def test_scene_library_and_audio(tmp_path):
    api = make(tmp_path)
    assert body(api.handle("GET", "/api/scenes")) == {"scenes": []}
    sc = {"id": "s1", "name": "X", "length_beats": 8, "layers": []}
    assert api.handle("PUT", "/api/scenes", {}, json.dumps({"scenes": [sc]}).encode())[0] == 200
    assert body(api.handle("GET", "/api/scenes"))["scenes"][0]["length_beats"] == 8
    status, ctype, path = api.handle("GET", "/api/audio/1")
    assert status == 200 and ctype == "audio/mpeg" and path.name == "tema.mp3"
    assert make(tmp_path, audio=False).handle("GET", "/api/audio/1")[0] == 404


def test_sessions_with_lights_for_preview(tmp_path):
    api = make(tmp_path)
    hist = tmp_path / "hist"
    hist.mkdir()
    api.manager.cfg.history.dir = str(hist)
    (hist / "session-20261213-200000.json").write_text(json.dumps(
        {"started_at": "2026-12-13T20:00:00", "source": "Mi sesión", "mixer_file": "session-20261213-200000.mix.json",
         "audio": {"file": "session-20261213-200000.flac"}}), encoding="utf-8")
    (hist / "session-20261213-200000.mix.json").write_text(json.dumps(
        {"decks": 2, "columns": ["t"], "samples": [[0]], "lights": {"v": 1, "tracks": {"/a": {"timeline": []}}}}),
        encoding="utf-8")
    (hist / "session-20261213-200000.flac").write_bytes(b"fLaC")
    (hist / "session-20261212-100000.json").write_text(json.dumps({"started_at": "x"}), encoding="utf-8")  # sin luces
    lst = body(api.handle("GET", "/api/sessions"))
    assert [s["id"] for s in lst] == ["session-20261213-200000"] and lst[0]["has_audio"]
    d = body(api.handle("GET", "/api/session/session-20261213-200000"))
    assert d["mix"]["lights"] and d["audio_url"] == "../api/session/session-20261213-200000/audio"
    status, ctype, path = api.handle("GET", "/api/session/session-20261213-200000/audio")
    assert status == 200 and path.name.endswith(".flac")
    for bad in ("../secreto", "session-..", "otra", "session-20261212-100000x"):
        assert api.handle("GET", f"/api/session/{bad}")[0] == 404
