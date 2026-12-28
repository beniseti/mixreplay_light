"""Efectos de la controladora durante la sesión (pedido del usuario: grabarlos y verlos en la
revisión).

- **Beat FX**: un intervalo por cada vez que se enciende (ON → OFF), con el efecto, los beats
  que se usaron, el canal (y su deck) y el nivel máximo del knob LEVEL/DEPTH.
- **Sound Color FX**: por deck, un intervalo mientras el knob COLOR está fuera del centro
  (más de `color_fx_threshold`), con el lado (izquierda = «low», derecha = «high») y lo máximo
  que se giró.

Rekordbox tiene seis (FX1 y FX2, con tres cada una), Mixxx cuatro unidades de cuatro, y pueden sonar varios a la
vez: si se saben (`MixerState.fx_slots`), hay un intervalo por cada uno. Si no, uno solo, con lo que diga la tabla.

Solo funcionan si la tabla de offsets de la versión tiene esos campos (`beat_fx_on`,
`color_fx`…); si no, no se genera nada. Intervalos de menos de `fx_min_duration_s` se descartan.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from ..config import DetectionConfig
from ..events import BeatFxEvent, ColorFxEvent, PadFxEvent
from ..state import LiveSnapshot


def _channel_deck(channel: str | None) -> int | None:
    try:
        n = int(str(channel).strip())
    except (TypeError, ValueError):
        return None
    return n if 1 <= n <= 4 else None


@dataclass
class _BeatFx:
    t: float
    wall: datetime
    fx: str | None
    channel: str | None
    deck: int | None
    track_id: str | None
    beats: list[str] = field(default_factory=list)
    level_max: float | None = None
    guessed: bool = False

    def note(self, fx: str | None, beat: str | None, level: float | None) -> None:
        if self.fx is None:
            self.fx = fx
        if beat and (not self.beats or self.beats[-1] != beat):
            self.beats.append(beat)
        if level is not None:
            self.level_max = max(self.level_max or 0.0, float(level))


def _loudest_deck(snap: LiveSnapshot) -> int | None:
    """Sin canal (p. ej. la DDJ-FLX4, cuyo canal son varios botones): el deck que suena con el fader
    más alto."""
    best = None
    for d in snap.decks:
        if d.playing and d.track_id is not None and (d.fader or 0.0) > 0.05:
            if best is None or (d.fader or 0.0) > (best.fader or 0.0):
                best = d
    return best.deck if best else None


@dataclass
class _ColorFx:
    t: float
    wall: datetime
    fx: str | None
    track_id: str | None
    depth: float = 0.0
    side: str = "low"


class EffectsDetector:
    def __init__(self, cfg: DetectionConfig):
        self.cfg = cfg
        self._beat: dict[str, _BeatFx] = {}    # «FX1-2», o «» si no se sabe cuál es
        self._color: dict[int, _ColorFx] = {}
        self._pads: dict[int, tuple] = {}      # deck → (pad, t, hora, tema)
        self._last: tuple[float, datetime] | None = None

    def update(self, snap: LiveSnapshot) -> list:
        out: list = []
        m = snap.mixer
        self._last = (snap.t, snap.wall)
        # ---- Beat FX
        # DDJ-FLX4 (visto en real): no hay un ON global, sino uno por canal (`fx_on` de cada deck).
        on_decks = [d.deck for d in snap.decks if d.beat_fx_on]
        per_channel = any(d.beat_fx_on is not None for d in snap.decks)
        slots = {s.name: s for s in m.fx_slots or () if s.on and (s.decks or s.master)}
        for name, s in slots.items():
            b = self._beat.get(name)
            if b is not None and s.fx is not None and b.fx is not None and s.fx != b.fx:
                out += self._end_beat(name, snap.t, snap.wall)       # cambia de efecto sin apagarlo
                b = None
            if b is None:
                # los canales donde se oye; con la unidad puesta en varios, solo los que están sonando
                heard = [n for n in s.decks if (d := snap.deck(n)) is not None and d.playing] or list(s.decks)
                deck = heard[0] if len(heard) == 1 else None
                d = snap.deck(deck) if deck else None
                b = self._beat[name] = _BeatFx(snap.t, snap.wall, s.fx, "+".join(map(str, heard)) or "MASTER", deck,
                                               d.track_id if d else None)
            b.note(s.fx, s.beat, s.level)
        if not slots and (on_decks or (m.beat_fx_on and not per_channel)):
            b = self._beat.get("")
            if b is None:
                deck = _channel_deck(m.beat_fx_channel)
                channel = m.beat_fx_channel
                guessed = False
                if on_decks:
                    channel = "+".join(str(n) for n in on_decks)
                    deck = on_decks[0] if len(on_decks) == 1 else None
                elif deck is None and not m.beat_fx_channel:
                    deck = _loudest_deck(snap)
                    guessed = deck is not None
                d = snap.deck(deck) if deck else None
                b = self._beat[""] = _BeatFx(snap.t, snap.wall, m.beat_fx_type, channel, deck,
                                             d.track_id if d else None, guessed=guessed)
            b.note(m.beat_fx_type, m.beat_fx_beat, m.beat_fx_level)
            slots = {"": None}
        for name in [n for n in self._beat if n not in slots]:
            out += self._end_beat(name, snap.t, snap.wall)
        # ---- Sound Color FX (por deck)
        for d in snap.decks:
            v = d.color_fx
            cur = self._color.get(d.deck)
            depth = abs(v - 0.5) * 2 if v is not None else 0.0
            if v is not None and abs(v - 0.5) > self.cfg.color_fx_threshold:
                if cur is None:
                    cur = self._color[d.deck] = _ColorFx(snap.t, snap.wall, m.color_fx_type, d.track_id)
                if cur.fx is None and m.color_fx_type:
                    cur.fx = m.color_fx_type
                if depth >= cur.depth:
                    cur.depth, cur.side = depth, ("low" if v < 0.5 else "high")
            elif cur is not None:
                out += self._end_color(d.deck, snap.t, snap.wall)
            pad = d.controls.pad_fx if d.controls is not None else None
            held = self._pads.get(d.deck)
            if held is not None and held[0] != pad:
                out += self._end_pad(d.deck, snap.t, snap.wall)
            if pad is not None and d.deck not in self._pads and d.playing:
                self._pads[d.deck] = (pad, snap.t, snap.wall, d.track_id)
        return out

    def _end_pad(self, deck: int, t: float, wall: datetime) -> list:
        pad, t0, w0, track_id = self._pads.pop(deck)
        return [PadFxEvent(deck=deck, track_id=track_id, pad=pad, start=w0, end=wall, t_start=t0, t_end=t)]

    def _end_beat(self, name: str, t: float, wall: datetime) -> list:
        b = self._beat.pop(name, None)
        if b is None or t - b.t < self.cfg.fx_min_duration_s:
            return []
        return [BeatFxEvent(fx=b.fx, beats=tuple(b.beats), channel=b.channel, deck=b.deck,
                            track_id=b.track_id, level_max=b.level_max, start=b.wall, end=wall,
                            t_start=b.t, t_end=t, deck_guessed=b.guessed, slot=name or None)]

    def _end_color(self, deck: int, t: float, wall: datetime) -> list:
        c = self._color.pop(deck, None)
        if c is None or t - c.t < self.cfg.fx_min_duration_s:
            return []
        return [ColorFxEvent(deck=deck, track_id=c.track_id, fx=c.fx, side=c.side,
                             depth_max=round(c.depth, 3), start=c.wall, end=wall, t_start=c.t, t_end=t)]

    def flush(self) -> list:
        if self._last is None:
            return []
        t, wall = self._last
        out = [e for name in list(self._beat) for e in self._end_beat(name, t, wall)]
        for deck in list(self._color):
            out += self._end_color(deck, t, wall)
        for deck in list(self._pads):
            out += self._end_pad(deck, t, wall)
        return out
