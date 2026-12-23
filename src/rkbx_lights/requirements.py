"""¿Puede Mixlight funcionar en directo? (CLAUDE.md §19)

Requisito: **posición y fader** de los decks (con ellos se sabe qué deck manda y en qué beat va).
Mixlight solo mira el estado de la conexión (`ConnectionStatus`) y las lecturas (`LiveSnapshot`),
nunca Rekordbox directamente, así sirve igual con otras fuentes (Mixxx, Serato…).

- ``ok``: hay posición y fader en al menos ``MIN_DECKS`` decks → luces en directo.
- ``calibrate``: conectado a Rekordbox pero sin offsets para su versión → calibrar es obligatorio.
- ``limited``: faltan posición o fader (sin offsets de ese dato, o desactivado por leer valores
  imposibles) → acceso limitado: la sesión pregrabada de la demo.
- ``waiting``: aún no hay conexión con el programa de DJ.
"""

from __future__ import annotations

from dataclasses import dataclass

from rkbx_practice.state import ConnectionMode, ConnectionStatus

REQUIRED_FIELDS = ("position", "fader")
MIN_DECKS = 2

OK, CALIBRATE, LIMITED, WAITING = "ok", "calibrate", "limited", "waiting"

# Nombre en la tabla de offsets → nombre para el usuario
FIELD_NAMES = {"position": "posición", "fader": "fader"}


@dataclass(frozen=True)
class RequirementCheck:
    state: str                         # ok / calibrate / limited / waiting
    missing: tuple[str, ...] = ()      # «deck 1: posición»…
    message: str = ""

    @property
    def live_allowed(self) -> bool:
        return self.state == OK


def _disabled_fields(disabled) -> set[tuple[int, str]]:
    out = set()
    for key in disabled or ():
        # «deck1.position»
        head, _, name = str(key).partition(".")
        if head.startswith("deck") and head[4:].isdigit():
            out.add((int(head[4:]), name))
    return out


def check(status: ConnectionStatus | None, disabled=(), capabilities=None) -> RequirementCheck:
    """``capabilities``: lo que declara el programa de DJ (`dj.base.Capabilities`): si dice que no
    da la posición exacta (Serato) o el fader, Mixlight va en acceso limitado aunque esté conectado."""
    if status is None or status.mode == ConnectionMode.DISCONNECTED:
        # Si se sabe el motivo (cerrado, OSC de VirtualDJ apagado…) se dice ese
        return RequirementCheck(WAITING, message=(status.message if status is not None else "")
                                or "Esperando al programa de DJ…")
    software = getattr(status, "software", None) or "el programa de DJ"
    # Lo que declara la fuente en esta conexión (p. ej. Serato con la posición calibrada por memoria)
    # manda sobre lo que el programa da en general (`capabilities`).
    if capabilities is not None and status.deck_fields is None:
        lacking = [FIELD_NAMES[f] for f in REQUIRED_FIELDS if not getattr(capabilities, f, True)]
        if lacking:
            return RequirementCheck(
                LIMITED, tuple(f"{software}: {x}" for x in lacking),
                f"Con {software} Mixlight no recibe estos datos exactos de los decks: {', '.join(lacking)}. "
                "Calibra la posición por memoria (python -m rkbx_practice dj calibrate); mientras, "
                "acceso limitado con la sesión de ejemplo.")
    if status.mode == ConnectionMode.LIMITED:
        return RequirementCheck(
            CALIBRATE,
            message=f"No hay offsets para Rekordbox {status.version or ''}".rstrip() +
                    ": calibra Rekordbox para usar Mixlight en directo (Opciones → Calibrar Rekordbox…). "
                    "Mientras, puedes ver la sesión de ejemplo.")
    if status.deck_fields is None:          # fuente que no lo declara: se supone completa
        return RequirementCheck(OK)
    off = _disabled_fields(disabled)
    good_decks = 0
    missing: list[str] = []
    for deck, fields in status.deck_fields:
        lacking = [f for f in REQUIRED_FIELDS if f not in fields or (deck, f) in off]
        if lacking:
            missing.extend(f"deck {deck}: {FIELD_NAMES[f]}" for f in lacking)
        else:
            good_decks += 1
    if good_decks >= MIN_DECKS:
        return RequirementCheck(OK, tuple(missing))
    return RequirementCheck(
        LIMITED, tuple(missing),
        "Mixlight necesita la posición y el fader de los decks (faltan: " + ", ".join(missing) +
        "). " + ("Calibra esos datos (Opciones → Calibrar Rekordbox…)" if software in ("Rekordbox", "el programa de DJ")
                 else "Calibra la posición por memoria (python -m rkbx_practice dj calibrate)") +
        "; mientras, acceso limitado con la sesión de ejemplo.")
