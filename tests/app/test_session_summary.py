"""Resumen de la sesión en vídeo (review/summary.js y el servidor de revisión)."""

import json
import shutil
import subprocess
import urllib.error
import urllib.request
import wave
from pathlib import Path

import numpy as np
import pytest

from rkbx_practice.review import ReviewServer

ROOT = Path(__file__).resolve().parents[2]
REVIEW = ROOT / "src" / "rkbx_practice" / "review"
STEM = "session-20261227-200000"
RATE = 8000


def test_video_module_is_the_same_as_in_mixlight():
    """MixReplay se instala sin Mixlight: lleva su copia. Un cambio en uno va en los dos."""
    assert (REVIEW / "video.js").read_text(encoding="utf-8") == \
        (ROOT / "src" / "rkbx_lights" / "web" / "video.js").read_text(encoding="utf-8")


def test_summary_files_are_packaged():
    for f, text in (("cloud/Dockerfile", "src/rkbx_practice/review/{}"), ("packaging/rkbx_practice.spec", "rkbx_practice/review/{}")):
        body = (ROOT / f).read_text(encoding="utf-8")
        assert all(text.format(n) in body for n in ("booth.js", "summary.js", "video.js")), f


# ------------------------------------------------------------ elección de los trozos (Node)
NODE = shutil.which("node")
HARNESS = """
import * as M from "./summary.mjs";
const out = {};
// 5 temas de 60 s, cada uno con su drop a los 30 s; el tercero, flojo, y un sexto que suena 4 s
const E = (t) => { const i = Math.floor(t / 60); return i > 4 ? 200 : t % 60 < 30 ? 60 : i === 2 ? 130 : 200 + i * 5; };
const peaks = Uint8Array.from({length: 304 * 20}, (_, i) => E(i / 20));
const marks = [0, 60, 120, 180, 240, 300].map((t, i) => ({t, name: `T${i}`, bpm: 120}));
const map = M.songsOf({duration: 304, mix: null, peaks, peaksPerS: 20, marks});
const show = (total, min) => M.arrange(map, M.autoPick(map, total, min), total).map((c) => [c.song.title, c.start, c.len, c.drop]);
out.a = show(30, 5); out.b = show(30, 10); out.c = show(60, 5); out.d = show(60, 10);
out.short = M.arrange(map, M.autoPick(map, 30, 10), 15).map((c) => [c.song.title, c.start, c.len]);
const picks = M.autoPick(map, 30, 10);
picks[0].start = 1000; out.moved = M.arrange(map, picks, 30)[0].start;
out.allot = [M.allot(60, [100, 100, 5]), M.allot(30, [4, 4])];
out.none = M.arrange(map, M.autoPick({...map, songs: []}, 30, 5), 30).map((c) => [c.start, c.len]);
// audio: bombo cada 0,5 s desde 0,2 s, en temas a 120 BPM; cada corte tiene que caer en un golpe
const song = (from, len) => { const n = Math.round(len * M.RATE), x = new Float32Array(n); for (let i = 0; i < n; i++) { const p = ((from + i / M.RATE - 0.2) % 0.5 + 0.5) % 0.5; x[i] = 0.3 * Math.exp(-p * 30) * (Math.sin(2 * Math.PI * 60 * p) + 0.6 * Math.sin(2 * Math.PI * 300 * p) + 0.4 * Math.sin(2 * Math.PI * 1100 * p)); } return {numberOfChannels: 1, getChannelData: () => x}; };
const asked = [];
const reel = await M.buildReel(M.arrange(map, M.autoPick(map, 30, 5), 30), 30, async (from, len) => { asked.push([from, len]); return song(from, len); });
out.reel = {seconds: reel.seconds, clips: reel.clips.map((c) => [c.from, c.to, c.start]), asked, peak: Math.max(...[0, 10, 20].map((s) => reel.L.subarray(s * M.RATE, (s + 10) * M.RATE).reduce((a, b) => Math.max(a, Math.abs(b)), 0)))};
console.log(JSON.stringify(out));
"""


