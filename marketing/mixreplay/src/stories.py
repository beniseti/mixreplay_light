"""Las historias de MixReplay (1080 × 1920, en inglés): la página de verdad con la mezcla de demo_mix.py y una pregunta.

  python marketing/mixreplay/src/stories.py [nombre …]      → ../historias/*.png

Quedan libres 250 px arriba y 340 abajo: ahí van la barra de Instagram, el enlace y las respuestas.
"""
import base64
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from reels import CTRL, FIT, VIEW  # noqa: E402
from demo_mix import BAR, OUT, STEMS  # noqa: E402
from page import ROOT, ReviewServer, logo, open_page, seek  # noqa: E402
sys.path.append(str(ROOT / ".venv/Lib/site-packages"))   # soundfile, para el sonido del resumen
from playwright.sync_api import sync_playwright  # noqa: E402

FONTS = (ROOT / "src/rkbx_practice/ui/fonts").as_uri()
CSS = f"""@font-face{{font-family:Geist;src:url({FONTS}/Geist-Regular.ttf)}}@font-face{{font-family:Geist;font-weight:500;src:url({FONTS}/Geist-Medium.ttf)}}
*{{box-sizing:border-box;margin:0;padding:0}} body{{width:1080px;height:1920px;background:#0D0D0F;color:#F2F2F4;font:44px/1.36 Geist;overflow:hidden;position:relative}}
h1{{font-weight:500;font-size:112px;line-height:1.03;letter-spacing:-.04em;text-wrap:balance}} p{{color:#C8C8CE;margin-top:28px;text-wrap:pretty}}
.logo{{display:inline-flex;align-items:center}} .logo i{{display:block}} .b{{position:absolute;left:70px;top:150px;display:flex;align-items:center;gap:18px;font-weight:500;font-size:38px}}
main{{position:absolute;left:70px;right:70px;top:270px;bottom:350px;display:flex;flex-direction:column;justify-content:space-between}} img{{display:block;max-width:100%}}
.g{{display:grid;grid-template-columns:1fr 1fr 1fr;gap:34px 26px}} .g div{{font-size:28px;color:#C8C8CE}} .g img{{border-radius:8px;margin-bottom:10px;height:126px;width:100%;object-fit:contain;object-position:left}}
.two{{display:flex;flex-direction:column;gap:22px}} .two b{{font-weight:500;font-size:44px}}"""


