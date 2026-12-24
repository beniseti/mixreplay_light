// Mixlight — decorado detallado (solo en el ordenador, ver detail.js): vegetación, cama, tarima y conos de las
// torres. Mismas medidas que en scenery.js, que lo coloca.

import * as THREE from "three";
import { driver } from "./gear-hd.js";
import { rng, Soup } from "./soup.js";

const TAU = Math.PI * 2, mul = (rgb, k) => rgb.map((c) => c * k);
const V = (x, y, z) => new THREE.Vector3(x, y, z);

// Hoja en rombo, doblada por el nervio.
function leaf(s, p, dir, side, len, wide, rgb) {
  const m = p.clone().addScaledVector(dir, len * 0.45), t = p.clone().addScaledVector(dir, len), n = dir.clone().cross(side).normalize().multiplyScalar(wide * 0.25);
  const a = m.clone().addScaledVector(side, wide / 2).add(n), b = m.clone().addScaledVector(side, -wide / 2).add(n);
  s.tri(p.toArray(), a.toArray(), t.toArray(), rgb); s.tri(p.toArray(), t.toArray(), b.toArray(), mul(rgb, 0.86));
}
export function tree(w, h, seed) {
  const rand = rng(seed + 11), s = new Soup(), bark = [0.07, 0.048, 0.032], r = w / 2, th = h * 0.5, k = 0.1 + h * 0.014, lean = (rand() - 0.5) * 0.3;
  const grain = (n, y) => mul(bark, 0.85 + 0.35 * Math.sin(Math.atan2(n.x, n.z) * 6 + Math.sin(y * 3)));
  const top = [lean, th, -lean * 0.6];
  s.sweep([[0, 0, 0], [0, 0.12, 0], [lean * 0.2, th * 0.3, 0], [lean * 0.7, th * 0.65, -lean * 0.3], top, [lean * 1.1, h * 0.72, -lean * 0.7]], [k * 1.9, k * 1.35, k, k * 0.82, k * 0.62, k * 0.2], grain, 12);
  for (let i = 0; i < 5; i++) { const a = i / 5 * TAU + rand(); s.sweep([[Math.cos(a) * k * 0.7, 0.28, Math.sin(a) * k * 0.7], [Math.cos(a) * k * 1.7, 0.08, Math.sin(a) * k * 1.7], [Math.cos(a) * k * 3, -0.02, Math.sin(a) * k * 3]], [k * 0.4, k * 0.38, k * 0.12], bark, 7); }
  const green = [0.035 + rand() * 0.03, 0.115 + rand() * 0.04, 0.03], n = 7, lobes = [[0, h - r * 0.55, 0, r * 0.62]];
  for (let i = 0; i < n; i++) {
    const a = (i / n) * TAU + rand() * 0.6, q = r * (0.42 + rand() * 0.14), y = h * (0.56 + rand() * 0.17), c = [Math.cos(a) * q, y, Math.sin(a) * q];
    lobes.push([...c, r * (0.36 + rand() * 0.13)]);
    const from = 0.72 + rand() * 0.25;
    s.sweep([[top[0] * from, th * from, top[2] * from], [c[0] * 0.45, th * from + (y - th * from) * 0.6, c[2] * 0.45], [c[0] * 0.95, y, c[2] * 0.95]], [k * 0.42, k * 0.28, k * 0.08], bark, 7);
  }
  for (const [cx, cy, cz, q] of lobes) {               // masa oscura por dentro y ramilletes de hojas por fuera
    s.ball(q * 0.8, q * 0.64, q * 0.8, cx, cy, cz, mul(green, 0.3), 1);
    const count = Math.round(70 + q * 60);
    for (let i = 0; i < count; i++) {
      const y = 1 - 2 * (i + 0.5) / count, a = i * 2.39996 + rand() * 0.5, e = Math.sqrt(1 - y * y), out = V(Math.cos(a) * e, y, Math.sin(a) * e), f = q * (0.78 + rand() * 0.24);
      const p = V(cx + out.x * f, cy + out.y * f * 0.82, cz + out.z * f), light = 0.5 + 0.5 * (y * 0.5 + 0.5) + (rand() - 0.5) * 0.35 + 0.25 * (p.y - h * 0.5) / (h * 0.5);
      for (let j = 0; j < 3; j++) {
        const d = out.clone().multiplyScalar(0.75).add(V(rand() - 0.5, rand() - 0.65, rand() - 0.5).multiplyScalar(1.5)).normalize(), side = d.clone().cross(V(rand() - 0.5, 1, rand() - 0.5)).normalize();
        leaf(s, p, d, side, 0.26 + rand() * 0.16, 0.17 + rand() * 0.07, mul(green, Math.max(0.35, light) * (0.9 + j * 0.13)));
      }
    }
  }
  return s.geometry(20);
}
export function pine(w, h, seed) {
  const rand = rng(seed + 23), s = new Soup(), green = [0.018, 0.072 + rand() * 0.025, 0.04], layers = Math.max(9, Math.round(h * 1.5));
  s.sweep([[0, 0, 0], [0, h * 0.4, 0], [0, h * 0.98, 0]], [0.17, 0.1, 0.012], [0.06, 0.042, 0.03], 8);
  s.turn([[w * 0.24, h * 0.2], [w * 0.12, h * 0.55], [0, h * 0.92]], 0, 0, mul(green, 0.28), 10);
  for (let i = 0; i < layers; i++) {                   // ramas que caen, más claras en la punta
    const t = i / layers, r = (w / 2) * (1 - t) ** 0.85 + 0.05, y = h * (0.15 + t * 0.8), n = Math.max(5, Math.round(15 - t * 9)), off = rand() * TAU;
    for (let b = 0; b < n; b++) {
      const a = off + b / n * TAU + (rand() - 0.5) * 0.25, len = r * (0.82 + rand() * 0.28), wide = Math.min(0.5, len * 0.42), c = Math.cos(a), q = Math.sin(a), up = h * 0.035, drop = len * (0.26 + rand() * 0.12), tone = 0.65 + t * 0.45 + (rand() - 0.5) * 0.25;
      const at = (d, v, dy) => [c * d - q * v, y + dy, q * d + c * v];
      const rows = [[0.04, 0.05, up], [0.4, 0.5, up * 0.7 - drop * 0.2], [0.75, 0.42, -drop * 0.6]], tip = at(len, 0, -drop);
      for (let k = 0; k < 2; k++) for (const v of [-1, 1]) {
        const [d0, w0, y0] = rows[k], [d1, w1, y1] = rows[k + 1];
        s.quad(at(len * d0, 0, y0), at(len * d0, v * wide * w0, y0 - wide * 0.22 * w0), at(len * d1, v * wide * w1, y1 - wide * 0.3 * w1), at(len * d1, 0, y1), mul(green, tone * (0.6 + k * 0.3)));
      }
      for (const v of [-1, 1]) s.tri(at(len * 0.75, 0, rows[2][2]), at(len * 0.75, v * wide * 0.42, rows[2][2] - wide * 0.13), tip, mul(green, tone * 1.35));
      for (const v of [-1, 1]) s.tri(at(len * 0.45, v * wide * 0.4, up * 0.5 - drop * 0.3), at(len * 0.62, v * wide * 0.4, -drop * 0.4), at(len * 0.72, v * wide * 0.95, -drop * 0.75), mul(green, tone * 1.2));
    }
  }
  s.turn([[0.05, h * 0.93], [0, h]], 0, 0, mul(green, 1.2), 6);
  return s.geometry(35);
}
// Mata de hojas largas que se arquean; en interior, en su maceta.
export function plant(w, h, seed, pot) {
  const rand = rng(seed + 37), s = new Soup(), ph = pot ? Math.min(0.42, h * 0.27) : 0, pr = pot ? Math.min(w * 0.24, 0.2) : 0.05, n = pot ? 26 : 34;
  if (pot) {
    const clay = [[0.3, 0.3, 0.31], [0.055, 0.055, 0.062], [0.27, 0.13, 0.075]][seed % 3];
    s.turn([[pr * 0.68, 0], [pr * 0.72, 0.012], [pr * 0.97, ph * 0.84], [pr * 1.05, ph * 0.86], [pr * 1.05, ph], [pr * 0.95, ph], [pr * 0.92, ph * 0.9]], 0, 0, clay, 26);
    s.turn([[pr * 0.94, ph * 0.9], [0, ph * 0.93]], 0, 0, [0.025, 0.017, 0.012], 16);
  }
  for (let i = 0; i < n; i++) {
    const inner = i / n, a = i * 2.39996 + rand() * 0.4, len = (w / 2) * (0.35 + 0.65 * inner) * (0.9 + rand() * 0.25), top = (h - ph) * (1.02 - inner * 0.55) * (0.88 + rand() * 0.14), wd = (0.025 + w * 0.04) * (0.8 + rand() * 0.4);
    const c = Math.cos(a), q = Math.sin(a), tone = 0.75 + rand() * 0.5, rgb = [0.04 + rand() * 0.03, 0.14 + rand() * 0.06, 0.04], droop = 0.12 + inner * 0.4, N = 7, rows = [];
    for (let j = 0; j <= N; j++) {
      const t = j / N, d = pr * 0.35 * inner + len * t ** 1.5, y = ph * 0.92 + top * (Math.sin(Math.min(1, t * 1.12) * Math.PI / 2) - droop * t ** 3), k = wd * Math.sin(Math.PI * Math.min(1, 0.12 + t * 0.88)) ** 0.8;
      rows.push([[c * d - q * k, y + k * 0.35, q * d + c * k], [c * d, y, q * d], [c * d + q * k, y + k * 0.35, q * d - c * k]]);
    }
    for (let j = 0; j < N; j++) { const g = mul(rgb, tone * (0.45 + 0.75 * j / N)); s.quad(rows[j][0], rows[j][1], rows[j + 1][1], rows[j + 1][0], g); s.quad(rows[j][1], rows[j][2], rows[j + 1][2], rows[j + 1][1], mul(g, 0.85)); }
  }
  return s.geometry(30);
}
export function bed(w, d, h, seed) {
  const s = new Soup(), rand = rng(seed + 5), frame = [0.1, 0.072, 0.05], sheet = [0.36, 0.36, 0.38], duvet = [[0.08, 0.12, 0.28], [0.22, 0.06, 0.08], [0.06, 0.16, 0.12]][Math.floor(rand() * 3)];
  for (const sx of [-1, 1]) for (const sz of [-1, 1]) s.box(0.055, 0.14, 0.055, sx * (w / 2 - 0.05), 0.07, sz * (d / 2 - 0.05), mul(frame, 0.7));
  s.cbox(w, 0.13, d, 0, 0.13, 0, frame, 0.01);
  s.cushion(w * 0.97, 0.2, d * 0.97, 0, 0.35, 0.01, sheet, 0.22);
  // edredón: cae por los lados, con pliegues, y el embozo doblado cerca de la almohada
  const nx = 18, nz = 26, z0 = -d * 0.2, z1 = d / 2 + 0.03, P = [];
  for (let j = 0; j <= nz; j++) { P.push([]); for (let i = 0; i <= nx; i++) {
    const u = i / nx * 2 - 1, t = j / nz, edge = Math.max(0, Math.abs(u) - 0.8) / 0.2, foot = Math.max(0, t - 0.9) / 0.1;
    const fold = 0.007 * Math.sin(u * 7 + t * 11) + 0.006 * Math.sin(t * 23 - u * 4) + 0.005 * Math.sin(u * 15 + 3);
    P[j].push([Math.sign(u) * Math.min(Math.abs(u) * w * 0.56, w / 2 + 0.018 + fold), 0.485 + fold - 0.2 * edge ** 1.6 - 0.2 * foot ** 1.6, z0 + (z1 - z0) * Math.min(1, t * 1.02)]);
  } }
  for (let j = 0; j < nz; j++) for (let i = 0; i < nx; i++) s.quad(P[j + 1][i], P[j + 1][i + 1], P[j][i + 1], P[j][i], j < 4 ? mul(duvet, 1.9) : duvet);
  s.sweep([[-w * 0.5, 0.475, z0], [0, 0.492, z0], [w * 0.5, 0.475, z0]], [0.022, 0.026, 0.022], mul(duvet, 1.9), 8);
  s.cushion(w * 0.68, 0.15, 0.36, 0, 0.52, -d / 2 + 0.27, [0.42, 0.42, 0.44], 0.5);
  s.cushion(0.3, 0.13, 0.27, w * 0.12, 0.6, -d / 2 + 0.36, mul(duvet, 1.5), 0.55);
  s.cbox(w, h, 0.045, 0, 0, -d / 2 + 0.024, frame, 0.012);
  for (let i = 0; i < 4; i++) s.box(w * 0.2, h * 0.38, 0.012, (i - 1.5) * w * 0.235, h * 0.75, -d / 2 + 0.05, mul(frame, 1.25));
  return s.geometry();
}
// Tarima de módulos de 1 m con perfil de aluminio y faldón de tela.
export function deck(s, w, d, h) {
  const nx = Math.max(1, Math.round(w)), nz = Math.max(1, Math.round(d)), rand = rng(Math.round(w * 10 + d)), mw = w / nx, md = d / nz, t = Math.min(0.09, h * 0.3), alu = [0.1, 0.1, 0.112];
  s.box(w - 0.1, h - t, d - 0.1, 0, (h - t) / 2, 0, [0.006, 0.006, 0.008]);
  for (let i = 0; i < nx; i++) for (let k = 0; k < nz; k++) s.cbox(mw - 0.008, 0.02, md - 0.008, -w / 2 + mw * (i + 0.5), h - 0.02, -d / 2 + md * (k + 0.5), mul([0.02, 0.019, 0.022], 0.85 + rand() * 0.35), 0.004);
  for (const sz of [-1, 1]) s.box(w, t, 0.03, 0, h - 0.012 - t / 2, sz * (d / 2 - 0.016), alu);
  for (const sx of [-1, 1]) s.box(0.03, t, d - 0.06, sx * (w / 2 - 0.016), h - 0.012 - t / 2, 0, alu);
  const skirt = (len, place) => {                      // pliegues del faldón
    const n = Math.round(len / 0.05), at = (i) => [len * (i / n - 0.5), 0.016 * Math.sin(i * 1.9)];
    for (let i = 0; i < n; i++) { const [a, b] = at(i), [c, e] = at(i + 1); s.quad(place(a, 0.004, b), place(c, 0.004, e), place(c, h - t, e), place(a, h - t, b), i % 2 ? [0.02, 0.02, 0.024] : [0.013, 0.013, 0.016]); }
  };
  skirt(w - 0.05, (a, y, b) => [a, y, d / 2 - 0.03 + b]); skirt(w - 0.05, (a, y, b) => [-a, y, -d / 2 + 0.03 - b]);
  skirt(d - 0.05, (a, y, b) => [w / 2 - 0.03 + b, y, -a]); skirt(d - 0.05, (a, y, b) => [-w / 2 + 0.03 - b, y, a]);
}
export const cone = (s, r, x, y, z) => driver(s, x, y, z - r * 0.02, r * 0.92, 1, 16);
