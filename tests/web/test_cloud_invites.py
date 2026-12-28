"""Alumnos que entran por correo (rkbx_cloud.invites): el profesor los añade y con registrarse basta."""

from __future__ import annotations

import re
from datetime import timedelta

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("sqlalchemy")
pytest.importorskip("httpx")

from fastapi.testclient import TestClient  # noqa: E402

from rkbx_cloud import invites, mail  # noqa: E402
from rkbx_cloud.db import AcademyInvite, AuthToken, User, utcnow  # noqa: E402
from rkbx_cloud.service import ServiceError  # noqa: E402
from test_cloud import app_token  # noqa: E402
from test_cloud_academies import A, ADMIN, Web  # noqa: E402

PASS = "secreto123"


@pytest.fixture
def box(monkeypatch):
    out = []
    monkeypatch.setattr(mail, "send", lambda s, to, subject, body, html=None: out.append((to, subject, body)) or True)
    return out


@pytest.fixture
def web(tmp_path, monkeypatch, box):
    """Con el correo en marcha, que es cuando las cuentas nuevas quedan sin confirmar."""
    w = Web(tmp_path)
    w.activate(seats=3)
    monkeypatch.setattr(mail, "enabled", lambda s: True)
    return w


def anyone(web):
    c = TestClient(web.app)
    c.headers["X-Requested-With"] = "rkbx"
    return c


def add(web, people, **kw):
    return web.owner.post(f"{A}/invites", json={"people": people} | kw)


def token(box, to):
    body = [b for t, _, b in box if t == to][-1]
    return re.search(r"invitacion=([\w-]+)", body).group(1)


def sign_up(c, tok, **kw):
    return c.post("/api/v1/auth/register", json={"invite": tok, "password": PASS, "accept_terms": True} | kw)


def look(c, tok):
    return c.post(f"{A}/invitation", json={"token": tok})


def test_how_people_write_the_list():
    assert invites.parse("Marta Ruiz, MARTA@example.com\n\nleo@example.com Leo Prats\nIria Souto <iria@example.com>;\nnil@example.com") == [
        ("marta@example.com", "Marta Ruiz"), ("leo@example.com", "Leo Prats"), ("iria@example.com", "Iria Souto"), ("nil@example.com", "")]
    assert invites.parse('"Eva" <eva@example.com>, Noa Serra <noa@example.com>, eva@example.com') == [("eva@example.com", "Eva"), ("noa@example.com", "Noa Serra")]
    assert invites.parse("marta@example.com\tMarta Ruiz") == [("marta@example.com", "Marta Ruiz")]
    for bad in ("Marta", "marta@example", "marta@example.com, leo"):
        if bad.endswith("leo"):
            assert invites.parse(bad) == [("marta@example.com", "leo")]
            continue
        with pytest.raises(ServiceError):
            invites.parse(bad)


def test_signing_up_from_the_email_is_enough(web, box):
    course = web.owner.post(f"{A}/courses", json={"name": "Martes"}).json()["academy"]["courses"][0]["id"]
    r = add(web, "Marta Ruiz, marta@example.com", course=course).json()
    assert r["added"] == 1 and r["academy"]["used_seats"] == 1
    tok = token(box, "marta@example.com")
    assert tok not in str(r) and "token" not in str(r)                                     # el profesor no ve el enlace
    (to, subject, body), = box
    assert subject == "Escuela Norte te ha añadido a su academia" and body.startswith("Hola, Marta Ruiz:")
    marta = anyone(web)
    assert look(marta, tok).json() == {"academy": "Escuela Norte", "email": "marta@example.com", "name": "Marta Ruiz", "state": "new"}
    # el correo es el de la invitación aunque se pida otro
    r = sign_up(marta, tok, email="otra@example.com")
    assert r.status_code == 201 and r.json()["confirm_email"] is False and len(box) == 1   # sin segundo correo
    me = marta.get("/api/v1/me").json()
    assert (me["email"], me["email_confirmed"], me["plan"]) == ("marta@example.com", True, "normal")
    a = marta.get(A).json()["academy"]
    assert a["role"] == "student" and a["courses"] == ["Martes"]
    assert app_token(marta, "marta@example.com")                                           # y la app ya se conecta
    mine = web.owner.get(A).json()["academy"]
    assert not mine["invites"] and mine["used_seats"] == 1 and mine["members"][1]["name"] == "Marta Ruiz"
    assert look(anyone(web), tok).status_code == 404 and sign_up(anyone(web), tok).status_code == 404


