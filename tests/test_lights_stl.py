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


def test_pieces_snap_together_and_are_vented():
    d = dict(stl.sample_strips())
    recta = {p.name: p for p in stl.strip_parts(d["recta"], "recta")}
    assert recta["recta_trozo"].count == 3 and recta["recta_trozo_final"].count == 1
    assert "clip" in recta["recta_trozo"].note and "ranuras" in recta["recta_trozo"].note
    assert not any("union" in n for n in recta)
    circ = {p.name: p for p in stl.strip_parts(d["circulo"], "circulo")}
    assert "circulo_trozo_final" not in circ          # cerrado: todos llevan clip
    plain = stl.strip_parts(d["recta"], "r", stl.StlOptions(vents=False))
    assert "0 ranuras" in plain[0].note


def test_generic_15cm_modules(tmp_path):
    parts = {p.name: p for p in stl.module_parts()}
    for n in ("recta", "recta_final", "curva45", "esquina90", "vertical", "vertical_base", "recta_difusor"):
        assert n in parts
    for p in parts.values():
        assert all(_closed(s) for s in p.mesh.shells), p.name
    lo, hi = parts["recta_final"].mesh.bounds()
    assert abs((hi[0] - lo[0]) - 150) < 1
    stl.export_modules(tmp_path)
    assert (tmp_path / "curva45.stl").exists()


def test_column_joint_prints_without_supports():
    for o in (stl.StlOptions(), stl.StlOptions(strip_width=10), stl.StlOptions(strip_width=20, clearance=0.5)):
        hole, male = stl._pocket_profile(o), stl._clip_profile(o)
        for (u0, v0), (u1, v1) in zip(hole, hole[1:]):      # techo: a 45° o un puente de 4 mm como mucho
            if v0 == v1:
                assert abs(u1 - u0) <= 4.0
            elif min(v0, v1) > 0:
                assert abs(v1 - v0) >= abs(u1 - u0) - 1e-6
        wide, neck = max(u for u, _ in male), hole[-1][0]
        assert wide - neck >= 0.6                            # no se sale por detrás
        assert max(v for _, v in male) <= max(v for _, v in hole) - o.clearance
        assert wide <= max(u for u, _ in hole) - o.clearance + 1e-6


def test_vertical_base_is_wide_keyed_and_cable_goes_out_the_back():
    o = stl.StlOptions()
    base = stl.base_mesh(o)
    lo, hi = base.bounds()
    assert hi[0] - lo[0] >= 159
    s, k = stl._socket(o), stl._col_dims(o)
    outline = stl._socket_outline(o)
    # Lengüeta delante (y −): entra entre los raíles del difusor, sin tocar el difusor.
    assert s["tw"] < k["ui"] and -s["d"] / 2 < s["ty"] < s["d"] / 2 - (k["vp"] + o.diffuser_thick)
    assert (s["tw"], s["ty"]) in outline and min(y for _, y in outline) < 0
    # Ranura del cable detrás (y +), abierta hasta fuera; la canaleta empieza antes del difusor.
    assert (s["a"], s["od"] / 2) in outline and s["yf"] < s["d"] / 2 - k["vp"]
    # Los nervios dejan menos hueco que la holgura del encaje.
    assert 0 < s["rib"] < s["c"]
