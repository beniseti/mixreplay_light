"""Archivo de eventos de luces por tema (editable a mano) y su generación automática.

Formato (`data/lights/<track_id>.json`):

```json
{
  "format_version": 1,
  "track_id": "123",
  "title": "Artista - Título",
  "events": [
    {"beat": 65,  "label": "Chorus", "source": "phrase", "fx": "strobe", "params": {"dur_ms": 1000}},
    {"beat": 129, "label": "drop",   "source": "energy", "fx": "flash",  "params": {"color": "blanco", "dur_ms": 200}},
    {"beat": 193, "label": "Down",   "source": "phrase", "fx": null}
  ]
}
```

- `beat` es el índice de beat de la rejilla de Rekordbox (1-based): sigue cuadrando con cambios
  de pitch.
- `fx: null` = el evento existe (se ve en el editor) pero no envía nada.
- `source`: `phrase` (frase de Rekordbox), `energy` (cambio de energía) o `manual`.
- Los eventos `manual` (añadidos o cambiados a mano en el editor) nunca se borran al regenerar
  desde el análisis (pedido del usuario): solo se quitan a mano.
"""

from __future__ import annotations

import bisect
import json
from dataclasses import asdict, dataclass, field
from pathlib import Path

from .analysis import TrackAnalysis
from .commands import LightCommand
from .drops import STYLE_NAMES_ES, drop_parts, melody_kick_levels, riff_levels
from .patterns import (CHUNK_BEATS, MELODY_SWING, PATTERN_FX, kick_levels, melody_levels, melody_swing,
                       rise_levels, roll_rates)

FORMAT_VERSION = 23  # 23: subidas con un solo efecto que se cierra hacia el centro y sigue el tema · 22: un efecto para cada estilo de drop y la luz cambia cuando cambia el sonido · 21: breakdowns que siguen la melodía, redobles con los golpes del tema y luz en los golpes de verdad en ritmos rotos · 20: análisis por el bombo de verdad (bandas en su orden), huecos con relleno o redoble, brillo según el volumen y bombos sueltos · 19: los breakdowns alternan de verdad destellos y «follow» lento · 18: el «follow» del pre-drop usa el color del drop y dura 3 compases; antes de un drop suave, sin pre-drop · 17: color muy tenue en los tramos de volumen muy bajo · 16: breakdowns alternan destellos y «follow» lento · 15: «follow» a velocidad constante, acelera al final y strobe · 14: pre-drop alterna strobe y «follow» · 13: Chorus seguidos con un solo efecto (mínimo 32 compases) y sin efectos repetidos · 12: strobe 3 beats + apagón 1, drops que empiezan fuerte (punch), build de trozos y subida suave · 11: golpes sueltos (apagón → destello) · 10: drops con «floor: 0» (oscuridad → luz) · 9: prebuild solo con Up → Up → drop · 8: apagón de 3 beats · 7: subidas encadenadas (prebuild) · 6: minidrops · 2: estructura · 3: apagón + drop en movimiento · 4: siempre en movimiento · 5: paleta por tema e intensidad de drops


@dataclass
class LightEvent:
    beat: int                          # beat de la rejilla (1-based); con fracción solo en subescenas
    label: str = ""
    source: str = "manual"
    fx: str | None = None
    params: dict = field(default_factory=dict)

    def command(self) -> LightCommand | None:
        return LightCommand(self.fx, dict(self.params)) if self.fx else None


# --- Subescenas (pedido del usuario, diciembre 2026: «secuencias más complejas que combinen efectos,
# que se puedan crear como una subescena para el trozo que elijamos») ---------------------------
# Una subescena son capas de efectos, cada una en sus zonas (`zones`, como en cualquier comando),
# con eventos en beats relativos (`at`, 0 = inicio; admite fracciones: 0.5 = medio beat). Dura
# `length_beats` y se repite. Un «clip» la coloca en un trozo del tema [start, end) en beats de la
# rejilla (1-based, como los eventos): dentro del trozo sustituye a los eventos automáticos
# (frases/energía); los añadidos a mano siguen. Al acabar el trozo se reenvía el efecto de fondo
# que tocaba. Cada zona guarda su efecto en el ESP32, así las capas en zonas distintas se combinan
# sin cambiar el firmware.
@dataclass
class SceneStep:
    at: float                          # beat dentro de la subescena (0-based)
    fx: str | None = None
    params: dict = field(default_factory=dict)


@dataclass
class SceneLayer:
    name: str = ""
    zones: str = "all"
    steps: list[SceneStep] = field(default_factory=list)


@dataclass
class Scene:
    id: str
    name: str = ""
    length_beats: float = 16.0
    layers: list[SceneLayer] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {"id": self.id, "name": self.name, "length_beats": self.length_beats,
                "layers": [{"name": ly.name, "zones": ly.zones,
                            "steps": [_num_dict(asdict(st), "at") for st in sorted(ly.steps, key=lambda x: x.at)]}
                           for ly in self.layers]}

    @classmethod
    def from_dict(cls, d: dict) -> "Scene":
        layers = [SceneLayer(str(ly.get("name") or ""), str(ly.get("zones") or "all"),
                             [SceneStep(float(st.get("at", 0)), st.get("fx") or None, dict(st.get("params") or {}))
                              for st in ly.get("steps") or []])
                  for ly in d.get("layers") or []]
        length = float(d.get("length_beats") or 16)
        return cls(str(d["id"]), str(d.get("name") or d["id"]), max(0.25, min(length, 1024.0)), layers)


@dataclass
class SceneClip:
    scene: str                         # id de la subescena
    start: int                         # primer beat (1-based)
    end: int                           # beat donde acaba (no incluido)
    label: str = ""


def _num_dict(d: dict, key: str) -> dict:
    v = d.get(key)
    if isinstance(v, float) and v.is_integer():
        d[key] = int(v)
    return d


