# Corriente: todo lo que hay que saber para montar un Mixlight

Reúne las notas que estaban repartidas (25 de diciembre de 2026). Vale para la [placa de 80 W](pcb_luces_80w.md) con tiras WS2811 de
12 V y cable de 3 hilos de AWG22. Cada presupuesto de la tienda manda por correo una hoja con estos números ya calculados para ese
pedido.

**Casi todo está calculado con las hojas de datos, no medido.** Lo que sí se ha visto en real lo dice. Apunta tus medidas en la última
tabla: son las que mandan.

## Los números

| | Máximo | Por qué |
|---|---|---|
| Fuente | 12 V, 80 W (6,67 A) | Mean Well GST90A12-**P1J**, o la genérica de 8 A (96 W). Nunca más de 8 A: es lo que aguanta el conector |
| Placa entera | 76 W | Lo limita el programa, para que la fuente no vaya al límite |
| Cada salida | 36 W = 3 A | El conector JST-SM aguanta 3 A |
| Tiras por placa | 4, una por salida | |
| Tira por placa | 10 m | |
| Cada tira | 5 m | Más larga, el final luce menos |
| Cable hasta la tira | 5 m, contando el que une sus partes | La masa no puede subir más de 0,5 V |

Lo que gasta una tira de 60 LED/m (cada punto de luz son 3 LED, 5 cm):

| | Por punto de luz | Por metro |
|---|---|---|
| Blanco al 100 % | 0,72 W | 14,4 W = 1,2 A |
| Un color puro (rojo, verde o azul) | 0,24 W | 4,8 W = 0,4 A |
| Apagada, pero con corriente | 0,03 W | 0,6 W = 0,05 A |

Con 30 LED/m es la mitad. La placa sola gasta 1 W.

**El blanco baja solo.** Si una tira pide más de 36 W o la placa más de 76, el programa baja el brillo de esa imagen. En blanco, una tira
de 3 m queda al 81 % y una de 5 m al 50 %; una placa con 8 m, al 60 % y con 10 m, al 48 %. Con colores y efectos normales no se nota.

## La fuente

- Con **marcado CE** y **protección contra cortos**. La placa no lleva fusible general: un corto en ella lo corta la fuente.
- Clavija de **5,5 × 2,1 mm**, positivo en el centro. En Mean Well, las que acaban en **P1J**. Las **P1M** son de 2,5 mm: entran flojas, hacen mal
  contacto y se calientan.
- Nunca más de 12 V. Una de 24 V quema las tiras y la placa.
- Una fuente por placa. No unas las salidas de dos fuentes.
- `vatios 76` en el monitor serie pone el límite de la placa. `vatios 0` lo quita: con esta fuente, no lo hagas.

## El cable

La corriente de los LED vuelve por la masa y el cable tiene resistencia. La masa de la tira sube respecto a la de la placa y los datos se
leen contra esa masa: si sube más de **0,5 V**, la tira parpadea o enseña colores raros, sobre todo en los blancos.

| De la placa a la tira, contando el cable entre partes | Cables de 3 hilos de AWG22 | Sube la masa con 3 A |
|---|---|---|
| Hasta 2,5 m | **1** | 0,48 V |
| De 2,5 a 5 m | **2 iguales** | 0,45 V |
| Más de 5 m | No: acerca la placa | |

Si la tira mide más de 2,5 m, pide hasta 3,3 A, porque los chips gastan algo aunque estén apagados: con ella, un solo cable vale hasta
**2,3 m**.

Para calcular otro caso: amperios × (0,055 × metros + 0,0235) ÷ número de cables.

Con dos cables:

1. Los dos salen de **la misma borna** y van a **la misma tira**. Directo a la fuente, el segundo se salta el fusible. En la borna de otra tira
   junta dos fusibles y dos límites.
2. Del segundo se conectan **+12 y GND**. En «+12» y en «GND» entran dos hilos en el mismo tornillo.
3. Su hilo de datos **no se conecta en ningún lado**: córtalo y aísla las dos puntas.
4. En la tira, van a los dos hilos sueltos que muchas traen junto al conector o, si no los hay, soldados a +12 y GND del principio.

![A qué tornillo va cada hilo con dos cables](cables_tira.svg)

Si la tira va en partes separadas por cable, haz lo mismo en cada tramo.

**El conector.** Los JST-SM que vienen con 15 cm de cable ya puesto se sueldan tal cual al cable largo, hilo con hilo, con termorretráctil en
cada unión. Si los crimpas tú, admiten hasta AWG22.

**Con un cable más grueso** basta uno: de AWG20 (0,5 mm²) hasta 3,5 m, porque a 4 m ya llega justo al medio voltio, y de AWG18 (0,75 mm²)
hasta los 5 m. Más fino que AWG22, no.

