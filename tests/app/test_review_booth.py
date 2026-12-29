"""La mesa y los reproductores de la página de revisión (review/booth.js): los que elige el usuario."""

import base64
import json
import re
import wave
from pathlib import Path

import pytest

from rkbx_practice.review import ReviewServer
from tests.limits import frames

REVIEW = Path(__file__).resolve().parents[2] / "src" / "rkbx_practice" / "review"
STEM = "session-20261227-210000"
START = "2026-12-27T21:00:"
PLAYERS = ["mixreplay", "nxs2", "cdj3000", "sc6000"]
MIXERS = ["mixreplay", "a9", "v10", "x96", "x92"]
RIGS = {"flx4": 2, "d400": 2, "flx6": 4, "flx10": 4, "d1000": 4, "sb3": 2, "rev1": 2, "rev7": 2, "rx3": 2, "xz": 4, "az": 4, "opus": 4}  # canales


def _session(folder, decks, sound=False, **extra):
    """40 s: suenan los decks 1 y 2; el fader del 1 sube, su LOW baja y su COLOR gira; Beat FX en el canal 1."""
    path = "/pioneer/usbanlz/p1/anlz0000.dat"
    cols = ["t"] + [f"d{n}_{k}" for n in range(1, decks + 1) for k in ("fader", "high", "mid", "low", "gain", "color", "playing", "pos", "bpm")]
    rows = []
    for i in range(401):
        t, q = i / 10, i / 400
        row = [t, q, .5, .25, 1 - q, .5, .5 + q / 2, True, t, 126, 1.0, .5, .5, .5, .5, .5, True, t, 120]
        rows.append(row + [0.0, .5, .5, .5, .5, .5, False, 0, None] * (decks - 2) + [10 < t < 30, .8])
    band = base64.b64encode(bytes(range(256)) * 8).decode()
    (folder / f"{STEM}.mix.json").write_text(json.dumps({
        "version": 3, "started_at": START + "00", "decks": decks, "columns": cols + ["fx_on", "fx_level"], "samples": rows,
        "waves": {path: {"per_s": 50, "low": band, "mid": band, "high": band, "source": "PWV7", "v": 2}}}), encoding="utf-8")
    track = {"artist": "DJ", "bpm": 120, "camelot": "8A", "at": START + "00", "anlz_path": path}
    (folder / f"{STEM}.json").write_text(json.dumps({**extra,
        "started_at": START + "00", "ended_at": START + "40", "name": "Mesa", "source": None, "mixer_file": f"{STEM}.mix.json",
        "tracks": [{**track, "id": str(n), "title": f"Tema {n}", "deck": n} for n in (1, 2)],
        "transitions": [], "fader_cuts": [], "bass_swaps": [], "loops": [], "color_fx": extra.get("color_fx", []),
        "beat_fx": extra.get("beat_fx") or [{"start": START + "10", "end": START + "30", "duration_s": 20, "fx": "Echo", "beats": ["1/2"], "channel": "1",
                     "deck": 1, "level_max": .8}],
        "audio": {"file": f"{STEM}.wav", "peaks_file": f"{STEM}.peaks", "peaks_per_s": 20, "duration_s": 40.0,
                  "started_at": START + "00"} if sound else None}), encoding="utf-8")
    if sound:
        with wave.open(str(folder / f"{STEM}.wav"), "wb") as w:
            w.setnchannels(1), w.setsampwidth(2), w.setframerate(8000)
            w.writeframes(bytes(range(0, 64)) * 10000)
        (folder / f"{STEM}.peaks").write_bytes(bytes([200] * 800))


# Los cambios de tamaño, de golpe: así no hay que esperar a que acaben de moverse para medir.
STILL = "*, *::before, *::after { transition: none !important; animation: none !important; }"


