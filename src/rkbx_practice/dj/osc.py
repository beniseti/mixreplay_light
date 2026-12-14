"""OSC mínimo (solo biblioteca estándar): codificar y decodificar mensajes UDP.

Tipos: i (int32), f (float32), d (float64), h (int64), s (texto), T/F (verdadero/falso), N.
Sin «bundles» (si llega uno, se abren los mensajes de dentro).
"""

from __future__ import annotations

import struct


def _pad(b: bytes) -> bytes:
    return b + b"\x00" * (4 - len(b) % 4)


def _str(buf: bytes, i: int) -> tuple[str, int]:
    end = buf.index(b"\x00", i)
    s = buf[i:end].decode("utf-8", "replace")
    return s, (end // 4 + 1) * 4


def encode(address: str, *args) -> bytes:
    tags, data = ",", b""
    for a in args:
        if isinstance(a, bool):
            tags += "T" if a else "F"
        elif isinstance(a, int):
            tags += "i"
            data += struct.pack(">i", a)
        elif isinstance(a, float):
            tags += "f"
            data += struct.pack(">f", a)
        else:
            tags += "s"
            data += _pad(str(a).encode("utf-8"))
    return _pad(address.encode("utf-8")) + _pad(tags.encode("ascii")) + data


def decode(buf: bytes) -> list[tuple[str, list]]:
    """Lista de (dirección, argumentos)."""
    if buf.startswith(b"#bundle\x00"):
        out, i = [], 16
        while i + 4 <= len(buf):
            (n,) = struct.unpack_from(">i", buf, i)
            out += decode(buf[i + 4:i + 4 + n])
            i += 4 + n
        return out
    addr, i = _str(buf, 0)
    if i >= len(buf):
        return [(addr, [])]
    tags, i = _str(buf, i)
    args: list = []
    for t in tags[1:]:
        if t == "i":
            args.append(struct.unpack_from(">i", buf, i)[0])
            i += 4
        elif t == "f":
            args.append(struct.unpack_from(">f", buf, i)[0])
            i += 4
        elif t == "d":
            args.append(struct.unpack_from(">d", buf, i)[0])
            i += 8
        elif t == "h":
            args.append(struct.unpack_from(">q", buf, i)[0])
            i += 8
        elif t == "s":
            s, i = _str(buf, i)
            args.append(s)
        elif t == "T":
            args.append(True)
        elif t == "F":
            args.append(False)
        elif t == "N":
            args.append(None)
        else:
            break
    return [(addr, args)]