@dataclass
class LightShow:
    track_id: str
    title: str = ""
    events: list[LightEvent] = field(default_factory=list)
    format_version: int = FORMAT_VERSION
    scenes: list[Scene] = field(default_factory=list)
    clips: list[SceneClip] = field(default_factory=list)
    mode: str = "energia"              # estilo con el que se generó ("energia" o "ambiente")

    @property
    def outdated(self) -> bool:
        """Generado con una versión anterior: se regenera (los eventos a mano se conservan)."""
        return self.format_version < FORMAT_VERSION

    def stale(self, mode: str = "energia") -> bool:
        """Hay que regenerarlo: versión anterior o generado con otro estilo de luces."""
        return self.outdated or self.mode != mode

    @property
    def manual_events(self) -> list[LightEvent]:
        return [e for e in self.events if e.source == "manual"]

    def keep_manual_from(self, old: "LightShow | None") -> "LightShow":
        """Añade los eventos a mano de `old` (regenerar no los borra nunca). Si uno cae en el mismo
        beat que uno generado, se queda el de a mano. Las subescenas y sus trozos también se conservan."""
        if old is not None and (old.scenes or old.clips):
            self.scenes = list(old.scenes)
            self.clips = list(old.clips)
        manual = old.manual_events if old is not None else []
        if manual:
            beats = {e.beat for e in manual}
            self.events = [e for e in self.events if e.beat not in beats] + [
                LightEvent(e.beat, e.label, "manual", e.fx, dict(e.params)) for e in manual]
        return self

    def sorted_events(self) -> list[LightEvent]:
        return sorted(self.events, key=lambda e: e.beat)

    def scene(self, scene_id: str) -> Scene | None:
        return next((sc for sc in self.scenes if sc.id == scene_id), None)

    def timeline(self) -> list[LightEvent]:
        """Eventos que se disparan de verdad: los del archivo con las subescenas desplegadas
        (beats con fracción si hace falta), ordenados."""
        base = self.sorted_events()
        clips = sorted((c for c in self.clips if c.end > c.start and self.scene(c.scene)), key=lambda c: c.start)
        if not clips:
            return base

        def covered(beat: float) -> bool:
            return any(c.start <= beat < c.end for c in clips)
        out = [e for e in base if e.source == "manual" or not covered(e.beat)]
        for c in clips:
            sc = self.scene(c.scene)
            k = 0
            while True:
                origin = c.start + k * sc.length_beats
                if origin >= c.end or k > 4096:
                    break
                for ly in sc.layers:
                    for st in ly.steps:
                        b = origin + st.at
                        if b >= c.end or not st.fx:
                            continue
                        params = dict(st.params)
                        params.setdefault("zones", ly.zones)
                        out.append(LightEvent(beat=b, label=c.label or sc.name, source="scene",
                                              fx=st.fx, params=params))
                k += 1
            # Al acabar el trozo: el efecto de fondo automático que tocaba entonces.
            prev = [e for e in base if e.beat < c.end and e.fx and e.source != "manual"]
            from .engine import BACKGROUND_FX
            bg = [e for e in prev if e.fx in BACKGROUND_FX]
            nxt_auto = any(e.beat == c.end for e in base)
            if bg and not nxt_auto and not covered(c.end):
                last = bg[-1]
                params = dict(last.params)
                if last.fx in PATTERN_FX:       # el dibujo del tema sigue por donde iría
                    params["phase"] = c.end - last.beat
                out.append(LightEvent(beat=c.end, label=last.label, source="scene_end", fx=last.fx, params=params))
        return sorted(out, key=lambda e: e.beat)

    def to_dict(self) -> dict:
        d = {"format_version": self.format_version, "track_id": self.track_id, "title": self.title,
             "events": [asdict(e) for e in self.sorted_events()]}
        if self.mode != "energia":
            d["mode"] = self.mode
        if self.scenes:
            d["scenes"] = [sc.to_dict() for sc in self.scenes]
        if self.clips:
            d["clips"] = [asdict(c) for c in sorted(self.clips, key=lambda c: c.start)]
        return d

    @classmethod
    def from_dict(cls, data: dict) -> "LightShow":
        events = [LightEvent(beat=int(e["beat"]), label=e.get("label", ""),
                             source=e.get("source", "manual"), fx=e.get("fx") or None,
                             params=dict(e.get("params") or {}))
                  for e in data.get("events", [])]
        scenes = [Scene.from_dict(sc) for sc in data.get("scenes") or [] if sc.get("id")]
        clips = [SceneClip(str(c["scene"]), int(c["start"]), int(c["end"]), str(c.get("label") or ""))
                 for c in data.get("clips") or [] if c.get("scene")]
        return cls(track_id=str(data.get("track_id", "")), title=data.get("title", ""), events=events,
                   format_version=int(data.get("format_version", 1)), scenes=scenes, clips=clips,
                   mode=str(data.get("mode") or "energia"))


class SceneLibrary:
    """Subescenas guardadas para reutilizarlas en cualquier tema (`<events_dir>/_scenes.json`)."""

    def __init__(self, directory: str | Path):
        self.path = Path(directory) / "_scenes.json"

    def load(self) -> list[Scene]:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return []
        return [Scene.from_dict(d) for d in data.get("scenes") or [] if d.get("id")]

    def save(self, scenes: list[Scene]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps({"scenes": [sc.to_dict() for sc in scenes]}, ensure_ascii=False, indent=2),
                       encoding="utf-8")
        tmp.replace(self.path)


