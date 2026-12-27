"""Genera el icono de la app (logo de la web: cuatro barras cian / magenta sobre fondo oscuro).

    python packaging/make_icon.py [mixlight]

Escribe `packaging/app.ico` (16-256 px; lo usan PyInstaller y los instaladores de Inno Setup),
`src/rkbx_practice/ui/assets/app_icon.png` (icono de las ventanas) y el de la web:
`packaging/app_mixlight.ico` + `ui/assets/app_icon_mixlight.png` (Mixlight, dos haces de luz; también
`src/rkbx_lights/web/mixlight-icon.png` y `mixlight-touch-icon.png`, para sus páginas web),
`cloud/rkbx_cloud/web/favicon.ico` (16-48 px), `icon.png` (256 px) y `apple-touch-icon.png` (180 px). Necesita Pillow solo para
generarlos: los archivos van en el repositorio y la app no depende de Pillow.
"""

from __future__ import annotations

import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parents[1]
BG = (14, 12, 22, 255)          # panel de la web (#0E0C16)
BORDER = (42, 38, 56, 255)      # #2A2638
CYAN = (34, 229, 255)
PINK = (255, 43, 214)
BARS = ((0.40, CYAN), (1.0, PINK), (0.65, CYAN), (0.85, PINK))   # como neon.LogoMark
PINK_LIGHT = (255, 138, 235)
ORANGE, ORANGE_LIGHT = (240, 99, 47), (255, 154, 108)   # Pantone 17-1363 Exuberant Orange
ML_BG, ML_BORDER = (20, 20, 23, 255), (46, 46, 52, 255)
# Logo de Mixlight en una caja de 100 x 72: los mismos puntos que rkbx_lights/web/logo.svg y neon.BEAMS
ML_BEAMS = ((((24, 0), (38, 0), (70, 72), (0, 72)), ORANGE_LIGHT), (((76, 0), (62, 0), (30, 72), (100, 72)), ORANGE),
            (((50, 27), (70, 72), (30, 72)), (255, 243, 234)))
SIZES = (16, 20, 24, 32, 40, 48, 64, 128, 256)


def draw(size: int, bars_spec=BARS) -> Image.Image:
    s = 4                                   # supermuestreo para bordes suaves
    n = size * s
    img = Image.new("RGBA", (n, n), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    radius = round(n * 0.22)
    d.rounded_rectangle((0, 0, n - 1, n - 1), radius=radius, fill=BG,
                        outline=BORDER if size >= 32 else None, width=max(1, n // 64))
    # Barras: en los tamaños pequeños, más gruesas para que se lean
    bar = n * (0.13 if size >= 32 else 0.15)
    gap = n * (0.075 if size >= 32 else 0.06)
    total = 4 * bar + 3 * gap
    x0 = (n - total) / 2
    max_h = n * 0.62
    glow = Image.new("RGBA", (n, n), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    bars = Image.new("RGBA", (n, n), (0, 0, 0, 0))
    bd = ImageDraw.Draw(bars)
    for i, (frac, color) in enumerate(bars_spec):
        h = max_h * frac
        x = x0 + i * (bar + gap)
        y = (n - h) / 2
        box = (x, y, x + bar, y + h)
        bd.rounded_rectangle(box, radius=bar / 2, fill=color + (255,))
        if size >= 32:
            gd.rounded_rectangle((x - bar * 0.35, y - bar * 0.35, x + bar * 1.35, y + h + bar * 0.35),
                                 radius=bar, fill=color + (110,))
    if size >= 32:
        img.alpha_composite(glow.filter(ImageFilter.GaussianBlur(n * 0.035)))
    img.alpha_composite(bars)
    # Que el brillo no salga del cuadrado redondeado
    mask = Image.new("L", (n, n), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, n - 1, n - 1), radius=radius, fill=255)
    img.putalpha(Image.composite(img.getchannel("A"), Image.new("L", (n, n), 0), mask))
    return img.resize((size, size), Image.LANCZOS)


def draw_mixlight(size: int, rounded: bool = True) -> Image.Image:
    """Icono de Mixlight: dos haces de luz que se cruzan y forman una M (como web/logo.svg), planos."""
    s = 8
    n = size * s
    img = Image.new("RGBA", (n, n), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    if rounded:
        d.rounded_rectangle((0, 0, n - 1, n - 1), radius=round(n * 0.22), fill=ML_BG,
                            outline=ML_BORDER if size >= 32 else None, width=max(1, n // 128))
    else:
        d.rectangle((0, 0, n, n), fill=ML_BG)
    k = n * (0.69 if size >= 48 else 0.84) / 100            # en pequeño, casi todo el ancho para que se lea
    for pts, color in ML_BEAMS:
        d.polygon([(n / 2 + (x - 50) * k, n / 2 + (y - 36) * k) for x, y in pts], fill=color)
    return img.resize((size, size), Image.LANCZOS)


def mixlight() -> None:
    """Iconos de Mixlight: el programa (edición «solo Mixlight») y sus páginas web."""
    frames = [draw_mixlight(s) for s in SIZES]
    ico = ROOT / "packaging" / "app_mixlight.ico"
    frames[-1].save(ico, format="ICO", sizes=[(s, s) for s in SIZES], append_images=frames[:-1])
    png = ROOT / "src" / "rkbx_practice" / "ui" / "assets" / "app_icon_mixlight.png"
    frames[-1].save(png)
    web = ROOT / "src" / "rkbx_lights" / "web"
    frames[-1].save(web / "mixlight-icon.png")
    draw_mixlight(180, rounded=False).convert("RGB").save(web / "mixlight-touch-icon.png")   # iOS: sin transparencia
    print(f"Escritos {ico}, {png} y los iconos de la web de Mixlight")


def main() -> None:
    frames = [draw(s) for s in SIZES]
    ico = ROOT / "packaging" / "app.ico"
    frames[-1].save(ico, format="ICO", sizes=[(s, s) for s in SIZES],
                    append_images=frames[:-1])
    png = ROOT / "src" / "rkbx_practice" / "ui" / "assets" / "app_icon.png"
    frames[-1].save(png)
    web = ROOT / "cloud" / "rkbx_cloud" / "web"
    small = [f for f in frames if f.width <= 48]
    small[-1].save(web / "favicon.ico", format="ICO", sizes=[(f.width, f.width) for f in small],
                   append_images=small[:-1])
    frames[-1].save(web / "icon.png")
    # iOS no usa transparencia: fondo del panel en todo el cuadrado
    touch = Image.new("RGBA", (180, 180), BG)
    touch.alpha_composite(draw(180))
    touch.convert("RGB").save(web / "apple-touch-icon.png")
    print(f"Escritos {ico}, {png} y los iconos de la web")
    mixlight()


if __name__ == "__main__":
    mixlight() if sys.argv[1:] == ["mixlight"] else main()      # «mixlight»: solo los suyos
