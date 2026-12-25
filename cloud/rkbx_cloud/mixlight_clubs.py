"""Mixlight para clubs (``/mixlight/clubs/``): instalación por fases, comprar o alquilar el equipo, y el formulario
para pedir presupuesto. Pedido del usuario (25 diciembre 2026).

- Pedir presupuesto **no pide cuenta**: quien lleva un local no tiene por qué ser usuario. Se guarda en
  ``club_requests`` y se avisa por correo a soporte después de responder.
- La página no enseña precios ni condiciones del alquiler: van en cada presupuesto.
- El panel (``/admin#clubs``) las lista, las marca como contestadas y las borra. A los ``KEEP_DAYS`` se borran solas
  (lo dice la política de privacidad).
- El vídeo de las fases se hace con ``cloud/tools/clubs/``.

API: ``POST /mixlight/api/clubs``; ``GET /api/v1/admin/clubs``, ``POST`` y ``DELETE /api/v1/admin/clubs/<id>``.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta
from typing import Callable

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from sqlalchemy import DateTime, String, Text, delete, select
from sqlalchemy.orm import Mapped, Session, mapped_column
from starlette.background import BackgroundTask

from . import i18n, mail
from .db import Base, aware, new_id, utcnow
from .mixlight_stages import text, text_block
from .security import EMAIL_RE, RateLimiter
from .service import ServiceError
from .settings import Settings

API = "/mixlight/api/clubs"
MAX_BODY = 20_000
KEEP_DAYS = 365
MODES = {"buy": "Comprar", "rent": "Alquilar", "unsure": "No lo sabe todavía"}
# campo → (largo máximo, obligatorio)
FIELDS = {"name": (120, True), "email": (320, True), "phone": (40, False), "venue": (160, True), "city": (120, True),
          "size": (160, False), "software": (160, False), "dates": (160, False)}

EN = {
    "Rellena tu nombre, el correo, el local y la ciudad": "Fill in your name, email, venue and city",
    "Elige si quieres comprar o alquilar": "Choose whether you want to buy or rent",
    "El mensaje es demasiado largo": "The message is too long",
}
i18n.EN.update(EN)


class ClubRequest(Base):
    """Presupuesto de instalación pedido desde la web."""
    __tablename__ = "club_requests"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    status: Mapped[str] = mapped_column(String(16), default="open")          # open · done
    lang: Mapped[str] = mapped_column(String(2), default="es")
    mode: Mapped[str] = mapped_column(String(16))
    name: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(320))
    phone: Mapped[str | None] = mapped_column(String(40))
    venue: Mapped[str] = mapped_column(String(160))
    city: Mapped[str] = mapped_column(String(120))
    size: Mapped[str | None] = mapped_column(String(160))
    software: Mapped[str | None] = mapped_column(String(160))
    dates: Mapped[str | None] = mapped_column(String(160))
    message: Mapped[str | None] = mapped_column(Text)


def clean(data: dict) -> dict:
    out = {k: text(data.get(k), most) or None for k, (most, _) in FIELDS.items()}
    if any(out[k] is None for k, (_, needed) in FIELDS.items() if needed):
        raise ServiceError(400, "Rellena tu nombre, el correo, el local y la ciudad")
    out["email"] = out["email"].lower()
    if not EMAIL_RE.match(out["email"]):
        raise ServiceError(400, "Correo no válido")
    if data.get("mode") not in MODES:
        raise ServiceError(400, "Elige si quieres comprar o alquilar")
    return {**out, "mode": data["mode"], "message": text_block(data.get("message"))}


def request_mail(r: ClubRequest, s: Settings) -> tuple[str, str]:
    rows = (("Quiere", MODES[r.mode]), ("Local", r.venue), ("Ciudad", r.city), ("Medidas", r.size),
            ("Programa de DJ", r.software), ("Fechas", r.dates), ("Nombre", r.name), ("Correo", r.email),
            ("Teléfono", r.phone), ("Idioma", {"es": "español", "en": "inglés"}[r.lang]))
    return (f"[Mixlight] Presupuesto para un club: {r.venue} ({r.city})",
            "\n".join(f"{k}: {v or '—'}" for k, v in rows)
            + f"\n\nMensaje:\n{r.message or '—'}\n\nMárcalo como contestado en {s.base_url}/admin#clubs")


def pending(db: Session) -> int:
    return len(db.scalars(select(ClubRequest.id).where(ClubRequest.status == "open")).all())


def cleanup(db: Session, now: datetime) -> int:
    return db.execute(delete(ClubRequest).where(ClubRequest.created_at < now - timedelta(days=KEEP_DAYS))).rowcount


def register(app: FastAPI, auth: Callable, client_ip: Callable[[Request], str]) -> None:
    s = app.state.settings
    Session_ = app.state.sessionmaker
    Base.metadata.create_all(Session_.kw["bind"], tables=[ClubRequest.__table__])
    limiter = RateLimiter()

    def reply(data: dict, task: BackgroundTask | None = None) -> JSONResponse:
        return JSONResponse(data, background=task, headers={"Cache-Control": "no-store", "X-Robots-Tag": "noindex, nofollow"})

    async def body(request: Request) -> dict:
        raw = await request.body()
        if len(raw) > MAX_BODY:
            raise ServiceError(413, "El mensaje es demasiado largo")
        try:
            data = json.loads(raw)
        except ValueError:
            data = None
        if not isinstance(data, dict):
            raise ServiceError(400, "JSON no válido")
        return data

    def require_admin(request: Request, db: Session) -> None:
        if not auth(request, db).is_admin:
            raise ServiceError(403, "Solo un administrador puede hacer esto")

    def find(db: Session, req_id: str) -> ClubRequest:
        r = db.get(ClubRequest, req_id)
        if r is None:
            raise ServiceError(404, "No existe")
        return r

    @app.post(API)
    async def ask(request: Request):
        if not limiter.allow("clubs", client_ip(request), 5, 3600):
            raise ServiceError(429, "Demasiados intentos. Espera un poco.")
        data = await body(request)
        if data.get("website"):                 # casilla que solo rellenan los robots: se les dice que sí y no se guarda
            return reply({"ok": True})
        fields = clean(data)
        with Session_() as db:
            r = ClubRequest(lang=i18n.current(), **fields)
            db.add(r)
            db.commit()
            subject, content = request_mail(r, s)
        return reply({"ok": True}, BackgroundTask(mail.send, s, s.support_email, subject, content))

    @app.get("/api/v1/admin/clubs")
    def admin_list(request: Request):
        with Session_() as db:
            require_admin(request, db)
            rows = db.scalars(select(ClubRequest).order_by(ClubRequest.created_at.desc()).limit(300)).all()
            keys = ("id", "status", "lang", "mode", *FIELDS, "message")
            return reply({"requests": [{"created_at": aware(r.created_at).isoformat(), **{k: getattr(r, k) for k in keys}}
                                       for r in rows]})

    @app.post("/api/v1/admin/clubs/{req_id}")
    async def admin_mark(request: Request, req_id: str):
        data = await body(request)
        if data.get("status") not in ("open", "done"):
            raise ServiceError(400, "Acción no válida")
        with Session_() as db:
            require_admin(request, db)
            find(db, req_id).status = data["status"]
            db.commit()
        return reply({"ok": True})

    @app.delete("/api/v1/admin/clubs/{req_id}")
    def admin_delete(request: Request, req_id: str):
        with Session_() as db:
            require_admin(request, db)
            db.delete(find(db, req_id))
            db.commit()
        return reply({"ok": True})
