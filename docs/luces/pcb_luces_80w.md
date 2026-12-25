# PCB de las luces de 80 W con jack redondo (la que se monta a mano con el ESP32 DevKit)

Decisión del 21 de diciembre de 2026: tiene que ser **plug and play**, enchufar la fuente y listo. Es la placa de
[150 W](pcb_luces_150w.md) con un **jack redondo de 5,5 × 2,1 mm** en lugar de la borna de tornillos. Misma electrónica y mismos
pines (ESP32 DevKit de 38 pines en zócalos, 74AHCT125, una borna por tira). Mide **100 × 84 mm**, 2 caras, y todo es de inserción.

- **Archivo para el fabricante:** [`pcb/luces_80w/mixlight_80w_gerbers.zip`](pcb/luces_80w/mixlight_80w_gerbers.zip)
- Se genera con `python docs/luces/src/pcb_luces_80w.py` (necesita `numpy` y `scipy`).

- **Para montar y cablear:** [`corriente_mixlight.md`](corriente_mixlight.md) reúne todas las notas de corriente.

![Cara de arriba](pcb/luces_80w/luces_80w_top.png)

## Por qué 80 W

Lo limita la **fuente**, no la placa: la fuente de marca más grande con clavija redonda a 12 V es la Mean Well **GST90A12-P1J**
(80 W, 6,67 A, clavija de 5,5 × 2,1 mm, protección contra cortos). Las de más potencia ya llevan un conector DIN de 4 pines. El
jack de la placa (JXTCONN DC-007B-20) aguanta 8 A, así que va sobrado.

## Hasta 10 m de tira: el límite de potencia del firmware

La placa deja pasar **76 W** en total, para que la fuente de 80 no vaya al límite. Son **5 m de tira de 60 LED/m en blanco al 100 %**. Con efectos normales se gasta mucho menos (colores, luces apagadas o a
medias), así que el firmware **calcula lo que gastaría cada imagen antes de enviarla** y, si pasaría de 76 W, baja el brillo de esa
imagen lo justo (`rl::powerScale`). Lo normal se ve igual; solo un strobe blanco con todo encendido sale más flojo:

| Metros (60 LED/m) | Efectos normales | Strobe blanco en todas las tiras |
|---|---|---|
| Hasta 5 m | Brillo completo | Brillo completo |
| 8 m | Brillo completo | ~60 % |
| 10 m | Brillo completo | ~48 % |

**Cada salida tiene además su propio límite de 36 W** (3 A del conector JST-SM, por debajo de los 4 A de su fusible): si una tira
pediría más, baja el brillo **solo de esa tira** y las demás siguen igual. Primero se mira cada salida y después el total de 76 W.
En blanco al 100 %, una tira de 2,55 m queda al 97 %, una de 3 m al 81 % y una de 5 m al 50 %; con un color puro (rojo, verde o
azul) se gasta un tercio y no baja nada. Es fijo (`POWER_MAX_STRIP_WATTS` en `config.h`): la orden `vatios` no lo cambia.

- El límite total se cambia en el **monitor serie** (PlatformIO → *Monitor*, 115200 baudios): `vatios 76` pone 76 W (se guarda en la
  placa), `vatios 0` lo quita (no lo hagas con esta fuente: cortaría en un strobe y el ESP32 se reiniciaría). `info` muestra el
  límite actual y cada 10 s sale «pico N W» con lo más que se ha pedido, y «(limitado)» si se bajó alguna imagen.
- Dentro de los 76 W va lo que gasta cada chip **aunque esté apagado**: 0,031 W por luz, unos 6 W con 10 m de 60 LED/m
  (`PIXEL_IDLE_WATTS`). Si alguna vez usaste `vatios`, la placa recuerda ese número: escribe `vatios 76`.
- La cuenta usa **0,72 W por luz en blanco** (WS2811 de 12 V, 3 LEDs por chip; `PIXEL_WATTS` en `config.h`). **Sin medir todavía**:
  la primera vez, mide la corriente con el polímetro durante un strobe blanco (o mira que la fuente no se apague) y ajusta.

