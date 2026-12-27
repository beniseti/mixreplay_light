"""Tienda de controladores Mixlight: cálculo del carrito a partir de un montaje de luces (sin web).

Decisiones del usuario (diciembre 2026): se venden controladores Mixlight a medida; el montaje sale
del Escenario (el JSON de ``lights.layout``) o se hace en la tienda; el cliente elige la **densidad**
(LEDs por metro) y el **perfil** de cada tira. Todas las opciones y los costes son **valores
editables** en el panel de administrador (``/mixlight/admin/costes``), con el enlace de compra de cada
artículo: aquí solo hay valores iniciales (:data:`DEFAULT_SETTINGS`). **El pago está desactivado** (se
decide más tarde: Paddle no vende hardware); se puede guardar el presupuesto.

Precio de venta de cada artículo: ``price`` fijo (PVP con IVA) o, si no lo tiene,
``coste × (1 + margen) × (1 + IVA)``, con el margen del artículo (``margin_pct``) o el general.

Cálculo (:func:`quote`), **todo por metro**:

- **Controlador**: lleva hasta ``board.max_strips`` (4) tiras y **siempre su propia fuente**. Uno por
  cada ``controllers[]`` (al menos uno) y los que hagan falta si alguno pasa de ese número de tiras.
- **Fuente de cada controlador**: vatios por metro × metros de sus tiras + vatios de la placa, ×
  (1 + margen de potencia), como mucho lo que admite la placa (``board.max_amps``: jack redondo de 80 W)
  → la más pequeña del catálogo con la tensión de la tira que lo cubra y que no pase de lo que aguanta el jack
  (``board.max_psu_amps``, 8 A); si no hay, aviso ``no_psu`` y no se puede guardar. Si con todo en blanco pedirían
  más, el firmware baja el brillo de esa imagen (límite de potencia) y se avisa del % de brillo al que queda
  el blanco. Lo mismo con cada tira si pasa de lo que aguanta su salida (``board.max_amps_strip``, 36 W).
  Cada controlador lleva como mucho ``board.max_m`` metros (10) y cada tira ``board.max_m_strip`` (5: más
  larga, el final luce menos porque la tensión cae por el camino).
- **Tira**: el largo se redondea hacia arriba al **corte mínimo** (``leds_per_cut`` LEDs); los
  **puntos de luz** son LEDs / ``leds_per_pixel`` (WS2811 de 12 V: 1 chip cada 3 LEDs).
- **Forma**: una de las de ``lights.layout`` o **compuesta** (``shape: "chain"``, ``pieces``: recta,
  curva o esquina, una detrás de otra). ``chain`` y ``path`` solo existen en la tienda.
- **Perfil**: el básico, con difusor, **impreso en 3D** en piezas que encajan (gramos por metro × €/kg),
  vale para todas las formas; el de aluminio (``straight_only``), solo para rectas y verticales.
- **Zigzag**: piezas «zig» y «zag» alternadas; ``length_cm`` es lo que ocupa de punta a punta.
- **Sujeción** (``mount``, opcional): ganchos o soportes para bridas, impresos, según el largo.
- **Embellecedores**: en barras de 4 módulos o más, una unión sí y otra no; al mismo precio todos
  (``printing.sleeve_price``; hasta el 27 diciembre 2026 eran manguitos, de ahí el nombre). Van siempre en el pedido.
- **Cables y conectores** por tira, **preparación** por tira y **gastos fijos** por pedido (envío).

También se venden **solo los perfiles impresos** (``choices["only_profiles"]``, :func:`quote_profiles`): las
mismas formas, sin tira LED, cables, controlador ni fuente, con ``printing.only_margin_pct`` puntos de margen
más que en un montaje completo.
"""

from __future__ import annotations

import copy
import math
from typing import Any

from .print_plan import covers, letters

# Límites del firmware (los mismos que src/rkbx_lights/layout.py; el servidor no importa el
# complemento de luces: un test comprueba que coinciden).
MAX_STRIPS = 4            # salidas (tiras) por controlador
MAX_BOARDS = 64           # lo que cabe en la memoria del ESP32; para el cliente no hay límite
MAX_PARTS = 8             # partes por tira (como layout.js)
MAX_TOTAL_STRIPS = 256
# Avisos de que un controlador pasa de lo que admite: con uno de estos no se puede guardar el presupuesto
# (decisión del usuario, 23 diciembre 2026). `power_limited` y `strip_power` no: el firmware se limita solo.
OVER_LIMIT = ("wire_long", "board_length", "strip_length", "no_psu", "too_many_pixels", "too_many_strips", "too_many_boards")
# Lo que deja pasar el programa de la placa (config.h; un test comprueba que coinciden): vatios de todas las
# tiras y lo que gasta cada punto de luz aunque esté apagado, que va dentro.
FIRMWARE_WATTS = 76.0
IDLE_W_PER_PIXEL = 0.031
WHITE_WARN_PCT = 90       # el blanco entre el 90 y el 100 % no se nota: sin aviso
MAX_LEDS = 1000           # puntos de luz por tira
CM_PER_LED = 5.0          # largo por defecto de un punto de luz (layout.CM_PER_LED)
SHAPES = ("line", "vline", "arc", "circle", "corner", "rect", "zigzag", "text")
# Texto LED (lo escribe `python -m rkbx_lights.letters`; un test comprueba que coincide): recorrido de la tira por cada
# carácter en unidades de rejilla (1 unidad = alto de letra / 6) y el alto de la letra impresa.
LETTER_H_CM: float = letters()["height_cm"]
LETTER_UNITS: dict[str, float] = letters()["units"]
SHOP_SHAPES = SHAPES + ("path", "chain")      # dibujada (simulador) y compuesta: no están en lights.layout
STRAIGHT = ("line", "vline")                  # las únicas con perfil de aluminio
CM_PER_45 = 15.0          # curva de siempre: 45° en 15 cm («curva45»)
CM_PER_90 = 15.0          # la pieza más cerrada que se imprime: 90° en 15 cm («curva90»)
ZIGZAG_CM = 15.0          # lo que avanza cada pieza del zigzag; la tira recorre ZIGZAG_RUN veces más (layout.py)
ZIGZAG_RUN = math.pi / (2 * math.sqrt(2))
# Cómo se sujeta una tira impresa (`mount` de la tira; layout.MOUNTS): nombre y sus gramos en `printing`.
# Sin elegirlo no se cobra nada. La vertical va en su base y las letras se apoyan: no llevan.
MOUNTS = {
    "hook": ("Gancho", "Hook", "hook_grams"),
    "tilt15": ("Gancho inclinado 15°", "15° tilted hook", "tilt15_grams"),
    "tilt30": ("Gancho inclinado 30°", "30° tilted hook", "tilt30_grams"),
    "tilt45": ("Gancho inclinado 45°", "45° tilted hook", "tilt45_grams"),
    "tie": ("Soporte para bridas", "Zip-tie holder", "tie_grams"),
}
MAX_POINTS = 500
MAX_PIECES = 60
UNITS = ("ud", "m", "pedido")

