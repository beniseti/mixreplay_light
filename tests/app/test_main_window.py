"""La ventana principal y el histórico: qué dicen y cuánto ocupan (Qt sin pantalla)."""

from __future__ import annotations

import gc
import json
import os
import re
import weakref
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
try:
    from PySide6.QtCore import QEventLoop, QTimer
    from PySide6.QtWidgets import QApplication, QLabel, QMessageBox, QPushButton
except ImportError:
    pytest.skip("PySide6 no disponible", allow_module_level=True)

from rkbx_practice.app import PracticeController  # noqa: E402
from rkbx_practice.cloud.client import Credentials  # noqa: E402
from rkbx_practice.config import AppConfig  # noqa: E402
from rkbx_practice.library import InMemoryLibrary  # noqa: E402
from rkbx_practice.library.models import Track  # noqa: E402
from rkbx_practice.ui import main_window as mw  # noqa: E402
from rkbx_practice.ui.i18n import set_language  # noqa: E402

FIXTURES = Path(__file__).parents[1] / "fixtures"
EMOJI = re.compile("[\U0001F000-\U0001FAFF☀-⛿✅❌✏✋⏭⏱☁]")


@pytest.fixture
def cfg(tmp_path):
    cfg = AppConfig()
    cfg.history.dir = str(tmp_path / "hist")
    cfg.cloud.credentials_file = str(tmp_path / "cloud.local.json")
    cfg.ui.check_updates = False
    cfg.audio.enabled = False
    (tmp_path / "hist").mkdir()
    yield cfg
    set_language("es")


@pytest.fixture
def window(cfg):
    mw.ensure_app(cfg)
    lib = InMemoryLibrary.load_json(FIXTURES / "library.json")
    win = mw.MainWindow(cfg, lib, PracticeController(cfg, lib))
    win.show()
    spin(0.05)
    yield win
    win.hide()
    win.deleteLater()


class Cycle:
    me = None


def spin(seconds: float) -> None:
    loop = QEventLoop()
    QTimer.singleShot(int(seconds * 1000), loop.quit)
    loop.exec()


def saved(cfg, **extra):
    path = Path(cfg.history.dir) / "session-20261209-130710.json"
    path.write_text(json.dumps({"started_at": "2026-12-09T13:07:10", "ended_at": "2026-12-09T13:21:00",
                                "source": "Carpeta", "tracks": [], "transitions": [], **extra}), encoding="utf-8")
    return path


def test_compact_window_shrinks_and_comes_back(window):
    window.resize(620, 820)
    spin(0.05)
    height = window.height()
    window.toggle_compact()
    spin(0.15)
    assert window.height() < height * 0.65                    # antes se quedaba igual de alta
    assert not window.practice.list_box.isVisible() and window.practice.suggestion.isVisible()
    window.toggle_compact()
    spin(0.15)
    assert window.height() == height and window.practice.list_box.isVisible()


@pytest.mark.parametrize("lang", ["es", "en"])
def test_the_window_fits_beside_the_dj_software(cfg, lang):
    """Los textos largos de Luces obligaban a la ventana a medir más de 900 px de ancho."""
    cfg.ui.language = lang
    mw.ensure_app(cfg)
    lib = InMemoryLibrary.load_json(FIXTURES / "library.json")
    win = mw.MainWindow(cfg, lib, PracticeController(cfg, lib))
    win.show()
    spin(0.05)
    assert win.minimumSizeHint().width() <= 640
    texts = [w.text() for w in win.findChildren(QPushButton) + win.findChildren(QLabel)]
    assert not [t for t in texts if EMOJI.search(t)]
    win.hide()


def test_tracks_left_out_say_the_real_reason(window):
    page = window.practice
    raw = Track.build(id=1, title="Sin analizar", artist="X")
    far = [Track.build(id=i, title=f"T{i}", artist="Y", bpm=174, key="8A") for i in (2, 3)]
    page.tolerance.setValue(4)
    text = page._left_out([(t, "") for t in (raw, *far)])
    assert "(1): X - Sin analizar." in text and "2 temas se quedan fuera" in text and "4 %" in text
    assert page._left_out([(far[0], "")]).startswith("1 tema se queda fuera")
    assert page._left_out([]) == ""


