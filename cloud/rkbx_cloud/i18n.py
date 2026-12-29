"""Web en dos idiomas (español e inglés). Decisión del usuario: «la web tiene que estar en dos
idiomas mínimo», con direcciones ``/en/…`` y selector ES/EN.

- Español en ``/``, ``/entrar``, ``/cuenta``, ``/terminos``, ``/privacidad``; inglés en ``/en/``,
  ``/en/login``, ``/en/account``, ``/en/terms``, ``/en/privacy``. ``/en/r/``, ``/en/demo/``,
  ``/en/s/<token>/`` también existen. :class:`LangMiddleware` quita el prefijo ``/en`` (las rutas
  de FastAPI no cambian) y deja el idioma en :func:`current`.
- Los enlaces compartidos ``/s/<token>/``, ``/r/``, ``/demo/`` y la API no llevan idioma: se usa la
  cookie ``lang`` (el selector), si no ``X-Lang`` (la web) o ``Accept-Language`` (la app).
- La primera visita a ``/`` con el navegador en otro idioma que no sea español va a ``/en/``; quien
  eligió idioma con el selector (cookie) no se redirige nunca, y los buscadores tampoco.
- Las páginas están escritas en español; :func:`translate_html` aplica las parejas
  ``web/i18n/<página>.en.json`` (texto en español → inglés, también las de su JavaScript) y pasa
  los enlaces internos a su versión en inglés. Los textos legales en inglés son páginas aparte
  (``terms.en.html``, ``privacy.en.html``).
- Los mensajes del servidor (errores de la API) se escriben en español y se traducen con :func:`t`.
"""

from __future__ import annotations

import json
import re
from contextvars import ContextVar
from functools import lru_cache
from pathlib import Path
from urllib.parse import quote

LANGS = ("es", "en")
DEFAULT = "es"
COOKIE = "lang"
# Botón «Cerrar sesión» de todas las páginas (web/logout.js)
LOGOUT = '<script src="/static/logout.js" defer></script>\n'
_lang: ContextVar[str] = ContextVar("lang", default=DEFAULT)
_prefixed: ContextVar[bool] = ContextVar("lang_prefixed", default=False)

# Páginas con dirección propia en cada idioma (español → inglés)
SLUGS = {"entrar": "login", "sesiones": "sessions", "cuenta": "account", "terminos": "terms", "privacidad": "privacy",
         "retirada": "takedown", "admin": "admin", "academias": "academies", "academia": "academy"}
SLUGS_EN = {v: k for k, v in SLUGS.items()}
ES_PAGES = {"/", *("/" + k for k in SLUGS)}
# Guías (rkbx_cloud/guides.py): dirección entera en cada idioma, con las palabras que se buscan en él
GUIDES = {
    "/guias/": "/guides/",
    "/guias/practicar-mezclas-dj/": "/guides/dj-mixing-practice/",
    "/guias/rueda-camelot/": "/guides/camelot-wheel/",
    "/guias/grabar-sesion-dj/": "/guides/record-a-dj-set/",
    "/mixlight/guias/": "/mixlight/guides/",
    "/mixlight/guias/luces-led-rekordbox-serato/": "/mixlight/guides/led-lights-rekordbox-serato/",
    "/mixlight/guias/luces-habitacion-dj/": "/mixlight/guides/dj-room-led-lights/",
    "/mixlight/guias/comprobar-mi-equipo/": "/mixlight/guides/check-your-gear/",
    "/mixlight/guias/montar-barras-led/": "/mixlight/guides/build-led-bars/",
}
GUIDES_EN = {v: k for k, v in GUIDES.items()}
# Mixlight (web propia, /mixlight/…): sus páginas también tienen dirección por idioma (/en/mixlight/…);
# la API, los estáticos y los archivos de los planos no.
MIXLIGHT = "/mixlight"
MIXLIGHT_NO_LANG = ("/mixlight/api/", "/mixlight/static/", "/mixlight/diy/files/")


