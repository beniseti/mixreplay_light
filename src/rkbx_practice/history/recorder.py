"""Grabación de sesiones y guardado en `history/` (un JSON por sesión).

La grabación empieza y termina con el botón de la app (no el REC de Rekordbox).
"""

from __future__ import annotations

import dataclasses
import json
import logging
import threading
from dataclasses import asdict
from datetime import datetime, timedelta
from pathlib import Path
from typing import Callable

from ..config import SessionConfig
from ..events import (BassSwap, BeatFxEvent, ButtonEvent, ColorFxEvent, CutBurst, JumpEvent, LiveEvent, LoopEvent,
                      PadFxEvent, TrackLoaded, TransitionEvent)
from ..library.camelot import Camelot, parse_key
from ..library.memory_library import InMemoryLibrary
from ..session.compatibility import transition
from ..ui.i18n import tr
from .mixer_log import MixerLog

log = logging.getLogger(__name__)

FORMAT_VERSION = 1


def _iso(dt: datetime | None) -> str | None:
    return dt.isoformat(timespec="milliseconds") if dt else None


class SessionRecorder:
    def __init__(self, history_dir: str | Path, library: InMemoryLibrary | None,
                 settings: SessionConfig, decks: int = 2):
        self.dir = Path(history_dir)
        self.library = library
        self.settings = settings
        self.decks = decks
        self._lock = threading.Lock()
        self._data: dict | None = None
        self.stem: str | None = None    # nombre base de los archivos de la sesión en curso
        self._seen_decks: set[int] = set()  # decks de los que ya se sabe qué tema tienen
        self.mixer: MixerLog | None = None  # faders y EQ en el tiempo (revisión de mezclas)
        # Datos que añaden los complementos al `<sesión>.mix.json` al parar: clave → fn(temas cargados)
        self.mix_extras: dict[str, Callable[[list[dict]], object]] = {}

    def _reserve_stem(self, started: datetime) -> str:
        """`session-AAAAMMDD-HHMMSS[-n]` libre (para el .json, el audio y la forma de onda)."""
        base = f"session-{started.strftime('%Y%m%d-%H%M%S')}"
        stem, n = base, 1
        while self.dir.exists() and any(self.dir.glob(f"{stem}.*")):
            n += 1
            stem = f"{base}-{n}"
        return stem

    def set_gear(self, names: list[str] | None) -> None:
        """Controladoras y mesas conectadas al grabar: la revisión enseña ese equipo."""
        with self._lock:
            if self._data is not None and names:
                self._data["gear"] = list(names)[:6]

    @property
    def recording(self) -> bool:
        return self._data is not None

    @property
    def elapsed_s(self) -> float:
        """Segundos desde que empezó la grabación en curso (0 si no se graba)."""
        with self._lock:
            if self._data is None:
                return 0.0
            started = datetime.fromisoformat(self._data["started_at"])
        return (datetime.now() - started).total_seconds()

    def start(self, source_name: str | None, extra_settings: dict | None = None) -> str:
        """Empieza a grabar. Devuelve el nombre base de los archivos de la sesión."""
        now = datetime.now()
        with self._lock:
            self.stem = self._reserve_stem(now)
            self.mixer = MixerLog(self.decks, now)
            self._seen_decks = set()
            self._data = {
                "format_version": FORMAT_VERSION,
                "started_at": _iso(now),
                "ended_at": None,
                "source": source_name,
                "settings": {**asdict(self.settings), "decks": self.decks, **(extra_settings or {})},
                "tracks": [],
                "transitions": [],
                "fader_cuts": [],
                "bass_swaps": [],
                "loops": [],
                "beat_fx": [],
                "color_fx": [],
                "pad_fx": [],
                "jumps": [],
                "buttons": [],
                "audio": None,
            }
        return self.stem

    def stop(self, pending_events: list[LiveEvent] | None = None, audio: dict | None = None,
             ended_at: datetime | None = None) -> Path | None:
        """Guarda la sesión. Con `ended_at` (parada automática por silencio) la sesión acaba ahí y
        se quitan los eventos posteriores, que ya no tienen audio."""
        if pending_events:
            self.handle(pending_events)
        with self._lock:
            if self._data is None:
                return None
            data, self._data = self._data, None
            stem, self.stem = self.stem, None
            mixer, self.mixer = self.mixer, None
        data["ended_at"] = _iso(ended_at or datetime.now())
        if ended_at is not None:
            _cut_after(data, _iso(ended_at))
            if mixer is not None:
                mixer.cut_after((ended_at - mixer.started).total_seconds())
        if audio is not None:
            data["audio"] = audio
        if stem is None:
            stem = self._reserve_stem(datetime.fromisoformat(data["started_at"]))
        try:
            self._identify(data, mixer)
        except Exception:  # noqa: BLE001
            log.exception("No se pudieron completar los temas encontrados más tarde")
        if mixer is not None:
            try:
                self._live_transitions(data, mixer)
            except Exception:  # noqa: BLE001
                log.exception("No se pudo añadir el tono que sonaba a las transiciones")
            tracks = mixer.initial + (data.get("tracks") or [])
            mixer.waves = _track_waves(tracks)
            for key, fn in list(self.mix_extras.items()):
                try:
                    mixer.extras[key] = fn(tracks)
                except Exception:  # noqa: BLE001  (un complemento nunca impide guardar la sesión)
                    log.exception("No se pudieron añadir los datos de %s a la sesión", key)
        data["mixer_file"] = self._save_mixer(mixer, stem)
        data["tracklist"] = build_tracklist(data, _opening_track(data, mixer))
        data["tracklist_file"] = self._save_tracklist(data["tracklist"], stem)
        return self._save(data, stem)

    def _save_tracklist(self, tracklist: list[dict], stem: str) -> str | None:
        if not tracklist:
            return None
        self.dir.mkdir(parents=True, exist_ok=True)
        path = self.dir / f"{stem}.tracklist.txt"
        try:
            path.write_text(tracklist_text(tracklist), encoding="utf-8")
        except OSError:
            log.exception("No se pudo guardar la tracklist")
            return None
        return path.name

    def sample(self, snapshot) -> None:
        """Guarda faders y EQ del momento (se llama con cada lectura en vivo)."""
        with self._lock:
            if self.mixer is not None:
                try:
                    self.mixer.add(snapshot)
                    self._note_initial(snapshot)
                except Exception:  # noqa: BLE001
                    log.exception("No se pudo registrar el mezclador")

    def _note_initial(self, snapshot) -> None:
        """Apunta el tema que ya tenía cada deck al empezar (o al conectar): no hay evento de carga,
        y sin él la revisión y la vista previa no saben qué suena en ese deck."""
        for n in range(1, self.decks + 1):
            d = snapshot.deck(n) if n not in self._seen_decks else None
            path = getattr(d, "track_path", None)
            if path:
                self._seen_decks.add(n)
                t = max(0.0, (snapshot.wall - self.mixer.started).total_seconds())
                self.mixer.initial.append({"t": round(t, 3), "deck": n, **self._track_info(d.track_id),
                                           "anlz_path": path})

    def _save_mixer(self, mixer: MixerLog | None, stem: str) -> str | None:
        if mixer is None or not mixer.samples:
            return None
        self.dir.mkdir(parents=True, exist_ok=True)
        path = self.dir / f"{stem}.mix.json"
        try:
            path.write_text(json.dumps(mixer.to_dict(), separators=(",", ":")), encoding="utf-8")
        except OSError as exc:
            log.warning("No se pudo guardar el registro del mezclador: %s", exc)
            return None
        return path.name

    def counts(self) -> dict[str, int]:
        with self._lock:
            if self._data is None:
                return {}
            return {k: len(self._data[k]) for k in ("tracks", "transitions", "fader_cuts", "bass_swaps",
                                                    "loops", "beat_fx", "color_fx", "pad_fx", "jumps", "buttons")}

    # ------------------------------------------------------------------
    def _track_info(self, track_id: str | None) -> dict:
        t = self.library.track(track_id) if (self.library and track_id) else None
        if t is None:
            return {"id": track_id, "title": None, "artist": None, "bpm": None, "camelot": None}
        return {"id": t.id, "title": t.title, "artist": t.artist, "bpm": t.bpm,
                "camelot": str(t.camelot) if t.camelot else None}

    def handle(self, events: list[LiveEvent]) -> None:
        with self._lock:
            if self._data is None:
                return
            for ev in events:
                try:
                    self._handle_one(ev)
                except Exception:  # noqa: BLE001
                    log.exception("No se pudo registrar el evento %r", ev)

    def _started_dt(self) -> datetime:
        return datetime.fromisoformat(self._data["started_at"])

    def _handle_one(self, ev: LiveEvent) -> None:
        d = self._data
        assert d is not None
        if isinstance(ev, TrackLoaded) and ev.found_later:
            return                      # ya está apuntada: al guardar se le ponen sus datos (_identify)
        if isinstance(ev, TrackLoaded):
            self._seen_decks.add(ev.deck)
            info = self._track_info(ev.track_id)
            d["tracks"].append({"at": _iso(ev.at), "deck": ev.deck, **info,
                                "anlz_path": ev.track_path})
        elif isinstance(ev, TransitionEvent):
            d["transitions"].append({
                "start": _iso(ev.start), "end": _iso(ev.end),
                "duration_s": round(ev.duration_s, 3),
                "out": {"deck": ev.out_deck, **self._track_info(ev.out_track_id),
                        "bpm_live": ev.out_bpm},
                "in": {"deck": ev.in_deck, **self._track_info(ev.in_track_id),
                       "bpm_live": ev.in_bpm},
                "compatibility": self._compatibility(ev.out_track_id, ev.in_track_id),
            })
        elif isinstance(ev, CutBurst):
            d["fader_cuts"].append({
                "at": _iso(ev.start), "deck": ev.deck, "track_id": ev.track_id, "count": ev.count,
                "cuts": [{"at": _iso(c.at), "duration_ms": round(c.duration_s * 1000, 1),
                          "on_beat": c.on_beat,
                          "beat_offset_ms": None if c.beat_offset_ms is None else round(c.beat_offset_ms, 1)}
                         for c in ev.cuts],
            })
        elif isinstance(ev, BassSwap):
            d["bass_swaps"].append({
                "at": _iso(ev.at), "from_deck": ev.from_deck, "to_deck": ev.to_deck,
                "from_track_id": ev.from_track_id, "to_track_id": ev.to_track_id,
                "gap_beats": round(ev.gap_beats, 2), "on_bar": ev.on_bar, "on_phrase": ev.on_phrase,
            })
        elif isinstance(ev, JumpEvent):
            d["jumps"].append({"at": _iso(ev.at), "deck": ev.deck, "track_id": ev.track_id, "kind": ev.kind,
                               "pad": ev.pad, "beats": ev.beats, "from_s": ev.from_s, "to_s": ev.to_s})
        elif isinstance(ev, ButtonEvent):
            d["buttons"].append({"at": _iso(ev.at), "deck": ev.deck, "track_id": ev.track_id, "button": ev.button,
                                 "on": ev.on})
        if (isinstance(ev, (LoopEvent, BeatFxEvent, ColorFxEvent, PadFxEvent))
                and ev.start < self._started_dt() < ev.end):
            # ya estaba puesto al empezar a grabar (visto en real: Beat FX 15 s antes del inicio)
            cut = (self._started_dt() - ev.start).total_seconds()
            ev = dataclasses.replace(ev, start=self._started_dt(), t_start=ev.t_start + cut)
        if isinstance(ev, LoopEvent):
            d["loops"].append({
                "start": _iso(ev.start), "end": _iso(ev.end), "duration_s": round(ev.duration_s, 3),
                "deck": ev.deck, "track_id": ev.track_id, "beats": ev.beats,
                "lengths": list(ev.lengths), "repeats": ev.repeats,
            })
        elif isinstance(ev, BeatFxEvent):
            d["beat_fx"].append({
                "start": _iso(ev.start), "end": _iso(ev.end), "duration_s": round(ev.duration_s, 3),
                "fx": ev.fx, "slot": ev.slot, "beats": list(ev.beats), "channel": ev.channel, "deck": ev.deck,
                "deck_guessed": ev.deck_guessed, "track_id": ev.track_id,
                "level_max": None if ev.level_max is None else round(ev.level_max, 3),
            })
        elif isinstance(ev, ColorFxEvent):
            d["color_fx"].append({
                "start": _iso(ev.start), "end": _iso(ev.end), "duration_s": round(ev.duration_s, 3),
                "deck": ev.deck, "track_id": ev.track_id, "fx": ev.fx, "side": ev.side,
                "depth_max": ev.depth_max,
            })
        elif isinstance(ev, PadFxEvent):
            d["pad_fx"].append({"start": _iso(ev.start), "end": _iso(ev.end), "duration_s": round(ev.duration_s, 3),
                                "deck": ev.deck, "track_id": ev.track_id, "pad": ev.pad})

    def _identify(self, data: dict, mixer: MixerLog | None) -> None:
        """Completa los temas que al cargarlos no estaban en la biblioteca o estaban sin analizar, y lo que se
        apuntó de ellos mientras tanto (transiciones, cortes, efectos…)."""
        find = getattr(self.library, "track_by_analysis_path", None)
        if find is None:
            return
        opening = mixer.initial if mixer is not None else []
        for load in [*opening, *data["tracks"]]:
            if load.get("id") is None or load.get("bpm") is None or load.get("camelot") is None:
                path = load.get("anlz_path")
                t = self.library.track(load["id"]) if load.get("id") else find(path) or self.library.track_by_file_path(path)
                if t is not None:
                    load.update(self._track_info(t.id))
                    if path and "anlz" not in path.lower():          # se cargó sin analizar: iba la del audio
                        load["anlz_path"] = self.library.live_path(t) or path

        def on_deck(deck: int, at: str) -> dict | None:
            loads = [t for t in data["tracks"] if t["deck"] == deck and t["at"] <= at]
            return max(loads, key=lambda t: t["at"]) if loads else next((t for t in opening if t["deck"] == deck), None)

        for tr_ in data["transitions"]:
            changed = False
            for side in (tr_["out"], tr_["in"]):
                if side.get("id") is None or side.get("bpm") is None or side.get("camelot") is None:
                    load = on_deck(side["deck"], tr_["start"])
                    if load is not None and load.get("id") and side.get("id") in (None, load["id"]):
                        side.update(self._track_info(load["id"]))
                        changed = True
            if changed:
                tr_["compatibility"] = self._compatibility(tr_["out"]["id"], tr_["in"]["id"])
        for kind in ("fader_cuts", "loops", "beat_fx", "color_fx", "pad_fx", "jumps", "buttons", "bass_swaps"):
            for ev in data.get(kind) or []:
                for deck, field in (("deck", "track_id"), ("from_deck", "from_track_id"), ("to_deck", "to_track_id")):
                    if field in ev and ev[field] is None and ev.get(deck) is not None:
                        load = on_deck(ev[deck], ev.get("at") or ev["start"])
                        ev[field] = load.get("id") if load is not None else None

    def _compatibility(self, out_id: str | None, in_id: str | None) -> dict | None:
        out_t = self.library.track(out_id) if (self.library and out_id) else None
        in_t = self.library.track(in_id) if (self.library and in_id) else None
        if out_t is None or in_t is None:
            return None
        info = transition(out_t, in_t, self.settings)
        return {
            "compatible": info.compatible,
            "bpm_compatible": info.bpm.compatible,
            "bpm_diff_pct": round(info.bpm.diff_pct, 2),
            "tempo_multiplier": info.bpm.multiplier,
            "key_relation": info.key.value if info.key else None,
        }

    def _live_transitions(self, data: dict, mixer: MixerLog) -> None:
        """Lo que dicen los botones de Rekordbox en cada transición: la clave que sonaba en cada deck (con
        su tempo y Master Tempo) y si así eran compatibles, si se usó SYNC y si se escuchó antes en los cascos."""
        for tr in data["transitions"]:
            a, b = ((datetime.fromisoformat(tr[k]) - mixer.started).total_seconds() for k in ("start", "end"))
            for side in (tr["out"], tr["in"]):
                n = side["deck"]
                # el tono que más tiempo sonó en la mezcla (el pitch se puede mover a la mitad)
                shifts = _held(mixer.column(f"d{n}_shift"), a, b)
                key = parse_key(side.get("camelot"))
                if shifts and key is not None:
                    side["camelot_live"] = str(key.transposed(int(max(shifts, key=shifts.get))))
            n = tr["in"]["deck"]
            loaded = max(((datetime.fromisoformat(t["at"]) - mixer.started).total_seconds()
                          for t in data["tracks"] if t["deck"] == n and t["at"] <= tr["start"]), default=0.0)
            phones = _held(mixer.column(f"d{n}_phones"), loaded, a)
            if phones:
                tr["phones_s"] = round(phones.get(1, 0.0), 1)
            syncs = [_held(mixer.column(f"d{tr[k]['deck']}_sync"), a, b) for k in ("out", "in")]
            if any(syncs):
                tr["sync"] = any(s.get(1) for s in syncs)
            keys = [tr[k].get("camelot_live") for k in ("out", "in")]
            if tr["compatibility"] is not None and all(keys):
                live = [dataclasses.replace(self.library.track(tr[k]["id"]), camelot=_camelot(c))
                        for k, c in zip(("out", "in"), keys)]
                info = transition(*live, self.settings)
                tr["compatibility"]["live"] = {"compatible": info.compatible,
                                               "key_relation": info.key.value if info.key else None}

    def discard(self) -> None:
        """Abandona la grabación en curso sin guardar nada y borra lo que ya hubiera escrito."""
        with self._lock:
            stem, self.stem = self.stem, None
            self._data, self.mixer = None, None
        if stem is not None:
            _delete_stem(self.dir, stem)

    def _save(self, data: dict, stem: str | None = None) -> Path:
        self.dir.mkdir(parents=True, exist_ok=True)
        stem = stem or self._reserve_stem(datetime.fromisoformat(data["started_at"]))
        path = self.dir / f"{stem}.json"
        tmp = path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(path)
        log.info("Sesión guardada en %s", path)
        return path


