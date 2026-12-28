"""Dossier de MixReplay para academias de DJ, en castellano y en inglés (A4 apaisado).

Uso (desde la raíz del proyecto): python marketing/academias/src/make_pdf.py
Necesita playwright (con Chromium) y OpenCV para el código QR. Las capturas las hacen shots_web.py y shot_app.py.
Los precios salen de cloud/rkbx_cloud/settings.py: si cambian, basta con volver a generarlo.
"""
import html
import sys
from datetime import date
from pathlib import Path

import cv2
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[3]
HERE = ROOT / "marketing/academias"
sys.path.insert(0, str(ROOT / "cloud"))
from rkbx_cloud.settings import Settings  # noqa: E402

S = Settings()
PROMO = {"pct": f"{S.academy_promo_pct:g}", "max": S.academy_promo_max_seats, "m": S.academy_promo_months}
TIERS = list(Settings.__dataclass_fields__["price_academy_eur"].default)          # [(desde, €), …]
SOLO = Settings.__dataclass_fields__["price_normal_eur"].default
SESSIONS = Settings.__dataclass_fields__["normal_sessions"].default

T = {
 "es": dict(
  file="MixReplay_Academias_ES", title="MixReplay para academias de DJ", foot="MixReplay para academias de DJ", tag="Para academias de DJ",
  url="mixreplay.com/academias", qr="https://mixreplay.com/academias?utm_source=dossier",
  demo="https://mixreplay.com/demo/",
  cover_h="Escucha a tus alumnos viendo cómo mezclan",
  cover_p="El alumno se graba en casa. Tú abres la sesión en el navegador, ves sus faders, sus graves y cada transición mientras suena, y le escribes en el segundo que toca.",
  h2="Entre clase y clase, el alumno practica solo",
  p2=("En clase le ves las manos. En casa no, y si te manda un audio oyes que algo no encaja, pero no sabes qué tocó.",
      "Con MixReplay te llega la grabación con todo lo que hizo en la mesa."),
  steps=(("Entra en tu academia", "Lo añades con su correo. Le llega una invitación, se registra y ya tiene el plan. No paga nada."),
         ("Se graba mientras practica", "La app para Windows graba el sonido, los temas que carga y cómo mueve los faders y el ecualizador."),
         ("Sube la sesión", "Al parar, la app le pregunta si quiere subirla. Te aparece en el panel, lista para escuchar.")),
  h3="Ves la mezcla mientras suena",
  call=(("Toda la sesión", "Las transiciones, los cambios de graves, los cortes de fader y los loops están marcados en la onda. Un clic te lleva a cada uno."),
        ("La mesa en ese segundo", "Los faders y los knobs de agudos, medios y graves se mueven como los movió el alumno."),
        ("Cómo lo hizo", "Si llevaba SYNC, si preparó el tema en los cascos, qué hot cues y qué efectos usó. Con Rekordbox 7.3.0."),
        ("Lo que se mide solo", "Si el cambio de graves cayó en el compás, si los graves de los dos temas sonaron a la vez y si las tonalidades casan."),
        ("Tus notas", "Se quedan en el segundo en que las escribes, junto a lo que estaba pasando.")),
  h4="La corrección, en el segundo exacto",
  p4="Estas tres notas son de la sesión de la página anterior. El alumno recibe un correo, abre la sesión y las lee en su sitio mientras escucha.",
  notes=(("1:28", "Cambio de graves del 1 al 2, fuera de compás", "Muy bien: sueltas los graves del 1 y coges los del 2 a la vez. La próxima, en el primer tiempo del compás."),
         ("1:55", "Medios del 1 cerrados, su fader al 100 %", "Aquí ya has cerrado los medios del 1. Bájalo también: su fader sigue arriba 16 segundos más."),
         ("5:57", "Cambio de graves del 2 al 1, poco a poco", "En esta los graves se cruzan poco a poco. Escúchala después de la primera y dime cuál suena más limpia.")),
  cap4="La mezcla es una grabación real hecha con Rekordbox. La academia, los alumnos y las notas de este dossier son de ejemplo.",
  h5="Quién ha subido algo y quién no",
  p5=(("Lo último que han subido", "Con su duración, sus transiciones y la lección a la que pertenece."),
      ("Lo que te falta por escuchar", "Las sesiones sin notas salen en naranja y contadas arriba."),
      ("Quién lleva 14 días parado", "Si no ha subido nada, le preguntas antes de que lo deje."),
      ("Varios profesores", "Todos ven a los alumnos y pueden dejar notas y crear lecciones.")),
  h6="Pones una lección y recoges ahí las mezclas",
  p6=(("Canciones, si hacen falta", "Pegas la lista con sus enlaces. En cada entrega se ve cuáles ha usado el alumno y cuáles le faltan."),
      ("Cursos", "Un grupo de los martes y otro de avanzados, por ejemplo. Cada lección va a un curso o a toda la academia."),
      ("Entre compañeros", "Tú decides si los del curso pueden escuchar lo que entregan los demás, en la lección o alumno por alumno."),
      ("Para el curso siguiente", "Las lecciones se guardan como borrador y se duplican.")),
  h7="El alumno graba en el ordenador y repasa en el móvil",
  p7=(("Su lección", "Qué hay que practicar, con qué canciones y para cuándo. Entrega una de sus sesiones y puede cambiarla."),
      ("Su sesión", "La misma vista que tiene el profesor, en el navegador del teléfono."),
      ("Sus notas", "Cada una en su segundo, al lado de lo que hizo.")),
  h8="Las sesiones son del alumno",
  p8="El acceso del profesor empieza cuando el alumno entra en la academia y acaba cuando sale.",
  who=(("El profesor", "Ve el nombre y el correo de cada alumno y las sesiones que sube desde que entra. Puede escucharlas y anotarlas. No puede descargarlas ni compartirlas."),
       ("El alumno", "Ve sus sesiones, sus notas y sus lecciones. De sus compañeros, solo la mezcla que entregan en una lección, con su nombre y sin las notas, y si el profesor lo permite."),
       ("Quien gestiona la academia", "Lo mismo que un profesor. Además decide qué cuentas son de profesor y lleva la suscripción."),
       ("Si alguien sale", "El profesor deja de ver sus sesiones. El alumno las conserva, con sus notas, y su cuenta vuelve al plan que tuviera."),
       ("Los datos", "El servidor y las grabaciones están en la Unión Europea. Ninguna sesión es pública si su dueño no la comparte.")),
  promo_h="Promoción de lanzamiento, hasta el {d}",
  promo="Las academias nuevas de hasta {max} alumnos pagan un {pct} % menos los {m} primeros meses. Con {n} alumnos son {off} al mes en lugar de {full}. La tabla de abajo no la cuenta.",
  promo_big="−{pct} %", promo_cover="Los {m} primeros meses, para academias nuevas de hasta {max} alumnos. Hasta el {d}.",
  day=lambda d: f"{d.day} de {'enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre'.split()[d.month - 1]} de {d.year}",
  h9="Cuantos más alumnos, menos paga cada uno",
  p9="Lo paga la academia, en una sola suscripción mensual. Sin mínimo de alumnos ni permanencia. Precios con IVA incluido.",
  tier=("De {a} a {b} alumnos", "Desde {a} alumnos"), per="por alumno y mes",
  ex_h="Lo que pagaría tu academia", ex=("Alumnos", "Al mes", "En {n} meses"), months=9,
  inc_h="Qué lleva cada cuenta",
  inc=("{s} sesiones guardadas en la nube, de hasta 3 horas cada una", "Audio sin pérdida", "Lecciones, cursos y notas, sin pagar más",
       "La app para grabar y revisar en el ordenador, sin límite de sesiones"),
  fine=("Por su cuenta, un alumno paga {solo} al mes por el mismo plan.", "Cada profesor que añadas cuenta como un alumno. La cuenta que gestiona la academia no se paga.",
        "El número de alumnos se cambia cuando quieras y se ajusta lo que queda de mes."),
  h10="Qué hace falta para empezar",
  need=(("El alumno", "Un ordenador con Windows 10 u 11 y Rekordbox, Serato DJ o Mixxx en una versión compatible. La lista de versiones está en mixreplay.com."),
        ("El profesor", "Un navegador, en el ordenador, la tableta o el móvil. No instala nada.")),
  not_h="Lo que no hace",
  nots=("No hay versión para Mac.", "No sirve para sesiones pinchadas con un USB en los reproductores: el análisis sale del programa de DJ del ordenador.",
        "No emite en directo: el alumno graba, sube la sesión y tú la escuchas después.", "No reparte música: en las lecciones va la lista, con sus enlaces."),
  cta_h="Pruébalo con un grupo", cta="Escríbenos y te lo enseñamos con una clase pequeña antes de que decidas. También si sois más de 500.",
  cta_demo="Escucha una sesión de ejemplo, sin cuenta:", money=lambda v: f"{v:.2f}".replace(".", ",").replace(",00", "") + " €"),
 "en": dict(
  file="MixReplay_Academies_EN", title="MixReplay for DJ academies", foot="MixReplay for DJ academies", tag="For DJ academies",
  url="mixreplay.com/en/academies", qr="https://mixreplay.com/en/academies?utm_source=dossier",
  demo="https://mixreplay.com/en/demo/",
  cover_h="Listen to your students and see how they mix",
  cover_p="Students record themselves at home. You open the session in your browser, see their faders, their bass and every transition as it plays, and write to them at the right second.",
  h2="Between lessons, your students practise alone",
  p2=("In class you can see their hands. At home you can’t, and if they send you a recording you hear that something is off but not what they did.",
      "With MixReplay you get the recording along with everything they did on the mixer."),
  steps=(("They join your academy", "You add them by email. They get an invitation, sign up and have the plan. They pay nothing."),
         ("They record while practising", "The Windows app records the sound, the tracks they load and how they move the faders and EQ."),
         ("They upload the session", "When they stop, the app asks whether to upload it. It shows up on your overview, ready to play.")),
  h3="You see the mix as it plays",
  call=(("The whole session", "Transitions, bass swaps, fader cuts and loops are marked on the waveform. One click takes you to any of them."),
        ("The mixer at that second", "The faders and the high, mid and low knobs move the way the student moved them."),
        ("How they did it", "Whether SYNC was on, whether they cued the track in the headphones, which hot cues and effects they used. With Rekordbox 7.3.0."),
        ("What it measures for you", "Whether the bass swap landed on the bar, whether both tracks’ bass played at once and whether the keys match."),
        ("Your notes", "They stay at the second you write them, next to what was happening.")),
  h4="Feedback at the exact second",
  p4="These three notes are from the session on the previous page. The student gets an email, opens the session and reads them in place while listening.",
  notes=(("1:28", "Bass swap from deck 1 to 2, off the bar", "Well done: you drop deck 1’s bass and pick up deck 2’s at the same time. Next time, do it on the first beat of the bar."),
         ("1:55", "Deck 1’s mids closed, its fader at 100%", "You’ve already closed deck 1’s mids here. Bring it down too: its fader stays up for another 16 seconds."),
         ("5:57", "Bass swap from deck 2 to 1, bit by bit", "Here the bass crosses over bit by bit. Listen to it after the first one and tell me which sounds cleaner.")),
  cap4="The mix is a real recording made with Rekordbox. The academy, the students and the notes in this brochure are examples.",
  h5="Who has uploaded something and who hasn’t",
  p5=(("The latest uploads", "With their length, their transitions and the lesson they belong to."),
      ("What you haven’t heard yet", "Sessions without notes are shown in orange and counted at the top."),
      ("Who’s been quiet for 14 days", "If they’ve uploaded nothing, you can ask before they give up."),
      ("Several teachers", "They all see the students and can leave notes and create lessons.")),
  h6="Set a lesson and collect the mixes there",
  p6=(("Songs, if you need them", "You paste the list with its links. Each mix handed in shows which ones the student used and which are missing."),
      ("Courses", "A Tuesday group and an advanced one, for example. Each lesson goes to one course or to the whole academy."),
      ("Between classmates", "You decide whether the course can listen to what the others hand in, for the lesson or student by student."),
      ("For the next course", "Lessons can be saved as drafts and duplicated.")),
  h7="Students record on the computer and review on their phone",
  p7=(("Their lesson", "What to practise, with which songs and by when. They hand in one of their sessions and can change it."),
      ("Their session", "The same view the teacher has, in the phone’s browser."),
      ("Their notes", "Each one at its second, next to what they did.")),
  h8="The sessions belong to the student",
  p8="The teacher’s access starts when the student joins the academy and ends when they leave.",
  who=(("The teacher", "Sees each student’s name and email, and the sessions they upload after joining. Can listen and leave notes. Can’t download or share them."),
       ("The student", "Sees their own sessions, notes and lessons. From classmates, only the mix handed in for a lesson, with the name and without the notes, and only if the teacher allows it."),
       ("Whoever runs the academy", "The same as a teacher. They also decide which accounts are teachers and manage the subscription."),
       ("If someone leaves", "The teacher can no longer see their sessions. The student keeps them, notes included, and their account goes back to the plan it had."),
       ("The data", "The server and the recordings are in the European Union. No session is public unless its owner shares it.")),
  promo_h="Launch offer, until {d}",
  promo="New academies with up to {max} students pay {pct}% less for the first {m} months. With {n} students that’s {off} a month instead of {full}. The table below doesn’t include it.",
  promo_big="−{pct}%", promo_cover="For the first {m} months, for new academies with up to {max} students. Until {d}.",
  day=lambda d: f"{d.day} {'January February March April May June July August September October November December'.split()[d.month - 1]} {d.year}",
  h9="The more students, the less each one costs",
  p9="The academy pays, in a single monthly subscription. No minimum number of students and no commitment. Prices include VAT.",
  tier=("{a} to {b} students", "{a} students or more"), per="per student per month",
  ex_h="What your academy would pay", ex=("Students", "Per month", "Over {n} months"), months=9,
  inc_h="What each account includes",
  inc=("{s} sessions stored in the cloud, up to 3 hours each", "Lossless audio", "Lessons, courses and notes at no extra cost",
       "The app to record and review on the computer, with no limit on sessions"),
  fine=("On their own, a student pays {solo} a month for the same plan.", "Each teacher you add counts as a student. The account that runs the academy is free.",
        "Change the number of students whenever you like; the rest of the month is adjusted."),
  h10="What you need to get started",
  need=(("The student", "A Windows 10 or 11 computer with a compatible version of Rekordbox, Serato DJ or Mixxx. The list of versions is on mixreplay.com."),
        ("The teacher", "A browser, on a computer, tablet or phone. Nothing to install.")),
  not_h="What it doesn’t do",
  nots=("There is no Mac version.", "It doesn’t work for sets played from a USB stick on standalone players: the analysis comes from the DJ software on the computer.",
        "It isn’t a live stream: the student records, uploads the session and you listen later.", "It doesn’t hand out music: lessons carry the list, with its links."),
  cta_h="Try it with one group", cta="Write to us and we’ll show it to you with a small class before you decide. Also if there are more than 500 of you.",
  cta_demo="Listen to a sample session, no account needed:", money=lambda v: "€" + f"{v:,.2f}".replace(".00", "")),
}

