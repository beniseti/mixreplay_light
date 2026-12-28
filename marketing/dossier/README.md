# Dossier de prensa de MixReplay

- `MixReplay_Dossier_ES.pdf` y `MixReplay_Press_Kit_EN.pdf`: 8 páginas A4 apaisadas, para prensa, blogs y creadores.
- Para academias hay otro, en `marketing/academias/`.

## Rehacerlo

Desde la carpeta del proyecto, primero las capturas (solo si ha cambiado la página de revisión) y después los PDF:

```
.venv\Scripts\python.exe marketing\dossier\src\shots.py es
.venv\Scripts\python.exe marketing\dossier\src\shots.py en
python marketing\dossier\src\make_pdf.py
```

- Los textos de los dos idiomas están en `src/make_pdf.py`. Los precios y los límites salen del servidor (`cloud/rkbx_cloud/settings.py`).
- `shots.py` usa una grabación de `history/` de este PC (está fuera de git) y hacen falta ffmpeg y Chrome.
- La captura de la app y la del panel del profesor son las del dossier para academias.
- Las imágenes de Instagram (`python marketing\instagram\render.py`) y el reel (`python marketing\reel\make_reel.py`) usan lo mismo.
