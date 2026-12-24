"""Cómo suena cada drop: su estilo y dónde cambia el sonido (pedido del usuario, 24 diciembre 2026: «analizar
cómo son los drops para ajustarnos más a su estilo»).

Antes, el efecto de un drop salía de su fuerza y, dentro de ella, iba por turno: dos drops parecidos del mismo
tema recibían el mismo efecto tantas veces como dos muy distintos. Aquí se mira el dibujo que hacen los medios
y los agudos dentro del compás (`melody_steps`, 4 niveles por beat):

- `riff`    un dibujo propio que se repite cada compás;
- `clap`    la caja del 2 y el 4 suena más que el bombo del 1 y el 3;
- `offbeat` lo que más suena va entre beat y beat (charles o bajo a contratiempo);
- `melody`  una melodía llena, que no sigue ni el beat ni el compás;
- `kick`    bombo y bajo, casi nada encima;
- `""`      nada de eso destaca: el efecto sale de la fuerza del drop, como siempre.

Todas las medidas son relativas al propio trozo, iguales para todos los temas. Los umbrales se ajustaron con el
audio de 40 temas y se comprobaron con otros 60 (se comporta igual en los dos grupos).
"""
from __future__ import annotations

from dataclasses import dataclass

from .patterns import BROKEN_HIT, STEPS, _hex, _hits, _pct, melody_levels

STYLES = ("kick", "riff", "offbeat", "clap", "melody")
STYLE_NAMES_ES = {"kick": "solo bombo", "riff": "riff", "offbeat": "contratiempo", "clap": "caja en 2 y 4",
                  "melody": "melodía"}
ROLES = ("drop", "peak")

MIN_BEATS = 16          # con menos no se puede decir qué dibujo hace
FREE = 0.50             # el beat y el compás explican menos de esta parte del movimiento: melodía
RIFF = 0.09             # el compás explica al menos esto más que el beat solo: riff
RIFF_CLEAR = 0.20       # tanto, que es un riff aunque la caja destaque
CLAP = 1.20             # nivel del 2 y el 4 frente al 1 y el 3
OFFBEAT = 1.00          # nivel a mitad del beat frente al del beat
BARE = 0.37             # medios y agudos frente a los graves: casi nada encima del bombo
BARE_STEADY = 0.70      # …y siempre igual en cada beat

WINDOW = 16             # beats que se comparan
CHANGE = 0.18           # diferencia de sonido desde la que «entra algo nuevo» (1 de cada 5 trozos de 4 compases)
HOLD = 32               # beats: como poco, lo que dura un efecto dentro de un drop


@dataclass(frozen=True)
class Part:
    """Trozo de un drop (o de los picos que lo siguen) en el que el sonido no cambia."""
    start: int
    end: int            # exclusivo
    style: str
    sound: int          # nº de sonido dentro del tema: dos partes con el mismo suenan parecido
    repeat: int         # cuántas veces ha salido ya ese sonido


# ------------------------------------------------------------------------------------- medidas
def _gaps(analysis) -> set[int]:
    """Beats de los huecos sin bombo: no dicen cómo suena el drop."""
    return {b for m in getattr(analysis, "minidrops", None) or [] for b in range(m.dip_start, m.returns)}


def _explained(x: list[float], period: int) -> float:
    """Parte del movimiento (0..1) que se explica repitiendo siempre los mismos `period` niveles."""
    n = len(x) // period * period
    if n < 2 * period:
        return 0.0
    mean = sum(x[:n]) / n
    total = sum((v - mean) ** 2 for v in x[:n])
    if total <= 0:
        return 0.0
    rest = 0.0
    for k in range(period):
        col = x[k:n:period]
        m = sum(col) / len(col)
        rest += sum((v - m) ** 2 for v in col)
    return 1.0 - rest / total - (period - 1) / n          # lo que se explicaría por azar, fuera


def _bars(analysis, start: int, end: int, skip: set[int]) -> list[list[float]]:
    """Compases enteros del trozo: 16 niveles cada uno."""
    steps, nums = analysis.melody_steps, analysis.grid.beat_numbers
    out, b = [], start
    while b + 3 < end and b + 3 <= len(nums):
        if nums[b - 1] != 1:
            b += 1
            continue
        if not any(q in skip for q in range(b, b + 4)):
            out.append([float(v) for v in steps[STEPS * (b - 1):STEPS * (b + 3)]])
        b += 4
    return out


def _band(analysis, name: str, start: int, end: int, skip: set[int]) -> float:
    v = (analysis.bands or {}).get(name) or []
    x = [v[b - 1] for b in range(start, min(end, len(v) + 1)) if b not in skip]
    return sum(x) / len(x) if x else 0.0


def has_steps(analysis) -> bool:
    return len(getattr(analysis, "melody_steps", None) or []) == STEPS * len(analysis.grid.times) > 0


def drop_style(analysis, start: int, end: int, skip: set[int] | None = None) -> str:
    """Estilo del trozo (`STYLES`) o "" si no destaca por nada."""
    if not has_steps(analysis):
        return ""
    skip = _gaps(analysis) if skip is None else skip
    bars = _bars(analysis, start, end, skip)
    if len(bars) * 4 < MIN_BEATS:
        return ""
    x = [v for bar in bars for v in bar]
    if max(x) - min(x) < 1:
        return ""
    beat = _explained(x, 4)
    riff = _explained(x, 16) - beat
    n = len(bars)
    at = [sum(bar[k] for bar in bars) / n for k in range(16)]
    if beat + max(0.0, riff) < FREE:
        return "melody"
    between = sum(at[2::4])
    clap = (at[4] + at[12]) / (at[0] + at[8] + 1.0) > CLAP and 2 * (at[4] + at[12]) > between
    if riff > RIFF:
        return "clap" if clap and riff < RIFF_CLEAR else "riff"
    if clap:
        return "clap"
    if between / (sum(at[0::4]) + 1.0) > OFFBEAT:
        return "offbeat"
    low = _band(analysis, "low", start, end, skip)
    if beat > BARE_STEADY and low > 0 and sum(at) / 16 / 255.0 / low < BARE:
        return "kick"
    return ""


