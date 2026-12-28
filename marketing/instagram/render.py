"""Imágenes de la cuenta de Instagram de MixReplay, en inglés: cuatro trípticos de 3240 × 1440 y sus tres piezas.

Uso (desde la raíz del proyecto): python marketing/instagram/render.py
Usa las capturas del dossier de prensa (marketing/dossier/src/shots.py) y la de la app del dossier de academias.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "marketing/dossier/src"))

from make_pdf import crop  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

OUT = ROOT / "marketing/instagram/cuadricula"
FONTS = (ROOT / "src/rkbx_practice/ui/fonts").as_uri()
CSS = f"""
@font-face{{font-family:Geist;src:url({FONTS}/Geist-Regular.ttf)}}
@font-face{{font-family:Geist;font-weight:500;src:url({FONTS}/Geist-Medium.ttf)}}
@font-face{{font-family:Geist;font-weight:600;src:url({FONTS}/Geist-SemiBold.ttf)}}
*{{box-sizing:border-box;margin:0;padding:0}}
body{{width:3240px;height:1440px;background:#0D0D0F;color:#F2F2F4;font:38px/1.45 Geist;position:relative;overflow:hidden}}
.p{{position:absolute;top:0;width:1080px;height:1440px;padding:100px 90px}}
h1{{font-weight:500;font-size:124px;line-height:1.02;letter-spacing:-.04em;text-wrap:balance}}
h2{{font-weight:500;font-size:84px;line-height:1.06;letter-spacing:-.035em;text-wrap:balance}}
p{{color:#C8C8CE;margin-top:36px;text-wrap:pretty}} .n{{font-size:84px;font-weight:500;color:#9A9AA2;line-height:1;margin-bottom:28px}}
.shot{{border:2px solid #2B2B30;border-radius:22px;overflow:hidden;position:relative;background:#0D0D0F}} .shot img{{position:absolute;display:block}}
.logo{{display:inline-flex;align-items:center}} .logo i{{display:block}}
.b{{position:absolute;bottom:90px;left:90px;display:flex;align-items:center;gap:20px;font-weight:600;font-size:40px}}
"""


def logo(h):
    """Las cuatro barras, a ``h`` píxeles de alto."""
    w, gap = h * .16, h * .135
    bars = "".join(f'<i style="width:{w}px;height:{h * k}px;border-radius:{w}px;background:{c}"></i>'
                   for k, c in ((.36, "#22E5FF"), (1, "#FF2BD6"), (.64, "#22E5FF"), (.82, "#FF2BD6")))
    return f'<span class="logo" style="gap:{gap}px;height:{h}px">{bars}</span>'


BRAND = f'<div class="b">{logo(48)}MixReplay</div>'


def panel(i, body, style=""):
    return f'<div class="p" style="left:{i * 1080}px;{style}">{body}</div>'


def at(x, y, shot):
    return shot.replace('style="', f'style="position:absolute;left:{x}px;top:{y}px;', 1)


SETS = {
    # la onda de los dos decks cruza las tres piezas
    "logo": lambda: (at(-10, 880, crop("revision", "en", 54, 302, 1985, 206, 3260, "border-radius:0;border-width:2px 0"))
                     + panel(0, logo(420), "display:flex;justify-content:center;padding-top:230px")
                     + panel(1, "<h1>Every mix, as you played it</h1>", "padding-top:210px")
                     + panel(2, "<h2>Your set, with its analysis</h2><p>mixreplay.com</p>", "padding-top:210px")),
    "app": lambda: (panel(0, "<h1>Upload your DJ set</h1><p>And watch every mix as it plays: your faders, your EQ, every transition, cut and bass swap.</p>"
                          + at(90, 740, crop("cabina", "en", 60, 590, 1975, 1020, 900)) + BRAND)
                    + panel(1, crop("controladora", "en", 325, 595, 1448, 1010, 940) + "<h2 style='margin-top:64px'>On your own gear</h2>"
                            "<p>The page draws your controller and moves its knobs and faders the way you did.</p>", "padding:100px 70px")
                    + panel(2, crop("revision", "en", 2095, 150, 750, 830, 900) + "<p style='margin-top:44px'>Tracklist and every move, ready to click.</p>")),
    "replay": lambda: (at(90, 470, crop("revision", "en", 54, 142, 1990, 640, 3060))
                       + panel(0, "<h2>Did that transition sound good?</h2>", "padding-top:110px")
                       + panel(1, "<h2>See it while you listen</h2>", "padding-top:110px")
                       + panel(2, "<h2>Did the bass clash?</h2>", "padding-top:110px")),
    "pasos": lambda: (panel(0, '<div class="n">1</div><h2>Record next to your DJ software</h2>' + at(90, 640, crop("app", "en", 0, 140, 1800, 1290, 900)))
                      + panel(1, '<div class="n">2</div><h2>Upload it when you stop</h2><p>The analysis is already inside. One session is free.</p>' + at(90, 640, crop("revision", "en", 54, 272, 995, 620, 900)) + BRAND)
                      + panel(2, '<div class="n">3</div><h2>Listen anywhere and share the link</h2>'
                              + at(230, 520, crop("movil", "en", 0, 575, 1170, 1825, 620, "border-radius:44px 44px 0 0")))),
}


def main():
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(viewport={"width": 3240, "height": 1440})
        tmp = Path(__file__).with_name("_t.html")
        try:
            for name, make in SETS.items():
                tmp.write_text(f'<!doctype html><meta charset="utf-8"><style>{CSS}</style>{make()}', encoding="utf-8")
                pg.goto(tmp.as_uri())
                pg.evaluate("document.fonts.ready")
                pg.screenshot(path=str(OUT / f"{name}_completo.png"))
                for i in range(3):
                    pg.screenshot(path=str(OUT / f"{name}_{i + 1}.png"), clip={"x": i * 1080, "y": 0, "width": 1080, "height": 1440})
            dot = b.new_page(viewport={"width": 1080, "height": 1080})
            dot.set_content(f'<body style="margin:0;background:#0D0D0F;height:1080px;display:flex;align-items:center;justify-content:center"><style>{CSS.split("*{")[0]}.logo{{display:inline-flex;align-items:center}}.logo i{{display:block}}</style>{logo(520)}')
            dot.screenshot(path=str(ROOT / "marketing/instagram/perfil.png"))
            dot.evaluate("document.body.style.clipPath='circle(50%)';document.documentElement.style.background='#fff'")
            dot.screenshot(path=str(ROOT / "marketing/instagram/perfil_circulo.png"))
        finally:
            tmp.unlink(missing_ok=True)
        b.close()


if __name__ == "__main__":
    main()
