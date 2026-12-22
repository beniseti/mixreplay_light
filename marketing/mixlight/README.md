# Campaña de Mixlight

| Archivo | Para qué |
|---|---|
| [plan_campana.md](plan_campana.md) | A quién va, qué se le pide, cómo se mide y qué hacer con los clubs |
| [cuenta_instagram.md](cuenta_instagram.md) | Datos para crear la cuenta: usuario, nombre, bio, enlace, destacadas |
| [calendario.md](calendario.md) | Seis semanas de publicaciones, con el pie de cada una para copiar |
| [guiones_moviles.md](guiones_moviles.md) | Cinco reels para grabar con el móvil y las tiras de verdad |
| [enlaces.md](enlaces.md) | Qué enlace va en cada sitio y dónde se ven los resultados |
| `reels/` | Seis vídeos (1080 × 1920, con música) y la portada de cada uno |
| `posts/` | Tres carruseles (A, B, C) y cuatro imágenes sueltas (1080 × 1440) |
| `historias/` · `perfil/` | Tres historias (1080 × 1920) y la foto de perfil |

Las imágenes y los textos de Instagram van en inglés, como en la cuenta de MixReplay.

## Rehacer los vídeos o las imágenes

Todo sale de `src/` con la escena 3D de la web y las luces que genera Mixlight de verdad. En PowerShell, desde la carpeta del proyecto:

```powershell
python marketing\mixlight\src\make_tracks.py
python marketing\mixlight\src\render.py
python marketing\mixlight\src\render.py --covers
python marketing\mixlight\src\posts.py --stills
```

1. `make_tracks.py` crea la música (dos temas hechos con código, sin derechos de nadie) y sus luces.
2. `render.py` graba los seis reels (unos 3 minutos); con `--covers`, las portadas. Para uno solo: `render.py 04_blackout`.
3. `posts.py` hace las imágenes.

Los textos y los planos de los reels están en `src/reels.py`; los de las imágenes, en `src/posts.py`.

**Los reels van sin estrobos**, por las personas fotosensibles: donde la app haría uno, el vídeo enseña la subida normal. Mixlight en directo sí los usa.
