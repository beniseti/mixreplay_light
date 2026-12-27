"""Hoja de montaje de un presupuesto de la tienda (pedido del usuario, 25 diciembre 2026): qué imprimir y cómo, qué
tira LED cortar, qué cables preparar, las notas de corriente y las pruebas que tocan con lo que ha pedido el cliente.

:func:`sheet` devuelve secciones; :func:`as_text` y :func:`as_html` las pintan. Van en el correo de cada presupuesto
nuevo y en ``/mixlight/admin/costes/hoja/<id>``, para imprimirla. Solo las ve el administrador, siempre en español.

Una sección es ``{"title", "level", "text": [párrafos], "table": (cabecera, filas) | None, "items": [...], "check"}``.
Las cuentas de corriente son las de ``docs/luces/corriente_mixlight.md``: **calculadas, sin medir en las tiras**. Una forma u
opción nueva en la tienda necesita aquí su prueba (:func:`_order_tests`).
"""
from __future__ import annotations

import math
import re
from html import escape

from . import print_plan
from .shop_pricing import FIRMWARE_WATTS, IDLE_W_PER_PIXEL

VOLTS = 12.0
STRIP_WATTS = 36.0                  # límite de cada salida (POWER_MAX_STRIP_WATTS de config.h)
BOARD_WATTS = 1.0                   # lo que gasta el ESP32
PINS = (32, 33, 27, 14)             # salidas TIRA 1-4 (DEFAULT_PINS)
BOOT = ("1 punto rojo", "2 puntos verdes", "3 puntos azules", "4 puntos blancos")     # bootAnimation
OWN_WIFI_BOARDS = 8                 # las que caben en la Wi-Fi que crea una placa
ROLL_M = 5.0                        # rollo de tira LED

# Cable de 3 hilos de AWG22, el que hay: uno hasta 2,5 m y dos iguales hasta 5 m
ONE_CABLE_M, MAX_CABLE_M = 2.5, 5.0
OHM_PER_M, OHM_CONTACTS, OHM_FUSE = 0.055, 0.0235, 0.035       # un hilo, sus contactos y el fusible de la salida
MAX_GROUND_V = 0.5                  # lo que puede subir la masa de la tira sin que el WS2811 lea mal los datos


def num(v: float, digits: int = 2) -> str:
    return f"{round(v, digits):g}".replace(".", ",")


def _n(n: int, one: str, many: str) -> str:
    return f"{n} {one if n == 1 else many}"


def _section(title: str, *text: str, table=None, items=(), check: bool = False, level: int = 2) -> dict:
    return {"title": title, "level": level, "text": list(text), "table": table, "items": list(items), "check": check}


# ------------------------------------------------------------------ cuentas
def strip_amps(row: dict) -> float:
    """Lo más que pide una tira: lo que deja pasar su salida y lo que gastan sus chips en reposo."""
    return (min(row["watts"], STRIP_WATTS) + row["pixels"] * IDLE_W_PER_PIXEL) / VOLTS


def ground_rise(amps: float, metres: float, cables: int) -> float:
    """Voltios que sube la masa de la tira sobre la de la placa."""
    return amps * (OHM_PER_M * metres + OHM_CONTACTS) / cables


def wiring(strip: dict, row: dict) -> dict:
    """Cable de una tira: metros hasta la placa y entre partes, cuántos cables iguales hacen falta y los metros que
    salen en total. ``planned`` = la distancia viene del plano del Configurador."""
    way = print_plan._num(row.get("wire_m"), 2.0)
    gaps = (row["segments"] - 1) * print_plan._num(row.get("gap_cm"), 0) / 100
    # Las tiras de más de 2,5 m piden algo más de 3 A: con un cable de casi 2,5 m también se pasan
    one = way + gaps <= ONE_CABLE_M + 1e-9 and ground_rise(strip_amps(row), way + gaps, 1) <= MAX_GROUND_V
    n = 1 if one else 2
    return {"way": way, "gaps": gaps, "cables": n, "total": n * (way + gaps), "far": way + gaps > MAX_CABLE_M + 1e-9,
            "planned": print_plan._num(strip.get("wire_cm"), 0) > 0}


