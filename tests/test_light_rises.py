"""Subidas antes de un drop: `rise` (decisión del usuario, 24 dic 2026: «B y C»)."""
from __future__ import annotations

import json
import math
import shutil
import subprocess
from pathlib import Path

import pytest

pytest.importorskip("rkbx_lights")

from rkbx_lights.analysis import Phrase, build_analysis  # noqa: E402
from rkbx_lights.show import LightEvent, fill_levels, generate_show  # noqa: E402
from rkbx_practice.library.anlz import BeatGrid  # noqa: E402

COLS = 75                                    # columnas por beat a 120 BPM (150 por segundo)
WEB = Path(__file__).resolve().parents[1] / "src" / "rkbx_lights" / "web"


def track(ups, *, mid=lambda b: 0.4, hits=lambda b: False, extra=0):
    """64 beats con bombo, una subida por cada largo de `ups` (sin bombo) y 64 beats de drop."""
    n_up = sum(ups)
    n = 128 + n_up + extra
    low, mids, high = [], [], []
    for b in range(1, n + 1):
        up = 65 <= b < 65 + n_up
        for c in range(COLS):
            fall = math.exp(-c / 10)
            low.append(0.0 if up else math.exp(-c / 12))
            v = mid(b) if up else 0.5
            mids.append(max(v, 1.0 * fall) if up and hits(b) else v)
            high.append(0.6 * v)
    phrases, at = [Phrase(1, "Chorus")], 65
    for k in ups:
        phrases.append(Phrase(at, "Up"))
        at += k
    a = build_analysis(BeatGrid.uniform(120.0, n_beats=n), phrases + [Phrase(at, "Chorus")],
                       {"low": low, "mid": mids, "high": high}, "PWV7")
    a.sections[-1].tier = "hard"
    return a


def rises(a, **kw):
    return [e for e in generate_show("1", "", a, {}, **kw).events if e.fx == "rise"]


def levels(e):
    return [int(c, 16) for c in e.params["levels"]]


def test_up_up_chorus_never_starts_again():
    a, b = rises(track([32, 32]))
    assert (a.beat, b.beat) == (65, 97)
    assert a.params["start_pct"] == 0 and a.params["end_pct"] == b.params["start_pct"] > 40 and b.params["end_pct"] == 100
    assert "color2" not in a.params and b.params["color2"] == "blanco" and a.params["color"] == b.params["color"]
    assert len(levels(a)) == 4 * 32 and len(levels(b)) == b.params["dur_ms"] / 500 * 4     # hasta el pre-drop


def test_a_single_up_goes_from_start_to_end():
    e, = rises(track([32]))
    assert e.beat == 65 and "start_pct" not in e.params and e.params["color2"] == "blanco"


def test_the_song_pushes_the_light():
    e, = rises(track([32], mid=lambda b: 0.1 + 0.02 * (b - 65), hits=lambda b: b % 2 == 1))
    lv = levels(e)
    assert sum(lv[-15::4]) > 1.7 * sum(lv[1:16:4])                            # suena cada vez más
    assert all(lv[8 * k] > lv[8 * k + 4] for k in range(len(lv) // 8))        # y cada golpe empuja


def test_long_rises_are_split_without_going_back():
    parts = rises(track([160]))
    assert len(parts) == 3 and all(len(e.params["levels"]) <= 256 for e in parts)
    assert parts[0].params["start_pct"] == 0 and parts[-1].params["end_pct"] == 100
    for a, b in zip(parts, parts[1:]):
        assert a.params["end_pct"] == b.params["start_pct"] and "color2" not in a.params
        assert b.beat == a.beat + len(a.params["levels"]) // 4
    assert parts[-1].params["color2"] == "blanco"
    assert all(len(json.dumps(e.params)) < 1000 for e in parts)               # cada uno cabe en su paquete


def test_after_a_very_quiet_bit_the_rise_goes_on():
    a = track([64], mid=lambda b: 0.02 if 81 <= b < 86 else 0.4)
    ev = {e.beat: e for e in generate_show("1", "", a, {}).events}
    assert ev[65].fx == ev[86].fx == "rise" and ev[81].fx == "color"
    assert ev[65].params["start_pct"] == 0 and ev[86].params["start_pct"] == 35 and ev[86].params["end_pct"] == 100


def test_calm_style_and_own_rules_keep_the_old_builds():
    assert not rises(track([32, 32]), mode="ambiente")
    rules = {"buildup": {"fx": "build", "params": {"dur_ms": "until_next"}},
             "prebuild": {"fx": "prebuild", "params": {"dur_ms": "until_next"}}}
    ev = [e for e in generate_show("1", "", track([32, 32]), rules).events if e.beat in (65, 97)]
    assert [e.fx for e in ev] == ["prebuild", "build"] and "start_pct" not in ev[1].params


def test_a_rise_added_by_hand_gets_its_pattern():
    a = track([32])
    e, = fill_levels([LightEvent(65, "", "manual", "rise", {"dur_ms": 8000})], a)
    assert len(e.params["levels"]) == 4 * 16 and "start_pct" not in e.params
    mine = LightEvent(65, "", "manual", "rise", {"levels": "f000"})
    assert fill_levels([mine], a) == [mine]


@pytest.mark.skipif(shutil.which("node") is None, reason="sin Node.js")
def test_web_draws_the_rise_like_the_board():
    """Mismos números que esp32/test_host/test_core.cpp."""
    js = f"""import {{ riseLevel, riseLight, LightFx }} from {json.dumps((WEB / "fx.js").as_uri())};
const f = [15, 0, 0, 0], z = [0, 0, 0, 0], o = [15, 15, 15, 15];
const fx = new LightFx(); fx.setLayout([{{ leds: 20, segments: 2 }}], 1);
fx.apply({{ fx: "rise", bpm: 120, dur_ms: 9999, color: "rojo", color2: "blanco", levels: "f000f000f000f000" }}, 50000);
const at = (t) => {{ const r = []; fx.forEachLed(t, (a, i, n, c) => r.push(c[0] + c[1] + c[2])); return [r[0], r[10], r[19]]; }};
console.log(JSON.stringify([riseLevel(f, 0), riseLevel(f, .125), riseLevel(f, .5), riseLight(z, 4.5, 10, 0, 1, .2, .3),
  riseLight(z, 4.5, 10, 0, 1, .2, .7), riseLight(z, 4.5, 10, 0, 1, .2, .45), riseLight(o, 4.5, 10, 0, 1, .2, .7),
  riseLight(o, 9.9, 10, 0, .5, .2, 1), at(50300), at(51760), at(52100)]));"""
    out = subprocess.run(["node", "--input-type=module", "-e", js], capture_output=True, text=True, check=True).stdout
    g = json.loads(out)
    assert g[:3] == pytest.approx([1, 0.5, 0], abs=1e-3)
    assert g[3] == pytest.approx([0.2465, 0], abs=1e-3) and g[4][0] == 0
    assert g[5] == pytest.approx([0.2465, 0.15], abs=1e-3) and g[6][0] > 0.7 and g[7][0] == 0
    assert g[8][0] > 0 and g[8][2] > 0 and g[8][1] == 0 and g[9][1] > 180 and g[10] == [0, 0, 0]
