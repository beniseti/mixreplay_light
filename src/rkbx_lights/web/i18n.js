// Mixlight — textos en español (la clave) e inglés británico.
//
// t("Texto en español", {n: 3}) → traducido si el idioma es «en» ({n} se sustituye).
// En el HTML: data-i18n (texto), data-i18n-title, data-i18n-ph (placeholder), data-i18n-aria.
// Un test comprueba que cada texto marcado en las páginas tiene su traducción.

let LANG = "es";

export const EN = {
  // común
  "Escenario": "Stage",
  "Mis tiras": "My strips",
  "Guardar": "Save",
  "Cancelar": "Cancel",
  "Cerrar": "Close",
  "Guardado": "Saved",
  "Guardado. Las luces no han respondido (¿están encendidas y en la misma Wi-Fi?); se les enviará al activar «Luces».":
    "Saved. The lights didn't respond (are they on and on the same Wi-Fi?); it will be sent when you switch “Lights” on.",
  "Guardado. Como has cambiado pines o el número de tiras, las luces se reinician un momento para usarlos.":
    "Saved. As you changed pins or the number of strips, the lights restart for a moment to use them.",
  "Guardado en tu cuenta": "Saved to your account",
  "No se pudo guardar: {error}": "Couldn't save: {error}",
  "No se pudo cargar el montaje: {error}": "Couldn't load the setup: {error}",
  "Solo diseño: para probar en las luces, abre esta página desde la app en tu PC.":
    "Design only: to try it on the lights, open this page from the app on your PC.",
  "Hay cambios sin guardar": "There are unsaved changes",
  "Tira {n}": "Strip {n}",
  "Placa {n}": "Board {n}",
  "Cabina DJ": "DJ booth",
  "Escenario de ejemplo": "Example stage",
  "Discoteca": "Club",
  "Club grande": "Big club",
  "Rave": "Rave",
  "Habitación": "Bedroom",
  "Planta alta": "Upper floor",
  "Escalera": "Stairs",
  "Pórtico de focos": "Lighting truss",
  "Árbol": "Tree",
  "Pino": "Pine",
  "Planta": "Plant",
  "Torre de altavoces": "Speaker stack",
  "Red de camuflaje": "Camo net",
  "Tótem": "Totem",
  "Esto es una demo: mueve, gira y cambia lo que quieras, no se guarda nada. Con la app en tu PC, este mismo editor guarda tu sala y la manda a las luces.":
    "This is a demo: move, turn and change whatever you like, nothing is saved. With the app on your PC, this same editor saves your room and sends it to the lights.",
  "Empezar de nuevo": "Start again",
  "Ver como DJ": "View as DJ",
  "Ver como espectador": "View from the crowd",
  "Salir de esta vista": "Leave this view",
  "Altavoz": "Speaker",
  // escenario
  "Dónde está cada tira": "Where each strip goes",
  "Tu sala en 3D o vista desde arriba. Arrastra cada tira a su sitio, gírala y dile por qué extremo entra el cable (la flecha). Así la ola y la persecución cruzan la sala de izquierda a derecha.":
    "Your room in 3D or from above. Drag each strip into place, turn it and tell it which end the cable goes in (the arrow). That way the wave and the chase cross the room from left to right.",
  "Vista": "View",
  "3D": "3D",
  "Desde arriba": "From above",
  "Forma": "Shape",
  "Recta": "Straight",
  "Arco": "Arc",
  "Círculo": "Circle",
  "Esquina en L": "L corner",
  "Rectángulo": "Rectangle",
  "Vertical": "Vertical",
  "Texto": "Text",
  "Letras de 11 cm, una pieza impresa por letra.": "11 cm letters, one printed piece per letter.",
  "Se ilumina": "Lights up",
  "Letra a letra": "Letter by letter",
  "Todo el texto a la vez": "The whole text at once",
  "Cambiar la forma de las tiras elegidas": "Change the shape of the selected strips",
  "＋ Cabina DJ": "＋ DJ booth",
  "＋ Altavoz": "＋ Speaker",
  "Añadir la cabina del DJ (solo de referencia)": "Add the DJ booth (just for reference)",
  "Añadir un altavoz (solo de referencia)": "Add a speaker (just for reference)",
  "Quitar la cabina o los altavoces elegidos (Supr)": "Remove the selected booth or speakers (Del)",
  "Alejar": "Zoom out",
  "Acercar": "Zoom in",
  "Ver la sala entera (Ctrl+0)": "See the whole room (Ctrl+0)",
  "Nada elegido": "Nothing selected",
  "Toca una tira, una placa, la cabina o un altavoz.": "Tap a strip, a board, the booth or a speaker.",
  "{n} elegidos": "{n} selected",
  "Girada {deg}°": "Turned {deg}°",
  "Girar a la izquierda": "Turn left",
  "Girar a la derecha": "Turn right",
  "También con Ctrl + rueda del ratón (Mayús = de 5 en 5)": "Also with Ctrl + mouse wheel (Shift = 5 at a time)",
  "Conectada a {board}": "Connected to {board}",
  "Conectada a {board} · pin {pin}": "Connected to {board} · pin {pin}",
  "⇄ Cambiar el sentido": "⇄ Swap direction",
  "El cable de datos entra por el otro extremo (la flecha cambia de lado)": "The data cable goes in at the other end (the arrow swaps sides)",
  "Curvatura": "Curve",
  "Cuánto se curva: 90° = un cuarto de círculo, 180° = medio círculo": "How much it bends: 90° = a quarter circle, 180° = half a circle",
  "Giro de la esquina": "Corner angle",
  "90° = esquina en L": "90° = L corner",
  "Dónde dobla": "Where it bends",
  "En qué punto del largo de la tira está la esquina (desde la entrada del cable)": "How far along the strip the corner is (from the cable end)",
  "Proporción (ancho ÷ alto)": "Proportion (width ÷ height)",
  "⇅ Hacia el otro lado": "⇅ The other way",
  "La curva o la esquina se dobla hacia el lado contrario": "The curve or corner bends the other way",
  "Largo de la tira": "Strip length",
  "Cable entre partes": "Cable between parts",
  "Lo que mide el cable que une cada parte con la siguiente (0 = pegadas).": "Length of the cable joining each part to the next (0 = no gap).",
  "Si las partes van separadas, el largo del cable que une cada parte con la siguiente. 0 = las partes van pegadas (es una tira seguida).":
    "If the parts are apart, the length of the cable joining each part to the next. 0 = the parts touch (it's one continuous strip).",
  "Altura desde el suelo": "Height above the floor",
  "Para tiras en la pared o el techo. Una tira vertical sube desde aquí.": "For strips on a wall or the ceiling. A vertical strip goes up from here.",
  "Tamaño (ancho × fondo)": "Size (width × depth)",
  "🗑 Quitar": "🗑 Remove",
  "Tamaño de la sala": "Room size",
  "Ancho (izquierda → derecha)": "Width (left → right)",
  "Fondo": "Depth",
  "La sala crece sola si algo se sale.": "The room grows by itself if something sticks out.",
  "Alinear": "Align",
  "Alinear arriba": "Align top",
  "Alinear abajo": "Align bottom",
  "Centrar en horizontal (misma altura)": "Centre horizontally (same height)",
  "Alinear a la izquierda": "Align left",
  "Alinear a la derecha": "Align right",
  "Centrar en vertical (misma columna)": "Centre vertically (same column)",
  "Con varias elegidas (Ctrl+clic), entre ellas; con una sola, contra la pared.": "With several selected (Ctrl+click), to each other; with just one, against the wall.",
  "Elegir todo": "Select all",
  "Rueda = zoom · arrastrar el fondo = mover la vista (en 3D, girarla) · Ctrl+rueda = girar lo elegido · Mayús al arrastrar = encajar cada 10 cm · Ctrl+clic = elegir varias.":
    "Wheel = zoom · drag the background = move the view (in 3D, orbit) · Ctrl+wheel = turn the selection · Shift while dragging = snap every 10 cm · Ctrl+click = select several.",
  "🌊 Probar la ola": "🌊 Try the wave",
  "➜ Probar la persecución": "➜ Try the chase",
  "Una ola recorre la sala de izquierda a derecha": "A wave crosses the room from left to right",
  "Ver las partes": "Show the parts",
  "{w} m × {d} m": "{w} m × {d} m",
  "Placa": "Board",
  "Se cambia en «Mis tiras»": "Change it in “My strips”",
  // mis tiras
  "Tus tiras de luz": "Your light strips",
  "Añade tus tiras (hasta 8 por placa) y dile cuántas luces tiene cada una y en cuántas partes la quieres dividir. Cada parte de color puede tener su propio efecto. Toca una parte para verla encenderse.":
    "Add your strips (up to 8 per board) and tell it how many lights each one has and how many parts you want to split it into. Each coloured part can have its own effect. Tap a part to see it light up.",
  "Placas:": "Boards:",
  "＋ Añadir placa": "＋ Add board",
  "Otra placa ESP32 con sus propias tiras (hasta {n})": "Another ESP32 board with its own strips (up to {n})",
  "🔍 Buscar placas": "🔍 Find boards",
  "Encuentra las placas encendidas en la red y las enlaza con las de la app": "Finds the boards switched on in the network and links them to the ones in the app",
  "Clic para cambiar el nombre o la dirección.": "Click to change the name or the address.",
  "Puntos de luz": "Light points",
  "Cuántas luces se pueden encender por separado. En tiras de 12 V (WS2811), cuenta cada grupo de 3 LEDs como 1.":
    "How many lights can be switched on separately. On 12 V strips (WS2811), count each group of 3 LEDs as 1.",
  "Partes": "Parts",
  "En cuántos trozos iguales se divide la tira. Cada trozo puede tener su propio efecto.":
    "How many equal pieces the strip is split into. Each piece can have its own effect.",
  "¿Cuántos tiene mi tira?": "How many does my strip have?",
  "Quitar esta tira": "Remove this strip",
  "Va en la placa": "On board",
  "Cable de datos en el pin": "Data cable on pin",
  "(otra tira)": "(another strip)",
  "Pin del ESP32 al que va el cable de datos de esta tira. Se elige una vez al montarla; si lo cambias, las luces se reinician un momento.":
    "ESP32 pin the strip's data cable goes to. You choose it once when fitting it; if you change it, the lights restart for a moment.",
  "Clic en una parte para encenderla en las luces": "Click a part to light it up on the lights",
  "＋ Añadir tira": "＋ Add strip",
  "Máximo {n} tiras por placa": "Maximum {n} strips per board",
  "{n} tira · {parts} partes con efecto propio": "{n} strip · {parts} parts with their own effect",
  "{n} tiras · {parts} partes con efecto propio": "{n} strips · {parts} parts with their own effect",
  "{n} placas": "{n} boards",
  "⚠ Pulsa «Guardar» para que las luces usen las tiras o pines nuevos (se reinician un momento). Hasta entonces, probar no las enciende.":
    "⚠ Press “Save” so the lights use the new strips or pins (they restart for a moment). Until then, trying doesn't light them.",
  "✨ Probar en las luces": "✨ Try on the lights",
  "Cada parte se enciende de su color en las luces de verdad": "Each part lights up in its colour on the real lights",
  "Nombre": "Name",
  "Identificador": "ID",
  "(sin enlazar: usa «Buscar placas»)": "(not linked: use “Find boards”)",
  "Identificador del chip de la placa (sale en el monitor serie al arrancar y en «Buscar placas»). Con él se encuentra en la red aunque cambie de IP.":
    "The board's chip ID (shown in the serial monitor at start-up and in “Find boards”). With it, it's found in the network even if its IP changes.",
  "Dirección (opcional)": "Address (optional)",
  "Opcional: nombre en la red o IP, por si no responde a la búsqueda. Varias, separadas por comas.":
    "Optional: network name or IP, in case it doesn't answer the search. Several, separated by commas.",
  "Todas las placas llevan el mismo programa: cada una se presenta con el identificador de su chip y la app la encuentra sola. Con varias placas, todas tienen que estar en la Wi-Fi de casa.":
    "All boards run the same program: each one introduces itself with its chip ID and the app finds it on its own. With several boards, they all need to be on the home Wi-Fi.",
  "Quitar placa": "Remove board",
  "Vale": "OK",
  "Buscar placas": "Find boards",
  "Placas de luces encendidas en tu red. Elige a qué placa de la app va cada una; «💡 Parpadear» la hace destellar para saber cuál es.":
    "Light boards switched on in your network. Choose which board in the app each one is; “💡 Blink” makes it flash so you know which it is.",
  "Buscando…": "Searching…",
  "No ha respondido ninguna placa. ¿Están encendidas y en la misma Wi-Fi que el PC? Las placas con un programa anterior no responden: vuelve a subirlo.":
    "No board answered. Are they on and on the same Wi-Fi as the PC? Boards with an older program don't answer: upload it again.",
  "{n} tiras": "{n} strips",
  "maestra (crea la Wi-Fi)": "master (creates the Wi-Fi)",
  "unida a la maestra": "joined to the master",
  "No usar": "Don't use",
  "Placa nueva": "New board",
  "💡 Parpadear": "💡 Blink",
  "Esta placa destella en blanco unos segundos": "This board flashes white for a few seconds",
  "🔍 Buscar otra vez": "🔍 Search again",
  "Usar": "Use",
  // ayuda: cuántos LEDs
  "¿Cuántos puntos de luz tiene tu tira?": "How many light points does your strip have?",
  "1 · Por el largo": "1 · From the length",
  "Mira en la tira o en el anuncio cuántos LEDs tiene por metro (30, 60, 96 o 144) y mide lo que mide tu trozo.":
    "Look on the strip or in the listing how many LEDs it has per metre (30, 60, 96 or 144) and measure your piece.",
  "Largo": "Length",
  "LEDs por metro": "LEDs per metre",
  "Tipo de tira": "Strip type",
  "12 V (WS2811): cada 3 LEDs son 1 punto de luz": "12 V (WS2811): every 3 LEDs are 1 light point",
  "5 V (WS2812B): cada LED es 1 punto de luz": "5 V (WS2812B): every LED is 1 light point",
  "≈ {n} puntos de luz": "≈ {n} light points",
  "Usar {n}": "Use {n}",
  "2 · Probando en las luces": "2 · By trying on the lights",
  "Se enciende solo el último punto según el número que pongas. Si se enciende justo el final de la tira, el número es el bueno. Si se enciende una luz antes del final, súbelo; si no se enciende ninguna, bájalo.":
    "Only the last point for the number you enter lights up. If exactly the end of the strip lights up, the number is right. If a light before the end lights up, raise it; if none lights up, lower it.",
  "Encender el último punto": "Light the last point",
  "Esta tira es nueva o has cambiado pines: guarda primero para poder probarla.": "This strip is new or you changed pins: save first to be able to try it.",
  "Solo en el PC, con la app abierta.": "Only on the PC, with the app open.",
  "No se pudo enviar a las luces: {error}": "Couldn't send to the lights: {error}",
};

export function setLang(lang) { LANG = lang === "en" ? "en" : "es"; }
export function lang() { return LANG; }

export function t(key, params = {}) {
  let s = LANG === "en" && EN[key] !== undefined ? EN[key] : key;
  Object.entries(params).forEach(([k, v]) => { s = s.split(`{${k}}`).join(String(v)); });
  return s;
}

export function applyI18n(root = document) {
  root.querySelectorAll("[data-i18n]").forEach(el => {
    if (!el.dataset.i18nKey) el.dataset.i18nKey = el.dataset.i18n || el.textContent.trim();
    el.textContent = t(el.dataset.i18nKey);
  });
  [["data-i18n-title", "title"], ["data-i18n-ph", "placeholder"], ["data-i18n-aria", "aria-label"]].forEach(([attr, prop]) => {
    root.querySelectorAll(`[${attr}]`).forEach(el => el.setAttribute(prop, t(el.getAttribute(attr))));
  });
}
