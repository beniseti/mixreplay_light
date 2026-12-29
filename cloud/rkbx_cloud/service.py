"""Lógica del servicio: planes de cada usuario, cuotas, subidas, enlaces y limpieza."""

from __future__ import annotations

import hashlib
import json
import logging
import re
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from . import paddle
from .db import (AuthToken, CloudSession, ShareLink, SiteSetting, Subscription, User, WebhookEvent, aware,
                 utcnow)
from .flac import HEADER_BYTES, parse_header
from .plans import ACADEMY, FREE, ORDER, is_academy_price, plan_for_price, plans
from .security import new_token
from .i18n import t
from .settings import Settings
from .storage import Storage

log = logging.getLogger(__name__)

AUDIO_MARGIN_S = 5            # el audio puede pasarse unos segundos del límite (bloques, relleno)
SPAN_MARGIN_S = 120           # sin audio: margen sobre la duración de la sesión
FILE_KINDS = {
    "audio": "audio/flac",
    "peaks": "application/octet-stream",
    "mixer": "application/json",
}


class ServiceError(Exception):
    """Error para el usuario. ``message`` en español con ``{parámetros}`` (en ``params``): se
    traduce al idioma de la petición al responder (:mod:`.i18n`)."""

    def __init__(self, status: int, message: str, *, params: dict | None = None, **extra):
        self.template, self.params = message, dict(params or {})
        text = message.format(**self.params) if self.params else message
        super().__init__(text)
        self.status, self.message, self.extra = status, text, extra

    def localized(self) -> str:
        from .i18n import t
        return t(self.template, **self.params)


# ---------------------------------------------------------------- planes
def effective_plan(s: Settings, user: User) -> str:
    if user.plan_override in ORDER:
        return user.plan_override
    best = FREE
    if user.promo_plan in ORDER and user.promo_until is not None and \
            aware(user.promo_until) > datetime.now(timezone.utc):
        best = user.promo_plan                     # código «Fundador»
    for sub in user.subscriptions:
        if sub.status in paddle.ACTIVE_STATUSES and sub.plan in ORDER:
            if ORDER.index(sub.plan) > ORDER.index(best):
                best = sub.plan
    from .academies import live_plan
    given = live_plan(user)                        # su academia
    return given if given in ORDER and ORDER.index(given) > ORDER.index(best) else best


def own_subscription(user: User):
    """Suscripción que paga el plan de la propia cuenta (la de una academia va aparte)."""
    return next((x for x in user.subscriptions if x.status in paddle.ACTIVE_STATUSES and x.plan != ACADEMY), None)


def session_count(db: Session, user: User, now: datetime | None = None,
                  include_uploading: bool = True) -> int:
    q = select(func.count()).select_from(CloudSession).where(CloudSession.user_id == user.id)
    if not include_uploading:
        q = q.where(CloudSession.status == "ready")
    return int(db.scalar(q) or 0)


def refresh_limit_state(s: Settings, db: Session, user: User, now: datetime | None = None) -> None:
    """Marca desde cuándo el usuario tiene más sesiones de las que permite su plan."""
    now = now or utcnow()
    plan = effective_plan(s, user)
    if plan != FREE:
        user.paid_seen_at = now                    # al dejar de pagar, sus sesiones no caducan de golpe
    limit = plans(s)[plan].max_sessions
    over = session_count(db, user, include_uploading=False) > limit
    if over and user.over_limit_since is None:
        user.over_limit_since = now
    elif not over:
        user.over_limit_since = None


def expires_at(s: Settings, user: User, cs: CloudSession) -> datetime | None:
    """En el plan gratis, cada sesión se borra ``free_expiry_days`` después de subirla (decisión del usuario,
    29 diciembre 2026). Las que ya estaban cuentan desde ``free_expiry_since``, y quien deja un plan de pago
    conserva las suyas al menos el periodo de gracia."""
    if s.free_expiry_days <= 0 or effective_plan(s, user) != FREE:
        return None
    since = datetime.fromisoformat(s.free_expiry_since).replace(tzinfo=timezone.utc)
    out = max(aware(cs.created_at), since) + timedelta(days=s.free_expiry_days)
    if user.paid_seen_at is not None:
        out = max(out, aware(user.paid_seen_at) + timedelta(days=s.grace_days))
    return out


