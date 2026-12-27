"""Qué piezas hay que imprimir en 3D para un presupuesto de la tienda, cuántas y cuánto tardan (pedido del
usuario, 24 diciembre 2026: «que me dé el desglose de todas las piezas que hay que imprimir, con el tiempo
aproximado de impresión, con el preset de Standard de Bambu Lab»). Solo lo ve el administrador.

:func:`plan` lo saca del montaje guardado y del cálculo de :mod:`.shop_pricing`, así que también vale para los
presupuestos de antes. Los nombres son los de los STL (``stl_luces/juego_actual_15cm``, las
piezas del 27 diciembre 2026, y ``stl_luces/letras_led_v7``).
Tiempos y gramos: ``print_pieces.json``, que escribe ``cloud/tools/slice_print_pieces.py`` laminando cada pieza
con Bambu Studio. **Una pieza nueva en la tienda necesita aquí su caso**, y su STL laminado.
"""
from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

DATA = Path(__file__).with_name("print_pieces.json")
CM = 15.0                                   # largo de cada módulo
COVERS_FROM = 4                             # módulos: las barras más cortas no llevan embellecedores
CURVES = {22.5: "curva22", 45.0: "curva45", 90.0: "curva90"}
MOUNTS = {"hook": "gancho_cable", "tilt15": "gancho_inclinable_15_cable", "tilt30": "gancho_inclinable_30_cable",
          "tilt45": "gancho_inclinable_45_cable", "tie": "gancho_bridas_cable"}
STRAIGHT, LAST = "vertical_cable_v2", "vertical_final_cable"
CHAR_FILE = {"Ñ": "ENE", "!": "exclamacion_cierre", "¡": "exclamacion_apertura",
             "?": "interrogacion_cierre", "¿": "interrogacion_apertura"}      # nombres de los STL de las letras
BRIDGES = (25, 35, 45, 55, 65, 75, 85)      # largo de los puentes que unen dos letras (mm)
BRIDGE_IN = 12.0                            # lo que entra en las dos letras, 6 mm en cada una; como poco, la mitad (supuesto)

LABELS = {
    STRAIGHT: ("Módulo recto", "Straight module"),
    LAST: ("Módulo recto, el último de la barra", "Straight module, last one of the bar"),
    "vertical_base_v3": ("Base de la columna", "Column base"),
    "tapon": ("Tapón del lateral de una letra", "Letter side plug"),
    "tapon_vertical": ("Tapón de la columna", "Column cap"),
    "curva22": ("Curva abierta (22,5°)", "Wide curve (22.5°)"), "curva45": ("Curva de 45°", "45° curve"),
    "curva90": ("Curva de 90°", "90° curve"), "esquina90": ("Esquina de 90°", "90° corner"),
    "zig_cable_v2": ("Zigzag, zig", "Zigzag, zig module"), "zag_cable_v2": ("Zigzag, zag", "Zigzag, zag module"),
    "gancho_cable": ("Gancho", "Hook"), "gancho_bridas_cable": ("Gancho para bridas", "Cable tie hook"),
    "gancho_inclinable_15_cable": ("Gancho inclinable, 15°", "Tilting hook, 15°"),
    "gancho_inclinable_30_cable": ("Gancho inclinable, 30°", "Tilting hook, 30°"),
    "gancho_inclinable_45_cable": ("Gancho inclinable, 45°", "Tilting hook, 45°"),
    "embellecedor_guia": ("Guía para el cable", "Cable guide"),
    "difusor_B_medio": ("Difusor corto, el primero", "Short diffuser, first one"),
    "difusor_B_medio_base": ("Difusor corto, el de encima de la base", "Short diffuser, above the base"),
    "difusor_B_medio_final": ("Difusor corto, el último", "Short diffuser, last one"),
    "difusor_B_recto": ("Difusor recto", "Straight diffuser"),
    "difusor_B_curva22": ("Difusor de curva abierta", "Wide curve diffuser"),
    "difusor_B_curva45": ("Difusor de curva de 45°", "45° curve diffuser"),
    "difusor_B_curva90": ("Difusor de curva de 90°", "90° curve diffuser"),
    "difusor_B_esquina90": ("Difusor de esquina", "Corner diffuser"),
    "difusor_B_zigzag_A": ("Difusor de zag", "Zag diffuser"), "difusor_B_zigzag_B": ("Difusor de zig", "Zig diffuser"),
}
SUFFIX = {"derecha": ("derecha", "right"), "izquierda": ("izquierda", "left"),
          "hueco": ("con hueco", "socket end"), "macho": ("con macho", "plug end")}
