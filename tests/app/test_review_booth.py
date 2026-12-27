"""La mesa y los reproductores de la página de revisión (review/booth.js): los que elige el usuario."""

import base64
import json
import re
from pathlib import Path

import pytest

from rkbx_practice.review import ReviewServer

REVIEW = Path(__file__).resolve().parents[2] / "src" / "rkbx_practice" / "review"
STEM = "session-20261227-210000"
START = "2026-12-27T21:00:"
PLAYERS = ["mixreplay", "nxs2", "cdj3000", "sc6000"]
MIXERS = ["mixreplay", "a9", "v10", "x96", "x92"]


def _session(folder, decks):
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
    (folder / f"{STEM}.json").write_text(json.dumps({
        "started_at": START + "00", "ended_at": START + "40", "name": "Mesa", "source": None, "mixer_file": f"{STEM}.mix.json",
        "tracks": [{**track, "id": str(n), "title": f"Tema {n}", "deck": n} for n in (1, 2)],
        "transitions": [], "fader_cuts": [], "bass_swaps": [], "loops": [], "color_fx": [],
        "beat_fx": [{"start": START + "10", "end": START + "30", "duration_s": 20, "fx": "Echo", "beats": ["1/2"], "channel": "1",
                     "deck": 1, "level_max": .8}],
        "audio": None}), encoding="utf-8")


@pytest.fixture
def pages(tmp_path):
    """Abre la página de una sesión con el nº de decks y el tamaño que se pidan; al acabar comprueba que no hubo errores."""
    sync = pytest.importorskip("playwright.sync_api")
    _session(tmp_path, 4)
    srv = ReviewServer(tmp_path, port=0)
    srv.start()
    errors = []
    with sync.sync_playwright() as p:
        try:
            b = p.chromium.launch()
        except Exception:  # noqa: BLE001
            srv.stop()
            pytest.skip("sin navegador")

        def open_(decks=4, width=1366, height=650):
            _session(tmp_path, decks)
            page = b.new_context(viewport={"width": width, "height": height}, reduced_motion="reduce").new_page()
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.route("**/fonts.googleapis.com/**", lambda r: r.abort())
            page.goto(srv.url + f"?s={STEM}")
            page.wait_for_function("LOADED !== null")
            page.evaluate("seek(20, false)")
            return page
        yield open_
        b.close()
    srv.stop()
    assert not errors


# Cada mando de una pieza (knob o fader) tiene que quedar dentro de la mesa, y la mesa y los reproductores, sin pisarse
# y a la vista: devuelve lo que se sale.
OUTSIDE = """() => {
  const R = (e) => e.getBoundingClientRect(), box = R(document.getElementById('booth')), bad = [];
  const inside = (e, b, n) => { const r = R(e); if (r.left < b.left - 2 || r.right > b.right + 2 || r.top < b.top - 2 || r.bottom > b.bottom + 2) bad.push([n, [r.left, r.top, r.right, r.bottom].map(Math.round), [b.left, b.top, b.right, b.bottom].map(Math.round)]); };
  const pieces = [...document.querySelectorAll('#booth .deck, #booth .desk')];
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
            page.wait_for_timeout(400)                                     # los reproductores cambian de ancho poco a poco
            assert page.evaluate(OUTSIDE) == [], (size, player, mixer)
            assert page.locator("#booth .deck").count() == decks
        page.context.close()


def test_the_controls_follow_the_session(pages):
    page = pages(2)
    knob = "([k, key]) => { const n = document.querySelector(`#booth .desk .kn[data-k='${k}'][data-key='${key}']`); return [n.querySelector('.ptr').getAttribute('transform'), n.querySelector('title').textContent]; }"
    cap = "() => document.querySelector(\"#booth .desk .fd[data-k='0'] .cap\").getAttribute('transform')"
    for mixer in MIXERS:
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
    assert page.eval_on_selector_all("#gearMixer option", "l => l.map(o => o.value)") == MIXERS
    page.select_option("#gearPlayer", "cdj3000")
    page.select_option("#gearMixer", "x96")
    page.reload()
    page.wait_for_function("LOADED !== null")
    assert [page.input_value("#gearPlayer"), page.input_value("#gearMixer")] == ["cdj3000", "x96"]
    assert page.locator("#booth svg[aria-label='Xone:96']").count() == 1
    assert page.locator("#booth svg[aria-label='CDJ-3000']").count() == 2
    # Algo guardado que ya no existe no deja la página sin mesa
    page.evaluate("localStorage.setItem('mixreplay.gear', '{\"player\": \"nada\", \"mixer\": 3}')")
    page.reload()
    page.wait_for_function("LOADED !== null")
    assert page.input_value("#gearMixer") == "mixreplay" and page.locator("#booth .desk .strip").count() == 2


def test_the_wave_of_each_track_is_on_its_player(pages):
    page = pages(2)
    inked = "l => l.map(c => { const d = c.getContext('2d').getImageData(0, 0, c.width, c.height).data; let n = 0; for (let i = 0; i < d.length; i += 4) if (d[i + 3] && d[i] + d[i + 1] + d[i + 2] > 200) n++; return n > c.width * 4; })"
    for player in PLAYERS:
        page.select_option("#gearPlayer", player)
        page.wait_for_timeout(500)
        assert page.eval_on_selector_all("#booth .deck canvas", inked) == [True, True], player


def test_only_a_player_that_shares_its_side_shrinks(pages):
    page = pages(2)
    page.select_option("#gearPlayer", "nxs2")
    assert page.locator("#booth .deck.mini").count() == 0
    page = pages(4)
    page.select_option("#gearPlayer", "nxs2")
    assert page.eval_on_selector_all("#booth .deck.mini", "l => l.map(e => e.dataset.k).sort()") == ["2", "3"]


def test_booth_texts_have_both_languages():
    body = (REVIEW / "booth.js").read_text(encoding="utf-8")
    en, es = re.search(r"const T = EN \? \{(.*?)\}\s*: \{(.*?)\};", body, re.S).groups()
    keys = [re.findall(r'(\w+): "', part) for part in (en, es)]
    assert keys[0] == keys[1] and len(keys[0]) > 5
