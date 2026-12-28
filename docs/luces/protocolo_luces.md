# Protocolo de luces (PC → ESP32)

Un datagrama **UDP** por comando, con un objeto **JSON** en UTF-8. Sin respuesta.
Por defecto al puerto 4210 de `rkbx-luces.local` (ESP32 en la Wi-Fi de casa, mDNS) y de
`192.168.4.1` (su propia Wi-Fi, si no hay Wi-Fi de casa). El simulador
(`python -m rkbx_practice lights simulate`) entiende exactamente lo mismo.

```json
{"fx": "flash", "color": "blanco", "dur_ms": 400, "zones": "odd"}
```

Los mismos JSON se pueden mandar por HTTP: `POST http://<IP de la placa>/send` con
`Content-Type: application/json` (200 si se acepta, 400 si no es válido). `GET /info` devuelve los
datos de la placa y `GET /` es la página para probar los efectos.

## Montaje y zonas

El montaje se cambia sin reprogramar (página **Mis tiras** de Mixlight, `lights.layout` en
`config/config.json`): hasta **4 tiras** por placa, una en cada salida, cada una con su **pin** (elegible: 4, 13, 14, 16-19,
21-23, 25-27, 32, 33), sus **píxeles** (hasta 1000) y **segmentos** (hasta 8, 32 zonas por placa). Las placas que hagan falta: el tope es la memoria del ESP32 (64 placas, 2048 zonas). Cada segmento es
una **zona**; se numeran tira a tira. Ejemplo con 3 tiras × 3 segmentos:

| | Segmento 1 | Segmento 2 | Segmento 3 |
|---|---|---|---|
| Tira 1 | 1 | 2 | 3 |
| Tira 2 | 4 | 5 | 6 |
| Tira 3 | 7 | 8 | 9 |

Con tiras distintas (p. ej. tira 1 con 4 segmentos y tira 2 con 2): tira 1 → 1-4, tira 2 → 5-6.
Los segmentos se reparten los píxeles de su tira a partes iguales (14 píxeles en 3 → 4 + 5 + 5).

`zones` (opcional, por defecto todas):

| Valor | Zonas |
|---|---|
| `all` / `todas` | todas |
| `odd` / `impares` | 1, 3, 5… (con 3 × 3: tablero de ajedrez) |
| `even` / `pares` | 2, 4, 6… |
| `strip:N` / `tira:N` | los segmentos de la tira N |
| `section:N` / `seccion:N` / `segmento:N` | el segmento N de cada tira que lo tenga |
| `1,5,9` o `[1,5,9]` | lista |

### Comandos de montaje

