"""Dossier de prensa de MixReplay, en castellano y en inglés (A4 apaisado).

Uso (desde la raíz del proyecto): python marketing/dossier/src/make_pdf.py
Necesita playwright (con Chromium) y OpenCV para el código QR. Las capturas las hace shots.py; las de la app y el panel
del profesor son las del dossier para academias. Los precios salen de cloud/rkbx_cloud/settings.py.
"""
import html
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[3]
HERE = ROOT / "marketing/dossier"
sys.path.insert(0, str(ROOT / "cloud"))
from rkbx_cloud.settings import Settings  # noqa: E402

S = {k: f.default for k, f in Settings.__dataclass_fields__.items()}
TIERS = list(S["price_academy_eur"])

T = {
 "es": dict(
  file="MixReplay_Dossier_ES", title="MixReplay: dossier de prensa", tag="Dossier de prensa",
  url="mixreplay.com", qr="https://mixreplay.com/?utm_source=dossier&utm_campaign=prensa", demo="https://mixreplay.com/demo/",
  cover_h="Sube tu sesión y mira cada mezcla mientras suena",
  cover_p="MixReplay guarda tus sesiones de DJ con su análisis. Le das al play y ves moverse los faders y el ecualizador, con cada transición, corte y bass swap marcado en su segundo.",
  h2="Una grabación de audio no dice qué hiciste",
  p2=("Si algo suena raro, en el audio lo oyes, pero no sabes qué tocaste. MixReplay guarda el sonido junto con todo lo que pasó en la mesa.",),
  steps=(("Graba con la app", "Se abre junto a tu programa de DJ. Guarda el sonido sin pérdida, qué tema cargas en cada deck y cómo mueves los controles."),
         ("Súbela", "Al parar, la app pregunta si la subes. El análisis ya va dentro."),
         ("Escúchala y compártela", "En cualquier navegador, también en el móvil. El enlace lo abre cualquiera, sin cuenta.")),
  h3="El análisis suena con la sesión",
  call=(("La onda de cada canción", "Una fila por deck: más alta cuanto más se oye, y cada banda según su ecualizador."),
        ("Cada mezcla, medida", "Cuánto duró la transición, si las claves encajaban y si chocaron los graves."),
        ("Cortes y bass swaps", "Si el corte cayó a tiempo y si el cambio de graves fue en compás o en frase."),
        ("El tracklist", "Con el minuto de cada tema, listo para copiar.")),
  h4="Se ve con tu equipo",
  p4="La página dibuja la controladora con la que se grabó, si está entre las doce que conoce, y mueve sus mandos como los movió el DJ. También se puede elegir otra, o una cabina con reproductores y mesa.",
  gear=("Una controladora", "Reproductores y mesa"),
  cap4="Son dibujos propios. Los nombres de los equipos son marcas de sus dueños.",
  h5="Un enlace y un vídeo para enseñarla",
  p5=(("Vídeo de 30 o 60 segundos", "Elige solo las partes más intensas de tus temas. Se puede mover, cambiar o quitar cada una."),
      ("Vertical, cuadrado u horizontal", "Con tus platos y tu mesa en marcha, para Instagram, TikTok, WhatsApp, X o Facebook."),
      ("Un enlace público", "En todos los planes. Quien lo abre ve lo mismo que tú, y dejas de compartir cuando quieras.")),
  h6="Para academias y sus alumnos",
  p6=(("El alumno se graba en casa", "Sube la sesión a su cuenta, que va incluida en la suscripción."),
      ("El profesor la escucha", "Con sus faders y sus transiciones a la vista, y deja notas en el segundo exacto."),
      ("Lecciones", "Qué practicar y con qué canciones. Las mezclas se recogen ahí."),
      ("Un precio por alumno", "Desde {low} al mes con {n} alumnos o más, IVA incluido. Hay un dossier aparte.")),
  cap6="La academia y los alumnos son de ejemplo.",
  h7="La app es gratis. Se paga por guardar más sesiones",
  p7="Grabar y revisar en el ordenador no tiene límite de sesiones en ningún plan. Precios al mes, con IVA incluido.",
  plans=("Gratis", "Normal", "Pro"), per="al mes", sess=("{n} sesión en la nube", "{n} sesiones en la nube"), hours="De hasta {h} h cada una",
  inc_h="En todos los planes", inc=("El análisis completo", "Enlace público y vídeo de resumen", "Audio sin pérdida (FLAC)", "La app en {d} ordenadores"),
  h8="Datos",
  facts=(("Programas de DJ", "Versiones concretas de Rekordbox, Serato DJ y Mixxx. La lista está en la web y va creciendo. VirtualDJ, en pruebas y con licencia Pro."),
         ("Ordenador", "Windows 10 u 11. No hay versión para Mac."),
         ("Cuenta", "Gratis, con el correo confirmado."),
         ("Tu biblioteca", "La app solo lee. Nunca escribe en tu programa de DJ ni en tu música."),
         ("Tus sesiones", "Son privadas hasta que compartes el enlace. El servidor está en la Unión Europea."),
         ("Lo que no hace", "No emite en directo y no analiza grabaciones hechas sin la app."),
         ("De la misma casa", "Mixlight: luces LED que siguen la mezcla, para DJs, fiestas y clubs. mixreplay.com/mixlight")),
  cta_h="Contacto", cta="Podemos mandar las capturas en grande y preparar una cuenta para probarlo.",
  cta_demo="Una sesión de ejemplo, sin cuenta:", foot="MixReplay",
  fine="No está afiliado a ningún fabricante de programas ni de equipos de DJ. La mezcla de las capturas es una grabación real hecha con Rekordbox.",
  money=lambda v: f"{v:.2f}".replace(".", ",").replace(",00", "") + " €"),
 "en": dict(
  file="MixReplay_Press_Kit_EN", title="MixReplay: press kit", tag="Press kit",
  url="mixreplay.com/en", qr="https://mixreplay.com/en/?utm_source=dossier&utm_campaign=prensa", demo="https://mixreplay.com/en/demo/",
  cover_h="Upload your set and watch every mix as it plays",
  cover_p="MixReplay keeps your DJ sets with their analysis. Press play and watch the faders and EQ move, with every transition, cut and bass swap marked at its second.",
  h2="An audio recording doesn’t tell you what you did",
  p2=("If something sounds off you can hear it, but not what you touched. MixReplay keeps the sound together with everything that happened on the mixer.",),
  steps=(("Record with the app", "It opens next to your DJ software. It saves the sound without loss, which track you load on each deck and how you move the controls."),
         ("Upload it", "When you stop, the app asks whether to upload it. The analysis is already inside."),
         ("Listen and share", "In any browser, on a phone too. Anyone can open the link, no account needed.")),
  h3="The analysis plays with the set",
  call=(("Every song’s waveform", "One row per deck: taller the louder you hear it, with each band following its EQ."),
        ("Every mix, measured", "How long the transition lasted, whether the keys matched and whether the bass clashed."),
        ("Cuts and bass swaps", "Whether the cut landed on the beat, and the bass swap on the bar or the phrase."),
        ("The tracklist", "With the time of each track, ready to copy.")),
  h4="It looks like your gear",
  p4="The page draws the controller you recorded with, if it is one of the twelve it knows, and moves its controls the way the DJ did. You can also pick another one, or a booth with players and a mixer.",
  gear=("A controller", "Players and mixer"),
  cap4="These are our own drawings. Equipment names are trademarks of their owners.",
  h5="A link and a video to show it",
  p5=(("30 or 60 second video", "It picks the most intense parts of your tracks. You can move, change or remove each one."),
      ("Vertical, square or horizontal", "With your decks and mixer moving, for Instagram, TikTok, WhatsApp, X or Facebook."),
      ("A public link", "On every plan. Whoever opens it sees what you see, and you can stop sharing at any time.")),
  h6="For DJ academies and their students",
  p6=(("Students record at home", "They upload the session to their own account, included in the subscription."),
      ("The teacher listens", "With their faders and transitions in view, and leaves notes at the exact second."),
      ("Lessons", "What to practise and with which songs. The mixes are collected there."),
      ("One price per student", "From {low} a month with {n} students or more, VAT included. There is a separate brochure.")),
  cap6="The academy and the students are examples.",
  h7="The app is free. You pay to keep more sessions",
  p7="Recording and reviewing on your computer has no session limit on any plan. Prices per month, VAT included.",
  plans=("Free", "Normal", "Pro"), per="per month", sess=("{n} session in the cloud", "{n} sessions in the cloud"), hours="Up to {h} h each",
  inc_h="On every plan", inc=("The full analysis", "Public link and highlights video", "Lossless audio (FLAC)", "The app on {d} computers"),
  h8="Facts",
  facts=(("DJ software", "Specific versions of Rekordbox, Serato DJ and Mixxx. The list is on the website and keeps growing. VirtualDJ is in testing and needs a Pro license."),
         ("Computer", "Windows 10 or 11. There is no Mac version."),
         ("Account", "Free, with a confirmed email address."),
         ("Your library", "The app only reads. It never writes to your DJ software or your music."),
         ("Your sessions", "Private until you share the link. The server is in the European Union."),
         ("What it doesn’t do", "It doesn’t stream live and can’t analyse recordings made without the app."),
         ("From the same makers", "Mixlight: LED lights that follow the mix, for DJs, parties and clubs. mixreplay.com/en/mixlight")),
  cta_h="Contact", cta="We can send full-size screenshots and set up an account for you to try it.",
  cta_demo="A sample session, no account needed:", foot="MixReplay",
  fine="Not affiliated with any DJ software or equipment maker. The mix in the screenshots is a real recording made with Rekordbox.",
  money=lambda v: "€" + f"{v:,.2f}".replace(".00", "")),
}

