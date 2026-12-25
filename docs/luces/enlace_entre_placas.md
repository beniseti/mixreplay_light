# Enlace entre placas: UDP, DMX o ESP-NOW

Pregunta del usuario (Next Step 8.1, diciembre 2026): ¿conviene DMX para que los módulos se comuniquen más rápido, con un módulo
principal que reparte a los demás, o seguir con UDP como ahora?

## Cómo funciona ahora

La app manda **órdenes de efecto** (`{"fx":"chase","bpm":150,…}`, 100-300 bytes) por UDP a cada placa, a través de la Wi-Fi de casa o
de la Wi-Fi `RKBX-LUCES` de la placa maestra. Cada placa dibuja sus luces y lleva su propio reloj de beats, que se corrige con
`sync` cada compás. **No se mandan píxeles**: unos pocos paquetes por compás, así que el ancho de banda no limita nada.

Lo que sí puede notarse es el **retraso variable de la Wi-Fi**: normalmente 2-10 ms, con picos de 50-200 ms si el router está
ocupado o duerme el ahorro de energía. Con varias placas, un paquete puede llegar a una y retrasarse en otra (un destello que no sale
a la vez en toda la sala). Si la maestra hace de punto de acceso, el paquete pasa dos veces por el aire.

## Opciones

| | UDP por Wi-Fi (ahora) | DMX512 por cable | ESP-NOW (principal → demás) |
|---|---|---|---|
| Medio | Wi-Fi (router o maestra) | Cable de 3 hilos (RS-485), XLR o RJ45, en cadena | Wi-Fi directo entre placas, sin router |
| Retraso | 2-10 ms, picos de 50-200 ms | Fijo: una trama de 512 canales ≈ 23 ms (44 Hz) | ~1-3 ms, sin router en medio |
| Hardware extra | Ninguno | Transceptor MAX485/SN75176 por placa, conectores y cable | Ninguno (lo trae el ESP32) |
| Qué lleva | Órdenes de efecto en JSON | Valores de canal 0-255 (no órdenes) | Paquetes de hasta 250 bytes (1470 en ESP-NOW v2) |
| Instalación | Nada que tender | Cable entre todas las placas y terminación de 120 Ω | Nada que tender (alcance como la Wi-Fi) |
| Biblioteca | Ya hecha (AsyncUDP) | `esp_dmx` (MIT, someweisguy) | La del propio ESP-IDF |

### DMX512

DMX está pensado para mandar **valores de canal** (brillo, color de cada foco) desde una mesa de luces, unas 44 veces por segundo. Para
lo nuestro tiene pegas:

- Hace falta cable entre todas las placas, un transceptor RS-485 por placa (unos 0,30-1 € y una pieza más en la PCB) y terminación.
  Va en contra del «plug and play» que se busca.
- No es más rápido que la Wi-Fi en buen estado: una trama completa tarda ~23 ms. Lo que gana es que **no tiene picos**.
- Nuestras órdenes no son canales. Habría que inventar una codificación de efectos sobre canales o mandar píxeles: 512 canales son
  solo 170 luces RGB por universo, y un controlador de 10 m a 60 LED/m tiene 600 puntos (WS2811 de 12 V: 200).

Donde DMX **sí** tiene sentido es otro uso: una **salida DMX en la placa principal** para manejar focos profesionales (PAR, cabezas
móviles) con los mismos efectos. Eso es una función nueva, no un enlace entre nuestras placas.

### ESP-NOW

Es el protocolo de Espressif para que los ESP32 se hablen directamente, sin router y sin conectarse a ninguna red. Encaja con el
esquema de «módulo principal + módulos»:

- La app manda por UDP **solo a la placa principal** (la maestra) y esta reenvía cada orden por ESP-NOW **en difusión**: un solo
  envío llega a todas las placas a la vez, con 1-3 ms de retraso y sin pasar por el router.
- No necesita hardware. Funciona a la vez que la Wi-Fi si todas las placas están en el mismo canal (las que se unen a la maestra ya
  lo están; con la Wi-Fi de casa, el canal del router).
- Límite: 250 bytes por paquete en ESP-NOW v1 (ESP-IDF 4.4, el de nuestro firmware). Las órdenes de efecto caben; el montaje
  (`layout`, hasta ~600 bytes) seguiría por UDP o habría que trocearlo.
- La difusión no confirma la entrega: igual que el UDP de ahora, se compensa con el `sync` de cada compás, que repite el
  efecto que tiene que estar puesto (hecho el 25 diciembre 2026).

## Recomendación

1. **Seguir con UDP** para la app → placas: funciona, no hace falta cable y las órdenes son pequeñas.
2. Si en real se ven luces desfasadas entre placas: **ESP-NOW desde la placa principal** a las demás. Sin cambios de hardware ni de
   la PCB, solo firmware. Antes, medir en real cuánto se retrasan los paquetes con varias placas (el monitor serie ya cuenta los
   efectos que no llegaron: «recuperados»).
3. **DMX no** para unir nuestras placas. Sí, más adelante, como **salida para focos DMX** de terceros (un MAX485 y un conector XLR en
   una variante de la placa), si se quiere vender para salas que ya tienen focos. Estudio en [salida_dmx.md](salida_dmx.md).

Nada de esto está probado en real.
