// Mixlight — decorado de los escenarios de ejemplo (solo dibujo, no afecta a los efectos).
//
// Objetos de `layout.objects` con estos tipos (los usa la web de demostración; la app del PC solo
// guarda cabina y altavoces). Todos llevan x, y, angle, width_m, depth_m, height_m y z (altura de la base):
//   platform  planta alta con columnas y barandilla (o tarima maciza si mide menos de 1,5 m)
//   stairs    escalera: sube desde su frontal (+Z) hacia atrás, hasta height_m
//   truss     pórtico de focos: dos torres y una viga
//   tree · pine · plant   árbol de hoja, pino y mata
//   shelf     estantería con libros, discos y cajas (de frente hacia +Z)
//   bed       cama individual (cabecero detrás, -Z)
//   stack     torre de altavoces de rave: bafles de distintos tamaños apilados, de frente hacia +Z
//   net       red de camuflaje con hojas: tapa la cabina y deja ver desde dentro
//   totem     figura pintada con sombrero de seta y alas, para encima de las torres
//   poster    lámina colgada (z = altura del borde de abajo), de frente hacia +Z
// `stage.look: "outdoor"` = al aire libre (hierba, cielo, bosque); `stage.height_m` = alto de las paredes.

import * as THREE from "three";
import { objectCorners, objectSize } from "./layout.js";

const AMBER = 0xf0632f;
const HEIGHT = { platform: 3, stairs: 3, truss: 5, tree: 5, pine: 7, plant: 0.8, shelf: 1.8, bed: 0.9, poster: 0.9, stack: 3.5, net: 1.3, totem: 4 };
export const isScenery = (o) => o.kind in HEIGHT;
export const isFixed = (o) => o.kind === "platform" || o.kind === "stairs";     // no se arrastran: taparían la sala
export const sceneryHeight = (o) => Number(o.height_m) || HEIGHT[o.kind];
const baseZ = (o) => Number(o.z) || 0;

function rng(seed) {                                   // al azar, pero siempre igual para cada objeto
  let a = (seed * 2654435761) >>> 0;
  return () => { a = (a + 0x6d2b79f5) >>> 0; let t = Math.imul(a ^ (a >>> 15), 1 | a); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
}

// Junta triángulos con color por cara en una sola geometría (un objeto = una llamada de dibujo).
class Soup {
  constructor() { this.pos = []; this.col = []; }
  tri(a, b, c, rgb) { this.pos.push(...a, ...b, ...c); for (let i = 0; i < 3; i++) this.col.push(...rgb); }
  quad(a, b, c, d, rgb) { this.tri(a, b, c, rgb); this.tri(a, c, d, rgb); }
  add(geo, shade) {
    const g = geo.index ? geo.toNonIndexed() : geo, p = g.attributes.position;
    const v = (i) => [p.getX(i), p.getY(i), p.getZ(i)];
    for (let i = 0; i < p.count; i += 3) {
      const a = v(i), b = v(i + 1), c = v(i + 2);
      const n = new THREE.Vector3(...b).sub(new THREE.Vector3(...a)).cross(new THREE.Vector3(...c).sub(new THREE.Vector3(...a))).normalize();
      this.tri(a, b, c, shade(n, (a[1] + b[1] + c[1]) / 3));
    }
    g.dispose(); if (g !== geo) geo.dispose();
  }
  box(w, h, d, x, y, z, rgb) {                         // caras con algo de sombra: arriba claro, lados oscuros
    this.add(new THREE.BoxGeometry(w, h, d).translate(x, y, z), (n) => {
      const k = n.y > 0.5 ? 1.35 : n.y < -0.5 ? 0.5 : Math.abs(n.z) > 0.5 ? 1 : 0.75;
      return rgb.map((c) => c * k);
    });
  }
  bar(p, q, r, rgb) {
    const a = new THREE.Vector3(...p), b = new THREE.Vector3(...q), len = a.distanceTo(b);
    const g = new THREE.CylinderGeometry(r, r, len, 5, 1, true);
    g.applyQuaternion(new THREE.Quaternion().setFromUnitVectors(new THREE.Vector3(0, 1, 0), b.clone().sub(a).normalize()));
    g.translate((a.x + b.x) / 2, (a.y + b.y) / 2, (a.z + b.z) / 2);
    this.add(g, (n) => rgb.map((c) => c * (0.8 + 0.4 * Math.max(0, n.y))));
  }
  geometry() {
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.Float32BufferAttribute(this.pos, 3));
    g.setAttribute("color", new THREE.Float32BufferAttribute(this.col, 3));
    return g;
  }
}

