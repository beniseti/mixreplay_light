"""Tienda de controladores Mixlight: cálculo del carrito (sin web) y rutas (con FastAPI)."""

from __future__ import annotations

import ast
import copy
import json
import math
import re
from pathlib import Path

import pytest

from rkbx_cloud import shop_pricing as sp

ROOT = Path(__file__).resolve().parents[2]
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
    assert set(layout.MOUNTS) == set(sp.MOUNTS) and layout.ZIGZAG_CM == sp.ZIGZAG_CM and layout.ZIGZAG_RUN == sp.ZIGZAG_RUN


def test_simple_strip_by_hand():
    """Un metro de tira de 60 LED/m con perfil impreso: cuentas a mano."""
    st = settings(vat_pct=20.0, default_margin_pct=50.0, order_parts=[])
    st["labour"]["per_strip"] = 0
    st["cables"]["connectors_per_strip"] = 0
    st["cables"]["cable_m_per_strip"] = 0
    st["parts"]["board"]["price"] = None                  # placa con margen: 16,5 × 1,5 × 1,2
    r = sp.quote({"strips": [{"length_cm": 100}]}, None, st)
    assert [x["key"] for x in r["lines"]] == ["strip:ws2811-12v-60", "printed", "sleeves", "psu:psu-12v-36", "part:board"]
    strip = line(r, "strip:ws2811-12v-60")
    assert strip["qty"] == 1.0 and strip["unit_price"] == round(4.2 * 1.5 * 1.2, 2)
    assert strip["cost_total"] == 4.2 and strip["net_total"] == round(strip["total"] / 1.2, 2)
    assert line(r, "part:board")["total"] == round(16.5 * 1.5 * 1.2, 2)
    # 25 g cada 15 cm, 20 €/kg, en piezas enteras: 100 cm → 7 piezas
    assert line(r, "printed")["total"] == round(25 / 15 * 100 * 20 / 1000 * 1.5 * 1.2 * 1.05, 2)
    assert line(r, "sleeves")["qty"] == 3 and line(r, "sleeves")["total"] == round(3 * .7, 2)      # 7 piezas, 6 uniones: una sí y otra no
    s = r["strips"][0]
    assert (s["leds"], s["pixels"], s["length_cm"]) == (60, 20, 100.0)
    assert r["totals"]["total"] == round(sum(x["total"] for x in r["lines"]), 2)
    assert r["totals"]["margin_total"] == round(r["totals"]["net_total"] - r["totals"]["cost_total"], 2)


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
        r = sp.quote(user_layout(n), {"finish": "aluminium"}, st)
        assert [s["pixels"] for s in r["strips"]] == [14] * n
        assert not [w for w in r["warnings"] if w["code"] == "pixels_differ"]
        assert r["meters"] == metres and r["boards"] == 1
        watts = metres * 14.4 + 1.0
        (c,) = r["controllers"]
        assert c["watts"] == r["power"]["watts"] == round(watts, 1) and c["strips"] == list(range(1, n + 1))
        assert c["needed_w"] == pytest.approx(watts * 1.25, abs=0.06) and c["psu"] == "psu-12v-60"
        assert line(r, "part:profile")["qty"] == metres
        assert line(r, "part:end_cap")["qty"] == 2 * n
        assert line(r, "part:clip")["qty"] == round(2 * metres + 0.4999)
        assert line(r, "part:connector")["qty"] == n and line(r, "part:cable")["qty"] == 2.0 * n
        assert line(r, "part:board")["unit_price"] == 49.0
        assert r["totals"]["total"] == round(sum(x["total"] for x in r["lines"]), 2)


def test_profile_aluminium_only_for_straight():
    """El aluminio, solo en rectas y verticales (6,95 €/m); lo demás se imprime en 3D, 25 g cada 15 cm."""
    st = settings()
    lay = {"strips": [{"length_cm": 100, "shape": x} for x in ("arc", "circle", "corner", "rect", "vline", "line", "espiral")]}
    r = sp.quote(lay, {"finish": "aluminium"}, st)
    assert [s["finish"] for s in r["strips"]] == ["printed"] * 4 + ["aluminium"] * 3
    assert line(r, "part:profile")["qty"] == 3.0 and line(r, "part:profile")["unit_cost"] == 6.95
    # el impreso va en piezas de 15 cm enteras: 100 cm → 7 piezas (105 cm, 175 g)
    assert line(r, "printed")["qty"] == 4.2 and line(r, "part:end_cap")["qty"] == 6
    assert line(r, "printed_base")["qty"] == 1
    # más 5,3 g por embellecedor: 3 en las abiertas, 4 en las cerradas y ninguno en el aluminio
    assert [s["grams"] for s in r["strips"]] == [190.9, 196.2, 190.9, 196.2, 100.0, 0, 0]
    assert r["printing"]["meters"] == 4.2 and r["printing"]["grams"] == 874.2
    assert r["strips"][6]["shape"] == "line"                 # forma desconocida → recta
    mix = sp.quote({"strips": [{"length_cm": 100, "finish": "aluminium"}, {"length_cm": 100}]}, None, st)
    assert [s["finish"] for s in mix["strips"]] == ["aluminium", "printed"] and "+" in mix["finish"]["id"]


def test_combined_shape():
    """Forma compuesta (ejemplo del usuario): curva 90°, recta, recta, curva −90°."""
    st = settings()
    pieces = [{"kind": "curve", "deg": 90}, {"kind": "line"}, {"kind": "line", "cm": 20}, {"kind": "curve", "deg": -90}]
    r = sp.quote({"strips": [{"shape": "chain", "pieces": pieces, "length_cm": 999}]}, {"finish": "aluminium"}, st)
    s = r["strips"][0]
    assert s["tramos"] == [30, 15, 20, 30] and s["requested_cm"] == 95 and s["length_cm"] == 95
    assert s["finish"] == "printed" and not r["warnings"]
    ok = [{"kind": "curve", "deg": -90, "cm": 15}]                # la pieza más cerrada: 90° en 15 cm
    r = sp.quote({"strips": [{"shape": "chain", "pieces": ok}, {"shape": "circle", "length_cm": 60}]}, None, st)
    assert not r["warnings"] and [s["profile_cm"] for s in r["strips"]] == [15, 60]
    tight = [{"kind": "curve", "deg": -180, "cm": 15}]
    r = sp.quote({"strips": [{"shape": "chain", "pieces": tight}, {"shape": "circle", "length_cm": 45}]}, None, st)
    assert [w["code"] for w in r["warnings"]] == ["tight_curve"] * 2 and r["warnings"][0]["params"]["cm"] == "30"
    for bad in (None, [], [{"kind": "x"}], "x"):
        with pytest.raises(sp.ShopError):
            sp.quote({"strips": [{"shape": "chain", "pieces": bad}]}, None, st)


def test_zigzag_is_charged_by_whole_pieces():
    """75 cm de punta a punta = 5 piezas de 15 cm, con 16,7 cm de tira cada una (cortada para que quepa)."""
    r = sp.quote({"strips": [{"shape": "zigzag", "length_cm": 75}]}, {"finish": "aluminium"}, settings())
    s = r["strips"][0]
    assert s["finish"] == "printed" and s["modules"] == 5 and s["requested_cm"] == 75
    assert s["profile_cm"] == pytest.approx(83.3) and s["length_cm"] == 80 and s["pixels"] == 16
    assert line(r, "printed")["qty"] == 0.833 and line(r, "strip:ws2811-12v-60")["qty"] == 0.8
    assert sp.quote({"strips": [{"shape": "zigzag", "length_cm": 70}]}, None, settings())["strips"][0]["modules"] == 5


def test_mounts_only_cost_when_chosen():
    """Ganchos y soportes: uno cerca de cada extremo y uno cada 60 cm. Sin elegirlos, ni una línea ni un céntimo más."""
    st = settings()

    def q(**s):
        return sp.quote({"strips": [s]}, None, st)

    base = q(length_cm=75)
    assert not [x for x in base["lines"] if x["key"].startswith("mount:")] and base["controllers"][0]["mounts"] == []
    for m, (_es, _en, key) in sp.MOUNTS.items():
        r = q(length_cm=75, mount=m)
        ln = line(r, "mount:" + m)
        assert ln["qty"] == 3 and ln["unit_cost"] == sp._r2(st["printing"][key] * 0.02)
        assert r["totals"]["total"] == pytest.approx(base["totals"]["total"] + ln["total"]) and ln["total"] > 0
        assert r["strips"][0]["grams"] == pytest.approx(base["strips"][0]["grams"] + 3 * st["printing"][key], abs=0.06)
        assert sp.public_view(r)["controllers"][0]["mounts"] == [{"id": m, "label": sp.MOUNTS[m][0], "qty": 3}]
    n = lambda **s: q(mount="hook", **s)["strips"][0]["mounts"]
    assert [n(length_cm=c) for c in (15, 60, 75, 120, 135)] == [2, 2, 3, 3, 4]
    assert n(shape="circle", length_cm=60) == 3 and n(shape="rect", length_cm=240) == 4
    assert n(length_cm=120, segments=4, gap_cm=20) == 8                       # cada parte cuelga por su lado
    for s in ({"shape": "vline"}, {"shape": "text", "text": "DJ"}, {"finish": "aluminium"}, {"mount": "cinta"}, {"mount": []}):
        s = {"length_cm": 75, **s}
        assert q(**{"mount": "hook", **s})["totals"] == q(**{**s, "mount": None})["totals"]


