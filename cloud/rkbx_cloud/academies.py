"""Academias: una suscripción para una escuela y sus alumnos (decisión del usuario, 27 diciembre 2026).

- El alumno sube sus sesiones como siempre y el profesor las abre en la misma página de revisión, con el análisis
  mientras suenan, y deja notas en el segundo exacto (:class:`~.db.SessionNote`).
- **Se paga por alumno y mes** (``PRICE_ACADEMY_EUR``: 3 € con IVA, sin mínimo, y más barato desde 15 y 30
  alumnos; decisión del usuario): quien la gestiona elige las plazas y paga en Paddle con una sola suscripción cuya
  cantidad son las plazas, con el precio de su tramo. El aviso de Paddle crea la academia (:func:`apply_subscription`) y, mientras se pague, sigue activa.
- Un administrador puede además activar una a mano en ``/admin#academies`` (plazas, plan y fecha de fin); el panel
  enseña lo que puede costar guardarla (:func:`seat_cost`).
- Mientras la academia está activa, sus cuentas tienen al menos su plan (:func:`live_plan`, que usa
  ``service.effective_plan``). Al acabar o al salir vuelven al suyo, con los días de gracia de siempre.
- Papeles: ``owner`` (la cuenta que la gestiona; no gasta plaza y **conserva su propio plan**: si no, una academia de un
  alumno saldría más barata que el plan Normal), ``teacher`` y ``student`` (cada uno, una plaza).
- El profesor **solo ve lo que el alumno sube desde que entra**, nunca lo anterior ni lo bloqueado por una
  retirada, y no puede descargarlo ni compartirlo. Al salir el alumno, deja de verlo.
- Las notas no salen nunca en los enlaces públicos ni en la demo.
- Cursos, lecciones con sus canciones, entregas y lo que oyen los compañeros: :mod:`.lessons`.

Páginas: ``/academias`` (pública), ``/academia`` (el panel del profesor, ``academia_profesor.html``; o la del alumno y
quien aún no tiene academia, ``academia.html``), ``/academia/alumno/<miembro>/`` (la revisión con las sesiones de un
alumno) y ``/academia/leccion/<lección>/`` (con lo entregado). API: ``/api/v1/academy…``, ``/api/v1/academies/request``, ``/api/v1/admin/academies…``.
"""

from __future__ import annotations

import logging
import secrets
from datetime import datetime, timedelta, timezone
from typing import Callable
from urllib.parse import quote

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, RedirectResponse
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session, object_session
from starlette.background import BackgroundTask

from . import i18n, mail, paddle, service
from .db import Academy, AcademyMember, AcademyRequest, CloudSession, SessionNote, Subscription, User, aware, utcnow
from .founder import ALPHABET
from .mixlight_stages import text, text_block
from .plans import ACADEMY_MAX_SEATS, NORMAL, PRO, academy_tier, academy_tiers, max_session_gb, plans
from .security import EMAIL_RE
from .service import ServiceError
from .settings import Settings

log = logging.getLogger(__name__)

PLANS = (NORMAL, PRO)
# Un cambio de plazas por menos de esto va en el recibo siguiente: cada cobro suelto paga los 0,50 fijos de Paddle, y
# por debajo de 0,65 € Paddle no cobra (decisión del usuario, 27 diciembre 2026)
SMALL_CHARGE_EUR = 5.0
TEACHERS = ("owner", "teacher")
MAX_SEATS = 2000
MAX_NOTES = 200                          # por sesión
NOTE_CHARS = 1000
NOTE_MAIL_EVERY = timedelta(hours=12)    # un aviso por tanda de notas, no uno por nota
KEEP_DAYS = 365                          # peticiones de precio (lo dice la política de privacidad)

