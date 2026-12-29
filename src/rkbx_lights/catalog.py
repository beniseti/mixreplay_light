"""Catálogo automático de lo que sabe hacer Mixlight (CLAUDE.md §19).

Todo sale de los datos reales del complemento: efectos y parámetros por defecto
(:class:`~rkbx_lights.config.LightsConfig`), reglas por papel de sección (``show.DEFAULT_RULES``),
papeles (``structure.ROLES``), formas y límites del montaje (``layout``) y qué efectos son de fondo
o siguen el beat (``engine.BACKGROUND_FX`` / ``BEAT_FX``). Lo único escrito a mano son las
descripciones legibles (abajo); un test falla si un efecto, papel, regla o forma no tiene la suya,
así el catálogo se mantiene solo.

La web del servidor no importa este paquete: lee el JSON que genera
``python cloud/tools/make_mixlight_catalog.py`` (un test comprueba que coincide).
"""

from __future__ import annotations

import copy
import json
import re
from pathlib import Path

from rkbx_practice.ui.i18n import language, tr

from . import layout as lay
from .config import LightsConfig
from .engine import BACKGROUND_FX, BEAT_FX
from .show import DEFAULT_RULES, MIN_BLACKOUT_BEATS
from .structure import ROLE_NAMES_ES, ROLES

CATALOG_VERSION = 1
# Montaje de ejemplo (una discoteca): lo que ve en la web quien no tiene un montaje guardado.
EXAMPLE_LAYOUT_FILE = Path(__file__).resolve().parent / "web" / "example_layout.json"

