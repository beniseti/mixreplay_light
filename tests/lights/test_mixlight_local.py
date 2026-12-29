"""Mixlight en el PC: servidor local de las páginas (Escenario, Mis tiras), su seguridad, la forma
`vline` (misma geometría que el firmware) y las páginas en un navegador de verdad (Playwright)."""

import http.client
import json
import re
from pathlib import Path

import pytest

from rkbx_practice.config import AppConfig
from rkbx_lights.config import ensure_config
from tests.limits import frames

WEB = Path(__file__).resolve().parents[2] / "src" / "rkbx_lights" / "web"


# --- geometría: tira vertical -----------------------------------------------------------------
def test_vline_is_a_point_seen_from_above_like_the_firmware():
    """Mismos puntos que esp32/test_host/test_core.cpp («tira vertical»)."""
    from rkbx_lights.layout import (StripLayout, layout_command, layout_to_config, normalize_layout,
                                    shape_local, strip_height, strip_path, zone_centers)
    col = StripLayout(12, 3, x=0.3, y=0.6, angle=30.0, length_cm=120, shape="vline", z=1.5)
    for t in (0.0, 0.5, 1.0):
        assert shape_local(col, t, 0.5) == (0.0, 0.0)
    assert zone_centers([col], (1.0, 1.0)) == [300, 300, 300]          # firmware: stageX = 0,3
    assert strip_height(col, 0.0) == 1.5 and abs(strip_height(col, 1.0) - 2.7) < 1e-9
    from dataclasses import replace
    assert abs(strip_height(replace(col, reverse=True), 0.0) - 2.7) < 1e-9   # el cable entra por arriba
    assert len(strip_path(col, (4.0, 3.0))) == 2
    lay = normalize_layout({"strips": [{"leds": 12, "segments": 3, "shape": "vline", "z": 1.5, "length_cm": 120}]})
    assert (lay[0].shape, lay[0].z) == ("vline", 1.5)
    assert normalize_layout(layout_to_config(lay)) == lay
    p = layout_command(lay, (4.0, 3.0)).params["strips"][0]
    assert p["shape"] == "vline" and p["z"] == 0.375 and "bend" not in p   # z en fracción del ancho
    assert normalize_layout({"strips": [{"leds": 5, "segments": 1, "z": -3}]})[0].z == 0.0


def test_cable_between_parts_like_the_firmware():
    """Mismos puntos que test_core.cpp («cable entre partes»): 2 partes de 20 cm con 20 cm de cable,
    centrada en una sala de 1 m → recorrido de 0,2 a 0,8."""
    from rkbx_lights.layout import (StripLayout, layout_command, layout_to_config, led_t, normalize_layout,
                                    path_m, strip_point, zone_centers)
    s = StripLayout(10, 2, x=0.5, y=0.5, length_cm=40, gap_cm=20)
    assert abs(path_m(s) - 0.6) < 1e-9
    assert zone_centers([s], (1.0, 1.0)) == [300, 700]
    assert abs(strip_point(s, led_t(s, 5), (1.0, 1.0))[0] - 0.6) < 1e-9      # 1.ª luz de la 2.ª parte
    assert abs(strip_point(s, led_t(s, 10), (1.0, 1.0))[0] - 0.8) < 1e-9
    lay = normalize_layout({"strips": [{"leds": 10, "segments": 2, "length_cm": 40, "gap_cm": 20}]})
    assert lay[0].gap_cm == 20 and normalize_layout(layout_to_config(lay)) == lay
    assert layout_command(lay, (4.0, 3.0)).params["strips"][0]["gap"] == 0.05   # fracción del ancho
    one = normalize_layout({"strips": [{"leds": 10, "segments": 1, "gap_cm": 20}]})
    assert "gap" not in layout_command(one, (4.0, 3.0)).params["strips"][0]  # una sola parte: no hay cable
    assert "gap_cm" not in layout_to_config(normalize_layout({"strips": [{"leds": 10, "segments": 2}]}))["strips"][0]
    assert normalize_layout({"strips": [{"leds": 10, "segments": 2, "gap_cm": -5}]})[0].gap_cm == 0.0


