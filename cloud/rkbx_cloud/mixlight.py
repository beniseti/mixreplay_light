"""Web de Mixlight (complemento de luces) en ``/mixlight`` (inglés: ``/en/mixlight``). CLAUDE.md §19.

Diseño propio (estilo A: escenario cálido, ámbar y negro), distinto de MixReplay, con la misma
cuenta (cookie de MixReplay). Rutas:

- ``/mixlight/``: landing; capacidades pintadas desde ``api/catalog`` (catálogo automático,
  ``web/mixlight_catalog.json``, generado con ``cloud/tools/make_mixlight_catalog.py``).
- ``/mixlight/diy/``: planos para montarlo (placa de puntos y PCB), generados desde ``docs/luces/*.md``
  con ``cloud/tools/make_mixlight_diy.py`` (``web/mixlight_diy.json``). Solo se sirven los archivos
  que enlazan esos documentos (``/mixlight/diy/files/…``).
- ``/mixlight/static/…``: archivos compartidos con la página local del PC (``src/rkbx_lights/web``,
  ``MIXLIGHT_WEB_DIR``): solo extensiones permitidas y sin salir de la carpeta.
- ``/mixlight/escenario/`` y ``vista-previa/``: demo para probar; el escenario se puede guardar y compartir
  con un enlace (:mod:`.mixlight_stages`)
  (``<MIXLIGHT_WEB_DIR>/<nombre>.html``; 404 si no existe). «Mis tiras» y «Efectos» solo están en el
  PC; aquí sus direcciones llevan al escenario.
- ``/mixlight/descargar``: cuenta el clic con su origen (:mod:`.sources`) y lleva a ``MIXLIGHT_DOWNLOAD_URL``.
- ``/mixlight/comprobador``: lo mismo con el comprobador sin instalar, si está en la carpeta de descargas.
- ``/mixlight/ig`` (``tt``, ``yt``, ``fb``) y ``/mixlight/ig/<publicación>``: enlaces cortos de las redes; ponen
  los UTM y llevan a la portada.
- ``/mixlight/prueba/``: subir la grabación de una sesión y verla con luces (:mod:`.mixlight_demo`).
- API: ``GET api/info``, ``GET api/layout`` (siempre el escenario de ejemplo), ``GET api/catalog``.
"""

from __future__ import annotations

import json
import re
from functools import lru_cache
from html import escape
from pathlib import Path
from typing import Callable

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from starlette.exceptions import HTTPException

from . import clip, i18n, mixlight_demo, mixlight_stages, seo, sources
from .db import CloudSession
from .security import RateLimiter
from .service import ServiceError
from . import releases
from .settings import CHECK_TOOL

WEB = Path(__file__).with_name("web")
CATALOG_FILE = WEB / "mixlight_catalog.json"
DIY_FILE = WEB / "mixlight_diy.json"
BASE = "/mixlight"

# Páginas compartidas con el PC que se enseñan en la web: dirección → archivo en MIXLIGHT_WEB_DIR
EDITOR_PAGES = {"escenario": "escenario.html", "vista-previa": "vista-previa.html"}
# Lo que ven los buscadores de esas páginas (su <title> es el del PC): idioma → (título, descripción)
EDITOR_HEAD = {
    "vista-previa": {
        "es": ("Simulador 3D de luces LED para DJ, con música · Mixlight",
               "Mira en 3D cómo unas tiras LED siguen una sesión de DJ: en una habitación, una discoteca, un club o una "
               "rave. En el navegador, sin instalar nada y sin cuenta."),
        "en": ("3D LED light show simulator for DJs, with music · Mixlight",
               "Watch LED strips follow a DJ set in 3D: in a bedroom, a small club, a two-floor club or a rave. In your "
               "browser, with nothing to install and no account.")},
    "escenario": {
        "es": ("Configurador 3D de luces LED para cabina de DJ · Mixlight",
               "Coloca tiras LED rectas, en arco, en círculo o con letras alrededor de tu cabina de DJ y míralas "
               "encendidas en 3D. Guarda el escenario y compártelo."),
        "en": ("3D LED light planner for DJ booths and rooms · Mixlight",
               "Place straight, curved, circular or lettered LED strips around your DJ booth and see them lit in 3D. Save "
               "your stage and share it with a link.")},
}
LOCAL_PAGES = ("tiras", "efectos")          # solo en el PC: aquí llevan al escenario

