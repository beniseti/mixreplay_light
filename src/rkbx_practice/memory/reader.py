"""Resolución de cadenas de punteros y lectura tipada (solo lectura).

El acceso real al proceso lo da un objeto que cumpla :class:`MemoryAccess`
(`process.PymemAccess` en Windows, `FakeMemory` en tests). Este módulo NO
escribe nunca en memoria: la interfaz ni siquiera tiene método de escritura.
"""

from __future__ import annotations

import logging
import struct
import threading
import time
from typing import Protocol

from .offsets import FieldSpec

_log = logging.getLogger(__name__)


class MemoryReadError(RuntimeError):
    pass


class MemoryAccess(Protocol):
    module_base: int
    pointer_size: int

    def read_bytes(self, address: int, size: int) -> bytes:
        """Lee `size` bytes o lanza MemoryReadError."""


_NUMERIC = {
    "f32": ("<f", 4), "f64": ("<d", 8), "i32": ("<i", 4), "u32": ("<I", 4),
    "u8": ("<B", 1), "bool": ("<B", 1),
}


def read_pointer(mem: MemoryAccess, address: int) -> int:
    size = mem.pointer_size
    data = mem.read_bytes(address, size)
    return struct.unpack("<Q" if size == 8 else "<I", data)[0]


def find_vtable_instances(mem, vtable_rva: int, limit: int = 8) -> list[int]:
    """Objetos cuyo primer qword es ``módulo + vtable_rva`` (alineados a 8). Lento: segundos."""
    return find_vtables(mem, {vtable_rva: limit})[vtable_rva]


def find_vtables(mem, limits: dict[int, int]) -> dict[int, list[int]]:
    """Objetos de varias vtables en una sola pasada por la memoria (``limits``: vtable → máximo)."""
    out: dict[int, list[int]] = {rva: [] for rva in limits}
    regions = getattr(mem, "regions", None)
    if regions is None:
        return out
    todo = {rva: mem.module_base + rva for rva in limits}

    def collect(data: bytes, base: int) -> bool:
        for (rva, _), hits in zip(list(todo.items()), _collect(data, base, list(todo.values()))):
            out[rva] += hits
            if len(out[rva]) >= limits[rva]:
                del out[rva][limits[rva]:], todo[rva]
        return not todo

    for base, size in regions():
        if mem.module_base <= base < mem.module_base + (getattr(mem, "module_size", 0) or 0):
            continue                      # la imagen del módulo no tiene objetos de montón
        # Por trozos: en una región grande basta una página que cambie durante la lectura
        # para que falle entera (visto en real: el COLOR no se encontraba en la app).
        for start in range(base, base + size, _SCAN_CHUNK):
            n = min(_SCAN_CHUNK, base + size - start)
            try:
                data = mem.read_bytes(start, n)
            except MemoryReadError:
                data = None
            if data is None:
                for sub in range(start, start + n, 0x1000):     # página a página
                    try:
                        page = mem.read_bytes(sub, min(0x1000, start + n - sub))
                    except MemoryReadError:
                        continue
                    if collect(page, sub):
                        return out
                continue
            if collect(data, start):
                return out
    return out


_SCAN_CHUNK = 1024 * 1024


