"""Capturas de la web para el dossier de academias: un servidor de prueba con una academia de ejemplo.

Las sesiones son una grabación real del histórico de este PC (la primera parte), con el audio en silencio;
la academia, los alumnos y las notas son de ejemplo.

Uso (desde la raíz del proyecto): .venv/Scripts/python.exe marketing/academias/src/shots_web.py es|en
"""
import json
import socket
import subprocess
import sys
import tempfile
import threading
import time
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / p) for p in ("cloud", "src", "tests/web", "tests")]

import uvicorn  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402
from rkbx_cloud.db import AcademyMember, CloudSession, LessonSubmission, SessionNote, utcnow  # noqa: E402
from test_cloud import app_token  # noqa: E402
from test_cloud_academies import A, Web  # noqa: E402

lang = sys.argv[1]
OUT = ROOT / "marketing/academias/capturas"
STEM = "session-20261211-123838"
TXT = {
    "es": dict(
        school="Escuela Norte de DJ", course="Iniciación, martes", course2="Avanzado",
        lesson="Semana 4: cambio de graves en 16 compases",
        text="Graba una mezcla con las canciones de la lista.\nEn cada mezcla, quita los graves del tema que sale justo en el primer tiempo de una frase.",
        lesson2="Semana 3: entrar en frase", names=("Mezcla de la semana 4", "Práctica del jueves", "Segundo intento"),
        notes=((88.2, "Muy bien: sueltas los graves del 1 y coges los del 2 a la vez. La próxima, en el primer tiempo del compás."),
               (115.5, "Aquí ya has cerrado los medios del 1. Bájalo también: su fader sigue arriba 16 segundos más."),
               (357.0, "En esta los graves se cruzan poco a poco. Escúchala después de la primera y dime cuál suena más limpia."))),
    "en": dict(
        school="North DJ School", course="Beginners, Tuesday", course2="Advanced",
        lesson="Week 4: swapping the bass over 16 bars",
        text="Record a mix with the songs on the list.\nIn every mix, cut the bass of the outgoing track right on the first beat of a phrase.",
        lesson2="Week 3: coming in on phrase", names=("Week 4 mix", "Thursday practice", "Second try"),
        notes=((88.2, "Well done: you drop deck 1’s bass and pick up deck 2’s at the same time. Next time, do it on the first beat of the bar."),
               (115.5, "You’ve already closed deck 1’s mids here. Bring it down too: its fader stays up for another 16 seconds."),
               (357.0, "Here the bass crosses over bit by bit. Listen to it after the first one and tell me which sounds cleaner."))),
}[lang]
SONGS = ("Svetec - Keep It Rolling | 151 | 12B\nNachtigaller - The One | 155 | 12B\nTeletech & Nikolina - No More Lies | 155 | 12B\n"
         "GNRØ - Arkade | 155 | 12B\nMarco Leckbert - TekDat | 155 | 12A")

tmp = Path(tempfile.mkdtemp())
ses = json.loads((ROOT / f"history/{STEM}.json").read_text(encoding="utf-8").replace("2026-12-11T", "2026-12-27T"))
mix = json.loads((ROOT / f"history/{STEM}.mix.json").read_text(encoding="utf-8").replace("2026-12-11T", "2026-12-27T"))
peaks = (ROOT / f"history/{STEM}.peaks").read_bytes()


def cut(seconds, name, stem):
    """La grabación hasta ``seconds`` del audio, como si se hubiera parado ahí."""
    d = json.loads(json.dumps(ses))
    end = datetime.fromisoformat(d["audio"]["started_at"]) + timedelta(seconds=seconds)
    when = lambda x: datetime.fromisoformat(x.get("at") or x.get("start"))  # noqa: E731
    for k in ("tracks", "transitions", "fader_cuts", "bass_swaps", "loops", "beat_fx", "color_fx"):
        d[k] = [x for x in d.get(k) or [] if when(x) < end - timedelta(seconds=30)]
    d["tracklist"] = [x for x in d["tracklist"] if x.get("t", x.get("time_s", 0)) < seconds - 30][:len({x["title"] for x in d["tracks"]})]
    d |= {"ended_at": end.isoformat(timespec="milliseconds"), "name": name, "source": None}
    d["audio"] |= {"file": f"{stem}.flac", "peaks_file": f"{stem}.peaks", "duration_s": seconds, "device": None}
    d["mixer_file"] = f"{stem}.mix.json"
    off = (end - datetime.fromisoformat(mix["started_at"])).total_seconds()
    m = mix | {"samples": [r for r in mix["samples"] if r[0] <= off]}
    flac = tmp / f"{seconds}.flac"
    if not flac.exists():
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo", "-t", str(seconds), "-sample_fmt", "s16", str(flac)], check=True)
    return d, {"audio": flac.read_bytes(), "peaks": peaks[:int(seconds * ses["audio"]["peaks_per_s"])], "mixer": json.dumps(m).encode()}