def test_old_layouts_and_settings_keep_their_price():
    """Curva de 90°, zigzag y ganchos no cambian el precio de nada que no los use (importes del 23 diciembre 2026);
    los embellecedores suman solo lo suyo."""
    saved = copy.deepcopy(sp.DEFAULT_SETTINGS)                 # ajustes guardados antes de los ganchos
    for k in [m[2] for m in sp.MOUNTS.values()] + ["mount_every_cm", "sleeve_grams", "sleeve_price"]:
        del saved["printing"][k]
    st = sp.validate_settings(saved)
    assert st == settings()
    lay = {"strips": [{"length_cm": 75}, {"shape": "vline", "length_cm": 100}, {"shape": "circle", "length_cm": 120},
                      {"shape": "rect", "length_cm": 240}, {"shape": "arc", "bend": 90, "length_cm": 30},
                      {"shape": "corner", "length_cm": 60}, {"shape": "text", "text": "DJ"}]}
    r = sp.quote(lay, None, st)
    # rectas de 5, 7 (100 cm) y 2 y 4 piezas (arco y esquina) y, cerrados, círculo de 8 y marco de 16
    assert line(r, "sleeves")["qty"] == 2 + 3 + 4 + 8 + 0 + 2
    assert r["totals"]["total"] == pytest.approx(360.9 + 19 * .7)
    r = sp.quote(sp.EXAMPLE_LAYOUT, None, st)
    assert line(r, "sleeves")["qty"] == sum(s["sleeves"] for s in r["strips"]) == 9
    assert r["totals"]["total"] == pytest.approx(176.53 + 9 * .7)


def test_drawn_figure():
    path = {"shape": "path", "points": [[0, 0], [0.7, 0], [0.7, 0.3]]}
    r = sp.quote({"strips": [path]}, None, settings())
    assert r["strips"][0]["tramos"] == [70, 30] and r["strips"][0]["requested_cm"] == 100
    assert len(sp.quote({"strips": [{**path, "closed": True}]}, None, settings())["strips"][0]["tramos"]) == 3
    for pts in (None, [], [[0, 0]], [["x", 1], [None, 2]]):
        with pytest.raises(sp.ShopError):
            sp.quote({"strips": [{"shape": "path", "points": pts}]}, None, settings())


def test_boards_split_and_warnings():
    st = settings()
    lay = {"strips": [{"length_cm": 50, "controller": 0}] * 5 + [{"length_cm": 50, "controller": 1}],
           "controllers": [{"name": "A"}, {"name": "B"}, {"name": "C"}]}
    r = sp.quote(lay, None, st)
    assert r["boards"] == 4                                  # A: 5 tiras → 2 placas; B: 1; C vacía: 1
    codes = {w["code"] for w in r["warnings"]}
    assert {"board_split", "empty_board"} <= codes
    assert [c["strips"] for c in r["controllers"]] == [[1, 2, 3, 4], [5], [6], []]
    assert r["strips"][5]["controller"] == 3
    assert sum(x["qty"] for x in r["lines"] if x["kind"] == "psu") == 4      # cada controlador, su fuente
    many = sp.quote({"strips": [{"length_cm": 30}] * 40}, None, st)
    assert len(many["strips"]) == 40 and many["boards"] == 10      # 4 por controlador, los que hagan falta
    assert {w["code"] for w in many["warnings"]} == {"board_split"}
    many = sp.quote({"strips": [{"length_cm": 30}] * 260}, None, st)
    assert len(many["strips"]) == 256 and "too_many_strips" in {w["code"] for w in many["warnings"]}


def test_each_controller_has_its_own_supply():
    """La potencia de cada fuente sale del largo de las tiras de su controlador."""
    st = settings()
    lay = {"strips": [{"length_cm": 100, "controller": 0}] + [{"length_cm": 90, "controller": 1}] * 4,
           "controllers": [{}, {}]}
    r = sp.quote(lay, {"psu": "none"}, st)                   # ya no se puede pedir sin fuente
    assert [c["psu"] for c in r["controllers"]] == ["psu-12v-36", "psu-12v-80"] and not r["warnings"]
    assert r["controllers"][1]["watts"] == round(3.6 * 14.4 + 1, 1)
    r = sp.quote({"strips": [{"length_cm": 200}] * 4}, None, st)   # 8 m: 117 W en blanco; el firmware limita a 80
    c0 = r["controllers"][0]
    assert [w["code"] for w in r["warnings"]] == ["power_limited"] and c0["psu"] == "psu-12v-80"
    need = math.ceil(c0["watts"])
    # lo que hace la placa: 76 W menos los 160 puntos en reposo, repartidos entre los 115,2 W de los LED
    assert need == 117 and r["warnings"][0]["params"]["pct"] == int(100 * (76 - 160 * 0.031) / 115.2) == 61
    assert c0["max_w"] == 80 and c0["max_m"] == 10 and r["warnings"][0]["params"]["max"] == "80"
    assert sp.public_view(r)["controllers"][0]["max_m"] == 10
    r = sp.quote({"strips": [{"length_cm": 130}] * 4}, None, st)   # 5,2 m: el blanco baja un 3 %, no se nota: sin aviso
    assert not r["warnings"] and r["controllers"][0]["psu"] == "psu-12v-80"
    r = sp.quote({"strips": [{"length_cm": 240}]}, None, st)       # 34,6 W: cabe en su salida
    assert not r["warnings"]
    r = sp.quote({"strips": [{"length_cm": 255}]}, None, st)       # 36,7 W por una salida de 3 A: baja sola
    w = r["warnings"]
    assert [x["code"] for x in w] == ["strip_power"] and w[0]["params"] == {"n": 1, "watts": "37", "max": "36", "pct": 97}
    r = sp.quote({"strips": [{"length_cm": 495}, {"length_cm": 90}]}, None, st)
    assert [x["params"]["pct"] for x in r["warnings"]] == [50]     # 72 W → 36; la otra tira, entera
    assert r["controllers"][0]["watts"] == round(36 + 0.9 * 14.4 + 1, 1)
    r = sp.quote({"strips": [{"length_cm": 500}] * 4}, None, st)      # 20 m
    assert {w["code"] for w in r["warnings"]} == {"strip_power", "board_length"} and not {w["code"] for w in sp.quote(
        {"strips": [{"length_cm": 500}]}, None, st)["warnings"]} & set(sp.OVER_LIMIT) and r["controllers"][0]["psu"] == "psu-12v-80"


def test_supply_is_never_bigger_than_the_board():
    """El jack de la placa aguanta 8 A: una fuente mayor no se elige aunque sea la única que llega."""
    lay = {"strips": [{"length_cm": 150}, {"length_cm": 150}, {"length_cm": 240}]}       # 78,8 W en blanco
    big = {"id": "big", "label": "100 W", "volts": 12, "watts": 100, "cost": 19}
    small = [p for p in sp.DEFAULT_SETTINGS["psus"] if p["watts"] < 80]
    r = sp.quote(lay, None, settings(psus=[*small, big]))
    assert r["controllers"][0]["psu"] is None and [w["code"] for w in r["warnings"]] == ["no_psu"]
    assert r["warnings"][0]["params"]["max"] == "96" and "no_psu" in sp.OVER_LIMIT
    # guardados antes del tope, sin ninguna que dé para la placa entera: entra la de 8 A y se conserva lo demás
    old = settings(psus=[*small, big])
    del old["board"]["max_psu_amps"]
    st = sp.validate_settings(old)
    assert st["board"]["max_psu_amps"] == 8 and [p["id"] for p in st["psus"]] == [*(p["id"] for p in small), "big", "psu-12v-96"]
    r = sp.quote(lay, None, st)
    assert r["controllers"][0]["psu"] == "psu-12v-96" and not r["warnings"] and sp.validate_settings(st) == st
    # quien ya tenía la de 80 W se queda como estaba
    old = settings()
    del old["board"]["max_psu_amps"]
    old["psus"] = [p for p in old["psus"] if p["watts"] <= 80]
    assert sp.validate_settings(old)["psus"] == old["psus"]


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
        sp.quote(user_layout(), {"finish": "nope"}, st)
    for bad in (None, {}, {"strips": []}, {"strips": "x"}):
        with pytest.raises(sp.ShopError):
            sp.quote(bad, None, st)


def test_validate_settings_reports_problems():
    data = copy.deepcopy(sp.DEFAULT_SETTINGS)
    data["vat_pct"] = -5
    data["strip_types"][0]["leds_per_cut"] = 4                # no es múltiplo de 3
    data["finishes"][1]["part"] = "missing"
    data["parts"]["cable"]["url"] = "javascript:alert(1)"
    data["psus"].append(dict(data["psus"][0]))                # id repetido
    with pytest.raises(sp.SettingsError) as exc:
        sp.validate_settings(data)
    msgs = [m for m, _p in exc.value.problems]
    assert "Valor no válido en {field}" in msgs
    assert "El corte mínimo debe ser múltiplo de los LEDs por punto de luz ({field})" in msgs
    assert "El artículo {id} no existe ({field})" in msgs
    assert "El enlace de compra debe empezar por http:// o https:// ({field})" in msgs
    assert "Identificador vacío o repetido en {field}" in msgs
    assert sp.validate_settings({})["vat_pct"] == 21.0       # lo que falta: valores iniciales


def test_purchase_links():
    """Enlace de compra de cada artículo: lo ve el administrador, nunca el cliente."""
    st = settings()
    for x in (st["strip_types"][1], st["parts"]["profile"], st["psus"][1], st["printing"]):
        x["url"] = " https://tienda.example/ref "
    st = sp.validate_settings(st)
    assert st["parts"]["profile"]["url"] == "https://tienda.example/ref" and st["parts"]["cable"]["url"] == ""
    r = sp.quote(user_layout(4), {"finish": "aluminium"}, st)
    assert {x["key"] for x in r["lines"] if x["url"]} == {"strip:ws2811-12v-60", "part:profile", "psu:psu-12v-60"}
    st["finishes"][1]["url"] = "https://tienda.example/aluminio"     # el del perfil manda sobre el del artículo
    r = sp.quote(user_layout(4), {"finish": "aluminium"}, sp.validate_settings(st))
    assert line(r, "part:profile")["url"] == "https://tienda.example/aluminio"
    assert "tienda.example" not in json.dumps([sp.public_view(r), sp.public_options(st)])


