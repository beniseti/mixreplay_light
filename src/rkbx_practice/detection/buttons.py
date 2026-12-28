"""Botones de los decks: un evento cada vez que uno se enciende o se apaga (pedido del usuario: «solo muestra
el evento cuando se pulsan, no que estén estáticos»).

Salen de `DeckState.controls` (Rekordbox, Mixxx y Serato). No cuenta lo que cambia solo: al cargar un
tema, al conectar la controladora, o el MASTER que pasa a otro deck porque el suyo se ha parado
o porque se ha puesto o quitado SYNC (en Mixxx, el líder lo decide él entonces). Para saberlo,
cada cambio espera `_WAIT_S` antes de darse por bueno.
"""

from __future__ import annotations

from ..events import ButtonEvent
from ..state import DeckControls, LiveSnapshot

BUTTONS = ("sync", "key_sync", "master", "master_tempo", "slip", "quantize", "phones")
_WAIT_S = 0.3
_LOAD_S = 1.0                # tras cargar un tema, los botones se colocan solos


class ButtonDetector:
    def __init__(self):
        self._last: dict[int, tuple[object, DeckControls]] = {}      # deck → (tema, controles)
        self._loaded: dict[int, float] = {}
        self._stopped: dict[int, float] = {}
        self._synced = -1e9                                          # último cambio de SYNC en cualquier deck
        self._master: int | None = None
        self._pending: list[tuple[ButtonEvent, int | None]] = []     # con el deck que era master

    def update(self, snap: LiveSnapshot) -> list[ButtonEvent]:
        for d in snap.decks:
            key, c, prev = d.track_id or d.track_path, d.controls, self._last.pop(d.deck, None)
            if c is None or not c.status:
                self._loaded[d.deck] = snap.t
                continue
            self._last[d.deck] = (key, c)
            if prev is None or prev[0] != key:
                self._loaded[d.deck] = snap.t
                continue
            if prev[1].status == 1 and c.status != 1:
                self._stopped[d.deck] = snap.t
            if prev[1].sync != c.sync:
                self._synced = snap.t
            for b in BUTTONS:
                old, new = getattr(prev[1], b), getattr(c, b)
                if old is None or new is None or old == new or (b == "master" and not new):
                    continue                                 # del MASTER, solo quién lo coge
                self._pending.append((ButtonEvent(d.deck, d.track_id, b, new, snap.wall, snap.t), self._master))
        self._master = next((n for n, (_, c) in self._last.items() if c.master), self._master)
        ready = [p for p in self._pending if snap.t - p[0].t >= _WAIT_S]
        self._pending = [p for p in self._pending if snap.t - p[0].t < _WAIT_S]
        return [ev for ev, master in ready if self._pressed(ev, master)]

    def _pressed(self, ev: ButtonEvent, master: int | None) -> bool:
        if -_LOAD_S <= self._loaded.get(ev.deck, -1e9) - ev.t <= _WAIT_S:
            return False
        if ev.button == "master" and abs(self._synced - ev.t) <= _WAIT_S:
            return False
        if ev.button == "master" and master is not None:
            return abs(self._stopped.get(master, -1e9) - ev.t) > _LOAD_S and \
                self._loaded.get(master, -1e9) < ev.t - _LOAD_S
        return True

    def flush(self) -> list[ButtonEvent]:
        out = [ev for ev, master in self._pending if self._pressed(ev, master)]
        self._pending = []
        return out
