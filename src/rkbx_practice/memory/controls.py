"""Lista de controles de Rekordbox: cada botón y mando, por su nombre (docs/app/controles_rekordbox.md).

Rekordbox guarda un objeto por control (`PlayPause`, `Sync`, `@TempoPercentage`…), todos con la misma
vtable. Se buscan una vez, en segundo plano, y después se leen todos juntos en menos de un milisegundo.
No hay que calibrar cada dato: basta con el bloque ``controls`` de `<versión>.json` (dónde está la
vtable y la forma del objeto). Solo lectura.

En otra versión sin ese bloque se prueba la forma de la más cercana y la vtable se
busca por el nombre de la clase, que el ejecutable conserva. Si lo que sale no cuadra, no se usa nada.
"""

from __future__ import annotations

import logging
import struct
import threading
import time
from dataclasses import dataclass, replace

from ..state import DeckControls, FxSlot
from .reader import MemoryReadError, _vtable_cache, read_pointer
from .rtti import class_of, find_class_vtable

log = logging.getLogger(__name__)

MAX_OBJECTS = 20000
RESCAN_S = 30.0              # sin los botones de la controladora todavía: se vuelve a buscar, cada vez más tarde
RESCAN_MAX_S = 600.0
_JOIN_GAP = 0x1000           # objetos a menos de esto se leen de un tirón
_JOIN_MAX = 1 << 20

BEAT_JUMP_PADS = tuple(f"PAD{n}_BeatJump" for n in range(1, 17))
PAD_FX = tuple(f"PAD{n}_PadFx{b}" for b in (1, 2) for n in range(1, 17))
DECK_CONTROLS = ("@PlayStatus", "@TempoPercentage", "@BPM", "@CurrentTime", "@CurrentKeyValue", "@OriginalKeyValue",
                 "@JogFlCuePointTime", "@JogCuePointType", "@NearestHotCueIndex", "@CurrentCueTime",
                 "@SlipCurrentTime", "@LoopInTime", "@LoopOutTime", "GetLoopActive", "Master", "Sync",
                 "MasterTempo", "Slip", "Quantize", "KeySync", "HeadphoneCue") + BEAT_JUMP_PADS + PAD_FX
# Los efectos en el orden del menú de Rekordbox: `@FX1-1Select` es la posición en él. Comprobado en 7.3.0 con
# Delay (0), Echo (1), Reverb (3), Phaser (12) y Enigma Jet (18), y el menú entero con una captura del usuario.
FX_NAMES = ("Delay", "Echo", "Spiral", "Reverb", "Rev Delay", "MT Delay", "Up Echo", "Down Echo", "Trans", "Pan", "Filter",
            "Flanger", "Phaser", "Slip Roll", "Roll", "Rev Roll", "Robot", "Pitch", "Enigma Jet", "Mobius Saw", "Mobius Tri",
            "Low Cut Echo", "Ping Pong", "Helix", "Vinyl Brake", "Stretch", "BPF Echo", "Noise", "Spiral Up", "Reverb Up",
            "HPF Echo", "LPF Echo", "Crush Echo", "Spiral Down", "Reverb Down")
FX_BEATS = {1: "1/16", 2: "1/8", 3: "1/4", 4: "1/2", 5: "1", 6: "2", 7: "4", 8: "8", 9: "16", 10: "32", 33: "3/4"}
FX_SLOTS = tuple((u, s) for u in (1, 2) for s in (1, 2, 3))
GLOBAL_CONTROLS = (tuple(f"{pre}FX{u}-{s}{post}" for u, s in FX_SLOTS
                         for pre, post in (("", "On"), ("", ""), ("@", "Select"), ("@", "Beat")))
                   + tuple(f"FX{u}Assign{n}" for u in (1, 2) for n in (1, 2, 3, 4, "Master")))
_WANTED = {n: False for n in DECK_CONTROLS} | {n: True for n in GLOBAL_CONTROLS}      # nombre → es general
# Sin estos en los cuatro decks, lo encontrado no es la lista de controles
_ESSENTIAL = ("@PlayStatus", "@TempoPercentage", "Sync", "Master")


