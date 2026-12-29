"""Servidor local de Mixlight en el PC (páginas web de los editores: Escenario y Mis tiras).

Decisión del usuario (13 diciembre 2026): los editores pasan a la web. Las mismas páginas
(`src/rkbx_lights/web/`) las sirve el servidor de `cloud/` en `/mixlight/…` y este servidor en el
PC, con las mismas rutas relativas (CLAUDE.md, sección 19):

- páginas: `/escenario/`, `/tiras/` (`/` lleva al escenario);
- estáticos: `/static/<archivo de web/>` (fx.js, stage3d.js, mixlight.css, vendor/three/…);
- API: `GET /api/info` (`mode: "local"`), `GET/PUT /api/layout` (el JSON de `lights.layout`;
  `PUT …?preview=1` prueba en las luces sin guardar), `GET /api/catalog`, `POST /api/send`
  (probar un efecto en las luces), `GET /api/boards` (buscar placas en la red) y
  `POST /api/boards/blink` (`{"ip": …}`: la placa destella).
- Editor de secuencias (`/efectos/`, `/vista-previa/`): sus rutas (`api/tracks`, `api/show/<id>`,
  `api/analysis/<id>`, `api/audio/<id>`, `api/scenes`) las atiende `editor_api.EditorApi` si existe;
  si devuelve un `Path` como cuerpo, aquí se sirve con peticiones por rangos (`Range`, para el audio).

Seguridad (solo en el PC): escucha en 127.0.0.1; solo acepta peticiones desde 127.0.0.1 con
`Host` local (127.0.0.1/localhost y este puerto: una web cualquiera no puede usar el truco de
cambiar su DNS a 127.0.0.1) y, en PUT/POST, con `Origin` local o con el token de esta sesión
(`?t=…` en la URL que abre la app → cabecera `X-Mixlight-Token`). Así otra página abierta en el
navegador no puede cambiar el montaje ni mandar efectos.

Solo biblioteca estándar (como `review/server.py` y `simulator.py`).
"""

from __future__ import annotations

import json
import logging
import mimetypes
import secrets
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

log = logging.getLogger(__name__)

WEB_DIR = Path(__file__).with_name("web")
PAGES = {"escenario": "escenario.html", "tiras": "tiras.html", "efectos": "efectos.html",
         "vista-previa": "vista-previa.html"}     # las que no existan dan 404
CTYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
          ".css": "text/css; charset=utf-8", ".json": "application/json", ".svg": "image/svg+xml",
          ".png": "image/png", ".woff2": "font/woff2", ".ttf": "font/ttf", ".txt": "text/plain; charset=utf-8"}
MAX_BODY = 512 * 1024
LOCAL_HOSTS = ("127.0.0.1", "localhost", "[::1]")


def in_language(page: bytes, lang: str) -> bytes:
    """La página dice su idioma desde el principio: de ahí salen el menú y los textos."""
    return page.replace(b'<html lang="es"', b'<html lang="en"', 1) if lang == "en" else page


def static_file(rel: str) -> tuple[bytes, str] | None:
    """Archivo de `web/` (sin salir de la carpeta) y su tipo. None si no existe."""
    rel = rel.lstrip("/")
    if not rel or "\\" in rel or any(p in ("", "..") or p.startswith(".") for p in rel.split("/")):
        return None
    path = (WEB_DIR / rel).resolve()
    try:
        path.relative_to(WEB_DIR.resolve())
    except ValueError:
        return None
    if not path.is_file():
        return None
    ctype = CTYPES.get(path.suffix.lower()) or mimetypes.guess_type(path.name)[0] or "application/octet-stream"
    return path.read_bytes(), ctype


def catalog(cfg) -> dict:
    """Catálogo automático de efectos (rkbx_lights/catalog.py si existe)."""
    try:
        from .catalog import build_catalog          # lo crea otro trabajo (CLAUDE.md, sección 19)
    except ImportError:
        build_catalog = None
    if build_catalog is not None:
        try:
            return build_catalog()
        except Exception:  # noqa: BLE001 - un fallo del catálogo no deja la página sin nada
            log.exception("No se pudo crear el catálogo de efectos")
    # TODO: quitar cuando exista rkbx_lights/catalog.py en esta rama.
    from . import layout as L
    return {"effects": {k: dict(v) for k, v in (cfg.lights.effects or {}).items()},
            "shapes": list(L.SHAPES),
            "limits": {"strips_per_board": L.MAX_STRIPS, "segments": L.MAX_SEGMENTS, "leds": L.MAX_LEDS,
                       "zones": L.MAX_ZONES, "boards": L.MAX_BOARDS, "strips": L.MAX_TOTAL_STRIPS},
            "pins": list(L.SAFE_PINS)}