STATIC_TYPES = {
    ".css": "text/css; charset=utf-8", ".js": "text/javascript; charset=utf-8",
    ".mjs": "text/javascript; charset=utf-8", ".json": "application/json",
    ".svg": "image/svg+xml", ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
    ".webp": "image/webp", ".gif": "image/gif", ".woff2": "font/woff2", ".woff": "font/woff",
    ".ttf": "font/ttf", ".txt": "text/plain; charset=utf-8", ".glb": "model/gltf-binary",
}
DIY_TYPES = {".png": "image/png", ".svg": "image/svg+xml", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
             ".webp": "image/webp", ".zip": "application/zip"}


# Textos que se generan aquí (el resto de las páginas se traduce con web/i18n/<página>.en.json)
TEXTS = {
    "Luces LED en una sesión de DJ, en 3D": "LED lights on a DJ set, in 3D",
    "Descargar Mixlight para Windows": "Download Mixlight for Windows",
    "Descargar {brand}": "Download {brand}",
    "JSON no válido": "Invalid JSON",
    "Sesión de ejemplo": "Example session",
    "Mi sesión": "My session",
    "Windows · Próximamente": "Windows · Coming soon",
    "Mixlight, inicio": "Mixlight, home",
    "Páginas de Mixlight": "Mixlight pages",
    "Inicio": "Home",
    "Configurador": "Configurator",
    "Vista previa": "Preview",
    "Con tu sesión": "With your set",
    "Controlador": "Controller",
    "Costes": "Costs",
    "Entrar": "Sign in",
}


def tx(text: str, **params) -> str:
    out = TEXTS.get(text, text) if i18n.is_en() else text
    return out.format(**params) if params else out


# ------------------------------------------------------------ datos generados
@lru_cache(maxsize=4)
def _load_json(path: str, mtime: float) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def load_json(path: Path) -> dict:
    return _load_json(str(path), path.stat().st_mtime)


def catalog() -> dict:
    return load_json(CATALOG_FILE)


def diy() -> dict:
    return load_json(DIY_FILE)


# ------------------------------------------------------------ páginas
def lang_switch(here: str) -> str:
    """Selector ES · EN con el estilo de Mixlight (clases de la página, no los colores de MixReplay)."""
    cur = i18n.current()
    es_path = i18n.es_url(here) if (here + "/").startswith("/en/") else here
    en_path = here if (here + "/").startswith("/en/") else i18n.url(here, "en")
    from urllib.parse import quote
    items = []
    for code, target in (("es", es_path), ("en", en_path)):
        attr = ' aria-current="true"' if code == cur else ""
        items.append(f'<a href="/lang/{code}?next={quote(target, safe="/?=&")}" hreflang="{code}" lang="{code}"{attr}>'
                     f'{code.upper()}</a>')
    return '<nav class="ml-langs" aria-label="Idioma / Language">' + "".join(items) + "</nav>"


LOGO = '<span class="mark" aria-hidden="true"></span>Mixlight'
# Icono de la pestaña de todas las páginas de Mixlight (packaging/make_icon.py hace los PNG)
ICON_LINKS = (f'<link rel="icon" type="image/svg+xml" href="{BASE}/static/mixlight-icon.svg">'
              f'<link rel="icon" type="image/png" href="{BASE}/static/mixlight-icon.png">'
              f'<link rel="apple-touch-icon" href="{BASE}/static/mixlight-touch-icon.png">\n')
# Menú de la cabecera común: (dirección tras /mixlight/, texto)
MENU = (("", "Inicio"), ("vista-previa/", "Vista previa"), ("escenario/", "Configurador"), ("prueba/", "Con tu sesión"),
        ("tienda/", "Controlador"), ("clubs/", "Clubs"))


