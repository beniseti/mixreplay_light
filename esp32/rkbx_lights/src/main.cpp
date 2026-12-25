// Luces para mixreplay_light en un ESP32 (ESP32-WROOM-32D / "ESP32D").
//
// Recibe comandos JSON por UDP (docs/luces/protocolo_luces.md) y los ejecuta en 3 tiras × 3 secciones.
//   · Recepción: AsyncUDP (por eventos, en la tarea de red) → análisis con ArduinoJson → cola.
//   · Dibujo: en loop() (otro núcleo) se vacía la cola, se calcula cada LED (lights_core) y
//     FastLED lo envía por RMT a las 3 tiras.
//   · Red: Wi-Fi de casa si está configurada y conecta; si no, Wi-Fi propia (config.h).
//   · Wi-Fi sin ahorro de energía (el ahorro añade decenas de ms de latencia).
// Página web en http://<IP de la placa>/ para mandar los mismos comandos desde un navegador y para
// actualizar este programa por Wi-Fi con contraseña (ota.cpp).
// También acepta los mismos JSON por el puerto serie (una línea por comando) para probar sin Wi-Fi.
#include <Arduino.h>
#include <ArduinoJson.h>
#include <AsyncUDP.h>
#include <ESPmDNS.h>
#include <Preferences.h>
#include <FastLED.h>
#include <WiFi.h>
#include <esp_http_server.h>
#include <esp_wifi.h>
#include <esp_system.h>

#include "config.h"
#include "lights_core.h"
#include "mic_core.h"
#include "ota.h"
#include "web_page.h"
#include <driver/adc.h>
#include <driver/i2s.h>

static_assert(sizeof(CRGB) == sizeof(rl::RGB), "CRGB y rl::RGB deben tener la misma forma (r, g, b)");
static_assert(DEFAULT_STRIPS >= 1 && DEFAULT_STRIPS <= rl::MAX_STRIPS, "DEFAULT_STRIPS entre 1 y 4");

// Búferes de tamaño máximo en los 4 canales; cada controlador envía solo los píxeles del montaje.
static CRGB leds[rl::MAX_STRIPS][rl::MAX_PIXELS];
static rl::RGB* ledPtrs[rl::MAX_STRIPS];
static CLEDController* controllers[rl::MAX_STRIPS];
static uint8_t hwPins[rl::MAX_STRIPS];      // pin de cada controlador creado al arrancar
static uint16_t hwPixels[rl::MAX_STRIPS];   // luces que se le envían ahora mismo a cada tira
static int hwStrips = 0;                    // controladores creados (no se pueden quitar en marcha)
static uint32_t restartAt = 0;              // reinicio pendiente para aplicar pines nuevos
static const uint8_t kDefaultPins[rl::MAX_STRIPS] = DEFAULT_PINS;
// Copia de las partes de cada tira (de TODAS las placas) para interpretar «zones» en la tarea de
// red (se actualiza desde loop()).
static uint8_t zoneSegs[rl::MAX_GLOBAL_STRIPS];
static volatile int zoneSegsN = 0;
static Preferences prefs;
static rl::Engine engine;
static AsyncUDP udp;
static QueueHandle_t commandQueue;

static volatile uint32_t packetsReceived = 0, packetsInvalid = 0, packetsDropped = 0;

// Registro de comandos en el monitor serie (se escribe desde loop(), nunca desde la tarea de red).
// 0 = nada · 1 = comandos (sin «sync») · 2 = todo. Se cambia escribiendo «v» en el monitor.
static volatile uint8_t logLevel = LOG_COMMANDS;
struct LogLine {
  uint32_t ms;
  bool ok;
  char text[120];
};
static QueueHandle_t logQueue;
static uint32_t statusLedOffAt = 0;

// Micrófono (MAX9814 en GPIO34; ver micPoll)
static rl::MicAnalyzer mic;
static rl::MicShow micShow;
static uint8_t micMode = 2;                  // 0 off · 1 on · 2 auto (NVS «mic»)
static bool micReady = false;                // I2S en marcha
static bool micPresent = false;              // la entrada tiene la continua del MAX9814 (~1,25 V)
static bool micActive = false;               // las luces siguen al micrófono
static uint32_t lastAppFxMs = 0;             // último efecto que mandó la app
static float micRate = MIC_SAMPLE_RATE;      // muestras por segundo medidas (el I2S no da justo la pedida)
static uint32_t micCount = 0, micRateMs = 0;
static float micMean = 0;                    // media de las muestras crudas (0..4095)

// ---------------------------------------------------------------------------
// JSON → rl::Command
// ---------------------------------------------------------------------------
static bool readColor(JsonVariantConst v, rl::RGB& out) {
  if (v.is<const char*>()) return rl::parseColor(v.as<const char*>(), out);
  if (v.is<JsonArrayConst>()) {
    JsonArrayConst a = v.as<JsonArrayConst>();
    if (a.size() < 3) return false;
    out = rl::RGB{(uint8_t)(a[0] | 0), (uint8_t)(a[1] | 0), (uint8_t)(a[2] | 0)};
    return true;
  }
  return false;
}

static bool parseCommand(const char* data, size_t len, rl::Command& c) {
  JsonDocument doc;
  if (deserializeJson(doc, data, len)) return false;
  const char* fx = doc["fx"] | "";
  if (!*fx) return false;
  static const rl::Command blank;            // (un temporal aquí ocuparía ~1 KB de pila)
  c = blank;
  c.fx = rl::parseFx(fx);
  c.n = doc["n"] | 0u;                       // número del efecto, y el que repite un `sync`
  if (c.fx == rl::Fx::Sync && !doc["set"].isNull()) c.set = rl::parseFx(doc["set"] | "");
  c.hasColor = readColor(doc["color"], c.color);
  c.hasColor2 = readColor(doc["color2"], c.color2);
  c.bpm = doc["bpm"] | 0.0f;                 // "live" ya llega resuelto desde el PC
  c.beats = doc["beats"] | 0.0f;
  c.hz = doc["hz"] | 0.0f;
  c.speed = doc["speed"] | 0.0f;
  c.density = doc["density"] | 0.0f;
  if (!doc["floor"].isNull()) c.floor = doc["floor"] | -1.0f;
  if (!doc["boost"].isNull()) c.boost = doc["boost"] | -1.0f;      // flash / strobe: intensidad propia (%)
  c.punch = doc["punch"] | 0.0f;                                     // fondos: arranque fuerte (beats)
  const char* scope = doc["scope"] | "";                             // chase: room | board | strip
  c.scope = !strcmp(scope, "board") ? 1 : !strcmp(scope, "strip") ? 2 : 0;
  const char* split = doc["split"] | "";                             // alternate: zones | board | room
  c.split = !strcmp(split, "board") ? 1 : !strcmp(split, "room") ? 2 : 0;
  if (!doc["max_pct"].isNull()) c.maxPct = doc["max_pct"] | -1.0f;
  if (!doc["strips_pct"].isNull()) c.stripsPct = doc["strips_pct"] | -1.0f;
  c.endBeats = doc["end_beats"] | 0.0f;
  if (!doc["left"].isNull()) c.jumpLeft = doc["left"] | -1.0f;       // jump
  if (!doc["right"].isNull()) c.jumpRight = doc["right"] | -1.0f;
  if (!doc["size"].isNull()) c.jumpSize = doc["size"] | -1.0f;
  if (!doc["space"].isNull()) c.jumpSpace = doc["space"] | -1.0f;
  if (!doc["accel_beats"].isNull()) c.accelBeats = doc["accel_beats"] | -1.0f;
  if (!doc["strobe_beats"].isNull()) c.strobeBeats = doc["strobe_beats"] | -1.0f;
  c.startPct = doc["start_pct"] | 0.0f;                              // rise
  c.endPct = doc["end_pct"] | 100.0f;
  c.levels.parse(doc["levels"] | "");                                // melody, kicks, roll, rise: el dibujo del tema
  c.durMs = doc["dur_ms"] | (doc["duration_ms"] | 0u);
  c.periodMs = doc["period_ms"] | 0u;
  if (doc["phase"].is<float>()) c.phase = doc["phase"].as<float>();
  JsonVariantConst z = doc["zones"];
  if (z.is<const char*>()) {
    c.zoneMask = rl::parseZones(z.as<const char*>(), zoneSegs, zoneSegsN);
  } else if (z.is<JsonArrayConst>()) {
    c.zoneMask = rl::ZoneSet();
    int total = engine.zoneCount();
    for (JsonVariantConst v : z.as<JsonArrayConst>()) {
      int one = v | 0;
      if (one >= 1 && one <= total) c.zoneMask.set(one - 1);
    }
  } else if (z.is<int>()) {
    int one = z.as<int>();
    c.zoneMask = rl::zonesFromList(&one, 1, engine.zoneCount());
  }
  if (c.fx == rl::Fx::Mic) {
    // {"fx":"mic","mode":"on"}  on = manda el micrófono · off = nunca · auto = si la app no manda nada
    const char* mode = doc["mode"] | "auto";
    c.micMode = !strcmp(mode, "on") ? 1 : !strcmp(mode, "off") ? 0 : 2;
    return true;
  }
  if (c.fx == rl::Fx::Brightness) {
    // {"fx":"brightness","level":40,"flash":100}  (0..100 %; «flash» = destellos, opcional)
    c.level = doc["level"] | (doc["value"] | -1.0f);
    if (!doc["flash"].isNull()) c.flash = doc["flash"] | -1.0f;
    return c.level >= 0;
  }
  if (c.fx == rl::Fx::Layout || c.fx == rl::Fx::Map) {
    // {"fx":"layout","strips":[{"leds":14,"segments":3}, …]}
    // {"fx":"map","strip_at":32,"segs":[…],"zone_at":64,"cx":[…]}  resto de un montaje de muchas placas
    JsonArrayConst arr = doc["strips"].as<JsonArrayConst>();
    for (JsonVariantConst v : arr) {
      if (c.layoutCount >= rl::MAX_STRIPS) break;
      int px = v["leds"] | (v["pixels"] | 0);
      int seg = v["segments"] | 1;
      int pin = v["pin"] | 0;
      if (!v["x"].isNull()) c.hasGeometry = true;     // posición en la sala (diseñador de escenario)
      c.geometry[c.layoutCount] = rl::StripGeometry{
          v["x"] | 0.5f, v["y"] | 0.5f, v["angle"] | 0.0f, v["len"] | 0.6f, (bool)(v["rev"] | false),
          (uint8_t)rl::parseShape(v["shape"] | "line"), v["bend"] | 0.0f, v["split"] | 0.5f, v["ratio"] | 2.0f,
          v["gap"] | 0.0f};
      c.layout[c.layoutCount++] = rl::StripLayout{(uint16_t)(px < 0 ? 0 : px), (uint8_t)(seg < 0 ? 0 : seg),
                                                  (uint8_t)(pin < 0 ? 0 : pin)};
    }
    // Varias placas: partes de las tiras de todas las placas, 1.ª zona de esta y centros (‰).
    JsonArrayConst segs = doc["segs"].as<JsonArrayConst>();
    for (JsonVariantConst v : segs)
      if (c.globalCount < rl::CHUNK_STRIPS) c.globalSegs[c.globalCount++] = (uint8_t)(v | 1);
    c.zone0 = (uint16_t)(doc["zone0"] | 0);
    c.totalStrips = (uint16_t)(doc["total_strips"] | 0);
    c.totalZones = (uint16_t)(doc["total_zones"] | 0);
    c.stripAt = (uint16_t)(doc["strip_at"] | 0);
    c.zoneAt = (uint16_t)(doc["zone_at"] | 0);
    for (JsonVariantConst v : doc["cx"].as<JsonArrayConst>())
      if (c.cxCount < rl::CHUNK_ZONES) c.cx[c.cxCount++] = (uint16_t)(v | 500);
    return c.layoutCount > 0 || (c.fx == rl::Fx::Map && (c.globalCount > 0 || c.cxCount > 0));
  }
  return c.zoneMask.any();
}

