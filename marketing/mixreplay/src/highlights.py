"""El resumen en vídeo de la sesión de demo_mix.py, hecho por la propia página («Crear resumen»), y las pantallas de cómo se hace.

  python marketing/mixreplay/src/highlights.py   → build/resumen/{resumen.mp4, abrir.png, editar.png, listo.png}

Lo usan los reels 11 y 12. Hace falta Chrome (codifica el vídeo el navegador, como a cualquier usuario).
"""
import base64
import io
import sys
import wave
from pathlib import Path
from urllib.parse import parse_qs, urlparse

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from demo_mix import BUILD, OUT, STEMS  # noqa: E402

DEST = BUILD / "resumen"


def clip(route):
    """El trozo de sonido que pide la página, sacado del WAV de la mezcla (así no hace falta soundfile)."""
    q = {k: float(v[0]) for k, v in parse_qs(urlparse(route.request.url).query).items()}
    buf = io.BytesIO()
    with wave.open(str(BUILD / "set.wav")) as r, wave.open(buf, "wb") as w:
        w.setparams(r.getparams())
        r.setpos(min(r.getnframes(), int(q["start"] * r.getframerate())))
        w.writeframes(r.readframes(int(q["length"] * r.getframerate())))
    route.fulfill(body=buf.getvalue(), content_type="audio/wav")


def main():
    from page import ReviewServer
    from playwright.sync_api import sync_playwright
    DEST.mkdir(parents=True, exist_ok=True)
    srv = ReviewServer(OUT, port=0, language="en")
    srv.start()
    with sync_playwright() as p:
        b = p.chromium.launch(channel="chrome")
        pg = b.new_page(viewport={"width": 540, "height": 960}, device_scale_factor=2)
        pg.route("**/clip/**", clip)
        pg.goto(f"{srv.url}?s=session-{STEMS['set'][0]}")
        pg.wait_for_selector("#mixer:not([hidden])")
        pg.wait_for_timeout(1200)
        pg.screenshot(path=str(DEST / "abrir.png"))
        pg.click("#sumOpen")
        pg.wait_for_selector("#sumMake:not([disabled])", timeout=20000)
        pg.check("input[name=sumLen][value='30']", timeout=5000)
        pg.select_option("#sumMixer", label="DJM-A9")
        pg.select_option("#sumPlayer", label="CDJ-3000")
        pg.wait_for_timeout(1500)
        pg.wait_for_selector("#sumMake:not([disabled])", timeout=20000)
        pg.screenshot(path=str(DEST / "editar.png"))
        pg.click("#sumMake")
        pg.wait_for_selector("#sumDone:not([hidden])", timeout=100000)
        pg.wait_for_timeout(600)
        pg.screenshot(path=str(DEST / "listo.png"))
        data = pg.evaluate("""async () => { const r = await fetch(document.querySelector('#sumVideo').src), b = new Uint8Array(await r.arrayBuffer());
            let s = ''; for (let i = 0; i < b.length; i += 32768) s += String.fromCharCode(...b.subarray(i, i + 32768)); return btoa(s); }""")
        (DEST / "resumen.mp4").write_bytes(base64.b64decode(data))
        print(pg.inner_text("#sumSize"))
        b.close()
    srv.stop()


if __name__ == "__main__":
    main()
