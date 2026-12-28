// MixReplay — resumen de una sesión en 30 o 60 segundos (lo usa review.html, en el PC y en la nube).
//
//   const map = songsOf(ctx);                     qué tema suena en cada momento y con cuánta fuerza
//   const picks = autoPick(map, 30, 5);           los temas que caben (los más intensos), en su orden
//   const clips = arrange(map, picks, 30);        [{song, start, len}]: qué trozo de cada uno y cuánto dura
//   const reel = await buildReel(clips, 30, load) el audio montado, con cada corte en un golpe
//   drawFrame(g, w, h, t, reel, info)             un fotograma del vídeo (info.gear: el equipo elegido, de booth.js)
//
// Aquí no hay textos para el usuario: los pone la página, que es la que se traduce.

export const RATE = 48000;
const STEP = 0.25;                                   // s de cada muestra de la intensidad
const PAD = 2.5;                                     // s de audio de más a cada lado, para buscar el golpe
const FADE = 0.35;                                   // s que se cruzan dos temas
const clamp = (v, a, b) => Math.max(a, Math.min(b, v));

function percentile(list, p) {
  const s = Float32Array.from(list).sort();
  return s.length ? s[Math.min(s.length - 1, Math.floor(s.length * p))] : 0;
}

// ------------------------------------------------------------------ qué suena y con cuánta fuerza
// ctx: {duration, mix (parseMixer), peaks, peaksPerS, at(t), track(deck, t), pos(k, t), audible(d), marks: [{t, name}]}
export function songsOf(ctx) {
  const n = Math.max(1, Math.floor(ctx.duration / STEP)), E = new Float32Array(n), busy = new Float32Array(n);
  const level = levels(ctx, n), songs = new Map(), waves = new Map();
  let prev = null;
  for (let i = 0; i < n; i++) {
    const t = i * STEP, r = ctx.mix ? ctx.at(t) : null;
    let song = null, k = -1;
    if (r) {
      const on = r.d.map((d, j) => (ctx.audible(d) ? j : -1)).filter((j) => j >= 0);
      if (on.length) {
        const top = Math.max(...on.map((j) => r.d[j].fader));
        k = on.includes(prev) && r.d[prev].fader > top - 0.02 ? prev : on.find((j) => r.d[j].fader === top);
        prev = k;
        busy[i] = on.some((j) => j !== k && r.d[j].fader > 0.3) ? 1 : 0;
        const tr = ctx.track(k + 1, t);
        if (tr && (tr.title || tr.artist)) song = { title: tr.title || "", artist: tr.artist || "", bpm: r.d[k].bpm || tr.bpm || null, camelot: tr.camelot || null, deck: k + 1, wave: tr.anlz_path };
      }
    } else if (!ctx.mix) {
      const m = ctx.marks.filter((x) => x.t <= t).pop();
      if (m) song = { title: m.name, artist: "", bpm: m.bpm || null, camelot: m.camelot || null, deck: m.deck || 1 };
    }
    E[i] = level[i];
    if (!song) continue;
    const w = r && waveOf(ctx, song.wave, waves), pos = w && ctx.pos(k, t);
    if (w && pos != null) {
      const j = Math.floor(pos / STEP), d = r.d[k], eq = (v) => (v == null ? 1 : Math.min(1, v * 2));
      if (j >= 0 && j < w.n) E[i] = (0.4 * w.low[j] * eq(d.low) + 0.3 * w.mid[j] * eq(d.mid) + 0.3 * w.high[j] * eq(d.high)) * (0.6 + 0.4 * level[i]);
    }
    const key = `${song.title}|${song.artist}`.trim().toLowerCase();
    if (!songs.has(key)) songs.set(key, { ...song, key, segs: [] });
    const segs = songs.get(key).segs, last = segs[segs.length - 1];
    if (last && t - last[1] < STEP * 1.5) last[1] = t + STEP; else segs.push([t, t + STEP]);
  }
  const map = { duration: ctx.duration, E, busy, songs: [], cum: cumulate(E), cumBusy: cumulate(busy) };
  map.songs = [...songs.values()].map((s) => ({ ...s, cap: Math.max(...s.segs.map(([a, b]) => b - a)) })).sort((a, b) => a.segs[0][0] - b.segs[0][0]);
  return map;
}

