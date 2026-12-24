/* Mixlight — cálculo del color de cada luz para las vistas previas de la web (landing y editores).
   Réplica reducida de lo que hacen el simulador (src/rkbx_lights/simulator.html) y el ESP32
   (lights_core): mismos efectos, mismos parámetros y valores por defecto. Sin dependencias.

   Uso:
     const m = MixlightFx.model([{leds: 14, segments: 3}, …]);      // tiras → luces y zonas
     const st = MixlightFx.state("chase", {color: "naranja", beats: 1}, now, {bpm: 124});
     const rgb = MixlightFx.color(st, m, m.pixels[i], now);          // [r, g, b] 0..255
   Un efecto temporal (flash, strobe, build…) se dibuja encima de `opts.base` (otro estado).
*/
(function (g) {
  "use strict";
  const NAMED = {
    rojo: [255, 0, 0], red: [255, 0, 0], verde: [0, 255, 0], green: [0, 255, 0], azul: [0, 80, 255], blue: [0, 80, 255],
    blanco: [255, 255, 255], white: [255, 255, 255], amarillo: [255, 200, 0], yellow: [255, 200, 0],
    naranja: [255, 120, 0], orange: [255, 120, 0], morado: [150, 0, 255], purple: [150, 0, 255],
    violeta: [150, 0, 255], rosa: [255, 60, 160], pink: [255, 60, 160], cian: [0, 230, 255], cyan: [0, 230, 255],
    magenta: [255, 0, 255], negro: [0, 0, 0], black: [0, 0, 0],
  };
  // Colores de ejemplo para $primary / $secondary / $accent (en la app salen de la tonalidad del tema)
  const PALETTE = { primary: "#ff6a00", secondary: "#ffb020", accent: "#ff2d55" };
  const BEAT = new Set(["pulse", "alternate", "chase", "wave", "twinkle", "melody", "kicks"]);
  const OVERLAY = new Set(["flash", "strobe", "rainbow", "build", "prebuild", "follow", "roll", "rise"]);
  // Dibujo de muestra de los efectos que siguen el tema (en la app sale del análisis de cada uno)
  const SAMPLE = { melody: "3579bdfdb975468acefeca86432123457acefedca87654321", kicks: "f000000f00f00000f00000f000f000f0",
    rise: "42218321422183214421a3216421a321642ba3216421a32b852bb42b852bb43b" };
  const digits = (t, fx) => [...String(t && t !== "track" ? t : SAMPLE[fx] || "")].map((c) => parseInt(c, 16)).filter((v) => v >= 0);

  function parse(c, dflt, pal) {
    if (Array.isArray(c) && c.length >= 3) return c.slice(0, 3).map(Number);
    if (typeof c === "string") {
      let k = c.trim().toLowerCase();
      if (k[0] === "$") k = String((pal || PALETTE)[k.slice(1)] || "").toLowerCase();
      if (NAMED[k]) return NAMED[k];
      const m = /^#?([0-9a-f]{6})$/i.exec(k);
      if (m) { const n = parseInt(m[1], 16); return [n >> 16 & 255, n >> 8 & 255, n & 255]; }
    }
    return dflt;
  }
  const mix = (a, b, k) => a.map((v, i) => v + (b[i] - v) * k);
  const scale = (a, k) => a.map((v) => v * k);
  function hsv(h, s, v) {
    const i = Math.floor(h * 6), f = h * 6 - i, p = v * (1 - s), q = v * (1 - f * s), t = v * (1 - (1 - f) * s);
    return [[v, t, p], [q, v, p], [p, v, t], [p, q, v], [t, p, v], [v, p, q]][((i % 6) + 6) % 6].map((x) => x * 255);
  }
  function hash(x) { x = Math.sin(x * 12.9898) * 43758.5453; return x - Math.floor(x); }

  // Tiras → luces (cada una con su zona, su posición a lo largo de la tira y en la sala) y zonas.
  function model(strips) {
    const pixels = [], zones = [];
    let k = 0;
    strips.forEach((st, s) => {
      const leds = Math.max(1, st.leds | 0), segs = Math.max(1, Math.min(st.segments | 0 || 1, leds));
      for (let seg = 0; seg < segs; seg++) {
        const a = Math.floor(seg * leds / segs), b = Math.floor((seg + 1) * leds / segs);
        zones.push({ strip: s, a, n: b - a, cx: (a + b) / 2 / leds });
        const z = zones.length;
        for (let i = 0; i < b - a; i++) pixels.push({ z, s, i, n: b - a, x: (a + i + 0.5) / leds, k: k++ });
      }
    });
    const order = zones.map((zn, i) => i + 1).sort((p, q) => (zones[p - 1].cx - zones[q - 1].cx) || (p - q));
    order.forEach((z, r) => { zones[z - 1].rank = r; });
    return { pixels, zones, total: k };
  }

  function num(v, d) { const n = Number(v); return isFinite(n) && v !== "" && v !== null && v !== undefined ? n : d; }

  // Estado de un efecto: parámetros ya resueltos («live» = opts.bpm, «until_next» = opts.untilMs).
  function state(fx, params, start, opts) {
    const o = opts || {}, p = params || {}, pal = o.palette;
    const bpm = p.bpm === "live" || p.bpm === undefined ? (o.bpm || 124) : num(p.bpm, 124);
    const dur = p.dur_ms === "until_next" ? (o.untilMs || 4000) : num(p.dur_ms, 0);
    const floor = p.floor === undefined || p.floor === null || isNaN(Number(p.floor)) ? -1
                  : Math.max(0, Math.min(1, Number(p.floor)));
    return {
      fx: String(fx || "off"), start, bpm, dur, floor, base: o.base || null,
      color: (d) => parse(p.color, d, pal), color2: (d) => parse(p.color2, d, pal),
      beats: num(p.beats, 0), hz: num(p.hz, 12), period: num(p.period_ms, 4000), density: num(p.density, 0.15),
      speed: num(p.speed, 0.5), endBeats: num(p.end_beats, 0.5),
      accelBeats: p.accel_beats === undefined ? 2 : num(p.accel_beats, 2),
      levels: digits(p.levels, fx), from: num(p.start_pct, 0) / 100, to: num(p.end_pct, 100) / 100,
      strobeBeats: p.strobe_beats === undefined ? 0.5 : num(p.strobe_beats, 0.5),
    };
  }

  function baseColor(st, m, px, now) {
    if (!st) return [0, 0, 0];
    const t = now - st.start, beatMs = 60000 / (st.bpm || 124);
    const zone = m.zones[px.z - 1];
    switch (st.fx) {
      case "color": return st.color([0, 80, 255]);
      case "pulse": {
        const ph = (t % beatMs) / beatMs, lo = st.floor >= 0 ? st.floor : 0.25;
        return scale(st.color([150, 0, 255]), lo + (1 - lo) * Math.pow(1 - ph, 3));
      }
      case "breathe": {
        const ph = (t % st.period) / st.period;
        return scale(st.color([0, 80, 255]), 0.15 + 0.85 * (0.5 - 0.5 * Math.cos(ph * 2 * Math.PI)));
      }
      case "alternate": {
        const beat = Math.floor(t / beatMs), ph = (t % beatMs) / beatMs, lo = st.floor >= 0 ? st.floor : 0.35;
        return (px.z + beat) % 2 === 0 ? scale(st.color([150, 0, 255]), lo + (1 - lo) * Math.pow(1 - ph, 2))
                                       : scale(st.color2([0, 0, 0]), st.floor >= 0 ? st.floor : 0);
      }
      case "wave": {
        const cycle = beatMs * (st.beats || 4), ph = (t % cycle) / cycle;
        const v = 0.5 + 0.5 * Math.sin(2 * Math.PI * (px.x * 1.5 - ph));
        return mix(scale(st.color2([0, 0, 0]), st.floor >= 0 ? st.floor : 0.25), st.color([0, 80, 255]), v * v);
      }
      case "twinkle": {
        const half = beatMs / 2, slot = Math.floor(t / half), ph = (t % half) / half;
        const bg = scale(st.color2([0, 0, 0]), 0.12 + 0.08 * Math.sin(t / 900 + px.k));
        return hash(px.k * 7.13 + slot * 1.37) < st.density ? mix(bg, st.color([0, 80, 255]), 1 - ph) : bg;
      }
      case "chase": {
        const stepMs = beatMs * (st.beats || 1), step = Math.floor(t / stepMs), ph = (t % stepMs) / stepMs;
        const lo = st.floor >= 0 ? st.floor : 0.4, off = st.floor >= 0 ? st.floor : 0;
        return step % m.zones.length === zone.rank ? scale(st.color([255, 120, 0]), lo + (1 - lo) * (1 - ph))
                                                    : scale(st.color([255, 120, 0]), off);
      }
      case "melody": {       // el brillo sigue la melodía
        const beat = t / beatMs, q = Math.max(0, beat * 4 - 0.5), i = Math.floor(q), lv = st.levels, n = lv.length;
        const v = (lv[i % n] * (1 - q + i) + lv[(i + 1) % n] * (q - i)) / 15, lo = st.floor >= 0 ? st.floor : 0.08;
        const c = st.color([0, 80, 255]);
        return scale(mix(st.color2(c), c, 0.5 + 0.5 * Math.sin(2 * Math.PI * (px.x - beat / 16))), lo + (1 - lo) * v * v);
      }
      case "kicks": {        // la luz salta en los golpes de verdad
        const q = Math.max(0, t / beatMs * 4), i = Math.floor(q), lv = st.levels, lo = st.floor >= 0 ? st.floor : 0.05;
        const c = st.color([150, 0, 255]);
        for (let k = 0; k < 4 && k <= i; k++) {
          const v = lv[(i - k) % lv.length];
          if (v) return scale((i - k) % 4 ? st.color2(c) : c, lo + (1 - lo) * v / 15 * Math.max(0, 1 - (q - i + k) / 3.2) ** 2);
        }
        return scale(c, lo);
      }
      default: return [0, 0, 0];      // off y desconocidos
    }
  }

  // Subida: la luz entra por las dos puntas de cada tira y lo que suena la empuja (como riseLight en fx.js)
  function rise(st, px, x, beats) {
    const q = Math.max(0, x * 4), i = Math.floor(q), lv = st.levels, a = lv[i % lv.length], b = lv[(i + 1) % lv.length];
    const v = (a - (b < a ? (a - b) * (q - i) : 0)) / 15, cur = Math.floor(x), d = 1 - Math.abs(2 * px.x - 1);
    const step = (k) => st.from + (st.to - st.from) * Math.min(1, k / beats), low = st.floor >= 0 ? st.floor : 0.2;
    const done = step(cur + Math.min(1, (x - cur) * 4)), reach = done + 0.45 * v * (1 - done);
    const k = Math.max(0, Math.min(1, (reach * 1.1 - d) / 0.1)), c = st.color([0, 80, 255]);
    const lo = low + 0.35 * done * (1 - low);
    const fresh = d > step(cur) ? 0.6 * (1 - x + cur) ** 2 : 0;
    return scale(mix(mix(c, st.color2(c), Math.min(1, x / beats)), [255, 255, 255], fresh),
                 k * (lo + (1 - lo) * v) * (0.45 + 0.55 * done));
  }

  function color(st, m, px, now) {
    if (!OVERLAY.has(st.fx)) return baseColor(st, m, px, now);
    const base = baseColor(st.base, m, px, now);
    const dur = st.dur || ({ flash: 200, strobe: 1000, rainbow: 4000, build: 8000, rise: 8000, prebuild: 16000, roll: 8 * 60000 / (st.bpm || 124) })[st.fx]
      || 4 * 60000 / (st.bpm || 124);
    const p = (now - st.start) / dur;
    if (p < 0 || p >= 1) return base;
    switch (st.fx) {
      case "flash": return mix(base, st.color([255, 255, 255]), Math.pow(1 - p, 1.6));
      case "strobe": {
        const on = Math.floor((now - st.start) / (1000 / st.hz / 2)) % 2 === 0;
        return on ? st.color([255, 255, 255]) : scale(base, 0.15);
      }
      case "rainbow": {
        const t = (now - st.start) / 1000 * st.speed;
        return mix(base, hsv(px.k / Math.max(1, m.total) + t, 1, 1), Math.min(1, (1 - p) * 6));
      }
      case "follow": {       // vueltas constantes por cada tira, acelera al final sin parpadear y strobe
        const bm = 60000 / (st.bpm || 124), e = now - st.start, run = dur - Math.min(dur, st.strobeBeats * bm);
        if (e >= run) return Math.floor((e - run) / (bm / 8)) % 2 === 0 ? st.color([255, 255, 255]) : [0, 0, 0];
        const t0 = (st.beats || 2) * bm, t1 = st.endBeats * bm;
        const minLap = 350, acc = Math.min(run, st.accelBeats * bm), flat = run - acc, T1 = Math.max(minLap, t1);
        const laps = e < flat || acc < 1 ? e / t0
          : flat / t0 + (Math.abs(T1 - t0) < 1 ? (e - flat) / t0 : acc / (T1 - t0) * Math.log((t0 + (T1 - t0) * (e - flat) / acc) / t0));
        const d = (((laps % 1) - px.x) % 1 + 1) % 1;
        return d < 0.3 ? scale(st.color([255, 255, 255]), Math.pow(1 - d / 0.3, 2)) : [0, 0, 0];
      }
      case "roll": {         // redoble: los golpes de cada beat, cada vez más luces
        const x = (now - st.start) / (60000 / (st.bpm || 124)), b = Math.floor(x), lv = st.levels;
        const r = lv.length ? lv[Math.min(b, lv.length - 1)] : p < 0.4 ? 1 : p < 0.7 ? 2 : p < 0.9 ? 4 : 8;
        if (!r) return [0, 0, 0];
        const s = (x - b) * r, k = Math.floor(s);
        return hash(Math.floor(px.k / 2) * 3.7 + (b * 16 + k) * 1.91) < 0.5 + 0.5 * p
          ? scale(st.color([255, 255, 255]), Math.pow(1 - s + k, 1.5) * (0.55 + 0.45 * p)) : [0, 0, 0];
      }
      case "rise": { const bm = 60000 / (st.bpm || 124); return rise(st, px, (now - st.start) / bm, Math.max(1, dur / bm)); }
      case "prebuild": {
        const th = hash(px.k * 5.31 + 97) * 0.95;       // luz a luz, al azar
        if (p < th) return base;
        return mix(base, st.color([0, 80, 255]), (0.35 + 0.65 * p) * Math.min(1, (p - th) / 0.04));
      }
      case "build": {        // al ritmo: trozos nuevos en cada beat y todo lo encendido late
        const bm = 60000 / (st.bpm || 124), nb = Math.max(1, dur / bm), b = (now - st.start) / bm;
        const cur = Math.floor(b), ph = b - cur, th = Math.floor(hash(Math.floor(px.k / 2) * 3.7 + 11) * 0.9 * nb);
        if (cur < th) return base;
        const c = scale(st.color([255, 255, 255]), Math.min(1, (0.45 + 0.55 * p) * (0.5 + 0.5 * (1 - ph) ** 2)));
        return cur === th ? mix(c, [255, 255, 255], 0.7 * (1 - ph) ** 2) : c;
      }
    }
    return base;
  }

  g.MixlightFx = { NAMED, PALETTE, BEAT, OVERLAY, parse, model, state, color, mix, scale };
})(window);
