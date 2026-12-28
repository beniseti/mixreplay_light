"""Captura de la app grabando (modo demo, sin programa de DJ), para el dossier de academias.

Uso (desde la raíz del proyecto): .venv/Scripts/python.exe marketing/academias/src/shot_app.py es|en
"""
import json
import os
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
os.environ.update(QT_QPA_PLATFORM="offscreen", RKBX_NO_LOGIN="1", RKBX_NO_SPLASH="1", RKBX_ADDONS="none", QT_SCALE_FACTOR="2",
                  QT_QPA_FONTDIR="C:/Windows/Fonts")
sys.path.insert(0, str(ROOT / "src"))

from PySide6.QtCore import Qt, QTimer  # noqa: E402

from rkbx_practice.app import PracticeController  # noqa: E402
from rkbx_practice.config import load_config  # noqa: E402
from rkbx_practice.library import load_library  # noqa: E402
from rkbx_practice.ui import main_window as mw  # noqa: E402

lang = sys.argv[1]
cfg = load_config(ROOT / "config" / "config.json")
cfg.ui.language, cfg.ui.always_on_top, cfg.ui.theme = lang, False, "neon"
cfg.history.dir = tempfile.mkdtemp()
cfg.history.require_audio = cfg.audio.enabled = False
cfg.session.wildcard_probability = 0.0
cfg.session.allow_half_double_tempo = False
cfg.rekordbox.decks = 2
demo = json.loads((ROOT / "data" / "demo_library.json").read_text(encoding="utf-8"))
close = {t["id"] for t in demo["tracks"] if 123 <= (t.get("bpm") or 0) <= 128 and t.get("title") != "Sin tono"}
for pl in demo["playlists"]:          # solo temas que encajan entre sí: sin avisos de temas que quedan fuera
    pl["track_ids"] = [x for x in pl.get("track_ids") or [] if x in close]
demo_file = Path(cfg.history.dir) / "demo.json"
demo_file.write_text(json.dumps(demo), encoding="utf-8")
lib = load_library(cfg, demo_file)
ctl = PracticeController(cfg, lib)
ctl.use_demo_source(track_s=14.0, blend_s=6.0)
app = mw.ensure_app(cfg)
win = mw.open_main_window(cfg, lib, ctl)
win.resize(900, 720)


def start():
    p = win.practice
    i = p.source_combo.findText("Peak", Qt.MatchContains)
    if i >= 0:
        p.source_combo.setCurrentIndex(i)
    p.generate()
    if not ctl.recorder.recording:
        win.set_recording(True)


state = {"from": 0.0}


def blending(snap):
    """La captura se hace en mitad de una mezcla, con los dos faders arriba."""
    up = [d for d in snap.decks if (d.fader or 0) > 0.45]
    if state["from"] and time.monotonic() > state["from"] and len(up) > 1:
        state["from"] = 0.0
        QTimer.singleShot(0, win, grab)


def grab():
    app.processEvents()
    win.grab().save(str(ROOT / f"marketing/academias/capturas/app_{lang}.png"))
    os._exit(0)          # sin preguntas al cerrar: la sesión de la demo no se guarda


QTimer.singleShot(1000, start)
ctl.snapshot_hooks.append(blending)
state["from"] = time.monotonic() + 25
app.exec()