function levels(ctx, n) {                            // lo fuerte que suena la grabación, 0..1
  const out = new Float32Array(n).fill(1), p = ctx.peaks;
  if (!p || !p.length) return out;
  for (let i = 0; i < n; i++) {
    const a = Math.floor(i * STEP * ctx.peaksPerS), b = Math.max(a + 1, Math.floor((i + 1) * STEP * ctx.peaksPerS));
    let sum = 0, m = 0;
    for (let j = a; j < b && j < p.length; j++) { sum += p[j]; m++; }
    out[i] = m ? sum / m : 0;
  }
  const top = percentile(out, 0.95) || 1;
  return out.map((v) => Math.min(1, v / top));
}

function waveOf(ctx, path, cache) {                  // onda del tema en trozos de STEP, cada banda respecto a lo normal en él
  if (!path) return null;
  if (cache.has(path)) return cache.get(path);
  const w = ctx.mix.waves[path];
  let out = null;
  if (w && w.low.length) {
    out = { n: Math.floor(w.low.length / w.perS / STEP) };
    for (const band of ["low", "mid", "high"]) {
      const v = new Float32Array(out.n);
      for (let i = 0; i < out.n; i++) {
        const a = Math.floor(i * STEP * w.perS), b = Math.max(a + 1, Math.floor((i + 1) * STEP * w.perS));
        let sum = 0;
        for (let j = a; j < b; j++) sum += w[band][j] || 0;
        v[i] = sum / (b - a);
      }
      const top = percentile(v, 0.95) || 1;
      out[band] = v.map((x) => Math.min(1.2, x / top));
    }
  }
  cache.set(path, out);
  return out;
}

function cumulate(v) {
  const c = new Float64Array(v.length + 1);
  for (let i = 0; i < v.length; i++) c[i + 1] = c[i] + v[i];
  return c;
}
function mean(cum, a, b) {                           // media entre los segundos a y b
  const i = clamp(Math.round(a / STEP), 0, cum.length - 1), j = clamp(Math.round(b / STEP), 0, cum.length - 1);
  return j > i ? (cum[j] - cum[i]) / (j - i) : 0;
}

// ------------------------------------------------------------------ qué trozo de cada tema
// Los mejores trozos de `len` segundos del tema, el primero el más intenso: fuerza media, más si entra de golpe
// (un drop), menos si suenan dos temas a la vez. Se miran siempre LOOK segundos: con trozos de 5 s se escogían otros
// momentos, y peores, que con los de 10 (visto por el usuario).
const LOOK = 10;
export function bestStarts(map, song, len, count = 4) {
  const all = [];
  for (const [a, b] of song.segs) for (let s = a, look = Math.min(Math.max(len, LOOK), b - a); look >= len - 1e-6 && s + look <= b + 1e-6; s += STEP) {
    const rise = s - 2 >= a ? clamp(mean(map.cum, s, s + 2) - mean(map.cum, s - 2, s), 0, 1) : 0;
    all.push({ start: s, rise, a, score: mean(map.cum, s, s + look) + 0.5 * rise - 0.3 * mean(map.cumBusy, s, s + look) });
  }
  all.sort((x, y) => y.score - x.score);
  const out = [], apart = Math.max(len, LOOK);
  for (const c of all) {
    if (out.every((o) => Math.abs(o.start - c.start) >= apart)) out.push(c);
    if (out.length >= count) break;
  }
  // Un compás de lo de antes (medio si se come casi todo el trozo): el drop se nota si se oye llegar
  const bar = 240 / (song.bpm || 125), lead = bar <= 0.4 * len ? bar : bar / 2;
  return out.map((c) => ({ score: c.score, drop: c.rise > 0.2 ? c.start : null, start: c.rise > 0.2 && c.start - lead >= c.a ? c.start - lead : c.start }));
}

