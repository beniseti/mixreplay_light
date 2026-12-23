"""Efectos que siguen el tema (pedidos por el usuario, 23 dic 2026): melodía, golpes de un ritmo roto y redoble."""

import json
import math
import shutil
import subprocess
from pathlib import Path

import pytest

pytest.importorskip("rkbx_lights")

from rkbx_lights.analysis import Phrase, analysis_from_dict, analysis_to_dict, build_analysis  # noqa: E402
from rkbx_lights.engine import LightsEngine  # noqa: E402
from rkbx_lights.patterns import CHUNK_BEATS, _soften  # noqa: E402
from rkbx_lights.show import LightEvent, LightShow, fill_levels, generate_show  # noqa: E402
from rkbx_practice.library.anlz import BeatGrid  # noqa: E402

COLS = 75                                    # columnas por beat a 120 BPM (150 por segundo)
WEB = Path(__file__).resolve().parents[1] / "src" / "rkbx_lights" / "web"


def track(n_beats, kicks, *, mid=lambda b: 0.3, strokes=lambda b: 0, phrases=()):
    """`kicks(beat)`: en qué puntos del beat (0..1) hay bombo; `mid`: nivel de la melodía (beat con fracción);
    `strokes(beat)`: golpes de caja en ese beat."""
    low, mids, high = [], [], []
    for b in range(1, n_beats + 1):
        for c in range(COLS):
            x = c / COLS
            k = max((math.exp(-(x - p) * COLS / 12) for p in kicks(b) if x >= p), default=0.0)
            n = strokes(b)
            s = math.exp(-((x * n) % 1) / n * COLS / 4) if n else 0.0
            low.append(k)
            mids.append(max(mid(b + x), s))
            high.append(max(0.3 * mid(b + x), s))
    return build_analysis(BeatGrid.uniform(120.0, n_beats=n_beats), [Phrase(b, x) for b, x in phrases],
                          {"low": low, "mid": mids, "high": high}, "PWV7")


def events(a, **kw):
    return generate_show("1", "", a, {}, **kw).events


def test_breakdown_brightness_follows_the_melody():
    wave = lambda b: 0.1 + 0.8 * (0.5 - 0.5 * math.cos(2 * math.pi * (b - 1) / 16)) if 65 <= b < 129 else 0.4  # noqa: E731
    a = track(192, lambda b: [] if 65 <= b < 129 else [0], mid=wave,
              phrases=[(1, "Chorus"), (65, "Down"), (129, "Chorus")])
    ev = next(e for e in events(a) if e.fx == "melody")
    lv = [int(c, 16) for c in ev.params["levels"]]
    assert ev.beat == 65 and len(lv) >= 4 * 32
    assert max(lv[:4]) <= 3 and min(lv[31:35]) >= 13 and max(lv[62:66]) <= 3       # una ola cada 16 beats
    assert "$" not in ev.params["levels"] and ev.params["color"].startswith("$")


def test_flat_breakdowns_keep_their_effects():
    a = track(192, lambda b: [] if 65 <= b < 129 else [0], phrases=[(1, "Chorus"), (65, "Down"), (129, "Chorus")])
    assert not {e.fx for e in events(a)} & {"melody", "kicks", "roll"}


def test_broken_rhythms_light_up_on_the_real_hits():
    broken = {1: [0], 2: [0.5], 3: [0.75], 0: [0.5]}                # en el beat solo el primero del compás
    a = track(192, lambda b: broken[b % 4] if 65 <= b < 129 else [0], phrases=[(1, "Chorus"), (65, "Up"), (129, "Chorus")])
    assert len(a.broken) == 1 and abs(a.broken[0][0] - 65) <= 4 and abs(a.broken[0][1] - 129) <= 4
    ev = [e for e in events(a) if e.fx == "kicks"]
    assert ev and all(a.broken[0][0] <= e.beat < a.broken[0][1] for e in ev)
    e = max(ev, key=lambda e: len(e.params["levels"]))
    bars = [e.params["levels"][i:i + 16] for i in range(0, len(e.params["levels"]) - 15, 16)]
    where = {tuple(i for i, c in enumerate(b) if c != "0") for b in bars[1:]}
    shift = 4 * ((e.beat - 1) % 4)
    assert where == {tuple(sorted((p - shift) % 16 for p in (0, 6, 11, 14)))}
    assert not [e for e in events(a, mode="ambiente") if e.fx in ("kicks", "roll")]    # tranquilo: no


