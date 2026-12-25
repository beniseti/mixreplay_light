// Los planos del vídeo. Cada uno: scene(t, capa) → escena para el trazador.
import { V } from "./pt.js";
import * as K from "./kit.js";
import { club, BARS, ROWS, GROUPS, W, D, H, Z, ease, mix, hex } from "./club.js";

const WIDE = { from: [1.1, 11.3, 1.72], to: [-0.12, 1.6, 1.98], fov: 57 };
const HERO = { from: [-0.35, 10.6, 0.95], to: [0.02, 1.8, 2.0], fov: 60 };
const DJ = { from: [-0.36, 0.66, 1.86], to: [-1.12, 2.5, 1.62], fov: 56 };
export { GROUPS };

// ---- material de los montadores
function flightcase(sc, M, T, c, s, open = 0) {
  T.rbox(sc, [c[0], c[1], c[2] + s[2] / 2], s, M.blk, 0.008); const h = s.map((v) => v / 2), z = c[2] + s[2] / 2;
  for (const i of [-1, 1]) for (const j of [-1, 1]) { T.cyl(sc, [c[0] + i * h[0], c[1] + j * h[1], c[2]], [c[0] + i * h[0], c[1] + j * h[1], c[2] + s[2]], 0.013, M.alu, 10); for (const k of [-1, 1]) K.torus(sc, [c[0] + i * h[0], c[1] + j * h[1], z + k * (h[2] - 0.02)], [0, 0, 1], 0.012, 0.012, M.steel); T.cyl(sc, [c[0] + i * (h[0] - 0.08), c[1] + j * (h[1] - 0.08), 0], [c[0] + i * (h[0] - 0.08), c[1] + j * (h[1] - 0.08), 0.01 + c[2]], 0.045, M.rub, 18); }
  for (const j of [-1, 1]) for (const k of [-1, 1]) { T.cyl(sc, [c[0] - h[0], c[1] + j * h[1], z + k * h[2]], [c[0] + h[0], c[1] + j * h[1], z + k * h[2]], 0.013, M.alu, 10); T.cyl(sc, [c[0] + j * h[0], c[1] - h[1], z + k * h[2]], [c[0] + j * h[0], c[1] + h[1], z + k * h[2]], 0.013, M.alu, 10); }
  T.rbox(sc, [c[0], c[1] + h[1] + 0.004, z], [0.16, 0.012, 0.1], M.alu, 0.004); T.rbox(sc, [c[0] - h[0] - 0.004, c[1], z], [0.012, 0.16, 0.1], M.alu, 0.004);
  if (open) { T.rbox(sc, [c[0], c[1], c[2] + s[2] + 0.004], [s[0] - 0.05, s[1] - 0.05, 0.02], M.foam, 0.004); for (let i = 0; i < open; i++) { const x = c[0] - h[0] + 0.1 + i * (s[0] - 0.2) / (open - 1); K.box(sc, [x, c[1], c[2] + s[2] + 0.024], [0.024, s[1] - 0.12, 0.022], M.pla); K.box(sc, [x, c[1], c[2] + s[2] + 0.0355], [0.018, s[1] - 0.12, 0.002], M.dif); } }
}
function ladder(sc, M, T, x, y, h, rot) {
  const c = Math.cos(rot), s = Math.sin(rot), P = (a, b, z) => [x + a * c - b * s, y + a * s + b * c, z];
  for (const f of [-1, 1]) for (const k of [-1, 1]) T.cyl(sc, P(k * 0.29, f * 0.62, 0.02), P(k * 0.19, f * 0.05, h), 0.021, M.alu, 12), T.cyl(sc, P(k * 0.29, f * 0.62, 0), P(k * 0.288, f * 0.61, 0.05), 0.027, M.rub, 12);
  const n = Math.round(h / 0.28); for (let i = 1; i < n; i++) for (const f of [-1, 1]) { const u = i / n, w = mix(0.29, 0.19, u), d = f * mix(0.62, 0.05, u), z = h * u; if (f > 0) { const a = P(-w, d - 0.035, z), b = P(w, d - 0.035, z), e = P(w, d + 0.035, z), g = P(-w, d + 0.035, z); K.quad(sc, a, b, e, g, M.alu); const dn = (p) => [p[0], p[1], p[2] - 0.028]; K.quad(sc, dn(g), dn(e), e, g, M.alu); K.quad(sc, dn(a), dn(b), b, a, M.alu); } else if (i % 2) T.cyl(sc, P(-w, d, z), P(w, d, z), 0.012, M.alu, 10); }
  const top = (a, b) => P(a, b, h + 0.02); K.quad(sc, top(-0.23, -0.12), top(0.23, -0.12), top(0.23, 0.12), top(-0.23, 0.12), M.or); const tl = (a, b) => P(a, b, h - 0.03); for (const f of [-1, 1]) K.quad(sc, tl(-0.23, f * 0.12), tl(0.23, f * 0.12), top(0.23, f * 0.12), top(-0.23, f * 0.12), M.or);
}
function toolbox(sc, M, T, x, y) { T.rbox(sc, [x, y, 0.12], [0.5, 0.26, 0.2], M.blk, 0.02); T.rbox(sc, [x, y, 0.235], [0.51, 0.27, 0.04], M.or, 0.012); for (const s of [-1, 1]) T.cyl(sc, [x + s * 0.12, y, 0.25], [x + s * 0.12, y, 0.31], 0.01, M.blk, 10); T.cyl(sc, [x - 0.13, y, 0.31], [x + 0.13, y, 0.31], 0.014, M.blk, 14); }
function reel(sc, M, T, x, y) { for (const s of [-1, 1]) T.cyl(sc, [x + s * 0.11, y, 0.17], [x + s * 0.125, y, 0.17], 0.17, M.or, 48); T.cyl(sc, [x - 0.11, y, 0.17], [x + 0.11, y, 0.17], 0.13, M.rub, 48); }

