"""API del editor de secuencias (web) en el PC: temas, análisis, espectáculo, subescenas y audio.

La usa el servidor local de Mixlight (`webserver.py`) para la página `efectos/` (CLAUDE.md §19):

- ``GET  api/tracks?q=texto``      temas de la biblioteca con análisis (como mucho 200).
- ``GET  api/analysis/<id>``       rejilla, frases, energía por banda y secciones con su papel.
- ``GET  api/show/<id>``           archivo de efectos (se genera si no existe, sin guardarlo) +
                                   ``timeline``: lo que se dispara de verdad (subescenas desplegadas).
- ``PUT  api/show/<id>``           guarda el archivo (eventos, subescenas, trozos).
- ``POST api/show/<id>/regenerate`` lo rehace con el análisis y las reglas (sin guardar).
- ``GET/PUT api/scenes``           biblioteca de subescenas reutilizables.
- ``GET  api/audio/<id>``          el archivo de audio del tema (devuelve una ``Path``: el
                                   servidor lo sirve con peticiones por rangos).

`handle` devuelve ``(status, content_type, cuerpo)`` o ``None`` si la ruta no es suya.
"""

from __future__ import annotations

import json
import logging
import mimetypes
from pathlib import Path

from .analysis import analysis_to_dict
from .show import LightShow, Scene, SceneLibrary

log = logging.getLogger(__name__)

MAX_BODY = 4 * 1024 * 1024
AUDIO_EXT = {".mp3", ".wav", ".flac", ".aiff", ".aif", ".m4a", ".aac", ".ogg", ".opus", ".alac"}
JSON = "application/json; charset=utf-8"


def _json(status: int, data) -> tuple[int, str, bytes]:
    return status, JSON, json.dumps(data, ensure_ascii=False).encode("utf-8")


def _error(status: int, msg: str) -> tuple[int, str, bytes]:
    return _json(status, {"error": msg})


def show_payload(show: LightShow) -> dict:
    d = show.to_dict()
    d["timeline"] = [{"beat": e.beat, "label": e.label, "source": e.source, "fx": e.fx, "params": e.params}
                     for e in show.timeline() if e.fx]
    return d


def analysis_payload(a) -> dict:
    d = analysis_to_dict(a)
    d["sections"] = [{"start": s.start, "end": s.end, "role": s.role, "label": s.label, "tier": s.tier,
                      "name": s.name_es} for s in a.sections]
    d["changes"] = [{"beat": c.beat, "kind": c.kind} for c in a.changes]
    d["minidrops"] = [{"start": m.dip_start, "returns": m.returns} for m in a.minidrops]
    return d


def parse_show(track_id: str, body: bytes) -> LightShow:
    if body is None or len(body) > MAX_BODY:
        raise ValueError("archivo demasiado grande")
    data = json.loads(body.decode("utf-8"))
    if not isinstance(data, dict) or not isinstance(data.get("events", []), list):
        raise ValueError("formato no válido")
    data["track_id"] = track_id
    show = LightShow.from_dict(data)
    ids = {sc.id for sc in show.scenes}
    for c in show.clips:
        if c.scene not in ids:
            raise ValueError(f"el trozo usa una subescena que no existe: {c.scene}")
        if c.end <= c.start:
            raise ValueError("un trozo acaba antes de empezar")
    return show


def wav_clip(path: Path, start_s: float, length_s: float) -> bytes:
    """Trozo del audio en WAV de 16 bits (60 s como mucho). El mismo de `cloud/rkbx_cloud/clip.py`."""
    import io
    import soundfile as sf
    with sf.SoundFile(str(path)) as f:
        f.seek(min(f.frames, int(max(0.0, start_s) * f.samplerate)))
        data = f.read(int(max(0.0, min(length_s, 60.0)) * f.samplerate), dtype="int16", always_2d=True)[:, :2]
        rate = f.samplerate
    if not len(data):
        raise ValueError("ahí no hay audio")
    out = io.BytesIO()
    sf.write(out, data, rate, format="WAV", subtype="PCM_16")
    return out.getvalue()