CSS = """
@font-face{font-family:Geist;src:url(FONTS/Geist-Regular.ttf)}
@font-face{font-family:Geist;font-weight:500;src:url(FONTS/Geist-Medium.ttf)}
@font-face{font-family:Geist;font-weight:600;src:url(FONTS/Geist-SemiBold.ttf)}
@page{size:297mm 210mm;margin:0}
*{box-sizing:border-box;margin:0;padding:0}
html{-webkit-print-color-adjust:exact}
body{background:#0D0D0F;color:#F2F2F4;font:15px/1.5 Geist}
section{width:297mm;height:210mm;padding:15mm 17mm 17mm;position:relative;overflow:hidden;break-after:page;background:#0D0D0F}
section:last-child{break-after:auto}
h1{font-weight:500;font-size:58px;line-height:1.04;letter-spacing:-.035em}
h2{font-weight:500;font-size:35px;line-height:1.12;letter-spacing:-.028em;text-wrap:balance}
h3{font-weight:600;font-size:15px;line-height:1.4}
p,li{color:#B4B4BC} li{list-style:none;border-top:1px solid #29292E;padding:9px 0}
a{color:#F2F2F4;text-decoration-color:#7C7C84;text-underline-offset:3px}
.brand{display:flex;align-items:center;gap:10px;font-weight:600;font-size:19px}
.logo{display:inline-flex;align-items:center;gap:3px;height:22px}.logo i{width:3.5px;border-radius:2px}
.foot{position:absolute;left:17mm;right:17mm;bottom:8mm;display:flex;justify-content:space-between;font-size:11px;color:#8C8C94}
.lead{font-size:17px;line-height:1.5;color:#C8C8CE}
.note{font-size:12px;color:#9A9AA2}
.shot{border:1px solid #2B2B30;border-radius:10px;overflow:hidden;position:relative;background:#0D0D0F}
.shot img{position:absolute;display:block}
.rows>div{padding:13px 0;border-top:1px solid #29292E}.rows>div:last-child{border-bottom:1px solid #29292E}
"""
BRAND = ('<div class="brand"><span class="logo"><i style="height:8px;background:#22E5FF"></i><i style="height:22px;background:#FF2BD6"></i>'
         '<i style="height:14px;background:#22E5FF"></i><i style="height:18px;background:#FF2BD6"></i></span>MixReplay</div>')