// --- vegetación ----------------------------------------------------------------------------------
function blob(soup, r, cx, cy, cz, rand, rgb) {
  const g = new THREE.IcosahedronGeometry(1, 2), p = g.attributes.position, k = rand() * 9;
  for (let i = 0; i < p.count; i++) {                  // mismo bulto en los vértices que coinciden
    const x = p.getX(i), y = p.getY(i), z = p.getZ(i);
    const f = r * (1 + 0.16 * Math.sin(x * 5 + k) * Math.cos(z * 6 - k) + 0.1 * Math.sin(y * 9 + k * 2));
    p.setXYZ(i, cx + x * f, cy + y * f * 0.82, cz + z * f);
  }
  soup.add(g, (n) => { const s = 0.45 + 0.55 * (n.y * 0.5 + 0.5) + (rand() - 0.5) * 0.28; return rgb.map((c) => c * s); });
}
function treeGeometry(w, h, seed) {
  const rand = rng(seed + 11), s = new Soup(), bark = [0.075, 0.05, 0.032], r = w / 2, th = h * 0.5;
  s.add(new THREE.CylinderGeometry(0.1 + h * 0.012, 0.17 + h * 0.018, th, 8).translate(0, th / 2, 0), (n) => bark.map((c) => c * (0.7 + 0.5 * (n.x * 0.5 + 0.5))));
  for (let i = 0; i < 4; i++) {
    const a = i * 1.57 + rand(), l = r * 0.55;
    s.bar([0, th * 0.86, 0], [Math.cos(a) * l, th * 1.2, Math.sin(a) * l], 0.05, bark);
  }
  const green = [0.035 + rand() * 0.03, 0.115 + rand() * 0.04, 0.035];
  blob(s, r * 0.62, 0, h - r * 0.55, 0, rand, green);
  const n = 6;
  for (let i = 0; i < n; i++) {
    const a = (i / n) * Math.PI * 2 + rand() * 0.6, q = r * (0.42 + rand() * 0.14);
    blob(s, r * (0.4 + rand() * 0.14), Math.cos(a) * q, h * (0.58 + rand() * 0.14), Math.sin(a) * q, rand, green);
  }
  return s.geometry();
}
function pineGeometry(w, h, seed) {
  const rand = rng(seed + 23), s = new Soup(), n = 6, green = [0.02, 0.075 + rand() * 0.025, 0.045];
  s.add(new THREE.CylinderGeometry(0.06, 0.16, h * 0.35, 7).translate(0, h * 0.175, 0), () => [0.06, 0.042, 0.03]);
  for (let i = 0; i < n; i++) {
    const t = i / n, r = (w / 2) * (1 - t * 0.82), hh = h * 0.3;
    const g = new THREE.ConeGeometry(r, hh, 11, 1, true).rotateY(rand() * 3).translate(0, h * (0.16 + t * 0.7) + hh / 2, 0);
    s.add(g, () => { const k = 0.6 + t * 0.5 + (rand() - 0.5) * 0.3; return green.map((c) => c * k); });
  }
  return s.geometry();
}
function plantGeometry(w, h, seed) {
  const rand = rng(seed + 37), s = new Soup(), n = 16;
  for (let i = 0; i < n; i++) {                        // hojas largas que se curvan hacia fuera
    const a = (i / n) * Math.PI * 2 + rand() * 0.5, len = (w / 2) * (0.6 + rand() * 0.45), top = h * (0.55 + rand() * 0.45), wd = 0.035 + w * 0.045;
    const dx = Math.cos(a), dz = Math.sin(a), px = -dz * wd, pz = dx * wd, rgb = [0.05 + rand() * 0.03, 0.15 + rand() * 0.07, 0.05];
    const p = [[0.03, 0, 0.4], [0.4, top * 0.8, 1], [0.75, top, 0.8], [1, top * 0.72, 0.02]].map(([t, y, k]) =>
      [[dx * len * t + px * k, y, dz * len * t + pz * k], [dx * len * t - px * k, y, dz * len * t - pz * k]]);
    for (let j = 0; j < 3; j++) s.quad(p[j][0], p[j][1], p[j + 1][1], p[j + 1][0], rgb.map((c) => c * (0.55 + j * 0.25)));
  }
  return s.geometry();
}