def delete_account(db: Session, storage: Storage, user: User) -> None:
    """La cuenta con todo lo suyo: sesiones, audio, enlaces, escenarios y pruebas de luces."""
    storage.delete_prefix(f"u/{user.id}/")
    db.delete(user)
    db.commit()


def account_info(s: Settings, db: Session, user: User) -> dict:
    plan_key = effective_plan(s, user)
    plan = plans(s)[plan_key]
    used = session_count(db, user)
    since = aware(user.over_limit_since)
    sub = own_subscription(user)
    from .academies import is_live, membership
    from .lessons import pending
    academy = membership(db, user)
    return {
        "user_id": user.id,
        "email": user.email,
        "plan": plan_key,
        "plan_label": t(plan.label),
        "max_sessions": plan.max_sessions,
        "used_sessions": used,
        "max_session_s": plan.max_session_s,
        "can_upload": used < plan.max_sessions,
        "over_limit": since is not None,
        "delete_after": (since + timedelta(days=s.grace_days)).isoformat() if since else None,
        "subscription": None if sub is None else {
            "status": sub.status, "plan": sub.plan,
            "current_period_end": aware(sub.current_period_end).isoformat() if sub.current_period_end else None,
            "scheduled_change": sub.scheduled_change},
        "is_admin": user.is_admin,
        "is_calibrator": bool(user.is_calibrator),
        "profile": user.profile,
        "academy": {"name": academy[1].name, "role": academy[0].role, "active": is_live(academy[1])} if academy else None,
        "pending_lessons": pending(db, user),
        "promo": None if user.promo_until is None or aware(user.promo_until) <= utcnow() else {
            "plan": user.promo_plan, "until": aware(user.promo_until).isoformat()},
        "can_calibrate": True,                    # abierto a todos (decisión del usuario, 13 dic. 2026)
        "can_submit_offsets": bool(user.is_admin or user.is_calibrator),
        "email_confirmed": user.email_confirmed_at is not None,
        "marketing": user.marketing_at is not None,
        "marketing_at": aware(user.marketing_at).isoformat() if user.marketing_at else None,
        "support_email": s.support_email,
    }


def set_marketing(user: User, accept: bool, source: str) -> None:
    """Consentimiento para novedades y ofertas por correo (con fecha y dónde se dio) o su retirada."""
    if not accept:
        user.marketing_at = user.marketing_source = None
    elif user.marketing_at is None:
        user.marketing_at, user.marketing_source = utcnow(), source


LEVELS = ("beginner", "amateur", "pro")
SOFTWARE = ("rekordbox", "serato", "mixxx", "virtualdj", "other")


def set_profile(db: Session, user: User, data: dict) -> dict:
    """Perfil del DJ (decks que usa, controladora y nivel), para conocer a los usuarios."""
    try:
        decks = int(data.get("decks"))
    except (TypeError, ValueError):
        decks = 0
    level = str(data.get("level") or "")
    software = str(data.get("software") or "")
    if decks not in (2, 3, 4) or level not in LEVELS or (software and software not in SOFTWARE):
        raise ServiceError(400, "Perfil no válido")
    user.profile = {"decks": decks, "controller": str(data.get("controller") or "")[:80].strip(),
                    "detected": str(data.get("detected") or "")[:120].strip(), "level": level,
                    "software": software,       # vacío = app anterior que no lo preguntaba
                    "software_other": str(data.get("software_other") or "")[:60].strip() if software == "other" else "",
                    "software_detected": str(data.get("software_detected") or "")[:80].strip(),
                    "music": data.get("music") if data.get("music") in ("energia", "ambiente") else "",
                    "at": utcnow().isoformat()}
    db.commit()
    return user.profile


def plans_public(s: Settings) -> list[dict]:
    return [{"key": p.key, "label": t(p.label), "max_sessions": p.max_sessions,
             "expires_days": s.free_expiry_days if p.key == FREE else 0,
             "max_session_s": p.max_session_s, "price_eur": p.price_eur, "available": p.key == FREE or bool(p.paddle_price_id and s.paddle_env == "production")}
            for p in plans(s).values()]


