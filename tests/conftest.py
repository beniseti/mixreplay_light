from pathlib import Path

import pytest

from rkbx_practice.config import SessionConfig
from rkbx_practice.library import InMemoryLibrary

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