EN = {
    "Ese código no existe. Pídeselo otra vez a tu academia.": "That code doesn't exist. Ask your academy for it again.",
    "Esta academia no tiene la suscripción activa": "This academy doesn't have an active subscription",
    "Ya estás en una academia. Sal de ella para entrar en otra.": "You're already in an academy. Leave it to join another one.",
    "Tu academia no tiene plazas libres. Avísales para que las amplíen.": "Your academy has no free places. Let them know so they can add more.",
    "Escribe tu nombre para que tu profesor sepa quién eres": "Enter your name so your teacher knows who you are",
    "No estás en ninguna academia": "You aren't in an academy",
    "La cuenta que gestiona la academia no puede salir de ella": "The account that manages the academy can't leave it",
    "Solo un profesor de la academia puede hacer esto": "Only a teacher at the academy can do this",
    "Solo la cuenta que gestiona la academia puede hacer esto": "Only the account that manages the academy can do this",
    "Gestionas una academia activa. Cuando acabe podrás borrar tu cuenta; si no quieres esperar, escríbenos.":
        "You manage an active academy. You can delete your account once it ends; if you don't want to wait, write to us.",
    "El pago en la web no está disponible todavía. Escríbenos y te la activamos.":
        "Paying online isn't available yet. Write to us and we'll activate it for you.",
    "Escribe el nombre de la academia": "Enter the academy's name",
    "Elige entre 1 y {n} alumnos": "Choose between 1 and {n} students",
    "Tu academia ya está activa": "Your academy is already active",
    "Ya estás en una academia. Sal de ella para crear la tuya.": "You're already in an academy. Leave it to create your own.",
    "Hay {n} cuentas dentro de la academia: quita alguna antes de bajar las plazas":
        "There are {n} accounts in the academy: remove some before reducing the places",
    "La suscripción está cancelada y acaba al final del periodo. Quita la cancelación en «Gestionar suscripción» para cambiar las plazas.":
        "The subscription is cancelled and ends when the period does. Undo the cancellation in “Manage subscription” to change the places.",
    "No se pudieron cambiar las plazas. Inténtalo más tarde.": "The places could not be changed. Please try again later.",
    "Esta academia no se paga en la web": "This academy isn't paid for online",
    "Esta academia la paga su dueño en Paddle: aquí solo se puede parar o reactivar":
        "This academy is paid for by its owner through Paddle: here you can only stop or restart it",
    "Escribe la nota": "Write the note",
    "Esta sesión ya tiene {n} notas, el máximo": "This session already has {n} notes, the maximum",
    "Rellena tu nombre, el correo y la academia": "Fill in your name, email and academy",
    "No hay ninguna cuenta con ese correo": "There is no account with that email",
    "Esa cuenta ya está en una academia": "That account is already in an academy",
    "Datos de la academia no válidos": "Invalid academy details",
    "Profesor": "Teacher",
    "Alumno": "Student",
    "Notas nuevas en tu sesión": "New notes on your session",
    "Tu profesor ha dejado notas en «{name}». Ábrela para escucharla con ellas:\n\n{url}":
        "Your teacher has left notes on “{name}”. Open it to listen with them:\n\n{url}",
    "Sesiones de {name}": "Sessions by {name}",
    "← Academia": "← Academy",
}
i18n.EN.update(EN)
t = i18n.t


# ------------------------------------------------------------------ consultas
def subscription(a: Academy) -> Subscription | None:
    """La suscripción de Paddle que la paga ahora mismo, si la hay."""
    db = object_session(a)
    sub = db.get(Subscription, a.subscription_id) if db is not None and a.subscription_id else None
    return sub if sub is not None and sub.status in paddle.ACTIVE_STATUSES else None


def is_live(a: Academy, now: datetime | None = None) -> bool:
    if a.disabled_at is not None:
        return False
    if a.subscription_id:                          # manda el pago, no la fecha
        return subscription(a) is not None
    return a.until is None or aware(a.until) > (now or utcnow())


def membership(db: Session, user: User) -> tuple[AcademyMember, Academy] | None:
    row = db.execute(select(AcademyMember, Academy).join(Academy, Academy.id == AcademyMember.academy_id)
                     .where(AcademyMember.user_id == user.id)).first()
    return (row[0], row[1]) if row else None


def live_plan(user: User) -> str | None:
    """Plan que le da su academia, si está activa (a quien la gestiona, ninguno: conserva el suyo)."""
    db = object_session(user)
    found = membership(db, user) if db is not None else None
    return found[1].plan if found and found[0].role != "owner" and is_live(found[1]) else None


def used_seats(db: Session, a: Academy) -> int:
    return db.scalar(select(func.count()).select_from(AcademyMember)
                     .where(AcademyMember.academy_id == a.id, AcademyMember.role != "owner")) or 0


def seat_cost(s: Settings) -> dict[str, float]:
    """Lo que puede costar al mes guardar las sesiones de una cuenta, en el peor caso (€)."""
    gb = max_session_gb(s) * s.storage_cost_eur_gb_month
    return {k: round(plans(s)[k].max_sessions * gb, 2) for k in PLANS}


def teacher_of(db: Session, user: User) -> tuple[AcademyMember, Academy]:
    found = membership(db, user)
    if found is None or found[0].role not in TEACHERS:
        raise ServiceError(403, "Solo un profesor de la academia puede hacer esto")
    if not is_live(found[1]):
        raise ServiceError(403, "Esta academia no tiene la suscripción activa")
    return found


def _member(db: Session, a: Academy, member_id: str) -> AcademyMember:
    m = db.get(AcademyMember, member_id)
    if m is None or m.academy_id != a.id:
        raise ServiceError(404, "No existe")
    return m


def student(db: Session, user: User, member_id: str) -> AcademyMember:
    """Alumno de la academia en la que ``user`` es profesor (las sesiones de otro profesor no se ven)."""
    m = _member(db, teacher_of(db, user)[1], member_id)
    if m.role != "student":
        raise ServiceError(404, "No existe")
    return m


def visible(m: AcademyMember):
    """Sesiones de un alumno que ve su profesor: las subidas desde que entró, salvo las bloqueadas."""
    return (CloudSession.user_id == m.user_id, CloudSession.status == "ready",
            CloudSession.blocked_at.is_(None), CloudSession.created_at >= m.joined_at)


def student_sessions(db: Session, user: User, member_id: str) -> list[CloudSession]:
    m = student(db, user, member_id)
    return list(db.scalars(select(CloudSession).where(*visible(m))
                              .order_by(CloudSession.started_at.desc(), CloudSession.created_at.desc())))


