"""Que pasar los tests no deje el PC sin procesador (pedido del usuario, 29 dic 2026).

- `gentle()`: pytest y todo lo que abre (navegadores, ffmpeg, node…) van con prioridad baja y con un tope de CPU
  entre todos. Se pone con un «job» de Windows, que los procesos hijos no se pueden quitar; en otros sistemas, solo
  la prioridad. Al acabar pytest, o si se corta, Windows cierra lo que quede abierto.
  El tope es un % del procesador (`RKBX_TEST_CPU`, 35; 0 = sin límites). **No limitar por núcleos**: con ellos
  recortados, el dibujado 3D por software de Chromium no puede crear sus hilos y se queda parado para siempre.
- `LIGHT_3D`: en las páginas con escena 3D (sin tarjeta gráfica se dibuja con el procesador, y una sala a pantalla
  completa ocupa varios núcleos sin parar), 5 fotogramas por segundo y muy pocos píxeles. La página hace lo mismo:
  carga los mismos modelos, compila los mismos materiales y responde igual. Las que no son 3D no cambian.
"""

from __future__ import annotations

import os
import sys

_job = None                                             # el «job» vive lo que viva pytest

LIGHT_3D = """(() => {
  const get = HTMLCanvasElement.prototype.getContext, later = window.setTimeout.bind(window);
  let light = false, queue = new Map(), last = 1e6, waiting = false;
  HTMLCanvasElement.prototype.getContext = function (type, opts) {
    if (!/^webgl/.test(type)) return get.call(this, type, opts);
    if (!light) {
      light = true;
      Object.defineProperty(window, "devicePixelRatio", { configurable: true, get: () => 0.1 });
      window.requestAnimationFrame = (fn) => {
        queue.set(++last, fn);
        if (!waiting) {
          waiting = true;
          later(() => { const now = queue; queue = new Map(); waiting = false; now.forEach((f) => f(performance.now())); }, 200);
        }
        return last;
      };
      window.cancelAnimationFrame = (id) => { queue.delete(id); };
    }
    return get.call(this, type, { ...opts, antialias: false });
  };
})()"""


def frames(page) -> None:
    """Espera a que la página se haya vuelto a dibujar: antes de arrastrar algo recién puesto o de medir su sitio."""
    page.evaluate("() => new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r)))")


def percent() -> int:
    try:
        return max(0, min(100, int(os.environ.get("RKBX_TEST_CPU", "35"))))
    except ValueError:
        return 35


def gentle() -> bool:
    """Prioridad baja y tope de CPU para este proceso y todos sus hijos. Devuelve si se ha podido poner el tope."""
    global _job
    share = percent()
    if not share or _job:
        return bool(_job)
    if sys.platform != "win32":
        os.nice(10)
        return False
    import ctypes
    from ctypes import wintypes as w

    class Limits(ctypes.Structure):                      # JOBOBJECT_EXTENDED_LIMIT_INFORMATION
        _fields_ = [("process_time", ctypes.c_int64), ("job_time", ctypes.c_int64), ("flags", w.DWORD),
                    ("min_set", ctypes.c_size_t), ("max_set", ctypes.c_size_t), ("active", w.DWORD),
                    ("affinity", ctypes.c_size_t), ("priority", w.DWORD), ("scheduling", w.DWORD),
                    ("io", ctypes.c_uint64 * 6), ("memory", ctypes.c_size_t * 4)]

    class Rate(ctypes.Structure):                        # JOBOBJECT_CPU_RATE_CONTROL_INFORMATION
        _fields_ = [("flags", w.DWORD), ("rate", w.DWORD)]

    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateJobObjectW.restype = k.GetCurrentProcess.restype = w.HANDLE
    k.SetInformationJobObject.argtypes = [w.HANDLE, ctypes.c_int, ctypes.c_void_p, w.DWORD]
    k.AssignProcessToJobObject.argtypes = [w.HANDLE, w.HANDLE]
    job = k.CreateJobObjectW(None, None)
    if not job:
        return False
    limits = Limits(flags=0x20 | 0x2000, priority=0x4000)      # prioridad por debajo de lo normal; cerrar todo al acabar
    rate = Rate(0x1 | 0x4, share * 100)                        # activado, y tope que no se puede pasar
    ok = (k.SetInformationJobObject(job, 9, ctypes.byref(limits), ctypes.sizeof(limits))
          and k.SetInformationJobObject(job, 15, ctypes.byref(rate), ctypes.sizeof(rate))
          and k.AssignProcessToJobObject(job, k.GetCurrentProcess()))
    if ok:
        _job = job
    return bool(ok)
