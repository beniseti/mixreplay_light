"""Academias (rkbx_cloud.academies): entrar con código, plan incluido, qué ve el profesor, notas y panel."""

from __future__ import annotations

import json
from datetime import timedelta

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("sqlalchemy")
pytest.importorskip("httpx")

from fastapi.testclient import TestClient  # noqa: E402

from rkbx_cloud import mail, service  # noqa: E402
from rkbx_cloud.app import create_app  # noqa: E402
from rkbx_cloud.db import Academy, AcademyMember, AcademyRequest, CloudSession, SessionNote, User, utcnow  # noqa: E402
from test_cloud import H, app_token, make_settings, register, upload  # noqa: E402

A = "/api/v1/academy"
ADMIN = "/api/v1/admin/academies"


class Web:
    """Un servidor y un navegador por persona."""

    def __init__(self, tmp_path):
        self.app = create_app(make_settings(tmp_path))
        self.boss = self.person("admin@example.com")
        with self.db() as db:
            db.query(User).one().is_admin = True
            db.commit()
        self.owner = self.person("escuela@example.com")

    def db(self):
        return self.app.state.sessionmaker()

    def person(self, email):
        c = TestClient(self.app)
        c.headers["X-Requested-With"] = "rkbx"
        register(c, email)
        return c

    def activate(self, **kw):
        r = self.boss.post(ADMIN, json={"email": "escuela@example.com", "name": "Escuela Norte", "plan": "normal", "seats": 2} | kw)
        assert r.status_code == 200, r.text
        return r.json()["academies"][0]

    def join(self, c, code, name="Marta"):
        return c.post(f"{A}/join", json={"code": code, "name": name})


@pytest.fixture
def web(tmp_path):
    return Web(tmp_path)


@pytest.fixture
def sent(monkeypatch):
    out = []
    monkeypatch.setattr(mail, "send", lambda s, to, subject, body, html=None: out.append((to, subject, body)) or True)
    return out


def put(c, email, stem="session-20261206-210000"):
    r = upload(c, app_token(c, email), stem=stem)
    assert r.status_code == 200, r.text
    return r.json()["id"]


def test_join_gives_the_plan_and_leaving_takes_it_back(web):
    a = web.activate()
    marta = web.person("marta@example.com")
    assert marta.get(A).json() == {"academy": None} and marta.get("/api/v1/me").json()["plan"] == "free"
    assert web.join(marta, "ACAD-NADA-NADA").status_code == 404
    assert web.join(marta, a["code"], " ").status_code == 400
    r = web.join(marta, a["code"].lower())
    assert r.status_code == 200 and r.json()["academy"]["role"] == "student" and "code" not in r.json()["academy"]
    me = marta.get("/api/v1/me").json()
    assert me["plan"] == "normal" and me["academy"] == {"name": "Escuela Norte", "role": "student", "active": True}
    assert web.join(marta, a["code"]).status_code == 409
    assert web.owner.get("/api/v1/me").json()["plan"] == "normal"
    assert marta.post(f"{A}/leave").status_code == 200 and marta.get("/api/v1/me").json()["plan"] == "free"
    assert web.owner.post(f"{A}/leave").status_code == 409


def test_the_academy_never_lowers_a_better_plan(web):
    a = web.activate()
    pro = web.person("pro@example.com")
    with web.db() as db:
        u = db.query(User).filter_by(email="pro@example.com").one()
        u.promo_plan, u.promo_until = "pro", utcnow() + timedelta(days=30)
        db.commit()
    web.join(pro, a["code"])
    assert pro.get("/api/v1/me").json()["plan"] == "pro"


def test_seats_count_students_and_teachers(web):
    a = web.activate()
    people = [web.person(f"a{i}@example.com") for i in range(3)]
    assert [web.join(p, a["code"], f"A{i}").status_code for i, p in enumerate(people)] == [200, 200, 409]
    m = web.owner.get(A).json()["academy"]
    assert (m["used_seats"], m["seats"]) == (2, 2)
    first = next(x for x in m["members"] if x["name"] == "A0")
    assert web.owner.post(f"{A}/members/{first['id']}", json={"role": "teacher"}).json()["academy"]["used_seats"] == 2
    assert web.owner.delete(f"{A}/members/{first['id']}").status_code == 200
    assert web.join(people[2], a["code"], "A2").status_code == 200


