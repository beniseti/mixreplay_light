// Núcleo de efectos (ver lights_core.h). Sin Arduino: compila también en el PC para las pruebas.
#include "lights_core.h"

#include <ctype.h>
#include <math.h>
#include <stdlib.h>
#include <string.h>

namespace rl {

namespace {

constexpr float PI_F = 3.14159265f;
constexpr uint32_t BASE_FADE_MS = 150;   // fundido entre fondos

struct NamedColor {
  const char* name;
  RGB rgb;
};

const NamedColor kColors[] = {
    {"rojo", {255, 0, 0}},      {"red", {255, 0, 0}},        {"verde", {0, 255, 0}},
    {"green", {0, 255, 0}},     {"azul", {0, 80, 255}},      {"blue", {0, 80, 255}},
    {"blanco", {255, 255, 255}}, {"white", {255, 255, 255}}, {"amarillo", {255, 220, 0}},
    {"yellow", {255, 220, 0}},  {"naranja", {255, 120, 0}},  {"orange", {255, 120, 0}},
    {"morado", {150, 0, 255}},  {"purple", {150, 0, 255}},   {"violeta", {150, 0, 255}},
    {"rosa", {255, 60, 160}},   {"pink", {255, 60, 160}},    {"cian", {0, 230, 255}},
    {"cyan", {0, 230, 255}},    {"magenta", {255, 0, 255}},  {"negro", {0, 0, 0}},
    {"black", {0, 0, 0}},
};

bool ieq(const char* a, const char* b) {
  while (*a && *b) {
    if (tolower((unsigned char)*a) != tolower((unsigned char)*b)) return false;
    ++a;
    ++b;
  }
  return *a == *b;
}

inline float clamp01(float v) { return v < 0 ? 0 : (v > 1 ? 1 : v); }

inline RGB scale(RGB c, float k) {
  k = clamp01(k);
  return RGB{(uint8_t)(c.r * k + 0.5f), (uint8_t)(c.g * k + 0.5f), (uint8_t)(c.b * k + 0.5f)};
}

inline RGB mix(RGB a, RGB b, float k) {
  k = clamp01(k);
  return RGB{(uint8_t)(a.r + (b.r - a.r) * k + 0.5f), (uint8_t)(a.g + (b.g - a.g) * k + 0.5f),
             (uint8_t)(a.b + (b.b - a.b) * k + 0.5f)};
}

RGB hsv(float h, float s, float v) {
  h -= floorf(h);
  int i = (int)(h * 6);
  float f = h * 6 - i, p = v * (1 - s), q = v * (1 - f * s), t = v * (1 - (1 - f) * s);
  float r, g, b;
  switch (i % 6) {
    case 0: r = v, g = t, b = p; break;
    case 1: r = q, g = v, b = p; break;
    case 2: r = p, g = v, b = t; break;
    case 3: r = p, g = q, b = v; break;
    case 4: r = t, g = p, b = v; break;
    default: r = v, g = p, b = q; break;
  }
  return RGB{(uint8_t)(r * 255), (uint8_t)(g * 255), (uint8_t)(b * 255)};
}

// Pseudoaleatorio estable (0..1) para los destellos.
inline float hash01(uint32_t a, uint32_t b) {
  uint32_t x = a * 0x9E3779B1u ^ (b + 0x7F4A7C15u) * 0x85EBCA77u;
  x ^= x >> 15;
  x *= 0x2C1B3C6Du;
  x ^= x >> 12;
  x *= 0x297A2D39u;
  x ^= x >> 15;
  return (x & 0xFFFFFF) / 16777216.0f;
}

inline float beatMs(float bpm) { return 60000.0f / (bpm > 1 ? bpm : 128.0f); }

}  // namespace

// ---------------------------------------------------------------------------
Fx parseFx(const char* n) {
  if (!n) return Fx::None;
  struct { const char* name; Fx fx; } table[] = {
      {"color", Fx::Color},   {"off", Fx::Off},         {"pulse", Fx::Pulse},
      {"breathe", Fx::Breathe}, {"alternate", Fx::Alternate}, {"chase", Fx::Chase},
      {"wave", Fx::Wave},     {"twinkle", Fx::Twinkle}, {"flash", Fx::Flash},
      {"strobe", Fx::Strobe}, {"rainbow", Fx::Rainbow}, {"build", Fx::Build}, {"prebuild", Fx::Prebuild},
      {"build_light", Fx::BuildLight}, {"buildlight", Fx::BuildLight}, {"follow", Fx::Follow}, {"jump", Fx::Jump},
      {"melody", Fx::Melody}, {"kicks", Fx::Kicks}, {"roll", Fx::Roll}, {"rise", Fx::Rise},
      {"identify", Fx::Identify}, {"identificar", Fx::Identify}, {"layout", Fx::Layout}, {"map", Fx::Map},
      {"last", Fx::Last}, {"ultimo", Fx::Last},
      {"brightness", Fx::Brightness}, {"brillo", Fx::Brightness},
      {"sync", Fx::Sync},
      {"mic", Fx::Mic}, {"microfono", Fx::Mic},
  };
  for (auto& e : table)
    if (ieq(n, e.name)) return e.fx;
  return Fx::Unknown;
}

// --- efectos que siguen el tema (pedidos por el usuario, 23 dic 2026) ---------------------------
void Levels::parse(const char* t) {
  n = 0;
  for (; t && *t && n < MAX; ++t) {
    char c = *t;
    int d = c >= '0' && c <= '9' ? c - '0' : c >= 'a' && c <= 'f' ? c - 'a' + 10 : c >= 'A' && c <= 'F' ? c - 'A' + 10 : -1;
    if (d < 0) continue;
    if (n & 1) v[n >> 1] = (uint8_t)(v[n >> 1] | d);
    else v[n >> 1] = (uint8_t)(d << 4);
    ++n;
  }
}

float melodyLevel(const Levels& l, float x) {          // 4 niveles por beat, unidos con una línea
  if (!l.n) return 0.5f - 0.5f * cosf(2 * PI_F * x / 4);
  float p = x * 4 - 0.5f;
  if (p < 0) p = 0;
  uint32_t i = (uint32_t)p;
  float f = p - i;
  return (l.at(i % l.n) * (1 - f) + l.at((i + 1) % l.n) * f) / 15.0f;
}

float kickLevel(const Levels& l, float x, bool& offBeat) {   // el último golpe, que se apaga en 0,8 beats
  float p = x > 0 ? x * 4 : 0;
  uint32_t i = (uint32_t)p;
  offBeat = false;
  for (uint32_t k = 0; k < 4 && k <= i; ++k) {
    uint32_t j = i - k;
    uint8_t v = l.n ? l.at(j % l.n) : (j % 4 ? 0 : 15);
    if (!v) continue;
    float d = 1 - (p - j) / 3.2f;
    offBeat = j % 4 != 0;
    return d > 0 ? v / 15.0f * d * d : 0.0f;
  }
  return 0;
}

float rollStroke(const Levels& l, float x, float total, uint32_t& stroke) {
  if (x < 0) x = 0;
  uint32_t b = (uint32_t)x;
  float p = total > 0 ? x / total : 0;
  int r = l.n ? l.at(b < l.n ? b : l.n - 1u) : (p < 0.4f ? 1 : p < 0.7f ? 2 : p < 0.9f ? 4 : 8);
  stroke = 0;
  if (!r) return 0;
  float s = (x - b) * r;
  uint32_t k = (uint32_t)s;
  float d = 1 - (s - k);
  stroke = b * 16 + k;
  return d * sqrtf(d);
}

float riseLevel(const Levels& l, float x) {            // sube de golpe y baja con una línea; sin dibujo, late en cada beat
  static const uint8_t beat[4] = {12, 6, 3, 1};
  float p = x > 0 ? x * 4 : 0;
  uint32_t i = (uint32_t)p;
  float a = l.n ? l.at(i % l.n) : beat[i % 4], b = l.n ? l.at((i + 1) % l.n) : beat[(i + 1) % 4];
  return (a - (b < a ? (a - b) * (p - i) : 0)) / 15.0f;
}

float riseLight(const Levels& l, float x, float beats, float from, float to, float floor, float d, float& fresh) {
  if (x < 0) x = 0;
  float cur = floorf(x), ph = x - cur, v = riseLevel(l, x);
  auto step = [&](float k) { return from + (to - from) * clamp01(k / beats); };
  float done = step(cur + clamp01(ph * 4)), reach = done + 0.45f * v * (1 - done);   // lo que suena empuja el avance
  float k = clamp01((reach * 1.1f - d) / 0.1f);
  fresh = d > step(cur) ? 0.6f * (1 - ph) * (1 - ph) : 0;
  float lo = floor + 0.35f * done * (1 - floor);         // cuanto más cerrada, menos se apaga entre golpes
  return k * (lo + (1 - lo) * v) * (0.45f + 0.55f * done);
}

bool parseColor(const char* t, RGB& out) {
  if (!t) return false;
  while (*t == ' ') ++t;
  for (auto& c : kColors) {
    if (ieq(t, c.name)) {
      out = c.rgb;
      return true;
    }
  }
  if (*t == '#') ++t;
  if (strlen(t) == 6) {
    char* end = nullptr;
    unsigned long v = strtoul(t, &end, 16);
    if (end && *end == 0) {
      out = RGB{(uint8_t)(v >> 16), (uint8_t)(v >> 8), (uint8_t)v};
      return true;
    }
  }
  return false;
}

int sanitizeLayout(StripLayout* strips, int n) {
  if (n > MAX_STRIPS) n = MAX_STRIPS;
  if (n < 1) n = 1;
  int zones = 0;
  for (int i = 0; i < n; ++i) {
    StripLayout& l = strips[i];
    if (l.pixels < 1) l.pixels = 1;
    if (l.pixels > MAX_PIXELS) l.pixels = MAX_PIXELS;
    if (l.segments < 1) l.segments = 1;
    if (l.segments > MAX_SECTIONS) l.segments = MAX_SECTIONS;
    if (l.segments > l.pixels) l.segments = (uint8_t)l.pixels;
    if (zones + l.segments > MAX_LOCAL_ZONES) l.segments = (uint8_t)(MAX_LOCAL_ZONES - zones);
    if (l.segments == 0) return i;   // no caben más zonas
    zones += l.segments;
  }
  return n;
}

uint8_t brightnessFromPercent(float pct) {
  if (pct <= 0) return 0;
  if (pct > 100) pct = 100;
  float v = 255.0f * (pct / 100.0f) * (pct / 100.0f);
  return (uint8_t)(v < 1 ? 1 : (v > 255 ? 255 : v + 0.5f));
}

// Brillo de salida (0..255) que deja w vatios justo por debajo de max (hacia abajo: nunca se pasa).
static uint8_t wattsScale(float w, float max) {
  if (max <= 0 || w <= max) return 255;
  int k = (int)(256.0f * max / w) - 1;
  return (uint8_t)(k < 0 ? 0 : k);
}

bool powerScale(const RGB* const* out, const StripLayout* strips, int n, float maxWatts, float stripWatts,
                float pixelWatts, uint8_t* scale, float* watts, float idleWatts) {
  float asked = 0, total = 0, idle = 0;                       // lo que pide la imagen y lo que queda tras el paso 1
  for (int s = 0; s < n; ++s) {
    uint32_t sum = 0;                               // suma de canales (0..255 cada uno)
    for (int i = 0; i < strips[s].pixels; ++i) sum += out[s][i].r + out[s][i].g + out[s][i].b;
    float w = sum * (pixelWatts / (3.0f * 255.0f));
    scale[s] = wattsScale(w, stripWatts);
    asked += w;
    idle += strips[s].pixels * idleWatts;
    total += w * (scale[s] + 1) / 256.0f;
  }
  if (watts) *watts = asked + idle;
  // Lo que gastan los chips en reposo no baja con el brillo: se quita antes del límite (0 = sin límite).
  float room = maxWatts > 0 ? (maxWatts - idle > 1.0f ? maxWatts - idle : 1.0f) : 0;
  int all = wattsScale(total, room) + 1;
  bool limited = false;
  for (int s = 0; s < n; ++s) {
    int k = ((scale[s] + 1) * all) / 256 - 1;
    scale[s] = (uint8_t)(k < 0 ? 0 : k);
    if (scale[s] < 255) limited = true;
  }
  return limited;
}

bool bootDot(int strip, int i, int pixels) {
  int n = strip + 1;
  return pixels >= 2 * n - 1 ? i % 2 == 0 && i / 2 < n : i < n;
}

ZoneSet parseZones(const char* spec, const StripLayout* strips, int n) {
  uint8_t segs[MAX_STRIPS];
  if (n > MAX_STRIPS) n = MAX_STRIPS;
  for (int i = 0; i < n; ++i) segs[i] = strips[i].segments;
  return parseZones(spec, segs, n);
}

ZoneSet parseZones(const char* spec, const uint8_t* segments, int n) {
  int total = 0;
  for (int i = 0; i < n; ++i) total += segments[i];
  if (total > MAX_ZONES) total = MAX_ZONES;
  ZoneSet m;                                   // aquí las zonas van desde 1; en el conjunto, desde 0
  bool odd = spec && (ieq(spec, "odd") || ieq(spec, "impares"));
  bool even = spec && (ieq(spec, "even") || ieq(spec, "pares"));
  if (odd || even || !spec || !*spec || ieq(spec, "all") || ieq(spec, "todas")) {
    for (int z = even ? 2 : 1; z <= total; z += odd || even ? 2 : 1) m.set(z - 1);
    return m;
  }
  const char* colon = strchr(spec, ':');
  if (colon) {
    char kind[16] = {0};
    size_t len = (size_t)(colon - spec);
    if (len >= sizeof(kind)) return m;
    memcpy(kind, spec, len);
    int k = atoi(colon + 1);
    bool strip = ieq(kind, "strip") || ieq(kind, "tira");
    bool section = ieq(kind, "section") || ieq(kind, "seccion") || ieq(kind, "sección") ||
                   ieq(kind, "segment") || ieq(kind, "segmento");
    if (!strip && !section) return m;
    int z = 1;
    for (int s = 0; s < n; ++s)
      for (int c = 1; c <= segments[s]; ++c, ++z)
        if ((strip && s + 1 == k) || (section && c == k)) m.set(z - 1);
    return m;
  }
  const char* p = spec;   // lista "1,5,9"
  while (*p) {
    while (*p == ' ' || *p == ',') ++p;
    if (!*p) break;
    char* end = nullptr;
    long z = strtol(p, &end, 10);
    if (end == p) return ZoneSet();
    if (z >= 1 && z <= total) m.set((int)z - 1);
    p = end;
  }
  return m;
}

ZoneSet zonesFromList(const int* list, int n, int total) {
  ZoneSet m;
  for (int i = 0; i < n; ++i)
    if (list[i] >= 1 && list[i] <= total) m.set(list[i] - 1);
  return m;
}

static int uniform(StripLayout* out, int strips, int sections, int pixels) {
  if (strips > MAX_STRIPS) strips = MAX_STRIPS;
  for (int i = 0; i < strips; ++i) out[i] = StripLayout{(uint16_t)pixels, (uint8_t)sections, 0};
  return strips;
}

ZoneSet parseZones(const char* spec, int strips, int sections) {
  StripLayout l[MAX_STRIPS];
  int n = uniform(l, strips, sections, MAX_PIXELS);
  return parseZones(spec, l, n);
}

ZoneSet zonesFromList(const int* list, int n, int strips, int sections) {
  return zonesFromList(list, n, strips * sections);
}

// ---------------------------------------------------------------------------
// Formas (vista desde arriba). Misma geometría que layout.py (shape_local) y el simulador.
Shape parseShape(const char* n) {
  if (!n) return Shape::Line;
  if (ieq(n, "arc") || ieq(n, "arco") || ieq(n, "curve")) return Shape::Arc;
  if (ieq(n, "circle") || ieq(n, "circulo") || ieq(n, "ring") || ieq(n, "anillo")) return Shape::Circle;
  if (ieq(n, "corner") || ieq(n, "esquina") || ieq(n, "l")) return Shape::Corner;
  if (ieq(n, "rect") || ieq(n, "rectangle") || ieq(n, "marco")) return Shape::Rect;
  if (ieq(n, "vline") || ieq(n, "vertical")) return Shape::VLine;
  return Shape::Line;
}

void shapeLocal(const StripGeometry& g, float t, float& u, float& v) {
  if (g.reverse) t = 1 - t;
  t = clamp01(t);
  const float L = g.len;
  u = (t - 0.5f) * L;
  v = 0;
  switch ((Shape)g.shape) {
    case Shape::Arc:
    case Shape::Circle: {
      // Arco de `bend` grados (círculo = 360) centrado en su caja; bend > 0 se curva hacia arriba.
      float deg = (Shape)g.shape == Shape::Circle ? 360.0f : fabsf(g.bend);
      if (deg < 1) return;                                   // casi recta
      if (deg > 360) deg = 360;
      float th = deg * PI_F / 180.0f, r = L / th, ph = (t - 0.5f) * th;
      float sg = ((Shape)g.shape == Shape::Arc && g.bend < 0) ? -1.0f : 1.0f;
      u = r * sinf(ph);
      v = sg * (r * (1 + cosf(th / 2)) / 2 - r * cosf(ph));
      return;
    }
    case Shape::Corner: {
      // Recta, giro de `bend` grados (90 = esquina en L) en `split` del largo, y recta.
      float sp = g.split < 0.05f ? 0.05f : (g.split > 0.95f ? 0.95f : g.split);
      float be = g.bend * PI_F / 180.0f, cb = cosf(be), sb = sinf(be);
      float cxu = sp * L + (1 - sp) * L * cb;                // tercer vértice
      float cxv = (1 - sp) * L * sb;
      float minU = 0 < cxu ? 0 : cxu, maxU = sp * L > cxu ? sp * L : cxu;
      float minV = 0 < cxv ? 0 : cxv, maxV = 0 > cxv ? 0 : cxv;
      if (t <= sp) {
        u = t * L;
        v = 0;
      } else {
        u = sp * L + (t - sp) * L * cb;
        v = (t - sp) * L * sb;
      }
      u -= (minU + maxU) / 2;
      v -= (minV + maxV) / 2;
      return;
    }
    case Shape::Rect: {
      // Marco de proporción `ratio` (ancho/alto): arriba →, derecha ↓, abajo ←, izquierda ↑.
      float k = g.ratio < 0.1f ? 0.1f : (g.ratio > 10 ? 10 : g.ratio);
      float w = L * k / (2 * (k + 1)), h = L / (2 * (k + 1)), d = t * L;
      if (d <= w) {
        u = -w / 2 + d;
        v = -h / 2;
      } else if (d <= w + h) {
        u = w / 2;
        v = -h / 2 + (d - w);
      } else if (d <= 2 * w + h) {
        u = w / 2 - (d - w - h);
        v = h / 2;
      } else {
        u = -w / 2;
        v = h / 2 - (d - 2 * w - h);
      }
      return;
    }
    case Shape::VLine:                                     // vertical: un punto visto desde arriba
      u = 0;
      v = 0;
      return;
    case Shape::Line:
    default:
      return;
  }
}

// ---------------------------------------------------------------------------
void Engine::begin(int strips, int sections, int pixelsPerStrip) {
  StripLayout l[MAX_STRIPS];
  int n = uniform(l, strips < 1 ? 1 : strips, sections, pixelsPerStrip);
  setLayout(l, n);
}

void Engine::setLayout(const StripLayout* strips, int n) {
  StripLayout l[MAX_STRIPS] = {};
  if (n > MAX_STRIPS) n = MAX_STRIPS;
  for (int i = 0; i < n; ++i) l[i] = strips[i];
  n = sanitizeLayout(l, n);
  strips_ = n;
  zones_n_ = 0;
  totalPixels_ = 0;
  for (int i = 0; i < MAX_STRIPS; ++i) {
    layout_[i] = i < n ? l[i] : StripLayout{0, 0, 0};
    zoneStart_[i] = zones_n_;
    zones_n_ += layout_[i].segments;
    totalPixels_ += layout_[i].pixels;
  }
  zoneStart_[MAX_STRIPS] = zones_n_;
  for (auto& z : zones_) z = Zone();
  globalSet_ = false;                  // la numeración común llega después (setGlobal)
  if (!geomSet_) defaultGeometry();
  computeCenters();
}

void Engine::defaultGeometry() {
  for (int s = 0; s < MAX_STRIPS; ++s) {
    geom_[s] = StripGeometry{0.5f, (s + 1.0f) / (strips_ + 1.0f), 0.0f, 0.6f, false, 0, 0.0f, 0.5f, 2.0f, 0.0f};
    cos_[s] = 1.0f;
    sin_[s] = 0.0f;
  }
}

void Engine::setGeometry(const StripGeometry* g, int n) {
  if (n > MAX_STRIPS) n = MAX_STRIPS;
  defaultGeometry();
  for (int s = 0; s < n; ++s) {
    geom_[s] = g[s];
    if (geom_[s].len < 0) geom_[s].len = 0;
    if (!(geom_[s].gap > 0)) geom_[s].gap = 0;
    if (geom_[s].shape > (uint8_t)Shape::VLine) geom_[s].shape = 0;
    cos_[s] = cosf(geom_[s].angle * PI_F / 180.0f);
    sin_[s] = sinf(geom_[s].angle * PI_F / 180.0f);
  }
  geomSet_ = true;
  computeCenters();
}

void Engine::setGlobal(const uint8_t* segments, int n, int zone0, const uint16_t* cx, int ncx,
                       int totalStrips, int totalZones) {
  globalSet_ = n > 0 && segments;
  if (globalSet_) {
    if (n > MAX_GLOBAL_STRIPS) n = MAX_GLOBAL_STRIPS;
    gStrips_ = totalStrips > n ? (totalStrips > MAX_GLOBAL_STRIPS ? MAX_GLOBAL_STRIPS : totalStrips) : n;
    gZones_ = 0;
    for (int i = 0; i < MAX_GLOBAL_STRIPS; ++i) {      // las que faltan llegan con addGlobal
      gSegs_[i] = i < n ? segments[i] : 0;
      gZones_ += gSegs_[i];
    }
    if (totalZones > gZones_) gZones_ = totalZones;
    if (gZones_ > MAX_ZONES) gZones_ = MAX_ZONES;
    zone0_ = zone0 < 0 ? 0 : zone0;
    if (zone0_ + zones_n_ > gZones_) zone0_ = gZones_ - zones_n_ < 0 ? 0 : gZones_ - zones_n_;
    for (auto& z : zones_) z = Zone();
  }
  computeCenters();                                    // centros propios (y numeración local si n = 0)
  if (globalSet_)
    for (int z = 0; z < gZones_; ++z)
      gCx_[z] = (cx && z < ncx) ? cx[z] : (z >= zone0_ && z < zone0_ + zones_n_ ? gCx_[z] : 500);
}

void Engine::addGlobal(int stripAt, const uint8_t* segments, int n, int zoneAt, const uint16_t* cx, int ncx) {
  if (!globalSet_ || stripAt < 0 || zoneAt < 0) return;
  for (int i = 0; i < n && stripAt + i < gStrips_; ++i) gSegs_[stripAt + i] = segments[i];
  for (int i = 0; i < ncx && zoneAt + i < gZones_; ++i) gCx_[zoneAt + i] = cx[i];
}

void Engine::applyLayout(const Command& c) {
  if (c.layoutCount) setLayout(c.layout, c.layoutCount);
  if (c.hasGeometry) setGeometry(c.geometry, c.layoutCount);
  setGlobal(c.globalSegs, c.globalCount, c.zone0, c.cx, c.cxCount, c.totalStrips, c.totalZones);
}

float Engine::pathLen(int strip) const {
  const StripGeometry& g = geom_[strip];
  int segs = layout_[strip].segments > 1 ? layout_[strip].segments : 1;
  return g.len + g.gap * (segs - 1);
}

float Engine::pixelT(int strip, float p) const {
  const StripLayout& l = layout_[strip];
  const StripGeometry& g = geom_[strip];
  int n = l.pixels ? l.pixels : 1;
  if (g.gap <= 0 || l.segments <= 1) return p / n;
  int i = (int)p;
  if (i > n - 1) i = n - 1;
  if (i < 0) i = 0;
  int c = 0;
  while (c + 1 < l.segments && segmentStart(strip, c + 1) <= i) ++c;
  float total = pathLen(strip);
  return total > 0 ? (p / n * g.len + c * g.gap) / total : p / n;
}

float Engine::stageX(int strip, float t) const {
  StripGeometry g = geom_[strip];
  g.len = pathLen(strip);
  float u, v;
  shapeLocal(g, t, u, v);
  float sx = g.x + cos_[strip] * u - sin_[strip] * v;
  return sx < 0 ? 0 : (sx > 1 ? 1 : sx);
}

void Engine::computeStrip(int s) {
  const StripLayout& l = layout_[s];
  for (int i = 0; i < l.pixels && i < MAX_PIXELS; ++i)
    sx_[s][i] = (uint16_t)(stageX(s, pixelT(s, i + 0.5f)) * 65535.0f + 0.5f);
}

void Engine::computeCenters() {
  // x de cada luz (tabla: las formas curvas no se recalculan en cada fotograma) y de cada zona.
  if (!globalSet_) {
    gStrips_ = strips_;
    gZones_ = zones_n_;
    zone0_ = 0;
    for (int s = 0; s < MAX_GLOBAL_STRIPS; ++s) gSegs_[s] = s < strips_ ? layout_[s].segments : 0;
  }
  for (int s = 0; s < strips_; ++s) {
    computeStrip(s);
    const StripLayout& l = layout_[s];
    for (int c = 0; c < l.segments; ++c) {
      float t = pixelT(s, (segmentStart(s, c) + segmentStart(s, c + 1)) * 0.5f);
      int z = zone0_ + zoneStart_[s] + c;
      if (z < MAX_ZONES) gCx_[z] = (uint16_t)(stageX(s, t) * 1000.0f + 0.5f);
    }
  }
}

bool Engine::hasOverlay(int zone, uint32_t now) const {
  const Overlay& o = zones_[zone - zone0_].ov;
  return o.fx != Fx::None && (uint32_t)(now - o.start) < o.durMs;
}

void Engine::applySync(const Command& c, uint32_t now) {
  // Re-alinea el reloj de beats de los fondos rítmicos sin cambiar efecto ni color.
  float bpm = c.bpm > 1 ? c.bpm : 128.0f;
  float newBeat = beatMs(bpm);
  int64_t anchor = (int64_t)now - (int64_t)((c.phase > 0 ? c.phase : 0) * newBeat);
  for (int zi = 0; zi < zones_n_; ++zi) {
    Base& b = zones_[zi].base;
    if (b.mode == Mode::Solid || b.mode == Mode::Breathe) continue;
    float oldBeat = beatMs(b.bpm);
    int64_t beats = llroundf((float)(anchor - (int64_t)b.since) / oldBeat);
    b.since = (uint32_t)(anchor - (int64_t)(beats * newBeat));
    b.bpm = bpm;
  }
  lastSyncBpm_ = bpm;
}

int Engine::storeLevels(const Levels& l) {
  if (!l.n) return -1;
  int slot = -1;
  for (int t = 0; t < PATTERNS && slot < 0; ++t) {       // el primero que no use ninguna zona
    int p = (nextPat_ + t) % PATTERNS;
    bool used = false;
    for (int z = 0; z < zones_n_ && !used; ++z)
      used = zones_[z].base.pat == p || zones_[z].prev.pat == p || zones_[z].ov.pat == p;
    if (!used) slot = p;
  }
  if (slot < 0) slot = nextPat_;
  nextPat_ = (slot + 1) % PATTERNS;
  pats_[slot] = l;
  return slot;
}

// Efectos de fondo: se quedan puestos hasta el siguiente.
static bool isBackground(Fx fx) {
  return fx == Fx::Color || fx == Fx::Off || fx == Fx::Pulse || fx == Fx::Breathe || fx == Fx::Alternate ||
         fx == Fx::Chase || fx == Fx::Wave || fx == Fx::Twinkle || fx == Fx::Jump || fx == Fx::Melody ||
         fx == Fx::Kicks;
}

void Engine::apply(const Command& c, uint32_t now) {
  ++applied_;
  // `sync` con efecto (`set` y su número): solo para las zonas que no lo tienen, porque no les llegó.
  const bool repeat = c.fx == Fx::Sync;
  const Fx fx = repeat ? c.set : c.fx;
  auto missing = [&](int local) {
    uint32_t have = zones_[local].n;           // un número mayor es de un efecto posterior: no se toca
    return c.zoneMask.test(zone0_ + local) && (have == 0 || (int32_t)(c.n - have) > 0);
  };
  if (repeat) {
    applySync(c, now);
    bool any = false;
    for (int z = 0; c.n && isBackground(fx) && z < zones_n_ && !any; ++z) any = missing(z);
    if (!any) return;
    ++recovered_;
  }
  if (c.fx == Fx::Layout) {
    applyLayout(c);
    return;
  }
  if (c.fx == Fx::Map) {
    addGlobal(c.stripAt, c.globalSegs, c.globalCount, c.zoneAt, c.cx, c.cxCount);
    return;
  }
  if (c.fx == Fx::Brightness || c.fx == Fx::Mic) return;     // los aplica main.cpp
  float bpm = c.bpm > 1 ? c.bpm : 128.0f;
  // `phase`: punto del beat (0..1) en que se aplica → el reloj de beats empieza antes.
  uint32_t t0 = c.phase >= 0 ? now - (uint32_t)(c.phase * beatMs(bpm)) : now;
  int total = zoneCount();
  bool follows = fx == Fx::Melody || fx == Fx::Kicks || fx == Fx::Roll || fx == Fx::Rise;
  int8_t pat = follows ? (int8_t)storeLevels(c.levels) : (int8_t)-1;
  for (int local = 0; local < zones_n_; ++local) {         // solo las zonas de esta placa
    int zi = zone0_ + local;
    if (!c.zoneMask.test(zi) || (repeat && !missing(local))) continue;
    // Persecución: orden de las zonas de izquierda a derecha en la sala (diseñador de escenario),
    // contando las de todas las placas (cada placa calcula lo mismo y dibuja solo las suyas).
    // `scope` (decisión del usuario): 1 = solo las zonas de esta placa, 2 = solo las de la misma tira.
    int myStrip = localStripOf(zi);
    auto same = [&](int zj) {
      if (c.scope == 1) return localStripOf(zj) >= 0;
      if (c.scope == 2) return myStrip >= 0 && localStripOf(zj) == myStrip;
      return true;
    };
    int pos = 0, count = 0;
    for (int zj = 0; fx == Fx::Chase && zj < total; ++zj) {
      if (!c.zoneMask.test(zj) || !same(zj)) continue;
      ++count;
      if (c.scope == 2 ? zj < zi : (gCx_[zj] < gCx_[zi] || (gCx_[zj] == gCx_[zi] && zj < zi))) ++pos;
    }
    Zone& z = zones_[local];
    auto setBase = [&](Base b) {
      z.prev = z.base;
      b.since = t0;
      z.base = b;
      z.baseAt = now;
      if (c.n) z.n = c.n;
      z.ov.fx = Fx::None;
      z.ov.pat = -1;
    };
    auto over = [&](Fx kind, uint32_t dflt, RGB dfltColor) {
      z.ov.fx = kind;
      z.ov.start = now;
      z.ov.durMs = c.durMs ? c.durMs : dflt;
      z.ov.color = c.hasColor ? c.color : dfltColor;
      z.ov.hz = c.hz > 0 ? c.hz : 12;
      z.ov.speed = c.speed > 0 ? c.speed : 0.5f;
      z.ov.boost = c.boost >= 0 ? (int16_t)brightnessFromPercent(c.boost) : (int16_t)-1;
      z.ov.bpm = bpm;
      z.ov.beats = c.beats > 0 ? c.beats : 2;
      z.ov.endBeats = c.endBeats > 0 ? c.endBeats : 0.5f;
      z.ov.accelBeats = c.accelBeats >= 0 ? c.accelBeats : 2;
      z.ov.strobeBeats = c.strobeBeats >= 0 ? c.strobeBeats : 0.5f;
      z.ov.pat = kind == Fx::Roll || kind == Fx::Rise ? pat : (int8_t)-1;
      z.ov.color2 = c.hasColor2 ? c.color2 : z.ov.color;
      z.ov.from = clamp01(c.startPct / 100);
      z.ov.to = clamp01(c.endPct / 100);
      z.ov.floor = c.floor >= 0 ? clamp01(c.floor) : 0.2f;
    };
    auto clearBase = [&]() {
      Base off;
      off.mode = Mode::Solid;
      off.color = RGB{0, 0, 0};
      setBase(off);
    };
    Base b;
    b.bpm = bpm;
    b.floor = c.floor > 1 ? 1.0f : c.floor;
    b.color = c.hasColor ? c.color : RGB{0, 80, 255};
    b.color2 = c.hasColor2 ? c.color2 : RGB{0, 0, 0};
    b.split = c.split;
    b.maxPct = c.maxPct;
    b.stripsPct = c.stripsPct;
    switch (fx) {
      case Fx::Color: b.mode = Mode::Solid; setBase(b); break;
      case Fx::Off: b.mode = Mode::Solid; b.color = RGB{0, 0, 0}; setBase(b); break;
      case Fx::Pulse:
        b.mode = Mode::Pulse;
        if (!c.hasColor) b.color = RGB{150, 0, 255};
        setBase(b);
        break;
      case Fx::Breathe:
        b.mode = Mode::Breathe;
        b.periodMs = c.periodMs ? c.periodMs : 4000;
        setBase(b);
        break;
      case Fx::Alternate:
        b.mode = Mode::Alternate;
        if (!c.hasColor) b.color = RGB{150, 0, 255};
        setBase(b);
        break;
      case Fx::Chase:
        b.mode = Mode::Chase;
        if (!c.hasColor) b.color = RGB{255, 120, 0};
        b.beats = c.beats > 0 ? c.beats : 1;
        b.pos = (uint16_t)pos;
        b.count = (uint16_t)(count ? count : 1);
        // Dentro de un círculo o un arco, la luz da vueltas (punto 1 de «Next Step»)
        b.orbit = c.scope == 2 && myStrip >= 0 &&
                  (geom_[myStrip].shape == (uint8_t)Shape::Circle || geom_[myStrip].shape == (uint8_t)Shape::Arc);
        setBase(b);
        break;
      case Fx::Wave:
        b.mode = Mode::Wave;
        b.beats = c.beats > 0 ? c.beats : 4;
        setBase(b);
        break;
      case Fx::Twinkle:
        b.mode = Mode::Twinkle;
        b.density = c.density > 0 ? c.density : 0.15f;
        setBase(b);
        break;
      case Fx::Jump:
        b.mode = Mode::Jump;
        b.jl = (int16_t)(c.jumpLeft >= 0 ? c.jumpLeft : 3);
        b.jr = (int16_t)(c.jumpRight >= 0 ? c.jumpRight : 4);
        b.js = (int16_t)(c.jumpSize >= 1 ? c.jumpSize : 2);
        b.jg = (int16_t)(c.jumpSpace >= 0 ? c.jumpSpace : 4);
        setBase(b);
        break;
      case Fx::Melody:
      case Fx::Kicks:
        b.mode = fx == Fx::Melody ? Mode::Melody : Mode::Kicks;
        if (!c.hasColor && fx == Fx::Kicks) b.color = RGB{150, 0, 255};
        if (!c.hasColor2) b.color2 = b.color;
        b.pat = pat;
        setBase(b);
        break;
      case Fx::Roll: clearBase(); over(Fx::Roll, (uint32_t)(8 * beatMs(bpm)), RGB{255, 255, 255}); break;
      case Fx::Rise:                              // con dibujo, dura lo que él al BPM de verdad
        clearBase();
        over(Fx::Rise, 8000, RGB{0, 80, 255});
        if (c.levels.n >= 4) z.ov.durMs = (uint32_t)(c.levels.n / 4.0f * beatMs(bpm));
        break;
      case Fx::Flash: over(Fx::Flash, 200, RGB{255, 255, 255}); break;
      // Strobe, subidas y arcoíris ocupan las luces: el efecto de fondo anterior se apaga (visto por
      // el usuario: «cuando se hacen algunos efectos el efecto anterior no se apaga»).
      case Fx::Strobe: clearBase(); over(Fx::Strobe, 1000, RGB{255, 255, 255}); break;
      case Fx::Rainbow: clearBase(); over(Fx::Rainbow, 4000, RGB{255, 255, 255}); break;
      case Fx::Build: clearBase(); over(Fx::Build, 8000, RGB{255, 255, 255}); break;
      case Fx::BuildLight: clearBase(); over(Fx::BuildLight, 8000, RGB{0, 80, 255}); break;
      case Fx::Prebuild: clearBase(); over(Fx::Prebuild, 16000, RGB{0, 80, 255}); break;
      case Fx::Follow: clearBase(); over(Fx::Follow, (uint32_t)(4 * beatMs(bpm)), RGB{255, 255, 255}); break;
      case Fx::Identify: over(Fx::Identify, 6000, RGB{255, 255, 255}); break;
      case Fx::Last: over(Fx::Last, 15000, RGB{255, 255, 255}); break;
      case Fx::Unknown:
      default: over(Fx::Unknown, 600, RGB{160, 0, 255}); break;
    }
    // Arranque fuerte (pedido del usuario: «después de strobe → off el efecto tiene que comenzar
    // fuerte y luego ya puede relajar»): destello del color del efecto que se apaga en `punch` beats.
    if (c.punch > 0 && isBackground(fx) && fx != Fx::Off) {
      z.ov.fx = Fx::Flash;
      z.ov.start = now;
      z.ov.durMs = (uint32_t)(c.punch * beatMs(bpm));
      z.ov.color = (b.color.r | b.color.g | b.color.b) ? b.color : RGB{255, 255, 255};
      z.ov.boost = c.boost >= 0 ? (int16_t)brightnessFromPercent(c.boost) : (int16_t)-1;
    }
  }
}

// ---------------------------------------------------------------------------
RGB Engine::baseColor(const Base& b, uint32_t now, int zone, float sx, int strip, uint32_t k, float x) const {
  float bm = beatMs(b.bpm);
  float el = (float)(uint32_t)(now - b.since);
  switch (b.mode) {
    case Mode::Pulse: {                                   // golpe en cada beat que decae
      float ph = fmodf(el, bm) / bm;
      float d = 1 - ph;
      float lo = b.floor >= 0 ? b.floor : 0.25f;
      // `strips_pct`: en cada beat late solo ese % de tiras, al azar; las demás, apagadas
      if (b.stripsPct >= 0 && b.stripsPct < 100) {
        uint32_t beat = (uint32_t)(el / bm);
        if (hash01((uint32_t)(globalStrip0() + strip), beat ^ 0x51u) * 100 >= b.stripsPct) return RGB{0, 0, 0};
      }
      return scale(b.color, lo + (1 - lo) * d * d * d);
    }
    case Mode::Breathe: {
      float ph = fmodf(el, (float)b.periodMs) / b.periodMs;
      return scale(b.color, 0.15f + 0.85f * (0.5f - 0.5f * cosf(ph * 2 * PI_F)));
    }
    case Mode::Alternate: {                               // pares e impares se turnan en cada beat
      uint32_t beat = (uint32_t)(el / bm);
      float ph = fmodf(el, bm) / bm;
      // `split`: 0 = partes pares/impares, 1 = mitad de las tiras de la placa, 2 = mitad de la sala
      uint32_t half = b.split == 2 ? (gCx_[zone] < 500 ? 0u : 1u)
                    : b.split == 1 ? (strip * 2 < strips_ ? 0u : 1u) : (uint32_t)(zone + 1);
      bool mine = (half + beat) % 2 == 0;
      // Sin `floor`: la parte que no toca, apagada (pedido del usuario); la que toca baja hasta 35 %
      float lo = b.floor >= 0 ? b.floor : 0.35f, off = b.floor >= 0 ? b.floor : 0.0f;
      return mine ? scale(b.color, lo + (1 - lo) * (1 - ph) * (1 - ph)) : scale(b.color2, off);
    }
    case Mode::Chase: {                                   // la luz recorre las zonas
      float stepMs = bm * b.beats;
      uint32_t step = (uint32_t)(el / stepMs);
      float ph = fmodf(el, stepMs) / stepMs;
      float lo = b.floor >= 0 ? b.floor : 0.4f, off = b.floor >= 0 ? b.floor : 0.0f;   // resto apagado
      if (b.orbit) {                                      // vuelta entera en `count` pasos, con estela
        float lap = stepMs * b.count;
        float head = fmodf(el, lap) / lap, d = head - x;
        if (d < 0) d += 1;
        const float tail = 0.25f;
        return d < tail ? scale(b.color, lo + (1 - lo) * (1 - d / tail) * (1 - d / tail)) : scale(b.color, off);
      }
      return (step % b.count) == b.pos ? scale(b.color, lo + (1 - lo) * (1 - ph)) : scale(b.color, off);
    }
    case Mode::Wave: {                                    // ola que cruza la sala de izquierda a derecha
      float cycle = bm * b.beats;
      float ph = fmodf(el, cycle) / cycle;
      (void)strip;
      float v = 0.5f + 0.5f * sinf(2 * PI_F * (sx * 1.5f - ph));
      return mix(scale(b.color2, b.floor >= 0 ? b.floor : 0.25f), b.color, v * v);
    }
    case Mode::Twinkle: {                                 // destellos aleatorios sobre fondo tenue
      float half = bm / 2;
      uint32_t slot = (uint32_t)(el / half);
      float ph = fmodf(el, half) / half;
      // Fondo apagado (pedido del usuario: «twinkle tiene demasiada luz de fondo»); `floor` lo enciende.
      float lo = b.floor >= 0 ? b.floor : 0.0f;
      RGB bg = scale(b.color2, lo * (0.8f + 0.2f * sinf(el / 900.0f + k)));
      float dens = b.maxPct >= 0 && b.maxPct / 100 < b.density ? b.maxPct / 100 : b.density;   // tope de luces
      return hash01(k, slot) < dens ? mix(bg, b.color, 1 - ph) : bg;
    }
    case Mode::Jump: {     // grupos de luces fijas que en cada beat saltan a la izquierda y luego a la derecha
      uint32_t n = (uint32_t)(el / bm);
      float ph = fmodf(el, bm) / bm;
      int32_t off = (int32_t)(n / 2) * (b.jr - b.jl) - ((n & 1) ? b.jl : 0);
      int32_t period = b.js + b.jg;
      if (period < 1) period = 1;
      int32_t m = ((int32_t)k - off) % period;
      if (m < 0) m += period;
      if (m >= b.js) return scale(b.color2, b.floor >= 0 ? b.floor : 0.0f);
      return scale(b.color, 0.6f + 0.4f * (1 - ph) * (1 - ph));   // golpe en cada salto
    }
    case Mode::Melody: {   // el brillo sigue la melodía; los dos colores se cruzan despacio por la sala
      float beat = el / bm, v = melodyLevel(levels(b.pat), beat), lo = b.floor >= 0 ? b.floor : 0.08f;
      float w = 0.5f + 0.5f * sinf(2 * PI_F * (sx - beat / 16));
      return scale(mix(b.color2, b.color, w), lo + (1 - lo) * v * v);
    }
    case Mode::Kicks: {    // la luz salta en los golpes de verdad (fuera del beat, el otro color)
      bool off;
      float v = kickLevel(levels(b.pat), el / bm, off), lo = b.floor >= 0 ? b.floor : 0.05f;
      return scale(off ? b.color2 : b.color, lo + (1 - lo) * v);
    }
    case Mode::Solid:
    default:
      return b.color;
  }
}

RGB Engine::zoneBase(const Zone& z, uint32_t now, int zone, float sx, int strip, uint32_t k, float x) const {
  uint32_t since = now - z.baseAt;
  RGB cur = baseColor(z.base, now, zone, sx, strip, k, x);
  if (since >= BASE_FADE_MS) return cur;
  return mix(baseColor(z.prev, now, zone, sx, strip, k, x), cur, (float)since / BASE_FADE_MS);
}

int Engine::globalStrip0() const {
  if (!globalSet_) return 0;
  int z = 0;
  for (int s = 0; s < gStrips_; ++s) {
    if (z >= zone0_) return s;
    z += gSegs_[s];
  }
  return gStrips_;
}

int Engine::localStripOf(int zone) const {
  int local = zone - zone0_;
  if (local < 0 || local >= zones_n_) return -1;
  for (int s = 0; s < strips_; ++s)
    if (local < zoneStart_[s + 1]) return s;
  return -1;
}

static inline RGB scale8(RGB c, uint8_t b) {
  return RGB{(uint8_t)((c.r * (b + 1)) >> 8), (uint8_t)((c.g * (b + 1)) >> 8), (uint8_t)((c.b * (b + 1)) >> 8)};
}

// Redoble: en cada golpe, trozos de 2 luces al azar, cada vez más y más fuertes.
float Engine::rollLight(const Overlay& o, uint32_t el, uint32_t k) const {
  float bm = beatMs(o.bpm), p = (float)el / o.durMs;
  uint32_t n;
  float v = rollStroke(levels(o.pat), el / bm, o.durMs / bm, n);
  return hash01(k / 2, n ^ 0x60D1u) < 0.5f + 0.5f * p ? v * (0.55f + 0.45f * p) : 0.0f;
}

// Color final de una luz con la intensidad máxima aplicada. Flash y strobe usan la suya
// (pedido del usuario: que los destellos y el golpe del drop luzcan más que el resto).
RGB Engine::ledColor(const Zone& z, uint32_t now, int zone, int i, int n, float x, float sx, int strip,
                     uint32_t k) const {
  const Overlay& o = z.ov;
  uint32_t el = now - o.start;
  bool hit = (o.fx == Fx::Flash || o.fx == Fx::Strobe || o.fx == Fx::Roll) && el < o.durMs;
  if (!hit) return scale8(ledColorRaw(z, now, zone, i, n, x, sx, strip, k), master_);
  RGB base = scale8(zoneBase(z, now, zone, sx, strip, k, x), master_);
  uint8_t lvl = o.boost >= 0 ? (uint8_t)o.boost : flash_;
  if (lvl < master_) lvl = master_;
  RGB c = scale8(o.color, lvl);
  if (o.fx == Fx::Roll) return scale(c, rollLight(o, el, k));
  float p = (float)el / o.durMs;
  if (o.fx == Fx::Flash) return mix(base, c, powf(1 - p, 1.6f));
  uint32_t halfMs = (uint32_t)(1000.0f / o.hz / 2);
  bool on = halfMs == 0 || (el / halfMs) % 2 == 0;
  return on ? c : scale(base, 0.15f);
}

RGB Engine::ledColorRaw(const Zone& z, uint32_t now, int zone, int i, int n, float x, float sx, int strip,
                        uint32_t k) const {
  (void)n;
  RGB base = zoneBase(z, now, zone, sx, strip, k, x);
  const Overlay& o = z.ov;
  if (o.fx == Fx::None) return base;
  uint32_t el = now - o.start;
  if (el >= o.durMs) return base;
  float p = (float)el / o.durMs;
  switch (o.fx) {
    case Fx::Flash: return mix(base, o.color, powf(1 - p, 1.6f));
    case Fx::Strobe: {
      uint32_t halfMs = (uint32_t)(1000.0f / o.hz / 2);
      bool on = halfMs == 0 || (el / halfMs) % 2 == 0;
      return on ? o.color : scale(base, 0.15f);
    }
    case Fx::Roll: return scale(o.color, rollLight(o, el, k));
    case Fx::Rise: {       // la luz entra por las dos puntas de cada tira y se cierra en el centro
      float bm = beatMs(o.bpm), b = (float)el / bm, nb = (float)o.durMs / bm, fresh;
      if (nb < 1) nb = 1;
      float lvl = riseLight(levels(o.pat), b, nb, o.from, o.to, o.floor, 1 - fabsf(2 * x - 1), fresh);
      return scale(mix(mix(o.color, o.color2, clamp01(b / nb)), RGB{255, 255, 255}, fresh), lvl);
    }
    case Fx::Rainbow: {
      float t = el / 1000.0f * o.speed;
      float fade = clamp01((1 - p) * 6);
      float hue = (float)k / (totalPixels_ > 0 ? totalPixels_ : 1) + t;
      return mix(base, hsv(hue, 1, 1), fade);
    }
    case Fx::Prebuild: {          // carga: las luces se encienden una a una al azar hasta llenarlo todo
      (void)x;
      float th = hash01(k, 0x9B1Du) * 0.95f;               // momento en que se enciende esta luz
      if (p < th) return base;
      float fade = (p - th) / 0.04f;                       // aparece suave
      float lvl = (0.35f + 0.65f * p) * (fade > 1 ? 1 : fade);
      return mix(base, o.color, lvl);
    }
    case Fx::Build: {      // al ritmo (pedido del usuario, 21 dic 2026: «que siga los beats»): en cada beat
      // se encienden trozos nuevos al azar con un chispazo y todo lo encendido late, hasta llenarlo todo
      uint32_t piece = k / 2;                              // trozos de 2 luces
      float bm = beatMs(o.bpm), nb = (float)o.durMs / bm, b = (float)el / bm;
      if (nb < 1) nb = 1;
      float cur = floorf(b), ph = b - cur;
      float th = floorf(hash01(piece, 0xB11Du) * 0.9f * nb);   // beat en que se enciende
      if (cur < th) return base;
      float lvl = (0.45f + 0.55f * p) * (0.5f + 0.5f * (1 - ph) * (1 - ph));
      RGB c = scale(o.color, lvl > 1 ? 1 : lvl);
      return cur == th ? mix(c, RGB{255, 255, 255}, 0.7f * (1 - ph) * (1 - ph)) : c;   // chispazo al encenderse
    }
    case Fx::BuildLight: { // subida suave al ritmo: trozos más tenues que se suman en cada beat (~60 %)
      uint32_t piece = k / 2;
      float bm = beatMs(o.bpm), nb = (float)o.durMs / bm, b = (float)el / bm;
      if (nb < 1) nb = 1;
      float cur = floorf(b), ph = b - cur;
      if (hash01(piece, 0xB11Du) >= 0.6f || cur < floorf(hash01(piece, 0xB11Du) / 0.6f * 0.9f * nb)) return base;
      return scale(o.color, (0.15f + 0.3f * p) * (0.7f + 0.3f * (1 - ph) * (1 - ph)));
    }
    case Fx::Follow: {     // da vueltas a velocidad constante, acelera al final (sin llegar a parpadear) y strobe
      // (pedido del usuario, 20 dic 2026: «un build haciendo el círculo a velocidad constante, que al final
      // se acelere sin llegar a parpadear y luego strobe»; con strobe_beats 0 y accel_beats 0, vueltas lentas)
      float bm = beatMs(o.bpm);
      float strobeMs = o.strobeBeats * bm;
      if (strobeMs > o.durMs) strobeMs = (float)o.durMs;
      float runMs = (float)o.durMs - strobeMs;
      if ((float)el >= runMs) return ((uint32_t)((el - runMs) / (bm / 8))) % 2 == 0 ? o.color : RGB{0, 0, 0};
      float t0 = o.beats * bm, t1 = o.endBeats * bm, e = (float)el;
      if (t1 < FOLLOW_MIN_LAP_MS) t1 = FOLLOW_MIN_LAP_MS;
      float accMs = o.accelBeats * bm;
      if (accMs > runMs) accMs = runMs;
      float flat = runMs - accMs, laps;
      if (e < flat || accMs < 1) {
        laps = e / t0;
      } else {           // ∫ dt / T(t), con T (ms por vuelta) yendo de t0 a t1 en accMs
        float u = e - flat;
        laps = flat / t0 + (fabsf(t1 - t0) < 1 ? u / t0 : accMs / (t1 - t0) * logf((t0 + (t1 - t0) * u / accMs) / t0));
      }
      float d = laps - floorf(laps) - x;
      if (d < 0) d += 1;
      const float tail = 0.3f;
      return d < tail ? scale(o.color, (1 - d / tail) * (1 - d / tail)) : RGB{0, 0, 0};
    }
    case Fx::Identify: {                                  // cada zona con su color; 1.er píxel blanco
      if (i == 0) return RGB{255, 255, 255};
      bool on = (el / 400) % 2 == 0;
      // Mismos colores que las partes en la ventana «Mis tiras» de la app.
      static const RGB kParts[8] = {{255, 92, 92},  {255, 169, 77}, {255, 212, 59}, {105, 219, 124},
                                    {56, 217, 169}, {77, 171, 247}, {116, 143, 252}, {218, 119, 242}};
      return on ? kParts[zone % 8] : scale(base, 0.1f);
    }
    case Fx::Last: {                                      // solo el último punto de la zona, parpadeando
      // (ayuda para contar los puntos de luz de una tira: el último de la última parte = el final)
      if (i != n - 1) return RGB{0, 0, 0};
      return (el / 300) % 2 == 0 ? o.color : scale(o.color, 0.25f);
    }
    default: return mix(base, o.color, sinf(p * PI_F));
  }
}

int Engine::segmentStart(int strip, int seg) const {
  const StripLayout& l = layout_[strip];
  return l.segments ? seg * l.pixels / l.segments : 0;
}

void Engine::render(uint32_t now, RGB* const* out) const {
  // Los segmentos se reparten los píxeles de su tira lo más igual posible (14 → 4, 5, 5).
  uint32_t k0 = 0;
  for (int s = 0; s < strips_; ++s) {
    RGB* strip = out[s];
    const StripLayout& l = layout_[s];
    if (strip) {
      for (int c = 0; c < l.segments; ++c) {
        int zone = zone0_ + zoneStart_[s] + c;               // numeración común a todas las placas
        const Zone& z = zones_[zoneStart_[s] + c];
        int a = segmentStart(s, c), n = segmentStart(s, c + 1) - a;
        for (int i = 0; i < n; ++i) {
          float x = (a + i + 0.5f) / (float)l.pixels;        // posición a lo largo de la tira
          float sx = sx_[s][a + i] / 65535.0f;               // posición en la sala
          strip[a + i] = ledColor(z, now, zone, i, n, x, sx, s, k0 + a + i);
        }
      }
    }
    k0 += l.pixels;
  }
}

}  // namespace rl
