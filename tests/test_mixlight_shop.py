"""Tienda de controladores Mixlight: cálculo del carrito (sin web) y rutas (con FastAPI)."""

from __future__ import annotations

import ast
import copy
import json
import re
from pathlib import Path

import pytest

from rkbx_cloud import shop_pricing as sp

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "cloud" / "rkbx_cloud" / "web"


def settings(**changes):
    data = copy.deepcopy(sp.DEFAULT_SETTINGS)
    data.update(changes)
    return sp.validate_settings(data)


def line(result, key):
    return next(x for x in result["lines"] if x["key"] == key)


def user_layout(n=3, **extra):
    """Montaje real del usuario: tiras rectas de 70 cm, 14 puntos de luz, 3 partes, una placa."""
    return {"strips": [{"leds": 14, "segments": 3, "pin": p, "length_cm": 70, **extra}
                       for p in (32, 33, 27, 14)[:n]],
            "controllers": [{"name": "Placa 1"}], "stage": {"width_m": 4, "depth_m": 3}}


# ------------------------------------------------------------------ cálculo
def test_limits_match_lights_layout():
    layout = pytest.importorskip("rkbx_lights.layout")
    assert sp.MAX_STRIPS == layout.MAX_STRIPS and sp.MAX_BOARDS == layout.MAX_BOARDS
    assert sp.MAX_TOTAL_STRIPS == layout.MAX_TOTAL_STRIPS and sp.MAX_LEDS == layout.MAX_LEDS
    assert sp.CM_PER_LED == layout.CM_PER_LED
    assert set(layout.SHAPES) <= set(sp.SHAPES)


def test_simple_strip_by_hand():
    """Un metro de tira de 60 LED/m, sin acabado ni fuente: cuentas a mano."""
    st = settings(vat_pct=20.0, default_margin_pct=50.0, order_parts=[])
    st["labour"]["per_strip"] = 0
    st["cables"]["connectors_per_strip"] = 0
    st["cables"]["cable_m_per_strip"] = 0
    st["parts"]["board"]["price"] = None                  # placa con margen: 16,5 × 1,5 × 1,2
    r = sp.quote({"strips": [{"length_cm": 100}]}, {"finish": "bare", "psu": "none"}, st)
    assert [x["key"] for x in r["lines"]] == ["strip:ws2811-12v-60", "part:board"]
    strip = line(r, "strip:ws2811-12v-60")
    assert strip["qty"] == 1.0 and strip["unit_price"] == round(4.2 * 1.5 * 1.2, 2)
    assert strip["cost_total"] == 4.2 and strip["net_total"] == round(strip["total"] / 1.2, 2)
    assert line(r, "part:board")["total"] == round(16.5 * 1.5 * 1.2, 2)
    s = r["strips"][0]
    assert (s["leds"], s["pixels"], s["length_cm"]) == (60, 20, 100.0)
    assert r["totals"]["total"] == round(strip["total"] + line(r, "part:board")["total"], 2)
    assert r["totals"]["margin_total"] == round(r["totals"]["net_total"] - r["totals"]["cost_total"], 2)
    assert any(w["code"] == "own_psu" for w in r["warnings"])


def test_rounds_up_to_minimum_cut():
    st = settings()
    r = sp.quote({"strips": [{"length_cm": 71}]}, {"strip_type": "ws2811-12v-30"}, st)
    s = r["strips"][0]
    # 30 LED/m, corte cada 3 LEDs = 10 cm → 71 cm se cortan a 80 cm: 24 LEDs, 8 puntos de luz
    assert (s["length_cm"], s["leds"], s["pixels"]) == (80.0, 24, 8)
    # sin largo: puntos de luz × 5 cm (como layout.py)
    r = sp.quote({"strips": [{"leds": 10}]}, None, st)
    assert r["strips"][0]["requested_cm"] == 50.0 and r["strips"][0]["pixels"] == 10


