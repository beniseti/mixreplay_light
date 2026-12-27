"""Medidas del equipo (metros), comunes a la escena (gear.json) y a los dibujos de las pantallas y las carátulas.

Equipo genérico de diseño propio, sin marca. En cada aparato, x hacia la derecha del DJ e y hacia el público."""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
TABLE = 1.40
CDJ = {"w": .33, "d": .45, "h": .108, "jog": [0, -.05], "R": .102, "lcd": .036,
       "screen": {"y0": .072, "z0": .010, "y1": .205, "z1": .066, "w": .232, "sw": .205, "m": .012},
       "play": [-.137, -.187], "cue": [-.137, -.142], "br": .0155, "tempo": {"x": .138, "y": -.115, "len": .115},
       "hot": {"x0": -.105, "dx": .030, "y": .066 - .006, "w": .023, "h": .011}, "small": [[-.137, -.055], [-.137, -.025], [-.137, .005], [.138, -.025], [.138, .0]], "sel": [.140, .155]}
CH = [-.128, -.074, -.020, .034]
MIX = {"w": .33, "d": .45, "h": .100, "ch": CH, "knobs": {"trim": .188, "hi": .146, "mid": .108, "low": .070, "color": .022}, "kr": .0105, "cue": -.018,
       "fader": {"y": -.105, "len": .078}, "xf": {"x": -.047, "y": -.196, "len": .07}, "meter": {"dx": .024, "y0": .056, "y1": .182, "w": .006},
       "fx": {"x": .115, "scr": [.158, .062, .036], "knobs": [[.115, .105, .013], [.115, .058, .013], [.115, .005, .017]], "on": [.115, -.062, .017], "small": [[.09, -.12], [.115, -.12], [.14, -.12], [.09, -.15], [.115, -.15], [.14, -.15]]}}
POS = {"cdj1": [-.365, 1.50, 0], "mix": [0, 1.50, 0], "cdj2": [.365, 1.50, 0]}
LAPTOP = {"at": [-.83, 1.63, TABLE + .13], "rot": .36, "w": .34, "d": .235, "open": 1.95}      # giro hacia el DJ y apertura de la tapa (rad)
EYE = {"from": [0, .70, 2.03], "pitch": -14, "fov": 84, "size": [2600, 1620]}
json.dump({"TABLE": TABLE, "CDJ": CDJ, "MIX": MIX, "POS": POS, "LAPTOP": LAPTOP, "EYE": EYE}, open(HERE / "build/gear.json", "w"))