def test_old_settings_are_upgraded():
    """Una versión guardada antes del cálculo por metro conserva sus costes y recibe los perfiles nuevos."""
    old = settings()
    del old["printing"]
    old["finishes"] = [{"id": "bare", "label": "LED sin cubrir", "straight_part": None, "curved_part": None}]
    old["parts"]["profile"]["cost"], old["parts"]["cable"]["cost"] = 3.2, 0.9
    old["parts"]["neon"] = {"label": "Neón", "unit": "m", "cost": 3.9}
    old["filaments"] = [{"id": "body", "label": "x", "cost_per_kg": 17.5}]
    old["board"] = {"part": "board", "max_strips": 4, "max_amps": 5}        # la placa anterior
    st = sp.validate_settings(old)
    assert [f["id"] for f in st["finishes"]] == ["printed", "aluminium"] and "neon" not in st["parts"]
    assert st["parts"]["profile"]["cost"] == 6.95 and st["parts"]["cable"]["cost"] == 0.9
    assert st["printing"]["cost_per_kg"] == 17.5 and st["printing"]["piece_grams"] == 25 and st["board"]["max_amps"] == 6.67
    assert st["board"]["max_m"] == 10 and 80 in [p["watts"] for p in st["psus"]]
    assert sp.validate_settings(st) == st


def test_public_view_hides_costs():
    r = sp.public_view(sp.quote(user_layout(), None, settings()))
    text = json.dumps(r)
    assert not [w for w in ("cost", "margin", "grams", "url", "unit", "net", "lines", "per_m\"") if w in text.replace("leds_per_m", "").replace("pixels_per_m", "")]
    opts = sp.public_options(settings(), "en")
    assert "cost" not in json.dumps(opts) and "price" not in json.dumps(opts) and opts["strip_types"][1]["label"].endswith("LEDs/m")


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
    assert "export function chainPoints" in c.get("/en/mixlight/tienda/figures.js").text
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
    r = c.post("/mixlight/api/shop/quote", json={"layout": lay, "choices": {"finish": "aluminium"}})
    assert r.status_code == 200 and set(r.json()) >= {"controllers", "extras", "total"} and not {"totals", "lines"} & set(r.json())
    assert r.headers["cache-control"] == "no-store"
    r = c.post("/mixlight/api/shop/quote", json={"layout": {"strips": [{"length_cm": 300}] * 4}}, headers={"x-lang": "en"})
    w = {x["code"]: x["text"] for x in r.json()["warnings"]}
    assert set(w) == {"board_length", "strip_power"} and w["board_length"].startswith("Controller 1 has 12 m of strip")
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
    r = c.post("/mixlight/api/shop/quotes", json={"layout": lay, "choices": {"finish": "aluminium"}}, headers=H)
    assert r.status_code == 201 and "cost_total" not in json.dumps(r.json())
    mine = c.get("/mixlight/api/shop/quotes").json()["quotes"]
    assert len(mine) == 1 and mine[0]["result"]["finish"]["id"] == "printed+aluminium"
    assert c.get("/mixlight/api/shop/admin/quotes").status_code == 403
    out = c.get("/api/v1/account/export").json()["shop_quotes"]          # «Descargar mis datos»: también, sin costes
    assert len(out) == 1 and out[0]["layout"] and "cost" not in json.dumps(out)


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


def test_separated_parts_are_cut_and_printed_one_by_one():
    """Pedido del usuario (23 dic 2026): una recta en partes separadas por cable. Cada parte lleva sus piezas."""
    st = settings()

    def strip(**kw):
        return sp.quote({"strips": [{"length_cm": 200, **kw}]}, None, st)["strips"][0]
    whole, joined, apart = strip(), strip(segments=4), strip(segments=4, gap_cm=20)
    assert whole["profile_cm"] == joined["profile_cm"] == 210 and joined["parts"] == 1
    assert (apart["parts"], apart["gap_cm"], apart["length_cm"], apart["profile_cm"]) == (4, 20, 200, 240)      # 4 × 60
    assert strip(gap_cm=20)["gap_cm"] == 0                                 # una sola parte: no hay cable
    alu = next(f["id"] for f in st["finishes"] if not f["printed"])
    q = sp.quote({"strips": [{"length_cm": 180, "segments": 4, "gap_cm": 20, "finish": alu}]}, None, st)
    assert sum(l["qty"] for l in q["lines"] if l["key"] == "part:end_cap") == 8      # dos tapas por parte


def test_densities_without_144():
    """Decisión del usuario (25 dic 2026): sin tiras de 144 LED/m, tampoco en los ajustes ya guardados."""
    assert [t["leds_per_m"] for t in sp.DEFAULT_SETTINGS["strip_types"]] == [30, 60]
    old = copy.deepcopy(sp.DEFAULT_SETTINGS)
    old["strip_types"][1]["cost_per_m"] = 5.5
    dense = {**old["strip_types"][1], "leds_per_m": 144, "watts_per_m": 28.8}
    for kind in ("ws2811-12v-120", "ws2811-12v-144"):
        st = sp.validate_settings({**old, "strip_types": [*old["strip_types"], {**dense, "id": kind}]})
        assert [(t["id"], t["cost_per_m"]) for t in st["strip_types"]] == [("ws2811-12v-30", 2.6), ("ws2811-12v-60", 5.5)], kind
        only = sp.validate_settings({**old, "strip_types": [{**dense, "id": kind}]})
        assert [t["id"] for t in only["strip_types"]] == ["ws2811-12v-30", "ws2811-12v-60"]


def test_power_limit_matches_firmware():
    h = (ROOT / "esp32" / "rkbx_lights" / "include" / "config.h").read_text(encoding="utf-8")
    value = lambda name: float(re.search(rf"#define {name} ([0-9.]+)", h)[1])
    assert value("POWER_MAX_WATTS") == sp.FIRMWARE_WATTS and value("PIXEL_IDLE_WATTS") == sp.IDLE_W_PER_PIXEL
    assert value("POWER_MAX_STRIP_WATTS") == sp.DEFAULT_SETTINGS["board"]["max_amps_strip"] * 12
    for t in sp.DEFAULT_SETTINGS["strip_types"]:
        assert t["watts_per_m"] == pytest.approx(t["leds_per_m"] / t["leds_per_pixel"] * value("PIXEL_WATTS"))


def test_cable_between_parts_counts():
    """El cable que une las partes de una tira cuenta dentro de los 5 m (25 dic 2026)."""
    st = settings()
    def quote(**strip):
        return sp.public_view(sp.quote({"strips": [{"length_cm": 180, **strip}]}, None, st))
    ok = quote(segments=4, gap_cm=100, wire_cm=90)                          # 2 + 3 m
    assert ok["over_limit"] == [] and ok["warnings"] == []
    far = quote(segments=4, gap_cm=110, wire_cm=90)
    assert far["over_limit"] == ["wire_long"] and far["warnings"][0]["params"] == {"n": 1, "m": "5.3", "max": "5"}
    assert quote(segments=4, gap_cm=1000)["over_limit"] == ["wire_long"]     # sin plano también
    assert quote(segments=1, gap_cm=1000, wire_cm=90)["over_limit"] == []    # una sola parte: no hay cable en medio


def test_printed_profile_in_whole_pieces_and_public_density():
    """Decisión del usuario (20 dic 2026): el impreso va de 15 en 15 cm y el cliente no ve el tipo de tira."""
    st = settings()
    r = sp.quote({"strips": [{"length_cm": 75}, {"length_cm": 80}]}, None, st)
    assert [s["profile_cm"] for s in r["strips"]] == [75.0, 90.0]
    pub = sp.public_view(r)
    assert pub["strip_type"]["label"] == "60 LED/m" and "WS2811" not in json.dumps(pub)
    assert all("WS2811" not in t["label"] and "V" not in t["label"] for t in sp.public_options(st)["strip_types"])


def test_public_quote_is_simple():
    """El cliente solo ve el precio final de cada controlador (fuente, tiras y perfiles) y el envío."""
    strips = [{"length_cm": 73, "controller": c, "finish": "aluminium" if k == 0 else None}
              for c in (0, 1, 2) for k in range(4)]
    full = sp.quote({"strips": strips, "controllers": [{}, {}, {}]}, None, settings())
    r = sp.public_view(full)
    c = r["controllers"][0]
    assert c["psu_watts"] == 60 and len(c["strips"]) == 4 and c["meters"] == 3.0
    assert [(p["id"], p["qty"]) for p in c["profiles"]] == [("printed", 3), ("aluminium", 1)]
    assert [e["label"] for e in r["extras"]] == ["Envío"] and r["extras"][0]["price"] == 6.9
    assert r["total"] == full["totals"]["total"] == round(sum(x["price"] for x in r["controllers"] + r["extras"]), 2)
    assert max(x["price"] for x in r["controllers"]) - min(x["price"] for x in r["controllers"]) < 0.1


def test_letter_price():
    """Letras: gramos × filamento o, si se pone, el PVP fijo por letra (con IVA)."""
    st = settings(vat_pct=20.0, default_margin_pct=50.0)
    st["printing"]["letter_price"] = st["printing"]["letter_only_price"] = None
    lay = {"strips": [{"shape": "text", "text": "MIX LED", "leds": 60}]}
    row = line(sp.quote(lay, None, st), "printed_letters")
    assert row["qty"] == 6 and row["unit_price"] == round(57 * 20 / 1000 * 1.5 * 1.2, 2)
    st["printing"]["letter_price"] = 7.5
    row = line(sp.quote(lay, None, sp.validate_settings(st)), "printed_letters")
    assert row["unit_price"] == 7.5 and row["total"] == 45.0 and row["unit_cost"] == 1.14


def test_new_letters_keep_their_price():
    """Al pasar a las letras v7, los ajustes guardados cambian los gramos y no lo que paga el cliente."""
    for cost, margin, own in ((13.25, None, None), (20.0, 80.0, None), (20.0, None, 6.5)):
        old = settings()
        del old["printing"]["letter_only_price"]
        old["printing"].update(letter_grams=120.0, letter_diffuser_grams=25.0, letter_price=own, cost_per_kg=cost, margin_pct=margin)
        pct = old["default_margin_pct"] if margin is None else margin
        kg, vat = 145 * cost / 1000, 1 + old["vat_pct"] / 100
        before = own or round(kg * (1 + pct / 100) * vat, 2)
        only = round((own + kg * .2 * vat) if own else kg * (1.2 + pct / 100) * vat, 2)
        new = sp.validate_settings(old)
        assert (new["printing"]["letter_grams"], new["printing"]["letter_diffuser_grams"]) == (52.0, 5.0)
        lay = {"strips": [{"shape": "text", "text": "DAVID"}]}
        row = line(sp.quote(lay, None, new), "printed_letters")
        assert row["unit_price"] == before and row["cost_total"] == pytest.approx(5 * 57 * cost / 1000, abs=.03)
        assert line(sp.quote(lay, ONLY, new), "printed_letters")["unit_price"] == only          # y al comprar solo las letras
        assert sp.validate_settings(new)["printing"] == new["printing"]


