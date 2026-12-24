"""Estilo de cada drop y cambios de sonido dentro de él (rkbx_lights/drops.py)."""
from __future__ import annotations

import math

import pytest

pytest.importorskip("rkbx_lights")

from rkbx_lights.analysis import Phrase, analysis_from_dict, analysis_to_dict, build_analysis  # noqa: E402
from rkbx_lights.drops import drop_parts, drop_style, sound_change  # noqa: E402
from rkbx_lights.show import generate_show  # noqa: E402
from rkbx_practice.library.anlz import BeatGrid  # noqa: E402

COLS = 75                                    # columnas por beat a 120 BPM (150 por segundo)
RIFF = (0.0, 0.75, 1.5, 2.25, 3.5)           # notas de un compás, en beats


def pluck(at, x, length=0.25):
    return max(math.exp(-(x - p) / length) for q in at for p in (q, q - 4) if x >= p)


# nivel de medios y agudos en cada punto del compás (0..4 beats) y nº de compás
SOUNDS = {
    "kick": lambda x, bar: 0.08 + 0.35 * pluck([0, 1, 2, 3], x, 0.12),
    "riff": lambda x, bar: 0.1 + 0.8 * pluck(RIFF, x),
    "offbeat": lambda x, bar: 0.1 + 0.8 * pluck([0.5, 1.5, 2.5, 3.5], x),
    "clap": lambda x, bar: 0.1 + 0.4 * pluck([0, 2], x) + 0.8 * pluck([1, 3], x),
    "melody": lambda x, bar: 0.5 + 0.4 * math.sin((x + 4 * bar) * 0.77) * math.cos((x + 4 * bar) * 0.31),
}


def track(parts, volume=1.0):
    """16 compases sin bombo y luego `parts` = [(sonido, compases)] con bombo en cada beat."""
    low, top = [], []
    bars = [None] * 16 + [name for name, n in parts for _ in range(n)]
    for bar, name in enumerate(bars):
        for c in range(4 * COLS):
            x = c / COLS
            low.append(0.0 if name is None else volume * math.exp(-(x % 1) * COLS / 18))
            top.append(volume * (0.3 if name is None else SOUNDS[name](x, bar)))
    phrases, at = [Phrase(1, "Down")], 65
    for _name, n in parts:
        phrases.append(Phrase(at, "Chorus"))
        at += 4 * n
    return build_analysis(BeatGrid.uniform(120.0, n_beats=4 * len(bars)), phrases,
                          {"low": low, "mid": top, "high": [0.6 * v for v in top]}, "PWV7")


def shown(a, **kw):
    return {e.beat: e for e in generate_show("1", "", a, kw.pop("rules", {}), **kw).events if e.beat >= 65}


@pytest.mark.parametrize("style", list(SOUNDS))
def test_each_style_is_recognised_at_any_volume(style):
    for volume in (1.0, 0.4):
        a = track([(style, 16)], volume)
        assert [s.role for s in a.sections][-1] == "drop"
        assert drop_style(a, 65, 129) == style


@pytest.mark.parametrize("style, fx", [("kick", "pulse"), ("riff", "kicks"), ("offbeat", "kicks"),
                                       ("clap", "alternate"), ("melody", "melody")])
def test_each_style_has_its_effect(style, fx):
    ev = shown(track([(style, 16)]))[65]
    assert ev.fx == fx and ev.params["color"].startswith("$") and ev.params["punch"] > 0
    assert "color2" not in ev.params or ev.params["color2"] != ev.params["color"]


def test_the_light_plays_the_notes_of_the_riff():
    lv = [int(c, 16) for c in shown(track([("riff", 16)]))[65].params["levels"][:16]]
    notes = {round(4 * p) for p in RIFF}
    assert all(lv[i] >= 9 for i in notes)
    assert all(lv[i] == 0 for i in range(16) if i not in notes and i % 4)      # solo queda el bombo
    off = [int(c, 16) for c in shown(track([("offbeat", 16)]))[65].params["levels"][:16]]
    assert all(off[4 * b + 2] > off[4 * b] > 0 and off[4 * b + 1] == off[4 * b + 3] == 0 for b in range(4))


