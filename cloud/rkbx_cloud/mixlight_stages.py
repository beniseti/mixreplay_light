"""Escenarios creados en la web (``/mixlight/escenario/``): guardar, compartir con un enlace y enviárselos
al equipo de Mixlight. Pedido del usuario (22 diciembre 2026).

- Tocar el escenario no pide cuenta; **guardarlo sí** (correo confirmado), como la demo de luces.
- El enlace (``/mixlight/e/<id>``) lo ve cualquiera que lo tenga, sin cuenta; quien lo abre toca una copia.
- La imagen de la vista previa en redes la hace el navegador al guardar (JPEG) y va en el almacenamiento,
  en la carpeta del usuario: se borra con el escenario o con la cuenta.
- «Enviar a Mixlight» avisa por correo a soporte. El panel (Escenarios) los enseña todos, para poder
  quitar los que no deban estar.

API: ``GET/POST /mixlight/api/stages``, ``GET/PUT/DELETE …/<id>``, ``GET /api/v1/admin/stages``,
``DELETE /api/v1/admin/stages/<id>``.
"""

from __future__ import annotations

import base64
import binascii
import json
import logging
import math
import re
import secrets
import tempfile
from html import escape
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, RedirectResponse, Response
from sqlalchemy import func, select, update

from . import i18n, mail
from .db import SharedStage, User, aware, utcnow
from .security import RateLimiter
from .service import ServiceError
from .settings import Settings
from .shop_pricing import MOUNTS
from .storage import Storage

log = logging.getLogger(__name__)

BASE = "/mixlight"
API = BASE + "/api/stages"
MAX_PER_USER = 20
MAX_BODY = 1_200_000
MAX_IMAGE = 700_000
MAX_OBJECTS = 160
ID_RE = re.compile(r"^[A-Za-z0-9_-]{8,24}$")
OBJECT_KINDS = {"booth", "speaker", "platform", "stairs", "truss", "tree", "pine", "plant", "shelf", "bed",
                "poster", "stack", "net", "totem", "person",
                # temporada: Navidad y Halloween (web/seasonal.js)
                "xmastree", "gift", "snowman", "candycane", "stall", "sleigh", "reindeer", "santa", "bulbs",
                "house", "pumpkin", "tomb", "ghost", "skeleton", "deadtree", "fence", "cobweb", "cauldron"}   # layout.js OBJECT_SIZE
# Personas (web/people.js): ropa o disfraz y postura.
OUTFITS = {"casual", "rave", "jumper", "elf", "reindeer", "gift", "tree", "santa", "melchor", "gaspar", "baltasar",
           "witch", "vampire", "mummy", "pumpkin", "zombie", "devil", "reaper", "sheet", "jack"}
POSES = {"groove", "up", "one", "jump", "drink", "phone", "stand", "ahead", "dj", "offer"}
_CONTROL = re.compile(r"[\x00-\x1f\x7f\u200b-\u200f\u2028-\u202e\u2066-\u2069]")
BAD = "El escenario no es válido"


# ------------------------------------------------------------ montaje
def _num(src: dict, dst: dict, key: str, lo: float, hi: float) -> None:
    """Copia el número si está (y es un número de verdad), dentro de sus límites."""
    v = src.get(key)
    if v is None:
        return
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
        raise ServiceError(400, BAD)
    dst[key] = min(hi, max(lo, v))


def _int(src: dict, key: str, lo: int, hi: int, default: int) -> int:
    v = src.get(key, default)
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
        raise ServiceError(400, BAD)
    return int(min(hi, max(lo, v)))


def _list(data: dict, key: str, most: int) -> list[dict]:
    v = data.get(key) or []
    if not isinstance(v, list) or len(v) > most or not all(isinstance(x, dict) for x in v):
        raise ServiceError(400, BAD)
    return v


def text(value, most: int) -> str:
    return _CONTROL.sub(" ", str(value or "")).strip()[:most]


