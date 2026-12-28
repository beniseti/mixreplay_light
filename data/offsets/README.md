# Offsets por versión

Un archivo JSON por versión exacta de Rekordbox: `<versión>.json` (p. ej. `7.3.0.json`). Los de Serato DJ van en `serato/`,
con la versión que da su ejecutable (`5.2.0.646.json`). Mixxx y VirtualDJ no necesitan tabla.

La app lee la versión del ejecutable al conectar y busca la tabla en este orden: archivo propio, descarga del servidor
(que la copia de esta carpeta en GitHub) y firmas. Si no hay, **de prueba**, busca los controles de Rekordbox por su nombre,
también con tablas de otra serie, y por último usa las direcciones de la versión más cercana de la misma serie (7.3.12 usa
7.3.2, nunca una 7.2). En los dos casos se comprueba cada dato y el que da valores imposibles se desactiva. Si nada de eso
vale, funciona en **modo limitado**: biblioteca y sesiones, sin detección en vivo.

Con Serato DJ se buscan los controles por su nombre y la tabla de `serato/` queda de reserva.

- Formato: ver la documentación de `src/rkbx_practice/memory/offsets.py` y la plantilla `_example.json` (los archivos que
  empiezan por `_` se ignoran).
- Generación: en la ventana, **Opciones → Calibrar o probar el programa de DJ…**; en la línea de órdenes, `python -m tools.offset_detect`
  (Rekordbox) o `python -m rkbx_practice dj calibrate` (Serato). Guía: `docs/app/calibrar_rekordbox.md`.
- Campos por deck: `track_path` (o `track_id`), `bpm`, `position`, `fader`, `eq_low` y, opcionales, `eq_mid`, `eq_high`,
  `gain` (TRIM), `color_fx`, `fx_on` (Beat FX en ese canal) e `is_master`.
- Campos globales, todos opcionales: `crossfader`, `master_deck`, `color_fx_type` y los de Beat FX (`beat_fx_on`,
  `beat_fx_type`, `beat_fx_beat`, `beat_fx_level`, `beat_fx_channel`).
- Cada campo es una cadena de punteros desde el módulo o, si lleva `vtable` (y `vtable_match`), una posición dentro de un
  objeto. Lo segundo aguanta mejor los reinicios.
- `controls` (opcional): la lista de controles por nombre (tono que suena, SYNC, cascos, hot cues…). Forma del objeto y qué
  se saca de ella: `docs/app/controles_rekordbox.md`.
- `signatures.json` (no es una tabla de versión): firmas de código para encontrar las globales en otras versiones 7.x
  (`--make-signatures` / `--test-signatures`; formato en `src/rkbx_practice/memory/signatures.py`).
- `*.candidates.json`: direcciones que salieron en una calibración, para «Comprobar tras reiniciar». Ni el instalador ni el
  servidor las usan.

| Tabla | Qué lee |
|---|---|
| 7.3.0 | 4 decks completos, con TRIM, COLOR y la lista de controles |
| 7.2.3 | 2 decks: tema, BPM, posición, fader y EQ. Los faders son los de la controladora |
| 7.2.14 | Incompleta: al deck 2 le faltan la posición y el fader |
| serato/5.2.0.646 | 4 decks: posición, BPM y fader. Sin EQ ni TRIM (el tema sale del historial de Serato) |
