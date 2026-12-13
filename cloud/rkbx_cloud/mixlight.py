"""Web de Mixlight (complemento de luces) en ``/mixlight`` (inglés: ``/en/mixlight``). CLAUDE.md §19.

Diseño propio (estilo A: escenario cálido, ámbar y negro), distinto de MixReplay, con la misma
cuenta (cookie de MixReplay). Rutas:

- ``/mixlight/``: landing; capacidades pintadas desde ``api/catalog`` (catálogo automático,
  ``web/mixlight_catalog.json``, generado con ``cloud/tools/make_mixlight_catalog.py``).
- ``/mixlight/diy/``: planos para montarlo (placa de puntos y PCB), generados desde ``docs/*.md``
  con ``cloud/tools/make_mixlight_diy.py`` (``web/mixlight_diy.json``). Solo se sirven los archivos
  que enlazan esos documentos (``/mixlight/diy/files/…``).
- ``/mixlight/static/…``: archivos compartidos con la página local del PC (``src/rkbx_lights/web``,
  ``MIXLIGHT_WEB_DIR``): solo extensiones permitidas y sin salir de la carpeta.
- ``/mixlight/escenario/``, ``tiras/``, ``efectos/``, ``vista-previa/``: editores
  (``<MIXLIGHT_WEB_DIR>/<nombre>.html``; 404 si aún no existe).
- API: ``GET api/info``, ``GET/PUT api/layout`` (montaje guardado en la cuenta), ``GET api/catalog``.
"""

from __future__ import annotations

import json
from functools import lru_cache
from html import escape
from pathlib import Path
from typing import Callable

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from starlette.exceptions import HTTPException

from . import i18n
from .db import MixlightStage, utcnow
from .service import ServiceError

WEB = Path(__file__).with_name("web")
CATALOG_FILE = WEB / "mixlight_catalog.json"
DIY_FILE = WEB / "mixlight_diy.json"
BASE = "/mixlight"

# Editores (los hace la web compartida con el PC): dirección → archivo en MIXLIGHT_WEB_DIR
EDITOR_PAGES = {"escenario": "escenario.html", "tiras": "tiras.html", "efectos": "efectos.html",
                "vista-previa": "vista-previa.html"}

STATIC_TYPES = {
    ".css": "text/css; charset=utf-8", ".js": "text/javascript; charset=utf-8",
    ".mjs": "text/javascript; charset=utf-8", ".json": "application/json",
    ".svg": "image/svg+xml", ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
    ".webp": "image/webp", ".gif": "image/gif", ".woff2": "font/woff2", ".woff": "font/woff",
    ".ttf": "font/ttf", ".txt": "text/plain; charset=utf-8", ".glb": "model/gltf-binary",
}
DIY_TYPES = {".png": "image/png", ".svg": "image/svg+xml", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
             ".webp": "image/webp", ".zip": "application/zip"}

MAX_LAYOUT_BYTES = 64 * 1024

