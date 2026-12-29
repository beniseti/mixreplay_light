"""Academias (rkbx_cloud.academies): plan incluido, qué ve el profesor, notas y panel."""

from __future__ import annotations

import json
from pathlib import Path
from datetime import timedelta, timezone, datetime

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("sqlalchemy")
pytest.importorskip("httpx")

from fastapi.testclient import TestClient  # noqa: E402

from rkbx_cloud import academies, mail, paddle, service  # noqa: E402
from rkbx_cloud.app import create_app  # noqa: E402
from rkbx_cloud.db import Academy, AcademyMember, AcademyRequest, CloudSession, SessionNote, User, utcnow  # noqa: E402
from test_cloud import H, app_token, make_settings, register, upload, webhook  # noqa: E402

A = "/api/v1/academy"
ADMIN = "/api/v1/admin/academies"


class Web:
    """Un servidor y un navegador por persona."""

    def __init__(self, tmp_path, **kw):
        self.app = create_app(make_settings(tmp_path, **kw))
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
        c.email = email
        return c

    def activate(self, **kw):
        r = self.boss.post(ADMIN, json={"email": "escuela@example.com", "name": "Escuela Norte", "plan": "normal", "seats": 2} | kw)
        assert r.status_code == 200, r.text
        return r.json()["academies"][0]

    def join(self, c, name="Marta", course=None):
        """Quien gestiona la academia lo añade por correo y él acepta."""
        r = self.owner.post(f"{A}/invites", json={"people": f"{name} <{c.email}>", "course": course})
        if r.status_code != 200:
            return r
        return c.post(f"{A}/join", json={"invite": c.get(A).json()["invites"][0]["id"]})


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
    web.activate()
    marta = web.person("marta@example.com")
    assert marta.get(A).json()["academy"] is None and marta.get("/api/v1/me").json()["plan"] == "free"
    r = web.join(marta)
    assert r.status_code == 200 and r.json()["academy"]["role"] == "student" and "invites" not in r.json()["academy"]
    me = marta.get("/api/v1/me").json()
    assert me["plan"] == "normal" and me["academy"] == {"name": "Escuela Norte", "role": "student", "active": True}
    assert web.owner.get("/api/v1/me").json()["plan"] == "free"             # quien la gestiona conserva su plan
    assert marta.post(f"{A}/leave").status_code == 200 and marta.get("/api/v1/me").json()["plan"] == "free"
    assert web.owner.post(f"{A}/leave").status_code == 409


def test_the_menu_knows_who_is_in_an_academy(web):
    """El enlace «Academia» del menú (logout.js) sale solo a quien está en una."""
    web.activate()
    marta, nobody = web.person("marta@example.com"), web.person("nadie@example.com")
    assert web.join(marta).status_code == 200
    assert [c.get("/api/v1/session").json()["academy"] for c in (web.owner, marta, nobody)] == [True, True, False]
    page = nobody.get("/cuenta").text
    assert "data-academy hidden" in page


def test_the_academy_never_lowers_a_better_plan(web):
    web.activate()
    pro = web.person("pro@example.com")
    with web.db() as db:
        u = db.query(User).filter_by(email="pro@example.com").one()
        u.promo_plan, u.promo_until = "pro", utcnow() + timedelta(days=30)
        db.commit()
    web.join(pro)
    assert pro.get("/api/v1/me").json()["plan"] == "pro"


def test_seats_count_students_and_teachers(web):
    web.activate()
    people = [web.person(f"a{i}@example.com") for i in range(3)]
    assert [web.join(p, f"A{i}").status_code for i, p in enumerate(people)] == [200, 200, 409]
    m = web.owner.get(A).json()["academy"]
    assert (m["used_seats"], m["seats"]) == (2, 2)
    first = next(x for x in m["members"] if x["name"] == "A0")
    assert web.owner.post(f"{A}/members/{first['id']}", json={"role": "teacher"}).json()["academy"]["used_seats"] == 2
    assert web.owner.delete(f"{A}/members/{first['id']}").status_code == 200
    assert web.join(people[2], "A2").status_code == 200


