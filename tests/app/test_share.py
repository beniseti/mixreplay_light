from rkbx_practice import share


def _data(**kw):
    return {"started_at": "2026-12-08T20:00:00", "name": "Viernes", "audio": {"file": None},
            "tracks": [], "transitions": [
                {"start": "2026-12-08T20:05:00", "out": {"title": "Uno", "artist": "A"},
                 "in": {"title": "Dos", "artist": "B"}}], **kw}


def test_description_has_tracklist_and_site():
    d = share.description(_data())
    assert "Viernes" in d and "00:00 A - Uno" in d and "05:00 B - Dos" in d and "mixreplay.com" in d


def test_social_links_use_published_url():
    data = _data(published_url="https://soundcloud.com/dj/viernes")
    assert "soundcloud.com%2Fdj%2Fviernes" in share.x_url(data)
    assert "soundcloud.com%2Fdj%2Fviernes" in share.facebook_url(data)
    assert share.share_url(_data()) == share.SITE