# ------------------------------------------------------------------ valores iniciales (editables)
DEFAULT_SETTINGS: dict[str, Any] = {
    "currency": "EUR",
    "vat_pct": 21.0,                 # IVA de España (los precios se muestran con IVA incluido)
    "default_margin_pct": 60.0,
    "power": {"margin_pct": 25.0, "board_watts": 1.0},
    # Placa de 150 W (docs/luces/pcb_luces_150w.md): 4 salidas, 12,5 A en total y 3 A por tira (su conector JST-SM)
    # Placa con jack redondo (decisión del usuario, 21 diciembre 2026): fuente de 80 W (6,67 A) y hasta 10 m.
    "board": {"part": "board", "max_strips": 4, "max_amps": 6.67, "max_amps_strip": 3.0, "max_m": 10.0, "max_m_strip": 5.0,
              # Fuente más grande que se puede enchufar: los 8 A del jack (JXTCONN DC-007B-20). Una mayor no se elige nunca
              "max_psu_amps": 8.0,
              # la placa trae el conector; el micrófono se añade a cada controlador que lo pida (`mic`)
              "mic_part": "mic"},
    "cables": {"connector_part": "connector", "connectors_per_strip": 1,
               "cable_part": "cable",
               # De la placa a cada tira: lo que mide en el Configurador (`wire_cm` de la tira, por paredes y techo)
               # más un margen y, como poco, `cable_m_per_strip`, que es lo que lleva un montaje sin plano.
               # Más de `max_cable_m` (con el margen) no se puede pedir (decisión del usuario, 25 diciembre 2026).
               # 5 m: con 3 A (los 36 W que deja pasar cada salida) y 0,75 mm² la masa de la tira sube 0,43 V; más de
               # 0,5 V y el WS2811 puede leer mal los datos. Calculado (docs/luces/pcb_luces_80w.md), sin medir en las tiras
               "cable_m_per_strip": 2.0, "cable_spare_pct": 15.0, "max_cable_m": 5.0,
               # El cable entre las partes de una tira cuenta dentro de ese máximo (25 diciembre 2026)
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
        # Sin 144 LED/m (decisión del usuario, 25 diciembre 2026): los 80 W solo darían para unos 2 m por controlador
    ],
    # Perfiles. El primero es el básico: lo llevan todas las formas que no admiten el elegido
    "finishes": [
        {"id": "printed", "label": "Perfil con difusor impreso en 3D", "label_en": "3D-printed profile with diffuser",
         "part": None, "printed": True, "straight_only": False, "end_caps_per_strip": 0, "clips_per_m": 0,
         "url": ""},
        {"id": "aluminium", "label": "Perfil de aluminio con difusor", "label_en": "Aluminium profile with diffuser",
         "part": "profile", "printed": False, "straight_only": True, "end_caps_per_strip": 2, "clips_per_m": 2,
         "url": ""},
    ],
    # Perfil impreso en 3D, por metro (dato del usuario: 25 g cada 15 cm). Las verticales llevan además
    # la base cónica (100 g la de 160 mm, estimado con `cloud/tools/estimate_print_grams.py`).
    "printing": {"piece_cm": 15.0, "piece_grams": 25.0, "cost_per_kg": 20.0, "base_grams": 100.0,
                 # Letras v7 (27 diciembre 2026): medias de Bambu Studio, con los puentes y tapones que tocan a cada una.
                 # Pesan mucho menos de lo supuesto antes (145 g); el precio de venta se dejó como estaba
                 "letter_grams": 52.0, "letter_diffuser_grams": 5.0, "letter_price": 5.61, "letter_only_price": 6.32,
                 # Ganchos y soporte para bridas: gramos ESTIMADOS sobre sus STL (24 diciembre 2026) con
                 # `estimate_print_grams.py`, sin pesar. Uno cerca de cada extremo y uno cada `mount_every_cm`
                 "hook_grams": 3.1, "tilt15_grams": 4.3, "tilt30_grams": 6.0, "tilt45_grams": 6.9,
                 "tie_grams": 7.1, "mount_every_cm": 60.0,
                 # Embellecedor (una unión sí y otra no): el mismo PVP (con IVA) sea cual sea. El importe lo puso el usuario para
                 # el manguito de antes (25 diciembre 2026). Gramos: de 5,1 a 5,3 según Bambu Studio
                 "sleeve_grams": 5.3, "sleeve_price": 0.7,
                 "margin_pct": None, "price_per_m": None, "url": "",
                 # al vender solo los perfiles, puntos que se suman al margen (decisión del usuario, 24 dic 2026)
                 "only_margin_pct": 20.0},
    # Artículos: coste unitario (ud, m o pedido) y, opcional, margen propio o PVP fijo (con IVA)
    "parts": {
        "board": {"label": "Controlador Mixlight (ESP32, 4 salidas protegidas)",
                  "label_en": "Mixlight controller (ESP32, 4 protected outputs)",
                  "unit": "ud", "cost": 16.5, "margin_pct": None, "price": 49.0},
        "profile": {"label": "Perfil de aluminio con difusor", "label_en": "Aluminium profile with diffuser",
                    "unit": "m", "cost": 6.95, "margin_pct": None, "price": None},
        "end_cap": {"label": "Tapa de extremo", "label_en": "End cap",
                    "unit": "ud", "cost": 0.25, "margin_pct": None, "price": None},
        "clip": {"label": "Clip de montaje", "label_en": "Mounting clip",
                 "unit": "ud", "cost": 0.12, "margin_pct": None, "price": None},
        "connector": {"label": "Conector JST-SM de 3 pines (pareja)", "label_en": "3-pin JST-SM connector (pair)",
                      "unit": "ud", "cost": 0.45, "margin_pct": None, "price": None},
        "cable": {"label": "Cable de 3 hilos de 0,75 mm² (12 V · datos · GND)",
                  "label_en": "3-core 0.75 mm² cable (12 V · data · GND)",
                  "unit": "m", "cost": 0.6, "margin_pct": None, "price": None},
        "labour_strip": {"label": "Preparación de la tira (corte, soldadura y prueba)",
                         "label_en": "Strip preparation (cutting, soldering and testing)",
                         "unit": "ud", "cost": 4.0, "margin_pct": None, "price": None,
                         # lo hace el usuario: su coste solo sirve para poner el precio (25 diciembre 2026)
                         "own_work": True},
        "shipping": {"label": "Envío", "label_en": "Shipping",
                     "unit": "pedido", "cost": 5.5, "margin_pct": None, "price": 6.9},
        # Coste y margen dados por el usuario (23 diciembre 2026)
        "mic": {"label": "Micrófono (módulo MAX9814)", "label_en": "Microphone (MAX9814 module)",
                "unit": "ud", "cost": 3.5, "margin_pct": 30.0, "price": None},
    },
    "psus": [
        {"id": "psu-12v-36", "label": "Fuente 12 V · 36 W (3 A)", "label_en": "12 V power supply · 36 W (3 A)",
         "volts": 12, "watts": 36, "cost": 8.0, "margin_pct": None, "price": None},
        {"id": "psu-12v-60", "label": "Fuente de sobremesa 12 V · 60 W (5 A)",
         "label_en": "12 V desktop power supply · 60 W (5 A)",
         "volts": 12, "watts": 60, "cost": 16.0, "margin_pct": None, "price": None},
        {"id": "psu-12v-80", "label": "Fuente de sobremesa 12 V · 80 W (6,67 A), clavija 5,5 × 2,1 mm",
         "label_en": "12 V desktop power supply · 80 W (6.67 A), 5.5 × 2.1 mm plug",
         "volts": 12, "watts": 80, "cost": 28.0, "margin_pct": None, "price": None,
         # Mean Well GST90A12-P1J: la P1M, que es la de serie, lleva clavija de 2,5 mm y no vale para el jack de la placa
         "url": "https://www.meanwell.com/Upload/PDF/GST90A/GST90A-SPEC.PDF"},
        # Genérica, con el visto bueno del usuario (25 diciembre 2026). Coste: lo que valía ese día, con IVA
        {"id": "psu-12v-96", "label": "Fuente de sobremesa 12 V · 96 W (8 A), clavija 5,5 × 2,1 mm",
         "label_en": "12 V desktop power supply · 96 W (8 A), 5.5 × 2.1 mm plug",
         "volts": 12, "watts": 96, "cost": 14.89, "margin_pct": None, "price": None,
         "url": "https://es.aliexpress.com/item/1005005763465796.html"},
    ],
}

