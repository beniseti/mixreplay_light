"""Vídeo de la cabina, 3/4: dibuja las capas de luz con el trazador de rayos (GPU). Lo que ya está en build/hdr no se repite.

  python marketing/mixlight/src/cabina/trace.py
"""
import http.server, json, sys, threading, time
from pathlib import Path
import numpy as np

HERE = Path(__file__).resolve().parent; ROOT = HERE.parents[3]; B = HERE / "build"; HDR = B / "hdr"; HDR.mkdir(parents=True, exist_ok=True)
SIZE = json.loads((B / "gear.json").read_text())["EYE"]["size"]


class Handler(http.server.SimpleHTTPRequestHandler):
    def translate_path(self, p):
        p = p.split("?")[0]
        for a, b in (("/web/", ROOT / "src/rkbx_lights/web"), ("/clubs/", ROOT / "cloud/tools/clubs"), ("/", HERE)):
            if p.startswith(a): return str(b / p[len(a):])

    def end_headers(self): self.send_header("Cache-Control", "no-store"); super().end_headers()

    def do_POST(self):
        d = np.frombuffer(self.rfile.read(int(self.headers["Content-Length"])), np.float32); np.save(HDR / Path(self.path).name, np.minimum(d, 6e4).astype(np.float16)); self.send_response(200); self.end_headers()

    def log_message(self, *a): pass


Handler.extensions_map[".js"] = "text/javascript"


class Page:
    def __enter__(self):
        from playwright.sync_api import sync_playwright
        s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler); threading.Thread(target=s.serve_forever, daemon=True).start()
        self.pw = sync_playwright().start(); self.b = self.pw.chromium.launch(channel="chrome", args=["--use-angle=d3d11", "--ignore-gpu-blocklist"]); g = self.g = self.b.new_page()
        g.on("console", lambda m: "404" in m.text or print("  js:", m.text[:300])); g.on("pageerror", lambda e: print("  ERR", str(e)[:900])); g.set_default_timeout(900000)
        g.goto(f"http://127.0.0.1:{s.server_address[1]}/page.html?modelos=detalle"); g.wait_for_function("document.title=='ready'", timeout=60000); self.info = g.evaluate("info()"); return self

    def shot(self, o, pack, coarse, spp, name, rect=None): return self.g.evaluate("a=>shot(...a)", [o, pack, coarse, spp, name, rect or [0, 0, *self.size]])
    def resize(self, w, h): self.size = (w, h); self.g.evaluate("a=>size(...a)", [w, h])
    def __exit__(self, *a): self.b.close(); self.pw.stop()


CROWD = {"a": (48, False), "b": (24, True)}                 # posturas del ciclo de dos beats: «a» va también a media velocidad


def crowd_rect(p):                                        # la franja en la que hay público, por encima de la mesa
    from moves import project, W, TABLE
    y1 = int(project([(0, 1.96, TABLE)])[0][1]) + 6; return [0, 330, W, y1 - 330]


def jobs(p):
    """(nombre, opciones, capa, gruesa, muestras, zona): todo lo que hay que dibujar."""
    import moves as mv
    full = [0, 0, *SIZE]; s0 = mv.state(mv.POSES[0]); n = p.info["packs"]; C = crowd_rect(p)
    for m, k in ((1, 24), (2, 48), (3, 12)): yield f"aov{m}", {"st": s0, "mode": m}, -1, False, k, full
    for i in range(n): yield f"s0_{i:02d}", {"st": s0, "seed": i}, i, False, 110, full
    for q in (1, 2, 3):
        st = mv.state(mv.POSES[q]); yield f"m{q}_aov1", {"st": st, "mode": 1}, -1, False, 24, mv.MIXR
        for i in range(n): yield f"m{q}_{i:02d}", {"st": st, "seed": i}, i, False, 130, mv.MIXR
    for k, (cnt, hype) in CROWD.items():
        for j in range(cnt):
            o = {"st": s0, "crowd": 2 * j / cnt, "hype": hype}
            for i in range(3): yield f"c{k}{j:02d}_{i}", {**o, "mode": 4, "maxb": 3, "seed": i}, i, True, 40, C
            yield f"c{k}{j:02d}_a", {**o, "mode": 1, "people": 1}, -1, False, 12, C; yield f"c{k}{j:02d}_m", {**o, "mode": 3}, -1, False, 16, C
    leds = np.fromfile(B / "leds.bin", np.uint8).reshape(mv.N, -1, 48, 3); L = p.info["lights"]
    for f in mv.HANDF:
        bar = f / mv.FPS / mv.BAR; lin = (leds[f] / 255.) ** 2.2; rgb = []
        for l in L: sg = p.info["strips"][l["strip"]]["seg"]; a = 48 // sg; rgb.append(np.round(lin[l["strip"], l["q"] * a:(l["q"] + 1) * a].mean(0), 5).tolist())
        rgb += extra(bar); o, r = {"st": mv.state(bar), "hands": mv.hands(bar)}, mv.hand_rect(bar)
        yield f"h{f:04d}", {**o, "rgb": rgb, "mode": 5, "seed": f}, 0, False, 150, r; yield f"h{f:04d}a", {**o, "mode": 1}, -1, False, 12, r; yield f"h{f:04d}m", {**o, "mode": 3}, -1, False, 12, r


def extra(bar):                                           # lámpara y pantallas: lo que alumbran
    from mix import LOAD
    s = [.5, .55, .7]; return [[1., .86, .7], s, s if bar >= LOAD else [.1, .11, .14], [.35, .36, .42]]


if __name__ == "__main__":
    pick = [a for a in sys.argv[1:] if a[0] != "-"]
    with Page() as p:
        p.resize(*SIZE); (B / "info.json").write_text(json.dumps(p.info)); t0, done, last = time.time(), 0, ""
        for name, o, pack, coarse, spp, r in jobs(p):
            if pick and not any(name.startswith(a) for a in pick) or (HDR / f"{name}.npy").exists(): continue
            q = p.shot(o, pack, coarse, spp, name, r); done += 1
            if name[:2] != last or done % 25 == 0: print(f"{name} {q[1:]} ms · {time.time() - t0:.0f} s", flush=True); last = name[:2]
        print("hecho", done, round(time.time() - t0), "s", flush=True)
