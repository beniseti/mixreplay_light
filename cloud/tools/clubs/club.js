// El club de los vídeos de «Mixlight para clubs»: sala, equipo y barras. Metros, z hacia arriba; la cabina está
// al fondo (y = 0) y mira hacia la pista (+y).
import { V, Scene } from "./pt.js";
import * as K from "./kit.js";
import { booth, speaker } from "/web/gear-hd.js";

export const W = 6, D = 11.6, H = 4.1, Z = 3.25;                        // medio ancho, fondo, techo, cable de las barras
const cl = (x) => Math.max(0, Math.min(1, x)), io = (x) => x * x * (3 - 2 * x);
export const ease = (t, a, b) => io(cl((t - a) / (b - a))), mix = (a, b, t) => a + (b - a) * t;
export const hex = (h, k = 1) => [1, 3, 5].map((i) => Math.pow(parseInt(h.slice(i, i + 2), 16) / 255, 2.2) * k);

// ---- barras: solo formas que salen con las piezas de verdad (rectas de 15 en 15 cm)
export const ROWS = [2.9, 4.35, 5.8, 7.25, 8.7];
export const BARS = [];
ROWS.forEach((y, i) => {
  for (const s of [-1, 1]) BARS.push({ g: `t${i}`, kind: "top", a: [s * 0.1, y, Z - 0.03], x: [s, 0, 0], z: [0, 0, -1], len: 3, row: i, s });
  for (const s of [-1, 1]) BARS.push({ g: `w${i}`, kind: "wall", a: [s * (W - 0.03), y, 0.45], x: [0, 0, 1], z: [-s, 0, 0], len: 2.4, row: i, s });
});
const EQ = [0.9, 1.5, 2.1, 1.5, 2.4, 2.7, 2.4, 1.5, 2.1, 1.5, 0.9];     // como el logo: barras de un ecualizador
EQ.forEach((len, i) => BARS.push({ g: `e${Math.abs(i - 5) >> 1}`, kind: "eq", a: [(i - 5) * 0.52, 0.09, 0.62], x: [0, 0, 1], z: [0, 1, 0], len, i }));
for (const s of [-1, 1]) BARS.push({ g: "st", kind: "stage", a: [s * 0.03, 3.03 - 0.6, 0.21], x: [s, 0, 0], z: [0, 1, 0], len: 2.7, s });
export const GROUPS = [...new Set(BARS.map((b) => b.g))];