def _cut_after(data: dict, end_iso: str) -> None:
    """Quita los eventos que empiezan después de `end_iso` (las horas ISO se comparan como texto)."""
    data["tracks"] = [t for t in data["tracks"] if t["at"] <= end_iso]
    data["transitions"] = [t for t in data["transitions"] if t["start"] <= end_iso]
    data["fader_cuts"] = [c for c in data["fader_cuts"] if c["at"] <= end_iso]
    data["bass_swaps"] = [b for b in data["bass_swaps"] if b["at"] <= end_iso]
    for key in ("loops", "beat_fx", "color_fx", "pad_fx"):
        data[key] = [x for x in data.get(key, []) if x["start"] <= end_iso]
    for key in ("jumps", "buttons"):
        data[key] = [j for j in data.get(key, []) if j["at"] <= end_iso]


def _camelot(code: str) -> Camelot:
    return Camelot(int(code[:-1]), code[-1])


def _held(samples: list[tuple[float, float | None]], a: float, b: float) -> dict[float, float]:
    """Segundos que tuvo cada valor entre a y b (una muestra vale hasta la siguiente)."""
    out: dict[float, float] = {}
    for i, (t, v) in enumerate(samples):
        t1 = samples[i + 1][0] if i + 1 < len(samples) else b
        dur = min(t1, b) - max(t, a)
        if v is not None and dur > 0:
            out[v] = out.get(v, 0.0) + dur
    return out


