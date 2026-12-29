"""Posición de los decks por lectura de memoria, para programas de DJ que no la dan (pedido del
usuario, 14 diciembre 2026: «para el que no haya análisis de posición usa calibración por memoria»).

Hoy solo Serato DJ (`Capabilities(position=False)`: su posición se estimaba con el PLAY de la
controladora). Es lo mismo que con Rekordbox: el asistente de calibración (`offset_detect`) busca en
la memoria del proceso la posición de cada deck y la guarda como tabla de offsets por versión, aquí en
`<carpeta de offsets>/<programa>/<versión>.json` (`python -m rkbx_practice dj calibrate --software
serato`). Si existe la tabla de la versión EXACTA (o, de prueba, la más cercana de la misma serie,
como en Rekordbox) se lee con `DeckReader` (solo `ReadProcessMemory`, nunca se escribe) y sustituye
a la posición estimada.

**Ojo con la licencia**: la investigación (`docs/app/otros_programas_dj.md`) dejó la memoria de Serato
como último recurso porque su EULA probablemente lo prohíbe. Por eso solo se lee si el usuario ha
calibrado (o puesto) una tabla y `dj.<programa>.memory_position` no está desactivado.
"""

from __future__ import annotations

import logging
import time
from pathlib import Path
from typing import Callable

from ..memory.offsets import OffsetTable, load_offsets_dir, normalize_version
from ..ui.i18n import tr

log = logging.getLogger(__name__)

# Datos que se usan de la tabla (los demás los da el propio programa: historial…). Los mandos del
# mezclador también: en Windows 10 un puerto MIDI es de un solo programa y Serato no deja abrir el de
# la controladora (visto en real, 14 diciembre 2026, Serato DJ Pro 5.2 con DDJ-FLX6).
FIELDS = ("position", "bpm", "fader", "eq_low", "eq_mid", "eq_high", "gain")
_STATE = {"position": "position_s", "bpm": "bpm", "fader": "fader", "eq_low": "eq_low", "eq_mid": "eq_mid",
          "eq_high": "eq_high", "gain": "gain"}
RETRY_S = 10.0
# Programas que se calibran por memoria (además de Rekordbox) y sin mezclador en pantalla
# (los mandos se calibran moviendo la controladora).
CALIBRATABLE = ("rekordbox", "serato")
NO_SCREEN_MIXER = {"serato"}


def calibration_fields(software_id: str) -> set[str] | None:
    """Datos que se calibran en ese programa (None = todos los del asistente, Rekordbox)."""
    return None if software_id == "rekordbox" else set(FIELDS)


def offsets_dir(software_id: str) -> Path:
    from ..paths import user_offsets_dir
    return user_offsets_dir() / software_id


def find_table(directory: Path, version: str | None) -> tuple[OffsetTable, str] | None:
    """(tabla, versión de la que sale): la exacta o, de prueba, la más cercana de la misma serie."""
    v = normalize_version(version)
    tables = load_offsets_dir(directory) if Path(directory).is_dir() else {}
    if not v or not tables:
        return None
    if v in tables:
        return tables[v], v
    from ..memory.offset_store import _distance, _parts, same_series
    near = sorted((x for x in tables if same_series(x, v)),
                  key=lambda x: (_distance(x, v), _parts(x) > _parts(v)))   # empate: la anterior
    return (tables[near[0]], near[0]) if near else None


class MemoryPosition:
    """Lee la posición, el BPM y los mandos calibrados de cada deck de la memoria de otro programa."""

    def __init__(self, software_id: str, process_names: tuple[str, ...], decks: int,
                 directory: Path | None = None, attach: Callable | None = None,
                 clock: Callable[[], float] = time.monotonic):
        self.software_id = software_id
        self.process_names = process_names
        self.decks = decks
        self.directory = Path(directory) if directory is not None else offsets_dir(software_id)
        self._attach = attach
        self._clock = clock
        self._proc = None
        self._reader = None
        self._next_try = 0.0
        self.version: str | None = None
        self.from_version: str | None = None
        self.message = ""
        self.fields: dict[int, tuple[str, ...]] = {}

    @property
    def active(self) -> bool:
        return self._reader is not None

    def connect(self) -> bool:
        """Engancharse al proceso y cargar la tabla. False (con `message`) si no hay tabla o no se puede."""
        from ..memory import process as proc_mod
        from ..memory.deck_reader import DeckReader
        self._next_try = self._clock() + RETRY_S
        attach = self._attach or proc_mod.attach
        proc = None
        for name in self.process_names:
            try:
                proc = attach(name)
                break
            except proc_mod.ProcessNotFound:
                continue
        if proc is None:
            self.message = tr("no se puede leer la memoria del programa")
            return False
        self.version = normalize_version(proc.version)
        found = find_table(self.directory, self.version)
        if found is None:
            proc.close()
            self.message = tr("sin calibrar la posición para la versión {version} (python -m rkbx_practice dj calibrate "
                              "--software {software_id})", version=self.version or "?", software_id=self.software_id)
            return False
        table, from_version = found
        self._proc = proc
        self.from_version = from_version if from_version != self.version else None
        self._reader = DeckReader(proc.access, table, self.decks)
        self.fields = {d: tuple(f for f in FIELDS if f in table.deck_fields(d)) for d in range(1, self.decks + 1)}
        self.message = tr("por memoria: {fields}", fields=", ".join(sorted({f for fs in self.fields.values() for f in fs})))
        if self.from_version:
            self.message += tr(" (offsets de {from_version}, de prueba)", from_version=from_version)
        return True

    def read(self) -> dict[int, dict]:
        """{deck: {"position": s, "bpm": …, "fader": …}} con lo que se ha podido leer (vacío si no hay tabla)."""
        if self._reader is None:
            if self._clock() >= self._next_try:
                self.connect()
            if self._reader is None:
                return {}
        try:
            res = self._reader.read()
        except Exception as exc:  # noqa: BLE001  (el programa se ha cerrado, memoria movida…)
            log.warning("%s: no se pudo leer la memoria: %s", self.software_id, exc)
            self.close()
            return {}
        out: dict[int, dict] = {}
        for d in res.decks:
            vals = {f: getattr(d, attr, None) for f, attr in _STATE.items()}
            vals = {k: v for k, v in vals.items() if v is not None}
            if vals:
                out[d.deck] = vals
        return out

    def close(self) -> None:
        if self._proc is not None:
            try:
                self._proc.close()
            except Exception:  # noqa: BLE001
                pass
        self._proc = None
        self._reader = None
