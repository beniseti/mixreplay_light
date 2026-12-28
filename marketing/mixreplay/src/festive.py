"""Las historias de Nochevieja, Año Nuevo y Reyes (vídeo de 1080 × 1920, en inglés, sin estrobos).

  python marketing/mixreplay/src/festive.py [nye newyear kings] [--look]      → ../historias/*.mp4

La controladora es la página de verdad con la mezcla de demo_mix.py; el dibujo de cada fecha está en festive.html.
--look deja solo una hoja con varios instantes en build/.
"""
import shutil
import subprocess
import sys
import wave
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import numpy as np  # noqa: E402
from reels import BUILD, FIT, FPS, SR, VIEW  # noqa: E402
from demo_mix import BAR, OUT, STEMS  # noqa: E402
from page import ROOT, ReviewServer, logo, open_page, seek  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

FROM = 6                                   # el compás de la mezcla en el que empieza todo
BARS = 9                                   # 14,4 s: una historia corta el vídeo a los 15 en algunas cuentas
OPEN = {"nye": 5, "newyear": 0, "kings": 2}   # compás en el que la música se abre (hasta ahí, apagada)
N = round(BARS * BAR * FPS)


def capture(b, url, rig):
    """La controladora y las ondas, fotograma a fotograma (una vez; se guardan en build/rig)."""
    if len(list(rig.glob("*.jpg"))) == 2 * N:
        return
    shutil.rmtree(rig, ignore_errors=True)
    rig.mkdir(parents=True)
    name = f"session-{STEMS['clean'][0]}"
    pg = open_page(b, url, name, "DDJ-FLX4", VIEW["rig"])
    seek(pg, FROM * BAR)
    h = pg.evaluate(FIT)
    box = pg.evaluate("(() => { const r = document.querySelector('.w0').getBoundingClientRect(); return [r.x, r.y]; })()")
    wv = open_page(b, url, name, extra="#detail{height:300px!important} #mixer{display:none!important}")
    for k in range(N):
        for p, tag, clip in ((pg, "c", (box[0], box[1], 508, h)), (wv, "w", (16, 262, 508, 300))):
            seek(p, FROM * BAR + k / FPS)
            p.screenshot(path=str(rig / f"{tag}{k:04d}.jpg"), type="jpeg", quality=93, clip=dict(zip(("x", "y", "width", "height"), clip)))
    pg.close()
    wv.close()


def sound(key):
    with wave.open(str(BUILD / "clean.wav")) as w:
        x = np.frombuffer(w.readframes(w.getnframes()), "<i2").reshape(-1, 2).astype(np.float64)
    a = round(FROM * BAR * SR)
    y = x[a:a + round(N / FPS * SR)].copy()
    y /= np.sqrt((y ** 2).mean()) / 5200
    f = np.fft.rfftfreq(len(y), 1 / SR)
    dull = np.fft.irfft(np.fft.rfft(y, axis=0) / np.sqrt(1 + (f / 260) ** 6)[:, None], len(y), axis=0)
    t = np.arange(len(y)) / SR
    k = np.clip((t - OPEN[key] * BAR) / .02 + 1, 0, 1)[:, None] if OPEN[key] else 1
    y = dull * .8 * (1 - k) + y * k
    y[-SR:] *= np.linspace(1, 0, SR)[:, None]
    y = np.tanh(y / 32768 * 1.1)
    y *= .89 / max(.89, np.abs(y).max())
    with wave.open(str(BUILD / f"{key}.wav"), "wb") as w:
        w.setnchannels(2), w.setsampwidth(2), w.setframerate(SR)
        w.writeframes((y * 32767).astype("<i2").tobytes())


def main():
    look = "--look" in sys.argv
    keys = [a for a in sys.argv[1:] if a[0] != "-"] or list(OPEN)
    dest, rig = HERE.parent / "historias", BUILD / "rig"
    srv = ReviewServer(OUT, port=0, language="en")
    srv.start()
    with sync_playwright() as p:
        b = p.chromium.launch(channel="chrome")
        capture(b, srv.url, rig)
        srv.stop()
        for key in keys:
            out = BUILD / f"frames_{key}"
            shutil.rmtree(out, ignore_errors=True)
            out.mkdir(parents=True)
            pg = b.new_page(viewport={"width": 1080, "height": 1920})
            pg.goto((HERE / "festive.html").as_uri() + f"#{key}")
            pg.evaluate("([l, n]) => ready(l, n)", [logo(40), N])
            at = [round(N * (i + .5) / 9) for i in range(9)] if look else range(N)
            for i, k in enumerate(at):
                pg.evaluate("([k, t]) => draw(k, t)", [k, k / FPS])
                pg.screenshot(path=str(out / f"{i:04d}.jpg"), type="jpeg", quality=95)
            pg.close()
            if look:
                subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(out / "%04d.jpg"), "-vf", "scale=360:-1,tile=5x2", "-frames:v", "1", str(BUILD / f"look_{key}.png")], check=True)
                continue
            sound(key)
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-r", str(FPS), "-i", str(out / "%04d.jpg"), "-i", str(BUILD / f"{key}.wav"), "-vf", "format=yuv420p", "-c:v", "libx264", "-crf", "19",
                            "-maxrate", "4M", "-bufsize", "8M", "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", str(dest / f"{key}.mp4")], check=True)
            print(key, N / FPS, "s", round((dest / f"{key}.mp4").stat().st_size / 1e6, 1), "MB")
        b.close()


if __name__ == "__main__":
    main()
