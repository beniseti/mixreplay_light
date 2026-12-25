"""Efectos que se pierden por la Wi-Fi: el `sync` de cada compás repite el que tiene que estar puesto (pedido del
usuario, 25 diciembre 2026). La parte de la placa se prueba en esp32/test_host/test_core.cpp."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

pytest.importorskip("rkbx_lights")

from rkbx_lights.commands import LightCommand  # noqa: E402
from rkbx_lights.config import LightsConfig  # noqa: E402
from rkbx_lights.engine import KEEP_S, HeldEffects, LightsEngine  # noqa: E402
from rkbx_lights.show import LightEvent, LightShow  # noqa: E402
from rkbx_practice.config import DetectionConfig, MixerConfig  # noqa: E402
from rkbx_practice.library.anlz import BeatGrid  # noqa: E402
from rkbx_practice.state import DeckState, LiveSnapshot, MixerState  # noqa: E402

WEB = Path(__file__).resolve().parents[2] / "src" / "rkbx_lights" / "web"
GRID = BeatGrid(times=[i * 0.5 for i in range(200)], beat_numbers=[i % 4 + 1 for i in range(200)])


def engine(events, **kw):
    sent = []
    show = LightShow("A", events=events)
    eng = LightsEngine(LightsConfig(enabled=True), MixerConfig(), DetectionConfig(),
                       shows=lambda tid: show if tid == "A" else None, grids=lambda p: GRID,
                       send=sent.append, track_bpm=lambda tid: 120.0, **kw)
    return eng, sent


def play(eng, t0, t1, pos0, bpm=120.0, playing=True, fader=1.0):
    n = round((t1 - t0) / 0.02)
    for i in range(n + 1):
        t = round(t0 + i * 0.02, 6)
        pos = pos0 + (t - t0) * bpm / 120.0 if playing else pos0
        eng.update(LiveSnapshot(t=t, wall=t, decks=[DeckState(deck=1, track_id="A", bpm=bpm, position_s=pos, fader=fader,
                                                      playing=playing)], mixer=MixerState()))


SHOW = [LightEvent(1, "Up", "structure", "wave", {"bpm": "live", "color": "azul"}),
        LightEvent(29, "pre", "structure", "strobe", {"dur_ms": 1500}),
        LightEvent(32, "off", "structure", "off"),
        LightEvent(33, "Drop", "structure", "pulse", {"bpm": "live", "color": "rojo", "punch": 2})]


def test_each_bar_repeats_the_effect_that_must_be_on():
    eng, sent = engine(SHOW)
    play(eng, 0.0, 19.0, 0.0)
    order = [(c.fx, c.params.get("set"), c.params.get("phase")) for c in sent]
    drop = order.index(("pulse", None, 0.0))
    assert order[drop - 1] == ("off", None, None)
    # En el mismo instante y en cada compás, con su número; el arranque fuerte, solo al empezar
    assert order[drop + 1:drop + 3] == [("sync", "pulse", 0.0), ("sync", "pulse", 4.0)]
    assert sent[drop].n and [c.n for c in sent[drop + 1:drop + 3]] == [sent[drop].n] * 2
    assert sent[drop + 1].params["punch"] == 2 and "punch" not in sent[drop + 2].params
    assert sent[drop + 2].params["color"] == sent[drop].params["color"]
    # Con el strobe puesto no se repite el fondo anterior (lo apagó)
    strobe = order.index(("strobe", None, None))
    assert order[strobe + 1] == ("sync", None, 0.0) and sent[strobe].n > sent[0].n
    data = json.loads(sent[drop + 2].to_json())
    assert data["fx"] == "sync" and data["set"] == "pulse" and data["n"] == sent[drop].n


def test_repeats_keep_the_count_when_the_pitch_moves():
    eng, sent = engine(SHOW[:1])
    play(eng, 0.0, 4.1, 0.0)
    play(eng, 4.12, 9.0, 4.12, bpm=126.0)
    syncs = [c.params for c in sent if c.fx == "sync"]
    assert [p["phase"] for p in syncs] == [4.0, 8.0, 12.0, 16.0]
    assert syncs[1]["bpm"] == 120.0 and syncs[-1]["bpm"] == 126.0


def test_the_rest_effect_is_repeated_too():
    """Sin compases (nada suena) se repite cada pocos segundos."""
    eng, sent = engine(SHOW)
    play(eng, 0.0, 3 * KEEP_S + 1, 0.0, fader=0.0)
    assert sent[0].fx != "sync" and [c.fx for c in sent[1:]] == ["sync"] * 3
    assert {c.params["set"] for c in sent[1:]} == {sent[0].fx} and {c.n for c in sent} == {sent[0].n}


def test_nothing_is_repeated_with_the_lights_off_or_the_metronome():
    eng, sent = engine(SHOW)
    play(eng, 0.0, 1.0, 0.0, fader=0.0)
    eng.enabled = False
    sent.clear()
    play(eng, 1.02, 10.0, 0.0, fader=0.0)
    assert sent == []
    eng.enabled = eng.metronome = True
    play(eng, 10.02, 20.0, 0.0)
    assert not [c for c in sent if c.fx == "sync"]


def test_layers_in_other_zones_are_repeated_one_by_one():
    held = HeldEffects()
    a = held.number(LightCommand("wave", {"bpm": 120}), 0.0)
    held.number(LightCommand("pulse", {"zones": "odd", "bpm": 120}), 1.0)
    c = held.number(LightCommand("twinkle", {"zones": "odd", "bpm": 120}), 1.5)
    assert held.number(LightCommand("flash", {"dur_ms": 80}), 1.7).n == 0          # encima del fondo: sin número
    out = held.syncs(2.0, 120)
    assert [(s.params["set"], s.params["phase"], s.n) for s in out] == [("wave", 4.0, a.n), ("twinkle", 1.0, c.n)]
    held.number(LightCommand("build", {"dur_ms": 4000}), 2.5)                      # ocupa todas las luces
    assert [s.params for s in held.syncs(3.0, 120)] == [{"bpm": 120.0, "phase": 0.0}]


@pytest.mark.skipif(shutil.which("node") is None, reason="sin Node.js")
def test_a_lost_drop_comes_back_on_the_next_bar():
    """Se pierde la orden del drop; un compás después, la placa va igual que las demás."""
    eng, sent = engine([LightEvent(1, "off", "structure", "off"),
                        LightEvent(9, "Drop", "structure", "wave", {"bpm": "live", "color": "rojo", "beats": 8})])
    timed = []
    eng.send = lambda c: timed.append((round(eng._now * 1000), json.loads(c.to_json())))
    play(eng, 0.0, 12.0, 0.0)
    drop = next(t for t, c in timed if c["fx"] == "wave")
    js = f"""import {{ LightFx }} from {json.dumps((WEB / "fx.js").as_uri())};