def test_cable_follows_the_plan():
    """El cable de cada tira sale de dónde están la placa y la tira en el Configurador, con un 15 % de margen y 2 m
    como poco (decisión del usuario, 25 diciembre 2026). Sin plano, los 2 m de siempre."""
    st = settings()
    lay = {"strips": [{"length_cm": 75, "wire_cm": 400}, {"length_cm": 75, "wire_cm": 90}, {"length_cm": 75},
                      {"length_cm": 90, "segments": 3, "gap_cm": 20, "wire_cm": 305}]}
    r = sp.quote(lay, None, st)
    assert [s["wire_m"] for s in r["strips"]] == [4.6, 2.0, 2.0, 3.6] and not r["warnings"]      # 3,5075 → 3,6
    assert line(r, "part:cable")["qty"] == 12.6 and r["controllers"][0]["wire_m"] == 12.2        # y 40 cm entre partes
    public = sp.public_view(r)
    assert public["controllers"][0]["wire_m"] == 12.2 and "wire_m" not in public["strips"][0]
    # como mucho 5 m de cable, con su margen (decisión del usuario, 25 diciembre 2026): más lejos no se puede pedir
    far = lambda cm, s=st: sp.public_view(sp.quote({"strips": [{"length_cm": 75, "wire_cm": cm}]}, None, s))
    assert far(434)["over_limit"] == [] and far(434)["warnings"] == []           # 4,991 → 5,0 m
    assert far(435)["over_limit"] == ["wire_long"] and far(435)["warnings"][0]["params"] == {"n": 1, "m": "5.1", "max": "5"}
    assert sp.public_options(st)["cable"] == {"max_m": 5.0, "spare_pct": 15.0}
    more = copy.deepcopy(st)
    more["cables"]["max_cable_m"] = 8.0                         # se cambia en el panel de costes
    assert far(435, sp.validate_settings(more))["over_limit"] == []
    for bad in (None, "x", -300, float("nan"), [], True):
        assert sp.quote({"strips": [{"length_cm": 75, "wire_cm": bad}]}, None, st)["strips"][0]["wire_m"] == 2.0, bad
    # solo los perfiles: no llevan cable
    assert not [x for x in sp.quote(lay, ONLY, st)["lines"] if x["key"] == "part:cable"]
    old = copy.deepcopy(sp.DEFAULT_SETTINGS)                    # ajustes guardados antes
    del old["cables"]["cable_spare_pct"], old["cables"]["max_cable_m"]
    old["cables"]["max_wire_m"] = 10.0                          # el límite de antes, que solo avisaba: ya no cuenta
    assert sp.validate_settings(old) == st
    st["cables"].update(cable_m_per_strip=0, cable_spare_pct=0)
    assert sp.quote(lay, None, sp.validate_settings(st))["strips"][0]["wire_m"] == 4.0


def test_example_stages_have_boards_near_their_strips():
    """Como `wireCm` de layout.js: en los ejemplos ninguna tira necesita más de 5 m de cable (con el 15 % de margen)."""
    LY = pytest.importorskip("rkbx_lights.layout")
    for f in sorted((ROOT / "src" / "rkbx_lights" / "web").glob("example_*.json")):
        lay = json.loads(f.read_text(encoding="utf-8"))
        w, d = lay["stage"]["width_m"], lay["stage"]["depth_m"]
        assert [s["controller"] for s in lay["strips"]] == sorted(s["controller"] for s in lay["strips"])
        pins = [(s["controller"], s["pin"]) for s in lay["strips"]]
        assert len(set(pins)) == len(pins), f.name
        for s, strip in zip(lay["strips"], LY.normalize_layout(lay)):
            b = lay["controllers"][s["controller"]]
            x, y = LY.strip_point(strip, 0, (w, d))
            h = max(0.0, LY.strip_height(strip, 0))
            if s.get("upright"):                                # de pie: lo que en planta sería el fondo es la altura
                u, v = LY.shape_local(strip, 0, LY.path_m(strip))
                a = math.radians(strip.angle)
                x, y, h = strip.x * w + math.cos(a) * u, strip.y * d + math.sin(a) * u, max(0.0, strip.z + v)
            way = abs(x - b["x"] * w) + abs(y - b["y"] * d) + abs(h - b.get("z", 0.0))
            assert way * 1.15 <= 5.01, (f.name, s)


def test_own_work_is_all_profit():
    """La preparación la hace el usuario: su coste pone el precio, pero no se resta (decisión del 25 diciembre 2026)."""
    st = settings()
    st["parts"]["labour_strip"]["margin_pct"] = 30.0            # como lo tiene él en el panel
    lay = {"strips": [{"length_cm": 75}] * 3}
    r = sp.quote(lay, None, sp.validate_settings(st))
    x = line(r, "part:labour_strip")
    assert (x["qty"], x["total"], x["net_total"], x["margin_total"]) == (3, 18.87, 15.6, 15.6)
    assert x["own_work"] and x["cost_total"] == x["unit_cost"] == 0 and x["margin_pct"] is None
    assert not line(r, "part:cable")["own_work"]
    # sin la marca, como antes: el cliente paga lo mismo y solo cambian el coste y el beneficio
    st["parts"]["labour_strip"]["own_work"] = False
    before = sp.quote(lay, None, sp.validate_settings(st))
    assert line(before, "part:labour_strip")["margin_total"] == 3.6
    assert before["totals"]["total"] == r["totals"]["total"] and sp.public_view(before) == sp.public_view(r)
    assert r["totals"]["margin_total"] == pytest.approx(before["totals"]["margin_total"] + 12)
    assert "own_work" not in json.dumps(sp.public_view(r))
    # ajustes y presupuestos guardados antes de la marca
    old = copy.deepcopy(sp.DEFAULT_SETTINGS)
    del old["parts"]["labour_strip"]["own_work"]
    assert sp.validate_settings(old) == settings()
    for x in before["lines"]:
        del x["own_work"]
    shown = sp.with_own_work(before, settings())
    assert shown["totals"] == r["totals"] and line(shown, "part:labour_strip")["margin_total"] == 15.6
    assert line(before, "part:labour_strip")["margin_total"] == 3.6         # lo guardado no se toca
    assert sp.with_own_work(r, settings()) is r


def test_settings_saved_before_letters_are_kept():
    old = copy.deepcopy(sp.DEFAULT_SETTINGS)
    for k in ("letter_grams", "letter_diffuser_grams", "letter_price"):
        del old["printing"][k]
    old["printing"]["cost_per_kg"] = 33.0
    st = sp.validate_settings(old)
    assert st["printing"]["cost_per_kg"] == 33.0 and st["printing"]["letter_grams"] == 52.0


def test_costs_panel_has_every_printing_field():
    html = (WEB / "mixlight_costs.html").read_text(encoding="utf-8")
    form = html[html.index("const PRINTING"):html.index("const PARTREF")]
    assert not [k for k in sp.DEFAULT_SETTINGS["printing"] if f'["{k}"' not in form]


def test_microphone_is_optional_per_controller():
    """El micrófono se añade solo a los controladores que lo piden: 3,50 € + 30 % + IVA (decisión del usuario)."""
    lay = {"strips": [{"length_cm": 75, "controller": c} for c in (0, 1)], "controllers": [{}, {"mic": True}]}
    r = sp.quote(lay, None, settings())
    row = line(r, "part:mic")
    assert row["qty"] == 1 and row["unit_cost"] == 3.5 and row["unit_price"] == 5.51
    a, b = sp.public_view(r)["controllers"]
    assert not a["mic"] and b["mic"] and abs(b["price"] - a["price"] - 5.51) < 0.02
    lay["controllers"][1]["mic"] = False
    assert "part:mic" not in [x["key"] for x in sp.quote(lay, None, settings())["lines"]]


def test_microphone_in_settings_saved_before():
    """Los ajustes guardados antes del micrófono lo reciben sin perder sus costes; sin artículo, no se ofrece."""
    old = copy.deepcopy(sp.DEFAULT_SETTINGS)
    del old["parts"]["mic"], old["board"]["mic_part"]
    old["parts"]["board"]["cost"] = 20.0
    st = sp.validate_settings(old)
    assert st["parts"]["mic"]["cost"] == 3.5 and st["parts"]["mic"]["margin_pct"] == 30.0
    assert st["parts"]["board"]["cost"] == 20.0 and sp.public_options(st)["mic"] is True
    st["board"]["mic_part"] = None
    del st["parts"]["mic"]
    st = sp.validate_settings(st)
    assert sp.public_options(st)["mic"] is False
    assert not sp.quote({"strips": [{}], "controllers": [{"mic": True}]}, None, st)["controllers"][0]["mic"]


def test_texts_have_their_own_line():
    """Cada texto se desglosa con su precio; el resto del controlador, sin él. La suma no cambia."""
    st = settings()
    bars = [{"length_cm": 75}, {"length_cm": 75}]
    lay = {"strips": bars + [{"shape": "text", "text": "SELLOS"}], "controllers": [{}]}
    full = sp.quote(lay, None, st)
    c = sp.public_view(full)["controllers"][0]
    assert [(t["text"], t["letters"]) for t in c["texts"]] == [("SELLOS", 6)]
    assert c["texts"][0]["price"] > line(full, "printed_letters")["total"]          # letras + su tira LED, cable…
    assert round(c["base_price"] + c["texts"][0]["price"], 2) == c["price"]
    assert c["profiles"] == [{"id": "printed", "label": "Perfil con difusor impreso en 3D", "qty": 2}]
    plain = sp.quote({"strips": bars, "controllers": [{}]}, None, st)
    if plain["controllers"][0]["psu"] == full["controllers"][0]["psu"]:
        assert abs(plain["controllers"][0]["price"] - c["base_price"]) < 0.02
    assert plain["controllers"][0]["texts"] == [] and plain["controllers"][0]["base_price"] == plain["controllers"][0]["price"]


