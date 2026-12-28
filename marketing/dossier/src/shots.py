"""Capturas para el dossier de prensa y las imágenes de Instagram: la página de revisión con una mezcla real.

La sesión es una grabación del histórico de este PC (los primeros 20 minutos), con la página del propio programa.
Uso (desde la raíz del proyecto): .venv/Scripts/python.exe marketing/dossier/src/shots.py es|en
"""
import json
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))

from playwright.sync_api import sync_playwright  # noqa: E402
from rkbx_practice.review.server import ReviewServer  # noqa: E402

OUT = ROOT / "marketing/dossier/capturas"
STEM = "session-20261211-123838"
SECONDS = 1190
LANG = sys.argv[1] if len(sys.argv) > 1 else "en"


def session_dir() -> Path:
    """Copia de la sesión con nombre de ejemplo, cortada donde acaba lo que se enseña."""
    tmp = Path(tempfile.mkdtemp())
    d = json.loads((ROOT / f"history/{STEM}.json").read_text(encoding="utf-8"))
    end = datetime.fromisoformat(d["audio"]["started_at"]) + timedelta(seconds=SECONDS - 30)
    for k in ("tracks", "transitions", "fader_cuts", "bass_swaps", "loops", "beat_fx", "color_fx"):
        d[k] = [x for x in d.get(k) or [] if datetime.fromisoformat(x.get("at") or x.get("start")) < end]
    d["tracklist"] = [x for x in d["tracklist"] if x.get("t", x.get("time_s", 0)) < SECONDS - 30]
    d |= {"name": {"es": "Sesión del viernes", "en": "Friday set"}[LANG], "source": None}
    d["audio"] |= {"duration_s": SECONDS, "device": None}
    (tmp / f"{STEM}.json").write_text(json.dumps(d), encoding="utf-8")
    subprocess.run(["ffmpeg", "-v", "error", "-i", str(ROOT / f"history/{STEM}.flac"), "-t", str(SECONDS), "-compression_level", "0", str(tmp / f"{STEM}.flac")],
                   check=True)
    for ext in ("peaks", "mix.json"):
        shutil.copy(ROOT / f"history/{STEM}.{ext}", tmp)
    peaks = tmp / f"{STEM}.peaks"
    peaks.write_bytes(peaks.read_bytes()[:int(SECONDS * d["audio"]["peaks_per_s"])])
    return tmp


def at(pg, sec):
    pg.evaluate("""async s => { const a = document.querySelector("audio"); a.muted = true; await a.play();
        a.currentTime = s; await new Promise(r => a.addEventListener("seeked", r, {once: true})); a.pause(); }""", sec)
    pg.wait_for_timeout(1000)


def main():
    srv = ReviewServer(session_dir(), port=0, language=LANG)
    srv.start()
    with sync_playwright() as p:
        b = p.chromium.launch(channel="chrome")
        errs = []

        def page(w, h, scale):
            pg = b.new_context(viewport={"width": w, "height": h}, device_scale_factor=scale, locale={"es": "es-ES", "en": "en-GB"}[LANG]).new_page()
            pg.on("pageerror", lambda e: errs.append(str(e)))
            pg.goto(srv.url)
            pg.wait_for_selector("#mixer:not([hidden])")
            pg.wait_for_timeout(1500)
            return pg

        pg = page(1440, 900, 2)
        at(pg, 90.2)
        pg.screenshot(path=str(OUT / f"revision_{LANG}.png"))
        for name, player, mixer in (("controladora", None, "DDJ-FLX4"), ("cabina", "CDJ-3000", "DJM-A9")):
            opts = pg.evaluate("[...document.querySelectorAll('#gearPlayer option, #gearMixer option')].map(o => o.textContent)")
            pick = lambda x: next(o for o in opts if x in o)  # noqa: E731, B023
            pg.select_option("#gearMixer", label=pick(mixer))
            if player:
                pg.select_option("#gearPlayer", label=pick(player))
            pg.wait_for_timeout(600)
            pg.screenshot(path=str(OUT / f"{name}_{LANG}.png"))
        pg.click("#sumOpen")
        pg.wait_for_selector("#sumMake:not([disabled])", timeout=60000)
        pg.wait_for_timeout(2500)
        pg.screenshot(path=str(OUT / f"resumen_{LANG}.png"))
        m = page(390, 800, 3)
        at(m, 90.2)
        m.screenshot(path=str(OUT / f"movil_{LANG}.png"))
        print("errores:", errs)
        b.close()
    srv.stop()


if __name__ == "__main__":
    main()
