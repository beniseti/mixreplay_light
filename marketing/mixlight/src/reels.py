"""Guion de cada reel: trozos del tema, escenario, cámara y textos. Los tiempos van en beats del tema.

Un trozo = {"beats": (desde, hasta), "stage": club|rave|room, "cam": (inicio, fin)}; «dumb» = la tira que
solo reacciona al sonido, para comparar. «key» = tonalidad de la que salen los colores (paleta de la app). Cámara: p = posición (x, altura, fondo) en metros, t = adónde mira, f = ángulo.
"""
URL = "<b>mixreplay.com/mixlight/ig</b><br>Free account. Watch in the browser."

def cam(p, t, f=60): return {"p": p, "t": t, "f": f}

CLUB_IN = (cam([3, 1.6, 6.6], [3, 1.6, 0], 62), cam([3, 1.55, 5.0], [3, 1.6, 0], 62))
CLUB_CLOSE = (cam([3, 1.5, 5.0], [3, 1.6, 0], 62), cam([3, 1.5, 4.2], [3, 1.6, 0], 66))
CLUB_SIDE = (cam([5.4, 1.5, 5.6], [2.4, 1.5, 0.4], 62), cam([4.6, 1.5, 5.2], [2.7, 1.5, 0.4], 62))
CLUB_LEFT = (cam([.7, 1.7, 5.4], [3.3, 1.5, 0.4], 62), cam([1.3, 1.6, 4.9], [3.1, 1.5, 0.4], 62))
RAVE_IN = (cam([5, 1.6, 9.4], [5, 2.0, 0], 58), cam([5, 1.55, 7.2], [5, 2.0, 0], 58))
RAVE_CLOSE = (cam([5, 1.55, 7.2], [5, 2.0, 0], 58), cam([5, 1.5, 6.2], [5, 2.0, 0], 62))
RAVE_SIDE = (cam([8.6, 1.6, 7.6], [4.4, 1.7, 1.2], 58), cam([7.6, 1.6, 7.2], [4.6, 1.7, 1.2], 58))
ROOM_IN = (cam([1.75, 1.5, 3.9], [1.75, 1.25, 0], 58), cam([1.75, 1.45, 3.2], [1.75, 1.3, 0], 60))
ROOM_CLOSE = (cam([1.75, 1.45, 3.2], [1.75, 1.3, 0], 60), cam([1.75, 1.4, 2.8], [1.75, 1.35, 0], 64))
ROOM_SIDE = (cam([2.9, 1.5, 2.9], [1.4, 1.2, 0], 62), cam([2.6, 1.45, 2.8], [1.5, 1.25, 0], 62))

