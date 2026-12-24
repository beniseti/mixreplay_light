// Mixlight — decorado de los escenarios de temporada (solo dibujo, como scenery.js; de frente hacia +Z).
//
// Navidad (`stage.look: "snow"`: nieve en el suelo y cayendo, pinos nevados):
//   xmastree  árbol de Navidad con bolas, nieve y estrella
//   gift · snowman · candycane   regalo, muñeco de nieve y bastón de caramelo
//   stall     puesto de mercado navideño, con toldo de rayas y bombillas
//   sleigh · reindeer · santa    trineo (avanza hacia +Z), reno y Papá Noel
//   bulbs     guirnalda de bombillas entre dos postes
// Halloween (`stage.look: "halloween"`: cielo morado, luna naranja, árboles secos y murciélagos):
//   house     casa encantada
//   pumpkin · tomb · ghost · skeleton   calabaza con cara, lápida, fantasma y esqueleto
//   deadtree · fence · cobweb · cauldron   árbol seco, verja, telaraña con araña y caldero al fuego
// Cada pieza devuelve {solid, lit, halos}: lo que recibe luz, lo que brilla solo (llamas, ventanas,
// bombillas) y resplandores [x, y, z, [r, g, b]] del tamaño `halo` (m).

import * as THREE from "three";
import { HD } from "./detail.js";
import { rng, Soup } from "./soup.js";

const TAU = Math.PI * 2;
const SNOW = [0.42, 0.47, 0.56], RED = [0.5, 0.025, 0.03], GOLD = [0.62, 0.38, 0.07], WARM = [1, 0.62, 0.22], ORANGE = [1, 0.36, 0.03];
const mul = (rgb, k) => rgb.map((c) => c * k);
const pick = (rand, list) => list[Math.floor(rand() * list.length)];
const piece = (halo = 0) => ({ solid: new Soup(), lit: new Soup(), halos: [], halo });