# --- servidor local ---------------------------------------------------------------------------------
class _Sender:
    def __init__(self):
        self.sent = []

    def send(self, cmd, group=None):
        self.sent.append(cmd)
        return True


@pytest.fixture
def server(library, tmp_path):
    from rkbx_practice.config import load_config
    from rkbx_practice.library.anlz import BeatGridCache
    from rkbx_lights.manager import LightsManager
    from rkbx_lights.discovery import BoardInfo
    from rkbx_lights.webserver import LightsWebServer
    cfg_path = tmp_path / "config.json"
    cfg_path.write_text(json.dumps({"lights": {"events_dir": str(tmp_path / "l")}}), encoding="utf-8")
    cfg = load_config(cfg_path)
    ensure_config(cfg)
    sender = _Sender()
    mgr = LightsManager(cfg, library, BeatGridCache(), sender=sender, analyzer=lambda p: None)
    blinks = []
    srv = LightsWebServer(cfg, mgr, port=0,
                          discover=lambda port, timeout=1: [BoardInfo("a1b2c3", "192.168.1.50", strips=3, net="home")],
                          send_to=lambda ip, port, data: blinks.append((ip, port, json.loads(data))) or True)
    srv.start()
    srv.test_sender, srv.test_blinks, srv.test_dir = sender, blinks, tmp_path
    yield srv
    srv.stop()


def _req(srv, method, path, body=None, headers=None, host=None):
    c = http.client.HTTPConnection(*srv.addr, timeout=5)
    h = {"Host": host or f"127.0.0.1:{srv.addr[1]}"}
    h.update(headers or {})
    data = None
    if body is not None:
        data = json.dumps(body).encode()
        h["Content-Type"] = "application/json"
    c.request(method, path, body=data, headers=h)
    r = c.getresponse()
    out = r.status, dict(r.getheaders()), r.read()
    c.close()
    return out


def _tok(srv):
    return {"X-Mixlight-Token": srv.token}


def test_pages_static_and_info(server):
    st, h, body = _req(server, "GET", "/escenario/")
    assert st == 200 and b"stage3d.js" in body and "text/html" in h["Content-Type"]
    assert _req(server, "GET", "/tiras/")[0] == 200
    st, h, _ = _req(server, "GET", "/tiras")
    assert st == 301 and h["Location"] == "/tiras/"
    st, h, _ = _req(server, "GET", "/?t=abc")
    assert st == 302 and h["Location"] == "/escenario/?t=abc"
    st, h, body = _req(server, "GET", "/static/fx.js")
    assert st == 200 and "javascript" in h["Content-Type"] and b"export class LightFx" in body
    assert _req(server, "GET", "/static/vendor/three/three.module.min.js")[0] == 200
    for bad in ("/static/../webserver.py", "/static/%2e%2e/webserver.py", "/static/.hidden", "/static/"):
        assert _req(server, "GET", bad)[0] == 404
    info = json.loads(_req(server, "GET", "/api/info")[2])
    assert info["mode"] == "local" and info["can_send"] is True and info["lang"] == "es"
    cat = json.loads(_req(server, "GET", "/api/catalog")[2])
    assert any(e["id"] == "wave" for e in cat["effects"])     # catálogo automático (catalog.py)
    assert server.url("tiras").endswith(f"/tiras/?t={server.token}")


