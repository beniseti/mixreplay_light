"""Tres instaladores (Completo, Solo MixReplay, Solo Mixlight): branding por edición y packaging."""
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _branding(edition: str) -> dict:
    env = dict(os.environ, RKBX_EDITION=edition, PYTHONPATH=str(ROOT / "src"))
    out = subprocess.run([sys.executable, "-c",
                          "from rkbx_practice import branding as b;"
                          "print(b.EDITION, b.APP_NAME, b.APP_ID, b.APP_PUBLISHER, b.ICON_FILE, b.is_mixlight())"],
                         env=env, capture_output=True, text=True, check=True).stdout.split()
    return dict(zip(("edition", "name", "id", "publisher", "icon", "mixlight"), out))


def test_mixlight_edition_has_no_mixreplay_name():
    b = _branding("mixlight")
    assert b["name"] == b["id"] == b["publisher"] == "Mixlight"
    assert "mixreplay" not in " ".join(b.values()).lower()
    assert b["mixlight"] == "True"
    assert (ROOT / "src/rkbx_practice/ui/assets" / b["icon"]).is_file()
    assert (ROOT / "packaging/app_mixlight.ico").is_file()


def test_other_editions_are_mixreplay():
    for ed in ("full", "mixreplay", "rara"):
        b = _branding(ed)
        assert b["name"] == "MixReplay" and b["mixlight"] == "False"
    assert _branding("rara")["edition"] == "full"


def test_packaging_builds_three_editions():
    bat = (ROOT / "packaging/build.bat").read_text(encoding="utf-8")
    iss = (ROOT / "packaging/installer.iss").read_text(encoding="utf-8")
    spec = (ROOT / "packaging/rkbx_practice.spec").read_text(encoding="utf-8")
    assert "full mixreplay mixlight" in bat and "/DEdition=" in bat
    for ed in ("full", "mixlight"):
        assert f'Edition == "{ed}"' in iss
    assert not (ROOT / "packaging/lights_addon.iss").exists()
    assert "runtime_hooks" in spec and "RKBX_EDITION" in spec