## Límites

| | Máximo |
|---|---|
| Fuente | **80 W** (6,67 A a 12 V), clavija **5,5 × 2,1 mm**, centro positivo |
| Tira por controlador | **10 m** (la tienda avisa a partir de 5,6 m de que los destellos blancos saldrán más flojos) |
| Cada salida | **3 A = 36 W** (unos 2,5 m de 60 LED/m en blanco), por el conector JST-SM; el firmware no deja pasar de ahí |
| Largo de cada tira | **5 m** en la tienda: más larga, el final luce menos porque la tensión cae por el camino |
| Cable de la placa a cada tira | **5 m**, holgura incluida: con un cable de 0,75 mm² (AWG18) o con **dos de 3 hilos de AWG22**. Uno solo de AWG22, **2,5 m** |

## Cable de la placa a la tira: 5 m como mucho

Decisión del 25 de diciembre de 2026. La corriente de los LED vuelve por el cable de masa (GND) y, con la resistencia del cable, la
masa de la tira sube respecto a la de la placa. Los datos se miden contra esa masa: si sube más de **0,5 V**, la señal en reposo
queda fuera de lo que admite la entrada del WS2811 y puede parpadear, sobre todo en los destellos blancos.

Lo peor que deja pasar el firmware en cada salida son 36 W = 3 A. Con eso, a 5 m la masa sube:

| Cable | Masa a 5 m con 3 A |
|---|---|
| 0,33 mm² (AWG22) | 0,89 V: **no vale** (2,5 m como mucho) |
| 0,5 mm² (AWG20) | 0,60 V: **no vale** (4 m como mucho) |
| **0,75 mm² (AWG18)** | **0,44 V** |
| 1,5 mm² (AWG16-15) | 0,27 V |

- El límite de vatios recorta la **media**: baja el tiempo que los LED están encendidos, no la corriente de cada instante. Por eso no
  permite alargar el cable, y el total de 80 W tampoco (una sola tira ya puede pedir sus 3 A).
- El conector **JST-SM solo admite hasta 0,33 mm² (AWG22)**: lleva el cable grueso hasta la tira y suelda al final un latiguillo de
  AWG22 de unos 10-15 cm con el conector.
- Los datos no permiten mucho más: con los 330 Ω de R1-R4, a partir de unos 5 m la señal llega justa.
- Más lejos: acerca la placa (puede ir colgada en la pared o en el techo) o pon otra junto a la tira.
- Son **cálculos con las hojas de datos, sin medir en las tiras**. Para comprobarlo, pon la tira en blanco (orden `blanco` del
  monitor serie) y mide con el polímetro entre la masa de la placa y la de la tira.

### Montaje con cable de 3 hilos de AWG22

| De la placa a la tira, holgura incluida | Cables |
|---|---|
| Hasta 2,5 m | **1** |
| De 2,5 a 5 m | **2**, de la misma borna a la misma tira |
| Más de 5 m | No: acerca la placa |

![A qué tornillo va cada hilo con dos cables](cables_tira.svg)

Con la fuente desenchufada:

1. **Cable 1:** sus tres hilos (+12, DAT y GND) entran en la tira por el conector JST-SM de 3 pines.
2. **Cable 2:** solo se usan +12 y GND. En la placa van a los mismos tornillos que los del cable 1. En la tira, a los dos hilos sueltos que
   muchas traen junto al JST o, si no los hay, soldados a +12 y GND del principio.
3. **El hilo de datos del cable 2 no se conecta en ningún lado.** Córtalo y aísla las dos puntas: unido al otro, estropea la señal.
4. Con el polímetro en continuidad, comprueba que +12 da con +12 y GND con GND, y que **+12 y GND no pitan entre sí**. No te fíes de los
   colores: cambian según el fabricante.