def is_es_page(path: str) -> bool:
    if path in ES_PAGES or path in GUIDES:
        return True
    return (path == MIXLIGHT or path.startswith(MIXLIGHT + "/")) and not path.startswith(MIXLIGHT_NO_LANG)


def current() -> str:
    return _lang.get()


def is_en() -> bool:
    return _lang.get() == "en"


def prefix() -> str:
    """``/en`` si la petición llegó por ``/en/…`` (para cookies con ruta y redirecciones)."""
    return "/en" if _prefixed.get() else ""


def url(path: str, lang: str | None = None) -> str:
    """Dirección de una página en un idioma: ``url("/entrar", "en")`` → ``/en/login``."""
    lang = lang or current()
    if lang != "en":
        return path
    base, sep, rest = path.partition("?")
    if base in GUIDES:
        return "/en" + GUIDES[base] + sep + rest
    head, slash, tail = base.lstrip("/").partition("/")
    return "/en/" + SLUGS.get(head, head) + slash + tail + sep + rest


def login_url(request, extra: str = "") -> str:
    """Entrar y volver después a la página pedida: los correos llevan a una sesión, a un presupuesto…"""
    from urllib.parse import quote
    q = request.url.query
    return url(f"/entrar?next={quote(url(request.scope['path'] + (f'?{q}' if q else '')), safe='/')}{extra}")


def es_url(path_en: str) -> str:
    """Dirección en español de una dirección ``/en/…`` (para el selector)."""
    rest = path_en[3:] if (path_en + "/").startswith("/en/") else path_en
    if not rest or rest == "/":
        return "/"
    if rest in GUIDES_EN:
        return GUIDES_EN[rest]
    head, sep, tail = rest.lstrip("/").partition("/")
    return "/" + SLUGS_EN.get(head, head) + (sep + tail if sep else "")


# ------------------------------------------------------------ detección
def from_accept_language(value: str | None) -> str | None:
    """Primer idioma admitido de ``Accept-Language`` (por orden de preferencia)."""
    best: list[tuple[float, int, str]] = []
    for i, part in enumerate((value or "").split(",")):
        code, _, params = part.strip().partition(";")
        q = 1.0
        m = re.search(r"q=([0-9.]+)", params)
        if m:
            try:
                q = float(m.group(1))
            except ValueError:
                q = 0.0
        lang = code.strip().lower()[:2]
        if lang and q > 0:
            best.append((-q, i, lang))
    for _, _, lang in sorted(best):
        if lang in LANGS:
            return lang
    return None


def _cookie(headers: dict[str, str], name: str) -> str | None:
    for part in headers.get("cookie", "").split(";"):
        k, _, v = part.strip().partition("=")
        if k == name:
            return v
    return None


def detect(headers: dict[str, str]) -> str:
    """Idioma de una petición sin prefijo: cookie del selector → X-Lang → Accept-Language."""
    for v in (_cookie(headers, COOKIE), headers.get("x-lang")):
        if v in LANGS:
            return v
    return from_accept_language(headers.get("accept-language")) or DEFAULT


def _is_bot(headers: dict[str, str]) -> bool:
    ua = headers.get("user-agent", "").lower()
    return any(w in ua for w in ("bot", "crawl", "spider", "slurp", "preview", "google-inspectiontool",
                               "googleother", "facebookexternalhit", "whatsapp"))