def test_history_rows_and_empty_history(cfg, monkeypatch):
    mw.ensure_app(cfg)
    empty = mw.HistoryDialog(cfg, None, open_review=lambda: "")
    assert not any(b.isEnabled() for b in empty._need_session)
    path = saved(cfg, name="Mi mezcla", transitions=[{}])
    creds = Credentials.load(cfg.cloud.credentials_file)
    creds.uploaded[path.stem] = "id"
    creds.save()
    dlg = mw.HistoryDialog(cfg, None, open_review=lambda: "")
    item = dlg.list.item(0)
    assert item.text() == "Mi mezcla\n9 dic 2026, 13:07  ·  1 transición  ·  en la nube"
    monkeypatch.setattr(mw.QInputDialog, "getText", lambda *a, **k: ("Otra", True))
    dlg._rename()                                             # al cambiar el nombre se perdía «en la nube»
    assert item.text().startswith("Otra\n") and item.text().endswith("en la nube")
    dlg.list.setCurrentRow(0)
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: QMessageBox.Yes)
    dlg._delete()
    assert dlg.list.count() == 0 and not any(b.isEnabled() for b in dlg._need_session)


def test_history_asks_the_cloud_which_sessions_are_there(cfg, monkeypatch):
    mw.ensure_app(cfg)
    data = {"started_at": "2026-12-09T13:07:00", "name": "Prueba", "transitions": [], "tracks": []}
    hist = Path(cfg.history.dir)
    for n in (1, 2):
        (hist / f"session-20261209-13070{n}.json").write_text(json.dumps(data), encoding="utf-8")
    creds = Credentials.load(cfg.cloud.credentials_file)
    creds.url, creds.token, creds.uploaded = "https://x.example", "t", {"session-20261209-130701": "a"}
    creds.save()
    # en la web se borró la primera y desde otro PC se subió la segunda
    monkeypatch.setattr("rkbx_practice.cloud.client.CloudClient.sessions",
                        lambda self: [{"stem": "session-20261209-130702", "id": "b"}])
    dlg = mw.HistoryDialog(cfg)
    spin(0.3)
    texts = {Path(dlg.list.item(i).data(0x100)).stem[-1]: dlg.list.item(i).text() for i in range(2)}
    assert "en la nube" not in texts["1"] and texts["2"].count("en la nube") == 1 and texts["2"].count("\n") == 1
    assert Credentials.load(cfg.cloud.credentials_file).uploaded == {"session-20261209-130702": "b"}
    dlg.deleteLater()


def test_memory_is_only_collected_in_the_window_thread(cfg):
    mw.ensure_app(cfg)
    assert not gc.isenabled()
    ref = Cycle()
    ref.me, gone = ref, weakref.ref(ref)
    del ref
    keep = [[n] for n in range(2000)]
    spin(0.7)
    assert gone() is None and keep                            # la recoge el temporizador de la ventana


def test_a_recording_that_cannot_be_saved_says_why(window, monkeypatch):
    shown = []
    monkeypatch.setattr(QMessageBox, "warning", lambda _p, _t, text, *a: shown.append(text))
    ctl = window.ctl
    window.set_recording(True)
    monkeypatch.setattr(ctl.recorder, "_save", lambda *a: (_ for _ in ()).throw(OSError("disco lleno")))
    ctl.cfg.history.require_audio = False
    window.set_recording(False)
    assert "disco lleno" in shown.pop() and not window.practice.rec_button.isChecked()

    ctl.cfg.history.require_audio = True                    # sin audio no se guarda: corta, solo abajo
    window.set_recording(True)
    window.set_recording(False)
    assert not shown and "no se grabó audio" in window.statusBar().currentMessage()
    window.set_recording(True)
    monkeypatch.setattr(mw, "LOST_AFTER_S", 0)              # larga: en una ventana
    window.set_recording(False)
    assert "no se grabó audio" in shown.pop()

    monkeypatch.setattr(ctl.recorder, "start", lambda *a: (_ for _ in ()).throw(OSError("acceso denegado")))
    window.set_recording(True)
    assert "acceso denegado" in shown.pop() and not window.practice.rec_button.isChecked()


