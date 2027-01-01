"""Los reels de MixReplay, 2/2 (1080 × 1920, 30 fotogramas/s, con sonido propio).

  python marketing/mixreplay/src/reels.py [01 … 14]      → ../reels/*.mp4 y su portada
  python marketing/mixreplay/src/reels.py --look          → build/look_*.png, un fotograma de cada escena

Cada fotograma es la página de revisión de verdad con la mezcla de demo_mix.py, y suena lo que se está viendo.
"""
import shutil
import subprocess
import sys
import wave
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from demo_mix import BAR, BUILD, OUT, SR, STEMS  # noqa: E402

FPS = 30
DEST = HERE.parent / "reels"
# vista: «strips» = la mesa grande con MID y LOW; «ddj» = la controladora entera; «ddjmix» = su mesa de cerca; «app» = la app; «end» = cierre
VIEW = {"strips": ".deck{display:none!important} #booth{height:420px!important;overflow:hidden!important} .desk{margin-top:-326px!important}",
        "ddj": """.table{position:relative!important;display:block!important;height:430px!important} .cards{position:absolute!important;left:0;top:0;width:508px}
           .wing,.desk{position:absolute!important;top:140px!important;height:280px!important;margin:0!important}
           .wing{width:172px!important} .w0{left:0!important} .w1{left:337px!important} .desk{left:172px!important;width:165px!important}""",
        "ddjmix": ".cards,.wing{display:none!important} .table{display:block!important} #booth{height:430px!important;overflow:hidden!important} .desk{width:420px!important;height:711px!important;margin:-60px auto 0!important}"}
VIEW["players"] = "#detail{display:none!important} #mixer{margin-top:-30px!important}"
# la página en el móvil de quien recibe el enlace
VIEW["phone"] = """#link{position:fixed;right:24px;top:270px;background:#22E5FF;color:#0D0D0F;font:500 21px Geist;border-radius:20px 20px 5px 20px;padding:12px 18px;z-index:9} main{padding-top:346px!important}
  .desk{display:none!important} #mixer{margin-top:0!important}"""
VIEW["mixer"] = VIEW["players"] + ".deck,.cards,.wing{display:none!important}"
VIEW["rig"] = "#booth{height:430px!important} .table{position:relative!important;display:block!important;height:430px!important} .cards{position:absolute!important;left:0;top:0;width:508px} .wing,.desk{position:absolute!important;margin:0!important}"
# la controladora entera a lo ancho, con las medidas de su propio dibujo
FIT = """() => { const p = ['.w0', '.desk', '.w1'].map(s => document.querySelector(s)), v = p.map(e => e.querySelector('svg').viewBox.baseVal), h = 508 / v.reduce((a, b) => a + b.width / b.height, 0);
  let x = 0; p.forEach((e, i) => { const w = h * v[i].width / v[i].height; for (const [k, q] of Object.entries({left: x, top: 140, width: w, height: h})) e.style.setProperty(k, q + 'px', 'important'); x += w; }); return h; }"""
