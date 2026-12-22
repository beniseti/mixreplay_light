// Página web de la placa (http://<IP de la placa>/): manda los mismos JSON que la app o el simulador.
// Sin archivos externos: tiene que funcionar también en la Wi-Fi propia, sin internet.
#pragma once

static const char WEB_PAGE[] = R"HTML(<!DOCTYPE html>
<html lang="es"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<link rel="icon" href="data:,">
<title>Luces</title>
<style>
body{font:16px sans-serif;max-width:640px;margin:0 auto;padding:12px;background:#111;color:#eee}
input,button,textarea{font:inherit;background:#222;color:#eee;border:1px solid #555;padding:8px;box-sizing:border-box}
.r{display:flex;gap:6px;margin:6px 0;align-items:center}
.r b{width:92px;flex:none}.r input{flex:1;min-width:0}
textarea{width:100%}
#st{position:sticky;top:0;background:#111;padding:8px 0}
</style></head><body>
<h2>Luces</h2>
<div id="info">…</div>
<div id="st">&nbsp;</div>
<div class="r"><b>BPM</b><input id="bpm" type="number" value="128"></div>
<div class="r"><b>Zonas</b><input id="zones" placeholder="todas · odd · even · strip:1 · section:2 · 1,5,9"></div>
<div class="r"><b>Intensidad</b><input id="level" type="range" min="0" max="100" value="100"></div>
<div class="r"><b>Destellos</b><input id="flash" type="range" min="0" max="100" value="100"></div>
<div class="r"><b>Micrófono</b><button data-mic="on">on</button><button data-mic="off">off</button><button data-mic="auto">auto</button></div>
<h3>Efectos</h3>
<div id="fx"></div>
<h3>JSON</h3>
<textarea id="raw" rows="3">{"fx":"flash","color":"rojo","dur_ms":500}</textarea>
<button id="send">Enviar</button>
<script>
const $ = id => document.getElementById(id);
// [efecto, parámetros, ¿va al BPM?]
const FX = [
  ["off", "", 0],
  ["color", "color=azul", 0],
  ["pulse", "color=morado strips_pct=100", 1],
  ["breathe", "color=azul period_ms=4000", 0],
  ["alternate", "color=morado color2=azul split=zones", 1],
  ["chase", "color=naranja beats=1 scope=room", 1],
  ["wave", "color=azul color2=morado beats=4", 1],
  ["twinkle", "color=azul color2=morado density=0.15", 1],
  ["jump", "color=cian left=3 right=4 size=2 space=4", 1],
  ["flash", "color=blanco dur_ms=200", 0],
  ["strobe", "dur_ms=1000 hz=12", 0],
  ["rainbow", "dur_ms=4000", 0],
  ["prebuild", "color=azul dur_ms=8000", 0],
  ["build", "color=blanco dur_ms=8000", 1],
  ["build_light", "color=azul dur_ms=8000", 1],
  ["follow", "color=blanco dur_ms=4000 beats=2 accel_beats=3 end_beats=0.5 strobe_beats=1", 1],
  ["identify", "", 0],
  ["last", "", 0]];
async function post(text) {
  try {
    const r = await fetch("/send", {method: "POST", headers: {"Content-Type": "application/json"}, body: text});
    $("st").textContent = (r.ok ? "✓ " : "✗ " + await r.text() + " ") + text;
  } catch (e) { $("st").textContent = "✗ sin conexión con la placa"; }
}
function params(text) {
  const out = {};
  text.split(/\s+/).forEach(p => {
    const i = p.indexOf("="); if (i < 1) return;
    const v = p.slice(i + 1);
    out[p.slice(0, i)] = v !== "" && !isNaN(v) ? Number(v) : v;
  });
  return out;
}
FX.forEach(([fx, def, beat]) => {
  const row = document.createElement("div"); row.className = "r";
  row.innerHTML = "<b></b><input><button>Enviar</button>";
  row.children[0].textContent = fx;
  row.children[1].value = def;
  row.children[2].onclick = () => {
    const c = {fx};
    if (beat) c.bpm = Number($("bpm").value) || 128;
    if ($("zones").value.trim()) c.zones = $("zones").value.trim();
    post(JSON.stringify(Object.assign(c, params(row.children[1].value))));
  };
  $("fx").appendChild(row);
});
$("level").onchange = $("flash").onchange = () =>
  post(JSON.stringify({fx: "brightness", level: +$("level").value, flash: +$("flash").value}));
document.querySelectorAll("[data-mic]").forEach(b => b.onclick = () => post(JSON.stringify({fx: "mic", mode: b.dataset.mic})));
$("send").onclick = () => post($("raw").value);
fetch("/info").then(r => r.json()).then(i => {
  $("info").textContent = `Placa ${i.id} · ${i.ip} · ${i.strips} tiras · ${i.zones} zonas` + (i.mic ? " · con micrófono" : "");
  $("level").value = i.level; $("flash").value = i.flash;
}).catch(() => { $("info").textContent = "Sin conexión con la placa"; });
</script></body></html>
)HTML";
