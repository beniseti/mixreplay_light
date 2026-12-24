// Mixlight — personas de los escenarios de ejemplo (solo dibujo, como scenery.js; de frente hacia +Z).
//
// Objeto `person` de `layout.objects`: x, y, angle, z y height_m como los demás, y además
//   outfit   ropa: "casual" (de calle, por defecto) y "rave";
//            Navidad: "jumper" (jersey y gorro de Papá Noel), "elf", "reindeer", "gift", "tree",
//            "santa" (Papá Noel) y los Reyes Magos: "melchor", "gaspar", "baltasar";
//            Halloween: "witch", "vampire", "mummy", "pumpkin", "zombie", "devil", "reaper", "sheet", "jack"
//   pose     postura: una de POSES ("up" = brazos arriba, "dj" = pinchando…)
//   look     número que decide pelo, piel y colores: con el mismo, siempre sale la misma persona
// Se dibuja de pie en su sitio y baila al ritmo (tick(ms, beat)): las piernas casi quietas, el resto se
// balancea desde la cadera.

import * as THREE from "three";
import { HD } from "./detail.js";
import { rng, Soup } from "./soup.js";
import { star } from "./seasonal.js";

const TAU = Math.PI * 2, HIP = 0.92, TALL = 1.75;       // las medidas de abajo son de alguien de 1,75 m
const mul = (rgb, k) => rgb.map((c) => c * k);
const pick = (rand, list) => list[Math.floor(rand() * list.length)];
const BLACK = [0.02, 0.02, 0.025], WHITE = [0.5, 0.5, 0.53], RED = [0.5, 0.025, 0.03], GREEN = [0.03, 0.2, 0.05], GOLD = [0.62, 0.38, 0.07], INK = [0.006, 0.006, 0.008];
const SKIN = [[0.46, 0.25, 0.17], [0.4, 0.21, 0.135], [0.3, 0.15, 0.09], [0.15, 0.075, 0.045], [0.08, 0.04, 0.026]];
const HAIR = [[0.02, 0.014, 0.01], [0.055, 0.028, 0.014], [0.11, 0.05, 0.02], [0.36, 0.22, 0.08], [0.25, 0.06, 0.02], [0.02, 0.014, 0.01]];
const TOPS = [[0.03, 0.03, 0.035], [0.42, 0.42, 0.44], [0.32, 0.03, 0.04], [0.03, 0.09, 0.26], [0.04, 0.2, 0.16], [0.42, 0.2, 0.02], [0.2, 0.05, 0.28], [0.08, 0.085, 0.1], [0.38, 0.1, 0.2]];
const PANTS = [[0.03, 0.05, 0.11], [0.015, 0.016, 0.02], [0.06, 0.09, 0.17], [0.13, 0.1, 0.06], [0.07, 0.07, 0.08]];
const NEON = [[0.5, 0.03, 0.3], [0.2, 0.5, 0.03], [0.02, 0.4, 0.45], [0.55, 0.2, 0.01], [0.3, 0.05, 0.5]];

// Brazos: [codo, mano] de cada lado (en el izquierdo, con la x cambiada de signo).
const UP = [[0.31, 1.55, 0.05], [0.2, 1.85, 0.09]], BENT = [[0.3, 1.17, 0], [0.17, 1.29, 0.26]], DOWN = [[0.26, 1.15, -0.03], [0.27, 0.89, 0.07]];
const CUP = [[0.27, 1.16, 0.03], [0.2, 1.26, 0.28]], PHONE = [[0.26, 1.33, 0.2], [0.1, 1.67, 0.36]], DECK = [[0.27, 1.16, 0.08], [0.22, 1.07, 0.4]];
const EAR = [[0.38, 1.4, 0.05], [0.15, 1.6, 0.03]], AHEAD = [[0.22, 1.37, 0.28], [0.17, 1.42, 0.54]], HIPS = [[0.35, 1.17, -0.03], [0.17, 1.0, 0.08]], GIVE = [[0.29, 1.14, 0.06], [0.1, 1.13, 0.33]];
export const POSES = { groove: [BENT, BENT], up: [UP, UP], one: [UP, BENT], jump: [UP, UP], drink: [CUP, DOWN], phone: [PHONE, DOWN], stand: [HIPS, DOWN], ahead: [AHEAD, AHEAD], dj: [DECK, EAR], offer: [GIVE, GIVE] };
const MOVE = { groove: 1, up: 1, one: 1, jump: 0.8, drink: 0.45, phone: 0.3, stand: 0.3, ahead: 0.7, dj: 0.5, offer: 0.5 };
const KINGS = {                                        // túnica, capa, barba y piel de cada Rey Mago
  melchor: [[0.36, 0.02, 0.05], [0.2, 0.03, 0.26], [0.5, 0.5, 0.52], SKIN[0]], gaspar: [[0.03, 0.2, 0.09], [0.4, 0.13, 0.015], [0.2, 0.065, 0.02], SKIN[1]], baltasar: [[0.04, 0.09, 0.38], [0.34, 0.2, 0.03], [0.018, 0.014, 0.012], SKIN[4]] };

