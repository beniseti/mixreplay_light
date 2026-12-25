# Firmware de luces (ESP32)

Programa para un **ESP32 (ESP32-WROOM-32D, «ESP32D»)** que recibe los comandos de la app por
**UDP** (protocolo en [`docs/luces/protocolo_luces.md`](../docs/luces/protocolo_luces.md)) y los ejecuta en
las tiras del montaje (de fábrica, 3 tiras de una sola parte cada una), con los mismos efectos que el simulador del navegador.

| Pieza | Elección | Por qué |
|---|---|---|
| LEDs | **FastLED** 3.7 | En el ESP32 usa el periférico RMT: las 3 tiras se envían por hardware, sin bloquear la CPU |
| Recepción | **AsyncUDP** (incluida en el núcleo Arduino del ESP32) | Por eventos en la tarea de red, sin sondear |
| JSON | **ArduinoJson** 7 | El analizador más rápido y ligero para microcontroladores |
| Latencia | Wi-Fi sin ahorro de energía, cola entre recepción y dibujo, 200 fps | El ahorro de energía del Wi-Fi añade decenas de ms |

La lógica de los efectos (`src/lights_core.cpp`) no depende de Arduino y se prueba en el PC:
`tests/lights/test_esp32_core.py` la compila con `g++` y ejecuta `test_host/test_core.cpp`.

## Montaje (WS2811 de 12 V, fuente de 12 V / 150 W)

![Esquema de montaje](../docs/luces/montaje_luces.png)

(El dibujo es del primer montaje, con los GPIO 25 y 26: ahora la tira 1 va en el **32** y la 2 en el **33**, como en la PCB.)

**Placa de puntos** (5 × 7 cm, ESP32 de 38 pines, conversor IIC, 330 Ω; tiras en GPIO 32/33/27/14 y +12 V/GND en dos empalmes) con lista de material y
comprobaciones con el polímetro: [`docs/luces/placa_luces.md`](../docs/luces/placa_luces.md).

```
Fuente 12 V ──┬──────────── +12 V tira 1, tira 2, tira 3 (cada tira con su cable desde la fuente)
              ├─ conversor DC-DC 12 V → 5 V ── pin 5V (VIN) del ESP32
              └─ GND ────── GND de las 3 tiras y GND del ESP32  (MASA COMÚN, imprescindible)

ESP32 GPIO 32 ── 330 Ω ── DIN tira 1
ESP32 GPIO 33 ── 330 Ω ── DIN tira 2
ESP32 GPIO 27 ── 330 Ω ── DIN tira 3
```

- **No conectes los 12 V al ESP32.** Aliméntalo con un conversor DC-DC (buck) de 12 V a 5 V al pin
  5V/VIN, o por USB mientras pruebas (con la masa unida a la de la fuente igualmente).
- Los datos entran por el extremo **DIN** de la tira (flecha impresa en la tira).
- Conversor de nivel del usuario: módulo **IIC/I2C bidireccional** (4 canales): LV = 3,3 V (pin 3V3
  del ESP32), HV = 5 V (regulador), GND común; GPIO 32/33/27 → LV1-3, HV1-3 → 330 Ω → DIN.
  Es un conversor lento (MOSFET + resistencias de 10 kΩ): suele valer para WS2811 con cables
  cortos; si alguna tira parpadea, prueba el GPIO directo a DIN o un 74AHCT125.
- Condensador de 100–1000 µF (16 V o más) entre +12 V y GND en la entrada de cada tira (opcional; ver `docs/luces/placa_luces.md`).
- **Montaje sin reprogramar:** cuántas tiras (1-8), en qué pin va cada una (se elige una vez:
  4, 13, 14, 16-19, 21-23, 25-27, 32 o 33), cuántos píxeles (1-1000; en WS2811 de 12 V, 1 píxel =
  1 chip = 3 LEDs; 70 cm a 60 LEDs/m ≈ 14) y cuántas partes (1-8) tiene cada una se cambia en la
  app (**Mis tiras…**). El ESP32 lo guarda en su memoria. Píxeles y partes se aplican al momento;
  pines o número de tiras, con un reinicio automático de un segundo. Los valores de fábrica
  (`DEFAULT_STRIPS`, `DEFAULT_PIXELS`, `DEFAULT_SEGMENTS`, `DEFAULT_PINS`) están en
  `include/config.h`, junto con `COLOR_ORDER` (comprueba con los puntos de arranque: tira 1 rojo,
  2 verde, 3 azul…) y el brillo. Con muchas luces por tira bajan los fps (1000 píxeles ≈ 30 fps).

## Compilar y subir (PlatformIO)

PlatformIO descarga solo la plataforma ESP32 y las librerías con las versiones fijadas en
`platformio.ini`.

```powershell
pip install platformio          # una vez (o la extensión «PlatformIO IDE» de VS Code)
cd esp32\rkbx_lights
pio run -t upload               # compila y sube (con la placa conectada por USB)
# Varias placas: el mismo comando en todas. Cada una se llama rkbx-luces-<id>.local (el id sale
# en el monitor serie) y la app las encuentra con «Mis tiras… → 🔍 Buscar placas».
pio device monitor              # monitor serie a 115200
```

Si no detecta el puerto, instala el driver USB de la placa (CP210x o CH340, según el chip que
lleve) y, si hace falta, mantén pulsado **BOOT** al empezar la subida.

### Actualizar por Wi-Fi

La primera vez hace falta el USB, para subir un programa que ya lo admita y ponerle la contraseña:

