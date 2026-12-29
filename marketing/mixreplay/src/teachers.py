"""Las cuatro publicaciones para profesores de DJ (1080 × 1350, la forma que admite Meta), cada una en los dos idiomas.

  python marketing/mixreplay/src/teachers.py      → ../profesores/<publicación>_<orden>.png

Primero las imágenes en castellano y después las mismas en inglés. Meta admite diez por publicación: cinco por idioma.

Se dibujan a 1080 × 1440 y se ensanchan como en meta45.py, para que la cuadrícula del perfil enseñe la pieza entera.
Capturas: las del dossier de academias (academia, alumnos y notas de ejemplo). Precios: cloud/rkbx_cloud/settings.py.
"""
import io
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from meta45 import widen  # noqa: E402
from PIL import Image  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402
from posts import CAPS, CSS, STEMS, TIERS, logo  # noqa: E402
from posts import OUT as SESSIONS  # noqa: E402

OUT = HERE.parent / "profesores"
CSS += """.pad{padding:110px 66px} .low{position:absolute;left:66px;right:66px;bottom:180px} .b{position:absolute;left:66px;bottom:66px}
.eg{position:absolute;right:66px;bottom:74px;margin:0;font-size:29px;color:#9A9AA2} .eg.on{color:#F2F2F4;font-size:34px} li{list-style:none;border-top:2px solid #2B2B30;padding:34px 0;font-size:50px;line-height:1.24;display:flex;gap:34px}
li b{font-weight:500;color:#9A9AA2;width:40px;flex:none} strong{font-weight:500;color:#F2F2F4}"""


def shot(name, lang, x, y, w, h, width, line=True):
    f, k = CAPS / f"{name}_{lang}.png", width / w
    return (f'<div class="shot" style="width:{width}px;height:{h * k:.0f}px{"" if line else ";border:0"}"><img src="{f.as_uri()}" '
            f'style="width:{Image.open(f).width * k:.0f}px;left:{-x * k:.0f}px;top:{-y * k:.0f}px"></div>')


def diagram(lang, a=1, z=17):
    """Los 16 compases: el fader y el LOW de cada tema. Lo que no va de ``a`` a ``z`` queda apagado."""
    X = lambda bar: 150 + (bar - 1) * 49.5  # noqa: E731
    bar = "compás" if lang == "es" else "bar"
    out, parts = [], []
    for y, c, fader, low in ((0, "#22E5FF", ((1, 1), (9, 1), (17, 0)), (1, 9)), (270, "#FF2BD6", ((1, 0), (9, 1), (17, 1)), (9, 17))):
        pts = " ".join(f"{X(b):.0f},{y + 130 - 130 * v:.0f}" for b, v in fader)
        parts.append(f'<polygon points="{X(1):.0f},{y + 130} {pts} {X(17):.0f},{y + 130}" fill="{c}" opacity=".34"/><polyline points="{pts}" fill="none" stroke="{c}" stroke-width="5"/>'
                     f'<rect x="{X(1)}" y="{y + 150}" width="{X(17) - X(1)}" height="56" rx="8" fill="#1B1B1F"/><rect x="{X(low[0])}" y="{y + 150}" width="{X(low[1]) - X(low[0])}" height="56" rx="8" fill="{c}"/>')
        out.append(f'<text x="0" y="{y + 82}">Fader</text><text x="0" y="{y + 190}">LOW</text>')
    body = "".join(parts)
    grid = "".join(f'<line x1="{X(b)}" x2="{X(b)}" y1="-14" y2="490" stroke="{"#5A5A62" if b in (1, 9, 17) else "#242428"}" stroke-width="2"/>' for b in range(1, 18))
    nums = "".join(f'<text x="{X(b) + 24}" y="536" text-anchor="middle" fill="{"#F2F2F4" if a <= b < z else "#6B6B73"}">{b}</text>' for b in (1, 5, 9, 13, 16))
    return (f'<svg viewBox="0 -20 948 570" width="948" style="display:block;overflow:visible" font-family="Geist" font-size="33" fill="#C8C8CE"><defs><clipPath id="k"><rect x="{X(a)}" y="-20" width="{X(z) - X(a)}" height="520"/></clipPath></defs>'
            f'{grid}<g opacity=".2">{body}</g><g clip-path="url(#k)">{body}</g>{"".join(out)}{nums}<text x="0" y="536">{bar.capitalize()}</text></svg>')


