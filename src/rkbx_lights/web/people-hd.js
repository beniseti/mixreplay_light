// Mixlight — personas detalladas (solo en el ordenador, ver detail.js). Mismas medidas y posturas que people.js,
// que pone los disfraces encima: aquí van la cabeza, el pelo, el cuerpo, la ropa de calle, las manos y el calzado.

import * as THREE from "three";

const TAU = Math.PI * 2;
export function kit({ mul, pick, shade, BLACK, WHITE, GOLD, INK, TOPS }) {
// Cabeza de barbilla a coronilla, con cejas, párpados, nariz, labios y orejas.
const HEAD = [[1.497, 0.026, 0.026, 0.05], [1.506, 0.043, 0.045, 0.042], [1.525, 0.061, 0.068, 0.028], [1.553, 0.074, 0.087, 0.016], [1.59, 0.082, 0.098, 0.009], [1.63, 0.087, 0.104, 0.004], [1.665, 0.088, 0.107, 0], [1.7, 0.081, 0.099, -0.003], [1.727, 0.063, 0.078, -0.005], [1.744, 0.034, 0.044, -0.006]];
function face_(s, skin, eyes = INK, brow = mul(skin, 0.3), lips = [skin[0] * 0.85, skin[1] * 0.5, skin[2] * 0.5]) {
  s.loft(HEAD, skin, 18, { square: 0.92 });
  s.loft([[1.588, 0.017, 0.012, 0.112], [1.597, 0.016, 0.02, 0.114], [1.615, 0.01, 0.015, 0.11], [1.645, 0.007, 0.008, 0.105]], skin, 8);
  s.ball(0.024, 0.007, 0.012, 0, 1.566, 0.098, lips, 1); s.ball(0.02, 0.007, 0.012, 0, 1.557, 0.095, mul(lips, 1.15), 1);
  for (const sx of [-1, 1]) {
    s.ball(0.0165, 0.0095, 0.009, sx * 0.034, 1.634, 0.0985, eyes === INK ? [0.55, 0.54, 0.52] : eyes, 1);
    if (eyes === INK) s.ball(0.0075, 0.0082, 0.005, sx * 0.0335, 1.634, 0.1062, INK, 1);
    s.sweep([[sx * 0.015, 1.657, 0.107], [sx * 0.035, 1.663, 0.103], [sx * 0.056, 1.656, 0.091]], [0.0035, 0.0045, 0.0025], brow, 5);
    s.ball(0.011, 0.028, 0.018, sx * 0.09, 1.618, -0.005, skin, 1);
  }
}
// Pelo pegado a la cabeza, con su línea: más alta en la frente, patillas a los lados y nuca atrás.
function hairCap(s, rgb, { front = 1.69, side = 1.6, back = 1.53, grow = 0.012, lump = 0.004, quiff = 0 } = {}) {
  const g = new THREE.SphereGeometry(1, 24, 14), p = g.attributes.position;
  for (let i = 0; i < p.count; i++) {
    const x = p.getX(i), y = p.getY(i), z = p.getZ(i), a = Math.atan2(x, z), f = Math.cos(a);       // f = 1 delante, −1 detrás
    const low = f > 0 ? side + (front - side) * Math.min(1, f * 1.5) ** 1.4 : side + (back - side) * Math.min(1, -f * 1.4);
    const w = 1 + lump / 0.1 * (Math.sin(a * 9 + y * 4) + 0.6 * Math.sin(a * 17 - y * 7));
    let yy = 1.638 + y * (0.11 + grow) * (y > 0 ? Math.max(1, w) : 1), k = Math.max(0.98, w);
    if (yy < low) { k = Math.max(0, 1 - ((low - 1.638) / 0.12) ** 2) ** 0.36 / Math.max(0.05, Math.hypot(x, z)); yy = low; if (y < -0.75) k *= 0.9; }
    const up = quiff * Math.max(0, f) * Math.max(0, y);
    if (yy > low && y > 0) k *= Math.max(0.02, Math.hypot(x, z)) ** -0.28;      // más lleno por arriba, como la cabeza
    p.setXYZ(i, x * k * (0.089 + grow), yy + up, -0.002 + z * k * (0.107 + grow) + up * 0.5);
  }
  s.add(g, shade(rgb));
}
// Melena: cae por detrás y por los lados, dejando la cara libre.
function mane(s, rgb, low, wide = 0.112) {
  const ring = (y, w, d, z) => [y, w, d, z];
  s.loft([ring(low, wide * 0.8, 0.045, -0.085), ring(low + 0.05, wide, 0.062, -0.078), ring((low + 1.6) / 2, wide * 1.04, 0.075, -0.06), ring(1.6, 0.108, 0.1, -0.02), ring(1.68, 0.1, 0.105, -0.01)],
    (n, y) => mul(rgb, 0.9 + 0.22 * Math.abs(Math.sin((n.x * 5 + y * 3)))), 22, { from: TAU * 0.2, arc: TAU * 0.6, caps: false });
  s.loft([ring(low + 0.02, wide * 0.72, 0.03, -0.07), ring(1.6, 0.095, 0.085, -0.02)], mul(rgb, 0.6), 12, { from: TAU * 0.2, arc: TAU * 0.6, caps: false });
}
function hair(s, rand, rgb, woman) {
  const kind = woman ? pick(rand, ["long", "long", "bob", "bun", "tail", "afro"]) : pick(rand, ["short", "short", "quiff", "cap", "beanie", "bald", "bun"]);
  const beard = () => { s.loft([[1.488, 0.03, 0.034, 0.05], [1.508, 0.056, 0.058, 0.04], [1.535, 0.074, 0.08, 0.026], [1.565, 0.0835, 0.0945, 0.014], [1.6, 0.087, 0.09, 0.006]], rgb, 16, { square: 0.92, from: -TAU * 0.27, arc: TAU * 0.54 });
    s.ball(0.021, 0.0065, 0.01, 0, 1.561, 0.107, [0.24, 0.09, 0.08], 1); };
  if (kind === "afro") { hairCap(s, rgb, { front: 1.7, side: 1.57, back: 1.5, grow: 0.055, lump: 0.007 }); return; }
  if (kind === "bald") { beard(); return; }
  if (kind === "cap" || kind === "beanie") {
    const c = pick(rand, TOPS), dark = mul(c, 0.7);
    hairCap(s, rgb, { front: 1.69, side: 1.6, back: 1.54, grow: 0.006 });
    hairCap(s, c, { front: 1.683, side: 1.665, back: 1.645, grow: 0.018, lump: 0, quiff: kind === "cap" ? 0.012 : 0 });
    if (kind === "cap") {                              // visera curvada, con su costura
      const row = (z, w, y) => Array.from({ length: 7 }, (_, i) => { const u = i / 3 - 1; return [u * w, y - u * u * 0.018, z - u * u * 0.045]; });
      const R = [row(0.108, 0.084, 1.69), row(0.15, 0.082, 1.688), row(0.187, 0.066, 1.678)];
      for (let r = 0; r < 2; r++) for (let i = 0; i < 6; i++) { s.quad(R[r][i], R[r][i + 1], R[r + 1][i + 1], R[r + 1][i], dark); }
      s.ball(0.009, 0.005, 0.009, 0, 1.768, -0.003, dark, 0);
    } else s.loft([[1.655, 0.108, 0.127, -0.002], [1.664, 0.113, 0.132, -0.002], [1.694, 0.112, 0.131, -0.002], [1.702, 0.105, 0.124, -0.002]], (n) => mul(c, 1.05 + 0.18 * Math.sin(Math.atan2(n.x, n.z) * 24)), 24, { caps: false });
    if (rand() < 0.35 && !woman) beard();
    return;
  }
  if (kind === "bob") { hairCap(s, rgb, { front: 1.675, side: 1.56, back: 1.52, grow: 0.018 }); mane(s, rgb, 1.47, 0.108); return; }
  if (kind === "long") { hairCap(s, rgb, { front: 1.69, side: 1.58, back: 1.53, grow: 0.014 }); mane(s, rgb, 1.3); return; }
  hairCap(s, rgb, kind === "quiff" ? { front: 1.7, side: 1.625, back: 1.56, grow: 0.01, quiff: 0.035, lump: 0.006 } : { front: 1.695, side: woman ? 1.6 : 1.61, back: 1.545, grow: 0.011, lump: woman ? 0.002 : 0.006 });
  if (kind === "bun") { s.ball(0.047, 0.042, 0.045, 0, 1.765, -0.065, rgb, 2); s.loft([[1.737, 0.03, 0.03, -0.055], [1.748, 0.034, 0.034, -0.058]], mul(rgb, 0.5), 10); }
  if (kind === "tail") { s.ball(0.022, 0.022, 0.018, 0, 1.69, -0.125, mul(rgb, 0.5), 1); s.sweep([[0, 1.69, -0.13], [0.005, 1.665, -0.172], [0.01, 1.57, -0.185], [0, 1.46, -0.165], [-0.005, 1.39, -0.16]], [0.018, 0.034, 0.036, 0.026, 0.004], rgb, 8); }
  if (!woman && rand() < 0.3) beard();
}
function headphones(s) {
  const band = Array.from({ length: 13 }, (_, i) => { const a = Math.PI * i / 12; return [Math.cos(a) * 0.113, 1.625 + Math.sin(a) * 0.148, 0.002]; });
  s.sweep(band, band.map((_, i) => (i > 2 && i < 10 ? 0.013 : 0.007)), [0.05, 0.05, 0.055], 6);
  for (const sx of [-1, 1]) {
    s.ball(0.02, 0.043, 0.038, sx * 0.106, 1.62, 0.002, [0.025, 0.025, 0.028], 1);
    s.lathe([[0, 0.02], [0.022, 0.02], [0.033, 0.014], [0.037, 0], [0.037, -0.01]], (g) => g.rotateZ(-sx * Math.PI / 2).translate(sx * 0.118, 1.62, 0.002), [0.11, 0.11, 0.12], 14);
  }
}
// Piernas (L) y de cadera arriba (U). Devuelve dónde quedan las manos.
function body(U, L, { rand, woman, skin, hairs, arms, outfit, pose, sw, slim, rows, dress, flatOf, look }) {
  let { top, pants, shoes, sleeve, face, hands } = look;
  // tronco: [altura, medio ancho, medio fondo, hacia delante]
  const torso = woman ? [[0.85, 0.176, 0.118, -0.012], [0.92, 0.172, 0.116, -0.012], [0.99, 0.146, 0.099, -0.004], [1.07, 0.126, 0.09, 0.002], [1.15, 0.134, 0.096, 0.008], [1.23, 0.146, 0.116, 0.02], [1.29, 0.151, 0.112, 0.016], [1.36, 0.158, 0.09, 0], [1.41, 0.146, 0.074, -0.006], [1.445, 0.1, 0.062, -0.006], [1.47, 0.056, 0.054, -0.002], [1.482, 0.05, 0.05, 0]]
    : [[0.85, 0.171, 0.112, 0], [0.92, 0.167, 0.11, 0], [1.0, 0.158, 0.105, 0.002], [1.08, 0.158, 0.106, 0.004], [1.18, 0.171, 0.113, 0.006], [1.28, 0.184, 0.117, 0.006], [1.36, 0.19, 0.103, 0], [1.415, 0.176, 0.085, -0.004], [1.452, 0.115, 0.07, -0.006], [1.478, 0.063, 0.058, -0.002], [1.49, 0.055, 0.054, 0]];
  // --- piernas: del muslo al tobillo de una pieza, y el calzado con su suela
  const wide = 0.1 + rand() * 0.05, step = (rand() - 0.5) * 0.12, shorts = outfit === "rave" && rand() < 0.5, bare = dress || shorts ? skin : pants, thick = slim > 1.2 ? 1.1 : 1, striped = typeof bare === "function";
  const along = (a, b, k) => a.map((c, i) => c + (b[i] - c) * k);
  for (const sx of [-1, 1]) {
    const hip = [sx * 0.076, 0.9, 0], knee = [sx * (wide + 0.008), 0.49, 0.045], foot = [sx * wide, 0.075, sx * step];
    const full = [[hip, 0.07], [along(hip, knee, 0.2), 0.076], [along(hip, knee, 0.45), 0.076], [along(hip, knee, 0.88), 0.06], [knee, 0.056], [along(knee, foot, 0.14), 0.054], [along(knee, foot, 0.4), bare === skin ? 0.053 : 0.055], [along(knee, foot, 0.8), bare === skin ? 0.036 : 0.047], [along(knee, foot, 0.97), bare === skin ? 0.034 : 0.05]];
    if (striped) {                                     // medias de rayas y vendas: una fila de cada color
      const n = rows * 2, pt = (k) => (k < 0.5 ? along(hip, knee, k * 2) : along(knee, foot, k * 2 - 1)), rad = (k) => 0.082 - 0.043 * k;
      L.sweep(Array.from({ length: n + 1 }, (_, i) => pt(i / n)), Array.from({ length: n + 1 }, (_, i) => rad(i / n)), bare, 10);
    } else L.sweep(full.map(([p]) => p), full.map(([, r]) => r * thick), bare, 10);
    if (shorts) L.sweep([hip, along(hip, knee, 0.4), along(hip, knee, 0.8)], [0.075, 0.086, 0.083], flatOf(pants), 10);
    const [fx, , fz] = foot, S = flatOf(shoes), sole = shoes === WHITE || outfit === "casual" && rand() < 0.7 ? [0.5, 0.5, 0.5] : mul(S, 0.6);
    L.loft([[0.001, 0.041, 0.125, fz + 0.045, fx], [0.012, 0.047, 0.133, fz + 0.046, fx], [0.03, 0.046, 0.131, fz + 0.045, fx]], sole, 14, { square: 0.75 });
    L.loft([[0.03, 0.043, 0.125, fz + 0.043, fx], [0.055, 0.042, 0.112, fz + 0.032, fx], [0.078, 0.039, 0.082, fz + 0.008, fx], [0.105, 0.037, 0.05, fz - 0.012, fx], [0.125, 0.036, 0.044, fz - 0.008, fx]], S, 14, { square: 0.85 });
    if (outfit === "elf") { L.sweep([[fx, 0.05, fz + 0.15], [fx, 0.065, fz + 0.2], [fx, 0.105, fz + 0.2]], [0.03, 0.018, 0.008], S, 7); L.ball(0.02, 0.02, 0.02, fx, 0.12, fz + 0.195, GOLD, 1); }
  }
  L.loft([[0.8, 0.12, 0.085], [0.84, 0.147, 0.095, -0.004], [0.89, 0.15, 0.096, -0.006], [0.95, 0.14, 0.09, -0.004]], flatOf(pants), 16);

  // --- tronco y brazos
  // Ropa de calle: camiseta (lisa o con dibujo), de tirantes, sudadera con capucha o camisa abierta.
  const street = outfit === "casual" && !dress, style = street ? pick(rand, woman ? ["tee", "print", "tank", "hoodie", "shirt"] : ["tee", "print", "print", "hoodie", "shirt"]) : "tee";
  const under = pick(rand, [[0.4, 0.4, 0.42], BLACK, [0.3, 0.3, 0.32]]), accent = pick(rand, TOPS.filter((c) => c !== top));
  if (style === "tank") sleeve = false; if (style === "hoodie" || style === "shirt") sleeve = true;
  const armless = style === "tank" || (outfit === "rave" && woman);
  if (!["gift", "pumpkin", "tree"].includes(outfit)) {
    if (typeof top !== "function") {
      const grow = style === "hoodie" ? 0.012 : 0.003, body = torso.map(([y, w, d, z], i) => [y, w + (i > 8 ? 0 : grow), d + (i > 8 ? 0 : grow), z]);
      body[0][1] += 0.007; body[0][2] += 0.009; body[1][1] += 0.004; body[1][2] += 0.005;      // el bajo, algo suelto: el tronco se mueve sobre las piernas
      U.loft([[0.835, body[0][1] + 0.003, body[0][2] + 0.003, body[0][3]], ...body], (n, y) => mul(top, 1 - 0.1 * Math.max(0, Math.sin(y * 55 + n.x * 5)) * (y < 1.12 ? 1 : 0.3)), 18, { square: 0.9 });
      if (!sleeve && !dress) U.loft([[0.832, body[0][1] + 0.006, body[0][2] + 0.006, body[0][3]], [0.85, body[0][1] + 0.006, body[0][2] + 0.006, body[0][3]]], mul(top, 0.75), 18, { square: 0.9, caps: false });
      const band = (y0, y1, half, rgb, out = 0.004) => {            // un trozo de tela sobre el pecho
        const g = (y) => { const k = Math.max(1, body.findIndex((r) => r[0] >= y)), a = body[k - 1], b = body[k], t = (y - a[0]) / (b[0] - a[0]); return [y, a[1] + (b[1] - a[1]) * t + out, a[2] + (b[2] - a[2]) * t + out, a[3] + (b[3] - a[3]) * t]; };
const k = Math.min(9, Math.max(1, Math.round(half / TAU * 18)));      // mismos cortes que la prenda: así no la atraviesa
        U.loft([g(y0), ...body.filter((r) => r[0] > y0 && r[0] < y1).map((r) => g(r[0])), g(y1)], rgb, 2 * k, { square: 0.9, from: -k * TAU / 18, arc: 2 * k * TAU / 18, caps: false });
      };
      if (style === "print") { if (rand() < 0.5) { band(1.16, 1.33, 0.7, accent); band(1.19, 1.3, 0.35, WHITE, 0.007); } else for (const y of [1.14, 1.2, 1.26]) band(y, y + 0.03, Math.PI, accent, 0.003); }
      if (style === "shirt") { band(0.86, 1.45, 0.42, under); for (const sx of [-1, 1]) U.tri([sx * 0.02, 1.47, 0.062], [sx * 0.085, 1.455, 0.05], [sx * 0.055, 1.395, 0.098], mul(top, 1.25)); }
      if (style === "hoodie") {
        band(0.95, 1.08, 0.62, mul(top, 0.8), 0.01); band(0.838, 0.875, Math.PI, mul(top, 0.72), 0.004);
        U.sweep(Array.from({ length: 13 }, (_, i) => { const a = TAU * (0.12 + 0.76 * i / 12); return [Math.sin(a) * 0.088, 1.475 - 0.018 * Math.cos(a), Math.cos(a) * 0.075 - 0.012]; }), Array.from({ length: 13 }, (_, i) => 0.018 + 0.026 * Math.sin(Math.PI * i / 12)), mul(top, 0.9), 8);
        for (const sx of [-1, 1]) U.sweep([[sx * 0.03, 1.445, 0.08], [sx * 0.034, 1.35, 0.128], [sx * 0.032, 1.29, 0.133]], [0.004, 0.004, 0.005], WHITE, 5);
      }
      if (["tee", "print"].includes(style) && ["casual", "rave", "zombie"].includes(outfit)) U.loft([[1.462, 0.072, 0.064, -0.002], [1.478, 0.066, 0.061, -0.001], [1.484, 0.058, 0.056, 0]], mul(top, 0.72), 16, { caps: false });
    } else for (let i = 0; i < 17; i++) {              // vendas: el tronco, fila a fila
      const ring = (y) => { const k = Math.max(1, torso.findIndex((r) => r[0] >= y)), [a, b] = [torso[k - 1], torso[k]], t = (y - a[0]) / (b[0] - a[0]); return a.map((v, q) => (q ? v + (b[q] - v) * t : y)); };
      const a = ring(0.86 + i / 17 * 0.62), b = ring(0.86 + (i + 1) / 17 * 0.62); if (i % 2) { a[1] += 0.004; a[2] += 0.004; b[1] += 0.004; b[2] += 0.004; }
      U.loft([a, b], top({ y: 0 }, 0, i), 16, { caps: false });
    }
  }
  const at = [];
  arms.forEach(([e, m], i) => {
    const sx = i ? -1 : 1, j = () => (pose === "dj" ? 0 : (rand() - 0.5) * 0.07), elbow = [sx * (e[0] + j()), e[1] + j(), e[2] + j()], hand = [sx * (m[0] + j()), m[1] + j(), m[2] + j()];
    const cloth = outfit === "gift" ? pants : top, shoulder = [sx * sw * 0.9, 1.395, -0.002], inner = [sx * sw * 0.62, 1.4, -0.004], G = 0.95 * slim, H = flatOf(hands);
    if (typeof cloth === "function") {                 // vendas
      const n = rows * 2, pt = (k) => (k < 0.5 ? along(shoulder, elbow, k * 2) : along(elbow, hand, k * 2 - 1));
      U.sweep(Array.from({ length: n + 1 }, (_, q) => pt(q / n)), Array.from({ length: n + 1 }, (_, q) => (0.05 - 0.02 * q / n) * slim), cloth, 9);
    } else {
      const arm = [[inner, 0.028], [along(inner, shoulder, 0.65), 0.045], [along(shoulder, elbow, 0.08), 0.053], [along(shoulder, elbow, 0.3), 0.05], [along(shoulder, elbow, 0.85), 0.04], [elbow, 0.039], [along(elbow, hand, 0.18), 0.041], [along(elbow, hand, 0.6), 0.033], [along(elbow, hand, 0.94), 0.025]];
      const draw = (list, extra, rgb) => U.sweep(list.map(([p]) => p), list.map(([, r]) => (r + extra) * G), rgb, 9);
      if (sleeve) { draw(arm, 0.007, cloth); U.sweep([along(elbow, hand, 0.86), along(elbow, hand, 0.96)], [0.036 * G, 0.035 * G], mul(cloth, 0.75), 9); }
      else {
        draw(arm, 0, H);
        if (!armless) { const hem = along(shoulder, elbow, 0.62); U.sweep([inner, along(inner, shoulder, 0.65), along(shoulder, elbow, 0.08), along(shoulder, elbow, 0.3), hem], [0.03 * G, 0.052 * G, 0.06 * G, 0.061 * G, 0.06 * G], cloth, 10); U.sweep([along(shoulder, elbow, 0.58), along(shoulder, elbow, 0.63)], [0.0615 * G, 0.0615 * G], mul(cloth, 0.75), 10); }
        else U.ball(0.056 * G, 0.056 * G, 0.052 * G, shoulder[0], shoulder[1], shoulder[2], cloth, 1);
      }
    }
    // mano: palma, dedos y pulgar; abierta con los brazos en alto, cerrada si no
    const dir = new THREE.Vector3(...hand).sub(new THREE.Vector3(...elbow)).normalize(), side = new THREE.Vector3(sx, 0, 0).addScaledVector(dir, -sx * dir.x).normalize(), palm = dir.clone().cross(side).multiplyScalar(-sx);
    const to = (f, l, d) => new THREE.Vector3(...hand).addScaledVector(dir, f).addScaledVector(side, l).addScaledVector(palm, d).toArray(), open = m[1] > 1.7 && pose !== "phone";
    U.sweep([to(-0.025, 0, 0), to(0.005, 0, 0), to(0.04, 0, 0), to(0.06, 0, 0.004)], [0.025, 0.031, 0.034, 0.026], H, 8);
    if (open) for (let f = 0; f < 4; f++) { const l = (f - 1.5) * 0.0165, k = [0.05, 0.062, 0.058, 0.045][f]; U.sweep([to(0.045, l, 0), to(0.055 + k * 0.6, l * 1.35, 0.004), to(0.055 + k, l * 1.5, 0.012)], [0.0095, 0.0085, 0.006], H, 5); }
    else U.sweep([to(0.05, -0.022, 0.012), to(0.062, 0, 0.018), to(0.05, 0.022, 0.012)], [0.017, 0.021, 0.017], H, 7);
    U.sweep([to(0.01, -0.024, 0.004), to(0.035, -0.043, 0.012), to(0.058, open ? -0.05 : -0.03, 0.024)], [0.012, 0.011, 0.008], H, 5);
    at.push(hand);
  });
  U.sweep([[0, 1.43, -0.012], [0, 1.48, -0.006], [0, 1.55, 0.004]], [0.056, 0.049, 0.049], flatOf(face), 12);
  if (!["sheet", "reaper", "jack"].includes(outfit)) face_(U, flatOf(face), outfit === "zombie" ? [0.5, 0.5, 0.4] : INK, mul(hairs, 0.8), woman && outfit !== "mummy" && face === skin ? [0.36, 0.045, 0.06] : undefined);
  return at;
}
function skirt(U, top) {
  U.loft([[0.56, 0.235, 0.19], [0.6, 0.228, 0.183], [0.75, 0.202, 0.155], [0.88, 0.182, 0.13, -0.01], [0.95, 0.17, 0.116, -0.01]], (n, y) => mul(top, 1 - 0.22 * Math.max(0, 0.95 - y) * (1 + Math.sin(Math.atan2(n.x, n.z) * 9))), 27, { caps: false });
}
function sunglasses(U) {
  for (const sx of [-1, 1]) { U.ball(0.03, 0.022, 0.009, sx * 0.035, 1.635, 0.111, INK, 2); U.sweep([[sx * 0.06, 1.642, 0.1], [sx * 0.092, 1.64, 0.04], [sx * 0.094, 1.632, -0.01]], [0.004, 0.004, 0.003], INK, 4); }
  U.box(0.016, 0.006, 0.006, 0, 1.641, 0.115, INK);
}
function cup(U, x, y, z) {
  U.turn([[0, y - 0.03], [0.027, y - 0.03], [0.037, y + 0.09], [0.039, y + 0.092], [0.035, y + 0.09], [0.034, y + 0.075], [0, y + 0.075]], x, z + 0.045, [0.45, 0.05, 0.05], 14);
}
return { hair, headphones, body, skirt, sunglasses, cup };
}