# Efecto por papel musical (ver structure.py) y momentos especiales.
# - Colores: `$primary`, `$secondary`, `$accent` = paleta del tema (palette.py), así una misma
#   canción mantiene sus tonos.
# - Drops y picos (Chorus) por intensidad: `drop_soft|medium|hard`, `peak_soft|medium|hard`
#   (pedido del usuario: el Chorus no siempre igual). Un valor puede ser una lista de variantes:
#   el 1.er drop del tema usa la primera, el 2.º la segunda…
# - Valores especiales: "until_next" = ms hasta la siguiente sección; "live" = BPM real del deck.
# - Nunca estático (pedido del usuario): todos los fondos se mueven; solo el apagón es quieto.
DEFAULT_RULES: dict[str, object] = {
    "intro": {"fx": "wave", "params": {"color": "$primary", "color2": "$secondary", "bpm": "live", "beats": 4}},
    "groove": {"fx": "alternate", "params": {"color": "$primary", "color2": "$secondary", "bpm": "live"}},
    "peak_soft": {"fx": "pulse", "params": {"color": "$secondary", "bpm": "live"}},
    "peak_medium": [
        {"fx": "alternate", "params": {"color": "$secondary", "color2": "$accent", "bpm": "live"}},
        {"fx": "wave", "params": {"color": "$secondary", "color2": "$primary", "bpm": "live", "beats": 2}},
    ],
    "peak_hard": [
        {"fx": "chase", "params": {"color": "$secondary", "bpm": "live", "beats": 1}},
        {"fx": "alternate", "params": {"color": "$accent", "color2": "$secondary", "bpm": "live"}},
    ],
    # Breakdowns (partes de bajo contraste): se alternan los destellos con un «follow» lento, que da
    # vueltas por cada tira sin acelerar ni strobe (pedido del usuario, 20 dic 2026).
    "breakdown": [{"fx": "twinkle", "params": {"color": "$secondary", "color2": "$primary", "density": 0.15,
                                               "bpm": "live"}},
                  {"fx": "follow", "params": {"color": "$secondary", "dur_ms": "until_next", "bpm": "live", "beats": 4, "accel_beats": 0, "strobe_beats": 0}}],
    # Si en el breakdown la música sube y baja, el brillo la sigue (`melody`). `levels: "track"` = el dibujo
    # sale del análisis del tema al generar.
    "melody": {"fx": "melody", "params": {"color": "$secondary@75", "color2": "$primary@75", "bpm": "live",
                                          "levels": "track", "floor": 0.08}},
    # Ritmo roto: en vez del efecto de esa parte (que va en cada beat), la luz salta en los golpes del tema,
    # con los colores de ese efecto.
    "broken": {"fx": "kicks", "params": {"bpm": "live", "levels": "track", "floor": 0.05}},
    # Subida que acaba en drop (decisión del usuario, 24 dic 2026: «B y C»): la luz entra por las dos puntas de
    # cada tira y se cierra en el centro justo antes del strobe; lo que suena la empuja. Acaba en `color2`.
    "buildup": {"fx": "rise", "params": {"color": "$secondary", "color2": "blanco", "dur_ms": "until_next",
                                         "bpm": "live", "levels": "track"}},
    # Subida que NO acaba en drop: la versión ligera (pedido del usuario: «hacer otro build más ligero»).
    "buildup_light": {"fx": "build_light", "params": {"color": "$secondary", "dur_ms": "until_next", "bpm": "live"}},
    # Varias subidas seguidas (Up → Up → drop): las primeras llevan el mismo efecto en su color y la última
    # sigue desde donde iban (`start_pct` y `end_pct` los pone `_join_rises`), sin volver a empezar.
    "prebuild": {"fx": "rise", "params": {"color": "$secondary", "dur_ms": "until_next", "bpm": "live",
                                          "levels": "track"}},
    # Strobe los 3 últimos beats y apagón de 1 beat antes del drop (pedido del usuario, diciembre 2026).
    # Se alterna con «follow» (20 diciembre 2026, rehecho a petición del usuario): 2 compases antes del
    # apagón (3 compases desde el 21 dic 2026: con 2 apenas se veía) la luz da vueltas por cada tira a velocidad constante (2 beats por vuelta), acelera los
    # 3 últimos beats sin llegar a parpadear (vuelta ≥ 350 ms) y acaba en 1 beat de strobe.
    "pre_drop": [{"fx": "strobe", "params": {"dur_ms": "until_next", "hz": 16}, "beats": 3},
                 {"fx": "follow", "params": {"color": "$accent", "dur_ms": "until_next", "bpm": "live",
                                             "beats": 2, "accel_beats": 3, "end_beats": 0.5, "strobe_beats": 1},
                  "beats": 12}],
    # Si el tema lleva un redoble que acelera, sustituye al strobe o al «follow»: los mismos golpes que se oyen.
    "roll": {"fx": "roll", "params": {"color": "blanco", "dur_ms": "until_next", "bpm": "live",
                                      "levels": "track"}},
    "blackout": {"fx": "off", "params": {}, "beats": 1},
    "drop_hit": {"fx": None, "params": {}},
    # Tras strobe → apagón el drop empieza fuerte y luego se relaja (`punch`: destello del color del
    # efecto que se apaga en N beats). Sin persecución: «chase después de strobe y off queda soso».
    # `floor: 0`: la parte apagada de los efectos queda a oscuras (oscuridad → luz → oscuridad).
    "drop_soft": [
        {"fx": "pulse", "params": {"color": "$primary", "bpm": "live", "floor": 0, "punch": 1}},
        {"fx": "wave", "params": {"color": "$primary", "color2": "$accent", "bpm": "live", "beats": 2, "floor": 0,
                                  "punch": 1}},
    ],
    "drop_medium": [
        {"fx": "alternate", "params": {"color": "$primary", "color2": "$accent", "bpm": "live", "floor": 0,
                                       "punch": 2}},
        {"fx": "pulse", "params": {"color": "$primary", "bpm": "live", "floor": 0, "punch": 2}},
    ],
    "drop_hard": [
        {"fx": "pulse", "params": {"color": "$accent", "bpm": "live", "floor": 0, "punch": 2}},
        {"fx": "alternate", "params": {"color": "$accent", "color2": "$primary", "bpm": "live", "floor": 0,
                                       "punch": 2}},
        {"fx": "wave", "params": {"color": "$accent", "color2": "$primary", "bpm": "live", "beats": 1, "floor": 0,
                                  "punch": 2}},
    ],
    # Un efecto para cada estilo de drop (pedido del usuario, 24 dic 2026; ver drops.py), también en los picos que
    # lo siguen. Los colores y el arranque (`punch`) salen de la regla de la fuerza (`drop_*`, `peak_*`), que
    # también decide el efecto cuando el drop no destaca por nada. Con `fx: null`, ese estilo no se distingue.
    # En una lista, cada sonido nuevo del mismo estilo lleva la siguiente variante.
    "style_kick": [{"fx": "pulse", "params": {"bpm": "live", "floor": 0}},
                   {"fx": "pulse", "params": {"bpm": "live", "floor": 0, "strips_pct": 70}}],
    "style_riff": {"fx": "kicks", "params": {"bpm": "live", "levels": "track", "floor": 0}},
    "style_offbeat": {"fx": "kicks", "params": {"bpm": "live", "levels": "track", "floor": 0}},
    # Media sala en el 1 y el 3 y la otra media en la caja: sin `floor`, la mitad que toca no baja del 35 % (con
    # 0, el drop quedaba más oscuro que el breakdown).
    "style_clap": {"fx": "alternate", "params": {"bpm": "live"}},
    "style_melody": {"fx": "melody", "params": {"bpm": "live", "levels": "track", "floor": 0.05}},
    # Minidrops (pedido del usuario): apagón durante el hueco sin bombo (como mucho `beats` beats)
    # y, al volver el bombo, un efecto distinto cada vez, empezando fuerte.
    "mini_blackout": {"fx": "off", "params": {}, "beats": 7},
    # Si en el hueco sigue sonando algo, el apagón es solo el último beat: antes, las luces se van
    # llenando (`mini_fill`) o, si hay un redoble, destellan con él (`mini_roll`).
    "mini_fill": {"fx": "build", "params": {"color": "$secondary", "dur_ms": "until_next", "bpm": "live"}},
    "mini_roll": {"fx": "roll", "params": {"color": "blanco", "dur_ms": "until_next", "bpm": "live",
                                           "levels": "track"}},
    "mini_drop": [
        {"fx": "pulse", "params": {"color": "$accent", "bpm": "live", "floor": 0, "punch": 1}},
        {"fx": "alternate", "params": {"color": "$accent", "color2": "$primary", "bpm": "live", "floor": 0,
                                       "punch": 1}},
        {"fx": "wave", "params": {"color": "$accent", "color2": "$secondary", "bpm": "live", "beats": 1, "floor": 0,
                                  "punch": 1}},
    ],
    # Golpes sueltos (pedido del usuario): en partes sin bombo, picos aislados de la forma de onda.
    # Apagón el beat antes del primero, destello en cada golpe (con la intensidad de los destellos)
    # y, al acabar los golpes, vuelve el efecto que había.
    "hit_blackout": {"fx": "off", "params": {}},
    "hit": {"fx": "flash", "params": {"color": "blanco", "dur_ms": 250}},
    "outro": {"fx": "wave", "params": {"color": "$primary", "color2": "$secondary", "bpm": "live", "beats": 8}},
}

# Estilo «Ambiente» (decisión del usuario, 20 dic 2026: «para tener más alcance, otro modo más
# tranquilo, sin tanto salto de beat»): sin strobe, follow ni apagones antes del drop, sin minidrops
# ni golpes sueltos; la subida se ilumina poco a poco y el drop es un cambio de color suave. Los
# efectos se mueven cada 2-4 beats en vez de en cada beat. Se pone encima de DEFAULT_RULES.
AMBIENT_RULES: dict[str, object] = {
    "intro": {"fx": "wave", "params": {"color": "$primary", "color2": "$secondary", "bpm": "live", "beats": 8}},
    "groove": {"fx": "wave", "params": {"color": "$primary", "color2": "$secondary", "bpm": "live", "beats": 4}},
    "peak_soft": {"fx": "breathe", "params": {"color": "$secondary", "period_ms": 6000}},
    "peak_medium": [
        {"fx": "wave", "params": {"color": "$secondary", "color2": "$primary", "bpm": "live", "beats": 4}},
        {"fx": "alternate", "params": {"color": "$secondary", "color2": "$primary", "bpm": "live", "split": "room",
                                       "floor": 0.3}},
    ],
    "peak_hard": [
        {"fx": "chase", "params": {"color": "$secondary", "bpm": "live", "beats": 2, "floor": 0.25}},
        {"fx": "wave", "params": {"color": "$accent", "color2": "$secondary", "bpm": "live", "beats": 2}},
    ],
    "breakdown": [{"fx": "twinkle", "params": {"color": "$secondary", "color2": "$primary", "density": 0.08,
                                               "floor": 0.15, "bpm": "live"}},
                  {"fx": "follow", "params": {"color": "$secondary", "dur_ms": "until_next", "bpm": "live", "beats": 8, "accel_beats": 0, "strobe_beats": 0}}],
    "melody": {"fx": "melody", "params": {"color": "$secondary@75", "color2": "$primary@75", "bpm": "live",
                                          "levels": "track", "floor": 0.25}},
    "broken": {"fx": None, "params": {}},
    "roll": {"fx": None, "params": {}},
    "buildup": {"fx": "build_light", "params": {"color": "$secondary", "dur_ms": "until_next", "bpm": "live"}},
    "prebuild": {"fx": "build_light", "params": {"color": "$secondary", "dur_ms": "until_next"}},
    "pre_drop": {"fx": None, "params": {}, "beats": 3},
    "blackout": {"fx": None, "params": {}, "beats": 1},
    "drop_hit": {"fx": None, "params": {}},
    "drop_soft": {"fx": "wave", "params": {"color": "$primary", "color2": "$accent", "bpm": "live", "beats": 4}},
    "drop_medium": [
        {"fx": "wave", "params": {"color": "$accent", "color2": "$primary", "bpm": "live", "beats": 2}},
        {"fx": "breathe", "params": {"color": "$accent", "period_ms": 4000}},
    ],
    "drop_hard": [
        {"fx": "pulse", "params": {"color": "$accent", "bpm": "live", "floor": 0.4}},
        {"fx": "wave", "params": {"color": "$accent", "color2": "$primary", "bpm": "live", "beats": 2}},
    ],
    **{f"style_{s}": {"fx": None, "params": {}} for s in ("kick", "riff", "offbeat", "clap", "melody")},
    "mini_blackout": {"fx": None, "params": {}, "beats": 4},
    "mini_fill": {"fx": None, "params": {}},
    "mini_roll": {"fx": None, "params": {}},
    "mini_drop": {"fx": None, "params": {}},
    "hit_blackout": {"fx": None, "params": {}},
    "hit": {"fx": None, "params": {}},
    "outro": {"fx": "wave", "params": {"color": "$primary", "color2": "$secondary", "bpm": "live", "beats": 8}},
}
MODES = ("energia", "ambiente")