# Textos que se generan aquí (el resto de las páginas se traduce con web/i18n/<página>.en.json)
TEXTS = {
    "Descargar Mixlight para Windows": "Download Mixlight for Windows",
    "Próximamente": "Coming soon",
    "Descargar {brand}": "Download {brand}",
    "Inicia sesión para guardar el montaje en tu cuenta": "Sign in to save the setup to your account",
    "Montaje no válido: {why}": "Invalid setup: {why}",
    "JSON no válido": "Invalid JSON",
    "El montaje es demasiado grande": "The setup is too large",
    "Sesión de ejemplo": "Example session",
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


# ------------------------------------------------------------ montaje
class LayoutError(ValueError):
    pass


def _num(v, lo: float, hi: float, what: str) -> None:
    if v is None:
        return
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not (lo <= float(v) <= hi):
        raise LayoutError(f"{what}: {v!r}")


def validate_layout(data, cat: dict | None = None) -> dict:
    """Comprueba la estructura y los límites del montaje (los del firmware, sacados del catálogo).
    No normaliza: se guarda tal cual (la app y el ESP32 lo normalizan con ``rkbx_lights.layout``)."""
    cat = cat or catalog()
    lim, pins = cat["limits"], set(cat["pins"]["safe"])
    shapes = {s["id"] for s in cat["shapes"]}
    if not isinstance(data, dict):
        raise LayoutError("no es un objeto")
    strips = data.get("strips")
    if not isinstance(strips, list) or not strips:
        raise LayoutError("faltan las tiras (strips)")
    if len(strips) > lim["strips"]:
        raise LayoutError(f"más de {lim['strips']} tiras")
    controllers = data.get("controllers")
    if controllers is not None:
        if not isinstance(controllers, list) or len(controllers) > lim["boards"]:
            raise LayoutError(f"placas (controllers): como mucho {lim['boards']}")
        for c in controllers:
            if not isinstance(c, dict):
                raise LayoutError("placa no válida")
            if not isinstance(c.get("name", ""), str) or len(c.get("name", "")) > 64:
                raise LayoutError("nombre de placa")
            addr = c.get("address")
            if addr is not None and not (isinstance(addr, str) or
                                         (isinstance(addr, list) and all(isinstance(a, str) for a in addr))):
                raise LayoutError("dirección de placa")
            if c.get("id") is not None and (not isinstance(c["id"], str) or len(c["id"]) > 32):
                raise LayoutError("identificador de placa")
            _num(c.get("x"), 0, 1, "x de placa")
            _num(c.get("y"), 0, 1, "y de placa")
    boards = len(controllers) if controllers else lim["boards"]
    zones, per_board = 0, {}
    for s in strips:
        if not isinstance(s, dict):
            raise LayoutError("tira no válida")
        leds, seg = s.get("leds", 14), s.get("segments", 3)
        if isinstance(leds, bool) or not isinstance(leds, int) or not 1 <= leds <= lim["pixels_per_strip"]:
            raise LayoutError(f"puntos de luz (leds): 1-{lim['pixels_per_strip']}")
        if isinstance(seg, bool) or not isinstance(seg, int) or not 1 <= seg <= min(lim["segments_per_strip"], leds):
            raise LayoutError(f"partes (segments): 1-{lim['segments_per_strip']}")
        if s.get("pin") is not None and s["pin"] not in pins:
            raise LayoutError(f"pin {s['pin']!r}")
        ctrl = s.get("controller", 0)
        if isinstance(ctrl, bool) or not isinstance(ctrl, int) or not 0 <= ctrl < boards:
            raise LayoutError(f"placa de la tira (controller): {ctrl!r}")
        if s.get("shape") is not None and s["shape"] not in shapes:
            raise LayoutError(f"forma {s['shape']!r}")
        if not isinstance(s.get("reverse", False), bool):
            raise LayoutError("reverse")
        _num(s.get("x"), 0, 1, "x")
        _num(s.get("y"), 0, 1, "y")
        _num(s.get("angle"), -3600, 3600, "angle")
        _num(s.get("length_cm"), 0, 100000, "length_cm")
        _num(s.get("bend"), -360, 360, "bend")
        _num(s.get("split"), 0, 1, "split")
        _num(s.get("ratio"), 0.01, 100, "ratio")
        per_board[ctrl] = per_board.get(ctrl, 0) + 1
        if per_board[ctrl] > lim["strips_per_board"]:
            raise LayoutError(f"más de {lim['strips_per_board']} tiras en una placa")
        zones += seg
    if zones > lim["zones"]:
        raise LayoutError(f"más de {lim['zones']} zonas")
    stage = data.get("stage")
    if stage is not None:
        if not isinstance(stage, dict):
            raise LayoutError("sala (stage)")
        _num(stage.get("width_m"), 0.5, 1000, "width_m")
        _num(stage.get("depth_m"), 0.5, 1000, "depth_m")
    objects = data.get("objects")
    if objects is not None:
        kinds = set(cat["object_kinds"])
        if not isinstance(objects, list) or len(objects) > lim["objects"]:
            raise LayoutError(f"objetos: como mucho {lim['objects']}")
        for o in objects:
            if not isinstance(o, dict) or o.get("kind") not in kinds:
                raise LayoutError("objeto no válido")
            _num(o.get("x"), 0, 1, "x")
            _num(o.get("y"), 0, 1, "y")
            _num(o.get("angle"), -3600, 3600, "angle")
            _num(o.get("width_m"), 0, 1000, "width_m")
            _num(o.get("depth_m"), 0, 1000, "depth_m")
    return data


# ------------------------------------------------------------ páginas
def lang_switch(here: str) -> str:
    """Selector ES · EN con el estilo de Mixlight (clases de la página, no los colores de MixReplay)."""
    cur = i18n.current()
    es_path = i18n.es_url(here) if here.startswith("/en") else here
    en_path = here if here.startswith("/en") else i18n.url(here, "en")
    from urllib.parse import quote
    items = []
    for code, target in (("es", es_path), ("en", en_path)):
        attr = ' aria-current="true"' if code == cur else ""
        items.append(f'<a href="/lang/{code}?next={quote(target, safe="/?=&")}" hreflang="{code}" lang="{code}"{attr}>'
                     f'{code.upper()}</a>')
    return '<nav class="ml-langs" aria-label="Idioma / Language">' + "".join(items) + "</nav>"


def _send(html: str, status: int = 200) -> HTMLResponse:
    resp = HTMLResponse(html, status_code=status)
    resp.headers["Content-Language"] = i18n.current()
    return resp


def register(app: FastAPI, auth: Callable) -> None:
    """Añade las rutas de Mixlight. ``auth(request, db, required)`` es el de :mod:`.app`."""
    s = app.state.settings
    Session_ = app.state.sessionmaker

    def here(request: Request) -> str:
        return i18n.prefix() + request.url.path

    def render(name: str, request: Request, values: dict[str, str], index: bool = True) -> HTMLResponse:
        src = WEB / name
        html = i18n.translate_html(src.read_text(encoding="utf-8"),
                                   i18n.load_pairs(WEB / "i18n" / f"{src.stem}.en.json"))
        html = html.replace("{{LANGS}}", lang_switch(here(request)))
        for k, v in values.items():
            html = html.replace("{{" + k + "}}", v)
        if index:
            html = html.replace("</head>", i18n.hreflang_links(s.base_url, i18n.es_url(here(request))) + "</head>", 1)
        return _send(html.replace("{{BRAND}}", escape(s.brand_name)))

    def download_values() -> dict[str, str]:
        if s.mixlight_download_url:
            ml = (f'<a class="btn btn-primary" href="{escape(s.mixlight_download_url)}">'
                  f'{tx("Descargar Mixlight para Windows")}</a>')
        else:
            ml = f'<span class="btn btn-off" aria-disabled="true">{tx("Próximamente")}</span>'
        mr_href = s.download_url or i18n.url("/")
        mr = f'<a href="{escape(mr_href)}">{escape(tx("Descargar {brand}", brand=s.brand_name))}</a>'
        return {"ML_DOWNLOAD": ml, "MR_DOWNLOAD": mr, "MR_HOME": i18n.url("/")}

    def page_exists(slug: str) -> bool:
        return (Path(s.mixlight_web_dir) / EDITOR_PAGES[slug]).is_file()

    # -------------------------------------------------------- landing y planos
    @app.get(BASE)
    def ml_redirect():
        return RedirectResponse(i18n.prefix() + BASE + "/", status_code=301)

    @app.get(BASE + "/", response_class=HTMLResponse)
    def ml_landing(request: Request):
        return render("mixlight.html", request, download_values())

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
        return Response(f.read_bytes(), media_type=ctype, headers={"Cache-Control": "public, max-age=3600"})

    # -------------------------------------------------------- editores (páginas compartidas con el PC)
    def editor(slug: str):
        def redirect():
            return RedirectResponse(f"{i18n.prefix()}{BASE}/{slug}/", status_code=301)

        def show(request: Request):
            src = Path(s.mixlight_web_dir) / EDITOR_PAGES[slug]
            if not src.is_file():
                raise HTTPException(404)
            html = i18n.translate_html(src.read_text(encoding="utf-8"),
                                       i18n.load_pairs(src.parent / "i18n" / f"{src.stem}.en.json"))
            html = html.replace("{{LANGS}}", lang_switch(here(request))).replace("{{BRAND}}", escape(s.brand_name))
            resp = _send(html)
            resp.headers["Cache-Control"] = "no-store"
            return resp
        app.add_api_route(f"{BASE}/{slug}", redirect, methods=["GET"], name=f"ml_{slug}_redirect")
        app.add_api_route(f"{BASE}/{slug}/", show, methods=["GET"], response_class=HTMLResponse, name=f"ml_{slug}")

    for slug in EDITOR_PAGES:
        editor(slug)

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

    # Vista previa: en la nube, la sesión de la demo (la misma de /demo/), con su bloque «lights»
    # (lo que se disparó en cada tema), para reproducirla con luces en el escenario 3D.
    def _demo(db):
        from . import service
        return service.demo_session(db)

    @app.get(BASE + "/api/sessions")
    def ml_sessions():
        with Session_() as db:
            cs = _demo(db)
            if cs is None or "mixer" not in (cs.files or {}):
                return api_json([])
            data = json.loads(cs.data or "{}")
            return api_json([{"id": "demo", "title": tx("Sesión de ejemplo"), "started_at": data.get("started_at"),
                              "duration_s": cs.duration_s, "has_audio": "audio" in (cs.files or {})}])

    @app.get(BASE + "/api/session/{sid}")
    def ml_session(sid: str):
        from . import service
        if sid != "demo":
            raise ServiceError(404, "No existe")
        with Session_() as db:
            cs = _demo(db)
            if cs is None or "mixer" not in (cs.files or {}):
                raise ServiceError(404, "Todavía no hay sesión de demostración")
            store = app.state.storage
            mix = json.loads(store.read(cs.files["mixer"]["key"]).decode("utf-8"))
            return api_json({"session": service.session_json_for_review(cs), "mix": mix,
                             "audio_url": f"/demo/audio/{cs.id}" if "audio" in (cs.files or {}) else None})

    @app.get(BASE + "/api/layout")
    def ml_get_layout(request: Request):
        with Session_() as db:
            user = auth(request, db, required=False)
            row = db.get(MixlightStage, user.id) if user is not None else None
            if row is not None:
                try:
                    return api_json({"layout": json.loads(row.layout), "saved": True,
                                     "updated_at": row.updated_at.isoformat() if row.updated_at else None})
                except ValueError:
                    pass
        return api_json({"layout": catalog()["default_layout"], "saved": False})

    @app.put(BASE + "/api/layout")
    async def ml_put_layout(request: Request):
        with Session_() as db:
            user = auth(request, db, required=False)
            if user is None:
                return api_json({"error": tx("Inicia sesión para guardar el montaje en tu cuenta")}, 401)
            raw = await request.body()
            if len(raw) > MAX_LAYOUT_BYTES:
                return api_json({"error": tx("El montaje es demasiado grande")}, 413)
            try:
                data = json.loads(raw.decode("utf-8"))
            except (UnicodeDecodeError, ValueError):
                return api_json({"error": tx("JSON no válido")}, 400)
            if isinstance(data, dict) and isinstance(data.get("layout"), dict):
                data = data["layout"]                 # admite {"layout": {...}} o el montaje directamente
            try:
                validate_layout(data)
            except LayoutError as exc:
                return api_json({"error": tx("Montaje no válido: {why}", why=str(exc))}, 400)
            text = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
            row = db.get(MixlightStage, user.id)
            if row is None:
                db.add(MixlightStage(user_id=user.id, layout=text, updated_at=utcnow()))
            else:
                row.layout, row.updated_at = text, utcnow()
            db.commit()
            return api_json({"ok": True, "layout": data})