// --- estructura ------------------------------------------------------------------------------------
const inside = (o, x, y, st, pad) => {                 // ¿cae el punto (metros) dentro de la planta de o?
  const [w, d] = objectSize(o), a = (Number(o.angle) || 0) * Math.PI / 180, dx = x - o.x * st[0], dy = y - o.y * st[1];
  return Math.abs(Math.cos(a) * dx + Math.sin(a) * dy) <= w / 2 + pad && Math.abs(-Math.sin(a) * dx + Math.cos(a) * dy) <= d / 2 + pad;
};
function platform(o, w, d, h, objects, st) {
  const s = new Soup(), glass = new Soup(), dark = [0.028, 0.027, 0.034], steel = [0.09, 0.09, 0.105];
  if (h < 1.5) { s.box(w, h, d, 0, h / 2, 0, dark); return [s, null]; }
  s.box(w, 0.28, d, 0, h - 0.14, 0, dark);
  // barandilla: en todo el borde menos contra la pared, junto a otra planta o donde llega una escalera
  const c = objectCorners(o, st), local = [[-w / 2, -d / 2], [w / 2, -d / 2], [w / 2, d / 2], [-w / 2, d / 2]], top = baseZ(o) + h;
  const others = objects.filter((q) => q !== o && (q.kind === "platform" || q.kind === "stairs") && Math.abs(baseZ(q) + sceneryHeight(q) - top) < 0.3);
  for (let e = 0; e < 4; e++) {
    const [p, q] = [c[e], c[(e + 1) % 4]], [lp, lq] = [local[e], local[(e + 1) % 4]];
    const len = Math.hypot(q[0] - p[0], q[1] - p[1]), n = Math.max(1, Math.round(len / 0.25));
    const out = [(q[1] - p[1]) / len * 0.12, -(q[0] - p[0]) / len * 0.12];
    const open = Array.from({ length: n }, (_, k) => {
      const t = (k + 0.5) / n, x = p[0] + (q[0] - p[0]) * t + out[0], y = p[1] + (q[1] - p[1]) * t + out[1];
      return x < 0.1 || y < 0.1 || x > st[0] - 0.1 || y > st[1] - 0.1 || others.some((z) => inside(z, x, y, st, 0.02));
    });
    const at = (k) => [lp[0] + (lq[0] - lp[0]) * k / n, lp[1] + (lq[1] - lp[1]) * k / n];
    for (let k = 0; k < n;) {
      if (open[k]) { k++; continue; }
      let j = k; while (j < n && !open[j]) j++;
      const a = at(k), b = at(j);
      s.bar([a[0], h + 1, a[1]], [b[0], h + 1, b[1]], 0.025, steel);
      const posts = Math.max(1, Math.round((j - k) / 5));
      for (let m = 0; m <= posts; m++) { const r = at(k + (j - k) * m / posts); s.bar([r[0], h, r[1]], [r[0], h + 1, r[1]], 0.016, steel); }
      glass.quad([a[0], h + 0.08, a[1]], [b[0], h + 0.08, b[1]], [b[0], h + 0.92, b[1]], [a[0], h + 0.92, a[1]], [0.35, 0.42, 0.5]);
      k = j;
    }
  }
  // columnas cada ~5 m por el borde
  const nx = Math.max(1, Math.round(w / 5)), nz = Math.max(1, Math.round(d / 5)), ix = w / 2 - 0.2, iz = d / 2 - 0.2;
  for (let i = 0; i <= nx; i++) for (let k = 0; k <= nz; k++) if (!(i % nx) || !(k % nz)) s.box(0.22, h - 0.28, 0.22, -ix + 2 * ix * i / nx, (h - 0.28) / 2, -iz + 2 * iz * k / nz, [0.04, 0.04, 0.048]);
  return [s, glass];
}
function stairs(w, d, h) {
  const s = new Soup(), n = Math.max(2, Math.round(h / 0.18)), run = d / n, rise = h / n, steel = [0.09, 0.09, 0.105];
  for (let i = 0; i < n; i++) {
    const z = d / 2 - run * (i + 0.5), y = rise * (i + 1);
    s.box(w, 0.06, run + 0.03, 0, y - 0.03, z, [0.05, 0.05, 0.06]);
    s.box(w, rise, 0.02, 0, y - rise / 2, z + run / 2, [0.022, 0.022, 0.028]);
    s.box(w * 0.96, 0.018, 0.012, 0, y - 0.012, z + run / 2 + 0.018, [0.5, 0.2, 0.09]);     // canto del escalón
  }
  for (const sx of [-1, 1]) {
    const x = sx * (w / 2 + 0.03);
    s.quad([x, 0, d / 2], [x, rise, d / 2], [x, h, -d / 2], [x, h - 0.35, -d / 2], [0.035, 0.035, 0.042]);
    if (h < 1.5) continue;
    s.bar([x, rise + 0.95, d / 2], [x, h + 1, -d / 2], 0.025, steel);
    const posts = Math.max(1, Math.round(d / 1.1));
    for (let m = 0; m <= posts; m++) { const t = m / posts, y = rise + (h - rise) * t; s.bar([x, y, d / 2 - d * t], [x, y + 0.95, d / 2 - d * t], 0.016, steel); }
  }
  return s;
}
function truss(w, h) {
  const s = new Soup(), c = [0.12, 0.12, 0.135], g = 0.15;
  const run = (p, q, u, v) => {                        // cuatro tubos y sus diagonales entre p y q
    const at = (t, a, b) => [0, 1, 2].map((i) => p[i] + (q[i] - p[i]) * t + u[i] * a * g + v[i] * b * g);
    for (const a of [-1, 1]) for (const b of [-1, 1]) s.bar(at(0, a, b), at(1, a, b), 0.022, c);
    const n = Math.max(2, Math.round(Math.hypot(...p.map((x, i) => q[i] - x)) / 0.45));
    for (let k = 0; k < n; k++) for (const b of [-1, 1]) s.bar(at(k / n, k % 2 ? 1 : -1, b), at((k + 1) / n, k % 2 ? -1 : 1, b), 0.011, c);
  };
  for (const sx of [-1, 1]) {
    run([sx * w / 2, 0, 0], [sx * w / 2, h, 0], [1, 0, 0], [0, 0, 1]);
    s.box(0.7, 0.08, 0.7, sx * w / 2, 0.04, 0, [0.06, 0.06, 0.07]);
  }
  run([-w / 2, h, 0], [w / 2, h, 0], [0, 1, 0], [0, 0, 1]);
  return s;
}

