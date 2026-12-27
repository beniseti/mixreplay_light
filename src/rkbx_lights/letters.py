"""Letras LED (elemento TEXTO): las medidas de las letras que se imprimen, iguales en Python, en la web
(`web/letters.js`) y en la tienda (`cloud/rkbx_cloud/letters.json`). Los dos archivos se generan con
`python -m rkbx_lights.letters`; un test comprueba que coinciden.

Las piezas son `stl_luces/letras_led_v7` (decisión del usuario, 27 diciembre 2026): 10 cm de alto y 29 mm
de fondo, sin zócalo, unidas con puentes por los que pasa el cable. Aquí no se generan sus STL. La
tipografía es Archivo Black (SIL OFL 1.1), que deja vender piezas hechas con sus contornos.

En el montaje un texto es una tira con `shape: "text"` y `text`: para el ESP32 y los efectos es una
recta del largo del texto (`text_length_m`); una zona por letra (`segments` = letras) o todo el texto
una zona (`segments` = 1), a elegir.
"""

from __future__ import annotations

import json
import math
from pathlib import Path

LETTER_H_M = 0.10          # alto de las mayúsculas: una sola altura
GRID_H = 6                 # alto de las mayúsculas, en unidades de la fuente
MAX_CHARS = 16
LEDS_PER_LETTER = 10       # píxeles por letra por defecto (WS2811 12 V: 1 píxel = 3 LEDs)

# letters_data.json sale de los STL con tools/make_letters.py: contorno de cada letra, el recorrido de la
# tira por su carril y, a la altura de cada puente, dónde empieza y acaba la letra (None = sin agujero),
# en unidades de 6 = alto.
_DATA = json.loads(Path(__file__).with_name("letters_data.json").read_text(encoding="utf-8"))
FONT: dict[str, list[list[list[float]]]] = _DATA["strokes"]
OUTLINE: dict[str, list[list[list[float]]]] = _DATA["outline"]
ADV: dict[str, float] = _DATA["advance"]
BRIDGE: dict[str, list[list[float | None]]] = _DATA["bridge"]

ACCENTS = str.maketrans("ÁÀÄÂÉÈËÊÍÌÏÎÓÒÖÔÚÙÜÛÇ", "AAAAEEEEIIIIOOOOUUUUC")


def clean_text(text) -> str:
    """Texto que se puede hacer: mayúsculas, sin acentos, solo los caracteres de la fuente."""
    t = str(text or "").upper().translate(ACCENTS)
    return "".join(c for c in t if c in FONT)[:MAX_CHARS]


def letters(text: str) -> list[str]:
    """Caracteres que llevan pieza impresa (los espacios no)."""
    return [c for c in clean_text(text) if c != " "]


def unit_m() -> float:
    return LETTER_H_M / GRID_H


def text_length_m(text: str) -> float:
    """Ancho del texto (de la primera letra a la última), en metros."""
    t = clean_text(text) or "I"
    return sum(ADV[c] for c in t) * unit_m()


def offsets(text: str) -> list[float]:
    """Dónde empieza cada carácter (en unidades), de izquierda a derecha."""
    out, x = [], 0.0
    for c in clean_text(text):
        out.append(x)
        x += ADV[c]
    return out


def stroke_length(ch: str) -> float:
    """Recorrido de los trazos de un carácter, en unidades de rejilla."""
    return sum(math.dist(a, b) for st in FONT.get(ch, []) for a, b in zip(st, st[1:]))


def strip_length_m(text: str) -> float:
    """Metros de tira LED que lleva el texto (por dentro de los trazos de cada letra)."""
    return sum(stroke_length(c) for c in clean_text(text)) * unit_m()


def js_source() -> str:
    data = json.dumps({"LETTER_H_M": LETTER_H_M, "GRID_H": GRID_H, "ADV": ADV,
                       "MAX_CHARS": MAX_CHARS, "LEDS_PER_LETTER": LEDS_PER_LETTER, "FONT": FONT,
                       "OUTLINE": OUTLINE, "BRIDGE": BRIDGE},
                      separators=(",", ":"), ensure_ascii=False)
    return ("// Generado con `python -m rkbx_lights.letters` desde rkbx_lights/letters.py: no editar a mano.\n"
            f"export const LETTERS = {data};\n")


def shop_source() -> str:
    """Lo que necesita la tienda, que no carga este paquete: centímetros de tira y, en mm, dónde se une cada letra."""
    mm = unit_m() * 1000
    return json.dumps({"height_cm": LETTER_H_M * 100,
                       "units": {c: round(stroke_length(c), 3) for c in FONT},
                       "advance_mm": {c: round(v * mm, 1) for c, v in ADV.items()},
                       "bridge_mm": {c: [[None if x is None else round(x * mm, 1) for x in side] for side in v]
                                     for c, v in BRIDGE.items()}}, ensure_ascii=False, separators=(",", ":")) + "\n"


JS_PATH = Path(__file__).with_name("web") / "letters.js"
SHOP_PATH = Path(__file__).resolve().parents[2] / "cloud" / "rkbx_cloud" / "letters.json"

if __name__ == "__main__":
    for path, source in ((JS_PATH, js_source()), (SHOP_PATH, shop_source())):
        path.write_text(source, encoding="utf-8", newline="\n")
        print(f"Escrito {path}")