export const maxClips = (total, min) => Math.floor(total / min);
export const usable = (map, min) => map.songs.filter((s) => s.cap >= min);

// Sin temas reconocidos (o demasiado cortos): trozos repartidos por la sesión
function zones(map, total, min) {
  const n = Math.max(1, Math.min(maxClips(total, min), Math.floor(map.duration / min))), len = map.duration / n;
  return Array.from({ length: n }, (_, i) => ({ key: `zone${i}`, title: "", artist: "", bpm: null, camelot: null, deck: i % 2 + 1, segs: [[i * len, (i + 1) * len]], cap: len }));
}

export function autoPick(map, total, min) {
  let songs = usable(map, min);
  if (!songs.length) songs = zones(map, total, min);
  const n = Math.min(maxClips(total, min), songs.length), len = Math.max(min, total / n);
  return songs.map((song) => ({ song, score: (bestStarts(map, song, Math.min(len, song.cap), 1)[0] || { score: -1 }).score }))
    .sort((x, y) => y.score - x.score).slice(0, n)
    .sort((x, y) => x.song.segs[0][0] - y.song.segs[0][0]).map(({ song }) => ({ song, start: null, alt: 0 }));
}

// Reparte el tiempo a partes iguales; lo que un tema corto no puede llenar pasa a los demás
export function allot(total, caps) {
  const out = caps.map(() => 0);
  let open = caps.map((_, i) => i), left = total;
  while (open.length) {
    const each = left / open.length, full = open.filter((i) => caps[i] <= each);
    if (!full.length) { for (const i of open) out[i] = each; break; }
    for (const i of full) { out[i] = caps[i]; left -= caps[i]; }
    open = open.filter((i) => !full.includes(i));
  }
  return out;
}

// picks: [{song, start (elegido a mano) o null, alt (0 = la mejor parte, 1 = la siguiente…)}]
export function arrange(map, picks, total) {
  const lens = allot(total, picks.map((p) => p.song.cap));
  return picks.map((p, i) => {
    const len = lens[i];
    if (p.start != null) return { song: p.song, len, start: fit(p.song, p.start, len), drop: null };
    const best = bestStarts(map, p.song, len), b = best[p.alt % best.length];
    return { song: p.song, len, start: fit(p.song, b ? b.start : p.song.segs[0][0], len), drop: b ? b.drop : null };
  });
}

// Mete el trozo dentro de donde suena el tema (en el hueco más cercano en el que cabe)
export function fit(song, start, len) {
  let best = song.segs[0][0], far = Infinity;
  for (const [a, b] of song.segs) {
    if (b - a < len - 1e-6) continue;
    const s = clamp(start, a, Math.max(a, b - len));
    if (Math.abs(s - start) < far) { far = Math.abs(s - start); best = s; }
  }
  return best;
}

// ------------------------------------------------------------------ audio
// Filtro (paso bajo o alto, de ida y de vuelta para no retrasar los ataques) y energía de una banda cada 5 ms
function filter(x, hz, high, again = true) {
  const w = 2 * Math.PI * hz / RATE, c = Math.cos(w), al = Math.sin(w) / Math.SQRT2, a0 = 1 + al, k = (high ? 1 + c : 1 - c) / a0;
  const b0 = k / 2, b1 = high ? -k : k, a1 = -2 * c / a0, a2 = (1 - al) / a0, y = new Float32Array(x.length);
  let x1 = 0, x2 = 0, y1 = 0, y2 = 0;
  for (let i = 0; i < x.length; i++) { const v = b0 * (x[i] + x2) + b1 * x1 - a1 * y1 - a2 * y2; x2 = x1; x1 = x[i]; y2 = y1; y1 = v; y[i] = v; }
  y.reverse();
  return again ? filter(y, hz, high, false) : y;
}
const HOP = RATE / 200;
function envelope(x) {
  const out = new Float32Array(Math.floor(x.length / HOP));
  for (let i = 0; i < out.length; i++) { let sum = 0; for (let j = i * HOP, e = j + HOP; j < e; j++) sum += x[j] * x[j]; out[i] = Math.sqrt(sum / HOP); }
  return out;
}