def test_expired_or_stopped_academy(web):
    a = web.activate(until=(utcnow() - timedelta(days=3)).date().isoformat())
    marta = web.person("marta@example.com")
    assert web.join(marta, a["code"]).status_code == 403
    today = utcnow().date().isoformat()
    row = web.boss.post(f"{ADMIN}/{a['id']}", json={"until": today}).json()["academies"][0]
    assert row["live"] and row["until"] == today                                       # el último día cuenta entero
    assert web.join(marta, a["code"]).status_code == 200
    sid = put(marta, "marta@example.com")
    member = web.owner.get(A).json()["academy"]["members"][1]["id"]
    assert web.owner.get(f"/academia/alumno/{member}/api/session/{sid}").status_code == 200
    web.boss.post(f"{ADMIN}/{a['id']}", json={"active": False})
    assert marta.get("/api/v1/me").json()["plan"] == "free"
    assert web.owner.get(f"/academia/alumno/{member}/api/session/{sid}").status_code == 403
    assert "members" not in web.owner.get(A).json()["academy"]


def test_teacher_sees_only_what_was_uploaded_after_joining(web):
    a = web.activate()
    marta, other = web.person("marta@example.com"), web.person("otro@example.com")
    old = put(marta, "marta@example.com", "session-20261201-210000")
    web.join(marta, a["code"])
    new = put(marta, "marta@example.com", "session-20261206-210000")
    m = web.owner.get(A).json()["academy"]["members"][1]
    assert (m["sessions"], m["pending"], m["name"]) == (1, 1, "Marta")
    base = m["url"]
    page = web.owner.get(base)
    assert page.status_code == 200 and "Sesiones de Marta" in page.text and "noindex" in page.headers["x-robots-tag"]
    assert page.headers["cache-control"] == "no-store"
    listed = web.owner.get(base + "api/sessions").json()
    assert [x["id"] for x in listed] == [new] and listed[0]["notes"] and "can_summary" not in listed[0]
    for path in (f"api/session/{new}", f"audio/{new}", f"peaks/{new}", f"mixer/{new}", f"api/notes/{new}"):
        assert web.owner.get(base + path).status_code == 200, path
        assert web.owner.get(base + path.replace(new, old)).status_code == 404, path
        assert marta.get(base + path).status_code == 403                                 # una alumna no es profesora
        assert other.get(base + path).status_code == 403
        assert TestClient(web.app).get(base + path).status_code == 401
    # nada de descargar, compartir ni borrar lo de un alumno
    assert web.owner.get(f"/api/v1/sessions/{new}/download/audio").status_code == 404
    assert web.owner.post(f"/api/v1/sessions/{new}/share").status_code == 404
    assert web.owner.delete(f"/api/v1/sessions/{new}").status_code == 404
    assert web.owner.get(f"/r/api/session/{new}").status_code == 404
    with web.db() as db:                                                                  # retirada en revisión
        db.get(CloudSession, new).blocked_at = utcnow()
        db.commit()
    assert web.owner.get(base + f"api/session/{new}").status_code == 404
    marta.post(f"{A}/leave")
    assert web.owner.get(base).status_code == 404


def test_a_teacher_of_another_academy_gets_nothing(web):
    a = web.activate()
    marta, rival = web.person("marta@example.com"), web.person("rival@example.com")
    web.join(marta, a["code"])
    sid = put(marta, "marta@example.com")
    base = web.owner.get(A).json()["academy"]["members"][1]["url"]
    web.boss.post(ADMIN, json={"email": "rival@example.com", "name": "Rival", "plan": "pro", "seats": 5})
    assert rival.get(A).json()["academy"]["role"] == "owner"
    assert rival.get(base).status_code == 404 and rival.get(base + f"audio/{sid}").status_code == 404
    assert rival.delete(f"{A}/members/{base.split('/')[-2]}").status_code == 404