# ---------------------------------------------------------------- sesiones

def _hours(seconds: int) -> str:
    h = seconds / 3600
    return f"{h:g}" if h >= 1 else f"{h:.2f}".rstrip("0").rstrip(".")


def _too_long(s: Settings, plan) -> ServiceError:
    """Sesión más larga de lo que admite el plan (gratis 1 h; de pago 3 h)."""
    if plan.max_session_s < s.max_session_s:
        return ServiceError(422, "Tu plan permite sesiones de hasta {h} h. Mejora el plan para subir "
                                 "sesiones de hasta {max} h.",
                            params={"h": _hours(plan.max_session_s), "max": _hours(s.max_session_s)},
                            limit_s=plan.max_session_s, plan=plan.key)
    return ServiceError(422, "La sesión dura más de {h} h", params={"h": _hours(plan.max_session_s)},
                        limit_s=plan.max_session_s, plan=plan.key)

# ---------------------------------------------------------------- demo pública
DEMO_KEY = "demo_session"


def demo_ids(db: Session) -> list[str]:
    """Las marcadas como demo, la última primero. Antes solo había una y se guardaba su id a secas."""
    row = db.get(SiteSetting, DEMO_KEY)
    value = row.value if row is not None else None
    if not value:
        return []
    return json.loads(value) if value.startswith("[") else [value]


def demo_sessions(db: Session) -> list[CloudSession]:
    """Sesiones que se enseñan en /demo (las marca un administrador en «Mis sesiones»). Delante, las que
    llevan luces: la app de Mixlight usa la primera como sesión de ejemplo."""
    found = [db.get(CloudSession, i) for i in demo_ids(db)]
    ready = [x for x in found if x is not None and x.status == "ready" and x.blocked_at is None]
    return sorted(ready, key=lambda x: not x.has_lights)


def _save_demos(db: Session, ids: list[str]) -> None:
    row = db.get(SiteSetting, DEMO_KEY)
    if row is None:
        row = SiteSetting(key=DEMO_KEY)
        db.add(row)
    row.value = json.dumps(ids) if ids else None


def add_demo_session(db: Session, cs_id: str) -> None:
    # de paso se olvidan las que ya se borraron
    _save_demos(db, [cs_id] + [i for i in demo_ids(db) if i != cs_id and db.get(CloudSession, i) is not None])
    db.commit()


def remove_demo_session(db: Session, cs_id: str | None = None) -> None:
    """Quita una demo, o todas si no se dice cuál."""
    _save_demos(db, [i for i in demo_ids(db) if i != cs_id] if cs_id else [])
    db.commit()


def _session_data(cs: CloudSession) -> dict:
    try:
        return json.loads(cs.data or "{}")
    except ValueError:
        return {}


def _session_name(cs: CloudSession) -> str | None:
    return _session_data(cs).get("name")


def _song_count(data: dict) -> int:
    """Temas distintos de una sesión: los cargados y los que ya estaban puestos al empezar a grabar, que solo salen
    en las transiciones y en el tracklist (la misma cuenta que ``songCount`` en review.html)."""
    loaded = [x for x in data.get("tracks") or [] if isinstance(x, dict)]
    mixed = [x.get(side) for x in data.get("transitions") or [] if isinstance(x, dict) for side in ("out", "in")]
    seen = {e.get("name") for e in data.get("tracklist") or [] if isinstance(e, dict)}
    for x in [*loaded, *(m for m in mixed if isinstance(m, dict))]:
        title, artist = x.get("title"), x.get("artist")
        seen.add((f"{artist} - {title}" if artist else title) if title else x.get("anlz_path") or x.get("id"))
    return len(seen - {None})


def rename_session(db: Session, cs: CloudSession, name: str) -> None:
    """Pedido del usuario: renombrar la sesión en la web (el nombre va en su JSON)."""
    data = json.loads(cs.data or "{}")
    data["name"] = (name or "").strip()[:120] or None
    cs.data = json.dumps(data, ensure_ascii=False)
    db.commit()


