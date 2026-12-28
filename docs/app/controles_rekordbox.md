# Más controles de Rekordbox 7.3.0: qué se puede capturar

Análisis del 28 de diciembre de 2026 con Rekordbox 7.3.0, primero sin controladora y luego con una DDJ-FLX6. Solo lectura.
**Programado el mismo día** (apartado siguiente). «Comprobado» = se vio cambiar en la memoria con el control; «por probar» = falta moverlo.
Con la controladora se grabó la lista entera unos 9 minutos mientras se tocaba cada control.

## Lo que ya usa la app

`memory/controls.py` busca la lista al conectar (unos 6 s, en segundo plano) y la lee entera en cada pasada. La forma del objeto
está en el bloque `controls` de `data/offsets/7.3.0.json`. En otra 7.3.x sin ese bloque se prueba esta forma y la vtable se busca
por el nombre de la clase; si los valores salen imposibles, no se usa nada y todo sigue como antes. **Sin probar en otra versión.**

- **Ventana**: la clave del deck enseña la que suena con el tempo de ahora («9A → 4A»).
- **Cada transición**: la clave que sonó más tiempo en cada deck, si así eran compatibles, si había SYNC y cuánto se escuchó antes en
  los cascos. La sugerencia y el orden de la sesión siguen usando la clave original (decisión del usuario).
- **Saltos** (`detection/jumps.py`): hot cue con su pad, beat jump con lo que saltó, botón CUE o a mano. Solo los de un deck que se está
  oyendo; las vueltas de un loop no cuentan.
- **Pad FX**: pad y duración, sin el nombre del efecto.
- **Beat FX**: los seis efectos de Rekordbox (FX1 y FX2, con tres cada una): cuál es, beats, nivel, si está encendido y en qué
  canales o en la salida. Cada uno que se enciende es un intervalo de la sesión (`slot`: «FX1-3»), también si suenan varios a la vez.
- **Botones**: cada vez que se pulsa SYNC, KEY SYNC, MASTER, MASTER TEMPO, SLIP, QUANTIZE o el CUE de cascos (`detection/buttons.py`,
  lista `buttons` de la sesión). No cuenta lo que cambia solo al cargar un tema, al conectar la controladora o al parar el deck master.

- **«Probar» de la calibración** (Opciones → Calibrar o probar el programa de DJ…): la mesa y la tabla enseñan toda la lista en directo, también
  Slip, Quantize, Master Tempo, Key Sync, Master, el hot cue más cercano y los pads. En la revisión de una sesión, los botones salen solo cuando se pulsan.

## Que valga para otras versiones

Programado el 28 de diciembre de 2026. Comprobado con Rekordbox 7.3.0 y la DDJ-FLX6 estropeando a propósito todas las direcciones
de la tabla: en 13.000 lecturas, con temas cargados y los mandos en movimiento, el camino por nombre lee lo mismo que la tabla y está
listo unos 7 s después de conectar. Sonando (15 s, 654 lecturas del deck 1), la posición de la lista difiere 0,7 ms de mediana y 13 ms como mucho.

**Comprobado en Rekordbox 7.2.0** (28 de diciembre de 2026, DDJ-FLX6), que no tiene tabla: con lo de la 7.3.0 se leen los dos temas
cargados, su BPM, la posición (160 de 164 tramos de medio segundo al ritmo justo), fader, EQ, TRIM y COLOR moviéndose en los decks 1 y
2, y SYNC, MASTER, cascos y play. Allí la vtable propia de fader, EQ y TRIM está en +0x1F0 en vez de +0x200. La app conecta en unos
10 s. El crossfader y los efectos cambian en «Probar» (visto por el usuario). Sin ver en 7.2.0: los mandos de los decks 3 y 4 moviéndose.

- **EQ, TRIM y COLOR**: el campo de la tabla lleva `"class": {"name": "EqControlComp", "base": "0x200"}` (`base` = sitio de esa vtable
  dentro del objeto). Si en su dirección no está la vtable de esa clase, se busca por el nombre en el ejecutable (`memory/rtti.py`,
  unos 0,4 s por clase) y, si la clase ha crecido, se toma su última vtable. Comprobado con el archivo `rekordbox.exe` 7.3.0.
- **BPM y posición**: `NamedDeckData` compara la tabla con `@BPM` y `@CurrentTime`. Mientras coinciden se usa la tabla, que es más
  fina; si falta, falla o no cuadra 10 lecturas seguidas (0,2 s), manda la lista. Con la tabla de otra versión, la lista manda
  desde el principio.