@pytest.fixture(scope="module")
def result(tmp_path_factory):
    if NODE is None:
        pytest.skip("sin Node")
    d = tmp_path_factory.mktemp("js")
    shutil.copy(REVIEW / "summary.js", d / "summary.mjs")
    (d / "run.mjs").write_text(HARNESS, encoding="utf-8")
    r = subprocess.run([NODE, "run.mjs"], cwd=d, capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def test_picks_the_drops_of_the_tracks_that_fit(result):
    # 30 s con 10 por tema: caben 3 de los 5, los más intensos y en el orden en que sonaron
    assert [c[0] for c in result["b"]] == ["T1", "T3", "T4"]
    # caben 6, pero solo hay 5 temas de más de 5 s (el que sonó 4 s no entra): se reparten el tiempo
    assert [c[0] for c in result["a"]] == ["T0", "T1", "T2", "T3", "T4"]
    assert all(c[2] == pytest.approx(6) for c in result["a"])
    assert all(c[2] == pytest.approx(12) for c in result["c"] + result["d"])
    for clips in (result["a"], result["b"], result["c"]):
        for name, start, length, drop in clips:
            at = int(name[1]) * 60 + 30
            assert drop == pytest.approx(at, abs=0.3)
            # se oye llegar: un compás de antes (2 s a 120 BPM), también en los trozos cortos
            assert start == pytest.approx(at - 2, abs=0.3)


def test_short_parts_are_the_same_moments_as_long_ones(result):
    """Visto por el usuario: con 10 s acertaba y con 5 s salían los peores trozos."""
    assert [(c[0], c[1]) for c in result["short"]] == [(c[0], c[1]) for c in result["b"]]
    assert [c[2] for c in result["short"]] == pytest.approx([5, 5, 5])


def test_moving_a_part_never_leaves_its_track(result):
    assert result["moved"] == pytest.approx(110)            # T1 suena de 60 a 120 y el trozo dura 10 s


def test_short_tracks_give_their_time_to_the_others(result):
    assert result["allot"] == [[27.5, 27.5, 5], [4, 4]]


def test_session_without_known_tracks_uses_parts_of_all_of_it(result):
    assert len(result["none"]) == 6 and result["none"][-1][0] > 250
    assert all(length == pytest.approx(5) for _, length in result["none"])


def test_cuts_fall_on_the_beat_and_the_length_is_exact(result):
    r = result["reel"]
    assert r["seconds"] == 30 and r["clips"][0][0] == 0 and r["clips"][-1][1] == 30
    for i, (a, b, start) in enumerate(r["clips"]):
        assert abs((start - 0.2 + 0.25) % 0.5 - 0.25) < 0.02          # empieza en un golpe del tema
        if i:
            assert a == r["clips"][i - 1][1] and abs((a + 0.25) % 0.5 - 0.25) < 0.01      # y el corte, a tempo
    assert all(length < 70 for _, length in r["asked"])
    assert 0.9 < r["peak"] <= 0.96                                      # al máximo, sin saturar


# ------------------------------------------------------------ servidor del PC
@pytest.fixture
def server(tmp_path):
    t = np.arange(40 * RATE) / RATE
    x = (0.4 * np.sin(2 * np.pi * 110 * t) * 32767).astype("<i2")
    with wave.open(str(tmp_path / f"{STEM}.wav"), "wb") as w:
        w.setnchannels(1), w.setsampwidth(2), w.setframerate(RATE)
        w.writeframes(x.tobytes())
    (tmp_path / f"{STEM}.peaks").write_bytes(bytes([60] * 400 + [220] * 400))
    track = {"id": "1", "title": "Uno", "artist": "DJ", "bpm": 120, "camelot": "8A", "deck": 1}
    (tmp_path / f"{STEM}.json").write_text(json.dumps({
        "started_at": "2026-12-27T20:00:00", "ended_at": "2026-12-27T20:00:40", "name": "Prueba", "source": None,
        "tracks": [{**track, "at": "2026-12-27T20:00:00"}], "transitions": [], "fader_cuts": [], "bass_swaps": [],
        "audio": {"file": f"{STEM}.wav", "peaks_file": f"{STEM}.peaks", "peaks_per_s": 20, "duration_s": 40.0,
                  "started_at": "2026-12-27T20:00:00"}}), encoding="utf-8")
    srv = ReviewServer(tmp_path, port=0)
    srv.start()
    yield srv
    srv.stop()


def _get(url):
    with urllib.request.urlopen(url, timeout=5) as r:
        return r.headers["Content-Type"], r.read()


def test_server_gives_the_clip_and_the_scripts(server):
    pytest.importorskip("soundfile")
    ctype, body = _get(server.url + f"clip/{STEM}?start=10&length=5")
    assert ctype == "audio/wav" and body[:4] == b"RIFF" and len(body) == 44 + 5 * RATE * 2
    for name in ("booth.js", "summary.js", "video.js"):
        ctype, body = _get(server.url + f"review/{name}")
        assert ctype.startswith("text/javascript") and body == (REVIEW / name).read_bytes()
    assert json.loads(_get(server.url + "api/sessions")[1])[0]["can_summary"] is True
    page = _get(server.url)[1].decode()
    assert "{{" not in page and 'content="MixReplay" data-site="mixreplay.com"' in page
    for bad, code in (("review/server.py", 404), ("clip/session-nope", 404), (f"clip/{STEM}?start=500", 422),
                      (f"clip/{STEM}?start=x", 422), (f"clip/{STEM}?length=nan", 422)):
        with pytest.raises(urllib.error.HTTPError) as e:
            urllib.request.urlopen(server.url + bad, timeout=5)
        assert e.value.code == code, bad


def test_summary_opens_put_together_and_can_be_changed(server):
    pytest.importorskip("soundfile")
    sync = pytest.importorskip("playwright.sync_api")
    with sync.sync_playwright() as p:
        try:
            b = p.chromium.launch()
        except Exception:  # noqa: BLE001
            pytest.skip("sin navegador")
        page = b.new_page(viewport={"width": 1366, "height": 768})
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.route("**/fonts.googleapis.com/**", lambda r: r.abort())
        page.goto(server.url + f"?s={STEM}&resumen=1")
        page.wait_for_selector("#sumMake:not([disabled])", timeout=20000)
        assert page.eval_on_selector("#sumList select", "e => e.selectedOptions[0].text") == "DJ - Uno"
        first = page.inner_text("#sumList time")
        assert first.startswith("0:")
        box = page.locator("#sumList canvas").bounding_box()
        page.mouse.click(box["x"] + 5, box["y"] + 10)            # el trozo, al principio del tema
        assert page.inner_text("#sumList time").startswith("0:00")
        page.wait_for_selector("#sumMake:not([disabled])", timeout=20000)
        page.check('[name=sumShape][value=wide]')
        assert page.evaluate("[document.getElementById('sumCanvas').width, document.getElementById('sumCanvas').height]") == [960, 540]
        assert page.is_disabled("#sumAdd") and page.is_disabled("[data-do=del]")     # solo hay un tema
        assert not page.is_visible("#sumGear")                   # sin registro del mezclador no hay equipo que mover
        page.click("#sumClose")
        assert not page.is_visible("#sumDlg") and page.is_visible("#sumOpen")
        assert not errors
        b.close()
