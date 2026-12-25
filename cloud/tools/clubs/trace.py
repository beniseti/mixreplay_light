"""Vídeo de «Mixlight para clubs»: las cinco fases en un club, con el trazador de rayos de la guía de montaje.

  python cloud/tools/clubs/trace.py --check                 una prueba rápida de cada plano → build/check.jpg
  python cloud/tools/clubs/trace.py [plano…]                dibuja los planos (GPU, sin prisa) en build/hdr
  python cloud/tools/clubs/cut.py                           los une: clubs.mp4 y clubs.jpg

Hace falta Chrome, playwright, numpy, scipy, opencv y Pillow, y las piezas en stl_luces/ (fuera de git).
"""
import http.server, os, sys, threading, time
from pathlib import Path
import numpy as np

HERE = Path(__file__).resolve().parent; ROOT = HERE.parents[2]; HDR = HERE / "build" / "hdr"; HDR.mkdir(parents=True, exist_ok=True)


class Handler(http.server.SimpleHTTPRequestHandler):
    def translate_path(self, p):
        p = p.split("?")[0]
        for a, b in (("/web/", ROOT / "src/rkbx_lights/web"), ("/stl/", ROOT / "stl_luces/modulos_led_15cm"), ("/", HERE)):
            if p.startswith(a): return str(b / p[len(a):])

    def do_POST(self):
        (HDR / (os.path.basename(self.path) + ".f32")).write_bytes(self.rfile.read(int(self.headers["Content-Length"]))); self.send_response(200); self.end_headers()

    def log_message(self, *a): pass


Handler.extensions_map[".js"] = "text/javascript"


def serve():
    s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler); threading.Thread(target=s.serve_forever, daemon=True).start(); return s.server_address[1]


def load(name, w, h, clean=True):
    from scipy.ndimage import rank_filter
    a = np.fromfile(HDR / f"{name}.f32", np.float32).reshape(h, w, 3)
    if clean:                                                             # puntos sueltos de ruido, fuera
        l = a.max(2); q = rank_filter(l, -3, (3, 3)); k = np.where(l > q * 1.5 + .01, q / np.maximum(l, 1e-6), 1); a = a * k[..., None]   # solo sueltos: una raya fina tiene vecinos
    return a


A = np.array([[.842479062253094, .0784335999999992, .0792237451477643], [.0423282422610123, .878468636469772, .0791661274605434], [.0423756549057051, .0784336, .879142973793104]], np.float32)
AI = np.linalg.inv(A).astype(np.float32)


def tone(x, exp=1., bloom=0.):                                            # AgX aproximado, como en la guía
    import cv2
    h, w = x.shape[:2]; x = x.astype(np.float32) * exp
    if bloom:
        k = np.minimum(x, 40); g = 0
        for s, v in ((3, .5), (12, .3), (45, .2)):
            f = 1 if s < 6 else 4; q = cv2.resize(k, (w // f, h // f), interpolation=cv2.INTER_AREA); g = g + cv2.resize(cv2.GaussianBlur(q, (0, 0), s * w / 1920 / f), (w, h)) * v
        x = x * (1 - bloom) + g * bloom
    v = (np.clip(np.log2(np.maximum(x @ A.T, 1e-10)), -12.47393, 4.026069) + 12.47393) / 16.5; v2 = v * v; v4 = v2 * v2
    v = np.maximum(15.5 * v4 * v2 - 40.14 * v4 * v + 31.96 * v4 - 6.868 * v2 * v + .4298 * v2 + .1191 * v - .00232, 0)
    lum = (v @ np.array([.2126, .7152, .0722], np.float32))[..., None] ** 1.12; v = lum + 1.3 * (v ** 1.12 - lum)
    return (np.clip(np.nan_to_num(np.clip(v, 0, None) @ AI.T), 0, 1) * 255 + .5).astype(np.uint8)


class Page:
    def __enter__(self):
        from playwright.sync_api import sync_playwright
        self.pw = sync_playwright().start(); self.b = self.pw.chromium.launch(channel="chrome", args=["--use-angle=d3d11", "--ignore-gpu-blocklist"]); g = self.g = self.b.new_page()
        g.on("console", lambda m: "404" in m.text or print("  js:", m.text[:300])); g.on("pageerror", lambda e: print("  ERR", str(e)[:600])); g.set_default_timeout(240000)
        g.goto(f"http://127.0.0.1:{serve()}/page.html?modelos=detalle"); g.wait_for_function("document.title=='ready'", timeout=60000)
        if (HERE / "build/laptop.png").exists(): g.evaluate("setScreen('/build/laptop.png')")
        self.info = g.evaluate("info()"); return self

    def shot(self, n, t, layer, spp, name, k=1): return self.g.evaluate("a=>shot(...a)", [n, t, layer, spp, name, k])
    def __exit__(self, *a): self.b.close(); self.pw.stop()


SPP = {"analysis": 300, "design": 36, "mount": 64, "close": 90, "wide": 320, "hero": 320, "dj": 320}; FPS = 25

if __name__ == "__main__":
    if "--check" in sys.argv:
        from PIL import Image
        jobs = [("analysis", 0, "on"), ("design", 1.6, None), ("design", 5, None), ("mount", 0.1, None), ("mount", 4, None), ("mount", 1.9, None), ("close", 0.7, None), ("close", 2.6, None), ("wide", 0, None), ("hero", 0, None), ("dj", 0, None)]
        pick = sys.argv[sys.argv.index("--check") + 1:]; jobs = [j for j in jobs if not pick or j[0] in pick or f"{j[0]}@{j[1]}" in pick]
        with Page() as p:
            for n, t, l in jobs:                                          # cada plano, a su archivo: si se corta, queda lo hecho
                print(n, t, p.shot(n, t, l, 40, f"chk_{n}", 800 / p.info[n]["size"][0]), flush=True)
                Image.fromarray(tone(load(f"chk_{n}", 800, 450), 1.25, .06)).save(HERE / f"build/chk_{n}_{t}.jpg", quality=92)
    else:
        with Page() as p:
            for n in sys.argv[1:] or p.info:
                q, t0 = p.info[n], time.time()
                if q.get("layers"):
                    for l in q["layers"]: p.shot(n, 0, l, SPP[n], f"{n}_{l}")
                else:
                    for i in range(round(q["to"] * FPS) + 1):
                        f = f"{n}_{i:04d}"
                        if not (HDR / f"{f}.f32").exists(): p.shot(n, i / FPS, None, SPP[n], f)
                print(n, round(time.time() - t0), "s", flush=True)
