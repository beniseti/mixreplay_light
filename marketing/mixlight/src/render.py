r"""Graba los reels (1080 × 1920, 30 fps, con audio) y sus portadas.

    python marketing\mixlight\src\render.py                 todos, tres a la vez
    python marketing\mixlight\src\render.py 04_blackout     solo uno
    python marketing\mixlight\src\render.py --check         tres fotogramas de cada uno en build/check
    python marketing\mixlight\src\render.py --covers        las portadas

Necesita playwright (con su Chromium), numpy y ffmpeg. Antes: make_tracks.py.
"""
from __future__ import annotations

import functools
import http.server
import json
import subprocess
import sys
import threading
import wave
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
OUT = HERE.parent / "reels"
WEB = HERE.parents[2] / "src" / "rkbx_lights" / "web"
FPS, SIZE = 30, (1080, 1920)
sys.path.insert(0, str(HERE))
from reels import REELS, URL  # noqa: E402

# La escena 3D es la de la web, sin tocarla: solo se le añade, al servirla, una cámara que se mueve sola.
PATCH = [("    canvas,\n    dispose() {", """    canvas,
    pause: (v) => { o.paused = v; },
    cam: (p, t, fov) => {
      if (controls) { controls.dispose(); controls = null; }
      persp.fov = fov; persp.position.set(...p); persp.up.set(0, 1, 0); persp.lookAt(...t); persp.updateProjectionMatrix();
    },
    dispose() {"""),
         ("    raf = requestAnimationFrame(frame);\n    if (controls)", "    raf = requestAnimationFrame(frame);\n    if (o.paused) return;\n    if (controls)"),
         # las luces, por delante del perfil (de frente las tapaba) y sin la flecha del cable de datos
         ("pos[k * 3 + 2] = l.pos.z;", "pos[k * 3 + 2] = l.pos.z + 0.03;"),
         ("        stripGroup.add(cone);\n", "")]
CLOCK = "window.__now=1e6;window.__raf=[];performance.now=()=>window.__now;window.requestAnimationFrame=f=>window.__raf.push(f);window.cancelAnimationFrame=()=>{};"


class Handler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass

    def do_GET(self):
        path = self.path.split("?")[0]
        f = (WEB / path[5:]) if path.startswith("/web/") else HERE / path.lstrip("/")
        if not f.is_file():
            return self.send_error(404)
        body = f.read_bytes()
        if f.name == "stage3d.js":
            text = body.decode("utf-8").replace("\r\n", "\n")
            for a, b in PATCH:
                assert text.count(a) == 1, "stage3d.js ha cambiado: revisa PATCH en render.py"
                text = text.replace(a, b)
            body = text.encode("utf-8")
        kind = {".js": "text/javascript", ".html": "text/html", ".css": "text/css", ".json": "application/json", ".svg": "image/svg+xml"}
        self.send_response(200)
        self.send_header("Content-Type", kind.get(f.suffix, "application/octet-stream"))
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def serve():
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return f"http://127.0.0.1:{srv.server_port}/scene.html"


def resolve(reel, cover=False):
    """Los textos llevan su sitio como «beat-trozo»; aquí pasan a segundos del vídeo."""
    bpm = json.loads((HERE / "build" / f"{reel['track']}.json").read_text(encoding="utf-8"))["bpm"]
    starts, t = [], 0.0
    for s in reel["segments"]:
        starts.append(t); t += (s["beats"][1] - s["beats"][0]) * 60 / bpm

    def sec(v):
        if v == "0": return 0.0
        if "-" not in v: return starts[int(v)]
        beat, k = v.split("-"); k = int(k)
        return starts[k] + (float(beat) - reel["segments"][k]["beats"][0]) * 60 / bpm
    out = dict(reel)
    out["texts"] = [{"at": [sec(a), sec(b)], "y": y, "text": x, "cls": c} for a, b, y, x, c in reel["texts"]]
    if reel.get("key"):
        sys.path.insert(0, str(HERE.parents[2] / "src"))
        from rkbx_lights.palette import palette_for
        base = "7A" if reel["track"] == "warehouse" else "8A"          # la de make_tracks.py
        out["colors"] = dict(zip(palette_for(base).values(), palette_for(reel["key"]).values()))
    if cover:
        at, text = reel["cover"]
        return {**out, "coverText": text, "map": None, "card": None}, sec(at), bpm
    out["card"] = sec(reel["card"]) if reel.get("card") else None
    out.setdefault("url", URL)
    return out, t, bpm


