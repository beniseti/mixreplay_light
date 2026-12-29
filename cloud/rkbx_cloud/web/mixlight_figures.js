// Formas de las tiras vistas desde arriba y montador de formas compuestas. Lo usan la tienda y el
// simulador del panel de costes. Las formas normales son las de lights.layout (fx.js); «path» (dibujada)
// y «chain» (compuesta) solo existen en la tienda.
import {shapeLocal, zigzagPieces} from "../static/fx.js";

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
  const n = shape === "line" || shape === "vline" ? 1 : shape === "zigzag" ? 12 * zigzagPieces(g.len) : 96;
  return Array.from({length: n + 1}, (_, i) => place(shapeLocal(g, i / n)));
}

// Trozos con luces de un recorrido: uno solo o, si las partes van separadas por cable (gap_cm), uno por parte
export function litParts(s, pts) {
  const n = Math.max(1, s.segments || 1), gap = Number(s.gap_cm) || 0, lit = Number(s.length_cm) || (Number(s.leds) || 14) * 5;
  if (n < 2 || gap <= 0 || pts.length < 2 || s.shape === "chain" || s.shape === "path" || s.shape === "text") return [pts];
  const at = [0];
  for (let i = 1; i < pts.length; i++) at.push(at[i - 1] + Math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]));
  const k = at[at.length - 1] / (lit + gap * (n - 1));
  const point = (d) => {
    let i = 1;
    while (i < pts.length - 1 && at[i] < d) i++;
    const f = at[i] > at[i - 1] ? (d - at[i - 1]) / (at[i] - at[i - 1]) : 0;
    return [pts[i - 1][0] + (pts[i][0] - pts[i - 1][0]) * f, pts[i - 1][1] + (pts[i][1] - pts[i - 1][1]) * f];
  };
  return Array.from({length: n}, (_, j) => {
    const a = j * (lit / n + gap) * k, b = a + lit / n * k;
    return [point(a), ...pts.filter((_, i) => at[i] > a && at[i] < b), point(b)];
  });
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

export const pieceName = (p, T) => p.kind === "line" ? T.line : `${p.kind === "corner" ? T.corner : T.curve} ${fmtDeg(p.deg)}°`;

const ADD = [["line", 0], ["curve", 90], ["curve", -90], ["curve", 45], ["curve", -45], ["corner", 90], ["corner", -90]];
const P = 15;                                   // cm de cada pieza impresa

// Pieza de las curvas: 90° (muy cerrada), 45° (cerrada) o 22,5° (abierta) en 15 cm; sin indicar, la que mejor
// encaja con su largo (`ratio` = largo ÷ el que tendría con piezas de 45°)
const PIECES = [90, 45, 22.5];
const nearestPiece = (ratio, deg) => ratio >= 1.5 ? 22.5 : ratio > 0 && ratio < .75 && Math.abs(deg) >= 90 && deg % 90 === 0 ? 90 : 45;
const pieceDeg = (p) => PIECES.includes(p.piece) ? p.piece : nearestPiece((Number(p.cm) || 0) / curveCm(p.deg), Number(p.deg) || 0);

// Deja cada pieza en medidas que se pueden imprimir (decisión del usuario, 20 diciembre 2026): rectas y
// esquinas de 15 en 15 cm; curvas con piezas enteras de 90°, 45° o 22,5°. Cambia `pieces` en su sitio.
export function fitChain(pieces) {
  for (const p of pieces) {
    if (p.kind === "curve") {
      const pd = pieceDeg(p), sign = (Number(p.deg) || 1) < 0 ? -1 : 1;
      const deg = Math.min(360, Math.max(pd, Math.round(Math.abs(Number(p.deg) || 90) / pd) * pd));
      Object.assign(p, {piece: pd, deg: sign * deg, cm: deg / pd * P});
    } else p.cm = Math.min(1000, Math.max(P, Math.round((Number(p.cm) || P) / P) * P));
  }
  return pieces;
}
const fmtDeg = (d) => Number(d).toLocaleString(document.documentElement.lang || "es").replace("-", "−");

