"""Vídeo de la cabina, 4/4: suma las capas de luz con el color que Mixlight da a cada LED y monta el vídeo.

  python marketing/mixlight/src/cabina/cut.py --pack          prepara las capas (una vez, tras trace.py)
  python marketing/mixlight/src/cabina/cut.py --look 2 7.9 …  solo esos compases → build/look.jpg
  python marketing/mixlight/src/cabina/cut.py                 marketing/mixlight/cabina/*.mp4 y su portada
"""
import os
for v in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"): os.environ.setdefault(v, "3")
import importlib.util, json, math, subprocess, sys, time
from functools import lru_cache, partial
from multiprocessing import Pool
from pathlib import Path
import cv2
import numpy as np
import moves as mv, screens as sc
from gear import CDJ, EYE, MIX
from mix import BAR, BARS, FPS
from trace import CROWD, crowd_rect, extra

HERE = Path(__file__).resolve().parent; B = HERE / "build"; HDR = B / "hdr"; OUT = HERE.parents[1] / "cabina"; W, H = EYE["size"]; OW, OH = 1920, 1080
_s = importlib.util.spec_from_file_location("clubs_trace", HERE.parents[3] / "cloud/tools/clubs/trace.py"); _m = importlib.util.module_from_spec(_s); _s.loader.exec_module(_m); tone = _m.tone
I = json.loads((B / "info.json").read_text()); S, L = I["strips"], I["lights"]; NL = len(L); NX = NL + 4; C = crowd_rect(None); GRAY = np.float32([.3, .5, .2])
LEDS = np.fromfile(B / "leds.bin", np.uint8).reshape(mv.N, -1, 48, 3).copy()
def soften(a, b, sig):                                    # la subida, sin golpes de luz seguidos: por las personas fotosensibles
    x = (LEDS[a:b].astype(np.float32) / 255) ** 2.2; k = np.exp(-np.arange(-12, 13) ** 2 / 2 / sig ** 2); k /= k.sum(); e = np.pad(x.reshape(b - a, -1), ((12, 12), (0, 0)), "edge"); LEDS[a:b] = (sum(w * e[i:i + b - a] for i, w in enumerate(k)).reshape(x.shape) ** (1 / 2.2) * 255 + .5).astype(np.uint8)
soften(16 * 48, 19 * 48, 3.2); soften(32 * 48, round(32.75 * 48), 3.2); EXP, DIRECT, FOG = 2.7, 2.6, .0045
load = lambda n, r: np.load(HDR / f"{n}.npy").reshape(r[3], r[2], 3).astype(np.float32); FULL = [0, 0, W, H]; M = mv.MIXR
ss = mv.ss


def guided(g, y, r, eps):                                 # suaviza «y» respetando los bordes de «g»
    box = lambda q: cv2.blur(cv2.blur(q, (r, r)), (r, r)); mg, my = box(g), box(y); a = (box(g * y) - mg * my) / (box(g * g) - mg * mg + eps); return box(a) * g + box(my - a * mg)


def clean(x, a, h=520):
    """Quita el grano de una capa sin tocar lo dibujado: se separa el color del material y se compara por zonas."""
    k = np.maximum(a @ GRAY, .012); l = x / k + 2e-6; q = np.clip((np.log2(l) + 20) * 2400, 0, 65535).astype(np.uint16); med = cv2.medianBlur(q, 3); q = np.clip(q, med.astype(int) - 900, med.astype(int) + 500).astype(np.uint16)
    s = 2. ** (cv2.fastNlMeansDenoising(q, h=[h], templateWindowSize=5, searchWindowSize=11, normType=cv2.NORM_L1) / 2400. - 20); return (s * k).astype(np.float32)


# ---------------------------------------------------------------- preparar
def pack_static(job):
    n, i, r, a, h = job; cv2.setNumThreads(2); x = load(f"{n}_{i:02d}", r); return [clean(x[..., c], a, h) for c in range(3)]


