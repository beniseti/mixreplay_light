"""Temas cargados desde el disco, o analizados, con la app ya abierta."""

import time
from dataclasses import replace
from datetime import datetime, timedelta
from pathlib import Path

from rkbx_practice.config import AppConfig, LibraryConfig, SessionConfig
from rkbx_practice.events import TrackLoaded, TransitionEvent
from rkbx_practice.history import SessionRecorder, load_session
from rkbx_practice.library import rekordbox_db
from rkbx_practice.library.anlz import BeatGridCache
from rkbx_practice.library.late import LateTracks
from rkbx_practice.library.models import Track
from rkbx_practice.live import LivePipeline, SnapshotEnricher
from rkbx_practice.memory.deck_reader import ReadResult
from rkbx_practice.state import DeckControls, DeckState, MixerState

NEW = "C:/x/share/PIONEER/USBANLZ/2e9/new/ANLZ0000.DAT"
TRACK = Track.build(id="new", title="Be My Lover", bpm=14500, key="Dbm", path="C:/m/b.m4a",
                    analysis_path="/PIONEER/USBANLZ/2e9/new/ANLZ0000.DAT")
RAW = replace(TRACK, bpm=None, key_raw=None, camelot=None)


def wait(cond):
    end = time.monotonic() + 5
    while not cond() and time.monotonic() < end:
        time.sleep(0.005)
    assert cond()


def rr(*decks):
    return ReadResult(tuple(decks), MixerState(), [], 1)


def loads(events):
    return [e for e in events if isinstance(e, TrackLoaded)]


def test_a_track_loaded_from_disk_is_found_and_counts_once(library):
    answers = [None, RawError(), RAW, TRACK]          # aún no está, base ocupada, sin analizar, analizado
    found = []

    def lookup(path):
        a = answers.pop(0)
        if isinstance(a, Exception):
            raise a
        return a

    late = LateTracks(library, lookup, lambda t, p: found.append((t, p)), delays=[0.01] * 8)
    e, p = SnapshotEnricher(library, late=late), LivePipeline(AppConfig())
    p.process(e.enrich(rr(DeckState(1)), 0))
    late.request, ask = (lambda path: asked.append(path)), late.request
    asked = []
    deck = DeckState(1, track_path=NEW, bpm=145.0, position_s=1.0)
    first = loads(p.process(e.enrich(rr(deck), 1.0)) + p.process(e.enrich(rr(deck), 1.5)))
    assert [x.track_id for x in first] == [None] and asked == [NEW]      # se pide una vez, no en cada lectura
    ask(NEW)
    wait(lambda: not late.searching(NEW))
    assert found == [(RAW, NEW), (TRACK, NEW)] and not answers
    after = loads(p.process(e.enrich(rr(deck.with_(position_s=1.52)), 1.52)))
    assert [(x.track_id, x.at, x.found_later) for x in after] == [("new", first[0].at, True)]
    assert not loads(p.process(e.enrich(rr(deck), 3.0)))


class RawError(RuntimeError):
    pass


def test_a_track_already_loaded_when_connecting_is_not_struck_when_found(library):
    e, p = SnapshotEnricher(library), LivePipeline(AppConfig())
    deck = DeckState(1, track_path=NEW, bpm=145.0)
    p.process(e.enrich(rr(deck), 0))
    library.update_track(TRACK)
    s = e.enrich(rr(deck), 1)
    assert s.decks[0].track_id == "new"
    assert not loads(p.process(s) + p.process(e.enrich(rr(deck), 2)))


def test_a_track_being_analysed_is_not_an_empty_deck(library):
    asked = []

    class Late:
        request = staticmethod(asked.append)
    library.update_track(RAW)
    e = SnapshotEnricher(library, late=Late())
    loaded, empty = DeckControls(status=2), DeckControls(status=0)
    assert e.enrich(rr(DeckState(1, track_path=NEW, controls=loaded)), 0).decks[0].track_id == "new"
    assert e.enrich(rr(DeckState(1, track_path=NEW, controls=loaded, bpm=145.0)), 1).decks[0].track_id == "new"
    assert asked == [NEW, NEW]                        # al cargarlo y al llegar su BPM
    assert e.enrich(rr(DeckState(1, track_path=NEW, controls=empty)), 2).decks[0].track_path is None
    library.update_track(TRACK)                       # ya tiene BPM: sin BPM en el deck, la ruta es la del anterior
    assert e.enrich(rr(DeckState(1, track_path=NEW, controls=loaded)), 3).decks[0].track_path is None


def test_gives_up_after_its_attempts(library):
    tries = []
    late = LateTracks(library, tries.append, delays=[0, 0, 0])
    late.request(NEW)
    wait(lambda: not late.searching(NEW))
    assert len(tries) == 3