REELS = {
    # 1 · Comparación: el mismo trozo con una tira que reacciona al sonido y con Mixlight
    "01_same_drop": {
        "cover": ("293.1-1", "Sound-activated lights vs Mixlight"),
        "track": "warehouse",
        "segments": [{"beats": (285, 301), "stage": "club", "cam": CLUB_IN, "dumb": True},
                     {"beats": (277, 305), "stage": "club", "cam": CLUB_IN},
                     {"beats": (305, 312), "stage": "club", "cam": CLUB_CLOSE}],
        "texts": [("0", "297-0", 360, "Sound-activated lights only notice the drop after it hits.", ""),
                  ("1", "287-1", 360, "Now the same strips with Mixlight.", ""),
                  ("288-1", "289-1", 360, "Blackout.", "ac"),
                  ("290-1", "302-1", 360, "It read the track first, so it saw the drop coming.", "")],
        "card": "305-2", "cta": "See it on your own set.",
    },
    # 2 · DJ particular
    "02_bedroom": {
        "cover": ("289.1-1", "Bedroom drop with 3 LED strips"),
        "track": "bedroom",
        "segments": [{"beats": (273, 289), "stage": "room", "cam": ROOM_IN},
                     {"beats": (289, 305), "stage": "room", "cam": ROOM_CLOSE},
                     {"beats": (305, 312), "stage": "room", "cam": ROOM_SIDE}],
        "sign": False,
        "texts": [("0", "281-0", 330, "Your bedroom, four bars before the drop.", ""),
                  ("289-1", "297-1", 330, "3 LED strips behind the desk.", ""),
                  ("297-1", "305-1", 330, "The lights follow the track you're playing.", "")],
        "card": "305-2", "cta": "Try it with a set you've already recorded.",
    },
    # 3 · Club pequeño
    "03_small_club": {
        "key": "5A",
        "cover": ("290.1-3", "Small club, no lighting tech"),
        "track": "warehouse",
        "segments": [{"beats": (49, 57), "stage": "club", "cam": CLUB_SIDE},
                     {"beats": (97, 105), "stage": "club", "cam": CLUB_IN},
                     {"beats": (277, 289), "stage": "club", "cam": CLUB_LEFT},
                     {"beats": (289, 303), "stage": "club", "cam": CLUB_CLOSE},
                     {"beats": (303, 310), "stage": "club", "cam": CLUB_CLOSE}],
        "texts": [("0", "57-0", 360, "Small club. Nobody on the lights tonight.", ""),
                  ("1", "105-1", 360, "Breakdown: only a few lights twinkle.", ""),
                  ("2", "288-2", 360, "Build-up: the strips speed up.", ""),
                  ("290-3", "303-3", 360, "Drop. The DJ hasn't touched a single light.", "")],
        "card": "303-4", "cta": "Lights for rooms without a lighting tech.",
    },
    # 4 · Fiesta alternativa: esperar al apagón
    "04_blackout": {
        "key": "1A",
        "cover": ("289.1-1", "The one beat of darkness"),
        "track": "warehouse",
        "segments": [{"beats": (265, 289), "stage": "rave", "cam": RAVE_IN},
                     {"beats": (289, 305), "stage": "rave", "cam": RAVE_CLOSE},
                     {"beats": (305, 312), "stage": "rave", "cam": RAVE_SIDE}],
        "texts": [("0", "277-0", 330, "Wait for the one beat of darkness.", ""),
                  ("285-0", "286-0", 330, "3", "ac"), ("286-0", "287-0", 330, "2", "ac"), ("287-0", "288-0", 330, "1", "ac"),
                  ("291-1", "305-1", 330, "8 strips, 2 controllers, a clearing in the woods.", "")],
        "card": "305-2", "cta": "Planning a party? See the lights first.",
    },
    # 5 · Cómo funciona, con el mapa del tema
    "05_track_map": {
        "key": "2A",
        "cover": ("289.1-3", "How the lights know the drop"),
        "track": "warehouse", "map": 1230, "mapBeats": (225, 353),
        "segments": [{"beats": (241, 249), "stage": "club", "cam": CLUB_IN},
                     {"beats": (261, 269), "stage": "club", "cam": CLUB_SIDE},
                     {"beats": (281, 289), "stage": "club", "cam": CLUB_IN},
                     {"beats": (289, 305), "stage": "club", "cam": CLUB_CLOSE},
                     {"beats": (305, 312), "stage": "club", "cam": CLUB_CLOSE}],
        "texts": [("0", "249-0", 330, "How do the lights know the drop is coming?", ""),
                  ("1", "269-1", 330, "Rekordbox has already mapped your track.", ""),
                  ("2", "288-2", 330, "Mixlight reads that map while you play.", ""),
                  ("290-3", "305-3", 330, "Each part gets its own light, on the beat.", "")],
        "card": "305-4", "cta": "No programming track by track.",
    },
    # 6 · Tres sitios, el mismo tema
    "06_three_rooms": {
        "key": "4A",
        "cover": ("293.1-1", "One drop, three places"),
        "track": "warehouse",
        "segments": [{"beats": (281, 293), "stage": "room", "cam": ROOM_IN},
                     {"beats": (293, 301), "stage": "club", "cam": CLUB_CLOSE},
                     {"beats": (301, 309), "stage": "rave", "cam": RAVE_CLOSE},
                     {"beats": (309, 313), "stage": "room", "cam": ROOM_SIDE},
                     {"beats": (313, 317), "stage": "club", "cam": CLUB_SIDE},
                     {"beats": (317, 324), "stage": "rave", "cam": RAVE_SIDE}],
        "sign": False,
        "texts": [("0", "289-0", 330, "One drop in three places.", ""),
                  ("290-0", "293-0", 330, "Your bedroom.", ""), ("1", "301-1", 330, "A small club.", ""),
                  ("2", "309-2", 330, "A party in the woods.", ""),
                  ("3", "317-4", 330, "Which one would you light first?", "")],
        "card": "317-5", "cta": "Move the strips around in the browser.",
    },
}
