import math
from collections import Counter

from rkbx_lights import stl


def _closed(shell):
    e = Counter()
    for a, b, c in shell:
        for u, v in ((a, b), (b, c), (c, a)):
            e[(tuple(round(x, 5) for x in u), tuple(round(x, 5) for x in v))] += 1
    return all(e[(k[1], k[0])] == 1 for k in e)


HANGING = [n for n in ("recta", "curva22_baja", "curva22_sube", "curva45_baja", "curva45_sube",
                        "esquina90_baja", "esquina90_sube")]


def _inside(pt, shell):
    """Punto dentro de una pieza cerrada (rayo hacia +x)."""
    x, y, z = pt
    n = 0
    for a, b, c in shell:
        d = (b[1] - a[1]) * (c[2] - a[2]) - (b[2] - a[2]) * (c[1] - a[1])
        if abs(d) < 1e-12:
            continue
        u = ((y - a[1]) * (c[2] - a[2]) - (z - a[2]) * (c[1] - a[1])) / d
        v = ((b[1] - a[1]) * (z - a[2]) - (b[2] - a[2]) * (y - a[1])) / d
        if u >= 0 and v >= 0 and u + v <= 1 and a[0] + u * (b[0] - a[0]) + v * (c[0] - a[0]) > x:
            n += 1
    return n % 2 == 1


def _unsupported(mesh):
    """Caras que miran hacia abajo a más de 45° por encima de la cama, sin nada debajo, más grandes
    que un puente corto (10 mm)."""
    m = mesh.placed()
    bad = []
    for i, sh in enumerate(m.shells):
        for a, b, c in sh:
            n = stl._norm(stl._cross(stl._sub(b, a), stl._sub(c, a)))
            if n[2] >= -0.72 or max(a[2], b[2], c[2]) <= 0.3:
                continue
            if max(math.dist(p[:2], q[:2]) for p, q in ((a, b), (b, c), (c, a))) <= 10.5:
                continue
            g = [(a[k] + b[k] + c[k]) / 3 for k in range(3)]
            g[2] -= 0.3
            if not any(_inside(g, s2) for j, s2 in enumerate(m.shells) if j != i):
                bad.append(g)
    return bad


def test_generic_15cm_modules(tmp_path):
    parts = {p.name: p for p in stl.module_parts()}
    for n in HANGING:
        assert n in parts and f"{n}_final" in parts
    for n in ("vertical", "vertical_final", "vertical_base", "vertical_difusor", "difusor", "esquina90_difusor"):
        assert n in parts
    assert parts["esquina90_difusor"].count == 2
    for p in parts.values():
        assert all(_closed(s) for s in p.mesh.shells), p.name
        lo, hi = p.mesh.bounds()
        assert max(hi[k] - lo[k] for k in range(3)) <= 220, p.name
    lines = stl.export_modules(tmp_path)
    assert (tmp_path / "curva45_baja.stl").exists() and (tmp_path / "LEEME.txt").exists()
    assert any("brim" in line for line in lines)


def test_hanging_modules_print_standing_without_supports():
    parts = {p.name: p for p in stl.module_parts()}
    for n in HANGING:
        for name in (n, f"{n}_final"):
            assert _unsupported(parts[name].mesh) == [], name


def test_hanging_profile_is_narrow_and_hook_like_the_drawing():
    o = stl.StlOptions()
    prof = stl.hang_profile(o)
    us, vs = [u for u, _ in prof], [v for _, v in prof]
    assert max(us) - min(us) <= o.strip_width + 10
    assert max(vs) - min(vs) <= 16
    # Gancho encima de la espalda, abierto: la punta deja `hook_gap`, menos que el hueco del cable.
    ring, post = stl.hook_profile(o)
    assert max(v for _, v in ring + post) < -o.back + 0.5    # todo detrás de la espalda
    tip_low = -max(v for u, v in ring if u > 0)          # el punto más bajo de la punta (v' = −v)
    assert abs(tip_low - (o.back + o.hook_gap)) < 0.05
    assert o.hook_gap < o.hook_hole
    assert stl.hook_top(o) < 22


def test_all_hanging_modules_join_the_same_way():
    o = stl.StlOptions()
    d = stl.hang_dims(o)
    for kind, deg in (("line", 0), ("arc", 22.5), ("arc", 45), ("corner", 90)):
        pts, _ = stl.module_path(kind, deg, o)
        assert abs(stl._cum(pts)[-1] - stl.MODULE_MM) < 0.01
        if kind == "corner":
            continue
        # Recto en el principio (hueco) y en el final (de donde sale la lengüeta).
        (p0, t0), (p1, t1) = stl._at(pts, 0.0), stl._at(pts, d["female"])
        assert t0 == t1 and t0 == (0.0, 1.0)
        (q0, u0), (q1, u1) = stl._at(pts, stl.MODULE_MM - o.joint_len), stl._at(pts, stl.MODULE_MM)
        assert all(abs(a - b) < 1e-9 for a, b in zip(u0, u1))
    # Lengüeta en el hueco: con holgura, en cola de milano (no se sale hacia la tira).
    assert d["tw"] + d["c"] <= d["e"] and d["twi"] < d["tw"]
    # Los resaltes caen en los tramos rectos de las dos piezas que cubre la grapa.
    assert stl.BUMP_S[1] < min(stl.CLIP_HALF, o.joint_len, d["female"])


