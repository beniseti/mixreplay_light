"""Lo que hace el tema dentro de cada beat, para los efectos que lo siguen (pedidos por el usuario, 23-24 dic 2026):

- ``melody``: en las partes sin bombo el brillo sube y baja con los medios y agudos.
- ``kicks``: en los ritmos rotos la luz salta en los golpes de verdad y no en cada beat.
- ``roll``: el redoble de antes de un drop, con los mismos golpes por beat que el del tema.
- ``rise``: la subida. La luz entra por las dos puntas de cada tira y se cierra en el centro; lo que suena la empuja.

Todos llevan el dibujo en el propio comando (`levels`), y la placa lo toca con su reloj de beats:
así va a tiempo aunque un paquete llegue tarde. En ``melody``, ``kicks`` y ``rise`` es una cifra hexadecimal (0-f)
cada cuarto de beat; en ``roll``, los golpes de cada beat (0, 1, 2, 4 u 8).

Los umbrales son los mismos para todos los temas y relativos a cada uno.
"""

from __future__ import annotations

from dataclasses import dataclass

STEPS = 4               # niveles por beat
CHUNK_BEATS = 64        # como mucho estos beats en un comando (256 cifras)
RATES = (1, 2, 4, 8)    # golpes por beat de un redoble
PATTERN_FX = {"melody", "kicks", "roll", "rise"}


def _pct(values, q: float) -> float:
    s = sorted(values)
    return s[min(len(s) - 1, max(0, int(q * (len(s) - 1))))] if s else 0.0


def _period(times: list[float], i: int) -> float:
    if i + 1 < len(times):
        return times[i + 1] - times[i]
    return times[i] - times[i - 1] if i else 0.5


# ------------------------------------------------------------------ lo que se saca de la forma de onda
def melody_steps(samples: dict, grid, rate: float) -> list[int]:
    """Medios y agudos en cada cuarto de beat, 0-255 (255 = lo más alto normal del tema)."""
    mid, high = samples.get("mid") or [], samples.get("high") or []
    n = min(len(mid), len(high))
    if not n:
        return []
    refs = [_pct(c[:n:5], 0.95) or 1.0 for c in (mid, high)]
    out = []
    for i, t in enumerate(grid.times):
        p = _period(grid.times, i)
        for q in range(STEPS):
            a = max(0, int((t + q * p / STEPS) * rate))
            b = min(n, max(int((t + (q + 1) * p / STEPS) * rate), a + 1))
            k = b - a
            v = (0.65 * sum(mid[a:b]) / refs[0] + 0.35 * sum(high[a:b]) / refs[1]) / k if k > 0 else 0.0
            out.append(min(255, int(round(v * 200))))
    return out