class _QuietServer(ThreadingHTTPServer):
    daemon_threads = True

    def handle_error(self, request, client_address):
        import sys
        if isinstance(sys.exc_info()[1], (ConnectionAbortedError, ConnectionResetError, BrokenPipeError,
                                          TimeoutError)):
            return
        super().handle_error(request, client_address)


class LightsWebServer:
    """Servidor de las páginas de Mixlight en el PC.

    `lights`: el `LightsManager` (o una función que lo devuelve: así no se abre el socket UDP de las
    luces hasta que hace falta). `lang`: idioma de las páginas (`es`/`en`)."""

    def __init__(self, cfg, lights, host: str = "127.0.0.1", port: int | None = None, lang: str = "es",
                 discover=None, send_to=None):
        self.cfg = cfg
        self._lights = lights
        self.addr = (host, int(cfg.lights.web_port if port is None else port))
        self.lang = lang if lang in ("es", "en") else "es"
        self.token = secrets.token_urlsafe(18)
        self._http: ThreadingHTTPServer | None = None
        self._lock = threading.Lock()
        if discover is None:
            from .discovery import discover
        if send_to is None:
            from .discovery import send_to
        self._discover, self._send_to = discover, send_to

    @property
    def lights(self):
        return self._lights() if callable(self._lights) else self._lights

    _editor = None

    def editor(self):
        """API del editor de secuencias (rkbx_lights/editor_api.py), si está instalada."""
        if self._editor is None:
            try:
                from .editor_api import EditorApi
            except ImportError:
                self._editor = False
            else:
                lm = self.lights
                self._editor = EditorApi(lm, getattr(lm, "library", None))
        return self._editor or None

    # --- datos ------------------------------------------------------------------
    def layout_json(self) -> dict:
        from .layout import layout_to_config
        lm = self.lights
        return layout_to_config(lm.layout, lm.stage, lm.controllers, lm.objects)

    def put_layout(self, raw: dict, preview: bool) -> dict:
        from .layout import controllers_from, needs_restart, normalize_layout, stage_objects, stage_size
        if not isinstance(raw, dict) or not isinstance(raw.get("strips"), list) or not raw["strips"]:
            raise ValueError("el montaje no tiene tiras")
        lm = self.lights
        controllers = controllers_from(raw, self.cfg.lights.esp32_ip)
        strips = normalize_layout(raw)
        restart = needs_restart(lm.layout, strips)
        if preview and restart:
            # Probar no reinicia las luces: con pines o nº de tiras nuevos, hasta «Guardar» no se envía.
            return {"ok": True, "sent": False, "restart": True, "saved": False}
        with self._lock:
            sent = bool(lm.set_layout(strips, save=not preview, stage=stage_size(raw), controllers=controllers,
                                      objects=stage_objects(raw)))
        return {"ok": True, "sent": sent, "restart": restart, "saved": not preview, "layout": self.layout_json()}

    def send(self, cmd: dict) -> bool:
        from .commands import LightCommand
        if not isinstance(cmd, dict) or not isinstance(cmd.get("fx"), str) or not cmd["fx"].strip():
            raise ValueError("falta «fx»")
        if cmd["fx"] in ("layout", "map", "hello"):
            raise ValueError("el montaje se cambia con api/layout")
        params = {k: v for k, v in cmd.items() if k != "fx"}
        return bool(self.lights.sender.send(LightCommand(cmd["fx"].strip(), params)))

    def boards(self) -> list[dict]:
        found = self._discover(self.cfg.lights.esp32_port, timeout=1.2)
        return [{"id": b.id, "ip": b.ip, "host": b.host, "strips": b.strips, "zones": b.zones,
                 "ap": b.access_point, "net": b.net} for b in found]

    def blink(self, ip: str) -> bool:
        import ipaddress
        from .commands import LightCommand
        ipaddress.ip_address(ip)                         # solo IPs (las que devuelve «Buscar placas»)
        cmd = LightCommand("strobe", {"color": "blanco", "hz": 4, "dur_ms": 3000, "zones": "all"})
        return bool(self._send_to(ip, self.cfg.lights.esp32_port, cmd.to_json()))

    def info(self) -> dict:
        return {"mode": "local", "logged_in": False, "can_send": True, "lang": self.lang}

    # --- HTTP ---------------------------------------------------------------------
    def _handler(self):
        srv = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, fmt, *args):
                log.debug("mixlight http: " + fmt, *args)

            def _send(self, code: int, body: bytes, ctype: str, extra: dict | None = None) -> None:
                self.send_response(code)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self.send_header("X-Content-Type-Options", "nosniff")
                self.send_header("Referrer-Policy", "no-referrer")
                for k, v in (extra or {}).items():
                    self.send_header(k, v)
                self.end_headers()
                if self.command != "HEAD":
                    self.wfile.write(body)

            def _json(self, code: int, obj) -> None:
                self._send(code, json.dumps(obj, ensure_ascii=False).encode("utf-8"), "application/json")

            def _host_ok(self) -> bool:
                if self.client_address[0] not in ("127.0.0.1", "::1"):
                    return False
                host = (self.headers.get("Host") or "").strip().lower()
                port = srv.addr[1]
                return host in {f"{h}:{port}" for h in LOCAL_HOSTS}

            def _write_ok(self, query: dict) -> bool:
                """PUT/POST: Origin local o el token de esta sesión."""
                origin = (self.headers.get("Origin") or "").strip().lower()
                port = srv.addr[1]
                local = {f"http://{h}:{port}" for h in LOCAL_HOSTS}
                if origin and origin != "null" and origin not in local:
                    return False                          # otra web: nunca
                token = self.headers.get("X-Mixlight-Token") or (query.get("t") or [""])[0]
                return origin in local or secrets.compare_digest(str(token), srv.token)

            def _body(self):
                length = int(self.headers.get("Content-Length", "0") or 0)
                if length > MAX_BODY:
                    raise ValueError("demasiado grande")
                data = self.rfile.read(length) if length else b"{}"
                return json.loads(data or b"{}")

            def _route(self, method: str) -> None:
                parts = urlsplit(self.path)
                path, query = parts.path, parse_qs(parts.query)
                if not self._host_ok():
                    self._send(403, b"solo desde este PC", "text/plain; charset=utf-8")
                    return
                if method in ("PUT", "POST", "DELETE") and not self._write_ok(query):
                    self._json(403, {"error": "origen no permitido"})
                    return
                try:
                    self._dispatch(method, path, query)
                except (ValueError, TypeError) as exc:
                    self._json(400, {"error": str(exc)})
                except Exception as exc:  # noqa: BLE001 - la página recibe el error, la app sigue
                    log.exception("Mixlight: error en %s %s", method, path)
                    self._json(500, {"error": f"{type(exc).__name__}: {exc}"})

            def _dispatch(self, method: str, path: str, query: dict) -> None:
                if method in ("GET", "HEAD"):
                    if path == "/":
                        q = urlsplit(self.path).query
                        self._send(302, b"", "text/plain", {"Location": "/escenario/" + (f"?{q}" if q else "")})
                        return
                    name = path.strip("/")
                    if name == "simulador":           # el menú común lleva aquí: se arranca y se abre
                        try:
                            url = srv.lights.start_simulator()
                        except Exception:  # noqa: BLE001
                            url = None
                        if url:
                            self._send(302, b"", "text/plain", {"Location": url})
                            return
                    if name in PAGES:
                        if not path.endswith("/"):
                            q = urlsplit(self.path).query
                            self._send(301, b"", "text/plain", {"Location": f"/{name}/" + (f"?{q}" if q else "")})
                            return
                        got = static_file(PAGES[name])
                        if got:
                            self._send(200, in_language(got[0], srv.lang), got[1])
                            return
                    if path.startswith("/static/"):
                        got = static_file(path[len("/static/"):])
                        if got:
                            self._send(200, got[0], got[1])
                            return
                    if path == "/api/info":
                        self._json(200, srv.info())
                        return
                    if path == "/api/layout":
                        self._json(200, srv.layout_json())
                        return
                    if path == "/api/catalog":
                        self._json(200, catalog(srv.cfg))
                        return
                    if path == "/api/boards":
                        self._json(200, {"boards": srv.boards()})
                        return
                elif method == "PUT" and path == "/api/layout":
                    preview = (query.get("preview") or ["0"])[0] in ("1", "true", "yes")
                    self._json(200, srv.put_layout(self._body(), preview))
                    return
                elif method == "POST" and path == "/api/send":
                    self._json(200, {"ok": srv.send(self._body())})
                    return
                elif method == "POST" and path == "/api/boards/blink":
                    body = self._body()
                    self._json(200, {"ok": srv.blink(str(body.get("ip") or ""))})
                    return
                if path.startswith("/api/"):
                    ed = srv.editor()
                    if ed is not None:
                        body = self._raw_body() if method in ("PUT", "POST", "DELETE") else None
                        got = ed.handle(method if method != "HEAD" else "GET", path[len("/"):], query, body)
                        if got is not None:
                            code, ctype, data = got
                            if isinstance(data, Path):
                                self._send_file(data, ctype)
                            else:
                                self._send(code, data if isinstance(data, bytes) else str(data).encode("utf-8"), ctype)
                            return
                self._json(404, {"error": "no encontrado"})

            def _raw_body(self) -> bytes:
                length = int(self.headers.get("Content-Length", "0") or 0)
                if length > 64 * 1024 * 1024:
                    raise ValueError("demasiado grande")
                return self.rfile.read(length) if length else b""

            def _send_file(self, path: Path, ctype: str) -> None:
                """Archivo con soporte de `Range` (saltar a cualquier punto del audio)."""
                import re
                size = path.stat().st_size
                start, end, code = 0, size - 1, 200
                m = re.match(r"bytes=(\d*)-(\d*)$", (self.headers.get("Range") or "").strip())
                if m and (m.group(1) or m.group(2)) and size:
                    if m.group(1):
                        start = int(m.group(1))
                        end = min(int(m.group(2)), size - 1) if m.group(2) else size - 1
                    else:
                        start = max(0, size - int(m.group(2)))
                    if start > end or start >= size:
                        self._send(416, b"", "text/plain", {"Content-Range": f"bytes */{size}"})
                        return
                    code = 206
                n = end - start + 1 if size else 0
                self.send_response(code)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(n))
                self.send_header("Accept-Ranges", "bytes")
                self.send_header("Cache-Control", "no-store")
                if code == 206:
                    self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
                self.end_headers()
                if self.command == "HEAD":
                    return
                with path.open("rb") as f:
                    f.seek(start)
                    left = n
                    while left > 0:
                        chunk = f.read(min(256 * 1024, left))
                        if not chunk:
                            break
                        self.wfile.write(chunk)
                        left -= len(chunk)

            def do_DELETE(self):  # noqa: N802
                self._route("DELETE")

            def do_GET(self):  # noqa: N802
                self._route("GET")

            def do_HEAD(self):  # noqa: N802
                self._route("HEAD")

            def do_PUT(self):  # noqa: N802
                self._route("PUT")

            def do_POST(self):  # noqa: N802
                self._route("POST")

        return Handler

    # --- ciclo de vida ---------------------------------------------------------------
    def start(self) -> None:
        try:
            self._http = _QuietServer(self.addr, self._handler())
        except OSError:
            if self.addr[1] == 0:
                raise
            log.info("Mixlight: puerto %s ocupado; se usa otro", self.addr[1])
            self._http = _QuietServer((self.addr[0], 0), self._handler())
        self.addr = self._http.server_address[:2]
        threading.Thread(target=self._http.serve_forever, name="mixlight-web", daemon=True).start()

    @property
    def running(self) -> bool:
        return self._http is not None

    def url(self, page: str = "escenario") -> str:
        """Dirección de una página para abrirla en el navegador (con el token de esta sesión)."""
        return f"http://{self.addr[0]}:{self.addr[1]}/{page}/?t={self.token}"

    def stop(self) -> None:
        if self._http is not None:
            self._http.shutdown()
            self._http.server_close()
            self._http = None
