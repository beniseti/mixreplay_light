"""Mensajes MIDI de las controladoras (para leer los mandos mientras se usa Serato).

Cada perfil dice qué mensaje manda cada mando. Valores de 14 bits: MSB en un CC y LSB en otro
(el LSB llega justo detrás del MSB). DDJ-FLX4 (y DDJ-400, misma disposición), comprobado con el
mapeo de Mixxx ``res/controllers/Pioneer-DDJ-FLX4.midi.xml``: canal = deck (0xB0 deck 1,
0xB1 deck 2), mixer en canal 7 (0xB6). Sin comprobar en real con Serato: la FLX4 debería
mandar lo mismo en cualquier programa (los mensajes son de la controladora, no del programa).
"""

from __future__ import annotations

import threading
from dataclasses import dataclass, field


@dataclass(frozen=True)
class ControllerProfile:
    name: str
    # (status, cc_msb, cc_lsb) → (deck o 0 para global, dato)
    controls: dict[tuple[int, int], tuple[int, str]]      # (status, cc_msb) → (deck, dato)
    lsb: dict[tuple[int, int], int]                       # (status, cc_lsb) → cc_msb
    # (status nota, nota) → deck del botón PLAY
    play: dict[tuple[int, int], int] = field(default_factory=dict)


def _flx4() -> ControllerProfile:
    controls: dict = {}
    lsb: dict = {}
    for deck, st in ((1, 0xB0), (2, 0xB1)):
        for msb, name in ((0x13, "fader"), (0x07, "eq_high"), (0x0B, "eq_mid"), (0x0F, "eq_low"),
                          (0x04, "gain"), (0x00, "tempo")):
            controls[(st, msb)] = (deck, name)
            lsb[(st, msb + 0x20)] = msb
    controls[(0xB6, 0x1F)] = (0, "crossfader")
    lsb[(0xB6, 0x3F)] = 0x1F
    return ControllerProfile("DDJ-FLX4", controls, lsb, play={(0x90, 0x0B): 1, (0x91, 0x0B): 2})


PROFILES = {"ddj-flx4": _flx4, "ddj-400": _flx4}


def profile(name: str) -> ControllerProfile:
    try:
        return PROFILES[name.lower()]()
    except KeyError as exc:
        raise ValueError(f"Controladora sin perfil MIDI: {name} (hay: {', '.join(PROFILES)})") from exc


class ControllerState:
    """Posición de los mandos según los mensajes MIDI (0..1; el tempo, −1..+1 con 0 = centro)."""

    def __init__(self, prof: ControllerProfile):
        self.prof = prof
        self._lock = threading.Lock()
        self._msb: dict[tuple[int, int], int] = {}
        self.values: dict[tuple[int, str], float] = {}
        self.play_presses: dict[int, int] = {}      # nº de pulsaciones de PLAY por deck

    def feed(self, data: list[int]) -> None:
        if len(data) < 3:
            return
        st, d1, d2 = data[0], data[1], data[2]
        with self._lock:
            key = (st, d1)
            if key in self.prof.controls:
                self._msb[key] = d2
                self._set(key, d2 << 7)
            elif key in self.prof.lsb:
                mkey = (st, self.prof.lsb[key])
                self._set(mkey, (self._msb.get(mkey, 0) << 7) | d2)
            elif key in self.prof.play and d2 > 0:
                deck = self.prof.play[key]
                self.play_presses[deck] = self.play_presses.get(deck, 0) + 1

    def _set(self, mkey: tuple[int, int], raw14: int) -> None:
        deck, name = self.prof.controls[mkey]
        v = raw14 / 16383.0
        if name == "tempo":
            v = v * 2.0 - 1.0
        self.values[(deck, name)] = v

    def get(self, deck: int, name: str) -> float | None:
        with self._lock:
            return self.values.get((deck, name))

    def presses(self, deck: int) -> int:
        with self._lock:
            return self.play_presses.get(deck, 0)
