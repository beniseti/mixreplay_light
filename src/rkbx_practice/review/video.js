// Mixlight — hace un MP4 (H.264 + AAC) en el navegador, fotograma a fotograma, sin subir nada.
//
//   const how = await videoSupport(1080, 1920, true, 30, 60);      null si este navegador no puede
//   const blob = await makeVideo({ how, w, h, fps, seconds, audio, draw, onProgress, signal });
//
// `draw(i, t)` devuelve el <canvas> del fotograma i. No se graba la pantalla: cada fotograma se calcula
// para su instante, así un ordenador lento tarda más pero el vídeo no va a saltos. El archivo se escribe
// aquí mismo, con el índice al principio (lo que piden Instagram y las demás redes).

export const AUDIO_RATE = 48000;
const AAC = 1024;                                     // muestras de cada trozo de audio
// Chrome y Edge no dejan compartir archivos de más de 50 MB (navigator.share falla sin decir por qué): a 10 Mbit/s,
// un vídeo de 60 s pasaba de ahí. Los largos llevan menos datos por segundo para quedarse por debajo, con margen.
export const SHARE_MAX = 50 * 1024 * 1024;
const TARGET = 42e6, AUDIO_BITS = 192000;
export const videoBits = (seconds) => Math.min(10e6, Math.floor(TARGET * 8 / seconds - AUDIO_BITS));
const VIDEO_CODECS = ["avc1.640028", "avc1.4d0028", "avc1.42e028", "avc1.64002a", "avc1.42002a"];

export async function videoSupport(w, h, withAudio, fps = 30, seconds = 30) {
  if (typeof VideoEncoder === "undefined" || (withAudio && typeof AudioEncoder === "undefined")) return null;
  const audio = { codec: "mp4a.40.2", sampleRate: AUDIO_RATE, numberOfChannels: 2, bitrate: AUDIO_BITS };
  try { if (withAudio && !(await AudioEncoder.isConfigSupported(audio)).supported) return null; } catch (_) { return null; }
  for (const codec of VIDEO_CODECS) {
    const video = { codec, width: w, height: h, framerate: fps, bitrate: videoBits(seconds), avc: { format: "avc" } };
    try { if ((await VideoEncoder.isConfigSupported(video)).supported) return { video, audio }; } catch (_) { /* el siguiente */ }
  }
  return null;
}

const rest = () => new Promise((ok) => { const c = new MessageChannel(); c.port1.onmessage = () => ok(); c.port2.postMessage(0); });