- **Versión sin tabla**: `offset_store.named_table` junta lo que va por nombre de cualquier versión, también de otra serie (la más
  cercana primero), y lo usa antes que las direcciones de una versión cercana. Sin las clases del tema y del fader, no se usa.
  «Probar» usa entonces la misma lectura que la app, sin tabla.
- Una tabla calibrada a medias, o sin algún dato, se completa igual.
- La calibración apunta la clase de lo que guarda por objeto.

- **Tema cargado y fader**: el campo lleva las dos formas, la cadena de su versión y `by_class`. En su versión se usa la cadena, que
  responde al momento; en otra, la clase, y al conectar se espera a encontrar los objetos (si el tema apareciera después, contaría
  como recién cargado y se tacharía). El **crossfader** va siempre por clase.

| Dato | Clase (sitio de la vtable) | Dónde | Deck |
|---|---|---|---|
| Tema (ruta ANLZ) | `LoadedContentsManager@browse` (0), un objeto | puntero en +8 × deck a su `RowDataTrack@db`; en +0x3F0 de este, el texto | por el hueco |
| Fader | `ChannelFaderComp` (0x200), 6 objetos | f64 en +0x38 | i32 en +0x30 = deck − 1 |
| Crossfader | `CrossFaderVolumeControl` (0), 5 objetos | f32 0-1023 en +0x30 | todos igual; +0x1C = deck − 1 |

Lo que sigue dependiendo de cada versión: los desplazamientos dentro de cada objeto y el `fx_on` y el Beat FX de la tabla (que ya
salen de la lista de controles).

## Lo importante

**Rekordbox tiene en memoria una lista de todos sus controles, con su nombre.** Son objetos `DeviceComponent` y usan los
mismos nombres que los mapeos MIDI (`MidiMappings\*.csv`): `PlayPause`, `Quantize`, `PAD1_HotCue`, `@TempoPercentage`…

- Hay 5.242 objetos y 1.593 nombres distintos; muchos se repiten por deck.
- Sin controladora, 605 (178 nombres) tenían valor; con la DDJ-FLX6 conectada, 2.592 (784 nombres). **Tener valor no basta**:
  hay que mover cada control para saber qué significa.
- Se encuentran todos en una pasada de unos 6 s (2,7 GB). Están juntos en la memoria: leer la lista entera en 26 trozos cuesta
  1 milisegundo, así que se puede seguir completa en directo. No aparecen controles nuevos al cargar temas.

Cada dato se calibra moviendo mandos. Con esta lista basta con buscar el nombre.

### Forma del objeto (7.3.0)

| Desplazamiento | Qué es |
|---|---|
| +0x08 | i32, deck (1-4; 0 = general) |
| +0x10 | puntero al nombre (UTF-8) |
| +0x20 | puntero al objeto dueño (`UiPlayer`, `MixerControlComp`…) |
| +0x94 | i32, **luz del botón: 0 encendida, 1 apagada, 2 parpadeando, 3 sin luz**. Es el estado de los botones de sí/no |
| +0x98 | valor en los controles de un byte (sí/no, enumerados) |
| +0x9C | valor i32 en algunos (`@TempoPercentage`: 10000 = 100,00 %) |
| +0xB0 | hora de la última actualización, en ms desde 1970. **Si es 0, lo demás es basura** |

Contraste con la tabla actual: `@FX1-1Select` = 1 (Echo) y `@FX1-1Beat` = 4 (1/2), lo mismo que lee ya la app por otro camino.

### Clases por nombre

El ejecutable conserva los nombres de sus clases (RTTI). Los objetos que ya leemos son `EqControlComp` (EQ),
`MixerControlComp` (TRIM) y `RbxCfxControlBehavior` (COLOR). La dirección de la vtable se puede sacar del propio
`rekordbox.exe` por el nombre, sin calibrar, y así lo hace ya la app. El crossfader está dentro de `CrossFaderVolumeControl` (su vtable de siempre, sin nombre, es la de una parte de ese objeto). **Por comprobar con otra versión**:
que los nombres sigan y que los desplazamientos dentro del objeto no cambien.

## Comprobado con la controladora

Tres temas, contrastados con una copia de `master.db`. «Luz» es +0x94; lo demás, el valor.