def _session_summary(cs: CloudSession) -> dict:
    data = _session_data(cs)
    return {"id": cs.id, "stem": cs.stem, "name": data.get("name"), "status": cs.status, "started_at": cs.started_at,
            "ended_at": cs.ended_at, "source": cs.source, "duration_s": cs.duration_s,
            "tracks": _song_count(data), "transitions": cs.transitions,
            "has_audio": "audio" in (cs.files or {}), "total_bytes": cs.total_bytes,
            "created_at": aware(cs.created_at).isoformat(), "blocked": cs.blocked_at is not None,
            "has_lights": bool(cs.has_lights)}


def list_sessions(s: Settings, db: Session, user: User) -> list[dict]:
    rows = db.scalars(select(CloudSession).where(CloudSession.user_id == user.id,
                                                 CloudSession.status == "ready")
                      .order_by(CloudSession.started_at.desc(), CloudSession.created_at.desc())).all()
    demo = set(demo_ids(db))
    shared = set(db.scalars(select(ShareLink.session_id).join(CloudSession).where(
        CloudSession.user_id == user.id, ShareLink.revoked_at.is_(None))))
    out = []
    for r in rows:
        end = None if r.id in demo or r.blocked_at is not None else expires_at(s, user, r)
        out.append(_session_summary(r) | {"is_demo": r.id in demo, "shared": r.id in shared,
                                          "expires_at": end.isoformat() if end else None})
    return out


def _find_lights(storage: Storage, cs: CloudSession) -> bool | None:
    """¿Lleva las luces de sus temas (bloque ``lights`` del registro del mezclador)? None = no se pudo leer."""
    f = (cs.files or {}).get("mixer")
    if f is None:
        return False
    try:
        raw = storage.read(f["key"])
    except Exception:  # noqa: BLE001  (se vuelve a mirar al arrancar el servidor)
        log.exception("No se pudo leer el registro del mezclador de %s", cs.id)
        return None
    try:
        return bool(json.loads(raw)["lights"]["tracks"])
    except (KeyError, TypeError, ValueError):
        return False


def fill_lights(db: Session, storage: Storage) -> int:
    """Sesiones subidas antes de que existiera ``has_lights``: se miran una vez."""
    n = 0
    for cs in db.scalars(select(CloudSession).where(CloudSession.status == "ready",
                                                    CloudSession.has_lights.is_(None))).all():
        cs.has_lights = _find_lights(storage, cs)
        n += cs.has_lights is not None
        db.commit()
    return n


def lights_sessions(db: Session, user: User) -> list[CloudSession]:
    """Sesiones de este usuario que se pueden ver con luces en Mixlight."""
    return list(db.scalars(select(CloudSession).where(CloudSession.user_id == user.id, CloudSession.status == "ready",
                                                      CloudSession.has_lights.is_(True))
                           .order_by(CloudSession.started_at.desc(), CloudSession.created_at.desc())).all())


def _span_s(data: dict) -> float | None:
    try:
        a = datetime.fromisoformat(data["started_at"])
        b = datetime.fromisoformat(data["ended_at"])
        return (b - a).total_seconds()
    except (KeyError, TypeError, ValueError):
        return None


def _key(user: User, cs_id: str, kind: str) -> str:
    ext = {"audio": "flac", "peaks": "peaks", "mixer": "json"}[kind]
    return f"u/{user.id}/{cs_id}/{kind}.{ext}"