def pack_crowd(n):
    cv2.setNumThreads(1); f = B / "crowd" / f"{n}.npy"
    if f.exists(): return
    a, m = load(f"{n}_a", C), load(f"{n}_m", C); al = np.clip(m[..., 0], 0, 1); i = np.flatnonzero(al.ravel() > .02); one = np.ones_like(a); G = []
    for q in range(3):
        x = load(f"{n}_{q}", C)
        for c in range(3): y = clean(x[..., c], a, 900); G.append(y.ravel()[i])
    col = (a / np.maximum(a @ GRAY, .01)[..., None]).reshape(-1, 3)[i]; f.parent.mkdir(exist_ok=True)
    np.save(f, np.vstack([np.stack(G), col.T, al.ravel()[i], np.maximum(m[..., 2], 1 / 12.).ravel()[i]]).astype(np.float32)); np.save(f.with_suffix(".i.npy"), i.astype(np.int32)); return


FS, FD = 8, np.concatenate([[.0], np.linspace(.6, 12.5, 26)]).astype(np.float32)                                   # niebla: 1/8 de resolución, 27 distancias
def fog():
    """Lo que cada trozo de tira ilumina la neblina, acumulado a lo largo de cada rayo de la cámara."""
    r, u, f = mv.basis(EYE["pitch"]); w, h = W // FS + 1, H // FS + 1; X, Y = np.meshgrid((np.arange(w) * FS - W / 2) / mv.F, (H / 2 - np.arange(h) * FS) / mv.F); d = (f + X[..., None] * r + Y[..., None] * u).reshape(-1, 3); d /= np.linalg.norm(d, axis=1, keepdims=True); d = d.astype(np.float32); out = np.zeros((len(FD), w * h, NL), np.float32)
    for j, l in enumerate(L):
        s = S[l["strip"]]; n = s["seg"]; z = np.float32(s["z"])
        for k in range(1, len(FD)):
            t = (FD[k] + FD[k - 1]) / 2; P = np.float32(EYE["from"]) + d * t; acc = 0
            for q in range(4): c = np.float32(s["a"]) + np.float32(s["x"]) * s["len"] * (l["q"] + (q + .5) / 4) / n; v = P - c; d2 = (v * v).sum(1) + .05; acc = acc + np.maximum(v @ z / np.sqrt(d2), .12) / d2
            out[k, :, j] = out[k - 1, :, j] + acc * (FD[k] - FD[k - 1]) * s["len"] / n / 4
    np.save(B / "fog.npy", out)


def pack():
    t0 = time.time(); a = load("aov1", FULL)
    if not (B / "layers.npy").exists():
        out = np.lib.format.open_memmap(B / "layers.tmp.npy", "w+", np.float32, (H, W, NX))
        with Pool(4) as p:
            for i, q in enumerate(p.imap(pack_static, [("s0", i, FULL, a, 950) for i in range(I["packs"])])):
                for c in range(3):
                    if i * 3 + c < NX: out[..., i * 3 + c] = q[c]
        out.flush(); del out; (B / "layers.tmp.npy").rename(B / "layers.npy"); print("capas", round(time.time() - t0), flush=True)
    with Pool(6) as p:
        for q in (1, 2, 3):
            f = B / f"mixer{q}.npy"; am = load(f"m{q}_aov1", M)
            if not f.exists(): np.save(f, np.stack([y for r in p.imap(pack_static, [(f"m{q}", i, M, am, 950) for i in range(I["packs"])]) for y in r][:NX], 2))
        list(p.imap_unordered(pack_crowd, [f"c{k}{j:02d}" for k, (n, _) in CROWD.items() for j in range(n) if (HDR / f"c{k}{j:02d}_m.npy").exists()])); print("público", round(time.time() - t0), flush=True)
    if not (B / "fog.npy").exists(): fog()
    print("listo", round(time.time() - t0), "s")