HIT_GROUP_GAP = 8        # golpes separados por más beats son grupos distintos (otro apagón)
HIT_RESTORE_MIN = 4      # tras el último golpe, vuelve el efecto si quedan al menos estos beats
TEMPORAL_FX = ("build", "build_light", "prebuild", "strobe", "flash", "rainbow", "follow", "roll", "rise")


MIN_BLACKOUT_BEATS = 1   # `lights.rules.blackout.beats` (por defecto 1: strobe 3 beats + apagón 1)
PRE_DROP_BEATS = 3       # `lights.rules.pre_drop.beats`


def _copy_rule(v: dict) -> dict:
    d = {"fx": v.get("fx"), "params": dict(v.get("params", {}))}
    if "beats" in v:
        d["beats"] = v["beats"]
    return d


def effective_rules(rules: dict | None, mode: str = "energia") -> dict[str, list[dict]]:
    """Reglas por defecto con las de config.json encima. Cada clave → lista de variantes.
    `drop` o `peak` sueltos en config.json valen para todas sus intensidades."""
    def as_list(v) -> list[dict]:
        return [_copy_rule(x) for x in (v if isinstance(v, list) else [v]) if isinstance(x, dict)]

    out = {k: as_list(v) for k, v in DEFAULT_RULES.items()}
    if mode == "ambiente":
        out.update({k: as_list(v) for k, v in AMBIENT_RULES.items()})
    for k, v in (rules or {}).items():
        key = k.lower()
        variants = as_list(v)
        if not variants:
            continue
        if key in ("drop", "peak"):
            for tier in ("soft", "medium", "hard"):
                out[f"{key}_{tier}"] = variants
        elif key in out:
            if "beats" in out[key][0]:
                for x in variants:
                    x.setdefault("beats", out[key][0]["beats"])
            out[key] = variants
    return out


def pick_rule(rules: dict[str, list[dict]], key: str, occurrence: int = 0) -> dict:
    variants = rules.get(key) or []
    return variants[occurrence % len(variants)] if variants else {}


def _resolve(params: dict, ms_to_next: float | None, palette: dict | None = None,
             beat_ms: float | None = None) -> dict:
    from .palette import apply_palette
    params = apply_palette(params, palette)
    out = {}
    for k, v in params.items():
        if v == "until_next":
            if ms_to_next is None:
                continue
            v = int(round(ms_to_next))
        elif v == "16th":                       # destellos por segundo = semicorcheas del tema
            v = round(4000.0 / beat_ms, 2) if beat_ms else 10
        out[k] = v
    return out


# Chorus seguidos (pedido del usuario: «3 chorus seguidos no pueden tener cada uno su propio efecto»):
# un efecto de Chorus dura como poco esto antes de que el Chorus siguiente ponga otro.
SOFT_DROP = 0.8                 # brillo del efecto de un drop suave
CHORUS_MIN_BEATS = 128          # 32 compases


def _is_chorus(sec) -> bool:
    return (getattr(sec, "label", "") or "").strip().lower().startswith("chorus")


def _goes_on(label: str) -> str:
    """Nombre del efecto que vuelve tras un golpe o un tramo flojo (una vez, por muchas que vuelva)."""
    return label if label.endswith(" (sigue)") else label + " (sigue)"