| Control | Qué da | Qué se vio |
|---|---|---|
| `@PlayStatus` | 0 vacío, 3 cargado y parado en el cue, 1 sonando, 2 en pausa | También `PlayingState` y `PlayPause` (luz) |
| `Master` (luz) | Deck master | Cambia en los dos decks en el mismo instante |
| `Sync` (luz) | 1 sin SYNC; 2 (parpadea) al ponerlo | Puede parpadear porque los decks no estaban cuadrados; no se vio nunca a 0 |
| `@TempoPercentage` | Tempo × 100 | De 104,30 a 96,61 al mover el slider; con SYNC, el deck 2 salta a 96,61 |
| `@CurrentTime`, `@TotalTime` | Posición y duración en ms | Diferencia mediana de 1 ms con la posición que ya lee la app |
| `@OriginalBPM`, `@BPM` | BPM × 100, el del tema y el que suena | 160,00 → 166,88 |
| `@OriginalKeyValue`, `@CurrentKeyValue` | Tono del tema y **tono que suena** | Ver abajo |
| `MasterTempo`, `Slip`, `Quantize`, `KeySync` (luz) | Encendido o apagado | Los cuatro, al encender y al apagar |
| `PAD1_HotCue`… | Si el pad tiene hot cue y su color (0 = vacío) | Los cuatro creados salen a la misma hora que en `master.db` (±1 ms) |
| `@JogFlCuePointTime`, `@JogCuePointType` | Último cue usado (ms) y su tipo (3 = hot cue, 1 = cue o loop) | Cambia al pulsar el pad, no al pasar por encima |
| `PAD1_BeatJump`… | Pad de beat jump pulsado (37) o suelto (101) | Adelante y atrás. Al pulsar, el valor pierde el bit 0x40; los pads 15 y 16 están siempre a 63 |
| `GetLoopActive` (luz), `@LoopInTime`, `@LoopOutTime` | Loop puesto, inicio y fin en ms | 1.500 ms = 4 beats a 160 BPM; se mueve con el beat jump |
| `HeadphoneCue` (luz) | Preescucha del canal | Encender y apagar |
| `FX1-1On` (luz), `FX1-1` | Beat FX encendido y mando LEVEL (0-127) | **Sustituye a `beat_fx_level`**, que ya no se lee |
| `FX1-1On`…`FX2-3On` (luz), `FX1-1`…`FX2-3` | Los seis efectos: encendido y nivel | Leídos los seis; con los mismos efectos que guarda `FxUnitSettings7.xml` |
| `@FX1-1Select`…, `@FX1-1Beat`… | Qué efecto es y sus beats, por número | El efecto es su posición en el menú de Rekordbox (`FX_NAMES` de `memory/controls.py`), comprobada con cinco. **Las tablas de `rekordbox.exe` numeran los efectos de otra manera: no valen aquí.** De los beats faltan los números 65 y 51, vistos en Reverb y Enigma Jet |
| `FX1Assign1`…`4`, `FX1AssignMaster` (luz), igual en FX2 | En qué canales está puesta cada unidad | Leído: FX1 en los decks 1 y 3, FX2 en la salida |
| `PAD1_PadFx1`… | Pad FX mantenido (9) o suelto (73) | Un pad, 2,8 s |

**Tono que suena.** El número es 2 por semitono (16 = Em, 18 = Fm; solo probado con tonos menores). Un tema en 9A a +4,3 % suena en 4A;
al encender Master Tempo vuelve a su tono y al apagarlo cambia otra vez. Lo que se usa es la
diferencia entre los dos números, así que debería valer también para los mayores.

**Saltos.** Con esto se puede decir de qué es cada uno: hot cue si cae en `@JogFlCuePointTime` recién cambiado; loop si está puesto;
beat jump si hay un pad pulsado; si no es nada de eso, se movió a mano. En la prueba salieron bien los 4 hot cues, los 2 beat jump, las
vueltas del loop y un salto a mano.

`@NearestHotCueIndex` no es el pad pulsado: es el hot cue más cercano, y cambia solo al sonar.

### Sin ver

Al final de la prueba se pidió también esto y **nada cambió en la lista**. No se sabe si es que no se guarda ahí o que no se llegó a pulsar:

- Efecto del Beat FX: cambiaron los beats (`FX1BeatMultiplier`), no el efecto (tampoco en la lectura actual).
- Stems: solo cambió `PartIsolator`, que quedó encendido; ninguna parte (voz, batería…) se apagó.
- Lado del crossfader: se movió el crossfader, no su asignación.
- MERGE FX y sampler. `SmartFader` y `SmartCFX` no se probaron.

## Controles, por valor

