"""Demo «pon luces a tu sesión» (``/mixlight/prueba/``): quien tiene cuenta sube la grabación de una sesión y
el servidor le genera el archivo de luces, que ve en el escenario 3D de la vista previa con su audio.

Pedido del usuario (22 diciembre 2026), para captar posibles clientes: hace falta registrarse y confirmar el
correo, pero no tener la app ni un programa de DJ.

- El navegador sube el audio directo al almacenamiento (URL firmada; con R2 el bucket necesita CORS:
  ``python -m rkbx_cloud storage-cors``).
- El análisis va de uno en uno en un hilo, y cada uno en un **proceso aparte** (``rkbx_lights.set_show``) sin
  las variables del servidor: un archivo dañado no lo tumba y la memoria se devuelve al acabar.
- Privado: solo lo ve su dueño. De una grabación larga se usan los últimos
  ``light_demo_minutes`` y el original se borra al analizarla. Audio y luces se borran a las ``light_demo_hours``.

API: ``GET/POST /mixlight/api/light-demos``, ``POST …/<id>/complete``, ``DELETE …/<id>``, ``GET …/<id>/file``.
"""

from __future__ import annotations

import json
import logging
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
from datetime import datetime, timedelta
from html import escape
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from sqlalchemy import func, select, update

from . import i18n, seo
from .db import LightDemo, User, aware, utcnow
from .service import ServiceError
from .settings import Settings
from .storage import Storage

log = logging.getLogger(__name__)

WEB = Path(__file__).with_name("web")
BASE = "/mixlight"
PAGE = BASE + "/prueba/"
API = BASE + "/api/light-demos"
PREFIX = "luz-"                              # id de una prueba en la vista previa: luz-<id>
WINDOW_DAYS = 30                             # el límite por cuenta cuenta lo de estos días
MAX_TRIES_DAY = 12                           # subidas empezadas en un día (aunque fallen)
TIMEOUT_S = 15 * 60
UPLOAD_START_S = 15 * 60                     # la subida tiene que empezar en este tiempo
CLEANUP_EVERY_S = 5 * 60
ACTIVE = ("uploading", "queued", "working")
GONE = ("expired", "deleted")
# extensión → tipo (los que abren tanto los navegadores como libsndfile)
TYPES = {"wav": "audio/wav", "flac": "audio/flac", "mp3": "audio/mpeg", "ogg": "audio/ogg"}
ERRORS = {
    "unreadable": "No hemos podido leer el audio. Prueba a exportarlo otra vez en WAV, FLAC o MP3.",
    "too_short": "La grabación es demasiado corta: hacen falta al menos 30 segundos.",
    "no_beat": "No hemos encontrado un ritmo claro en la grabación.",
    "failed": "El análisis ha fallado. Vuelve a intentarlo o escríbenos.",
}


def looks_like_audio(head: bytes, ext: str) -> bool:
    if ext == "wav":
        return head[:4] in (b"RIFF", b"RF64") and head[8:12] == b"WAVE"
    if ext == "flac":
        return head[:4] == b"fLaC" or head[:3] == b"ID3"
    if ext == "ogg":
        return head[:4] == b"OggS"
    return head[:3] == b"ID3" or (len(head) > 1 and head[0] == 0xFF and head[1] & 0xE0 == 0xE0)


def folder(d: LightDemo) -> str:
    return f"u/{d.user_id}/luces/{d.id}/"


def forget(storage: Storage, d: LightDemo, status: str) -> None:
    """Borra audio, luces y nombre; la fila se queda para el límite y las métricas."""
    storage.delete_prefix(folder(d))
    d.status, d.name, d.summary, d.result = status, "", None, None


def expires(s: Settings, d: LightDemo) -> datetime:
    """Cuándo se borra (`created_at` pasa a ser la hora en que acabó la subida)."""
    return aware(d.created_at) + timedelta(hours=s.light_demo_hours)


def cleanup(s: Settings, db, storage: Storage, now: datetime | None = None) -> int:
    now = now or utcnow()
    n = 0
    for d in db.scalars(select(LightDemo).where(LightDemo.status.not_in(GONE))).all():
        if now >= expires(s, d):
            forget(storage, d, "expired")
            n += 1
    db.flush()
    return n


def used(db, user: User, now: datetime | None = None) -> int:
    since = (now or utcnow()) - timedelta(days=WINDOW_DAYS)
    return db.scalar(select(func.count()).select_from(LightDemo).where(
        LightDemo.user_id == user.id, LightDemo.created_at >= since,
        LightDemo.generated.is_(True) | LightDemo.status.in_(("queued", "working")))) or 0