def generate_show(track_id: str, title: str, analysis: TrackAnalysis,
                  rules: dict | None = None, palette: dict | None = None,
                  chorus_min_beats: int | None = None, mode: str = "energia") -> LightShow:
    """Eventos según la estructura musical (secciones con papel) y las reglas.

    - Al inicio de cada sección, el efecto de su papel.
    - En un drop: «drop_hit» en el primer beat y el efecto de «drop» en el segundo.
    - Varias subidas seguidas (frases «Up» de Rekordbox una tras otra y luego el drop/«Chorus»):
      la regla «prebuild» hasta la última y «buildup» en ella; con «rise», una sola subida que no vuelve a
      empezar. Si entre medias hay otra frase (Up → Down → Up) no se encadenan.
    - Subida que acaba en drop: «buildup» → «pre_drop» → apagón → drop.
    """
    from .palette import scale_color
    from .structure import ROLE_NAMES_ES
    mode = mode if mode in MODES else "energia"
    r = effective_rules(rules, mode)
    grid = analysis.grid
    times = grid.times
    n = len(times)

    def t(beat: int) -> float | None:
        return times[beat - 1] if 1 <= beat <= n else None

    def ms_between(a: int, b: int) -> float | None:
        ta, tb = t(a), t(min(b, n))
        return None if ta is None or tb is None else max(0.0, (tb - ta) * 1000.0)

    events: dict[int, LightEvent] = {}
    keys: dict[int, str] = {}                   # regla de cada evento (para los golpes)

    def add(beat: int, label: str, key: str, until: int | None, source: str = "structure",
            occurrence: int = 0) -> None:
        if not 1 <= beat <= n:
            return
        rule = pick_rule(r, key, occurrence)
        if rule.get("fx") is None and key in ("pre_drop", "mini_drop", "mini_fill", "mini_roll"):
            return                              # desactivado (estilo «Ambiente»)
        ms = ms_between(beat, until) if until else None
        events[beat] = LightEvent(beat, label, source, rule.get("fx"),
                                  _resolve(rule.get("params", {}), ms, palette, ms_between(beat, beat + 1)))
        keys[beat] = key

    sections = analysis.sections
    parts = drop_parts(analysis, CHORUS_MIN_BEATS if chorus_min_beats is None else max(0, int(chorus_min_beats)))

    heard: dict[str, list[int]] = {}            # sonidos que ya han salido con cada regla
    last_look: list = [None, 0]                 # estilo y colores del último trozo, y dónde acaba

    def add_part(part, sec, beat: int, key: str, label: str, until: int | None, turn: int = 0) -> None:
        """Efecto de un trozo de drop: el de su estilo, con los colores y el arranque de la regla `key`. Si el
        mismo sonido vuelve a salir, el efecto es el mismo con los colores al revés."""
        def variant(name: str) -> int:          # cada sonido nuevo, la siguiente variante de la regla
            known = heard.setdefault(name, [])
            if part.sound not in known:
                known.append(part.sound)
            return known.index(part.sound)

        if key != "mini_drop":
            turn = variant(key)
        add(beat, label, key, until, occurrence=turn)
        ev = events.get(beat)
        if ev is None or ev.fx is None:            # regla desactivada
            return
        base = dict(pick_rule(r, key, turn).get("params", {}))
        others = [v.get("params", {}).get("color2") for v in r.get(key, [])]
        second = base.get("color2") or next((c for c in others if c), None) or "$secondary"
        colors = [base.get("color", "$primary"), second]
        if colors[0] == colors[1]:
            colors[1] = next((c for c in ("$accent", "$primary") if c != colors[0]))
        if key != "mini_drop":
            if part.repeat % 2:
                colors.reverse()
            look = (part.style or base.get("color2"), *colors)
            if last_look == [look, part.start]:
                colors.reverse()                # otro sonido con el mismo estilo: que se note
            last_look[:] = [(look[0], *colors), part.end]
        if sec.tier == "soft" and sec.role == "drop":
            colors = [scale_color(c, SOFT_DROP) for c in colors]     # un drop flojo, algo más tenue
        style = f"style_{part.style}"
        rule = pick_rule(r, style, variant(style)) if part.style else {}
        if rule.get("fx"):
            params = {**dict(rule.get("params", {})), "color": colors[0], "color2": colors[1]}
            if "punch" in base:
                params.setdefault("punch", base["punch"])
            if rule["fx"] == "pulse":
                params.pop("color2")
            ev.fx, ev.label = rule["fx"], f"{label} · {STYLE_NAMES_ES[part.style]}"
        else:
            if "color" not in base:
                return
            params = {**base, "color": colors[0], **({"color2": colors[1]} if "color2" in base else {})}
        ev.params = _resolve(params, ms_between(beat, until) if until else None, palette,
                             ms_between(beat, beat + 1))

    pre_drops = [0]
    calm = 0                                    # breakdowns sin melodía que seguir: alternan sus efectos
    follow_drops: list[tuple[int, int]] = []    # (pre-drop, inicio del drop)
    # Subidas encadenadas (pedido del usuario): solo frases «Up» seguidas que acaban en un drop
    # (Up → Up → Chorus). Up → Down → Up no es una cadena. Las anteriores a la última son un prebuild.
    def up_build(k: int) -> bool:
        return sections[k].role == "buildup" and (sections[k].label or "").strip().lower() == "up"

    chain_first: dict[int, int] = {}            # índice de sección → índice de la primera de su cadena
    k = 0
    while k < len(sections):
        if not up_build(k):
            k += 1
            continue
        end = k
        while end + 1 < len(sections) and up_build(end + 1):
            end += 1
        ends_in_drop = end + 1 < len(sections) and sections[end + 1].role == "drop"
        if end > k and ends_in_drop:
            for j in range(k, end + 1):
                chain_first[j] = k
        k = end + 1
    min_chorus = CHORUS_MIN_BEATS if chorus_min_beats is None else max(0, int(chorus_min_beats))
    chorus_since: int | None = None             # inicio del efecto de la racha de Chorus actual
    for k, sec in enumerate(sections):
        nxt = sections[k + 1] if k + 1 < len(sections) else None
        until = sec.end
        if parts and sec.role in ("drop", "peak"):
            # Un efecto por cada sonido del drop: donde no cambia, sigue el que hay
            for part in (p for p in parts if sec.start <= p.start < sec.end):
                key = f"{sec.role}_{sec.tier or 'medium'}"
                hit = sec.role == "drop" and part.start == sec.start and pick_rule(r, "drop_hit").get("fx")
                if hit:
                    add(sec.start, f"{sec.name_es} · golpe", "drop_hit", part.end)
                add_part(part, sec, part.start + (1 if hit else 0), key, sec.name_es, part.end)
            continue
        # Chorus tras Chorus: sigue el efecto que hay hasta cumplir el tiempo mínimo
        prev = sections[k - 1] if k > 0 else None
        if _is_chorus(sec) and prev is not None and _is_chorus(prev) and chorus_since is not None \
                and sec.start - chorus_since < min_chorus:
            continue
        chorus_since = sec.start if _is_chorus(sec) else None
        if sec.role in ("drop", "peak"):
            key = f"{sec.role}_{sec.tier or 'medium'}"
            if sec.role == "drop" and pick_rule(r, "drop_hit").get("fx"):
                add(sec.start, f"{sec.name_es} · golpe", "drop_hit", until)
                add(sec.start + 1, sec.name_es, key, until, occurrence=sec.occurrence)
            else:
                add(sec.start, sec.name_es, key, until, occurrence=sec.occurrence)
        elif sec.role == "buildup":
            first = chain_first.get(k, k)
            last = k not in chain_first or chain_first.get(k + 1) != first
            if not last:
                if first == k:                   # un solo prebuild para todas menos la última
                    end_k = k
                    while chain_first.get(end_k + 1) == first:
                        end_k += 1
                    add(sec.start, f"{sec.name_es} · carga", "prebuild", sections[end_k].start)
                continue
            # Última subida de la cadena: build final → pre-drop → apagón (`beats`) → drop.
            if nxt is not None and nxt.role == "drop":
                black = pick_rule(r, "blackout")
                gap = max(MIN_BLACKOUT_BEATS, int(black.get("beats", MIN_BLACKOUT_BEATS))) \
                    if black.get("fx") else 0
                dark = nxt.start - gap
                # Drop flojo (Chorus poco fuerte; pedido del usuario, 21 dic 2026): sin strobe ni follow,
                # el build sigue hasta el apagón y ya está.
                soft = nxt.tier == "soft"
                n_pre = pre_drops[0]
                if not soft:
                    pre_drops[0] += 1           # strobe y follow se van alternando en los drops del tema
                pre = dark if soft else \
                    dark - max(1, int(pick_rule(r, "pre_drop", n_pre).get("beats", PRE_DROP_BEATS)))
                chain_start = sections[first].start
                build_end = pre if pre > sec.start else (dark if dark > sec.start else nxt.start)
                add(sec.start, sec.name_es, "buildup", build_end)
                if sec.start < pre < dark:
                    add(pre, "Pre-drop", "pre_drop", dark, occurrence=n_pre)
                    follow_drops.append((pre, nxt.start))
                if gap and dark > chain_start:
                    if dark <= sec.start:        # subida corta: el apagón manda
                        events.pop(sec.start, None)
                    add(max(dark, chain_start), "Apagón", "blackout", nxt.start)
            else:
                add(sec.start, sec.name_es, "buildup_light", until)   # no acaba en drop: build ligero
        elif sec.role == "breakdown":
            if pick_rule(r, "melody").get("fx") and melody_swing(analysis, sec.start, sec.end) >= MELODY_SWING:
                add(sec.start, sec.name_es, "melody", until)
            else:
                add(sec.start, sec.name_es, "breakdown", until, occurrence=calm)
                calm += 1
        else:
            add(sec.start, sec.name_es, sec.role, until, occurrence=sec.occurrence)
    # Minidrops: apagón en el hueco y cambio de efecto al volver el bombo.
    for k, md in enumerate(getattr(analysis, "minidrops", []) or []):
        black = pick_rule(r, "mini_blackout")
        fill = {"fill": "mini_fill", "roll": "mini_roll"}.get(getattr(md, "kind", "quiet"))
        filled = bool(fill) and md.returns - md.dip_start >= 3 and bool(pick_rule(r, fill).get("fx"))
        if filled:                               # sigue sonando algo: relleno y apagón de un beat
            for b in [b for b in events if md.dip_start <= b < md.returns]:
                events.pop(b)
                keys.pop(b, None)
            add(md.dip_start, "Minidrop · redoble" if fill == "mini_roll" else "Minidrop · relleno", fill,
                md.returns - 1 if black.get("fx") else md.returns)
        if black.get("fx"):
            dark = md.returns - 1 if filled else max(md.dip_start, md.returns - int(black.get("beats", 7)))
            if dark < md.returns:
                add(dark, "Minidrop · apagón", "mini_blackout", md.returns)
        sec = next((x for x in sections if x.start <= md.returns < x.end), None)
        label = f"Minidrop ({sec.name_es})" if sec else "Minidrop"
        part = next((p for p in parts if p.start <= md.returns < p.end), None)
        if part is not None and part.style and sec is not None and pick_rule(r, "mini_drop").get("fx"):
            add_part(part, sec, md.returns, "mini_drop", label, part.end, k)
        else:
            add(md.returns, label, "mini_drop", sec.end if sec else None, occurrence=k)
    _add_rolls(analysis, events, keys, r, add, ms_between)
    # El «follow» del pre-drop va del color del efecto que sale en el drop (pedido del usuario, 21 dic 2026).
    for pre, drop in follow_drops:
        ev = events.get(pre)
        nxt_ev = events.get(drop + 1) if keys.get(drop) == "drop_hit" else events.get(drop)
        if ev is not None and ev.fx == "follow" and nxt_ev is not None and nxt_ev.params.get("color"):
            ev.params["color"] = nxt_ev.params["color"]
    _follow_broken(analysis, events, keys, r)
    _shade(analysis, events, keys)
    _add_hits(analysis, events, keys, r, palette, ms_between)
    _add_quiet(analysis, events, keys, r, palette, ms_between)
    if not sections:
        # Sin estructura (no debería pasar con rejilla): solo cambios de energía.
        for c in analysis.changes:
            key = "drop_hit" if c.kind == "drop" else "breakdown"
            add(c.beat, ROLE_NAMES_ES.get(c.kind, c.kind), key, None, "energy")
    out = fill_levels(_join_rises(sorted(events.values(), key=lambda e: e.beat), analysis), analysis)
    return LightShow(track_id, title, simplify(out), mode=mode)


