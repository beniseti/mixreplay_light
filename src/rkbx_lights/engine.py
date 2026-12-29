"""Motor de luces en directo.

En cada sondeo:
1. Deck que manda: el de más volumen efectivo; con los faders iguales, el que
   tiene más graves, luego más agudos y luego más medios; si todo está igual, el último que
   entró (`LeadDeckTracker`).
2. Su posición en el tema (segundos) se adelanta `latency_compensation_ms` (convertido a tiempo
   del tema según el pitch) y se compara con los eventos del archivo del tema (en beats → segundos
   con la rejilla de Rekordbox).
3. Se envían los eventos cruzados desde el sondeo anterior.

No se disparan eventos atrasados: al cambiar de deck que manda, al cambiar de tema, tras un salto
(loop, hot cue, arrastre) o con el deck parado, solo se resincroniza la posición.
"""

from __future__ import annotations

import bisect
import logging
import time
from dataclasses import dataclass, replace
from typing import Callable

from rkbx_practice.config import MixerConfig, DetectionConfig
from .config import LightsConfig
from rkbx_practice.detection.volume import LeadDeckTracker, effective_volume
from rkbx_practice.library.anlz import BeatGrid
from rkbx_practice.state import LiveSnapshot
from .commands import LightCommand, resolve_live
from .show import LightEvent, LightShow
from rkbx_practice.ui.i18n import tr

log = logging.getLogger(__name__)

# Efectos de fondo (se pueden reenviar al engancharse a mitad de una sección); el resto son
# temporales (flash, strobe, build, rainbow…) y no se repiten a destiempo.
BACKGROUND_FX = {"color", "off", "pulse", "breathe", "alternate", "chase", "wave", "twinkle", "melody", "kicks"}
# Efectos que siguen el beat en el ESP32: se les manda la fase (`phase`, 0..1 dentro del beat en el
# momento en que se aplican) y cada compás un `sync` con el BPM y la fase reales.
BEAT_FX = {"pulse", "alternate", "chase", "wave", "twinkle", "melody", "kicks"}
# Los que llevan el dibujo del tema (`levels`) necesitan saber cuántos beats han pasado desde su principio:
# en ellos `phase` puede pasar de 1.
LEVELS_FX = {"melody", "kicks"}

# Cada cuánto se repite el efecto puesto cuando no hay compases que mandar (reposo, deck parado, sin rejilla).
KEEP_S = 4.0

ShowLookup = Callable[[str | None], LightShow | None]
GridLookup = Callable[[str | None], BeatGrid | None]
Sender = Callable[[LightCommand], object]


def beat_time(grid: BeatGrid, beat: float) -> float:
    """Segundos de un beat de la rejilla (1-based); con fracción, entre ese beat y el siguiente."""
    i = int(beat) - 1
    t = grid.times[i]
    frac = beat - int(beat)
    if frac and i + 1 < len(grid.times):
        t += frac * (grid.times[i + 1] - grid.times[i])
    elif frac and i > 0:
        t += frac * (grid.times[i] - grid.times[i - 1])
    return t


@dataclass
class _Held:
    cmd: LightCommand
    t: float                # instante (reloj de las lecturas) en el que su reloj iba por el beat `phase`
    phase: float
    bpm: float

    def beats_at(self, t: float) -> float:
        return max(0.0, self.phase + (t - self.t) * self.bpm / 60.0)


