"""Tienda de controladores Mixlight: cálculo del carrito a partir de un montaje de luces (sin web).

Decisiones del usuario (diciembre 2026): se venden controladores Mixlight a medida; el carrito sale
del Escenario (el JSON de ``lights.layout``); el cliente elige la **densidad** (LEDs por metro), el
**acabado** (LED sin cubrir, tira con difusor…) y la **fuente** (o «automática»). Todas las opciones
y los costes son **valores editables** en el panel de administrador (``/mixlight/admin/costes``):
aquí solo hay valores iniciales (:data:`DEFAULT_SETTINGS`). **El pago está desactivado** (se decide
más tarde: Paddle no vende hardware); se puede guardar el presupuesto.

Precio de venta de cada artículo: ``price`` fijo (PVP con IVA) o, si no lo tiene,
``coste × (1 + margen) × (1 + IVA)``, con el margen del artículo (``margin_pct``) o el general.

Cálculo (:func:`quote`):

- **Tira**: el largo de cada tira (``length_cm``; sin él, ``leds × 5 cm`` como en ``layout.py``) se
  redondea hacia arriba al **corte mínimo** del tipo de tira (``leds_per_cut`` LEDs); los **puntos
  de luz** son LEDs / ``leds_per_pixel`` (WS2811 de 12 V: 1 chip cada 3 LEDs).
- **Acabado**: perfil recto o flexible por metro (las formas curvas —arco, círculo— usan el
  flexible), piezas de esquina por forma (esquina 1, rectángulo 4), tapas por tira y clips por metro.
- **Placas**: una por cada ``controllers[]`` (al menos una) y, si una placa lleva más tiras de las
  que admite (``board.max_strips``, nunca más de :data:`MAX_STRIPS` del firmware), las que hagan falta.
- **Cables y conectores** por tira, **preparación** por tira y **gastos fijos** por pedido (envío).
- **Fuente**: vatios por metro × metros + vatios por placa, × (1 + margen de potencia) → la fuente
  más pequeña del catálogo con la misma tensión que la tira que lo cubra (aviso si ninguna basta).
"""

from __future__ import annotations

import copy
import math
from typing import Any

# Límites del firmware (los mismos que src/rkbx_lights/layout.py; el servidor no importa el
# complemento de luces: un test comprueba que coinciden).
MAX_STRIPS = 8            # tiras por placa
MAX_BOARDS = 4
MAX_TOTAL_STRIPS = 32
MAX_LEDS = 1000           # puntos de luz por tira
CM_PER_LED = 5.0          # largo por defecto de un punto de luz (layout.CM_PER_LED)
SHAPES = ("line", "vline", "arc", "circle", "corner", "rect")
UNITS = ("ud", "m", "pedido")

