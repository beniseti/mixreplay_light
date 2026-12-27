"""Guías públicas (``/guias/…`` y ``/mixlight/guias/…``): responden a lo que se busca alrededor de cada
producto (practicar mezclas, rueda Camelot, grabar un set, luces LED para DJ).

Una guía nueva: su dirección en cada idioma (:data:`.i18n.GUIDES`), una entrada en :data:`GUIDES` y su texto en
``web/guides/<clave>.es.html`` y ``<clave>.en.html`` (solo el contenido; los enlaces internos se escriben en
español y se traducen solos). El mapa del sitio y los índices la recogen sin tocar nada más. Al cambiar un
texto, cambiar también ``updated``.

Vídeos e imágenes de las guías: ``web/guides/media/`` → ``/static/guides/<archivo>?v=N`` (subir ``v`` al cambiar
uno: se guardan un mes en el navegador). ``<figure class="anim">`` + ``guide-steps.js`` = animación por pasos.
"""

from __future__ import annotations

from dataclasses import dataclass
from html import escape
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from . import i18n, seo
from .service import ServiceError

WEB = Path(__file__).with_name("web")
FOLDER = WEB / "guides"
MEDIA_TYPES = {".mp4": "video/mp4", ".jpg": "image/jpeg"}


@dataclass(frozen=True)
class Guide:
    key: str
    path: str                                   # dirección en español (la inglesa, en i18n.GUIDES)
    updated: str
    text: dict[str, tuple[str, str, str]]       # idioma → (título del buscador, H1, descripción)


GUIDES = (
    Guide("practice", "/guias/practicar-mezclas-dj/", "2026-12-23", {
        "es": ("Cómo practicar mezclas de DJ en casa y revisarlas",
               "Practicar mezclas de DJ en casa: qué grabar y qué revisar",
               "Un método para practicar transiciones de DJ: sesiones cortas, grabarlas siempre y qué escuchar después en "
               "cada mezcla, bass swap y fader cut."),
        "en": ("How to practise DJ mixing at home and review your mixes",
               "DJ mixing practice at home: what to record and what to review",
               "A way to practise DJ transitions: short sessions, recorded every time, and what to listen for afterwards in "
               "each blend, bass swap and fader cut.")}),
    Guide("camelot", "/guias/rueda-camelot/", "2026-12-23", {
        "es": ("Rueda Camelot: tabla de tonalidades compatibles para DJ",
               "Rueda Camelot: qué tonalidades se pueden mezclar",
               "Tabla con los 24 códigos de la rueda Camelot, su tonalidad (8A = La menor) y con cuáles se mezcla cada uno. "
               "Más las subidas de energía de +2 y +7."),
        "en": ("Camelot wheel chart: compatible keys for DJs",
               "Camelot wheel: which keys mix together",
               "All 24 Camelot codes with their musical key (8A = A minor) and the codes each one mixes with, plus the +2 and "
               "+7 energy boosts.")}),
    Guide("record", "/guias/grabar-sesion-dj/", "2026-12-23", {
        "es": ("Cómo grabar una sesión de DJ en Rekordbox, Serato o Mixxx",
               "Cómo grabar una sesión de DJ en el ordenador",
               "Qué necesitas para grabar un set en Rekordbox, Serato DJ y Mixxx, qué límites tiene cada uno, el nivel de "
               "grabación y cómo sacar el tracklist."),
        "en": ("How to record a DJ set in Rekordbox, Serato or Mixxx",
               "How to record a DJ set on your computer",
               "What you need to record a set in Rekordbox, Serato DJ and Mixxx, the limits of each one, recording levels and "
               "how to get the tracklist.")}),
    Guide("sync", "/mixlight/guias/luces-led-rekordbox-serato/", "2026-12-23", {
        "es": ("Luces LED sincronizadas con Rekordbox, Serato o Mixxx",
               "Cómo sincronizar luces LED con Rekordbox, Serato o Mixxx",
               "Comparativa para DJs: modo Lighting de Rekordbox, SoundSwitch, WLED con LedFx y Mixlight. Qué luces mueve cada "
               "uno, qué necesita y si sabe cuándo llega el drop."),
        "en": ("Sync LED lights with Rekordbox, Serato or Mixxx: options",
               "How to sync LED lights with Rekordbox, Serato or Mixxx",
               "Rekordbox Lighting mode, SoundSwitch, WLED with LedFx and Mixlight compared: which lights each one drives, "
               "what it needs and whether it knows the drop is coming.")}),
    Guide("room", "/mixlight/guias/luces-habitacion-dj/", "2026-12-23", {
        "es": ("Luces LED para habitación de DJ: metros, potencia y sitio",
               "Luces LED para la habitación o la cabina de un DJ",
               "Dónde poner las tiras LED en un cuarto de DJ, qué tipo comprar, cuántos vatios necesita la fuente y un montaje "
               "de ejemplo con medidas."),
        "en": ("DJ room LED lights: placement, length and power",
               "LED lights for a DJ bedroom or booth",
               "Where to put LED strips in a DJ room, which type to buy, how many watts the power supply needs, and an "
               "example set-up with measurements.")}),
    Guide("check", "/mixlight/guias/comprobar-mi-equipo/", "2026-12-27", {
        "es": ("Comprueba que Mixlight funciona con tu equipo",
               "Comprueba que Mixlight funciona con tu equipo",
               "Antes de comprar las luces: cómo ver en dos minutos que tu versión de Rekordbox, Serato DJ o Mixxx es compatible "
               "y que la app ve tus temas y tus faders."),
        "en": ("Check that Mixlight works with your gear",
               "Check that Mixlight works with your gear",
               "Before you buy the lights: how to see in two minutes that your version of Rekordbox, Serato DJ or Mixxx is "
               "supported and that the app sees your tracks and faders.")}),
    Guide("build", "/mixlight/guias/montar-barras-led/", "2026-12-27", {
        "es": ("Cómo montar y colgar las barras LED, paso a paso · Mixlight",
               "Cómo se montan y se cuelgan las barras LED",
               "Guía de montaje con animaciones: unir los módulos de 15 cm, ponerlos de pie, colgarlos de un cable, inclinarlos, "
               "atarlos a un tubo y cerrar círculos."),
        "en": ("How to build and hang the LED bars, step by step · Mixlight",
               "How to build and hang the LED bars",
               "Animated assembly guide: join the 15 cm modules, stand them up, hang them from a cable, tilt them, tie them to a "
               "tube and close circles.")}),
)
BY_PATH = {g.path: g for g in GUIDES}