def test_rolls_replace_the_strobe_with_the_real_strokes():
    def strokes(b):
        return 0 if not 113 <= b < 129 else 1 if b < 117 else 2 if b < 121 else 4
    a = track(192, lambda b: [] if 97 <= b < 129 else [0], strokes=strokes, mid=lambda b: 0.1,
              phrases=[(1, "Chorus"), (97, "Up"), (129, "Chorus")])
    a.sections[-1].tier = "hard"
    assert len(a.rolls) == 1 and a.rolls[0].rates == "1111222244444444"
    ev = {e.beat: e for e in events(a) if e.beat < 129}
    roll = next(e for e in ev.values() if e.fx == "roll")
    assert roll.params["levels"].startswith(a.rolls[0].rates[:4]) and "4" in roll.params["levels"]
    assert not [e for e in ev.values() if e.beat >= roll.beat and e.fx in ("strobe", "follow", "build")]
    assert ev[128].fx == "off"                                      # el apagón antes del drop se queda
    assert _soften("22488888888") == "22444448888"                  # muy rápido, solo el último compás


def test_patterns_are_split_so_each_command_fits_and_survive_saving():
    a = track(256, lambda b: [0], mid=lambda b: 0.5 + 0.4 * math.sin(b))
    ev = fill_levels([LightEvent(1, "x", "phrase", "melody", {"levels": "track", "punch": 1})], a)
    assert [e.beat for e in ev] == [1 + CHUNK_BEATS * k for k in range(4)]
    assert all(len(e.params["levels"]) == 4 * CHUNK_BEATS and len(json.dumps(e.params)) < 1000 for e in ev)
    assert "punch" in ev[0].params and "punch" not in ev[1].params
    mine = LightEvent(5, "", "manual", "kicks", {"levels": "f000"})
    assert fill_levels([mine], a) == [mine]                         # lo puesto a mano no se toca
    b = analysis_from_dict(analysis_to_dict(a))
    assert (b.melody_steps, b.low_hits, b.stroke_steps, b.rolls, b.broken) == \
        (a.melody_steps, a.low_hits, a.stroke_steps, a.rolls, a.broken)


def test_joining_halfway_tells_how_far_the_pattern_is():
    grid = BeatGrid.uniform(120.0, n_beats=200)
    e = LightsEngine.__new__(LightsEngine)
    e._grid = grid
    e.track_palette = lambda _id: None
    cmd = e._make("melody", {"bpm": "live", "levels": "f0"}, 120.0, grid.times[40] + 0.25, since=33)
    assert cmd.params["phase"] == pytest.approx(8.5, abs=0.01)
    assert e._make("pulse", {"bpm": "live"}, 120.0, grid.times[40] + 0.25, since=33).params["phase"] < 1


@pytest.mark.skipif(shutil.which("node") is None, reason="sin Node.js")
def test_web_plays_the_patterns_like_the_board():
    """Mismos números que esp32/test_host/test_core.cpp."""
    js = f"""import {{ melodyLevel, kickLevel, rollStroke, LightFx }} from {json.dumps((WEB / "fx.js").as_uri())};
const d = (s) => [...s].map((c) => parseInt(c, 16)), m = d("00ff0000"), k = d("f0000080"), r = d("024");
const fx = new LightFx(); fx.setLayout([{{ leds: 20, segments: 2 }}], 1);
const lum = (t) => {{ let s = 0; fx.forEachLed(t, (a, i, z, c) => {{ s += c[0] + c[1] + c[2]; }}); return s; }};
fx.apply({{ fx: "roll", bpm: 120, dur_ms: 2000, levels: "1248" }}, 1000);
console.log(JSON.stringify([melodyLevel(m, .5), melodyLevel(m, .75), melodyLevel(m, 1.5), melodyLevel(m, 2.75),
  kickLevel(k, 0), kickLevel(k, .4), kickLevel(k, 1.2), kickLevel(k, 1.5), rollStroke(r, .5, 3), rollStroke(r, 1.5, 3),
  rollStroke(r, 2.125, 3), lum(1010) > 0, lum(3500)]));"""
    out = subprocess.run(["node", "--input-type=module", "-e", js], capture_output=True, text=True, check=True).stdout
    got = json.loads(out)
    assert got[:4] == pytest.approx([0.5, 1, 0, 1], abs=1e-3)
    assert got[4] == [1, False] and got[5][0] == pytest.approx(0.25, abs=1e-3) and got[6][0] == 0
    assert got[7] == [pytest.approx(8 / 15, abs=1e-3), True]
    assert got[8][0] == 0 and got[9] == [1, 17] and got[10] == [pytest.approx(0.35355, abs=1e-3), 32]
    assert got[11] is True and got[12] == 0


def test_a_scene_in_the_middle_does_not_move_the_pattern():
    show = LightShow("1", "", [LightEvent(1, "", "phrase", "melody", {"levels": "0f"})])
    show.scenes = [LightShow.from_dict({"track_id": "1", "title": "", "scenes": [{"id": "s", "name": "s", "length_beats": 4, "layers": [
        {"zones": "all", "steps": [{"at": 0, "fx": "pulse", "params": {}}]}]}], "events": []}).scenes[0]]
    from rkbx_lights.show import SceneClip
    show.clips = [SceneClip("s", 9, 17)]
    back = [e for e in show.timeline() if e.beat == 17][0]
    assert back.fx == "melody" and back.params["phase"] == 16
