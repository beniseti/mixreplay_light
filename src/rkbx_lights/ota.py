"""Actualizar por Wi-Fi el programa de las placas ESP32, con contraseña (pedido del usuario, 24 diciembre 2026).

El mismo protocolo que la página de la placa (`esp32/rkbx_lights/include/ota.h`). La contraseña no viaja por
la red: la placa da un número de un solo uso y se le manda una firma de ese número y del archivo. La placa
prueba el programa nuevo unos segundos y, si no funciona o no vuelve a la misma Wi-Fi, vuelve al anterior.
"""

from __future__ import annotations

import hashlib
import hmac
import http.client
import json
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

MARKER = b"RKBX-LUCES-WIFI-UPDATE-1"      # la lleva todo programa que se puede actualizar por Wi-Fi
CHUNK = 16384


class UpdateError(Exception):
    def __init__(self, text: str, code: str = ""):
        super().__init__(text)
        self.code = code


@dataclass(frozen=True)
class Firmware:
    data: bytes
    build: str                              # 8 cifras; cambia cada vez que se compila algo distinto

    @property
    def sha256(self) -> str:
        return hashlib.sha256(self.data).hexdigest()


def load_firmware(path: Path) -> Firmware:
    try:
        data = Path(path).read_bytes()
    except OSError as e:
        raise UpdateError(f"No se puede leer {path}: {e.strerror or e}") from e
    if len(data) < 100_000 or data[0] != 0xE9 or MARKER not in data:
        raise UpdateError(f"{path} no es el programa de la placa, o es uno sin actualización por Wi-Fi")
    return Firmware(data, data[176:180].hex())


def password_key(password: str) -> bytes:
    return hashlib.sha256(b"rkbx-luces:" + password.encode("utf-8")).digest()


def sign(password: str, nonce: str, sha256: str) -> str:
    return hmac.new(password_key(password), (nonce + sha256).encode("ascii"), hashlib.sha256).hexdigest()


class Board:
    """Una placa por HTTP."""

    def __init__(self, ip: str, port: int = 80, timeout: float = 8.0):
        self.ip, self.port, self.timeout = ip, port, timeout

    def _request(self, method: str, path: str, body=None, headers=None, timeout: float | None = None) -> dict:
        conn = http.client.HTTPConnection(self.ip, self.port, timeout=timeout or self.timeout)
        try:
            conn.request(method, path, body=body, headers=headers or {})
            res = conn.getresponse()
            raw = res.read()
        except (OSError, http.client.HTTPException) as e:
            raise UpdateError(f"No hay conexión con la placa ({self.ip})", "offline") from e
        finally:
            conn.close()
        try:
            msg = json.loads(raw)
        except ValueError:
            msg = {}
        if not isinstance(msg, dict) or res.status != 200 or msg.get("error"):
            if res.status == 404:
                raise UpdateError("Su programa es anterior a la actualización por Wi-Fi: esta vez hay que subirlo "
                                  "por USB", "old")
            msg = msg if isinstance(msg, dict) else {}
            raise UpdateError(str(msg.get("text") or f"La placa ha respondido {res.status}"), str(msg.get("error") or ""))
        return msg

    def info(self, timeout: float | None = None) -> dict:
        return self._request("GET", "/info", timeout=timeout)

    def authorize(self, fw: Firmware, password: str) -> None:
        nonce = str(self._request("GET", "/update/nonce").get("nonce") or "")
        body = json.dumps({"nonce": nonce, "sha256": fw.sha256, "size": len(fw.data),
                           "auth": sign(password, nonce, fw.sha256)})
        self._request("POST", "/update/start", body, {"Content-Type": "application/json"})

    def upload(self, fw: Firmware, progress: Callable[[float], None] | None = None) -> None:
        def chunks():
            for at in range(0, len(fw.data), CHUNK):
                yield fw.data[at:at + CHUNK]
                if progress:
                    progress(min(1.0, (at + CHUNK) / len(fw.data)))
        self._request("POST", "/update", chunks(), {"Content-Type": "application/octet-stream",
                                                    "Content-Length": str(len(fw.data))}, timeout=30)

    def wait_confirmed(self, fw: Firmware, old_build: str, limit_s: float = 240, every_s: float = 2) -> None:
        """Espera a que la placa arranque con el programa nuevo y lo dé por bueno."""
        start = time.monotonic()
        while time.monotonic() - start < limit_s:
            time.sleep(every_s)
            try:
                info = self.info(timeout=4)
            except UpdateError:
                continue                     # reiniciándose
            if info.get("build") == fw.build and info.get("ota") != "testing":
                return
            if info.get("build") == old_build and float(info.get("up") or 0) < time.monotonic() - start:
                raise UpdateError("El programa nuevo no ha funcionado: la placa ha vuelto sola al de antes", "rollback")
        raise UpdateError("La placa no responde. Mira si sigue en la misma Wi-Fi", "offline")