// ---- 1. análisis: la sala vacía con un nivel láser en marcha
const LV = [0.62, 6.35], LZ = 1.32;
function tripod(sc, M, T, laser) {
  const [x, y] = LV; for (let i = 0; i < 3; i++) { const a = i * 2.094 + 0.5; T.cyl(sc, [x + Math.cos(a) * 0.42, y + Math.sin(a) * 0.42, 0.01], [x + Math.cos(a) * 0.03, y + Math.sin(a) * 0.03, 1.06], 0.013, M.alu, 14); T.cyl(sc, [x + Math.cos(a) * 0.24, y + Math.sin(a) * 0.24, 0.5], [x + Math.cos(a) * 0.03, y + Math.sin(a) * 0.03, 1.06], 0.017, M.blk, 14); }
  T.cyl(sc, [x, y, 0.8], [x, y, 1.2], 0.014, M.blk); T.cyl(sc, [x, y, 1.19], [x, y, 1.215], 0.045, M.blk); T.rbox(sc, [x, y, 1.275], [0.085, 0.12, 0.12], M.or, 0.012); T.rbox(sc, [x, y - 0.012, 1.352], [0.07, 0.09, 0.035], M.blk, 0.008); T.cyl(sc, [x, y - 0.06, LZ - 0.03], [x, y - 0.075, LZ - 0.03], 0.02, M.steel);
  if (!laser) return;
  const g = sc.mat({ c: [0.25, 6, 0.9], t: 5 }), th = 0.007;                            // la raya verde que cruza paredes, suelo y techo
  K.box(sc, [0, 0.062, LZ], [2 * W, 0.004, th], g); for (const s of [-1, 1]) K.box(sc, [s * (W - 0.064), D / 2, LZ], [0.004, D, th], g);
  K.box(sc, [x, 0.062, H / 2], [th, 0.004, H], g); K.box(sc, [x, y / 2 + 1.2, 0.003], [th, y - 2.4, 0.003], g); K.box(sc, [x, 1.22, 0.402], [th, 2.4, 0.003], g);
}
export const analysis = { size: [1600, 900], layers: ["off", "on"], scene: (t, k) => club({ mode: "work", cam: WIDE, pose: () => null, wires: 0, boards: 0, gain: 1, props: (sc, M, T) => { tripod(sc, M, T, k === "on"); flightcase(sc, M, T, [-2.3, 5.2, 0.07], [0.8, 0.5, 0.42]); } }) };

// ---- 2. diseño: la maqueta blanca, vista desde arriba, y las barras que se van dibujando
const ORDER = [...ROWS.map((_, i) => `t${i}`), ...ROWS.map((_, i) => `w${i}`), "e5", "e4", "e3", "e2", "e1", "e0", "st"];
export const design = { size: [1280, 720], from: 0, to: 5.6, scene: (t) => {
  const a = mix(0.62, 0.2, ease(t, -1.5, 7)), R = 19.2, c = [0, 5.0, 0.9];
  const on = (b) => { const at = b.kind === "top" ? 0.5 + b.row * 0.34 : b.kind === "wall" ? 1.4 + b.row * 0.34 : b.kind === "eq" ? 3.0 + Math.abs(b.i - 5) * 0.12 : 3.8; return ease(t, at, at + 0.7); };
  return club({ mode: "clay", seg: 0.15, cam: { from: [c[0] + Math.sin(a) * R * 0.78, c[1] + Math.cos(a) * R * 0.78, 12.6], to: c, fov: 34 }, pose: (b) => (on(b) > 0 ? b : null), col: (b, u) => (u <= on(b) ? hex("#FF4A12", 5.5) : null), vis: 1, clamp: 3 });
} };

