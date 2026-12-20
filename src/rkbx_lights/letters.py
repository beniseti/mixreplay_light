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

LETTER_H_M = 0.16          # alto de una letra impresa (una sola altura, decisión del usuario)
GRID_W, GRID_H = 4, 6      # rejilla de la fuente
ADVANCE = 5                # de una letra a la siguiente (4 de letra + 1 de separación), en unidades de rejilla
MAX_CHARS = 16
LEDS_PER_LETTER = 10       # píxeles por letra por defecto (WS2811 12 V: 1 píxel = 3 LEDs)
LETTER_GRAMS = 120.0       # filamento por letra impresa (dato del usuario)
DIFFUSER_GRAMS = 25.0      # filamento por difusor de letra (dato del usuario)

O = [[1, 0], [0, 1], [0, 5], [1, 6], [3, 6], [4, 5], [4, 1], [3, 0], [1, 0]]
P = [[0, 0], [0, 6], [3, 6], [4, 5], [4, 4], [3, 3], [0, 3]]
FONT: dict[str, list[list[list[float]]]] = {
    "A": [[[0, 0], [0, 4], [2, 6], [4, 4], [4, 0]], [[0, 3], [4, 3]]],
    "B": [[[0, 0], [0, 6], [3, 6], [4, 5], [4, 4], [3, 3], [0, 3]], [[3, 3], [4, 2], [4, 1], [3, 0], [0, 0]]],
    "C": [[[4, 5], [3, 6], [1, 6], [0, 5], [0, 1], [1, 0], [3, 0], [4, 1]]],
    "D": [[[0, 0], [0, 6], [2, 6], [4, 4], [4, 2], [2, 0], [0, 0]]],
    "E": [[[4, 6], [0, 6], [0, 0], [4, 0]], [[0, 3], [3, 3]]],
    "F": [[[4, 6], [0, 6], [0, 0]], [[0, 3], [3, 3]]],
    "G": [[[4, 5], [3, 6], [1, 6], [0, 5], [0, 1], [1, 0], [3, 0], [4, 1], [4, 3], [2, 3]]],
    "H": [[[0, 0], [0, 6]], [[4, 0], [4, 6]], [[0, 3], [4, 3]]],
    "I": [[[1, 6], [3, 6]], [[2, 6], [2, 0]], [[1, 0], [3, 0]]],
    "J": [[[1, 6], [4, 6], [4, 1], [3, 0], [1, 0], [0, 1]]],
    "K": [[[0, 0], [0, 6]], [[4, 6], [0, 2]], [[1, 3], [4, 0]]],
    "L": [[[0, 6], [0, 0], [4, 0]]],
    "M": [[[0, 0], [0, 6], [2, 3], [4, 6], [4, 0]]],
    "N": [[[0, 0], [0, 6], [4, 0], [4, 6]]],
    "O": [O],
    "P": [P],
    "Q": [O, [[2, 2], [4, 0]]],
    "R": [P, [[2, 3], [4, 0]]],
    "S": [[[4, 5], [3, 6], [1, 6], [0, 5], [0, 4], [1, 3], [3, 3], [4, 2], [4, 1], [3, 0], [1, 0], [0, 1]]],
    "T": [[[0, 6], [4, 6]], [[2, 6], [2, 0]]],
    "U": [[[0, 6], [0, 1], [1, 0], [3, 0], [4, 1], [4, 6]]],
    "V": [[[0, 6], [2, 0], [4, 6]]],
    "W": [[[0, 6], [1, 0], [2, 4], [3, 0], [4, 6]]],
    "X": [[[0, 6], [4, 0]], [[4, 6], [0, 0]]],
    "Y": [[[0, 6], [2, 3], [4, 6]], [[2, 3], [2, 0]]],
    "Z": [[[0, 6], [4, 6], [0, 0], [4, 0]]],
    "0": [O, [[1, 1], [3, 5]]],
    "1": [[[1, 5], [2, 6], [2, 0]], [[1, 0], [3, 0]]],
    "2": [[[0, 5], [1, 6], [3, 6], [4, 5], [4, 4], [0, 0], [4, 0]]],
    "3": [[[0, 5], [1, 6], [3, 6], [4, 5], [4, 4], [3, 3], [4, 2], [4, 1], [3, 0], [1, 0], [0, 1]], [[1, 3], [3, 3]]],
    "4": [[[3, 0], [3, 6], [0, 2], [4, 2]]],
    "5": [[[4, 6], [0, 6], [0, 3], [3, 3], [4, 2], [4, 1], [3, 0], [0, 0]]],
    "6": [[[4, 5], [3, 6], [1, 6], [0, 5], [0, 1], [1, 0], [3, 0], [4, 1], [4, 2], [3, 3], [0, 3]]],
    "7": [[[0, 6], [4, 6], [1, 0]]],
    "8": [[[1, 3], [0, 4], [0, 5], [1, 6], [3, 6], [4, 5], [4, 4], [3, 3], [1, 3], [0, 2], [0, 1], [1, 0], [3, 0], [4, 1],
           [4, 2], [3, 3]]],
    "9": [[[4, 3], [1, 3], [0, 4], [0, 5], [1, 6], [3, 6], [4, 5], [4, 1], [3, 0], [1, 0]]],
    "-": [[[1, 3], [3, 3]]],
    "!": [[[2, 6], [2, 2]], [[2, 0.7], [2, 0]]],
    "?": [[[0, 5], [1, 6], [3, 6], [4, 5], [4, 4], [2, 3], [2, 2]], [[2, 0.7], [2, 0]]],
    " ": [],
}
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
    n = len(clean_text(text))
    return max(1, n) * ADVANCE * unit_m() - unit_m()


def stroke_length(ch: str) -> float:
    """Recorrido de los trazos de un carácter, en unidades de rejilla."""
    return sum(math.dist(a, b) for st in FONT.get(ch, []) for a, b in zip(st, st[1:]))


def strip_length_m(text: str) -> float:
    """Metros de tira LED que lleva el texto (por dentro de los trazos de cada letra)."""
    return sum(stroke_length(c) for c in clean_text(text)) * unit_m()


def js_source() -> str:
    data = json.dumps({"LETTER_H_M": LETTER_H_M, "GRID_W": GRID_W, "GRID_H": GRID_H, "ADVANCE": ADVANCE,
                       "MAX_CHARS": MAX_CHARS, "LEDS_PER_LETTER": LEDS_PER_LETTER, "FONT": FONT},
                      separators=(",", ":"), ensure_ascii=False)
    return ("// Generado con `python -m rkbx_lights.letters` desde rkbx_lights/letters.py: no editar a mano.\n"
            f"export const LETTERS = {data};\n")


JS_PATH = Path(__file__).with_name("web") / "letters.js"

if __name__ == "__main__":
    JS_PATH.write_text(js_source(), encoding="utf-8")
    print(f"Escrito {JS_PATH}")