# ------------------------------------------------------------------ valores iniciales (editables)
DEFAULT_SETTINGS: dict[str, Any] = {
    "currency": "EUR",
    "vat_pct": 21.0,                 # IVA de España (los precios se muestran con IVA incluido)
    "default_margin_pct": 60.0,
    "power": {"margin_pct": 25.0, "board_watts": 1.0},
    "board": {"part": "board", "max_strips": 4},       # la PCB de Mixlight tiene 4 salidas
    "cables": {"connector_part": "connector", "connectors_per_strip": 1,
               "cable_part": "cable", "cable_m_per_strip": 2.0,
               # partes separadas por cable (`gap_cm` de la tira): conectores en cada unión
               "connectors_per_joint": 2},
    "labour": {"part": "labour_strip", "per_strip": 1},
    "order_parts": ["shipping"],
    "strip_types": [
        {"id": "ws2811-12v-30", "label": "WS2811 12 V · 30 LED/m", "label_en": "WS2811 12 V · 30 LEDs/m",
         "leds_per_m": 30, "leds_per_pixel": 3, "leds_per_cut": 3, "volts": 12, "watts_per_m": 7.2,
         "cost_per_m": 2.6, "margin_pct": None, "price_per_m": None, "default": False},
        {"id": "ws2811-12v-60", "label": "WS2811 12 V · 60 LED/m", "label_en": "WS2811 12 V · 60 LEDs/m",
         "leds_per_m": 60, "leds_per_pixel": 3, "leds_per_cut": 3, "volts": 12, "watts_per_m": 14.4,
         "cost_per_m": 4.2, "margin_pct": None, "price_per_m": None, "default": True},
        {"id": "ws2811-12v-120", "label": "WS2811 12 V · 120 LED/m", "label_en": "WS2811 12 V · 120 LEDs/m",
         "leds_per_m": 120, "leds_per_pixel": 3, "leds_per_cut": 3, "volts": 12, "watts_per_m": 24.0,
         "cost_per_m": 7.9, "margin_pct": None, "price_per_m": None, "default": False},
    ],
    "finishes": [
        {"id": "bare", "label": "LED sin cubrir", "label_en": "Bare LEDs",
         "straight_part": None, "curved_part": None, "corner_part": None,
         "end_caps_per_strip": 0, "clips_per_m": 0},
        {"id": "diffuser", "label": "Tira con difusor (perfil de aluminio opal)",
         "label_en": "Strip with diffuser (opal aluminium profile)",
         "straight_part": "profile", "curved_part": "profile_flex", "corner_part": "corner",
         "end_caps_per_strip": 2, "clips_per_m": 2},
        {"id": "neon", "label": "Neón flexible de silicona", "label_en": "Flexible silicone neon",
         "straight_part": "neon", "curved_part": "neon", "corner_part": None,
         "end_caps_per_strip": 2, "clips_per_m": 3},
    ],
    # Formas de tira: «curved» usa la pieza curva del acabado; «corners» = piezas de esquina
    "shapes": {
        "line": {"curved": False, "corners": 0}, "vline": {"curved": False, "corners": 0},
        "arc": {"curved": True, "corners": 0}, "circle": {"curved": True, "corners": 0},
        "corner": {"curved": False, "corners": 1}, "rect": {"curved": False, "corners": 4},
    },
    # Artículos: coste unitario (ud, m o pedido) y, opcional, margen propio o PVP fijo (con IVA)
    "parts": {
        "board": {"label": "Controlador Mixlight (ESP32, 4 salidas, fusible)",
                  "label_en": "Mixlight controller (ESP32, 4 outputs, fuse)",
                  "unit": "ud", "cost": 16.5, "margin_pct": None, "price": 49.0},
        "profile": {"label": "Perfil de aluminio con difusor opal", "label_en": "Aluminium profile with opal diffuser",
                    "unit": "m", "cost": 3.2, "margin_pct": None, "price": None},
        "profile_flex": {"label": "Perfil flexible con difusor (formas curvas)",
                         "label_en": "Flexible diffuser profile (curved shapes)",
                         "unit": "m", "cost": 4.8, "margin_pct": None, "price": None},
        "corner": {"label": "Pieza de esquina del perfil", "label_en": "Profile corner piece",
                   "unit": "ud", "cost": 1.4, "margin_pct": None, "price": None},
        "neon": {"label": "Funda de neón de silicona", "label_en": "Silicone neon sleeve",
                 "unit": "m", "cost": 3.9, "margin_pct": None, "price": None},
        "end_cap": {"label": "Tapa de extremo", "label_en": "End cap",
                    "unit": "ud", "cost": 0.25, "margin_pct": None, "price": None},
        "clip": {"label": "Clip de montaje", "label_en": "Mounting clip",
                 "unit": "ud", "cost": 0.12, "margin_pct": None, "price": None},
        "connector": {"label": "Conector JST-SM de 3 pines (pareja)", "label_en": "3-pin JST-SM connector (pair)",
                      "unit": "ud", "cost": 0.45, "margin_pct": None, "price": None},
        "cable": {"label": "Cable de 3 hilos (12 V · datos · GND)", "label_en": "3-core cable (12 V · data · GND)",
                  "unit": "m", "cost": 0.6, "margin_pct": None, "price": None},
        "labour_strip": {"label": "Preparación de la tira (corte, soldadura y prueba)",
                         "label_en": "Strip preparation (cutting, soldering and testing)",
                         "unit": "ud", "cost": 4.0, "margin_pct": None, "price": None},
        "shipping": {"label": "Envío", "label_en": "Shipping",
                     "unit": "pedido", "cost": 5.5, "margin_pct": None, "price": 6.9},
    },
    "psus": [
        {"id": "psu-12v-36", "label": "Fuente 12 V · 36 W (3 A)", "label_en": "12 V power supply · 36 W (3 A)",
         "volts": 12, "watts": 36, "cost": 8.0, "margin_pct": None, "price": None},
        {"id": "psu-12v-60", "label": "Fuente de sobremesa 12 V · 60 W (5 A)",
         "label_en": "12 V desktop power supply · 60 W (5 A)",
         "volts": 12, "watts": 60, "cost": 16.0, "margin_pct": None, "price": None},
        {"id": "psu-12v-100", "label": "Fuente 12 V · 100 W (8,5 A)", "label_en": "12 V power supply · 100 W (8.5 A)",
         "volts": 12, "watts": 100, "cost": 19.0, "margin_pct": None, "price": None},
        {"id": "psu-12v-150", "label": "Fuente 12 V · 150 W (12,5 A)", "label_en": "12 V power supply · 150 W (12.5 A)",
         "volts": 12, "watts": 150, "cost": 24.0, "margin_pct": None, "price": None},
        {"id": "psu-12v-240", "label": "Fuente 12 V · 240 W (20 A)", "label_en": "12 V power supply · 240 W (20 A)",
         "volts": 12, "watts": 240, "cost": 34.0, "margin_pct": None, "price": None},
        {"id": "psu-12v-360", "label": "Fuente 12 V · 360 W (30 A)", "label_en": "12 V power supply · 360 W (30 A)",
         "volts": 12, "watts": 360, "cost": 42.0, "margin_pct": None, "price": None},
    ],
    # Piezas impresas en 3D (los módulos de `rkbx_lights/stl.py`): coste = gramos × €/kg del filamento.
    # Gramos estimados con `cloud/tools/estimate_print_grams.py` (15 % de relleno) y precios por kilo
    # orientativos: el administrador los corrige; si deja uno vacío vuelve la estimación. Es un coste
    # interno (`printing_cost`): no cambia lo que paga el cliente.
    "filaments": [
        {"id": "body", "label": "Filamento de las piezas", "label_en": "Filament for the parts", "cost_per_kg": 20.0},
        {"id": "diffuser", "label": "Filamento transparente (difusores)",
         "label_en": "Clear filament (diffusers)", "cost_per_kg": 22.0},
    ],
    "printed_parts": [
        {"id": "recta", "label": "Recta de 15 cm", "label_en": "Straight, 15 cm",
         "filament": "body", "grams": 23.7},
        {"id": "recta_final", "label": "Recta de 15 cm, final", "label_en": "Straight, 15 cm, end piece",
         "filament": "body", "grams": 22.4},
        {"id": "recta_difusor", "label": "Difusor de la recta", "label_en": "Straight diffuser",
         "filament": "diffuser", "grams": 7.1},
        {"id": "curva45", "label": "Curva de 45°", "label_en": "45° curve",
         "filament": "body", "grams": 23.6},
        {"id": "curva45_final", "label": "Curva de 45°, final", "label_en": "45° curve, end piece",
         "filament": "body", "grams": 22.2},
        {"id": "curva45_difusor", "label": "Difusor de la curva de 45°", "label_en": "45° curve diffuser",
         "filament": "diffuser", "grams": 7.5},
        {"id": "curva22", "label": "Curva de 22,5°", "label_en": "22.5° curve",
         "filament": "body", "grams": 23.7},
        {"id": "curva22_final", "label": "Curva de 22,5°, final", "label_en": "22.5° curve, end piece",
         "filament": "body", "grams": 22.2},
        {"id": "curva22_difusor", "label": "Difusor de la curva de 22,5°", "label_en": "22.5° curve diffuser",
         "filament": "diffuser", "grams": 7.4},
        {"id": "esquina90", "label": "Esquina de 90°", "label_en": "90° corner",
         "filament": "body", "grams": 24.3},
        {"id": "esquina90_final", "label": "Esquina de 90°, final", "label_en": "90° corner, end piece",
         "filament": "body", "grams": 22.8},
        {"id": "esquina90_difusor_a", "label": "Difusor de la esquina (1 de 2)", "label_en": "Corner diffuser (1 of 2)",
         "filament": "diffuser", "grams": 3.5},
        {"id": "esquina90_difusor_b", "label": "Difusor de la esquina (2 de 2)", "label_en": "Corner diffuser (2 of 2)",
         "filament": "diffuser", "grams": 3.5},
        {"id": "vertical", "label": "Columna de 15 cm", "label_en": "Column, 15 cm",
         "filament": "body", "grams": 25.2},
        {"id": "vertical_final", "label": "Columna de 15 cm, final", "label_en": "Column, 15 cm, end piece",
         "filament": "body", "grams": 24.8},
        {"id": "vertical_difusor", "label": "Difusor de la columna", "label_en": "Column diffuser",
         "filament": "diffuser", "grams": 4.2},
        {"id": "vertical_base", "label": "Base cónica de la columna", "label_en": "Conical column base",
         "filament": "body", "grams": 60.0},
    ],
}

