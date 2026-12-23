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
  ["roll", "Redoble", "91919999", "dur_ms=4000 levels=11222244", 1, 1, 0]];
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
fetch("/info").then(r => r.json()).then(i => {
  $("info").textContent = `Placa ${i.id} · ${i.ip} · ${i.strips} tiras · ${i.zones} zonas` + (i.mic ? " · con micrófono" : "");
  $("level").value = i.level; $("flash").value = i.flash;
}).catch(() => { $("info").textContent = $("st").textContent = "✗ sin conexión con la placa"; });
</script></body></html>
)HTML";
