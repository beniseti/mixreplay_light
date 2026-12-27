// La cabina vista por el DJ: dos reproductores, una mesa de cuatro canales, el portátil, la sala y el público.
// Metros, z hacia arriba; el DJ está en y = 0,7 y mira hacia +y. Equipo genérico de diseño propio, sin marca.
import { V, Scene } from "./pt.js";
import * as K from "/clubs/kit.js";
import { personGroup } from "/web/people.js";
import { speaker } from "/web/gear-hd.js";

const G = await (await fetch("/build/gear.json")).json();
export const W = 3.95, H = 3.75, D = 12.4, LED = 48;
const { cos, sin, PI } = Math;

// ---- las tiras: cinco pórticos y el fondo. a = principio, x = dirección, z = hacia dónde alumbra (metros)
const n45 = (a, b) => V.norm(V.add(a, b));
export const STRIPS = [];
for (let p = 0; p < 5; p++) {
  const y = 3.15 + p * 1.75;
  STRIPS.push({ p, k: "wl", a: [-W + .05, y, .55], x: [0, 0, 1], z: n45([1, 0, 0], [0, -1, 0]) });
  for (const i of [-1, 0, 1]) STRIPS.push({ p, k: "c" + (i + 1), a: [i * 2.52 - 1.2, y, H - .3], x: [1, 0, 0], z: n45([0, -1, 0], [0, 0, -1]) });
  STRIPS.push({ p, k: "wr", a: [W - .05, y, .55], x: [0, 0, 1], z: n45([-1, 0, 0], [0, -1, 0]) });
}
for (let i = 0; i < 7; i++) STRIPS.push({ p: 5, k: "b" + i, a: [(i - 3) * .92, D - .06, .75], x: [0, 0, 1], z: [0, -1, 0] });
STRIPS.forEach((s) => { s.len = 2.4; s.seg = s.k[0] === "b" ? 2 : 3; });
// cada trozo es una capa de luz; al público y a los mandos les basta con nueve grupos
export const LIGHTS = [];
STRIPS.forEach((s, i) => { for (let q = 0; q < s.seg; q++) LIGHTS.push({ strip: i, q, group: (s.p < 2 ? 0 : s.p < 4 ? 3 : 6) + (s.k === "wl" || s.k === "c0" || s.k === "b0" || s.k === "b1" ? 0 : s.k === "wr" || s.k === "c2" || s.k === "b5" || s.k === "b6" ? 2 : 1) }); });
export const EXTRA = ["lamp", "scr1", "scr2", "lap"];
const NL = LIGHTS.length;
export const PACKS = (NL + EXTRA.length + 2) / 3 | 0, COARSE = 5, POWER = (fine) => (fine < NL ? 42 : fine === NL ? 3 : 2);                       // de tres en tres: rojo, verde y azul de cada capa

