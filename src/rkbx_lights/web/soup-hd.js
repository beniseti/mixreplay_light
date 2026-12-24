// Mixlight — piezas de los modelos detallados (solo en el ordenador, ver detail.js): cuerpos por anillos, tubos
// continuos, cojines y sombreado suave.

import * as THREE from "three";

// Algo más claro por arriba que por abajo: hace de luz ambiente.
const shadeOf = (rgb, n, y, i, dim = true) => { const c = typeof rgb === "function" ? rgb(n, y, i) : rgb, k = dim ? 0.78 + 0.3 * n.y : 0.85 + 0.2 * n.y; return [c[0] * k, c[1] * k, c[2] * k]; };

export const detailed = (Soup) => class extends Soup {
  // Anillos apilados de abajo arriba, para cuerpos, cabezas y zapatos: [y, medio ancho, medio fondo, z, x].
  // `square` < 1 = más cuadrado; `rgb` puede ser una función (normal, altura, fila).
  loft(rings, rgb, sides = 16, { square = 1, from = 0, arc = Math.PI * 2, caps = true } = {}) {
    const at = ([y, w, d, z = 0, x = 0], k) => {
      const a = from + arc * k / sides, s = Math.sin(a), c = Math.cos(a), f = (v) => Math.sign(v) * Math.abs(v) ** square;
      return [x + f(s) * w, y, z + f(c) * d];
    };
    const V = (p, q, r) => new THREE.Vector3(...q).sub(new THREE.Vector3(...p)).cross(new THREE.Vector3(...r).sub(new THREE.Vector3(...p))).normalize();
    const face = (p, q, r, i) => { const n = V(p, q, r); if (n.lengthSq() > 0.5) this.tri(p, q, r, shadeOf(rgb, n, (p[1] + q[1] + r[1]) / 3, i)); };
    for (let i = 0; i + 1 < rings.length; i++) for (let k = 0; k < sides; k++) {
      const a = at(rings[i], k), b = at(rings[i], k + 1), c = at(rings[i + 1], k + 1), d = at(rings[i + 1], k);
      face(a, b, c, i); face(a, c, d, i);
    }
    if (caps) for (const [r, up] of [[rings[0], 0], [rings[rings.length - 1], 1]]) {
      const m = [r[4] || 0, r[0], r[3] || 0];
      for (let k = 0; k < sides; k++) up ? face(m, at(r, k), at(r, k + 1), rings.length - 2) : face(m, at(r, k + 1), at(r, k), 0);
    }
  }
  // Tubo continuo por varios puntos, con un radio en cada uno (brazos, piernas, asas, cables).
  sweep(pts, radii, rgb, sides = 8, caps = true) {
    const P = pts.map((p) => new THREE.Vector3(...p)), up = new THREE.Vector3(0, 0, 1), rings = [];
    let u = null;
    P.forEach((p, i) => {
      const t = P[Math.min(P.length - 1, i + 1)].clone().sub(P[Math.max(0, i - 1)]).normalize();
      u = (u || (Math.abs(t.z) > 0.9 ? new THREE.Vector3(1, 0, 0) : up.clone())).addScaledVector(t, -(u || up).dot(t)).normalize();
      const v = t.clone().cross(u), r = radii[i];
      rings.push(Array.from({ length: sides }, (_, k) => { const a = k / sides * Math.PI * 2; return p.clone().addScaledVector(u, Math.cos(a) * r).addScaledVector(v, Math.sin(a) * r); }));
    });
    const face = (a, b, c, i) => { const n = b.clone().sub(a).cross(c.clone().sub(a)).normalize(); if (n.lengthSq() > 0.5) this.tri(a.toArray(), b.toArray(), c.toArray(), shadeOf(rgb, n, (a.y + b.y + c.y) / 3, i)); };
    for (let i = 0; i + 1 < P.length; i++) for (let k = 0; k < sides; k++) {
      const m = (k + 1) % sides, [a, b, c, d] = [rings[i][k], rings[i][m], rings[i + 1][m], rings[i + 1][k]];
      face(a, b, c, i); face(a, c, d, i);
    }
    if (caps) for (let k = 0; k < sides; k++) { const m = (k + 1) % sides, e = P.length - 1; face(P[0], rings[0][m], rings[0][k], 0); face(P[e], rings[e][k], rings[e][m], e - 1); }
  }
  // Caja con el canto de arriba matado: aparatos, muebles.
  cbox(w, h, d, x, y, z, rgb, c = 0.008) {             // y = altura de la base
    const r = (yy, k) => [[-w / 2 + k, yy, -d / 2 + k], [w / 2 - k, yy, -d / 2 + k], [w / 2 - k, yy, d / 2 - k], [-w / 2 + k, yy, d / 2 - k]].map(([a, b, e]) => [a + x, b + y, e + z]);
    const R = [r(0, 0), r(h - c, 0), r(h, c)], K = [0.72, 1, 0.72, 1];
    for (let i = 0; i < 2; i++) for (let k = 0; k < 4; k++) { const m = (k + 1) % 4; this.quad(R[i][m], R[i][k], R[i + 1][k], R[i + 1][m], rgb.map((v) => v * (i ? 1.7 : K[k]))); }
    this.quad(R[2][3], R[2][2], R[2][1], R[2][0], rgb.map((v) => v * 1.3));
  }
  cushion(w, h, d, x, y, z, rgb, square = 0.45) {      // almohada, colchón, edredón: blando y casi cuadrado
    const g = new THREE.SphereGeometry(1, 20, 10), p = g.attributes.position, f = (v) => Math.sign(v) * Math.abs(v) ** square;
    for (let i = 0; i < p.count; i++) p.setXYZ(i, x + f(p.getX(i)) * w / 2, y + f(p.getY(i)) * h / 2, z + f(p.getZ(i)) * d / 2);
    this.add(g, (n) => rgb.map((c) => c * (0.85 + 0.25 * n.y)));
  }
  lathe(profile, place, rgb, sides = 18) {             // torneado con el eje donde diga place(geo)
    const g = new THREE.LatheGeometry(profile.map(([r, y]) => new THREE.Vector2(r, y)), sides);
    place(g); this.add(g, (n, y) => shadeOf(rgb, n, y, 0, false));
  }
  // Caras que forman menos de `crease` grados se ven como una superficie curva; las demás, con arista.
  geometry(crease = 42) {
    const P = this.pos, C = this.col, n = P.length / 3, N = new Float32Array(P.length), col = new Float32Array(C), at = new Map();
    const F = new Float32Array(P.length / 3);                                                 // normal de cada cara, sin normalizar (pesa su área)
    for (let f = 0; f < n / 3; f++) {
      const i = f * 9, ax = P[i + 3] - P[i], ay = P[i + 4] - P[i + 1], az = P[i + 5] - P[i + 2], bx = P[i + 6] - P[i], by = P[i + 7] - P[i + 1], bz = P[i + 8] - P[i + 2];
      F[f * 3] = ay * bz - az * by; F[f * 3 + 1] = az * bx - ax * bz; F[f * 3 + 2] = ax * by - ay * bx;
    }
    const L = new Float32Array(n / 3); for (let f = 0; f < L.length; f++) L[f] = Math.hypot(F[f * 3], F[f * 3 + 1], F[f * 3 + 2]) || 1e-12;
    const q = (v) => Math.round(v * 5000), min = Math.cos(crease * Math.PI / 180);
    const key = (v) => {                               // mismo punto → mismo número (mucho más rápido que un texto)
      const a = q(P[v * 3]), b = q(P[v * 3 + 1]), c = q(P[v * 3 + 2]);
      return ((Math.imul(a, 73856093) ^ Math.imul(b, 19349663) ^ Math.imul(c, 83492791)) >>> 0) * 1048576 + ((Math.imul(a, 2654435) + Math.imul(b, 40503) + Math.imul(c, 65599)) & 1048575);
    };
    if (crease > 0) for (let v = 0; v < n; v++) { const k = key(v), l = at.get(k); if (l) l.push(v); else at.set(k, [v]); }
    const smooth = (v, list) => {
      const f = Math.floor(v / 3), fx = F[f * 3], fy = F[f * 3 + 1], fz = F[f * 3 + 2], r = C[v * 3], g = C[v * 3 + 1], b = C[v * 3 + 2], tol = 0.3 * Math.max(r, g, b, 0.004);
      let x = 0, y = 0, z = 0, cr = 0, cg = 0, cb = 0, m = 0;
      for (const u of list) {
        const e = Math.floor(u / 3), dot = fx * F[e * 3] + fy * F[e * 3 + 1] + fz * F[e * 3 + 2];
        if (dot < min * L[f] * L[e]) continue;
        x += F[e * 3]; y += F[e * 3 + 1]; z += F[e * 3 + 2];
        const R = C[u * 3], G = C[u * 3 + 1], B = C[u * 3 + 2];                                // el sombreado se funde; dos colores distintos, no
        if (Math.abs(R - r) < tol && Math.abs(G - g) < tol && Math.abs(B - b) < tol) { cr += R; cg += G; cb += B; m++; }
      }
      const l = Math.hypot(x, y, z) || 1; N[v * 3] = x / l; N[v * 3 + 1] = y / l; N[v * 3 + 2] = z / l;
      if (m) { col[v * 3] = cr / m; col[v * 3 + 1] = cg / m; col[v * 3 + 2] = cb / m; }
    };
    if (crease > 0) for (const list of at.values()) for (const v of list) smooth(v, list);
    else for (let v = 0; v < n; v++) { const f = Math.floor(v / 3); for (let j = 0; j < 3; j++) N[v * 3 + j] = F[f * 3 + j] / L[f]; }
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.Float32BufferAttribute(P, 3));
    g.setAttribute("normal", new THREE.BufferAttribute(N, 3));
    g.setAttribute("color", new THREE.BufferAttribute(col, 3));
    return g;
  }
};
