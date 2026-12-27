"""Arranque del comprobador sin instalar (``check.spec`` → Mixlight-Comprobar-mi-equipo.exe). Ver ui/check_tool.py."""

import multiprocessing
import os
import sys

os.environ["RKBX_EDITION"] = "mixlight"         # antes de importar nada: nombre, icono y color
os.environ["RKBX_INSTALLED"] = "1"              # desde el código, igual que el .exe


def main() -> int:
    multiprocessing.freeze_support()
    try:
        from rkbx_practice.ui.check_tool import main as run
        return run(sys.argv[1:])
    except Exception as exc:  # noqa: BLE001  (sin consola, el error sale en una ventana)
        if sys.argv[1:2] == ["--autotest"]:
            raise
        import ctypes
        ctypes.windll.user32.MessageBoxW(None, f"No se pudo arrancar / Couldn't start:\n{exc}", "Mixlight", 0x10)
        return 1


if __name__ == "__main__":
    sys.exit(main())