def test_layout_get_put_preview_and_save(server):
    lay = json.loads(_req(server, "GET", "/api/layout")[2])
    assert len(lay["strips"]) == 3 and lay["stage"] == {"width_m": 4.0, "depth_m": 3.0}
    lay["strips"][0]["shape"] = "vline"
    lay["strips"][0]["z"] = 1.2
    lay["objects"] = [{"kind": "booth", "x": 0.5, "y": 0.8}]
    st, _, body = _req(server, "PUT", "/api/layout?preview=1", lay, _tok(server))
    r = json.loads(body)
    assert st == 200 and r["sent"] is True and r["saved"] is False
    assert server.test_sender.sent[-1].fx == "layout"
    assert server.test_sender.sent[-1].params["strips"][0]["shape"] == "vline"
    assert not (server.test_dir / "config.local.json").exists()           # probar no guarda
    # pines nuevos o más tiras: probar no envía (el ESP32 se reiniciaría)
    more = json.loads(json.dumps(lay))
    more["strips"].append({"leds": 10, "segments": 2})
    n = len(server.test_sender.sent)
    r = json.loads(_req(server, "PUT", "/api/layout?preview=1", more, _tok(server))[2])
    assert r["restart"] is True and r["sent"] is False and len(server.test_sender.sent) == n
    # guardar
    r = json.loads(_req(server, "PUT", "/api/layout", more, _tok(server))[2])
    assert r["saved"] is True and r["restart"] is True and len(r["layout"]["strips"]) == 4
    saved = json.loads((server.test_dir / "config.local.json").read_text(encoding="utf-8"))
    strips = saved["lights"]["layout"]["strips"]
    assert strips[0]["shape"] == "vline" and strips[0]["z"] == 1.2 and len(strips) == 4
    assert saved["lights"]["layout"]["objects"][0]["kind"] == "booth"
    assert _req(server, "PUT", "/api/layout", {"strips": []}, _tok(server))[0] == 400


def test_send_boards_and_blink(server):
    st, _, body = _req(server, "POST", "/api/send", {"fx": "last", "zones": "3", "color": "blanco"}, _tok(server))
    assert st == 200 and json.loads(body)["ok"] is True
    assert server.test_sender.sent[-1].fx == "last" and server.test_sender.sent[-1].params["zones"] == "3"
    assert _req(server, "POST", "/api/send", {"color": "rojo"}, _tok(server))[0] == 400
    assert _req(server, "POST", "/api/send", {"fx": "layout"}, _tok(server))[0] == 400
    boards = json.loads(_req(server, "GET", "/api/boards")[2])["boards"]
    assert boards == [{"id": "a1b2c3", "ip": "192.168.1.50", "host": "", "strips": 3, "zones": 0,
                       "ap": False, "net": "home"}]
    assert json.loads(_req(server, "POST", "/api/boards/blink", {"ip": "192.168.1.50"}, _tok(server))[2])["ok"]
    assert server.test_blinks[-1][0] == "192.168.1.50" and server.test_blinks[-1][2]["fx"] == "strobe"
    assert _req(server, "POST", "/api/boards/blink", {"ip": "evil.example.com"}, _tok(server))[0] == 400


def test_only_local_host_and_origin_can_change_things(server):
    port = server.addr[1]
    lay = json.loads(_req(server, "GET", "/api/layout")[2])
    # sin token ni Origin: no
    assert _req(server, "PUT", "/api/layout", lay)[0] == 403
    assert _req(server, "POST", "/api/send", {"fx": "flash"})[0] == 403
    # token equivocado: no
    assert _req(server, "POST", "/api/send", {"fx": "flash"}, {"X-Mixlight-Token": "x"})[0] == 403
    # otra web (aunque tuviera el token): no
    assert _req(server, "POST", "/api/send", {"fx": "flash"},
                {"Origin": "https://evil.example.com", "X-Mixlight-Token": server.token})[0] == 403
    # la propia página (mismo origen): sí, también con localhost
    assert _req(server, "POST", "/api/send", {"fx": "flash"}, {"Origin": f"http://127.0.0.1:{port}"})[0] == 200
    assert _req(server, "POST", "/api/send", {"fx": "flash"}, {"Origin": f"http://localhost:{port}"},
                host=f"localhost:{port}")[0] == 200
    # token en la URL (lo pone la app al abrir el navegador)
    assert _req(server, "POST", f"/api/send?t={server.token}", {"fx": "flash"})[0] == 200
    # DNS rebinding: un Host que no es este PC no recibe nada, ni siquiera para leer
    assert _req(server, "GET", "/api/layout", host=f"evil.example.com:{port}")[0] == 403
    assert _req(server, "GET", "/escenario/", host="127.0.0.1:1")[0] == 403