@dataclass(frozen=True)
class ControlsLayout:
    """Bloque ``controls`` de la tabla de una versión: dónde está cada cosa dentro del objeto."""
    vtable: int | None
    class_name: str
    deck: int
    name: int
    light: int
    value: int
    number: int
    updated: int

    @classmethod
    def from_dict(cls, data: dict | None) -> "ControlsLayout | None":
        if not isinstance(data, dict):
            return None
        num = lambda k: int(str(data[k]), 0)      # noqa: E731
        try:
            return cls(vtable=num("vtable") if data.get("vtable") else None,
                       class_name=str(data.get("class") or ""),
                       **{k: num(k) for k in ("deck", "name", "light", "value", "number", "updated")})
        except (KeyError, ValueError, TypeError) as exc:
            log.error("Bloque «controls» inválido: %r", exc)
            return None

    @property
    def span(self) -> tuple[int, int]:
        """Trozo del objeto que hay que leer cada vez."""
        return (min(self.light, self.value, self.number, self.updated),
                max(self.light + 4, self.value + 1, self.number + 4, self.updated + 8))


@dataclass(frozen=True)
class Control:
    light: int | None        # luz del botón: 0 encendida, 1 apagada, 2 parpadeando; None = no tiene
    value: int               # valor de un byte
    number: int              # valor entero (posiciones en ms, tempo × 100)
    updated: int             # hora de la última actualización (ms)
    pressed: bool = False    # pad pulsado

    @property
    def lit(self) -> bool | None:
        """Encendido (también parpadeando: así está SYNC mientras los decks no cuadran)."""
        return None if self.light is None else self.light != 1