// --- Navidad ---------------------------------------------------------------------------------------
// Capas de un abeto nevado; devuelve [altura, radio] del borde de cada capa.
function firLayers(s, w, h, rand, layers, sides, green, from = 0.1, snow = 1) {
  const rims = [];
  for (let i = 0; i < layers; i++) {
    const t = i / layers, r = (w / 2) * (1 - t * 0.84), y0 = h * (from + t * (0.92 - from)), hh = h * (1.75 / layers) * (1 - t * 0.25);
    s.add(new THREE.ConeGeometry(r, hh, sides, 4, true).rotateY(rand() * 3).translate(0, y0 + hh / 2, 0), (n, y) => {
      const v = (y - y0) / hh;                         // la nieve se queda en el borde de las ramas
      return v < 0.24 && rand() < 0.6 ? mul(SNOW, snow * (0.7 + rand() * 0.5)) : mul(green, 0.55 + t * 0.4 + rand() * 0.4);
    });
    rims.push([y0, r]);
  }
  return rims;
}
export function snowyPine(w, h, seed) {
  const rand = rng(seed + 29), s = new Soup();
  s.limb([0, 0, 0], [0, h * 0.3, 0], 0.16, 0.1, [0.06, 0.042, 0.03]);
  firLayers(s, w, h, rand, 7, 15, [0.02, 0.06 + rand() * 0.02, 0.045], 0.12, 0.5);
  return s.geometry();
}
export function star(s, r, y, depth, rgb) {                   // estrella de cinco puntas con relieve
  const p = (i) => { const a = Math.PI / 2 + i * Math.PI / 5, q = i % 2 ? r * 0.42 : r; return [Math.cos(a) * q, y + Math.sin(a) * q, 0]; };
  for (let i = 0; i < 10; i++) for (const sz of [-1, 1]) s.tri(p(i), p((i + 1) % 10), [0, y, sz * depth], mul(rgb, i % 2 ? 0.7 : 1));
}
function xmastree(w, h, seed) {
  const o = piece(0.9), rand = rng(seed + 61), s = o.solid;
  s.limb([0, 0, 0], [0, h * 0.16, 0], w * 0.07, w * 0.06, [0.09, 0.055, 0.035], 10);
  const top = h * 0.93, rims = firLayers(s, w, top, rand, 9, 26, [0.018, 0.1, 0.04]);
  const tones = [RED, GOLD, [0.08, 0.16, 0.5], [0.5, 0.52, 0.58]];
  rims.forEach(([y, r], i) => {
    const n = Math.max(4, Math.round(r * 7)), turn = rand() * TAU;
    for (let k = 0; k < n; k++) {
      const a = turn + k / n * TAU, q = 0.05 + w * 0.012;
      s.ball(q, q, q, Math.cos(a) * r * 0.96, y - q * 0.5, Math.sin(a) * r * 0.96, tones[(k + i) % tones.length], 1);
      const b = a + TAU / n / 2, x = Math.cos(b) * r * 0.86, z = Math.sin(b) * r * 0.86, yy = y + h * 0.035;
      o.lit.ball(0.025, 0.035, 0.025, x, yy, z, WARM, 0);
    }
  });
  star(o.lit, w * 0.12, top + w * 0.09, w * 0.03, [1, 0.72, 0.2]);
  o.halos.push([0, top + w * 0.09, 0.1, [0.7, 0.45, 0.12]]);
  return o;
}
function gift(w, d, h, seed) {
  const o = piece(), rand = rng(seed + 67), s = o.solid;
  const [paper, tape] = pick(rand, [[RED, GOLD], [[0.03, 0.2, 0.09], RED], [[0.5, 0.5, 0.54], RED], [GOLD, [0.03, 0.2, 0.09]], [[0.07, 0.12, 0.42], [0.5, 0.52, 0.58]]]);
  s.box(w, h * 0.8, d, 0, h * 0.4, 0, paper);
  s.box(w * 1.05, h * 0.16, d * 1.05, 0, h * 0.76, 0, mul(paper, 1.15));
  s.box(w * 0.16, h * 0.85, d * 1.07, 0, h * 0.425, 0, tape); s.box(w * 1.07, h * 0.85, d * 0.16, 0, h * 0.425, 0, tape);
  for (const sx of [-1, 1]) { s.ball(w * 0.17, h * 0.1, d * 0.09, sx * w * 0.16, h * 0.92, 0, tape, 1); s.ball(w * 0.08, h * 0.08, d * 0.15, sx * w * 0.05, h * 0.9, sx * d * 0.12, tape, 1); }
  return o;
}
function snowman(w, h, seed) {
  const o = piece(), rand = rng(seed + 71), s = o.solid, r = w / 2, coal = [0.015, 0.015, 0.02], wool = pick(rand, [RED, [0.03, 0.22, 0.1], [0.07, 0.14, 0.42]]);
  const y1 = h * 0.23, y2 = h * 0.52, y3 = h * 0.735, r3 = h * 0.115;
  s.ball(r, h * 0.25, r, 0, y1, 0, SNOW, 3); s.ball(r * 0.74, h * 0.175, r * 0.74, 0, y2, 0, SNOW, 3); s.ball(r3, r3, r3, 0, y3, 0, SNOW, 3);
  s.limb([0, y3, r3 * 0.9], [0, y3 - 0.01, r3 * 0.9 + h * 0.12], h * 0.02, 0.003, [0.7, 0.22, 0.03]);
  for (const sx of [-1, 1]) {
    s.ball(h * 0.013, h * 0.016, h * 0.012, sx * r3 * 0.38, y3 + r3 * 0.3, r3 * 0.86, coal, 1);
    const e = [sx * r * 1.35, y2 + h * 0.13, h * 0.06];                                    // brazos de rama
    s.limb([sx * r * 0.62, y2 + h * 0.02, 0], e, 0.02, 0.012, [0.08, 0.05, 0.03], 5);
    for (const k of [-1, 0, 1]) s.limb(e, [e[0] + sx * h * 0.06, e[1] + h * (0.035 + k * 0.035), e[2] + k * 0.02], 0.01, 0.005, [0.08, 0.05, 0.03], 4);
  }
  for (let i = -2; i <= 2; i++) s.ball(h * 0.008, h * 0.008, h * 0.006, i * r3 * 0.2, y3 - r3 * (0.5 - Math.abs(i) * 0.09), r3 * 0.85, coal, 0);
  for (let i = 0; i < 3; i++) s.ball(h * 0.013, h * 0.013, h * 0.01, 0, y2 + h * (0.08 - i * 0.065), r * 0.74 * Math.sqrt(1 - ((0.08 - i * 0.065) / 0.175) ** 2), coal, 1);
  s.turn([[r3 * 0.75, y3 - r3 * 1.05], [r3 * 1.12, y3 - r3 * 0.85], [r3 * 0.85, y3 - r3 * 0.55]], 0, 0, wool);      // bufanda
  s.box(h * 0.05, h * 0.15, 0.03, r3 * 0.55, y3 - r3 * 1.5, r * 0.66, wool);
  s.turn([[0, y3 + r3 * 0.7], [r3 * 1.35, y3 + r3 * 0.72], [r3 * 1.35, y3 + r3 * 0.84], [r3 * 0.82, y3 + r3 * 0.86], [r3 * 0.86, h], [0, h]], 0, 0, [0.03, 0.03, 0.036]);
  s.turn([[r3 * 0.85, y3 + r3 * 0.88], [r3 * 0.87, y3 + r3 * 1.15]], 0, 0, wool);
  return o;
}
function candycane(w, h) {                             // tubo de rayas en espiral con el gancho arriba
  const o = piece(), s = o.solid, tube = w * 0.14, hook = w / 2 - tube, straight = h - hook - tube, len = straight + Math.PI * hook, n = Math.round(len / 0.06), m = 12;
  const at = (u) => {                                  // centro y dirección del tubo a la distancia u
    if (u <= straight) return [[-hook, u, 0], [0, 1]];
    const a = (u - straight) / hook; return [[-hook * Math.cos(a), straight + hook * Math.sin(a), 0], [Math.sin(a), Math.cos(a)]];
  };
  const ring = (i) => { const [c, d] = at(i / n * len); return Array.from({ length: m }, (_, k) => { const a = k / m * TAU, u = Math.cos(a) * tube, v = Math.sin(a) * tube; return [c[0] + d[1] * u, c[1] - d[0] * u, v]; }); };
  for (let i = 0, a = ring(0); i < n; i++) {
    const b = ring(i + 1);
    for (let k = 0; k < m; k++) s.quad(a[k], b[k], b[(k + 1) % m], a[(k + 1) % m], ((i / n * len / 0.42 + k / m) % 1) < 0.5 ? RED : [0.5, 0.5, 0.52]);
    a = b;
  }
  const [e, d] = at(len); s.ball(tube, tube * 0.7, tube, e[0], e[1] + d[1] * 0.02, 0, RED, 1);
  return o;
}
function stall(w, d, h, seed) {
  const o = piece(0.55), rand = rng(seed + 73), s = o.solid, wood = [0.15, 0.085, 0.045], eave = h * 0.74, f = d / 2;
  s.box(w, 0.08, d, 0, 0.04, 0, mul(wood, 0.6));
  for (let i = 0; i < 8; i++) s.box(w, eave / 8 - 0.012, 0.05, 0, eave * (i + 0.5) / 8, -f + 0.03, mul(wood, 0.8 + rand() * 0.4));      // tablas
  for (const sx of [-1, 1]) {
    for (let i = 0; i < 8; i++) s.box(0.05, eave / 8 - 0.012, d * 0.62, sx * (w / 2 - 0.03), eave * (i + 0.5) / 8, -d * 0.19, mul(wood, 0.75 + rand() * 0.4));
    s.box(0.09, eave, 0.09, sx * (w / 2 - 0.045), eave / 2, f - 0.05, mul(wood, 1.2));
  }
  s.box(w * 1.02, 0.07, 0.55, 0, h * 0.36, f - 0.2, mul(wood, 1.5));                                                   // mostrador
  for (let i = 0; i < 4; i++) s.box(w * 0.96, h * 0.082, 0.04, 0, h * 0.045 + i * h * 0.088, f - 0.03, mul(wood, 0.8 + rand() * 0.45));
  o.lit.box(w * 0.92, eave * 0.52, 0.02, 0, eave * 0.7, -f + 0.08, [0.36, 0.17, 0.05]);                                // interior iluminado
  s.box(w * 0.9, 0.035, 0.22, 0, h * 0.53, -f + 0.2, mul(wood, 1.4));
  const goods = [RED, GOLD, [0.03, 0.25, 0.1], [0.5, 0.3, 0.16], [0.5, 0.5, 0.54]];
  for (let x = -w * 0.42; x < w * 0.42; x += 0.17) {
    const q = 0.05 + rand() * 0.03, c = pick(rand, goods);
    if (rand() < 0.6) s.ball(q, q, q, x, h * 0.36 + 0.035 + q, f - 0.1 - rand() * 0.2, c, 1); else s.box(q * 2, q * 2.2, q * 1.6, x, h * 0.36 + 0.035 + q * 1.1, f - 0.18, c);
    const e = 0.06 + rand() * 0.05; s.box(e, e * 2, e, x, h * 0.54 + e, -f + 0.2, pick(rand, goods));
  }
  // tejado a dos aguas con nieve, y toldo de rayas delante
  const over = 0.18, slope = (z0, z1, y0, y1, up, rgb) => {
    s.quad([-w / 2 - over, y0 + up, z0], [w / 2 + over, y0 + up, z0], [w / 2 + over, y1 + up, z1], [-w / 2 - over, y1 + up, z1], rgb);
    s.quad([-w / 2 - over, y0 + up, z0], [w / 2 + over, y0 + up, z0], [w / 2 + over, y0 + up - 0.09, z0], [-w / 2 - over, y0 + up - 0.09, z0], mul(rgb, 0.8));
  };
  for (const sz of [-1, 1]) { slope(sz * (f + 0.12), 0, eave, h, 0, wood); slope(sz * (f + 0.14), 0, eave, h, 0.09, SNOW); }
  for (const sx of [-1, 1]) {
    s.tri([sx * w / 2, eave, f], [sx * w / 2, eave, -f], [sx * w / 2, h, 0], wood);
    s.tri([sx * (w / 2 + over), eave + 0.09, f + 0.14], [sx * (w / 2 + over), eave + 0.09, -f - 0.14], [sx * (w / 2 + over), h + 0.09, 0], mul(SNOW, 0.75));
  }
  const n = Math.round(w / 0.26);
  for (let i = 0; i < n; i++) {
    const x0 = -w / 2 - over + (w + over * 2) * i / n, x1 = x0 + (w + over * 2) / n, c = i % 2 ? [0.48, 0.47, 0.46] : RED, z1 = f + 0.62, y1 = eave - 0.24;
    s.quad([x0, eave - 0.02, f + 0.1], [x1, eave - 0.02, f + 0.1], [x1, y1, z1], [x0, y1, z1], c);
    s.tri([x0, y1, z1], [x1, y1, z1], [(x0 + x1) / 2, y1 - 0.13, z1], mul(c, 0.85));
    if (i % 2) { o.lit.ball(0.035, 0.045, 0.035, (x0 + x1) / 2, y1 - 0.17, z1, WARM, 1); o.halos.push([(x0 + x1) / 2, y1 - 0.17, z1 + 0.03, [0.55, 0.3, 0.09]]); }
  }
  return o;
}
function sleigh(w, d, h, seed) {
  const o = piece(), s = o.solid, rand = rng(seed + 79), k = d / 2.2, v = h / 1.4;
  // perfil visto de lado (z hacia delante, y): respaldo alto detrás y frente curvado
  const side = [[-1.05, 1.28], [-0.95, 0.5], [-0.75, 0.32], [0.6, 0.32], [0.86, 0.5], [0.98, 0.86], [0.84, 0.94], [0.68, 0.72], [0.3, 0.62], [-0.2, 0.7], [-0.62, 0.98], [-0.82, 1.32]].map(([z, y]) => [z * k, y * v]);
  const across = (x) => (g) => g.rotateY(-Math.PI / 2).translate(x, 0, 0);      // el grosor pasa a X
  for (const sx of [-1, 1]) {
    s.slab(side, 0.07, across(sx * (w / 2 - 0.035) + 0.035), RED);
    for (let i = 0; i < side.length; i++) {                                       // canto dorado
      const [a, b] = [side[i], side[(i + 1) % side.length]], x = sx * w / 2; s.bar([x, a[1], a[0]], [x, b[1], b[0]], 0.022, GOLD);
    }
    const run = [[-1.12, 0.05], [0.9, 0.05], [1.12, 0.12], [1.26, 0.3], [1.24, 0.5], [1.1, 0.58]].map(([z, y]) => [sx * w * 0.42, y * v, z * k]);
    for (let i = 0; i + 1 < run.length; i++) s.bar(run[i], run[i + 1], 0.03, GOLD);
    for (const z of [-0.6, 0.5]) s.bar([sx * w * 0.42, 0.05, z * k], [sx * w * 0.42, 0.36 * v, z * k], 0.024, GOLD);
  }
  s.box(w * 0.94, 0.06, d * 0.62, 0, 0.36 * v, -0.06 * k, mul(RED, 0.5));
  s.box(w * 0.94, 0.75 * v, 0.07, 0, 0.72 * v, -0.92 * k, RED); s.box(w * 0.94, 0.4 * v, 0.06, 0, 0.6 * v, 0.84 * k, RED);
  s.box(w * 0.9, 0.12, d * 0.2, 0, 0.62 * v, 0.1 * k, [0.12, 0.05, 0.03]);
  s.ball(w * 0.4, 0.5 * v, d * 0.2, 0, 0.88 * v, -0.5 * k, [0.17, 0.1, 0.05], 2);                                         // saco
  for (let i = 0; i < 5; i++) { const q = 0.16 + rand() * 0.1; s.box(q, q, q, (i - 2) * w * 0.15, 1.36 * v + (i % 2) * 0.1, (-0.5 + (rand() - 0.5) * 0.2) * k, pick(rand, [GOLD, [0.03, 0.24, 0.1], [0.08, 0.15, 0.45], [0.5, 0.5, 0.54]])); }
  return o;
}
function reindeer(w, d, h) {
  const o = piece(0.35), s = o.solid, fur = [0.2, 0.115, 0.06], pale = [0.34, 0.24, 0.16], k = d / 1.3, v = h / 1.8, by = 0.86 * v;
  s.ball(w * 0.42, 0.24 * v, 0.46 * k, 0, by, -0.05 * k, fur, 2);
  for (const sx of [-1, 1]) for (const z of [-0.36, 0.26]) {
    s.limb([sx * w * 0.22, by, z * k], [sx * w * 0.24, 0.42 * v, (z - 0.03) * k], 0.06, 0.036, fur); s.limb([sx * w * 0.24, 0.42 * v, (z - 0.03) * k], [sx * w * 0.24, 0, z * k], 0.034, 0.03, mul(fur, 0.7));
  }
  s.limb([0, by + 0.08 * v, 0.3 * k], [0, 1.32 * v, 0.52 * k], 0.13, 0.085, fur, 8);
  s.ball(0.09, 0.1, 0.17, 0, 1.36 * v, 0.6 * k, fur, 2); s.ball(0.055, 0.055, 0.08, 0, 1.33 * v, 0.6 * k + 0.13, pale, 1);
  o.lit.ball(0.036, 0.036, 0.036, 0, 1.34 * v, 0.6 * k + 0.21, [1, 0.05, 0.03], 1); o.halos.push([0, 1.34 * v, 0.6 * k + 0.24, [0.7, 0.04, 0.03]]);
  s.ball(0.05, 0.08, 0.05, 0, by + 0.14 * v, -0.5 * k, pale, 1);
  s.turn([[0.135, 1.0 * v], [0.15, 1.04 * v], [0.125, 1.09 * v]], 0, 0.385 * k, RED, 10);                                 // collar
  for (const sx of [-1, 1]) {
    s.ball(0.02, 0.035, 0.07, sx * 0.11, 1.43 * v, 0.5 * k, fur, 1);
    const p = [[0.05, 1.44, 0.52], [0.16, 1.6, 0.44], [0.24, 1.72, 0.48], [0.22, 1.8, 0.58]].map(([x, y, z]) => [sx * x, y * v, z * k]);
    for (let i = 0; i < 3; i++) s.limb(p[i], p[i + 1], 0.02 - i * 0.004, 0.016 - i * 0.004, pale, 5);
    s.limb(p[1], [sx * 0.13, 1.74 * v, 0.56 * k], 0.013, 0.006, pale, 5); s.limb(p[2], [sx * 0.34, 1.78 * v, 0.44 * k], 0.012, 0.006, pale, 5);
  }
  return o;
}
function santa(w, h) {
  const o = piece(), s = o.solid, r = w * 0.4, v = h / 1.85, white = [0.5, 0.5, 0.53], skin = [0.42, 0.22, 0.15], black = [0.02, 0.02, 0.024];
  for (const sx of [-1, 1]) {
    s.limb([sx * 0.14, 0.62 * v, 0], [sx * 0.15, 0.2 * v, 0], 0.13, 0.12, RED, 8);
    s.limb([sx * 0.15, 0.26 * v, 0], [sx * 0.15, 0, 0], 0.12, 0.11, black, 8); s.ball(0.1, 0.07, 0.17, sx * 0.15, 0.06, 0.07, black, 1);
    const hand = sx > 0 ? [0.62 * w, 1.62 * v, 0.12] : [-0.6 * w, 0.92 * v, 0.16];          // con una mano saluda
    s.limb([sx * r * 0.75, 1.24 * v, 0], hand, 0.12, 0.085, RED, 8); s.ball(0.085, 0.085, 0.085, hand[0], hand[1], hand[2], white, 1); s.ball(0.07, 0.09, 0.06, hand[0] + sx * 0.01, hand[1] + (sx > 0 ? 0.11 : -0.1), hand[2], black, 1);
  }
  s.turn([[0, 0.52 * v], [r, 0.52 * v], [r * 1.12, 0.8 * v], [r * 0.98, 1.1 * v], [r * 0.6, 1.34 * v], [0, 1.4 * v]], 0, 0, RED, 20);
  s.turn([[r * 0.98, 0.49 * v], [r * 1.1, 0.53 * v], [r * 1.04, 0.6 * v]], 0, 0, white, 20);
  s.turn([[r * 1.12, 0.84 * v], [r * 1.14, 0.93 * v]], 0, 0, black, 20); s.box(0.13, 0.11, 0.02, 0, 0.885 * v, r * 1.14, GOLD);
  s.box(0.09, 0.32 * v, 0.02, 0, 1.08 * v, r * 0.98, white);
  s.ball(0.15, 0.16, 0.145, 0, 1.48 * v, 0.02, skin, 2);
  s.ball(0.17, 0.2, 0.1, 0, 1.36 * v, 0.1, white, 2); s.ball(0.1, 0.03, 0.04, 0, 1.45 * v, 0.17, mul(white, 1.15), 1); s.ball(0.03, 0.03, 0.03, 0, 1.48 * v, 0.18, [0.55, 0.2, 0.15], 1);
  for (const sx of [-1, 1]) s.ball(0.016, 0.02, 0.012, sx * 0.055, 1.52 * v, 0.158, black, 1);
  s.turn([[0.14, 1.55 * v], [0.185, 1.58 * v], [0.15, 1.64 * v]], 0, 0.01, white, 14);
  s.limb([0, 1.6 * v, 0], [0.05, 1.79 * v, -0.03], 0.15, 0.07, RED, 12); s.limb([0.05, 1.78 * v, -0.03], [0.2, 1.72 * v, 0], 0.07, 0.03, RED, 10); s.ball(0.05, 0.05, 0.05, 0.22, 1.69 * v, 0, white, 1);
  return o;
}
function bulbs(w, h) {
  const o = piece(0.5), n = Math.max(6, Math.round(w / 0.55)), sag = Math.min(h * 0.22, w * 0.07);
  const at = (t) => [(t - 0.5) * w, h - sag * (1 - (2 * t - 1) ** 2), 0];
  for (const sx of [-1, 1]) { o.solid.limb([sx * w / 2, 0, 0], [sx * w / 2, h, 0], 0.05, 0.035, [0.1, 0.07, 0.045]); o.solid.ball(0.16, 0.05, 0.16, sx * w / 2, 0.03, 0, SNOW, 1); }
  for (let i = 0; i < n; i++) o.solid.bar(at(i / n), at((i + 1) / n), 0.009, [0.03, 0.04, 0.03]);
  for (let i = 1; i < n; i++) {
    const [x, y] = at(i / n);
    o.lit.ball(0.04, 0.055, 0.04, x, y - 0.06, 0, WARM, 1); o.halos.push([x, y - 0.06, 0.02, [0.5, 0.28, 0.08]]);
  }
  return o;
}