def test_margin_is_applied_once():
    """El margen del artículo sustituye al general: nunca se suman los dos."""
    st = settings(vat_pct=0.0, default_margin_pct=60.0)
    assert sp.unit_prices(10, None, None, st)[1] == 16 and sp.unit_prices(10, 30, None, st)[1] == 13
    assert sp.unit_prices(10, 30, 20, st)[1] == 20


def test_public_quote_shows_vat_apart():
    """Líneas sin IVA, subtotal, IVA y total: cuadran al céntimo y el total es el de siempre."""
    st = settings()
    for n in range(1, 5):
        lay = {"strips": [{"length_cm": 45 * n, "controller": k % 2} for k in range(n)]
               + [{"shape": "text", "text": "DJ" * n, "controller": 0}], "controllers": [{"mic": True}, {}]}
        full = sp.quote(lay, None, st)
        r = sp.public_view(full)
        rows = [x["amount"] for c in r["controllers"] for x in [c, *c["texts"]]] + [e["amount"] for e in r["extras"]]
        assert round(sum(rows), 2) == r["subtotal"] and round(r["subtotal"] + r["vat"], 2) == r["total"]
        assert r["total"] == full["totals"]["total"] and abs(r["vat"] - r["subtotal"] * 0.21) < 0.011
        assert "amount" not in json.dumps(full)                     # el cálculo guardado no se toca
    for c in full["controllers"]:                                   # presupuestos guardados antes de este desglose
        del c["texts"], c["base_price"]
    assert sp.public_view(full)["total"] == full["totals"]["total"]


def test_admin_sees_a_quote_in_full(env):
    """Un presupuesto de un cliente, entero: su montaje, el cálculo de ese día y lo que vio él. Solo administradores."""
    app, c = env
    login(app, c, "cliente@example.com")
    lay = {"strips": [{"length_cm": 75}, {"shape": "text", "text": "SELLOS"}], "controllers": [{"mic": True}]}
    qid = c.post("/mixlight/api/shop/quotes", json={"layout": lay, "note": "Para abril"}, headers=H).json()["id"]
    assert c.get(f"/mixlight/api/shop/admin/quotes/{qid}").status_code == 403
    login(app, c, "boss@example.com", admin=True)
    q = c.get(f"/mixlight/api/shop/admin/quotes/{qid}").json()
    assert q["layout"] == lay and q["email"] == "cliente@example.com" and q["note"] == "Para abril"
    t = q["result"]["totals"]
    assert q["client"]["total"] == t["total"] == q["total"] and abs(t["net_total"] - t["cost_total"] - t["margin_total"]) < 0.05
    assert "part:mic" in [x["key"] for x in q["result"]["lines"]]
    # guardado antes de contar aparte el trabajo propio: la preparación sale entera como beneficio, también en la lista
    from rkbx_cloud.mixlight_shop import ShopQuote
    with app.state.sessionmaker() as db:
        row = db.get(ShopQuote, qid)
        st = settings()
        st["parts"]["labour_strip"]["own_work"] = False
        old = sp.quote(lay, None, st)
        for x in old["lines"]:
            del x["own_work"]
        row.result = old
        db.commit()
    seen = c.get(f"/mixlight/api/shop/admin/quotes/{qid}").json()["result"]
    x = line(seen, "part:labour_strip")
    assert x["margin_total"] == x["net_total"] > 0 and seen["totals"] == t
    assert c.get("/mixlight/api/shop/admin/quotes").json()["quotes"][0]["result"]["totals"] == t
    assert q["print"]["items"] and q["print"]["minutes"] > 0          # piezas que hay que imprimir
    assert "print" not in c.get("/mixlight/api/shop/quotes").text
    assert c.get("/mixlight/api/shop/admin/quotes/nada").status_code == 404


def test_aluminium_shows_its_price_difference():
    """La diferencia con el impreso es justo lo que sube el total al elegir aluminio en esa tira."""
    st = settings()
    lay = {"strips": [{"length_cm": 75}, {"shape": "vline", "length_cm": 100, "finish": "aluminium"},
                      {"shape": "circle", "length_cm": 120}, {"shape": "text", "text": "DJ"}]}
    r = sp.quote(lay, None, st)
    assert ["finish_diff" in s for s in r["strips"]] == [True, True, False, False]
    for i in (0, 1):
        total = {}
        for fin in ("printed", "aluminium"):
            other = copy.deepcopy(lay)
            other["strips"][i]["finish"] = fin
            total[fin] = sp.quote(other, None, st)["totals"]["total"]
        d = r["strips"][i]["finish_diff"]
        assert d["printed"] == 0 and d["aluminium"] == round(total["aluminium"] - total["printed"], 2) > 0
        assert sp.public_view(r)["strips"][i]["finish_diff"]["aluminium"] == round(d["aluminium"] / 1.21, 2)


def test_over_the_limit_cannot_be_saved(env):
    """Un controlador que pasa de lo que admite: aviso y sin guardar. El límite de potencia en blanco no cuenta."""
    app, c = env
    login(app, c)

    def save(strips):
        lay = {"strips": strips}
        q = c.post("/mixlight/api/shop/quote", json={"layout": lay}, headers=H).json()
        return q["over_limit"], c.post("/mixlight/api/shop/quotes", json={"layout": lay}, headers={**H, "x-lang": "es"})

    over, r = save([{"length_cm": 255}] * 4)                              # 10,2 m
    assert "board_length" in over and r.status_code == 400
    over, r = save([{"length_cm": 525}])                                  # una tira de más de 5 m
    assert over == ["strip_length"] and r.status_code == 400 and "5 m" in r.json()["error"]
    over, r = save([{"length_cm": 300}])                                  # una salida con más de 3 A: se limita sola
    assert over == [] and r.status_code == 201
    over, r = save([{"length_cm": 240}] * 4)                              # 140 W en blanco: se limita solo
    assert over == [] and r.status_code == 201
    assert len(c.get("/mixlight/api/shop/quotes").json()["quotes"]) == 2


def test_80w_supply_has_the_plug_of_the_board():
    """La placa lleva jack de 5,5 × 2,1 mm: en los ajustes guardados se corrige la clavija y se conservan los precios."""
    new = next(p for p in settings()["psus"] if p["id"] == "psu-12v-80")
    assert "5,5 × 2,1 mm" in new["label"] and "5.5 × 2.1 mm" in new["label_en"] and "P1M" not in new["url"]
    old = {**new, "label": "Fuente, clavija 5,5 × 2,5 mm", "label_en": "5.5 × 2.5 mm plug", "cost": 31.0, "price": 60.0,
           "url": "https://www.jameco.com/z/GST90A12-P1M-MEAN-WELL.html"}
    own = {**old, "url": "https://tienda.example/otra", "label": "La mía"}
    saved = lambda p: next(x for x in settings(psus=[p])["psus"] if x["id"] == "psu-12v-80")
    assert saved(old) == {**new, "cost": 31.0, "price": 60.0}
    assert saved(own)["label"] == "La mía" and saved(own)["url"] == "https://tienda.example/otra"


def test_example_stages_have_no_power_warnings():
    """Los escenarios de ejemplo se pueden comprar tal cual: ninguna tira ni controlador pasa de sus vatios."""
    st = settings()
    for f in sorted((ROOT / "src" / "rkbx_lights" / "web").glob("example_*.json")):
        lay = json.loads(f.read_text(encoding="utf-8"))
        for s in lay["strips"]:
            s.pop("leds")
            if s["shape"] in ("circle", "arc"):            # como fitStrip: piezas enteras de 90, 45 o 22,5°
                deg = 360 if s["shape"] == "circle" else abs(s["bend"])
                s["length_cm"] = min((round(deg / k) * 15 for k in (90, 45, 22.5)), key=lambda x: abs(x - s["length_cm"]))
            elif s["shape"] != "text":
                assert s["length_cm"] % 15 == 0, f.name     # sale igual en la tienda
        if lay["strips"]:
            r = sp.quote(lay, None, st)
            assert r["warnings"] == [] and r["boards"] == len(lay["controllers"]), f.name


ONLY = {"only_profiles": True}


def test_only_printed_profiles():
    """Solo los perfiles impresos: sin nada eléctrico y con 20 puntos de margen más (decisión del usuario)."""
    st = settings(vat_pct=0.0, default_margin_pct=60.0)
    st["printing"]["letter_price"] = st["printing"]["letter_only_price"] = None
    lay = {"strips": [{"length_cm": 75, "finish": "aluminium"}, {"shape": "vline", "length_cm": 80, "controller": 1},
                      {"shape": "text", "text": "MIX"}], "controllers": [{"mic": True}, {}]}
    full, r = sp.quote(lay, None, st), sp.quote(lay, ONLY, st)
    assert [x["key"] for x in r["lines"]] == ["printed", "printed_base", "printed_letters", "sleeves", "part:shipping"]
    assert line(r, "printed")["qty"] == 1.65                       # 5 + 6 piezas de 15 cm, también la de aluminio
    for key, cost in (("printed", 25 / 15 * 100 * 0.02), ("printed_base", 2.0), ("printed_letters", 1.14)):
        assert line(r, key)["unit_price"] == round(cost * 1.8, 2)
        assert line(full, key)["unit_price"] == round(cost * 1.6, 2)       # el montaje completo no cambia
    assert line(r, "part:shipping")["total"] == line(full, "part:shipping")["total"] == 6.9
    assert r["controllers"] == [] and r["boards"] == 0 and r["choices"]["only_profiles"] is True
    # el margen extra también se suma a un PVP fijo, y se puede cambiar
    st["printing"].update(price_per_m=10.0, letter_price=7.5, only_margin_pct=50.0)
    r = sp.quote(lay, ONLY, sp.validate_settings(st))
    assert line(r, "printed")["unit_price"] == round(10 + 25 / 15 * 100 * 0.02 * 0.5, 2)
    assert line(r, "printed_letters")["unit_price"] == 7.5 + 0.57


