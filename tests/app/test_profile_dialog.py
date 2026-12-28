import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
try:
    from PySide6.QtWidgets import QApplication
except ImportError:
    pytest.skip("PySide6 no disponible", allow_module_level=True)


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def test_profile_dialog(app):
    import time
    from rkbx_practice.ui.profile_dialog import ProfileDialog, needs_profile
    assert needs_profile({"email": "a"}) and not needs_profile({"profile": {"decks": 2}}) and not needs_profile(None)
    dlg = ProfileDialog(decks=4, detector=lambda: ["DDJ-FLX4"],
                        software_detector=lambda: (["serato"], ["rekordbox"]))
    end = time.monotonic() + 3
    while not (dlg.detected and dlg.software_detected) and time.monotonic() < end:
        app.processEvents()
    assert dlg.controller.currentText() == "DDJ-FLX4" and dlg.decks_group.checkedId() == 4
    assert dlg.software() == "serato"                                  # el que está abierto
    assert not dlg.ok_btn.isEnabled()                                  # falta el nivel
    dlg.level_group.button(1).setChecked(True)
    assert dlg.ok_btn.isEnabled()
    assert dlg.result_profile() == {"decks": 4, "controller": "DDJ-FLX4", "detected": "DDJ-FLX4", "level": "amateur",
                                    "software": "serato", "software_other": "",
                                    "software_detected": "serato,rekordbox", "music": "energia"}
    dlg._software_button("other").setChecked(True)
    dlg.software_other.setText("Traktor")
    assert dlg.result_profile()["software_other"] == "Traktor"


def test_profile_without_software_detection(app):
    from rkbx_practice.ui.profile_dialog import ProfileDialog
    dlg = ProfileDialog(decks=2, detector=lambda: [], software_detector=lambda: ([], []))
    dlg.level_group.button(0).setChecked(True)
    assert not dlg.ok_btn.isEnabled()                                  # falta el programa
    dlg._software_button("mixxx").setChecked(True)
    assert dlg.ok_btn.isEnabled() and dlg.result_profile()["software"] == "mixxx"


def test_the_controller_is_kept_on_this_pc(tmp_path):
    from rkbx_practice.config import AppConfig, load_config
    from rkbx_practice.ui.profile_dialog import remember_controller
    path = tmp_path / "config.json"
    path.write_text("{}", encoding="utf-8")
    cfg = load_config(path)
    remember_controller(cfg, "DDJ-FLX4")
    assert cfg.ui.controller == "DDJ-FLX4" and load_config(path).ui.controller == "DDJ-FLX4"
    remember_controller(AppConfig(), "")                             # sin nada que guardar