def test_editor_api_is_delegated_and_audio_served_with_ranges(server, tmp_path):
    audio = tmp_path / "a.flac"
    audio.write_bytes(bytes(range(256)) * 4)
    calls = []

    class FakeEditor:
        def handle(self, method, path, query, body):
            calls.append((method, path, body))
            if path == "api/tracks":
                return 200, "application/json", b'{"tracks": []}'
            if path == "api/audio/7":
                return 200, "audio/flac", audio
            if path == "api/scenes" and method == "PUT":
                return 200, "application/json", body
            return None

    server._editor = FakeEditor()
    st, _, body = _req(server, "GET", "/api/tracks")
    assert st == 200 and json.loads(body) == {"tracks": []}
    st, h, body = _req(server, "GET", "/api/audio/7", headers={"Range": "bytes=10-19"})
    assert st == 206 and body == bytes(range(10, 20)) and h["Content-Range"] == "bytes 10-19/1024"
    st, h, body = _req(server, "GET", "/api/audio/7")
    assert st == 200 and len(body) == 1024 and h["Accept-Ranges"] == "bytes"
    assert _req(server, "GET", "/api/audio/7", headers={"Range": "bytes=5000-"})[0] == 416
    assert _req(server, "PUT", "/api/scenes", {"a": 1})[0] == 403                 # también protegido
    st, _, body = _req(server, "PUT", "/api/scenes", {"a": 1}, _tok(server))
    assert st == 200 and json.loads(body) == {"a": 1}
    assert _req(server, "GET", "/api/nada")[0] == 404


def test_clip_of_a_session_for_the_video(server, tmp_path, monkeypatch):
    """El tramo elegido de la grabación, en WAV, para hacer el vídeo de la vista previa."""
    import io
    import numpy as np
    sf = pytest.importorskip("soundfile")
    from rkbx_lights.editor_api import EditorApi
    j = tmp_path / "session-1.json"
    j.write_text(json.dumps({"audio": {"file": "session-1.flac"}}), encoding="utf-8")
    sf.write(tmp_path / "session-1.flac", np.repeat(np.arange(20, dtype="int16") * 1000, 8000), 8000, subtype="PCM_16")
    monkeypatch.setattr(EditorApi, "_session_files", lambda self, sid: (j, j) if sid == "session-1" else None)
    st, h, body = _req(server, "GET", "/api/session/session-1/clip?start=3&length=2")
    data, rate = sf.read(io.BytesIO(body), dtype="int16")
    assert st == 200 and h["Content-Type"] == "audio/wav" and len(data) == 2 * rate and data[0] == 3000
    assert _req(server, "GET", "/api/session/session-1/clip?start=99")[0] == 400
    assert _req(server, "GET", "/api/session/otra/clip")[0] == 404


def test_manager_starts_one_web_server(library, tmp_path):
    from rkbx_practice.library.anlz import BeatGridCache
    from rkbx_lights.manager import LightsManager
    cfg = AppConfig()
    ensure_config(cfg)
    cfg.lights.web_port = 0
    mgr = LightsManager(cfg, library, BeatGridCache(), sender=_Sender(), analyzer=lambda p: None)
    try:
        url = mgr.web_url("tiras", "en")
        assert "/tiras/?t=" in url and mgr.web.lang == "en"
        assert mgr.web_url("escenario").split("/escenario/")[0] == url.split("/tiras/")[0]   # el mismo
    finally:
        mgr.stop_web()
    assert mgr.web is None