@pytest.fixture
def pages(tmp_path, chromium):
    """Abre la página de una sesión con el nº de decks y el tamaño que se pidan; al acabar comprueba que no hubo errores."""
    _session(tmp_path, 4)
    srv = ReviewServer(tmp_path, port=0)
    srv.start()
    errors = []
    try:
        with chromium() as b:
            def open_(decks=4, width=1366, height=650, summary=False, equipment="", **extra):
                srv._httpd.RequestHandlerClass.equipment = equipment
                _session(tmp_path, decks, summary, **extra)
                page = b.new_context(viewport={"width": width, "height": height}, reduced_motion="reduce").new_page()
                page.on("pageerror", lambda e: errors.append(str(e)))
                page.route("**/fonts.googleapis.com/**", lambda r: r.abort())
                page.goto(srv.url + f"?s={STEM}" + ("&resumen=1" if summary else ""))
                page.add_style_tag(content=STILL)
                page.wait_for_function("LOADED !== null")
                if summary:
                    page.wait_for_selector("#sumMake:not([disabled])", timeout=20000)
                else:
                    page.evaluate("seek(20, false)")
                return page
            yield open_
    finally:
        srv.stop()
    assert not errors


# Cada mando de una pieza (knob o fader) tiene que quedar dentro de la mesa, y la mesa y los reproductores, sin pisarse
# y a la vista: devuelve lo que se sale.
OUTSIDE = """() => {
  const R = (e) => e.getBoundingClientRect(), box = R(document.getElementById('booth')), bad = [];
  const inside = (e, b, n) => { const r = R(e); if (r.left < b.left - 2 || r.right > b.right + 2 || r.top < b.top - 2 || r.bottom > b.bottom + 2) bad.push([n, [r.left, r.top, r.right, r.bottom].map(Math.round), [b.left, b.top, b.right, b.bottom].map(Math.round)]); };
  const pieces = [...document.querySelectorAll('#booth .deck, #booth .desk, #booth .wing')];
  pieces.forEach((p) => { inside(p, box, p.className); p.querySelectorAll('svg').forEach((s) => s.querySelectorAll('.kn, .fd, text').forEach((x) => inside(x, R(s), x.textContent.trim() || x.dataset.key))); });
  for (let i = 0; i < pieces.length; i++) for (let j = i + 1; j < pieces.length; j++) {
    const a = R(pieces[i]), b = R(pieces[j]);
    if (a.left < b.right - 1 && b.left < a.right - 1 && a.top < b.bottom - 1 && b.top < a.bottom - 1) bad.push(['se pisan', pieces[i].className, pieces[j].className]);
  }
  const pl = document.getElementById('player');
  if (innerWidth >= 1100 && (pl.scrollHeight > pl.clientHeight + 1 || document.documentElement.scrollHeight > innerHeight)) bad.push(['hay que desplazarse', pl.scrollHeight, pl.clientHeight]);
  if (document.documentElement.scrollWidth > innerWidth) bad.push(['más ancho que la pantalla']);
  return bad;
}"""


@pytest.mark.parametrize("decks", [2, 4])
def test_every_skin_fits_at_a_glance(pages, decks):
    for size in ((1366, 650), (1920, 960), (390, 844)):
        page = pages(decks, *size)
        for player, mixer in [(p, "mixreplay") for p in PLAYERS] + [(PLAYERS[i % 4], m) for i, m in enumerate(MIXERS)]:
            page.select_option("#gearPlayer", player)
            page.select_option("#gearMixer", mixer)
            frames(page)
            assert page.evaluate(OUTSIDE) == [], (size, player, mixer)
            assert page.locator("#booth .deck").count() == decks
        for rig, channels in RIGS.items():                                 # una controladora: los dos lados y la mesa, de una pieza
            page.select_option("#gearMixer", rig)
            frames(page)
            assert page.evaluate(OUTSIDE) == [], (size, rig)
            assert page.locator("#booth .deck").count() == decks and page.locator("#booth .wing").count() == 2
            assert page.locator("#booth .desk .fd").count() == channels and page.locator("#gearPlayer").is_hidden()
        page.context.close()