// --- Halloween -------------------------------------------------------------------------------------
function pumpkin(w, h, seed) {
  const o = piece(w * 2.1), s = o.solid, rand = rng(seed + 83), r = w / 2, body = h * 0.86, tone = 0.85 + rand() * 0.35;
  const g = new THREE.SphereGeometry(1, 40, 14), p = g.attributes.position;
  for (let i = 0; i < p.count; i++) {                  // gajos: el radio se hunde entre ellos
    const x = p.getX(i), y = p.getY(i), z = p.getZ(i), q = 1 - 0.1 * (1 - Math.abs(Math.sin(Math.atan2(z, x) * 5))) * Math.sqrt(Math.max(0, 1 - y * y));
    const dip = 1 - 0.16 * Math.exp(-(x * x + z * z) * 9);
    p.setXYZ(i, x * r * q, body / 2 + y * body / 2 * dip, z * r * q);
  }
  s.add(g, (n) => mul([0.5, 0.135, 0.012], tone * (0.72 + 0.35 * n.y)));
  s.limb([0, body * 0.88, 0], [w * 0.05, h, w * 0.02], w * 0.07, w * 0.045, [0.07, 0.1, 0.03], 6);
  // cara tallada: figuras pequeñas pegadas a la superficie, encendidas por dentro
  const at = (x, y) => [x * r, body / 2 + y * body / 2, r * Math.sqrt(Math.max(0, 1 - x * x - y * y)) + w * 0.012];
  const cut = (...q) => o.lit.tri(...q.map(([x, y]) => at(x, y)), pick(rand, [ORANGE, [1, 0.44, 0.05], [1, 0.52, 0.08]]));
  const evil = rand() < 0.6 ? 0.12 : -0.02;
  for (const sx of [-1, 1]) { cut([sx * 0.2, 0.1], [sx * 0.52, 0.1], [sx * (0.36 + evil), 0.42]); }
  cut([-0.08, -0.06], [0.08, -0.06], [0, 0.1]);
  const n = 10, up = (i) => { const x = -0.62 + 1.24 * i / n; return [x, -0.16 - 0.16 * (1 - (x / 0.62) ** 2) - (i % 4 === 2 ? 0.1 : 0)]; };
  const down = (i) => { const x = -0.62 + 1.24 * i / n; return [x, -0.16 - 0.42 * (1 - (x / 0.62) ** 2) + (i % 4 === 0 && i && i < n ? 0.11 : 0)]; };
  for (let i = 0; i < n; i++) { cut(up(i), up(i + 1), down(i + 1)); cut(up(i), down(i + 1), down(i)); }
  o.halos.push([0, body * 0.45, r * 1.05, [0.4, 0.13, 0.012]]);
  return o;
}
function tomb(w, d, h, seed) {
  const o = piece(), s = o.solid, rand = rng(seed + 89), stone = mul([0.13, 0.135, 0.15], 0.8 + rand() * 0.5), kind = Math.floor(rand() * 3), t = Math.min(0.16, d * 0.2), z = -d / 2 + t / 2 + 0.03;
  const lean = (g) => g.rotateZ((kind - 1) * 0.05 + (rand() - 0.5) * 0.06).rotateX(-0.04).translate(0, 0, z);
  let pts;
  if (kind === 2) { const a = w * 0.13, y = h * 0.62, b = w * 0.42; pts = [[-a, 0], [a, 0], [a, y - a], [b, y - a], [b, y + a], [a, y + a], [a, h], [-a, h], [-a, y + a], [-b, y + a], [-b, y - a], [-a, y - a]]; }
  else if (kind === 1) pts = [[-w / 2, 0], [w / 2, 0], [w / 2, h * 0.76], [w * 0.36, h * 0.76], [w * 0.2, h * 0.94], [0, h], [-w * 0.2, h * 0.94], [-w * 0.36, h * 0.76], [-w / 2, h * 0.76]];
  else pts = [[-w / 2, 0], [w / 2, 0], ...Array.from({ length: 13 }, (_, i) => { const a = i / 12 * Math.PI; return [Math.cos(a) * w / 2, h - w / 2 + Math.sin(a) * w / 2]; })];
  s.slab(pts, t, lean, stone);
  s.box(w * 1.2, 0.1, t * 2, 0, 0.05, z + t / 2, mul(stone, 0.75));
  if (kind !== 2) {                                    // RIP grabado
    const ink = mul(stone, 0.18), y0 = h * 0.5, q = w * 0.17, th = q * 0.2, zz = z + t + 0.012;
    const line = (x, y, lw, lh) => s.box(lw, lh, 0.01, x, y, zz, ink);
    for (const [x, leg] of [[-w * 0.25, true], [w * 0.25, false]]) {
      line(x - q * 0.35, y0, th, q * 1.6); line(x, y0 + q * 0.72, q * 0.6, th); line(x, y0, q * 0.6, th); line(x + q * 0.35, y0 + q * 0.36, th, q * 0.8);
      if (leg) s.bar([x - q * 0.05, y0, zz], [x + q * 0.38, y0 - q * 0.78, zz], th * 0.5, ink);
    }
    line(0, y0, th, q * 1.6);
  }
  s.ball(w * 0.5, 0.13, d * 0.42, 0, 0, d * 0.08, [0.045, 0.032, 0.022], 2);                                              // tierra removida
  return o;
}
function ghost(w, h, seed) {
  const o = piece(w * 2), rand = rng(seed + 97), r = w / 2, k = rand() * 9, n = 36, rows = [[1, 0], [0.86, 0.14], [0.72, 0.34], [0.62, 0.55], [0.6, 0.7], [0.55, 0.82], [0.42, 0.92], [0.22, 0.98], [0, 1]];
  const p = rows.map(([q, y], j) => Array.from({ length: n }, (_, i) => {
    const a = i / n * TAU, fold = (1 - y) ** 1.3, f = r * q * (1 + 0.16 * fold * Math.sin(a * 7 + k)), hem = j ? 0 : 0.07 * h * (1 + Math.sin(a * 7 + k + 1));
    return [Math.cos(a) * f + fold * Math.sin(k) * w * 0.14, y * h + hem, Math.sin(a) * f];
  }));
  for (let j = 0; j + 1 < rows.length; j++) for (let i = 0; i < n; i++) {
    const a = (i + 0.5) / n * TAU, c = mul([0.3, 0.36, 0.5], (0.62 + 0.3 * rows[j][1]) * (0.86 + 0.14 * Math.sin(a * 7 + k)) * (0.8 + 0.2 * Math.sin(a)));
    o.lit.quad(p[j][i], p[j][(i + 1) % n], p[j + 1][(i + 1) % n], p[j + 1][i], c);
  }
  const ink = [0.006, 0.006, 0.014];
  for (const sx of [-1, 1]) {
    o.lit.ball(w * 0.065, h * 0.055, w * 0.05, sx * w * 0.115, h * 0.8, r * 0.52, ink, 2);
    o.lit.limb([sx * r * 0.5, h * 0.62, r * 0.2], [sx * r * 1.05, h * 0.7, r * 0.75], w * 0.1, w * 0.05, [0.24, 0.29, 0.41], 8);      // brazos
  }
  o.lit.ball(w * 0.06, h * 0.075, w * 0.05, 0, h * 0.665, r * 0.6, ink, 2);
  o.halos.push([0, h * 0.6, r * 0.9, [0.06, 0.08, 0.15]]);
  return o;
}
function skeleton(w, h) {                              // bailando, con los brazos en alto
  const o = piece(), s = o.solid, bone = [0.42, 0.4, 0.34], v = h / 1.8, ink = [0.01, 0.01, 0.012];
  const b = (p, q, r = 0.022) => { s.limb(p.map((c) => c * v), q.map((c) => c * v), r, r * 0.8, bone, 6); for (const e of [p, q]) s.ball(r * 1.5, r * 1.5, r * 1.5, ...e.map((c) => c * v), bone, 1); };
  b([0, 0.92, 0], [0, 1.45, 0], 0.024);
  for (let i = 0; i < 5; i++) {                        // costillas
    const y = (1.38 - i * 0.075) * v, rx = (0.17 - Math.abs(i - 1.5) * 0.017) * v, m = 10;
    for (let k = 0; k < m; k++) { const p = (j) => { const a = (0.62 + j / m * 0.76 * 2 - 0.0) * Math.PI - Math.PI * 0.88; return [Math.sin(a) * rx, y - 0.02 * Math.cos(a), Math.cos(a) * rx * 0.62]; }; s.bar(p(k), p(k + 1), 0.011, bone); }
  }
  s.ball(0.15 * v, 0.07 * v, 0.08 * v, 0, 0.91 * v, 0, bone, 1);
  b([-0.2, 1.41, 0], [0.2, 1.41, 0], 0.018);
  b([-0.2, 1.41, 0], [-0.42, 1.24, 0.06]); b([-0.42, 1.24, 0.06], [-0.5, 1.54, 0.1], 0.017);
  b([0.2, 1.41, 0], [0.43, 1.56, 0.04]); b([0.43, 1.56, 0.04], [0.4, 1.86, 0.08], 0.017);
  for (const [x, y, z] of [[-0.5, 1.54, 0.1], [0.4, 1.86, 0.08]]) for (const k of [-1, 0, 1]) s.limb([x * v, y * v, z * v], [(x + k * 0.05) * v, (y + 0.11) * v, z * v], 0.01, 0.006, bone, 4);
  b([-0.09, 0.88, 0], [-0.24, 0.5, 0.14], 0.028); b([-0.24, 0.5, 0.14], [-0.13, 0.07, 0.02], 0.022);
  b([0.09, 0.88, 0], [0.14, 0.47, 0.03], 0.028); b([0.14, 0.47, 0.03], [0.16, 0.05, 0], 0.022);
  for (const x of [-0.13, 0.16]) s.ball(0.04, 0.03, 0.1, x * v, 0.03, 0.06, bone, 1);
  s.ball(0.115 * v, 0.125 * v, 0.125 * v, 0, 1.64 * v, 0, bone, 2); s.box(0.12 * v, 0.07 * v, 0.1 * v, 0, 1.53 * v, 0.045 * v, bone);
  for (const sx of [-1, 1]) s.ball(0.034 * v, 0.036 * v, 0.03 * v, sx * 0.045 * v, 1.645 * v, 0.105 * v, ink, 1);
  s.ball(0.014 * v, 0.02 * v, 0.014 * v, 0, 1.6 * v, 0.12 * v, ink, 0);
  for (let i = -2; i <= 2; i++) s.box(0.005 * v, 0.045 * v, 0.004, i * 0.02 * v, 1.53 * v, 0.097 * v, ink);
  return o;
}
export function deadTree(s, w, h, seed, depth = 5) {
  const rand = rng(seed + 101), bark = [0.05, 0.04, 0.038], up = new THREE.Vector3(0, 1, 0);
  const grow = (p, dir, len, r, level) => {
    const q = p.clone().addScaledVector(dir, len);
    s.limb(p.toArray(), q.toArray(), r, r * 0.68, mul(bark, 0.75 + rand() * 0.5), level > 3 ? 7 : 4);
    if (level <= 0) return;
    const n = level > 3 ? 3 : 2, turn = rand() * TAU;
    for (let i = 0; i < n; i++) {
      const a = turn + i / n * TAU + (rand() - 0.5) * 0.9, tilt = 0.45 + rand() * 0.55, side = new THREE.Vector3(Math.cos(a), 0, Math.sin(a));
      const d = dir.clone().multiplyScalar(Math.cos(tilt)).addScaledVector(side, Math.sin(tilt)).addScaledVector(up, level < 3 ? -0.05 : 0.1).normalize();
      grow(q, d, len * (0.62 + rand() * 0.2), r * 0.66, level - 1);
    }
  };
  const from = s.pos.length;
  grow(new THREE.Vector3(0, 0, 0), new THREE.Vector3(0.12 * (rand() - 0.5), 1, 0.12 * (rand() - 0.5)).normalize(), h * 0.32, 0.05 + h * 0.022, depth);
  let top = 0, wide = 0;                               // a la medida pedida
  for (let i = from; i < s.pos.length; i += 3) { top = Math.max(top, s.pos[i + 1]); wide = Math.max(wide, Math.hypot(s.pos[i], s.pos[i + 2])); }
  for (let i = from; i < s.pos.length; i += 3) {
    const t = Math.min(1, s.pos[i + 1] / top * 3);     // el tronco no se ensancha
    const k = 1 + (w / 2 / wide - 1) * t; s.pos[i] *= k; s.pos[i + 2] *= k; s.pos[i + 1] *= h / top;
  }
}
function house(w, d, h, seed) {
  const o = piece(2.2), s = o.solid, rand = rng(seed + 103), X = w / 8, Y = h / 7.6, f = d / 2;
  const wood = [0.075, 0.062, 0.085], trim = [0.13, 0.11, 0.14], tile = [0.035, 0.03, 0.045];
  const walls = (x, bw, top, front, back) => {          // tablas horizontales, cada una de un tono
    const n = Math.round(top * Y / 0.24);
    for (let i = 0; i < n; i++) s.box(bw * X, top * Y / n - 0.012, front - back, x * X, top * Y * (i + 0.5) / n, (front + back) / 2, mul(wood, 0.75 + rand() * 0.55));
    for (const sx of [-1, 1]) s.box(0.12, top * Y, 0.12, (x + sx * bw / 2) * X, top * Y / 2, front, trim);
  };
  const glass = (x, y, ww, hh, z, round) => {           // ventana encendida con su cruz, algo torcida
    const lit = pick(rand, [[1, 0.5, 0.08], [1, 0.42, 0.05], [0.85, 0.5, 0.12]]), tilt = (rand() - 0.5) * 0.09, cx = x * X, cy = y * Y;
    const put = (g) => g.rotateZ(tilt).translate(cx, cy, z);
    const shape = round ? Array.from({ length: 20 }, (_, i) => [Math.cos(i / 20 * TAU) * ww / 2, Math.sin(i / 20 * TAU) * ww / 2])
      : [[-ww / 2, -hh / 2], [ww / 2, -hh / 2], [ww / 2, hh * 0.3], [0, hh / 2], [-ww / 2, hh * 0.3]];
    s.slab(shape.map(([a, b]) => [a * 1.22, b * 1.16]), 0.05, put, trim);
    o.lit.slab(shape, 0.02, (g) => put(g.translate(0, 0, 0.045)), lit);
    for (const g of [new THREE.BoxGeometry(0.05, round ? ww : hh * 0.96, 0.03), new THREE.BoxGeometry(ww, 0.05, 0.03)]) s.add(put(g.translate(0, 0, 0.08)), () => tile);
    o.halos.push([cx, cy, z + 0.25, [0.22, 0.09, 0.012]]);
  };
  const gable = (x, bw, y0, y1, front, back) => {       // tejado a dos aguas con el triángulo delante
    const a = (x - bw / 2 - 0.25) * X, b = (x + bw / 2 + 0.25) * X, c = x * X, z1 = front + 0.3, z0 = back - 0.1, lo = (y0 - 0.2) * Y, hi = y1 * Y;
    for (const z of [front, back]) s.tri([(x - bw / 2) * X, y0 * Y, z], [(x + bw / 2) * X, y0 * Y, z], [c, hi - 0.15, z], mul(wood, 0.9));
    const rows = 9;
    for (const e of [a, b]) for (let i = 0; i < rows; i++) {
      const t0 = i / rows, t1 = (i + 1) / rows, p = (t, up) => [e + (c - e) * t, lo + (hi - lo) * t + up];
      s.quad([...p(t0, 0.07), z0], [...p(t0, 0.07), z1], [...p(t1, 0.02), z1], [...p(t1, 0.02), z0], mul(tile, 0.8 + rand() * 0.8));
      s.quad([...p(t0, 0.07), z1], [...p(t1, 0.02), z1], [...p(t1, -0.16), z1], [...p(t0, -0.12), z1], trim);
    }
  };
  const spire = (x, bw, y0, y1, z) => {                 // tejado de aguja, un poco doblado
    const q = (t) => [(x + 0.22 * t * t) * X, (y0 + (y1 - y0) * t) * Y], rows = 9, half = (bw / 2 + 0.22) * X;
    for (let i = 0; i < rows; i++) {
      const [t0, t1] = [i / rows, (i + 1) / rows], [a, b] = [q(t0), q(t1)], wide = (t) => half * (1 - t) ** 1.25 + 0.01, [r0, r1] = [wide(t0), wide(t1)];
      for (let k = 0; k < 4; k++) {
        const c0 = [[-1, -1], [1, -1], [1, 1], [-1, 1]][k], c1 = [[-1, -1], [1, -1], [1, 1], [-1, 1]][(k + 1) % 4], c = mul(tile, 0.8 + rand() * 0.8);
        s.quad([a[0] + c0[0] * r0, a[1], z + c0[1] * r0], [a[0] + c1[0] * r0, a[1], z + c1[1] * r0], [b[0] + c1[0] * r1, b[1], z + c1[1] * r1], [b[0] + c0[0] * r1, b[1], z + c0[1] * r1], c);
      }
    }
    const [tx, ty] = q(1); s.limb([tx, ty - 0.1, z], [tx + 0.05, ty + 0.5, z], 0.03, 0.01, trim, 4);
  };
  walls(0, 4.4, 3.6, f - 0.5, -f); gable(0, 4.4, 3.6, 6, f - 0.5, -f);
  walls(-3, 1.8, 4.3, f - 0.2, -f + 0.4); spire(-3, 1.8, 4.3, 6.6, 0.1);
  walls(3, 1.8, 5.2, f - 0.2, -f + 0.4); spire(3, 1.8, 5.2, 7.6, 0.1);
  s.box(0.45 * X, 1.5 * Y, 0.45, -1.35 * X, 5.1 * Y, -f * 0.4, [0.1, 0.06, 0.055]); s.box(0.58 * X, 0.14, 0.58, -1.35 * X, 5.86 * Y, -f * 0.4, trim);      // chimenea
  const zc = f - 0.5, zt = f - 0.2;
  glass(0, 4.55, 0.95, 0.95, zc, true); glass(-1.45, 2.65, 0.75, 1.15, zc); glass(1.45, 2.65, 0.75, 1.15, zc);
  glass(-3, 3.4, 0.7, 1.15, zt); glass(3, 4.25, 0.7, 1.2, zt); glass(-3, 1.35, 0.7, 1.05, zt); glass(3, 2.1, 0.7, 1.1, zt);
  // puerta y porche con dos postes torcidos
  s.box(1.25 * X, 2.1 * Y, 0.08, 0, 1.05 * Y, zc + 0.03, trim); s.box(1.02 * X, 1.95 * Y, 0.08, 0, 0.98 * Y, zc + 0.06, [0.05, 0.022, 0.02]);
  o.lit.box(0.5 * X, 0.22 * Y, 0.02, 0, 1.68 * Y, zc + 0.11, [0.9, 0.35, 0.04]);
  for (const sx of [-1, 1]) s.limb([sx * 1.1 * X, 0, f + 0.35], [sx * 1.02 * X, 2.35 * Y, f + 0.35], 0.07, 0.06, trim, 5);
  s.slab([[-1.4 * X, 2.35 * Y], [1.4 * X, 2.35 * Y], [0, 3.05 * Y]], 1.0, (g) => g.translate(0, 0, zc), tile);
  s.box(2.6 * X, 0.14, 1.1, 0, 0.07, f + 0.02, mul(wood, 1.2));
  return o;
}
function fence(w, h, seed) {
  const o = piece(), s = o.solid, rand = rng(seed + 107), iron = [0.045, 0.045, 0.055], n = Math.max(2, Math.round(w / 0.19));
  for (const y of [0.18, 0.78]) s.bar([-w / 2, h * y, 0], [w / 2, h * y, 0], 0.017, iron);
  for (let i = 0; i <= n; i++) {
    const x = -w / 2 + w * i / n, post = i === 0 || i === n, top = post ? h : h * (0.88 + rand() * 0.05), lean = post ? 0 : (rand() - 0.5) * 0.07;
    s.bar([x, 0, 0], [x + lean, top, 0], post ? 0.035 : 0.012, iron); s.limb([x + lean, top, 0], [x + lean, top + h * 0.12, 0], post ? 0.05 : 0.03, 0.002, iron, 4);
  }
  return o;
}
function cobweb(w, h, seed) {
  const o = piece(), s = o.solid, rand = rng(seed + 109), silk = [0.34, 0.35, 0.4], n = 14, rings = 7, cy = h * 0.52;
  const rim = Array.from({ length: n }, (_, i) => { const a = i / n * TAU + (rand() - 0.5) * 0.12, k = 1 / Math.max(Math.abs(Math.cos(a)) / (w / 2), Math.abs(Math.sin(a)) / (h / 2)); return [Math.cos(a) * k, Math.sin(a) * k]; });
  const at = (i, t) => [rim[i % n][0] * t, cy + rim[i % n][1] * t * 0.96, 0];
  for (let i = 0; i < n; i++) {
    s.bar([0, cy, 0], at(i, 1), 0.006, silk);
    for (let k = 1; k <= rings; k++) {                  // cada hilo cuelga un poco hacia el centro
      const t = (k + (rand() - 0.5) * 0.25) / (rings + 0.5), a = at(i, t), b = at(i + 1, t), m = [(a[0] + b[0]) / 2 * 0.9, cy + ((a[1] + b[1]) / 2 - cy) * 0.9, 0];
      s.bar(a, m, 0.004, silk); s.bar(m, b, 0.004, silk);
    }
  }
  const q = Math.min(w, h) * 0.055, x = w * 0.14, y = cy + h * 0.1, ink = [0.012, 0.01, 0.014];                             // araña
  s.ball(q, q * 1.25, q * 0.9, x, y, 0.05, ink, 2); s.ball(q * 0.6, q * 0.6, q * 0.6, x, y - q * 1.5, 0.05, ink, 1);
  for (const sx of [-1, 1]) {
    for (let k = 0; k < 4; k++) { const m = [x + sx * q * 2, y - q * (1.6 - k * 1.1), 0.1]; s.bar([x, y - q * 0.6, 0.05], m, 0.007, ink); s.bar(m, [x + sx * q * 3, y - q * (3 - k * 1.7), 0.02], 0.006, ink); }
    o.lit.ball(q * 0.14, q * 0.14, q * 0.1, x + sx * q * 0.22, y - q * 1.6, 0.05 + q * 0.52, [1, 0.05, 0.02], 0);
  }
  return o;
}
function cauldron(w, h, seed) {
  const o = piece(w * 2.2), s = o.solid, rand = rng(seed + 113), r = w / 2, pot = [0.03, 0.03, 0.036], y0 = h * 0.2, y1 = h * 0.86;
  s.turn([[0, y0], [r * 0.6, y0 + h * 0.03], [r * 0.96, y0 + h * 0.22], [r * 0.98, y0 + h * 0.4], [r * 0.78, y1 - h * 0.04], [r * 0.9, y1], [r * 0.8, y1 + 0.02], [r * 0.72, y1 - h * 0.05]], 0, 0, pot, 22);
  const brew = [0.16, 0.85, 0.1];
  o.lit.add(new THREE.CircleGeometry(r * 0.76, 22).rotateX(-Math.PI / 2).translate(0, y1 - h * 0.045, 0), () => mul(brew, 0.6));
  for (let i = 0; i < 9; i++) { const a = rand() * TAU, q = rand() * r * 0.6, b = 0.02 + rand() * r * 0.16; o.lit.ball(b, b, b, Math.cos(a) * q, y1 - h * 0.03, Math.sin(a) * q, mul(brew, 0.7 + rand() * 0.4), 1); }
  for (const sx of [-1, 1]) s.turn([[r * 0.05, y1 - 0.02], [r * 0.12, y1 + 0.03], [r * 0.05, y1 + 0.07]], sx * r * 0.98, 0, pot, 8);
  for (let i = 0; i < 6; i++) {                        // leña y llamas
    const a = i / 6 * TAU + 0.3, c = [Math.cos(a), Math.sin(a)];
    s.limb([c[0] * r * 1.1, 0.05, c[1] * r * 1.1], [c[0] * r * 0.1, 0.12, c[1] * r * 0.1], 0.05, 0.045, [0.08, 0.045, 0.025], 6);
    const b = a + 0.5, fx = Math.cos(b) * r * 0.62, fz = Math.sin(b) * r * 0.62, fh = h * (0.24 + rand() * 0.16);
    o.lit.limb([fx, 0.04, fz], [fx * 1.12, fh, fz * 1.12], r * 0.17, 0.004, ORANGE, 6); o.lit.limb([fx * 1.05, 0.04, fz * 1.05], [fx * 1.12, fh * 0.6, fz * 1.12], r * 0.1, 0.004, [1, 0.72, 0.16], 6);
  }
  o.halos.push([0, h * 0.18, r * 0.9, [0.5, 0.17, 0.02]], [0, y1 + 0.12, 0, [0.05, 0.3, 0.04]]);
  return o;
}