// Tubo de p a q que se estrecha; `rgb` puede ser una función (normal, altura, fila) para rayas y vendas.
function tube(s, p, q, r1, r2, rgb, rows = 1, sides = 7) {
  if (typeof rgb === "function") {
    const at = (t) => p.map((c, k) => c + (q[k] - c) * t);
    for (let i = 0; i < rows; i++) { const a = at(i / rows), b = at((i + 1) / rows); tube(s, a, b, r1 + (r2 - r1) * i / rows, r1 + (r2 - r1) * (i + 1) / rows, rgb({ y: 0 }, (a[1] + b[1]) / 2, i), 1, sides); }
    return;
  }
  const a = new THREE.Vector3(...p), b = new THREE.Vector3(...q), g = new THREE.CylinderGeometry(r2, r1, a.distanceTo(b), sides, rows);
  g.applyQuaternion(new THREE.Quaternion().setFromUnitVectors(new THREE.Vector3(0, 1, 0), b.clone().sub(a).normalize()));
  g.translate((a.x + b.x) / 2, (a.y + b.y) / 2, (a.z + b.z) / 2);
  s.add(g, shade(rgb));
}
const shade = (rgb) => (n, y) => mul(typeof rgb === "function" ? rgb(n, y) : rgb, 0.78 + 0.3 * n.y);
// Torneado aplastado de delante a atrás: cuerpos, faldas y túnicas.
function wrap(s, profile, flat, rgb, sides = 14, from = 0, arc = TAU) {
  s.add(new THREE.LatheGeometry(profile.map(([r, y]) => new THREE.Vector2(r, y)), sides, from, arc).scale(1, 1, flat), shade(rgb));
}
// Casquete sobre la cabeza (pelo, gorros, capuchas); `tilt` lo echa hacia atrás.
function dome(s, rx, ry, rz, y, z, tilt, to, rgb) {
  const k = HD ? 1.07 : 1;                              // la cabeza detallada es algo más llena
  s.add(new THREE.SphereGeometry(1, HD ? 24 : 14, HD ? 10 : 7, 0, TAU, 0, Math.PI * to).scale(rx * k, ry * k, rz * k).rotateX(-tilt).translate(0, y, z), shade(rgb));
}
const stripes = (a, b) => (_n, _y, i = 0) => (i % 2 ? a : b);

function head(s, skin, eyes = INK) {
  s.ball(0.095, 0.125, 0.11, 0, 1.62, 0.01, skin, 2);
  s.ball(0.014, 0.022, 0.02, 0, 1.607, 0.12, skin, 0);
  for (const sx of [-1, 1]) { s.ball(0.013, 0.014, 0.01, sx * 0.037, 1.638, 0.109, eyes, 0); s.ball(0.014, 0.028, 0.02, sx * 0.095, 1.615, 0.005, skin, 0); }
  s.box(0.045, 0.009, 0.01, 0, 1.562, 0.105, mul(skin, 0.4));
}
function hair(s, rand, rgb, woman) {
  const kind = woman ? pick(rand, ["long", "long", "bun", "tail", "afro"]) : pick(rand, ["short", "short", "cap", "beanie", "bald", "bun"]);
  if (kind === "afro") { s.ball(0.155, 0.145, 0.14, 0, 1.69, -0.06, rgb, 1); return; }
  if (kind === "bald") { s.ball(0.078, 0.06, 0.05, 0, 1.545, 0.068, rgb, 1); s.box(0.045, 0.009, 0.01, 0, 1.562, 0.121, [0.2, 0.07, 0.06]); return; }
  if (kind === "cap" || kind === "beanie") {
    const c = pick(rand, TOPS);
    dome(s, 0.107, 0.14, 0.122, 1.625, 0.008, 0.2, 0.44, c);
    if (kind === "cap") s.box(0.14, 0.012, 0.1, 0, 1.675, 0.15, c); else wrap(s, [[0.108, 1.645], [0.116, 1.665], [0.108, 1.69]], 1.12, mul(c, 1.25));
    return;
  }
  dome(s, 0.106, 0.138, 0.122, 1.625, 0.004, 0.5, 0.53, rgb);
  if (kind === "long") { s.ball(0.112, 0.19, 0.055, 0, 1.51, -0.075, rgb, 1); for (const sx of [-1, 1]) s.ball(0.03, 0.13, 0.05, sx * 0.095, 1.55, -0.02, rgb, 1); }
  if (kind === "bun") s.ball(0.055, 0.05, 0.05, 0, 1.76, -0.07, rgb, 1);
  if (kind === "tail") { s.ball(0.035, 0.035, 0.035, 0, 1.69, -0.125, rgb, 0); tube(s, [0, 1.69, -0.13], [0, 1.42, -0.17], 0.04, 0.012, rgb); }
}
function headphones(s) {
  s.add(new THREE.TorusGeometry(0.117, 0.012, 5, 14, Math.PI).scale(1, 1.18, 1).translate(0, 1.62, 0.005), shade([0.05, 0.05, 0.055]));
  for (const sx of [-1, 1]) s.ball(0.024, 0.045, 0.042, sx * 0.108, 1.615, 0.005, [0.07, 0.07, 0.075], 1);
}
function santaHat(s, rand) {
  wrap(s, [[0.105, 1.66], [0.125, 1.68], [0.105, 1.715]], 1.1, WHITE);
  const side = rand() < 0.5 ? -1 : 1;
  tube(s, [0, 1.69, 0], [side * 0.03, 1.82, -0.03], 0.108, 0.055, RED, 1, 10); tube(s, [side * 0.03, 1.815, -0.03], [side * 0.13, 1.74, -0.05], 0.055, 0.02, RED, 1, 8); s.ball(0.032, 0.032, 0.032, side * 0.14, 1.72, -0.05, WHITE, 1);
}
function pumpkinHead(s, lit, r, y, z) {                 // calabaza con gajos y la cara encendida
  for (let i = 0; i < 9; i++) { const a = i / 9 * TAU; s.ball(r * 0.46, r * 0.86, r * 0.46, Math.sin(a) * r * 0.58, y, z + Math.cos(a) * r * 0.58, mul([0.5, 0.15, 0.012], 0.85 + (i % 2) * 0.25), 1); }
  tube(s, [0, y + r * 0.7, z], [r * 0.12, y + r * 1.15, z - 0.01], r * 0.13, r * 0.08, [0.06, 0.1, 0.02]);
  const f = z + r * 1.07, glow = [1, 0.6, 0.1];
  for (const sx of [-1, 1]) lit.tri([sx * r * 0.18, y + r * 0.12, f], [sx * r * 0.52, y + r * 0.12, f - r * 0.1], [sx * r * 0.36, y + r * 0.45, f - r * 0.05], glow);
  const m = [[-0.55, -0.12], [-0.34, -0.3], [-0.2, -0.2], [0, -0.38], [0.2, -0.2], [0.34, -0.3], [0.55, -0.12]].map(([a, b]) => [a * r, y + b * r, f - Math.abs(a) * r * 0.22]);
  for (let i = 1; i < 6; i++) lit.tri([0, y - r * 0.13, f + 0.004], m[i], m[i + 1], glow);
  lit.tri([0, y - r * 0.13, f + 0.004], m[0], m[1], glow);
}