static void logPacket(const char* data, size_t len, bool ok, const rl::Command& c) {
  if (logLevel == 0 || !logQueue) return;
  if (ok && c.fx == rl::Fx::Sync && logLevel < 2) return;
  LogLine l;
  l.ms = millis();
  l.ok = ok;
  size_t n = len < sizeof(l.text) - 1 ? len : sizeof(l.text) - 1;
  memcpy(l.text, data, n);
  l.text[n] = 0;
  xQueueSend(logQueue, &l, 0);                // si la cola está llena se pierde la línea, no el comando
}

// false = JSON inválido o cola llena (la red y el puerto serie lo ignoran; la página web lo enseña).
// Visto en real (24 diciembre 2026): al abrir Mixlight la placa se reiniciaba sin parar. Un rl::Command
// ocupa ~1 KB y la tarea de AsyncUDP solo tiene 4 KB de pila: el comando va en memoria fija, con un turno
// porque también entran por la página web y por el puerto serie.
static SemaphoreHandle_t enqueueMutex;
static volatile uint32_t udpStackFree = 0;   // lo menos que ha quedado libre en la pila de AsyncUDP

static bool enqueue(const char* data, size_t len) {
  static rl::Command c;
  struct Turn {
    Turn() { xSemaphoreTake(enqueueMutex, portMAX_DELAY); }
    ~Turn() { xSemaphoreGive(enqueueMutex); }
  } turn;
  ++packetsReceived;
  bool ok = parseCommand(data, len, c);
  logPacket(data, len, ok, c);
  if (!ok) {
    ++packetsInvalid;
    return false;
  }
  if (xQueueSend(commandQueue, &c, 0) != pdTRUE) {
    ++packetsDropped;
    return false;
  }
  return true;
}

static void printLog() {
  LogLine l;
  while (logQueue && xQueueReceive(logQueue, &l, 0) == pdTRUE)
    Serial.printf("[%lu.%03lu] %s%s\n", (unsigned long)(l.ms / 1000), (unsigned long)(l.ms % 1000),
                  l.ok ? "" : "INVÁLIDO: ", l.text);
}

// ---------------------------------------------------------------------------
// Red
// ---------------------------------------------------------------------------
static bool stationMode = false;             // con IP de un router (casa o la maestra)
// Red: «home» = Wi-Fi de casa · «master» = esta placa ha creado la Wi-Fi RKBX-LUCES ·
// «client» = unida a la Wi-Fi de otra placa (la maestra). Pedido del usuario: que todas queden en
// la misma red aunque no encuentren la Wi-Fi de casa.
enum class NetMode : uint8_t { Home, Master, Client };
static NetMode netMode = NetMode::Master;
static uint32_t masterSince = 0;             // cuándo empezó a ser maestra (comprobar si hay otra)
static uint32_t lastMasterCheck = 0;
static uint32_t clientLostSince = 0;         // cliente sin conexión desde…
static uint8_t ownApMac[6] = {0};
static char boardId[8] = "000000";          // últimos 3 bytes de la MAC, en hexadecimal
static char hostName[40] = HOSTNAME_PREFIX;

// Potencia de emisión del Wi-Fi (visto en real: «Brownout detector was triggered» al arrancar, al
// encender el Wi-Fi: el pico de consumo hace caer la tensión del ESP32). Se guarda en NVS («txp»):
// 0 = alta (19,5 dBm, la de fábrica), 1 = media (13 dBm), 2 = baja (8,5 dBm).
static uint8_t txLevel = 0;
static void applyTxPower() {
  WiFi.setTxPower(txLevel == 2 ? WIFI_POWER_8_5dBm : txLevel == 1 ? WIFI_POWER_13dBm : WIFI_POWER_19_5dBm);
}

static void makeBoardId() {
  uint64_t mac = ESP.getEfuseMac();         // MAC de fábrica (byte 0 en los bits bajos)
  snprintf(boardId, sizeof(boardId), "%02x%02x%02x", (unsigned)((mac >> 24) & 0xFF),
           (unsigned)((mac >> 32) & 0xFF), (unsigned)((mac >> 40) & 0xFF));
  snprintf(hostName, sizeof(hostName), "%s-%s", HOSTNAME_PREFIX, boardId);
}

// «Buscar placas»: la app envía {"fx":"hello"} a toda la red y cada placa responde a quien
// preguntó con su identificador, nombre, IP y montaje (para saber cuál es cuál).
static bool isHello(const uint8_t* data, size_t len) {
  static const char key[] = "\"hello\"";
  if (len > 64) return false;
  for (size_t i = 0; i + sizeof(key) - 1 <= len; ++i)
    if (memcmp(data + i, key, sizeof(key) - 1) == 0) return true;
  return false;
}

// Intensidades guardadas (%), para enseñarlas en la página web.
static int savedPercent(const char* key) {
  uint8_t v = prefs.getUChar(key, 100);
  return v <= 100 ? v : 100;
}

static int boardInfo(char* buf, size_t size) {
  IPAddress ip = stationMode ? WiFi.localIP() : WiFi.softAPIP();
  char px[rl::MAX_STRIPS * 5 + 1] = "";       // luces de cada tira: «15,15,15,15»
  for (int s = 0, k = 0; s < engine.stripCount() && k < (int)sizeof(px); ++s)
    k += snprintf(px + k, sizeof(px) - k, s ? ",%d" : "%d", engine.layout()[s].pixels);
  int n = snprintf(buf, size,
                   "{\"rkbx\":\"luces\",\"id\":\"%s\",\"host\":\"%s.local\",\"ip\":\"%u.%u.%u.%u\","
                   "\"strips\":%d,\"px\":[%s],\"zones\":%d,\"zone0\":%d,\"ap\":%s,\"net\":\"%s\",\"mic\":%s,"
                   "\"level\":%d,\"flash\":%d,\"recovered\":%lu,\"build\":\"%s\",\"ota\":\"%s\",\"stack\":%lu,\"up\":%lu}",
                   boardId, hostName, ip[0], ip[1], ip[2], ip[3], engine.stripCount(), px,
                   engine.localZoneCount(), engine.zone0(), stationMode ? "false" : "true",
                   netMode == NetMode::Home ? "home" : netMode == NetMode::Master ? "master" : "client",
                   micPresent ? "true" : "false", savedPercent("bright"), savedPercent("flashb"),
                   (unsigned long)engine.recovered(),
                   ota::build(), ota::state(), (unsigned long)udpStackFree, (unsigned long)(millis() / 1000));
  return n > 0 && n < (int)size ? n : 0;
}

