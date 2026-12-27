// Color de cada LED en cada fotograma (build/leds.bin), con el mismo código que la escena 3D de la web y las placas.
import { readFileSync, writeFileSync } from "node:fs";
import { LightFx } from "../../../../src/rkbx_lights/web/fx.js";
// El strobe empieza 8 ms antes: si cambia justo en un fotograma, el redondeo lo deja unas veces más largo y otras más corto.
const B = new URL("./build/", import.meta.url), mix = JSON.parse(readFileSync(new URL("mix.json", B))), info = JSON.parse(readFileSync(new URL("info.json", B)));
const FPS = 30, W = 7.9, D = 12.4, fx = new LightFx(), n = Math.round(mix.bars * 240 / mix.bpm * FPS), LED = 48, S = info.strips;
fx.setLayout(S.map((s) => ({ leds: LED, segments: 1, len: s.len / W, angle: 0, shape: s.x[2] ? "vline" : "line", x: (s.a[0] + s.x[0] * s.len / 2 + W / 2) / W, y: s.a[1] / D, z: s.a[2] / W })), D / W);
const out = new Uint8Array(n * S.length * LED * 3); let i = 0;
for (let f = 0; f < n; f++) { const t = f / FPS; while (i < mix.cmds.length && mix.cmds[i].t <= t + 1e-6) { fx.apply(mix.cmds[i], 1e6 + mix.cmds[i].t * 1000 - (mix.cmds[i].fx === "strobe" ? 8 : 0)); i++; } fx.forEachLed(1e6 + t * 1000, (s, l, z, c) => { const o = ((f * S.length + s) * LED + l) * 3; for (let k = 0; k < 3; k++) out[o + k] = Math.max(0, Math.min(255, c[k])); }); }
writeFileSync(new URL("leds.bin", B), out); console.log(n, "fotogramas,", S.length, "tiras");
