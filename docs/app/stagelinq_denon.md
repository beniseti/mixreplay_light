# Mixlight con equipos Denon DJ: StageLinQ

Estudio del 25 de diciembre de 2026. **Nada está programado ni probado con equipos nuestros**: sale de programas de
otros (enlaces al final). Denon no publica el protocolo ni hemos encontrado un kit oficial para programadores. El
equivalente de Pioneer está en [pro_dj_link.md](pro_dj_link.md).

## En resumen

- Los Prime y los SC5000/SC6000 dicen por cable de red el tema de cada deck, si suena, el tempo y la posición.
- **También dicen dónde están los faders de canal y el crossfader**, que con Pioneer no se transmiten. La regla de
  siempre («manda el fader más alto») valdría tal cual.
- Los EQ no salen en las listas de datos que hemos visto. Solo se usan para desempatar con los faders iguales.
- **No hay un Rekordbox de por medio**: Engine DJ de ordenador prepara la biblioteca, no pincha. Mixlight hablaría con
  los equipos.
- **Aquí sí falta el análisis.** De la biblioteca del equipo salen la rejilla y una forma de onda con poco detalle, y
  no hemos encontrado que lleve frases. Habría que analizar el audio, como ya hace la app con Serato y Mixxx.

## Comparación

| Dato | Denon (StageLinQ) | Pioneer (Pro DJ Link) |
|---|---|---|
| Tema de cada deck | Sí | Sí |
| Posición | Sí, en beats con decimales | CDJ-3000, exacta; los demás, por beats |
| Fader de canal y crossfader | **Sí** | No; solo si el canal se oye |
| EQ | No visto | No |
| Rejilla de beats | Sí, en la biblioteca del equipo | Sí, en el USB |
| Frases y forma de onda detallada | No vistas | Sí, en el USB |

## Equipos

- Probados por otros: Prime 4, Prime 4+ (firmware 5.0.4), Prime 2, Prime Go, SC5000, SC6000 y mesa X1850.
- Solo por cable, y con el equipo en modo autónomo: no cuando hace de controladora de Serato o VirtualDJ. Con Serato,
  Mixlight ya tiene su propia vía.
- **SC6000 con una mesa de otra marca** (Xone:92, Xone:96…): los faders los da la mesa Denon, así que sin ella no llegarían.

## Cómo encajaría en la app

- Un programa de DJ más en `dj/`, con tema, posición y fader: `requirements.py` lo daría por bueno sin cambios.
- El archivo de audio se puede pedir al equipo por la red (servicio de archivos) o leer del USB. Entonces se analiza con
  `library/audio_analysis.py` y la rejilla de Engine. Hay que medir cuánto tarda en llegar un tema: hasta entonces,
  efecto básico.
- Los temas de streaming no tendrían análisis.
- Hay código con licencia MIT (Go, TypeScript y Python) que se puede consultar.

## Por comprobar con un equipo

1. Que los faders llegan con la rapidez suficiente, y que un canal con otra entrada no confunde.
2. La precisión de la posición, sobre todo con saltos, loops y scratch.
3. Si se puede bajar el audio mientras se pincha sin molestar al equipo.

## Fuentes

- [StageLinq](https://github.com/chrisle/StageLinq) (TypeScript, MIT) y [go-stagelinq](https://github.com/icedream/go-stagelinq) (Go, MIT): datos, faders y archivos.
- [LJ-Link](https://github.com/skyplayser/LJ-Link): Prime 4+ con faders de verdad; confirma que Pioneer no los transmite.
- [SoundSwitch con SC6000 y X1850](https://support.soundswitch.com/en/support/solutions/articles/69000847407-soundswitch-x-sc6000-m-sc5000-m-x1850).