static void replyHello(AsyncUDPPacket& packet) {
  char buf[512];
  int n = boardInfo(buf, sizeof(buf));
  if (n > 0) packet.write(reinterpret_cast<const uint8_t*>(buf), (size_t)n);
}

// ---------------------------------------------------------------------------
// Página web (web_page.h) para probar los efectos sin la app. Servidor HTTP del propio ESP-IDF, en su
// tarea y en el núcleo de la red: no frena el dibujo de las luces. Los comandos van a la misma cola.
// ---------------------------------------------------------------------------
static esp_err_t webPage(httpd_req_t* req) {
  httpd_resp_set_type(req, "text/html; charset=utf-8");
  httpd_resp_set_hdr(req, "Cache-Control", "no-cache");
  return httpd_resp_send(req, WEB_PAGE, sizeof(WEB_PAGE) - 1);
}

static esp_err_t webInfo(httpd_req_t* req) {
  char buf[512];
  int n = boardInfo(buf, sizeof(buf));
  httpd_resp_set_type(req, "application/json");
  return httpd_resp_send(req, buf, n);
}

static esp_err_t webError(httpd_req_t* req, const char* text) {
  httpd_resp_set_status(req, "400 Bad Request");
  httpd_resp_set_type(req, "text/plain; charset=utf-8");
  return httpd_resp_sendstr(req, text);
}

static esp_err_t webSend(httpd_req_t* req) {
  static char body[2048];                     // solo lo usa la tarea del servidor web
  // Exigir JSON impide que otra web abierta en el navegador mande comandos a la placa.
  char type[40] = "";
  httpd_req_get_hdr_value_str(req, "Content-Type", type, sizeof(type));
  if (strncmp(type, "application/json", 16) != 0) return webError(req, "falta Content-Type: application/json");
  if (req->content_len == 0 || req->content_len > sizeof(body)) return webError(req, "comando vacío o demasiado largo");
  size_t used = 0;
  while (used < req->content_len) {
    int got = httpd_req_recv(req, body + used, req->content_len - used);
    if (got <= 0) return ESP_FAIL;            // se cortó la conexión
    used += (size_t)got;
  }
  if (!enqueue(body, used)) return webError(req, "comando no válido");
  httpd_resp_set_type(req, "application/json");
  return httpd_resp_sendstr(req, "{\"ok\":true}");
}

static bool webUp = false;

static void startWeb() {
  httpd_config_t cfg = HTTPD_DEFAULT_CONFIG();
  cfg.core_id = 0;                            // las luces se dibujan en el núcleo 1
  cfg.stack_size = 8192;
  cfg.lru_purge_enable = true;                // los navegadores dejan conexiones abiertas
  cfg.max_uri_handlers = 3 + ota::ROUTES;
  httpd_handle_t server = nullptr;
  if (httpd_start(&server, &cfg) != ESP_OK) {
    Serial.println("ERROR: no se pudo abrir la página web");
    return;
  }
  const httpd_uri_t routes[] = {{"/", HTTP_GET, webPage, nullptr},
                                {"/info", HTTP_GET, webInfo, nullptr},
                                {"/send", HTTP_POST, webSend, nullptr}};
  for (const httpd_uri_t& route : routes) httpd_register_uri_handler(server, &route);
  ota::addRoutes(server);
  webUp = true;
  Serial.printf("Página web: http://%s/\n",
                (stationMode ? WiFi.localIP() : WiFi.softAPIP()).toString().c_str());
}

static bool connectStation() {
  if (sizeof(WIFI_STA_SSID) <= 1) {
    Serial.println("Sin Wi-Fi de casa configurada (include/secrets.h)");
    return false;
  }
  WiFi.mode(WIFI_STA);
  applyTxPower();
  WiFi.setHostname(hostName);
#ifdef WIFI_STA_STATIC_IP
  WiFi.config(IPAddress(WIFI_STA_STATIC_IP), IPAddress(WIFI_STA_GATEWAY), IPAddress(WIFI_STA_SUBNET),
              IPAddress(WIFI_STA_GATEWAY));
#endif
  WiFi.begin(WIFI_STA_SSID, WIFI_STA_PASSWORD);
  Serial.printf("Conectando a la Wi-Fi %s", WIFI_STA_SSID);
  uint32_t start = millis();
  while (WiFi.status() != WL_CONNECTED && millis() - start < WIFI_STA_TIMEOUT_MS) {
    delay(250);
    Serial.print('.');
  }
  if (WiFi.status() != WL_CONNECTED) {
    Serial.println("\nNo conecta: se busca otra placa (maestra)");
    WiFi.disconnect(true);
    delay(100);
    return false;
  }
  WiFi.setAutoReconnect(true);                // si se cae el router, vuelve sola
  Serial.printf("\nConectado a %s · IP %s\n", WIFI_STA_SSID, WiFi.localIP().toString().c_str());
  return true;
}

// ¿Hay ya una placa maestra (Wi-Fi RKBX-LUCES)? Devuelve el índice del escaneo con más señal o -1.
static int findMaster(int found) {
  int best = -1;
  for (int i = 0; i < found; ++i)
    if (WiFi.SSID(i) == WIFI_AP_SSID && (best < 0 || WiFi.RSSI(i) > WiFi.RSSI(best))) best = i;
  return best;
}

// Sin Wi-Fi de casa: unirse a la Wi-Fi de otra placa. Antes de rendirse espera un tiempo distinto
// en cada placa (sale de su identificador): si arrancan todas a la vez, solo una se hace maestra.
static bool joinMaster() {
  WiFi.mode(WIFI_STA);
  applyTxPower();
  WiFi.setHostname(hostName);
  uint32_t backoff = 500 + (uint32_t)(strtoul(boardId, nullptr, 16) % 4000);
  for (int attempt = 0; attempt < 2; ++attempt) {
    Serial.println("Buscando la Wi-Fi de otra placa (" WIFI_AP_SSID ")…");
    int i = findMaster(WiFi.scanNetworks());
    if (i >= 0) {
      WiFi.begin(WIFI_AP_SSID, WIFI_AP_PASSWORD, WiFi.channel(i), WiFi.BSSID(i));
      WiFi.scanDelete();
      uint32_t start = millis();
      while (WiFi.status() != WL_CONNECTED && millis() - start < 10000) delay(250);
      if (WiFi.status() == WL_CONNECTED) {
        WiFi.setAutoReconnect(true);
        Serial.printf("Unida a la placa maestra · IP %s\n", WiFi.localIP().toString().c_str());
        return true;
      }
      WiFi.disconnect(true);
      delay(100);
    }
    WiFi.scanDelete();
    if (attempt == 0) delay(backoff);
  }
  return false;
}

static void startAccessPoint() {
  // AP + STA: la maestra puede comprobar si otra placa también se ha hecho maestra a la vez.
  WiFi.mode(WIFI_AP_STA);
  applyTxPower();
  IPAddress ip(WIFI_AP_IP);
  WiFi.softAPConfig(ip, ip, IPAddress(255, 255, 255, 0));
  WiFi.softAP(WIFI_AP_SSID, WIFI_AP_PASSWORD, WIFI_AP_CHANNEL, 0, 8);   // PC + hasta 7 placas
  WiFi.softAPmacAddress(ownApMac);
  Serial.printf("Placa maestra: Wi-Fi %s (clave %s) · IP %s\n", WIFI_AP_SSID, WIFI_AP_PASSWORD,
                WiFi.softAPIP().toString().c_str());
}

// Dos maestras a la vez (arrancaron juntas): la de MAC más alta se reinicia y se une a la otra.
// Solo durante el primer minuto, para no interrumpir las luces después (escanear cambia de canal).
static void checkOtherMaster(uint32_t now) {
  if (netMode != NetMode::Master || now - masterSince > 60000) return;
  int16_t n = WiFi.scanComplete();
  if (n == WIFI_SCAN_RUNNING) return;
  if (n >= 0) {
    for (int i = 0; i < n; ++i) {
      if (WiFi.SSID(i) != WIFI_AP_SSID) continue;
      const uint8_t* other = WiFi.BSSID(i);
      if (other && memcmp(other, ownApMac, 6) != 0 && memcmp(other, ownApMac, 6) < 0) {
        Serial.println("Hay otra placa maestra: me reinicio para unirme a ella");
        WiFi.scanDelete();
        restartAt = now + 200;
        return;
      }
    }
    WiFi.scanDelete();
  }
  if (now - lastMasterCheck >= 15000) {
    lastMasterCheck = now;
    WiFi.scanNetworks(true);                  // en segundo plano
  }
}