def test_users_real_layout():
    """3 y 4 tiras de 70 cm, 60 LED/m: 14 puntos de luz cada una, fuente de 60 W, una placa."""
    st = settings()
    for n, metres in ((3, 2.1), (4, 2.8)):
        r = sp.quote(user_layout(n), {"finish": "diffuser"}, st)
        assert [s["pixels"] for s in r["strips"]] == [14] * n
        assert not [w for w in r["warnings"] if w["code"] == "pixels_differ"]
        assert r["meters"] == metres and r["boards"] == 1
        watts = metres * 14.4 + 1.0
        assert r["power"]["watts"] == round(watts, 1)
        assert r["power"]["needed_w"] == pytest.approx(watts * 1.25, abs=0.06)
        assert r["power"]["psu"] == "psu-12v-60"
        assert line(r, "part:profile")["qty"] == metres
        assert line(r, "part:end_cap")["qty"] == 2 * n
        assert line(r, "part:clip")["qty"] == round(2 * metres + 0.4999)
        assert line(r, "part:connector")["qty"] == n and line(r, "part:cable")["qty"] == 2.0 * n
        assert line(r, "part:board")["unit_price"] == 49.0
        assert r["totals"]["total"] == round(sum(x["total"] for x in r["lines"]), 2)


def test_shapes_use_flexible_profile_and_corners():
    st = settings()
    lay = {"strips": [{"length_cm": 100, "shape": "arc"}, {"length_cm": 100, "shape": "circle"},
                      {"length_cm": 100, "shape": "corner"}, {"length_cm": 100, "shape": "rect"},
                      {"length_cm": 100, "shape": "vline", "z": 1.2}, {"length_cm": 100, "shape": "zigzag"}]}
    r = sp.quote(lay, {"finish": "diffuser"}, st)
    assert line(r, "part:profile_flex")["qty"] == 2.0
    assert line(r, "part:profile")["qty"] == 4.0
    assert line(r, "part:corner")["qty"] == 5               # esquina 1 + rectángulo 4
    assert r["strips"][5]["shape"] == "line"                # forma desconocida → recta
    bare = sp.quote(lay, {"finish": "bare"}, st)
    assert not [x for x in bare["lines"] if x["kind"] == "finish"]
    neon = sp.quote(lay, {"finish": "neon"}, st)
    assert line(neon, "part:neon")["qty"] == 6.0            # la misma funda para rectas y curvas


def test_boards_split_and_warnings():
    st = settings()
    lay = {"strips": [{"length_cm": 50, "controller": 0}] * 5 + [{"length_cm": 50, "controller": 1}],
           "controllers": [{"name": "A"}, {"name": "B"}, {"name": "C"}]}
    r = sp.quote(lay, None, st)
    assert r["boards"] == 4                                  # A: 5 tiras → 2 placas; B: 1; C vacía: 1
    codes = {w["code"] for w in r["warnings"]}
    assert {"board_split", "empty_board"} <= codes
    assert r["strips"][5]["controller"] == 2
    many = sp.quote({"strips": [{"length_cm": 30}] * 40}, None, st)
    assert len(many["strips"]) == 32 and "too_many_strips" in {w["code"] for w in many["warnings"]}


def test_power_supply_choice():
    st = settings()
    big = {"strips": [{"length_cm": 500}] * 8, "controllers": [{}, {}]}
    r = sp.quote(big, {"strip_type": "ws2811-12v-120"}, st)       # 40 m × 24 W = 960 W
    assert r["power"]["psu"] is None and "no_psu" in {w["code"] for w in r["warnings"]}
    assert not [x for x in r["lines"] if x["kind"] == "psu"]
    r = sp.quote(user_layout(4), {"psu": "psu-12v-36"}, st)
    assert "psu_small" in {w["code"] for w in r["warnings"]} and line(r, "psu:psu-12v-36")
    r = sp.quote(user_layout(4), {"psu": "psu-12v-150"}, st)
    assert r["power"]["psu"] == "psu-12v-150" and r["power"]["auto_psu"] == "psu-12v-60"
    st5 = settings(psus=[dict(sp.DEFAULT_SETTINGS["psus"][1], id="psu-5v", volts=5)] + sp.DEFAULT_SETTINGS["psus"])
    r = sp.quote(user_layout(1), {"psu": "psu-5v"}, st5)
    assert "psu_volts" in {w["code"] for w in r["warnings"]}


def test_fixed_price_and_item_margin():
    st = settings()
    st["parts"]["cable"]["margin_pct"] = 0.0
    st["strip_types"][1]["price_per_m"] = 10.0
    r = sp.quote(user_layout(1), None, st)
    assert line(r, "strip:ws2811-12v-60")["unit_price"] == 10.0
    cable = line(r, "part:cable")
    assert cable["unit_price"] == round(0.6 * 1.21, 2) and abs(cable["margin_total"]) <= 0.02   # céntimos del PVP


