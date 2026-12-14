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
//     text: {strip: n => "Tira n", booth: "Cabina DJ", speaker: "Altavoz"},   textos (idioma)
//     onSelect(selection, focus),    cambia la selección: selection = [["strip", i] | ["board", i] | ["object", i]]
//     onChange(layout, final),       se ha movido algo (final = al soltar / al girar)
//   }
//
// Devuelve:
//   setLayout(layout)       nuevo montaje (redibuja; los efectos en marcha siguen si no cambian las zonas)
//   applyCommand(cmd)       aplica un comando de luces (mismo JSON que el ESP32) con fx.js
//   setColors(fn | null)    colores fijos: fn(strip, led, zone) → [r,g,b] 0..255 (null = los efectos)
//   setView("3d" | "top")   cambia de vista;  zoomBy(f), fit(), zoom (getter: 1 = la sala entera)
//   select(selection, focus), selection(), focus()
//   rotateSelection(deg)    gira lo elegido (tiras, cabina, altavoces)
//   resize()                recalcular el tamaño (también se hace solo con ResizeObserver)
//   fx                      el LightFx interno (estado de los efectos)
//   dispose()               libera WebGL y quita los eventos
//
// Coordenadas: metros. X = ancho de la sala (izquierda → derecha), Z = fondo (como la «y» de la
// planta: hacia abajo en la vista desde arriba), Y = altura. La geometría de cada tira sale de fx.js
// (la misma que layout.py y el firmware), con la altura `z` y la forma `vline` (vertical).

import * as THREE from "three";
import { OrbitControls } from "./vendor/three/OrbitControls.js";
import { LightFx, commandFromConfig, stageSize, partColor } from "./fx.js";
import { BOARD_COLORS, BOARD_W_M, BOARD_H_M, boardPos, objectSize, stripPoint, stripHeight, ledT, pieces } from "./layout.js";

