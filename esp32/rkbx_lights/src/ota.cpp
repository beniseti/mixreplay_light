#include "ota.h"

#include <ArduinoJson.h>
#include <esp_ota_ops.h>
#include <esp_timer.h>
#include <mbedtls/md.h>
#include <mbedtls/sha256.h>

namespace ota {

// Va dentro de cada programa que se puede actualizar por Wi-Fi. Uno que no la lleve (otro archivo, o una
// versión de antes) se rechaza: dejaría la placa sin actualización por Wi-Fi.
static const char kMarker[] = "RKBX-LUCES-WIFI-UPDATE-1";
constexpr size_t kMarkerLen = sizeof(kMarker) - 1;
constexpr uint32_t kNonceMs = 60000, kGrantMs = 30000;
constexpr uint32_t kHealthyMs = 20000;        // funcionando y en la red este tiempo: se da por bueno
constexpr uint64_t kGuardUs = 120000000ULL;   // sin confirmarse en 2 min: volver al anterior

static Preferences* prefs = nullptr;
static uint8_t key[32];
static volatile bool hasKey = false;
static char buildId[9] = "";
static volatile bool isTesting = false;
static uint32_t healthySince = 0;
static esp_timer_handle_t guard = nullptr;
static uint8_t network = 0;

static volatile bool isActive = false, isDark = false, isDone = false;

// Solo los usa la tarea del servidor web
static char nonce[33] = "";
static uint32_t nonceAt = 0;
static uint8_t grantedSha[32];
static size_t grantedSize = 0;
static uint32_t grantedAt = 0;

static void toHex(const uint8_t* in, size_t n, char* out) {
  for (size_t i = 0; i < n; ++i) snprintf(out + i * 2, 3, "%02x", in[i]);
}

static bool fromHex(const char* in, uint8_t* out, size_t n) {
  if (!in || strlen(in) != n * 2) return false;
  for (size_t i = 0; i < n * 2; ++i) {
    char c = in[i];
    int v = c >= '0' && c <= '9' ? c - '0' : c >= 'a' && c <= 'f' ? c - 'a' + 10 : -1;
    if (v < 0) return false;
    out[i / 2] = (uint8_t)(i % 2 ? out[i / 2] | v : v << 4);
  }
  return true;
}

// ---------------------------------------------------------------------------
// Programa a prueba y vuelta al anterior
// ---------------------------------------------------------------------------
static void confirm() {
  if (!isTesting) return;
  if (esp_ota_mark_app_valid_cancel_rollback() != ESP_OK) return;   // se reintenta en el siguiente poll()
  isTesting = false;
  if (guard) esp_timer_stop(guard);
  Serial.printf("Programa %s: funciona, se queda\n", buildId);
}

// Reiniciar sin haber confirmado: el arranque del ESP32 pone el programa anterior.
static void goBack(void*) { esp_restart(); }

void begin(Preferences& p) {
  prefs = &p;
  toHex(esp_ota_get_app_description()->app_elf_sha256, 4, buildId);
  hasKey = prefs->getBytes("otakey", key, sizeof(key)) == sizeof(key);
  esp_ota_img_states_t st;
  isTesting = esp_ota_get_state_partition(esp_ota_get_running_partition(), &st) == ESP_OK &&
              st == ESP_OTA_IMG_PENDING_VERIFY;
  Serial.printf("Programa %s%s\n", buildId, isTesting ? " (recién actualizado, a prueba)" : "");
  if (!isTesting) return;
  esp_timer_create_args_t args = {};
  args.callback = goBack;
  args.name = "ota";
  if (esp_timer_create(&args, &guard) == ESP_OK) esp_timer_start_once(guard, kGuardUs);
}

bool testing() { return isTesting; }

void setNetwork(uint8_t net) {
  network = net;
  // Un programa sin la clave de la Wi-Fi de casa dejaría la placa fuera de la red: volver al anterior.
  if (isTesting && prefs->getUChar("otanet", net) != net) {
    Serial.println("El programa nuevo no ha vuelto a la misma Wi-Fi: se pone el anterior");
    Serial.flush();
    goBack(nullptr);
  }
}

void poll(uint32_t now, bool reachable) {
  if (!isTesting) return;
  if (!reachable) {
    healthySince = 0;
  } else if (!healthySince) {
    healthySince = now ? now : 1;
  } else if (now - healthySince >= kHealthyMs) {
    confirm();
  }
}

void beforeRestart() {
  if (healthySince) confirm();
}

bool active() { return isActive; }
void lightsAreOff() { isDark = true; }
bool restartNeeded() { return isDone; }
const char* build() { return buildId; }
const char* state() { return isTesting ? "testing" : hasKey ? "ready" : "off"; }

// ---------------------------------------------------------------------------
// Contraseña (monitor serie)
// ---------------------------------------------------------------------------
bool serialCommand(const char* line) {
  if (strncmp(line, "clave", 5) != 0 || (line[5] && line[5] != ' ')) return false;
  const char* pass = line[5] ? line + 6 : "";
  size_t n = strlen(pass);
  if (!n) {
    Serial.println(hasKey ? "Actualización por Wi-Fi: activada. «clave NUEVA» la cambia y «clave quitar» la desactiva."
                          : "Actualización por Wi-Fi: desactivada. Escribe «clave» y tu contraseña (8 o más).");
    return true;
  }
  if (!strcmp(pass, "quitar")) {
    prefs->remove("otakey");
    hasKey = false;
    Serial.println("Contraseña quitada: ya no se puede actualizar por Wi-Fi");
    return true;
  }
  bool ok = n >= 8 && n <= 64;
  for (size_t i = 0; i < n; ++i) ok = ok && pass[i] > ' ' && pass[i] < 127;
  if (!ok) {
    Serial.println("La contraseña tiene que tener de 8 a 64 letras o números, sin espacios, acentos ni ñ");
    return true;
  }
  uint8_t k[32];
  mbedtls_sha256_context sha;
  mbedtls_sha256_init(&sha);
  mbedtls_sha256_starts_ret(&sha, 0);
  mbedtls_sha256_update_ret(&sha, reinterpret_cast<const uint8_t*>("rkbx-luces:"), 11);
  mbedtls_sha256_update_ret(&sha, reinterpret_cast<const uint8_t*>(pass), n);
  mbedtls_sha256_finish_ret(&sha, k);
  mbedtls_sha256_free(&sha);
  if (prefs->putBytes("otakey", k, sizeof(k)) != sizeof(k)) {
    Serial.println("ERROR: no se pudo guardar la contraseña");
    return true;
  }
  hasKey = false;                             // la tarea web no la usa a medio copiar
  memcpy(key, k, sizeof(key));
  hasKey = true;
  Serial.printf("Contraseña guardada (%u caracteres): ya se puede actualizar por Wi-Fi\n", (unsigned)n);
  return true;
}

// ---------------------------------------------------------------------------
// Servidor web
// ---------------------------------------------------------------------------
static esp_err_t fail(httpd_req_t* req, const char* code, const char* text) {
  char buf[256];
  snprintf(buf, sizeof(buf), "{\"error\":\"%s\",\"text\":\"%s\"}", code, text);
  httpd_resp_set_status(req, "403 Forbidden");
  httpd_resp_set_type(req, "application/json");
  Serial.printf("Actualizar: %s\n", text);
  return httpd_resp_sendstr(req, buf);
}

static esp_err_t notReady(httpd_req_t* req) {
  if (!hasKey)
    return fail(req, "no_password",
                "La placa no tiene contraseña. Conéctala por USB y escribe en el monitor: clave TU_CONTRASEÑA");
  return fail(req, "testing", "La placa está comprobando el último programa. Espera medio minuto.");
}

static esp_err_t webNonce(httpd_req_t* req) {
  if (!hasKey || isTesting) return notReady(req);
  uint8_t raw[16];
  esp_fill_random(raw, sizeof(raw));
  toHex(raw, sizeof(raw), nonce);
  nonceAt = millis();
  char buf[56];
  snprintf(buf, sizeof(buf), "{\"nonce\":\"%s\"}", nonce);
  httpd_resp_set_type(req, "application/json");
  httpd_resp_set_hdr(req, "Cache-Control", "no-store");
  return httpd_resp_sendstr(req, buf);
}

static esp_err_t webStart(httpd_req_t* req) {
  char body[400];
  if (!hasKey || isTesting) return notReady(req);
  if (req->content_len == 0 || req->content_len >= sizeof(body)) return fail(req, "bad", "Petición no válida");
  size_t used = 0;
  while (used < req->content_len) {
    int got = httpd_req_recv(req, body + used, req->content_len - used);
    if (got <= 0) return ESP_FAIL;
    used += (size_t)got;
  }
  JsonDocument doc;
  if (deserializeJson(doc, (const char*)body, used)) return fail(req, "bad", "Petición no válida");
  const char* sent = doc["nonce"] | "";
  const char* shaHex = doc["sha256"] | "";
  uint8_t auth[32], sha[32], want[32];
  bool fresh = nonce[0] && !strcmp(sent, nonce) && millis() - nonceAt < kNonceMs;
  nonce[0] = 0;                               // cada uno vale para un solo intento
  if (!fresh) return fail(req, "expired", "La petición ha caducado. Vuelve a intentarlo.");
  if (!fromHex(shaHex, sha, 32) || !fromHex(doc["auth"] | "", auth, 32)) return fail(req, "bad", "Petición no válida");
  char msg[32 + 64 + 1];
  snprintf(msg, sizeof(msg), "%s%s", sent, shaHex);
  mbedtls_md_hmac(mbedtls_md_info_from_type(MBEDTLS_MD_SHA256), key, sizeof(key),
                  reinterpret_cast<const uint8_t*>(msg), strlen(msg), want);
  uint8_t diff = 0;
  for (int i = 0; i < 32; ++i) diff |= (uint8_t)(want[i] ^ auth[i]);
  if (diff) {
    delay(1000);                              // como mucho un intento por segundo
    return fail(req, "password", "Contraseña incorrecta");
  }
  const esp_partition_t* part = esp_ota_get_next_update_partition(nullptr);
  size_t size = doc["size"] | 0u;
  if (!part || size < 100000 || size > part->size) return fail(req, "size", "El archivo no cabe o no es el programa de la placa");
  memcpy(grantedSha, sha, 32);
  grantedSize = size;
  grantedAt = millis();
  httpd_resp_set_type(req, "application/json");
  return httpd_resp_sendstr(req, "{\"ok\":true}");
}

// Busca la marca en el archivo según llega (puede caer entre dos trozos).
struct MarkerScan {
  uint8_t tail[kMarkerLen - 1];
  size_t used = 0;
  bool found = false;
  static bool in(const uint8_t* d, size_t n) {
    for (size_t i = 0; i + kMarkerLen <= n; ++i)
      if (d[i] == kMarker[0] && !memcmp(d + i, kMarker, kMarkerLen)) return true;
    return false;
  }
  void add(const uint8_t* d, size_t n) {
    if (found) return;
    uint8_t join[2 * (kMarkerLen - 1)];
    size_t head = n < kMarkerLen - 1 ? n : kMarkerLen - 1;
    memcpy(join, tail, used);
    memcpy(join + used, d, head);
    found = in(join, used + head) || in(d, n);
    size_t total = used + head;               // lo último visto, para el trozo siguiente
    if (n >= sizeof(tail)) {
      memcpy(tail, d + n - sizeof(tail), sizeof(tail));
      used = sizeof(tail);
    } else {
      size_t keep = total < sizeof(tail) ? total : sizeof(tail);
      memcpy(tail, join + total - keep, keep);
      used = keep;
    }
  }
};

// Recibe el archivo y lo escribe en el otro hueco. nullptr = bien; si no, el motivo.
static const char* receive(httpd_req_t* req, const esp_partition_t* part) {
  static uint8_t buf[4096];
  esp_ota_handle_t handle = 0;
  if (esp_ota_begin(part, OTA_WITH_SEQUENTIAL_WRITES, &handle) != ESP_OK) return "No se pudo preparar la memoria";
  mbedtls_sha256_context sha;
  mbedtls_sha256_init(&sha);
  mbedtls_sha256_starts_ret(&sha, 0);
  MarkerScan scan;
  const char* error = nullptr;
  size_t left = req->content_len;
  int timeouts = 0;
  while (left && !error) {
    int got = httpd_req_recv(req, reinterpret_cast<char*>(buf), left < sizeof(buf) ? left : sizeof(buf));
    if (got == HTTPD_SOCK_ERR_TIMEOUT && ++timeouts < 4) continue;   // 5 s cada uno
    if (got <= 0) {
      error = "Se cortó la conexión";
      break;
    }
    timeouts = 0;
    mbedtls_sha256_update_ret(&sha, buf, (size_t)got);
    scan.add(buf, (size_t)got);
    if (esp_ota_write(handle, buf, (size_t)got) != ESP_OK) error = "Fallo al escribir, o el archivo no es un programa";
    left -= (size_t)got;
  }
  uint8_t sum[32];
  mbedtls_sha256_finish_ret(&sha, sum);
  mbedtls_sha256_free(&sha);
  if (!error && memcmp(sum, grantedSha, 32) != 0) error = "El archivo ha llegado mal";
  if (!error && !scan.found) error = "Ese archivo no es el programa de la placa, o es uno sin actualización por Wi-Fi";
  if (error) {
    esp_ota_abort(handle);
    return error;
  }
  if (esp_ota_end(handle) != ESP_OK) return "El archivo no es un programa válido para esta placa";
  prefs->putUChar("otanet", network);         // el programa nuevo tiene que volver a esta red
  if (esp_ota_set_boot_partition(part) != ESP_OK) return "No se pudo activar el programa nuevo";
  return nullptr;
}

static esp_err_t webUpdate(httpd_req_t* req) {
  bool granted = grantedSize && millis() - grantedAt < kGrantMs && req->content_len == grantedSize;
  grantedSize = 0;
  if (!granted) {
    fail(req, "bad", "Falta el permiso para este archivo");
    return ESP_FAIL;                          // cierra sin leer el resto
  }
  Serial.printf("Actualizando por Wi-Fi: %u bytes, luces apagadas\n", (unsigned)req->content_len);
  isDark = false;
  isActive = true;
  for (int i = 0; i < 50 && !isDark; ++i) delay(10);   // que loop() apague las tiras antes de escribir
  const char* error = receive(req, esp_ota_get_next_update_partition(nullptr));
  if (error) {
    isActive = false;                         // sigue el programa de siempre
    fail(req, "failed", error);
    return ESP_FAIL;
  }
  Serial.println("Programa nuevo recibido: reiniciando");
  httpd_resp_set_type(req, "application/json");
  httpd_resp_sendstr(req, "{\"ok\":true}");
  delay(500);                                 // que salga la respuesta
  isDone = true;
  return ESP_OK;
}

void addRoutes(httpd_handle_t server) {
  const httpd_uri_t routes[ROUTES] = {{"/update/nonce", HTTP_GET, webNonce, nullptr},
                                      {"/update/start", HTTP_POST, webStart, nullptr},
                                      {"/update", HTTP_POST, webUpdate, nullptr}};
  for (const httpd_uri_t& route : routes) httpd_register_uri_handler(server, &route);
}

}  // namespace ota

// El núcleo de Arduino da por bueno cualquier programa nada más arrancar; aquí lo confirma ota::poll().
extern "C" bool verifyRollbackLater() { return true; }
