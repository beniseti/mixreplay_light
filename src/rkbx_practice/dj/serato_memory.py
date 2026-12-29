"""Serato DJ en vivo leyendo su memoria por el nombre de sus controles, sin calibrar nada (pedido del
usuario, 28 diciembre 2026: «haz lo mismo con Serato»).

Serato reparte todo lo que pasa en su ventana y en la controladora como mensajes con nombre
(``keylock``, ``upfader``, ``playhead_position``, ``effect_select``…) y guarda el último de cada uno:

1. **Los nombres**: un diccionario nombre → número (nodos ``{siguiente, anterior, std::string, int}``).
   El número puede cambiar con la versión, así que se busca por el nombre.
2. **El valor de cada control**: un registro ``{número, deck, grupo, hueco} · dueño · … · mensaje actual ·
   mensaje anterior``. El mensaje (``UserIO_…MessageData``) lleva el valor en +0x38 (entero, float o texto).
3. **La controladora** (``DualControlledController``): la posición de cada mando, de 0 a 1, por deck. De ahí
   salen TRIM y el filtro; el fader y el EQ también están en (2), y si no coinciden no se usa.

Todo se encuentra por nombres que el ejecutable lleva dentro, así que no hay direcciones por versión.
Solo ``ReadProcessMemory``: nunca se escribe. Visto en real con Serato DJ Pro 5.2.0.646 y la DDJ-FLX6
(1.422 nombres, 6.700 valores; se tarda unos segundos en encontrarlos al conectar).

Lo que Serato no da: un deck «master» y el punto del botón CUE.
"""

from __future__ import annotations

import logging
import struct
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Callable

from .. import compat_report
from ..memory.rtti import find_class_vtable
from ..memory.reader import MemoryReadError
from ..state import DeckControls, FxSlot
from ..ui.i18n import tr

log = logging.getLogger(__name__)

RETRY_S = 10.0
_CHUNK = 1 << 22
_OVERLAP = 0x40
_THREADS = 4
_ANCHOR = b"keylock\0"                          # nombre corto: va dentro del propio std::string
_VALUE = 0x38
_FX_GROUP, _BANKS, _SLOTS = 4, (0, 1), (1, 2, 3)
_HOT_CUES = 8
_BEAT_JUMPS = (1, 2, 4, 8, 16, 32)

# Se leen en cada pasada (deck, grupo 0, hueco 0) o cada _SLOW pasadas
_DECK_FAST = ("song_loaded", "is_play", "playhead_position", "bpm", "pitch", "upfader", "deck_eq_level_hi",
              "deck_eq_level_mid", "deck_eq_level_lo", "loop", "loop_start_point", "loop_end_point",
              "beat_jump", "keylock", "sync", "slip_mode", "pfl")
_DECK_SLOW = ("absolute_key_shift", "musical_key_sync")
_FX_FAST = ("effect_level_1_slot_enable", "effect_level_1_slot_parameter_1")
_SLOW = 10
_ESSENTIAL = ("playhead_position", "is_play", "upfader")

# Efecto de canal elegido (`channel_effects_select`, en el orden de su panel CHANNEL FX)
CHANNEL_FX = ("Filter", "Dub Echo", "Reverb", "Noise")

# Mandos de cada deck en DualControlledController (float), separados _PAD_STEP por deck
_PAD_CLASS = "DualControlledController"
_PAD_BASE, _PAD_STEP = 0x54, 0x34
_PAD = {"fader": 0x0, "gain": 0x8, "eq_high": 0x10, "eq_mid": 0x18, "eq_low": 0x20, "color_fx": 0x28}


class SeratoNotReadable(RuntimeError):
    pass


def _read(mem, addr: int, size: int) -> bytes | None:
    if not 0x10000 <= addr < 0x7FFFFFFFFFFF:
        return None
    try:
        return mem.read_bytes(addr, size)
    except MemoryReadError:
        return None


def _ranges(mem) -> list[tuple[int, int]]:
    """Trozos de la memoria de datos del programa, con un poco repetido entre uno y el siguiente. Primero las
    zonas pequeñas: ahí están los controles, y las grandes son audio (con poca memoria libre, Windows las tiene
    en el disco y leerlas todas pasa de un minuto; visto en real)."""
    lo, hi = mem.module_base, mem.module_base + (getattr(mem, "module_size", 0) or 0)
    return [(start, min(_CHUNK + _OVERLAP, base + size - start)) for base, size in sorted(mem.regions(), key=lambda x: x[1])
            if not lo <= base < hi for start in range(base, base + size, _CHUNK)]


