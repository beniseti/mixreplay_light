// Mixlight — cabina, altavoces y focos detallados (solo en el ordenador, ver detail.js). Diseño propio, sin
// imitar un aparato de marca. Medidas en metros, la base en el suelo; la cabina mira al público (+Z) y el DJ
// está en −Z: a su derecha queda −X.

import * as THREE from "three";
import { rng, Soup } from "./soup.js";

const TAU = Math.PI * 2;
const BODY = [0.03, 0.03, 0.036], PANEL = [0.018, 0.018, 0.022], METAL = [0.16, 0.16, 0.18], RUBBER = [0.011, 0.011, 0.013], LIGHT = [0.42, 0.42, 0.45];
const GREEN = [0.05, 0.9, 0.25], CUE = [1, 0.42, 0.04], WHITE = [0.8, 0.85, 0.9], ACCENT = [0.87, 0.125, 0.028];
const PADS = [[0.95, 0.1, 0.12], [1, 0.45, 0.05], [0.95, 0.85, 0.1], [0.15, 0.85, 0.25], [0.08, 0.75, 0.85], [0.12, 0.3, 1], [0.55, 0.2, 1], [1, 0.2, 0.65]];

// --- pantallas: un solo dibujo con la del portátil (arriba) y la de los reproductores (abajo) -----------------
let screens = null;
function screenTexture() {
  if (screens) return screens;
  const c = document.createElement("canvas"); c.width = 1024; c.height = 1024;
  const g = c.getContext("2d"), rand = rng(9);
  const wave = (x, y, w, h, seed, zoom) => {           // forma de onda de tres bandas
    for (let i = 0; i < w; i += 2) {
      const t = (i / w) * zoom + seed, beat = 1 - ((t * 4) % 1), sec = 0.45 + 0.55 * Math.abs(Math.sin(t * 0.9 + seed));
      const low = h * 0.48 * beat ** 2 * sec, mid = h * 0.3 * (0.4 + 0.6 * rand()) * sec, high = h * 0.13 * rand();
      for (const [a, col] of [[low, "#2f6bff"], [mid, "#ff8a2a"], [high, "#f4f4f4"]]) { g.fillStyle = col; g.fillRect(x + i, y + h / 2 - a, 2, a * 2); }
    }
  };
  const label = (s, x, y, px, col = "#d5d7dc") => { g.fillStyle = col; g.font = `600 ${px}px Geist, "Segoe UI", sans-serif`; g.fillText(s, x, y); };
  g.fillStyle = "#0c0d10"; g.fillRect(0, 0, 1024, 640);
  [0, 1].forEach((d) => { g.fillStyle = "#15171c"; g.fillRect(8 + d * 508, 8, 500, 118); label(d ? "Afterglow" : "Night Shift", 24 + d * 508, 48, 28); label(d ? "128.00" : "128.02", 390 + d * 508, 48, 28, "#22e5ff"); wave(20 + d * 508, 66, 476, 50, d * 3 + 1, 5); });
  wave(8, 136, 1008, 92, 2, 4); wave(8, 236, 1008, 92, 7, 4);
  g.fillStyle = "#ff3b30"; g.fillRect(511, 132, 3, 200);
  for (let i = 0; i < 9; i++) { g.fillStyle = i === 2 ? "#26405c" : i % 2 ? "#121318" : "#17191f"; g.fillRect(8, 342 + i * 33, 1008, 32); g.fillStyle = "#7d818c"; g.fillRect(24, 354 + i * 33, 130 + rand() * 210, 8); g.fillRect(470, 354 + i * 33, 90 + rand() * 120, 8); g.fillStyle = ["#4cc38a", "#e2a336", "#22e5ff"][i % 3]; g.fillRect(800, 354 + i * 33, 40, 8); g.fillStyle = "#7d818c"; g.fillRect(900, 354 + i * 33, 60, 8); }
  g.fillStyle = "#08090b"; g.fillRect(0, 640, 1024, 384);
  label("Night Shift", 28, 706, 46); label("8A", 900, 706, 46, "#4cc38a"); wave(0, 736, 1024, 130, 4, 3); wave(0, 884, 1024, 46, 1, 16);
  g.fillStyle = "#ff3b30"; g.fillRect(510, 730, 5, 142); label("-02:41.6", 28, 1000, 50); label("128.0", 850, 1000, 56, "#22e5ff");
  screens = new THREE.CanvasTexture(c); screens.colorSpace = THREE.SRGBColorSpace; screens.anisotropy = 4; screens.userData.shared = true;
  return screens;
}
function screen(w, h, top) {                           // rectángulo con su trozo del dibujo, mirando hacia +Z
  const g = new THREE.PlaneGeometry(w, h), uv = g.attributes.uv, [a, b] = top ? [0.375, 1] : [0, 0.375];
  for (let i = 0; i < 4; i++) uv.setY(i, a + uv.getY(i) * (b - a));
  return new THREE.Mesh(g, new THREE.MeshBasicMaterial({ map: screenTexture(), color: 0xd0d0d0 }));
}

