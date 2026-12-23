// Modo micrófono: ver mic_core.h.
#include "mic_core.h"

#include <math.h>
#include <string.h>

namespace rl {

namespace {
constexpr float PRIOR_BPM = 140.0f, PRIOR_WIDTH = 0.6f;   // preferencia de tempo (octavas)
constexpr float MIN_CONF = 0.15f;                          // confianza mínima de un tempo
constexpr float SILENT_RMS = 0.004f;                       // ~8 cuentas del ADC de 12 bits
constexpr int DROP_BEATS = 32;                             // lo que dura el «drop» tras volver los graves
// Un minidrop no apaga las luces (pedido del usuario, 23 dic 2026: «mínimo más de 8 beats sin sonido para
// apagarlos, si no seguimos al ritmo»). 9 = un hueco de 8 beats justos y uno de margen. Vale también para los
// graves (breakdown); sin tempo claro pero con música, el doble: con bombo a veces se ve poco claro 6 s.
constexpr float HOLD_BEATS = 9.0f;
constexpr float WEAK_BEATS = 16.0f;
constexpr float HOLD_FRAMES_NO_TEMPO = 300;                // sin tempo todavía: 3 s
constexpr uint32_t DROP_LOW_FRAMES = 200;                  // 2 s sin graves y vuelven = drop
constexpr float QUIET_RATIO = 0.04f;                       // por debajo del 4 % de lo más alto reciente = sin canción

RGB hsvColor(float h, float s, float v) {
  h -= floorf(h);
  int i = (int)(h * 6);
  float f = h * 6 - i, p = v * (1 - s), q = v * (1 - f * s), t = v * (1 - (1 - f) * s), r, g, b;
  switch (i % 6) {
    case 0: r = v, g = t, b = p; break;
    case 1: r = q, g = v, b = p; break;
    case 2: r = p, g = v, b = t; break;
    case 3: r = p, g = q, b = v; break;
    case 4: r = t, g = p, b = v; break;
    default: r = v, g = p, b = q; break;
  }
  return RGB{(uint8_t)(r * 255 + 0.5f), (uint8_t)(g * 255 + 0.5f), (uint8_t)(b * 255 + 0.5f)};
}
}  // namespace

void MicAnalyzer::reset() { *this = MicAnalyzer(); }

void MicAnalyzer::addSamples(const uint16_t* s, int n, float sampleRate) {
  for (int i = 0; i < n; ++i) addSample(((int)(s[i] & 0x0FFF) - 2048) / 2048.0f, sampleRate);
}

void MicAnalyzer::addSample(float x, float fs) {
  if (fs < 1000) fs = 1000;
  if (fabsf(fs - fsK_) > fsK_ * 0.01f) {
    fsK_ = fs;
    k_ = 1.0f - expf(-2.0f * 3.14159265f * 150.0f / fs);
  }
  dc_ += (x - dc_) * 0.001f;
  float y = x - dc_;
  l1_ += (y - l1_) * k_;
  l2_ += (l1_ - l2_) * k_;
  sb_ += l2_ * l2_;
  sa_ += y * y;
  ++n_;
  if (n_ >= (int)(fs * FRAME_MS / 1000)) {
    frame(sqrtf(sb_ / n_), sqrtf(sa_ / n_));
    sb_ = sa_ = 0;
    n_ = 0;
  }
}

void MicAnalyzer::frame(float bass, float all) {
  rms_ = all;
  // El MAX9814 sube la ganancia solo: el silencio de la sala no llega a SILENT_RMS. Se compara con
  // lo más alto de los últimos minutos.
  lvl_ += (all - lvl_) * 0.05f;
  peak_ = lvl_ > peak_ ? lvl_ : peak_ * 0.99995f;
  quietFrames_ = (lvl_ < QUIET_RATIO * peak_ || all < SILENT_RMS) ? quietFrames_ + 1 : 0;
  float decayed = ref_ * 0.9995f;
  ref_ = bass > decayed ? bass : decayed;
  if (ref_ < 1e-4f) ref_ = 1e-4f;
  float c = log1pf(50.0f * bass / ref_) / logf(51.0f);
  float od = c - cprev_;
  cprev_ = c;
  odf_[t_ % NODF] = od > 0 ? od : 0;
  ++t_;
  slow_ += (c - slow_) * 0.01f;
  fast_ += (c - fast_) * 0.02f;
  long_ += (c - long_) * 0.0005f;
  if (t_ % 50 == 0 && t_ >= 400) tempo();
  if (nextBeat_ >= 0 && (float)t_ >= nextBeat_) {
    ++beats_;
    lastBeatFrame_ = t_;
    nextBeat_ += period_;
  }
  // Secciones: graves por debajo de la mitad de lo normal más de HOLD_BEATS = breakdown; vuelven tras 2 s = drop.
  // La vuelta se mira con la media rápida, para reaccionar en ~1 beat.
  if (lowSince_ < 0) {
    if (slow_ < 0.5f * long_) lowSince_ = (int32_t)t_;
  } else if (fast_ > 0.7f * long_) {
    if (t_ - (uint32_t)lowSince_ > DROP_LOW_FRAMES) {
      ++drops_;
      lastDropFrame_ = t_;
    }
    lowSince_ = -1;
    weakFrames_ = 0;
    if (slow_ < 0.8f * long_) slow_ = 0.8f * long_;   // la lenta aún viene del hueco: que no lo repita
  }
}

float MicAnalyzer::holdFrames() const {
  return period_ > 0 ? HOLD_BEATS * period_ : HOLD_FRAMES_NO_TEMPO;
}

void MicAnalyzer::tempo() {
  // En un hueco no hay bombo que medir: el reloj de beats sigue solo, sin moverse de sitio.
  if (period_ > 0 && (quietFrames_ > 0 || lowSince_ >= 0)) return;
  int n = t_ < (uint32_t)NODF ? (int)t_ : NODF;
  for (int i = 0; i < n; ++i) {   // suavizado [¼ ½ ¼]; o_[0] = la más reciente
    float a = i > 0 ? hist(i - 1) : 0, b = hist(i), c = i + 1 < n ? hist(i + 1) : 0;
    o_[i] = 0.25f * a + 0.5f * b + 0.25f * c;
  }
  float mean = 0;
  for (int i = 0; i < n; ++i) mean += o_[i];
  mean /= n;
  for (int i = 0; i < n; ++i) o_[i] -= mean;
  const int K = 3 * LMAX + 3;
  for (int L = 0; L < K; ++L) {
    float s = 0;
    for (int i = 0; i + L < n; ++i) s += o_[i] * o_[i + L];
    ac_[L] = s;
  }
  auto aci = [&](float x) {
    int i = (int)x;
    float f = x - i;
    return ac_[i] * (1 - f) + ac_[i + 1] * f;
  };
  float best = -1e30f, L = 0;
  for (float x = LMIN; x <= LMAX; x += 0.25f) {
    float lb = log2f(6000.0f / x / PRIOR_BPM) / PRIOR_WIDTH;
    float s = (aci(x) + 0.5f * aci(2 * x) + 0.33f * aci(3 * x)) * expf(-0.5f * lb * lb);
    if (s > best) best = s, L = x;
  }
  conf_ = ac_[0] > 0 ? aci(L) / ac_[0] : 0;
  weakFrames_ = conf_ < MIN_CONF ? weakFrames_ + 50 : 0;
  if (conf_ < MIN_CONF) {
    candN_ = 0;
    return;
  }
  if (period_ > 0 && fabsf(L - period_) / period_ > 0.04f) {   // otro tempo: 3 veces seguidas
    if (cand_ > 0 && fabsf(L - cand_) / cand_ < 0.03f) {
      ++candN_;
    } else {
      cand_ = L;
      candN_ = 1;
    }
    if (candN_ < 3) return;
  }
  // Fase: dónde caen mejor 8 beats hacia atrás.
  float bestP = -1;
  int bp = 0;
  for (int ph = 0; ph < (int)L; ++ph) {
    float s = 0;
    for (int k = 0; k < 8; ++k) {
      float at = ph + k * L;
      if (at < n) s += hist((int)(at + 0.5f) < n ? (int)(at + 0.5f) : n - 1);
    }
    if (s > bestP) bestP = s, bp = ph;
  }
  float last = (float)t_ - 1 - bp;
  float nb = last + L * ceilf(((float)t_ - last) / L + 1e-6f);
  if (nextBeat_ < 0 || fabsf(L - period_) / L > 0.04f) {
    period_ = L;
    nextBeat_ = nb;
  } else {
    period_ += (L - period_) * 0.3f;
    float err = nb - nextBeat_;
    if (err > L / 2) err -= L;
    if (err < -L / 2) err += L;
    nextBeat_ += 0.3f * err;
  }
}

MicAnalyzer::Section MicAnalyzer::section() const {
  const float hold = holdFrames();
  if (quietFrames_ > hold || t_ < 100) return Section::Silent;
  if (period_ <= 0) return Section::NoBeat;
  if (drops_ && (float)(t_ - lastDropFrame_) < DROP_BEATS * period_) return Section::Drop;
  if (lowSince_ >= 0 && (float)(t_ - (uint32_t)lowSince_) > hold) return Section::Breakdown;
  if (weakFrames_ > WEAK_BEATS * period_) return Section::NoBeat;   // canción lenta / sin bombo claro
  return Section::Groove;
}

// ---------------------------------------------------------------------------------------------
RGB MicShow::color(float shift, float value) const { return hsvColor(hue_ + shift, 1.0f, value); }

int MicShow::base(const MicAnalyzer& m, Command* out, int max) {
  if (max < 1) return 0;
  Command& c = out[0];
  c = Command();
  float bpm = m.bpm() > 1 ? m.bpm() : 120.0f;
  c.bpm = bpm;
  c.phase = 0;                     // se manda justo en el beat
  c.hasColor = c.hasColor2 = true;
  c.color = color(0);
  c.color2 = color(0.5f);
  switch (section_) {
    // Sin canción, lenta o sin graves: nada que parpadee (pedido del usuario, 21 dic 2026: «sigue
    // parpadeando y la canción no está parpadeando»).
    case MicAnalyzer::Section::Silent:     // sin música: se apaga (con el fundido de siempre)
      c.fx = Fx::Off;
      c.phase = -1;
      break;
    case MicAnalyzer::Section::NoBeat:     // suena algo sin ritmo claro: respira tenue y despacio
      c.fx = Fx::Breathe;
      c.color = color(0, 0.3f);
      c.periodMs = 8000;
      c.phase = -1;
      break;
    case MicAnalyzer::Section::Breakdown:  // sin graves: ola muy lenta y tenue, sin destellos
      c.fx = Fx::Wave;
      c.color = color(0, 0.5f);
      c.color2 = color(0.5f, 0.15f);
      c.beats = 16;
      c.floor = 0.1f;
      c.phase = -1;
      break;
    case MicAnalyzer::Section::Drop:       // vuelven los graves: latido fuerte
      c.fx = Fx::Pulse;
      c.color = color(0.08f);
      c.floor = 0;
      c.punch = 1;
      break;
    case MicAnalyzer::Section::Groove:
    default:                               // con bombo: se va variando cada 64 beats
      switch (variant_ % 3) {
        case 0: c.fx = Fx::Alternate; c.floor = 0; break;
        case 1: c.fx = Fx::Wave; c.beats = 2; c.floor = 0; break;
        default: c.fx = Fx::Pulse; c.stripsPct = 50; c.floor = 0; break;
      }
      break;
  }
  return 1;
}

int MicShow::update(const MicAnalyzer& m, uint32_t /*nowMs*/, Command* out, int max) {
  int n = 0;
  MicAnalyzer::Section sec = m.section();
  if (!started_) {
    started_ = true;
    pendingBase_ = true;
    lastBeats_ = m.beats();
    lastDrops_ = m.drops();
    section_ = sec;
    sectionBeat_ = m.beats();
  }
  bool newBeat = m.beats() != lastBeats_;
  lastBeats_ = m.beats();
  if (m.drops() != lastDrops_) {           // drop: destello blanco al momento y otro color
    lastDrops_ = m.drops();
    hue_ += 0.25f;
    if (n < max) {
      Command& f = out[n++];
      f = Command();
      f.fx = Fx::Flash;
      f.hasColor = true;
      f.color = RGB{255, 255, 255};
      f.durMs = 300;
      f.boost = 100;
    }
    pendingBase_ = true;
  }
  if (sec != section_) {
    section_ = sec;
    sectionBeat_ = m.beats();
    pendingBase_ = true;
  }
  if (newBeat && section_ == MicAnalyzer::Section::Groove && m.beats() - sectionBeat_ >= 64) {
    sectionBeat_ = m.beats();
    ++variant_;
    hue_ += 0.08f;
    pendingBase_ = true;
  }
  bool rhythmic = section_ == MicAnalyzer::Section::Groove || section_ == MicAnalyzer::Section::Drop;
  if (pendingBase_ && (!rhythmic || newBeat)) {
    n += base(m, out + n, max - n);
    pendingBase_ = false;
  } else if (newBeat && rhythmic && m.beats() % 4 == 0 && n < max) {   // cada compás, re-alinear
    Command& s = out[n++];
    s = Command();
    s.fx = Fx::Sync;
    s.bpm = m.bpm();
    s.phase = 0;
  }
  return n;
}

}  // namespace rl
