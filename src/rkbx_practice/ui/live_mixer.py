"""Vista visual de «Probar» en la calibración (pedido del usuario: «como si fuera Rekordbox»).

Decks a los lados (1 y 3 a la izquierda, 2 y 4 a la derecha) con su plato, tema, BPM y tiempo,
y en el centro la mesa con los canales en el orden de Rekordbox (3 · 1 · 2 · 4): TRIM, HI, MID,
LOW, COLOR y fader, el crossfader abajo y el Beat FX arriba. Diseño propio y genérico.
Con la lista de botones de Rekordbox (`DeckControls` en «controls»), abajo de cada deck: MASTER, SYNC, SLIP…, los
pads que se pulsan, el tempo y el cambio de clave.
Lo que no está calibrado sale apagado («—»); lo que no se puede leer, en rojo («✗»).
"""
from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPen
from PySide6.QtWidgets import QSizePolicy, QWidget

from . import theme
from .i18n import tr

MISSING = object()   # dato sin calibrar
ERROR = object()     # dato calibrado que no se puede leer

KNOBS = [("gain", "TRIM"), ("eq_high", "HIGH"), ("eq_mid", "MID"), ("eq_low", "LOW"), ("color_fx", "COLOR")]


# Botones de cada deck: (atributo de DeckControls, texto)
LAMPS = [("master", "MASTER"), ("sync", "SYNC"), ("key_sync", "KEY SYNC"), ("master_tempo", "M. TEMPO"),
         ("slip", "SLIP"), ("quantize", "QUANT."), ("phones", "CASCOS"), ("loop", "LOOP")]
FOOT_H = 60          # alto de los botones y los pads, debajo de cada deck (como poco; crece con el deck)


def _c(name: str, alpha: int | None = None) -> QColor:
    c = QColor(name if name.startswith("#") else (getattr(theme, name, None) or "#888888"))
    if alpha is not None:
        c.setAlpha(alpha)
    return c


def _num(v) -> float | None:
    if v is MISSING or v is ERROR or v is None or isinstance(v, bool):
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def clock_text(s: float) -> str:
    """Minutos y segundos; antes del principio del tema, en negativo."""
    tenths = round(abs(s) * 10)
    return f"{'-' if s < 0 and tenths else ''}{tenths // 600}:{tenths % 600 / 10:04.1f}"


def track_name(path) -> str:
    if not isinstance(path, str) or not path:
        return ""
    parts = [p for p in path.replace("\\", "/").split("/") if p]
    # …/PIONEER/USBANLZ/xxx/yyyyyyyy/ANLZ0000.DAT → la carpeta del tema
    return "/".join(parts[-3:-1]) if len(parts) > 2 else parts[-1]


