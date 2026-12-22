"""Sesión pregrabada → luces (acceso limitado de Mixlight, CLAUDE.md §19).

Sin posición o fader en directo, Mixlight reproduce **la misma sesión de la demo** de la web
(`/demo/`): sus faders, posiciones y temas (`<sesión>.mix.json` + `<sesión>.json`) se convierten en
lecturas `LiveSnapshot` como si vinieran del programa de DJ, y el motor de luces de siempre las
sigue. El espectáculo de cada tema se genera con el análisis que lleva la propia sesión (bloque
``lights`` del mix.json, ver `session_lights_block`), así no hacen falta los ANLZ de esos temas.

También sirve para la vista previa en la web: es la misma reproducción, en el navegador.
"""

from __future__ import annotations

import bisect
import json
import logging
import threading
import time
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Callable

from rkbx_practice.library.anlz import BeatGrid
from rkbx_practice.state import DeckState, LiveSnapshot, MixerState
from .analysis import TrackAnalysis, analysis_from_dict, analysis_to_dict
from .show import LightShow, generate_show

log = logging.getLogger(__name__)

LIGHTS_KEY = "lights"


# --- grabar: análisis de cada tema dentro de la sesión -------------------------------------
def session_lights_block(tracks: list[dict], analyze: Callable[[str], TrackAnalysis | None],
                         show_for: Callable[[dict, TrackAnalysis], LightShow | None] | None = None) -> dict:
    """Bloque ``lights`` del `<sesión>.mix.json`: análisis compacto de cada tema cargado
    (por ruta ANLZ, la misma clave que ``waves``) y ``timeline``, lo que se disparó con su archivo
    de efectos (subescenas incluidas): así la web reproduce la sesión con luces sin generar nada.
    ``show_for(tema, análisis)`` da el espectáculo del usuario; sin él, el automático."""
    out: dict[str, dict] = {}
    for t in tracks:
        p = t.get("anlz_path")
        if not p or p in out:
            continue
        try:
            a = analyze(p)
        except Exception:  # noqa: BLE001
            log.exception("Luces: no se pudo analizar %s para la sesión", p)
            a = None
        if a is not None:
            item = {"id": t.get("id"), "title": t.get("title"), "artist": t.get("artist"),
                    "camelot": t.get("camelot"), "analysis": analysis_to_dict(a)}
            try:
                show = show_for(t, a) if show_for is not None else None
                if show is None:
                    from .palette import palette_for
                    show = generate_show(str(t.get("id") or p), "", a, None,
                                         palette_for(t.get("camelot"), str(t.get("id") or p)))
                item["timeline"] = [{"beat": e.beat, "fx": e.fx, "params": e.params}
                                    for e in show.timeline() if e.fx]
            except Exception:  # noqa: BLE001
                log.exception("Luces: no se pudo preparar el espectáculo de %s", p)
            out[p] = item
    return {"v": 1, "tracks": out} if out else {}


# --- reproducir ---------------------------------------------------------------------------
@dataclass
class _Load:
    t: float
    deck: int
    path: str
    track_id: str


def _parse_time(s: str) -> datetime:
    return datetime.fromisoformat(s)