def student_session(db: Session, user: User, member_id: str, cs_id: str) -> CloudSession:
    m = student(db, user, member_id)
    cs = db.scalar(select(CloudSession).where(CloudSession.id == cs_id, *visible(m)))
    if cs is None:
        raise ServiceError(404, "No existe")
    return cs


# ------------------------------------------------------------------ alumno y profesor
def new_code() -> str:
    return "ACAD-" + "-".join("".join(secrets.choice(ALPHABET) for _ in range(4)) for _ in range(2))


def join(s: Settings, db: Session, user: User, code: str, name: str, course: str | None = None) -> None:
    a = db.scalar(select(Academy).where(Academy.code == text(code, 32).upper()))
    if a is None:
        raise ServiceError(404, "Ese código no existe. Pídeselo otra vez a tu academia.")
    if not is_live(a):
        raise ServiceError(403, "Esta academia no tiene la suscripción activa")
    if membership(db, user) is not None:
        raise ServiceError(409, "Ya estás en una academia. Sal de ella para entrar en otra.")
    name = text(name, 80)
    if not name:
        raise ServiceError(400, "Escribe tu nombre para que tu profesor sepa quién eres")
    if used_seats(db, a) >= a.seats:
        raise ServiceError(409, "Tu academia no tiene plazas libres. Avísales para que las amplíen.")
    m = AcademyMember(academy_id=a.id, user_id=user.id, name=name)
    db.add(m)
    db.flush()
    from .lessons import enrol
    enrol(db, a, m, course)
    service.refresh_limit_state(s, db, user)
    db.commit()


def remove(s: Settings, db: Session, m: AcademyMember) -> None:
    user = db.get(User, m.user_id)
    db.delete(m)
    db.flush()
    service.refresh_limit_state(s, db, user)
    db.commit()


def close_own(db: Session, user: User) -> None:
    """Antes de borrar una cuenta: si gestiona una academia en marcha, primero hay que cerrarla (sus alumnos
    dependen de ella); si ya no está activa, se borra con la cuenta."""
    found = membership(db, user)
    if found is None or found[0].role != "owner":
        return
    if is_live(found[1]):
        raise ServiceError(409, "Gestionas una academia activa. Cuando acabe podrás borrar tu cuenta; si no quieres esperar, escríbenos.")
    db.delete(found[1])
    db.flush()


def info(s: Settings, db: Session, user: User) -> dict | None:
    """Lo que ve en ``/academia``: el alumno, su academia y sus lecciones; un profesor, sus alumnos, cursos y lecciones."""
    from . import lessons
    found = membership(db, user)
    if found is None:
        return None
    me, a = found
    out = {"name": a.name, "role": me.role, "active": is_live(a),
           "until": aware(a.until).isoformat() if a.until else None, "plan_label": t(plans(s)[a.plan].label)}
    if me.role == "owner":
        sub = subscription(a)
        out |= {"used_seats": used_seats(db, a), "paid": sub is not None,
                "renews": aware(sub.current_period_end).isoformat() if sub and sub.current_period_end else None,
                "ending": bool(sub and sub.scheduled_change)}
    if not is_live(a):
        return out
    if me.role not in TEACHERS:
        return out | lessons.student_overview(db, me, a)
    reviewed = select(SessionNote.session_id).where(SessionNote.by_teacher.is_(True))
    members = []
    for m, u in db.execute(select(AcademyMember, User).join(User, User.id == AcademyMember.user_id)
                           .where(AcademyMember.academy_id == a.id).order_by(AcademyMember.joined_at)):
        if m.role != "student":                  # lo que sube otro profesor no se ve
            members.append({"id": m.id, "name": m.name or "", "email": u.email, "role": m.role, "me": m.id == me.id})
            continue
        count, last = db.execute(select(func.count(), func.max(CloudSession.created_at)).where(*visible(m))).one()
        pending = db.scalar(select(func.count()).select_from(CloudSession)
                            .where(*visible(m), CloudSession.id.not_in(reviewed)))
        members.append({"id": m.id, "name": m.name or "", "email": u.email, "role": m.role, "me": False,
                        "joined_at": aware(m.joined_at).isoformat(), "sessions": count, "pending": pending, "last_at": aware(last).isoformat() if last else None,
                        "url": i18n.url(f"/academia/alumno/{m.id}/")})
    return out | {"code": a.code, "seats": a.seats, "used_seats": used_seats(db, a), "members": members,
                  "invite_url": f"{s.base_url.rstrip('/')}/academia?codigo={a.code}"} | lessons.teacher_overview(s, db, a, members)


# ------------------------------------------------------------------ pago (Paddle)
def offer(s: Settings) -> dict:
    """Precio de la web. ``available``: se puede pagar (en sandbox, solo los administradores: :func:`can_buy`)."""
    tiers = academy_tiers(s)
    p = tiers[0]
    return {"tiers": [{"from": x.first, "price_eur": x.price_eur,
                       "off_pct": round(100 * (1 - x.price_eur / p.price_eur))} for x in tiers],
            "max_sessions": p.max_sessions, "max_session_s": p.max_session_s,
            "max_seats": ACADEMY_MAX_SEATS, "small_charge_eur": SMALL_CHARGE_EUR, "available": _configured(s) and s.paddle_env == "production"}


