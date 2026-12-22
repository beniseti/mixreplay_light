r"""Imágenes de las publicaciones (1080 × 1440), historias (1080 × 1920) y foto de perfil.

    python marketing\mixlight\src\posts.py            todo
    python marketing\mixlight\src\posts.py --stills   antes, si cambian los escenarios: las fotos 3D (build/stills)
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE.parent
sys.path.insert(0, str(HERE))
import render  # noqa: E402
from reels import cam  # noqa: E402

SIM = "3D simulation"
WEB = "mixreplay.com/mixlight/ig"

# Fotos 3D: escenario, tema, beat, tonalidad (colores), cámara y tamaño
CLUB = cam([3, 1.55, 5.7], [3, 1.45, 0], 58)
RAVE = cam([5, 1.55, 8.4], [5, 1.7, 0], 58)
ROOM = cam([1.75, 1.45, 3.7], [1.75, 1.2, 0], 58)
TALL, WIDE = (1080, 1440), (920, 780)
STILLS = {
    "club_drop": ("club", "warehouse", 290.15, "5A", CLUB, TALL, False),
    "rave_drop": ("rave", "warehouse", 290.15, "1A", RAVE, TALL, False),
    "room_drop": ("room", "bedroom", 290.15, "8A", ROOM, TALL, False),
    "w_breakdown": ("club", "warehouse", 240.5, "7A", CLUB, WIDE, False),
    "w_buildup": ("club", "warehouse", 270.2, "7A", CLUB, WIDE, False),
    "w_blackout": ("club", "warehouse", 288.6, "7A", CLUB, WIDE, False),
    "w_drop": ("club", "warehouse", 290.12, "7A", CLUB, WIDE, False),
    "w_groove": ("club", "warehouse", 50.12, "7A", CLUB, WIDE, False),
    "v_mix_blackout": ("club", "warehouse", 288.6, "7A", CLUB, (520, 780), False),
    "v_sound_blackout": ("club", "warehouse", 288.6, "7A", CLUB, (520, 780), True),
    "s_room": ("room", "bedroom", 290.15, "8A", ROOM, (1080, 1920), False),
    "s_club": ("club", "warehouse", 290.15, "5A", CLUB, (1080, 1920), False),
    "s_rave": ("rave", "warehouse", 290.15, "1A", RAVE, (1080, 1920), False),
}

POSTS = {
    # Carrusel A: cómo lee el tema
    "posts/A_reads_the_track_1": {"t": "Your lights could know the drop is coming.", "big": 1, "map": None, "p": "This is what Mixlight sees in a techno track.", "n": "1/6"},
    "posts/A_reads_the_track_2": {"t": "Groove", "p": "Half the strip lights up on one beat and the other half on the next.", "ph": "w_groove", "n": "2/6", "sim": 1},
    "posts/A_reads_the_track_3": {"t": "Breakdown", "p": "The kick is gone, so only a few LEDs twinkle.", "ph": "w_breakdown", "n": "3/6", "sim": 1},
    "posts/A_reads_the_track_4": {"t": "Build-up", "p": "More LEDs switch on with every beat.", "ph": "w_buildup", "n": "4/6", "sim": 1},
    "posts/A_reads_the_track_5": {"t": "One beat before the drop", "p": "Everything goes dark.", "ph": "w_blackout", "n": "5/6", "sim": 1},
    "posts/A_reads_the_track_6": {"t": "Drop", "p": "Full colour on the first beat. See it on a set of yours, link in bio.", "ph": "w_drop", "n": "6/6", "sim": 1},
    # Carrusel B: tres sitios
    "posts/B_three_places_1": {"t": "Three places you could light with a few LED strips", "bg": "rave_drop", "big": 1, "n": "1/4"},
    "posts/B_three_places_2": {"t": "Your bedroom", "p": "3 strips, 1 controller", "bg": "room_drop", "n": "2/4"},
    "posts/B_three_places_3": {"t": "A small club", "p": "8 strips, 2 controllers", "bg": "club_drop", "n": "3/4"},
    "posts/B_three_places_4": {"t": "A party in the woods", "p": "8 strips, 2 controllers", "bg": "rave_drop", "n": "4/4"},
    # Carrusel C: qué necesitas
    "posts/C_what_you_need_1": {"t": "What you need to run Mixlight", "big": 1, "p": "Read this before you buy anything.", "bg": "room_drop", "n": "1/4"},
    "posts/C_what_you_need_2": {"t": "What you already have", "n": "2/4", "list": [["A Windows PC", "The one you DJ with."], ["Rekordbox 7", "Mixlight uses the analysis Rekordbox has already done."], ["Your DJ controller", "The lights follow the deck with the fader up."]]},
    "posts/C_what_you_need_3": {"t": "What you add", "n": "3/4", "list": [["12 V LED strips", "WS2811, up to 10 m per controller."], ["A Mixlight controller", "Runs up to 4 strips over Wi-Fi. Not on sale yet."], ["A 12 V power supply", "One for each controller."]]},
    "posts/C_what_you_need_4": {"t": "What you can do today, with none of that", "n": "4/4", "p": "Upload a set you have recorded and watch the lights Mixlight makes for it, in 3D. You need a free account.", "ph": "w_drop", "sim": 1},
    # Sueltos
    "posts/D_hello": {"t": "LED lights that follow the track you're playing.", "logo": 1, "foot": WEB},
    "posts/E_sound_vs_mixlight": {"t": "One beat before the drop", "p": "The mic still hears the noise riser. Mixlight knows it's time to go dark.", "two": [["v_sound_blackout", "Sound-activated"], ["v_mix_blackout", "Mixlight"]], "foot": SIM},
    "posts/F_try_your_set": {"t": "Got a recorded set? See its lights.", "big": 1, "foot": WEB, "list": [["Create a free account", "Confirm your email and you're in."], ["Upload the recording", "WAV, FLAC, MP3 or OGG. We use the last 15 minutes."], ["Watch it in 3D", "Your audio is deleted after 2 hours."]]},
    "posts/G_small_club": {"t": "Small club, eight strips, nobody on the light desk", "bg": "club_drop", "foot": SIM},
    # Historias (el hueco de abajo es para el sticker de enlace o encuesta)
    "historias/1_which_room": {"t": "Where would you put the first strip?", "bg": "s_room", "story": 1, "foot": SIM},
    "historias/2_try_it": {"t": "Upload a set. Watch its lights.", "p": "Free account, last 15 minutes of your recording.", "bg": "s_club", "story": 1, "foot": SIM},
    "historias/3_party": {"t": "Got a party coming up? Tell us about the place.", "bg": "s_rave", "story": 1, "foot": SIM},
}


def stills(pw):
    d = HERE / "build" / "stills"; d.mkdir(parents=True, exist_ok=True)
    for name, (stage, track, beat, key, c, size, dumb) in STILLS.items():
        start = 281 if beat > 281 else beat - 9
        reel = {"track": track, "key": key, "segments": [{"beats": (start, beat + .001), "stage": stage, "cam": (c, c), "dumb": dumb}], "texts": [], "sign": False}
        reel, dur, _ = render.resolve(reel)
        b, p = render.open_page(pw, size)
        p.evaluate("r => setup(r)", reel)
        p.evaluate("d => { document.getElementById('ov').style.display = 'none'; const n = Math.ceil(d * 30); for (let i = 0; i <= n; i++) frame(d * i / n); }", dur)
        p.screenshot(path=str(d / f"{name}.jpg"), type="jpeg", quality=93); b.close()
        print("foto", name, flush=True)


def main():
    from playwright.sync_api import sync_playwright
    data = json.loads((HERE / "build" / "warehouse.json").read_text(encoding="utf-8"))
    with sync_playwright() as pw:
        if "--stills" in sys.argv or not (HERE / "build" / "stills").exists():
            stills(pw)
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
        bars = '<div style="width:1080px;height:1080px;background:%s;display:flex;align-items:center;justify-content:center;gap:44px">%s</div>'
        bar = '<i style="width:74px;height:%dpx;border-radius:37px;background:#F0632F"></i>'
        p.set_viewport_size({"width": 1080, "height": 1080})
        p.set_content("<style>*{margin:0}</style>" + bars % ("#0D0D0F", "".join(bar % h for h in (230, 500, 330, 170))))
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
