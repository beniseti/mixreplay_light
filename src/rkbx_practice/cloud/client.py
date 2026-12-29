"""Cliente de la nube (solo biblioteca estándar: sin dependencias nuevas).

Subida de una sesión en tres pasos (el servidor comprueba plan, cuota y el límite de 3 h):

1. ``POST /api/v1/sessions`` con el JSON de la sesión y el tamaño de cada archivo → URLs de subida.
2. ``PUT`` de cada archivo (audio FLAC, forma de onda, registro del mezclador) a su URL; con
   Cloudflare R2 van directos al almacenamiento.
3. ``POST /api/v1/sessions/<id>/complete``.

El audio se sube siempre **sin pérdida**: si la sesión se grabó en WAV se convierte antes a FLAC
(necesita `soundfile`); OGG (con pérdida) no se admite.

Credenciales: el token de la app (no la contraseña) se guarda en ``config/cloud.local.json``
(fuera de git) junto con las sesiones ya subidas. Se puede revocar desde la web.
"""

from __future__ import annotations

import json
import logging
import os
import platform
import socket
import tempfile
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable
from ..ui.i18n import tr

log = logging.getLogger(__name__)

TIMEOUT_S = 60
CHUNK = 256 * 1024


class CloudError(Exception):
    def __init__(self, message: str, status: int | None = None, data: dict | None = None):
        super().__init__(message)
        self.status, self.data = status, data or {}


def net_reason(exc) -> str:
    """Por qué no se llegó al servidor, sin códigos de Windows («[Errno 11001] getaddrinfo failed»)."""
    reason = getattr(exc, "reason", exc)
    if isinstance(reason, socket.gaierror):
        return tr("no hay conexión a internet")
    if isinstance(reason, TimeoutError):
        return tr("tarda demasiado en contestar")
    if isinstance(reason, ConnectionError):
        return tr("el servidor no contesta")
    return str(reason)


def machine_device_id() -> str:
    """Identificador fijo de este PC: el mismo en la app instalada y desde el código, y tras reinstalar
    (antes era aleatorio y el mismo PC podía ocupar otro hueco de los 2 equipos). Se envía resumido."""
    import hashlib
    import uuid
    raw = None
    try:
        import winreg  # type: ignore[import-not-found]
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Cryptography", 0,
                            winreg.KEY_READ | getattr(winreg, "KEY_WOW64_64KEY", 0)) as k:
            raw = str(winreg.QueryValueEx(k, "MachineGuid")[0])
    except Exception:  # noqa: BLE001  (no es Windows o no se puede leer)
        for f in ("/etc/machine-id", "/var/lib/dbus/machine-id"):
            try:
                raw = Path(f).read_text().strip() or None
            except OSError:
                continue
            if raw:
                break
    if not raw:
        raw = f"{uuid.getnode():012x}-{platform.node()}"
    return hashlib.sha256(f"rkbx-device:{raw}".encode()).hexdigest()[:32]