# ------------------------------------------------------------ descripciones (es / en)
EFFECTS: dict[str, dict[str, str]] = {
    "color": {"name_es": "Color fijo", "name_en": "Solid colour",
              "es": "Todas las zonas de un color. Sirve de base para los demás.",
              "en": "Every zone in one colour. A base for the others."},
    "off": {"name_es": "Apagón", "name_en": "Blackout",
            "es": "Apaga las zonas con un fundido corto. Se usa justo antes de un drop.",
            "en": "Turns the zones off with a short fade. Used just before a drop."},
    "pulse": {"name_es": "Latido", "name_en": "Pulse",
              "es": "Un golpe de luz en cada beat que se apaga hasta el siguiente. Puede latir solo una parte de "
                    "las tiras, elegidas al azar en cada beat.",
              "en": "A hit of light on every beat that fades out before the next one. It can pulse just some of "
                    "the strips, picked at random on each beat."},
    "breathe": {"name_es": "Respiración", "name_en": "Breathe",
                "es": "Sube y baja despacio, sin seguir el beat. Para momentos tranquilos.",
                "en": "Rises and falls slowly, off the beat. For quiet passages."},
    "alternate": {"name_es": "Alterno", "name_en": "Alternate",
                  "es": "Dos mitades se turnan en cada beat, con dos colores: zonas pares e impares, la mitad de "
                        "las tiras de cada controlador o la mitad izquierda y derecha de la sala.",
                  "en": "Two halves take turns on every beat, in two colours: odd and even zones, half of each "
                        "controller's strips, or the left and right halves of the room."},
    "chase": {"name_es": "Persecución", "name_en": "Chase",
              "es": "Una luz recorre las zonas, un paso por beat: de izquierda a derecha de la sala, por las tiras "
                    "de cada controlador o dentro de cada tira (en un círculo o un arco, da vueltas).",
              "en": "A light runs through the zones, one step per beat: left to right across the room, through "
                    "each controller's strips or within each strip (round and round on a circle or an arc)."},
    "wave": {"name_es": "Ola", "name_en": "Wave",
             "es": "Una ola de color cruza la sala; da una vuelta cada pocos beats.",
             "en": "A wave of colour crosses the room, once every few beats."},
    "twinkle": {"name_es": "Destellos", "name_en": "Twinkle",
                "es": "Puntos que se encienden al azar cada medio beat, con el resto apagado.",
                "en": "Random points light up every half beat, with everything else off."},
    "flash": {"name_es": "Flash", "name_en": "Flash",
              "es": "Un destello corto que se apaga solo y deja el efecto de fondo.",
              "en": "A short flash that fades by itself, back to the background effect."},
    "strobe": {"name_es": "Estroboscopio", "name_en": "Strobe",
               "es": "Parpadeo rápido a la frecuencia indicada durante un tiempo.",
               "en": "Fast flicker at the given rate for a set time."},
    "rainbow": {"name_es": "Arcoíris", "name_en": "Rainbow",
                "es": "Recorre todos los colores a lo largo de las tiras.",
                "en": "Cycles through every colour along the strips."},
    "build": {"name_es": "Subida", "name_en": "Build-up",
              "es": "Tensión creciente: se encienden más luces y el parpadeo se acelera hasta el final.",
              "en": "Rising tension: more lights come on and the flicker speeds up until the end."},
    "build_light": {"name_es": "Subida suave", "name_en": "Soft build-up",
                    "es": "Subida más tenue: se encienden trozos al azar que van llenando las tiras hasta más o menos la mitad.",
                    "en": "A gentler build-up: random pieces light up and fill the strips to about half."},
    "follow": {"name_es": "Persecución propia", "name_en": "Follow",
               "es": "Una luz con estela da vueltas por cada tira a velocidad constante, acelera al final sin llegar "
                     "a parpadear y acaba en un strobe. Para el final de algunas subidas; con el strobe y la "
                     "aceleración a 0, vueltas lentas para las partes tranquilas.",
               "en": "A light with a trail circles each strip at a steady speed, speeds up at the end without "
                     "flickering and ends in a strobe. For the end of some build-ups; with strobe and speed-up "
                     "at 0, slow laps for quiet parts."},
    "melody": {"name_es": "Melodía", "name_en": "Melody",
               "es": "El brillo sube y baja con la melodía del tema. Para los breakdowns y los drops con melodía.",
               "en": "Brightness rises and falls with the track's melody. For breakdowns and melodic drops."},
    "kicks": {"name_es": "Golpes del tema", "name_en": "Track's hits",
              "es": "La luz salta en los golpes que se oyen, no en cada beat. Para ritmos rotos y drops con riff.",
              "en": "Light jumps on the hits you hear rather than on every beat. For broken rhythms and riff drops."},
    "roll": {"name_es": "Redoble", "name_en": "Drum roll",
             "es": "Da los mismos golpes que el redoble del tema, cada vez con más luces. Antes de un drop.",
             "en": "Plays the same strokes as the track's drum roll, with more and more lights. Before a drop."},
    "rise": {"name_es": "Cierre", "name_en": "Closing in",
             "es": "La luz entra por las dos puntas de cada tira y se cierra en el centro. Avanza en cada beat, y lo "
                   "que suena la empuja. Para las subidas antes de un drop.",
             "en": "Light comes in from both ends of each strip and closes in the middle. It moves on every beat, and "
                   "what plays pushes it further. For build-ups before a drop."},
    "prebuild": {"name_es": "Carga", "name_en": "Charge",
                 "es": "Las luces se van encendiendo una a una al azar hasta llenarlo todo. Para subidas largas que montes a mano.",
                 "en": "Lights switch on one by one at random until everything is lit. For long build-ups you set up by hand."},
}

