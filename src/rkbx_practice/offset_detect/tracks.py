"""Qué tema hay en cada deck al calibrar (pedido del usuario, diciembre 2026).

Sustituye al «set fijo de temas» (decisión del usuario, 14 diciembre 2026: quitar «Elegir temas»):
cuando el asistente pide cargar un tema, pregunta **cuál** se ha cargado (``ASK_PREFIX``; la ventana
pone un campo que sugiere temas de la biblioteca; en la línea de órdenes se escribe parte del nombre)
y lo busca en la biblioteca. Así sabe su BPM (de la biblioteca) y su ruta de análisis, y:

- busca el BPM con el valor exacto del tema a pitch 0 % (no hay que escribirlo) y comprueba que la
  dirección sigue al pitch moviéndolo (sin escribir el valor nuevo);
- reconoce la ruta del tema por su ruta ANLZ exacta, así la del tema anterior se descarta sola.

En Serato DJ no hay que escribir nada: su historial dice qué tema hay en cada deck (``auto``).
Si no se reconoce el tema (o no hay biblioteca), se calibra como antes, escribiendo el BPM.
"""

from __future__ import annotations

import re
import time
from dataclasses import asdict, dataclass
from typing import Callable

from ..library.anlz_path import normalize_anlz_key

MIN_BPM_GAP = 1.0          # BPM: con menos diferencia, un tema y otro no se distinguen bien
ASK_PREFIX = "¿Qué tema has cargado en el deck"
MAX_LISTED = 8


@dataclass(frozen=True)
class CalTrack:
    title: str
    artist: str = ""
    bpm: float = 0.0
    anlz: str = ""             # clave normalizada de la ruta ANLZ ("" = desconocida)
    id: str = ""

    @property
    def name(self) -> str:
        return f"«{self.title} — {self.artist}»" if self.artist else f"«{self.title}»"

    @property
    def label(self) -> str:
        """Texto con que se elige (el que pone la lista de sugerencias)."""
        return f"{self.title} — {self.artist}" if self.artist else self.title

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_track(cls, track) -> "CalTrack":
        return cls(title=track.title, artist=track.artist or "", bpm=float(track.bpm or 0.0),
                   anlz=normalize_anlz_key(track.analysis_path) or "", id=str(track.id))

    def path_matches(self, text) -> bool:
        return bool(self.anlz) and isinstance(text, str) and normalize_anlz_key(text) == self.anlz


def catalog_from_library(library, need_anlz: bool = False) -> list[CalTrack]:
    """Temas de la biblioteca que sirven para calibrar: analizados, con BPM (y ruta ANLZ si se pide)."""
    if library is None:
        return []
    out = []
    try:
        tracks = library.all_tracks()
    except Exception:  # noqa: BLE001
        return []
    for t in tracks:
        try:
            ct = CalTrack.from_track(t)
        except Exception:  # noqa: BLE001
            continue
        if 20.0 <= ct.bpm <= 400.0 and ct.title and (ct.anlz or not need_anlz):
            out.append(ct)
    return out


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s.lower().replace("«", "").replace("»", "")).strip()