def test_only_profiles_ignore_electrical_limits_and_density():
    st = settings()
    lay = {"strips": [{"length_cm": 510}] * 5 + [{"length_cm": 75}, {"length_cm": 90, "segments": 3, "gap_cm": 20}]}
    assert sp.public_view(sp.quote(lay, None, st))["over_limit"]
    totals = set()
    for t in st["strip_types"]:
        r = sp.quote(lay, {**ONLY, "strip_type": t["id"]}, st)
        assert r["warnings"] == [] and [s["length_cm"] for s in r["strips"][5:]] == [75.0, 90.0]
        totals.add(r["totals"]["total"])
    assert len(totals) == 1
    tight = {"strips": [{"shape": "arc", "bend": 180, "length_cm": 15}]}
    assert [w["code"] for w in sp.quote(tight, ONLY, st)["warnings"]] == ["tight_curve"]     # esa no se puede imprimir


def test_only_profiles_with_zigzag_and_mounts():
    """El zigzag y los ganchos también se venden sueltos, con los mismos 20 puntos de más."""
    st = settings(vat_pct=0.0, default_margin_pct=60.0)
    lay = {"strips": [{"shape": "zigzag", "length_cm": 75, "mount": "tilt30"},
                      {"length_cm": 120, "mount": "hook", "finish": "aluminium"}, {"shape": "vline", "length_cm": 75, "mount": "tie"}]}
    full, r = sp.quote(lay, None, st), sp.quote(lay, ONLY, st)
    assert [x["key"] for x in r["lines"]] == ["printed", "printed_base", "mount:tilt30", "mount:hook", "sleeves", "part:shipping"]
    zig = 5 * sp.ZIGZAG_CM * sp.ZIGZAG_RUN / 100                         # el recorrido de la ola, no de punta a punta
    assert line(r, "printed")["qty"] == pytest.approx(zig + 1.2 + .75, abs=.001)
    assert r["strips"][0]["modules"] == full["strips"][0]["modules"] == 5
    assert r["strips"][0]["requested_cm"] == 75 and r["strips"][0]["profile_cm"] == full["strips"][0]["profile_cm"]
    tilt, hook = line(r, "mount:tilt30"), line(r, "mount:hook")
    assert (tilt["qty"], hook["qty"]) == (3, 3) and tilt["kind"] == hook["kind"] == "finish"
    assert tilt["unit_price"] == round(6.0 * .02 * 1.8, 2) and line(full, "mount:tilt30")["unit_price"] == round(6.0 * .02 * 1.6, 2)
    assert "mount:hook" not in [x["key"] for x in full["lines"]]         # ahí es de aluminio: lleva sus clips
    assert r["strips"][0]["grams"] == round(zig * 100 * 25 / 15 + 3 * 6.0 + 2 * 5.3, 1) == full["strips"][0]["grams"]
    item = sp.public_view(r)["items"][0]
    assert [(m["id"], m["qty"]) for m in item["mounts"]] == [("tilt30", 3), ("hook", 3)]
    assert sp.public_view(r)["total"] == r["totals"]["total"]


def test_only_profiles_public_view():
    st = settings()
    lay = {"strips": [{"length_cm": 75}, {"shape": "text", "text": "DJ"}, {"shape": "text", "text": "SELLOS"}]}
    full = sp.quote(lay, ONLY, st)
    r = sp.public_view(full)
    assert r["only_profiles"] and [x["kind"] for x in r["items"]] == ["profiles", "text", "text"]
    rows = r["items"] + r["extras"]
    assert round(sum(x["amount"] for x in rows), 2) == r["subtotal"] and round(r["subtotal"] + r["vat"], 2) == r["total"]
    assert round(sum(x["price"] for x in rows), 2) == r["total"] == full["totals"]["total"]
    assert not [w for w in ("cost", "margin", "grams", "lines") if w in json.dumps(r)]
    just_text = sp.quote({"strips": lay["strips"][1:]}, ONLY, st)
    assert [x["kind"] for x in just_text["items"]] == ["text", "text"]
    assert sp.public_view(sp.quote(lay, None, st))["items"] == []


def test_only_profiles_need_a_printed_finish():
    st = settings()
    assert sp.public_options(st)["only_profiles"] is True
    old = copy.deepcopy(sp.DEFAULT_SETTINGS)
    del old["printing"]["only_margin_pct"]                          # ajustes guardados antes
    assert sp.validate_settings(old)["printing"]["only_margin_pct"] == 20.0
    st["finishes"][0]["printed"] = False
    assert sp.public_options(st)["only_profiles"] is False
    with pytest.raises(sp.ShopError):
        sp.quote({"strips": [{}]}, ONLY, st)


def test_only_profiles_can_be_saved(env):
    """Se guarda aunque el montaje pase de lo que admite un controlador, y el administrador ve lo pedido."""
    app, c = env
    login(app, c, "boss@example.com", admin=True)
    lay = {"strips": [{"length_cm": 510}, {"shape": "text", "text": "DJ"}]}
    assert c.post("/mixlight/api/shop/quotes", json={"layout": lay}, headers=H).status_code == 400
    r = c.post("/mixlight/api/shop/quotes", json={"layout": lay, "choices": ONLY}, headers=H)
    assert r.status_code == 201 and r.json()["result"]["only_profiles"] is True
    q = c.get(f"/mixlight/api/shop/admin/quotes/{r.json()['id']}").json()
    assert q["result"]["choices"]["only_profiles"] is True and len(q["client"]["items"]) == 2


# ------------------------------------------------------------ piezas que hay que imprimir (print_plan.py)
from rkbx_cloud import print_plan  # noqa: E402


def pieces_of(strip, **choices):
    layout = {"strips": [strip]}
    p = print_plan.plan(layout, sp.quote(layout, choices or None, settings()))
    return {x["id"]: x["qty"] for x in p["items"]}, p


def test_print_plan_of_straight_and_column():
    straight = {"vertical_cable_v2": 4, "vertical_final_cable": 1, "difusor_B_medio": 1, "difusor_B_recto": 4,
                "difusor_B_medio_final": 1, "embellecedor_union_recto_a_recto": 2, "embellecedor_guia": 1}
    got, p = pieces_of({"length_cm": 75})
    assert got == straight and not p["notes"] and p["qty"] == 14
    assert pieces_of({"shape": "vline", "length_cm": 75})[0] == {
        **{k: n for k, n in straight.items() if k not in ("difusor_B_medio", "embellecedor_guia")},      # sobre la base, otro difusor
        "difusor_B_medio_base": 1, "vertical_base_v3": 1, "tapon_vertical": 1}
    # Tres partes separadas por cable: tres barras, cada una con su final
    assert pieces_of({"length_cm": 90, "segments": 3, "gap_cm": 20})[0] == {
        "vertical_cable_v2": 3, "vertical_final_cable": 3, "difusor_B_medio": 3, "difusor_B_recto": 3, "difusor_B_medio_final": 3,
        "embellecedor_guia": 3}                    # barras de 2 módulos: sin embellecedores
    # El aluminio se compra: solo se imprime la base de la vertical
    assert pieces_of({"length_cm": 75, "finish": "aluminium"})[0] == {}
    assert pieces_of({"shape": "vline", "length_cm": 75, "finish": "aluminium"})[0] == {"vertical_base_v3": 1}


def test_print_plan_of_shapes():
    assert pieces_of({"shape": "circle", "length_cm": 120})[0] == {
        "curva45_derecha_cable_v2": 8, "difusor_B_curva45_derecha": 8, "embellecedor_union_45der_a_45der": 4, "embellecedor_guia": 1}
    assert pieces_of({"shape": "arc", "bend": -90, "length_cm": 60})[0] == {
        "curva22_izquierda_cable_v2": 4, "difusor_B_curva22_izquierda": 4, "embellecedor_union_22izq_a_22izq": 2, "embellecedor_guia": 1}
    assert pieces_of({"shape": "corner", "bend": 90, "split": .5, "length_cm": 60})[0] == {
        "vertical_cable_v2": 2, "vertical_final_cable": 1, "esquina90_derecha_cable_v2": 1, "difusor_B_recto": 2,
        "difusor_B_esquina90_derecha_hueco": 1, "difusor_B_esquina90_derecha_macho": 1,
        "difusor_B_medio": 1, "difusor_B_medio_final": 1, "embellecedor_union_recto_a_recto": 2,
        "embellecedor_guia": 1}
    got = pieces_of({"shape": "rect", "ratio": 2, "length_cm": 180})[0]        # marco cerrado: sin final
    assert got["esquina90_derecha_cable_v2"] == 4 and got["vertical_cable_v2"] == 8 == got["difusor_B_recto"] and "vertical_final_cable" not in got
    assert got["embellecedor_union_recto_a_recto"] == 6
    chain = {"shape": "chain", "pieces": [{"kind": "curve", "deg": 90, "cm": 30}, {"kind": "line", "cm": 30},
                                          {"kind": "curve", "deg": -90, "cm": 15}]}
    assert pieces_of(chain)[0] == {"curva45_derecha_cable_v2": 2, "vertical_cable_v2": 2, "curva90_izquierda_cable_v2": 1, "difusor_B_recto": 2,
                                   "difusor_B_curva45_derecha": 2, "difusor_B_curva90_izquierda": 1,
                                   "embellecedor_union_45der_a_45der": 1, "embellecedor_union_recto_a_recto": 1, "embellecedor_guia": 1}
    for odd in ({"shape": "corner", "bend": 60, "length_cm": 60}, {"shape": "arc", "bend": 180, "length_cm": 75},
                {"shape": "path", "points": [[0, 0], [1, 0], [1, .4]]}):
        got, p = pieces_of(odd)
        assert not got and len(p["notes"]) == 1 and "Tira 1" in p["notes"][0]


def test_print_plan_of_mounts_and_zigzag():
    row = {"index": 1, "printed": True, "parts": 1, "requested_cm": 45, "profile_cm": 45}
    got, _ = print_plan.strip_pieces({"bend": -90}, {**row, "shape": "zigzag", "modules": 3, "mount": "tilt30", "mounts": 2})
    assert sorted(got) == sorted(["zag_cable_v2", "zig_cable_v2", "zag_cable_v2"] + ["difusor_B_zigzag_A"] * 4 + ["difusor_B_zigzag_B"] * 2
                                 + ["gancho_inclinable_30_cable"] * 2 + ["embellecedor_guia"])


