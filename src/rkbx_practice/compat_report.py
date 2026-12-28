"""Aviso al equipo cuando en una versión del programa de DJ no se encuentran los controles (pedido del usuario,
29 diciembre 2026: «para versiones que no encuentran los comandos se me comuniquen internamente»).

Quien lee el programa (``live/sources.py``, ``dj/serato_memory.py``, ``dj/mixxx_memory.py``) llama a :func:`missing`
cada vez que no encuentra algo y a :func:`ok` cuando está todo. Si lo mismo sigue faltando ``CONFIRM_S`` segundos (el
programa puede estar arrancando), se envía una vez a ``POST <cloud.url>/api/v1/compat``, que lo enseña en el panel
(``/admin#versions``). Con ``cloud.report_versions: false`` no se envía nada.

Va el programa, su versión, lo que falta y la versión de la app: ni la cuenta, ni el PC, ni la biblioteca. Hasta que
la app llama a :func:`install` (al empezar la lectura en vivo), las demás funciones no hacen nada.
"""

from __future__ import annotations

import json
import logging
import threading
import time
import urllib.request
from pathlib import Path
from typing import Callable, Iterable
from urllib.parse import urlsplit

from . import paths
from .branding import APP_VERSION, EDITION
from .config import AppConfig

log = logging.getLogger(__name__)

CONFIRM_S = 45.0             # lo que tiene que durar el fallo…
CONFIRM_TIMES = 3            # …y las veces que se tiene que ver
RETRY_S = 600.0              # sin red: se vuelve a probar
MAX_ITEMS = 60
FILE = "compat.local.json"   # lo ya enviado, para no repetirlo


def _post(url: str, data: dict) -> None:
    req = urllib.request.Request(url, json.dumps(data).encode(), method="POST",
                                 headers={"User-Agent": "rkbx-practice", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=10) as r:
        r.read(1000)


class Reporter:
    def __init__(self, cfg: AppConfig, checker: bool = False, clock: Callable[[], float] = time.monotonic,
                 post: Callable[[str, dict], None] | None = None, path: Path | None = None, sync: bool = False):
        base = (cfg.cloud.url or "").rstrip("/")
        u = urlsplit(base)
        safe = u.scheme == "https" or u.hostname in ("127.0.0.1", "localhost")
        self.url = f"{base}/api/v1/compat" if safe and cfg.cloud.report_versions else None
        self.edition = "checker" if checker else EDITION
        self._clock, self._post, self._sync = clock, post, sync
        self._path = path or paths.user_data_dir() / FILE
        self._pending: dict[str, tuple[tuple, float, int]] = {}      # programa → (qué falta, desde cuándo, veces)
        self._sent: set[str] | None = None
        self._busy = False
        self._next = float("-inf")
        self._lock = threading.Lock()

    def ok(self, software: str) -> None:
        with self._lock:
            self._pending.pop(software, None)

    def missing(self, software: str, version: str | None, what: Iterable[str], source: str = "") -> None:
        if self.url is None:
            return
        names = tuple(sorted({str(w)[:80] for w in what}))[:MAX_ITEMS]
        if not names:
            return self.ok(software)
        key, now = (version or "?", names), self._clock()
        with self._lock:
            old, since, times = self._pending.get(software, (None, now, 0))
            if old != key:
                since, times = now, 0
            self._pending[software] = (key, since, times + 1)
            mark = "|".join((software, key[0], APP_VERSION, *names))
            if (now - since < CONFIRM_S or times + 1 < CONFIRM_TIMES or self._busy or now < self._next
                    or mark in self._already()):
                return
            self._busy, self._next = True, now + RETRY_S
        data = {"software": software, "version": key[0], "missing": list(names), "source": source,
                "app": APP_VERSION, "edition": self.edition}
        if self._sync:
            self._send(data, mark)
        else:
            threading.Thread(target=self._send, args=(data, mark), name="compat-report", daemon=True).start()

    def _already(self) -> set[str]:
        if self._sent is None:
            try:
                self._sent = {str(x) for x in json.loads(self._path.read_text(encoding="utf-8"))["sent"]}
            except (OSError, ValueError, KeyError, TypeError):
                self._sent = set()
        return self._sent

    def _send(self, data: dict, mark: str) -> None:
        try:
            (self._post or _post)(self.url, data)
        except Exception as exc:  # noqa: BLE001  (sin red o servidor caído: más tarde)
            log.info("No se pudo avisar de %s %s: %s", data["software"], data["version"], exc)
        else:
            log.info("Avisado: %s %s, sin encontrar %s", data["software"], data["version"], ", ".join(data["missing"]))
            with self._lock:
                self._already().add(mark)
                self._next = float("-inf")
                saved = sorted(self._sent)
            try:
                self._path.parent.mkdir(parents=True, exist_ok=True)
                self._path.write_text(json.dumps({"sent": saved}, ensure_ascii=False), encoding="utf-8")
            except OSError:
                pass
        finally:
            self._busy = False


_reporter: Reporter | None = None


def install(cfg: AppConfig, checker: bool = False) -> None:
    global _reporter
    _reporter = Reporter(cfg, checker)


def missing(software: str, version: str | None, what: Iterable[str], source: str = "") -> None:
    if _reporter is not None:
        try:
            _reporter.missing(software, version, what, source)
        except Exception:  # noqa: BLE001  (un aviso nunca para la lectura)
            log.exception("Aviso de versión")


def ok(software: str) -> None:
    if _reporter is not None:
        _reporter.ok(software)
