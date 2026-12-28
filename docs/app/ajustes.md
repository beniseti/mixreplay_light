# Guía de ajustes (`config.json`)

Qué se puede cambiar sin saber programar, qué hace cada ajuste y qué pasa si lo subes o lo bajas.

## Dónde se cambian

**No edites `config.json`.** Escribe solo lo que quieras cambiar en **`config.local.json`**, que se pone encima:

- desde el código: `config\config.local.json` (junto a `config.json`);
- con la app instalada: `%APPDATA%\MixReplay\config.local.json` (o `%APPDATA%\Mixlight\…` con Mixlight). Para llegar:
  tecla Windows + R, escribe `%APPDATA%\MixReplay` e Intro.

Ejemplo: tolerancia de BPM al 6 % y luces al 60 %:

```json
{
  "session": {"bpm_tolerance_pct": 6},
  "lights": {"brightness": 60}
}
```

- Cada apartado (`session`, `lights`…) se mezcla con el de `config.json`: basta con poner la clave que cambia.
- Las listas (como `esp32_ip`) se sustituyen enteras.
- Muchas cosas también se cambian desde la ventana (se indica en cada una); la app las guarda en ese mismo archivo.
- **Cierra la app antes de editar** y vuelve a abrirla después. Si el archivo tiene un error (una coma de más, comillas que
  faltan), la app no arranca: comprueba el JSON en cualquier validador o borra el archivo para volver a lo de siempre.
- Números con **punto** (`4.5`), no con coma. `true` / `false` y `null` sin comillas.

---

## Generar sesiones de práctica (`session`)

Lo mismo que los ajustes rápidos de la ventana («Generar sesión»).

| Ajuste | Por defecto | Qué hace |
|---|---|---|
| `bpm_tolerance_pct` | `4.0` | Cuánto pueden diferir los BPM de dos temas seguidos (%). **Subir** (6-8): entran más temas, con saltos de tempo más grandes que tendrás que corregir con el pitch. **Bajar** (2-3): cambios de tempo casi imperceptibles, pero sesiones más cortas (quedan temas fuera). Con 4 %, un tema de 140 admite de 134,4 a 145,6 BPM |
| `anchor_bpm_band` | `true` | La sesión gira en torno al primer tema: solo entran temas a ± la tolerancia de su BPM (si empiezas en 150, nunca llegará a 170). **`false`**: la sesión puede ir subiendo o bajando de tempo poco a poco sin límite |
| `strict_bpm_steps` | `true` | Nunca un salto entre dos temas mayor que la tolerancia. **`false`**: se permiten saltos grandes (se marcan, pero entran) |
| `allow_half_double_tempo` | `true` | Considera compatibles los temas a la mitad o al doble de tempo (70 ↔ 140). **`false`**: solo tempos parecidos |
| `camelot_enabled` | `true` | Tiene en cuenta la tonalidad (rueda Camelot). **`false`**: solo el BPM; las sesiones mezclan tonalidades sin mirar |
| `camelot_strictness` | `"moderate"` | Qué cambios de tonalidad valen: `"strict"` = misma clave, vecina (±1) o relativa mayor/menor (las mezclas más suaves); `"moderate"` = además el *energy boost* (+2); `"relaxed"` = además +7 (subida de un semitono, la más llamativa) |
| `variety` | `0.5` | Cuánto cambia cada sesión generada. **`0`**: siempre la misma sesión con la misma lista. **Subir** (0,8-1): sesiones muy distintas cada vez, a costa de transiciones algo menos perfectas |
| `wildcard_probability` | `0.15` | Probabilidad de que la sugerencia sea un **comodín** (fila naranja: un tema fuera de orden pero compatible). **`0`**: nunca. **Subir** (0,3): más sorpresas |
| `follow_list` | `true` | La sugerencia es siempre el siguiente tema de la lista. **`false`**: la lista se recalcula desde el último tema que cargues |
| `optimize_time_budget_s` | `1.0` | Segundos que piensa el programa para ordenar la lista. Más = algo mejor ordenada con bibliotecas grandes, pero tarda más en salir |