def _configured(s: Settings) -> bool:
    return bool(s.paddle_client_token) and all(x.paddle_price_id for x in academy_tiers(s))


def can_buy(s: Settings, user: User) -> bool:
    return _configured(s) and (s.paddle_env == "production" or bool(user.is_admin))


def _seats(value) -> int:
    try:
        n = int(value)
    except (TypeError, ValueError):
        n = 0
    if not 1 <= n <= ACADEMY_MAX_SEATS:
        raise ServiceError(400, "Elige entre 1 y {n} alumnos", params={"n": ACADEMY_MAX_SEATS})
    return n


def _fits(db: Session, a: Academy, seats: int) -> None:
    used = used_seats(db, a)
    if seats < used:
        raise ServiceError(409, "Hay {n} cuentas dentro de la academia: quita alguna antes de bajar las plazas", params={"n": used})


def checkout(s: Settings, db: Session, user: User, data: dict) -> dict:
    """Datos con los que la página abre el pago de Paddle. La academia se crea al llegar el aviso de pago."""
    if not can_buy(s, user):
        raise ServiceError(409, "El pago en la web no está disponible todavía. Escríbenos y te la activamos.")
    name, seats, found = text(data.get("name"), 120), _seats(data.get("seats")), membership(db, user)
    if found is not None:                          # la que gestiona y se acabó: se renueva con sus alumnos
        if found[0].role != "owner":
            raise ServiceError(409, "Ya estás en una academia. Sal de ella para crear la tuya.")
        if is_live(found[1]) or subscription(found[1]) is not None:
            raise ServiceError(409, "Tu academia ya está activa")
        _fits(db, found[1], seats)
        name = name or found[1].name
    if not name:
        raise ServiceError(400, "Escribe el nombre de la academia")
    return {"env": s.paddle_env, "client_token": s.paddle_client_token, "price_id": academy_tier(s, seats).paddle_price_id,
            "quantity": seats, "email": user.email, "custom_data": {"user_id": user.id, "academy": name}}


def apply_subscription(s: Settings, db: Session, user: User, sub: Subscription, seats: int, name) -> str:
    """Aviso de Paddle sobre la suscripción de una academia: la crea, la renueva o cambia sus plazas."""
    a = db.scalar(select(Academy).where(Academy.subscription_id == sub.id))
    if a is None:
        if sub.status not in paddle.ACTIVE_STATUSES:
            return f"{user.email}: academia {sub.status}"
        found = membership(db, user)
        if found is not None and (found[0].role != "owner" or subscription(found[1]) is not None):
            # no debería pasar (`checkout` lo impide); ha pagado, así que hay que mirarlo a mano
            log.error("Suscripción de academia %s de %s: ya está en la academia %s", sub.id, user.email, found[1].id)
            mail.send(s, s.support_email, f"[{s.brand_name}] Una academia ha pagado y no se ha podido activar",
                      f"{user.email} ha pagado la suscripción {sub.id} ({seats} plazas), pero su cuenta ya está en otra "
                      f"academia ({found[1].name}). Devuélvele el pago en Paddle o cambia su cuenta en {s.base_url}/admin#academies")
            return f"{user.email}: ya está en otra academia"
        if found is not None:
            a = found[1]
        else:
            a = Academy(code=new_code(), name=text(name, 120) or user.email, plan=NORMAL, seats=seats)
            db.add(a)
            db.flush()
            db.add(AcademyMember(academy_id=a.id, user_id=user.id, role="owner"))
        a.subscription_id, a.plan, a.until, a.disabled_at = sub.id, NORMAL, None, None
    a.seats = seats
    db.flush()
    return f"{user.email}: academia {a.name}, {sub.status}, {seats} plazas"


def _due_now(s: Settings, sub: Subscription, before: int, after: int) -> float:
    """Lo que Paddle cobraría hoy por el cambio (negativo = a favor de la academia)."""
    left = 1.0
    if sub.current_period_end:
        left = min(1.0, max(0.0, (aware(sub.current_period_end) - utcnow()) / timedelta(days=30)))
    return left * (after * academy_tier(s, after).price_eur - before * academy_tier(s, before).price_eur)


