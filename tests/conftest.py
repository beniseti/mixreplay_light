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
def _no_real_dj_libraries(monkeypatch):
    """Las luces buscan el mismo tema en otros programas instalados: nunca las bibliotecas del PC."""
    try:
        from rkbx_lights import twins
    except ImportError:
        return
    orig = twins.TwinFinder.libraries
    monkeypatch.setattr(twins.TwinFinder, "libraries",
                        lambda self: orig(self) if self._libs is not None else {})
