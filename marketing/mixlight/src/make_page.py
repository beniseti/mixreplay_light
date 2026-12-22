r"""Página para revisar la campaña: ../index.html (se abre con doble clic).

    python marketing\mixlight\src\make_page.py

Sale de calendario.md y guiones_moviles.md: si cambias un pie allí, vuelve a ejecutarlo.
"""
import html
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
cal = (ROOT / "calendario.md").read_text(encoding="utf-8")
mob = (ROOT / "guiones_moviles.md").read_text(encoding="utf-8")


def captions(text):
    out = {}
    for part in re.split(r"^## ", text, flags=re.M)[1:]:
        m = re.search(r"```\n(.*?)\n```", part, re.S)
        if m:
            out[part.split("·")[0].strip()] = m.group(1)
    return out


caps = {**captions(cal), **captions(mob)}
cards = []
for row in re.findall(r"^\| ((?:Lun|Mié|Vie)[^|]*)\|([^|]*)\|([^|]*)\|$", cal, re.M):
    date, name, files = (c.strip() for c in row)
    name = name.replace("**", "")
    code = re.split(r" ·|,", name)[0].strip()
    text = caps[code]                                       # falta un pie = error a la vista
    if code.startswith("Reel"):
        f = re.search(r"`(.+?)`", files).group(1)
        assert (ROOT / f"{f}.mp4").exists() and (ROOT / f"{f}_portada.jpg").exists(), f
        media = f'<video src="{f}.mp4" poster="{f}_portada.jpg" controls preload="none" playsinline></video>'
    elif code.startswith("Móvil"):
        media = '<div class="todo">Por grabar con el móvil. El guion está en guiones_moviles.md</div>'
    else:
        base = re.search(r"`(.+?)`", files).group(1)
        stem = base[:-2] if base.endswith("_1") else base
        imgs = sorted(ROOT.glob(f"{stem}_[0-9].png")) or [ROOT / f"{base}.png"]
        assert all(i.exists() for i in imgs), base
        media = '<div class="strip">' + "".join(f'<img src="{i.relative_to(ROOT).as_posix()}" alt="" loading="lazy">' for i in imgs) + "</div>"
    cards.append(f'<article data-n="{html.escape(code)}"><div class="m">{media}</div><div><h2>{html.escape(name)}</h2><p class="d">{date}</p>'
                 f'<pre>{html.escape(text)}</pre><button data-copy>Copiar pie</button><label>Qué cambiar<textarea rows="2"></textarea></label></div></article>')

extra = "".join(f'<a href="{p.relative_to(ROOT).as_posix()}"><img src="{p.relative_to(ROOT).as_posix()}" alt="{p.stem}" loading="lazy"></a>'
                for p in [*sorted((ROOT / "historias").glob("*.png")), *sorted((ROOT / "perfil").glob("*.png"))])
pdf = " · ".join(f'<a href="salas/{p.name}">{p.name}</a>' for p in sorted((ROOT / "salas").glob("*.pdf")))
page = f"""<!doctype html><html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Campaña de Mixlight</title><style>
@font-face{{font-family:Geist;src:url(../../src/rkbx_lights/web/fonts/Geist-Regular.ttf);font-weight:400}}@font-face{{font-family:Geist;src:url(../../src/rkbx_lights/web/fonts/Geist-SemiBold.ttf);font-weight:500 600}}
*{{box-sizing:border-box;margin:0}}body{{background:#0D0D0F;color:#B4B4BC;font:16px/1.5 Geist,"Segoe UI",sans-serif;padding:40px 24px;max-width:1080px;margin:auto}}
h1,h2,h3{{color:#F5F5F2;font-weight:600;letter-spacing:-.02em}}h1{{font-size:34px}}h2{{font-size:21px}}h3{{font-size:21px;margin:44px 0 14px}}
article{{display:grid;grid-template-columns:320px minmax(0,1fr);gap:28px;border-top:1px solid #26262B;padding:28px 0;margin-top:8px}}
video{{width:240px;aspect-ratio:9/16;background:#000;border-radius:8px;display:block}}.strip{{display:flex;gap:8px;overflow-x:auto}}.strip img{{height:300px;border-radius:8px;border:1px solid #26262B}}
.todo{{border:1px dashed #3A3A41;border-radius:8px;padding:24px;color:#8A8A93}}.d{{color:#8A8A93;font-size:14px;margin-bottom:12px}}
pre{{white-space:pre-wrap;font:inherit;background:#141417;border:1px solid #26262B;border-radius:8px;padding:14px 16px;color:#EDEDEF}}
button{{font:500 15px Geist,"Segoe UI",sans-serif;background:#F5F5F2;color:#0D0D0F;border:0;border-radius:8px;padding:9px 16px;margin:12px 0;cursor:pointer}}
label{{display:block;font-size:14px}}textarea{{width:100%;background:#141417;border:1px solid #26262B;border-radius:8px;color:#EDEDEF;font:inherit;padding:9px 12px;margin-top:4px}}
:focus-visible{{outline:2px solid #F0632F;outline-offset:2px}}a{{color:#F0632F}}.ex{{display:flex;flex-wrap:wrap;gap:10px}}.ex img{{height:240px;border-radius:8px;border:1px solid #26262B}}
@media(max-width:760px){{article{{grid-template-columns:minmax(0,1fr)}}}}</style></head><body>
<h1>Campaña de Mixlight</h1><p>Anota debajo de cada pieza lo que quieras cambiar. Las notas se guardan en este navegador.</p><button id="all">Copiar todas las notas</button>
{"".join(cards)}<h3>Historias, perfil y destacadas</h3><div class="ex">{extra}</div><h3>Hoja para salas (PDF)</h3><p>{pdf}</p>
<script>
const copy = async (b, t) => {{
  try {{ await navigator.clipboard.writeText(t); }} catch {{ const a = document.createElement("textarea"); a.value = t; document.body.append(a); a.select(); document.execCommand("copy"); a.remove(); }}
  const o = b.textContent; b.textContent = "Copiado"; setTimeout(() => b.textContent = o, 1200);
}};
document.querySelectorAll("article").forEach((a) => {{
  const t = a.querySelector("textarea"), k = "mixlight-nota-" + a.dataset.n;
  t.value = localStorage.getItem(k) || ""; t.oninput = () => localStorage.setItem(k, t.value);
  const b = a.querySelector("[data-copy]"); b.onclick = () => copy(b, a.querySelector("pre").textContent);
}});
document.getElementById("all").onclick = (e) => copy(e.target, [...document.querySelectorAll("article")].filter((a) => a.querySelector("textarea").value.trim()).map((a) => a.dataset.n + ": " + a.querySelector("textarea").value.trim()).join("\\n") || "Sin notas");
</script></body></html>"""
(ROOT / "index.html").write_text(page, encoding="utf-8")
print(len(cards), "publicaciones")
