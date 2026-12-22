"""Letras LED (elemento TEXTO): fuente de trazos propia, la misma en Python (STL, cálculos) y en la web
(`web/letters.js`, generado con `python -m rkbx_lights.letters`; un test comprueba que coincide).

Cada carácter son trazos (polilíneas) en una rejilla de 4 de ancho × 6 de alto; la tira LED va por
dentro del canal que sigue esos trazos. Diseño propio (decisión del usuario, 20 diciembre 2026: las
letras de MakerWorld tienen una licencia que no deja venderlas).

En el montaje un texto es una tira con `shape: "text"` y `text`: para el ESP32 y los efectos es una
recta del largo del texto (`text_length_m`); una zona por letra (`segments` = letras) o todo el texto
una zona (`segments` = 1), a elegir.
"""

from __future__ import annotations

import json
import math
from pathlib import Path

LETTER_H_M = 0.11          # alto de las mayúsculas: una sola altura; 11 cm para que la W quepa en la impresora de 18 × 18 × 18 cm del usuario
GRID_H = 6                 # alto de las mayúsculas, en unidades de la fuente
MAX_CHARS = 16
LEDS_PER_LETTER = 10       # píxeles por letra por defecto (WS2811 12 V: 1 píxel = 3 LEDs)
LETTER_GRAMS = 120.0       # filamento por letra impresa (dato del usuario)
DIFFUSER_GRAMS = 25.0      # filamento por difusor de letra (dato del usuario)

# Letras de caja con la forma de Archivo Black (SIL OFL 1.1; decisión del usuario, 20 diciembre 2026:
# «que se parezcan a las mías»). letters_data.json sale de tools/make_letters.py: contorno de cada
# letra (la caja) y su esqueleto (por dónde va la tira, por el fondo), en unidades de 6 = alto.
_DATA = json.loads(Path(__file__).with_name("letters_data.json").read_text(encoding="utf-8"))
FONT: dict[str, list[list[list[float]]]] = _DATA["strokes"]
OUTLINE: dict[str, list[list[list[float]]]] = _DATA["outline"]
ADV: dict[str, float] = _DATA["advance"]


ACCENTS = str.maketrans("ÁÀÄÂÉÈËÊÍÌÏÎÓÒÖÔÚÙÜÛÑÇ", "AAAAEEEEIIIIOOOOUUUUNC")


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
                       "OUTLINE": OUTLINE},
                      separators=(",", ":"), ensure_ascii=False)
    return ("// Generado con `python -m rkbx_lights.letters` desde rkbx_lights/letters.py: no editar a mano.\n"
            f"export const LETTERS = {data};\n")


JS_PATH = Path(__file__).with_name("web") / "letters.js"

if __name__ == "__main__":
    JS_PATH.write_text(js_source(), encoding="utf-8")
    print(f"Escrito {JS_PATH}")