def change_seats(s: Settings, db: Session, user: User, value) -> bool:
    """→ si la diferencia se cobra ahora (si no, va en el recibo siguiente)."""
    found = membership(db, user)
    if found is None or found[0].role != "owner":
        raise ServiceError(403, "Solo la cuenta que gestiona la academia puede hacer esto")
    a, seats = found[1], _seats(value)
    sub = subscription(a)
    if sub is None or not sub.price_ids or not s.paddle_api_key:
        raise ServiceError(409, "Esta academia no se paga en la web")
    if sub.scheduled_change:
        raise ServiceError(409, "La suscripción está cancelada y acaba al final del periodo. Quita la cancelación en "
                                "«Gestionar suscripción» para cambiar las plazas.")
    _fits(db, a, seats)
    if seats == a.seats:
        return False
    # sin salir de su tramo conserva su precio, aunque el de la web haya cambiado
    tier = academy_tier(s, seats)
    price = sub.price_ids[0] if tier == academy_tier(s, a.seats) else tier.paddle_price_id
    if not price:
        raise ServiceError(409, "Esta academia no se paga en la web")
    now = _due_now(s, sub, a.seats, seats) >= SMALL_CHARGE_EUR
    try:
        res = paddle.change_quantity(s.paddle_env, s.paddle_api_key, sub.id, price, seats, now=now)
    except Exception as e:  # noqa: BLE001
        if "declined" in f"{e} {getattr(e, 'code', '')}".lower():
            raise ServiceError(402, "Tu banco ha rechazado el cobro de la diferencia. Revisa el método de pago en "
                                    "«Gestionar suscripción» y vuelve a intentarlo.") from e
        log.exception("Plazas de la academia en Paddle")
        raise ServiceError(502, "No se pudieron cambiar las plazas. Inténtalo más tarde.") from e
    data = res.get("data") if isinstance(res, dict) else None
    if data and data.get("id") == sub.id:          # sin esperar al aviso
        service._apply_subscription(s, db, data, utcnow())
    db.commit()
    return now


def monthly_income(s: Settings, db: Session) -> float:
    return sum(a.seats * academy_tier(s, a.seats).price_eur
               for a in db.scalars(select(Academy).where(Academy.subscription_id.is_not(None))) if subscription(a))


# ------------------------------------------------------------------ notas
def list_notes(db: Session, cs: CloudSession, user: User) -> list[dict]:
    rows = db.execute(select(SessionNote, AcademyMember.name)
                      .outerjoin(AcademyMember, AcademyMember.user_id == SessionNote.author_id)
                      .where(SessionNote.session_id == cs.id).order_by(SessionNote.t, SessionNote.created_at))
    return [{"id": n.id, "t": n.t, "text": n.text, "mine": n.author_id == user.id, "by_teacher": n.by_teacher,
             "author": name or t("Profesor" if n.by_teacher else "Alumno"),
             "created_at": aware(n.created_at).isoformat()} for n, name in rows]


def add_note(db: Session, cs: CloudSession, user: User, data: dict) -> bool:
    """Guarda la nota. Devuelve si hay que avisar al alumno (primera nota de su profesor en un rato)."""
    body = text_block(data.get("text"))
    if not body:
        raise ServiceError(400, "Escribe la nota")
    try:
        at = float(data.get("t"))
    except (TypeError, ValueError):
        at = -1.0
    if not 0 <= at <= (cs.duration_s or 6 * 3600) + 1:              # también fuera nan e inf
        raise ServiceError(400, "JSON no válido")
    n = db.scalar(select(func.count()).select_from(SessionNote).where(SessionNote.session_id == cs.id))
    if n >= MAX_NOTES:
        raise ServiceError(409, "Esta sesión ya tiene {n} notas, el máximo", params={"n": MAX_NOTES})
    teacher = cs.user_id != user.id
    recent = db.scalar(select(func.max(SessionNote.created_at))
                       .where(SessionNote.session_id == cs.id, SessionNote.by_teacher.is_(True)))
    db.add(SessionNote(session_id=cs.id, author_id=user.id, by_teacher=teacher, t=round(at, 2), text=body))
    db.commit()
    return teacher and (recent is None or aware(recent) < utcnow() - NOTE_MAIL_EVERY)


def delete_note(db: Session, cs: CloudSession, user: User, note_id: str) -> None:
    n = db.get(SessionNote, note_id)
    if n is None or n.session_id != cs.id or n.author_id != user.id:
        raise ServiceError(404, "No existe")
    db.delete(n)
    db.commit()


def note_counts(db: Session, user: User) -> dict[str, int]:
    """Notas de cada sesión propia."""
    return dict(db.execute(select(SessionNote.session_id, func.count())
                           .join(CloudSession, CloudSession.id == SessionNote.session_id)
                           .where(CloudSession.user_id == user.id).group_by(SessionNote.session_id)).all())


def export(db: Session, user: User) -> dict:
    from . import lessons
    found = membership(db, user)
    notes = db.scalars(select(SessionNote).outerjoin(CloudSession, CloudSession.id == SessionNote.session_id)
                       .where((SessionNote.author_id == user.id) | (CloudSession.user_id == user.id)))
    return {"academy": {"name": found[1].name, "role": found[0].role, "your_name": found[0].name,
                        "joined_at": aware(found[0].joined_at).isoformat(), "submissions": lessons.export(db, user)} if found else None,
            "notes": [{"session": n.session_id, "t": n.t, "text": n.text, "mine": n.author_id == user.id,
                       "created_at": aware(n.created_at).isoformat()} for n in notes]}


def cleanup(db: Session, now: datetime) -> int:
    return db.execute(delete(AcademyRequest).where(AcademyRequest.created_at < now - timedelta(days=KEEP_DAYS))).rowcount