def strip_power(row: dict, wire: dict) -> dict:
    """Una tira sola en blanco: amperios, % de brillo que le deja su salida y lo que se tiene que medir en el cable."""
    amps = strip_amps(row)
    ground = ground_rise(amps, wire["way"] + wire["gaps"], wire["cables"])
    return {"amps": amps, "white": min(100, int(100 * STRIP_WATTS / math.ceil(row["watts"]))) if row["watts"] else 100,
            "ground": ground, "start": VOLTS - 2 * ground - amps * OHM_FUSE}


def board_power(rows: list[dict]) -> dict:
    """Un controlador con todo en blanco: como :c:func:`rl::powerScale`, primero cada salida y luego el total."""
    led, idle = sum(min(r["watts"], STRIP_WATTS) for r in rows), sum(r["pixels"] for r in rows) * IDLE_W_PER_PIXEL
    watts = min(led + idle, FIRMWARE_WATTS)
    return {"watts": watts + BOARD_WATTS, "amps": (watts + BOARD_WATTS) / VOLTS,
            "limited": led + idle > FIRMWARE_WATTS or any(r["watts"] > STRIP_WATTS for r in rows),
            "white": min(100, int(100 * (FIRMWARE_WATTS - idle) / led)) if led else 100}


def rolls(cuts: list[float]) -> int:
    """Rollos de 5 m para sacar esos trozos (m) sin empalmes: cada uno, en el primer rollo donde cabe."""
    left: list[float] = []
    for cut in sorted(cuts, reverse=True):
        k = next((i for i, v in enumerate(left) if v >= cut - 1e-9), None)
        if k is None:
            left.append(max(ROLL_M, cut) - cut)
        else:
            left[k] -= cut
    return len(left)


def _name(row: dict) -> str:
    if row["shape"] == "text":
        return f"texto «{row['text']}»"
    return f"{print_plan.SHAPES.get(row['shape'], row['shape'])}, {num(row['length_cm'])} cm"


def _bends(strip: dict, row: dict) -> bool:
    return row["shape"] not in ("line", "vline", "text") and not (
        row["shape"] == "chain" and all(p.get("kind") == "line" for p in strip.get("pieces") or []))


def _listed(ns) -> str:
    ns = [str(n) for n in ns]
    return ("la tira " if len(ns) == 1 else "las tiras ") + (" y ".join([", ".join(ns[:-1]), ns[-1]]) if len(ns) > 1 else ns[0])


# ------------------------------------------------------------------ secciones
def _order(result: dict, note: str | None) -> list[dict]:
    what = "Solo los perfiles impresos." if result.get("only_profiles") else \
        f"{_n(len(result['controllers']), 'controlador', 'controladores')} · {result['strip_type']['label']}"
    items = [f"Tira {r['index']}: {_name(r)}" + ("" if r["printed"] or r["shape"] == "text" else ", perfil de aluminio")
             + (f" (controlador {r['controller']})" if r.get("controller") else "") for r in result["strips"]]
    out = [_section("Nota del cliente", note)] if note else []
    out.append(_section("Lo que ha pedido", what, items=items))
    warnings = [w["message"].format(**w["params"]) for w in result.get("warnings") or []]
    return out + ([_section("Avisos", items=warnings)] if warnings else [])


def _folder(piece: str) -> str:
    """Dónde está el STL de una pieza, dentro de ``stl_luces``."""
    letters = {"cuerpo": "cuerpos_negros", "difusor_04": "difusores_04_mas_luz"}
    if m := re.fullmatch(r"\w+?_(cuerpo|difusor_04)", piece):
        return "letras_led_v7/" + letters[m[1]]
    if piece == "tapon" or piece.startswith("puente_"):
        return "letras_led_v7/union"
    kinds = {"difusor": "3_difusores", "embellecedor": "4_embellecedores", "gancho": "5_ganchos", "tapon": "6_tapones"}
    sub = "1_base" if piece.startswith("vertical_base") else kinds.get(piece.split("_")[0], "2_modulos")
    if m := re.fullmatch(r"embellecedor_union_(\w+?)_a_(\w+)", piece):
        sub += "" if m[1] == m[2] == "recto" else f"/uniones_desde_{m[1]}"
    return "juego_actual_15cm/" + sub


