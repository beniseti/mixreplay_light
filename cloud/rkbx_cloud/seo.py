"""Lo que leen los buscadores y las redes: dirección canónica, idiomas, tarjeta para compartir, datos
estructurados, ``/sitemap.xml`` y ``/robots.txt``.

- :func:`tag` completa la ``<head>`` de una página pública a partir de su ``<title>`` y su descripción (ya
  traducidos): así cada texto se escribe en un solo sitio, el HTML de la página.
- Una página pública nueva tiene que estar en :data:`PAGES` (o ser una guía, :mod:`.guides`): de ahí sale el
  mapa del sitio, y un test comprueba que todas responden, tienen título, descripción y H1 y no llevan
  ``noindex``.
- Fuera de los buscadores (decisiones del usuario): textos legales, ``/demo/``, lo privado (``/r/``, ``/s/``,
  ``/cuenta``, ``/admin``) y los escenarios compartidos.
"""

from __future__ import annotations

import json
import re
from html import escape, unescape

from . import i18n
from .settings import Settings

# Páginas públicas (en español; la inglesa sale de i18n.url). Las guías se añaden solas.
PAGES = ("/", "/academias", "/mixlight/", "/mixlight/vista-previa/", "/mixlight/escenario/", "/mixlight/prueba/",
         "/mixlight/tienda/", "/mixlight/perfiles/", "/mixlight/clubs/", "/mixlight/diy/")

_TITLE = re.compile(r"<title>(.*?)</title>", re.S)
_DESC = re.compile(r'<meta name="description" content="([^"]*)">')


def is_mixlight(es_path: str) -> bool:
    return es_path.startswith("/mixlight/")


def absolute(base_url: str, es_path: str, lang: str | None = None) -> str:
    return base_url.rstrip("/") + i18n.url(es_path, lang)


def image_name(es_path: str, lang: str) -> str:
    """Tarjeta de 1200 × 630 para compartir (``cloud/tools/make_social_cards.py``)."""
    return f"social-{'mixlight' if is_mixlight(es_path) else 'mixreplay'}.{lang}.jpg"


def json_ld(data: dict | list) -> str:
    text = json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")     # nunca cierra el <script>
    return f'<script type="application/ld+json">{text}</script>\n'


def tag(html: str, s: Settings, es_path: str, kind: str = "website", extra: str = "") -> str:
    """``html`` con canónica, ``hreflang``, Open Graph y Twitter en la ``<head>``.

    ``es_path`` va sin ``?…``: con ``?web=1``, ``?utm_source=…`` o ``?stage=…`` la canónica es la misma página.
    """
    lang = i18n.current()
    title = unescape(m.group(1)).strip() if (m := _TITLE.search(html)) else s.brand_name
    desc = unescape(m.group(1)).strip() if (m := _DESC.search(html)) else ""
    title, desc = (x.replace("{{BRAND}}", s.brand_name) for x in (title, desc))
    here = absolute(s.base_url, es_path, lang)
    props = [("og:type", kind), ("og:site_name", "Mixlight" if is_mixlight(es_path) else s.brand_name),
             ("og:title", title), ("og:description", desc), ("og:url", here),
             ("og:locale", "en_GB" if lang == "en" else "es_ES"),
             ("og:image", f"{s.base_url.rstrip('/')}/static/{image_name(es_path, lang)}"),
             ("og:image:width", "1200"), ("og:image:height", "630")]
    head = f'<link rel="canonical" href="{escape(here)}">\n' + i18n.hreflang_links(s.base_url, es_path)
    head += "".join(f'<meta property="{k}" content="{escape(v)}">\n' for k, v in props if v)
    head += '<meta name="twitter:card" content="summary_large_image">\n'
    return html.replace("</head>", head + extra + "</head>", 1)


def breadcrumbs(s: Settings, items: list[tuple[str, str]]) -> dict:
    """Ruta de una página: ``[(nombre, dirección en español), …]``."""
    return {"@type": "BreadcrumbList", "itemListElement": [
        {"@type": "ListItem", "position": i, "name": name, "item": absolute(s.base_url, p)}
        for i, (name, p) in enumerate(items, 1)]}