// ---- modelos de la web pasados al trazador
function put(sc, obj, at, mode, clay, face = 1) {
  obj.updateMatrixWorld(true);
  const cache = put.mats = put.mats || new Map(); if (cache.sc !== sc) { cache.clear(); cache.sc = sc; }
  const w = (p) => [at[0] - face * p[0], at[1] + face * p[2], at[2] + p[1]], n3 = (p) => [-face * p[0], face * p[2], p[1]];
  obj.traverse((o) => {
    if (!o.isMesh) return;
    const g = o.geometry.index ? o.geometry.toNonIndexed() : o.geometry, p = g.attributes.position, n = g.attributes.normal, c = g.attributes.color, u = g.attributes.uv;
    const e = o.matrixWorld.elements, tx = (a, w1) => [0, 1, 2].map((r) => e[r] * a[0] + e[4 + r] * a[1] + e[8 + r] * a[2] + (w1 ? e[12 + r] : 0));
    const lit = o.material.isMeshBasicMaterial, map = o.material.map, by = new Map();
    for (let i = 0; i < p.count; i += 3) {
      let key = "map", m;
      if (clay) key = "clay";
      else if (!map) {
        const q = [0, 1, 2].map((k) => { let v = 0; for (let j = 0; j < 3; j++) v += c.getComponent(i + j, k) / 3; if (!lit) v = Math.max(0.006, v); return v < 0.004 ? 0 : Math.exp(Math.round(Math.log(v) * 4) / 4); });
        key = (lit ? "L" : "S") + q.map((v) => v.toFixed(4)).join();
        if (!cache.has(key)) { const hi = Math.max(...q); cache.set(key, sc.mat(lit ? { c: V.mul(q, 0.5), t: 5 } : { c: q, r: hi > 0.09 ? 0.36 : 0.62, m: hi > 0.09 && hi - Math.min(...q) < 0.05 ? 1 : 0 })); }
      } else if (!cache.has(key)) cache.set(key, sc.mat({ c: [0.55, 0.55, 0.55], t: 4 }));
      m = clay || cache.get(key);
      if (!by.has(m)) by.set(m, [[], []]);
      const [P, N] = by.get(m);
      for (let j = 0; j < 3; j++) {
        P.push(...w(tx([p.getX(i + j), p.getY(i + j), p.getZ(i + j)], 1)));
        if (map && !clay) N.push(u.getX(i + j), u.getY(i + j), 0); else N.push(...V.norm(n3(tx([n.getX(i + j), n.getY(i + j), n.getZ(i + j)], 0))));
      }
    }
    for (const [m, [P, N]] of by) sc.add({ pos: new Float32Array(P), nor: new Float32Array(N) }, null, m);
  });
}
// caja con el canto redondeado (bisel), para que las aristas cojan brillo
function rbox(sc, c, s, m, b = 0.012) {
  const h = s.map((v) => v / 2), P = [], N = [];
  const f = (a, q) => { const n = V.norm(V.cross(V.sub(q[1], q[0]), V.sub(q[2], q[0]))), k = V.dot(n, a) < 0 ? [q[0], q[3], q[2], q[1]] : q; for (const i of [0, 1, 2, 0, 2, 3]) { P.push(...V.add(c, k[i])); N.push(...V.norm(a)); } };
  for (let a = 0; a < 3; a++) for (const s1 of [-1, 1]) {
    const [u, v] = [(a + 1) % 3, (a + 2) % 3], at = (x, y, z) => { const p = [0, 0, 0]; p[a] = x; p[u] = y; p[v] = z; return p; }, n = at(s1, 0, 0);
    f(n, [at(s1 * h[a], -h[u] + b, -h[v] + b), at(s1 * h[a], h[u] - b, -h[v] + b), at(s1 * h[a], h[u] - b, h[v] - b), at(s1 * h[a], -h[u] + b, h[v] - b)]);
    for (const s2 of [-1, 1]) f(at(s1, s2, 0), [at(s1 * h[a], s2 * (h[u] - b), -h[v] + b), at(s1 * h[a], s2 * (h[u] - b), h[v] - b), at(s1 * (h[a] - b), s2 * h[u], h[v] - b), at(s1 * (h[a] - b), s2 * h[u], -h[v] + b)]);
  }
  sc.add({ pos: new Float32Array(P), nor: new Float32Array(N) }, null, m);
}
const cyl = (sc, a, b, r, m, n = 28) => K.cyl(sc, a, b, r, m, n);
const bar4 = (sc, f, len, m, w = 0.0105, h = 0.021) => {                  // canal de la barra: espalda y dos paredes
  const P = (s, y, z) => [0, 1, 2].map((i) => f.a[i] + f.x[i] * s + f.y[i] * y + f.z[i] * z), q = (a, b, c, d) => K.quad(sc, a, b, c, d, m);
  q(P(0, w, 0), P(len, w, 0), P(len, -w, 0), P(0, -w, 0));
  for (const s of [-1, 1]) { q(P(0, s * w, 0), P(len, s * w, 0), P(len, s * w, h), P(0, s * w, h)); q(P(0, s * w, h), P(len, s * w, h), P(len, s * w * 0.72, h), P(0, s * w * 0.72, h)); }
  for (const e of [0, len]) q(P(e, -w, 0), P(e, w, 0), P(e, w, h), P(e, -w, h));
  return P;
};