// Montador: lista ordenada de piezas con su largo, y botones para añadir. `pieces` se cambia en su sitio.
export function chainEditor(host, pieces, T, onChange) {
  const change = () => { fitChain(pieces); draw(); onChange(); };
  function draw() {
    host.innerHTML = `<ol class="pieces">${pieces.map((p, i) => `<li><b>${p.kind === "curve" ? T.curve : pieceName(p, T)}</b>
      ${p.kind === "curve" ? `<select data-piece="${i}" aria-label="${T.curve}">${[[90, T.tightest || "90°"], [45, T.tight || "45°"], [22.5, T.wide || "22,5°"]].map(([v, t]) =>
          `<option value="${v}" ${v === pieceDeg(p) ? "selected" : ""}>${t}</option>`).join("")}</select>
        <select data-deg="${i}" aria-label="${T.angle || "°"}">${[...Array(Math.round(720 / pieceDeg(p)) + 1).keys()].map((k) => -360 + k * pieceDeg(p))
          .filter((d) => d).map((d) => `<option value="${d}" ${d === p.deg ? "selected" : ""}>${fmtDeg(d)}°</option>`).join("")}</select>
        <span class="small">${p.cm} cm</span>`
      : `<label><input type="number" data-cm="${i}" min="${P}" max="1000" step="${P}" value="${p.cm}" aria-label="${T.length}"> cm</label>`}
      <button type="button" data-rm="${i}" data-icon="close" title="${T.remove}" aria-label="${T.remove}"></button></li>`).join("")}</ol>
      <div class="row">${ADD.map(([kind, deg], i) => `<button type="button" data-add="${i}" data-icon="plus">${pieceName({kind, deg}, T)}</button>`).join("")}</div>`;
    host.querySelectorAll("[data-cm]").forEach((el) => el.onchange = () => { pieces[+el.dataset.cm].cm = Number(el.value) || P; change(); });
    host.querySelectorAll("[data-piece]").forEach((el) => el.onchange = () => { pieces[+el.dataset.piece].piece = Number(el.value); change(); });
    host.querySelectorAll("[data-deg]").forEach((el) => el.onchange = () => { pieces[+el.dataset.deg].deg = Number(el.value); change(); });
    host.querySelectorAll("[data-rm]").forEach((b) => { b.disabled = pieces.length < 2; b.onclick = () => { pieces.splice(+b.dataset.rm, 1); change(); }; });
    host.querySelectorAll("[data-add]").forEach((b) => b.onclick = () => {
      const [kind, deg] = ADD[+b.dataset.add];
      if (pieces.length < 60) pieces.push({kind, deg, cm: kind === "curve" ? curveCm(deg) : P});
      change();
    });
  }
  fitChain(pieces);
  draw();
}

// La forma que puso de ejemplo el usuario: curva, dos rectas y curva hacia el otro lado
export const exampleChain = () => [{kind: "curve", deg: 90, cm: 30}, {kind: "line", deg: 0, cm: 15},
  {kind: "line", deg: 0, cm: 15}, {kind: "curve", deg: -90, cm: 30}];

export const PIECE_CM = P, MAX_PARTS = 8;       // partes por tira, como layout.js
export const snap = (cm) => Math.max(P, Math.round((Number(cm) || P) / P) * P);
export const partsOf = (s) => clamp(Math.round(Number(s.segments) || 1), 1, MAX_PARTS);
export const lengthOf = (s) => Number(s.length_cm) || (Number(s.leds) || 14) * 5;
const clamp = (v, a, b) => Math.min(b, Math.max(a, v));

// Copia de un montaje tal como se encarga: medidas que se pueden imprimir y como mucho `max` tiras por
// controlador. La usan la tienda y el precio del Configurador, así los dos calculan lo mismo.
export function shopLayout(layout, max) {
  const l = split(JSON.parse(JSON.stringify(layout)), max);
  l.strips.forEach(fitStrip);
  return l;
}
// Cada controlador, con sus tiras (como mucho las que admite): si un montaje trae más, se reparten
function split(l, max) {
  const n = Math.max(1, (l.controllers || []).length), groups = [];
  for (let c = 0; c < n; c++) {
    const own = l.strips.filter((s) => { const k = Number(s.controller) || 0; return (k >= 0 && k < n ? k : 0) === c; });
    do groups.push(own.splice(0, max)); while (own.length);
  }
  groups.forEach((g, c) => g.forEach((s) => { s.controller = c; }));
  l.controllers = groups.map((_, c) => (l.controllers || [])[c] || {name: `Placa ${c + 1}`});
  l.strips = groups.flat();
  return l;
}

