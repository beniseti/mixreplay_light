"""Estructura musical de un tema a partir del análisis de Rekordbox (frases + 3 bandas por beat).

Cada sección (una frase de Rekordbox, partida si dentro hay un cambio fuerte de energía) recibe
un **papel** según su contenido y lo que viene antes:

- ``intro``: al principio, antes de que entre el bombo.
- ``groove``: suena el bombo (también en una frase Up o Intro).
- ``peak``: bombo y frase Chorus (o graves y agudos altos) sin venir de una parte sin bombo.
- ``breakdown``: sin bombo y sin subida clara.
- ``buildup``: sin bombo, en una frase **Up** o con medios y agudos subiendo justo antes de que vuelva.
- ``drop``: vuelve el bombo después de un breakdown o una subida.
- ``outro``: al final, cuando el bombo ya no vuelve.

Manda lo que se oye (si hay bombo, `analysis.kick`) y las frases de Rekordbox ayudan: los cortes van
donde el bombo entra o sale. Sin las 3 bandas (`PWV5` o sin forma de onda) se decide como antes, por la
frase y la energía media. Los umbrales son los mismos para todos los temas y relativos a cada uno.

Todo sale del análisis de Rekordbox (CLAUDE.md §2): no se analiza el audio.
"""

from __future__ import annotations

from dataclasses import dataclass

ROLES = ("intro", "groove", "peak", "breakdown", "buildup", "drop", "outro")
ROLE_NAMES_ES = {"intro": "Intro", "groove": "Groove", "peak": "Pico", "breakdown": "Breakdown",
                 "buildup": "Subida", "drop": "Drop", "outro": "Outro"}

# Umbrales (relativos al nivel de graves «normal» del tema = percentil 80).
NO_KICK = 0.45        # por debajo: sin bombo
INTRO_OUTRO = 0.70    # intro/outro sin etiqueta: graves por debajo de esto
PEAK = 0.92           # pico: graves y agudos por encima de esto
RISING = 0.08         # subida: medios+agudos crecen al menos esto dentro de la sección
DROP_JUMP = 1.5       # drop sin etiqueta: los graves se multiplican al menos por esto


@dataclass
class Section:
    start: int            # beat de inicio (1-based)
    end: int              # beat de fin (exclusivo)
    role: str
    label: str            # etiqueta de Rekordbox («Chorus», «Up»…) o ""
    low: float            # graves medios relativos al nivel normal del tema
    mid: float
    high: float
    trend: float          # crecimiento de medios+agudos dentro de la sección
    intensity: float = 0.0  # 0..1 (drops y picos): graves, agudos y contraste con lo anterior
    tier: str = ""          # "soft", "medium" o "hard" según la intensidad (drops y picos)
    occurrence: int = 0     # n.º de drop/pico dentro del tema (0, 1, 2…) para variar efectos

    @property
    def name_es(self) -> str:
        base = ROLE_NAMES_ES.get(self.role, self.role)
        if self.tier:
            base += {"soft": " suave", "medium": " medio", "hard": " fuerte"}[self.tier]
        return f"{base} ({self.label})" if self.label and self.label.lower() != base.lower() else base


def _percentile(values: list[float], q: float) -> float:
    if not values:
        return 0.0
    s = sorted(values)
    return s[min(len(s) - 1, max(0, int(round(q * (len(s) - 1)))))]


def _mean(values: list[float]) -> float:
    return sum(values) / len(values) if values else 0.0


def runs(flags: list[bool]) -> list[tuple[int, int, bool]]:
    """Rachas de un valor por beat: (primer beat, beat donde acaba (no incluido), valor), 1-based."""
    out, i = [], 0
    while i < len(flags):
        j = i
        while j < len(flags) and flags[j] == flags[i]:
            j += 1
        out.append((i + 1, j + 1, bool(flags[i])))
        i = j
    return out


