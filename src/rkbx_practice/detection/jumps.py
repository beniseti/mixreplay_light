"""Saltos de posición con su origen: hot cue, beat jump, botón CUE o a mano.

El salto se ve en la posición; de qué es lo dicen los botones del deck (`DeckState.controls`: Mixxx, y
Rekordbox con la lista de controles de su versión). Sin ellos no se avisa de ningún salto: no se sabría
de qué es. Las vueltas de un loop no cuentan aquí (`loops.py`).

Un botón y el salto que provoca pueden llegar en lecturas distintas, así que cada salto espera
`_WAIT_S` antes de decidirse, y vale lo que se pulsó hasta `_BEFORE_S` antes.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from datetime import datetime

from ..config import DetectionConfig, MixerConfig
from ..events import JumpEvent
from ..state import DeckState, LiveSnapshot
from .volume import effective_volume

MIN_JUMP_S = 0.2
_WAIT_S = 0.12
_BEFORE_S = 0.35
_NEAR_S = 0.12               # caer a esto de un cue es haber saltado a él (con QUANTIZE, hasta un beat)
_DRAG_S = 0.6                # saltos a mano más seguidos que esto son uno solo (arrastrar la onda)


@dataclass
class _Pending:
    t: float
    wall: datetime
    track_id: str | None
    frm: float
    to: float
    bpm: float | None


class JumpDetector:
    def __init__(self, cfg: DetectionConfig, mixer: MixerConfig):
        self.cfg = cfg
        self.mixer = mixer
        self._last: dict[int, tuple[float, DeckState]] = {}
        self._seen: dict[int, deque] = {}                # (t, controles) recientes de cada deck
        self._pending: dict[int, _Pending] = {}
        self._drag: dict[int, JumpEvent] = {}

    def update(self, snap: LiveSnapshot) -> list[JumpEvent]:
        out: list[JumpEvent] = []
        for d in snap.decks:
            seen = self._seen.setdefault(d.deck, deque(maxlen=64))
            if d.controls is not None:
                seen.append((snap.t, d.controls))
            jump = self._jump(snap, d)
            p = self._pending.get(d.deck)
            if p is not None and (jump is not None or snap.t - p.t >= _WAIT_S):
                del self._pending[d.deck]
                out += self._decide(d.deck, p)
            if jump is not None:
                self._pending[d.deck] = jump
            drag = self._drag.get(d.deck)
            if drag is not None and snap.t - drag.t > _DRAG_S + _WAIT_S and d.deck not in self._pending:
                out.append(self._drag.pop(d.deck))
        return out

    def _jump(self, snap: LiveSnapshot, d: DeckState) -> _Pending | None:
        """Salto de un deck que se estaba oyendo."""
        prev = self._last.get(d.deck)
        self._last[d.deck] = (snap.t, d)
        if prev is None or d.controls is None or d.position_s is None:
            return None
        t0, old = prev
        if old.position_s is None or old.track_id != d.track_id or old.track_path != d.track_path \
                or not old.playing:
            return None
        if old.position_s == d.position_s:               # la posición no se refresca en cada lectura
            self._last[d.deck] = prev
            return None
        vol = effective_volume(old, snap.mixer, self.mixer)
        if vol is not None and vol <= self.cfg.fader_zero_threshold:
            return None
        rate = 1.0 + (d.controls.tempo_pct or 0.0) / 100.0
        dt = snap.t - t0
        delta = d.position_s - old.position_s
        if abs(delta - dt * rate) < MIN_JUMP_S + 0.1 * dt or 0 < delta < MIN_JUMP_S:
            return None                                  # lo segundo es un tirón: se paró un momento
        return _Pending(snap.t, snap.wall, d.track_id, old.position_s, d.position_s, d.bpm)

    def _decide(self, deck: int, p: _Pending) -> list[JumpEvent]:
        near = [c for t, c in self._seen[deck] if p.t - _BEFORE_S <= t]
        beat = 60.0 / p.bpm if p.bpm else 60.0 / self.cfg.default_bpm
        kind, pad = "manual", None
        pressed = next((c.jump_pad for c in near if c.jump_pad is not None), None)
        hot = next((c.hot_pad for c in reversed(near) if c.hot_pad), None)
        loops = [(c.loop_in_s, c.loop_out_s) for c in near
                 if c.loop and c.loop_in_s is not None and c.loop_out_s is not None]
        cues = {c.last_cue_s for c in near if c.last_cue_is_hot and c.last_cue_s is not None}
        moved = len({c.last_cue_s for c in near}) > 1
        if any(abs(p.to - a) < _NEAR_S and abs(p.frm - b) < _NEAR_S for a, b in loops):
            return []                                    # una vuelta del loop
        if hot:                                          # con QUANTIZE no cae justo en el cue
            kind, pad = "hot_cue", hot
        elif pressed is not None:
            kind, pad = "beat_jump", pressed or None
        elif any(abs(p.to - a) < beat and p.frm > a for a, _ in loops):
            return []                                    # la vuelta de un loop que se acaba de partir o mover
        elif any(-_NEAR_S <= p.to - c <= (beat if moved else _NEAR_S) for c in cues):
            kind = "hot_cue"
            pad = near[-1].near_hot_cue
        elif near and near[-1].status in (2, 3) and near[-1].cue_s is not None \
                and abs(p.to - near[-1].cue_s) <= _NEAR_S:
            kind = "cue"
        beats = round((p.to - p.frm) / beat, 1)
        if kind == "beat_jump" and abs(beats - round(beats)) < 0.35:
            beats = float(round(beats))
        ev = JumpEvent(deck=deck, track_id=p.track_id, kind=kind, pad=pad, beats=beats, at=p.wall, t=p.t,
                       from_s=round(p.frm, 3), to_s=round(p.to, 3))
        out = []
        drag = self._drag.pop(deck, None)
        if kind == "manual":
            if drag is not None and ev.t - drag.t <= _DRAG_S:
                ev = JumpEvent(deck=deck, track_id=ev.track_id, kind="manual", pad=None, at=drag.at, t=ev.t,
                               beats=round((ev.to_s - drag.from_s) / beat, 1), from_s=drag.from_s, to_s=ev.to_s)
                drag = None
            self._drag[deck] = ev
        else:
            out.append(ev)
        return ([drag] if drag is not None else []) + out

    def flush(self) -> list[JumpEvent]:
        out = [e for deck, p in list(self._pending.items()) for e in self._decide(deck, p)]
        out += self._drag.values()
        self._pending.clear()
        self._drag.clear()
        return out