def test_the_app_opens_without_the_dj_library(cfg, monkeypatch, tmp_path):
    """PC sin programa de DJ, o que nunca se ha abierto: antes salía un error y la app no se abría."""
    from types import SimpleNamespace
    from rkbx_practice import cli
    cfg.dj.software = "rekordbox"
    cfg.library.master_db_path = str(tmp_path / "no-existe.db")
    lib = cli._load_for_window(cfg, SimpleNamespace(library_json=None))
    assert "no-existe.db" in lib.error and lib.dj_backend == "rekordbox" and not lib.all_tracks()
    mw.ensure_app(cfg)
    win = mw.MainWindow(cfg, lib, PracticeController(cfg, lib))
    win.show()
    assert any("No se pudo leer la biblioteca de Rekordbox" in w.text() for w in win.findChildren(QLabel))
    assert not win.practice.generate_button.isEnabled() and win.practice.rec_button.isEnabled()
    win.hide()
    win.deleteLater()


@pytest.mark.parametrize("found", [False, True])
def test_the_warning_only_names_a_dj_program_that_is_there(cfg, monkeypatch, found):
    """Sin ningún programa de DJ no se habla de Rekordbox: puede que use Serato, Mixxx o VirtualDJ."""
    from rkbx_practice import dj
    from rkbx_practice.library import InMemoryLibrary
    cfg.dj.software = "auto"
    monkeypatch.setattr(dj, "detect_running", lambda lister=None: [])
    monkeypatch.setattr(dj, "detect_installed", lambda cfg: [dj.get_backend("rekordbox")] if found else [])
    lib = InMemoryLibrary([], [], {})
    lib.dj_backend, lib.error = "rekordbox", "No se encuentra master.db"
    mw.ensure_app(cfg)
    win = mw.MainWindow(cfg, lib, PracticeController(cfg, lib))
    texts = [w.text() for w in win.findChildren(QLabel)]
    assert any("No se pudo leer la biblioteca de Rekordbox" in t for t in texts) == found
    assert any("No se ha encontrado ningún programa de DJ" in t for t in texts) != found
    win.deleteLater()


def test_decks_back_to_the_previous_number_is_saved(cfg, window, tmp_path, monkeypatch):
    """Elegir 4 y volver a 2 sin reabrir dejaba guardado el 4."""
    from rkbx_practice import config
    monkeypatch.setattr(QMessageBox, "information", lambda *a, **k: None)
    saved_values = []
    monkeypatch.setattr(config, "save_value", lambda path, keys, value: saved_values.append((keys, value)))
    cfg.source_path = tmp_path / "config.json"
    window.change_decks(4)
    window.change_decks(2)
    assert saved_values == [(["rekordbox", "decks"], 4), (["rekordbox", "decks"], 2)]
    window.set_always_on_top(False)                              # también se recuerda
    assert saved_values[-1] == (["ui", "always_on_top"], False) and cfg.ui.always_on_top is False


def test_an_upload_in_progress_is_not_cut_without_asking(window, monkeypatch):
    from rkbx_practice.ui import cloud_dialog
    up = cloud_dialog.CloudUploader(window.cfg)
    monkeypatch.setattr(cloud_dialog._Worker, "run", lambda self, *a: None)      # sin red: se queda subiendo
    window.practice.follow_upload(up)
    up.start("x/session-1.json")
    assert cloud_dialog.uploading() and cloud_dialog.uploading("x/session-1.json")
    assert not cloud_dialog.uploading("x/otra.json")
    asked = []
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: asked.append(a[2]) or QMessageBox.No)
    assert not window.close() and "subiendo" in asked[0] and window.isVisible()
    window.toggle_compact()
    new = window.rebuild()                                       # otro idioma o tema: la subida se sigue viendo
    assert new._compact and new.practice._uploader is up and new.practice.upload_card.isVisibleTo(new.practice)
    up._ok({"review_url": "https://example.com/r"})
    assert not cloud_dialog.uploading() and new.close()


def test_history_shows_the_report(cfg):
    mw.ensure_app(cfg)
    deck = lambda n, title: {"deck": n, "title": title, "artist": "<X>", "camelot": "8A", "bpm": 124}  # noqa: E731
    saved(cfg, name="Mi mezcla", transitions=[{"start": "2026-12-09T13:08:30", "duration_s": 12, "out": deck(1, "Uno"),
                                               "in": deck(2, "Dos"), "compatibility": {"compatible": True}}])
    dlg = mw.HistoryDialog(cfg)
    text = dlg.text.toPlainText()
    assert all(x in text for x in ("Mi mezcla", "Uno <X>", "Dos <X>", "compatible", "1/1"))