def top_bar(here: str, brand: str, wide: bool = False) -> str:
    """Cabecera común de todas las páginas de la web de Mixlight: el logo lleva a la portada.

    ``wide``: de lado a lado (editores a pantalla completa). El nombre del botón de la cuenta y «Costes»
    (administradores) los ajusta ``logout.js``.
    """
    path = i18n.es_url(here) if (here + "/").startswith("/en/") else here
    links = ""
    for p, name in MENU:
        cur = ' aria-current="page"' if path == f"{BASE}/{p}" else ""
        links += f'<a href="{i18n.url(f"{BASE}/{p}")}"{cur}>{tx(name)}</a>'
    return (f'<header class="ml-bar{" wide" if wide else ""}"><div class="ml-wrap">'
            f'<a class="ml-logo" href="{i18n.url(BASE + "/")}" aria-label="{tx("Mixlight, inicio")}">{LOGO}</a>'
            f'<nav class="ml-nav" aria-label="{tx("Páginas de Mixlight")}">{links}'
            f'<a class="other" href="{i18n.url("/?web=1")}">{escape(brand)}</a></nav>'
            f'<div class="right">{lang_switch(here)}'
            f'<a class="btn" id="navAdmin" href="{i18n.url(BASE + "/admin/costes")}" hidden>{tx("Costes")}</a>'
            f'<a class="btn" id="navAccount" href="{i18n.url("/entrar")}">{tx("Entrar")}</a></div></div></header>'
            # en el móvil el menú se desplaza de lado: que se vea la página en la que se está
            '<script>(()=>{const n=document.querySelector(".ml-bar .ml-nav"),a=n.querySelector("[aria-current]");'
            'if(a)n.scrollLeft=a.offsetLeft-n.offsetLeft-16})()</script>')


def _send(html: str, status: int = 200) -> HTMLResponse:
    resp = HTMLResponse(html.replace("</head>", ICON_LINKS + i18n.LOGOUT + "</head>", 1), status_code=status)
    resp.headers["Content-Language"] = i18n.current()
    return resp