PARAMS: dict[str, dict[str, str]] = {
    "color": {"es": "color", "en": "colour"},
    "color2": {"es": "segundo color", "en": "second colour"},
    "bpm": {"es": "tempo", "en": "tempo"},
    "punch": {"es": "arranque fuerte (beats)", "en": "strong start (beats)"},
    "beats": {"es": "beats por vuelta", "en": "beats per cycle"},
    "dur_ms": {"es": "duración (ms)", "en": "duration (ms)"},
    "hz": {"es": "parpadeos por segundo", "en": "flashes per second"},
    "period_ms": {"es": "periodo (ms)", "en": "period (ms)"},
    "density": {"es": "densidad", "en": "density"},
    "floor": {"es": "brillo mínimo", "en": "minimum brightness"},
    "speed": {"es": "velocidad", "en": "speed"},
    "zones": {"es": "zonas", "en": "zones"},
    "scope": {"es": "recorrido (sala, controlador o tira)", "en": "path (room, controller or strip)"},
    "split": {"es": "mitades (zonas, controlador o sala)", "en": "halves (zones, controller or room)"},
    "max_pct": {"es": "luces encendidas como mucho (%)", "en": "most lights on at once (%)"},
    "strips_pct": {"es": "tiras que laten (%)", "en": "strips that pulse (%)"},
    "end_beats": {"es": "beats por vuelta al final (nunca tan rápido que parpadee)",
                  "en": "beats per lap at the end (never so fast it flickers)"},
    "accel_beats": {"es": "beats del final en que acelera (0 = siempre igual)",
                    "en": "beats at the end spent speeding up (0 = constant)"},
    "strobe_beats": {"es": "strobe final (beats)", "en": "final strobe (beats)"},
    "start_pct": {"es": "avance al empezar (%)", "en": "progress at the start (%)"},
    "end_pct": {"es": "avance al acabar (%)", "en": "progress at the end (%)"},
    "levels": {"es": "dibujo sacado del tema", "en": "pattern taken from the track"},
}

# Valores especiales de los parámetros
SPECIAL_VALUES: dict[str, dict[str, str]] = {
    "live": {"es": "el BPM real del deck que suena", "en": "the live BPM of the playing deck"},
    "until_next": {"es": "hasta la siguiente sección", "en": "until the next section"},
    "track": {"es": "lo que suena en ese trozo del tema", "en": "what plays in that part of the track"},
    "$primary": {"es": "color principal del tema (sale de su tonalidad)",
                 "en": "the track's main colour (from its key)"},
    "$secondary": {"es": "segundo color del tema", "en": "the track's second colour"},
    "$accent": {"es": "color de acento del tema", "en": "the track's accent colour"},
}

ROLE_INFO: dict[str, dict[str, str]] = {
    "intro": {"en_name": "Intro", "es": "Principio del tema, sin el bombo a pleno.",
              "en": "Start of the track, before the kick is at full level."},
    "groove": {"en_name": "Groove", "es": "El bombo suena al nivel normal del tema.",
               "en": "The kick plays at the track's normal level."},
    "peak": {"en_name": "Peak", "es": "Groove con mucha energía (graves y agudos altos, o frase Chorus).",
             "en": "High-energy groove (strong lows and highs, or a Chorus phrase)."},
    "breakdown": {"en_name": "Breakdown", "es": "Sin graves o casi, sin una subida clara.",
                  "en": "No lows or almost none, with no clear rise."},
    "buildup": {"en_name": "Build-up", "es": "Sin graves pero con medios y agudos subiendo, o frase Up.",
                "en": "No lows, but mids and highs rising, or an Up phrase."},
    "drop": {"en_name": "Drop", "es": "Vuelven los graves fuertes tras una subida o un breakdown.",
             "en": "Strong lows return after a build-up or a breakdown."},
    "outro": {"en_name": "Outro", "es": "Final del tema, bajando.", "en": "End of the track, winding down."},
}