// Altura por defecto y dibujo de cada pieza. Una nueva va también en OBJECT_SIZE (layout.js), en objectName
// (escenario.html) y en OBJECT_KINDS de cloud/rkbx_cloud/mixlight_stages.py.
export const SEASONAL = {
  xmastree: [7, (w, d, h, n) => xmastree(w, h, n)], gift: [0.5, gift], snowman: [1.7, (w, d, h, n) => snowman(w, h, n)],
  candycane: [2.2, (w, d, h) => candycane(w, h)], stall: [2.9, stall], sleigh: [1.4, sleigh], reindeer: [1.8, (w, d, h) => reindeer(w, d, h)],
  santa: [1.85, (w, d, h) => santa(w, h)], bulbs: [3.4, (w, d, h) => bulbs(w, h)],
  house: [7.6, house], pumpkin: [0.55, (w, d, h, n) => pumpkin(w, h, n)], tomb: [1.1, tomb], ghost: [1.7, (w, d, h, n) => ghost(w, h, n)],
  skeleton: [1.8, (w, d, h) => skeleton(w, h)], deadtree: [5.5, (w, d, h, n) => { const o = piece(); deadTree(o.solid, w, h, n); return o; }],
  fence: [1.2, (w, d, h, n) => fence(w, h, n)], cobweb: [1.2, (w, d, h, n) => cobweb(w, h, n)], cauldron: [0.95, (w, d, h, n) => cauldron(w, h, n)],
};