def test_the_controls_follow_the_session(pages):
    page = pages(2)
    knob = "([k, key]) => { const n = document.querySelector(`#booth .desk .kn[data-k='${k}'][data-key='${key}']`); return [n.querySelector('.ptr').getAttribute('transform'), n.querySelector('title').textContent]; }"
    cap = "() => document.querySelector(\"#booth .desk .fd[data-k='0'] .cap\").getAttribute('transform')"
    for mixer in [*MIXERS, *RIGS]:
        page.select_option("#gearMixer", mixer)
        page.evaluate("seek(20, false)")
        assert page.evaluate(knob, ["0", "low"])[0] == "rotate(0)", mixer                # LOW a la mitad
        half = page.evaluate(cap)
        page.evaluate("seek(40, false)")
        turn, title = page.evaluate(knob, ["0", "low"])
        assert turn == "rotate(-135)" and title.startswith("Deck 1 · LO") and title.endswith(" 0 %"), mixer
        assert page.evaluate(cap) != half, mixer
        # El COLOR: en su knob, o en el filtro de las Xone, que no lo tienen por canal
        k = ["", "filt1"] if mixer in ("x96", "x92") else ["0", "color"]
        assert page.evaluate(knob, k)[0] == "rotate(135)", mixer
    # El Beat FX, en la pantalla de la mesa que la tiene y en la fila de arriba
    page.select_option("#gearMixer", "a9")
    page.evaluate("seek(20, false)")
    assert "Echo" in page.inner_text("#booth .desk") and "Echo" in page.inner_text("#nowfx")
    assert page.locator("#booth .desk .lamp.lit[data-l=bfx0]").count() == 2
    page.evaluate("seek(35, false)")
    assert "Echo" not in page.inner_text("#nowfx") and page.locator("#booth .desk .lamp.lit[data-l=bfx0]").count() == 0


def test_the_choice_is_remembered_and_mixreplay_is_the_default(pages):
    page = pages(2)
    assert [page.input_value("#gearPlayer"), page.input_value("#gearMixer")] == ["mixreplay", "mixreplay"]
    assert page.eval_on_selector_all("#gearPlayer option", "l => l.map(o => o.value)") == PLAYERS
    assert page.eval_on_selector_all("#gearMixer option", "l => l.map(o => o.value)") == ["mine", *MIXERS, *RIGS]
    assert page.eval_on_selector("#gearMixer option[value=mine]", "o => o.disabled && o.hidden")      # no se sabe qué usa
    page.select_option("#gearPlayer", "cdj3000")
    page.select_option("#gearMixer", "x96")
    page.reload()
    page.wait_for_function("LOADED !== null")
    assert [page.input_value("#gearPlayer"), page.input_value("#gearMixer")] == ["cdj3000", "x96"]
    assert page.locator("#booth svg[aria-label='Xone:96']").count() == 1
    assert page.locator("#booth svg[aria-label='CDJ-3000']").count() == 2
    # Algo guardado que ya no existe no deja la página sin mesa
    page.evaluate("localStorage.setItem('mixreplay.equipment', '{\"player\": \"nada\", \"mixer\": 3}')")
    page.reload()
    page.wait_for_function("LOADED !== null")
    assert page.input_value("#gearMixer") == "mixreplay" and page.locator("#booth .desk .strip").count() == 2


def test_the_wave_of_each_track_is_on_its_player(pages):
    page = pages(2)
    inked = "l => l.map(c => { const d = c.getContext('2d').getImageData(0, 0, c.width, c.height).data; let n = 0; for (let i = 0; i < d.length; i += 4) if (d[i + 3] && d[i] + d[i + 1] + d[i + 2] > 200) n++; return n > c.width * 4; })"
    for player in PLAYERS:
        page.select_option("#gearPlayer", player)
        page.wait_for_function(f"JSON.stringify(({inked})([...document.querySelectorAll('#booth .deck canvas')])) === '[true,true]'",
                               timeout=5000)


def test_only_a_player_that_shares_its_side_shrinks(pages):
    page = pages(2)
    page.select_option("#gearPlayer", "nxs2")
    assert page.locator("#booth .deck.mini").count() == 0
    page = pages(4)
    page.select_option("#gearPlayer", "nxs2")
    assert page.eval_on_selector_all("#booth .deck.mini", "l => l.map(e => e.dataset.k).sort()") == ["2", "3"]