class ControlReader:
    """Lee los controles que interesan. `read` nunca espera: mientras se buscan devuelve ``{}``."""

    def __init__(self, mem, layout: ControlsLayout, sync: bool = False):
        self.mem = mem
        self.layout = layout
        self.sync = sync                                 # tests: buscar en el momento
        self.vtable = layout.vtable
        if self.vtable is not None and layout.class_name and class_of(mem, self.vtable) != (layout.class_name, 0):
            self.vtable = None                           # la forma es de otra versión: se busca su vtable
        self.found = False                               # ya se conocen los objetos
        self._objects: dict[tuple[str, int], list[int]] = {}
        self._spans: list[tuple[int, int, list[tuple[tuple[str, int], int]]]] = []
        self._busy = False
        self.missing = False                             # buscados, y no están en esta versión
        self._next_scan = 0.0
        self._wait = RESCAN_S
        self._usable = True
        self._had_controller = False
        self._dimmed: set[tuple[str, int]] = set()       # pads vistos en reposo, con la luz atenuada
        if self.vtable is not None:
            _vtable_cache(mem).want(self.vtable, MAX_OBJECTS)

    # --- búsqueda -----------------------------------------------------
    def _start_scan(self) -> None:
        self._busy = True
        if self.sync:
            self._scan()
        else:
            threading.Thread(target=self._scan, name="rkbx-controls", daemon=True).start()

    def _scan(self) -> None:
        try:
            if self.vtable is None:
                self.vtable = find_class_vtable(self.mem, self.layout.class_name)
                if self.vtable is None:
                    self._usable = False
                    self.missing = True
                    log.info("No se encuentra la lista de controles en esta versión de Rekordbox")
                    return
            hits = _vtable_cache(self.mem)._instances(self.mem, self.vtable, MAX_OBJECTS)
            objects = self._index(hits)
            if all((n, d) in objects for n in _ESSENTIAL for d in (1, 2)) and self._plausible(objects):
                self._objects = objects
                self._spans = self._join(objects)
                self.found = True
                self.missing = False
                log.info("Lista de controles: %d objetos, %d controles en uso", len(hits), len(objects))
            else:
                self.missing = True
                log.info("Lista de controles: %d objetos, pero faltan los básicos (se reintenta)", len(hits))
        except Exception:  # noqa: BLE001  (nunca parar la app)
            log.exception("No se pudo leer la lista de controles")
        finally:
            self._next_scan = time.monotonic() + self._wait
            self._wait = min(self._wait * 2, RESCAN_MAX_S)
            self._busy = False

    def _index(self, hits: list[int]) -> dict[tuple[str, int], list[int]]:
        lay, out = self.layout, {}
        for obj in hits:
            try:
                deck = struct.unpack("<i", self.mem.read_bytes(obj + lay.deck, 4))[0]
                name = self._name(read_pointer(self.mem, obj + lay.name))
            except (MemoryReadError, struct.error):
                continue
            general = _WANTED.get(name)
            if general is None or not (deck == 0 if general else 1 <= deck <= 4):
                continue
            out.setdefault((name, deck), []).append(obj)
        return out

    def _plausible(self, objects) -> bool:
        """Con la forma de otra versión, los valores tienen que ser posibles."""
        lay = self.layout
        for name, at, size, top in (("@PlayStatus", lay.value, 1, 8), ("@TempoPercentage", lay.number, 4, 20000)):
            for deck in (1, 2):
                for obj in objects[(name, deck)]:
                    if struct.unpack("<q", self.mem.read_bytes(obj + lay.updated, 8))[0] > 0 and not \
                            0 <= int.from_bytes(self.mem.read_bytes(obj + at, size), "little", signed=size > 1) <= top:
                        return False
        return True

    def _name(self, ptr: int) -> str:
        for size in (32, 8):                             # el texto puede acabar justo al final de una página
            try:
                return self.mem.read_bytes(ptr, size).split(b"\0")[0].decode("latin1")
            except MemoryReadError:
                continue
        return ""

    def _join(self, objects) -> list:
        lo, hi = self.layout.span
        spans: list = []
        for key, obj in sorted(((k, o) for k, objs in objects.items() for o in objs), key=lambda x: x[1]):
            a, b = obj + lo, obj + hi
            if spans and a - spans[-1][1] < _JOIN_GAP and b - spans[-1][0] < _JOIN_MAX:
                spans[-1][1] = b
                spans[-1][2].append((key, a))
            else:
                spans.append([a, b, [(key, a)]])
        out = []
        for a, b, items in spans:                        # un hueco sin memoria en medio: de uno en uno
            try:
                self.mem.read_bytes(a, b - a)
                out.append((a, b, items))
            except MemoryReadError:
                out += [(s, s + hi - lo, [(key, s)]) for key, s in items]
        return out

    # --- lectura ------------------------------------------------------
    def read(self) -> dict[tuple[str, int], Control]:
        if not self._usable:
            return {}
        if not self.found:
            if not self._busy and time.monotonic() >= self._next_scan:
                self._start_scan()
            if not self.found:
                return {}
        elif not self._alive():
            self.found = False                           # Rekordbox los ha rehecho
            self._next_scan = 0.0
            self._wait = RESCAN_S
            return {}
        out: dict[tuple[str, int], Control] = {}
        lay = self.layout
        base = lay.span[0]
        for a, b, items in self._spans:
            try:
                data = self.mem.read_bytes(a, b - a)
            except MemoryReadError:
                continue
            for key, s in items:
                at = s - a - base
                updated = struct.unpack_from("<q", data, at + lay.updated)[0]
                if updated <= 0:
                    continue                             # sin estrenar: lo demás es basura
                old = out.get(key)
                if old is not None and old.updated >= updated:
                    continue                             # hay dos con el mismo nombre: el que está en uso
                light = struct.unpack_from("<i", data, at + lay.light)[0]
                value = data[at + lay.value]
                if value & 0x40:                         # al pulsar un pad, su color pierde este bit
                    self._dimmed.add(key)
                out[key] = Control(light if light in (0, 1, 2) else None, value,
                                   struct.unpack_from("<i", data, at + lay.number)[0], updated,
                                   pressed=0 < value < 0x40 and key in self._dimmed)
        # Sin controladora, los botones no tienen valor; al conectarla aparecen objetos nuevos
        controller = ("Sync", 1) in out
        if controller and not self._had_controller:
            self._next_scan = 0.0
        if (not controller or not self._had_controller) and not self._busy \
                and time.monotonic() >= self._next_scan:
            self._start_scan()
            self._had_controller = controller
        return out

    def _alive(self) -> bool:
        objs = next(iter(self._objects.values()))
        try:
            return read_pointer(self.mem, objs[0]) == self.mem.module_base + self.vtable
        except MemoryReadError:
            return False


