"""Fuentes de estado en vivo.

- :class:`MemorySource`: lee la memoria de rekordbox.exe (Windows, solo lectura).
- :class:`ScriptedSource`: reproduce una secuencia de estados (tests y demo sin Rekordbox).

Plan B (si la memoria falla tras una actualización): una fuente basada en UI
Automation que lea el texto de los decks. Bastaría con implementar esta misma
interfaz; está pendiente de confirmar (ver CLAUDE.md §13).
"""

from __future__ import annotations

import logging
import time
from pathlib import Path
from typing import Callable, Iterable, Protocol

from .. import compat_report
from ..config import AppConfig
from ..memory.controls import ControlReader, ControlsLayout, NamedDeckData, apply_controls
from ..memory.deck_reader import DeckReader, ReadResult
from ..memory.offset_store import add_named_fields, find_controls, find_table
from ..memory.offsets import normalize_version
from ..state import ConnectionMode, ConnectionStatus, DeckState, MixerState
from ..ui.i18n import tr

log = logging.getLogger(__name__)

LOOK_MISSING_S = 10.0        # cada cuánto se mira si hay controles que no aparecen


class SourceError(RuntimeError):
    """La fuente no está disponible o se ha perdido la conexión."""


class DeckSource(Protocol):
    def connect(self) -> ConnectionStatus: ...
    def read(self) -> ReadResult: ...
    def is_alive(self) -> bool: ...
    def close(self) -> None: ...


