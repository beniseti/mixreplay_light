// Página web de la placa (http://<IP de la placa>/): manda los mismos JSON que la app o el simulador.
// Botonera (pestaña «Botones») y todo lo configurable aparte (pestaña «Ajustes»).
// Sin archivos externos: tiene que funcionar también en la Wi-Fi propia, sin internet.
#pragma once

static const char WEB_PAGE[] = R"HTML(<!DOCTYPE html>
<html lang="es"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<link rel="icon" href="data:,">
<title>Luces</title>
<style>
body{font:16px sans-serif;max-width:720px;margin:0 auto;padding:12px;background:#111;color:#eee;--c:#06f}
[hidden]{display:none!important}
button{font:inherit;color:#eee;background:#242428;border:1px solid #444;border-radius:8px;padding:10px;cursor:pointer;touch-action:manipulation}
input,textarea{font:inherit;background:#222;color:#eee;border:1px solid #555;border-radius:6px;padding:8px;box-sizing:border-box}
#tabs{display:flex;gap:8px}#tabs button{flex:1}
#tabs .on{background:#eee;color:#111}
#st{font-size:13px;color:#aaa;margin:10px 0;height:2.6em;overflow:hidden;word-break:break-all}
#colors{display:grid;grid-template-columns:repeat(5,1fr);gap:10px;margin-bottom:14px}
#colors button{height:56px;font-size:14px;padding:0;background:var(--k);color:#fff;border:3px solid #111}
#colors .on{border-color:#111;outline:3px solid #eee}
#keys{display:grid;grid-template-columns:repeat(auto-fill,minmax(98px,1fr));gap:10px}
#keys button{aspect-ratio:1;border-radius:14px;padding:6px;font-size:14px;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:14px}
#keys button:active{transform:scale(.95);background:#38383e}
#keys .on{border-color:#eee;box-shadow:0 0 0 2px #eee}
#keys span{display:flex;gap:3px}
#keys i{width:7px;height:20px;border-radius:2px;background:var(--c)}
.r{display:flex;gap:6px;margin:6px 0;align-items:center}
.r b{width:104px;flex:none;font-weight:normal}.r input{flex:1;min-width:0}
textarea{width:100%}
</style></head><body>
<div id="tabs"><button data-tab="play" class="on">Botones</button><button data-tab="conf">Ajustes</button></div>
<div id="st">&nbsp;</div>
<div id="play">
<div id="colors"></div>
<div id="keys"></div>
</div>
<div id="conf" hidden>
<div id="info">…</div>
<h3>General</h3>
<div class="r"><b>BPM</b><input id="bpm" type="number" min="40" max="250"></div>
<div class="r"><b>Zonas</b><input id="zones" placeholder="todas · odd · even · strip:1 · section:2 · 1,5,9"></div>
<div class="r"><b>Intensidad</b><input id="level" type="range" min="0" max="100" value="100"></div>
<div class="r"><b>Destellos</b><input id="flash" type="range" min="0" max="100" value="100"></div>
<div class="r"><b>Micrófono</b><button data-mic="on">on</button><button data-mic="off">off</button><button data-mic="auto">auto</button></div>
<h3>Parámetros de cada botón</h3>
<p>El color es el elegido en la botonera. Para dejar uno fijo en un botón, escribe <code>color=naranja</code>.</p>
<div id="params"></div>
<button id="reset">Volver a los valores de fábrica</button>
<h3>Comprobar el montaje</h3>
<button id="identify">Un color por zona</button> <button id="last">Última luz de cada zona</button>
<h3>JSON</h3>
<textarea id="raw" rows="3">{"fx":"flash","color":"rojo","dur_ms":500}</textarea>
<button id="send">Enviar</button>
<h3>Actualizar el programa</h3>
<p id="otaoff" hidden>Esta placa todavía no tiene contraseña. Conéctala por USB, abre el monitor serie y escribe <code>clave</code> y tu contraseña (8 letras o más).</p>
<form id="ota">
<div class="r"><b>Archivo</b><input id="otafile" type="file" accept=".bin" required></div>
<div class="r"><b>Contraseña</b><input id="otapass" type="password" autocomplete="current-password" required></div>
<button id="otago">Actualizar</button>
<progress id="otabar" max="100" value="0" hidden style="width:100%;margin-top:10px"></progress>
<p id="otast">Elige el <code>firmware.bin</code>. Las luces se apagan mientras dura.</p>
</form>
</div>
<script>
const $ = id => document.getElementById(id);
// nombre: [color en pantalla, segundo color para los efectos de dos colores]
const COLORS = {rojo: ["#e01b24", "morado"], azul: ["#0a5cff", "morado"], verde: ["#12a150", "azul"],
                blanco: ["#f4f4f4", "azul"], morado: ["#9600ff", "azul"]};
// [efecto, nombre, dibujo (brillo 0-9 de 8 luces), parámetros, colores que usa, ¿va al BPM?, ¿es de fondo?]
const FX = [
  ["off", "Apagar", "11111111", "", 0, 0, 1],
  ["color", "Fijo", "99999999", "", 1, 0, 1],
  ["pulse", "Latido", "36999963", "strips_pct=100", 1, 1, 1],
  ["breathe", "Respirar", "23566532", "period_ms=4000", 1, 0, 1],
  ["alternate", "Alternar", "99119911", "split=zones", 2, 1, 1],
  ["chase", "Persecución", "11124691", "beats=1 scope=room", 1, 1, 1],
  ["wave", "Ola", "15951595", "beats=4", 2, 1, 1],
  ["twinkle", "Chispas", "19114191", "density=0.15", 2, 1, 1],
  ["jump", "Saltos", "99111199", "left=3 right=4 size=2 space=4", 1, 1, 1],
  ["flash", "Flash", "11199111", "dur_ms=200", 1, 0, 0],
  ["strobe", "Strobe", "91919191", "dur_ms=1000 hz=12", 1, 0, 0],
  ["rainbow", "Arcoíris", "rainbow", "dur_ms=4000", 0, 0, 0],
  ["prebuild", "Carga", "99696311", "dur_ms=8000", 1, 0, 0],
  ["build", "Subida", "12345689", "dur_ms=8000", 1, 1, 0],
  ["build_light", "Subida suave", "11223344", "dur_ms=8000", 1, 1, 0],
  ["follow", "Seguir", "11111369", "dur_ms=4000 beats=2 accel_beats=3 end_beats=0.5 strobe_beats=1", 1, 1, 0],
  // En la app el dibujo (levels) sale de cada tema; aquí, uno de muestra
  ["melody", "Melodía", "24688642", "levels=3579bdfdb975468acefeca864321", 2, 1, 1],
  ["kicks", "Golpes", "91191911", "levels=f000000f00f00000f00000f000f000f0", 2, 1, 1],
  ["roll", "Redoble", "91919999", "dur_ms=4000 levels=11222244", 1, 1, 0],
  ["rise", "Cierre", "97533579", "dur_ms=8000 levels=42218321422183214421a3216421a321642ba3216421a32b852bb42b852bb43b", 2, 1, 0]];
// Lo elegido se recuerda en este navegador
let mem = {};
try { mem = JSON.parse(localStorage.getItem("luces")) || {}; } catch (e) {}
mem.params = mem.params || {};
if (!COLORS[mem.color]) mem.color = "azul";
const save = () => { try { localStorage.setItem("luces", JSON.stringify(mem)); } catch (e) {} };
let active = null;   // botón de fondo en marcha

async function post(cmd) {
  const text = typeof cmd === "string" ? cmd : JSON.stringify(cmd);
  try {
    const r = await fetch("/send", {method: "POST", headers: {"Content-Type": "application/json"}, body: text});
    $("st").textContent = (r.ok ? "✓ " : "✗ " + await r.text() + " ") + text;
    return r.ok;
  } catch (e) { $("st").textContent = "✗ sin conexión con la placa"; return false; }
}
function params(text) {
  const out = {};
  text.split(/\s+/).forEach(p => {
    const i = p.indexOf("="); if (i < 1) return;
    const v = p.slice(i + 1);
    out[p.slice(0, i)] = v !== "" && !isNaN(v) && p.slice(0, i) !== "levels" ? Number(v) : v;   // levels: cifras, tal cual
  });
  return out;
}
function mark(fx) {
  active = fx;
  FX.forEach(f => f.key.classList.toggle("on", f[0] === fx));
}
async function press(f) {
  const [fx, , , def, colors, beat, base] = f;
  const c = {fx}, zones = $("zones").value.trim();
  if (colors) c.color = mem.color;
  if (colors > 1) c.color2 = COLORS[mem.color][1];
  if (beat) c.bpm = Number($("bpm").value) || 128;
  if (zones) c.zones = zones;
  Object.assign(c, params(mem.params[fx] ?? def));
  if (!await post(c)) return;
  if (base) mark(fx);
  else if (fx !== "flash") mark(null);   // los demás temporales apagan el fondo
}
function pickColor(name) {
  mem.color = name; save();
  document.body.style.setProperty("--c", COLORS[name][0]);
  document.querySelectorAll("#colors button").forEach(b => b.classList.toggle("on", b.dataset.color === name));
}
Object.keys(COLORS).forEach(name => {
  const b = document.createElement("button");
  b.dataset.color = name; b.textContent = name[0].toUpperCase() + name.slice(1);
  b.style.setProperty("--k", COLORS[name][0]);
  if (name === "blanco") b.style.color = "#111";
  b.onclick = () => {
    pickColor(name);
    const f = FX.find(f => f[0] === active);
    if (f && f[4]) press(f);   // el efecto de fondo cambia de color al momento
  };
  $("colors").appendChild(b);
});
FX.forEach(f => {
  const key = f.key = document.createElement("button"), leds = document.createElement("span");
  for (let i = 0; i < 8; i++) {
    const led = document.createElement("i");
    if (f[2] === "rainbow") led.style.background = `hsl(${i * 45},90%,55%)`;
    else led.style.opacity = f[2][i] / 9;
    leds.appendChild(led);
  }
  key.append(leds, f[1]);
  key.dataset.fx = f[0];
  key.onclick = () => press(f);
  $("keys").appendChild(key);
  if (f[0] === "off") return;
  const row = document.createElement("label"), name = document.createElement("b"), input = document.createElement("input");
  row.className = "r"; name.textContent = f[1];
  input.value = mem.params[f[0]] ?? f[3];
  input.oninput = () => { mem.params[f[0]] = input.value; save(); };
  f.input = input;
  row.append(name, input);
  $("params").appendChild(row);
});
pickColor(mem.color);
$("bpm").value = mem.bpm || 128;
$("bpm").oninput = () => { mem.bpm = Number($("bpm").value) || 128; save(); };
$("reset").onclick = () => {
  mem.params = {}; save();
  FX.forEach(f => { if (f.input) f.input.value = f[3]; });
};
document.querySelectorAll("[data-tab]").forEach(t => t.onclick = () => {
  document.querySelectorAll("[data-tab]").forEach(o => {
    o.classList.toggle("on", o === t);
    $(o.dataset.tab).hidden = o !== t;
  });
});
$("level").onchange = $("flash").onchange = () =>
  post({fx: "brightness", level: +$("level").value, flash: +$("flash").value});
document.querySelectorAll("[data-mic]").forEach(b => b.onclick = () => post({fx: "mic", mode: b.dataset.mic}));
["identify", "last"].forEach(fx => $(fx).onclick = async () => { if (await post({fx})) mark(null); });
$("send").onclick = async () => { if (await post($("raw").value)) mark(null); };
// Actualizar por Wi-Fi (ota.cpp). La contraseña no sale del navegador: se manda una firma. El navegador solo
// da crypto.subtle en páginas https, así que el SHA-256 va aquí.
const K = [], H0 = [];
for (let n = 2; K.length < 64; n++) {
  let prime = true;
  for (let d = 2; d * d <= n; d++) if (n % d === 0) prime = false;
  if (!prime) continue;
  if (H0.length < 8) H0.push((Math.sqrt(n) % 1) * 4294967296 | 0);
  K.push((Math.cbrt(n) % 1) * 4294967296 | 0);
}
function sha256(data) {
  const n = data.length, m = new Uint8Array(((n + 72) >> 6) << 6), v = new DataView(m.buffer);
  m.set(data); m[n] = 128;
  v.setUint32(m.length - 8, Math.floor(n / 536870912)); v.setUint32(m.length - 4, n << 3);
  const h = H0.slice(), w = new Int32Array(64), rot = (x, k) => x >>> k | x << (32 - k);
  for (let p = 0; p < m.length; p += 64) {
    for (let i = 0; i < 64; i++) {
      if (i < 16) { w[i] = v.getInt32(p + i * 4); continue; }
      const a = w[i - 15], b = w[i - 2];
      w[i] = w[i - 16] + (rot(a, 7) ^ rot(a, 18) ^ a >>> 3) + w[i - 7] + (rot(b, 17) ^ rot(b, 19) ^ b >>> 10);
    }
    let [a, b, c, d, e, f, g, x] = h;
    for (let i = 0; i < 64; i++) {
      const t = x + (rot(e, 6) ^ rot(e, 11) ^ rot(e, 25)) + (e & f ^ ~e & g) + K[i] + w[i] | 0;
      const u = (rot(a, 2) ^ rot(a, 13) ^ rot(a, 22)) + (a & b ^ a & c ^ b & c) | 0;
      x = g; g = f; f = e; e = d + t | 0; d = c; c = b; b = a; a = t + u | 0;
    }
    [a, b, c, d, e, f, g, x].forEach((y, i) => { h[i] = h[i] + y | 0; });
  }
  const out = new Uint8Array(32), o = new DataView(out.buffer);
  h.forEach((y, i) => o.setInt32(i * 4, y));
  return out;
}
const bytes = t => new TextEncoder().encode(t), join = (a, b) => { const c = new Uint8Array(a.length + b.length); c.set(a); c.set(b, a.length); return c; };
const hex = a => Array.from(a, b => b.toString(16).padStart(2, "0")).join("");
function hmac(key, msg) {
  const pad = x => { const k = new Uint8Array(64); k.set(key); return k.map(b => b ^ x); };
  return sha256(join(pad(0x5c), sha256(join(pad(0x36), msg))));
}
const wait = ms => new Promise(r => setTimeout(r, ms));
const info = () => fetch("/info", {signal: AbortSignal.timeout(4000)}).then(r => r.json());
async function answer(r) {
  const j = await r.json();
  if (j.error) throw new Error(j.text);
  return j;
}
function upload(data, progress) {
  return new Promise((ok, no) => {
    const x = new XMLHttpRequest();
    x.open("POST", "/update");
    x.setRequestHeader("Content-Type", "application/octet-stream");
    x.upload.onprogress = e => progress(e.loaded / e.total * 100);
    x.onerror = () => no(new Error("Se cortó la conexión. La placa sigue con el programa de antes."));
    x.onload = () => {
      let j = {};
      try { j = JSON.parse(x.responseText); } catch (e) {}
      j.ok ? ok() : no(new Error(j.text || "La placa no ha aceptado el archivo"));
    };
    x.send(data);
  });
}
async function update(file, pass, say) {
  const data = new Uint8Array(await file.arrayBuffer());
  const text = new TextDecoder("latin1").decode(data);
  if (data[0] !== 0xe9 || !text.includes("RKBX-LUCES-WIFI-UPDATE-1")) throw new Error("Ese archivo no es el programa de la placa, o es uno sin actualización por Wi-Fi.");
  const build = hex(data.slice(176, 180)), before = await info();
  if (before.build === build) return `La placa ya tiene ese programa (${build}).`;
  const sum = hex(sha256(data)), key = sha256(bytes("rkbx-luces:" + pass));
  const nonce = (await answer(await fetch("/update/nonce"))).nonce;
  await answer(await fetch("/update/start", {method: "POST", headers: {"Content-Type": "application/json"},
    body: JSON.stringify({nonce, sha256: sum, size: data.length, auth: hex(hmac(key, bytes(nonce + sum)))})}));
  await upload(data, p => { $("otabar").value = p; say(`Enviando… ${Math.round(p)} %`); });
  say("Recibido. La placa se reinicia y comprueba el programa nuevo (medio minuto)…");
  const start = Date.now();
  while (Date.now() - start < 240000) {
    await wait(2000);
    let i;
    try { i = await info(); } catch (e) { continue; }
    if (i.build === build && i.ota !== "testing") return `✓ Actualizada (programa ${build}).`;
    if (i.build === before.build && i.up * 1000 < Date.now() - start) throw new Error("El programa nuevo no ha funcionado: la placa ha vuelto sola al de antes.");
  }
  throw new Error("La placa no responde. Mira si sigue en la misma Wi-Fi.");
}
$("ota").onsubmit = async e => {
  e.preventDefault();
  const say = t => { $("otast").textContent = t; };
  $("otago").disabled = true; $("otabar").hidden = false; $("otabar").value = 0;
  say("Preparando…");
  try { say(await update($("otafile").files[0], $("otapass").value, say)); mark(null); }
  catch (err) { say("✗ " + (err instanceof TypeError ? "Sin conexión con la placa" : err.message)); }
  $("otago").disabled = false; $("otabar").hidden = true;
};
info().then(i => {
  $("info").textContent = `Placa ${i.id} · ${i.ip} · ${i.strips} tiras · ${i.zones} zonas` + (i.mic ? " · con micrófono" : "") + (i.build ? ` · programa ${i.build}` : "");
  $("otaoff").hidden = i.ota !== "off"; $("ota").hidden = i.ota === "off";
  $("level").value = i.level; $("flash").value = i.flash;
}).catch(() => { $("info").textContent = $("st").textContent = "✗ sin conexión con la placa"; });
</script></body></html>
)HTML";
