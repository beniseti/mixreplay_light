"""Tienda de controladores Mixlight a medida (web y API). El cálculo está en :mod:`.shop_pricing`.

Decisiones del usuario (diciembre 2026): configurador a partir del montaje del Escenario (densidad y
perfil; cada controlador, con su fuente); **panel de administrador** para calcular costes, con opciones y costes como valores
editables (versionados); **el pago queda desactivado** (se decide más tarde: Paddle no vende
hardware): se puede guardar el pedido como presupuesto, sin cobrar.

Rutas (``/en/…`` delante para inglés, ver :mod:`.i18n`):

- ``GET /mixlight/tienda/``: configurador. Montaje, por orden: ``?from=escenario`` →
  ``sessionStorage["mixlight.cart_layout"]`` (el editor de escenario guarda ahí el JSON de
  ``lights.layout`` y abre la tienda); si no, el de ejemplo. También se puede pegar o subir un JSON.
- ``GET /mixlight/perfiles/``: la misma página con solo los perfiles impresos, sin cuenta: copia el presupuesto en
  texto para mandarlo por un chat (pedido del usuario, 27 diciembre 2026).
- ``GET /mixlight/admin/costes``: panel de costes (solo ``is_admin``).
- ``GET /mixlight/admin/costes/hoja/<id>``: hoja de montaje de un presupuesto (:mod:`.build_sheet`), para imprimirla.
- API ``/mixlight/api/shop/…``: ``options``, ``example-layout``, ``quote`` (POST), ``quotes``
  (GET mías / POST guardar presupuesto), ``checkout`` (POST: 503, pago no disponible) y, para
  administradores, ``admin/settings`` (GET/PUT), ``admin/settings/<versión>/restore``,
  ``admin/simulate``, ``admin/quotes`` y ``admin/quotes/<id>`` (uno entero, con su montaje
  y las piezas que hay que imprimir, :mod:`.print_plan`).
"""

from __future__ import annotations

import json
import logging
import re
from datetime import datetime, timedelta
from html import escape
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from sqlalchemy import JSON, DateTime, Float, ForeignKey, Integer, String, Text, func, select
from sqlalchemy.orm import Mapped, mapped_column
from starlette.background import BackgroundTask

from . import build_sheet, i18n, mail, print_plan, seo, shop_pricing
from .db import AuthToken, Base, User, aware, new_id, utcnow
from .security import token_hash
from .mixlight_stages import text_block
from .service import ServiceError

log = logging.getLogger(__name__)

WEB = Path(__file__).with_name("web")
MAX_BODY = 256_000          # un montaje de 32 tiras ocupa unos pocos KB
MAX_QUOTES_PER_USER = 50


# ------------------------------------------------------------------ base de datos
class ShopSettings(Base):
    """Opciones y costes de la tienda. Cada cambio guarda una versión nueva (historial)."""
    __tablename__ = "shop_settings"
    version: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    data: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    created_by: Mapped[str | None] = mapped_column(String(320))
    note: Mapped[str | None] = mapped_column(String(200))


class ShopQuote(Base):
    """Presupuesto guardado por un cliente (solicitud: el pago aún no existe)."""
    __tablename__ = "shop_quotes"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    status: Mapped[str] = mapped_column(String(16), default="requested")
    settings_version: Mapped[int | None] = mapped_column(Integer)
    layout: Mapped[dict] = mapped_column(JSON)
    choices: Mapped[dict] = mapped_column(JSON)
    result: Mapped[dict] = mapped_column(JSON)          # cálculo completo (con costes) en ese momento
    total: Mapped[float] = mapped_column(Float, default=0.0)
    note: Mapped[str | None] = mapped_column(Text)


