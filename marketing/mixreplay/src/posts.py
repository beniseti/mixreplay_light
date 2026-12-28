"""El carrusel de MixReplay (1080 × 1440) y las historias para academias (1080 × 1920), en inglés.

  python marketing/mixreplay/src/posts.py      → ../posts/*.png y ../academias/*.png

El carrusel enseña la mezcla de demo_mix.py en la página de verdad; las historias, las capturas del dossier de academias
(academia, alumnos y notas de ejemplo). Los precios salen de cloud/rkbx_cloud/settings.py.
"""
import base64
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from demo_mix import BAR, OUT, STEMS  # noqa: E402
from page import ROOT, ReviewServer, logo, open_page, seek  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

from PIL import Image  # noqa: E402
from render import FONTS  # noqa: E402

sys.path.insert(0, str(ROOT / "cloud"))
from rkbx_cloud.settings import Settings  # noqa: E402

TIERS = list(Settings.__dataclass_fields__["price_academy_eur"].default)
CAPS = ROOT / "marketing/academias/capturas"
CSS = f"""@font-face{{font-family:Geist;src:url({FONTS}/Geist-Regular.ttf)}}@font-face{{font-family:Geist;font-weight:500;src:url({FONTS}/Geist-Medium.ttf)}}
@font-face{{font-family:Geist;font-weight:600;src:url({FONTS}/Geist-SemiBold.ttf)}}*{{box-sizing:border-box;margin:0;padding:0}}
body{{background:#0D0D0F;color:#F2F2F4;font:42px/1.42 Geist;overflow:hidden;position:relative}}
h1{{font-weight:500;font-size:112px;line-height:1.03;letter-spacing:-.04em;text-wrap:balance}} h2{{font-weight:500;font-size:84px;line-height:1.06;letter-spacing:-.035em;text-wrap:balance}}
p{{color:#C8C8CE;margin-top:28px;text-wrap:pretty}} .shot{{border:2px solid #2B2B30;border-radius:22px;overflow:hidden;position:relative}} .shot img{{position:absolute;display:block}}
.logo{{display:inline-flex;align-items:center}} .logo i{{display:block}} .b{{display:flex;align-items:center;gap:20px;font-weight:600;font-size:42px}} img{{display:block}}
.row{{display:flex;justify-content:space-between;align-items:baseline;border-top:2px solid #2B2B30;padding:30px 0}} .row b{{font-weight:500;font-size:84px;letter-spacing:-.035em;line-height:1}}"""