def _printing(layout, result: dict) -> list[dict]:
    plan = print_plan.plan(layout, result)
    if not plan["items"]:
        return [_section("Piezas que hay que imprimir", "Nada que imprimir.", *plan["notes"])]
    black, white = plan["grams"] - plan["diffuser_grams"], plan["diffuser_grams"]
    texts = [r["text"] for r in result["strips"] if r["shape"] == "text"]
    bars = any("difusor_B" in x["id"] for x in plan["items"])       # lo de los difusores B no es para las letras
    how = [f"{plan['printer']}, perfil «{plan['preset']}» y {plan['filament']}, sin cambiar nada."]
    if bars:
        how += [f"Los difusores B, aparte: perfil «{plan['diffuser_preset']}» y relleno al {plan['diffuser_infill'][:-1]} % (Bambu Studio "
                "pide cambiar el patrón: di que sí), con la cara lisa sobre la cama."]
    how += [f"Estructura: {num(black, 0)} g. Difusores, en PLA blanco: {num(white, 0)} g.",
            "Deja cada pieza como sale del STL, sin girarla ni ponerle soportes: así están calculados los tiempos."]
    if bars:
        how += ["Si estrenas filamento, imprime antes dos módulos rectos, un «difusor_B_recto» y un "
                "«embellecedor_union_recto_a_recto», y comprueba que todo encaja con clic y que el difusor entra.",
                "No mezcles piezas de juegos anteriores: los difusores B no casan con los de antes."]
    if texts:
        how.append("Letras (" + " y ".join(f"«{t}»" for t in texts) + "): si es la primera vez, imprime antes la probeta de "
                   "«letras_led_v7/1_probar_primero». Los puentes unen las letras, con el cable por dentro; el largo es orientativo, "
                   "para 8 mm entre letra y letra. Los tapones cierran los agujeros laterales que sobran.")
    out = [_section(f"Piezas que hay que imprimir: {plan['qty']} · {print_plan.duration(plan['minutes'])} · {num(plan['grams'])} g",
                    *plan["notes"], items=how)]
    folders: dict[str, list[dict]] = {}
    for x in plan["items"]:
        folders.setdefault(_folder(x["id"]), []).append(x)
    for folder, pieces in folders.items():
        out.append(_section(f"Carpeta {folder}", level=3, items=[
            f"{x['qty']} × {x['label']} [{x['id']}]" + ("" if x["min"] is None else
            f": {print_plan.duration(x['total_min'])}, {num(x['total_g'])} g") for x in pieces]))
    out[-1]["after"] = ("El tiempo es aproximado, de una sola impresora y sin contar lo que tarda en calentarse y nivelar "
                        "en cada placa.")
    return out


def _leds(strips: list[dict], result: dict) -> list[dict]:
    rows, cuts = [], []
    for s, r in zip(strips, result["strips"]):
        n = r["segments"] if r["gap_cm"] > 0 else 1
        cuts += [r["length_cm"] / n / 100] * n
        rows.append([f"Tira {r['index']}", f"{n} trozos de {num(r['length_cm'] / n, 1)} cm" if n > 1 else f"{num(r['length_cm'])} cm",
                     num(r["leds"]), num(r["pixels"])])
    st, metres = result["strip_type"], sum(cuts)
    text = [f"{st['label']}: {num(metres)} m, que salen de {_n(rolls(cuts), 'rollo', 'rollos')} de {num(ROLL_M)} m sin empalmes.",
            f"Corta solo por las marcas de la tira, cada {num(st['cut_cm'], 1)} cm. Los datos entran por DIN: la flecha "
            "impresa sale del cable y sigue hacia el final."]
    bent = [r["index"] for s, r in zip(strips, result["strips"]) if _bends(s, r)]
    if bent:
        text.append(f"En {_listed(bent)} hay curvas o esquinas, y la tira no se dobla de canto: ahí va en trozos soldados "
                    "(+12, datos y GND), siempre en el sentido de la flecha.")
    letters = [r["index"] for r in result["strips"] if r["shape"] == "text"]
    if letters:
        text.append(f"En {_listed(letters)} el largo es la suma de los trazos de las letras: cada trazo es un trozo, y se une "
                    "al siguiente con cable por dentro. El orden y el sentido van grabados en el fondo: 1, 2, 3 y flechas.")
    return [_section(f"Tira LED: {num(metres)} m", *text, table=(["Tira", "Cortar", "LED", "Puntos de luz"], rows))]