# El vídeo del resumen no puede usar el SVG de la página: booth.js lo pinta en un canvas. Se compara, pieza a pieza, con lo
# que dibuja el navegador: devuelve la diferencia media (0-255) y la parte de los píxeles que no se parecen.
COMPARE = """async ([png, box, what]) => {
  const im = new Image(); im.src = 'data:image/png;base64,' + png; await im.decode();
  const w = im.width, h = im.height, make = () => { const c = document.createElement('canvas'); c.width = w; c.height = h; const g = c.getContext('2d', {willReadFrequently: true}); g.fillStyle = '#0D0D0F'; g.fillRect(0, 0, w, h); return g; };
  const a = make(), b = make(), p = Booth.painter({count: MIX.decks, has: MIX.has, ...GEAR});
  a.drawImage(im, 0, 0); p.update(mixState(20));
  if (what === 'rig') p.drawWhole(b, box.dx, box.dy, box.h); else if (what === 'desk') p.drawMixer(b, box.dx, box.dy, box.h); else p.drawPlayer(b, 0, box.dx, box.dy, box.h);
  // A un cuarto de tamaño: el suavizado de las letras, que no es igual, deja de contar
  const small = (g) => { const c = document.createElement('canvas'); c.width = w >> 2; c.height = h >> 2; const q = c.getContext('2d'); q.imageSmoothingQuality = 'high'; q.drawImage(g.canvas, 0, 0, c.width, c.height); return q.getImageData(0, 0, c.width, c.height).data; };
  const x = small(a), y = small(b);
  let sum = 0, off = 0;
  for (let i = 0; i < x.length; i += 4) { const d = (Math.abs(x[i] - y[i]) + Math.abs(x[i + 1] - y[i + 1]) + Math.abs(x[i + 2] - y[i + 2])) / 3; sum += d; if (d > 25) off++; }
  return [sum * 4 / x.length, off * 4 / x.length];
}"""


def test_the_video_draws_the_same_equipment_as_the_page(pages):
    page = pages(4, 1920, 960)
    page.add_style_tag(content="#booth, #booth * { transition: none !important; } #booth .tags { display: none !important; } #mixer, #player { background: #0D0D0F !important; }")
    page.evaluate("document.fonts.ready.then(() => 1)")
    worst = {}
    for player, mixer in [("nxs2", "mixreplay"), ("cdj3000", "a9"), ("sc6000", "v10"), ("nxs2", "x96"), ("nxs2", "x92")]:
        page.select_option("#gearPlayer", player)
        page.select_option("#gearMixer", mixer)
        page.evaluate("seek(20, false)")
        for what, css in (("desk", "#booth .desk svg"), ("deck", "#booth .deck[data-k='0'] .unit svg")):
            r = page.locator(css).first.bounding_box()
            x, y = int(r["x"]), int(r["y"])
            png = page.screenshot(clip={"x": x, "y": y, "width": int(r["width"]), "height": int(r["height"])})
            box = {"dx": r["x"] - x, "dy": r["y"] - y, "h": r["height"]}
            worst[mixer if what == "desk" else player] = page.evaluate(COMPARE, [base64.b64encode(png).decode(), box, what])
    for rig in RIGS:
        page.select_option("#gearMixer", rig)
        page.evaluate("seek(20, false)")
        side, mix = page.evaluate("m => [Booth.MIXERS[m].side.w, document.querySelector('#booth .desk svg').viewBox.baseVal.width]", rig)
        # Pieza a pieza: la página redondea el ancho de cada una a píxeles enteros y el vídeo no
        for n, (css, left) in enumerate(((".wing.w0", 0), (".desk", side), (".wing.w1", side + mix))):
            r = page.locator(f"#booth {css} svg").first.bounding_box()
            x, y = int(r["x"]), int(r["y"])
            png = page.screenshot(clip={"x": x, "y": y, "width": int(r["width"]), "height": int(r["height"])})
            scale = min(r["height"] / 400, r["width"] / (mix if n == 1 else side))
            box = {"dx": r["x"] - x - left * scale, "dy": r["y"] - y + (r["height"] - 400 * scale) / 2, "h": 400 * scale}
            worst[f"{rig} {n}"] = page.evaluate(COMPARE, [base64.b64encode(png).decode(), box, "rig"])
    # La media cambia de 1 a 2,8 con el mismo dibujo, según dónde caigan los píxeles con cada alto de ventana
    assert len(worst) == 8 + 3 * len(RIGS) and all(mean < 3 and off < .02 for mean, off in worst.values()), worst