// Dónde cae el bombo: se pliegan los ataques sobre la duración de un beat. Cuentan sobre todo de 130 a 2000 Hz: en
// los graves solos, el bajo a contratiempo gana al bombo (medido con 69 temas y su rejilla de Rekordbox: acertaba el
// 45 % de los trozos y así el 82 %, el 90 % con bombo).
export function findBeat(x, bpm) {
  if (!bpm || bpm < 40 || bpm > 300) return null;
  const low = envelope(filter(x, 130)), lm = envelope(filter(filter(x, 130, true), 400)), mid = envelope(filter(filter(x, 400, true), 2000));
  const n = low.length, rise = new Float32Array(n);
  for (const [band, much] of [[lm, 1], [mid, 1], [low, 0.5]]) {
    const top = percentile(band, 0.95) || 1;
    for (let i = 2; i < n; i++) rise[i] += much * Math.max(0, band[i] - band[i - 2]) / top;
  }
  let best = null;
  for (let f = -2; f <= 2; f++) {                    // el BPM apuntado puede ir una pizca corrido
    const period = 60 / bpm * (1 + f * 0.001) * 200, bins = Math.floor(period), times = Math.floor(n / period) - 1, sum = new Float32Array(bins);
    if (times < 4) return null;
    for (let b = 0; b < bins; b++) { for (let k = 0; k < times; k++) sum[b] += rise[Math.floor(b + k * period)]; sum[b] /= times; }
    const avg = sum.reduce((p, q) => p + q, 0) / bins;
    for (let b = 0; b < bins; b++) { const v = (sum[b] + 0.5 * (sum[(b + 1) % bins] + sum[(b + bins - 1) % bins])) / 2; if (!best || v > best.v) best = { v, phase: b / 200, period: period / 200, sure: avg > 0 ? v / avg : 0 }; }
  }
  return best.sure > 1.5 ? { ...best, low } : null;
}

// Las marcas pueden ir hasta medio segundo corridas respecto al audio: el drop es el golpe cercano en el que
// más suben los graves
function findDrop(beat, near) {
  const { low, phase, period } = beat, span = Math.round(period * 200), sum = (a) => { let v = 0; for (let i = Math.max(0, a); i < a + span && i < low.length; i++) v += low[i]; return v; };
  let best = near, top = -Infinity;
  for (let t = phase; t < low.length / 200 - period; t += period) {
    if (Math.abs(t - near) > 0.8) continue;
    const i = Math.round(t * 200), v = sum(i) - sum(i - span);
    if (v > top) { top = v; best = t; }
  }
  return best;
}