# --- efectos que siguen el tema (patterns.py; pedidos por el usuario, 23 dic 2026) ------------------------
def _add_rolls(analysis, events: dict, keys: dict, r: dict, add, ms_between) -> None:
    """Redoble que acelera antes de un drop: la luz da los mismos golpes, en lugar del strobe o el «follow».
    Antes de un drop suave no se pone (decisión del usuario: ahí, ni strobe ni «follow»)."""
    if not pick_rule(r, "roll").get("fx"):
        return
    black = pick_rule(r, "blackout")
    gap = max(MIN_BLACKOUT_BEATS, int(black.get("beats", MIN_BLACKOUT_BEATS))) if black.get("fx") else 0
    for roll in getattr(analysis, "rolls", None) or []:
        drop = next((s for s in analysis.sections if s.start >= roll.end and s.role == "drop"), None)
        if drop is None or drop.tier == "soft":
            continue
        end = min(roll.end, drop.start - gap)
        if end - roll.start < 4:
            continue
        for b in [b for b in events if roll.start <= b < drop.start]:
            events.pop(b)
            keys.pop(b, None)
        prev = max((b for b in events if b < roll.start), default=None)
        if prev is not None and "dur_ms" in events[prev].params:     # la subida llega hasta el redoble
            events[prev].params["dur_ms"] = int(round(ms_between(prev, roll.start) or 0))
        add(roll.start, "Redoble", "roll", end)
        if gap and end < drop.start:
            add(end, "Apagón", "blackout", drop.start)


def _follow_broken(analysis, events: dict, keys: dict, r: dict) -> None:
    """Ritmos rotos: los efectos que van en cada beat pasan a ir en los golpes de verdad."""
    rule = pick_rule(r, "broken")
    if not rule.get("fx"):
        return
    swap = {"pulse", "alternate", "chase", "wave"}

    def broken(ev: LightEvent) -> LightEvent:
        p = dict(rule.get("params", {}))
        p["color"] = ev.params.get("color", "#ffffff")
        p["color2"] = ev.params.get("color2", p["color"])
        for k in ("punch", "floor"):
            if k in ev.params:
                p[k] = ev.params[k]
        return LightEvent(ev.beat, ev.label, ev.source, rule["fx"], p)

    def cont(beat: int, ev: LightEvent) -> LightEvent:
        return LightEvent(beat, ev.label, ev.source, ev.fx, {k: v for k, v in ev.params.items() if k != "punch"})

    for start, end in getattr(analysis, "broken", None) or []:
        before = max((b for b in events if b <= start), default=None)
        old = events.get(before) if before is not None else None
        if start not in events and old is not None and old.fx in swap:
            events[start] = cont(start, old)
            keys[start] = keys.get(before, "")
        last = max((b for b in events if b < end), default=None)
        if end not in events and last is not None and events[last].fx in swap and end <= len(analysis.grid.times):
            events[end] = cont(end, events[last])
            keys[end] = keys.get(last, "")
        for b in [b for b in events if start <= b < end and events[b].fx in swap]:
            events[b] = broken(events[b])


RISE_BREAK = {"off", "flash", "color"}  # golpes sueltos o volumen bajo en medio: la subida sigue después


def _rise_end(ev: LightEvent, times: list[float]) -> int:
    """Beat en que acaba una subida (no incluido), según su duración."""
    ms = ev.params.get("dur_ms")
    if not isinstance(ms, (int, float)):
        return len(times) + 1
    return max(ev.beat + 1, bisect.bisect_left(times, times[ev.beat - 1] + ms / 1000.0 - 0.05) + 1)


def _join_rises(events: list[LightEvent], analysis) -> list[LightEvent]:
    """Varios «rise» seguidos son una sola subida: cada uno empieza donde acaba el anterior."""
    times = analysis.grid.times
    groups: list[list[LightEvent]] = []
    going = False
    for ev in events:
        if ev.fx == "rise" and ev.source != "manual":
            if going:
                groups[-1].append(ev)
            else:
                groups.append([ev])
            going = True
        elif ev.fx not in RISE_BREAK or (ev.fx == "off" and not ev.label.startswith("Golpes")):
            going = False
    for g in groups:
        first, last = g[0].beat, _rise_end(g[-1], times)
        for ev in g if len(g) > 1 else []:
            ev.params["start_pct"] = round(100 * (ev.beat - first) / (last - first), 1)
            ev.params["end_pct"] = round(100 * (_rise_end(ev, times) - first) / (last - first), 1)
    return events


