"""«Mis sesiones» (/sesiones): la lista de sesiones, aparte de «Mi cuenta», y el botón que abre la app."""

from __future__ import annotations

import threading
import time

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("sqlalchemy")
pytest.importorskip("httpx")

from fastapi.testclient import TestClient  # noqa: E402

from rkbx_cloud.app import create_app  # noqa: E402
from rkbx_cloud.db import CloudSession, User  # noqa: E402
from test_cloud import H, app_token, make_settings, register, upload  # noqa: E402

EMAIL = "dj@example.com"


@pytest.fixture
def web(tmp_path):
    """Una cuenta con cuatro sesiones de dos meses."""
    app = create_app(make_settings(tmp_path))
    c = TestClient(app)
    c.headers["X-Requested-With"] = "rkbx"
    register(c)
    bearer = app_token(c)
    with app.state.sessionmaker() as db:
        db.query(User).filter_by(email=EMAIL).one().plan_override = "pro"
        db.commit()
    for day in ("20261206", "20261221", "20261227", "20261114"):
        r = upload(c, bearer if isinstance(bearer, dict) else {"Authorization": f"Bearer {bearer}"}, stem=f"session-{day}-210000")
        assert r.status_code == 200, r.text
    with app.state.sessionmaker() as db:
        for cs in db.query(CloudSession):
            d = cs.stem[8:16]
            cs.started_at = f"{d[:4]}-{d[4:6]}-{d[6:]}T21:40:00"
            cs.has_lights = d == "20261221"
        db.commit()
    return app, c


def test_page_is_private_and_not_in_the_account(web):
    app, c = web
    guest = TestClient(app, follow_redirects=False)
    assert guest.get("/sesiones").headers["location"] == "/entrar?next=/sesiones"
    assert guest.get("/en/sessions").headers["location"] == "/en/login?next=/en/sessions"
    # Los correos llevan a una sesión, una lección o un presupuesto: tras entrar se vuelve ahí
    for page, back in {"/r/?s=ab12": "/r/%3Fs%3Dab12", "/en/r/?s=ab12": "/en/r/%3Fs%3Dab12", "/cuenta": "/cuenta", "/admin": "/admin",
                       "/academia?leccion=9": "/academia%3Fleccion%3D9", "/academia/leccion/9/": "/academia/leccion/9/"}.items():
        assert guest.get(page).headers["location"] == f"{'/en/login' if '/en/' in page else '/entrar'}?next={back}"
    page = c.get("/sesiones")
    assert page.headers["cache-control"] == "no-store" and "noindex" in page.headers["x-robots-tag"]
    assert '<a href="/sesiones" aria-current="page">Mis sesiones</a>' in page.text and "{{" not in page.text.split("<script")[0]
    account = c.get("/cuenta").text
    assert '<a href="/cuenta" aria-current="page">' in account and 'href="/sesiones"' in account
    assert 'id="sessions"' not in account and "shareDlg" not in account
    assert 'href="/en/sessions"' in c.get("/en/account").text
    assert 'href="/sesiones"' in c.get("/r/").text


def test_list_says_which_are_shared(web):
    _, c = web
    rows = c.get("/api/v1/sessions").json()["sessions"]
    assert len(rows) == 4 and not any(x["shared"] for x in rows)
    sid = rows[0]["id"]
    c.post(f"/api/v1/sessions/{sid}/share", headers=H)
    assert [x["id"] for x in c.get("/api/v1/sessions").json()["sessions"] if x["shared"]] == [sid]
    c.delete(f"/api/v1/sessions/{sid}/share", headers=H)
    assert not any(x["shared"] for x in c.get("/api/v1/sessions").json()["sessions"])


