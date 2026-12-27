"""Lo que enseñan las pantallas en cada fotograma: reproductores, plato, portátil, luces de los botones y rótulos."""
import json, math
from functools import lru_cache
from pathlib import Path
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from gear import CDJ, MIX
from mix import BAR, BEAT, LOAD, PLAY, control

HERE = Path(__file__).resolve().parent; WEB = HERE.parents[3] / "src/rkbx_lights/web"; J = json.loads((HERE / "build/mix.json").read_text(encoding="utf-8"))
CY, MG, OR, INK, DIM, BG = (34, 229, 255), (255, 43, 214), (240, 99, 47), (240, 240, 238), (150, 150, 156), (13, 13, 15); DECK = {1: CY, 2: MG}
WAVE = {k: np.array(t["wave"], np.float32) / 99 for k, t in J["tracks"].items()}; ROLE = {"groove": (74, 78, 92), "peak": (190, 84, 46), "breakdown": (44, 84, 160), "buildup": (178, 140, 40), "drop": (240, 99, 47)}
font = lru_cache(None)(lambda px, w="Medium": ImageFont.truetype(str(WEB / f"fonts/Geist{w}.ttf" if w.startswith("Mono") else WEB / f"fonts/Geist-{w}.ttf"), px))
lead = lambda bar: 1 if bar < 7.8 else 2
track = lambda d, bar: J["tracks"]["a"] if d == 1 else J["tracks"]["b"] if bar >= LOAD else None
def pos(d, bar): return min(bar + 20, 32) * BAR if d == 1 else max(0., bar - PLAY) * BAR
def section(bar):
    d = lead(bar); b = pos(d, bar) / BEAT + 1 + 1e-6; return next((r for a, z, r in track(d, bar)["sections"] if a <= b < z), "groove")