# Montaje de ejemplo: el del usuario (3 tiras rectas de 70 cm, 14 puntos de luz, 3 partes) + un arco
EXAMPLE_LAYOUT: dict[str, Any] = {
    "strips": [
        {"leds": 14, "segments": 3, "pin": 32, "x": 0.3, "y": 0.25, "angle": 0, "length_cm": 70},
        {"leds": 14, "segments": 3, "pin": 33, "x": 0.7, "y": 0.25, "angle": 0, "length_cm": 70},
        {"leds": 14, "segments": 3, "pin": 27, "x": 0.5, "y": 0.5, "angle": 0, "length_cm": 70},
        {"leds": 14, "segments": 3, "pin": 14, "x": 0.5, "y": 0.75, "angle": 0, "length_cm": 70,
         "shape": "arc", "bend": 180},
    ],
    "stage": {"width_m": 4.0, "depth_m": 3.0},
    "controllers": [{"name": "Placa 1", "address": []}],
}


class ShopError(ValueError):
    """Elección o ajuste no válido. ``message`` en español con ``{parámetros}`` (se traduce fuera)."""

    def __init__(self, message: str, **params):
        self.template, self.params = message, params
        super().__init__(message.format(**params) if params else message)


class SettingsError(ValueError):
    """Ajustes no válidos: lista de (plantilla, parámetros)."""

    def __init__(self, problems: list[tuple[str, dict]]):
        self.problems = problems
        super().__init__("; ".join(m.format(**p) for m, p in problems))


# ------------------------------------------------------------------ validación de los ajustes
def _num(v, default=None):
    if v is None or v == "":
        return default
    if isinstance(v, bool):
        raise ValueError
    f = float(v)
    if not math.isfinite(f):
        raise ValueError
    return f