with socket.socket() as sk:          # el servidor da las direcciones del audio con su puerto
    sk.bind(("127.0.0.1", 0))
    port = sk.getsockname()[1]
U = f"http://127.0.0.1:{port}"
web = Web(tmp, base_url=U)
code = web.activate(seats=20, name=TXT["school"])["code"]


def put(c, email, seconds, name, hours, stem):
    d, files = cut(seconds, name, stem)
    auth = app_token(c, email)
    r = c.post("/api/v1/sessions", headers=auth, json={"stem": stem, "session": d, "files": {
        k: {"size": len(v), **({"format": "flac"} if k == "audio" else {})} for k, v in files.items()}})
    assert r.status_code == 200, r.text
    r = r.json()
    for kind, target in r["uploads"].items():
        assert c.put(target["url"], content=files[kind], headers=target["headers"]).status_code == 200
    done = c.post(f"/api/v1/sessions/{r['id']}/complete", headers=auth)
    assert done.status_code == 200, done.text
    with web.db() as db:
        db.get(CloudSession, r["id"]).created_at = utcnow() - timedelta(hours=hours)
        db.commit()
    return r["id"]


people, sid = {}, {}
for i, n in enumerate(("Marta Ruiz", "Leo Prats", "Iria Souto", "Nil Font", "Eva Lago", "Hugo Vidal", "Noa Serra")):
    c = people[n] = web.person(f"a{i}@example.com")
    web.join(c, code, n)
week, thursday, second = TXT["names"]
with web.db() as db:
    for m in db.query(AcademyMember):
        m.joined_at = utcnow() - timedelta(days=40)
    db.commit()
for n, args in {"Marta Ruiz": (1190, week, 3), "Leo Prats": (1000, week, 20), "Iria Souto": (640, week, 27), "Hugo Vidal": (660, thursday, 74)}.items():
    sid[n] = put(people[n], f"a{list(people).index(n)}@example.com", *args, "session-20261227-123838")
sid["Marta 2"] = put(people["Marta Ruiz"], "a0@example.com", 1000, thursday, 98, "session-20261210-200000")
sid["Nil"] = put(people["Nil Font"], "a3@example.com", 780, second, 120, "session-20261209-200000")

api = web.owner
with web.db() as db:
    ids = {m.name: m.id for m in db.query(AcademyMember)}
print(api.post(f"{A}/courses", json={"name": TXT["course"], "students": [ids[n] for n in ("Marta Ruiz", "Leo Prats", "Iria Souto", "Nil Font")]}).status_code,
      api.post(f"{A}/courses", json={"name": TXT["course2"], "students": [ids[n] for n in ("Eva Lago", "Hugo Vidal", "Noa Serra")]}).status_code)

srv = uvicorn.Server(uvicorn.Config(web.app, host="127.0.0.1", port=port, log_level="warning"))
threading.Thread(target=srv.run, daemon=True).start()
while not srv.started:
    time.sleep(.05)
P = "/en" if lang == "en" else ""
HOME = U + ("/en/academy" if lang == "en" else "/academia")