@lru_cache(None)
def logo(h):
    s = 8; k = h * s / 72; m = Image.new("RGBA", (round(100 * k), h * s)); g = ImageDraw.Draw(m)
    for col, p in (("#FF9A6C", [(24, 0), (38, 0), (70, 72), (0, 72)]), ("#F0632F", [(76, 0), (62, 0), (30, 72), (100, 72)]), ("#FFF3EA", [(50, 27), (70, 72), (30, 72)])): g.polygon([(x * k, y * k) for x, y in p], fill=col)
    return m.resize((m.width // s, h), Image.LANCZOS)


def zoomed(k, t, w, h, sec, bg=(9, 9, 11)):
    """La onda que se desplaza, con el instante «t» en el centro y una raya en cada beat."""
    W = WAVE[k]; x = (np.arange(w * 3) / (w * 3) - .5) * sec + t; i = x * 150; ok = (i >= 0) & (i < W.shape[1] - 1); ii = np.clip(i, 0, W.shape[1] - 2); a = ii.astype(int); f = ii - a
    v = np.where(ok, W[:, a] * (1 - f) + W[:, a + 1] * f, 0).reshape(3, w, 3).mean(2).astype(np.float32); img = np.full((h, w, 3), bg, np.float32); y = (np.abs(np.arange(h) + .5 - h / 2)[:, None] / (h / 2)).astype(np.float32)
    for b, c, s in ((0, (38, 104, 230), 1.), (1, (240, 140, 50), .72), (2, (250, 248, 240), .42)): m = np.clip((v[b] * np.float32(s * .94) - y) * (h / 2) + .5, 0, 1); img += m[..., None] * (np.float32(c) - img)
    for n in range(max(0, math.ceil(x[0] / BEAT)), int(x[-1] / BEAT) + 1):
        c = (n * BEAT - t) / sec * w + w / 2; q = max(3, round(h * (.055 if n % 4 else .11))); u0 = max(0, int(c) - 2); d = np.clip(1.25 - np.abs(np.arange(u0, min(w, u0 + 5)) + .5 - c), 0, 1).astype(np.float32)[None, :, None]; col = np.float32((235, 60, 50) if n % 4 == 0 else (200, 200, 200))
        for z in (img[:q, u0:u0 + 5], img[h - q:, u0:u0 + 5]): z += d * (col - z)
    return Image.fromarray(img.clip(0, 255).astype(np.uint8))


@lru_cache(None)
def whole(k, w, h):
    W = WAVE[k]; e = np.linspace(0, W.shape[1], w + 1).astype(int); v = np.stack([W[:, a:b].max(1) for a, b in zip(e, e[1:])], 1); img = np.zeros((h, w, 3), np.float32) + (9, 9, 11); y = (h - .5 - np.arange(h))[:, None] / h
    for b, c, s in ((0, (38, 104, 230), .95), (1, (240, 140, 50), .6), (2, (250, 248, 240), .35)): m = np.clip((v[b] * s - y) * h + .5, 0, 1)[..., None]; img = img * (1 - m) + np.array(c) * m
    return Image.fromarray(img.astype(np.uint8))


def player(d, bar, lib="Biblioteca"):                                       # pantalla del reproductor (1024 × 576)
    im = Image.new("RGB", (1024, 576), BG); g = ImageDraw.Draw(im); T = track(d, bar); k = "ab"[d - 1]; t = pos(d, bar); c = DECK[d]
    g.rounded_rectangle([20, 18, 84, 82], 10, fill=c); g.text((52, 50), str(d), font=font(50, "SemiBold"), fill=BG, anchor="mm")
    if not T:
        g.text((104, 50), lib, font=font(40, "SemiBold"), fill=INK, anchor="lm"); rows = [("Night Shift", "150", "1A"), ("Afterglow", "150", "8A"), ("Low Tide", "149", "9A"), ("Glass Room", "151", "7A"), ("Second Skin", "150", "8B")]; s = 0 if bar < .9 else 1
        for i, (a, b, e) in enumerate(rows):
            y = 116 + i * 88
            if i == s: g.rounded_rectangle([20, y, 1004, y + 78], 10, fill=(40, 40, 46))
            g.text((44, y + 39), a, font=font(40), fill=INK if i == s else DIM, anchor="lm"); g.text((760, y + 39), b, font=font(38, "Mono-Medium"), fill=INK, anchor="lm"); g.text((890, y + 39), e, font=font(38, "Mono-Medium"), fill=(120, 220, 160), anchor="lm")
        return im
    g.text((104, 50), T["name"], font=font(44, "SemiBold"), fill=INK, anchor="lm"); g.rounded_rectangle([720, 20, 812, 80], 10, fill=(70, 34, 40) if d == 1 else (26, 48, 74)); g.text((766, 50), T["key"], font=font(38, "Mono-Medium"), fill=INK, anchor="mm"); g.text((1004, 50), "150.0", font=font(52, "Mono-Medium"), fill=INK, anchor="rm")
    im.paste(zoomed(k, t, 1024, 250, 5.), (0, 104)); g.rectangle([509, 98, 514, 360], fill=(255, 60, 50)); L = T["beats"] * BEAT
    im.paste(whole(k, 984, 74), (20, 392)); u = 20 + 984 * min(1, t / L); g.rectangle([20, 392, u, 465], outline=None); im.paste(Image.blend(im.crop((20, 392, max(21, int(u)), 466)), Image.new("RGB", (max(1, int(u) - 20), 74), BG), .6), (20, 392)); g.rectangle([u - 2, 384, u + 3, 474], fill=(255, 60, 50))
    r = max(0, L - t); g.text((20, 524), f"-{int(r // 60):02d}:{r % 60:04.1f}", font=font(56, "Mono-Medium"), fill=INK, anchor="lm"); on = bar < 12 if d == 1 else bar >= PLAY; b = int(t / BEAT + 1e-6) % 4
    for i in range(4): g.rounded_rectangle([700 + i * 78, 506, 764 + i * 78, 544], 6, fill=c if on and i == b else (44, 44, 50))
    return im


def platter(d, bar):                                      # pantallita del plato (256 × 256)
    s = 2; im = Image.new("RGB", (512, 512), (4, 4, 5)); g = ImageDraw.Draw(im); T = track(d, bar); c = DECK[d]; g.ellipse([14, 14, 498, 498], outline=tuple(v // 4 for v in c), width=16)
    if T:
        a = pos(d, bar) * 200 % 360 - 90; g.arc([14, 14, 498, 498], a - 22, a + 22, fill=c, width=30); g.text((256, 218), str(d), font=font(170, "SemiBold"), fill=INK, anchor="mm"); g.text((256, 350), "150.0", font=font(74, "Mono-Medium"), fill=DIM, anchor="mm")
    return im.resize((256, 256), Image.LANCZOS)


def level(d, bar):                                        # lo fuerte que suena un deck (0..1), con la caída de un vúmetro
    if d == 2 and bar < PLAY or d == 1 and bar >= 12: return 0.
    W = WAVE["ab"[d - 1]]; i = int(pos(d, bar) * 150); lo = float(control(f"l{d}", bar)) * 2; return float(min(1, max((max(W[0, j] * lo, W[1, j] * .8) * math.exp(-(i - j) / 26) for j in range(max(0, i - 60), min(i + 1, W.shape[1]))), default=0)) * 1.02)


def lamps(kind, bar):
    """Botones encendidos y vúmetros, como dibujo sobre la carátula (RGB, sumado en luz); 6 px por milímetro."""
    k = 5000; w, h = (MIX if kind == "mix" else CDJ)["w"], (MIX if kind == "mix" else CDJ)["d"]; im = Image.new("RGB", (round(w * k), round(h * k))); g = ImageDraw.Draw(im); P = lambda x, y: ((x + w / 2) * k, (h / 2 - y) * k)
    def ring(x, y, r, c, wd=.0016): (u, v), q = P(x, y), r * k; g.ellipse([u - q, v - q, u + q, v + q], outline=tuple(int(a) for a in c), width=round(wd * k))
    def box(x, y, a, b, c): u, v = P(x, y); g.rounded_rectangle([u - a * k / 2, v - b * k / 2, u + a * k / 2, v + b * k / 2], 4, fill=tuple(int(q) for q in c))
    if kind == "mix":
        M = MIX["meter"]; n = 15
        for i, x in enumerate(MIX["ch"]):
            v = level(i + 1, bar) if i < 2 else 0
            for j in range(n): on = v * n > j; c = (255, 40, 30) if j > 12 else (255, 160, 30) if j > 9 else (60, 230, 90); box(x + M["dx"], M["y0"] + (j + .5) * (M["y1"] - M["y0"]) / n, M["w"] * .7, (M["y1"] - M["y0"]) / n * .66, c if on else [q * .1 for q in c])
        for i, x in enumerate(MIX["ch"]):
            if i == (1 if bar >= PLAY - 1 and bar < 6.6 else 9): ring(x, MIX["cue"], .0056, (255, 130, 30), .0012)
        X = MIX["fx"]; ring(X["on"][0], X["on"][1], X["on"][2] * .8, (40, 60, 90)); u, v = P(X["x"], X["scr"][0] + .015); g.text((u, v), "ECHO 1/2", font=font(58, "Mono-Medium"), fill=(150, 170, 190), anchor="mm")
    else:
        d = int(kind[-1]); on = bar < 12 if d == 1 else bar >= PLAY; T = track(d, bar); bl = 1 if on else (.9 if T and int(bar * 2) % 2 == 0 else .18); ring(*CDJ["play"], CDJ["br"] * .8, [q * bl for q in (40, 235, 90)], .0022); ring(*CDJ["cue"], CDJ["br"] * .8, [q * (.25 if on else .9) for q in (255, 140, 30)], .0022)
        for i, c in enumerate([(40, 220, 90), (255, 140, 30), (60, 120, 255), (235, 60, 60), (200, 70, 230), (40, 210, 220), (240, 210, 50), (240, 240, 240)]):
            if T: box(CDJ["hot"]["x0"] + i * CDJ["hot"]["dx"], CDJ["hot"]["y"], CDJ["hot"]["w"] * .8, CDJ["hot"]["h"] * .55, [q * (.7 if i < 4 else .08) for q in c])
        ring(*CDJ["jog"], CDJ["R"] * 1.055, [q * (.55 if on else .12) for q in DECK[d]], .0016)
    return im


TXT = {"es": {"lead": "Manda en las luces", "sim": "Simulación 3D", "low": "graves", "lib": "Biblioteca", "wait": "Sin tema", "fx": "Efecto",
              "role": {"groove": "Ritmo", "peak": "Ritmo", "breakdown": "Breakdown", "buildup": "Subida", "drop": "Drop"}, "efx": {"alternate": "Alternancia", "twinkle": "Destellos suaves", "rise": "Cierre al centro", "off": "Apagón", "flash": "Golpe", "strobe": "Strobe", "pulse": "Latido", "melody": "Melodía", "follow": "Seguimiento", "roll": "Redoble", "wave": "Ola"}, "warn": "Contiene destellos de luz",
              "steps": [(0, "Suena el deck 1 y las luces siguen su ritmo"), (1.35, "Carga el tema siguiente en el deck 2"), (3.7, "Arranca el deck 2 y sube su fader"), (7.3, "Pasa los graves: ahora manda el deck 2"), (8.9, "Baja el deck 1. La sala ya lleva los colores del tema nuevo"), (12, "Breakdown: se va el bombo y la luz se calma"), (13.75, "Golpes sueltos: un destello en cada uno"), (16, "Subida: la luz se cierra hacia el centro"), (19, "Strobe justo antes del drop"), (19.75, "Apagón"), (20, "Drop: media sala se turna con la otra media"), (23.5, "Minidrop: el tema calla y la sala se apaga"), (24, "Vuelve el bombo con otro efecto"), (28, "Melodía: el brillo sube y baja con ella"), (32, "Otra subida"), (32.75, "Seguimiento: una luz recorre cada tira y acelera"), (35.75, "Apagón"), (36, "Segundo drop"), (38.25, "Redoble: la luz da los mismos golpes"), (39, "Y vuelve el bombo"), (41.5, "Otro hueco"), (42, "Ola: la luz cruza la sala")]},
       "en": {"lead": "Leads the lights", "sim": "3D simulation", "low": "bass", "lib": "Browse", "wait": "No track", "fx": "Effect",
              "role": {"groove": "Groove", "peak": "Groove", "breakdown": "Breakdown", "buildup": "Build-up", "drop": "Drop"}, "efx": {"alternate": "Alternate", "twinkle": "Soft twinkle", "rise": "Closing in", "off": "Blackout", "flash": "Hit", "strobe": "Strobe", "pulse": "Pulse", "melody": "Melody", "follow": "Follow", "roll": "Drum roll", "wave": "Wave"}, "warn": "Contains flashing lights",
              "steps": [(0, "Deck 1 is playing and the lights follow its beat"), (1.35, "Load the next track on deck 2"), (3.7, "Start deck 2 and bring its fader up"), (7.3, "Swap the bass: deck 2 now leads"), (8.9, "Deck 1 goes out. The room already wears the new track's colours"), (12, "Breakdown: the kick drops out, the light calms down"), (13.75, "Single hits: one flash for each"), (16, "Build-up: the light closes in on the centre"), (19, "Strobe right before the drop"), (19.75, "Blackout"), (20, "Drop: the two halves of the room take turns"), (23.5, "Mini drop: the track goes quiet, the room goes dark"), (24, "The kick is back with a new effect"), (28, "Melody: the brightness rises and falls with it"), (32, "Another build-up"), (32.75, "Follow: a light runs along each bar and speeds up"), (35.75, "Blackout"), (36, "Second drop"), (38.25, "Drum roll: the light hits every note"), (39, "And the kick returns"), (41.5, "Another gap"), (42, "Wave: the light sweeps the room")]}}
def effect(bar): return [c for c in J["cmds"] if c["fx"] != "sync" and c["t"] <= bar * BAR + 1e-6][-1]["fx"]


def laptop(bar, leds, strips, X):                         # Mixlight abierto en el portátil (1200 × 768)
    im = Image.new("RGB", (1200, 768), BG); g = ImageDraw.Draw(im); L = logo(44); im.paste(L, (34, 26), L); g.text((110, 48), "Mixlight", font=font(42, "SemiBold"), fill=INK, anchor="lm")
    d = lead(bar); g.rounded_rectangle([790, 20, 1166, 78], 12, fill=(30, 30, 35)); g.text((978, 49), X["role"][section(bar)], font=font(34, "SemiBold"), fill=OR, anchor="mm")
    for i in (1, 2):
        y = 104 + (i - 1) * 176; T = track(i, bar); g.rounded_rectangle([30, y, 1170, y + 160], 14, fill=(22, 22, 26), outline=OR if i == d else (44, 44, 50), width=4 if i == d else 2); g.text((56, y + 34), f"{i}  {T['name'] if T else X['wait']}", font=font(32, "SemiBold"), fill=DECK[i], anchor="lm")
        if i == d: g.text((1040, y + 34), X["lead"], font=font(28), fill=OR, anchor="rm")
        if T: im.paste(zoomed("ab"[i - 1], pos(i, bar), 980, 92, 9., (16, 16, 19)), (56, y + 58)); g.rectangle([545, y + 56, 548, y + 152], fill=(255, 60, 50))
        v = float(control(f"f{i}", bar)); g.rounded_rectangle([1090, y + 22, 1100, y + 138], 4, fill=(50, 50, 56)); g.rounded_rectangle([1072, y + 124 - v * 100, 1118, y + 140 - v * 100], 5, fill=INK)
    g.rounded_rectangle([30, 460, 1170, 738], 14, fill=(17, 17, 20))                         # la sala desde arriba: cada tira, con sus colores
    for s, l in zip(strips, leds):
        a, b = np.array(s["a"]), np.array(s["a"]) + np.array(s["x"]) * s["len"]; f = lambda p: (70 + (p[1] - 2.4) / 10.4 * 1060, 599 + p[0] / 3.95 * 112 - (p[2] - 1.8) * 0); n = 16
        for q in range(n):
            u, v = a + (b - a) * q / n, a + (b - a) * (q + 1) / n
            if s["x"][2]: c = f(a); w = 60; o = (q / n - .5) * w; e = [c[0] + o, c[1] - 3, c[0] + o + w / n, c[1] + 3] if s["k"][0] == "w" else [c[0] - 3 + 0, c[1] - 13 + q * 26 / n, c[0] + 5, c[1] - 13 + (q + 1) * 26 / n]
            else: c, z = f(u), f(v); e = [c[0] - 4, min(c[1], z[1]), c[0] + 4, max(c[1], z[1])]
            g.rectangle(e, fill=tuple(int(k) for k in np.maximum(l[q * 3 + 1], 26)))
    return im


def hud(bar, leds, X):
    """Rótulos: arriba, qué está pasando; abajo, los dos decks y lo que hace Mixlight (1920 × 1080, con transparencia)."""
    im = Image.new("RGBA", (1920, 1080)); g = ImageDraw.Draw(im); y0 = 908; d = lead(bar); a = int(255 * min(1, max(0, (bar - .05) / .4)))
    i = [s for s, _ in X["steps"] if s <= bar + 1e-6]; s0 = i[-1]; al = int(255 * min(1, (bar - s0) / .16 + (1 if s0 >= 13.75 else 0))); txt = dict(X["steps"])[s0]
    w = g.textlength(txt, font=font(42, "SemiBold")); g.rounded_rectangle([60, 52, 60 + w + 68, 130], 16, fill=(13, 13, 15, int(al * .84))); g.rounded_rectangle([60, 52, 68, 130], 4, fill=(*OR, al)); g.text((96, 91), txt, font=font(42, "SemiBold"), fill=(*INK, al), anchor="lm")
    L = logo(40); im.alpha_composite(L, (1650, 58)); g.text((1722, 79), "Mixlight", font=font(36, "SemiBold"), fill=(*INK, 255), anchor="lm"); g.text((1860, 124), X["sim"], font=font(24), fill=(*INK, 175), anchor="rm")
    if bar < 3:                                            # aviso para personas fotosensibles
        v = min(1, (3 - bar) / .2); w = g.textlength(X["warn"], font=font(30, "SemiBold")); g.rounded_rectangle([60, 146, 60 + w + 52, 202], 14, fill=(240, 99, 47, int(255 * v))); g.text((86, 174), X["warn"], font=font(30, "SemiBold"), fill=(13, 13, 15, int(255 * v)), anchor="lm")
    for k in (1, 2):
        x = 60 if k == 1 else 1260; T = track(k, bar); on = k == d; g.rounded_rectangle([x, y0, x + 600, y0 + 126], 16, fill=(13, 13, 15, 226), outline=(*OR, 255) if on else (62, 62, 70, 255), width=3 if on else 1)
        g.rounded_rectangle([x + 18, y0 + 14, x + 50, y0 + 46], 7, fill=(*DECK[k], 255)); g.text((x + 34, y0 + 30), str(k), font=font(26, "SemiBold"), fill=(*BG, 255), anchor="mm"); g.text((x + 62, y0 + 30), T["name"] if T else X["wait"], font=font(26, "SemiBold"), fill=(*(INK if T else DIM), 255), anchor="lm")
        if on: g.text((x + 522, y0 + 30), X["lead"], font=font(24), fill=(*OR, 255), anchor="rm")
        if T: im.paste(zoomed("ab"[k - 1], pos(k, bar), 504, 62, 5.), (x + 18, y0 + 54)); g.rectangle([x + 269, y0 + 50, x + 271, y0 + 119], fill=(255, 60, 50, 255))
        v = float(control(f"f{k}", bar)); g.rounded_rectangle([x + 559, y0 + 18, x + 565, y0 + 108], 3, fill=(64, 64, 72, 255)); g.rounded_rectangle([x + 546, y0 + 95 - v * 78, x + 578, y0 + 109 - v * 78], 4, fill=(*INK, 255))
    fx = effect(bar); g.rounded_rectangle([680, y0, 1240, y0 + 126], 16, fill=(13, 13, 15, 226)); g.text((704, y0 + 32), X["role"][section(bar)], font=font(30, "SemiBold"), fill=(*INK, 255), anchor="lm"); g.text((1216, y0 + 32), X["efx"][fx], font=font(25), fill=(*OR, 255), anchor="rm")
    n = len(leds); q = 512 / n                                                                # las 32 tiras, tal como están ahora mismo
    for i in range(n):
        for j in range(12): c = np.maximum(leds[i, j * 4 + 1], 24); g.rectangle([704 + i * q, y0 + 108 - (j + 1) * 4.6, 704 + i * q + q - 5, y0 + 108 - j * 4.6 - .6], fill=(*(int(v) for v in c), 255))
    return im
