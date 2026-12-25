"""Genera `rkbx_cloud/web/mixlight_diy.json`: los planos DIY de Mixlight (`docs/luces/placa_luces.md`,
`docs/luces/pcb_luces.md` y sus versiones `.en.md`) convertidos a HTML, y la lista de archivos que
enlazan (imágenes y el zip de Gerbers), que son los únicos que sirve el servidor en
`/mixlight/diy/files/…`. Un test comprueba que el JSON coincide con los Markdown.

Conversor de Markdown mínimo y propio (sin dependencias): títulos, párrafos, citas, listas
(también anidadas), tablas, bloques de código, negrita, código, enlaces e imágenes; lo que usan
esos documentos.

    python cloud/tools/make_mixlight_diy.py      (desde la raíz del repositorio)
"""

from __future__ import annotations

import html
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DOCS = ROOT / "docs" / "luces"
OUT = ROOT / "cloud" / "rkbx_cloud" / "web" / "mixlight_diy.json"

# id → archivo Markdown (en español; el inglés es <nombre>.en.md)
SOURCES = {"placa": "placa_luces.md", "pcb": "pcb_luces.md"}
FILE_EXT = (".png", ".svg", ".zip", ".jpg", ".jpeg", ".webp")


def _slug(text: str) -> str:
    t = re.sub(r"<[^>]+>", "", text).lower()
    t = re.sub(r"[^\w]+", "-", t, flags=re.UNICODE).strip("-")
    return t[:60] or "s"


class _Doc:
    def __init__(self, doc_id: str):
        self.doc_id = doc_id
        self.files: list[str] = []

    def href(self, target: str) -> str:
        target = target.strip()
        if re.match(r"^(https?:|mailto:|#)", target):
            return target
        base = target.split("#")[0]
        for did, name in SOURCES.items():
            if base == name:
                return f"#{did}"
        if base.lower().endswith(FILE_EXT) and ".." not in base and not base.startswith("/"):
            if base not in self.files:
                self.files.append(base)
            return "files/" + base
        return target

    def inline(self, text: str) -> str:
        codes: list[str] = []

        def keep_code(m):
            codes.append(f"<code>{html.escape(m.group(1), quote=False)}</code>")
            return f"\x00{len(codes) - 1}\x00"
        t = re.sub(r"`([^`]+)`", keep_code, text)
        t = html.escape(t, quote=False)

        def img(m):
            alt, src = m.group(1), self.href(m.group(2))
            return (f'<figure><a href="{html.escape(src)}"><img src="{html.escape(src)}" alt="{html.escape(alt)}" '
                    f'loading="lazy"></a><figcaption>{alt}</figcaption></figure>')
        t = re.sub(r"!\[([^\]]*)\]\(([^)\s]+)\)", img, t)

        def link(m):
            href = self.href(m.group(2))
            dl = ' download' if href.endswith(".zip") else ""
            return f'<a href="{html.escape(href)}"{dl}>{m.group(1)}</a>'
        t = re.sub(r"\[([^\]]+)\]\(([^)\s]+)\)", link, t)
        t = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", t)
        return re.sub(r"\x00(\d+)\x00", lambda m: codes[int(m.group(1))], t)


def _indent(line: str) -> int:
    return len(line) - len(line.lstrip(" "))


LIST_RE = re.compile(r"^( *)([-*]|\d+\.) +(.*)$")