// ---- formas
const at = (o, r) => { const c = cos(r || 0), s = sin(r || 0); return (x, y, z) => [o[0] + x * c - y * s, o[1] + x * s + y * c, o[2] + z]; };
function rbox(sc, P, c, s, m, b = .003) {
  const h = s.map((v) => v / 2), A = [], N = [], O = P(0, 0, 0), dir = (v) => V.sub(P(...v), O);
  const f = (a, q) => { const n = V.norm(V.cross(V.sub(q[1], q[0]), V.sub(q[2], q[0]))), k = V.dot(n, a) < 0 ? [q[0], q[3], q[2], q[1]] : q, w = V.norm(dir(a)); for (const i of [0, 1, 2, 0, 2, 3]) { A.push(...P(...V.add(c, k[i]))); N.push(...w); } };
  for (let a = 0; a < 3; a++) for (const s1 of [-1, 1]) {
    const [u, v] = [(a + 1) % 3, (a + 2) % 3], g = (x, y, z) => { const p = [0, 0, 0]; p[a] = x; p[u] = y; p[v] = z; return p; };
    f(g(s1, 0, 0), [g(s1 * h[a], -h[u] + b, -h[v] + b), g(s1 * h[a], h[u] - b, -h[v] + b), g(s1 * h[a], h[u] - b, h[v] - b), g(s1 * h[a], -h[u] + b, h[v] - b)]);
    for (const s2 of [-1, 1]) {
      f(g(s1, s2, 0), [g(s1 * h[a], s2 * (h[u] - b), -h[v] + b), g(s1 * h[a], s2 * (h[u] - b), h[v] - b), g(s1 * (h[a] - b), s2 * h[u], h[v] - b), g(s1 * (h[a] - b), s2 * h[u], -h[v] + b)]);
      for (const s3 of [-1, 1]) if (a === 0) { const q = [g(s1 * h[0], s2 * (h[1] - b), s3 * (h[2] - b)), g(s1 * (h[0] - b), s2 * h[1], s3 * (h[2] - b)), g(s1 * (h[0] - b), s2 * (h[1] - b), s3 * h[2])], w = V.norm(dir([s1, s2, s3])); for (const v3 of q) { A.push(...P(...V.add(c, v3))); N.push(...w); } }
    }
  }
  sc.add({ pos: new Float32Array(A), nor: new Float32Array(N) }, null, m);
}
function lathe(sc, P, x, y, prof, m, n = 40, bump) {                                         // perfil [radio, altura]; cada tramo, su normal
  const A = [], N = [], O = P(0, 0, 0);
  for (let i = 0; i + 1 < prof.length; i++) {
    const [r0, z0] = prof[i], [r1, z1] = prof[i + 1], dr = r1 - r0, dz = z1 - z0, l = Math.hypot(dr, dz) || 1, nr = dz / l, nz = -dr / l;
    for (let k = 0; k < n; k++) {
      const g = (j) => { const a = j / n * 2 * PI, q = bump && bump(j) || 1; return [cos(a) * q, sin(a) * q]; }, [a, b] = [g(k), g(k + 1)];
      const v = (c, r, z) => [P(x + c[0] * r, y + c[1] * r, z), V.norm(V.sub(P(c[0] * nr, c[1] * nr, nz), O))];
      for (const [p, q] of [v(a, r0, z0), v(b, r0, z0), v(b, r1, z1), v(a, r0, z0), v(b, r1, z1), v(a, r1, z1)]) { A.push(...p); N.push(...q); }
    }
  }
  sc.add({ pos: new Float32Array(A), nor: new Float32Array(N) }, null, m);
}
function plate(sc, P, a, b, c, d, uv, m) {                                                   // rectángulo con su trozo del atlas (las normales llevan la uv)
  const [u0, v0, u1, v1] = uv, t = [[u0, v0], [u1, v0], [u1, v1], [u0, v1]], p = [a, b, c, d].map((q) => P(...q)), A = [], N = [];
  for (const i of [0, 1, 2, 0, 2, 3]) { A.push(...p[i]); N.push(...t[i], 0); }
  sc.add({ pos: new Float32Array(A), nor: new Float32Array(N) }, null, m);
}
const quad = (sc, P, a, b, c, d, m) => K.quad(sc, P(...a), P(...b), P(...c), P(...d), m);

function knob(sc, P, M, x, y, z, r, v) {                                                     // v = 0..1; la raya blanca dice dónde está
  lathe(sc, P, x, y, [[r * 1.22, z], [r * 1.2, z + r * .3], [r, z + r * .42], [r * .93, z + r * 1.5], [r * .82, z + r * 1.62], [0, z + r * 1.62]], M.knob, 32, (j) => (j % 4 < 2 ? 1 : .955));
  const a = (v - .5) * 1.5 * PI, d = [sin(a), cos(a)], w = [d[1] * r * .1, -d[0] * r * .1], zz = z + r * 1.66, q = (k, s) => [x + d[0] * r * k + w[0] * s, y + d[1] * r * k + w[1] * s, zz];
  quad(sc, P, q(.15, 1), q(.86, 1), q(.86, -1), q(.15, -1), M.white);
}
function fader(sc, P, M, x, y, z, len, v, across, s = 1) {
  const c = (v - .5) * len, w = [.0125 * s, .021 * s];
  rbox(sc, P, [x, y, z + .0004], across ? [len + .016, .003, .0008] : [.003, len + .016, .0008], M.slot, .0002);
  const q = across ? [x + c, y] : [x, y + c], sz = (a, b) => (across ? [b, a, 0] : [a, b, 0]);
  rbox(sc, P, [q[0], q[1], z + .004], V.add(sz(w[0] * .5, w[1] * .4), [0, 0, .008]), M.blk, .0005);
  rbox(sc, P, [q[0], q[1], z + .0115], V.add(sz(w[0] * 1.15, w[1]), [0, 0, .008]), M.cap, .0022);
  rbox(sc, P, [q[0], q[1], z + .0157], V.add(sz(w[0] * 1.16, .0016), [0, 0, .0009]), M.white, .0002);
}

