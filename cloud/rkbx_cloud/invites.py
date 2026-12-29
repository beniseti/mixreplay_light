"""Alumnos que entran en una academia por correo (decisión del usuario, 28 diciembre 2026; sustituye al enlace con código).

- Un profesor escribe los correos de sus alumnos (:func:`add`) y a cada uno le llega el suyo, con un enlace personal.
  La invitación guarda la plaza hasta que entra, se quita o pasan ``INVITE_DAYS`` días.
- **Quien se registra desde ese enlace no confirma el correo**: el enlace solo ha llegado a ese buzón, así que abrirlo ya
  demuestra que es suyo (:func:`sign_up`). Por eso el enlace nunca se enseña al profesor, solo se guarda su resumen y el
  correo de la cuenta es el de la invitación, sin poder cambiarlo.
- Quien ya tenía cuenta entra con ella y acepta (:func:`accept`): su profesor pasa a ver lo que suba, y eso lo decide él.
  Con el correo confirmado la ve también en ``/academia``, sin el enlace.
"""

from __future__ import annotations

import re
from datetime import datetime, timedelta
from typing import Callable

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session
from starlette.background import BackgroundTask

from . import academies, i18n, mail, service
from .db import Academy, AcademyCourse, AcademyCourseMember, AcademyInvite, AcademyMember, User, aware, utcnow
from .mixlight_stages import text
from .security import EMAIL_RE, hash_password, new_token, token_hash
from .service import ServiceError
from .settings import Settings

INVITE_DAYS = 30
RESEND_EVERY = timedelta(minutes=10)

EN = {
    "Escribe el correo de tus alumnos, uno por línea": "Enter your students' email addresses, one per line",
    "Revisa esta línea, no tiene un correo válido: {line}": "Check this line, it has no valid email address: {line}",
    "Plazas libres: {free}. Has escrito {n} alumnos: amplía las plazas o quita alguno.":
        "Free places: {free}. You entered {n} students: add places or remove some of them.",
    "Esta invitación ya no vale. Pide a tu profesor que te añada otra vez.":
        "This invitation is no longer valid. Ask your teacher to add you again.",
    "Este enlace ya se ha usado o ha caducado. Si ya tienes cuenta, entra con ella; si no, pide a tu profesor que te añada otra vez.":
        "This link has already been used or has expired. If you already have an account, sign in; if not, ask your teacher to add you again.",
    "Esta invitación es para {email}. Entra con esa cuenta.": "This invitation is for {email}. Sign in with that account.",
    "Acabamos de enviar esa invitación. Espera unos minutos para repetirla.":
        "We have just sent that invitation. Wait a few minutes before sending it again.",
    "{academy} te ha añadido a su academia": "{academy} has added you to its academy",
    "Hola, {name}:": "Hi {name},",
    "Hola:": "Hi,",
    "{academy} te ha añadido a su academia en {brand}. Aquí creas tu cuenta y entras, con el plan incluido:\n\n{link}\n\n"
    "Regístrate con esta dirección de correo; no hay que confirmarla después. Si ya tienes cuenta, entra con ella en el "
    "mismo enlace.\n\nEl enlace es personal y vale {days} días. Si no conoces a esta academia, ignora este correo.\n\nDudas: {support}":
        "{academy} has added you to its academy on {brand}. Create your account and join here, with the plan included:\n\n{link}\n\n"
        "Sign up with this email address; you won't have to confirm it afterwards. If you already have an account, use it to "
        "sign in at the same link.\n\nThe link is personal and works for {days} days. If you don't know this academy, ignore "
        "this email.\n\nQuestions: {support}",
}
i18n.EN.update(EN)
t = i18n.t

_EMAIL = re.compile(r"[^\s<>,;|\"'()]+@[^\s<>,;|\"'()]+")


