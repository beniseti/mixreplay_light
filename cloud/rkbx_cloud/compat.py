"""Versiones de programas de DJ en las que la app no encuentra los controles (pedido del usuario, 29 diciembre 2026).

La app y el comprobador avisan solos (``rkbx_practice/compat_report.py``), sin cuenta ni datos de quien la usa. Solo se
ven en el panel (``/admin#versions``), sin correo (decisión del usuario). Hay una fila por programa y versión, con lo
último que faltaba y cuántas veces ha llegado. Una resuelta vuelve a pendiente si falla con una app más nueva que la
que había al marcarla. Se borran al año del último aviso.

API: ``POST /api/v1/compat``; ``GET /api/v1/admin/compat``, ``POST`` y ``DELETE /api/v1/admin/compat/<id>``.
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timedelta
from typing import Callable

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from sqlalchemy import DateTime, Integer, String, Text, delete, func, select
from sqlalchemy.orm import Mapped, Session, mapped_column

from .db import Base, aware, new_id, utcnow
from .mixlight_stages import text
from .security import RateLimiter
from .service import ServiceError

API = "/api/v1/compat"
SOFTWARE = ("Rekordbox", "Serato DJ", "Mixxx")
EDITIONS = ("full", "mixreplay", "mixlight", "checker")
MAX_BODY = 10_000
MAX_ROWS = 500
KEEP_DAYS = 365
_VERSION = re.compile(r"^(\?|\d[0-9A-Za-z.+-]{0,39})$")
_APP = re.compile(r"^\d{1,4}(\.\d{1,4}){1,3}$")


class CompatReport(Base):
    __tablename__ = "compat_reports"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    last_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    status: Mapped[str] = mapped_column(String(16), default="open")          # open · done
    software: Mapped[str] = mapped_column(String(20))
    version: Mapped[str] = mapped_column(String(40))
    missing: Mapped[str] = mapped_column(Text, default="[]")                 # JSON: lo que faltaba la última vez
    source: Mapped[str] = mapped_column(String(80), default="")              # de dónde salía la lectura
    app_version: Mapped[str] = mapped_column(String(20))
    edition: Mapped[str] = mapped_column(String(16))
    count: Mapped[int] = mapped_column(Integer, default=1)


def _key(v: str) -> tuple[int, ...]:
    return tuple(int(x) for x in v.split("."))


def clean(data) -> dict:
    if not isinstance(data, dict) or data.get("software") not in SOFTWARE or data.get("edition") not in EDITIONS \
            or not _VERSION.match(str(data.get("version"))) or not _APP.match(str(data.get("app"))) \
            or not isinstance(data.get("missing"), list):
        raise ServiceError(400, "JSON no válido")
    what = [t for t in (text(x, 80) for x in data["missing"][:60]) if t]
    if not what:
        raise ServiceError(400, "JSON no válido")
    return {"software": data["software"], "version": str(data["version"]), "app_version": str(data["app"]),
            "edition": data["edition"], "source": text(data.get("source"), 80) or "",
            "missing": json.dumps(what, ensure_ascii=False)}


def save(db: Session, f: dict) -> None:
    r = db.scalar(select(CompatReport).where(CompatReport.software == f["software"], CompatReport.version == f["version"]))
    if r is None:
        if (db.scalar(select(func.count()).select_from(CompatReport)) or 0) < MAX_ROWS:
            db.add(CompatReport(**f))
        return
    r.count += 1
    r.last_at = utcnow()
    newer = _key(f["app_version"]) > _key(r.app_version)
    if newer:
        r.status = "open"
    if newer or f["app_version"] == r.app_version:       # una app antigua no tapa lo que dice la nueva
        for k, v in f.items():
            setattr(r, k, v)


def pending(db: Session) -> int:
    return db.scalar(select(func.count()).select_from(CompatReport).where(CompatReport.status == "open")) or 0


def cleanup(db: Session, now: datetime) -> int:
    return db.execute(delete(CompatReport).where(CompatReport.last_at < now - timedelta(days=KEEP_DAYS))).rowcount


def register(app: FastAPI, auth: Callable, client_ip: Callable[[Request], str]) -> None:
    Session_ = app.state.sessionmaker
    Base.metadata.create_all(Session_.kw["bind"], tables=[CompatReport.__table__])
    limiter = RateLimiter()

    def reply(data: dict) -> JSONResponse:
        return JSONResponse(data, headers={"Cache-Control": "no-store", "X-Robots-Tag": "noindex, nofollow"})

    async def body(request: Request):
        raw = await request.body()
        if len(raw) > MAX_BODY:
            raise ServiceError(413, "JSON no válido")
        try:
            return json.loads(raw)
        except ValueError:
            raise ServiceError(400, "JSON no válido") from None

    def find(request: Request, db: Session, rid: str | None = None) -> CompatReport | None:
        if not auth(request, db).is_admin:
            raise ServiceError(403, "Solo un administrador puede hacer esto")
        r = db.get(CompatReport, rid) if rid else None
        if rid and r is None:
            raise ServiceError(404, "No existe")
        return r

    @app.post(API)
    async def report(request: Request):
        if not limiter.allow("compat", client_ip(request), 20, 3600):
            raise ServiceError(429, "Demasiados intentos. Espera un poco.")
        fields = clean(await body(request))
        with Session_() as db:
            save(db, fields)
            db.commit()
        return reply({"ok": True})

    @app.get("/api/v1/admin/compat")
    def admin_list(request: Request):
        with Session_() as db:
            find(request, db)
            rows = db.scalars(select(CompatReport).order_by(CompatReport.status.desc(), CompatReport.last_at.desc())).all()
            keys = ("id", "status", "software", "version", "source", "app_version", "edition", "count")
            return reply({"reports": [{**{k: getattr(r, k) for k in keys}, "missing": json.loads(r.missing),
                                       "created_at": aware(r.created_at).isoformat(),
                                       "last_at": aware(r.last_at).isoformat()} for r in rows]})

    @app.post("/api/v1/admin/compat/{rid}")
    async def admin_mark(request: Request, rid: str):
        data = await body(request)
        if not isinstance(data, dict) or data.get("status") not in ("open", "done"):
            raise ServiceError(400, "Acción no válida")
        with Session_() as db:
            find(request, db, rid).status = data["status"]
            db.commit()
        return reply({"ok": True})

    @app.delete("/api/v1/admin/compat/{rid}")
    def admin_delete(request: Request, rid: str):
        with Session_() as db:
            db.delete(find(request, db, rid))
            db.commit()
        return reply({"ok": True})
