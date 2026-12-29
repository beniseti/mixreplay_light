"""Panel de administración (web ``/admin``): métricas, usuarios y offsets enviados por los calibradores.

Sustituye a las órdenes de consola (``set-plan``, ``set-admin``, ``set-calibrator``, ``submissions``),
que siguen funcionando. Solo lógica; las rutas están en :mod:`.app`."""
from __future__ import annotations

import json
import re
import shutil
from datetime import timedelta
from pathlib import Path

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from . import academies, compat, mixlight_clubs, paddle, service
from .db import AuthToken, CloudSession, DownloadClick, LightDemo, SharedStage, ShareLink, Subscription, TakedownRequest, User, aware, utcnow
from .plans import plans as plan_table
from .service import ServiceError
from .settings import Settings
from .storage import Storage

PAGE_SIZE = 50
SUBMISSION_ID = re.compile(r"^\d{8}-\d{6}-[0-9a-f]{1,8}$")
VERSION = re.compile(r"^\d+(?:\.\d+){1,3}$")


# ------------------------------------------------------------------ métricas
def metrics(s: Settings, db: Session, now=None) -> dict:
    now = now or utcnow()
    users = db.scalars(select(User)).all()
    by_plan = {k: 0 for k in plan_table(s)}
    for u in users:
        p = service.effective_plan(s, u)
        by_plan[p] = by_plan.get(p, 0) + 1
    signups = [0] * 30                                           # altas por día, de hace 29 días a hoy
    for u in users:
        days = (now.date() - aware(u.created_at).date()).days
        if 0 <= days < 30:
            signups[29 - days] += 1
    sessions = db.scalars(select(CloudSession).where(CloudSession.status == "ready")).all()
    uploads = [0] * 30
    for cs in sessions:
        days = (now.date() - aware(cs.created_at).date()).days
        if 0 <= days < 30:
            uploads[29 - days] += 1
    active_subs = db.scalar(select(func.count()).select_from(Subscription)
                            .where(Subscription.status.in_(("active", "trialing", "past_due")))) or 0
    price = {"normal": s.price_normal_eur, "pro": s.price_pro_eur}
    # solo lo que se cobra: un plan puesto a mano en el panel no paga
    def paying(u):        # lo que paga por Paddle (sin planes puestos a mano ni códigos Fundador)
        best = "free"
        for sub in u.subscriptions:
            if sub.status in ("active", "trialing", "past_due") and price.get(sub.plan, 0) > price.get(best, 0):
                best = sub.plan
        return price.get(best, 0)
    mrr = sum(paying(u) for u in users) + academies.monthly_income(s, db)
    devices = db.scalar(select(func.count(func.distinct(func.coalesce(AuthToken.device_id, AuthToken.name))))
                        .where(AuthToken.kind == "app")) or 0
    active_links = sum(1 for link in db.scalars(select(ShareLink).where(ShareLink.revoked_at.is_(None))).all()
                       if service.share_state(link) == "ok")
    week, month = now - timedelta(days=7), now - timedelta(days=30)
    return {
        "users": len(users),
        "confirmed": sum(1 for u in users if u.email_confirmed_at is not None),
        "admins": sum(1 for u in users if u.is_admin),
        "calibrators": sum(1 for u in users if u.is_calibrator),
        "signups_7d": sum(1 for u in users if aware(u.created_at) >= week),
        "signups_30d": sum(1 for u in users if aware(u.created_at) >= month),
        "by_plan": by_plan,
        "active_subscriptions": active_subs,
        "mrr_eur": round(mrr, 2),            # aproximado: usuarios con plan de pago por Paddle × precio (IVA incluido)
        "marketing": sum(u.marketing_at is not None and u.email_confirmed_at is not None for u in users),
        "light_demos": db.scalar(select(func.count()).select_from(LightDemo).where(LightDemo.generated.is_(True))) or 0,
        "light_demo_users": db.scalar(select(func.count(func.distinct(LightDemo.user_id)))
                                      .where(LightDemo.generated.is_(True))) or 0,
        "stages": db.scalar(select(func.count()).select_from(SharedStage)) or 0,
        "open_clubs": mixlight_clubs.pending(db),
        "open_versions": compat.pending(db),
        **academies.metrics(db),
        "sessions": len(sessions),
        "uploads_7d": sum(1 for cs in sessions if aware(cs.created_at) >= week),
        "storage_bytes": sum(cs.total_bytes or 0 for cs in sessions),
        "audio_hours": round(sum(cs.duration_s or 0 for cs in sessions) / 3600, 1),
        "app_devices": devices,
        "active_links": active_links,
        "open_takedowns": db.scalar(select(func.count()).select_from(TakedownRequest)
                                    .where(TakedownRequest.status == "open")) or 0,
        "pending_offsets": len(list_submissions(s)),
        "founder_users": sum(1 for u in users if u.promo_until is not None and aware(u.promo_until) > now),
        "levels": _count(u.profile.get("level") for u in users if isinstance(u.profile, dict)),
        "music": _count(u.profile.get("music") for u in users
                        if isinstance(u.profile, dict) and u.profile.get("music")),
        "decks": _count(str(u.profile.get("decks")) for u in users if isinstance(u.profile, dict)),
        "software": dict(sorted(_count(_software_label(u.profile) for u in users
                                       if isinstance(u.profile, dict) and u.profile.get("software")).items(),
                                key=lambda kv: -kv[1])),
        "controllers": dict(sorted(_count((u.profile.get("controller") or "?") for u in users
                                          if isinstance(u.profile, dict)).items(), key=lambda kv: -kv[1])[:10]),
        "sources": _sources(db, users, sessions),
        "campaigns": _sources(db, users, sessions, detail=True),
        "signups_per_day": signups,
        "uploads_per_day": uploads,
    }