class SessionReplay:
    """Lecturas de una sesión grabada en cualquier instante ``t`` (segundos desde el inicio)."""

    def __init__(self, session: dict, mix: dict, rules: dict | None = None):
        self.session = session
        self.mix = mix
        self.rules = rules
        self.decks = int(mix.get("decks") or 2)
        self.started = _parse_time(mix.get("started_at") or session["started_at"])
        cols = mix.get("columns") or []
        self._col = {name: i for i, name in enumerate(cols)}
        self._rows = sorted(mix.get("samples") or [], key=lambda r: r[0])
        self._ts = [r[0] for r in self._rows]
        self.duration = self._ts[-1] if self._ts else 0.0
        block = (mix.get(LIGHTS_KEY) or {}).get("tracks") or {}
        self.analyses: dict[str, TrackAnalysis] = {}
        self.info: dict[str, dict] = {}
        for path, item in block.items():
            a = analysis_from_dict(item.get("analysis") or {})
            if a is not None:
                self.analyses[path] = a
                self.info[path] = item
        # los que ya estaban en los decks al empezar a grabar, y las cargas de después
        self.loads: list[_Load] = [
            _Load(float(x.get("t") or 0.0), int(x.get("deck") or 0), x["anlz_path"], str(x.get("id") or x["anlz_path"]))
            for x in mix.get("initial") or [] if x.get("anlz_path")]
        for t in session.get("tracks") or []:
            p = t.get("anlz_path")
            if not p or not t.get("at"):
                continue
            at = (_parse_time(t["at"]) - self.started).total_seconds()
            self.loads.append(_Load(at, int(t.get("deck") or 0), p, str(t.get("id") or p)))
        self.loads.sort(key=lambda x: x.t)
        self._shows: dict[str, LightShow | None] = {}

    # lo que necesita el motor de luces
    def _path_for_id(self, track_id: str | None) -> str | None:
        for ld in self.loads:
            if ld.track_id == track_id:
                return ld.path
        return None

    def show(self, track_id: str | None) -> LightShow | None:
        if track_id is None:
            return None
        if track_id not in self._shows:
            path = self._path_for_id(track_id)
            a = self.analyses.get(path) if path else None
            show = None
            if a is not None:
                from .palette import palette_for
                info = self.info.get(path) or {}
                title = " - ".join(x for x in (info.get("artist"), info.get("title")) if x) or track_id
                show = generate_show(track_id, title, a, self.rules,
                                     palette_for(info.get("camelot"), track_id))
            self._shows[track_id] = show
        return self._shows[track_id]

    def grid(self, track_path: str | None) -> BeatGrid | None:
        a = self.analyses.get(track_path) if track_path else None
        return a.grid if a is not None else None

    def track_bpm(self, track_id: str | None) -> float | None:
        a = self.analyses.get(self._path_for_id(track_id) or "")
        if a is None or len(a.grid.times) < 2:
            return None
        span = a.grid.times[-1] - a.grid.times[0]
        return 60.0 * (len(a.grid.times) - 1) / span if span > 0 else None

    @property
    def playable(self) -> bool:
        return bool(self._rows) and bool(self.analyses)

    def _value(self, row, name):
        i = self._col.get(name)
        return row[i] if i is not None and i < len(row) else None

    def _loaded(self, deck: int, t: float) -> _Load | None:
        cur = None
        for ld in self.loads:
            if ld.t > t:
                break
            if ld.deck == deck:
                cur = ld
        return cur

    def snapshot_at(self, t: float, clock: float | None = None) -> LiveSnapshot:
        k = bisect.bisect_right(self._ts, t) - 1
        row = self._rows[k] if k >= 0 else None
        nxt = self._rows[k + 1] if 0 <= k + 1 < len(self._rows) else None
        decks = []
        for n in range(1, self.decks + 1):
            ld = self._loaded(n, t)
            if row is None:
                decks.append(DeckState(n))
                continue
            fader = self._value(row, f"d{n}_fader")
            playing = self._value(row, f"d{n}_playing")
            pos = self._value(row, f"d{n}_pos")
            bpm = self._value(row, f"d{n}_bpm")
            if pos is not None:
                dt = t - row[0]
                npos = self._value(nxt, f"d{n}_pos") if nxt is not None else None
                span = (nxt[0] - row[0]) if nxt is not None else 0.0
                if npos is not None and span > 0 and 0 <= npos - pos <= span * 1.2 + 0.05:
                    pos = pos + (npos - pos) * dt / span      # entre dos muestras: interpolar
                elif playing:
                    pos = pos + dt                              # avanza solo mientras suena
            decks.append(DeckState(
                n, track_path=ld.path if ld else None, track_id=ld.track_id if ld else None,
                bpm=bpm, position_s=pos, fader=fader,
                eq_low=self._value(row, f"d{n}_low"), eq_mid=self._value(row, f"d{n}_mid"),
                eq_high=self._value(row, f"d{n}_high"),
                playing=None if playing is None else bool(playing)))
        wall = self.started + timedelta(seconds=t)
        return LiveSnapshot(clock if clock is not None else t, wall, tuple(decks), MixerState())


def load_replay(session_path: str | Path, mix_path: str | Path | None = None,
                rules: dict | None = None) -> SessionReplay:
    session_path = Path(session_path)
    session = json.loads(session_path.read_text(encoding="utf-8"))
    if mix_path is None:
        mix_path = session_path.with_name(session.get("mixer_file") or (session_path.stem + ".mix.json"))
    mix = json.loads(Path(mix_path).read_text(encoding="utf-8"))
    return SessionReplay(session, mix, rules)


class ReplayPlayer:
    """Reproduce una sesión en tiempo real y pasa cada lectura a ``on_snapshot`` (en un hilo).
    Al terminar vuelve a empezar (``loop``)."""

    def __init__(self, replay: SessionReplay, on_snapshot: Callable[[LiveSnapshot], object],
                 poll_s: float = 0.02, start_s: float = 0.0, loop: bool = True,
                 clock: Callable[[], float] = time.monotonic):
        self.replay = replay
        self.on_snapshot = on_snapshot
        self.poll_s = poll_s
        self.loop = loop
        self.clock = clock
        self.position = start_s
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        if self._thread is None:
            self._thread = threading.Thread(target=self._run, name="mixlight-replay", daemon=True)
            self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=2)
            self._thread = None

    @property
    def running(self) -> bool:
        return self._thread is not None and not self._stop.is_set()

    def _run(self) -> None:
        t0 = self.clock() - self.position
        while not self._stop.is_set():
            now = self.clock()
            self.position = now - t0
            if self.position > self.replay.duration:
                if not self.loop:
                    break
                t0 = now
                self.position = 0.0
            try:
                self.on_snapshot(self.replay.snapshot_at(self.position, clock=now))
            except Exception:  # noqa: BLE001
                log.exception("Error reproduciendo la sesión de ejemplo")
            self._stop.wait(self.poll_s)
