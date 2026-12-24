// Mixlight — qué modelos 3D se dibujan: los detallados en el ordenador, los ligeros en móviles y tabletas
// (decisión del usuario, 24 dic 2026: «en móvil, la versión de ahora, para no saturar»).
//
// Los detallados están en archivos aparte (soup-hd.js, people-hd.js, gear-hd.js, scenery-hd.js), que el móvil
// ni descarga. `?modelos=ligeros` o `?modelos=detalle` en la dirección lo cambian, para probarlo.
const asked = typeof location === "undefined" ? null : new URLSearchParams(location.search).get("modelos");
const small = () => matchMedia("(pointer: coarse)").matches || Math.min(screen.width, screen.height) < 600;
export const HD = asked === "detalle" || (asked !== "ligeros" && !small());
