// Modo micrófono (decisión del usuario, 20 diciembre 2026: módulo MAX9814 en la placa; sin posición del
// programa de DJ —acceso limitado— las luces siguen la música que oye la placa).
// Sin dependencias de Arduino: se prueba también en el PC. Mismo algoritmo que el prototipo con el que se
// afinó con temas reales (techno de 133 a 160 BPM):
//  - graves (paso bajo de 150 Hz, 2.º orden) → energía cada 10 ms, comprimida con control de ganancia propio;
//  - función de ataques (lo que sube la energía de graves de un fotograma al siguiente);
//  - tempo por autocorrelación de los últimos 5 s (80-180 BPM, periodos fraccionarios, armónicos ×2 y ×3,
//    preferencia alrededor de 140 BPM); un tempo nuevo tiene que repetirse 3 veces seguidas con confianza
//    (en los breakdowns, sin bombo, se mantiene el anterior);
//  - fase con un peine sobre los ataques; un reloj de beats que se corrige poco a poco;
//  - secciones: breakdown (sin graves) y silencio, solo cuando duran más de 8 beats, y sin ritmo, más de 16 (un
//    minidrop no apaga las luces: el reloj de beats sigue), y drop (vuelven los graves tras 2 s o más).
#pragma once
#include <stdint.h>

#include "lights_core.h"

namespace rl {

class MicAnalyzer {
 public:
  static constexpr int FRAME_MS = 10;
  static constexpr int NODF = 512;          // 5,12 s de ataques
  static constexpr int LMIN = 33, LMAX = 75;  // periodos en fotogramas (180..80 BPM)

  enum class Section : uint8_t { Silent, NoBeat, Breakdown, Groove, Drop };

  void reset();
  // Muestras del ADC (0..4095, con la continua del MAX9814 en medio) y la frecuencia de muestreo medida.
  void addSamples(const uint16_t* s, int n, float sampleRate);
  // También con muestras ya centradas en -1..1 (pruebas).
  void addSample(float x, float sampleRate);

  float bpm() const { return period_ > 0 ? 6000.0f / period_ : 0.0f; }
  uint32_t beats() const { return beats_; }      // beats contados desde reset (sube con cada beat)
  uint32_t drops() const { return drops_; }
  Section section() const;
  float confidence() const { return conf_; }
  float level() const { return slow_; }          // energía de graves reciente (0..1)
  float rms() const { return rms_; }             // nivel de la señal (0..1 del fondo de escala)
  uint32_t frames() const { return t_; }

 private:
  void frame(float bass, float all);
  void tempo();
  float holdFrames() const;                  // lo que aguanta al ritmo sin sonido o sin graves
  float hist(int back) const { return odf_[(t_ - 1 - (uint32_t)back) % NODF]; }   // back < t_

  float dc_ = 0, l1_ = 0, l2_ = 0, sb_ = 0, sa_ = 0, acc_ = 0;
  int n_ = 0;
  float ref_ = 1e-4f, cprev_ = 0, slow_ = 0, fast_ = 0, long_ = 0, rms_ = 0;
  float odf_[NODF] = {};
  float o_[NODF] = {};                       // copia de trabajo para el tempo
  float ac_[3 * LMAX + 3] = {};
  float fsK_ = 0, k_ = 0;                    // frecuencia de muestreo con la que se calculó k_
  uint32_t t_ = 0;
  float period_ = 0, nextBeat_ = -1, cand_ = 0;
  int candN_ = 0;
  float conf_ = 0;
  uint32_t beats_ = 0, drops_ = 0;
  int32_t lowSince_ = -1;
  // Volumen (pedido del usuario, 21 dic 2026: apagar y bajar la luz cuando no hay canción o es lenta)
  float lvl_ = 0, peak_ = 0;                 // nivel de toda la señal (~0,2 s) y el más alto reciente (~2 min)
  uint32_t quietFrames_ = 0, weakFrames_ = 0;
  uint32_t lastDropFrame_ = 0, lastBeatFrame_ = 0;
};

// Convierte lo que oye el micrófono en comandos del motor de efectos (los mismos que manda la app).
class MicShow {
 public:
  // Llamar a menudo (cada fotograma). Escribe en out hasta max comandos y devuelve cuántos.
  int update(const MicAnalyzer& m, uint32_t nowMs, Command* out, int max);
  void restart() { started_ = false; }

 private:
  RGB color(float shift, float value = 1.0f) const;
  int base(const MicAnalyzer& m, Command* out, int max);

  bool started_ = false;
  MicAnalyzer::Section section_ = MicAnalyzer::Section::Silent;
  uint32_t lastBeats_ = 0, lastDrops_ = 0, sectionBeat_ = 0, variant_ = 0;
  float hue_ = 0.55f;
  bool pendingBase_ = true;
};

}  // namespace rl
