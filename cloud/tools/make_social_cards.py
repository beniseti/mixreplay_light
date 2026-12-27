"""Tarjetas de 1200 × 630 que enseñan las redes y WhatsApp al pegar un enlace de la web
(``rkbx_cloud/web/social-{mixreplay,mixlight}.{es,en}.jpg``; las pone ``rkbx_cloud/seo.py``).

La de MixReplay es una captura de la vista previa de su portada; la de Mixlight, una foto de la escena 3D
(``cloud/tools/social/mixlight_drop.jpg``, de la campaña). Repetir si cambian la portada o los textos.

    python cloud/tools/make_social_cards.py [mixreplay|mixlight]      (necesita playwright con Chromium y las dependencias de cloud/)
"""

from __future__ import annotations

import base64
import socket
import sys
import tempfile
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WEB = ROOT / "cloud" / "rkbx_cloud" / "web"
FONTS = ROOT / "src" / "rkbx_lights" / "web" / "fonts"
sys.path[:0] = [str(ROOT / "cloud"), str(ROOT / "src")]

TEXTS = {
    ("mixreplay", "es"): ("Sube tu sesión y mira cada mezcla mientras suena", "Empieza gratis", ""),
    ("mixreplay", "en"): ("Upload your set and watch every mix as it plays", "Start for free", ""),
    ("mixlight", "es"): ("Luces LED que siguen el tema que pinchas", "Pruébalo en 3D en el navegador", "Simulación 3D"),
    ("mixlight", "en"): ("LED lights that follow the track you play", "Try it in 3D in your browser", "3D simulation"),
}
LOGO = {"mixreplay": ("MixReplay", "#22E5FF", "#FF2BD6"), "mixlight": ("Mixlight", "#F0632F", "#F0632F")}


def data_uri(data: bytes, mime: str) -> str:
    return f"data:{mime};base64,{base64.b64encode(data).decode()}"


def card(product: str, title: str, sub: str, note: str, picture: str) -> str:
    font = "".join(f"@font-face{{font-family:Geist;font-weight:{w};src:url({data_uri((FONTS / f'Geist-{n}.woff2').read_bytes(), 'font/woff2')})}}"
                   for w, n in ((400, "Regular"), (600, "SemiBold")))
    name, a, b = LOGO[product]
    if product == "mixlight":
        logo = data_uri((ROOT / "src/rkbx_lights/web/logo.svg").read_bytes(), "image/svg+xml")
        bars = f'<b style="width:42px;height:30px;background:url({logo}) center/contain no-repeat"></b>'
    else:
        bars = "".join(f'<i style="height:{h}px;background:{c}"></i>' for h, c in ((14, a), (30, a), (22, b), (10, b)))
    pic = ("left:560px;top:95px;width:720px;border:1px solid #2A2A2F;border-radius:12px" if product == "mixreplay"
           else "right:0;top:0;height:100%;width:640px;object-fit:cover;object-position:50% 60%")
    return f"""<!doctype html><meta charset="utf-8"><style>{font}
      * {{ box-sizing: border-box; margin: 0 }} body {{ width: 1200px; height: 630px; overflow: hidden; background: #0D0D0F;
      color: #EDEDEF; font-family: Geist; position: relative }} img {{ position: absolute; {pic} }}
      .t {{ position: absolute; left: 64px; top: 64px; bottom: 64px; width: 450px; display: flex; flex-direction: column }}
      .l {{ display: flex; align-items: center; gap: 14px; font-size: 30px; font-weight: 600 }}
      .l span {{ display: flex; align-items: flex-end; gap: 4px; height: 30px }} .l i {{ width: 6px; border-radius: 2px }}
      h1 {{ font-size: 54px; line-height: 1.1; letter-spacing: -.02em; font-weight: 600; margin: auto 0 20px }}
      p {{ font-size: 26px; color: #A6A6AD }} .n {{ position: absolute; right: 20px; bottom: 16px; font-size: 18px;
      color: #EDEDEF; background: #0D0D0F; padding: 4px 10px; border-radius: 6px }}</style>
      <img src="{picture}"><div class="t"><div class="l"><span>{bars}</span>{name}</div><h1>{title}</h1><p>{sub}</p></div>
      {f'<div class="n">{note}</div>' if note else ''}"""


def serve(folder: str):
    """El servidor de la web en un puerto libre → (servidor, dirección)."""
    import uvicorn
    from rkbx_cloud.app import create_app
    from rkbx_cloud.settings import Settings
    with socket.socket() as k:
        k.bind(("127.0.0.1", 0))
        port = k.getsockname()[1]
    base = f"http://127.0.0.1:{port}"
    s = Settings(base_url=base, secret_key="k" * 32, database_url=f"sqlite:///{folder}/db.sqlite",
                 local_storage_dir=f"{folder}/files", cleanup_interval_h=0)
    server = uvicorn.Server(uvicorn.Config(create_app(s), host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    while not server.started:
        if not thread.is_alive():
            raise SystemExit("El servidor no arranca")
        time.sleep(.1)
    return server, base


def main() -> None:
    from playwright.sync_api import sync_playwright
    only = sys.argv[1:] or ["mixreplay", "mixlight"]
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder, sync_playwright() as pw:
        server, base = serve(folder)
        browser = pw.chromium.launch()
        shots = {"mixlight": data_uri((ROOT / "cloud/tools/social/mixlight_drop.jpg").read_bytes(), "image/jpeg")}
        for (product, lang), (title, sub, note) in TEXTS.items():
            if product not in only:
                continue
            if product == "mixreplay":
                p = browser.new_page(viewport={"width": 1440, "height": 900}, device_scale_factor=2, locale=lang)
                p.goto(f"{base}{'/en' if lang == 'en' else ''}/?web=1", wait_until="networkidle")
                shots["mixreplay"] = data_uri(p.locator(".hero .app").screenshot(), "image/png")
                p.close()
            p = browser.new_page(viewport={"width": 1200, "height": 630})
            p.set_content(card(product, title, sub, note, shots[product]))
            p.evaluate("document.fonts.ready")
            out = WEB / f"social-{product}.{lang}.jpg"
            p.screenshot(path=str(out), type="jpeg", quality=84)
            p.close()
            print(f"{out.relative_to(ROOT)}  {out.stat().st_size // 1024} KB")
        browser.close()
        server.should_exit = True
        time.sleep(.5)


if __name__ == "__main__":
    main()