def test_expired_or_stopped_academy(web):
    a = web.activate(until=(utcnow() - timedelta(days=3)).date().isoformat())
    marta = web.person("marta@example.com")
    assert web.join(marta).status_code == 403
    today = utcnow().date().isoformat()
    row = web.boss.post(f"{ADMIN}/{a['id']}", json={"until": today}).json()["academies"][0]
    assert row["live"] and row["until"] == today                                       # el último día cuenta entero
    assert web.join(marta).status_code == 200
    sid = put(marta, "marta@example.com")
    member = web.owner.get(A).json()["academy"]["members"][1]["id"]
    assert web.owner.get(f"/academia/alumno/{member}/api/session/{sid}").status_code == 200
    web.boss.post(f"{ADMIN}/{a['id']}", json={"active": False})
    assert marta.get("/api/v1/me").json()["plan"] == "free"
    assert web.owner.get(f"/academia/alumno/{member}/api/session/{sid}").status_code == 403
    assert "members" not in web.owner.get(A).json()["academy"]


def test_teacher_sees_only_what_was_uploaded_after_joining(web):
    web.activate()
    marta, other = web.person("marta@example.com"), web.person("otro@example.com")
    old = put(marta, "marta@example.com", "session-20261201-210000")
    web.join(marta)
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
    web.activate()
    marta, rival = web.person("marta@example.com"), web.person("rival@example.com")
    web.join(marta)
    sid = put(marta, "marta@example.com")
    base = web.owner.get(A).json()["academy"]["members"][1]["url"]
    web.boss.post(ADMIN, json={"email": "rival@example.com", "name": "Rival", "plan": "pro", "seats": 5})
    assert rival.get(A).json()["academy"]["role"] == "owner"
    assert rival.get(base).status_code == 404 and rival.get(base + f"audio/{sid}").status_code == 404
    assert rival.delete(f"{A}/members/{base.split('/')[-2]}").status_code == 404


def test_teachers_do_not_see_each_other_and_only_the_owner_manages(web):
    a = web.activate()
    ana, marta = web.person("ana@example.com"), web.person("marta@example.com")
    web.join(ana, "Ana"), web.join(marta)
    members = {m["name"]: m for m in web.owner.get(A).json()["academy"]["members"]}
    ana_id, marta_id = members["Ana"]["id"], members["Marta"]["id"]
    assert ana.post(f"{A}/members/{ana_id}", json={"role": "teacher"}).status_code == 403
    web.owner.post(f"{A}/members/{ana_id}", json={"role": "teacher"})
    assert web.owner.get(f"/academia/alumno/{ana_id}/").status_code == 404
    assert ana.get(f"/academia/alumno/{marta_id}/").status_code == 200
    assert ana.post(f"{A}/members/{marta_id}", json={"role": "teacher"}).status_code == 403
    assert ana.delete(f"{A}/members/{members['']['id']}").status_code == 403                # a quien la gestiona


def test_notes(web, sent):
    web.activate()
    marta = web.person("marta@example.com")
    web.join(marta)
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
    web.join(marta)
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


# ------------------------------------------------------------ pago con Paddle
IDS = {1: "pri_a1", 15: "pri_a15", 30: "pri_a30"}


@pytest.fixture
def shop(tmp_path):
    return Web(tmp_path, paddle_env="production", paddle_client_token="live_x", paddle_api_key="k", paddle_price_academy=IDS)


def paid(web, c, seats, status="active", at="2026-12-28T10:00:00Z", name="Escuela Sur", sub="sub_ac", price="pri_a15", **kw):
    uid = c.get("/api/v1/me").json()["user_id"]
    data = {"id": sub, "status": status, "customer_id": "ctm_9", "custom_data": {"user_id": uid, "academy": name},
            "items": [{"price": {"id": price}, "quantity": seats}], "current_billing_period": {"ends_at": "2027-01-28T10:00:00Z"}} | kw
    r = webhook(TestClient(web.app), {"event_id": f"evt_{sub}_{at}_{status}_{seats}", "event_type": "subscription.updated",
                                      "occurred_at": at, "data": data})
    assert r.status_code == 200
    return data


def test_prices_per_student(shop):
    d = shop.owner.get("/api/v1/plans").json()["academy"]
    assert [(x["from"], x["price_eur"], x["off_pct"]) for x in d["tiers"]] == [(1, 3.0, 0), (15, 2.7, 10), (30, 2.4, 20)]
    assert d["available"] and d["max_sessions"] == 10
    buy = lambda n, name="Escuela Sur": shop.owner.post(f"{A}/checkout", json={"name": name, "seats": n})  # noqa: E731
    for n, price in ((1, "pri_a1"), (14, "pri_a1"), (15, "pri_a15"), (29, "pri_a15"), (30, "pri_a30"), (49, "pri_a30"), ("500", "pri_a30")):
        d = buy(n).json()
        assert (d["price_id"], d["quantity"]) == (price, int(n))
    assert d["custom_data"]["academy"] == "Escuela Sur" and d["env"] == "production"
    for bad in (0, -1, 501, "x", None):
        assert buy(bad).status_code == 400, bad
    assert buy(5, " ").status_code == 400