def _track_waves(tracks: list[dict]) -> dict[str, dict]:
    """Onda de 3 bandas de cada tema cargado (para verla bajo su plato en la revisión)."""
    from ..library.waveform import read_waveform
    out: dict[str, dict] = {}
    for t in tracks:
        p = t.get("anlz_path")
        if not p or p in out:
            continue
        try:
            w = read_waveform(p)
        except Exception:  # noqa: BLE001
            log.exception("No se pudo leer la onda de %s", p)
            w = None
        if w is not None:
            out[p] = w
    return out


def list_sessions(history_dir: str | Path) -> list[Path]:
    # Solo los JSON de sesión (no `<sesión>.mix.json` del registro del mezclador).
    return sorted((p for p in Path(history_dir).glob("session-*.json") if "." not in p.stem), reverse=True)


def _fmt_ts(s: float) -> str:
    s = int(max(0, s))
    h, rem = divmod(s, 3600)
    m, sec = divmod(rem, 60)
    return f"{h}:{m:02d}:{sec:02d}" if h else f"{m:02d}:{sec:02d}"


def _name(info: dict) -> str | None:
    title = info.get("title")
    if not title:
        return None
    return f"{info['artist']} - {title}" if info.get("artist") else title


def _opening_track(data: dict, mixer: MixerLog | None) -> dict | None:
    """El tema que sonaba al empezar: el que tenía puesto el primer deck que se oye. Sin ninguna transición es lo único
    que dice qué era, porque no se cargó durante la grabación."""
    if mixer is None:
        return None
    col = {name: i for i, name in enumerate(mixer.columns)}
    for row in mixer.samples:
        heard = [(row[col[f"d{n}_fader"]], n) for n in range(1, mixer.decks + 1)
                 if (row[col[f"d{n}_fader"]] or 0) > 0.05 and row[col[f"d{n}_playing"]] != 0]
        if not heard:
            continue
        deck = max(heard)[1]
        now = _iso(mixer.started + timedelta(seconds=row[0]))
        loads = [t for t in data.get("tracks") or [] if t.get("deck") == deck and t["at"] <= now]
        return loads[-1] if loads else next((t for t in mixer.initial if t["deck"] == deck), None)
    return None


