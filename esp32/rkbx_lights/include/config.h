// Configuración del montaje y de la red. Cambia aquí pines, número de LEDs, potencia y Wi-Fi.
#pragma once

// ---- Tiras ----
// Hasta 8 tiras, cada una en su pin. El montaje (cuántas tiras, en qué pin, cuántos píxeles y
// partes tiene cada una) se elige en la app (ventana «Mis tiras…»), sin reprogramar: el ESP32 lo
// guarda en su memoria. Cambiar píxeles o partes se aplica al momento; cambiar pines o número de
// tiras reinicia el ESP32 un segundo. Estos son solo los valores de fábrica.
// En WS2811 de 12 V cada chip controla un grupo de 3 LEDs = 1 PÍXEL (se corta cada 3 LEDs).
//   60 LEDs/m → 20 píxeles/m → 70 cm ≈ 14 · 30 LEDs/m → 10 píxeles/m → 70 cm = 7.
#define DEFAULT_STRIPS 3
#define DEFAULT_SEGMENTS 3
#define DEFAULT_PIXELS 14

// Pin de fábrica de cada tira (1..8). Los 4 primeros son las salidas T1-T4 de la PCB (docs/luces/pcb_luces*.md).
// Los que se pueden elegir en la app son seguros para salida en un ESP32-WROOM-32D:
// sin 0, 2, 5, 12 y 15 (arranque), 1 y 3 (USB), 6-11 (flash), 34-39 (entrada).
#define DEFAULT_PINS {32, 33, 27, 14, 25, 26, 13, 4}
// (la lista de pines elegibles está en main.cpp, función addStrip: un caso por pin)

// Tipo de LED (FastLED). WS2811 a 800 kHz (si parpadea o no responde, prueba WS2811_400).
// El orden de color de las WS2811 varía según el fabricante: en el barrido de arranque la tira 1
// debe verse ROJA, la 2 VERDE y la 3 AZUL. Si no, cambia COLOR_ORDER (RGB, RBG, GRB, GBR, BRG, BGR).
// Tiras del usuario (visto en real con RGB: el azul salía verde y el rojo azul) → orden BRG.
#define LED_TYPE WS2811
#define COLOR_ORDER BRG
#define WIRE_ORDER "BRG"                   // el mismo orden, para el envío propio (abajo)

// Envío de la señal a las tiras.
//   0 = FastLED (RMT), por defecto: es el que ha funcionado en real.
//   1 = envío propio (experimental, sin probar con éxito): genera la señal en el pin contando
//       ciclos, sin interrupciones mientras envía cada tira. Se hizo porque solo cambiaban las 5-6
//       primeras luces, pero la causa era un corto en la tira (visto en real), no FastLED.
//       Entorno «propio»: pio run -e propio -t upload
#ifndef LED_OUTPUT_BITBANG
#define LED_OUTPUT_BITBANG 0
#endif

// Brillo global (0-255) y límite de potencia (decisión del usuario, 21 diciembre 2026: placa con jack
// redondo y fuente de 80 W, hasta 10 m de tira). Antes de enviar cada imagen se calcula lo que gastaría y,
// si pasa de POWER_MAX_WATTS, se baja el brillo de esa imagen lo justo (rl::powerScale). Un píxel WS2811
// de 12 V (3 LEDs) en blanco al 100 % gasta ~60 mA = 0,72 W (14,4 W/m con 60 LED/m). Se cambia sin
// reprogramar con la orden «vatios N» del monitor serie (0 = sin límite).
#define BRIGHTNESS 255
// 76 W y no 80 (decisión del usuario, 25 diciembre 2026): el ESP32 gasta ~1 W y la fuente no debe ir al límite.
// Dentro va lo que gasta cada chip aunque esté apagado (PIXEL_IDLE_WATTS): 2,6 mA por su resistencia de 2,7 kΩ
// a 12 V, calculado (medido por otros: 1,27 W con 50 chips, que incluye el controlador).
#define POWER_MAX_WATTS 76
// Lo que aguanta cada salida (decisión del usuario, 24 diciembre 2026): 3 A del conector JST-SM = 36 W, por
// debajo de los 4 A de su fusible. La tira que se pasa baja su brillo ella sola, sin tocar las demás. No
// depende de la fuente: «vatios N» no lo cambia.
#define POWER_MAX_STRIP_WATTS 36
#define PIXEL_WATTS 0.72f
#define PIXEL_IDLE_WATTS 0.031f