def clean_layout(data, cat: dict) -> dict:
    """Montaje nuevo con solo los campos que dibuja la web. Lo demás (direcciones y nombres de red de las
    placas de un montaje de casa, claves desconocidas) no se guarda: el enlace lo ve cualquiera."""
    if not isinstance(data, dict) or not isinstance(data.get("strips"), list):       # [] vale: solo la sala
        raise ServiceError(400, BAD)
    lim, shapes = cat["limits"], {x["id"] for x in cat["shapes"]}
    room = data.get("stage") or {}
    if not isinstance(room, dict):
        raise ServiceError(400, BAD)
    stage: dict = {}
    _num(room, stage, "width_m", 0.5, 100)
    _num(room, stage, "depth_m", 0.5, 100)
    _num(room, stage, "height_m", 0.5, 30)
    if room.get("look") in ("outdoor", "room", "snow", "halloween"):
        stage["look"] = room["look"]
    if isinstance(room.get("crowd"), dict):
        crowd: dict = {}
        _num(room["crowd"], crowd, "x", 0, 1)
        _num(room["crowd"], crowd, "y", 0, 1)
        if len(crowd) == 2:
            stage["crowd"] = crowd
    controllers = []
    for i, c in enumerate(_list(data, "controllers", lim["boards"])):
        out = {"name": text(c.get("name"), 40) or f"Placa {i + 1}"}
        _num(c, out, "x", 0, 1)
        _num(c, out, "y", 0, 1)
        _num(c, out, "z", 0, 20)                    # colgada en la pared o en el techo (solo la web)
        controllers.append(out)
    controllers = controllers or [{"name": "Placa 1"}]
    strips = []
    for s in _list(data, "strips", lim["strips"]):
        leds = _int(s, "leds", 1, lim["pixels_per_strip"], 14)
        out = {"leds": leds, "segments": _int(s, "segments", 1, min(lim["segments_per_strip"], leds), 1),
               "controller": _int(s, "controller", 0, len(controllers) - 1, 0), "reverse": s.get("reverse") is True,
               "shape": s.get("shape") if s.get("shape") in shapes else "line"}
        for key, lo, hi in (("x", 0, 1), ("y", 0, 1), ("angle", -3600, 3600), ("length_cm", 1, 10000),
                            ("gap_cm", 0, 1000), ("bend", -360, 360), ("split", 0.05, 0.95), ("ratio", 0.1, 10),
                            ("z", 0, 20)):
            _num(s, out, key, lo, hi)
        if s.get("upright") is True:
            out["upright"] = True
        if s.get("mount") in tuple(MOUNTS):
            out["mount"] = s["mount"]
        if out["shape"] == "text":
            out["text"] = text(s.get("text"), 16)
        if s.get("pin") in cat["pins"]["safe"]:
            out["pin"] = s["pin"]
        strips.append(out)
    objects = []
    for o in _list(data, "objects", MAX_OBJECTS):
        if o.get("kind") not in OBJECT_KINDS:
            raise ServiceError(400, BAD)
        out = {"kind": o["kind"]}
        for key, lo, hi in (("x", 0, 1), ("y", 0, 1), ("angle", -3600, 3600), ("width_m", 0.02, 60),
                            ("depth_m", 0.02, 60), ("height_m", 0.02, 30), ("z", 0, 20)):
            _num(o, out, key, lo, hi)
        if o["kind"] == "person":
            out["look"] = _int(o, "look", 0, 9999, 0)
            for key, known in (("outfit", OUTFITS), ("pose", POSES)):
                if o.get(key) in known:
                    out[key] = o[key]
        objects.append(out)
    return {"strips": strips, "stage": stage, "controllers": controllers, "objects": objects}


def decode_image(value) -> bytes | None:
    """JPEG en base64 (``data:image/jpeg;base64,…``) → bytes; None si no viene."""
    if not value:
        return None
    head, _, b64 = str(value).partition(",")
    try:
        raw = base64.b64decode(b64, validate=True) if head == "data:image/jpeg;base64" else b""
    except (binascii.Error, ValueError):
        raw = b""
    if not raw.startswith(b"\xff\xd8\xff") or len(raw) > MAX_IMAGE:
        raise ServiceError(400, "La imagen no es válida")
    return raw


# ------------------------------------------------------------ consultas
def image_key(st: SharedStage) -> str:
    return f"u/{st.user_id}/escenarios/{st.id}.jpg"


def share_url(s: Settings, st: SharedStage) -> str:
    return f"{s.base_url.rstrip('/')}{BASE}/e/{st.id}"


def image_url(s: Settings, st: SharedStage) -> str | None:
    if not st.has_image:
        return None
    return f"{s.base_url.rstrip('/')}{BASE}/e/{st.id}.jpg?v={int(aware(st.updated_at).timestamp())}"


def find(db, sid: str) -> SharedStage | None:
    return db.get(SharedStage, sid) if ID_RE.match(sid or "") else None