# ---------------------------------------------------------------- un fotograma
class Data:
    def __init__(s):
        s.layers = np.load(B / "layers.npy", mmap_mode="r"); a = load("aov1", FULL); s.tint = a / np.maximum(a @ GRAY, .004)[..., None]; s.tint[(a @ GRAY) < .004] = 1; s.alb = a
        s.mix = {}
        for q in (1, 2, 3): am = load(f"m{q}_aov1", M); s.mix[q] = (np.load(B / f"mixer{q}.npy"), am / np.maximum(am @ GRAY, .004)[..., None])
        d = load("aov2", FULL); cov = d[..., 2]; s.di = np.flatnonzero(cov.ravel() > .01); c = cov.ravel()[s.di]; s.dc = np.minimum(c, 1)[:, None]; s.ds = np.clip(np.round(d[..., 1].ravel()[s.di] / c).astype(int) - 1, 0, len(S) - 1); s.du = np.clip(d[..., 0].ravel()[s.di] / c, 0, 1) * 47
        inv = np.maximum(load("aov3", FULL)[..., 2], 1 / 12.4); s.fog = np.load(B / "fog.npy", mmap_mode="r"); w, h = W // FS + 1, H // FS + 1; s.fw, s.fh = w, h; s.far = (inv < 1 / 2.35).astype(np.float32)[..., None]; dep = 1 / cv2.resize(cv2.erode(inv, np.ones((2 * FS + 1, 2 * FS + 1))), (w, h), interpolation=cv2.INTER_AREA).ravel(); k = np.clip(np.searchsorted(FD, dep) - 1, 0, len(FD) - 2); t = ((dep - FD[k]) / (FD[k + 1] - FD[k]))[:, None]; ii = np.arange(w * h)
        s.fbg = (s.fog[k, ii] * (1 - t) + s.fog[k + 1, ii] * t).astype(np.float32); y0 = C[1] // FS; s.fy = y0; s.fcrowd = np.array(s.fog[:, y0 * w:])


D = None
def init():
    global D; cv2.setNumThreads(3); D = Data()


@lru_cache(2)
def crowd(n):
    if "--look" in sys.argv and not (B / "crowd" / f"{n}.npy").exists(): n = "ca00"
    return np.load(B / "crowd" / f"{n}.npy"), np.load(B / "crowd" / f"{n}.i.npy")
def phase(f):
    """Fotograma de baile: 12 por beat; en el breakdown, a media velocidad pero con sus propias posturas."""
    b = f / 48
    if 20 <= b < 28 or b >= 36: return f"cb{f % 24:02d}"
    return f"ca{int(sum((min(b, z) - a) * 48 * v for a, z, v in ((0, 12, 2), (12, 16, 1), (16, 20, 2), (28, 32, 1), (32, 36, 2)) if b > a) + 1e-6) % 48:02d}"


# la cámara: (compás, inclinación, giro, campo de visión)
CAM = [(0, -14.5, 0, 70), (.9, -15, .5, 69), (1.5, -22.5, 5.5, 54), (2.6, -21.5, 4.5, 55), (3.9, -26, 5.8, 50), (4.6, -25.5, 3, 52), (6.6, -25, 1, 53), (7.5, -27, -3, 44), (8.1, -27, -3, 44), (9.0, -23, -1.5, 56), (11.2, -17.5, 0, 64), (12.6, -12, 0, 69), (16, -11, 0, 66), (18.9, -9.5, 0, 59), (19.95, -9.5, 0, 58), (20.25, -12.5, 0, 71), (23.5, -12, 1, 68), (24.1, -12.5, 0, 71), (28, -11.5, -1, 67), (32, -10, 0, 63), (35.6, -9, 0, 56), (35.95, -9, 0, 56), (36.25, -12.5, 0, 71), (44, -13.5, 0, 72.5)]
_c = np.array(CAM, float)
def camera(bar):
    from scipy.interpolate import PchipInterpolator
    p, y, v = PchipInterpolator(_c[:, 0], _c[:, 1:])(min(bar, BARS)); return p + .22 * math.sin(bar * 1.1), y + .5 * math.sin(bar * .55), v