class EditorApi:
    def __init__(self, manager, library):
        self.manager = manager
        self.library = library
        self.scenes = SceneLibrary(manager.store.dir)
        self._analysis: dict[str, object] = {}

    # ------------------------------------------------------------------
    def _track(self, track_id: str):
        return self.library.track(track_id) if self.library is not None else None

    def _analyze(self, track):
        if track.id not in self._analysis:
            self._analysis[track.id] = self.manager.analyze(track)
        return self._analysis[track.id]

    def tracks(self, query: str = "") -> list[dict]:
        q = query.strip().lower()
        out = []
        for t in sorted(self.library.all_tracks() if self.library is not None else [],
                       key=lambda t: (t.artist.lower(), t.title.lower())):
            if not t.analysis_path and not (t.path and self.manager.cfg.lights.audio_fallback):
                continue                    # sin análisis del programa ni audio que analizar
            if q and q not in f"{t.artist} {t.title}".lower():
                continue
            out.append({"id": t.id, "title": t.title, "artist": t.artist, "bpm": t.bpm,
                        "camelot": t.camelot_str if t.camelot else None, "duration_s": t.duration_s,
                        "has_show": self.manager.store.path(t.id).exists(), "has_audio": bool(t.path)})
            if len(out) >= 200:
                break
        return out

    # ------------------------------------------------------------------
    def handle(self, method: str, path: str, query: dict | None = None, body: bytes | None = None):
        query = query or {}
        from urllib.parse import unquote
        # Cada trozo decodificado: los ids de Serato llevan «:» (llega como %3A)
        parts = [unquote(p) for p in path.strip("/").split("/") if p]
        if parts[:1] == ["api"]:
            parts = parts[1:]
        if not parts:
            return None
        head, rest = parts[0], parts[1:]
        try:
            if head == "tracks" and method == "GET" and not rest:
                q = query.get("q", "")
                return _json(200, self.tracks(q[0] if isinstance(q, list) else q))
            if head == "scenes" and not rest:
                if method == "GET":
                    return _json(200, {"scenes": [sc.to_dict() for sc in self.scenes.load()]})
                if method == "PUT":
                    data = json.loads((body or b"{}").decode("utf-8"))
                    scenes = [Scene.from_dict(d) for d in data.get("scenes") or [] if d.get("id")]
                    self.scenes.save(scenes)
                    return _json(200, {"ok": True, "count": len(scenes)})
            if head == "sessions" and method == "GET" and not rest:
                return _json(200, self.sessions())
            if head == "session" and method == "GET" and rest:
                return self._session(rest[0], rest[1:], query)
            if head in ("analysis", "show", "audio") and rest:
                track = self._track(rest[0])
                if track is None:
                    return _error(404, "No existe ese tema")
                if head == "analysis" and method == "GET" and len(rest) == 1:
                    a = self._analyze(track)
                    if a is None:
                        return _error(404, "El tema no tiene análisis de Rekordbox")
                    d = analysis_payload(a)
                    d.update(id=track.id, title=track.title, artist=track.artist, bpm=track.bpm,
                             duration_s=track.duration_s)
                    return _json(200, d)
                if head == "show":
                    return self._show(method, track, rest[1:], body)
                if head == "audio" and method == "GET" and len(rest) == 1:
                    p = Path(track.path) if track.path else None
                    if p is None or p.suffix.lower() not in AUDIO_EXT or not p.is_file():
                        return _error(404, "No se encuentra el archivo de audio del tema")
                    return 200, mimetypes.guess_type(p.name)[0] or "application/octet-stream", p
        except (ValueError, KeyError, TypeError) as exc:
            return _error(400, f"Datos no válidos: {exc}")
        return None

    # --- sesiones grabadas con luces (vista previa) --------------------------------------------
    def _history_dir(self) -> Path:
        cfg = self.manager.cfg
        return Path(cfg.resolve_path(cfg.history.dir))

    def _session_files(self, sid: str) -> tuple[Path, Path] | None:
        if sid == "demo":
            from .demo_session import cache_dir
            folder = Path(cache_dir(self.manager.cfg))
            s, m = folder / "session.json", folder / "session.mix.json"
            return (s, m) if s.is_file() and m.is_file() else None
        if not sid.startswith("session-") or "/" in sid or "\\" in sid or ".." in sid:
            return None
        s = self._history_dir() / f"{sid}.json"
        if not s.is_file():
            return None
        try:
            data = json.loads(s.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        m = s.with_name(data.get("mixer_file") or f"{sid}.mix.json")
        return (s, m) if m.is_file() and m.parent == s.parent else None

    def sessions(self) -> list[dict]:
        """Sesiones que se pueden ver con luces: las grabadas con Mixlight (bloque «lights») y la de
        ejemplo descargada (acceso limitado)."""
        from rkbx_practice.history.recorder import list_sessions
        out = []
        files = [("demo", self._session_files("demo"))] if self._session_files("demo") else []
        files += [(p.stem, self._session_files(p.stem)) for p in list_sessions(self._history_dir())[:100]]
        for sid, pair in files:
            if pair is None:
                continue
            try:
                mix = json.loads(pair[1].read_text(encoding="utf-8"))
                data = json.loads(pair[0].read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if not (mix.get("lights") or {}).get("tracks"):
                continue
            audio = (data.get("audio") or {}).get("file")
            out.append({"id": sid, "title": "Sesión de ejemplo" if sid == "demo" else data.get("source") or sid,
                        "started_at": data.get("started_at"), "has_audio": bool(audio) and sid != "demo"})
        return out

    def _session(self, sid: str, rest: list[str], query: dict):
        pair = self._session_files(sid)
        if pair is None:
            return _error(404, "No existe esa sesión")
        data = json.loads(pair[0].read_text(encoding="utf-8"))
        audio = (data.get("audio") or {}).get("file")
        apath = pair[0].with_name(audio) if audio and sid != "demo" else None
        if rest == ["clip"]:                    # el tramo elegido, en WAV, para hacer el vídeo en el navegador
            if apath is None or not apath.is_file() or apath.parent != pair[0].parent:
                return _error(404, "La sesión no tiene audio")
            one = lambda k, d: float((query.get(k) or [d])[0])
            return 200, "audio/wav", wav_clip(apath, one("start", 0), one("length", 15))
        if rest == ["audio"]:
            if apath is None or not apath.is_file() or apath.parent != pair[0].parent:
                return _error(404, "La sesión no tiene audio")
            return 200, mimetypes.guess_type(apath.name)[0] or "audio/flac", apath
        if rest:
            return None
        mix = json.loads(pair[1].read_text(encoding="utf-8"))
        return _json(200, {"session": data, "mix": mix,
                           "audio_url": f"../api/session/{sid}/audio" if apath is not None and apath.is_file() else None})

    def _fill_levels(self, track, show: LightShow) -> None:
        """Efectos que siguen el tema (melodía, golpes, redoble) puestos a mano: su dibujo sale del análisis."""
        from .patterns import PATTERN_FX
        from .show import fill_levels
        if not any(e.fx in PATTERN_FX and not e.params.get("levels") for e in show.events):
            return
        analysis = self._analyze(track)
        if analysis is not None:
            show.events = fill_levels(sorted(show.events, key=lambda e: e.beat), analysis)

    def _show(self, method: str, track, rest: list[str], body: bytes | None):
        if method == "GET" and not rest:
            old = self.manager.store.load(track.id)
            if old is None and getattr(self.manager.cfg.lights, "share_between_programs", False):
                try:                            # el del mismo tema hecho en otro programa (Rekordbox…)
                    old = self.manager.from_other_program(track, save=False, files_only=True)
                except Exception:  # noqa: BLE001
                    old = None
            show = old
            if show is None or show.stale(self.manager.cfg.lights.mode):
                show = self.manager.generate(track, self._analyze(track))
                if show is not None:
                    show.keep_manual_from(old)     # a mano y subescenas se conservan
            if show is None:
                return _error(404, "No se pudo preparar el espectáculo (sin análisis de Rekordbox)")
            return _json(200, show_payload(show))
        if method == "PUT" and not rest:
            show = parse_show(track.id, body)
            show.title = show.title or track.display
            self._fill_levels(track, show)
            self.manager.save(show)
            return _json(200, show_payload(show))
        if method == "POST" and rest == ["regenerate"]:
            show = self.manager.generate(track, self._analyze(track))
            if show is not None:
                show.keep_manual_from(self.manager.store.load(track.id))
            if show is None:
                return _error(404, "No se pudo preparar el espectáculo (sin análisis de Rekordbox)")
            return _json(200, show_payload(show))
        return None