def begin_upload(s: Settings, db: Session, storage: Storage, user: User, payload: dict) -> dict:
    """Paso 1: comprueba cuota y límites y devuelve adónde subir cada archivo."""
    stem = str(payload.get("stem") or "")[:120]
    data = payload.get("session")
    files = payload.get("files") or {}
    if not stem or not isinstance(data, dict):
        raise ServiceError(400, "Faltan los datos de la sesión")
    if len(json.dumps(data)) > s.max_session_json_bytes:
        raise ServiceError(413, "Los datos de la sesión son demasiado grandes")
    if not isinstance(files, dict) or set(files) - set(FILE_KINDS):
        raise ServiceError(400, "Tipo de archivo no admitido")

    # Límite de duración del plan (gratis 1 h, de pago 3 h)
    plan = plans(s)[effective_plan(s, user)]
    audio = data.get("audio") or {}
    if "audio" in files:
        if (files["audio"].get("format") or "flac").lower() != "flac":
            raise ServiceError(415, "El audio debe subirse en FLAC (sin pérdida)")
        dur = float(audio.get("duration_s") or 0)
        if dur > plan.max_session_s + AUDIO_MARGIN_S:
            raise _too_long(s, plan)
    else:
        span = _span_s(data)
        if span is not None and span > plan.max_session_s + SPAN_MARGIN_S:
            raise _too_long(s, plan)
    limits = {"audio": s.max_audio_bytes, "peaks": s.max_peaks_bytes, "mixer": s.max_mixer_bytes}
    for kind, f in files.items():
        size = int(f.get("size") or 0)
        if size <= 0 or size > limits[kind]:
            raise ServiceError(413, "Tamaño no admitido para {kind}", params={"kind": kind})

    existing = db.scalar(select(CloudSession).where(CloudSession.user_id == user.id,
                                                    CloudSession.stem == stem))
    if existing is not None and existing.status == "ready":
        raise ServiceError(409, "Esta sesión ya está en la nube", session_id=existing.id)
    if existing is not None:              # subida a medias: se empieza de nuevo
        try:
            storage.delete_prefix(f"u/{user.id}/{existing.id}/")
        except Exception:  # noqa: BLE001  (limpieza: si el almacenamiento falla, no impide reintentar)
            log.exception("No se pudieron borrar los archivos de la subida a medias %s", existing.id)
        db.delete(existing)
        db.flush()

    plan = plans(s)[effective_plan(s, user)]
    if session_count(db, user) >= plan.max_sessions:
        raise ServiceError(402, "Has llegado al límite de tu plan ({n} sesiones). Borra alguna o mejora el plan.",
                           params={"n": plan.max_sessions}, plan=plan.key)

    cs = CloudSession(user_id=user.id, stem=stem, status="uploading", data="{}", files={})
    db.add(cs)
    db.flush()
    targets, declared = {}, {}
    for kind, f in files.items():
        key = _key(user, cs.id, kind)
        ctype = FILE_KINDS[kind]
        declared[kind] = {"key": key, "size": int(f["size"]), "content_type": ctype}
        targets[kind] = storage.upload_target(key, ctype, int(f["size"]), s.upload_url_ttl_s)
    cs.files = declared
    cs.data = json.dumps(data, ensure_ascii=False)
    cs.started_at = data.get("started_at")
    cs.ended_at = data.get("ended_at")
    cs.source = (data.get("source") or None) and str(data.get("source"))[:300]
    cs.tracks = _song_count(data)
    cs.transitions = len(data.get("transitions") or [])
    cs.duration_s = float(audio.get("duration_s") or 0) or _span_s(data)
    db.commit()
    return {"id": cs.id, "uploads": targets}


def complete_upload(s: Settings, db: Session, storage: Storage, user: User, cs_id: str) -> dict:
    """Paso 3: comprueba que todo se subió (y la duración real del FLAC) y la deja lista."""
    cs = db.get(CloudSession, cs_id)
    if cs is None or cs.user_id != user.id:
        raise ServiceError(404, "No existe")
    if cs.status == "ready":
        return _session_summary(cs)
    total = 0
    for kind, f in (cs.files or {}).items():
        size = storage.size(f["key"])
        if size != f["size"]:
            raise ServiceError(409, "Falta por subir {kind} (o llegó incompleto)", params={"kind": kind}, kind=kind)
        total += size
    if "audio" in (cs.files or {}):
        try:
            info = parse_header(storage.read(cs.files["audio"]["key"], 0, HEADER_BYTES - 1))
        except ValueError as exc:
            _discard(db, storage, cs)
            raise ServiceError(415, "El audio no es válido: {error}", params={"error": str(exc)}) from exc
        dur = info.duration_s
        plan_now = plans(s)[effective_plan(s, user)]
        if dur is None or dur > plan_now.max_session_s + AUDIO_MARGIN_S:
            _discard(db, storage, cs)
            raise _too_long(s, plan_now)
        cs.duration_s = round(dur, 3)
    plan = plans(s)[effective_plan(s, user)]
    ready = session_count(db, user, include_uploading=False)
    if ready >= plan.max_sessions:
        _discard(db, storage, cs)
        raise ServiceError(402, "Has llegado al límite de tu plan ({n} sesiones)", params={"n": plan.max_sessions},
                           plan=plan.key)
    cs.total_bytes = total + len(cs.data.encode())
    cs.has_lights = _find_lights(storage, cs)
    cs.status = "ready"
    db.commit()
    return _session_summary(cs)