def _collect(data: bytes, base: int, values: list[int]) -> list[list[int]]:
    """Direcciones (alineadas a 8) de cada valor en el trozo. Con numpy: buscar con `bytes.find` tardaba
    más de medio minuto con Rekordbox y dejaba parada la lectura en vivo mientras tanto."""
    try:
        import numpy as np
    except ImportError:
        return [[base + p for p in _find_all(data, struct.pack("<Q", v)) if (base + p) % 8 == 0] for v in values]
    skip = -base % 8
    arr = np.frombuffer(data, "<u8", (len(data) - skip) // 8, skip) if len(data) >= skip + 8 else np.empty(0, "<u8")
    return [(np.flatnonzero(arr == np.uint64(v)) * 8 + base + skip).tolist() for v in values]


def _find_all(data: bytes, needle: bytes):
    pos = data.find(needle)
    while pos != -1:
        yield pos
        pos = data.find(needle, pos + 1)


VTABLE_RESCAN_S = 10.0


class _VtableCache:
    """Instancia de cada vtable, buscada en segundo plano (el bucle en vivo nunca espera)."""

    def __init__(self):
        self.found: dict[int, int] = {}
        self.busy: set[int] = set()
        self.last_try: dict[int, float] = {}
        self.lock = threading.Lock()
        self.instances: dict[int, tuple[float, list[int], int]] = {}
        self.scan_lock = threading.Lock()
        self.tried: set = set()               # ya buscadas alguna vez, con o sin éxito
        self.wanted: dict[int, int] = {}      # vtables que hacen falta → máximo de objetos

    def want(self, rva: int, limit: int = 32) -> None:
        """Avisa de que hará falta esta vtable: se busca en la misma pasada que las demás."""
        self.wanted[rva] = max(limit, self.wanted.get(rva, 0))

    def get(self, mem, rva: int, match: tuple[int, int] | None = None) -> int | None:
        key = (rva, match)
        obj = self.found.get(key)
        if obj is not None:
            try:
                if read_pointer(mem, obj) == mem.module_base + rva and _matches(mem, obj, match):
                    return obj
            except MemoryReadError:
                pass
            self.found.pop(key, None)     # el objeto se liberó: buscarlo otra vez
        with self.lock:
            if key in self.busy or time.monotonic() - self.last_try.get(key, -1e9) < VTABLE_RESCAN_S:
                return None
            self.busy.add(key)
            self.last_try[key] = time.monotonic()
        if getattr(mem, "vtable_scan_sync", False):
            self._scan(mem, key)
            return self.found.get(key)
        threading.Thread(target=self._scan, args=(mem, key), daemon=True).start()
        return None

    def _instances(self, mem, rva: int, limit: int) -> list[int]:
        """Instancias de la vtable. Una pasada busca todas las que hacen falta (`want`): recorrer la
        memoria cuesta segundos y antes se hacía una vez por vtable (EQ, TRIM, COLOR…)."""
        def fresh(r: int, n: int) -> bool:
            c = self.instances.get(r)
            return (c is not None and time.monotonic() - c[0] < VTABLE_RESCAN_S
                    and (c[2] >= n or len(c[1]) < c[2]))

        with self.scan_lock:
            if not fresh(rva, limit):
                limits = {r: n for r, n in self.wanted.items() if not fresh(r, n)}
                limits[rva] = max(limit, limits.get(rva, 0))
                for r, hits in find_vtables(mem, limits).items():
                    self.instances[r] = (time.monotonic(), hits, limits[r])
            return self.instances[rva][1]

    def _scan(self, mem, key) -> None:
        rva, match = key
        try:
            hits = [h for h in self._instances(mem, rva, 1 if match is None else 32)
                    if _matches(mem, h, match)]
            if hits:
                self.found[key] = hits[0]
            else:
                _log.info("vtable módulo+0x%X %s: no se encontró el objeto (se reintenta)", rva, match or "")
        except Exception:  # noqa: BLE001  (nunca parar la app)
            _log.exception("vtable módulo+0x%X: fallo al buscar el objeto", rva)
        finally:
            with self.lock:
                self.tried.add(key)
                self.busy.discard(key)


def _matches(mem, obj: int, match: tuple[int, int] | None) -> bool:
    if match is None:
        return True
    try:
        return struct.unpack("<i", mem.read_bytes(obj + match[0], 4))[0] == match[1]
    except MemoryReadError:
        return False


def _vtable_cache(mem) -> _VtableCache:
    cache = getattr(mem, "_vtable_cache", None)
    if cache is None:
        cache = _VtableCache()
        try:
            setattr(mem, "_vtable_cache", cache)
        except AttributeError:
            pass
    return cache


def resolve_chain(mem: MemoryAccess, chain: tuple[int, ...], vtable: int | None = None,
                  match: tuple[int, int] | None = None) -> int | None:
    """Dirección final de la cadena, o None si algún puntero intermedio es nulo.

    Con ``vtable`` la cadena sale del objeto que tiene esa vtable (buscado en memoria),
    no del módulo; mientras se busca devuelve None."""
    if vtable is not None:
        obj = _vtable_cache(mem).get(mem, vtable, match)
        if obj is None:
            return None
        addr = obj + chain[0]
    else:
        addr = mem.module_base + chain[0]
    for off in chain[1:]:
        ptr = read_pointer(mem, addr)
        if ptr == 0:
            return None
        addr = ptr + off
    return addr


def _read_string(mem: MemoryAccess, address: int, max_len: int, utf16: bool) -> str | None:
    # Lectura por bloques para no salirnos de una página válida.
    unit = 2 if utf16 else 1
    out = bytearray()
    chunk = 64
    while len(out) < max_len * unit:
        try:
            data = mem.read_bytes(address + len(out), chunk)
        except MemoryReadError:
            if chunk == unit:
                break
            chunk = unit
            continue
        for i in range(0, len(data) - unit + 1, unit):
            piece = data[i:i + unit]
            if piece == b"\x00" * unit:
                return out.decode("utf-16-le" if utf16 else "utf-8", errors="replace") or None
            out += piece
    return out.decode("utf-16-le" if utf16 else "utf-8", errors="replace") or None


def read_field(mem: MemoryAccess, spec: FieldSpec):
    """Lee y normaliza un campo. Devuelve None si la cadena está vacía (puntero nulo)."""
    addr = resolve_chain(mem, spec.chain, spec.vtable, spec.vtable_match)
    if addr is None:
        return None
    t = spec.type
    if t in _NUMERIC:
        fmt, size = _NUMERIC[t]
        raw = struct.unpack(fmt, mem.read_bytes(addr, size))[0]
        if t == "bool":
            return bool(raw)
        if raw != raw:  # NaN
            return None
        if spec.map_range is not None or spec.invert or spec.scale != 1.0:
            return spec.normalize(float(raw))
        return raw
    if t in ("ptr_utf8", "ptr_utf16"):
        ptr = read_pointer(mem, addr)
        if ptr == 0:
            return None
        return _read_string(mem, ptr, spec.max_len, t == "ptr_utf16")
    if t in ("utf8", "utf16"):
        return _read_string(mem, addr, spec.max_len, t == "utf16")
    raise MemoryReadError(f"Tipo no soportado: {t}")


class FakeMemory:
    """Memoria simulada para tests y para la herramienta de offsets."""

    def __init__(self, module_base: int = 0x140000000, pointer_size: int = 8, module_size: int = 0):
        self.module_base = module_base
        self.pointer_size = pointer_size
        self.module_size = module_size    # tamaño de la imagen del módulo (0 = desconocido)
        self._regions: dict[int, bytearray] = {}

    def map(self, address: int, size: int) -> None:
        self._regions[address] = bytearray(size)

    def _locate(self, address: int, size: int) -> tuple[bytearray, int]:
        for base, buf in self._regions.items():
            if base <= address and address + size <= base + len(buf):
                return buf, address - base
        raise MemoryReadError(f"Dirección no mapeada 0x{address:X}")

    def write(self, address: int, data: bytes) -> None:  # solo para preparar tests
        buf, off = self._locate(address, len(data))
        buf[off:off + len(data)] = data

    def write_ptr(self, address: int, value: int) -> None:
        self.write(address, struct.pack("<Q" if self.pointer_size == 8 else "<I", value))

    def write_f32(self, address: int, value: float) -> None:
        self.write(address, struct.pack("<f", value))

    def write_f64(self, address: int, value: float) -> None:
        self.write(address, struct.pack("<d", value))

    def read_bytes(self, address: int, size: int) -> bytes:
        buf, off = self._locate(address, size)
        return bytes(buf[off:off + size])

    def regions(self) -> list[tuple[int, int]]:
        return [(b, len(buf)) for b, buf in self._regions.items()]