def test_the_summary_video_uses_the_chosen_equipment(pages):
    page = pages(4, summary=True)
    chosen = "[document.getElementById('sumPlayer').value, document.getElementById('sumMixer').value]"
    url = page.url + "&resumen=1"

    def again():
        page.goto(url)
        page.wait_for_selector("#sumMake:not([disabled])", timeout=20000)
    shot = "document.getElementById('sumCanvas').toDataURL()"
    assert page.evaluate(chosen) == ["mixreplay", ""]                                   # el plato de siempre
    assert page.eval_on_selector_all("#sumPlayer option", "l => l.map(o => o.value)") == PLAYERS
    assert page.eval_on_selector_all("#sumMixer option", "l => l.map(o => o.value)") == ["", *MIXERS, *RIGS]
    for shape in ("story", "square", "wide"):
        page.check(f"[name=sumShape][value={shape}]", force=True)
        seen = set()
        for player, mixer in [("mixreplay", ""), ("mixreplay", "mixreplay"), *[(p, "") for p in PLAYERS[1:]], *[("cdj3000", m) for m in MIXERS]]:
            page.select_option("#sumPlayer", player)
            page.select_option("#sumMixer", mixer)
            seen.add(page.evaluate(shot))
        assert len(seen) == 10, shape                                                   # cada equipo cambia el vídeo
        for rig in RIGS:
            page.select_option("#sumMixer", rig)
            assert page.locator("#sumPlayer").is_hidden()
            seen.add(page.evaluate(shot))
        assert len(seen) == 10 + len(RIGS), shape
        page.select_option("#sumMixer", "x92")
    # Se recuerda para el siguiente resumen, sin cambiar el de la página
    again()
    assert page.evaluate(chosen) == ["cdj3000", "x92"] and page.input_value("#gearMixer") == "mixreplay"
    # Sin elegir nada para el vídeo, el equipo de la página
    page.evaluate("localStorage.removeItem('mixreplay.equipment.video'); localStorage.setItem('mixreplay.equipment', JSON.stringify({player: 'sc6000', mixer: 'a9'}))")
    again()
    assert page.evaluate(chosen) == ["sc6000", "a9"]


SHOWN = "[GEAR.player, GEAR.mixer, document.getElementById('gearMixer').selectedOptions[0].text]"


@pytest.mark.parametrize("equipment, extra, player, mixer, text", [
    ("", {"gear": ["DDJ-FLX4", "2 - DDJ-FLX4 [0]"]}, "mixreplay", "flx4", "Equipo del DJ: DDJ-FLX4"),       # conectada al grabar
    ("DDJ-400", {"gear": ["Altavoces (DDJ-FLX6)"]}, "mixreplay", "flx6", "Equipo del DJ: DDJ-FLX6"),       # manda lo que usó esa vez
    ("Pioneer DJ DDJ-400", {}, "mixreplay", "d400", "Equipo del DJ: DDJ-400"),                             # la del perfil
    ("CDJ XDJ DJM", {}, "cdj3000", "a9", "Equipo del DJ: DJM-A9"),
    ("Allen & Heath Xone:96", {}, "mixreplay", "x96", "Equipo del DJ: Xone:96"),
    ("Hercules", {"gear": []}, "mixreplay", "mixreplay", "MixReplay"),                                     # sin dibujo suyo
])
def test_the_page_wears_the_equipment_of_the_dj(pages, equipment, extra, player, mixer, text):
    page = pages(2, equipment=equipment, **extra)
    assert page.evaluate(SHOWN) == [player, mixer, text]


def test_what_the_user_chooses_wins_until_they_go_back(pages):
    page = pages(2, equipment="DDJ-FLX4")
    page.select_option("#gearMixer", "v10")
    page.reload()
    page.wait_for_function("LOADED !== null")
    assert page.evaluate(SHOWN) == ["mixreplay", "v10", "DJM-V10"]
    page.select_option("#gearMixer", "mine")
    page.reload()
    page.wait_for_function("LOADED !== null")
    assert page.evaluate(SHOWN)[1] == "flx4"


def test_every_controller_of_the_profile_is_recognised(pages):
    from rkbx_practice.devices import COMMON_CONTROLLERS
    page = pages(2)
    known = page.evaluate("l => l.map(n => { const g = Booth.match([n]); return g && g.mixer; })", COMMON_CONTROLLERS)
    assert [c for c, m in zip(COMMON_CONTROLLERS, known) if m is None] == ["Numark", "Hercules", "Otra"]
    assert {m for m in known if m} == {*MIXERS[1:], *RIGS}