@dataclass
class Credentials:
    path: Path
    url: str | None = None
    email: str | None = None
    token: str | None = None
    uploaded: dict[str, str] = field(default_factory=dict)   # nombre de la sesión → id en la nube (de esta cuenta)
    others: dict[str, dict] = field(default_factory=dict)    # lo mismo de las otras cuentas usadas en este PC
    device_id: str | None = None     # identificador de este PC (se conserva al salir de la cuenta)
    last_check: float | None = None  # última comprobación correcta de la cuenta (epoch); sin red vale 30 días
    is_admin: bool = False           # cuenta de administrador (ve «Calibrar Rekordbox»); se recuerda sin red
    is_calibrator: bool = False      # calibrador: calibra y envía los offsets para revisión; se recuerda sin red

    @classmethod
    def load(cls, path: str | Path) -> "Credentials":
        path = Path(path)
        c = cls(path)
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            c.url, c.email, c.token = data.get("url"), data.get("email"), data.get("token")
            c.uploaded = dict(data.get("uploaded") or {})
            c.others = dict(data.get("others") or {})
            c.device_id = data.get("device_id")
            lc = data.get("last_check")
            c.last_check = float(lc) if isinstance(lc, (int, float)) else None
            c.is_admin = data.get("is_admin") is True
            c.is_calibrator = data.get("is_calibrator") is True
        except (OSError, ValueError):
            pass
        if not c.device_id:
            c.device_id = machine_device_id()
        return c

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps({"url": self.url, "email": self.email, "token": self.token,
                                   "device_id": self.device_id, "last_check": self.last_check,
                                   "is_admin": self.is_admin, "is_calibrator": self.is_calibrator,
                                   "uploaded": self.uploaded, "others": self.others},
                                  indent=2, ensure_ascii=False),
                       encoding="utf-8")
        try:
            os.chmod(tmp, 0o600)
        except OSError:
            pass
        tmp.replace(self.path)

    def use(self, email: str) -> None:
        """Cambia de cuenta: lo que subió la anterior no está en la nube de esta."""
        old, new = (self.email or "").strip().lower(), email.strip().lower()
        if old and old != new:
            self.others[old] = self.uploaded
            self.uploaded = self.others.pop(new, {})
        self.email = email

    @property
    def logged_in(self) -> bool:
        return bool(self.url and self.token)


class _Reader:
    """Archivo para `urllib` que avisa del progreso al leerse."""

    def __init__(self, path: Path, on_bytes: Callable[[int], None] | None):
        self.f = path.open("rb")
        self.on_bytes = on_bytes

    def read(self, n: int = -1) -> bytes:
        b = self.f.read(CHUNK if n is None or n < 0 else min(n, CHUNK))
        if b and self.on_bytes:
            self.on_bytes(len(b))
        return b

    def close(self) -> None:
        self.f.close()