export function cdj(sc, M, P, deck, st) {
  const C = G.CDJ, { w, d, h, R } = C, t = h, S = C.screen;
  rbox(sc, P, [0, 0, h / 2 + .006], [w, d, h - .012], M.body, .006);
  for (const i of [-1, 1]) for (const j of [-1, 1]) lathe(sc, P, i * .13, j * .19, [[.016, 0], [.016, .008]], M.rub, 16);
  plate(sc, P, [-w / 2 + .005, -d / 2 + .005, t + .0004], [w / 2 - .005, -d / 2 + .005, t + .0004], [w / 2 - .005, d / 2 - .005, t + .0004], [-w / 2 + .005, d / 2 - .005, t + .0004], [0, .5, .36, 1], M.print);
  // la pantalla, inclinada hacia el DJ
  { const x = S.w / 2, a = [S.y0, t + S.z0], b = [S.y1, t + S.z1], f = (s, q, z = 0) => [s * x, q[0], q[1] + z]; quad(sc, P, f(-1, a), f(1, a), f(1, b), f(-1, b), M.glass);
    quad(sc, P, [-x, a[0], t], [x, a[0], t], f(1, a), f(-1, a), M.body); quad(sc, P, [x, b[0], t], [-x, b[0], t], f(-1, b), f(1, b), M.body); for (const s of [-1, 1]) K.quad(sc, ...(s > 0 ? [[x, a[0], t], [x, b[0], t], f(1, b), f(1, a)] : [[-x, b[0], t], [-x, a[0], t], f(-1, a), f(-1, b)]).map((q) => P(...q)), M.body); }
  // el plato: aro de goma con muescas, disco de metal y su pantallita
  const [jx, jy] = C.jog;
  lathe(sc, P, jx, jy, [[R * 1.045, t], [R * 1.045, t + .0035], [R * 1.01, t + .0045]], M.metal, 72);
  lathe(sc, P, jx, jy, [[R, t + .002], [R, t + .013], [R * .985, t + .0165], [R * .955, t + .018], [R * .86, t + .018], [R * .84, t + .0168]], M.rub, 96, (j) => (j % 4 < 2 ? 1 : .992));
  for (let i = 0; i < 30; i++) { const a = i / 30 * 2 * PI; lathe(sc, P, jx + cos(a) * R * .908, jy + sin(a) * R * .908, [[R * .034, t + .018], [R * .03, t + .0192], [R * .012, t + .0197], [0, t + .0198]], M.blk, 10); }
  lathe(sc, P, jx, jy, [[R * .84, t + .0168], [R * .385, t + .0168], [R * .375, t + .0176], [C.lcd, t + .0176]], M.brush, 72);
  lathe(sc, P, jx, jy, [[C.lcd, t + .0176], [0, t + .0176]], M.glass, 48);
  for (const [q, m] of [[C.play, M.btn], [C.cue, M.btn]]) lathe(sc, P, q[0], q[1], [[C.br * 1.22, t], [C.br * 1.2, t + .0025], [C.br * 1.04, t + .003], [C.br, t + .002], [C.br, t + .0062], [C.br * .9, t + .0072], [0, t + .0068]], m, 40);
  for (const q of C.small) lathe(sc, P, q[0], q[1], [[.0075, t], [.0075, t + .003], [.0065, t + .0037], [0, t + .0037]], M.btn, 24);
  for (let i = 0; i < 8; i++) rbox(sc, P, [C.hot.x0 + i * C.hot.dx, C.hot.y, t + .0018], [C.hot.w, C.hot.h, .0036], M.btn, .0012);
  { const [x, y] = C.sel; lathe(sc, P, x, y, [[.0125, t], [.0122, t + .013], [.0112, t + .0145], [0, t + .0145]], M.knob, 36, (j) => (j % 2 ? 1 : .96)); }
  fader(sc, P, M, C.tempo.x, C.tempo.y, t, C.tempo.len, deck === 1 ? .5 : .54, false, 1.1);
}
export function mixer(sc, M, P, st) {
  const C = G.MIX, { w, d, h } = C, t = h;
  rbox(sc, P, [0, 0, h / 2 + .006], [w, d, h - .012], M.body, .006);
  plate(sc, P, [-w / 2 + .005, -d / 2 + .005, t + .0004], [w / 2 - .005, -d / 2 + .005, t + .0004], [w / 2 - .005, d / 2 - .005, t + .0004], [-w / 2 + .005, d / 2 - .005, t + .0004], [.37, .5, .73, 1], M.print);
  C.ch.forEach((x, i) => {
    const v = { trim: [.55, .5, .5, .5][i], hi: .5, mid: .5, low: i < 2 ? st.low[i] : .5, color: .5 };
    for (const k in C.knobs) knob(sc, P, M, x, C.knobs[k], t, C.kr, v[k]);
    lathe(sc, P, x, C.cue, [[.0078, t], [.0078, t + .003], [.0068, t + .0037], [0, t + .0037]], M.btn, 24);
    fader(sc, P, M, x, C.fader.y, t, C.fader.len, i < 2 ? st.fader[i] : 0, false);
  });
  fader(sc, P, M, C.xf.x, C.xf.y, t, C.xf.len, .5, true, .9);
  C.fx.knobs.forEach(([x, y, r], i) => knob(sc, P, M, x, y, t, r, [.35, .5, .3][i]));
  { const [x, y, r] = C.fx.on; lathe(sc, P, x, y, [[r, t], [r, t + .005], [r * .9, t + .006], [0, t + .0058]], M.btn, 40); }
  for (const [x, y] of C.fx.small) rbox(sc, P, [x, y, t + .0018], [.017, .012, .0036], M.btn, .0012);
}
function laptop(sc, M) {
  const L = G.LAPTOP, P = at(L.at, L.rot), { w, d } = L;
  rbox(sc, P, [0, 0, .007], [w, d, .013], M.alu, .003); plate(sc, P, [-w / 2 + .008, -d / 2 + .006, .0139], [w / 2 - .008, -d / 2 + .006, .0139], [w / 2 - .008, d / 2 - .012, .0139], [-w / 2 + .008, d / 2 - .012, .0139], [.74, .7, 1, 1], M.print);
  const f = lid(), n = f.n;                                                                  // tapa
  const q = (x, y, o = 0) => V.add(f(x, y), V.mul(n, o));
  K.quad(sc, q(-.5, 0), q(.5, 0), q(.5, 1), q(-.5, 1), M.blk); K.quad(sc, q(.5, 0, -.005), q(-.5, 0, -.005), q(-.5, 1, -.005), q(.5, 1, -.005), M.alu); K.quad(sc, q(-.5, 1), q(.5, 1), q(.5, 1, -.005), q(-.5, 1, -.005), M.alu); for (const s of [-.5, .5]) K.quad(sc, q(s, 0), q(s, 1), q(s, 1, -.005), q(s, 0, -.005), M.alu);
  // soporte
  for (const s of [-1, 1]) { const a = P(s * .12, -.09, -.003), b = P(s * .12, .1, -.003), z = G.TABLE + .004; K.tube(sc, [a, b, [b[0], b[1], z], [a[0], a[1], z]], .0055, M.metal, 12); }
}
export function lid() {                                                                      // (x −0,5..0,5; y 0..1) → punto de la tapa
  const L = G.LAPTOP, P = at(L.at, L.rot), h = .225, a = L.open, u = [0, -cos(a), sin(a)], f = (x, y) => P(x * L.w, L.d / 2 + u[1] * y * h, .012 + u[2] * y * h);
  f.n = V.norm(V.cross(V.sub(f(.5, 0), f(-.5, 0)), V.sub(f(0, 1), f(0, 0)))); return f;
}
export const plane = {                                                                       // esquinas (abajo izq., abajo dcha., arriba dcha., arriba izq.) de lo que se enciende
  face: (k) => { const [w, d, h] = k === "mix" ? [G.MIX.w, G.MIX.d, G.MIX.h] : [G.CDJ.w, G.CDJ.d, G.CDJ.h], P = at([...G.POS[k].slice(0, 2), G.TABLE + h + .003]); return [P(-w / 2, -d / 2, 0), P(w / 2, -d / 2, 0), P(w / 2, d / 2, 0), P(-w / 2, d / 2, 0)]; },
  jog: (k) => { const r = G.CDJ.lcd, [x, y] = G.CDJ.jog, P = at([...G.POS[k].slice(0, 2), G.TABLE + G.CDJ.h + .0177]); return [P(x - r, y - r, 0), P(x + r, y - r, 0), P(x + r, y + r, 0), P(x - r, y + r, 0)]; },
  screen: (k) => { const S = G.CDJ.screen, P = at([...G.POS[k].slice(0, 2), G.TABLE + G.CDJ.h]), L = Math.hypot(S.y1 - S.y0, S.z1 - S.z0), m = S.m / L, y = (q) => S.y0 + (S.y1 - S.y0) * q, z = (q) => S.z0 + (S.z1 - S.z0) * q + .0006, x = S.sw / 2; return [P(-x, y(m), z(m)), P(x, y(m), z(m)), P(x, y(1 - m), z(1 - m)), P(-x, y(1 - m), z(1 - m))]; },
  lap: () => { const f = lid(), q = (x, y) => V.add(f(x, y), V.mul(f.n, .001)); return [q(-.48, .04), q(.48, .04), q(.48, .965), q(-.48, .965)]; },
};

