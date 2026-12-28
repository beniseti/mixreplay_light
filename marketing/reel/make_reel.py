"""Reel de MixReplay (1080 × 1920, 15 s, sin sonido), en inglés, con la página de revisión en marcha.

Uso (desde la raíz del proyecto): python marketing/reel/make_reel.py
Dibuja cada fotograma con la página de verdad y una mezcla del histórico de este PC, con el reloj puesto a mano. Va sin
sonido: la música se pone en Instagram. Necesita ffmpeg.
"""
import subprocess
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "marketing/dossier/src"), str(ROOT / "marketing/instagram")]
sys.argv[1:] = ["en"]
FPS = 30
# (segundos, desde qué segundo de la sesión, mesa, texto)
SCENES = ((5, 84.5, "", "Upload your DJ set"), (4, 341.0, "DDJ-FLX4", "See every move on your own gear"),
          (3.5, 440.0, "zoom", "Every transition and bass swap, marked"), (2.5, 0, "end", ""))


def scene(i, srv_url, out):
    from playwright.sync_api import sync_playwright
    from render import CSS, logo
    dur, start, mode, text = SCENES[i]
    n = round(dur * FPS)
    font = CSS.split("*{")[0]
    with sync_playwright() as p:
        b = p.chromium.launch(channel="chrome")
        pg = b.new_page(viewport={"width": 540, "height": 960}, device_scale_factor=2)
        if mode == "end":
            end = Path(out) / "end.html"
            end.write_text(f"<!doctype html><meta charset=utf-8><style>{font}.logo{{display:inline-flex;align-items:center}}.logo i{{display:block}}body{{margin:0;height:960px;background:#0D0D0F;color:#F2F2F4;"
                           f"font:500 46px/1.1 Geist;letter-spacing:-.03em;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:34px;text-align:center}}"
                           f"small{{font:26px Geist;letter-spacing:0;color:#C8C8CE}}</style>{logo(150)}<div>Watch every mix<br>as it plays</div><small>mixreplay.com</small>", encoding="utf-8")
            pg.goto(end.as_uri())
            pg.wait_for_timeout(300)
            pg.screenshot(path=f"{out}/{i}_0000.jpg", type="jpeg", quality=95)
            for f in range(1, n):
                (Path(out) / f"{i}_{f:04d}.jpg").write_bytes((Path(out) / f"{i}_0000.jpg").read_bytes())
            b.close()
            return
        pg.add_init_script("""window.__t = 0; const d = Object.getOwnPropertyDescriptor(HTMLMediaElement.prototype, 'currentTime');
            Object.defineProperty(HTMLMediaElement.prototype, 'currentTime', {get() { return window.__t; }, set(v) { d.set.call(this, v); }});
            Object.defineProperty(HTMLMediaElement.prototype, 'paused', {get() { return false; }});""")
        pg.goto(srv_url)
        pg.wait_for_selector("#mixer:not([hidden])")
        pg.wait_for_timeout(800)
        if mode.startswith("DDJ"):
            pg.select_option("#gearMixer", label=mode)
        pg.evaluate(f"window.__t = {start}")
        # fuera lo que no se enseña: solo la onda o la mesa, debajo del texto
        pg.add_style_tag(content=font + """body{overflow:hidden!important;background:#0D0D0F!important}
            #cap{position:fixed;inset:0 0 auto 0;height:300px;background:#0D0D0F;z-index:99;color:#F2F2F4;font:500 46px/1.08 Geist;letter-spacing:-.03em;
                 padding:118px 36px 0;box-sizing:border-box;text-wrap:balance}
            #low{position:fixed;inset:auto 0 0 0;height:90px;background:#0D0D0F;z-index:99}""")
        target = "#mixer" if mode.startswith("DDJ") else "#player canvas"
        pg.evaluate("""([sel, text]) => { document.body.insertAdjacentHTML('beforeend', `<div id="cap">${text}</div><div id="low"></div>`);
            document.body.style.paddingBottom = '900px'; const y = document.querySelector(sel).getBoundingClientRect().top + scrollY; scrollTo(0, y - 312); }""", [target, text])
        pg.wait_for_timeout(500)
        for f in range(n):
            pg.evaluate("t => new Promise(r => { window.__t = t; requestAnimationFrame(() => requestAnimationFrame(r)); })", start + f / FPS)
            pg.screenshot(path=f"{out}/{i}_{f:04d}.jpg", type="jpeg", quality=93)
        b.close()


def main():
    import shots
    srv = shots.ReviewServer(shots.session_dir(), port=0, language="en")
    srv.start()
    out = tempfile.mkdtemp()
    with ProcessPoolExecutor(4) as ex:
        for r in [ex.submit(scene, i, srv.url, out) for i in range(len(SCENES))]:
            r.result()
    frames = sorted(Path(out).glob("*.jpg"))
    (Path(out) / "l.txt").write_text("".join(f"file '{f.as_posix()}'\nduration {1 / FPS}\n" for f in frames))
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", f"{out}/l.txt", "-vf", f"fps={FPS},format=yuv420p", "-c:v", "libx264", "-crf", "17",
                    "-movflags", "+faststart", str(ROOT / "marketing/reel/reel.mp4")], check=True)
    print(len(frames), "fotogramas")


if __name__ == "__main__":
    main()