def test_a_normal_sign_up_still_has_to_confirm(web, box):
    add(web, "marta@example.com")
    marta = web.person("marta@example.com")                                                # sin abrir la invitación
    assert marta.get("/api/v1/me").json()["email_confirmed"] is False
    assert marta.get(A).json()["invites"] == []
    with web.db() as db:
        inv = db.query(AcademyInvite).one().id
    assert marta.post(f"{A}/join", json={"invite": inv, "name": "Marta"}).status_code == 403
    # abre el enlace con esa cuenta: queda confirmada
    tok = token(box[:1], "marta@example.com")
    assert look(marta, tok).json()["state"] == "in"
    assert marta.post(f"{A}/join", json={"token": tok}).status_code == 400                 # falta el nombre
    assert marta.post(f"{A}/join", json={"token": tok, "name": "Marta"}).status_code == 200
    assert marta.get("/api/v1/me").json()["email_confirmed"] is True


def test_an_unconfirmed_account_of_someone_else_is_taken_over(web, box):
    """Alguien se había registrado con el correo de la alumna sin poder confirmarlo: al abrir ella su enlace, él se queda fuera."""
    thief = web.person("marta@example.com")
    add(web, "Marta, marta@example.com")
    marta = anyone(web)
    tok = token(box, "marta@example.com")
    assert look(marta, tok).json()["state"] == "new"
    assert sign_up(marta, tok, password="otra-clave-9").status_code == 201
    assert thief.get("/api/v1/me").status_code == 401 and marta.get("/api/v1/me").status_code == 200
    assert thief.post("/api/v1/auth/login", json={"email": "marta@example.com", "password": PASS}).status_code == 401
    with web.db() as db:
        assert db.query(AuthToken).filter_by(kind="confirm").count() == 0 and db.query(User).filter_by(email="marta@example.com").count() == 1


def test_who_already_has_an_account_keeps_it_and_accepts(web, box, monkeypatch):
    monkeypatch.setattr(mail, "enabled", lambda s: False)
    marta, other = web.person("marta@example.com"), web.person("otro@example.com")
    add(web, "Marta, marta@example.com")
    tok = token(box, "marta@example.com")
    assert look(anyone(web), tok).json()["state"] == "login"
    assert sign_up(anyone(web), tok, password="otra-clave-9").status_code == 409           # el enlace no cambia su contraseña
    assert marta.post("/api/v1/auth/login", json={"email": "marta@example.com", "password": PASS}).status_code == 200
    assert marta.get(A).json()["academy"] is None                                          # hasta que acepta, no está
    r = other.post(f"{A}/join", json={"token": tok, "name": "Otro"})
    assert r.status_code == 403 and "marta@example.com" in r.json()["error"]
    inv, = marta.get(A).json()["invites"]
    assert inv["academy"] == "Escuela Norte" and other.get(A).json()["invites"] == []
    assert other.post(f"{A}/join", json={"invite": inv["id"]}).status_code == 404
    assert marta.post(f"{A}/join", json={"invite": inv["id"], "name": "Marta R."}).json()["academy"]["role"] == "student"


def test_a_bad_form_creates_nothing(web, box):
    add(web, "marta@example.com")
    tok = token(box, "marta@example.com")
    c = anyone(web)
    assert sign_up(c, tok).status_code == 400                                              # sin nombre
    assert sign_up(c, tok, name="Marta", password="corta").status_code == 400
    assert sign_up(c, tok, name="Marta", accept_terms=False).status_code == 400
    web.boss.post(f"{ADMIN}/{web.boss.get(ADMIN).json()['academies'][0]['id']}", json={"active": False})
    assert sign_up(c, tok, name="Marta").status_code == 403
    with web.db() as db:
        assert db.query(User).filter_by(email="marta@example.com").count() == 0


