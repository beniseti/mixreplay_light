"""Guion de cada reel: trozos del tema, escenario, cámara y textos. Los tiempos van en beats del tema.

Un trozo = {"beats": (desde, hasta), "stage": disco|club|rave|room (los de ejemplo de la web), "cam": (inicio, fin)}; «dumb» = la tira que
solo reacciona al sonido, para comparar. «key» = tonalidad de la que salen los colores (paleta de la app). Cámara: p = posición (x, altura, fondo) en metros, t = adónde mira, f = ángulo.
"""
import math

URL = "<b>mixreplay.com/mixlight/ig</b><br>Free account. Watch in the browser."

def cam(p, t, f=60): return {"p": p, "t": t, "f": f}


def orbit(t, dist, up, turn=0, f=62):
    """Cámara alrededor de un punto: distancia (m), altura y giro en grados, como la vista 3D de la web."""
    a, b = math.radians(up), math.radians(turn)
    return cam([t[0] + dist * math.cos(a) * math.sin(b), t[1] + dist * math.sin(a), t[2] + dist * math.cos(a) * math.cos(b)], list(t), f)


# Escenarios de la web, siempre lo bastante lejos para que se reconozca el sitio (pedido del usuario)
DISCO, CLUB, RAVE, ROOM = (7, 1.6, 3.4), (11, 2.2, 6.2), (13, 2.8, 5.2), (1.75, 1.05, 1.3)
DISCO_WIDE = (orbit(DISCO, 17, 24), orbit(DISCO, 15, 21))
DISCO_NEAR = (orbit(DISCO, 15, 21), orbit(DISCO, 13.5, 18))
DISCO_SIDE = (orbit(DISCO, 16.5, 24, 34), orbit(DISCO, 15.5, 22, 24))
DISCO_LEFT = (orbit(DISCO, 16.5, 24, -34), orbit(DISCO, 15.5, 22, -24))
CLUB_WIDE = (orbit(CLUB, 25, 26), orbit(CLUB, 21.5, 21))
CLUB_NEAR = (orbit(CLUB, 21.5, 21), orbit(CLUB, 19.5, 18))
CLUB_SIDE = (orbit(CLUB, 24, 25, 28), orbit(CLUB, 22, 23, 18))
RAVE_WIDE = (orbit(RAVE, 24.5, 17), orbit(RAVE, 21, 13))
RAVE_NEAR = (orbit(RAVE, 21, 13), orbit(RAVE, 19, 11))
RAVE_SIDE = (orbit(RAVE, 22, 14, -10), orbit(RAVE, 20.5, 12, -3))
ROOM_WIDE = (orbit(ROOM, 5.4, 29), orbit(ROOM, 4.9, 23))
ROOM_NEAR = (orbit(ROOM, 4.9, 23), orbit(ROOM, 4.6, 19))
ROOM_SIDE = (orbit(ROOM, 5.2, 27, 26), orbit(ROOM, 5.0, 24, 16))


def seg(a, b, stage, cam, **k): return {"beats": (a, b), "stage": stage, "cam": cam, **k}