def summary(s: Settings, st: SharedStage) -> dict:
    return {"id": st.id, "name": st.name, "url": share_url(s, st), "image": image_url(s, st), "views": st.views,
            "sent": st.sent_at is not None, "updated_at": aware(st.updated_at).isoformat()}


def export(s: Settings, db, user: User) -> list[dict]:
    return [summary(s, st) | {"message": st.message, "layout": json.loads(st.layout)}
            for st in db.scalars(select(SharedStage).where(SharedStage.user_id == user.id)).all()]


def og_tags(s: Settings, db, sid: str) -> str:
    """Título, texto e imagen con que las redes enseñan el enlace."""
    st = find(db, sid)
    if st is None:
        return ""
    desc = "A light show stage designed with Mixlight. Open it in 3D and make your own." if i18n.is_en() \
        else "Un escenario de luces hecho con Mixlight. Ábrelo en 3D y haz el tuyo."
    tags = [("og:type", "website"), ("og:site_name", "Mixlight"), ("og:title", f"{st.name} · Mixlight"),
            ("og:description", desc), ("og:url", share_url(s, st))]
    if image := image_url(s, st):
        tags += [("og:image", image), ("og:image:width", "1200"), ("og:image:height", "630")]
    out = "".join(f'<meta property="{k}" content="{escape(v)}">\n' for k, v in tags)
    return out + f'<meta name="twitter:card" content="{"summary_large_image" if st.has_image else "summary"}">\n'