| | Control | Para qué | Estado |
|---|---|---|---|
| **1** | Tono que suena | Compatibilidad de verdad entre los dos temas; hoy se usa el tono original | Listo |
| **1** | Sync | Saber si la mezcla es a mano o con SYNC. En una academia es lo primero que se mira | Listo |
| **1** | Tempo en % | Cómo se cuadra a mano: correcciones y cuánto se tarda | Listo |
| **1** | Hot cues, beat jump y loops | Poner nombre a los saltos: hoy hay 163 en una sesión de 51 min y no se sabe de qué son | Listo |
| **1** | Preescucha | Si se preparó el tema con cascos y cuánto antes de entrar | Listo |
| **1** | Play, pausa y Master | Play exacto (hoy se deduce en 0,3 s) | Listo |
| **2** | Beat FX: ON y LEVEL | Sustituir la lectura de ahora, que falla | Listo; el efecto elegido, sin ver cambiar |
| **2** | Quantize, Slip, Master Tempo, Key Sync | Explicar por qué algo cayó a tiempo | Listo |
| **2** | Pad FX | Efectos que hoy no aparecen en la revisión | Se sabe el pad; falta el nombre del efecto |
| **2** | Stems | Transiciones con stems, y luces que sigan la voz | Sin ver |
| **3** | Smart Fader, Smart CFX, lado del crossfader | No contar como mérito lo que hace el programa | Sin ver |
| **3** | «En antena» (`OnAirIndicator`) | Quién se oye, sin fader | Vale 4 y no se sabe qué significa |
| **3** | Sampler, MERGE FX | Disparos y efectos sueltos | Sin ver |

No merecen la pena: vídeo, iluminación propia, micrófono, ajustes de la controladora y navegación.

### Sin leer la memoria

`master.db` guarda los hot cues y memory cues (402 en 248 temas de esta biblioteca). Un salto que cae en uno se puede nombrar
sin leer nada nuevo. En las sesiones grabadas no se ha podido medir: ninguno de sus 47 temas tiene cues.

## LINK

Son dos cosas distintas:

- **Ableton Link**: comparte tempo, beat y compás entre programas de la misma red. No dice qué tema suena ni nada de los
  mandos. Para lo que hacemos no añade nada: la posición ya la leemos.
- **PRO DJ LINK** (CDJ por cable de red): tema, posición y si el canal se oye; ni faders ni EQ. Está en `pro_dj_link.md`.
  Novedad: Rekordbox ya tiene en memoria seis objetos `CDJLightingPlayer` («CDJLightingPlayer3», «…6») aunque no haya ningún CDJ. Es el sitio
  donde mirar con un CDJ conectado. **Hace falta el equipo delante.**

## HID

Es como hablan por USB los CDJ con el programa de DJ (la DDJ-FLX4 usa MIDI).

- **Da**: play, cue, loops, beat jump, hot cues A-H, jog, tempo, sync, master, quantize, slip.
- **No da** faders ni EQ, porque un CDJ no los tiene. Eso saldría de la mesa.
- **Pide una clave**: el equipo y el programa se identifican con un secreto por fabricante antes de mandar datos. Usarlo sería
  hacerse pasar por un programa autorizado: descartado.
- Escuchar a la vez que Rekordbox: Windows permite compartir un equipo HID solo si el primero lo abrió compartido. Sin probar.

Y no hace falta: con un CDJ por HID los decks siguen siendo de Rekordbox, así que sus botones deberían acabar en la misma lista
de controles. **Por probar con un CDJ.**

Fuentes: [CDJ HID Protocol](https://swiftb0y.github.io/CDJHidProtocol/hid-analysis/control.html) y
[su identificación](https://swiftb0y.github.io/CDJHidProtocol/hid-analysis/handshake.html) (ingeniería inversa de terceros, no oficial).

## Comparación

| Vía | Tema y posición | Botones | Faders y EQ | Equipo | Conviene |
|---|---|---|---|---|---|
| **Lista de controles en memoria** | Ya lo leemos | Sí, casi todos comprobados | Ya lo leemos | Cualquiera que use Rekordbox | **Sí, lo primero** |
| PRO DJ LINK | Sí | Play, tempo y master | No | CDJ en red | Después, para clubs |
| HID | No | Sí | No | CDJ por USB | No |
| Ableton Link | No | No | No | Ninguno | No |

## Fallos vistos de paso en la tabla de 7.3.0

- `beat_fx_level` no se lee en este arranque: la cadena de punteros lleva a una dirección que no existe. **Ahora sale de la lista**.
- EQ, TRIM y COLOR tardaban bastante en aparecer al abrir (más de 12 s, menos de 46), porque cada objeto se buscaba por separado.
  **Arreglado**: una sola pasada para todos, unos 6 s.
- El crossfader solo aparece con una controladora conectada (sin ella, nada en 46 s; con la DDJ-FLX6, a los 9 s).

## Lo que falta

- Volver a probar lo que no se vio cambiar: efecto elegido del Beat FX, stems, lado del crossfader, MERGE FX y sampler.
- El crossfader no sale en esta lista; faders, EQ, TRIM y COLOR no se movieron en la prueba, así que siguen con la tabla de siempre.
