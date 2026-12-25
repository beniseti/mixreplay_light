# Controlador Mixlight: PCB para fabricar y montar (JLCPCB)

Versión de producto de la placa de luces: el **ESP32 va soldado** (módulo ESP32-WROOM-32E, sin DevKit) y se programa
**enchufándola por USB-C al PC**, igual que un DevKit (lleva el conversor CH340C y el reinicio automático).
Todo lo pequeño es SMD para que lo monte la fábrica. La versión para hacer en casa sigue en [pcb_luces.md](pcb_luces.md).

- Fabricación: [`pcb/historico/mixlight_controlador_gerbers.zip`](pcb/historico/mixlight_controlador_gerbers.zip) (90 × 70 mm, 2 caras)
- Montaje: [`pcb/historico/mixlight_controlador_bom.csv`](pcb/historico/mixlight_controlador_bom.csv) (piezas) y
  [`pcb/historico/mixlight_controlador_cpl.csv`](pcb/historico/mixlight_controlador_cpl.csv) (posiciones)
- Vistas: [`cara de arriba`](pcb/historico/mixlight_controlador_top.svg) · [`cara de abajo`](pcb/historico/mixlight_controlador_bottom.svg)
- Se genera con `python docs/luces/src/pcb_mixlight.py`: coloca las piezas (huellas de la librería oficial de KiCad), traza las
  pistas con un enrutador propio y comprueba separaciones (0,2 mm), que cada red quede unida y que el plano de GND no se parta.

## Qué lleva

| Bloque | Piezas |
|---|---|
| 12 V | Conector DC redondo 5,5 × 2,1 mm (centro positivo, 5 A) para el adaptador de 12 V, fusible PTC 5 A, electrolítico SMD 100 µF 25 V (6,3 × 7,7 mm), una borna +12 · DAT · GND por tira (4) |
| 5 V | K7805M-1000R3 (de los 12 V; mismo patillaje que el R-78E5.0-1.0) y diodo SS14; el USB también da 5 V por otro SS14 (así se puede programar sin los 12 V y ninguna fuente alimenta a la otra) |
| 3,3 V | AMS1117-3.3 con 10 µF a la entrada y a la salida |
| ESP32 | ESP32-WROOM-32E-N4 con la **antena en el borde de abajo** (sin cobre debajo en ninguna cara), 10 µF + 100 nF, EN con 10 k y 1 µF |
| USB | USB-C 16 pines (HRO TYPE-C-31-M-12), 5,1 k en CC1/CC2, CH340C (sin cristal), 2 × MMBT3904 + 2 × 10 k para el reinicio automático (DTR/RTS → EN/IO0) |
| Datos | 74AHCT125 (SOIC-14) a 5 V con 100 nF y 330 Ω en serie por tira |

Pines como en la app: tira 1 = GPIO 32, tira 2 = 33, tira 3 = 27, tira 4 = 14. El firmware no cambia.

## Cómo encargarla en JLCPCB

1. jlcpcb.com → *Order now* → sube el zip de Gerbers (lo normal: 1,6 mm, cualquier color de máscara salvo blanco, por el QR).
2. Activa **PCB Assembly**, cara **Top**.
3. Sube el BOM y el CPL. En el paso del BOM, busca cada pieza por el nombre de la columna *Comment*
   (CH340C, AMS1117-3.3, ESP32-WROOM-32E-N4, TYPE-C-31-M-12, SS14, MMBT3904, 74AHCT125D, resistencias y condensadores 0805).
   El nº de LCSC va vacío a propósito: elige el que tenga stock.
4. En la vista previa del montaje **mira el giro de cada pieza** (sobre todo el ESP32, el USB-C, los SOIC y los diodos:
   la raya del diodo va hacia el lado del 5 V). Si alguna sale girada, gírala ahí.
5. Las piezas de inserción (bornas J1-J5, conector DC, fusible F1 y regulador U1) se pueden pedir montadas (cuesta más) o soldarlas tú: para eso sube `mixlight_controlador_smd_bom.csv` y `_smd_cpl.csv`, que no las llevan.

## Primera vez

Enchúfala al PC por USB-C (no hace falta conectar los 12 V para programarla) y sube el firmware desde PlatformIO como con el DevKit
(`esp32/rkbx_lights`, entorno de siempre). Windows necesita el driver del CH340 (suele instalarse solo).

**Sin probar aún:** no se ha fabricado ninguna. Antes de pedir muchas, encarga 5 y prueba una.

## Versión con ESP32 DevKit

La misma placa, pero con **dos tiras hembra para un ESP32 DevKit de 38 pines** que pones tú (USB a la
izquierda, antena fuera de la placa por la derecha). Sin USB-C, CH340C, AMS1117 ni reinicio automático:
el DevKit ya lo lleva, y se programa por su propio USB. El K7805 alimenta el pin 5V del DevKit.

- Fabricación: [`pcb/historico/mixlight_devkit_gerbers.zip`](pcb/historico/mixlight_devkit_gerbers.zip)
- Montaje: [`pcb/historico/mixlight_devkit_bom.csv`](pcb/historico/mixlight_devkit_bom.csv) y [`pcb/historico/mixlight_devkit_cpl.csv`](pcb/historico/mixlight_devkit_cpl.csv)
- Vistas: [`cara de arriba`](pcb/historico/mixlight_devkit_top.svg) · [`cara de abajo`](pcb/historico/mixlight_devkit_bottom.svg)
- Se genera con `python docs/luces/src/pcb_mixlight_devkit.py`.

Ojo: hay DevKit de 38 pines con las filas a 25,4 mm (el más común) y otros más anchos; mide el tuyo.
No conectes el USB del DevKit al PC y los 12 V a la vez si tu DevKit no lleva diodo entre USB y VIN.