class HeldEffects:
    """Los efectos de fondo que tienen que estar puestos ahora (pedido del usuario, 25 diciembre 2026).

    Un paquete UDP se puede perder, y una placa que perdía el del drop se quedaba apagada hasta el siguiente
    cambio. Cada efecto que cambia el fondo lleva un número, y el `sync` de cada compás repite el efecto con
    su número y los beats que lleva: la placa que no lo tenga lo pone en su sitio; las demás no hacen nada."""

    MAX = 8                 # capas a la vez (subescenas en zonas distintas)

    def __init__(self):
        self.items: list[_Held] = []
        # Sale de la hora: al volver a abrir la app sigue por encima de los números que recuerden las placas.
        self._n = int(time.time() * 10) & 0xFFFFFFFF

    def number(self, cmd: LightCommand, t: float) -> LightCommand:
        """Apunta un efecto que se va a enviar en `t` y lo devuelve con su número si cambia el fondo."""
        from .show import BACKGROUND, CLEARS_BASE, _all_zones
        background = cmd.fx in BACKGROUND
        if not background and cmd.fx not in CLEARS_BASE:
            return cmd
        self._n = (self._n + 1) & 0xFFFFFFFF or 1
        cmd = replace(cmd, n=self._n)
        if _all_zones(cmd.params):
            self.items = []
        else:                                   # solo unas zonas: lo demás sigue puesto debajo
            zones = str(cmd.params["zones"])
            self.items = [h for h in self.items if str(h.cmd.params.get("zones")) != zones]
        if background:
            bpm, phase = cmd.params.get("bpm"), cmd.params.get("phase")
            self.items.append(_Held(cmd, t, float(phase or 0.0),
                                    float(bpm) if isinstance(bpm, (int, float)) and bpm > 1 else 128.0))
            self.items = self.items[-self.MAX:]
        return cmd

    def syncs(self, t: float, bpm: float | None = None) -> list[LightCommand]:
        """Los `sync` de este instante, uno por efecto puesto. `bpm`: en el primer beat de un compás, el del
        deck (los beats se redondean); sin él, solo se repite el efecto con su propio reloj."""
        out = []
        for h in self.items:
            beats = h.beats_at(t)
            punch = beats < 0.1                 # justo al empezar: con su arranque fuerte
            h.t, h.phase = t, float(round(beats)) if bpm else round(beats, 3)
            h.bpm = float(bpm) if bpm else h.bpm
            params = {k: v for k, v in h.cmd.params.items() if k not in ("bpm", "phase") and (punch or k != "punch")}
            out.append(LightCommand("sync", {"bpm": round(h.bpm, 2), "phase": h.phase, "set": h.cmd.fx, **params},
                                    n=h.cmd.n))
        if not out and bpm:
            out.append(LightCommand("sync", {"bpm": round(float(bpm), 2), "phase": 0.0}))
        return out


