"""Qué piezas hay que imprimir en 3D para un presupuesto de la tienda, cuántas y cuánto tardan (pedido del
usuario, 24 diciembre 2026: «que me dé el desglose de todas las piezas que hay que imprimir, con el tiempo
aproximado de impresión, con el preset de Standard de Bambu Lab»). Solo lo ve el administrador.

:func:`plan` lo saca del montaje guardado y del cálculo de :mod:`.shop_pricing`, así que también vale para los
presupuestos de antes. Los nombres son los de los STL (``stl_luces/modulos_led_15cm``,
``stl_luces/manguitos_curvas/modulos_15cm`` y ``lights stl --letras``).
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
CURVES = {22.5: "curva22", 45.0: "curva45", 90.0: "curva90"}
MOUNTS = {"hook": "gancho", "tilt15": "gancho_inclinable_15", "tilt30": "gancho_inclinable_30",
          "tilt45": "gancho_inclinable_45", "tie": "gancho_bridas"}
CHAR_FILE = {"-": "guion", "!": "exclamacion", "?": "interrogacion"}     # como letters_stl.letter_parts

LABELS = {
    "vertical": ("Módulo recto", "Straight module"),
    "vertical_final": ("Módulo recto, el último de la barra", "Straight module, last one of the bar"),
    "vertical_base_v2": ("Base de la columna", "Column base"),
    "tapon_vertical": ("Tapón de la columna", "Column cap"),
    "curva22": ("Curva abierta (22,5°)", "Wide curve (22.5°)"), "curva45": ("Curva de 45°", "45° curve"),
    "curva90": ("Curva de 90°", "90° curve"), "esquina90": ("Esquina de 90°", "90° corner"),
    "zig": ("Zigzag, zig", "Zigzag, zig"), "zag": ("Zigzag, zag", "Zigzag, zag"),
    "gancho": ("Gancho", "Hook"), "gancho_bridas": ("Gancho para bridas", "Cable tie hook"),
    "gancho_inclinable_15": ("Gancho inclinable, 15°", "Tilting hook, 15°"),
    "gancho_inclinable_30": ("Gancho inclinable, 30°", "Tilting hook, 30°"),
    "gancho_inclinable_45": ("Gancho inclinable, 45°", "Tilting hook, 45°"),
    "manguito_union": ("Manguito de refuerzo, recta con recta", "Reinforcing sleeve, straight to straight"),
    "manguito_curva22": ("Manguito de refuerzo, recta con curva abierta", "Reinforcing sleeve, straight to wide curve"),
    "manguito_curva45": ("Manguito de refuerzo, recta con curva de 45°", "Reinforcing sleeve, straight to 45° curve"),
    "manguito_curva90": ("Manguito de refuerzo, recta con curva de 90°", "Reinforcing sleeve, straight to 90° curve"),
    "manguito_zig_a_zag": ("Manguito de refuerzo, de zig a zag", "Reinforcing sleeve, zig to zag"),
    "manguito_zag_a_zig": ("Manguito de refuerzo, de zag a zig", "Reinforcing sleeve, zag to zig"),
    "difusor_solape_medio": ("Difusor corto, el primero", "Short diffuser, first one"),
    "difusor_solape_medio_final": ("Difusor corto, el último", "Short diffuser, last one"),
    "difusor_solape_recto": ("Difusor recto", "Straight diffuser"),
    "difusor_solape_curva22": ("Difusor de curva abierta", "Wide curve diffuser"),
    "difusor_solape_curva45": ("Difusor de curva de 45°", "45° curve diffuser"),
    "difusor_solape_curva90": ("Difusor de curva de 90°", "90° curve diffuser"),
    "difusor_solape_esquina90": ("Difusor de esquina", "Corner diffuser"),
    "difusor_zigzag_A": ("Difusor de zag", "Zag diffuser"), "difusor_zigzag_B": ("Difusor de zig", "Zig diffuser"),
}
SUFFIX = {"derecha": ("derecha", "right"), "izquierda": ("izquierda", "left"),
          "hueco": ("con hueco", "socket end"), "macho": ("con macho", "plug end"),
          "A": ("A", "A"), "B": ("B", "B")}
SHAPES = {"line": "recta", "vline": "vertical", "arc": "arco", "circle": "círculo", "corner": "esquina", "rect": "marco",
          "zigzag": "zigzag", "chain": "compuesta", "path": "personalizada"}      # para el correo del presupuesto
NOTES = {
    "no_piece": ("Tira {n}: esta forma o medida no sale con las piezas de 15 cm; su estructura no está en la lista.",
                 "Strip {n}: this shape or size can't be made with the 15 cm pieces; its frame isn't on the list."),
    "no_time": ("Sin tiempo de impresión: {ids}. Hay que laminarlas (cloud/tools/slice_print_pieces.py).",
                "No print time for: {ids}. They need slicing (cloud/tools/slice_print_pieces.py)."),
}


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
    return [f"{name}_{_hand(deg)}"] * n if name else None


def _modules(strip: dict, row: dict) -> tuple[list[str], bool] | None:
    """(módulos en orden de una barra, si es cerrada). Las rectas, ``vertical``."""
    shape, n = row["shape"], round(_num(row.get("profile_cm"), 0) / CM)
    if shape in ("line", "vline"):
        return ["vertical"] * max(1, round(n / max(1, row.get("parts") or 1))), False
    if shape in ("arc", "circle"):
        deg = 360.0 if shape == "circle" else _num(strip.get("bend"), 180.0)
        mods = _curve(deg, row["requested_cm"])
        return (mods, shape == "circle") if mods else None
    if shape == "corner":
        deg, total = _num(strip.get("bend"), 90.0), n * CM
        if abs(abs(deg) - 90) > 0.5 or n < 1:
            return None
        before = min(n - 1, max(0, round((total * _num(strip.get("split"), 0.5) - CM / 2) / CM)))
        return ["vertical"] * before + ["esquina90_" + _hand(deg)] + ["vertical"] * (n - 1 - before), False
    if shape == "rect":
        return (["esquina90_derecha"] * 4 + ["vertical"] * (n - 4), True) if n >= 4 else None
    if shape == "zigzag":
        n, first = round(_num(row.get("modules"), 0)) or n, _num(strip.get("bend"), 1.0) < 0
        return [("zag", "zig")[(i + (not first)) % 2] for i in range(max(1, n))], False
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
                mods += ["esquina90_" + _hand(deg)] + ["vertical"] * (max(1, round(cm / CM)) - 1)
            else:
                mods += ["vertical"] * max(1, round(cm / CM))
        return (mods, False) if mods else None
    return None                             # figura dibujada en el simulador


def _sleeves(mods: list[str], closed: bool) -> list[str]:
    """El manguito que refuerza cada junta de una barra (decisión del usuario: uno en todas las uniones).

    Entre dos rectas, también las de las esquinas, ``manguito_union``. De curva a curva, el nombre dice dónde empieza y dónde acaba (``manguito_45der_a_90izq``). De recta a curva, A y
    B son uno el espejo del otro: A va a la entrada de una curva a la derecha y a la salida de una a la izquierda.
    Comprobado encajando los STL en cada junta."""
    out = []
    for a, b in zip(mods, mods[1:] + mods[:1] if closed else mods[1:]):
        bent = [m for m in (a, b) if m.startswith("curva")]
        if {a, b} == {"zig", "zag"}:
            out.append(f"manguito_{a}_a_{b}")
        elif len(bent) == 2:
            out.append("manguito_" + "_a_".join(m[5:].replace("_derecha", "der").replace("_izquierda", "izq") for m in bent))
        elif bent:
            name, hand = bent[0].split("_")
            out.append(f"manguito_{name}_" + ("A" if (hand == "derecha") == (bent[0] == b) else "B"))
        else:
            out.append("manguito_union")
    return out


def joints(strip: dict, row: dict) -> int:
    """Uniones entre módulos de una tira impresa, y por tanto manguitos: los que se cobran y los que se imprimen."""
    if not row.get("printed") or row["shape"] == "text":
        return 0
    mods, closed = _modules(strip, row) or (["?"] * max(1, round(_num(row.get("profile_cm"), 0) / CM)),
                                            row["shape"] in ("circle", "rect") or bool(strip.get("closed")))
    return max(1, row.get("parts") or 1) * (len(mods) - (not closed))


def _bar(mods: list[str], closed: bool) -> list[str]:
    """Todo lo que se imprime de una barra: módulos, difusores y manguitos (guía «Montar las barras LED»)."""
    out = list(mods)
    if not closed and out[-1] == "vertical":
        out[-1] = "vertical_final"          # sin macho en el extremo
    # Una recta empieza y acaba con un difusor corto: sus juntas no coinciden con las de los módulos
    tail = len(mods) if closed else next((i for i in range(len(mods), 0, -1) if mods[i - 1] != "vertical"), 0)
    for i, m in enumerate(mods[:tail]):
        if m == "vertical":
            out.append("difusor_solape_recto")
        elif m.startswith("esquina90"):
            out += [f"difusor_solape_{m}_hueco", f"difusor_solape_{m}_macho"]
        elif m in ("zig", "zag"):           # las dos mitades son la misma pieza, girada media vuelta
            out += ["difusor_zigzag_" + ("B" if m == "zig" else "A")] * 2
        else:
            out.append(f"difusor_solape_{m}")
    if tail < len(mods):
        out += ["difusor_solape_medio", *["difusor_solape_recto"] * (len(mods) - tail - 1), "difusor_solape_medio_final"]
    return out + _sleeves(mods, closed)


def strip_pieces(strip: dict, row: dict) -> tuple[list[str], bool]:
    """(piezas de una tira, si falta su estructura porque no hay pieza para esa forma)."""
    out: list[str] = []
    missing = False
    if row["shape"] == "text":
        for ch in row.get("text") or "":
            if ch != " ":
                name = CHAR_FILE.get(ch, ch)
                out += ["letra_" + name, "difusor_" + name]
        return out, False
    if row.get("printed"):
        found = _modules(strip, row)
        if found:
            out = _bar(*found) * max(1, row.get("parts") or 1)
            if row["shape"] == "vline":
                out.append("tapon_vertical")
        else:
            missing = True
    if row["shape"] == "vline":
        out.append("vertical_base_v2")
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
    if m := re.fullmatch(r"manguito_(\d\d)(der|izq)_a_(\d\d)(der|izq)", piece):
        side = {"der": ("derecha", "right"), "izq": ("izquierda", "left")}
        return ("Manguito de refuerzo, de curva de {}° {} a {}° {}", "Reinforcing sleeve, {}° {} curve to {}° {}")[i].format(
            m[1], side[m[2]][i], m[3], side[m[4]][i])
    if piece.startswith(("letra_", "difusor_")) and piece.count("_") == 1:
        kind, ch = piece.split("_")
        ch = next((c for c, n in CHAR_FILE.items() if n == ch), ch)
        return {"letra": ("Letra «{}»", "Letter “{}”"), "difusor": ("Difusor de «{}»", "Diffuser for “{}”")}[kind][i].format(ch)
    base, _, end = piece.rpartition("_")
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
    for p in sorted(count, key=lambda p: p.startswith("difusor")):      # la estructura y luego los difusores
        d, n = data["pieces"].get(p, {}), count[p]
        items.append({"id": p, "label": label(p, lang), "diffuser": p.startswith("difusor"), "strips": where[p], "qty": n,
                      "min": d.get("min"), "g": d.get("g"), "total_min": round(n * d.get("min", 0), 1),
                      "total_g": round(n * d.get("g", 0), 1)})
    unknown = [x["id"] for x in items if x["min"] is None]
    if unknown:
        notes.append(NOTES["no_time"][i].format(ids=", ".join(unknown)))
    return {**{k: data[k] for k in ("printer", "preset", "filament")}, "items": items, "notes": notes,
            "qty": sum(count.values()), "minutes": round(sum(x["total_min"] for x in items), 1),
            "grams": round(sum(x["total_g"] for x in items), 1),
            "diffuser_grams": round(sum(x["total_g"] for x in items if x["diffuser"]), 1)}