const cmds = {json.dumps(timed)}, drop = {drop};
const make = () => {{ const f = new LightFx(); f.setLayout([{{ leds: 20, segments: 2 }}], 1); return f; }};
const good = make(), lost = make();
const see = (f, t) => {{ const s = []; f.forEachLed(t, (a, i, z, c) => s.push(...c.map((v) => Math.round(v)))); return s; }};
const out = {{ before: 0, after: 0 }};
let next = 0;
for (let t = 0; t <= 12000; t += 10) {{
  for (; next < cmds.length && cmds[next][0] <= t; next++) {{
    const [at, c] = cmds[next];
    good.apply(c, at);
    if (at < drop || at > drop + 100) lost.apply(c, at);     // ni el drop ni su primera repetición
  }}
  const d = Math.max(...see(good, t).map((v, i) => Math.abs(v - see(lost, t)[i])));
  if (t > drop + 200 && t < drop + 1990) out.before = Math.max(out.before, d);
  if (t > drop + 2400) out.after = Math.max(out.after, d);
}}
console.log(JSON.stringify([out.before, out.after, good.recovered, lost.recovered]));"""
    r = subprocess.run(["node", "--input-type=module", "-e", js], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    before, after, good, lost = json.loads(r.stdout)
    assert before > 100 and after <= 2 and (good, lost) == (0, 1)