def parse(raw) -> list[tuple[str, str]]:
    """«Marta Ruiz, marta@…», «marta@… Marta Ruiz», «Marta <marta@…>»: uno por línea → [(correo, nombre)]. Una línea
    con varios correos (lo que se copia del «Para» de un correo) los separa."""
    out: dict[str, str] = {}
    for line in str(raw or "")[:200_000].splitlines():
        found = _EMAIL.findall(line)
        parts = re.split(r"[,;]", line) if len(found) > 1 else [line]
        for part in parts:
            if not part.strip(" \t,;"):
                continue
            m = _EMAIL.search(part)
            email = m.group().lower() if m else ""
            if not EMAIL_RE.match(email) or len(email) > 320:
                raise ServiceError(400, "Revisa esta línea, no tiene un correo válido: {line}", params={"line": text(part, 60)})
            name = text(re.sub(r"[\s<>,;|\"()]+", " ", part[:m.start()] + " " + part[m.end():]).strip(" -–:"), 80)
            out[email] = out.get(email) or name
    return list(out.items())


def _fresh(now: datetime | None = None):
    return AcademyInvite.sent_at > (now or utcnow()) - timedelta(days=INVITE_DAYS)


def pending(db: Session, a: Academy) -> list[AcademyInvite]:
    return list(db.scalars(select(AcademyInvite).where(AcademyInvite.academy_id == a.id, _fresh())
                           .order_by(AcademyInvite.sent_at.desc(), AcademyInvite.email)))


def taken_seats(db: Session, a: Academy) -> int:
    """Plazas ocupadas o guardadas para alguien que aún no ha entrado."""
    return academies.used_seats(db, a) + (db.scalar(select(func.count()).select_from(AcademyInvite)
                                                    .where(AcademyInvite.academy_id == a.id, _fresh())) or 0)


def public(inv: AcademyInvite) -> dict:
    return {"id": inv.id, "email": inv.email, "name": inv.name or "", "course": inv.course_id,
            "at": aware(inv.sent_at).isoformat(), "failed": inv.failed}


def _letter(s: Settings, a: Academy, inv: AcademyInvite) -> tuple[str, str, str, str]:
    """Pone un enlace nuevo a la invitación (el anterior deja de valer) y escribe su correo → (id, para, asunto, texto)."""
    token = new_token()
    inv.token_hash, inv.sent_at, inv.failed = token_hash(token), utcnow(), False
    hello = t("Hola, {name}:", name=inv.name) if inv.name else t("Hola:")
    body = t("{academy} te ha añadido a su academia en {brand}. Aquí creas tu cuenta y entras, con el plan incluido:\n\n{link}\n\n"
             "Regístrate con esta dirección de correo; no hay que confirmarla después. Si ya tienes cuenta, entra con ella en el "
             "mismo enlace.\n\nEl enlace es personal y vale {days} días. Si no conoces a esta academia, ignora este correo.\n\nDudas: {support}",
             academy=a.name, brand=s.brand_name, days=INVITE_DAYS, support=s.support_email,
             link=f"{s.base_url.rstrip('/')}{i18n.url('/entrar')}?invitacion={token}")
    return inv.id, inv.email, t("{academy} te ha añadido a su academia", academy=a.name), f"{hello}\n\n{body}"


def add(s: Settings, db: Session, a: Academy, data: dict) -> tuple[list, list[str]]:
    """→ (correos por enviar, los que ya estaban dentro o invitados)."""
    people = parse(data.get("people"))
    if not people:
        raise ServiceError(400, "Escribe el correo de tus alumnos, uno por línea")
    known = {x.email for x in pending(db, a)} | set(db.scalars(
        select(User.email).join(AcademyMember, AcademyMember.user_id == User.id).where(AcademyMember.academy_id == a.id)))
    new = [(e, n) for e, n in people if e not in known]
    free = max(0, a.seats - taken_seats(db, a))
    if len(new) > free:
        raise ServiceError(409, "Plazas libres: {free}. Has escrito {n} alumnos: amplía las plazas o quita alguno.",
                           params={"free": free, "n": len(new)})
    course = db.get(AcademyCourse, text(data.get("course"), 32)) if data.get("course") else None
    if course is not None and course.academy_id != a.id:
        raise ServiceError(404, "No existe")
    db.execute(delete(AcademyInvite).where(AcademyInvite.academy_id == a.id, ~_fresh()))
    letters = []
    for email, name in new:
        inv = AcademyInvite(academy_id=a.id, email=email, name=name or None, course_id=course.id if course else None)
        db.add(inv)
        letter = _letter(s, a, inv)
        db.flush()
        letters.append((inv.id, *letter[1:]))
    db.commit()
    return letters, [e for e, _ in people if e in known]


