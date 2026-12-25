// Núcleo de efectos de luces (sin dependencias de Arduino: se prueba también en el PC).
// Implementa el protocolo de docs/luces/protocolo_luces.md con la misma lógica que el simulador
// (src/rkbx_practice/lights/simulator.html), para que el ESP32 se vea igual que el simulador.
#pragma once
#include <stddef.h>
#include <stdint.h>

namespace rl {

struct RGB {
  uint8_t r, g, b;
};

constexpr int MAX_STRIPS = 8;           // tiras (una salida RMT y un pin cada una)
constexpr int MAX_SECTIONS = 8;         // segmentos por tira
constexpr int MAX_PIXELS = 1000;        // píxeles direccionables por tira
constexpr int MAX_LOCAL_ZONES = MAX_STRIPS * MAX_SECTIONS;   // zonas de esta placa
// Todas las placas juntas (pedido del usuario, 23 diciembre 2026: sin límite de 4 controladores). El tope es
// solo memoria: 256 tiras y 2048 zonas = 64 controladores con sus 4 salidas y 8 partes en cada una.
constexpr int MAX_GLOBAL_STRIPS = 256;
constexpr int MAX_ZONES = 2048;
// Un comando no lleva el montaje de tantas tiras: los datos comunes llegan en trozos (Fx::Map).
constexpr int CHUNK_STRIPS = 32;
constexpr int CHUNK_ZONES = 64;

// Conjunto de zonas (numeración común a todas las placas, bit 0 = zona 1).
struct ZoneSet {
  uint32_t w[MAX_ZONES / 32];
  ZoneSet(uint64_t first64 = 0) {
    for (uint32_t& v : w) v = 0;
    w[0] = (uint32_t)first64;
    w[1] = (uint32_t)(first64 >> 32);
  }
  static ZoneSet all() {
    ZoneSet z;
    for (uint32_t& v : z.w) v = 0xFFFFFFFFu;
    return z;
  }
  bool test(int i) const { return i >= 0 && i < MAX_ZONES && ((w[i >> 5] >> (i & 31)) & 1u); }
  void set(int i) { if (i >= 0 && i < MAX_ZONES) w[i >> 5] |= 1u << (i & 31); }
  bool any() const {
    for (uint32_t v : w) if (v) return true;
    return false;
  }
  bool operator==(const ZoneSet& o) const {
    for (int i = 0; i < MAX_ZONES / 32; ++i) if (w[i] != o.w[i]) return false;
    return true;
  }
};

// Montaje de una tira (pedido del usuario: poder cambiar tiras, segmentos y LEDs sin reprogramar).
struct StripLayout {
  uint16_t pixels;    // píxeles direccionables (WS2811 de 12 V: 1 píxel = 3 LEDs)
  uint8_t segments;   // zonas en que se divide la tira (a partes iguales)
  uint8_t pin;        // GPIO de datos (lo usa main.cpp; 0 = el de fábrica de ese canal)
  // (sin valores por defecto: el compilador del ESP32 usa C++11 y la struct debe ser un agregado)
};

// Forma de la tira vista desde arriba (diseñador de escenario).
enum class Shape : uint8_t { Line = 0, Arc = 1, Circle = 2, Corner = 3, Rect = 4, VLine = 5 };

// Dónde está cada tira en la sala (diseñador de escenario de la app, vista desde arriba).
// x, y: centro de la tira (0..1 del ancho/fondo de la sala); angle: grados (0 = horizontal);
// len: largo de la tira en fracción del ancho de la sala; reverse: el cable de datos entra por el
// otro extremo. Los efectos que recorren el espacio (ola, persecución) usan la x de la sala.
// shape: Shape; bend: grados del arco (Arc) o del giro de la esquina (Corner); split: dónde dobla
// la esquina (0..1 del largo); ratio: ancho/alto del rectángulo (Rect).
// VLine: tira en vertical (sube desde su altura `z`); vista desde arriba es un punto, así que todas
// sus luces tienen la misma x en la sala. La altura (`z` del comando) no se usa aquí.
// Misma geometría que src/rkbx_practice/lights/layout.py (shape_local) y el simulador.
struct StripGeometry {
  float x, y, angle, len;   // len: largo con luces (sin los cables entre partes)
  bool reverse;
  uint8_t shape;
  float bend, split, ratio;
  float gap;                // cable entre dos partes seguidas (mismas unidades que len; 0 = pegadas; si no se indica, 0)
};

Shape parseShape(const char* name);       // "line", "arc", "circle", "corner", "rect", "vline"
// Punto `t` (0..1 desde la entrada de datos) de la tira, relativo a su centro y sin girar,
// en las mismas unidades que g.len (fracción del ancho de la sala). Aquí g.len es el recorrido
// completo (luces + cables): Engine::stageX lo calcula con pathLen.
void shapeLocal(const StripGeometry& g, float t, float& u, float& v);

// follow: la vuelta más rápida (ms); más rápido, la estela se ve a saltos y parece que parpadea.
constexpr float FOLLOW_MIN_LAP_MS = 350.0f;

enum class Fx : uint8_t {
  None, Color, Off, Pulse, Breathe, Alternate, Chase, Wave, Twinkle,   // fondos
  Flash, Strobe, Rainbow, Build, Prebuild, Identify, Last, Unknown,   // temporales
  BuildLight,                                                          // subida suave (temporal)
  Follow,                                                              // se persigue a sí misma y acaba en strobe
  Sync,                                                                // re-alinear el beat
  Layout,                                                              // cambiar el montaje
  Map,                                                                 // más datos comunes de un montaje grande (trozos)
  Brightness,                                                          // intensidad máxima
  Mic,                                                                 // modo micrófono (on / off / auto)
  Jump,                                                                // luces fijas que saltan a izquierda y derecha (prueba)
  Melody, Kicks, Roll,                                                 // siguen el tema: melodía, golpes de verdad y redoble
  Rise                                                                 // subida que se cierra hacia el centro y sigue el tema
};

// Dibujo de un efecto que sigue el tema (parámetro `levels`): hasta 256 cifras de 0 a 15, dos por byte.
struct Levels {
  static constexpr int MAX = 256;
  uint16_t n = 0;
  uint8_t v[MAX / 2] = {};
  void parse(const char* text);                // cifras hexadecimales; lo demás se ignora
  uint8_t at(uint32_t i) const { return i & 1 ? v[i >> 1] & 15 : v[i >> 1] >> 4; }
};
// Las cuentas de estos efectos (mismas que fx.js). `x` = beats desde el principio del efecto.
float melodyLevel(const Levels& l, float x);                       // 0..1
float kickLevel(const Levels& l, float x, bool& offBeat);          // 0..1; offBeat: el golpe no cae en el beat
float rollStroke(const Levels& l, float x, float total, uint32_t& stroke);   // 0..1 y nº de golpe
float riseLevel(const Levels& l, float x);                         // 0..1: empuje de lo que suena
// rise: brillo (0..1) de una luz; `d`: 0 = punta de la tira, 1 = centro; `fresh`: chispazo de lo recién encendido.
float riseLight(const Levels& l, float x, float beats, float from, float to, float floor, float d, float& fresh);

// Comando ya interpretado (el JSON se analiza en main.cpp con ArduinoJson).
struct Command {
  Fx fx = Fx::None;
  // Efectos perdidos (pedido del usuario, 25 diciembre 2026): los que cambian el fondo llevan un número, y el
  // `sync` de cada compás repite el que tiene que estar puesto (`set`) con el suyo. Las zonas que no lo tengan
  // lo ponen por donde va; las demás solo ajustan su reloj. 0 = sin número (página de la placa, monitor serie).
  uint32_t n = 0;
  Fx set = Fx::None;
  RGB color{0, 0, 0};
  bool hasColor = false;
  RGB color2{0, 0, 0};
  bool hasColor2 = false;
  float bpm = 0;        // 0 = no indicado
  float beats = 0;      // chase / wave
  float phase = -1;     // <0 = no indicado; 0..1 punto del beat en que se aplica
  float hz = 0;         // strobe
  float speed = 0;      // rainbow
  float density = 0;    // twinkle
  float floor = -1;     // <0 = no indicado; 0..1 brillo de la parte «apagada» (0 = oscuridad total)
  uint32_t durMs = 0;
  uint32_t periodMs = 0;
  ZoneSet zoneMask = ZoneSet::all();
  float level = -1;     // Fx::Brightness: intensidad máxima 0..100 %
  float flash = -1;     // Fx::Brightness: intensidad de los destellos (flash, strobe) 0..100 %; <0 = no indicada
  float boost = -1;     // flash / strobe: intensidad propia de este destello 0..100 %; <0 = la de los destellos
  float punch = 0;      // fondos: arranque fuerte (destello del color del efecto que se apaga en `punch` beats)
  // Opciones de efectos (decisión del usuario, 20 diciembre 2026, «Next Step» 1 y 5)
  uint8_t scope = 0;    // chase: 0 = toda la sala, 1 = tiras de esta placa, 2 = dentro de cada tira (órbita en círculos/arcos)
  uint8_t split = 0;    // alternate: 0 = partes pares/impares, 1 = mitad de las tiras de la placa, 2 = mitad de la sala
  float maxPct = -1;    // twinkle: % máximo de luces encendidas a la vez; <0 = sin tope
  float stripsPct = -1; // pulse: % de tiras que laten en cada beat (al azar, igual en todas las placas); <0 = todas
  float endBeats = 0;   // follow: beats por vuelta al final de la aceleración (nunca más rápido que FOLLOW_MIN_LAP_MS)
  float accelBeats = -1;    // follow: beats del final en que acelera (antes, vueltas constantes de `beats`); <0 = 2
  float strobeBeats = -1;   // follow: beats de strobe al final; <0 = medio beat
  // jump (prueba, 21 dic 2026): luces fijas que en cada beat saltan `left` a la izquierda y luego `right` a la derecha
  float jumpLeft = -1, jumpRight = -1, jumpSize = -1, jumpSpace = -1;
  float startPct = 0, endPct = 100;   // rise: por dónde empieza y acaba la subida (varios seguidos son una sola)
  Levels levels;            // melody / kicks / rise: 4 cifras por beat; roll: golpes de cada beat (0, 1, 2, 4, 8)
  uint8_t micMode = 2;      // Fx::Mic: 0 = off, 1 = on (manda el micrófono), 2 = auto (si la app no manda nada)
  // Solo para Fx::Layout
  uint8_t layoutCount = 0;
  StripLayout layout[MAX_STRIPS] = {};
  bool hasGeometry = false;
  StripGeometry geometry[MAX_STRIPS] = {};
  // Varias placas: numeración común de zonas. globalCount = 0 → esta placa sola.
  uint8_t globalCount = 0;                       // tiras (de todas las placas) que trae este comando
  uint8_t globalSegs[CHUNK_STRIPS] = {};         // partes de cada una
  uint16_t zone0 = 0;                            // 1.ª zona (desde 0) de esta placa
  uint8_t cxCount = 0;
  uint16_t cx[CHUNK_ZONES] = {};                 // x del centro de cada zona (‰ del ancho)
  uint16_t totalStrips = 0, totalZones = 0;      // totales si no caben en este comando (0 = son estos)
  uint16_t stripAt = 0, zoneAt = 0;              // Fx::Map: dónde empieza este trozo
};

Fx parseFx(const char* name);
// Intensidad máxima (0..100 %) → brillo de FastLED (0..255) con curva perceptiva (cuadrática):
// así los valores bajos se pueden ajustar con detalle (pedido del usuario: sitios muy oscuros).
uint8_t brightnessFromPercent(float pct);
// Límite de potencia (decisiones del usuario, 21 y 24 diciembre 2026). Calcula lo que gastaría cada tira con
// esta imagen (pixelWatts = un píxel en blanco al 100 %; cada canal es un tercio) y deja en scale[] el brillo
// de salida de cada una (0..255: valor × (b + 1) / 256; 255 = no hace falta bajar):
//   1. la tira que pasa de stripWatts baja ella sola (lo que aguanta su salida: conector y fusible);
//   2. si aun así la suma pasa de maxWatts (la fuente), bajan todas por igual.
// No cambia los píxeles (así una imagen que se vuelve a enviar sin redibujar no se oscurece cada vez). Un
// límite <= 0 no se aplica. idleWatts = lo que gasta cada píxel aunque esté apagado: no baja con el brillo, así que
// se descuenta de maxWatts. watts = lo que pediría la imagen sin limitar. Devuelve si ha bajado alguna.
bool powerScale(const RGB* const* out, const StripLayout* strips, int n, float maxWatts, float stripWatts,
                float pixelWatts, uint8_t* scale, float* watts = nullptr, float idleWatts = 0);
// Número de la salida al encender (decisión del usuario, 25 diciembre 2026): la salida `strip` (0 = TIRA 1) enseña
// strip + 1 puntos separados al principio de la tira (juntos si es tan corta que no caben).
bool bootDot(int strip, int i, int pixels);
bool parseColor(const char* text, RGB& out);           // nombre (es/en) o #rrggbb
// "all", "odd"/"impares", "even"/"pares", "strip:N"/"tira:N", "section:N"/"seccion:N", "1,5,9".
// Las zonas se numeran tira a tira (tira 1: 1..s1, tira 2: s1+1..). «section:N» = el segmento N
// de cada tira que lo tenga. Devuelve 0 si no hay ninguna zona válida.
ZoneSet parseZones(const char* spec, const StripLayout* strips, int n);
// Igual, con solo las partes de cada tira (las de todas las placas, en orden).
ZoneSet parseZones(const char* spec, const uint8_t* segments, int n);
ZoneSet zonesFromList(const int* list, int n, int totalZones);
// Atajos para montajes uniformes (n tiras × s segmentos).
ZoneSet parseZones(const char* spec, int strips, int sections);
ZoneSet zonesFromList(const int* list, int n, int strips, int sections);
// Normaliza un montaje (límites) y devuelve el nº de tiras válidas.
int sanitizeLayout(StripLayout* strips, int n);

class Engine {
 public:
  // Montaje uniforme: strips tiras × sections segmentos, pixelsPerStrip píxeles cada una.
  void begin(int strips, int sections, int pixelsPerStrip);
  // Montaje libre: cada tira con sus píxeles y segmentos. Reinicia los efectos.
  void setLayout(const StripLayout* strips, int n);
  // Posición de las tiras en la sala (si no se da: todas horizontales, centradas y apiladas).
  void setGeometry(const StripGeometry* g, int n);
  // Varias placas: partes de todas las tiras, 1.ª zona de esta placa y centro (‰) de cada zona.
  // n = 0 → esta placa sola (zonas desde 1 y centros calculados aquí).
  // totalStrips / totalZones: los de todo el montaje si aquí solo viene el primer trozo (0 = son estos).
  void setGlobal(const uint8_t* segments, int n, int zone0, const uint16_t* cx, int ncx,
                 int totalStrips = 0, int totalZones = 0);
  // Otro trozo de un montaje grande (Fx::Map): partes desde la tira `stripAt` y centros desde la zona `zoneAt`.
  void addGlobal(int stripAt, const uint8_t* segments, int n, int zoneAt, const uint16_t* cx, int ncx);
  // Montaje + posición + numeración común de un comando «layout».
  void applyLayout(const Command& c);
  int zone0() const { return zone0_; }
  int localZoneCount() const { return zones_n_; }
  const uint8_t* globalSegments() const { return gSegs_; }
  int globalStripCount() const { return gStrips_; }
  const StripGeometry* geometry() const { return geom_; }
  // x en la sala (0..1) del punto `t` (0..1 desde la entrada de datos) de la tira `strip`.
  float stageX(int strip, float t) const;
  // Píxel `p` (0..pixels, admite fracción) → t del recorrido (luces + cables entre partes).
  float pixelT(int strip, float p) const;
  float pathLen(int strip) const;          // largo de luces + cables entre partes
  float zoneCenterX(int zone) const { return gCx_[zone] / 1000.0f; }   // zona global (desde 0)
  void apply(const Command& c, uint32_t nowMs);
  // out[s] = píxeles de la tira s (layout[s].pixels, segmentos seguidos).
  void render(uint32_t nowMs, RGB* const* out) const;
  // Intensidad máxima (0..255, ya con la curva) de todo y de los destellos (flash y strobe).
  // Los destellos nunca quedan por debajo de la general: así pueden lucir más que el resto.
  void setBrightness(uint8_t master, uint8_t flash) { master_ = master; flash_ = flash; }
  uint8_t brightness() const { return master_; }
  uint8_t flashBrightness() const { return flash_; }

