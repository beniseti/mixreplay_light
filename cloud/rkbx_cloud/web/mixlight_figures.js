// Formas de las tiras vistas desde arriba y montador de formas compuestas. Lo usan la tienda y el
// simulador del panel de costes. Las formas normales son las de lights.layout (fx.js); «path» (dibujada)
// y «chain» (compuesta) solo existen en la tienda.
import {shapeLocal} from "../static/fx.js";

const RAD = Math.PI / 180;

// Largo mínimo de una curva impresa: 15 cm por cada 45°
export const curveCm = (deg) => Math.max(15, Math.abs(deg) / 45 * 15);

// Recorrido de una forma compuesta, en metros y centrado. Grados positivos = gira hacia la derecha.
export function chainPoints(pieces) {
  let x = 0, y = 0, a = 0;
  const pts = [[0, 0]];
  const go = (d) => { x += Math.cos(a) * d; y += Math.sin(a) * d; pts.push([x, y]); };
  for (const p of Array.isArray(pieces) ? pieces : []) {
    const deg = Number(p.deg) || 0, len = (Number(p.cm) || (p.kind === "curve" ? curveCm(deg) : 15)) / 100;
    if (p.kind === "corner") { go(len / 2); a += deg * RAD; go(len / 2); continue; }
    const n = p.kind === "curve" ? Math.max(2, Math.ceil(Math.abs(deg) / 6)) : 1;
    for (let i = 0; i < n; i++) {
      const step = p.kind === "curve" ? deg * RAD / n : 0;
      a += step / 2; go(len / n); a += step / 2;
    }
  }
  const xs = pts.map((q) => q[0]), ys = pts.map((q) => q[1]);
  const cx = (Math.min(...xs) + Math.max(...xs)) / 2, cy = (Math.min(...ys) + Math.max(...ys)) / 2;
  return pts.map((q) => [q[0] - cx, q[1] - cy]);
}

// Recorrido de una tira en metros de la sala (W × D)
export function trace(s, W, D) {
  if (s.shape === "path") {
    const p = (Array.isArray(s.points) ? s.points : []).map((q) => [+q[0], +q[1]]);
    return s.closed && p.length > 2 ? [...p, p[0]] : p;
  }
  const shape = s.shape || "line", a = (s.angle || 0) * RAD, cx = (s.x ?? .5) * W, cy = (s.y ?? .5) * D;
  const place = ([u, v]) => [cx + Math.cos(a) * u - Math.sin(a) * v, cy + Math.sin(a) * u + Math.cos(a) * v];
  if (shape === "chain") return chainPoints(s.pieces).map(place);
  const g = {shape, len: (Number(s.length_cm) || (Number(s.leds) || 14) * 5) / 100, bend: s.bend ?? (shape === "corner" ? 90 : 180),
    split: s.split ?? .5, ratio: s.ratio ?? 2, rev: !!s.reverse, segs: Math.max(1, s.segments || 1), gap: (Number(s.gap_cm) || 0) / 100};
  const n = shape === "line" || shape === "vline" ? 1 : 96;
  return Array.from({length: n + 1}, (_, i) => place(shapeLocal(g, i / n)));
}

// n puntos repartidos por igual a lo largo de un recorrido
export function along(pts, n) {
  const at = [0];
  for (let i = 1; i < pts.length; i++) at.push(at[i - 1] + Math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]));
  const total = at[at.length - 1], out = [];
  for (let k = 0, i = 1; k < n; k++) {
    const d = (k + .5) / n * total;
    while (i < pts.length - 1 && at[i] < d) i++;
    const f = at[i] > at[i - 1] ? (d - at[i - 1]) / (at[i] - at[i - 1]) : 0;
    out.push([pts[i - 1][0] + (pts[i][0] - pts[i - 1][0]) * f, pts[i - 1][1] + (pts[i][1] - pts[i - 1][1]) * f]);
  }
  return out;
}

export const svgPath = (p) => p.map((q, i) => (i ? "L" : "M") + q[0].toFixed(3) + " " + q[1].toFixed(3)).join("");

export const pieceName = (p, T) => p.kind === "line" ? T.line : `${p.kind === "corner" ? T.corner : T.curve} ${p.deg}°`;

const ADD = [["line", 0], ["curve", 90], ["curve", -90], ["curve", 45], ["curve", -45], ["corner", 90], ["corner", -90]];

// Montador: lista ordenada de piezas con su largo, y botones para añadir. `pieces` se cambia en su sitio.
export function chainEditor(host, pieces, T, onChange) {
  const change = () => { draw(); onChange(); };
  function draw() {
    host.innerHTML = `<ol class="pieces">${pieces.map((p, i) => `<li><b>${pieceName(p, T)}</b>
      <label><input type="number" data-cm="${i}" min="${p.kind === "curve" ? curveCm(p.deg) : 5}" max="1000" step="5" value="${p.cm}" aria-label="${T.length}"> cm</label>
      <button type="button" data-rm="${i}" title="${T.remove}" aria-label="${T.remove}">✕</button></li>`).join("")}</ol>
      <div class="row">${ADD.map(([kind, deg], i) => `<button type="button" data-add="${i}">＋ ${pieceName({kind, deg}, T)}</button>`).join("")}</div>`;
    host.querySelectorAll("[data-cm]").forEach((el) => el.onchange = () => {
      const p = pieces[+el.dataset.cm];
      p.cm = Math.min(1000, Math.max(+el.min, Number(el.value) || 0));
      change();
    });
    host.querySelectorAll("[data-rm]").forEach((b) => { b.disabled = pieces.length < 2; b.onclick = () => { pieces.splice(+b.dataset.rm, 1); change(); }; });
    host.querySelectorAll("[data-add]").forEach((b) => b.onclick = () => {
      const [kind, deg] = ADD[+b.dataset.add];
      if (pieces.length < 60) pieces.push({kind, deg, cm: kind === "curve" ? curveCm(deg) : 15});
      change();
    });
  }
  draw();
}

// La forma que puso de ejemplo el usuario: curva, dos rectas y curva hacia el otro lado
export const exampleChain = () => [{kind: "curve", deg: 90, cm: 30}, {kind: "line", deg: 0, cm: 15},
  {kind: "line", deg: 0, cm: 15}, {kind: "curve", deg: -90, cm: 30}];
