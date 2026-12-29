"""Aviso de lecciones de la academia sin entregar (pedido del usuario, 29 diciembre 2026). Llegan con la cuenta
(``pending_lessons`` de ``/api/v1/me``); sin conexión no hay cuenta que leer y no se avisa."""

from __future__ import annotations

import webbrowser

from PySide6.QtCore import QDate, QLocale
from PySide6.QtWidgets import QMessageBox

from ..branding import APP_NAME
from .i18n import language, tr


def pending(state) -> list[dict]:
    return list((getattr(state, "account", None) or {}).get("pending_lessons") or [])


def button_text(rows: list[dict]) -> str:
    return tr("1 entrega pendiente") if len(rows) == 1 else tr("{n} entregas pendientes", n=len(rows))


def _line(row: dict) -> str:
    title, due = row.get("title") or "", QDate.fromString(row.get("due") or "", "yyyy-MM-dd")
    if not due.isValid():
        return title
    today = QDate.currentDate()
    if due == today:
        return tr("{title}: se entrega hoy", title=title)
    locale = QLocale(QLocale.English if language() == "en" else QLocale.Spanish)
    day = locale.toString(due, "d MMMM")
    if due < today:
        return tr("{title}: fuera de plazo desde el {day}, aún puedes entregar", title=title, day=day)
    return tr("{title}: se entrega el {day}", title=title, day=day)


def lessons_url(cfg, rows: list[dict]) -> str:
    server = (cfg.cloud.url or "").strip().rstrip("/")
    one = f"?leccion={rows[0]['id']}" if len(rows) == 1 else ""
    return server + ("/en/academy" if language() == "en" else "/academia") + one


def show(win) -> None:
    rows = pending(win.account_state)
    if not rows:
        return
    box = QMessageBox(win)
    box.setWindowTitle(APP_NAME)
    box.setText(tr("Tienes 1 entrega pendiente en tu academia") if len(rows) == 1
                else tr("Tienes {n} entregas pendientes en tu academia", n=len(rows)))
    shown = [_line(r) for r in rows[:5]] + (["…"] if len(rows) > 5 else [])
    box.setInformativeText("\n".join(shown) + "\n\n" + tr("Graba tu mezcla, súbela y entrégala en la web."))
    go = box.addButton(tr("Abrir en la web"), QMessageBox.AcceptRole)
    box.addButton(tr("Ahora no"), QMessageBox.RejectRole)
    box.exec()
    if box.clickedButton() is go:
        webbrowser.open(lessons_url(win.cfg, rows))