// ---- el público: bailan en un ciclo de dos beats
const rnd = (s) => () => { s = (s * 16807) % 2147483647; return s / 2147483647; };
export const CROWD = []; {
  const r = rnd(77), P = ["groove", "groove", "up", "one", "groove", "jump", "up", "drink", "groove", "phone", "one", "up"];
  for (let row = 0; row < 7; row++) for (let i = 0; i < 7; i++) { const x = (i - 3) * .98 + (row % 2 ? .45 : 0) + (r() - .5) * .45, y = 3.35 + row * 1.12 + (r() - .5) * .5; if (Math.abs(x) > 3.35 || r() < .1) continue; CROWD.push({ x, y, h: 1.6 + r() * .26, turn: (r() - .5) * .7, pose: P[Math.floor(r() * P.length)], look: 3 + CROWD.length * 7 }); }
}
function people(sc, beat, hype) {
  const cache = new Map();
  CROWD.forEach((c, n) => {
    const pose = hype ? (["up", "jump", "up", "one", "groove", "up"][n % 6]) : c.pose, key = n + pose; let g = people.made.get(key);
    if (!g) { g = personGroup({ outfit: n % 5 === 2 ? "rave" : "casual", pose, look: c.look }, c.h, n, () => {}); people.made.set(key, g); }
    const all = g.children[0], up = all.children.find((o) => o.isGroup), b = beat + ((c.look * .37) % 1 - .5) * .22, s = c.look % 2 ? 1 : -1, e = pose === "phone" || pose === "drink" ? .55 : pose === "jump" ? 1.3 : 1.15, T = 2 * PI, k = c.h / 1.75;
    up.position.y = .92 - .045 * e * (.5 + .5 * cos(T * b)); up.rotation.set(.07 * e * cos(T * b), .2 * e * sin(PI * b + c.look), .085 * e * sin(PI * b) * s);
    all.rotation.y = c.turn + .1 * sin(PI * b + c.look * 2); all.position.y = pose === "jump" ? .1 * Math.abs(sin(PI * b)) : 0; void k;
    g.updateMatrixWorld(true);
    g.traverse((o) => {
      if (!o.isMesh) return; const q = o.geometry.index ? o.geometry.toNonIndexed() : o.geometry, p = q.attributes.position.array, nn = q.attributes.normal.array, cc = q.attributes.color.array, m = o.matrixWorld.elements, N = p.length / 9, by = new Map(), lit = o.material.isMeshBasicMaterial;
      if (!o.userData.ids) { o.userData.ids = new Array(N); for (let i = 0; i < N; i++) { const w3 = [0, 1, 2].map((j) => (cc[i * 9 + j] + cc[i * 9 + 3 + j] + cc[i * 9 + 6 + j]) / 3), gr = (w3[0] + w3[1] + w3[2]) / 3, v = w3.map((x) => Math.max(.01, (gr + (x - gr) * .6) * .5)).map((x) => Math.exp(Math.round(Math.log(x) * 3) / 3)); o.userData.ids[i] = v; } }
      const ids = o.userData.ids; for (let i = 0; i < N; i++) { const k2 = ids[i].map((v) => v.toFixed(3)).join(); let l = by.get(k2); if (!l) by.set(k2, l = { v: ids[i], a: [] }); l.a.push(i); }
      for (const [k2, { v, a }] of by) {
        if (!cache.has(k2)) cache.set(k2, sc.mat({ c: v, r: .75, f: .035, p: 1 }));
        const P = new Float32Array(a.length * 9), Q = new Float32Array(a.length * 9);
        a.forEach((i, j) => { for (let w = 0; w < 3; w++) { const s0 = i * 9 + w * 3, d = j * 9 + w * 3, x = p[s0], y = p[s0 + 1], z = p[s0 + 2], nx = nn[s0], ny = nn[s0 + 1], nz = nn[s0 + 2];
          const X = m[0] * x + m[4] * y + m[8] * z + m[12], Y = m[1] * x + m[5] * y + m[9] * z + m[13], Z = m[2] * x + m[6] * y + m[10] * z + m[14], A = m[0] * nx + m[4] * ny + m[8] * nz, B = m[1] * nx + m[5] * ny + m[9] * nz, C = m[2] * nx + m[6] * ny + m[10] * nz, l = Math.hypot(A, B, C) || 1;
          P[d] = c.x + X; P[d + 1] = c.y - Z; P[d + 2] = Y; Q[d] = A / l; Q[d + 1] = -C / l; Q[d + 2] = B / l; } });
        sc.add({ pos: P, nor: Q }, null, cache.get(k2)); void lit;
      }
    });
  });
}
people.made = new Map();