CTRL = ["DDJ-FLX4", "DDJ-400", "DDJ-1000", "DDJ-FLX10", "XDJ-RX3", "DDJ-REV7", "XDJ-AZ", "DDJ-FLX6", "DDJ-SB3", "OPUS-QUAD", "DDJ-REV1", "XDJ-XZ"]
LEN = [1] * 4 + [.5] * 8                          # las primeras, un compás; luego más deprisa
# (toma, vista, desde el compás, compases, texto[, reproductor, mesa][, marca])
# marca = (compás en que sale, lo que tiene que decir la fila de la página, etiqueta, texto): si la página no lo dice, el vídeo no se hace
REELS = {
    "01_muddy_mix": [("clash", "strips", 8, 4, "Why does this mix sound muddy?"),
                     ("clash", "strips", 12, 2, "Both basslines are playing at once"),
                     ("clean", "strips", 10, 4, "Same mix, with the bass swapped on the bar"),
                     ("clean", "end", 14, 1.5, "Watch your mix<br>while you listen")],
    "02_your_hands": [("clean", "ddj", 5.5, 4, "Your hands, played back"),
                      ("clean", "ddjmix", 10, 4, "It tells you if the bass swap landed on the bar"),
                      ("clean", "ddj", 14, 2.5, "Every fader and knob, on your own gear"),
                      ("clean", "end", 16.5, 1.5, "Free app<br>for Windows")],
    "03_three_steps": [("clean", "app", 8, 2, "1. Press record while you mix"),
                       ("clean", "wave", 10, 2, "2. Upload it when you stop"),
                       ("clean", "ddj", 12, 4, "3. Press play and watch it back"),
                       ("clean", "end", 16, 1.5, "Your first session<br>online is free")],
    "04_pick_your_booth": [("clean", "players", 6, 2, "Play your mix back on the booth you want", "CDJ-3000", "DJM-A9"),
                           ("clean", "players", 8, 1, "CDJ-2000NXS2", "CDJ-2000NXS2", "DJM-A9"),
                           ("clean", "players", 9, 1, "SC6000", "SC6000 PRIME", "DJM-A9"),
                           ("clean", "mixer", 10, 1, "Then pick the mixer", "CDJ-3000", "DJM-A9"),
                           ("clean", "mixer", 11, 1, "DJM-V10", "CDJ-3000", "DJM-V10"),
                           ("clean", "mixer", 12, 1, "Xone:96", "CDJ-3000", "Xone:96"),
                           ("clean", "mixer", 13, 1, "Xone:92", "CDJ-3000", "Xone:92"),
                           ("clean", "players", 14, 2, "The moves are still yours", "SC6000 PRIME", "Xone:96"),
                           ("clean", "end", 16, 1.5, "Which booth<br>would you pick?")],
    "05_your_controller": [("clean", "rig", 6 + sum(LEN[:i]), LEN[i], f"<small>{'Is your controller here?' if i < 4 else f'{i + 1} of 12'}</small>{c}", "MixReplay", c) for i, c in enumerate(CTRL)]
                          + [("clean", "end", 14, 1.5, "Which one<br>do you play on?")],
    "06_which_is_late": [("late", "strips", 10.5, 3, "<small>A</small>One of these bass swaps is late"),
                         ("clean", "strips", 10.5, 3, "<small>B</small>Or is it this one?"),
                         ("late", "ddjmix", 11.5, 2.5, "<small>A</small>This one. It came two beats after the drop", (12.5, "Bass swap|on bar no", "Bass swap", "on bar <i class=no>no</i>")),
                         ("clean", "end", 14, 1.5, "Did you<br>hear it?")],
    "07_three_ways": [("blend", "strips", 10, 4, "<small>3 ways to mix the same two tracks</small>1. Long blend"),
                      ("swap", "strips", 11, 3, "<small>3 ways to mix the same two tracks</small>2. Bass swap"),
                      ("hardcut", "strips", 11, 3, "<small>3 ways to mix the same two tracks</small>3. Hard cut"),
                      ("clean", "end", 14, 1.5, "Which one do<br>you use most?")],
    "08_wrong_key": [("badkey", "ddj", 8, 2, "It's on beat. Why does it sound wrong?"),
                     ("badkey", "ddj", 10, 2, "E minor against F minor", (10, "(9A)|(4A)|NOT compatible", "9A → 4A", "<i class=no>not compatible</i>")),
                     ("goodkey", "ddj", 8, 4, "Now with a track in A minor", (8, "(9A)|(8A)|compatible", "9A → 8A", "<i>compatible</i>")),
                     ("goodkey", "end", 12, 2, "Check the key<br>before you mix")],
    "09_fader_cuts": [("cuts_late", "strips", 7, 2, "Why do these fader cuts feel off?"),
                      ("cuts_late", "strips", 9, 2, "Every one lands after the beat", (9, "✗✗✗✗✗✗✗✗✗", "Fader cuts", "<i class=no>✗ ✗ ✗ ✗ ✗ ✗ ✗ ✗ ✗</i>")),
                      ("cuts_on", "strips", 7, 4, "Same cuts, on the beat", (8, "✓✓✓✓✓✓✓✓✓", "Fader cuts", "<i>✓ ✓ ✓ ✓ ✓ ✓ ✓ ✓ ✓</i>")),
                      ("clean", "end", 12, 1.5, "Are yours<br>on the beat?")],
    "10_forgotten_fader": [("forgot", "ddj", 10.5, 3, "POV: you watch back the mix you were proud of"),
                           ("forgot", "strips", 13.5, 2, "Wait. Look at deck 1"),
                           ("forgot", "strips", 15.5, 2.5, "You never brought it down"),
                           ("clean", "end", 16.5, 1.5, "Watch your<br>last mix back")],
}
# captación: pantallas de highlights.py (con el dedo en [x, y], sobre 540 × 960), el vídeo que hace la web («film») y la tarjeta de subida («upload»)
REELS |= {
    "11_set_to_video": [("resumen", "film", 0, 2, "MixReplay made this video from a DJ set"),
                        ("resumen", "shot", 2, 1.5, "1. Open your set and tap Create highlights", ("abrir", 0, 86, 76)),
                        ("resumen", "shot", 3.5, 2, "2. Pick the length and the booth", ("editar", 250, 90, 570)),
                        ("resumen", "shot", 5.5, 2, "3. Post it", ("listo", 380, 80, 680)),
                        ("resumen", "film", 7.5, 2, "It picks the strongest parts of the set"),
                        ("resumen", "end", 9.5, 1.5, "Turn your next set<br>into a video")],
    "12_send_your_set": [("set", "wave", 14, 2, "Nobody hears the sets on your hard drive"),
                         ("set", "app", 16, 2, "1. Record with the free app"),
                         ("set", "upload", 18, 2, "2. Upload it. Your first one is free"),
                         ("set", "phone", 20, 4.5, "3. Send the link. No account needed"),
                         ("set", "end", 24.5, 1.5, "Let people<br>hear it")],
    "13_bedroom_to_booth": [("clean", "rig", 6, 2, "You mixed it on this", "MixReplay", "DDJ-FLX4"),
                            ("clean", "players", 8, 2, "Now watch it on this", "CDJ-3000", "DJM-A9"),
                            ("clean", "players", 10, 1, "Or this", "CDJ-2000NXS2", "DJM-V10"),
                            ("clean", "players", 11, 1, "Or this", "SC6000 PRIME", "Xone:96"),
                            ("clean", "players", 12, 2, "Same mix. Same moves", "CDJ-3000", "Xone:92"),
                            ("clean", "end", 14, 1.5, "Put your set<br>on a club booth")],
}
# Reyes (6 de enero): en español, con el inglés debajo. «gift» = el regalo de festive.html
SPANISH = {"14_reyes"}
REELS["14_reyes"] = [("clean", "gift", 7, 2, ""),
                     ("clean", "app", 9, 1.5, "Estrénala grabando tu práctica<small style='display:block;margin-top:6px;color:#A6A6AE'>Record your first practice</small>"),
                     ("late", "ddjmix", 10.5, 3.25, "MixReplay te dice qué llegó tarde<small>See what came in late</small>", (12.5, "Bass swap|compás no", "Bass swap", "en compás <i class=no>no</i>")),
                     ("clean", "ddjmix", 10.5, 2.5, "Repítelo hasta que caiga a tiempo<small>Repeat it until it lands</small>", (12, "Bass swap|compás sí", "Bass swap", "en compás <i>sí</i>")),
                     ("clean", "end", 13, 1.5, "Estrena tu mesa<br>con MixReplay")]
