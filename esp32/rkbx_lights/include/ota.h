// Actualizar el programa de la placa por Wi-Fi, con contraseña (pedido del usuario, 24 diciembre 2026).
//   1. GET  /update/nonce → {"nonce":"…"} (vale una vez, 60 s)
//   2. POST /update/start {"nonce","sha256","size","auth"}, con
//        auth = HMAC-SHA256(clave, nonce + sha256) y clave = SHA256("rkbx-luces:" + contraseña)
//   3. POST /update con el firmware.bin (solo se acepta el archivo de ese sha256)
// La contraseña nunca viaja por la red. Se pone por USB en el monitor serie («clave …»); sin ella, no
// se puede actualizar por Wi-Fi. El programa nuevo va al otro hueco de la memoria y queda a prueba: si no
// arranca o no vuelve a la misma red, la placa vuelve sola al anterior.
#pragma once
#include <Arduino.h>
#include <Preferences.h>
#include <esp_http_server.h>

namespace ota {

void begin(Preferences& prefs);               // al principio de setup()
void addRoutes(httpd_handle_t server);
constexpr int ROUTES = 3;

bool testing();                               // programa recién actualizado, aún sin confirmar
// Desde loop(): «net» = red actual (0 casa, 1 maestra, 2 cliente); «reachable» = se puede entrar en la placa.
void setNetwork(uint8_t net);
void poll(uint32_t now, bool reachable);
void beforeRestart();                         // reinicio a propósito (pines nuevos…): no es un fallo

bool active();                                // recibiendo un programa: luces apagadas
void lightsAreOff();                          // loop() ya las ha apagado
bool restartNeeded();                         // recibido entero: reiniciar

const char* build();                          // identificador del programa (8 cifras; cambia al compilar)
const char* state();                          // «off» sin contraseña · «ready» · «testing»
bool serialCommand(const char* line);         // «clave …»

}  // namespace ota