// ---- las manos: `to` = lo que tocan, `e` = codo
const HAND = {}; for (const k of ["pinch", "point"]) { const j = await (await fetch(`/build/hand_${k}.json`)).json(); HAND[k] = { pos: new Float32Array(j.pos), nor: new Float32Array(j.nor), wrist: j.wrist }; }
function hand(sc, M, { kind, side, to, rot = 0, tip = 0, e }) {
  const h = HAND[kind], dx = e[0] - to[0], dy = e[1] - to[1]; rot += Math.atan2(dx, -dy) * .92;
  const c = cos(rot), s = sin(rot), ct = cos(tip), st = sin(tip), T = (x, y, z) => { x *= side; const y1 = y * ct - z * st, z1 = y * st + z * ct; return [x * c - y1 * s, x * s + y1 * c, z1]; }, n = h.pos.length, P = new Float32Array(n), N = new Float32Array(n);
  for (let i = 0; i < n; i += 3) { const a = T(h.pos[i], h.pos[i + 1], h.pos[i + 2]), b = T(h.nor[i], h.nor[i + 1], h.nor[i + 2]); for (let k = 0; k < 3; k++) { P[i + k] = to[k] + a[k]; N[i + k] = b[k]; } }
  sc.add({ pos: P, nor: N }, null, M.skin);
  const w = V.add(to, T(h.wrist[0], h.wrist[1] - .004, h.wrist[2])), pts = [], rad = [], d = V.sub(e, w); // la manga
  for (let i = 0; i <= 44; i++) { const u = i / 44, q = V.add(w, V.mul(d, u)); q[2] += .012 * sin(PI * u); pts.push(q); rad.push((u < .06 ? .0325 : .034 + .02 * u) + .0016 * sin(u * 38 + 2 * sin(u * 9)) * Math.min(1, u * 8)); }
  K.tube(sc, pts, rad, M.sleeve, 28);
}