| `fx` | Parámetros | Qué hace |
|---|---|---|
| `hello` | — | «Buscar placas»: la app lo envía por difusión y cada placa responde (a quien preguntó) con `{"rkbx":"luces","id":"a1b2c3","host":"rkbx-luces-a1b2c3.local","ip":"…","strips":3,"px":[14,14,14],"zones":9,"zone0":0,"ap":false,"net":"home","mic":false,"level":100,"flash":100,"recovered":0,"build":"…","ota":"…","stack":2900,"up":3600}` (`net`: `home` = Wi-Fi de casa, `master` = ha creado la Wi-Fi `RKBX-LUCES`, `client` = unida a la de otra placa; `px` = puntos de luz de cada tira que tiene puestos ahora; `level` y `flash` = intensidad general y de los destellos; `recovered` = efectos que no llegaron y puso el `sync`; `build` = programa que lleva; `ota` = estado de la actualización por Wi-Fi; `stack` = memoria libre al recibir; `up` = segundos encendida). `GET /info` da lo mismo. No cambia las luces |
| (cualquiera rítmico) | `floor` (0..1) | En `pulse`, `alternate`, `chase`, `wave` y `twinkle`: brillo de la parte «apagada». `0` = oscuridad total (los drops: oscuridad → luz → oscuridad). Sin indicar: en `alternate` y `chase` la parte que no toca queda **apagada** (0) y la que toca baja hasta 35 %/40 %; en `pulse` y `wave`, 25 %; en `twinkle`, 0 (fondo apagado) |
| (cualquier fondo) | `punch` (beats) | Arranque fuerte: al aplicarse, un destello del color del efecto que se apaga en `punch` beats (con la intensidad de los destellos) y deja el efecto. Lo llevan los drops y minidrops |
| `layout` | `strips`: `[{"leds": 14, "segments": 3, "pin": 32, "x": 0.5, "y": 0.25, "angle": 0, "len": 0.175, "rev": false}, …]`, `aspect` | Posición en la sala (diseñador de escenario, vista desde arriba): `x`, `y` = centro de la tira (0..1 del ancho/fondo), `angle` en grados, `len` = largo en fracción del ancho de la sala, `rev` = el cable de datos entra por el otro extremo; `aspect` = fondo/ancho (solo lo usa el simulador). Con ellos la ola y la persecución van de izquierda a derecha de la sala. Sin `x`, el ESP32 coloca las tiras centradas una debajo de otra. **Formas** (opcionales, por tira): `shape` = `line` (por defecto), `arc` (arco de `bend` grados; negativo = hacia el otro lado), `circle` (anillo), `corner` (dobla `bend` grados, 90 = L, en `split` del largo) `rect` (marco de proporción `ratio` = ancho/alto) o `vline` (tira en **vertical**: sube desde su altura según su largo; vista desde arriba es un punto, así que todas sus luces tienen la misma x en la sala y la ola/persecución la tratan como una columna). **Altura** (opcional, por tira): `z` = altura desde el suelo en fracción del ancho de la sala (como `len`); solo la usan el simulador y la vista 3D, el ESP32 la acepta y la ignora. **Cable entre partes** (opcional, por tira): `gap` = largo del cable que une cada parte con la siguiente, en fracción del ancho (como `len`, que es solo lo que tiene luces); el recorrido es `len` + `gap` × (partes − 1) y las luces de cada parte van después de los cables anteriores (`Engine::pixelT`). Sin `gap`, las partes van pegadas. **Varias placas**: cada placa recibe solo sus tiras más `zone0` (su primera zona, desde 0), `segs` (partes de las tiras de TODAS las placas, en orden) y `cx` (x del centro de cada zona, ‰ del ancho); así `zones` (`odd`, `strip:N`, listas…) usa la numeración común y la persecución recorre todas las placas en orden. Cambia el montaje y lo guarda en la memoria del ESP32 (se recuerda al reiniciar). Píxeles y segmentos se aplican al momento; si cambian los pines o el número de tiras, el ESP32 se reinicia (≈1 s) para usarlos. La app lo envía al activar «Luces» y al guardar el montaje |
| `map` | `strip_at`, `segs`, `zone_at`, `cx` | Solo con muchas placas. Cada comando lleva como mucho 32 tiras en `segs` y 64 zonas en `cx`: si hay más, `layout` lleva las primeras más `total_strips` y `total_zones`, y detrás va un `map` por cada trozo (desde qué tira y desde qué zona, contando desde 0). El ESP32 lo guarda como el montaje. Un firmware anterior al 23 de diciembre de 2026 no lo entiende |
| `brightness` | `level` (0-100), `flash` (0-100, opcional) | Intensidad máxima de todas las luces (curva perceptiva: 50 % ≈ 25 % de potencia) y, con `flash`, la de los destellos (`flash` y `strobe`, también el golpe del drop), que nunca queda por debajo de `level`. Se guardan en el ESP32 |
| `flash`, `strobe` | `boost` (0-100, opcional) | Intensidad propia de ese destello (en vez de la `flash` de `brightness`); tampoco baja de `level` |
| `mic` | `mode`: `on`, `off` o `auto` | Modo micrófono de las placas con un módulo MAX9814: `on` = las luces siguen la música que oye la placa (tempo, beats, breakdowns y drops) y se ignoran los efectos de la app; `off` = nunca; `auto` (por defecto) = la placa usa el micrófono si la app lleva 15 s sin mandar efectos. La app manda `on` en acceso limitado (sin posición o fader) y `auto` cuando sigue el directo, y lo repite cada 10 s. Se guarda en el ESP32. El simulador lo ignora. La respuesta a `hello` lleva `"mic": true` si la placa tiene micrófono |
| `identify` | `dur_ms` | Cada zona parpadea con su color y su primer píxel en blanco, para ver qué número tiene cada una |
| `last` | `color` (blanco), `dur_ms` (15000), `zones` | Solo el **último punto de luz** de cada zona indicada parpadea (el resto de esas zonas, apagado). «Mis tiras» lo usa para contar los puntos de una tira: con `zones` = su última parte, se enciende justo el final de la tira si el número de puntos es el correcto |