def test_invalid_choices_and_layouts():
    st = settings()
    with pytest.raises(sp.ShopError):
        sp.quote(user_layout(), {"strip_type": "nope"}, st)
    with pytest.raises(sp.ShopError):
        sp.quote(user_layout(), {"psu": "nope"}, st)
    for bad in (None, {}, {"strips": []}, {"strips": "x"}):
        with pytest.raises(sp.ShopError):
            sp.quote(bad, None, st)


def test_validate_settings_reports_problems():
    data = copy.deepcopy(sp.DEFAULT_SETTINGS)
    data["vat_pct"] = -5
    data["strip_types"][0]["leds_per_cut"] = 4                # no es múltiplo de 3
    data["finishes"][1]["curved_part"] = "missing"
    data["psus"].append(dict(data["psus"][0]))                # id repetido
    with pytest.raises(sp.SettingsError) as exc:
        sp.validate_settings(data)
    msgs = [m for m, _p in exc.value.problems]
    assert "Valor no válido en {field}" in msgs
    assert "El corte mínimo debe ser múltiplo de los LEDs por punto de luz ({field})" in msgs
    assert "El artículo {id} no existe ({field})" in msgs
    assert "Identificador vacío o repetido en {field}" in msgs
    assert sp.validate_settings({})["vat_pct"] == 21.0       # lo que falta: valores iniciales


def test_printed_parts():
    """Piezas 3D: las mismas que genera ``lights stl``, con gramos estimados y sin tocar lo que paga el cliente."""
    stl = pytest.importorskip("rkbx_lights.stl")
    st = settings()
    assert [p["id"] for p in st["printed_parts"]] == [p.name for p in stl.module_parts()]
    for p in st["printed_parts"]:
        assert p["grams"] > 0 and p["filament"] == ("diffuser" if "difusor" in p["id"] else "body")
    old = copy.deepcopy(sp.DEFAULT_SETTINGS)                  # versión guardada antes de existir las piezas
    del old["filaments"], old["printed_parts"]
    assert sp.validate_settings(old)["printed_parts"] == st["printed_parts"]
    before = sp.public_view(sp.quote(user_layout(), None, st))
    assert "printing" not in before
    empty = copy.deepcopy(st)                                 # vacío = vuelve la estimación
    empty["printed_parts"][0]["grams"] = empty["filaments"][0]["cost_per_kg"] = None
    assert sp.validate_settings(empty) == st
    st["filaments"][0]["cost_per_kg"], st["printed_parts"][0]["grams"] = 20, 35.5
    st = sp.validate_settings(st)
    assert st["printed_parts"][0]["grams"] == 35.5
    assert sp.public_view(sp.quote(user_layout(), None, st)) == before
    assert "filament" not in json.dumps(sp.public_options(st, "es"))
    st["printed_parts"][0]["filament"], st["printed_parts"][1]["grams"] = "nope", -1
    with pytest.raises(sp.SettingsError) as exc:
        sp.validate_settings(st)
    assert len(exc.value.problems) == 2


def _print(strip):
    return sp.quote({"strips": [strip]}, None, settings())["printing"]["strips"][0]


@pytest.mark.parametrize("strip,pieces", [
    ({"length_cm": 70}, {"recta": 4, "recta_final": 1, "recta_difusor": 5}),
    ({"length_cm": 60, "segments": 2, "gap_cm": 20}, {"recta": 2, "recta_final": 2, "recta_difusor": 4}),
    ({"shape": "circle", "length_cm": 120}, {"curva45": 8, "curva45_difusor": 8}),
    ({"shape": "circle", "length_cm": 240}, {"curva22": 16, "curva22_difusor": 16}),
    ({"shape": "arc", "bend": 90, "length_cm": 60}, {"curva22": 3, "curva22_final": 1, "curva22_difusor": 4}),
    ({"shape": "corner", "length_cm": 45}, {"recta": 1, "esquina90": 1, "recta_final": 1, "recta_difusor": 2,
                                            "esquina90_difusor_a": 1, "esquina90_difusor_b": 1}),
    ({"shape": "rect", "ratio": 2, "length_cm": 90}, {"esquina90": 4, "recta": 2, "recta_difusor": 2,
                                                      "esquina90_difusor_a": 4, "esquina90_difusor_b": 4}),
    ({"shape": "vline", "length_cm": 75}, {"vertical": 4, "vertical_final": 1, "vertical_difusor": 5,
                                           "vertical_base": 1}),
])
def test_printing_generic_shapes_add_modules(strip, pieces):
    r = _print(strip)
    assert r["method"] == "modules" and {p["id"]: p["qty"] for p in r["pieces"]} == pieces
    grams = {p["id"]: p["grams"] for p in settings()["printed_parts"]}
    assert r["grams"] == pytest.approx(sum(grams[k] * n for k, n in pieces.items()), abs=0.1)