// ---- altavoces de la web, pasados al trazador
function put(sc, obj, o, mat) {
  obj.updateMatrixWorld(true); const cache = new Map();
  obj.traverse((q) => {
    if (!q.isMesh) return; const g = q.geometry.index ? q.geometry.toNonIndexed() : q.geometry, p = g.attributes.position.array, n = g.attributes.normal.array, c = g.attributes.color.array, m = q.matrixWorld.elements, by = new Map();
    for (let i = 0; i < p.length / 9; i++) { const v = Math.max(.012, Math.min(.5, c[i * 9 + 1])), k = Math.round(Math.log(v) * 3); if (!by.has(k)) by.set(k, []); by.get(k).push(i); }
    for (const [k, a] of by) { if (!cache.has(k)) cache.set(k, sc.mat({ c: Array(3).fill(Math.exp(k / 3)), r: .5 })); const P = [], N = []; for (const i of a) for (let w = 0; w < 3; w++) { const s = i * 9 + w * 3, [x, y, z] = [p[s], p[s + 1], p[s + 2]], [A, B, C] = [n[s], n[s + 1], n[s + 2]]; P.push(o[0] + m[0] * x + m[4] * y + m[8] * z + m[12], o[1] - (m[2] * x + m[6] * y + m[10] * z + m[14]) * o[3], o[2] + m[1] * x + m[5] * y + m[9] * z + m[13]); N.push(...V.norm([A, -C * o[3], B])); } if (o[3] < 0) for (let i = 0; i < P.length; i += 3) { P[i] = 2 * o[0] - P[i]; N[i] = -N[i]; } sc.add({ pos: new Float32Array(P), nor: new Float32Array(N) }, null, cache.get(k)); }
  });
}

