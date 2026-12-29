"""Python solo recoge memoria en el hilo de la ventana.

Desde otro hilo (lectura en vivo, red) podía liberar una ventana de Qt ya cerrada, y eso cierra la app en seco.
"""

from __future__ import annotations

import gc

from PySide6.QtCore import QTimer


def install(app) -> None:
    gc.disable()
    timer = QTimer(app)
    timer.timeout.connect(collect)
    timer.start(500)


def collect() -> None:
    counts, limits = gc.get_count(), gc.get_threshold()
    for gen in (2, 1, 0):
        if counts[gen] > limits[gen]:
            gc.collect(gen)
            break