let flakeTex = null;
function flakeMap() {                                   // copo: disco blanco de borde suave
  if (!flakeTex) {
    const n = 32, data = new Uint8Array(n * n * 4).fill(255);
    for (let y = 0; y < n; y++) for (let x = 0; x < n; x++) data[(y * n + x) * 4 + 3] = 255 * Math.min(1, Math.max(0, 1 - Math.hypot((x + 0.5) / n * 2 - 1, (y + 0.5) / n * 2 - 1)) / 0.55);
    flakeTex = new THREE.DataTexture(data, n, n); flakeTex.magFilter = flakeTex.minFilter = THREE.LinearFilter;
    flakeTex.needsUpdate = true; flakeTex.userData.shared = true;
  }
  return flakeTex;
}
let glowTex = null;
function glowMap() {
  if (!glowTex) {
    const n = 64, data = new Uint8Array(n * n * 4);
    for (let y = 0; y < n; y++) for (let x = 0; x < n; x++) {
      const v = Math.max(0, 1 - Math.hypot((x + 0.5) / n * 2 - 1, (y + 0.5) / n * 2 - 1)), i = (y * n + x) * 4;
      data[i] = data[i + 1] = data[i + 2] = 255; data[i + 3] = 255 * v * v;
    }
    glowTex = new THREE.DataTexture(data, n, n); glowTex.magFilter = glowTex.minFilter = THREE.LinearFilter;
    glowTex.needsUpdate = true; glowTex.userData.shared = true;
  }
  return glowTex;
}
const made = new Map();                                // arrastrar redibuja todo: cada pieza se calcula una vez
export function seasonalGroup(o, w, d, h, index, spill) {
  const key = `${o.kind}|${w}|${d}|${h}|${index}`, grp = new THREE.Group();
  if (!made.has(key)) {
    if (made.size > 200) made.clear();
    const p = SEASONAL[o.kind][1](w, d, h, index);
    made.set(key, { solid: p.solid.geometry(), lit: p.lit.geometry(), halos: p.halos, halo: p.halo });
  }
  const p = made.get(key);
  const mesh = (geo, m) => { if (geo.attributes.position.count) { const q = new THREE.Mesh(geo.clone(), m); q.castShadow = true; grp.add(q); return q; } m.dispose(); return null; };
  const lambert = new THREE.MeshLambertMaterial({ vertexColors: true, side: THREE.DoubleSide, flatShading: !HD }), body = mesh(p.solid, lambert);
  if (body) { body.receiveShadow = true; spill(lambert); }
  mesh(p.lit, new THREE.MeshBasicMaterial({ vertexColors: true, side: THREE.DoubleSide }));
  if (p.halos.length) {
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.Float32BufferAttribute(p.halos.flatMap(([x, y, z]) => [x, y, z]), 3));
    g.setAttribute("color", new THREE.Float32BufferAttribute(p.halos.flatMap((q) => q[3]), 3));
    const pts = new THREE.Points(g, new THREE.PointsMaterial({ size: p.halo, map: glowMap(), vertexColors: true, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending }));
    pts.raycast = () => {}; grp.add(pts);              // el resplandor no se puede pinchar
  }
  if (o.kind === "ghost") {                            // flota en su sitio (sin sombra: se quedaría quieta)
    grp.traverse((m) => { m.castShadow = false; });
    grp.userData.tick = (now) => {
      const t = now / 1000 + index * 1.7;
      grp.position.set(Math.sin(t * 0.6) * 0.3, 0.22 + Math.sin(t * 1.3) * 0.22, Math.cos(t * 0.5) * 0.2);
      grp.rotation.set(0, Math.sin(t * 0.45) * 0.4, Math.sin(t * 0.8) * 0.1);
    };
  }
  return grp;
}

