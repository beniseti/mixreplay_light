"""Textos y enlaces para compartir una sesión (sin Qt; pedido del usuario: publicar en
SoundCloud/Mixcloud y compartir en Instagram, Facebook y X).

SoundCloud y Mixcloud no dejan subir audio con un simple enlace: la app copia la descripción
(nombre + tracklist + enlace a la web) y abre su página de subida y la carpeta del audio.
Cuando la mezcla ya está publicada, su dirección se guarda en la sesión (`published_url`) y es
la que se comparte en las redes."""

from __future__ import annotations

from urllib.parse import quote, urlencode

from .branding import APP_NAME
from .history.recorder import build_tracklist, tracklist_text
from .ui.i18n import tr

UPLOAD_PAGES = {
    "soundcloud": "https://soundcloud.com/upload",
    "mixcloud": "https://www.mixcloud.com/upload/",
}
SITE = "https://mixreplay.com"


def session_name(data: dict) -> str:
    return data.get("name") or data.get("source") or "DJ mix"


def description(data: dict, site: str = SITE) -> str:
    """Descripción para SoundCloud/Mixcloud: tracklist con tiempos y de dónde sale."""
    tl = tracklist_text(data.get("tracklist") or build_tracklist(data))
    parts = [session_name(data), ""]
    if tl:
        parts += ["Tracklist:", tl.rstrip(), ""]
    parts.append(tr("Grabada y revisada con {app} · {site}", app=APP_NAME, site=site))
    return "\n".join(parts) + "\n"


def post_text(data: dict) -> str:
    n = len(data.get("tracklist") or build_tracklist(data))
    tracks = " · " + (tr("1 tema") if n == 1 else tr("{n} temas", n=n)) if n else ""
    return tr("Mi nueva mezcla: {name}", name=session_name(data)) + tracks


def share_url(data: dict, site: str = SITE) -> str:
    return data.get("published_url") or site


def x_url(data: dict, site: str = SITE) -> str:
    return "https://x.com/intent/post?" + urlencode({"text": post_text(data), "url": share_url(data, site)})


def facebook_url(data: dict, site: str = SITE) -> str:
    return "https://www.facebook.com/sharer/sharer.php?u=" + quote(share_url(data, site), safe="")


def instagram_text(data: dict, site: str = SITE) -> str:
    # Instagram no admite compartir desde la web: se copia el texto para pegarlo en la publicación.
    return f"{post_text(data)}\n{share_url(data, site)}"
