"""Clases del ejecutable por su nombre: el compilador guarda delante de cada vtable de quién es.

La dirección de una vtable cambia en cada versión de Rekordbox; el nombre de la clase, no tiene por qué.
Una clase que hereda de varias tiene varias vtables, cada una en un sitio del objeto (``base``).
"""

from __future__ import annotations

import struct

from .reader import MemoryReadError, read_pointer


def class_of(mem, rva: int) -> tuple[str, int] | None:
    """(nombre de la clase, ``base``) de la vtable que está en ``rva``."""
    size = getattr(mem, "module_size", 0) or 0
    try:
        col = read_pointer(mem, mem.module_base + rva - 8) - mem.module_base
        if not 0 <= col < (size or 1 << 40):
            return None
        sig, base, _cd, td, _chd, self_rva = struct.unpack("<6I", mem.read_bytes(mem.module_base + col, 24))
        if sig != 1 or self_rva != col:
            return None
        text = b""
        while b"\0" not in text and len(text) < 512:
            text += mem.read_bytes(mem.module_base + td + 16 + len(text), 16)
    except (MemoryReadError, struct.error):
        return None
    text = text.split(b"\0")[0]
    if not (text.startswith(b".?AV") and text.endswith(b"@@")):
        return None
    return text[4:-2].decode("latin1"), base


def find_class_vtable(mem, class_name: str, base: int = 0) -> int | None:
    """RVA de la vtable de una clase. Si no tiene ninguna en ``base`` (la clase ha crecido en esta versión), la
    última: las propias de la clase van detrás de las que hereda. Lento: recorre el ejecutable."""
    size = getattr(mem, "module_size", 0) or 0
    if not size or not class_name:
        return None
    hit = next(_module_find(mem, size, b".?AV" + class_name.encode() + b"@@\0"), None)
    if hit is None:
        return None
    td = hit - 16
    cols: dict[int, int] = {}
    for pos in _module_find(mem, size, struct.pack("<I", td)):
        col = pos - 12                                    # CompleteObjectLocator: firma, base, …, tipo
        try:
            sig, at, _cd, t, _chd, self_rva = struct.unpack("<6I", mem.read_bytes(mem.module_base + col, 24))
        except (MemoryReadError, struct.error):
            continue
        if sig == 1 and t == td and self_rva == col:
            cols.setdefault(at, col)
            if at == base:
                break
    if base not in cols and (base == 0 or not any(cols)):
        return None
    col = cols[base] if base in cols else cols[max(cols)]
    ref = next(_module_find(mem, size, struct.pack("<Q", mem.module_base + col)), None)
    return None if ref is None else ref + 8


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
