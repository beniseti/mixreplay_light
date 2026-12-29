"""Informe de una sesión dentro de la app (pedido del usuario, 29 diciembre 2026: «más bonito y legible»).
Texto enriquecido de Qt (solo tablas y estilos sencillos); el resumen en texto plano de la línea de órdenes sigue
en ``history.recorder.summarize``."""

from __future__ import annotations

from datetime import datetime
from html import escape

from . import theme
from .i18n import tr

SHOWN = 40          # filas de detalle como mucho por apartado


def _e(value) -> str:
    return escape(str(value))


def _clock(seconds: float) -> str:
    h, rest = divmod(int(max(0, seconds)), 3600)
    m, s = divmod(rest, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def _deck(n) -> str:
    colors = (theme.CYAN, theme.PINK, theme.VIOLET, theme.WARN)
    color = colors[int(n) - 1] if str(n) in "1234" and str(n) else theme.TEXT_DIM
    return f'<span style="color:{color}"><b>Deck {_e(n)}</b></span>'


def _dim(text: str) -> str:
    return f'<span style="color:{theme.TEXT_DIM}">{text}</span>'


def _color(text: str, color: str) -> str:
    return f'<span style="color:{color}">{text}</span>'


def _title(info: dict) -> str:
    name = info.get("title") or info.get("id") or "?"
    return f"<b>{_e(name)}</b>" + (f" {_dim(_e(info['artist']))}" if info.get("artist") else "")


def _key(info: dict) -> str:
    key = info.get("camelot_live") or info.get("camelot")
    if not key:
        return ""
    color = theme.camelot_color(key)
    return _color(f"<b>{_e(key)}</b>", color) if color else f"<b>{_e(key)}</b>"


def _meta(info: dict) -> str:
    bpm = info.get("bpm_live") or info.get("bpm")
    return "&nbsp;&nbsp;".join(x for x in (f"{bpm:.0f}&nbsp;BPM" if bpm else "", _key(info)) if x)


def _table(rows: list[str]) -> str:
    return (f'<table width="100%" cellspacing="0" cellpadding="9" bgcolor="{theme.PANEL}">'
            + "".join(rows) + "</table>")


def _section(title: str, rows: list[str], empty: str = "") -> str:
    head = f'<p style="margin-top:22px; margin-bottom:8px; font-size:12pt"><b>{_e(title)}</b></p>'
    if not rows:
        return head + f"<p>{_dim(_e(empty))}</p>" if empty else ""
    more = len(rows) - SHOWN
    tail = f"<p>{_dim(_e(tr('y {n} más: están en la página de escuchar', n=more)))}</p>" if more > 0 else ""
    return head + _table(rows[:SHOWN]) + tail


def _row(*cells: tuple[str, str]) -> str:
    """Cada celda: (contenido, atributos)."""
    return "<tr>" + "".join(f"<td {attrs}>{html}</td>" for html, attrs in cells) + "</tr>"


def _stats(items: list[tuple[str, str]]) -> str:
    cells = "".join(f'<td align="center" bgcolor="{theme.PANEL}" width="{100 // len(items)}%">'
                    f'<span style="font-size:18pt"><b>{value}</b></span><br>{_dim(_e(label))}</td>'
                    for value, label in items)
    return f'<table width="100%" cellspacing="6" cellpadding="10"><tr>{cells}</tr></table>'


def report_html(data: dict) -> str:
    audio = data.get("audio") or {}
    origin = str((audio.get("file") and audio.get("started_at")) or data.get("started_at") or "")

    def at(value) -> str:
        try:
            return _clock((datetime.fromisoformat(value) - datetime.fromisoformat(origin)).total_seconds())
        except (TypeError, ValueError):
            return "?"

    when = str(data.get("started_at") or "")[:16].replace("T", " ")
    length = _clock(audio["duration_s"]) if audio.get("file") and audio.get("duration_s") else ""
    out = [f'<p style="font-size:17pt; margin-bottom:2px"><b>{_e(data.get("name") or data.get("source") or tr("Sesión sin nombre"))}</b></p>',
           "<p>" + _dim(" &nbsp;·&nbsp; ".join(_e(x) for x in (when, length, data.get("source")) if x)) + "</p>"]
    if not audio.get("file") and audio:
        out.append("<p>" + _color(_e(tr("Audio: no se grabó ({error})", error=audio.get("error") or tr("sin datos"))),
                                  theme.WARN) + "</p>")
    elif audio.get("error"):
        out.append("<p>" + _color(_e(tr("aviso: {error}", error=audio["error"])), theme.WARN) + "</p>")

    trs = data.get("transitions") or []
    verdicts = [((x.get("compatibility") or {}).get("live") or x.get("compatibility") or {}).get("compatible") for x in trs]
    cuts, swaps = data.get("fader_cuts") or [], data.get("bass_swaps") or []
    rated = [c["on_beat"] for b in cuts for c in b.get("cuts", []) if c.get("on_beat") is not None]
    known = [v for v in verdicts if v is not None]
    out.append(_stats([
        (str(len(trs)), tr("transiciones")),
        (f"{sum(known)}/{len(known)}" if known else "—", tr("compatibles")),
        (f"{sum(rated)}/{len(rated)}" if rated else "—", tr("cortes a tiempo")),
        (f"{sum(bool(s.get('on_bar')) for s in swaps)}/{len(swaps)}" if swaps else "—", tr("bass swaps en compás")),
    ]))

    rows = []
    for x, ok in zip(trs, verdicts):
        verdict = {True: _color(tr("compatible"), theme.OK), False: _color(tr("NO compatible"), theme.BAD), None: ""}[ok]
        notes = [verdict, _dim(f"{x.get('duration_s', 0):.0f} s")]
        if x.get("sync"):
            notes.append(_color(tr("con SYNC"), theme.WARN))
        if x.get("phones_s") == 0:
            notes.append(_color(tr("sin preescucha"), theme.WARN))
        pair = "".join(f'<p style="margin:0">{_deck(x[s].get("deck"))} &nbsp;{_title(x[s])}&nbsp;&nbsp;{_dim(_meta(x[s]))}</p>'
                       for s in ("out", "in"))
        rows.append(_row((f"<b>{at(x.get('start'))}</b>", 'width="56"'), (pair, ""),
                         ("<br>".join(n for n in notes if n), 'width="130" align="right"')))
    out.append(_section(tr("Transiciones"), rows, tr("No hubo ninguna transición.")))

    tracklist = [_row((_dim(_e(t.get("time", ""))), 'width="56"'), (_e(t.get("name", "")), ""))
                 for t in data.get("tracklist") or []]
    out.append(_section("Tracklist", tracklist))

    rows = []
    for b in cuts:
        marks = " ".join({True: _color("✓", theme.OK), False: _color("✗", theme.BAD), None: "·"}[c.get("on_beat")]
                         for c in b.get("cuts", []))
        offs = [abs(c["beat_offset_ms"]) for c in b.get("cuts", []) if c.get("beat_offset_ms") is not None]
        rows.append(_row((at(b.get("at")), 'width="56"'), (_deck(b.get("deck")), 'width="70"'),
                         (_e(tr("cortes: {n}", n=b.get("count"))) + " &nbsp;" + marks, ""),
                         (_dim(_e(tr("desfase medio {ms:.0f} ms", ms=sum(offs) / len(offs)))) if offs else "",
                          'align="right"')))
    out.append(_section("Fader cuts", rows))

    place = lambda s: tr("en inicio de frase") if s.get("on_phrase") else (  # noqa: E731
        tr("en inicio de compás") if s.get("on_bar") else tr("fuera de compás"))
    rows = [_row((at(s.get("at")), 'width="56"'), (f"{_deck(s.get('from_deck'))} → {_deck(s.get('to_deck'))}", 'width="150"'),
                 (_color(place(s), theme.OK if s.get("on_bar") or s.get("on_phrase") else theme.WARN), ""))
            for s in swaps]
    out.append(_section("Bass swaps", rows))

    effects = []
    for key, label in (("beat_fx", "Beat FX"), ("color_fx", "Color FX"), ("pad_fx", "Pad FX"), ("loops", "Loop")):
        for x in data.get(key) or []:
            what = x.get("fx") or (f"pad {x['pad']}" if "pad" in x else "")
            if key == "loops":
                what = f"{x.get('beats') or '?'} beats"
            effects.append((x.get("start") or "", _row(
                (at(x.get("start")), 'width="56"'), (_deck(x.get("deck") or "?"), 'width="70"'),
                (f"{label} &nbsp;<b>{_e(what)}</b>", ""), (_dim(f"{x.get('duration_s', 0):.1f} s"), 'align="right"'))))
    out.append(_section(tr("Efectos y loops"), [r for _, r in sorted(effects, key=lambda x: x[0])]))

    extra = [tr(name, n=len(data[key])) for key, name in (("jumps", "Saltos: {n}"), ("buttons", "Botones: {n}"))
             if data.get(key)]
    if extra:
        out.append("<p>" + _dim(" &nbsp;·&nbsp; ".join(_e(x) for x in extra)) + "</p>")
    return "".join(out)