def test_simulator_serves_shared_fx_module():
    from rkbx_lights.simulator import LightSimulator
    sim = LightSimulator(udp_port=0, http_port=0)
    sim.start()
    try:
        c = http.client.HTTPConnection(*sim.http_addr, timeout=5)
        c.request("GET", "/static/fx.js")
        r = c.getresponse()
        assert r.status == 200 and b"shapeLocal" in r.read()
        c.request("GET", "/")
        assert b'from "./static/fx.js"' in c.getresponse().read()
    finally:
        sim.stop()


# --- textos de las páginas: todos con traducción ---------------------------------------------------
def _js_dict_keys(src: str) -> set[str]:
    body = src[src.index("export const EN = {"):src.index("\n};")]
    return {json.loads(m.group(1)) for m in re.finditer(r'^\s*("(?:[^"\\]|\\.)*")\s*:', body, re.M)}


def test_every_page_text_has_english_translation():
    en = _js_dict_keys((WEB / "i18n.js").read_text(encoding="utf-8"))
    missing = []
    names = re.search(r"const names = \{([^}]*)\}", (WEB / "fx.js").read_text(encoding="utf-8")).group(1)      # efecto de fondo
    assert set(re.findall(r': "([^"]+)"', names)) | {"apagado"} <= en
    assert {k for k in re.findall(r'\bt\("((?:[^"\\]|\\.)*)"', (WEB / "i18n.js").read_text(encoding="utf-8"))} - {"Texto en español"} <= en
    from rkbx_lights.catalog import PART_NAMES
    editor = (WEB / "editor.js").read_text(encoding="utf-8")
    assert not [n for n in PART_NAMES if f'"{n}": "' not in editor]
    for page in ("escenario.html", "tiras.html", "common.js", "share-stage.js", "../simulator.html"):
        src = (WEB / page).read_text(encoding="utf-8")
        for m in re.finditer(r"<(\w+)[^>]*\sdata-i18n(?=[\s>=])(?:=\"([^\"]*)\")?[^>]*>([^<]*)<", src):
            key = (m.group(2) or m.group(3)).strip()
            if key and key not in en:
                missing.append((page, key))
        for attr in ("data-i18n-title", "data-i18n-ph", "data-i18n-aria"):
            for key in re.findall(attr + r'="([^"]*)"', src):
                if key not in en:
                    missing.append((page, key))
        for key in re.findall(r'\bt\("((?:[^"\\]|\\.)*)"', src):
            if key not in en:
                missing.append((page, key))
        for key in re.findall(r'\["\w+", "[^"]+", "([^"]+)"\]', src):       # formas (escenario)
            if key not in en:
                missing.append((page, key))
    assert not missing, missing


# --- en un navegador de verdad (Playwright, si está) -------------------------------------------
@pytest.fixture
def browser(chromium):
    with chromium() as b:
        yield b


def _open(browser, url):
    page = browser.new_page(viewport={"width": 1280, "height": 860})
    errors = []
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(url)
    return page, errors


def test_escenario_page_in_browser(browser, server):
    page, errors = _open(browser, server.url("escenario"))
    page.wait_for_function("window.mixlightStage !== undefined")
    page.wait_for_timeout(500)
    assert page.locator("#view canvas").count() == 1
    assert page.evaluate("window.mixlightStage.fx.zoneCount") == 3      # 3 tiras de una parte
    page.click("#vtop")
    page.click("#testWave")                                    # anima y manda a las luces
    for _ in range(50):                                        # con el PC cargado tarda más de medio segundo
        if any(c.fx == "wave" for c in server.test_sender.sent):
            break
        page.wait_for_timeout(100)
    assert any(c.fx == "wave" for c in server.test_sender.sent)
    # elegir la tira 1 (centro de la sala) y hacerla vertical
    box = page.locator("#view").bounding_box()
    frames(page)
    page.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] * 0.27)
    page.wait_for_timeout(200)
    assert page.evaluate("window.mixlightStage.selection()") == [["strip", 0]]
    page.click("button[data-shape=vline]")
    page.fill("#height", "150")
    page.dispatch_event("#height", "change")
    page.click("#save")
    page.wait_for_timeout(500)
    saved = json.loads((server.test_dir / "config.local.json").read_text(encoding="utf-8"))
    assert saved["lights"]["layout"]["strips"][0]["shape"] == "vline"
    assert saved["lights"]["layout"]["strips"][0]["z"] == 1.5
    assert not errors, errors