def main():
    srv = ReviewServer(OUT, port=0, language="en")
    srv.start()
    with sync_playwright() as p:
        b = p.chromium.launch(channel="chrome")

        def cap(take, bar, extra="", clip=None):
            """Trozo de la página (en píxeles de 540 de ancho) como imagen."""
            pg = open_page(b, srv.url, f"session-{STEMS[take][0]}", extra=extra)
            seek(pg, bar * BAR)
            pg.wait_for_timeout(300)
            row = pg.evaluate("[...document.querySelectorAll('#events tr')].map(r => r.innerText.replace(/\\s+/g, ' ')).filter(x => /Transition|Bass swap/.test(x))")
            png = pg.screenshot(clip=dict(zip(("x", "y", "width", "height"), clip)))
            pg.close()
            return "data:image/png;base64," + base64.b64encode(png).decode(), row

        strips = ".deck{display:none!important} #booth{height:420px!important;overflow:hidden!important} .desk{margin-top:-326px!important}"
        tall = "#detail{height:300px!important} #mixer{display:none!important}"
        whole, rows = cap("clean", 11, tall, (16, 262, 508, 300))
        clash, _ = cap("clash", 11, strips, (16, 420, 508, 460))
        swap, _ = cap("clean", 12.6, "#detail{height:300px!important} #mixer{display:none!important}", (16, 262, 508, 300))
        assert "16.4 s" in rows[0] and "compatible" in rows[0] and "incompatible" not in rows[0] and "on bar yes" in rows[1]
        im = lambda src, w=948, st="": f'<img src="{src}" style="width:{w}px;border-radius:22px;{st}">'  # noqa: E731
        brand = f'<div class="b" style="position:absolute;left:66px;bottom:70px">{logo(50)}MixReplay</div>'
        pad = lambda body: f'<div style="padding:110px 66px">{body}</div>'  # noqa: E731
        low = lambda x: f'<div style="position:absolute;left:66px;bottom:190px">{x}</div>'  # noqa: E731
        ok = lambda t: f'<p style="font-size:46px;color:#F2F2F4;margin-top:44px">{t}</p>'  # noqa: E731
        y = '<span style="color:#3DFF7A">yes</span>'
        slides = {
            "1": pad("<h1>4 things to check in your last transition</h1>") + low(im(whole)) + brand,
            "2": pad("<h2>1. How long was it?</h2><p>From the moment the new track is heard until the old one is gone.</p>") + low(im(whole) + ok("This one: 16.4 seconds")) + brand,
            "3": pad("<h2>2. Did the bass clash?</h2><p>With both LOW knobs open, two basslines fight. Close one before you bring in the other.</p>") + low(im(clash, 860)).replace("bottom:190px", "bottom:60px"),
            "4": pad("<h2>3. Did the swap land on the bar?</h2><p>Drop one bass and bring in the other on the first beat.</p>") + low(im(swap) + ok(f"On bar {y} · on phrase {y}")) + brand,
            "5": pad("<h2>4. Do the keys match?</h2><p>Neighbours on the Camelot wheel sit well together.</p>"
                     '<div style="display:flex;align-items:center;gap:44px;margin-top:190px;font-size:190px;font-weight:500;letter-spacing:-.05em;line-height:1"><span style="color:#22E5FF">1A</span>'
                     '<span style="font-size:90px;color:#9A9AA2">to</span><span style="color:#FF2BD6">12A</span></div>' + ok('<span style="color:#3DFF7A">Compatible</span>')) + brand,
            "6": pad("<h1>Check yours while you listen</h1><p>Record with the free Windows app and upload the session. The first one is free.</p>")
                 + f'<div style="position:absolute;left:66px;bottom:120px">{logo(210)}<p style="color:#F2F2F4;font-size:52px;margin-top:60px">mixreplay.com</p></div>',
        }
        # Meta pone el sticker de enlace en el centro (y = 880-1040) y no se puede mover: la 1 y la 4 dejan ahí el hueco
        gap = lambda body: f'<div style="position:absolute;left:80px;right:80px;top:1070px">{body}</div>'  # noqa: E731
        # Las historias dejan libres 250 px arriba y 330 abajo: ahí va la barra de Instagram y el enlace
        st = lambda body: f'<div style="padding:260px 80px">{body}</div><div class="b" style="position:absolute;left:80px;top:150px;font-size:36px">{logo(40)}MixReplay for DJ academies</div>'  # noqa: E731
        def shot(n, x, y, w, h, width):
            k = width / w
            f = CAPS / f"{n}_en.png"
            return (f'<div class="shot" style="width:{width}px;height:{h * k:.0f}px"><img src="{f.as_uri()}" '
                    f'style="width:{Image.open(f).width * k:.0f}px;left:{-x * k:.0f}px;top:{-y * k:.0f}px"></div>')

        small = '<p style="font-size:30px;color:#9A9AA2">Example academy and students</p>'
        name = lambda i: f"{TIERS[i][0]} to {TIERS[i + 1][0] - 1} students" if i + 1 < len(TIERS) else f"{TIERS[i][0]} students or more"  # noqa: E731
        stories = {
            "1": st("<h1>You can’t see your students’ hands at home</h1><p>Now you can. They record while they practise and you watch their faders and EQ as you listen.</p>" + gap(shot("revision", 54, 632, 1258, 740, 920))),
            "2": st("<h2>Leave a note at the exact second</h2><p>The student reads it in place, next to what they did.</p><div style='height:60px'></div>" + shot("movil_notas", 0, 680, 1170, 1290, 860) + small),
            "3": st("<h2>See who has practised this week</h2><p>And which mixes you haven’t heard yet.</p><div style='height:60px'></div>" + shot("resumen", 60, 150, 1500, 1500, 920) + small),
            "4": st("<h2>One subscription for the whole academy</h2><p>Your students pay nothing. No minimum and no commitment.</p>" + gap(
                    "".join(f'<div class="row"><span>{name(i)}</span><b>€{e:.2f}</b></div>'.replace(".00", "") for i, (_, e) in enumerate(TIERS))
                    + '<p style="font-size:34px">Per student and month, VAT included. Extra teachers count as students.</p>')),
        }
        tmp = HERE / "_t.html"
        try:
            for items, w, h, dest in ((slides, 1080, 1440, "posts/check_{}.png"), (stories, 1080, 1920, "academias/story_{}.png")):
                pg = b.new_page(viewport={"width": w, "height": h})
                for k, body in items.items():
                    tmp.write_text(f'<!doctype html><meta charset="utf-8"><style>{CSS}body{{width:{w}px;height:{h}px}}</style>{body}', encoding="utf-8")
                    pg.goto(tmp.as_uri())
                    pg.evaluate("document.fonts.ready")
                    pg.screenshot(path=str(HERE.parent / dest.format(k)))
        finally:
            tmp.unlink(missing_ok=True)
        b.close()
    srv.stop()


if __name__ == "__main__":
    main()