def onset_steps(col: list[float], grid, rate: float, div: int, lag: int) -> list[float]:
    """La subida más fuerte (en `lag` columnas) alrededor de cada trozo del beat (`div` por beat)."""
    n = len(col)
    rise = [max(0.0, col[k + lag] - col[k]) for k in range(n - lag)]
    out = []
    for i, t in enumerate(grid.times):
        p = _period(grid.times, i)
        half = p / div / 2
        for q in range(div):
            c = t + q * p / div
            a = max(0, int((c - half) * rate) - lag // 2)
            seg = rise[a:max(a + 1, int((c + half) * rate) - lag // 2)]
            out.append(max(seg, default=0.0))
    return out


def hit_steps(col: list[float], grid, rate: float) -> list[int]:
    """Golpes de una banda en cada cuarto de beat, 0-255 (200 = un golpe normal de esa banda en el tema)."""
    if not col:
        return []
    x = onset_steps(col, grid, rate, STEPS, 3)
    ref = _pct([max(x[i:i + STEPS]) for i in range(0, len(x), STEPS)], 0.8) or 1.0
    return [min(255, int(200 * v / ref)) for v in x]


def _hits(analysis, start: int, end: int) -> list[int]:
    """El golpe más fuerte (graves o medios) en cada cuarto de beat de un trozo."""
    low, mid = (getattr(analysis, k, None) or [] for k in ("low_hits", "mid_hits"))
    a, b = STEPS * (start - 1), STEPS * (end - 1)
    return [max(x, y) for x, y in zip(low[a:b], mid[a:b])]


def _bass_off_beat(analysis, start: int, end: int) -> bool:
    """Bombo en cada beat con el bajo a contratiempo: los graves atacan más fuera del beat, pero los medios
    (el «clic» del bombo) atacan justo en él. No es un ritmo roto."""
    def on_beat(name: str) -> float:
        x = (getattr(analysis, name, None) or [])[STEPS * (start - 1):STEPS * (end - 1)]
        mean = [sum(x[q::STEPS]) for q in range(STEPS)]
        return mean[0] / max(mean) if mean and max(mean) > 0 else 0.0     # sin ataques, no dice nada
    return on_beat("mid_hits") > 0.95 and on_beat("low_hits") < 0.8


def stroke_steps(samples: dict, grid, rate: float) -> list[int]:
    """Golpes de caja: ataques de medios en cada octavo de beat, 0-255."""
    col = samples.get("mid") or []
    if not col:
        return []
    top = max(col) or 1.0
    return [min(255, int(400 * v / top)) for v in onset_steps(col, grid, rate, 8, 2)]


# ------------------------------------------------------------------------------- ritmos rotos
BROKEN_ON = 0.6         # hay golpe en menos de esta parte de los beats…
BROKEN_OFF = 0.35       # …y golpes fuera del beat, al menos estos por beat
BROKEN_DENSE = 1.5      # con más, es un bajo corrido entre bombos: el pulso de siempre va mejor
BROKEN_HIT = 0.55       # un golpe llega a esta parte de los golpes normales de la sección
BROKEN_MIN = 16         # beats


def broken_spans(analysis) -> list[tuple[int, int]]:
    """Trozos (beat inicial, beat final no incluido) con bombo pero con los golpes fuera del beat."""
    out: list[tuple[int, int]] = []
    for sec in analysis.sections:
        if sec.role not in ("groove", "peak", "drop") or sec.end - sec.start < BROKEN_MIN:
            continue
        x = _hits(analysis, sec.start, sec.end)
        w = [x[i:i + STEPS] for i in range(0, len(x), STEPS)]
        if not w:
            continue
        need = BROKEN_HIT * _pct([max(x) for x in w], 0.75)
        if need <= 0:
            continue
        on = sum(1 for x in w if x[0] >= need) / len(w)
        off = sum(1 for x in w for v in x[1:] if v >= need) / len(w)
        if on > BROKEN_ON or not BROKEN_OFF <= off <= BROKEN_DENSE or \
                _bass_off_beat(analysis, sec.start, sec.end):
            continue
        if out and out[-1][1] == sec.start:
            out[-1] = (out[-1][0], sec.end)
        else:
            out.append((sec.start, sec.end))
    return out


# ------------------------------------------------------------------------------------ redobles
@dataclass(frozen=True)
class Roll:
    start: int          # primer beat (1-based)
    end: int            # beat donde acaba (no incluido)
    rates: str          # golpes de cada beat: «1111222244448888»


ROLL_WINDOW = 32        # beats antes del drop en los que se busca
ROLL_STROKE = 0.35      # un golpe cuenta desde esta parte de los golpes fuertes del trozo
ROLL_NONE = 0.55        # parecido mínimo de un beat a un redoble (0..1)
ROLL_MATCH = 0.6        # parecido medio de todo el redoble
ROLL_MIN = 6            # beats
ROLL_FAST = 16          # de semicorcheas o más rápido, como mucho 4 compases: más sería parpadear sin parar


def _likeness(h: list[float], rate: int) -> float:
    """Cuánto se parece un beat (8 trozos, 0..1) a `rate` golpes iguales: están todos y no sobran."""
    step = 8 // rate
    there = [h[k] for k in range(0, 8, step)]
    extra = [h[k] for k in range(8) if k % step]
    return sum(there) / len(there) - (max(extra) if extra else 0.0) * 0.6


def _fit(beats: list[list[float]], allow_none: bool) -> tuple[list[int], list[float]]:
    """Golpes por beat que mejor cuadran, sin bajar nunca (0 = todavía no hay redoble)."""
    levels = ([0] if allow_none else []) + list(RATES)
    best = {lv: (0.0, []) for lv in levels}
    for h in beats:
        nxt = {}
        for k, lv in enumerate(levels):
            total, path = max((best[p] for p in levels[:k + 1]), key=lambda x: x[0])
            nxt[lv] = (total + (ROLL_NONE if lv == 0 else _likeness(h, lv)), path + [lv])
        best = nxt
    path = max(best.values(), key=lambda x: x[0])[1]
    return path, [_likeness(h, lv) if lv else 0.0 for h, lv in zip(beats, path)]


def _strokes(analysis, start: int, end: int) -> list[list[float]]:
    x = getattr(analysis, "stroke_steps", None) or []
    w = [x[8 * (b - 1):8 * b] for b in range(start, end)]
    if not w or any(len(v) != 8 for v in w):
        return []
    need = ROLL_STROKE * _pct([max(v) for v in w], 0.7)
    return [[min(1.0, v / need) if v >= 0.5 * need else 0.0 for v in h] for h in w] if need >= 6 else []


def roll_rates(analysis, start: int, end: int) -> str:
    """Golpes por beat entre dos beats en los que ya se sabe que hay un redoble."""
    beats = _strokes(analysis, start, end)
    return "".join(str(r) for r in _fit(beats, False)[0]) if beats else ""


def _soften(rates: str) -> str:
    """8 golpes por beat (unos 20 destellos por segundo), solo en el último compás; antes, 4."""
    return rates[:-4].replace("8", "4") + rates[-4:]


def find_rolls(analysis) -> list[Roll]:
    """Redobles que aceleran antes de que vuelva el bombo (acaban como mucho un compás antes)."""
    out = []
    for prev, sec in zip(analysis.sections, analysis.sections[1:]):
        if sec.role != "drop" or prev.role not in ("buildup", "breakdown"):
            continue
        first = max(1, sec.start - ROLL_WINDOW)
        found = None
        for end in range(sec.start, max(first, sec.start - 5), -1):
            beats = _strokes(analysis, first, end)
            if not beats:
                break
            rates, like = _fit(beats, True)
            k = next((i for i, r in enumerate(rates) if r), len(rates))
            k += max(0, sum(1 for x in rates if x >= 4) - ROLL_FAST) if rates.count(1) + rates.count(2) == 0 else 0
            r, s = rates[k:], like[k:]
            fast = sum(1 for x in r if x >= 4)
            if len(r) < ROLL_MIN or r[-1] < 4 or r[0] == r[-1] or r.count(r[0]) < 2 or r[-2] < 4 or fast > ROLL_FAST:
                continue
            score = sum(s) / len(s)
            tail = [v for v, x in zip(s, r) if x >= 4]
            if score < ROLL_MATCH or sum(tail) / len(tail) < ROLL_MATCH:
                continue
            if found is None or score > found[0] + 0.05:
                found = (score, Roll(first + k, end, _soften("".join(map(str, r)))))
        if found:
            out.append(found[1])
    return out


# ---------------------------------------------------------------------- lo que va en el comando
MELODY_SWING = 0.35     # la melodía tiene que subir y bajar al menos esto (0..1) para seguirla


def melody_swing(analysis, start: int, end: int) -> float:
    """Cuánto sube y baja lo que suena en un trozo, 0..1 (de beat en beat)."""
    x = (getattr(analysis, "melody_steps", None) or [])[STEPS * (start - 1):STEPS * (end - 1)]
    if len(x) < 8 * STEPS:
        return 0.0
    beats = [sum(x[i:i + 2]) / 2 for i in range(0, len(x) - 1, 2)]
    top = _pct(beats, 0.95)
    return (top - _pct(beats, 0.15)) / top if top >= 20 else 0.0


def _hex(values: list[float]) -> str:
    return "".join("0123456789abcdef"[min(15, max(0, int(round(15 * v))))] for v in values)


def melody_levels(analysis, start: int, end: int, sec_start: int, sec_end: int) -> str:
    """Niveles de `start` a `end`, repartidos entre lo más flojo y lo más fuerte de su sección."""
    x = getattr(analysis, "melody_steps", None) or []
    whole = x[STEPS * (sec_start - 1):STEPS * (sec_end - 1)]
    top = _pct(whole, 0.95)
    low = min(_pct(whole, 0.05), 0.5 * top)
    if top <= 0:
        return ""
    return _hex([(v - low) / (top - low) for v in x[STEPS * (start - 1):STEPS * (end - 1)]])


def kick_levels(analysis, start: int, end: int, sec_start: int, sec_end: int) -> str:
    """Los golpes de `start` a `end` (0 = sin golpe). Dos seguidos a un cuarto de beat son el mismo si el
    segundo es más flojo."""
    whole = _hits(analysis, sec_start, sec_end)
    beats = [max(whole[i:i + STEPS]) for i in range(0, len(whole), STEPS)]
    normal = _pct(beats, 0.75)
    if normal <= 0:
        return ""
    v = [min(1.0, a / normal) for a in _hits(analysis, start, end)]
    return _hex([0.0 if a < BROKEN_HIT or (i and v[i - 1] > a) else a for i, a in enumerate(v)])


RISE_HIT = 0.45         # un golpe de la subida cuenta desde esta parte de los golpes fuertes de ella
RISE_SWING = 0.5        # lo que suena se reparte, como poco, en esta parte de su nivel más alto


def rise_levels(analysis, start: int, end: int, first: int, last: int) -> str:
    """Empuje de `start` a `end` en una subida que va de `first` a `last` (toda la cadena de «Up»): la mitad es lo
    fuerte que suena y la otra mitad, los golpes de caja o de redoble."""
    x = getattr(analysis, "melody_steps", None) or []
    whole = x[STEPS * (first - 1):STEPS * (last - 1)]
    top = _pct(whole, 0.95)
    if top <= 0:
        return ""
    low = min(_pct(whole, 0.05), (1 - RISE_SWING) * top)
    strokes = getattr(analysis, "stroke_steps", None) or []
    hits = [max(strokes[i:i + 2]) for i in range(8 * (first - 1), min(len(strokes), 8 * (last - 1)) - 1, 2)]
    strong = _pct(hits, 0.95)
    out = []
    for i in range(STEPS * (start - first), STEPS * (end - first)):
        loud = min(1.0, max(0.0, (whole[i] - low) / (top - low))) if i < len(whole) else 0.0
        hit = min(1.0, hits[i] / strong) if strong > 0 and i < len(hits) else 0.0
        out.append(0.5 * loud + 0.5 * (hit if hit >= RISE_HIT else 0.0))
    return _hex(out)