def test_print_plan_of_joint_covers():
    """Embellecedores: el nombre dice qué módulo acaba y cuál empieza en esa junta (piezas del 27 diciembre 2026)."""
    def covers(*mods, closed=False):
        return [c.removeprefix("embellecedor_union_") for c in print_plan._covers([m + "_cable_v2" for m in mods], closed)]
    v, right, left, corner = "vertical", "curva45_derecha", "curva22_izquierda", "esquina90_derecha"
    assert covers(v) == covers(v, v, v) == covers(v, v, v, closed=True) == []           # hasta 3 módulos, ninguno
    assert covers(v, v, v, v) == ["recto_a_recto"] * 2 and len(covers(*[v] * 5)) == 2 and len(covers(*[v] * 8)) == 4
    assert covers(v, right, v, left) == ["recto_a_45der", "recto_a_22izq"]              # una junta sí y otra no
    assert covers(right, corner, v, v) == ["45der_a_recto", "recto_a_recto"]             # la esquina acaba recta
    assert covers(left, v, "curva90_izquierda", right, closed=True) == ["22izq_a_recto", "90izq_a_45der"]
    assert covers("zig", "zag", "zig", "zag") == ["zig_a_zag"] * 2 and covers("zag", "zig", "zag", "zig") == ["zag_a_zig"] * 2
    assert print_plan.label("embellecedor_union_22der_a_recto") == "Embellecedor, de curva de 22° derecha a recta"
    assert print_plan.label("curva45_izquierda_cable_v2") == "Curva de 45°, izquierda"


def test_joint_covers_have_one_fixed_price_and_match_what_is_printed():
    """Desde 4 módulos, una unión sí y otra no, todos al mismo precio (decisiones del usuario), y se cobran los mismos que se imprimen."""
    st = settings()
    curve = {"kind": "curve", "deg": 45, "cm": 15}
    cases = [({"length_cm": 75}, 2), ({"length_cm": 45}, 0), ({"length_cm": 60}, 2), ({"shape": "vline", "length_cm": 75}, 2),
             ({"length_cm": 90, "segments": 3, "gap_cm": 20}, 0), ({"shape": "circle", "length_cm": 120}, 4),
             ({"shape": "arc", "bend": 90, "length_cm": 60}, 2), ({"shape": "corner", "length_cm": 60}, 2),
             ({"shape": "rect", "ratio": 2, "length_cm": 180}, 6), ({"shape": "zigzag", "length_cm": 75}, 2),
             ({"shape": "chain", "pieces": [{"kind": "line", "cm": 30}, curve, curve, {"kind": "corner", "deg": 90, "cm": 15}]}, 2),
             ({"shape": "text", "text": "DJ"}, 0), ({"length_cm": 75, "finish": "aluminium"}, 0)]
    for strip, qty in cases:
        for only in (None, ONLY):
            if only and strip.get("finish"):
                continue                                                # suelto, también esa se imprime
            r = sp.quote({"strips": [strip]}, only, st)
            sold = [x for x in r["lines"] if x["key"] == "sleeves"]
            printed = sum(n for k, n in pieces_of(strip, **(only or {}))[0].items() if k.startswith("embellecedor_union_"))
            assert sum(x["qty"] for x in sold) == printed == qty == r["strips"][0]["sleeves"], (strip, only)
            assert all(x["unit_price"] == (0.7 if not only else round(.7 + .106 * .2 * 1.21, 2)) for x in sold)
            public = sp.public_view(r)
            assert sum(x.get("sleeves", 0) for x in public["controllers"] + public["items"]) == qty
    # otro precio, o ninguno: entonces gramos × filamento y su margen, como lo demás
    st["printing"]["sleeve_price"] = 1.5
    assert line(sp.quote({"strips": [{"length_cm": 75}]}, None, sp.validate_settings(st)), "sleeves")["total"] == 3.0
    st["printing"]["sleeve_price"] = None
    assert line(sp.quote({"strips": [{"length_cm": 75}]}, None, sp.validate_settings(st)), "sleeves")["unit_cost"] == pytest.approx(.106, abs=.005)
    # los ajustes guardados con el manguito de 10 g pasan al peso del embellecedor, sin tocar el precio
    st["printing"].update(sleeve_grams=10.0, sleeve_price=0.9)
    assert {k: sp.validate_settings(st)["printing"][k] for k in ("sleeve_grams", "sleeve_price")} == {"sleeve_grams": 5.3, "sleeve_price": 0.9}
    # pasar una recta a aluminio también quita sus embellecedores: la diferencia que ve el cliente es la real
    a, b = (sp.quote({"strips": [{"length_cm": 75, "finish": f}]}, None, settings()) for f in ("printed", "aluminium"))
    assert a["strips"][0]["finish_diff"]["aluminium"] == pytest.approx(b["totals"]["total"] - a["totals"]["total"], abs=.011)


def test_print_plan_from_real_quotes():
    """Lo que calcula la tienda y las piezas que hay que imprimir cuadran: zigzag, curva de 90° y cada soporte."""
    zig = {"zig_cable_v2": 3, "zag_cable_v2": 2, "difusor_B_zigzag_B": 6, "difusor_B_zigzag_A": 4, "embellecedor_union_zig_a_zag": 2, "embellecedor_guia": 1}
    assert pieces_of({"shape": "zigzag", "length_cm": 75})[0] == zig               # empieza por «zig»
    assert pieces_of({"shape": "zigzag", "length_cm": 75, "bend": 45}, only_profiles=True)[0] == zig
    assert pieces_of({"shape": "zigzag", "length_cm": 75, "bend": -45})[0] == {
        "zag_cable_v2": 3, "zig_cable_v2": 2, "difusor_B_zigzag_A": 6, "difusor_B_zigzag_B": 4, "embellecedor_union_zag_a_zig": 2, "embellecedor_guia": 1}
    ring = {"shape": "circle", "length_cm": 60, "piece_deg": 90}
    assert pieces_of(ring)[0] == {
        "curva90_derecha_cable_v2": 4, "difusor_B_curva90_derecha": 4, "embellecedor_union_90der_a_90der": 2, "embellecedor_guia": 1}
    assert pieces_of({"shape": "arc", "bend": -90, "length_cm": 15})[0] == {
        "curva90_izquierda_cable_v2": 1, "difusor_B_curva90_izquierda": 1, "embellecedor_guia": 1}
    assert set(print_plan.MOUNTS) == set(sp.MOUNTS)
    for mount, piece in (("hook", "gancho_cable"), ("tilt15", "gancho_inclinable_15_cable"), ("tilt30", "gancho_inclinable_30_cable"),
                         ("tilt45", "gancho_inclinable_45_cable"), ("tie", "gancho_bridas_cable")):
        for strip, qty in (({"shape": "zigzag", "length_cm": 75}, 3), (ring, 3), ({"length_cm": 60}, 2),
                           ({"length_cm": 120, "segments": 2, "gap_cm": 20}, 4)):
            strip = {**strip, "mount": mount}
            for only in ({}, ONLY):
                got, p = pieces_of(strip, **only)
                assert got[piece] == qty and not p["notes"], (strip, only)
                r = sp.quote({"strips": [strip]}, only or None, settings())
                assert line(r, "mount:" + mount)["qty"] == qty                      # las mismas que se cobran
    assert "gancho_cable" not in pieces_of({"length_cm": 60, "mount": "hook", "finish": "aluminium"})[0]
    assert "gancho_bridas_cable" not in pieces_of({"shape": "vline", "length_cm": 60, "mount": "tie"})[0]


def test_print_plan_of_text_and_totals():
    got, p = pieces_of({"shape": "text", "text": "DJ !!"}, only_profiles=True)
    assert {k: n for k, n in got.items() if not k.startswith(("puente", "tapon"))} == {
        "D_cuerpo": 1, "J_cuerpo": 1, "exclamacion_cierre_cuerpo": 2,
        "D_difusor_04": 1, "J_difusor_04": 1, "exclamacion_cierre_difusor_04": 2}
    assert p["minutes"] == pytest.approx(sum(x["qty"] * x["min"] for x in p["items"]), abs=.1)
    assert p["grams"] > p["diffuser_grams"] > 0
    assert {x["label"] for x in p["items"]} >= {"Letra «!»", "Difusor de «D»"}


def test_letters_are_joined_with_links():
    """Dos puentes por unión, del largo que pide el hueco a esa altura, y un tapón en cada agujero que sobra."""
    joints = lambda text: {k: n for k, n in pieces_of({"shape": "text", "text": text})[0].items() if k.startswith(("puente", "tapon"))}
    assert joints("I") == {"tapon": 4}
    assert joints("HI") == {"puente_25": 2, "tapon": 4}                 # lados rectos: 8 mm
    assert joints("H I") == {"puente_55": 2, "tapon": 4}                # y 35 más del espacio
    assert joints("LI") == {"puente_25": 1, "puente_75": 1, "tapon": 4}  # abajo y arriba de la L
    assert joints("LJ") == {"puente_25": 1, "tapon": 6}                 # arriba no llega ninguno
    assert joints("¡I") == {"puente_35": 1, "tapon": 4}                 # el ¡ no tiene agujero arriba
    from rkbx_lights.letters import BRIDGE
    for a in BRIDGE:
        for b in BRIDGE:
            assert any(k.startswith("puente") for k in joints(a + b)), a + b
    # los presupuestos de antes podían llevar guion, que ya no hay
    row = {"index": 1, "shape": "text", "text": "A-1"}
    assert print_plan.strip_pieces({}, row)[0][:4] == ["A_cuerpo", "A_difusor_04", "1_cuerpo", "1_difusor_04"]