// load(desde, segundos) → AudioBuffer a 48 kHz de ese trozo de la sesión
export async function buildReel(clips, total, load) {
  const seconds = Math.min(total, clips.reduce((n, c) => n + c.len, 0)), size = Math.round(seconds * RATE), L = new Float32Array(size), R = new Float32Array(size);
  const parts = await inOrder(clips, async (c) => {
    const from = Math.max(0, c.start - PAD), buf = await load(from, c.start - from + c.len + PAD), l = buf.getChannelData(0), r = buf.numberOfChannels > 1 ? buf.getChannelData(1) : l;
    const mono = l.map((v, i) => (v + r[i]) / 2), beat = findBeat(mono, c.song.bpm);
    let at = c.start - from;                         // segundo del trozo cargado en el que empieza: en el golpe más cercano
    if (beat && c.drop != null) at += findDrop(beat, c.drop - from) - (c.drop - from);
    if (beat) { const k = Math.max(0, Math.round((at - beat.phase) / beat.period)); at = beat.phase + k * beat.period; }
    return { from, l, r, at, beat: beat ? beat.period : null };
  });
  // Cada corte cae en un golpe del tema que se va: el que llega entra con el suyo
  const out = [];
  let pos = 0, ideal = 0;
  clips.forEach((c, i) => {
    const p = parts[i], last = i === clips.length - 1;
    ideal += c.len;
    let end = last ? seconds : ideal;
    if (!last && p.beat) end = pos + Math.max(1, Math.round((ideal - pos) / p.beat)) * p.beat;
    end = Math.min(end, seconds);
    out.push({ song: c.song, from: pos, to: end, start: p.from + p.at, beat: p.beat });
    pos = end;
  });
  out.forEach((c, i) => {
    const p = parts[i], a = Math.round(c.from * RATE), b = Math.round(c.to * RATE), src = Math.round(p.at * RATE) - a;
    const pre = i ? Math.min(Math.round(FADE * RATE), a, a + src) : 0, tail = i < out.length - 1 ? Math.min(Math.round(FADE * RATE), b - a) : 0;
    for (let k = a - pre; k < b && k < size; k++) {
      const g = k < a ? Math.sin((k - a + pre) / pre * Math.PI / 2) : k >= b - tail ? Math.cos((k - b + tail) / tail * Math.PI / 2) : 1;
      L[k] += (p.l[k + src] || 0) * g; R[k] += (p.r[k + src] || 0) * g;
    }
  });
  // Al máximo sin saturar: muchas grabaciones quedan bajas (como mucho, el triple)
  let top = 0;
  for (const ch of [L, R]) for (let i = 0; i < size; i++) top = Math.max(top, Math.abs(ch[i]));
  const gain = top ? Math.min(3, 0.95 / top) : 1;
  for (const ch of [L, R]) for (let i = 0; i < size; i++) ch[i] *= gain;
  return { seconds, clips: out, L, R, bands: bandsOf(L, R), numberOfChannels: 2, getChannelData: (c) => (c ? R : L) };
}

async function inOrder(list, fn) {                   // de tres en tres, para no cargar el servidor
  const out = new Array(list.length);
  let next = 0;
  await Promise.all([0, 1, 2].map(async () => { while (next < list.length) { const i = next++; out[i] = await fn(list[i]); } }));
  return out;
}

const COLS = 100;                                    // columnas por segundo de la onda que se dibuja
function bandsOf(L, R) {
  const hop = RATE / COLS, n = Math.floor(L.length / hop), out = { low: new Float32Array(n), mid: new Float32Array(n), high: new Float32Array(n) };
  const al = 1 - Math.exp(-2 * Math.PI * 180 / RATE), ah = 1 - Math.exp(-2 * Math.PI * 2500 / RATE);
  let l1 = 0, l2 = 0, h1 = 0;
  for (let i = 0; i < n; i++) {
    let lo = 0, mi = 0, hi = 0;
    for (let j = i * hop, e = j + hop; j < e; j++) {
      const x = (L[j] + R[j]) / 2;
      l1 += al * (x - l1); l2 += al * (l1 - l2); h1 += ah * (x - h1);
      lo = Math.max(lo, Math.abs(l2)); mi = Math.max(mi, Math.abs(h1 - l2)); hi = Math.max(hi, Math.abs(x - h1));
    }
    out.low[i] = lo; out.mid[i] = mi; out.high[i] = hi;
  }
  for (const k of Object.keys(out)) { const top = percentile(out[k], 0.98) || 1; out[k] = out[k].map((v) => Math.min(1, v / top)); }
  return out;
}

// ------------------------------------------------------------------ dibujo
const SANS = 'Geist, "Segoe UI", system-ui, sans-serif', MONO = '"Geist Mono", ui-monospace, Consolas, monospace';
const DECK = ["#22E5FF", "#FF2BD6"], LOGO = [[0.4, 0], [1, 1], [0.65, 0], [0.85, 1]];
const LAYERS = [["low", "#2F7CFF", 1], ["mid", "#FFA53D", 0.8], ["high", "#F4F2FF", 0.55]];

function wrap(g, text, max, lines) {
  const out = [""];
  for (const word of String(text).trim().split(/\s+/)) {
    const next = out[out.length - 1] ? `${out[out.length - 1]} ${word}` : word;
    if (g.measureText(next).width <= max || !out[out.length - 1]) out[out.length - 1] = next; else out.push(word);
  }
  const cut = out.length > lines;
  out.length = Math.min(out.length, lines);
  return out.map((x, i) => {
    let s = cut && i === lines - 1 ? `${x}…` : x;
    while (s.length > 2 && g.measureText(s).width > max) s = `${s.slice(0, -2)}…`;
    return s;
  });
}

