"""Entrada MIDI (Mixxx: puerto virtual del mapeo; Serato: la controladora).

Usa ``mido`` con ``python-rtmidi`` (extra opcional ``midi`` de pyproject). Sin ellos, la
fuente lo dice y la app sigue en modo limitado. Solo se LEE: nunca se envía nada a la
controladora ni al programa de DJ.

En Windows clásico (WinMM) un puerto de entrada lo abre un solo programa a la vez: para leer la
controladora mientras Serato la usa hace falta Windows MIDI Services (Windows 11) o un programa
que reparta el MIDI. Sin comprobar en real.
"""

from __future__ import annotations

import logging
from typing import Callable
from ..ui.i18n import tr

log = logging.getLogger(__name__)

RawCallback = Callable[[list[int]], None]


class MidiUnavailable(RuntimeError):
    pass


def input_names() -> list[str]:
    try:
        import mido
    except ImportError as exc:
        raise MidiUnavailable(tr("Falta el soporte MIDI. Instálalo con: pip install mido python-rtmidi")) from exc
    try:
        return list(mido.get_input_names())
    except Exception as exc:  # noqa: BLE001
        raise MidiUnavailable(tr("No se pueden listar los puertos MIDI: {error}", error=exc)) from exc


def find_port(names: list[str], wanted: str) -> str | None:
    """Primer puerto cuyo nombre contiene ``wanted`` (sin distinguir mayúsculas)."""
    w = wanted.lower()
    for n in names:
        if w in n.lower():
            return n
    return None


class MidiInput:
    """Abre un puerto de entrada por parte del nombre y llama a ``callback`` con los bytes
    de cada mensaje (en el hilo de MIDI)."""

    def __init__(self, wanted: str, callback: RawCallback, opener=None, lister=None):
        self.wanted = wanted
        self.callback = callback
        self._opener = opener
        self._lister = lister or input_names
        self._port = None
        self.name: str | None = None

    def open(self) -> str:
        names = self._lister()
        name = find_port(names, self.wanted)
        if name is None:
            shown = ", ".join(names) or "ninguno"
            raise MidiUnavailable(tr("No se encuentra el puerto MIDI «{wanted}» (hay: {shown})", wanted=self.wanted, shown=shown))
        opener = self._opener
        if opener is None:
            import mido
            opener = mido.open_input
        try:
            self._port = opener(name, callback=self._on_msg)
        except Exception as exc:  # noqa: BLE001
            raise MidiUnavailable(tr("No se pudo abrir «{name}» (¿lo tiene abierto otro programa?): {error}", name=name, error=exc)) from exc
        self.name = name
        log.info("MIDI: escuchando %s", name)
        return name

    def _on_msg(self, msg) -> None:
        try:
            data = list(msg.bytes()) if hasattr(msg, "bytes") else list(msg)
            self.callback(data)
        except Exception:  # noqa: BLE001  (un mensaje raro nunca debe tirar el hilo MIDI)
            log.exception("Mensaje MIDI no válido")

    def is_open(self) -> bool:
        return self._port is not None and not getattr(self._port, "closed", False)

    def close(self) -> None:
        if self._port is not None:
            try:
                self._port.close()
            except Exception:  # noqa: BLE001
                pass
        self._port = None