def player():
    """Un audio suelto, sin nada más: la forma de onda de la mezcla de demo_mix.py en gris."""
    pk = (SESSIONS / f"session-{STEMS['clash'][0]}.peaks").read_bytes()
    n, w = 64, 948 / 64
    v = [sum(pk[i * len(pk) // n:(i + 1) * len(pk) // n]) / (len(pk) / n) / 255 for i in range(n)]
    lo, hi = min(v), max(v)
    bars = "".join(f'<rect x="{i * w:.1f}" y="{160 - (h := 40 + 260 * (x - lo) / (hi - lo)) / 2:.0f}" width="{w * .55:.1f}" height="{h:.0f}" rx="4" fill="{"#F2F2F4" if i < 38 else "#4A4A52"}"/>' for i, x in enumerate(v))
    return f'<svg viewBox="0 0 948 400" width="948" style="display:block" font-family="Geist" font-size="40">{bars}<text x="0" y="386" fill="#F2F2F4">3:10</text></svg>'


def pieces(lang):
    es = lang == "es"
    t = lambda a, b: a if es else b  # noqa: E731
    euro = lambda v: (f"{v:.2f}".rstrip("0").rstrip(".") if v == int(v) else f"{v:.2f}").replace(".", "," if es else ".")  # noqa: E731
    price = lambda v: t(f"{euro(v)} €", f"€{euro(v)}")  # noqa: E731
    brand = f'<div class="b">{logo(50)}MixReplay</div>'
    eg = f'<p class="eg">{t("Academia, alumnos y notas de ejemplo", "Example academy, students and notes")}</p>'
    more = '<p class="eg on">In English from slide 6 →</p>' if es else ""
    turn = '<p class="eg on">English →</p>' if es else ""
    pad = lambda x: f'<div class="pad">{x}</div>'  # noqa: E731
    low = lambda x: f'<div class="low">{x}</div>'  # noqa: E731
    word = t("ACADEMIA", "ACADEMY")
    ask = t(f"Escríbenos <strong>{word}</strong> por mensaje y te mandamos el PDF.", f"Message us <strong>{word}</strong> and we’ll send you the PDF.")
    tiers = "".join(f'<div class="row"><span>{t(f"Desde {n} alumnos", f"From {n} students") if n > 1 else t("Por alumno y mes", "Per student and month")}</span><b>{price(e)}</b></div>' for n, e in TIERS)
    mixer = shot("revision", lang, 68, 696, 1250, 852, 948)
    return {
        "1_casa_1": pad(f"<h1>{t('¿Cómo corriges lo que tu alumno mezcla en casa?', 'How do you correct what your student mixes at home?')}</h1>") + low(shot("revision", lang, 800, 377, 900, 236, 948) + f"<p>{t('Para profesores de DJ', 'For DJ teachers')}</p>") + brand + more,
        "1_casa_2": pad(f"<h2>{t('En un audio oyes el fallo', 'In an audio file you hear the mistake')}</h2><p>{t('Los graves se ensucian en el minuto 3:10. ¿Tenía los dos LOW abiertos? ¿Subió tarde el fader? El audio no te lo dice y el alumno ya no se acuerda.', 'The low end gets muddy at 3:10. Were both LOW knobs open? Was the fader late? The audio won’t tell you, and by now neither will they.')}</p>") + low(player()) + brand,
        "1_casa_3": pad(f"<h2>{t('Aquí ves también qué hizo con las manos', 'Here you also see what their hands did')}</h2><p>{t('Sus faders y su EQ se mueven mientras escuchas.', 'Their faders and EQ move while you listen.')}</p>") + low(mixer) + brand + eg,
        "1_casa_4": pad(f"<h2>{t('Le escribes en el segundo que toca', 'You write at the exact second')}</h2>") + f'<div style="position:absolute;left:66px;top:360px">{shot("movil_notas", lang, 88, *t((962, 1002, 808), (934, 1002, 930)), 948)}</div>' + brand + eg,
        "1_casa_5": pad(f"<h2>{t('Tus alumnos no pagan y tu cuenta va incluida', 'Your students pay nothing and your account is included')}</h2><div style='height:70px'></div>{tiers}<p style='margin-top:6px;font-size:36px'>{t('Lo pagas tú, con IVA incluido y sin mínimo. El alumno necesita Windows y Rekordbox, Serato DJ o Mixxx.', 'You pay, VAT included, no minimum. Students need Windows and Rekordbox, Serato DJ or Mixxx.')}</p><p style='margin-top:64px;font-size:46px'>{ask}</p>") + brand,
        "2_fallo_1": pad(f"<h1>{t('Profes de DJ: ¿qué corriges más?', 'DJ teachers: what do you correct most?')}</h1>") + low("<ul>" + "".join(f"<li><b>{i}</b>{x}</li>" for i, x in enumerate(
            t(["Los graves de los dos temas a la vez", "Entrar fuera de frase", "Subir el fader de golpe", "Dejar el tema viejo sonando de más"], ["Both basslines playing at once", "Coming in off the phrase", "Slamming the fader up", "Leaving the old track in too long"]), 1)) + "</ul>") + brand + turn,
        "3_leccion_1": pad(f"<h1>{t('Una lección para esta semana', 'A lesson for this week')}</h1><p style='font-size:50px'>{t('Cambiar los graves en 16 compases', 'Swapping the bass over 16 bars')}</p>") + low(diagram(lang)) + brand + more,
        "3_leccion_2": pad(f"<h2>{t('Compases 1 a 8', 'Bars 1 to 8')}</h2><p>{t('El tema nuevo entra al empezar una frase, con el LOW a cero. Su fader sube poco a poco.', 'The new track comes in at the start of a phrase, with LOW at zero. Its fader goes up slowly.')}</p>") + low(diagram(lang, 1, 9)) + brand,
        "3_leccion_3": pad(f"<h2>{t('Compases 9 a 16', 'Bars 9 to 16')}</h2><p>{t('En el primer tiempo del 9, cierra el LOW del que sale y abre el del que entra, a la vez. Luego baja el fader viejo: en la frase siguiente ya no se oye.', 'On the first beat of 9, close LOW on the old track and open it on the new one, together. Then bring the old fader down: by the next phrase, it’s gone.')}</p>") + low(diagram(lang, 9, 17)) + brand,
        "3_leccion_4": pad(f"<h2>{t('Al corregirla, mira tres cosas', 'When you mark it, check three things')}</h2>") + low("<ul>" + "".join(f"<li><b>{i}</b>{x}</li>" for i, x in enumerate(
            t(["¿Sonaron los dos graves a la vez?", "¿El cambio cayó en el primer tiempo del compás?", "¿El fader viejo llegó a cero antes de la frase siguiente?"], ["Did both basslines play at once?", "Did the swap land on the first beat of the bar?", "Was the old fader down before the next phrase?"]), 1)) + "</ul>") + brand,
        "3_leccion_5": pad(f"<h2>{t('También puedes ponerla en MixReplay', 'You can also set it in MixReplay')}</h2><p>{t('Tus alumnos entregan ahí su mezcla y la corriges escuchándola.', 'Students hand in their mix there and you mark it as you listen.')} {ask}</p>") + low(shot("movil_leccion", lang, 60, *t((372, 1060, 800), (372, 1060, 660)), 948, False)) + brand + eg,
        "4_nota_1": pad(f"<h1 style='font-size:96px'>{t('«Bájalo también: su fader sigue arriba 16 segundos más»', '“Bring it down too: its fader stays up for another 16 seconds”')}</h1><p>{t('Una nota de profesor en el 1:55 de la mezcla. El alumno la lee ahí mismo, en su sitio.', 'A teacher’s note at 1:55 in the mix. The student reads it right there, in place.')}</p>")
                  + low(shot("revision", lang, 1260, 377, 780, 236, 948) + '<div style="height:36px"></div>' + shot("revision", lang, 2112, 1039, 711, t(200, 236), 948)) + brand + f'<p class="eg">{t('Nota de ejemplo <span style="color:#F2F2F4;font-size:34px;margin-left:26px">English →</span>', "Example note")}</p>',
    }


def main():
    with sync_playwright() as p:
        b = p.chromium.launch(channel="chrome")
        pg = b.new_page(viewport={"width": 1080, "height": 1440})
        tmp = HERE / "_t.html"
        OUT.mkdir(exist_ok=True)
        try:
            for lang in ("es", "en"):
                done = pieces(lang)
                for name, body in done.items():
                    post, i = name.rsplit("_", 1)
                    tmp.write_text(f'<!doctype html><html lang="{lang}"><meta charset="utf-8"><style>{CSS}body{{width:1080px;height:1440px}}</style>{body}', encoding="utf-8")
                    pg.goto(tmp.as_uri())
                    pg.evaluate("document.fonts.ready")
                    # nada se sale ni se monta encima de lo de abajo
                    over = pg.evaluate("""() => { const r = s => document.querySelector(s)?.getBoundingClientRect(), a = r('.pad > :last-child'), l = r('.low'), b = r('.b');
                      return [a && l && a.bottom > l.top - 20, a && a.bottom > b.top - 20, l && l.bottom > b.top - 10, document.body.scrollWidth > 1080]; }""")
                    if any(over):
                        print("REVISAR", lang, name, over)
                    widen(Image.open(io.BytesIO(pg.screenshot())), 1)[0].save(OUT / f"{post}_{int(i) + (lang == 'en') * sum(n.startswith(post) for n in done):02d}.png")
        finally:
            tmp.unlink(missing_ok=True)
        b.close()
    # Facebook pone juntas dos imágenes verticales y les corta los lados: para él, las dos en una apaisada
    for post in ("2_fallo", "4_nota"):
        es, en = (Image.open(OUT / f"{post}_0{i}.png") for i in (1, 2))
        both = Image.new("RGB", (2 * es.width, es.height))
        both.paste(es, (0, 0)), both.paste(en, (es.width, 0))
        both.save(OUT / f"{post}_facebook.png")


if __name__ == "__main__":
    main()