## Decks y programa de DJ

| Ajuste | Por defecto | Qué hace |
|---|---|---|
| `rekordbox.decks` | `2` | Cuántos decks usas (2, 3 o 4). También en Ver → Decks. Pon los que de verdad uses: con 4, se leen y calibran 4 |
| `dj.software` | `"auto"` | Con qué programa trabaja la app: `"auto"` (el que esté abierto), `"rekordbox"`, `"serato"`, `"mixxx"` o `"virtualdj"`. Fíjalo solo si tienes varios abiertos a la vez |
| `rekordbox.use_nearby_versions` | `true` | Si tu versión de Rekordbox aún no está mapeada, busca los datos por su nombre o, si no están, prueba las direcciones de la versión más cercana de su serie (7.3.12 → 7.3.2); sale marcado «de prueba». **`false`**: sin la versión exacta, modo limitado (sin detección en vivo) |
| `rekordbox.download_offsets` | `true` | Descarga las direcciones de tu versión del servidor. **`false`**: solo las que tengas en el PC |
| `dj.serato.controller_port` | `"DDJ-FLX4"` | Serato, solo si no se pueden leer sus controles: parte del nombre de tu controladora tal como sale en Windows (p. ej. `"DDJ-400"`, `"DDJ-FLX6"`) |
| `dj.serato.pitch_range_pct` | `8.0` | Serato, solo si no se pueden leer sus controles: el recorrido del slider de tempo que tengas puesto en Serato (8, 16, 50…). Si no coincide, el BPM estimado sale mal |
| `dj.serato.memory_position` | `true` | Serato: lee de su memoria la posición, el mezclador, los efectos y los botones. **`false`**: posición estimada por el botón PLAY y mandos por MIDI, sin efectos ni botones |
| `mixer.crossfader_enabled` | `false` | Ten en cuenta el crossfader para saber qué deck suena. Actívalo solo si mezclas con el crossfader (si lo dejas siempre en el centro, déjalo en `false`) |
| `mixer.crossfader_assign` | 1 y 3 → A, 2 y 4 → B | Lado del crossfader de cada deck: `"A"`, `"B"` o `"THRU"` (no le afecta) |

## Detección de transiciones y trucos (`detection`)

Lo que la grabación apunta como transición, fader cut, bass swap, loop o efecto. Si el resumen de una sesión no coincide con lo que
hiciste, aquí se ajusta.

| Ajuste | Por defecto | Qué hace |
|---|---|---|
| `fader_zero_threshold` | `0.05` | Por debajo de esta parte del recorrido del fader (5 %) se considera «cerrado». **Subir** (0,1): cuenta como cerrado aunque no lo bajes del todo. **Bajar**: solo cuando está abajo del todo |
| `preview_touch_max_ms` | `1500` | Si subes un fader y lo vuelves a bajar antes de esto (ms), es un toque de prueba, no una transición. **Subir**: se ignoran toques más largos |
| `transition_stable_s` | `4` | Si nunca bajas del todo el tema que sale, la transición termina cuando el que entra lleva estos segundos por encima. **Subir**: transiciones más largas en el resumen |
| `cut_max_beats` | `1` | Un fader que baja y vuelve en menos de esto (beats) es un **fader cut**. **Subir** (2): cuentan cortes más largos; **bajar** (0,5): solo cortes muy rápidos |
| `cut_group_gap_beats` | `2` | Cortes separados por menos de esto (beats) se agrupan en una misma ráfaga |
| `on_beat_tolerance_ms` | `60` | Margen para que un corte cuente como «a tiempo» (✓). **Subir** (80-100): más permisivo; **bajar** (30-40): más exigente, para practicar precisión |
| `eq_low_threshold` | `0.3` | Posición del knob de graves (0 = cerrado, 0,5 = centro) por debajo de la cual se consideran «quitados» |
| `bass_swap_window_beats` | `12` | Para ser un **bass swap**, los graves de un deck bajan y los del otro suben dentro de esto (beats). **Subir**: cuentan cambios más lentos; **bajar** (4-6): solo los rápidos |
| `bass_swap_bar_tolerance_beats` | `0.5` | Margen para decir que el bass swap cayó en inicio de compás o frase |
| `default_bpm` | `120.0` | BPM supuesto si un deck no informa del tempo (solo para convertir beats en segundos) |
| `loop_position_tolerance_s` | `0.08` | Margen para reconocer que un loop vuelve al mismo punto. **Subir** si no detecta loops que sí hiciste |
| `loop_max_period_s` | `70` | Una vuelta más larga que esto (s) no se toma como loop |
| `loop_min_beats` | `0.125` | Loops más cortos que esto (beats) se descartan: suelen ser temblores al tocar cues |
| `color_fx_threshold` | `0.06` | Cuánto hay que girar el knob COLOR desde el centro para contar como efecto puesto. **Subir** si apunta efectos que no pusiste |
| `fx_min_duration_s` | `0.25` | Efectos más cortos (s) no se guardan |