const deckOf = (c) => c.deck || c.song.deck, onRight = (c) => (deckOf(c) - 1) % 2 === 1;
function platter(g, x, y, r, clip, t, kick) {
  const col = DECK[(deckOf(clip) - 1) % 2], ring = (rad, w, c, a = 1) => { g.globalAlpha = a; g.beginPath(); g.arc(x, y, rad, 0, 7); g.strokeStyle = c; g.lineWidth = w; g.stroke(); g.globalAlpha = 1; };
  const disc = (rad, c) => { g.beginPath(); g.arc(x, y, rad, 0, 7); g.fillStyle = c; g.fill(); };
  disc(r, "#08080A"); ring(r, r * 0.012, "#2A2A30");
  ring(r * 0.955, r * (0.016 + 0.026 * kick), col, 0.35 + 0.65 * kick);
  disc(r * 0.89, "#141417");
  for (let k = 0; k < 9; k++) ring(r * (0.84 - k * 0.05), r * 0.006, "#212127");
  const spin = (t - clip.from) * 200 * Math.PI / 180;       // 33⅓ vueltas por minuto
  g.save(); g.translate(x, y);
  for (const at of [-0.75, Math.PI - 0.75]) { g.beginPath(); g.moveTo(0, 0); g.arc(0, 0, r * 0.88, at, at + 0.42); g.closePath(); g.fillStyle = "rgba(255,255,255,.035)"; g.fill(); }
  g.rotate(spin); g.fillStyle = "#E6E8EB"; g.beginPath(); g.roundRect(-r * 0.018, -r * 0.86, r * 0.036, r * 0.26, r * 0.018); g.fill();
  g.restore();
  disc(r * 0.36, col); ring(r * 0.36, r * 0.012, "rgba(0,0,0,.35)");
  g.fillStyle = "#0D0D0F"; g.textAlign = "center"; g.textBaseline = "alphabetic";
  if (clip.song.bpm) {
    g.font = `500 ${r * 0.2}px ${MONO}`; g.fillText(String(Math.round(clip.song.bpm)), x, y + r * 0.05);
    g.font = `600 ${r * 0.075}px ${SANS}`; g.fillText("BPM", x, y + r * 0.17);
  } else disc(r * 0.04, "#0D0D0F");
}

// El equipo elegido: el reproductor del deck que suena y, si se quiere, la mesa a su lado. Los decks 1 y 3 van a la
// izquierda de la mesa y el 2 y el 4 a la derecha: al pasar de un lado al otro, la cámara se mueve.
// box: {x, y, h, gap} de todo el grupo; k: 0..1, lo que va de cambio de tema
function equipment(g, G, box, clip, prev, t, k, kick) {
  const { x, y, h, gap } = box, pw = h * (G.player || 1), mw = h * G.mixer, far = x + pw + gap;
  if (G.whole) { G.update(clip.start + t - clip.from, deckOf(clip) - 1); G.drawWhole(g, x, y, h); return; }     // una controladora se ve entera
  const player = (c, px) => {
    G.update(c.start + t - c.from);
    if (G.player) G.drawPlayer(g, deckOf(c) - 1, px, y, h); else platter(g, px + h / 2, y + h / 2, h / 2, c, t, kick);
  };
  const spot = (c) => x + (mw && onRight(c) ? mw + gap : 0), desk = (c) => x + (onRight(c) ? 0 : pw + gap);
  const moves = prev && k < 1 && (!mw || onRight(prev) !== onRight(clip)), side = mw && !onRight(clip) ? -1 : 1;
  if (moves) player(prev, spot(prev) - side * (mw ? far : g.canvas.width) * k);
  player(clip, spot(clip) + (moves ? side * (mw ? far : g.canvas.width) * (1 - k) : 0));
  if (mw) G.drawMixer(g, moves ? desk(prev) + (desk(clip) - desk(prev)) * k : desk(clip), y, h);
}

