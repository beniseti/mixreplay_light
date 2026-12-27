"""Imágenes del anuncio de Wallapop (1080 × 1080): ``python marketing/mixlight/src/wallapop.py``. Necesita Pillow."""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[3]
MEDIA = ROOT / "cloud/rkbx_cloud/web/guides/media"
FONTS = ROOT / "src/rkbx_practice/ui/fonts"
OUT = ROOT / "marketing/mixlight/wallapop"
SIZE = 1080
NO_LED = "Simulación 3D. La tira LED no está incluida."

# archivo, imagen, recorte (x0, y0, x1, y1) o None, título, líneas
CARDS = [
    ("1_columna", "vertical", (0, 176, 816, 776), "Columna para tira LED, impresa en 3D",
     ["En la imagen, una de 30 cm. La tira LED no está incluida.", "Simulación 3D."]),
    ("2_figuras", "figuras", None, "Círculos, marcos, píldoras y zigzag",
     ["1  Círculo de 76 cm     2  De 38 cm     3  De 19 cm     4  Píldora de 98 × 38 cm",
      "5  Línea con desvío     6  Zigzag de 90 cm     7  Marco de 75 × 30 cm",
      "8  Marco redondeado de 49 × 34 cm     9  Círculo en dos mitades", "", NO_LED]),
    ("3_union", "union", (0, 90, 1088, 770), "Módulos de 15 cm que encajan a presión",
     ["Sin pegamento ni tornillos. El cable va por detrás, tapado.", "", "Simulación 3D."]),
    ("4_colgar", "colgar", None, "Colgados de un cable de acero",
     ["Con ganchos impresos, rectos o inclinados a 15°, 30° y 45°.", "", NO_LED]),
    ("5_circulo", "figura", None, "O una figura entera en el techo",
     ["Entre dos cables paralelos.", "", NO_LED]),
    ("6_tubo", "bridas", None, "O atados a un tubo o un truss",
     ["Con piezas para bridas.", "", NO_LED]),
    ("7_sala", "sala", None, "Ejemplo de una sala montada",
     ["Solo se venden los perfiles y sus soportes.", "Tira LED, controlador y fuente no incluidos.", "", "Simulación 3D."]),
]


def font(weight, size):
    return ImageFont.truetype(str(FONTS / f"Geist-{weight}.ttf"), size)


OUT.mkdir(exist_ok=True)
for name, src, crop, title, lines in CARDS:
    im = Image.open(MEDIA / f"{src}.jpg").convert("RGB")
    if crop:
        im = im.crop(crop)
    im = im.resize((SIZE, round(im.height * SIZE / im.width)), Image.LANCZOS)
    card = Image.new("RGB", (SIZE, SIZE), "#0D0D0F")
    card.paste(im, (0, 0))
    d = ImageDraw.Draw(card)
    y = im.height + 48
    d.text((56, y), title, font=font("SemiBold", 50), fill="#F5F5F2")
    y += 84
    for t in lines:
        f = font("Regular", 28 if name == "2_figuras" else 32)
        assert d.textlength(t, font=f) <= SIZE - 100, t
        d.text((56, y), t, font=f, fill="#B9B9BE")
        y += 46 if t else 18
    assert y <= SIZE - 10 and d.textlength(title, font=font("SemiBold", 50)) <= SIZE - 100, name
    card.save(OUT / f"{name}.jpg", quality=90)
    print(name, (OUT / f"{name}.jpg").stat().st_size // 1024, "KB")
