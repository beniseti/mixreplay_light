"""Idiomas de la ventana (pedido del usuario: multidioma; español e inglés).

Los textos se escriben en español en el código y se pasan por `tr()`; aquí está su traducción.
Si falta una traducción se muestra el texto en español. Con parámetros:
`tr("Deck {deck}: tachado «{title}»", deck=1, title="…")`.

El idioma se elige en el menú Idioma (`ui.language` en config.json) y se aplica al reiniciar la
ventana. Los mensajes que no escribe la ventana (conexión, audio, nube, resumen de una sesión) también
pasan por `tr()`; su traducción está en i18n_messages.py y la de las luces en `rkbx_lights/i18n_en.py`.
"""

from __future__ import annotations

from .i18n_messages import MESSAGES

LANGUAGES = {"es": "Español", "en": "English"}

_lang = "es"

EN: dict[str, str] = {
    "&Buscar actualizaciones…": "&Check for updates…",
    "Tienes la última versión ({v}).": "You have the latest version ({v}).",
    "No se pudo buscar una versión nueva: {error}": "Couldn't check for a new version: {error}",
    "Actualizar a {v}": "Update to {v}",
    "Sesión sin nombre": "Untitled session",
    "y {n} más: están en la página de escuchar": "and {n} more: see the listening page",
    "transiciones": "transitions",
    "compatibles": "compatible",
    "cortes a tiempo": "cuts on time",
    "bass swaps en compás": "bass swaps on the bar",
    "Transiciones": "Transitions",
    "No hubo ninguna transición.": "There were no transitions.",
    "en inicio de frase": "at the start of a phrase",
    "en inicio de compás": "at the start of a bar",
    "fuera de compás": "off the bar",
    "Efectos y loops": "Effects and loops",
    "1 entrega pendiente": "1 assignment pending",
    "{n} entregas pendientes": "{n} assignments pending",
    "{title}: se entrega hoy": "{title}: due today",
    "{title}: fuera de plazo desde el {day}, aún puedes entregar": "{title}: overdue since {day}, you can still hand in",
    "{title}: se entrega el {day}": "{title}: due {day}",
    "Tienes 1 entrega pendiente en tu academia": "You have 1 assignment pending at your academy",
    "Tienes {n} entregas pendientes en tu academia": "You have {n} assignments pending at your academy",
    "Graba tu mezcla, súbela y entrégala en la web.": "Record your mix, upload it and hand it in on the website.",
    "Esta copia no se instaló con el instalador, así que no se actualiza sola. Versión {v}.": "This copy wasn't set up with the installer, so it doesn't update itself. Version {v}.",
    "Estás grabando. Para la grabación y actualiza después.": "You're recording. Stop the recording and update afterwards.",
    "Actualizar {app}": "Update {app}",
    "Hay una versión nueva, la {new}. Tienes la {old}.\n\nSe descargan {mb} MB, la app se cierra, se actualiza y se vuelve a abrir. Tus ajustes y tus grabaciones no cambian. Si Windows te pide permiso, acéptalo.": "There's a new version, {new}. You have {old}.\n\nIt downloads {mb} MB, then the app closes, updates and opens again. Your settings and recordings stay the same. If Windows asks for permission, accept it.",
    "Actualizar": "Update",
    "Reintentar": "Try again",
    "Descargando la versión {v}… Puedes seguir usando el programa de DJ.": "Downloading version {v}… You can keep using your DJ software.",
    "Instalando la versión {v}… Si Windows te pide permiso, acéptalo.": "Installing version {v}… If Windows asks for permission, accept it.",
    "no se dio permiso o el instalador no arrancó": "permission wasn't given or the installer didn't start",
    "el archivo no llegó entero": "the file didn't arrive complete",
    "esta copia no está instalada": "this copy isn't installed",
    "No se pudo actualizar: {error}. La app sigue como estaba.": "Couldn't update: {error}. The app is unchanged.",
    "Necesitas una cuenta gratis para usar {app}.": "You need a free account to use {app}.",
    "Te enviaremos un correo para confirmar la cuenta.": "We'll send you an email to confirm your account.",
    "Luces automáticas para tu programa de DJ.": "Automatic lights for your DJ software.",
    "Antes de empezar": "Before you start",
    "Buscando la controladora en los dispositivos del PC…": "Looking for your controller in the PC's devices…",
    "No se puede comprobar la controladora en este PC: asegúrate de que está conectada por USB y encendida.": "The controller can't be checked on this PC: make sure it's connected by USB and switched on.",
    "Controladora conectada: {name}.": "Controller connected: {name}.",
    "No encuentro ninguna controladora. Conéctala por USB (y enciéndela, si tiene interruptor); esto se actualiza solo.": "I can't find a controller. Connect it by USB (and switch it on, if it has a switch); this updates by itself.",
    "Se calibrarán {n} decks, los que tienes configurados en la app (Ver → Decks).": "{n} decks will be calibrated, the ones set up in the app (View → Decks).",
    "Cuéntanos un poco de ti": "Tell us a bit about yourself",
    "Bienvenida": "Welcome",
    "Cinco preguntas rápidas para preparar la app (y conocerte un poco). Puedes cambiar los decks cuando quieras en Ver → Decks.": "Five quick questions to set up the app (and get to know you a little). You can change the decks any time in View → Decks.",
    "¿Qué música pinchas?": "What music do you play?",
    "Energía": "Energy",
    "Ambiente": "Ambient",
    "Techno, hard techno, música con drops": "Techno, hard techno, music with drops",
    "House, lounge, algo más tranquilo": "House, lounge, something calmer",
    "¿Con qué programa de DJ pinchas?": "Which DJ software do you play with?",
    "Otro": "Other",
    "¿Cuál? (Traktor, Engine DJ, djay…)": "Which one? (Traktor, Engine DJ, djay…)",
    "Buscando programas de DJ en el PC…": "Looking for DJ software on your PC…",
    "No se pudo saber qué programas de DJ tienes: elígelo tú.": "Couldn't tell which DJ software you have: please choose it.",
    "Abierto ahora: {name}": "Open now: {name}",
    "Instalado: {name}": "Installed: {name}",
    "No hemos encontrado ningún programa de DJ en el PC: elígelo tú.": "We didn't find any DJ software on your PC: please choose it.",
    "¿Cuántos decks usas?": "How many decks do you use?",
    "Lo habitual (DDJ-FLX4, DDJ-400…)": "The usual (DDJ-FLX4, DDJ-400…)",
    "Dos decks y uno de apoyo": "Two decks plus a spare",
    "Mesas de 4 canales": "4-channel mixers",
    "¿Qué controladora usas casi siempre?": "Which controller do you use most?",
    "Otra": "Other",
    "Elige o escribe el modelo": "Choose or type the model",
    "Buscando controladoras conectadas al PC…": "Looking for controllers connected to the PC…",
    "¿Qué nivel de DJ tienes?": "What's your DJ level?",
    "Principiante": "Beginner",
    "Profesional": "Professional",
    "Estoy empezando": "I'm starting out",
    "Pincho por afición": "I DJ for fun",
    "Pincho en clubes o eventos": "I play clubs or events",
    "Ahora no": "Not now",
    "Guardar y empezar": "Save and start",
    "Detectada en tu PC: {name}": "Detected on your PC: {name}",
    "No se pudo buscar en los dispositivos del PC: elígela de la lista.": "Couldn't search the PC's devices: choose it from the list.",
    "No hay ninguna controladora conectada ahora: elígela de la lista.": "No controller is connected right now: choose it from the list.",
    "Modo avanzado (elegir qué calibrar y ver los detalles técnicos)": "Advanced mode (choose what to calibrate and see technical details)",
    "Ver detalles técnicos": "Show technical details",
    "Ocultar detalles técnicos": "Hide technical details",
    "Empezar": "Start",
    "Calibrador": "Calibrator",
    "%v de %m datos": "%v of %m items",
    "Enviar la calibración": "Submit calibration",
    "¿Enviar los offsets de Rekordbox {version} para revisarlos? Si están bien, se publicarán para todos los "
    "usuarios.\n\nNota opcional (controladora, qué datos has calibrado, dudas…):":
        "Submit the Rekordbox {version} offsets for review? If they're good, they'll be published for "
        "everyone.\n\nOptional note (controller, which data you calibrated, questions…):",
    "No se pudo enviar: {error}. El archivo sigue guardado en {path}.":
        "Couldn't submit: {error}. The file is still saved at {path}.",
    "¡Gracias! Hemos recibido la calibración de Rekordbox {version}. Te avisaremos cuando esté revisada.":
        "Thank you! We've received the Rekordbox {version} calibration. We'll let you know once it's reviewed.",
    "Plan lleno": "Plan full",
    "Sesión guardada en el PC. Tu plan de la nube está lleno ({used} de {max} sesiones): mejora el plan para guardar más sesiones en la nube.":
        "Session saved on this PC. Your cloud plan is full ({used} of {max} sessions): upgrade your plan to keep more sessions in the cloud.",
    "Mejorar el plan": "Upgrade plan",
    "Subir a la nube": "Upload to the cloud",
    "¿Subir esta sesión a la nube? Usas {used} de {max} sesiones de tu plan.":
        "Upload this session to the cloud? You are using {used} of {max} sessions on your plan.",
    "Cargando la biblioteca de {software}…": "Loading the {software} library…",
    "&Decks": "&Decks",
    "Decks": "Decks",
    "{n} decks": "{n} decks",
    "Guardado: {n} decks. Cierra y vuelve a abrir la app para usarlos.":
        "Saved: {n} decks. Close and reopen the app to use them.",
    "Aquí se dibuja cada paso al calibrar": "Each step is drawn here while calibrating",
    # --- ventana principal y menús ---
    "&Archivo": "&File",
    "&Salir": "E&xit",
    "&Práctica": "&Practice",
    "&Generar sesión": "&Generate session",
    "Iniciar / parar &grabación": "Start / stop &recording",
    "&Histórico…": "&History…",
    "&Escuchar grabaciones (navegador)": "&Listen to recordings (browser)",
    "&Ver": "&View",
    "&Compactar": "&Compact",
    "Siempre &visible": "Always on &top",
    "&Idioma": "&Language",
    "&Tema": "&Theme",
    "Sistema (Windows)": "System (Windows)",
    "Ay&uda": "&Help",
    "&Acerca de…": "&About…",
    # Comprobar mi equipo (setup_check.py)
    "&Comprobar mi equipo…": "&Check my gear…",
    "Comprobar mi equipo": "Check my gear",
    "Comprueba que funciona con tu equipo": "Check that it works with your gear",
    "Son unos dos minutos. Haz lo que dice cada paso en tu programa o en tu controladora: se marca solo cuando la app lo ve.": "It takes about two minutes. Do what each step says in your software or on your controller: it ticks itself when the app sees it.",
    "Calibrar…": "Calibrate…",
    "Versiones compatibles": "Supported versions",
    "Lo que sale con «—» no se lee en tu versión. Las luces necesitan el tema, la posición y el fader; los EQ solo deciden cuando los dos faders están igual.": "Anything shown as “—” can't be read in your version. The lights need the track, the position and the fader; the EQs only decide when both faders are level.",
    "Algo no cuadra": "Something's off",
    "Sí, se mueve igual": "Yes, it moves the same",
    "Abre {program}": "Open {program}",
    "Conecta también tu controladora.": "Connect your controller too.",
    "Tu versión de {program}": "Your version of {program}",
    "{version} aún no está preparado en este PC. Puedes calibrarlo aquí (unos 20 minutos) o usar una de las versiones compatibles.": "{version} isn't set up on this PC yet. You can calibrate it here (about 20 minutes) or use one of the supported versions.",
    "{version}: de prueba": "{version}: on trial",
    "Se usan los datos de la {other}: fíjate bien en los pasos siguientes.": "It uses the data from {other}: look closely at the next steps.",
    "{version}: compatible": "{version}: supported",
    "EQ de graves: no se lee en tu versión": "Low EQ: can't be read in your version",
    "Gira el EQ de graves (LOW)": "Turn the LOW EQ",
    "En los decks 1 y 2, de un extremo al otro.": "On decks 1 and 2, from one end to the other.",
    "Carga un tema en el deck {n} y dale al play": "Load a track on deck {n} and press play",
    "Tienen que salir su BPM y su tiempo, y el tiempo tiene que avanzar.": "Its BPM and time have to appear, and the time has to move forward.",
    "Mueve el fader del deck {n}": "Move the fader on deck {n}",
    "Bájalo del todo y súbelo del todo.": "All the way down, then all the way up.",
    "¿Sigue igual? Mira que esté abierto en este PC.": "Still the same? Check that it's open on this PC.",
    "¿No se mueve en la pantalla? Pulsa «Algo no cuadra» y lo miramos.": "Not moving on screen? Press “Something's off” and we'll look into it.",
    "Último paso: ¿se ha movido todo en la pantalla igual que en tu equipo?": "Last step: did everything on screen move the same as on your gear?",
    "Conectando con {program}…": "Connecting to {program}…",
    "Abre tu programa de DJ": "Open your DJ software",
    "Rekordbox, Serato DJ o Mixxx. Conecta también tu controladora.": "Rekordbox, Serato DJ or Mixxx. Connect your controller too.",
    "{version} aún no está en la lista de compatibles. Usa una de esas versiones, o instala Mixlight (gratis) y calíbrala tú: son unos 20 minutos.": "{version} isn't on the supported list yet. Use one of those versions, or install Mixlight (free) and calibrate it yourself: it takes about 20 minutes.",
    "La versión de tu programa": "Your software's version",
    "Copiado: escribe a {mail}": "Copied: write to {mail}",
    "Tu equipo funciona con Mixlight. Ya puedes cerrar esta ventana.": "Your gear works with Mixlight. You can close this window now.",
    "Cuéntanos qué no se mueve bien:": "Tell us what doesn't move correctly:",
    "Práctica": "Practice",
    "Listo": "Ready",
    "Acerca de": "About",
    "● Buscando {software}…": "● Looking for {software}…",
    "{software}{version} — {mode}": "{software}{version} — {mode}",
    " · offsets de {other}, de prueba": " · trial offsets from {other}",
    "desconectado": "disconnected",
    "modo limitado": "limited mode",
    "modo completo": "full mode",
    "misma clave": "same key",
    "vecina (±1)": "adjacent (±1)",
    "relativa": "relative",
    "subida de semitono (+7)": "semitone up (+7)",
    # --- módulo práctica ---
    "Generar sesión": "Generate session",
    " % BPM": "% BPM",
    "Estricto": "Strict",
    "Moderado": "Moderate",
    "Relajado": "Relaxed",
    "Genera una sesión para empezar": "Generate a session to start",
    "¡Sesión completada!": "Session completed!",
    "Comodín (fuera de orden, compatible)": "Wildcard (out of order, compatible)",
    "Siguiente": "Next",
    "Tema": "Track",
    "BPM": "BPM",
    "Clave": "Key",
    "Camelot": "Camelot",
    "Verde: cargado (clic para destachar) · Amarillo: siguiente · Naranja: comodín · Rojo: te lo saltaste":
        "Green: loaded (click to un-strike) · Yellow: next · Orange: wildcard · Red: you skipped it",
    "Fader de canal": "Channel fader",
    "Nueva sesión": "New session",
    "Cambiar sesión": "Change session",
    "No se ha guardado la sesión: {error}": "The session was not saved: {error}",
    "no se grabó audio": "no audio was recorded",
    "No se pudo empezar a grabar: {error}": "Couldn't start recording: {error}",
    "No se pudo guardar la sesión: {error}\n\nEl audio, si se grabó, está en {path}":
        "Couldn't save the session: {error}\n\nThe audio, if it was recorded, is in {path}",
    "Borrar": "Delete",
    "Saltar": "Skip",
    "Nombre de la sesión": "Session name",
    "¿Cómo quieres llamar a esta sesión?": "What do you want to call this session?",
    "Renombrar": "Rename",
    "Compartir…": "Share…",
    "Resumen en vídeo para redes, publicar en SoundCloud o Mixcloud y compartir en Instagram, Facebook o X": "Highlights video for social media, publish on SoundCloud or Mixcloud and share on Instagram, Facebook or X",
    "<b>Resumen en vídeo</b> de 30 o 60 segundos con lo más intenso de tus temas, para historias y redes. Sale montado solo y lo puedes retocar en el navegador.": "<b>Highlights video</b>: 30 or 60 seconds with the most intense parts of your tracks, for stories and social media. It is put together automatically and you can adjust it in the browser.",
    "Crear resumen": "Create highlights",
    "Compartir sesión": "Share session",
    "Compartir": "Share",
    "<b>1. Publica el audio</b> en SoundCloud o Mixcloud. Se copia la descripción con la tracklist y se abren su página de subida y la carpeta del archivo de audio: arrástralo a la página y pega la descripción.": "<b>1. Publish the audio</b> on SoundCloud or Mixcloud. The description with the tracklist is copied and their upload page and the audio file's folder open: drag the file onto the page and paste the description.",
    "Publicar en {site}": "Publish on {site}",
    "<b>2. Pega aquí el enlace de tu mezcla</b> cuando esté publicada: es el que se comparte en las redes (sin él, se comparte la web de la app).": "<b>2. Paste your mix's link here</b> once it is published: it is the one shared on social media (without it, the app's website is shared).",
    "<b>3. Compártela</b>": "<b>3. Share it</b>",
    "X (Twitter)": "X (Twitter)",
    "Descripción copiada. Arrastra el archivo de audio a la página y pega la descripción (Ctrl+V).": "Description copied. Drag the audio file onto the page and paste the description (Ctrl+V).",
    "Instagram no deja compartir desde fuera de su app: el texto con el enlace está copiado, pégalo en tu publicación o historia.": "Instagram does not allow sharing from outside its app: the text with the link is copied, paste it into your post or story.",
    "Subiendo la sesión a la nube…": "Uploading the session to the cloud…",
    "Sesión subida a la nube": "Session uploaded to the cloud",
    "Abrir en la web": "Open on the web",
    "No se pudo subir a la nube": "Could not upload to the cloud",
    "Salta la canción sugerida (queda en rojo) y sugiere la siguiente": "Skips the suggested track (it turns red) and suggests the next one",
    "Copiar tracklist": "Copy tracklist",
    "Copia la lista de temas con sus tiempos, lista para pegar en Mixcloud o SoundCloud junto con el archivo de audio": "Copies the track list with timestamps, ready to paste into Mixcloud or SoundCloud along with the audio file",
    "Borra de este PC las sesiones elegidas (datos y audio). Ctrl o Mayús + clic para elegir varias": "Deletes the selected sessions from this PC (data and audio). Ctrl or Shift + click to select several",
    "Esta sesión no tiene temas identificados.": "This session has no identified tracks.",
    "Tracklist copiada. El audio está en {path}": "Tracklist copied. The audio is in {path}",
    "¿Borrar {n} sesiones y su audio de este PC? No se puede deshacer.": "Delete {n} sessions and their audio from this PC? This cannot be undone.",
    "Borrar sesión": "Delete session",
    "¿Borrar esta sesión y su audio de este PC? No se puede deshacer.\n\n{name}": "Delete this session and its audio from this PC? This cannot be undone.\n\n{name}",
    "Se perderá el tachado de la sesión actual. ¿Continuar?":
        "The struck tracks of the current session will be lost. Continue?",
    "Sin BPM o tonalidad, falta analizarlos en tu programa de DJ ({n}): {names}.": "No BPM or key, they still need analysing in your DJ software ({n}): {names}.",
    "Destachado: {title}": "Un-struck: {title}",
    "Deck {deck}: tachado «{title}»": "Deck {deck}: struck “{title}”",
    "Deck {deck}: «{title}» no está en la sesión (no se tacha)":
        "Deck {deck}: “{title}” is not in the session (not struck)",
    "Deck {deck}: tema no encontrado en la biblioteca ({path})": "Deck {deck}: track not found in the library ({path})",
    "Transición {a}→{b} ({s:.1f} s)": "Transition {a}→{b} ({s:.1f} s)",
    "Fader cuts en deck {deck}: {n}": "Fader cuts on deck {deck}: {n}",
    "Bass swap {a}→{b}": "Bass swap {a}→{b}",
    "(tema nuevo: buscándolo…)": "(new track: looking it up…)",
    "(sin analizar todavía)": "(not analysed yet)",
    "(no está en la biblioteca)": "(not in the library)",
    "● Iniciar grabación": "● Start recording",
    "■ Parar grabación {t}": "■ Stop recording {t}",
    "■ Parar grabación {t} (sin audio)": "■ Stop recording {t} (no audio)",
    "Grabando sesión…": "Recording session…",
    "Grabando sesión y audio ({device})…": "Recording session and audio ({device})…",
    "Grabando todo lo que suena en el PC, también los avisos: Windows no deja grabar solo {software}":
        "Recording everything the PC plays, alerts included: Windows won't let the app record only {software}",
    # Configurar el audio para grabar (audio_guide.py)
    "No llega el sonido de {software}: esta sesión se quedará sin audio y no se guardará.":
        "No sound from {software}: this session will have no audio and won't be saved.",
    "Configurar el &audio para grabar…": "Set up &audio for recording…",
    "Configurar el audio para grabar": "Set up audio for recording",
    "Cómo configurar el audio para grabar": "How to set up audio for recording",
    "La app graba lo que {program} saca por Windows. Si {program} se queda la controladora para él solo (modo exclusivo o ASIO), la música suena en la mesa pero Windows no deja grabarla.":
        "The app records what {program} plays through Windows. If {program} keeps the controller to itself (exclusive mode or ASIO), the music plays on your decks but Windows won't let the app record it.",
    "Conecta la controladora y abre Rekordbox.": "Connect the controller and open Rekordbox.",
    "Activa <b>PC MASTER OUT</b>: es un botón arriba a la derecha de Rekordbox, y también está en Preferencias → Audio. El máster saldrá además por el PC, que es de donde se graba.":
        "Turn on <b>PC MASTER OUT</b>: it's a button at the top right of Rekordbox, and it's also in Preferences → Audio. The master will also play through the PC, which is where the app records it.",
    "Si Rekordbox pide cambiar el tamaño del búfer, súbelo en Preferencias → Audio.":
        "If Rekordbox asks you to change the buffer size, raise it in Preferences → Audio.",
    "Pon un tema y mira aquí abajo si llega el sonido.": "Play a track and check below that the sound arrives.",
    "Conecta la controladora y abre los ajustes de audio de {program}.":
        "Connect the controller and open the audio settings in {program}.",
    "Elige una salida que no sea <b>ASIO</b> ni de <b>modo exclusivo</b>: con ellas el sonido va directo a la controladora.":
        "Choose an output that isn't <b>ASIO</b> or <b>exclusive mode</b>: with those, the sound goes straight to the controller.",
    "La mesa sigue sonando igual. También sonarán los altavoces del PC: si los bajas o los silencias, vuelve a comprobar aquí que el sonido llega.":
        "Your controller keeps playing as before. The PC speakers will play too: if you turn them down or mute them, check here again that the sound arrives.",
    "Comprobar ahora": "Check now",
    "Llega el sonido: la sesión se está grabando con audio.": "Sound is arriving: the session is being recorded with audio.",
    "Esta grabación no tiene audio. Sigue los pasos, párala y empieza otra.":
        "This recording has no audio. Follow the steps, stop it and start another one.",
    "Escuchando {s:g} segundos… Pon un tema en {program}.": "Listening for {s:g} seconds… Play a track in {program}.",
    "No se pudo comprobar: {error}": "Couldn't check: {error}",
    "Llega el sonido: las sesiones se grabarán con audio.": "Sound is arriving: sessions will be recorded with audio.",
    "No ha llegado nada. ¿Sonaba un tema? Repasa los pasos y vuelve a comprobarlo.":
        "Nothing arrived. Was a track playing? Go over the steps and check again.",
    "Ahora mismo no se puede grabar: {program} saca el sonido solo por la controladora.":
        "It can't be recorded right now: {program} only plays through the controller.",
    "{program} ya saca el sonido por Windows. Pon un tema para confirmarlo.":
        "{program} now plays through Windows. Play a track to confirm it.",
    "Aún no llega sonido. Abre {program} y pon un tema.": "No sound yet. Open {program} and play a track.",
    "Grabando sesión SIN AUDIO: {error}": "Recording session WITHOUT AUDIO: {error}",
    "Sesión guardada en {path}": "Session saved to {path}",
    "Grabación parada sola: {mins:g} min sin sonido (cortada donde dejó de sonar)":
        "Recording stopped by itself: {mins:g} min without sound (cut where the sound stopped)",
    "audio desactivado (audio.enabled)": "audio disabled (audio.enabled)",
    "SIN AUDIO: {error}": "NO AUDIO: {error}",
    "audio: esperando a que suene algo (aún no se graba)": "audio: waiting for sound (not recording yet)",
    "audio: {s:.0f} s sin sonido (se para sola en {left:.0f} s)":
        "audio: {s:.0f} s without sound (stops by itself in {left:.0f} s)",
    "audio {db:.0f} dB": "audio {db:.0f} dB",
    " (silencio)": " (silence)",
    "Temas {tracks} · transiciones {tr} · cuts {cuts} · bass swaps {swaps} · {audio}":
        "Tracks {tracks} · transitions {tr} · cuts {cuts} · bass swaps {swaps} · {audio}",
    # --- histórico ---
    "Histórico de sesiones": "Session history",
    "Escuchar en el navegador": "Listen in the browser",
    "Abre la página de revisión: forma de onda de la sesión con transiciones, fader cuts y bass swaps; clic para escuchar desde ese punto":
        "Opens the review page: session waveform with transitions, fader cuts and bass swaps; click to listen from that point",
    "{path} (ilegible)": "{path} (unreadable)",
    "Todavía no hay sesiones grabadas.\n\nPulsa «Iniciar grabación» para grabar una.":
        "No recorded sessions yet.\n\nPress “Start recording” to record one.",
    "Revisión": "Review",
    "No se pudo abrir la página de revisión: {error}": "Could not open the review page: {error}",
    "No se pudo leer la sesión: {error}": "Could not read the session: {error}",
    # --- módulo luces ---
    # --- editor de efectos ---
    "Cerrar": "Close",
    # --- mis tiras ---
    # Diseñador de escenario
    # Formas y varias placas
    "Recta": "Straight",
    "Arco": "Arc",
    "Círculo": "Circle",
    # --- duración máxima y nube ---
    "Grabación parada sola: duración máxima de {h:g} h": "Recording stopped automatically: maximum length of {h:g} h",
    " · se para en {m} min": " · stops in {m} min",

    "Cuenta en la &nube…": "&Cloud account…",
    "Sube la sesión elegida (audio sin pérdida y marcas) a tu cuenta para revisarla en cualquier navegador o compartirla con un enlace":
        "Uploads the selected session (lossless audio and markers) to your account to review it in any browser or share it with a link",
    "Preparando…": "Preparing…",
    "Ya estaba en la nube.": "It was already in the cloud.",
    "Subida.": "Uploaded.",
    "dj@ejemplo.com": "dj@example.com",
    "Lo que sale con «—» no se lee en tu versión. Sin los EQ no se marcan los bass swaps.":
        "Anything showing “—” isn't read in your version. Without the EQs, bass swaps aren't marked.",
    "Revisar en la web": "Review on the web",
    "No se pudo subir: {error}": "Could not upload: {error}",
    "No se subió a la nube: no has iniciado sesión (Archivo → Cuenta en la nube…)":
        "Not uploaded to the cloud: you are not signed in (File → Cloud account…)",
    "Sesión subida a la nube: {url}": "Session uploaded to the cloud: {url}",
    "No se pudo subir a la nube: {error}": "Could not upload to the cloud: {error}",
    "Ya se está subiendo otra sesión; sube esta desde el Histórico.":
        "Another session is already uploading; upload this one from the History.",
    "Cuenta en la nube": "Cloud account",
    "Correo": "Email",
    "Contraseña": "Password",
    "Subir cada sesión al parar la grabación": "Upload each session when recording stops",
    "Entrar": "Sign in",
    "Salir de la cuenta": "Sign out",
    "Abrir mi cuenta": "Open my account",
    "Plan, sesiones en la nube, enlaces para compartir y pagos": "Plan, cloud sessions, share links and payments",
    "Conectado como {email} · plan {plan} · {used} de {max} sesiones · hasta {h:g} h cada una":
        "Signed in as {email} · {plan} plan · {used} of {max} sessions · up to {h:g} h each",
    "Tienes más sesiones de las que permite tu plan: no puedes subir más.":
        "You have more sessions than your plan allows: you cannot upload more.",
    "Comprobando la cuenta…": "Checking the account…",
    "No se pudo comprobar la cuenta: {error}": "Could not check the account: {error}",
    "Escribe el correo y la contraseña.": "Enter your email and password.",
    "La nube no está configurada en esta copia de la app (cloud.url).": "The cloud is not set up in this copy of the app (cloud.url).",
    "Entrando…": "Signing in…",
    "No se pudo entrar: {error}": "Could not sign in: {error}",
    "Sesión cerrada en este PC.": "Signed out on this PC.",
    "Módulo {name}": "{name} module",
    "Graba tus sesiones de DJ con su análisis y prepara la práctica con tus playlists.":
        "Record your DJ sets with their analysis and plan your practice from your playlists.",
    "Cabina (como la web)": "Booth (like the website)",
    # --- menú Opciones: calibrar Rekordbox (los mensajes del asistente siguen en español) ---
    "&Opciones": "&Options",
    "&Calibrar o probar el programa de DJ…": "&Calibrate or test the DJ software…",
    "No hace falta calibrar {program}: la app lee sus controles por su nombre. Pulsa «Probar» para ver todo lo que lee.":
        "{program} doesn't need calibrating: the app reads its controls by name. Press “Test” to see everything it reads.",
    "Calíbralo solo si ahí falta algo.": "Calibrate it only if something is missing there.",
    "Buscando los controles de {program}: tarda unos segundos.": "Looking for {program}'s controls: this takes a few seconds.",
    "Probar {program}": "Test {program}",
    "(tema fuera de la biblioteca)": "(track not in the library)",
    "Hot cue pulsado": "Hot cue pressed",
    "Escribe parte del título o del artista y elige el tema": "Type part of the title or artist and pick the track",
    '<b>Ayúdanos a que la app funcione con tu versión de {program}.</b> Tardarás unos 20 minutos y no se cambia nada de {program} ni de tu biblioteca.<br><br><b>1.</b> Abre {program} y conecta la controladora.<br><b>2.</b> Pulsa <b>«Empezar»</b> y haz lo que te enseña el dibujo: cargar un tema, mover un fader, girar un knob… Cuando lo hayas hecho, pulsa <b>«Hecho»</b>.<br><b>3.</b> Al terminar, pulsa <b>«Probar»</b>, mueve la controladora y mira que los valores se mueven. Al cerrar la ventana podrás enviárnoslo.': '<b>Help us make the app work with your {program} version.</b> It takes about 20 minutes and nothing in {program} or your library is changed.<br><br><b>1.</b> Open {program} and connect your controller.<br><b>2.</b> Press <b>“Start”</b> and do what the picture shows: load a track, move a fader, turn a knob… Once done, press <b>“Done”</b>.<br><b>3.</b> When it finishes, press <b>“Test”</b>, move the controller and check the values move. When you close the window you can send it to us.',
    'Ayudar a calibrar {program}': 'Help calibrate {program}',
    'Calibrar {program}': 'Calibrate {program}',
    'Comprobar tras reiniciar {program}': 'Check after restarting {program}',
    'En {program} los faders y knobs se mueven <b>en la controladora</b>: no salen en pantalla.': 'In {program} the faders and knobs are moved <b>on the controller</b>: they are not shown on screen.',
    'La calibración solo funciona en Windows, con {program} abierto.': 'Calibration only works on Windows, with {program} open.',
    'No encuentro {program}. Ábrelo (y espera a que cargue) y vuelve a abrir esta ventana.': "I can't find {program}. Open it (and wait for it to load), then reopen this window.",
    'No hace falta calibrar {program}: ya da a la app todo lo que necesita.': "{program} doesn't need calibrating: it already gives the app everything it needs.",
    'No se pudo abrir {program}: {error}': 'Could not open {program}: {error}',
    'No se pudo leer la versión de {program}.': 'Could not read the {program} version.',
    'Programa de DJ que se calibra': 'DJ program being calibrated',
    'Pulsa «Empezar calibración». Ten {program} abierto y la controladora conectada.': 'Press “Start calibration”. Keep {program} open and the controller connected.',
    'Pulsa «Empezar». Ten {program} abierto y la controladora conectada.': 'Press “Start”. Keep {program} open and your controller connected.',
    "La app suele leer {program} sin calibrar: pulsa «Probar» para ver qué recibe. Si falta algo, este asistente lo busca: te "
    "pedirá acciones (cargar un tema, mover un fader…) y leerá la memoria de {program}. Solo lee: nunca cambia nada de {program}.":
        "The app usually reads {program} without calibrating: press “Test” to see what it gets. If something is missing, this "
        "wizard looks for it: it will ask you to do things (load a track, move a fader…) and read {program}'s memory. It only "
        "reads: it never changes anything in {program}.",
    'Una dirección encontrada puede dejar de valer cuando {program} se cierra y se vuelve a abrir. Tras guardar, cierra y abre {program} y pulsa aquí: repetirás unas pocas acciones y solo se conservarán las direcciones que siguen funcionando. Repítelo tras otro reinicio para más seguridad.': 'An address that was found may stop working once {program} is closed and opened again. After saving, close and reopen {program} and press here: you will repeat a few actions and only the addresses that still work will be kept. Repeat it after another restart to be safer.',
    '{program} está cerrado. Ábrelo y espera a que cargue; esto se actualiza solo.': '{program} is closed. Open it and wait for it to load; this updates by itself.',
    '{program} no está abierto (o no se puede leer su memoria). Ábrelo y pulsa «Buscar de nuevo».': '{program} is not open (or its memory cannot be read). Open it and press “Search again”.',
    '{program} {version} detectado.': '{program} {version} detected.',
    '{program} {version} detectado. Esta versión todavía se lee de prueba: con tu ayuda quedará comprobada para todos.': "{program} {version} detected. This version is still read on a trial basis: with your help it will be checked for everyone.",
    '{program} {version} está abierto.': '{program} {version} is open.',
    '✓ Tu versión, {program} {version}, ya funciona con la app: no hace falta calibrarla. ¡Gracias!': '✓ Your version, {program} {version}, already works with the app: no need to calibrate it. Thank you!',
    "Mira qué lee la app de tu programa de DJ y calibra lo que falte en tu versión":
        "See what the app reads from your DJ software and calibrate what's missing in your version",
    "sí": "yes",
    "no": "no",
    "Buscar de nuevo": "Search again",
    "Qué calibrar": "What to calibrate",
    "Crossfader": "Crossfader",
    "Deck {n}": "Deck {n}",
    "Pulsa «Empezar calibración». Ten Rekordbox abierto y la controladora conectada.":
        "Press “Start calibration”. Keep Rekordbox open and the controller connected.",
    "Escribe aquí (p. ej. 128.00 o 1:05.3)": "Type here (e.g. 128.00 or 1:05.3)",
    "Aceptar": "OK",
    "Hecho": "Done",
    "Empezar calibración": "Start calibration",
    "Probar": "Test",
    "Mesa": "Mixer",
    "Tabla": "Table",
    "(vacío)": "(empty)",
    "Lee los decks con lo calibrado: mueve faders, knobs y botones de la controladora y comprueba "
    "que los valores cambian.":
        "Reads the decks with the calibration: move the controller's faders, knobs and buttons and "
        "check that the values change.",
    "Guardar": "Save",
    "Cancelar": "Cancel",
    "Parar": "Stop",
    "Trabajando…": "Working…",
    "Calibración": "Calibration",
    "Comprobación tras reiniciar": "Check after restart",
    "Cancelando…": "Cancelling…",
    "Mueve los faders, los knobs y los botones de la controladora y mira si cambian (✗ = no se puede leer).":
        "Move the controller's faders, knobs and buttons and watch whether they change (✗ = cannot be read).",
    "Prueba terminada.": "Test finished.",
    "Guardado en {path}. La detección en vivo se reconecta para usarlo.":
        "Saved to {path}. Live detection reconnects to use it.",
    "Falta una dependencia para calibrar ({name}). Instálala con: pip install numpy pymem":
        "A dependency needed for calibration is missing ({name}). Install it with: pip install numpy pymem",
    "La calibración está en curso. ¿Cancelarla y cerrar?": "Calibration is in progress. Cancel it and close?",
    "Error en la calibración: {error}": "Calibration error: {error}",
    "Archivo de offsets no válido: {error}": "Invalid offsets file: {error}",
    "Error leyendo: {error}": "Read error: {error}",
    "Ya hay offsets para esta versión: lo que calibres se añadirá o sustituirá.":
        "There are already offsets for this version: whatever you calibrate will be added or replaced.",
    "Esta versión no tiene tabla propia: la app busca los datos por su nombre. Pulsa «Probar» para verlos y calibra solo "
    "lo que falte.": "This version has no table of its own: the app finds the data by name. Press “Test” to see it and "
    "calibrate only what is missing.",
    "Tema cargado": "Loaded track",
    "Posición": "Position",
    "Fader": "Fader",
    "EQ agudos": "EQ high",
    "EQ medios": "EQ mid",
    "EQ graves": "EQ low",
    "TRIM": "TRIM",
    "COLOR": "COLOUR",
    "Master": "Master",
    "Tipo de Color FX": "Colour FX type",
    "Beat FX encendido": "Beat FX on",
    "Beat FX (efecto)": "Beat FX (effect)",
    "Beat FX (beat)": "Beat FX (beat)",
    "Beat FX (nivel)": "Beat FX (level)",
    "encendido": "on",
    "apagado": "off",
    "Beat FX (canal)": "Beat FX (channel)",
    "Estado del deck": "Deck state",
    "Tempo": "Tempo",
    "Cambio de clave (semitonos)": "Key change (semitones)",
    "Cascos (CUE del canal)": "Headphones (channel CUE)",
    "Loop puesto": "Loop active",
    "Punto CUE": "CUE point",
    "Hot cue anterior más cercano": "Nearest hot cue behind",
    "Pad de beat jump pulsado": "Beat jump pad pressed",
    "Pad de Pad FX pulsado": "Pad FX pad pressed",
    "vacío": "empty",
    "sonando": "playing",
    "en pausa": "paused",
    "en el cue": "at the cue",
    "sin calibrar": "not calibrated",
    "clave {n}": "key {n}",
    "CASCOS": "PHONES",
    "Buscando los botones de Rekordbox (SYNC, SLIP, cascos, pads…): tarda unos segundos.": "Looking for Rekordbox's buttons (SYNC, SLIP, headphones, pads…): it takes a few seconds.",
    "Los botones (SYNC, SLIP, cascos, pads…) solo se ven con la controladora conectada.": "The buttons (SYNC, SLIP, headphones, pads…) are only visible with the controller connected.",
    # --- pantalla de inicio (cuenta obligatoria) y rediseño neón ---
    "Sube tus sesiones grabadas para revisarlas desde cualquier navegador y compartirlas con un enlace.":
        "Upload your recorded sessions to review them from any browser and share them with a link.",
    "Tu cuenta": "Your account",
    "Conectado como {email}.": "Signed in as {email}.",
    "Entra en tu cuenta": "Sign in to your account",
    "Necesitas una cuenta gratis para usar {app}. Tus sesiones se graban y se revisan en tu PC; la nube es opcional.":
        "You need a free account to use {app}. Your sessions are recorded and reviewed on your PC; the cloud is optional.",
    "Comprobando tu cuenta…": "Checking your account…",
    "He olvidado la contraseña": "I forgot my password",
    ('Acepto los <a href="{terms}">términos de uso</a> y la <a href="{privacy}">política de privacidad</a>. '
     'Declaro bajo mi responsabilidad que solo subiré grabaciones de mis propias prácticas, que tengo los derechos '
     'o licencias de las pistas y que no obtendré ningún beneficio económico al compartirlas.'):
        ('I accept the <a href="{terms}">terms of use</a> and the <a href="{privacy}">privacy policy</a>. '
         'I declare under my own responsibility that I will only upload recordings of my own practice, that I hold '
         'the rights or licences for the tracks and that I will not make any financial gain from sharing them.'),
    ("Quiero recibir por correo novedades y ofertas de MixReplay y Mixlight. Es opcional y puedo "
     "dejarlo cuando quiera en la web, en «Mi cuenta»."):
        ("I want to receive news and offers from MixReplay and Mixlight by email. It is optional and I can stop "
         "at any time on the website, in “My account”."),
    "Pedimos registrarse para evitar los bots.": "We ask you to sign up to keep bots out.",
    "Crear cuenta gratis": "Create free account",
    "El plan gratis incluye 1 sesión en la nube. Te enviaremos un correo para confirmar la cuenta.":
        "The free plan includes 1 session in the cloud. We will send you an email to confirm your account.",
    "Ya lo he confirmado": "I have confirmed it",
    "Reenviar el correo": "Resend the email",
    "Usar otra cuenta": "Use another account",
    "Creando la cuenta…": "Creating the account…",
    "Comprobando…": "Checking…",
    "Crear cuenta": "Create account",
    "Contraseña (mínimo 8 caracteres)": "Password (at least 8 characters)",
    "Último paso": "Last step",
    ("Te hemos enviado un correo a <b>{email}</b>. Abre el enlace que contiene para activar la cuenta (mira también "
     "en «Spam») y después pulsa «Ya lo he confirmado»."):
        ("We have sent an email to <b>{email}</b>. Open the link in it to activate your account (check your spam "
         "folder too) and then press “I have confirmed it”."),
    "Escribe un correo válido.": "Enter a valid email address.",
    "La contraseña debe tener al menos {n} caracteres.": "The password must be at least {n} characters long.",
    "Hay que aceptar los términos de uso y la política de privacidad.":
        "You must accept the terms of use and the privacy policy.",
    "No se pudo crear la cuenta: {error}": "Could not create the account: {error}",
    "No se pudo reenviar: {error}": "Could not resend: {error}",
    "Hola de nuevo": "Welcome back",
    "Crea tu cuenta": "Create your account",
    "Confirma tu correo": "Confirm your email",
    "Te hemos enviado otro correo a {email}.": "We have sent another email to {email}.",
    "Todavía no está confirmada. Abre el enlace del correo (mira también en «Spam») o pide otro.":
        "It is not confirmed yet. Open the link in the email (check your spam folder too) or ask for another one.",
    "Saldrás de la cuenta en este PC y volverás a la pantalla de inicio.":
        "You will sign out on this PC and go back to the sign-in screen.",
    "La grabación en curso se parará y se guardará.": "The current recording will be stopped and saved.",
    "Salir de la &cuenta…": "Sign &out…",
    "Sin conexión": "Offline",
    "No se pudo comprobar la cuenta ({error}). Puedes seguir usando la app sin conexión {days} días más.":
        "The account could not be checked ({error}). You can keep using the app offline for {days} more days.",
    "Sin conexión: la cuenta no se pudo comprobar; la app funciona igual.":
        "Offline: the account could not be checked; the app works anyway.",
    "Cuenta en la nube: plan, subida automática y salir de la cuenta":
        "Cloud account: plan, automatic upload and sign out",
    "Tus grabaciones": "Your recordings",
    "Sesión de práctica": "Practice session",
    "Lista de la sesión": "Session list",
    "Cuenta": "Account",
    "Opciones": "Options",
    "cargado": "loaded",
    "siguiente": "next",
    "comodín": "wildcard",
    "saltado": "skipped",
    # mensajes de cloud/account.py (se traducen en la pantalla de inicio)
    "Entra con tu cuenta para seguir.": "Sign in with your account to continue.",
    "Tu sesión ha caducado o se cerró desde la web. Vuelve a entrar.":
        "Your session has expired or was closed from the website. Please sign in again.",
    ("Hace más de 30 días que no se comprueba tu cuenta. Conéctate a internet y entra para seguir."):
        "Your account has not been checked for more than 30 days. Connect to the internet and sign in to continue.",
    "Marca la casilla de lo que quieras calibrar. «✓ calibrado» = ya está (si lo marcas, se sustituye); «falta» = todavía no. Cada dato se guarda en cuanto termina. Lo que calibres en un deck se intenta también en los demás decks que falten (con unas pocas acciones).":
        "Tick the box of what you want to calibrate. \u201c✓ calibrated\u201d = already done (ticking it replaces it); "
        "\u201cmissing\u201d = not yet. Each item is saved as soon as it is finished. Whatever you calibrate on one deck "
        "is also tried on the other decks that are missing (with just a few actions).",
    "✓ calibrado": "✓ calibrated",
    "Marcar lo que falta": "Tick what is missing",
    "Marca todo lo que aún no está calibrado (en todos los decks)": "Ticks everything not yet calibrated (on all decks)",
    "Desmarcar todo": "Untick all",
    "Guardado: {what}.": "Saved: {what}.",
    "Marca en la tabla al menos un dato que calibrar.": "Tick at least one item to calibrate in the table.",
    "falta": "missing",
    "Terminado y guardado. Pulsa «Probar» para ver si los valores se mueven.":
        "Finished and saved. Press \u201cTest\u201d to see whether the values move.",
    "Terminado, pero no se encontró nada que guardar.": "Finished, but nothing was found to save.",
    "Cancelado. Lo que ya habías terminado está guardado.": "Cancelled. What you had already finished is saved.",
    "Cancelado. No se había terminado ningún dato.": "Cancelled. No item had been finished yet.",
    "global": "global",
    "Lo terminado antes está guardado.": "What was finished before is saved.",
    "EQ agudos (HI)": "EQ high (HI)",
    "EQ medios (MID)": "EQ mid (MID)",
    "EQ graves (LOW)": "EQ low (LOW)",
    # Calibración: temas fijos y dibujo de cada paso
    "{knob} del deck {n}: {pos}": "{knob} deck {n}: {pos}",
    "Tempo del deck {n}: 0 %": "Deck {n} tempo: 0 %",
    "Deck {n} ← {what}": "Deck {n} ← {what}",
    "Deck {n}: play unos segundos y luego pausa": "Deck {n}: play for a few seconds, then pause",
    "Deck {n}: MASTER": "Deck {n}: MASTER",
    "tempo a 0 %": "tempo at 0 %",
    "mueve el tempo": "move the tempo",
    "no toques el tempo": "don't touch the tempo",
    "play y pausa": "play and pause",
    "escribe el BPM": "type the BPM",
    "escribe el tiempo": "type the time",
    "no toques el otro deck": "don't touch the other deck",
    "con el ratón": "with the mouse",
    "con la controladora": "with the controller",
    "Todos los knobs y faders: posiciones al azar": "All knobs and faders: random positions",
    "Fader del deck {n}: {pos}": "Deck {n} fader: {pos}",
    "Crossfader: {pos}": "Crossfader: {pos}",
    "Beat FX LEVEL/DEPTH: {pos}": "Beat FX LEVEL/DEPTH: {pos}",
    "Tempo del deck {n}: muévelo un poco (p. ej. +3 %)": "Deck {n} tempo: move it a little (e.g. +3 %)",
    "Beat FX: encendido": "Beat FX: on",
    "Beat FX: apagado": "Beat FX: off",
    "Pulsa uno y escribe su nombre": "Press one and type its name",
    "Elige «{name}»": "Choose \u201c{name}\u201d",
    "Escribe el BPM que muestra el deck {n}": "Type the BPM shown on deck {n}",
    "Escribe el tiempo que muestra el deck {n}": "Type the time shown on deck {n}",
    "un tema": "a track",
    "OTRO tema": "ANOTHER track",
    "el PRIMER tema": "the FIRST track",
    "TIEMPO": "TIME",
    "arriba del todo": "all the way up",
    "abajo del todo": "all the way down",
    "a la mitad": "halfway",
    "al máximo": "to maximum",
    "al mínimo": "to minimum",
    "en el centro": "in the centre",
    "a la derecha (B)": "to the right (B)",
    "a la izquierda (A)": "to the left (A)",
    "en la nube": "in the cloud",
    "1 transición": "1 transition",
    "{n} transiciones": "{n} transitions",
    "1 tema se queda fuera: su BPM se aleja más de un {pct} %.": "1 track is left out: its BPM is more than {pct}% away.",
    "{n} temas se quedan fuera: su BPM se aleja más de un {pct} %.": "{n} tracks are left out: their BPM is more than {pct}% away.",
}
EN.update(MESSAGES)


def set_language(lang: str | None) -> None:
    global _lang
    _lang = lang if lang in LANGUAGES else "es"


def language() -> str:
    return _lang


def tr(text: str, **kwargs) -> str:
    out = EN.get(text, text) if _lang == "en" else text
    return out.format(**kwargs) if kwargs else out