# Secciones según el bombo de verdad (23 dic 2026). Las frases de Rekordbox van en bloques fijos y a
# menudo no caen donde entra o se va el bombo: el corte se pone donde se oye.
KICK_SECTION = 8        # beats sin bombo (o con él) para que cuente como otra sección
PHRASE_SNAP = 8         # una frase a esta distancia de un corte del bombo se mueve a ese corte
PART_MIN = 16           # dentro de una parte sin bombo, trozos de al menos estos beats


def _snap_bar(numbers: list[int], beat: int) -> int:
    """El inicio de compás si está a un beat; si no, el mismo beat."""
    for b in (beat, beat + 1, beat - 1):
        if 1 <= b <= len(numbers) and numbers[b - 1] == 1:
            return b
    return beat


def kick_cuts(analysis) -> list[tuple[int, bool]]:
    """(beat, ¿empieza el bombo?) de los cambios largos: el bombo se va o vuelve durante KICK_SECTION."""
    long_runs: list[tuple[int, int, bool]] = []
    for a, b, on in runs(analysis.kick):
        if b - a < KICK_SECTION and long_runs:          # hueco corto: sigue la racha anterior
            long_runs[-1] = (long_runs[-1][0], b, long_runs[-1][2])
        elif long_runs and long_runs[-1][2] == on:
            long_runs[-1] = (long_runs[-1][0], b, on)
        else:
            long_runs.append((a, b, on))
    numbers = analysis.grid.beat_numbers
    return [(_snap_bar(numbers, a), on) for a, _b, on in long_runs[1:]]


def _kick_segments(analysis) -> list[tuple[int, int, str]]:
    """Frases de Rekordbox con los cortes puestos donde el bombo entra o se va, y las partes largas sin
    bombo divididas donde cambia lo que suena (medios y agudos)."""
    n = len(analysis.grid.times)
    phrases = sorted((p.beat, p.label) for p in analysis.phrases if 1 <= p.beat <= n)
    cuts = [b for b, _on in kick_cuts(analysis)]
    starts: dict[int, str] = {}
    for beat, label in phrases:
        near = min(cuts, key=lambda c: abs(c - beat), default=None)
        if near is not None and abs(near - beat) <= PHRASE_SNAP:
            starts[near] = label                         # la frase empieza donde cambia el bombo
        else:
            starts[beat] = label
    for c in cuts:                                       # corte sin frase cerca: sigue la etiqueta que había
        if c not in starts:
            starts[c] = ""
    if 1 not in starts:
        starts[1] = phrases[0][1] if phrases and phrases[0][0] <= PHRASE_SNAP else ""
    # Partes sin bombo: un breakdown largo no es todo igual
    mh = _mid_high(analysis)
    numbers = analysis.grid.beat_numbers
    if mh:
        edges = sorted(starts) + [n + 1]
        for a, b in zip(edges, edges[1:]):
            if b - a < 2 * PART_MIN or _mean([1.0 if k else 0.0 for k in analysis.kick[a - 1:b - 1]]) > 0.35:
                continue
            last = a
            for x in range(a + PART_MIN, b - PART_MIN + 1):
                if numbers[x - 1] != 1 or x - last < PART_MIN:
                    continue
                before, after = _mean(mh[x - 1 - PART_MIN:x - 1]), _mean(mh[x - 1:x - 1 + PART_MIN])
                if max(before, after) > 0.15 and (after > 1.6 * before or after < 0.6 * before):
                    starts[x] = ""
                    last = x
    beats = sorted(starts)
    return [(b, beats[i + 1] if i + 1 < len(beats) else n + 1, starts[b]) for i, b in enumerate(beats)]


def _mid_high(analysis) -> list[float]:
    """Medios y agudos por beat, relativos a lo normal del tema (percentil 80)."""
    mid, high = (analysis.bands or {}).get("mid") or [], (analysis.bands or {}).get("high") or []
    if not mid or len(mid) != len(high):
        return []
    v = [m + h for m, h in zip(mid, high)]
    ref = _percentile(v, 0.8) or 1.0
    return [x / ref for x in v]