function shelf(w, d, h, seed) {
  const s = new Soup(), wood = [0.11, 0.08, 0.06], rand = rng(seed + 11), t = 0.025, n = Math.max(3, Math.round(h / 0.38));
  for (const sx of [-1, 1]) s.box(t, h, d, sx * (w / 2 - t / 2), h / 2, 0, wood);
  s.box(w, h, 0.01, 0, h / 2, -d / 2 + 0.005, wood.map((c) => c * 0.6));
  for (let k = 0; k <= n; k++) s.box(w - 2 * t, t, d, 0, t / 2 + k * (h - t) / n, 0, wood);
  const tones = [[0.35, 0.08, 0.07], [0.08, 0.15, 0.3], [0.25, 0.22, 0.12], [0.06, 0.06, 0.07], [0.3, 0.27, 0.24], [0.1, 0.22, 0.14]];
  for (let k = 0; k < n; k++) {                        // en cada balda: libros, discos de vinilo de canto o una caja
    const y0 = t + k * (h - t) / n, room = (h - t) / n - t - 0.02;
    let x = -w / 2 + t + 0.01;
    while (x < w / 2 - t - 0.05) {
      const kind = rand();
      if (kind < 0.55) {                               // libro
        const bw = 0.02 + rand() * 0.03, bh = room * (0.6 + rand() * 0.35);
        s.box(bw, bh, d * 0.75, x + bw / 2, y0 + bh / 2, 0.01, tones[Math.floor(rand() * tones.length)]); x += bw + 0.003;
      } else if (kind < 0.8) {                         // fila de vinilos
        const run = 0.12 + rand() * 0.12, bh = Math.min(room, 0.31);
        for (let v = 0; v < run / 0.006; v++) s.box(0.004, bh, Math.min(d * 0.9, 0.31), x + v * 0.006, y0 + bh / 2, 0, v % 3 ? [0.04, 0.04, 0.045] : tones[(v + k) % tones.length]);
        x += run + 0.02;
      } else {                                         // caja
        const bw = 0.12 + rand() * 0.1, bh = room * (0.4 + rand() * 0.3);
        s.box(bw, bh, d * 0.7, x + bw / 2, y0 + bh / 2, 0, tones[Math.floor(rand() * tones.length)].map((c) => c * 0.7)); x += bw + 0.02;
      }
    }
  }
  return s;
}
function bed(w, d, h, seed) {                          // cama individual: cabecero en -Z
  const s = new Soup(), rand = rng(seed + 5), frame = [0.1, 0.075, 0.055];
  const duvet = [[0.08, 0.12, 0.28], [0.22, 0.06, 0.08], [0.06, 0.16, 0.12]][Math.floor(rand() * 3)];
  s.box(w, 0.28, d, 0, 0.14, 0, frame);                                       // somier
  s.box(w * 0.96, 0.16, d * 0.97, 0, 0.36, 0.005, [0.26, 0.26, 0.28]);        // colchón
  s.box(w * 0.98, 0.05, d * 0.68, 0, 0.465, d * 0.16, duvet);                 // edredón
  s.box(w * 0.99, 0.2, d * 0.1, 0, 0.36, d * 0.49, duvet.map((c) => c * 0.8)); // cae por los pies
  s.box(w * 0.6, 0.1, 0.32, 0, 0.49, -d / 2 + 0.25, [0.42, 0.42, 0.44]);      // almohada
  s.box(w, h, 0.05, 0, h / 2, -d / 2 + 0.025, frame);                         // cabecero
  return s;
}
function poster(w, h, seed) {                          // lámina en la pared: marco y bloques de color
  const s = new Soup(), rand = rng(seed + 23);
  const pal = [[0.85, 0.2, 0.35], [0.15, 0.55, 0.85], [0.95, 0.75, 0.15], [0.55, 0.25, 0.8], [0.1, 0.75, 0.55], [0.95, 0.45, 0.2]];
  s.box(w, h, 0.01, 0, h / 2, 0.005, [0.02, 0.02, 0.025]);
  const bg = pal[Math.floor(rand() * pal.length)].map((c) => c * 0.35);
  s.box(w * 0.92, h * 0.94, 0.004, 0, h / 2, 0.012, bg);
  for (let k = 0; k < 5; k++) {
    const bw = w * (0.2 + rand() * 0.5), bh = h * (0.08 + rand() * 0.3);
    s.box(bw, bh, 0.003, (rand() - 0.5) * (w * 0.92 - bw), h * 0.1 + bh / 2 + rand() * (h * 0.8 - bh), 0.016 + k * 0.001, pal[Math.floor(rand() * pal.length)]);
  }
  s.box(w * 0.7, h * 0.05, 0.003, 0, h * 0.9, 0.022, [0.9, 0.9, 0.9]);     // título
  return s;
}