SOFTWARE_NAMES = {"rekordbox": "Rekordbox", "serato": "Serato DJ", "mixxx": "Mixxx", "virtualdj": "VirtualDJ"}


def _software_label(profile: dict) -> str:
    sw = profile.get("software") or ""
    if sw == "other":
        other = (profile.get("software_other") or "").strip()
        return f"Otro: {other}" if other else "Otro"
    return SOFTWARE_NAMES.get(sw, sw)


def _sources(db: Session, users, sessions, detail: bool = False) -> list[dict]:
    """Por origen UTM: descargas de MixReplay (``downloads``) y de Mixlight, cuentas, confirmadas, con
    alguna sesión subida y que han probado las luces. ``detail``: por campaña y publicación (solo lo que
    vino con campaña o contenido)."""
    rows: dict[tuple, dict] = {}

    def row(src, campaign, content):
        key = (src or "", campaign or "", content or "") if detail else (src or "",)
        return rows.setdefault(key, {
            "source": src or "", **({"campaign": key[1], "content": key[2]} if detail else {}),
            "downloads": 0, "downloads_mixlight": 0, "downloads_check": 0, "signups": 0, "confirmed": 0, "active": 0, "lights": 0})
    D = DownloadClick
    columns = {"mixlight": "downloads_mixlight", "mixlight_check": "downloads_check"}
    for product, src, camp, cont, n in db.execute(
            select(D.product, D.source, D.campaign, D.content, func.count())
            .group_by(D.product, D.source, D.campaign, D.content)):
        row(src, camp, cont)[columns.get(product, "downloads")] += n
    with_sessions = {cs.user_id for cs in sessions}
    tried = set(db.scalars(select(LightDemo.user_id).where(LightDemo.generated.is_(True)).distinct()))
    for u in users:
        r = row(u.signup_source, u.signup_campaign, u.signup_content)
        r["signups"] += 1
        r["lights"] += u.id in tried
        r["confirmed"] += u.email_confirmed_at is not None
        r["active"] += u.id in with_sessions
    out = [r for r in rows.values() if not detail or r["campaign"] or r["content"]]
    return sorted(out, key=lambda r: (-r["signups"], -r["downloads"] - r["downloads_mixlight"] - r["downloads_check"], r["source"],
                                      r.get("campaign", ""), r.get("content", "")))


def _count(values) -> dict:
    out: dict = {}
    for v in values:
        if v:
            out[v] = out.get(v, 0) + 1
    return out


# ------------------------------------------------------------------ usuarios
def _user_row(s: Settings, db: Session, u: User) -> dict:
    return {
        "id": u.id, "email": u.email,
        "created_at": aware(u.created_at).isoformat(),
        "confirmed": u.email_confirmed_at is not None,
        "marketing": u.marketing_at is not None,
        "plan": service.effective_plan(s, u), "plan_override": u.plan_override,
        "is_admin": bool(u.is_admin), "is_calibrator": bool(u.is_calibrator),
        "sessions": service.session_count(db, u),
        "light_demos": db.scalar(select(func.count()).select_from(LightDemo)
                                 .where(LightDemo.user_id == u.id, LightDemo.generated.is_(True))) or 0,
        "storage_bytes": sum(cs.total_bytes or 0 for cs in u.sessions if cs.status == "ready"),
        "devices": len({t.device_id or t.name for t in u.tokens if t.kind == "app"}),
        "last_seen": max((aware(t.last_used_at) for t in u.tokens if t.last_used_at), default=None),
        "over_limit": u.over_limit_since is not None,
        "profile": u.profile if isinstance(u.profile, dict) else None,
        "promo_plan": u.promo_plan if u.promo_until is not None and aware(u.promo_until) > utcnow() else None,
        "promo_until": aware(u.promo_until).isoformat() if u.promo_until is not None else None,
    }