RESUMEN = BUILD / "resumen"
SMALL = "#cap{flex-direction:column;align-items:flex-start!important;justify-content:flex-end} #cap small{display:block;font:500 27px Geist;letter-spacing:0;color:#A6A6AE;margin-bottom:6px}"
END = """<!doctype html><meta charset=utf-8><style>@font-face{font-family:Geist;font-weight:500;src:url(%s/Geist-Medium.ttf)}.logo{display:inline-flex;align-items:center}.logo i{display:block}
body{margin:0;height:960px;background:#0D0D0F;color:#F2F2F4;font:500 50px/1.08 Geist;letter-spacing:-.03em;overflow:hidden;%s}small{font-size:27px;letter-spacing:0;color:#C8C8CE}</style>%s"""


def scene(reel, i, url, out, look=False):
    from playwright.sync_api import sync_playwright

    from page import ROOT, logo, open_page, seek
    take, view, start, bars, text, *gear = REELS[reel][i]
    mark = gear.pop() if gear and isinstance(gear[-1], tuple) else None
    n = round(bars * BAR * FPS)
    es = reel in SPANISH
    fonts = (ROOT / "src/rkbx_practice/ui/fonts").as_uri()
    name = lambda f: f"{out}/{reel}_{i:02d}_{f:04d}.jpg"  # noqa: E731
    with sync_playwright() as p:
        b = p.chromium.launch(channel="chrome")
        if view in ("film", "shot", "upload"):
            box = "position:absolute;overflow:hidden;border:1px solid #2B2B30;border-radius:"
            if view == "film":                       # el vídeo entero, más pequeño y en su marco
                body = f'<div style="{box}26px;left:86px;top:262px;width:368px;height:654px"><img id="m" style="width:368px;display:block"></div>'
            elif view == "shot":
                file, top, x, y = mark
                body = (f'<div style="{box}20px;left:16px;top:270px;width:508px;height:520px"><div id="z" style="transform-origin:{x * .94:.0f}px {(y - top) * .94:.0f}px">'
                        f'<img src="{(RESUMEN / (file + ".png")).as_uri()}" style="width:508px;display:block;margin-top:{-top * .94:.0f}px"></div>'
                        f'<div id="tap" style="position:absolute;left:{x * .94 - 26:.0f}px;top:{(y - top) * .94 - 26:.0f}px;width:52px;height:52px;border-radius:50%;background:#22E5FF55;border:2px solid #22E5FF;box-sizing:border-box"></div></div>')
            else:
                body = ('<img id="m" style="position:absolute;left:16px;top:280px;width:508px">'
                        # al acabar, la sesión ya en la web
                        f'<div id="up" style="{box}20px;left:16px;top:404px;width:508px;height:420px;opacity:0"><img src="{(RESUMEN / "abrir.png").as_uri()}" style="width:508px;display:block"></div>')
            f = Path(out) / f"{reel}_{i}.html"
            f.write_text(END % (fonts, "", '<div style="position:absolute;left:24px;right:24px;top:104px;height:146px;display:flex;align-items:flex-end;font-size:43px;line-height:1.06;text-wrap:balance">'
                                f"<div>{text}</div></div>{body}"), encoding="utf-8")
            pg = b.new_page(viewport={"width": 540, "height": 960}, device_scale_factor=2)
            pg.goto(f.as_uri())
            pg.wait_for_timeout(400)
            for k in ([n // 2] if look else range(n)):
                if view == "shot":                   # se acerca un poco y el dedo toca a mitad de la escena
                    u = k / n
                    tap = max(0, 1 - abs(u - .5) / .18)
                    pg.evaluate("([z, o, s]) => { document.querySelector('#z').style.transform = `scale(${z})`; const t = document.querySelector('#tap'); t.style.opacity = o; t.style.transform = `scale(${s})`; }",
                                [1 + .05 * u, tap, 1.5 - .5 * tap])
                else:
                    src = RESUMEN / f"f/{round(start * BAR * FPS) + k + 1:04d}.jpg" if view == "film" else BUILD / f"subida/{min(k, 95):03d}.png"
                    if view == "upload":
                        pg.evaluate("o => { document.querySelector('#up').style.opacity = o; }", min(1, max(0, (k - 66) / 8)))
                    pg.evaluate("async u => { const m = document.querySelector('#m'); m.src = u; await m.decode(); }", src.as_uri())
                pg.screenshot(path=name(0 if look else k), type="jpeg", quality=95)
        elif view == "gift":                        # la controladora que sale es la página de verdad; se abre en el segundo compás
            rig = BUILD / "regalo"
            rig.mkdir(exist_ok=True)
            pg = open_page(b, url, f"session-{STEMS[take][0]}", "DDJ-FLX4", VIEW["rig"])
            seek(pg, start * BAR)
            h = pg.evaluate(FIT)
            x, y = pg.evaluate("(() => { const r = document.querySelector('.w0').getBoundingClientRect(); return [r.x, r.y]; })()")
            pick = [round(n * q) for q in (0, .3, .55, .7, .95)] if look else range(n)
            for k in pick:
                seek(pg, start * BAR + k / FPS)
                pg.screenshot(path=str(rig / f"{k:04d}.jpg"), type="jpeg", quality=93, clip={"x": x, "y": y, "width": 508, "height": h})
            pg = b.new_page(viewport={"width": 1080, "height": 1920})
            pg.goto((HERE / "festive.html").as_uri() + "#regalo")
            pg.evaluate("l => ready(l)", logo(40))
            for k in pick:
                pg.evaluate("([k, t]) => draw(k, t)", [k, k / FPS])
                pg.screenshot(path=name(k), type="jpeg", quality=95)
        elif view in ("end", "app"):
            if view == "end":
                doc = END % (fonts, "display:flex;flex-direction:column;align-items:center;justify-content:center;gap:36px;text-align:center", f"{logo(150)}<div>{text}</div><small style='line-height:1.5'>{'App gratis para Windows<br>' if es else 'Free app for Windows<br>' if reel[:2] > '05' else ''}mixreplay.com</small>")
            else:
                img = (ROOT / f"marketing/academias/capturas/app_{'es' if es else 'en'}.png").as_uri()
                doc = END % (fonts, "", f'<div style="position:absolute;left:24px;right:24px;top:104px;height:146px;display:flex;align-items:flex-end;font-size:43px;line-height:1.06;text-wrap:balance"><div>{text}</div></div>'
                             f'<div style="position:absolute;left:16px;top:300px;width:506px;height:364px;border:1px solid #2B2B30;border-radius:12px;overflow:hidden"><img src="{img}" style="position:absolute;width:506px;top:-39px"></div>')
            f = Path(out) / f"{reel}_{i}.html"
            f.write_text(doc, encoding="utf-8")
            pg = b.new_page(viewport={"width": 540, "height": 960}, device_scale_factor=2)
            pg.goto(f.as_uri())
            pg.wait_for_timeout(300)
            pg.screenshot(path=name(0), type="jpeg", quality=95)
            for k in range(1, 1 if look else n):
                shutil.copyfile(name(0), name(k))
        else:
            wave_ = view == "wave"
            extra = ("#overview{display:block!important;width:508px!important;height:120px!important} #overview+div{display:block!important} #mixer{display:none!important} #detail{height:300px!important}" if wave_ else VIEW[view])
            pg = open_page(b, url, f"session-{STEMS[take][0]}", "DDJ-FLX4" if view.startswith("ddj") else "MixReplay", extra)
            pg.evaluate("t => { document.querySelector('#cap').innerHTML = `<div>${t}</div>`; }", text)
            if "<small>" in text and view != "rig":
                pg.add_style_tag(content=SMALL)
            if mark:                                # lo que dice la propia página, a la vista; en la mesa grande va en la fila de los avisos
                at, want, label, said = mark
                rows = pg.evaluate("[...document.querySelectorAll('#events tr')].map(r => r.innerText)")
                assert any(all(w in r for w in want.split("|")) for r in rows), (want, rows)
                pg.evaluate("([l, t, at]) => { document.body.insertAdjacentHTML('beforeend', `<div id=mark><b>${l}</b>${t}</div>`); "
                            "setInterval(() => { document.querySelector('#mark').style.display = window.__t >= at ? 'block' : 'none'; }, 5); }", [label, said, at * BAR])
                pg.add_style_tag(content="#mark i.no{color:#FF6B6E!important}")
            if view == "phone":
                pg.evaluate("document.body.insertAdjacentHTML('beforeend', '<div id=link>my set from Friday: mixreplay.com/s/…</div>')")
            if gear:
                for sel, want in (("#gearMixer", gear[1]), ("#gearPlayer", gear[0])):
                    if view != "rig" or sel == "#gearMixer":
                        pg.evaluate("([s, l]) => { const e = document.querySelector(s); e.value = [...e.options].find(o => o.textContent === l).value; e.dispatchEvent(new Event('change')); }", [sel, want])
                pg.wait_for_timeout(500)
                seek(pg, start * BAR)
                if view == "rig":
                    pg.add_style_tag(content="#cap{flex-direction:column;align-items:flex-start!important;justify-content:flex-end} #cap small{display:block;font:500 25px Geist;letter-spacing:0;color:#A6A6AE;margin-bottom:6px}")
                    pg.evaluate(FIT)
            if view == "ddjmix" and not mark:                    # la marca del bass swap, con lo que dice la propia página
                row = pg.evaluate("[...document.querySelectorAll('#events tr')].map(r => r.innerText).find(x => x.includes('Bass swap')) || ''")
                assert "on bar yes" in row and "on phrase yes" in row, row
                pg.evaluate("document.body.insertAdjacentHTML('beforeend', '<div id=mark><b>Bass swap</b>on bar <i>yes</i> · on phrase <i>yes</i></div>')")
                pg.evaluate("setInterval(() => { document.querySelector('#mark').style.display = window.__t >= 19.24 ? 'block' : 'none'; }, 5)")
            pg.wait_for_timeout(300)
            for k in ([n // 2] if look else range(n)):
                seek(pg, start * BAR + k / FPS)
                pg.screenshot(path=name(0 if look else k), type="jpeg", quality=94)
        b.close()


def sound(reel):
    """Lo que suena en cada escena, unido en el compás."""
    out = []
    runs = []                                     # los cortes de imagen sobre la misma toma no cortan el sonido
    for take, _, start, bars, *_ in REELS[reel]:
        if runs and runs[-1][0] == take and abs(runs[-1][1] + runs[-1][2] - start) < 1e-6:
            runs[-1][2] += bars
        else:
            runs.append([take, start, bars])
    for take, start, bars in runs:
        with wave.open(str(BUILD / f"{take}.wav")) as w:
            x = np.frombuffer(w.readframes(w.getnframes()), "<i2").reshape(-1, 2).astype(np.float32)
        a = round(start * BAR * SR)
        y = x[a:a + round(round(bars * BAR * FPS) / FPS * SR)].copy()
        y /= np.sqrt((y ** 2).mean()) / 5200                    # las dos tomas, igual de fuertes: que no gane una por volumen
        if REELS[reel][0][1] == "gift" and not out:             # dentro de la caja suena apagado
            f = np.fft.rfftfreq(len(y), 1 / SR)
            dull = np.fft.irfft(np.fft.rfft(y, axis=0) / np.sqrt(1 + (f / 260) ** 6)[:, None], len(y), axis=0)
            k = np.clip((np.arange(len(y)) / SR - BAR) / .02 + 1, 0, 1)[:, None]
            y = (dull * .8 * (1 - k) + y * k).astype(np.float32)
        y[:220] *= np.linspace(0, 1, 220)[:, None]
        y[-220:] *= np.linspace(1, 0, 220)[:, None]
        out.append(y)
    y = np.concatenate(out)
    y[-SR:] *= np.linspace(1, 0, SR)[:, None]
    y = np.tanh(y / 32768 * 1.1) * 32768 / max(1, np.abs(np.tanh(y / 32768 * 1.1)).max() / .89)
    with wave.open(str(BUILD / f"{reel}.wav"), "wb") as w:
        w.setnchannels(2), w.setsampwidth(2), w.setframerate(SR)
        w.writeframes(y.clip(-32767, 32767).astype("<i2").tobytes())


def main():
    from page import ReviewServer
    look = "--look" in sys.argv
    pick = [r for r in REELS if not (a := [x for x in sys.argv[1:] if x[0] != "-"]) or r[:2] in a]
    DEST.mkdir(exist_ok=True)
    out = BUILD / ("frames_" + "_".join(r[:2] for r in pick))      # así se pueden hacer varios a la vez
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir()
    if any(r[:2] == "11" for r in pick):              # fotogramas y sonido del resumen que ha hecho la web
        (RESUMEN / "f").mkdir(exist_ok=True)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(RESUMEN / "resumen.mp4"), "-t", "18", "-vf", "scale=736:-1", "-q:v", "2", str(RESUMEN / "f/%04d.jpg"),
                        "-vn", "-ar", str(SR), "-ac", "2", str(BUILD / "resumen.wav")], check=True)
    srv = {lang: ReviewServer(OUT, port=0, language=lang) for lang in ("en", "es")}
    for s in srv.values():
        s.start()
    with ProcessPoolExecutor(8) as ex:
        for j in [ex.submit(scene, r, i, srv["es" if r in SPANISH else "en"].url, str(out), look) for r in pick for i in range(len(REELS[r]))]:
            j.result()
    for s in srv.values():
        s.stop()
    for r in pick:
        fs = sorted(out.glob(f"{r}_*.jpg"))
        if look:
            args = sum((["-i", str(f)] for f in fs), [])
            subprocess.run(["ffmpeg", "-v", "error", "-y", *args, "-filter_complex", f"hstack={len(fs)},scale=1600:-1", str(BUILD / f"look_{r}.png")], check=True)
            continue
        sound(r)
        (out / f"{r}.txt").write_text("".join(f"file '{f.as_posix()}'\nduration {1 / FPS}\n" for f in fs))
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-r", str(FPS), "-f", "concat", "-safe", "0", "-i", str(out / f"{r}.txt"), "-i", str(BUILD / f"{r}.wav"), "-vf", f"fps={FPS},format=yuv420p",
                        "-c:v", "libx264", "-crf", "19", "-maxrate", "4M", "-bufsize", "8M", "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", str(DEST / f"{r}.mp4")], check=True)
        shutil.copyfile(fs[20], DEST / f"{r}_portada.jpg")
        print(r, len(fs) / FPS, "s", round((DEST / f"{r}.mp4").stat().st_size / 1e6, 1), "MB")


if __name__ == "__main__":
    main()