def _discard(db: Session, storage: Storage, cs: CloudSession) -> None:
    storage.delete_prefix(f"u/{cs.user_id}/{cs.id}/")
    db.delete(cs)
    db.commit()


def delete_session(s: Settings, db: Session, storage: Storage, user: User, cs: CloudSession) -> None:
    storage.delete_prefix(f"u/{user.id}/{cs.id}/")
    db.delete(cs)
    db.flush()
    refresh_limit_state(s, db, user)
    db.commit()


_MODEL = re.compile(r"\b(?:(?:DDJ|XDJ|CDJ|DJM)(?:[- ]?[A-Z]{0,4}\d[A-Z0-9]*|-[A-Z]{2})?|Opus[- ]?Quad|SC\d{4}|Xone[: ]?\d{2})\b", re.I)


def equipment_of(user: User | None) -> str:
    """Controladora o mesa del perfil del dueño, para dibujarla en la revisión. Solo los modelos que se reconocen:
    el resto lo ha escrito el usuario a mano y esto también se ve en los enlaces públicos."""
    profile = user.profile if user is not None and isinstance(user.profile, dict) else {}
    return " ".join(_MODEL.findall(str(profile.get("controller") or "")))


def session_json_for_review(cs: CloudSession) -> dict:
    """JSON de la sesión tal como lo espera la página de revisión (nombres de archivo genéricos)."""
    data = json.loads(cs.data or "{}")
    files = cs.files or {}
    audio = dict(data.get("audio") or {})
    audio["file"] = "audio" if "audio" in files else None
    audio["peaks_file"] = "peaks" if "peaks" in files else None
    if "audio" in files and cs.duration_s:
        audio["duration_s"] = cs.duration_s
    data["audio"] = audio
    data["mixer_file"] = "mixer" if "mixer" in files else None
    for k in ("tracks", "transitions", "fader_cuts", "bass_swaps"):
        data.setdefault(k, [])
    data["gear"] = [m for name in (data.get("gear") if isinstance(data.get("gear"), list) else []) for m in _MODEL.findall(str(name))]     # lo conectado al grabar
    data["equipment"] = equipment_of(cs.user)
    return data


_PC_PATH = re.compile(r'"(?:[A-Za-z]:(?:\\\\|/)|\\\\\\\\|file:/|/(?:Users|home|Volumes)/)[^"]*"')


def hide_paths(text: str) -> str:
    """JSON de una sesión para enseñarlo en público: las rutas del PC del DJ (llevan su nombre de usuario)
    pasan a un código. La misma ruta da siempre el mismo, que es para lo que las usan las páginas."""
    def code(m):
        path = json.loads(m.group(0)).replace("\\", "/").lower()
        return f'"tema-{hashlib.sha256(path.encode()).hexdigest()[:16]}"'
    return _PC_PATH.sub(code, text)


def review_list_item(cs: CloudSession) -> dict:
    d = _session_summary(cs)
    return {k: d[k] for k in ("id", "name", "started_at", "ended_at", "source", "tracks", "transitions",
                              "has_audio", "duration_s")}


# ---------------------------------------------------------------- enlaces
def active_share(cs: CloudSession) -> ShareLink | None:
    return next((x for x in cs.shares if share_state(x) == "ok"), None)


def create_share(db: Session, cs: CloudSession) -> ShareLink:
    """Hace pública la sesión: un solo enlace, el mismo hasta que su dueño lo quite."""
    if cs.blocked_at is not None:
        raise ServiceError(409, "Esta sesión está en revisión por una solicitud de retirada: no se puede compartir")
    link = active_share(cs)
    if link is None:
        link = ShareLink(token=new_token(), session=cs)
        db.add(link)
        db.commit()
    return link