def test_seats_repeats_and_who_can_add(web, box):
    r = add(web, "a@example.com\nb@example.com\nc@example.com\nd@example.com")
    assert r.status_code == 409 and not box                                                # o caben todos o no se añade ninguno
    assert add(web, " \n").status_code == 400 and add(web, "sin correo").status_code == 400
    assert add(web, "a@example.com\nb@example.com").json()["added"] == 2
    r = add(web, "a@example.com\nescuela@example.com\nc@example.com").json()
    assert r["added"] == 1 and r["known"] == ["a@example.com", "escuela@example.com"] and r["academy"]["used_seats"] == 3
    assert add(web, "d@example.com").status_code == 409                                    # las invitaciones guardan su plaza
    assert add(web, "a@example.com", course="no-existe").status_code == 200                # nada nuevo que enviar
    first = r["academy"]["invites"][0]["id"]
    assert web.owner.delete(f"{A}/invites/{first}").json()["academy"]["used_seats"] == 2
    a = anyone(web)
    sign_up(a, token(box, "a@example.com"), name="Ana")
    assert a.post(f"{A}/invites", json={"people": "x@example.com"}).status_code == 403     # una alumna no añade a nadie
    assert anyone(web).post(f"{A}/invites", json={"people": "x@example.com"}).status_code == 401
    web.boss.post(ADMIN, json={"email": "admin@example.com", "name": "Otra", "plan": "normal", "seats": 2})
    left = web.owner.get(A).json()["academy"]["invites"][0]["id"]
    assert web.boss.delete(f"{A}/invites/{left}").status_code == 404 and web.boss.post(f"{A}/invites/{left}").status_code == 404


def test_send_again_expire_and_failed_email(web, box, monkeypatch):
    inv = add(web, "Marta, marta@example.com").json()["academy"]["invites"][0]["id"]
    old = token(box, "marta@example.com")
    assert web.owner.post(f"{A}/invites/{inv}").status_code == 429
    with web.db() as db:
        db.query(AcademyInvite).one().sent_at = utcnow() - timedelta(hours=1)
        db.commit()
    assert web.owner.post(f"{A}/invites/{inv}").status_code == 200
    new = token(box, "marta@example.com")
    assert new != old and look(anyone(web), old).status_code == 404 and look(anyone(web), new).status_code == 200
    with web.db() as db:
        db.query(AcademyInvite).one().sent_at = utcnow() - timedelta(days=31)
        db.commit()
    assert look(anyone(web), new).status_code == 404 and web.owner.get(A).json()["academy"]["used_seats"] == 0
    assert add(web, "Marta, marta@example.com").json()["added"] == 1                       # caducada: se puede añadir otra vez
    monkeypatch.setattr(mail, "send", lambda *a, **k: False)
    add(web, "leo@example.com")
    failed = {x["email"]: x["failed"] for x in web.owner.get(A).json()["academy"]["invites"]}
    assert failed == {"marta@example.com": False, "leo@example.com": True}
    leo = next(x["id"] for x in web.owner.get(A).json()["academy"]["invites"] if x["failed"])
    assert web.owner.post(f"{A}/invites/{leo}").status_code == 200                         # la que falló no espera
    with web.db() as db:
        assert invites.cleanup(db, utcnow() + timedelta(days=31)) == 2


def test_the_email_goes_in_the_teachers_language(web, box):
    web.owner.post(f"{A}/invites", json={"people": "marta@example.com"}, headers={"x-lang": "en"})
    (_, subject, body), = box
    assert subject == "Escuela Norte has added you to its academy" and "/en/login?invitacion=" in body and "Hola" not in body