# ------------------------------------------------------------------ traducciones (mensajes del servidor)
EN = {
    "El pago de la tienda aún no está disponible": "Shop payment is not available yet",
    "El montaje no es válido: falta la lista de tiras": "The layout isn't valid: the list of strips is missing",
    "El montaje no tiene tiras": "The layout has no strips",
    "El montaje es demasiado grande": "The layout is too large",
    "Opción no válida: {value}": "Invalid option: {value}",
    "Confirma antes que tienes una versión compatible y que has visto tus controles en la pantalla":
        "First confirm that you have a supported version and that you've seen your controls on screen",
    "Has llegado al máximo de {n} presupuestos guardados": "You've reached the maximum of {n} saved quotes",
    "Ese presupuesto no existe": "That quote doesn't exist",
    "Esa versión de los ajustes no existe": "That settings version doesn't exist",
    "Ajustes no válidos: {detail}": "Invalid settings: {detail}",
    "Los ajustes deben ser un objeto JSON": "Settings must be a JSON object",
    "Valor no válido en {field}": "Invalid value in {field}",
    "Artículo no válido: {id}": "Invalid item: {id}",
    "Falta el artículo en {field}": "Item missing in {field}",
    "El artículo {id} no existe ({field})": "Item {id} doesn't exist ({field})",
    "La figura dibujada necesita al menos dos puntos": "The drawn figure needs at least two points",
    "La forma compuesta necesita al menos una pieza": "The combined shape needs at least one piece",
    "El enlace de compra debe empezar por http:// o https:// ({field})":
        "The purchase link must start with http:// or https:// ({field})",
    "El primer perfil tiene que servir para todas las formas ({field})":
        "The first profile must work for every shape ({field})",
    "Hace falta al menos un elemento en {field}": "At least one entry is needed in {field}",
    "Elemento no válido en {field}": "Invalid entry in {field}",
    "Identificador vacío o repetido en {field}": "Empty or repeated ID in {field}",
    "El corte mínimo debe ser múltiplo de los LEDs por punto de luz ({field})":
        "The minimum cut must be a multiple of the LEDs per light point ({field})",
    # avisos del carrito
    "Mixlight admite como mucho {max} tiras: se cuentan las {max} primeras":
        "Mixlight supports up to {max} strips: only the first {max} are counted",
    "La tira {n} tendría {pixels} puntos de luz: como mucho {max} por tira":
        "Strip {n} would have {pixels} light points: the maximum is {max} per strip",
    "La tira {n} tiene más partes ({segments}) que puntos de luz ({pixels})":
        "Strip {n} has more parts ({segments}) than light points ({pixels})",
    "Tira {n}: con esta densidad tendrá {pixels} puntos de luz (en tu montaje, {layout}). "
    "Cámbialo en «Mis tiras» al recibirla.":
        "Strip {n}: with this density it will have {pixels} light points (your layout says {layout}). "
        "Change it in “My strips” when it arrives.",
    "Tira {n}: una curva de {deg}° necesita al menos {cm} cm para imprimirla":
        "Strip {n}: a {deg}° curve needs at least {cm} cm to be printed",
    "El controlador {n} lleva {k} tiras y cada uno admite {max}: se añaden {extra} más":
        "Controller {n} has {k} strips and each one takes {max}: {extra} more added",
    "El controlador {n} no tiene tiras": "Controller {n} has no strips",
    "Tira {n}: toda en blanco pediría {watts} W y su salida da {max} W. El controlador "
    "la limita sola: su blanco queda como mucho al {pct} % de su brillo":
        "Strip {n}: all in white it would draw {watts} W and its output gives {max} W. The controller "
        "limits it by itself: its white stays at {pct}% of its brightness at most",
    "La tira {n} mide {m} m y cada una admite {max} m: hazla más corta o divídela en dos":
        "Strip {n} is {m} m long and each one can be up to {max} m: make it shorter or split it in two",
    "La tira {n} necesita {m} m de cable hasta su controlador y el máximo es {max} m: "
    "acerca el controlador o ponle uno más cerca":
        "Strip {n} needs {m} m of cable to its controller and the maximum is {max} m: "
        "move the controller closer or add one nearer",
    "La tira {n} suma {m} m de cable, contando el que une sus partes, y el máximo es {max} m: "
    "acerca el controlador o acorta el cable entre partes":
        "Strip {n} adds up to {m} m of cable, counting the one between its parts, and the maximum is {max} m: "
        "move the controller closer or shorten the cable between parts",
    "El controlador {n} lleva {m} m de tira y cada uno admite {max} m: pasa alguna tira a otro controlador":
        "Controller {n} has {m} m of strip and each one takes {max} m: move a strip to another controller",
    "Controlador {n}: con todo en blanco pediría {watts} W y la placa admite {max} W. "
    "El controlador lo limita solo: el blanco con todo encendido queda al {pct} % de su brillo":
        "Controller {n}: all in white it would draw {watts} W and the board allows {max} W. "
        "The controller limits it by itself: white with everything on stays at {pct}% of its brightness",
    "Hacen falta {boards} controladores y Mixlight usa como mucho {max} a la vez":
        "{boards} controllers are needed and Mixlight uses up to {max} at once",
    "Ninguna fuente de {volts} V del catálogo da los {watts} W del controlador {n} sin pasar de los {max} W que admite la placa":
        "No {volts} V power supply in the catalogue gives the {watts} W controller {n} needs within the {max} W the board accepts",
}
i18n.EN.update(EN)


