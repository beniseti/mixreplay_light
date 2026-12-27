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


def test_mixlight_logo_is_the_same_everywhere():
    """Dos haces de luz (decisión del usuario, 27 diciembre 2026): los mismos puntos en la web, el icono y la app."""
    import ast
    import re

    def constant(path: str, name: str):
        for node in ast.parse((ROOT / path).read_text(encoding="utf-8")).body:
            if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", "") == name:
                return node.value
        raise AssertionError(name)

    beams = ast.literal_eval(constant("src/rkbx_practice/ui/neon.py", "BEAMS"))
    icon = [ast.literal_eval(e.elts[0]) for e in constant("packaging/make_icon.py", "ML_BEAMS").elts]
    assert list(beams) == icon
    web = ROOT / "src/rkbx_lights/web"
    paths = re.findall(r'<path fill="[^"]+" d="[^"]+"/>', (web / "logo.svg").read_text(encoding="utf-8"))
    assert len(paths) == 3 and "".join(paths) in (web / "mixlight-icon.svg").read_text(encoding="utf-8")
    assert "M50 27 70 72H30z" in paths[2] and beams[2] == ((50, 27), (70, 72), (30, 72))
    for name in ("mixlight-icon.png", "mixlight-touch-icon.png"):
        assert (web / name).read_bytes()[:4] == b"\x89PNG"
    assert "logo.svg" in (web / "mixlight.css").read_text(encoding="utf-8")
    assert 'class="bars"' not in (web / "nav.js").read_text(encoding="utf-8")