1. Sube el programa por USB (arriba).
2. Abre el monitor serie (`pio device monitor`), escribe `clave` y tu contraseña (`clave MiContraseña`) y pulsa
   Intro. No se ve lo que escribes; la placa responde «Contraseña guardada». De 8 a 64 letras o números, sin
   espacios ni acentos. Se queda en la placa aunque cambies el programa. `clave` a secas dice si está activada y
   `clave quitar` la desactiva. Si la olvidas, pon otra igual, por USB. Ciérralo con Ctrl+C.

Desde entonces, sin cable:

```powershell
python -m rkbx_practice lights update                  # compila, busca las placas y las actualiza una a una
python -m rkbx_practice lights update --board c03400   # solo esa (identificador o IP)
python -m rkbx_practice lights update --file firmware.bin
```

O desde el navegador: `http://<IP de la placa>/` → **Ajustes** → **Actualizar el programa**, con el archivo
`esp32/rkbx_lights/.pio/build/esp32dev/firmware.bin`.

- Las luces se apagan mientras dura. El programa nuevo va al otro hueco de la memoria: si se corta a mitad, la
  placa sigue con el de antes.
- Al reiniciarse queda **a prueba**: si no arranca, o en 2 minutos no lleva 20 s seguidos conectada a la misma
  Wi-Fi de antes, la placa vuelve sola al programa anterior.
- La contraseña no viaja por la red (se manda una firma que vale una vez). El programa sí va sin cifrar, y lleva
  dentro la clave de la Wi-Fi de casa de `secrets.h`: no pases tu `firmware.bin` a nadie.
- Con varias placas sin Wi-Fi de casa, la que crea `RKBX-LUCES` se actualiza la última.

Con **Arduino IDE**: placa «ESP32 Dev Module», instala *FastLED* y *ArduinoJson* desde el
gestor de librerías, crea un sketch `rkbx_lights` y copia dentro `src/main.cpp` (renombrado a
`rkbx_lights.ino`), `src/lights_core.cpp`, `include/lights_core.h`, `include/mic_core.h`, `include/ota.h`, `include/web_page.h`, `src/mic_core.cpp`, `src/ota.cpp`, `include/config.h` y, si la usas,
`include/secrets.h`.

## Uso

1. Al arrancar se llenan todas de naranja y cada tira se queda con tantos puntos como el número de su salida (1 rojo, 2 verdes,
   3 azules, 4 blancos), hasta que la placa está lista: sirve para saber cuál es cada una y comprobar el orden
   de color, y queda en reposo con destellos suaves.
2. Red (en este orden):
   - **Wi-Fi de casa**: copia `include/secrets.example.h` como `include/secrets.h` y pon tu
     red y clave (ese archivo no se sube a GitHub). Al arrancar intenta conectarse durante 15 s;
     el monitor serie muestra `Conectado a … · IP …`. El PC debe estar en la misma red.
   - **Wi-Fi propia**: si no hay `secrets.h` o no conecta, crea **RKBX-LUCES** (clave
     `rekordbox`) en `192.168.4.1`. Conecta el PC a ella.
   - En los dos casos se anuncia como **`rkbx-luces.local`** (mDNS). La app envía por defecto a
     `["rkbx-luces.local", "192.168.4.1"]` (`lights.esp32_ip`), así que lo encuentra sola. Si
     Windows no resuelve `rkbx-luces.local`, fija la IP en `config.h` (`WIFI_STA_STATIC_IP`) o
     pon la IP del monitor serie en `lights.esp32_ip`.
3. Prueba desde el PC:
   ```powershell
   python -m rkbx_practice lights send flash color=rojo dur_ms=500
   python -m rkbx_practice lights send chase color=naranja bpm=128 zones=odd
   ```
4. En la ventana de la app marca **Luces** y calibra con **Latencia…**.

**Página web de la placa:** abre `http://<IP de la placa>/` en el navegador del PC o del móvil, en la
misma Wi-Fi (en la Wi-Fi propia, `http://192.168.4.1/`; la IP sale en el monitor serie y en «Buscar
placas»). En **Botones** hay una botonera con un botón por efecto y cinco colores (rojo, azul, verde,
blanco y morado): al cambiar de color, el efecto de fondo en marcha cambia al momento. En **Ajustes**
están el BPM, las zonas, la intensidad, el micrófono, los parámetros de cada botón (se recuerdan en ese
navegador) y un cuadro para escribir el JSON. Manda solo a esa placa. Si la app está enviando efectos, el siguiente
que mande sustituye al tuyo; con el micrófono en `on` los efectos se ignoran, y en `auto` el micrófono
vuelve a mandar a los 15 s.

Sin Wi-Fi también se puede probar por USB: en `pio device monitor` escribe un JSON por línea, por
ejemplo `{"fx":"wave","color":"azul","color2":"morado","bpm":128}`.

El monitor serie muestra cada comando recibido con su hora (`[12.345] {"fx":"wave",…}`; los
inválidos con `INVÁLIDO:`). Escribe `v` + Intro para cambiar entre nada / comandos / todo (con los
`sync` de cada compás); el valor inicial es `LOG_COMMANDS` en `config.h`. Además, cada 10 s: paquetes recibidos, inválidos, perdidos (no cabían en la cola), recuperados (efectos que no llegaron por la Wi-Fi y puso el `sync` del compás siguiente), fps y el último BPM
de `sync`. El LED de la placa parpadea con cada comando.
