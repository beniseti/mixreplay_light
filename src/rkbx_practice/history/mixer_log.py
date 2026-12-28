"""Registro del mezclador durante la grabación: faders y EQ (HI/MID/LOW) de cada deck en el tiempo.

Pedido del usuario: ver en la revisión «el % de EQs que se están mezclando en cada momento» para
saber cómo mejorar. Se guarda en `<sesión>.mix.json`, aparte del JSON de la sesión (puede ocupar
unos MB en una sesión larga).

Para no guardar 50 muestras por segundo sin necesidad, se guarda una muestra solo si algún valor
cambia (más de `eps`) o han pasado `keepalive_s`, y como mucho una cada `min_interval_s`.
Formato: `columns` = ["t", "d1_fader", "d1_high", "d1_mid", "d1_low", "d1_playing", "d1_gain",
"d1_color", "d1_pos", "d2_fader", …, "fx_on", "fx_level"] (versión 2: TRIM, knob COLOR y Beat FX;
versión 3: posición de cada deck y `waves`, la onda de 3 bandas de cada tema cargado); al final, si
Rekordbox da sus botones, "d1_shift" (semitonos que suena por encima de su tono), "d1_sync" y
"d1_phones" (preescucha) de cada deck,
`initial` = temas que ya estaban en los decks al empezar a grabar (no tienen evento de carga),
`samples` = filas con `t` en segundos desde el inicio de la sesión; null = sin dato.
"""

from __future__ import annotations

from datetime import datetime

FIELDS = ("fader", "eq_high", "eq_mid", "eq_low", "playing", "gain", "color_fx", "position_s", "bpm")
SHORT = {"fader": "fader", "eq_high": "high", "eq_mid": "mid", "eq_low": "low", "playing": "playing",
         "gain": "gain", "color_fx": "color", "position_s": "pos", "bpm": "bpm"}
# La posición (versión 3, para la onda bajo cada plato) avanza sola mientras suena: no cuenta como
# cambio salvo un salto (loop, hot cue…) de más de JUMP_S respecto a lo esperado; entre muestras,
# la revisión la interpola.
JUMP_S = 0.15
# Globales (después de los decks): Beat FX encendido (0/1) y su nivel
GLOBALS = (("fx_on", "beat_fx_on"), ("fx_level", "beat_fx_level"))
# Botones de cada deck (state.DeckControls), al final de la fila; sin ningún dato, no se guardan
CONTROLS = (("shift", "key_shift"), ("sync", "sync"), ("phones", "phones"))
# Nivel de cada efecto mientras está encendido (state.FxSlot), detrás de los botones. Rekordbox tiene dos
# unidades de tres; Mixxx, cuatro de cuatro
FX_SLOTS = tuple(f"FX{u}-{s}" for u in (1, 2, 3, 4) for s in (1, 2, 3, 4))


