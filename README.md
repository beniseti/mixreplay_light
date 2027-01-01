# MixReplay y Mixlight

Dos programas para Windows que funcionan junto al programa de DJ (**Rekordbox**, **Serato DJ**, **Mixxx** y,
en pruebas y con licencia Pro, **VirtualDJ**):

- **MixReplay** graba tus sesiones con su análisis: el sonido, los temas de cada deck, cada transición,
  fader cut, bass swap, loop, efecto y salto, y cómo se movieron los faders y el ecualizador. Se escuchan en el
  navegador viendo la mesa moverse, y se pueden subir a la web (<https://mixreplay.com>) y compartir con un
  enlace. También prepara la práctica: ordena una playlist por BPM y tonalidad, tacha lo que cargas y sugiere
  el siguiente tema.
- **Mixlight** mueve tiras LED al ritmo de lo que suena, con el análisis de cada tema (frases, subidas, drops)
  y controladores ESP32 por Wi-Fi.

Además están el servidor de la web (`cloud/`), con cuentas, planes, academias y la tienda de Mixlight, y el
programa de los controladores (`esp32/`).

Diseño y decisiones: ver [CLAUDE.md](CLAUDE.md).

| Guía | Para qué |
|---|---|
| [docs/app/ajustes.md](docs/app/ajustes.md) | Qué ajustes se pueden tocar y qué hace cada uno |
| [docs/app/calibrar_rekordbox.md](docs/app/calibrar_rekordbox.md) | Calibrar una versión nueva de Rekordbox |
| [docs/app/otros_programas_dj.md](docs/app/otros_programas_dj.md) | Mixxx, Serato DJ y VirtualDJ: qué se lee de cada uno |
| [docs/app/controles_rekordbox.md](docs/app/controles_rekordbox.md) | La lista de controles de Rekordbox por su nombre |
| [docs/luces/protocolo_luces.md](docs/luces/protocolo_luces.md) | Órdenes que reciben los controladores de luces |
| [docs/luces/pcb_luces_80w.md](docs/luces/pcb_luces_80w.md) | La placa de los controladores: piezas, montaje y cables |
| [docs/luces/corriente_mixlight.md](docs/luces/corriente_mixlight.md) | Límites de corriente de fuente, placa, cables y tiras |
| [esp32/README.md](esp32/README.md) · [cloud/README.md](cloud/README.md) · [packaging/README.md](packaging/README.md) | Controlador, servidor e instaladores |
| [marketing/](marketing/) | Dossieres, campañas y textos |

## Instalación (Windows 10/11, Python 3.11+)

Hace falta [Git](https://git-scm.com/download/win), [Python 3.11 o posterior](https://www.python.org/downloads/windows/)
(probado con 3.12) y, para usarlo con tu música, uno de los programas de DJ de arriba (para probar sin ninguno, ver
«Probar sin programa de DJ ni cuenta»).

```powershell
git clone https://github.com/beniseti/mixreplay_light.git
cd mixreplay_light
py -3.12 -m venv .venv          # si tienes varios Python, así eliges uno 3.11 o posterior
.venv\Scripts\activate
python -m pip install --upgrade pip
pip install -e ".[tools,dev,audio,midi]"
```

Si PowerShell no deja ejecutar `activate` («la ejecución de scripts está deshabilitada»), permítelo una vez para tu
usuario con `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`.

### Probar sin programa de DJ ni cuenta

```powershell
$env:RKBX_NO_LOGIN = "1"
python -m rkbx_practice --library-json data/demo_library.json --demo ui
```

### Servidor web en local (opcional)

Solo para trabajar en `cloud/` (ver [cloud/README.md](cloud/README.md)):

```powershell
pip install -e "./cloud[dev]"
cd cloud
$env:OFFSETS_DIR = "data\offsets"   # si no, al arrancar reescribe data\offsets con los de GitHub
python -m rkbx_cloud serve --port 8000
```

Se abre en <http://127.0.0.1:8000>.

Dependencias: `pyrekordbox` (master.db y ANLZ), `pymem` (lectura de memoria,
solo Windows), `PySide6` (ventana). `numpy` solo para la herramienta de
offsets (ya lo instala pyrekordbox). `pytest` para los tests. Extra `audio`:
`soundcard` (captura del sonido de Windows, WASAPI) y `soundfile` (guarda FLAC) para
grabar el audio de las sesiones (sin ellas no se puede grabar). Extra `midi` (`mido` y `python-rtmidi`): solo para
la controladora con Serato y para el mapeo opcional de Mixxx.

Con el entorno activado hay dos órdenes cortas: `mixreplay` (igual que `python -m rkbx_practice`; sin nada detrás
abre la ventana) y `mixlight` (la ventana solo con las luces).

## Uso diario

```powershell
# en la carpeta del proyecto
.venv\Scripts\activate
git pull
mixreplay
```

1. Abre tu programa de DJ y conecta la controladora. La app usa el que esté abierto. La primera vez,
   **Ayuda → Comprobar mi equipo** dice si tu versión sirve: mueves los controles y se van marcando.
2. En la ventana elige la playlist y pulsa **Generar sesión**. Si ya hay un tema sonando, la sesión empieza
   desde él. La grabación empieza sola.
3. Carga los temas en los decks: se ponen en **verde** (tachados), la siguiente sugerencia en **amarillo**
   (naranja si es comodín) y las que te saltas en **rojo**. Clic en un tema verde para destacharlo.
4. **Parar grabación** guarda la sesión con su audio (sin audio no se guarda nada) y te pregunta si la subes a la nube.
   En **Histórico** se escucha, se renombra, se copia el tracklist, se comparte o se borra.

La lectura en vivo depende de la versión del programa. Con tabla propia hay ahora mismo:

| Programa | Versiones | Qué se lee |
|---|---|---|
| Rekordbox | 7.3.0 | Tema, BPM, posición, fader, EQ, TRIM y COLOR de 4 decks, la clave que suena, SYNC, cascos, hot cues y Pad FX |
| Rekordbox | 7.2.3 | Tema, BPM, posición, fader y EQ de 2 decks; los faders se leen de la controladora |
| Rekordbox | 7.2.14 | Incompleta: en el deck 2 faltan la posición y el fader |
| Serato DJ | Probado con 5.2.0 | Tema (del historial) y todo lo demás por su nombre, sin tabla: posición, mezclador, efectos y botones de 4 decks |
| Mixxx | Probado con 2.5.6 | Busca los controles por su nombre: no necesita tabla |
| VirtualDJ | En pruebas | Por OSC, con licencia Pro |

En las demás versiones de Rekordbox se leen los controles por su nombre, sin tabla (ver «Offsets»). Probado con la 7.2.0.

## Ajustes propios

Lo que cambias desde la ventana (latencia, tiras, idioma, tema…) se guarda en
`config/config.local.json`, que no se sube a git: `git pull` nunca choca con tus ajustes. Para
cambiar algo a mano, ponlo también ahí (solo las claves que quieras cambiar).

## Comandos

```powershell
# Biblioteca (master.db en solo lectura; se abre una copia temporal)
python -m rkbx_practice library list
python -m rkbx_practice library show "Techno/Warmup"
python -m rkbx_practice library export biblioteca.json

# Sesión de práctica
python -m rkbx_practice session "Techno/Warmup"
python -m rkbx_practice session "Techno" --tolerance 6 --strictness relaxed --seed 1

# Estado en vivo de los decks (requiere offsets para tu versión)
python -m rkbx_practice offsets
python -m rkbx_practice live --session "Techno/Warmup" --record

# Ventana (módulos Práctica y Luces; menú arriba; idioma en el menú Idioma)
python -m rkbx_practice ui
python -m rkbx_practice ui --module luces     # solo el módulo de luces

# Histórico
python -m rkbx_practice history list
python -m rkbx_practice history show session-20261125-220000.json
python -m rkbx_practice history review            # escuchar en el navegador

# Audio de la sesión
python -m rkbx_practice audio devices             # salidas y entradas de audio
python -m rkbx_practice audio test                # graba 5 s y dice si llega sonido

# Programa de DJ
python -m rkbx_practice dj status                  # cuál usa la app y dónde está cada biblioteca
python -m rkbx_practice dj calibrate               # posición y mandos de Serato DJ, por memoria

# Nube (cuenta en el servidor de cloud/)
python -m rkbx_practice cloud login --url https://…   # guarda un token, no la contraseña
python -m rkbx_practice cloud status                  # plan, uso y sesiones subidas
python -m rkbx_practice cloud upload                  # la última sesión (o nombres, o --all)
python -m rkbx_practice cloud open                    # «Mi cuenta» en el navegador
python -m rkbx_practice cloud logout
```

Sin Rekordbox:

```powershell
python -m rkbx_practice --library-json data/demo_library.json session Techno
python -m rkbx_practice --library-json data/demo_library.json --demo ui
python -m rkbx_practice --library-json data/demo_library.json --demo live --session Favoritos
```

`--demo` simula dos decks que pinchan las sugerencias (cargas, transiciones de
8 s con bass swap) para ver la ventana y las detecciones funcionando. `RKBX_NO_LOGIN=1` abre la ventana sin pedir la
cuenta.

## Otros programas de DJ: Mixxx, Serato DJ y VirtualDJ

La app elige sola el programa que esté abierto (`dj.software: "auto"` en `config.json`; también
`rekordbox`, `mixxx`, `serato` o `virtualdj`). Para ver cuál usa y dónde busca cada biblioteca:

```
python -m rkbx_practice dj status
```

Para leer la controladora con Serato, y para Mixxx solo con el mapeo, hace falta el soporte MIDI:
`pip install -e .[midi]`. `python -m rkbx_practice dj midi-ports` lista los puertos MIDI.

- **Mixxx**: la biblioteca sale de `%LOCALAPPDATA%\Mixxx\mixxxdb.sqlite` (se abre una copia).
  Lo que pasa en los decks se lee **directamente de Mixxx** (solo lectura de su memoria): basta con
  tenerlo abierto, no hay que instalar ni activar nada. Probado con Mixxx 2.5.6. De ahí salen también
  los efectos (las cuatro unidades), el filtro y los botones: SYNC, SLIP, cascos, hot cues y beat jump. Si con otra versión no
  funcionara, queda el método anterior: `dj.mixxx.live_source: "midi"` y un mapeo propio que lo envía
  por un **puerto MIDI virtual**:
  1. Instala [loopMIDI](https://www.tobias-erichsen.de/software/loopmidi.html) y crea un puerto
     llamado `MixReplay` (antes de abrir Mixxx).
  2. `python -m rkbx_practice dj mixxx-install` copia el mapeo a la carpeta de mapeos de Mixxx.
  3. En Mixxx: Preferencias → Controladores → `MixReplay` → Mapeo «MixReplay» → Activado → Aplicar.
     Tu DDJ-FLX4 sigue con su mapeo de siempre.
  Mixxx 2.5 no da el nombre del tema cargado: la app lo reconoce por el archivo que tiene abierto, su duración, BPM y
  tonalidad; si dos temas distintos coinciden, no tacha ninguno.
- **Serato DJ**: el tema cargado sale del historial (`%APPDATA%\Serato\Library\master.sqlite`, ~1 s de retraso).
  Todo lo demás se lee **directamente de Serato** (solo lectura de su memoria), sin calibrar: posición, BPM, fader, EQ,
  TRIM, filtro, las dos unidades de efectos, SYNC, SLIP, cascos, loops, hot cues y beat jump. Los busca por su nombre al
  conectar: unos segundos. Probado con Serato DJ Pro 5.2.0. Si con otra versión no los encontrara, usa las direcciones
  calibradas de esa versión (`data/offsets/serato/`; **Opciones → Calibrar o probar el programa de DJ…** o
  `python -m rkbx_practice dj calibrate`, moviendo la controladora). Sin ellas, la posición es **estimada** (no ve
  loops ni hot cues) y los mandos salen de los mensajes MIDI de la controladora (`dj.serato.controller_port`),
  si Windows deja que la lean los dos programas a la vez. Serato 3: biblioteca de `_Serato_\database V2`.
- **Ver qué lee**: con Serato o Mixxx abierto, **Opciones → Calibrar o probar el programa de DJ… → Probar** enseña en una
  mesa todo lo que llega de ese programa, en directo (con Mixxx empieza sola). Es lo mismo que se graba.
- **VirtualDJ**: la biblioteca sale de los `database.xml` de su carpeta y de cada disco con música; en
  vivo, por su **OSC**, que **pide la licencia Pro de VirtualDJ** (con una LE recibe los mensajes pero no contesta) y viene apagado: en Ajustes → Opciones,
  pon `oscPort` en `9000` y `oscPortBack` en `9001` (los de `dj.virtualdj.osc_port` y `reply_port`).

## Audio de las sesiones

Al grabar una sesión, la app graba también **lo que suena en el programa de DJ**, y solo eso: los avisos
de Windows, el navegador y los demás programas no entran (hace falta Windows 10 2004 o posterior). Se guarda en
`history/<sesión>.flac`, con la hora de inicio para alinearlo con las transiciones, fader cuts y bass swaps. Configuración en `audio` de
`config/config.json`:

- `only_program`: `true` graba solo el programa de DJ; `false`, todo lo que suena por la salida `device`.
- `device`: parte del nombre del dispositivo (p. ej. `"DDJ-FLX4"`); `null` = salida
  predeterminada de Windows. Lista con `audio devices`.
- `loopback`: `true` graba una salida (lo que suena); `false` graba una entrada (línea/micro).
- `format`: `flac` (por defecto, ~300 MB por hora), `wav` u `ogg` (mucho más pequeño, con pérdida).
- `enabled: false` desactiva la grabación de audio.
- El audio empieza cuando suena algo: el silencio antes de dar al play no se graba.
- `max_duration_s` (10800 = 3 h, como Rekordbox; también es el límite de la nube): al llegar, la
  grabación se para sola y se guarda (la ventana avisa en los últimos 5 min). 0 = sin límite.
- `auto_stop_silence_s` (300 = 5 min): si deja de sonar ese tiempo seguido, la grabación se para
  sola y se corta donde dejó de sonar (0 = nunca). `silence_threshold_db`: nivel por debajo del
  cual se considera silencio (−50 dBFS).

### Configurar el audio para que se grabe

Con algunas controladoras (la DDJ-FLX4, por ejemplo) Rekordbox se queda la tarjeta de sonido para él solo (**modo
exclusivo**). La música suena en la mesa, pero Windows no deja que otro programa la grabe; con **ASIO** pasa lo mismo.

1. Conecta la controladora y abre Rekordbox.
2. Activa **PC MASTER OUT**: botón arriba a la derecha, o Preferencias → Audio. El máster sale también por el PC,
   que es lo que se graba. La mesa sigue sonando igual.
3. Si Rekordbox pide cambiar el tamaño del búfer, súbelo en Preferencias → Audio.
4. Pon un tema y pulsa **Comprobar ahora** en **Ayuda → Configurar el audio para grabar…** (o usa `audio test`).

Si al empezar a grabar el sonido no se puede captar, se abre esta misma guía encima de todo y dice cuándo empieza a
llegar. Una sesión sin audio no se guarda.

En los demás programas, elige en sus ajustes de audio una salida que no sea ASIO ni de modo exclusivo. Si no hay
manera, queda un cable de la salida de la controladora a la entrada de línea del PC (`loopback: false`,
`device: "Línea"`).

**Revisión** (`history review` o el botón de escuchar en el navegador del **Histórico**, `http://127.0.0.1:8766/`):

- Arriba, una fila por deck con la onda de cada canción: más alta cuanto más se oye, y cada banda según su EQ. Las
  marcas van en la fila de su deck: temas cargados, transiciones, fader cuts ✓/✗, bass swaps, loops, efectos y
  saltos. Clic en cualquier punto o en la lista para escuchar desde ahí; **⏮ / ⏭** van de mezcla en mezcla.
  Teclas: espacio, ← →, N / P, + / − (zoom; también con la rueda).
- Debajo, la mesa y los reproductores moviéndose como en la sesión. Sale el equipo con el que se grabó, si tiene
  dibujo, y se puede elegir otro: reproductores, mesas o controladoras.
- Cada transición dice cuánto duró, si las claves encajaban con el tempo de ese momento, si había SYNC, cuánto se
  preescuchó en cascos y si hubo **choque de graves** (los de dos decks sonando a la vez).
- El **tracklist**, con el minuto de cada tema y un botón para copiarlo.

Las sesiones grabadas con versiones anteriores enseñan solo lo que se guardaba entonces.

**Resumen en vídeo**: el botón **Crear resumen** de esa página (también en Histórico → Compartir… y en
«Mis sesiones») monta solo un vídeo de 30 o 60 segundos con lo más intenso de tus temas, 5 o 10 s de cada
uno como poco. Después se puede mover, cambiar o quitar cada trozo, elegir el equipo que se ve y compartirlo en
Instagram, TikTok, WhatsApp, X y Facebook. Se hace en el navegador (Chrome o Edge actualizados).

## Cuenta y nube

**Para usar la app hace falta una cuenta** (gratis) en el servidor de `cloud.url`, con el correo
confirmado. Al abrir la ventana aparece la pantalla de inicio (**Entrar / Crear cuenta**); tras
crear la cuenta hay que abrir el enlace del correo y pulsar «Ya lo he confirmado». Sin internet, la
app entra igual si la cuenta se comprobó hace menos de 30 días. Sin `cloud.url` (`null`) o con la
variable de entorno `RKBX_NO_LOGIN=1` no se pide cuenta (desarrollo). La línea de comandos no pide
cuenta.

Las sesiones grabadas se pueden subir a la cuenta para revisarlas desde cualquier navegador y
compartirlas con un enlace público (más sesiones con los planes de pago).

- Ventana: **Archivo → Cuenta en la nube…** (plan, «Salir de la cuenta»; casilla «Subir cada
  sesión al parar la grabación» = `cloud.auto_upload`) y, en el **Histórico**, **Subir a la nube**.
- En la web, el dueño puede dejar **notas** en un segundo de la sesión.
- **Academias**: una suscripción por alumno. El profesor añade a sus alumnos por correo, pone lecciones con sus
  canciones, escucha lo que suben y les deja notas en el segundo exacto (<https://mixreplay.com/academias>).
- `cloud.url` en `config/config.json`: dirección del servidor. El token y las sesiones ya subidas
  se guardan en `config/cloud.local.json` (fuera de git).
- Planes: Gratis 1 sesión, Normal 10 (3,99 €), Pro 30 (9,99 €) (pago mensual). Cada sesión, como mucho 1 h en el plan gratis y 3 h en los de pago. Compartir con un enlace público, en todos y sin ánimo de lucro.
- Una cuenta se puede conectar en **2 PCs** a la vez (el navegador no cuenta); para usar otro PC,
  desconecta uno en «Mi cuenta». Volver a entrar desde el mismo PC no ocupa otro hueco.
- El audio se sube sin pérdida (FLAC; un WAV se convierte a FLAC al subir; OGG no se admite).

El servidor está en `cloud/` (ver `cloud/README.md`).

## Mixlight: las luces

Mixlight (`src/rkbx_lights`) se instala solo o junto a MixReplay (ver `packaging/README.md`). Desde el código se
carga solo: `mixlight` abre la ventana con las luces, y en MixReplay aparecen el menú y la pestaña **Luces**.

La ventana lleva lo del directo: encender las luces, intensidad, destellos, latencia y el **estilo** (Energía o
Ambiente). Lo demás son páginas que se abren en el navegador desde este PC (`http://127.0.0.1:8767/`,
`lights.web_port`):

- **Mis tiras**: hasta **4 tiras por controlador**, con sus puntos de luz, sus partes (1-8), el cable entre ellas y
  el pin de cada una. Se envía al ESP32, que lo recuerda. **Probar en las luces** enciende cada parte de un
  color para ver su número. **¿Cuántos tiene mi tira?** calcula los puntos de luz con el largo y los LEDs por
  metro (en WS2811 de 12 V, 3 LEDs = 1 punto) y enciende solo el último: si es justo el final de la tira, el
  número es bueno.
- **Configurador**: la sala en 3D o desde arriba. Arrastra cada tira a su sitio; Mayús + arrastrar la sube y la baja, Alt
  encaja cada 10 cm, R la gira y + / − cambian su tamaño. Tiene formas (recta, arco, círculo, esquina, rectángulo,
  zigzag, vertical y texto), la cabina y los altavoces, y se puede ver como DJ o como espectador.
- **Efectos**: el análisis de cada tema en una línea de tiempo, con los efectos que salen solos y los que pongas a
  mano. Se guardan en `data/lights/<id>.json`.
- **Vista previa**: una sesión grabada con sus luces, y un vídeo corto de ella.
- **Simulador**: hace de ESP32, para probar sin tiras.

En la web (<https://mixreplay.com/mixlight/>) están la Vista previa y el **Configurador** (el escenario, con el precio de
lo que hay puesto), la prueba con tu propia grabación, la tienda y la página para clubs.

**Varios controladores**: en **Mis tiras**, añade una placa y elige en cada tira en cuál va. Todas llevan el mismo
programa, y **Buscar placas** las encuentra y las enlaza (con un botón que las hace parpadear para saber cuál es cuál).
Si no encuentran la Wi-Fi de casa, la primera crea la Wi-Fi `RKBX-LUCES` (clave `rekordbox`) y las demás se unen a
ella: conecta el PC a esa Wi-Fi. Admite 8 controladores; para más hace falta un router.

**Sin programa de DJ compatible**, con el micrófono opcional puesto en la placa, las luces siguen el ritmo de la música.

```powershell
python -m rkbx_practice lights show "Welcome to Hell"      # análisis y efectos de un tema
python -m rkbx_practice lights simulate                    # el simulador, sin la ventana
python -m rkbx_practice lights send flash color=rojo dur_ms=200 --simulator
python -m rkbx_practice lights find --blink                # qué controladores responden y adónde envía la app
python -m rkbx_practice lights debug                       # en directo: por qué se envía o no cada efecto
python -m rkbx_practice lights update                      # actualiza los controladores por Wi-Fi (la primera vez, por USB)
```

## Offsets (lectura en vivo)

Las direcciones de memoria cambian con cada versión de Rekordbox y van en
`data/offsets/<versión>.json` (nunca en el código). Sin archivo para tu versión
(ni descarga ni firmas), la app **busca cada dato por su nombre**, que el ejecutable
conserva de una versión a otra, también de otra serie. Si no encuentra esos nombres,
prueba las direcciones de la versión más cercana de la misma serie (para 7.3.12, las
de 7.3.2). En los dos casos la ventana dice «offsets de 7.3.0, de prueba»:
cada dato se comprueba al leerlo y el que da valores imposibles se desactiva. Se
puede quitar con `"rekordbox": {"use_nearby_versions": false}`. Si tampoco hay de
la misma serie, funciona en **modo limitado** (biblioteca y sesiones, sin detección
en vivo).

Al calibrar una versión nueva, cada dato prueba primero la dirección de esa versión
cercana con unas pocas acciones (BPM y posición, además, con otro tema y el otro deck);
si no vale, se hace la búsqueda completa (`--no-nearby` para saltárselo).

Desde la ventana: **Opciones → Calibrar o probar el programa de DJ…**. Cada paso enseña un dibujo del control en la posición en
que debe quedar. Cuando pide cargar un tema, pregunta **cuál** has puesto (te sugiere los de tu biblioteca mientras
escribes) y así no hay que copiar su BPM; déjalo vacío si no aparece. **Probar** enseña en una mesa todo lo que se está
leyendo. En la línea de órdenes, `--no-library` evita esa pregunta.

Para generarlos, con Rekordbox abierto:

```powershell
python -m tools.offset_detect                    # guía paso a paso (una acción cada vez)
python -m tools.offset_detect --fields fader eq_low --decks 1 2
python -m tools.offset_detect --recheck      # tras reiniciar Rekordbox: deja solo cadenas estables
python -m tools.offset_detect --validate data/offsets/7.2.20.json
python -m tools.offset_detect --fields fx --decks 1 2           # TRIM, COLOR y Beat FX (opcionales)
python -m tools.offset_detect --watch 0x58b3300 0x58b3500 --watch-type u8   # ver qué cambia en una zona
```

Campos opcionales de la controladora (DDJ-FLX4), solo con `--fields` (la ejecución por defecto
no cambia): por deck `gain` (TRIM) y `color_fx` (knob COLOR) —mínimo / máximo / centro, como el
EQ—; globales `color_fx_type` (pulsas 3 botones de SOUND COLOR FX distintos y escribes su nombre),
`beat_fx_on` (ON / OFF varias veces), `beat_fx_type` (eliges Delay, Echo, Reverb), `beat_fx_beat`
(1/2, 1, 2), `beat_fx_channel` (1, 2, MASTER) y `beat_fx_level` (LEVEL/DEPTH). Grupos: `fx` (todos),
`beat_fx` (los `beat_fx_*`) y `sound_color_fx` (`color_fx` + `color_fx_type`). En los de opciones
el asistente guarda `labels` (valor → nombre de lo que elegiste) y al final pregunta si quieres
nombrar más («Elige otro efecto en Rekordbox y escribe su nombre»; Enter para terminar). No toques
otros controles mientras busca uno. `--recheck` también comprueba estos campos tras reiniciar
Rekordbox. `--watch-type` admite `f64`, `f32`, `u8` e `i32` (los enumerados suelen ser enteros).

### Firmas de código (para sobrevivir a las actualizaciones)

Las direcciones globales (primer elemento de cada cadena) se mueven en cada versión, pero el código
que las usa cambia mucho menos. Con un `<versión>.json` que funciona y Rekordbox abierto se pueden
generar **firmas** (patrones de bytes con comodines alrededor de las instrucciones x64 que leen
cada global; el resto de la cadena se conserva) en `signatures.json`, en la misma carpeta:

```powershell
python -m tools.offset_detect --make-signatures                 # desde <out-dir>/<versión>.json
python -m tools.offset_detect --make-signatures --from data/offsets/7.2.3.json --alternatives 3
python -m tools.offset_detect --test-signatures                 # resuelve las firmas y compara (código ≠ 0 si algo difiere)
```

`--make-signatures` mezcla con el `signatures.json` que haya (conserva los campos que no pueda
firmar), vale para las versiones 7.x (`min_version` 7.0.0, `max_version` null) y al terminar
comprueba que las firmas dan las mismas direcciones. Tras una actualización de Rekordbox,
`--test-signatures --from <offsets de la versión anterior>` muestra qué ha cambiado. Formato:
`src/rkbx_practice/memory/signatures.py`.

La herramienta solo lee memoria. Ver `data/offsets/README.md`.

## Tests

```powershell
pytest
```

Funcionan sin Rekordbox y en cualquier sistema. Los que necesitan algo que falta (`fastapi` y `playwright` para la web,
PySide6 para la ventana) **se saltan sin fallar**: mira los «skipped» antes de darlo todo por probado.

Van con prioridad baja y usan como mucho el 35 % del procesador (`tests/limits.py`). Para cambiarlo, la variable
`RKBX_TEST_CPU` con el porcentaje (0 = sin límite). Para pasar solo una parte: `pytest tests/web/test_mixlight_shop.py`.

## Garantías de seguridad

- Nunca se escribe en `master.db` ni en ningún archivo de Rekordbox: se lee una
  copia temporal y nunca se hace commit.
- Nunca se escribe en la memoria de Rekordbox: la capa de memoria solo tiene
  métodos de lectura.
- Con offsets de una versión cercana, cada dato se comprueba al leerlo y el que da valores imposibles se desactiva.
  Las direcciones nunca se usan en otra serie (7.2 con 7.3); solo lo que se busca por nombre.
- Lo mismo vale para Mixxx, Serato DJ y VirtualDJ: sus bibliotecas se abren en solo lectura.

## Instalador para Windows

`packaging\build.bat` genera tres instaladores: MixReplay con Mixlight, solo MixReplay y solo Mixlight (necesita
Python e Inno Setup). `packaging\build_check.bat` genera el **comprobador del equipo**, un `.exe` que se abre sin
instalar y dice si tu programa de DJ sirve para Mixlight. Detalles, carpetas de la app instalada y firma: `packaging/README.md`.