export async function makeVideo({ how, w, h, fps = 30, seconds, audio, draw, onProgress, signal }) {
  const frames = Math.round(seconds * fps), V = { samples: [], desc: null, color: null }, A = { samples: [], desc: null };
  let failed = null;
  const fail = (e) => { failed = failed || e; };
  const check = () => { if (failed) throw failed; if (signal && signal.aborted) throw new DOMException("cancelado", "AbortError"); };
  const keep = (T) => (chunk, meta) => {
    const data = new Uint8Array(chunk.byteLength);
    chunk.copyTo(data);
    const cfg = meta && meta.decoderConfig;
    if (cfg && cfg.description && !T.desc) {
      const d = cfg.description;
      T.desc = ArrayBuffer.isView(d) ? new Uint8Array(d.buffer.slice(d.byteOffset, d.byteOffset + d.byteLength)) : new Uint8Array(d.slice(0));
    }
    if (cfg && cfg.colorSpace) T.color = cfg.colorSpace;
    T.samples.push({ data, key: chunk.type === "key", ts: chunk.timestamp });
  };
  const ve = new VideoEncoder({ output: keep(V), error: fail });
  let ae = null;
  try {
    ve.configure(how.video);
    if (audio) {
      ae = new AudioEncoder({ output: keep(A), error: fail });
      ae.configure(how.audio);
      const total = Math.ceil(seconds * AUDIO_RATE), L = audio.getChannelData(0), R = audio.numberOfChannels > 1 ? audio.getChannelData(1) : L;
      const fade = Math.min(0.4, seconds / 8) * AUDIO_RATE, fadeIn = 0.02 * AUDIO_RATE;
      for (let at = 0; at < total; at += AAC) {
        const buf = new Float32Array(AAC * 2);
        for (let i = 0; i < AAC && at + i < total; i++) {
          const k = at + i, g = Math.min(1, k / fadeIn, (total - k) / fade);      // sin chasquidos al empezar ni al cortar
          buf[i] = (L[k] || 0) * g; buf[AAC + i] = (R[k] || 0) * g;
        }
        const d = new AudioData({ format: "f32-planar", sampleRate: AUDIO_RATE, numberOfFrames: AAC, numberOfChannels: 2, timestamp: Math.round(at / AUDIO_RATE * 1e6), data: buf });
        ae.encode(d); d.close();
      }
    }
    for (let i = 0; i < frames; i++) {
      check();
      const f = new VideoFrame(draw(i, i / fps), { timestamp: Math.round(i / fps * 1e6), duration: Math.round(1e6 / fps) });
      ve.encode(f, { keyFrame: i % (fps * 2) === 0 });
      f.close();
      if (onProgress) onProgress((i + 1) / frames);
      do { await rest(); check(); } while (ve.encodeQueueSize > 4);
    }
    await ve.flush();
    if (ae) await ae.flush();
    check();
  } finally {
    for (const e of [ve, ae]) if (e && e.state !== "closed") e.close();
  }
  if (V.samples.length !== frames || !V.desc) throw new Error("H.264");
  return mp4({ w, h, fps, V, A: audio ? A : null, seconds });
}

// ------------------------------------------------------------------ archivo MP4
const u8 = (...v) => Uint8Array.from(v), u16 = (v) => u8(v >> 8 & 255, v & 255);
const u32 = (v) => u8(v >>> 24, v >>> 16 & 255, v >>> 8 & 255, v & 255), zeros = (n) => new Uint8Array(n);
const str = (s) => Uint8Array.from(s, (c) => c.charCodeAt(0));
function join(parts) {
  const out = new Uint8Array(parts.reduce((n, p) => n + p.length, 0));
  let at = 0;
  for (const p of parts) { out.set(p, at); at += p.length; }
  return out;
}
const box = (type, ...parts) => { const b = join(parts); return join([u32(b.length + 8), str(type), b]); };
const full = (type, version, flags, ...parts) => box(type, u32(version << 24 | flags), ...parts);
const table = (rows) => join([u32(rows.length), ...rows.map((r) => join(r.map(u32)))]);
const MATRIX = join([0x10000, 0, 0, 0, 0x10000, 0, 0, 0, 0x40000000].map(u32));

function runs(list) {                                 // [5,5,5,7] → [[3,5],[1,7]]
  const out = [];
  for (const v of list) if (out.length && out.at(-1)[1] === v) out.at(-1)[0]++; else out.push([1, v]);
  return out;
}