def homography(p, y, v):                                   # píxel de salida → píxel de la imagen grande, y proyección de puntos de la sala
    f = OH / 2 / math.tan(math.radians(v / 2)); r, u, d = mv.basis(p, y); r0, u0, d0 = mv.basis(EYE["pitch"]); Ro = np.stack([r, -u, d], 1); Rs = np.stack([r0, -u0, d0], 1)
    Ki = np.array([[1 / f, 0, -OW / 2 / f], [0, 1 / f, -OH / 2 / f], [0, 0, 1]]); Ks = np.array([[mv.F, 0, W / 2], [0, mv.F, H / 2], [0, 0, 1]]); G = Ks @ Rs.T @ Ro @ Ki
    def pr(P): q = (np.asarray(P, float) - mv.O) @ Ro; return np.stack([OW / 2 + f * q[..., 0] / q[..., 2], OH / 2 + f * q[..., 1] / q[..., 2]], -1)
    return G, pr


def colors(f):
    lin = (LEDS[f] / 255.).astype(np.float32) ** 2.2; c = np.stack([lin[l["strip"], l["q"] * (48 // S[l["strip"]]["seg"]):(l["q"] + 1) * (48 // S[l["strip"]]["seg"])].mean(0) for l in L]); return lin, np.vstack([c, np.float32(extra(f / FPS / BAR))])


def smooth(x, a, h):                                      # un fotograma con las manos: brillo por parecido, color por zonas
    k = np.maximum(a @ GRAY, .01); l = (x @ GRAY) / k + 1e-4; q = np.clip((np.log2(l) + 14) * 3000, 0, 65535).astype(np.uint16); med = cv2.medianBlur(q, 3).astype(int); q = np.clip(q, med - 1200, med + 700).astype(np.uint16)
    s = 2. ** (cv2.fastNlMeansDenoising(q, h=[h], templateWindowSize=5, searchWindowSize=13, normType=cv2.NORM_L1) / 3000. - 14); irr = x / np.maximum(a, .008); t = irr / (irr @ GRAY + 1e-4)[..., None]; t = cv2.GaussianBlur(cv2.medianBlur(t.astype(np.float32), 5), (0, 0), 4); y = t * np.maximum(a, .008); return (y / (y @ GRAY + 1e-6)[..., None] * (s * k)[..., None]).astype(np.float32)


def controls(bar):                                        # la zona de los mandos que se están moviendo
    T = mv.T + .008; q = []
    if 4.55 <= bar < 6.8: q.append((mv.mx(1), MIX["fader"]["y"], .017, .056))
    if 7.5 <= bar < 8.25: q += [(mv.mx(c), MIX["knobs"]["low"], .019, .019) for c in (0, 1)]
    if 8.85 <= bar < 11.4: q.append((mv.mx(0), MIX["fader"]["y"], .017, .056))
    return [mv.project([(x + i * a, mv.POS["mix"][1] + y + j * b, T) for i, j in ((-1, -1), (1, -1), (1, 1), (-1, 1))]) for x, y, a, b in q]


def white(col):                                          # 1 = toda la sala en blanco: menos neblina y más luz, o el destello queda gris
    m = col[:NL].mean(0); return float(ss((m.min() / max(m.max(), 1e-4) - .55) / .35) * ss(m.max() / .5))


def people(flat, col, ph, w0):                             # el público, sumado sobre la sala
    c, i = crowd(ph); cg = np.zeros((9, 3), np.float32); n = np.zeros(9)
    for l, v in zip(L, col): cg[l["group"]] += v; n[l["group"]] += 1
    cg /= n[:, None]; p = (c[:9].T @ cg) * c[9:12].T; al = c[12][:, None]; dep = 1 / c[13]; yy, xx = np.divmod(i, W); fv = (D.fcrowd @ col[:NL]).reshape(len(FD), -1, D.fw, 3); k = np.clip(np.searchsorted(FD, dep) - 1, 0, len(FD) - 2); t = ((dep - FD[k]) / (FD[k + 1] - FD[k]))[:, None]; a, b = (yy + C[1]) // FS - D.fy, xx // FS
    fx, fy = ((xx % FS) / FS)[:, None], (((yy + C[1]) % FS) / FS)[:, None]; b1 = np.minimum(b + 1, D.fw - 1); smp = lambda kk: (fv[kk, a, b] * (1 - fx) + fv[kk, a, b1] * fx) * (1 - fy) + (fv[kk, a + 1, b] * (1 - fx) + fv[kk, a + 1, b1] * fx) * fy
    p += (smp(k) * (1 - t) + smp(k + 1) * t) * D.haze * al; j = i + C[1] * W; flat[j] = flat[j] * (1 - al * w0) + p * w0


def frame(f, langs=("es",)):
    bar = f / FPS / BAR; lin, col = colors(f); wh = white(col); D.haze = FOG * (1 - .5 * wh); img = np.empty((H, W, 3), np.float32); np.dot(D.layers.reshape(-1, NX), col, out=img.reshape(-1, 3)); img *= D.tint; q = mv.pose(bar)
    if q: l, t = D.mix[q]; x, y, w, h = M; img[y:y + h, x:x + w] = (l @ col) * t
    i0 = np.minimum(D.du.astype(int), 46); u = (D.du - i0)[:, None]; e = lin[D.ds, i0] * (1 - u) + lin[D.ds, i0 + 1] * u; flat = img.reshape(-1, 3); flat[D.di] = flat[D.di] * (1 - D.dc) + e * D.dc * DIRECT
    fb = cv2.resize((D.fbg @ col[:NL]).reshape(D.fh, D.fw, 3), None, fx=FS, fy=FS, interpolation=cv2.INTER_LINEAR)[:H, :W]; img += fb * D.far * D.haze
    # público
    w1 = 1 if bar < 28 else ss((bar - 28) / .3)               # del drop al breakdown, el público cambia de baile sin salto
    for ph, w in ([(phase(f), 1.)] if w1 >= 1 else [(f"cb{f % 24:02d}", 1.), (phase(f), w1)]): people(flat, col, ph, w)
    # manos y mandos que se mueven
    who = None; F = HDR / f"h{f:04d}.npy"
    if F.exists():
        r = mv.hand_rect(bar); x, y, w, h = r; hx, ha, hm = load(f"h{f:04d}", r), load(f"h{f:04d}a", r), load(f"h{f:04d}m", r); m = np.clip(hm[..., 0], 0, 1); hx = smooth(hx, ha, 520); st = img[y:y + h, x:x + w]; near = (hm[..., 1] < 2.4).astype(np.float32); base = np.empty_like(st); g = (1 - m) * near
        bl = lambda z: cv2.GaussianBlur(z, (0, 0), 7); ra = (bl((hx @ GRAY) * g) + 1e-5) / (bl((st @ GRAY) * g) + 1e-5); ra = np.clip(ra, .25, 1.15) * near + (1 - near); ed = np.minimum(np.minimum(np.arange(w) + .5, w - .5 - np.arange(w))[None], np.minimum(np.arange(h) + .5, h - .5 - np.arange(h) if y + h < 1500 else 99)[:, None]); ed = np.clip(ed / 24, 0, 1).astype(np.float32); base = st * (1 + (ra - 1) * ed)[..., None]
        ct = np.zeros((h, w), np.float32)
        for quad in controls(bar): cv2.fillConvexPoly(ct, np.round((quad - [x, y]) * 16).astype(np.int32), 1., cv2.LINE_AA, 4)
        z = np.maximum(m, cv2.GaussianBlur(ct, (0, 0), 1.5) * ed)[..., None]; img[y:y + h, x:x + w] = base * (1 - z) + hx * z; who = np.zeros((H, W), np.float32); who[y:y + h, x:x + w] = m
    # cámara
    G, pr = homography(*camera(bar)); wp = lambda z: cv2.warpPerspective(z, G, (OW, OH), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP, borderMode=cv2.BORDER_REPLICATE); o = wp(img); free = 1 - wp(who)[..., None] if who is not None else 1.
    def screen(im, pl, gain, add=True):
        t = np.asarray(im.convert("RGB")); P = pr(I["plane"][pl]); s = max(np.linalg.norm(P[1] - P[0]) / t.shape[1], np.linalg.norm(P[2] - P[1]) / t.shape[0]) * 1.5
        if s < 1: t = cv2.resize(t, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
        h, w = t.shape[:2]; A = cv2.getPerspectiveTransform(np.float32([[0, h], [w, h], [w, 0], [0, 0]]), P.astype(np.float32)); v = cv2.warpPerspective((t / 255.).astype(np.float32) ** 2.2, A, (OW, OH), flags=cv2.INTER_LINEAR); return v * gain * free
    for k in (1, 2):
        o += screen(sc.platter(k, bar), f"jog_cdj{k}", .34); o += screen(sc.lamps(f"cdj{k}", bar), f"face_cdj{k}", .9)
    o += screen(sc.lamps("mix", bar), "face_mix", .9); out, base = [], o
    fade = ss(bar / .35) * ss((BARS - bar) / .5); eye = 1 + 2.2 * ss((bar - 12) / .8) * ss((13.95 - bar) / .5) + .5 * ss((bar - 28) / .8) * ss((32.5 - bar) / 2)            # el ojo se acostumbra a la sala a oscuras
    for X in (sc.TXT[l] for l in langs):
        o = base + screen(sc.laptop(bar, LEDS[f], S, X), "lap", .3)
        for k in (1, 2): o += screen(sc.player(k, bar, X["lib"]), f"screen_cdj{k}", .34)
        y = tone(o * fade, EXP * 1.15 * eye * (1 + .55 * wh), .13); h = np.asarray(sc.hud(bar, LEDS[f], X)).astype(np.float32); a = h[..., 3:] / 255 * min(1, ss((BARS - bar) / .5)); out.append((y * (1 - a) + h[..., :3] * a + .5).astype(np.uint8))
    return out


def main():
    if "--pack" in sys.argv: return pack()
    if "--look" in sys.argv:
        t = [float(v) for v in sys.argv[sys.argv.index("--look") + 1:]]; init(); t0 = time.time(); ims = [frame(min(mv.N - 1, round(b * 48)))[0] for b in t]; print(round((time.time() - t0) / len(t), 2), "s por fotograma")
        for b, m in zip(t, ims): cv2.imwrite(str(B / f"look_{b:g}.jpg"), m[..., ::-1], [1, 93])
        return
    OUT.mkdir(exist_ok=True); t0 = time.time(); langs = tuple(sc.TXT); files = [OUT / f"cabina_{l}.mp4" for l in langs]
    enc = [subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{OW}x{OH}", "-r", str(FPS), "-i", "-", "-i", str(B / "mix.wav"), "-c:v", "libx264", "-preset", "slow", "-threads", "3", "-crf", "21", "-pix_fmt", "yuv420p", "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-vf", "scale=out_color_matrix=bt709", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(f)], stdin=subprocess.PIPE) for f in files]
    with Pool(4, init) as pool:
        for n, ims in enumerate(pool.imap(partial(frame, langs=langs), range(mv.N), 2)):
            for p, im, l in zip(enc, ims, langs):
                p.stdin.write(im.tobytes())
                if n == round(20.06 * 48): cv2.imwrite(str(OUT / f"cabina_{l}.jpg"), im[..., ::-1], [1, 92])
            if n % 200 == 0: print(n, round(time.time() - t0), "s", flush=True)
    for p, f in zip(enc, files): p.stdin.close(); p.wait(); print(f, round(f.stat().st_size / 1e6, 1), "MB")


if __name__ == "__main__": main()