class LangMiddleware:
    """Middleware ASGI: ``/en/…`` → idioma inglés y ruta sin prefijo; detección en el resto."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        path = scope.get("path", "")
        headers = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope.get("headers", [])}
        prefixed = False
        if path == "/en":
            return await _redirect(send, "/en/")
        if path.startswith("/en/"):
            lang, prefixed = "en", True
            rest = path[3:]
            head, sep, tail = rest.lstrip("/").partition("/")
            if rest in GUIDES or SLUGS.get(head, head) != head:        # /en/entrar → /en/login (una sola dirección)
                return await _redirect(send, url(rest, "en") + _qs(scope))
            path = GUIDES_EN.get(rest) or "/" + SLUGS_EN.get(head, head) + (sep + tail if sep else "")
            scope = dict(scope, path=path, raw_path=path.encode())
        elif is_es_page(path):
            # Páginas en español: quien eligió inglés en el selector va a la suya; la primera visita
            # a la portada sigue el idioma del navegador.
            chosen = _cookie(headers, COOKIE)
            want = chosen if chosen in LANGS else None
            if want is None and path == "/" and not _is_bot(headers):
                want = from_accept_language(headers.get("accept-language"))
            if want == "en" and scope.get("method") in ("GET", "HEAD"):
                return await _redirect(send, url(path, "en") + _qs(scope))
            lang = "es"
        else:
            lang = detect(headers)
        t1, t2 = _lang.set(lang), _prefixed.set(prefixed)
        try:
            await self.app(scope, receive, send)
        finally:
            _lang.reset(t1)
            _prefixed.reset(t2)


def _qs(scope) -> str:
    q = scope.get("query_string", b"").decode("latin-1")
    return "?" + q if q else ""


async def _redirect(send, location: str) -> None:
    await send({"type": "http.response.start", "status": 302,
                "headers": [(b"location", location.encode("latin-1")), (b"vary", b"Accept-Language, Cookie"),
                            (b"content-length", b"0")]})
    await send({"type": "http.response.body", "body": b""})


def safe_next(path: str | None) -> str:
    """Solo direcciones de esta web (evita redirecciones abiertas)."""
    if not path or not path.startswith("/") or path.startswith("//") or "\\" in path:
        return "/"
    return path


# ------------------------------------------------------------ páginas
@lru_cache(maxsize=64)
def _pairs(path: str, mtime: float) -> tuple[tuple[str, str], ...]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    pairs = [(k, v) for k, v in data.items() if not k.startswith("//")]
    return tuple(sorted(pairs, key=lambda kv: -len(kv[0])))   # las más largas primero


def load_pairs(path: Path) -> tuple[tuple[str, str], ...]:
    if not path.is_file():
        return ()
    return _pairs(str(path), path.stat().st_mtime)


# Enlaces internos entre comillas: "/entrar", '/cuenta', `/r/?id=…`, "/" …
_LINK = re.compile(r'''(?P<q>["'`])(?P<p>/(?:entrar|sesiones|cuenta|academias|academia|admin|terminos|privacidad|retirada|r/|demo/|mixlight/admin/costes|guias/(?:[a-z0-9-]+/)?|mixlight/guias/[a-z0-9-]+/|mixlight/(?:[a-z-]+/)?)?)(?=["'`?#])''')


def translate_html(html: str, pairs, lang: str | None = None) -> str:
    """Página en español → idioma pedido (parejas de texto + enlaces + ``lang`` del documento)."""
    lang = lang or current()
    if lang == "es":
        return html
    for es, en in pairs:
        html = html.replace(es, en)
    html = html.replace('<html lang="es">', f'<html lang="{lang}">', 1)
    return _LINK.sub(lambda m: m.group("q") + url(m.group("p"), lang), html)


def lang_switch(current_path: str) -> str:
    """Selector ES · EN (enlaces a la misma página en el otro idioma; guardan la elección)."""
    here = current()
    es_path = es_url(current_path) if (current_path + "/").startswith("/en/") else current_path
    en_path = current_path if (current_path + "/").startswith("/en/") else url(current_path, "en")
    items = []
    for code, target in (("es", es_path), ("en", en_path)):
        on = code == here
        # Texto discreto (diseño «Cabina»): el idioma actual en blanco roto, el otro apagado
        style = ("padding:4px 2px;font:500 13px/1.4 Geist,'Segoe UI',system-ui,sans-serif;text-decoration:none;"
                 + ("color:#F2F2F4" if on else "color:#7C7C84"))
        current_attr = ' aria-current="true"' if on else ""
        items.append(f'<a href="/lang/{code}?next={quote(target, safe="/?=&")}" hreflang="{code}" lang="{code}"'
                     f'{current_attr} style="{style}">{code.upper()}</a>')
    sep = '<span aria-hidden="true" style="color:#7C7C84;font-size:13px">·</span>'
    return ('<nav class="langs" aria-label="Idioma / Language" style="display:inline-flex;align-items:center;gap:6px;'
            'vertical-align:middle">' + sep.join(items) + "</nav>")


def site_nav(current_path: str) -> str:
    """Menú de las páginas con la sesión iniciada (``{{NAV}}``). logout.js enseña «Academia» a quien está en una
    y «Administración» a quien administra."""
    here = es_url(current_path) if (current_path + "/").startswith("/en/") else current_path
    items = []
    for path, label in (("/sesiones", "Mis sesiones"), ("/academia", "Academia"), ("/cuenta", "Mi cuenta"), ("/admin", "Administración")):
        on = ' aria-current="page"' if here.rstrip("/") == path else ""
        only = {"/admin": " data-admin hidden", "/academia": "" if on else " data-academy hidden"}.get(path, "")
        items.append(f'<a href="{url(path)}"{on}{only}>{t(label)}</a>')
    return f'<nav class="menu-top" aria-label="{t("Menú")}">{"".join(items)}</nav>'


def alternates(base_url: str, es_path: str) -> list[tuple[str, str]]:
    """Direcciones de una página por idioma. Para el resto de idiomas (``x-default``): la portada, que elige
    según el navegador, y en las demás la inglesa."""
    base = base_url.rstrip("/")
    es, en = base + es_path, base + url(es_path, "en")
    return [("es", es), ("en", en), ("x-default", es if es_path == "/" else en)]


def hreflang_links(base_url: str, es_path: str) -> str:
    """``<link rel="alternate" hreflang>`` para que los buscadores indexen los dos idiomas."""
    return "".join(f'<link rel="alternate" hreflang="{code}" href="{href}">\n'
                   for code, href in alternates(base_url, es_path))


# ------------------------------------------------------------ mensajes del servidor
# Clave = texto en español tal cual se escribe en el código (con {parámetros}).
EN: dict[str, str] = {
    "Demasiados intentos. Espera un poco.": "Too many attempts. Please wait a moment.",
    "JSON no válido": "Invalid JSON",
    "Inicia sesión": "Please sign in",
    "Petición no permitida": "Request not allowed",
    "No existe": "Not found",
    "No hemos podido leer el audio. Prueba a exportarlo otra vez en WAV, FLAC o MP3.":
        "We couldn't read the audio. Try exporting it again as WAV, FLAC or MP3.",
    "La grabación es demasiado corta: hacen falta al menos 30 segundos.":
        "The recording is too short: at least 30 seconds are needed.",
    "No hemos encontrado un ritmo claro en la grabación.": "We couldn't find a clear beat in the recording.",
    "El análisis ha fallado. Vuelve a intentarlo o escríbenos.": "The analysis failed. Try again or write to us.",
    "Formato no admitido. Sube la sesión en WAV, FLAC, MP3 u OGG.":
        "Unsupported format. Upload your set as WAV, FLAC, MP3 or OGG.",
    "Tamaño de archivo no válido": "Invalid file size",
    "El archivo ocupa demasiado (máximo {gb} GB). Prueba en FLAC o MP3.":
        "The file is too big (maximum {gb} GB). Try FLAC or MP3.",
    "Ya has probado {n} sesiones en los últimos {days} días.": "You have already tried {n} sets in the last {days} days.",
    "El escenario no es válido": "The stage isn't valid",
    "La imagen no es válida": "The image isn't valid",
    "Ponle un nombre al escenario": "Give the stage a name",
    "Ya tienes {n} escenarios guardados. Borra alguno para guardar otro.":
        "You already have {n} saved stages. Delete one to save another.",
    "La subida no ha terminado. Vuelve a intentarlo.": "The upload didn't finish. Please try again.",
    "Correo no válido": "Invalid email address",
    "La contraseña debe tener al menos {n} caracteres": "The password must be at least {n} characters long",
    "Hay que aceptar los términos de uso y la política de privacidad":
        "You must accept the terms of use and the privacy policy",
    "Ya existe una cuenta con ese correo": "An account with that email already exists",
    "Correo o contraseña incorrectos": "Wrong email or password",
    "Ya tienes {n} equipos conectados a esta cuenta. Desconecta uno en «Mi cuenta» (en la web) y vuelve a intentarlo.":
        "You already have {n} computers connected to this account. Disconnect one in “My account” "
        "(on the website) and try again.",
    "App de escritorio": "Desktop app",
    "La contraseña actual no es correcta": "The current password is not correct",
    "La recuperación por correo no está disponible: escribe a {email} para restablecer la contraseña":
        "Password recovery by email is not available: write to {email} to reset your password",
    "La sesión sigue bloqueada: bórrala o restáurala": "The session is still blocked: delete it or restore it",
    "El enlace ha caducado o ya se ha usado.": "The link has expired or has already been used.",
    "La contraseña no es correcta": "The password is not correct",
    "Cancela antes la suscripción (Gestionar suscripción) y vuelve a intentarlo":
        "Cancel your subscription first (Manage subscription) and try again",
    "No hay ninguna suscripción que gestionar": "There is no subscription to manage",
    "No se pudo abrir el portal de pagos. Inténtalo más tarde.":
        "The payment portal could not be opened. Please try again later.",
    "No se pudo abrir el portal de pagos": "The payment portal could not be opened",
    "No se puede cambiar de plan así": "The plan cannot be changed this way",
    "Tienes más de {n} sesiones: borra algunas antes de bajar de plan":
        "You have more than {n} sessions: delete some before downgrading",
    "No se pudo cambiar el plan. Inténtalo más tarde.": "The plan could not be changed. Please try again later.",
    "Tu banco ha rechazado el cobro de la diferencia. Revisa el método de pago en «Gestionar suscripción» y vuelve a intentarlo.": "Your bank declined the charge for the difference. Check your payment method under “Manage subscription” and try again.",
    "Tu suscripción anterior ya no existe en Paddle. Recarga la página y pulsa «Contratar».": "Your previous subscription no longer exists in Paddle. Reload the page and click “Subscribe”.",
    "firma no válida": "invalid signature",
    "Solo un administrador puede elegir la demo pública": "Only an administrator can choose the public demo",
    "Solo un administrador puede quitar la demo pública": "Only an administrator can remove the public demo",
    "Todavía no hay sesión de demostración": "There is no demo session yet",
    "Este enlace no existe": "This link does not exist",
    "Este enlace ya no está disponible": "This link is no longer available",
    "No se pudo leer el audio de ese tramo": "Could not read the audio of that part",
    "URL no válida o caducada": "Invalid or expired URL",
    "Content-Type distinto del firmado": "Content-Type differs from the signed one",
    "Tamaño distinto del declarado ({got} ≠ {expected})": "Size differs from the declared one ({got} ≠ {expected})",
    # service.py
    "Faltan los datos de la sesión": "The session data is missing",
    "Los datos de la sesión son demasiado grandes": "The session data is too large",
    "Tipo de archivo no admitido": "File type not supported",
    "El audio debe subirse en FLAC (sin pérdida)": "Audio must be uploaded as FLAC (lossless)",
    "La sesión dura más de {h} h": "The session is longer than {h} h",
    "Tu plan permite sesiones de hasta {h} h. Mejora el plan para subir sesiones de hasta {max} h.":
        "Your plan allows sessions of up to {h} h. Upgrade your plan to upload sessions of up to {max} h.",
    "Tamaño no admitido para {kind}": "Size not allowed for {kind}",
    "Esta sesión ya está en la nube": "This session is already in the cloud",
    "Has llegado al límite de tu plan ({n} sesiones). Borra alguna o mejora el plan.":
        "You have reached your plan's limit ({n} sessions). Delete one or upgrade your plan.",
    "Has llegado al límite de tu plan ({n} sesiones)": "You have reached your plan's limit ({n} sessions)",
    "Falta por subir {kind} (o llegó incompleto)": "{kind} has not been uploaded (or arrived incomplete)",
    "El audio no es válido: {error}": "The audio is not valid: {error}",
    # nombres de los planes
    "Gratis": "Free",
    # páginas generadas en el servidor
    "Mis sesiones": "My sessions",
    "Mi cuenta": "My account",
    "Academia": "Academy",
    "Administración": "Administration",
    "Menú": "Menu",
    "Sesión de ejemplo grabada con la app, con música sin copyright. Pulsa ▶ Play y mira cómo se mueven los knobs y faders.":
        "Example session recorded with the app, with copyright-free music. Press ▶ Play and watch the knobs and faders move.",
    "Crear cuenta gratis": "Create a free account",
    "Sesión compartida": "Shared session",
    "Sesión de DJ": "DJ set",
    "Escucha la mezcla y mira cada transición, con los knobs y faders en movimiento.":
        "Listen to the mix and watch every transition, with the knobs and faders moving.",
    # correo
    "Restablecer la contraseña de {brand}": "Reset your {brand} password",
    "Hola:\n\nPara elegir una contraseña nueva abre este enlace (caduca en 1 hora):\n\n{link}\n\nSi no lo has pedido tú, ignora este correo.\n\nDudas: {support}":
        "Hello,\n\nTo choose a new password, open this link (it expires in 1 hour):\n\n{link}\n\n"
        "If you did not request it, ignore this email.\n\nQuestions: {support}",
    "Confirma tu cuenta de {brand}": "Confirm your {brand} account",
    "Hola:\n\nPara activar tu cuenta de {brand} abre este enlace (caduca en {days} días):\n\n{link}\n\n"
    "Hasta entonces puedes entrar en la web, pero no conectar la app, subir ni compartir sesiones ni contratar un plan. "
    "Si no has creado tú la cuenta, ignora este correo: se borrará sola.\n\nDudas: {support}":
        "Hello,\n\nTo activate your {brand} account, open this link (it expires in {days} days):\n\n{link}\n\n"
        "Until then you can sign in to the website, but you cannot connect the app, upload or share sessions, or buy a plan. "
        "If you did not create this account, ignore this email: it will be deleted automatically.\n\nQuestions: {support}",
    "Confirma tu correo antes de seguir: abre el enlace que te hemos enviado (puedes pedir otro en «Mi cuenta»).":
        "Please confirm your email first: open the link we sent you (you can ask for another one in \u201cMy account\u201d).",
    "No se pudo enviar el correo. Inténtalo más tarde o escribe a {email}.":
        "The email could not be sent. Try again later or write to {email}.",
    "Esta sesión está en revisión por una solicitud de retirada: no se puede compartir":
        "This session is under review following a removal request: it cannot be shared",
    "Rellena tu nombre, la dirección y la obra afectada": "Fill in your name, the address and the affected work",
    "Hay que marcar las dos declaraciones": "You must tick both declarations",
    "Solicitud de retirada sobre una de tus sesiones": "Removal request about one of your sessions",
    "Hemos recibido una solicitud de retirada (referencia {ref}) sobre tu sesión del {date}. Mientras la revisamos, "
    "sus enlaces compartidos quedan anulados; tú sigues viéndola en tu cuenta.\n\nSi crees que es un error, responde "
    "a {support} con la referencia.":
        "We have received a removal request (reference {ref}) about your session from {date}. While we review it, "
        "its shared links are revoked; you can still see it in your account.\n\nIf you think this is a mistake, "
        "write to {support} quoting the reference.",
    "Solo un administrador puede hacer esto": "Only an administrator can do this",
    "Tu cuenta no tiene permiso para enviar offsets de Rekordbox":
        "Your account isn't allowed to submit Rekordbox offsets",
    "La tabla de offsets no es válida": "The offsets table isn't valid",
    "La tabla de offsets es demasiado grande": "The offsets table is too large",
    "Acción no válida": "Invalid action",
    "Plan no válido": "Invalid plan",
    "Rekordbox {version} ya está calibrada y validada; no hace falta enviarla otra vez.":
        "Rekordbox {version} is already calibrated and validated; there's no need to submit it again.",
    "Tu calibración de Rekordbox {version}": "Your Rekordbox {version} calibration",
    "¡Gracias por calibrar Rekordbox {version}! Ya está publicada: todos los usuarios con esa versión la reciben "
    "solos.": "Thank you for calibrating Rekordbox {version}! It's now published: everyone on that version gets "
              "it automatically.",
    "Tu recompensa Fundador: {months} meses del plan {plan} gratis. Canjea este código en «Mi cuenta»: {code}":
        "Your Founder reward: {months} months of the {plan} plan for free. Redeem this code in “My account”: {code}",
    "La promoción Fundador ha terminado": "The Founder promotion has ended",
    "Perfil no válido": "Invalid profile",
    "Meses (1-24) o usos (1-1000) no válidos": "Invalid months (1-24) or uses (1-1000)",
    "Ese código no existe o ya no vale": "That code doesn't exist or is no longer valid",
    "Ese código ya se ha usado": "That code has already been used",
    "Ya has canjeado este código": "You've already redeemed this code",
    "Gracias por calibrar Rekordbox {version}. Otra calibración de esa versión ya se ha validado antes, así que la "
    "tuya no se usará. Si tienes otra versión sin calibrar, nos ayudas mucho con ella.":
        "Thank you for calibrating Rekordbox {version}. Another calibration of that version was validated first, so "
        "yours won't be used. If you have another version that isn't calibrated yet, it would help us a lot.",
    "¡Gracias por calibrar Rekordbox {version}! Ya está publicada: todos los usuarios con esa versión la reciben "
    "solos. Te escribiremos con tu recompensa.":
        "Thank you for calibrating Rekordbox {version}! It's now published: everyone on that version gets it "
        "automatically. We'll be in touch about your reward.",
    "Gracias por calibrar Rekordbox {version}. Esta vez no hemos podido usarla; escríbenos a {support} si quieres "
    "repetirla con nuestra ayuda.":
        "Thank you for calibrating Rekordbox {version}. We couldn't use it this time; write to {support} if you'd "
        "like to try again with our help.",
    "No puedes quitarte a ti mismo el permiso de administrador": "You can't remove your own administrator access",
    "No puedes borrar tu propia cuenta desde el panel": "You can't delete your own account from the panel",
    "El correo escrito no es el de la cuenta: no se ha borrado nada": "The email typed isn't the account's: nothing has been deleted",
    "Tiene una suscripción activa: cancélala en Paddle antes de borrar la cuenta":
        "It has an active subscription: cancel it in Paddle before deleting the account",
    "Gestiona una academia activa: párala antes en Academias": "It manages an active academy: stop it under Academies first",
    "Hemos retirado una de tus sesiones": "We have removed one of your sessions",
    "Tras revisar la solicitud de retirada {ref}, hemos borrado tu sesión del {date}.\n\nDudas: {support}":
        "After reviewing removal request {ref}, we have deleted your session from {date}.\n\nQuestions: {support}",
    "Tu sesión vuelve a estar disponible": "Your session is available again",
    "Hemos revisado la solicitud de retirada {ref}: tu sesión del {date} vuelve a estar disponible. Los enlaces que "
    "tenía siguen anulados; crea otros si los necesitas.":
        "We have reviewed removal request {ref}: your session from {date} is available again. Its previous links "
        "remain revoked; create new ones if you need them.",
}


def t(message: str, lang: str | None = None, **params) -> str:
    """Mensaje del servidor en el idioma de la petición (sin traducción → español)."""
    lang = lang or current()
    text = EN.get(message, message) if lang == "en" else message
    if params:
        try:
            text = text.format(**params)
        except (KeyError, IndexError, ValueError):
            text = message.format(**params)
    return text
