# Otros programas de DJ: Mixxx, Serato DJ y VirtualDJ

## Estado a 28 de diciembre de 2026

Los tres están programados en `src/rkbx_practice/dj/`, y MixReplay y Mixlight usan el que esté abierto. **Esta es la parte al
día; lo demás es la investigación de partida**, que se conserva por las fuentes y los formatos.

| | Mixxx | Serato DJ | VirtualDJ |
|---|---|---|---|
| Cómo se lee | **Su memoria, buscando los controles por su nombre**: sin offsets ni calibrar | Tema, del historial. **Todo lo demás, de su memoria, buscando los controles por su nombre**: sin calibrar | Su OSC, que **pide la licencia Pro** |
| Probado en real | Con la 2.5.6 | Con la 5.2.0.646 y una DDJ-FLX6 | Solo que con una licencia LE recibe y no contesta. Sin probar con una Pro |
| Si falla | Mapeo propio por MIDI virtual (`dj.mixxx.live_source: "midi"`) | La tabla calibrada de esa versión; sin ella, posición estimada con el PLAY y mandos por MIDI si Windows deja compartir la controladora | Solo la biblioteca |
| Versión nueva | No hace falta nada | En principio, nada. Si no se encuentran los controles, Opciones → Calibrar o probar el programa de DJ…, o `dj calibrate` | No hace falta nada |
| Mixlight | Completo | Completo si se leen sus controles o hay tabla; si no, acceso limitado | En pruebas |

- **Análisis para las luces**: si el mismo tema está en Rekordbox, se usa el suyo. Si no, lo saca la app del propio audio (`library/audio_analysis.py`):
  onda por bandas, rejilla y secciones. Ya no hace falta Rekordbox.
- **Licencias**: la memoria de VirtualDJ se descartó por su contrato. La de Serato se usa por decisión del usuario
  (`dj.serato.memory_position: false` la quita).
- **Efectos y botones** (28 diciembre 2026): Mixxx y Serato los dan igual que los faders, por su nombre y sin
  calibrar; VirtualDJ, no. Detalle al final. «Probar» (Opciones → Calibrar o probar el programa de DJ…) enseña en directo todo
  lo que se lee de los dos.
- **La web** ya los anuncia: Rekordbox, Serato DJ y Mixxx en versiones concretas; VirtualDJ, «en pruebas, con licencia Pro».
- **Pendiente**: VirtualDJ con licencia Pro, comprobar Serato en otra versión y las etiquetas GEOB de Serato (rejilla propia).

## La investigación de partida

Encargo del usuario: llevar MixReplay (sesiones, tachado en vivo, grabación y detecciones) a Mixxx,
Serato DJ y VirtualDJ. Decisión del usuario (13 diciembre 2026): **los tres a la vez**.
Datos necesarios por deck: tema cargado, BPM, posición, play, fader, EQ HI/MID/LOW, TRIM; global:
crossfader. Biblioteca: temas (ruta, BPM, tonalidad, duración), playlists, rejilla y forma de onda.

Límite: desde la sesión de investigación no se pudo abrir virtualdj.com, serato.com ni
manual.mixxx.org (red); lo marcado «sin confirmar» era lo que había que comprobar en un PC con el programa.

### Resumen

| | Mixxx 2.5.6 (estable) | Serato DJ Pro 4.x | VirtualDJ 2025/26 |
|---|---|---|---|
| Vía en vivo | **Mapeo JS propio → puerto MIDI virtual** (SysEx cada 20 ms) | **Historial en `master.sqlite`** (tema por deck) + **MIDI de la controladora** compartido (fader, EQ, TRIM, crossfader, play) | **OSC nativo con suscripciones** (`/vdj/subscribe/…`); si no basta, **plugin C++ del SDK 8** que envía por UDP |
| Tema cargado | Al cargar: `duration`+`file_bpm`+`file_key` y se busca en la BD (ambiguo si hay duplicados). Título/artista solo en 2.7 (`engine.getPlayer`) | `history_entry` (deck, ruta, bpm, key) ~1 s tras cargar | `deck N get_filepath` |
| Posición | `playposition × duration` (exacta) | **No hay**: estimada con play + pitch (sin loops ni hot cues) | `get_position` / `song_pos` (exacta) |
| Biblioteca | `mixxxdb.sqlite` (library, track_locations, Playlists, crates); rejilla protobuf en `beats`; onda en `analysis/` (zlib + protobuf, 3 bandas) | `master.sqlite` (4.x) o `database V2` + `Subcrates` (3.x); rejilla y onda en etiquetas GEOB | `database.xml` (BPM = 60 / `Scan@Bpm`; rejilla en `Poi type=beatgrid`); playlists `.m3u`; onda en caché no documentada |
| Latencia | 20-30 ms | controles: muy baja; tema: ~1 s | OSC: al cambiar; plugin: un bloque de audio |
| Licencia / riesgo | Mixxx GPL-2+: el mapeo .js se publica como GPL, nuestra app no queda afectada (otro proceso). loopMIDI gratis (preguntar a su autor para distribuirlo) o Windows MIDI Services | Sin SDK ni API. Esquema SQLite sin documentar y cambia con versiones. Puerto MIDI compartido: hace falta Windows MIDI Services (Win 11) o un repartidor | EULA prohíbe ingeniería inversa → memoria descartada. Plugins y Network Control: **posible licencia Pro** (sin confirmar); la gratuita no admite controladora |
| Memoria | No hace falta | Último recurso (EULA probablemente lo prohíbe; sin proyectos previos) | Descartada (EULA) |