def test_printing_custom_figure_by_segments():
    """Figura dibujada: se calcula a medida, tramo a tramo; y lo que no sale con módulos, también."""
    path = {"shape": "path", "points": [[0, 0], [0.7, 0], [0.7, 0.3]]}
    r = _print(path)
    assert r["method"] == "custom" and [s["length_cm"] for s in r["segments"]] == [70, 30]
    assert r["cost"] == pytest.approx(sum(s["cost"] for s in r["segments"]), abs=0.02)
    assert len(_print({**path, "closed": True})["segments"]) == 3
    assert _print({"shape": "circle", "length_cm": 60})["method"] == "custom"       # demasiado cerrado
    q = sp.quote({"strips": [path]}, None, settings())
    assert q["strips"][0]["requested_cm"] == 100
    assert q["printing"]["cost_with"] == round(q["totals"]["cost_total"] + q["printing"]["cost"], 2)
    assert q["printing"]["margin_with"] == round(q["totals"]["margin_total"] - q["printing"]["cost"], 2)
    for pts in (None, [], [[0, 0]], [["x", 1], [None, 2]]):
        with pytest.raises(sp.ShopError):
            sp.quote({"strips": [{"shape": "path", "points": pts}]}, None, settings())


def test_public_view_hides_costs():
    r = sp.public_view(sp.quote(user_layout(), None, settings()))
    text = json.dumps(r)
    assert "cost" not in text and "margin" not in text
    opts = sp.public_options(settings(), "en")
    assert "cost" not in json.dumps(opts) and opts["strip_types"][1]["label"].endswith("LEDs/m")


# ------------------------------------------------------------------ web
from rkbx_cloud import i18n  # noqa: E402  (sin FastAPI)

H = {"X-Requested-With": "rkbx"}


@pytest.fixture
def env(tmp_path):
    for mod in ("fastapi", "sqlalchemy", "httpx"):
        pytest.importorskip(mod)
    from fastapi.testclient import TestClient
    from rkbx_cloud.app import create_app
    from rkbx_cloud.settings import Settings
    s = Settings(base_url="http://testserver", secret_key="k" * 32,
                 database_url=f"sqlite:///{tmp_path / 'db.sqlite'}", local_storage_dir=str(tmp_path / "st"),
                 cleanup_interval_h=0)
    app = create_app(s)
    return app, TestClient(app, follow_redirects=False)


def login(app, client, email="dj@example.com", admin=False):
    from rkbx_cloud.db import User
    r = client.post("/api/v1/auth/register", json={"email": email, "password": "secreto123", "accept_terms": True})
    assert r.status_code == 201, r.text
    with app.state.sessionmaker() as db:
        u = db.query(User).filter(User.email == email).one()
        u.is_admin = admin
        db.commit()


def test_pages_and_languages(env):
    app, c = env
    r = c.get("/mixlight/tienda/")
    assert r.status_code == 200 and '<html lang="es">' in r.text and "Guardar presupuesto" in r.text
    r = c.get("/en/mixlight/tienda/")
    assert r.status_code == 200 and '<html lang="en">' in r.text and "Save quote" in r.text
    assert c.get("/mixlight/tienda").status_code == 308
    assert c.get("/mixlight/tienda/shop.css").headers["content-type"].startswith("text/css")
    assert c.get("/mixlight/admin/costes").headers["location"] == "/entrar"
    assert c.get("/en/mixlight/admin/costes").headers["location"] == "/en/login"
    login(app, c)
    assert c.get("/mixlight/admin/costes").headers["location"] == "/mixlight/tienda/"


def test_admin_reaches_costs_from_menus(env):
    """El panel de costes se alcanza desde «Administración» y desde la portada de Mixlight, sin saber la URL."""
    app, c = env
    assert c.get("/api/v1/session").json()["is_admin"] is False
    home = c.get("/mixlight/").text
    assert 'id="navAdmin" href="/mixlight/admin/costes" hidden' in home       # solo la enseña el JS a un admin
    login(app, c, admin=True)
    assert c.get("/api/v1/session").json()["is_admin"] is True
    assert 'href="/mixlight/admin/costes"' in c.get("/admin").text
    assert 'href="/en/mixlight/admin/costes"' in c.get("/en/admin").text
    assert 'href="/en/mixlight/admin/costes"' in c.get("/en/mixlight/").text