def section_level(analysis, sec: Section) -> float:
    """Cuánto suena una sección, 0..1 (1 = lo normal del tema): para el brillo de su efecto."""
    kick = getattr(analysis, "kick", None)
    mh = _mid_high(analysis)[sec.start - 1:sec.end - 1]
    if not kick or not mh:
        return 1.0
    beats = kick[sec.start - 1:sec.end - 1]
    drums = sum(1 for k in beats if k) / max(1, len(beats))
    return min(1.0, 0.5 * drums + (1.0 - 0.5 * drums) * min(1.0, _mean(mh)))


def _segments(analysis) -> list[tuple[int, int, str]]:
    """(inicio, fin, etiqueta): frases de Rekordbox, partidas en cambios fuertes de energía."""
    if getattr(analysis, "kick", None):
        return _kick_segments(analysis)
    n = len(analysis.grid.times)
    starts: dict[int, str] = {}
    for p in analysis.phrases:
        if 1 <= p.beat <= n:
            starts[p.beat] = p.label
    # Un drop/break que no coincide con una frase (±4 beats) abre una sección nueva.
    for c in analysis.changes:
        if all(abs(c.beat - b) > 4 for b in starts):
            prev = max((b for b in starts if b < c.beat), default=None)
            starts[c.beat] = starts.get(prev, "") if prev else ""
    if not starts or min(starts) > 1:
        starts[1] = starts.get(1, "")
    beats = sorted(starts)
    return [(b, beats[i + 1] if i + 1 < len(beats) else n + 1, starts[b]) for i, b in enumerate(beats)]


