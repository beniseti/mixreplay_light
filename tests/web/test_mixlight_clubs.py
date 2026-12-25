"""Mixlight para clubs (rkbx_cloud.mixlight_clubs): página, petición de presupuesto y panel."""

from __future__ import annotations

import re
from datetime import timedelta
from pathlib import Path

import pytest

pytest.importorskip("fastapi")

from rkbx_cloud import mail, mixlight_clubs, service  # noqa: E402
from rkbx_cloud.db import User, utcnow  # noqa: E402
from rkbx_cloud.mixlight_clubs import ClubRequest  # noqa: E402
from test_mixlight_web import CSRF, login, make_client  # noqa: E402

API = "/mixlight/api/clubs"
ADMIN = "/api/v1/admin/clubs"
FORM = {"mode": "rent", "venue": "Sala Prueba", "city": "Zaragoza", "name": "Ana", "email": "Ana@Example.com",
        "phone": "", "size": "12 × 10 m", "software": "Rekordbox", "dates": "", "message": "Hola\nDos barras"}


@pytest.fixture
def client(tmp_path):
    return make_client(tmp_path)


@pytest.fixture
def sent(monkeypatch):
    out = []
    monkeypatch.setattr(mail, "send", lambda s, to, subject, body, html=None: out.append((to, subject, body)) or True)
    return out


def rows(client):
    with client.app.state.sessionmaker() as db:
        return db.query(ClubRequest).all()


def test_steps_match_the_video():
    root = Path(mixlight_clubs.__file__).parents[1]
    phases = re.search(r"^PHASES = \[([^\]]+)\]", (root / "tools/clubs/cut.py").read_text(encoding="utf-8"), re.M)[1]
    html = (root / "rkbx_cloud/web/mixlight_clubs.html").read_text(encoding="utf-8")
    assert [float(x) for x in phases.split(",")] == [float(t) for t in re.findall(r'data-t="([\d.]+)"', html)]


def test_page_and_links(client):
    """Las cinco fases con su vídeo, comprar o alquilar, y enlaces desde la portada y la tienda."""
    for pre in ("", "/en"):
        html = client.get(f"{pre}/mixlight/clubs/").text
        times = [float(t) for t in re.findall(r'data-t="([\d.]+)"', html)]
        assert len(times) == 5 and times[0] == 0 and times == sorted(times)
        assert {f'value="{m}"' in html for m in mixlight_clubs.MODES} == {True}
        for f in set(re.findall(r'"(/static/guides/[^"?]+)', html)):
            assert client.get(f).status_code == 200, f
        assert f'href="{pre}/mixlight/clubs/"' in client.get(f"{pre}/mixlight/").text
        assert 'href="../clubs/"' in client.get(f"{pre}/mixlight/tienda/").text
    r = client.get("/mixlight/clubs?utm_source=ig", follow_redirects=False)
    assert r.status_code == 301 and r.headers["location"] == "/mixlight/clubs/?utm_source=ig"


def test_request_is_saved_and_mailed_without_an_account(client, sent):
    r = client.post(API, json=FORM)
    assert r.status_code == 200 and r.json() == {"ok": True}
    row, = rows(client)
    assert (row.email, row.mode, row.status, row.phone, row.lang) == ("ana@example.com", "rent", "open", None, "es")
    assert row.message == "Hola\nDos barras"
    (to, subject, body), = sent
    assert to == client.app.state.settings.support_email and "Sala Prueba" in subject and "\n" not in subject
    assert "Alquilar" in body and "ana@example.com" in body and "Dos barras" in body


def test_a_mail_that_fails_does_not_lose_the_request(client, monkeypatch):
    monkeypatch.setattr(mail, "send", lambda *a, **k: False)
    assert client.post(API, json=FORM).status_code == 200 and len(rows(client)) == 1


@pytest.mark.parametrize("change", [{"email": "nada"}, {"venue": "  "}, {"mode": "robar"}, {"name": None}])
def test_wrong_data(client, sent, change):
    assert client.post(API, json=FORM | change).status_code == 400
    assert not rows(client) and not sent


def test_subject_has_no_line_breaks_and_errors_are_translated(client, sent):
    assert client.post(API, json=FORM | {"venue": "Sala\r\nBcc: x@y.es"}).status_code == 200
    assert "\n" not in sent[0][1] and "\r" not in sent[0][1]
    r = client.post(API, json=FORM | {"city": ""}, headers={"x-lang": "en"})
    assert r.json()["error"] == "Fill in your name, email, venue and city"
    assert client.post(API, content=b"[]").status_code == 400
    assert client.post(API, content=b"x" * 30_000).status_code == 413


def test_robots_and_floods(client, sent):
    assert client.post(API, json=FORM | {"website": "http://spam"}).json() == {"ok": True}
    assert not rows(client) and not sent
    codes = [client.post(API, json=FORM).status_code for _ in range(6)]
    assert codes == [200] * 4 + [429] * 2


def test_admin_list_mark_and_delete(client, sent):
    client.post(API, json=FORM)
    assert client.get(ADMIN).status_code == 401
    login(client)
    assert client.get(ADMIN).status_code == 403
    with client.app.state.sessionmaker() as db:
        db.query(User).one().is_admin = True
        db.commit()
    req, = client.get(ADMIN).json()["requests"]
    assert req["venue"] == "Sala Prueba" and client.get("/api/v1/admin/metrics").json()["open_clubs"] == 1
    url = f"{ADMIN}/{req['id']}"
    assert client.post(url, json={"status": "done"}).status_code == 403                     # sin la cabecera CSRF
    assert client.post(url, json={"status": "raro"}, headers=CSRF).status_code == 400
    assert client.post(url, json={"status": "done"}, headers=CSRF).status_code == 200
    assert client.get("/api/v1/admin/metrics").json()["open_clubs"] == 0
    assert client.delete(url, headers=CSRF).status_code == 200 and not rows(client)
    assert client.delete(url, headers=CSRF).status_code == 404


def test_old_requests_are_deleted(client, sent):
    """La política de privacidad dice que se borran al año."""
    client.post(API, json=FORM)
    client.post(API, json=FORM | {"venue": "Antigua"})
    app = client.app
    with app.state.sessionmaker() as db:
        db.query(ClubRequest).filter_by(venue="Antigua").one().created_at = utcnow() - timedelta(days=mixlight_clubs.KEEP_DAYS + 1)
        db.commit()
        assert service.cleanup(app.state.settings, db, app.state.storage)["club_requests"] == 1
    assert [r.venue for r in rows(client)] == ["Sala Prueba"]
