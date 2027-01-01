"""La tarjeta de subida de la app (la de verdad), fotograma a fotograma: build/subida/*.png. Lo usa el reel 12.

  .venv/Scripts/python.exe marketing/mixreplay/src/upload_frames.py      (hace falta PySide6)
"""
import os
import sys
from pathlib import Path

os.environ |= {"QT_QPA_PLATFORM": "offscreen", "QT_SCALE_FACTOR": "2"}
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2] / "src"))
from PySide6.QtWidgets import QApplication  # noqa: E402
from rkbx_practice.ui import i18n, theme  # noqa: E402
from rkbx_practice.ui.upload_card import UploadCard  # noqa: E402

DEST, N, UP = HERE / "build/subida", 96, 66            # 3,2 s a 30 fotogramas; sube hasta el 66

app = QApplication([])
i18n.set_language("en")
theme.install(app, "neon")
DEST.mkdir(parents=True, exist_ok=True)
card = UploadCard()
card.setFixedSize(508, 104)
card.start()
card.icon._timer.stop()
for f in range(N):
    if f < UP:
        card.icon.t = f / 30
        card.progress("Friday set", f / UP)
    elif f == UP:
        card.done("https://mixreplay.com")
    card.grab().save(str(DEST / f"{f:03d}.png"))
print(N, "fotogramas")