def rows(s: Settings, db, user: User) -> list[LightDemo]:
    now = utcnow()
    return [d for d in db.scalars(select(LightDemo).where(LightDemo.user_id == user.id, LightDemo.status.not_in(GONE))
                                  .order_by(LightDemo.created_at.desc())).all() if now < expires(s, d)]


def public(s: Settings, d: LightDemo) -> dict:
    return {"id": d.id, "name": d.name, "status": d.status, "mode": d.mode, "size": d.size,
            "error": i18n.t(ERRORS.get(d.error, ERRORS["failed"])) if d.status == "error" else None,
            "created_at": aware(d.created_at).isoformat(), "summary": d.summary,
            "expires_at": expires(s, d).isoformat(),
            "preview": f"{PREFIX}{d.id}"}


def export(s: Settings, db, user: User) -> list[dict]:
    return [{"name": d.name, "created_at": aware(d.created_at).isoformat(), "status": d.status,
             "summary": d.summary} for d in rows(s, db, user)]


# ------------------------------------------------------------ vista previa
def preview_list(s: Settings, db, user: User | None) -> list[dict]:
    if user is None:
        return []
    return [{"id": PREFIX + d.id, "title": d.name, "started_at": aware(d.created_at).isoformat(),
             "duration_s": (d.summary or {}).get("duration_s"), "has_audio": True, "own": True}
            for d in rows(s, db, user) if d.status == "ready"]


def preview_session(s: Settings, db, storage: Storage, user: User | None, sid: str) -> dict:
    d = db.get(LightDemo, sid[len(PREFIX):])
    if d is None or user is None or d.user_id != user.id or d.status != "ready" or utcnow() >= expires(s, d):
        raise ServiceError(404, "No existe")
    mix = json.loads(d.result)["mix"]
    at = aware(d.created_at).isoformat()
    mix["started_at"] = at
    mix["initial"][0]["title"] = d.name
    return {"session": {"started_at": at, "tracks": [], "transitions": [],
                        "audio": {"started_at": at, "duration_s": mix["samples"][-1][0]}},
            "mix": mix, "own": True,
            "audio_url": storage.download_url(d.key, s.audio_url_ttl_s, d.content_type)}


