"""Escenarios guardados y compartidos en la web de Mixlight (rkbx_cloud.mixlight_stages)."""

from __future__ import annotations

import base64
import copy
import json

import pytest

pytest.importorskip("fastapi")

from rkbx_cloud import mail, mixlight, mixlight_stages  # noqa: E402
from rkbx_cloud.db import SharedStage, User  # noqa: E402
from test_mixlight_web import CSRF, login, make_client  # noqa: E402

API = "/mixlight/api/stages"
JPEG = b"\xff\xd8\xff\xe0" + b"x" * 200
IMAGE = "data:image/jpeg;base64," + base64.b64encode(JPEG).decode()


@pytest.fixture
def client(tmp_path):
    return make_client(tmp_path)


def layout():
    return copy.deepcopy(mixlight.catalog()["default_layout"])


def save(c, **kw):
    return c.post(API, json={"name": "Mi sala", "layout": layout(), "image": IMAGE, **kw}, headers=CSRF)


def test_save_needs_a_confirmed_account(client):
    assert client.get(API).json()["logged_in"] is False
    assert save(client).status_code == 401
    login(client)
    with client.app.state.sessionmaker() as db:
        db.query(User).one().email_confirmed_at = None
        db.commit()
    assert save(client).json()["code"] == "email_unconfirmed"
    assert client.post(API, json={"name": "x", "layout": layout()}).status_code == 403          # sin la cabecera CSRF


def test_share_link_open_edit_and_delete(client, tmp_path):
    login(client)
    st = save(client).json()
    assert st["url"] == f"http://testserver/mixlight/e/{st['id']}" and st["image"].split("?")[0] == st["url"] + ".jpg"
    guest, other = type(client)(client.app, follow_redirects=False), type(client)(client.app)
    r = guest.get(f"/mixlight/e/{st['id']}")
    assert r.status_code == 302 and r.headers["location"].startswith(f"/mixlight/escenario/?s={st['id']}")
    assert guest.get(f"/mixlight/e/{st['id']}", headers={"accept-language": "en-GB"}).headers["location"].startswith("/en/")
    img = guest.get(f"/mixlight/e/{st['id']}.jpg")
    assert img.content == JPEG and img.headers["content-type"] == "image/jpeg"
    page = guest.get(f"/mixlight/escenario/?s={st['id']}").text
    assert 'property="og:title" content="Mi sala · Mixlight"' in page and st["image"] in page
    got = guest.get(f"{API}/{st['id']}").json()
    assert got["own"] is False and got["name"] == "Mi sala" and len(got["layout"]["strips"]) == len(layout()["strips"])
    assert "email" not in json.dumps(got)
    assert client.get(f"{API}/{st['id']}").json()["own"] is True
    assert client.get(API).json()["stages"][0]["views"] == 1                     # las del dueño no cuentan
    # otro usuario no puede cambiarlo ni borrarlo
    login(other, "otra@example.com")
    body = {"name": "Hackeado", "layout": layout()}
    assert other.put(f"{API}/{st['id']}", json=body, headers=CSRF).status_code == 404
    assert other.delete(f"{API}/{st['id']}", headers=CSRF).status_code == 404
    r = client.put(f"{API}/{st['id']}", json=body | {"name": "Sala 2"}, headers=CSRF).json()
    assert r["name"] == "Sala 2" and r["image"] is None and guest.get(f"/mixlight/e/{st['id']}.jpg").status_code == 404
    assert client.get("/api/v1/account/export").json()["stages"][0]["name"] == "Sala 2"
    assert client.delete(f"{API}/{st['id']}", headers=CSRF).status_code == 200
    assert guest.get(f"{API}/{st['id']}").status_code == 404 and "og:title" not in guest.get(f"/mixlight/escenario/?s={st['id']}").text
    assert not list((tmp_path / "files").rglob("*.jpg"))