def test_the_grid_is_read_again_once_analysed():
    answers = [None, "rejilla"]
    grids = BeatGridCache(reader=lambda p: answers.pop(0), raw_keys=True)
    assert grids.get(NEW) is None
    grids.forget_missing(NEW)
    assert grids.get(NEW) == "rejilla"
    grids.forget_missing(NEW)
    assert grids.get(NEW) == "rejilla"                # la que ya se leyó no se tira


def test_the_recording_gets_the_track_found_later(library, tmp_path):
    rec = SessionRecorder(tmp_path, library, SessionConfig(), decks=2)
    rec.start(None)
    t = datetime.now()
    known = library.track("1001")
    load = TrackLoaded(2, None, NEW, t, 1.0)
    rec.handle([TrackLoaded(1, "1001", known.analysis_path, t, 0.0), load,
                TransitionEvent(1, 2, "1001", None, 124.0, 145.0, t + timedelta(seconds=2), t + timedelta(seconds=9), 2, 9)])
    library.update_track(TRACK)
    rec.handle([replace(load, track_id="new", found_later=True)])
    data = load_session(rec.stop())
    assert [x["title"] for x in data["tracks"]] == [known.title, "Be My Lover"]
    tr = data["transitions"][0]
    assert tr["in"]["title"] == "Be My Lover" and tr["in"]["bpm"] == 145.0 and tr["compatibility"] is not None
    assert data["tracklist"][-1]["name"] == "Be My Lover"


def test_reads_one_track_from_a_copy(tmp_path, monkeypatch):
    from types import SimpleNamespace as NS
    (tmp_path / "master.db").write_bytes(b"x")
    asked = []

    class DB:
        def __init__(self, path, db_dir):
            assert path != str(tmp_path / "master.db")
            self.session = NS(rollback=lambda: None)

        def get_content(self, **kw):
            asked.append(kw)
            return [NS(**{"ID": 9, "Title": "T", "FolderPath": "C:/t.mp3", "BPM": 14500, "KeyName": "Dbm", "Length": 1, **kw})]

        def close(self):
            pass

    monkeypatch.setattr(rekordbox_db, "_import_pyrekordbox", lambda: DB)
    cfg = LibraryConfig(master_db_path=str(tmp_path / "master.db"))
    t = rekordbox_db.read_track(cfg, NEW.replace("/", "\\").replace(".DAT", ".EXT"))
    assert t.id == "9" and t.bpm == 145.0
    assert asked == [{"AnalysisDataPath": "/PIONEER/USBANLZ/2e9/new/ANLZ0000.DAT"}]
    asked.clear()
    assert rekordbox_db.read_track(cfg, "C:\\t.mp3").id == "9" and asked == [{"FolderPath": "C:/t.mp3"}]


def test_a_track_loaded_without_analysis_is_known_by_its_file(library):
    """Rekordbox deja vacía su ruta de análisis en el deck, también después de analizarlo."""
    asked = []

    class Late:
        request = staticmethod(asked.append)
    e, p = SnapshotEnricher(library, late=Late()), LivePipeline(AppConfig())
    empty = DeckState(1, file_path=TRACK.path, controls=DeckControls(status=0))
    p.process(e.enrich(rr(empty), 0))
    assert e.enrich(rr(empty), 0.1).decks[0].track_path is None             # lo que queda al vaciar el deck
    raw = empty.with_(controls=DeckControls(status=3))
    done = raw.with_(bpm=145.0)
    got = []
    for i, d in enumerate([raw, raw, done, done]):
        s = e.enrich(rr(d), 1.0 + i)
        assert s.decks[0].track_path == TRACK.path
        got += loads(p.process(s))
    assert [x.track_id for x in got] == [None] and asked == [TRACK.path] * 2
    library.share_dir = Path("C:/x/share")
    library.update_track(TRACK)
    s = e.enrich(rr(done), 6)
    assert (s.decks[0].track_id, s.decks[0].track_path) == ("new", NEW)
    found = loads(p.process(s) + p.process(e.enrich(rr(done), 7)))
    assert [(x.track_id, x.track_path, x.found_later) for x in found] == [("new", NEW, True)]
    assert e.enrich(rr(raw), 8).decks[0].track_id == "new"                  # su BPM llega antes a la biblioteca


def test_the_recording_gets_the_analysis_path_too(library, tmp_path):
    rec = SessionRecorder(tmp_path, library, SessionConfig(), decks=2)
    rec.start(None)
    rec.handle([TrackLoaded(1, None, TRACK.path, datetime.now(), 0.0)])
    library.share_dir = Path("C:/x/share")
    library.update_track(TRACK)
    load = load_session(rec.stop())["tracks"][0]
    assert (load["title"], load["anlz_path"]) == ("Be My Lover", NEW)