## Grabación y audio (`audio`, `history`)

| Ajuste | Por defecto | Qué hace |
|---|---|---|
| `audio.enabled` | `true` | Graba el audio de la sesión. **`false`**: no graba audio (y, con `require_audio`, tampoco se guarda la sesión) |
| `audio.only_program` | `true` | Graba solo lo que suena en tu programa de DJ: ni avisos de Windows, ni el navegador, ni los auriculares de la controladora. Hace falta Windows 10 2004 o posterior. **`false`**: graba todo lo que suene por la salida de `audio.device` |
| `audio.device` | `null` | Solo con `only_program` en `false` (o si Windows no puede separar el programa). Qué salida de audio se graba: `null` = la predeterminada de Windows. Pon parte del nombre de tu controladora (`"DDJ-FLX4"`). Para ver los nombres: `mixreplay audio devices` |
| `audio.loopback` | `true` | `true`: graba lo que suena por esa **salida**. `false`: graba una **entrada** (cable a la entrada de línea, si Rekordbox usa ASIO) |
| `audio.format` | `"flac"` | `"flac"` (sin pérdida, la mitad que WAV; es el que admite la nube), `"wav"` u `"ogg"` (ocupa poco, con pérdida; no se puede subir) |
| `audio.auto_stop_silence_s` | `300` | La grabación se para sola tras este silencio (s) y se corta donde dejó de sonar. **`0`**: nunca se para sola. **Bajar** (60): se para antes |
| `audio.silence_threshold_db` | `-50` | Por debajo de este nivel se considera silencio. **Subir** (-40) si hay ruido de fondo y nunca se para sola; **bajar** (-60) si corta pasajes muy flojos |
| `audio.max_duration_s` | `10800` | Duración máxima (s; 3 h). Avisa 5 min antes y se para. **`0`**: sin límite (la nube solo admite 3 h; 1 h en el plan gratis) |
| `history.require_audio` | `true` | Sin audio no se guarda la sesión. **`false`**: guarda los datos aunque no haya audio |
| `cloud.report_versions` | `true` | Si la app no encuentra los controles de tu programa de DJ, nos avisa sola del programa, su versión y qué falta, sin datos tuyos. **`false`**: no envía nada |
| `cloud.auto_upload` | `false` | Sube cada sesión a la nube al parar la grabación. **`false`**: pregunta al acabar |

## Ventana (`ui`)