def validate_settings(data: Any) -> dict:
    """Ajustes limpios (números como float, campos que faltan con su valor inicial) o
    :class:`SettingsError` con todos los problemas."""
    problems: list[tuple[str, dict]] = []

    def bad(msg, **p):
        problems.append((msg, p))

    if not isinstance(data, dict):
        raise SettingsError([("Los ajustes deben ser un objeto JSON", {})])
    out = copy.deepcopy(DEFAULT_SETTINGS)
    for k, v in data.items():
        if k in out:
            out[k] = copy.deepcopy(v)

    def number(where: str, value, lo=0.0, hi=1e7, optional=False):
        try:
            f = _num(value)
        except (TypeError, ValueError):
            f = "bad"
        if f is None and optional:
            return None
        if f is None or f == "bad" or not lo <= f <= hi:
            bad("Valor no válido en {field}", field=where)
            return lo
        return f

    out["currency"] = str(out.get("currency") or "EUR")[:3].upper()
    out["vat_pct"] = number("vat_pct", out.get("vat_pct"), 0, 100)
    out["default_margin_pct"] = number("default_margin_pct", out.get("default_margin_pct"), -100, 1000)
    pw = out.get("power") if isinstance(out.get("power"), dict) else {}
    out["power"] = {"margin_pct": number("power.margin_pct", pw.get("margin_pct"), 0, 500),
                    "board_watts": number("power.board_watts", pw.get("board_watts"), 0, 100)}

    parts = out.get("parts") if isinstance(out.get("parts"), dict) else {}
    clean_parts = {}
    for key, p in parts.items():
        if not isinstance(p, dict) or not str(key).strip():
            bad("Artículo no válido: {id}", id=str(key))
            continue
        unit = p.get("unit") if p.get("unit") in UNITS else "ud"
        clean_parts[str(key)] = {
            "label": str(p.get("label") or key), "label_en": str(p.get("label_en") or p.get("label") or key),
            "unit": unit, "cost": number(f"parts.{key}.cost", p.get("cost")),
            "margin_pct": number(f"parts.{key}.margin_pct", p.get("margin_pct"), -100, 1000, optional=True),
            "price": number(f"parts.{key}.price", p.get("price"), 0, 1e7, optional=True)}
    out["parts"] = clean_parts

    def part_ref(where: str, key, optional=True):
        if key in (None, ""):
            if not optional:
                bad("Falta el artículo en {field}", field=where)
            return None
        if str(key) not in clean_parts:
            bad("El artículo {id} no existe ({field})", id=str(key), field=where)
            return None
        return str(key)

    def items(name: str, fields: dict) -> list[dict]:
        rows = out.get(name)
        if not isinstance(rows, list) or not rows:
            bad("Hace falta al menos un elemento en {field}", field=name)
            return []
        seen, res = set(), []
        for i, r in enumerate(rows):
            if not isinstance(r, dict):
                bad("Elemento no válido en {field}", field=f"{name}[{i}]")
                continue
            rid = str(r.get("id") or "").strip()
            if not rid or rid in seen:
                bad("Identificador vacío o repetido en {field}", field=f"{name}[{i}]")
                continue
            seen.add(rid)
            c = {"id": rid, "label": str(r.get("label") or rid),
                 "label_en": str(r.get("label_en") or r.get("label") or rid)}
            for f, spec in fields.items():
                c[f] = spec(f"{name}.{rid}.{f}", r.get(f))
            res.append(c)
        return res

    def n(lo=0.0, hi=1e7, optional=False):
        return lambda where, v: number(where, v, lo, hi, optional)

    out["strip_types"] = items("strip_types", {
        "leds_per_m": n(1, 1000), "leds_per_pixel": n(1, 12), "leds_per_cut": n(1, 120), "volts": n(1, 48),
        "watts_per_m": n(0, 500), "cost_per_m": n(), "margin_pct": n(-100, 1000, True),
        "price_per_m": n(0, 1e7, True), "default": lambda _w, v: bool(v)})
    for st in out["strip_types"]:
        for f in ("leds_per_m", "leds_per_pixel", "leds_per_cut"):
            st[f] = int(round(st[f]))
        if st["leds_per_cut"] % st["leds_per_pixel"]:
            bad("El corte mínimo debe ser múltiplo de los LEDs por punto de luz ({field})",
                field=f"strip_types.{st['id']}")
    out["finishes"] = items("finishes", {
        "straight_part": part_ref, "curved_part": part_ref, "corner_part": part_ref,
        "end_caps_per_strip": n(0, 20), "clips_per_m": n(0, 50)})
    for fin in out["finishes"]:
        if fin["end_caps_per_strip"] and "end_cap" not in clean_parts:
            bad("El artículo {id} no existe ({field})", id="end_cap", field=f"finishes.{fin['id']}")
        if fin["clips_per_m"] and "clip" not in clean_parts:
            bad("El artículo {id} no existe ({field})", id="clip", field=f"finishes.{fin['id']}")
    out["psus"] = items("psus", {"volts": n(1, 48), "watts": n(1, 5000), "cost": n(),
                                 "margin_pct": n(-100, 1000, True), "price": n(0, 1e7, True)})

    out["filaments"] = items("filaments", {"cost_per_kg": n(optional=True)})
    filament_ids = {f["id"] for f in out["filaments"]}

    def filament_ref(where: str, key):
        if key in (None, ""):
            return None
        if str(key) not in filament_ids:
            bad("El filamento {id} no existe ({field})", id=str(key), field=where)
            return None
        return str(key)

    out["printed_parts"] = items("printed_parts", {"filament": filament_ref, "grams": n(0, 1e5, True)})

    for name, f in (("filaments", "cost_per_kg"), ("printed_parts", "grams")):   # vacío = la estimación
        estimate = {r["id"]: r[f] for r in DEFAULT_SETTINGS[name]}
        for r in out[name]:
            if r[f] is None:
                r[f] = estimate.get(r["id"])

    shapes = out.get("shapes") if isinstance(out.get("shapes"), dict) else {}
    out["shapes"] = {}
    for sh in SHAPES:
        r = shapes.get(sh) if isinstance(shapes.get(sh), dict) else DEFAULT_SETTINGS["shapes"][sh]
        out["shapes"][sh] = {"curved": bool(r.get("curved")),
                             "corners": int(number(f"shapes.{sh}.corners", r.get("corners", 0), 0, 20))}

    b = out.get("board") if isinstance(out.get("board"), dict) else {}
    out["board"] = {"part": part_ref("board.part", b.get("part"), optional=False),
                    "max_strips": int(number("board.max_strips", b.get("max_strips"), 1, MAX_STRIPS))}
    c = out.get("cables") if isinstance(out.get("cables"), dict) else {}
    out["cables"] = {"connector_part": part_ref("cables.connector_part", c.get("connector_part")),
                     "connectors_per_strip": number("cables.connectors_per_strip", c.get("connectors_per_strip"), 0, 20),
                     "cable_part": part_ref("cables.cable_part", c.get("cable_part")),
                     "cable_m_per_strip": number("cables.cable_m_per_strip", c.get("cable_m_per_strip"), 0, 100),
                     "connectors_per_joint": number("cables.connectors_per_joint",
                                                    c.get("connectors_per_joint", 2), 0, 20)}
    lb = out.get("labour") if isinstance(out.get("labour"), dict) else {}
    out["labour"] = {"part": part_ref("labour.part", lb.get("part")),
                     "per_strip": number("labour.per_strip", lb.get("per_strip"), 0, 20)}
    op = out.get("order_parts") if isinstance(out.get("order_parts"), list) else []
    out["order_parts"] = [k for k in (part_ref("order_parts", x) for x in op) if k]
    if problems:
        raise SettingsError(problems)
    return out


# ------------------------------------------------------------------ precios
def _label(item: dict, lang: str) -> str:
    return item.get("label_en") or item.get("label") if lang == "en" else item.get("label")


