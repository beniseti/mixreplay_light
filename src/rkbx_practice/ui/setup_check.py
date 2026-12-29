"""«Comprobar mi equipo»: tutorial tras instalar la app (pedido del usuario, 25 diciembre 2026) y en Ayuda.

Va paso a paso y se marca solo: el programa de DJ está abierto, su versión sirve, y el tema, la posición y los
faders de los decks 1 y 2 se mueven en la pantalla igual que en el equipo. Al lado, la mesa en vivo
(:class:`.live_mixer.LiveMixer`). Vale para cualquier programa: solo mira el estado de la conexión y las lecturas.
La tienda de Mixlight pide haberlo hecho antes de comprar.

Con ``standalone`` es la ventana del comprobador sin instalar (:mod:`.check_tool`): no calibra ni guarda nada y,
al acabar, dice el resultado en vez de cerrarse.
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from urllib.parse import quote

from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices, QGuiApplication
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from ..branding import EDITION
from ..state import ConnectionMode
from .i18n import language, tr

log = logging.getLogger(__name__)

DECKS = (1, 2)
NEEDED = ("position", "fader")          # sin esto las luces no pueden seguir al DJ
EQS = ("eq_low", "eq_mid", "eq_high")
PLAY_S = 1.5                            # segundos de música que tienen que avanzar
LOW, HIGH = 0.06, 0.94                  # «abajo del todo» y «arriba del todo»
HELP_AFTER_S = 25                       # sin avanzar en un paso: se dice qué mirar
SUPPORT = "soporte@mixreplay.com"
DONE, LATER = "done", "later"           # ui.setup_check


@dataclass
class _Deck:
    loaded: bool = False
    bpm: bool = False
    pos: float | None = None
    played: float = 0.0
    lo: dict = field(default_factory=dict)
    hi: dict = field(default_factory=dict)

    def feed(self, d) -> None:
        self.loaded = self.loaded or bool(d.track_path or d.track_id)
        self.bpm = self.bpm or bool(d.bpm)
        if d.position_s is not None:
            step = d.position_s - self.pos if self.pos is not None else 0.0
            if 0 < step < 1:                # reproduciendo; un salto no cuenta
                self.played += step
            self.pos = d.position_s
        for f in ("fader", *EQS):
            v = getattr(d, f)
            if v is not None:
                self.lo[f] = min(v, self.lo.get(f, v))
                self.hi[f] = max(v, self.hi.get(f, v))

    def swept(self, f: str) -> bool:
        return self.lo.get(f, 1.0) <= LOW and self.hi.get(f, 0.0) >= HIGH


class SetupCheck:
    """La lógica, sin ventana. ``feed`` recibe el estado y la última lectura; ``steps`` dice cómo va cada paso."""

    STEPS = ("program", "version", "play1", "fader1", "play2", "fader2", "eq")

    def __init__(self, capabilities=None):
        self.capabilities = capabilities
        self.decks = {n: _Deck() for n in DECKS}
        self.status = None
        self._read = 0.0

    def connected(self) -> bool:
        return self.status is not None and self.status.mode != ConnectionMode.DISCONNECTED

    def fields(self, n: int) -> set[str] | None:
        """Datos que da el programa en ese deck; None = no lo dice y se suponen todos."""
        st = self.status
        if st is None or st.deck_fields is None:
            caps = self.capabilities
            if caps is None:
                return None
            return {"track_path", "bpm", *EQS, *(f for f in NEEDED if getattr(caps, f, True))}
        return set(dict(st.deck_fields).get(n, ()))

    def version_ok(self) -> bool:
        return (self.connected() and self.status.mode == ConnectionMode.FULL
                and all(self.fields(n) is None or set(NEEDED) <= self.fields(n) for n in DECKS))

    def has_eq(self) -> bool:
        return all(self.fields(n) is None or "eq_low" in self.fields(n) for n in DECKS)

    def feed(self, status, snap) -> None:
        self.status = status
        if snap is None or snap.t == self._read or not self.connected() or status.mode != ConnectionMode.FULL:
            return
        self._read = snap.t
        for d in snap.decks:
            if d.deck in self.decks:
                self.decks[d.deck].feed(d)

    def done(self, step: str) -> bool:
        if step == "program":
            return self.connected()
        if step == "version":
            return self.version_ok()
        if step == "eq":
            return not self.has_eq() or all(self.decks[n].swept("eq_low") for n in DECKS)
        deck = self.decks[int(step[-1])]
        if step.startswith("play"):
            return deck.loaded and deck.bpm and deck.played >= PLAY_S
        return deck.swept("fader")

    def current(self) -> str | None:
        """El primero sin hacer: el programa y la versión, siempre antes que lo demás."""
        return next((s for s in self.STEPS if not self.done(s)), None)


def should_offer(cfg) -> bool:
    """Tras instalar la app, una vez. Desde el código solo está en el menú Ayuda."""
    from ..paths import installed_mode
    return installed_mode() and not cfg.ui.setup_check


class SetupCheckDialog(QDialog):
    def __init__(self, win, clock=time.monotonic, standalone: bool = False):
        super().__init__(None if standalone else win)
        from . import neon, theme
        from .live_mixer import LiveMixer
        self.win, self.cfg, self.clock, self.standalone = win, win.cfg, clock, standalone
        self._confirmed = False
        self._new_check()
        if standalone:
            self.setWindowFlag(Qt.WindowMinimizeButtonHint)
            self.setWindowFlag(Qt.WindowContextHelpButtonHint, False)
        self.setWindowTitle(tr("Comprobar mi equipo"))
        self.resize(960, 640)
        root = QVBoxLayout(self)
        root.setContentsMargins(22, 18, 22, 16)
        root.setSpacing(10)
        root.addWidget(neon.title(tr("Comprueba que funciona con tu equipo"), 15) if theme.is_neon()
                       else QLabel("<h3>" + tr("Comprueba que funciona con tu equipo") + "</h3>"))
        intro = QLabel(tr("Son unos dos minutos. Haz lo que dice cada paso en tu programa o en tu controladora: "
                          "se marca solo cuando la app lo ve."))
        intro.setWordWrap(True)
        root.addWidget(intro)

        body = QHBoxLayout()
        body.setSpacing(18)
        left = QWidget()
        left.setFixedWidth(370)
        col = QVBoxLayout(left)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(14)
        self.rows: dict[str, tuple[QLabel, QLabel, QLabel]] = {}
        for s in SetupCheck.STEPS:
            mark, name, detail = QLabel(), QLabel(), QLabel()
            mark.setFixedWidth(20)
            name.setWordWrap(True)
            detail.setWordWrap(True)
            detail.setProperty("role", "dim")
            box = QVBoxLayout()
            box.setSpacing(2)
            box.addWidget(name)
            box.addWidget(detail)
            if s == "version":
                self.fix_row = QWidget()
                fr = QHBoxLayout(self.fix_row)
                fr.setContentsMargins(0, 4, 0, 0)
                self.calibrate_btn = QPushButton(tr("Calibrar…"))
                self.calibrate_btn.clicked.connect(self.calibrate)
                if standalone:
                    self.calibrate_btn.hide()
                self.versions_btn = QPushButton(tr("Versiones compatibles"))
                self.versions_btn.clicked.connect(self.open_versions)
                fr.addWidget(self.calibrate_btn)
                fr.addWidget(self.versions_btn)
                fr.addStretch(1)
                box.addWidget(self.fix_row)
            row = QHBoxLayout()
            row.addWidget(mark)
            row.addLayout(box, 1)
            col.addLayout(row)
            self.rows[s] = (mark, name, detail)
        col.addStretch(1)
        body.addWidget(left)
        right = QVBoxLayout()
        self.mixer = LiveMixer()
        right.addWidget(self.mixer, 1)
        self.note = note = QLabel(
            tr("Lo que sale con «—» no se lee en tu versión. Sin los EQ no se marcan los bass swaps.")
            if EDITION == "mixreplay" else              # sin las luces instaladas
            tr("Lo que sale con «—» no se lee en tu versión. Las luces necesitan el tema, la posición y el "
               "fader; los EQ solo deciden cuando los dos faders están igual."))
        note.setWordWrap(True)
        note.setProperty("role", "dim")
        right.addWidget(note)
        body.addLayout(right, 1)
        root.addSpacing(6)
        root.addLayout(body, 1)

        self.result = QLabel()
        self.result.setWordWrap(True)
        self.result.setOpenExternalLinks(True)
        root.addWidget(self.result)
        brow = QHBoxLayout()
        self.skip_btn = QPushButton(tr("Cerrar") if standalone else tr("Ahora no"))
        self.skip_btn.clicked.connect(self.later)
        self.bad_btn = QPushButton(tr("Algo no cuadra"))
        self.bad_btn.clicked.connect(self.write_support)
        self.ok_btn = QPushButton(tr("Sí, se mueve igual"))
        self.ok_btn.setProperty("role", "primary")
        self.ok_btn.clicked.connect(self.finish)
        brow.addWidget(self.skip_btn)
        brow.addStretch(1)
        brow.addWidget(self.bad_btn)
        brow.addWidget(self.ok_btn)
        root.addLayout(brow)

        self._step: str | None = ""
        self._since = self.clock()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(100)
        self.tick()

    def _new_check(self) -> None:
        self._backend = getattr(self.win.ctl, "backend", None)
        self.check = SetupCheck(getattr(self._backend, "capabilities", None))

    # --- textos ------------------------------------------------------------------
    @property
    def program(self) -> str:
        st = self.check.status
        return getattr(st, "software", None) or getattr(getattr(self.win.ctl, "backend", None), "name", "Rekordbox")

    def texts(self, s: str) -> tuple[str, str]:
        p, st = self.program, self.check.status
        if s == "program":
            opening = getattr(self.win, "opening", None)
            if opening:
                return tr("Conectando con {program}…", program=opening), ""
            if self.standalone and self._backend is None:
                return tr("Abre tu programa de DJ"), tr("Rekordbox, Serato DJ o Mixxx. Conecta también tu controladora.")
            return tr("Abre {program}", program=p), tr("Conecta también tu controladora.")
        if s == "version":
            v = f"{p} {st.version}" if st is not None and st.version else p
            if not self.check.done(s):
                if self.standalone and self._backend is None:
                    return tr("La versión de tu programa"), ""
                if self.standalone:
                    return tr("Tu versión de {program}", program=p), (
                        tr("{version} aún no está en la lista de compatibles. Usa una de esas versiones, o instala "
                           "Mixlight (gratis) y calíbrala tú: son unos 20 minutos.", version=v)
                        if self.check.connected() else "")
                return tr("Tu versión de {program}", program=p), (
                    tr("{version} aún no está preparado en este PC. Puedes calibrarlo aquí (unos 20 minutos) o "
                       "usar una de las versiones compatibles.", version=v) if self.check.connected() else "")
            if st.offsets_from:
                return (tr("{version}: de prueba", version=v),
                        tr("Se usan los datos de la {other}: fíjate bien en los pasos siguientes.", other=st.offsets_from))
            return tr("{version}: compatible", version=v), ""
        if s == "eq":
            if self.check.connected() and not self.check.has_eq():
                return tr("EQ de graves: no se lee en tu versión"), ""
            return (tr("Gira el EQ de graves (LOW)"),
                    tr("En los decks 1 y 2, de un extremo al otro."))
        n = int(s[-1])
        if s.startswith("play"):
            return (tr("Carga un tema en el deck {n} y dale al play", n=n),
                    tr("Tienen que salir su BPM y su tiempo, y el tiempo tiene que avanzar."))
        return (tr("Mueve el fader del deck {n}", n=n),
                tr("Bájalo del todo y súbelo del todo."))

    # --- refresco ------------------------------------------------------------------
    def tick(self) -> None:
        if self.standalone and getattr(self.win.ctl, "backend", None) is not self._backend:
            self._new_check()                   # se ha abierto un programa, u otro distinto
        c = self.check
        c.feed(self.win.live_status(), self.win._last_snapshot)
        cur = c.current()
        if cur != self._step:
            self._step, self._since = cur, self.clock()
        stuck = cur not in (None, "version") and self.clock() - self._since > HELP_AFTER_S
        for s, (mark, name, detail) in self.rows.items():
            ok, now = c.done(s), s == cur
            title, text = self.texts(s)
            if now and stuck:
                text += " " + (tr("¿Sigue igual? Mira que esté abierto en este PC.") if s == "program" else
                               tr("¿No se mueve en la pantalla? Pulsa «Algo no cuadra» y lo miramos."))
            mark.setText("✓" if ok else ("●" if now else "○"))
            mark.setStyleSheet("color: " + ("#4CC38A" if ok else _accent() if now else "#8A8A93") + "; font-weight: 700;")
            name.setText(f"<b>{title}</b>" if now else title)
            show = now or (s == "version" and ok)
            detail.setText(text)
            detail.setVisible(bool(text) and show)
        self.fix_row.setVisible(cur == "version")
        self.note.setVisible(c.version_ok())
        self._update_mixer()
        if self._confirmed:
            return
        ready = cur is None
        self.ok_btn.setEnabled(ready)
        self.result.setText("<b>" + tr("Último paso: ¿se ha movido todo en la pantalla igual que en tu equipo?") + "</b>"
                            if ready else "")

    def _update_mixer(self) -> None:
        from .live_mixer import MISSING
        snap, n = self.win._last_snapshot, max(2, min(4, self.cfg.rekordbox.decks))
        vals = []
        live = self.check.connected() and self.check.status.mode == ConnectionMode.FULL
        for i in range(1, n + 1):
            d = snap.deck(i) if snap is not None and live else None
            if d is None:
                vals.append({})
                continue
            fields = self.check.fields(i)
            v = {"track_path": d.track_path, "bpm": d.bpm, "position": d.position_s, "fader": d.fader, "gain": d.gain,
                 "color_fx": d.color_fx, **{f: getattr(d, f) for f in EQS}}
            for f in v:
                if (fields is not None and f not in fields and f != "track_path") or (v[f] is None and f in ("gain", "color_fx")):
                    v[f] = MISSING
            t = self.win.library.track(d.track_id) if d.track_id and self.win.library is not None else None
            if t is not None:
                v["title"] = " · ".join(x for x in (t.title, t.artist) if x)
            vals.append(v)
        xf = snap.mixer.crossfader if snap is not None and live else None
        self.mixer.set_values(n, vals, {} if xf is None else {"crossfader": xf})

    # --- botones ---------------------------------------------------------------------
    def calibrate(self) -> None:
        self.win.show_calibrate()

    def _web(self, path: str) -> None:
        base = (self.cfg.cloud.url or "https://mixreplay.com").rstrip("/")
        QDesktopServices.openUrl(QUrl(base + ("/en" if language() == "en" else "") + path))

    def open_versions(self) -> None:
        self._web("/?web=1#compatibilidad" if EDITION == "mixreplay" else "/mixlight/#requisitos")

    def report(self) -> str:
        """Lo que hace falta para mirarlo: programa, versión y qué pasos no salen. Sin datos del usuario."""
        st = self.check.status
        lines = [f"{self.program} {getattr(st, 'version', None) or '?'}",
                 *(f"[{'x' if self.check.done(s) else ' '}] {self.texts(s)[0]}" for s in SetupCheck.STEPS)]
        return "\n".join(lines)

    def write_support(self) -> None:
        subject = tr("Comprobar mi equipo") + f" · {self.program}"
        body = tr("Cuéntanos qué no se mueve bien:") + "\n\n\n" + self.report()
        QDesktopServices.openUrl(QUrl(f"mailto:{SUPPORT}?subject={quote(subject)}&body={quote(body)}"))
        QGuiApplication.clipboard().setText(body)       # puede no haber programa de correo en ese PC
        self.bad_btn.setText(tr("Copiado: escribe a {mail}", mail=SUPPORT))

    def _save(self, value: str) -> None:
        self.cfg.ui.setup_check = value
        if self.cfg.source_path is not None:
            from ..config import save_value
            try:
                save_value(self.cfg.source_path, ["ui", "setup_check"], value)
            except OSError:
                log.exception("No se pudo guardar la comprobación del equipo")

    def later(self) -> None:
        self.reject()

    def reject(self) -> None:                 # también Esc y la X: no se vuelve a abrir sola
        if self.cfg.ui.setup_check != DONE:
            self._save(LATER)
        super().reject()

    def finish(self) -> None:
        if self.standalone:
            self._confirmed = True
            self.result.setText("<b>" + tr("Tu equipo funciona con Mixlight. Ya puedes cerrar esta ventana.") + "</b>")
            self.ok_btn.hide()
            self.bad_btn.hide()
            return
        self._save(DONE)
        self.accept()

    def done(self, r: int) -> None:
        self.timer.stop()
        super().done(r)


def _accent() -> str:
    from . import theme
    return getattr(theme, "ACCENT", None) or "#22E5FF"