# Índices de guías: dirección → idioma → (título, H1, descripción)
INDEXES = {
    "/guias/": {
        "es": ("Guías para DJs: practicar, grabar y mezclar en clave · {brand}", "Guías para practicar y grabar",
               "Guías para DJs que practican en casa: cómo revisar tus mezclas, qué tonalidades se mezclan y cómo grabar una "
               "sesión en cada programa."),
        "en": ("DJ guides: practice, recording and mixing in key · {brand}", "Practice and recording guides",
               "Guides for DJs who practise at home: how to review your mixes, which keys go together and how to record a set in "
               "each program.")},
    "/mixlight/guias/": {
        "es": ("Guías de luces LED para DJ · Mixlight", "Guías de luces para DJs",
               "Guías para poner luces LED en una cabina o un cuarto de DJ: opciones para sincronizarlas con tu programa, "
               "metros, potencia y colocación."),
        "en": ("LED lighting guides for DJs · Mixlight", "Lighting guides for DJs",
               "Guides to LED lights for a DJ booth or bedroom: ways to sync them with your software, strip length, power and "
               "placement.")},
}

TEXTS = {"Inicio": "Home", "Guías": "Guides", "Más guías": "More guides", "Actualizada el {date}": "Updated {date}",
         "Privacidad": "Privacy", "Términos": "Terms", "Soporte": "Support",
         "Los nombres de los programas son marcas de sus dueños. {brand} no está afiliado a ninguno.":
             "Program names are trademarks of their owners. {brand} is not affiliated with any of them.",
         "Graba y revisa tus mezclas": "Record and review your mixes",
         "MixReplay es una app gratis para Windows que graba tu sesión y marca cada transición, fader cut y bass swap.":
             "MixReplay is a free Windows app that records your set and marks every transition, fader cut and bass swap.",
         "Ver MixReplay": "See MixReplay",
         "Mira tu sesión con luces": "See your set with lights",
         "Sube una grabación y mírala con sus luces en un escenario 3D. Gratis, con cuenta.":
             "Upload a recording and watch it with its lights on a 3D stage. Free, with an account.",
         "Descargar el comprobador para Windows": "Download the checker for Windows",
         "Comprobador para Windows · Próximamente": "Checker for Windows · Coming soon",
         "Probar con tu sesión": "Try it with your set", "Ver las luces en 3D": "See the lights in 3D"}
MONTHS = {"es": "enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre".split(),
          "en": "January February March April May June July August September October November December".split()}


def tx(text: str, **params) -> str:
    out = TEXTS[text] if i18n.is_en() else text
    return out.format(**params) if params else out


def paths() -> list[str]:
    """Todas las direcciones (en español) para el mapa del sitio."""
    return [*INDEXES, *BY_PATH]


def updated(path: str) -> str | None:
    if path in BY_PATH:
        return BY_PATH[path].updated
    return max(g.updated for g in GUIDES if index_of(g.path) == path) if path in INDEXES else None


def index_of(path: str) -> str:
    return "/mixlight/guias/" if seo.is_mixlight(path) else "/guias/"


def long_date(iso: str) -> str:
    y, m, d = (int(x) for x in iso.split("-"))
    month = MONTHS[i18n.current()][m - 1]
    return f"{d} {month} {y}" if i18n.is_en() else f"{d} de {month} de {y}"