| Ajuste | Por defecto | Qué hace |
|---|---|---|
| `always_on_top` | `true` | La ventana queda encima de Rekordbox |
| `start_compact` | `false` | Abre la ventana compacta (Ver → Compactar, Ctrl+M) |
| `theme` | `"neon"` | `"neon"` (como la web) o `"system"` (estilo de Windows). Ver → Tema |
| `language` | `"es"` | `"es"` o `"en"`. Menú Idioma |
| `module` | `"all"` | Qué abre: `"all"` (pestañas), `"practice"` (solo práctica) o `"lights"` (solo luces) |
| `light_view` | `false` | Abre el panel lateral con las luces. Luces → Ver luces en la ventana |
| `controller` | `""` | Tu controladora o mesa, la que dijiste la primera vez (por ejemplo `"DDJ-FLX4"`). La revisión de una sesión enseña ese equipo cuando la sesión no guardó cuál había conectado. **`""`**: el dibujo de MixReplay |
| `splash` | `true` | Animación de arranque. **`false`**: abre directamente |
| `check_updates` | `true` | La app instalada mira al abrirse, ya en la pantalla de entrar, si hay una versión nueva y enseña el botón «Actualizar». **`false`**: solo si lo pides en Ayuda → «Buscar actualizaciones…» |
| `setup_check` | `""` | Tutorial «Comprobar mi equipo» que sale una vez al abrir la app instalada: `"done"` (hecho) o `"later"` (lo dejaste). **`""`**: vuelve a salir. También está en Ayuda |

---

## Luces (`lights`)

### Lo básico

| Ajuste | Por defecto | Qué hace |
|---|---|---|
| `enabled` | `false` | Enciende las luces al abrir la app (el botón grande del módulo Luces) |
| `brightness` | `100` | Intensidad máxima (%). Deslizador «Intensidad máxima». **Bajar** (15-50) en sitios oscuros o pequeños: mucha luz deslumbra y se pierde el efecto. La curva es perceptiva: 50 % ya es bastante menos luz |
| `flash_brightness` | `100` | Intensidad de los destellos (flash, strobe, golpe del drop). Deslizador «Destellos». Nunca queda por debajo de `brightness`: con la general al 40 % y esta al 100 %, los destellos resaltan mucho |
| `latency_compensation_ms` | `0` | Adelanta los efectos (ms) para compensar lo que tarda la luz. Botón «Latencia…» con metrónomo. **Subir** si las luces van **detrás** del beat; **bajar** (negativo) si van **delante** |
| `lead_tie_tolerance` | `0.02` | Las luces siguen al deck con el fader más alto. Si la diferencia entre faders es menor que esto (0.02 = 2 % del recorrido), cuentan como iguales y decide el EQ: más graves, luego más agudos, luego más medios. **Subir** (0.05) si con los dos faders arriba no miran el EQ; **bajar** si lo miran demasiado pronto |
| `mode` | `"energia"` | Estilo: `"energia"` (techno: drops, strobe, apagones) o `"ambiente"` (más tranquilo, sin strobe ni apagones, cambios de color suaves). Selector «Estilo de las luces» y perfil del DJ |
| `mic_when_limited` | `true` | Si la app no puede seguir el programa de DJ (acceso limitado), las placas con micrófono siguen la música que oyen. **`false`**: no se les pide |
| `esp32_ip` | `["rkbx-luces.local", "192.168.4.1"]` | Adónde mandar los efectos si la búsqueda de placas no funciona. Normalmente no hace falta: usa «Mis tiras» → Buscar placas |
| `send_to_simulator` | `false` | Manda siempre también al simulador del navegador, aunque no lo abras desde la app |

### Cómo se generan los efectos de cada tema

| Ajuste | Por defecto | Qué hace |
|---|---|---|
| `chorus_min_beats` | `128` | Varios Chorus seguidos: el efecto dura como poco esto (beats; 128 = 32 compases) antes de cambiar. **Bajar** (64): cambia más a menudo; **subir**: más estable |
| `audio_fallback` | `true` | Si el programa de DJ no tiene forma de onda del tema, la app analiza el audio ella misma. **`false`**: esos temas usan solo el efecto básico |
| `share_between_programs` | `true` | Usa los efectos de un tema hechos en otro programa (Rekordbox ↔ Serato…). **`false`**: cada programa los suyos |
| `fallback` | ola al BPM | Efecto mientras suena un tema que aún no tiene efectos (o no los tendrá) |
| `idle` | destellos suaves | Efecto cuando no suena nada |

Después de cambiar algo de este apartado o de `rules`, los temas ya generados no cambian solos: en el editor de efectos,
«Regenerar» (o `mixreplay lights regenerate`). Lo que hayas puesto a mano nunca se borra.