// Unida a una maestra que desaparece: tras 20 s sin conexión, reiniciar (buscará otra vez la Wi-Fi
// de casa, otra maestra o se hará maestra ella).
static void checkClient(uint32_t now) {
  if (netMode != NetMode::Client) return;
  if (WiFi.status() == WL_CONNECTED) {
    clientLostSince = 0;
  } else if (!clientLostSince) {
    clientLostSince = now ? now : 1;
  } else if (now - clientLostSince > 20000) {
    Serial.println("Sin la placa maestra desde hace 20 s: reiniciando");
    restartAt = now + 100;
  }
}

static void startNetwork() {
  makeBoardId();
  Serial.printf("Placa %s\n", boardId);
  stationMode = connectStation();
  netMode = NetMode::Home;
  if (!stationMode) {
    if (joinMaster()) {                       // la Wi-Fi de otra placa
      stationMode = true;
      netMode = NetMode::Client;
    } else {                                  // ninguna: esta es la maestra
      startAccessPoint();
      netMode = NetMode::Master;
      masterSince = millis();
      lastMasterCheck = masterSince;
    }
  }
  ota::setNetwork((uint8_t)netMode);          // tras actualizar: si no es la red de antes, vuelve atrás
  if (MDNS.begin(hostName)) {
    MDNS.addService("rkbx-luces", "udp", UDP_PORT);
    MDNS.addServiceTxt("rkbx-luces", "udp", "id", (const char*)boardId);   // (const: evita la ambigüedad con la versión char*)
    Serial.printf("mDNS: %s.local\n", hostName);
  }
  WiFi.setSleep(false);
  esp_wifi_set_ps(WIFI_PS_NONE);              // sin ahorro de energía: menos latencia

  if (udp.listen(UDP_PORT)) {
    Serial.printf("Escuchando UDP en el puerto %d\n", UDP_PORT);
    udp.onPacket([](AsyncUDPPacket packet) {
      if (isHello(packet.data(), packet.length())) {
        replyHello(packet);
        return;
      }
      enqueue(reinterpret_cast<const char*>(packet.data()), packet.length());
      udpStackFree = uxTaskGetStackHighWaterMark(nullptr);
    });
  } else {
    Serial.println("ERROR: no se pudo abrir el puerto UDP");
  }
  startWeb();
}

// ---------------------------------------------------------------------------
// Serie: los mismos JSON, una línea por comando (para probar sin Wi-Fi).
// ---------------------------------------------------------------------------
static bool serialCommand(char* line);   // órdenes de diagnóstico (más abajo)

static void readSerial() {
  static char line[512];
  static size_t used = 0;
  while (Serial.available()) {
    char ch = (char)Serial.read();
    if (ch == '\n' || ch == '\r') {
      line[used] = 0;
      if (used == 1 && (line[0] == 'v' || line[0] == 'V')) {
        logLevel = (logLevel + 1) % 3;
        Serial.printf("Registro de comandos: %s\n",
                      logLevel == 0 ? "desactivado" : logLevel == 1 ? "comandos (sin sync)" : "todo (con sync)");
      } else if (used && !serialCommand(line)) {
        enqueue(line, used);
      }
      used = 0;
    } else if (used < sizeof(line) - 1) {
      line[used++] = ch;
    }
  }
}

// ---------------------------------------------------------------------------
// ---------------------------------------------------------------------------
// Montaje (tiras, píxeles y segmentos): se guarda en la memoria del ESP32 (NVS)
// ---------------------------------------------------------------------------
// FastLED necesita el pin al compilar: un caso por cada pin que se puede elegir en la app
// (misma lista que CHANNEL_PINS / PINES en src/rkbx_practice/lights/layout.py).
// Velocidad de la tira: WS2811 a 800 kHz (normal) o 400 kHz (algunas tiras de 12 V). Se elige
// sin reprogramar (orden «khz 400» en el monitor serie) y se guarda en NVS («khz»).
static bool slowStrips = false;
static uint16_t framesPerSecond = FRAMES_PER_SECOND;
static bool wifiDisabled = false;

static CLEDController* addStrip(uint8_t pin, CRGB* data) {
#define RKBX_PIN(P)                                                          \
  case P:                                                                    \
    return slowStrips ? &FastLED.addLeds<WS2811_400, P, COLOR_ORDER>(data, 1) \
                      : &FastLED.addLeds<LED_TYPE, P, COLOR_ORDER>(data, 1);
  switch (pin) {
    RKBX_PIN(4) RKBX_PIN(13) RKBX_PIN(14) RKBX_PIN(16) RKBX_PIN(17) RKBX_PIN(18) RKBX_PIN(19)
    RKBX_PIN(21) RKBX_PIN(22) RKBX_PIN(23) RKBX_PIN(25) RKBX_PIN(26) RKBX_PIN(27) RKBX_PIN(32)
    RKBX_PIN(33)
    default: return nullptr;
  }
#undef RKBX_PIN
}

static bool validPin(uint8_t pin) {
  static const uint8_t ok[] = {4, 13, 14, 16, 17, 18, 19, 21, 22, 23, 25, 26, 27, 32, 33};
  for (uint8_t p : ok)
    if (p == pin) return true;
  return false;
}

// Pines válidos y sin repetir (si no, el de fábrica de ese canal o el primero libre).
static void fixPins(rl::StripLayout* l, int n) {
  static const uint8_t ok[] = {32, 33, 27, 14, 25, 26, 13, 4, 16, 17, 18, 19, 21, 22, 23};
  for (int s = 0; s < n; ++s) {
    auto used = [&](uint8_t p) {
      for (int k = 0; k < s; ++k)
        if (l[k].pin == p) return true;
      return false;
    };
    if (!validPin(l[s].pin) || used(l[s].pin)) l[s].pin = kDefaultPins[s];
    if (used(l[s].pin))
      for (uint8_t p : ok)
        if (!used(p)) {
          l[s].pin = p;
          break;
        }
  }
}

// Crea un controlador por tira con su pin (solo al arrancar: FastLED no permite quitarlos).
// ---------------------------------------------------------------------------
// Envío a las tiras
// ---------------------------------------------------------------------------
static uint8_t outScale[rl::MAX_STRIPS];     // brillo de salida de cada tira (0-255), lo aplica el envío
static float maxWatts = POWER_MAX_WATTS;     // límite de potencia (orden «vatios»; 0 = sin límite)
static float peakWatts = 0;                  // lo más que se ha pedido desde la última estadística
static uint32_t limitedFrames = 0;           // imágenes que se han bajado por el límite

// Brillo de salida de cada tira con la imagen actual, para no pasar de lo que aguanta su salida ni de lo
// que da la fuente (no toca los píxeles).
static void limitPower() {
  float w = 0;
  if (rl::powerScale(ledPtrs, engine.layout(), engine.stripCount(), maxWatts, POWER_MAX_STRIP_WATTS, PIXEL_WATTS,
                     outScale, &w, PIXEL_IDLE_WATTS))
    ++limitedFrames;
  if (w > peakWatts) peakWatts = w;
}

#if LED_OUTPUT_BITBANG
#include "soc/gpio_struct.h"

static portMUX_TYPE ledMux = portMUX_INITIALIZER_UNLOCKED;
static uint8_t wireOrder[3] = {0, 1, 2};     // byte n del cable = canal wireOrder[n] (0=R 1=G 2=B)
static uint8_t wireBuf[rl::MAX_PIXELS * 3];

static inline uint32_t IRAM_ATTR cycles() {
  uint32_t c;
  __asm__ __volatile__("rsr %0, ccount" : "=a"(c));
  return c;
}

// WS2811: cada bit es un pulso alto (corto = 0, largo = 1) dentro de un periodo fijo. Se
// genera contando ciclos de la CPU con las interrupciones desactivadas en este núcleo (el
// Wi-Fi va en el otro), en IRAM para no depender de la caché de la flash.
static void IRAM_ATTR sendWire(uint8_t pin, const uint8_t* d, size_t n, uint32_t t0h, uint32_t t1h,
                               uint32_t period) {
  const bool hi = pin >= 32;
  const uint32_t mask = 1u << (hi ? pin - 32 : pin);
  volatile uint32_t* set = hi ? &GPIO.out1_w1ts.val : &GPIO.out_w1ts;
  volatile uint32_t* clr = hi ? &GPIO.out1_w1tc.val : &GPIO.out_w1tc;
  portENTER_CRITICAL(&ledMux);
  uint32_t t = cycles();
  for (size_t i = 0; i < n; ++i) {
    uint8_t b = d[i];
    for (int k = 0; k < 8; ++k) {
      uint32_t th = (b & 0x80) ? t1h : t0h;
      b <<= 1;
      while (cycles() - t < period) {
      }
      t = cycles();
      *set = mask;
      while (cycles() - t < th) {
      }
      *clr = mask;
    }
  }
  while (cycles() - t < period) {
  }
  portEXIT_CRITICAL(&ledMux);
}