def unit_prices(cost: float, margin_pct: float | None, price: float | None, settings: dict) -> tuple[float, float]:
    """(neto sin IVA, PVP con IVA) de una unidad."""
    vat = 1 + settings["vat_pct"] / 100
    if price is not None:
        return price / vat, price
    m = settings["default_margin_pct"] if margin_pct is None else margin_pct
    net = cost * (1 + m / 100)
    return net, net * vat


def _r2(v: float) -> float:
    return round(v + 1e-9, 2)


class _Cart:
    def __init__(self, settings: dict, lang: str):
        self.s, self.lang, self.lines = settings, lang, {}

    def add(self, key: str, label: str, unit: str, qty: float, cost: float, margin_pct=None, price=None,
            kind: str = "part"):
        if qty <= 0:
            return
        line = self.lines.get(key)
        if line is None:
            net, gross = unit_prices(cost, margin_pct, price, self.s)
            line = self.lines[key] = {"key": key, "kind": kind, "label": label, "unit": unit, "qty": 0.0,
                                      "unit_cost": cost, "unit_net": net, "unit_price": _r2(gross)}
        line["qty"] += qty

    def add_part(self, part_key: str | None, qty: float, kind: str = "part"):
        if not part_key:
            return
        p = self.s["parts"][part_key]
        self.add("part:" + part_key, _label(p, self.lang), p["unit"], qty, p["cost"], p["margin_pct"], p["price"], kind)

    def result(self) -> list[dict]:
        out = []
        for line in self.lines.values():
            qty = round(line["qty"], 3)
            total = _r2(line["unit_price"] * qty)
            vat = self.s["vat_pct"] / 100
            net = total / (1 + vat)
            cost = line["unit_cost"] * qty
            out.append({"key": line["key"], "kind": line["kind"], "label": line["label"], "unit": line["unit"],
                        "qty": qty, "unit_price": line["unit_price"], "total": total,
                        "unit_cost": _r2(line["unit_cost"]), "cost_total": _r2(cost), "net_total": _r2(net),
                        "vat_total": _r2(total - net), "margin_total": _r2(net - cost),
                        "margin_pct": round((net - cost) / cost * 100, 1) if cost > 0 else None})
        return out


# ------------------------------------------------------------------ montaje
def _strips(layout: Any) -> tuple[list[dict], int]:
    if not isinstance(layout, dict) or not isinstance(layout.get("strips"), list):
        raise ShopError("El montaje no es válido: falta la lista de tiras")
    raw = [s for s in layout["strips"] if isinstance(s, dict)]
    if not raw:
        raise ShopError("El montaje no tiene tiras")
    return raw[:MAX_TOTAL_STRIPS], len(raw)


def _float(v, default):
    try:
        f = float(v)
        return f if math.isfinite(f) else default
    except (TypeError, ValueError):
        return default


def pick(settings: dict, choices: dict | None) -> tuple[dict, dict, str]:
    """(tipo de tira, acabado, fuente) elegidos: ``"auto"``, ``"none"`` o el id de una fuente."""
    choices = choices if isinstance(choices, dict) else {}
    types = settings["strip_types"]
    want = choices.get("strip_type")
    if want:
        st = next((t for t in types if t["id"] == want), None)
        if st is None:
            raise ShopError("Opción no válida: {value}", value=str(want)[:60])
    else:
        st = next((t for t in types if t.get("default")), types[0])
    want = choices.get("finish")
    fin = next((f for f in settings["finishes"] if f["id"] == want), None) if want else settings["finishes"][0]
    if fin is None:
        raise ShopError("Opción no válida: {value}", value=str(want)[:60])
    psu = str(choices.get("psu") or "auto")
    if psu not in ("auto", "none") and not any(p["id"] == psu for p in settings["psus"]):
        raise ShopError("Opción no válida: {value}", value=psu[:60])
    return st, fin, psu


# ------------------------------------------------------------------ impresión 3D (coste interno)
MODULE_CM = 15.0              # los módulos genéricos de `lights stl` (stl.MODULE_MM)
CUSTOM_PIECE_CM = 18.5        # trozo más largo a medida que cabe en una cama de 22 cm
MAX_POINTS = 500


def path_points(strip: dict) -> list[tuple[float, float]]:
    """Vértices (m) de una figura dibujada (`shape: "path"`); cerrada = el último repite el primero."""
    raw = strip.get("points")
    pts: list[tuple[float, float]] = []
    for p in (raw if isinstance(raw, list) else [])[:MAX_POINTS]:
        if not isinstance(p, (list, tuple)) or len(p) != 2:
            continue
        x, y = _float(p[0], math.nan), _float(p[1], math.nan)
        if math.isnan(x) or math.isnan(y) or max(abs(x), abs(y)) > 1000:
            continue
        if not pts or math.dist(pts[-1], (x, y)) > 1e-6:
            pts.append((x, y))
    if strip.get("closed") and len(pts) > 2 and math.dist(pts[0], pts[-1]) > 1e-6:
        pts.append(pts[0])
    if len(pts) < 2:
        raise ShopError("La figura dibujada necesita al menos dos puntos")
    return pts


def _module_count(cm: float) -> int:
    return max(0, math.ceil(cm / MODULE_CM - 0.02))