# Montaje de ejemplo: el del usuario (3 tiras rectas de 75 cm, múltiplo de las piezas de 15 cm, 15 puntos de luz, 1 parte) + una forma compuesta
EXAMPLE_LAYOUT: dict[str, Any] = {
    "strips": [
        {"leds": 15, "segments": 1, "pin": 32, "x": 0.3, "y": 0.25, "angle": 0, "length_cm": 75},
        {"leds": 15, "segments": 1, "pin": 33, "x": 0.7, "y": 0.25, "angle": 0, "length_cm": 75},
        {"leds": 15, "segments": 1, "pin": 27, "x": 0.5, "y": 0.5, "angle": 0, "length_cm": 75},
        {"pin": 14, "x": 0.5, "y": 0.75, "angle": 0, "shape": "chain",
         "pieces": [{"kind": "curve", "deg": 90, "cm": 30}, {"kind": "line", "cm": 15}, {"kind": "line", "cm": 15},
                    {"kind": "curve", "deg": -90, "cm": 30}]},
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


def _wrong_plug(psu: Any) -> bool:
    """La fuente de 80 W como venía hasta el 25 diciembre 2026: con la clavija de 2,5 mm (GST90A12-P1M)."""
    return isinstance(psu, dict) and psu.get("id") == "psu-12v-80" and "GST90A12-P1M" in str(psu.get("url"))


def _upgrade(data: dict) -> dict:
    """Versiones guardadas antes del 16 diciembre 2026: la placa pasa de 5 A a la de 150 W, y las de antes
    de calcular por metro reciben los perfiles nuevos; el resto de costes se conserva. Las de 120 y
    144 LED/m se quitan (25 diciembre 2026)."""
    board = data.get("board")
    if isinstance(board, dict) and "max_m" not in board and board.get("max_amps") in (5, 12.5):
        # la placa de 5 A o la de 150 W → la del jack redondo de 80 W (21 diciembre 2026)
        new = DEFAULT_SETTINGS["board"]
        data = {**data, "board": {**board, "max_amps": new["max_amps"], "max_amps_strip": new["max_amps_strip"],
                                  "max_m": new["max_m"]}}
        psus = data.get("psus")
        if isinstance(psus, list) and not any(isinstance(p, dict) and p.get("watts") == 80 for p in psus):
            p80 = next(p for p in DEFAULT_SETTINGS["psus"] if p["watts"] == 80)
            data["psus"] = sorted([*psus, copy.deepcopy(p80)],
                                  key=lambda p: _float(p.get("watts"), 0) if isinstance(p, dict) else 0)
    board, parts = data.get("board"), data.get("parts")
    if isinstance(parts, dict) and not (isinstance(board, dict) and "mic_part" in board):
        # guardados antes de vender el micrófono (23 diciembre 2026)
        data = {**data, "parts": {"mic": copy.deepcopy(DEFAULT_SETTINGS["parts"]["mic"]), **parts}}
    parts, labour = data.get("parts"), (data.get("labour") or {}) if isinstance(data.get("labour"), dict) else {}
    own = parts.get(labour.get("part")) if isinstance(parts, dict) and isinstance(labour.get("part"), str) else None
    if isinstance(own, dict) and "own_work" not in own:     # guardados antes de contar aparte el trabajo propio
        data = {**data, "parts": {**parts, labour["part"]: {**own, "own_work": True}}}
    if isinstance(board, dict) and "mic_part" not in board:
        data = {**data, "board": {**data["board"], "mic_part": "mic"}}
    psus = data.get("psus")
    if isinstance(psus, list) and any(_wrong_plug(p) for p in psus):
        p80 = next(p for p in DEFAULT_SETTINGS["psus"] if p["watts"] == 80)
        data = {**data, "psus": [{**p, **{k: p80[k] for k in ("label", "label_en", "url")}} if _wrong_plug(p) else p
                                 for p in psus]}
    board, psus = data.get("board"), data.get("psus")
    if isinstance(board, dict) and "max_psu_amps" not in board:
        # guardados antes del tope de la fuente (25 diciembre 2026): si ninguna de las que caben en el jack da para
        # la placa entera, se añade la de 96 W; antes la tienda saltaba a la de 100 W
        top = DEFAULT_SETTINGS["board"]["max_psu_amps"]
        data = {**data, "board": {**board, "max_psu_amps": top}}
        need = _float(board.get("max_amps"), DEFAULT_SETTINGS["board"]["max_amps"]) * 12 - 0.5
        if isinstance(psus, list) and psus and not any(
                isinstance(p, dict) and _float(p.get("volts"), 0) == 12 and need <= _float(p.get("watts"), 0) <= top * 12
                for p in psus):
            p96 = next(p for p in DEFAULT_SETTINGS["psus"] if p["id"] == "psu-12v-96")
            data["psus"] = [*(p for p in psus if not (isinstance(p, dict) and p.get("id") == p96["id"])), copy.deepcopy(p96)]
    pr = data.get("printing")
    if isinstance(pr, dict) and pr.get("sleeve_grams") == 10 and pr.get("sleeve_price") is not None:
        # el manguito pesaba 10 g; el embellecedor que lo sustituye, la mitad (27 diciembre 2026). El precio no cambia
        data = {**data, "printing": {**pr, "sleeve_grams": DEFAULT_SETTINGS["printing"]["sleeve_grams"]}}
    pr = data.get("printing")
    if isinstance(pr, dict) and pr.get("letter_grams") == 120 and pr.get("letter_diffuser_grams") == 25:
        # las letras de antes de las v7 (27 diciembre 2026): cambian los gramos, no lo que paga el cliente
        new = {k: DEFAULT_SETTINGS["printing"][k] for k in ("letter_grams", "letter_diffuser_grams")}
        was = {k: _float(data.get(k), DEFAULT_SETTINGS[k]) for k in ("vat_pct", "default_margin_pct")}
        cost = 145 * _float(pr.get("cost_per_kg"), DEFAULT_SETTINGS["printing"]["cost_per_kg"]) / 1000
        extra = _float(pr.get("only_margin_pct"), DEFAULT_SETTINGS["printing"]["only_margin_pct"])
        own = [None if pr.get(k) is None else _float(pr[k], 0.0) for k in ("margin_pct", "letter_price")]
        for key, pct in (("letter_price", 0.0), ("letter_only_price", extra)):
            new[key] = _r2(unit_prices(cost, *own, was, pct)[1])
        data = {**data, "printing": {**pr, **new}}
    types = data.get("strip_types")
    gone = ("ws2811-12v-120", "ws2811-12v-144")
    if isinstance(types, list) and any(isinstance(t, dict) and t.get("id") in gone for t in types):
        keep = [t for t in types if not (isinstance(t, dict) and t.get("id") in gone)]
        data = {**data, "strip_types": keep or copy.deepcopy(DEFAULT_SETTINGS["strip_types"])}
    fins = data.get("finishes")
    if not isinstance(fins, list) or not any(isinstance(f, dict) and "straight_part" in f for f in fins):
        return data
    data = {k: v for k, v in data.items() if k != "finishes"}
    if isinstance(data.get("parts"), dict):
        keep = {k: v for k, v in data["parts"].items() if k not in ("profile", "profile_flex", "corner", "neon")}
        data["parts"] = {**copy.deepcopy(DEFAULT_SETTINGS["parts"]), **keep}
    body = next((f for f in data.get("filaments") or [] if isinstance(f, dict) and f.get("id") == "body"), {})
    if body.get("cost_per_kg") is not None:
        data["printing"] = {**DEFAULT_SETTINGS["printing"], "cost_per_kg": body["cost_per_kg"]}
    return data


def validate_settings(data: Any) -> dict:
    """Ajustes limpios (números como float, campos que faltan con su valor inicial) o
    :class:`SettingsError` con todos los problemas."""
    problems: list[tuple[str, dict]] = []

    def bad(msg, **p):
        problems.append((msg, p))

    if not isinstance(data, dict):
        raise SettingsError([("Los ajustes deben ser un objeto JSON", {})])
    data = _upgrade(data)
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

    def link(where: str, value) -> str:
        """Página donde se compra; solo http(s), porque el panel la pone como enlace."""
        url = str(value or "").strip()[:1000]
        if url and not url.lower().startswith(("http://", "https://")):
            bad("El enlace de compra debe empezar por http:// o https:// ({field})", field=where)
            return ""
        return url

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
            "price": number(f"parts.{key}.price", p.get("price"), 0, 1e7, optional=True),
            "url": link(f"parts.{key}.url", p.get("url")), "own_work": p.get("own_work") is True}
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

    def flag(_where, v):
        return bool(v)

    out["strip_types"] = items("strip_types", {
        "leds_per_m": n(1, 1000), "leds_per_pixel": n(1, 12), "leds_per_cut": n(1, 120), "volts": n(1, 48),
        "watts_per_m": n(0, 500), "cost_per_m": n(), "margin_pct": n(-100, 1000, True),
        "price_per_m": n(0, 1e7, True), "default": flag, "url": link})
    for st in out["strip_types"]:
        for f in ("leds_per_m", "leds_per_pixel", "leds_per_cut"):
            st[f] = int(round(st[f]))
        if st["leds_per_cut"] % st["leds_per_pixel"]:
            bad("El corte mínimo debe ser múltiplo de los LEDs por punto de luz ({field})",
                field=f"strip_types.{st['id']}")
    out["finishes"] = items("finishes", {
        "part": part_ref, "printed": flag, "straight_only": flag,
        "end_caps_per_strip": n(0, 20), "clips_per_m": n(0, 50), "url": link})
    for fin in out["finishes"]:
        if fin["end_caps_per_strip"] and "end_cap" not in clean_parts:
            bad("El artículo {id} no existe ({field})", id="end_cap", field=f"finishes.{fin['id']}")
        if fin["clips_per_m"] and "clip" not in clean_parts:
            bad("El artículo {id} no existe ({field})", id="clip", field=f"finishes.{fin['id']}")
    if out["finishes"] and out["finishes"][0]["straight_only"]:
        bad("El primer perfil tiene que servir para todas las formas ({field})", field="finishes")
    pr = out.get("printing") if isinstance(out.get("printing"), dict) else {}
    pr = {**DEFAULT_SETTINGS["printing"], **pr}     # ajustes guardados antes de las letras o de los ganchos
    out["printing"] = {"piece_cm": number("printing.piece_cm", pr.get("piece_cm"), 1, 1000),
                       **{k: number(f"printing.{k}", pr.get(k), 0, 1e5) for k in ("piece_grams", "cost_per_kg",
                                                                                "base_grams", "letter_grams",
                                                                                "letter_diffuser_grams", "sleeve_grams",
                                                                                *(m[2] for m in MOUNTS.values()))},
                       "mount_every_cm": number("printing.mount_every_cm", pr.get("mount_every_cm"), 15, 1000),
                       "margin_pct": number("printing.margin_pct", pr.get("margin_pct"), -100, 1000, optional=True),
                       "only_margin_pct": number("printing.only_margin_pct", pr.get("only_margin_pct"), 0, 1000),
                       "price_per_m": number("printing.price_per_m", pr.get("price_per_m"), optional=True),
                       "letter_price": number("printing.letter_price", pr.get("letter_price"), optional=True),
                       "letter_only_price": number("printing.letter_only_price", pr.get("letter_only_price"), optional=True),
                       "sleeve_price": number("printing.sleeve_price", pr.get("sleeve_price"), optional=True),
                       "url": link("printing.url", pr.get("url"))}
    out["psus"] = items("psus", {"volts": n(1, 48), "watts": n(1, 5000), "cost": n(),
                                 "margin_pct": n(-100, 1000, True), "price": n(0, 1e7, True), "url": link})

    b = out.get("board") if isinstance(out.get("board"), dict) else {}
    out["board"] = {"part": part_ref("board.part", b.get("part"), optional=False),
                    "max_strips": int(number("board.max_strips", b.get("max_strips"), 1, MAX_STRIPS)),
                    "max_amps": number("board.max_amps", b.get("max_amps", DEFAULT_SETTINGS["board"]["max_amps"]),
                                       0.1, 100),
                    "max_amps_strip": number("board.max_amps_strip", b.get(
                        "max_amps_strip", DEFAULT_SETTINGS["board"]["max_amps_strip"]), 0.1, 100),
                    "max_m": number("board.max_m", b.get("max_m", DEFAULT_SETTINGS["board"]["max_m"]), 0.5, 200),
                    "max_psu_amps": number("board.max_psu_amps", b.get(
                        "max_psu_amps", DEFAULT_SETTINGS["board"]["max_psu_amps"]), 0.1, 100),
                    "max_m_strip": number("board.max_m_strip", b.get(
                        "max_m_strip", DEFAULT_SETTINGS["board"]["max_m_strip"]), 0.5, 200),
                    "mic_part": part_ref("board.mic_part", b.get("mic_part"))}     # vacío = no se ofrece
    c = out.get("cables") if isinstance(out.get("cables"), dict) else {}
    out["cables"] = {"connector_part": part_ref("cables.connector_part", c.get("connector_part")),
                     "connectors_per_strip": number("cables.connectors_per_strip", c.get("connectors_per_strip"), 0, 20),
                     "cable_part": part_ref("cables.cable_part", c.get("cable_part")),
                     "cable_m_per_strip": number("cables.cable_m_per_strip", c.get("cable_m_per_strip"), 0, 100),
                     **{k: number(f"cables.{k}", c.get(k, DEFAULT_SETTINGS["cables"][k]), lo, 1000)
                        for k, lo in (("cable_spare_pct", 0), ("max_cable_m", 0.5))},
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


def unit_prices(cost: float, margin_pct: float | None, price: float | None, settings: dict,
                extra_pct: float = 0.0) -> tuple[float, float]:
    """(neto sin IVA, PVP con IVA) de una unidad. ``extra_pct``: puntos de margen que se suman al que ya
    tiene, también si lleva un PVP fijo."""
    vat = 1 + settings["vat_pct"] / 100
    extra = cost * extra_pct / 100
    if price is not None:
        return price / vat + extra, price + extra * vat
    m = settings["default_margin_pct"] if margin_pct is None else margin_pct
    net = cost * (1 + m / 100) + extra
    return net, net * vat


def _r2(v: float) -> float:
    return round(v + 1e-9, 2)


class _Cart:
    def __init__(self, settings: dict, lang: str, extra_pct: float = 0.0):
        self.s, self.lang, self.lines, self.extra_pct = settings, lang, {}, extra_pct   # extra: solo en los perfiles

    def add(self, key: str, label: str, unit: str, qty: float, cost: float, margin_pct=None, price=None,
            kind: str = "part", url: str = "", own_work: bool = False, extra: bool = True):
        if qty <= 0:
            return
        line = self.lines.get(key)
        if line is None:
            net, gross = unit_prices(cost, margin_pct, price, self.s,
                                     self.extra_pct if kind == "finish" and extra else 0.0)
            line = self.lines[key] = {"key": key, "kind": kind, "label": label, "unit": unit, "qty": 0.0,
                                      "url": url or "", "unit_cost": cost, "unit_net": net, "unit_price": _r2(gross),
                                      "own_work": own_work}
        line["qty"] += qty

    def add_part(self, part_key: str | None, qty: float, kind: str = "part", url: str = ""):
        if not part_key:
            return
        p = self.s["parts"][part_key]
        self.add("part:" + part_key, _label(p, self.lang), p["unit"], qty, p["cost"], p["margin_pct"], p["price"],
                 kind, url or p.get("url"), bool(p.get("own_work")))

    def result(self) -> list[dict]:
        out = []
        for line in self.lines.values():
            qty = round(line["qty"], 3)
            total = _r2(line["unit_price"] * qty)
            vat = self.s["vat_pct"] / 100
            net = total / (1 + vat)
            # Lo que hace el usuario a mano no le cuesta dinero: todo el neto es beneficio (decisión suya)
            unit_cost = 0.0 if line["own_work"] else line["unit_cost"]
            cost = unit_cost * qty
            out.append({"key": line["key"], "kind": line["kind"], "label": line["label"], "unit": line["unit"],
                        "url": line["url"], "qty": qty, "unit_price": line["unit_price"], "total": total,
                        "unit_cost": _r2(unit_cost), "own_work": line["own_work"], "cost_total": _r2(cost), "net_total": _r2(net),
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


def pick(settings: dict, choices: dict | None) -> tuple[dict, dict]:
    """(tipo de tira, perfil) elegidos; el perfil vale para las tiras que no digan otro (``finish``)."""
    choices = choices if isinstance(choices, dict) else {}
    types = settings["strip_types"]
    want = choices.get("strip_type")
    if want:
        st = next((t for t in types if t["id"] == want), None)
        if st is None:
            raise ShopError("Opción no válida: {value}", value=str(want)[:60])
    else:
        st = next((t for t in types if t.get("default")), types[0])
    return st, _finish(settings, choices.get("finish"), settings["finishes"][0])


def _finish(settings: dict, want, default: dict) -> dict:
    if not want:
        return default
    fin = next((f for f in settings["finishes"] if f["id"] == want), None)
    if fin is None:
        raise ShopError("Opción no válida: {value}", value=str(want)[:60])
    return fin


# ------------------------------------------------------------------ formas dibujadas y compuestas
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


def chain_pieces(strip: dict) -> list[dict]:
    """Piezas de una forma compuesta: ``{"kind": "line"|"curve"|"corner", "deg", "cm"}``. ``deg`` es el
    giro (negativo = hacia el otro lado). Sin ``cm``, lo que ocupa al imprimirla: 15 cm por cada 45°."""
    out = []
    raw = strip.get("pieces")
    for p in (raw if isinstance(raw, list) else [])[:MAX_PIECES]:
        if not isinstance(p, dict) or p.get("kind") not in ("line", "curve", "corner"):
            continue
        kind = p["kind"]
        deg = 0.0 if kind == "line" else max(-360.0, min(360.0, _float(p.get("deg"), 90.0)))
        cm = _float(p.get("cm"), 0.0)
        if cm <= 0:
            cm = max(CM_PER_45, abs(deg) / 45 * CM_PER_45) if kind == "curve" else CM_PER_45
        out.append({"kind": kind, "deg": deg, "cm": min(cm, 5000.0)})
    if not out:
        raise ShopError("La forma compuesta necesita al menos una pieza")
    return out


_ACCENTS = str.maketrans("ÁÀÄÂÉÈËÊÍÌÏÎÓÒÖÔÚÙÜÛÇ", "AAAAEEEEIIIIOOOOUUUUC")


def clean_text(text) -> str:
    """Como rkbx_lights.letters.clean_text: mayúsculas, sin acentos, solo letras de la fuente, 16 como mucho."""
    t = str(text or "").upper().translate(_ACCENTS)
    return "".join(c for c in t if c in LETTER_UNITS)[:16] or "MIX"


def _segments(shape: str, strip: dict, cm: float) -> tuple[list[float], list[tuple[float, float]]]:
    """(largo en cm de cada tramo, curvas como (grados, cm))."""
    if shape == "path":
        pts = path_points(strip)
        return [math.dist(a, b) * 100 for a, b in zip(pts, pts[1:])], []
    if shape == "chain":
        pieces = chain_pieces(strip)
        return [p["cm"] for p in pieces], [(abs(p["deg"]), p["cm"]) for p in pieces if p["kind"] == "curve"]
    if shape == "zigzag":                       # una pieza detrás de otra: el recorrido de cada una
        return [ZIGZAG_CM * ZIGZAG_RUN] * _zigzag_pieces(cm), []
    if shape in ("arc", "circle"):
        return [cm], [(360.0 if shape == "circle" else min(360.0, abs(_float(strip.get("bend"), 180.0))), cm)]
    return [cm], []


def _zigzag_pieces(cm: float) -> int:
    return max(1, min(MAX_POINTS, math.ceil(cm / ZIGZAG_CM - 1e-6)))


def _mounts(row: dict, every_cm: float) -> int:
    """Ganchos o soportes de una tira: uno cerca de cada extremo y uno cada ``every_cm`` (60) en cada parte;
    las formas cerradas, como poco 3, para que no se vuelquen. El aluminio no los usa: lleva sus clips."""
    if not row["mount"] or not row["printed"]:
        return 0
    n = math.ceil(row["profile_cm"] / row["parts"] / every_cm - 1e-6)
    return row["parts"] * (max(3, n) if row["shape"] in ("circle", "rect") else 1 + max(1, n))


def _mounts_of(rows: list[dict], printing: dict) -> dict[str, int]:
    """Cuántos ganchos o soportes de cada tipo llevan unas tiras."""
    out: dict[str, int] = {}
    for r in rows:
        if n := _mounts(r, printing["mount_every_cm"]):
            out[r["mount"]] = out.get(r["mount"], 0) + n
    return out


def _public_mounts(rows: list[dict], printing: dict, lang: str) -> list[dict]:
    return [{"id": k, "label": MOUNTS[k][lang == "en"], "qty": q} for k, q in _mounts_of(rows, printing).items()]


def _wire(s: dict, cables: dict) -> tuple[float, float]:
    """(metros de la placa a la tira según el plano, metros de cable que se cobran). Sin plano, el mínimo."""
    way = max(0.0, min(500.0, _float(s.get("wire_cm"), 0.0) / 100))
    spare = math.ceil(way * (1 + cables["cable_spare_pct"] / 100) * 10 - 1e-6) / 10       # de 10 en 10 cm
    return way, max(cables["cable_m_per_strip"], spare)


def _measure(s: dict) -> dict:
    """Forma y medidas de una tira del montaje, antes de cortarla o de contar las piezas del perfil."""
    shape = str(s.get("shape") or "line")
    shape = shape if shape in SHOP_SHAPES else "line"
    has_leds = s.get("leds") is not None or s.get("pixels") is not None
    leds_layout = max(1, int(_float(s.get("leds", s.get("pixels", 14)), 14)))
    want_cm = _float(s.get("length_cm"), 0.0)
    if want_cm <= 0:
        want_cm = leds_layout * CM_PER_LED
    text = clean_text(s.get("text")) if shape == "text" else ""
    if shape == "text":                         # letras: la tira va por dentro de los trazos
        want_cm, has_leds = sum(LETTER_UNITS[c] for c in text) * LETTER_H_CM / 6, False
    tramos, curves = ([round(want_cm, 1)], []) if shape == "text" else _segments(shape, s, want_cm)
    if shape in ("path", "chain"):              # manda la figura, no `length_cm`
        want_cm, has_leds = sum(tramos), False
    modules = len(tramos) if shape == "zigzag" else 0
    if modules:                                 # piezas enteras, de punta a punta
        want_cm = modules * ZIGZAG_CM
    mount = s.get("mount") if s.get("mount") in tuple(MOUNTS) and shape not in ("vline", "text") else ""
    # Partes de una recta separadas por cable: cada una se corta y se imprime por su lado
    segments = max(1, int(_float(s.get("segments"), 1)))
    gap_cm = max(0.0, _float(s.get("gap_cm"), 0.0)) if segments > 1 and shape != "text" else 0.0
    parts = min(MAX_PARTS, segments) if gap_cm > 0 and shape in STRAIGHT else 1
    return {"shape": shape, "want_cm": want_cm, "text": text, "letters": sum(c != " " for c in text),
            "tramos": tramos, "curves": curves, "segments": segments, "gap_cm": gap_cm, "parts": parts,
            "has_leds": has_leds, "leds_layout": leds_layout, "modules": modules, "mount": mount}


def _profile_m(m: dict, real_m: float, fin: dict, settings: dict) -> float:
    """Metros de perfil de una tira medida con :func:`_measure`. El impreso va en piezas de 15 cm
    enteras (decisión del usuario, 20 diciembre 2026), y cada parte separada lleva las suyas. El zigzag, el recorrido de sus piezas; las letras no llevan."""
    if m["shape"] == "text":
        return 0.0
    if m["modules"]:
        return sum(m["tramos"]) / 100
    if not fin["printed"]:
        return real_m
    piece, parts = settings["printing"]["piece_cm"], m["parts"]
    return parts * math.ceil(real_m / parts * 100 / piece - 1e-6) * piece / 100


def _grams(m: dict, prof_m: float, fin: dict, printing: dict) -> float:
    """Filamento de una tira: perfil, base de la vertical y letras."""
    return ((prof_m * printing["piece_grams"] / printing["piece_cm"] * 100 if fin["printed"] else 0.0)
            + (printing["base_grams"] if m["shape"] == "vline" else 0.0)
            + m["letters"] * (printing["letter_grams"] + printing["letter_diffuser_grams"]))


def _with_mounts(row: dict, s: dict, m: dict, grams: float, printing: dict) -> dict:
    """Completa una fila con sus piezas, sus ganchos, sus embellecedores y todo su filamento."""
    if m["modules"]:
        row["modules"] = m["modules"]
    row["mounts"] = _mounts(row, printing["mount_every_cm"])
    if row["mounts"]:
        grams += row["mounts"] * printing[MOUNTS[row["mount"]][2]]
    row["sleeves"] = covers(s, row)
    grams += row["sleeves"] * printing["sleeve_grams"]
    row.update(grams=round(grams, 1), print_cost=_r2(grams * printing["cost_per_kg"] / 1000))
    return row


def _curve_warnings(warn, n: int, curves: list) -> None:
    for deg, cm in curves:
        need = deg / 90 * CM_PER_90
        if cm < need - 0.5:
            warn("tight_curve", "Tira {n}: una curva de {deg}° necesita al menos {cm} cm para imprimirla",
                 n=n, deg=_fmt(round(deg, 1)), cm=_fmt(round(need, 1)))


def _fill_profiles(cart: _Cart, rows: list[dict]) -> None:
    """Los perfiles de unas tiras: el impreso (con su base en las verticales y las letras) o el elegido."""
    settings, lang = cart.s, cart.lang
    printing = settings["printing"]
    per_g = printing["cost_per_kg"] / 1000
    grams_m = printing["piece_grams"] / printing["piece_cm"] * 100
    caps = clips = 0.0
    for fin in settings["finishes"]:
        own = [r for r in rows if r["finish"] == fin["id"]]
        m = sum(r["profile_cm"] for r in own) / 100           # el impreso, en piezas de 15 cm enteras
        if fin["printed"]:
            cart.add("printed", _label(fin, lang), "m", m, grams_m * per_g, printing["margin_pct"],
                     printing["price_per_m"], kind="finish", url=fin.get("url") or printing.get("url"))
        cart.add_part(fin["part"], m, "finish", fin.get("url"))    # sin enlace propio, el del artículo
        caps += fin["end_caps_per_strip"] * sum(r["parts"] for r in own)
        clips += math.ceil(fin["clips_per_m"] * m - 1e-6)
    cart.add("printed_base", "Printed base for the vertical strip" if lang == "en" else
             "Base impresa de la tira vertical", "ud", sum(r["shape"] == "vline" for r in rows),
             printing["base_grams"] * per_g, printing["margin_pct"], kind="finish", url=printing.get("url"))
    only = printing["letter_only_price"] if cart.extra_pct else None      # ya con el margen de comprar solo los perfiles
    cart.add("printed_letters", "Printed LED letters (with diffuser)" if lang == "en" else
             "Letras impresas (con difusor)", "ud", sum(r["letters"] for r in rows),
             (printing["letter_grams"] + printing["letter_diffuser_grams"]) * per_g, printing["margin_pct"],
             printing["letter_price"] if only is None else only, kind="finish", url=printing.get("url"), extra=only is None)
    for key, qty in _mounts_of(rows, printing).items():
        cart.add("mount:" + key, MOUNTS[key][lang == "en"], "ud", qty, printing[MOUNTS[key][2]] * per_g,
                 printing["margin_pct"], kind="finish", url=printing.get("url"))
    cart.add("sleeves", "Joint covers" if lang == "en" else "Embellecedores", "ud",
             sum(r["sleeves"] for r in rows), printing["sleeve_grams"] * per_g, printing["margin_pct"],
             printing["sleeve_price"], kind="finish", url=printing.get("url"))
    if caps:
        cart.add_part("end_cap", caps, "finish")
    if clips:
        cart.add_part("clip", clips, "finish")


def _totals(lines: list[dict]) -> dict:
    tot = {k: _r2(sum(line[k] for line in lines))
           for k in ("total", "cost_total", "net_total", "vat_total", "margin_total")}
    tot["margin_pct"] = round(tot["margin_total"] / tot["cost_total"] * 100, 1) if tot["cost_total"] else None
    return tot


def with_own_work(result: dict, settings: dict) -> dict:
    """Un presupuesto guardado antes de contar aparte el trabajo propio, con ese trabajo como beneficio. Lo que
    paga el cliente no cambia, ni lo guardado: es solo para enseñarlo."""
    own = {"part:" + k for k, p in settings["parts"].items() if p.get("own_work")}
    lines = [{**x, "own_work": True, "unit_cost": 0.0, "cost_total": 0.0, "margin_total": x["net_total"],
              "margin_pct": None} if x["key"] in own and "own_work" not in x else x for x in result.get("lines", [])]
    return {**result, "lines": lines, "totals": _totals(lines)} if lines != result.get("lines") else result


def printed_finish(settings: dict) -> dict | None:
    """El perfil que se vende suelto: el primero impreso que vale para todas las formas."""
    return next((f for f in settings["finishes"] if f["printed"] and not f["straight_only"]), None)


def quote_profiles(layout: Any, choices: dict, settings: dict, lang: str = "es") -> dict:
    """Presupuesto de **solo los perfiles impresos** (decisión del usuario, 24 diciembre 2026): ni tira LED, ni
    cables, ni controlador, ni fuente, así que tampoco cuentan sus límites. Mismo formato que :func:`quote`, sin
    ``controllers`` y con ``items``: los perfiles juntos y cada texto aparte."""
    fin, printing = printed_finish(settings), settings["printing"]
    if fin is None:
        raise ShopError("Opción no válida: {value}", value="only_profiles")
    st, _fin = pick(settings, {"strip_type": choices.get("strip_type")})
    raw, total_raw = _strips(layout)
    warnings: list[dict] = []

    def warn(code, message, **params):
        warnings.append({"code": code, "message": message, "params": params})

    if total_raw > MAX_TOTAL_STRIPS:
        warn("too_many_strips", "Mixlight admite como mucho {max} tiras: se cuentan las {max} primeras",
             max=MAX_TOTAL_STRIPS)
    rows = []
    for i, s in enumerate(raw):
        m = _measure(s)
        prof_m = _profile_m(m, m["want_cm"] / 100, fin, settings)
        row = {"index": i + 1, "shape": m["shape"], "requested_cm": round(m["want_cm"], 1),
               "length_cm": round(prof_m * 100, 1), "leds": 0, "pixels": 0, "segments": m["segments"],
               "parts": m["parts"], "gap_cm": m["gap_cm"], "watts": 0.0,
               "tramos": [round(x, 1) for x in m["tramos"]], "finish": fin["id"],
               "finish_label": _label(fin, lang), "printed": True, "letters": m["letters"], "text": m["text"],
               "profile_cm": round(prof_m * 100, 1), "mount": m["mount"], "controller": None}
        rows.append(_with_mounts(row, s, m, _grams(m, prof_m, fin, printing), printing))
        _curve_warnings(warn, i + 1, m["curves"])

    def cart_of(own: list[dict]) -> _Cart:
        cart = _Cart(settings, lang, printing["only_margin_pct"])
        _fill_profiles(cart, own)
        return cart

    cart = cart_of(rows)
    own_total = sum(line["total"] for line in cart.result())
    texts = [{"kind": "text", "text": r["text"], "letters": r["letters"],
              "price": _r2(own_total - sum(line["total"] for line in
                                           cart_of([x for x in rows if x is not r]).result()))}
             for r in rows if r["shape"] == "text"]
    for key in settings["order_parts"]:
        cart.add_part(key, 1, "order")
    lines = cart.result()
    tot = _totals(lines)
    extras = [{"label": line["label"], "price": line["total"]} for line in lines if line["kind"] == "order"]
    bars = [r for r in rows if r["shape"] != "text"]
    metres = round(sum(r["profile_cm"] for r in rows) / 100, 3)
    items = [{"kind": "profiles", "strips": [r["index"] for r in bars], "meters": metres,
              "mounts": _public_mounts(bars, printing, lang), "sleeves": sum(r["sleeves"] for r in bars), "price": 0.0}] if bars else []
    items += texts
    # Los céntimos del redondeo, a la primera línea: la suma es siempre el total
    items[0]["price"] = _r2(tot["total"] - sum(e["price"] for e in extras) - sum(x["price"] for x in items[1:]))
    return {
        "currency": settings["currency"], "vat_pct": settings["vat_pct"], "only_profiles": True,
        "choices": {"strip_type": st["id"], "finish": fin["id"], "only_profiles": True},
        "strip_type": {"id": st["id"], "label": _label(st, lang), "leds_per_m": st["leds_per_m"],
                       "pixels_per_m": st["leds_per_m"] / st["leds_per_pixel"],
                       "cut_cm": round(st["leds_per_cut"] / st["leds_per_m"] * 100, 2), "volts": st["volts"]},
        "finish": {"id": fin["id"], "label": _label(fin, lang)},
        "strips": rows, "controllers": [], "items": items, "extras": extras, "boards": 0,
        "meters": metres, "pixels": 0, "power": {"watts": 0.0, "volts": st["volts"]},
        "printing": {"meters": metres, "grams": round(sum(r["grams"] for r in rows), 1),
                     "cost": _r2(sum(r["grams"] for r in rows) * printing["cost_per_kg"] / 1000)},
        "lines": lines, "totals": tot, "warnings": warnings,
    }


def quote(layout: Any, choices: dict | None, settings: dict, lang: str = "es") -> dict:
    """Presupuesto de un montaje: líneas (con coste, neto, IVA y margen), resumen por tira y por
    controlador (con su fuente), totales y avisos (``{"code", "message", "params"}``, en español)."""
    if isinstance(choices, dict) and choices.get("only_profiles") is True:
        return quote_profiles(layout, choices, settings, lang)
    st, fin_default = pick(settings, choices)
    basic, printing = settings["finishes"][0], settings["printing"]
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
    per_m, ppx, cut, volts = st["leds_per_m"], st["leds_per_pixel"], st["leds_per_cut"], st["volts"]
    cut_m = cut / per_m
    per_g = printing["cost_per_kg"] / 1000

    strips_out: list[dict] = []
    by_ctrl: dict[int, list[dict]] = {c: [] for c in range(n_ctrl)}
    fin_m: dict[str, float] = {}                    # metros de cada perfil
    for i, s in enumerate(raw):
        m = _measure(s)
        shape, want_cm, text, tramos = m["shape"], m["want_cm"], m["text"], m["tramos"]
        segments, gap_cm, parts, leds_layout = m["segments"], m["gap_cm"], m["parts"], m["leds_layout"]
        n_cuts = parts * max(1, math.ceil(want_cm / parts / 100 / cut_m - 1e-6))
        if m["modules"]:                            # la tira que cabe en el recorrido de sus piezas
            n_cuts = max(1, math.floor(want_cm * ZIGZAG_RUN / 100 / cut_m + 1e-6))
        leds = n_cuts * cut
        pixels, real_m = leds // ppx, leds / per_m
        fin = _finish(settings, s.get("finish"), fin_default)
        if fin["straight_only"] and shape not in STRAIGHT:
            fin = basic
        prof_m = _profile_m(m, real_m, fin, settings)
        fin_m[fin["id"]] = fin_m.get(fin["id"], 0.0) + prof_m
        ctrl = int(_float(s.get("controller"), 0))
        row = {"index": i + 1, "shape": shape, "requested_cm": round(want_cm, 1),
               "length_cm": round(real_m * 100, 1), "leds": leds, "pixels": pixels,
               "layout_pixels": leds_layout, "segments": segments, "parts": parts, "gap_cm": gap_cm, "watts": round(real_m * st["watts_per_m"], 1),
               "tramos": [round(x, 1) for x in tramos], "finish": fin["id"], "finish_label": _label(fin, lang),
               "printed": fin["printed"], "letters": m["letters"], "text": text, "profile_cm": round(prof_m * 100, 1),
               "mount": m["mount"]}
        way, row["wire_m"] = _wire(s, settings["cables"])
        between = gap_cm / 100 * (segments - 1)
        if between and row["wire_m"] + between > settings["cables"]["max_cable_m"] + 1e-9:
            warn("wire_long", "La tira {n} suma {m} m de cable, contando el que une sus partes, y el máximo es {max} m: "
                 "acerca el controlador o acorta el cable entre partes",
                 n=i + 1, m=_fmt(round(row["wire_m"] + between, 2)), max=_fmt(settings["cables"]["max_cable_m"]))
        elif way and row["wire_m"] > settings["cables"]["max_cable_m"] + 1e-9:
            warn("wire_long", "La tira {n} necesita {m} m de cable hasta su controlador y el máximo es {max} m: "
                 "acerca el controlador o ponle uno más cerca",
                 n=i + 1, m=_fmt(row["wire_m"]), max=_fmt(settings["cables"]["max_cable_m"]))
        strips_out.append(_with_mounts(row, s, m, _grams(m, prof_m, fin, printing), printing))
        by_ctrl[ctrl if 0 <= ctrl < n_ctrl else 0].append(row)
        if fin["printed"]:
            _curve_warnings(warn, i + 1, m["curves"])
        strip_w = settings["board"]["max_amps_strip"] * volts
        if row["watts"] > strip_w + 1e-9:
            asked = math.ceil(row["watts"])
            warn("strip_power", "Tira {n}: toda en blanco pediría {watts} W y su salida da {max} W. El controlador "
                 "la limita sola: su blanco queda como mucho al {pct} % de su brillo",
                 n=i + 1, watts=_fmt(asked), max=_fmt(round(strip_w)), pct=int(100 * strip_w / asked))
        if real_m > settings["board"]["max_m_strip"] + 1e-9:
            warn("strip_length", "La tira {n} mide {m} m y cada una admite {max} m: hazla más corta o divídela en dos",
                 n=i + 1, m=_fmt(round(real_m, 2)), max=_fmt(settings["board"]["max_m_strip"]))
        if pixels > MAX_LEDS:
            warn("too_many_pixels", "La tira {n} tendría {pixels} puntos de luz: como mucho {max} por tira",
                 n=i + 1, pixels=pixels, max=MAX_LEDS)
        if segments > pixels:
            warn("segments", "La tira {n} tiene más partes ({segments}) que puntos de luz ({pixels})",
                 n=i + 1, segments=segments, pixels=pixels)
        if pixels != leds_layout and m["has_leds"]:
            warn("pixels_differ", "Tira {n}: con esta densidad tendrá {pixels} puntos de luz (en tu montaje, {layout}). "
                 "Cámbialo en «Mis tiras» al recibirla.", n=i + 1, pixels=pixels, layout=leds_layout)
    total_m = sum(fin_m.values())

    cb = settings["cables"]

    def fill(cart: _Cart, rows: list[dict], psu: dict | None, mic: bool) -> None:
        """Todo lo que lleva un controlador: sus tiras con su perfil, su fuente, la placa y los cables."""
        cart.add("strip:" + st["id"], _label(st, lang), "m", sum(r["length_cm"] for r in rows) / 100,
                 st["cost_per_m"], st["margin_pct"], st["price_per_m"], kind="strip", url=st.get("url"))
        _fill_profiles(cart, rows)
        if psu is not None:
            cart.add("psu:" + psu["id"], _label(psu, lang), "ud", 1, psu["cost"], psu["margin_pct"],
                     psu["price"], kind="psu", url=psu.get("url"))
        cart.add_part(settings["board"]["part"], 1, "board")
        cart.add_part(settings["board"]["mic_part"], int(mic), "mic")
        # Cable entre partes (gap_cm): metros de cable y conectores en cada unión
        joints, gap_m = 0, 0.0
        for r in rows:
            if r["gap_cm"] > 0:
                joints += r["segments"] - 1
                gap_m += r["gap_cm"] / 100 * (r["segments"] - 1)
        cart.add_part(cb["connector_part"], cb["connectors_per_strip"] * len(rows)
                      + cb.get("connectors_per_joint", 2) * joints, "cable")
        cart.add_part(cb["cable_part"], sum(r["wire_m"] for r in rows) + gap_m, "cable")
        cart.add_part(settings["labour"]["part"], settings["labour"]["per_strip"] * len(rows), "labour")

    # controladores: hasta `max_strips` tiras cada uno, y cada uno con su fuente
    max_strips = min(MAX_STRIPS, settings["board"]["max_strips"])
    max_w = settings["board"]["max_amps"] * volts
    strip_max_w = settings["board"]["max_amps_strip"] * volts
    psu_max_w = settings["board"]["max_psu_amps"] * volts
    max_m = settings["board"]["max_m"]
    controllers: list[dict] = []
    for c, rows in by_ctrl.items():
        mic = bool(settings["board"]["mic_part"] and c < len(ctrls) and isinstance(ctrls[c], dict)
                   and ctrls[c].get("mic") is True)
        chunks = [rows[k:k + max_strips] for k in range(0, len(rows), max_strips)] or [[]]
        if len(chunks) > 1:
            warn("board_split", "El controlador {n} lleva {k} tiras y cada uno admite {max}: se añaden {extra} más",
                 n=c + 1, k=len(rows), max=max_strips, extra=len(chunks) - 1)
        for chunk in chunks:
            n = len(controllers) + 1
            for r in chunk:
                r["controller"] = n
            if not chunk:
                warn("empty_board", "El controlador {n} no tiene tiras", n=n)
            metres = sum(r["length_cm"] for r in chunk) / 100
            # cada tira, como mucho lo que da su salida: el firmware la limita antes que el total
            watts = (sum(min(r["length_cm"] / 100 * st["watts_per_m"], strip_max_w) for r in chunk)
                     + settings["power"]["board_watts"])
            # % de brillo al que queda el blanco con todo encendido: lo que hace rl::powerScale en el ESP32
            led_w = watts - settings["power"]["board_watts"]
            room = min(FIRMWARE_WATTS, max_w) - IDLE_W_PER_PIXEL * sum(r["pixels"] for r in chunk)
            white = min(100, int(100 * room / led_w)) if led_w > 0 else 100
            needed = min(watts * (1 + settings["power"]["margin_pct"] / 100), max_w)
            if metres > max_m + 1e-9:
                warn("board_length", "El controlador {n} lleva {m} m de tira y cada uno admite {max} m: "
                     "pasa alguna tira a otro controlador", n=n, m=_fmt(round(metres, 2)), max=_fmt(max_m))
            elif white < WHITE_WARN_PCT:
                warn("power_limited", "Controlador {n}: con todo en blanco pediría {watts} W y la placa admite {max} W. "
                     "El controlador lo limita solo: el blanco con todo encendido queda al {pct} % de su brillo",
                     n=n, watts=_fmt(math.ceil(watts)), max=_fmt(round(max_w)),
                     pct=white)
            # la más pequeña que llega, y nunca mayor de lo que aguanta el jack de la placa
            psu = min((p for p in settings["psus"] if p["volts"] == volts and needed - 0.5 <= p["watts"] <= psu_max_w + 0.5),
                      key=lambda p: (p["watts"], p["cost"]), default=None)
            if psu is None:
                warn("no_psu", "Ninguna fuente de {volts} V del catálogo da los {watts} W del controlador {n} "
                     "sin pasar de los {max} W que admite la placa",
                     volts=_fmt(volts), watts=_fmt(round(needed)), n=n, max=_fmt(round(psu_max_w)))
            own_cart = _Cart(settings, lang)
            fill(own_cart, chunk, psu, mic)
            fill(cart, chunk, psu, mic)
            own_total = sum(line["total"] for line in own_cart.result())
            # Cada texto se desglosa aparte (decisión del usuario): lo que baja el precio al quitarlo
            # (sus letras, su tira LED, su cable y su preparación)
            texts = []
            for r in chunk:
                if r["shape"] == "text":
                    rest = _Cart(settings, lang)
                    fill(rest, [x for x in chunk if x is not r], psu, mic)
                    texts.append({"text": r["text"], "letters": r["letters"],
                                  "price": _r2(own_total - sum(line["total"] for line in rest.result()))})
            # Lo que cambia el precio con cada perfil respecto al impreso (decisión del usuario: «+X € que en 3D»)
            for k, r in enumerate(chunk):
                if r["shape"] not in STRAIGHT:
                    continue
                sums = {}
                for f in settings["finishes"]:
                    alt = {**r, "finish": f["id"], "printed": f["printed"],
                           "profile_cm": round(_profile_m({**r, "modules": 0}, r["length_cm"] / 100, f, settings) * 100, 1)}
                    alt["sleeves"] = covers({}, alt)
                    other = _Cart(settings, lang)
                    fill(other, chunk[:k] + [alt] + chunk[k + 1:], psu, mic)
                    sums[f["id"]] = sum(line["total"] for line in other.result())
                r["finish_diff"] = {f: _r2(v - sums[basic["id"]]) for f, v in sums.items()}
            count = {f["id"]: sum(r["finish"] == f["id"] and r["shape"] != "text" for r in chunk) for f in settings["finishes"]}
            controllers.append({"index": n, "strips": [r["index"] for r in chunk], "meters": round(metres, 3),
                                "watts": round(watts, 1), "needed_w": round(needed, 1), "max_w": round(max_w, 1),
                                "max_m": max_m, "mic": mic, "texts": texts,
                                "wire_m": round(sum(r["wire_m"] for r in chunk), 1),
                                "amps": round(watts / volts, 2), "psu": psu["id"] if psu else None,
                                "psu_watts": psu["watts"] if psu else None,
                                "psu_label": _label(psu, lang) if psu else None,
                                "profiles": [{"id": f["id"], "label": _label(f, lang), "qty": count[f["id"]]}
                                             for f in settings["finishes"] if count[f["id"]]],
                                "mounts": _public_mounts(chunk, printing, lang),
                                "sleeves": sum(r["sleeves"] for r in chunk),
                                "price": _r2(own_total)})
    boards = len(controllers)
    if boards > MAX_BOARDS:
        warn("too_many_boards", "Hacen falta {boards} controladores y Mixlight usa como mucho {max} a la vez",
             boards=boards, max=MAX_BOARDS)
    for key in settings["order_parts"]:
        cart.add_part(key, 1, "order")

    lines = cart.result()
    tot = _totals(lines)
    extras = [{"label": line["label"], "price": line["total"]} for line in lines if line["kind"] == "order"]
    # Los céntimos que se pierden al redondear por separado, al último: la suma es siempre el total
    controllers[-1]["price"] = _r2(tot["total"] - sum(e["price"] for e in extras)
                                   - sum(c["price"] for c in controllers[:-1]))
    for c in controllers:                               # el controlador sin sus textos
        c["base_price"] = _r2(c["price"] - sum(t["price"] for t in c["texts"]))
    used = [f for f in settings["finishes"] if f["id"] in fin_m]
    return {
        "currency": settings["currency"], "vat_pct": settings["vat_pct"],
        "choices": {"strip_type": st["id"], "finish": fin_default["id"]},
        "strip_type": {"id": st["id"], "label": _label(st, lang), "leds_per_m": per_m,
                       "pixels_per_m": per_m / ppx, "cut_cm": round(cut_m * 100, 2), "volts": volts},
        "finish": {"id": "+".join(f["id"] for f in used), "label": " + ".join(_label(f, lang) for f in used)},
        "strips": strips_out, "controllers": controllers, "extras": extras,
        "boards": boards,
        "meters": round(total_m, 3), "pixels": sum(s["pixels"] for s in strips_out),
        "power": {"watts": round(sum(c["watts"] for c in controllers), 1), "volts": volts},
        "printing": {"meters": round(sum(m for f, m in fin_m.items() if _finish(settings, f, basic)["printed"]), 3),
                     "grams": round(sum(r["grams"] for r in strips_out), 1),
                     "cost": _r2(sum(r["grams"] for r in strips_out) * per_g)},
        "lines": lines, "totals": tot, "warnings": warnings,
    }


def _fmt(v: float) -> str:
    return str(int(v)) if float(v).is_integer() else f"{v:g}"


PUBLIC_STRIP = ("index", "shape", "length_cm", "pixels", "controller", "finish", "finish_diff")
PUBLIC_CONTROLLER = ("index", "strips", "meters", "max_m", "wire_m", "watts", "max_w", "psu_watts", "profiles", "mounts", "sleeves", "mic", "texts",
                     "base_price", "price")


def public_density(leds_per_m: float, lang: str | None = None) -> str:
    """Densidad para el cliente, sin el tipo de tira ni la tensión (pedido del usuario: nada técnico)."""
    from . import i18n
    en = (lang or i18n.current()) == "en"
    return f"{_fmt(leds_per_m)} {'LEDs/m' if en else 'LED/m'}"


def public_view(result: dict) -> dict:
    """Lo que ve el cliente (decisión del usuario): solo el precio final de cada controlador, con su
    fuente, sus tiras y sus perfiles, el de cada texto y el envío. Ni artículos, ni precios por metro, ni costes."""
    out = {k: result[k] for k in ("currency", "vat_pct", "strip_type", "finish", "boards", "meters", "pixels",
                                  "warnings", "only_profiles") if k in result}
    if "strip_type" in out:                         # sin datos técnicos (tipo de chip, tensión)
        out["strip_type"] = {**out["strip_type"], "label": public_density(out["strip_type"]["leds_per_m"])}
    out["strips"] = [{k: s[k] for k in PUBLIC_STRIP if k in s} for s in result.get("strips", [])]
    out["controllers"] = [{k: c[k] for k in PUBLIC_CONTROLLER if k in c} for c in result.get("controllers", [])]
    out["items"] = [dict(x) for x in result.get("items", [])]          # solo perfiles: no hay controladores
    out["extras"] = [dict(e) for e in result.get("extras", [])]
    out["total"] = result["totals"]["total"]
    out["over_limit"] = [w["code"] for w in result.get("warnings", []) if w["code"] in OVER_LIMIT]
    # Líneas sin IVA y el IVA aparte (decisión del usuario, 23 diciembre 2026). `amount` = sin IVA; el céntimo
    # del redondeo va a la primera línea, así las líneas suman el subtotal y subtotal + IVA = total
    vat = 1 + result.get("vat_pct", 0.0) / 100
    for s in out["strips"]:                         # diferencia de cada perfil con el impreso, también sin IVA
        if "finish_diff" in s:
            s["finish_diff"] = {k: _r2(v / vat) for k, v in s["finish_diff"].items()}
    out["subtotal"] = _r2(out["total"] / vat)
    out["vat"] = _r2(out["total"] - out["subtotal"])
    rows = []
    for c in out["controllers"]:
        c["texts"] = [dict(t) for t in c.get("texts", [])]
        rows += [(c, c.get("base_price", c.get("price", 0.0)))] + [(t, t["price"]) for t in c["texts"]]
    rows += [(x, x["price"]) for x in out["items"] + out["extras"]]
    for row, price in rows:
        row["amount"] = _r2(price / vat)
    if rows:
        rows[0][0]["amount"] = _r2(out["subtotal"] - sum(r["amount"] for r, _p in rows[1:]))
    return out


def public_options(settings: dict, lang: str = "es") -> dict:
    """Opciones del configurador (sin costes): densidades y perfiles. Sin precios: el cliente solo ve el final."""
    return {
        "currency": settings["currency"], "vat_pct": settings["vat_pct"],
        "strip_types": [{"id": t["id"], "label": public_density(t["leds_per_m"], lang), "leds_per_m": t["leds_per_m"],
                         "pixels_per_m": t["leds_per_m"] / t["leds_per_pixel"], "default": bool(t.get("default"))}
                        for t in settings["strip_types"]],
        "finishes": [{"id": f["id"], "label": _label(f, lang), "printed": f["printed"],
                      "straight_only": f["straight_only"]}
                     for f in settings["finishes"]],
        "mounts": [{"id": k, "label": m[lang == "en"]} for k, m in MOUNTS.items()],
        "max_strips_per_board": min(MAX_STRIPS, settings["board"]["max_strips"]),
        "cable": {"max_m": settings["cables"]["max_cable_m"], "spare_pct": settings["cables"]["cable_spare_pct"]},
        "mic": bool(settings["board"]["mic_part"]),
        "only_profiles": printed_finish(settings) is not None,
    }