### Golpes sueltos (`hit_detection`)

Los golpes aislados en intros, subidas y breakdowns (apagón → destello). Vacío = los valores de abajo. Lo más cómodo es que los aprenda
solo: marca a mano los destellos de un tema en el editor y ejecuta `mixreplay lights hits "<tema>" --learn`.

| Clave | Por defecto | Qué hace |
|---|---|---|
| `min_peak` | `0.75` | Fuerza mínima del golpe (respecto a lo normal del tema). **Bajar**: detecta golpes más flojos (y más falsos) |
| `over_peaks` | `1.6` | Cuánto tiene que destacar sobre los golpes de alrededor. **Bajar** si no detecta golpes claros; **subir** si marca demasiados |
| `over_floor` | `2.0` | Cuánto tiene que destacar sobre el fondo |
| `short` | `0.5` | Lo seco que es (lo que queda de sonido después del golpe). **Subir**: acepta golpes más largos |
| `max_density` | `0.25` | Si más de esta parte de una sección son golpes, es un ritmo y no se marca ninguno |
| `roles` | `["intro", "buildup", "breakdown"]` | En qué secciones se buscan |

Los **bombos sueltos** (cuando el ritmo se corta y quedan golpes aislados con hueco detrás, lo normal antes de un drop) se detectan
aparte y no tienen ajustes: valen igual para todos los temas.

### Reglas por sección (`rules`) y efectos (`effects`)

`rules` dice qué efecto se pone en cada parte del tema; `ambient_rules` lo mismo para el estilo «Ambiente» (encima de sus valores
propios). Cada regla es `{"fx": "<efecto>", "params": {…}}`, o una **lista** de varias que se alternan en las secciones sucesivas del
tema. Partes: `intro`, `groove` (con bombo, también si Rekordbox dice «Up»), `peak_soft|medium|hard` (picos según intensidad), `breakdown` (sin bombo), `buildup`
(subida que acaba en drop), `buildup_light` (subida sin drop), `pre_drop` (justo antes del drop, con `beats`), `blackout` (apagón
antes del drop, con `beats`), `drop_soft|medium|hard`, `outro`, `hit_blackout` y `hit` (golpes sueltos), y los
huecos cortos del bombo: `mini_blackout` (apagón; si sigue sonando algo, solo el último beat), `mini_fill` (sigue la melodía),
`mini_roll` (redoble) y `mini_drop` (al volver el bombo). El brillo de `intro`, `groove`,
`melody`, `breakdown` y `outro` baja solo en las partes flojas del tema.

Tres partes siguen lo que suena: `melody` (breakdowns en los que la música sube y baja; en los demás va `breakdown`), `broken` (ritmos rotos: la
luz salta en los golpes del tema, con los colores del efecto de esa parte) y `roll` (redoble que acelera antes de un drop, en lugar de
`pre_drop`). `"levels": "track"` quiere decir que el dibujo sale del análisis de cada tema: no lo quites. Con `"fx": null` en
`melody`, `broken` o `roll` se vuelve a los efectos de siempre. Pon `"fx": null` para
que una parte no lleve efecto.

**Subidas antes de un drop** (`buildup`, y `prebuild` para las primeras cuando hay varias seguidas): llevan `rise`, la luz que entra
por las dos puntas de cada tira y se cierra en el centro, empujada por lo que suena. Varias seguidas son una sola subida, sin volver a
empezar. Para las de antes, `"buildup": {"fx": "build", …}` y `"prebuild": {"fx": "prebuild", …}`.

**Estilo de cada drop** (`style_…`): los drops, y los picos que los siguen, llevan el efecto de lo que suena en ellos: `style_kick`
(bombo y casi nada más), `style_riff` (un dibujo que se repite cada compás), `style_offbeat` (a contratiempo), `style_clap` (la caja
del 2 y el 4 manda) y `style_melody` (una melodía llena). Los colores y el golpe de entrada salen de `drop_soft|medium|hard` y
`peak_soft|medium|hard`, que también ponen el efecto cuando el drop no destaca por nada. Con `"fx": null` en un `style_…`, ese
estilo deja de distinguirse; en una lista, cada sonido nuevo del mismo estilo lleva la siguiente variante. Dentro de un drop, la luz cambia cuando cambia el sonido (como poco, cada 8 compases); si no cambia,
el efecto sigue al menos `chorus_min_beats` beats.