def _each_chunk(mem, look: Callable[[int, bytes], object]):
    """``look(dirección, datos)`` sobre toda la memoria, en varios hilos; da los resultados que no están vacíos."""
    def work(rng):
        start, n = rng
        data = _read(mem, start, n)
        if data is not None:
            return [look(start, data)]
        out = []                                           # una página que cambia no tumba el resto
        for page in range(start, start + n, 0x10000):
            data = _read(mem, page, min(0x10000 + _OVERLAP, start + n - page))
            if data is not None:
                out.append(look(page, data))
        return out

    pool = ThreadPoolExecutor(_THREADS)
    try:
        for found in pool.map(work, _ranges(mem)):
            yield from (f for f in found if f)
    finally:
        pool.shutdown(wait=False, cancel_futures=True)


def _std_string(mem, data: bytes, at: int = 0) -> str | None:
    if len(data) < at + 32:
        return None
    size, cap = struct.unpack_from("<QQ", data, at + 16)
    if size > 256 or cap < size:
        return None
    raw = data[at:at + size] if cap < 16 else _read(mem, struct.unpack_from("<Q", data, at)[0], size)
    return None if raw is None else raw.decode("utf-8", "replace")


def find_names(mem) -> dict[str, int]:
    """El diccionario nombre → número de los controles."""
    def look(base: int, data: bytes) -> list[int]:
        out, pos = [], data.find(_ANCHOR)
        while pos != -1:
            out.append(base + pos - 16)
            pos = data.find(_ANCHOR, pos + 1)
        return out

    for nodes in _each_chunk(mem, look):
        for node in nodes:
            names = _walk_names(mem, node)
            if all(n in names for n in _ESSENTIAL):
                return names
    return {}


def _node(mem, addr: int):
    """(siguiente, nombre, número) de un nodo del diccionario."""
    data = _read(mem, addr, 0x38)
    if data is None:
        return None
    return struct.unpack_from("<Q", data)[0], _std_string(mem, data, 16), struct.unpack_from("<i", data, 0x30)[0]


def _walk_names(mem, first: int) -> dict[str, int]:
    out: dict[str, int] = {}
    addr = first
    for _ in range(20000):
        node = _node(mem, addr)
        if node is None:
            break
        nxt, name, number = node
        if name and 0 < number < 100000:
            out[name] = number
        elif out and addr == first:
            break
        addr = nxt
        if addr == first or not addr:
            break
    return out


def class_name(mem, vtable: int) -> str:
    """Nombre de la clase de una vtable (información de tipos del ejecutable), o «»."""
    base, size = mem.module_base, getattr(mem, "module_size", 0) or 0
    if not base <= vtable < base + size:
        return ""
    ptr = _read(mem, vtable - 8, 8)
    col = _read(mem, struct.unpack("<Q", ptr)[0], 24) if ptr else None
    if col is None:
        return ""
    sig, _off, _cd, td, _chd, _self = struct.unpack("<6I", col)
    raw = _read(mem, base + td + 16, 200) if sig == 1 else None
    return raw.split(b"\0")[0].decode("latin-1") if raw else ""


def _kind(name: str) -> str:
    """Tipo del valor que lleva un mensaje, por el nombre de su clase."""
    if not name.startswith((".?AV", ".?AU")) or "MessageData@" not in name or "@message@serato@@" not in name:
        return ""
    for kind in ("Int", "Float", "String"):
        if f"UserIO_{kind}MessageData@" in name:
            return kind
    return "other"


Key = tuple[str, int, int, int]                   # (nombre, deck o unidad, grupo, hueco)


def wanted_keys(decks: int) -> tuple[list[Key], list[Key]]:
    """Lo que se lee en cada pasada y lo que se lee de vez en cuando."""
    fast = [(n, d, 0, 0) for d in range(decks) for n in _DECK_FAST]
    fast += [("cue_point", d, 0, i) for d in range(decks) for i in range(_HOT_CUES)]
    fast += [(n, u, _FX_GROUP, s) for u in _BANKS for s in _SLOTS for n in _FX_FAST]
    fast += [("crossfader", 0, 0, 0)]
    slow = [(n, d, 0, 0) for d in range(decks) for n in _DECK_SLOW] + [("quantize", 0, 0, 0)]
    slow += [("effect_select", u, _FX_GROUP, s) for u in _BANKS for s in _SLOTS]
    slow += [("effect_bank_channel_assign", u, _FX_GROUP, c) for u in _BANKS for c in range(5)]
    slow += [("effect_bank_beats_multiplier_info", u, _FX_GROUP, 0) for u in _BANKS]
    slow += [("channel_effects_select", 0, 0, i) for i in range(len(CHANNEL_FX))]
    return fast, slow


