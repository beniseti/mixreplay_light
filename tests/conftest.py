from contextlib import contextmanager
from pathlib import Path

import pytest

from rkbx_practice.config import SessionConfig
from rkbx_practice.library import InMemoryLibrary
from tests import limits

limits.gentle()                    # antes de abrir nada: lo heredan todos los procesos de los tests

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def library() -> InMemoryLibrary:
    return InMemoryLibrary.load_json(FIXTURES / "library.json")


@pytest.fixture
def session_cfg() -> SessionConfig:
    return SessionConfig(optimize_time_budget_s=0.2)


@pytest.fixture(autouse=True)
def _no_real_controllers(monkeypatch):
    """Al grabar se mira qué controladora hay conectada: en los tests, ninguna (y sin abrir PowerShell)."""
    monkeypatch.setattr("rkbx_practice.app.detect_controllers", lambda: None)


@pytest.fixture(autouse=True)
def _no_real_dj_libraries(monkeypatch):
    """Las luces buscan el mismo tema en otros programas instalados: nunca las bibliotecas del PC."""
    try:
        from rkbx_lights import twins
    except ImportError:
        return
    orig = twins.TwinFinder.libraries
    monkeypatch.setattr(twins.TwinFinder, "libraries",
                        lambda self: orig(self) if self._libs is not None else {})


@pytest.fixture(autouse=True)
def _no_real_reports(monkeypatch):
    """Los tests nunca avisan al servidor de verdad de versiones sin leer."""
    from rkbx_practice import compat_report
    monkeypatch.setattr(compat_report, "_post", lambda url, data: None)
    monkeypatch.setattr(compat_report, "_reporter", None)


@pytest.fixture(autouse=True)
def _no_real_dj_process(monkeypatch):
    """Los tests nunca leen la memoria de un programa de DJ abierto en el PC."""
    from rkbx_practice.memory import process

    def attach(name="rekordbox.exe", module_name=None):
        raise process.ProcessNotFound(f"No se encuentra {name} en ejecución")
    monkeypatch.setattr(process, "attach", attach)


# ------------------------------------------------------------------ menos trabajo para el procesador y el disco
@pytest.fixture(autouse=True, scope="session")
def _quick_accounts():
    """Las contraseñas de las cuentas de prueba, sin el coste de verdad (0,1 s de CPU cada una; casi todas las pruebas
    de la web crean alguna), y la base de datos de pruebas sin esperar a que el disco confirme cada cambio."""
    try:
        from rkbx_cloud import security
        from sqlalchemy import event
        from sqlalchemy.engine import Engine
    except ImportError:
        yield
        return

    def no_wait(conn, _record):
        if type(conn).__module__ == "sqlite3":
            conn.execute("PRAGMA synchronous=OFF")
            conn.execute("PRAGMA journal_mode=MEMORY")
    real, security.SCRYPT_N = security.SCRYPT_N, 2 ** 4
    event.listen(Engine, "connect", no_wait)
    yield
    event.remove(Engine, "connect", no_wait)
    security.SCRYPT_N = real


# ------------------------------------------------------------------ navegador (Playwright), uno por archivo de tests
def _light(b):
    """Toda página que se abra en ese navegador dibuja la escena 3D en versión ligera (`limits.LIGHT_3D`)."""
    def adding(make):
        def new(**kw):
            got = make(**kw)
            got.add_init_script(limits.LIGHT_3D)
            return got
        return new
    b.new_context, b.new_page = adding(b.new_context), adding(b.new_page)
    return b


@pytest.fixture(scope="module")
def _playwright():
    sync_api = pytest.importorskip("playwright.sync_api")
    with sync_api.sync_playwright() as p:
        yield p


@pytest.fixture(scope="module")
def _browsers(_playwright):
    opened = {}

    def get(channel):
        if channel not in opened:
            opened[channel] = _light(_playwright.chromium.launch(**({"channel": channel} if channel else {})))
        return opened[channel]
    yield get
    for b in opened.values():
        b.close()


@pytest.fixture
def chromium(_browsers):
    """`with chromium() as b:` → navegador ya abierto, que comparten las pruebas del archivo; al salir se cierran sus
    páginas. **No llamar a `b.close()`** ni abrir otro con `launch()`. `channels`: el primero que esté instalado
    (el Chromium de Playwright, `None`, no lleva H.264)."""
    @contextmanager
    def open_(*channels):
        why = None
        for channel in channels or (None,):
            try:
                b = _browsers(channel)
                break
            except Exception as exc:  # noqa: BLE001 - ese navegador no está instalado
                why = exc
        else:
            pytest.skip(f"sin navegador para Playwright: {why}")
        try:
            yield b
        finally:
            for ctx in list(b.contexts):
                ctx.close()
    return open_