def classify_sections(analysis) -> list[Section]:
    n = len(analysis.grid.times)
    if n == 0:
        return []
    bands = analysis.bands or {}
    low = bands.get("low") or [0.0] * n
    mid = bands.get("mid") or low
    high = bands.get("high") or low
    ref_low = _percentile(low, 0.8) or 1.0
    ref_mh = _percentile([m + h for m, h in zip(mid, high)], 0.8) or 1.0
    has_energy = any(low)

    raw = []
    for start, end, label in _segments(analysis):
        i0, i1 = start - 1, max(start, end - 1)
        seg_low, seg_mid, seg_high = low[i0:i1], mid[i0:i1], high[i0:i1]
        mh = [m + h for m, h in zip(seg_mid, seg_high)]
        q = max(1, len(mh) // 4)
        trend = (_mean(mh[-q:]) - _mean(mh[:q])) / ref_mh if mh else 0.0
        raw.append((start, end, label, _mean(seg_low) / ref_low, _mean(seg_mid), _mean(seg_high), trend))

    if getattr(analysis, "kick", None):
        return _classify_by_kick(analysis, raw, high)
    sections: list[Section] = []
    for k, (start, end, label, lo, mi, hi, trend) in enumerate(raw):
        lab = label.lower()
        prev = sections[-1] if sections else None
        prev_low = raw[k - 1][3] if k else None
        last = k == len(raw) - 1
        if lab.startswith("intro") or (k == 0 and has_energy and lo < INTRO_OUTRO and not lab):
            role = "intro"
        elif lab.startswith("outro") or (last and has_energy and lo < INTRO_OUTRO and k > 0):
            role = "outro"
        elif lab.startswith("up") or (has_energy and lo < NO_KICK and trend > RISING):
            role = "buildup"
        elif lab.startswith("down") or (has_energy and lo < NO_KICK):
            role = "breakdown"
        elif prev is not None and prev.role in ("buildup", "breakdown") and (
                lab.startswith("chorus") or not has_energy
                or (prev_low is not None and lo >= max(NO_KICK, prev_low * DROP_JUMP))):
            # Up → Chorus = drop (regla del usuario); y cualquier vuelta fuerte del bombo tras un break.
            role = "drop"
        elif lab.startswith("chorus") or (has_energy and lo >= PEAK and hi >= _percentile(high, 0.8)):
            role = "peak"
        else:
            role = "groove"
        sections.append(Section(start, end, role, label, round(lo, 3), round(mi, 3), round(hi, 3),
                                round(trend, 3)))
    _rate_intensity(sections, has_energy)
    return sections


def _classify_by_kick(analysis, raw: list[tuple], high: list[float]) -> list[Section]:
    """Papel de cada sección por lo que se oye: primero si hay bombo y luego la etiqueta de Rekordbox.

    - Sin bombo: intro/outro en los extremos; subida si es una frase Up o si medios y agudos crecen justo
      antes de que vuelva el bombo; si no, breakdown.
    - Con bombo: drop si viene de una parte sin bombo; pico si es un Chorus; si no, groove. Un «Up» o una
      intro con el bombo sonando son groove (antes salía una subida blanca con el bombo a tope).
    """
    kick = analysis.kick
    share = [_mean([1.0 if x else 0.0 for x in kick[s - 1:e - 1]]) for s, e, *_ in raw]
    top_high = _percentile(high, 0.8)
    sections: list[Section] = []
    for k, (start, end, label, lo, mi, hi, trend) in enumerate(raw):
        lab = label.lower()
        prev = sections[-1] if sections else None
        has_kick = share[k] >= 0.5
        kick_next = k + 1 < len(raw) and share[k + 1] >= 0.5
        kick_ever = any(s >= 0.5 for s in share[:k])
        if not has_kick:
            if not kick_ever and not lab.startswith(("up", "down")) and not (kick_next and trend > RISING):
                role = "intro"
            elif not any(s >= 0.5 for s in share[k:]):
                role = "outro"
            elif lab.startswith("up") or (kick_next and trend > RISING):
                role = "buildup"
            else:
                role = "breakdown"
        elif prev is not None and prev.role in ("buildup", "breakdown"):
            role = "drop"
        elif lab.startswith("chorus") or (lo >= PEAK and hi >= top_high and not lab.startswith(("intro", "outro"))):
            role = "peak"
        else:
            role = "groove"
        sections.append(Section(start, end, role, label, round(lo, 3), round(mi, 3), round(hi, 3),
                                round(trend, 3)))
    _rate_by_level(sections)
    return sections


# Intensidad de drops y picos (pedido del usuario: el Chorus no debe tener siempre el mismo
# efecto; varía según lo fuerte que sea el drop).
SOFT_BELOW = 0.50
HARD_FROM = 0.72


def tier_for(intensity: float) -> str:
    return "soft" if intensity < SOFT_BELOW else "hard" if intensity >= HARD_FROM else "medium"


LEVEL_GAIN = 1.5       # cuánto cambia la intensidad con lo que un Chorus suena más o menos que los demás
DROP_BONUS = 0.10      # un drop pega más que un pico igual de fuerte: viene de una parte sin bombo


def _rate_by_level(sections: list[Section]) -> None:
    """Intensidad de drops y picos comparándolos entre sí. Con el bombo puesto los graves son casi iguales
    en todo el tema: lo que hace un Chorus más fuerte que otro son los medios y los agudos."""
    top = [s for s in sections if s.role in ("drop", "peak")]
    normal = _percentile([s.mid + s.high for s in top], 0.5) if top else 0.0
    counts: dict[str, int] = {}
    for sec in top:
        over = (sec.mid + sec.high) / normal - 1 if normal > 0 else 0.0
        middle = (SOFT_BELOW + HARD_FROM) / 2
        intensity = middle + LEVEL_GAIN * over + (DROP_BONUS if sec.role == "drop" else 0.0)
        sec.intensity = round(min(1.0, max(0.0, intensity)), 3)
        sec.tier = tier_for(sec.intensity)
        sec.occurrence = counts.get(sec.role, 0)
        counts[sec.role] = sec.occurrence + 1


def _rate_intensity(sections: list[Section], has_energy: bool) -> None:
    counts: dict[str, int] = {}
    for k, sec in enumerate(sections):
        if sec.role not in ("drop", "peak"):
            continue
        if has_energy:
            prev_low = sections[k - 1].low if k else 0.0
            lo_n = min(1.0, sec.low / 1.2)
            contrast = min(1.0, max(0.0, sec.low - prev_low))
            intensity = 0.45 * lo_n + 0.30 * min(1.0, sec.high) + 0.25 * contrast
        else:
            intensity = 0.70 if sec.role == "drop" else 0.50   # sin bandas: solo por etiqueta
        sec.intensity = round(intensity, 3)
        sec.tier = tier_for(intensity)
        sec.occurrence = counts.get(sec.role, 0)
        counts[sec.role] = sec.occurrence + 1


# Golpes sueltos (pedido del usuario con captura de Rekordbox: en una subida sin bombo hay picos
# aislados en la forma de onda; él les había puesto «off → flash» a mano para que se note el golpe).
# Un golpe = pico alto al caer el beat que destaca mucho sobre lo que suena alrededor y se apaga
# antes de acabar el beat. Solo en partes sin bombo continuo (con bombo, cada beat sería un pico).
HIT_ROLES = ("intro", "buildup", "breakdown")
# Más estricto tras probarlo el usuario («detecta demasiado»): antes se comparaba con la parte
# tranquila de los beats vecinos y cada caja o charles de una subida salía como golpe. Ahora el
# golpe tiene que destacar sobre los PICOS de los beats de alrededor (en un redoble o un ritmo
# todos los picos se parecen y no sale ninguno), ser fuerte y seco, y ser pocos en la sección.
HIT_MIN_PEAK = 0.75    # pico mínimo (relativo al nivel normal del tema)
HIT_OVER_PEAKS = 1.6   # pico ≥ esto × la mediana de los picos de los beats de alrededor (±8)
HIT_OVER_FLOOR = 2.0   # pico ≥ esto × el fondo (mediana de la 2.ª mitad de los beats de alrededor)
HIT_SHORT = 0.5        # el resto del beat ≤ esto × el pico (golpe seco, no un sonido largo)
HIT_MAX_DENSITY = 0.25 # si más de esta parte de los beats de la sección son «golpes», es un ritmo
HIT_WINDOW = 8


# Bombos sueltos: donde el ritmo seguido se corta y quedan golpes sueltos con hueco detrás (lo normal
# antes de un drop o en un compás roto). Salió de los golpes que marcó el usuario («Wack This MF» 57.1,
# 58.1, 59.1; «Algorythmic» 73.1, 74.1, 75.1, 75.3, 76.1, 76.3) y vale para cualquier tema en el que se
# distinga el ataque del bombo (`analysis.kick_attacks`).
LOOSE_STEADY = 4       # tantos bombos seguidos son ritmo, no golpes sueltos
LOOSE_TAIL = 16        # solo los últimos 4 compases antes de que vuelva el ritmo: más allá, un compás
LOOSE_DENSITY = 0.5    # roto que se repite es el ritmo del tema; y como mucho un golpe cada 2 beats
LOOSE_HOLES = 0.25     # y al menos esta parte de los beats sin graves: si no hay huecos, no está roto
LOOSE_SPARSE = 0.125   # bombos aislados en un breakdown: como mucho uno cada 2 compases

HIT_DEFAULTS = {"min_peak": HIT_MIN_PEAK, "over_peaks": HIT_OVER_PEAKS, "over_floor": HIT_OVER_FLOOR,
                "short": HIT_SHORT, "max_density": HIT_MAX_DENSITY, "roles": list(HIT_ROLES)}


@dataclass(frozen=True)
class Hit:
    beat: int          # beat del golpe (1-based)
    strength: float    # pico / mediana de los picos de alrededor
    kind: str = "stab"  # "stab" (golpe de medios y agudos) o "kick" (bombo suelto)


def hit_params(overrides: dict | None = None) -> dict:
    """Umbrales de los golpes: los de por defecto con los de `lights.hit_detection` encima
    (los guarda `lights hits --learn` a partir de los golpes marcados a mano)."""
    p = dict(HIT_DEFAULTS)
    for k, v in (overrides or {}).items():
        if k in p and v is not None:
            p[k] = list(v) if k == "roles" else float(v)
    return p


def hit_metrics(analysis, beat: int) -> dict | None:
    """Medidas del beat (1-based) que usa la detección: pico, cuántas veces supera a los picos de
    alrededor y al fondo, cuánto dura (resto del beat / pico) y el papel de su sección."""
    peak, body = analysis.beat_peak, analysis.beat_body
    n = min(len(peak), len(body))
    i = beat - 1
    if not 0 <= i < n:
        return None
    idx = [j for j in range(max(0, i - HIT_WINDOW), min(n, i + HIT_WINDOW + 1)) if j != i]
    peaks_around = max(_percentile([peak[j] for j in idx], 0.5), 0.02)
    floor = max(_percentile([body[j] for j in idx], 0.5), 0.02)
    sec = next((s for s in analysis.sections if s.start <= beat < s.end), None)
    # Respecto a toda su sección (p. ej. el Up entero), no solo a los ±8 beats de alrededor.
    sec_peaks = [peak[j] for j in range(sec.start - 1, min(n, sec.end - 1))] if sec else []
    over_section = peak[i] / max(_percentile(sec_peaks, 0.5), 0.02) if sec_peaks else 0.0
    return {"peak": round(peak[i], 3), "over_peaks": round(peak[i] / peaks_around, 3),
            "over_section": round(over_section, 3),
            "over_floor": round(peak[i] / floor, 3),
            "short": round(body[i] / peak[i], 3) if peak[i] > 0 else 1.0,
            "role": sec.role if sec else None}


def hit_checks(m: dict, p: dict) -> dict[str, bool]:
    return {"role": m["role"] in p["roles"], "min_peak": m["peak"] >= p["min_peak"],
            "over_peaks": m["over_peaks"] >= p["over_peaks"],
            "over_floor": m["over_floor"] >= p["over_floor"], "short": m["short"] <= p["short"]}


def detect_hits(analysis, params: dict | None = None) -> list[Hit]:
    p = hit_params(params)
    n = min(len(analysis.beat_peak), len(analysis.beat_body))
    if n < 8:
        return []
    found: list[Hit] = []
    attacks = getattr(analysis, "attacks", None) or []
    for sec in analysis.sections:
        if sec.role not in p["roles"]:
            continue
        cand = []
        for beat in range(sec.start, min(n + 1, sec.end)):
            m = hit_metrics(analysis, beat)
            if attacks and not attacks[beat - 1]:        # sube poco a poco: no es un golpe
                continue
            if m is not None and all(hit_checks(m, p).values()):
                cand.append(Hit(beat, round(m["over_peaks"], 2)))
        beats = max(1, sec.end - sec.start)
        if cand and len(cand) <= p["max_density"] * beats:
            found.extend(cand)
    loose = loose_kicks(analysis)
    beats = {b + d for b in loose for d in (-1, 0, 1)}
    return sorted([h for h in found if h.beat not in beats] + [Hit(b, 1.0, "kick") for b in loose],
                  key=lambda h: h.beat)


def loose_kicks(analysis) -> list[int]:
    """Beats (1-based) con un bombo suelto: ver LOOSE_STEADY."""
    attack = getattr(analysis, "kick_attack", None) or []
    numbers = analysis.grid.beat_numbers
    empty = getattr(analysis, "no_low", None) or []
    steady = [on and b - a >= LOOSE_STEADY for a, b, on in runs(getattr(analysis, "steady", None) or [])
              for _ in range(a, b)]
    out: list[int] = []
    for a, b, on in runs(steady):
        if on or a == 1 or b > len(attack):              # antes del primer ritmo o tras el último no cuenta
            continue
        beats = [x for x in range(a, b) if attack[x - 1]]
        while beats and beats[-1] == b - 1:              # el bombo ya vuelve
            b -= 1
            beats.pop()
        if b - a < 4 or not beats:
            continue
        if len(beats) > LOOSE_SPARSE * (b - a):
            a = max(a, b - LOOSE_TAIL)
            beats = [x for x in beats if x >= a]
            if not beats or len(beats) > LOOSE_DENSITY * (b - a) or sum(empty[a - 1:b - 1]) < LOOSE_HOLES * (b - a):
                continue
        for x in beats:                                  # dos seguidos: cuenta el que cae en el 1
            if x + 1 in beats and numbers[x] == 1:
                continue
            if out and out[-1] == x - 1:
                continue
            out.append(x)
    return out


# Límites al aprender: un punto marcado sin ningún pico debajo no puede dejar los umbrales tan
# bajos que todo cuente como golpe (visto en la prueba: pico ×0,94 → todo valdría).
LEARN_MIN_OVER_PEAKS = 1.2
LEARN_MIN_OVER_FLOOR = 1.3
LEARN_MAX_SHORT = 0.85


def is_learnable(m: dict | None) -> bool:
    """¿Hay de verdad un golpe en ese punto? (destaca algo y no es un sonido largo)."""
    return bool(m) and m["over_peaks"] >= LEARN_MIN_OVER_PEAKS and \
        m["over_floor"] >= LEARN_MIN_OVER_FLOOR and m["short"] <= LEARN_MAX_SHORT


def learn_hit_params(analysis, beats: list[int], margin: float = 0.9) -> dict:
    """Umbrales que encuentran los golpes marcados a mano (`beats`), lo más estrictos posible:
    un poco por debajo del más flojo de ellos en cada medida. Los puntos sin un golpe de verdad
    debajo (`is_learnable`) no cuentan; si no queda ninguno, devuelve {}."""
    ms = [m for m in (hit_metrics(analysis, b) for b in beats) if is_learnable(m)]
    if not ms:
        return {}
    roles = sorted(set(HIT_ROLES) | {m["role"] for m in ms if m["role"]})
    out = {"min_peak": round(min(m["peak"] for m in ms) * margin, 3),
           "over_peaks": round(max(LEARN_MIN_OVER_PEAKS * margin, min(m["over_peaks"] for m in ms) * margin), 3),
           "over_floor": round(max(LEARN_MIN_OVER_FLOOR * margin, min(m["over_floor"] for m in ms) * margin), 3),
           "short": round(min(LEARN_MAX_SHORT, max(m["short"] for m in ms) / margin), 3),
           "roles": roles}
    # Densidad: que quepan todos los marcados de su sección.
    dens = HIT_MAX_DENSITY
    for sec in analysis.sections:
        k = sum(1 for b in beats if sec.start <= b < sec.end)
        if k:
            dens = max(dens, round(k / max(1, sec.end - sec.start) + 0.01, 3))
    out["max_density"] = dens
    return out


# Minidrops (pedido del usuario, ver captura de Rekordbox): dentro de un Chorus/groove el bombo
# desaparece 1-8 beats y vuelve en inicio de compás. Se hace un apagón y se cambia de efecto.
MINI_LOW = 0.35        # graves del hueco por debajo de esto (relativo al nivel normal del tema)
MINI_CONTEXT = 0.60    # graves antes y después del hueco por encima de esto
MINI_MAX_BEATS = 8


@dataclass(frozen=True)
class MiniDrop:
    dip_start: int     # primer beat sin bombo (1-based)
    returns: int       # beat en que vuelve el bombo (inicio de compás)
    kind: str = "quiet"  # qué suena en el hueco: "quiet" (casi nada), "fill" (voz, melodía) o "roll" (redoble)


# Hueco del bombo: medido en 40 temas, en 6 de cada 7 siguen sonando medios y agudos
FILL_LEVEL = 0.5       # medios y agudos del hueco desde esto (relativo a lo normal): no está en silencio
ROLL_ATTACKS = 3       # ataques por beat desde los que es un redoble…
ROLL_OVER = 1.1        # …si además son más que los que lleva el tema de media (unos van siempre a tope)


def gap_kind(analysis, start: int, end: int) -> str:
    """Qué suena entre los beats `start` y `end` (no incluido) mientras falta el bombo."""
    mh = _mid_high(analysis)[start - 1:end - 1]
    if not mh or _mean(mh) < FILL_LEVEL:
        return "quiet"
    every = [float(a) for a in getattr(analysis, "attacks", None) or []]
    here = every[start - 1:end - 1]
    return "roll" if here and _mean(here) >= max(ROLL_ATTACKS, ROLL_OVER * _mean(every)) else "fill"


def _kick_minidrops(analysis) -> list[MiniDrop]:
    """Huecos cortos del bombo (2-7 beats) entre partes con bombo, estén o no dentro de la misma
    sección: lo normal en techno es que falte el último compás de cada 8 o 16."""
    numbers = analysis.grid.beat_numbers
    empty = getattr(analysis, "no_low", None) or []
    rr = runs(analysis.kick)
    sections = {s.start: s for s in analysis.sections}
    out = []
    for (a0, a, on0), (_a, b, on), (_b, b2, _on2) in zip(rr, rr[1:], rr[2:]):
        if on or not on0 or not 2 <= b - a < KICK_SECTION or a - a0 < KICK_SECTION or b2 - b < 4:
            continue
        if b - a == 2 and empty and not all(empty[a - 1:b - 1]):   # tan corto, solo si se van los graves
            continue
        returns = _snap_bar(numbers, b)
        if returns <= a or (returns in sections and sections[returns].role == "drop"):
            continue
        out.append(MiniDrop(a, returns, gap_kind(analysis, a, returns)))
    return out


def detect_minidrops(analysis) -> list[MiniDrop]:
    if getattr(analysis, "kick", None):
        return _kick_minidrops(analysis)
    low = (analysis.bands or {}).get("low") or []
    n = len(low)
    if n < 16:
        return []
    ref = _percentile(low, 0.8) or 1.0
    rel = [v / ref for v in low]
    numbers = analysis.grid.beat_numbers
    kick_roles = {"groove", "peak", "drop"}

    def role_at(beat: int) -> str | None:
        for sec in analysis.sections:
            if sec.start <= beat < sec.end:
                return sec.role
        return None

    drops_after_build = {sec.start for k, sec in enumerate(analysis.sections)
                         if sec.role == "drop" and k and analysis.sections[k - 1].role == "buildup"}
    found: list[MiniDrop] = []
    i = 4
    while i < n - 4:
        if rel[i] >= MINI_LOW:
            i += 1
            continue
        j = i
        while j < n and rel[j] < MINI_LOW:
            j += 1
        length = j - i                        # beats sin bombo: i .. j-1 (0-based)
        before = sum(rel[max(0, i - 4):i]) / max(1, min(4, i))
        after = sum(rel[j:j + 4]) / max(1, len(rel[j:j + 4]))
        # La vuelta del bombo se ajusta al inicio de compás más cercano (±1 beat de margen).
        bar = next((k for k in (j, j - 1, j + 1) if 0 <= k < n and numbers[k] == 1), None)
        returns = (bar + 1) if bar is not None else j + 1   # 1-based
        if (1 <= length <= MINI_MAX_BEATS and before >= MINI_CONTEXT and after >= MINI_CONTEXT
                and bar is not None and returns not in drops_after_build
                and role_at(returns) in kick_roles and role_at(i + 1) in kick_roles | {None}):
            found.append(MiniDrop(i + 1, returns))
        i = j
    return found