def test_teachers_do_not_see_each_other_and_only_the_owner_manages(web):
    a = web.activate()
    ana, marta = web.person("ana@example.com"), web.person("marta@example.com")
    web.join(ana, a["code"], "Ana"), web.join(marta, a["code"])
    members = {m["name"]: m for m in web.owner.get(A).json()["academy"]["members"]}
    ana_id, marta_id = members["Ana"]["id"], members["Marta"]["id"]
    assert ana.post(f"{A}/members/{ana_id}", json={"role": "teacher"}).status_code == 403
    web.owner.post(f"{A}/members/{ana_id}", json={"role": "teacher"})
    assert web.owner.get(f"/academia/alumno/{ana_id}/").status_code == 404
    assert ana.get(f"/academia/alumno/{marta_id}/").status_code == 200
    assert ana.post(f"{A}/code").status_code == 403
    assert ana.post(f"{A}/members/{marta_id}", json={"role": "teacher"}).status_code == 403
    assert ana.delete(f"{A}/members/{members['']['id']}").status_code == 403                # a quien la gestiona
    new = web.owner.post(f"{A}/code").json()["academy"]["code"]
    assert new != a["code"] and web.join(web.person("tarde@example.com"), a["code"]).status_code == 404


def test_notes(web, sent):
    a = web.activate()
    marta = web.person("marta@example.com")
    web.join(marta, a["code"])
    sid = put(marta, "marta@example.com")
    base = web.owner.get(A).json()["academy"]["members"][1]["url"]
    sent.clear()
    r = web.owner.post(f"{base}api/notes/{sid}", json={"t": 62.5, "text": "  Quita los graves antes  "})
    assert r.status_code == 200
    n, = r.json()
    assert (n["t"], n["text"], n["mine"], n["by_teacher"], n["author"]) == (62.5, "Quita los graves antes", True, True, "Profesor")
    web.owner.post(f"{base}api/notes/{sid}", json={"t": 10, "text": "Buen comienzo"})
    (to, subject, body), = sent                                                            # un aviso, no uno por nota
    assert to == "marta@example.com" and f"/r/?s={sid}" in body and "graves" not in body
    marta.post(f"/r/api/notes/{sid}", json={"t": 70, "text": "Vale"})
    assert len(sent) == 1
    seen = marta.get(f"/r/api/notes/{sid}").json()
    assert [(x["t"], x["mine"], x["author"]) for x in seen] == [(10, False, "Profesor"), (62.5, False, "Profesor"), (70, True, "Marta")]
    assert marta.get("/api/v1/sessions").json()["sessions"][0]["notes"] == 3
    assert web.owner.get(A).json()["academy"]["members"][1]["pending"] == 0
    # cada uno borra solo las suyas
    assert marta.delete(f"/r/api/notes/{sid}/{n['id']}").status_code == 404
    assert len(web.owner.delete(f"{base}api/notes/{sid}/{n['id']}").json()) == 2
    for bad in ({"t": 5, "text": " "}, {"t": -1, "text": "x"}, {"t": 1e9, "text": "x"}, {"t": "nan", "text": "x"}, {"text": "x"}):
        assert marta.post(f"/r/api/notes/{sid}", json=bad).status_code == 400, bad
    del marta.headers["X-Requested-With"]
    assert marta.post(f"/r/api/notes/{sid}", json={"t": 1, "text": "x"}).status_code == 403          # CSRF
    # nunca salen en el enlace público
    token = marta.post(f"/api/v1/sessions/{sid}/share", headers=H).json()["share"]["url"].rstrip("/").split("/")[-1]
    public = TestClient(web.app).get(f"/s/{token}/api/sessions").json()
    assert "notes" not in public[0] and TestClient(web.app).get(f"/s/{token}/api/notes/{sid}").status_code == 404
    out = marta.get("/api/v1/account/export").json()
    assert out["academy"]["name"] == "Escuela Norte" and len(out["notes"]) == 2