// --- piezas ---------------------------------------------------------------------------------------------------
function knob(s, x, y, z, r, turn = 0) {
  s.turn([[r * 1.15, y], [r * 1.1, y + r * 0.35], [r * 0.85, y + r * 0.45], [r * 0.75, y + r * 1.5], [0, y + r * 1.55]], x, z, [0.035, 0.035, 0.04], 10);
  const dx = Math.sin(turn), dz = Math.cos(turn), p = [-dz * r * 0.12, dx * r * 0.12], yy = y + r * 1.6;
  s.quad([x + p[0], yy, z + p[1]], [x + p[0] + dx * r * 0.75, yy, z + p[1] + dz * r * 0.75], [x - p[0] + dx * r * 0.75, yy, z - p[1] + dz * r * 0.75], [x - p[0], yy, z - p[1]], LIGHT);
}
function fader(s, x, y, z, len, at, across = false) {
  const [w, d] = across ? [len, 0.004] : [0.004, len], o = (at - 0.5) * len * 0.8;
  s.box(w, 0.001, d, x, y + 0.0006, z, RUBBER);
  s.cbox(across ? 0.009 : 0.015, 0.011, across ? 0.017 : 0.009, x + (across ? o : 0), y, z + (across ? 0 : o), [0.13, 0.13, 0.145], 0.002);
}
function button(s, x, y, z, r, rgb) { s.turn([[r, y], [r, y + 0.003], [r * 0.85, y + 0.0045], [0, y + 0.0045]], x, z, rgb, 14); }

