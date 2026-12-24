// Mixlight — piezas para dibujar el decorado: azar repetible y una «sopa» de triángulos con color por
// cara, que se junta en una sola geometría. La usan scenery.js y seasonal.js.

import * as THREE from "three";
import { HD } from "./detail.js";

export function rng(seed) {                                   // al azar, pero siempre igual para cada objeto
  let a = (seed * 2654435761) >>> 0;
  return () => { a = (a + 0x6d2b79f5) >>> 0; let t = Math.imul(a ^ (a >>> 15), 1 | a); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
}

// Junta triángulos con color por cara en una sola geometría (un objeto = una llamada de dibujo).
class Light {
  constructor() { this.pos = []; this.col = []; }
  tri(a, b, c, rgb) { this.pos.push(...a, ...b, ...c); for (let i = 0; i < 3; i++) this.col.push(...rgb); }
  quad(a, b, c, d, rgb) { this.tri(a, b, c, rgb); this.tri(a, c, d, rgb); }
  add(geo, shade) {
    const g = geo.index ? geo.toNonIndexed() : geo, p = g.attributes.position;
    const v = (i) => [p.getX(i), p.getY(i), p.getZ(i)];
    for (let i = 0; i < p.count; i += 3) {
      const a = v(i), b = v(i + 1), c = v(i + 2);
      const n = new THREE.Vector3(...b).sub(new THREE.Vector3(...a)).cross(new THREE.Vector3(...c).sub(new THREE.Vector3(...a))).normalize();
      this.tri(a, b, c, shade(n, (a[1] + b[1] + c[1]) / 3));
    }
    g.dispose(); if (g !== geo) geo.dispose();
  }
  box(w, h, d, x, y, z, rgb) {                         // caras con algo de sombra: arriba claro, lados oscuros
    this.add(new THREE.BoxGeometry(w, h, d).translate(x, y, z), (n) => {
      const k = n.y > 0.5 ? 1.35 : n.y < -0.5 ? 0.5 : Math.abs(n.z) > 0.5 ? 1 : 0.75;
      return rgb.map((c) => c * k);
    });
  }
  bar(p, q, r, rgb) {
    const a = new THREE.Vector3(...p), b = new THREE.Vector3(...q), len = a.distanceTo(b);
    const g = new THREE.CylinderGeometry(r, r, len, 5, 1, true);
    g.applyQuaternion(new THREE.Quaternion().setFromUnitVectors(new THREE.Vector3(0, 1, 0), b.clone().sub(a).normalize()));
    g.translate((a.x + b.x) / 2, (a.y + b.y) / 2, (a.z + b.z) / 2);
    this.add(g, (n) => rgb.map((c) => c * (0.8 + 0.4 * Math.max(0, n.y))));
  }
  limb(p, q, r1, r2, rgb, sides = 6) {                 // rama o hueso: se estrecha de p a q
    const a = new THREE.Vector3(...p), b = new THREE.Vector3(...q);
    const g = new THREE.CylinderGeometry(r2, r1, a.distanceTo(b), sides, 1, false);
    g.applyQuaternion(new THREE.Quaternion().setFromUnitVectors(new THREE.Vector3(0, 1, 0), b.clone().sub(a).normalize()));
    g.translate((a.x + b.x) / 2, (a.y + b.y) / 2, (a.z + b.z) / 2);
    this.add(g, (n) => rgb.map((c) => c * (0.75 + 0.35 * n.y)));
  }
  ball(rx, ry, rz, x, y, z, rgb, detail = 2) {
    this.add(new THREE.IcosahedronGeometry(1, detail).scale(rx, ry, rz).translate(x, y, z), (n) => rgb.map((c) => c * (0.78 + 0.3 * n.y)));
  }
  turn(profile, x, z, rgb, sides = 16) {               // torneado: perfil [[radio, altura], …] de abajo arriba
    this.add(new THREE.LatheGeometry(profile.map(([r, y]) => new THREE.Vector2(r, y)), sides).translate(x, 0, z),
      typeof rgb === "function" ? rgb : (n) => rgb.map((c) => c * (0.85 + 0.15 * Math.abs(n.y))));
  }
  slab(pts, depth, place, rgb) {                       // polígono [[x, y], …] con grosor (hacia +Z), colocado con place(geo)
    const g = new THREE.ExtrudeGeometry(new THREE.Shape(pts.map(([x, y]) => new THREE.Vector2(x, y))), { depth, bevelEnabled: false });
    if (place) place(g);
    this.add(g, (n) => rgb.map((c) => c * (0.9 + 0.35 * Math.max(0, n.y) - 0.2 * Math.abs(n.x))));
  }
  geometry() {
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.Float32BufferAttribute(this.pos, 3));
    g.setAttribute("color", new THREE.Float32BufferAttribute(this.col, 3));
    return g;
  }
}
// En el ordenador, la misma sopa con más piezas y sombreado suave.
export const Soup = HD ? (await import("./soup-hd.js")).detailed(Light) : Light;
