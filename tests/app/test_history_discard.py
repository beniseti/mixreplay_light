from rkbx_practice.config import SessionConfig
from rkbx_practice.history.recorder import SessionRecorder, delete_session, list_sessions


def test_delete_session_removes_all_files(tmp_path):
    for name in ("session-20261208-100000.json", "session-20261208-100000.flac",
                 "session-20261208-100000.peaks", "session-20261208-100000.mix.json",
                 "session-20261208-100000-2.json"):
        (tmp_path / name).write_text("{}")
    delete_session(tmp_path / "session-20261208-100000.json")
    assert [p.name for p in tmp_path.iterdir()] == ["session-20261208-100000-2.json"]
    assert len(list_sessions(tmp_path)) == 1


def test_discard_saves_nothing(tmp_path):
    rec = SessionRecorder(tmp_path, None, SessionConfig())
    rec.start("demo")
    (tmp_path / f"{rec.stem}.flac").write_text("x")     # audio a medias
    rec.discard()
    assert not rec.recording
    assert list(tmp_path.iterdir()) == []


def test_tracklist_relative_to_audio():
    from rkbx_practice.history.recorder import build_tracklist, tracklist_text
    a = {"title": "Uno", "artist": "A"}
    b = {"title": "Dos", "artist": "B"}
    c = {"title": "Tres", "artist": None}
    data = {"started_at": "2026-12-08T20:00:00",
            "audio": {"file": "x.flac", "started_at": "2026-12-08T20:00:10"},
            "transitions": [{"start": "2026-12-08T20:05:10", "out": a, "in": b},
                            {"start": "2026-12-08T21:10:15", "out": b, "in": c}]}
    assert tracklist_text(build_tracklist(data)) == "00:00 A - Uno\n05:00 B - Dos\n1:10:05 Tres\n"


def test_tracklist_with_the_track_that_was_already_playing():
    """Sin transiciones, el tema que sonaba al empezar a grabar no se cargó: sale del registro del mezclador."""
    from datetime import datetime
    from rkbx_practice.history.mixer_log import MixerLog
    from rkbx_practice.history.recorder import _opening_track, build_tracklist
    log = MixerLog(2, datetime(2026, 12, 8, 20, 0))
    log.initial = [{"deck": 2, "t": 0.0, "title": "Uno", "artist": "A"}]
    col = {name: i for i, name in enumerate(log.columns)}
    row = [None] * len(log.columns)
    row[col["t"]], row[col["d1_fader"]], row[col["d2_fader"]], row[col["d2_playing"]] = 1.0, 0.0, 1.0, 1
    log.samples = [row]
    data = {"started_at": "2026-12-08T20:00:00.000", "transitions": [],
            "tracks": [{"at": "2026-12-08T20:03:00.000", "deck": 1, "title": "Dos", "artist": "B"}]}
    opening = _opening_track(data, log)
    assert [x["name"] for x in build_tracklist(data, opening)] == ["A - Uno"]
    assert _opening_track(data, None) is None