def _cables(rows: list[tuple[dict, dict, int]], result: dict) -> list[dict]:
    table = []
    for r, w, out in rows:
        table.append([f"Tira {r['index']}", f"Controlador {r['controller']}, TIRA {out}", f"{num(w['way'])} m",
                      f"{r['segments'] - 1} de {num(r['gap_cm'])} cm" if w["gaps"] else "–",
                      f"{w['cables']}", f"{num(w['total'])} m"])
    total = sum(w["total"] for _r, w, _o in rows)
    text = [f"Cable de 3 hilos de AWG22: {num(total, 1)} m en total. Un cable hasta {num(ONE_CABLE_M)} m, contando el que une las "
            f"partes (2,3 m si la tira pasa de 2,5), y dos cables iguales hasta {num(MAX_CABLE_M)} m."]
    double = [r["index"] for r, w, _o in rows if w["cables"] > 1]
    if double:
        sold = next((x["qty"] for x in result["lines"] if x["key"] == "part:cable"), 0)
        text.append(f"Con dos cables: {_listed(double)}. Los dos salen de la misma borna y van a la misma tira. Del segundo "
                    "solo se conectan +12 y GND, también entre las partes; su hilo de datos se corta y se aísla en las dos puntas."
                    + (f" En el presupuesto van {num(sold, 1)} m de cable." if sold and sold < total - 0.05 else ""))
    far = [r["index"] for r, w, _o in rows if w["far"]]
    if far:
        text.append(f"OJO: {_listed(far)} pasa de {num(MAX_CABLE_M)} m. Hay que acercar el controlador antes de montar.")
    guess = [r["index"] for r, w, _o in rows if not w["planned"]]
    if guess:
        text.append(f"Sin distancia en el plano: {_listed(guess)}. Los metros son el mínimo de la tienda; pregunta al cliente "
                    "dónde irá el controlador antes de cortar.")
    return [_section(f"Cables: {num(total, 1)} m", *text,
                     table=(["Tira", "Dónde se conecta", "Hasta la placa", "Entre partes", "Cables", "Total"], table))]


def _material(result: dict) -> list[dict]:
    lines = {x["key"]: x for x in result["lines"]}
    qty = lambda key: lines[key]["qty"] if key in lines else 0  # noqa: E731
    supplies: dict[float, int] = {}
    for c in result["controllers"]:
        if c.get("psu_watts"):
            supplies[c["psu_watts"]] = supplies.get(c["psu_watts"], 0) + 1
    n = len(result["controllers"])
    items = [f"{_n(n, 'controlador', 'controladores')}: placa de 80 W, ESP32 y 74AHCT125 en su zócalo"]
    items += [f"{_n(k, 'fuente', 'fuentes')} de 12 V y {num(w)} W, con marcado CE, protección contra cortos y clavija de 5,5 × 2,1 mm"
              + (" (Mean Well GST90A12-P1J)" if w == 80 else "") for w, k in sorted(supplies.items())]
    items += [f"{num(qty(key))} × {what}" for key, what in (
        ("part:mic", "micrófono MAX9814"), ("part:connector", "pareja de conectores JST-SM de 3 pines")) if qty(key)]
    skip = {"part:mic", "part:connector", "part:cable"}
    items += [f"{num(x['qty'])} {'m de' if x['unit'] == 'm' else '×'} {x['label']}" for x in result["lines"]
              if x["kind"] in ("finish", "cable") and x["key"].startswith("part:") and x["key"] not in skip]
    return [_section("Lo demás", items=items)]


