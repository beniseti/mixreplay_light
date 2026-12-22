"""De dónde viene cada visita: enlaces con UTM, descargas y cuentas por origen (panel → Métricas).

Todas las páginas aceptan ``?utm_source=…&utm_campaign=…&utm_content=…``. Se guardan en dos cookies
propias de 30 días, sin datos personales y sin analítica de terceros:

- ``rkbx_src``: el **primer** enlace que trajo a la persona. Se apunta en la cuenta al crearla.
- ``rkbx_last``: el **último**. Se apunta en cada clic de «Descargar».

El origen es ``fuente:campaña:contenido`` (``mixlight_ig:lanzamiento:reel1``); los dos últimos pueden
faltar, y las cookies de antes (solo la fuente) siguen valiendo.

Enlaces cortos de Mixlight para teclear o poner en la biografía: ``/mixlight/ig`` y
``/mixlight/ig/<contenido>`` (:data:`SHORT_LINKS`).
"""

from __future__ import annotations

import re
from typing import NamedTuple

from fastapi import Request

FIRST, LAST = "rkbx_src", "rkbx_last"
MAX_AGE_S = 30 * 86400
_VALUE = re.compile(r"^[a-z0-9][a-z0-9_.-]{0,39}$")

# /mixlight/<código>[/<contenido>] → utm_source. La campaña es la misma para todos.
SHORT_LINKS = {"ig": "mixlight_ig", "tt": "mixlight_tiktok", "yt": "mixlight_youtube", "fb": "mixlight_facebook"}
SHORT_CAMPAIGN = "lanzamiento"

# Vistas previas de enlaces y rastreadores: no son descargas
_BOTS = ("bot", "crawl", "spider", "slurp", "preview", "externalhit", "whatsapp")


class Origin(NamedTuple):
    source: str | None = None
    campaign: str | None = None
    content: str | None = None

    def encode(self) -> str:
        return ":".join((self.source or "", self.campaign or "", self.content or "")).rstrip(":")


def clean(value: str | None) -> str | None:
    v = (value or "").strip().lower()
    return v if _VALUE.match(v) else None


def from_query(request: Request) -> Origin:
    q = request.query_params
    src = clean(q.get("utm_source"))
    return Origin(src, clean(q.get("utm_campaign")), clean(q.get("utm_content"))) if src else Origin()


def _from_cookie(request: Request, name: str) -> Origin:
    parts = [clean(p) for p in (request.cookies.get(name) or "").split(":")[:3]]
    return Origin(*parts) if parts[0] else Origin()


def first(request: Request) -> Origin:
    """El primer enlace que la trajo (para la cuenta)."""
    o = _from_cookie(request, FIRST)
    return o if o.source else from_query(request)


def last(request: Request) -> Origin:
    """El último enlace que la trajo (para la descarga)."""
    for o in (from_query(request), _from_cookie(request, LAST), _from_cookie(request, FIRST)):
        if o.source:
            return o
    return Origin()


def remember(request: Request, resp) -> None:
    """Si la dirección lleva UTM, lo guarda en las cookies de la respuesta."""
    o = from_query(request)
    if not o.source:
        return
    opts = dict(max_age=MAX_AGE_S, httponly=True, samesite="lax", secure=request.url.scheme == "https", path="/")
    if not _from_cookie(request, FIRST).source:
        resp.set_cookie(FIRST, o.encode(), **opts)
    resp.set_cookie(LAST, o.encode(), **opts)


def is_bot(request: Request) -> bool:
    ua = request.headers.get("user-agent", "").lower()
    return bool(request.scope.get("rkbx_head")) or any(w in ua for w in _BOTS)


def count_download(db, request: Request, product: str, user=None) -> None:
    """Apunta el clic en «Descargar» con su origen. Sin enlace que recordar (vio Mixlight en el móvil y
    descarga en el PC), el origen con el que creó la cuenta, si ha entrado."""
    from .db import DownloadClick
    if is_bot(request):
        return
    o = last(request)
    if not o.source and user is not None:
        o = Origin(user.signup_source, user.signup_campaign, user.signup_content)
    db.add(DownloadClick(product=product, source=o.source, campaign=o.campaign, content=o.content))
    db.commit()