# ------------------------------------------------------------------ ajustes
def current_settings(db) -> tuple[int, dict]:
    """(versión, ajustes válidos). Sin ninguna versión guardada: la 0 = valores iniciales."""
    row = db.scalar(select(ShopSettings).order_by(ShopSettings.version.desc()).limit(1))
    if row is not None:
        try:
            return row.version, shop_pricing.validate_settings(row.data)
        except shop_pricing.SettingsError:
            pass
    return 0, shop_pricing.validate_settings(shop_pricing.DEFAULT_SETTINGS)


def _settings_error(exc: shop_pricing.SettingsError) -> ServiceError:
    detail = "; ".join(i18n.t(m, **p) for m, p in exc.problems[:8])
    return ServiceError(400, "Ajustes no válidos: {detail}", params={"detail": detail})


def localize(result: dict) -> dict:
    """Avisos del carrito en el idioma de la petición (``text``)."""
    for w in result.get("warnings", []):
        w["text"] = i18n.t(w["message"], **w["params"])
    return result


def run_quote(layout, choices, settings) -> dict:
    try:
        return localize(shop_pricing.quote(layout, choices, settings, i18n.current()))
    except shop_pricing.ShopError as exc:
        raise ServiceError(400, exc.template, params=exc.params)


def doc_url(s) -> str:
    return f"https://github.com/{s.offsets_github_repo}/blob/{s.offsets_github_ref}/docs/luces/corriente_mixlight.md"


CHECKED = {True: "Versión compatible y controles: el cliente dice que lo ha comprobado.",
           False: "Versión compatible y controles: el cliente NO lo ha comprobado."}


def quote_mail(quote_id: str, email: str, note: str | None, layout: dict, result: dict, s) -> tuple[str, str, str]:
    """(asunto, texto, HTML) del aviso de un presupuesto nuevo, con su hoja de montaje. Siempre en español."""
    t = result["totals"]
    money = lambda v: f"{v:,.2f} €".replace(",", " ").replace(".", ",")  # noqa: E731
    panel = f"{s.base_url}/mixlight/admin/costes"
    head = {"title": "Presupuesto", "level": 2, "table": None, "items": [], "check": False, "text": [
        f"{email} ha guardado un presupuesto en la tienda.",
        f"Total: {money(t['total'])} (IVA incluido)",
        f"Coste: {money(t['cost_total'])} · Beneficio: {money(t['margin_total'])}",
        *([CHECKED[result["choices"]["checked"]]] if "checked" in result["choices"] else []),
        f"Ver el desglose: {panel}#presupuesto-{quote_id}", f"Hoja para imprimir, sin precios: {panel}/hoja/{quote_id}"]}
    sections = [head, *build_sheet.sheet(layout, result, text_block(note), doc_url(s))]
    subject = f"[Mixlight] Presupuesto nuevo: {money(t['total'])}, de {email}"
    return subject, build_sheet.as_text(sections), build_sheet.as_html(sections, subject)