def _current(boards: dict[int, list], result: dict, doc_url: str) -> list[dict]:
    table = []
    for c in result["controllers"]:
        own = boards.get(c["index"], [])
        p = board_power([r for r, _w, _o in own])
        low = [f"tira {r['index']}, al {strip_power(r, w)['white'] * p['white'] // 100} %" for r, w, _o in own if r["watts"] > STRIP_WATTS]
        table.append([f"Controlador {c['index']}", f"{num(c['meters'])} m", f"{num(p['watts'], 0)} W = {num(p['amps'], 1)} A",
                      f"{p['white']} %" + (f" ({'; '.join(low)})" if low else ""), f"{num(c['psu_watts'])} W" if c.get("psu_watts") else "sin fuente"])
    notes = [
        "Conecta y desconecta siempre con la fuente desenchufada. Los 12 V, solo al final.",
        "+12 con +12, GND con GND y datos con DIN. No te fíes del color de los hilos: compruébalo con el polímetro. 12 V por "
        "el hilo de datos estropean la placa.",
        f"Cada salida da como mucho 3 A ({num(STRIP_WATTS)} W) y la placa entera {num(FIRMWARE_WATTS)} W: el programa baja solo el "
        "brillo del blanco. No juntes dos salidas ni pongas dos tiras en una.",
        f"La masa de la tira no puede subir más de {num(MAX_GROUND_V)} V sobre la de la placa. Si sube más, parpadea: acorta el "
        "cable o pon el segundo.",
        "El segundo cable sale de la misma borna que el primero. Directo a la fuente se salta el fusible.",
        "Si una tira lleva un solo cable, aísla por separado los dos hilos sueltos que trae: tienen 12 V.",
        "La clavija de la fuente es de 5,5 × 2,1 mm. Una de 2,5 mm entra floja y se calienta.",
        "Los hilos, bien apretados en la borna y sin pelos fuera. Tira de cada uno: no debe salir.",
        "Al ESP32 le llegan 5 V de la placa, nunca 12 V. Para medir con el monitor serie van a la vez el USB y la fuente: vale si tu "
        "ESP32 lleva diodo en el USB, como casi todos. Si no, usa la página de la placa (http:// y su IP).",
        "Si el monitor dice «Brownout detector was triggered», la tensión cae al encender la Wi-Fi: escribe «tx bajo».",
        "Solo en interior. Ni la placa ni las tiras aguantan agua, y la placa necesita aire alrededor."]
    out = [_section("Corriente", "Con todo en blanco, que es lo máximo que puede pedir. Calculado, sin medir en las tiras.",
                    table=(["Controlador", "Tira", "Consumo", "El blanco queda al", "Fuente"], table)),
           _section("Notas de corriente para el montaje", level=3, items=notes)]
    out[-1]["after"] = f"Todas las notas, con sus cuentas: {doc_url}" if doc_url else ""
    return out