Parámetros más útiles:

| Parámetro | En | Qué hace |
|---|---|---|
| `color`, `color2` | todos | Nombre (`"rojo"`, `"azul"`, `"blanco"`…), `"#ff0080"` o el color del tema: `"$primary"`, `"$secondary"`, `"$accent"` (salen de la tonalidad, así cada tema tiene sus tonos) |
| `beats` | wave, chase, follow, pre_drop, blackout | Velocidad (beats por vuelta: **menos = más rápido**) o duración en beats |
| `floor` | pulse, alternate, chase, wave, twinkle, melody, kicks | Brillo de la parte «apagada» (0-1). **`0`**: oscuridad → luz → oscuridad, más pegada. **Subir** (0,3): más suave, siempre hay algo de luz |
| `punch` | cualquier fondo | Destello al arrancar que se apaga en esos beats. Da fuerza a los drops |
| `density` | twinkle | Parte de las luces que destellan a la vez. **Subir**: más movido |
| `max_pct` | twinkle | Tope de luces encendidas a la vez (%) |
| `strips_pct` | pulse | En cada beat late solo este % de tiras, elegidas al azar |
| `scope` | chase | `"room"` (recorre la sala), `"board"` (las tiras de cada placa) o `"strip"` (dentro de cada tira; en círculos, da vueltas) |
| `split` | alternate | Qué se turna: `"zones"` (pares/impares), `"board"` (mitad de tiras de cada placa) o `"room"` (mitad de la sala) |
| `hz` | strobe | Destellos por segundo. **Bajar** (8-10) si molesta |
| `boost` | flash, strobe, roll | Intensidad propia de ese destello (%) |
| `dur_ms` | flash, strobe, build… | Duración (ms); `"until_next"` = hasta el siguiente efecto |
| `accel_beats`, `end_beats`, `strobe_beats` | follow | Cuántos beats acelera al final, la vuelta más rápida y el strobe final |

Ejemplo: drops sin strobe previo y apagón de 2 beats:

```json
{"lights": {"rules": {
  "pre_drop": {"fx": null, "params": {}},
  "blackout": {"fx": "off", "params": {}, "beats": 2}
}}}
```

`effects` guarda los valores por defecto de cada efecto (lo que se usa si una regla no dice nada).

### Montaje (`layout`)

Las tiras, partes, pines, placas y su sitio en la sala. **No lo edites a mano**: usa «Mis tiras» y «Configurador» (módulo Luces), que
comprueban los límites y mandan el montaje a las placas.

---

## Mejor no tocar

Son internos o solo para desarrollo; cambiarlos puede dejar la app sin conectar:

- `rekordbox.process_name`, `offsets_dir`, `offsets_url`, `use_signatures`, `disable_field_after`, `calibration_tracks`;
- `library.*` (`master_db_path` solo si la app no encuentra tu biblioteca de Rekordbox, `db_key` solo si no puede abrirla;
  `copy_before_open` siempre `true`);
- `live.*` (`poll_interval_ms`, `reconnect_interval_s`, `position_jump_tolerance_s`, `max_consecutive_read_errors`,
  `load_debounce_ms`, `empty_deck_without_bpm`);
- `dj.last_used` (lo guarda la app), `dj.mixxx.*`, `dj.virtualdj.*`, `dj.serato.db_path`, `library_dir`, `controller`,
  `history_poll_ms`, `copy_before_open`;
- `history.dir`, `audio.sample_rate`, `channels`, `block_ms`, `peaks_per_s`, `review_http_port`;
- `cloud.url`, `credentials_file`;
- `lights.esp32_port`, `events_dir`, `simulator_port`, `simulator_http_port`, `simulator_leds`, `web_port`.