Descartados: OSC de Mixxx (no publicado; PR #14388 en borrador), historial de Mixxx para tachar
(escribe 0-2 s **después de sonar**, no al cargar), Live Playlists de Serato (internet, solo título),
salida MIDI de Serato (solo LEDs on/off), Serato Remote (protocolo cerrado), Network Control de
VirtualDJ para sondeo rápido (se satura), historial de VirtualDJ (tras `historyDelay`).

### Mixxx
- Controles de un mapeo: `[ChannelN]` `play`, `playposition`, `duration`, `bpm`, `file_bpm`,
  `file_key`, `rate`, `volume`, `pregain`, `track_loaded`, `loop_enabled`, `loop_start_position`,
  `loop_end_position`; EQ `[EqualizerRack1_[ChannelN]_Effect1]` `parameter1/2/3` (LOW/MID/HIGH);
  filtro `[QuickEffectRack1_[ChannelN]],super1`; `[Master],crossfader`. `beginTimer` mínimo 20 ms.
- Salida: el motor JS (QJSEngine) no tiene sockets → `midi.sendSysexMsg` a un puerto virtual.
  El puerto debe existir antes de abrir Mixxx; Mixxx recibe su propio eco (ignorarlo). Convive con
  el mapeo de la DDJ-FLX4 (cada dispositivo su mapeo).
- Ruta del tema: no accesible desde JS en 2.5; en 2.6 beta solo en pantallas QML; en 2.7 (`main`)
  título/artista/álbum/key sin ruta. Opción limpia: proponer a Mixxx añadir la ruta a `getPlayer`.
- Fuentes: `controllerscriptinterfacelegacy.h`, `playerinfo.cpp`, `setlogfeature.cpp`,
  `res/schema.xml`, `src/proto/beats.proto`, `src/proto/waveform.proto` (github.com/mixxxdj/mixxx).

### Serato DJ
- 4.x (desde agosto 2025): `%APPDATA%\Serato\Library\master.sqlite` (WAL; comprobar ruta):
  `history_session`, `history_entry` (`deck`, `start_time`, `end_time` 0/-1 mientras está cargado,
  `bpm`, `key`, `file_name`, `location_id`, `length_ms`). Algunas columnas usan funciones SQLite
  propias de Serato: leer columnas en bruto, solo lectura, mejor sobre copia.
- 3.x: `_Serato_\History\Sessions\*.session` (binario, se escribe al cargar/expulsar),
  `database V2`, `Subcrates\*.crate`, GEOB (Autotags, BeatGrid, Markers2, Overview).
  Referencias: ben-xo/sslscrobbler (MIT), Holzhaus/serato-tags, serato-tools (MIT, PyPI).
- Controles: la DDJ-FLX4 envía MIDI; en WinMM solo un programa abre cada puerto → Windows MIDI
  Services (varios clientes, Windows 11 reciente; sin confirmar) o repartidor. Comprobar si en modo
  Serato la FLX4 va por MIDI o HID.

### VirtualDJ
- VDJScript da todo: `deck 1 get_bpm`, `get_position`, `get_filepath`, `play`, `volume`,
  `eq_high/mid/low`, `gain`, `crossfader`, `get_loop`…
- OSC: `/vdj/query/<script>` y `/vdj/subscribe/<script>` (envía al cambiar al puerto de vuelta;
  nombre del ajuste y licencia sin confirmar).
- Plugin SDK 8 (DLL x64, cabeceras gratis, sin firma): tipo «General»/arranque automático;
  `GetInfo`/`GetStringInfo` seguras desde el callback de audio (cuelgues desde hilos propios en 8.1).
- `database.xml` (uno por unidad), `Playlists\*.m3u`, `MyLists\`, `Folders\`.

### Propuesta de arquitectura (hecha)
- Paquete `rkbx_practice/dj/` con un `DjBackend` por programa: `name`, `detect()` (proceso abierto
  y versión), `open_library(cfg) -> InMemoryLibrary`, `make_source(cfg) -> DeckSource`,
  `beat_grid(track)`, `waveform(track)`, `capabilities` (qué datos da: posición exacta, EQ…).
  Rekordbox = lo que hay hoy (master.db + memoria + offsets + calibración), sin cambios de
  comportamiento.
- `rekordbox.*` de config sigue; nuevo `dj.software` (`auto` por defecto: el programa abierto).
- `DeckState.track_path` deja de ser «ruta ANLZ»: clave del tema propia de cada programa (ANLZ en
  Rekordbox, ruta del audio en Serato/VirtualDJ, id en Mixxx); el cruce con la biblioteca lo hace
  el backend. `BeatGridCache` recibe el lector del backend.
- Calibración, offsets, firmas, `/api/v1/offsets` y «versiones compatibles» solo para Rekordbox.
- Dependencias nuevas posibles (se preguntarán antes): `mido` + `python-rtmidi` (MIDI para Mixxx y
  Serato), decodificador protobuf (o uno mínimo propio, sin dependencia) para Mixxx.
- Textos «Rekordbox» (≈ 90 en la app, 10 en la landing, 2 en términos, 18 en README): los que hablan
  del programa en uso pasan a `{dj}` (nombre del programa detectado: «Buscando programa de DJ…»,
  «Mixxx 2.5.6 detectado», «Cargando la biblioteca de Serato…», «analízalo en VirtualDJ»); los de
  calibración y offsets se quedan como Rekordbox. Web: título y textos «práctica para DJs con
  Rekordbox, Mixxx, Serato y VirtualDJ» solo cuando cada uno funcione; tabla de compatibilidad por
  programa; aviso de marcas ampliado (Serato Limited, Atomix Productions; Mixxx es libre).

## Cómo está hecho

- `dj/__init__.py`: registro, `resolve_backend` (`dj.software`; `auto` = el programa abierto, si no
  `dj.last_used`, si no Rekordbox), `detect_running` (`dj/processes.py`, lista de procesos de Windows
  con ctypes). `library.load_library` abre la biblioteca del programa elegido y la marca
  (`InMemoryLibrary.dj_backend`); `PracticeController.backend` crea la fuente en vivo y el lector de
  rejillas (`BeatGridCache(raw_keys=True)`). `ConnectionStatus.software` lleva el nombre a la ventana.
- `DeckState.track_path` es ahora la clave del tema de cada programa: ruta ANLZ (Rekordbox),
  `mixxx:<id>` (Mixxx), ruta del audio (Serato, VirtualDJ). `InMemoryLibrary.track_by_file_path`.
- Mixxx: `dj/mixxx_memory.py` (memoria, por nombre de control), `dj/mixxx.py`, `dj/mixxx_protocol.py` (SysEx), `dj/mixxx_mapping/MixReplay.{midi.xml,js}`
  (probado con Node y un Mixxx simulado). Rejilla del protobuf `beats` sin dependencia.
- Serato: `dj/serato_memory.py` (memoria, por nombre de control), `dj/memory_position.py` (reserva: tabla calibrada), `dj/serato.py` (historial 4.x, biblioteca 4.x por
  nombres de columna y posición estimada de reserva), `dj/serato_files.py` (database V2 y crates de 3.x),
  `dj/controllers.py` (DDJ-FLX4/DDJ-400, sacado del mapeo de Mixxx). Sin rejilla (GEOB pendiente).
- VirtualDJ: `dj/virtualdj.py` (database.xml, m3u/vdjfolder, OSC con suscripción y consulta de
  respaldo a 10 Hz; VDJScript corregible en `dj.virtualdj.scripts`), `dj/osc.py`.
- MIDI: `dj/midi.py` con `mido` + `python-rtmidi` (extra `midi`).
- La calibración vale para Rekordbox y Serato, con las tablas en `data/offsets/` y `data/offsets/serato/`.

## Efectos y botones de Mixxx

Comprobado con Mixxx 2.5.6 (una copia de prueba, pulsando sus botones desde el teclado). Se leen en
`dj/mixxx_memory.py` y acaban en los mismos eventos que los de Rekordbox:

| Dato | Control de Mixxx |
|---|---|
| Efectos (`FX1-1`…`FX4-4`) | `[EffectRack1_EffectUnitU_EffectE]` `enabled` y `loaded_effect`: posición, desde 1, en la lista `VisibleEffects` de su `effects.xml` |
| Nivel y canales de cada unidad | `[EffectRack1_EffectUnitU]` `mix`, `enabled`, `group_[ChannelN]_enable` |
| Filtro (knob) | `[QuickEffectRack1_[ChannelN]]` `super1`, `enabled`, `loaded_chain_preset` (posición en `QuickEffectPresetList`) |
| SYNC, tono fijo, SLIP, QUANTIZE, cascos | `[ChannelN]` `sync_enabled`, `keylock`, `slip_enabled`, `quantize`, `pfl` |
| MASTER (líder) | `sync_mode` = 2 |
| Clave que suena | `key` menos `file_key` (1-12 mayores, 13-24 menores): hace falta el tema analizado |
| Hot cues | `hotcue_focus` = el último usado; `hotcue_N_activate` = 1 mientras se pulsa |
| Beat jump | `beatjump_forward`, `beatjump_4_backward`… = 1 mientras se pulsan |

- Un efecto encendido con el MIX de su unidad a cero cuenta como apagado.
- El líder lo elige Mixxx solo al poner o quitar SYNC: esos cambios no se graban como MASTER pulsado. Pulsar el
  botón de líder en un deck sin SYNC también lo enciende: sale solo el SYNC.
- Una pulsación corta de SYNC lo enciende y lo apaga al soltar: son dos eventos.
- No hay beats por efecto, Pad FX ni KEY SYNC. Con `live_source: "midi"` no hay nada de esto.
- Leerlo todo cuesta 1,3 ms por pasada con cuatro decks (0,3 antes).

## Controles de Serato

Comprobado con Serato DJ Pro 5.2.0.646 y la DDJ-FLX6, con temas propios. Se leen en `dj/serato_memory.py`:

- **Los nombres**: un `unordered_map<string, int>` con 1.422 nombres. Nodo: siguiente, anterior, `std::string` en +0x10 y el
  número en +0x30. Se encuentra por el nombre `keylock`.
- **Los valores**: un registro por control con `{número, deck, grupo, hueco}` en +0x10 y, en +0x30, el puntero a su último
  mensaje (`UserIO_IntMessageData`, `…Float…` o `…String…`), que lleva el valor en +0x38. Cada mensaje puede estar en otro
  sitio, así que siempre se sigue el puntero y se comprueba que es de ese control.
- **La controladora**: el objeto `DualControlledController`, con la posición de cada mando de 0 a 1 (desde +0x54, 0x34 por
  deck). De ahí salen TRIM y filtro, solo si su fader y su EQ dicen lo mismo que los controles con nombre.

| Dato | Control de Serato (grupo 0 = decks; 4 = efectos) |
|---|---|
| Posición, BPM, tempo, play | `playhead_position` (s), `bpm`, `pitch` (fracción), `is_play`; `song_loaded` = 0, deck vacío |
| Fader y EQ | `upfader`, `deck_eq_level_hi`, `_mid`, `_lo` (0..1). `trim`, `deck_eq_hi` y `channel_effects_value` existen, pero no cambian |
| Efectos (`FX1-1`…`FX2-3`) | `effect_select` (nombre), `effect_level_1_slot_enable`, `effect_level_1_slot_parameter_1` (nivel) |
| Canales y beats de cada unidad | `effect_bank_channel_assign` (0 = Master, 1-4), `effect_bank_beats_multiplier_info` (texto) |
| Filtro | Nombre: `channel_effects_select` (Filter, Dub Echo, Reverb, Noise). Giro: la controladora |
| SYNC, tono fijo, SLIP, QUANTIZE, KEY SYNC, cascos | `sync`, `keylock`, `slip_mode`, `quantize` (uno para todos los decks), `musical_key_sync`, `pfl` |
| Loop | `loop`, `loop_start_point` y `loop_end_point` (ms) |
| Hot cues | `cue_point` hueco 0-7 = 1 mientras se pulsa |
| Clave que suena | `absolute_key_shift` (semitonos) |

- **Beat jump**: además de `beat_jump`, se reconoce por su medida (un salto de 1, 2, 4… beats justos, sin loop ni SLIP).
- No hay deck MASTER, y el punto del botón CUE no se ha encontrado: ese salto sale «a mano».
- Buscarlo todo cuesta 4-5 segundos al conectar, y leerlo, 1 ms por pasada con cuatro decks. Con el PC sin memoria libre, Windows
  guarda parte de Serato en el disco y la búsqueda puede pasar de un minuto.
- **Sin comprobar**: beat jump con los pads, cambio de clave, el crossfader y otra versión de Serato. TRIM, filtro y EQ se han
  visto en reposo, no girándolos.