def list_users(s: Settings, db: Session, q: str = "", role: str = "", page: int = 0) -> dict:
    stmt = select(User)
    if q:
        stmt = stmt.where(User.email.contains(q.strip().lower()))
    if role == "admin":
        stmt = stmt.where(User.is_admin.is_(True))
    elif role == "calibrator":
        stmt = stmt.where(User.is_calibrator.is_(True))
    elif role == "unconfirmed":
        stmt = stmt.where(User.email_confirmed_at.is_(None))
    elif role == "marketing":                    # a quién se puede escribir: lo aceptó y el correo es suyo
        stmt = stmt.where(User.marketing_at.is_not(None), User.email_confirmed_at.is_not(None))
    elif role == "lights":                       # probaron las luces con su sesión: posibles clientes
        stmt = stmt.where(User.id.in_(select(LightDemo.user_id).where(LightDemo.generated.is_(True))))
    elif role == "paid":
        stmt = stmt.where(or_(User.plan_override.in_(("normal", "pro")),
                              User.subscriptions.any(Subscription.status.in_(("active", "trialing", "past_due")))))
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(stmt.order_by(User.created_at.desc()).offset(max(page, 0) * PAGE_SIZE).limit(PAGE_SIZE)).all()
    out = [_user_row(s, db, u) for u in rows]
    for r in out:
        r["last_seen"] = r["last_seen"].isoformat() if r["last_seen"] else None
    return {"users": out, "total": total, "page": page, "page_size": PAGE_SIZE}


def update_user(s: Settings, db: Session, admin: User, user_id: str, data: dict) -> dict:
    user = db.get(User, user_id)
    if user is None:
        raise ServiceError(404, "No existe")
    if "plan" in data:
        plan = data["plan"]
        if plan not in (*plan_table(s), "auto"):
            raise ServiceError(400, "Plan no válido")
        user.plan_override = None if plan == "auto" else plan
        db.flush()
        service.refresh_limit_state(s, db, user)
    if "is_admin" in data:
        if user.id == admin.id and not data["is_admin"]:
            raise ServiceError(400, "No puedes quitarte a ti mismo el permiso de administrador")
        user.is_admin = bool(data["is_admin"])
    if "is_calibrator" in data:
        user.is_calibrator = bool(data["is_calibrator"])
    if data.get("confirm") and user.email_confirmed_at is None:
        user.email_confirmed_at = utcnow()
    db.commit()
    row = _user_row(s, db, user)
    row["last_seen"] = row["last_seen"].isoformat() if row["last_seen"] else None
    return row


def delete_user(db: Session, storage: Storage, admin: User, user_id: str, email: str) -> dict:
    """Borra la cuenta y todas sus sesiones. ``email``: el de la cuenta, escrito por el administrador."""
    user = db.get(User, user_id)
    if user is None:
        raise ServiceError(404, "No existe")
    if user.id == admin.id:
        raise ServiceError(400, "No puedes borrar tu propia cuenta desde el panel")
    if email.strip().lower() != user.email:
        raise ServiceError(400, "El correo escrito no es el de la cuenta: no se ha borrado nada")
    if any(x.status in paddle.ACTIVE_STATUSES and x.scheduled_change != "cancel" for x in user.subscriptions):
        raise ServiceError(409, "Tiene una suscripción activa: cancélala en Paddle antes de borrar la cuenta")
    found = academies.membership(db, user)
    if found is not None and found[0].role == "owner" and academies.is_live(found[1]):
        raise ServiceError(409, "Gestiona una academia activa: párala antes en Academias")
    academies.close_own(db, user)
    sessions = service.session_count(db, user)
    address = user.email
    service.delete_account(db, storage, user)
    return {"ok": True, "email": address, "sessions": sessions}


# ------------------------------------------------------------------ offsets enviados
def _sub_path(s: Settings, version: str, sub_id: str) -> Path:
    if not VERSION.match(version) or not SUBMISSION_ID.match(sub_id):
        raise ServiceError(404, "No existe")
    path = Path(s.offset_submissions_dir) / version / f"{sub_id}.json"
    if not path.is_file():
        raise ServiceError(404, "No existe")
    return path