  int zoneCount() const { return gZones_; }        // zonas de todas las placas
  int stripCount() const { return strips_; }
  const StripLayout* layout() const { return layout_; }
  float lastSyncBpm() const { return lastSyncBpm_; }
  uint32_t commandsApplied() const { return applied_; }
  uint32_t recovered() const { return recovered_; }   // efectos que no llegaron y puso un `sync`
  // Olvida qué efectos de la app tiene puestos: el próximo `sync` los vuelve a poner (al dejar el micrófono).
  void forget() { for (Zone& z : zones_) z.n = 0; }

  // Para pruebas y diagnóstico.
  enum class Mode : uint8_t { Solid, Pulse, Breathe, Alternate, Chase, Wave, Twinkle, Jump, Melody, Kicks };
  Mode baseMode(int zone) const { return zones_[zone - zone0_].base.mode; }   // zona de esta placa (común, desde 0)
  bool hasOverlay(int zone, uint32_t nowMs) const;

 private:
  struct Base {
    Mode mode = Mode::Solid;
    RGB color{0, 0, 0}, color2{0, 0, 0};
    float bpm = 128, beats = 1, density = 0.15f;
    float floor = -1;        // brillo de la parte apagada (pulse/alternate/chase/wave); <0 = el de siempre
    uint32_t periodMs = 4000;
    uint32_t since = 0;      // inicio del reloj de beats (ms)
    uint16_t pos = 0, count = 1;  // chase: posición de la zona en la lista y nº de zonas
    bool orbit = false;      // chase dentro de un círculo o arco: la luz da vueltas luz a luz
    uint8_t split = 0;       // alternate (Command::split)
    float maxPct = -1, stripsPct = -1;
    int16_t jl = 3, jr = 4, js = 2, jg = 4;   // jump: saltos izquierda/derecha, luces encendidas y hueco
    int8_t pat = -1;         // melody / kicks: su dibujo en pats_ (-1 = sin dibujo)
  };
  struct Overlay {
    Fx fx = Fx::None;
    RGB color{255, 255, 255};
    uint32_t start = 0, durMs = 0;
    float hz = 12, speed = 0.5f;
    int16_t boost = -1;      // flash / strobe: intensidad propia (0..255); <0 = la de los destellos
    float bpm = 128, beats = 2, endBeats = 0.5f, strobeBeats = 0.5f, accelBeats = 2;   // follow
    int8_t pat = -1;         // roll / rise: su dibujo en pats_
    RGB color2{255, 255, 255};           // rise: color en el que acaba
    float from = 0, to = 1, floor = 0.2f;
  };
  struct Zone {
    Base base, prev;
    uint32_t baseAt = 0;
    uint32_t n = 0;          // número del último efecto de la app que cambió el fondo (0 = ninguno)
    Overlay ov;
  };