// o: { crowd: beat | null, hype, st: {fader, low}, cam }
export function scene(o) {
  const sc = new Scene(), M = {}, I = at([0, 0, 0]), m = (n, q) => (M[n] = sc.mat(q));
  m("floor", { c: [.1, .1, .105], r: .2, f: .05, t: 1 }); m("wall", { c: [.13, .13, .14], r: .85, t: 2 }); m("ceil", { c: [.05, .05, .055], r: .9 }); m("foam", { c: [.03, .03, .032], r: .95 }); m("slat", { c: [.06, .055, .05], r: .5 });
  m("blk", { c: [.016, .016, .018], r: .4 }); m("body", { c: [.03, .03, .031], r: .45 }); m("rub", { c: [.018, .018, .02], r: .6 }); m("knob", { c: [.025, .025, .028], r: .42 }); m("cap", { c: [.09, .09, .1], r: .35 }); m("white", { c: [.75, .75, .76], r: .5 }); m("slot", { c: [.004, .004, .005], r: .7 });
  m("btn", { c: [.05, .05, .056], r: .3 }); m("metal", { c: [.42, .43, .46], r: .3, m: 1 }); m("brush", { c: [.13, .133, .145], r: .4, m: 1 }); m("alu", { c: [.5, .51, .54], r: .36, m: 1 }); m("glass", { c: [.006, .006, .006], r: .1, f: .045 });
  m("print", { c: [1, 1, 1], r: .7, t: 6 }); m("wood", { c: [.045, .036, .031], r: .66, t: 3 }); m("pla", { c: [.02, .02, .024], r: .45 }); m("dif", { c: [.55, .55, .54], r: .5 }); m("skin", { c: [.33, .19, .135], r: .5, f: .035, p: 1 }); m("sleeve", { c: [.022, .022, .026], r: .9, p: 1 }); m("red", { c: [.4, .03, .02], r: .5 });
  const flat = (a, b, c, d, k) => K.quad(sc, a, b, c, d, k);
  // sala
  flat([-W, -1.2, 0], [W, -1.2, 0], [W, D, 0], [-W, D, 0], M.floor); flat([-W, D, H], [W, D, H], [W, -1.2, H], [-W, -1.2, H], M.ceil); flat([W, D, 0], [-W, D, 0], [-W, D, H], [W, D, H], M.wall);
  flat([-W, -1.2, 0], [-W, D, 0], [-W, D, H], [-W, -1.2, H], M.wall); flat([W, D, 0], [W, -1.2, 0], [W, -1.2, H], [W, D, H], M.wall); flat([-W, -1.2, 0], [-W, -1.2, H], [W, -1.2, H], [W, -1.2, 0], M.wall);
  for (const s of [-1, 1]) for (let p = -1; p < 5; p++) rbox(sc, I, [s * (W - .03), 3.15 + p * 1.75 + .875, 1.75], [.06, 1.15, 2.3], M.foam, .01);
  for (let i = -4; i < 4; i++) rbox(sc, I, [(i + .5) * .92, D - .03, 1.95], [.56, .06, 2.5], M.foam, .01);
  for (let p = 0; p < 5; p++) { const y = 3.15 + p * 1.75 + .12; for (const [b, c] of [[0, 0], [.22, 0], [.11, .19]]) K.cyl(sc, [-W, y + b, H - .23 + c], [W, y + b, H - .23 + c], .02, M.metal, 12); for (let i = 0; i < 26; i++) { const x0 = -W + i * .304, u = i % 2 ? [0, .22] : [.22, 0]; K.cyl(sc, [x0, y + u[0], H - .23], [x0 + .304, y + u[1], H - .23], .008, M.metal, 6); K.cyl(sc, [x0, y + (i % 2) * .22, H - .23], [x0 + .15, y + .11, H - .04], .008, M.metal, 6); } }
  // tarima, mesa y equipo
  rbox(sc, I, [0, .6, .2], [2 * W - .1, 3.0, .4], M.blk, .01);
  rbox(sc, I, [0, 1.56, G.TABLE - .02], [2.9, .8, .04], M.wood, .004); rbox(sc, I, [0, 1.9, .9], [2.84, .04, .96], M.blk, .004);
  const deck = (k) => at([G.POS[k][0], G.POS[k][1], G.TABLE], G.POS[k][2]);
  cdj(sc, M, deck("cdj1"), 1, o.st); cdj(sc, M, deck("cdj2"), 2, o.st); mixer(sc, M, deck("mix"), o.st); laptop(sc, M);
  for (const s of [-1, 1]) put(sc, speaker(.62, .6, 1.5, () => {}), [s * 3.0, 1.9, .4, -1], M);
  // auriculares sobre la mesa y cables hacia atrás
  { const c = [.80, 1.44, G.TABLE], b = []; for (let i = 0; i <= 16; i++) { const a = PI * i / 16; b.push([c[0] + cos(a) * .078, c[1] + .03 + sin(a) * .1, c[2] + .012 + .006 * sin(a)]); } K.tube(sc, b, b.map((_, i) => (i > 3 && i < 13 ? .0105 : .006)), M.blk, 12); for (const s of [-1, 1]) { const P = at([c[0] + s * .078, c[1], c[2]]); lathe(sc, P, 0, 0, [[.04, .004], [.043, .012], [.04, .024], [.03, .03], [0, .031]], M.blk, 36); lathe(sc, P, 0, 0, [[.026, .0312], [.024, .0335], [0, .0335]], M.metal, 36); }
    K.tube(sc, K.curve([[c[0] + .078, c[1] - .04, c[2] + .012], [c[0] + .05, c[1] - .12, c[2] + .004], [c[0] - .06, c[1] - .15, c[2] + .004], [c[0] - .16, c[1] - .12, c[2] + .004], [c[0] - .24, c[1] - .16, c[2] + .004]], 10), .0025, M.rub, 8); }
  for (const x of [-.42, -.33, -.05, .06, .3, .4]) K.tube(sc, K.curve([[x, 1.73, G.TABLE + .05], [x, 1.79, G.TABLE + .045], [x * .9, 1.85, G.TABLE + .006], [x * .85, 1.95, G.TABLE + .004]], 8), .0032, M.rub, 8);
  K.tube(sc, K.curve([[-.8, 1.7, G.TABLE + .14], [-.7, 1.78, G.TABLE + .03], [-.5, 1.84, G.TABLE + .004], [-.36, 1.8, G.TABLE + .03], [-.36, 1.73, G.TABLE + .05]], 10), .0028, M.rub, 8);
  // luces: todas en la escena; `fine` y `coarse` dicen en qué capa enciende cada una
  const L = (p, u, v, fine, coarse, meta) => { sc.light(p, u, v, [0, 0, 0]); Object.assign(sc.lights[sc.lights.length - 1], { fine, coarse, meta }); };
  let li = 0;
  STRIPS.forEach((s, i) => {
    const y = V.cross(s.z, s.x), P = (a, b, c) => [0, 1, 2].map((k) => s.a[k] + s.x[k] * a + y[k] * b + s.z[k] * c), w = .0105, h = .021, q = (a, b, c, d) => K.quad(sc, a, b, c, d, M.pla);
    q(P(0, w, 0), P(s.len, w, 0), P(s.len, -w, 0), P(0, -w, 0)); for (const e of [-1, 1]) q(P(0, e * w, 0), P(s.len, e * w, 0), P(s.len, e * w, h), P(0, e * w, h)); for (const e of [0, s.len]) q(P(e, -w, 0), P(e, w, 0), P(e, w, h), P(e, -w, h));
    for (let k = 0; k < s.seg; k++, li++) {
      const n = 2, z = h + .0005;
      for (let j = 0; j < n; j++) { const a = s.len * (k + j / n) / s.seg, b = s.len * (k + (j + 1) / n) / s.seg, A = P(a, -.0092, z), U = V.sub(P(b, -.0092, z), A), T = V.sub(P(a, .0092, z), A), flip = V.dot(V.cross(U, T), s.z) < 0;
        L(flip ? P(a, .0092, z) : A, U, flip ? V.mul(T, -1) : T, li, LIGHTS[li].group, [i + 1, a / s.len, b / s.len]); }
    }
  });
  L([-.7, 1.75, 2.75], [1.4, 0, 0], [0, -.3, 0], NL, 9);                                       // una lámpara floja encima de la mesa
  [plane.screen("cdj1"), plane.screen("cdj2"), plane.lap()].forEach((c, i) => L(c[0], V.sub(c[1], c[0]), V.sub(c[3], c[0]), NL + 1 + i, 10 + i));
  for (const q of o.hands || []) hand(sc, M, q);
  if (o.crowd != null) people(sc, o.crowd, o.hype);
  const E = G.EYE, a = E.pitch * PI / 180; sc.cam = o.cam || { from: E.from, to: V.add(E.from, [0, cos(a), sin(a)]), fov: E.fov };
  sc.env = [0, 0, 0]; sc.gain = 0; sc.clamp = 5; sc.vis = 0; sc.maxb = o.maxb || 5; sc.ris = 10; sc.mode = o.mode || 0; return sc;
}