# ------------------------------------------------------------------ administración
def _settings(data: dict) -> dict:
    """Campos que pone un administrador; solo los que vienen."""
    out: dict = {}

    def need(ok) -> None:
        if not ok:
            raise ValueError

    try:
        if "name" in data:
            out["name"] = text(data["name"], 120)
            need(out["name"])
        if "plan" in data:
            need(data["plan"] in PLANS)
            out["plan"] = data["plan"]
        if "seats" in data:
            out["seats"] = int(data["seats"])
            need(1 <= out["seats"] <= MAX_SEATS)
        if "until" in data:                      # AAAA-MM-DD, ese día incluido
            out["until"] = (datetime.strptime(str(data["until"]), "%Y-%m-%d").replace(tzinfo=timezone.utc)
                            + timedelta(days=1)) if data["until"] else None
        if "active" in data:
            out["disabled_at"] = None if data["active"] else utcnow()
    except (TypeError, ValueError):
        raise ServiceError(400, "Datos de la academia no válidos")
    return out


def create(s: Settings, db: Session, data: dict) -> Academy:
    fields = _settings(data)
    if not {"name", "plan", "seats"} <= fields.keys():
        raise ServiceError(400, "Datos de la academia no válidos")
    owner = db.scalar(select(User).where(User.email == text(data.get("email"), 320).lower()))
    if owner is None:
        raise ServiceError(404, "No hay ninguna cuenta con ese correo")
    if membership(db, owner) is not None:
        raise ServiceError(409, "Esa cuenta ya está en una academia")
    a = Academy(code=new_code(), **fields)
    db.add(a)
    db.flush()
    db.add(AcademyMember(academy_id=a.id, user_id=owner.id, role="owner"))
    db.commit()
    return a


def admin_list(s: Settings, db: Session) -> dict:
    out = []
    for a in db.scalars(select(Academy).order_by(Academy.created_at.desc())):
        owner = db.scalar(select(User.email).join(AcademyMember, AcademyMember.user_id == User.id)
                          .where(AcademyMember.academy_id == a.id, AcademyMember.role == "owner"))
        out.append({"id": a.id, "name": a.name, "email": owner, "code": a.code, "plan": a.plan, "seats": a.seats,
                    "used_seats": used_seats(db, a), "active": a.disabled_at is None, "paid": subscription(a) is not None, "live": is_live(a),
                    "until": (aware(a.until) - timedelta(days=1)).date().isoformat() if a.until else None,
                    "created_at": aware(a.created_at).isoformat()})
    keys = ("id", "status", "lang", "name", "email", "academy", "students", "message")
    requests = [{"created_at": aware(r.created_at).isoformat(), **{k: getattr(r, k) for k in keys}}
                for r in db.scalars(select(AcademyRequest).order_by(AcademyRequest.created_at.desc()).limit(300))]
    return {"academies": out, "requests": requests, "seat_cost": seat_cost(s),
            "tiers": offer(s)["tiers"]}


def metrics(db: Session) -> dict:
    return {"academies": sum(is_live(a) for a in db.scalars(select(Academy))),
            "academy_students": db.scalar(select(func.count()).select_from(AcademyMember)
                                          .where(AcademyMember.role == "student")) or 0,
            "open_academies": db.scalar(select(func.count()).select_from(AcademyRequest)
                                        .where(AcademyRequest.status == "open")) or 0}