# Reglas de cada papel (claves de DEFAULT_RULES) y momentos especiales
ROLE_RULES: dict[str, list[str]] = {
    "intro": ["intro"],
    "groove": ["groove"],
    "peak": ["peak_soft", "peak_medium", "peak_hard"],
    "breakdown": ["melody", "breakdown"],
    "buildup": ["buildup", "buildup_light", "prebuild", "pre_drop", "roll"],
    "drop": ["blackout", "drop_hit", "drop_soft", "drop_medium", "drop_hard"],
    "outro": ["outro"],
}
MOMENTS: dict[str, dict] = {
    "hits": {"rules": ["hit_blackout", "hit"],
             "name_es": "Golpes", "name_en": "Hits",
             "es": "Golpes sueltos del tema (bombos aislados o golpes de medios y agudos): apagón el beat antes, un destello en cada golpe y luego "
                   "vuelve el efecto que había.",
             "en": "Single hits in the track (lone kicks or stabs): blackout the beat before, a flash on each hit, then the "
                   "previous effect comes back."},
    "broken": {"rules": ["broken"],
               "name_es": "Ritmo roto", "name_en": "Broken rhythm",
               "es": "Cuando el bombo deja de ir en cada beat y hace un ritmo propio, la luz salta en sus golpes, con los colores del "
                     "efecto que tocaba.",
               "en": "When the kick stops landing on every beat and plays a rhythm of its own, light jumps on its hits, in the "
                     "colours of the effect for that part."},
    "drop_style": {"rules": ["style_kick", "style_riff", "style_offbeat", "style_clap", "style_melody"],
                   "name_es": "Estilo del drop", "name_en": "Drop style",
                   "es": "Cada drop lleva el efecto de lo que suena en él: solo bombo, un riff, el contratiempo, la caja o "
                         "una melodía. La luz cambia cuando entra algo nuevo, y dos drops que suenan parecido llevan el "
                         "mismo efecto con los colores al revés.",
                   "en": "Each drop gets the effect of what plays in it: kick only, a riff, the off-beat, the clap or a "
                         "melody. The lights change when something new comes in, and two drops that sound alike get the same "
                         "effect with the colours swapped."},
    "minidrop": {"rules": ["mini_blackout", "mini_fill", "mini_roll", "mini_drop"],
                 "name_es": "Minidrop", "name_en": "Mini-drop",
                 "es": "Dentro de una parte con bombo, el bombo desaparece de 2 a 7 beats y vuelve al empezar un compás. "
                       "Si no suena casi nada, apagón; si sigue la melodía, las luces se van llenando; si hay un "
                       "redoble, destellan con él. Al volver, otro efecto.",
                 "en": "Within a part with a kick, the kick drops out for 2 to 7 beats and comes back on a bar. If "
                       "almost nothing is playing, blackout; if the melody carries on, the lights fill up; if "
                       "there is a roll, they strobe with it. A different effect when the kick returns."},
}

RULES: dict[str, dict[str, str]] = {
    "intro": {"es": "Intro", "en": "Intro"},
    "groove": {"es": "Groove", "en": "Groove"},
    "peak_soft": {"es": "Pico suave", "en": "Soft peak"},
    "peak_medium": {"es": "Pico medio", "en": "Medium peak"},
    "peak_hard": {"es": "Pico fuerte", "en": "Hard peak"},
    "breakdown": {"es": "Breakdown sin melodía marcada", "en": "Breakdown without a clear melody"},
    "melody": {"es": "Breakdown con melodía", "en": "Breakdown with a melody"},
    "roll": {"es": "Redoble antes del drop", "en": "Drum roll before the drop"},
    "broken": {"es": "Golpes de un ritmo roto", "en": "Hits of a broken rhythm"},
    "buildup": {"es": "Subida", "en": "Build-up"},
    "prebuild": {"es": "Varias subidas seguidas", "en": "Several build-ups in a row"},
    "pre_drop": {"es": "Último compás antes del apagón", "en": "Last bar before the blackout"},
    "blackout": {"es": "Apagón antes del drop", "en": "Blackout before the drop"},
    "drop_hit": {"es": "Golpe al entrar el drop", "en": "Hit as the drop lands"},
    "drop_soft": {"es": "Drop suave", "en": "Soft drop"},
    "drop_medium": {"es": "Drop medio", "en": "Medium drop"},
    "drop_hard": {"es": "Drop fuerte", "en": "Hard drop"},
    "style_kick": {"es": "Drop de solo bombo", "en": "Kick-only drop"},
    "style_riff": {"es": "Drop con riff", "en": "Drop with a riff"},
    "style_offbeat": {"es": "Drop a contratiempo", "en": "Off-beat drop"},
    "style_clap": {"es": "Drop con la caja marcada", "en": "Drop led by the clap"},
    "style_melody": {"es": "Drop con melodía", "en": "Drop with a melody"},
    "mini_blackout": {"es": "Hueco sin bombo", "en": "Gap with no kick"},
    "mini_fill": {"es": "Hueco sin bombo con melodía", "en": "Gap with no kick, melody playing"},
    "mini_roll": {"es": "Hueco sin bombo con redoble", "en": "Gap with no kick, drum roll"},
    "mini_drop": {"es": "Vuelta del bombo", "en": "Kick returns"},
    "buildup_light": {"es": "Subida sin drop", "en": "Build-up without a drop"},
    "hit_blackout": {"es": "Apagón antes de los golpes", "en": "Blackout before the hits"},
    "hit": {"es": "Golpe", "en": "Hit"},
    "outro": {"es": "Outro", "en": "Outro"},
}

