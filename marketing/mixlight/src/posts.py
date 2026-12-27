r"""Imágenes de las publicaciones (1080 × 1440), historias (1080 × 1920) y foto de perfil.

    python marketing\mixlight\src\posts.py            todo
    python marketing\mixlight\src\posts.py --stills   antes, si cambian los escenarios: las fotos 3D (build/stills)
    python marketing\mixlight\src\posts.py --stills p_room p_club        solo esas fotos
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE.parent
sys.path.insert(0, str(HERE))
import render  # noqa: E402
from reels import orbit  # noqa: E402

SIM = "3D simulation"
WEB = "mixreplay.com/mixlight/ig"


def kit(stage):
    """«41 strips, 20 controllers»: lo que lleva ese escenario en la web."""
    lay = json.loads((render.WEB / f"example_{stage}.json").read_text(encoding="utf-8"))
    s, c = len(lay["strips"]), len(lay["controllers"])
    return f"{s} strips, {c} controller{'s' * (c != 1)}"


# Fotos 3D: escenario, tema, beat, tonalidad (colores), cámara y tamaño
TALL, WIDE, STORY = (1080, 1440), (920, 780), (1080, 1920)
P_ROOM, P_DISCO = orbit((1.75, 1.05, 1.3), 4.6, 26), orbit((7, 2.4, 3.6), 14.5, 23)
P_CLUB, P_RAVE = orbit((11, 3.4, 6.2), 21.5, 24), orbit((13, 4.2, 5.2), 20.5, 15)
W_DISCO, V_DISCO = orbit((7, 1.7, 4.2), 13, 25, 0, 50), orbit((7, 1.3, 3.4), 11.5, 26, 0, 50)
STILLS = {
    "p_room": ("room", "bedroom", 290.15, "8A", P_ROOM, TALL, False),
    "p_disco": ("disco", "warehouse", 290.15, "5A", P_DISCO, TALL, False),
    "p_club": ("club", "warehouse", 290.15, "2A", P_CLUB, TALL, False),
    "p_rave": ("rave", "warehouse", 290.15, "1A", P_RAVE, TALL, False),
    "w_breakdown": ("disco", "warehouse", 240.5, "7A", W_DISCO, WIDE, False),
    "w_buildup": ("disco", "warehouse", 270.2, "7A", W_DISCO, WIDE, False),
    "w_blackout": ("disco", "warehouse", 288.6, "7A", W_DISCO, WIDE, False),
    "w_drop": ("disco", "warehouse", 290.12, "7A", W_DISCO, WIDE, False),
    "w_groove": ("disco", "warehouse", 50.12, "7A", W_DISCO, WIDE, False),
    "v_mix_blackout": ("disco", "warehouse", 288.6, "7A", V_DISCO, (520, 780), False),
    "v_sound_blackout": ("disco", "warehouse", 288.6, "7A", V_DISCO, (520, 780), True),
    "a4_disco": ("disco", "warehouse", 290.15, "5A", orbit((7, 1.2, 4), 12.5, 24, 0, 46), (1260, 780), False),
    "s_room": ("room", "bedroom", 290.15, "8A", orbit((1.75, 1.05, 1.3), 5, 25), STORY, False),
    "s_disco": ("disco", "warehouse", 290.15, "5A", orbit((7, 1.6, 3.4), 15.5, 23), STORY, False),
    "s_rave": ("rave", "warehouse", 290.15, "1A", orbit((13, 2.8, 5.2), 22, 14), STORY, False),
}

POSTS = {
    # Carrusel A: cómo lee el tema
    "posts/A_reads_the_track_1": {"t": "Your lights could know the drop is coming.", "big": 1, "map": None, "p": "This is what Mixlight sees in a techno track.", "n": "1/6"},
    "posts/A_reads_the_track_2": {"t": "Groove", "p": "Half the strips light up on one beat and the other half on the next.", "ph": "w_groove", "n": "2/6", "sim": 1},
    "posts/A_reads_the_track_3": {"t": "Breakdown", "p": "The kick is gone, so only a few LEDs twinkle.", "ph": "w_breakdown", "n": "3/6", "sim": 1},
    "posts/A_reads_the_track_4": {"t": "Build-up", "p": "More LEDs switch on with every beat.", "ph": "w_buildup", "n": "4/6", "sim": 1},
    "posts/A_reads_the_track_5": {"t": "One beat before the drop", "p": "Everything goes dark.", "ph": "w_blackout", "n": "5/6", "sim": 1},
    "posts/A_reads_the_track_6": {"t": "Drop", "p": "Full colour on the first beat. See it on a set of yours, link in bio.", "ph": "w_drop", "n": "6/6", "sim": 1},
    # Carrusel B: cuatro sitios (los escenarios de la web)
    "posts/B_four_places_1": {"t": "Four places you could light with LED strips", "bg": "p_rave", "big": 1, "n": "1/5"},
    "posts/B_four_places_2": {"t": "Your bedroom", "p": kit("room"), "bg": "p_room", "n": "2/5"},
    "posts/B_four_places_3": {"t": "A small club", "p": kit("layout"), "bg": "p_disco", "n": "3/5"},
    "posts/B_four_places_4": {"t": "A club with two floors", "p": kit("club"), "bg": "p_club", "n": "4/5"},
    "posts/B_four_places_5": {"t": "A party in the woods", "p": kit("rave"), "bg": "p_rave", "n": "5/5"},
    # Carrusel C: qué necesitas
    "posts/C_what_you_need_1": {"t": "What you need to run Mixlight", "big": 1, "p": "Read this before you buy anything.", "bg": "p_room", "n": "1/4"},
    "posts/C_what_you_need_2": {"t": "What you already have", "n": "2/4", "list": [["A Windows computer", "It runs the lights while you play."], ["Your DJ software", "Rekordbox, Serato DJ or Mixxx. Specific versions, listed on our site."], ["Your mixer or controller", "If it syncs with the software, keep playing the way you do now."]]},
    "posts/C_what_you_need_3": {"t": "What you add", "n": "3/4", "list": [["12 V LED strips", "WS2811, up to 10 m per controller."], ["A Mixlight controller", "Runs up to 4 strips over Wi-Fi. Not on sale yet."], ["A 12 V power supply", "One for each controller."]]},
    "posts/C_what_you_need_4": {"t": "What you can do today, with none of that", "n": "4/4", "p": "Upload a set you have recorded and watch the lights Mixlight makes for it, in 3D. You need a free account.", "ph": "w_drop", "sim": 1},
    # Sueltos
    "posts/D_hello": {"t": "LED lights that follow the track you're playing.", "p": "Rekordbox, Serato DJ and Mixxx", "logo": 1, "foot": WEB},
    "posts/E_sound_vs_mixlight": {"t": "One beat before the drop", "p": "The mic still hears the noise riser. Mixlight knows it's time to go dark.", "two": [["v_sound_blackout", "Sound-activated"], ["v_mix_blackout", "Mixlight"]], "foot": SIM},
    "posts/F_try_your_set": {"t": "Got a recorded set? See its lights.", "big": 1, "foot": WEB, "list": [["Create a free account", "Confirm your email and you're in."], ["Upload the recording", "WAV, FLAC, MP3 or OGG. We use the last 15 minutes."], ["Watch it in 3D", "Your audio is deleted after 2 hours."]]},
    "posts/G_small_club": {"t": "Small club, nobody on the light desk", "bg": "p_disco", "foot": SIM},
    # Historias (el hueco de abajo es para el sticker de enlace o encuesta)
    "historias/1_which_room": {"t": "Where would you put the first strip?", "bg": "s_room", "story": 1, "foot": SIM},
    "historias/2_try_it": {"t": "Upload a set. Watch its lights.", "p": "Free account, last 15 minutes of your recording.", "bg": "s_disco", "story": 1, "foot": SIM},
    "historias/3_party": {"t": "Got a party coming up? Tell us about the place.", "bg": "s_rave", "story": 1, "foot": SIM},
}


def stills(pw, only=()):
    d = HERE / "build" / "stills"; d.mkdir(parents=True, exist_ok=True)
    for name, (stage, track, beat, key, c, size, dumb) in STILLS.items():
        if only and name not in only:
            continue
        start = int(beat) - 2                                  # basta: al empezar se pone el efecto que ya sonaba
        reel = {"track": track, "key": key, "segments": [{"beats": (start, beat + .001), "stage": stage, "cam": (c, c), "dumb": dumb}], "texts": []}
        reel, dur, _ = render.resolve(reel)
        b, p = render.open_page(pw, size)
        p.evaluate("r => setup(r)", reel)
        p.evaluate("d => { document.getElementById('ov').style.display = 'none'; const n = Math.ceil(d * 15); for (let i = 0; i <= n; i++) frame(d * i / n); }", dur)
        p.screenshot(path=str(d / f"{name}.jpg"), type="jpeg", quality=93); b.close()
        print("foto", name, flush=True)


def main():
    from playwright.sync_api import sync_playwright
    data = json.loads((HERE / "build" / "warehouse.json").read_text(encoding="utf-8"))
    with sync_playwright() as pw:
        if "--stills" in sys.argv or not (HERE / "build" / "stills").exists():
            stills(pw, [a for a in sys.argv[1:] if a in STILLS])
        b = pw.chromium.launch(args=["--use-angle=d3d11", "--enable-gpu", "--ignore-gpu-blocklist"]); p = b.new_page(viewport={"width": 1080, "height": 1440})
        p.on("pageerror", lambda e: print("ERROR", e))
        p.goto(render.serve().replace("scene.html", "posts.html"))
        for name, x in POSTS.items():
            x = dict(x)
            if x.get("sim") or (x.get("bg") and x.get("n")):
                x["n"] = f"{x['n']} · {SIM}"
            p.set_viewport_size({"width": 1080, "height": 1920 if x.get("story") else 1440})
            p.evaluate("([x, d]) => { draw(x, d); return document.fonts.ready.then(() => Promise.all([...document.querySelectorAll('.bg,.ph')].map((e) => { const i = new Image(); i.src = e.style.backgroundImage.slice(5, -2); return i.decode(); }))); }", [x, data])
            low = p.evaluate("() => { const f = document.querySelector('.ft').getBoundingClientRect(); return f.bottom - document.querySelector('.p').getBoundingClientRect().height; }")
            if low > -40: print("NO CABE", name, low)
            f = OUT / f"{name}.png"; f.parent.mkdir(exist_ok=True); p.screenshot(path=str(f))
        # Foto de perfil: se ve en un círculo, así que el logo queda bien dentro
        logo = (render.WEB / "logo.svg").read_text(encoding="utf-8").replace("<svg ", '<svg width="600" height="432" ', 1)
        p.set_viewport_size({"width": 1080, "height": 1080})
        p.set_content('<style>*{margin:0}</style><div style="width:1080px;height:1080px;background:#0D0D0F;display:flex;'
                      f'align-items:center;justify-content:center">{logo}</div>')
        (OUT / "perfil").mkdir(exist_ok=True); p.screenshot(path=str(OUT / "perfil" / "perfil.png"))
        # Portadas de las destacadas: se ven en un círculo pequeño, así que solo un dibujo
        O = 'fill="none" stroke="#F0632F" stroke-width="26" stroke-linecap="round" stroke-linejoin="round"'
        icons = {"try_it": f'<path d="M-62 -92 L92 0 L-62 92 Z" {O}/>',
                 "real_strips": f'<path d="M-90 -60V100M0 -100V100M90 -60V100" {O}/>',
                 "clubs": f'<circle r="98" {O}/><path d="M-70 150H70" {O}/>',
                 "faq": f'<path d="M-58 -52A58 58 0 1 1 22 8Q0 20 0 48" {O}/><circle cy="108" r="17" fill="#F0632F"/>'}
        p.set_viewport_size({"width": 1080, "height": 1920})
        for n, d in icons.items():
            p.set_content(f'<style>*{{margin:0}}</style><svg width="1080" height="1920" viewBox="-540 -960 1080 1920" style="display:block;background:#0D0D0F">{d}</svg>')
            p.screenshot(path=str(OUT / "perfil" / f"destacada_{n}.png"))
        b.close()
        b = pw.chromium.launch(); p = b.new_page()                      # hoja A4 para salas (solo en modo normal hay PDF)
        p.goto(render.serve().replace("scene.html", "hoja.html"))
        (OUT / "salas").mkdir(exist_ok=True)
        for lang in ("es", "en"):
            p.evaluate("l => draw(l)", lang)
            p.pdf(path=str(OUT / "salas" / f"mixlight_salas_{lang}.pdf"), prefer_css_page_size=True, print_background=True)
            p.set_viewport_size({"width": 794, "height": 1123}); p.screenshot(path=str(HERE / "build" / f"hoja_{lang}.png"))
        b.close()
    print(len(POSTS), "imágenes y la foto de perfil")


if __name__ == "__main__":
    main()