Cada zona tiene su propio estado: un comando solo cambia las zonas a las que va.

## Efectos

**De fondo** (se quedan hasta el siguiente efecto de fondo en esa zona). Regla del usuario: **las
luces nunca se quedan estáticas**; los fondos por defecto son siempre efectos en movimiento
(`wave`, `twinkle`, `alternate`, `chase`, `pulse`). `color`/`breathe` existen pero no se usan por defecto.

| fx | Parámetros | Qué hace |
|---|---|---|
| `color` | `color` | Color fijo |
| `off` | — | Apagado |
| `pulse` | `color`, `bpm`, `strips_pct` | Golpe en cada beat que decae. `strips_pct` (0-100, sin indicar 100): en cada beat late solo ese % de tiras, al azar; las demás, apagadas |
| `breathe` | `color`, `period_ms` | Sube y baja suavemente |
| `alternate` | `color`, `color2`, `bpm`, `split` | Dos mitades se turnan en cada beat. `split`: `zones` (pares/impares, por defecto), `board` (mitad de las tiras de cada placa) o `room` (izquierda/derecha de la sala) |
| `chase` | `color`, `bpm`, `beats`, `scope` | La luz recorre las zonas, un paso cada `beats` beats. `scope`: `room` (toda la sala, por defecto), `board` (tiras de cada placa) o `strip` (dentro de cada tira; en círculos y arcos da vueltas luz a luz con estela) |
| `wave` | `color`, `color2`, `bpm`, `beats` | Ola de `color` sobre `color2` que recorre cada tira (una vuelta cada `beats` beats; cada tira algo desfasada) |
| `twinkle` | `color`, `color2`, `density`, `bpm`, `floor` | Destellos aleatorios de `color` (fracción `density` de LEDs, nuevo reparto cada medio beat) sobre fondo apagado (`color2` × `floor`). `max_pct` (0-100): como mucho ese % de luces encendidas |
| `melody` | `color`, `color2`, `bpm`, `floor`, `levels` | El brillo sigue la melodía del tema (`levels`); los dos colores se cruzan despacio por la sala. `floor`: brillo mínimo (0,08). Sin `levels`, sube y baja cada 4 beats |
| `kicks` | `color`, `color2`, `bpm`, `floor`, `levels` | La luz salta en los golpes del tema (`levels`) y se apaga en 0,8 beats: en el beat con `color`, fuera del beat con `color2`. Sin `levels`, un golpe por beat |

`levels` es el dibujo del tema, en cifras hexadecimales (como mucho 256). En `melody`, `kicks` y `rise`, cuatro por beat (0 = nada, f = lo más fuerte);
al acabarse, vuelve a empezar, así que la app manda otro trozo cada 64 beats. En `roll`, una por beat: cuántos golpes tiene (0, 1, 2, 4 u 8).
En `melody` y `kicks`, `phase` son los beats que han pasado desde el principio del dibujo y puede pasar de 1 (la app lo usa al
engancharse a un tema empezado).

**Temporales** (encima del fondo, durante `dur_ms`; luego vuelve el fondo):