def build_tracklist(data: dict, opening: dict | None = None) -> list[dict]:
    """Tracklist con la hora de cada tema respecto al principio del audio (pedido del usuario:
    para publicar la mezcla en Mixcloud/SoundCloud). El primer tema empieza en 0:00 y cada
    transición marca la entrada del siguiente (al empezar la transición). `opening`: el que ya
    sonaba, para las sesiones sin transiciones (:func:`_opening_track`)."""
    audio = data.get("audio") or {}
    origin = audio.get("started_at") if audio.get("file") else None
    origin = datetime.fromisoformat(origin or data["started_at"])
    marks: list[tuple[float, dict]] = []
    trs = data.get("transitions") or []
    if trs:
        marks.append((0.0, trs[0]["out"]))
        for t in trs:
            marks.append(((datetime.fromisoformat(t["start"]) - origin).total_seconds(), t["in"]))
    elif opening and _name(opening):
        marks.append((0.0, opening))
    elif data.get("tracks"):
        marks.append((0.0, data["tracks"][0]))
    out: list[dict] = []
    for sec, info in marks:
        name = _name(info)
        if name is None or (out and out[-1]["name"] == name):
            continue
        sec = max(0.0, sec)
        out.append({"t": round(sec, 1), "time": _fmt_ts(sec), "name": name})
    if out:
        out[0]["t"], out[0]["time"] = 0.0, _fmt_ts(0)
    return out