REELS = {
    # 1 · Comparación: el mismo trozo con una tira que reacciona al sonido y con Mixlight
    "01_same_drop": {
        "cover": ("293.1-1", "Sound-activated lights vs Mixlight"),
        "track": "warehouse",
        "segments": [seg(285, 301, "disco", DISCO_WIDE, dumb=True), seg(277, 305, "disco", DISCO_WIDE), seg(305, 312, "disco", DISCO_NEAR)],
        "texts": [("0", "297-0", 330, "Sound-activated lights only notice the drop after it hits.", ""),
                  ("1", "287-1", 330, "Now the same strips with Mixlight.", ""),
                  ("288-1", "289-1", 330, "Blackout.", "ac"),
                  ("290-1", "302-1", 330, "It read the track first, so it saw the drop coming.", "")],
        "card": "305-2", "cta": "See it on your own set.",
    },
    # 2 · DJ particular
    "02_bedroom": {
        "cover": ("289.1-1", "Bedroom drop with 3 LED strips"),
        "track": "bedroom",
        "segments": [seg(273, 289, "room", ROOM_WIDE), seg(289, 305, "room", ROOM_NEAR), seg(305, 312, "room", ROOM_SIDE)],
        "texts": [("0", "281-0", 330, "Your bedroom, four bars before the drop.", ""),
                  ("289-1", "297-1", 330, "Two LED strips and a ring behind the desk.", ""),
                  ("297-1", "305-1", 330, "You mix as usual. The computer runs the lights.", "")],
        "card": "305-2", "cta": "Try it with a set you've already recorded.",
    },
    # 3 · Club pequeño
    "03_small_club": {
        "cover": ("290.1-3", "Small club, no lighting tech"), "key": "5A",
        "track": "warehouse",
        "segments": [seg(49, 57, "disco", DISCO_SIDE), seg(97, 105, "disco", DISCO_WIDE), seg(277, 289, "disco", DISCO_LEFT),
                     seg(289, 303, "disco", DISCO_NEAR), seg(303, 310, "disco", DISCO_NEAR)],
        "texts": [("0", "57-0", 330, "Small club. Nobody on the lights tonight.", ""),
                  ("1", "105-1", 330, "Breakdown: only a few lights twinkle.", ""),
                  ("2", "288-2", 330, "Build-up: the strips speed up.", ""),
                  ("290-3", "303-3", 330, "Drop. The DJ is mixing, the computer runs the lights.", "")],
        "card": "303-4", "cta": "Lights for rooms without a lighting tech.",
    },
    # 4 · Fiesta alternativa: esperar al apagón
    "04_blackout": {
        "cover": ("289.1-1", "The one beat of darkness"), "key": "1A",
        "track": "warehouse",
        "segments": [seg(265, 289, "rave", RAVE_WIDE), seg(289, 305, "rave", RAVE_NEAR), seg(305, 312, "rave", RAVE_SIDE)],
        "texts": [("0", "277-0", 330, "Wait for the one beat of darkness.", ""),
                  ("285-0", "286-0", 330, "3", "ac"), ("286-0", "287-0", 330, "2", "ac"), ("287-0", "288-0", 330, "1", "ac"),
                  ("291-1", "305-1", 330, "LED strips, a sound system and some trees.", "")],
        "card": "305-2", "cta": "Planning a party? See the lights first.",
    },
    # 5 · Cómo funciona, con el mapa del tema, en el club de dos plantas
    "05_track_map": {
        "cover": ("289.1-3", "How the lights know the drop"), "key": "2A",
        "track": "warehouse", "map": 1370, "mapBeats": (225, 353),
        "segments": [seg(241, 249, "club", CLUB_WIDE), seg(261, 269, "club", CLUB_SIDE), seg(281, 289, "club", CLUB_WIDE),
                     seg(289, 305, "club", CLUB_NEAR), seg(305, 312, "club", CLUB_NEAR)],
        "texts": [("0", "249-0", 330, "How do the lights know the drop is coming?", ""),
                  ("1", "269-1", 330, "Mixlight has the whole track, start to finish.", ""),
                  ("2", "288-2", 330, "Your DJ software tells it where you are.", ""),
                  ("290-3", "305-3", 330, "Rekordbox, Serato DJ, Mixxx or VirtualDJ.", "")],
        "card": "305-4", "cta": "No programming track by track.",
    },
    # 6 · Cuatro sitios, el mismo tema
    "06_four_places": {
        "cover": ("293.1-1", "One drop, four places"), "key": "4A",
        "track": "warehouse",
        "segments": [seg(281, 293, "room", ROOM_WIDE), seg(293, 301, "disco", DISCO_WIDE), seg(301, 309, "club", CLUB_WIDE),
                     seg(309, 317, "rave", RAVE_WIDE), seg(317, 324, "rave", RAVE_NEAR)],
        "texts": [("0", "289-0", 330, "One drop in four places.", ""),
                  ("290-0", "293-0", 330, "Your bedroom.", ""), ("1", "301-1", 330, "A small club.", ""),
                  ("2", "309-2", 330, "Two floors.", ""), ("3", "317-3", 330, "A party in the woods.", "")],
        "card": "317-4", "cta": "Which one would you light first?",
    },
}