def _sound(analysis, start: int, end: int, skip: set[int]) -> list[float] | None:
    """Huella de cómo suena un trozo: el compás medio de medios y agudos, y el nivel de esas dos bandas."""
    bars = _bars(analysis, start, end, skip)
    if len(bars) < 2:
        return None
    return [sum(bar[k] for bar in bars) / len(bars) / 200.0 for k in range(16)] + \
        [_band(analysis, b, start, end, skip) for b in ("mid", "high")]


def sound_change(a: list[float] | None, b: list[float] | None) -> float:
    if a is None or b is None:
        return 0.0
    shape = (sum((x - y) ** 2 for x, y in zip(a[:16], b[:16])) / 16) ** 0.5
    return shape + abs(a[16] - b[16]) + abs(a[17] - b[17])


# -------------------------------------------------------------------------------------- partes
def _runs(sections) -> list[list]:
    """Drops y picos seguidos: el drop y los Chorus que van detrás."""
    out: list[list] = []
    for sec in sections:
        if sec.role not in ROLES:
            continue
        if out and out[-1][-1].end == sec.start and sec.role != "drop":
            out[-1].append(sec)
        else:
            out.append([sec])
    return out


def drop_parts(analysis, same_beats: int = 128) -> list[Part]:
    """Los drops del tema, cortados donde cambia el sonido. Si no cambia, el efecto sigue `same_beats` beats
    como poco (`lights.chorus_min_beats`) y luego se renueva en la siguiente frase."""
    if not has_steps(analysis):
        return []
    skip = _gaps(analysis)
    broken = getattr(analysis, "broken", None) or []
    cuts: list[tuple[int, int]] = []
    for run in _runs(analysis.sections):
        begin, stop = run[0].start, run[-1].end
        phrases = {s.start for s in run[1:]}
        at = sorted(phrases | {b for s in run for b in range(s.start + WINDOW, s.end - WINDOW + 1, WINDOW)})
        for p in at:
            if p - begin < HOLD or stop - p < WINDOW:
                continue
            new = sound_change(_sound(analysis, begin, p, skip),
                               _sound(analysis, p, min(stop, p + WINDOW), skip)) >= CHANGE
            if new or (p in phrases and p - begin >= max(HOLD, same_beats)):
                cuts.append((begin, p))
                begin = p
        cuts.append((begin, stop))
    out: list[Part] = []
    known: list[list[float]] = []
    seen: dict[int, int] = {}
    for start, end in cuts:
        finger = _sound(analysis, start, end, skip)
        k = next((i for i, f in enumerate(known) if finger is not None and sound_change(f, finger) < CHANGE), None)
        if k is None:
            k = len(known)
            known.append(finger or [-9.0] * 18)
        style = "" if any(a < end and start < b for a, b in broken) else drop_style(analysis, start, end, skip)
        out.append(Part(start, end, style, k, seen.get(k, 0)))
        seen[k] = seen.get(k, 0) + 1
    return out


# ------------------------------------------------------------------------ lo que va en el comando
KICK_LEVEL = 0.55       # el bombo que lleva por debajo un riff o una melodía


def riff_levels(analysis, start: int, end: int, sec_start: int, sec_end: int) -> str:
    """Bombo en cada beat y, más fuertes, las notas del riff o del contratiempo."""
    ms = getattr(analysis, "melody_steps", None) or []
    whole = ms[STEPS * (sec_start - 1):STEPS * (sec_end - 1)]
    top = _pct(whole, 0.95)
    if top <= 0:
        return ""
    base = _pct(whole, 0.05)
    hits = _hits(analysis, sec_start, sec_end)
    normal = _pct([max(hits[i:i + STEPS]) for i in range(0, len(hits), STEPS)], 0.75) or 1.0
    strong = _hits(analysis, start, end)
    a = STEPS * (start - 1)
    v: list[float] = []
    for i in range(STEPS * (end - start)):
        now = ms[a + i] if a + i < len(ms) else 0
        before = ms[a + i - 1] if a + i else 0
        rise = (now - before) / max(1.0, top - base)               # empieza a sonar algo
        hit = strong[i] / normal if i < len(strong) else 0.0
        note = max(rise, min(1.0, hit) if hit >= BROKEN_HIT and rise > 0 else 0.0)
        v.append(min(1.0, 0.35 + 0.65 * now / top) if note >= 0.3 else 0.0)
    kick = getattr(analysis, "kick", None) or []
    for b in range(end - start):
        if start - 1 + b < len(kick) and kick[start - 1 + b]:
            v[STEPS * b] = max(v[STEPS * b], KICK_LEVEL)
    return _hex([0.0 if i % STEPS and v[i - 1] > x else x for i, x in enumerate(v)])


def melody_kick_levels(analysis, start: int, end: int, sec_start: int, sec_end: int) -> str:
    """La melodía de un drop, con el bombo marcado."""
    levels = melody_levels(analysis, start, end, sec_start, sec_end)
    kick = getattr(analysis, "kick", None) or []
    out = list(levels)
    low = _hex([0.8])
    for b in range(end - start):
        if STEPS * b < len(out) and start - 1 + b < len(kick) and kick[start - 1 + b]:
            out[STEPS * b] = max(out[STEPS * b], low)               # cifras y letras: 9 < a, sirve para comparar
    return "".join(out)
