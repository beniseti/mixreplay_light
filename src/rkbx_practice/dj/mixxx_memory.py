"""Mixxx en vivo leyendo su memoria (decisión del usuario, 14 diciembre 2026: «debería ser automático
para un usuario con 0 conocimiento»; sustituye al mapeo JS + puerto MIDI virtual, que obligaba a
instalar loopMIDI y activar el mapeo a mano).

Mixxx guarda cada control (``[Channel1] playposition``, ``volume``, ``bpm``…) en un objeto
``ControlDoublePrivate`` que lleva dentro su nombre (``ConfigKey``: dos ``QString`` de Qt 6, cada uno
``{d, ptr UTF-16, tamaño}``) y su valor (``double``). Así que **no hace falta calibrar**: al conectar se
buscan esos objetos por su nombre y después solo se leen sus valores.

1. Se buscan los textos UTF-16 ``playposition`` en la memoria y los ``QString`` que apuntan a ellos.
   El objeto empieza 16 bytes antes de su ``ConfigKey`` (vtable de QObject + d_ptr); la vtable que
   más se repite (dentro de ``mixxx.exe``) es la de los controles.
2. Todos los objetos con esa vtable → {(grupo, control): dirección}.
3. Desplazamiento del valor dentro del objeto: el primero (desde 0xB0, el de Mixxx 2.5.6) en el que
   los controles conocidos tienen valores posibles (volume 0..1, play 0/1…).

Los efectos (cuatro unidades de cuatro) y los botones de los decks (SYNC, tono fijo, SLIP, cascos, hot cues,
beat jump…) son controles como los demás: `deck_controls` y `fx_slots`. Cómo se llama cada efecto está en
el ``effects.xml`` de Mixxx: ``loaded_effect`` es su posición en esa lista.

Solo ``ReadProcessMemory`` (nunca se escribe). Mixxx es GPL y no prohíbe leer su memoria.
Visto en real con Mixxx 2.5.6 (Windows): vtable en módulo+0x67D078, valor en +0xB0 (+0xB8 = valor
por defecto), ~36 000 controles.
"""

from __future__ import annotations

import logging
import math
import struct
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterable, Protocol

from .. import compat_report
from ..config import AppConfig
from ..library.memory_library import InMemoryLibrary
from ..memory.controls import apply_slots
from ..memory.deck_reader import ReadResult
from ..state import ConnectionMode, ConnectionStatus, DeckControls, DeckState, FxSlot, MixerState
from .mixxx_protocol import MixxxDeckData
from ..ui.i18n import tr

log = logging.getLogger(__name__)

ANCHOR_ITEM = "playposition"
VALUE_OFFSETS = [0xB0] + [o for o in range(0x40, 0x140, 8) if o != 0xB0]
CHUNK = 64 * 1024 * 1024
MAX_STR = 120

# Controles de cada deck que se leen (nombre en Mixxx → campo)
DECK_ITEMS = ("track_loaded", "play", "playposition", "duration", "bpm", "file_bpm", "file_key",
              "volume", "pregain", "loop_enabled", "loop_start_position", "loop_end_position",
              "track_samplerate")
# Botones de cada deck (`_deck_controls`). Los de beat jump son momentáneos: 1 mientras se pulsan
_JUMPS = tuple(f"beatjump_{n}{d}" for d in ("forward", "backward")
               for n in ("", *(f"{s}_" for s in ("0.03125", "0.0625", "0.125", "0.25", "0.5",
                                                 1, 2, 4, 8, 16, 32, 64, 128, 256, 512))))
_HOT_PRESS = ("activate", "activatecue", "activateloop", "goto", "gotoandplay", "gotoandloop")
BUTTON_ITEMS = ("play", "track_loaded", "playposition", "duration", "track_samplerate", "key", "file_key", "rate_ratio",
                "cue_point", "sync_enabled", "sync_mode", "keylock", "slip_enabled", "quantize", "pfl", "hotcue_focus",
                "loop_enabled", "loop_start_position", "loop_end_position") + _JUMPS