def notify_quote(s, *args) -> None:
    """Avisa por correo al administrador. Si falla no pasa nada: el presupuesto está guardado y sale en el panel."""
    try:
        if not mail.send(s, s.support_email, *quote_mail(*args, s)):
            log.warning("Presupuesto %s: no se pudo avisar por correo", args[0])
    except Exception:  # noqa: BLE001
        log.exception("Presupuesto %s: no se pudo preparar el aviso", args[0])


# ------------------------------------------------------------------ web
def variant(html: str, only: bool) -> str:
    """La tienda (``<!--full-->…<!--/full-->``) o la página de solo los perfiles (``<!--only-->…<!--/only-->``)."""
    drop = "full" if only else "only"
    html = re.sub(rf"[ \t]*<!--{drop}-->.*?<!--/{drop}-->\n?", "", html, flags=re.S)
    return re.sub(r"[ \t]*<!--/?(?:full|only)-->\n?", "", html)


def export(db, user: User) -> list[dict]:
    """Presupuestos guardados, para «Descargar mis datos»: lo que ve el cliente, nunca los costes."""
    rows = db.scalars(select(ShopQuote).where(ShopQuote.user_id == user.id).order_by(ShopQuote.created_at)).all()
    return [{"created_at": aware(q.created_at).isoformat(), "status": q.status, "total": q.total, "note": q.note,
             "layout": q.layout, "result": shop_pricing.public_view(q.result)} for q in rows]