// --- ambiente: cielo, suelo, bosque y lo que se mueve en el aire --------------------------------------
// sky: color arriba y lo que suma hacia el horizonte. forest(k, w, h) → geometría de un árbol del fondo.
export const LOOKS = {
  snow: { sky: [[0.005, 0.009, 0.026], [0.03, 0.042, 0.085]], moon: { color: 0xe6ecf7, size: 3.2, at: [-46, 40, -88] },
          ground: { base: "#363d4b", mark: (r) => `rgba(${84 + r() * 50},${96 + r() * 50},${122 + r() * 50},.3)` },
          forest: (k, w, h) => snowyPine(w, h, k), air: snowfall },
  halloween: { sky: [[0.012, 0.004, 0.028], [0.13, 0.035, 0.075]], moon: { color: 0xf0a04a, size: 10, at: [64, 40, -78] },
               ground: { base: "#120f0d", mark: (r) => `rgba(${34 + r() * 30},${26 + r() * 20},${14 + r() * 14},.6)` },
               forest: (k, w, h) => { const s = new Soup(); deadTree(s, w * 1.3, h, k, 4); return s.geometry(); }, air: haunted },
};
function snowfall(W, D) {                               // nevada: copos pequeños por todas partes y otros grandes, más rápidos
  const grp = new THREE.Group(), rand = rng(131), top = 17, box = [W + 30, D + 34];
  const layers = [[2600, 0.15, 0.7], [700, 0.3, 1.15]].map(([n, size, speed]) => {
    const at = Array.from({ length: n }, () => [(rand() - 0.5) * box[0], rand() * top, (rand() - 0.5) * box[1], speed * (0.75 + rand() * 0.6), rand() * TAU]);
    const g = new THREE.BufferGeometry(), pos = new THREE.Float32BufferAttribute(new Float32Array(n * 3), 3);
    g.setAttribute("position", pos);
    const mat = new THREE.PointsMaterial({ size, map: flakeMap(), color: 0xeef3fb, transparent: true, opacity: 0.9, depthWrite: false });
    mat.onBeforeCompile = (sh) => {                    // un copo pegado a la cámara no puede tapar la escena
      sh.vertexShader = sh.vertexShader.replace("#include <logdepthbuf_vertex>", "gl_PointSize = min(gl_PointSize, scale * 0.045);\n#include <logdepthbuf_vertex>");
    };
    const pts = new THREE.Points(g, mat);
    pts.frustumCulled = false; pts.raycast = () => {}; grp.add(pts);
    return [at, pos];
  });
  grp.userData.tick = (now) => {
    const t = now / 1000;
    for (const [at, pos] of layers) {
      at.forEach(([x, y, z, v, a], i) => pos.setXYZ(i, x + Math.sin(t * 0.7 + a) * 0.4, (((y - t * v) % top) + top) % top, z + Math.cos(t * 0.5 + a) * 0.35));
      pos.needsUpdate = true;
    }
  };
  return grp;
}
function haunted(W, D) {                                // fantasmas que cruzan por delante de la casa, y los murciélagos
  const grp = new THREE.Group(), rand = rng(149);
  grp.add(bats(W));
  const flying = Array.from({ length: 5 }, (_, i) => {
    const h = 1.5 + rand() * 0.7, m = new THREE.MeshBasicMaterial({ vertexColors: true, side: THREE.DoubleSide, transparent: true });
    const q = new THREE.Mesh(ghost(h * 0.62, h, 40 + i).lit.geometry(), m);
    q.raycast = () => {}; grp.add(q);
    return { q, m, a: i / 5 * TAU, v: 0.2 + rand() * 0.1, x: W * (0.36 + rand() * 0.12), y: 4.2 + rand() * 1.6, z: D * (0.04 + rand() * 0.16) };
  });
  grp.userData.tick = (now) => {
    const t = now / 1000;
    for (const { q, m, a, v, x, y, z } of flying) {      // un ocho tumbado; se inclinan hacia donde van
      const p = a + t * v, vx = Math.cos(p);
      q.position.set(Math.sin(p) * x, y + Math.sin(t * 1.1 + a * 3) * 0.45, z + Math.sin(p * 2) * D * 0.13);
      q.rotation.set(0.12, vx * 0.75, -vx * 0.28);
      m.opacity = 0.62 + 0.3 * Math.sin(t * 0.6 + a * 2);
    }
  };
  return grp;
}
function bats(W) {                                     // bandada dando vueltas por encima del escenario
  const rand = rng(137), n = 16;
  const at = Array.from({ length: n }, () => ({ r: W * (0.16 + rand() * 0.36), y: 6.5 + rand() * 4.5, a: rand() * TAU, v: (0.16 + rand() * 0.16) * (rand() < 0.8 ? 1 : -1), s: 0.4 + rand() * 0.3, f: 9 + rand() * 5 }));
  const g = new THREE.BufferGeometry(), per = 8, pos = new THREE.Float32BufferAttribute(new Float32Array(n * per * 9), 3);
  g.setAttribute("position", pos);
  const m = new THREE.Mesh(g, new THREE.MeshBasicMaterial({ color: 0x07050a, side: THREE.DoubleSide }));
  m.frustumCulled = false; m.raycast = () => {};
  m.userData.tick = (now) => {
    const t = now / 1000;
    let i = 0;
    for (const b of at) {
      const a = b.a + t * b.v, dir = Math.sign(b.v), cx = Math.cos(a) * b.r, cz = Math.sin(a) * b.r * 0.4 - W * 0.2, cy = b.y + Math.sin(t * 0.9 + b.a) * 0.6;
      const fx = -Math.sin(a) * dir, fz = Math.cos(a) * dir, up = 0.12 + Math.sin(t * b.f + b.a) * 0.3;
      const p = (side, fwd, y) => pos.setXYZ(i++, cx + (fx * fwd - fz * side) * b.s, cy + y * b.s, cz + (fz * fwd + fx * side) * b.s);
      for (const sx of [-1, 1]) {                       // ala: hombro, codo y punta, con el borde de detrás recortado
        p(0, 0.25, 0); p(sx * 0.6, 0.38, up); p(sx * 0.42, -0.22, up * 0.6);
        p(0, 0.25, 0); p(sx * 0.42, -0.22, up * 0.6); p(0, -0.3, 0);
        p(sx * 0.6, 0.38, up); p(sx * 1.2, 0.02, up * 1.3); p(sx * 0.42, -0.22, up * 0.6);
        p(sx * 0.02, 0.25, 0); p(sx * 0.1, 0.5, 0.16); p(sx * 0.13, 0.25, 0.02);
      }
    }
    pos.needsUpdate = true;
  };
  return m;
}