# Cómo se llama cada módulo en el nombre de un embellecedor (``embellecedor_union_recto_a_22der``)
ENDS = {"recto": ("recta", "straight"), "zig": ("zig", "zig"), "zag": ("zag", "zag"),
        **{a + s: (f"curva de {a}° {w[0]}", f"{a}° {w[1]} curve") for a in ("22", "45", "90")
           for s, w in (("der", SUFFIX["derecha"]), ("izq", SUFFIX["izquierda"]))}}
SHAPES = {"line": "recta", "vline": "vertical", "arc": "arco", "circle": "círculo", "corner": "esquina", "rect": "marco",
          "zigzag": "zigzag", "chain": "compuesta", "path": "personalizada"}      # para el correo del presupuesto
NOTES = {
    "no_piece": ("Tira {n}: esta forma o medida no sale con las piezas de 15 cm; su estructura no está en la lista.",
                 "Strip {n}: this shape or size can't be made with the 15 cm pieces; its frame isn't on the list."),
    "no_time": ("Sin tiempo de impresión: {ids}. Hay que laminarlas (cloud/tools/slice_print_pieces.py).",
                "No print time for: {ids}. They need slicing (cloud/tools/slice_print_pieces.py)."),
}


@lru_cache
def letters() -> dict:
    """Medidas de las letras (``letters.json``, de ``python -m rkbx_lights.letters``)."""
    return json.loads(DATA.with_name("letters.json").read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def sliced() -> dict:
    return json.loads(DATA.read_text(encoding="utf-8"))


def _num(v, default: float) -> float:
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


def _hand(deg: float) -> str:
    return "izquierda" if deg < 0 else "derecha"


def _curve(deg: float, cm: float) -> list[str] | None:
    """Módulos de una curva: todos iguales, o None si no hay pieza de ese radio."""
    n = max(1, round(cm / CM))
    each = abs(deg) / n
    name = next((f for d, f in CURVES.items() if abs(each - d) < 0.5), None)
    return [f"{name}_{_hand(deg)}_cable_v2"] * n if name else None


def _modules(strip: dict, row: dict) -> tuple[list[str], bool] | None:
    """(módulos en orden de una barra, si es cerrada). Las rectas, ``STRAIGHT``."""
    shape, n = row["shape"], round(_num(row.get("profile_cm"), 0) / CM)
    if shape in ("line", "vline"):
        return [STRAIGHT] * max(1, round(n / max(1, row.get("parts") or 1))), False
    if shape in ("arc", "circle"):
        deg = 360.0 if shape == "circle" else _num(strip.get("bend"), 180.0)
        mods = _curve(deg, row["requested_cm"])
        return (mods, shape == "circle") if mods else None
    if shape == "corner":
        deg, total = _num(strip.get("bend"), 90.0), n * CM
        if abs(abs(deg) - 90) > 0.5 or n < 1:
            return None
        before = min(n - 1, max(0, round((total * _num(strip.get("split"), 0.5) - CM / 2) / CM)))
        return [STRAIGHT] * before + [f"esquina90_{_hand(deg)}_cable_v2"] + [STRAIGHT] * (n - 1 - before), False
    if shape == "rect":
        return (["esquina90_derecha_cable_v2"] * 4 + [STRAIGHT] * (n - 4), True) if n >= 4 else None
    if shape == "zigzag":
        n, first = round(_num(row.get("modules"), 0)) or n, _num(strip.get("bend"), 1.0) < 0
        return [("zag_cable_v2", "zig_cable_v2")[(i + (not first)) % 2] for i in range(max(1, n))], False
    if shape == "chain":
        mods: list[str] = []
        for p in strip.get("pieces") or []:
            deg, cm = _num(p.get("deg"), 0.0), _num(p.get("cm"), CM)
            if p.get("kind") == "curve":
                part = _curve(deg, cm)
                if part is None:
                    return None
                mods += part
            elif p.get("kind") == "corner":
                if abs(abs(deg) - 90) > 0.5:
                    return None
                mods += [f"esquina90_{_hand(deg)}_cable_v2"] + [STRAIGHT] * (max(1, round(cm / CM)) - 1)
            else:
                mods += [STRAIGHT] * max(1, round(cm / CM))
        return (mods, False) if mods else None
    return None                             # figura dibujada en el simulador


def _end(module: str) -> str:
    """Cómo nombran los embellecedores un módulo; una esquina empieza y acaba recta."""
    kind, _, rest = module.partition("_")
    if kind.startswith("curva"):
        return kind[5:] + ("izq" if rest.startswith("izquierda") else "der")
    return kind if kind in ("zig", "zag") else "recto"


def _covers(mods: list[str], closed: bool) -> list[str]:
    """Los embellecedores de una barra: tapan la junta y el cable por detrás, **una junta sí y otra no** desde la
    primera, y solo en barras de ``COVERS_FROM`` módulos o más (decisiones del usuario, 27 diciembre 2026). Hay uno para cada pareja de módulos, y el nombre dice cuál
    acaba y cuál empieza ahí (comprobado encajando los STL)."""
    if len(mods) < COVERS_FROM:
        return []
    return [f"embellecedor_union_{_end(a)}_a_{_end(b)}" for a, b in zip(mods, mods[1:] + mods[:1] if closed else mods[1:])][::2]


def covers(strip: dict, row: dict) -> int:
    """Embellecedores de una tira impresa: los que se cobran y los que se imprimen. Cada parte empieza de nuevo."""
    if not row.get("printed") or row["shape"] == "text":
        return 0
    mods, closed = _modules(strip, row) or (["?"] * max(1, round(_num(row.get("profile_cm"), 0) / CM)),
                                            row["shape"] in ("circle", "rect") or bool(strip.get("closed")))
    return max(1, row.get("parts") or 1) * len(_covers(mods, closed))


def _bar(mods: list[str], closed: bool, column: bool = False) -> list[str]:
    """Todo lo que se imprime de una barra: módulos, difusores y embellecedores (guía «Montar las barras LED»)."""
    out = list(mods)
    if not closed and out[-1] == STRAIGHT:
        out[-1] = LAST                      # sin macho en el extremo
    # Una recta empieza y acaba con un difusor corto: sus juntas no coinciden con las de los módulos
    tail = len(mods) if closed else next((i for i in range(len(mods), 0, -1) if mods[i - 1] != STRAIGHT), 0)
    for m in mods[:tail]:
        name = m.removesuffix("_cable_v2")
        if m == STRAIGHT:
            out.append("difusor_B_recto")
        elif name.startswith("esquina90"):
            out += [f"difusor_B_{name}_hueco", f"difusor_B_{name}_macho"]
        elif name in ("zig", "zag"):        # las dos mitades son la misma pieza, girada media vuelta
            out += ["difusor_B_zigzag_" + ("B" if name == "zig" else "A")] * 2
        else:
            out.append(f"difusor_B_{name}")
    if tail < len(mods):                    # el de una columna deja libre lo que entra en la base
        out += ["difusor_B_medio" + ("_base" if column else ""), *["difusor_B_recto"] * (len(mods) - tail - 1),
                "difusor_B_medio_final"]
    # Una guía sujeta el cable donde entra en la barra; en una columna entra por la base
    return out + _covers(mods, closed) + ([] if column else ["embellecedor_guia"])


def _joints(text: str) -> list[str]:
    """Los puentes entre letras seguidas, también a los lados de un espacio (dos por unión, o uno si a esa altura no
    llega ninguno), y un tapón en cada agujero lateral que queda libre."""
    data, out = letters(), []
    adv, sides = data["advance_mm"], data["bridge_mm"]
    free = sum(x is not None for ch in text if ch != " " for side in sides[ch] for x in side)
    prev, space = None, 0.0
    for ch in text:
        if ch == " ":
            space += adv[" "]
            continue
        gaps = [adv[prev] - a[1] + space + b[0] for a, b in zip(sides[prev], sides[ch])
                if a[1] is not None and b[0] is not None] if prev else []
        found = [next((n for n in BRIDGES if n >= gap + BRIDGE_IN), BRIDGES[-1]) for gap in gaps
                 if gap + BRIDGE_IN / 2 <= BRIDGES[-1]]
        if gaps and not found:              # el más largo, juntando un poco más las dos letras («¿T»)
            found = [BRIDGES[-1]]
        out += [f"puente_{n}" for n in found]
        free -= 2 * len(found)
        prev, space = ch, 0.0
    return out + ["tapon"] * free


def strip_pieces(strip: dict, row: dict) -> tuple[list[str], bool]:
    """(piezas de una tira, si falta su estructura porque no hay pieza para esa forma)."""
    out: list[str] = []
    missing = False
    if row["shape"] == "text":
        text = "".join(c for c in row.get("text") or "" if c in letters()["units"])     # los de antes podían llevar guion
        for ch in text:
            if ch != " ":
                name = CHAR_FILE.get(ch, ch)
                out += [name + "_cuerpo", name + "_difusor_04"]
        return out + _joints(text), False
    if row.get("printed"):
        found = _modules(strip, row)
        if found:
            out = _bar(*found, column=row["shape"] == "vline")          # solo un tramo va metido en la base
            out += _bar(*found) * (max(1, row.get("parts") or 1) - 1)
            if row["shape"] == "vline":
                out.append("tapon_vertical")
        else:
            missing = True
    if row["shape"] == "vline":
        out.append("vertical_base_v3")
    if row.get("mount") in MOUNTS:
        out += [MOUNTS[row["mount"]]] * int(_num(row.get("mounts"), 0))
    return out, missing


def duration(minutes: float) -> str:
    h, m = divmod(max(1, round(minutes)) if minutes else 0, 60)
    return f"{h} h {m} min" if h else f"{m} min"


def label(piece: str, lang: str = "es") -> str:
    i = 1 if lang == "en" else 0
    if piece in LABELS:
        return LABELS[piece][i]
    if m := re.fullmatch(r"embellecedor_union_(\w+?)_a_(\w+)", piece):
        return ("Embellecedor, de {} a {}", "Joint cover, {} to {}")[i].format(ENDS[m[1]][i], ENDS[m[2]][i])
    if m := re.fullmatch(r"(\w+?)_(cuerpo|difusor_04)", piece):
        ch = next((c for c, n in CHAR_FILE.items() if n == m[1]), m[1])
        return {"cuerpo": ("Letra «{}»", "Letter “{}”"), "difusor_04": ("Difusor de «{}»", "Diffuser for “{}”")}[m[2]][i].format(ch)
    if m := re.fullmatch(r"puente_(\d+)", piece):
        return ("Puente entre letras, {} mm", "Link between letters, {} mm")[i].format(m[1])
    base, _, end = piece.removesuffix("_cable_v2").rpartition("_")
    return f"{label(base, lang)}, {SUFFIX[end][i]}" if end in SUFFIX else piece


def plan(layout, result: dict, lang: str = "es") -> dict:
    """Lista de piezas de un presupuesto (con las tiras que las llevan), y el total de tiempo y filamento."""
    data, i = sliced(), 1 if lang == "en" else 0
    strips = (layout or {}).get("strips") if isinstance(layout, dict) else None
    count: dict[str, int] = {}
    where: dict[str, list[int]] = {}
    notes = []
    for row in result.get("strips") or []:
        k = row["index"] - 1
        strip = strips[k] if isinstance(strips, list) and k < len(strips) and isinstance(strips[k], dict) else {}
        pieces, missing = strip_pieces(strip, row)
        if missing:
            notes.append(NOTES["no_piece"][i].format(n=row["index"]))
        for p in pieces:
            count[p] = count.get(p, 0) + 1
            if row["index"] not in where.setdefault(p, []):
                where[p].append(row["index"])
    items = []
    for p in sorted(count, key=lambda p: "difusor" in p):      # la estructura y luego los difusores
        d, n = data["pieces"].get(p, {}), count[p]
        items.append({"id": p, "label": label(p, lang), "diffuser": "difusor" in p, "strips": where[p], "qty": n,
                      "min": d.get("min"), "g": d.get("g"), "total_min": round(n * d.get("min", 0), 1),
                      "total_g": round(n * d.get("g", 0), 1)})
    unknown = [x["id"] for x in items if x["min"] is None]
    if unknown:
        notes.append(NOTES["no_time"][i].format(ids=", ".join(unknown)))
    return {**{k: data[k] for k in ("printer", "preset", "filament", "diffuser_preset", "diffuser_infill")}, "items": items, "notes": notes,
            "qty": sum(count.values()), "minutes": round(sum(x["total_min"] for x in items), 1),
            "grams": round(sum(x["total_g"] for x in items), 1),
            "diffuser_grams": round(sum(x["total_g"] for x in items if x["diffuser"]), 1)}
