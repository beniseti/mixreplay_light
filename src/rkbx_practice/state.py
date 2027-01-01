"""Estado en vivo de los decks y del mezclador (compartido por memoria, live, detección y UI)."""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import datetime
from enum import Enum


@dataclass(frozen=True)
class DeckControls:
    """Botones del deck, de la lista de controles de Rekordbox (memory/controls.py) o de Mixxx. None = no se sabe."""
    status: int                        # 0 vacío, 1 sonando, 2 en pausa, 3 parado en el cue
    tempo_pct: float | None = None     # +4.3 = 4,3 % más rápido
    key_shift: int | None = None       # semitonos que suena por encima del tono del tema
    master: bool | None = None
    sync: bool | None = None
    master_tempo: bool | None = None
    slip: bool | None = None
    quantize: bool | None = None
    key_sync: bool | None = None
    phones: bool | None = None         # preescucha del canal encendida
    loop: bool | None = None
    loop_in_s: float | None = None     # solo con el loop puesto
    loop_out_s: float | None = None
    cue_s: float | None = None         # punto del botón CUE
    last_cue_s: float | None = None    # último cue usado (hot cue, cue o loop)
    last_cue_is_hot: bool | None = None
    near_hot_cue: int | None = None    # pad (1…16) del hot cue más cercano por detrás
    slip_s: float | None = None        # por dónde iría el tema con SLIP
    hot_pad: int | None = None         # hot cue pulsado ahora mismo (solo lo da Mixxx)
    jump_pad: int | None = None        # pad de beat jump pulsado (0 = se pulsa, sin saber cuál: Mixxx)
    pad_fx: int | None = None          # pad de Pad FX pulsado (17…32 = segundo banco)


@dataclass(frozen=True)
class DeckState:
    deck: int                          # 1..4
    track_path: str | None = None      # ruta ANLZ leída de memoria
    file_path: str | None = None       # archivo de audio (Rekordbox): lo único que hay si se cargó sin analizar
    track_id: str | None = None        # ID en master.db (resuelto o leído directamente)
    bpm: float | None = None           # BPM actual (con pitch)
    position_s: float | None = None    # posición de reproducción
    is_master: bool | None = None
    fader: float | None = None         # 0..1
    eq_low: float | None = None        # 0..1 (0 = graves cortados, 0.5 = centro)
    eq_mid: float | None = None        # 0..1 (medios)
    eq_high: float | None = None       # 0..1 (agudos)
    gain: float | None = None          # 0..1 knob TRIM (0.5 = centro)
    color_fx: float | None = None      # 0..1 knob COLOR (0.5 = centro = sin efecto)
    beat_fx_on: bool | None = None     # Beat FX encendido EN ESTE canal (DDJ-FLX4: campo `fx_on`)
    jumped: bool = False               # salto de posición (loop, hot cue, arrastre)
    playing: bool | None = None        # la posición avanza
    controls: DeckControls | None = None   # botones (Mixxx, y Rekordbox si su versión tiene la lista)
    key_live: str | None = None        # Camelot que suena de verdad, con el tempo y el Master Tempo de ahora

    def with_(self, **kw) -> "DeckState":
        return replace(self, **kw)


@dataclass(frozen=True)
class FxSlot:
    """Un hueco de efecto. Rekordbox: FX1 y FX2, con tres cada una; Mixxx: cuatro unidades de cuatro."""
    unit: int
    slot: int
    on: bool
    fx: str | None = None              # "Echo", "Rev Roll"… ("#n" si no se conoce)
    beat: str | None = None
    level: float | None = None         # 0..1
    decks: tuple[int, ...] = ()        # canales donde está puesta su unidad
    master: bool = False               # … o en la salida (botón M)

    @property
    def name(self) -> str:
        return f"FX{self.unit}-{self.slot}"


@dataclass(frozen=True)
class MixerState:
    crossfader: float | None = None    # 0 = lado A, 1 = lado B
    # Efectos de la controladora (opcionales: solo si hay offsets para ellos)
    color_fx_type: str | None = None   # Sound Color FX elegido (común a los canales en la FLX4)
    beat_fx_on: bool | None = None
    beat_fx_type: str | None = None    # nombre del Beat FX (o "#n" si no tiene nombre en offsets)
    beat_fx_beat: str | None = None    # "1/2", "1"… (o el número de beats)
    beat_fx_level: float | None = None  # 0..1 knob LEVEL/DEPTH
    beat_fx_channel: str | None = None  # "1", "2", "MASTER"…
    fx_slots: tuple[FxSlot, ...] | None = None   # los de Rekordbox (memory/controls.py) o Mixxx; None = no se saben


@dataclass(frozen=True)
class LiveSnapshot:
    t: float                           # reloj monotónico (s)
    wall: datetime                     # hora real
    decks: tuple[DeckState, ...]
    mixer: MixerState = field(default_factory=MixerState)

    def deck(self, n: int) -> DeckState | None:
        for d in self.decks:
            if d.deck == n:
                return d
        return None


class ConnectionMode(str, Enum):
    DISCONNECTED = "disconnected"   # Rekordbox no está abierto / no se pudo conectar
    LIMITED = "limited"             # conectado, pero sin offsets para esta versión
    FULL = "full"                   # lectura en vivo activa

    @property
    def label_es(self) -> str:
        return {"disconnected": "desconectado", "limited": "modo limitado",
                "full": "modo completo"}[self.value]


@dataclass(frozen=True)
class ConnectionStatus:
    mode: ConnectionMode
    version: str | None = None
    message: str = ""
    offsets_from: str | None = None   # versión de la que salen los datos, de prueba (7.3.2)
    # Datos que la fuente puede dar en cada deck ((deck, ("position", "fader", …)), …); None = no se
    # sabe (fuentes simuladas, otros programas): se supone que todos. Lo usa Mixlight para saber si
    # tiene posición y fader (CLAUDE.md §19).
    deck_fields: tuple[tuple[int, tuple[str, ...]], ...] | None = None
    software: str = "Rekordbox"       # nombre del programa de DJ (dj/: Rekordbox, Mixxx, Serato DJ…)