## Conectar sin romper nada

- **Todo con la fuente desenchufada.** Los 12 V, lo último.
- **No te fíes del color de los hilos**: cambia con cada fabricante. Polímetro en continuidad, y comprueba que +12 y GND no pitan entre sí.
- **Los datos entran por DIN.** La flecha impresa en la tira se aleja del cable.
- **La masa es común**: la de la fuente, la placa, el ESP32 y las tiras. Sin masa común no hay datos.
- **El ESP32 va a 5 V.** Nunca 12 V en el ESP32 ni en un hilo de datos.
- **Con un solo cable**, aísla por separado los dos hilos sueltos de la tira: tienen 12 V cuando está encendida.
- **Aprieta bien las bornas**, sin pelos de cobre fuera, y tira de cada hilo para comprobarlo. Un contacto flojo se calienta.
- **USB y fuente a la vez**: vale en los ESP32 que llevan un diodo en el USB, que son casi todos. Si no lo sabes, prueba los colores desde la página
  de la placa (`http://` y su IP) en lugar del monitor serie.
- **Los fusibles de cada tira se rearman solos**: si salta uno, desenchufa, quita el corto y espera a que se enfríe. Un fusible no avisa de un
  conector flojo: eso se nota tocándolo.
- **Un corto en una tira puede apagar la placa entera**, porque la fuente suele cortar antes que el fusible.
- **Solo en interior**, con la placa ventilada y lejos de focos calientes. El perfil de PLA se ablanda a partir de unos 50 °C.

## Lo que ya ha pasado

| Qué se vio | Qué era | Qué hacer |
|---|---|---|
| Solo se encendían las 5 primeras luces | Un corto en la tira, una soldadura entre dos almohadillas | Comprobar con el polímetro antes de dar corriente |
| 9 V donde tenía que haber 5 | El +12 de una tira, en una borna de datos | Comprobar cada hilo por continuidad, no por el color |
| La tira parpadeaba con el conversor IIC (BSS138) | Es lento y daba unos 2,5 V | 74AHCT125 a 5 V. Con él, limpio |
| La tira no respondía con el pin del ESP32 directo | 3,3 V no llegan para los datos | Lo mismo, 74AHCT125 |
| «Brownout detector was triggered» | La tensión cae al encender la Wi-Fi | Cables cortos y gruesos hasta el ESP32, condensador de 470-1000 µF junto a su pin de 5 V y `tx bajo` |
| El azul salía verde y el rojo, azul | Orden de color de estas tiras | `COLOR_ORDER` en BRG, ya puesto |

## Orden de puesta en marcha

**1. Sin corriente**, con el polímetro en continuidad:

| Medir | Debe dar |
|---|---|
| +12 con GND, en cada borna y con las tiras puestas | No pita |
| +12, GND y DAT de la borna con +12, GND y DIN de la tira | Pita cada uno con el suyo |
| DAT con +12 y con GND | No pita |
| Patilla central del jack con GND | No pita |
| DAT de cada borna con su pata del 74AHCT125 (TIRA 1 con la 8, 2 con la 6, 3 con la 11, 4 con la 3) | Unos 330 Ω, con el chip quitado |

**2. Con la fuente, sin tiras, ESP32 ni chip:** 12 V (de 11,4 a 12,6) en cada «+12» y 5,0 V en el pin «5V».

**3. Con el ESP32 y el chip, y una sola tira.** Al encender se llena de naranja y deja tantos puntos como el número de su salida: 1 rojo, 2
verdes, 3 azules o 4 blancos. En el monitor serie (115200 baudios), `info` tiene que decir 76 W en total y 36 W por salida. Prueba `rojo`,
`verde` y `azul`: toda la tira igual, hasta la última luz.

**4. Cada tira sola en blanco** (`blanco`, con la intensidad al 100 %): mide la corriente, lo que sube la masa y la tensión al principio y al final.

**5. Todas a la vez**, 10 minutos en blanco y 10 con strobe. Toca la clavija, las bornas, los conectores y los fusibles.

## Lo que falta por medir

| Medida | Vale si | Resultado |
|---|---|---|
| 1 m de 60 LED/m en blanco | Unos 1,2 A. Si no, se cambia `PIXEL_WATTS` | |
| 1 m apagado, con corriente | Unos 0,05 A | |
| Tira de 2,5 m con 2,5 m de cable: lo que sube la masa | Menos de 0,5 V | |
| Tira de 2,5 m con dos cables de 5 m: lo que sube la masa | Menos de 0,5 V | |
| La misma tira: tensión al final | Más de 10 V y el blanco no amarillea | |
| 10 m con strobe blanco 10 minutos | La fuente no corta | |
| Tira en blanco 30 minutos dentro del perfil | Menos de 45 °C en el plástico | |