def test_in_the_browser(web, chromium):
    uvicorn = pytest.importorskip("uvicorn")
    app, c = web
    srv = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=0, log_level="error"))
    threading.Thread(target=srv.run, daemon=True).start()
    while not srv.started:
        time.sleep(0.02)
    url = "http://127.0.0.1:%d" % srv.servers[0].sockets[0].getsockname()[1]
    errors = []
    try:
        with chromium() as b:

            def visit(path, width=1280, height=900, cookies=True, **kw):
                ctx = b.new_context(viewport={"width": width, "height": height}, locale="es-ES", **kw)
                if cookies:
                    ctx.add_cookies([{"name": k, "value": v, "url": url} for k, v in c.cookies.items()])
                page = ctx.new_page()
                page.set_default_timeout(10_000)
                page.on("pageerror", lambda e: errors.append(str(e)))
                page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
                page.goto(url + path)
                return page

            # al entrar en la cuenta, directo a las sesiones
            pg = visit("/entrar", cookies=False)
            pg.fill("#lEmail", EMAIL)
            pg.fill("#lPass", "secreto123")
            pg.press("#lPass", "Enter")
            pg.wait_for_url("**/sesiones")
            pg.wait_for_selector(".ses >> nth=3")
            assert [t.lower() for t in pg.locator(".month").all_inner_texts()] == ["diciembre de 2026", "noviembre de 2026"]
            assert pg.locator(".day b").all_inner_texts() == ["27", "21", "6", "14"]

            # compartir: queda marcada en la lista
            pg.click("[data-share] >> nth=0")
            pg.click("#shCreate")
            pg.wait_for_selector("#shUrl:visible")
            assert "/s/" in pg.input_value("#shUrl")
            pg.click("#shClose")
            pg.wait_for_selector(".tag.on")
            assert pg.locator(".tag.on").count() == 1

            # menú: solo uno abierto, y se cierra con Esc; cambiar el nombre y borrar
            pg.click(".more summary >> nth=1")
            assert pg.is_visible(".menu >> text=Ver luces")
            pg.click(".more summary >> nth=0")
            assert pg.locator(".more[open]").count() == 1
            pg.keyboard.press("Escape")
            assert pg.locator(".more[open]").count() == 0
            pg.once("dialog", lambda d: d.accept("Viernes en casa"))
            pg.click(".more summary >> nth=0")
            pg.click(".menu:visible [data-ren]")
            pg.wait_for_selector("text=Viernes en casa")
            pg.once("dialog", lambda d: d.accept())
            pg.click(".more summary >> nth=3")
            pg.click(".menu:visible [data-del]")
            pg.wait_for_function("document.querySelectorAll('.ses').length === 3")

            # grabar: lanza el enlace de la app y explica qué hacer
            pg.click("#record")
            pg.wait_for_selector("#recWin:visible")
            pg.click("#recClose")

            # en el móvil cabe, y no intenta abrir una app que no existe ahí
            m = visit("/en/sessions", 390, 800, user_agent="Mozilla/5.0 (Linux; Android 14) Mobile")
            m.wait_for_selector(".ses >> nth=2")
            assert m.evaluate("document.documentElement.scrollWidth <= innerWidth")
            m.click(".more summary >> nth=1")
            box = m.locator(".menu:visible").bounding_box()
            assert box["x"] >= 0 and box["x"] + box["width"] <= 390
            m.keyboard.press("Escape")
            m.click("#record")
            assert m.is_visible("#recOther") and not m.is_visible("#recWin")

            # la portada también lo enseña arriba, y «Mi cuenta» ya no las lista
            for path, sel in (("/?web=1", "#navNew:text('Mis sesiones')"), ("/cuenta", "nav.menu-top a:text('Mis sesiones')")):
                for width in (1280, 390):
                    q = visit(path, width)
                    q.wait_for_selector(sel)
                    q.wait_for_selector("#logout")
                    assert q.evaluate("document.documentElement.scrollWidth <= innerWidth"), (path, width)
            q.click("a.brand")  # el logo no lleva a la portada, sino a sus sesiones
            q.wait_for_url("**/sesiones")
            # solo un administrador ve «Administración», y desde el panel llega a sus sesiones
            assert not q.is_visible("nav.menu-top [data-admin]")
            with app.state.sessionmaker() as db:
                db.query(User).filter_by(email=EMAIL).one().is_admin = True
                db.commit()
            q = visit("/")  # también él entra en sus sesiones, no en el panel
            assert q.url.endswith("/sesiones")
            q = visit("/entrar")
            q.wait_for_url("**/sesiones")
            q = visit("/admin")
            q.wait_for_selector("nav.menu-top [data-admin]:visible")
            assert q.get_attribute("a.brand", "href").endswith("/?web=1")  # a él, el logo sí le lleva a la portada
            q.click("nav.menu-top a:text('Mis sesiones')")
            q.wait_for_selector(".ses")
    finally:
        srv.should_exit = True
    assert not errors, errors
