"""Lista de controles de Rekordbox: cada botón y mando, por su nombre (docs/app/controles_rekordbox.md).

Rekordbox guarda un objeto por control (`PlayPause`, `Sync`, `@TempoPercentage`…), todos con la misma
vtable. Se buscan una vez, en segundo plano, y después se leen todos juntos en menos de un milisegundo.
No hay que calibrar cada dato: basta con el bloque ``controls`` de `<versión>.json` (dónde está la
vtable y la forma del objeto). Solo lectura.

En otra versión de la misma serie sin ese bloque se prueba la forma de la más cercana y la vtable se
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

log = logging.getLogger(__name__)

MAX_OBJECTS = 20000
RESCAN_S = 30.0              # sin los botones de la controladora todavía: se vuelve a buscar, cada vez más tarde
RESCAN_MAX_S = 600.0
_JOIN_GAP = 0x1000           # objetos a menos de esto se leen de un tirón
_JOIN_MAX = 1 << 20

BEAT_JUMP_PADS = tuple(f"PAD{n}_BeatJump" for n in range(1, 17))
PAD_FX = tuple(f"PAD{n}_PadFx{b}" for b in (1, 2) for n in range(1, 17))
DECK_CONTROLS = ("@PlayStatus", "@TempoPercentage", "@CurrentKeyValue", "@OriginalKeyValue",
                 "@JogFlCuePointTime", "@JogCuePointType", "@NearestHotCueIndex", "@CurrentCueTime",
                 "@SlipCurrentTime", "@LoopInTime", "@LoopOutTime", "GetLoopActive", "Master", "Sync",
                 "MasterTempo", "Slip", "Quantize", "KeySync", "HeadphoneCue") + BEAT_JUMP_PADS + PAD_FX
# Efectos por número y por el nombre que llevan en los controles (`FX1-1On.LOWCUTECHO`). Números: sacados del propio
# rekordbox.exe 7.3.0, de la función que les pone nombre; los que ya se conocían (0, 1, 3 y 4) coinciden.
FX_NAMES = {0: "Delay", 1: "Echo", 2: "Rev Delay", 3: "Spiral", 4: "Reverb", 5: "Trans", 6: "Filter", 7: "Flanger",
            8: "Phaser", 9: "Slip Roll", 10: "Roll", 11: "Robot", 12: "Rev Roll", 13: "MT Delay", 14: "Up Echo",
            15: "Down Echo", 16: "Pan", 17: "Pitch", 18: "Noise", 19: "Reverb Up", 20: "Reverb Down", 21: "HPF Echo",
            22: "LPF Echo", 23: "Spiral Up", 24: "Spiral Down", 25: "BPF Echo", 26: "Crush Echo", 27: "Enigma Jet",
            28: "Mobius Saw", 29: "Mobius Tri", 30: "Low Cut Echo", 31: "Ping Pong", 32: "Helix", 33: "Vinyl Brake",
            34: "Stretch"}
_FX_LAMPS = {n.replace(" ", "").upper(): n for n in (*FX_NAMES.values(), "Pitch Echo")}
FX_BEATS = {1: "1/16", 2: "1/8", 3: "1/4", 4: "1/2", 5: "1", 6: "2", 7: "4", 8: "8", 9: "16", 10: "32", 33: "3/4"}
FX_SLOTS = tuple((u, s) for u in (1, 2) for s in (1, 2, 3))
GLOBAL_CONTROLS = (tuple(f"{pre}FX{u}-{s}{post}" for u, s in FX_SLOTS
                         for pre, post in (("", "On"), ("", ""), ("@", "Select"), ("@", "Beat")))
                   + tuple(f"FX{u}Assign{n}" for u in (1, 2) for n in (1, 2, 3, 4, "Master"))
                   + tuple(f"FX{u}-1On.{x}" for u in (1, 2) for x in _FX_LAMPS))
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


def _is_vtable_of(mem, rva: int, class_name: str) -> bool:
    """¿La vtable es de esa clase? (delante de cada vtable hay un puntero a la información de su tipo)."""
    if not class_name:
        return True
    try:
        col = read_pointer(mem, mem.module_base + rva - 8)
        td = struct.unpack("<I", mem.read_bytes(col + 12, 4))[0]
        name = b".?AV" + class_name.encode() + b"@@\0"
        return mem.read_bytes(mem.module_base + td + 16, len(name)) == name
    except (MemoryReadError, struct.error):
        return False


def find_class_vtable(mem, class_name: str) -> int | None:
    """RVA de la vtable de una clase por su nombre (información de tipos que lleva el ejecutable)."""
    size = getattr(mem, "module_size", 0) or 0
    if not size or not class_name:
        return None
    hit = next(_module_find(mem, size, b".?AV" + class_name.encode() + b"@@\0"), None)
    if hit is None:
        return None
    td = hit - 16
    for pos in _module_find(mem, size, struct.pack("<I", td)):
        col = pos - 12                                    # CompleteObjectLocator: firma, desplaz., …, tipo
        try:
            sig, off, _cd, t, _chd, self_rva = struct.unpack("<6I", mem.read_bytes(mem.module_base + col, 24))
        except (MemoryReadError, struct.error):
            continue
        if sig == 1 and off == 0 and t == td and self_rva == col:
            ref = next(_module_find(mem, size, struct.pack("<Q", mem.module_base + col)), None)
            return None if ref is None else ref + 8
    return None


def _module_find(mem, size: int, needle: bytes):
    step, over = 1 << 20, len(needle) - 1
    for start in range(0, size, step):
        n = min(step + over, size - start)
        try:
            data = mem.read_bytes(mem.module_base + start, n)
        except MemoryReadError:
            continue
        pos = data.find(needle)
        while pos != -1:
            yield start + pos
            pos = data.find(needle, pos + 1)


class ControlReader:
    """Lee los controles que interesan. `read` nunca espera: mientras se buscan devuelve ``{}``."""

    def __init__(self, mem, layout: ControlsLayout, sync: bool = False):
        self.mem = mem
        self.layout = layout
        self.sync = sync                                 # tests: buscar en el momento
        self.vtable = layout.vtable
        if self.vtable is not None and not _is_vtable_of(mem, self.vtable, layout.class_name):
            self.vtable = None                           # la forma es de otra versión: se busca su vtable
        self.found = False                               # ya se conocen los objetos
        self._objects: dict[tuple[str, int], list[int]] = {}
        self._spans: list[tuple[int, int, list[tuple[tuple[str, int], int]]]] = []
        self._busy = False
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
                    log.info("No se encuentra la lista de controles en esta versión de Rekordbox")
                    return
            hits = _vtable_cache(self.mem)._instances(self.mem, self.vtable, MAX_OBJECTS)
            objects = self._index(hits)
            if all((n, d) in objects for n in _ESSENTIAL for d in (1, 2)) and self._plausible(objects):
                self._objects = objects
                self._spans = self._join(objects)
                self.found = True
                log.info("Lista de controles: %d objetos, %d controles en uso", len(hits), len(objects))
            else:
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
        fx = None if chosen is None else FX_NAMES.get(chosen.value, f"#{chosen.value}")
        if s == 1 and on.lit:                            # el primero enciende además una luz con su nombre
            lamps = [n for x, n in _FX_LAMPS.items() if (c := get(f"FX{u}-1On.{x}")) is not None and c.lit]
            if len(lamps) == 1:
                fx = lamps[0]
        assigned = {n for n in (1, 2, 3, 4, "Master") if (c := get(f"FX{u}Assign{n}")) is not None and c.lit}
        out.append(FxSlot(u, s, on.lit, fx, FX_BEATS.get(beat.value) if beat is not None else None,
                          round(level.value / 127.0, 3) if level is not None and level.value <= 127 else None,
                          tuple(n for n in (1, 2, 3, 4) if n in assigned), "Master" in assigned))
    return tuple(out) or None


def apply_controls(res, controls: dict[tuple[str, int], Control]):
    """Añade los controles a una lectura (`ReadResult`). Lo que ya da la tabla de offsets no se cambia, salvo el
    Beat FX cuando el encendido es otro de los seis: la tabla solo conoce el primero."""
    if not controls:
        return res
    slots = fx_slots(controls)
    on = [s for s in slots or () if s.on and (s.decks or s.master)]
    known = any(s.decks or s.master for s in slots or ())        # se sabe en qué canales está cada unidad
    decks = []
    for d in res.decks:
        extra: dict = {"controls": deck_controls(controls, d.deck)}
        if known:
            extra["beat_fx_on"] = any(d.deck in s.decks for s in on)
        decks.append(d.with_(**extra))
    mixer = replace(res.mixer, fx_slots=slots)
    if known:
        mixer = replace(mixer, beat_fx_on=bool(on))
    if on:
        mixer = replace(mixer, beat_fx_type=on[0].fx, beat_fx_beat=on[0].beat, beat_fx_level=on[0].level)
    elif slots and mixer.beat_fx_level is None:
        mixer = replace(mixer, beat_fx_level=slots[0].level)
    return replace(res, decks=tuple(decks), mixer=mixer)