def test_admin_goes_to_admin_not_account(env):
    """A un administrador la revisión le devuelve al panel; al resto, a «Mi cuenta»."""
    app, c = env
    login(app, c)
    assert 'href="/cuenta"' in c.get("/r/").text
    login(app, c, email="jefe@example.com", admin=True)
    assert 'href="/admin"' in c.get("/r/").text and 'href="/cuenta"' not in c.get("/r/").text
    assert 'href="/en/admin"' in c.get("/en/r/").text


def test_public_api_and_checkout_disabled(env):
    app, c = env
    o = c.get("/mixlight/api/shop/options").json()
    assert o["payment_available"] is False and o["logged_in"] is False and o["settings_version"] == 0
    lay = c.get("/mixlight/api/shop/example-layout").json()
    r = c.post("/mixlight/api/shop/quote", json={"layout": lay, "choices": {"finish": "diffuser"}})
    assert r.status_code == 200 and "cost_total" not in r.json()["totals"]
    assert r.headers["cache-control"] == "no-store"
    r = c.post("/mixlight/api/shop/quote", json={"layout": {"strips": [{"length_cm": 100}] * 2},
                                                 "choices": {"psu": "none"}}, headers={"x-lang": "en"})
    w = {x["code"]: x["text"] for x in r.json()["warnings"]}
    assert set(w) == {"own_psu"} and w["own_psu"].startswith("No power supply: you need a 12 V one")
    r = c.post("/mixlight/api/shop/checkout", json={})
    assert r.status_code == 503 and r.json()["error"] == "El pago de la tienda aún no está disponible"
    r = c.post("/mixlight/api/shop/checkout", json={}, headers={"x-lang": "en"})
    assert r.json()["error"] == "Shop payment is not available yet"
    r = c.post("/mixlight/api/shop/quote", json={"layout": {}, "choices": {"strip_type": "x"}})
    assert r.status_code == 400
    assert c.post("/mixlight/api/shop/quote", content=b"x" * 300_000).status_code == 413


def test_save_quotes(env):
    app, c = env
    lay = c.get("/mixlight/api/shop/example-layout").json()
    assert c.post("/mixlight/api/shop/quotes", json={"layout": lay}).status_code == 401
    login(app, c)
    assert c.post("/mixlight/api/shop/quotes", json={"layout": lay}).status_code == 403   # sin cabecera CSRF
    r = c.post("/mixlight/api/shop/quotes", json={"layout": lay, "choices": {"finish": "neon"}}, headers=H)
    assert r.status_code == 201 and "cost_total" not in json.dumps(r.json())
    mine = c.get("/mixlight/api/shop/quotes").json()["quotes"]
    assert len(mine) == 1 and mine[0]["result"]["finish"]["id"] == "neon"
    assert c.get("/mixlight/api/shop/admin/quotes").status_code == 403


def test_admin_settings_versions_and_simulate(env):
    app, c = env
    login(app, c, "boss@example.com", admin=True)
    d = c.get("/mixlight/api/shop/admin/settings").json()
    assert d["version"] == 0 and d["versions"] == []
    assert c.get("/mixlight/admin/costes").status_code == 200
    st = d["settings"]
    st["vat_pct"] = 10.0
    r = c.put("/mixlight/api/shop/admin/settings", json={"settings": st, "note": "IVA 10"}, headers=H)
    assert r.status_code == 200 and r.json()["version"] == 1
    assert c.get("/mixlight/api/shop/options").json()["vat_pct"] == 10.0
    bad = copy.deepcopy(st)
    bad["psus"] = []
    r = c.put("/mixlight/api/shop/admin/settings", json={"settings": bad}, headers={**H, "x-lang": "en"})
    assert r.status_code == 400 and r.json()["error"].startswith("Invalid settings: At least one entry")
    lay = c.get("/mixlight/api/shop/example-layout").json()
    sim = c.post("/mixlight/api/shop/admin/simulate", json={"layout": lay}, headers=H).json()
    assert sim["vat_pct"] == 10.0 and "cost_total" in sim["totals"]
    draft = copy.deepcopy(st)
    draft["default_margin_pct"] = 0.0
    sim2 = c.post("/mixlight/api/shop/admin/simulate", json={"layout": lay, "settings": draft}, headers=H).json()
    assert sim2["totals"]["margin_total"] < sim["totals"]["margin_total"]
    r = c.post("/mixlight/api/shop/admin/settings/1/restore", headers=H)
    assert r.json()["version"] == 2
    vers = c.get("/mixlight/api/shop/admin/settings").json()["versions"]
    assert [v["version"] for v in vers] == [2, 1] and vers[1]["note"] == "IVA 10"
    assert c.post("/mixlight/api/shop/admin/settings/99/restore", headers=H).status_code == 404
    c.post("/mixlight/api/shop/quotes", json={"layout": lay}, headers=H)
    q = c.get("/mixlight/api/shop/admin/quotes").json()["quotes"]
    assert q[0]["email"] == "boss@example.com" and "cost_total" in q[0]["result"]["totals"]