def list_submissions(s: Settings) -> list[dict]:
    """Envíos pendientes (los revisados se mueven a ``_approved``/``_rejected`` dentro de su versión)."""
    root = Path(s.offset_submissions_dir)
    out = []
    for f in sorted(root.glob("*/*.json"), reverse=True) if root.is_dir() else []:
        try:
            meta = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        current = Path(s.offsets_dir) / f"{f.parent.name}.json"
        out.append({"id": f.stem, "version": f.parent.name, "submitted_by": meta.get("submitted_by"),
                    "submitted_at": meta.get("submitted_at"), "note": meta.get("note") or "",
                    "fields": meta.get("fields") or [], "app_version": meta.get("app_version") or "",
                    "replaces": current.is_file()})
    return out


def submission_file(s: Settings, version: str, sub_id: str) -> dict:
    return json.loads(_sub_path(s, version, sub_id).read_text(encoding="utf-8"))


def review_submission(s: Settings, version: str, sub_id: str, action: str) -> dict:
    """``approve``: se publica al momento en ``offsets_dir`` (la app la descarga) y la que había se guarda en
    ``_replaced``. ``reject``: se archiva. Para que no se pierda en la próxima sincronización, hay que subirla
    también a ``data/offsets`` en GitHub."""
    path = _sub_path(s, version, sub_id)
    meta = json.loads(path.read_text(encoding="utf-8"))
    if action == "approve":
        dest = Path(s.offsets_dir) / f"{version}.json"
        if dest.is_file():
            keep = path.parent / "_replaced"
            keep.mkdir(exist_ok=True)
            shutil.copy2(dest, keep / f"{sub_id}-{version}.json")
        table = dict(meta["offsets"])
        table.setdefault("_note", f"Calibrado por un usuario ({sub_id}), aprobado en el panel")
        dest.parent.mkdir(parents=True, exist_ok=True)
        tmp = dest.with_suffix(".tmp")
        tmp.write_text(json.dumps(table, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(dest)
    elif action != "reject":
        raise ServiceError(400, "Acción no válida")
    folder = path.parent / ("_approved" if action == "approve" else "_rejected")
    folder.mkdir(exist_ok=True)
    path.replace(folder / path.name)
    superseded = []
    if action == "approve":
        # Una versión validada no se vuelve a calibrar: los demás envíos pendientes se cierran (sin recompensa).
        rej = path.parent / "_rejected"
        for other in sorted(path.parent.glob("*.json")):
            try:
                superseded.append(json.loads(other.read_text(encoding="utf-8")).get("submitted_by"))
            except (OSError, ValueError):
                pass
            rej.mkdir(exist_ok=True)
            other.replace(rej / other.name)
    return {"ok": True, "submitted_by": meta.get("submitted_by"), "version": version,
            "superseded": [x for x in superseded if x]}


def _addresses(table: dict) -> dict[str, str]:
    """Dato → «tipo cadena» de una tabla de offsets (p. ej. ``deck 1 · bpm`` → ``f32 0x6035020 → 0x0 → …``)."""
    out = {}

    def fmt(spec) -> str:
        if not isinstance(spec, dict):
            return "?"
        chain = " → ".join(str(x) for x in spec.get("chain") or [])
        extra = f" vtable {spec['vtable']}" if spec.get("vtable") else ""
        return f"{spec.get('type', '?')}{extra} {chain}".strip()
    for deck, fields in sorted((table.get("decks") or {}).items()):
        for name, spec in sorted((fields or {}).items()):
            if not name.startswith("_"):
                out[f"deck {deck} · {name}"] = fmt(spec)
    for name, spec in sorted((table.get("global") or {}).items()):
        if not name.startswith("_"):
            out[f"global · {name}"] = fmt(spec)
    return out


def compare_submissions(s: Settings, version: str) -> dict:
    """Direcciones de memoria de cada envío pendiente de una versión (y de la publicada, si la hay), dato a dato,
    para ver en qué coinciden varias calibraciones."""
    if not VERSION.match(version):
        raise ServiceError(404, "No existe")
    columns = []
    published = Path(s.offsets_dir) / f"{version}.json"
    if published.is_file():
        try:
            columns.append({"id": "published", "label": "published",
                            "addresses": _addresses(json.loads(published.read_text(encoding="utf-8")))})
        except (OSError, ValueError):
            pass
    for sub in list_submissions(s):
        if sub["version"] == version:
            meta = submission_file(s, version, sub["id"])
            columns.append({"id": sub["id"], "label": sub["submitted_by"] or sub["id"],
                            "addresses": _addresses(meta.get("offsets") or {})})
    keys = sorted({k for c in columns for k in c["addresses"]})
    rows = []
    for k in keys:
        values = [c["addresses"].get(k) for c in columns]
        present = [v for v in values if v]
        rows.append({"field": k, "values": values,
                     "agree": len(present) > 1 and len(set(present)) == 1,
                     "differ": len(set(present)) > 1})
    return {"version": version, "columns": [{"id": c["id"], "label": c["label"]} for c in columns], "rows": rows}