// Fotogramas por segundo del dibujo.
#define FRAMES_PER_SECOND 200

// ---- Red ----
// 1) Al arrancar intenta unirse a la Wi-Fi de casa (WIFI_STA_SSID / WIFI_STA_PASSWORD, en
//    include/secrets.h, que NO se sube a GitHub; copia secrets.example.h como secrets.h).
// 2) Si no hay Wi-Fi configurada o no conecta en WIFI_STA_TIMEOUT_MS, busca la Wi-Fi de otra placa
//    (RKBX-LUCES, la «maestra») y se une a ella: así todas quedan en la misma red.
// 3) Si no hay ninguna, crea esa Wi-Fi y pasa a ser la maestra (el PC se conecta a ella).
// En los dos casos se anuncia por mDNS como «rkbx-luces-<id>.local» y responde a «Buscar placas».
#if __has_include("secrets.h")
#include "secrets.h"
#endif
#ifndef WIFI_STA_SSID
#define WIFI_STA_SSID ""                   // vacío = no intentar Wi-Fi de casa
#define WIFI_STA_PASSWORD ""
#endif
#define WIFI_STA_TIMEOUT_MS 15000
// IP fija en la Wi-Fi de casa (opcional; recomendable para que la app la encuentre siempre).
// Déjalo comentado para usar DHCP. Formato: 192, 168, 1, 200
// #define WIFI_STA_STATIC_IP 192, 168, 1, 200
// #define WIFI_STA_GATEWAY 192, 168, 1, 1
// #define WIFI_STA_SUBNET 255, 255, 255, 0

// Nombre en la red. Todas las placas llevan el MISMO firmware (pedido del usuario: con varias
// placas, un nombre fijo solo valdría para una): cada una añade su identificador, sacado del chip
// (últimos 3 bytes de la MAC) → «rkbx-luces-a1b2c3.local». La app las encuentra sola preguntando
// en la red («Buscar placas» en «Mis tiras…»); cada placa responde con su identificador e IP.
#define HOSTNAME_PREFIX "rkbx-luces"
#define WIFI_AP_SSID "RKBX-LUCES"           // Wi-Fi propia si no hay Wi-Fi de casa

// Wi-Fi propia (si no hay Wi-Fi de casa): el PC se conecta a ella.
#define WIFI_AP_PASSWORD "rekordbox"       // mínimo 8 caracteres
#define WIFI_AP_CHANNEL 6
#define WIFI_AP_IP 192, 168, 4, 1
#define UDP_PORT 4210                      // lights.esp32_port

// Monitor serie: 0 = no mostrar comandos · 1 = mostrar cada comando recibido (sin «sync») · 2 = todos.
// Se puede cambiar en marcha escribiendo «v» + Intro en el monitor.
#define LOG_COMMANDS 1

// LED de la placa (parpadea al recibir comandos).
#define STATUS_LED_PIN 2

// Micrófono MAX9814 (decisión del usuario, 20 diciembre 2026): OUT en GPIO34 = ADC1 canal 6 (el ADC1
// funciona con el Wi-Fi encendido). Se lee por I2S con DMA. Modo «auto» (por defecto): si hay micrófono
// y la app lleva MIC_AUTO_AFTER_MS sin mandar efectos, las luces siguen lo que oye la placa.
// Orden «mic on|off|auto» del monitor serie, o {"fx":"mic","mode":"on|off|auto"} desde la app.
#define MIC_ADC_CHANNEL 6
#define MIC_SAMPLE_RATE 10000
#define MIC_AUTO_AFTER_MS 15000