class CloudClient:
    def __init__(self, url: str, token: str | None = None, opener=None, language: str = "es",
                 timeout: float = TIMEOUT_S):
        if not url:
            raise CloudError(tr("Falta la dirección del servidor (cloud.url en config.json)"))
        self.url = url.rstrip("/")
        self.token = token
        self.timeout = timeout
        self.language = language      # el servidor responde los errores en este idioma (es / en)
        self._open = opener or urllib.request.urlopen

    # ------------------------------------------------------------------ HTTP
    def _request(self, method: str, path: str, body: dict | None = None, auth: bool = True) -> dict:
        data = None if body is None else json.dumps(body).encode()
        headers = {"Accept": "application/json", "User-Agent": "rkbx-practice",
                   "Accept-Language": self.language or "es"}
        if data is not None:
            headers["Content-Type"] = "application/json"
        if auth and self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        req = urllib.request.Request(self.url + path, data=data, method=method, headers=headers)
        try:
            with self._open(req, timeout=self.timeout) as res:
                raw = res.read()
        except urllib.error.HTTPError as exc:
            try:
                payload = json.loads(exc.read().decode() or "{}")
            except ValueError:
                payload = {}
            raise CloudError(payload.get("error") or tr("Error {code} del servidor", code=exc.code),
                             exc.code, payload) from None
        except (urllib.error.URLError, OSError) as exc:
            raise CloudError(tr("No se pudo conectar con {url}: {error}", url=self.url, error=net_reason(exc))) from None
        return json.loads(raw.decode() or "{}")

    def login(self, email: str, password: str, name: str | None = None,
              device_id: str | None = None) -> dict:
        """Conecta este PC (como mucho 2 por cuenta; el mismo PC no ocupa otro hueco)."""
        res = self._request("POST", "/api/v1/auth/token", {
            "email": email, "password": password, "device_id": device_id,
            "name": name or f"App de escritorio ({platform.node() or 'PC'})"}, auth=False)
        self.token = res["token"]
        return res

    def register(self, email: str, password: str, marketing: bool = False) -> dict:
        """Crea la cuenta (aceptando términos, privacidad y la declaración de derechos). ``marketing``:
        aceptó aparte recibir novedades y ofertas por correo.

        Devuelve ``{"ok": True, "confirm_email": bool}``: con ``confirm_email`` hay que abrir el enlace
        del correo antes de poder conectar la app (`login` da 403 ``email_unconfirmed``)."""
        return self._request("POST", "/api/v1/auth/register",
                             {"email": email, "password": password, "accept_terms": True,
                              "marketing": bool(marketing), "from_app": True}, auth=False)

    def resend_confirmation(self, email: str, password: str) -> dict:
        """Vuelve a enviar el correo de confirmación (sin token: con correo y contraseña).

        ``{"ok": True}`` o ``{"ok": True, "confirmed": True}`` si ya estaba confirmada."""
        return self._request("POST", "/api/v1/auth/confirm/resend-login",
                             {"email": email, "password": password}, auth=False)

    def logout(self) -> None:
        try:
            self._request("POST", "/api/v1/auth/logout", {})
        finally:
            self.token = None

    def me(self) -> dict:
        return self._request("GET", "/api/v1/me")

    def set_profile(self, profile: dict) -> dict:
        """Perfil del DJ (decks, controladora, nivel) que se pregunta la primera vez."""
        return self._request("POST", "/api/v1/me/profile", profile)

    def submit_offsets(self, table: dict, note: str = "") -> dict:
        """Envía una tabla de offsets calibrada para que el equipo la revise (calibradores)."""
        from ..branding import APP_VERSION
        return self._request("POST", "/api/v1/offsets/submit",
                             {"offsets": table, "note": note, "app_version": APP_VERSION})

    def sessions(self) -> list[dict]:
        return self._request("GET", "/api/v1/sessions")["sessions"]

    def _put(self, target: dict, path: Path, on_bytes) -> None:
        size = path.stat().st_size
        headers = dict(target.get("headers") or {})
        headers["Content-Length"] = str(size)
        reader = _Reader(path, on_bytes)
        req = urllib.request.Request(target["url"], data=reader, method=target.get("method", "PUT"),
                                     headers=headers)
        try:
            with self._open(req, timeout=max(TIMEOUT_S, 600)) as res:
                res.read()
        except urllib.error.HTTPError as exc:
            reason = _upload_error_reason(exc)
            text = (tr("La subida de {name} falló (error {code}: {reason})", name=path.name, code=exc.code, reason=reason)
                    if reason else tr("La subida de {name} falló (error {code})", name=path.name, code=exc.code))
            raise CloudError(text, exc.code) from None
        except (urllib.error.URLError, OSError) as exc:
            raise CloudError(tr("La subida de {name} se cortó: {error}", name=path.name,
                                error=net_reason(exc))) from None
        finally:
            reader.close()

    # ------------------------------------------------------------------ subida
    def upload(self, json_path: str | Path, progress: Callable[[str, float], None] | None = None) -> dict:
        """Sube una sesión del histórico. Devuelve el resumen del servidor (con `review_url`).

        `progress(texto, fracción 0..1)`."""
        json_path = Path(json_path)
        data = json.loads(json_path.read_text(encoding="utf-8"))
        stem = json_path.stem
        say = progress or (lambda _t, _f: None)
        say(tr("Preparando…"), 0.0)
        files, temp = local_files(json_path, data)
        try:
            meta = {k: {"size": p.stat().st_size} for k, p in files.items()}
            if "audio" in meta:
                meta["audio"]["format"] = "flac"
            try:
                res = self._request("POST", "/api/v1/sessions", {"stem": stem, "session": data, "files": meta})
            except CloudError as exc:
                if exc.status == 409 and exc.data.get("session_id"):
                    return {"id": exc.data["session_id"], "already": True,
                            "review_url": f"{self.url}/r/?s={exc.data['session_id']}"}
                raise
            total = sum(m["size"] for m in meta.values()) or 1
            done = 0

            def on_bytes(n):
                nonlocal done
                done += n
                say(tr("Subiendo… {done:.0f} de {total:.0f} MB", done=done / 1e6, total=total / 1e6),
                    min(0.99, done / total))

            for kind, target in res["uploads"].items():
                self._put(target, files[kind], on_bytes)
            say(tr("Comprobando…"), 0.99)
            out = self._request("POST", f"/api/v1/sessions/{res['id']}/complete", {})
            say(tr("Subida."), 1.0)
            return out
        finally:
            if temp is not None:
                temp.unlink(missing_ok=True)


