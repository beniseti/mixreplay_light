"""Elemento TEXTO: fuente común (Python/web/tienda), montaje, presupuesto y letras STL."""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "cloud"))

from rkbx_lights import letters as L  # noqa: E402
from rkbx_lights import layout as LY  # noqa: E402


def test_web_font_is_generated_from_python():
    assert L.JS_PATH.read_text(encoding="utf-8") == L.js_source()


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
    assert row["grams"] == pytest.approx(4 * (120 + 25))
    assert row["requested_cm"] == pytest.approx(L.strip_length_m("HI DJ") * 100, abs=0.1)
    assert any(line["key"] == "printed_letters" and line["qty"] == 4 for line in r["lines"])


def test_letter_stl(tmp_path):
    np = pytest.importorskip("numpy")
    from rkbx_lights.letters_stl import LetterOptions, diffuser_heights, export_letters, letter_heights
    o = LetterOptions()
    h, _, _ = letter_heights("A", o)
    assert h.max() == o.depth and (h == o.floor).any()
    # dos agujeros para los JST dentro del canal (huecos rodeados de fondo)
    assert (h == 0).sum() > 500
    d, _, _ = diffuser_heights("A", o)
    assert d.max() > 0
    lines = export_letters(tmp_path, "A1")
    assert {p.name for p in tmp_path.glob("*.stl")} == {"letra_A.stl", "difusor_A.stl", "letra_1.stl", "difusor_1.stl"}
    assert all(any(c in ln for c in "×x") for ln in lines if ".stl" in ln)
    size = (tmp_path / "letra_A.stl").stat().st_size
    assert 84 < size < 10_000_000


def test_every_letter_fits_the_printer():
    """Impresora del usuario: 18 × 18 × 18 cm; nada puede pasar de ahí."""
    np = pytest.importorskip("numpy")
    from rkbx_lights.letters_stl import LetterOptions, diffuser_heights, letter_heights
    o = LetterOptions()
    for ch in L.FONT:
        if ch == " ":
            continue
        for h, _, _ in (letter_heights(ch, o), diffuser_heights(ch, o)):
            ys, xs = (h > 0).nonzero()
            assert (np.ptp(xs) + 1) * o.res <= 180 and (np.ptp(ys) + 1) * o.res <= 180, ch
            assert h.max() <= 180