# ------------------------------------------------------------ análisis
class Worker:
    """Un hilo que analiza las pruebas en cola, de una en una."""

    def __init__(self, s: Settings, Session_, storage: Storage):
        self.s, self.Session_, self.storage = s, Session_, storage
        self._lock = threading.Lock()
        self._running = False

    def resume(self) -> None:
        with self.Session_() as db:
            db.execute(update(LightDemo).where(LightDemo.status == "working").values(status="queued"))
            db.commit()
        self.wake()

    def wake(self) -> None:
        with self._lock:
            if not self._running:
                self._running = True
                threading.Thread(target=self._loop, name="light-demos", daemon=True).start()

    def _next(self) -> str | None:
        with self.Session_() as db:
            while (did := db.scalar(select(LightDemo.id).where(LightDemo.status == "queued")
                                    .order_by(LightDemo.created_at).limit(1))) is not None:
                got = db.execute(update(LightDemo).where(LightDemo.id == did, LightDemo.status == "queued")
                                 .values(status="working"))
                db.commit()
                if got.rowcount:                  # 0: la borraron justo ahora
                    return did
            return None

    def _loop(self) -> None:
        while True:
            try:
                with self._lock:                 # mirar la cola y apagarse, sin que se cuele un wake() en medio
                    did = self._next()
                    if did is None:
                        self._running = False
                        return
            except Exception:  # noqa: BLE001
                log.exception("Cola de la demo de luces")
                with self._lock:
                    self._running = False
                return
            try:
                self._run(did)
            except Exception:  # noqa: BLE001
                log.exception("Demo de luces %s", did)
                try:
                    self._finish(did, None, "failed")
                except Exception:  # noqa: BLE001
                    log.exception("Demo de luces %s: no se pudo guardar el error", did)

    def _run(self, did: str) -> None:
        with self.Session_() as db:
            d = db.get(LightDemo, did)
            key, mode = d.key, d.mode
        with tempfile.TemporaryDirectory(prefix="luces-") as tmp:
            src, dst = Path(tmp) / Path(key).name, Path(tmp) / "out.json"
            cut = Path(tmp) / "recorte.flac"
            self.storage.copy_to(key, src)
            # Sin claves ni contraseñas del servidor: el proceso abre archivos de desconocidos
            env = {k: v for k, v in os.environ.items() if k in ("PATH", "SYSTEMROOT", "TEMP", "TMP", "LANG")}
            env.update(PYTHONPATH=self.s.lights_src_dir, PYTHONIOENCODING="utf-8", OMP_NUM_THREADS="1",
                       OPENBLAS_NUM_THREADS="1", RKBX_ADDONS="none")
            try:
                res = subprocess.run([sys.executable, "-m", "rkbx_lights.set_show", str(src), str(dst), "--mode", mode,
                                      "--max-seconds", str(self.s.light_demo_minutes * 60), "--trimmed", str(cut)],
                                     cwd=tmp, env=env, capture_output=True, timeout=TIMEOUT_S,
                                     creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            except subprocess.TimeoutExpired:
                log.warning("Demo de luces %s: más de %s s", did, TIMEOUT_S)
                return self._finish(did, None, "failed")
            out = json.loads(dst.read_text(encoding="utf-8")) if dst.is_file() else {}
            if res.returncode != 0 or "mix" not in out:
                log.warning("Demo de luces %s: %s", did, res.stderr.decode(errors="replace")[-500:])
                return self._finish(did, None, out.get("error") or "failed")
            self._finish(did, out, None, cut if out["summary"]["truncated"] else None)

    def _finish(self, did: str, out: dict | None, error: str | None, cut: Path | None = None) -> None:
        with self.Session_() as db:
            d = db.get(LightDemo, did)
            if d is None or d.status != "working":           # la borró mientras se analizaba
                return
            if out is None:
                d.status, d.error = "error", error
                self.storage.delete_prefix(folder(d))
            else:
                if cut is not None:                          # solo se guarda el trozo usado, no la grabación entera
                    old, key = d.key, f"{folder(d)}recorte.flac"
                    self.storage.put_file(key, cut, TYPES["flac"])
                    db.refresh(d)
                    if d.status != "working":                # la borró mientras se guardaba
                        self.storage.delete_prefix(folder(d))
                        return
                    self.storage.delete(old)
                    d.key, d.content_type, d.size = key, TYPES["flac"], cut.stat().st_size
                d.status, d.generated, d.summary = "ready", True, out["summary"]
                d.result = json.dumps({"mix": out["mix"], "show": out["show"]}, ensure_ascii=False,
                                      separators=(",", ":"))
            db.commit()


def start_cleanup(s: Settings, Session_, storage: Storage) -> None:
    """Borra lo caducado cada pocos minutos (la limpieza general pasa cada varias horas)."""
    def loop():
        while True:
            try:
                with Session_() as db:
                    if cleanup(s, db, storage):
                        db.commit()
            except Exception:  # noqa: BLE001
                log.exception("Limpieza de la demo de luces")
            time.sleep(CLEANUP_EVERY_S)
    threading.Thread(target=loop, name="light-demos-cleanup", daemon=True).start()


# ------------------------------------------------------------ rutas
def register(app: FastAPI, auth, require_confirmed) -> None:
    s: Settings = app.state.settings
    Session_ = app.state.sessionmaker
    store: Storage = app.state.storage
    worker = app.state.light_demos = Worker(s, Session_, store)

    def api(data, status: int = 200) -> JSONResponse:
        return JSONResponse(data, status_code=status,
                            headers={"Cache-Control": "no-store", "X-Robots-Tag": "noindex, nofollow"})

    def own(db, user: User, did: str) -> LightDemo:
        d = db.get(LightDemo, did)
        if d is None or d.user_id != user.id or d.status in GONE or utcnow() >= expires(s, d):
            raise ServiceError(404, "No existe")
        return d

    @app.get(BASE + "/prueba", include_in_schema=False)
    def demo_noslash():
        return RedirectResponse(i18n.prefix() + PAGE, status_code=301)

    @app.get(PAGE, response_class=HTMLResponse)
    def demo_page(request: Request):
        from .mixlight import ICON_LINKS, top_bar
        html = i18n.translate_html((WEB / "mixlight_try.html").read_text(encoding="utf-8"),
                                   i18n.load_pairs(WEB / "i18n" / "mixlight_try.en.json"))
        html = html.replace("{{TOP}}", top_bar(i18n.prefix() + request.url.path, s.brand_name))
        html = html.replace("</head>", ICON_LINKS + i18n.LOGOUT + "</head>", 1)
        html = seo.tag(html, s, PAGE)
        resp = HTMLResponse(html.replace("{{BRAND}}", escape(s.brand_name)))
        resp.headers["Content-Language"] = i18n.current()
        return resp

    @app.get(API)
    def demo_list(request: Request):
        with Session_() as db:
            user = auth(request, db, required=False)
            out = {"logged_in": user is not None, "minutes": s.light_demo_minutes, "max_bytes": s.light_demo_max_bytes,
                   "hours": s.light_demo_hours, "max": s.light_demo_max, "window_days": WINDOW_DAYS,
                   "types": sorted(TYPES), "demos": []}
            if user is not None:
                out.update(email=user.email, email_confirmed=user.email_confirmed_at is not None,
                           left=max(0, s.light_demo_max - used(db, user)),
                           demos=[public(s, d) for d in rows(s, db, user) if d.status != "uploading"])
            return api(out)

    @app.post(API)
    async def demo_begin(request: Request):
        try:
            data = await request.json()
        except ValueError:
            data = None
        if not isinstance(data, dict):
            raise ServiceError(400, "JSON no válido")
        filename = re.sub(r"[\x00-\x1f\x7f]", "", str(data.get("name") or "")).replace("\\", "/").split("/")[-1].strip()
        stem, _, ext = filename.rpartition(".")
        ext = ext.lower()
        if not stem or ext not in TYPES:
            raise ServiceError(400, "Formato no admitido. Sube la sesión en WAV, FLAC, MP3 u OGG.")
        size = data.get("size")
        if not isinstance(size, int) or isinstance(size, bool) or size <= 0:
            raise ServiceError(400, "Tamaño de archivo no válido")
        if size > s.light_demo_max_bytes:
            raise ServiceError(413, "El archivo ocupa demasiado (máximo {gb} GB). Prueba en FLAC o MP3.",
                               params={"gb": f"{s.light_demo_max_bytes / 1e9:g}"})
        mode = "ambiente" if data.get("mode") == "ambiente" else "energia"
        with Session_() as db:
            user = auth(request, db)
            require_confirmed(user)
            for d in rows(s, db, user):                       # subidas a medias: se sustituyen
                if d.status == "uploading":
                    forget(store, d, "expired")
            db.flush()
            if used(db, user) >= s.light_demo_max:
                raise ServiceError(409, "Ya has probado {n} sesiones en los últimos {days} días.", code="demo_limit",
                                   params={"n": s.light_demo_max, "days": WINDOW_DAYS})
            today = db.scalar(select(func.count()).select_from(LightDemo).where(
                LightDemo.user_id == user.id, LightDemo.created_at >= utcnow() - timedelta(days=1))) or 0
            if today >= MAX_TRIES_DAY:
                raise ServiceError(429, "Demasiados intentos. Espera un poco.")
            d = LightDemo(user_id=user.id, name=stem[:160], mode=mode, key="", content_type=TYPES[ext], size=size)
            db.add(d)
            db.flush()
            d.key = f"{folder(d)}audio.{ext}"
            db.commit()
            return api({"id": d.id, "upload": store.upload_target(d.key, d.content_type, size, UPLOAD_START_S)}, 201)

    @app.post(API + "/{did}/complete")
    def demo_complete(request: Request, did: str):
        with Session_() as db:
            user = auth(request, db)
            late = db.get(LightDemo, did)
            if late is not None and late.user_id == user.id and late.status in GONE:
                store.delete_prefix(folder(late))            # la subida acabó después de caducar
            d = own(db, user, did)
            if d.status == "uploading":
                if store.size(d.key) != d.size:
                    raise ServiceError(409, "La subida no ha terminado. Vuelve a intentarlo.")
                d.created_at = utcnow()                      # el plazo cuenta desde que está guardada
                if looks_like_audio(store.read(d.key, 0, 15), d.key.rpartition(".")[2]):
                    d.status = "queued"
                else:
                    store.delete_prefix(folder(d))
                    d.status, d.error = "error", "unreadable"
                db.commit()
                worker.wake()
            return api(public(s, d))

    @app.delete(API + "/{did}")
    def demo_delete(request: Request, did: str):
        with Session_() as db:
            user = auth(request, db)
            forget(store, own(db, user, did), "deleted")
            db.commit()
            return api({"ok": True})

    @app.get(API + "/{did}/file")
    def demo_file(request: Request, did: str):
        """El archivo de luces, con el mismo formato que los de la app (un evento por beat)."""
        with Session_() as db:
            d = own(db, auth(request, db), did)
            if d.status != "ready":
                raise ServiceError(404, "No existe")
            show = json.loads(d.result)["show"] | {"track_id": d.id, "title": d.name}
        return Response(json.dumps(show, ensure_ascii=False, indent=2), media_type="application/json",
                        headers={"Content-Disposition": f'attachment; filename="mixlight-{did[:8]}.json"',
                                 "Cache-Control": "no-store"})