def test_an_old_database_loses_the_code(tmp_path):
    from sqlalchemy import inspect, text
    from rkbx_cloud.db import make_engine, make_sessionmaker
    e = make_engine(f"sqlite:///{(tmp_path / 'x.db').as_posix()}")
    make_sessionmaker(e)
    with e.begin() as c:
        c.execute(text("ALTER TABLE academies ADD COLUMN code VARCHAR(32)"))
        c.execute(text("CREATE UNIQUE INDEX ix_academies_code ON academies (code)"))
        c.execute(text("DROP TABLE academy_invites"))
    make_sessionmaker(e)
    assert "code" not in {x["name"] for x in inspect(e).get_columns("academies")} and inspect(e).has_table("academy_invites")


def test_in_a_browser(web, box, monkeypatch):
    """El profesor añade a dos alumnos; una se registra desde el móvil y el otro, que ya tenía cuenta, entra con ella."""
    sync_api = pytest.importorskip("playwright.sync_api")
    uvicorn = pytest.importorskip("uvicorn")
    import threading
    import time
    monkeypatch.setattr(mail, "enabled", lambda s: False)
    web.person("leo@example.com")
    srv = uvicorn.Server(uvicorn.Config(web.app, host="127.0.0.1", port=0, log_level="warning"))
    threading.Thread(target=srv.run, daemon=True).start()
    while not srv.started:
        time.sleep(0.02)
    url = "http://127.0.0.1:%d" % srv.servers[0].sockets[0].getsockname()[1]
    errors = []
    try:
        with sync_api.sync_playwright() as p:
            try:
                b = p.chromium.launch()
            except Exception as exc:  # noqa: BLE001 - sin Chromium instalado
                pytest.skip(f"sin Chromium para Playwright: {exc}")

            def visit(path, client=None, width=1280):
                ctx = b.new_context(viewport={"width": width, "height": 800}, locale="es-ES")
                if client is not None:
                    ctx.add_cookies([{"name": k, "value": v, "url": url} for k, v in client.cookies.items()])
                page = ctx.new_page()
                page.set_default_timeout(10_000)
                page.on("pageerror", lambda e: errors.append(str(e)))
                page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
                page.on("dialog", lambda d: d.accept())
                page.goto(url + path)
                return page

            def fits(page):
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), page.url

            boss = visit("/academia", web.owner)
            boss.click("#start [data-add]")
            boss.fill("#addForm [name=people]", "Marta Ruiz, marta@example.com\nleo@example.com")
            boss.click("#addGo")
            boss.wait_for_selector("#invites tr >> nth=1")
            assert "Invitaciones enviadas: 2." in boss.inner_text("#msg") and boss.url.endswith("#alumnos")
            fits(visit("/academia#alumnos", web.owner, 390))

            for _ in range(100):                                                           # se envían en segundo plano
                if len(box) == 2:
                    break
                time.sleep(0.05)
            marta = visit(f"/entrar?invitacion={token(box, 'marta@example.com')}", width=390)
            marta.wait_for_selector("#inviteForm")
            assert marta.input_value("#iEmail") == "marta@example.com" and marta.input_value("#iName") == "Marta Ruiz"
            fits(marta)
            marta.fill("#iPass", PASS)
            marta.check("#rTerms")
            marta.click("#iGo")
            marta.wait_for_url("**/academia")
            marta.wait_for_selector("#studentBox")

            leo = visit(f"/entrar?invitacion={token(box, 'leo@example.com')}")
            leo.click(".langs a[lang=en]")                                                         # en inglés no pierde la invitación
            leo.wait_for_url("**/en/login?invitacion=*")
            leo.wait_for_selector("text=You already have an account with this email")
            leo.fill("#iName", "Leo Prats")
            leo.fill("#iPass", PASS)
            leo.click("#iGo")
            leo.wait_for_url("**/en/academy")
            leo.wait_for_selector("#studentBox")
            boss.reload()
            boss.wait_for_selector("#members tr >> nth=1")
            assert not boss.is_visible("#invitesBox")
            b.close()
    finally:
        srv.should_exit = True
    assert not errors, errors
