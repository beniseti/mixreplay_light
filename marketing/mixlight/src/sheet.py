"""Hoja de contactos para revisar imágenes: python sheet.py SALIDA.jpg ANCHO imagen…"""
import sys
from PIL import Image
out, w, files = sys.argv[1], int(sys.argv[2]), sys.argv[3:]
ims = [Image.open(f).convert("RGB") for f in files]
ims = [i.resize((w, i.height * w // i.width)) for i in ims]
cols = max(1, 1900 // (w + 8)); rows = -(-len(ims) // cols); h = max(i.height for i in ims)
s = Image.new("RGB", (cols * (w + 8), rows * (h + 8)), "#555")
for k, i in enumerate(ims): s.paste(i, (k % cols * (w + 8), k // cols * (h + 8)))
s.save(out, quality=85)
