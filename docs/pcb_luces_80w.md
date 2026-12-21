# PCB de las luces de 80 W con jack redondo (la que se monta a mano con el ESP32 DevKit)

Decisión del 21 de diciembre de 2026: tiene que ser **plug and play**, enchufar la fuente y listo. Es la placa de
[150 W](pcb_luces_150w.md) con un **jack redondo de 5,5 × 2,5 mm** en lugar de la borna de tornillos. Misma electrónica y mismos
pines (ESP32 DevKit de 38 pines en zócalos, 74AHCT125, una borna por tira). Mide **100 × 84 mm**, 2 caras, y todo es de inserción.

- **Archivo para el fabricante:** [`pcb/luces_80w/mixlight_80w_gerbers.zip`](pcb/luces_80w/mixlight_80w_gerbers.zip)
- Se genera con `python docs/src/pcb_luces_80w.py` (necesita `numpy` y `scipy`).

![Cara de arriba](pcb/luces_80w/luces_80w_top.png)

## Por qué 80 W

Lo limita la **fuente**, no la placa: la fuente de marca más grande con clavija redonda a 12 V es la Mean Well **GST90A12-P1M**
(80 W, 6,67 A, clavija de 5,5 × 2,5 mm, protección contra cortos). Las de más potencia ya llevan un conector DIN de 4 pines. El
jack de la placa (Kycon KLDHCX-8-0202-B) aguanta 8 A, así que va sobrado.

## Hasta 10 m de tira: el límite de potencia del firmware

80 W son **5,5 m de tira de 60 LED/m en blanco al 100 %**. Con efectos normales se gasta mucho menos (colores, luces apagadas o a
medias), así que el firmware **calcula lo que gastaría cada imagen antes de enviarla** y, si pasaría de 80 W, baja el brillo de esa
imagen lo justo (`rl::powerScale`). Lo normal se ve igual; solo un strobe blanco con todo encendido sale más flojo:

| Metros (60 LED/m) | Efectos normales | Strobe blanco en todas las tiras |
|---|---|---|
| Hasta 5,5 m | Brillo completo | Brillo completo |
| 8 m | Brillo completo | ~70 % |
| 10 m | Brillo completo | ~55 % |

- El límite se cambia en el **monitor serie** (PlatformIO → *Monitor*, 115200 baudios): `vatios 80` pone 80 W (se guarda en la
  placa), `vatios 0` lo quita (no lo hagas con esta fuente: cortaría en un strobe y el ESP32 se reiniciaría). `info` muestra el
  límite actual y cada 10 s sale «pico N W» con lo más que se ha pedido, y «(limitado)» si se bajó alguna imagen.
- La cuenta usa **0,72 W por luz en blanco** (WS2811 de 12 V, 3 LEDs por chip; `PIXEL_WATTS` en `config.h`). **Sin medir todavía**:
  la primera vez, mide la corriente con el polímetro durante un strobe blanco (o mira que la fuente no se apague) y ajusta.

## Límites

| | Máximo |
|---|---|
| Fuente | **80 W** (6,67 A a 12 V), clavija **5,5 × 2,5 mm**, centro positivo |
| Tira por controlador | **10 m** (la tienda avisa a partir de 5,5 m de que los destellos blancos saldrán más flojos) |
| Cada tira | **3 A = 36 W** (unos 2,5 m de 60 LED/m), por el conector JST-SM |

Ojo con la clavija: una fuente de **5,5 × 2,1 mm** (la más común) entra en un jack de 2,5 mm pero hace mal contacto. Tiene que ser
de 2,5 mm (en Mean Well, las que acaban en **-P1M**; las -P1J son de 2,1 mm).

## Lista de componentes