def _org(s: Settings) -> dict:
    base = s.base_url.rstrip("/")
    return {"@type": "Organization", "@id": f"{base}/#org", "name": s.brand_name, "url": f"{base}/",
            "logo": f"{base}/static/icon.png", "email": s.support_email}


def landing_data(s: Settings, plans: list[dict]) -> str:
    """Datos estructurados de la portada de MixReplay (los precios, los de los planes)."""
    en, base = i18n.is_en(), s.base_url.rstrip("/")
    offers = [{"@type": "Offer", "name": p["label"], "price": f"{p['price_eur']:.2f}", "priceCurrency": "EUR"}
              for p in plans if p.get("available")]
    app = {"@type": "SoftwareApplication", "name": s.brand_name, "url": absolute(s.base_url, "/"),
           "applicationCategory": "MultimediaApplication", "operatingSystem": "Windows 10, Windows 11",
           "inLanguage": ["es", "en"], "publisher": {"@id": f"{base}/#org"}, "offers": offers,
           "description": "Upload your DJ sets and listen to them with their analysis: every transition, fader cut and bass swap as it plays."
           if en else "Sube tus sesiones de DJ y escúchalas con su análisis: cada transición, fader cut y bass swap mientras suena."}
    site = {"@type": "WebSite", "@id": f"{base}/#site", "name": s.brand_name, "url": f"{base}/",
            "publisher": {"@id": f"{base}/#org"}, "inLanguage": ["es", "en"]}
    return json_ld({"@context": "https://schema.org", "@graph": [_org(s), site, app]})


def mixlight_data(s: Settings) -> str:
    """Datos estructurados de la portada de Mixlight. Sin oferta mientras no haya descarga."""
    en, base = i18n.is_en(), s.base_url.rstrip("/")
    app = {"@type": "SoftwareApplication", "name": "Mixlight", "url": absolute(s.base_url, "/mixlight/"),
           "applicationCategory": "MultimediaApplication", "operatingSystem": "Windows 10, Windows 11",
           "inLanguage": ["es", "en"], "publisher": {"@id": f"{base}/#org"},
           "description": "Changes LED strips in time with the track a DJ is playing, using the track's analysis."
           if en else "Cambia tiras LED al ritmo del tema que pincha el DJ, a partir del análisis del tema."}
    if s.mixlight_download_url:
        app["offers"] = {"@type": "Offer", "price": "0", "priceCurrency": "EUR"}
    return json_ld({"@context": "https://schema.org", "@graph": [_org(s), app]})


def all_pages() -> list[str]:
    from . import guides
    return [*PAGES, *guides.paths()]


def sitemap(s: Settings) -> str:
    """Mapa del sitio: cada página en los dos idiomas, con sus equivalentes."""
    from . import guides
    out = ['<?xml version="1.0" encoding="UTF-8"?>',
           '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:xhtml="http://www.w3.org/1999/xhtml">']
    for path in all_pages():
        alts = "".join(f'<xhtml:link rel="alternate" hreflang="{code}" href="{escape(href)}"/>'
                       for code, href in i18n.alternates(s.base_url, path))
        date = guides.updated(path)
        mod = f"<lastmod>{date}</lastmod>" if date else ""
        for lang in i18n.LANGS:
            out.append(f"<url><loc>{escape(absolute(s.base_url, path, lang))}</loc>{mod}{alts}</url>")
    return "\n".join([*out, "</urlset>"]) + "\n"


def robots(s: Settings) -> str:
    """Lo privado, fuera. ``/api/`` no se bloquea: los buscadores la necesitan para pintar planes y efectos.
    ``/s/`` tampoco: las redes leen ahí el título y la imagen del enlace, y su cabecera ya dice ``noindex``."""
    private = ("/r/", "/sesiones", "/cuenta", "/academia/", "/admin", "/lang/", "/en/r/", "/en/sessions", "/en/account", "/en/academy", "/en/admin")
    return ("User-agent: *\n" + "".join(f"Disallow: {p}\n" for p in private)
            + f"\nSitemap: {s.base_url.rstrip('/')}/sitemap.xml\n")