def by_token(db: Session, token) -> AcademyInvite:
    inv = db.scalar(select(AcademyInvite).where(AcademyInvite.token_hash == token_hash(str(token or "")), _fresh()))
    if inv is None:
        raise ServiceError(404, "Este enlace ya se ha usado o ha caducado. Si ya tienes cuenta, entra con ella; si no, pide "
                                "a tu profesor que te añada otra vez.")
    return inv


def waiting(db: Session, user: User) -> list[dict]:
    """Invitaciones a su correo que puede aceptar sin el enlace: solo si lo tiene confirmado."""
    if user.email_confirmed_at is None:
        return []
    return [{"id": inv.id, "academy": a.name, "name": inv.name or ""}
            for inv, a in db.execute(select(AcademyInvite, Academy).join(Academy, Academy.id == AcademyInvite.academy_id)
                                     .where(AcademyInvite.email == user.email, _fresh()).order_by(AcademyInvite.sent_at.desc()))
            if academies.is_live(a)]


def accept(s: Settings, db: Session, user: User, inv: AcademyInvite, name) -> None:
    a = db.get(Academy, inv.academy_id)
    if not academies.is_live(a):
        raise ServiceError(403, "Esta academia no tiene la suscripción activa")
    if user.email != inv.email:
        raise ServiceError(403, "Esta invitación es para {email}. Entra con esa cuenta.", params={"email": inv.email})
    if academies.membership(db, user) is not None:
        raise ServiceError(409, "Ya estás en una academia. Sal de ella para entrar en otra.")
    name = text(name, 80) or inv.name
    if not name:
        raise ServiceError(400, "Escribe tu nombre para que tu profesor sepa quién eres")
    if academies.used_seats(db, a) >= a.seats:         # le bajaron las plazas después de invitarlo
        raise ServiceError(409, "Tu academia no tiene plazas libres. Avísales para que las amplíen.")
    m = AcademyMember(academy_id=a.id, user_id=user.id, name=name)
    db.add(m)
    db.flush()
    if inv.course_id:
        db.add(AcademyCourseMember(course_id=inv.course_id, member_id=m.id))
    db.delete(inv)
    service.refresh_limit_state(s, db, user)
    db.commit()


def sign_up(db: Session, inv: AcademyInvite, password: str) -> User:
    """Cuenta nueva con el correo de la invitación, ya confirmada. Si alguien había empezado a crearla con ese correo sin
    confirmarla, pasa a ser de quien ha abierto el enlace: contraseña nueva y las sesiones que hubiera abiertas, cerradas."""
    user = db.scalar(select(User).where(User.email == inv.email))
    if user is not None and user.email_confirmed_at is not None:
        raise ServiceError(409, "Ya existe una cuenta con ese correo")
    if user is None:
        user = User(email=inv.email)
        db.add(user)
    else:
        for tok in list(user.tokens):
            db.delete(tok)
    user.password_hash, user.terms_accepted_at, user.email_confirmed_at = hash_password(password), utcnow(), utcnow()
    return user


def cleanup(db: Session, now: datetime) -> int:
    """Las caducadas se borran: son nombres y correos de gente que no ha llegado a entrar."""
    return db.execute(delete(AcademyInvite).where(~_fresh(now))).rowcount