def test_every_printed_piece_has_its_time_and_name():
    from rkbx_lights.letters import FONT
    known = print_plan.sliced()["pieces"]
    ids = {f"{print_plan.CHAR_FILE.get(c, c)}_{kind}" for c in FONT if c != " " for kind in ("cuerpo", "difusor_04")}
    ids |= {f"puente_{n}" for n in print_plan.BRIDGES} | {"tapon"}
    sides = ("derecha", "izquierda")
    curves = [f"{c}_{s}" for c in print_plan.CURVES.values() for s in sides]
    ids |= {f"{m}_cable_v2" for m in [*curves, *(f"esquina90_{s}" for s in sides)]}
    ids |= {f"difusor_B_{c}" for c in curves} | {f"difusor_B_esquina90_{s}_{e}" for s in sides for e in ("hueco", "macho")}
    ends = [e for e in print_plan.ENDS if e not in ("zig", "zag")]
    ids |= {f"embellecedor_union_{a}_a_{b}" for a in ends for b in ends} | {"embellecedor_union_zig_a_zag", "embellecedor_union_zag_a_zig"}
    ids |= {k for k in print_plan.LABELS if not re.search(r"(curva\d\d|esquina90)$", k)}
    assert not ids - set(known)
    for p in ids:
        assert known[p]["min"] > 0 and known[p]["g"] > 0
        assert print_plan.label(p) != p and print_plan.label(p, "en") not in (p, print_plan.label(p))


def test_new_quote_is_mailed_with_its_pieces(env, monkeypatch):
    """Cada presupuesto nuevo avisa a soporte, con lo pedido y las piezas; al cliente no le llegan los costes."""
    from rkbx_cloud import mail
    sent = []
    monkeypatch.setattr(mail, "send", lambda s, to, subject, body, html=None: sent.append((to, subject, body, html)) or True)
    app, c = env
    login(app, c, "cliente@example.com")
    sent.clear()                                                            # el de confirmar la cuenta
    lay = {"strips": [{"length_cm": 75}, {"shape": "text", "text": "DJ"}]}
    r = c.post("/en/mixlight/api/shop/quotes", json={"layout": lay, "note": "Para abril"}, headers=H)
    assert r.status_code == 201 and "cost_total" not in r.text
    (to, subject, body, html), = sent
    assert to == app.state.settings.support_email and "cliente@example.com" in subject and "\n" not in subject
    for text in ("Para abril", "Tira 1: recta, 75 cm", "texto «DJ»", "- 4 × Módulo recto [vertical_cable_v2]", "Letra «D»", "Beneficio",
                 "TIRA LED: ", "CABLES: ", "[ ] ", "docs/luces/corriente_mixlight.md",
                 f"/mixlight/admin/costes#presupuesto-{r.json()['id']}"):
        assert text in body, text
    assert "4 × Módulo recto [vertical_cable_v2]" in html and "☐ " in html and "Beneficio" in html
    # La misma hoja en el panel, sin precios y solo para administradores
    page = f"/mixlight/admin/costes/hoja/{r.json()['id']}"
    assert c.get(page).status_code == 403
    c.cookies.clear()
    assert c.get(page, follow_redirects=False).status_code == 303
    login(app, c, "jefe@example.com", admin=True)
    got = c.get(page)
    assert got.status_code == 200 and "Para abril" in got.text and "Beneficio" not in got.text and "noindex" in got.headers["x-robots-tag"]
    assert c.get(page + "x").status_code == 404
    c.cookies.clear()
    assert c.post("/api/v1/auth/login", json={"email": "cliente@example.com", "password": "secreto123"}, headers=H).status_code == 200
    sent.clear()
    # Lo que no se guarda no avisa, y si el correo falla el presupuesto se guarda igual
    assert c.post("/mixlight/api/shop/quotes", json={"layout": {}}, headers=H).status_code == 400 and not sent

    def broken(*_a):
        raise OSError("sin red")
    monkeypatch.setattr(mail, "send", broken)
    assert c.post("/mixlight/api/shop/quotes", json={"layout": lay, "choices": {"only_profiles": True}}, headers=H).status_code == 201
    assert len(c.get("/mixlight/api/shop/quotes").json()["quotes"]) == 2


def test_buyers_confirm_they_have_tried_the_app(env):
    """Casilla «versión compatible y controles vistos»: obligatoria si Mixlight se puede descargar; se ve en el panel."""
    from dataclasses import replace
    from fastapi.testclient import TestClient
    from rkbx_cloud import mixlight_shop
    from rkbx_cloud.app import create_app
    app, c = env
    lay = {"strips": [{"length_cm": 75}]}
    url = "/mixlight/api/shop/quotes"
    login(app, c)
    assert c.get("/mixlight/api/shop/options").json()["must_check"] is False       # aún sin descarga
    assert c.post(url, json={"layout": lay}, headers=H).status_code == 201
    app = create_app(replace(app.state.settings, mixlight_download_url="https://x.test/Mixlight.exe"))
    c = TestClient(app, follow_redirects=False)
    login(app, c, "jefe@example.com", admin=True)
    assert c.get("/mixlight/api/shop/options").json()["must_check"] is True
    r = c.post(url, json={"layout": lay, "checked": "sí"}, headers={**H, "x-lang": "en"})
    assert r.status_code == 400 and r.json()["code"] == "not_checked" and "supported version" in r.json()["error"]
    assert c.post(url, json={"layout": lay, "choices": {"only_profiles": True}}, headers=H).status_code == 201
    # Con micrófono no hace falta, pero tiene que llevarlo cada controlador
    mic = {"strips": [{"length_cm": 75, "controller": 0}, {"length_cm": 75, "controller": 1}], "controllers": [{"mic": True}, {"mic": True}]}
    r = c.post(url, json={"layout": mic}, headers=H)
    assert r.status_code == 201 and "checked" not in r.json()["result"].get("choices", {})
    mic["controllers"][1]["mic"] = False
    assert c.post(url, json={"layout": mic}, headers=H).json()["code"] == "not_checked"
    qid = c.post(url, json={"layout": lay, "checked": True}, headers=H).json()["id"]
    q = c.get(f"/mixlight/api/shop/admin/quotes/{qid}").json()
    assert q["result"]["choices"]["checked"] is True
    body = mixlight_shop.quote_mail(qid, "a@example.com", None, q["layout"], q["result"], app.state.settings)[1]
    assert mixlight_shop.CHECKED[True] in body


# ---------------------------------------------------------------- /mixlight/perfiles/: solo los perfiles, sin cuenta
def test_profiles_page_is_the_shop_without_controllers(env):
    _app, c = env
    assert c.get("/mixlight/perfiles").headers["location"] == "/mixlight/perfiles/"
    for pre, title, copy in (("", "Perfiles para tu tira LED, a medida", "Copiar presupuesto"),
                             ("/en", "Profiles for your LED strip, made to measure", "Copy quote")):
        html, shop = (c.get(f"{pre}/mixlight/{p}/").text for p in ("perfiles", "tienda"))
        assert title in html and copy in html and "<body data-only>" in html
        assert title not in shop and "<body data-only>" not in shop
        for page in (html, shop):
            assert page.count("<body") == page.count("<title>") == page.count("<h1") == 1
            assert "<!--full-->" not in page and "<!--/only-->" not in page


def test_profiles_page_copies_the_quote_in_the_browser(env, tmp_path):
    """Lo que se copia dice las piezas y el precio de la pantalla, y no lleva enlaces (Wallapop no los admite)."""
    sync_api = pytest.importorskip("playwright.sync_api")
    _app, c = env

    def relay(route):
        req = route.request
        headers = {k: v for k, v in req.headers.items() if k in ("content-type", "x-requested-with", "accept", "x-lang")}
        r = c.request(req.method, req.url.replace("http://mix.test", ""), content=req.post_data_buffer, headers=headers)
        route.fulfill(status=r.status_code, body=r.content, headers={"content-type": r.headers.get("content-type", "")})

    with sync_api.sync_playwright() as p:
        try:
            b = p.chromium.launch()
        except Exception as exc:  # noqa: BLE001 - sin Chromium instalado
            pytest.skip(f"sin Chromium para Playwright: {exc}")
        page = b.new_page(viewport={"width": 1280, "height": 900})
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.route("**/*", relay)
        ready = "document.querySelector('#total').textContent.match(/\\d/) && !document.querySelector('#copyBtn').disabled"

        def copied():
            page.wait_for_function(ready)
            page.evaluate("Object.defineProperty(navigator, 'clipboard', {configurable: true, value: {writeText: async (t) => { window.COPIED = t; }}})")
            page.click("#copyBtn")
            page.wait_for_function("window.COPIED")
            return page.evaluate("window.COPIED").replace("\xa0", " ")

        page.goto("http://mix.test/mixlight/perfiles/")
        text = copied()
        assert "1. Vertical: 90 cm, con su base" in text and "2. Círculo: Ø 38 cm" in text
        assert page.inner_text("#total").replace("\xa0", " ") in text and "Envío:" in text
        assert "http" not in text and "mixreplay" not in text and "@" not in text
        for hidden in ("#what", "#payBtn", "#tryFirst", "#addCtrl", "#densityPanel"):
            assert not page.is_visible(hidden), hidden
        page.screenshot(path=str(tmp_path / "perfiles.png"), full_page=True)
        # todas las formas se describen, y con el soporte elegido
        for shape, want in (("line", "Recta: "), ("arc", "Arco: 30 cm, giro 90°"), ("corner", "Esquina: "), ("rect", "Rectángulo: "),
                            ("chain", "Compuesta: Curva 90°"), ("text", "Texto (letras): «MIX»"), ("zigzag", "Zigzag: ")):
            page.select_option('[data-i="1"] [data-f="shape"]', shape)
            text = copied()
            assert want in text and "undefined" not in text and "NaN" not in text, (shape, text)
        page.select_option('[data-i="1"] [data-f="mount"]', "hook")
        assert "· Gancho" in copied()
        # en el móvil no hay desplazamiento lateral
        page.set_viewport_size({"width": 390, "height": 800})
        assert page.evaluate("document.documentElement.scrollWidth") <= 390
        page.screenshot(path=str(tmp_path / "perfiles_movil.png"), full_page=True)
        page.goto("http://mix.test/en/mixlight/perfiles/")
        text = copied()
        assert "1. " in text and "with its base" in text and "Total incl. VAT: " in text
        # la tienda sigue como estaba: ni recuerda «solo perfiles» ni enseña el botón de copiar
        page.goto("http://mix.test/mixlight/tienda/")
        page.wait_for_function("document.querySelector('#total').textContent.match(/\\d/)")
        assert page.is_visible("#payBtn") and page.is_visible("#what") and not page.is_visible("#copyBtn")
        assert page.is_checked("input[name=what][value=full]")
        b.close()
    assert not errors
