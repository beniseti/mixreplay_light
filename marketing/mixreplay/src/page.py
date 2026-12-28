"""La página de revisión de verdad, colocada para un vídeo vertical (540 × 960, a escala 2) y con el reloj puesto a mano."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "marketing/instagram"), str(ROOT / "marketing/dossier/src")]
from playwright.sync_api import Error  # noqa: E402
from render import logo  # noqa: E402
from rkbx_practice.review.server import ReviewServer  # noqa: E402

CLOCK = """window.__t = 0; const d = Object.getOwnPropertyDescriptor(HTMLMediaElement.prototype, 'currentTime');
  Object.defineProperty(HTMLMediaElement.prototype, 'currentTime', {get() { return window.__t; }, set(v) { d.set.call(this, v); }});
  Object.defineProperty(HTMLMediaElement.prototype, 'paused', {get() { return false; }});"""
# Instagram tapa unos 110 px arriba y 160 abajo: lo importante va en medio
STYLE = """
  html,body{background:#0D0D0F!important;overflow:hidden!important} header,#overview,#overview+div,.controls,.legend,#listCard,#gear{display:none!important}
  main{display:block!important;padding:262px 16px 0!important;margin:0!important;height:auto!important;width:auto!important} #player{display:block!important;border:0!important;background:none!important;padding:0!important;margin:0!important;overflow:visible!important}
  #detail{width:508px!important;height:150px!important} #mixer{border:0!important;background:none!important;padding:0!important;margin-top:8px!important} #deskbar{min-height:34px!important}
  #nowfx{font-size:17px!important} #nowfx:not(:has(.pill)){visibility:hidden}
  #mark{position:fixed;left:16px;top:424px;font:500 19px Geist;color:#F2F2F4;z-index:9;display:none}#mark b{background:#9B7BFF;color:#0D0D0F;border-radius:99px;padding:3px 12px;font-weight:500;margin-right:8px}#mark i{color:#3DFF7A;font-style:normal}
  #cap{position:fixed;left:24px;right:24px;top:104px;height:146px;display:flex;align-items:flex-end;color:#F2F2F4;font:500 43px/1.06 Geist;letter-spacing:-.03em;text-wrap:balance;z-index:9}
  #tag{position:fixed;left:24px;top:78px;color:#A6A6AE;font:15px Geist;z-index:9}
"""


def open_page(browser, url, session, mixer="MixReplay", extra=""):
    pg = browser.new_page(viewport={"width": 540, "height": 960}, device_scale_factor=2)
    pg.add_init_script(CLOCK)
    for left in (2, 1, 0):                       # con varias páginas a la vez, alguna no carga a la primera
        try:
            pg.goto(f"{url}?s={session}")
            pg.wait_for_selector("#mixer:not([hidden])", timeout=8000)
            break
        except Error:
            if not left:
                raise
            pg.wait_for_timeout(700)
    pg.wait_for_timeout(500)
    if pg.input_value("#sessions") != session:
        pg.select_option("#sessions", session)
        pg.wait_for_timeout(700)
    opts = pg.evaluate("[...document.querySelectorAll('#gearMixer option')].map(o => o.textContent)")
    pg.select_option("#gearMixer", label=next(o for o in opts if o == mixer))
    pg.evaluate("zoom = 13")
    pg.add_style_tag(content=STYLE + extra)
    pg.evaluate("document.body.insertAdjacentHTML('beforeend', '<div id=tag></div><div id=cap></div>'); dispatchEvent(new Event('resize'))")
    pg.wait_for_timeout(400)
    return pg


def seek(pg, t):
    pg.evaluate("t => new Promise(r => { window.__t = t; requestAnimationFrame(() => requestAnimationFrame(r)); })", t)