class SeratoControls:
    """Los controles encontrados: dónde está el puntero al último valor de cada uno."""

    def __init__(self, mem, records: dict[Key, tuple[int, int]], pad: int | None):
        self._mem = mem
        self.records = records                    # control → (dirección del puntero, número)
        self._pad = pad
        self._kinds: dict[int, str] = {}

    @classmethod
    def discover(cls, mem, decks: int) -> "SeratoControls":
        names = find_names(mem)
        if not names:
            raise SeratoNotReadable(tr("no se encuentran los nombres de los controles de Serato"))
        fast, slow = wanted_keys(decks)
        want = {(names[k[0]], *k[1:]): k for k in fast + slow if k[0] in names}
        vt = find_class_vtable(mem, _PAD_CLASS)
        out = cls(mem, {}, None)
        pads = out._scan(want, None if vt is None else mem.module_base + vt)
        missing = [n for n in _ESSENTIAL if (n, 0, 0, 0) not in out.records]
        if missing:
            raise SeratoNotReadable(tr("faltan controles de Serato: {missing}", missing=", ".join(missing)))
        out._pad = next((p for p in pads if out._pad_agrees(p, decks)), None)
        return out

    def _scan(self, want: dict, pad_vtable: int | None) -> list[int]:
        """Una pasada por toda la memoria: registros de los controles y objetos de la controladora."""
        import numpy as np
        ids = np.zeros(max(i for i, *_ in want) + 1, dtype=bool)
        ids[[i for i, *_ in want]] = True

        def look(base: int, data: bytes):
            q = np.frombuffer(data, "<u8", len(data) // 8)
            pads = [] if pad_vtable is None else np.flatnonzero(q == pad_vtable).tolist()
            # Clave {número u32, deck u32}: casi todo lo demás en memoria es mayor que eso
            at = np.flatnonzero((q < (4 << 32)) & (q > 0))
            at = at[at + 5 < len(q)]
            num = (q[at] & 0xFFFFFFFF).astype(np.int64)
            ok = num < len(ids)
            at, num = at[ok], num[ok]
            at = at[ids[num]]
            ptr = q[at + 4]
            at = at[(ptr > 0x10000) & (ptr < 0x7FFFFFFFFFFF) & (ptr % 8 == 0) & (q[at + 2] > 0x10000)]
            hits = []
            for i in at.tolist():
                key = want.get(struct.unpack_from("<4i", data, 8 * i))
                if key is not None:
                    hits.append((key, base + 8 * (i + 4), int(q[i + 4])))
            return ([base + 8 * i for i in pads], hits) if pads or hits else None

        numbers = {key: k[0] for k, key in want.items()}
        found: list[int] = []
        for pads, hits in _each_chunk(self._mem, look):
            found += pads
            for key, addr, ptr in hits:
                if key not in self.records and self._message(ptr, numbers[key], key) is not None:
                    self.records[key] = (addr, numbers[key])
            if len(self.records) == len(want) and (found or pad_vtable is None):
                break                                       # ya está todo: no hace falta leer el resto
        return found

    def _pad_values(self, addr: int, deck: int) -> dict[str, float] | None:
        data = _read(self._mem, addr + _PAD_BASE + _PAD_STEP * deck, 0x2C)
        if data is None:
            return None
        vals = {f: struct.unpack_from("<f", data, o)[0] for f, o in _PAD.items()}
        return vals if all(-0.01 <= v <= 1.01 for v in vals.values()) else None     # NaN tampoco pasa

    def _pad_agrees(self, addr: int, decks: int) -> bool:
        """El objeto es el bueno si su fader y su EQ dicen lo mismo que los controles con nombre."""
        same = 0
        for d in range(decks):
            pad = self._pad_values(addr, d)
            if pad is None:
                return False
            for field, name in (("fader", "upfader"), ("eq_low", "deck_eq_level_lo"), ("eq_mid", "deck_eq_level_mid"),
                                ("eq_high", "deck_eq_level_hi")):
                v = self.value((name, d, 0, 0))
                if v is not None:
                    if abs(v - pad[field]) > 0.03:
                        return False
                    same += 1
        return same > 0

    def _message(self, addr: int, number: int, key: Key):
        """(tipo, datos) del mensaje, si de verdad es de ese control."""
        data = _read(self._mem, addr, 0x58)
        if data is None:
            return None
        vt, _zero, num, a, b, c = struct.unpack_from("<Qiiiii", data)
        if (num, a, b, c) != (number, *key[1:]):
            return None
        kind = self._kinds.get(vt)
        if kind is None:
            kind = self._kinds[vt] = _kind(class_name(self._mem, vt))
        return (kind, data) if kind else None

    def value(self, key: Key):
        rec = self.records.get(key)
        ptr = _read(self._mem, rec[0], 8) if rec else None
        if ptr is None:
            return None
        msg = self._message(struct.unpack("<Q", ptr)[0], rec[1], key)
        if msg is None:
            return None
        kind, data = msg
        if kind == "Int":
            return struct.unpack_from("<i", data, _VALUE)[0]
        if kind == "Float":
            v = struct.unpack_from("<f", data, _VALUE)[0]
            return v if v == v and abs(v) < 1e9 else None
        return _std_string(self._mem, data, _VALUE) if kind == "String" else None

    def read(self, keys: list[Key]) -> dict[Key, object]:
        out = {}
        for k in keys:
            v = self.value(k)
            if v is not None:
                out[k] = v
        return out

    def pads(self, decks: int) -> dict[int, dict[str, float]]:
        """{deck: TRIM y filtro} de la controladora, de 0 a 1."""
        out = {}
        for d in range(decks if self._pad is not None else 0):
            vals = self._pad_values(self._pad, d)
            if vals is not None:
                out[d + 1] = vals
        return out


def _on(v) -> bool | None:
    return None if v is None or v < 0 else v > 0


class _Jumps:
    """Reconoce un beat jump por su medida: Serato no siempre dice que se ha pulsado. En un loop o con SLIP
    no se mira, porque el tema salta solo."""

    def __init__(self):
        self.last: tuple[float, float, bool] | None = None        # (reloj, posición, salta solo)

    def step(self, now: float, pos: float | None, bpm: float | None, rate: float, looping: bool) -> bool:
        prev, self.last = self.last, None if pos is None else (now, pos, looping)
        if prev is None or pos is None or not bpm or looping or prev[2]:
            return False
        if pos == prev[1]:                                          # aún no se ha refrescado
            self.last = prev
            return False
        moved = (pos - prev[1] - (now - prev[0]) * rate) * bpm / (60.0 * rate)     # beats
        return any(abs(abs(moved) - n) < 0.06 for n in _BEAT_JUMPS)


def deck_controls(values: dict, deck: int, jumped: bool = False) -> DeckControls | None:
    """Botones del deck (1..4)."""
    v = lambda name, slot=0: values.get((name, deck - 1, 0, slot))      # noqa: E731
    loaded = v("song_loaded")
    if loaded is None:
        return None
    if not loaded:
        return DeckControls(status=0)
    loop, pitch, shift = _on(v("loop")), v("pitch"), v("absolute_key_shift")
    start, end = v("loop_start_point"), v("loop_end_point")
    hot = next((i + 1 for i in range(_HOT_CUES) if (v("cue_point", i) or 0) > 0), None)
    return DeckControls(
        status=1 if v("is_play") else 2,
        tempo_pct=None if pitch is None or abs(pitch) > 1 else round(pitch * 100.0, 2),
        key_shift=shift if shift is not None and -12 <= shift <= 12 else None,
        sync=_on(v("sync")), master_tempo=_on(v("keylock")), slip=_on(v("slip_mode")),
        quantize=_on(values.get(("quantize", 0, 0, 0))), key_sync=_on(v("musical_key_sync")),
        phones=_on(v("pfl")), loop=loop,
        loop_in_s=start / 1000.0 if loop and start is not None and start >= 0 else None,
        loop_out_s=end / 1000.0 if loop and end is not None and end >= 0 else None,
        hot_pad=hot, jump_pad=0 if hot is None and (jumped or (v("beat_jump") or 0) != 0) else None)


def fx_slots(values: dict) -> tuple[FxSlot, ...] | None:
    """Las dos unidades de efectos, con tres cada una."""
    out = []
    for u in _BANKS:
        get = lambda name, slot, u=u: values.get((name, u, _FX_GROUP, slot))      # noqa: E731
        on_channel = [c for c in range(5) if (get("effect_bank_channel_assign", c) or 0) > 0]      # 0 = botón M
        beat = get("effect_bank_beats_multiplier_info", 0) or None
        for s in _SLOTS:
            on = get("effect_level_1_slot_enable", s)
            if on is None:
                continue
            level = get("effect_level_1_slot_parameter_1", s)
            out.append(FxSlot(u + 1, s, on > 0, get("effect_select", s) or None, beat,
                              None if level is None else round(min(1.0, max(0.0, level)), 3),
                              tuple(c for c in on_channel if c), 0 in on_channel))
    return tuple(out) or None


class SeratoMemory:
    """Se engancha a Serato, busca sus controles y los lee. Sin Serato abierto, no da nada y reintenta."""

    def __init__(self, process_names: tuple[str, ...], decks: int, attach: Callable | None = None,
                 clock: Callable[[], float] = time.monotonic):
        self.process_names = process_names
        self.decks = decks
        self._attach = attach
        self._clock = clock
        self._proc = None
        self._controls: SeratoControls | None = None
        self._found: tuple | None = None            # encontrado en segundo plano, pendiente de usar
        self._searching = False
        self._next_try = 0.0
        self._pass = 0
        self._bad = 0
        self._fast, self._slow = wanted_keys(decks)
        self._slow_values: dict = {}
        self._jumps = {n: _Jumps() for n in range(1, decks + 1)}
        self.version: str | None = None
        self.message = ""

    @property
    def active(self) -> bool:
        return self._controls is not None

    @property
    def found_late(self) -> bool:
        """Se ha encontrado en segundo plano: al volver a conectar se empieza a usar."""
        return self._controls is None and self._found is not None

    def connect(self) -> bool:
        """Busca los controles (tarda unos segundos). False, con `message`, si no se puede."""
        if self._controls is None:
            found, self._found = self._found or self._discover(), None
            if found is not None:
                self._proc, self._controls = found
                self.version = self._proc.version
                self._pass = self._bad = 0
                self.message = tr("leído de Serato")
        self._next_try = self._clock() + RETRY_S
        return self.active

    def _discover(self):
        from ..memory import process as proc_mod
        proc = None
        for name in self.process_names:
            try:
                proc = (self._attach or proc_mod.attach)(name)
                break
            except proc_mod.ProcessNotFound:
                continue
        if proc is None:
            self.message = tr("no se puede leer Serato: ¿está abierto?")
            return None
        t0 = time.monotonic()
        try:
            found = SeratoControls.discover(proc.access, self.decks)
        except SeratoNotReadable as exc:
            log.warning("Serato %s: %s", proc.version, exc)
            compat_report.missing("Serato DJ", proc.version, [str(exc)])
            self.message = str(exc)
            proc.close()
            return None
        except Exception as exc:  # noqa: BLE001  (Serato aún arrancando, versión distinta, sin numpy…)
            log.warning("Serato: %s", exc)
            self.message = str(exc)
            proc.close()
            return None
        compat_report.ok("Serato DJ")
        log.info("Serato %s: %d controles en %.1f s", proc.version, len(found.records), time.monotonic() - t0)
        return proc, found

    def _retry(self) -> None:
        if self._searching or self._found is not None or self._clock() < self._next_try:
            return
        self._searching = True

        def work():
            try:
                self._found = self._discover()
            finally:
                self._next_try = self._clock() + RETRY_S
                self._searching = False
        threading.Thread(target=work, name="serato-controles", daemon=True).start()

    def read(self) -> dict | None:
        """{control: valor}, o None si no se está leyendo."""
        if self._controls is None:
            self._retry()
            return None
        if self._pass % _SLOW == 0:
            self._slow_values = self._controls.read(self._slow)
        self._pass += 1
        values = self._controls.read(self._fast)
        if any((n, 0, 0, 0) not in values for n in _ESSENTIAL):
            self._bad += 1                          # Serato se ha cerrado o ha movido sus datos
            if self._bad >= 25:
                self.close()
            return None
        self._bad = 0
        return {**self._slow_values, **values}

    def pads(self) -> dict[int, dict[str, float]]:
        return self._controls.pads(self.decks) if self._controls is not None else {}

    def deck_controls(self, values: dict, deck: int) -> DeckControls | None:
        first = deck_controls(values, deck)
        if first is None or first.status != 1:
            self._jumps[deck].last = None
            return first
        rate = 1.0 + (first.tempo_pct or 0.0) / 100.0
        jumped = self._jumps[deck].step(self._clock(), values.get(("playhead_position", deck - 1, 0, 0)),
                                        values.get(("bpm", deck - 1, 0, 0)), rate, bool(first.loop or first.slip))
        return deck_controls(values, deck, jumped) if jumped else first

    def close(self) -> None:
        found, self._found = self._found, None
        for proc in (self._proc, found[0] if found else None):
            if proc is not None:
                try:
                    proc.close()
                except Exception:  # noqa: BLE001
                    pass
        self._proc = self._controls = None
        self._next_try = self._clock() + RETRY_S