static void setupWire() {
  const char* o = WIRE_ORDER;
  for (int k = 0; k < 3 && o[k]; ++k) wireOrder[k] = o[k] == 'R' ? 0 : (o[k] == 'G' ? 1 : 2);
}

static void showLeds() {
  limitPower();
  // Tiempos (ns) como FastLED: 800 kHz → 0: 320 alto + 960 bajo, 1: 640 + 640.
  // 400 kHz (tiras lentas) → el doble.
  const uint32_t mhz = getCpuFrequencyMhz();
  const uint32_t f = slowStrips ? 2 : 1;
  const uint32_t t0h = 320 * f * mhz / 1000, t1h = 640 * f * mhz / 1000, period = 1280 * f * mhz / 1000;
  for (int s = 0; s < hwStrips; ++s) {
    int n = hwPixels[s];
    const uint8_t* px = reinterpret_cast<const uint8_t*>(leds[s]);
    for (int i = 0; i < n; ++i)
      for (int k = 0; k < 3; ++k)
        wireBuf[i * 3 + k] = (uint8_t)((px[i * 3 + wireOrder[k]] * (outScale[s] + 1)) >> 8);
    sendWire(hwPins[s], wireBuf, (size_t)n * 3, t0h, t1h, period);
  }
  // Las tiras guardan el color cuando la línea queda en bajo > 50 µs (siguiente fotograma: ms).
}

#else
static void showLeds() {
  limitPower();
  // La corrección de color de cada controlador es un brillo propio por tira (FastLED solo tiene uno global)
  for (int s = 0; s < engine.stripCount(); ++s)
    if (controllers[s]) controllers[s]->setCorrection(CRGB(outScale[s], outScale[s], outScale[s]));
  FastLED.show();
}
#endif

// La intensidad máxima la aplica el motor luz a luz (los destellos pueden ir por encima);
// el envío a las tiras va siempre al 100 %.
static void setOutBrightness(uint8_t master, uint8_t flash) {
  engine.setBrightness(master, flash);
#if !LED_OUTPUT_BITBANG
  FastLED.setBrightness(255);
#endif
}

static void createControllers() {
  const rl::StripLayout* l = engine.layout();
  hwStrips = 0;
  for (int s = 0; s < engine.stripCount(); ++s) {
#if LED_OUTPUT_BITBANG
    if (!validPin(l[s].pin)) continue;
    pinMode(l[s].pin, OUTPUT);
    digitalWrite(l[s].pin, LOW);
    controllers[s] = nullptr;
    hwPins[s] = l[s].pin;
    ++hwStrips;
#else
    controllers[s] = addStrip(l[s].pin, leds[s]);
    hwPins[s] = l[s].pin;
    if (controllers[s]) ++hwStrips;
#endif
  }
}

static bool needsRestart(const rl::StripLayout* l, int n) {
  if (n != hwStrips) return true;
  for (int s = 0; s < n; ++s)
    if (l[s].pin != hwPins[s]) return true;
  return false;
}

static void copyZoneSegs() {
  int gn = engine.globalStripCount();
  for (int s = 0; s < rl::MAX_GLOBAL_STRIPS; ++s) zoneSegs[s] = s < gn ? engine.globalSegments()[s] : 0;
  zoneSegsN = gn;
}

// Apaga todas las luces que se están usando. Hay que hacerlo ANTES de acortar una tira o de reiniciar con
// otro montaje: una luz a la que ya no se le envía nada se queda con el último color hasta quitarle la corriente.
static void allDark() {
  for (int s = 0; s < rl::MAX_STRIPS; ++s) fill_solid(leds[s], rl::MAX_PIXELS, CRGB::Black);
  showLeds();
}

// Aplica píxeles y partes al momento (los pines no cambian hasta reiniciar).
static void useLayout() {
  int n = engine.stripCount();
  const rl::StripLayout* l = engine.layout();
  allDark();                                  // todavía con el largo anterior
  for (int s = 0; s < hwStrips; ++s) {
    hwPixels[s] = s < n ? l[s].pixels : 1;
    if (controllers[s]) controllers[s]->setLeds(leds[s], hwPixels[s]);
  }
  copyZoneSegs();
  showLeds();
}

static void printLayout(const char* why) {
  int n = engine.stripCount();
  Serial.printf("Placa %s · montaje (%s): %d tiras, zonas %d-%d de %d:", boardId, why, n,
                engine.zone0() + 1, engine.zone0() + engine.localZoneCount(), engine.zoneCount());
  for (int s = 0; s < n; ++s)
    Serial.printf(" [tira %d: pin %d, %d píxeles, %d partes]", s + 1, engine.layout()[s].pin,
                  engine.layout()[s].pixels, engine.layout()[s].segments);
  Serial.println();
}

// NVS «layout2»: n, y por tira: píxeles (2 bytes), partes, pin.
static void saveLayout(const rl::StripLayout* l, int n) {
  uint8_t buf[1 + rl::MAX_STRIPS * 4];
  buf[0] = (uint8_t)n;
  for (int s = 0; s < n; ++s) {
    buf[1 + s * 4] = l[s].pixels & 0xFF;
    buf[2 + s * 4] = l[s].pixels >> 8;
    buf[3 + s * 4] = l[s].segments;
    buf[4 + s * 4] = l[s].pin;
  }
  prefs.putBytes("layout2", buf, 1 + n * 4);
}

static void loadLayout() {
  rl::StripLayout l[rl::MAX_STRIPS];
  int n = 0;
  uint8_t buf[1 + rl::MAX_STRIPS * 4];
  size_t got = prefs.getBytes("layout2", buf, sizeof(buf));
  if (got >= 5 && buf[0] >= 1 && buf[0] <= rl::MAX_STRIPS && got >= (size_t)(1 + buf[0] * 4)) {
    n = buf[0];
    for (int s = 0; s < n; ++s)
      l[s] = rl::StripLayout{(uint16_t)(buf[1 + s * 4] | (buf[2 + s * 4] << 8)), buf[3 + s * 4],
                             buf[4 + s * 4]};
  } else {
    n = DEFAULT_STRIPS;
    for (int s = 0; s < n; ++s) l[s] = rl::StripLayout{DEFAULT_PIXELS, DEFAULT_SEGMENTS, kDefaultPins[s]};
  }
  fixPins(l, n);
  engine.setLayout(l, n);
}

// Posición de las tiras en la sala: NVS «geom4» (n y 10 floats por tira: x, y, ángulo, largo,
// al revés, forma, curva, dónde dobla, proporción, cable entre partes). «geom3» (9, sin cable) se
// sigue leyendo.
constexpr int GEOM_F = 10;
static void saveGeometry(const rl::StripGeometry* g, int n) {
  float buf[rl::MAX_STRIPS * GEOM_F];
  for (int s = 0; s < n; ++s) {
    float* b = buf + s * GEOM_F;
    b[0] = g[s].x, b[1] = g[s].y, b[2] = g[s].angle, b[3] = g[s].len, b[4] = g[s].reverse ? 1.0f : 0.0f;
    b[5] = g[s].shape, b[6] = g[s].bend, b[7] = g[s].split, b[8] = g[s].ratio, b[9] = g[s].gap;
  }
  prefs.putUChar("geomn", (uint8_t)n);
  prefs.putBytes("geom4", buf, sizeof(float) * GEOM_F * n);
}

static void loadGeometry() {
  int n = prefs.getUChar("geomn", 0);
  if (n < 1 || n > rl::MAX_STRIPS) return;
  float buf[rl::MAX_STRIPS * GEOM_F];
  int per = GEOM_F;
  if (prefs.getBytes("geom4", buf, sizeof(buf)) < sizeof(float) * GEOM_F * n) {
    per = 9;                                           // versión anterior, sin cable entre partes
    if (prefs.getBytes("geom3", buf, sizeof(buf)) < sizeof(float) * per * n) return;
  }
  rl::StripGeometry g[rl::MAX_STRIPS];
  for (int s = 0; s < n; ++s) {
    const float* b = buf + s * per;
    g[s] = rl::StripGeometry{b[0], b[1], b[2], b[3], b[4] > 0.5f, (uint8_t)b[5], b[6], b[7], b[8],
                             per > 9 ? b[9] : 0.0f};
  }
  engine.setGeometry(g, n);
}

// Varias placas: numeración común de zonas. NVS «glob2»: tiras y zonas de todas las placas y 1.ª zona de
// esta (0 tiras = esta placa sola); las partes («sgN») y los centros («cxN») van en trozos, y solo se
// escribe el que cambia (la memoria flash se gasta).
static void putIfChanged(const char* key, const void* data, size_t len) {
  uint8_t old[2 * rl::CHUNK_ZONES];
  if (prefs.isKey(key) && prefs.getBytesLength(key) == len && prefs.getBytes(key, old, sizeof(old)) == len &&
      !memcmp(old, data, len))
    return;
  prefs.putBytes(key, data, len);
}