with sync_playwright() as p:
    b = p.chromium.launch()
    errs = []

    def page(client, w, h, scale=2):
        ctx = b.new_context(viewport={"width": w, "height": h}, device_scale_factor=scale, locale="en-GB" if lang == "en" else "es-ES")
        ctx.add_cookies([{"name": k, "value": v, "url": U} for k, v in client.cookies.items()] + [{"name": "lang", "value": lang, "url": U}])
        pg = ctx.new_page()
        pg.set_default_timeout(15000)
        pg.on("pageerror", lambda e: errs.append(str(e)))
        pg.on("dialog", lambda d: d.accept())
        return pg

    def shot(pg, name, **kw):
        pg.wait_for_timeout(400)
        (kw.pop("of", None) or pg).screenshot(path=str(OUT / f"{name}_{lang}.png"), **kw)
        print(name)

    def at(pg, sec):
        """La página de revisión, parada en ese segundo."""
        pg.evaluate("""async s => { const a = document.querySelector("audio"); a.muted = true; await a.play();
            a.currentTime = s; await new Promise(r => a.addEventListener("seeked", r, {once: true})); a.pause(); }""", sec)
        pg.wait_for_timeout(1000)
        print("segundo", pg.evaluate("document.querySelector('audio').currentTime"))

    t = page(api, 1280, 860)
    for title, course, text, songs, due in ((TXT["lesson2"], TXT["course"], "", "", utcnow() - timedelta(days=2)),
                                            (TXT["lesson"], TXT["course"], TXT["text"], SONGS, utcnow() + timedelta(days=5))):
        t.goto(HOME + "#lecciones")
        t.click("#lessonList [data-new-lesson]")
        t.fill("#lessonForm [name=title]", title)
        t.select_option("#lessonForm [name=course]", label=course)
        t.fill("#lessonForm [name=due]", due.date().isoformat())
        t.fill("#lessonForm [name=text]", text)
        t.fill("#lessonForm [name=songs]", songs)
        if songs:
            t.check("#lessonForm [name=peers]")
        t.click("#lessonSave")
        t.wait_for_selector("#lRows tr")
        lid = t.url.split("leccion-")[1]
        for n, s in ({"Marta Ruiz": "Marta Ruiz", "Leo Prats": "Leo Prats", "Iria Souto": "Iria Souto"} if songs
                     else {"Marta Ruiz": "Marta 2", "Nil Font": "Nil"}).items():
            r = people[n].post(f"{A}/lessons/{lid}/submission", json={"session": sid[s]})
            assert r.status_code == 200, r.text
    with web.db() as db:
        for s in db.query(LessonSubmission):
            s.created_at = db.get(CloudSession, s.session_id).created_at + timedelta(minutes=6)
        db.commit()
    base = f"/academia/alumno/{ids['Marta Ruiz']}"
    for sec, text in TXT["notes"]:
        assert api.post(f"{base}/api/notes/{sid['Marta Ruiz']}", json={"t": sec, "text": text}).status_code == 200
    for n, s in (("Marta Ruiz", "Marta 2"), ("Nil Font", "Nil"), ("Hugo Vidal", "Hugo Vidal")):
        assert api.post(f"/academia/alumno/{ids[n]}/api/notes/{sid[s]}", json={"t": 90, "text": TXT["notes"][0][1]}).status_code == 200

    t.goto(HOME)
    t.wait_for_selector("#recent tr")
    shot(t, "resumen", full_page=True)
    t.goto(HOME + f"#leccion-{lid}")
    t.wait_for_selector("#lRows tr")
    shot(t, "leccion", full_page=True)

    r = page(api, 1440, 900)
    r.goto(U + P + base + "/")
    r.wait_for_selector("#sessions option", state="attached")
    r.select_option("#sessions", sid["Marta Ruiz"])
    r.wait_for_timeout(1500)
    at(r, 90.2)
    shot(r, "revision")

    m = page(people["Marta Ruiz"], 390, 800, 3)
    m.goto(HOME)
    m.wait_for_selector(".lesson")
    shot(m, "movil_leccion")
    m.goto(U + P + f"/r/?s={sid['Marta Ruiz']}")
    m.wait_for_timeout(1500)
    at(m, 90.2)
    shot(m, "movil_revision")
    m.evaluate("[...document.querySelectorAll('.noteText')][0].scrollIntoView({block: 'center'})")
    shot(m, "movil_notas")
    print("errores:", errs)
    b.close()
srv.should_exit = True
