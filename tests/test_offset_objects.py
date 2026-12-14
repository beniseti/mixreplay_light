"""Calibración por objeto (vtable): como el EQ y el TRIM de Rekordbox 7.3.0 con 4 decks."""
import json
import struct

import pytest

from rkbx_practice.memory.reader import FakeMemory
from rkbx_practice.offset_detect import objects
from rkbx_practice.offset_detect.memscan import FakeProcessMemory
from rkbx_practice.offset_detect.wizard import _spec_reader, deduce_candidates

MOD = 0x100000
VT = 0x3B000            # RVA de la vtable
CODE = 0x1000           # la vtable apunta a «código» del módulo
HEAP = 0x5000000
DECK_ORDER = (2, 3, 0, 1)   # en memoria los objetos no van en el orden de los decks


def make_mem():
    fake = FakeMemory(module_size=MOD)
    fake.map(fake.module_base, MOD)
    fake.map(HEAP, 0x4000)
    fake.write_ptr(fake.module_base + VT, fake.module_base + CODE)
    objs = {}
    for i, idx in enumerate(DECK_ORDER):
        obj = HEAP + 0x100 + i * 0x400
        fake.write_ptr(obj, fake.module_base + VT)
        fake.write(obj + 0x68, struct.pack("<i", idx))
        fake.write(obj + 0x104, struct.pack("<i", (1, 3, 6, 0)[i]))     # otro i32 pequeño, no es el deck
        for k, off in enumerate((0x70, 0x78, 0x80)):                     # HI, MID, LOW
            fake.write_f64(obj + off, 0.1 * (idx + 1) + 0.01 * k)
        objs[idx + 1] = obj
    return FakeProcessMemory(fake, MOD), objs


def test_owner_object_and_deck_field():
    mem, objs = make_mem()
    assert objects.owner_object(mem, objs[3] + 0x80) == (objs[3], VT)
    spec = objects.object_spec(mem, objs[3] + 0x80, "f64", {"map": [0.0, 1.0]}, 3)
    assert spec == {"vtable": f"0x{VT:X}", "chain": ["0x80"], "type": "f64", "map": [0.0, 1.0],
                    "vtable_match": {"at": "0x68", "value": 2}}
    assert _spec_reader(mem)(spec) == pytest.approx(0.32)


def test_single_object_needs_no_match():
    mem, objs = make_mem()
    for d in (1, 2, 4):                      # deja una sola instancia (como el COLOR)
        mem.fake.write_ptr(objs[d], 0)
    spec = objects.object_spec(mem, objs[3] + 0x78, "f64", {}, 3)
    assert spec == {"vtable": f"0x{VT:X}", "chain": ["0x78"], "type": "f64"}


def test_other_decks_deduced_from_deck_number():
    mem, objs = make_mem()
    known = {("eq_low", 3): objects.object_spec(mem, objs[3] + 0x80, "f64", {}, 3)}
    read = _spec_reader(mem)
    for deck in (1, 2, 4):
        cand = deduce_candidates("eq_low", deck, known)[0]
        assert cand["vtable_match"]["value"] == deck - 1
        assert read(cand) == pytest.approx(0.1 * deck + 0.02)
    # HI y MID del mismo deck: mismo objeto, otro desplazamiento
    hi = deduce_candidates("eq_high", 3, known)[0]
    assert hi["chain"] == ["0x70"] and read(hi) == pytest.approx(0.3)


def test_matches_shape_of_other_version(tmp_path):
    mem, objs = make_mem()
    shape = {"vtable": "0x999", "vtable_match": {"at": "0x68", "value": 0}, "chain": ["0x80"], "type": "f64"}
    (tmp_path / "7.2.9.json").write_text(json.dumps({"decks": {"3": {"eq_low": shape}}}), encoding="utf-8")
    shapes = objects.object_shapes(tmp_path, "7.4.0", "eq_low", 3)
    assert shapes == [shape]
    assert objects.matches_shape(mem, objs[3] + 0x80, shape, 3)
    assert not objects.matches_shape(mem, objs[3] + 0x78, shape, 3)    # otra posición
    assert not objects.matches_shape(mem, objs[1] + 0x80, shape, 3)    # otro deck