static void saveChunk(int stripAt, const uint8_t* segs, int n, int zoneAt, const uint16_t* cx, int ncx) {
  char key[12];
  if (n > 0) {
    snprintf(key, sizeof(key), "sg%d", stripAt / rl::CHUNK_STRIPS);
    putIfChanged(key, segs, n);
  }
  if (ncx > 0) {
    snprintf(key, sizeof(key), "cx%d", zoneAt / rl::CHUNK_ZONES);
    putIfChanged(key, cx, ncx * sizeof(uint16_t));
  }
}

static void saveGlobal(const rl::Command& c) {
  int zones = 0;
  for (int i = 0; i < c.globalCount; ++i) zones += c.globalSegs[i];
  uint16_t head[3] = {(uint16_t)(c.totalStrips > c.globalCount ? c.totalStrips : c.globalCount),
                      (uint16_t)(c.totalZones > zones ? c.totalZones : zones), c.zone0};
  putIfChanged("glob2", head, sizeof(head));
  saveChunk(0, c.globalSegs, c.globalCount, 0, c.cx, c.cxCount);
}

static void loadGlobal() {
  uint16_t head[3];
  if (prefs.getBytes("glob2", head, sizeof(head)) != sizeof(head) || head[0] == 0) return;
  for (int k = 0; k * rl::CHUNK_STRIPS < head[0] || k * rl::CHUNK_ZONES < head[1]; ++k) {
    uint8_t segs[rl::CHUNK_STRIPS];
    uint16_t cx[rl::CHUNK_ZONES];
    char key[12];
    snprintf(key, sizeof(key), "sg%d", k);
    int n = k * rl::CHUNK_STRIPS < head[0] ? (int)prefs.getBytes(key, segs, sizeof(segs)) : 0;
    snprintf(key, sizeof(key), "cx%d", k);
    int ncx = k * rl::CHUNK_ZONES < head[1] ? (int)(prefs.getBytes(key, cx, sizeof(cx)) / sizeof(uint16_t)) : 0;
    if (k == 0) {
      if (n == 0) return;
      engine.setGlobal(segs, n, head[2], cx, ncx, head[0], head[1]);
    } else {
      engine.addGlobal(k * rl::CHUNK_STRIPS, segs, n, k * rl::CHUNK_ZONES, cx, ncx);
    }
  }
}

// ---------------------------------------------------------------------------
// Micrófono (MAX9814 en GPIO34)
// ---------------------------------------------------------------------------

static bool micBegin() {
  i2s_config_t cfg = {};
  cfg.mode = (i2s_mode_t)(I2S_MODE_MASTER | I2S_MODE_RX | I2S_MODE_ADC_BUILT_IN);
  cfg.sample_rate = MIC_SAMPLE_RATE;
  cfg.bits_per_sample = I2S_BITS_PER_SAMPLE_16BIT;
  cfg.channel_format = I2S_CHANNEL_FMT_ONLY_LEFT;
  cfg.communication_format = I2S_COMM_FORMAT_STAND_I2S;
  cfg.dma_buf_count = 4;
  cfg.dma_buf_len = 256;
  if (i2s_driver_install(I2S_NUM_0, &cfg, 0, nullptr) != ESP_OK) return false;
  if (i2s_set_adc_mode(ADC_UNIT_1, (adc1_channel_t)MIC_ADC_CHANNEL) != ESP_OK) return false;
  adc1_config_channel_atten((adc1_channel_t)MIC_ADC_CHANNEL, ADC_ATTEN_DB_11);
  return i2s_adc_enable(I2S_NUM_0) == ESP_OK;
}

static const char* micSectionName() {
  switch (mic.section()) {
    case rl::MicAnalyzer::Section::Silent: return "silencio";
    case rl::MicAnalyzer::Section::NoBeat: return "sin ritmo";
    case rl::MicAnalyzer::Section::Breakdown: return "breakdown";
    case rl::MicAnalyzer::Section::Drop: return "drop";
    default: return "con bombo";
  }
}

static void micPoll(uint32_t now) {
  if (!micReady) return;
  static uint16_t buf[256];
  for (int k = 0; k < 8; ++k) {               // lo que haya en el DMA, sin esperar
    size_t got = 0;
    if (i2s_read(I2S_NUM_0, buf, sizeof(buf), &got, 0) != ESP_OK || got == 0) break;
    int n = (int)(got / 2);
    for (int i = 0; i < n; ++i) micMean += ((buf[i] & 0x0FFF) - micMean) * 0.0005f;
    mic.addSamples(buf, n, micRate);
    micCount += (uint32_t)n;
  }
  if (now - micRateMs >= 1000) {
    if (micRateMs && micCount) micRate += ((micCount * 1000.0f / (now - micRateMs)) - micRate) * 0.5f;
    micCount = 0;
    micRateMs = now;
    micPresent = micMean > 900 && micMean < 2400;
  }
  bool want = micPresent && (micMode == 1 || (micMode == 2 && now - lastAppFxMs > MIC_AUTO_AFTER_MS));
  if (want != micActive) {
    micActive = want;
    Serial.println(want ? "Modo micrófono: las luces siguen lo que oye la placa" : "Modo micrófono: manda la app");
    if (want) micShow.restart();
    engine.forget();                        // al volver la app, su `sync` pone el efecto que toca
  }
  if (micActive) {
    static rl::Command out[4];
    int n = micShow.update(mic, now, out, 4);
    for (int i = 0; i < n; ++i) engine.apply(out[i], now);
  }
}

static void applyCommand(const rl::Command& c, uint32_t now) {
  if (c.fx == rl::Fx::Mic) {
    micMode = c.micMode;
    if (prefs.getUChar("mic", 2) != micMode) prefs.putUChar("mic", micMode);
    if (micMode == 2) lastAppFxMs = now;      // vuelve la app: no saltar al micrófono enseguida
    Serial.printf("Modo micrófono: %s\n", micMode == 1 ? "on" : micMode == 0 ? "off" : "auto");
    return;
  }
  if (c.fx != rl::Fx::Brightness && c.fx != rl::Fx::Layout && c.fx != rl::Fx::Map) {
    // Un `sync` que trae el efecto puesto también cuenta: la app sigue mandando
    if (c.fx != rl::Fx::Sync || c.set != rl::Fx::None) lastAppFxMs = now;
    if (micActive && micMode == 1) return;    // manda el micrófono: los efectos de la app se ignoran
    if (micActive && c.fx == rl::Fx::Sync) return;
  }
  if (c.fx == rl::Fx::Brightness) {
    float pct = c.level > 100 ? 100 : c.level;
    uint8_t savedFlash = prefs.getUChar("flashb", 100);
    float fl = c.flash >= 0 ? (c.flash > 100 ? 100 : c.flash) : (savedFlash <= 100 ? savedFlash : 100);
    setOutBrightness(rl::brightnessFromPercent(pct), rl::brightnessFromPercent(fl));
    if ((int)(pct + 0.5f) != prefs.getUChar("bright", 255)) prefs.putUChar("bright", (uint8_t)(pct + 0.5f));
    if ((int)(fl + 0.5f) != savedFlash) prefs.putUChar("flashb", (uint8_t)(fl + 0.5f));
    Serial.printf("Intensidad máxima: %.0f %% · destellos %.0f %% (guardada)\n", pct, fl);
    return;
  }
  if (c.fx == rl::Fx::Layout) {
    rl::StripLayout l[rl::MAX_STRIPS];
    int n = c.layoutCount;
    for (int s = 0; s < n; ++s) l[s] = c.layout[s];
    n = rl::sanitizeLayout(l, n);
    fixPins(l, n);
    saveLayout(l, n);
    if (c.hasGeometry) saveGeometry(c.geometry, n);
    saveGlobal(c);
    if (needsRestart(l, n)) {                 // otros pines u otro nº de tiras: reiniciar
      Serial.println("Montaje con otros pines u otro número de tiras: guardado, reiniciando…");
      restartAt = now + 300;
      return;
    }
    rl::Command fixed = c;                    // montaje ya saneado (pines corregidos)
    fixed.layoutCount = (uint8_t)n;
    for (int s = 0; s < n; ++s) fixed.layout[s] = l[s];
    engine.applyLayout(fixed);
    useLayout();
    printLayout("nuevo, guardado");
    return;
  }
  if (c.fx == rl::Fx::Map) {                  // otro trozo de la numeración común
    saveChunk(c.stripAt, c.globalSegs, c.globalCount, c.zoneAt, c.cx, c.cxCount);
    engine.apply(c, now);
    copyZoneSegs();
    return;
  }
  engine.apply(c, now);
  if (c.fx != rl::Fx::Sync) {
    digitalWrite(STATUS_LED_PIN, HIGH);
    statusLedOffAt = now + 30;
  }
}

// Al encender (decisión del usuario, 25 diciembre 2026): todas las tiras se llenan a la vez de naranja Mixlight y cada
// una se queda con tantos puntos como el número de su salida, de su color (TIRA 1 un punto rojo, 2 dos verdes, 3 tres
// azules, 4 cuatro blancos). Dura 1 s con cualquier largo; los puntos siguen puestos mientras busca la Wi-Fi.
static uint32_t bootShownAt = 0;

