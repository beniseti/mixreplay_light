"""Traducción de los mensajes que no escribe la ventana pero acaban en ella: estado de la conexión,
errores de cada programa de DJ, audio, nube, actualizaciones y resumen de una sesión.

Los módulos que los escriben los pasan por `tr()` (ver i18n.py). `tests/app/test_i18n.py` comprueba que
no falte ninguno.
"""

from __future__ import annotations

MESSAGES: dict[str, str] = {
    # --- conexión con el programa de DJ
    "Modo demostración (datos simulados)": "Demo mode (simulated data)",
    "Buscando {software}…": "Looking for {software}…",
    "Recargando offsets…": "Reloading offsets…",
    "{software} se ha cerrado. Reintentando…": "{software} has closed. Trying again…",
    "{error}. Reintentando…": "{error}. Trying again…",
    "Demasiados errores de lectura. Reconectando…": "Too many read errors. Reconnecting…",
    "Error interno. Reintentando…": "Internal error. Trying again…",
    " Desactivado por valores imposibles:": " Turned off because of impossible values:",
    " Desactivado por valores imposibles: {disabled}.": " Turned off because of impossible values: {disabled}.",
    "Lectura en vivo activa.": "Live reading is on.",
    "Lectura en vivo activa ({label}).": "Live reading is on ({label}).",
    " No se lee: {missing}.": " Not read: {missing}.",
    " Rekordbox {version} aún no tiene offsets propios: se prueban los de {from_version} y puede que algún dato no "
    "funcione.":
        " Rekordbox {version} has no offsets of its own yet: the ones for {from_version} are being tried and some data "
        "may not work.",
    "Esta versión de Rekordbox ({version}) todavía no se puede leer. La biblioteca y las sesiones funcionan, pero la app "
    "no ve lo que pasa en los decks. Puedes calibrarla en Opciones → Calibrar o probar el programa de DJ…":
        "This version of Rekordbox ({version}) can't be read yet. The library and the sessions work, but the app can't "
        "see what happens on the decks. You can calibrate it in Options → Calibrate or test the DJ software…",
    "El tamaño de puntero de los offsets no coincide con el proceso.": "The offsets' pointer size doesn't match the process.",
    "Modo limitado: sin lectura en vivo": "Limited mode: no live reading",
    "No conectado": "Not connected",
    "offsets de Rekordbox {from_version}, de prueba": "Rekordbox {from_version} offsets, on trial",
    "offsets propios": "own offsets",
    "offsets descargados": "downloaded offsets",
    "offsets hallados con firmas": "offsets found by signature",
    "La lectura de memoria solo funciona en Windows": "Reading memory only works on Windows",
    "Falta pymem. Instálalo con: pip install pymem": "pymem is missing. Install it with: pip install pymem",
    "No se encuentra {process_name} en ejecución": "{process_name} is not running",
    "No se encuentra el módulo {process_name}": "Module {process_name} not found",
    # --- bibliotecas
    "No existe {path}": "{path} does not exist",
    "No existe {db}": "{db} does not exist",
    "Falta pyrekordbox. Instálalo con: pip install pyrekordbox":
        "pyrekordbox is missing. Install it with: pip install pyrekordbox",
    "No se encuentra master.db en {original}": "master.db not found in {original}",
    "No se encuentra master.db automáticamente. Indica su ruta en config.json → library.master_db_path":
        "master.db could not be found automatically. Set its path in config.json → library.master_db_path",
    "No se pudo abrir master.db: {error}": "Couldn't open master.db: {error}",
    # --- Mixxx
    "Mixxx no está abierto": "Mixxx is not open",
    "Mixxx se ha cerrado": "Mixxx has closed",
    "No se pueden leer los datos de Mixxx: {error}": "Mixxx data can't be read: {error}",
    "Leyendo Mixxx directamente.": "Reading Mixxx directly.",
    "no aparecen los controles de Mixxx en memoria": "Mixxx's controls don't show up in memory",
    "no se encuentra el valor de los controles de Mixxx": "the value of Mixxx's controls can't be found",
    "no se reconoce el formato de los controles de esta versión de Mixxx":
        "the format of the controls in this Mixxx version isn't recognised",
    "{path} no parece una biblioteca de Mixxx (falta la tabla library)":
        "{path} doesn't look like a Mixxx library (the library table is missing)",
    "No se encuentra la biblioteca de Mixxx ({path}). Indícala en dj.mixxx.db_path.":
        "The Mixxx library was not found ({path}). Set it in dj.mixxx.db_path.",
    "No se sabe dónde está la carpeta de mapeos de Mixxx": "Mixxx's mapping folder is unknown",
    "Escuchando el mapeo de MixReplay en «{port}». Si no llegan datos: en Mixxx, Preferencias → Controladores → ese "
    "puerto → mapeo «MixReplay» activado.":
        "Listening to the MixReplay mapping on “{port}”. If no data arrives: in Mixxx, Preferences → Controllers → that "
        "port → “MixReplay” mapping enabled.",
    "Mixxx ha dejado de enviar datos (¿se ha cerrado?)": "Mixxx has stopped sending data (has it closed?)",
    # --- MIDI
    "Falta el soporte MIDI. Instálalo con: pip install mido python-rtmidi":
        "MIDI support is missing. Install it with: pip install mido python-rtmidi",
    "No se pueden listar los puertos MIDI: {error}": "Can't list the MIDI ports: {error}",
    "No se encuentra el puerto MIDI «{wanted}» (hay: {shown})": "MIDI port “{wanted}” not found (available: {shown})",
    "No se pudo abrir «{name}» (¿lo tiene abierto otro programa?): {error}":
        "Couldn't open “{name}” (is another program using it?): {error}",
    # --- Serato DJ
    "Serato: tema por el historial; posición, mandos, efectos y botones leídos de Serato.":
        "Serato: track from the history; position, controls, effects and buttons read from Serato.",
    "Serato: tema por el historial; fader y EQ {mixer}; posición {position}.":
        "Serato: track from the history; fader and EQ {mixer}; position {position}.",
    "por la memoria": "from memory",
    "por la controladora": "from the controller",
    "sin leer": "not read",
    "leída de la memoria": "read from memory",
    "estimada (sin loops ni hot cues)": "estimated (no loops or hot cues)",
    "Controles de Serato: {controls}. Posición: {position}.": "Serato controls: {controls}. Position: {position}.",
    "Sin mandos de la controladora: {error}": "No controller data: {error}",
    "Historial de Serato: {error}": "Serato history: {error}",
    "Ya se pueden leer los controles de Serato": "Serato's controls can be read now",
    "Serato se ha cerrado": "Serato has closed",
    "No se encuentra el historial de Serato (master.sqlite de Serato DJ 4). Indícalo en dj.serato.db_path.":
        "The Serato history was not found (master.sqlite from Serato DJ 4). Set it in dj.serato.db_path.",
    "No se pudo abrir la biblioteca de Serato: {error}": "Couldn't open the Serato library: {error}",
    "{path}: no se reconoce la tabla de temas (hay: {have})": "{path}: track table not recognised (found: {have})",
    "{path}: la tabla {table} no tiene ruta de archivo": "{path}: table {table} has no file path",
    "leído de Serato": "read from Serato",
    "no se puede leer Serato: ¿está abierto?": "Serato can't be read: is it open?",
    "no se encuentran los nombres de los controles de Serato": "the names of Serato's controls can't be found",
    "faltan controles de Serato: {missing}": "some Serato controls are missing: {missing}",
    "no se puede leer la memoria del programa": "the program's memory can't be read",
    "sin calibrar la posición para la versión {version} (python -m rkbx_practice dj calibrate --software {software_id})":
        "position not calibrated for version {version} (python -m rkbx_practice dj calibrate --software {software_id})",
    "por memoria: {fields}": "from memory: {fields}",
    " (offsets de {from_version}, de prueba)": " ({from_version} offsets, on trial)",
    # --- VirtualDJ
    "OSC con VirtualDJ ({osc_host}:{osc_port}, respuestas en el {reply_port}).":
        "OSC with VirtualDJ ({osc_host}:{osc_port}, replies on {reply_port}).",
    "VirtualDJ no envía datos. En VirtualDJ, Ajustes → Opciones: oscPort = {osc_port} y oscPortBack = {reply_port} "
    "(VirtualDJ pide su licencia Pro para esto: con una LE no contesta)":
        "VirtualDJ isn't sending data. In VirtualDJ, Settings → Options: oscPort = {osc_port} and oscPortBack = "
        "{reply_port} (VirtualDJ requires its Pro licence for this: an LE one doesn't answer)",
    "VirtualDJ ha dejado de responder por OSC (¿se ha cerrado?)": "VirtualDJ has stopped answering over OSC (has it closed?)",
    "No se puede escuchar el puerto {reply_port} para VirtualDJ: {error}":
        "Can't listen on port {reply_port} for VirtualDJ: {error}",
    # --- audio de la sesión
    "no hay ningún dispositivo que contenga «{wanted}» (hay: {names})":
        "there is no device containing “{wanted}” (available: {names})",
    "falta la librería «soundcard» (pip install -e .[audio])": "the “soundcard” library is missing (pip install -e .[audio])",
    "falta la librería «soundfile» (pip install -e .[audio])": "the “soundfile” library is missing (pip install -e .[audio])",
    "no se pudo iniciar el audio de Windows: {error}": "Windows audio couldn't start: {error}",
    "{name} (lo que suena)": "{name} (what is playing)",
    "no se pudo crear {name}: {error}": "couldn't create {name}: {error}",
    "no se pudo abrir el dispositivo de audio: {error}": "couldn't open the audio device: {error}",
    "la grabación de audio se cortó: {error}": "the audio recording was cut off: {error}",
    "la captura no respondió al parar": "the capture didn't respond when stopping",
    "no sonó nada mientras se grababa": "nothing played while recording",
    "no se pudo empezar a grabar audio: {error}": "couldn't start recording audio: {error}",
    # --- nube y actualizaciones
    "Configura la dirección del servidor (cloud.url) o entra con «cloud login --url …»":
        "Set the server address (cloud.url) or log in with “cloud login --url …”",
    "No has iniciado sesión en la nube": "You're not logged in to the cloud",
    "Falta la dirección del servidor (cloud.url en config.json)": "The server address is missing (cloud.url in config.json)",
    "Para subir audio WAV hace falta «soundfile» (pip install -e .[audio])":
        "Uploading WAV audio needs “soundfile” (pip install -e .[audio])",
    "No se pudo conectar con {url}: {error}": "Couldn't connect to {url}: {error}",
    "Error {code} del servidor": "Server error {code}",
    "La subida de {name} se cortó: {error}": "The upload of {name} was cut off: {error}",
    "La subida de {name} falló (error {code})": "The upload of {name} failed (error {code})",
    "La subida de {name} falló (error {code}: {reason})": "The upload of {name} failed (error {code}: {reason})",
    "Subiendo… {done:.0f} de {total:.0f} MB": "Uploading… {done:.0f} of {total:.0f} MB",
    "El audio está en {ext}, con pérdida: la nube solo admite FLAC o WAV (sin pérdida). Cambia audio.format a \"flac\" "
    "para las próximas sesiones.":
        "The audio is {ext}, which is lossy: the cloud only takes FLAC or WAV (lossless). Set audio.format to \"flac\" "
        "for your next sessions.",
    "respuesta no válida del servidor": "invalid response from the server",
    "Ya se está subiendo una sesión; espera a que acabe.":
        "A session is already uploading; wait for it to finish.",
    "Esa sesión se está subiendo a la nube: bórrala cuando acabe.":
        "That session is being uploaded to the cloud: delete it when it's done.",
    "La sesión se sigue subiendo a la nube.":
        "The session is still uploading to the cloud.",
    "La subida a la nube en curso se cortará; la sesión sigue guardada en este PC.":
        "The upload in progress will be cut off; the session stays saved on this PC.",
    "Se está subiendo una sesión a la nube. Si cierras ahora se corta; la sesión sigue guardada en este PC.\n\n¿Cerrar de todas formas?":
        "A session is being uploaded to the cloud. Closing now cuts it off; the session stays saved on this PC.\n\nClose anyway?",
    "Se está subiendo una sesión a la nube. Actualiza cuando acabe.":
        "A session is being uploaded to the cloud. Update when it's done.",
    # --- resumen de una sesión (histórico)
    "Nombre: {name}": "Name: {name}",
    "Sesión: {start} → {end}": "Session: {start} → {end}",
    "Audio: {file} ({length}, {device})": "Audio: {file} ({length}, {device})",
    "Audio: no se grabó ({error})": "Audio: not recorded ({error})",
    "sin datos": "no data",
    "parada automática por silencio": "stopped automatically by silence",
    "aviso: {error}": "warning: {error}",
    "Origen: {source}": "Source: {source}",
    "Temas cargados: {n}": "Tracks loaded: {n}",
    "Transiciones: {n}": "Transitions: {n}",
    "compatible": "compatible",
    "NO compatible": "NOT compatible",
    "con SYNC": "with SYNC",
    "sin preescucha": "not cued in headphones",
    "Fader cuts: {total} en {n} ráfagas": "Fader cuts: {total} in {n} bursts",
    "{ok} de {n} a tiempo": "{ok} of {n} on beat",
    "cortes: {n}": "cuts: {n}",
    "desfase medio {ms:.0f} ms": "average offset {ms:.0f} ms",
    "Bass swaps: {n} ({bar} en compás, {phrase} en frase)": "Bass swaps: {n} ({bar} on the bar, {phrase} on the phrase)",
    "separación {beats:.1f} beats  compás: {bar}  frase: {phrase}": "gap {beats:.1f} beats  bar: {bar}  phrase: {phrase}",
    "{n} vueltas": "{n} rounds",
    "nivel máx. {pct} %": "max level {pct}%",
    "canal {n}": "channel {n}",
    "izquierda": "left",
    "derecha": "right",
    "botón CUE": "CUE button",
    "a mano": "by hand",
    "Saltos: {n}": "Jumps: {n}",
    "Botones: {n}": "Buttons: {n}",
    "encendido": "on",
    "apagado": "off",
    "CUE de cascos": "Headphone CUE",
    # --- biblioteca
    "No se ha encontrado ningún programa de DJ: sin él no hay listas ni nombres de temas. "
    "Abre Rekordbox, Serato DJ, Mixxx o VirtualDJ y vuelve a abrir {app}.":
        "No DJ software was found: without it there are no playlists or track names. "
        "Open Rekordbox, Serato DJ, Mixxx or VirtualDJ, then open {app} again.",
    "No se pudo leer la biblioteca de {software}: sin ella no hay listas ni nombres de temas. "
    "Abre {software} una vez en este PC y vuelve a abrir {app}.":
        "Couldn't read the {software} library: without it there are no playlists or track names. "
        "Open {software} once on this PC, then open {app} again.",
    # --- sin conexión
    "no hay conexión a internet": "there's no internet connection",
    "tarda demasiado en contestar": "it is taking too long to answer",
    "el servidor no contesta": "the server isn't answering",
    # --- compartir
    "1 tema": "1 track",
    "{n} temas": "{n} tracks",
    "Mi nueva mezcla: {name}": "My new mix: {name}",
    "Grabada y revisada con {app} · {site}": "Recorded and reviewed with {app} · {site}",
}
