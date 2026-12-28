# Campaña de Mixlight

| Archivo | Para qué |
|---|---|
| `index.html` | **Empieza por aquí** (doble clic): todas las piezas con su pie, botón de copiar y sitio para anotar cambios |
| [plan_campana.md](plan_campana.md) | A quién va, qué se le pide, cómo se mide y qué hacer con los clubs |
| [cuenta_instagram.md](cuenta_instagram.md) | Datos para crear la cuenta: usuario, nombre, bio, enlace, destacadas |
| [calendario.md](calendario.md) | Seis semanas de publicaciones, con el pie de cada una para copiar |
| [guiones_moviles.md](guiones_moviles.md) | Cinco reels para grabar con el móvil y las tiras de verdad |
| [enlaces.md](enlaces.md) | Qué enlace va en cada sitio y dónde se ven los resultados |
| [otras_redes.md](otras_redes.md) | Textos para TikTok, YouTube y Facebook, anuncio y correo de lanzamiento |
| `reels/` | Seis vídeos (1080 × 1920, con música) y la portada de cada uno |
| `posts/` | Tres carruseles (A, B, C) y cuatro imágenes sueltas (1080 × 1440) |
| `cabina/` | Una mezcla entera vista por el DJ, con lo que hacen las luces en cada momento (1920 × 1080, 70 s, en español e inglés; **con strobe**, y avisa al empezar) y sus portadas |
| `historias/` · `perfil/` | Tres historias (1080 × 1920), la foto de perfil y las portadas de las destacadas |
| `salas/` | Hoja A4 en PDF para clubs y colectivos, en español e inglés, con QR |
| `wallapop/` | Dos anuncios de perfiles impresos (columna y letrero) con sus imágenes y las normas de Wallapop |

Las imágenes y los textos de Instagram van en inglés, como en la cuenta de MixReplay.

## Rehacer los vídeos o las imágenes

Todo sale de `src/` con la escena 3D y cuatro de los escenarios de ejemplo de la web (Habitación, Discoteca, Club y Rave) y las luces que genera Mixlight de verdad. En PowerShell, desde la carpeta del proyecto:

```powershell
python marketing\mixlight\src\make_tracks.py
python marketing\mixlight\src\render.py
python marketing\mixlight\src\render.py --covers
python marketing\mixlight\src\posts.py --stills
python marketing\mixlight\src\make_page.py
```

1. `make_tracks.py` crea la música (dos temas hechos con código, sin derechos de nadie) y sus luces.
2. `render.py` graba los seis reels (unos 3 minutos); con `--covers`, las portadas. Para uno solo: `render.py 04_blackout`.
3. `posts.py` hace las imágenes, las portadas de las destacadas y los PDF para salas.
4. `make_page.py` rehace `index.html` con los pies de los documentos.

Los textos y los planos de los reels están en `src/reels.py`; los de las imágenes, en `src/posts.py`.

**Los reels van sin estrobos**, por las personas fotosensibles: donde la app haría uno, el vídeo enseña la subida normal. Mixlight en directo sí los usa.

## Rehacer el vídeo de la cabina

`cabina/` se dibuja con el mismo trazador de rayos que el vídeo de clubs y la guía de montaje. La mezcla (dos temas propios y lo que hace el DJ con los faders y los graves) está en `src/cabina/mix.py`; las luces son las que manda el motor de Mixlight con esa mezcla.

```powershell
python marketing\mixlight\src\cabina\mix.py
python marketing\mixlight\src\cabina\gear.py
python marketing\mixlight\src\cabina\hands.py
python marketing\mixlight\src\cabina\atlas.py
python marketing\mixlight\src\cabina\build_pt.py
python marketing\mixlight\src\cabina\trace.py
node marketing\mixlight\src\cabina\leds.mjs
python marketing\mixlight\src\cabina\cut.py --pack
python marketing\mixlight\src\cabina\cut.py
```

- `trace.py` tarda cerca de hora y media con una RTX 2060 y ocupa unos 14 GB en `src/cabina/build` (fuera de git). Si se para, sigue por donde iba. **Al cambiar la escena, o la mezcla antes del compás 12 (hasta ahí se ven las manos, dibujadas con sus luces), hay que borrar `build/hdr`, `build/crowd` y los `.npy`**; los textos, las pantallas, la cámara y el brillo se cambian solo con `cut.py`. La música y los efectos del compás 12 en adelante, con `mix.py` (borrando antes `build/b.wav`), `leds.mjs` y `cut.py`: cerca de una hora.
- `cut.py --look 5 7.9 25` saca solo esos compases, para probar.
- Equipo sin marca y música sin derechos de nadie. **A diferencia de los reels, este vídeo lleva strobe** (y un redoble), porque enseña los efectos: duran entre 0,4 y 1,2 s y el rótulo «Contiene destellos de luz» sale al empezar. Si se corta un trozo con ellos, tiene que llevar el mismo aviso. El strobe va a 7,5 destellos por segundo y no a 16, que a 30 fotogramas por segundo saldrían a saltos.