def test_a_two_channel_controller_shows_the_deck_in_use(pages):
    """Con 4 decks en el programa, una DDJ-FLX4 enseña a cada lado el que suena: aquí, a la izquierda, el 3."""
    page = pages(4)
    page.select_option("#gearMixer", "flx4")
    middle = "[...document.querySelectorAll('#booth .wing [data-t=deck]')].map(e => e.textContent)"
    assert page.evaluate(middle) == ["1", "2"]
    page.evaluate("for (const r of MIX.rows) { Object.assign(r.d[2], r.d[0], {low: 1}); r.d[0] = {...r.d[0], playing: false, fader: 0}; } draw()")
    assert page.evaluate(middle) == ["3", "2"]
    knob = page.locator("#booth .desk .kn[data-k='0'][data-key='low']")
    assert knob.locator("title").text_content() == "Deck 3 · LOW 100 %"
    assert page.locator("#booth .deck").count() == 4 and page.locator("#booth .deck.idle[data-k='3']").count() == 1


def test_booth_texts_have_both_languages():
    body = (REVIEW / "booth.js").read_text(encoding="utf-8")
    en, es = re.search(r"const T = EN \? \{(.*?)\}\s*: \{(.*?)\};", body, re.S).groups()
    keys = [re.findall(r'(\w+): "', part) for part in (en, es)]
    assert keys[0] == keys[1] and len(keys[0]) > 5


def test_jumps_and_pads_are_shown_and_still_fit(pages):
    page = pages(2, 1366, 650, jumps=[
        {"at": START + "08", "deck": 1, "track_id": "1", "kind": "hot_cue", "pad": 3, "beats": 16.0, "from_s": 8, "to_s": 40},
        {"at": START + "12", "deck": 2, "track_id": "2", "kind": "beat_jump", "pad": 2, "beats": -4.0, "from_s": 12, "to_s": 10}],
        pad_fx=[{"start": START + "18", "end": START + "24", "duration_s": 6, "deck": 1, "track_id": "1", "pad": 18}])
    text = page.inner_text("#events")
    assert "Hot cue 3 · deck 1" in text and "Beat jump −4 · deck 2" in text and "Pad FX 2 (banco 2) · deck 1" in text
    assert "Pad FX 2 (banco 2)" in page.inner_text("#nowfx")
    frames(page)
    assert page.evaluate(OUTSIDE) == []
    page.uncheck("#lg-jump input")
    assert "Hot cue 3" not in page.inner_text("#events")


def test_every_active_effect_is_shown_and_buttons_only_when_pressed(pages):
    """Pedido del usuario: los seis efectos de FX1 y FX2, y los botones como evento, no fijos."""
    fx = lambda slot, name, a, b, deck: {"start": START + a, "end": START + b, "duration_s": int(b) - int(a), "fx": name, "slot": slot,      # noqa: E731
                                         "beats": ["1/2"], "channel": str(deck), "deck": deck, "track_id": str(deck), "level_max": .5}
    page = pages(2, 1366, 650, beat_fx=[fx("FX1-1", "Echo", "05", "09", 1), fx("FX1-3", "Spiral", "16", "26", 1), fx("FX2-2", "Rev Roll", "18", "24", 1)],
                 buttons=[{"at": START + "12", "deck": 2, "track_id": "2", "button": "sync", "on": True},
                          {"at": START + "14", "deck": 1, "track_id": "1", "button": "master", "on": True}])
    text = page.inner_text("#events")
    assert "FX1-3 Spiral" in text and "FX2-2 Rev Roll" in text and "SYNC encendido · deck 2" in text and "MASTER · deck 1" in text
    now = page.inner_text("#nowfx")                                        # segundo 20: suenan los dos a la vez
    assert "FX1-3 Spiral" in now and "FX2-2 Rev Roll" in now and "FX1-1" not in now and "SYNC" not in now
    assert page.evaluate("events.filter((e) => e.kind === 'beatfx').map((e) => e.line)") == [0, 0, 1]
    tags = "[...document.querySelectorAll('#booth .deck .tags')].map((e) => [...e.children].map((b) => b.textContent))"
    assert page.evaluate(tags)[0][:2] == ["FX1-3 Spiral", "FX2-2 Rev Roll"]
    frames(page)
    assert page.evaluate(OUTSIDE) == []
    at = lambda t: page.evaluate("(t) => { seek(t); return $('nowfx').innerText + '|' + document.querySelector('#booth').innerText; }", t)     # noqa: E731
    assert "SYNC" not in at(11) and "SYNC encendido · deck 2" in at(12.5) and "SYNC" not in at(15.8)
    page.uncheck("#lg-button input")
    assert "SYNC" not in page.inner_text("#events")