def convert(md: str, doc_id: str) -> tuple[str, str, list[str]]:
    """(título, HTML del cuerpo, archivos enlazados)."""
    doc = _Doc(doc_id)
    lines = md.replace("\r\n", "\n").split("\n")
    out: list[str] = []
    title = ""
    i = 0
    used_ids: set[str] = set()

    def heading(level: int, text: str) -> str:
        hid = f"{doc_id}-{_slug(text)}"
        while hid in used_ids:
            hid += "-x"
        used_ids.add(hid)
        return f'<h{level} id="{hid}">{doc.inline(text)}</h{level}>'

    def parse_list(start: int) -> int:
        """Lista (con sublistas por sangría) desde la línea `start`; devuelve la siguiente línea."""
        base = _indent(lines[start])
        ordered = LIST_RE.match(lines[start]).group(2)[0].isdigit()
        out.append("<ol>" if ordered else "<ul>")
        j = start
        while j < len(lines):
            m = LIST_RE.match(lines[j])
            if not m or len(m.group(1)) != base:
                break
            item = [m.group(3)]
            j += 1
            children_at = None
            while j < len(lines) and lines[j].strip():
                sub = LIST_RE.match(lines[j])
                if sub and len(sub.group(1)) > base:
                    children_at = j
                    break
                if sub or _indent(lines[j]) <= base:
                    break
                item.append(lines[j].strip())
                j += 1
            out.append("<li>" + doc.inline(" ".join(item)))
            if children_at is not None:
                j = parse_list(children_at)
            out.append("</li>")
        out.append("</ol>" if ordered else "</ul>")
        return j

    while i < len(lines):
        line = lines[i]
        if not line.strip():
            i += 1
            continue
        if line.startswith("```"):
            j = i + 1
            while j < len(lines) and not lines[j].startswith("```"):
                j += 1
            out.append("<pre><code>" + html.escape("\n".join(lines[i + 1:j]), quote=False) + "</code></pre>")
            i = j + 1
            continue
        m = re.match(r"^(#{1,4}) +(.*)$", line)
        if m:
            level = len(m.group(1))
            if level == 1 and not title:
                title = m.group(2).strip()
            else:
                out.append(heading(min(level + 1, 4), m.group(2).strip()))
            i += 1
            continue
        if line.startswith(">"):
            block = []
            while i < len(lines) and lines[i].startswith(">"):
                block.append(lines[i][1:].strip())
                i += 1
            out.append("<blockquote><p>" + doc.inline(" ".join(block)) + "</p></blockquote>")
            continue
        if line.lstrip().startswith("|"):
            rows = []
            while i < len(lines) and lines[i].lstrip().startswith("|"):
                rows.append([c.strip() for c in lines[i].strip().strip("|").split("|")])
                i += 1
            head, body = rows[0], [r for r in rows[1:] if not all(re.fullmatch(r":?-{3,}:?", c) for c in r)]
            t = ['<div class="table"><table><thead><tr>']
            t += [f"<th>{doc.inline(c)}</th>" for c in head]
            t.append("</tr></thead><tbody>")
            for r in body:
                t.append("<tr>" + "".join(f"<td>{doc.inline(c)}</td>" for c in r) + "</tr>")
            t.append("</tbody></table></div>")
            out.append("".join(t))
            continue
        if LIST_RE.match(line):
            i = parse_list(i)
            continue
        para = []
        while i < len(lines) and lines[i].strip() and not LIST_RE.match(lines[i]) \
                and not lines[i].startswith(("#", ">", "```", "|")):
            para.append(lines[i].strip())
            i += 1
        body = doc.inline(" ".join(para))
        out.append(body if body.startswith("<figure>") and body.endswith("</figure>") else f"<p>{body}</p>")
    return title, "\n".join(out), doc.files


def build() -> dict:
    docs: dict = {}
    files: list[str] = []
    for doc_id, name in SOURCES.items():
        docs[doc_id] = {}
        for lang, path in (("es", DOCS / name), ("en", DOCS / name.replace(".md", ".en.md"))):
            title, body, used = convert(path.read_text(encoding="utf-8"), doc_id)
            docs[doc_id][lang] = {"title": title, "html": body}
            files += [f for f in used if f not in files]
    return {"files": sorted(files), "docs": docs}


def render() -> str:
    return json.dumps(build(), ensure_ascii=False, indent=1) + "\n"


def main() -> None:
    OUT.write_text(render(), encoding="utf-8")
    print(f"Escrito {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