// --- sound system de rave ---------------------------------------------------------------------------
const flat = (rgb) => () => rgb;
const disc = (s, r, x, y, z, rgb) => s.add(new THREE.CircleGeometry(r, 18).translate(x, y, z), flat(rgb));
function cone(s, r, x, y, z) {
  disc(s, r, x, y, z, [0.16, 0.16, 0.175]); disc(s, r * 0.88, x, y, z + 0.004, [0.035, 0.035, 0.042]);
  disc(s, r * 0.34, x, y, z + 0.008, [0.13, 0.13, 0.145]);
}
function stack(w, d, h, seed) {
  const s = new Soup(), rand = rng(seed + 41), f = d / 2;
  const wood = [0.27, 0.165, 0.08], pale = [0.36, 0.35, 0.32], black = [0.05, 0.05, 0.058], dark = [0.012, 0.012, 0.015];
  const rows = h < 1.6 ? [h] : [1.0, 0.95], left = h - (h < 1.6 ? h : 1.95);
  if (left > 0) { const n = Math.max(1, Math.round(left / 0.8)); for (let i = 0; i < n; i++) rows.push(left / n); }
  let y = 0;
  rows.forEach((rh, k) => {
    const sub = k < 2, n = Math.max(1, Math.round(w / (sub ? 1.05 : k === rows.length - 1 ? 0.62 : 0.8))), cw = w / n;
    const tone = sub ? (rand() < 0.5 ? wood : pale) : rand() < 0.65 ? black : wood;
    for (let i = 0; i < n; i++) {
      const x = -w / 2 + cw * (i + 0.5), cy = y + rh / 2, bw = cw - 0.03, bh = rh - 0.03, back = rand() * 0.08;
      const z = f - back, shade = 0.8 + rand() * 0.4, rgb = (sub && rand() < 0.25 ? black : tone).map((c) => c * shade);
      s.box(bw, bh, d - back, x, cy, -back / 2, rgb);
      const plate = (pw, ph, px, py, c) => s.box(pw, ph, 0.012, px, py, z + 0.004, c);
      if (sub) {                                       // graves de bocina: boca oscura, cono y tabique
        plate(bw * 0.86, bh * 0.84, x, cy, dark);
        cone(s, Math.min(bw, bh) * 0.29, x, cy + bh * 0.09, z + 0.014);
        for (const sx of [-1, 1]) s.box(0.035, bh * 0.84, 0.05, x + sx * bw * 0.3, cy, z + 0.012, rgb.map((c) => c * 0.75));
        s.box(bw * 0.86, 0.035, 0.05, x, cy - bh * 0.27, z + 0.012, rgb.map((c) => c * 0.75));
      } else if (k === rows.length - 1) {              // agudos: dos bocinas anchas
        for (const sy of [-1, 1]) { plate(bw * 0.8, bh * 0.32, x, cy + sy * bh * 0.22, dark); plate(bw * 0.22, bh * 0.14, x, cy + sy * bh * 0.22, [0.2, 0.2, 0.22]); }
      } else {                                         // medios: dos conos
        for (const sy of [-1, 1]) cone(s, Math.min(bw * 0.4, bh * 0.21), x, cy + sy * bh * 0.235, z + 0.006);
      }
    }
    y += rh;
  });
  return s;
}
function net(w, h, seed) {
  const s = new Soup(), rand = rng(seed + 53), nx = Math.round(w / 0.17), ny = Math.round(h / 0.17), cord = [0.06, 0.075, 0.045];
  const p = Array.from({ length: ny + 1 }, (_, j) => Array.from({ length: nx + 1 }, (_, i) =>
    [-w / 2 + w * i / nx + (rand() - 0.5) * 0.05, h * j / ny + (j && j < ny ? (rand() - 0.5) * 0.05 : 0), Math.sin(i * 0.7) * 0.05]));
  for (let j = 0; j <= ny; j++) for (let i = 0; i <= nx; i++) {
    if (i < nx) s.bar(p[j][i], p[j][i + 1], 0.007, cord);
    if (j < ny) s.bar(p[j][i], p[j + 1][i], 0.007, cord);
    if (i < nx && j < ny && rand() < 0.42) {           // retales de tela
      const [x, y, z] = p[j][i], q = 0.13 + rand() * 0.1, c = [[0.06, 0.13, 0.04], [0.13, 0.11, 0.05], [0.035, 0.07, 0.03]][Math.floor(rand() * 3)];
      s.quad([x, y, z + 0.02], [x + q, y + q * 0.3, z + 0.04], [x + q * 0.8, y + q, z + 0.02], [x - q * 0.2, y + q * 0.75, z + 0.05], c);
    }
  }
  return s;
}
function totem(w, h) {                                 // tablero pintado: cara, sombrero de seta y alas de plumas
  const s = new Soup();
  let layer = 0;
  const poly = (pts, rgb) => {                         // polígono convexo, cada uno un poco por delante del anterior
    const z = 0.03 + layer++ * 0.004;
    for (let i = 1; i < pts.length - 1; i++) s.tri([pts[0][0], pts[0][1] * h, z], [pts[i][0], pts[i][1] * h, z], [pts[i + 1][0], pts[i + 1][1] * h, z], rgb);
  };
  const both = (pts, rgb) => { poly(pts, rgb); poly(pts.map(([x, y]) => [-x, y]), rgb); };
  const oval = (x, y, rx, ry, rgb, from = 0, to = 1) => poly(Array.from({ length: 21 }, (_, i) => { const a = (from + (to - from) * i / 20) * Math.PI * 2; return [x + Math.cos(a) * rx, y + Math.sin(a) * ry]; }), rgb);
  const pink = [0.8, 0.1, 0.4], orange = [0.85, 0.33, 0.06], violet = [0.34, 0.14, 0.72], teal = [0.05, 0.55, 0.55], lime = [0.42, 0.72, 0.1], cream = [0.85, 0.78, 0.62], ink = [0.02, 0.015, 0.03];
  for (let i = 0; i < 9; i++) {                        // plumas, de fuera adentro
    const t = i / 8, len = (w / 2) * (1 - t * 0.62), top = 0.72 - t * 0.3, c = i % 2 ? violet : teal;
    both([[0.35, top - 0.12], [len * 0.7, top - 0.02], [len, top + 0.07 - t * 0.1], [len * 0.72, top + 0.055], [0.35, top - 0.03]], c.map((v) => v * (0.75 + t * 0.35)));
  }
  poly([[-0.62, 0], [0.62, 0], [0.85, 0.3], [0.8, 0.62], [-0.8, 0.62], [-0.85, 0.3]], orange);
  poly([[-0.5, 0.02], [0.5, 0.02], [0.62, 0.2], [-0.62, 0.2]], violet);
  for (let i = -1; i <= 1; i++) poly([[i * 0.32 - 0.1, 0.05], [i * 0.32, 0.015], [i * 0.32 + 0.1, 0.05], [i * 0.32, 0.17]], lime);
  oval(0, 0.3, 0.52, 0.075, ink);                      // boca con dientes
  for (let i = -2; i <= 2; i++) { poly([[i * 0.17 - 0.07, 0.355], [i * 0.17, 0.3], [i * 0.17 + 0.07, 0.355]], cream); }
  both([[0.09, 0.39], [0, 0.39], [0, 0.55], [0.05, 0.55]], pink);
  for (const sx of [-1, 1]) { oval(sx * 0.4, 0.5, 0.27, 0.075, cream); oval(sx * 0.4, 0.5, 0.17, 0.05, teal); oval(sx * 0.4, 0.5, 0.07, 0.03, ink); }
  oval(0, 0.63, 1.35, 0.3, pink, 0, 0.5);              // sombrero
  poly([[-1.35, 0.63], [1.35, 0.63], [1.05, 0.59], [-1.05, 0.59]], cream);
  for (const [x, y, r] of [[-0.75, 0.72, 0.17], [0, 0.82, 0.22], [0.72, 0.73, 0.18], [-0.3, 0.69, 0.1], [0.36, 0.68, 0.11]]) oval(x, y, r, r / h, cream);
  s.box(0.08, h * 0.9, 0.05, -0.5, h * 0.45, 0, [0.09, 0.07, 0.05]); s.box(0.08, h * 0.9, 0.05, 0.5, h * 0.45, 0, [0.09, 0.07, 0.05]);
  return s;
}

