"""Datos dentro de objetos con vtable (visto en Rekordbox 7.3.0, diciembre 2026).

Las cadenas de punteros sacadas de un rastreo no aguantan un reinicio de Rekordbox (de 489 al EQ
del deck 3, ninguna), pero el objeto que guarda el dato se puede volver a encontrar siempre por su
vtable (el primer qword del objeto = módulo + RVA fija de la versión). Si hay un objeto por deck,
un i32 del objeto dice cuál es (en 7.3.0: EQ +0x68, TRIM +0x58 = deck − 1).

Solo lectura: nada de aquí escribe en la memoria.
"""
from __future__ import annotations

import json
import struct
from pathlib import Path

MAX_BACK = 0x1000          # hasta dónde se busca el principio del objeto
MAX_INSTANCES = 64         # más copias que esto = no es un objeto «por deck»
DECK_FIELD_SPAN = 0x400    # dónde se busca el campo con el número de deck


def _qword(mem, address: int) -> int | None:
    data = mem.read(address, 8)
    return struct.unpack("<Q", data)[0] if data and len(data) == 8 else None


def _in_module(mem, value: int | None) -> bool:
    return value is not None and mem.module_base <= value < mem.module_base + mem.module_size


def owner_object(mem, address: int, max_back: int = MAX_BACK) -> tuple[int, int] | None:
    """(objeto, RVA de su vtable) que contiene `address`, o None.

    Se busca hacia atrás, de 8 en 8 bytes, el primer qword que apunte a una tabla del módulo cuyo
    primer elemento también esté en el módulo (una vtable apunta a código del módulo)."""
    start = address - address % 8
    for back in range(0, max_back + 1, 8):
        v = _qword(mem, start - back)
        if _in_module(mem, v) and _in_module(mem, _qword(mem, v)):
            return start - back, v - mem.module_base
    return None


def instances(mem, vtable_rva: int, limit: int = MAX_INSTANCES) -> list[int]:
    """Objetos con esa vtable (lento: recorre la memoria, unos segundos)."""
    from rkbx_practice.memory.reader import find_vtable_instances
    from .wizard import _Access
    return find_vtable_instances(_Access(mem), vtable_rva, limit=limit + 1)


def _class_of(mem, rva: int):
    from rkbx_practice.memory.rtti import class_of
    from .wizard import _Access
    return class_of(_Access(mem), rva)


def deck_field(mem, objs: list[int], own: int, deck: int, span: int = DECK_FIELD_SPAN) -> int | None:
    """Desplazamiento del i32 que vale deck − 1 en `own` y un número distinto (0-7) en cada copia."""
    raws = [mem.read(o, span) for o in objs]
    if any(r is None or len(r) < span for r in raws):
        return None
    mine = objs.index(own)
    for off in range(8, span, 4):                     # +0 es la vtable
        vals = [struct.unpack_from("<i", r, off)[0] for r in raws]
        if vals[mine] == deck - 1 and len(set(vals)) == len(vals) and all(0 <= v <= 7 for v in vals):
            return off
    return None


def object_spec(mem, address: int, dtype: str, extra: dict, deck: int | None,
                found: tuple[int, int] | None = None) -> dict | None:
    """Especificación de offsets que lee `address` a través de su objeto, o None si no es posible.

    - Un solo objeto con esa vtable: ``{"vtable", "chain": [desplazamiento]}`` (como el COLOR).
    - Varios: además ``"vtable_match": {"at", "value": deck − 1}`` (como EQ y TRIM)."""
    owner = found or owner_object(mem, address)
    if owner is None:
        return None
    obj, rva = owner
    objs = instances(mem, rva)
    if obj not in objs or len(objs) > MAX_INSTANCES:
        return None
    spec = {"vtable": f"0x{rva:X}", "chain": [hex(address - obj)], "type": dtype, **extra}
    owner_class = _class_of(mem, rva)
    if owner_class is not None:                       # así vale también para la versión siguiente
        spec["class"] = {"name": owner_class[0], "base": hex(owner_class[1])}
    if len(objs) == 1:
        return spec
    if deck is None:
        return None
    at = deck_field(mem, objs, obj, deck)
    if at is None:
        return None
    spec["vtable_match"] = {"at": hex(at), "value": deck - 1}
    return spec


def matches_shape(mem, address: int, shape: dict, deck: int | None) -> bool:
    """¿Está `address` en un objeto con la misma forma que `shape` (de otra versión)?
    Misma posición dentro del objeto y, si lo lleva, el mismo campo de deck."""
    owner = owner_object(mem, address)
    if owner is None or address - owner[0] != int(shape["chain"][0], 16):
        return False
    match = shape.get("vtable_match")
    if not match:
        return True
    if deck is None:
        return False
    data = mem.read(owner[0] + int(str(match["at"]), 16), 4)
    return bool(data) and struct.unpack("<i", data)[0] == deck - 1


def object_shapes(out_dir: Path, version: str, field: str, deck: int | None) -> list[dict]:
    """Especificaciones por objeto del mismo dato en OTRAS versiones de `out_dir` (cualquier serie).
    La vtable cambia en cada versión; lo que se aprovecha es la forma (posición y campo de deck)."""
    out: list[dict] = []
    for p in sorted(Path(out_dir).glob("*.json")):
        if p.name.startswith("_") or p.name.endswith(".candidates.json") or p.stem == version:
            continue
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
            spec = data["global"][field] if deck is None else data["decks"][str(deck)][field]
        except Exception:  # noqa: BLE001
            continue
        if isinstance(spec, dict) and spec.get("vtable") and len(spec.get("chain") or []) == 1:
            out.append(spec)
    return out


def spec_key(spec: dict) -> tuple:
    """Identidad de una especificación: con objeto por deck, la cadena sola no basta."""
    m = spec.get("vtable_match") or {}
    return (tuple(spec.get("chain") or ()), spec.get("vtable"), m.get("at"), m.get("value"))