# ------------------------------------------------------------------ traducciones
def test_server_messages_translated():
    pytest.importorskip("fastapi")
    pytest.importorskip("sqlalchemy")
    from rkbx_cloud import mixlight_shop
    missing = []
    for f in ("mixlight_shop.py", "shop_pricing.py"):
        tree = ast.parse((ROOT / "cloud" / "rkbx_cloud" / f).read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            name = getattr(node.func, "id", None) or getattr(node.func, "attr", None)
            idx = {"ServiceError": 1, "ShopError": 0, "bad": 0, "warn": 1}.get(name)
            if idx is not None and len(node.args) > idx:
                msg = node.args[idx]
                if isinstance(msg, ast.JoinedStr):
                    continue
                if isinstance(msg, ast.Constant) and isinstance(msg.value, str) and msg.value not in i18n.EN:
                    missing.append(msg.value)
    assert not missing, missing
    for es, en in mixlight_shop.EN.items():
        assert set(re.findall(r"{(\w+)}", es)) == set(re.findall(r"{(\w+)}", en)), es
    for st in sp.DEFAULT_SETTINGS["strip_types"] + sp.DEFAULT_SETTINGS["finishes"] + sp.DEFAULT_SETTINGS["psus"] + \
            list(sp.DEFAULT_SETTINGS["parts"].values()):
        assert st.get("label_en"), st


PAGES = [(WEB / f"{n}.html", WEB / "i18n" / f"{n}.en.json") for n in ("mixlight_shop", "mixlight_costs")]


@pytest.mark.parametrize("page,pairs", PAGES, ids=lambda p: p.name)
def test_page_translations(page, pairs):
    from test_cloud_i18n import ALLOWED, SPANISH, _visible_text
    data = json.loads(pairs.read_text(encoding="utf-8"))
    html = page.read_text(encoding="utf-8")
    assert not [k for k in data if not k.startswith("//") and k not in html]
    out = i18n.translate_html(html, i18n.load_pairs(pairs), "en")
    left = [t for t in _visible_text(out)
            if SPANISH.search(re.sub(r"\$\{[^}]*\}", "", t)) and t not in ALLOWED]
    assert not left, left[:10]


def test_cable_between_parts_adds_cable_and_connectors():
    """Partes separadas por cable (gap_cm): más metros de cable y 2 conectores por unión."""
    from rkbx_cloud import shop_pricing as sp
    st = sp.DEFAULT_SETTINGS
    base = {"strips": [{"leds": 14, "segments": 3, "length_cm": 70}], "controllers": [{"name": "Placa 1"}]}
    gap = {"strips": [{"leds": 14, "segments": 3, "length_cm": 70, "gap_cm": 50}], "controllers": [{"name": "Placa 1"}]}

    def qty(q, part):
        return sum(l["qty"] for l in q["lines"] if l.get("key") == "part:" + part)
    a, b = sp.quote(base, {}, st), sp.quote(gap, {}, st)
    assert abs(qty(b, "cable") - qty(a, "cable") - 1.0) < 1e-6          # 2 uniones × 50 cm
    assert qty(b, "connector") - qty(a, "connector") == 4


def test_public_quote_is_simple():
    """Pedido del usuario: el cliente ve controladores (hasta 4 tiras cada uno), tiras y fuente."""
    lay = {"strips": [{"leds": 14, "segments": 3, "length_cm": 70} for _ in range(6)]}
    r = sp.public_view(sp.quote(lay, None, settings()))
    assert r["boards"] == 2 and set(r["groups"]) == {"controller", "strips", "psu"}
    assert round(sum(r["groups"].values()), 2) == r["totals"]["total"]