// En el ordenador, cabeza, cuerpo, manos y ropa detallados; los disfraces son los mismos.
const FINE = HD ? (await import("./people-hd.js")).kit({ mul, pick, shade, BLACK, WHITE, GOLD, INK, TOPS }) : null;
const LIGHT = { hair, headphones };

function person(outfit, pose, seed) {
  const rand = rng(seed * 17 + 5), U = new Soup(), L = new Soup(), lit = new Soup();      // de cadera arriba, piernas y lo que brilla solo
  const king = KINGS[outfit], woman = rand() < 0.5 && !king && outfit !== "santa", skin = pick(rand, SKIN), hairs = pick(rand, HAIR), arms = POSES[pose] || POSES.groove;
  const xmas = ["jumper", "elf", "reindeer", "gift", "tree", "santa"].includes(outfit) || !!king, sw = woman ? 0.16 : 0.185;
  // --- qué lleva cada parte
  let top = pick(rand, TOPS), pants = pick(rand, PANTS), shoes = rand() < 0.4 ? WHITE : BLACK, sleeve = xmas || rand() < 0.4, face = skin, hands = skin, rows = 1, slim = 1;
  let torso = woman ? [[0.18, 0.86], [0.178, 0.92], [0.122, 1.06], [0.15, 1.25], [0.155, 1.33], [0.12, 1.42], [0.055, 1.475], [0, 1.475]] : [[0.18, 0.86], [0.178, 0.92], [0.155, 1.03], [0.17, 1.18], [0.185, 1.33], [0.14, 1.43], [0.06, 1.485], [0, 1.485]];
  const dress = outfit === "casual" && woman && rand() < 0.4;
  if (outfit === "rave") { top = pick(rand, NEON); sleeve = false; pants = pick(rand, [...PANTS, ...NEON]); }
  if (outfit === "jumper") top = pick(rand, [RED, GREEN, [0.03, 0.07, 0.22], [0.34, 0.03, 0.05]]);
  if (outfit === "elf") { top = GREEN; pants = stripes(RED, WHITE); shoes = GREEN; rows = 6; }
  if (outfit === "reindeer") { top = pants = [0.15, 0.075, 0.035]; shoes = hands = [0.05, 0.028, 0.016]; slim = 1.25; }
  if (outfit === "gift") pants = pick(rand, [RED, GREEN, BLACK]);
  if (outfit === "tree") { top = [0.02, 0.1, 0.035]; pants = [0.1, 0.055, 0.03]; }
  if (outfit === "santa") { top = pants = RED; shoes = BLACK; hands = WHITE; face = SKIN[0]; slim = 1.35; }
  if (king) { top = king[0]; pants = king[0]; shoes = GOLD; face = hands = king[3]; slim = 1.25; }
  if (outfit === "witch") { top = pick(rand, [BLACK, [0.09, 0.02, 0.15]]); pants = stripes([0.2, 0.04, 0.3], BLACK); rows = 6; sleeve = true; if (rand() < 0.5) face = hands = [0.12, 0.24, 0.06]; }
  if (outfit === "vampire") { top = pants = BLACK; sleeve = true; shoes = INK; face = hands = [0.46, 0.42, 0.42]; }
  if (outfit === "mummy") { top = pants = shoes = face = hands = stripes([0.42, 0.38, 0.29], [0.24, 0.21, 0.155]); rows = 9; sleeve = true; }
  if (outfit === "pumpkin") { top = BLACK; pants = stripes([0.45, 0.14, 0.01], BLACK); rows = 6; sleeve = true; }
  if (outfit === "zombie") { face = hands = [0.17, 0.25, 0.12]; top = pick(rand, [[0.13, 0.15, 0.17], [0.2, 0.17, 0.11]]); pants = [0.05, 0.05, 0.045]; sleeve = false; }
  if (outfit === "devil") { top = pants = [0.42, 0.012, 0.015]; shoes = BLACK; face = hands = [0.42, 0.05, 0.035]; sleeve = true; }
  if (outfit === "reaper") { top = [0.02, 0.018, 0.026]; sleeve = true; face = hands = [0.42, 0.4, 0.34]; slim = 1.5; }
  if (outfit === "sheet") { top = pants = hands = WHITE; sleeve = true; slim = 1.4; }
  if (outfit === "jack") { top = pants = BLACK; sleeve = true; hands = WHITE; }
  const flatOf = (c) => (typeof c === "function" ? c({ y: 0 }, 0.1) : c);

  let at = [];                                         // dónde quedan las manos
  if (FINE) at = FINE.body(U, L, { rand, woman, skin, hairs, arms, outfit, pose, sw, slim, rows, dress, flatOf, look: { top, pants, shoes, sleeve, face, hands } });
  else {
  // --- piernas
  const wide = 0.1 + rand() * 0.05, step = (rand() - 0.5) * 0.12, bare = dress || (outfit === "rave" && rand() < 0.5) ? skin : pants;
  for (const sx of [-1, 1]) {
    const knee = [sx * (wide + 0.01), 0.49, 0.05], foot = [sx * wide, 0.08, sx * step];
    tube(L, [sx * 0.07, 0.92, 0], knee, 0.074 * (slim > 1.2 ? 1.1 : 1), 0.056, bare === skin && !dress ? (_, y) => (y > 0.64 ? flatOf(pants) : skin) : bare, Math.max(rows, bare === skin ? 4 : 1));
    tube(L, knee, foot, 0.056, 0.042, bare, rows);
    L.ball(0.05, 0.05, 0.115, foot[0], 0.05, foot[2] + 0.045, flatOf(shoes), 1);
    if (outfit === "elf") L.ball(0.022, 0.022, 0.022, foot[0], 0.115, foot[2] + 0.17, GOLD, 0);
  }
  wrap(L, [[0.09, 0.84], [0.148, 0.87], [0.145, 0.94]], 0.64, flatOf(pants), 12);

  // --- tronco y brazos
  if (!["gift", "pumpkin", "tree"].includes(outfit)) {
    if (typeof top !== "function") wrap(U, torso, 0.64, top, 14);
    else for (let i = 0; i < 17; i++) {                  // vendas: el tronco, fila a fila
      const at = (y) => { const k = Math.max(1, torso.findIndex(([, v]) => v >= y)), [a, b] = [torso[k - 1], torso[k]]; return [a[0] + (b[0] - a[0]) * (y - a[1]) / Math.max(1e-6, b[1] - a[1]), y]; };
      wrap(U, [at(0.86 + i / 17 * 0.62), at(0.86 + (i + 1) / 17 * 0.62)], 0.64, top({ y: 0 }, 0, i), 14);
    }
  }
  arms.forEach(([e, m], i) => {
    const sx = i ? -1 : 1, j = () => (pose === "dj" ? 0 : (rand() - 0.5) * 0.07), elbow = [sx * (e[0] + j()), e[1] + j(), e[2] + j()], hand = [sx * (m[0] + j()), m[1] + j(), m[2] + j()];
    tube(U, [sx * sw * 0.93, 1.4, 0], elbow, 0.052 * slim, 0.042 * slim, outfit === "gift" ? pants : top, rows);
    tube(U, elbow, hand, 0.042 * slim, (sleeve ? 0.036 : 0.028) * slim, sleeve ? (outfit === "gift" ? pants : top) : hands, rows);
    U.ball(0.036, 0.045, 0.036, hand[0], hand[1] + 0.02, hand[2], flatOf(hands), 1);
    at.push(hand);
  });
  tube(U, [0, 1.42, 0], [0, 1.55, 0.01], 0.05, 0.047, face, rows);
  if (!["sheet", "reaper", "jack"].includes(outfit)) head(U, flatOf(face), outfit === "zombie" ? [0.5, 0.5, 0.4] : INK);
  }
  if (pose === "phone") { const [x, y, z] = at[0]; U.box(0.075, 0.15, 0.01, x, y + 0.06, z + 0.02, BLACK); lit.quad([x - 0.032, y - 0.005, z + 0.013], [x + 0.032, y - 0.005, z + 0.013], [x + 0.032, y + 0.125, z + 0.013], [x - 0.032, y + 0.125, z + 0.013], [0.5, 0.65, 0.9]); }
  if (pose === "drink") { const [x, y, z] = at[0]; if (FINE) FINE.cup(U, x, y, z); else tube(U, [x, y - 0.03, z + 0.03], [x, y + 0.09, z + 0.03], 0.028, 0.038, [0.45, 0.05, 0.05], 1, 9); }

  // --- ropa de calle y de rave
  if (dress && FINE) FINE.skirt(U, top); else if (dress) wrap(U, [[0.24, 0.58], [0.2, 0.75], [0.155, 0.93]], 0.78, top, 16);
  if (outfit === "casual") (FINE || LIGHT).hair(U, rand, hairs, woman);
  if (outfit === "rave") {
    if (rand() < 0.45) { const c = pick(rand, NEON); dome(U, 0.108, 0.13, 0.12, 1.64, 0.006, 0.05, 0.42, c); wrap(U, [[0.105, 1.68], [0.165, 1.645]], 1.08, c, 14); } else (FINE || LIGHT).hair(U, rand, hairs, woman);
    if (rand() < 0.5) { if (FINE) FINE.sunglasses(U); else U.box(0.15, 0.04, 0.02, 0, 1.638, 0.115, INK); }                       // gafas de sol
    if (rand() < 0.5 && pose !== "phone") at.forEach(([x, y, z], i) => { if (i && rand() < 0.5) return; tube(lit, [x - 0.02, y - 0.05, z], [x + 0.05, y + 0.2, z + 0.02], 0.012, 0.012, mul(pick(rand, NEON), 2), 1, 6); });
  }
  // --- Navidad
  if (outfit === "jumper") {
    for (const [y, r] of [[1.12, 0.168], [1.21, 0.182]]) wrap(U, [[r - 0.004, y], [r + 0.004, y + 0.045]], 0.66, (n) => (Math.floor((Math.atan2(n.x, n.z) + 4) * 5) % 2 ? WHITE : GOLD), 26);
    wrap(U, [[0.07, 1.44], [0.095, 1.47], [0.07, 1.51]], 0.95, pick(rand, [RED, WHITE, GOLD]), 12); U.box(0.06, 0.26, 0.02, 0.05, 1.33, 0.125, pick(rand, [RED, WHITE]));
    if (woman) U.ball(0.112, 0.17, 0.055, 0, 1.52, -0.07, hairs, 1); else if (rand() < 0.4) U.ball(0.08, 0.06, 0.05, 0, 1.545, 0.068, hairs, 1);
    dome(U, 0.104, 0.13, 0.12, 1.625, 0.002, 0.45, 0.5, hairs);
    santaHat(U, rand);
  }
  if (outfit === "elf") {
    wrap(U, [[0.23, 0.76], [0.2, 0.84], [0.155, 0.98]], 0.78, top, 8); wrap(U, [[0.158, 0.985], [0.158, 1.035]], 0.72, BLACK, 14); U.box(0.06, 0.055, 0.015, 0, 1.01, 0.118, GOLD);
    wrap(U, [[0.06, 1.48], [0.17, 1.41], [0.13, 1.45]], 0.8, RED, 8);
    for (const sx of [-1, 1]) U.tri([sx * 0.085, 1.65, 0], [sx * 0.085, 1.59, 0.02], [sx * 0.19, 1.68, -0.02], face);
    dome(U, 0.104, 0.13, 0.12, 1.625, 0.002, 0.5, 0.5, hairs);
    wrap(U, [[0.108, 1.66], [0.122, 1.68], [0.108, 1.71]], 1.08, RED); tube(U, [0, 1.69, 0], [0.03, 1.95, -0.05], 0.108, 0.012, GREEN, 1, 10); U.ball(0.025, 0.025, 0.025, 0.03, 1.96, -0.05, GOLD, 0);
  }
  if (outfit === "reindeer") {
    U.ball(0.125, 0.2, 0.06, 0, 1.16, 0.09, [0.36, 0.25, 0.15], 1);
    dome(U, 0.125, 0.155, 0.14, 1.62, -0.01, 0.55, 0.58, top); U.ball(0.028, 0.028, 0.028, 0, 1.61, 0.135, [0.75, 0.03, 0.03], 1);
    for (const sx of [-1, 1]) {
      U.ball(0.055, 0.025, 0.02, sx * 0.15, 1.72, -0.02, top, 1);
      const horn = [0.3, 0.2, 0.1]; tube(U, [sx * 0.05, 1.74, -0.02], [sx * 0.13, 1.89, -0.04], 0.015, 0.012, horn, 1, 5); tube(U, [sx * 0.13, 1.89, -0.04], [sx * 0.12, 2.03, -0.02], 0.012, 0.006, horn, 1, 5); tube(U, [sx * 0.11, 1.86, -0.04], [sx * 0.21, 1.93, -0.01], 0.011, 0.005, horn, 1, 5);
    }
  }
  if (outfit === "gift") {
    const paper = pick(rand, [RED, GREEN, [0.05, 0.1, 0.4], [0.35, 0.05, 0.3]]), bow = pick(rand, [GOLD, WHITE]);
    U.box(0.56, 0.58, 0.44, 0, 1.13, 0, paper); U.box(0.09, 0.585, 0.445, 0, 1.13, 0, bow); U.box(0.565, 0.09, 0.445, 0, 1.13, 0, bow);
    dome(U, 0.104, 0.13, 0.12, 1.625, 0.002, 0.5, 0.52, hairs);
    for (const sx of [-1, 1]) { U.ball(0.065, 0.035, 0.035, sx * 0.065, 1.775, 0, bow, 1); U.ball(0.09, 0.05, 0.03, sx * 0.09, 1.2, 0.235, bow, 1); } U.ball(0.03, 0.03, 0.03, 0, 1.77, 0.01, bow, 0);
  }
  if (outfit === "tree") {
    [[0.56, 0.42, 0.42], [0.82, 0.36, 0.38], [1.08, 0.29, 0.38]].forEach(([y, r, h]) => wrap(U, [[r, y], [r * 0.35, y + h]], 0.9, (n, yy) => ((yy - y) / h < 0.36 ? [0.32, 0.38, 0.4] : top), 12));
    for (let i = 0; i < 18; i++) { const a = i * 2.4, k = i / 18, r = 0.4 - k * 0.17, y = 0.62 + k * 0.66; (i % 3 ? U : lit).ball(0.03, 0.03, 0.03, Math.cos(a) * r, y, Math.sin(a) * r * 0.9, i % 3 === 1 ? RED : i % 3 ? GOLD : [1, 0.7, 0.3], 0); }
    dome(U, 0.118, 0.15, 0.13, 1.625, -0.004, 0.5, 0.56, top); star(lit, 0.1, 1.86, 0.03, [1, 0.72, 0.2]);
  }
  const cuffs = (rgb) => arms.forEach(([e, m], i) => { const p = (t) => e.map((c, k) => (k ? 1 : i ? -1 : 1) * (c + (m[k] - c) * t)); tube(U, p(0.72), p(0.94), 0.062, 0.064, rgb, 1, 12); });
  const beard = (rgb, low) => {                         // barba larga, bigote y pelo del mismo color
    U.ball(0.082, (1.6 - low) / 2, 0.05, 0, (1.59 + low) / 2, 0.075, rgb, 2); U.ball(0.06, 0.05, 0.045, 0, low + 0.045, 0.09, rgb, 1);
    for (const sx of [-1, 1]) { U.ball(0.034, 0.013, 0.018, sx * 0.027, 1.578, 0.119, mul(rgb, 1.12), 1); U.ball(0.022, 0.055, 0.045, sx * 0.09, 1.6, 0.02, rgb, 1); }
    U.ball(0.1, 0.12, 0.05, 0, 1.56, -0.075, rgb, 1);
  };
  if (outfit === "santa") {
    wrap(U, [[0.235, 0.77], [0.262, 0.86], [0.28, 1.0], [0.268, 1.14], [0.225, 1.3], [0.16, 1.42], [0.07, 1.49]], 0.86, RED, 22);
    wrap(U, [[0.23, 0.75], [0.268, 0.77], [0.272, 0.83], [0.245, 0.85]], 0.86, WHITE, 22);                              // ribete, cinto y hebilla
    wrap(U, [[0.268, 0.86], [0.287, 1.0], [0.275, 1.14], [0.231, 1.3], [0.166, 1.42]], 0.86, WHITE, 3, -0.16, 0.32);
    wrap(U, [[0.284, 0.965], [0.288, 1.0], [0.285, 1.04]], 0.87, BLACK, 22); U.box(0.1, 0.09, 0.014, 0, 1.003, 0.25, GOLD); U.box(0.064, 0.054, 0.016, 0, 1.003, 0.251, BLACK);
    cuffs(WHITE); beard(WHITE, 1.33); santaHat(U, rand);
    for (const sx of [-1, 1]) L.ball(0.075, 0.03, 0.08, sx * 0.13, 0.36, 0.03, WHITE, 1);
  }
  if (king) {
    const [robe, cape, chin] = king, fur = (n) => (Math.floor((Math.atan2(n.x, n.z) + 4) * 7) % 5 ? WHITE : BLACK);
    wrap(U, [[0.3, 0.045], [0.26, 0.45], [0.2, 0.95], [0.205, 1.25], [0.13, 1.45], [0.06, 1.49]], 0.8, robe, 18);
    wrap(U, [[0.304, 0.04], [0.3, 0.13]], 0.81, GOLD, 18); wrap(U, [[0.206, 0.96], [0.208, 1.03]], 0.81, GOLD, 18); U.box(0.045, 0.42, 0.012, 0.03, 0.78, 0.178, GOLD);
    wrap(U, [[0.45, 0.03], [0.35, 0.7], [0.25, 1.36], [0.12, 1.46]], 0.8, cape, 16, TAU * 0.27, TAU * 0.46);
    wrap(U, [[0.455, 0.025], [0.445, 0.11]], 0.81, WHITE, 16, TAU * 0.27, TAU * 0.46);
    wrap(U, [[0.245, 1.32], [0.235, 1.39], [0.14, 1.47], [0.085, 1.485]], 0.8, fur, 30); cuffs(GOLD);
    beard(chin, outfit === "melchor" ? 1.3 : 1.42);
    let y = 1.68, r = 0.108;
    if (outfit === "baltasar") { for (const [k, yy, c] of [[0.128, 1.69, WHITE], [0.13, 1.725, cape], [0.112, 1.765, WHITE]]) U.ball(k, 0.035, k * 1.08, 0, yy, 0, c, 2); y = 1.765; r = 0.092; } else dome(U, 0.106, 0.138, 0.122, 1.625, 0.002, 0.42, 0.52, chin);
    wrap(U, [[r, y], [r * 1.05, y + 0.012], [r * 1.02, y + 0.024], [r * 1.12, y + 0.065]], 1.1, GOLD, 20);               // corona con puntas y piedras
    for (let i = 0; i < 8; i++) {
      const p = (a, k, yy) => [Math.sin(a) * r * k, yy, Math.cos(a) * r * k * 1.1], a = i / 8 * TAU, tip = p(a, 1.26, y + 0.125);
      U.tri(p(a - 0.36, 1.12, y + 0.063), p(a + 0.36, 1.12, y + 0.063), tip, GOLD); U.ball(0.012, 0.012, 0.012, ...tip, GOLD, 1);
      lit.ball(0.011, 0.011, 0.008, ...p(a, 1.09, y + 0.038), i % 2 ? [0.9, 0.04, 0.08] : [0.06, 0.5, 0.9], 1);
    }
    const [gx, gy, gz] = at[0].map((c, k) => (c + at[1][k]) / 2 + (k === 2 ? 0.03 : 0));
    if (pose === "offer" && outfit === "melchor") {     // oro: un cofre abierto
      U.box(0.2, 0.1, 0.13, gx, gy + 0.05, gz, [0.16, 0.075, 0.03]); for (const k of [-0.07, 0.07]) U.box(0.018, 0.104, 0.136, gx + k, gy + 0.05, gz, GOLD);
      U.box(0.2, 0.09, 0.02, gx, gy + 0.145, gz + 0.07, [0.16, 0.075, 0.03]); for (let i = 0; i < 9; i++) lit.ball(0.02, 0.014, 0.02, gx + (rand() - 0.5) * 0.15, gy + 0.105 + rand() * 0.015, gz + (rand() - 0.5) * 0.08, [0.95, 0.62, 0.12], 1);
    } else if (pose === "offer") {                      // incienso y mirra: copa con tapa y tarro
      const cup = outfit === "gaspar" ? [[0.045, 0], [0.012, 0.025], [0.014, 0.05], [0.065, 0.075], [0.07, 0.11], [0.05, 0.14], [0.012, 0.165], [0.016, 0.18], [0, 0.19]] : [[0.04, 0], [0.066, 0.05], [0.06, 0.1], [0.034, 0.13], [0.046, 0.145], [0.03, 0.16], [0, 0.185]];
      U.add(new THREE.LatheGeometry(cup.map(([k, yy]) => new THREE.Vector2(k, yy)), 16).translate(gx, gy, gz), shade(outfit === "gaspar" ? GOLD : [0.3, 0.32, 0.36]));
      if (outfit === "gaspar") for (let i = 0; i < 6; i++) lit.ball(0.007, 0.007, 0.007, gx + Math.sin(i * 1.047) * 0.066, gy + 0.118, gz + Math.cos(i * 1.047) * 0.066, [1, 0.45, 0.08], 0);
    }
  }
  // --- Halloween
  if (outfit === "witch") {
    wrap(U, [[0.3, 0.32], [0.25, 0.6], [0.15, 0.95]], 0.85, top, 11);
    const c = pick(rand, [[0.4, 0.12, 0.01], [0.3, 0.3, 0.3], [0.16, 0.03, 0.25]]); U.ball(0.12, 0.2, 0.06, 0, 1.5, -0.07, c, 1); for (const sx of [-1, 1]) U.ball(0.035, 0.15, 0.05, sx * 0.1, 1.54, 0, c, 1);
    wrap(U, [[0.1, 1.7], [0.27, 1.675]], 1, top, 16); wrap(U, [[0.118, 1.7], [0.112, 1.74]], 1, [0.4, 0.12, 0.01], 14); tube(U, [0, 1.7, 0], [0.02, 1.92, -0.05], 0.112, 0.05, top, 1, 10); tube(U, [0.02, 1.915, -0.05], [0.1, 2.05, -0.1], 0.05, 0.006, top, 1, 8);
  }
  if (outfit === "vampire") {
    const cape = [0.035, 0.008, 0.012];
    U.box(0.09, 0.32, 0.02, 0, 1.24, 0.105, WHITE); for (const sx of [-1, 1]) U.box(0.05, 0.3, 0.02, sx * 0.065, 1.17, 0.108, RED); U.ball(0.035, 0.02, 0.015, 0, 1.43, 0.09, RED, 0);
    wrap(U, [[0.4, 0.22], [0.31, 0.8], [0.225, 1.38], [0.1, 1.45]], 0.72, cape, 12, TAU * 0.29, TAU * 0.42);
    wrap(U, [[0.095, 1.43], [0.2, 1.66]], 0.85, RED, 10, TAU * 0.27, TAU * 0.46);
    dome(U, 0.102, 0.135, 0.118, 1.628, 0, 0.42, 0.5, BLACK); U.tri([-0.03, 1.735, 0.07], [0.03, 1.735, 0.07], [0, 1.68, 0.118], BLACK);
  }
  if (outfit === "mummy") { dome(U, 0.102, 0.133, 0.117, 1.622, 0.008, 0.1, 0.42, flatOf(top)); for (const y of [1.57, 1.68]) wrap(U, [[0.092, y], [0.094, y + 0.022]], 1.14, [0.24, 0.21, 0.155], 14); for (const sx of [-1, 1]) lit.ball(0.014, 0.012, 0.01, sx * 0.037, 1.638, 0.114, [0.9, 0.75, 0.2], 0); tube(U, [0.16, 1.2, 0.05], [0.26, 0.88, 0.08], 0.014, 0.01, [0.4, 0.36, 0.27], 1, 4); }
  if (outfit === "pumpkin") { pumpkinHead(U, lit, 0.32, 1.13, 0); dome(U, 0.106, 0.138, 0.122, 1.625, 0.004, 0.45, 0.5, hairs); dome(U, 0.115, 0.1, 0.12, 1.68, 0, 0.1, 0.5, [0.05, 0.13, 0.02]); tube(U, [0, 1.76, 0], [0.03, 1.86, -0.02], 0.022, 0.014, [0.06, 0.1, 0.02]); }
  if (outfit === "zombie") {
    const blood = [0.22, 0.008, 0.008];
    dome(U, 0.103, 0.133, 0.118, 1.625, 0, 0.6, 0.47, hairs); U.ball(0.05, 0.03, 0.012, 0.01, 1.555, 0.102, blood, 0);
    for (let i = 0; i < 4; i++) U.ball(0.03 + rand() * 0.03, 0.03 + rand() * 0.04, 0.012, (rand() - 0.5) * 0.2, 1.02 + rand() * 0.32, 0.105, i % 2 ? blood : face, 0);
    wrap(U, [[0.2, 0.8 + rand() * 0.04], [0.16, 0.95]], 0.7, top, 7);
  }
  if (outfit === "devil") {
    dome(U, 0.103, 0.134, 0.118, 1.625, 0, 0.45, 0.5, BLACK);
    for (const sx of [-1, 1]) { tube(U, [sx * 0.05, 1.73, 0.03], [sx * 0.09, 1.82, 0.04], 0.022, 0.014, [0.5, 0.02, 0.02], 1, 6); tube(U, [sx * 0.09, 1.815, 0.04], [sx * 0.07, 1.89, 0.05], 0.014, 0.002, [0.5, 0.02, 0.02], 1, 6); }
    tube(U, [0, 0.95, -0.09], [0.12, 0.68, -0.28], 0.018, 0.014, top); tube(U, [0.12, 0.68, -0.28], [0.2, 0.84, -0.42], 0.014, 0.01, top); U.tri([0.15, 0.85, -0.41], [0.26, 0.82, -0.43], [0.24, 0.96, -0.48], top);
    const [x, y, z] = at[0], iron = [0.3, 0.02, 0.02], hi = y + 0.38;                         // el tridente
    tube(U, [x, Math.max(0.05, y - 1.0), z], [x, hi, z], 0.013, 0.013, iron, 1, 6); tube(U, [x - 0.1, hi - 0.1, z], [x + 0.1, hi - 0.1, z], 0.012, 0.012, iron, 1, 6); for (const k of [-0.1, 0, 0.1]) tube(U, [x + k, hi - 0.1, z], [x + k, hi + 0.08, z], 0.013, 0.002, iron, 1, 6);
  }
  if (outfit === "reaper") {
    wrap(U, [[0.36, 0.05], [0.28, 0.5], [0.21, 1.0], [0.23, 1.3], [0.12, 1.47]], 0.75, top, 11);
    U.ball(0.08, 0.1, 0.07, 0, 1.6, 0.025, face, 1); for (const sx of [-1, 1]) lit.ball(0.017, 0.017, 0.01, sx * 0.032, 1.625, 0.09, [1, 0.12, 0.05], 0);
    dome(U, 0.15, 0.2, 0.165, 1.6, -0.03, 0.62, 0.6, top); wrap(U, [[0.24, 1.32], [0.15, 1.5]], 0.8, top, 11);
    const [x, y, z] = at[0], wood = [0.12, 0.07, 0.035], hi = Math.max(2.05, y + 0.3);         // la guadaña
    tube(U, [x, 0.03, z + 0.02], [x, hi, z + 0.02], 0.015, 0.015, wood, 1, 6);
    for (let i = 0; i < 6; i++) { const p = (t, k) => [x - t * 0.62, hi + 0.02 - t * t * 0.26 - k * 0.1 * (1 - t), z + 0.02]; U.quad(p(i / 6, 0), p((i + 1) / 6, 0), p((i + 1) / 6, 1), p(i / 6, 1), [0.32, 0.34, 0.38]); }
  }
  if (outfit === "sheet") {                             // la sábana de toda la vida, con dos agujeros
    const folds = new THREE.LatheGeometry([[0.36, 0.17], [0.31, 0.6], [0.26, 1.05], [0.2, 1.38], [0.13, 1.55], [0.118, 1.66], [0.08, 1.74], [0, 1.765]].map(([r, y]) => new THREE.Vector2(r, y)), 24), p = folds.attributes.position;
    for (let i = 0; i < p.count; i++) { const x = p.getX(i), y = p.getY(i), z = p.getZ(i), a = Math.atan2(z, x), k = 1 + 0.13 * Math.sin(a * 8 + 1) * Math.max(0, 1 - y / 1.4); p.setXYZ(i, x * k, y + (y < 0.3 ? 0.05 * Math.sin(a * 5) : 0), z * k * 0.88); }
    U.add(folds, shade(WHITE));
    for (const sx of [-1, 1]) U.ball(0.025, 0.036, 0.02, sx * 0.045, 1.645, 0.1, INK, 1);
    U.ball(0.02, 0.026, 0.016, 0, 1.57, 0.112, INK, 1);
  }
  if (outfit === "jack") {
    pumpkinHead(U, lit, 0.185, 1.63, 0.01);
    U.box(0.08, 0.3, 0.02, 0, 1.25, 0.107, [0.45, 0.14, 0.01]); for (const sx of [-1, 1]) U.tri([0, 1.44, 0.12], [sx * 0.09, 1.48, 0.12], [sx * 0.09, 1.4, 0.12], [0.45, 0.14, 0.01]);
  }
  if (pose === "dj" && !["jack", "sheet", "reaper"].includes(outfit)) (FINE || LIGHT).headphones(U);
  return [L, U, lit].map((s, i) => { const g = s.geometry(); return i ? g.translate(0, -HIP, 0) : g; });
}