class TrackSet:
    """Qué tema hay en cada deck: pregunta cuál se carga (o lo lee, en Serato) y lo busca en la biblioteca."""

    def __init__(self, catalog: list[CalTrack], auto: Callable[[int], CalTrack | None] | None = None,
                 auto_wait_s: float = 3.0):
        self.catalog = list(catalog)
        self.auto = auto
        self.auto_wait_s = auto_wait_s
        self.loaded: dict[int, CalTrack | None] = {}

    @property
    def has_paths(self) -> bool:
        return bool(self.catalog) and all(t.anlz for t in self.catalog)

    def current(self, deck: int) -> CalTrack | None:
        return self.loaded.get(deck)

    def forget(self, *decks: int) -> None:
        """Se cargó en el deck un tema que no se ha identificado."""
        for d in decks:
            self.loaded[d] = None

    def describe(self) -> str:
        return (f"{len(self.catalog)} temas analizados en la biblioteca"
                + (" (el tema de cada deck se lee del historial)" if self.auto else ""))

    # --- buscar en la biblioteca ---
    def search(self, text: str) -> list[CalTrack]:
        q = _norm(text)
        if not q:
            return []
        exact = [t for t in self.catalog if _norm(t.label) == q or _norm(t.title) == q]
        if exact:
            return exact
        words = q.split()
        return [t for t in self.catalog if all(w in _norm(t.label) for w in words)]

    def _auto(self, deck: int, before: CalTrack | None) -> CalTrack | None:
        if self.auto is None:
            return None
        end = time.monotonic() + self.auto_wait_s
        while True:
            try:
                t = self.auto(deck)
            except Exception:  # noqa: BLE001
                t = None
            if t is not None and t != before:
                return t
            if time.monotonic() >= end:
                return None
            time.sleep(0.25)

    def identify(self, console, deck: int, before: CalTrack | None = None) -> CalTrack | None:
        """Tema que hay ahora en el deck: del historial (Serato) o preguntando. None = sin identificar."""
        t = self._auto(deck, before)
        if t is not None:
            console.say(f"    En el deck {deck}: {t.name} ({t.bpm:.2f} BPM)")
            return t
        listed: list[CalTrack] = []
        for _ in range(6):
            ans = console.ask(f"{ASK_PREFIX} {deck}? Escribe parte del título o del artista "
                              "(vacío = no lo encuentro)").strip()
            if not ans:
                return None
            if ans.isdigit() and listed and 1 <= int(ans) <= len(listed):
                return listed[int(ans) - 1]
            found = self.search(ans)
            if len(found) == 1:
                return found[0]
            if not found:
                console.say(f"    No encuentro «{ans}» entre los temas analizados de la biblioteca.")
                continue
            listed = found[:MAX_LISTED]
            console.say("    Hay varios:" + "".join(f"\n      {i}) {x.name} ({x.bpm:.2f} BPM)"
                                                  for i, x in enumerate(listed, 1))
                        + "\n    Escribe el número (o más palabras del nombre).")
        return None

    def _problem(self, deck: int, t: CalTrack, before: CalTrack | None) -> str | None:
        if before is not None and t == before:
            return f"Es el mismo tema que ya había en el deck {deck}"
        if before is not None and abs(t.bpm - before.bpm) < MIN_BPM_GAP:
            return f"Tiene casi el mismo BPM que el anterior ({before.bpm:.2f}): así no se distinguen"
        if any(d != deck and x is not None and x == t for d, x in self.loaded.items()):
            return "Ese tema ya está en otro deck"
        return None

    def put(self, console, deck: int, extra: str = "", again: CalTrack | None = None,
            identify: bool = True) -> CalTrack | None:
        """Pide cargar un tema en el deck y lo identifica. `again` = volver a cargar ese mismo tema;
        `identify=False` = un tema cualquiera que no hace falta conocer. None = no identificado."""
        if again is not None:
            console.action(f"Carga otra vez {again.name} en el deck {deck}{extra}")
            self.loaded[deck] = again
            return again
        before = self.loaded.get(deck)
        hint = (f" (otro tema, con un BPM distinto de {before.bpm:.2f})" if before is not None and identify
                else " (otro tema distinto)")
        console.action(f"Carga un tema en el deck {deck}{hint}{extra}")
        if not identify:
            self.loaded[deck] = None
            return None
        for _ in range(4):
            t = self.identify(console, deck, before)
            if t is None:
                self.loaded[deck] = None
                return None
            why = self._problem(deck, t, before)
            if why is None:
                self.loaded[deck] = t
                return t
            console.say(f"    {why}.")
            console.action(f"Carga OTRO tema en el deck {deck}{hint}{extra}")
        self.loaded[deck] = None
        return None