def test_buying_creates_the_academy(shop):
    from rkbx_cloud.plans import academy_tiers, check_pricing
    paid(shop, shop.owner, 16)
    a = shop.owner.get(A).json()["academy"]
    assert (a["name"], a["seats"], a["active"], a["paid"], a["ending"], a["role"]) == ("Escuela Sur", 16, True, True, False, "owner")
    me = shop.owner.get("/api/v1/me").json()
    assert me["plan"] == "free" and me["subscription"] is None                    # su cuenta sigue con su plan
    marta = shop.person("marta@example.com")
    shop.join(marta)
    assert marta.get("/api/v1/me").json()["plan"] == "normal"
    assert shop.owner.post(f"{A}/checkout", json={"name": "Otra", "seats": 3}).status_code == 409      # ya está activa
    assert marta.post(f"{A}/checkout", json={"name": "Otra", "seats": 3}).status_code == 409           # es alumna de otra
    m = shop.boss.get("/api/v1/admin/metrics").json()
    assert m["mrr_eur"] == round(16 * 2.70, 2) and m["academies"] == 1
    row, = shop.boss.get(ADMIN).json()["academies"]
    assert row["paid"] and shop.boss.post(f"{ADMIN}/{row['id']}", json={"seats": 99}).status_code == 409
    # cancelada: sigue hasta el final del periodo y luego se acaba para todos
    paid(shop, shop.owner, 16, at="2026-12-29T10:00:00Z", scheduled_change={"action": "cancel"})
    assert shop.owner.get(A).json()["academy"]["ending"] and marta.get("/api/v1/me").json()["plan"] == "normal"
    paid(shop, shop.owner, 16, "canceled", at="2027-01-28T10:00:00Z")
    a = shop.owner.get(A).json()["academy"]
    assert not a["active"] and marta.get("/api/v1/me").json()["plan"] == "free"
    # se vuelve a contratar: la misma academia, con sus alumnos
    assert shop.owner.post(f"{A}/checkout", json={"name": "", "seats": 1}).json()["custom_data"]["academy"] == "Escuela Sur"
    paid(shop, shop.owner, 1, at="2027-02-01T10:00:00Z", sub="sub_2", price="pri_a1")
    a = shop.owner.get(A).json()["academy"]
    assert a["active"] and a["seats"] == 1 and [x["name"] for x in a["members"]] == ["", "Marta"]
    # un aviso atrasado de la suscripción de antes no la toca
    paid(shop, shop.owner, 16, "canceled", at="2027-02-02T10:00:00Z")
    assert shop.owner.get(A).json()["academy"]["active"]
    assert check_pricing(shop.app.state.settings) == [] and len(academy_tiers(shop.app.state.settings)) == 3


def test_admin_stop_survives_paddle_notices(shop):
    paid(shop, shop.owner, 5, price="pri_a1")
    row, = shop.boss.get(ADMIN).json()["academies"]
    shop.boss.post(f"{ADMIN}/{row['id']}", json={"active": False})
    paid(shop, shop.owner, 5, at="2026-12-29T10:00:00Z", price="pri_a1")
    assert not shop.owner.get(A).json()["academy"]["active"]
    assert shop.owner.post(f"{A}/checkout", json={"seats": 5}).status_code == 409             # no se paga dos veces
    shop.boss.post(f"{ADMIN}/{row['id']}", json={"active": True})
    assert shop.owner.get(A).json()["academy"]["active"]