def _rise_events(ev: LightEvent, rest: dict, end: int, analysis) -> list[LightEvent]:
    """Un «rise» con su dibujo. Si no cabe en un comando, en trozos iguales: cada uno sigue donde acaba el
    anterior y el paso a `color2` va en el último."""
    times = analysis.grid.times
    end = min(end, _rise_end(ev, times))
    a, b = float(rest.get("start_pct", 0)), float(rest.get("end_pct", 100))
    whole = max(1.0, (end - ev.beat) * 100 / (b - a)) if b > a else float(end - ev.beat)     # beats de toda la cadena
    first = max(1, int(round(ev.beat - whole * a / 100)))
    last = min(len(times) + 1, int(round(first + whole)))
    total = end - ev.beat
    size = 4 * -(-total // (4 * -(-total // CHUNK_BEATS))) if total > CHUNK_BEATS else CHUNK_BEATS
    cuts = list(range(ev.beat, end, size))
    if len(cuts) == 1 or ev.source == "manual":
        levels = rise_levels(analysis, ev.beat, min(end, ev.beat + CHUNK_BEATS), first, last)
        return [LightEvent(ev.beat, ev.label, ev.source, ev.fx, {**rest, **({"levels": levels} if levels else {})})]
    out = []
    for at in cuts:
        to = min(end, at + size)
        p, q = ((x - ev.beat) / (end - ev.beat) for x in (at, to))
        params = {**rest, "start_pct": round(a + (b - a) * p, 1), "end_pct": round(a + (b - a) * q, 1)}
        if isinstance(rest.get("dur_ms"), (int, float)):
            params["dur_ms"] = int(round((times[min(to, len(times)) - 1] - times[at - 1]) * 1000))
        if to < end:
            params.pop("color2", None)
        levels = rise_levels(analysis, at, to, first, last)
        out.append(LightEvent(at, ev.label, ev.source, ev.fx, {**params, **({"levels": levels} if levels else {})}))
    return out


def fill_levels(events: list[LightEvent], analysis) -> list[LightEvent]:
    """Pone en cada efecto que sigue el tema su dibujo (`levels`), en trozos de 16 compases como mucho para que
    quepa en un paquete. Los eventos hechos a mano que ya llevan `levels` no se tocan."""
    n = len(analysis.grid.times)
    out: list[LightEvent] = []
    for i, ev in enumerate(events):
        given = ev.params.get("levels")
        if ev.fx not in PATTERN_FX or (given not in (None, "", "track")):
            out.append(ev)
            continue
        end = next((e.beat for e in events[i + 1:] if e.beat > ev.beat and _all_zones(e.params)), n + 1)
        rest = {k: v for k, v in ev.params.items() if k != "levels"}
        if ev.fx == "rise":
            out += _rise_events(ev, rest, end, analysis)
            continue
        if ev.fx == "roll":
            ms = rest.get("dur_ms")
            t0 = analysis.grid.times[ev.beat - 1]
            while isinstance(ms, (int, float)) and end - 1 > ev.beat and \
                    analysis.grid.times[min(end, n) - 1] - t0 > ms / 1000.0 + 0.05:
                end -= 1
            known = next((x for x in getattr(analysis, "rolls", None) or [] if x.start <= ev.beat < x.end), None)
            rates = known.rates[ev.beat - known.start:][:end - ev.beat] if known else \
                roll_rates(analysis, ev.beat, end)
            out.append(LightEvent(ev.beat, ev.label, ev.source, ev.fx,
                                  {**rest, **({"levels": rates} if rates else {})}))
            continue
        sec = next((s for s in analysis.sections if s.start <= ev.beat < s.end), None)
        a, b = (sec.start, sec.end) if sec else (ev.beat, end)
        make = melody_levels if ev.fx == "melody" else kick_levels
        if sec is not None and sec.role in ("drop", "peak"):            # drops: el bombo va debajo
            if ev.fx == "melody":
                make = melody_kick_levels
            elif not any(x <= ev.beat < y for x, y in getattr(analysis, "broken", None) or []):
                make = riff_levels
        for at in range(ev.beat, end, CHUNK_BEATS):
            levels = make(analysis, at, min(end, at + CHUNK_BEATS), a, b)
            params = rest if at == ev.beat else {k: v for k, v in rest.items() if k != "punch"}
            out.append(LightEvent(at, ev.label, ev.source, ev.fx,
                                  {**params, **({"levels": levels} if levels else {})}))
            if ev.source == "manual":           # a mano: un solo evento, como lo dejó el usuario
                break
    return out


# Brillo según lo que suena: el fondo de una parte floja va más tenue y el de una parte llena, a tope.
# Los drops, los picos y lo que lleva a ellos no se tocan.
SHADE_KEYS = {"intro", "groove", "breakdown", "melody", "outro"}
SHADE_MIN = 0.3


def _shade(analysis, events: dict, keys: dict) -> None:
    from .palette import scale_color
    from .structure import section_level
    for sec in analysis.sections:
        ev = events.get(sec.start)
        if ev is None or keys.get(sec.start) not in SHADE_KEYS:
            continue
        level = max(SHADE_MIN, section_level(analysis, sec))
        for name in ("color", "color2"):
            if name in ev.params:
                ev.params[name] = scale_color(ev.params[name], level)


# --- efectos repetidos (pedido del usuario: «si hay dos efectos iguales, simplifica y no mandes dos a la
# vez») ------------------------------------------------------------------------------------------------
# Efectos de fondo (se quedan hasta el siguiente) y los que ponen el fondo en negro al empezar.
BACKGROUND = {"color", "off", "pulse", "breathe", "alternate", "chase", "wave", "twinkle", "melody", "kicks"}
CLEARS_BASE = {"strobe", "rainbow", "build", "build_light", "prebuild", "follow", "roll", "rise"}
_NO_SIG = {"phase"}                       # se calcula al enviar: no hace distinto un efecto


def signature(fx: str | None, params: dict | None) -> str | None:
    """Mismo efecto con los mismos parámetros = misma firma."""
    if not fx:
        return None
    p = {k: v for k, v in (params or {}).items() if k not in _NO_SIG}
    return json.dumps([fx, p], sort_keys=True, ensure_ascii=False, default=str)


def _all_zones(params: dict | None) -> bool:
    z = (params or {}).get("zones")
    return z in (None, "", "all", "todas")


class BaseTracker:
    """Qué efecto de fondo está puesto en todas las zonas, para no repetir uno igual."""

    def __init__(self):
        self.sig: str | None = None

    def repeats(self, fx: str | None, params: dict | None) -> bool:
        """True si es un fondo igual al que ya está (no hace falta enviarlo). Apunta el cambio."""
        if not fx:
            return False
        if fx in BACKGROUND:
            sig = signature(fx, params) if _all_zones(params) else None
            if sig is not None and sig == self.sig and not (params or {}).get("punch"):
                return True
            self.sig = sig                # en solo unas zonas: el fondo ya no es uno solo
        elif fx in CLEARS_BASE or not _all_zones(params):
            self.sig = None
        return False


def simplify(events: list[LightEvent]) -> list[LightEvent]:
    """Quita los efectos generados que repiten el fondo que ya está puesto (dos secciones seguidas
    con el mismo efecto) y los iguales en el mismo beat. Los hechos a mano no se tocan."""
    out: list[LightEvent] = []
    base = BaseTracker()
    seen: set[tuple] = set()
    for ev in events:
        key = (ev.beat, signature(ev.fx, ev.params))
        if ev.fx and key in seen and ev.source != "manual":
            continue
        seen.add(key)
        if base.repeats(ev.fx, ev.params) and ev.source != "manual":
            continue
        out.append(ev)
    return out


# Volumen muy bajo (pedido del usuario, 20 dic 2026: «si el volumen es muy bajo, deja un color muy
# tenue hasta que vuelva a subir»): igual en «Energía» y «Ambiente».
QUIET_LEVEL = 0.35      # nivel de la banda más alta del beat (1 = lo normal del tema); visto en Algorythmic 57.2-61.1
QUIET_MIN_BEATS = 4     # como poco un compás
QUIET_DIM = 0.07        # brillo del color tenue
_QUIET_KEEP = {"pre_drop", "roll", "blackout", "mini_blackout", "hit", "hit_blackout", "drop_hit"}


def _dim(color, factor: float):
    if isinstance(color, str) and len(color) == 7 and color.startswith("#"):
        rgb = [int(color[i:i + 2], 16) for i in (1, 3, 5)]
        return "#{:02x}{:02x}{:02x}".format(*(max(1, round(c * factor)) if c else 0 for c in rgb))
    return "#0a0612"


def quiet_spans(analysis, level: float = QUIET_LEVEL, min_beats: int = QUIET_MIN_BEATS) -> list[tuple[int, int]]:
    """Tramos (beat inicial, beat en que vuelve el sonido) con todas las bandas muy bajas."""
    bands = [b for b in (analysis.bands or {}).values() if b]
    n = min((len(b) for b in bands), default=0)
    out, start = [], None
    for i in range(n + 1):
        low = i < n and max(b[i] for b in bands) < level
        if low and start is None:
            start = i
        elif not low and start is not None:
            if i - start >= min_beats:
                out.append((start + 1, i + 1))
            start = None
    return out


def _add_quiet(analysis, events: dict, keys: dict, r: dict, palette, ms_between) -> None:
    """Color tenue mientras casi no suena nada; al volver, el efecto que tocaba."""
    from .palette import apply_palette
    color = _dim(apply_palette({"c": "$secondary"}, palette).get("c"), QUIET_DIM)
    for start, back in quiet_spans(analysis):
        inside = [b for b in events if start <= b < back]
        if any(keys.get(b) in _QUIET_KEEP for b in inside):
            continue                            # momento especial (antes de un drop, golpes)
        before = [b for b in events if b <= start and events[b].fx in BACKGROUND]
        if before and events[max(before)].fx == "melody" and not [b for b in inside if b > start]:
            continue                            # la melodía ya baja sola hasta casi nada
        resume = events[max(before)] if before and back not in events else None
        rises = [b for b in events if b < back and events[b].fx not in RISE_BREAK]
        rise = events[max(rises)] if rises and events[max(rises)].fx == "rise" else None
        if rise is not None and back not in events:
            left = _rise_end(rise, analysis.grid.times) - back
            resume = None if left < QUIET_MIN_BEATS else LightEvent(
                back, _goes_on(rise.label), rise.source, rise.fx, {**rise.params, "dur_ms": int(round(ms_between(back, back + left)))})
        for b in inside:
            if events[b].source != "manual":
                if b > start and events[b].fx in BACKGROUND and back not in events and rise is None:
                    resume = events[b]
                events.pop(b, None)
                keys.pop(b, None)
        if start in events:                     # hecho a mano: no se toca
            continue
        events[start] = LightEvent(start, "Volumen bajo", "structure", "color", {"color": color})
        keys[start] = "quiet"
        if resume is not None and back <= len(analysis.grid.times):
            events[back] = LightEvent(back, resume.label, resume.source, resume.fx, dict(resume.params))
            keys[back] = "quiet_end"


def _add_hits(analysis, events: dict, keys: dict, r: dict, palette, ms_between) -> None:
    """Golpes sueltos: apagón → destello en cada golpe → vuelve el efecto que había.
    No pisa los momentos especiales (pre-drop, apagón antes del drop, minidrops) ni otros eventos."""
    hit_rule = pick_rule(r, "hit")
    hits = [h.beat for h in getattr(analysis, "hits", []) or []]
    if not hits or not hit_rule.get("fx"):
        return
    special = {"pre_drop", "roll", "blackout", "mini_blackout", "mini_fill", "mini_roll", "mini_drop", "drop_hit"}
    kicks = {h.beat for h in analysis.hits if getattr(h, "kind", "") == "kick"}

    def active(beat: int) -> int | None:
        return max((b for b in events if b <= beat), default=None)

    # Bombos sueltos en el pre-drop o en el relleno de un hueco: mandan los golpes de verdad
    for e in sorted(events):
        if keys.get(e) in ("pre_drop", "mini_fill", "mini_roll"):
            end = min((x for x in events if x > e), default=e)
            if sum(1 for b in kicks if e <= b < end) >= 2:
                events.pop(e)
                keys.pop(e, None)
    usable = []
    for b in hits:
        a = active(b)
        if b in kicks and a is not None and a != b and keys.get(a) == "mini_blackout":
            usable.append(b)
            continue
        if b in events or (a is not None and keys.get(a) in special):
            continue
        usable.append(b)
    groups: list[list[int]] = []
    for b in usable:
        if groups and b - groups[-1][-1] <= HIT_GROUP_GAP and \
                not any(groups[-1][-1] < e <= b for e in events):     # sin otro evento en medio
            groups[-1].append(b)
        else:
            groups.append([b])
    black = pick_rule(r, "hit_blackout")
    kick = getattr(analysis, "kick", None) or []
    for g in groups:
        prev = active(g[0])
        before = dict(events)                      # eventos de la estructura (sin los golpes)
        for b in g:
            events[b] = LightEvent(b, "Golpe", "structure", hit_rule.get("fx"),
                                   _resolve(hit_rule.get("params", {}), None, palette))
            keys[b] = "hit"
        thump = 0 < g[0] - 1 <= len(kick) and kick[g[0] - 2]      # nunca a oscuras en un bombo
        if black.get("fx") and not thump and g[0] - 1 not in events and (prev is None or g[0] - 1 > prev):
            events[g[0] - 1] = LightEvent(g[0] - 1, "Golpes · apagón", "structure", black.get("fx"),
                                          _resolve(black.get("params", {}), None, palette))
            keys[g[0] - 1] = "hit_blackout"
        # Tras el último golpe vuelve lo que había (si queda sitio antes del siguiente evento).
        back = g[-1] + 1
        nxt = min((b for b in before if b > g[-1]), default=None)
        if prev is None or (nxt is not None and nxt - back < HIT_RESTORE_MIN):
            continue
        old = before[prev]
        params = dict(old.params)
        if old.fx in TEMPORAL_FX and isinstance(params.get("dur_ms"), (int, float)):
            left = params["dur_ms"] - (ms_between(prev, back) or 0)
            if left <= 0:
                continue
            params["dur_ms"] = int(round(left))
        events[back] = LightEvent(back, _goes_on(old.label), "structure", old.fx, params)
        keys[back] = keys.get(prev, "")


class ShowStore:
    """Archivos de eventos en `lights.events_dir` (uno por tema)."""

    def __init__(self, directory: str | Path):
        self.dir = Path(directory)

    def path(self, track_id: str) -> Path:
        safe = "".join(ch for ch in str(track_id) if ch.isalnum() or ch in "-_")
        return self.dir / f"{safe}.json"

    def load(self, track_id: str) -> LightShow | None:
        p = self.path(track_id)
        if not p.exists():
            return None
        return LightShow.from_dict(json.loads(p.read_text(encoding="utf-8")))

    def backup(self, show: LightShow) -> Path | None:
        """Copia de un archivo antes de regenerarlo (`<id>.v<formato>.json`, una por formato): así
        nunca se pierde lo que había, aunque fueran eventos generados cambiados a mano."""
        p = self.path(show.track_id)
        dst = p.with_name(f"{p.stem}.v{show.format_version}.json")
        if dst.exists() or not p.exists():
            return None
        self.dir.mkdir(parents=True, exist_ok=True)
        dst.write_text(json.dumps(show.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
        return dst

    def backups(self, track_id: str) -> list[LightShow]:
        p = self.path(track_id)
        out = []
        for f in sorted(self.dir.glob(f"{p.stem}.v*.json")):
            try:
                out.append(LightShow.from_dict(json.loads(f.read_text(encoding="utf-8"))))
            except (OSError, ValueError):
                continue
        return out

    def save(self, show: LightShow) -> Path:
        self.dir.mkdir(parents=True, exist_ok=True)
        p = self.path(show.track_id)
        tmp = p.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(show.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(p)
        return p