def test_hanging_clip_flexes_in_layer_and_catches_the_bumps():
    """Visto al imprimir: la pestaña impresa de pie se rompía. La grapa se imprime de pie con el
    perfil en la cama: los brazos se doblan dentro de la capa, poco (< 1,5 % de deformación)."""
    o = stl.StlOptions()
    d = stl.hang_dims(o)
    clip = stl.clip_mesh(o)
    assert all(_closed(s) for s in clip.shells)
    assert _unsupported(clip) == []
    lo, hi = clip.bounds()
    assert abs(hi[2] - lo[2] - 2 * stl.CLIP_HALF) < 1e-6
    bump = stl.bump_profile(o)
    v_bump = min(v for _, v in bump)
    arm = v_bump - (-d["Tb"] - d["c"])                 # del lomo al resalte
    strain = 1.5 * o.clip_arm * o.clip_bump / arm ** 2
    assert strain < 0.015
    # Cabe en la cama junto a lo demás y no toca la tira: los brazos van por fuera de las paredes.
    assert hi[0] - lo[0] < 30


def test_vertical_snaps_and_fits_tighter():
    o = stl.StlOptions()
    assert o.column_fit < o.clearance
    full, wide = stl._pocket_profile(o), stl._pocket_profile(o, o.column_snap + 0.05)
    prong = stl._prong(o, 1.0, o.column_snap)
    assert max(u for u, _ in prong) < max(u for u, _ in wide)          # el resalte cabe en el escalón
    assert max(u for u, _ in prong) > max(u for u, _ in full)          # y no pasa sin doblarse
    assert min(u for u, _ in prong) - o.column_snap > 0                # la ranura deja doblarse
    x1, x2 = stl.SNAP_POCKET
    assert x1 < stl.SNAP_X[0] and stl.SNAP_X[3] < x2 < o.clip_len


def test_layout_plan(tmp_path):
    lines = stl.export(stl.sample_strips(), tmp_path)
    text = "\n".join(lines)
    assert "recta.stl ×4 + recta_final.stl ×1" in text
    assert "no se puede" in text                               # arcos vistos desde arriba
    assert (tmp_path / "vertical_base.stl").exists() and (tmp_path / "vertical_columna.stl").exists()


def test_diffusers():
    names = [p.name for p in stl.module_parts()]
    assert "difusor" in names
    assert not any("difusor" in n for n in (p.name for p in stl.module_parts(stl.StlOptions(diffuser=False))))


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
        assert max(v for _, v in male) <= max(v for _, v in hole) - o.column_fit
        assert wide <= max(u for u, _ in hole) - o.column_fit + 1e-6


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


def test_diffuser_thin_centre_like_the_pla_test():
    """Sección como el difusor probado en PLA blanco: 1,2 mm en los bordes, 0,4 en el centro, 2 mm
    con los nervios, y los bordes que entran en las ranuras planos."""
    o = stl.StlOptions()
    sec = stl.diffuser_section(o, 8.2, 0.8)
    vs = [v for _, v in sec]
    assert min(vs) == 0.8 and abs(max(vs) - 2.0) < 1e-9
    assert abs(min(v for u, v in sec if abs(u) <= 4.8) - 1.2) < 1e-9
    assert all(abs(v - 2.0) < 1e-9 for u, v in sec if abs(u) >= 7.2 and v > 0.8)
    (lo, hi) = stl.column_diffuser_mesh(o, 150.0).bounds()
    assert abs(hi[2] - lo[2] - 2.0) < 1e-6 and abs(hi[1] - lo[1] - 16.4) < 1e-6


def test_test_cuts(tmp_path):
    o = stl.StlOptions()
    parts = {p.name: p for p in stl.test_cut_parts(o)}
    for n in ("prueba_union", "prueba_union_final", "prueba_difusor", "prueba_columna",
              "prueba_columna_final", "prueba_columna_difusor", "prueba_encaje_base"):
        assert n in parts
        assert all(_closed(s) for s in parts[n].mesh.shells), n
    for n in ("prueba_union", "prueba_union_final"):
        assert _unsupported(parts[n].mesh) == [], n
        (lo, hi) = parts[n].mesh.bounds()
        assert hi[2] - lo[2] < 100
    stl.export_modules(tmp_path, o)
    assert (tmp_path / "recortes" / "prueba_union.stl").exists()