def test_only_drawable_fields_are_kept(client):
    """El enlace lo ve cualquiera: fuera direcciones de las placas y claves desconocidas."""
    login(client)
    lay = layout()
    lay["controllers"][0] |= {"address": "192.168.1.50", "id": "a1b2c3", "name": "<b>Casa</b>\x00"}
    lay["strips"][0] |= {"nota": "secreto", "x": 99, "shape": "rara", "mount": "cinta"}
    lay["strips"][1] |= {"shape": "zigzag", "mount": "tie"}
    lay["stage"]["look"] = "otro"
    lay["extra"] = {"a": 1}
    sid = save(client, layout=lay, name="<script>alert(1)</script>").json()["id"]
    out = client.get(f"{API}/{sid}").json()["layout"]
    assert set(out) == {"strips", "stage", "controllers", "objects"}
    assert set(out["controllers"][0]) <= {"name", "x", "y"} and "192.168" not in json.dumps(out)
    assert out["strips"][0]["x"] == 1 and out["strips"][0]["shape"] == "line" and "mount" not in out["strips"][0]
    assert out["strips"][1]["shape"] == "zigzag" and out["strips"][1]["mount"] == "tie" and "nota" not in out["strips"][0]
    assert "look" not in out["stage"]
    assert "<script>alert(1)" not in client.get(f"/mixlight/escenario/?s={sid}").text


def test_every_example_survives_unchanged():
    from pathlib import Path
    web = Path(mixlight.__file__).parents[2] / "src/rkbx_lights/web"
    for f in web.glob("example_*.json"):
        lay = json.loads(f.read_text(encoding="utf-8"))
        out = mixlight_stages.clean_layout(lay, mixlight.catalog())
        assert out["objects"] == lay["objects"] and out["stage"] == lay["stage"] and out["controllers"] == lay["controllers"]
        for a, b in zip(lay["strips"], out["strips"], strict=True):
            assert a.items() <= (b | {"reverse": b["reverse"]}).items(), f.name


@pytest.mark.parametrize("bad", [
    {"layout": None}, {"layout": {}}, {"layout": {"strips": [1]}}, {"layout": {"strips": [{"leds": "x"}]}},
    {"layout": {"strips": [{}] * 257}}, {"layout": {"strips": [{}], "objects": [{"kind": "bomba"}]}}, {"name": " \x00 "},
    {"image": "data:image/svg+xml;base64,AAAA"}, {"image": "data:image/jpeg;base64,PHN2Zz4="}])
def test_bad_stages_are_rejected(client, bad):
    login(client)
    assert save(client, **bad).status_code == 400
    raw = '{"name": "x", "layout": {"strips": [{"x": NaN}]}}'
    assert client.post(API, content=raw, headers=CSRF).status_code == 400
    assert client.get(API).json()["stages"] == []


def test_limits(client, monkeypatch):
    login(client)
    monkeypatch.setattr(mixlight_stages, "MAX_PER_USER", 2)
    assert [save(client).status_code for _ in range(3)] == [201, 201, 409]
    assert client.post(API, content=b" " * (mixlight_stages.MAX_BODY + 1), headers=CSRF).status_code == 413


def test_send_to_mixlight_and_admin_panel(client, monkeypatch):
    sent = []
    monkeypatch.setattr(mail, "send", lambda s, to, subject, body: sent.append((to, subject, body)) or True)
    login(client)
    save(client)
    assert not sent                                                              # guardar no avisa
    sid = save(client, name="Para el bar", send=True, message="Son 40 m²\n¿Precio?").json()["id"]
    to, subject, text = sent[-1]
    assert to == client.app.state.settings.support_email and "Para el bar" in subject
    assert "dj@example.com" in text and f"/mixlight/e/{sid}" in text and "40 m²\n¿Precio?" in text
    assert client.get("/api/v1/admin/stages").status_code == 403
    assert client.delete(f"/api/v1/admin/stages/{sid}", headers=CSRF).status_code == 403
    with client.app.state.sessionmaker() as db:
        db.query(User).one().is_admin = True
        db.commit()
    rows = {r["name"]: r for r in client.get("/api/v1/admin/stages").json()["stages"]}
    assert rows["Para el bar"]["sent"] and rows["Para el bar"]["email"] == "dj@example.com" and not rows["Mi sala"]["sent"]
    assert client.get("/api/v1/admin/metrics").json()["stages"] == 2
    assert client.delete(f"/api/v1/admin/stages/{sid}", headers=CSRF).status_code == 200
    assert client.get(f"{API}/{sid}").status_code == 404


