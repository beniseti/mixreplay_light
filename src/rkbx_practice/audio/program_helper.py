"""Proceso auxiliar que recoge el sonido del programa de DJ y se lo pasa a la app por una tubería.

Windows solo guarda unos 40 ms de lo que capta de un programa (medido; el tamaño que se le pide no cuenta).
En la app, con la ventana, la lectura en vivo y las luces, un atasco más largo es normal y se perdería música.
Este proceso no hace otra cosa, con prioridad de audio, y tiene su propia cola: la app puede tardar.

Lo que sale: una línea (``OK`` o ``ERROR motivo``) y después float32 estéreo sin parar. Acaba solo en cuanto la
app cierra la tubería, también si se cierra de golpe.
"""

from __future__ import annotations

import os
import queue
import subprocess
import sys
import threading
import time
from pathlib import Path

FLAG = "--capture-program"          # lo reconoce packaging/launcher.py en el programa instalado
_FRAMES = 1024
_FRAME_BYTES = 8                    # 2 canales float32
_QUEUE_S = 60                       # lo que puede tardar la app en leer sin perder nada


# ---------------------------------------------------------------- el proceso auxiliar
def main(argv: list[str]) -> int:
    """argv = frecuencia, nombre y ejecutables del programa."""
    import ctypes
    from .process_capture import ProcessCaptureError, ProgramSource
    k32 = ctypes.windll.kernel32
    k32.GetStdHandle.restype = ctypes.c_void_p
    out = ctypes.c_void_p(k32.GetStdHandle(-11))              # sin sys.stdout: el programa instalado no tiene consola

    def write(data: bytes) -> bool:
        done = ctypes.c_uint32()
        while data:
            if not k32.WriteFile(out, data, len(data), ctypes.byref(done), None):
                return False
            data = data[done.value:]
        return True

    rate, name, processes = int(argv[0]), argv[1], argv[2:]
    try:
        source = ProgramSource(name, processes, rate)
    except (OSError, ProcessCaptureError) as exc:
        write(f"ERROR {exc}\n".encode())
        return 1
    blocks: queue.Queue = queue.Queue(_QUEUE_S * rate // _FRAMES)
    closed = threading.Event()

    def send():
        while write(blocks.get()):
            pass
        closed.set()

    blocks.put(b"OK\n")
    threading.Thread(target=send, daemon=True).start()
    try:
        ctypes.windll.avrt.AvSetMmThreadCharacteristicsW("Pro Audio", ctypes.byref(ctypes.c_uint32()))
    except OSError:
        pass
    while not closed.is_set():
        data = source.read(_FRAMES).tobytes()
        try:
            blocks.put_nowait(data)
        except queue.Full:            # la app lleva un minuto sin leer: se pierde, pero no crece sin fin
            pass
    source.close()
    return 0


# ---------------------------------------------------------------- en la app
def _command() -> list[str]:
    if getattr(sys, "frozen", False):
        return [sys.executable, FLAG]
    return [sys.executable, "-m", __name__]


class HelperError(RuntimeError):
    pass


class HelperSource:
    """Fuente de audio para la grabación: lee del proceso auxiliar. Si se cae, se vuelve a lanzar."""

    keeps_time = True               # el silencio ya viene puesto: la grabación no tiene que rellenar

    def __init__(self, name: str, processes, rate: int, command: list[str] | None = None):
        self.name, self.rate = name, rate
        self._frames = 0
        self._args = [*(command or _command()), str(rate), name, *processes]
        self._start()
        self._t0 = time.monotonic()

    def _start(self) -> None:
        env = dict(os.environ)
        if not getattr(sys, "frozen", False):
            env["PYTHONPATH"] = os.pathsep.join([str(Path(__file__).parents[2]), env.get("PYTHONPATH", "")])
        flags = 0x08000000 | 0x00000080 if sys.platform == "win32" else 0       # sin ventana, prioridad alta
        self._proc = subprocess.Popen(self._args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                      stderr=subprocess.DEVNULL, creationflags=flags, env=env)
        line = self._proc.stdout.readline().decode("utf-8", "replace").strip()
        if line != "OK":
            self.close()
            raise HelperError(line.removeprefix("ERROR ") or "el proceso que graba no arrancó")

    def read(self, frames: int):
        import numpy as np
        data = self._proc.stdout.read(frames * _FRAME_BYTES)
        if len(data) < frames * _FRAME_BYTES:
            self.close()
            self._start()
            data = data[:len(data) // _FRAME_BYTES * _FRAME_BYTES]
            gap = int((time.monotonic() - self._t0) * self.rate) - self._frames - len(data) // _FRAME_BYTES
            data += bytes(max(0, gap) * _FRAME_BYTES)                # lo que se perdió, en silencio
        self._frames += len(data) // _FRAME_BYTES
        return np.frombuffer(data, np.float32).reshape(-1, 2)

    def close(self) -> None:
        self._proc.kill()
        self._proc.stdout.close()
        self._proc.wait(5)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