const AMBER = 0xff2bd6;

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
  const text = { strip: (n) => `Tira ${n}`, booth: "Cabina DJ", speaker: "Altavoz", ...(opts.text || {}) };
  let L = layout;
  let colorFn = null;
  const fx = new LightFx();
  const sel = { strip: new Set(), board: new Set(), object: new Set() };
  let focus = ["strip", 0];

  // --- renderizador, escena, cámaras ------------------------------------------------------------
  const renderer = new THREE.WebGLRenderer({ antialias: true, canvas: target instanceof HTMLCanvasElement ? target : undefined });
  renderer.setPixelRatio(Math.min(2, window.devicePixelRatio || 1));
  renderer.setClearColor(0x0a0705, 1);
  const canvas = renderer.domElement;
  if (!(target instanceof HTMLCanvasElement)) container.appendChild(canvas);
  canvas.style.display = "block";
  canvas.style.width = "100%";
  canvas.style.height = "100%";
  canvas.style.touchAction = "none";
  const scene = new THREE.Scene();
  scene.fog = new THREE.Fog(0x0a0705, 30, 80);
  const persp = new THREE.PerspectiveCamera(45, 1, 0.05, 200);
  const ortho = new THREE.OrthographicCamera(-1, 1, 1, -1, -50, 100);
  let camera = persp;
  let controls = null;
  const glow = glowTexture();

  const roomGroup = new THREE.Group(), stripGroup = new THREE.Group(), itemGroup = new THREE.Group();
  scene.add(roomGroup, stripGroup, itemGroup);

  // LEDs: núcleo pequeño + halo grande aditivo (se ve bien a oscuras).
  let leds = [];            // {strip, led, pos: Vector3}
  let corePts = null, haloPts = null;
  const coreMat = new THREE.PointsMaterial({ size: 0.08, map: glow, vertexColors: true, transparent: true,
                                             depthWrite: false, blending: THREE.AdditiveBlending });
  const haloMat = new THREE.PointsMaterial({ size: 0.75, map: glow, vertexColors: true, transparent: true,
                                             depthWrite: false, blending: THREE.AdditiveBlending, opacity: 0.9 });
  let floorMat = null;

  function disposeGroup(g) {
    g.traverse(obj => {
      if (obj.geometry) obj.geometry.dispose();
      if (obj.material) {
        (Array.isArray(obj.material) ? obj.material : [obj.material]).forEach(m => {
          if (m.map && m.map !== glow) m.map.dispose();
          if (m !== coreMat && m !== haloMat) m.dispose();
        });
      }
    });
    g.clear();
  }

  // --- construcción ------------------------------------------------------------------------------
  function buildRoom() {
    disposeGroup(roomGroup);
    const [W, D] = stageSize(L);
    floorMat = new THREE.MeshBasicMaterial({ color: 0x111114 });
    const floor = new THREE.Mesh(new THREE.PlaneGeometry(W, D), floorMat);
    floor.rotation.x = -Math.PI / 2;
    floor.position.set(W / 2, 0, D / 2);
    roomGroup.add(floor);
    const pts = [];
    for (let x = 1; x < W; x++) pts.push(x, 0.001, 0, x, 0.001, D);
    for (let z = 1; z < D; z++) pts.push(0, 0.001, z, W, 0.001, z);
    const grid = new THREE.BufferGeometry();
    grid.setAttribute("position", new THREE.Float32BufferAttribute(pts, 3));
    roomGroup.add(new THREE.LineSegments(grid, new THREE.LineBasicMaterial({ color: 0x3a2a1c, transparent: true, opacity: 0.8 })));
    const edge = new THREE.BufferGeometry().setFromPoints([0, 0, W, 0, W, D, 0, D, 0, 0].reduce((a, v, i, arr) =>
      (i % 2 ? a : a.concat(new THREE.Vector3(arr[i], 0.002, arr[i + 1]))), []));
    roomGroup.add(new THREE.Line(edge, new THREE.LineBasicMaterial({ color: 0xa8927c })));
    // paredes del fondo y laterales, muy tenues (dan profundidad en 3D)
    const wallH = 2.6;
    const wall = new THREE.BufferGeometry().setFromPoints([
      new THREE.Vector3(0, 0, 0), new THREE.Vector3(0, wallH, 0), new THREE.Vector3(0, wallH, 0), new THREE.Vector3(W, wallH, 0),
      new THREE.Vector3(W, wallH, 0), new THREE.Vector3(W, 0, 0), new THREE.Vector3(0, wallH, 0), new THREE.Vector3(0, wallH, D),
      new THREE.Vector3(0, wallH, D), new THREE.Vector3(0, 0, D), new THREE.Vector3(W, wallH, 0), new THREE.Vector3(W, wallH, D),
      new THREE.Vector3(W, wallH, D), new THREE.Vector3(W, 0, D)]);
    const wallLines = new THREE.LineSegments(wall, new THREE.LineBasicMaterial({ color: 0x3a2a1c, transparent: true, opacity: 0.45 }));
    wallLines.name = "walls";
    roomGroup.add(wallLines);
  }

  function stripSamples(s) {
    const n = s.shape === "line" || s.shape === "vline" ? 2 : s.shape === "corner" ? 3 : 64;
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

  function buildStrips() {
    disposeGroup(stripGroup);
    disposeGroup(itemGroup);
    const st = stageSize(L);
    leds = [];
    let zone = 1;
    L.strips.forEach((s, si) => {
      const chosen = sel.strip.has(si);
      // cuerpo de la tira (perfil de aluminio): un tubo fino que sigue la forma en cada parte; entre
      // partes, el cable (pedido del usuario: las partes van separadas por un cable de largo gap_cm)
      const base = stripSamples(s);
      for (const pc of pieces(s)) {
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
        stripGroup.add(cone);
      }
      for (let i = 0; i < s.leds; i++) {
        const t = ledT(s, i + 0.5);
        let z = zone;
        for (let c = 0; c < s.segments; c++) if (i >= Math.floor(c * s.leds / s.segments)) z = zone + c;
        leds.push({ strip: si, led: i, zone: z, pos: point3(s, t, st) });
      }
      zone += s.segments;
      if (o.labels) {
        const mid = point3(s, 0.5, st);
        const lab = textSprite(text.strip(si + 1), chosen ? "#FF2BD6" : "#EDEDEF");
        const vert = s.shape === "vline";
        lab.position.set(mid.x, (vert ? stripHeight(s, 1) + 0.22 : mid.y + 0.06), mid.z + (vert ? 0.3 : 0.24));
        stripGroup.add(lab);
      }
    });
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

    // cabina DJ y altavoces (referencia)
    L.objects.forEach((ob, i) => {
      const [w, d] = objectSize(ob), booth = ob.kind === "booth", h = booth ? 1.0 : 1.1;
      const grp = new THREE.Group();
      const chosen = sel.object.has(i);
      const box = new THREE.Mesh(new THREE.BoxGeometry(w, h, d), new THREE.MeshBasicMaterial({ color: booth ? 0x1d1712 : 0x17120e }));
      box.position.y = h / 2;
      grp.add(box);
      const edges = new THREE.LineSegments(new THREE.EdgesGeometry(box.geometry), new THREE.LineBasicMaterial({ color: chosen ? AMBER : 0x6b5644 }));
      edges.position.y = h / 2;
      grp.add(edges);
      const ring = (r, x, z) => {
        const m = new THREE.Mesh(new THREE.RingGeometry(r * 0.82, r, 32), new THREE.MeshBasicMaterial({ color: 0x8a735e, side: THREE.DoubleSide }));
        m.rotation.x = -Math.PI / 2; m.position.set(x, h + 0.003, z); grp.add(m);
      };
      if (booth) { const r = Math.min(w * 0.18, d * 0.38); ring(r, -w * 0.3, 0); ring(r, w * 0.3, 0); }
      else { const r = Math.min(w, d) * 0.32; ring(r, 0, d * 0.08); ring(r * 0.3, 0, -d * 0.32); }
      grp.position.set(ob.x * st[0], 0, ob.y * st[1]);
      grp.rotation.y = -(Number(ob.angle) || 0) * Math.PI / 180;
      grp.userData = { kind: "object", index: i };
      box.userData = { kind: "object", index: i };
      if (o.labels && booth) { const lab = textSprite(text.booth, "#8A8A93"); lab.position.set(0, h + 0.25, 0); grp.add(lab); }
      itemGroup.add(grp);
    });

    // placas ESP32 y su cable (discontinuo) hasta la entrada de datos de cada tira
    if (o.showBoards) {
      L.controllers.forEach((c, i) => {
        const [bx, by] = boardPos(L, i), col = new THREE.Color(BOARD_COLORS[i % BOARD_COLORS.length]);
        const chosen = sel.board.has(i);
        const box = new THREE.Mesh(new THREE.BoxGeometry(BOARD_W_M, 0.035, BOARD_H_M), new THREE.MeshBasicMaterial({ color: col.clone().multiplyScalar(0.45) }));
        box.position.set(bx * st[0], 0.018, by * st[1]);
        box.userData = { kind: "board", index: i };
        itemGroup.add(box);
        const e = new THREE.LineSegments(new THREE.EdgesGeometry(box.geometry), new THREE.LineBasicMaterial({ color: chosen ? AMBER : col }));
        e.position.copy(box.position);
        itemGroup.add(e);
        if (o.labels) { const lab = textSprite(`ESP32 · ${c.name || ""}`, BOARD_COLORS[i % BOARD_COLORS.length], 26); lab.position.set(box.position.x, 0.2, box.position.z); itemGroup.add(lab); }
        L.strips.forEach((s) => {
          if ((s.controller || 0) !== i) return;
          const g = new THREE.BufferGeometry().setFromPoints([new THREE.Vector3(box.position.x, 0.04, box.position.z), point3(s, 0, st)]);
          const line = new THREE.Line(g, new THREE.LineDashedMaterial({ color: col, dashSize: 0.08, gapSize: 0.06 }));
          line.computeLineDistances();
          itemGroup.add(line);
        });
      });
    }
  }

  function setLayout(layout2) {
    L = layout2;
    const cmd = commandFromConfig(L);
    const old = fx.zones, oldShape = fx.owner.map(z => z.n).join(",");
    fx.setLayout(cmd.strips, cmd.aspect);
    if (fx.owner.map(z => z.n).join(",") === oldShape && old.length === fx.zones.length) fx.zones = old;
    buildRoom();
    buildStrips();
  }

  // --- vista --------------------------------------------------------------------------------------
  function size() { return [Math.max(1, container.clientWidth), Math.max(1, container.clientHeight)]; }
  function resize() {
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
    o.view = v === "top" ? "top" : "3d";
    camera = o.view === "top" ? ortho : persp;
    const walls = roomGroup.getObjectByName("walls");
    if (walls) walls.visible = o.view !== "top";
    fit();
  }
  function fit() {
    if (camera === ortho) frameOrtho(true); else framePersp();
    makeControls();
    o.onZoom && o.onZoom(1);
  }
  let perspBase = null;
  function zoomLevel() {
    if (camera === ortho) return ortho.zoom;
    const d = persp.position.distanceTo(controls.target);
    if (perspBase === null) perspBase = d;
    return perspBase / d;
  }
  function zoomBy(f) {
    if (camera === ortho) { ortho.zoom = Math.max(0.2, Math.min(6, ortho.zoom * f)); ortho.updateProjectionMatrix(); }
    else { const v = persp.position.clone().sub(controls.target); v.multiplyScalar(1 / f); persp.position.copy(controls.target).add(v); }
    controls.update();
    o.onZoom && o.onZoom(zoomLevel());
  }

  // --- elegir, arrastrar, girar -----------------------------------------------------------------
  const ray = new THREE.Raycaster();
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
    const objs = ray.intersectObjects(itemGroup.children.filter(m => m.userData.kind === "object"), true);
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
  function onPointerDown(ev) {
    if (!o.editable || ev.button !== 0) return;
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
    const hgt = kind === "strip" ? (Number(L.strips[idx].z) || 0) : 0;
    const p0 = floorAt(ev, hgt);
    if (!p0) return;
    drag = { p0, hgt, from: selection().map(k => [k, centerM(...k)]), moved: false };
    canvas.setPointerCapture(ev.pointerId);
    canvas.style.cursor = "grabbing";
  }
  function onPointerMove(ev) {
    if (!drag) {
      if (o.editable && ev.buttons === 0) canvas.style.cursor = hit(ev) ? "grab" : "";
      return;
    }
    const p = floorAt(ev, drag.hgt);
    if (!p) return;
    let dx = p.x - drag.p0.x, dy = p.z - drag.p0.z;
    drag.from.forEach(([[k, i], [cx, cy]]) => {
      let nx = cx + dx, ny = cy + dy;
      if (ev.shiftKey) { nx = Math.round(nx * 10) / 10; ny = Math.round(ny * 10) / 10; }   // Mayús: cada 10 cm
      moveTo(k, i, nx, ny);
    });
    drag.moved = true;
    buildStrips();
    o.onChange && o.onChange(L, false);
  }
  function onPointerUp(ev) {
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
    const strips = sel.strip.size ? sel.strip : (!sel.object.size && focus[0] === "strip" ? new Set([focus[1]]) : new Set());
    strips.forEach(i => { const s = L.strips[i]; if (s) s.angle = Math.round((((Number(s.angle) || 0) + deg) % 360 + 360) % 360 * 10) / 10; });
    sel.object.forEach(i => { const ob = L.objects[i]; if (ob) ob.angle = Math.round((((Number(ob.angle) || 0) + deg) % 360 + 360) % 360 * 10) / 10; });
    buildStrips();
    o.onChange && o.onChange(L, true);
  }
  function onWheel(ev) {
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
  function paint(now) {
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
      if (m < 10) { cc.setXYZ(k, 0.09, 0.075, 0.06); hc.setXYZ(k, 0, 0, 0); }      // apagado: se ve el LED
      else { cc.setXYZ(k, Math.min(1, tmp.r * 1.4 + 0.15), Math.min(1, tmp.g * 1.4 + 0.15), Math.min(1, tmp.b * 1.4 + 0.15)); hc.setXYZ(k, tmp.r, tmp.g, tmp.b); }
    }
    cc.needsUpdate = true; hc.needsUpdate = true;
  }
  function frame(now) {
    if (disposed) return;
    raf = requestAnimationFrame(frame);
    if (controls) controls.update();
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
    applyCommand: (cmd) => fx.apply(cmd),
    setColors: (fn) => { colorFn = fn || null; },
    partColors: () => { colorFn = (_s, _l, z) => { const h = partColor(z); return [parseInt(h.slice(1, 3), 16), parseInt(h.slice(3, 5), 16), parseInt(h.slice(5, 7), 16)]; }; },
    setView, fit, zoomBy,
    get zoom() { return zoomLevel(); },
    get view() { return o.view; },
    select, selection, focus: () => focus,
    selectAll: () => select([...L.strips.map((_, i) => ["strip", i]), ...L.controllers.map((_, i) => ["board", i]), ...L.objects.map((_, i) => ["object", i])]),
    rotateSelection, resize,
    fx,
    canvas,
    dispose() {
      disposed = true;
      cancelAnimationFrame(raf);
      if (ro) ro.disconnect(); else window.removeEventListener("resize", resize);
      container.removeEventListener("pointerdown", onPointerDown, true);
      container.removeEventListener("wheel", onWheel, true);
      if (controls) controls.dispose();
      disposeGroup(roomGroup); disposeGroup(stripGroup); disposeGroup(itemGroup);
      coreMat.dispose(); haloMat.dispose(); glow.dispose();
      renderer.dispose();
      if (!(target instanceof HTMLCanvasElement)) canvas.remove();
    },
  };
}