class LightsEngine:
    def __init__(self, cfg: LightsConfig, mixer: MixerConfig, detection: DetectionConfig,
                 shows: ShowLookup, grids: GridLookup, send: Sender,
                 track_bpm: Callable[[str | None], float | None] | None = None,
                 track_palette: Callable[[str | None], dict | None] | None = None,
                 schedule: Callable[[float, Callable[[], object]], object] | None = None,
                 poll_s: float = 0.02):
        """`schedule(delay_s, fn)`: si se da, los eventos que caen entre dos sondeos se envían
        en su momento exacto (si no, se envían en el sondeo en que se cruzan)."""
        self.cfg = cfg
        self.track_palette = track_palette or (lambda _tid: None)
        self.schedule = schedule
        self.poll_s = poll_s
        self._grid: BeatGrid | None = None
        self._next = 0                          # siguiente evento por enviar
        self._next_beat = 0                     # siguiente beat de la rejilla (sync / metrónomo)
        self.metronome = False                  # calibración: un destello en cada beat
        self.mixer = mixer
        self.shows = shows
        self.grids = grids
        self.send = send
        self.track_bpm = track_bpm or (lambda _tid: None)
        self.lead = LeadDeckTracker(detection.fader_zero_threshold, cfg.lead_tie_tolerance)
        self._key: tuple | None = None          # (deck, track_id) que estamos siguiendo
        self._last_pos: float | None = None
        self._times: list[float] = []
        self._events: list[LightEvent] = []
        self.lead_deck: int | None = None
        self.last_sent: tuple[LightEvent, float] | None = None
        self.enabled = cfg.enabled
        self.status = tr("Luces sin datos todavía.")
        self._mode: tuple | None = None         # situación del último efecto automático enviado
        from .show import BaseTracker
        self._base = BaseTracker()              # fondo puesto: no se reenvía uno igual (pedido del usuario)
        self._held = HeldEffects()              # fondos puestos, para repetirlos en cada compás
        self._now = 0.0                         # instante de la lectura en curso
        self._kept_at = 0.0                     # última vez que se mandó o repitió un efecto
        self._sent_at: dict = {}                # firma → instante de envío: dos iguales a la vez, uno

    # ------------------------------------------------------------------
    def _load(self, track_id: str | None, track_path: str | None) -> str | None:
        """Carga eventos y tiempos. Devuelve el motivo si no hay nada que disparar."""
        show = self.shows(track_id)
        grid = self.grids(track_path)
        self._grid = grid
        self._events, self._times = [], []
        if show is None:
            return "no_show"
        if grid is None:
            return "no_grid"
        evs = [e for e in show.timeline() if e.fx and 1 <= e.beat <= len(grid.times)]
        if not evs:
            return "no_fx"
        self._events = evs
        self._times = [beat_time(grid, e.beat) for e in evs]
        return None

    def _set_status(self, text: str) -> None:
        self.status = text

    # --- construcción y envío de comandos ----------------------------------
    def _phase_at(self, pos: float) -> float | None:
        g = self._grid
        if g is None or len(g.times) < 2:
            return None
        j = bisect.bisect_right(g.times, pos) - 1
        if j < 0 or j + 1 >= len(g.times):
            return None
        span = g.times[j + 1] - g.times[j]
        return round((pos - g.times[j]) / span, 3) if span > 0 else 0.0

    def _make(self, fx: str, params: dict, bpm: float | None, pos: float | None,
              track_id: str | None = None, since: float | None = None) -> LightCommand:
        """`since`: beat en que empezó el efecto, si se manda más tarde (engancharse a mitad)."""
        from .palette import apply_palette
        p = resolve_live(apply_palette(dict(params), self.track_palette(track_id)), bpm)
        if fx in BEAT_FX and pos is not None and "phase" not in p:
            ph = self._phase_at(pos)
            if ph is not None and since is not None and fx in LEVELS_FX and self._grid is not None:
                ph = round(max(0.0, bisect.bisect_right(self._grid.times, pos) + ph - since), 3)
            if ph is not None:
                p["phase"] = ph
        return LightCommand(fx, p)

    def _dispatch(self, cmd: LightCommand, delay_s: float = 0.0, when: float | None = None) -> bool:
        """Envía (o programa) `cmd`; no envía un fondo igual al que ya está ni dos iguales a la vez."""
        from .show import signature
        sig = signature(cmd.fx, cmd.params)
        if when is not None and sig is not None:
            if self._sent_at.get(sig) is not None and abs(self._sent_at[sig] - when) < 1e-3:
                return False
            self._sent_at = {k: v for k, v in self._sent_at.items() if abs(v - when) < 1.0}
            self._sent_at[sig] = when
        if self._base.repeats(cmd.fx, cmd.params):
            return False
        self._send_now(cmd, delay_s)
        return True

    def _send_now(self, cmd: LightCommand, delay_s: float = 0.0) -> None:
        if cmd.fx != "sync":
            cmd = self._held.number(cmd, self._now + delay_s)
        self._kept_at = self._now + delay_s
        if self.schedule is not None and delay_s > 0.002:
            self.schedule(delay_s, lambda c=cmd: self.send(c))
        else:
            self.send(cmd)

    def resync(self) -> None:
        """En el próximo sondeo se vuelve a enviar el efecto que toca ahora (fondo de la sección
        actual, efecto básico o reposo), p. ej. tras cambiar el montaje o reiniciarse el ESP32."""
        self._last_pos = None
        self._mode = None
        self._base = type(self._base)()

    # --- efectos básicos -------------------------------------------------
    def _send_rule(self, mode: tuple, rule: dict, label: str, t: float, bpm: float | None,
                   pos: float | None = None, track_id: str | None = None) -> None:
        """Envía `rule` una sola vez por situación `mode` (no en cada sondeo)."""
        if self._mode == mode or not rule or not rule.get("fx"):
            self._mode = mode
            return
        self._mode = mode
        cmd = self._make(rule["fx"], dict(rule.get("params", {})), bpm, pos, track_id)
        self._base.sig = None                   # situación nueva: se envía siempre
        self._dispatch(cmd)
        self.last_sent = (LightEvent(0, label, "auto", cmd.fx, cmd.params), t)

    def _catch_up(self, ahead: float, key: tuple, t: float, bpm: float | None,
                  track_id: str | None = None) -> None:
        """Al engancharse a un tema ya empezado: el último efecto de fondo de la sección actual
        (los temporales —flash, strobe, build…— no se repiten a destiempo); si aún no ha llegado
        ninguno, el efecto básico."""
        j = bisect.bisect_right(self._times, ahead)
        for ev in reversed(self._events[:j]):
            if ev.fx in BACKGROUND_FX:
                if self._mode != ("show", key, ev.beat):
                    self._mode = ("show", key, ev.beat)
                    params = {k: v for k, v in ev.params.items() if k != "punch"}   # sin arranque fuerte a destiempo
                    cmd = self._make(ev.fx, params, bpm, ahead, track_id, since=ev.beat)
                    self._base.sig = None           # al engancharse se envía siempre
                    self._dispatch(cmd)
                    self.last_sent = (ev, t)
                return
        self._send_rule(("fallback", key), self.cfg.fallback, tr("Efecto básico"), t, bpm, ahead, track_id)

    def update(self, snap: LiveSnapshot) -> list[LightEvent]:
        self._now = snap.t
        fired = self._update(snap)
        # Sin compases (reposo, deck parado, sin rejilla) también se repite lo que está puesto.
        if self.enabled and not self.metronome and not 0 <= snap.t - self._kept_at < KEEP_S:
            self._kept_at = snap.t
            for cmd in self._held.syncs(snap.t):
                self._send_now(cmd)
        return fired

    def _update(self, snap: LiveSnapshot) -> list[LightEvent]:
        if not self.enabled:
            self._set_status(tr("Luces apagadas."))
            self._mode = None
            return []
        # Solo cuenta lo que suena: un deck parado con el fader arriba no manda (visto en real).
        # Tampoco un deck vacío: en Mixxx los faders están arriba al abrir y quitaba el mando al que suena.
        volumes = {d.deck: effective_volume(d, snap.mixer, self.mixer) for d in snap.decks}
        for d in snap.decks:
            empty = not (d.track_id or d.track_path) and volumes[d.deck] is not None
            if d.playing is False or empty:
                volumes[d.deck] = 0.0
        lead = self.lead.update(snap.t, volumes, snap.decks)
        self.lead_deck = lead
        if lead is None:
            self._key, self._last_pos = None, None
            if all(v is None for v in volumes.values()):
                self._set_status(tr("No se leen los faders de tu programa de DJ."))
            else:
                self._set_status(tr("No suena ningún deck: luces de reposo."))
            self._send_rule(("idle",), self.cfg.idle, tr("Reposo"), snap.t, None)
            return []
        d = snap.deck(lead)
        if d is None or not (d.track_id or d.track_path):
            self._set_status(tr("Manda el deck {lead}, pero no tiene tema cargado: efecto de reposo.", lead=lead))
            self._send_rule(("idle",), self.cfg.idle, tr("Reposo"), snap.t, None)
            return []
        key = (lead, d.track_id or d.track_path)
        if d.position_s is None:
            self._set_status(tr("Manda el deck {lead}, pero no se lee su posición: efecto básico.", lead=lead))
            self._send_rule(("fallback", key), self.cfg.fallback, tr("Efecto básico"), snap.t, d.bpm,
                            None, d.track_id)
            return []
        reason = None
        if key != self._key or not self._events:
            if key != self._key:
                self._key = key
                self._last_pos = None
            # El archivo o la rejilla pueden llegar más tarde (lectura en segundo plano).
            reason = self._load(d.track_id, d.track_path)
        if not self._events:
            # Hasta que se carguen los eventos del tema (o si no tiene): efecto básico.
            self._last_pos = None
            if d.track_id is None:
                reason = "unknown"
            self._set_status({
                "unknown": tr("Deck {lead}: no se reconoce el tema (¿está en la biblioteca?) · efecto básico",
                              lead=lead),
                "no_show": tr("Deck {lead}: preparando el archivo de luces (o no hay análisis) · efecto básico",
                              lead=lead),
                "no_grid": tr("Deck {lead}: leyendo la rejilla de beats · efecto básico", lead=lead),
                "no_fx": tr("Deck {lead}: el tema no tiene eventos con efecto · efecto básico", lead=lead),
            }.get(reason or "no_show", tr("Deck {lead}: sin eventos · efecto básico", lead=lead)))
            self._send_rule(("fallback", key), self.cfg.fallback, tr("Efecto básico"), snap.t, d.bpm,
                            d.position_s, d.track_id)
            return []
        # Adelanto por latencia, en tiempo del tema (el pitch acelera o frena el tema).
        rate = 1.0
        orig = self.track_bpm(d.track_id)
        if d.bpm and orig:
            rate = d.bpm / orig
        ahead = d.position_s + self.cfg.latency_compensation_ms / 1000.0 * rate
        last = self._last_pos
        self._last_pos = ahead
        j_next = bisect.bisect_right(self._times, ahead)
        nxt = self._events[j_next] if j_next < len(self._events) else None
        from .catalog import effect_name, event_name        # aquí: el catálogo usa este módulo
        nxt_txt = (tr("próximo: {label} → {fx} en {s:.1f} s", label=event_name(nxt.label), fx=effect_name(nxt.fx),
                      s=self._times[j_next] - ahead)
                   if nxt else tr("no quedan eventos en el tema"))
        grid_times = self._grid.times if self._grid is not None else []
        if last is None or d.jumped or ahead < last:
            # Enganche (tema nuevo, cambio de deck, salto): efecto de la sección actual, sin
            # disparar eventos atrasados.
            self._next = j_next
            self._next_beat = bisect.bisect_right(grid_times, ahead)
            self._catch_up(ahead, key, snap.t, d.bpm, d.track_id)
            self._set_status(tr("Deck {lead} sincronizado · {next}", lead=lead, next=nxt_txt))
            return []
        if d.playing is False:
            self._set_status(tr("Deck {lead} parado · {next}", lead=lead, next=nxt_txt))
            return []
        # Con planificador, se mira un poco más allá del sondeo actual y cada evento sale en su
        # milisegundo exacto (si no, hasta `poll_s` tarde).
        horizon = self.poll_s * rate * 1.5 if self.schedule is not None else 0.0
        limit = ahead + horizon
        fired = []
        while self._next < len(self._events) and self._times[self._next] <= limit:
            ev, t_ev = self._events[self._next], self._times[self._next]
            self._next += 1
            fired.append(ev)
            if self.metronome or not ev.fx:
                continue
            cmd = self._make(ev.fx, dict(ev.params), d.bpm, t_ev, d.track_id)
            if self._dispatch(cmd, max(0.0, (t_ev - ahead) / rate), when=t_ev):
                self.last_sent = (ev, snap.t)
            self._mode = ("show", key, ev.beat)
        # Beats de la rejilla: `sync` en cada compás (BPM y fase reales al ESP32, y el efecto que tiene
        # que estar puesto) y metrónomo.
        numbers = self._grid.beat_numbers if self._grid is not None else []
        while self._next_beat < len(grid_times) and grid_times[self._next_beat] <= limit:
            b = self._next_beat
            self._next_beat += 1
            delay = max(0.0, (grid_times[b] - ahead) / rate)
            if self.metronome:
                self._dispatch(LightCommand("flash", {"color": "blanco", "dur_ms": 80}), delay)
            elif numbers[b] == 1 and d.bpm:
                for cmd in self._held.syncs(snap.t + delay, float(d.bpm)):
                    self._send_now(cmd, delay)
        if self.metronome:
            self._set_status(tr("Calibración: destello en cada beat · latencia {ms} ms",
                                ms=self.cfg.latency_compensation_ms))
            return fired
        self._set_status(tr("Deck {lead} sonando · {n} eventos · {next}", lead=lead, n=len(self._events), next=nxt_txt))
        return fired
