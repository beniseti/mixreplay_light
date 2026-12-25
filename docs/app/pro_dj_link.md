# Mixlight con CDJ y USB: Pro DJ Link

Estudio del 25 de diciembre de 2026. **Nada está programado ni probado con equipos nuestros**: sale de la
documentación pública de quienes han descifrado el protocolo (enlaces al final). AlphaTheta no lo publica.

## En resumen

- Los reproductores conectados por cable de red (LINK) dicen qué tema tiene cada uno, por dónde va y a qué tempo.
- **No hay que analizar el USB**: el análisis de Rekordbox (rejilla, frases y forma de onda) va grabado en el propio
  USB, y el reproductor deja leerlo por la red. Es el mismo que ya usa Mixlight.
- **Rekordbox puede seguir en el ordenador** y también se entera de lo que pasa en los reproductores (apartado
  siguiente). Es lo que prefiere el usuario. Leer la red sin Rekordbox es la otra vía; las dos a la vez en el mismo
  ordenador se estorban, porque quieren los mismos puertos (UDP 50000-50002), salvo escuchando con Npcap.
- **No se transmite la posición de los faders ni los EQ.** La mesa solo dice si cada canal se oye o no («on air»).
  Hay que decidir de otra manera qué deck manda.

## Con Rekordbox en el ordenador de la sala

| Cómo se pincha | Qué sabe Rekordbox | Mixlight |
|---|---|---|
| **Modo Performance**: controladora, o CDJ por USB al ordenador, con o sin pantalla | Todo: los decks son suyos y las pantallas repiten lo que hace | Como hoy. Los temas de un USB abierto en ese Rekordbox no están en su biblioteca: hoy, efecto básico. Con mesa aparte, falta ver si se leen los faders |
| **CDJ con su USB, unidos por LINK**, y Rekordbox en iluminación → pestaña «PRO DJ LINK LIGHTING» | Por cada reproductor: si suena, su frase y si se oye por la mesa; y elige solo cuál manda | Por probar: leerlo de la memoria de Rekordbox. Son otros datos que los de los decks, así que hay que calibrarlos con un CDJ delante |
| **LINK EXPORT**: los CDJ cargan temas de la biblioteca del ordenador | Sirve los temas; el manual no dice qué muestra de cada reproductor | Por probar |

La pestaña está en la guía oficial de iluminación (7.2.19, capítulo 11): se activa en Preferencias → Extensiones →
Iluminación → «Use PRO DJ LINK Lighting». La frase la manda el reproductor, así que **no hay que analizar el USB**; el
tema tiene que llevar el análisis de frases hecho en Rekordbox. Una respuesta del foro de Pioneer decía que solo
funciona con CDJ-3000, y otros lo han visto con la OPUS-QUAD. No está comprobado que Rekordbox guarde en memoria la
posición y qué tema es, que es lo que necesita Mixlight.

## Qué se recibe por la red

| Dato | Cómo llega |
|---|---|
| Equipos conectados | UDP 50000, cada 1,5-2 s |
| Tema cargado (número en la biblioteca del USB, reproductor y ranura) | UDP 50002, cada 200 ms. Solo a quien se anuncia en la red como un equipo más |
| Play o pausa, tempo, pitch, master, número de beat | UDP 50002 |
| Cada beat, en el momento en que cae | UDP 50001 |
| Posición exacta, cada 30 ms, también parado o con scratch | UDP 50001, **solo CDJ-3000 y posteriores** |
| Canal que se oye («on air») | La mesa, si también está en la red y es compatible |
| Fader, EQ, efectos | **No se transmite.** Comprobado por otros en una XDJ-AZ mirando todos los bytes |

Del USB, por la red y solo leyendo (NFS): la biblioteca (`export.pdb`, o `exportLibrary.db` en los equipos nuevos)
y los ANLZ de cada tema. La alternativa es preguntar tema a tema al reproductor, pero eso exige ocupar un número
de reproductor (1-4), que con cuatro equipos no queda libre.

## Qué equipos

| Equipo | Qué se espera |
|---|---|
| CDJ-3000 | Lo mejor: posición exacta. Con la CDJ-3000X, otro programa solo recibe de momento tempo y tiempo, sin el tema |
| CDJ-2000NXS2, CDJ-2000NXS, XDJ-1000 y MK2, XDJ-700 | Bien: la posición se calcula con cada beat y la rejilla |
| XDJ-XZ | Bien, con sus rarezas. También por el cable USB al ordenador |
| XDJ-AZ | Bien con 2 decks; en modo de 4, otro programa ya lo hace en Windows |
| OPUS-QUAD | A medias: no deja leer el USB por la red. **Aquí sí hay que pasar antes el USB por el ordenador** |
| XDJ-RX, XDJ-RX2 | **No.** Su LINK es solo para Rekordbox, y hay avisos de que se bloquean con estos programas |
| XDJ-RX3, XDJ-RR | No tienen puerto de red |
| OMNIS-DUO, XDJ-AN | Solo Wi-Fi; sin comprobar |