_sizes = {}


def crop(name, lang, x, y, w, h, width, style=""):
    """Trozo de una captura (en píxeles de la captura), dibujado a ``width`` píxeles de ancho."""
    f = HERE / f"capturas/{name}_{lang}.png"
    if name in ("app", "panel"):          # las del dossier para academias
        f = ROOT / "marketing/academias/capturas" / f"{'resumen' if name == 'panel' else name}_{lang}.png"
    if f not in _sizes:
        import cv2
        _sizes[f] = cv2.imread(str(f)).shape[1]
    k = width / w
    return (f'<div class="shot" style="width:{width}px;height:{h * k:.1f}px;{style}"><img src="{f.as_uri()}" '
            f'style="width:{_sizes[f] * k:.1f}px;left:{-x * k:.1f}px;top:{-y * k:.1f}px"></div>')


def qr(url):
    import cv2
    m = cv2.QRCodeEncoder.create().encode(url)
    n = m.shape[0]
    d = "".join(f"M{x} {y}h1v1h-1z" for y in range(n) for x in range(n) if m[y, x] == 0)
    return (f'<svg viewBox="-2 -2 {n + 4} {n + 4}" width="132" height="132" shape-rendering="crispEdges">'
            f'<rect x="-2" y="-2" width="{n + 4}" height="{n + 4}" fill="#F2F2F4"/><path d="{d}" fill="#0D0D0F"/></svg>')


