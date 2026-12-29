// Mixlight — escena 3D del escenario (Three.js r170, MIT, en ../static/vendor/three/).
//
// API pública (la usan escenario.html y, más adelante, la vista previa de una canción):
//
//   import { createStage } from "./stage3d.js";
//   const stage = createStage(container, layout, opts);
//
//   container  elemento donde se crea el <canvas> (o un <canvas> ya hecho, se usa su padre).
//   layout     el JSON de `lights.layout` (strips, stage, controllers, objects; ver layout.js).
//              En modo editor la escena lo MODIFICA en el sitio al arrastrar o girar.
//   opts = {
//     view: "3d" | "top",            vista inicial (3D con OrbitControls o desde arriba)
//     editable: false,               elegir / arrastrar / girar (Ctrl+rueda) tiras, placas y objetos
//     showBoards: true,              placas ESP32 con su cable hasta cada tira
//     labels: true,                  nombres («Tira 1», «Placa 1»…)
//     text: {strip: n => "Tira n", booth: "Cabina DJ", speaker: "Altavoz",
//            asDj: "Ver como DJ", asCrowd: "Ver como espectador", exitPov: "Salir de esta vista"},   textos (idioma)
//     onSelect(selection, focus),    cambia la selección: selection = [["strip", i] | ["board", i] | ["object", i]]
//     onChange(layout, final, lift), se ha movido algo (final = al soltar / al girar; lift = subiendo o bajando)
//     liftObjects: true,             Mayús + arrastrar sube también placas, cabina, altavoces y decorado (no solo tiras)
//   }
//
// Devuelve:
//   setLayout(layout)       nuevo montaje (redibuja; los efectos en marcha siguen si no cambian las zonas)
//   applyCommand(cmd, now)  aplica un comando de luces (mismo JSON que el ESP32) con fx.js
//   setColors(fn | null)    colores fijos: fn(strip, led, zone) → [r,g,b] 0..255 (null = los efectos)
//   setView("3d" | "top")   cambia de vista;  zoomBy(f), fit(), zoom (getter: 1 = la sala entera)
//   setPov("dj" | "crowd" | null)   desde los ojos del DJ o de un espectador: posición fija, arrastrar
//                           gira la mirada (también con los botones que flotan en la escena)
//   select(selection, focus), selection(), focus()
//   rotateSelection(deg)    gira lo elegido (tiras, cabina, altavoces)
//   snapshot(w, h)          foto de la sala en 3D (un <canvas>), sin rótulos ni placas
//   film()                  cámara de cine para hacer un vídeo: mientras dura, la escena no se dibuja sola →
//                           {size(w, h), frame(now, shot, p) → <canvas>, end()}; shot = "room" | "crowd" | "dj",
//                           p = 0..1 a lo largo del vídeo (la cámara se mueve un poco)
//   resize()                recalcular el tamaño (también se hace solo con ResizeObserver)
//   fx                      el LightFx interno (estado de los efectos)
//   dispose()               libera WebGL y quita los eventos
//
// Coordenadas: metros. X = ancho de la sala (izquierda → derecha), Z = fondo (como la «y» de la
// planta: hacia abajo en la vista desde arriba), Y = altura. La geometría de cada tira sale de fx.js
// (la misma que layout.py y el firmware), con la altura `z` y la forma `vline` (vertical).

import * as THREE from "three";
import { OrbitControls } from "./vendor/three/OrbitControls.js";
import { LightFx, commandFromConfig, stageSize, partColor, zigzagPieces } from "./fx.js";
import { BOARD_COLORS, BOARD_W_M, BOARD_H_M, boardPos, boardHeight, objectSize, stripPoint, stripHeight, ledT, pieces, textShape, MAX_HEIGHT_M } from "./layout.js";
import { contactShadow, groundTexture, horizon, isFixed, isOutdoor, isScenery, outdoorGroup, sceneryGroup } from "./scenery.js";
import { HD } from "./detail.js";
import { boardName } from "./i18n.js";

const AMBER = 0xf0632f;
const GEAR = HD ? await import("./gear-hd.js") : null;      // en el móvil no se descarga

function glowTexture() {
  const c = document.createElement("canvas");
  c.width = c.height = 64;
  const g = c.getContext("2d"), grd = g.createRadialGradient(32, 32, 0, 32, 32, 32);
  grd.addColorStop(0, "rgba(255,255,255,1)");
  grd.addColorStop(0.18, "rgba(255,255,255,0.85)");
  grd.addColorStop(0.45, "rgba(255,255,255,0.25)");
  grd.addColorStop(1, "rgba(255,255,255,0)");
  g.fillStyle = grd;
  g.fillRect(0, 0, 64, 64);
  const t = new THREE.CanvasTexture(c);
  t.colorSpace = THREE.SRGBColorSpace;
  return t;
}

function textSprite(text, color = "#EDEDEF", px = 30) {
  const c = document.createElement("canvas"), g = c.getContext("2d");
  g.font = `600 ${px}px Archivo, "Segoe UI", system-ui, sans-serif`;
  const w = Math.ceil(g.measureText(text).width) + 16;
  c.width = w; c.height = px + 14;
  g.font = `600 ${px}px Archivo, "Segoe UI", system-ui, sans-serif`;
  g.fillStyle = "rgba(10,7,5,0.72)";
  g.fillRect(0, 0, c.width, c.height);
  g.fillStyle = color;
  g.textBaseline = "middle";
  g.fillText(text, 8, c.height / 2 + 1);
  const tex = new THREE.CanvasTexture(c);
  tex.colorSpace = THREE.SRGBColorSpace;
  const sp = new THREE.Sprite(new THREE.SpriteMaterial({ map: tex, depthTest: false, transparent: true }));
  const h = 0.16;
  sp.scale.set(h * c.width / c.height, h, 1);
  sp.renderOrder = 10;
  return sp;
}

