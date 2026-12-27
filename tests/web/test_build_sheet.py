"""Hoja de montaje de cada presupuesto: tira LED, cables, corriente y pruebas de lo que se ha pedido."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from rkbx_cloud import build_sheet as bs
from rkbx_cloud import shop_pricing as sp

ROOT = Path(__file__).resolve().parents[2]
WEB = ROOT / "src" / "rkbx_lights" / "web"
DOC = "https://example.com/corriente.md"


def sheet(layout, choices=None, note=None):
    result = sp.quote(layout, choices, sp.validate_settings(sp.DEFAULT_SETTINGS))
    sections = bs.sheet(layout, result, note, DOC)
    return sections, bs.as_text(sections)


def table(sections, title):
    head, rows = next(s["table"] for s in sections if s["title"].startswith(title))
    return [dict(zip(head, r)) for r in rows]


def test_same_limits_as_the_firmware():
    h = (ROOT / "esp32" / "rkbx_lights" / "include" / "config.h").read_text(encoding="utf-8")
    assert float(re.search(r"#define POWER_MAX_STRIP_WATTS (\d+)", h)[1]) == bs.STRIP_WATTS
    pins = re.search(r"#define DEFAULT_PINS \{([\d, ]+)\}", h)[1].split(",")
    assert tuple(int(p) for p in pins[:4]) == bs.PINS and sp.MAX_STRIPS == len(bs.PINS) == len(bs.BOOT)
    assert sp.DEFAULT_SETTINGS["cables"]["max_cable_m"] == bs.MAX_CABLE_M


def test_ground_rise_with_awg22():
    """Las cuentas de docs/luces/corriente_mixlight.md: con 3 A, uno hasta 2,5 m y dos hasta 5 m quedan por debajo de 0,5 V."""
    rise = lambda m, n: 3 * (bs.OHM_PER_M * m + bs.OHM_CONTACTS) / n
    assert round(rise(2.5, 1), 2) == 0.48 and round(rise(5, 2), 2) == 0.45 and rise(5, 1) > bs.MAX_GROUND_V
    doc = (ROOT / "docs" / "luces" / "corriente_mixlight.md").read_text(encoding="utf-8")
    assert "| **1** | 0,48 V |" in doc and "| **2 iguales** | 0,45 V |" in doc
    assert f"| {sp.FIRMWARE_WATTS:g} W |" in doc and f"{bs.STRIP_WATTS:g} W = 3 A" in doc


def test_one_or_two_cables():
    s, text = sheet({"strips": [{"length_cm": 90, "wire_cm": 210}, {"length_cm": 90, "wire_cm": 220},
                                {"length_cm": 180, "segments": 4, "gap_cm": 50, "wire_cm": 100}, {"length_cm": 90}]})
    rows = table(s, "Cables")
    assert [r["Cables"] for r in rows] == ["1", "2", "2", "1"]        # 2,5 · 2,6 · 2 + 1,5 entre partes · 2
    assert [r["Total"] for r in rows] == ["2,5 m", "5,2 m", "7 m", "2 m"] and "16,7 m en total" in text
    assert "Con dos cables: las tiras 2 y 3." in text and "Sin distancia en el plano: la tira 4." in text
    s, _t = sheet({"strips": [{"length_cm": cm, "wire_cm": w} for cm, w in ((240, 215), (495, 215), (495, 195), (495, 430))]})
    assert [r["Cables"] for r in table(s, "Cables")] == ["1", "2", "1", "2"]          # la larga, uno hasta 2,3 m
    s, text = sheet({"strips": [{"length_cm": 90, "wire_cm": 100}]})
    assert "Con dos cables" not in text and "segundo está cortado" not in text and "Sin distancia" not in text


def test_led_metres_and_rolls():
    s, text = sheet({"strips": [{"length_cm": 180, "segments": 4, "gap_cm": 20}, {"length_cm": 300}, {"length_cm": 300}]})
    assert [r["Cortar"] for r in table(s, "Tira LED")] == ["4 trozos de 45 cm", "300 cm", "300 cm"]
    assert "7,8 m, que salen de 2 rollos de 5 m" in text
    assert bs.rolls([3, 3, 3]) == 3 and bs.rolls([2.5] * 4) == 2 and bs.rolls([]) == 0


def test_expected_measures():
    """Una tira de 3 m pasa de 36 W: la limita su salida, y el monitor lo dice."""
    s, text = sheet({"strips": [{"length_cm": 300, "wire_cm": 100}, {"length_cm": 90, "wire_cm": 100}]})
    rows = table(s, "Pruebas 3")
    assert rows[0]["Corriente"] == "3,2 A (al 81 %)" and rows[1]["Corriente"] == "1,1 A"
    assert [r["Al encender"] for r in rows] == ["1 punto rojo", "2 puntos verdes"] and "(pin 33)" in rows[1]["Salida"]
    assert "(limitado)» en el controlador 1" in text and "(tira 1, al 81 %)" in text
    assert "(limitado)" not in sheet({"strips": [{"length_cm": 90}]})[1]
    # 10 m: la placa entera baja a 76 W, y con la del ESP32, 77
    s, _t = sheet({"strips": [{"length_cm": 240}] * 4})
    assert table(s, "Corriente")[0]["Consumo"] == "77 W = 6,4 A"


def test_tests_follow_the_order():
    plain = sheet({"strips": [{"length_cm": 90}]})[1]
    for word in ("Micrófono", "Texto «", "Buscar placas", "Verticales", "Ganchos y soportes", "Aluminio de", "Formas cerradas",
                 "Partes de", "Soldaduras de", "router"):
        assert word not in plain, word
    full = sheet({"strips": [{"shape": "vline", "length_cm": 90, "finish": "aluminium", "segments": 2}, {"shape": "text", "text": "DJ"},
                             {"shape": "circle", "length_cm": 120, "mount": "hook"}, {"length_cm": 90, "controller": 1}],
                  "controllers": [{"mic": True}, {}]})[1]
    for word in ("Micrófono (controlador 1)", "Texto «DJ»", "encuentra las 2", "Verticales (la tira 1)", "tira 3: 3", "Aluminio de la tira 1",
                 "Formas cerradas (la tira 3)", "Partes de la tira 1", "Soldaduras de la tira 3", 'Letras («DJ»)', DOC):
        assert word in full, word
    many = sheet({"strips": [{"length_cm": 90, "controller": k} for k in range(9)], "controllers": [{}] * 9})[1]
    assert "hace falta un router" in many


def test_only_profiles_has_no_electronics():
    s, text = sheet({"strips": [{"shape": "rect", "length_cm": 180}, {"shape": "text", "text": "DJ"}]}, {"only_profiles": True}, "Para abril")
    assert "Para abril" in text and "PIEZAS QUE HAY QUE IMPRIMIR" in text and "Formas cerradas (la tira 1)" in text
    for word in ("Volt", "monitor", "fuente", "Cable", "AWG22", "Tira LED"):
        assert word not in text, word


@pytest.mark.parametrize("name", sorted(p.stem[8:] for p in WEB.glob("example_*.json") if p.stem != "example_empty"))
def test_every_example_stage(name):
    layout = json.loads((WEB / f"example_{name}.json").read_text(encoding="utf-8"))
    for s in layout["strips"]:
        if s["shape"] in ("circle", "arc"):         # la tienda lo ajusta a piezas enteras antes de calcular
            s["length_cm"] = 240
    s, text = sheet(layout)
    rows = table(s, "Pruebas 3")
    assert len(rows) == len(layout["strips"]) and "OJO" not in text and "nan" not in text
    assert all(float(r["Sube la masa"].split()[0].replace(",", ".")) <= bs.MAX_GROUND_V for r in rows)


def test_html_is_escaped_and_ticks():
    s, _t = sheet({"strips": [{"length_cm": 90}]}, note="<script>alert(1)</script>\nsegunda")
    html = bs.as_html(s, "Hoja <b>")
    assert "<script" not in html and "Hoja &lt;b&gt;" in html and "☐ " in html and f'<a href="{DOC}">' in html


def test_letters_do_not_ask_for_the_bar_diffusers():
    """Los difusores de las letras van con el perfil normal; la capa de 0,16 es solo para los «difusor B»."""
    text = sheet({"strips": [{"shape": "text", "text": "DAVID"}]}, {"only_profiles": True})[1]
    assert "difusores B" not in text and "difusor_B" not in text and "letras_led_v7/1_probar_primero" in text
    text = sheet({"strips": [{"length_cm": 90}, {"shape": "text", "text": "DAVID"}]}, {"only_profiles": True})[1]
    assert "difusores B" in text and "letras_led_v7/1_probar_primero" in text
