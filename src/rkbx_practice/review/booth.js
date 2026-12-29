"use strict";
// Los reproductores y la mesa de la página de revisión, con el aspecto que elija el usuario.
// Solo dibuja: los valores de cada instante los calcula review.html y llegan en update(estado).
//
// Los equipos reales son dibujos propios con la disposición de su panel (sin logotipos). Se mueve solo lo que
// guarda la sesión: TRIM, EQ, COLOR, fader, Beat FX, tempo, posición y play. Lo demás es fijo.
// Un equipo nuevo = una entrada en PLAYERS, MIXERS o RIGS (controladoras) con su medida (w, h) y su función draw().
const Booth = (() => {
  const EN = document.documentElement.lang === "en", PC = EN ? "%" : " %";
  const T = EN ? {live: "Live", cued: "Fader down", stopped: "Stopped", empty: "No track", unknown: "Unidentified track", channel: "channel", both: "your MID knob moves both mids", filter: "your COLOR knob"}
    : {live: "Suena", cued: "Fader abajo", stopped: "Parado", empty: "Sin tema", unknown: "Tema sin identificar", channel: "canal", both: "tu MID mueve los dos medios", filter: "tu knob COLOR"};
  const DECK = (k) => k % 2 ? "#FF2BD6" : "#22E5FF";
  const EQ = {high: "#22E5FF", mid: "#3DFFA2", low: "#FF4D6D", gain: "#B9A8FF", color: "#C6FF3D", fxlevel: "#FF2BD6", filt1: "#C6FF3D", filt2: "#C6FF3D"};
  const EQ_DARK = {high: "#006F85", mid: "#007A45", low: "#C2183A", gain: "#5B45C9", color: "#4F7300", filt1: "#4F7300", filt2: "#4F7300"};   // sobre un panel claro
  const FROM_MIN = new Set(["fxlevel"]);
  const f1 = (v) => (+v).toFixed(1).replace(/\.0$/, "");
  const clamp = (v) => Math.max(0, Math.min(1, v));

  // ------------------------------------------------------------ piezas
  const rect = (x, y, w, h, fill, more = "") => `<rect x="${f1(x)}" y="${f1(y)}" width="${f1(w)}" height="${f1(h)}" fill="${fill}" ${more}/>`;
  const circ = (x, y, r, fill, more = "") => `<circle cx="${f1(x)}" cy="${f1(y)}" r="${f1(r)}" fill="${fill}" ${more}/>`;
  const text = (x, y, s, size, fill, more = "") => `<text x="${f1(x)}" y="${f1(y)}" font-size="${size}" fill="${fill}" text-anchor="middle" ${more}>${s}</text>`;
  const live = (id, x, y, size, fill, more = "") => text(x, y, "", size, fill, `data-t="${id}" ${more}`);
  const line = (x1, y1, x2, y2, col, w = 1) => `<path d="M${f1(x1)} ${f1(y1)}L${f1(x2)} ${f1(y2)}" stroke="${col}" stroke-width="${w}" fill="none"/>`;
  const lamp = (id, s) => `<g class="lamp" data-l="${id}">${s}</g>`;
  // Botón redondo con aro que se enciende
  const ringBtn = (id, x, y, r, col, face = "#1B1B1F") => circ(x, y, r, face, `stroke="#000" stroke-width=".8"`) + lamp(id, circ(x, y, r - .6, "none", `stroke="${col}" stroke-width="${f1(Math.max(1.4, r * .22))}"`));

  function polar(r, deg) { const a = (deg - 90) * Math.PI / 180; return [r * Math.cos(a), r * Math.sin(a)]; }
  function arc(r, d0, d1) {
    if (Math.abs(d1 - d0) < 3) return "";
    const [x0, y0] = polar(r, Math.min(d0, d1)), [x1, y1] = polar(r, Math.max(d0, d1));
    return `M${x0.toFixed(2)} ${y0.toFixed(2)}A${r} ${r} 0 ${Math.abs(d1 - d0) > 180 ? 1 : 0} 1 ${x1.toFixed(2)} ${y1.toFixed(2)}`;
  }
  // Knob de 270° (50 % arriba). Con «key» se mueve; sin ella es de adorno, girado a «at».
  function knob(x, y, r, o = {}) {
    const {k = "", key, name = "", cap = "#17171A", edge = "#3A3A41", ptr = "#F2F2F4", track = "rgba(255,255,255,.16)", dark = false, wide = 2.2, gap = 3, note = "", at = .5} = o;
    const w = Math.max(1.4, r * .13), R = r + gap;
    const body = circ(0, 0, r, cap, `stroke="${edge}" stroke-width="${f1(Math.max(.8, r * .07))}"`) + circ(0, 0, r * .72, "rgba(255,255,255,.05)");
    const hand = `<path d="M0 ${f1(-r * .3)}V${f1(-r * .9)}" stroke="${ptr}" stroke-width="${f1(w)}" stroke-linecap="round"/>`;
    if (!key) return `<g transform="translate(${f1(x)} ${f1(y)})">${body}<g transform="rotate(${f1(-135 + at * 270)})">${hand}</g></g>`;
    return `<g class="kn" data-k="${k}" data-key="${key}" data-r="${f1(R)}" data-name="${name}" data-note="${note}" transform="translate(${f1(x)} ${f1(y)})"><title></title>` +
      `<path d="${arc(R, -135, 135)}" fill="none" stroke="${track}" stroke-width="${wide}" stroke-linecap="round"/>` +
      `<path class="val" fill="none" stroke="${(dark ? EQ_DARK : EQ)[key]}" stroke-width="${wide}" stroke-linecap="round"/>${body}<g class="ptr">${hand}</g></g>`;
  }
  // Fader: «top» y «bottom» son la altura del mando arriba (1) y abajo (0)
  const fader = (k, key, x, top, bottom, cap, o = {}) => `<g class="fd" data-k="${k}" data-key="${key}" data-top="${top}" data-bottom="${bottom}">` +
    rect(x - (o.slot || 3) / 2, top - 4, o.slot || 3, bottom - top + 8, o.groove || "#000", 'rx="1.5"') +
    (o.fill ? `<rect class="fill" x="${f1(x - (o.slot || 3) / 2)}" y="${bottom}" width="${o.slot || 3}" height="0" fill="${o.fill}" rx="1.5"/>` : "") +
    `<g class="cap"><g transform="translate(${f1(x)} 0)">${cap}</g></g></g>`;
  const faderCap = (w, h, body = "#2B2B30", mark = "#F2F2F4") => rect(-w / 2, -h / 2, w, h, body, `rx="${f1(h * .18)}" stroke="#000" stroke-width=".7"`) +
    rect(-w / 2, -h * .11, w, h * .22, mark);
  // Vúmetro de «n» luces, de abajo arriba
  function meter(k, x, top, bottom, w, n, cols, off = "rgba(255,255,255,.09)") {
    const step = (bottom - top) / n;
    let s = "";
    for (let i = 0; i < n; i++) {
      const q = i / (n - 1), c = cols.find(([to]) => q <= to)[1];
      s += rect(x - w / 2, bottom - (i + 1) * step + step * .14, w, step * .72, off, `rx=".8" data-on="${c}" data-off="${off}"`);
    }
    return `<g class="mt" data-k="${k}">${s}</g>`;
  }
  const PIONEER_LED = [[.62, "#3FD67A"], [.88, "#FFB02E"], [1, "#FF4238"]], V10_LED = [[.58, "#FF9F2E"], [.86, "#F2F2F4"], [1, "#FF4238"]];
  const XONE_LED = [[.58, "#38D9A0"], [.88, "#3FA9FF"], [1, "#FF4238"]], X92_LED = [[.58, "#7BE03A"], [.88, "#3F8CFF"], [1, "#FF4238"]];
  const crossfader = (x, y, half, cap, slot = "#000") => rect(x - half, y - 1.5, half * 2, 3, slot, 'rx="1.5"') + `<g transform="translate(${x} ${y})">${cap}</g>`;
  const screw = (x, y) => circ(x, y, 1.6, "#000", 'opacity=".55"');
  // Canales de una mesa real: el N es el deck N. Los que no usa la sesión, apagados.
  const channels = (n, decks, one) => [...Array(n).keys()].map((k) => `<g class="ch${k < decks ? "" : " unused"}" data-ch="${k}">${one(k)}</g>`).join("");

  // ------------------------------------------------------------ mesas
  // MixReplay: cada canal, los knobs a la izquierda y el fader a todo lo alto a la derecha.
  const own = {
    name: "MixReplay", h: 400, w: (d) => d * 128 - 8,
    draw(d, has) {
      const rows = [has.gain && ["gain", "TRIM"], ["high", "HI"], ["mid", "MID"], ["low", "LOW"], has.color && ["color", "COLOR"]].filter(Boolean);
      const small = (key) => key === "gain" || key === "color", eq = (348 - rows.filter(([k]) => small(k)).length * 55) / 3, r = Math.min(26, eq * .29);
      const order = d >= 4 ? [2, 0, 1, 3] : [...Array(d).keys()];                 // como en la mesa de Rekordbox: 3 · 1 · 2 · 4
      return order.map((k, i) => {
        let y = 42, s = `<rect class="body" x=".75" y=".75" width="118.5" height="398.5" rx="12" fill="#1A1A1E" stroke="rgba(240,240,245,.12)" stroke-width="1.5"/>`;
        s += circ(20, 22, 11, DECK(k)) + text(20, 26.5, k + 1, 13, "#0D0D0F", 'font-weight="600"');
        s += `<text x="112" y="26" font-size="12" fill="#A6A6AE" text-anchor="end" data-t="state${k}"></text>`;
        for (const [key, name] of rows) {
          const sm = small(key), rr = sm ? 12.5 : r, h = sm ? 55 : eq, cy = y + rr + (sm ? 7 : 6);
          s += knob(39, cy, rr, {k, key, name, wide: sm ? 3 : 4.5, gap: sm ? 4 : 5.5, cap: "#0F0F12", edge: "#3A3A42", track: "#33333A"});
          s += `<text x="${key === "color" ? 45 : 39}" y="${f1(cy + rr + (sm ? 15 : 17))}" font-size="13" text-anchor="middle" fill="#A6A6AE">${name} <tspan fill="#F2F2F4" font-weight="600" data-t="${key}${k}"></tspan></text>`;
          y += h;
        }
        s += [0, .25, .5, .75, 1].map((v) => line(72, 352 - v * 286, 104, 352 - v * 286, "rgba(240,240,245,.14)")).join("");
        s += fader(k, "fader", 88, 66, 352, faderCap(36, 22, "#E4E4E9", DECK(k)), {slot: 8, groove: "#0A0A0C", fill: DECK(k)});
        s += meter(k, 112, 54, 364, 5, 22, PIONEER_LED, "#2A2A30");
        s += text(88, 45, "", 13, "#F2F2F4", `font-weight="600" data-t="fader${k}"`);
        return `<g class="ch strip" data-ch="${k}" transform="translate(${i * 128} 0)">${s}</g>`;
      }).join("");
    },
  };

  // DJM-A9: 4 canales; a la izquierda micro y Sound Color FX, a la derecha máster y Beat FX.
  const a9 = {
    name: "DJM-A9", h: 400, w: () => 420,
    draw(d) {
      const P = "#8E8E96", rule = "rgba(255,255,255,.28)", X = 60, W = 61;
      let s = rect(.5, .5, 419, 399, "#111113", 'rx="7" stroke="#34343A"') + [[8, 8], [412, 8], [8, 392], [412, 392]].map(([x, y]) => screw(x, y)).join("");
      s += text(28, 20, "MIC", 7, P) + [32, 50, 68, 86].map((y, i) => knob(16, y, 6.5, {at: [.4, .3, .5, .5][i]})).join("");
      s += text(30, 122, "COLOR FX", 7, P);
      [["space", "SPACE"], ["dub echo", "DUB"], ["crush", "CRUSH"], ["sweep", "SWEEP"], ["noise", "NOISE"], ["filter", "FILT"]].forEach(([id, n], i) => {
        const x = 7 + (i % 2) * 24, y = 130 + Math.floor(i / 2) * 21;
        s += rect(x, y, 21, 14, "#E6E6EA", 'rx="2" opacity=".3"') + lamp(`cfx:${id}`, rect(x, y, 21, 14, "#F5F5F7", 'rx="2"')) + text(x + 10.5, y + 9.3, n, 5.6, "#111");
      });
      s += knob(29, 212, 9, {}) + text(29, 233, "PARAMETER", 5.4, P) + text(29, 262, "PHONES", 6.5, P) + knob(29, 280, 8, {}) + knob(29, 306, 8, {at: .35}) + circ(29, 348, 5, "#000", 'stroke="#B8923A" stroke-width="2"');
      s += channels(4, d, (k) => {
        const x = X + k * W, c = x + W / 2 + 4;
        let q = line(x, 14, x, 326, rule) + knob(c, 20, 5.5, {at: .6}) + text(x + 13, 40, k + 1, 13, "#F2F2F4", 'font-weight="600"');
        q += knob(c, 43, 8.5, {k, key: "gain", name: "TRIM", wide: 1.8, gap: 2.6});
        [["high", "HI"], ["mid", "MID"], ["low", "LOW"]].forEach(([key, n], i) => { q += knob(c, 79 + i * 37, 12.5, {k, key, name: n, cap: "#1D1D21", edge: "#8A8A92"}) + text(c - 18, 65.5 + i * 37, n, 6, P); });
        q += meter(k, x + 7, 52, 168, 4.5, 15, PIONEER_LED);
        q += line(x, 174, x + W, 174, rule) + knob(c, 197, 13.5, {k, key: "color", name: "COLOR", cap: "#2A2A2E", edge: "#9A9AA2"}) + text(x + 11.5, 182, "COLOR", 5, P);
        q += line(x, 219, x + W, 219, rule) + rect(x + 9, 225, 25, 11, "#F08A1C", 'rx="2" opacity=".55"') + text(x + 21.5, 233, "CUE", 6.6, "#1A0D00") + rect(x + 38, 225, 16, 11, "#F08A1C", 'rx="2" opacity=".3"');
        q += rect(x + 18, 242, 9, 3.4, "#22324A", 'rx="1"') + lamp(`bfx${k}`, rect(x + 16, 241, 13, 5.4, "#4DB0FF", 'rx="1.5"')) + text(x + 43, 246, "BEAT FX", 5.4, P);
        q += [...Array(11).keys()].map((i) => line(x + 14, 262 + i * 8.6, x + W - 8, 262 + i * 8.6, "rgba(255,255,255,.2)", .8)).join("");
        q += fader(k, "fader", c, 262, 348, faderCap(33, 13), {}) + rect(c - 9, 360, 18, 6, "#000", 'rx="1.5" stroke="#55555C" stroke-width=".6"') + rect(c - 3, 360.8, 6, 4.4, "#C9C9CF", 'rx="1"');
        return q;
      });
      s += crossfader(182, 384, 38, rect(-5, -9, 10, 18, "#2B2B30", 'rx="1.5" stroke="#000"') + rect(-1.2, -9, 2.4, 18, "#F2F2F4")) + text(134, 387, "A", 8, P) + text(230, 387, "B", 8, P);
      const m = X + 4 * W;
      s += line(m, 14, m, 392, rule) + text(m + 21, 14, "MASTER", 6.5, P) + knob(m + 21, 30, 9, {at: .62}) + meter("m", m + 15, 48, 168, 4.5, 15, PIONEER_LED) + meter("m", m + 27, 48, 168, 4.5, 15, PIONEER_LED);
      s += text(m + 21, 188, "BOOTH", 6, P) + knob(m + 21, 204, 7.5, {}) + rect(m + 9, 225, 24, 11, "#F08A1C", 'rx="2" opacity=".3"') + text(m + 21, 262, "PHONES", 6, P) + knob(m + 21, 280, 7.5, {}) + knob(m + 21, 306, 7.5, {at: .35});
      const f = m + 42, cx = f + 37;
      s += line(f, 14, f, 392, rule) + text(cx, 24, "BEAT FX", 8, "#C9C9CF") + fxScreen(f + 6, 32, 62, 58, "#8B45E8");
      s += rect(f + 6, 95, 62, 11, "#1C1C22", 'rx="2" stroke="#3A3A42" stroke-width=".7"') + text(cx, 116, "X-PAD", 5.6, P) + circ(cx, 136, 7.5, "#1C5B30") + text(cx, 138.5, "TAP", 5.6, "#D8FFE4") + text(f + 14, 139, "◀", 8, P) + text(f + 60, 139, "▶", 8, P);
      s += [0, 1, 2].map((i) => rect(f + 7 + i * 21, 154, 18, 10, "#1D4FA8", 'rx="2" opacity=".6"') + text(f + 16 + i * 21, 161.2, ["LOW", "MID", "HI"][i], 5.6, "#DCE9FF")).join("");
      s += knob(cx, 194, 11, {at: .7}) + text(cx, 220, "CH SELECT", 5.6, P);
      s += [0, 1, 2, 3].map((k) => rect(f + 6 + k * 16, 225, 13.5, 11, "#1B2A44", 'rx="2"') + lamp(`bfx${k}`, rect(f + 6 + k * 16, 225, 13.5, 11, "#4DB0FF", 'rx="2"')) + text(f + 12.8 + k * 16, 233.2, k + 1, 7, "#F2F2F4")).join("");
      s += knob(cx, 262, 10, {at: .5}) + knob(cx, 303, 11.5, {key: "fxlevel", name: "LEVEL/DEPTH"}) + text(cx, 326, "LEVEL/DEPTH", 5.8, P);
      return s + text(cx, 342, "ON/OFF", 6, P) + circ(cx, 361, 13, "#22344F", 'stroke="#55555C"') + lamp("fxon", circ(cx, 361, 12, "#5CB8FF")) + text(cx, 389, "DJM-A9", 8, "#C9C9CF", 'font-weight="600"');
    },
  };
  // Pantalla del Beat FX: nombre, beats y canal
  const fxScreen = (x, y, w, h, col, ink = "#F2F2F4") => rect(x, y, w, h, "#05060A", 'rx="2.5" stroke="#3A3A42"') + rect(x + 2, y + h * .68, w - 4, h * .26, col, 'opacity=".35"') + lamp("fxon", rect(x + 2, y + h * .68, w - 4, h * .26, col)) +
    live("fxname", x + w / 2, y + h * .32, 10, "#F2F2F4", 'font-weight="600"') + live("fxbeats", x + w / 2, y + h * .56, 8.5, "#C9C9CF") + live("fxch", x + w / 2, y + h * .87, 7.5, ink, 'font-weight="600"');

  // DJM-V10: 6 canales con compresor y EQ de 4 bandas; filtro y envío por canal.
  const v10 = {
    name: "DJM-V10", h: 420, w: () => 500,
    draw(d) {
      const P = "#8E8E96", rule = "rgba(255,255,255,.3)", X = 58, W = 52;
      let s = rect(.5, .5, 499, 419, "#0E0E10", 'rx="7" stroke="#34343A"') + [[8, 8], [492, 8], [8, 412], [492, 412]].map(([x, y]) => screw(x, y)).join("");
      s += text(29, 20, "MIC", 7, P) + knob(17, 36, 7, {}) + knob(41, 36, 7, {}) + knob(17, 62, 7, {}) + knob(41, 62, 7, {});
      s += line(4, 110, X, 110, rule) + text(29, 122, "FILTER", 7, P) + ringBtn("lpf", 17, 138, 8.5, "#F2F2F4") + text(17, 140.4, "LPF", 5.8, "#D8D8DE") + ringBtn("hpf", 41, 138, 8.5, "#F2F2F4") + text(41, 140.4, "HPF", 5.8, "#D8D8DE") + knob(29, 168, 9.5, {at: .4}) + text(29, 188, "RESONANCE", 5.2, P);
      s += line(4, 196, X, 196, rule) + text(29, 208, "SEND", 7, P) + [[15, 222], [31, 222], [47, 222], [15, 240], [31, 240], [47, 240]].map(([x, y]) => circ(x, y, 6, "#1B1B1F", 'stroke="#55555C" stroke-width=".8"')).join("");
      s += knob(17, 268, 8, {}) + knob(41, 268, 8, {}) + knob(17, 294, 8, {}) + knob(41, 294, 8, {}) + line(4, 312, X, 312, rule) + text(29, 324, "PHONES", 6.5, P) + knob(17, 344, 8, {}) + knob(41, 344, 8, {at: .35}) + circ(22, 386, 5, "#000", 'stroke="#B8923A" stroke-width="2"');
      s += channels(6, d, (k) => {
        const x = X + k * W, c = x + 29;
        let q = line(x, 12, x, 362, rule) + knob(c, 17, 4.5, {at: .6}) + knob(x + 16, 40, 8, {k, key: "gain", name: "TRIM", wide: 1.7, gap: 2.4}) + knob(x + 39, 45, 6, {ptr: "#FFD23F", at: 0}) + text(x + 39, 34, "COMP", 5.2, P);
        q += text(x + 9, 66, k + 1, 11, "#F2F2F4", 'font-weight="600"');
        [["high", "HI"], ["mid", "HI MID"], ["mid", "LOW MID"], ["low", "LOW"]].forEach(([key, n], i) => {
          const y = 73 + i * 32;
          q += knob(c, y, 10.5, {k, key, name: n, note: key === "mid" ? T.both : "", cap: "#1D1D21", edge: "#6A6A72", wide: 2, gap: 2.8}) + n.split(" ").map((p, j) => text(x + 46, y - 8.5 + j * 5.6, p, 5, P)).join("");
        });
        q += meter(k, x + 7, 74, 184, 4, 15, V10_LED);
        q += line(x, 189, x + W, 189, rule) + knob(c, 206, 9.5, {k, key: "color", name: "FILTER", note: T.filter, wide: 2, gap: 2.8, cap: "#111113", edge: "#D8D8DE"}) + text(x + 9, 197, "FILT", 5.2, P);
        q += line(x, 222, x + W, 222, rule) + circ(c, 232, 5.4, "#1B1B1F", 'stroke="#7A2433" stroke-width="1"') + lamp(`bfx${k}`, circ(c, 232, 6, "#FF3B5C")) + text(x + 10, 231, "BEAT", 4.8, P) + text(x + 10, 236.4, "FX", 4.8, P);
        q += line(x, 242, x + W, 242, rule) + knob(c, 256, 8, {at: .2}) + text(x + 10, 251, "SEND", 5, P) + line(x, 270, x + W, 270, rule);
        q += circ(x + 18, 279, 5.6, "#1B1B1F", 'stroke="#C99A1E" stroke-width="1.6"') + text(x + 18, 281, "CUE", 4.4, "#E8C766") + circ(x + 38, 279, 3.4, "#C99A1E", 'opacity=".6"');
        q += [...Array(11).keys()].map((i) => line(x + 11, 296 + i * 7, x + W - 5, 296 + i * 7, "rgba(255,255,255,.2)", .8)).join("");
        return q + fader(k, "fader", c, 296, 366, faderCap(31, 11), {}) + rect(c - 9, 379, 18, 6, "#000", 'rx="1.5" stroke="#55555C" stroke-width=".6"') + rect(c - 3, 379.8, 6, 4.4, "#C9C9CF", 'rx="1"');
      });
      s += crossfader(214, 404, 34, rect(-4.5, -9, 9, 18, "#2B2B30", 'rx="1.5" stroke="#000"') + rect(-1.2, -9, 2.4, 18, "#F2F2F4")) + text(170, 407, "A", 8, P) + text(258, 407, "B", 8, P);
      const m = X + 6 * W;
      s += line(m, 12, m, 414, rule) + text(m + 19, 14, "MASTER", 6.5, P) + knob(m + 19, 32, 8.5, {at: .62}) + meter("m", m + 13, 74, 184, 4, 15, V10_LED) + meter("m", m + 25, 74, 184, 4, 15, V10_LED) + knob(m + 19, 206, 8.5, {}) + circ(m + 19, 232, 5.4, "none", 'stroke="#7A2433" stroke-width="1.2"');
      s += text(m + 19, 268, "BOOTH", 6, P) + knob(m + 19, 284, 7, {}) + knob(m + 19, 308, 7, {}) + text(m + 19, 334, "PHONES", 5.6, P) + knob(m + 19, 350, 7, {}) + knob(m + 19, 376, 7, {at: .35});
      const f = m + 38, cx = f + 45;
      s += line(f, 12, f, 414, rule) + text(f + 26, 14, "ISOLATOR", 6.5, P) + [38, 84, 130].map((y, i) => knob(f + 26, y, 13, {}) + text(f + 26, y + 22, ["HI", "MID", "LOW"][i], 5.8, P)).join("") + text(f + 69, 14, "MULTI I/O", 5.6, P) + rect(f + 59, 24, 20, 20, "#1B1B1F", 'rx="2" stroke="#55555C" stroke-width=".7"') + knob(f + 69, 78, 7.5, {}) + knob(f + 69, 110, 7.5, {});
      s += text(cx, 172, "BEAT FX", 8, "#C9C9CF") + fxScreen(f + 9, 179, 72, 58, "#D8D8DE", "#0E0E10");
      s += [["◀", 20], ["TAP", 45], ["▶", 70]].map(([n, x]) => circ(f + x, 252, 6.5, "#1B1B1F", 'stroke="#55555C" stroke-width=".8"') + text(f + x, 254, n, 5.2, x === 45 ? "#FF6B6B" : P)).join("") + [["LOW", 20], ["MID", 45], ["HI", 70]].map(([n, x]) => circ(f + x, 272, 6.5, "#1B1B1F", 'stroke="#55555C" stroke-width=".8"') + text(f + x, 274, n, 4.8, "#FF6B6B")).join("");
      s += knob(cx, 300, 11, {at: .4}) + knob(cx, 340, 11, {key: "fxlevel", name: "LEVEL/DEPTH"}) + text(cx, 361, "LEVEL/DEPTH", 5.6, P) + ringBtn("fxon", cx, 382, 12, "#FF3B5C", "#26262B") + circ(cx, 382, 11, "none", 'stroke="#7A2433" stroke-width="1"');
      return s + text(cx, 409, "DJM-V10", 8, "#C9C9CF", 'font-weight="600"');
    },
  };

  // Un filtro VCF de las Xone. Las Xone no tienen COLOR por canal: el filtro 1 enseña el de los decks 1 y 3; el 2, el de 2 y 4.
  const vcf = (n, x, y, col, o) => `<g>` + [["HPF", "hp", 0], ["BPF", "", 24], ["LPF", "lp", 48]].map(([t, id, dy]) => circ(x, y + dy, 8.5, "#17171A", `stroke="${o.line}" stroke-width=".6"`) + (id ? lamp(`f${n}${id}`, circ(x, y + dy, 7.6, "none", 'stroke="#FFB400" stroke-width="2.6"')) : "") + text(x - 16.5, y + dy - 4, t, 5.4, o.ink)).join("") +
    knob(x, y + 80, 10.5, {key: `filt${n}`, name: `FILTER ${n}`, note: `${T.filter} (deck ${n} / ${n + 2})`, dark: o.light, track: o.track, wide: 2, gap: 2.8}) + text(x - 15, y + 66, "FREQ", 5.6, o.ink) +
    circ(x, y + 109, 9, "#17171A", `stroke="${o.line}" stroke-width=".6"`) + lamp(`f${n}on`, circ(x, y + 109, 8, "none", `stroke="${col}" stroke-width="3"`)) + text(x, y + 127, `FILTER ${n}`, 6.4, o.ink, 'font-weight="600"') + `</g>`;
  const dot = (x, y, r = 1.4, c = "#2A2A2E") => circ(x, y, r, c);

  // Xone:96: panel plateado; canales A y B, C y D con el filtro 1, 1-4, y el filtro 2 bajo el vúmetro.
  const x96 = {
    name: "Xone:96", h: 430, w: () => 430,
    draw(d) {
      const ink = "#1D1D20", rule = "rgba(0,0,0,.55)", tr = "rgba(0,0,0,.24)", K = {track: tr, dark: true, cap: "#19191C", edge: "#050506"}, X = 126, W = 53;
      let s = rect(.5, .5, 429, 429, "#B7BABD", 'rx="6" stroke="#E4E6E8"') + [[80, 6], [230, 6], [370, 6], [80, 424], [370, 424]].map(([x, y]) => screw(x, y)).join("");
      s += [0, 1].map((i) => {
        const x = 21 + i * 39;
        return `<g class="unused">` + text(x - 13, 17, "AB"[i], 8, ink, 'font-weight="600"') + [24, 48, 72, 97, 125, 153, 181, 209].map((y, j) => knob(x, y, j === 2 ? 5.5 : j < 4 ? 7 : 8.5, {...K, at: j < 2 ? 0 : .5})).join("") + circ(x, 250, 8, "#19191C") + rect(x - 1.5, 274, 3, 90, "#1D1D20", 'rx="1.5"') + `<g transform="translate(${x} 316)">${faderCap(15, 24, "#19191C", "#E8E8EC")}</g></g>`;
      }).join("") + line(41, 12, 41, 225, rule);
      s += text(40, 393, "xone:96", 14, ink, 'font-weight="600" font-style="italic"') + [18, 40, 62].map((x) => knob(x, 412, 6, K)).join("");
      s += line(82, 12, 82, 424, rule) + ["C", "D"].map((n, i) => text(92, 20 + i * 78, n, 8, ink, 'font-weight="600"') + circ(106, 26 + i * 78, 7, "#19191C", 'stroke="#2FA865" stroke-width="2"') + knob(106, 48 + i * 78, 7, {...K, at: .3}) + circ(106, 71 + i * 78, 7.5, "#19191C")).join("");
      s += line(86, 172, 124, 172, rule) + text(106, 181, "CRUNCH", 5.8, ink) + knob(106, 196, 7.5, {...K, at: 0}) + text(106, 212, "RES", 5.6, ink) + knob(106, 226, 9.5, {...K, at: .3}) + vcf(1, 106, 254, "#1E9BFF", {ink, line: "#555", light: true, track: tr});
      s += channels(4, d, (k) => {
        const x = X + k * W, c = x + 28;
        let q = (k ? line(x, 12, x, 262, rule) : "") + text(x + 9, 17, k + 1, 9, ink, 'font-weight="600"') + ringBtn(`bfx${k}`, x + 11, 30, 3.6, "#FF2BD6", "#8D9093") + text(x + 11, 41, "SEND", 4.8, ink) + knob(c, 24, 7, {...K, at: 0}) + knob(c, 47, 7, {...K, at: 0}) + knob(c, 70, 5.5, {...K, ptr: "#FF4238"});
        q += knob(c, 94, 7.5, {...K, k, key: "gain", name: "GAIN", wide: 1.8, gap: 2.5}) + text(x + 10, 92, "GAIN", 5.2, ink);
        [["high", "HI"], ["mid", "HI MID"], ["mid", "LO MID"], ["low", "LO"]].forEach(([key, n], i) => {
          const y = 122 + i * 30;
          q += knob(c, y, 10.5, {...K, k, key, name: n, note: key === "mid" ? T.both : "", gap: 2.8}) + n.split(" ").map((p, j) => text(x + 9, y - 5 + j * 6, p, 5.4, ink)).join("");
        });
        q += dot(c, 232, 2.6) + lamp(`fsw${k}`, circ(c, 232, 2.2, "#C6FF3D")) + text(x + 12, 234, "FILTER", 4.8, ink) + dot(c, 243, 2.6) + text(x + 12, 245, "XFADE", 4.8, ink) + circ(c, 261, 7.5, "#19191C", 'stroke="#6B6E72" stroke-width=".8"') + text(x + 12, 259, "CUE", 5.4, ink);
        q += meter(k, x + 9, 284, 372, 4, 12, XONE_LED, "rgba(0,0,0,.28)") + [...Array(11).keys()].map((i) => line(x + 14, 286 + i * 8.6, x + 23, 286 + i * 8.6, "rgba(0,0,0,.45)", .8)).join("");
        return q + fader(k, "fader", x + 33, 286, 372, faderCap(28, 13, "#19191C", "#E8E8EC"), {});
      });
      s += crossfader(232, 405, 42, rect(-5, -12, 10, 24, "#19191C", 'rx="1.5"') + rect(-1.2, -12, 2.4, 24, "#E8E8EC")) + text(182, 408, "X", 8, ink) + text(282, 408, "Y", 8, ink);
      const g = X + 4 * W;
      s += line(g, 12, g, 262, rule) + text(g + 21, 24, "MIDI", 5.8, ink) + circ(g + 13, 38, 6, "#19191C", 'stroke="#2FA865" stroke-width="2"') + circ(g + 30, 38, 6, "#19191C", 'stroke="#2FA865" stroke-width="2"') + meter("m", g + 15, 58, 156, 5, 14, XONE_LED, "rgba(0,0,0,.28)") + meter("m", g + 28, 58, 156, 5, 14, XONE_LED, "rgba(0,0,0,.28)");
      s += line(g + 4, 172, g + 40, 172, rule) + text(g + 21, 181, "CRUNCH", 5.8, ink) + knob(g + 21, 196, 7.5, {...K, at: 0}) + text(g + 21, 212, "RES", 5.6, ink) + knob(g + 21, 226, 9.5, {...K, at: .3}) + vcf(2, g + 21, 254, "#1E9BFF", {ink, line: "#555", light: true, track: tr});
      const m = g + 44, c = m + 23;
      return s + line(m, 12, m, 424, rule) + text(c, 18, "MASTER", 6, ink) + [32, 58, 106, 130, 154, 178].map((y, i) => knob(c, y, i < 2 ? 8 : 6.5, {...K, at: i < 2 ? .65 : .5})).join("") + text(c, 90, "BOOTH", 6, ink) + circ(c, 206, 6.5, "#19191C", 'stroke="#D93A2B" stroke-width="2"') + text(c, 268, "PHONES", 6, ink) + knob(c, 300, 7, K) + knob(c, 330, 7, {...K, at: .35}) + circ(c, 366, 7, "#E8E8EC", 'stroke="#555"') + circ(c, 366, 3, "#000");
    },
  };

  // Xone:92: panel verde grisáceo con los laterales negros; MIC/RTN, filtro 1, 1-4, filtro 2 y monitor.
  const x92 = {
    name: "Xone:92", h: 430, w: () => 430,
    draw(d) {
      const ink = "#DDE2E1", rule = "rgba(255,255,255,.6)", K = {cap: "#0F1112", edge: "#000", track: "rgba(255,255,255,.3)"}, X = 122, W = 54;
      let s = rect(.5, .5, 429, 429, "#2E3B3C", 'rx="6" stroke="#4A5A5B"') + rect(6, 8, 68, 414, "#141617", 'rx="3"') + rect(384, 8, 40, 414, "#141617", 'rx="3"');
      s += [0, 1].map((i) => {
        const x = 24 + i * 32;
        return `<g class="unused">` + [26, 48, 72, 98, 124, 150, 176].map((y, j) => knob(x, y, j < 2 ? 6 : 7.5, {...K, at: j < 2 ? 0 : .5})).join("") + circ(x, 204, 3, "#C9302B") + rect(x - 1.5, 272, 3, 92, "#000", 'rx="1.5"') + `<g transform="translate(${x} 318)">${faderCap(15, 22, "#050505", "#E8E8EC")}</g></g>`;
      }).join("") + text(40, 256, "MIC / RTN", 6.4, ink) + text(40, 404, "xone:92", 14, ink, 'font-weight="600" font-style="italic"');
      const lfo = (x) => text(x, 88, "LFO", 6.4, ink) + knob(x, 106, 8.5, {...K, at: 0}) + circ(x, 128, 3.6, "#0F1112") + circ(x, 140, 3.6, "#0F1112") + circ(x, 160, 7.5, "#17171A", 'stroke="#A8322C" stroke-width="2.4"') + text(x + 14, 170, "TAP", 5.4, ink) + text(x - 14, 189, "RES", 5.6, ink) + knob(x, 200, 8.5, {...K, at: .3});
      s += text(98, 36, "92", 20, ink, 'font-weight="600" font-style="italic"') + lfo(98) + line(78, 222, 118, 222, rule) + vcf(1, 98, 252, "#6B7BFF", {ink, line: "#000", track: K.track});
      s += channels(4, d, (k) => {
        const x = X + k * W, c = x + 27;
        let q = (k ? line(x, 12, x, 268, rule) : "") + ringBtn(`bfx${k}`, x + 8, 26, 3.6, "#FF2BD6", "#182021") + text(x + 9, 17, "AUX", 5, ink) + knob(c, 24, 7, {...K, at: 0}) + knob(c, 47, 7, {...K, at: 0}) + circ(c - 9, 66, 2, "#7BE03A") + dot(c, 66, 3, "#0F1112");
        q += knob(c, 88, 8, {...K, k, key: "gain", name: "LEVEL", wide: 1.8, gap: 2.5}) + text(x + 9, 84, "LEVEL", 5, ink);
        [["high", "HI"], ["mid", "HM"], ["mid", "LM"], ["low", "LO"]].forEach(([key, n], i) => { q += knob(c, 117 + i * 31, 11, {...K, k, key, name: n, note: key === "mid" ? T.both : "", gap: 2.8}) + text(x + 8, 110 + i * 31, n, 6.4, ink); });
        q += dot(c, 230, 2.6, "#0F1112") + lamp(`fsw${k}`, circ(c, 230, 2.2, "#C6FF3D")) + text(x + 11, 232, "FILTER", 4.8, ink) + dot(c, 243, 2.6, "#0F1112") + text(x + 11, 245, "XFADE", 4.8, ink) + circ(c, 262, 8, "#1B1D1E", 'stroke="#000"') + text(x + 44, 266, "CUE", 5.4, ink) + text(x + 9, 279, k + 1, 9, ink, 'font-weight="600"');
        q += meter(k, x + 9, 286, 374, 4, 12, X92_LED, "rgba(0,0,0,.45)") + [...Array(11).keys()].map((i) => line(x + 14, 286 + i * 8.6, x + 23, 286 + i * 8.6, "rgba(255,255,255,.45)", .8)).join("");
        return q + fader(k, "fader", x + 34, 286, 372, faderCap(29, 13, "#050505", "#E8E8EC"), {});
      });
      s += crossfader(230, 405, 42, rect(-5, -12, 10, 24, "#050505", 'rx="1.5"') + rect(-1.2, -12, 2.4, 24, "#E8E8EC")) + text(180, 408, "X", 8, ink) + text(280, 408, "Y", 8, ink);
      s += knob(360, 26, 8, K) + circ(360, 54, 7, "#17171A") + lfo(360) + line(340, 222, 380, 222, rule) + vcf(2, 360, 252, "#6B7BFF", {ink, line: "#000", track: K.track});
      return s + meter("m", 398, 18, 92, 5, 9, X92_LED) + meter("m", 410, 18, 92, 5, 9, X92_LED) + text(404, 112, "MASTER", 5.8, ink) + [128, 154, 204].map((y) => knob(404, y, 7.5, K)).join("") + text(404, 186, "BOOTH", 5.8, ink) + circ(404, 236, 3, "#C9302B") + [256, 270, 284].map((y) => dot(404, y, 3.4, "#000")).join("") + text(404, 306, "PHONES", 5.8, ink) + knob(404, 322, 7.5, K) + knob(404, 348, 7.5, {...K, at: .35}) + circ(404, 386, 7, "#D8D8DE", 'stroke="#555"') + circ(404, 386, 3, "#000");
    },
  };

  // ------------------------------------------------------------ reproductores
  // Pantalla: título, onda (un canvas encima, en «wave»), lo que va de tema, tiempo, tempo y BPM
  function screen(x, y, w, h, accent) {
    const top = h * .17, wy = y + top + 2, wh = h * .5, by = y + h - 5;
    return {wave: [x + 2, wy, w - 4, wh], svg: rect(x - 4, y - 4, w + 8, h + 8, "#050506", 'rx="4" stroke="#2A2A30"') + rect(x, y, w, h, "#07090E") + rect(x, y, w, top, "#16203A") +
      `<svg x="${f1(x + 3)}" y="${f1(y)}" width="${f1(w - 6)}" height="${f1(top)}"><text x="0" y="${f1(top * .72)}" font-size="${f1(top * .6)}" fill="#F2F2F4" data-t="title"></text></svg>` +
      rect(x + 2, wy + wh + 3, w - 4, 3, "#23232A") + `<rect class="prog" x="${f1(x + 2)}" y="${f1(wy + wh + 3)}" width="0" height="3" fill="${accent}" data-w="${f1(w - 4)}"/>` +
      `<text x="${f1(x + 4)}" y="${f1(by)}" font-size="${f1(h * .135)}" fill="#F2F2F4" data-t="time"></text>` + live("pitch", x + w * .55, by, f1(h * .1), "#A6A6AE") +
      `<text x="${f1(x + w - 4)}" y="${f1(by)}" font-size="${f1(h * .15)}" fill="#F2F2F4" font-weight="600" text-anchor="end" data-t="bpm"></text>`};
  }
  const dimples = (x, y, r, n, size) => [...Array(n).keys()].map((i) => { const [dx, dy] = polar(r, i * 360 / n); return circ(x + dx, y + dy, size, "#0C0C0E", 'stroke="#2C2C32" stroke-width=".7"'); }).join("");
  const spin = (x, y, s) => `<g transform="translate(${x} ${y})"><g class="disc">${s}</g></g>`;
  const cuePlay = (x, yc, yp, r) => circ(x, yc, r, "#8F9094", 'stroke="#000"') + circ(x, yc, r + 1.5, "none", 'stroke="#7A4A14" stroke-width="2.4"') + lamp("cue", circ(x, yc, r + 1.5, "none", 'stroke="#FF9A2E" stroke-width="2.8"')) + text(x, yc + 2.6, "CUE", 7, "#1D1D20") +
    circ(x, yp, r, "#8F9094", 'stroke="#000"') + circ(x, yp, r + 1.5, "none", 'stroke="#1C5A30" stroke-width="2.4"') + lamp("play", circ(x, yp, r + 1.5, "none", 'stroke="#3DFF7A" stroke-width="2.8"')) + text(x, yp + 2.8, "▶❚❚", 7, "#1D1D20");
  const tempo = (x, top, bottom, w = 17) => [...Array(11).keys()].map((i) => line(x - w / 2 - 1, top + i * (bottom - top) / 10, x + w / 2 + 1, top + i * (bottom - top) / 10, "rgba(255,255,255,.2)", .8)).join("") + fader("", "tempo", x, top, bottom, faderCap(w, 14), {slot: 4});
  const pads = ["#FF4D4D", "#37B6FF", "#7BE03A", "#C08CFF", "#3DDC97", "#FF9F43", "#3F7CFF", "#D8E03A"];
  const loopBtns = (pts) => pts.map(([x, y, r]) => circ(x, y, r, "#6E4413", 'stroke="#000"') + lamp("loop", circ(x, y, r, "#FF9F2E"))).join("");

  const nxs2 = {
    name: "CDJ-2000NXS2", w: 300, h: 375,
    draw() {
      const sc = screen(76, 22, 138, 82, "#3F9CFF"), P = "#8E8E96";
      let s = rect(.5, 4, 299, 370, "#151518", 'rx="6" stroke="#38383E"') + rect(43, .5, 214, 373, "#1B1B1F", 'rx="4" stroke="#2C2C32"') + rect(43, 112, 214, 1.4, "#3A3A42");
      s += [85, 119, 153, 187].map((x) => rect(x, 7, 24, 6, "#22271A", 'rx="1.5" stroke="#8FAF4A" stroke-width=".7"')).join("") + [[34, "#3F7CFF"], [48, "#8FAF4A"], [62, "#8FAF4A"], [76, "#8FAF4A"]].map(([y, c]) => rect(51, y, 14, 6, "#17171A", `rx="1.5" stroke="${c}" stroke-width=".7"`)).join("");
      s += sc.svg + circ(237, 48, 17, "#101012", 'stroke="#2C2C32"') + circ(237, 48, 11, "#8F9094", 'stroke="#000"') + circ(237, 48, 7, "#B9BABF");
      s += text(21, 78, "HOT CUE", 5.8, P) + ["#FF4D4D", "#4FE0D0", "#E8D44A", "#37B6FF"].map((c, i) => rect(11, 84 + i * 23, 20, 11, "#202024", `rx="1.5" stroke="${c}" stroke-width="1.6"`)).join("");
      s += loopBtns([[56, 128, 8], [80, 128, 8], [108, 128, 6]]) + circ(56, 150, 5, "#000", 'stroke="#B9BABF" stroke-width="1.4"') + [[196, 128], [212, 128], [232, 128]].map(([x, y]) => circ(x, y, 4, "#101012", 'stroke="#55555C"')).join("") + knob(236, 152, 8, {});
      s += circ(150, 244, 103, "#26262B", 'stroke="#77777F" stroke-width="2.4"') + dimples(150, 244, 93, 28, 6.6) + circ(150, 244, 82, "#0A0A0C", 'stroke="#55555C" stroke-width="1.6"') + circ(150, 244, 38, "#000");
      s += spin(150, 244, circ(0, 0, 14, "none", 'stroke="#D8D8DE" stroke-width="11" stroke-dasharray="80 8" opacity=".85"') + rect(-1.8, -22, 3.6, 14, "#FF4D4D") + rect(-1.4, -79, 2.8, 14, "#F2F2F4", 'opacity=".8"')) + circ(150, 244, 7, "#101012") + text(150, 247.4, "", 9, "#F2F2F4", 'font-weight="600" data-t="deck"');
      s += [[13, 246], [30, 246], [13, 272], [30, 272]].map(([x, y]) => circ(x, y, 6, "#2A2A2F", 'stroke="#000"')).join("") + cuePlay(22, 308, 350, 14);
      s += circ(279, 50, 8, "#101012", 'stroke="#55555C"') + knob(280, 104, 7, {}) + knob(280, 130, 7, {}) + circ(271, 178, 6.5, "#C9C9CF") + text(271, 180, "SYNC", 4.4, "#111") + circ(288, 178, 6.5, "#D9912E") + tempo(279, 244, 344);
      return {svg: s + text(279, 366, "2000NXS2", 6, P), wave: sc.wave};
    },
  };
  const cdj3000 = {
    name: "CDJ-3000", w: 300, h: 425,
    draw() {
      const sc = screen(48, 24, 204, 128, "#3F9CFF"), P = "#8E8E96";
      let s = rect(.5, 56, 299, 368, "#141416", 'rx="6" stroke="#38383E"') + rect(38, .5, 224, 166, "#101012", 'rx="4" stroke="#38383E"') + [60, 93, 126, 159, 192, 225].map((x) => rect(x, 7, 24, 6, "#1B1B1F", 'rx="1.5" stroke="#46464E" stroke-width=".7"')).join("") + sc.svg;
      s += [72, 112].map((y) => rect(7, y, 20, 14, "#0A0A0C", 'rx="2" stroke="#55555C"')).join("") + rect(263, 72, 28, 70, "#101012", 'rx="8" stroke="#38383E"') + circ(277, 107, 12, "#8F9094", 'stroke="#000"') + circ(277, 107, 7.5, "#B9BABF");
      s += pads.map((c, i) => rect(50 + i * 25.5, 172, 21, 12, "#1F1F23", 'rx="1.5" stroke="#46464E" stroke-width=".7"') + rect(53 + i * 25.5, 180.5, 15, 1.8, c)).join("");
      s += loopBtns([[17, 201, 7.5], [38, 201, 7.5], [64, 201, 6.5]]) + [["4", 17], ["8", 38]].map(([n, x]) => circ(x, 224, 6, "#202024", 'stroke="#000"') + text(x, 226.6, n, 7, "#E8A24A")).join("") + rect(10, 239, 14, 11, "#202024", 'rx="1.5"') + text(17, 247, "◀", 6, P) + rect(31, 239, 14, 11, "#202024", 'rx="1.5"') + text(38, 247, "▶", 6, P);
      s += circ(150, 304, 97, "#232327", 'stroke="#6A6A72" stroke-width="2.4"') + dimples(150, 304, 87, 30, 5.8) + circ(150, 304, 76, "#08080A", 'stroke="#4A4A52" stroke-width="1.6"') + [66, 58, 50, 42].map((r) => circ(150, 304, r, "none", 'stroke="#17171B"')).join("") + circ(150, 304, 31, "#000", 'stroke="#2A2A30"');
      s += spin(150, 304, circ(0, 0, 25, "none", 'stroke="#E8E8EC" stroke-width="4"') + rect(-3, -29, 6, 9, "#111") + rect(-1.4, -74, 2.8, 14, "#F2F2F4", 'opacity=".8"')) + `<circle class="deckfill" cx="150" cy="304" r="20" fill="#333"/>` + live("bpm2", 150, 308, 11.5, "#0D0D0F", 'font-weight="600"');
      s += rect(8, 264, 30, 16, "#1B1B1F", 'rx="2"') + [[13, 304], [31, 304], [13, 326], [31, 326]].map(([x, y]) => circ(x, y, 5.6, "#2A2A2F", 'stroke="#000"')).join("") + cuePlay(24, 361, 401, 13);
      s += knob(277, 180, 8, {}) + knob(232, 226, 7, {}) + rect(264, 194, 28, 12, "#1B1B1F", 'rx="2" stroke="#46464E" stroke-width=".7"') + rect(264, 218, 13, 12, "#202024", 'rx="2"') + rect(279, 218, 13, 12, "#5A3A14", 'rx="2"') + circ(278, 270, 4, "#101012", 'stroke="#55555C"') + tempo(277, 306, 400);
      return {svg: s + text(277, 418, "CDJ-3000", 6.4, P), wave: sc.wave};
    },
  };
  const sc6000 = {
    name: "SC6000 PRIME", w: 300, h: 425,
    draw() {
      const sc = screen(50, 28, 200, 122, "#3DFF7A"), P = "#8E8E96";
      let s = rect(.5, .5, 299, 424, "#17181A", 'rx="5" stroke="#3E4044"') + rect(4, 4, 292, 158, "#101113", 'rx="4"') + sc.svg;
      s += circ(20, 36, 7, "#050506", 'stroke="#55555C"') + circ(20, 66, 7, "#050506", 'stroke="#55555C"') + [[92, "#3DFF7A"], [117, "#3DFF7A"]].map(([y, c]) => rect(11, y - 5, 19, 10, "#0A0A0C", `rx="1.5" stroke="${c}" stroke-width=".8" opacity=".8"`)).join("") + circ(20, 142, 7, "#0A0A0C", 'stroke="#4F6BFF" stroke-width="1.4"');
      s += circ(277, 94, 14, "#0A0A0C") + circ(277, 94, 12, "none", 'stroke="#D8D8DE" stroke-width="2.4"') + circ(277, 94, 8, "#2A2A2F");
      s += text(28, 176, "AUTO LOOP", 5.4, P) + circ(28, 194, 13, "#0A0A0C") + circ(28, 194, 11.5, "none", 'stroke="#D8D8DE" stroke-width="2.2"') + lamp("loop", circ(28, 194, 11.5, "none", 'stroke="#3DFF7A" stroke-width="3"')) + circ(28, 194, 7, "#2A2A2F");
      s += [13, 30].map((x) => rect(x, 214, 14, 9, "#0A0A0C", 'rx="1.5" stroke="#46464E" stroke-width=".7"') + lamp("loop", rect(x, 214, 14, 9, "#3DFF7A", 'rx="1.5"'))).join("") + rect(16, 252, 24, 11, "#0A0A0C", 'rx="1.5" stroke="#2F8A4E" stroke-width=".8"') + [[18, 304], [38, 304], [18, 332], [38, 332]].map(([x, y]) => circ(x, y, 7, "#0A0A0C", 'stroke="#46464E"')).join("");
      s += circ(150, 278, 99, "#0C0C0E", 'stroke="#2C2D31" stroke-width="3"') + circ(150, 278, 90, "#2A2B30", 'stroke="#3B4470" stroke-width="3"') + lamp("play", circ(150, 278, 90, "none", 'stroke="#B9C6FF" stroke-width="4"')) + circ(150, 278, 86, "#1E1F23") + [78, 70, 62, 54, 46].map((r) => circ(150, 278, r, "none", 'stroke="#2A2B30"')).join("");
      s += spin(150, 278, `<path d="M-14 -84A85 85 0 0 1 14 -84L6 -36A37 37 0 0 0 -6 -36Z" fill="#fff" opacity=".12"/>` + rect(-1.5, -85, 3, 16, "#F2F2F4", 'opacity=".85"')) + circ(150, 278, 33, "#000") + circ(150, 278, 27, "none", 'stroke="#D8D8DE" stroke-width="4" stroke-dasharray="1.6 1.6"') + `<circle class="deckfill" cx="150" cy="278" r="21" fill="#333"/>` + live("bpm2", 150, 282, 11.5, "#0D0D0F", 'font-weight="600"');
      s += rect(13, 356, 28, 23, "#0A0A0C", 'rx="2" stroke="#77777F"') + lamp("cue", rect(13, 356, 28, 23, "none", 'rx="2" stroke="#FF9A2E" stroke-width="2.4"')) + text(27, 370, "CUE", 7.5, "#F2F2F4") + rect(13, 389, 28, 23, "#0A0A0C", 'rx="2" stroke="#1C5A30" stroke-width="1.6"') + lamp("play", rect(13, 389, 28, 23, "none", 'rx="2" stroke="#3DFF7A" stroke-width="2.6"')) + text(27, 403, "▶❚❚", 7.5, "#3DFF7A");
      s += pads.map((c, i) => rect(56 + i * 24.5, 399, 21, 14, "#26272B", 'rx="1.5"') + rect(60 + i * 24.5, 401.5, 13, 2, c)).join("") + [56, 105, 130, 154, 178, 203, 227].map((x, i) => rect(x, 386, i ? 20 : 42, 7, i === 1 ? "#1D3A8A" : "#0A0A0C", 'rx="1" stroke="#46464E" stroke-width=".6"')).join("");
      s += knob(230, 184, 6.5, {}) + knob(272, 184, 7.5, {}) + rect(259, 202, 28, 12, "#0A0A0C", 'rx="2" stroke="#4F6BFF" stroke-width=".8"') + tempo(272, 280, 380, 19);
      return {svg: s + text(272, 412, "SC6000", 6.4, P), wave: sc.wave};
    },
  };
  // MixReplay: ficha con la onda grande y un plato con el BPM; el aro es lo que va de tema.
  const jog = (k) => `<svg class="jog" viewBox="-100 -100 200 200" aria-hidden="true">` + circ(0, 0, 88, "#141417", 'stroke="#2A2A30" stroke-width="1.5"') + [76, 66, 56].map((r) => circ(0, 0, r, "none", 'stroke="#222227"')).join("") +
    circ(0, 0, 94, "none", 'stroke="#26262C" stroke-width="6"') + `<circle class="ring" r="94" fill="none" stroke="${DECK(k)}" stroke-width="6" stroke-linecap="round" pathLength="100" stroke-dasharray="0 100" transform="rotate(-90)"/>` +
    `<g class="disc">${rect(-4, -84, 8, 27, DECK(k), 'rx="4"')}</g>` + circ(0, 0, 46, "#0D0D0F") + live("bpm", 0, 8, 28, "#F2F2F4", 'font-weight="600"') + text(0, 26, "BPM", 12, "#A6A6AE") + `</svg>`;

  // ------------------------------------------------------------ controladoras
  // Una controladora es todo a la vez: un lado con plato a la izquierda, la mesa y otro lado igual a la derecha, de 400 de
  // alto. Con 2 canales, cada lado (y su canal) enseña el deck que se usa ahí: el 1 o el 3 a la izquierda, el 2 o el 4 a la
  // derecha. Con 4, los canales van fijos (3 · 1 · 2 · 4) y solo cambia el plato.
  const GREY = "#8E8E96", note = (x, y, s, size = 5.4, fill = GREY, more = "") => text(x, y, s, size, fill, more);
  const key = (x, y, w, h, col, s = "", full = false) => rect(x - w / 2, y - h / 2, w, h, full ? col : "#0C0C0E", `rx="1.8" stroke="${col}" stroke-width=".9"`) + (s ? note(x, y + 1.9, s, 5.2, full ? "#1A0D00" : col) : "");
  const dotBtn = (x, y, r, col = "#55555C") => circ(x, y, r, "#0E0E10", `stroke="${col}" stroke-width="1.2"`);
  const padGrid = (x, y, w, h, cols, full) => [...Array(8).keys()].map((i) => {
    const pw = (w - 12) / 4, ph = (h - 4) / 2, c = cols[i % cols.length];
    return rect(x + (i % 4) * (pw + 4), y + (i >> 2) * (ph + 4), pw, ph, full ? c : "#131316", `rx="2.5" stroke="${full ? "#000" : c}" stroke-width="1.6"`);
  }).join("");
  const RGB = ["#FF4D4D", "#3FD0FF", "#8BE03A", "#6E6BFF", "#37D67A", "#FF9F43", "#3F7CFF", "#D8E03A"], RGB2 = ["#2F9BFF", "#4FCB2E", "#B98CF0", "#4FC8E0", "#4FC8E0", "#7B6BFF", "#35D0F0", "#2F7CFF"];
  const twin = (x, yc, yp, r, o = {}) => [[yc, "cue", "CUE", o.cue || "#FF9A2E", "#5A3A14"], [yp, "play", "▶❚❚", o.play || "#3DFF7A", "#1C5A30"]].map(([y, id, s, on, dim]) =>
    circ(x, y, r, o.face || "#17171A", 'stroke="#000"') + circ(x, y, r + 1, "none", `stroke="${o.ring || dim}" stroke-width="2"`) + lamp(id, circ(x, y, r + 1, "none", `stroke="${on}" stroke-width="2.8"`)) + note(x, y + 2.6, s, 7, o.ink || on)).join("");
  // Plato: aro con hoyuelos, disco y centro. core: "mark" (dibujo fijo y nº de deck), "screen" (pantalla) o "art" (carátula)
  function wheel(x, y, r, core, o = {}) {
    const {rim = "#1E1E22", edge = "#3A3A42", disc = "#0A0A0C", part = .8, n = 22, holes = true, line: hair = "#17171B"} = o, p = r * part;
    let s = circ(x, y, r, rim, `stroke="${edge}" stroke-width="2"`) + (holes ? dimples(x, y, (r + p) / 2, n, (r - p) * .36) : "") + circ(x, y, p, disc, `stroke="${o.lip || "#4A4A52"}" stroke-width="1.6"`);
    s += [.9, .8, .7, .6].map((q) => circ(x, y, p * q, "none", `stroke="${hair}"`)).join("") + (o.light ? circ(x, y, p + 2.5, "none", `stroke="${o.light}" stroke-width="2.4"`) : "");
    if (core === "screen") return s + spin(x, y, rect(-1.6, -p + 2, 3.2, p * .32, "#F2F2F4", 'opacity=".85"')) + circ(x, y, p * .46, "#05060A", 'stroke="#2A2A30" stroke-width="1.4"') + lamp("play", circ(x, y, p * .42, "none", 'stroke="#3F7CFF" stroke-width="1.6"')) + live("bpm", x, y + 1, f1(p * .19), "#F2F2F4", 'font-weight="600"') + live("time", x, y + p * .24, f1(p * .16), "#FF9F43") + live("deck", x, y - p * .22, f1(p * .14), "#A6A6AE");
    if (core === "art") return s + spin(x, y, rect(-1.6, -p + 2, 3.2, p * .3, "#F2F2F4", 'opacity=".85"')) + circ(x, y, p * .34, "#050506", 'stroke="#2A2A30"') + `<circle class="deckfill" cx="${x}" cy="${y}" r="${f1(p * .28)}" fill="#333"/>` + live("bpm2", x, y + 3.6, f1(p * .15), "#0D0D0F", 'font-weight="600"');
    return s + spin(x, y, rect(-1.6, -p + 2, 3.2, p * .3, o.mark || "#F2F2F4", 'opacity=".85"') + circ(0, 0, p * .34, "none", `stroke="${o.core || "#C9C9CF"}" stroke-width="${f1(p * .09)}" stroke-dasharray="2.4 1.6"`)) + circ(x, y, p * .2, "#050506") + live("deck", x, y + p * .07, f1(p * .2), "#F2F2F4", 'font-weight="600"');
  }
  // Tempo tumbado, en las de scratch
  const flat = (x, y, half) => `<g transform="translate(${x} ${y}) rotate(90)">${tempo(0, -half, half, 18)}</g>`;
  const wing = (w, face, inner, tops = ["", ""]) => ({w, h: 400, draw: (i) => rect(.5, .5, w - 1, 399, face, 'rx="5" stroke="#34343A"') + tops[i] + inner});
  // Pantalla grande de los equipos todo en uno: una línea por lado
  const mainScreen = (x, y, w, h) => rect(x, y, w, h, "#05060A", 'rx="3" stroke="#46464E"') + [0, 1].map((i) => {
    const hh = (h - 6) / 2, t = y + 3 + i * hh, c = i ? "#FF2BD6" : "#22E5FF";
    return rect(x + 3, t + 1, w - 6, hh - 3, "#0D111A", 'rx="2"') + rect(x + 3, t + 1, 2.4, hh - 3, c) + `<svg x="${f1(x + 9)}" y="${f1(t + 2)}" width="${f1(w - 16)}" height="${f1(hh * .4)}"><text x="0" y="${f1(hh * .3)}" font-size="${f1(hh * .24)}" fill="#F2F2F4" data-t="title@${i}"></text></svg>` +
      `<text x="${f1(x + 9)}" y="${f1(t + hh * .7)}" font-size="${f1(hh * .23)}" fill="#A6A6AE" data-t="time@${i}"></text><text x="${f1(x + w - 7)}" y="${f1(t + hh * .7)}" font-size="${f1(hh * .27)}" fill="#F2F2F4" font-weight="600" text-anchor="end" data-t="bpm@${i}"></text>` +
      rect(x + 9, t + hh * .8, w - 16, 2.6, "#23232A") + `<rect class="prog" x="${f1(x + 9)}" y="${f1(t + hh * .8)}" width="0" height="2.6" fill="${c}" data-w="${f1(w - 16)}" data-side="${i}"/>`;
  }).join("");
  const colorFx = (x, y) => [["dub", "DUB"], ["pitch", "PITCH"], ["noise", "NOISE"], ["filter", "FILT"]].map(([id, n], i) => { const X = x + (i % 2) * 17 - 16, Y = y + (i >> 1) * 12; return rect(X, Y, 15, 9, "#E6E6EA", 'rx="1.6" opacity=".3"') + lamp(`cfx:${id}`, rect(X, Y, 15, 9, "#F5F5F7", 'rx="1.6"')) + note(X + 7.5, Y + 6.2, n, 4.2, "#111"); }).join("");
  const onOff = (x, y, r, col, dim) => note(x, y - r - 5, "ON/OFF") + circ(x, y, r + 1.5, "none", 'stroke="#55555C"') + circ(x, y, r, dim) + lamp("fxon", circ(x, y, r, col));
  const depth = (x, y, r) => note(x, y - r - 6, "LEVEL/DEPTH", 4.8) + knob(x, y, r, {key: "fxlevel", name: "LEVEL/DEPTH", wide: 2, gap: 2.6});
  // En qué canal está el Beat FX
  const fxChan = (x, y, n, w = 11) => [...Array(n).keys()].map((k) => { const X = x + (k - (n - 1) / 2) * (w + 1.5) - w / 2; return rect(X, y - 4.5, w, 9, "#1B2A44", 'rx="1.6"') + lamp(`bfx${k}`, rect(X, y - 4.5, w, 9, "#4DB0FF", 'rx="1.6"')) + note(X + w / 2, y + 2.2, k + 1, 6.2, "#F2F2F4"); }).join("");
  // Los canales de una controladora. xs: centro de cada uno; y: altura de cada cosa; meter: [desplazamiento, arriba, abajo] o null
  function strips(d, has, o) {
    const n = o.xs.length, order = n === 4 ? [2, 0, 1, 3] : [0, 1], {y, r = 11, rs = 9, rc = r, cw = 30, col = "#F08A1C"} = o;
    return order.map((k, i) => {
      const x = o.xs[i], left = o.name ? o.name[i] : 0, tag = (yy, s, rr) => o.over ? note(x, yy - rr - 5.8, s, 5) : left ? note(x + left * (rr + 5 + s.length * 1.5), yy + 2, s, 5) : "";
      let q = tag(y[0], "TRIM", rs) + knob(x, y[0], rs, {k, key: "gain", name: "TRIM", wide: 1.8, gap: 2.4});
      [["high", "HI"], ["mid", "MID"], ["low", "LOW"]].forEach(([id, s], j) => { q += tag(y[1 + j], s, r) + knob(x, y[1 + j], r, {k, key: id, name: s, wide: 2.1, gap: 2.6, cap: "#1D1D21", edge: "#6A6A72"}); });
      q += tag(y[4], o.color || "COLOR", rc) + knob(x, y[4], rc, {k, key: "color", name: o.color || "COLOR", wide: 2.1, gap: 2.6, cap: "#2A2A2E", edge: "#9A9AA2"});
      if (o.meter) q += meter(k, x + (Array.isArray(o.meter[0]) ? o.meter[0][i] : o.meter[0]), o.meter[1], o.meter[2], 4, 11, PIONEER_LED);
      const [top, bottom] = o.fader;
      if (o.cue) q += key(x, o.cue, 20, 8, col, "CUE", o.solid) + note(x, o.num, k + 1, 9, "#F2F2F4", 'font-weight="600"');
      q += [...Array(9).keys()].map((j) => line(x - cw / 2 - 1, top + j * (bottom - top) / 8, x + cw / 2 + 1, top + j * (bottom - top) / 8, "rgba(255,255,255,.2)", .8)).join("");
      return `<g class="ch${k < d || n === 2 && d > 1 ? "" : " unused"}" data-ch="${k}">${q}${fader(k, "fader", x, top, bottom, faderCap(cw, 13), {})}</g>`;
    }).join("");
  }
  const xf = (x, y, half = 34) => [...Array(9).keys()].map((i) => line(x - half + i * half / 4, y - 7, x - half + i * half / 4, y + 7, "rgba(255,255,255,.2)", .8)).join("") + crossfader(x, y, half, rect(-5, -11, 10, 22, "#2B2B30", 'rx="1.5" stroke="#000"') + rect(-1.2, -11, 2.4, 22, "#F2F2F4"));
  const rig = (name, w, side, face, draw, channels = 2) => ({name, h: 400, w: () => w, side, channels, draw: (d, has) => rect(.5, .5, w - 1, 399, face, 'rx="5" stroke="#34343A"') + draw(d, has) + note(w / 2, 394, name, 6.4, "#C9C9CF", 'font-weight="600"')});

  // DDJ-FLX4 y DDJ-400: la misma disposición, en naranja o en rojo
  const small = (name, w, accent, o) => rig(name, w, wing(246, o.face,
    loopBtns([[33, 38, 10.5], [71, 38, 10.5]]) + dotBtn(110, 38, 6, o.loop) + dotBtn(149, 38, 5) + dotBtn(178, 38, 5) + circ(216, 38, 9, "#0E0E10", `stroke="${o.sync}" stroke-width="2"`) + note(216, 40, "SYNC", 4.6, o.sync) +
    [["IN", 33], ["OUT", 71], [o.exit, 110], ["CUE/LOOP CALL", 163], ["MASTER", 216]].map(([s, x]) => note(x, 23, s)).join("") + wheel(125, 166, 105, "mark", o.wheel) + note(30, 273, "SHIFT", 5) + rect(24, 278, 13, 11, "#0A0A0C", 'rx="1.5" stroke="#46464E"') +
    twin(34, 314, 358, 18, {face: "#101013", ring: "#8E8E96"}) + ["HOT CUE", o.pad2, "BEAT JUMP", "SAMPLER"].map((s, i) => key(78 + i * 34, 297, 30, 8, accent, s, o.solid)).join("") + padGrid(63, 306, 130, 74, [accent], false) + tempo(219, 290, 372, 22) + note(219, 392, "TEMPO")),
  o.face, (d, has) => {
    const L = o.left, R = w - 34, xs = [w / 2 - 33, w / 2 + 33];
    return key(xs[0], 16, 22, 7, "#55555C") + key(xs[1], 16, 22, 7, "#55555C") + note(xs[0], 9, "LOAD", 5) + note(xs[1], 9, "LOAD", 5) + knob(w / 2, 17, 9, {cap: "#0A0A0C"}) +
      strips(d, has, {xs, y: [48, 88, 128, 168, 208], name: [-1, 1], color: o.color, cue: 238, num: 256, fader: [272, 334], cw: 40, r: 13, rs: 10, col: accent, solid: true, meter: [[21, -21], 76, 180]}) +
      L.map(([s, x, y, kind]) => kind === "knob" ? note(x, y - 15, s) + knob(x, y, 10, {}) : circ(x, y, 6.5, "#0E0E10", `stroke="${accent}" stroke-width="1.6"`) + note(x, y - 10, s)).join("") +
      note(R, 20, "MASTER") + knob(R, 40, 11, {at: .62}) + key(R, 68, 22, 9, "#F08A1C", "CUE", true) + note(R, 92, "BEAT FX", 7, "#C9C9CF") + note(R, 107, "CH") + fxChan(R, 116, 2, 12) + note(R, 139, "FX SELECT") + key(R, 148, 20, 8, "#55555C", "▼") + key(R, 159, 20, 6, "#55555C") + note(R, 180, "BEAT") + key(R - 11, 189, 18, 9, "#55555C", "◀") + key(R + 11, 189, 18, 9, "#55555C", "▶") +
      depth(R, 240, 12) + onOff(R, 290, 11, o.on, o.off) + xf(w / 2, 362, 38);
  });
  const flx4 = small("DDJ-FLX4", 236, "#F08A2E", {face: "#1C1C1E", loop: "#55555C", sync: "#F08A2E", exit: "4 BEAT/EXIT", pad2: "PAD FX", solid: true, color: "CFX", on: "#FF9A3A", off: "#5A3614",
    wheel: {rim: "#19191B", edge: "#2C2C30", disc: "#252527", hair: "#2B2B2E", lip: "#303034", core: "#D8D8DE", line: "#2C2C30"}, left: [["MIC LEVEL", 32, 74, "knob"], ["SMART CFX", 32, 150], ["MIX", 32, 196, "knob"], ["LEVEL", 32, 244, "knob"], ["SMART FADER", 32, 296]]});
  const d400 = small("DDJ-400", 228, "#E0393E", {face: "#121214", loop: "#FF9A2E", sync: "#E0393E", exit: "RELOOP/EXIT", pad2: "BEAT LOOP", solid: false, color: "FILTER", on: "#35B6FF", off: "#15405A",
    wheel: {core: "#E8E8EC", lip: "#D8D8DE"}, left: [["MIXING", 31, 184, "knob"], ["LEVEL", 31, 240, "knob"]]});

  // DDJ-SB3: tempo arriba, efectos del programa en cada lado y platos plateados
  const sb3 = rig("DDJ-SB3", 168, wing(280, "#131315",
    rect(16, 22, 164, 34, "none", 'rx="2" stroke="#7A2430" stroke-width=".9"') + [36, 74, 112].map((x, i) => key(x, 47, 23, 9, "#E0393E", String(i + 1))).join("") + note(28, 19, "FX", 7, "#C9C9CF") + knob(157, 44, 11, {}) + note(203, 34, "KEY LOCK") + key(203, 47, 22, 9, "#E0393E") + tempo(252, 24, 88, 24) + note(252, 104, "TEMPO") +
    key(33, 90, 20, 22, "#F08A1C") + live("deck", 33, 94, 10, "#F08A1C") + wheel(142, 180, 104, "mark", {rim: "#2A2A2E", edge: "#5A5A62", disc: "#B4B6BA", hair: "#A2A4A8", lip: "#E4E6E8", line: "#A6A8AC", core: "#17171A", mark: "#17171A"}) + key(33, 240, 13, 9, "#46464E") + circ(33, 268, 8, "#0E0E10", 'stroke="#E0393E" stroke-width="1.6"') + note(33, 270, "SYNC", 4.6, "#E0393E") +
    twin(33, 306, 352, 17, {ring: "#8E8E96"}) + ["HOT CUE", "FX FADE", "PAD SCRATCH", "SAMPLER"].map((s, i) => key(82 + i * 41, 297, 36, 8, "#E0393E", s)).join("") + padGrid(64, 306, 160, 74, ["#E0393E"], false) + key(252, 268, 24, 9, "#E0393E", "VINYL") + key(252, 297, 34, 8, "#E0393E", "AUTO LOOP") + [240, 264].map((x) => key(x, 320, 16, 9, "#46464E") + lamp("loop", rect(x - 8, 315.5, 16, 9, "#FF9F2E", 'rx="1.8"'))).join("") + note(252, 334, "IN · OUT")),
  "#0F0F11", (d, has) => [34, 134].map((x) => key(x, 20, 22, 8, "#55555C") + note(x, 12, "LOAD", 5)).join("") + knob(84, 44, 12, {cap: "#0A0A0C"}) + note(84, 26, "BROWSE") + note(84, 77, "MASTER") + knob(84, 94, 11, {at: .62}) + note(84, 133, "PHONES") + knob(84, 150, 11, {}) + key(84, 186, 24, 9, "#F08A1C", "MASTER") + key(73, 214, 13, 11, "#F08A1C", "1") + key(95, 214, 13, 11, "#F08A1C", "2") + note(84, 204, "CUE") +
    strips(d, has, {xs: [34, 134], y: [54, 96, 136, 176, 216], name: [-1, 1], color: "FILTER", fader: [262, 334], cw: 38, r: 12.5, rs: 11, meter: [[41, -41], 260, 336]}) + [34, 134].map((x, i) => note(x, 247, i + 1, 10, "#F2F2F4", 'font-weight="600"')).join("") + xf(84, 364, 32));

  // Las de 4 canales de mesa entera
  const bigSide = (w, o) => wing(w, o.face || "#121214",
    loopBtns([[24, o.y0, o.lr || 9], [24 + 2.5 * (o.lr || 9), o.y0, o.lr || 9]]) + (o.loops || "") + wheel(o.jx, o.jy, o.jr, o.core, o.wheel) + (o.more || "") + twin(o.cx || 32, o.cue, o.play, o.cr || 16, o.twin) +
    (o.pads ? [0, 1, 2, 3].map((i) => key(o.pads[0] + (o.pads[2] - 12) / 8 + i * ((o.pads[2] - 12) / 4 + 4), o.pads[1] - 9, (o.pads[2] - 12) / 4 - 2, 7, o.modes[i % o.modes.length])).join("") + padGrid(...o.pads, o.cols, o.full) : "") + tempo(w - (o.tx || 20), ...o.tempo, 20) + note(w - (o.tx || 20), o.tempo[1] + 16, "TEMPO", 5), Array.isArray(o.top) ? o.top : [o.top || "", o.top || ""]);
  const flx6 = rig("DDJ-FLX6", 212, bigSide(264, {face: "#232326", y0: 24, lr: 8.5, jx: 124, jy: 160, jr: 108, core: "mark", wheel: {n: 26, part: .74, disc: "#070708", rim: "#17171A", core: "#B9B9C0", mark: "#FF4D4D"}, loops: dotBtn(80, 24, 5) + dotBtn(112, 24, 5) + dotBtn(134, 24, 5) + dotBtn(162, 24, 5) + circ(16, 52, 5, "#7A2A20") + circ(16, 76, 5, "#1D4FA8"),
    more: note(232, 13, "MERGE FX", 5.6, "#C9C9CF") + circ(232, 40, 21, "none", 'stroke="#2F7CFF" stroke-width="3"') + knob(232, 40, 17, {at: .2}) + dotBtn(26, 262, 5) + dotBtn(214, 268, 5.5, "#D8D8DE") + dotBtn(240, 268, 5.5, "#F2B52E"), cue: 303, play: 350, cr: 18, twin: {face: "#101013", ring: "#8E8E96"}, pads: [66, 309, 146, 70], modes: ["#2F7CFF"], cols: ["#2F7CFF"], tempo: [292, 368]}),
  "#1F1F22", (d, has) => rect(165, 1, 46, 398, "#0A0A0B") + key(24, 16, 20, 7, "#55555C") + key(139, 16, 20, 7, "#55555C") + knob(82, 18, 10, {cap: "#0A0A0C"}) +
    strips(d, has, {xs: [25, 63, 101, 139], y: [48, 84, 120, 156, 196], over: true, color: "CFX", cue: 224, num: 242, fader: [260, 330], cw: 28, r: 11.5, rs: 9.5, rc: 13, solid: true, col: "#F2B52E", meter: [-18, 74, 166]}) +
    note(188, 16, "MASTER") + knob(188, 34, 10, {at: .62}) + key(188, 58, 20, 8, "#F2B52E", "CUE", true) + note(188, 80, "BEAT FX", 7, "#C9C9CF") + note(188, 95, "CH SELECT", 5) + [0, 1].map((row) => [0, 1].map((c) => { const k = [2, 0, 1, 3][row * 2 + c]; return rect(174 + c * 15, 101 + row * 12, 13, 9, "#1B2A44", 'rx="1.6"') + lamp(`bfx${k}`, rect(174 + c * 15, 101 + row * 12, 13, 9, "#4DB0FF", 'rx="1.6"')) + note(180.5 + c * 15, 107.6 + row * 12, k + 1, 6, "#F2F2F4"); }).join("")).join("") +
    note(188, 140, "FX SELECT", 5) + key(188, 150, 20, 9, "#55555C", "▼") + note(188, 176, "BEAT") + live("fxbeats", 188, 189, 8, "#FF5A4D") + key(178, 200, 17, 9, "#55555C", "◀") + key(198, 200, 17, 9, "#55555C", "▶") + depth(188, 240, 12) + onOff(188, 306, 14, "#3FA9FF", "#1B3A5C") + xf(82, 360, 36), 4);

  // DDJ-1000 y DDJ-FLX10: pantalla en el plato, Sound Color FX y Beat FX con pantalla
  const club = (name, w, side, o) => rig(name, w, side, "#0E0E10", (d, has) => {
    const X = 40, W = 38, xs = [0, 1, 2, 3].map((i) => X + W / 2 + i * W), m = X + 4 * W, c = (m + w) / 2, rule = "rgba(255,255,255,.22)";
    return (o.screen ? mainScreen(...o.screen) : "") + [0, 1, 2, 3, 4].map((i) => line(X + i * W, o.y[0] - 14, X + i * W, 338, rule)).join("") + o.left + colorFx(20, o.cfx) + note(20, o.cfx - 5, "COLOR FX", 4.8) + note(20, 292, "PHONES", 5) + knob(20, 308, 9, {}) + knob(20, 336, 9, {at: .35}) +
      strips(d, has, {xs: xs.map((x) => x + 3), y: o.y, cue: o.cue, num: o.cue + 17, fader: [o.cue + 30, 334], cw: 27, r: o.r, rs: o.r - 1.5, rc: o.r + 1.5, over: o.over, solid: true, meter: [-17.5, o.y[1] - 8, o.y[3] + 8]}) +
      note(c, o.y[0] - 13, "MASTER", 5) + knob(c, o.y[0] + 2, 9, {at: .62}) + meter("m", c - 7, o.y[1] - 6, o.y[3] + 6, 4, 13, PIONEER_LED) + meter("m", c + 7, o.y[1] - 6, o.y[3] + 6, 4, 13, PIONEER_LED) +
      note(c, o.y[4] - 13, "BEAT FX", 6.4, "#C9C9CF") + fxScreen(c - 24, o.y[4] - 8, 48, 42, o.fx || "#3F7CFF") + (o.screen ? "" : key(c - 11, o.y[4] + 44, 18, 9, "#55555C", "◀") + key(c + 11, o.y[4] + 44, 18, 9, "#55555C", "▶")) + fxChan(c, o.y[4] + (o.screen ? 43 : 60), 4, 10.5) + depth(c, o.y[4] + (o.screen ? 75 : 96), 10.5) + onOff(c, o.screen ? 352 : 368, 11, o.on || "#3FA9FF", o.off || "#1B3A5C") + xf(X + 2 * W, 364, 40) + note(X + 2 * W - 52, 367, "A", 8) + note(X + 2 * W + 52, 367, "B", 8);
  }, 4);
  const mics = (ys) => note(20, ys[0] - 15, "MIC", 6) + ys.map((y) => knob(20, y, 7.5, {})).join("");
  const d1000 = club("DDJ-1000", 250, bigSide(278, {y0: 22, lr: 10, jx: 142, jy: 156, jr: 122, core: "screen", wheel: {rim: "#26262A", n: 34, part: .76}, loops: key(90, 22, 36, 9, "#F08A1C", "4 BEAT"), more: key(26, 53, 26, 8, "#E0393E", "SLIP") + key(188, 22, 18, 9, "#E0393E") + key(212, 22, 18, 9, "#E0393E") + knob(254, 24, 11, {}) + knob(262, 78, 7, {}) + circ(264, 226, 6, "#D8D8DE"), cue: 313, play: 363, cr: 19, pads: [68, 318, 148, 66], cols: RGB2, modes: ["#8A6BFF"], full: true, tempo: [258, 368], tx: 22}),
    {left: mics([50, 80, 110, 140]) + note(20, 238, "SAMPLER", 5) + knob(20, 256, 9, {}), cfx: 178, y: [50, 84, 118, 152, 192], r: 10, cue: 222, over: true});
  const flx10 = club("DDJ-FLX10", 246, bigSide(262, {y0: 36, lr: 9, jx: 130, jy: 164, jr: 108, core: "screen", wheel: {rim: "#161618", part: .78, n: 28, light: "#D8D8DE"}, top: [["#2F7CFF", 26], ["#27C7A0", 56], ["#E0393E", 86]].map(([c, x]) => key(x, 14, 26, 7, c, "", true)).join(""), loops: dotBtn(74, 36, 7, "#FF9A2E"), more: [[214, "#55555C"], [240, "#55555C"], [214, "#E0393E"], [240, "#E0393E"]].map(([x, c], i) => key(x, 40 + (i >> 1) * 13, 20, 8, c)).join("") + knob(236, 16, 9, {}) + knob(244, 84, 7, {}) + key(22, 268, 22, 8, "#55555C"), cue: 306, play: 353, cr: 17, twin: {cue: "#FF9A2E", play: "#3DFF7A"}, pads: [62, 312, 140, 68], cols: RGB2, modes: ["#F08A1C"], full: false, tempo: [272, 368]}),
    {left: mics([46, 72, 98, 124]) + note(20, 230, "SAMPLER", 5) + knob(20, 248, 9, {}), cfx: 160, y: [46, 80, 114, 148, 188], r: 10, cue: 220, over: true, fx: "#27C7A0"});

  // Todo en uno, con la pantalla grande encima de la mesa
  const strip2 = (h, w, inner) => rect(1, 1, w - 2, h, "#0A0A0B") + inner, level2 = (x, y) => [0, 1].map((r) => [...Array(12).keys()].map((i) => rect(x + i * 5, y + r * 6, 3.6, 3, i < 7 ? "#3FD67A" : i < 10 ? "#FFB02E" : "#FF4238", 'rx=".8" opacity=".35"')).join("")).join("");
  const outs = (w, h) => strip2(h, w, note(24, 13, "MASTER", 5) + knob(24, 26, 8, {at: .62}) + level2(48, 14) + [0, 1].map((i) => key(w - 62 + i * 32, 24, 24, 12, "#46464E")).join("") + note(w - 46, 13, "USB", 5));
  const mics2 = (x) => note(x, 14, "MIC", 6) + [0, 1, 2, 3].map((i) => knob(x + 24 + i * 22, 22, 7, {at: i ? .5 : .3})).join("");
  const AIO = {left: note(20, 134, "AUX", 5) + knob(20, 150, 7.5, {}) + note(20, 240, "PARAM.", 5) + knob(20, 256, 8, {}), cfx: 194, y: [132, 156, 181, 206, 233], r: 8.5, cue: 254};
  const xz = club("XDJ-XZ", 246, bigSide(256, {top: [strip2(48, 256, mics2(28) + knob(160, 22, 7, {}) + key(224, 24, 24, 12, "#46464E")), outs(256, 48)], y0: 66, lr: 8, jx: 132, jy: 192, jr: 100, core: "screen", wheel: {rim: "#1E1E22", part: .78, n: 32}, loops: dotBtn(72, 66, 5, "#FF9A2E"), more: key(18, 150, 20, 9, "#E0393E", "", true) + circ(236, 150, 5, "#D8D8DE") + circ(248, 150, 5, "#F08A1C") + [[14, 250], [30, 250], [14, 272], [30, 272]].map(([x, y]) => dotBtn(x, y, 5)).join(""), cue: 312, play: 354, cr: 15, pads: [72, 322, 130, 62], cols: RGB, modes: ["#D8D8DE", "#F08A1C", "#3F7CFF", "#E0393E"], tempo: [276, 368]}),
    {...AIO, screen: [44, 8, 152, 102]});
  const az = club("XDJ-AZ", 246, bigSide(256, {top: [strip2(44, 256, mics2(28) + key(224, 22, 24, 12, "#46464E")), outs(256, 44)], y0: 62, lr: 8, jx: 132, jy: 186, jr: 98, core: "art", wheel: {rim: "#1C1C1F", part: .78, n: 28, lip: "#C9C9CF"}, loops: dotBtn(72, 62, 5, "#FF9A2E"), more: key(18, 146, 20, 9, "#E0393E", "", true) + circ(236, 120, 5, "#D8D8DE") + circ(248, 120, 5, "#F08A1C") + [[14, 246], [30, 246], [14, 268], [30, 268]].map(([x, y]) => dotBtn(x, y, 5)).join(""), cue: 310, play: 354, cr: 16, pads: [70, 318, 134, 66], cols: RGB, modes: ["#D8D8DE", "#F08A1C", "#3F7CFF", "#E0393E"], tempo: [272, 368]}),
    {...AIO, screen: [30, 6, 180, 106], on: "#3FA9FF"});
  const opus = club("OPUS-QUAD", 246, bigSide(252, {face: "#17171A", top: rect(1, 388, 250, 11, "#7A5636") + knob(24, 28, 7, {}) + knob(24, 58, 7, {}) + rect(46, 8, 198, 58, "#05060A", 'rx="3" stroke="#2A2A30"') + `<svg x="58" y="12" width="176" height="18"><text x="0" y="13" font-size="11" fill="#F2F2F4" data-t="title"></text></svg><text x="58" y="54" font-size="18" fill="#F2F2F4" data-t="time"></text><text x="232" y="54" font-size="18" fill="#FF9F43" text-anchor="end" data-t="bpm"></text>` + [0, 1, 2, 3, 4, 5, 6, 7].map((i) => key(58 + i * 25, 82, 20, 6, "#8E8E96")).join(""), y0: 126, lr: 7, jx: 136, jy: 220, jr: 106, core: "mark", wheel: {holes: false, part: .9, rim: "#111113", edge: "#F0A040", disc: "#19191C", lip: "#2A2A2E", hair: "#232327"}, loops: circ(26, 100, 8, "#B87A50") + circ(26, 100, 11, "none", 'stroke="#46464E"'), more: key(236, 100, 20, 8, "#F08A1C") + dotBtn(238, 128, 5, "#D8D8DE"), cue: 312, play: 354, cr: 16, twin: {ring: "#D8D8DE", ink: "#D8D8DE"}, tempo: [286, 364], tx: 18}),
    {...AIO, screen: [30, 6, 180, 106], fx: "#F08A1C", on: "#FF9A3A", off: "#5A3614"});
  const rx3 = rig("XDJ-RX3", 226, bigSide(242, {top: [strip2(44, 242, mics2(28) + key(210, 22, 24, 12, "#46464E")), outs(242, 44)], y0: 62, lr: 8, jx: 126, jy: 180, jr: 92, core: "art", wheel: {rim: "#1C1C1F", part: .78, n: 26}, loops: dotBtn(72, 62, 5, "#FF9A2E"), more: key(20, 100, 22, 9, "#E0393E", "", true) + key(222, 86, 22, 9, "#3F7CFF", "", true) + circ(214, 106, 5, "#D8D8DE") + circ(230, 106, 5, "#F08A1C") + [[16, 236], [32, 236], [16, 258], [32, 258]].map(([x, y]) => dotBtn(x, y, 5)).join(""), cue: 302, play: 350, cr: 17, pads: [66, 312, 128, 70], cols: RGB, modes: ["#D8D8DE", "#F08A1C", "#3F7CFF", "#E0393E"], tempo: [272, 368]}), "#0E0E10", (d, has) =>
    mainScreen(22, 6, 160, 124) + knob(204, 42, 11, {cap: "#0A0A0C"}) + key(196, 70, 13, 8, "#8E8E96") + key(212, 70, 13, 8, "#8E8E96") + note(26, 152, "MIC/AUX", 5) + knob(26, 168, 8, {}) + colorFx(26, 196) + note(26, 232, "PARAM.", 5) + knob(26, 247, 8, {}) + note(26, 274, "PHONES", 5) + knob(26, 290, 9, {}) + knob(26, 320, 9, {at: .35}) +
    strips(d, has, {xs: [80, 146], y: [150, 176, 204, 232, 262], name: [-1, 1], r: 9.5, rs: 8, rc: 11.5, cue: 288, num: 305, fader: [314, 346], cw: 36, solid: true, meter: [[19, -19], 146, 246]}) + key(113, 288, 24, 8, "#F08A1C", "MASTER", true) +
    note(200, 144, "BEAT FX", 6.4, "#C9C9CF") + fxScreen(178, 149, 44, 42, "#27C7A0") + key(189, 202, 18, 9, "#55555C", "◀") + key(211, 202, 18, 9, "#55555C", "▶") + knob(200, 226, 9, {at: .7}) + fxChan(200, 246, 2, 13) + depth(200, 281, 11) + onOff(200, 330, 12, "#3FA9FF", "#1B3A5C") + xf(113, 372, 38));

  // Las de scratch: platos grandes, tempo tumbado arriba y los pads en la mesa
  const battle = (name, w, side, o) => rig(name, w, side, "#101012", (d, has) => {
    const xs = [w * .15, w * .85], mid = w / 2, pw = (w - 34) / 2;
    return knob(mid, 18, 11, {cap: "#0A0A0C"}) + key(mid - 28, 16, 18, 8, "#55555C") + key(mid + 28, 16, 18, 8, "#55555C") + [[-1, xs[0]], [1, xs[1]]].map(([s, x]) => { const X = mid + s * 36; return rect(X - 9, 48, 18, 34, "#0A0A0C", 'rx="2" stroke="#46464E"') + rect(X - 10, 48, 20, 15, o.lever, 'rx="2" stroke="#000"') + [-11, 0, 11].map((q) => key(X + q, 98, 9, 7, o.accent)).join(""); }).join("") + note(mid, 44, "FX") + (o.screen ? fxScreen(mid - 22, 50, 44, 40, "#3F7CFF") : knob(mid, 66, 10, {key: "fxlevel", name: "LEVEL/DEPTH"})) +
      [0, 1].map((k) => { const x = xs[k], q = k ? -1 : 1; return `<g class="ch" data-ch="${k}">` + [["gain", "TRIM", 0, 24], ["high", "HI", 27, 24], ["mid", "MID", 27, 58], ["low", "LOW", 27, 92], ["color", "FILTER", 0, 76]].map(([id, s, dx, y]) => note(x + q * (dx - 9), y - 15.6, s, 5) + knob(x + q * (dx - 9), y, 10.5, {k, key: id, name: s, wide: 2, gap: 2.6})).join("") +
        [0, 1, 2, 3].map((i) => key((k ? w - 13 - pw : 13) + 13 + i * (pw - 9) / 4 + (pw / 4 - 13) / 2, 124, pw / 4 - 5, 7, o.accent)).join("") + padGrid(k ? w - 13 - pw : 13, 133, pw, 66, o.cols, o.full) + [...Array(9).keys()].map((j) => line(mid + (k ? 58 : -58) - 21, 232 + j * 10, mid + (k ? 58 : -58) + 21, 232 + j * 10, "rgba(255,255,255,.2)", .8)).join("") + fader(k, "fader", mid + (k ? 58 : -58), 232, 312, faderCap(38, 15, o.cap || "#2B2B30", o.cap ? "#111" : "#F2F2F4"), {}) + meter(k, mid + (k ? 26 : -26), 226, 318, 5, 12, PIONEER_LED) + note(mid + (k ? 58 : -58), 220, k + 1, 10, "#F2F2F4", 'font-weight="600"') + `</g>`; }).join("") +
      note(mid, 232, "BEAT FX", 5) + fxChan(mid, 243, 2, 12) + circ(mid, 262, 5, "#1B2A44") + lamp("fxon", circ(mid, 262, 5, "#4DB0FF")) + key(mid, 284, 22, 9, o.accent, "MASTER") + key(mid - 8, 300, 13, 9, o.accent, "1") + key(mid + 8, 300, 13, 9, o.accent, "2") + xf(mid, 354, 40);
  });
  const disc = {rim: "#1A1A1C", edge: "#C9C9CF", disc: "#0B0B0D", hair: "#1D1D21", lip: "#2A2A30"};
  const rev1 = battle("DDJ-REV1", 262, wing(250, "#161618", knob(26, 28, 10, {}) + flat(112, 28, 44) + key(196, 28, 26, 9, "#F08A1C", "SYNC") + key(230, 28, 22, 9, "#F08A1C") + key(26, 58, 20, 8, "#F08A1C") + live("deck", 26, 60.5, 7, "#F08A1C") + wheel(125, 196, 116, "mark", {...disc, n: 26, part: .8, core: "#3A3A40"}) +
    key(152, 364, 30, 12, "#F08A1C", "CUE") + lamp("cue", rect(137, 358, 30, 12, "none", 'rx="1.8" stroke="#FF9A2E" stroke-width="2.4"')) + circ(212, 358, 18, "#17171A", 'stroke="#8E8E96" stroke-width="1.6"') + lamp("play", circ(212, 358, 18, "none", 'stroke="#3DFF7A" stroke-width="2.8"')) + note(212, 361, "▶❚❚", 8, "#3DFF7A")), {accent: "#F08A2E", cols: ["#F08A2E"], full: false, lever: "#2B2B30"});
  const rev7 = battle("DDJ-REV7", 262, wing(250, "#111113", flat(84, 24, 52) + knob(224, 24, 12, {}) + circ(160, 24, 4.5, "#D93A3A") + circ(178, 24, 4.5, "#D8D8DE") + [28, 62, 96, 130].map((x) => key(x, 55, 28, 7, "#2F7CFF", "", x > 40)).join("") + [176, 206].map((x) => key(x, 50, 22, 7, "#8E8E96") + key(x, 61, 22, 7, "#2F7CFF", "", true)).join("") + lamp("loop", rect(14, 51.5, 28, 7, "#FF9F2E", 'rx="1.8"')) +
    circ(125, 206, 118, "#D8D8DE", 'stroke="#8E8E96" stroke-width="1.6"') + circ(125, 206, 112, "#17171A", 'stroke="#000"') + dimples(125, 206, 106, 60, 2.2) + wheel(125, 206, 100, "screen", {...disc, holes: false, part: .99, lip: "#46464E"}) + circ(222, 362, 18, "#8F9094", 'stroke="#1D3A8A" stroke-width="3"') + lamp("play", circ(222, 362, 18, "none", 'stroke="#2F7CFF" stroke-width="4"')) + note(222, 365, "▶❚❚", 8, "#1D1D20") + key(30, 372, 30, 9, "#55555C") + key(168, 372, 22, 9, "#2F7CFF") + lamp("cue", rect(157, 367.5, 22, 9, "#FF9A2E", 'rx="1.8"')) + note(168, 374, "CUE", 5, "#F2F2F4")),
    {accent: "#2F7CFF", cols: ["#E0393E", "#F08A2E", "#2F9BFF", "#F2B52E", "#37D67A", "#B98CF0", "#4FC8E0", "#7B6BFF"], full: true, lever: "#1D4FA8", cap: "#D8D8DE", screen: true});
  const RIGS = {flx4, d400, flx6, flx10, d1000, sb3, rev1, rev7, rx3, xz, az, opus};

  // Qué equipo es un nombre de Windows o del perfil («DDJ-FLX6», «Altavoces (DDJ-FLX4)», «CDJ / XDJ + DJM»): {player, mixer} o null
  const MODELS = [[/FLX-?4/, "flx4"], [/DDJ-?400\b/, "d400"], [/FLX-?6/, "flx6"], [/FLX-?10/, "flx10"], [/DDJ-?1000/, "d1000"], [/SB-?3/, "sb3"], [/REV-?1/, "rev1"], [/REV-?7/, "rev7"], [/XDJ-?RX-?3/, "rx3"], [/XDJ-?XZ/, "xz"], [/XDJ-?AZ/, "az"], [/OPUS/, "opus"]];
  function match(names) {
    const s = names.filter(Boolean).join(" ").toUpperCase(), own = MODELS.find(([re]) => re.test(s));
    if (own) return {player: "mixreplay", mixer: own[1]};
    const mixer = /DJM-?A9/.test(s) ? "a9" : /DJM-?V10/.test(s) ? "v10" : /XONE\W*96/.test(s) ? "x96" : /XONE\W*92/.test(s) ? "x92" : "";
    const player = /CDJ-?3000/.test(s) ? "cdj3000" : /CDJ-?2000/.test(s) ? "nxs2" : /SC-?6000/.test(s) ? "sc6000" : "";
    if (/\bCDJ\b.*\bDJM\b/.test(s)) return {player: player || "cdj3000", mixer: mixer || "a9"};      // la opción genérica del perfil
    return mixer || player ? {player: player || "mixreplay", mixer: mixer || "mixreplay"} : null;
  }

  const PLAYERS = {mixreplay: {name: "MixReplay"}, nxs2, cdj3000, sc6000};
  const MIXERS = {mixreplay: own, a9, v10, x96, x92, ...RIGS};              // las controladoras (con «side») llevan sus platos

  // ------------------------------------------------------------ montaje, reparto del espacio y movimiento
  function create(box) {
    let decks = [], wings = [], sides = [0, 1], mixer = null, table = null, P = null, M = null, near = "", mw = 1;
    const collect = (root) => ({
      root, knobs: [...root.querySelectorAll(".kn")].map((el) => ({el, k: el.dataset.k, key: el.dataset.key, r: +el.dataset.r, name: el.dataset.name, note: el.dataset.note, ptr: el.querySelector(".ptr"), val: el.querySelector(".val"), title: el.querySelector("title")})),
      faders: [...root.querySelectorAll(".fd")].map((el) => ({k: el.dataset.k, key: el.dataset.key, top: +el.dataset.top, bottom: +el.dataset.bottom, cap: el.querySelector(".cap"), fill: el.querySelector(".fill")})),
      meters: [...root.querySelectorAll(".mt")].map((el) => ({k: el.dataset.k, segs: [...el.children], n: -1})),
      lamps: [...root.querySelectorAll(".lamp")].map((el) => [el, el.dataset.l]), texts: [...root.querySelectorAll("[data-t]")].map((el) => [el, el.dataset.t]),
    });
    const deckAt = (k) => M.channels === 2 ? sides[k] : +k;                    // canal de la mesa → deck
    function apply(ui, val, lamps, texts, level) {
      for (const n of ui.knobs) {
        const v = val(n.k, n.key), at = v == null ? (FROM_MIN.has(n.key) ? 0 : .5) : clamp(v), deg = Math.round((-135 + at * 270) * 2) / 2;
        if (n.deg === deg && n.none === (v == null) && n.deck === deckAt(n.k)) continue;
        n.deg = deg; n.none = v == null; n.deck = deckAt(n.k);
        n.ptr.setAttribute("transform", `rotate(${deg})`);
        n.val.setAttribute("d", v == null ? "" : arc(n.r, FROM_MIN.has(n.key) ? -135 : 0, deg));
        n.title.textContent = [n.k === "" ? "" : `Deck ${n.deck + 1}`, `${n.name} ${pct(v)}`, n.note].filter(Boolean).join(" · ");
      }
      for (const f of ui.faders) {
        const v = val(f.k, f.key), y = f.bottom - clamp(v ?? (f.key === "tempo" ? .5 : 0)) * (f.bottom - f.top);
        if (f.y === y) continue;
        f.y = y; f.cap.setAttribute("transform", `translate(0 ${y.toFixed(1)})`);
        if (f.fill) { f.fill.setAttribute("y", y.toFixed(1)); f.fill.setAttribute("height", (f.bottom + 4 - y).toFixed(1)); }
      }
      for (const m of ui.meters) {
        const n = Math.round(clamp(level(m.k)) * m.segs.length);
        if (n === m.n) continue;
        m.n = n; m.segs.forEach((s, i) => s.setAttribute("fill", i < n ? s.dataset.on : s.dataset.off));
      }
      for (const [el, id] of ui.lamps) el.classList.toggle("lit", !!lamps(id));
      for (const [el, id] of ui.texts) { const s = texts(id) ?? ""; if (el.textContent !== s) el.textContent = s; }
    }
    const HEADLINE = (k) => `<div class="dhead"><b class="dn">${k + 1}</b><span class="dt"><span class="ttl" data-t="full"></span><span class="sub"><span class="st" data-t="state"></span><span data-t="info"></span></span></span></div>`;
    const TIMES = '<div class="times"><span data-t="time"></span><span data-t="pitch"></span><span data-t="left"></span></div>';
    const svgOf = (w, h, name, art) => `<svg viewBox="0 0 ${w} ${h}" role="img" aria-label="${name}">${art}</svg>`;
    // Una controladora: el equipo entero y, a los lados o encima, qué suena en cada deck (no lleva pantallas para eso)
    function buildWhole(count, has, waves) {
      table = document.createElement("div"); table.className = "table whole own";
      const cards = document.createElement("div"), cols = [0, 1].map(() => document.createElement("div"));
      cards.className = "cards"; cards.append(...cols); table.append(cards);
      decks = [...Array(count).keys()].map((k) => {
        const el = document.createElement("div");
        el.className = "deck"; el.dataset.k = k; el.style.setProperty("--dk", DECK(k));
        el.innerHTML = `${HEADLINE(k)}<div class="unit">${waves ? "<canvas></canvas>" : ""}${TIMES}</div><div class="tags"></div>`;
        cols[k % 2].append(el);
        return {...collect(el), k, canvas: el.querySelector("canvas"), tags: el.querySelector(".tags"), tag: "", near: true};
      });
      const piece = (cls, w, art) => { const el = document.createElement("div"); el.className = cls; el.innerHTML = svgOf(w, M.h, M.name, art); table.append(el); return el; };
      const wing = (i) => { const el = piece(`wing w${i}`, M.side.w, M.side.draw(i)); return {...collect(el), disc: el.querySelector(".disc"), prog: el.querySelector(".prog"), tint: el.querySelector(".deckfill")}; };
      const first = wing(0); mixer = collect(piece("desk", mw, M.draw(count, has))); wings = [first, wing(1)];
      mixer.progs = [...mixer.root.querySelectorAll(".prog")];
    }
    const pct = (v) => v == null ? "–" : `${Math.round(v * 100)}${PC}`;

    function build({count, has, waves, player, mixer: mx}) {
      P = PLAYERS[player] || PLAYERS.mixreplay; M = MIXERS[mx] || MIXERS.mixreplay; near = "";
      mw = M.w(count); wings = [];
      if (M.side) { buildWhole(count, has, waves); box.replaceChildren(table); layout(); return; }
      const order = count >= 4 ? [2, 0, "m", 1, 3] : count === 3 ? [2, 0, "m", 1] : count === 1 ? [0, "m"] : [0, "m", 1];
      table = document.createElement("div"); table.className = `table${P.draw ? "" : " own"}`;
      decks = [];
      for (const k of order) {
        const el = document.createElement("div");
        table.append(el); el.style.gridArea = k === "m" ? "m" : `d${k}`;
        if (k === "m") {
          el.className = "desk"; el.innerHTML = svgOf(mw, M.h, M.name, M.draw(count, has));
          mixer = collect(el); continue;
        }
        const art = P.draw && P.draw();
        el.className = "deck"; el.dataset.k = k; el.style.setProperty("--dk", DECK(k));
        el.innerHTML = HEADLINE(k) +
          (art ? `<div class="unit">${svgOf(P.w, P.h, P.name, art.svg)}${waves ? "<canvas></canvas>" : ""}</div>`
            : `<div class="unit">${waves ? "<canvas></canvas>" : ""}<div class="jogbox">${jog(k)}</div>${TIMES}</div>`) + `<div class="tags"></div>`;
        const c = el.querySelector("canvas");
        if (c && art) { const [x, y, w, h] = art.wave; c.style.cssText = `left:${x / P.w * 100}%;top:${y / P.h * 100}%;width:${w / P.w * 100}%;height:${h / P.h * 100}%`; }
        decks.push({...collect(el), k, canvas: c, unit: el.querySelector(".unit"), disc: el.querySelector(".disc"), ring: el.querySelector(".ring"), prog: el.querySelector(".prog"), tint: el.querySelector(".deckfill"), tags: el.querySelector(".tags"), tag: "", near: true});
      }
      box.replaceChildren(table);
      layout();
    }

    // Todo tiene que caber de un vistazo: la mesa ocupa el alto que haya y los reproductores, lo que quede a los lados.
    // Un reproductor real que no se usa cerca de este momento se queda pequeño, para que los otros se vean bien.
    function layout() {
      if (!table) return;
      const W = table.clientWidth, H = table.clientHeight, GAP = 12, ratio = mw / M.h, row = W >= 700, HEAD = 44;
      if (!W) return;
      table.classList.toggle("stack", !row); if (!row) table.classList.remove("pile");
      const size = (el, w, h) => { el.style.width = `${Math.floor(w)}px`; el.style.height = h == null ? "" : `${Math.floor(h)}px`; };
      if (M.side) { layoutWhole(W, H, row, size); return; }
      const real = !!P.draw, left = decks.filter((d) => d.k % 2 === 0), right = decks.filter((d) => d.k % 2);
      if (!row) {
        const w = (W - GAP) / 2, m = Math.min(W, 560);
        for (const d of decks) {
          const dw = decks.length > 1 ? w : W;
          d.root.classList.remove("mini", "wide", "tight"); size(d.root, dw, real ? null : w * 1.45);
          if (real) size(d.unit, dw, dw * P.h / P.w); else d.unit.style.width = d.unit.style.height = "";
        }
        size(mixer.root, m, m / ratio); return;
      }
      const m = Math.min(H * ratio, W * .5), side = (W - m) / 2 - GAP;
      size(mixer.root, m, m / ratio);
      // Con cuatro reproductores reales, los de un lado van en fila o uno encima de otro: como salgan más grandes.
      const small = (d) => d.near || (d.k % 2 ? right : left).length === 1 ? 1 : .3, sum = (g) => g.reduce((a, d) => a + small(d), 0);
      const rows = [0, 1].map((r) => Math.max(0, ...decks.filter((d) => d.k >> 1 === r).map(small))), pile = decks.length > 2;
      const inRow = real && Math.min((H - HEAD) * P.w / P.h, ...[left, right].filter((g) => g.length).map((g) => (side - GAP * (g.length - 1)) / sum(g)));
      const inPile = real && pile ? Math.min(side, (H - 2 * HEAD - GAP) / (rows[0] + rows[1]) * P.w / P.h) : 0;
      table.classList.toggle("pile", !real && pile || inPile > inRow);
      for (const d of decks) {
        d.root.classList.toggle("mini", real && small(d) < 1); d.root.classList.toggle("wide", !real && pile);
        if (real) { const w = Math.max(inRow, inPile) * small(d); size(d.root, w, null); size(d.unit, w, w * P.h / P.w); continue; }
        const w = Math.min(side, pile ? 520 : 440);
        size(d.root, w, pile ? (H - GAP) / 2 : Math.min(H, w * 1.5)); d.unit.style.width = d.unit.style.height = "";
        d.root.classList.toggle("tight", w < 250);
      }
    }
    // La controladora, tan grande como quepa: con las fichas de los decks a los lados o encima. En el móvil, los dos lados
    // en fila y la mesa debajo.
    function layoutWhole(W, H, row, size) {
      const all = (2 * M.side.w + mw) / M.h, [a, b] = wings, CARD = 176, TOP = 104;
      for (const d of decks) { d.root.style.width = d.root.style.height = ""; d.root.classList.toggle("idle", decks.length > 2 && !d.near); }
      const beside = Math.min(H, (W - 2 * CARD - 24) / all), above = Math.min(H - TOP, W / all), top = row && above > beside, h = Math.max(beside, above);
      table.classList.toggle("top", top);
      if (!row) {
        const w = W / 2, m = Math.min(W, 300);
        for (const x of wings) size(x.root, w, w * M.h / M.side.w);
        size(mixer.root, m, m * M.h / mw); return;
      }
      for (const x of wings) size(x.root, h * M.side.w / M.h, h);
      size(mixer.root, h * mw / M.h, h);
      table.style.setProperty("--card", `${Math.floor(top ? Math.min(W, Math.max(h * all, 680)) / 2 - 6 : Math.min(340, (W - h * all) / 2 - 12))}px`);
    }
    // El deck que se ve en cada lado: el que suena con el fader más alto; si no, el que está en marcha o se usa cerca de aquí
    function pickSides(s) {
      const score = (d) => d.audible ? 3 + (d.fader || 0) : d.playing ? 2 : d.near ? 1 : d.title ? .5 : 0;
      return [0, 1].map((q) => s.pin != null && s.pin % 2 === q ? s.pin : [q, q + 2].filter((k) => s.decks[k]).reduce((best, k) => best == null || score(s.decks[k]) > score(s.decks[best]) ? k : best, null) ?? q);
    }
    new ResizeObserver(() => { layout(); if (api.onresize) api.onresize(); }).observe(box);

    function update(s) {
      const key = s.decks.map((d) => +d.near).join("");
      if (key !== near) { near = key; for (const d of decks) d.near = s.decks[d.k].near; layout(); }
      if (M.side) sides = pickSides(s);
      const most = (list) => list.map((k) => s.decks[k]).filter(Boolean).reduce((a, d) => d.color != null && (a == null || Math.abs(d.color - .5) > Math.abs(a - .5)) ? d.color : a, null);
      const filt = {filt1: most([0, 2]), filt2: most([1, 3])}, off = (v) => v == null ? 0 : v - .5, OUT = .03;
      apply(mixer, (k, key2) => k === "" ? (key2 === "fxlevel" ? s.fx.level : filt[key2]) : s.decks[deckAt(k)] ? s.decks[deckAt(k)][key2] : null,
        (id) => {
          if (id === "fxon") return s.fx.on;
          if (id.startsWith("bfx")) return s.fx.on && s.fx.decks.includes(deckAt(id.slice(3)) + 1);
          if (id.startsWith("fsw")) { const d = s.decks[id.slice(3)]; return d && Math.abs(off(d.color)) > OUT; }
          if (id.startsWith("cfx:")) return s.decks.some((d) => (d.colorName || "").toLowerCase().includes(id.slice(4)));
          if (id === "lpf") return s.decks.some((d) => off(d.color) < -OUT);
          if (id === "hpf") return s.decks.some((d) => off(d.color) > OUT);
          const v = off(filt[`filt${id[1]}`]);
          return id.endsWith("on") ? Math.abs(v) > OUT : id.endsWith("lp") ? v < -OUT : v > OUT;
        },
        (id) => {
          if (id === "fxname") return (s.fx.name || "").slice(0, 11);
          if (id === "fxbeats") return s.fx.beats;
          if (id === "fxch") return s.fx.name ? s.fx.channel : "";
          if (id.includes("@")) { const d = s.decks[sides[id.slice(-1)]]; return d && d[id.slice(0, -2)]; }        // pantalla grande: un lado en cada línea
          const [, key2, k] = /^(\D+)(\d)$/.exec(id), d = s.decks[k];
          return key2 === "state" ? (d.fx ? "FX" : d.audible ? T.live : "") : pct(d[key2]);
        },
        (k) => k === "m" ? s.level : k !== "" && s.decks[deckAt(k)] ? s.decks[deckAt(k)].level : 0);
      for (const p of mixer.progs || []) p.setAttribute("width", (clamp((s.decks[sides[p.dataset.side]] || {}).progress ?? 0) * p.dataset.w).toFixed(1));
      for (const el of mixer.root.querySelectorAll(".strip")) {
        const d = s.decks[el.dataset.ch];
        el.classList.toggle("on", d.audible); el.classList.toggle("clash", d.clash); el.classList.toggle("bfx", d.fx);
      }
      for (const u of [...decks, ...wings]) {
        const k = u.k ?? sides[wings.indexOf(u)], d = s.decks[k] || {tags: "", angle: 0, title: "", bpm: "", time: ""};
        apply(u, () => d.pitch == null ? null : .5 - d.pitch / .2,                              // en un CDJ, hacia abajo va más rápido
          (id) => id === "play" ? d.playing : id === "loop" ? !!d.loop : id === "cue" ? !d.playing && !!d.title : false,
          (id) => ({title: d.title, full: d.title || (d.playing ? T.unknown : T.empty), info: d.info, bpm: d.bpm, bpm2: d.bpm, time: d.time, left: d.left, deck: String(k + 1),
            pitch: d.pitch == null ? "" : `${d.pitch >= 0 ? "+" : "−"}${Math.abs(d.pitch * 100).toFixed(1)}${PC}`, state: d.audible ? T.live : d.playing ? T.cued : T.stopped})[id],
          () => 0);
        u.root.classList.toggle("on", d.audible); u.root.classList.toggle("playing", d.playing);
        const name = u.root.querySelector(".ttl"); if (name) name.title = d.title;
        if (u.disc) u.disc.setAttribute("transform", `rotate(${d.angle.toFixed(1)})`);
        if (u.ring) u.ring.setAttribute("stroke-dasharray", `${(clamp(d.progress ?? 0) * 100).toFixed(2)} 100`);
        if (u.prog) u.prog.setAttribute("width", (clamp(d.progress ?? 0) * u.prog.dataset.w).toFixed(1));
        if (u.tint) u.tint.setAttribute("fill", d.playing ? DECK(k) : "#8A8A92");
        if (u.canvas) s.drawWave(u.canvas, d);
        if (u.tags && u.tag !== d.tags) { u.tag = d.tags; u.tags.innerHTML = d.tags; }
      }
    }
    const api = {build, update, layout, onresize: null, parts: () => ({P, M, mw, mixer, decks, wings})};
    return api;
  }

  // ------------------------------------------------------------ el mismo equipo en un canvas (vídeo del resumen)
  // Pinta en un canvas los SVG de arriba: solo entiende las piezas que usan (rect, circle, path, text, g y svg).
  // Lo que se mueve se vuelve a leer en cada fotograma; lo fijo, una vez.
  const MOVES = ".ptr, .cap, .disc, .val, .fill, .prog, .deckfill, .mt > *, [data-t]";
  const FAMILY = 'Geist, "Segoe UI", system-ui, sans-serif';
  function read(n) {
    const el = n.el, a = (name, d = null) => el.getAttribute(name) ?? d, num = (name, d = 0) => +a(name, d);
    n.fill = a("fill", "#000"); n.stroke = a("stroke", "none"); n.width = num("stroke-width", 1); n.cap = a("stroke-linecap", "butt"); n.alpha = num("opacity", 1);
    n.dash = a("stroke-dasharray") ? a("stroke-dasharray").split(" ").map(Number) : null;
    n.moves = a("transform") ? [...a("transform").matchAll(/(\w+)\(([^)]*)\)/g)].map(([, what, v]) => [what, ...v.split(/[ ,]+/).map(Number)]) : null;
    if (n.tag === "path") { if (n.d !== a("d", "")) { n.d = a("d", ""); n.shape = n.d ? new Path2D(n.d) : null; } }
    else if (n.tag === "rect") { n.shape = new Path2D(); const w = num("width"), h = num("height"); if (w > 0 && h > 0) n.shape.roundRect(num("x"), num("y"), w, h, Math.min(num("rx"), w / 2, h / 2)); }
    else if (n.tag === "circle") { n.shape = new Path2D(); n.shape.arc(num("cx"), num("cy"), num("r"), 0, 7); }
    else if (n.tag === "text") { n.x = num("x"); n.y = num("y"); n.anchor = {middle: .5, end: 1}[a("text-anchor")] || 0; n.font = `${a("font-style", "normal")} ${a("font-weight", "400")} ${a("font-size")}px ${FAMILY}`; }
    else if (n.tag === "svg" && el.parentElement.closest("svg")) { n.moves = [["translate", num("x"), num("y")]]; n.shape = new Path2D(); n.shape.rect(0, 0, num("width"), num("height")); }
  }
  function compile(el) {
    const n = {el, tag: el.tagName.toLowerCase(), live: el.matches(MOVES), lamp: el.classList.contains("lamp"), strip: el.classList.contains("strip"), unused: el.classList.contains("unused"), body: el.classList.contains("body")};
    read(n);
    if (n.tag === "text") n.runs = [...el.childNodes].map((c) => c.nodeType === 3 ? {node: c, fill: n.fill, font: n.font} : {node: c, fill: c.getAttribute("fill"), font: n.font.replace("400", c.getAttribute("font-weight") || "400")});
    else n.kids = [...el.children].filter((c) => c.tagName !== "title").map((c) => compile(c));
    return n;
  }
  // Atenúa un grupo entero de una vez, como hace el navegador: se dibuja aparte (del tamaño del equipo) y se pone encima.
  // Con «keep» (canales que no usa la sesión: no se mueven) se guarda dibujado.
  const sheet = {};
  let view = null;                                           // el equipo que se está pintando: dónde está y cuánto ocupa
  function faded(g, alpha, draw, keep) {
    if (alpha >= 1) { draw(g); return; }
    const {base, w, h, s} = view, slot = keep || sheet, inner = base.inverse().multiply(g.getTransform());
    if (!slot.pic) slot.pic = document.createElement("canvas").getContext("2d");
    const q = slot.pic, c = q.canvas;
    if (!keep || slot.s !== s) {
      if (c.width !== w || c.height !== h) { c.width = w; c.height = h; } else { q.setTransform(1, 0, 0, 1, 0, 0); q.clearRect(0, 0, w, h); }
      q.globalAlpha = 1; q.setTransform(new DOMMatrix([s, 0, 0, s, 0, 0]).multiply(inner));
      draw(q); slot.s = s;
    }
    g.save(); g.setTransform(1, 0, 0, 1, base.e, base.f); g.globalAlpha = alpha; g.drawImage(c, 0, 0); g.restore();
  }
  function paint(g, n) {
    if (n.lamp && !n.el.classList.contains("lit")) return;
    if (n.live) read(n);
    if (n.moves) {
      g.save();
      for (const [what, x, y = 0] of n.moves) if (what === "rotate") g.rotate(x * Math.PI / 180); else g.translate(x, y);
    }
    if (n.tag === "text") {
      const runs = n.el.childNodes.length > 1 ? n.runs : [{node: n.el, fill: n.fill, font: n.font}];
      const widths = runs.map((r) => { g.font = r.font; return g.measureText(r.node.textContent).width; });
      let x = n.x - n.anchor * widths.reduce((a, b) => a + b, 0);
      g.textAlign = "left"; g.textBaseline = "alphabetic"; g.globalAlpha = n.alpha;
      runs.forEach((r, i) => { g.font = r.font; g.fillStyle = r.fill; g.fillText(r.node.textContent, x, n.y); x += widths[i]; });
      g.globalAlpha = 1;
    } else if (n.kids.length || n.tag === "g" || n.tag === "svg") {
      const on = n.strip && n.el.classList.contains("on");
      if (n.shape) g.clip(n.shape);
      faded(g, n.unused ? .38 : n.strip && !on ? .6 : 1, (q) => { for (const k of n.kids) paint(q, k); }, n.unused && n);
    } else if (n.shape) {
      let {stroke, width} = n;
      if (n.body) {
        const c = n.el.parentElement.classList;
        if (c.contains("clash")) { stroke = "#E2A336"; width = 3; } else if (c.contains("bfx")) stroke = "#FF2BD6"; else if (c.contains("on")) stroke = "rgba(240,240,245,.34)";
      }
      g.globalAlpha = n.alpha;
      if (n.fill !== "none") { g.fillStyle = n.fill; g.fill(n.shape); }
      if (stroke !== "none") { g.strokeStyle = stroke; g.lineWidth = width; g.lineCap = n.cap; if (n.dash) g.setLineDash(n.dash); g.stroke(n.shape); if (n.dash) g.setLineDash([]); }
      g.globalAlpha = 1;
    }
    if (n.moves) g.restore();
  }
  // player y mixer: ancho / alto de cada uno (0 = el reproductor MixReplay, que lo dibuja el resumen, o sin mesa);
  // whole: el de una controladora entera (0 = no lo es), que se dibuja de una vez con drawWhole
  function painter({count, has, player, mixer}) {
    const b = create(document.createElement("div"));
    b.build({count, has, waves: false, player, mixer: mixer || "mixreplay"});
    const {P, M, mw, mixer: desk, decks, wings} = b.parts(), at = (g, x, y, s, draw) => { g.save(); g.translate(x, y); g.scale(s, s); draw(); g.restore(); };
    const piece = (g, x, y, s, W, H, draw) => at(g, x, y, s, () => { view = {base: g.getTransform(), s, w: Math.ceil(W * s), h: Math.ceil(H * s)}; draw(); });
    const table = mixer && compile(desk.root.querySelector("svg")), sides = wings.map((x) => [x.root, compile(x.root.querySelector("svg"))]), units = P.draw && !M.side ? decks.map((d) => [d.k, compile(d.root.querySelector(".unit svg"))]) : [], wave = P.draw && P.draw().wave;
    let state = null;
    return {
      player: P.draw ? P.w / P.h : 0, mixer: mixer ? mw / M.h : 0, whole: M.side ? (2 * M.side.w + mw) / M.h : 0,
      update(s) { state = s; b.update(s); },
      drawMixer(g, x, y, h) { piece(g, x, y, h / M.h, mw, M.h, () => paint(g, table)); },
      drawWhole(g, x, y, h) {
        const s = h / M.h, w = M.side.w;
        sides.forEach(([el, n], i) => piece(g, x + i * (w + mw) * s, y, s, w, M.h, () => faded(g, el.classList.contains("playing") ? 1 : .62, (q) => paint(q, n))));
        piece(g, x + w * s, y, s, mw, M.h, () => paint(g, table));
      },
      drawPlayer(g, k, x, y, h) {
        const s = h / P.h, d = state.decks[k];
        piece(g, x, y, s, P.w, P.h, () => faded(g, d.playing ? 1 : .62, (q) => {
          paint(q, units.find(([j]) => j === k)[1]);
          q.save();                                          // en píxeles enteros: si no, la onda sale apagada
          const m = q.getTransform().translate(wave[0], wave[1]), W = Math.round(wave[2] * s), H = Math.round(wave[3] * s);
          q.setTransform(1, 0, 0, 1, Math.round(m.e), Math.round(m.f));
          state.paintWave(q, W, H, d);
          q.restore();
        }));
      },
    };
  }
  return {create, painter, match, PLAYERS, MIXERS};
})();