def test_light_changes_when_the_sound_changes():
    """Sin esperar a los 32 compases y aunque Rekordbox no ponga una frase ahí."""
    a = track([("kick", 16), ("riff", 16)])
    assert [(p.start, p.style) for p in drop_parts(a)] == [(65, "kick"), (129, "riff")]
    ev = shown(a)
    assert ev[65].fx == "pulse" and ev[129].fx == "kicks"
    one = track([("kick", 16), ("offbeat", 16)])
    one.sections = [s for s in one.sections if s.start < 129]
    one.sections[-1].end = 193                                                # una sola frase larga
    assert [p.start for p in drop_parts(one)] == [65, 129]


def test_same_sound_keeps_the_effect():
    a = track([("riff", 8), ("riff", 8), ("riff", 8)])
    assert [p.start for p in drop_parts(a)] == [65]
    assert {e.fx for e in shown(a).values()} == {"kicks"}
    # pasados `chorus_min_beats`, se renueva con los colores al revés
    ev = shown(a, chorus_min_beats=32)
    assert ev[65].fx == ev[97].fx == "kicks" and ev[97].params["color"] == ev[65].params["color2"]


def test_a_short_change_waits_eight_bars():
    a = track([("kick", 4), ("riff", 16)])
    assert drop_parts(a)[0].start == 65 and drop_parts(a)[1].start >= 65 + 32


def test_a_sound_that_returns_is_recognised():
    parts = drop_parts(track([("kick", 8), ("riff", 8), ("kick", 8)]))
    assert [p.style for p in parts] == ["kick", "riff", "kick"]
    assert parts[0].sound == parts[2].sound != parts[1].sound and parts[2].repeat == 1


def test_two_sounds_of_the_same_style_do_not_look_the_same():
    a = track([("kick", 16), ("offbeat", 16)])
    rules = {"style_offbeat": {"fx": "pulse", "params": {"bpm": "live"}},
             "drop_medium": {"fx": "pulse", "params": {"color": "$primary"}}}
    ev = shown(a, rules=rules)
    assert (ev[65].fx, ev[65].params) != (ev[129].fx, ev[129].params)


def test_another_sound_of_the_same_style_gets_the_next_variant(monkeypatch):
    monkeypatch.setitem(SOUNDS, "riff2", lambda x, bar: 0.1 + 0.8 * pluck((0.5, 1.25, 1.75, 3.0), x))
    a = track([("riff", 16), ("riff2", 16), ("riff", 16)])
    assert [(p.style, p.sound) for p in drop_parts(a)] == [("riff", 0), ("riff", 1), ("riff", 0)]
    rules = {"style_riff": [{"fx": "kicks", "params": {"bpm": "live", "levels": "track"}},
                            {"fx": "pulse", "params": {"bpm": "live", "strips_pct": 70}}]}
    ev = shown(a, rules=rules)
    assert [ev[b].fx for b in (65, 129, 193)] == ["kicks", "pulse", "kicks"]
    assert ev[129].params["strips_pct"] == 70


def test_a_style_can_be_turned_off():
    a = track([("riff", 16)])
    assert shown(a, rules={"style_riff": {"fx": None}})[65].fx in {"pulse", "alternate", "wave"}
    assert not {e.fx for e in shown(a, mode="ambiente").values()} & {"kicks", "melody"}


def test_without_the_inside_of_the_beat_nothing_changes():
    a = track([("riff", 16)])
    a.melody_steps = []
    assert drop_style(a, 65, 129) == "" and drop_parts(a) == [] and sound_change(None, None) == 0.0
    assert shown(a)[65].fx in {"pulse", "alternate", "wave"}


def test_recorded_sessions_get_the_same_styles():
    a = track([("kick", 16), ("riff", 16)])
    b = analysis_from_dict(analysis_to_dict(a))
    assert drop_parts(a) == drop_parts(b)
