// Pruebas del núcleo de efectos en el PC (sin placa):
//   g++ -std=c++17 -O2 -I rkbx_lights/include rkbx_lights/src/lights_core.cpp rkbx_lights/src/mic_core.cpp test_host/test_core.cpp -o /tmp/t && /tmp/t
#include <math.h>
#include <stdio.h>
#include <stdlib.h>

#include "lights_core.h"
#include "mic_core.h"

using namespace rl;

static int failures = 0;
#define CHECK(cond)                                                    \
  do {                                                                 \
    if (!(cond)) {                                                     \
      printf("FALLO %s:%d: %s\n", __FILE__, __LINE__, #cond);          \
      ++failures;                                                      \
    }                                                                  \
  } while (0)

static int lum(RGB c) { return c.r + c.g + c.b; }

// Señal de prueba del micrófono: bombo (55 Hz que se apaga) en cada beat y charles a contratiempo.
static uint32_t rnd = 1;
static float noise() {
  rnd = rnd * 1664525u + 1013904223u;
  return ((rnd >> 8) / 8388608.0f) - 1.0f;
}
static float micSignal(float t, float bpm, bool kick, bool hat) {
  float bt = 60.0f / bpm, ph = fmodf(t, bt), x = 0;
  if (kick && ph < 0.15f) x += 0.8f * expf(-ph * 25) * sinf(2 * 3.14159265f * 55 * ph);
  float hp = fmodf(t + bt / 2, bt);
  if (hat && hp < 0.03f) x += 0.2f * noise() * expf(-hp * 150);
  return x + 0.01f * noise();
}

int main() {
  // --- colores y efectos
  RGB c;
  CHECK(parseColor("rojo", c) && c.r == 255 && c.g == 0);
  CHECK(parseColor("Blue", c) && c.b == 255);
  CHECK(parseColor("#12ab34", c) && c.r == 0x12 && c.g == 0xab && c.b == 0x34);
  CHECK(!parseColor("noexiste", c));
  CHECK(parseFx("chase") == Fx::Chase && parseFx("SYNC") == Fx::Sync && parseFx("xyz") == Fx::Unknown);

  // --- zonas 3×3
  CHECK(parseZones("all", 3, 3) == 0x1FF);
  CHECK(parseZones("impares", 3, 3) == 0b101010101);
  CHECK(parseZones("even", 3, 3) == 0b010101010);
  CHECK(parseZones("strip:2", 3, 3) == 0b000111000);
  CHECK(parseZones("seccion:3", 3, 3) == 0b100100100);
  CHECK(parseZones("1,5,9,12", 3, 3) == 0b100010001);
  int list[] = {2, 8};
  CHECK(zonesFromList(list, 2, 3, 3) == 0b010000010);

  // --- motor
  Engine e;
  e.begin(3, 3, 30);                        // 30 píxeles por tira = 3 secciones de 10
  RGB s0[30], s1[30], s2[30];
  RGB* out[3] = {s0, s1, s2};

  Command cmd;
  cmd.fx = Fx::Color;
  cmd.hasColor = parseColor("azul", cmd.color);
  cmd.zoneMask = parseZones("odd", 3, 3);
  e.apply(cmd, 1000);
  e.render(1200, out);                      // tras el fundido de 150 ms
  CHECK(s0[0].b == 255 && s0[10].b == 0 && s0[20].b == 255);   // zonas 1 y 3 azules, 2 apagada

  // flash temporal sobre el fondo, y vuelve al fondo al acabar
  Command fl;
  fl.fx = Fx::Flash;
  fl.hasColor = parseColor("blanco", fl.color);
  fl.durMs = 200;
  e.apply(fl, 2000);
  e.render(2010, out);
  CHECK(lum(s0[10]) > 600);                 // zona 2 casi blanca
  CHECK(e.hasOverlay(1, 2100) && !e.hasOverlay(1, 2300));
  e.render(2300, out);
  CHECK(lum(s0[10]) == 0 && s0[0].b == 255);

  // pulse alineado con `phase`: en phase 0 el golpe es máximo; medio beat después, mínimo
  Command pu;
  pu.fx = Fx::Pulse;
  pu.hasColor = parseColor("rojo", pu.color);
  pu.bpm = 120;      // 500 ms por beat
  pu.phase = 0.0f;
  e.apply(pu, 10000);
  e.render(10500, out);
  int peak = s0[0].r;
  e.render(10750, out);
  int mid = s0[0].r;
  CHECK(peak > 240 && mid < 120);
  // con phase 0.5 el golpe máximo cae 250 ms después
  pu.phase = 0.5f;
  e.apply(pu, 20000);
  e.render(20400, out);
  int a = s0[0].r;
  e.render(20250, out);
  int b = s0[0].r;
  CHECK(b > a);                             // a los 250 ms empieza un beat nuevo

  // sync: cambia el BPM sin cambiar el efecto
  Command sy;
  sy.fx = Fx::Sync;
  sy.bpm = 130;
  sy.phase = 0;
  e.apply(sy, 21000);
  CHECK(e.baseMode(0) == Engine::Mode::Pulse && e.lastSyncBpm() > 129);

  // chase: en cada paso solo una zona encendida
  Command ch;
  ch.fx = Fx::Chase;
  ch.hasColor = parseColor("naranja", ch.color);
  ch.bpm = 120;
  ch.beats = 1;
  e.apply(ch, 30000);
  e.render(30200, out);
  int litZones = 0;
  RGB* all[3] = {s0, s1, s2};
  for (int z = 0; z < 9; ++z) {
    RGB px = all[z / 3][(z % 3) * 10];
    if (lum(px) > 200) ++litZones;
  }
  CHECK(litZones == 1);
  int darkZones = 0;                        // sin `floor`, las demás zonas quedan apagadas del todo
  for (int z = 0; z < 9; ++z)
    if (lum(all[z / 3][(z % 3) * 10]) == 0) ++darkZones;
  CHECK(darkZones == 8);

  // alternate: pares e impares opuestos
  Command al;
  al.fx = Fx::Alternate;
  al.hasColor = parseColor("rojo", al.color);
  al.hasColor2 = parseColor("azul", al.color2);
  al.bpm = 120;
  al.phase = 0;
  e.apply(al, 40000);
  e.render(40200, out);                     // primer beat: zonas pares encendidas, impares apagadas
  CHECK(s0[10].r > 100 && lum(s0[0]) == 0);
  e.render(40700, out);                     // siguiente beat: se intercambian
  CHECK(s0[0].r > 100 && lum(s0[10]) == 0);
  al.floor = 0.3f;                          // con `floor`, la parte que no toca se ve con color2
  e.apply(al, 41000);
  e.render(41200, out);
  CHECK(s0[0].b > 20 || s0[10].b > 20);

  // wave y twinkle: se mueven (dos instantes distintos dan colores distintos)
  Command wv;
  wv.fx = Fx::Wave;
  wv.hasColor = parseColor("azul", wv.color);
  wv.hasColor2 = parseColor("morado", wv.color2);
  wv.bpm = 128;
  wv.beats = 4;
  e.apply(wv, 50000);
  e.render(50300, out);
  RGB w1 = s1[5];
  e.render(50900, out);
  CHECK(lum(w1) != lum(s1[5]));

  Command tw;
  tw.fx = Fx::Twinkle;
  tw.hasColor = parseColor("blanco", tw.color);
  tw.density = 0.3f;
  tw.bpm = 128;
  e.apply(tw, 60000);
  e.render(60300, out);
  int bright = 0;
  for (int i = 0; i < 30; ++i) bright += lum(s0[i]) > 300;
  CHECK(bright > 0 && bright < 30);

  // build: al final, más LEDs encendidos que al principio
  Command bu;
  bu.fx = Fx::Build;
  bu.hasColor = parseColor("blanco", bu.color);
  bu.durMs = 4000;
  e.apply(bu, 70000);
  auto litCount = [&](uint32_t t) {
    e.render(t, out);
    int n = 0;
    for (int i = 0; i < 10; ++i) n += lum(s0[i]) > 100;
    return n;
  };
  CHECK(litCount(70100) < litCount(73900) || litCount(73900) > 0);

  // efecto desconocido: no rompe nada
  Command un;
  un.fx = parseFx("confeti");
  e.apply(un, 80000);
  e.render(80100, out);
  CHECK(e.commandsApplied() > 10);

  // --- tiras con píxeles que no se reparten exactos (WS2811 12 V, 70 cm ≈ 14 píxeles): 4 + 5 + 5
  Engine u;
  u.begin(3, 3, 14);
  RGB u0[14], u1[14], u2[14];
  RGB* uout[3] = {u0, u1, u2};
  Command oc;
  oc.fx = Fx::Color;
  oc.hasColor = parseColor("azul", oc.color);
  oc.zoneMask = parseZones("odd", 3, 3);
  u.apply(oc, 1000);
  u.render(1200, uout);
  CHECK(u0[3].b == 255 && u0[4].b == 0 && u0[8].b == 0 && u0[9].b == 255 && u0[13].b == 255);
  CHECK(u1[0].b == 0 && u1[4].b == 255 && u1[9].b == 0);   // tira 2: zonas 4 (no), 5 (sí), 6 (no)

  // --- prebuild: las luces se encienden al azar (a mitad de duración, más o menos la mitad)
  Engine pb;
  pb.begin(3, 3, 30);
  RGB q0[30], q1[30], q2[30];
  RGB* qout[3] = {q0, q1, q2};
  Command off;
  off.fx = Fx::Off;
  off.zoneMask = parseZones("all", 3, 3);
  pb.apply(off, 0);
  Command pre;
  pre.fx = parseFx("prebuild");
  pre.hasColor = parseColor("rojo", pre.color);
  pre.durMs = 10000;
  pre.zoneMask = parseZones("all", 3, 3);
  pb.apply(pre, 1000);
  pb.render(6000, qout);                     // p = 0,5
  CHECK(pre.fx == Fx::Prebuild);
  int litHalf = 0;
  for (RGB* s : qout)
    for (int i = 0; i < 30; ++i) litHalf += s[i].r > 0;
  CHECK(litHalf > 25 && litHalf < 70);       // ~la mitad de 90, repartidas al azar
  pb.render(10900, qout);                    // casi al final: todas
  int litEnd = 0;
  for (RGB* s : qout)
    for (int i = 0; i < 30; ++i) litEnd += s[i].r > 150;
  CHECK(litEnd == 90);

  // --- montaje libre: cada tira con sus píxeles y segmentos (se cambia en marcha con "layout")
  StripLayout lay[4] = {{10, 2, 0}, {20, 4, 0}, {6, 3, 0}, {8, 1, 0}};
  CHECK(parseZones("strip:2", lay, 4) == 0b0000111100u);          // zonas 3-6
  CHECK(parseZones("section:3", lay, 4) == ((1ull << 4) | (1ull << 8)));   // zona 5 (tira 2) y 9 (tira 3)
  CHECK(parseZones("all", lay, 4) == 0x3FFu);
  Engine lv;
  lv.begin(3, 3, 30);
  Command lc;
  lc.fx = parseFx("layout");
  lc.layoutCount = 4;
  for (int i = 0; i < 4; ++i) lc.layout[i] = lay[i];
  lv.apply(lc, 0);
  CHECK(lv.zoneCount() == 10 && lv.stripCount() == 4);
  RGB m0[10], m1[20], m2[6], m3[8];
  RGB* wout[4] = {m0, m1, m2, m3};
  Command zc;
  zc.fx = Fx::Color;
  zc.hasColor = parseColor("rojo", zc.color);
  zc.zoneMask = parseZones("strip:2", lv.layout(), lv.stripCount());
  lv.apply(zc, 100);
  lv.render(1000, wout);
  CHECK(m1[0].r == 255 && m1[19].r == 255 && m0[0].r == 0 && m3[7].r == 0);
  // límites: como mucho 8 partes por tira
  StripLayout big[8] = {{300, 8, 0}, {300, 8, 0}, {300, 8, 0}, {300, 8, 0}, {300, 8, 0}, {300, 8, 0}, {300, 8, 0}, {300, 9, 0}};
  CHECK(sanitizeLayout(big, 8) == 8 && big[7].segments == 8);
  Command idc;
  idc.fx = parseFx("identificar");
  lv.apply(idc, 2000);
  lv.render(2100, wout);
  CHECK(idc.fx == Fx::Identify && m0[0].r == 255 && m0[0].g == 255 && m0[0].b == 255);

  // --- intensidad máxima (curva cuadrática: más detalle en valores bajos)
  CHECK(parseFx("brightness") == Fx::Brightness && parseFx("brillo") == Fx::Brightness);
  CHECK(brightnessFromPercent(100) == 255 && brightnessFromPercent(0) == 0);
  CHECK(brightnessFromPercent(50) == 64 && brightnessFromPercent(10) == 3 && brightnessFromPercent(1) == 1);
  Command bc;
  bc.fx = Fx::Brightness;
  bc.level = 30;
  uint32_t before = lv.commandsApplied();
  lv.apply(bc, 3000);                       // el motor no cambia ninguna zona
  CHECK(lv.commandsApplied() == before + 1);

  // --- destellos por encima de la intensidad general (flash, strobe, golpe del drop)
  {
    Engine fe;
    StripLayout one[1] = {{4, 1, 0}};
    fe.setLayout(one, 1);
    RGB fb[4];
    RGB* fo[1] = {fb};
    Command col;
    col.fx = Fx::Color;
    col.color = RGB{255, 255, 255};
    col.hasColor = true;
    fe.apply(col, 0);
    fe.setBrightness(brightnessFromPercent(50), brightnessFromPercent(100));
    fe.render(5000, fo);
    CHECK(fb[0].r == 64);                                // fondo a la intensidad general
    Command fl;
    fl.fx = Fx::Flash;
    fl.color = RGB{255, 0, 0};
    fl.hasColor = true;
    fl.durMs = 1000;
    fe.apply(fl, 6000);
    fe.render(6000, fo);
    CHECK(fb[0].r == 255 && fb[0].g == 0);              // el destello sale al 100 %
    fl.boost = 70;                                       // intensidad propia de este destello
    fe.apply(fl, 7000);
    fe.render(7000, fo);
    CHECK(fb[0].r == brightnessFromPercent(70));
    fl.boost = 10;                                       // nunca por debajo de la general
    fe.apply(fl, 8000);
    fe.render(8000, fo);
    CHECK(fb[0].r == 64);
    Command sb;
    sb.fx = Fx::Strobe;
    sb.durMs = 1000;
    fe.apply(sb, 9000);
    fe.render(9000, fo);
    CHECK(fb[0].r == 255 && fb[0].g == 255);            // strobe encendido al 100 %
    fe.setBrightness(brightnessFromPercent(50), brightnessFromPercent(50));
    fe.render(9001, fo);
    CHECK(fb[0].r == 64);                                // destellos = general
  }

  // --- escenario: posición de las tiras en la sala (vista desde arriba)
  Engine st;
  StripLayout two[2] = {{10, 2, 0}, {10, 2, 0}};
  st.setLayout(two, 2);
  // tira 1 a la izquierda; tira 2 a la derecha, con el cable entrando por la derecha (reverse)
  StripGeometry geo[2] = {{0.25f, 0.5f, 0.0f, 0.4f, false, 0, 0.0f, 0.5f, 2.0f, 0.0f},
                          {0.75f, 0.5f, 0.0f, 0.4f, true, 0, 0.0f, 0.5f, 2.0f, 0.0f}};
  st.setGeometry(geo, 2);
  CHECK(fabsf(st.stageX(0, 0.0f) - 0.05f) < 1e-4f && fabsf(st.stageX(0, 1.0f) - 0.45f) < 1e-4f);
  CHECK(fabsf(st.stageX(1, 0.0f) - 0.95f) < 1e-4f);              // invertida: empieza a la derecha
  // zonas de izquierda a derecha: 1, 2 (tira 1) y luego 4, 3 (tira 2 invertida)
  CHECK(st.zoneCenterX(0) < st.zoneCenterX(1) && st.zoneCenterX(1) < st.zoneCenterX(3) &&
        st.zoneCenterX(3) < st.zoneCenterX(2));
  StripGeometry vert[1] = {{0.5f, 0.5f, 90.0f, 0.8f, false, 0, 0.0f, 0.5f, 2.0f, 0.0f}};   // vertical: misma x en toda la tira
  Engine sv;
  StripLayout one[1] = {{10, 1, 0}};
  sv.setLayout(one, 1);
  sv.setGeometry(vert, 1);
  CHECK(fabsf(sv.stageX(0, 0.0f) - sv.stageX(0, 1.0f)) < 1e-4f);

  // --- cable entre partes (gap): 2 partes de 0,2 con 0,2 de cable → recorrido de 0,2 a 0,8
  Engine sg;
  StripLayout gl[1] = {{10, 2, 0}};
  sg.setLayout(gl, 1);
  StripGeometry gg[1] = {{0.5f, 0.5f, 0.0f, 0.4f, false, 0, 0.0f, 0.5f, 2.0f, 0.2f}};
  sg.setGeometry(gg, 1);
  CHECK(fabsf(sg.pathLen(0) - 0.6f) < 1e-5f);
  CHECK(fabsf(sg.zoneCenterX(0) - 0.3f) < 2e-3f && fabsf(sg.zoneCenterX(1) - 0.7f) < 2e-3f);
  CHECK(fabsf(sg.stageX(0, sg.pixelT(0, 5.0f)) - 0.6f) < 1e-4f);   // 1.ª luz de la 2.ª parte, tras el cable
  CHECK(fabsf(sg.stageX(0, sg.pixelT(0, 10.0f)) - 0.8f) < 1e-4f);

  // --- formas: arco, círculo, esquina en L y rectángulo (misma geometría que layout.py)
  CHECK(parseShape("arc") == Shape::Arc && parseShape("anillo") == Shape::Circle &&
        parseShape("corner") == Shape::Corner && parseShape("rect") == Shape::Rect &&
        parseShape("otra") == Shape::Line);
  float cu, cv;
  StripGeometry circ = {0.5f, 0.5f, 0.0f, 0.6f, false, (uint8_t)Shape::Circle, 0.0f, 0.5f, 2.0f, 0.0f};
  float r = 0.6f / (2 * 3.14159265f);
  shapeLocal(circ, 0.0f, cu, cv);                                  // empieza abajo
  CHECK(fabsf(cu) < 1e-4f && fabsf(cv - r) < 1e-4f);
  shapeLocal(circ, 0.25f, cu, cv);                                 // un cuarto: a la izquierda
  CHECK(fabsf(cu + r) < 1e-4f && fabsf(cv) < 1e-4f);
  shapeLocal(circ, 0.5f, cu, cv);                                  // mitad: arriba
  CHECK(fabsf(cu) < 1e-4f && fabsf(cv + r) < 1e-4f);
  StripGeometry arc = {0.5f, 0.5f, 0.0f, 0.6f, false, (uint8_t)Shape::Arc, 180.0f, 0.5f, 2.0f, 0.0f};
  float ua, va, ub, vb;
  shapeLocal(arc, 0.0f, ua, va);
  shapeLocal(arc, 0.5f, ub, vb);
  CHECK(ua < 0 && fabsf(ub) < 1e-4f && vb < va);                 // el centro del arco queda arriba
  StripGeometry ele = {0.5f, 0.5f, 0.0f, 1.0f, false, (uint8_t)Shape::Corner, 90.0f, 0.5f, 2.0f, 0.0f};
  shapeLocal(ele, 0.0f, ua, va);
  shapeLocal(ele, 1.0f, ub, vb);
  CHECK(fabsf(ua + 0.25f) < 1e-4f && fabsf(va + 0.25f) < 1e-4f);  // esquina en L centrada
  CHECK(fabsf(ub - 0.25f) < 1e-4f && fabsf(vb - 0.25f) < 1e-4f);
  StripGeometry box = {0.5f, 0.5f, 0.0f, 1.2f, false, (uint8_t)Shape::Rect, 0.0f, 0.5f, 2.0f, 0.0f};
  shapeLocal(box, 0.0f, ua, va);                                 // marco 0,4 × 0,2: esquina sup. izq.
  CHECK(fabsf(ua + 0.2f) < 1e-4f && fabsf(va + 0.1f) < 1e-4f);
  shapeLocal(box, 0.5f, ua, va);                                 // mitad: esquina inf. der.
  CHECK(fabsf(ua - 0.2f) < 1e-4f && fabsf(va - 0.1f) < 1e-4f);
  box.reverse = true;                                            // al revés: empieza por el final
  shapeLocal(box, 1.0f, ub, vb);
  CHECK(fabsf(ub + 0.2f) < 1e-4f && fabsf(vb + 0.1f) < 1e-4f);
  // tira vertical (vline): vista desde arriba es un punto (mismos puntos que tests/lights/test_lights.py)
  CHECK(parseShape("vline") == Shape::VLine && parseShape("vertical") == Shape::VLine);
  StripGeometry col = {0.3f, 0.6f, 30.0f, 0.5f, false, (uint8_t)Shape::VLine, 0.0f, 0.5f, 2.0f, 0.0f};
  const float vts[3] = {0.0f, 0.5f, 1.0f};
  for (float t : vts) {
    shapeLocal(col, t, ua, va);
    CHECK(fabsf(ua) < 1e-6f && fabsf(va) < 1e-6f);
  }
  Engine vl;
  StripLayout colLay[1] = {{12, 3, 0}};
  vl.setLayout(colLay, 1);
  vl.setGeometry(&col, 1);
  CHECK(vl.geometry()[0].shape == (uint8_t)Shape::VLine);
  CHECK(fabsf(vl.stageX(0, 0.0f) - 0.3f) < 1e-5f && fabsf(vl.stageX(0, 1.0f) - 0.3f) < 1e-5f);
  CHECK(fabsf(vl.zoneCenterX(0) - 0.3f) < 1e-3f && fabsf(vl.zoneCenterX(2) - 0.3f) < 1e-3f);
  // «last»: solo el último punto de cada zona elegida (ayuda para contar los puntos de una tira)
  {
    RGB px[12];
    RGB* outv[1] = {px};
    Command lc2;
    lc2.fx = parseFx("last");
    lc2.zoneMask = (uint64_t)1 << 2;                             // la última parte (3)
    vl.apply(lc2, 5000);
    vl.render(5100, outv);
    CHECK(lc2.fx == Fx::Last && px[11].r == 255 && px[11].g == 255 && px[10].r == 0 && px[8].r == 0);
  }
  Engine sc;
  StripLayout ring[1] = {{40, 4, 0}};
  sc.setLayout(ring, 1);
  StripGeometry ringG[1] = {circ};
  sc.setGeometry(ringG, 1);
  // anillo: zonas abajo-izq, arriba-izq, arriba-der, abajo-der → persecución 1, 2 a la izquierda
  CHECK(sc.zoneCenterX(0) < 0.5f && sc.zoneCenterX(1) < 0.5f && sc.zoneCenterX(2) > 0.5f &&
        sc.zoneCenterX(3) > 0.5f);

  // --- varias placas: numeración común de zonas
  // Placa 2 de un montaje con 3 tiras de 3 partes (placa 1: tiras 1-2 → zonas 1-6; placa 2: tira 3 → 7-9)
  Engine b2;
  Command ml;
  ml.fx = Fx::Layout;
  ml.layoutCount = 1;
  ml.layout[0] = StripLayout{9, 3, 25};
  ml.globalCount = 3;
  ml.globalSegs[0] = ml.globalSegs[1] = ml.globalSegs[2] = 3;
  ml.zone0 = 6;
  ml.cxCount = 9;
  const uint16_t cxs[9] = {100, 200, 300, 400, 500, 600, 700, 800, 900};
  for (int i = 0; i < 9; ++i) ml.cx[i] = cxs[i];
  b2.apply(ml, 0);
  CHECK(b2.zoneCount() == 9 && b2.localZoneCount() == 3 && b2.zone0() == 6);
  RGB p2[9];
  RGB* p2out[1] = {p2};
  Command odd;
  odd.fx = Fx::Color;
  odd.hasColor = parseColor("verde", odd.color);
  odd.zoneMask = parseZones("odd", b2.globalSegments(), b2.globalStripCount());   // 1,3,5,7,9
  b2.apply(odd, 10);
  b2.render(500, p2out);
  CHECK(p2[0].g == 255 && p2[3].g == 0 && p2[6].g == 255);       // zonas 7 y 9 sí, 8 no
  Command s3;
  s3.fx = Fx::Color;
  s3.hasColor = parseColor("rojo", s3.color);
  s3.zoneMask = parseZones("strip:3", b2.globalSegments(), b2.globalStripCount());
  b2.apply(s3, 20);
  b2.render(600, p2out);
  CHECK(p2[0].r == 255 && p2[8].r == 255);
  Command mc;                                                    // persecución: zona 7 = paso 7 de 9
  mc.fx = Fx::Chase;
  mc.bpm = 60;
  mc.beats = 1;
  mc.hasColor = parseColor("blanco", mc.color);
  b2.apply(mc, 0);
  b2.render(6500, p2out);                                        // paso 6 (desde 0) → zona 7 encendida
  CHECK(p2[0].r > 150 && p2[4].r < 40);
  b2.render(1500, p2out);                                        // paso 1 → otra placa
  CHECK(p2[0].r < 40);

  // --- 64 controladores con sus 4 salidas y 8 partes: 256 tiras y 2048 zonas, en trozos (Fx::Map)
  {
    static Engine big;                                           // la última placa: tiras 253-256, zonas 2017-2048
    Command bl;
    bl.fx = Fx::Layout;
    bl.layoutCount = 4;
    for (int i = 0; i < 4; ++i) bl.layout[i] = StripLayout{8, 8, 0};
    bl.zone0 = 2016;
    bl.totalStrips = 256;
    bl.totalZones = 2048;
    bl.globalCount = CHUNK_STRIPS;
    bl.cxCount = CHUNK_ZONES;
    for (int i = 0; i < CHUNK_STRIPS; ++i) bl.globalSegs[i] = 8;
    for (int i = 0; i < CHUNK_ZONES; ++i) bl.cx[i] = (uint16_t)(i * 1000 / 2048);
    big.apply(bl, 0);
    for (int k = 1; k * CHUNK_ZONES < 2048; ++k) {
      Command mp;
      mp.fx = parseFx("map");
      mp.stripAt = (uint16_t)(k * CHUNK_STRIPS);
      mp.zoneAt = (uint16_t)(k * CHUNK_ZONES);
      if (mp.stripAt < 256) {
        mp.globalCount = CHUNK_STRIPS;
        for (int i = 0; i < CHUNK_STRIPS; ++i) mp.globalSegs[i] = 8;
      }
      mp.cxCount = CHUNK_ZONES;
      for (int i = 0; i < CHUNK_ZONES; ++i) mp.cx[i] = (uint16_t)((mp.zoneAt + i) * 1000 / 2048);
      big.apply(mp, 0);
    }
    CHECK(big.zoneCount() == 2048 && big.localZoneCount() == 32 && big.zone0() == 2016 && big.globalStripCount() == 256);
    RGB g0[8], g1[8], g2[8], g3[8];
    RGB* gout[4] = {g0, g1, g2, g3};
    Command st;
    st.fx = Fx::Color;
    st.hasColor = parseColor("rojo", st.color);
    st.zoneMask = parseZones("strip:256", big.globalSegments(), big.globalStripCount());
    big.apply(st, 10);
    big.render(500, gout);
    CHECK(g3[0].r == 255 && g3[7].r == 255 && g2[7].r == 0);
    CHECK(big.baseMode(2016) == Engine::Mode::Solid && !big.hasOverlay(2047, 500));
    Command cz;                                                  // 60 BPM: un paso por segundo
    cz.fx = Fx::Chase;
    cz.bpm = 60;
    cz.beats = 1;
    cz.hasColor = parseColor("blanco", cz.color);
    big.apply(cz, 0);
    big.render(2047100, gout);                                   // paso 2047 → la última zona de todas
    CHECK(g3[7].r > 150 && g3[6].r < 40);
    big.render(300100, gout);                                    // paso 300 → otra placa (no se repite cada 256)
    int litHere = 0;
    for (RGB* r : gout) for (int i = 0; i < 8; ++i) litHere += r[i].r > 100;
    CHECK(litHere == 0);
  }

  // --- «floor»: la parte apagada de los efectos (0 = oscuridad total; pedido para los drops)
  Engine fe;
  fe.begin(1, 1, 10);
  Command pf;
  pf.fx = Fx::Pulse;
  pf.hasColor = parseColor("rojo", pf.color);
  pf.bpm = 60;
  pf.floor = 0;
  fe.apply(pf, 0);
  RGB fo[10];
  RGB* flo[1] = {fo};
  fe.render(1010, flo);                       // (tras el fundido de 150 ms entre fondos)
  CHECK(fo[0].r > 240);                       // golpe: luz
  fe.render(1990, flo);
  CHECK(fo[0].r == 0);                        // al final del beat: oscuridad total
  Command pd = pf;
  pd.floor = -1;                              // sin indicar: el brillo mínimo de siempre (25 %)
  fe.apply(pd, 0);
  fe.render(1990, flo);
  CHECK(fo[0].r >= 60);

  // --- pedidos del usuario (diciembre 2026): twinkle sin fondo, strobe/build apagan el fondo anterior,
  //     build de trozos al azar que se va llenando, build suave y arranque fuerte («punch»)
  {
    Engine e;
    StripLayout one[1] = {{40, 1, 0}};
    e.setLayout(one, 1);
    RGB px[40];
    RGB* out[1] = {px};
    auto lit = [&](uint32_t t) {
      e.render(t, out);
      int nlit = 0;
      for (auto& c : px) nlit += (c.r | c.g | c.b) ? 1 : 0;
      return nlit;
    };
    Command tw;
    tw.fx = Fx::Twinkle;
    tw.color = RGB{0, 0, 255};
    tw.hasColor = true;
    tw.color2 = RGB{255, 0, 255};
    tw.hasColor2 = true;
    tw.density = 0.0001f;                     // casi ningún destello: lo que se ve es el fondo
    e.apply(tw, 0);
    CHECK(lit(1000) == 0);                    // fondo apagado
    Command al;
    al.fx = Fx::Alternate;
    al.color = RGB{255, 0, 0};
    al.hasColor = true;
    al.color2 = RGB{255, 0, 0};
    al.hasColor2 = true;
    e.apply(al, 2000);
    CHECK(lit(2500) == 40);
    Command st;
    st.fx = Fx::Strobe;
    st.durMs = 1000;
    st.hz = 4;                                // 125 ms encendido / 125 ms apagado
    e.apply(st, 3000);
    CHECK(lit(3200) == 0);                    // momento apagado del strobe: el fondo anterior ya no se ve
    Command bu;
    bu.fx = Fx::Build;
    bu.durMs = 10000;
    e.apply(bu, 5000);
    int early = lit(5000 + 1500), late = lit(5000 + 8000), end = lit(5000 + 9950);
    CHECK(early > 0 && early < late && late <= end && end == 40);   // se va completando
    Command bl;
    bl.fx = Fx::BuildLight;
    bl.durMs = 10000;
    CHECK(parseFx("build_light") == Fx::BuildLight);
    e.apply(bl, 20000);
    int light = lit(20000 + 9950);
    CHECK(light > 0 && light < 40);           // suave: no llena todo
    e.render(20000 + 9950, out);
    int maxv = 0;
    for (auto& c : px) maxv = c.b > maxv ? c.b : maxv;
    CHECK(maxv <= 130);                       // y más tenue
    Command pu;
    pu.fx = Fx::Pulse;
    pu.color = RGB{0, 255, 0};
    pu.hasColor = true;
    pu.bpm = 120;
    pu.floor = 0;
    pu.punch = 2;                             // arranque fuerte durante 2 beats (1 s a 120 BPM)
    e.apply(pu, 40000);
    e.render(40000 + 400, out);               // final del 1.er beat: el pulso solo ya casi no luce
    int withPunch = px[0].g;
    Command np = pu;
    np.punch = 0;
    e.apply(np, 50000);
    e.render(50000 + 400, out);
    CHECK(withPunch > px[0].g + 60);
  }

  // --- opciones de efectos (20 diciembre 2026): chase por tira, alternate por mitades, pulse en
  //     parte de las tiras, tope del twinkle y Follow
  {
    Engine e;
    e.begin(4, 2, 20);                        // 4 tiras × 2 partes de 10
    RGB a0[20], a1[20], a2[20], a3[20];
    RGB* out[4] = {a0, a1, a2, a3};
    auto lit = [](const RGB& c) { return c.r + c.g + c.b > 30; };
    Command ch;
    ch.fx = Fx::Chase;
    ch.color = RGB{255, 0, 0};
    ch.hasColor = true;
    ch.bpm = 120;
    ch.beats = 1;
    ch.scope = 2;                             // dentro de cada tira: en cada tira luce una de sus 2 partes
    e.apply(ch, 1000);
    e.render(1000 + 300, out);
    CHECK(lit(a0[2]) != lit(a0[12]) && lit(a1[2]) != lit(a1[12]) && lit(a3[2]) != lit(a3[12]));
    Command al;
    al.fx = Fx::Alternate;
    al.color = RGB{0, 0, 255};
    al.hasColor = true;
    al.bpm = 120;
    al.split = 1;                             // mitad de las tiras: 1-2 contra 3-4
    e.apply(al, 5000);
    e.render(5000 + 300, out);
    CHECK(lit(a0[2]) == lit(a1[15]) && lit(a2[2]) == lit(a3[15]) && lit(a0[2]) != lit(a2[2]));
    Command pu;
    pu.fx = Fx::Pulse;
    pu.color = RGB{0, 255, 0};
    pu.hasColor = true;
    pu.bpm = 120;
    pu.stripsPct = 0;                         // ninguna tira late
    e.apply(pu, 9000);
    e.render(9000 + 300, out);
    CHECK(!lit(a0[0]) && !lit(a1[0]) && !lit(a2[0]) && !lit(a3[0]));
    pu.stripsPct = 100;
    e.apply(pu, 12000);
    e.render(12000 + 300, out);
    CHECK(lit(a0[0]) && lit(a3[0]));
    Command tw;
    tw.fx = Fx::Twinkle;
    tw.density = 0.9f;
    tw.maxPct = 0;                            // tope a 0 %: nada encendido
    e.apply(tw, 15000);
    e.render(15000 + 300, out);
    int on = 0;
    for (auto* s : out) for (int i = 0; i < 20; ++i) on += lit(s[i]);
    CHECK(on == 0);
    Command fo;
    fo.fx = Fx::Follow;
    fo.color = RGB{255, 255, 255};
    fo.hasColor = true;
    fo.bpm = 120;
    fo.durMs = 2000;                          // 4 beats: 1,75 persiguiéndose y medio de strobe
    e.apply(fo, 20000);
    e.render(20000 + 100, out);
    on = 0;
    for (int i = 0; i < 20; ++i) on += lit(a0[i]);
    CHECK(on > 0 && on < 20);                 // solo un trozo de la tira, con estela
    e.render(20000 + 1800, out);              // en el strobe final: todo o nada
    on = 0;
    for (int i = 0; i < 20; ++i) on += lit(a0[i]);
    CHECK(on == 0 || on == 20);
    fo.strobeBeats = 0;                       // vueltas lentas sin strobe ni aceleración
    fo.accelBeats = 0;
    fo.beats = 4;
    e.apply(fo, 30000);
    e.render(30000 + 1950, out);              // al final sigue siendo una luz con estela
    on = 0;
    for (int i = 0; i < 20; ++i) on += lit(a0[i]);
    CHECK(on > 0 && on < 20);
  }

  // --- modo micrófono: 20 s con bombo a 150 BPM, 5 s de silencio, 4 s sin bombo, 8 s con bombo
  {
    static MicAnalyzer m;
    static MicShow show;
    static Command out[4];
    const float fs = 10000;
    bool sawBase = false, sawSync = false, sawFlash = false;
    struct Seg { float dur; bool kick, hat; } segs[] = {{20, true, true}, {5, false, false}, {4, false, true}, {8, true, true}};
    float t0 = 0;
    MicAnalyzer::Section after[4];
    for (int s = 0; s < 4; ++s) {
      for (int i = 0; i < (int)(segs[s].dur * fs); ++i) {
        float t = t0 + i / fs;
        float x = (segs[s].kick || segs[s].hat) ? micSignal(t, 150, segs[s].kick, segs[s].hat) : 0.0005f * noise();
        m.addSample(x, fs);
        if (i % 100 == 0) {
          int n = show.update(m, (uint32_t)(t * 1000), out, 4);
          for (int k = 0; k < n; ++k) {
            if (out[k].fx == Fx::Sync) sawSync = true;
            if (out[k].fx == Fx::Flash) sawFlash = true;
            if (out[k].fx == Fx::Alternate || out[k].fx == Fx::Pulse || out[k].fx == Fx::Wave) sawBase = true;
          }
        }
      }
      t0 += segs[s].dur;
      after[s] = m.section();
      if (s == 0) {
        CHECK(fabsf(m.bpm() - 150) < 2);                     // tempo
        CHECK(m.beats() >= 35 && m.beats() <= 50);           // ~50 beats menos lo que tarda en engancharse
        CHECK(after[0] == MicAnalyzer::Section::Groove);
      }
    }
    CHECK(after[1] == MicAnalyzer::Section::Silent);
    CHECK(after[2] == MicAnalyzer::Section::Breakdown);
    CHECK(m.drops() >= 1 && after[3] == MicAnalyzer::Section::Drop);
    CHECK(fabsf(m.bpm() - 150) < 2);                         // el tempo aguanta el silencio y el breakdown
    CHECK(sawBase && sawSync && sawFlash);
    uint16_t raw[3] = {2048, 4095, 0};                       // muestras del ADC: centro, arriba, abajo
    MicAnalyzer m2;
    m2.addSamples(raw, 3, 10000);
    CHECK(m2.frames() == 0);
  }

  // --- un minidrop no apaga las luces: hueco de 2 a 8 beats (sin sonido o sin bombo) = se sigue al ritmo;
  // más largo sí; y al volver el bombo se vuelve al ritmo en ~1 beat
  for (int hat = 0; hat < 2; ++hat) {
    for (int gap = 2; gap <= 16; gap += 2) {
      static MicAnalyzer m;
      static MicShow show;
      Command out[4];
      m.reset();
      show = MicShow();
      const float fs = 10000, beat = 60.0f / 150;
      const float g0 = 50 * beat, g1 = g0 + gap * beat;      // empieza y acaba en un beat
      bool dark = false, backInTime = false;
      uint32_t b0 = 0, b1 = 0;
      for (int i = 0; i < (int)((g1 + 6) * fs); ++i) {
        float t = i / fs;
        bool in = t >= g0 && t < g1;
        m.addSample(!in ? micSignal(t, 150, true, true) : hat ? micSignal(t, 150, false, true) : 0.0005f * noise(), fs);
        if (i % 100) continue;
        int n = show.update(m, (uint32_t)(t * 1000), out, 4);
        if (!b0 && t >= g0) b0 = m.beats();
        if (!b1 && t >= g1 + 2) b1 = m.beats();
        MicAnalyzer::Section s = m.section();
        bool rhythm = s == MicAnalyzer::Section::Groove || s == MicAnalyzer::Section::Drop;
        if (t >= g0 && !rhythm && (gap <= 8 || t < g1)) dark = true;
        for (int k = 0; k < n; ++k)
          if (t >= g0 && gap <= 8 && (out[k].fx == Fx::Off || out[k].fx == Fx::Breathe)) dark = true;
        if (t >= g1 && t < g1 + 1.5f * beat && rhythm) backInTime = true;
      }
      if (gap <= 8) CHECK(!dark);
      if (gap >= 14) CHECK(dark);
      CHECK(backInTime);
      CHECK(fabsf(m.bpm() - 150) < 2);
      CHECK(abs((int)(b1 - b0) - (gap + 5)) <= 1);           // los beats se siguen contando en el hueco
    }
  }

  // --- límite de potencia: 10 m de 60 LED/m = 200 píxeles en 2 tiras (0,72 W cada uno en blanco)
  {
    static RGB a[100], b2[100];
    RGB* out[2] = {a, b2};
    StripLayout st[2] = {{100, 1, 0}, {100, 1, 0}};
    for (int i = 0; i < 100; ++i) a[i] = b2[i] = RGB{255, 255, 255};
    float w = 0;
    uint8_t k[4];
    // lo que sale por una tira de px píxeles en blanco con ese brillo
    auto sent = [](int px, uint8_t b) { return px * 0.72f * ((255 * (b + 1)) >> 8) / 255.0f; };
    CHECK(powerScale(out, st, 2, 80.0f, 0.0f, 0.72f, k, &w));
    CHECK(fabsf(w - 144.0f) < 0.01f);                       // todo en blanco pediría 144 W
    float after = sent(100, k[0]) + sent(100, k[1]);
    CHECK(k[0] == k[1] && after <= 80.0f && after > 77.0f);  // justo por debajo de 80 W
    CHECK(a[0].r == 255);                                   // los píxeles no cambian
    CHECK(!powerScale(out, st, 2, 0.0f, 0.0f, 0.72f, k) && k[0] == 255 && k[1] == 255);   // sin límites
    for (int i = 0; i < 100; ++i) a[i] = b2[i] = RGB{255, 0, 0};   // rojo puro: 24 W por tira, no se toca
    CHECK(!powerScale(out, st, 2, 80.0f, 36.0f, 0.72f, k, &w) && k[0] == 255 && fabsf(w - 48.0f) < 0.01f);

    // cada salida, 36 W: 255 cm (51 píxeles, 36,7 W) baja un poco; la de al lado (50, 36 W) no se toca
    for (int i = 0; i < 100; ++i) a[i] = b2[i] = RGB{255, 255, 255};
    StripLayout s1[2] = {{51, 1, 0}, {50, 1, 0}};
    CHECK(powerScale(out, s1, 2, 80.0f, 36.0f, 0.72f, k));
    CHECK(k[1] == 255 && k[0] < 255 && sent(51, k[0]) <= 36.0f && sent(51, k[0]) > 35.0f);
    // una sola tira en blanco y las demás apagadas: no llega a 80 W, pero su salida sigue en 36
    for (int i = 0; i < 100; ++i) b2[i] = RGB{0, 0, 0};
    CHECK(powerScale(out, st, 2, 80.0f, 36.0f, 0.72f, k));
    CHECK(k[1] == 255 && sent(100, k[0]) <= 36.0f && sent(100, k[0]) > 35.0f);
    // cuatro tiras de 2,5 m en blanco: ninguna pasa de su salida, pero entre todas piden 144 W
    RGB* o4[4] = {a, a, a, a};
    StripLayout s4[4] = {{50, 1, 0}, {50, 1, 0}, {50, 1, 0}, {100, 1, 0}};
    CHECK(powerScale(o4, s4, 4, 80.0f, 36.0f, 0.72f, k));
    after = 3 * sent(50, k[0]) + sent(100, k[3]);
    CHECK(after <= 80.0f && after > 76.0f && k[3] < k[0] && sent(100, k[3]) <= 36.0f);
    // lo que gastan los chips en reposo cuenta y no baja con el brillo: 250 píxeles, 7,75 W
    CHECK(powerScale(o4, s4, 4, 76.0f, 36.0f, 0.72f, k, &w, 0.031f));
    after = 3 * sent(50, k[0]) + sent(100, k[3]) + 250 * 0.031f;
    CHECK(after <= 76.0f && after > 73.0f && fabsf(w - (180.0f + 7.75f)) < 0.01f);
    CHECK(!powerScale(out, st, 2, 0.0f, 0.0f, 0.72f, k, nullptr, 0.031f) && k[0] == 255);   // sin límites
    CHECK(powerScale(o4, s4, 4, 5.0f, 0.0f, 0.72f, k, nullptr, 0.031f) && k[0] < 5);        // ni para el reposo: casi a oscuras
  }

  // --- al encender: tantos puntos como el número de la salida
  {
    for (int s = 0; s < MAX_STRIPS; ++s) {
      int on = 0;
      for (int i = 0; i < 50; ++i) on += bootDot(s, i, 50);
      CHECK(on == s + 1 && bootDot(s, 0, 50) && !bootDot(s, 1, 50));
    }
    CHECK(bootDot(3, 0, 5) && bootDot(3, 1, 5) && bootDot(3, 3, 5) && !bootDot(3, 4, 5));   // muy corta: juntos
  }

  // --- efectos que siguen el tema: mismas cuentas que fx.js (tests/lights/test_light_patterns.py)
  {
    Levels l;
    l.parse("0f8");
    CHECK(l.n == 3 && l.at(0) == 0 && l.at(1) == 15 && l.at(2) == 8);
    l.parse("00ff0000");
    CHECK(fabsf(melodyLevel(l, 0.5f) - 0.5f) < 1e-3f && fabsf(melodyLevel(l, 0.75f) - 1.0f) < 1e-3f);
    CHECK(melodyLevel(l, 1.5f) == 0 && fabsf(melodyLevel(l, 2.75f) - 1.0f) < 1e-3f);   // al acabar, vuelve a empezar
    bool off;
    l.parse("f0000080");
    CHECK(kickLevel(l, 0, off) == 1 && !off);
    CHECK(fabsf(kickLevel(l, 0.4f, off) - 0.25f) < 1e-3f && kickLevel(l, 1.2f, off) == 0);
    CHECK(fabsf(kickLevel(l, 1.5f, off) - 8 / 15.0f) < 1e-3f && off);
    uint32_t n;
    l.parse("024");
    CHECK(rollStroke(l, 0.5f, 3, n) == 0);                                // beat sin golpes
    CHECK(fabsf(rollStroke(l, 1.5f, 3, n) - 1) < 1e-3f && n == 17);       // 2.º golpe del 2.º beat
    CHECK(fabsf(rollStroke(l, 2.125f, 3, n) - 0.35355f) < 1e-3f && n == 32);

    Engine e2;
    e2.begin(1, 2, 20);
    static RGB px[20];
    RGB* o2[1] = {px};
    Command k;
    k.fx = parseFx("kicks");
    k.zoneMask = parseZones("all", 1, 2);
    k.hasColor = parseColor("rojo", k.color);
    k.hasColor2 = parseColor("verde", k.color2);
    k.bpm = 120;
    k.levels.parse("f0000080");
    e2.apply(k, 10000);
    e2.render(10160, o2);
    CHECK(e2.baseMode(0) == Engine::Mode::Kicks && px[0].r > 60 && px[0].g == 0);
    e2.render(10760, o2);                       // beat 1,5: golpe fuera del beat, con el otro color
    CHECK(px[0].g > 100 && px[0].r == 0);
    k.phase = 9.5f;                             // engancharse a mitad: 9 beats y medio después = otra vez el 1,5
    e2.apply(k, 20000);
    e2.render(20160, o2);
    CHECK(px[0].g > 20 && px[0].r == 0);
    // Muchos dibujos seguidos por zonas: el de la otra zona no se pierde
    Command m = k;
    m.fx = Fx::Melody;
    m.phase = -1;
    m.levels.parse("ffff");
    m.zoneMask = parseZones("1", 1, 2);
    e2.apply(m, 30000);
    for (int i = 0; i < 12; ++i) {
      k.zoneMask = parseZones("2", 1, 2);
      k.levels.parse("0000");
      e2.apply(k, 31000 + i * 200);
    }
    e2.render(34000, o2);
    CHECK(lum(px[2]) > 200 && lum(px[15]) < 40);
    // Redoble: apaga el fondo, destella en cada golpe y luego queda a oscuras
    Command r;
    r.fx = parseFx("roll");
    r.zoneMask = parseZones("all", 1, 2);
    r.bpm = 120;
    r.durMs = 2000;
    r.levels.parse("1248");
    e2.apply(r, 40000);
    e2.render(40010, o2);
    int lit = 0;
    for (RGB& c : px) lit += lum(c) > 0;
    CHECK(lit > 3 && lit < 18);                 // más o menos la mitad
    e2.render(40480, o2);
    CHECK(lum(px[0]) < 30);                     // antes del golpe siguiente, casi apagado
    e2.render(42500, o2);
    CHECK(lum(px[0]) == 0 && lum(px[19]) == 0);
    // Subida que se cierra hacia el centro: mismas cuentas que fx.js
    float fr;
    l.parse("f000");
    CHECK(riseLevel(l, 0) == 1 && fabsf(riseLevel(l, 0.125f) - 0.5f) < 1e-3f && riseLevel(l, 0.5f) == 0);
    l.parse("0000");
    CHECK(fabsf(riseLight(l, 4.5f, 10, 0, 1, 0.2f, 0.3f, fr) - 0.2465f) < 1e-3f && fr == 0);
    CHECK(riseLight(l, 4.5f, 10, 0, 1, 0.2f, 0.7f, fr) == 0);             // todavía no ha llegado ahí
    CHECK(fabsf(riseLight(l, 4.5f, 10, 0, 1, 0.2f, 0.45f, fr) - 0.2465f) < 1e-3f && fabsf(fr - 0.15f) < 1e-3f);
    l.parse("ffff");
    CHECK(riseLight(l, 4.5f, 10, 0, 1, 0.2f, 0.7f, fr) > 0.7f);           // lo que suena la empuja
    CHECK(riseLight(l, 9.9f, 10, 0, 0.5f, 0.2f, 1, fr) == 0);             // primera parte de una cadena
    Command u;
    u.fx = parseFx("rise");
    u.zoneMask = parseZones("all", 1, 2);
    u.bpm = 120;
    u.durMs = 9999;
    u.hasColor = parseColor("rojo", u.color);
    u.hasColor2 = parseColor("blanco", u.color2);
    u.levels.parse("f000f000f000f000");
    e2.apply(u, 50000);
    e2.render(50300, o2);
    CHECK(lum(px[0]) > 0 && lum(px[19]) > 0 && lum(px[10]) == 0);         // por las dos puntas
    e2.render(51760, o2);
    CHECK(lum(px[10]) > 60 && px[10].g > 20);                             // cerrada y casi blanca
    e2.render(52100, o2);
    CHECK(lum(px[0]) == 0 && lum(px[10]) == 0);                           // dura lo que su dibujo, no dur_ms
  }

  // --- efectos perdidos: el `sync` de cada compás repite el que tiene que estar puesto (25 dic 2026)
  {
    Engine good, lost;                        // la misma orden llega a una placa y a la otra no
    good.begin(1, 2, 20);
    lost.begin(1, 2, 20);
    RGB pg[20], pl[20];
    RGB *og[1] = {pg}, *ol[1] = {pl};
    auto same = [&](uint32_t t) {
      good.render(t, og);
      lost.render(t, ol);
      for (int i = 0; i < 20; ++i) if (pg[i].r != pl[i].r || pg[i].g != pl[i].g || pg[i].b != pl[i].b) return false;
      return true;
    };
    Command dark;                             // el apagón de antes del drop, en las dos
    dark.fx = Fx::Off;
    dark.n = 100;
    good.apply(dark, 1000);
    lost.apply(dark, 1000);
    Command w;                                // el drop: a la segunda no le llega
    w.fx = Fx::Wave;
    w.hasColor = parseColor("rojo", w.color);
    w.bpm = 120;
    w.beats = 8;
    w.phase = 0;
    w.n = 101;
    good.apply(w, 2000);
    CHECK(!same(3900));
    Command s = w;                            // un compás después
    s.fx = Fx::Sync;
    s.set = Fx::Wave;
    s.phase = 4;
    good.apply(s, 4000);
    lost.apply(s, 4000);
    CHECK(good.recovered() == 0 && lost.recovered() == 1);
    CHECK(same(4300) && same(5150) && same(7777));       // igual que si hubiera llegado, también a mitad de la ola
    lost.apply(s, 6000);
    CHECK(lost.recovered() == 1);             // ya lo tiene: solo ajusta el reloj
    // Un `sync` de antes que llega tarde no quita el efecto nuevo
    Command r;
    r.fx = Fx::Color;
    r.hasColor = parseColor("verde", r.color);
    r.n = 102;
    lost.apply(r, 8000);
    lost.apply(s, 8010);
    CHECK(lost.baseMode(0) == Engine::Mode::Solid && lost.recovered() == 1);
    // Puesto desde la página de la placa (sin número): se queda, como hasta ahora, hasta el efecto siguiente
    Command own;
    own.fx = Fx::Breathe;
    lost.apply(own, 9000);
    Command s2 = r;
    s2.fx = Fx::Sync;
    s2.set = Fx::Color;
    lost.apply(s2, 9500);
    CHECK(lost.baseMode(0) == Engine::Mode::Breathe);
    s2.n = 103;
    lost.apply(s2, 9600);
    CHECK(lost.baseMode(0) == Engine::Mode::Solid);
    // Al dejar el micrófono, el siguiente compás pone lo de la app
    lost.forget();
    lost.apply(own, 9700);
    lost.apply(s2, 9800);
    CHECK(lost.baseMode(0) == Engine::Mode::Solid);
    // Dos capas: la de unas zonas no la pisa la de todas, que tiene un número menor
    Command odd = own;
    odd.n = 104;
    odd.zoneMask = parseZones("odd", 1, 2);
    lost.apply(odd, 10000);
    lost.apply(s2, 10500);
    CHECK(lost.baseMode(0) == Engine::Mode::Breathe && lost.baseMode(1) == Engine::Mode::Solid);
    // Un `sync` de una app anterior o con un efecto que no es de fondo no pone nada
    uint32_t before = lost.recovered();
    s2.n = 0;
    lost.apply(s2, 11000);
    s2.n = 200;
    s2.set = Fx::Strobe;
    lost.apply(s2, 11100);
    CHECK(lost.recovered() == before && !lost.hasOverlay(0, 11110));
    // La cuenta da la vuelta sin confundirse
    Engine wrap;
    wrap.begin(1, 1, 10);
    dark.n = 0xFFFFFFFFu;
    wrap.apply(dark, 1000);
    s.n = 3;
    wrap.apply(s, 2000);
    CHECK(wrap.baseMode(0) == Engine::Mode::Wave);
  }

  if (failures) {
    printf("%d fallos\n", failures);
    return 1;
  }
  printf("OK: núcleo de efectos\n");
  return 0;
}