def cards(index: str, skip: str = "") -> str:
    out = ""
    for g in GUIDES:
        if index_of(g.path) == index and g.path != skip:
            _, h1, desc = g.text[i18n.current()]
            out += f'<a class="gcard" href="{i18n.url(g.path)}"><b>{escape(h1)}</b><span>{escape(desc)}</span></a>'
    return f'<div class="gcards">{out}</div>'


def body_of(guide: Guide) -> str:
    html = (FOLDER / f"{guide.key}.{i18n.current()}.html").read_text(encoding="utf-8")
    return i18n.translate_html(html, ())        # solo pasa los enlaces internos al inglés


def check_button(s) -> str:
    """Botón de descarga del comprobador (``{{CHECK_TOOL}}`` en la guía «Comprobar mi equipo»)."""
    if s.check_tool:
        return f'<a class="btn btn-primary" href="/mixlight/comprobador">{tx("Descargar el comprobador para Windows")}</a>'
    return f'<span class="btn btn-off" aria-disabled="true">{tx("Comprobador para Windows · Próximamente")}</span>'


def register(app: FastAPI, page) -> None:
    """``page(nombre, request)`` es el de :mod:`.app` (cabecera, idioma e icono)."""
    s = app.state.settings

    def render(request: Request, path: str) -> HTMLResponse:
        lang, index, guide = i18n.current(), index_of(path), BY_PATH.get(path)
        ml = seo.is_mixlight(path)
        title, h1, desc = guide.text[lang] if guide else INDEXES[path][lang]
        title = title.format(brand=s.brand_name)
        home = ("Mixlight", "/mixlight/") if ml else (s.brand_name, "/")
        trail = [home, (tx("Guías"), index)] + ([(h1, path)] if guide else [])
        graph = [seo.breadcrumbs(s, trail)]
        if guide:
            base = s.base_url.rstrip("/")
            org = {"@type": "Organization", "name": s.brand_name, "url": f"{base}/"}
            graph.append({"@type": "Article", "headline": h1, "description": desc, "inLanguage": lang,
                          "datePublished": guide.updated, "dateModified": guide.updated, "author": org, "publisher": org,
                          "mainEntityOfPage": seo.absolute(s.base_url, path),
                          "image": f"{base}/static/{seo.image_name(path, lang)}"})
        crumbs = " / ".join(f'<a href="{i18n.url(p) + ("?web=1" if p == "/" else "")}">{escape(n)}</a>'
                            for n, p in trail[: 2 if guide else 1])
        rest = cards(index, path) if guide else ""
        values = {
            "TITLE": escape(title), "DESC": escape(desc), "H1": escape(h1), "CRUMBS": crumbs,
            "DATE": tx("Actualizada el {date}", date=long_date(guide.updated)) if guide else "",
            "BODY": body_of(guide).replace("{{CHECK_TOOL}}", check_button(s)) if guide else cards(index),
            "MORE": f"<h2>{tx('Más guías')}</h2>{rest}" if rest else "",
            "GUIDES": tx("Guías"), "GUIDES_URL": i18n.url(index), "HOME": tx("Inicio"),
            "PRIVACY": tx("Privacidad"), "TERMS": tx("Términos"), "SUPPORT": tx("Soporte"),
            "MARKS": tx("Los nombres de los programas son marcas de sus dueños. {brand} no está afiliado a ninguno.",
                        brand="Mixlight" if ml else s.brand_name),
            "CTA_TITLE": tx("Mira tu sesión con luces" if ml else "Graba y revisa tus mezclas"),
            "CTA_TEXT": tx("Sube una grabación y mírala con sus luces en un escenario 3D. Gratis, con cuenta." if ml else
                           "MixReplay es una app gratis para Windows que graba tu sesión y marca cada transición, "
                           "fader cut y bass swap."),
            "CTA": tx("Probar con tu sesión" if ml else "Ver MixReplay"), "CTA2": tx("Ver las luces en 3D"),
        }
        return page("mixlight_guide.html" if ml else "guide.html", request, values=values, index=True,
                    kind="article" if guide else "website",
                    extra=seo.json_ld({"@context": "https://schema.org", "@graph": graph}))

    def add(path: str) -> None:
        def show(request: Request):
            return render(request, path)

        def slash(request: Request):
            return RedirectResponse(i18n.url(path), status_code=301)
        app.add_api_route(path, show, methods=["GET"], response_class=HTMLResponse, name=f"guide {path}")
        app.add_api_route(path.rstrip("/"), slash, methods=["GET"], name=f"guide {path} (sin barra)")

    for p in paths():
        add(p)

    @app.get("/static/guides/{name}")
    def media(request: Request, name: str):
        from .app import ranged_file                # Safari solo reproduce vídeo que se sirva por rangos
        files = {f.name: f for f in (FOLDER / "media").glob("*") if f.suffix in MEDIA_TYPES}
        if name not in files:
            raise ServiceError(404, "No existe")
        r = ranged_file(request, files[name], MEDIA_TYPES[files[name].suffix], None)
        r.headers["Cache-Control"] = "public, max-age=2592000"
        return r
