"""Mensajes SysEx que envía el mapeo de MixReplay para Mixxx (dj/mixxx_mapping/MixReplay.js).

Todo va en bytes de 7 bits (MIDI). Formato (debe coincidir con el .js):

    F0 7D 4D 58 01 deck flags pos_ms[4] bpm100[3] vol[2] eq_low[2] eq_mid[2] eq_high[2]
       gain[2] filter[2] xfader[2] dur_ms[4] file_bpm100[3] key loop_start_ms[4] loop_end_ms[4] F7
    F0 7D 4D 58 02 deck kind texto_utf8_en_nibbles F7      (kind 1 título, 2 artista, 3 ruta)

- ``flags``: bit0 play, bit1 tema cargado, bit2 loop activo.
- Los controles (vol, EQ, gain, filtro, crossfader) son la posición del mando 0..1 en 14 bits
  (``engine.getParameter``: 0,5 = centro en EQ, TRIM y filtro).
- Números de varios bytes: grandes primero, 7 bits por byte.
- 0x7D = fabricante «no comercial / uso interno» de la norma MIDI.
"""

from __future__ import annotations

from dataclasses import dataclass

HEADER = [0xF0, 0x7D, 0x4D, 0x58]
MSG_DECK = 0x01
MSG_TEXT = 0x02
TEXT_KINDS = {1: "title", 2: "artist", 3: "location"}


@dataclass
class MixxxDeckData:
    deck: int
    playing: bool = False
    loaded: bool = False
    loop_enabled: bool = False
    position_s: float = 0.0
    bpm: float = 0.0
    volume: float = 0.0
    eq_low: float = 0.5
    eq_mid: float = 0.5
    eq_high: float = 0.5
    gain: float = 0.5
    filter: float = 0.5
    crossfader: float = 0.5
    duration_s: float = 0.0
    file_bpm: float = 0.0
    key_id: int = 0
    loop_start_s: float | None = None
    loop_end_s: float | None = None


def _int(data: list[int], i: int, n: int) -> tuple[int, int]:
    v = 0
    for k in range(n):
        v = (v << 7) | (data[i + k] & 0x7F)
    return v, i + n


def encode_int(v: int, n: int) -> list[int]:
    v = max(0, min(int(v), (1 << (7 * n)) - 1))
    return [(v >> (7 * (n - 1 - k))) & 0x7F for k in range(n)]


def encode_unit(x: float) -> list[int]:
    return encode_int(round(max(0.0, min(1.0, x)) * 16383), 2)


def parse(data: list[int]) -> tuple[str, object] | None:
    """('deck', MixxxDeckData) | ('text', (deck, kind, texto)) | None si no es nuestro."""
    if len(data) < 7 or data[:4] != HEADER or data[-1] != 0xF7:
        return None
    body = data[4:-1]
    kind = body[0]
    if kind == MSG_DECK and len(body) >= 40:
        deck, flags = body[1], body[2]
        i = 3
        pos, i = _int(body, i, 4)
        bpm, i = _int(body, i, 3)
        units = []
        for _ in range(7):
            u, i = _int(body, i, 2)
            units.append(u / 16383.0)
        dur, i = _int(body, i, 4)
        fbpm, i = _int(body, i, 3)
        key = body[i]
        i += 1
        ls, i = _int(body, i, 4)
        le, i = _int(body, i, 4)
        loop = bool(flags & 4)
        return "deck", MixxxDeckData(
            deck=deck, playing=bool(flags & 1), loaded=bool(flags & 2), loop_enabled=loop,
            position_s=pos / 1000.0, bpm=bpm / 100.0, volume=units[0], eq_low=units[1],
            eq_mid=units[2], eq_high=units[3], gain=units[4], filter=units[5], crossfader=units[6],
            duration_s=dur / 1000.0, file_bpm=fbpm / 100.0, key_id=key,
            loop_start_s=ls / 1000.0 if loop else None, loop_end_s=le / 1000.0 if loop else None)
    if kind == MSG_TEXT and len(body) >= 3:
        deck, tkind = body[1], body[2]
        nib = body[3:]
        raw = bytes(((nib[k] & 0x0F) << 4) | (nib[k + 1] & 0x0F) for k in range(0, len(nib) - 1, 2))
        return "text", (deck, TEXT_KINDS.get(tkind, str(tkind)), raw.decode("utf-8", "replace"))
    return None


def encode_deck(d: MixxxDeckData) -> list[int]:
    """Lo mismo que hace el .js (para pruebas y para la demo)."""
    flags = (1 if d.playing else 0) | (2 if d.loaded else 0) | (4 if d.loop_enabled else 0)
    out = HEADER + [MSG_DECK, d.deck & 0x7F, flags]
    out += encode_int(round(d.position_s * 1000), 4) + encode_int(round(d.bpm * 100), 3)
    for u in (d.volume, d.eq_low, d.eq_mid, d.eq_high, d.gain, d.filter, d.crossfader):
        out += encode_unit(u)
    out += encode_int(round(d.duration_s * 1000), 4) + encode_int(round(d.file_bpm * 100), 3)
    out += [d.key_id & 0x7F]
    out += encode_int(round((d.loop_start_s or 0) * 1000), 4)
    out += encode_int(round((d.loop_end_s or 0) * 1000), 4)
    return out + [0xF7]


def encode_text(deck: int, kind: int, text: str) -> list[int]:
    nib: list[int] = []
    for b in text.encode("utf-8"):
        nib += [b >> 4, b & 0x0F]
    return HEADER + [MSG_TEXT, deck & 0x7F, kind & 0x7F] + nib + [0xF7]