def test_deleted_with_the_account(client, tmp_path):
    login(client)
    save(client)
    assert client.post("/api/v1/account/delete", json={"password": "secreto123"}, headers=CSRF).status_code == 200
    with client.app.state.sessionmaker() as db:
        assert db.query(SharedStage).count() == 0
    assert not list((tmp_path / "files").rglob("*.jpg"))


def test_buttons_in_the_browser(client):
    """Reiniciar; guardar sin cuenta conserva lo hecho al volver; el enlace guardado se abre con todo."""
    sync_api = pytest.importorskip("playwright.sync_api")

    def relay(route):
        req = route.request
        headers = {k: v for k, v in req.headers.items() if k in ("content-type", "x-requested-with", "accept")}
        r = client.request(req.method, req.url.replace("http://mix.test", ""), content=req.post_data_buffer, headers=headers)
        route.fulfill(status=r.status_code, body=r.content, headers={"content-type": r.headers.get("content-type", "")})

    with sync_api.sync_playwright() as p:
        try:
            b = p.chromium.launch()
        except Exception as exc:  # noqa: BLE001 - sin Chromium instalado
            pytest.skip(f"sin Chromium para Playwright: {exc}")
        page = b.new_page(viewport={"width": 1280, "height": 860})
        errors, asked = [], []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("dialog", lambda d: (asked.append(d.message), d.accept()))
        # http://mix.test no es una página segura: sin esto el navegador no tiene compartir ni portapapeles
        page.add_init_script("""
          navigator.canShare = () => true;
          navigator.share = async (d) => { window.sharedWith = { type: d.files[0].type, size: d.files[0].size, text: d.text || "" }; };
          window.ClipboardItem = class { constructor(i) { this.i = i; } };
          Object.defineProperty(navigator, "clipboard", { value: { write: async ([c]) => { window.copied = (await c.i["image/png"]).type; } } });
        """)
        page.route("**/*", relay)
        ready = lambda: page.wait_for_function("window.mixlightStage !== undefined")  # noqa: E731
        lay = lambda: page.evaluate("window.mixlightStage.getLayout()")  # noqa: E731
        page.goto("http://mix.test/mixlight/escenario/")
        ready()
        fresh = lay()
        # «Reiniciar» quita solo las luces; sin cambios no pregunta
        page.click("#reset")
        empty = lay()
        assert not asked and empty["strips"] == [] and empty["objects"] == fresh["objects"] and empty["stage"] == fresh["stage"]
        assert page.inner_text("#selTitle").lower() == "sala sin luces"
        page.click("#testWave")                            # sin tiras no se rompe nada
        for _ in range(5):
            page.click("#addStrip")
        assert {s["segments"] for s in lay()["strips"]} == {1}      # una tira nueva, una parte
        page.click('[data-shape="circle"]')                # hay una elegida: le cambia la forma
        page.fill("#length", "300")
        page.press("#length", "Enter")
        got = lay()
        assert len(got["strips"]) == 5 and len(got["controllers"]) == 2 and got["strips"][4]["shape"] == "circle"
        assert got["strips"][4]["leds"] == 60 and len({(s["x"], s["y"]) for s in got["strips"]}) == 5
        page.click("#stripDel")                            # su placa se va con ella
        assert len(lay()["strips"]) == 4 and len(lay()["controllers"]) == 1
        page.click("#selAll")
        page.click("#delObj")
        assert lay()["strips"] == [] and lay()["objects"] == [] and not asked
        page.click('[data-shape="text"]')                  # nada elegido: añade una con esa forma
        assert lay()["strips"][0]["text"] == "MIX" and lay()["strips"][0]["segments"] == 3      # una por letra
        page.click('[data-shape="line"]')                  # y al dejar de ser un texto, una sola
        assert lay()["strips"][0]["segments"] == 1
        page.click("#reset")
        assert len(asked) == 1 and lay()["strips"] == []
        # teclas: Shift + arrastrar sube y baja sin mover; R gira; + y − cambian el tamaño
        page.click('[data-shape="line"]')
        s0 = lay()["strips"][0]
        box = page.locator("#view canvas").bounding_box()
        x, y = page.evaluate("""() => { const s = window.mixlightStage, L = s.getLayout().strips[0]; return s.screenOf(L.x, L.y, 0); }""")
        x, y = x + box["x"], y + box["y"]

        def drag(dx, dy):
            page.mouse.move(x, y)
            page.mouse.down()
            page.mouse.move(x + dx, y + dy, steps=3)
            page.mouse.up()
        page.keyboard.down("Shift")
        drag(5, -60)
        page.keyboard.up("Shift")
        s1 = lay()["strips"][0]
        assert s1["z"] > 0.3 and (s1["x"], s1["y"]) == (s0["x"], s0["y"])
        assert page.inner_text("#readout").startswith("Altura")
        page.keyboard.press("r")
        page.keyboard.press("r")
        page.keyboard.press("Shift+R")
        assert lay()["strips"][0]["angle"] == (s0["angle"] + 15) % 360
        page.keyboard.press("+")
        s2 = lay()["strips"][0]
        assert s2["length_cm"] > s1["length_cm"] and s2["leds"] > s1["leds"]
        page.keyboard.press("-")
        page.keyboard.press("-")
        assert lay()["strips"][0]["length_cm"] < s1["length_cm"]
        page.click("#addSpeaker")
        page.keyboard.press("+")
        box1 = lay()["objects"][-1]
        assert box1["width_m"] == 0.44 and box1["height_m"] == 1.76
        page.fill("#objW", "1")                            # escribiendo en un campo, las teclas son texto
        page.press("#objW", "r")
        assert lay()["objects"][-1]["angle"] == 0
        assert page.locator("#keyList").is_visible()
        page.click("#keysToggle")
        assert not page.locator("#keyList").is_visible()
        page.click('[data-stage="discoteca"]')             # el ejemplo vuelve con su botón
        page.wait_for_function("window.mixlightStage.getLayout().strips.length > 5")
        assert lay() == fresh and len(asked) == 2
        page.click("#addSpeaker")
        mine = lay()
        page.click("#share")
        page.wait_for_selector("#shOut:visible")
        page.click("#shSignup")
        page.wait_for_url("**/entrar?registro=1&next=*")
        assert "guardar%3D1" in page.url
        login(client)
        page.goto("http://mix.test/mixlight/escenario/?guardar=1")
        ready()
        page.wait_for_selector("#shForm:visible")
        assert lay() == mine
        page.wait_for_selector("#logout", state="attached")
        assert page.inner_text("#shTitle").lower() == "guardar y compartir"        # «Cerrar sesión» va arriba, no aquí
        page.fill("#shName", "Mi garaje")
        page.click("#shSave")
        page.wait_for_selector("#shDone:visible")
        url = page.input_value("#shUrl")
        assert "wa.me" in page.get_attribute("#shWa", "href")
        sid = url.rsplit("/", 1)[1]
        assert page.url.endswith(f"?s={sid}") and "Mi garaje" in page.inner_text("#sharedInfo")      # recargar no lo pierde
        img = client.get(f"/mixlight/e/{sid}.jpg").content
        assert img[:3] == b"\xff\xd8\xff" and len(img) > 10_000
        # compartir la imagen: el archivo de verdad va al menú del dispositivo, con el enlace; y copiarla
        assert page.evaluate("document.querySelector('#shImageShare').hidden") is False
        page.click("#shImageShare")
        page.wait_for_function("window.sharedWith")
        sent = page.evaluate("window.sharedWith")
        assert sent["type"] == "image/jpeg" and sent["size"] > 10_000 and url in sent["text"]
        page.click("#shImageCopy")
        page.wait_for_function("window.copied")
        assert page.evaluate("window.copied") == "image/png"
        with page.expect_download() as d:
            page.click("#shImage")
        assert d.value.suggested_filename == "mixlight.jpg"
        page.click("#shClose")
        page.goto(f"http://mix.test/mixlight/escenario/?s={sid}")
        ready()
        assert len(lay()["objects"]) == len(mine["objects"]) and "Mi garaje" in page.inner_text("#sharedInfo")
        page.click("#share")
        page.wait_for_selector("#shForm:visible")
        assert page.inner_text("#shSave") == "Guardar cambios"
        page.click("#shClose")
        page.click('[data-stage="rave"]')
        page.wait_for_function("window.mixlightStage.getLayout().stage.width_m === 26")
        assert "?" not in page.url and not page.locator("#sharedInfo").is_visible()
        # «Mis escenarios»: cargar el guardado, cambiarlo y guardar sobre él mismo
        page.click("#addSpeaker")
        n = len(asked)
        page.click("#mine")
        page.wait_for_selector("#mineList li")
        assert page.inner_text("#mineList b") == "Mi garaje" and "abierto ahora" not in page.inner_text("#mineList")
        page.wait_for_function("document.querySelector('#mineList img').naturalWidth === 1200")
        page.click("#mineList .primary")
        page.wait_for_selector("#mineDlg", state="hidden")
        assert len(asked) == n + 1 and page.url.endswith(f"?s={sid}")            # había cambios: pregunta antes
        assert len(lay()["objects"]) == len(mine["objects"]) and "Mi garaje" in page.inner_text("#sharedInfo")
        page.click("#addSpeaker")
        page.click("#share")
        page.wait_for_selector("#shForm:visible")
        assert page.input_value("#shName") == "Mi garaje"
        page.click("#shSave")
        page.wait_for_selector("#shDone:visible")
        page.click("#shClose")
        stages = client.get(API).json()["stages"]
        assert [x["id"] for x in stages] == [sid]
        assert len(client.get(f"{API}/{sid}").json()["layout"]["objects"]) == len(mine["objects"]) + 1
        page.reload()
        ready()
        assert len(lay()["objects"]) == len(mine["objects"]) + 1
        page.click("#mine")
        page.wait_for_selector("#mineList li")
        assert "abierto ahora" in page.inner_text("#mineList")
        page.click("#mineList .btn:not(.primary)")         # borrar
        page.wait_for_selector("#mineEmpty:visible")
        assert client.get(API).json()["stages"] == [] and "?" not in page.url
        # sin la sesión iniciada: entrar y volver a la lista
        client.cookies.clear()
        page.goto("http://mix.test/mixlight/escenario/")
        ready()
        page.click("#mine")
        page.click("#mineSignin")
        page.wait_for_url("**/entrar?next=*")
        assert "mis%3D1" in page.url
        assert client.post("/api/v1/auth/login", json={"email": "dj@example.com", "password": "secreto123"}).status_code == 200
        page.goto("http://mix.test/mixlight/escenario/?mis=1")
        ready()
        page.wait_for_selector("#mineEmpty:visible")
        page.goto("http://mix.test/mixlight/escenario/?s=000000000000")
        ready()
        assert lay()["strips"] and "ya no existe" in page.inner_text("#ml-toast")
        b.close()
    assert not errors


