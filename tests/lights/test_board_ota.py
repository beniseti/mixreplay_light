"""Actualización de las placas por Wi-Fi: cliente del PC, orden y página web contra una placa simulada.

La placa simulada sigue `esp32/rkbx_lights/src/ota.cpp`; la firma se calcula aquí aparte, para que un cambio en
un solo lado se note.
"""

import hashlib
import hmac
import json
import re
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from rkbx_lights import ota
from rkbx_lights.discovery import BoardInfo

ROOT = Path(__file__).resolve().parents[2]
FIRMWARE = ROOT / "esp32" / "rkbx_lights"
REAL_BOARD = ota.Board
PASSWORD = "clave-de-prueba-1"


def make_firmware(path: Path, build: str = "aabbccdd", marker: bytes = ota.MARKER) -> Path:
    data = bytearray(b"\xe9" + bytes(range(256)) * 500)
    data[176:180] = bytes.fromhex(build)
    data[60_000:60_000 + len(marker)] = marker
    path.write_bytes(data)
    return path


class FakeBoard:
    def __init__(self, password: str | None = PASSWORD, works: bool = True, supported: bool = True):
        self.key = hashlib.sha256(b"rkbx-luces:" + password.encode()).digest() if password else None
        self.works, self.supported = works, supported
        self.build, self.next_build = "11111111", None
        self.booted = time.monotonic() - 100
        self.nonce, self.granted, self.received = None, None, None
        self.wrong = 0
        board = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def reply(self, status, body, kind="application/json"):
                raw = body if isinstance(body, bytes) else json.dumps(body).encode()
                self.send_response(status)
                self.send_header("Content-Type", kind)
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def do_GET(self):
                if self.path == "/":
                    return self.reply(200, page().encode(), "text/html; charset=utf-8")
                if self.path == "/info":
                    return self.reply(200, board.info())
                if self.path == "/update/nonce" and board.supported:
                    if not board.key:
                        return self.reply(403, {"error": "no_password", "text": "La placa no tiene contraseña"})
                    board.nonce = "ab" * 16
                    return self.reply(200, {"nonce": board.nonce})
                self.reply(404, b"This URI does not exist", "text/html")

            def do_POST(self):
                body = self.rfile.read(int(self.headers["Content-Length"]))
                if self.path == "/update/start":
                    msg = json.loads(body)
                    want = hmac.new(board.key, (board.nonce + msg["sha256"]).encode(), hashlib.sha256).hexdigest()
                    if msg["nonce"] != board.nonce or msg["auth"] != want:
                        board.wrong += 1
                        return self.reply(403, {"error": "password", "text": "Contraseña incorrecta"})
                    board.granted = (msg["sha256"], msg["size"])
                    return self.reply(200, {"ok": True})
                if self.path == "/update":
                    if board.granted != (hashlib.sha256(body).hexdigest(), len(body)):
                        return self.reply(403, {"error": "bad", "text": "Falta el permiso para este archivo"})
                    board.received = body
                    board.booted = time.monotonic()
                    if board.works:
                        board.build = body[176:180].hex()
                    return self.reply(200, {"ok": True})
                self.reply(404, b"", "text/html")

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def info(self):
        out = {"rkbx": "luces", "id": "c03400", "ip": "127.0.0.1", "strips": 4, "zones": 8, "level": 50, "flash": 80}
        if self.supported:
            up = time.monotonic() - self.booted
            out.update(build=self.build, up=int(up),
                       ota="off" if not self.key else "testing" if self.received and up < 0.3 and self.works else "ready")
        return out


@pytest.fixture
def board():
    made = []

    def make(**kw):
        made.append(FakeBoard(**kw))
        return made[-1]
    yield make
    for b in made:
        b.server.shutdown()
        b.server.server_close()


def page() -> str:
    text = (FIRMWARE / "include" / "web_page.h").read_text(encoding="utf-8")
    return re.search(r'R"HTML\((.*)\)HTML"', text, re.S).group(1)


def test_the_marker_is_the_same_everywhere():
    for name in ("src/ota.cpp", "include/web_page.h"):
        assert ota.MARKER.decode() in (FIRMWARE / name).read_text(encoding="utf-8")


def test_update_sends_the_file_and_waits_for_the_new_program(board, tmp_path):
    b, fw = board(), ota.load_firmware(make_firmware(tmp_path / "firmware.bin"))
    client, seen = ota.Board("127.0.0.1", b.port), []
    client.authorize(fw, PASSWORD)
    client.upload(fw, seen.append)
    client.wait_confirmed(fw, "11111111", limit_s=10, every_s=0.1)
    assert b.received == fw.data and b.build == "aabbccdd"
    assert seen[-1] == 1.0 and seen == sorted(seen)


def test_wrong_password_sends_nothing(board, tmp_path):
    b, fw = board(), ota.load_firmware(make_firmware(tmp_path / "firmware.bin"))
    with pytest.raises(ota.UpdateError) as e:
        ota.Board("127.0.0.1", b.port).authorize(fw, "otra-clave-9")
    assert e.value.code == "password" and b.received is None


