"""Análisis de un tema para las luces, a partir del análisis de Rekordbox (archivos ANLZ).

- Rejilla de beats (`PQTZ`, en .DAT).
- Frases con su tipo (`PSSI`, en .EXT): Intro, Up, Down, Chorus, Outro, Verse…
- Energía de graves por beat a partir de la forma de onda por bandas (`PWV7`, 3 bandas,
  en .2EX; si no existe, `PWV5` en .EXT como aproximación de energía total).
- Cambios de energía: subidas fuertes («drop») y bajadas («break»), alineados a compás.

Sin análisis espectral propio (CLAUDE.md §2): todo sale de lo que ya calculó Rekordbox.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path

from rkbx_practice.library.anlz import BeatGrid, _sibling

log = logging.getLogger(__name__)

# Tipos de frase de PSSI según el «mood» del tema (formato documentado por Deep Symmetry).
_PHRASES_HIGH = {1: "Intro", 2: "Up", 3: "Down", 5: "Chorus", 6: "Outro"}
_PHRASES_MID = {1: "Intro", 2: "Verse 1", 3: "Verse 2", 4: "Verse 3", 5: "Verse 4", 6: "Verse 5",
                7: "Verse 6", 8: "Bridge", 9: "Chorus", 10: "Outro"}
_PHRASES_LOW = {1: "Intro", 2: "Verse 1", 3: "Verse 1", 4: "Verse 1", 5: "Verse 2", 6: "Verse 2",
                7: "Verse 2", 8: "Bridge", 9: "Chorus", 10: "Outro"}
_MOODS = {1: _PHRASES_HIGH, 2: _PHRASES_MID, 3: _PHRASES_LOW}

WAVEFORM_ENTRIES_PER_SECOND = 150  # PWV5 / PWV7: 150 columnas por segundo


@dataclass(frozen=True)
class Phrase:
    beat: int          # beat de inicio (1-based, como en Rekordbox)
    label: str         # Intro, Up, Down, Chorus, Outro, Verse 1…


@dataclass(frozen=True)
class EnergyChange:
    beat: int          # beat de inicio del compás donde cambia (1-based)
    kind: str          # "drop" (sube la energía) o "break" (baja)
    ratio: float       # energía después / energía antes


@dataclass
class TrackAnalysis:
    grid: BeatGrid
    phrases: list[Phrase] = field(default_factory=list)
    beat_energy: list[float] = field(default_factory=list)   # 0..1 por beat (graves)
    changes: list[EnergyChange] = field(default_factory=list)
    # Energía por beat de cada banda («low», «mid», «high»), 0..1 normalizada en el tema.
    bands: dict[str, list[float]] = field(default_factory=dict)
    sections: list = field(default_factory=list)              # structure.Section
    minidrops: list = field(default_factory=list)             # structure.MiniDrop
    # Por beat: pico al caer el beat y nivel del resto del beat (forma de onda, todas las bandas),
    # relativos al nivel normal del tema. Sirven para encontrar golpes sueltos (structure.Hit).
    beat_peak: list[float] = field(default_factory=list)
    beat_body: list[float] = field(default_factory=list)
    # Diagnóstico de golpes (`lights hits --dump`): pico de cada banda por beat (relativo a lo
    # normal de esa banda) y dónde cae el pico dentro del beat (0 = en el beat, 0,5 = a contratiempo).
    band_peaks: dict[str, list[float]] = field(default_factory=dict)
    peak_at: list[float] = field(default_factory=list)
    hits: list = field(default_factory=list)                  # structure.Hit
    kick: list[bool] = field(default_factory=list)            # por beat: ¿suena el bombo? (`kick_beats`)
    attacks: list[int] = field(default_factory=list)          # por beat: ataques de medios y agudos
    kick_attack: list[bool] = field(default_factory=list)     # por beat: golpe nuevo de graves (`kick_attacks`)
    steady: list[bool] = field(default_factory=list)          # por beat: el bombo sigue (golpe o bajo que une)
    no_low: list[bool] = field(default_factory=list)          # por beat: casi no hay graves (un hueco)
    # Dentro de cada beat (patterns.py), para los efectos que siguen la melodía, los golpes y el redoble
    melody_steps: list[int] = field(default_factory=list)     # medios y agudos, 4 por beat, 0-255
    low_hits: list[int] = field(default_factory=list)         # golpes de graves, 4 por beat, 0-255
    mid_hits: list[int] = field(default_factory=list)         # golpes de medios, 4 por beat, 0-255
    stroke_steps: list[int] = field(default_factory=list)     # golpes de caja, 8 por beat, 0-255
    rolls: list = field(default_factory=list)                 # patterns.Roll
    broken: list = field(default_factory=list)                # (inicio, fin) de los ritmos rotos
    source: str = ""                                          # "PWV7", "PWV5" o ""

    def beat_time(self, beat: int) -> float | None:
        i = beat - 1
        return self.grid.times[i] if 0 <= i < len(self.grid.times) else None

    def bar_beat(self, beat: int) -> str:
        """`compás.beat` como en Rekordbox (1.1, 1.2…). Un compás incompleto al inicio es el 0."""
        i = beat - 1
        if not 0 <= i < len(self.grid.beat_numbers):
            return "?"
        bar = sum(1 for n in self.grid.beat_numbers[: i + 1] if n == 1)
        return f"{bar}.{self.grid.beat_numbers[i]}"

    def beat_at_bar(self, bar: int, beat_in_bar: int = 1) -> int | None:
        """Beat (1-based) del tiempo `beat_in_bar` del compás `bar` (lo contrario de `bar_beat`;
        el compás 0 es el incompleto del principio, si lo hay)."""
        count = 0
        for i, n in enumerate(self.grid.beat_numbers):
            if n == 1:
                count += 1
            if count == bar and n == beat_in_bar:
                return i + 1
            if count > bar:
                break
        return None

    def beat_at_time(self, seconds: float) -> int | None:
        nb = self.grid.nearest_beat(seconds)
        return nb[0] + 1 if nb is not None else None

    def parse_position(self, text: str) -> int | None:
        """Beat (1-based) de una posición escrita por el usuario:
        «93» = compás 93 · «93.2» = compás 93, tiempo 2 · «2:31» o «2:31.4» = minuto:segundo
        (el beat más cercano). None si no se entiende o no existe en el tema."""
        t = (text or "").strip().replace(",", ".")
        if not t:
            return None
        try:
            if ":" in t:
                mm, ss = t.split(":", 1)
                secs = int(mm) * 60 + float(ss)
                if secs < 0:
                    return None
                return self.beat_at_time(secs)
            parts = t.split(".")
            if len(parts) > 2:
                return None
            bar = int(parts[0])
            beat = int(parts[1]) if len(parts) == 2 and parts[1] else 1
        except ValueError:
            return None
        if bar < 0 or not 1 <= beat <= 16:
            return None
        return self.beat_at_bar(bar, beat)


def phrase_label(mood: int, kind: int) -> str:
    return _MOODS.get(mood, _PHRASES_HIGH).get(kind, f"Frase {kind}")


# ---------------------------------------------------------------------------
# Energía y cambios
# ---------------------------------------------------------------------------
def energy_per_beat(samples: list[float], grid: BeatGrid,
                    rate: float = WAVEFORM_ENTRIES_PER_SECOND) -> list[float]:
    """Media de la energía (0..1) entre cada beat y el siguiente."""
    out = []
    times = grid.times
    for i, t in enumerate(times):
        t_end = times[i + 1] if i + 1 < len(times) else t + (t - times[i - 1] if i else 0.5)
        a, b = int(t * rate), max(int(t_end * rate), int(t * rate) + 1)
        chunk = samples[a:b]
        out.append(sum(chunk) / len(chunk) if chunk else 0.0)
    # Normalización robusta: percentil 95 (un pico suelto no aplasta el resto del tema).
    ref = sorted(out)[int(0.95 * (len(out) - 1))] if out else 0.0
    ref = ref or (max(out) if out else 0.0)
    return [min(1.0, v / ref) for v in out] if ref > 0 else out


# Un beat tiene bombo si su pico de graves llega a esta parte de lo normal del tema (percentil 80 de los
# picos). Comparado con el audio de 100 temas: acierta el 97 % de los beats, y el peor tema, el 81 %.
KICK_LEVEL = 0.70
KICK_MIN_RUN = 3        # menos bombos seguidos no cuentan (golpes sueltos)
KICK_MIN_GAP = 2        # y un hueco más corto tampoco (un bombo que falta)


def fill_runs(flags: list[bool], min_run: int = KICK_MIN_RUN, min_gap: int = KICK_MIN_GAP) -> list[bool]:
    """Quita las rachas de bombo más cortas que `min_run` y los huecos más cortos que `min_gap`. Un bombo cada dos beats (medio tiempo) cuenta como
    seguido: primero se rellenan los huecos de un beat y luego se quitan los bombos sueltos."""
    out = list(flags)
    n = len(out)
    for i in range(1, n - 1):
        if not flags[i] and flags[i - 1] and flags[i + 1]:
            out[i] = True
    for value, shortest in ((True, min_run), (False, min_gap)):
        i = 0
        while i < n:
            j = i
            while j < n and out[j] == out[i]:
                j += 1
            if out[i] == value and j - i < shortest and i > 0 and j < n:
                out[i:j] = [not value] * (j - i)
            i = j
    return out


def kick_beats(low: list[float], grid: BeatGrid, rate: float = WAVEFORM_ENTRIES_PER_SECOND) -> list[bool]:
    """Por beat, si suena el bombo: por el pico de los graves, no por su media (con la media, un bajo
    sostenido parecía bombo y un bombo seco, silencio). Lo que solo decae desde el beat anterior es la
    cola del último golpe, no un golpe nuevo."""
    times, n_cols, peaks = grid.times, len(low), []
    for i, t in enumerate(times):
        p = (times[i + 1] - t) if i + 1 < len(times) else (t - times[i - 1] if i else 0.5)
        a, b = max(0, int(t * rate)), min(n_cols, max(int((t + 0.9 * p) * rate), 1))
        if a >= 5 and a < n_cols and low[a - 5] >= low[a]:
            while a + 3 < b and low[a + 3] < low[a] - 0.02:
                a += 1
        seg = low[a:b]
        peaks.append(max(seg) if seg else 0.0)
    ref = sorted(peaks)[int(0.8 * (len(peaks) - 1))] if peaks else 0.0
    if ref <= 0:
        return []
    return fill_runs([v >= KICK_LEVEL * ref for v in peaks])


# Golpe nuevo de graves: suben de golpe (en 20 ms) al menos esta parte de su nivel normal
KICK_RISE = 0.3
KICK_HOLD = 0.7         # si al acabar el beat quedan por encima de esto, el bajo une un bombo con otro


def kick_attacks(low: list[float], grid: BeatGrid, kick: list[bool],
                 rate: float = WAVEFORM_ENTRIES_PER_SECOND) -> tuple[list[bool], list[bool], list[bool]]:
    """Por beat: (golpe nuevo de graves, ritmo seguido, casi sin graves). Con un bajo que rellena entre
    bombos el ataque apenas se ve, pero el nivel no cae: eso también es ritmo seguido. Si cae y no hay
    golpe, es un hueco (la cola del bombo anterior, al empezar el beat, no cuenta)."""
    hits, held, top, rest, times, n = [], [], [], [], grid.times, len(low)
    for i, t in enumerate(times):
        p = (times[i + 1] - t) if i + 1 < len(times) else (t - times[i - 1] if i else 0.5)
        a, b = int(t * rate), int((t + p) * rate)
        seg = low[max(0, a - 6):min(n, max(b - 4, 0))]
        hits.append(max((seg[k + 3] - seg[k] for k in range(len(seg) - 3)), default=0.0))
        body = low[max(0, a):min(n, b)]
        tail = body[int(0.75 * len(body)):]
        top.append(max(body, default=0.0))
        rest.append(max(body[int(0.1 * len(body)):], default=0.0))
        held.append(bool(tail) and max(tail) >= KICK_HOLD * top[-1])
    ref = sorted(top)[int(0.8 * (len(top) - 1))] if top else 0.0
    if ref <= 0:
        return [], [], []
    attack = [h >= KICK_RISE * ref for h in hits]
    loud = [a and v >= KICK_LEVEL * ref for a, v in zip(attack, top)]
    return loud, [a or (k and h) for a, k, h in zip(attack, kick, held)], \
        [not a and v < 0.5 * ref for a, v in zip(attack, rest)]


def attacks_per_beat(samples: dict[str, list[float]], grid: BeatGrid,
                     rate: float = WAVEFORM_ENTRIES_PER_SECOND) -> list[int]:
    """Cuántos ataques de medios y agudos hay en cada beat (un redoble de caja tiene 3 o más)."""
    mid, high = samples.get("mid") or [], samples.get("high") or []
    n = min(len(mid), len(high))
    if not n:
        return []
    x = [mid[i] + high[i] for i in range(n)]
    step = 0.18 * sorted(x)[int(0.95 * (n - 1))]       # subida mínima en 3 columnas (20 ms)
    out, times = [], grid.times
    for i, t in enumerate(times):
        p = (times[i + 1] - t) if i + 1 < len(times) else (t - times[i - 1] if i else 0.5)
        k, end, count = max(0, int(t * rate) - 1), min(n - 3, int((t + p) * rate) - 3), 0
        while k < end:
            if x[k + 3] - x[k] > step:
                count += 1
                k += 7
            else:
                k += 1
        out.append(count)
    return out


def beat_transients(samples: dict[str, list[float]], grid: BeatGrid,
                    rate: float = WAVEFORM_ENTRIES_PER_SECOND) -> tuple[list[float], list[float]]:
    """Por beat: (pico, cuerpo). Pico = lo más alto de la forma de onda (la banda más alta de cada
    columna) dentro del beat (de −15 % a +85 %: también un golpe a contratiempo); cuerpo = media
    de lo que suena justo después del pico (de +25 % a +60 % de beat tras él). Un golpe seco tiene
    pico alto y cuerpo bajo. Relativos al nivel normal del tema (percentil 95 de la media por beat)."""
    # Solo medios y agudos (pedido del usuario: «no es un golpe de bombo, es un golpe de medios-altos»);
    # sin bandas (PWV5), la altura total.
    cols = [samples[k] for k in ("mid", "high") if samples.get(k)] or [v for v in samples.values() if v]
    if not cols:
        return [], []
    n_cols = min(len(c) for c in cols)
    loud = [max(c[i] for c in cols) for i in range(n_cols)]
    times = grid.times
    peaks, bodies, means = [], [], []
    for i, t in enumerate(times):
        p = (times[i + 1] - t) if i + 1 < len(times) else (t - times[i - 1] if i else 0.5)
        def span(a: float, b: float) -> list[float]:
            x0, x1 = max(0, int(a * rate)), min(n_cols, max(int(b * rate), int(a * rate) + 1))
            return loud[x0:x1]
        x0 = max(0, int((t - 0.15 * p) * rate))
        head, whole = span(t - 0.15 * p, t + 0.85 * p), span(t, t + p)
        if head:
            k = max(range(len(head)), key=head.__getitem__)
            tp = (x0 + k) / rate                      # momento del pico
            body = span(tp + 0.25 * p, tp + 0.6 * p)
            peaks.append(head[k])
        else:
            body = []
            peaks.append(0.0)
        bodies.append(sum(body) / len(body) if body else 0.0)
        means.append(sum(whole) / len(whole) if whole else 0.0)
    ref = sorted(means)[int(0.95 * (len(means) - 1))] if means else 0.0
    ref = ref or max(means or [0.0]) or 1.0
    return [v / ref for v in peaks], [v / ref for v in bodies]


def band_peaks_per_beat(samples: dict[str, list[float]], grid: BeatGrid,
                        rate: float = WAVEFORM_ENTRIES_PER_SECOND) -> tuple[dict[str, list[float]], list[float]]:
    """Pico de cada banda en cada beat (−15 %…+85 %), relativo al nivel normal de esa banda
    (percentil 95 de su media por beat), y dónde cae el pico más alto (fracción del beat)."""
    times = grid.times
    out: dict[str, list[float]] = {}
    for name, col in samples.items():
        if not col:
            continue
        n_cols = len(col)
        peaks, means = [], []
        for i, t in enumerate(times):
            p = (times[i + 1] - t) if i + 1 < len(times) else (t - times[i - 1] if i else 0.5)
            a, b = max(0, int((t - 0.15 * p) * rate)), min(n_cols, max(int((t + 0.85 * p) * rate), 1))
            seg = col[a:b]
            peaks.append(max(seg) if seg else 0.0)
            w = col[max(0, int(t * rate)):min(n_cols, int((t + p) * rate))]
            means.append(sum(w) / len(w) if w else 0.0)
        ref = sorted(means)[int(0.95 * (len(means) - 1))] if means else 0.0
        ref = ref or max(means or [0.0]) or 1.0
        out[name] = [v / ref for v in peaks]
    cols = [v for v in samples.values() if v]
    at = []
    if cols:
        n_cols = min(len(c) for c in cols)
        for i, t in enumerate(times):
            p = (times[i + 1] - t) if i + 1 < len(times) else (t - times[i - 1] if i else 0.5)
            a, b = max(0, int((t - 0.15 * p) * rate)), min(n_cols, max(int((t + 0.85 * p) * rate), 1))
            best, k_best = -1.0, a
            for k in range(a, b):
                v = max(c[k] for c in cols)
                if v > best:
                    best, k_best = v, k
            at.append(round((k_best / rate - t) / p, 2) if b > a else 0.0)
    return out, at


def detect_changes(grid: BeatGrid, energy: list[float], window_beats: int = 16,
                   rise_ratio: float = 1.8, fall_ratio: float = 0.55,
                   min_gap_beats: int = 32, min_level: float = 0.15) -> list[EnergyChange]:
    """Cambios fuertes de energía en inicio de compás: compara la media de `window_beats`
    antes y después. Separa los cambios al menos `min_gap_beats`."""
    changes: list[EnergyChange] = []
    n = len(energy)
    last = -10 ** 9
    for i in range(window_beats, n - window_beats):
        if grid.beat_numbers[i] != 1:
            continue
        before = sum(energy[i - window_beats:i]) / window_beats
        after = sum(energy[i:i + window_beats]) / window_beats
        if max(before, after) < min_level:
            continue
        ratio = after / before if before > 1e-6 else float("inf")
        kind = "drop" if ratio >= rise_ratio else "break" if ratio <= fall_ratio else None
        if kind is None:
            continue
        if i - last < min_gap_beats:
            # Nos quedamos con el cambio más fuerte de la zona.
            prev = changes[-1]
            if prev.kind == kind and _strength(ratio) > _strength(prev.ratio):
                changes[-1] = EnergyChange(i + 1, kind, ratio)
                last = i
            continue
        changes.append(EnergyChange(i + 1, kind, ratio))
        last = i
    return changes


def _strength(ratio: float) -> float:
    return ratio if ratio >= 1 else 1 / max(ratio, 1e-6)


# ---------------------------------------------------------------------------
# Lectura de ANLZ con pyrekordbox
# ---------------------------------------------------------------------------
def _pwv7_bands(tag) -> dict[str, list[float]]:
    """PWV7 (3 bandas): 3 bytes por columna, en el orden **graves, medios, agudos**.

    Comprobado contra el audio de 40 temas de la biblioteca (23 dic 2026): en todos, el byte 0 sigue a
    los graves (correlación 0,93), el 1 a los medios (0,80) y el 2 a los agudos (0,88). Antes se leía
    como medios, agudos, graves: «sin bombo» era en realidad «sin agudos»."""
    raw = _raw_entries(tag)
    if not raw:
        return {}
    n = len(raw) // 3
    return {
        "low": [raw[3 * i] / 255.0 for i in range(n)],
        "mid": [raw[3 * i + 1] / 255.0 for i in range(n)],
        "high": [raw[3 * i + 2] / 255.0 for i in range(n)],
    }


def _pwv5_height(tag) -> list[float]:
    """PWV5 (color): 2 bytes por columna; altura en los 5 bits bajos (aprox. energía total)."""
    raw = _raw_entries(tag)
    if not raw:
        return []
    return [(((raw[i] << 8) | raw[i + 1]) >> 2 & 0x1F) / 31.0 for i in range(0, len(raw) - 1, 2)]


def _raw_entries(tag) -> bytes:
    content = getattr(tag, "content", None)
    for attr in ("entries", "data"):
        v = getattr(content, attr, None)
        if isinstance(v, (bytes, bytearray)):
            return bytes(v)
        if isinstance(v, list) and v and isinstance(v[0], int):
            return bytes(v)
    return b""


def read_track_analysis(anlz_path: str | Path, grid: BeatGrid | None = None) -> TrackAnalysis | None:
    """Rejilla + frases + energía + cambios de un tema. None si no hay rejilla."""
    try:
        from pyrekordbox.anlz import AnlzFile
    except ImportError:  # pragma: no cover
        log.warning("pyrekordbox no disponible: sin análisis para luces")
        return None
    from rkbx_practice.library.anlz import read_beat_grid
    path = Path(anlz_path)
    grid = grid or read_beat_grid(path)
    if grid is None:
        return None
    phrases: list[Phrase] = []
    samples: dict[str, list[float]] = {}
    source = ""
    ext = _sibling(path, ".EXT")
    if ext is not None:
        try:
            f = AnlzFile.parse_file(ext)
            try:
                pssi = f.get_tag("PSSI")
                mood = int(getattr(pssi.content, "mood", 1))
                for e in pssi.content.entries:
                    phrases.append(Phrase(int(e.beat), phrase_label(mood, int(e.kind))))
            except Exception as exc:  # noqa: BLE001
                log.debug("Sin frases en %s: %s", ext, exc)
            try:
                h = _pwv5_height(f.get_tag("PWV5"))
                if h:
                    samples, source = {"low": h, "mid": h, "high": h}, "PWV5"
            except Exception:  # noqa: BLE001
                pass
        except Exception as exc:  # noqa: BLE001
            log.debug("No se pudo leer %s: %s", ext, exc)
    ex2 = _sibling(path, ".2EX")
    if ex2 is not None:
        try:
            b = _pwv7_bands(AnlzFile.parse_file(ex2).get_tag("PWV7"))
            if b:
                samples, source = b, "PWV7"
        except Exception as exc:  # noqa: BLE001
            log.debug("Sin PWV7 en %s: %s", ex2, exc)
    return build_analysis(grid, sorted(phrases, key=lambda p: p.beat), samples, source)


def build_analysis(grid: BeatGrid, phrases: list[Phrase], samples: dict[str, list[float]],
                   source: str = "") -> TrackAnalysis:
    """Analysis completo a partir de rejilla, frases y columnas de forma de onda por banda."""
    from . import patterns
    from .structure import classify_sections, detect_hits, detect_minidrops
    bands = {k: energy_per_beat(v, grid) for k, v in samples.items() if v}
    energy = bands.get("low", [])
    changes = detect_changes(grid, energy) if energy else []
    a = TrackAnalysis(grid=grid, phrases=phrases, beat_energy=energy, changes=changes,
                      bands=bands, source=source)
    a.beat_peak, a.beat_body = beat_transients(samples, grid)
    a.band_peaks, a.peak_at = band_peaks_per_beat(samples, grid)
    if source != "PWV5" and samples.get("low"):   # PWV5 solo tiene la altura total: no dice si hay bombo
        a.kick = kick_beats(samples["low"], grid)
        a.attacks = attacks_per_beat(samples, grid)
        a.kick_attack, a.steady, a.no_low = kick_attacks(samples["low"], grid, a.kick)
        a.melody_steps = patterns.melody_steps(samples, grid, WAVEFORM_ENTRIES_PER_SECOND)
        a.low_hits = patterns.hit_steps(samples["low"], grid, WAVEFORM_ENTRIES_PER_SECOND)
        a.mid_hits = patterns.hit_steps(samples.get("mid") or [], grid, WAVEFORM_ENTRIES_PER_SECOND)
        a.stroke_steps = patterns.stroke_steps(samples, grid, WAVEFORM_ENTRIES_PER_SECOND)
    a.sections = classify_sections(a)
    a.rolls, a.broken = patterns.find_rolls(a), patterns.broken_spans(a)
    a.minidrops = detect_minidrops(a)
    a.hits = detect_hits(a)
    return a


# --- Copia compacta del análisis (va dentro de las sesiones grabadas) ---------------------------
# Para la sesión pregrabada de Mixlight (acceso limitado, CLAUDE.md §19) y la vista previa en la
# web: quien no tiene los ANLZ de esos temas puede rehacer el espectáculo de luces con las reglas
# actuales. Rejilla en ms, frases y energía por beat de cada banda (2 decimales).
ANALYSIS_VERSION = 3     # 3: lo que pasa dentro de cada beat (patterns.py) · 2: bandas en su orden y bombo
_STEP_FIELDS = {"melody_steps": 4, "low_hits": 4, "mid_hits": 4, "stroke_steps": 8}      # por beat


def analysis_to_dict(a: TrackAnalysis) -> dict:
    return {"v": ANALYSIS_VERSION, "source": a.source,
            "beats_ms": [round(t * 1000) for t in a.grid.times],
            "bars": "".join(str(min(9, max(1, n))) for n in a.grid.beat_numbers),
            "phrase_beats": list(a.grid.phrase_start_beats),
            "phrases": [[p.beat, p.label] for p in a.phrases],
            "bands": {k: [round(x, 2) for x in v] for k, v in a.bands.items()},
            "kick": "".join("1" if k else "0" for k in a.kick),
            "attacks": "".join(str(min(9, k)) for k in a.attacks),
            **{k: bytes(getattr(a, k)).hex() for k in _STEP_FIELDS if getattr(a, k)}}


def analysis_from_dict(d: dict) -> TrackAnalysis | None:
    from . import patterns
    from .structure import classify_sections, detect_minidrops
    try:
        times = [float(t) / 1000.0 for t in d["beats_ms"]]
        numbers = [int(c) for c in str(d.get("bars") or "")] or [(i % 4) + 1 for i in range(len(times))]
        if len(numbers) != len(times) or not times:
            return None
        grid = BeatGrid(times, numbers, [int(b) for b in d.get("phrase_beats") or []])
        phrases = [Phrase(int(b), str(lbl)) for b, lbl in d.get("phrases") or []]
        bands = {str(k): [float(x) for x in v] for k, v in (d.get("bands") or {}).items()}
        if int(d.get("v") or 1) < 2 and d.get("source") == "PWV7" and len(bands) == 3:
            # Guardado cuando las bandas de PWV7 se leían cambiadas (ver `_pwv7_bands`)
            bands = {"low": bands["mid"], "mid": bands["high"], "high": bands["low"]}
        kick = [c == "1" for c in str(d.get("kick") or "")]
        attacks = [int(c) for c in str(d.get("attacks") or "")]
        steps = {k: list(bytes.fromhex(str(d.get(k) or ""))) for k in _STEP_FIELDS}
    except (KeyError, TypeError, ValueError):
        return None
    energy = bands.get("low", [])
    a = TrackAnalysis(grid=grid, phrases=phrases, beat_energy=energy,
                      changes=detect_changes(grid, energy) if energy else [], bands=bands,
                      source=str(d.get("source") or ""), kick=kick if len(kick) == len(times) else [], attacks=attacks)
    for k, per_beat in _STEP_FIELDS.items():
        if len(steps[k]) == per_beat * len(times):
            setattr(a, k, steps[k])
    a.sections = classify_sections(a)
    a.rolls, a.broken = patterns.find_rolls(a), patterns.broken_spans(a)
    a.minidrops = detect_minidrops(a)
    return a


def analyze_audio(audio_path: str, bpm: float | None = None, grid: BeatGrid | None = None,
                  phrases: list[Phrase] | None = None) -> TrackAnalysis | None:
    """Análisis para las luces sacado del propio audio (último recurso: sin forma de onda del
    programa de DJ). Usa la rejilla del programa si la hay; si no, la estima (tempo fijo)."""
    from rkbx_practice.library.audio_analysis import analyze_file
    cols, est = analyze_file(audio_path, bpm)
    grid = grid or est
    if grid is None or not cols.get("low"):
        return None
    return build_analysis(grid, sorted(phrases or [], key=lambda p: p.beat), cols, "audio")