// Sombra de contacto: mancha oscura de borde suave en el suelo, justo debajo del objeto.
let blobTex = null;
export function contactShadow(w, d, opacity = 0.75) {
  if (!blobTex) {
    const n = 64, data = new Uint8Array(n * n * 4), edge = (v) => { const t = Math.min(1, Math.max(0, (1 - Math.abs(v)) / 0.5)); return t * t * (3 - 2 * t); };
    for (let y = 0; y < n; y++) for (let x = 0; x < n; x++) data[(y * n + x) * 4 + 3] = 255 * edge((x + 0.5) / n * 2 - 1) * edge((y + 0.5) / n * 2 - 1);
    blobTex = new THREE.DataTexture(data, n, n); blobTex.magFilter = blobTex.minFilter = THREE.LinearFilter;
    blobTex.needsUpdate = true; blobTex.userData.shared = true;
  }
  const pad = 0.35 + Math.min(w, d) * 0.15;
  const m = new THREE.Mesh(new THREE.PlaneGeometry(w + pad * 2, d + pad * 2), new THREE.MeshBasicMaterial({ map: blobTex, transparent: true, opacity, depthWrite: false }));
  m.rotation.x = -Math.PI / 2; m.position.y = 0.006; m.renderOrder = -1; m.raycast = () => {};
  return m;
}