SHAPES: dict[str, dict[str, str]] = {
    "line": {"name_es": "Recta", "name_en": "Straight", "es": "Tira recta.", "en": "A straight strip."},
    "arc": {"name_es": "Arco", "name_en": "Arc", "es": "Curvada; los grados del arco se eligen.",
            "en": "Curved; you choose the angle of the arc."},
    "circle": {"name_es": "Círculo", "name_en": "Circle", "es": "Un anillo cerrado.", "en": "A closed ring."},
    "corner": {"name_es": "Esquina", "name_en": "Corner", "es": "Dobla en un punto (en L o con otro ángulo).",
               "en": "Bends at one point (an L or another angle)."},
    "rect": {"name_es": "Marco", "name_en": "Frame", "es": "Rectángulo cerrado con la proporción que se elija.",
             "en": "A closed rectangle with the proportions you choose."},
    "vline": {"name_es": "Vertical", "name_en": "Vertical", "es": "Tira de pie, en vertical (columna o tótem): sube desde su altura.",
              "en": "A strip standing upright (a column or totem): it rises from its height."},
    "zigzag": {"name_es": "Zigzag", "name_en": "Zigzag", "es": "Una ola suave, con piezas curvas que se alternan a un lado y al otro.",
               "en": "A gentle wave, made of curved pieces that alternate from side to side."},
    "text": {"name_es": "Texto", "name_en": "Text", "es": "Letras LED de pie, una pieza impresa por letra; cada letra puede ser una zona o todo el texto una.",
             "en": "Upright LED letters, one printed piece per letter; each letter can be a zone, or the whole text one."},
}

MODULES: list[dict[str, str]] = [
    {"id": "vista-previa", "path": "vista-previa/", "name_es": "Vista previa", "name_en": "Preview",
     "es": "Las luces de tu montaje con una sesión grabada.",
     "en": "Your setup's lights with a recorded session."},
    {"id": "escenario", "path": "escenario/", "name_es": "Configurador", "name_en": "Configurator",
     "es": "Coloca las tiras en la sala, vista desde arriba, con su forma y su sentido.",
     "en": "Place the strips in the room, seen from above, with their shape and direction."},
    {"id": "tiras", "path": "tiras/", "name_es": "Mis tiras", "name_en": "My strips",
     "es": "Placas, tiras, puntos de luz, partes de cada tira y pin del ESP32.",
     "en": "Boards, strips, light points, parts of each strip and ESP32 pin."},
    {"id": "efectos", "path": "efectos/", "name_es": "Efectos", "name_en": "Effects",
     "es": "Los efectos de cada tema, por compás, sobre su estructura.",
     "en": "Each track's effects, bar by bar, on top of its structure."},
]


# ------------------------------------------------------------ catálogo
def _rule_variants(value) -> list[dict]:
    items = value if isinstance(value, list) else [value]
    out = []
    for v in items:
        d = {"fx": v.get("fx"), "params": copy.deepcopy(v.get("params", {}))}
        if "beats" in v:
            d["beats"] = v["beats"]
        out.append(d)
    return out


def _all_rule_effects() -> set[str]:
    return {v["fx"] for value in DEFAULT_RULES.values() for v in _rule_variants(value) if v["fx"]}


def effect_ids() -> list[str]:
    """Efectos del catálogo: los de config y los que usan las reglas (sin repetir, en orden)."""
    cfg = LightsConfig()
    ids = list(cfg.effects)
    for extra in (cfg.fallback.get("fx"), cfg.idle.get("fx"), *sorted(_all_rule_effects())):
        if extra and extra not in ids:
            ids.append(extra)
    return ids


