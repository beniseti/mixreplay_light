"""Monta el vídeo de los clubs con lo que dibuja trace.py: cinco fases en 28 s.

  python cloud/tools/clubs/cut.py                 clubs.mp4 (vídeo), clubs.jpg (su portada) y clubs-noche.jpg
  python cloud/tools/clubs/cut.py --look 1 6.5 …  solo esos segundos → build/look.jpg

Las fases empiezan en PHASES: son los ``data-t`` de web/mixlight_clubs.html. Sin textos en un idioma: la página los
pone al lado. Sin estrobos: ningún grupo de luces cambia más de dos veces por segundo.
"""
import subprocess, sys
from functools import lru_cache
from multiprocessing import Pool
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from trace import HDR, HERE, ROOT, load, tone

W, H, FPS = 1280, 720, 25
PHASES = [0, 4.6, 10.2, 16.8, 21.2]; END = 28.0; FADE = 0.35
OUT = ROOT / "cloud/rkbx_cloud/web/guides/media"
GROUPS = [*(f"t{i}" for i in range(5)), *(f"w{i}" for i in range(5)), "e0", "e1", "e2", "st"]
ease = lambda t, a, b: (lambda u: u * u * (3 - 2 * u))(float(np.clip((t - a) / (b - a), 0, 1)))
lin = lambda h: np.array([(int(h[i:i + 2], 16) / 255) ** 2.2 for i in (1, 3, 5)], np.float32)


def zoom(img, k, cx=.5, cy=.5, w=W, h=H):
    """Recorte que se acerca despacio (k = 1: entero), con precisión de subpíxel."""
    sh, sw = img.shape[:2]; cw, ch = sw / k, sh / k; x, y = (sw - cw) * cx, (sh - ch) * cy
    return cv2.warpAffine(img, np.float32([[w / cw, 0, -x * w / cw], [0, h / ch, -y * h / ch]]), (w, h), flags=cv2.INTER_AREA if cw > w * 1.4 else cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)


def guided(g, y, r, eps):                                               # suaviza «y» respetando los bordes de «g»
    box = lambda q: cv2.blur(cv2.blur(q, (r, r)), (r, r)); mg, my = box(g), box(y); a = (box(g * y) - mg * my) / (box(g * g) - mg * mg + eps)
    return box(a) * g + box(my - a * mg)


def quiet(img, s=5):                                                    # el poco ruido que queda, sin tocar los bordes
    return cv2.fastNlMeansDenoisingColored(img, None, 2.2 if s < 6 else 3.2, s, 5, 15)


# ---------------------------------------------------------------- 1. análisis: láser y medidas
CAMS = dict(wide=dict(f=(1.1, 11.3, 1.72), to=(-.12, 1.6, 1.98), fov=57), hero=dict(f=(-.35, 10.6, .95), to=(.02, 1.8, 2.), fov=60), dj=dict(f=(-.36, .66, 1.86), to=(-1.12, 2.5, 1.62), fov=56))   # shots.js
def project(p, w, h, CAM=CAMS["wide"]):                                 # punto de la sala → píxel (None: detrás de la cámara)
    f = np.subtract(CAM["to"], CAM["f"]); f = f / np.linalg.norm(f); r = np.cross(f, (0, 0, 1)); r /= np.linalg.norm(r); u = np.cross(r, f)
    d = np.subtract(p, CAM["f"]); z = d @ f
    if z < .1: return None
    t = np.tan(np.radians(CAM["fov"] / 2)); return np.array([w / 2 + d @ r / z / t * h / 2, h / 2 - d @ u / z / t * h / 2])


FONT = ImageFont.truetype(str(ROOT / "src/rkbx_practice/ui/fonts/Geist-Medium.ttf"), 44)
RULES = [((-5.9, .1, .75), (5.9, .1, .75), "1200 cm", 1.3, .5), ((-5.93, 1.0, .02), (-5.93, 11.0, .02), "1160 cm", 1.9, .27), ((2.9, .1, .05), (2.9, .1, 4.05), "410 cm", 2.5, .5)]


def rules(img, t):
    s = 2; h, w = img.shape[:2]; lay = Image.new("RGBA", (w * s, h * s)); d = ImageDraw.Draw(lay); white = (255, 255, 255, 235)
    for a, b, text, at, where in RULES:                                    # where: en qué punto de la raya va el número
        u = ease(t, at, at + .7)
        if not u: continue
        mid = np.add(a, np.subtract(b, a) * where); a, b, mid = (project(q, w * s, h * s) for q in (a, b, mid)); e = a + (b - a) * u; n = (b - a) / np.linalg.norm(b - a); n = np.array([-n[1], n[0]]) * 18
        d.line([*a, *e], fill=white, width=6)
        for p in (a, e): d.line([*(p - n), *(p + n)], fill=white, width=6)
        k = ease(t, at + .35, at + .8)
        if k:
            m = np.clip(mid, (170, 60), (w * s - 170, h * s - 60)); q = d.textbbox((0, 0), text, font=FONT); tw, th = q[2] - q[0], q[3] - q[1]
            d.rounded_rectangle([m[0] - tw / 2 - 22, m[1] - th / 2 - 18, m[0] + tw / 2 + 22, m[1] + th / 2 + 18], 14, fill=(13, 13, 15, int(240 * k)))
            d.text((m[0] - tw / 2 - q[0], m[1] - th / 2 - q[1]), text, font=FONT, fill=(245, 245, 242, int(255 * k)))
    lay = np.asarray(lay.resize((w, h), Image.LANCZOS)).astype(np.float32); al = lay[..., 3:] / 255
    return (img * (1 - al) + lay[..., :3] * al).astype(np.uint8)


