# Mixlight con focos DMX

Estudio del 25 de diciembre de 2026. Es una **función futura**: no hay nada programado en la app ni en la placa. Lo único probado es que
los efectos de ahora sirven para focos (abajo). Por qué no usamos DMX para unir nuestras placas está en
[enlace_entre_placas.md](enlace_entre_placas.md).

## En resumen

- **Se puede, y la mayor parte ya está hecha.** La placa ya calcula el color de cada luz. Un foco sería una luz más y solo falta
  convertir ese color en canales DMX.
- **Propuesta: una «caja DMX»**, que es un ESP32 como los de ahora, con el mismo programa, un chip RS-485 y un conector XLR. La app la
  ve como otro controlador. Funciona con todos los efectos y también en modo micrófono.
- **Después, Art-Net o sACN** desde esa misma placa, para salas que ya tienen un equipo que lo recibe.
- **El adaptador USB en el ordenador, lo último**: la app no sabe dibujar los efectos, solo da órdenes a las placas.
- **Primero, focos de color** (PAR y barras). Las cabezas móviles, más tarde y quietas. Láseres y máquinas de humo, no.

## Qué es DMX, en lo que nos afecta

Un cable lleva 512 canales, cada uno con un valor de 0 a 255. Cada foco ocupa unos cuantos seguidos a partir de su «dirección», que se
pone en el propio foco. Un PAR puede usar, por ejemplo, 7: intensidad, rojo, verde, azul, blanco, estrobo y programa.

| | |
|---|---|
| Velocidad | 512 canales, 44 veces por segundo (22,7 ms). Con menos canales va más rápido: 128 tardan 5,8 ms |
| Focos por cable | 32 como mucho sin repetidor, uno detrás de otro |
| Final del cable | Una resistencia de 120 Ω en el último foco |
| Conector | La norma pide XLR de 5 pines. Muchos focos baratos lo llevan de 3 |
| Quién manda | **Un solo aparato por cable** |

## Lo que he probado

He compilado en el PC el programa de efectos de la placa y le he puesto 2 filas de 8 focos, con una sola luz por foco. Son 17 efectos a
150 BPM. **No hay que cambiar ningún efecto**: ninguno falla y todos encienden focos.

- A la vez en todos: `pulse`, `kicks`, `flash`, `strobe`, `breathe`, `rainbow` y `color`.
- Repartidos entre los focos: `alternate`, `chase`, `wave`, `twinkle`, `follow`, `rise`, `build` y `roll`; `melody`, solo en parte.
- `chase` solo encendió 4 de 16 en 4 beats. Con pocos focos conviene que avance más rápido.
- A 44 imágenes por segundo, `roll` pierde parte de los golpes (20 cambios por foco en lugar de 24). El estrobo sale igual. Se arregla
  mandando solo los canales que se usan.

Falta verlo en un foco de verdad: muchos suavizan los cambios por su cuenta y ahí un golpe seco se nota menos.

## Tres maneras de hacerlo

| | Caja DMX con ESP32 | Art-Net / sACN por la red | Adaptador USB en el PC |
|---|---|---|---|
| Quién dibuja los efectos | La placa, como ahora | La placa, como ahora | El PC: **hay que hacerlo** |
| Qué hay que comprar | Chip RS-485 y XLR | Nada, si la sala ya tiene un nodo | Un ENTTEC DMX USB Pro o compatible |
| Cuadra con las tiras | Sí, mismo reloj de beats | Sí, más el retraso de la red | Hay que ajustarlo aparte |
| Modo micrófono | Sí | Sí | No |
| Para quién | Quien compra Mixlight y tiene unos focos | Clubs | Quien ya tiene el adaptador |

### 1. Caja DMX (la recomendada)

- **Chip:** uno de RS-485 a 3,3 V, como el SN65HVD72 (250 kbit/s, justo la velocidad de DMX). El MAX485 de los módulos baratos va a 5 V:
  sirve para probar.
- **Aislada.** La placa comparte masa con los 12 V de las tiras y los focos están enchufados en otro sitio. Con un módulo RS-485
  aislado, una avería en un lado no pasa al otro.
- **Pin:** el GPIO17 está libre en la placa de 80 W. No lleva pista, así que por ahora iría con un cable al módulo. Habría que quitarlo
  de los pines que se pueden elegir para tiras. El puerto serie 2 también está libre.
- **Sin biblioteca nueva.** Mandar DMX es un puerto serie a 250 000 baudios con una pausa delante. `esp_dmx` (MIT) también lo hace, pero su
  última versión es de marzo de 2024 y tiene abiertos muchos avisos de que no compila con ESP-IDF 5. Nosotros usamos la 4.4.
- **Caja aparte y no salida en la placa de las tiras**, al menos al principio: quien no tiene focos no la paga y no hay que rehacer la
  placa. El programa sería el mismo en las dos.

### 2. Art-Net y sACN

Son DMX por la red. La placa mandaría los canales por Wi-Fi a un nodo de la sala, sin hardware nuevo nuestro.

- **sACN mejor que Art-Net** para empezar: es una norma abierta y lleva prioridad, así que la mesa de la sala puede quedarse con el
  control. Art-Net se usa gratis, pero pide solicitar un código de fabricante y citar a su autor.
- Con 44 envíos por segundo por Wi-Fi volvemos al problema de los paquetes que llegan tarde. Para una sala, por cable.

### 3. Adaptador USB

El protocolo del DMX USB Pro es público y sencillo, y el adaptador repite solo el último valor hasta 40 veces por segundo. El Open DMX,
más barato, depende de que Windows llegue a tiempo: no lo usaría.