const cache = new Map();                               // arrastrar redibuja todo: la vegetación no se recalcula
function cached(key, make) {
  if (!cache.has(key)) { if (cache.size > 200) cache.clear(); cache.set(key, make()); }
  return cache.get(key).clone();
}

// Objeto ya dibujado (en su origen). `spill(material)` = que se tiña con la luz de las tiras.
export function sceneryGroup(o, index, objects, st, chosen, spill) {
  const [w, d] = objectSize(o), h = sceneryHeight(o), grp = new THREE.Group();
  const mesh = (geo) => {
    const m = new THREE.MeshLambertMaterial({ vertexColors: true, side: THREE.DoubleSide, flatShading: true });
    const q = new THREE.Mesh(geo, m); q.castShadow = q.receiveShadow = true;
    spill(m); grp.add(q);
  };
  if (o.kind === "platform") {
    const [s, glass] = platform(o, w, d, h, objects, st);
    mesh(s.geometry());
    if (glass && glass.pos.length) grp.add(new THREE.Mesh(glass.geometry(), new THREE.MeshBasicMaterial({ vertexColors: true, transparent: true, opacity: 0.07, side: THREE.DoubleSide, depthWrite: false })));
    const e = new THREE.LineSegments(new THREE.EdgesGeometry(new THREE.BoxGeometry(w, h < 1.5 ? h : 0.28, d)), new THREE.LineBasicMaterial({ color: chosen ? AMBER : 0x34343c }));
    e.position.y = h < 1.5 ? h / 2 : h - 0.14; grp.add(e);
  } else if (o.kind === "stairs") mesh(stairs(w, d, h).geometry());
  else if (o.kind === "truss") mesh(truss(w, h).geometry());
  else if (o.kind === "shelf") mesh(cached(`shelf|${w}|${d}|${h}|${index}`, () => shelf(w, d, h, index).geometry()));
  else if (o.kind === "bed") mesh(cached(`bed|${w}|${d}|${h}|${index}`, () => bed(w, d, h, index).geometry()));
  else if (o.kind === "stack") mesh(cached(`stack|${w}|${d}|${h}|${index}`, () => stack(w, d, h, index).geometry()));
  else if (o.kind === "net") mesh(cached(`net|${w}|${h}|${index}`, () => net(w, h, index).geometry()));
  else if (o.kind === "totem") mesh(cached(`totem|${w}|${h}`, () => totem(w, h).geometry()));
  else if (o.kind === "poster") mesh(cached(`poster|${w}|${h}|${index}`, () => poster(w, h, index).geometry()));
  else {
    const make = { tree: treeGeometry, pine: pineGeometry, plant: plantGeometry }[o.kind];
    mesh(cached(`${o.kind}|${w}|${h}|${index}`, () => make(w, h, index)));
  }
  if (o.kind === "truss") for (const sx of [-1, 1]) { const c = contactShadow(0.7, 0.7); c.position.x = sx * w / 2; grp.add(c); }
  else if (o.kind === "tree" || o.kind === "pine") grp.add(contactShadow(w * 0.55, w * 0.55, 0.6));
  else if (!["poster", "net", "totem"].includes(o.kind) && !baseZ(o)) grp.add(contactShadow(w, d, o.kind === "platform" && h > 1.5 ? 0.45 : 0.75));
  if (chosen && o.kind !== "platform") {
    const r = Math.max(w, d) / 2 + 0.1, ring = new THREE.Mesh(new THREE.RingGeometry(r, r + 0.06, 40), new THREE.MeshBasicMaterial({ color: AMBER, side: THREE.DoubleSide }));
    ring.rotation.x = -Math.PI / 2; ring.position.y = 0.03; grp.add(ring);
  }
  return grp;
}