def share_state(link: ShareLink) -> str:
    if link.revoked_at is not None:
        return "revoked"
    return "blocked" if link.session.blocked_at is not None else "ok"     # retirada en revisión


def share_public(s: Settings, link: ShareLink | None) -> dict | None:
    return None if link is None else {
        "url": f"{s.base_url}/s/{link.token}/", "views": link.views or 0,
        "created_at": aware(link.created_at).isoformat()}


# ---------------------------------------------------------------- retirada (takedown)
def block_session(db: Session, cs: CloudSession) -> None:
    """Solicitud de retirada: la sesión queda solo para su dueño, sin enlaces ni demo."""
    now = utcnow()
    if cs.blocked_at is None:
        cs.blocked_at = now
    for link in cs.shares:
        if link.revoked_at is None:
            link.revoked_at = now
    if cs.id in demo_ids(db):
        _save_demos(db, [i for i in demo_ids(db) if i != cs.id])


def find_reported_session(s: Settings, db: Session, url: str) -> CloudSession | None:
    """Sesión a la que apunta la dirección denunciada: enlace /s/<token>/ o la demo pública."""
    m = re.search(r"/s/([A-Za-z0-9_-]{16,})", url or "")
    if m:
        link = db.scalar(select(ShareLink).where(ShareLink.token == m.group(1)))
        return link.session if link is not None else None
    if re.search(r"/demo(/|$|\?)", url or ""):
        # /demo/?s=<id> dice cuál; sin él, solo se sabe si hay una
        demos = demo_ids(db)
        asked = re.search(r"[?&]s=([A-Za-z0-9_-]+)", url)
        demo = asked.group(1) if asked else demos[0] if len(demos) == 1 else None
        return db.get(CloudSession, demo) if demo in demos else None
    return None


# ---------------------------------------------------------------- Paddle
def handle_paddle_event(s: Settings, db: Session, event: dict) -> str:
    """Procesa un webhook ya verificado. Devuelve qué se hizo (para el registro)."""
    event_id = event.get("event_id") or event.get("notification_id")
    etype = event.get("event_type") or ""
    if event_id and db.get(WebhookEvent, event_id) is not None:
        return "repetido"
    data = event.get("data") or {}
    result = "ignorado"
    if etype.startswith("subscription."):
        result = _apply_subscription(s, db, data, paddle.parse_time(event.get("occurred_at")))
    if event_id:
        db.add(WebhookEvent(id=event_id, event_type=etype))
    db.commit()
    return result


def _apply_subscription(s: Settings, db: Session, data: dict, occurred: datetime | None) -> str:
    sub_id = data.get("id")
    if not sub_id:
        return "sin id"
    sub = db.get(Subscription, sub_id)
    user_id = (data.get("custom_data") or {}).get("user_id")
    user = db.get(User, user_id) if user_id else None
    if user is None and sub is not None:
        user = db.get(User, sub.user_id)
    if user is None and data.get("customer_id"):
        user = db.scalar(select(User).where(User.paddle_customer_id == data["customer_id"]))
    if user is None:
        log.warning("Suscripción %s sin usuario conocido", sub_id)
        return "sin usuario"
    if sub is not None and sub.occurred_at and occurred and aware(sub.occurred_at) > occurred:
        return "antiguo"          # llegó después un evento más nuevo
    if sub is None:
        sub = Subscription(id=sub_id, user_id=user.id, status="")
        db.add(sub)
    prices = [it.get("price") or {} for it in data.get("items") or []]
    price_ids = [p["id"] for p in prices if p.get("id")]
    sub.status = data.get("status") or sub.status
    sub.price_ids = price_ids
    seats = next((int(it.get("quantity") or 1) for it in data.get("items") or []
                  if is_academy_price(s, it.get("price") or {})), None)
    sub.plan = ACADEMY if seats is not None else plan_for_price(s, price_ids, prices)
    if sub.plan is None and price_ids:
        log.warning("Suscripción %s con precios que no son de ningún plan (%s): revisa PADDLE_PRICE_* en .env",
                    sub_id, ", ".join(price_ids))
    period = data.get("current_billing_period") or {}
    sub.current_period_end = paddle.parse_time(period.get("ends_at"))
    sub.scheduled_change = (data.get("scheduled_change") or {}).get("action")
    discount = data.get("discount") or {}
    sub.discount_id, sub.discount_until = discount.get("id"), paddle.parse_time(discount.get("ends_at"))
    sub.occurred_at = occurred
    sub.updated_at = utcnow()
    if data.get("customer_id"):
        user.paddle_customer_id = data["customer_id"]
    db.flush()
    db.refresh(user)
    if seats is not None:
        from .academies import apply_subscription
        return apply_subscription(s, db, user, sub, seats, (data.get("custom_data") or {}).get("academy"))
    refresh_limit_state(s, db, user)
    return f"{user.email}: {sub.status} → plan {effective_plan(s, user)}"


