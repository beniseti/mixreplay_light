"""Los límites de los propios tests: que no ocupen todo el procesador (tests/limits.py)."""

import re
import subprocess
import sys
from pathlib import Path

import pytest

from tests import limits

ROOT = Path(__file__).parents[2]


@pytest.mark.skipif(sys.platform != "win32" or not limits.percent(), reason="el tope de CPU es de Windows")
def test_everything_the_tests_open_has_low_priority():
    assert limits.gentle()
    code = ("import ctypes; k = ctypes.windll.kernel32; k.GetCurrentProcess.restype = ctypes.c_void_p; "
            "p = ctypes.c_void_p(k.GetCurrentProcess()); k.SetPriorityClass(p, 0x80); print(k.GetPriorityClass(p))")
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=30).stdout
    assert int(out) in (0x4000, 0x40)                    # por debajo de lo normal, aunque pidan otra


def test_the_limit_can_be_changed(monkeypatch):
    for value, want in (("", 35), ("50", 50), ("0", 0), ("400", 100), ("x", 35)):
        monkeypatch.setenv("RKBX_TEST_CPU", value)
        assert limits.percent() == want


def test_browsers_are_opened_with_the_shared_fixture():
    """Cada `launch()` suelto es un navegador más y la escena 3D a tamaño completo: se usa `chromium`."""
    loose = [f.name for f in (ROOT / "tests").rglob("test_*.py")
             if re.search(r"sync_playwright\(|chromium\.launch\(", f.read_text(encoding="utf-8")) and f.name != Path(__file__).name]
    assert not loose, loose