# --- de los controles al estado de los decks -------------------------------
def _ms(c: Control | None) -> float | None:
    return c.number / 1000.0 if c is not None and 0 <= c.number < 24 * 3600 * 1000 else None


def _pad(controls, names: tuple[str, ...], deck: int) -> int | None:
    """Pad que se está pulsando (1…)."""
    for i, name in enumerate(names):
        c = controls.get((name, deck))
        if c is not None and c.pressed:
            return i + 1
    return None


def deck_controls(controls: dict[tuple[str, int], Control], deck: int) -> DeckControls | None:
    get = lambda name: controls.get((name, deck))        # noqa: E731
    lit = lambda name: None if get(name) is None else get(name).lit      # noqa: E731
    status = get("@PlayStatus")
    if status is None:
        return None
    tempo = get("@TempoPercentage")
    pct = None if tempo is None or not 0 <= tempo.number <= 20000 else round(tempo.number / 100.0 - 100.0, 2)
    now, orig = get("@CurrentKeyValue"), get("@OriginalKeyValue")
    shift = None
    if now is not None and orig is not None and 1 <= now.value <= 24 and 1 <= orig.value <= 24 \
            and (now.value - orig.value) % 2 == 0:
        shift = ((now.value - orig.value) // 2 + 5) % 12 - 5          # dos números por semitono: −5…+6
    loop = lit("GetLoopActive")
    slip = lit("Slip")
    near, kind = get("@NearestHotCueIndex"), get("@JogCuePointType")
    return DeckControls(
        status=status.value, tempo_pct=pct, key_shift=shift, master=lit("Master"), sync=lit("Sync"),
        master_tempo=lit("MasterTempo"), slip=slip, quantize=lit("Quantize"), key_sync=lit("KeySync"),
        phones=lit("HeadphoneCue"), loop=loop,
        loop_in_s=_ms(get("@LoopInTime")) if loop else None,
        loop_out_s=_ms(get("@LoopOutTime")) if loop else None,
        cue_s=_ms(get("@CurrentCueTime")), last_cue_s=_ms(get("@JogFlCuePointTime")),
        last_cue_is_hot=None if kind is None else kind.value == 3,
        near_hot_cue=None if near is None or not 0 <= near.value < 16 else near.value + 1,
        slip_s=_ms(get("@SlipCurrentTime")) if slip else None,
        jump_pad=_pad(controls, BEAT_JUMP_PADS, deck),
        pad_fx=_pad(controls, PAD_FX, deck))


def fx_slots(controls: dict[tuple[str, int], Control]) -> tuple[FxSlot, ...] | None:
    """Los tres efectos de FX1 y los tres de FX2: cuál es cada uno, si está encendido y en qué canales."""
    get = lambda name: controls.get((name, 0))           # noqa: E731
    out = []
    for u, s in FX_SLOTS:
        on = get(f"FX{u}-{s}On")
        if on is None or on.lit is None:
            continue
        chosen, beat, level = get(f"@FX{u}-{s}Select"), get(f"@FX{u}-{s}Beat"), get(f"FX{u}-{s}")
        fx = None if chosen is None else FX_NAMES[chosen.value] if chosen.value < len(FX_NAMES) else f"#{chosen.value}"
        assigned = {n for n in (1, 2, 3, 4, "Master") if (c := get(f"FX{u}Assign{n}")) is not None and c.lit}
        out.append(FxSlot(u, s, on.lit, fx, FX_BEATS.get(beat.value) if beat is not None else None,
                          round(level.value / 127.0, 3) if level is not None and level.value <= 127 else None,
                          tuple(n for n in (1, 2, 3, 4) if n in assigned), "Master" in assigned))
    return tuple(out) or None


DIFFERENT_READS = 10         # lecturas seguidas sin cuadrar para dejar de fiarse de la tabla (0,2 s)


class NamedDeckData:
    """BPM y posición de la lista de controles, para cuando la tabla de offsets no los da o no vale.

    Mientras los dos coinciden se usa la tabla (más fina: la lista va en milisegundos y centésimas). Con una
    cadena de punteros rota, o de otra versión, la tabla puede leer un número posible pero falso: si no
    cuadra varias lecturas seguidas, manda la lista hasta que vuelvan a coincidir."""

    def __init__(self, trust_table: bool = True):
        self.trust_table = trust_table                   # tabla de esta versión (no de otra cercana)
        self._off: dict[tuple[str, int], int] = {}

    def _choose(self, field: str, deck: int, table: float | None, named: float, margin: float) -> float:
        key = (field, deck)
        if table is not None and abs(table - named) <= margin:
            self._off[key] = 0
            return table
        n = self._off[key] = self._off.get(key, 0 if self.trust_table else DIFFERENT_READS) + 1
        if n == DIFFERENT_READS and table is not None:
            log.warning("deck%d.%s: la tabla lee %.2f y la lista de controles %.2f; se usa la lista", deck, field, table, named)
        return named if table is None or n >= DIFFERENT_READS else table

    def apply(self, res, controls: dict[tuple[str, int], Control]):
        decks, solved = [], set()
        for d in res.decks:
            status, bpm, at = (controls.get((n, d.deck)) for n in ("@PlayStatus", "@BPM", "@CurrentTime"))
            if status is None or status.value == 0:      # no hay lista, o deck vacío: lo que diga la tabla
                decks.append(d)
                continue
            new = {}
            if bpm is not None and 2000 <= bpm.number <= 40000:
                new["bpm"] = self._choose("bpm", d.deck, d.bpm, bpm.number / 100.0, 0.1)
                solved.add(f"deck{d.deck}.bpm")
            if at is not None and 0 <= at.number <= 6 * 3600 * 1000:
                new["position_s"] = self._choose("position", d.deck, d.position_s, at.number / 1000.0, 0.25)
                solved.add(f"deck{d.deck}.position")
            decks.append(d.with_(**new) if new else d)
        if not solved:
            return res
        return replace(res, decks=tuple(decks), disabled=tuple(f for f in res.disabled if f not in solved),
                       errors=[e for e in res.errors if e.split(":", 1)[0] not in solved])


def apply_controls(res, controls: dict[tuple[str, int], Control]):
    """Añade los controles a una lectura (`ReadResult`). Lo que ya da la tabla de offsets no se cambia, salvo el
    Beat FX cuando el encendido es otro de los seis: la tabla solo conoce el primero."""
    if not controls:
        return res
    res = replace(res, decks=tuple(d.with_(controls=deck_controls(controls, d.deck)) for d in res.decks))
    return apply_slots(res, fx_slots(controls))


def apply_slots(res, slots: tuple[FxSlot, ...] | None):
    """Añade los efectos a una lectura, también como «el Beat FX» (los usa quien solo conoce uno). Vale para Mixxx."""
    on = [s for s in slots or () if s.on and (s.decks or s.master)]
    known = any(s.decks or s.master for s in slots or ())        # se sabe en qué canales está cada unidad
    decks = [d.with_(beat_fx_on=any(d.deck in s.decks for s in on)) if known else d for d in res.decks]
    mixer = replace(res.mixer, fx_slots=slots)
    if known:
        mixer = replace(mixer, beat_fx_on=bool(on))
    if on:
        mixer = replace(mixer, beat_fx_type=on[0].fx, beat_fx_beat=on[0].beat, beat_fx_level=on[0].level)
    elif slots and mixer.beat_fx_level is None:
        mixer = replace(mixer, beat_fx_level=slots[0].level)
    return replace(res, decks=tuple(decks), mixer=mixer)