def test_changing_seats_moves_to_the_right_price(shop, monkeypatch):
    calls, when = [], []
    ends = (datetime.now(timezone.utc) + timedelta(days=15)).isoformat()         # queda medio mes

    def change(env, key, sub, price, quantity, now):
        calls.append((price, quantity))
        when.append(now)
        return {"data": {"id": sub, "status": "active", "customer_id": "ctm_9", "items": [{"price": old if price == "pri_viejo" else {"id": price}, "quantity": quantity}],
                         "current_billing_period": {"ends_at": ends}}}
    monkeypatch.setattr(paddle, "change_quantity", change)
    seats = lambda n, c=shop.owner: c.post(f"{A}/seats", json={"seats": n})  # noqa: E731
    assert seats(5).status_code == 403                                                        # aún no tiene academia
    old = {"id": "pri_viejo", "custom_data": {"app": "rkbx_cloud", "plan": "academy_1"}}    # precio antiguo, marcado por `paddle setup`
    paid(shop, shop.owner, 3, at="2026-12-20T10:00:00Z", items=[{"price": old, "quantity": 3}],
         current_billing_period={"ends_at": ends})
    assert seats(6).json()["academy"]["seats"] == 6 and calls[-1] == ("pri_viejo", 6)        # mismo tramo: conserva su precio
    assert seats(30).json()["academy"]["seats"] == 30 and calls[-1] == ("pri_a30", 30)
    assert seats(30).status_code == 200 and len(calls) == 2                                  # sin cambios no se llama a Paddle
    assert when == [False, True]                             # 3 plazas y medio mes son 4,50 €: al recibo siguiente
    people = [shop.person(f"a{i}@example.com") for i in range(2)]
    for i, p in enumerate(people):
        assert shop.join(p, f"A{i}").status_code == 200
    assert seats(1).status_code == 409 and seats(0).status_code == 400 and seats(2, people[0]).status_code == 403
    assert seats(2).json()["academy"]["seats"] == 2 and calls[-1] == ("pri_a1", 2)
    assert when[-1] is False                                                                 # quitar plazas no cobra nada
    r = seats(6).json()
    assert r["charged_now"] is True and seats(2).json()["charged_now"] is False

    def declined(*a, **k):
        raise paddle.PaddleError(400, "payment declined", "subscription_payment_declined")
    monkeypatch.setattr(paddle, "change_quantity", declined)
    assert seats(9).status_code == 402 and shop.owner.get(A).json()["academy"]["seats"] == 2
    later = (datetime.now(timezone.utc) + timedelta(minutes=5)).isoformat()
    paid(shop, shop.owner, 2, at=later, price="pri_a1", scheduled_change={"action": "cancel"})
    assert seats(9).status_code == 409


def test_launch_offer(shop, monkeypatch):
    s = shop.app.state.settings
    promo = lambda c=shop.owner: c.get(A).json()["offer"]["promo"]  # noqa: E731
    buy = lambda n, c=shop.owner: c.post(f"{A}/checkout", json={"name": "Escuela Sur", "seats": n}).json()["discount_id"]  # noqa: E731
    assert promo() is None and buy(5) is None                                # sin el descuento de Paddle no se promete
    s.paddle_discount_academy, s.academy_promo_until = "dsc_1", "2999-01-01"
    assert shop.owner.get("/api/v1/plans").json()["academy"]["promo"] == {"pct": 30, "max_seats": 10, "months": 3, "until": "2999-01-01"}
    assert (buy(1), buy(10), buy(11), buy(30)) == ("dsc_1", "dsc_1", None, None)
    ends = (datetime.now(timezone.utc) + timedelta(days=80)).isoformat()
    period = {"ends_at": (datetime.now(timezone.utc) + timedelta(days=30)).isoformat()}
    paid(shop, shop.owner, 10, price="pri_a1", at="2026-12-20T10:00:00Z", discount={"id": "dsc_1", "ends_at": ends}, current_billing_period=period)
    d = shop.owner.get(A).json()["academy"]["discount"]
    assert (d["pct"], d["max_seats"]) == (30, 10) and d["until"]
    assert shop.boss.get("/api/v1/admin/metrics").json()["mrr_eur"] == 21
    calls = []

    def change(env, key, sub, price, quantity, now, **kw):
        calls.append((quantity, now, kw))
        off = {} if kw else {"discount": {"id": "dsc_1", "ends_at": ends}}
        return {"data": {"id": sub, "status": "active", "items": [{"price": {"id": price}, "quantity": quantity}], "current_billing_period": period} | off}
    monkeypatch.setattr(paddle, "change_quantity", change)
    s.academy_promo_until = "2026-01-01"                                     # cerrada: quien la tiene la conserva
    for n in (8, 10, 11, 9):
        assert shop.owner.post(f"{A}/seats", json={"seats": n}).status_code == 200
    # de 8 a 10 son 4,20 € con el descuento: al recibo siguiente. Al pasar de 10 se pierde, y no vuelve
    assert calls == [(8, False, {}), (10, False, {}), (11, True, {"drop_discount": True}), (9, False, {})]