// Reproductor: devuelve su plato, que gira. (x, y, z) = centro de la base.
function player(s, lit, grp, x, y, z, w, d, seed) {
  const hh = 0.062, t = y + hh, r = Math.min(w * 0.36, d * 0.3), jz = z - d * 0.08;
  s.cbox(w, hh, d, x, y, z, BODY, 0.006);
  s.box(w * 0.94, 0.0015, d * 0.95, x, t + 0.0005, z, PANEL);
  // pantalla inclinada al fondo, y debajo la fila de pads
  const sw = w * 0.66, sd = d * 0.21, sz = z + d * 0.36, tilt = 0.42;
  const frame = new Soup(); frame.cbox(sw + 0.022, 0.012, sd + 0.02, 0, -0.006, 0, [0.012, 0.012, 0.014], 0.003);
  const place = (m) => { m.position.set(x, t + 0.024, sz); m.rotation.set(-Math.PI / 2 + 0, 0, 0); return m; };
  const mat = new THREE.Matrix4().makeRotationX(-tilt).setPosition(x, t + 0.022, sz), fg = frame.geometry(0).applyMatrix4(mat), p = fg.attributes.position, c = fg.attributes.color;
  for (let i = 0; i < p.count; i += 3) s.tri([p.getX(i), p.getY(i), p.getZ(i)], [p.getX(i + 1), p.getY(i + 1), p.getZ(i + 1)], [p.getX(i + 2), p.getY(i + 2), p.getZ(i + 2)], [c.getX(i), c.getY(i), c.getZ(i)]);
  const scr = place(screen(sw, sd, false));            // se lee desde −Z
  scr.position.y = t + 0.022 + 0.0075 * Math.cos(tilt); scr.position.z = sz - 0.0075 * Math.sin(tilt);
  scr.rotation.set(-Math.PI / 2 - tilt, 0, Math.PI, "XYZ"); grp.add(scr);
  s.box(sw, 0.02, 0.012, x, t + 0.008, sz + sd * 0.42, BODY);
  for (let i = 0; i < 8; i++) lit.box(w * 0.062, 0.003, d * 0.035, x - w * (0.29 - i * 0.083), t + 0.002, z + d * 0.215, PADS[(i + seed) % 8].map((v) => v * 0.55));
  // plato: aro con muescas, anillo de luz, y el disco que gira con su marca y su pantallita
  s.turn([[r * 1.06, t], [r * 1.04, t + 0.006]], x, jz, METAL, 30);
  lit.turn([[r * 1.035, t + 0.0065], [r * 0.985, t + 0.0068]], x, jz, [0.35, 0.75, 1], 36);
  const jog = new THREE.Group(), js = new Soup(), jl = new Soup();
  js.turn([[r * 0.98, 0.002], [r * 0.98, 0.017], [r * 0.95, 0.02], [r * 0.86, 0.02], [r * 0.83, 0.0175], [r * 0.34, 0.0165], [r * 0.33, 0.019], [0, 0.019]], 0, 0, (n, yy) => { const a = Math.atan2(n.x, n.z); return yy > 0.004 && yy < 0.016 && Math.abs(n.y) < 0.3 ? (Math.floor((a + 4) * 48 / TAU) % 2 ? METAL : RUBBER) : yy > 0.0185 ? [0.19, 0.19, 0.21] : [0.06, 0.06, 0.068]; }, 48);
  for (let i = 0; i < 12; i++) { const a = i / 12 * TAU; js.turn([[r * 0.045, 0.0202], [0, 0.0195]], Math.sin(a) * r * 0.905, Math.cos(a) * r * 0.905, RUBBER, 8); }
  jl.turn([[r * 0.29, 0.0195], [0, 0.0195]], 0, 0, [0.02, 0.05, 0.07], 20);
  jl.box(r * 0.03, 0.001, r * 0.25, 0, 0.0202, r * 0.15, WHITE);
  jl.box(r * 0.035, 0.001, r * 0.4, 0, 0.0185, r * 0.58, [0.55, 0.6, 0.65]);
  jog.add(solid(js), glowing(jl)); jog.position.set(x, t, jz); jog.userData.live = (q) => (now) => { q.rotation.y = -(now / 1800 + seed) * TAU % TAU; };
  grp.add(jog);
  // CUE y PLAY abajo a la izquierda del DJ, tempo a su derecha, y algún botón suelto
  const L = x + w * 0.4, R = x - w * 0.425;
  for (const [k, rgb] of [[-0.41, GREEN], [-0.29, CUE]]) { s.turn([[w * 0.062, t], [w * 0.06, t + 0.004], [w * 0.05, t + 0.005]], L, z + d * k, METAL, 16); button(lit, L, t + 0.0015, z + d * k, w * 0.046, rgb.map((v) => v * 0.7)); }
  fader(s, R, t + 0.0015, z - d * 0.2, d * 0.42, 0.44);
  for (const k of [-0.02, 0.05, 0.12]) button(s, R, t + 0.0015, z + d * k + d * 0.03, w * 0.022, [0.09, 0.09, 0.1]);
  for (const k of [-0.1, 0, 0.1]) button(s, L, t + 0.0015, z + d * k, w * 0.022, [0.09, 0.09, 0.1]);
  for (const sx of [-1, 1]) for (const sz2 of [-1, 1]) s.box(0.001, 0.02, d * 0.2, x + sx * (w / 2 + 0.0004), y + hh * 0.5, z + sz2 * d * 0.25, RUBBER);
}
function mixer(s, lit, grp, x, y, z, w, d) {
  const hh = 0.066, t = y + hh, n = w > 0.24 ? 4 : 2, rand = rng(31), k = Math.min(0.0085, w / (n * 7));
  s.cbox(w, hh, d, x, y, z, BODY, 0.006); s.box(w * 0.95, 0.0015, d * 0.96, x, t + 0.0005, z, PANEL);
  const meters = new Soup(), room = w * 0.7, x0 = x + w * 0.44;                    // canales a la izquierda del DJ; efectos a su derecha
  for (let c = 0; c < n; c++) {
    const cx = x0 - room * (c + 0.5) / n;
    for (let j = 0; j < 5; j++) knob(s, cx + room / n * 0.18, t + 0.0012, z + d * (0.4 - j * 0.105), k, Math.PI + (rand() - 0.5) * (j ? 1.6 : 0.6));
    fader(s, cx + room / n * 0.1, t + 0.0012, z - d * 0.225, d * 0.2, [0.12, 0.85, 0.9, 0.2][c] ?? 0.5);
    button(lit, cx + room / n * 0.18, t, z - d * 0.09, k * 0.9, c === 1 ? CUE.map((v) => v * 0.8) : [0.1, 0.06, 0.02]);
    for (let j = 0; j < 9; j++) meters.box(0.005, 0.001, d * 0.021, cx - room / n * 0.28, 0, d * (0.012 + j * 0.029), (j > 7 ? [1, 0.1, 0.08] : j > 5 ? [1, 0.6, 0.08] : [0.1, 0.85, 0.3]).map((v) => v * 0.8));
    s.box(0.008, 0.001, d * 0.27, cx - room / n * 0.28, t + 0.0012, z + d * 0.13, RUBBER);
  }
  fader(s, x0 - room / 2, t + 0.0012, z - d * 0.42, w * 0.3, 0.5, true);
  const fx = x - w * 0.38, scr = screen(w * 0.17, d * 0.1, false);
  scr.position.set(fx, t + 0.0025, z + d * 0.38); scr.rotation.set(-Math.PI / 2, 0, Math.PI); grp.add(scr);
  for (const [j, r] of [[0.25, 1.3], [0.14, 1.3], [0.03, 1.6], [-0.1, 1.1]]) knob(s, fx, t + 0.0012, z + d * j, k * r, rand() * 5);
  button(lit, fx, t, z - d * 0.3, w * 0.045, [0.1, 0.55, 0.9]);
  const vu = glowing(meters); vu.position.set(x, t + 0.002, z);                    // el vúmetro sube con cada beat
  for (let i = 0, p = meters.pos; i < p.length; i += 3) p[i] -= x;
  vu.geometry.dispose(); vu.geometry = meters.geometry(0);
  vu.userData.live = (q) => (_now, beat) => { const b = 1 - ((beat % 1) + 1) % 1; q.scale.z = 0.55 + 0.45 * b * b; };
  grp.add(vu);
}
function laptop(s, grp, x, y, z, w) {
  const d = 0.2; s.cbox(w, 0.013, d, x, y, z, [0.2, 0.2, 0.215], 0.004);
  s.box(w * 0.88, 0.001, d * 0.46, x, y + 0.0135, z + d * 0.17, [0.02, 0.02, 0.023]);
  for (let r = 0; r < 5; r++) for (let k = 0; k < 13; k++) s.box(w * 0.055, 0.0015, d * 0.075, x + w * (0.4 - k * 0.0667), y + 0.0145, z + d * (0.355 - r * 0.092), [0.06, 0.06, 0.068]);
  s.box(w * 0.34, 0.001, d * 0.3, x, y + 0.0135, z - d * 0.28, [0.13, 0.13, 0.14]);
  const lid = new THREE.Group(), b = new Soup(); b.box(w, 0.2, 0.006, 0, 0.1, 0, [0.2, 0.2, 0.215]); b.box(w * 0.98, 0.192, 0.001, 0, 0.1, -0.0036, RUBBER);
  b.add(new THREE.CircleGeometry(0.013, 20).translate(0, 0.1, 0.0036), () => LIGHT);
  const scr = screen(w * 0.94, 0.178, true); scr.position.set(0, 0.102, -0.0045); scr.rotation.y = Math.PI;
  lid.add(solid(b), scr); lid.position.set(x, y + 0.01, z + d / 2); lid.rotation.x = 0.28; grp.add(lid);
}
function solid(s) {
  const m = new THREE.MeshPhongMaterial({ vertexColors: true, side: THREE.DoubleSide, specular: 0x101013, shininess: 42 });
  const g = s.geometry(), c = g.attributes.color.array;
  for (let i = 0; i < c.length; i++) c[i] = Math.max(0, c[i]) ** 1.3;               // el equipo es negro: solo destacan mandos y metal
  const q = new THREE.Mesh(g, m); q.castShadow = q.receiveShadow = true; return q;
}
const glowing = (s) => new THREE.Mesh(s.geometry(0), new THREE.MeshBasicMaterial({ vertexColors: true, side: THREE.DoubleSide }));