// --- al aire libre -----------------------------------------------------------------------------------
export function grassTexture() {
  const c = document.createElement("canvas"); c.width = c.height = 256;
  const g = c.getContext("2d"), rand = rng(5);
  g.fillStyle = "#0b130b"; g.fillRect(0, 0, 256, 256);
  for (let i = 0; i < 5200; i++) {
    g.strokeStyle = `rgba(${14 + rand() * 26},${30 + rand() * 38},${12 + rand() * 16},.6)`;
    const x = rand() * 256, y = rand() * 256; g.beginPath(); g.moveTo(x, y); g.lineTo(x + (rand() - 0.5) * 4, y - 2 - rand() * 5); g.stroke();
  }
  const t = new THREE.CanvasTexture(c); t.wrapS = t.wrapT = THREE.RepeatWrapping; t.colorSpace = THREE.SRGBColorSpace;
  return t;
}
// Cielo con estrellas y luna, y el bosque que rodea el claro (fuera de la zona de trabajo).
export function outdoorGroup(W, D, spill) {
  const grp = new THREE.Group(), rand = rng(77), R = 120;
  const dome = new THREE.SphereGeometry(R, 32, 16), p = dome.attributes.position, col = [];
  for (let i = 0; i < p.count; i++) { const t = Math.max(0, p.getY(i) / R), k = Math.pow(1 - t, 3); col.push(0.004 + 0.022 * k, 0.006 + 0.028 * k, 0.018 + 0.06 * k); }
  dome.setAttribute("color", new THREE.Float32BufferAttribute(col, 3));
  const sky = new THREE.Mesh(dome, new THREE.MeshBasicMaterial({ vertexColors: true, side: THREE.BackSide, fog: false, depthWrite: false }));
  sky.renderOrder = -2; grp.add(sky);
  const stars = [], bright = [];
  for (let i = 0; i < 900; i++) {
    const a = rand() * Math.PI * 2, y = 0.06 + rand() * 0.94, r = Math.sqrt(1 - y * y), b = 0.25 + rand() * rand() * 0.75;
    stars.push(Math.cos(a) * r * (R - 4), y * (R - 4), Math.sin(a) * r * (R - 4)); bright.push(b, b, b * 1.05);
  }
  const sg = new THREE.BufferGeometry();
  sg.setAttribute("position", new THREE.Float32BufferAttribute(stars, 3));
  sg.setAttribute("color", new THREE.Float32BufferAttribute(bright, 3));
  grp.add(new THREE.Points(sg, new THREE.PointsMaterial({ size: 1.8, sizeAttenuation: false, vertexColors: true, fog: false, transparent: true, depthWrite: false })));
  const moon = new THREE.Mesh(new THREE.CircleGeometry(3.2, 32), new THREE.MeshBasicMaterial({ color: 0xd9dbe2, fog: false }));
  moon.position.set(-46, 40, -88); moon.lookAt(0, 0, 0); grp.add(moon);
  grp.position.set(W / 2, 0, D / 2);
  // anillo de pinos y árboles; por delante queda un hueco para la cámara
  const wood = new Soup();
  for (let i = 0; i < 90; i++) {
    const a = rand() * Math.PI * 2, far = 2.5 + rand() * 16, ux = Math.cos(a), uz = Math.sin(a);
    if (uz > 0.45) continue;
    const k = Math.min((W / 2) / Math.max(1e-6, Math.abs(ux)), (D / 2) / Math.max(1e-6, Math.abs(uz))) + far, h = 6 + rand() * 5;
    const g = rand() < 0.7 ? pineGeometry(h * 0.48, h, i) : treeGeometry(h * 0.7, h * 0.85, i), q = g.attributes.position, c = g.attributes.color, dim = 0.75 - far * 0.028;
    for (let j = 0; j < q.count; j++) { wood.pos.push(q.getX(j) + ux * k, q.getY(j), q.getZ(j) + uz * k); wood.col.push(c.getX(j) * dim, c.getY(j) * dim, c.getZ(j) * dim); }
    g.dispose();
  }
  const m = new THREE.MeshLambertMaterial({ vertexColors: true, side: THREE.DoubleSide, flatShading: true });
  spill(m); grp.add(new THREE.Mesh(wood.geometry(), m));
  return grp;
}