def pages(lang, t):
    e = html.escape
    money = t["money"]
    low = {"low": money(TIERS[-1][1]), "n": TIERS[-1][0]}
    rows = lambda items: "".join(f"<div><h3>{e(a)}</h3><p>{e(b)}</p></div>" for a, b in items)  # noqa: E731
    yield (f'{BRAND}<h1 style="margin-top:15mm;max-width:800px">{e(t["cover_h"])}</h1>'
           f'<p class="lead" style="margin-top:7mm;max-width:640px">{e(t["cover_p"])}</p>'
           f'<p style="position:absolute;right:17mm;top:16mm;color:#F2F2F4">{e(t["tag"])}</p>'
           + crop("revision", lang, 54, 522, 1990, 925, 1090, "position:absolute;left:17mm;top:108mm;border-radius:14px"))
    yield (f'<div style="display:flex;gap:14mm;height:100%"><div style="flex:1"><h2>{e(t["h2"])}</h2>'
           f'<p class="lead" style="margin-top:6mm">{e(t["p2"][0])}</p><div class="rows" style="margin-top:8mm">'
           + "".join(f'<div style="display:grid;grid-template-columns:30px 1fr"><span style="font-size:22px;line-height:1;font-weight:500">{i}</span><div><h3>{e(a)}</h3><p>{e(b)}</p></div></div>'
                     for i, (a, b) in enumerate(t["steps"], 1))
           + f'</div></div><div style="align-self:center">{crop("app", lang, 0, 140, 1800, 1290, 540)}</div></div>')
    yield (f'<h2>{e(t["h3"])}</h2><div style="display:flex;gap:9mm;margin-top:7mm">{crop("revision", lang, 0, 0, 2880, 1800, 730)}'
           f'<div class="rows" style="flex:1;align-self:center">{rows(t["call"])}</div></div>')
    yield (f'<h2>{e(t["h4"])}</h2><p class="lead" style="margin-top:4mm;max-width:800px">{e(t["p4"])}</p>'
           '<div style="display:grid;grid-template-columns:1fr 1fr;gap:9mm;margin-top:9mm">'
           + "".join(f'<div>{crop(n, lang, *box, 480)}<h3 style="margin-top:3mm">{e(g)}</h3></div>'
                     for n, box, g in (("controladora", (320, 590, 1455, 1020), t["gear"][0]), ("cabina", (60, 590, 1975, 1020), t["gear"][1])))
           + f'</div><p class="note" style="margin-top:6mm">{e(t["cap4"])}</p>')
    yield (f'<h2>{e(t["h5"])}</h2><div style="display:flex;gap:9mm;margin-top:7mm">{crop("resumen", lang, 400, 22, 2080, 1756, 620)}'
           f'<div class="rows" style="flex:1;align-self:center">{rows(t["p5"])}</div></div>')
    yield (f'<h2>{e(t["h6"])}</h2><div style="display:flex;gap:9mm;margin-top:7mm">'
           f'<div class="rows" style="flex:1;align-self:center">{rows((a, b.format(**low)) for a, b in t["p6"])}</div>{crop("panel", lang, 60, 150, 2440, 1690, 720)}</div>'
           f'<p class="note" style="margin-top:5mm">{e(t["cap6"])}</p>')
    cols = ((S["free_sessions"], 0, S["free_max_session_s"]), (S["normal_sessions"], S["price_normal_eur"], S["max_session_s"]),
            (S["pro_sessions"], S["price_pro_eur"], S["max_session_s"]))
    yield (f'<h2>{e(t["h7"])}</h2><p class="lead" style="margin-top:4mm;max-width:760px">{e(t["p7"])}</p>'
           '<div style="display:grid;grid-template-columns:repeat(3,1fr);gap:9mm;margin-top:10mm">'
           + "".join(f'<div style="border-top:1px solid #3A3A40;padding-top:12px"><h3 style="font-size:17px">{e(name)}</h3>'
                     f'<div style="font-size:50px;line-height:1.2;font-weight:500;letter-spacing:-.035em">{e(money(eur))}</div><p>{e(t["per"])}</p>'
                     f'<ul style="margin-top:6mm"><li>{e(t["sess"][n > 1].format(n=n))}</li><li>{e(t["hours"].format(h=sec // 3600))}</li></ul></div>'
                     for name, (n, eur, sec) in zip(t["plans"], cols))
           + f'</div><h3 style="font-size:17px;margin-top:14mm">{e(t["inc_h"])}</h3><ul style="margin-top:3mm;display:grid;grid-template-columns:repeat(4,1fr);gap:0 9mm">'
           + "".join(f'<li>{e(x.format(d=S["max_app_devices"]))}</li>' for x in t["inc"]) + "</ul>")
    yield (f'<div style="display:grid;grid-template-columns:1fr 350px;gap:16mm;height:100%"><div><h2>{e(t["h8"])}</h2><div class="rows" style="margin-top:7mm">'
           + "".join(f'<div style="display:grid;grid-template-columns:150px 1fr;gap:20px"><h3>{e(a)}</h3><p>{e(b)}</p></div>' for a, b in t["facts"])
           + f'</div><p class="note" style="margin-top:6mm">{e(t["fine"])}</p></div>'
           '<div style="align-self:center;background:#141417;border:1px solid #2B2B30;border-radius:16px;padding:30px">'
           f'{BRAND}<h2 style="font-size:29px;margin-top:9mm">{e(t["cta_h"])}</h2><p style="margin-top:3mm;font-size:16px">{e(t["cta"])}</p>'
           '<p style="margin-top:6mm;font-size:18px"><a href="mailto:soporte@mixreplay.com">soporte@mixreplay.com</a></p>'
           f'<p style="margin-top:6px;font-size:18px"><a href="{e(t["qr"])}">{t["url"]}</a></p>'
           f'<div style="margin-top:7mm;line-height:0"><a href="{e(t["qr"])}">{qr(t["qr"])}</a></div>'
           f'<p style="margin-top:6mm;font-size:13px">{e(t["cta_demo"])} <a href="{t["demo"]}">{t["demo"][8:].rstrip("/")}</a></p></div></div>')