def test_tiras_page_in_browser(browser, server):
    page, errors = _open(browser, server.url("tiras"))
    page.wait_for_selector(".card")
    assert page.locator(".card").count() == 3
    page.click("#add")
    assert page.locator(".card").count() == 4
    page.locator("text=¿Cuántos tiene mi tira?").first.click()
    page.fill("#cLen", "100")
    page.select_option("#cPerM", "60")
    page.dispatch_event("#cLen", "input")
    assert "20" in page.inner_text("#cResult")                   # 1 m × 60 LEDs/m ÷ 3
    page.click("#cUse")
    page.click("#ledClose")
    page.click("#save")
    page.wait_for_timeout(500)
    saved = json.loads((server.test_dir / "config.local.json").read_text(encoding="utf-8"))
    strips = saved["lights"]["layout"]["strips"]
    assert len(strips) == 4 and strips[0]["leds"] == 20 and strips[0]["length_cm"] == 100
    assert {s["segments"] for s in strips} == {1}                # también la tira nueva
    parts = page.locator(".card").first.locator("input[type=number]").nth(1)
    parts.fill("2")
    parts.dispatch_event("change")
    cable = page.locator(".card").first.locator("input[type=number]").last     # cable entre partes
    cable.fill("30")
    cable.dispatch_event("change")
    page.click("#save")
    page.wait_for_timeout(500)
    saved = json.loads((server.test_dir / "config.local.json").read_text(encoding="utf-8"))
    assert saved["lights"]["layout"]["strips"][0]["gap_cm"] == 30
    page.locator("text=¿Cuántos tiene mi tira?").first.click()
    page.click("#tGo")                                           # último punto de la tira 1
    page.wait_for_timeout(400)
    fx = [c.fx for c in server.test_sender.sent]
    assert fx[-1] == "last" and server.test_sender.sent[-1].params["zones"] == "2"
    page.click("#ledClose")
    page.click("text=Buscar placas")
    page.wait_for_selector(".found")
    assert "a1b2c3" in page.inner_text("#foundList")
    page.click("#fOk")
    assert "a1b2c3" in page.inner_text("#boards")
    assert not errors, errors


def test_simulator_page_in_browser(browser):
    from rkbx_lights.simulator import LightSimulator
    sim = LightSimulator(udp_port=0, http_port=0, layout={"strips": [{"leds": 12, "segments": 3, "shape": "vline", "z": 1}]})
    sim.start()
    try:
        page, errors = _open(browser, sim.url)
        page.wait_for_function("document.getElementById('layoutInfo').textContent === '1 tira · 3 partes'")
        page.locator("#tests button").first.click()
        page.wait_for_timeout(500)
        assert not errors, errors
    finally:
        sim.stop()


def test_efectos_and_preview_pages_in_browser(browser, server, tmp_path):
    """Editor de efectos y vista previa: cargan con el escenario 3D sin errores de consola."""
    page, errors = _open(browser, server.url("efectos"))
    page.wait_for_selector("#tracks")
    page.wait_for_selector("#stageBox canvas", state="attached", timeout=20000)
    page.wait_for_timeout(800)
    assert page.locator("#stageBox canvas").count() == 1
    assert not errors, errors
    page, errors = _open(browser, server.url("vista-previa"))
    page.wait_for_selector("#stage canvas", state="attached", timeout=20000)
    page.wait_for_timeout(800)
    assert page.locator("#stage canvas").count() == 1
    assert not errors, errors