Temas sin analizar en Rekordbox: el CDJ-3000 los analiza solo y se le puede pedir. En los demás no hay rejilla ni
frases, así que tendrían el efecto básico.

## Qué deck manda, sin faders

Hoy manda el fader más alto. Con «on air» no basta con «el último que entró»: el canal cuenta como abierto en cuanto
el fader sube un poco, y las luces saltarían al tema nuevo al empezar la mezcla. Propuesta, por probar:

1. Si solo se oye un deck, manda ese.
2. Si se oyen dos, sigue mandando el que estaba, hasta que deja de oírse o el nuevo llega a su drop.
3. Sin mesa en la red: el que está en play. Con dos, el que marca el tempo (master).

La DJM-900SRT envía los faders por MIDI (USB). Si la DJM-900NXS2 y la DJM-A9 también lo hacen con USB en los
reproductores, se recuperaría la regla de siempre; no está confirmado.

## Cómo encaja en la app

- Un programa de DJ más en `dj/` («Pro DJ Link»), con su fuente en vivo. Mixlight solo usa `LiveSnapshot`.
- Los temas entran en la biblioteca al cargarse, como ya pasa con VirtualDJ.
- pyrekordbox 0.5.0, que ya usamos, lee los ANLZ y `exportLibrary.db`. Faltan el lector de `export.pdb`, el cliente
  de NFS y los paquetes: se pueden hacer sin dependencias nuevas.
- `requirements.py` exige hoy posición y fader: aquí el fader sería «on air».
- **Solo leer.** Nada de mandar play, sync ni cargas, que el protocolo permite.
- Ojo con las licencias: beat-link y dysentery son EPL y hay otros con GPL; usarlos como referencia, sin copiar.

En la sala: el ordenador de Mixlight va por cable al switch de los reproductores y por Wi-Fi a los controladores.

## Orden propuesto

0. **Primero, con Rekordbox:** (a) ya, sin CDJ: abrir un USB en Rekordbox, cargar un tema suyo y ver qué lee la app;
   (b) con un CDJ-3000 por LINK y la pestaña de iluminación: ver si están en memoria el tema, la posición y «on air».
   Si (b) sale bien, lo de abajo no hace falta para los CDJ-3000. Si no, o para otros modelos:


1. Lectura de paquetes, NFS y `export.pdb`, con pruebas y un simulador de CDJ (hay uno en Python, Deckbench, Apache 2.0;
   no simula el USB). No hace falta ningún equipo.
2. Lectura directa de un USB pinchado en el ordenador. Sirve para los de un DJ en el Rekordbox de la sala y para la OPUS-QUAD.
3. Una tarde con dos CDJ y su mesa: tema, posición, «on air» y USB de verdad.
4. Ajustar qué deck manda con mezclas reales. Solo entonces, anunciarlo en la web.

## Fuentes

- [DJ Link Ecosystem Analysis](https://djl-analysis.deepsymmetry.org/djl-analysis/packets.html) (Deep Symmetry): paquetes, posición, «on air», metadatos.
- [beat-link](https://github.com/Deep-Symmetry/beat-link): compatibilidad, USB por NFS, aviso sobre las XDJ-RX.
- [prolink-monitor](https://github.com/fidow/prolink-monitor): XDJ-AZ en Windows; los faders no se transmiten.
- [OPUS-QUAD](https://github.com/kyleawayan/opus-quad-pro-dj-link-analysis).
- [Deckbench](https://github.com/commit-collective/deckbench): simulador.
- [LJ-Link](https://github.com/skyplayser/LJ-Link): qué equipos le funcionan y qué no.
- [Guía de iluminación de Rekordbox 7.2.19](https://cdn.rekordbox.com/files/20260825084250/rekordbox-7219_lighting_operation_guide_EN.pdf) (capítulo 11) y [hilo del foro sobre CDJ-3000](https://community.pioneerdj.com/hc/en-us/community/posts/22977958712985).
- [Equipos con LINK](https://rekordbox.com/en/support/faq/connecting-to-dj-units/) (rekordbox.com; la tabla es de la app para móvil).