export function club(o = {}) {
  const sc = new Scene(), clay = o.mode === "clay", work = o.mode === "work", night = o.mode === "night", M = {};
  const m = (n, q, c) => (M[n] = sc.mat(clay ? { c: c || [0.74, 0.735, 0.72], r: 0.85, f: 0.02 } : q));
  m("floor", { c: night ? [0.13, 0.13, 0.135] : [0.27, 0.262, 0.25], r: night ? 0.16 : 0.24, f: 0.05, t: 1 }, [0.62, 0.615, 0.6]);
  m("wall", { c: [0.2, 0.195, 0.2], r: 0.85, t: 2 }); m("slat", { c: [0.075, 0.07, 0.068], r: 0.55 }); m("panel", { c: [0.02, 0.02, 0.022], r: 0.8 });
  m("ceil", { c: [0.09, 0.09, 0.095], r: 0.9 }); m("wood", { c: [0.23, 0.125, 0.06], r: 0.4, t: 3 }); m("blk", { c: [0.02, 0.02, 0.022], r: 0.38 }); m("rub", { c: [0.012, 0.012, 0.013], r: 0.7 });
  m("alu", { c: [0.52, 0.53, 0.55], r: 0.34, m: 1 }); m("steel", { c: [0.6, 0.61, 0.63], r: 0.26, m: 1 }); m("duct", { c: [0.3, 0.31, 0.32], r: 0.42, m: 1 });
  m("sofa", { c: [0.06, 0.02, 0.018], r: 0.6 }); m("glass", { c: [0.05, 0.09, 0.05], r: 0.12, f: 0.06 }); m("amber", { c: [0.2, 0.08, 0.02], r: 0.12, f: 0.06 }); m("pla", { c: [0.026, 0.026, 0.03], r: 0.42 });
  m("or", { c: hex("#F0632F"), r: 0.45 }); m("dif", { c: [0.8, 0.8, 0.78], r: 0.5 }); m("yel", { c: [0.75, 0.42, 0.03], r: 0.45 }); m("foam", { c: [0.035, 0.035, 0.037], r: 0.95 }); m("card", { c: [0.45, 0.31, 0.19], r: 0.8 });
  const flat = (a, b, c, d, k) => K.quad(sc, a, b, c, d, k);

  // sala
  flat([-W, 0, 0], [W, 0, 0], [W, D, 0], [-W, D, 0], M.floor);
  if (clay) {
    const t = 0.22; K.box(sc, [0, -t / 2, H / 2 - 0.05], [2 * W + 2 * t, t, H + 0.1], M.wall); for (const s of [-1, 1]) K.box(sc, [s * (W + t / 2), D / 2, (s > 0 ? H : H) / 2 - 0.05], [t, D, H + 0.1], M.wall);
    K.box(sc, [0, D / 2 - t / 2, -0.06], [2 * W + 2 * t, D + t, 0.1], M.wall); M.bg = sc.mat({ c: [0.5, 0.5, 0.505], r: 0.95, f: 0 }); flat([-60, -60, -0.12], [60, -60, -0.12], [60, 60, -0.12], [-60, 60, -0.12], M.bg);
  } else {
    flat([W, 0, 0], [-W, 0, 0], [-W, 0, H], [W, 0, H], M.wall); flat([-W, 0, 0], [-W, D, 0], [-W, D, H], [-W, 0, H], M.wall); flat([W, D, 0], [W, 0, 0], [W, 0, H], [W, D, H], M.wall);
    flat([-W, D, H], [W, D, H], [W, 0, H], [-W, 0, H], M.ceil); if (night) flat([-W, D, 0], [W, D, 0], [W, D, H], [-W, D, H], M.wall);
    for (const s of [-1, 1]) K.box(sc, [s * (W - 0.012), D / 2, 0.07], [0.024, D, 0.14], M.blk);
  }
  // fondo de listones, y paneles acústicos en los lados entre barra y barra
  K.box(sc, [0, 0.012, 1.95], [7.2, 0.024, 3.3], M.panel); if (!clay) for (let i = 0; i < 90; i++) K.box(sc, [-3.56 + i * 0.08, 0.036, 1.95], [0.042, 0.036, 3.3], M.slat);
  for (const s of [-1, 1]) for (const y of [...ROWS.slice(0, 4).map((v) => v + 0.725), 2.0]) rbox(sc, [s * (W - 0.03), y, 1.75], [0.06, y < 2.5 ? 1.1 : 1.05, 1.9], M.foam, 0.012);

  // escenario, cabina y sonido
  rbox(sc, [0, 1.22, 0.2], [5.7, 2.4, 0.4], M.blk, 0.01); if (!clay) K.box(sc, [0, 2.425, 0.385], [5.7, 0.012, 0.025], M.alu);
  for (const s of [-1, 1]) rbox(sc, [s * 3.15, 2.1, 0.1], [0.5, 0.6, 0.2], M.blk, 0.01);
  const c = clay ? M.wall : 0; put(sc, booth(2.5, 0.8, 1.02, () => {}), [0, 1.55, 0.4], 0, c);
  for (const s of [-1, 1]) { put(sc, speaker(0.72, 0.7, 1.75, () => {}), [s * 4.05, 1.0, 0.62], 0, c); rbox(sc, [s * 4.05, 1.0, 0.31], [1.25, 0.85, 0.6], M.blk, 0.02); if (!clay) { K.quad(sc, [s * 4.05 + 0.56, 1.43, 0.08], [s * 4.05 - 0.56, 1.43, 0.08], [s * 4.05 - 0.56, 1.43, 0.55], [s * 4.05 + 0.56, 1.43, 0.55], M.foam); } }

  // barra de copas a la derecha, sofá corrido y mesas a la izquierda
  { const x = W - 1.25, y = 8.0, L = 4.2; rbox(sc, [x, y, 0.54], [0.5, L, 1.04], M.slat); if (!clay) for (let i = 0; i < 34; i++) K.box(sc, [x - 0.265, y - L / 2 + 0.1 + i * 0.1235, 0.55], [0.03, 0.06, 0.96], M.wood); rbox(sc, [x - 0.03, y, 1.085], [0.68, L + 0.1, 0.05], M.wood, 0.008);
    for (let i = 0; i < 5; i++) { const q = [x - 0.72, y - 1.6 + i * 0.8]; cyl(sc, [...q, 0.76], [...q, 0.81], 0.17, M.sofa, 36); cyl(sc, [...q, 0.02], [...q, 0.76], 0.022, M.steel); cyl(sc, [...q, 0], [...q, 0.025], 0.19, M.steel, 36); K.torus(sc, [...q, 0.3], [0, 0, 1], 0.14, 0.01, M.steel); }
  }
  { const x = -W + 0.42, y = 8.0, L = 4.2; rbox(sc, [x, y, 0.22], [0.72, L, 0.4], M.sofa, 0.04); for (let i = 0; i < 6; i++) rbox(sc, [x - 0.27, y - L / 2 + 0.35 + i * 0.7, 0.66], [0.16, 0.69, 0.5], M.sofa, 0.05);
    for (const k of [-1.3, 0, 1.3]) { const q = [x + 0.85, y + k]; cyl(sc, [...q, 0.68], [...q, 0.71], 0.29, M.blk, 48); cyl(sc, [...q, 0.02], [...q, 0.68], 0.025, M.steel); cyl(sc, [...q, 0], [...q, 0.02], 0.2, M.blk, 36); } }

  // techo: dos truss, conducto de ventilación y bandeja de cables
  if (!clay) {
    for (const y of [3.6, 8.0]) { const z = 3.78, g = 0.13, x0 = -5.4, n = 21; for (const a of [-1, 1]) for (const b of [-1, 1]) cyl(sc, [-5.4, y + b * g, z + a * g], [5.4, y + b * g, z + a * g], 0.024, M.alu, 14);
      for (let i = 0; i < n; i++) { const p = x0 + 10.8 * i / n, q = x0 + 10.8 * (i + 1) / n, k = i % 2 ? 1 : -1; for (const b of [-1, 1]) cyl(sc, [p, y + b * g, z + k * g], [q, y + b * g, z - k * g], 0.011, M.alu, 8); cyl(sc, [p, y + k * g, z - g], [q, y - k * g, z - g], 0.011, M.alu, 8); }
      for (const x of [-4.4, 0, 4.4]) cyl(sc, [x, y, z + g], [x, y, H], 0.012, M.blk, 10); }
    cyl(sc, [-4.5, 0.05, 3.62], [-4.5, D, 3.62], 0.24, M.duct, 40); for (let y = 1; y < D; y += 1.1) cyl(sc, [-4.5, y, 3.62], [-4.5, y + 0.04, 3.62], 0.252, M.duct, 40);
    K.box(sc, [4.7, D / 2, 3.7], [0.3, D, 0.05], M.blk);
  }
  // luz de trabajo: tubos en el techo
  const L0 = sc.light.bind(sc); M.off = sc.mat({ c: clay ? [0.7, 0.7, 0.7] : [0.42, 0.42, 0.42], r: 0.6 });
  for (const x of [-2.6, 2.6]) for (const y of [2.2, 5.6, 9.0]) if (!clay) { rbox(sc, [x, y, H - 0.05], [0.24, 1.5, 0.08], M.blk, 0.01); const p = [x + 0.09, y - 0.7, H - 0.095]; if (work) { L0(p, [-0.18, 0, 0], [0, 1.4, 0], [62, 59, 54]); sc.keys = 0; } else flat(p, V.add(p, [0, 1.4, 0]), V.add(p, [-0.18, 1.4, 0]), V.add(p, [-0.18, 0, 0]), M.off); }

  // cables de acero de pared a pared y controladores
  const wires = o.wires ?? 1; if (!clay && wires > 0) ROWS.forEach((y, i) => { const q = cl(wires * 5 - i); if (q <= 0) return; cyl(sc, [-W + 0.1, y, Z], [-W + 0.1 + (2 * W - 0.2) * q, y, Z], 0.0025, M.steel, 8); for (const s of [-1, 1]) { cyl(sc, [s * W, y, Z], [s * (W - 0.012), y, Z], 0.035, M.steel); cyl(sc, [s * (W - 0.012), y, Z], [s * (W - 0.22), y, Z], 0.008, M.steel, 12); } });
  if (!clay && o.boards !== 0) for (const s of [-1, 1]) for (const i of [0, 1, 2, 3, 4]) { const y = ROWS[i]; rbox(sc, [s * (W - 0.05), y + 0.24, 3.02], [0.08, 0.17, 0.13], M.blk, 0.006); K.tube(sc, K.curve([[s * (W - 0.05), y + 0.2, 3.08], [s * (W - 0.05), y + 0.12, 3.2], [s * (W - 0.1), y + 0.01, Z - 0.004], [s * 3.12, y + 0.006, Z - 0.004]], 10), 0.004, M.rub, 8); K.tube(sc, K.curve([[s * (W - 0.05), y + 0.18, 2.96], [s * (W - 0.03), y + 0.08, 2.9], [s * (W - 0.025), y, 2.86]], 8), 0.004, M.rub, 8); }

  // barras. pose(b) = null (aún no está) o { a, x, z } ; col(b, u) = color de la luz en ese punto (0..1) o null
  for (const b of BARS) {
    const p = o.pose ? o.pose(b) : b; if (!p) continue;
    const f = { a: p.a, x: p.x, z: p.z, y: V.cross(p.z, p.x) }, len = b.len, only = o.only == null || o.only === b.g, w = clay ? 0.022 : 0.0092, h = 0.0205;
    const P = clay ? (s, y, z) => [0, 1, 2].map((i) => f.a[i] + f.x[i] * s + f.y[i] * y + f.z[i] * z) : bar4(sc, f, len, M.pla, 0.0125);
    if (b.kind === "top" && !clay && p.hook !== 0) for (const s of [0.12, len / 2, len - 0.12]) { const q = P(s, 0, 0); K.box(sc, [q[0], q[1], q[2] + 0.016], [0.012, 0.026, 0.034], M.or); }
    const n = Math.round(len / (o.seg || 0.3));
    for (let i = 0; i < n; i++) {
      const u0 = i / n, e = o.col && only ? o.col(b, (i + 0.5) / n) : null, A = P(len * u0, -w, h), B = P(len * (u0 + 1 / n), -w, h), C = P(len * u0, w, h);
      if (e) sc.light(A, V.sub(B, A), V.sub(C, A), e); else if (!clay) flat(A, B, V.add(B, V.sub(C, A)), C, M.dif);
      if (e && clay) { const h0 = -0.004, A2 = P(len * u0, w, h0), B2 = P(len * (u0 + 1 / n), w, h0), C2 = P(len * u0, -w, h0); sc.light(A2, V.sub(B2, A2), V.sub(C2, A2), e); for (const s of [-1, 1]) { const a = P(len * u0, s * w, s > 0 ? h : h0), d = P(len * (u0 + 1 / n), s * w, s > 0 ? h : h0), g = P(len * u0, s * w, s > 0 ? h0 : h); sc.light(a, V.sub(d, a), V.sub(g, a), e); } }
    }
  }
  if (o.props) o.props(sc, M, { rbox, cyl });
  sc.env = o.env || (work ? [1.5, 1.52, 1.6] : night ? [0.02, 0.02, 0.03] : [0.8, 0.81, 0.84]);
  sc.gain = o.only != null && o.only !== "env" ? 0 : (o.gain ?? (work ? 1.4 : 0.55)); if (sc.gain === 0) sc.env = [0, 0, 0];
  sc.cam = o.cam; sc.clamp = o.clamp ?? (night ? 6 : 2); sc.vis = o.vis ?? (night ? 0.1 : 1); sc.maxb = o.maxb || (night ? 5 : 6); sc.ris = 12; return sc;
}