def audio(name, reel, bpm):
    with wave.open(str(HERE / "build" / f"{reel['track']}.wav")) as w:
        sr = w.getframerate(); x = np.frombuffer(w.readframes(w.getnframes()), "<i2").reshape(-1, 2).astype(np.float32)
    parts = []
    for s in reel["segments"]:
        a, b = (int(round((v - 1) * 60 / bpm * sr)) for v in s["beats"])
        p = x[a:b].copy(); f = 200                          # sin chasquidos en los cortes
        p[:f] *= np.linspace(0, 1, f)[:, None]; p[-f:] *= np.linspace(1, 0, f)[:, None]
        parts.append(p)
    y = np.concatenate(parts); n = int(1.2 * sr); y[-n:] *= np.linspace(1, 0, n)[:, None]
    y *= 0.68                                               # ~ -14 LUFS, el volumen al que lo deja Instagram
    out = HERE / "build" / f"{name}.wav"
    with wave.open(str(out), "wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(sr); w.writeframes(y.astype("<i2").tobytes())
    return out


def open_page(pw, size):
    b = pw.chromium.launch(args=["--use-angle=d3d11", "--enable-gpu", "--ignore-gpu-blocklist"])
    p = b.new_page(viewport={"width": size[0], "height": size[1]})
    p.on("pageerror", lambda e: print("ERROR", e)); p.on("console", lambda m: m.type == "error" and print("CONSOLA", m.text))
    p.add_init_script(CLOCK)
    p.goto(serve()); p.wait_for_function("window.ready === true", polling=50)
    return b, p


def render(name, check=False):
    from playwright.sync_api import sync_playwright
    reel, dur, bpm = resolve(REELS[name])
    with sync_playwright() as pw:
        b, p = open_page(pw, SIZE)
        p.evaluate("r => setup(r)", reel)
        if check:
            d = HERE / "build" / "check"; d.mkdir(parents=True, exist_ok=True)
            shots = [min(dur - .05, v) for v in sorted({0.4, *[x["at"][0] + 0.35 for x in reel["texts"]], dur - 0.3})]
            step, k = 1 / FPS, 0
            for f in range(int(dur * FPS)):
                t = f * step
                if k < len(shots) and t >= shots[k]:
                    p.evaluate("t => frame(t)", t); p.screenshot(path=str(d / f"{name}_{k}.jpg"), type="jpeg", quality=80); k += 1
                elif f % 3 == 0:
                    p.evaluate("t => frame(t)", t)
            b.close(); return f"{name}: {dur:.1f} s"
        wav = audio(name, reel, bpm); OUT.mkdir(exist_ok=True)
        ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "image2pipe", "-c:v", "mjpeg", "-framerate", str(FPS), "-i", "-",
                               "-i", str(wav), "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p", "-maxrate", "9M", "-bufsize", "18M",
                               "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", "-shortest", str(OUT / f"{name}.mp4")], stdin=subprocess.PIPE)
        for f in range(int(dur * FPS)):
            p.evaluate("t => frame(t)", f / FPS)
            ff.stdin.write(p.screenshot(type="jpeg", quality=93))
        ff.stdin.close(); ff.wait(); b.close()
    return f"{name}: {dur:.1f} s"


def cover(name):
    """Portada (1080 × 1920; lo importante cabe en el recorte 3:4 de la cuadrícula del perfil)."""
    from playwright.sync_api import sync_playwright
    reel, at, _ = resolve(REELS[name], cover=True)
    with sync_playwright() as pw:
        b, p = open_page(pw, SIZE)
        p.evaluate("r => setup(r)", reel)
        p.evaluate("([a, n]) => { for (let i = 0; i <= n; i++) frame(a * i / n); }", [at, int(at * 15)])
        p.screenshot(path=str(OUT / f"{name}_portada.jpg"), type="jpeg", quality=92)
        b.close()
    return f"{name}: portada"


if __name__ == "__main__":
    args = sys.argv[1:]
    check = "--check" in args
    job = cover if "--covers" in args else functools.partial(render, check=check)
    names = [a for a in args if not a.startswith("--")] or list(REELS)
    with ProcessPoolExecutor(3) as ex:
        for r in ex.map(job, names):
            print(r, flush=True)