// Mesa del DJ con su equipo encima. Con poco ancho, el portátil va en un soporte detrás del mezclador.
function makeBooth(w, d, h) {
  const grp = new THREE.Group(), s = new Soup(), lit = new Soup(), f = d / 2;
  s.cbox(w, 0.035, d, 0, h - 0.035, 0, [0.045, 0.044, 0.05], 0.007);
  s.box(w - 0.06, 0.05, d - 0.05, 0, 0.025, 0, RUBBER);                             // zócalo
  for (const sx of [-1, 1]) s.box(0.03, h - 0.085, d - 0.02, sx * (w / 2 - 0.018), 0.05 + (h - 0.085) / 2, 0, BODY);
  s.box(w - 0.06, h - 0.085, 0.02, 0, 0.05 + (h - 0.085) / 2, f - 0.035, BODY);
  s.box(w - 0.06, 0.02, d - 0.12, 0, h * 0.42, -0.02, BODY);                         // balda, por el lado del DJ
  const n = Math.max(2, Math.round(w / 0.62)), pw = (w - 0.07) / n, ph = h * 0.64;   // paneles acanalados
  for (let i = 0; i < n; i++) {
    const cx = -w / 2 + 0.035 + pw * (i + 0.5), ribs = Math.round((pw - 0.04) / 0.035);
    s.box(pw - 0.016, ph, 0.01, cx, 0.075 + ph / 2, f - 0.022, PANEL);
    for (let r = 0; r < ribs; r++) s.box(0.017, ph - 0.03, 0.012, cx + (r - (ribs - 1) / 2) * 0.035, 0.075 + ph / 2, f - 0.012, [0.05, 0.05, 0.057]);
  }
  s.box(w * 0.985, 0.03, 0.012, 0, h * 0.82, f - 0.002, [0.05, 0.05, 0.057]); lit.box(w * 0.98, 0.014, 0.004, 0, h * 0.82, f + 0.006, ACCENT);
  // mismos sitios que en la versión ligera
  const kw = Math.min(0.32, w * 0.24), kd = Math.min(0.4, d * 0.6), mw = Math.min(0.26, w * 0.16), lw = 0.3;
  const beside = w * 0.28 + kw / 2 + 0.05 + lw <= w / 2, px = beside ? Math.max(mw / 2 + 0.04 + kw / 2, w * 0.2) : mw / 2 + 0.02 + kw / 2;
  for (const sx of [-1, 1]) player(s, lit, grp, sx * px, h, 0, kw, kd, sx > 0 ? 0 : 3);
  mixer(s, lit, grp, 0, h, 0, mw, kd * 0.98);
  if (beside) {
    laptop(s, grp, px + kw / 2 + 0.06 + lw / 2, h, 0.02, lw);
    if (w > 2) for (const k of [0, 1]) {               // cajas de sonido de la cabina, una a cada lado
      const bx = (k ? 1 : -1) * (w / 2 - 0.12); if (bx > px + kw / 2 + lw + 0.18 || bx < 0) { s.cbox(0.17, 0.27, 0.19, bx, h, f - 0.13, BODY, 0.006); driver(s, bx, h + 0.1, f - 0.225, 0.062, -1); driver(s, bx, h + 0.215, f - 0.225, 0.028, -1); }
    }
  } else {
    const lz = d / 2 - 0.13; laptop(s, grp, 0, h + 0.185, lz, lw);
    for (const sx of [-1, 1]) { s.bar([sx * 0.13, h, lz + 0.08], [sx * 0.13, h + 0.185, lz + 0.08], 0.006, METAL); s.bar([sx * 0.13, h + 0.182, lz + 0.08], [sx * 0.13, h + 0.182, lz - 0.09], 0.006, METAL); s.bar([sx * 0.13, h + 0.004, lz + 0.08], [sx * 0.13, h + 0.004, lz - 0.04], 0.006, METAL); }
  }
  for (const sx of [-1, 1]) s.sweep([[sx * px, h + 0.03, kd / 2], [sx * px, h + 0.02, kd / 2 + 0.03], [sx * px * 0.6, h + 0.006, f - 0.05], [sx * 0.03, h + 0.006, f - 0.04]], [0.005, 0.005, 0.005, 0.005], RUBBER, 5);
  grp.add(solid(s), glowing(lit));
  return grp;
}