def main():
    want = sys.argv[1:]
    dest = HERE.parent / "historias"
    dest.mkdir(exist_ok=True)
    srv = ReviewServer(OUT, port=0, language="en")
    srv.start()
    with sync_playwright() as p:
        b = p.chromium.launch(channel="chrome")

        def pick(pg, sel, label):
            pg.evaluate("([s, l]) => { const e = document.querySelector(s); e.value = [...e.options].find(o => o.textContent === l).value; e.dispatchEvent(new Event('change')); }", [sel, label])
            pg.wait_for_timeout(500)

        def uri(png):
            return "data:image/png;base64," + base64.b64encode(png).decode()

        def shot(take, bar, extra, clip):
            pg = open_page(b, srv.url, f"session-{STEMS[take][0]}", extra=extra)
            seek(pg, bar * BAR)
            pg.wait_for_timeout(300)
            png = pg.screenshot(clip=dict(zip(("x", "y", "width", "height"), clip)))
            pg.close()
            return uri(png)

        def booth():
            pg = open_page(b, srv.url, f"session-{STEMS['clean'][0]}", extra=VIEW["players"])
            out = []
            for player, mixer in (("CDJ-3000", "Xone:96"), ("SC6000 PRIME", "DJM-V10")):
                pick(pg, "#gearMixer", mixer)
                pick(pg, "#gearPlayer", player)
                seek(pg, 14 * BAR)
                els = [pg.query_selector(s) for s in (".deck[data-k='0'] .unit", ".desk svg", ".deck[data-k='1'] .unit")]
                out.append([uri(e.screenshot()) for e in els])
            pg.close()
            # reproductor, mesa y reproductor a la misma altura, como en una cabina
            row = lambda t, r: f'<div><b>{t}</b><div style="display:flex;gap:10px;margin-top:16px;align-items:stretch">' + "".join(f'<img src="{x}" data-fit>' for x in r) + "</div></div>"  # noqa: E731
            return '<h1>A or B?</h1><p>Pick the booth your mix is played back on.</p>', '<div class="two" id="fit">' + row("A", out[0]) + row("B", out[1]) + "</div>"

        def controllers():
            pg = open_page(b, srv.url, f"session-{STEMS['clean'][0]}", extra=VIEW["rig"])
            cells = ""
            for c in CTRL:
                pick(pg, "#gearMixer", c)
                seek(pg, 11 * BAR)
                h = pg.evaluate(FIT)
                box = pg.evaluate("(() => { const r = document.querySelector('.w0').getBoundingClientRect(); return [r.x, r.y]; })()")
                cells += f'<div><img src="{uri(pg.screenshot(clip={"x": box[0], "y": box[1], "width": 508, "height": h}))}">{c}</div>'
            pg.close()
            return "<h1>Is your controller here?</h1><p>MixReplay draws the one you recorded with. Reply with yours.</p>", f'<div class="g">{cells}</div>'

        def hello():
            pg = open_page(b, srv.url, f"session-{STEMS['clean'][0]}", extra=VIEW["rig"])
            pick(pg, "#gearMixer", "DDJ-FLX4")
            seek(pg, 13 * BAR)
            h = pg.evaluate(FIT)
            box = pg.evaluate("(() => { const r = document.querySelector('.w0').getBoundingClientRect(); return [r.x, r.y]; })()")
            img = uri(pg.screenshot(clip={"x": box[0], "y": box[1], "width": 508, "height": h}))
            pg.close()
            # el sticker de enlace de Meta va en el centro (y = 880-1040): ahí, hueco
            return "<h1>Watch your last mix back</h1><p>MixReplay moves the knobs and faders the way you moved them.</p>", f'<div style="position:absolute;top:800px"><img src="{img}"><p>Free app for Windows</p></div>'

        def muddy():
            img = shot("clash", 11, VIEW["strips"].replace("-326px", "-545px"), (16, 262, 508, 490))
            return "<h1>Spot the mistake</h1><p>Two tracks in time and in key. It still sounds muddy.</p>", f'<img src="{img}">'

        def swap():
            img = shot("clean", 12.6, "#detail{height:300px!important} #mixer{display:none!important}", (16, 262, 508, 300))
            return "<h1>Did your last bass swap land on the bar?</h1><p>This one did.</p>", f'<div><img src="{img}"><p style="color:#F2F2F4">On bar <span style="color:#3DFF7A">yes</span> · on phrase <span style="color:#3DFF7A">yes</span></p></div>'

        def highlights():
            pg = b.new_page(viewport={"width": 1440, "height": 900}, device_scale_factor=2)
            pg.goto(f"{srv.url}?s=session-{STEMS['clean'][0]}&resumen=1")
            pg.wait_for_timeout(1500)
            for sel, label in (("#sumPlayer", "CDJ-3000"), ("#sumMixer", "Xone:96")):
                pg.select_option(sel, label=label)
            pg.wait_for_function("!document.querySelector('#sumMake').disabled", timeout=30000)
            pg.click("#sumPlay")
            pg.wait_for_timeout(3000)
            pg.screenshot(path=str(HERE / "build" / "dialog.png"))
            img = uri(pg.query_selector("#sumCanvas").screenshot())
            pg.close()
            return "<h1>Your set, in 30 seconds</h1><p>MixReplay picks the best parts and makes the video. You post it.</p>", f'<img src="{img}" style="height:880px;margin:auto;border-radius:18px;border:2px solid #2B2B30">'

        made = {"hello": hello, "booth": booth, "controllers": controllers, "muddy": muddy, "swap": swap, "highlights": highlights}
        tmp = HERE / "_s.html"
        pg = b.new_page(viewport={"width": 1080, "height": 1920})
        try:
            for k, f in made.items():
                if want and k not in want:
                    continue
                top, low = f()
                tmp.write_text(f'<!doctype html><meta charset="utf-8"><style>{CSS}</style><div class="b">{logo(40)}MixReplay</div><main><div>{top}</div>{low}</main>', encoding="utf-8")
                pg.goto(tmp.as_uri())
                pg.evaluate("document.fonts.ready")
                # cada cabina, a todo lo ancho: la misma altura en sus tres piezas
                pg.evaluate("""() => { for (const r of document.querySelectorAll('.two > div > div')) { const im = [...r.children], h = (940 - 20) / im.reduce((a, i) => a + i.naturalWidth / i.naturalHeight, 0);
                  im.forEach((i) => { i.style.cssText = `height:${h}px;width:${h * i.naturalWidth / i.naturalHeight}px;max-width:none`; }); } }""")
                pg.screenshot(path=str(dest / f"{k}.png"))
        finally:
            tmp.unlink(missing_ok=True)
        b.close()
    srv.stop()


if __name__ == "__main__":
    main()