def tracklist_text(tracklist: list[dict]) -> str:
    return "".join(f"{e['time']} {e['name']}\n" for e in tracklist)


def _delete_stem(directory: Path, stem: str) -> list[Path]:
    removed = []
    if not directory.exists():
        return removed
    for p in directory.glob(f"{stem}.*"):
        try:
            p.unlink()
            removed.append(p)
        except OSError:
            log.exception("No se pudo borrar %s", p)
    return removed


def delete_session(path: str | Path) -> list[Path]:
    """Borra una sesión del histórico: su JSON, el audio, la forma de onda y el registro del mezclador."""
    path = Path(path)
    return _delete_stem(path.parent, path.stem)


def rename_session(path: str | Path, name: str) -> None:
    """Pone nombre a una sesión guardada (pedido del usuario: nombrarla al guardar)."""
    path = Path(path)
    data = json.loads(path.read_text(encoding="utf-8"))
    data["name"] = name.strip()[:120] or None
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


def session_title(data: dict) -> str:
    return data.get("name") or data.get("source") or "—"


def load_session(path: str | Path) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def summarize(data: dict) -> str:
    """Resumen legible de una sesión grabada, en el idioma de la ventana."""
    start, end = (str(data.get(k) or "") for k in ("started_at", "ended_at"))
    lines = [
        *([tr("Nombre: {name}", name=data["name"])] if data.get("name") else []),
        tr("Sesión: {start} → {end}", start=start[:16].replace("T", " ") or "?", end=end[11:16] or "?"),
    ]
    audio = data.get("audio")
    if audio and audio.get("file"):
        m, sec = divmod(int(audio.get("duration_s") or 0), 60)
        lines.append(tr("Audio: {file} ({length}, {device})", file=audio["file"], length=f"{m}:{sec:02d}",
                        device=audio.get("device") or "?")
                     + (" · " + tr("parada automática por silencio") if audio.get("auto_stopped") else "")
                     + (" · " + tr("aviso: {error}", error=audio["error"]) if audio.get("error") else ""))
    elif audio:
        lines.append(tr("Audio: no se grabó ({error})", error=audio.get("error") or tr("sin datos")))
    lines.append(tr("Origen: {source}", source=data.get("source") or "—"))
    tl = data.get("tracklist")
    if tl:
        lines.append("Tracklist:")
        lines.extend("  " + line for line in tracklist_text(tl).splitlines())
    lines.append(tr("Temas cargados: {n}", n=len(data.get("tracks", []))))
    for t in data.get("tracks", []):
        name = " - ".join(x for x in (t.get("artist"), t.get("title") or t.get("id") or t.get("anlz_path")) if x)
        lines.append(f"  {t['at'][11:19]}  deck {t['deck']}  {name}  "
                     f"({t.get('bpm') or '?'} BPM, {t.get('camelot') or '?'})")
    trs = data.get("transitions", [])
    lines.append(tr("Transiciones: {n}", n=len(trs)))
    for x in trs:
        c = x.get("compatibility") or {}
        ok = {True: tr("compatible"), False: tr("NO compatible"), None: "?"}[(c.get("live") or c).get("compatible")]
        k0, k1 = (x[s].get("camelot_live") or x[s].get("camelot") or "?" for s in ("out", "in"))
        lines.append(f"  {x['start'][11:19]}  {x['out']['deck']}→{x['in']['deck']}  "
                     f"{x['duration_s']:.1f} s  {k0}→{k1}  {ok}" + ("  " + tr("con SYNC") if x.get("sync") else "")
                     + ("  " + tr("sin preescucha") if x.get("phones_s") == 0 else ""))
    cuts = data.get("fader_cuts", [])
    total = sum(c["count"] for c in cuts)
    on_beat = sum(1 for b in cuts for c in b["cuts"] if c.get("on_beat"))
    rated = sum(1 for b in cuts for c in b["cuts"] if c.get("on_beat") is not None)
    lines.append(tr("Fader cuts: {total} en {n} ráfagas", total=total, n=len(cuts))
                 + (", " + tr("{ok} de {n} a tiempo", ok=on_beat, n=rated) if rated else ""))
    for b in cuts:
        marks = "".join({True: "✓", False: "✗", None: "·"}[c.get("on_beat")] for c in b["cuts"])
        offs = [c["beat_offset_ms"] for c in b["cuts"] if c.get("beat_offset_ms") is not None]
        avg = "  " + tr("desfase medio {ms:.0f} ms", ms=sum(abs(o) for o in offs) / len(offs)) if offs else ""
        lines.append(f"  {b['at'][11:19]}  deck {b['deck']}  " + tr("cortes: {n}", n=b["count"]) + f"  {marks}{avg}")
    swaps = data.get("bass_swaps", [])
    lines.append(tr("Bass swaps: {n} ({bar} en compás, {phrase} en frase)", n=len(swaps),
                    bar=sum(1 for s in swaps if s.get("on_bar")), phrase=sum(1 for s in swaps if s.get("on_phrase"))))
    yn = {True: tr("sí"), False: tr("no"), None: "?"}
    for sw in swaps:
        lines.append(f"  {sw['at'][11:19]}  {sw['from_deck']}→{sw['to_deck']}  "
                     + tr("separación {beats:.1f} beats  compás: {bar}  frase: {phrase}", beats=sw["gap_beats"],
                          bar=yn[sw.get("on_bar")], phrase=yn[sw.get("on_phrase")]))
    loops = data.get("loops", [])
    if loops:
        lines.append(f"Loops: {len(loops)}")
        for lp in loops:
            lens = " → ".join(_fmt_beats(b) for b in lp.get("lengths") or [lp.get("beats")])
            lines.append(f"  {lp['start'][11:19]}  deck {lp['deck']}  {lens} beats  "
                         + tr("{n} vueltas", n=lp.get("repeats", "?")) + f"  {lp['duration_s']:.1f} s")
    bfx = data.get("beat_fx", [])
    if bfx:
        lines.append(f"Beat FX: {len(bfx)}")
        for fx in bfx:
            beats = ", ".join(fx.get("beats") or []) or "?"
            lvl = "  " + tr("nivel máx. {pct} %", pct=round(fx["level_max"] * 100)) if fx.get("level_max") is not None else ""
            lines.append(f"  {fx['start'][11:19]}  {fx.get('slot') + '  ' if fx.get('slot') else ''}{fx.get('fx') or '?'}  "
                         f"beat {beats}  " + tr("canal {n}", n=fx.get("channel") or "?") + f"  {fx['duration_s']:.1f} s{lvl}")
    cfx = data.get("color_fx", [])
    if cfx:
        lines.append(f"Color FX: {len(cfx)}")
        side = {"low": tr("izquierda"), "high": tr("derecha")}
        for fx in cfx:
            lines.append(f"  {fx['start'][11:19]}  deck {fx['deck']}  {fx.get('fx') or '?'}  "
                         f"{side.get(fx.get('side'), '?')} {round(fx.get('depth_max', 0) * 100)} %  "
                         f"{fx['duration_s']:.1f} s")
    pads = data.get("pad_fx", [])
    if pads:
        lines.append(f"Pad FX: {len(pads)}")
        lines += [f"  {p['start'][11:19]}  deck {p['deck']}  pad {p['pad']}  {p['duration_s']:.1f} s" for p in pads]
    jumps = data.get("jumps", [])
    if jumps:
        names = {"hot_cue": "hot cue", "beat_jump": "beat jump", "cue": tr("botón CUE"), "manual": tr("a mano")}
        lines.append(tr("Saltos: {n}", n=len(jumps)))
        lines += [f"  {j['at'][11:19]}  deck {j['deck']}  {names.get(j['kind'], j['kind'])}"
                  + (f" {j['pad']}" if j["kind"] == "hot_cue" and j.get("pad") else "") + f"  {j['beats']:+g} beats"
                  for j in jumps]
    buttons = data.get("buttons", [])
    if buttons:
        lines.append(tr("Botones: {n}", n=len(buttons)))
        lines += [f"  {b['at'][11:19]}  deck {b['deck']}  {tr(BUTTON_NAMES.get(b['button'], b['button']))}"
                  + ("" if b["button"] == "master" else "  " + (tr("encendido") if b["on"] else tr("apagado")))
                  for b in buttons]
    return "\n".join(lines)


BUTTON_NAMES = {"sync": "SYNC", "key_sync": "KEY SYNC", "master": "MASTER", "master_tempo": "MASTER TEMPO",
                "slip": "SLIP", "quantize": "QUANTIZE", "phones": "CUE de cascos"}


def _fmt_beats(b) -> str:
    """0.5 → 1/2, 0.25 → 1/4, 4.0 → 4."""
    try:
        b = float(b)
    except (TypeError, ValueError):
        return "?"
    if 0 < b < 1:
        inv = 1 / b
        if abs(inv - round(inv)) < 1e-6:
            return f"1/{int(round(inv))}"
    return f"{b:g}"