def _bench_tests(rows: list[tuple[dict, dict, int]], boards: dict[int, list], result: dict) -> list[dict]:
    """Las de siempre, con los valores que tiene que dar este pedido."""
    out = [_section("Pruebas 1: sin corriente", "Con el polímetro en continuidad, el cable puesto en la borna y la fuente desenchufada.",
                    check=True, items=[
        "+12 y GND no pitan entre sí en ninguna borna, con las tiras conectadas.",
        "En cada tira: +12 de la borna pita con +12 del principio de la tira, GND con GND y DAT con DIN.",
        "DAT no pita con +12 ni con GND.",
        "La patilla central del jack no pita con GND."]
        + (["En las tiras con dos cables, el hilo de datos del segundo está cortado y aislado en las dos puntas."]
           if any(w["cables"] > 1 for _r, w, _o in rows) else []))]
    out.append(_section("Pruebas 2: primer encendido de cada controlador", "Primero sin tiras y después con una sola.", check=True, items=[
        "Sin tiras, sin ESP32 y sin chip: 12 V (de 11,4 a 12,6) en cada «+12» y 5,0 V en el pin «5V».",
        "Programa la placa sin tu Wi-Fi: vacía «secrets.h», borra (pio run -t erase) y sube (pio run -t upload). Sin borrar, la clave de "
        "tu casa se queda dentro.",
        "Con el chip y el ESP32 puestos, el monitor serie (115200) arranca sin «Brownout» y «info» dice 76 W en total y 36 W por salida. "
        "Si dice otra cosa, escribe «vatios 76».",
        "En «Mis tiras» están las salidas, los puntos de luz y las partes de la tabla de abajo.",
        "Al encender, cada tira se llena de naranja y se queda con sus puntos de color: el número de puntos es el de su salida.",
        "«rojo», «verde» y «azul» en el monitor: toda la tira de ese color, sin puntos raros y hasta la última luz."]))
    table = []
    for r, w, k in rows:
        p = strip_power(r, w)
        table.append([f"Controlador {r['controller']}, TIRA {k} (pin {PINS[k - 1]})", f"{r['index']}, {_name(r)}", BOOT[k - 1],
                      f"{num(r['pixels'])} en {_n(r['segments'], 'parte', 'partes')}", f"{num(p['amps'], 1)} A" + (f" (al {p['white']} %)" if p["white"] < 100 else ""),
                      f"{num(p['ground'])} V", f"{num(p['start'], 1)} V"])
    out.append(_section("Pruebas 3: cada tira sola, en blanco", "Conecta solo esa tira, con la intensidad máxima al 100 %, escribe «blanco» y mide. Los valores están "
                        "calculados con 12 V en la borna: apunta los tuyos.",
                        table=(["Salida", "Tira", "Al encender", "Puntos de luz", "Corriente", "Sube la masa", "Al principio de la tira"], table),
                        check=True, items=[
        f"La masa (GND de la borna con GND del principio de la tira) no sube más de {num(MAX_GROUND_V)} V.",
        "Al final de la tira hay más de 10 V y el blanco no amarillea.",
        "La corriente es parecida a la de la tabla. Si se va más de un 20 %, hay que ajustar PIXEL_WATTS en config.h."]))
    limited = [n for n, own in boards.items() if board_power([r for r, _w, _o in own])["limited"]]
    items = ["Con todas las tiras en blanco 10 minutos, la fuente no corta y la corriente no pasa de la tabla de «Corriente».",
             "Después, 10 minutos de strobe blanco (en el monitor, {\"fx\":\"strobe\",\"dur_ms\":600000}): ni se apaga ni se reinicia.",
             "A los 10 minutos, toca la clavija, las bornas, los conectores y los fusibles: templados sí, que quemen no.",
             "En blanco 30 minutos con el difusor puesto, el plástico no pasa de 45 °C y no se ablanda."]
    if limited:
        items.insert(1, "El monitor enseña «(limitado)» en " + ("el controlador " if len(limited) == 1 else "los controladores ")
                     + ", ".join(map(str, limited)) + ": es lo normal, el blanco baja solo.")
    return out + [_section("Pruebas 4: cada controlador entero", check=True, items=items)]