FX_UNITS = FX_EFFECTS = (1, 2, 3, 4)       # EffectUnit1…4, con cuatro efectos cada una
_AT_CUE_S = 0.05                           # parado a esto del cue = en el cue
_JOIN_GAP = 0x1000                         # valores a menos de esto se leen de un tirón
EFFECT_NAMES = {
    "autopan": "Autopan", "balance": "Balance", "bessel4lvmixeq": "Bessel4 LV-Mix", "bessel8lvmixeq": "Bessel8 LV-Mix",
    "biquadfullkilleq": "BQ EQ/Isolator", "bitcrusher": "Bitcrusher", "compressor": "Compressor",
    "distortion": "Distortion", "echo": "Echo", "filter": "Filter", "flanger": "Flanger", "glitch": "Glitch",
    "graphiceq": "Graphic EQ", "linkwitzrileyeq": "LR8 Isolator", "loudnesscontour": "Loudness", "metronome": "Metronome",
    "moogladder4filter": "Moog Filter", "parametriceq": "Parametric EQ", "phaser": "Phaser", "pitchshift": "Pitch Shift",
    "reverb": "Reverb", "threebandbiquadeq": "BQ EQ", "tremolo": "Tremolo", "whitenoise": "White Noise"}


class Access(Protocol):
    module_base: int
    module_size: int

    def read_bytes(self, address: int, size: int) -> bytes: ...
    def regions(self) -> list[tuple[int, int]]: ...


class ControlsNotFound(RuntimeError):
    pass


def eq_unit(v: float | None) -> float | None:
    """Valor de un knob de EQ / TRIM de Mixxx (0..4, 1 = neutro) → posición 0..1 (0,5 = centro)."""
    if v is None or not math.isfinite(v):
        return None
    if v <= 1.0:
        return max(0.0, v) * 0.5
    return min(1.0, 0.5 + 0.5 * math.log(v) / math.log(4.0))


def fader_unit(v: float | None) -> float | None:
    """Ganancia del fader de canal de Mixxx (curva de audio, 0..1) → posición aproximada 0..1."""
    if v is None or not math.isfinite(v) or v <= 0:
        return 0.0 if v is not None else None
    return max(0.0, min(1.0, 1.0 + math.log10(v)))       # −20 dB = abajo del todo


def _or(v: float | None, default: float) -> float:
    """`v` o, si no se pudo leer, `default` (un knob a 0 es un valor, no una falta)."""
    return default if v is None else v


def _read(acc: Access, addr: int, n: int) -> bytes | None:
    try:
        return acc.read_bytes(addr, n)
    except Exception:  # noqa: BLE001
        return None


def _chunks(acc: Access) -> Iterable[tuple[int, bytes]]:
    for base, size in acc.regions():
        off = 0
        while off < size:
            n = min(CHUNK, size - off)
            data = _read(acc, base + off, n)
            if data:
                yield base + off, data
            off += n


def _qstring(acc: Access, addr: int) -> str | None:
    raw = _read(acc, addr, 24)
    if not raw:
        return None
    _d, ptr, n = struct.unpack("<QQq", raw)
    if not 0 < n <= MAX_STR or ptr < 0x10000:
        return None
    s = _read(acc, ptr, n * 2)
    try:
        return s.decode("utf-16-le") if s else None
    except UnicodeDecodeError:
        return None