def main() -> None:
    fonts = (ROOT / "src/rkbx_practice/ui/fonts").as_uri()
    with sync_playwright() as p:
        b = p.chromium.launch()
        for lang, t in T.items():
            body = "".join(f'<section>{x}' + (f'<div class="foot"><span>{html.escape(t["foot"])}</span><span>{i}</span></div>' if i > 1 else "") + "</section>"
                           for i, x in enumerate(pages(lang, t), 1))
            f = HERE / f"_{lang}.html"
            f.write_text(f'<!doctype html><html lang="{lang}"><meta charset="utf-8"><title>{t["title"]}</title>'
                         f'<style>{CSS.replace("FONTS", fonts)}</style>{body}</html>', encoding="utf-8")
            try:
                page = b.new_page(viewport={"width": 1123, "height": 794})
                page.goto(f.as_uri())
                page.evaluate("document.fonts.ready")
                over = page.evaluate("""[...document.querySelectorAll('section')].flatMap((s, i) => { const r = s.getBoundingClientRect();
                    const low = Math.max(...[...s.querySelectorAll('h1,h2,h3,p,li,.shot')].map(x => x.getBoundingClientRect().bottom - r.top));
                    return i && low > r.height - 44 ? [`${i + 1}: ${Math.round(low)} de ${Math.round(r.height)}`] : []; })""")
                print(lang, "se sale:", over)
                page.pdf(path=str(HERE / f'{t["file"]}.pdf'), prefer_css_page_size=True, print_background=True, tagged=True)
            finally:
                f.unlink()
        b.close()


if __name__ == "__main__":
    main()