  RGB baseColor(const Base& b, uint32_t now, int zone, float sx, int strip, uint32_t k, float x) const;
  RGB zoneBase(const Zone& z, uint32_t now, int zone, float sx, int strip, uint32_t k, float x) const;
  int globalStrip0() const;              // índice común de la 1.ª tira de esta placa
  int localStripOf(int zone) const;      // tira de esta placa de una zona global (-1 = de otra placa)
  RGB ledColorRaw(const Zone& z, uint32_t now, int zone, int i, int n, float x, float sx, int strip,
                  uint32_t k) const;
  RGB ledColor(const Zone& z, uint32_t now, int zone, int i, int n, float x, float sx, int strip,
               uint32_t k) const;
  void defaultGeometry();
  void computeCenters();
  void computeStrip(int s);
  void applySync(const Command& c, uint32_t now);
  int storeLevels(const Levels& l);      // guarda un dibujo y devuelve su hueco (-1 = vacío)
  const Levels& levels(int8_t pat) const { return pat >= 0 ? pats_[pat] : noLevels_; }
  float rollLight(const Overlay& o, uint32_t el, uint32_t k) const;

  int segmentStart(int strip, int seg) const;
  StripLayout layout_[MAX_STRIPS] = {{60, 3, 0}, {60, 3, 0}, {60, 3, 0}};
  int strips_ = 3, zones_n_ = 9, totalPixels_ = 180;
  int zoneStart_[MAX_STRIPS + 1] = {0, 3, 6, 9, 9, 9, 9, 9, 9};
  Zone zones_[MAX_LOCAL_ZONES];                   // solo las de esta placa
  StripGeometry geom_[MAX_STRIPS] = {};
  bool geomSet_ = false;
  float cos_[MAX_STRIPS] = {}, sin_[MAX_STRIPS] = {};
  uint16_t sx_[MAX_STRIPS][MAX_PIXELS] = {};      // x en la sala de cada luz (1/65535 del ancho)
  // Numeración común (varias placas)
  bool globalSet_ = false;
  uint8_t gSegs_[MAX_GLOBAL_STRIPS] = {};
  int gStrips_ = 3, gZones_ = 9, zone0_ = 0;
  uint16_t gCx_[MAX_ZONES] = {};                  // x del centro de cada zona global (‰)
  // Dibujos en uso: uno para todas las zonas de un comando (cabe el que entra, el que se va y varias capas)
  static constexpr int PATTERNS = 8;
  Levels pats_[PATTERNS], noLevels_;
  int nextPat_ = 0;
  float lastSyncBpm_ = 0;
  uint32_t applied_ = 0, recovered_ = 0;
  uint8_t master_ = 255, flash_ = 255;           // intensidad máxima general y de los destellos
};

}  // namespace rl
