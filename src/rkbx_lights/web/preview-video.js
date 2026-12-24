// Mixlight — vídeo corto de un tramo de la sesión para historias y redes (la usa preview.js).
// Se elige tema, tramo, escenario, cámara y forma; el MP4 lo hace el navegador (video.js) con la misma
// escena 3D y las mismas luces que se ven en la página, y el sonido del tramo (api/session/<id>/clip).

import { AUDIO_RATE, makeVideo, SHARE_MAX, videoSupport } from "./video.js";

const $ = (id) => document.getElementById(id);
const FPS = 30, SIZES = { story: [1080, 1920], square: [1080, 1080], wide: [1920, 1080] };
const HOT = new Set(["Drop", "Chorus", "Pico"]), RISE = new Set(["Subida", "Up", "Bridge"]);
const mmss = (s) => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`;

// ctx: {P, stage(), t, advance, seek, play, pause, now, api, stages (el <select> de la página), reset(),
//       link (enlace público, preview-share.js), canLink() (¿es una sesión propia de la nube?)}
export function setupVideo(ctx) {
  const { P, t } = ctx, dlg = $("videoDlg"), cv = $("vCanvas"), g = cv.getContext("2d");
  let film = null, S = null, start = 0, map = null, job = null, blob = null, url = null, raf = 0, picked = null;
  const len = () => Math.min(Number(dlg.querySelector("[name=vLen]:checked").value), hi() - lo());
  const shape = () => dlg.querySelector("[name=vShape]:checked").value, shot = () => $("vShot").value;
  const lo = () => Math.max(0, P.data.audio_url ? P.data.audioOff : 0);
  const hi = () => (P.data.audio_url && P.data.audioLen ? Math.min(P.data.duration, P.data.audioOff + P.data.audioLen) : P.data.duration);
  const clamp = (s) => Math.max(lo(), Math.min(hi() - len(), s));

  // Qué suena en cada momento: temas (a → b) y partes con su nombre, según el deck que manda
  function songMap() {
    const songs = [], parts = [], T = { lead: null, leadKey: null, lastBeat: null };
    for (let s = lo(); s < hi(); s += 0.5) {
      const r = ctx.advance(T, s, true, () => {}), l = r.lead && r.lead.load, label = r.section || "";
      if (l) {
        const old = songs.find((x) => x.path === l.path && s - x.b < 60);
        if (old) old.b = s + 0.5; else songs.push({ path: l.path, name: [l.artist, l.title].filter(Boolean).join(" — "), a: s, b: s + 0.5 });
      }
      const last = parts.at(-1);
      if (last && last.label === label && s - last.b < 0.6) last.b = s + 0.5; else parts.push({ a: s, b: s + 0.5, label });
    }
    return { songs: songs.filter((x) => x.b - x.a >= 8), parts };
  }
  const songAt = (s) => map.songs.findIndex((x) => s >= x.a && s < x.b);
  function firstDrop(song) {                           // unos segundos antes del primer drop: entra la subida
    const i = map.parts.findIndex((p, k) => p.a >= song.a + 4 && p.a < song.b && HOT.has(p.label) && k && !HOT.has(map.parts[k - 1].label));
    return i < 0 ? song.a : map.parts[i].a - len() / 3;
  }
  function windowOf() {                                // lo que enseña la barra: el tema elegido
    const s = map.songs[Number($("vSong").value)] || { a: lo(), b: hi() };
    return [Math.max(lo(), Math.min(s.a, start) - 2), Math.min(hi(), Math.max(s.b, start + len()) + 2)];
  }

  // --- barra del tema: partes de colores y el tramo elegido ------------------------------------------
  const bar = $("vBar"), b2 = bar.getContext("2d");
  function drawBar(at) {
    const dpr = devicePixelRatio || 1, w = bar.clientWidth, h = bar.clientHeight, [a, b] = windowOf(), X = (s) => (s - a) / (b - a) * w;
    if (bar.width !== Math.round(w * dpr) || bar.height !== Math.round(h * dpr)) { bar.width = Math.round(w * dpr); bar.height = Math.round(h * dpr); }
    b2.setTransform(dpr, 0, 0, dpr, 0, 0); b2.clearRect(0, 0, w, h);
    b2.font = '500 11px Geist, "Segoe UI", system-ui, sans-serif'; b2.textBaseline = "middle";
    for (const p of map.parts) {
      if (p.b < a || p.a > b) continue;
      const x = X(Math.max(a, p.a)), x1 = X(Math.min(b, p.b)), hot = HOT.has(p.label);
      b2.fillStyle = hot ? "#7a3a22" : RISE.has(p.label) ? "#4a3a30" : "#232328";
      b2.fillRect(x, 0, Math.max(1, x1 - x - 1), h);
      const name = t(p.label);
      if (name && b2.measureText(name).width + 10 < x1 - x) { b2.fillStyle = hot ? "#ffd9c8" : "#a6a6ae"; b2.fillText(name, x + 5, h / 2); }
    }
    const x = X(start), x1 = X(start + len());
    b2.fillStyle = "rgba(245,245,242,.16)"; b2.fillRect(x, 0, x1 - x, h);
    b2.strokeStyle = "#F5F5F2"; b2.lineWidth = 2; b2.strokeRect(x + 1, 1, Math.max(4, x1 - x - 2), h - 2);
    if (at != null) { b2.fillStyle = "#ff3b30"; b2.fillRect(X(at) - 1, 0, 2, h); }
    bar.setAttribute("aria-valuemin", Math.round(lo())); bar.setAttribute("aria-valuemax", Math.round(hi() - len()));
    bar.setAttribute("aria-valuenow", Math.round(start)); bar.setAttribute("aria-valuetext", $("vRange").textContent);
  }
  let grab = null;
  const secAt = (ev) => { const r = bar.getBoundingClientRect(), [a, b] = grab ? grab.win : windowOf(); return a + (ev.clientX - r.left) / r.width * (b - a); };
  bar.addEventListener("pointerdown", (ev) => {
    if (job) return;
    const s = secAt(ev), inside = s >= start && s <= start + len();
    grab = { win: windowOf(), off: inside ? s - start : len() / 2 };
    bar.setPointerCapture(ev.pointerId); move(s - grab.off);
  });
  bar.addEventListener("pointermove", (ev) => { if (grab) move(secAt(ev) - grab.off); });
  for (const e of ["pointerup", "pointercancel"]) bar.addEventListener(e, () => { grab = null; });
  bar.addEventListener("keydown", (ev) => {
    const d = { ArrowLeft: -1, ArrowRight: 1, PageDown: -10, PageUp: 10 }[ev.key];
    if (d && !job) { ev.preventDefault(); move(start + d); }
  });
  $("vBack").onclick = () => move(start - 1);
  $("vFwd").onclick = () => move(start + 1);

  function move(s) {
    start = clamp(s);
    ctx.pause(); ctx.seek(start);
    S = null; label();
  }
  function label() {
    $("vRange").textContent = `${mmss(start)} – ${mmss(start + len())}`;
    $("vPlay").textContent = P.playing ? t("Parar") : t("Ver el tramo");
  }

  // --- un fotograma: la escena y el nombre del tema ----------------------------------------------------
  function lightsAt(s, clock, playing) {
    S = S || { lead: null, leadKey: undefined, lastBeat: null };
    return ctx.advance(S, s, playing, (cmd) => ctx.stage().applyCommand(cmd, clock));
  }
  function wrap(c, text, max, lines) {
    const out = [""];
    for (const word of text.split(/\s+/)) {
      const next = out.at(-1) ? out.at(-1) + " " + word : word;
      if (c.measureText(next).width <= max || !out.at(-1)) out[out.length - 1] = next; else out.push(word);
    }
    if (out.length > lines) { out.length = lines; out[lines - 1] = out[lines - 1].replace(/.?.?$/, "…"); }
    return out;
  }
  function compose(c, w, h, gl, r) {
    const u = Math.min(w, h) / 1080, story = h > w * 1.5;
    c.shadowBlur = 0; c.drawImage(gl, 0, 0, w, h);
    const foot = h - (story ? 120 : 56) * u;                      // historias: la barra de Instagram queda casi toda fuera del vídeo (usuario: con 330 salía muy alto)
    c.textBaseline = "alphabetic"; c.textAlign = "left"; c.shadowColor = "rgba(0,0,0,.85)"; c.shadowBlur = 14 * u;
    c.font = `500 ${28 * u}px Geist, "Segoe UI", system-ui, sans-serif`; c.fillStyle = "rgba(242,242,244,.8)";
    c.fillText(ctx.web ? `Mixlight · ${location.host}/mixlight` : "Mixlight", 64 * u, foot);
    const l = r.lead && r.lead.load;
    if (!$("vTitle").checked || !l) return;
    c.font = `600 ${54 * u}px Geist, "Segoe UI", system-ui, sans-serif`; c.fillStyle = "#F2F2F4";
    const lines = wrap(c, l.title || "", w - 128 * u, 2);
    const base = foot - 58 * u - (lines.length - 1) * 62 * u;
    lines.forEach((x, i) => c.fillText(x, 64 * u, base + i * 62 * u));
    if (l.artist) { c.font = `500 ${34 * u}px Geist, "Segoe UI", system-ui, sans-serif`; c.fillText(wrap(c, l.artist, w - 128 * u, 1)[0], 64 * u, base - 66 * u); }
  }
  function tick() {                                    // mientras se elige: vista previa en vivo
    if (!film) return;
    raf = requestAnimationFrame(tick);
    if (job || blob) return;
    let s = ctx.now();
    if (P.playing && s >= start + len()) { ctx.pause(); ctx.seek(start); S = null; s = start; label(); }
    if (!P.playing) s = Math.max(start, Math.min(start + len(), s));
    const r = lightsAt(s, performance.now(), P.playing);
    compose(g, cv.width, cv.height, film.frame(performance.now(), shot(), (s - start) / len()), r);
    drawBar(s);
  }
  function resize() {
    const [w, h] = SIZES[shape()];
    cv.width = w / 2; cv.height = h / 2;
    film.size(cv.width, cv.height);
  }

  // --- hacer el vídeo --------------------------------------------------------------------------------
  function busy(on) {
    for (const el of dlg.querySelectorAll("fieldset")) el.disabled = on;
    $("vMake").hidden = on || !!blob; $("vPlay").hidden = on || !!blob; $("vCancel").hidden = !on; $("vProgress").hidden = !on;
    $("vResult").hidden = !blob; $("vOut").hidden = !blob; cv.hidden = !!blob; $("vNote").hidden = !!blob;
  }
  const say = (msg) => { $("vMsg").textContent = msg || ""; $("vMsg").hidden = !msg; };
  async function make() {
    ctx.pause(); say("");
    const [w, h] = SIZES[shape()], seconds = len(), from = start, view = shot(), hasAudio = !!P.data.audio_url;
    job = new AbortController();
    const signal = job.signal, id = P.id;
    $("vProgress").value = 0; busy(true);
    try {
      const how = await videoSupport(w, h, hasAudio, FPS, seconds);
      if (!how) throw new Error(t("Este navegador no puede crear vídeos. Prueba con Chrome o Edge actualizados."));
      let audio = null;
      if (hasAudio) {
        const r = await fetch(`../api/session/${encodeURIComponent(id)}/clip?start=${(from - P.data.audioOff).toFixed(3)}&length=${seconds}`, { credentials: "same-origin", signal });
        if (!r.ok) throw new Error((await r.json().catch(() => ({}))).error || r.statusText);
        audio = await new OfflineAudioContext(2, 1, AUDIO_RATE).decodeAudioData(await r.arrayBuffer());
      }
      const out = document.createElement("canvas"), c = out.getContext("2d", { alpha: false });
      out.width = w; out.height = h;
      film.size(w, h);
      // Reloj propio, por detrás del real: al volver a la vista previa ningún efecto queda en el futuro.
      const base = performance.now() - 3600e3;
      S = null;
      for (let s = Math.max(lo(), from - 12); s < from; s += 1 / FPS) lightsAt(s, base + (s - from) * 1000, true);      // las luces, como si vinieran sonando
      blob = await makeVideo({ how, w, h, fps: FPS, seconds, audio, signal, onProgress: (p) => { $("vProgress").value = p; },
        draw: (_i, at) => {
          const clock = base + at * 1000, r = lightsAt(from + at, clock, true);
          compose(c, w, h, film.frame(clock, view, at / seconds), r);
          return out;
        } });
      if (url) URL.revokeObjectURL(url);
      url = URL.createObjectURL(blob);
      $("vOut").src = url;
    } catch (e) {
      if (e.name !== "AbortError") say(t("No se pudo crear el vídeo: {error}").replace("{error}", e.message));
    }
    job = null; S = null;
    if (!film) return;                                 // se cerró la ventana mientras tanto
    resize(); busy(false);
    if (blob) { $("vSize").textContent = `MP4 · ${w} × ${h} · ${Math.round(seconds)} s · ${(blob.size / 1e6).toFixed(1)} MB`; $("vShare").hidden = !canShare(); showAccess(); }
    if (blob && navigator.canShare && blob.size > SHARE_MAX) say(t("Pesa demasiado para compartirlo desde el navegador. Descárgalo y súbelo tú."));
    if (blob && ctx.canLink()) ctx.link.load().then(showAccess).catch(() => {});      // ¿ya estaba compartida?
  }
  const fileName = () => {
    const song = map.songs[songAt(start)], slug = (song ? song.name : "sesion").normalize("NFD").replace(/[^a-zA-Z0-9]+/g, "-").replace(/^-|-$/g, "").slice(0, 50).toLowerCase();
    return `mixlight-${slug || "sesion"}-${mmss(start).replace(":", "m")}.mp4`;
  };
  const file = () => new File([blob], fileName(), { type: "video/mp4" });
  function canShare() { try { return blob.size <= SHARE_MAX && !!navigator.canShare && navigator.canShare({ files: [file()] }); } catch (_) { return false; } }

  // Junto al vídeo, el enlace público de la sesión entera (el mismo de «Compartir»), listo para copiar
  function showAccess() {
    const u = ctx.canLink() ? ctx.link.url() : null;
    $("vAccess").hidden = !ctx.canLink();
    $("vNoLink").hidden = !!u; $("vHasLink").hidden = !u;
    if (u) { $("vUrl").value = u; $("vCopy").textContent = t("Copiar enlace"); }
  }
  $("vLinkNew").onclick = async () => {
    $("vLinkNew").disabled = true; say("");
    try { await ctx.link.create(); showAccess(); } catch (e) { say(e.message); }
    $("vLinkNew").disabled = false;
  };
  $("vCopy").onclick = () => ctx.link.copy($("vCopy"), $("vUrl"));

  $("vMake").onclick = make;
  $("vCancel").onclick = () => job && job.abort();
  $("vPlay").onclick = () => { if (P.playing) { ctx.pause(); ctx.seek(start); } else { ctx.seek(start); ctx.play(); } S = null; label(); };
  $("vSave").onclick = () => { const a = document.createElement("a"); a.href = url; a.download = fileName(); a.click(); };
  $("vShare").onclick = async () => {
    say("");
    const files = [file()], text = ctx.canLink() && ctx.link.url();
    let data = { files };
    try { if (text && navigator.canShare({ files, text })) data = { files, text }; } catch (_) { /* solo el vídeo */ }
    try { await navigator.share(data); } catch (e) {
      if (e.name === "AbortError") return;             // cerró el menú de compartir
      say(e.name === "InvalidStateError" ? t("Ya hay un menú de compartir abierto. Ciérralo y prueba otra vez, o descarga el vídeo.")
        : t("No se pudo compartir ({error}). Descárgalo y súbelo tú.").replace("{error}", e.message || e.name));
    }
  };
  $("vAgain").onclick = () => { blob = null; $("vOut").pause(); $("vOut").removeAttribute("src"); busy(false); };
  $("vSong").onchange = () => move(firstDrop(map.songs[Number($("vSong").value)]));
  for (const el of dlg.querySelectorAll("[name=vLen]")) el.onchange = () => move(start);
  for (const el of dlg.querySelectorAll("[name=vShape]")) el.onchange = resize;
  $("vStage").onchange = () => { ctx.stages.value = $("vStage").value; ctx.stages.dispatchEvent(new Event("change")); };
  $("vClose").onclick = () => dlg.close();
  dlg.addEventListener("close", () => {
    if (job) job.abort();
    cancelAnimationFrame(raf);
    ctx.pause();
    if (film) film.end();
    film = null; P.filming = false; blob = null; S = null;
    $("vOut").removeAttribute("src");
    ctx.reset();
  });

  return function open() {
    if (!P.data || !ctx.stage()) return;
    const at = ctx.now();
    ctx.pause(); say("");
    if (picked !== P.data) { map = songMap(); picked = P.data; }
    $("vSong").replaceChildren(...map.songs.map((x, i) => new Option(`${mmss(x.a)} · ${x.name || t("Tema sin nombre")}`, i)));
    $("vSongRow").hidden = map.songs.length < 2;
    $("vStage").replaceChildren(...[...ctx.stages.children].map((x) => x.cloneNode(true)));
    $("vStage").value = ctx.stages.value;
    blob = null; S = null; P.filming = true;
    ctx.stage().setPov(null);
    film = ctx.stage().film();
    dlg.showModal();
    busy(false); resize();
    const i = songAt(at), song = map.songs[Math.max(0, i)];
    if (song) $("vSong").value = String(Math.max(0, i));
    // Con la sesión a medias, el tramo empieza donde estaba; recién abierta, antes del primer drop
    move(at > lo() + 1 && i >= 0 && at > map.songs[0].a + 1 ? at : song ? firstDrop(song) : lo());
    raf = requestAnimationFrame(tick);
  };
}