def register(app: FastAPI, auth: Callable, require_confirmed: Callable, limit: Callable, body_json: Callable) -> None:
    s = app.state.settings
    Session_ = app.state.sessionmaker

    def deliver(letters: list) -> None:
        for inv_id, to, subject, body in letters:
            if mail.send(s, to, subject, body):
                continue
            with Session_() as db:                       # el profesor lo ve en su lista
                inv = db.get(AcademyInvite, inv_id)
                if inv is not None:
                    inv.failed = True
                    db.commit()

    def own(db: Session, a: Academy, inv_id: str) -> AcademyInvite:
        inv = db.get(AcademyInvite, inv_id)
        if inv is None or inv.academy_id != a.id:
            raise ServiceError(404, "No existe")
        return inv

    @app.post("/api/v1/academy/invites")
    async def invite(request: Request):
        limit(request, "academy_invite", 60, 3600)
        data = await body_json(request)
        with Session_() as db:
            user = auth(request, db)
            _, a = academies.teacher_of(db, user)
            letters, known = add(s, db, a, data)
            return JSONResponse({"academy": academies.info(s, db, user), "added": len(letters), "known": known},
                                background=BackgroundTask(deliver, letters))

    @app.post("/api/v1/academy/invites/{inv_id}")
    def invite_again(request: Request, inv_id: str):
        limit(request, "academy_invite", 60, 3600)
        with Session_() as db:
            user = auth(request, db)
            _, a = academies.teacher_of(db, user)
            inv = own(db, a, inv_id)
            if not inv.failed and aware(inv.sent_at) > utcnow() - RESEND_EVERY:
                raise ServiceError(429, "Acabamos de enviar esa invitación. Espera unos minutos para repetirla.")
            letter = _letter(s, a, inv)
            db.commit()
            return JSONResponse({"academy": academies.info(s, db, user)}, background=BackgroundTask(deliver, [letter]))

    @app.delete("/api/v1/academy/invites/{inv_id}")
    def invite_remove(request: Request, inv_id: str):
        with Session_() as db:
            user = auth(request, db)
            _, a = academies.teacher_of(db, user)
            db.delete(own(db, a, inv_id))
            db.commit()
            return {"academy": academies.info(s, db, user)}

    @app.post("/api/v1/academy/invitation")
    async def look(request: Request):
        """Lo que enseña ``/entrar?invitacion=…``. ``state``: ``new`` (hay que registrarse), ``login`` (ya tiene cuenta) o
        ``in`` (ya ha entrado con ella)."""
        limit(request, "academy_join", 30, 600)
        data = await body_json(request)
        with Session_() as db:
            inv = by_token(db, data.get("token"))
            me = auth(request, db, required=False)
            user = db.scalar(select(User).where(User.email == inv.email))
            state = "in" if me is not None and me.email == inv.email else "login" if user and user.email_confirmed_at else "new"
            return {"academy": db.get(Academy, inv.academy_id).name, "email": inv.email, "name": inv.name or "", "state": state}

    @app.post("/api/v1/academy/join")
    async def join(request: Request):
        """Con el enlace del correo (``token``) o, con el correo ya confirmado, desde ``/academia`` (``invite``)."""
        limit(request, "academy_join", 30, 600)
        data = await body_json(request)
        with Session_() as db:
            user = auth(request, db)
            if data.get("token"):
                inv = by_token(db, data["token"])
                if user.email == inv.email and user.email_confirmed_at is None:
                    user.email_confirmed_at = utcnow()
            else:
                require_confirmed(user)
                inv = db.scalar(select(AcademyInvite).where(AcademyInvite.id == text(data.get("invite"), 32),
                                                            AcademyInvite.email == user.email, _fresh()))
                if inv is None:
                    raise ServiceError(404, "Esta invitación ya no vale. Pide a tu profesor que te añada otra vez.")
            accept(s, db, user, inv, data.get("name"))
            return {"academy": academies.info(s, db, user)}