static void bootAnimation() {
  const CRGB colors[rl::MAX_STRIPS] = {CRGB::Red,    CRGB::Green, CRGB::Blue,   CRGB::White,
                                       CRGB::Yellow, CRGB::Cyan,  CRGB::Purple, CRGB::Orange};
  const CRGB orange(222, 32, 7);              // #F0632F sin la curva gamma de una pantalla
  const uint32_t fillMs = 600, fadeMs = 400, start = millis();
  for (uint32_t t = 0; t <= fillMs + fadeMs; t = millis() - start) {
    for (int s = 0; s < engine.stripCount(); ++s) {
      const int n = engine.layout()[s].pixels;
      const int lit = t >= fillMs ? n : (int)((uint32_t)n * t / fillMs) + 1;
      const uint8_t fade = t <= fillMs ? 255 : 255 - 255 * (t - fillMs) / fadeMs;
      for (int i = 0; i < n; ++i) {
        CRGB c = i < lit ? orange : CRGB(CRGB::Black);
        c.nscale8(fade);
        if (t > fillMs && rl::bootDot(s, i, n)) c = colors[s];
        leds[s][i] = c;
      }
    }
    showLeds();
    delay(10);
  }
  for (int s = 0; s < engine.stripCount(); ++s)
    for (int i = 0; i < engine.layout()[s].pixels; ++i)
      leds[s][i] = rl::bootDot(s, i, engine.layout()[s].pixels) ? colors[s] : CRGB(CRGB::Black);
  showLeds();
  bootShownAt = millis();
}

// ---------------------------------------------------------------------------
// Órdenes de diagnóstico por el monitor serie (pedido: luces que se encienden al azar).
//   ?            ayuda
//   khz 400|800  velocidad de la tira (se guarda y reinicia)
//   fps N        fotogramas por segundo (10-400, solo hasta reiniciar)
//   pixels N     puntos de luz de todas las tiras (se guarda; luego ponlo igual en «Mis tiras»)
//   rojo / verde / azul / blanco / negro   toda la tira de un color fijo
//   wifi off     apaga el Wi-Fi (para ver si interfiere); «wifi on» reinicia
//   tx bajo|medio|alto potencia de emisión del Wi-Fi (menos picos de consumo); se guarda
//   pin N 1|0    pone el pin N fijo a 3,3 V o 0 V para medirlo con el polímetro (deja de
//                enviar a esa tira hasta reiniciar)
//   probar N M   sin polímetro: con un cable del pin N al pin M (34 o 35, solo entrada), pone N
//                alto y bajo y lee M: dice si el pin N sigue funcionando
//   clave X      contraseña para actualizar el programa por Wi-Fi («clave quitar» la desactiva)
//   info         estado
// ---------------------------------------------------------------------------
static void solidColor(const char* name) {
  rl::Command c;
  c.fx = rl::Fx::Color;
  c.hasColor = rl::parseColor(name, c.color);
  c.zoneMask = rl::ZoneSet::all();
  engine.apply(c, millis());
  Serial.printf("Toda la tira: %s\n", name);
}

static bool serialCommand(char* line) {
  while (*line == ' ') ++line;
  if (*line == '{') return false;                       // JSON: comando normal
  int n = 0;
  if (!strcmp(line, "?") || !strcmp(line, "help") || !strcmp(line, "ayuda")) {
    Serial.println("Ordenes: khz 400|800 · fps N · pixels N · rojo|verde|azul|blanco|negro · "
                   "wifi off|on · tx bajo|medio|alto · vatios N · mic on|off|auto · clave CONTRASEÑA · pin N 1|0 · probar N M · info · v (registro). O un JSON como los de la app.");
    return true;
  }
  if (ota::serialCommand(line)) return true;            // contraseña para actualizar por Wi-Fi
  if (!strcmp(line, "info")) {
    Serial.printf("Programa %s · actualización por Wi-Fi: %s\n", ota::build(),
                  !strcmp(ota::state(), "off") ? "desactivada (escribe «clave» y una contraseña)"
                  : ota::testing() ? "comprobando el programa nuevo" : "activada");
    Serial.printf("Potencia Wi-Fi: %s\n", txLevel == 2 ? "baja" : txLevel == 1 ? "media" : "alta");
    Serial.printf("Placa %s · %s · %d tiras · %d fps · tira a %s kHz · brillo %d\n", boardId,
                  wifiDisabled ? "Wi-Fi apagado" : (stationMode ? WiFi.localIP().toString().c_str()
                                                               : WiFi.softAPIP().toString().c_str()),
                  engine.stripCount(), framesPerSecond, slowStrips ? "400" : "800", engine.brightness());
    if (!micReady)
      Serial.println("Micrófono: no se pudo iniciar el ADC");
    else
      Serial.printf("Micrófono: %s · modo %s%s · entrada %.0f (≈%.2f V) · %.0f muestras/s · %.1f BPM · %s\n",
                    micPresent ? "conectado" : "no se detecta", micMode == 1 ? "on" : micMode == 0 ? "off" : "auto",
                    micActive ? " (activo)" : "", micMean, micMean * 3.3f / 4095, micRate, mic.bpm(),
                    micSectionName());
    if (maxWatts > 0)
      Serial.printf("Límite de potencia: %.0f W (%.2f W por luz en blanco)\n", maxWatts, PIXEL_WATTS);
    else
      Serial.println("Límite de potencia: sin límite");
    Serial.printf("Límite de cada salida: %d W\n", (int)POWER_MAX_STRIP_WATTS);
    Serial.printf("Memoria libre: %lu bytes · pila de la red: %lu de 4096\n", (unsigned long)ESP.getFreeHeap(),
                  (unsigned long)udpStackFree);
    printLayout("ahora");
    return true;
  }
  if (!strncmp(line, "mic ", 4)) {
    rl::Command c;
    c.fx = rl::Fx::Mic;
    c.micMode = !strcmp(line + 4, "on") ? 1 : !strcmp(line + 4, "off") ? 0 : 2;
    applyCommand(c, millis());
    return true;
  }
  if (sscanf(line, "vatios %d", &n) == 1) {
    // Lo que da la fuente del controlador: la placa con jack redondo, 80 W (Mean Well GST90A12).
    n = n < 0 ? 0 : (n > 300 ? 300 : n);
    maxWatts = (float)n;
    prefs.putUShort("maxw", (uint16_t)n);
    if (n)
      Serial.printf("Límite de potencia: %d W (guardado)\n", n);
    else
      Serial.println("Sin límite de potencia (guardado). Ojo: la fuente puede cortar en un strobe blanco.");
    return true;
  }
  if (sscanf(line, "khz %d", &n) == 1) {
    if (n != 400 && n != 800) {
      Serial.println("Usa khz 400 o khz 800");
      return true;
    }
    prefs.putUChar("khz", n == 400 ? 1 : 0);
    Serial.printf("Tira a %d kHz: guardado, reiniciando…\n", n);
    restartAt = millis() + 300;
    return true;
  }
  if (sscanf(line, "fps %d", &n) == 1) {
    framesPerSecond = (uint16_t)(n < 10 ? 10 : (n > 400 ? 400 : n));
    Serial.printf("%d fotogramas por segundo (hasta reiniciar)\n", framesPerSecond);
    return true;
  }
  if (sscanf(line, "pixels %d", &n) == 1) {
    rl::Command c;
    c.fx = rl::Fx::Layout;
    c.layoutCount = (uint8_t)engine.stripCount();
    for (int s = 0; s < c.layoutCount; ++s) {
      c.layout[s] = engine.layout()[s];
      c.layout[s].pixels = (uint16_t)(n < 1 ? 1 : (n > rl::MAX_PIXELS ? rl::MAX_PIXELS : n));
    }
    applyCommand(c, millis());
    Serial.println("Pon el mismo número en «Mis tiras…» de la app (si no, la app lo cambia al activar Luces)");
    return true;
  }
  if (!strcmp(line, "wifi off")) {
    wifiDisabled = true;
    udp.close();
    WiFi.disconnect(true);
    WiFi.mode(WIFI_OFF);
    Serial.println("Wi-Fi apagado (solo se puede mandar por aquí). «wifi on» lo vuelve a encender");
    return true;
  }
  if (!strcmp(line, "tx bajo") || !strcmp(line, "tx medio") || !strcmp(line, "tx alto")) {
    // Menos potencia = picos de consumo más pequeños (contra el «brownout» al encender el Wi-Fi).
    txLevel = !strcmp(line, "tx bajo") ? 2 : (!strcmp(line, "tx medio") ? 1 : 0);
    prefs.putUChar("txp", txLevel);
    applyTxPower();
    Serial.printf("Potencia Wi-Fi: %s (guardada)\n",
                  txLevel == 2 ? "baja (8,5 dBm)" : txLevel == 1 ? "media (13 dBm)" : "alta (19,5 dBm)");
    return true;
  }
  int pinNum = 0, level = 0;
  if (sscanf(line, "pin %d %d", &pinNum, &level) == 2) {
    // Comprobar si el pin del ESP32 sigue vivo (p. ej. tras un corto con los 12 V).
    if (!validPin((uint8_t)pinNum)) {
      Serial.println("Pin no válido (usa uno de los de las tiras: 4, 13, 14, 16-19, 21-23, 25-27, 32, 33)");
      return true;
    }
    pinMode(pinNum, OUTPUT);
    digitalWrite(pinNum, level ? HIGH : LOW);
    Serial.printf("Pin %d fijo a %s: mídelo entre ese pin y GND (debe dar ~%s V). Reinicia para volver a las luces\n",
                  pinNum, level ? "ALTO" : "BAJO", level ? "3,3" : "0");
    return true;
  }
  int readPin = 0;
  if (sscanf(line, "probar %d %d", &pinNum, &readPin) == 2) {
    if (!validPin((uint8_t)pinNum) || readPin < 0 || readPin > 39 || (readPin >= 6 && readPin <= 11) ||
        readPin == pinNum) {
      Serial.println("Uso: probar 26 34  (cable del pin 26 al 34; el 34 y el 35 solo leen, son seguros)");
      return true;
    }
    pinMode(readPin, INPUT);
    pinMode(pinNum, OUTPUT);
    int highs = 0, lows = 0;
    for (int k = 0; k < 10; ++k) {
      digitalWrite(pinNum, HIGH);
      delay(5);
      highs += digitalRead(readPin) == HIGH;
      digitalWrite(pinNum, LOW);
      delay(5);
      lows += digitalRead(readPin) == LOW;
    }
    bool ok = highs == 10 && lows == 10;
    Serial.printf("Pin %d → pin %d: alto %d/10, bajo %d/10 → %s\n", pinNum, readPin, highs, lows,
                  ok ? "EL PIN FUNCIONA" : (highs == 0 ? "EL PIN NO SUBE (dañado o cable mal puesto)"
                                                       : "RESPUESTA RARA (revisa el cable)"));
    Serial.println("Reinicia (botón EN) para volver a las luces");
    return true;
  }
  if (!strcmp(line, "wifi on")) {
    restartAt = millis() + 100;
    return true;
  }
  static const char* colors[] = {"rojo", "verde", "azul", "blanco", "negro", "red", "green", "blue", "white"};
  for (const char* c : colors)
    if (!strcmp(line, c)) {
      solidColor(c);
      return true;
    }
  return false;
}