# ------------------------------------------------------------------ rutas
def register(app: FastAPI, auth: Callable, require_confirmed: Callable, limit: Callable, body_json: Callable,
             page: Callable, review_page: Callable, own_session: Callable, serve_asset: Callable,
             public_json: Callable) -> None:
    s = app.state.settings
    Session_ = app.state.sessionmaker

    def require_admin(request: Request, db: Session) -> None:
        if not auth(request, db).is_admin:
            raise ServiceError(403, "Solo un administrador puede hacer esto")

    # -------------------------------------------------------- páginas
    @app.get("/academias")
    def academies_page(request: Request):
        return page("academias.html", request, index=True)

    @app.get("/academias/")
    def academies_slash(request: Request):
        q = request.url.query
        return RedirectResponse(i18n.url("/academias") + (f"?{q}" if q else ""), status_code=301)

    @app.get("/academia")
    def academy_page(request: Request, codigo: str | None = None, plazas: str | None = None, curso: str | None = None,
                     leccion: str | None = None):
        with Session_() as db:
            user = auth(request, db, required=False)
            if user is None:
                group = f"&curso={quote(curso)}" if curso else ""
                q = f"?codigo={quote(codigo)}{group}" if codigo else f"?plazas={quote(plazas)}" if plazas else f"?leccion={quote(leccion)}" if leccion else ""
                back = i18n.url("/academia" + q)
                new = "&registro=1" if codigo or plazas else ""               # con una invitación o para crear una: casi nunca tiene cuenta
                return RedirectResponse(i18n.url(f"/entrar?next={quote(back, safe='/')}{new}"), status_code=303)
            found = membership(db, user)
            teaches = found is not None and found[0].role in TEACHERS and is_live(found[1])
        return page("academia_profesor.html" if teaches else "academia.html", request)

    @app.get("/academia/alumno/{member_id}/")
    def student_page(request: Request, member_id: str):
        from html import escape
        with Session_() as db:
            user = auth(request, db, required=False)
            if user is None:
                return RedirectResponse(i18n.url("/entrar"), status_code=303)
            m = student(db, user, member_id)
            name = m.name or db.get(User, m.user_id).email
        return review_page(request, f'<b>{escape(t("Sesiones de {name}", name=name))}</b>'
                                    f'<a href="{i18n.url("/academia")}" style="color:#22E5FF">{t("← Academia")}</a>')

    # -------------------------------------------------------- revisión de un alumno (rutas relativas de review.html)
    @app.get("/academia/alumno/{member_id}/api/sessions")
    def student_list(request: Request, member_id: str):
        with Session_() as db:
            return JSONResponse([service.review_list_item(cs) | {"notes": True}
                                 for cs in student_sessions(db, auth(request, db), member_id)])

    @app.get("/academia/alumno/{member_id}/api/session/{cs_id}")
    def student_one(request: Request, member_id: str, cs_id: str):
        with Session_() as db:
            return public_json(service.session_json_for_review(student_session(db, auth(request, db), member_id, cs_id)))

    def notes_routes(base: str, find: Callable) -> None:
        """Las notas de una sesión, igual para su dueño (``/r/``) y para el profesor (``/academia/alumno/…``)."""
        @app.get(base + "/api/notes/{cs_id}", name=f"notes_list{len(base)}")
        def notes(request: Request, cs_id: str):
            with Session_() as db:
                user = auth(request, db)
                return JSONResponse(list_notes(db, find(request, db, user, cs_id), user))

        @app.post(base + "/api/notes/{cs_id}", name=f"notes_add{len(base)}")
        async def note_add(request: Request, cs_id: str):
            data = await body_json(request)
            with Session_() as db:
                user = auth(request, db)
                cs = find(request, db, user, cs_id)
                task = None
                if add_note(db, cs, user, data):
                    owner = db.get(User, cs.user_id).email
                    name = service.review_list_item(cs)["name"] or cs.source or cs.stem
                    link = s.base_url.rstrip("/") + i18n.url(f"/r/?s={cs.id}")
                    task = BackgroundTask(mail.send, s, owner, f"[{s.brand_name}] {t('Notas nuevas en tu sesión')}",
                                          t("Tu profesor ha dejado notas en «{name}». Ábrela para escucharla con ellas:"
                                            "\n\n{url}", name=name, url=link))
                return JSONResponse(list_notes(db, cs, user), background=task)

        @app.delete(base + "/api/notes/{cs_id}/{note_id}", name=f"notes_del{len(base)}")
        def note_delete(request: Request, cs_id: str, note_id: str):
            with Session_() as db:
                user = auth(request, db)
                cs = find(request, db, user, cs_id)
                delete_note(db, cs, user, note_id)
                return JSONResponse(list_notes(db, cs, user))

    from . import lessons
    lessons.register(app, auth, limit, body_json, review_page, serve_asset, public_json, notes_routes)
    notes_routes("/r", lambda request, db, user, cs_id: own_session(db, user, cs_id))
    notes_routes("/academia/alumno/{member_id}", lambda request, db, user, cs_id:
                 student_session(db, user, request.path_params["member_id"], cs_id))

    @app.get("/academia/alumno/{member_id}/{kind}/{cs_id}")
    def student_asset(request: Request, member_id: str, kind: str, cs_id: str):
        if kind not in ("audio", "peaks", "mixer"):
            raise ServiceError(404, "No existe")
        with Session_() as db:
            return serve_asset(student_session(db, auth(request, db), member_id, cs_id), kind, public=True)

    # -------------------------------------------------------- API: mi academia
    @app.get("/api/v1/academy")
    def mine(request: Request):
        with Session_() as db:
            user = auth(request, db)
            return {"academy": info(s, db, user), "offer": offer(s) | {"available": can_buy(s, user),
                                                                    "live": s.paddle_env == "production"}}

    @app.post("/api/v1/academy/checkout")
    async def buy(request: Request):
        data = await body_json(request)
        with Session_() as db:
            user = auth(request, db)
            require_confirmed(user)
            return checkout(s, db, user, data)

    @app.post("/api/v1/academy/seats")
    async def seats_route(request: Request):
        limit(request, "academy_seats", 20, 600)
        data = await body_json(request)
        with Session_() as db:
            user = auth(request, db)
            now = change_seats(s, db, user, data.get("seats"))
            return {"academy": info(s, db, user), "charged_now": now}

    @app.post("/api/v1/academy/join")
    async def join_route(request: Request):
        limit(request, "academy_join", 10, 600)
        data = await body_json(request)
        with Session_() as db:
            user = auth(request, db)
            require_confirmed(user)
            join(s, db, user, data.get("code"), data.get("name"), data.get("course"))
            return {"academy": info(s, db, user)}

    @app.post("/api/v1/academy/leave")
    def leave(request: Request):
        with Session_() as db:
            found = membership(db, auth(request, db))
            if found is None:
                raise ServiceError(404, "No estás en ninguna academia")
            if found[0].role == "owner":
                raise ServiceError(409, "La cuenta que gestiona la academia no puede salir de ella")
            remove(s, db, found[0])
        return {"ok": True}

    @app.post("/api/v1/academy/code")
    def change_code(request: Request):
        """Código nuevo: el anterior deja de valer para entrar (quien ya está sigue dentro)."""
        with Session_() as db:
            user = auth(request, db)
            me, a = teacher_of(db, user)
            if me.role != "owner":
                raise ServiceError(403, "Solo la cuenta que gestiona la academia puede hacer esto")
            a.code = new_code()
            db.commit()
            return {"academy": info(s, db, user)}

    @app.post("/api/v1/academy/members/{member_id}")
    async def set_role(request: Request, member_id: str):
        data = await body_json(request)
        with Session_() as db:
            user = auth(request, db)
            me, a = teacher_of(db, user)
            m = _member(db, a, member_id)
            if me.role != "owner" or m.role == "owner":
                raise ServiceError(403, "Solo la cuenta que gestiona la academia puede hacer esto")
            if data.get("role") not in ("teacher", "student"):
                raise ServiceError(400, "Acción no válida")
            m.role = data["role"]
            db.commit()
            return {"academy": info(s, db, user)}

    @app.delete("/api/v1/academy/members/{member_id}")
    def remove_member(request: Request, member_id: str):
        with Session_() as db:
            user = auth(request, db)
            me, a = teacher_of(db, user)
            m = _member(db, a, member_id)
            if m.role != "student" and (me.role != "owner" or m.role == "owner"):
                raise ServiceError(403, "Solo la cuenta que gestiona la academia puede hacer esto")
            remove(s, db, m)
            return {"academy": info(s, db, user)}

    # -------------------------------------------------------- pedir precio
    @app.post("/api/v1/academies/request")
    async def ask(request: Request):
        limit(request, "academies", 5, 3600)
        data = await body_json(request)
        if data.get("website"):                 # casilla que solo rellenan los robots
            return {"ok": True}
        fields = {k: text(data.get(k), n) or None for k, n in
                  (("name", 120), ("email", 320), ("academy", 160), ("students", 60))}
        if not (fields["name"] and fields["email"] and fields["academy"]):
            raise ServiceError(400, "Rellena tu nombre, el correo y la academia")
        fields["email"] = fields["email"].lower()
        if not EMAIL_RE.match(fields["email"]):
            raise ServiceError(400, "Correo no válido")
        with Session_() as db:
            r = AcademyRequest(lang=i18n.current(), message=text_block(data.get("message")), **fields)
            db.add(r)
            db.commit()
            body = (f"Academia: {r.academy}\nAlumnos: {r.students or '—'}\nNombre: {r.name}\nCorreo: {r.email}\n"
                    f"Idioma: {'inglés' if r.lang == 'en' else 'español'}\n\nMensaje:\n{r.message or '—'}\n\n"
                    f"Contéstale. Las academias se activan solas al pagar en {s.base_url}/academia; a mano, en "
                    f"{s.base_url}/admin#academies")
            subject = f"[{s.brand_name}] Una academia pregunta: {r.academy}"
        return JSONResponse({"ok": True}, background=BackgroundTask(mail.send, s, s.support_email, subject, body))

    # -------------------------------------------------------- panel de administración
    @app.get("/api/v1/admin/academies")
    def admin_academies(request: Request):
        with Session_() as db:
            require_admin(request, db)
            return admin_list(s, db)

    @app.post("/api/v1/admin/academies")
    async def admin_create(request: Request):
        data = await body_json(request)
        with Session_() as db:
            require_admin(request, db)
            create(s, db, data)
            return admin_list(s, db)

    @app.post("/api/v1/admin/academies/requests/{req_id}")
    async def admin_request(request: Request, req_id: str):
        data = await body_json(request)
        if data.get("status") not in ("open", "done"):
            raise ServiceError(400, "Acción no válida")
        with Session_() as db:
            require_admin(request, db)
            r = db.get(AcademyRequest, req_id)
            if r is None:
                raise ServiceError(404, "No existe")
            r.status = data["status"]
            db.commit()
            return admin_list(s, db)

    @app.delete("/api/v1/admin/academies/requests/{req_id}")
    def admin_request_delete(request: Request, req_id: str):
        with Session_() as db:
            require_admin(request, db)
            r = db.get(AcademyRequest, req_id)
            if r is None:
                raise ServiceError(404, "No existe")
            db.delete(r)
            db.commit()
            return admin_list(s, db)

    @app.post("/api/v1/admin/academies/{academy_id}")
    async def admin_edit(request: Request, academy_id: str):
        data = await body_json(request)
        with Session_() as db:
            require_admin(request, db)
            a = db.get(Academy, academy_id)
            if a is None:
                raise ServiceError(404, "No existe")
            if subscription(a) is not None and set(data) - {"active"}:
                raise ServiceError(409, "Esta academia la paga su dueño en Paddle: aquí solo se puede parar o reactivar")
            for k, v in _settings(data).items():
                setattr(a, k, v)
            db.commit()
            return admin_list(s, db)