@lru_cache(1)
def survey(): return [quiet(tone(load(f"analysis_{k}", 1600, 900), 1.25, .06)) for k in ("off", "on")]
def analysis(t):
    off, on = survey(); k = ease(t, .5, .75); img = (off * (1 - k) + on * k).astype(np.uint8)
    return zoom(rules(img, t), 1 + .045 * t / 4.6, .5, .45)


# ---------------------------------------------------------------- 2 y 3: planos con movimiento, fotograma a fotograma
def smooth(x, h):
    """Limpia un fotograma antes de pasarlo a 8 bits (después saldrían manchas): el brillo por parecido, el color por zonas."""
    l = x @ np.float32([.3, .5, .2]) + 1e-5; q = np.clip((np.log2(l) + 13) * 3400, 0, 65535).astype(np.uint16)
    s = 2. ** (cv2.fastNlMeansDenoising(q, h=[h], templateWindowSize=5, searchWindowSize=13, normType=cv2.NORM_L1) / 3400. - 13)
    g = np.log2(s + 1e-3).astype(np.float32) / 8; hue = np.stack([guided(g, (x[..., i] / l).astype(np.float32), 5, 2e-4) for i in range(3)], 2)
    return (np.maximum(hue, 0) * s[..., None]).astype(np.float32)


@lru_cache(12)
def raw(n, i):
    f = HDR / f"{n}_{i:04d}.f32"
    if not f.exists(): return None
    x = load(f.stem, W, H); return x, cv2.GaussianBlur(np.log2(x @ np.float32([.3, .5, .2]) + 4e-3), (0, 0), 2)


def steady(n, i, r):
    """Cámara quieta: media con los fotogramas vecinos allí donde la imagen no ha cambiado."""
    x, l = raw(n, i); s, k = x.copy(), 1.
    for j in range(i - r, i + r + 1):
        q = raw(n, j) if j != i and j >= 0 else None
        if q: w = np.exp(-(cv2.GaussianBlur(np.abs(q[1] - l), (0, 0), 2) / .12) ** 2)[..., None]; s += q[0] * w; k = k + w
    return (s / k).astype(np.float32)


@lru_cache(4)
def frame(n, i, exp, bloom, h, con):
    x = smooth(steady(n, i, 5) if n in ("mount", "close") else load(f"{n}_{i:04d}", W, H), h) * exp
    if con != 1: l = np.minimum((x @ np.float32([.3, .5, .2]))[..., None], .62) + 1e-4; x = x * (l / .42) ** (con - 1)      # contraste alrededor del gris medio
    return tone(x, 1, bloom)
def moving(n, last, exp=1.25, bloom=.06, h=900, con=1): return lambda t: frame(n, int(np.clip(round(t * FPS), 0, round(last * FPS))), exp, bloom, h, con)


# ---------------------------------------------------------------- 4 y 5: capas de luz × color
def bars():
    """Los extremos de cada barra, como en club.js: para no suavizarlas."""
    rows = (2.9, 4.35, 5.8, 7.25, 8.7); eq = (.9, 1.5, 2.1, 1.5, 2.4, 2.7, 2.4, 1.5, 2.1, 1.5, .9)
    for y in rows:
        for s in (-1, 1): yield (s * .1, y, 3.2), (s * 3.1, y, 3.2); yield (s * 5.95, y, .45), (s * 5.95, y, 2.85)
    for i, k in enumerate(eq): yield ((i - 5) * .52, .11, .62), ((i - 5) * .52, .11, .62 + k)
    for s in (-1, 1): yield (s * .03, 2.42, .21), (s * 2.73, 2.42, .21)


@lru_cache(1)
def layers(n):
    """Las capas de luz de un plano, sin el grano de los reflejos (metal y suelo pulido)."""
    L = {k: load(f"{n}_{k}", W, H) for k in ("env", *GROUPS)}; keep = np.zeros((H, W), np.float32); cam = CAMS[n]
    for a, b in bars():
        q = [project(np.add(a, np.subtract(b, a) * u), W, H, cam) for u in np.linspace(0, 1, 40)]
        for u, v in zip(q, q[1:]):
            if u is not None and v is not None: cv2.line(keep, tuple(int(c * 16) for c in u), tuple(int(c * 16) for c in v), 1., 7, cv2.LINE_AA, 4)
    keep = cv2.GaussianBlur(keep, (0, 0), 1)[..., None]; root = lambda x: np.maximum(x, 0) ** (1 / 2.4)
    g = root(sum(L[k].max(2) for k in GROUPS)); g = np.clip(g, 0, cv2.medianBlur(g, 5) * 1.05)
    out = {"env": L["env"]}
    for k in GROUPS:
        x = L[k]; l = x.max(2); y = root(l); m = cv2.medianBlur(y, 5); y = np.clip(y, m * .55, m * 1.45 + .01); y = np.maximum(guided(g, y, 5, 8e-4), 0) ** 2.4
        hue = cv2.GaussianBlur(x, (0, 0), 3) + 1e-6; out[k] = (x * keep + hue / hue.max(2, keepdims=True) * y[..., None] * (1 - keep)).astype(np.float32)
    return out