class MemorySource:
    def __init__(self, cfg: AppConfig, attach: Callable | None = None):
        self.cfg = cfg
        self._attach = attach
        self._proc = None
        self._reader: DeckReader | None = None
        self._controls: ControlReader | None = None
        self._named = NamedDeckData()
        self.version: str | None = None
        self._lacking: tuple[str, ...] = ()      # datos que la tabla no tiene
        self._from = ""
        self._next_look = 0.0

    def connect(self) -> ConnectionStatus:
        from ..memory import process as proc_mod
        attach = self._attach or proc_mod.attach
        try:
            self._proc = attach(self.cfg.rekordbox.process_name)
        except proc_mod.ProcessNotFound as exc:
            raise SourceError(str(exc)) from exc
        self.version = normalize_version(self._proc.version)
        found = find_table(self.cfg, self.version, getattr(self._proc, "access", None))
        if found is None:
            self._reader = None
            if self.cfg.rekordbox.use_nearby_versions:       # sin eso no se ha buscado nada
                compat_report.missing("Rekordbox", self.version, ["todos los controles"])
            return ConnectionStatus(
                ConnectionMode.LIMITED, self.version,
                tr("Esta versión de Rekordbox ({version}) todavía no se puede leer. La biblioteca y las sesiones "
                   "funcionan, pero la app no ve lo que pasa en los decks. Puedes calibrarla en Opciones → Calibrar o "
                   "probar el programa de DJ…", version=self.version or "?"))
        other_version = found.source == "nearby"
        table = add_named_fields(self.cfg, found.table.by_class() if other_version else found.table, self.version)
        if table.pointer_size != self._proc.access.pointer_size:
            self._reader = None
            return ConnectionStatus(ConnectionMode.LIMITED, self.version,
                                    tr("El tamaño de puntero de los offsets no coincide con el proceso."))
        self._reader = DeckReader(self._proc.access, table, self.cfg.rekordbox.decks,
                                  self.cfg.mixer.crossfader_enabled,
                                  disable_after=self.cfg.rekordbox.disable_field_after)
        if other_version:
            self._reader.wait_objects()
        layout = ControlsLayout.from_dict(find_controls(self.cfg, table, self.version))
        self._controls = ControlReader(self._proc.access, layout) if layout else None
        self._named = NamedDeckData(trust_table=found.source in ("local", "download"))
        msg = (tr("Lectura en vivo activa.") if found.source == "local" else
               tr("Lectura en vivo activa ({label}).", label=found.label))
        if found.source == "nearby":
            msg += (tr(" Rekordbox {version} aún no tiene offsets propios: se prueban los de {from_version} y "
                       "puede que algún dato no funcione.", version=self.version, from_version=found.from_version))
        if found.source != "local":
            # Offsets que no se han probado en este PC: lo imposible se desactiva desde el principio.
            bad = self._reader.check_now()
            if bad:
                msg += tr(" Desactivado por valores imposibles: {disabled}.", disabled=", ".join(sorted(bad)))
        listed = {"bpm", "position"} if layout else set()       # estos salen también de la lista de controles
        missing = [m for m in table.missing_fields(self.cfg.rekordbox.decks) if m.split(": ")[-1] not in listed]
        self._lacking = tuple(missing)
        self._from = f"{found.source} {found.from_version or ''}".strip()
        self._next_look = 0.0
        if missing:
            msg += tr(" No se lee: {missing}.", missing=", ".join(missing))
        if found.notes:
            log.info("Firmas: %s", "; ".join(found.notes))
        deck_fields = tuple((d, tuple(sorted(listed | set(table.deck_fields(d)))))
                            for d in range(1, self.cfg.rekordbox.decks + 1))
        return ConnectionStatus(ConnectionMode.FULL, self.version, msg,
                                offsets_from=found.from_version if found.source == "nearby" else None,
                                deck_fields=deck_fields)

    def read(self) -> ReadResult:
        if self._proc is None:
            raise SourceError(tr("No conectado"))
        if self._reader is None:
            raise SourceError(tr("Modo limitado: sin lectura en vivo"))
        res = self._reader.read()
        if self._controls is not None:
            try:
                controls = self._controls.read()
                res = apply_controls(self._named.apply(res, controls), controls)
            except Exception:  # noqa: BLE001  (los botones son un extra: sin ellos sigue lo de siempre)
                log.exception("Lista de controles desactivada")
                self._controls = None
        if time.monotonic() >= self._next_look:
            self._next_look = time.monotonic() + LOOK_MISSING_S
            self._report_missing(res)
        return res

    def _report_missing(self, res: ReadResult) -> None:
        """Avisa de los controles que no se encuentran en esta versión (compat_report.py)."""
        what = [*self._lacking, *(f"{d} (valores imposibles)" for d in res.disabled), *self._reader.not_found()]
        if self._controls is None or self._controls.missing:
            what.append("lista de controles por nombre")
        compat_report.missing("Rekordbox", self.version, what, self._from)

    def is_alive(self) -> bool:
        return self._proc is not None and self._proc.is_alive()

    def close(self) -> None:
        if self._proc is not None:
            self._proc.close()
        self._proc = None
        self._reader = None
        self._controls = None


class ScriptedSource:
    """Devuelve una lista de estados en orden; al terminar repite el último."""

    def __init__(self, frames: Iterable[tuple[tuple[DeckState, ...], MixerState]],
                 version: str = "simulado", mode: ConnectionMode = ConnectionMode.FULL):
        self._frames = list(frames)
        self._i = 0
        self.version = version
        self.mode = mode
        self.connected = False

    def connect(self) -> ConnectionStatus:
        self.connected = True
        return ConnectionStatus(self.mode, self.version, "Fuente simulada")

    def read(self) -> ReadResult:
        if not self.connected:
            raise SourceError(tr("No conectado"))
        decks, mixer = self._frames[min(self._i, len(self._frames) - 1)]
        self._i += 1
        return ReadResult(decks, mixer, [], 1)

    @property
    def finished(self) -> bool:
        return self._i >= len(self._frames)

    def is_alive(self) -> bool:
        return self.connected

    def close(self) -> None:
        self.connected = False


def default_source(cfg: AppConfig) -> DeckSource:
    return MemorySource(cfg)


def offsets_dir(cfg: AppConfig) -> Path:
    return cfg.resolve_path(cfg.rekordbox.offsets_dir)
