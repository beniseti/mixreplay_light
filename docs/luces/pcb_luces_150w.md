# PCB de las luces para 150 W (la que se monta a mano con el ESP32 DevKit)

> **Sustituida** (21 de diciembre de 2026) por la de [80 W con jack redondo](pcb_luces_80w.md): el controlador tiene que ser plug and
> play. Esta queda por si algún día hace falta más potencia con borna de tornillos.

La misma electrónica que [pcb_luces.md](pcb_luces.md) (ESP32 DevKit de 38 pines en zócalos, 74AHCT125, una borna por tira,
mismos pines), pero aguanta **12,5 A a 12 V = 150 W** en lugar de 5 A. Mide **100 × 84 mm**, 2 caras, y todo es de inserción.

- **Archivo para el fabricante:** [`pcb/luces_150w/mixlight_150w_gerbers.zip`](pcb/luces_150w/mixlight_150w_gerbers.zip)
- Se genera con `python docs/luces/src/pcb_luces_150w.py` (necesita `numpy` y `scipy`).

![Cara de arriba](pcb/luces_150w/luces_150w_top.png)

## Límites

| | Máximo |
|---|---|
| Toda la placa | **12,5 A = 150 W** |
| Cada tira | **3 A = 36 W** (unos 2,5 m de tira de 60 LED/m), por el conector JST-SM |
| Fuente | 12 V. Con 4 tiras de 2 m (117 W), una de **150 W** |

## Qué cambia respecto a la de 5 A

| | Placa de 5 A | Placa de 150 W |
|---|---|---|
| Entrada | Conector DC redondo | **Borna de 2 tornillos de 30 A**: un conector redondo se quemaría |
| Fusible general | Rearmable de 5 A | **Ninguno**: un corto en la placa lo corta la protección de la fuente |
| Cada tira | Sin fusible propio | **Rearmable de 4 A**: un corto en una tira no apaga las demás |
| Polaridad al revés | Sin protección | La electrónica queda protegida por un diodo. **Las tiras no**: mira bien + y − |
| Pista de 12 V | 2,5 mm | 9 mm |

**Sin fusible general** (decisión del 20 de diciembre de 2026): los rearmables de cada tira protegen su conector y su cable, y un corto
en la propia placa lo corta la fuente. Por eso la fuente **tiene que ser de marca y con protección contra cortocircuitos** (por
ejemplo Mean Well LRS-150-12). Con una fuente sin esa protección, la placa no queda protegida.

## Lista de componentes

| Ref. | Componente | Cantidad | Notas |
|---|---|---|---|
| J1 | Borna de tornillo 2 pines, paso **7,62 mm, 20 A o más** | 1 | P. ej. JILN JL636-76202G01 (30 A, LCSC C2913257) |
| F2-F5 | Fusible rearmable **MF-RG400-0** (Bourns, 4 A, 16 V; LCSC C3761117) | 4 | Patas a 5,1 mm. El MF-R400 (sin G) es más grande |
| D1 | Diodo Schottky **1N5819** | 1 | La raya hacia la **izquierda** (agujero cuadrado) |
| J2-J5 | Borna de tornillo 3 pines, paso 5,08 mm | 4 | Una por tira |
| U1 | K7805M-1000R3 o R-78E5.0-1.0 | 1 | Pata 1 (IN) en el agujero cuadrado |
| C1 | Electrolítico 100 µF, **25 V** o más | 1 | Pata larga en el «+» |
| C2, C3 | Electrolítico 100 µF, 10 V o más | 2 | Pata larga en el «+» |
| C4 | Cerámico 100 nF | 1 | |
| R1-R4 | Resistencia 330 Ω, ¼ W | 4 | |
| U2 | 74AHCT125 DIP-14 y su zócalo | 1 | Muesca a la **izquierda** |
| — | Tira de pines hembra 1 × 19, paso 2,54 mm | 2 | Para enchufar el ESP32 (filas a 25,4 mm) |

## Encargarla

Igual que la otra: subes el zip a JLCPCB **tal cual**, compruebas que salen **100 × 84 mm** y **2 layers**, y dejas el resto por
defecto (1,6 mm, cobre de **1 oz**). No hace falta pagar cobre más grueso.

## Cables

- De la fuente a J1: **2,5 mm²** (AWG 14), lo más corto posible, con punteras. Aprieta bien los tornillos: una borna floja se calienta.
- De cada borna a su tira: 0,5 mm² (AWG 20) como poco.
- En tiras de 2 m o más, si el final se ve más apagado o rojizo, lleva también +12 V y GND de la misma borna al otro extremo.

## Comprobaciones antes de conectar nada (polímetro, sin ESP32 ni 74AHCT125)

| Medir | Modo | Debe dar |
|---|---|---|
| J1 «+12V» ↔ «GND» | Continuidad | **No pita** |
| J1 «+12V» ↔ «+12» de cada tira | Continuidad | Pita (a través de su rearmable) |
| Salida de U1 ↔ pin «5V» del ESP32 | Continuidad | Pita |
| «DAT» de TIRA 1 ↔ pata 8 del zócalo (2 ↔ 6, 3 ↔ 11, 4 ↔ 3) | Resistencia | ≈ 330 Ω |

Luego, con 12 V y **todavía sin tiras, ESP32 ni chip**: ~12 V en cada «+12» y **5,0 V** en el pin «5V». Si cuadra, desconecta, pon el
chip y el ESP32, y conecta las tiras de una en una. La primera vez que vayas a plena potencia, toca a los 10 minutos las bornas y los
rearmables: templado es normal; si no aguantas el dedo, apaga y revisa los tornillos.

## Notas de diseño

- El script calcula cómo se reparte la corriente por el cobre con 12,5 A seguidos: el punto más cargado sube unos 18 °C en los 12 V
  y 10 °C en el GND (estimación IPC-2221), y se pierden 0,6 W en total. No cuenta el calor de bornas y rearmables.
- Huellas de los rearmables y el diodo: las de la librería oficial de KiCad. La borna de 7,62 mm lleva agujeros de
  1,8 mm: **compara las patas de la tuya** antes de encargar la placa.
- Sin comprobar todavía con una placa fabricada. Pide 5 y prueba una con una sola tira primero.