# ---------------------------------------------------------------- limpieza
def cleanup(s: Settings, db: Session, storage: Storage, now: datetime | None = None) -> dict:
    """Subidas abandonadas, sesiones que sobran tras el periodo de gracia, enlaces y sesiones caducadas."""
    now = now or utcnow()
    out = {"stale_uploads": 0, "deleted_over_limit": 0, "deleted_expired": 0, "expired_tokens": 0, "old_links": 0}
    stale = db.scalars(select(CloudSession).where(CloudSession.status == "uploading")).all()
    for cs in stale:
        if aware(cs.created_at) < now - timedelta(hours=s.stale_upload_hours):
            storage.delete_prefix(f"u/{cs.user_id}/{cs.id}/")
            db.delete(cs)
            out["stale_uploads"] += 1
    db.flush()
    out["unconfirmed_users"] = 0
    for user in db.scalars(select(User).where(User.email_confirmed_at.is_(None))).all():
        if aware(user.created_at) < now - timedelta(days=s.unconfirmed_days):
            for cs in list(user.sessions):
                storage.delete_prefix(f"u/{user.id}/{cs.id}/")
            db.delete(user)
            out["unconfirmed_users"] += 1
    db.flush()
    for user in db.scalars(select(User)).all():
        refresh_limit_state(s, db, user, now)
        demo = set(demo_ids(db))
        gone = [cs for cs in user.sessions if cs.status == "ready" and cs.id not in demo and cs.blocked_at is None
                and (end := expires_at(s, user, cs)) is not None and end <= now]
        for cs in gone:
            storage.delete_prefix(f"u/{user.id}/{cs.id}/")
            db.delete(cs)
            out["deleted_expired"] += 1
        if gone:
            db.flush()
            db.expire(user, ["sessions"])
            refresh_limit_state(s, db, user, now)
        since = aware(user.over_limit_since)
        if since is None or since + timedelta(days=s.grace_days) > now:
            continue
        limit = plans(s)[effective_plan(s, user)].max_sessions
        ready = db.scalars(select(CloudSession).where(CloudSession.user_id == user.id,
                                                      CloudSession.status == "ready")
                           .order_by(CloudSession.started_at.desc(), CloudSession.created_at.desc())).all()
        for cs in [x for x in ready if x.id not in demo][limit:]:   # se conservan las más recientes
            storage.delete_prefix(f"u/{user.id}/{cs.id}/")
            db.delete(cs)
            out["deleted_over_limit"] += 1
        user.over_limit_since = None
    from . import academies, compat, mixlight_clubs, mixlight_demo
    out["academy_requests"] = academies.cleanup(db, now)
    out["compat_reports"] = compat.cleanup(db, now)
    out["club_requests"] = mixlight_clubs.cleanup(db, now)
    out["light_demos"] = mixlight_demo.cleanup(s, db, storage, now)
    for tok in db.scalars(select(AuthToken).where(AuthToken.expires_at.is_not(None))).all():
        if aware(tok.expires_at) < now:
            db.delete(tok)
            out["expired_tokens"] += 1
    for link in db.scalars(select(ShareLink).where(ShareLink.revoked_at.is_not(None))).all():
        if aware(link.revoked_at) < now - timedelta(days=90):
            db.delete(link)
            out["old_links"] += 1
    db.commit()
    return out