void setup() {
  Serial.begin(115200);
  pinMode(STATUS_LED_PIN, OUTPUT);

  enqueueMutex = xSemaphoreCreateMutex();
  prefs.begin("rkbx", false);
  ota::begin(prefs);                          // ¿programa recién actualizado? Queda a prueba
  txLevel = prefs.getUChar("txp", 0);           // potencia del Wi-Fi (orden «tx» del monitor)
  loadLayout();                               // el último montaje enviado desde la app
  loadGeometry();                             // y dónde está cada tira en la sala
  loadGlobal();                               // y, con varias placas, qué zonas le tocan
  slowStrips = prefs.getUChar("khz", 0) == 1;  // velocidad de la tira (orden «khz» del monitor)
  createControllers();                        // un controlador por tira, con su pin
  // Intensidad máxima: la última enviada desde la app (en %), o BRIGHTNESS de config.h.
  uint8_t savedPct = prefs.getUChar("bright", 255);
  uint8_t savedFlash = prefs.getUChar("flashb", 100);
  uint16_t savedW = prefs.getUShort("maxw", 0xFFFF);
  if (savedW != 0xFFFF) maxWatts = savedW;
  setOutBrightness(savedPct <= 100 ? rl::brightnessFromPercent(savedPct) : BRIGHTNESS,
                   rl::brightnessFromPercent(savedFlash <= 100 ? savedFlash : 100));
#if LED_OUTPUT_BITBANG
  setupWire();
  Serial.println("Envío a las tiras: propio (sin interrupciones del Wi-Fi)");
#else
  FastLED.setDither(DISABLE_DITHER);          // sin parpadeo de tramado a alta tasa de refresco
  Serial.println("Envío a las tiras: FastLED (RMT)");
#endif
  for (int s = 0; s < rl::MAX_STRIPS; ++s) ledPtrs[s] = reinterpret_cast<rl::RGB*>(leds[s]);

  useLayout();
  micMode = prefs.getUChar("mic", 2);
  micReady = micBegin();
  Serial.println(micReady ? "Micrófono: ADC en marcha (GPIO34)" : "Micrófono: no se pudo iniciar el ADC");
  commandQueue = xQueueCreate(32, sizeof(rl::Command));   // ~1 KB por comando
  logQueue = xQueueCreate(32, sizeof(LogLine));

  if (!ota::testing()) bootAnimation();       // recién actualizado: cuanto antes a la red

  // Visto en real: «Brownout detector was triggered» al encender el Wi-Fi → la placa se reinicia
  // sin parar y no da tiempo a escribir en el monitor. Si el último reinicio fue por brownout:
  // potencia del Wi-Fi baja (guardada) y unos segundos antes de encenderlo para poder escribir
  // («wifi off», «tx …», «info»).
  if (esp_reset_reason() == ESP_RST_BROWNOUT) {
    txLevel = 2;
    prefs.putUChar("txp", txLevel);
    Serial.println("ATENCIÓN: la placa se reinició por falta de tensión (brownout).");
    Serial.println("Potencia del Wi-Fi puesta en baja. El Wi-Fi se enciende en 10 s:");
    Serial.println("escribe «wifi off» + Intro para arrancar sin Wi-Fi (y ver si así no se reinicia).");
    unsigned long until = millis() + 10000;
    while (millis() < until && !wifiDisabled) {
      readSerial();
      delay(20);
    }
  }
  if (!wifiDisabled) startNetwork();
  while (bootShownAt && millis() - bootShownAt < 1500) delay(10);   // que dé tiempo a contar los puntos

  // Reposo hasta que llegue el primer comando: destellos suaves (como lights.idle en la app).
  rl::Command idle;
  idle.fx = rl::Fx::Twinkle;
  rl::parseColor("blanco", idle.color);
  idle.hasColor = true;
  rl::parseColor("azul", idle.color2);
  idle.hasColor2 = true;
  idle.density = 0.06f;
  engine.apply(idle, millis());
  Serial.println("Escribe «v» + Intro para cambiar el registro de comandos (nada / comandos / todo)");
  printLayout("al arrancar");
  Serial.println("Listo");
}

void loop() {
  static uint32_t lastFrameUs = 0, lastStats = 0, frames = 0;
  static bool dark = false;
  uint32_t now = millis();

  // Recibiendo un programa por Wi-Fi: escribir en la memoria frena el dibujo, así que luces apagadas.
  if (ota::active()) {
    if (!dark) {
      for (int s = 0; s < rl::MAX_STRIPS; ++s) fill_solid(leds[s], rl::MAX_PIXELS, CRGB::Black);
      showLeds();
      dark = true;
      ota::lightsAreOff();
    }
    if (ota::restartNeeded()) ESP.restart();
    printLog();
    delay(5);
    return;
  }
  if (dark) {                                 // no se completó: sigue como estaba
    dark = false;
    xQueueReset(commandQueue);
  }
  ota::poll(now, wifiDisabled || (webUp && (!stationMode || WiFi.status() == WL_CONNECTED)));

  rl::Command c;
  while (xQueueReceive(commandQueue, &c, 0) == pdTRUE) applyCommand(c, now);
  micPoll(now);
  readSerial();
  printLog();

  if (restartAt && (int32_t)(now - restartAt) >= 0) {   // pines nuevos o red
    allDark();                                // lo que ya no esté en el montaje nuevo no se queda encendido
    ota::beforeRestart();
    ESP.restart();
  }
  if (!wifiDisabled) {
    checkOtherMaster(now);
    checkClient(now);
  }

  if (statusLedOffAt && (int32_t)(now - statusLedOffAt) >= 0) {
    digitalWrite(STATUS_LED_PIN, LOW);
    statusLedOffAt = 0;
  }

  uint32_t us = micros();
  if (us - lastFrameUs >= 1000000u / framesPerSecond) {
    lastFrameUs = us;
    engine.render(now, ledPtrs);
    showLeds();
    ++frames;
  }

  if (now - lastStats >= 10000) {
    Serial.printf("[%lus] paquetes %lu · inválidos %lu · perdidos %lu · recuperados %lu · %lu fps · sync %.1f BPM · pico %.0f W%s\n",
                  (unsigned long)(now / 1000), (unsigned long)packetsReceived,
                  (unsigned long)packetsInvalid, (unsigned long)packetsDropped, (unsigned long)engine.recovered(),
                  (unsigned long)(frames * 1000 / (now - lastStats + 1)), engine.lastSyncBpm(), peakWatts,
                  limitedFrames ? " (limitado)" : "");
    if (micActive) Serial.printf("      micrófono: %.1f BPM · %s · nivel %.2f\n", mic.bpm(), micSectionName(), mic.rms());
    peakWatts = 0;
    limitedFrames = 0;
    frames = 0;
    lastStats = now;
  }
}