def print_modules(shape: str, cm: float, strip: dict) -> dict[str, int] | None:
    """Módulos genéricos que forman la figura, o ``None`` si no se puede hacer con ellos."""
    names: list[str] = []
    closed, groups = shape in ("circle", "rect"), 1
    if shape == "vline":
        n = max(1, _module_count(cm))
        out = {"vertical": n - 1, "vertical_final": 1, "vertical_difusor": n, "vertical_base": 1}
        return {k: v for k, v in out.items() if v}
    if shape == "line":
        if _float(strip.get("gap_cm"), 0.0) > 0:                  # partes sueltas, unidas por cable
            groups = max(1, int(_float(strip.get("segments"), 1)))
        names = ["recta"] * max(1, _module_count(cm / groups))
    elif shape in ("arc", "circle"):
        bend = 360.0 if closed else min(360.0, abs(_float(strip.get("bend"), 180.0)))
        n, units = max(1, round(cm / MODULE_CM)), round(bend / 22.5)
        if units > 2 * n:                                         # más cerrada que la curva de 45°
            return None
        turns = [units * (i + 1) // n - units * i // n for i in range(n)]     # repartidas por igual
        names = [("recta", "curva22", "curva45")[t] for t in turns]
    elif shape == "corner":
        if abs(abs(_float(strip.get("bend"), 90.0)) - 90.0) > 5:
            return None
        sp = min(0.95, max(0.05, _float(strip.get("split"), 0.5)))
        legs = (sp * cm, (1 - sp) * cm)
        if min(legs) < MODULE_CM / 2 - 0.5:
            return None
        a, b = (_module_count(leg - MODULE_CM / 2) for leg in legs)
        names = ["recta"] * a + ["esquina90"] + ["recta"] * b
    elif shape == "rect":
        k = min(10.0, max(0.1, _float(strip.get("ratio"), 2.0)))
        sides = (cm * k / (2 * (k + 1)), cm / (2 * (k + 1)))
        if min(sides) < MODULE_CM - 0.5:
            return None
        names = ["esquina90"] * 4 + ["recta"] * (2 * sum(_module_count(x - MODULE_CM) for x in sides))
    else:
        return None
    out: dict[str, int] = {}
    for i, name in enumerate(names):
        body = name if closed or i < len(names) - 1 else name + "_final"      # el último, sin clip
        diffusers = ["esquina90_difusor_a", "esquina90_difusor_b"] if name == "esquina90" else [name + "_difusor"]
        for key in [body, *diffusers]:
            out[key] = out.get(key, 0) + groups
    return out


def printing_cost(strips: list[dict], settings: dict, lang: str = "es") -> dict:
    """Coste de filamento de los soportes de cada figura. Las formas normales suman módulos de 15 cm;
    las dibujadas (y las que no salen con módulos) se calculan a medida, tramo a tramo."""
    parts = {p["id"]: p for p in settings["printed_parts"]}
    per_kg = {f["id"]: f["cost_per_kg"] for f in settings["filaments"]}
    missing: set[str] = set()
    used: dict[str, int] = {}

    def piece(key: str) -> tuple[float, float]:
        """(gramos, coste) de una pieza; 0 y apuntada en ``missing`` si faltan datos."""
        p = parts.get(key)
        price = per_kg.get(p["filament"]) if p else None
        if p is None or p["grams"] is None or price is None:
            missing.add(key)
            return 0.0, 0.0
        return p["grams"], p["grams"] / 1000 * price

    def label(key: str) -> str:
        return _label(parts[key], lang) if key in parts else key

    rows, custom_pieces = [], 0
    for s in strips:
        shape, cm = s["shape"], s["cm"]
        mods = None if shape == "path" else print_modules(shape, cm, s["raw"])
        row: dict[str, Any] = {"index": s["index"], "shape": shape, "length_cm": round(cm, 1),
                               "method": "modules" if mods else "custom", "pieces": [], "segments": []}
        g = c = 0.0
        if mods:
            for key, n in mods.items():
                pg, pc = piece(key)
                used[key] = used.get(key, 0) + n
                row["pieces"].append({"id": key, "label": label(key), "qty": n,
                                      "grams": round(pg * n, 1), "cost": _r2(pc * n)})
                g, c = g + pg * n, c + pc * n
        else:
            # Por centímetro: la recta sin clip y su difusor; cada unión añade lo que pesa el clip
            (fg, fc), (wg, wc), (dg, dc) = piece("recta_final"), piece("recta"), piece("recta_difusor")
            if shape == "path":
                pts = path_points(s["raw"])
                lens = [math.dist(a, b) * 100 for a, b in zip(pts, pts[1:])]
                closed = len(pts) > 3 and math.dist(pts[0], pts[-1]) < 1e-6
            else:
                lens, closed = [cm], shape in ("circle", "rect")
            for i, length in enumerate(lens):
                n = max(1, math.ceil(length / CUSTOM_PIECE_CM - 1e-6))
                clips = n if closed or i < len(lens) - 1 else n - 1
                sg = (fg + dg) / MODULE_CM * length + max(0.0, wg - fg) * clips
                sc = (fc + dc) / MODULE_CM * length + max(0.0, wc - fc) * clips
                row["segments"].append({"length_cm": round(length, 1), "pieces": n,
                                        "grams": round(sg, 1), "cost": _r2(sc)})
                custom_pieces += n
                g, c = g + sg, c + sc
        row["grams"], row["cost"] = round(g, 1), _r2(c)
        rows.append(row)
    return {"strips": rows, "custom_pieces": custom_pieces,
            "pieces": [{"id": k, "label": label(k), "qty": n} for k, n in used.items()],
            "grams": round(sum(r["grams"] for r in rows), 1), "cost": _r2(sum(r["cost"] for r in rows)),
            "missing": sorted(missing)}


def quote(layout: Any, choices: dict | None, settings: dict, lang: str = "es") -> dict:
    """Carrito de un montaje: líneas (con coste, neto, IVA y margen), resumen por tira, placas,
    potencia, totales y avisos (``{"code", "message", "params"}``, mensaje en español)."""
    st, fin, psu_choice = pick(settings, choices)
    raw, total_raw = _strips(layout)
    warnings: list[dict] = []

    def warn(code, message, **params):
        warnings.append({"code": code, "message": message, "params": params})

    if total_raw > MAX_TOTAL_STRIPS:
        warn("too_many_strips", "Mixlight admite como mucho {max} tiras: se cuentan las {max} primeras",
             max=MAX_TOTAL_STRIPS)
    ctrls = layout.get("controllers") if isinstance(layout.get("controllers"), list) else []
    n_ctrl = max(1, len(ctrls))
    cart = _Cart(settings, lang)
    per_m, ppx, cut = st["leds_per_m"], st["leds_per_pixel"], st["leds_per_cut"]
    cut_m = cut / per_m
    to_print: list[dict] = []
    strips_out, total_m, curved_m, straight_m, corners = [], 0.0, 0.0, 0.0, 0
    per_board: dict[int, int] = {}
    for i, s in enumerate(raw):
        shape = str(s.get("shape") or "line")
        shape = shape if shape in settings["shapes"] or shape == "path" else "line"
        leds_layout = max(1, int(_float(s.get("leds", s.get("pixels", 14)), 14)))
        want_cm = _float(s.get("length_cm"), 0.0)
        if want_cm <= 0:
            want_cm = leds_layout * CM_PER_LED
        if shape == "path":                  # figura dibujada: manda el dibujo
            pts = path_points(s)
            want_cm = sum(math.dist(a, b) for a, b in zip(pts, pts[1:])) * 100
            rule = {"curved": False, "corners": len(pts) - 2}
        else:
            rule = settings["shapes"][shape]
        to_print.append({"index": i + 1, "shape": shape, "cm": want_cm, "raw": s})
        want_m = want_cm / 100
        n_cuts = max(1, math.ceil(want_m / cut_m - 1e-6))
        leds = n_cuts * cut
        pixels = leds // ppx
        real_m = leds / per_m
        ctrl = int(_float(s.get("controller"), 0))
        ctrl = ctrl if 0 <= ctrl < n_ctrl else 0
        per_board[ctrl] = per_board.get(ctrl, 0) + 1
        total_m += real_m
        if rule["curved"]:
            curved_m += real_m
        else:
            straight_m += real_m
        corners += rule["corners"]
        segments = max(1, int(_float(s.get("segments"), 1)))
        strips_out.append({"index": i + 1, "shape": shape, "requested_cm": round(want_cm, 1),
                           "length_cm": round(real_m * 100, 1), "leds": leds, "pixels": pixels,
                           "layout_pixels": leds_layout, "segments": segments, "controller": ctrl + 1})
        if pixels > MAX_LEDS:
            warn("too_many_pixels", "La tira {n} tendría {pixels} puntos de luz: como mucho {max} por tira",
                 n=i + 1, pixels=pixels, max=MAX_LEDS)
        if segments > pixels:
            warn("segments", "La tira {n} tiene más partes ({segments}) que puntos de luz ({pixels})",
                 n=i + 1, segments=segments, pixels=pixels)
        if pixels != leds_layout and (s.get("leds") is not None or s.get("pixels") is not None):
            warn("pixels_differ", "Tira {n}: con esta densidad tendrá {pixels} puntos de luz (en tu montaje, {layout}). "
                 "Cámbialo en «Mis tiras» al recibirla.", n=i + 1, pixels=pixels, layout=leds_layout)

    # tira (precio por metro: el del tipo o coste × margen)
    cart.add("strip:" + st["id"], _label(st, lang), "m", total_m, st["cost_per_m"], st["margin_pct"],
             st["price_per_m"], kind="strip")
    # acabado
    curved_part = fin["curved_part"] or fin["straight_part"]
    cart.add_part(fin["straight_part"], straight_m, "finish")
    cart.add_part(curved_part, curved_m, "finish")
    if fin["corner_part"]:
        cart.add_part(fin["corner_part"], corners, "finish")
    if fin["end_caps_per_strip"]:
        cart.add_part("end_cap", fin["end_caps_per_strip"] * len(raw), "finish")
    if fin["clips_per_m"]:
        cart.add_part("clip", math.ceil(fin["clips_per_m"] * total_m - 1e-6), "finish")

    # placas: una por controlador (al menos) y las que hagan falta por número de tiras
    max_strips = min(MAX_STRIPS, settings["board"]["max_strips"])
    boards = 0
    for c in range(n_ctrl):
        k = per_board.get(c, 0)
        need = max(1, math.ceil(k / max_strips))
        if k > max_strips:
            warn("board_split", "La placa {n} lleva {k} tiras y cada controlador admite {max}: se añaden {extra} más",
                 n=c + 1, k=k, max=max_strips, extra=need - 1)
        if k == 0 and ctrls:
            warn("empty_board", "La placa {n} no tiene tiras", n=c + 1)
        boards += need
    if boards > MAX_BOARDS:
        warn("too_many_boards", "Hacen falta {boards} placas y Mixlight usa como mucho {max} a la vez",
             boards=boards, max=MAX_BOARDS)
    cart.add_part(settings["board"]["part"], boards, "board")

    cb = settings["cables"]
    # Cable entre partes (gap_cm): metros de cable y conectores en cada unión
    joints, gap_m = 0, 0.0
    for s in raw:
        segs = max(1, int(_float(s.get("segments"), 1)))
        gap = max(0.0, _float(s.get("gap_cm"), 0.0))
        if gap > 0 and segs > 1:
            joints += segs - 1
            gap_m += gap / 100 * (segs - 1)
    cart.add_part(cb["connector_part"], cb["connectors_per_strip"] * len(raw)
                  + cb.get("connectors_per_joint", 2) * joints, "cable")
    cart.add_part(cb["cable_part"], cb["cable_m_per_strip"] * len(raw) + gap_m, "cable")
    cart.add_part(settings["labour"]["part"], settings["labour"]["per_strip"] * len(raw), "labour")

    # fuente
    watts = total_m * st["watts_per_m"] + boards * settings["power"]["board_watts"]
    needed = watts * (1 + settings["power"]["margin_pct"] / 100)
    volts = st["volts"]
    fits = sorted((p for p in settings["psus"] if p["volts"] == volts and p["watts"] >= needed - 1e-9),
                  key=lambda p: (p["watts"], p["cost"]))
    auto = fits[0] if fits else None
    chosen = None
    if psu_choice == "auto":
        chosen = auto
        if auto is None:
            warn("no_psu", "Ninguna fuente de {volts} V del catálogo da {watts} W: escríbenos para dividir la "
                 "alimentación", volts=_fmt(volts), watts=_fmt(round(needed)))
    elif psu_choice != "none":
        chosen = next(p for p in settings["psus"] if p["id"] == psu_choice)
        if chosen["volts"] != volts:
            warn("psu_volts", "La fuente elegida es de {psu} V y la tira de {volts} V",
                 psu=_fmt(chosen["volts"]), volts=_fmt(volts))
        elif chosen["watts"] < needed - 1e-9:
            warn("psu_small", "La fuente elegida ({psu} W) se queda corta: hacen falta {watts} W",
                 psu=_fmt(chosen["watts"]), watts=_fmt(round(needed)))
    else:
        warn("own_psu", "Sin fuente: necesitas una de {volts} V y al menos {watts} W",
             volts=_fmt(volts), watts=_fmt(round(needed)))
    if chosen is not None:
        cart.add("psu:" + chosen["id"], _label(chosen, lang), "ud", 1, chosen["cost"], chosen["margin_pct"],
                 chosen["price"], kind="psu")
    for key in settings["order_parts"]:
        cart.add_part(key, 1, "order")

    lines = cart.result()
    tot = {k: _r2(sum(line[k] for line in lines))
           for k in ("total", "cost_total", "net_total", "vat_total", "margin_total")}
    tot["margin_pct"] = round(tot["margin_total"] / tot["cost_total"] * 100, 1) if tot["cost_total"] else None
    printing = printing_cost(to_print, settings, lang)
    printing["cost_with"] = _r2(tot["cost_total"] + printing["cost"])
    printing["margin_with"] = _r2(tot["margin_total"] - printing["cost"])
    return {
        "currency": settings["currency"], "vat_pct": settings["vat_pct"],
        "choices": {"strip_type": st["id"], "finish": fin["id"], "psu": psu_choice},
        "strip_type": {"id": st["id"], "label": _label(st, lang), "leds_per_m": per_m,
                       "pixels_per_m": per_m / ppx, "cut_cm": round(cut_m * 100, 2), "volts": volts},
        "finish": {"id": fin["id"], "label": _label(fin, lang)},
        "strips": strips_out, "boards": boards,
        "meters": round(total_m, 3), "pixels": sum(s["pixels"] for s in strips_out),
        "power": {"watts": round(watts, 1), "needed_w": round(needed, 1), "amps": round(needed / volts, 2),
                  "volts": volts, "auto_psu": auto["id"] if auto else None,
                  "psu": chosen["id"] if chosen else None,
                  "psu_label": _label(chosen, lang) if chosen else None},
        "lines": lines, "totals": tot, "warnings": warnings, "printing": printing,
    }


def _fmt(v: float) -> str:
    return str(int(v)) if float(v).is_integer() else f"{v:g}"


PUBLIC_LINE = ("key", "kind", "label", "unit", "qty", "unit_price", "total")


def public_view(result: dict) -> dict:
    """Lo que ve el cliente: sin costes ni márgenes."""
    out = {k: v for k, v in result.items() if k not in ("lines", "totals", "printing")}
    out["lines"] = [{k: line[k] for k in PUBLIC_LINE} for line in result["lines"]]
    t = result["totals"]
    out["totals"] = {"total": t["total"], "net_total": t["net_total"], "vat_total": t["vat_total"]}
    # Resumen sencillo para el cliente (pedido del usuario: «el desglose es muy técnico»): controladores
    # (placa montada, cables, conectores, montaje y gastos del pedido), tiras (tira + acabado) y fuente.
    groups = {"controller": 0.0, "strips": 0.0, "psu": 0.0}
    for line in result["lines"]:
        g = {"strip": "strips", "finish": "strips", "psu": "psu"}.get(line["kind"], "controller")
        groups[g] += line["total"]
    out["groups"] = {k: _r2(v) for k, v in groups.items()}
    return out


def public_options(settings: dict, lang: str = "es") -> dict:
    """Opciones del configurador (sin costes): densidades, acabados y fuentes con su precio de venta."""
    def gross(cost, margin, price):
        return _r2(unit_prices(cost, margin, price, settings)[1])
    return {
        "currency": settings["currency"], "vat_pct": settings["vat_pct"],
        "strip_types": [{"id": t["id"], "label": _label(t, lang), "leds_per_m": t["leds_per_m"],
                         "pixels_per_m": t["leds_per_m"] / t["leds_per_pixel"], "volts": t["volts"],
                         "watts_per_m": t["watts_per_m"], "default": bool(t.get("default")),
                         "price_per_m": gross(t["cost_per_m"], t["margin_pct"], t["price_per_m"])}
                        for t in settings["strip_types"]],
        "finishes": [{"id": f["id"], "label": _label(f, lang),
                      "price_per_m": gross(settings["parts"][f["straight_part"]]["cost"],
                                           settings["parts"][f["straight_part"]]["margin_pct"],
                                           settings["parts"][f["straight_part"]]["price"])
                      if f["straight_part"] else 0.0} for f in settings["finishes"]],
        "psus": [{"id": p["id"], "label": _label(p, lang), "volts": p["volts"], "watts": p["watts"],
                  "price": gross(p["cost"], p["margin_pct"], p["price"])} for p in settings["psus"]],
        "max_strips_per_board": min(MAX_STRIPS, settings["board"]["max_strips"]),
    }