def _order_tests(strips: list[dict], rows: list[tuple[dict, dict, int]], result: dict) -> list[dict]:
    """Las que dependen de lo que ha pedido."""
    all_rows, items = result["strips"], []
    pick = lambda test: [r["index"] for r in all_rows if test(r)]  # noqa: E731
    boards = len(result["controllers"])
    if parts := [r["index"] for r, _w, _o in rows if r["segments"] > 1]:
        items.append(f"Partes de {_listed(parts)}: con «Probar en las luces» de «Mis tiras», cada parte de un color y en orden desde el cable.")
    if gaps := [r["index"] for r, w, _o in rows if w["gaps"]]:
        items.append(f"Cable entre partes de {_listed(gaps)}: mueve cada unión con la tira encendida; no se apaga ni parpadea.")
    if rows and (bent := [r["index"] for s, r in zip(strips, all_rows) if _bends(s, r)]):
        items.append(f"Soldaduras de {_listed(bent)}: en «rojo», las luces siguen encendidas después de cada curva o esquina, también al "
                     "mover la barra.")
    if rows and (texts := [r for r in all_rows if r["shape"] == "text"]):
        items += [f"Texto «{r['text']}»: se lee bien a 3 m, cada letra se enciende entera y "
                  + ("van una a una en orden." if r["segments"] > 1 else "todas a la vez.") for r in texts]
    if mics := [str(c["index"]) for c in result["controllers"] if c.get("mic")]:
        items.append(f"Micrófono ({'controlador ' if len(mics) == 1 else 'controladores '}{', '.join(mics)}): compara el orden de sus pines con la placa "
                     "antes de enchufarlo. «info» dice «conectado»; con «mic on» y música, el tempo cuadra en unos 5 s y al parar la música se apaga.")
    if boards > 1:
        items += [f"«Buscar placas» encuentra las {boards} y cada una hace parpadear sus tiras, no las de otra.",
                  f"Con las {boards} encendidas, los efectos empiezan a la vez y la persecución pasa de una a otra sin saltos."]
    if boards > OWN_WIFI_BOARDS:
        items.append(f"Son más de {OWN_WIFI_BOARDS} controladores: hace falta un router. Pruébalo con el PC conectado por cable.")
    # Montaje: también en los pedidos de solo perfiles
    if bars := pick(lambda r: r["printed"] and r["shape"] != "text"):
        items.append(f"Barras de {_listed(bars)}: montadas enteras antes de embalar. Las uniones hacen clic, cada embellecedor encaja con el cable "
                     "debajo y el difusor "
                     "desliza sin forzar.")
    if closed := pick(lambda r: r["shape"] in ("circle", "rect")):
        items.append(f"Formas cerradas ({_listed(closed)}): se cierran sin torcerse y quedan planas sobre la mesa.")
    if columns := pick(lambda r: r["shape"] == "vline"):
        items.append(f"Verticales ({_listed(columns)}): de pie en su base, con el cable por detrás; un roce no las vuelca.")
    if hung := [r for r in all_rows if r.get("mounts")]:
        items.append("Ganchos y soportes (" + ", ".join(f"tira {r['index']}: {r['mounts']}" for r in hung) + "): cuelga una barra a medio metro del "
                     "suelo con 3 veces su peso durante 24 horas; no se abren ni se deforman.")
    if alu := pick(lambda r: not r["printed"]):
        items.append(f"Aluminio de {_listed(alu)}: las soldaduras y el corte de la tira no tocan el metal; +12 no pita con el perfil.")
    if letters := pick(lambda r: r["shape"] == "text" and not rows):
        items.append(f"Letras de {_listed(letters)}: los puentes entran sin forzar y no se mueven, y el difusor queda al ras."
                     " Un roce no vuelca el letrero.")
    return [_section("Pruebas 5: lo que lleva este pedido" if rows else "Pruebas", check=True, items=items)]


def _packing(rows, result: dict) -> list[dict]:
    if not rows:
        return [_section("Antes de enviarlo", check=True, items=["Están todas las piezas de la lista de impresión, contadas."])]
    n = len(result["controllers"])
    return [_section("Antes de enviarlo", check=True, items=[
        "Las placas no llevan tu Wi-Fi: al encender crean «RKBX-LUCES» o se unen a ella.",
        f"{_n(n, 'controlador', 'controladores')} y {_n(sum(bool(c.get('psu_watts')) for c in result['controllers']), 'fuente', 'fuentes')}, "
        "con sus cables de red.",
        f"{_n(len(rows), 'tira', 'tiras')} con sus cables y etiquetadas: controlador y salida (por ejemplo, «1 · TIRA 2»).",
        "Las piezas impresas contadas, con los embellecedores, las guías del cable y los ganchos.",
        "Los valores medidos, apuntados y guardados con el pedido."])]


