"""Versiones 4:5 (1080 x 1350) para Meta, que recorta las de 3:4. La cuadrícula del perfil enseña el centro (3:4), así que ahí
va la pieza entera; los lados llevan un poco de la vecina (trípticos) o el mismo fondo (carrusel).

    python marketing/mixreplay/src/meta45.py      -> marketing/mixreplay/meta/
"""
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "mixreplay" / "meta"
W, H = 1080, 1350


def widen(img: Image.Image, tiles: int) -> list[Image.Image]:
    w = round(tiles * H * 3 / 4)
    a = np.asarray(img.convert("RGB").resize((w, H), Image.LANCZOS))
    side = (W - H * 3 / 4) / 2
    pad = int(np.ceil(side))
    a = np.pad(a, ((0, 0), (pad, pad), (0, 0)), mode="edge")
    starts = [round(i * H * 3 / 4 - side + pad) for i in range(tiles)]
    return [Image.fromarray(a[:, max(0, min(s, a.shape[1] - W)):][:, :W]) for s in starts]


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    for name in ("logo", "app", "replay", "pasos"):
        parts = [Image.open(ROOT / "instagram" / "cuadricula" / f"{name}_{i}.png").convert("RGB") for i in (1, 2, 3)]
        whole = Image.new("RGB", (3 * parts[0].width, parts[0].height))
        for i, p in enumerate(parts):
            whole.paste(p, (i * p.width, 0))
        for i, im in enumerate(widen(whole, 3), 1):
            im.save(OUT / f"{name}_{i}.png")
    for i in range(1, 7):
        widen(Image.open(ROOT / "mixreplay" / "posts" / f"check_{i}.png"), 1)[0].save(OUT / f"check_{i}.png")