def test_effects_are_marked_only_while_the_deck_is_heard(pages):
    """Pedido del usuario: sin el fader subido no se marcan ni el Beat FX ni el COLOR."""
    iv = lambda a, b, **kw: {"start": START + a, "end": START + b, "duration_s": int(b) - int(a), "track_id": "1", **kw}      # noqa: E731
    page = pages(4, beat_fx=[iv("05", "09", fx="Filter", slot="FX2-1", beats=["1"], channel="3", deck=3, level_max=.5),
                             iv("10", "30", fx="Reverb", slot="FX4-3", beats=[], channel="1+3", deck=None, level_max=.5)],
                 color_fx=[iv("06", "26", deck=1, fx="Filter", side="high", depth_max=.6), iv("06", "26", deck=4, fx="Filter", side="low", depth_max=.6)],
                 pad_fx=[iv("06", "08", deck=3, pad=2)])
    got = "events.filter((e) => ['beatfx', 'colorfx', 'padfx'].includes(e.kind)).map((e) => [e.kind, Math.round(e.t), Math.round(e.end), e.deck])"
    assert page.evaluate(got) == [["colorfx", 6, 26, 1], ["beatfx", 10, 30, 1]]              # los decks 3 y 4 están bajados
    assert page.evaluate("events.find((e) => e.kind === 'beatfx').d.channel") == "1"
    assert "FX4-3 Reverb" in page.inner_text("#events")                                     # Mixxx tiene cuatro unidades
    assert "1 Beat FX · 1 Color FX" in page.inner_text("#info") and page.locator("#lg-padfx").is_hidden()
    # el fader del deck 1 sube en el segundo 20 (y un fader cut no parte el efecto): se marca desde ahí
    page.evaluate("for (const r of MIX.rows) r.d[0].fader = r.t < 20 || (r.t > 22 && r.t < 22.5) ? 0 : 1; buildEvents(); draw()")
    assert page.evaluate(got) == [["beatfx", 20, 30, 1], ["colorfx", 20, 26, 1]]
    page.evaluate("seek(15)")
    assert "Reverb" not in page.inner_text("#nowfx") and "Filter" not in page.inner_text("#nowfx")
    assert page.evaluate("mixState(15).fx.on") is False and page.evaluate("mixState(21).fx.on") is True


def test_the_waveform_is_one_row_per_deck_with_each_song(pages):
    """Pedido del usuario: las ondas de cada canción, apiladas, en lugar de la onda de la grabación."""
    page = pages(4, 1493, 672)
    assert page.evaluate("LANES.map((l) => l.k + 1)") == [1, 2]            # solo los decks que se oyeron
    assert page.evaluate("LANES.map((l) => l.songs.map((s) => name(s.tr)))") == [["DJ – Tema 1"], ["DJ – Tema 2"]]
    # El fader del deck 1 sube de 0 a 1: lo que se oye de su tema (opaco; lo demás, tenue) crece con él
    color = """([deck, t]) => { const s = strips.get($('overview')), g = s.cv.getContext('2d'), h = s.cv.height / LANES.length;
      const x = Math.round(t / duration * s.cv.width), d = g.getImageData(x, Math.round(deck * h), Math.round(s.cv.width / 8), Math.floor(h)).data; let n = 0;
      for (let i = 0; i < d.length; i += 4) if (d[i + 3] > 200) n++; return n; }"""
    early, late = (page.evaluate(color, [0, t]) for t in (5, 35))
    assert late > early * 2 > 0
    # Un clic en cualquier fila lleva a ese momento, y el aviso dice qué canción es
    box = page.locator("#overview").bounding_box()
    page.mouse.move(box["x"] + box["width"] * .5, box["y"] + box["height"] * .75)
    assert "Deck 2: DJ – Tema 2" in page.get_attribute("#overview", "title")
    page.mouse.click(box["x"] + box["width"] * .25, box["y"] + box["height"] * .75)
    assert page.evaluate("now()") == pytest.approx(10, abs=.3)


def test_old_sessions_keep_the_waveform_of_the_recording(pages):
    page = pages(2)
    page.evaluate("MIX.waves = {}; buildLanes(); draw()")
    assert page.evaluate("LANES") is None
    assert page.evaluate("""() => { const c = $('overview'), d = c.getContext('2d').getImageData(c.width * .8, c.height / 2, 1, 1).data; return d[3]; }""") > 0
