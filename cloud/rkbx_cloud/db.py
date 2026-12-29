"""Base de datos (SQLAlchemy): SQLite en desarrollo, PostgreSQL en producción."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import (JSON, BigInteger, Boolean, DateTime, Float, ForeignKey, Integer, String,
                        Text, UniqueConstraint, create_engine, event)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship, sessionmaker


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def aware(dt: datetime | None) -> datetime | None:
    """SQLite devuelve fechas sin zona: se tratan como UTC."""
    if dt is None:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def new_id() -> str:
    return uuid.uuid4().hex


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    email: Mapped[str] = mapped_column(String(320), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    terms_accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Correo confirmado (abrió el enlace del correo de bienvenida). Sin confirmar: puede entrar,
    # pero no conectar la app, subir, pagar ni compartir; se borra a los `unconfirmed_days`.
    email_confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Aceptó recibir novedades y ofertas por correo: cuándo y dónde (signup | app | account). None = no.
    # Casilla aparte de los términos, nunca marcada de antemano; se retira en «Mi cuenta».
    marketing_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    marketing_source: Mapped[str | None] = mapped_column(String(16))
    is_admin: Mapped[bool] = mapped_column(Boolean, default=False)
    # Puede calibrar Rekordbox en la app y enviar los offsets para revisión (sin ser administrador)
    is_calibrator: Mapped[bool] = mapped_column(Boolean, default=False)
    # Plan regalado con un código «Fundador» (normal | pro) y hasta cuándo
    # Perfil que se pregunta la primera vez que entra desde la app: {decks, controller, level, at}
    profile: Mapped[dict | None] = mapped_column(JSON)
    # De dónde vino (utm_source del primer enlace con UTM que abrió, guardado en una cookie)
    signup_source: Mapped[str | None] = mapped_column(String(40))
    signup_campaign: Mapped[str | None] = mapped_column(String(40))
    signup_content: Mapped[str | None] = mapped_column(String(40))
    promo_plan: Mapped[str | None] = mapped_column(String(16))
    promo_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    plan_override: Mapped[str | None] = mapped_column(String(16))   # puesto a mano (admin)
    paddle_customer_id: Mapped[str | None] = mapped_column(String(64), index=True)
    # Tiene más sesiones de las que permite su plan desde esta fecha (solo lectura; tras el
    # periodo de gracia se borran las más antiguas).
    over_limit_since: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Última vez que tuvo un plan de pago: desde ahí cuenta el periodo de gracia antes de caducar sus sesiones
    paid_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    sessions: Mapped[list["CloudSession"]] = relationship(back_populates="user",
                                                          cascade="all, delete-orphan")
    tokens: Mapped[list["AuthToken"]] = relationship(back_populates="user", cascade="all, delete-orphan")
    subscriptions: Mapped[list["Subscription"]] = relationship(back_populates="user",
                                                               cascade="all, delete-orphan")


class AuthToken(Base):
    """Sesión del navegador (`web`, en cookie) o conexión de la app de escritorio (`app`)."""
    __tablename__ = "auth_tokens"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    kind: Mapped[str] = mapped_column(String(8))      # web | app | reset | confirm
    name: Mapped[str | None] = mapped_column(String(120))
    device_id: Mapped[str | None] = mapped_column(String(64))   # identificador del PC (app)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    user: Mapped[User] = relationship(back_populates="tokens")


class Subscription(Base):
    """Suscripción de Paddle (se actualiza con los webhooks)."""
    __tablename__ = "subscriptions"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)     # id de Paddle (sub_…)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    status: Mapped[str] = mapped_column(String(24))
    plan: Mapped[str | None] = mapped_column(String(16))
    price_ids: Mapped[list] = mapped_column(JSON, default=list)
    current_period_end: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    scheduled_change: Mapped[str | None] = mapped_column(String(24))
    discount_id: Mapped[str | None] = mapped_column(String(64))
    discount_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    occurred_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    user: Mapped[User] = relationship(back_populates="subscriptions")


class WebhookEvent(Base):
    """Eventos de Paddle ya procesados (Paddle puede repetir el envío)."""
    __tablename__ = "webhook_events"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    event_type: Mapped[str] = mapped_column(String(64))
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class DownloadClick(Base):
    """Clic en «Descargar» (``/descargar``, ``/mixlight/descargar`` y ``/mixlight/comprobador``), con su origen (:mod:`.sources`)."""
    __tablename__ = "download_clicks"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    product: Mapped[str | None] = mapped_column(String(16))      # mixreplay (o vacío, los de antes) | mixlight | mixlight_check
    source: Mapped[str | None] = mapped_column(String(40))
    campaign: Mapped[str | None] = mapped_column(String(40))
    content: Mapped[str | None] = mapped_column(String(40))


class SiteSetting(Base):
    """Ajustes del sitio que se cambian desde la web (p. ej. la sesión de la demo pública)."""
    __tablename__ = "site_settings"
    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[str | None] = mapped_column(Text)


class CloudSession(Base):
    __tablename__ = "sessions"
    __table_args__ = (UniqueConstraint("user_id", "stem"),)
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    stem: Mapped[str] = mapped_column(String(120))          # session-AAAAMMDD-HHMMSS
    status: Mapped[str] = mapped_column(String(12), default="uploading")   # uploading | ready
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    started_at: Mapped[str | None] = mapped_column(String(40))
    ended_at: Mapped[str | None] = mapped_column(String(40))
    source: Mapped[str | None] = mapped_column(String(300))
    duration_s: Mapped[float | None] = mapped_column(Float)
    tracks: Mapped[int] = mapped_column(Integer, default=0)
    transitions: Mapped[int] = mapped_column(Integer, default=0)
    data: Mapped[str] = mapped_column(Text)                 # JSON de la sesión (con rutas de la nube)
    files: Mapped[dict] = mapped_column(JSON, default=dict)  # kind → {key, size, content_type}
    total_bytes: Mapped[int] = mapped_column(BigInteger, default=0)
    # Bloqueada por una solicitud de retirada (takedown): solo la ve su dueño y no se puede compartir
    blocked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Grabada con Mixlight: se puede ver con sus luces. None = subida antes de mirarlo (service.fill_lights)
    has_lights: Mapped[bool | None] = mapped_column(Boolean)
    user: Mapped[User] = relationship(back_populates="sessions")
    shares: Mapped[list["ShareLink"]] = relationship(back_populates="session",
                                                     cascade="all, delete-orphan")


class ShareLink(Base):
    """Enlace público de una sesión (decisión del usuario, 24 diciembre 2026): lo abre cualquiera que lo
    tenga, sin cuenta ni contraseña y sin caducidad; su dueño lo quita cuando quiere."""
    __tablename__ = "share_links"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    token: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    session_id: Mapped[str] = mapped_column(ForeignKey("sessions.id", ondelete="CASCADE"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    views: Mapped[int] = mapped_column(Integer, default=0)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    session: Mapped[CloudSession] = relationship(back_populates="shares")


class FounderCode(Base):
    """Código «Fundador»: meses gratis de un plan de pago. Solo se crean y canjean durante la promoción
    (los 6 primeros meses; decisión del usuario, diciembre 2026)."""
    __tablename__ = "founder_codes"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    code: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    plan: Mapped[str] = mapped_column(String(16))
    months: Mapped[int] = mapped_column(Integer)
    max_uses: Mapped[int] = mapped_column(Integer, default=1)
    uses: Mapped[int] = mapped_column(Integer, default=0)
    reason: Mapped[str] = mapped_column(String(16), default="feedback")   # feedback | calibration | other
    note: Mapped[str | None] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class FounderRedemption(Base):
    __tablename__ = "founder_redemptions"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    code_id: Mapped[str] = mapped_column(ForeignKey("founder_codes.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class TakedownRequest(Base):
    """Solicitud de retirada de un titular de derechos (formulario público /retirada)."""
    __tablename__ = "takedown_requests"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    session_id: Mapped[str | None] = mapped_column(String(32), index=True)   # sin FK: la sesión puede borrarse
    url: Mapped[str] = mapped_column(String(600))
    name: Mapped[str] = mapped_column(String(200))
    email: Mapped[str] = mapped_column(String(320))
    work: Mapped[str] = mapped_column(Text)
    details: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(12), default="open")   # open | removed | restored | dismissed
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class MixlightStage(Base):
    """Montaje de luces de Mixlight guardado en la cuenta (el mismo JSON que `lights.layout`).
    Tabla nueva: la crea `create_all` (no hace falta tocar `_migrate`); se borra con la cuenta."""
    __tablename__ = "mixlight_stages"
    user_id: Mapped[str] = mapped_column(String(32), ForeignKey("users.id", ondelete="CASCADE"),
                                         primary_key=True)
    layout: Mapped[str] = mapped_column(Text)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class LightDemo(Base):
    """Sesión subida en la web para verla con luces (/mixlight/prueba/). El audio y el resultado se borran a
    las `light_demo_hours`; la fila se queda sin nombre (`expired`/`deleted`) para el límite y las métricas."""
    __tablename__ = "light_demos"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    # uploading | queued | working | ready | error | expired | deleted
    status: Mapped[str] = mapped_column(String(12), default="uploading", index=True)
    error: Mapped[str | None] = mapped_column(String(24))
    name: Mapped[str] = mapped_column(String(160), default="")
    mode: Mapped[str] = mapped_column(String(12), default="energia")
    key: Mapped[str] = mapped_column(String(200))
    content_type: Mapped[str] = mapped_column(String(40))
    size: Mapped[int] = mapped_column(BigInteger)
    generated: Mapped[bool] = mapped_column(Boolean, default=False)      # llegó a tener luces (cuenta para el límite)
    summary: Mapped[dict | None] = mapped_column(JSON)
    result: Mapped[str | None] = mapped_column(Text)                     # {"mix", "show"} de rkbx_lights.set_show


class SharedStage(Base):
    """Escenario hecho en la web (/mixlight/escenario/) y guardado para compartirlo con un enlace."""
    __tablename__ = "shared_stages"
    id: Mapped[str] = mapped_column(String(24), primary_key=True)        # va en el enlace: /mixlight/e/<id>
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(60))
    layout: Mapped[str] = mapped_column(Text)
    has_image: Mapped[bool] = mapped_column(Boolean, default=False)
    views: Mapped[int] = mapped_column(Integer, default=0)
    message: Mapped[str | None] = mapped_column(Text)                    # lo que escribe al enviárnoslo
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)


class Academy(Base):
    """Academia o escuela (:mod:`.academies`): da un plan a sus alumnos y profesores mientras está activa."""
    __tablename__ = "academies"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    name: Mapped[str] = mapped_column(String(120))
    plan: Mapped[str] = mapped_column(String(16))                            # normal | pro, para cada cuenta
    seats: Mapped[int] = mapped_column(Integer)                              # sin contar a quien la gestiona
    until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # vacío = sin fecha de fin
    disabled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    subscription_id: Mapped[str | None] = mapped_column(String(64), index=True)   # la que paga en Paddle (manda sobre `until`)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class AcademyMember(Base):
    """Cuenta de una academia (una como mucho por usuario). El profesor solo ve lo subido desde ``joined_at``."""
    __tablename__ = "academy_members"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    academy_id: Mapped[str] = mapped_column(ForeignKey("academies.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True, index=True)
    role: Mapped[str] = mapped_column(String(12), default="student")         # owner | teacher | student
    name: Mapped[str | None] = mapped_column(String(80))
    joined_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class AcademyInvite(Base):
    """Alumno añadido por su profesor que aún no ha entrado (:mod:`.invites`)."""
    __tablename__ = "academy_invites"
    __table_args__ = (UniqueConstraint("academy_id", "email"),)
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    academy_id: Mapped[str] = mapped_column(ForeignKey("academies.id", ondelete="CASCADE"), index=True)
    course_id: Mapped[str | None] = mapped_column(ForeignKey("academy_courses.id", ondelete="SET NULL"), index=True)
    email: Mapped[str] = mapped_column(String(320), index=True)
    name: Mapped[str | None] = mapped_column(String(80))
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    sent_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    failed: Mapped[bool] = mapped_column(Boolean, default=False)              # el correo no se pudo enviar


class AcademyCourse(Base):
    """Curso o grupo de una academia (:mod:`.lessons`). Sus alumnos están en ``academy_course_members``."""
    __tablename__ = "academy_courses"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    academy_id: Mapped[str] = mapped_column(ForeignKey("academies.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(80))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class AcademyCourseMember(Base):
    __tablename__ = "academy_course_members"
    course_id: Mapped[str] = mapped_column(ForeignKey("academy_courses.id", ondelete="CASCADE"), primary_key=True)
    member_id: Mapped[str] = mapped_column(ForeignKey("academy_members.id", ondelete="CASCADE"), primary_key=True, index=True)


class AcademyLesson(Base):
    """Lección: lo que hay que hacer, las canciones y, si se quiere, una fecha. Los alumnos entregan una sesión."""
    __tablename__ = "academy_lessons"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    academy_id: Mapped[str] = mapped_column(ForeignKey("academies.id", ondelete="CASCADE"), index=True)
    course_id: Mapped[str | None] = mapped_column(ForeignKey("academy_courses.id", ondelete="CASCADE"), index=True)   # vacío = toda la academia
    title: Mapped[str] = mapped_column(String(120))
    text: Mapped[str | None] = mapped_column(Text)
    songs: Mapped[list] = mapped_column(JSON, default=list)                  # [{title, artist, bpm, key, url}]
    due: Mapped[str | None] = mapped_column(String(10))                      # AAAA-MM-DD, ese día incluido
    peers: Mapped[bool] = mapped_column(Boolean, default=False)              # los compañeros escuchan lo entregado
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))   # vacío = borrador


class LessonSubmission(Base):
    """Sesión que entrega un alumno en una lección (una por alumno; puede cambiarla o retirarla)."""
    __tablename__ = "lesson_submissions"
    __table_args__ = (UniqueConstraint("lesson_id", "member_id"),)
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    lesson_id: Mapped[str] = mapped_column(ForeignKey("academy_lessons.id", ondelete="CASCADE"), index=True)
    member_id: Mapped[str] = mapped_column(ForeignKey("academy_members.id", ondelete="CASCADE"), index=True)
    session_id: Mapped[str] = mapped_column(ForeignKey("sessions.id", ondelete="CASCADE"), index=True)
    peers: Mapped[bool | None] = mapped_column(Boolean)                      # vacío = lo que diga la lección
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class SessionNote(Base):
    """Nota escrita en un segundo de una sesión, por su dueño o por un profesor de su academia."""
    __tablename__ = "session_notes"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    session_id: Mapped[str] = mapped_column(ForeignKey("sessions.id", ondelete="CASCADE"), index=True)
    author_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    by_teacher: Mapped[bool] = mapped_column(Boolean, default=False)
    t: Mapped[float] = mapped_column(Float)
    text: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class AcademyRequest(Base):
    """Academia que pide precio en ``/academias``."""
    __tablename__ = "academy_requests"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    status: Mapped[str] = mapped_column(String(16), default="open")          # open | done
    lang: Mapped[str] = mapped_column(String(2), default="es")
    name: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(320))
    academy: Mapped[str] = mapped_column(String(160))
    students: Mapped[str | None] = mapped_column(String(60))
    message: Mapped[str | None] = mapped_column(Text)


def make_engine(url: str):
    kw = {}
    if url.startswith("sqlite"):
        kw["connect_args"] = {"check_same_thread": False}
        if url.startswith("sqlite:///") and not url.startswith("sqlite:///:memory:"):
            from pathlib import Path
            Path(url[len("sqlite:///"):]).parent.mkdir(parents=True, exist_ok=True)
    if url == "sqlite://" or url.startswith("sqlite:///:memory:"):
        from sqlalchemy.pool import StaticPool
        kw["poolclass"] = StaticPool
    engine = create_engine(url, **kw)
    if url.startswith("sqlite"):
        @event.listens_for(engine, "connect")
        def _fk(dbapi_conn, _rec):   # borrado en cascada en SQLite
            dbapi_conn.execute("PRAGMA foreign_keys=ON")
    return engine


def _migrate(engine) -> None:
    """Columnas añadidas después de crear la base (create_all no altera tablas existentes)."""
    from sqlalchemy import inspect, text
    ts = "TIMESTAMP WITH TIME ZONE" if engine.dialect.name == "postgresql" else "TIMESTAMP"
    insp = inspect(engine)

    def cols(table):
        return {c["name"] for c in insp.get_columns(table)}

    with engine.begin() as conn:
        if "email_confirmed_at" not in cols("users"):
            conn.execute(text(f"ALTER TABLE users ADD COLUMN email_confirmed_at {ts}"))
            # las cuentas que ya existían se dan por confirmadas
            conn.execute(text("UPDATE users SET email_confirmed_at = created_at"))
        if "profile" not in cols("users"):
            conn.execute(text("ALTER TABLE users ADD COLUMN profile " +
                              ("JSON" if engine.dialect.name == "postgresql" else "TEXT")))
        if "promo_plan" not in cols("users"):
            conn.execute(text("ALTER TABLE users ADD COLUMN promo_plan VARCHAR(16)"))
            conn.execute(text(f"ALTER TABLE users ADD COLUMN promo_until {ts}"))
        if "signup_source" not in cols("users"):
            conn.execute(text("ALTER TABLE users ADD COLUMN signup_source VARCHAR(40)"))
        if "signup_campaign" not in cols("users"):
            conn.execute(text("ALTER TABLE users ADD COLUMN signup_campaign VARCHAR(40)"))
            conn.execute(text("ALTER TABLE users ADD COLUMN signup_content VARCHAR(40)"))
        if "product" not in cols("download_clicks"):
            for col, size in (("product", 16), ("campaign", 40), ("content", 40)):
                conn.execute(text(f"ALTER TABLE download_clicks ADD COLUMN {col} VARCHAR({size})"))
        if "is_calibrator" not in cols("users"):
            conn.execute(text("ALTER TABLE users ADD COLUMN is_calibrator BOOLEAN DEFAULT FALSE"))
        if "marketing_at" not in cols("users"):    # las cuentas que ya existían: sin consentimiento
            conn.execute(text(f"ALTER TABLE users ADD COLUMN marketing_at {ts}"))
            conn.execute(text("ALTER TABLE users ADD COLUMN marketing_source VARCHAR(16)"))
        if "paid_seen_at" not in cols("users"):
            conn.execute(text(f"ALTER TABLE users ADD COLUMN paid_seen_at {ts}"))
        if "discount_id" not in cols("subscriptions"):
            conn.execute(text("ALTER TABLE subscriptions ADD COLUMN discount_id VARCHAR(64)"))
            conn.execute(text(f"ALTER TABLE subscriptions ADD COLUMN discount_until {ts}"))
        if "subscription_id" not in cols("academies"):
            conn.execute(text("ALTER TABLE academies ADD COLUMN subscription_id VARCHAR(64)"))
        if "code" in cols("academies"):            # los alumnos ya no entran con un código, sino por correo
            conn.execute(text("DROP INDEX IF EXISTS ix_academies_code"))
            conn.execute(text("ALTER TABLE academies DROP COLUMN code"))
        if "blocked_at" not in cols("sessions"):
            conn.execute(text(f"ALTER TABLE sessions ADD COLUMN blocked_at {ts}"))
        if "has_lights" not in cols("sessions"):
            conn.execute(text("ALTER TABLE sessions ADD COLUMN has_lights BOOLEAN"))
        # Los enlaces eran privados (contraseña, invitados y caducidad). Los de entonces se anulan, no pasan a
        # ser públicos solos, y se borran los correos de los invitados y sus códigos.
        old = [c for c in ("expires_at", "max_views", "password_hash", "guests", "note") if c in cols("share_links")]
        if old:
            conn.execute(text("UPDATE share_links SET revoked_at = CURRENT_TIMESTAMP WHERE revoked_at IS NULL"))
            for col in old:
                conn.execute(text(f"ALTER TABLE share_links DROP COLUMN {col}"))
        conn.execute(text("DROP TABLE IF EXISTS share_codes"))


def make_sessionmaker(engine):
    Base.metadata.create_all(engine)
    _migrate(engine)
    return sessionmaker(engine, expire_on_commit=False)