// ---- 3. montaje
const LIFT = (b) => (b.kind === "top" ? 0.35 + b.row * 0.42 + (b.s > 0 ? 0.16 : 0) : b.kind === "wall" ? 0.5 + b.row * 0.42 + (b.s > 0 ? 0.2 : 0) : b.kind === "eq" ? 0.2 + b.i * 0.13 : 2.2);
function mounting(t) {
  return (b) => {
    const u = ease(t, LIFT(b), LIFT(b) + 1.15);
    if (b.kind === "top") return { ...b, a: [b.a[0] + b.s * 0.25 * (1 - u), b.a[1] + (1 - u) * 0.1, mix(0.055, b.a[2], u)], z: u > 0 ? [0, 0, -1] : [0, 0, -1], hook: u > 0.02 ? 1 : 0 };
    if (b.kind === "wall") { const a = (1 - u) * 1.5; return { ...b, a: [b.a[0] - b.s * 0.05 * (1 - u), b.a[1], mix(0.03, b.a[2], u)], x: [-b.s * Math.sin(a), 0, Math.cos(a)], z: [-b.s * Math.cos(a), 0, -Math.sin(a) ] }; }
    if (b.kind === "eq") return { ...b, a: [b.a[0], b.a[1] + (1 - u) * 0.05, mix(b.a[2] - 2.4, b.a[2], u)] };
    return { ...b, a: [b.a[0] + b.s * (1 - u) * 1.2, b.a[1] + (1 - u) * 0.25, mix(0.06, b.a[2], u)] };
  };
}
const kit = (sc, M, T) => { ladder(sc, M, T, -1.75, 5.1, 2.5, 0.35); ladder(sc, M, T, 2.35, 3.7, 2.5, -0.5); flightcase(sc, M, T, [-2.75, 8.0, 0.07], [1.15, 0.62, 0.62], 8); flightcase(sc, M, T, [-3.5, 6.9, 0.07], [0.8, 0.6, 0.5]); flightcase(sc, M, T, [3.05, 7.6, 0.07], [0.62, 1.0, 0.55]); toolbox(sc, M, T, 1.2, 7.9); reel(sc, M, T, 0.35, 6.9); };
export const mount = { size: [1280, 720], from: 0, to: 4.1, scene: (t) => club({ mode: "work", cam: WIDE, wires: ease(t, -0.6, 0.6), pose: mounting(t), gain: 1, props: kit }) };
// de cerca, con las piezas de verdad: los ganchos en el cable y la barra que entra desde abajo
const snap = (t, a, b, near = 0.12) => { const q = b - 0.45; return t < q ? mix(1, near, ease(t, a, q)) : mix(near, 0, Math.pow(Math.max(0, Math.min(1, (t - q - 0.2) / 0.13)), 2)); };
export const close = { size: [1280, 720], from: 0, to: 2.9, scene: (t) => { const y = ROWS[2], x0 = 0.55; return club({ mode: "work", wires: 1, gain: 1, cam: { from: [x0 - 0.12, y + 0.4, Z - 0.24], to: [x0 + 0.13, y, Z - 0.03], fov: 34, ap: 0.004, focus: 0.5 },
  pose: (b) => (b.row === 2 && b.kind === "top" ? null : b), props: (sc, M) => {
    const f0 = K.hanging([x0 - 0.3, y, Z], [1, 0, 0]), f = K.move(f0, [0, 0, snap(t, 0.15, 1.55) * 60]); let q = f; for (let i = 0; i < 6; i++) { K.piece(sc, q, i === 5 ? "vertical_final" : "vertical", M.pla); q = K.next(q, "vertical"); }
    K.diffuser(sc, f, 0, "medio", M.dif); for (let i = 0; i < 5; i++) K.diffuser(sc, K.move(f, [75 + 150 * i, 0, 0]), 0, "recto", M.dif);
    for (const s of [345, 600]) K.hook(sc, f0, s, M.or);
    if (t > 1.75) for (let i = 0; i < 6; i++) { let g = f; for (let k = 0; k < i; k++) g = K.next(g, "vertical"); K.glow(sc, g, "vertical", (p) => { const w = ease(t, 1.7 + (i * 3 + p) * 0.035, 1.95 + (i * 3 + p) * 0.035); return w > 0 ? hex("#FF5A1F", 6 * w) : null; }); }
  } }); } };

// ---- 4 y 5. de noche: una capa por grupo de barras, en blanco; el color y el ritmo se ponen al montar el vídeo
const night = (cam, size, extra = {}) => ({ size, layers: ["env", ...GROUPS], scene: (t, k) => club({ mode: "night", only: k, cam, col: () => [42, 42, 42], ...extra }) });
export const wide = night(WIDE, [1280, 720]), hero = night(HERO, [1280, 720]), dj = night(DJ, [1280, 720], { gain: 0.7 });