def lit(n, col, env=1.6, exp=4.2, bloom=.14):
    L = layers(n); x = L["env"] * env
    for g in GROUPS:
        c = col(g)
        if c is not None and np.max(c) > 1e-3: x = x + L[g] * np.asarray(c, np.float32)
    return quiet(tone(x, exp, bloom))


OR, PI, CY, VI, WH = lin("#FF5A1A"), lin("#FF1F7A"), lin("#1FA8FF"), lin("#7A3CFF"), np.ones(3, np.float32) * .8
R, G, B = lin("#FF2A1C"), lin("#22E05A"), lin("#2A5CFF")
TEST = [*((f"t{i}", R, .3 + i * .22) for i in range(5)), *((f"w{i}", G, 1.4 + i * .18) for i in range(5)), ("e0", B, 2.3), ("e1", B, 2.45), ("e2", B, 2.6), ("st", WH, 2.75)]


def tests(t):
    every = ease(t, 3.35, 3.7); at = {g: (c, s) for g, c, s in TEST}
    return zoom(lit("wide", lambda g: at[g][0] * ease(t, at[g][1], at[g][1] + .12) * (1 - every) + WH * .8 * every), 1 + .03 * t / 4.4, .5, .5)


BEAT = 60 / 122
def night(g, b):                                                        # color de cada grupo en el beat b
    i = int(g[1]) if g[1:].isdigit() else 0; wave = lambda per, at: (.5 + .5 * np.cos(2 * np.pi * (b / per - at)))
    if g[0] == "t": return (CY * (1 - i / 5) + VI * i / 5) * (.25 + 1.3 * wave(4, i / 5) ** 2)
    if g[0] == "w": return (PI * (1 - i / 6) + VI * i / 6) * (.2 + 1.1 * wave(4, i / 5 + .5) ** 2)
    if g[0] == "e": return OR * (.5 + .8 * wave(2, i / 6))
    return OR * .8


def show(t): return zoom(lit("hero", lambda g: night(g, t / BEAT), exp=5.5), 1 + .035 * t / 3.6, .5, .55)


def booth(t):                                                           # en la cabina: se encienden desde el portátil
    k = ease(t, .3, 1.1); return zoom(lit("dj", lambda g: night(g, t / BEAT) * k, exp=5), 1 + .03 * t / 3.3, .35, .6)


CUTS = [(PHASES[0], analysis), (PHASES[1], moving("design", 5.6, .8, .12, 700, 2.6)), (PHASES[2], moving("mount", 4.1, h=450)), (PHASES[2] + 4.1, moving("close", 2.9, h=450)),
        (PHASES[3], tests), (PHASES[4], booth), (PHASES[4] + 3.2, show)]


def picture(t):
    i = max(k for k, (s, _) in enumerate(CUTS) if t >= s - 1e-6); img = CUTS[i][1](t - CUTS[i][0])
    if i + 1 < len(CUTS) and t > CUTS[i + 1][0] - FADE:                    # el siguiente ya se ve entero cuando empieza su fase
        k = ease(t, CUTS[i + 1][0] - FADE, CUTS[i + 1][0]); img = cv2.addWeighted(img, 1 - k, CUTS[i + 1][1](0), k, 0)
    return img


if __name__ == "__main__":
    if "--look" in sys.argv:
        ts = [float(x) for x in sys.argv[2:]]; c = 3 if len(ts) > 4 else min(2, len(ts)); w = 1920 // c; h = w * 9 // 16
        out = Image.new("RGB", (w * c, h * -(-len(ts) // c)))
        for i, t in enumerate(ts): out.paste(Image.fromarray(picture(t)).resize((w, h), Image.LANCZOS), (i % c * w, i // c * h))
        out.save(HERE / "build/look.jpg", quality=92); sys.exit()
    save = lambda t, name: Image.fromarray(picture(t)).save(OUT / name, quality=84, optimize=True, progressive=True)
    save(3.6, "clubs.jpg"); save(PHASES[4] + 3.2 + BEAT * 2.4, "clubs-noche.jpg")
    p = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-vf", "hqdn3d=1.5:1.2:4:3,format=yuv420p",
                          "-c:v", "libx264", "-preset", "veryslow", "-crf", "24", "-g", str(FPS), "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-movflags", "+faststart", str(OUT / "clubs.mp4")], stdin=subprocess.PIPE)
    with Pool(4) as pool:
        for img in pool.imap(picture, [i / FPS for i in range(round(END * FPS))], chunksize=20): p.stdin.write(img.tobytes())
    p.stdin.close(); sys.exit(p.wait())