CSS = """
@font-face{font-family:Geist;src:url(FONTS/Geist-Regular.ttf)}
@font-face{font-family:Geist;font-weight:500;src:url(FONTS/Geist-Medium.ttf)}
@font-face{font-family:Geist;font-weight:600;src:url(FONTS/Geist-SemiBold.ttf)}
@font-face{font-family:GeistMono;src:url(FONTS/GeistMono-Regular.ttf)}
@page{size:297mm 210mm;margin:0}
*{box-sizing:border-box;margin:0;padding:0}
html{-webkit-print-color-adjust:exact}
body{background:#0D0D0F;color:#F2F2F4;font:15px/1.5 Geist}
section{width:297mm;height:210mm;padding:15mm 17mm 17mm;position:relative;overflow:hidden;break-after:page;background:#0D0D0F}
section:last-child{break-after:auto}
h1{font-weight:500;font-size:58px;line-height:1.04;letter-spacing:-.035em}
h2{font-weight:500;font-size:35px;line-height:1.12;letter-spacing:-.028em;text-wrap:balance}
h3{font-weight:600;font-size:15px;line-height:1.4}
p,li,td{color:#B4B4BC} td{border-top:1px solid #29292E;padding:7px 0} li{list-style:none}
b,th{color:#F2F2F4;font-weight:600}
a{color:#F2F2F4;text-decoration-color:#7C7C84;text-underline-offset:3px}
.brand{display:flex;align-items:center;gap:10px;font-weight:600;font-size:19px}
.logo{display:inline-flex;align-items:center;gap:3px;height:22px}.logo i{width:3.5px;border-radius:2px}
.foot{position:absolute;left:17mm;right:17mm;bottom:8mm;display:flex;justify-content:space-between;font-size:11px;color:#8C8C94}
.lead{font-size:17px;line-height:1.5;color:#C8C8CE}
.shot{border:1px solid #2B2B30;border-radius:10px;overflow:hidden;position:relative;background:#0D0D0F}
.shot img{position:absolute;display:block}
.rows>div{padding:13px 0;border-top:1px solid #29292E}.rows>div:last-child{border-bottom:1px solid #29292E}
.rows.tight>div{padding:8px 0;font-size:14px}
.mono{font-family:GeistMono}
"""