def register(app: FastAPI) -> None:
    s = app.state.settings
    Session_ = app.state.sessionmaker
    Base.metadata.create_all(Session_.kw["bind"], tables=[ShopSettings.__table__, ShopQuote.__table__])
    from .app import COOKIE, CSRF_HEADER  # import tardío: app.py importa este módulo

    def must_check() -> bool:
        """Decisión del usuario: antes de comprar hay que haber visto los controles en la pantalla. Obligatorio en
        cuanto se puede descargar el comprobador o Mixlight; mientras, la casilla está pero no impide guardar."""
        return s.check_tool or bool(s.mixlight_download_url)

    def user_of(request: Request, db, required: bool = True) -> User | None:
        """Misma autenticación que el resto del servidor (cookie del navegador o Bearer de la app)."""
        tok, via_cookie = None, False
        h = request.headers.get("authorization", "")
        if h.lower().startswith("bearer "):
            tok = h[7:].strip()
        elif request.cookies.get(COOKIE):
            tok, via_cookie = request.cookies[COOKIE], True
        row = None
        if tok:
            row = db.scalar(select(AuthToken).where(AuthToken.token_hash == token_hash(tok)))
            if row is not None and (row.kind not in ("web", "app") or
                                    (row.expires_at and aware(row.expires_at) < utcnow())):
                row = None
        if row is None:
            if required:
                raise ServiceError(401, "Inicia sesión")
            return None
        if via_cookie and request.method not in ("GET", "HEAD") and request.headers.get(CSRF_HEADER) != "rkbx":
            raise ServiceError(403, "Petición no permitida")
        return row.user

    def require_admin(request: Request, db) -> User:
        user = user_of(request, db)
        if not user.is_admin:
            raise ServiceError(403, "Solo un administrador puede hacer esto")
        return user

    async def body(request: Request) -> dict:
        raw = await request.body()
        if len(raw) > MAX_BODY:
            raise ServiceError(413, "El montaje es demasiado grande")
        try:
            data = json.loads(raw or b"{}")
        except ValueError:
            raise ServiceError(400, "JSON no válido")
        if not isinstance(data, dict):
            raise ServiceError(400, "JSON no válido")
        return data

    def api(data, status: int = 200) -> JSONResponse:
        resp = JSONResponse(data, status_code=status)
        resp.headers["Cache-Control"] = "no-store"
        resp.headers["X-Robots-Tag"] = "noindex, nofollow"
        return resp

    def page(name: str, request: Request, noindex: bool = False, only: bool = False) -> HTMLResponse:
        src = WEB / name
        html = i18n.translate_html(src.read_text(encoding="utf-8"),
                                   i18n.load_pairs(WEB / "i18n" / f"{src.stem}.en.json"))
        html = variant(html, only)
        from .mixlight import ICON_LINKS, top_bar
        html = html.replace("{{TOP}}", top_bar(i18n.prefix() + request.url.path, s.brand_name))
        if noindex:
            html = html.replace("<head>", '<head>\n<meta name="robots" content="noindex, nofollow">', 1)
        else:
            html = seo.tag(html, s, i18n.es_url(i18n.prefix() + request.url.path))
        html = html.replace("</head>", ICON_LINKS + i18n.LOGOUT + "</head>", 1)
        resp = HTMLResponse(html.replace("{{BRAND}}", escape(s.brand_name)))
        resp.headers["Content-Language"] = i18n.current()
        if noindex:
            resp.headers["X-Robots-Tag"] = "noindex, nofollow"
            resp.headers["Cache-Control"] = "no-store"
        return resp

    # ---------------------------------------------------------- páginas
    @app.get("/mixlight/tienda", include_in_schema=False)
    def shop_noslash():
        return RedirectResponse(i18n.prefix() + "/mixlight/tienda/", status_code=308)

    @app.get("/mixlight/tienda/", response_class=HTMLResponse)
    def shop_page(request: Request):
        return page("mixlight_shop.html", request)

    @app.get("/mixlight/perfiles", include_in_schema=False)
    def profiles_noslash():
        return RedirectResponse(i18n.prefix() + "/mixlight/perfiles/", status_code=308)

    @app.get("/mixlight/perfiles/", response_class=HTMLResponse)
    def profiles_page(request: Request):
        return page("mixlight_shop.html", request, only=True)

    @app.get("/mixlight/tienda/shop.css")
    def shop_css():
        return Response((WEB / "mixlight_shop.css").read_text(encoding="utf-8"), media_type="text/css",
                        headers={"Cache-Control": "public, max-age=3600"})

    @app.get("/mixlight/tienda/figures.js")
    def shop_figures():
        return Response((WEB / "mixlight_figures.js").read_text(encoding="utf-8"), media_type="text/javascript",
                        headers={"Cache-Control": "no-cache"})

    @app.get("/mixlight/admin/costes", response_class=HTMLResponse)
    def costs_page(request: Request):
        with Session_() as db:
            user = user_of(request, db, required=False)
            if user is None:
                return RedirectResponse(i18n.login_url(request), status_code=303)
            if not user.is_admin:
                return RedirectResponse(i18n.prefix() + "/mixlight/tienda/", status_code=303)
        return page("mixlight_costs.html", request, noindex=True)

    @app.get("/mixlight/admin/costes/hoja/{quote_id}", response_class=HTMLResponse)
    def quote_sheet(quote_id: str, request: Request):
        """Lo mismo que llega por correo, sin precios. También de los presupuestos anteriores."""
        with Session_() as db:
            user = user_of(request, db, required=False)
            if user is None:
                return RedirectResponse(i18n.login_url(request), status_code=303)
            require_admin(request, db)
            q = db.get(ShopQuote, quote_id)
            if q is None:
                raise ServiceError(404, "Ese presupuesto no existe")
            owner = db.get(User, q.user_id)
            title = f"Hoja de montaje · {aware(q.created_at):%d/%m/%Y} · {owner.email if owner else ''}"
            resp = HTMLResponse(build_sheet.as_html(build_sheet.sheet(q.layout, q.result, text_block(q.note), doc_url(s)), title))
            resp.headers["X-Robots-Tag"] = "noindex, nofollow"
            resp.headers["Cache-Control"] = "no-store"
            return resp

    # ---------------------------------------------------------- API pública
    @app.get("/mixlight/api/shop/options")
    def shop_options(request: Request):
        with Session_() as db:
            version, st = current_settings(db)
            user = user_of(request, db, required=False)
            return api({**shop_pricing.public_options(st, i18n.current()), "settings_version": version,
                        "must_check": must_check(), "check_tool": s.check_tool, "payment_available": False, "logged_in": user is not None,
                        "is_admin": bool(user and user.is_admin)})

    @app.get("/mixlight/api/shop/example-layout")
    def shop_example():
        return api(shop_pricing.EXAMPLE_LAYOUT)

    @app.post("/mixlight/api/shop/quote")
    async def shop_quote(request: Request):
        data = await body(request)
        with Session_() as db:
            _v, st = current_settings(db)
        return api(shop_pricing.public_view(run_quote(data.get("layout"), data.get("choices"), st)))

    @app.post("/mixlight/api/shop/checkout")
    async def shop_checkout():
        # Decisión del usuario: el cobro se decide más tarde (Paddle no vende hardware).
        raise ServiceError(503, "El pago de la tienda aún no está disponible", code="payment_unavailable")

    @app.get("/mixlight/api/shop/quotes")
    def my_quotes(request: Request):
        with Session_() as db:
            user = user_of(request, db)
            rows = db.scalars(select(ShopQuote).where(ShopQuote.user_id == user.id)
                              .order_by(ShopQuote.created_at.desc()).limit(MAX_QUOTES_PER_USER)).all()
            return api({"quotes": [quote_json(q, admin=False) for q in rows]})

    @app.post("/mixlight/api/shop/quotes")
    async def save_quote(request: Request):
        data = await body(request)
        with Session_() as db:
            user = user_of(request, db)
            if user.email_confirmed_at is None:
                raise ServiceError(403, "Confirma tu correo antes de seguir: abre el enlace que te hemos enviado "
                                        "(puedes pedir otro en «Mi cuenta»).", code="email_unconfirmed")
            n = db.scalar(select(func.count()).select_from(ShopQuote).where(ShopQuote.user_id == user.id))
            if n >= MAX_QUOTES_PER_USER:
                raise ServiceError(409, "Has llegado al máximo de {n} presupuestos guardados",
                                   params={"n": MAX_QUOTES_PER_USER})
            version, st = current_settings(db)
            result = run_quote(data.get("layout"), data.get("choices"), st)
            over = next((w for w in result["warnings"] if w["code"] in shop_pricing.OVER_LIMIT), None)
            if over:                                    # la página ya no deja; por si llega de otro modo
                raise ServiceError(400, over["message"], code="over_limit", params=over["params"])
            # Con micrófono en todos los controladores no hay programa de DJ que comprobar (decisión del usuario)
            if not result.get("only_profiles") and not all(x["mic"] for x in result["controllers"]):
                checked = data.get("checked") is True
                if not checked and must_check():
                    raise ServiceError(400, "Confirma antes que tienes una versión compatible y que has visto tus controles en la pantalla", code="not_checked")
                result["choices"]["checked"] = checked
            q = ShopQuote(user_id=user.id, settings_version=version, layout=data["layout"],
                          choices=result["choices"], result=result, total=result["totals"]["total"],
                          note=str(data.get("note") or "")[:1000] or None)
            db.add(q)
            db.commit()
            resp = api(quote_json(q, admin=False), status=201)
            # Después de responder: el cliente no espera al correo
            resp.background = BackgroundTask(notify_quote, s, q.id, user.email, q.note, q.layout, q.result)
            return resp

    def quote_json(q: ShopQuote, admin: bool, email: str | None = None, st: dict | None = None) -> dict:
        res = shop_pricing.with_own_work(q.result, st) if admin and st else q.result if admin else shop_pricing.public_view(q.result)
        out = {"id": q.id, "created_at": aware(q.created_at).isoformat(), "status": q.status,
               "settings_version": q.settings_version, "total": q.total, "note": q.note,
               "strips": len(res.get("strips", [])), "result": res}
        if admin:
            out["email"] = email
        return out

    # ---------------------------------------------------------- administración
    @app.get("/mixlight/api/shop/admin/settings")
    def admin_settings(request: Request):
        with Session_() as db:
            require_admin(request, db)
            version, st = current_settings(db)
            rows = db.scalars(select(ShopSettings).order_by(ShopSettings.version.desc()).limit(100)).all()
            return api({"version": version, "settings": st,
                        "defaults": shop_pricing.validate_settings(shop_pricing.DEFAULT_SETTINGS),
                        "versions": [{"version": r.version, "created_at": aware(r.created_at).isoformat(),
                                      "created_by": r.created_by, "note": r.note, "settings": r.data}
                                     for r in rows]})

    @app.put("/mixlight/api/shop/admin/settings")
    async def admin_save_settings(request: Request):
        data = await body(request)
        with Session_() as db:
            me = require_admin(request, db)
            try:
                clean = shop_pricing.validate_settings(data.get("settings"))
            except shop_pricing.SettingsError as exc:
                raise _settings_error(exc)
            row = ShopSettings(data=clean, created_by=me.email, note=str(data.get("note") or "")[:200] or None)
            db.add(row)
            db.commit()
            return api({"version": row.version, "settings": clean})

    @app.post("/mixlight/api/shop/admin/settings/{version}/restore")
    def admin_restore(request: Request, version: int):
        with Session_() as db:
            me = require_admin(request, db)
            old = db.get(ShopSettings, version)
            if old is None:
                raise ServiceError(404, "Esa versión de los ajustes no existe")
            try:
                clean = shop_pricing.validate_settings(old.data)
            except shop_pricing.SettingsError as exc:
                raise _settings_error(exc)
            row = ShopSettings(data=clean, created_by=me.email, note=f"↺ v{version}")
            db.add(row)
            db.commit()
            return api({"version": row.version, "settings": clean})

    @app.post("/mixlight/api/shop/admin/simulate")
    async def admin_simulate(request: Request):
        """«¿Cuánto cuesta este montaje?» con los ajustes guardados o con un borrador sin guardar."""
        data = await body(request)
        with Session_() as db:
            require_admin(request, db)
            _v, st = current_settings(db)
        if data.get("settings") is not None:
            try:
                st = shop_pricing.validate_settings(data["settings"])
            except shop_pricing.SettingsError as exc:
                raise _settings_error(exc)
        result = run_quote(data.get("layout"), data.get("choices"), st)
        return api({**result, "print": print_plan.plan(data.get("layout"), result, i18n.current())})

    @app.get("/mixlight/api/shop/admin/quotes/{quote_id}")
    def admin_quote(quote_id: str, request: Request):
        """Un presupuesto entero: el montaje que mandó el cliente, el cálculo guardado y lo que vio él."""
        with Session_() as db:
            require_admin(request, db)
            q = db.get(ShopQuote, quote_id)
            if q is None:
                raise ServiceError(404, "Ese presupuesto no existe")
            user = db.get(User, q.user_id)
            return api({**quote_json(q, admin=True, email=user.email if user else None,
                                       st=current_settings(db)[1]), "layout": q.layout,
                        "client": shop_pricing.public_view(q.result),
                        "print": print_plan.plan(q.layout, q.result, i18n.current())})

    @app.get("/mixlight/api/shop/admin/quotes")
    def admin_quotes(request: Request, days: int = 365):
        with Session_() as db:
            require_admin(request, db)
            since = utcnow() - timedelta(days=max(1, min(days, 3650)))
            rows = db.scalars(select(ShopQuote).where(ShopQuote.created_at >= since)
                              .order_by(ShopQuote.created_at.desc()).limit(200)).all()
            emails = dict(db.execute(select(User.id, User.email)
                                     .where(User.id.in_({q.user_id for q in rows}))).all()) if rows else {}
            st = current_settings(db)[1]
            return api({"quotes": [quote_json(q, admin=True, email=emails.get(q.user_id), st=st) for q in rows]})