// ------------------------------------------------------------ medidas que se pueden imprimir
// Las piezas impresas miden 15 cm: una curva de 90° (4 hacen un círculo de 60 cm), de 45° (8, 120 cm) o de
// 22,5° (16, 240 cm).
// Un arco son piezas enteras del mismo tipo; esquina y rectángulo, lados de 15 en 15 cm.
export function pieceOf(s) {
  if (PIECES.includes(s.piece_deg)) return s.piece_deg;
  const deg = s.shape === "circle" ? 360 : Math.abs(Number(s.bend) || 180);
  return nearestPiece(lengthOf(s) / (deg / 45 * P), deg);
}
export function rectSides(s) {
  const L = lengthOf(s), k = Math.max(.1, Math.min(10, Number(s.ratio) || 2));
  return [snap(L * k / (2 * (k + 1))), snap(L / (2 * (k + 1)))];
}
const ACCENTS = {Á: "A", À: "A", Ä: "A", Â: "A", É: "E", È: "E", Ë: "E", Ê: "E", Í: "I", Ì: "I", Ï: "I", Î: "I", Ó: "O", Ò: "O", Ö: "O", Ô: "O", Ú: "U", Ù: "U", Ü: "U", Û: "U", Ç: "C"};
export const cleanText = (t) => [...String(t || "").toUpperCase()].map((c) => ACCENTS[c] || c).filter((c) => /[A-ZÑ0-9 !?¡¿]/.test(c)).join("").slice(0, 16) || "MIX";
export function fitStrip(s) {
  const shape = s.shape || "line";
  if (shape === "vline" || shape === "text") delete s.mount;      // la vertical va en su base; las letras, de pie
  if (shape === "arc" || shape === "circle") {
    const pd = pieceOf(s), sign = (Number(s.bend) || 1) < 0 ? -1 : 1;
    const deg = shape === "circle" ? 360 : Math.min(360 - pd, Math.max(pd, Math.round(Math.abs(Number(s.bend) || 180) / pd) * pd));
    s.piece_deg = pd;
    if (shape === "arc") s.bend = sign * deg; else delete s.bend;
    s.length_cm = deg / pd * P;
  } else if (shape === "corner") {
    const L = Math.max(2 * P, snap(lengthOf(s))), a = Math.min(L - P, snap(L * (s.split ?? .5))), b = snap(L - a);
    s.length_cm = a + b; s.split = a / (a + b); s.bend = (Number(s.bend) || 90) < 0 ? -90 : 90;
  } else if (shape === "rect") {
    const [w, h] = rectSides(s);
    s.length_cm = 2 * (w + h); s.ratio = w / h;
  } else if (shape === "zigzag") s.length_cm = Math.min(2000 - 2000 % P, snap(lengthOf(s)));
  else if (shape === "chain") fitChain(s.pieces || []);
  else if (shape === "text") {                 // letras impresas de 10 cm: una pieza por letra (rkbx_lights/letters.py)
    s.text = cleanText(s.text);
    const n = [...s.text].filter((c) => c !== " ").length;
    s.length_cm = Math.round([...s.text].length * 10.3);
    s.segments = s.letter_zones === false ? 1 : Math.max(1, n);
  } else {                                     // con cable entre partes, cada parte son piezas enteras
    s.segments = partsOf(s);
    s.gap_cm = s.segments > 1 ? clamp(Math.round(Number(s.gap_cm) || 0), 0, 1000) : 0;
    const step = s.gap_cm ? P * s.segments : P;
    s.length_cm = clamp(Math.round(lengthOf(s) / step), 1, Math.floor(2000 / step)) * step;
  }
  return s;
}