def main() -> None:
    fonts = (ROOT / "src/rkbx_practice/ui/fonts").as_uri()
    sizes = {}

    def crop(name, lang, x, y, w, h, width, style=""):
        """Trozo de una captura (en píxeles de la captura), dibujado a ``width`` píxeles de ancho."""
        f = HERE / f"capturas/{name}_{lang}.png"
        if f not in sizes:
            sizes[f] = cv2.imread(str(f)).shape[1]
        k = width / w
        return (f'<div class="shot" style="width:{width}px;height:{h * k:.1f}px;{style}"><img src="{f.as_uri()}" '
                f'style="width:{sizes[f] * k:.1f}px;left:{-x * k:.1f}px;top:{-y * k:.1f}px"></div>')

    def qr(url):
        m = cv2.QRCodeEncoder.create().encode(url)
        n = m.shape[0]
        d = "".join(f"M{x} {y}h1v1h-1z" for y in range(n) for x in range(n) if m[y, x] == 0)
        return f'<svg viewBox="-2 -2 {n + 4} {n + 4}" width="132" height="132" shape-rendering="crispEdges"><rect x="-2" y="-2" width="{n + 4}" height="{n + 4}" fill="#F2F2F4"/><path d="{d}" fill="#0D0D0F"/></svg>'

    brand = ('<div class="brand"><span class="logo"><i style="height:8px;background:#22E5FF"></i><i style="height:22px;background:#FF2BD6"></i>'
             '<i style="height:14px;background:#22E5FF"></i><i style="height:18px;background:#FF2BD6"></i></span>MixReplay</div>')

    def price(n):
        return n * next(e for a, e in reversed(TIERS) if n >= a)

    def pages(lang, t):
        e = html.escape
        until = date.fromisoformat(S.academy_promo_until) if S.academy_promo_until else None
        on = S.academy_promo_pct > 0 and until and date.today() <= until          # acabada, el dossier sale sin ella
        n = 8
        say = lambda k: e(t[k].format(**PROMO, d=t["day"](until), n=n, full=t["money"](price(n)),  # noqa: E731
                                      off=t["money"](price(n) * (1 - S.academy_promo_pct / 100))))
        deal = lambda big, body, style: (f'<div style="display:flex;gap:9mm;align-items:center;border:1px solid #22E5FF;border-radius:14px;background:#141417;{style}">'  # noqa: E731
                                         f'<div style="font-size:{big}px;line-height:1;font-weight:600;letter-spacing:-.04em;color:#22E5FF;white-space:nowrap">{say("promo_big")}</div><div>{body}</div></div>')
        rows = lambda items: "".join(f"<div><h3>{e(a)}</h3><p>{e(b)}</p></div>" for a, b in items)  # noqa: E731
        money = t["money"]
        cover = deal(40, f'<p style="color:#F2F2F4;font-size:14px;line-height:1.4">{say("promo_cover")}</p>',
                     "position:absolute;right:17mm;top:77mm;width:350px;padding:14px 18px;gap:5mm") if on else ""
        yield (f'{brand}{cover}<h1 style="margin-top:15mm;max-width:760px">{e(t["cover_h"])}</h1>'
               f'<p class="lead" style="margin-top:7mm;max-width:640px">{e(t["cover_p"])}</p>'
               f'<p style="position:absolute;right:17mm;top:16mm;color:#F2F2F4">{e(t["tag"])}</p>'
               + crop("revision", lang, 54, 632, 1990, 925, 1090, "position:absolute;left:17mm;top:108mm;border-radius:14px"))
        yield (f'<div style="display:flex;gap:14mm;height:100%"><div style="flex:1"><h2>{e(t["h2"])}</h2>'
               f'<p class="lead" style="margin-top:6mm">{e(t["p2"][0])}</p><p class="lead" style="margin-top:3mm;color:#F2F2F4">{e(t["p2"][1])}</p>'
               '<div class="rows" style="margin-top:8mm">'
               + "".join(f'<div style="display:grid;grid-template-columns:30px 1fr"><span style="font-size:22px;line-height:1;font-weight:500">{i}</span><div><h3>{e(a)}</h3><p>{e(b)}</p></div></div>'
                         for i, (a, b) in enumerate(t["steps"], 1))
               + f'</div></div><div style="align-self:center">{crop("app", lang, 0, 140, 1800, 1290, 540)}</div></div>')
        yield (f'<h2>{e(t["h3"])}</h2><div style="display:flex;gap:9mm;margin-top:7mm">{crop("revision", lang, 0, 0, 2880, 1800, 730)}'
               f'<div class="rows tight" style="flex:1;align-self:center">{rows(t["call"])}</div></div>')
        yield (f'<h2>{e(t["h4"])}</h2><p class="lead" style="margin-top:4mm;max-width:760px">{e(t["p4"])}</p>'
               + crop("revision", lang, 54, 252, 1990, 112, 994, "margin-top:8mm") + crop("revision", lang, 54, 378, 1990, 236, 994, "margin-top:3mm")
               + '<div style="display:grid;grid-template-columns:repeat(3,1fr);gap:9mm;margin-top:12mm">'
               + "".join(f'<div><div class="mono" style="font-size:30px;letter-spacing:-.03em;color:#F2F2F4">{a}</div><p style="margin-top:4px;color:#9A9AA2;font-size:13px">{e(b)}</p>'
                         f'<p style="margin-top:12px;font-size:17px;line-height:1.45;color:#F2F2F4">{e(c)}</p></div>' for a, b, c in t["notes"])
               + f'</div><p style="position:absolute;left:17mm;right:17mm;bottom:17mm;font-size:12px;color:#9A9AA2">{e(t["cap4"])}</p>')
        yield (f'<h2>{e(t["h5"])}</h2><div style="display:flex;gap:9mm;margin-top:7mm">{crop("resumen", lang, 60, 150, 2440, 1690, 750)}'
               f'<div class="rows" style="flex:1;align-self:center">{rows(t["p5"])}</div></div>')
        yield (f'<h2>{e(t["h6"])}</h2><div style="display:flex;gap:9mm;margin-top:7mm;flex-direction:row-reverse">{crop("leccion", lang, 60, 320, 2440, 1890, 690)}'
               f'<div class="rows" style="flex:1;align-self:center">{rows(t["p6"])}</div></div>')
        yield (f'<h2>{e(t["h7"])}</h2><div style="display:grid;grid-template-columns:repeat(3,1fr);gap:12mm;margin-top:7mm">'
               + "".join(f'<div>{crop(n, lang, 0, y, 1170, 1985, 280, "border-radius:18px;margin:0 auto")}<div style="width:280px;margin:4mm auto 0"><h3>{e(a)}</h3><p style="font-size:14px">{e(b)}</p></div></div>'
                         for (a, b), (n, y) in zip(t["p7"], (("movil_leccion", 320), ("movil_revision", 0), ("movil_notas", 0))))
               + "</div>")
        yield (f'<div style="display:grid;grid-template-columns:330px 1fr;gap:16mm;height:100%"><div><h2>{e(t["h8"])}</h2><p class="lead" style="margin-top:6mm">{e(t["p8"])}</p></div>'
               '<div class="rows" style="align-self:center">'
               + "".join(f'<div style="display:grid;grid-template-columns:180px 1fr;gap:20px;padding:18px 0"><h3 style="font-size:16px">{e(a)}</h3><p style="font-size:16px">{e(b)}</p></div>' for a, b in t["who"])
               + "</div></div>")
        cells = ""
        for i, (a, eur) in enumerate(TIERS):
            name = t["tier"][0].format(a=a, b=TIERS[i + 1][0] - 1) if i + 1 < len(TIERS) else t["tier"][1].format(a=a)
            cells += (f'<div style="border-top:1px solid #3A3A40;padding-top:12px"><p style="color:#F2F2F4">{e(name)}</p>'
                      f'<div style="font-size:50px;line-height:1.15;font-weight:500;letter-spacing:-.035em">{e(money(eur) if eur != int(eur) else money(eur))}</div><p>{e(t["per"])}</p></div>')
        table = "".join(f'<tr><td style="color:#F2F2F4">{n}</td><td>{e(money(price(n)))}</td><td>{e(money(price(n) * t["months"]))}</td></tr>' for n in (8, 15, 30, 60))
        yield (f'<h2>{e(t["h9"])}</h2><p class="lead" style="margin-top:4mm;max-width:760px">{e(t["p9"])}</p>'
               + (deal(58, f'<h3 style="font-size:18px">{say("promo_h")}</h3><p style="margin-top:3px">{say("promo")}</p>', "margin-top:6mm;padding:16px 24px") if on else "") +
               f'<div style="display:grid;grid-template-columns:repeat(3,1fr);gap:9mm;margin-top:6mm">{cells}</div>'
               f'<div style="display:grid;grid-template-columns:1fr 1fr;gap:16mm;margin-top:8mm"><div><h3 style="font-size:17px">{e(t["ex_h"])}</h3>'
               '<table style="width:100%;border-collapse:collapse;margin-top:8px;font-variant-numeric:tabular-nums"><tr>'
               + "".join(f'<th style="text-align:left;font-weight:400;font-size:13px;color:#9A9AA2;padding-bottom:6px">{e(x.format(n=t["months"]))}</th>' for x in t["ex"])
               + f'</tr>{table}</table></div><div><h3 style="font-size:17px">{e(t["inc_h"])}</h3><ul style="margin-top:8px">'
               + "".join(f'<li style="border-top:1px solid #29292E;padding:7px 0">{e(x.format(s=SESSIONS))}</li>' for x in t["inc"])
               + '</ul></div></div><div style="display:grid;grid-template-columns:repeat(3,1fr);gap:9mm;margin-top:8mm;font-size:13px">'
               + "".join(f'<p style="font-size:13px">{e(x.format(solo=money(SOLO)))}</p>' for x in t["fine"]) + "</div>")
        yield (f'<div style="display:grid;grid-template-columns:1fr 390px;gap:16mm;height:100%"><div><h2>{e(t["h10"])}</h2>'
               f'<div class="rows" style="margin-top:7mm">{rows(t["need"])}</div>'
               f'<h3 style="font-size:19px;font-weight:500;margin-top:10mm">{e(t["not_h"])}</h3><ul style="margin-top:3mm">'
               + "".join(f'<li style="border-top:1px solid #29292E;padding:9px 0">{e(x)}</li>' for x in t["nots"])
               + '</ul></div><div style="align-self:center;background:#141417;border:1px solid #2B2B30;border-radius:16px;padding:30px">'
               f'{brand}<h2 style="font-size:29px;margin-top:9mm">{e(t["cta_h"])}</h2><p style="margin-top:3mm;font-size:16px">{e(t["cta"])}</p>'
               '<p style="margin-top:6mm;font-size:18px"><a href="mailto:soporte@mixreplay.com">soporte@mixreplay.com</a></p>'
               f'<p style="margin-top:6px;font-size:18px"><a href="{t["qr"]}">{t["url"]}</a></p>'
               f'<div style="margin-top:7mm;line-height:0"><a href="{t["qr"]}">{qr(t["qr"])}</a></div>'
               f'<p style="margin-top:6mm;font-size:13px">{e(t["cta_demo"])} <a href="{t["demo"]}">{t["demo"][8:].rstrip("/")}</a></p></div></div>')

    with sync_playwright() as p:
        b = p.chromium.launch()
        for lang, t in T.items():
            body = "".join(f'<section>{x}' + (f'<div class="foot"><span>{html.escape(t["foot"])}</span><span>{i}</span></div>' if i > 1 else "") + "</section>"
                           for i, x in enumerate(pages(lang, t), 1))
            doc = f'<!doctype html><html lang="{lang}"><meta charset="utf-8"><title>{t["title"]}</title><style>{CSS.replace("FONTS", fonts)}</style>{body}</html>'
            f = HERE / f"_{lang}.html"
            f.write_text(doc, encoding="utf-8")
            try:
                page = b.new_page(viewport={"width": 1123, "height": 794})
                page.goto(f.as_uri())
                page.evaluate("document.fonts.ready")
                over = page.evaluate("""[...document.querySelectorAll('section')].flatMap((s, i) => { const r = s.getBoundingClientRect();
                    const low = Math.max(...[...s.querySelectorAll('h1,h2,h3,p,li,td,.shot')].map(x => x.getBoundingClientRect().bottom - r.top));
                    return i && low > r.height - 44 ? [`${i + 1}: ${Math.round(low)} de ${Math.round(r.height)}`] : []; })""")
                print(lang, "se sale:", over)
                page.pdf(path=str(HERE / f'{t["file"]}.pdf'), prefer_css_page_size=True, print_background=True, tagged=True)
            finally:
                f.unlink()
        b.close()


main()