| Ref. | Componente | Cantidad | Notas |
|---|---|---|---|
| J1 | Jack DC **Kycon KLDHCX-8-0202-B** (8 A, 24 V, clavija 5,5 × 2,5 mm) | 1 | La boca hacia el borde. Patillas planas en agujeros redondos: rellénalos bien de estaño |
| F2-F5 | Fusible rearmable de **4 A, 16 V**, patas a 5,1 mm: BHFUSE BH16-400 (LCSC C22399928) o Bourns MF-RG400-0 (C3761117, a menudo agotado) | 4 | Patas a 5,1 mm |
| D1 | Diodo Schottky **1N5819** | 1 | La raya hacia la **izquierda** (agujero cuadrado) |
| J2-J5 | Borna de tornillo 3 pines, paso 5,08 mm | 4 | Una por tira |
| U1 | K7805M-1000R3 o R-78E5.0-1.0 | 1 | Pata 1 (IN) en el agujero cuadrado |
| C1 | Electrolítico 100 µF, **25 V** o más | 1 | Pata larga en el «+» |
| C2, C3 | Electrolítico 100 µF, 10 V o más | 2 | Pata larga en el «+» |
| C4 | Cerámico 100 nF | 1 | |
| R1-R4 | Resistencia 330 Ω, ¼ W | 4 | |
| U2 | 74AHCT125 DIP-14 y su zócalo | 1 | Muesca a la **izquierda** |
| — | Tira de pines hembra 1 × 19, paso 2,54 mm | 2 | Para enchufar el ESP32 (filas a 25,4 mm) |
| MIC | Tira de pines hembra 1 × 5, paso 2,54 mm (LCSC C50950) | 1 | Para enchufar el módulo del micrófono |
| — | Módulo de micrófono **MAX9814** (5 pines: AR, OUT, GAIN, VDD, GND) | 1 | Opcional. No se vende montado en LCSC: módulo genérico o Adafruit 1713 |
| — | Fuente **Mean Well GST90A12-P1M** (12 V, 80 W) | 1 | Con su cable de red C13 (se vende aparte) |

**Sin fusible general**: los rearmables protegen cada tira y un corto en la placa lo corta la protección de la fuente. Por eso la
fuente **tiene que ser de marca y con protección contra cortos**.

## Micrófono (MAX9814)

Abajo a la izquierda, entre los dos agujeros de tornillo, hay 5 agujeros en columna marcados **MIC MAX9814** y el contorno del
módulo (26 × 14 mm). El módulo va **tumbado**: conector hembra 1 × 5, módulo enchufado con sus pines en el lado corto y el resto hacia
la derecha, encima del rectángulo (la cápsula del micrófono queda a la derecha, lejos del ESP32). Debajo solo hay serigrafía.
Orden, de arriba abajo: **AR, OUT, GAIN, VDD, GND**, el de la placa de Adafruit y la mayoría de módulos genéricos. **Compara la
serigrafía de tu módulo antes de enchufarlo**: si el orden es otro, no lo pongas.

- OUT → **GPIO34** (ADC1: funciona con el Wi-Fi encendido). VDD → 3,3 V del ESP32. GAIN y AR sin conectar: ganancia de 60 dB con
  control automático (relación 1:4000), lo adecuado para oír una sala.
- El micrófono tiene que quedar **destapado** (si va en caja, con un agujero delante).
- Sin módulo no pasa nada: la placa ve que no hay micrófono y no lo usa.

Qué hace: si la app no puede seguir el programa de DJ (sin posición o fader, el **acceso limitado**), le pide a la placa que siga
la música que oye: tempo y beats por los graves, cambio de efecto en los breakdowns y destello en los drops. En modo **auto** (el de
siempre), la placa también usa el micrófono si la app lleva 15 s sin mandarle nada. En el monitor serie: `mic on`, `mic off`,
`mic auto` y `info` (enseña si se detecta el micrófono, la tensión de su salida, el tempo y la sección).

## Encargarla

**Placas (JLCPCB):** en jlcpcb.com → «Order now» → «Add gerber file», sube `docs/pcb/luces_80w/mixlight_80w_gerbers.zip`
**tal cual** y comprueba:

| Opción | Valor |
|---|---|
| Medidas que detecta | **100 × 84 mm** (si no, el zip no es el bueno) |
| Layers | **2** |
| PCB Thickness | 1.6 mm |
| Outer Copper Weight | **1 oz** (la comprobación de corriente está hecha con 1 oz; 2 oz también vale y aguanta más) |
| Surface Finish | HASL lead free (o ENIG si quieres) |
| PCB Assembly | **No** (todo es de inserción y lo sueldas tú) |
| Cantidad | la mínima es 5; por debajo de 100 × 100 mm el precio es el más bajo |

Antes de pagar, mira la vista previa de JLCPCB: la serigrafía (MIC MAX9814, TIRA 1-4, el contorno del DevKit) tiene que coincidir
con `luces_80w_top.png`.

**Componentes (LCSC):** en lcsc.com → «BOM Tool», sube `docs/pcb/luces_80w/compra_lcsc_80w.csv` (columnas «LCSC Part Number» y
«Quantity», cantidades **por placa**: multiplica por las placas que vayas a montar, y pide algún fusible, resistencia y conector de más).
Si pides las placas en JLCPCB y las piezas en LCSC a la vez, se pueden juntar en un mismo envío («Combine shipping» en LCSC).

- **Jack:** la huella es la del CUI PJ-063 (la misma que la del Kycon KLDHCX-8-0202-B), así que vale cualquiera de estos de
  **8 A y clavija de 2,5 mm**: CUI PJ-063BH (C3095900, en la lista), HCTL HC-DC-007B-2.5 (C19270564 o la versión sin -G1),
  JXTCONN DC-007B-25 o el Kycon (C19842569, casi siempre agotado). Los jacks normales de 5,5 × 2,5 mm de 3-5 A **no valen**.
- Lo que LCSC no vende está en `compra_fuera_de_lcsc_80w.csv`: el ESP32 DevKit de 38 pines (filas a 25,4 mm: mídelo antes de
  comprar varios), el módulo MAX9814 y la fuente Mean Well GST90A12-**P1M** con su cable.

## Comprobaciones antes de conectar nada (polímetro, sin ESP32 ni 74AHCT125)

| Medir | Modo | Debe dar |
|---|---|---|
| Patilla del centro de J1 (la de atrás) ↔ GND | Continuidad | **No pita** |
| Patilla del centro de J1 ↔ «+12» de cada tira | Continuidad | Pita (a través de su rearmable) |
| Salida de U1 ↔ pin «5V» del ESP32 | Continuidad | Pita |
| «DAT» de TIRA 1 ↔ pata 8 del zócalo (2 ↔ 6, 3 ↔ 11, 4 ↔ 3) | Resistencia | ≈ 330 Ω |

Luego enchufa la fuente **sin tiras, ESP32 ni chip**: ~12 V en cada «+12» y **5,0 V** en el pin «5V». Si cuadra, desenchufa, pon el
chip y el ESP32 (con el firmware nuevo: hay que volver a subirlo para tener el límite de potencia) y conecta las tiras de una en una.

## Notas de diseño

- Huella del jack sacada del plano de Kycon (KLDHCX-8-0202-x): guía de Ø1,6 a 3 mm de la boca, patilla 2 (muelle, GND) a 6 mm,
  patilla 1 (centro, +12 V) a 12 mm, pestañas del blindaje a 5 mm y ±4,5 mm (sin conexión). El plano pide ranuras; este script hace
  agujeros redondos del largo de la ranura (3,2 / 2,5 / 2,7 mm), como en la placa de 5 A.
- El script calcula la corriente con 8 A seguidos (lo que aguanta el jack): el punto más cargado sube unos 7 °C en los 12 V y 5 °C
  en el GND (IPC-2221).
- **Sin comprobar todavía con una placa fabricada** ni con un jack en la mano: compara las patillas del tuyo con la huella antes de
  encargar. Pide 5 y prueba una con una sola tira primero.