# ------------------------------------------------------------ rutas
def register(app: FastAPI, auth, require_confirmed, catalog) -> None:
    s: Settings = app.state.settings
    Session_ = app.state.sessionmaker
    store: Storage = app.state.storage
    limiter = RateLimiter()

    def api(data, status: int = 200) -> JSONResponse:
        return JSONResponse(data, status_code=status,
                            headers={"Cache-Control": "no-store", "X-Robots-Tag": "noindex, nofollow"})

    def limit(bucket: str, user: User, n: int, per_s: float) -> None:
        if not limiter.allow(bucket, user.id, n, per_s):
            raise ServiceError(429, "Demasiados intentos. Espera un poco.")

    async def body(request: Request) -> dict:
        raw = b""
        async for chunk in request.stream():
            raw += chunk
            if len(raw) > MAX_BODY:
                raise ServiceError(413, "El montaje es demasiado grande")
        try:
            data = json.loads(raw or b"{}")
        except (ValueError, RecursionError):
            raise ServiceError(400, "JSON no válido")
        if not isinstance(data, dict):
            raise ServiceError(400, "JSON no válido")
        return data

    def own(db, user: User, sid: str) -> SharedStage:
        st = find(db, sid)
        if st is None or st.user_id != user.id:
            raise ServiceError(404, "No existe")
        return st

    def drop(db, st: SharedStage) -> None:
        store.delete(image_key(st))
        db.delete(st)
        db.commit()

    def save(db, user: User, st: SharedStage, data: dict) -> dict:
        name = text(data.get("name"), 60)
        if not name:
            raise ServiceError(400, "Ponle un nombre al escenario")
        layout, image = clean_layout(data.get("layout"), catalog()), decode_image(data.get("image"))
        send = data.get("send") is True
        if send:
            limit("stage_send", user, 10, 86400)
        st.name, st.layout, st.updated_at = name, json.dumps(layout, ensure_ascii=False), utcnow()
        if image is not None:
            with tempfile.TemporaryDirectory(prefix="escenario-") as tmp:
                f = Path(tmp) / "a.jpg"
                f.write_bytes(image)
                store.put_file(image_key(st), f, "image/jpeg")
        elif st.has_image:                       # la que había es del montaje anterior
            store.delete(image_key(st))
        st.has_image = image is not None
        if send:
            st.message, st.sent_at = text_block(data.get("message")), utcnow()
        db.commit()
        if send:
            ok = mail.send(s, s.support_email, f"[Mixlight] Escenario de un usuario: {st.name}",
                           f"{user.email} te ha enviado su escenario «{st.name}».\n\n{share_url(s, st)}\n\n"
                           f"Mensaje:\n{st.message or '—'}\n\nTodos: {s.base_url}/admin#stages")
            if not ok:                           # se ve igualmente en el panel
                log.warning("Escenario %s: no se pudo avisar por correo", st.id)
        return summary(s, st)

    @app.get(API)
    def stages_list(request: Request):
        with Session_() as db:
            user = auth(request, db, required=False)
            out = {"logged_in": user is not None, "max": MAX_PER_USER, "stages": []}
            if user is not None:
                rows = db.scalars(select(SharedStage).where(SharedStage.user_id == user.id)
                                  .order_by(SharedStage.updated_at.desc())).all()
                out.update(email=user.email, email_confirmed=user.email_confirmed_at is not None,
                           stages=[summary(s, st) for st in rows])
            return api(out)

    @app.post(API)
    async def stages_new(request: Request):
        with Session_() as db:                   # antes de leer el cuerpo: quién es
            user = auth(request, db)
            require_confirmed(user)
            limit("stage_save", user, 60, 3600)
            data = await body(request)
            n = db.scalar(select(func.count()).select_from(SharedStage).where(SharedStage.user_id == user.id)) or 0
            if n >= MAX_PER_USER:
                raise ServiceError(409, "Ya tienes {n} escenarios guardados. Borra alguno para guardar otro.",
                                   params={"n": MAX_PER_USER})
            st = SharedStage(id=secrets.token_hex(6), user_id=user.id, name="", layout="{}")
            db.add(st)
            return api(save(db, user, st, data), 201)

    @app.put(API + "/{sid}")
    async def stages_update(request: Request, sid: str):
        with Session_() as db:
            user = auth(request, db)
            require_confirmed(user)
            limit("stage_save", user, 60, 3600)
            return api(save(db, user, own(db, user, sid), await body(request)))

    @app.get(API + "/{sid}")
    def stages_get(request: Request, sid: str):
        with Session_() as db:
            st = find(db, sid)
            if st is None:
                raise ServiceError(404, "No existe")
            user = auth(request, db, required=False)
            mine = user is not None and user.id == st.user_id
            if not mine:
                db.execute(update(SharedStage).where(SharedStage.id == st.id)
                           .values(views=SharedStage.views + 1))
                db.commit()
            return api({"id": st.id, "name": st.name, "own": mine, "layout": json.loads(st.layout)})

    @app.delete(API + "/{sid}")
    def stages_delete(request: Request, sid: str):
        with Session_() as db:
            drop(db, own(db, auth(request, db), sid))
            return api({"ok": True})

    @app.get(BASE + "/e/{code}")
    def stage_link(request: Request, code: str):
        """Enlace para compartir: lleva al editor en el idioma de quien lo abre; con ``.jpg``, la imagen."""
        if code.endswith(".jpg"):
            with Session_() as db:
                st = find(db, code[:-4])
                if st is None or not st.has_image:
                    raise ServiceError(404, "No existe")
                raw = store.read(image_key(st))
            return Response(raw, media_type="image/jpeg", headers={"Cache-Control": "public, max-age=3600"})
        if not ID_RE.match(code):
            raise ServiceError(404, "No existe")
        lang = "en" if i18n.is_en() else i18n.detect({k.lower(): v for k, v in request.headers.items()})
        return RedirectResponse(f"{i18n.url(BASE + '/escenario/', lang)}?s={code}&utm_source=escenario_compartido",
                                status_code=302, headers={"Cache-Control": "no-store",
                                                          "Vary": "Accept-Language, Cookie"})

    # -------------------------------------------------------- administración
    def require_admin(request: Request, db) -> None:
        if not auth(request, db).is_admin:
            raise ServiceError(403, "Solo un administrador puede hacer esto")

    @app.get("/api/v1/admin/stages")
    def admin_stages(request: Request):
        with Session_() as db:
            require_admin(request, db)
            rows = db.execute(select(SharedStage, User.email).join(User, User.id == SharedStage.user_id)
                              .order_by(SharedStage.updated_at.desc()).limit(200)).all()
            return api({"stages": [summary(s, st) | {"email": email, "message": st.message} for st, email in rows]})

    @app.delete("/api/v1/admin/stages/{sid}")
    def admin_stage_delete(request: Request, sid: str):
        with Session_() as db:
            require_admin(request, db)
            st = find(db, sid)
            if st is None:
                raise ServiceError(404, "No existe")
            drop(db, st)
            return api({"ok": True})


def text_block(value, most: int = 1000) -> str | None:
    """Mensaje de varias líneas, sin caracteres de control."""
    lines = [_CONTROL.sub(" ", x).rstrip() for x in str(value or "")[:most].splitlines()]
    return "\n".join(lines).strip() or None
