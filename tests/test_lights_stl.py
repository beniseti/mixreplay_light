from collections import Counter

from rkbx_lights import stl


def _closed(shell):
    e = Counter()
    for a, b, c in shell:
        for u, v in ((a, b), (b, c), (c, a)):
            e[(tuple(round(x, 5) for x in u), tuple(round(x, 5) for x in v))] += 1
    return all(e[(k[1], k[0])] == 1 for k in e)


def test_every_shape_gives_closed_parts_that_fit_the_bed(tmp_path):
    lines = stl.export(stl.sample_strips(), tmp_path, stl.StlOptions(bed_mm=220))
    assert (tmp_path / "LEEME.txt").exists()
    for label, strip in stl.sample_strips():
        parts = stl.strip_parts(strip, label)
        assert parts
        for p in parts:
            lo, hi = p.mesh.bounds()
            assert max(hi[0] - lo[0], hi[1] - lo[1]) <= 220
            assert all(_closed(s) for s in p.mesh.shells), p.name
            assert (tmp_path / f"{p.name}.stl").stat().st_size > 84
    assert any("vertical_base" in l for l in lines)


def test_hanging_shapes_have_hooks_and_vertical_has_base():
    d = dict(stl.sample_strips())
    arc = stl.strip_parts(d["arco"], "arco")
    assert all(len(p.mesh.shells) >= 3 for p in arc if "trozo" in p.name)   # pared + pie + anillo
    names = [p.name for p in stl.strip_parts(d["vertical"], "vertical")]
    assert "vertical_base" in names and "vertical_columna" in names


def test_diffusers_for_every_shape():
    for label, strip in stl.sample_strips():
        assert any("difusor" in p.name for p in stl.strip_parts(strip, label)), label
    assert not any("difusor" in p.name for p in stl.strip_parts(stl.sample_strips()[0][1], "x",
                                                                 stl.StlOptions(diffuser=False)))