def test_a_board_without_password_or_with_the_old_program(board, tmp_path):
    fw = ota.load_firmware(make_firmware(tmp_path / "firmware.bin"))
    with pytest.raises(ota.UpdateError) as e:
        ota.Board("127.0.0.1", board(password=None).port).authorize(fw, PASSWORD)
    assert e.value.code == "no_password"
    with pytest.raises(ota.UpdateError, match="USB") as e:
        ota.Board("127.0.0.1", board(supported=False).port).authorize(fw, PASSWORD)
    assert e.value.code == "old"


def test_tells_when_the_board_goes_back_to_the_old_program(board, tmp_path):
    b, fw = board(works=False), ota.load_firmware(make_firmware(tmp_path / "firmware.bin"))
    client = ota.Board("127.0.0.1", b.port)
    client.authorize(fw, PASSWORD)
    client.upload(fw)
    with pytest.raises(ota.UpdateError) as e:
        client.wait_confirmed(fw, "11111111", limit_s=10, every_s=0.1)
    assert e.value.code == "rollback"


def test_other_files_are_rejected(tmp_path):
    with pytest.raises(ota.UpdateError):
        ota.load_firmware(make_firmware(tmp_path / "otro.bin", marker=b"nada"))
    with pytest.raises(ota.UpdateError):
        ota.load_firmware(tmp_path / "no-existe.bin")


def run_command(monkeypatch, b, path, passwords, found=None):
    from rkbx_lights import cli, discovery
    from rkbx_practice.config import load_config
    from types import SimpleNamespace
    import rkbx_lights
    cfg = load_config()
    rkbx_lights.setup(cfg)
    monkeypatch.setattr(ota, "Board", lambda ip: REAL_BOARD(ip, b.port))
    monkeypatch.setattr(discovery, "discover", lambda port, timeout: found or [BoardInfo("c03400", "127.0.0.1")])
    monkeypatch.setattr("getpass.getpass", lambda prompt: passwords.pop(0))
    return cli.cmd_lights_update(cfg, SimpleNamespace(file=str(path), board=None, timeout=1))


def test_the_command_asks_again_after_a_wrong_password(board, tmp_path, monkeypatch, capsys):
    b, path = board(), make_firmware(tmp_path / "firmware.bin")
    passwords = ["mal-escrita", PASSWORD]
    assert run_command(monkeypatch, b, path, passwords) == 0
    assert b.build == "aabbccdd" and b.wrong == 1 and not passwords
    assert "actualizada" in capsys.readouterr().out
    assert run_command(monkeypatch, b, path, []) == 0          # ya lo tiene: ni pregunta
    assert "ya lo tiene" in capsys.readouterr().out


def test_the_board_that_makes_the_wifi_goes_last(board, tmp_path, monkeypatch, capsys):
    b, path = board(), make_firmware(tmp_path / "firmware.bin", build="11111111")
    found = [BoardInfo("aaaaaa", "127.0.0.1", net="master"), BoardInfo("bbbbbb", "127.0.0.1", net="client")]
    assert run_command(monkeypatch, b, path, [], found) == 0
    assert "Placas: bbbbbb, aaaaaa" in capsys.readouterr().out


def test_the_page_of_the_board_updates_it(board, tmp_path):
    sync_api = pytest.importorskip("playwright.sync_api")
    path = make_firmware(tmp_path / "firmware.bin")
    good, bad, off = board(), board(works=False), board(password=None)
    try:
        with sync_api.sync_playwright() as p:
            browser = p.chromium.launch()
            tab = browser.new_page()
            errors = []
            tab.on("pageerror", lambda e: errors.append(str(e)))

            def update(b, file, password):
                tab.goto(f"http://127.0.0.1:{b.port}/")
                tab.click("[data-tab=conf]")
                tab.set_input_files("#otafile", str(file))
                tab.fill("#otapass", password)
                tab.click("#otago")
                tab.wait_for_function("/^[✓✗]/.test(document.getElementById('otast').textContent)", timeout=20000)
                return tab.text_content("#otast")

            for n in (0, 1, 55, 56, 63, 64, 119, 120, 1000):          # el SHA-256 escrito a mano en la página
                data = bytes(i * 7 % 256 for i in range(n))
                assert tab.goto(f"http://127.0.0.1:{good.port}/") and tab.evaluate(
                    "d => hex(sha256(new Uint8Array(d)))", list(data)) == hashlib.sha256(data).hexdigest()
            assert "incorrecta" in update(good, path, "otra-clave-9") and good.received is None
            assert "no es el programa" in update(good, make_firmware(tmp_path / "x.bin", marker=b"nada"), PASSWORD)
            assert "Actualizada" in update(good, path, PASSWORD) and good.received == path.read_bytes()
            assert "de antes" in update(bad, path, PASSWORD)
            tab.goto(f"http://127.0.0.1:{off.port}/")
            tab.click("[data-tab=conf]")
            tab.wait_for_selector("#otaoff", state="visible")
            assert not tab.is_visible("#ota") and not errors
            browser.close()
    except sync_api.Error as e:
        if "Executable doesn't exist" in str(e):
            pytest.skip("sin navegador de Playwright")
        raise