def test_deleting_accounts_and_sessions(web):
    a = web.activate()
    marta = web.person("marta@example.com")
    web.join(marta, a["code"])
    sid = put(marta, "marta@example.com")
    base = web.owner.get(A).json()["academy"]["members"][1]["url"]
    web.owner.post(f"{base}api/notes/{sid}", json={"t": 1, "text": "Hola"})
    assert web.owner.post("/api/v1/account/delete", json={"password": "secreto123"}).status_code == 409
    web.boss.post(f"{ADMIN}/{a['id']}", json={"active": False})
    assert web.owner.post("/api/v1/account/delete", json={"password": "secreto123"}).status_code == 200
    with web.db() as db:
        assert not db.query(Academy).count() and not db.query(AcademyMember).count()
    note, = marta.get(f"/r/api/notes/{sid}").json()                                        # la nota se queda, sin autor
    assert note["author"] == "Profesor" and not note["mine"]
    marta.delete(f"/api/v1/sessions/{sid}")
    with web.db() as db:
        assert not db.query(SessionNote).count()


def test_admin_panel(web):
    a = web.activate()
    assert web.owner.get(ADMIN).status_code == 403 and web.owner.post(ADMIN, json={}).status_code == 403
    assert a["email"] == "escuela@example.com" and a["live"] and a["until"] is None
    cost = web.boss.get(ADMIN).json()["seat_cost"]
    assert 0 < cost["normal"] < cost["pro"]
    base = {"email": "marta@example.com", "name": "X", "plan": "pro", "seats": 5}
    assert web.boss.post(ADMIN, json=base).status_code == 404
    web.person("marta@example.com")
    for bad in ({"seats": 0}, {"seats": "x"}, {"plan": "free"}, {"name": " "}, {"until": "mañana"}):
        assert web.boss.post(ADMIN, json=base | bad).status_code == 400, bad
    assert web.boss.post(ADMIN, json=base | {"email": "escuela@example.com"}).status_code == 409
    m = web.boss.get("/api/v1/admin/metrics").json()
    assert (m["academies"], m["academy_students"], m["open_academies"]) == (1, 0, 0)


def test_price_request(web, sent):
    form = {"academy": "Escuela Sur", "students": "25", "name": "Luis", "email": "Luis@Example.com", "message": "Hola\nqué tal"}
    c = TestClient(web.app)
    assert c.post("/api/v1/academies/request", json=form).json() == {"ok": True}
    (to, subject, body), = sent
    assert to == web.app.state.settings.support_email and "Escuela Sur" in subject and "luis@example.com" in body and "25" in body
    assert c.post("/api/v1/academies/request", json=form | {"email": "nada"}).status_code == 400
    assert c.post("/api/v1/academies/request", json=form | {"academy": ""}, headers={"x-lang": "en"}).json()["error"].startswith("Fill in")
    assert c.post("/api/v1/academies/request", json=form | {"website": "x"}).json() == {"ok": True} and len(sent) == 1
    req, = web.boss.get(ADMIN).json()["requests"]
    assert web.boss.post(f"{ADMIN}/requests/{req['id']}", json={"status": "done"}).json()["requests"][0]["status"] == "done"
    with web.db() as db:
        db.query(AcademyRequest).one().created_at = utcnow() - timedelta(days=366)
        db.commit()
        assert service.cleanup(web.app.state.settings, db, web.app.state.storage)["academy_requests"] == 1


def test_pages_and_invitation(web):
    c = TestClient(web.app)
    r = c.get("/academia?codigo=ACAD-AAAA-BBBB", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/entrar?next=/academia%3Fcodigo%3DACAD-AAAA-BBBB&registro=1"
    for url, text in (("/academias", "Pide precio"), ("/en/academies", "Ask for a price")):
        r = c.get(url)
        assert r.status_code == 200 and text in r.text and "noindex" not in r.text
    assert c.get("/academias/?utm_source=ig", follow_redirects=False).headers["location"] == "/academias?utm_source=ig"
    assert "/en/academies" in c.get("/en/").text and 'href="/academias"' in c.get("/", headers={"accept-language": "es"}).text
    r = web.owner.get("/en/academy")
    assert r.status_code == 200 and "Join your academy" in r.text and "noindex" in r.headers["x-robots-tag"]
    a = web.activate()
    marta = web.person("marta@example.com")
    web.join(marta, a["code"])
    url = web.owner.get(A, headers={"x-lang": "en"}).json()["academy"]["members"][1]["url"]
    assert url.startswith("/en/academy/alumno/") and "Sessions by Marta" in web.owner.get(url).text
    assert json.dumps(web.owner.get(url + "api/sessions").json()) == "[]"
