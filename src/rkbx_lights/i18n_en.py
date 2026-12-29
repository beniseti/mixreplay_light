"""Traducciones al inglés de los textos del complemento de luces (se añaden a las de la app)."""

EN: dict[str, str] = {
    "&Luces": "&Lights",
    "&Activar luces": "&Enable lights",
    "&Mis tiras… (navegador)": "&My strips… (browser)",
    "&Simulador (navegador)": "&Simulator (browser)",
    "&Latencia…": "&Latency…",
    "Luces": "Lights",
    "Luces apagadas": "Lights off",
    "Luces encendidas": "Lights on",
    "Encender luces": "Turn lights on",
    "Apagar luces": "Turn lights off",
    "Las luces siguen la música que suena en tu programa de DJ.": "The lights follow the music playing in your DJ software.",
    "Ahora": "Now",
    "Último efecto": "Last effect",
    "Efectos por tema": "Per-track effects",
    "Mira y cambia qué efecto sale en cada parte de una canción.":
        "See and change which effect plays in each part of a song.",
    "Mis tiras": "My strips",
    "Cuántas tiras tienes, sus luces y en cuántas partes se dividen.":
        "How many strips you have, their lights and how many parts they are split into.",
    "Simulador": "Simulator",
    "Ver las luces en el navegador, sin tener las tiras.": "See the lights in the browser, without having the strips.",
    "Latencia": "Latency",
    "Ajustar el retraso para que las luces vayan con el bombo.":
        "Adjust the delay so the lights hit with the kick.",
    "Deck {deck}": "Deck {deck}",
    "Ver luces aquí": "Show lights here",
    "Intensidad máxima": "Maximum brightness",
    "Baja la intensidad en sitios oscuros: mucha luz deslumbra y apaga el ambiente.":
        "Lower the brightness in dark places: too much light dazzles and kills the vibe.",
    "Poner al {pct} %": "Set to {pct} %",
    'Estroboscopio': 'Strobe',
    'Color fijo': 'Solid colour',
    'Apagón': 'Blackout',
    'Respiración': 'Breathing',
    'Persecución': 'Chase',
    'Ola': 'Wave',
    'Arcoíris': 'Rainbow',
    'Subida suave': 'Gentle build-up',
    'a mano': 'by hand',
    'tiempo': 'beat',
    "Destellos (flash, strobe y golpe del drop)": "Flashes (flash, strobe and drop hit)",
    "Los destellos nunca quedan por debajo de la intensidad máxima.":
        "Flashes never go below the maximum brightness.",
    "Con el fondo suave, los destellos a tope destacan más. Nunca quedan por debajo de la intensidad máxima.":
        "With a soft background, full-power flashes stand out more. They never go below the maximum brightness.",
    "Las luces en un lateral de esta ventana, sin abrir el navegador.":
        "The lights in a side panel of this window, without opening the browser.",
    "&Ver luces en la ventana (lateral)": "&Show lights in the window (side panel)",
    "Luces en directo": "Live lights",
    "Esta instalación de PySide6 no incluye el navegador integrado (QtWebEngine). Se abre el simulador en el navegador.":
        "This PySide6 installation does not include the built-in browser (QtWebEngine). The simulator opens in the browser.",
    "Simulador en {url}{extra} · luces activadas": "Simulator at {url}{extra} · lights enabled",
    " (ya estaba abierto aparte: se usa ese; si sus botones no llegan a las luces, ciérralo y vuelve a pulsar «Simulador»)":
        " (already open separately: using it; if its buttons don't reach the lights, close it and press "
        "“Simulator” again)",
    "No se pudo abrir el simulador: {error}": "Could not open the simulator: {error}",
    "Luces: {label} → {fx}": "Lights: {label} → {fx}",
    "{n} errores de envío": "{n} send errors",
    "Deck {deck}: sin luces: {why}": "Deck {deck}: no lights: {why}",
    "Guardar": "Save",
    "Probar": "Test",
    "Calibrar latencia de las luces": "Calibrate light latency",
    "1. Pon un tema con bombo claro a sonar (fader arriba) y marca «Metrónomo».\n"
    "2. Las luces darán un destello en cada beat. Mira las luces de verdad, no el simulador, mientras escuchas.\n"
    "3. Si el destello llega DESPUÉS del bombo, sube la latencia; si llega ANTES, bájala.\n"
    "4. Guarda cuando coincidan.":
        "1. Play a track with a clear kick (fader up) and tick “Metronome”.\n"
        "2. The lights will flash on every beat. Watch the real lights, not the simulator, while you listen.\n"
        "3. If the flash comes AFTER the kick, raise the latency; if it comes BEFORE, lower it.\n"
        "4. Save when they match.",
    "Metrónomo (destello en cada beat; silencia los efectos del tema)":
        "Metronome (flash on every beat; mutes the track effects)",
    "Adelanto:": "Advance:",
    "Cancelar": "Cancel",
    "&Configurador… (navegador)": "&Configurator… (browser)",
    "Configurador": "Configurator",
    "Dónde está cada tira en la sala, en 3D o desde arriba.": "Where each strip is in the room, in 3D or from above.",
    "unida a la maestra": "joined to the master",
    "No se pudo abrir la página: {error}": "Couldn't open the page: {error}",
    "Abierto en el navegador: {url}": "Opened in the browser: {url}",
    "Las luces siguen la sesión de ejemplo (otra vez para pararla).": "The lights are following the example session (again to stop it).",
    "Una sesión grabada con sus luces, en tu escenario 3D.": "A recorded session with its lights, on your 3D stage.",
    "Sesión de ejemplo parada.": "Example session stopped.",
    "Vista previa": "Preview",
    "&Efectos por tema… (navegador)": "&Effects per track… (browser)",
    "&Vista previa de una sesión… (navegador)": "Session &preview… (browser)",
    "Ver la sesión de &ejemplo en las luces": "Play the &example session on the lights",
    "Estilo de las luces": "Lighting style",
    "Energía": "Energy",
    "Ambiente": "Ambient",
    "Energía: strobe, apagones y golpes en los drops (techno). Ambiente: más tranquilo, sin saltos; los drops cambian de color suavemente.": "Energy: strobe, blackouts and hits on the drops (techno). Ambient: calmer, no jumps; drops change colour smoothly.",
    "Los temas se rehacen con el estilo nuevo al volver a sonar; lo que hayas puesto a mano se conserva.": "Tracks are remade in the new style when they play again; anything you added by hand is kept.",
    # --- mensajes del motor, los requisitos y el envío
    "Guardado: {ms} ms.":
        "Saved: {ms} ms.",
    "Esperando al programa de DJ…":
        "Waiting for the DJ software…",
    " Las placas con micrófono siguen la música que oyen.":
        " Controllers with a microphone follow the music they hear.",
    "Error en el motor de luces: {error}":
        "Error in the lights engine: {error}",
    "sin servidor (cloud.url)":
        "no server (cloud.url)",
    "el servidor no tiene sesión de demostración":
        "the server has no demo session",
    "La sesión de ejemplo no lleva el análisis de los temas para las luces (hay que grabarla con Mixlight instalado).":
        "The example session doesn't carry the track analysis for the lights (it has to be recorded with Mixlight installed).",
    "No se pudo bajar la sesión de ejemplo: {error}":
        "Couldn't download the example session: {error}",
    "Luces sin datos todavía.":
        "No data for the lights yet.",
    "Efecto básico":
        "Basic effect",
    "Reposo":
        "Idle",
    "próximo: {label} → {fx} en {s:.1f} s":
        "next: {label} → {fx} in {s:.1f} s",
    "no quedan eventos en el tema":
        "no events left in this track",
    "Deck {lead} sonando · {n} eventos · {next}":
        "Deck {lead} playing · {n} events · {next}",
    "Deck {lead} sincronizado · {next}":
        "Deck {lead} in sync · {next}",
    "Deck {lead} parado · {next}":
        "Deck {lead} stopped · {next}",
    "Luces apagadas.":
        "Lights are off.",
    "Manda el deck {lead}, pero no tiene tema cargado: efecto de reposo.":
        "Deck {lead} leads but has no track loaded: idle effect.",
    "Manda el deck {lead}, pero no se lee su posición: efecto básico.":
        "Deck {lead} leads but its position can't be read: basic effect.",
    "Calibración: destello en cada beat · latencia {ms} ms":
        "Calibration: a flash on every beat · latency {ms} ms",
    "No se leen los faders de tu programa de DJ.":
        "The faders of your DJ software can't be read.",
    "No suena ningún deck: luces de reposo.":
        "No deck is playing: idle lights.",
    "Deck {lead}: sin eventos · efecto básico":
        "Deck {lead}: no events · basic effect",
    "Deck {lead}: no se reconoce el tema (¿está en la biblioteca?) · efecto básico":
        "Deck {lead}: track not recognised (is it in the library?) · basic effect",
    "Deck {lead}: preparando el archivo de luces (o no hay análisis) · efecto básico":
        "Deck {lead}: preparing the lights file (or there is no analysis) · basic effect",
    "Deck {lead}: leyendo la rejilla de beats · efecto básico":
        "Deck {lead}: reading the beat grid · basic effect",
    "Deck {lead}: el tema no tiene eventos con efecto · efecto básico":
        "Deck {lead}: the track has no events with an effect · basic effect",
    "no se pudo analizar el audio ({error})":
        "the audio couldn't be analysed ({error})",
    "no se pudo leer el análisis de Rekordbox ({path})":
        "the Rekordbox analysis couldn't be read ({path})",
    "el tema no tiene ruta de análisis en la biblioteca de Rekordbox":
        "the track has no analysis path in the Rekordbox library",
    "el tema no tiene análisis ni se pudo analizar su audio":
        "the track has no analysis and its audio couldn't be analysed",
    "el programa de DJ":
        "the DJ software",
    "Mixlight necesita la posición y el fader de los decks (faltan: {missing}). Calibra esos datos (Opciones → Calibrar o probar el programa de DJ…); mientras, acceso limitado con la sesión de ejemplo.":
        "Mixlight needs the position and the fader of the decks (missing: {missing}). Calibrate them (Options → Calibrate or test the DJ software…); meanwhile, limited access with the example session.",
    "Con {software} Mixlight no recibe estos datos exactos de los decks: {lacking}. Calíbralos (Opciones → Calibrar o probar el programa de DJ…); mientras, acceso limitado con la sesión de ejemplo.":
        "With {software}, Mixlight doesn't get these exact deck values: {lacking}. Calibrate them (Options → Calibrate or test the DJ software…); meanwhile, limited access with the example session.",
    "Esta versión de Rekordbox ({version}) todavía no se puede leer. Calíbrala para usar Mixlight en directo (Opciones → Calibrar o probar el programa de DJ…). Mientras, puedes ver la sesión de ejemplo.":
        "This version of Rekordbox ({version}) can't be read yet. Calibrate it to use Mixlight live (Options → Calibrate or test the DJ software…). Meanwhile, you can watch the example session.",
    "no se encuentra el controlador: se envía a toda la red":
        "controller not found: sending to the whole network",
    "{host} (buscando…)":
        "{host} (searching…)",
    "posición":
        "position",
    "fader":
        "fader",
    "Controlador": "Controller",
    "{n} mensajes enviados": "{n} messages sent",
    "Controlador conectado: {ip}": "Controller connected: {ip}",
    "{n} controladores conectados": "{n} controllers connected",
    "{n} de {total} controladores conectados; se busca el resto": "{n} of {total} controllers connected; looking for the rest",
    "Se envía a la dirección configurada": "Sending to the address you set",
    "Buscando el controlador en la red…": "Looking for the controller on the network…",
    "y al simulador": "and to the simulator",
    "Subida": "Build-up",
    "Apagón": "Blackout",
    "Pre-drop": "Pre-drop",
    "Drop suave": "Soft drop",
    "Drop medio": "Medium drop",
    "Drop fuerte": "Hard drop",
    "Pico suave": "Soft peak",
    "Pico medio": "Medium peak",
    "Pico fuerte": "Hard peak",
    "Minidrop": "Mini-drop",
    "Breakdown": "Breakdown",
    "Golpe": "Hit",
    "Golpes": "Hits",
    "Intro": "Intro",
    "Groove": "Groove",
    "Outro": "Outro",
    "Volumen bajo": "Low volume",
}
