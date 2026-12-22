"""Volumen efectivo de cada deck y deck que "manda" (para luces en el futuro).

`volumen = fader_canal` y, si el crossfader está activado,
`fader_canal × factor_crossfader` según el lado asignado al deck (A, B o THRU).
Curva del crossfader: lineal hasta el centro (el lado propio no se atenúa
hasta pasar el centro). Si hace falta otra curva, se cambia solo aquí.
"""

from __future__ import annotations

from typing import Iterable

from ..config import MixerConfig
from ..state import DeckState, MixerState


def crossfader_factor(side: str, position: float | None) -> float:
    if position is None or side.upper() == "THRU":
        return 1.0
    x = min(1.0, max(0.0, position))
    if side.upper() == "A":
        return 1.0 if x <= 0.5 else (1.0 - x) * 2.0
    if side.upper() == "B":
        return 1.0 if x >= 0.5 else x * 2.0
    return 1.0


def effective_volume(deck: DeckState, mixer: MixerState, cfg: MixerConfig) -> float | None:
    if deck.fader is None:
        return None
    vol = deck.fader
    if cfg.crossfader_enabled:
        side = cfg.crossfader_assign.get(str(deck.deck), "THRU")
        vol *= crossfader_factor(side, mixer.crossfader)
    return vol


class LeadDeckTracker:
    """Deck con más volumen efectivo. Con los faders iguales se comparan los EQ, por este orden:
    graves, agudos y medios (manda el que lo tiene más alto). Si también están iguales (o no se
    leen), el último que entró (superó el umbral)."""

    EQ_ORDER = ("eq_low", "eq_high", "eq_mid")

    def __init__(self, threshold: float, tie_epsilon: float = 1e-3):
        self.threshold = threshold
        self.tie_epsilon = tie_epsilon
        self._entered_at: dict[int, float] = {}

    def _highest(self, values: dict[int, float]) -> list[int]:
        """Decks con el valor más alto (los que están a menos de la tolerancia cuentan como iguales)."""
        top = max(values.values())
        return [d for d, v in values.items() if top - v <= self.tie_epsilon + 1e-9]

    def update(self, t: float, volumes: dict[int, float | None],
               decks: Iterable[DeckState] = ()) -> int | None:
        for d, v in volumes.items():
            if v is not None and v > self.threshold:
                self._entered_at.setdefault(d, t)
            else:
                self._entered_at.pop(d, None)
        audible = {d: v for d, v in volumes.items() if v is not None and v > self.threshold}
        if not audible:
            return None
        tied = self._highest(audible)
        by_deck = {d.deck: d for d in decks}
        for band in self.EQ_ORDER:
            if len(tied) == 1:
                break
            eq = {d: getattr(by_deck.get(d), band, None) for d in tied}
            if all(v is not None for v in eq.values()):     # si falta en alguno, no se puede comparar
                tied = self._highest(eq)
        return max(tied, key=lambda d: (self._entered_at.get(d, 0.0), d))