def test_zigzag_and_hooks_in_the_browser(client, tmp_path):
    """Zigzag y ganchos: del Configurador a la tienda, con las mismas medidas y lo que se añade al precio."""
    sync_api = pytest.importorskip("playwright.sync_api")

    def relay(route):
        req = route.request
        headers = {k: v for k, v in req.headers.items() if k in ("content-type", "x-requested-with", "accept", "x-lang")}
        r = client.request(req.method, req.url.replace("http://mix.test", ""), content=req.post_data_buffer, headers=headers)
        route.fulfill(status=r.status_code, body=r.content, headers={"content-type": r.headers.get("content-type", "")})

    with sync_api.sync_playwright() as p:
        try:
            b = p.chromium.launch()
        except Exception as exc:  # noqa: BLE001 - sin Chromium instalado
            pytest.skip(f"sin Chromium para Playwright: {exc}")
        page = b.new_page(viewport={"width": 1280, "height": 860})
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.route("**/*", relay)
        page.goto("http://mix.test/mixlight/escenario/?stage=habitacion")
        page.wait_for_function("window.mixlightStage !== undefined")
        lay = lambda: page.evaluate("window.mixlightStage.getLayout()")  # noqa: E731
        page.click("#reset")
        page.click("#stripDel") if page.is_visible("#stripDel") else None
        page.click('[data-shape="zigzag"]')                 # nada elegido: una tira nueva en zigzag
        page.fill("#length", "110")
        page.press("#length", "Enter")
        s = lay()["strips"][-1]
        assert s["shape"] == "zigzag" and s["length_cm"] == 105 and s["leds"] == 23      # 7 piezas · 117 cm de tira
        page.select_option("#mount", "tilt30")
        s = lay()["strips"][-1]
        assert s["mount"] == "tilt30" and page.is_visible("#sideFlip")
        page.screenshot(path=str(tmp_path / "zigzag_3d.png"))
        page.click('[data-shape="vline"]')                  # la vertical va en su base
        assert "mount" not in lay()["strips"][-1] and not page.is_visible("#mountField")
        cart = lay()
        cart["strips"] = [{**cart["strips"][-1], "shape": "zigzag", "length_cm": 105, "leds": 23, "mount": "tilt30", "x": .5, "y": .3, "angle": 0},
                          {"shape": "circle", "length_cm": 60, "x": .25, "y": .7, "controller": 0},
                          {"shape": "circle", "length_cm": 100, "x": .7, "y": .7, "controller": 0},
                          {"shape": "arc", "bend": 45, "length_cm": 10, "x": .5, "y": .55, "controller": 0}]
        page.evaluate("(l) => sessionStorage.setItem('mixlight.cart_layout', JSON.stringify(l))", cart)
        page.goto("http://mix.test/mixlight/tienda/?from=escenario")
        page.wait_for_function("document.querySelector('#total').textContent.match(/\\d/)")
        field = lambda i, f: page.input_value(f'[data-i="{i}"] [data-f="{f}"]')  # noqa: E731
        assert field(0, "shape") == "zigzag" and field(0, "length") == "105" and field(0, "mount") == "tilt30"
        assert [field(i, "piece") for i in (1, 2, 3)] == ["90", "45", "45"]     # la pieza que mejor encaja con su largo
        assert "3 × Gancho inclinado 30°" in page.inner_text("#lines")
        page.wait_for_function("document.querySelectorAll('#stage path').length === 4")
        page.screenshot(path=str(tmp_path / "zigzag_tienda.png"), full_page=True)
        total = page.inner_text("#total")
        page.select_option('[data-i="0"] [data-f="mount"]', "")
        page.wait_for_function("t => document.querySelector('#total').textContent !== t", arg=total)
        assert "Gancho" not in page.inner_text("#lines")
        page.select_option('[data-i="0"] [data-f="shape"]', "line")
        page.select_option('[data-i="0"] [data-f="finish"]', "aluminium")       # el aluminio lleva sus clips
        assert not page.is_visible('[data-i="0"] [data-f="mount"]')
        page.select_option('[data-i="3"] [data-f="shape"]', "chain")
        page.select_option('[data-i="3"] [data-piece="0"]', "90")
        assert "15 cm" in page.inner_text('[data-i="3"] .pieces li:first-child')
        assert not errors
        b.close()