| fx | Parámetros | Qué hace |
|---|---|---|
| `flash` | `color`, `dur_ms` | Destello que se apaga poco a poco |
| `strobe` | `color`, `dur_ms`, `hz` | Estroboscopio. Apaga el efecto de fondo anterior (igual que `rainbow`, `build`, `build_light`, `prebuild`, `rise`, `follow` y `roll`) |
| `rainbow` | `dur_ms`, `speed` | Arcoíris que se mueve |
| `prebuild` | `color`, `dur_ms` | Carga: las luces se encienden al azar, una a una, hasta llenarlo todo en `dur_ms`. Las subidas que acaban en un drop usan ahora `rise` |
| `build` | `color`, `dur_ms` | Tensión: trozos de 2 luces se encienden al azar (con un chispazo blanco) y se van sumando hasta llenarlo todo al final de `dur_ms` |
| `rise` | `color`, `color2`, `bpm`, `dur_ms`, `levels`, `floor`, `start_pct`, `end_pct` | Subida antes de un drop: la luz entra por las dos puntas de cada tira y se cierra en el centro. Avanza un paso en cada beat, nunca retrocede y `levels` (cuatro cifras por beat) la empuja más allá del avance. Pasa de `color` a `color2`. `floor`: brillo mínimo (0,2), que crece según se cierra. `start_pct` y `end_pct` (0 y 100): avance al empezar y al acabar, para que varios seguidos sean una sola subida. Con `levels`, dura lo que el dibujo al BPM de verdad; sin él, `dur_ms` y un latido por beat. Apaga el fondo |
| `build_light` | `color`, `dur_ms` | Subida suave: trozos al azar, tenues, que solo llenan ~60 % |
| `follow` | `color`, `bpm`, `dur_ms`, `beats`, `end_beats`, `accel_beats`, `strobe_beats` | Una luz con estela da vueltas a cada tira a ritmo constante (`beats` beats por vuelta). Solo acelera en los últimos `accel_beats` (2), hasta `end_beats` por vuelta y nunca en menos de 350 ms, y acaba en un strobe de `strobe_beats` beats. Con los dos a 0, son vueltas lentas y sin strobe. Apaga el fondo. Se alterna con el strobe antes del drop |
| `roll` | `color`, `bpm`, `dur_ms`, `levels`, `boost` | Redoble: destella en cada golpe (`levels` = golpes de cada beat), en trozos de 2 luces al azar, cada vez más luces y más fuerte. Apaga el fondo y usa la intensidad de los destellos. Sin `levels`, acelera de 1 a 8 golpes por beat |

Colores: nombre en español o inglés (`rojo`, `verde`, `azul`, `blanco`, `amarillo`, `naranja`,
`morado`, `rosa`, `cian`, `magenta`, `negro`…), `#rrggbb` o `[r, g, b]`.
Un `fx` desconocido no debe romper nada (el simulador hace un pulso breve).

`bpm` llega ya resuelto con el BPM real del deck (en los archivos de efectos aparece como `"live"`).

## Sincronización con el beat (latencia)

- Los efectos que siguen el beat (`pulse`, `alternate`, `chase`, `wave`, `twinkle`) llevan `phase`
  (0..1): en qué punto del beat está la música en el momento en que el comando debe aplicarse. El
  ESP32 debe arrancar su reloj de beats en `ahora − phase × (60000 / bpm)` ms.
- Cada compás llega `{"fx": "sync", "bpm": 131.5, "phase": 0.0}` en el instante del primer beat del
  compás. No cambia el efecto ni el color: solo re-alinea el reloj de beats y el BPM (si se mueve el
  pitch, las luces no se desfasan). Conserva el n.º de beat para alternancias y persecuciones.
- **Efectos perdidos** (25 diciembre 2026): el UDP no avisa si un paquete no llega. Los efectos que cambian el
  fondo llevan un número, `n`, y el `sync` repite el que tiene que estar puesto:
  `{"fx": "sync", "n": 812, "bpm": 131.5, "phase": 8.0, "set": "wave", "color": "#ff0000", "beats": 4}`. `set` es el
  efecto, con sus parámetros y su `n`, y `phase` son los beats que lleva (puede pasar de 1). Cada zona guarda el `n`
  de su efecto: si no tiene ninguno o es menor, lo pone por donde va; si es el mismo o mayor, solo ajusta el reloj.
  Con capas en zonas distintas llega un `sync` por capa. Sin compases (reposo, deck parado) se repite cada 4 s. Los
  efectos temporales (strobe, subidas, redobles) no se repiten. Un comando sin `n` (página de la placa, botones de
  prueba) se queda hasta el efecto siguiente. Un programa anterior ignora `set` y `n`.
- La app ya adelanta todos los envíos `lights.latency_compensation_ms` (calibrable con el botón
  **Latencia…**: metrónomo con un `flash` de 80 ms en cada beat) y los programa al milisegundo,
  así que el ESP32 debe aplicar cada comando en cuanto lo recibe.

## Colores por tema

Los archivos de efectos usan la paleta del tema (`$primary`, `$secondary`, `$accent`, sacados de su
tonalidad Camelot) y llegan al ESP32 ya convertidos a `#rrggbb`.