class MixerLog:
    def __init__(self, decks: int, started: datetime, min_interval_s: float = 0.05,
                 keepalive_s: float = 2.0, eps: float = 0.004):
        self.decks = decks
        self.started = started
        self.min_interval_s = min_interval_s
        self.keepalive_s = keepalive_s
        self.eps = eps
        self.samples: list[list] = []
        self._last_row: list | None = None
        self._last_t = -1e9
        self.waves: dict[str, dict] = {}      # ruta ANLZ → onda de 3 bandas (library/waveform.py)
        self.initial: list[dict] = []         # temas ya cargados al empezar (deck, t, título, ruta…)
        self.extras: dict[str, object] = {}   # datos de complementos (p. ej. «lights»: análisis por tema)
        n = len(FIELDS)
        self._pos_idx = {k * n + FIELDS.index("position_s") for k in range(decks)}
        self._play_idx = {k * n + FIELDS.index("playing"): k * n + FIELDS.index("position_s")
                          for k in range(decks)}

    @property
    def columns(self) -> list[str]:
        return (["t"] + [f"d{n}_{SHORT[f]}" for n in range(1, self.decks + 1) for f in FIELDS]
                + [name for name, _ in GLOBALS]
                + [f"d{n}_{name}" for n in range(1, self.decks + 1) for name, _ in CONTROLS]
                + [f"{name}_level" for name in FX_SLOTS])

    def column(self, name: str) -> list[tuple[float, float | None]]:
        """(t, valor) de una columna en todas las muestras."""
        i = self.columns.index(name)
        return [(s[0], s[i]) for s in self.samples]

    def _row(self, snapshot) -> list:
        row = []
        for n in range(1, self.decks + 1):
            d = snapshot.deck(n)
            for f in FIELDS:
                v = getattr(d, f, None) if d is not None else None
                if f == "playing":
                    row.append(None if v is None else int(bool(v)))
                elif f in ("position_s", "bpm"):
                    row.append(None if v is None else round(float(v), 2))
                else:
                    row.append(None if v is None else round(float(v), 3))
        mixer = getattr(snapshot, "mixer", None)
        for _, attr in GLOBALS:
            v = getattr(mixer, attr, None)
            if attr == "beat_fx_on" and getattr(mixer, "fx_slots", None) is None and any(
                    getattr(d, "beat_fx_on", None) is not None for d in snapshot.decks):
                v = any(getattr(d, "beat_fx_on", None) for d in snapshot.decks)   # ON por canal
            row.append(None if v is None else (int(bool(v)) if attr == "beat_fx_on" else round(float(v), 3)))
        for n in range(1, self.decks + 1):
            c = getattr(snapshot.deck(n), "controls", None)
            for _, attr in CONTROLS:
                v = getattr(c, attr, None)
                row.append(None if v is None else int(v))
        slots = {s.name: s for s in getattr(mixer, "fx_slots", None) or ()}
        row += [slots[name].level if name in slots and slots[name].on else None for name in FX_SLOTS]
        return row

    def _changed(self, row: list, dt: float = 0.0) -> bool:
        if self._last_row is None:
            return True
        last = self._last_row
        for i, (a, b) in enumerate(zip(row, last)):
            if (a is None) != (b is None):
                return True
            if a is None:
                continue
            if i in self._pos_idx:
                continue
            if abs(a - b) > self.eps:
                return True
        for pi, xi in self._play_idx.items():      # saltos de posición
            a, b = row[xi], last[xi]
            if a is None or b is None:
                continue
            expected = b + (dt if last[pi] else 0.0)
            if abs(a - expected) > JUMP_S + 0.1 * dt:
                return True
        return False

    def add(self, snapshot) -> None:
        t = (snapshot.wall - self.started).total_seconds()
        if t < 0 or t - self._last_t < self.min_interval_s:
            return
        row = self._row(snapshot)
        if not self._changed(row, t - self._last_t) and t - self._last_t < self.keepalive_s:
            return
        self.samples.append([round(t, 3)] + row)
        self._last_row, self._last_t = row, t

    def cut_after(self, t_end: float) -> None:
        self.samples = [s for s in self.samples if s[0] <= t_end]

    def to_dict(self) -> dict:
        columns, samples = self.columns, self.samples
        base = 1 + self.decks * len(FIELDS) + len(GLOBALS)
        keep = [i for i in range(len(columns)) if i < base or any(s[i] is not None for s in samples)]
        if len(keep) < len(columns):
            columns, samples = [columns[i] for i in keep], [[s[i] for i in keep] for s in samples]
        out = {"format_version": 3, "started_at": self.started.isoformat(timespec="milliseconds"),
               "decks": self.decks, "columns": columns, "samples": samples}
        if self.initial:
            out["initial"] = self.initial
        if self.waves:
            out["waves"] = self.waves
        for k, v in self.extras.items():
            if v and k not in out:
                out[k] = v
        return out