- **El cable 2 siempre sale de la misma borna.** Así pasa por el fusible de esa tira. Directo a la fuente se lo salta, y en la borna de
  otra tira junta dos fusibles y dos límites de 36 W.
- **Con un solo cable**, aísla por separado los dos hilos sueltos de la tira: tienen 12 V cuando está encendida.
- Con dos cables, la masa sube 0,45 V a 5 m con 3 A, como con uno de 0,75 mm². También está calculado, sin medir.

### La clavija de la fuente

Ojo con la clavija: la placa lleva el jack de **patilla de 2,0 mm** (DC-007B-20), para fuentes con clavija de **5,5 × 2,1 mm**
(en Mean Well, las que acaban en **-P1J**). Una fuente de 5,5 × 2,5 mm entraría floja y haría mal contacto.

## Lista de componentes

| Ref. | Componente | Cantidad | Notas |
|---|---|---|---|
| J1 | Jack DC **JXTCONN DC-007B-20** (8 A, 24 V, clavija 5,5 × 2,1 mm; LCSC C52125078) | 1 | La boca hacia el borde. Patillas planas en agujeros redondos: rellénalos bien de estaño |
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
| — | Fuente **Mean Well GST90A12-P1J** (12 V, 80 W) | 1 | Con su cable de red C13 (se vende aparte) |

**Sin fusible general**: los rearmables protegen cada tira y un corto en la placa lo corta la protección de la fuente. Por eso la
fuente **tiene que llevar marcado CE y protección contra cortos**. Vale también una genérica de 12 V y 8 A (96 W) con la
misma clavija (decisión del 25 de diciembre de 2026); de más de 8 A no, por el jack.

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

**Placas (JLCPCB):** en jlcpcb.com → «Order now» → «Add gerber file», sube `docs/luces/pcb/luces_80w/mixlight_80w_gerbers.zip`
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

**Componentes (LCSC):** en lcsc.com → «BOM Tool», sube `docs/luces/pcb/luces_80w/compra_lcsc_80w.csv` (columnas «LCSC Part Number» y
«Quantity», cantidades **por placa**: multiplica por las placas que vayas a montar, y pide algún fusible, resistencia y conector de más).
Si pides las placas en JLCPCB y las piezas en LCSC a la vez, se pueden juntar en un mismo envío («Combine shipping» en LCSC).

- **Jack: JXTCONN DC-007B-20** (C52125078; 8 A, 24 V, clavija de 2,1 mm), huella hecha con su plano. Vale también la
  copia de HanElectricity con el mismo nombre (C22435686, 7 A). El Kycon y el CUI PJ-063BH **ya no encajan** (otra huella), y
  los jacks normales de 5,5 × 2,1 mm de 3-5 A **no valen**.
- Lo que LCSC no vende está en `compra_fuera_de_lcsc_80w.csv`: el ESP32 DevKit de 38 pines (filas a 25,4 mm: mídelo antes de
  comprar varios), el módulo MAX9814 y la fuente Mean Well GST90A12-**P1J** con su cable.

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

- Huella del jack sacada del plano de JXTCONN (DC-007B-20), medida desde la cara de atrás del jack (13,05 mm de fondo):
  patilla 5 (centro, +12 V) Ø1,7 a 2,85 mm; patilla 4 (manguito, GND, ranura 1,9 × 0,7) y pestañas traseras (±4,73 mm) a
  5,75 mm; pestañas delanteras a 10,45 mm; patilla 3 (interruptor, sin conexión) Ø1,5 a 12,23 mm. La boca queda a 1 mm del
  borde. El plano pide ranuras; este script hace agujeros redondos en los que cabe cada patilla (2,1 / 2,2 mm).
- El script calcula la corriente con 8 A seguidos (lo que aguanta el jack): el punto más cargado sube unos 7 °C en los 12 V y 5 °C
  en el GND (IPC-2221).
- **Sin comprobar todavía con una placa fabricada** ni con un jack en la mano: compara las patillas del tuyo con la huella antes de
  encargar. Pide 5 y prueba una con una sola tira primero.