def register(app: FastAPI, auth: Callable, client_ip: Callable[[Request], str]) -> None:
    """Añade las rutas de Mixlight. ``auth(request, db, required)`` es el de :mod:`.app`."""
    s = app.state.settings
    limiter = RateLimiter()
    Session_ = app.state.sessionmaker

    def here(request: Request) -> str:
        return i18n.prefix() + request.url.path

    def render(name: str, request: Request, values: dict[str, str], index: bool = True,
               extra: str = "") -> HTMLResponse:
        src = WEB / name
        html = i18n.translate_html(src.read_text(encoding="utf-8"),
                                   i18n.load_pairs(WEB / "i18n" / f"{src.stem}.en.json"))
        html = html.replace("{{TOP}}", top_bar(here(request), s.brand_name))
        for k, v in values.items():
            html = html.replace("{{" + k + "}}", v)
        if index:
            html = seo.tag(html, s, i18n.es_url(here(request)), extra=extra)
        return _send(html.replace("{{BRAND}}", escape(s.brand_name)))

    def download_values() -> dict[str, str]:
        if s.mixlight_download_url:
            ml = (f'<a class="btn btn-primary" href="{BASE}/descargar">'
                  f'{tx("Descargar Mixlight para Windows")}</a>')
        else:
            ml = f'<span class="btn btn-off" aria-disabled="true">{tx("Windows · Próximamente")}</span>'
        mr_href = "/descargar" if s.download_url else i18n.url("/?web=1")
        mr = f'<a href="{escape(mr_href)}">{escape(tx("Descargar {brand}", brand=s.brand_name))}</a>'
        return {"ML_DOWNLOAD": ml, "MR_DOWNLOAD": mr, "MR_HOME": i18n.url("/?web=1")}

    def page_exists(slug: str) -> bool:
        return (Path(s.mixlight_web_dir) / EDITOR_PAGES[slug]).is_file()

    # -------------------------------------------------------- landing y planos
    @app.get(BASE)
    def ml_redirect(request: Request):
        q = request.url.query                   # los UTM no se pierden por faltar la barra final
        return RedirectResponse(i18n.prefix() + BASE + "/" + (f"?{q}" if q else ""), status_code=301)

    @app.get(BASE + "/", response_class=HTMLResponse)
    def ml_landing(request: Request):
        return render("mixlight.html", request, download_values(), extra=seo.mixlight_data(s))

    @app.get(BASE + "/descargar")
    def ml_download(request: Request):
        """Lleva al instalador de Mixlight y cuenta el clic con su origen."""
        if not s.mixlight_download_url:
            return RedirectResponse(i18n.prefix() + BASE + "/", status_code=302)
        with Session_() as db:
            sources.count_download(db, request, "mixlight", auth(request, db, required=False))
        return RedirectResponse(releases.latest_url(s, s.mixlight_download_url), status_code=302, headers={"Cache-Control": "no-store"})

    @app.get(BASE + "/comprobador")
    def ml_check_tool(request: Request):
        """Descarga el comprobador del equipo (un .exe que no se instala) y cuenta el clic con su origen."""
        if not s.check_tool:
            return RedirectResponse(i18n.url(BASE + "/guias/comprobar-mi-equipo/"), status_code=302)
        with Session_() as db:
            sources.count_download(db, request, "mixlight_check", auth(request, db, required=False))
        return RedirectResponse(f"/descargas/{CHECK_TOOL}", status_code=302, headers={"Cache-Control": "no-store"})

    def short_link(code: str):
        def go(request: Request, content: str = "bio"):
            lang = "en" if i18n.is_en() else i18n.detect({k.lower(): v for k, v in request.headers.items()})
            q = f"utm_source={sources.SHORT_LINKS[code]}&utm_campaign={sources.SHORT_CAMPAIGN}"
            if sources.clean(content):
                q += f"&utm_content={sources.clean(content)}"
            return RedirectResponse(f"{i18n.url(BASE + '/', lang)}?{q}", status_code=302,
                                    headers={"Cache-Control": "no-store", "Vary": "Accept-Language, Cookie"})
        app.add_api_route(f"{BASE}/{code}", go, methods=["GET"], name=f"ml_short_{code}")
        app.add_api_route(f"{BASE}/{code}/{{content}}", go, methods=["GET"], name=f"ml_short_{code}_content")

    for code in sources.SHORT_LINKS:
        short_link(code)

    @app.get(BASE + "/clubs")
    def ml_clubs_redirect(request: Request):
        q = request.url.query
        return RedirectResponse(i18n.prefix() + BASE + "/clubs/" + (f"?{q}" if q else ""), status_code=301)

    @app.get(BASE + "/clubs/", response_class=HTMLResponse)
    def ml_clubs(request: Request):
        """Instalación para clubs, en compra o alquiler (el formulario, en :mod:`.mixlight_clubs`)."""
        return render("mixlight_clubs.html", request, {})

    @app.get(BASE + "/diy")
    def ml_diy_redirect():
        return RedirectResponse(i18n.prefix() + BASE + "/diy/", status_code=301)

    @app.get(BASE + "/diy/", response_class=HTMLResponse)
    def ml_diy(request: Request):
        data = diy()["docs"]
        lang = "en" if i18n.is_en() else "es"
        values = {**download_values(),
                  "DIY_PLACA_TITLE": escape(data["placa"][lang]["title"]), "DIY_PLACA": data["placa"][lang]["html"],
                  "DIY_PCB_TITLE": escape(data["pcb"][lang]["title"]), "DIY_PCB": data["pcb"][lang]["html"]}
        return render("mixlight_diy.html", request, values)

    @app.get(BASE + "/diy/files/{path:path}")
    def ml_diy_file(path: str):
        if path not in diy()["files"]:          # solo lo que enlazan los planos
            raise ServiceError(404, "No existe")
        f = Path(s.mixlight_docs_dir) / path
        ctype = DIY_TYPES.get(f.suffix.lower())
        if ctype is None or not f.is_file():
            raise ServiceError(404, "No existe")
        headers = {"Cache-Control": "public, max-age=3600"}
        if f.suffix.lower() == ".zip":
            headers["Content-Disposition"] = f'attachment; filename="{f.name}"'
        return Response(f.read_bytes(), media_type=ctype, headers=headers)

    # -------------------------------------------------------- estáticos compartidos con el PC
    @app.get(BASE + "/static/{path:path}")
    def ml_static(path: str):
        root = Path(s.mixlight_web_dir).resolve()
        parts = path.split("/")
        if not path or any(not p or p.startswith(".") for p in parts) or "\\" in path:
            raise ServiceError(404, "No existe")
        f = (root / path).resolve()
        ctype = STATIC_TYPES.get(f.suffix.lower())
        if ctype is None or root not in f.parents or not f.is_file():
            raise ServiceError(404, "No existe")
        age = 3600 if "vendor" in f.parts or "fonts" in f.parts else 300     # lo nuestro cambia: poca caché
        return Response(f.read_bytes(), media_type=ctype, headers={"Cache-Control": f"public, max-age={age}"})

    # -------------------------------------------------------- editores (páginas compartidas con el PC)
    def editor(slug: str):
        def redirect(request: Request):
            q = request.url.query
            return RedirectResponse(f"{i18n.prefix()}{BASE}/{slug}/" + (f"?{q}" if q else ""), status_code=301)

        def show(request: Request):
            src = Path(s.mixlight_web_dir) / EDITOR_PAGES[slug]
            if not src.is_file():
                raise HTTPException(404)
            html = i18n.translate_html(src.read_text(encoding="utf-8"),
                                       i18n.load_pairs(src.parent / "i18n" / f"{src.stem}.en.json"))
            html = html.replace("{{BRAND}}", escape(s.brand_name))
            bar = top_bar(here(request), s.brand_name, wide=True)       # las páginas del PC no la llevan
            html = re.sub(r"<body[^>]*>", lambda m: m.group(0) + "\n" + bar, html, count=1)
            private = any(request.query_params.get(k) for k in ("s", "session", "enlace"))   # de alguien: con su noindex
            if not private:
                title, desc = EDITOR_HEAD[slug][i18n.current()]
                html = html.replace('<meta name="robots" content="noindex">\n', "", 1)
                html = re.sub(r"<title>.*?</title>", lambda _m: f"<title>{escape(title)}</title>\n"
                              f'<meta name="description" content="{escape(desc)}">', html, count=1, flags=re.S)
                html = html.replace('<h1 class="kicker" data-t>Vista previa</h1>',
                                    f'<h1 class="ml-h1">{escape(tx("Luces LED en una sesión de DJ, en 3D"))}</h1>', 1)
                html = seo.tag(html, s, f"{BASE}/{slug}/")
            if slug == "escenario" and request.query_params.get("s"):      # escenario compartido: vista previa en redes
                with Session_() as db:
                    html = html.replace("</head>", mixlight_stages.og_tags(s, db, request.query_params["s"]) + "</head>", 1)
            with Session_() as db:                       # un administrador ve también los escenarios fuera de temporada
                user = auth(request, db, required=False)
                if user is not None and user.is_admin:
                    html = html.replace("</head>", '<meta name="mixlight-stages" content="all">\n</head>', 1)
            resp = _send(html)
            resp.headers["Cache-Control"] = "no-store"
            return resp
        app.add_api_route(f"{BASE}/{slug}", redirect, methods=["GET"], name=f"ml_{slug}_redirect")
        app.add_api_route(f"{BASE}/{slug}/", show, methods=["GET"], response_class=HTMLResponse, name=f"ml_{slug}")

    for slug in EDITOR_PAGES:
        editor(slug)

    def to_stage():
        return RedirectResponse(f"{i18n.prefix()}{BASE}/escenario/", status_code=302)

    for slug in LOCAL_PAGES:
        app.add_api_route(f"{BASE}/{slug}", to_stage, methods=["GET"], name=f"ml_{slug}_redirect")
        app.add_api_route(f"{BASE}/{slug}/", to_stage, methods=["GET"], name=f"ml_{slug}")

    # -------------------------------------------------------- API
    def api_json(data, status: int = 200) -> JSONResponse:
        return JSONResponse(data, status_code=status,
                            headers={"Cache-Control": "no-store", "X-Robots-Tag": "noindex, nofollow"})

    @app.get(BASE + "/api/info")
    def ml_info(request: Request):
        with Session_() as db:
            user = auth(request, db, required=False)
        return api_json({"mode": "cloud", "logged_in": user is not None, "can_send": False,
                         "lang": i18n.current(),
                         "pages": [slug for slug in EDITOR_PAGES if page_exists(slug)],
                         "download": bool(s.mixlight_download_url)})

    @app.get(BASE + "/api/catalog")
    def ml_catalog():
        return JSONResponse(catalog(), headers={"Cache-Control": "public, max-age=600"})

    # Editor de efectos y vista previa en la nube: solo la sesión de la demo (lo completa la fase de
    # editor; de momento no hay temas que servir).
    @app.get(BASE + "/api/tracks")
    def ml_tracks():
        return api_json([])

    @app.get(BASE + "/api/show/{track_id}")
    def ml_show(track_id: str):
        raise ServiceError(404, "No existe")

    @app.get(BASE + "/api/analysis/{track_id}")
    def ml_analysis(track_id: str):
        raise ServiceError(404, "No existe")

    # Vista previa: en la nube, las sesiones de la demo (las mismas de /demo/), con su bloque «lights»
    # (lo que se disparó en cada tema), para reproducirla con luces en el escenario 3D.
    def _demos(db) -> dict:
        """Las demos con registro del mezclador; la primera se llama «demo» y las demás «demo-<id>»."""
        from . import service
        found = [x for x in service.demo_sessions(db) if "mixer" in (x.files or {})]
        return {("demo" if not i else f"demo-{x.id}"): x for i, x in enumerate(found)}

    # Detrás, las de quien está conectado: las grabadas con Mixlight y subidas a su cuenta, y las
    # grabaciones de la prueba «Con tu sesión» (mixlight_demo.py). Solo las ve su dueño.
    @app.get(BASE + "/api/sessions")
    def ml_sessions(request: Request):
        from . import service
        with Session_() as db:
            user = auth(request, db, required=False)
            mine = [{"id": x.id, "title": service._session_name(x) or x.source or tx("Mi sesión"), "started_at": x.started_at,
                     "duration_s": x.duration_s, "has_audio": "audio" in (x.files or {})}
                    for x in (service.lights_sessions(db, user) if user is not None else [])]
            mine += mixlight_demo.preview_list(s, db, user)
            demos = _demos(db)
            listed = []
            for sid, cs in demos.items():
                title = tx("Sesión de ejemplo")
                if len(demos) > 1:                  # con varias hay que distinguirlas
                    title += f" · {service._session_name(cs) or cs.source or len(listed) + 1}"
                listed.append({"id": sid, "title": title, "example": True,
                               "started_at": json.loads(cs.data or "{}").get("started_at"),
                               "duration_s": cs.duration_s, "has_audio": "audio" in (cs.files or {})})
            return api_json(listed + mine)

    @app.get(BASE + "/api/session/{sid}")
    def ml_session(request: Request, sid: str):
        from . import service
        if sid.startswith(mixlight_demo.PREFIX):
            with Session_() as db:
                user = auth(request, db, required=False)
                return api_json(mixlight_demo.preview_session(s, db, app.state.storage, user, sid))
        if not sid.startswith("demo"):
            with Session_() as db:
                user = auth(request, db, required=False)
                cs = db.get(CloudSession, sid) if user is not None else None
                if cs is None or cs.user_id != user.id or cs.status != "ready" or not cs.has_lights:
                    raise ServiceError(404, "No existe")
                mix = json.loads(app.state.storage.read(cs.files["mixer"]["key"]))
                mix.pop("waves", None)              # las ondas de los platos no se usan aquí
                return api_json({"session": service.session_json_for_review(cs), "mix": mix, "mine": True,
                                 "audio_url": f"/r/audio/{cs.id}" if "audio" in cs.files else None})
        with Session_() as db:
            cs = _demos(db).get(sid)
            if cs is None:
                raise ServiceError(404, "Todavía no hay sesión de demostración")
            store = app.state.storage
            mix = json.loads(store.read(cs.files["mixer"]["key"]).decode("utf-8"))
            shown = json.loads(service.hide_paths(json.dumps({"session": service.session_json_for_review(cs), "mix": mix})))
            return api_json({**shown, "audio_url": f"/demo/audio/{cs.id}" if "audio" in (cs.files or {}) else None})

    @app.get(BASE + "/api/session/{sid}/clip")
    def ml_clip(request: Request, sid: str, start: float = 0, length: float = 15):
        """Audio del tramo elegido (WAV) para hacer el vídeo en el navegador. Solo sesiones de quien lo pide
        y la de ejemplo; quien abre una sesión compartida solo la escucha."""
        from .db import LightDemo
        if not limiter.allow("clip", client_ip(request), 20, 60):
            raise ServiceError(429, "Demasiados intentos. Espera un poco.")
        with Session_() as db:
            user = auth(request, db, required=False)
            if sid.startswith(mixlight_demo.PREFIX):
                mixlight_demo.preview_session(s, db, app.state.storage, user, sid)       # comprueba que es suya
                key = db.get(LightDemo, sid[len(mixlight_demo.PREFIX):]).key
            else:
                example = sid.startswith("demo")
                cs = _demos(db).get(sid) if example else db.get(CloudSession, sid) if user is not None else None
                if cs is None or (not example and cs.user_id != user.id) or cs.status != "ready" \
                        or "audio" not in (cs.files or {}):
                    raise ServiceError(404, "No existe")
                key = cs.files["audio"]["key"]
        try:
            data = clip.wav_clip(app.state.storage, key, start, length)
        except ValueError as exc:
            raise ServiceError(422, "No se pudo leer el audio de ese tramo") from exc
        return Response(data, media_type="audio/wav", headers={"Cache-Control": "no-store"})

    # Todos empiezan en el escenario de ejemplo; los guardados están en api/stages (mixlight_stages.py).
    @app.get(BASE + "/api/layout")
    def ml_get_layout():
        return api_json({"layout": catalog()["default_layout"], "saved": False})
