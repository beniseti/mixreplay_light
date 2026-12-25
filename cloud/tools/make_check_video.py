"""Vídeos de la guía «Comprobar mi equipo»: la ventana de verdad (rkbx_practice/ui/setup_check.py), con un DJ simulado.

    python cloud/tools/make_check_video.py          # escribe comprobar-es.mp4 y -en.mp4 en web/guides/media

Necesita PySide6 y ffmpeg en el PATH. Repetirlo si cambia la ventana, y subir ``?v=`` en la guía. Imprime el
segundo en que empieza cada paso: son los ``data-t`` de la página (un test comprueba que coinciden).
"""

from __future__ import annotations

import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "cloud" / "rkbx_cloud" / "web" / "guides" / "media"
FPS = 10                                            # lo que refresca la ventana
os.environ.update(RKBX_EDITION="mixlight", QT_SCALE_FACTOR="1.5")
sys.path.insert(0, str(ROOT / "src"))

TRACKS = {"1": ("Night Signal", "Vera Kolt", 142.0), "2": ("Concrete Bloom", "Otto Varga", 144.0)}
DATA = ("bpm", "eq_high", "eq_low", "eq_mid", "fader", "position", "track_path")


def ease(x: float) -> float:
    x = max(0.0, min(1.0, x))
    return x * x * (3 - 2 * x)


def move(t: float, points) -> float:
    """Valor en ``t`` de una mano que va de un punto (segundo, valor) al siguiente."""
    for (a, va), (b, vb) in zip(points, points[1:]):
        if t < b:
            return va if t <= a else va + (vb - va) * ease((t - a) / (b - a))
    return points[-1][1]


# (inicio, dato, deck): lo que hace el DJ
MOVES = {
    (1, "fader"): [(0, 0.0), (10.5, 0.0), (12.0, 1.0), (13.0, 1.0), (14.2, 0.0), (15.0, 0.0), (16.0, .85)],
    (2, "fader"): [(0, 0.0), (21.0, 0.0), (22.5, 1.0), (23.3, 1.0), (24.3, 0.0), (25.0, 0.0), (26.0, .8)],
    (1, "eq_low"): [(0, .5), (26.6, .5), (27.4, 0.0), (27.9, 0.0), (29.0, 1.0), (29.4, 1.0), (30.1, .5)],
    (2, "eq_low"): [(0, .5), (30.4, .5), (31.2, 0.0), (31.7, 0.0), (32.8, 1.0), (33.2, 1.0), (33.9, .5)],
}
OPEN, LOAD, END = 2.5, {1: (6.0, 7.0), 2: (17.0, 18.0)}, 37.0


def main() -> None:
    from PySide6.QtWidgets import QApplication, QWidget
    from rkbx_practice.config import AppConfig
    from rkbx_practice.state import ConnectionMode, ConnectionStatus, DeckState, LiveSnapshot
    from rkbx_practice.ui import setup_check, theme
    from rkbx_practice.ui.i18n import set_language
    app = QApplication([])
    app.setStyle("Fusion")
    theme.install(app, "neon")
    full = ConnectionStatus(ConnectionMode.FULL, "7.3.0", deck_fields=((1, DATA), (2, DATA)))
    for lang in ("es", "en"):
        set_language(lang)
        win = QWidget()
        win.cfg, win.ctl, now = AppConfig(), SimpleNamespace(backend=None), [0.0]
        win.library = SimpleNamespace(track=lambda i: SimpleNamespace(title=TRACKS[i][0], artist=TRACKS[i][1]))
        win._last_snapshot, win.live_status = None, lambda: full if now[0] >= OPEN else None
        dlg = setup_check.SetupCheckDialog(win, clock=lambda: now[0])
        dlg.timer.stop()
        dlg.ensurePolished()
        size, proc, seen = None, None, {}
        for i in range(int(END * FPS)):
            t = now[0] = i / FPS
            decks = []
            for n in (1, 2):
                load, play = LOAD[n]
                on = t >= load
                decks.append(DeckState(n, track_path="x" if on else None, track_id=str(n) if on else None,
                                       bpm=TRACKS[str(n)][2] if on else None, position_s=max(0.0, t - play) if on else None,
                                       fader=move(t, MOVES[n, "fader"]), eq_low=move(t, MOVES[n, "eq_low"]), eq_mid=.5, eq_high=.5))
            win._last_snapshot = LiveSnapshot(t + 1, datetime.now(), tuple(decks))
            dlg.tick()
            seen.setdefault(dlg.check.current() or "end", t)
            dlg.layout().activate()
            app.processEvents()
            img = dlg.grab().toImage().convertToFormat(__import__("PySide6.QtGui", fromlist=["QImage"]).QImage.Format_RGB888)
            if proc is None:
                size = (img.width(), img.height())
                proc = subprocess.Popen(
                    ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{size[0]}x{size[1]}",
                     "-r", str(FPS), "-i", "-", "-vf", "scale=1280:-2:flags=lanczos", "-c:v", "libx264", "-crf", "20", "-preset", "slow",
                     "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(OUT / f"comprobar-{lang}.mp4")], stdin=subprocess.PIPE)
            w = img.width() * 3
            raw = bytes(img.constBits())
            proc.stdin.write(b"".join(raw[y * img.bytesPerLine(): y * img.bytesPerLine() + w] for y in range(img.height())))
        proc.stdin.close()
        proc.wait()
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", "23", "-i", str(OUT / f"comprobar-{lang}.mp4"), "-frames:v", "1",
                        "-q:v", "3", str(OUT / f"comprobar-{lang}.jpg")], check=True)
        print(lang, size, {k: round(v, 1) for k, v in seen.items()})
        dlg.timer.stop()


if __name__ == "__main__":
    main()
