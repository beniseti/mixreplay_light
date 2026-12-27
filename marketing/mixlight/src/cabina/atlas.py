"""Vídeo de la cabina, 2/4: las carátulas de los aparatos (build/atlas.png), dibujadas a medida con gear.py."""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
from gear import CDJ, MIX

HERE = Path(__file__).resolve().parent; FONTS = HERE.parents[3] / "src/rkbx_lights/web/fonts"; N, S = 4096, 2
im = Image.new("RGB", (N, N), (40, 40, 41)); g = ImageDraw.Draw(im); INK, DIM, PLATE = (205, 205, 208), (150, 150, 152), (38, 38, 39)
font = lambda px, w="Medium": ImageFont.truetype(str(FONTS / f"Geist-{w}.ttf"), int(px))


class Face:                                             # x, y en metros desde el centro del aparato
    def __init__(self, uv, w, d): self.x0, self.y0, self.x1, self.y1 = uv[0] * N, (1 - uv[3]) * N, uv[2] * N, (1 - uv[1]) * N; self.w, self.d = w, d; self.k = (self.x1 - self.x0) / w; g.rectangle([self.x0, self.y0, self.x1, self.y1], fill=PLATE)
    def p(self, x, y): return (self.x0 + (x / self.w + .5) * (self.x1 - self.x0), self.y0 + (.5 - y / self.d) * (self.y1 - self.y0))
    def text(self, x, y, s, mm=3, col=INK, w="Medium", a="mm"): g.text(self.p(x, y), s, font=font(mm * 1.45 * self.k / 1000, w), fill=col, anchor=a)
    def line(self, a, b, mm=.4, col=DIM): g.line([self.p(*a), self.p(*b)], fill=col, width=max(1, round(mm * 1.8 * self.k / 1000)))
    def ring(self, x, y, r, mm=.5, col=DIM, a0=0, a1=360): (u, v), q = self.p(x, y), r * self.k; g.arc([u - q, v - q, u + q, v + q], a0, a1, fill=col, width=max(1, round(mm * self.k / 1000)))
    def box(self, x, y, w, h, col, r=1): (u, v) = self.p(x, y); w, h = w * self.k / 2, h * self.k / 2; g.rounded_rectangle([u - w, v - h, u + w, v + h], r * self.k / 1000, fill=col)


f = Face((0, .5, .36, 1), CDJ["w"] - .01, CDJ["d"] - .01)
f.text(*[CDJ["cue"][0], CDJ["cue"][1] + .0235], "CUE", 3.4, w="SemiBold"); f.text(CDJ["play"][0], CDJ["play"][1] - .0225, "PLAY / PAUSE", 2.7, w="SemiBold")
for (x, y), s in zip(CDJ["small"], ["TRACK", "SEARCH", "SLIP", "RESET", "SYNC"]): f.text(x, y + .0115, s, 2.3, DIM)
for i in range(8): f.text(CDJ["hot"]["x0"] + i * CDJ["hot"]["dx"], CDJ["hot"]["y"] - .0095, "ABCDEFGH"[i], 2.6)
T = CDJ["tempo"]; f.text(T["x"], T["y"] + .072, "TEMPO", 2.6, w="SemiBold")
for i in range(-5, 6): y = T["y"] + i * T["len"] / 10; f.line((T["x"] + .0135, y), (T["x"] + (.0195 if i % 5 == 0 else .017), y), .35, INK if i == 0 else DIM)
f.text(T["x"] + .0185, T["y"] - .064, "+", 3); f.text(T["x"] + .0185, T["y"] + .064, "−", 3); f.text(CDJ["sel"][0], CDJ["sel"][1] - .019, "BROWSE", 2.2, DIM)
R = CDJ["R"]; f.ring(*CDJ["jog"], R * 1.1, .5)

m = Face((.37, .5, .73, 1), MIX["w"] - .01, MIX["d"] - .01); names = {"trim": "TRIM", "hi": "HI", "mid": "MID", "low": "LOW", "color": "COLOR"}
for i, x in enumerate(MIX["ch"]):
    m.text(x + .002, .210, str(i + 1), 6, w="SemiBold")
    for k, y in MIX["knobs"].items():
        for a in range(11): import math; t = math.radians(-135 + a * 27); r0, r1 = .0147, (.0172 if a % 5 == 0 else .016); m.line((x + math.sin(t) * r0, y + math.cos(t) * r0), (x + math.sin(t) * r1, y + math.cos(t) * r1), .35, INK if a % 5 == 0 else DIM)
        m.text(x, y - .0175, names[k], 2.3, INK)
    m.text(x + .0135, MIX["cue"], "CUE", 2.2, DIM, a="lm")
    F = MIX["fader"]
    for a in range(11): y = F["y"] + (a / 10 - .5) * F["len"]; [m.line((x + s * .0135, y), (x + s * (.0185 if a % 5 == 0 else .0165), y), .35, INK if a % 5 == 0 else DIM) for s in (-1, 1)]
    if i: m.line(((x + MIX["ch"][i - 1]) / 2, -.16), ((x + MIX["ch"][i - 1]) / 2, .205), .25, (70, 70, 75))
X = MIX["xf"]; m.text(X["x"] - .048, X["y"], "A", 3.4, w="SemiBold"); m.text(X["x"] + .048, X["y"], "B", 3.4, w="SemiBold")
q = MIX["fx"]; m.box(q["scr"][0] - .043, q["scr"][0], .001, .001, PLATE); m.text(q["x"], .210, "BEAT FX", 3, w="SemiBold"); m.box(q["x"], q["scr"][0] + .015, q["scr"][1], q["scr"][2], (7, 7, 7), 1.5)
for (x, y, r), s in zip(q["knobs"], ["SELECT", "TIME", "LEVEL / DEPTH"]): m.text(x, y - r - .0085, s, 2.2, INK)
m.text(q["on"][0], q["on"][1] - .0225, "ON / OFF", 2.4, INK)

# teclado del portátil (en su trozo del atlas)
x0, y0, x1, y1 = .74 * N, 0, N, .3 * N; g.rectangle([x0, y0, x1, y1], fill=(150, 151, 156)); W, H = x1 - x0, y1 - y0; g.rounded_rectangle([x0 + W * .05, y0 + H * .05, x1 - W * .05, y0 + H * .56], 14, fill=(22, 22, 24))
for r in range(6):
    n = 14 if r < 5 else 9; xs = [i / 14 for i in range(15)] if r < 5 else [0, .09, .18, .27, .66, .75, .83, .91, 1]
    for a, b in zip(xs, xs[1:]): h = H * .485 / 6; g.rounded_rectangle([x0 + W * (.057 + .886 * a) + 3, y0 + H * .057 + r * h + 3, x0 + W * (.057 + .886 * b) - 3, y0 + H * .057 + (r + 1) * h - 3], 6, fill=(46, 46, 50))
g.rounded_rectangle([x0 + W * .31, y0 + H * .62, x1 - W * .31, y0 + H * .96], 12, fill=(138, 139, 144)); im.save(HERE / "build/atlas.png")