// --- altavoces ------------------------------------------------------------------------------------------------
// Cono de verdad: aro, suspensión, membrana hacia dentro y guardapolvo. `to` = 1 mira a +Z, −1 a −Z.
export function driver(s, x, y, z, r, to = 1, sides = 26) {
  const put = (g) => g.rotateX(to * Math.PI / 2).translate(x, y, z), k = r;
  s.lathe([[k * 1.08, 0], [k * 1.08, k * 0.05], [k * 0.98, k * 0.07], [k * 0.94, k * 0.03]], put, METAL.map((v) => v * 0.7), sides);
  s.lathe([[k * 0.94, k * 0.03], [k * 0.9, k * 0.1], [k * 0.84, k * 0.11], [k * 0.78, k * 0.03]], put, RUBBER, sides);
  s.lathe([[k * 0.78, k * 0.03], [k * 0.55, k * 0.018], [k * 0.3, k * 0.008]], put, [0.05, 0.05, 0.057], sides);
  s.lathe([[k * 0.32, k * 0.006], [k * 0.28, k * 0.07], [k * 0.16, k * 0.12], [0, k * 0.135]], put, [0.085, 0.085, 0.095], 16);
}
function makeSpeaker(w, d, h) {
  const s = new Soup(), lit = new Soup(), grp = new THREE.Group(), f = d / 2, small = h < 0.6, foot = small ? 0.004 : 0.03, deep = Math.min(0.07, d * 0.2);
  const H = h - foot, y0 = foot, wide = w * 0.46, holes = [], drivers = [], horn = small ? null : { w: w * 0.36, h: Math.min(0.13, H * 0.09) };
  if (small) { drivers.push([0, y0 + H * 0.34, Math.min(wide * 0.86, H * 0.26)], [0, y0 + H * 0.78, Math.min(wide * 0.45, H * 0.12)]); }
  else { const r = Math.min(wide * 0.88, H * 0.18); drivers.push([0, y0 + H * 0.245, r], [0, y0 + H * 0.245 + r * 2.24, r]); horn.y = Math.min(y0 + H * 0.9, y0 + H * 0.245 + r * 3.55 + horn.h); horn.y = Math.min(horn.y, y0 + H - horn.h - 0.05); }
  // caja, y por delante una tapa con los huecos de los conos
  s.cbox(w, H, d - deep, 0, y0, -deep / 2, [0.03, 0.03, 0.035], 0.012);
  const plate = new THREE.Shape(), c = Math.min(0.03, w * 0.06), a = w / 2;
  plate.moveTo(-a + c, y0); plate.lineTo(a - c, y0); plate.lineTo(a, y0 + c); plate.lineTo(a, y0 + H - c); plate.lineTo(a - c, y0 + H); plate.lineTo(-a + c, y0 + H); plate.lineTo(-a, y0 + H - c); plate.lineTo(-a, y0 + c); plate.closePath();
  for (const [x, y, r] of drivers) holes.push(new THREE.Path().absarc(x, y, r * 1.02, 0, TAU, true));
  if (horn) holes.push(new THREE.Path().setFromPoints([[-1, -1], [-1, 1], [1, 1], [1, -1]].map(([p, q]) => new THREE.Vector2(p * horn.w, horn.y + q * horn.h))));
  plate.holes = holes;
  s.add(new THREE.ExtrudeGeometry(plate, { depth: deep, bevelEnabled: false, curveSegments: 14 }).translate(0, 0, f - deep), (n) => { const k = n.z > 0.5 ? 1 : 0.7 + 0.5 * Math.max(0, n.y); return [0.038 * k, 0.038 * k, 0.044 * k]; });
  for (const [x, y, r] of drivers) driver(s, x, y, f - deep * 0.55, r * 0.93);
  if (horn) {                                          // bocina: se abre desde la garganta
    const { w: hw, h: hh, y } = horn, z0 = f - deep * 0.95, z1 = f - 0.002, t = [hw * 0.16, hh * 0.3], q = (p, r, k) => [p * (k ? hw : t[0]), y + r * (k ? hh : t[1]), k ? z1 : z0];
    for (const [p1, r1, p2, r2, k] of [[-1, 1, 1, 1, 0.5], [1, 1, 1, -1, 0.8], [1, -1, -1, -1, 1.5], [-1, -1, -1, 1, 0.8]]) s.quad(q(p1, r1, 1), q(p2, r2, 1), q(p2, r2, 0), q(p1, r1, 0), [0.05 * k, 0.05 * k, 0.057 * k]);
    s.quad(q(-1, -1, 0), q(1, -1, 0), q(1, 1, 0), q(-1, 1, 0), RUBBER);
    for (const sx of [-1, 1]) {                        // asas a los lados y ruedas o patas
      s.box(0.006, 0.05, 0.17, sx * (w / 2 + 0.002), y0 + H * 0.62, -deep / 2, RUBBER); s.sweep([[sx * (w / 2), y0 + H * 0.62, -deep / 2 - 0.075], [sx * (w / 2 + 0.022), y0 + H * 0.62, -deep / 2 - 0.055], [sx * (w / 2 + 0.022), y0 + H * 0.62, -deep / 2 + 0.055], [sx * (w / 2), y0 + H * 0.62, -deep / 2 + 0.075]], [0.009, 0.009, 0.009, 0.009], METAL, 6);
      for (const sz of [-1, 1]) s.box(0.06, foot, 0.06, sx * (w / 2 - 0.06), foot / 2, sz * (d / 2 - 0.07), RUBBER);
    }
  }
  s.box(w * 0.2, small ? 0.008 : 0.022, 0.003, 0, y0 + H * (small ? 0.045 : 0.035), f + 0.001, METAL); lit.box(0.006, 0.006, 0.003, w * 0.4, y0 + H * (small ? 0.05 : 0.035), f + 0.001, [0.1, 0.5, 1]);
  grp.add(solid(s), glowing(lit));
  return grp;
}