const made = new Map();                                // arrastrar redibuja todo: cada persona se calcula una vez
export function personGroup(o, h, index, spill) {
  const look = Number.isFinite(Number(o.look)) && o.look !== null ? Number(o.look) : index, outfit = o.outfit || "casual", pose = POSES[o.pose] ? o.pose : "groove";
  const key = `${outfit}|${pose}|${look}`, grp = new THREE.Group(), all = new THREE.Group(), upper = new THREE.Group();
  if (!made.has(key)) { if (made.size > 200) made.clear(); made.set(key, person(outfit, pose, look)); }
  const [legs, body, lit] = made.get(key), m = new THREE.MeshLambertMaterial({ vertexColors: true, side: THREE.DoubleSide, flatShading: !HD });
  spill(m);
  const mesh = (geo, mat, to) => { const q = new THREE.Mesh(geo.clone(), mat); q.castShadow = q.receiveShadow = mat === m; to.add(q); };
  mesh(legs, m, all); mesh(body, m, upper);
  if (lit.attributes.position.count) mesh(lit, new THREE.MeshBasicMaterial({ vertexColors: true, side: THREE.DoubleSide }), upper);
  upper.position.y = HIP; all.add(upper); all.scale.setScalar(h / TALL); grp.add(all);
  const e = MOVE[pose], late = ((look * 0.37) % 1 - 0.5) * 0.22, side = look % 2 ? 1 : -1;      // nadie va clavado, ni todos hacia el mismo lado
  all.userData.tick = (_now, beat) => {
    const b = beat + late, sway = Math.sin(Math.PI * b) * side;
    upper.position.y = HIP - 0.035 * e * (0.5 + 0.5 * Math.cos(TAU * b));
    upper.rotation.set(0.05 * e * Math.cos(TAU * b), 0.16 * e * Math.sin(Math.PI * b / 2 + look), 0.075 * e * sway);
    all.rotation.y = 0.12 * e * Math.sin(Math.PI * b / 8 + look);
    all.position.y = pose === "jump" ? 0.14 * Math.abs(Math.sin(Math.PI * b)) : 0;
  };
  return grp;
}
