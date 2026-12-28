# Dossier para academias

- `MixReplay_Academias_ES.pdf` y `MixReplay_Academies_EN.pdf`: 10 páginas A4 apaisadas, para enviar por correo (1,5 MB).
- **No enviar hasta que el servidor tenga desplegados el panel del profesor y las lecciones**: el dossier los enseña.
- La mezcla de las capturas es una grabación real; la academia, los alumnos y las notas son de ejemplo, y el dossier lo dice.
- El QR y el enlace llevan `utm_source=dossier`: sus visitas y cuentas salen en el panel (Métricas).

Para rehacerlo, desde la raíz del proyecto:

1. Capturas de la web, `es` y `en` (usan una sesión de `history/` de este PC): `.venv/Scripts/python.exe marketing/academias/src/shots_web.py es`
2. Captura de la app, `es` y `en`: `.venv/Scripts/python.exe marketing/academias/src/shot_app.py es`
3. Los dos PDF: `python marketing/academias/src/make_pdf.py`

La promoción de lanzamiento sale en la portada y en la página de precios, con los datos de `settings.py`; pasada su fecha,
al rehacer el dossier ya no sale.

Los textos están en `make_pdf.py`. Los precios salen de `cloud/rkbx_cloud/settings.py`: si cambian, repetir el paso 3.