def test_launch_offer_only_once_and_until_its_day(shop):
    s = shop.app.state.settings
    s.paddle_discount_academy = "dsc_1"
    s.academy_promo_until = "2026-01-01"
    assert shop.owner.get(A).json()["offer"]["promo"] is None
    s.academy_promo_until = "2999-01-01"
    assert shop.owner.get(A).json()["offer"]["promo"]
    paid(shop, shop.owner, 5, price="pri_a1", discount={"id": "dsc_1", "ends_at": "2020-01-01T00:00:00Z"})
    assert shop.owner.get(A).json()["academy"]["discount"] is None            # se acabaron los 3 meses
    paid(shop, shop.owner, 5, "canceled", at="2027-01-28T10:00:00Z", price="pri_a1")
    assert shop.owner.get(A).json()["offer"]["promo"] is None
    assert shop.owner.post(f"{A}/checkout", json={"seats": 5}).json()["discount_id"] is None


def test_paying_while_in_another_academy_is_reported(shop, sent):
    shop.activate()
    marta = shop.person("marta@example.com")
    shop.join(marta)
    sent.clear()
    paid(shop, marta, 5, price="pri_a1")
    assert marta.get(A).json()["academy"]["name"] == "Escuela Norte"
    (to, subject, body), = sent
    assert to == shop.app.state.settings.support_email and "sub_ac" in body


def test_sandbox_only_for_admins(tmp_path):
    w = Web(tmp_path, paddle_env="sandbox", paddle_client_token="test_x", paddle_price_academy=IDS)
    assert not w.owner.get("/api/v1/plans").json()["academy"]["available"]
    assert not w.owner.get(A).json()["offer"]["available"] and w.boss.get(A).json()["offer"]["available"]
    assert w.owner.post(f"{A}/checkout", json={"name": "X", "seats": 2}).status_code == 409
    assert w.boss.post(f"{A}/checkout", json={"name": "X", "seats": 2}).status_code == 200
    w.app.state.settings.paddle_price_academy = {1: "pri_a1"}                                 # falta algún tramo
    assert not w.boss.get(A).json()["offer"]["available"]


def test_tiers_from_env(monkeypatch):
    from rkbx_cloud.settings import Settings
    monkeypatch.setenv("PRICE_ACADEMY_EUR", "1:3, 15:2.5")
    monkeypatch.setenv("PADDLE_PRICE_ACADEMY_15", "pri_x")
    s = Settings.from_env()
    assert s.price_academy_eur == ((1, 3.0), (15, 2.5)) and s.paddle_price_academy == {15: "pri_x"}
    monkeypatch.setenv("PRICE_ACADEMY_EUR", "5:3,2:2")
    with pytest.raises(ValueError):
        Settings.from_env()


def test_question_form(web, sent):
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


def test_pages(web):
    c = TestClient(web.app)
    r = c.get("/academia?plazas=12", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/entrar?next=/academia%3Fplazas%3D12&registro=1"
    for url, text in (("/academias", "Cuantos más alumnos, menos paga cada uno"), ("/en/academies", "The more students, the lower the price")):
        r = c.get(url)
        assert r.status_code == 200 and text in r.text and "noindex" not in r.text
    assert c.get("/academias/?utm_source=ig", follow_redirects=False).headers["location"] == "/academias?utm_source=ig"
    assert "/en/academies" in c.get("/en/").text and 'href="/academias"' in c.get("/", headers={"accept-language": "es"}).text
    r = web.owner.get("/en/academy")
    assert r.status_code == 200 and "Join your academy" in r.text and "noindex" in r.headers["x-robots-tag"]
    web.activate()
    marta = web.person("marta@example.com")
    web.join(marta)
    url = web.owner.get(A, headers={"x-lang": "en"}).json()["academy"]["members"][1]["url"]
    assert url.startswith("/en/academy/alumno/") and "Sessions by Marta" in web.owner.get(url).text
    assert json.dumps(web.owner.get(url + "api/sessions").json()) == "[]"


def test_launch_offer_day_is_the_one_in_the_terms(monkeypatch):
    from rkbx_cloud.settings import Settings
    monkeypatch.delenv("ACADEMY_PROMO_UNTIL", raising=False)
    assert Settings.from_env().academy_promo_until == "2027-03-31"
    web_dir = Path(academies.__file__).parent / "web"
    assert "31 de marzo de 2027" in (web_dir / "terms.html").read_text(encoding="utf-8")
    assert "31 March 2027" in (web_dir / "terms.en.html").read_text(encoding="utf-8")
