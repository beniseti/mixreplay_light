"""Elemento TEXTO: letras comunes (Python/web/tienda), montaje y presupuesto."""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "cloud"))

from rkbx_lights import letters as L  # noqa: E402
from rkbx_lights import layout as LY  # noqa: E402


def test_web_font_is_generated_from_python():
    """Lo de la web y lo de la tienda (`python -m rkbx_lights.letters`)."""
    assert L.JS_PATH.read_text(encoding="utf-8") == L.js_source()
    assert L.SHOP_PATH.read_text(encoding="utf-8") == L.shop_source()


def test_web_draws_the_printed_letters():
    """La escena dibuja el mismo contorno que los STL (Archivo Black), no otra tipografía."""
    js = L.JS_PATH.read_text(encoding="utf-8")
    data = json.loads(js[js.index("{"):js.rindex("}") + 1])
    assert data["OUTLINE"] == L.OUTLINE and set(L.OUTLINE) == set(L.FONT)
    assert "LETTERS.OUTLINE" in (L.JS_PATH.parent / "layout.js").read_text(encoding="utf-8")


def test_shop_letters_match():
    sp = pytest.importorskip("rkbx_cloud.shop_pricing")
    assert sp.LETTER_H_CM == pytest.approx(L.LETTER_H_M * 100)
    assert sp.LETTER_UNITS == {c: round(L.stroke_length(c), 3) for c in L.FONT}
    assert sp.clean_text("Holá dj") == L.clean_text("Holá dj") == "HOLA DJ"
    assert sp.clean_text("¡año-1?") == L.clean_text("¡año-1?") == "¡AÑO1?"          # hay Ñ y signos; guion, no


def test_text_strip_is_a_line_for_the_lights():
    strips = LY.normalize_layout({"strips": [{"shape": "text", "text": "mix!", "leds": 40, "segments": 4}]})
    s = strips[0]
    assert s.shape == "text" and s.text == "MIX!"
    assert LY.length_m(s) == pytest.approx(L.text_length_m("MIX!"))
    params = LY.layout_command(strips, (4.0, 3.0)).params["strips"][0]
    assert "shape" not in params                     # el ESP32 lo trata como una recta
    assert LY.layout_to_config(strips)["strips"][0]["text"] == "MIX!"
    assert LY.normalize_layout({"strips": [{"shape": "text", "text": "@@"}]})[0].shape == "line"


def test_shop_quotes_printed_letters():
    sp = pytest.importorskip("rkbx_cloud.shop_pricing")
    r = sp.quote({"strips": [{"shape": "text", "text": "Hi DJ"}]}, None, sp.DEFAULT_SETTINGS)
    row = r["strips"][0]
    assert row["letters"] == 4 and row["profile_cm"] == 0
    assert row["grams"] == pytest.approx(4 * (52 + 5))
    assert row["requested_cm"] == pytest.approx(L.strip_length_m("HI DJ") * 100, abs=0.1)
    assert any(line["key"] == "printed_letters" and line["qty"] == 4 for line in r["lines"])


def test_letters_measure_what_is_printed():
    """Las de `stl_luces/letras_led_v7`: 10 cm de alto, y ninguna pasa de la impresora del usuario (18 cm)."""
    u = L.unit_m() * 1000
    assert set(L.BRIDGE) == set(L.FONT) - {" "}
    for ch in L.BRIDGE:
        xs, ys = zip(*(p for poly in L.OUTLINE[ch] for p in poly))
        assert min(xs) > -0.01 and max(xs) * u < 180 and (max(ys) - min(ys)) * u < 180, ch
        # la web decide por el sentido qué es letra y qué es hueco: si se invierte, la D, la A y la O salen sin cara
        area = [sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(p, p[1:] + p[:1])) / 2 for p in L.OUTLINE[ch]]
        assert min(area) < 0 and -min(area) == max(map(abs, area)), ch
        assert (max(area) > 0) == (ch in "ABDOPQR0689"), ch
        assert max(xs) * u + 8 == pytest.approx(L.ADV[ch] * u, abs=0.1), ch             # 8 mm entre letras
        if ch.isalnum() and ch != "Ñ":
            assert max(ys) * u == pytest.approx(101, abs=1.1), ch
        assert 60 < L.stroke_length(ch) * u < 320, ch                                    # su tira LED
        for a, b in L.BRIDGE[ch]:
            assert a is None or b is None or 0 <= a < b <= max(xs) + 0.01, ch