export function createStage(target, layout, opts = {}) {
  const container = target instanceof HTMLCanvasElement ? target.parentElement : target;
  const o = { view: "3d", editable: false, showBoards: true, labels: true, ...opts };
  const text = { strip: (n) => `Tira ${n}`, booth: "Cabina DJ", speaker: "Altavoz",
                 asDj: "Ver como DJ", asCrowd: "Ver como espectador", exitPov: "Salir de esta vista", ...(opts.text || {}) };
  let L = layout;
  let colorFn = null;
  const fx = new LightFx();
  const sel = { strip: new Set(), board: new Set(), object: new Set() };
  let focus = ["strip", 0];

  // --- renderizador, escena, cámaras ------------------------------------------------------------
  const renderer = new THREE.WebGLRenderer({ antialias: true, canvas: target instanceof HTMLCanvasElement ? target : undefined });
  renderer.setPixelRatio(Math.min(2, window.devicePixelRatio || 1));
  renderer.setClearColor(0x050407, 1);
  const canvas = renderer.domElement;
  if (!(target instanceof HTMLCanvasElement)) container.appendChild(canvas);
  canvas.style.display = "block";
  canvas.style.width = "100%";
  canvas.style.height = "100%";
  canvas.style.touchAction = "none";
  const scene = new THREE.Scene();
  scene.fog = new THREE.Fog(0x050407, 12, 45);   // humo de club: lo lejano se pierde
  const persp = new THREE.PerspectiveCamera(45, 1, 0.05, 200);
  const ortho = new THREE.OrthographicCamera(-1, 1, 1, -1, -50, 100);
  let camera = persp;
  let pov = null, yaw = 0, pitch = 0;      // vista desde los ojos del DJ ("dj") o de un espectador ("crowd")
  let controls = null;
  const glow = glowTexture();

  const roomGroup = new THREE.Group(), stripGroup = new THREE.Group(), itemGroup = new THREE.Group();
  scene.add(roomGroup, stripGroup, itemGroup);

  // Sombras: una luz fija y suave (la luna al aire libre, un foco alto en la sala) que proyecta la
  // cabina, los altavoces y el decorado. Las tiras solo tiñen. El mapa de sombras se calcula al
  // construir la escena, no en cada fotograma. Lambert divide por π: de ahí el factor.
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  renderer.shadowMap.autoUpdate = false;
  const ambient = new THREE.AmbientLight(0xffffff, 1), key = new THREE.DirectionalLight(0xffffff, 1);
  key.castShadow = true;
  key.shadow.mapSize.set(2048, 2048);
  key.shadow.bias = -0.001; key.shadow.normalBias = 0.08;
  scene.add(ambient, key, key.target);
  function placeLight() {
    const [W, D] = stageSize(L), out = outdoor(), R = Math.hypot(W, D) / 2 + 2, c = key.shadow.camera;
    ambient.intensity = (out ? 0.62 : 0.5) * Math.PI;
    key.intensity = (out ? 0.95 : 1.9) * Math.PI;
    key.color.set(out ? 0xcfdcff : 0xffffff);
    const dir = out ? new THREE.Vector3(-0.42, 0.75, -0.5) : new THREE.Vector3(-0.38, 1, 0.42);
    key.target.position.set(W / 2, 0, D / 2);
    key.position.copy(dir.normalize().multiplyScalar(R + 12)).add(key.target.position);
    c.left = c.bottom = -R; c.right = c.top = R; c.near = 0.5; c.far = 2 * R + 24;
    c.updateProjectionMatrix();
    renderer.shadowMap.needsUpdate = true;
  }

  // LEDs: núcleo pequeño + halo grande aditivo (se ve bien a oscuras).
  let leds = [];            // {strip, led, pos: Vector3}
  let corePts = null, haloPts = null;
  const coreMat = new THREE.PointsMaterial({ size: 0.08, map: glow, vertexColors: true, transparent: true,
                                             depthWrite: false, blending: THREE.AdditiveBlending });
  const haloMat = new THREE.PointsMaterial({ size: 0.75, map: glow, vertexColors: true, transparent: true,
                                             depthWrite: false, blending: THREE.AdditiveBlending, opacity: 0.9 });
  let floorMat = null;
  const spillMats = [];                    // suelo y paredes que se tiñen con la luz de las tiras
  const itemSpill = [];                    // lo mismo en el decorado (árboles, plantas altas…)
  const spill = new THREE.Color();
  const outdoor = () => !!L.stage && isOutdoor(L.stage.look);
  // Lo que se mueve solo: nieve, murciélagos, fantasmas y la gente que baila.
  let roomTicks = [], itemTicks = [];
  const ticksOf = (g) => { const out = []; g.traverse((m) => { if (m.userData.tick) out.push(m.userData.tick); }); return out; };

  function disposeGroup(g) {
    g.traverse(obj => {
      if (obj.geometry) obj.geometry.dispose();
      if (obj.material) {
        (Array.isArray(obj.material) ? obj.material : [obj.material]).forEach(m => {
          if (m.map && m.map !== glow && !m.map.userData.shared) m.map.dispose();
          if (m !== coreMat && m !== haloMat) m.dispose();
        });
      }
    });
    g.clear();
  }

  // --- construcción ------------------------------------------------------------------------------
  // Aspecto de club (pedido del usuario): sala a oscuras con paredes negras, suelo mate (sin reflejo,
  // decisión del usuario, 20 dic 2026), la luz de las tiras tiñendo suelo y paredes, y un truss de focos arriba.
  function floorTexture() {
    const c = document.createElement("canvas"); c.width = c.height = 256;
    const g = c.getContext("2d");
    g.fillStyle = "#0b0a0d"; g.fillRect(0, 0, 256, 256);
    for (let i = 0; i < 4; i++) for (let j = 0; j < 4; j++) {          // baldosas negras pulidas
      g.fillStyle = (i + j) % 2 ? "#0e0d11" : "#0a090c"; g.fillRect(i * 64 + 1, j * 64 + 1, 62, 62);
    }
    const t = new THREE.CanvasTexture(c); t.wrapS = t.wrapT = THREE.RepeatWrapping; t.colorSpace = THREE.SRGBColorSpace;
    return t;
  }
  function wallTexture() {
    const c = document.createElement("canvas"); c.width = 256; c.height = 128;
    const g = c.getContext("2d");
    g.fillStyle = "#08070a"; g.fillRect(0, 0, 256, 128);
    for (let i = 0; i < 8; i++) {                                     // paneles acústicos
      g.fillStyle = i % 2 ? "#0c0b0f" : "#0a090d"; g.fillRect(i * 32 + 2, 4, 28, 120);
    }
    const t = new THREE.CanvasTexture(c); t.wrapS = t.wrapT = THREE.RepeatWrapping; t.colorSpace = THREE.SRGBColorSpace;
    return t;
  }
  // Desde arriba, la cámara está tan lejos que el color del horizonte lo teñiría todo.
  const tintFog = (view = filming ? "3d" : o.view) => {
    const top = view === "top", far = Math.max(1, Math.max(...stageSize(L)) / 14);
    horizon(top ? "" : L.stage && L.stage.look, scene.fog.color);
    scene.fog.near = top ? 1000 : 12 * far; scene.fog.far = top ? 2000 : 45 * far;      // desde arriba la cámara está a 40 m: sin humo, o no se vería la sala
  };
  function buildRoom() {
    disposeGroup(roomGroup);
    spillMats.length = 0;
    const [W, D] = stageSize(L);
    const out = outdoor();
    tintFog();
    const ft = out ? groundTexture(L.stage.look) : floorTexture(); ft.repeat.set(W / (out ? 3 : 1.2), D / (out ? 3 : 1.2));
    floorMat = new THREE.MeshLambertMaterial({ color: 0xffffff, map: ft });
    spillMats.push(floorMat);
    const floor = new THREE.Mesh(new THREE.PlaneGeometry(W, D), floorMat);
    floor.rotation.x = -Math.PI / 2; floor.receiveShadow = true;
    floor.position.set(W / 2, 0, D / 2);
    roomGroup.add(floor);
    const edge = new THREE.BufferGeometry().setFromPoints([0, 0, W, 0, W, D, 0, D, 0, 0].reduce((a, v, i, arr) =>
      (i % 2 ? a : a.concat(new THREE.Vector3(arr[i], 0.002, arr[i + 1]))), []));
    const edgeLine = new THREE.Line(edge, new THREE.LineBasicMaterial({ color: 0x2a2a30 }));
    edgeLine.name = "edge";
    roomGroup.add(edgeLine);
    // paredes negras (fondo y laterales) con paneles; la de delante queda abierta para la cámara
    const wallH = Math.max(2.4, Number(L.stage && L.stage.height_m) || 3.2), walls = new THREE.Group();
    walls.name = "walls";
    const wallPlane = (w, x, z, ry, parent = walls) => {
      const t = wallTexture(); t.repeat.set(w / 2, Math.max(1, Math.round(wallH / 3.2)));
      const m = new THREE.MeshLambertMaterial({ color: 0xffffff, map: t, side: THREE.DoubleSide });
      spillMats.push(m);
      const mesh = new THREE.Mesh(new THREE.PlaneGeometry(w, wallH), m);
      mesh.receiveShadow = true;
      mesh.position.set(x, wallH / 2, z); mesh.rotation.y = ry; parent.add(mesh);
    };
    const front = new THREE.Group();                 // la de delante solo se ve desde dentro de la sala
    front.name = "front"; front.visible = !!pov;
    roomGroup.add(front);
    if (out) {
      const gt = groundTexture(L.stage.look); gt.repeat.set(80, 80);
      const gm = new THREE.MeshLambertMaterial({ color: 0xffffff, map: gt });
      spillMats.push(gm);
      const ground = new THREE.Mesh(new THREE.PlaneGeometry(240, 240), gm);
      ground.receiveShadow = true;
      ground.rotation.x = -Math.PI / 2; ground.position.set(W / 2, -0.02, D / 2);
      walls.add(ground, outdoorGroup(W, D, (m) => spillMats.push(m), L.stage.look));
    } else {
    wallPlane(W, W / 2, 0, 0);
    wallPlane(D, 0, D / 2, Math.PI / 2);
    wallPlane(D, W, D / 2, -Math.PI / 2);
    wallPlane(W, W / 2, D, Math.PI, front);
    // truss de focos colgado del techo, a lo ancho, con unos focos PAR apagados (no en una habitación)
    if (L.stage.look !== "room" && GEAR) walls.add(GEAR.rig(W, D, wallH, (m) => spillMats.push(m)));
    else if (L.stage.look !== "room") {
    const trussMat = new THREE.MeshBasicMaterial({ color: 0x3a3a42 });
    const parMat = new THREE.MeshBasicMaterial({ color: 0x15151a });
    const lensMat = new THREE.MeshBasicMaterial({ color: 0x2a2620 });
    for (const z of [D * 0.3, D * 0.7]) {
      for (const dy of [0, 0.25]) {
        const bar = new THREE.Mesh(new THREE.CylinderGeometry(0.025, 0.025, W * 0.9, 6), trussMat);
        bar.rotation.z = Math.PI / 2; bar.position.set(W / 2, wallH - 0.2 - dy, z); walls.add(bar);
      }
      const n = Math.max(2, Math.round(W / 1.2));
      for (let k = 0; k < n; k++) {
        const x = W * 0.05 + (W * 0.9) * (k + 0.5) / n;
        const can = new THREE.Mesh(new THREE.CylinderGeometry(0.09, 0.11, 0.25, 12), parMat);
        can.position.set(x, wallH - 0.62, z); can.rotation.x = 0.5; walls.add(can);
        const lens = new THREE.Mesh(new THREE.CircleGeometry(0.085, 16), lensMat);
        lens.position.set(x, wallH - 0.73, z + 0.07); lens.rotation.x = Math.PI / 2 + 0.5; walls.add(lens);
      }
    }
    }
    }
    walls.visible = o.view !== "top";
    roomGroup.add(walls);
    // cuadrícula de 1 m solo en la vista desde arriba (para colocar las cosas)
    const pts = [];
    for (let x = 1; x < W; x++) pts.push(x, 0.001, 0, x, 0.001, D);
    for (let z = 1; z < D; z++) pts.push(0, 0.001, z, W, 0.001, z);
    const grid = new THREE.BufferGeometry();
    grid.setAttribute("position", new THREE.Float32BufferAttribute(pts, 3));
    const gridLines = new THREE.LineSegments(grid, new THREE.LineBasicMaterial({ color: 0x26262b, transparent: true, opacity: 0.8 }));
    gridLines.name = "grid";
    gridLines.visible = o.view === "top";
    roomGroup.add(gridLines);
    roomTicks = ticksOf(roomGroup);
  }

  function stripSamples(s) {
    const n = s.shape === "line" || s.shape === "vline" ? 2 : s.shape === "corner" ? 3
      : s.shape === "zigzag" ? 1 + 12 * zigzagPieces((Number(s.length_cm) || 60) / 100) : 64;
    if (s.shape === "corner") {
      const sp = Math.max(0.05, Math.min(0.95, Number(s.split ?? 0.5)));
      return [0, s.reverse ? 1 - sp : sp, 1];
    }
    if (s.shape === "rect") {
      const k = Math.max(0.1, Math.min(10, Number(s.ratio ?? 2))), w = k / (2 * (k + 1)), h = 1 / (2 * (k + 1));
      const ts = [0, w, w + h, 2 * w + h, 1];
      return s.reverse ? ts.map(x => 1 - x).reverse() : ts;
    }
    return Array.from({ length: n }, (_, i) => i / (n - 1));
  }
  const point3 = (s, t, st) => { const [x, y] = stripPoint(s, t, st); return new THREE.Vector3(x, stripHeight(s, t), y); };

  let faces = [];                          // difusores de las letras: se pintan en cada fotograma
  // Letras impresas: caja negra con el contorno de Archivo Black, puentes que las unen y difusor blanco
  // delante, que se tiñe con la luz de los píxeles de su letra. first = primer píxel de la tira en `leds`.
  const LETTER_DEPTH = 0.029, BRIDGE_Y = [0.016, 0.084], BRIDGE = 0.008;      // letras_led_v7
  function textGroup(s, tx, st, chosen, first) {
    const g = new THREE.Group(), black = new THREE.MeshLambertMaterial({ color: chosen ? AMBER : 0x1b1b20 });
    g.position.set(s.x * st[0], Number(s.z) || 0, s.y * st[1]);
    g.rotation.y = -(Number(s.angle) || 0) * Math.PI / 180;
    for (const ch of tx.chars) {
      const path = new THREE.ShapePath();
      for (const pts of ch.outline) {
        path.moveTo(...pts[0]);
        for (const p of pts.slice(1)) path.lineTo(...p);
      }
      const shapes = path.toShapes();
      const box = new THREE.Mesh(new THREE.ExtrudeGeometry(shapes, { depth: LETTER_DEPTH, bevelEnabled: false }), black);
      box.position.set(ch.u0, 0, -LETTER_DEPTH / 2);
      const face = new THREE.Mesh(new THREE.ShapeGeometry(shapes), new THREE.MeshBasicMaterial({ vertexColors: true }));
      face.position.set(ch.u0, 0, LETTER_DEPTH / 2 + 0.001);
      // cada vértice del difusor: cuánto le llega de cada píxel de la letra (más cerca, más)
      const pos = face.geometry.attributes.position, near = [];
      for (let v = 0; v < pos.count; v++) {
        const w = [];
        for (let i = ch.a; i < ch.b; i++) w.push(1 / (Math.hypot(tx.leds[i][0] - ch.u0 - pos.getX(v), tx.leds[i][1] - pos.getY(v)) ** 2 + 1e-4));
        const sum = w.reduce((a, b) => a + b, 0) || 1;
        near.push(w.map((x) => x / sum));
      }
      face.geometry.setAttribute("color", new THREE.BufferAttribute(new Float32Array(pos.count * 3), 3));
      faces.push({ color: face.geometry.attributes.color, near,
                   leds: near.length ? near[0].map((_, j) => first + (s.reverse ? s.leds - 1 - (ch.a + j) : ch.a + j)) : [] });
      g.add(box, face);
      // los puentes que la unen con la anterior, por detrás (el cable va dentro)
      const prev = tx.chars[tx.chars.indexOf(ch) - 1];
      if (prev) BRIDGE_Y.forEach((y, k) => {
        const a = prev.bridge[k]?.[1], b = ch.bridge[k]?.[0];
        if (a == null || b == null || b - a > 0.079) return;
        const bar = new THREE.Mesh(new THREE.BoxGeometry(b - a + 0.004, BRIDGE, BRIDGE), black);
        bar.position.set((a + b) / 2, y, -LETTER_DEPTH / 2 + 0.006);
        g.add(bar);
      });
    }
    g.updateMatrixWorld(true);
    return g;
  }

  function buildStrips() {
    faces = [];
    disposeGroup(stripGroup);
    disposeGroup(itemGroup);
    itemSpill.length = 0;
    const st = stageSize(L);
    leds = [];
    let zone = 1;
    L.strips.forEach((s, si) => {
      const chosen = sel.strip.has(si);
      // cuerpo de la tira (perfil de aluminio): un tubo fino que sigue la forma en cada parte; entre
      // partes, el cable (pedido del usuario: las partes van separadas por un cable de largo gap_cm)
      const base = stripSamples(s);
      // texto LED: las letras de caja que se imprimen, de pie sobre su altura z
      const tx = s.shape === "text" ? textShape(s) : null;
      const txG = tx && textGroup(s, tx, st, chosen, leds.length);
      if (tx) { txG.userData.text = si; stripGroup.add(txG); }
      for (const pc of tx ? [] : pieces(s)) {
        const ts = [pc.t0, ...base.filter(t => t > pc.t0 + 1e-6 && t < pc.t1 - 1e-6), pc.t1];
        const path = ts.map(t => point3(s, t, st));
        const curve = new THREE.CurvePath();
        for (let k = 0; k + 1 < path.length; k++) if (path[k].distanceTo(path[k + 1]) > 1e-6) curve.add(new THREE.LineCurve3(path[k], path[k + 1]));
        if (!curve.curves.length) continue;
        const cable = pc.kind === "cable";
        const radius = cable ? (chosen ? 0.012 : 0.009) : (chosen ? 0.03 : 0.018);
        const color = cable ? (chosen ? AMBER : 0x6b5a48) : (chosen ? AMBER : 0x2b2119);
        const tube = new THREE.Mesh(new THREE.TubeGeometry(curve, Math.max(2, path.length * 3), radius, 6, false),
                                    new THREE.MeshBasicMaterial({ color, transparent: chosen, opacity: chosen ? 0.55 : 1 }));
        stripGroup.add(tube);
      }
      // flecha en la entrada del cable de datos
      const a = point3(s, 0, st), b = point3(s, 0.03, st), dir = b.clone().sub(a);
      if (dir.lengthSq() > 1e-10) {
        const cone = new THREE.Mesh(new THREE.ConeGeometry(0.05, 0.14, 12), new THREE.MeshBasicMaterial({ color: 0xffe7c2 }));
        cone.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), dir.normalize());
        cone.position.copy(a);
        if (tx) cone.scale.setScalar(0.35);
        cone.userData.arrow = true;                    // la flecha del cable de datos: es del editor
        stripGroup.add(cone);
      }
      for (let i = 0; i < s.leds; i++) {
        const t = ledT(s, i + 0.5);
        let z = zone;
        for (let c = 0; c < s.segments; c++) if (i >= Math.floor(c * s.leds / s.segments)) z = zone + c;
        leds.push({ strip: si, led: i, zone: z, pos: tx ? txG.localToWorld(new THREE.Vector3(...tx.leds[s.reverse ? s.leds - 1 - i : i], 0.01)) : point3(s, t, st), text: tx ? 0.3 * tx.chars.length / s.leds : 0 });
      }
      zone += s.segments;
      if (o.labels) {
        const mid = point3(s, 0.5, st);
        const lab = textSprite(text.strip(si + 1), chosen ? "#F0632F" : "#EDEDEF");
        const vert = s.shape === "vline" || s.shape === "text";
        lab.position.set(mid.x, (vert ? (tx ? (Number(s.z) || 0) + 0.16 : stripHeight(s, 1)) + 0.22 : mid.y + 0.06), mid.z + (vert ? 0.3 : 0.24));
        stripGroup.add(lab);
      }
    });
    // cuántas luces caen en el mismo punto vistas desde arriba (tiras verticales): ver paint()
    const plan = new Map(), spot = (l) => `${l.strip}|${Math.round(l.pos.x * 20)}|${Math.round(l.pos.z * 20)}`;
    leds.forEach((l) => plan.set(spot(l), (plan.get(spot(l)) || 0) + 1));
    leds.forEach((l) => { l.stack = plan.get(spot(l)); });
    const n = leds.length;
    const pos = new Float32Array(n * 3);
    leds.forEach((l, k) => { pos[k * 3] = l.pos.x; pos[k * 3 + 1] = l.pos.y + 0.01; pos[k * 3 + 2] = l.pos.z; });
    const g1 = new THREE.BufferGeometry(), g2 = new THREE.BufferGeometry();
    g1.setAttribute("position", new THREE.BufferAttribute(pos, 3));
    g2.setAttribute("position", new THREE.BufferAttribute(pos.slice(), 3));
    g1.setAttribute("color", new THREE.BufferAttribute(new Float32Array(n * 3), 3));
    g2.setAttribute("color", new THREE.BufferAttribute(new Float32Array(n * 3), 3));
    corePts = new THREE.Points(g1, coreMat);
    haloPts = new THREE.Points(g2, haloMat);
    corePts.renderOrder = 2; haloPts.renderOrder = 1;
    stripGroup.add(haloPts, corePts);

    // cabina DJ, altavoces y decorado (referencia)
    L.objects.forEach((ob, i) => {
      if (isScenery(ob)) {
        const g = sceneryGroup(ob, i, L.objects, st, sel.object.has(i), (m) => itemSpill.push(m), L.stage && L.stage.look);
        g.position.set(ob.x * st[0], Number(ob.z) || 0, ob.y * st[1]);
        g.rotation.y = -(Number(ob.angle) || 0) * Math.PI / 180;
        g.userData = { kind: "object", index: i, person: ob.kind === "person" };
        itemGroup.add(g);
        return;
      }
      const [w, d] = objectSize(ob), booth = ob.kind === "booth", h = Number(ob.height_m) || (booth ? 1.05 : 1.6);
      const grp = new THREE.Group();
      const chosen = sel.object.has(i);
      const box = new THREE.Mesh(new THREE.BoxGeometry(w, h, d), new THREE.MeshLambertMaterial({ color: booth ? 0x121216 : 0x0e0e11 }));
      box.position.y = h / 2;
      if (GEAR) grp.add((booth ? GEAR.booth : GEAR.speaker)(w, d, h, (m) => itemSpill.push(m))); else grp.add(box);
      const edges = new THREE.LineSegments(new THREE.EdgesGeometry(box.geometry), new THREE.LineBasicMaterial({ color: chosen ? AMBER : 0x34343c }));
      edges.position.y = h / 2;
      if (!GEAR || chosen) grp.add(edges); else edges.geometry.dispose();
      const top = (geo, color, x, y, z) => { const m = new THREE.Mesh(geo, color === AMBER ? new THREE.MeshBasicMaterial({ color }) : new THREE.MeshLambertMaterial({ color })); m.position.set(x, y, z); grp.add(m); return m; };
      if (GEAR) box.geometry.dispose();
      else if (booth) {
        // frontal con una línea de luz, dos reproductores y el mezclador encima, y un portátil
        top(new THREE.BoxGeometry(w * 0.98, 0.02, 0.01), AMBER, 0, h * 0.82, d / 2 + 0.006);
        const pw = Math.min(0.32, w * 0.24), pd = Math.min(0.4, d * 0.6), mw = Math.min(0.26, w * 0.16);
        // El portátil va al lado del reproductor si cabe; en mesas estrechas, en un soporte detrás del
        // mezclador, y los reproductores se arriman a él (así nada se mete en nada).
        const lw = 0.3, beside = w * 0.28 + pw / 2 + 0.05 + lw <= w / 2;
        const px = beside ? w * 0.28 : mw / 2 + 0.02 + pw / 2;
        for (const sx of [-1, 1]) {
          top(new THREE.BoxGeometry(pw, 0.08, pd), 0x1f1f25, sx * px, h + 0.04, 0);
          const jog = top(new THREE.CylinderGeometry(pw * 0.32, pw * 0.32, 0.012, 24), 0x3a3a44, sx * px, h + 0.085, pd * 0.12);
          jog.userData.jog = sx;
          top(new THREE.BoxGeometry(pw * 0.6, 0.004, pd * 0.18), 0x22404a, sx * px, h + 0.082, -pd * 0.3);
        }
        top(new THREE.BoxGeometry(mw, 0.07, pd * 0.9), 0x1a1a20, 0, h + 0.035, 0);
        const lx = beside ? px + pw / 2 + 0.05 + lw / 2 : 0, ly = h + (beside ? 0.01 : 0.19), lz = beside ? 0 : d / 2 - 0.13;
        if (!beside) for (const sx of [-1, 1]) top(new THREE.BoxGeometry(0.012, 0.18, 0.16), 0x2a2a30, sx * 0.13, h + 0.09, lz);
        top(new THREE.BoxGeometry(lw, 0.015, 0.2), 0x2a2a30, lx, ly, lz);                          // teclado (el DJ está en -Z)
        const lid = new THREE.Group();                                                             // tapa, abierta hacia el DJ
        const back = new THREE.Mesh(new THREE.BoxGeometry(lw, 0.2, 0.01), new THREE.MeshLambertMaterial({ color: 0x2a2a30 }));
        const scr = new THREE.Mesh(new THREE.PlaneGeometry(lw * 0.94, 0.18), new THREE.MeshBasicMaterial({ color: 0x24485a }));
        back.position.y = scr.position.y = 0.1; scr.position.z = -0.006; scr.rotation.y = Math.PI;
        lid.add(back, scr); lid.position.set(lx, ly + 0.005, lz + 0.1); lid.rotation.x = 0.25; grp.add(lid);
      } else {
        // caja alta con dos conos de graves, el agudo arriba y la rejilla
        const ring = (r, y) => {
          const m = new THREE.Mesh(new THREE.RingGeometry(r * 0.25, r, 32), new THREE.MeshBasicMaterial({ color: 0x24242b, side: THREE.DoubleSide }));
          m.position.set(0, y, d / 2 + 0.004); grp.add(m);
          const c = new THREE.Mesh(new THREE.CircleGeometry(r * 0.25, 16), new THREE.MeshBasicMaterial({ color: 0x3a3a44 }));
          c.position.set(0, y, d / 2 + 0.005); grp.add(c);
        };
        const r = Math.min(w, h) * 0.38;
        ring(r, h * 0.22); ring(r, h * 0.5); ring(r * 0.45, h * 0.82);
      }
      void top;
      grp.traverse((m) => { if (m.isMesh) m.castShadow = m.receiveShadow = true; });
      grp.add(contactShadow(w, d));
      grp.position.set(ob.x * st[0], Number(ob.z) || 0, ob.y * st[1]);
      grp.rotation.y = -(Number(ob.angle) || 0) * Math.PI / 180;
      grp.userData = { kind: "object", index: i };
      box.userData = { kind: "object", index: i };
      if (o.labels && booth) { const lab = textSprite(text.booth, "#8A8A93"); lab.position.set(0, h + 0.25, 0); grp.add(lab); }
      itemGroup.add(grp);
    });

    // placas ESP32 y su cable (discontinuo) hasta la entrada de datos de cada tira
    if (o.showBoards && L.strips.length) {             // sala vacía: tampoco hay placas a la vista
      L.controllers.forEach((c, i) => {
        const [bx, by] = boardPos(L, i), col = new THREE.Color(BOARD_COLORS[i % BOARD_COLORS.length]);
        const chosen = sel.board.has(i);
        const box = new THREE.Mesh(new THREE.BoxGeometry(BOARD_W_M, 0.035, BOARD_H_M), new THREE.MeshBasicMaterial({ color: col.clone().multiplyScalar(0.45) }));
        box.position.set(bx * st[0], 0.018 + boardHeight(L, i), by * st[1]);
        box.userData = { kind: "board", index: i };
        itemGroup.add(box);
        const e = new THREE.LineSegments(new THREE.EdgesGeometry(box.geometry), new THREE.LineBasicMaterial({ color: chosen ? AMBER : col }));
        e.position.copy(box.position);
        itemGroup.add(e);
        if (o.labels) { const lab = textSprite(boardName(c.name) || `${i + 1}`, BOARD_COLORS[i % BOARD_COLORS.length], 26); lab.position.set(box.position.x, box.position.y + 0.18, box.position.z); itemGroup.add(lab); }
        L.strips.forEach((s) => {
          if ((s.controller || 0) !== i) return;
          const g = new THREE.BufferGeometry().setFromPoints([new THREE.Vector3(box.position.x, box.position.y + 0.02, box.position.z), point3(s, 0, st)]);
          const line = new THREE.Line(g, new THREE.LineDashedMaterial({ color: col, dashSize: 0.08, gapSize: 0.06 }));
          line.computeLineDistances();
          itemGroup.add(line);
        });
      });
    }
    itemTicks = ticksOf(itemGroup);
    hideExtras();
    placeLight();
  }

  // Desde los ojos de alguien solo se ve la sala: fuera rótulos, placas y cables.
  let filming = false, filmPose = {};                  // film(): la escena solo se dibuja cuando se le pide
  // `eye` = la cámara de quien mira: la persona que está en ese sitio (el DJ, un espectador) no se dibuja.
  function hideExtras(hide = !!pov, eye = pov ? persp.position : null) {
    itemGroup.children.forEach((m) => {
      m.visible = !hide || m.userData.kind === "object";
      if (eye && m.userData.person && Math.abs(eye.y - EYE - m.position.y) < 1 && Math.hypot(eye.x - m.position.x, eye.z - m.position.z) < 0.7) m.visible = false;
    });
    for (const g of [stripGroup, itemGroup]) g.traverse((m) => { if (m.isSprite) m.visible = !hide; else if (m.userData.arrow) m.visible = !hide && !!o.editable; });
  }

  function setLayout(layout2) {
    L = layout2;
    const cmd = commandFromConfig(L);
    const old = fx.zones, oldShape = fx.owner.map(z => z.n).join(",");
    fx.setLayout(cmd.strips, cmd.aspect);
    if (fx.owner.map(z => z.n).join(",") === oldShape && old.length === fx.zones.length) fx.zones = old;
    buildRoom();
    buildStrips();
    if (pov === "dj" && !boothObj()) setPov(null); else if (pov) { placePov(); hideExtras(); }
    filmPose = {};
  }

  // --- vista --------------------------------------------------------------------------------------
  function size() { return [Math.max(1, container.clientWidth), Math.max(1, container.clientHeight)]; }
  function resize() {
    if (filming) return;
    const [w, h] = size();
    renderer.setSize(w, h, false);
    persp.aspect = w / h;
    persp.updateProjectionMatrix();
    frameOrtho(false);
  }
  let orthoBase = 1;          // media altura visible (m) con zoom 1
  function frameOrtho(reset) {
    const [W, D] = stageSize(L), [w, h] = size(), a = w / h, pad = 1.12;
    orthoBase = Math.max(D / 2, W / 2 / a) * pad;
    ortho.left = -orthoBase * a; ortho.right = orthoBase * a; ortho.top = orthoBase; ortho.bottom = -orthoBase;
    if (reset) { ortho.zoom = 1; ortho.position.set(W / 2, 40, D / 2); ortho.up.set(0, 0, -1); ortho.lookAt(W / 2, 0, D / 2); }
    ortho.updateProjectionMatrix();
  }
  function framePersp() {
    const [W, D] = stageSize(L), m = Math.max(W, D);
    persp.position.set(W / 2, m * 0.62 + 0.8, D + m * 0.62);
    persp.lookAt(W / 2, 0.3, D / 2);
  }
  function makeControls() {
    if (controls) controls.dispose();
    controls = new OrbitControls(camera, canvas);
    const [W, D] = stageSize(L);
    controls.target.set(W / 2, camera === ortho ? 0 : 0.3, D / 2);
    controls.enableDamping = true;
    controls.dampingFactor = 0.12;
    controls.zoomToCursor = true;
    if (camera === ortho) {
      controls.enableRotate = false;
      controls.mouseButtons = { LEFT: THREE.MOUSE.PAN, MIDDLE: THREE.MOUSE.PAN, RIGHT: THREE.MOUSE.PAN };
      controls.touches = { ONE: THREE.TOUCH.PAN, TWO: THREE.TOUCH.DOLLY_PAN };
      controls.screenSpacePanning = true;
      controls.minZoom = 0.2; controls.maxZoom = 6;
    } else {
      controls.maxPolarAngle = Math.PI * 0.495;
      controls.minDistance = 0.5; controls.maxDistance = 80;
    }
    controls.addEventListener("change", () => o.onZoom && o.onZoom(zoomLevel()));
    controls.update();
  }
  function setView(v) {
    leavePov();
    o.view = v === "top" ? "top" : "3d";
    camera = o.view === "top" ? ortho : persp;
    const walls = roomGroup.getObjectByName("walls");
    if (walls) walls.visible = o.view !== "top";
    const grid = roomGroup.getObjectByName("grid");
    if (grid) grid.visible = o.view === "top";
    tintFog();
    fit();
  }
  function fit() {
    leavePov();
    if (camera === ortho) frameOrtho(true); else framePersp();
    makeControls();
    o.onZoom && o.onZoom(1);
  }
  let perspBase = null;
  function zoomLevel() {
    if (camera === ortho) return ortho.zoom;
    if (!controls) return 1;
    const d = persp.position.distanceTo(controls.target);
    if (perspBase === null) perspBase = d;
    return perspBase / d;
  }
  function zoomBy(f) {
    if (pov) return;                                  // ni el DJ ni el espectador se mueven del sitio
    if (camera === ortho) { ortho.zoom = Math.max(0.2, Math.min(6, ortho.zoom * f)); ortho.updateProjectionMatrix(); }
    else { const v = persp.position.clone().sub(controls.target); v.multiplyScalar(1 / f); persp.position.copy(controls.target).add(v); }
    controls.update();
    o.onZoom && o.onZoom(zoomLevel());
  }

  // --- ver como DJ / como espectador ---------------------------------------------------------------
  // Posición fija a la altura de los ojos; arrastrar solo gira la mirada (decisión del usuario).
  const EYE = 1.7, POV_FOV = 70;
  const povBtn = {};
  let look = null;                                    // arrastre en marcha
  if (!document.getElementById("stagePovCss")) {
    const st = document.createElement("style");
    st.id = "stagePovCss";
    st.textContent = `.stage-pov { position: absolute; z-index: 4; left: 0; top: 0; padding: 6px 10px; font: 500 12.5px/1.2 Geist, "Segoe UI", system-ui, sans-serif;
      color: #EDEDEF; background: rgba(20,20,23,.88); border: 1px solid #3a3a42; border-radius: 8px; cursor: pointer; white-space: nowrap; }
      .stage-pov:hover { border-color: #F0632F; }
      .stage-pov:focus-visible { outline: 2px solid #F0632F; outline-offset: 2px; }
      .stage-pov[hidden] { display: none; }
      .stage-pov.exit { left: 50%; top: auto; bottom: 14px; transform: translateX(-50%); }`;
    document.head.appendChild(st);
  }
  for (const [key, label] of [["dj", text.asDj], ["crowd", text.asCrowd], ["exit", text.exitPov]]) {
    const b = document.createElement("button");
    b.type = "button"; b.className = "stage-pov" + (key === "exit" ? " exit" : ""); b.dataset.pov = key;
    b.textContent = label; b.hidden = true;
    b.addEventListener("click", () => setPov(key === "exit" ? null : key));
    container.appendChild(b);
    povBtn[key] = b;
  }
  function boothObj() { return (L.objects || []).find((x) => x.kind === "booth") || null; }
  function boothPose() {
    const ob = boothObj();
    if (!ob) return null;
    const [W, D] = stageSize(L), a = -(Number(ob.angle) || 0) * Math.PI / 180;
    return { x: ob.x * W, z: ob.y * D, y: Number(ob.z) || 0, d: objectSize(ob)[1], fx: Math.sin(a), fz: Math.cos(a) };   // f = hacia dónde mira
  }
  function crowdSpot() {
    const [W, D] = stageSize(L), b = boothPose();
    const c = L.stage && L.stage.crowd;                // el escenario puede decir dónde está la pista: {x, y} 0..1
    if (c) return { x: c.x * W, z: c.y * D, b };
    let x = W / 2, z = D / 2;
    if (b && Math.hypot(b.x - x, b.z - z) < b.d / 2 + 1.2) { x = b.x + b.fx * 2; z = b.z + b.fz * 2; }   // la cabina está en el centro
    return { x: clampIn(x, W), z: clampIn(z, D), b };
  }
  const clampIn = (v, max) => Math.max(Math.min(0.2, max / 2), Math.min(Math.max(max - 0.2, max / 2), v));
  function placePov() {                                // pone los ojos en su sitio (sin tocar la mirada)
    const [W, D] = stageSize(L);
    if (pov === "dj") {
      const b = boothPose(), back = b.d / 2 + 0.45;
      persp.position.set(clampIn(b.x - b.fx * back, W), EYE + b.y, clampIn(b.z - b.fz * back, D));
    } else { const c = crowdSpot(); persp.position.set(c.x, EYE, c.z); }
    persp.rotation.set(pitch, yaw, 0, "YXZ");
  }
  function setPov(kind) {
    if (kind === pov) return;
    if (!kind) { setView("3d"); return; }
    if (kind === "dj" && !boothObj()) return;
    if (camera === ortho) setView("3d");
    if (controls) { controls.dispose(); controls = null; }
    canvas.style.touchAction = "none";                // dispose() lo pone en «auto»: en el móvil, el dedo movería la página y no la cámara
    drag = down = look = null;
    pov = kind;
    container.classList.add("pov");                   // la página puede esconder lo suyo
    if (kind === "dj") { const b = boothPose(); yaw = Math.atan2(-b.fx, -b.fz); pitch = -0.12; }
    else {
      const c = crowdSpot();
      yaw = c.b ? Math.atan2(c.x - c.b.x, c.z - c.b.z) : 0;      // hacia la cabina; si no hay, la pared del fondo
      pitch = 0.02;
    }
    persp.fov = POV_FOV;
    persp.updateProjectionMatrix();
    placePov();
    roomGroup.getObjectByName("front").visible = true;
    hideExtras();
    canvas.style.cursor = "grab";
    povBtn.exit.hidden = false;
  }
  function leavePov() {
    container.classList.remove("pov");
    if (!pov) return;
    pov = null; look = null;
    persp.fov = 45;
    persp.up.set(0, 1, 0);
    persp.updateProjectionMatrix();
    const front = roomGroup.getObjectByName("front");
    if (front) front.visible = false;
    hideExtras();
    canvas.style.cursor = "";
    povBtn.exit.hidden = true;
  }
  function placeButtons() {                            // los botones siguen a su sitio de la sala
    const [w, h] = size();
    const b = boothPose(), c = crowdSpot(), boxes = [];
    for (const [key, p] of [["dj", b && new THREE.Vector3(b.x, b.y + 2, b.z)], ["crowd", new THREE.Vector3(c.x, EYE, c.z)]]) {
      const el = povBtn[key];
      let show = camera === persp && pov !== key && !!p;
      if (show) {
        p.project(persp);
        show = p.z < 1 && Math.abs(p.x) < 1 && Math.abs(p.y) < 1;
      }
      el.hidden = !show;
      if (!show) continue;
      const bw = el.offsetWidth, bh = el.offsetHeight;
      const x = Math.max(4, Math.min(w - bw - 4, (p.x + 1) / 2 * w - bw / 2));
      let y = Math.max(4, Math.min(h - bh - 4, (1 - p.y) / 2 * h - bh));
      for (const q of boxes) if (Math.abs(x - q.x) < (bw + q.bw) / 2 + 60 && Math.abs(y - q.y) < bh + 6) y = q.y + bh + 6;
      boxes.push({ x, y, bw });
      el.style.transform = `translate(${Math.round(x)}px, ${Math.round(y)}px)`;
    }
  }
  function onKey(ev) { if (pov && ev.key === "Escape") setPov(null); }
  window.addEventListener("keydown", onKey);

  // --- elegir, arrastrar, girar -----------------------------------------------------------------
  const ray = new THREE.Raycaster();
  ray.params.Line.threshold = 0.05;
  function ndc(ev) {
    const r = canvas.getBoundingClientRect();
    return new THREE.Vector2(((ev.clientX - r.left) / r.width) * 2 - 1, -((ev.clientY - r.top) / r.height) * 2 + 1);
  }
  function toScreen(v) {
    const r = canvas.getBoundingClientRect(), p = v.clone().project(camera);
    return [(p.x + 1) / 2 * r.width, (1 - p.y) / 2 * r.height];
  }
  function hitStrip(ev) {
    const r = canvas.getBoundingClientRect(), px = ev.clientX - r.left, py = ev.clientY - r.top, st = stageSize(L);
    let best = null, bestD = 16;
    L.strips.forEach((s, i) => {
      const n = s.shape === "line" || s.shape === "vline" ? 2 : 48;
      const pts = Array.from({ length: n }, (_, k) => toScreen(point3(s, k / (n - 1), st)));
      for (let k = 0; k + 1 < pts.length; k++) {
        const [ax, ay] = pts[k], [bx, by] = pts[k + 1], vx = bx - ax, vy = by - ay, ll = vx * vx + vy * vy || 1;
        const t = Math.max(0, Math.min(1, ((px - ax) * vx + (py - ay) * vy) / ll));
        const dd = Math.hypot(ax + t * vx - px, ay + t * vy - py);
        if (dd < bestD) { best = i; bestD = dd; }
      }
    });
    return best;
  }
  function hit(ev) {
    ray.setFromCamera(ndc(ev), camera);
    const boards = ray.intersectObjects(itemGroup.children.filter(m => m.userData.kind === "board"), false);
    if (boards.length) return ["board", boards[0].object.userData.index];
    const s = hitStrip(ev);
    if (s !== null) return ["strip", s];
    const text = ray.intersectObjects(stripGroup.children.filter(m => m.userData.text !== undefined), true);      // en la propia letra
    if (text.length) return ["strip", text[0].object.parent.userData.text];
    const objs = ray.intersectObjects(itemGroup.children.filter(m => m.userData.kind === "object" && !isFixed(L.objects[m.userData.index])), true);
    if (objs.length) {
      let obj = objs[0].object;
      while (obj && obj.userData.kind !== "object") obj = obj.parent;
      if (obj) return ["object", obj.userData.index];
    }
    return null;
  }
  function floorAt(ev, height = 0) {
    ray.setFromCamera(ndc(ev), camera);
    const p = new THREE.Vector3();
    return ray.ray.intersectPlane(new THREE.Plane(new THREE.Vector3(0, 1, 0), -height), p) ? p : null;
  }
  const selection = () => [...[...sel.strip].sort((a, b) => a - b).map(i => ["strip", i]),
                           ...[...sel.board].sort((a, b) => a - b).map(i => ["board", i]),
                           ...[...sel.object].sort((a, b) => a - b).map(i => ["object", i])];
  const emitSelect = () => o.onSelect && o.onSelect(selection(), focus);
  function select(list, f) {
    sel.strip.clear(); sel.board.clear(); sel.object.clear();
    (list || []).forEach(([k, i]) => sel[k] && sel[k].add(i));
    if (f) focus = f;
    buildStrips();
  }
  function centerM(kind, i) {
    const st = stageSize(L);
    if (kind === "board") { const [x, y] = boardPos(L, i); return [x * st[0], y * st[1]]; }
    const it = kind === "strip" ? L.strips[i] : L.objects[i];
    return [it.x * st[0], it.y * st[1]];
  }
  function moveTo(kind, i, cx, cy) {
    const st = stageSize(L);
    const it = kind === "board" ? L.controllers[i] : kind === "strip" ? L.strips[i] : L.objects[i];
    it.x = Math.round(cx / st[0] * 10000) / 10000;
    it.y = Math.round(cy / st[1] * 10000) / 10000;
  }

  let drag = null, down = null;
  const canLift = (kind) => kind === "strip" || o.liftObjects !== false;
  const itemOf = (kind, i) => (kind === "board" ? L.controllers : kind === "strip" ? L.strips : L.objects)[i];
  const heightOf = (kind, i) => Number(itemOf(kind, i).z) || 0;
  // Desde dónde se arrastra. lift (Mayús): en vez de moverse por el suelo, sube y baja.
  function startDrag(ev, kind, idx, lift) {
    const hgt = heightOf(kind, idx), p0 = floorAt(ev, hgt);
    if (!p0 && !lift) return null;
    const [cx, cy] = centerM(kind, idx), a = toScreen(new THREE.Vector3(cx, hgt, cy)), b = toScreen(new THREE.Vector3(cx, hgt + 1, cy));
    const c = toScreen(new THREE.Vector3(cx + 1, hgt, cy));
    let perM = Math.abs(a[1] - b[1]);                 // píxeles que sube en pantalla al subir 1 m
    if (perM < 15) perM = Math.hypot(c[0] - a[0], c[1] - a[1]);      // desde arriba la altura no se ve: como en el suelo
    return { kind, idx, lift, p0, hgt, y0: ev.clientY, perM: Math.max(1, perM), moved: false,
             from: selection().map(([k, i]) => [[k, i], centerM(k, i), heightOf(k, i)]) };
  }
  function onPointerDown(ev) {
    if (ev.target !== canvas) return;                 // los botones que flotan encima
    if (pov) {
      if (look) return;
      ev.preventDefault();
      look = { id: ev.pointerId, x: ev.clientX, y: ev.clientY };
      canvas.setPointerCapture(ev.pointerId);
      canvas.style.cursor = "grabbing";
      return;
    }
    if (!o.editable || ev.button !== 0) return;
    const field = document.activeElement;             // aplica lo que se estaba escribiendo y deja libres las teclas
    if (field && field !== document.body) field.blur();
    const h = hit(ev);
    down = { x: ev.clientX, y: ev.clientY, hit: h };
    if (!h) return;                                   // fondo: la cámara (OrbitControls)
    ev.stopPropagation();
    ev.preventDefault();
    const [kind, idx] = h, group = sel[kind];
    const add = ev.ctrlKey || ev.metaKey;
    if (add) {
      if (group.has(idx) && selection().length > 1) { group.delete(idx); buildStrips(); emitSelect(); down = null; return; }
      group.add(idx);
    } else if (!group.has(idx)) {
      sel.strip.clear(); sel.board.clear(); sel.object.clear(); group.add(idx);
    }
    if (kind !== "board") focus = [kind, idx];
    buildStrips();
    emitSelect();
    drag = startDrag(ev, kind, idx, ev.shiftKey);
    if (!drag) return;
    canvas.setPointerCapture(ev.pointerId);
    canvas.style.cursor = "grabbing";
  }
  function onPointerMove(ev) {
    if (pov) {
      if (!look || look.id !== ev.pointerId) return;
      const k = POV_FOV * Math.PI / 180 / size()[1];  // la escena sigue al ratón
      yaw += (ev.clientX - look.x) * k;
      pitch = Math.max(-1.4, Math.min(1.4, pitch + (ev.clientY - look.y) * k));
      look.x = ev.clientX; look.y = ev.clientY;
      persp.rotation.set(pitch, yaw, 0, "YXZ");
      return;
    }
    if (!drag) {
      if (o.editable && ev.buttons === 0) canvas.style.cursor = hit(ev) ? "grab" : "";
      return;
    }
    if (ev.shiftKey !== drag.lift) {                  // Mayús pulsada o soltada a medio camino: sigue desde aquí
      const next = startDrag(ev, drag.kind, drag.idx, ev.shiftKey);
      if (!next) return;
      next.moved = drag.moved;
      drag = next;
    }
    if (drag.lift) {
      const up = (drag.y0 - ev.clientY) / drag.perM;
      drag.from.forEach(([[k, i], , z]) => {
        if (canLift(k)) itemOf(k, i).z = Math.max(0, Math.min(MAX_HEIGHT_M, Math.round((z + up) * 20) / 20));
      });
      drag.moved = true;
      buildStrips();
      o.onChange && o.onChange(L, false, true);
      return;
    }
    const p = floorAt(ev, drag.hgt);
    if (!p) return;
    let dx = p.x - drag.p0.x, dy = p.z - drag.p0.z;
    drag.from.forEach(([[k, i], [cx, cy]]) => {
      let nx = cx + dx, ny = cy + dy;
      if (ev.altKey) { nx = Math.round(nx * 10) / 10; ny = Math.round(ny * 10) / 10; }     // Alt: cada 10 cm
      moveTo(k, i, nx, ny);
    });
    drag.moved = true;
    buildStrips();
    o.onChange && o.onChange(L, false);
  }
  function onPointerUp(ev) {
    if (pov) { if (look && look.id === ev.pointerId) { look = null; canvas.style.cursor = "grab"; } return; }
    if (drag) {
      const moved = drag.moved;
      drag = null;
      canvas.style.cursor = "grab";
      try { canvas.releasePointerCapture(ev.pointerId); } catch (_) { /* ya suelto */ }
      if (moved) o.onChange && o.onChange(L, true);
      down = null;
      return;
    }
    if (o.editable && down && !down.hit && Math.hypot(ev.clientX - down.x, ev.clientY - down.y) < 4) {
      sel.strip.clear(); sel.board.clear(); sel.object.clear();       // clic en el fondo: nada elegido
      buildStrips();
      emitSelect();
    }
    down = null;
  }
  function rotateSelection(deg) {
    const strips = sel.strip.size ? sel.strip : (!sel.object.size && !sel.board.size && focus[0] === "strip" ? new Set([focus[1]]) : new Set());
    strips.forEach(i => { const s = L.strips[i]; if (s) s.angle = Math.round((((Number(s.angle) || 0) + deg) % 360 + 360) % 360 * 10) / 10; });
    sel.object.forEach(i => { const ob = L.objects[i]; if (ob) ob.angle = Math.round((((Number(ob.angle) || 0) + deg) % 360 + 360) % 360 * 10) / 10; });
    buildStrips();
    o.onChange && o.onChange(L, true);
  }
  function onWheel(ev) {
    if (pov) { ev.preventDefault(); return; }
    if (!o.editable || !(ev.ctrlKey || ev.metaKey)) return;          // rueda sola: zoom (OrbitControls)
    ev.preventDefault();
    ev.stopImmediatePropagation();
    const step = ev.shiftKey ? 5 : 15;
    rotateSelection(ev.deltaY < 0 ? -step : step);
  }
  container.addEventListener("pointerdown", onPointerDown, true);
  canvas.addEventListener("pointermove", onPointerMove);
  canvas.addEventListener("pointerup", onPointerUp);
  canvas.addEventListener("pointercancel", onPointerUp);
  container.addEventListener("wheel", onWheel, { capture: true, passive: false });

  // --- animación -------------------------------------------------------------------------------
  let raf = 0, disposed = false;
  const tmp = new THREE.Color();
  // El público baila al ritmo de lo que suena: el BPM de los efectos, y el «sync» de cada compás lo cuadra.
  let pace = { at: 0, beat: 0, bpm: 122 };
  const beatAt = (now) => pace.beat + (now - pace.at) / 60000 * pace.bpm;
  function keepPace(cmd, now = performance.now()) {
    const bpm = Number(cmd && cmd.bpm);
    if (!(bpm >= 40 && bpm <= 300)) return;
    let beat = beatAt(now);
    if (cmd.fx === "sync") { const ph = Number(cmd.phase) || 0; beat = Math.round(beat - ph) + ph; }
    pace = { at: now, beat, bpm };
  }
  function paint(now, flat = camera === ortho && !filming) {
    const beat = beatAt(now);
    for (const tick of roomTicks) tick(now, beat);
    for (const tick of itemTicks) tick(now, beat);
    if (!corePts) return;
    const cc = corePts.geometry.attributes.color, hc = haloPts.geometry.attributes.color;
    const rgb = new Array(leds.length);
    if (colorFn) leds.forEach((l, k) => { rgb[k] = colorFn(l.strip, l.led, l.zone) || [0, 0, 0]; });
    else {
      const index = new Map();
      leds.forEach((l, k) => index.set(l.strip * 100000 + l.led, k));
      fx.forEachLed(now, (s, led, _z, col) => { const k = index.get(s * 100000 + led); if (k !== undefined) rgb[k] = col; });
    }
    for (let k = 0; k < leds.length; k++) {
      const c = rgb[k] || [0, 0, 0];
      const m = Math.max(c[0], c[1], c[2]);
      tmp.setRGB(c[0] / 255, c[1] / 255, c[2] / 255, THREE.SRGBColorSpace);
      if (leds[k].text) cc.setXYZ(k, 0, 0, 0);
      if (m < 10 && leds[k].text) hc.setXYZ(k, 0, 0, 0);
      else if (m < 10) { cc.setXYZ(k, 0.09, 0.075, 0.06); hc.setXYZ(k, 0, 0, 0); }      // apagado: se ve el LED
      else if (leds[k].text) hc.setXYZ(k, tmp.r * leds[k].text, tmp.g * leds[k].text, tmp.b * leds[k].text);      // detrás del difusor: solo resplandor
      else { cc.setXYZ(k, Math.min(1, tmp.r * 1.4 + 0.15), Math.min(1, tmp.g * 1.4 + 0.15), Math.min(1, tmp.b * 1.4 + 0.15)); hc.setXYZ(k, tmp.r, tmp.g, tmp.b); }
    }
    for (const f of faces) {                          // difusor de las letras: gris apagado + la luz que le llega
      f.near.forEach((w, v) => {
        let r = 0, g = 0, b = 0;
        w.forEach((x, j) => { const c = rgb[f.leds[j]] || [0, 0, 0]; r += c[0] * x; g += c[1] * x; b += c[2] * x; });
        tmp.setRGB(r / 255, g / 255, b / 255, THREE.SRGBColorSpace);
        f.color.setXYZ(v, Math.min(1, 0.03 + tmp.r * 1.1), Math.min(1, 0.03 + tmp.g * 1.1), Math.min(1, 0.03 + tmp.b * 1.1));
      });
      f.color.needsUpdate = true;
    }
    cc.needsUpdate = true; hc.needsUpdate = true;
    // la luz de las tiras tiñe un poco el suelo y las paredes (en un club no hay otra luz)
    let r = 0, g = 0, b = 0;
    for (let k = 0; k < leds.length; k++) { r += hc.getX(k); g += hc.getY(k); b += hc.getZ(k); }
    const nn = Math.max(1, leds.length), k2 = 1.8 / nn;
    spill.setRGB(0.85 + Math.min(1.6, r * k2), 0.85 + Math.min(1.6, g * k2), 0.85 + Math.min(1.6, b * k2));
    spillMats.forEach(m => m.color.copy(spill));
    itemSpill.forEach(m => m.color.copy(spill));
    // desde arriba, las luces de una tira vertical se suman en un punto: se reparten para que no salga blanco
    if (flat) leds.forEach((l, k) => {
      if (l.stack < 3) return;
      const q = 1.6 / l.stack;
      cc.setXYZ(k, cc.getX(k) * q, cc.getY(k) * q, cc.getZ(k) * q); hc.setXYZ(k, hc.getX(k) * q, hc.getY(k) * q, hc.getZ(k) * q);
    });
  }
  function frame(now) {
    if (disposed) return;
    raf = requestAnimationFrame(frame);
    if (controls) controls.update();
    if (filming) return;
    // En la vista desde arriba los puntos no escalan solos con el zoom: tamaño en píxeles.
    if (camera === ortho) {
      const pxPerM = size()[1] / (2 * orthoBase / ortho.zoom) * renderer.getPixelRatio();
      coreMat.sizeAttenuation = false; haloMat.sizeAttenuation = false;
      coreMat.size = Math.max(2, 0.07 * pxPerM); haloMat.size = Math.max(8, 0.55 * pxPerM);
    } else {
      coreMat.sizeAttenuation = true; haloMat.sizeAttenuation = true;
      coreMat.size = 0.1; haloMat.size = 0.75;
    }
    paint(now);
    renderer.render(scene, camera);
    placeButtons();
  }

  // Foto de la sala entera en 3D, sin rótulos ni placas: un <canvas> 2D de w × h (para compartirla).
  function snapshot(w, h) {
    const cam = new THREE.PerspectiveCamera(45, w / h, 0.05, 300), [W, D] = stageSize(L);
    // lo más cerca que se puede sin que se salga nada: suelo, pared del fondo y media altura delante
    const top = Math.max(2.4, Number(L.stage && L.stage.height_m) || 3.2), eye = new THREE.Vector3(W / 2, top * 0.3, D / 2);
    const corners = [[0, 0, 0], [W, 0, 0], [0, 0, D], [W, 0, D], [0, top, 0], [W, top, 0], [0, top / 2, D], [W, top / 2, D]];
    for (let m = 1; m < 200; m *= 1.04) {
      cam.position.set(W / 2, eye.y + m * 0.55, eye.z + m * 0.84);
      cam.lookAt(eye);
      cam.updateMatrixWorld();
      if (corners.every((c) => { const v = new THREE.Vector3(...c), q = v.clone().applyMatrix4(cam.matrixWorldInverse); v.project(cam); return q.z < 0 && Math.max(Math.abs(v.x), Math.abs(v.y)) < 0.96; })) break;
    }
    const walls = roomGroup.getObjectByName("walls"), grid = roomGroup.getObjectByName("grid"), front = roomGroup.getObjectByName("front");
    const was = [walls, grid, front].map((g) => g && g.visible), ratio = renderer.getPixelRatio();
    if (walls) walls.visible = true;
    if (grid) grid.visible = false;
    if (front) front.visible = false;
    hideExtras(true, null);
    coreMat.sizeAttenuation = haloMat.sizeAttenuation = true;
    coreMat.size = 0.1; haloMat.size = 0.75;
    coreMat.needsUpdate = haloMat.needsUpdate = true;
    const out = document.createElement("canvas");
    out.width = w; out.height = h;
    tintFog("3d");
    try {
      paint(performance.now(), false);
      renderer.setPixelRatio(1);
      renderer.setSize(w, h, false);
      renderer.render(scene, cam);
      out.getContext("2d").drawImage(canvas, 0, 0, w, h);      // en el mismo fotograma: el búfer no se conserva
    } finally {
      [walls, grid, front].forEach((g, i) => { if (g) g.visible = was[i]; });
      hideExtras();
      tintFog();
      coreMat.needsUpdate = haloMat.needsUpdate = true;
      renderer.setPixelRatio(ratio);
      resize();
    }
    return out;
  }

  // --- cámara de cine (vídeo de la vista previa) ---------------------------------------------------
  function roomPose(cam) {                             // la sala entera; en vertical, más cerca y recortando los lados
    const [W, D] = stageSize(L), tall = cam.aspect < 0.8, top = Math.max(2.4, Number(L.stage && L.stage.height_m) || 3.2);
    const eye = new THREE.Vector3(W / 2, top * 0.25, D * (tall ? 0.42 : 0.5)), big = W > 6, dir = tall && big ? [0.4, 0.92] : tall ? [0.6, 0.8] : [0.5, 0.87], wide = tall ? (big ? 2.1 : 1.35) : 1.02;
    const corners = [[0, 0, 0], [W, 0, 0], [0, 0, D], [W, 0, D], [0, top, 0], [W, top, 0]];
    let m = 1;
    for (; m < 200; m *= 1.03) {
      cam.position.set(eye.x, eye.y + m * dir[0], eye.z + m * dir[1]);
      cam.lookAt(eye);
      cam.updateMatrixWorld();
      if (corners.every((c) => { const v = new THREE.Vector3(...c), q = v.clone().applyMatrix4(cam.matrixWorldInverse); v.project(cam); return q.z < 0 && Math.abs(v.x) < wide && Math.abs(v.y) < 1.02; })) break;
    }
    return { eye, m, dir };
  }
  function film() {
    const cam = new THREE.PerspectiveCamera(45, 1, 0.05, 300), ratio = renderer.getPixelRatio();
    const parts = () => ["walls", "grid", "front"].map((n) => roomGroup.getObjectByName(n));
    const was = parts().map((g) => g && g.visible);
    filming = true; filmPose = {};
    tintFog();
    Object.values(povBtn).forEach((b) => { b.hidden = true; });
    renderer.setPixelRatio(1);
    coreMat.sizeAttenuation = haloMat.sizeAttenuation = true;
    coreMat.size = 0.1; haloMat.size = 0.75;
    coreMat.needsUpdate = haloMat.needsUpdate = true;
    return {
      size(w, h) { renderer.setSize(w, h, false); cam.aspect = w / h; filmPose = {}; },
      frame(now, shot, p) {
        const [walls, grid, front] = parts(), b = boothPose();
        if (shot === "dj" && !b) shot = "room";
        if (walls) walls.visible = true;
        if (grid) grid.visible = false;
        if (front) front.visible = shot !== "room";
        cam.fov = shot === "room" ? 45 : cam.aspect < 0.8 ? 84 : POV_FOV;
        cam.updateProjectionMatrix();
        // el brillo, en proporción a lo lejos que quedan las tiras: ni hilos en una sala grande ni manchas en un cuarto
        const glowK = (k, a, b) => { k = Math.max(a, Math.min(b, k)); coreMat.size = 0.1 * k; haloMat.size = 0.75 * k; };
        glowK(Math.max(...stageSize(L)) / 10, 0.65, 1);
        if (shot === "room") {
          const q = filmPose.room || (filmPose.room = roomPose(cam)), a = (p - 0.5) * 0.3, m = q.m * (1.03 - 0.09 * p);
          glowK(m / 12, 0.85, 2.2);
          cam.position.set(q.eye.x + Math.sin(a) * m * q.dir[1], q.eye.y + m * q.dir[0], q.eye.z + Math.cos(a) * m * q.dir[1]);
          cam.lookAt(q.eye);
        } else {
          const [W, D] = stageSize(L), c = crowdSpot(), turn = (p - 0.5) * 0.26, back = b ? b.d / 2 + 0.45 : 0;
          if (shot === "dj") cam.position.set(clampIn(b.x - b.fx * back, W), EYE + b.y, clampIn(b.z - b.fz * back, D));
          else cam.position.set(c.x, EYE, c.z);
          cam.rotation.set(shot === "dj" ? -0.12 : 0.02, (shot === "dj" ? Math.atan2(-b.fx, -b.fz) : c.b ? Math.atan2(c.x - c.b.x, c.z - c.b.z) : 0) + turn, 0, "YXZ");
        }
        hideExtras(true, shot === "room" ? null : cam.position);
        paint(now);
        renderer.render(scene, cam);
        return canvas;                                 // copiarlo en el mismo turno: el búfer no se conserva
      },
      end() {
        filming = false;
        tintFog();
        parts().forEach((g, i) => { if (g) g.visible = was[i]; });
        hideExtras();
        coreMat.size = 0.1; haloMat.size = 0.75;
        coreMat.needsUpdate = haloMat.needsUpdate = true;
        renderer.setPixelRatio(ratio);
        povBtn.exit.hidden = !pov;
        resize();
      },
    };
  }

  const ro = typeof ResizeObserver !== "undefined" ? new ResizeObserver(() => resize()) : null;
  if (ro) ro.observe(container); else window.addEventListener("resize", resize);

  setLayout(L);
  resize();
  setView(o.view);
  raf = requestAnimationFrame(frame);

  return {
    setLayout,
    getLayout: () => L,
    applyCommand: (cmd, now) => { keepPace(cmd, now); return fx.apply(cmd, now); },
    setColors: (fn) => { colorFn = fn || null; },
    partColors: () => { colorFn = (_s, _l, z) => { const h = partColor(z); return [parseInt(h.slice(1, 3), 16), parseInt(h.slice(3, 5), 16), parseInt(h.slice(5, 7), 16)]; }; },
    setView, fit, zoomBy, setPov, snapshot, film,
    get pov() { return pov; },
    get eye() { return { x: persp.position.x, y: persp.position.y, z: persp.position.z, yaw, pitch }; },
    get zoom() { return zoomLevel(); },
    get view() { return o.view; },
    select, selection, focus: () => focus,
    selectAll: () => select([...L.strips.map((_, i) => ["strip", i]), ...(L.strips.length ? L.controllers : []).map((_, i) => ["board", i]), ...L.objects.map((_, i) => ["object", i])]),
    rotateSelection, resize,
    screenOf: (x, y, z) => { const [W, D] = stageSize(L); return toScreen(new THREE.Vector3(x * W, z, y * D)); },      // (pruebas) x, y de la sala → píxeles
    fx,
    canvas,
    dispose() {
      disposed = true;
      cancelAnimationFrame(raf);
      if (ro) ro.disconnect(); else window.removeEventListener("resize", resize);
      container.removeEventListener("pointerdown", onPointerDown, true);
      container.removeEventListener("wheel", onWheel, true);
      window.removeEventListener("keydown", onKey);
      Object.values(povBtn).forEach((b) => b.remove());
      if (controls) controls.dispose();
      disposeGroup(roomGroup); disposeGroup(stripGroup); disposeGroup(itemGroup);
      coreMat.dispose(); haloMat.dispose(); glow.dispose();
      renderer.dispose();
      if (!(target instanceof HTMLCanvasElement)) canvas.remove();
    },
  };
}