// info: {brand, site, name (nombre de la sesión), gear (opcional)}
export function drawFrame(g, w, h, t, reel, info) {
  const u = Math.min(w, h) / 1080, tall = h > w * 1.2, wide = w > h * 1.2, pad = 72 * u;
  const i = Math.max(0, reel.clips.findIndex((c, k) => t < c.to || k === reel.clips.length - 1)), clip = reel.clips[i], B = reel.bands;
  const kick = B.low[clamp(Math.floor(t * COLS), 0, B.low.length - 1)] || 0;
  // Sitio de cada cosa en vertical, cuadrado y horizontal
  const P = tall ? { x: w / 2, y: 720 * u, r: 380 * u, wy: 1250 * u, wh: 105 * u, tx: pad, ty: 1475 * u, tw: w - 2 * pad, name: 250 * u, bar: h - 190 * u, foot: h - 112 * u, big: 58 }
    : wide ? { x: 460 * u, y: 430 * u, r: 310 * u, wy: 850 * u, wh: 80 * u, tx: 860 * u, ty: 370 * u, tw: w - 860 * u - pad, name: 150 * u, bar: h - 112 * u, foot: h - 48 * u, big: 64 }
      : { x: 268 * u, y: 330 * u, r: 200 * u, wy: 730 * u, wh: 90 * u, tx: 512 * u, ty: 275 * u, tw: w - 512 * u - pad, name: 96 * u, bar: h - 142 * u, foot: h - 66 * u, big: 46 };
  // Con equipo: el hueco de cada formato, y lo que ocupa de verdad en él
  const G = info.gear;
  let box = null, lines = tall ? 2 : 3, edge = P.tx - 24 * u;
  if (G) {
    const gap = G.whole ? 0 : 24 * u, wide1 = G.whole || (G.player || 1) + G.mixer, fitted = (W, H) => Math.min(H, (W - (G.mixer ? gap : 0)) / wide1);
    let h1;
    if (tall) { h1 = fitted(w - 80 * u, 780 * u); box = { x: (w - h1 * wide1 - (G.mixer ? gap : 0)) / 2, y: 705 * u - h1 / 2 }; P.name = Math.min(330 * u, box.y - 70 * u); }
    else if (!G.mixer) { h1 = wide ? 620 * u : 450 * u; box = { x: P.x - h1 * wide1 / 2, y: P.y - h1 / 2 }; }
    else if (wide) {
      h1 = fitted(1110 * u, 620 * u); box = { x: pad, y: 410 * u - h1 / 2 };
      P.tx = pad + h1 * wide1 + gap + 56 * u; P.tw = w - P.tx - pad; P.big = 54; edge = P.tx - 24 * u;
    } else {                                         // cuadrado: el tema pasa debajo, a todo lo ancho
      h1 = fitted(w - 2 * pad, 470 * u); box = { x: (w - h1 * wide1 - gap) / 2, y: 365 * u - h1 / 2 };
      Object.assign(P, { tx: pad, tw: w - 2 * pad, name: 84 * u, wy: 690 * u, wh: 55 * u, ty: 853 * u, big: 42 }); lines = 1; edge = w;
    }
    Object.assign(box, { h: h1, gap });
  }
  g.fillStyle = "#0D0D0F"; g.fillRect(0, 0, w, h);

  // Al cambiar de tema, el plato nuevo entra por la derecha y empuja al anterior
  const since = t - clip.from, k = i && since < 0.3 ? 1 - Math.pow(1 - since / 0.3, 3) : 1, travel = tall ? w : P.x + P.r;
  g.save();
  if (!tall) { g.beginPath(); g.rect(0, 0, edge, P.wy - P.wh); g.clip(); }
  if (G) equipment(g, G, box, clip, reel.clips[i - 1], t, k, kick);
  else {
    if (k < 1) platter(g, P.x - travel * k, P.y, P.r, reel.clips[i - 1], t, kick);
    platter(g, P.x + (k < 1 ? travel * (1 - k) : 0), P.y, P.r, clip, t, kick);
  }
  g.restore();

  // Onda de lo que suena, con el instante actual en el centro
  const cw = 6 * u, gap = 3 * u, perCol = 5 / w * (cw + gap), half = Math.ceil(w / 2 / (cw + gap));
  const first = Math.floor(t / perCol) - half, shift = (t / perCol) % 1;
  for (let c = 0; c <= 2 * half + 1; c++) {
    const at = (first + c) * perCol, x = w / 2 + (c - half - shift) * (cw + gap), a = Math.floor(at * COLS), b = Math.max(a + 1, Math.floor((at + perCol) * COLS));
    for (const [band, col, sc] of LAYERS) {
      let v = 0;
      for (let j = Math.max(0, a); j < b && j < B[band].length; j++) v = Math.max(v, B[band][j]);
      const y = Math.max(1.5 * u, v * P.wh * sc);
      g.globalAlpha = at < t ? 0.45 : 1; g.fillStyle = col; g.fillRect(x, P.wy - y, cw, y * 2);
    }
  }
  g.globalAlpha = 1; g.fillStyle = "#F2F2F4"; g.fillRect(w / 2 - 2 * u, P.wy - P.wh - 14 * u, 4 * u, 2 * P.wh + 28 * u);

  // Nombre de la sesión, tema y datos
  g.textAlign = tall ? "center" : "left"; g.textBaseline = "alphabetic";
  g.font = `500 ${32 * u}px ${SANS}`; g.fillStyle = "#A6A6AE";
  g.fillText(wrap(g, info.name, tall ? w - 2 * pad : P.tw, 1)[0], tall ? w / 2 : P.tx, P.name);
  g.textAlign = "left"; g.globalAlpha = i ? Math.min(1, since / 0.2) : 1;
  let y = P.ty;
  if (clip.song.artist) { g.font = `500 ${34 * u}px ${SANS}`; g.fillText(wrap(g, clip.song.artist, P.tw, 1)[0], P.tx, y - (P.big + 12) * u); }
  if (clip.song.title) {
    g.font = `600 ${P.big * u}px ${SANS}`; g.fillStyle = "#F2F2F4";
    for (const line of wrap(g, clip.song.title, P.tw, lines)) { g.fillText(line, P.tx, y); y += P.big * 1.16 * u; }
  }
  const facts = [clip.song.bpm && `${Math.round(clip.song.bpm)} BPM`, clip.song.camelot].filter(Boolean).join("  ·  ");
  g.font = `400 ${30 * u}px ${MONO}`; g.fillStyle = "#A6A6AE"; g.fillText(facts, P.tx, y);
  g.globalAlpha = 1;

  // Un tramo de barra por tema
  for (const c of reel.clips) {
    const X = (s) => pad + s / reel.seconds * (w - 2 * pad), x = X(c.from), len = X(c.to) - x - (c === reel.clips[reel.clips.length - 1] ? 0 : 8 * u), done = clamp((t - c.from) / (c.to - c.from), 0, 1);
    g.fillStyle = "#2A2A30"; g.beginPath(); g.roundRect(x, P.bar, len, 8 * u, 4 * u); g.fill();
    if (done > 0) { g.fillStyle = "#F2F2F4"; g.beginPath(); g.roundRect(x, P.bar, Math.max(8 * u, len * done), 8 * u, 4 * u); g.fill(); }
  }
  LOGO.forEach(([v, c], j) => { g.fillStyle = DECK[c]; g.beginPath(); g.roundRect(pad + j * 10 * u, P.foot - 32 * u * v + 4 * u, 5 * u, 32 * u * v, 2.5 * u); g.fill(); });
  g.font = `600 ${32 * u}px ${SANS}`; g.fillStyle = "#F2F2F4"; g.fillText(info.brand, pad + 54 * u, P.foot);
  g.textAlign = "right"; g.font = `500 ${28 * u}px ${SANS}`; g.fillStyle = "#A6A6AE"; g.fillText(info.site, w - pad, P.foot);
  g.textAlign = "left";
}
