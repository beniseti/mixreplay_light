"""Análisis de los temas para las luces: bombo de verdad, secciones, huecos, brillo y bombos sueltos."""

import math
from types import SimpleNamespace

import pytest

pytest.importorskip("rkbx_lights")

from rkbx_lights.analysis import (Phrase, _pwv7_bands, analysis_from_dict, analysis_to_dict,  # noqa: E402
                                  build_analysis, fill_runs)
from rkbx_lights.palette import apply_palette, scale_color  # noqa: E402
from rkbx_lights.show import generate_show  # noqa: E402
from rkbx_practice.library.anlz import BeatGrid  # noqa: E402

COLS = 75                                    # columnas por beat a 120 BPM (150 por segundo)


def track(n_beats, kick, *, low=0.0, mid=0.5, high=0.5, phrases=()):
    """Tema sintético: `kick(beat)` = fuerza del bombo; `low`, `mid` y `high`, nivel o función del beat."""
    f = [v if callable(v) else (lambda _b, v=v: v) for v in (low, mid, high)]
    cols = {"low": [], "mid": [], "high": []}
    for b in range(1, n_beats + 1):
        k, lo, mi, hi = kick(b), *(g(b) for g in f)
        for c in range(COLS):
            cols["low"].append(max(lo, k * math.exp(-c / 18)))
            cols["mid"].append(mi)
            cols["high"].append(hi)
    return build_analysis(BeatGrid.uniform(120.0, n_beats=n_beats), [Phrase(b, x) for b, x in phrases], cols, "PWV7")


def events(a, **kw):
    return {e.beat: e for e in generate_show("1", "", a, {}, **kw).events}


def test_pwv7_bytes_are_low_mid_high():
    tag = SimpleNamespace(content=SimpleNamespace(entries=bytes([255, 0, 51] * 4)))
    bands = _pwv7_bands(tag)
    assert bands["low"][0] == 1.0 and bands["mid"][0] == 0.0 and bands["high"][0] == pytest.approx(0.2)


def test_kick_is_not_a_long_bass_nor_the_tail_of_the_last_one():
    a = track(64, lambda b: 0.0 if 33 <= b <= 48 else 1.0, low=lambda b: 0.4)
    assert a.kick[:32] == [True] * 32 and a.kick[32:48] == [False] * 16 and all(a.kick[48:])
    assert fill_runs([True, False] * 8 + [True] * 4) == [True] * 20           # medio tiempo = ritmo seguido
    assert fill_runs([False] * 8 + [True] * 2 + [False] * 8) == [False] * 18  # dos golpes sueltos, no


def test_an_up_with_the_kick_playing_is_not_a_buildup():
    a = track(128, lambda b: 1.0, phrases=[(1, "Up"), (65, "Chorus")])
    assert {s.role for s in a.sections} <= {"groove", "peak"}
    assert not {e.fx for e in events(a).values()} & {"build", "prebuild", "strobe", "off"}


def test_sections_are_cut_where_the_kick_leaves_and_returns():
    """Las frases de Rekordbox van 4 beats tarde: mandan los cortes del bombo."""
    a = track(192, lambda b: 0.0 if 65 <= b <= 128 else 1.0,
              phrases=[(1, "Chorus"), (69, "Down"), (101, "Up"), (133, "Chorus")])
    roles = [(s.start, s.role) for s in a.sections]
    assert (65, "breakdown") in roles and (129, "drop") in roles
    assert next(r for b, r in reversed(roles) if b < 129) == "buildup"


@pytest.mark.parametrize("mid, high, kind", [(0.05, 0.05, "quiet"), (0.5, 0.5, "fill")])
def test_short_gaps_depend_on_what_keeps_playing(mid, high, kind):
    def gap(b):
        return 61 <= b <= 64
    a = track(128, lambda b: 0.0 if gap(b) else 1.0, mid=lambda b: mid if gap(b) else 0.5,
              high=lambda b: high if gap(b) else 0.5, phrases=[(1, "Chorus")])
    assert [(m.dip_start, m.returns, m.kind) for m in a.minidrops] == [(61, 65, kind)]
    ev = events(a)
    if kind == "quiet":
        assert ev[61].fx == "off"
    else:
        assert ev[61].fx == "build" and ev[64].fx == "off"
    assert "Minidrop" in ev[65].label and ev[65].fx not in (None, "off")


def test_two_beat_gap_only_if_the_low_end_really_goes():
    real = track(128, lambda b: 0.0 if b in (63, 64) else 1.0, phrases=[(1, "Chorus")])
    weak = track(128, lambda b: 0.6 if b in (63, 64) else 1.0, phrases=[(1, "Chorus")])
    assert [(m.dip_start, m.returns) for m in real.minidrops] == [(63, 65)] and weak.minidrops == []


def test_lone_kicks_before_the_rhythm_returns_are_hits():
    """Como en «Wack This MF»: el ritmo se corta y quedan golpes en el 1 de cada compás."""
    a = track(160, lambda b: 1.0 if not 81 <= b <= 96 or b in (85, 89, 93) else 0.0, phrases=[(1, "Chorus")])
    assert [h.beat for h in a.hits if h.kind == "kick"] == [85, 89, 93]
    ev = events(a)
    assert all(ev[b].fx == "flash" for b in (85, 89, 93))
    steady = track(160, lambda b: 1.0, phrases=[(1, "Chorus")])
    assert steady.hits == []


def test_quiet_parts_are_dimmer_and_loud_ones_are_not():
    a = track(192, lambda b: 0.0 if 65 <= b <= 128 else 1.0, mid=lambda b: 0.15 if 65 <= b <= 128 else 0.6,
              high=lambda b: 0.15 if 65 <= b <= 128 else 0.6, phrases=[(1, "Chorus"), (65, "Down"), (129, "Chorus")])
    pal = {"primary": "#ff0000", "secondary": "#00ff00", "accent": "#0000ff"}
    ev = {e.beat: e for e in generate_show("1", "", a, {}, pal).events}
    def top(e):
        return max(int(e.params["color"][i:i + 2], 16) for i in (1, 3, 5))
    assert top(ev[65]) < 160 and top(ev[1]) == 255 and top(ev[129]) == 255


def test_chorus_strength_follows_what_you_hear():
    level = {1: 0.40, 33: 0.60, 65: 0.80}
    def lv(b):
        return level[max(k for k in level if k <= b)]
    a = track(96, lambda b: 1.0, mid=lv, high=lv, phrases=[(1, "Chorus"), (33, "Chorus"), (65, "Chorus")])
    assert [s.tier for s in a.sections] == ["soft", "medium", "hard"]


def test_colours_can_carry_their_brightness():
    assert scale_color("#ff8000", 0.5) == "#804000"
    assert apply_palette({"color": "$primary@50"}, {"primary": "#ff8000"})["color"] == "#804000"


def test_saved_sessions_with_the_old_band_order_are_fixed():
    a = track(64, lambda b: 1.0, low=0.2, mid=0.5, high=0.1, phrases=[(1, "Chorus")])
    d = analysis_to_dict(a)
    assert d["v"] == 2 and analysis_from_dict(d).kick == a.kick
    old = {k: v for k, v in d.items() if k not in ("v", "kick", "attacks")}
    b = d["bands"]
    old["bands"] = {"mid": b["low"], "high": b["mid"], "low": b["high"]}       # como se guardaban antes
    assert analysis_from_dict(old).bands == analysis_from_dict(d).bands