def sheet(layout, result: dict, note: str | None = None, doc_url: str = "") -> list[dict]:
    """Todas las secciones de un presupuesto, a partir del montaje y del cálculo guardados."""
    raw = layout.get("strips") if isinstance(layout, dict) and isinstance(layout.get("strips"), list) else []
    strips = [raw[r["index"] - 1] if r["index"] <= len(raw) and isinstance(raw[r["index"] - 1], dict) else {}
              for r in result["strips"]]
    out = _order(result, note) + _printing(layout, result)
    boards = {c["index"]: [] for c in result["controllers"]}
    rows = []
    for s, r in zip(strips, result["strips"]):
        if r.get("controller") in boards:
            own = boards[r["controller"]]
            own.append((r, wiring(s, r), len(own) + 1))
    for own in boards.values():
        rows += own
    if rows:
        out += _leds(strips, result) + _cables(rows, result) + _material(result) + _current(boards, result, doc_url)
        out += _bench_tests(rows, boards, result)
    return out + _order_tests(strips, rows, result) + _packing(rows, result)


# ------------------------------------------------------------------ pintarlas
def as_text(sections: list[dict]) -> str:
    out: list[str] = []
    for s in sections:
        name, colon, rest = s["title"].partition(":")           # las unidades, en minúscula
        out += ["", name.upper() + colon + rest if s["level"] == 2 else s["title"] + ":", *s["text"]]
        if s["table"]:
            head, rows = s["table"]
            out += ["- " + " · ".join([r[0], *(f"{h}: {c}" for h, c in zip(head[1:], r[1:]))]) for r in rows]
        out += [("[ ] " if s["check"] else "- ") + x for x in s["items"]]
        out += [s["after"]] if s.get("after") else []
    return "\n".join(out).strip() + "\n"


def as_html(sections: list[dict], title: str) -> str:
    """Página sin nada externo, con los estilos en cada etiqueta: así se ve igual en el correo y al imprimirla."""
    cell = 'style="border:1px solid #ccc;padding:5px 8px;text-align:left;vertical-align:top"'
    out = [f'<!DOCTYPE html><html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">'
           f'<meta name="robots" content="noindex, nofollow"><title>{escape(title)}</title></head>'
           '<body style="margin:0;background:#fff;color:#1a1a1a;font:15px/1.5 Arial,sans-serif">'
           f'<div style="max-width:860px;margin:0 auto;padding:20px"><h1 style="font-size:22px;margin:0 0 8px">{escape(title)}</h1>']
    for s in sections:
        out.append(f'<h2 style="font-size:18px;margin:26px 0 6px;border-bottom:2px solid #F0632F;padding-bottom:4px">{escape(s["title"])}</h2>'
                   if s["level"] == 2 else f'<h3 style="font-size:15px;margin:16px 0 4px">{escape(s["title"])}</h3>')
        out += [f'<p style="margin:6px 0;white-space:pre-line">{_links(p)}</p>' for p in s["text"]]
        if s["table"]:
            head, rows = s["table"]
            out.append('<div style="overflow-x:auto"><table style="border-collapse:collapse;font-size:14px;margin:8px 0"><tr>'
                       + "".join(f"<th {cell}>{escape(h)}</th>" for h in head) + "</tr>"
                       + "".join("<tr>" + "".join(f"<td {cell}>{escape(c)}</td>" for c in r) + "</tr>" for r in rows) + "</table></div>")
        if s["items"]:
            mark, pad = ("☐ ", "list-style:none;padding-left:0") if s["check"] else ("", "padding-left:20px")
            out.append(f'<ul style="margin:6px 0;{pad}">' + "".join(f'<li style="margin:4px 0">{mark}{escape(x)}</li>' for x in s["items"]) + "</ul>")
        if s.get("after"):
            out.append(f'<p style="margin:6px 0;color:#555">{_links(s["after"])}</p>')
    return "".join(out) + "</div></body></html>"


def _links(text: str) -> str:
    """Texto escapado, con la dirección del final (la que pone el servidor) como enlace."""
    before, sep, url = text.rpartition(": https://")
    if sep and " " not in url:
        return f'{escape(before)}: <a href="https://{escape(url)}">{escape("https://" + url)}</a>'
    return escape(text)