class LiveMixer(QWidget):
    """Se le pasan los valores con :meth:`set_values` y se repinta."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.decks = 2
        self.deck_vals: list[dict] = [{} for _ in range(4)]
        self.globals: dict = {}
        self.not_given: frozenset = frozenset()      # botones que ese programa no tiene: no se dibujan
        self.setMinimumHeight(300)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

    def set_values(self, decks: int, deck_vals: list[dict], globals_: dict, not_given=()) -> None:
        self.not_given = frozenset(not_given)
        self.decks = max(2, min(4, decks))
        self.deck_vals = deck_vals + [{} for _ in range(4 - len(deck_vals))]
        self.globals = globals_
        self.update()

    # --- ayudas de dibujo ------------------------------------------------------
    def _font(self, size: float, bold: bool = False, mono: bool = False) -> QFont:
        f = QFont(theme.mono_family() if mono else theme.ui_family())
        f.setPointSizeF(size)
        f.setBold(bold)
        return f

    def _val(self, n: int, field: str):
        return self.deck_vals[n - 1].get(field, MISSING)

    def _text(self, p: QPainter, rect: QRectF, text: str, size=8.0, color="TEXT", bold=False, mono=False,
              align=Qt.AlignCenter) -> None:
        p.setPen(_c(color))
        f = self._font(size, bold, mono)
        w = QFontMetricsF(f).horizontalAdvance(text)
        if mono and w > rect.width() > 0:       # un número cortado engaña: se hace más pequeño
            f.setPointSizeF(size * rect.width() / w * 0.97)
        elif w > rect.width() > 0:
            text = QFontMetricsF(f).elidedText(text, Qt.ElideRight, rect.width())
        p.setFont(f)
        p.drawText(rect, align, text)

    def _knob(self, p: QPainter, c: QPointF, r: float, v, label: str, color: str) -> None:
        x = _num(v)
        state_col = _c("TEXT_DIM", 90) if v is MISSING else (_c("#ff4d4d") if v is ERROR else _c(color))
        p.setPen(QPen(_c("BORDER"), 1))
        p.setBrush(_c("BG"))
        p.drawEllipse(c, r, r)
        rect = QRectF(c.x() - r - 3, c.y() - r - 3, 2 * r + 6, 2 * r + 6)
        p.setPen(QPen(_c("LINE3", 120), 2.5, Qt.SolidLine, Qt.RoundCap))
        p.drawArc(rect, int(-45 * 16), int(270 * 16))
        if x is not None:
            x = max(0.0, min(1.0, x))
            # arco de color desde el centro (12 en punto) hasta el valor, como los EQ
            p.setPen(QPen(state_col, 2.5, Qt.SolidLine, Qt.RoundCap))
            p.drawArc(rect, 90 * 16, int(-(x - 0.5) * 270 * 16))
            ang = math.radians(90 - (x - 0.5) * 270)
            p.setPen(QPen(_c("TEXT"), 2, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(c, QPointF(c.x() + math.cos(ang) * r * 0.8, c.y() - math.sin(ang) * r * 0.8))
        else:
            self._text(p, QRectF(c.x() - r, c.y() - r, 2 * r, 2 * r), "✗" if v is ERROR else "—",
                       7, "#ff4d4d" if v is ERROR else "TEXT_DIM")
        self._text(p, QRectF(c.x() - 30, c.y() + r + 1, 60, 11), label, 6.0,
                   "TEXT_DIM" if v is MISSING else "TEXT", bold=True)

    def _fader(self, p: QPainter, rect: QRectF, v, horizontal=False) -> None:
        x = _num(v)
        p.setPen(Qt.NoPen)
        p.setBrush(_c("BG"))
        if horizontal:
            track = QRectF(rect.left(), rect.center().y() - 2, rect.width(), 4)
        else:
            track = QRectF(rect.center().x() - 2, rect.top(), 4, rect.height())
        p.drawRoundedRect(track, 2, 2)
        if x is None:
            self._text(p, rect, "✗" if v is ERROR else "—", 8, "#ff4d4d" if v is ERROR else "TEXT_DIM")
            return
        x = max(0.0, min(1.0, x))
        p.setBrush(_c("ACCENT", 200))
        if horizontal:
            cx = rect.left() + x * rect.width()
            p.drawRoundedRect(QRectF(cx - 6, rect.center().y() - 10, 12, 20), 3, 3)
        else:
            cy = rect.bottom() - x * rect.height()
            fill = QRectF(track.left(), cy, track.width(), rect.bottom() - cy)
            p.drawRoundedRect(fill, 2, 2)
            p.setBrush(_c("#d5d8dd"))
            p.drawRoundedRect(QRectF(rect.center().x() - 11, cy - 5, 22, 10), 3, 3)

    # --- partes ------------------------------------------------------------------
    def _deck(self, p: QPainter, r: QRectF, n: int) -> None:
        if n > self.decks:
            return
        has_buttons = "controls" in self.deck_vals[n - 1]
        buttons = self.deck_vals[n - 1].get("controls")
        master = self._val(n, "is_master") is True or getattr(buttons, "master", None) is True
        p.setPen(QPen(_c("MASTER") if master else _c("BORDER"), 1.5 if master else 1))
        p.setBrush(_c("PANEL_2"))
        p.drawRoundedRect(r, 10, 10)
        pad = 8
        self._text(p, QRectF(r.left() + pad, r.top() + 4, 60, 16), f"DECK {n}", 8, "ACCENT", True, True,
                   Qt.AlignLeft | Qt.AlignVCenter)
        if master:
            self._text(p, QRectF(r.right() - 70, r.top() + 4, 62, 16), "MASTER", 7, "MASTER", True, True,
                       Qt.AlignRight | Qt.AlignVCenter)
        fxon = self._val(n, "fx_on")
        if fxon is True:
            self._text(p, QRectF(r.left() + 60, r.top() + 4, 70, 16), "FX ON", 7, "#FF2BD6", True, True)
        tv = self._val(n, "track_path")
        name = "✗" if tv is ERROR else ("—" if tv is MISSING else (self.deck_vals[n - 1].get("title") or track_name(tv) or tr("(vacío)")))
        self._text(p, QRectF(r.left() + pad, r.top() + 20, r.width() - 2 * pad, 16), name, 8,
                   "#ff4d4d" if tv is ERROR else "TEXT", align=Qt.AlignLeft | Qt.AlignVCenter)
        # plato: gira con la posición (33⅓ rpm)
        if has_buttons:
            foot = max(FOOT_H, min(108.0, r.height() * 0.36))
            self._buttons(p, QRectF(r.left() + pad, r.bottom() - foot - 4, r.width() - 2 * pad, foot), buttons)
            r = r.adjusted(0, 0, 0, -foot - 4)
        tall = r.height() > r.width() * 1.5        # deck alto y estrecho: el plato encima y los números debajo
        side = min(r.width() - 2 * pad, r.height() * 0.5) if tall else min(r.height() - 46, r.width() * 0.45)
        disc = QRectF(r.center().x() - side / 2 if tall else r.left() + pad, r.top() + 44, side, side)
        p.setPen(QPen(_c("BORDER"), 1))
        p.setBrush(_c("BG"))
        p.drawEllipse(disc)
        pos = _num(self._val(n, "position"))
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(_c("LINE3"), 1))
        p.drawEllipse(disc.center(), side * 0.32, side * 0.32)
        if pos is not None:
            ang = math.radians(90 - (pos * 200) % 360)
            c = disc.center()
            p.setPen(QPen(_c("ACCENT"), 3, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(QPointF(c.x() + math.cos(ang) * side * 0.34, c.y() - math.sin(ang) * side * 0.34),
                       QPointF(c.x() + math.cos(ang) * side * 0.48, c.y() - math.sin(ang) * side * 0.48))
        # BPM y tiempo
        info = (QRectF(r.left() + pad, disc.bottom() + 6, r.width() - 2 * pad, 84) if tall else
                QRectF(disc.right() + pad, disc.top(), r.right() - disc.right() - 2 * pad, side))
        bv = self._val(n, "bpm")
        b = _num(bv)
        btxt = "✗" if bv is ERROR else ("—" if b is None else f"{b:.2f}")
        self._text(p, QRectF(info.left(), info.top(), info.width(), info.height() * 0.45), btxt, 17,
                   "#ff4d4d" if bv is ERROR else "ACCENT", True, True, Qt.AlignRight | Qt.AlignBottom)
        self._text(p, QRectF(info.left(), info.top() + info.height() * 0.45, info.width(), 14),
                   "BPM" if getattr(buttons, "tempo_pct", None) is None else f"{buttons.tempo_pct:+.1f} % · BPM", 7,
                   "TEXT_DIM", True, True, Qt.AlignRight | Qt.AlignTop)
        pv = self._val(n, "position")
        ptxt = "✗" if pv is ERROR else ("—" if pos is None else clock_text(pos))
        self._text(p, QRectF(info.left(), info.top() + info.height() * 0.62, info.width(), 22), ptxt, 12,
                   "#ff4d4d" if pv is ERROR else "TEXT", True, True, Qt.AlignRight | Qt.AlignVCenter)

    def _buttons(self, p: QPainter, r: QRectF, c) -> None:
        """Botones encendidos o apagados; con borde de puntos, los que aún no se saben (sin controladora)."""
        z = r.height() / FOOT_H
        cols, gap, h = 4, 3, 13 * z
        w = (r.width() - gap * (cols - 1)) / cols
        for i, (attr, label) in enumerate(x for x in LAMPS if x[0] not in self.not_given):
            v = getattr(c, attr, None)
            box = QRectF(r.left() + (i % cols) * (w + gap), r.top() + (i // cols) * (h + gap), w, h)
            p.setPen(QPen(_c("ACCENT") if v else _c("BORDER"), 1, Qt.DotLine if v is None else Qt.SolidLine))
            p.setBrush(_c("ACCENT", 60) if v else Qt.NoBrush)
            p.drawRoundedRect(box, 3, 3)
            self._text(p, box, tr(label), min(7.5, 6.0 * z), "TEXT" if v else "TEXT_DIM", bold=bool(v))
        # pads: el que se está pulsando y de qué modo es
        jump, pad_fx, hot = (getattr(c, a, None) for a in ("jump_pad", "pad_fx", "hot_pad"))
        pad, y = pad_fx or hot or jump, r.top() + 2 * (h + gap) + 1
        s = min(11.0 * z, (r.width() * 0.6 - 7 * gap) / 8)
        for i in range(8):
            on = bool(pad) and (pad - 1) % 8 == i       # 0 = se ha pulsado, sin saber cuál
            p.setPen(QPen(_c("ACCENT") if on else _c("BORDER"), 1))
            p.setBrush(_c("ACCENT") if on else Qt.NoBrush)
            p.drawRoundedRect(QRectF(r.left() + i * (s + gap), y, s, s), 2, 2)
        left = r.left() + 8 * (s + gap) + 2
        what = (f"PAD FX {pad_fx}" if pad_fx else f"HOT CUE {hot}" if hot else
                f"BEAT JUMP {jump or ''}".strip() if jump is not None else "PADS")
        self._text(p, QRectF(left, y - 1, r.right() - left, s + 2), what, min(8.0, 6.5 * z), "TEXT" if pad is not None else "TEXT_DIM", pad is not None,
                   align=Qt.AlignLeft | Qt.AlignVCenter)
        # en qué está el deck, cuánto se ha movido la clave y el hot cue más cercano
        state = {0: "vacío", 1: "sonando", 2: "en pausa", 3: "en el cue"}.get(getattr(c, "status", None))
        shift, hot = getattr(c, "key_shift", None), getattr(c, "near_hot_cue", None)
        parts = [tr(state) if state else "—", None if shift is None else tr("clave {n}", n=f"{shift:+d}" if shift else "0"),
                 f"HOT CUE {hot}" if hot and getattr(c, "status", 0) else None]
        self._text(p, QRectF(r.left(), y + s + 2, r.width(), 13 * z), " · ".join(x for x in parts if x), min(8.0, 7 * z), "TEXT_DIM",
                   align=Qt.AlignLeft | Qt.AlignVCenter)

    def _fx_units(self, p: QPainter, r: QRectF, slots: dict) -> QRectF:
        """Cada unidad de efectos con los suyos: encendidos en magenta los que están puestos. Dos de tres en
        Rekordbox y Serato; en Mixxx, las que tengan algún efecto (hasta cuatro de cuatro)."""
        h, gap = 25.0, 3.0
        units = sorted({1, 2} | {u for u, _ in slots})
        per_unit = max(3, *(k for _, k in slots))
        for i, unit in enumerate(units):
            y = r.top() + i * (h + gap)
            own = [s for (u, _), s in slots.items() if u == unit]
            where = "+".join([*map(str, own[0].decks), *(["M"] if own[0].master else [])]) if own else ""
            self._text(p, QRectF(r.left(), y, 34, 13), f"FX{unit}", 7.5, "TEXT", True, True)
            self._text(p, QRectF(r.left(), y + 12, 34, 11), where or "—", 6.5, "TEXT_DIM", mono=True)
            w = (r.width() - 36) / per_unit
            for k in range(1, per_unit + 1):
                s, box = slots.get((unit, k)), QRectF(r.left() + 36 + (k - 1) * w, y, w - gap, h)
                on = s is not None and s.on
                p.setPen(QPen(_c("#FF2BD6" if on else "BORDER"), 1))
                p.setBrush(_c("#FF2BD6", 70) if on else _c("BG"))
                p.drawRoundedRect(box, 5, 5)
                if s is None:
                    continue
                more = " · ".join(x for x in (s.beat, None if s.level is None else f"{s.level * 100:.0f} %") if x)
                self._text(p, QRectF(box.left(), y + 1, box.width(), 13), (s.fx or "?").upper(), 7, "TEXT" if on else "TEXT_DIM", on)
                self._text(p, QRectF(box.left(), y + 12, box.width(), 11), more, 6.5, "TEXT" if on else "TEXT_DIM", mono=True)
        return QRectF(r.left(), r.top(), r.width(), len(units) * (h + gap) - gap)

    def _mixer(self, p: QPainter, r: QRectF) -> None:
        p.setPen(QPen(_c("BORDER"), 1))
        p.setBrush(_c("PANEL_2"))
        p.drawRoundedRect(r, 10, 10)
        order = [3, 1, 2, 4] if self.decks >= 4 else list(range(1, self.decks + 1))
        if self.decks == 3:
            order = [3, 1, 2]
        g = self.globals
        # Beat FX arriba
        fx_h = 30
        fx = QRectF(r.left() + 6, r.top() + 6, r.width() - 12, fx_h)
        slots = {(s.unit, s.slot): s for s in g.get("fx_slots") or ()}
        if slots:
            fx = self._fx_units(p, fx, slots)
        else:
            p.setPen(QPen(_c("BORDER"), 1))
            on = g.get("beat_fx_on", MISSING) is True or any(self._val(n, "fx_on") is True for n in order)
            p.setBrush(_c("#FF2BD6", 50) if on else _c("BG"))
            p.drawRoundedRect(fx, 6, 6)
            parts = []
            for f in ("beat_fx_type", "beat_fx_beat"):
                v = g.get(f, MISSING)
                if v is not MISSING:
                    parts.append("✗" if v is ERROR else str(v if v is not None else "—"))
            lv = _num(g.get("beat_fx_level", MISSING))
            if lv is not None:
                parts.append(f"{lv * 100:.0f} %")
            self._text(p, fx, ("BEAT FX " + ("ON" if on else "OFF") + ("  ·  " + "  ·  ".join(parts) if parts else "")),
                       7.5, "#FF2BD6" if on else "TEXT_DIM", True, True)
        # canales
        top = fx.bottom() + 6
        xf_h = 34
        area = QRectF(r.left() + 6, top, r.width() - 12, r.bottom() - top - xf_h - 6)
        cw = area.width() / len(order)
        knob_zone = area.height() * 0.6
        rad = max(6.0, min(cw * 0.24, ((knob_zone - 14) / len(KNOBS) - 18) / 2, 15.0))     # que quepa su nombre debajo
        colors = {"gain": "TEXT", "eq_high": "ACCENT", "eq_mid": "ACCENT", "eq_low": "ACCENT", "color_fx": "#C6FF3D"}
        for i, n in enumerate(order):
            col = QRectF(area.left() + i * cw, area.top(), cw, area.height())
            self._text(p, QRectF(col.left(), col.top(), cw, 14), str(n), 9, "TEXT", True, True)
            step = (knob_zone - 14) / len(KNOBS)
            for k, (f, label) in enumerate(KNOBS):
                c = QPointF(col.center().x(), col.top() + 14 + step * k + step * 0.42)
                self._knob(p, c, rad, self._val(n, f), label, colors[f])
            frect = QRectF(col.left(), col.top() + knob_zone + 8, cw, col.height() - knob_zone - 22)
            fv = self._val(n, "fader")
            self._fader(p, frect, fv)
            x = _num(fv)
            self._text(p, QRectF(col.left(), col.bottom() - 13, cw, 13),
                       "" if x is None else f"{x * 100:.0f} %", 7, "TEXT_DIM", mono=True)
        # crossfader
        xr = QRectF(r.left() + r.width() * 0.2, r.bottom() - xf_h, r.width() * 0.6, xf_h - 8)
        self._fader(p, xr, g.get("crossfader", MISSING), horizontal=True)
        self._text(p, QRectF(r.left(), r.bottom() - 12, r.width(), 10), "CROSSFADER", 6, "TEXT_DIM", True, True)

    def paintEvent(self, _event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(4, 4, -4, -4)
        mix_w = min(max(r.width() * 0.4, 70.0 * min(self.decks, 4)), r.width() * 0.5)
        side_w = (r.width() - mix_w - 16) / 2
        mix = QRectF(r.left() + side_w + 8, r.top(), mix_w, r.height())
        rows = 2 if self.decks > 2 else 1
        h = (r.height() - 8 * (rows - 1)) / rows
        for col, decks in ((r.left(), (1, 3)), (mix.right() + 8, (2, 4))):
            for j, n in enumerate(decks[:rows]):
                self._deck(p, QRectF(col, r.top() + j * (h + 8), side_w, h), n)
        self._mixer(p, mix)
        p.end()