export function mp4({ w, h, fps, V, A, seconds }) {
  const VT = fps * 1000, ms = Math.round(seconds * 1000);
  // Trozos de un segundo, vídeo y audio alternados, para que se pueda reproducir mientras se descarga
  const chunks = [], perChunk = { v: fps, a: Math.round(AUDIO_RATE / AAC) };
  for (let v = 0, a = 0; v < V.samples.length || (A && a < A.samples.length);) {
    if (v < V.samples.length) { chunks.push(["v", V.samples.slice(v, v + perChunk.v)]); v += perChunk.v; }
    if (A && a < A.samples.length) { chunks.push(["a", A.samples.slice(a, a + perChunk.a)]); a += perChunk.a; }
  }
  const trak = (id, kind, T, base) => {
    const video = kind === "v", scale = video ? VT : AUDIO_RATE, delta = video ? 1000 : AAC, mine = [], offsets = [];
    let at = base;
    for (const [k, list] of chunks) {
      if (k === kind) { mine.push(list.length); offsets.push([at]); }
      at += list.reduce((n, s) => n + s.data.length, 0);
    }
    const stsc = [];
    mine.forEach((n, i) => { if (!i || mine[i - 1] !== n) stsc.push([i + 1, n, 1]); });
    let entry;
    if (video) {
      const c = T.color, P = { bt709: 1, smpte170m: 6, bt470bg: 5 }, X = { bt709: 1, smpte170m: 6, "iec61966-2-1": 13 }, M = { rgb: 0, bt709: 1, smpte170m: 6, bt470bg: 5 };
      const colr = c && P[c.primaries] && X[c.transfer] && M[c.matrix] ? [box("colr", str("nclx"), u16(P[c.primaries]), u16(X[c.transfer]), u16(M[c.matrix]), u8(c.fullRange ? 128 : 0))] : [];
      entry = box("avc1", zeros(6), u16(1), zeros(16), u16(w), u16(h), u32(0x480000), u32(0x480000), u32(0), u16(1), zeros(32), u16(24), u16(0xffff), box("avcC", T.desc), ...colr);
    } else {
      const asc = T.desc || u8(0x11, 0x90), d = (tag, ...p) => { const b = join(p); return join([u8(tag, b.length), b]); };
      const esds = full("esds", 0, 0, d(3, u16(0), u8(0), d(4, u8(0x40, 0x15), zeros(3), u32(192000), u32(192000), d(5, asc)), d(6, u8(2))));
      entry = box("mp4a", zeros(6), u16(1), zeros(8), u16(2), u16(16), u32(0), u32(AUDIO_RATE * 65536), esds);
    }
    const n = T.samples.length, off = T.samples.map((s, i) => Math.round(s.ts * scale / 1e6) - i * delta);
    const shifted = video && off.some((o) => Math.abs(o) > 1);                 // el codificador ha reordenado fotogramas
    const stbl = box("stbl", full("stsd", 0, 0, u32(1), entry), full("stts", 0, 0, table([[n, delta]])),
      ...(shifted ? [full("ctts", 1, 0, table(runs(off)))] : []),
      ...(video ? [full("stss", 0, 0, table(T.samples.flatMap((s, i) => (s.key ? [[i + 1]] : []))))] : []),
      full("stsc", 0, 0, table(stsc)), full("stsz", 0, 0, u32(0), table(T.samples.map((s) => [s.data.length]))), full("stco", 0, 0, table(offsets)));
    return box("trak",
      full("tkhd", 0, 3, u32(0), u32(0), u32(id), u32(0), u32(ms), zeros(8), u16(0), u16(0), u16(video ? 0 : 0x100), u16(0), MATRIX, u32(video ? w * 65536 : 0), u32(video ? h * 65536 : 0)),
      box("mdia", full("mdhd", 0, 0, u32(0), u32(0), u32(scale), u32(n * delta), u16(0x55c4), u16(0)),
        full("hdlr", 0, 0, u32(0), str(video ? "vide" : "soun"), zeros(12), str(video ? "Video" : "Audio"), u8(0)),
        box("minf", video ? full("vmhd", 0, 1, zeros(8)) : full("smhd", 0, 0, zeros(4)),
          box("dinf", full("dref", 0, 0, u32(1), full("url ", 0, 1))), stbl)));
  };
  const moov = (base) => box("moov",
    full("mvhd", 0, 0, u32(0), u32(0), u32(1000), u32(ms), u32(0x10000), u16(0x100), zeros(10), MATRIX, zeros(24), u32(3)),
    trak(1, "v", V, base), ...(A ? [trak(2, "a", A, base)] : []));
  const ftyp = box("ftyp", str("isom"), u32(0x200), str("isomiso2avc1mp41"));
  const head = moov(moov(0).length + ftyp.length + 8);       // el tamaño no depende de las posiciones
  const size = chunks.reduce((n, [, l]) => n + l.reduce((m, s) => m + s.data.length, 0), 0);
  return new Blob([ftyp, head, u32(size + 8), str("mdat"), ...chunks.flatMap(([, l]) => l.map((s) => s.data))], { type: "video/mp4" });
}