def _upload_error_reason(exc) -> str:
    """Motivo que da el almacenamiento: JSON del servidor propio o XML de S3/R2 (<Code>, <Message>)."""
    try:
        body = exc.read(4096).decode("utf-8", "replace")
    except Exception:  # noqa: BLE001
        return ""
    try:
        msg = json.loads(body).get("error")
        if msg:
            return str(msg)[:200]
    except (ValueError, AttributeError):
        pass
    import re
    parts = [m.group(1).strip() for tag in ("Code", "Message")
             for m in [re.search(rf"<{tag}>(.*?)</{tag}>", body, re.S)] if m]
    return " · ".join(parts)[:200]


def local_files(json_path: Path, data: dict) -> tuple[dict[str, Path], Path | None]:
    """Archivos de la sesión que se suben, y un temporal si hubo que convertir el audio a FLAC."""
    base = json_path.parent
    files: dict[str, Path] = {}
    temp = None

    def safe(name) -> Path | None:
        if not name or "/" in name or "\\" in name or name.startswith("."):
            return None
        p = base / name
        return p if p.is_file() else None

    audio = data.get("audio") or {}
    a = safe(audio.get("file"))
    if a is not None:
        ext = a.suffix.lower()
        if ext == ".flac":
            files["audio"] = a
        elif ext == ".wav":
            temp = _wav_to_flac(a)
            files["audio"] = temp
        else:
            raise CloudError(tr("El audio está en {ext}, con pérdida: la nube solo admite FLAC o WAV (sin "
                                "pérdida). Cambia audio.format a \"flac\" para las próximas sesiones.", ext=ext))
    p = safe(audio.get("peaks_file"))
    if p is not None:
        files["peaks"] = p
    m = safe(data.get("mixer_file"))
    if m is not None:
        files["mixer"] = m
    return files, temp


def _wav_to_flac(path: Path) -> Path:
    try:
        import soundfile as sf
    except ImportError as exc:
        raise CloudError(tr("Para subir audio WAV hace falta «soundfile» (pip install -e .[audio])")) from exc
    fd, tmp = tempfile.mkstemp(suffix=".flac")
    os.close(fd)
    with sf.SoundFile(str(path)) as src, sf.SoundFile(tmp, "w", samplerate=src.samplerate,
                                                      channels=src.channels, format="FLAC",
                                                      subtype="PCM_16") as dst:
        for block in src.blocks(blocksize=65536, dtype="int16"):
            dst.write(block)
    return Path(tmp)


def credentials_for(cfg) -> Credentials:
    return Credentials.load(cfg.resolve_path(cfg.cloud.credentials_file))


def client_for(cfg, creds: Credentials | None = None) -> CloudClient:
    creds = creds or credentials_for(cfg)
    url = creds.url or cfg.cloud.url
    if not url:
        raise CloudError(tr("Configura la dirección del servidor (cloud.url) o entra con «cloud login --url …»"))
    if not creds.token:
        raise CloudError(tr("No has iniciado sesión en la nube"))
    return CloudClient(url, creds.token, language=getattr(cfg.ui, "language", "es"))


def upload_session(cfg, json_path: str | Path, progress=None) -> dict:
    """Sube una sesión con las credenciales guardadas y recuerda que ya está en la nube."""
    out = client_for(cfg).upload(json_path, progress)
    creds = credentials_for(cfg)            # se vuelven a leer: la subida puede durar minutos
    creds.uploaded[Path(json_path).stem] = out["id"]
    creds.save()
    return out


def refresh_uploaded(cfg) -> dict[str, str]:
    """Pregunta a la nube qué sesiones hay: las que se borraron en la web se pueden volver a subir."""
    rows = client_for(cfg).sessions()
    creds = credentials_for(cfg)
    creds.uploaded = {str(r["stem"]): str(r["id"]) for r in rows}
    creds.save()
    return creds.uploaded