def _find_qwords(acc: Access, wanted: set[int]) -> list[tuple[int, int]]:
    """(dirección, valor) de cada qword alineado cuyo valor está en ``wanted``."""
    import numpy as np
    arr = np.fromiter(wanted, dtype=np.uint64)
    out = []
    for base, data in _chunks(acc):
        a = np.frombuffer(data[:len(data) // 8 * 8], dtype="<u8")
        for i in np.nonzero(np.isin(a, arr))[0]:
            out.append((base + int(i) * 8, int(a[i])))
    return out


def find_vtables(acc: Access) -> list[int]:
    """Vtables candidatas a ``ControlDoublePrivate`` (absolutas), de la más repetida a la menos:
    otros objetos (ControlObject, proxies) también llevan un ConfigKey detrás de su vtable."""
    pat = ANCHOR_ITEM.encode("utf-16-le") + b"\0\0"
    strings: set[int] = set()
    for base, data in _chunks(acc):
        p = data.find(pat)
        while p >= 0:
            if p % 2 == 0:
                strings.add(base + p)
            p = data.find(pat, p + 2)
    if not strings:
        raise ControlsNotFound(tr("no aparecen los controles de Mixxx en memoria"))
    lo, hi = acc.module_base, acc.module_base + acc.module_size
    votes: dict[int, int] = {}
    for slot, _ in _find_qwords(acc, strings):
        key = slot - 8 - 24                       # ConfigKey: grupo (24 B) y control (d, ptr, n)
        raw = _read(acc, key - 16, 8)
        if not raw:
            continue
        vt = struct.unpack("<Q", raw)[0]
        if lo <= vt < hi and _qstring(acc, key + 24) == ANCHOR_ITEM and \
                (_qstring(acc, key) or "").startswith("["):
            votes[vt] = votes.get(vt, 0) + 1
    if not votes:
        raise ControlsNotFound(tr("no se reconoce el formato de los controles de esta versión de Mixxx"))
    log.debug("Mixxx: vtables candidatas %s",
              {hex(k - acc.module_base): v for k, v in votes.items()})
    return sorted(votes, key=votes.get, reverse=True)


def find_controls(acc: Access, vtable: int, groups_prefix: tuple[str, ...]) -> dict[tuple[str, str], int]:
    """{(grupo, control): dirección del objeto} de los grupos que empiezan por ``groups_prefix``."""
    out: dict[tuple[str, str], int] = {}
    for obj, _ in _find_qwords(acc, {vtable}):
        group = _qstring(acc, obj + 16)
        if not group or not group.startswith(groups_prefix):
            continue
        item = _qstring(acc, obj + 40)
        if item:
            out.setdefault((group, item), obj)
    return out


def _plausible(vals: dict[str, float]) -> bool:
    def flag(x):
        return x in (0.0, 1.0)
    checks = [("volume", lambda x: 0.0 <= x <= 1.0001), ("play", flag), ("track_loaded", flag),
              ("duration", lambda x: 0.0 <= x < 24 * 3600), ("bpm", lambda x: 0.0 <= x < 1000),
              ("track_samplerate", lambda x: x == 0.0 or 8000 <= x <= 384000)]
    seen = 0
    for name, ok in checks:
        if name in vals:
            seen += 1
            if not (math.isfinite(vals[name]) and ok(vals[name])):
                return False
    return seen >= 4


def find_value_offset(acc: Access, controls: dict[tuple[str, str], int]) -> int:
    for off in VALUE_OFFSETS:
        good = 0
        for deck in (1, 2):
            vals = {}
            for item in ("volume", "play", "track_loaded", "duration", "bpm", "track_samplerate"):
                obj = controls.get((f"[Channel{deck}]", item))
                raw = _read(acc, obj + off, 8) if obj else None
                if raw:
                    vals[item] = struct.unpack("<d", raw)[0]
            good += _plausible(vals)
        if good == 2:
            return off
    raise ControlsNotFound(tr("no se encuentra el valor de los controles de Mixxx"))


@dataclass
class ControlMap:
    addresses: dict[tuple[str, str], int]       # (grupo, control) → dirección del valor (double)

    @classmethod
    def discover(cls, acc: Access, decks: int) -> "ControlMap":
        t0 = time.monotonic()
        prefixes = tuple(f"[Channel{n}]" for n in range(1, 5)) + tuple(
            f"[{r}_[Channel{n}]" for r in ("EqualizerRack1", "QuickEffectRack1") for n in range(1, 5)) + \
            ("[EffectRack1_EffectUnit", "[Master]", "[App]", "[Mixer]")
        for vt in find_vtables(acc)[:6]:
            controls = find_controls(acc, vt, prefixes)
            try:
                off = find_value_offset(acc, controls)
                break
            except ControlsNotFound:
                continue
        else:
            raise ControlsNotFound(tr("no se encuentra el valor de los controles de Mixxx"))
        log.info("Mixxx: %d controles (vtable módulo+0x%X, valor en +0x%X) en %.1f s", len(controls),
                 vt - acc.module_base, off, time.monotonic() - t0)
        return cls({k: v + off for k, v in controls.items()})

    def get(self, acc: Access, group: str, item: str) -> float | None:
        addr = self.addresses.get((group, item))
        raw = _read(acc, addr, 8) if addr else None
        if not raw:
            return None
        v = struct.unpack("<d", raw)[0]
        return v if math.isfinite(v) else None

    def read(self, acc: Access, keys: Iterable[tuple[str, str]]) -> dict[tuple[str, str], float]:
        """Muchos valores de una vez, juntando los que están cerca. Los que no se pueden leer no salen."""
        out: dict[tuple[str, str], float] = {}
        spans: list[tuple[int, int, list]] = []
        for addr, key in sorted((self.addresses[k], k) for k in set(keys) if k in self.addresses):
            if spans and addr - spans[-1][1] < _JOIN_GAP:
                a, _b, items = spans[-1]
                spans[-1] = (a, addr + 8, items + [(addr, key)])
            else:
                spans.append((addr, addr + 8, [(addr, key)]))
        for a, b, items in spans:
            data = _read(acc, a, b - a)
            for addr, key in items:                # un hueco sin memoria en medio: de uno en uno
                raw = data[addr - a:addr - a + 8] if data else _read(acc, addr, 8)
                if raw and math.isfinite(v := struct.unpack("<d", raw)[0]):
                    out[key] = v
        return out


# --- botones y efectos -------------------------------------------------------------------
@dataclass(frozen=True)
class EffectNames:
    """Nombres de los efectos, en el orden de los menús de Mixxx (su `effects.xml`)."""
    effects: tuple[str, ...] = ()
    quick: tuple[str, ...] = ()            # efectos rápidos (el knob de filtro de cada canal)

    @classmethod
    def load(cls, path: Path) -> "EffectNames":
        import xml.etree.ElementTree as ET
        try:
            root = ET.parse(path).getroot()
        except (OSError, ET.ParseError) as exc:
            log.info("Mixxx: sin nombres de efectos (%s)", exc)
            return cls()
        ids = [(e.findtext("Id") or "").split(" ")[0].rsplit(".", 1)[-1] for e in root.iterfind("VisibleEffects/Effect")]
        return cls(tuple(EFFECT_NAMES.get(i, i) for i in ids),
                   tuple(e.text or "" for e in root.iterfind("QuickEffectPresetList/ChainPresetName")))


def _position(v: float | None, rate: float | None) -> float | None:
    """Posición de Mixxx (muestras estéreo, dos por frame) en segundos."""
    return v / (2 * rate) if v is not None and v >= 0 and rate else None


def deck_controls(values: dict, n: int, hot: dict) -> DeckControls:
    """Botones del deck. ``hot``: valores de su último hot cue usado (``hotcue_N_…``)."""
    g = f"[Channel{n}]"
    v = lambda item: values.get((g, item))               # noqa: E731
    on = lambda item: None if v(item) is None else v(item) > 0      # noqa: E731
    if not v("track_loaded"):
        return DeckControls(status=0)
    rate, cue = v("track_samplerate"), _position(v("cue_point"), v("track_samplerate"))
    pos = (v("playposition") or 0.0) * (v("duration") or 0.0)
    status = 1 if v("play") else 3 if cue is not None and abs(pos - cue) <= _AT_CUE_S else 2
    # Claves: 1…12 mayores y 13…24 menores, de semitono en semitono
    now, orig, shift = v("key"), v("file_key"), None
    if now and orig and (now > 12) == (orig > 12):
        shift = (int(now - orig) + 5) % 12 - 5
    ratio, loop = v("rate_ratio"), on("loop_enabled")
    pad = int(v("hotcue_focus") or 0)
    hot_s = _position(hot.get((g, f"hotcue_{pad}_position")), rate) if pad > 0 else None
    return DeckControls(
        status=status, tempo_pct=round((ratio - 1.0) * 100.0, 2) if ratio and 0.05 < ratio < 20 else None, key_shift=shift,
        # 2 y 3 = líder. Mixxx lo elige solo entre los decks con SYNC, y su botón también da 2 (visto en 2.5.6)
        master=None if v("sync_mode") is None else v("sync_mode") >= 2,
        sync=on("sync_enabled"), master_tempo=on("keylock"), slip=on("slip_enabled"), quantize=on("quantize"),
        phones=on("pfl"), loop=loop,
        loop_in_s=_position(v("loop_start_position"), rate) if loop else None,
        loop_out_s=_position(v("loop_end_position"), rate) if loop else None,
        cue_s=cue, last_cue_s=hot_s, last_cue_is_hot=None if hot_s is None else True,
        near_hot_cue=pad if hot_s is not None else None,
        hot_pad=pad if hot_s is not None and any(hot.get((g, f"hotcue_{pad}_{p}")) for p in _HOT_PRESS) else None,
        jump_pad=0 if any(v(j) for j in _JUMPS) else None)


def fx_slots(values: dict, names: EffectNames) -> tuple[FxSlot, ...] | None:
    """Los efectos cargados en cada unidad. Con MIX a cero no se oyen: cuentan como apagados."""
    out = []
    for u in FX_UNITS:
        unit = f"[EffectRack1_EffectUnit{u}]"
        mix = values.get((unit, "mix"))
        works = bool(values.get((unit, "enabled"), 1.0)) and (mix is None or mix > 0.01)
        decks = tuple(n for n in (1, 2, 3, 4) if values.get((unit, f"group_[Channel{n}]_enable")))
        master = any(values.get((unit, f"group_[{m}]_enable")) for m in ("Master", "MasterOutput"))
        for s in FX_EFFECTS:
            get = lambda item, g=f"[EffectRack1_EffectUnit{u}_Effect{s}]": values.get((g, item))      # noqa: E731
            i = int(get("loaded_effect") or 0)
            if not (i or get("loaded")):
                continue
            fx = names.effects[i - 1] if 0 < i <= len(names.effects) else f"#{i}" if i else None
            out.append(FxSlot(u, s, works and bool(get("enabled")), fx, None,
                              None if mix is None else round(mix, 3), decks, master))
    return tuple(out) or None


def _wanted(decks: int) -> list[tuple[str, str]]:
    keys = [(f"[Channel{n}]", item) for n in range(1, decks + 1) for item in BUTTON_ITEMS]
    keys += [(f"[QuickEffectRack1_[Channel{n}]]", item) for n in range(1, decks + 1)
             for item in ("enabled", "loaded_chain_preset", "num_chain_presets")]
    for u in FX_UNITS:
        unit = f"[EffectRack1_EffectUnit{u}]"
        keys += [(unit, item) for item in ("enabled", "mix", *(f"group_[{c}]_enable" for c in (
            "Channel1", "Channel2", "Channel3", "Channel4", "Master", "MasterOutput")))]
        keys += [(f"[EffectRack1_EffectUnit{u}_Effect{s}]", item) for s in FX_EFFECTS
                 for item in ("enabled", "loaded", "loaded_effect")]
    return keys


def deck_data(acc: Access, cmap: ControlMap, n: int) -> MixxxDeckData:
    g = f"[Channel{n}]"
    v = {item: cmap.get(acc, g, item) for item in DECK_ITEMS}
    eq_g = f"[EqualizerRack1_{g}_Effect1]"
    dur = v["duration"] or 0.0
    pos = v["playposition"]
    rate = v["track_samplerate"] or 0.0
    loop = bool(v["loop_enabled"])
    ls, le = v["loop_start_position"], v["loop_end_position"]
    xf = cmap.get(acc, "[Master]", "crossfader")
    return MixxxDeckData(
        deck=n, playing=bool(v["play"]), loaded=bool(v["track_loaded"]), loop_enabled=loop,
        position_s=(pos or 0.0) * dur, bpm=v["bpm"] or 0.0, volume=fader_unit(v["volume"]) or 0.0,
        eq_low=_or(eq_unit(cmap.get(acc, eq_g, "parameter1")), 0.5),
        eq_mid=_or(eq_unit(cmap.get(acc, eq_g, "parameter2")), 0.5),
        eq_high=_or(eq_unit(cmap.get(acc, eq_g, "parameter3")), 0.5),
        gain=_or(eq_unit(v["pregain"]), 0.5),
        filter=_or(cmap.get(acc, f"[QuickEffectRack1_{g}]", "super1"), 0.5),
        crossfader=((xf + 1.0) / 2.0) if xf is not None else 0.5,
        duration_s=dur, file_bpm=v["file_bpm"] or 0.0, key_id=int(v["file_key"] or 0),
        # Las posiciones de loop van en muestras estéreo (2 por frame)
        loop_start_s=(ls / (2 * rate)) if loop and ls is not None and ls >= 0 and rate else None,
        loop_end_s=(le / (2 * rate)) if loop and le is not None and le >= 0 and rate else None)


class MixxxMemorySource:
    """DeckSource de Mixxx por lectura de memoria: no hay que instalar ni activar nada."""

    def __init__(self, cfg: AppConfig, library: InMemoryLibrary | None,
                 attach: Callable | None = None, users_of: Callable | None = None):
        from ..memory.open_files import users_of as default_users_of
        from .mixxx import MixxxMatcher
        self._users_of = users_of or default_users_of
        self.cfg = cfg
        self.decks = cfg.rekordbox.decks
        self.matcher = MixxxMatcher(library, is_open=self._is_open)
        self._attach = attach
        self._proc = None
        self._cmap: ControlMap | None = None
        self._track: dict[int, tuple[tuple, object]] = {}
        self._matching: dict[int, tuple] = {}      # deck → tema que se está reconociendo (en un hilo)
        self._first = True
        self._names = EffectNames()
        self._wanted = _wanted(self.decks)
        self.version = "Mixxx"

    @property
    def _acc(self):
        return self._proc.access

    def connect(self) -> ConnectionStatus:
        from ..live.sources import SourceError
        from ..memory import process as proc_mod
        attach = self._attach or proc_mod.attach
        proc = None
        for name in ("mixxx.exe", "mixxx"):
            try:
                proc = attach(name)
                break
            except proc_mod.ProcessNotFound:
                continue
        if proc is None:
            raise SourceError(tr("Mixxx no está abierto"))
        try:
            self._cmap = ControlMap.discover(proc.access, self.decks)
        except ControlsNotFound as exc:
            compat_report.missing("Mixxx", proc.version, [str(exc)])
            proc.close()
            raise SourceError(tr("No se pueden leer los datos de Mixxx: {error}", error=exc)) from exc
        compat_report.ok("Mixxx")
        self._proc = proc
        self._track.clear()
        self._matching.clear()
        self._first = True
        self._names = self._effect_names()
        self.version = proc.version or "Mixxx"
        fields = ("track_path", "bpm", "position", "fader", "eq_low", "eq_mid", "eq_high", "gain", "color_fx")
        return ConnectionStatus(ConnectionMode.FULL, proc.version, tr("Leyendo Mixxx directamente."),
                                software="Mixxx",
                                deck_fields=tuple((n, fields) for n in range(1, self.decks + 1)))

    def _effect_names(self) -> EffectNames:
        from .mixxx import default_db_path
        db = self.cfg.dj.mixxx.db_path or default_db_path()
        return EffectNames.load(Path(db).with_name("effects.xml")) if db else EffectNames()

    def _controls(self) -> tuple[list[DeckControls], dict]:
        """Botones de cada deck, y los valores leídos (de ahí salen también los efectos)."""
        acc, cmap = self._acc, self._cmap
        values = cmap.read(acc, self._wanted)
        keys = []
        for n in range(1, self.decks + 1):
            g = f"[Channel{n}]"
            if (pad := int(values.get((g, "hotcue_focus"), 0))) > 0:
                keys += [(g, f"hotcue_{pad}_{x}") for x in ("position", *_HOT_PRESS)]
        hot = cmap.read(acc, keys)
        return [deck_controls(values, n, hot) for n in range(1, self.decks + 1)], values

    def _quick_effects(self, d: DeckState, values: dict, used: set) -> DeckState:
        """El knob de filtro solo cuenta con su efecto rápido encendido; en ``used``, cómo se llama."""
        get = lambda item: values.get((f"[QuickEffectRack1_[Channel{d.deck}]]", item))      # noqa: E731
        if get("enabled") == 0.0:
            return d.with_(color_fx=0.5) if d.color_fx is not None else d
        i, names = int(get("loaded_chain_preset") or 0), self._names.quick
        # La lista de Mixxx lleva además «---» (0). Si no mide lo mismo, el archivo es de otro momento
        if 0 < i <= len(names) and get("num_chain_presets") == len(names) + 1:
            used.add(names[i - 1])
        return d

    def _is_open(self, path: str) -> bool | None:
        proc = self._proc
        users = self._users_of(path) if proc is not None else None
        return None if users is None else proc.pid in users

    def _recognise(self, d: MixxxDeckData, sig: tuple):
        """(firma, tema) del deck o None mientras se averigua. Preguntar a Windows qué archivo está
        abierto tarda decenas de ms: va en un hilo (salvo al conectar) para no frenar el directo."""
        cached = self._track.get(d.deck)
        if cached is not None and cached[0] == sig:
            return cached
        if self._first:
            self._track[d.deck] = (sig, self.matcher.match(d, {}))
            return self._track[d.deck]
        if self._matching.get(d.deck) != sig:
            self._matching[d.deck] = sig

            def work() -> None:
                try:
                    track = self.matcher.match(d, {})
                except Exception:  # noqa: BLE001
                    log.exception("Mixxx: no se pudo reconocer el tema del deck %d", d.deck)
                    track = None
                if self._matching.get(d.deck) == sig:        # si ya hay otro tema, no vale
                    self._track[d.deck] = (sig, track)
                    self._matching.pop(d.deck, None)

            threading.Thread(target=work, name="mixxx-track", daemon=True).start()
        # Misma duración: Mixxx acaba de analizar el tema (BPM y tonalidad nuevos), no es otro
        return cached if cached is not None and cached[0][0] == sig[0] else None

    def _deck_state(self, d: MixxxDeckData) -> DeckState:
        from .mixxx import TRACK_PREFIX
        if not d.loaded:
            self._track.pop(d.deck, None)          # otro tema puede durar lo mismo: se mira otra vez
            self._matching.pop(d.deck, None)
            return DeckState(deck=d.deck, fader=d.volume, eq_low=d.eq_low, eq_mid=d.eq_mid,
                             eq_high=d.eq_high, gain=d.gain)
        sig = (round(d.duration_s, 3), round(d.file_bpm, 2), d.key_id)
        cached = self._recognise(d, sig)
        if cached is None:                         # unas décimas: como si aún se estuviera cargando
            return DeckState(deck=d.deck, fader=d.volume, eq_low=d.eq_low, eq_mid=d.eq_mid,
                             eq_high=d.eq_high, gain=d.gain)
        track = cached[1]
        key = f"{TRACK_PREFIX}{track.id}" if track else f"{TRACK_PREFIX}?{d.deck}:{sig[0]}:{sig[1]}"
        return DeckState(deck=d.deck, track_path=key, track_id=track.id if track else None,
                         bpm=d.bpm or None, position_s=d.position_s, fader=d.volume,
                         eq_low=d.eq_low, eq_mid=d.eq_mid, eq_high=d.eq_high, gain=d.gain,
                         color_fx=d.filter, playing=d.playing)

    def read(self) -> ReadResult:
        from ..live.sources import SourceError
        if self._proc is None or self._cmap is None:
            raise SourceError(tr("No conectado"))
        if not self._proc.is_alive():
            raise SourceError(tr("Mixxx se ha cerrado"))
        data = [deck_data(self._acc, self._cmap, n) for n in range(1, self.decks + 1)]
        buttons, values = self._controls()
        quick: set[str] = set()
        decks = tuple(self._quick_effects(self._deck_state(d).with_(controls=c), values, quick)
                      for d, c in zip(data, buttons))
        self._first = False
        xf = data[0].crossfader if data else None
        mixer = MixerState(crossfader=xf if self.cfg.mixer.crossfader_enabled else None,
                           color_fx_type=quick.pop() if len(quick) == 1 else None)
        return apply_slots(ReadResult(decks, mixer, [], len(data)), fx_slots(values, self._names))

    def is_alive(self) -> bool:
        return self._proc is not None and self._proc.is_alive()

    def close(self) -> None:
        if self._proc is not None:
            self._proc.close()
        self._proc = None
        self._cmap = None