El trabajo está en dibujar los efectos en el PC. Hoy esa cuenta está en el programa de la placa y en la web. En vez de escribirla otra
vez en Python, se puede compilar la de la placa como biblioteca de Windows: ya se compila en este PC para las pruebas.

## Cómo se convierte un color en un foco

Cada modelo ordena sus canales a su manera. Hace falta una ficha por foco:

- **[Open Fixture Library](https://open-fixture-library.org/)**: unas 650 fichas, licencia MIT, en un formato fácil de leer. Lo que no
  esté se rellena a mano eligiendo qué hace cada canal.
- **Intensidad:** al máximo. El brillo ya va en el color.
- **Blanco y ámbar:** si el foco los tiene, el blanco sale de lo que comparten rojo, verde y azul.
- **Estrobo del foco:** en «abierto», que **no siempre es 0**. En la ficha del Stairville LED PAR 56, de 0 a 15 es «cerrado». Los destellos los
  hace Mixlight con el color.
- **Programas automáticos y sonido del foco:** apagados.

## Cómo encajaría en la app

- **Una fila de focos es una tira con una luz por parte**: 8 focos en un truss serían una tira de 8 partes con cable entre ellas. El
  montaje ya sabe describir eso, y la ola o la persecución irían de foco en foco en su sitio de la sala.
- Con los límites de ahora caben **8 filas de 8 focos** en cada caja, 64 en total.
- En «Mis tiras» y Escenario: tipo «Fila de focos», modelo y dirección DMX del primero. La app calcula las demás y avisa si se pisan.
- Botón «Probar» que enciende los focos de uno en uno, como ya se hace con las tiras.
- En el protocolo, una orden nueva con los canales de cada foco. Los efectos no cambian.
- Si se pierde la conexión: la placa sigue mandando DMX. Si se queda sin nada que hacer, a negro.

## Lo que hay que decidir con cuidado

- **La mesa de la sala.** No se pueden enchufar dos aparatos al mismo cable. O Mixlight lleva sus focos en un cable propio, o la mesa
  recibe Art-Net/sACN y decide ella. En un club hay que hablarlo antes con el técnico.
- **Estrobos.** Un foco de estrobo es mucho más fuerte que una tira. El ajuste «sin estrobos» que está pendiente tiene que llegar antes
  que los focos.
- **Cabezas móviles.** Al encenderse se mueven solas. Empezaría con posición fija y color; el movimiento, por secciones del tema y con
  topes para no apuntar a los ojos.
- **Láseres, fuego y humo: no.** Un fallo puede hacer daño a alguien.

## La competencia

| | Qué mueve | Qué pide |
|---|---|---|
| Rekordbox, modo Lighting | Focos DMX, con más de 13 000 fichas | RB-DMX1, DDJ-FLX10 o uno de los tres ENTTEC. Con ENTTEC, plan Creative o Professional |
| SoundSwitch | Focos DMX, Hue y Nanoleaf | Licencia propia y su interfaz (desde 39,99 $) o una compatible |
| Mixlight con DMX | Tiras y focos con el mismo efecto | La caja DMX |

En focos nos llevan años de ventaja: no compensa competir por tener más fichas o más escenas. Lo nuestro es que **las tiras y los
focos vayan juntos**, sin programar nada.

## En qué orden

1. **Prueba con un foco.** DevKit, módulo RS-485 y un PAR de color. Vale si los golpes salen a la vez que en una tira y no parpadea en
   una hora.
2. **Focos de color en la app**: filas de focos, dirección, unas pocas fichas y «Probar».
3. **Todas las fichas** de Open Fixture Library, barras con varias luces y focos en la vista 3D.
4. **sACN y Art-Net**, cuando haya un club que lo pida.
5. **Cabezas móviles** con posición fija.
6. **Adaptador USB**, si lo piden.

## Qué comprar para la primera prueba

- Un módulo RS-485, mejor aislado y de 3,3 V.
- Un conector XLR hembra de chasis, de 3 o 5 pines según el foco, y un cable DMX (no de micrófono).
- Una resistencia de 120 Ω para el final del cable.
- Un PAR LED RGB o RGBW con entrada DMX. Mejor uno que esté en Open Fixture Library.

## Fuentes

- Norma DMX512-A, tiempos y cableado: [ANSI E1.11](https://tsp.esta.org/tsp/documents/docs/ANSI-ESTA_E1-11_2008R2018.pdf).
- [Art-Net 4](https://art-net.org.uk/downloads/art-net.pdf) y comparación con sACN:
  [ENTTEC](https://support.enttec.com/dmx/edmx-art-net-sacn-networking/art-net-vs-sacn-which-should-you-use).
- [Protocolo del DMX USB Pro](https://cdn.enttec.com/pdf/assets/70304/70304_DMX_USB_PRO_API.pdf) y
  [diferencias con el Open DMX](https://support.enttec.com/support/solutions/articles/101000396080-compare-enttec-s-dmx-usb-devices).
- Chip [SN65HVD72](https://www.ti.com/lit/ds/symlink/sn65hvd72.pdf). Biblioteca [esp_dmx](https://github.com/someweisguy/esp_dmx).
- [Open Fixture Library](https://github.com/OpenLightingProject/open-fixture-library): código y fichas.
- Rekordbox: [interfaces compatibles](https://rekordbox.com/en/support/faq/lighting-7/),
  [plan necesario](https://www.digitaldjtips.com/dmx-compatibility-rekordbox/) y
  [fichas](https://www.pioneerdj.com/en-gb/news/2018/new-lighting-mode-coming-to-rekordbox/) (dato de 2018).
- SoundSwitch: [interfaces](https://support.inmusicstore.com/en/support/solutions/articles/69000847091-soundswitch-supported-dmx-interfaces) y
  [precio](https://www.digitaldjtips.com/soundswitch-adds-official-rekordbox-integration/).
