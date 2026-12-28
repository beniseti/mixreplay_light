# Calibrar una versión nueva de Rekordbox

Resumen de lo aprendido calibrando la 7.3.0 con 4 decks (diciembre 2026). Objetivo: que la próxima versión se haga en minutos, no en horas.

## 1. Lo que NO hay que leer

Las tablas globales del módulo (`rekordbox.exe + 0x…`) de **faders, EQ y TRIM** son la **posición física de la controladora**, no lo que Rekordbox aplica a cada deck:

- Con una controladora de 2 canales (DDJ-FLX4, DDJ-400) los decks 3 y 4 **copian** el valor del canal 1 y 2.
- Valen 0 (o no cambian) con la controladora desconectada o al mover el mando con el ratón.

**Prueba rápida:** mueve el mando **con el ratón** en la pantalla de Rekordbox. Si el valor no cambia, es la controladora: descártalo. **Calibra siempre con el ratón.**

## 2. Dónde está cada dato (7.3.0)

En otra versión lo normal es que cambien solo las direcciones dentro del módulo (vtables y bases); los desplazamientos suelen mantenerse. Empieza buscando la misma forma.

| Dato | Cómo se lee en 7.3.0 | Formato |
|---|---|---|
| Fader | Lista de canales `[0x6270ea0, 0xb0, 0x1b0]`; deck 1-4 en `0x28/0x30/0x38/0x40`; valor en `+0x38` | f64 0..1 |
| EQ HI/MID/LOW | Un objeto por deck, vtable módulo+`0x3BC7E10`; valores en `+0x70/+0x78/+0x80`; i32 en `+0x68` = deck − 1 | f64 0..1 (0,5 centro) |
| TRIM | Un objeto por deck, vtable módulo+`0x3BC8118`; valor en `+0x60`; i32 en `+0x58` = deck − 1 | f64 0..1 |
| COLOR | Un solo objeto, vtable módulo+`0x3B43338`; decks 1-4 en `+0xD0/+0xD4/+0xD8/+0xDC` | f32 0..1 |
| Crossfader | Objeto con vtable módulo+`0x5912F20`, `+0x8` | f32 0..1023 |
| Botones, tono que suena, SYNC, cascos, hot cues… | La lista de controles por su nombre (bloque `controls`): [controles_rekordbox.md](controles_rekordbox.md) | |
| BPM / posición | `[0x6035020, 0x0/0x8, 0x2c0, 0x1a0]` (BPM f32) y `…, 0x138` (posición f64) | |

En el JSON de offsets, un campo leído por vtable se escribe así:

```json
"eq_low": {"vtable": "0x3BC7E10", "vtable_match": {"at": "0x68", "value": 2},
           "chain": ["0x80"], "type": "f64", "map": [0.0, 1.0]}
```

`vtable_match` elige, entre todos los objetos con esa vtable, el que tiene el i32 `value` en `+at` (aquí deck 3 → 2). Sin `vtable_match` se usa el primer objeto que aparezca.

## 3. Método rápido para un dato (unos 2 minutos)

1. **Rastreo con el ratón**, solo ese mando: derecha del todo → izquierda del todo → derecha → centro. Tras cada paso se filtran los valores que cuadran.
2. **Elegir el bueno** entre los que quedan:
   - Sí: el que va de **0 a 1 con 0,5 en el centro**.
   - No: los de **±50** o **±10** (texto de pantalla), **±3,14** (ángulo del dibujo del knob), listas de valores 2..25 (geometría de la interfaz) y los de 0..255.
3. **Buscar el objeto que lo contiene:** desde la dirección hacia atrás, de 8 en 8 bytes, el primer qword que apunte a una vtable del módulo (un puntero a código del módulo).
4. **Buscar todas las copias de esa vtable** (`find_vtable_instances`) y el campo que distingue el deck: un i32 que en cada copia valga 0, 1, 2 o 3.
5. **Comprobarlo:** mueve un mando de un deck cada vez (ratón para 3-4, controladora para 1-2) y mira que solo cambie ese deck.
6. **Reiniciar Rekordbox y repetir el punto 5.**

## 4. Lo que no funciona

- **Cadenas de punteros sacadas del rastreo:** en 7.3.0, de 489 cadenas al EQ del deck 3, **ninguna** sobrevivió al reinicio. Lo que aguanta es leer **a través del objeto (vtable)**.
- **Mover mandos con la controladora para calibrar los decks 3-4:** solo mueve 2 canales.
- **Copiar direcciones de otra versión:** cambian siempre; lo que se repite es la **forma** (desplazamientos, campo de deck).

## 5. Comprobar una tabla

Con Rekordbox abierto, **Probar** (en Opciones → Calibrar o probar el programa de DJ…) enseña en una mesa todo lo que se lee: lo calibrado y la lista de controles por su nombre, con «sin calibrar» en lo que falta. También sirve `python -m rkbx_practice live`. Para una prueba rápida de los 4 decks a la vez: mover un mando de cada deck, uno detrás de otro, y ver que solo cambia el suyo. Repetirlo tras reiniciar Rekordbox antes de publicar la tabla en `data/offsets/<versión>.json`.

## 6. Lo que ya hace solo el asistente

- Cuando pide cargar un tema, pregunta cuál has puesto y toma su BPM y su ruta de la biblioteca: no hay que copiar nada.
- Si hay una versión cercana de la misma serie, prueba primero sus direcciones con unas pocas acciones.
- Pide **el ratón** en cada paso de fader, EQ, TRIM y COLOR.
- Calibra **todos los decks a la vez** (fader, EQ, TRIM, COLOR): primero pide poner todos los mandos en posiciones al azar; después todos arriba, todos abajo, 2-3 pasos en los que cada deck tiene su propio patrón y todos al centro. Unos 6 pasos para 4 decks.
- Si el dato está dentro de un objeto con vtable, lo guarda **por objeto** (con `vtable_match` si hay un objeto por deck) y deduce los demás decks cambiando solo el número de deck.
- Si otra versión guardó ese dato por objeto, **para el rastreo** en cuanto aparece una dirección con la misma forma.
- Descarta los valores de pantalla (rangos simétricos) y prefiere los de 0 a 1.
- Al acabar, **comprueba todos los decks**: un movimiento por deck (el primero con la controladora) y avisa si se mueve otro con él.
- Solo pide «Comprobar tras reiniciar» para lo que va por cadena de punteros.