# Partes de un tema como las nombra el generador (show.py), sin lo que va detrás: «Drop medio (Chorus)»
PART_NAMES = ("Subida", "Apagón", "Pre-drop", "Drop suave", "Drop medio", "Drop fuerte", "Pico suave", "Pico medio",
              "Pico fuerte", "Minidrop", "Breakdown", "Golpe", "Golpes", "Intro", "Groove", "Outro", "Volumen bajo",
              "Reposo", "Efecto básico")


def event_name(label: str | None) -> str:
    """Nombre corto de una parte del tema para la ventana, en su idioma: «Subida (Up) · carga» → «Subida».
    Lo que ha escrito el usuario se deja como está."""
    short = re.split(r" \(| · ", label or "", maxsplit=1)[0]
    return tr(short) if short in PART_NAMES else (label or "")


def effect_name(fx: str | None) -> str:
    """«Cierre» en lugar de «rise»."""
    info = EFFECTS.get(fx or "")
    return info["name_en" if language() == "en" else "name_es"] if info else (fx or "")


def build_catalog() -> dict:
    cfg = LightsConfig()
    effects = []
    for fx in effect_ids():
        info = EFFECTS.get(fx, {})
        effects.append({
            "id": fx,
            "name": {"es": info.get("name_es", fx), "en": info.get("name_en", fx)},
            "description": {"es": info.get("es", ""), "en": info.get("en", "")},
            "params": copy.deepcopy(cfg.effects.get(fx, {})),
            "background": fx in BACKGROUND_FX,
            "beat": fx in BEAT_FX,
        })
    roles = []
    for role in ROLES:
        info = ROLE_INFO.get(role, {})
        roles.append({"id": role, "name": {"es": ROLE_NAMES_ES.get(role, role), "en": info.get("en_name", role)},
                      "description": {"es": info.get("es", ""), "en": info.get("en", "")},
                      "rules": list(ROLE_RULES.get(role, []))})
    moments = [{"id": k, "name": {"es": v["name_es"], "en": v["name_en"]},
                "description": {"es": v["es"], "en": v["en"]}, "rules": list(v["rules"])}
               for k, v in MOMENTS.items()]
    return {
        "version": CATALOG_VERSION,
        "effects": effects,
        "params": {k: dict(v) for k, v in PARAMS.items()},
        "special_values": {k: dict(v) for k, v in SPECIAL_VALUES.items()},
        "roles": roles,
        "moments": moments,
        "rules": {k: {"name": dict(RULES.get(k, {"es": k, "en": k})), "variants": _rule_variants(v)}
                  for k, v in DEFAULT_RULES.items()},
        "fallback": copy.deepcopy(cfg.fallback),
        "idle": copy.deepcopy(cfg.idle),
        "min_blackout_beats": MIN_BLACKOUT_BEATS,
        "shapes": [{"id": s, "name": {"es": SHAPES.get(s, {}).get("name_es", s), "en": SHAPES.get(s, {}).get("name_en", s)},
                    "description": {"es": SHAPES.get(s, {}).get("es", ""), "en": SHAPES.get(s, {}).get("en", "")},
                    **({"bend": lay.DEFAULT_BEND[s]} if s in lay.DEFAULT_BEND else {})}
                   for s in lay.SHAPES],
        "object_kinds": list(lay.OBJECT_KINDS),
        "limits": {
            "boards": lay.MAX_BOARDS,
            "strips_per_board": lay.MAX_STRIPS,
            "strips": lay.MAX_TOTAL_STRIPS,
            "segments_per_strip": lay.MAX_SEGMENTS,
            "zones": lay.MAX_ZONES,
            "pixels_per_strip": lay.MAX_LEDS,
            "objects": 64,
        },
        "pins": {"safe": list(lay.SAFE_PINS), "default": list(lay.CHANNEL_PINS)},
        "default_stage": {"width_m": lay.DEFAULT_STAGE[0], "depth_m": lay.DEFAULT_STAGE[1]},
        "cm_per_pixel": lay.CM_PER_LED,
        "default_layout": json.loads(EXAMPLE_LAYOUT_FILE.read_text(encoding="utf-8")),
        "modules": [dict(m) for m in MODULES],
    }