// Arrastrar en el Configurador redibuja la escena entera: cada aparato se calcula una vez y luego se copia.
const made = new Map();
function copy(o, spill) {
  const q = o.isMesh ? new THREE.Mesh(o.geometry.clone(), o.material.clone()) : new THREE.Group();
  q.position.copy(o.position); q.quaternion.copy(o.quaternion); q.scale.copy(o.scale);
  q.castShadow = o.castShadow; q.receiveShadow = o.receiveShadow;
  if (o.isMesh && o.material.isMeshPhongMaterial) spill(q.material);          // se tiñe con la luz de las tiras
  if (o.userData.live) q.userData.tick = o.userData.live(q);
  for (const c of o.children) q.add(copy(c, spill));
  return q;
}
const cached = (name, make) => (w, d, h, spill) => {
  const key = `${name}|${w}|${d}|${h}`;
  if (!made.has(key)) { if (made.size > 40) made.clear(); made.set(key, make(w, d, h)); }
  return copy(made.get(key), spill);
};
export const booth = cached("booth", makeBooth), speaker = cached("speaker", makeSpeaker);

// --- truss del techo con focos ----------------------------------------------------------------------------------
export function rig(W, D, top, spill) {
  const s = new Soup(), len = W * 0.9, g = 0.13, c = [0.15, 0.15, 0.165], dark = [0.02, 0.02, 0.024], n = Math.max(2, Math.round(W / 1.2));
  for (const z of [D * 0.3, D * 0.7]) {
    const y = top - 0.33, x0 = W / 2 - len / 2, bays = Math.round(len / 0.5);
    for (const a of [-1, 1]) for (const b of [-1, 1]) s.bar([x0, y + a * g, z + b * g], [x0 + len, y + a * g, z + b * g], 0.022, c);
    for (let i = 0; i < bays; i++) { const p = x0 + len * i / bays, q = x0 + len * (i + 1) / bays, k = i % 2 ? 1 : -1; for (const b of [-1, 1]) s.bar([p, y + k * g, z + b * g], [q, y - k * g, z + b * g], 0.01, c); s.bar([p, y - g, z + k * g], [q, y - g, z - k * g], 0.01, c); }
    for (const t of [0.06, 0.5, 0.94]) s.bar([x0 + len * t, y + g, z], [x0 + len * t, top, z], 0.012, METAL);
    for (let k = 0; k < n; k++) {                      // foco PAR: horquilla, cuerpo con aletas, aro y lente
      const x = W * 0.05 + len * (k + 0.5) / n, to = Math.sin(k * 2.1) * 0.25, py = y - 0.4;
      s.box(0.05, 0.06, 0.05, x, y - g - 0.03, z - g, dark);
      s.sweep([[x - 0.13, py, z - g], [x - 0.13, py + 0.16, z - g], [x - 0.05, py + 0.22, z - g], [x + 0.05, py + 0.22, z - g], [x + 0.13, py + 0.16, z - g], [x + 0.13, py, z - g]], [0.01, 0.01, 0.01, 0.01, 0.01, 0.01], METAL.map((v) => v * 0.6), 5);
      const put = (q) => q.rotateX(0.5).rotateZ(to).translate(x, py, z - g);
      s.lathe([[0, 0.13], [0.055, 0.125], [0.07, 0.1], [0.07, 0.085], [0.085, 0.08], [0.085, 0.065], [0.075, 0.06], [0.1, 0], [0.11, -0.11], [0.118, -0.112], [0.118, -0.14], [0.104, -0.14], [0.1, -0.12]], put, dark, 16);
      s.lathe([[0.1, -0.12], [0.05, -0.128], [0, -0.13]], put, [0.1, 0.095, 0.085], 16);
    }
  }
  const q = solid(s); spill(q.material); q.castShadow = false;             // su sombra llenaría de rayas la cabina y la pista
  return q;
}
