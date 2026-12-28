"""Cursos, lecciones, canciones y entregas de una academia (rkbx_cloud.lessons): quién ve y quién oye qué."""

from __future__ import annotations

import json
from datetime import timedelta

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("sqlalchemy")
pytest.importorskip("httpx")

from fastapi.testclient import TestClient  # noqa: E402

from rkbx_cloud.db import (AcademyCourse, AcademyCourseMember, AcademyLesson, CloudSession, LessonSubmission,  # noqa: E402
                           utcnow)
from rkbx_cloud.lessons import parse_songs, songs_text, songs_used  # noqa: E402
from test_cloud_academies import A, ADMIN, put, sent, web  # noqa: E402,F401

L = f"{A}/lessons"


class School:
    """Academia con dos cursos: Marta y Leo en «Inicio», Iria en «Avanzado»; cada uno con una sesión subida."""

    def __init__(self, web):  # noqa: F811
        self.web, self.owner = web, web.owner
        self.code = web.activate(seats=5)["code"]
        self.people, self.session = {}, {}
        for name in ("Marta", "Leo", "Iria"):
            mail_ = f"{name.lower()}@example.com"
            c = self.people[name] = web.person(mail_)
            assert web.join(c, self.code, name).status_code == 200
            self.session[name] = put(c, mail_)
        self.ids = {m["name"]: m["id"] for m in self.mine()["members"]}
        self.course = {}
        for name, who in (("Inicio", ("Marta", "Leo")), ("Avanzado", ("Iria",))):
            r = self.owner.post(f"{A}/courses", json={"name": name, "students": [self.ids[x] for x in who]})
            assert r.status_code == 200, r.text
            self.course[name] = next(c["id"] for c in r.json()["academy"]["courses"] if c["name"] == name)

    def mine(self, who=None):
        return (self.people[who] if who else self.owner).get(A).json()["academy"]

    def lesson(self, course="Inicio", **kw):
        r = self.owner.post(L, json={"title": "Mezcla larga", "course": self.course.get(course), "published": True} | kw)
        assert r.status_code == 200, r.text
        return r.json()["id"]

    def hand_in(self, who, lesson, session=None):
        return self.people[who].post(f"{L}/{lesson}/submission", json={"session": session or self.session[who]})


@pytest.fixture
def school(web):  # noqa: F811
    return School(web)


# ------------------------------------------------------------------ canciones
def test_song_list_as_people_paste_it():
    songs = parse_songs("""
Svetec - Keep It Rolling | 151 | 12B | https://www.beatport.com/track/x/1
01:30 Nachtigaller - The One (Original Mix)
3. Basswell - Lunar Thunder | https://example.com/a | 154,5 bpm
99 Problems
Ana - Uno - Dos | 8a
Svetec - Keep It Rolling | 151 | 12B | https://www.beatport.com/track/x/1
""")
    assert songs == [
        {"title": "Keep It Rolling", "artist": "Svetec", "bpm": 151.0, "key": "12B", "url": "https://www.beatport.com/track/x/1"},
        {"title": "The One (Original Mix)", "artist": "Nachtigaller"},
        {"title": "Lunar Thunder", "artist": "Basswell", "bpm": 154.5, "url": "https://example.com/a"},
        {"title": "99 Problems"},
        {"title": "Uno - Dos", "artist": "Ana", "key": "8A"}]
    assert parse_songs(songs_text(songs)) == songs


def test_song_list_exported_by_rekordbox():
    txt = ("\ufeff#\tArtwork\tTrack Title\tArtist\tAlbum\tGenre\tBPM\tRating\tTime\tKey\tDate Added\n"
           "1\t\tOver The Line\tOnlynumbers\t\tTechno\t155.00\t\t05:10\t4A\t2026-01-02\n"
           "2\t\tSin artista\t\t\t\t140.00\t\t05:10\tAm\t2026-01-02\n")
    assert parse_songs(txt) == [{"title": "Over The Line", "artist": "Onlynumbers", "bpm": 155.0, "key": "4A"},
                                {"title": "Sin artista", "bpm": 140.0, "key": "Am"}]


def test_links_are_only_web_addresses():
    assert parse_songs("Ana - Uno | javascript:alert(1)") == [{"title": "Uno - javascript:alert(1)", "artist": "Ana"}]
    assert "url" not in parse_songs('Ana - Uno | https://x.com/"onclick=1')[0] or \
        '"' not in parse_songs('Ana - Uno | https://x.com/"onclick=1')[0]["url"]


def test_songs_heard_in_a_session():
    def cs(**data):
        return CloudSession(data=json.dumps(data))
    songs = parse_songs("Svetec - Keep It Rolling\nNachtigáller - The One\nAna - Otra (Remix)")
    side = lambda t, a="": {"title": t, "artist": a}  # noqa: E731
    mix = cs(transitions=[{"out": side("KEEP IT ROLLING", "Svetec feat. Eva"), "in": side("The One (Original Mix)", "Nachtigaller")}],
             tracks=[side("Otra (Remix)", "Ana")])
    assert songs_used(songs, mix) == {"used": 2, "total": 3, "missing": ["Otra (Remix)"]}        # cargada y sin sonar no cuenta
    assert songs_used(songs, cs(tracks=[side("Otra (Remix)")]))["used"] == 1                    # sin transiciones, lo cargado
    assert songs_used(songs, cs(tracks=[side("Otra"), side("The One", "Bob Marley")]))["used"] == 0
    assert songs_used([], mix) is None


# ------------------------------------------------------------------ panel del profesor
def test_teacher_overview(school):
    lid = school.lesson(songs="X - A | 128\nY - B")
    assert school.hand_in("Marta", lid).status_code == 200
    a = school.mine()
    assert [c["name"] for c in a["courses"]] == ["Avanzado", "Inicio"] and len(a["courses"][1]["students"]) == 2
    x, = a["lessons"]
    assert (x["students"], x["delivered"], x["pending"], x["course_name"]) == (2, 1, 1, "Inicio")
    assert parse_songs(x["songs_text"]) == x["songs"]
    recent = {r["student"]: r for r in a["recent"]}
    assert set(recent) == {"Marta", "Leo", "Iria"} and recent["Leo"]["lessons"] == []
    assert recent["Marta"]["lessons"] == [{"id": lid, "title": "Mezcla larga"}] and recent["Marta"]["notes"] == 0
    assert school.owner.get(recent["Marta"]["url"]).status_code == 200
    m = {x["name"]: x for x in a["members"]}
    assert (m["Marta"]["assigned"], m["Marta"]["delivered"], m["Leo"]["delivered"], m["Iria"]["assigned"]) == (1, 1, 0, 0)
    rows = {r["name"]: r["submission"] for r in school.owner.get(f"{L}/{lid}").json()["rows"]}
    assert rows["Leo"] is None and rows["Marta"]["songs"] == {"used": 1, "total": 2, "missing": ["B"]}
    page = school.owner.get(f"/academia/leccion/{lid}/")
    assert page.status_code == 200 and "Mezcla larga" in page.text and "noindex" in page.headers["x-robots-tag"]
    # el profesor anota desde la lección y la entrega deja de estar pendiente
    base = f"/academia/leccion/{lid}"
    listed, = school.owner.get(f"{base}/api/sessions").json()
    assert listed["name"].startswith("Marta · ") and listed["notes"]
    assert school.owner.post(f"{base}/api/notes/{listed['id']}", json={"t": 3, "text": "Bien"}).status_code == 200
    assert school.mine()["lessons"][0]["pending"] == 0
    assert school.mine("Marta")["lessons"][0]["submission"]["notes"] == 1


def test_teacher_and_student_get_different_pages(school):
    assert 'id="lessonForm"' in school.owner.get("/academia").text
    page = school.people["Marta"].get("/academia").text
    assert 'id="lessonForm"' not in page and 'id="lessons"' in page


# ------------------------------------------------------------------ lecciones
def test_students_only_see_their_lessons(school, sent):  # noqa: F811
    sent.clear()
    start = school.lesson(notify=True)
    assert sorted(to for to, *_ in sent) == ["leo@example.com", "marta@example.com"] and f"/academia?leccion={start}" in sent[0][2]
    everyone, draft = school.lesson(None, title="Para todos"), school.lesson(published=False, title="Borrador", notify=True)
    assert len(sent) == 2                                                             # un borrador no avisa
    seen = lambda who: {x["title"] for x in school.mine(who)["lessons"]}  # noqa: E731
    assert seen("Marta") == {"Mezcla larga", "Para todos"} and seen("Iria") == {"Para todos"}
    assert school.hand_in("Iria", start).status_code == 404 and school.hand_in("Marta", draft).status_code == 404
    assert school.people["Iria"].get(f"/academia/leccion/{start}/").status_code == 404
    assert school.people["Iria"].get(f"/academia/leccion/{everyone}/").status_code == 200
    # publicar el borrador avisa una vez; editarla después, no, y no vuelve a borrador
    edit = {"title": "Lista", "course": school.course["Avanzado"], "published": True, "notify": True}
    for _ in range(2):
        assert school.owner.post(f"{L}/{draft}", json=edit).status_code == 200
    assert [to for to, *_ in sent[2:]] == ["iria@example.com"]
    school.owner.post(f"{L}/{draft}", json=edit | {"published": False})
    assert "Lista" in seen("Iria")


def test_lesson_fields_are_checked(school):
    for bad in ({"title": " "}, {"due": "mañana"}, {"due": "2026-02-31"}, {"songs": "\n".join(f"T{i}" for i in range(61))}):
        assert school.owner.post(L, json={"title": "X"} | bad).status_code == 400, bad
    assert school.owner.post(L, json={"title": "X", "course": "nada"}).status_code == 404
    lid = school.lesson(due="2026-01-02", text="Uno\nDos")
    assert school.hand_in("Marta", lid).json()["academy"]["lessons"][0]["submission"]["late"]           # tarde, pero se admite
    x = school.mine()["lessons"][0]
    assert (x["due"], x["text"]) == ("2026-01-02", "Uno\nDos")
    assert school.owner.post(f"{A}/songs", json={"songs": "X - A"}).json() == {"songs": [{"title": "A", "artist": "X"}]}


def test_only_teachers_manage(school):
    lid, marta = school.lesson(), school.people["Marta"]
    for method, path, body in (("POST", "/courses", {"name": "X"}), ("POST", f"/courses/{school.course['Inicio']}", {"name": "X"}),
                               ("DELETE", f"/courses/{school.course['Inicio']}", None), ("POST", "/lessons", {"title": "X"}),
                               ("GET", f"/lessons/{lid}", None), ("POST", f"/lessons/{lid}", {"title": "X"}),
                               ("DELETE", f"/lessons/{lid}", None), ("POST", "/songs", {"songs": "X"}),
                               ("POST", f"/lessons/{lid}/submissions/x", {"peers": True})):
        assert marta.request(method, A + path, json=body).status_code == 403, path
        assert TestClient(school.web.app).request(method, A + path, json=body).status_code == 401, path
    assert not {"members", "recent", "code", "songs_text"} & (set(school.mine("Marta")) | set(school.mine("Marta")["lessons"][0]))
    # un profesor sí, y no puede entregar
    school.owner.post(f"{A}/members/{school.ids['Leo']}", json={"role": "teacher"})
    assert school.people["Leo"].post(L, json={"title": "Otra"}).status_code == 200
    assert school.hand_in("Leo", lid).status_code == 403


def test_another_academy_cannot_touch_anything(school):
    web = school.web  # noqa: F811
    lid = school.lesson(None, peers=True)
    school.hand_in("Marta", lid)
    sub = school.owner.get(f"{L}/{lid}").json()["rows"]
    sub = next(r["submission"]["id"] for r in sub if r["submission"])
    rival = web.person("rival@example.com")
    web.boss.post(ADMIN, json={"email": "rival@example.com", "name": "Rival", "plan": "pro", "seats": 5})
    for method, path, body in (("GET", f"{L}/{lid}", None), ("POST", f"{L}/{lid}", {"title": "X"}), ("DELETE", f"{L}/{lid}", None),
                               ("POST", f"{L}/{lid}/submissions/{sub}", {"peers": True}), ("POST", L, {"title": "X", "course": school.course["Inicio"]}),
                               ("DELETE", f"{A}/courses/{school.course['Inicio']}", None),
                               ("GET", f"/academia/leccion/{lid}/", None), ("GET", f"/academia/leccion/{lid}/audio/{school.session['Marta']}", None)):
        assert rival.request(method, path, json=body).status_code == 404, path
    r = rival.post(f"{A}/courses", json={"name": "Robado", "students": [school.ids["Marta"]]})        # alumna de otra academia
    assert r.json()["academy"]["courses"][0]["students"] == []


# ------------------------------------------------------------------ entregas
def test_hand_in_change_and_take_back(school):
    lid, marta = school.lesson(), school.people["Marta"]
    assert school.hand_in("Marta", lid, school.session["Leo"]).status_code == 400                      # la de otro
    assert school.hand_in("Marta", lid).status_code == 200
    second = put(marta, "marta@example.com", "session-20261207-210000")
    assert school.hand_in("Marta", lid, second).json()["academy"]["lessons"][0]["submission"]["session"] == second
    with school.web.db() as db:
        assert db.query(LessonSubmission).count() == 1
    assert marta.delete(f"{L}/{lid}/submission").json()["academy"]["lessons"][0]["submission"] is None
    assert marta.delete(f"{L}/{lid}/submission").status_code == 404
    school.hand_in("Marta", lid, second)
    marta.delete(f"/api/v1/sessions/{second}")                                                          # borrar la sesión la retira
    assert school.mine()["lessons"][0]["delivered"] == 0
    out = marta.get("/api/v1/account/export").json()
    assert out["academy"]["submissions"] == []


def test_a_session_from_before_joining_cannot_be_handed_in(school):
    lid = school.lesson()
    with school.web.db() as db:
        db.get(CloudSession, school.session["Marta"]).created_at = utcnow() - timedelta(days=30)
        db.commit()
    assert school.hand_in("Marta", lid).status_code == 400 and school.mine("Marta")["sessions"] == []


# ------------------------------------------------------------------ compañeros
def _hears(school, who, lid, sid):
    """Si ``who`` puede oír ``sid`` en la lección; la lista y todos los archivos tienen que coincidir."""
    base, c = f"/academia/leccion/{lid}", school.people[who]
    got = {c.get(f"{base}/{p}/{sid}").status_code == 200 for p in ("api/session", "audio", "peaks", "mixer")}
    listed = c.get(f"{base}/api/sessions")
    got.add(listed.status_code == 200 and sid in [x["id"] for x in listed.json()])
    assert len(got) == 1, got
    return got.pop()


def test_classmates_hear_it_only_if_the_teacher_says_so(school):
    lid, sid = school.lesson(), school.session["Marta"]
    school.hand_in("Marta", lid)
    others = lambda who: school.mine(who)["lessons"][0]["others"]  # noqa: E731
    assert not _hears(school, "Leo", lid, sid) and others("Leo") == 0                                  # apagado de primeras
    fields = {"title": "Mezcla larga", "course": school.course["Inicio"], "published": True}
    school.owner.post(f"{L}/{lid}", json=fields | {"peers": True})
    assert _hears(school, "Leo", lid, sid) and others("Leo") == 1 and others("Marta") == 0
    assert not _hears(school, "Iria", lid, sid)                                                        # otro curso
    # solo escuchar: ni notas ni correo, ni las otras puertas a la sesión
    leo, base = school.people["Leo"], f"/academia/leccion/{lid}"
    listed, = leo.get(f"{base}/api/sessions").json()
    assert "notes" not in listed and "marta@" not in json.dumps(listed) + leo.get(A).text
    assert leo.get(f"{base}/api/notes/{sid}").status_code == 404
    assert leo.post(f"{base}/api/notes/{sid}", json={"t": 1, "text": "x"}).status_code == 404
    for path in (f"/r/api/session/{sid}", f"/r/clip/{sid}", f"/api/v1/sessions/{sid}/download/audio", f"/academia/alumno/{school.ids['Marta']}/"):
        assert leo.get(path).status_code in (403, 404), path
    assert leo.post(f"/api/v1/sessions/{sid}/share").status_code == 404
    # una entrega suelta se puede cerrar, y cerrar la lección cierra todo
    sub = next(r["submission"] for r in school.owner.get(f"{L}/{lid}").json()["rows"] if r["submission"])
    toggle = lambda on: school.owner.post(f"{L}/{lid}/submissions/{sub['id']}", json={"peers": on})  # noqa: E731
    assert toggle(False).status_code == 200 and not _hears(school, "Leo", lid, sid) and others("Leo") == 0
    assert not school.mine("Marta")["lessons"][0]["submission"]["peers"]
    assert toggle("sí").status_code == 400
    school.owner.post(f"{L}/{lid}", json=fields | {"peers": False})
    toggle(True)
    assert _hears(school, "Leo", lid, sid)                                                             # y abrir una sola
    school.owner.post(f"{L}/{lid}", json=fields | {"peers": True})
    school.owner.post(f"{L}/{lid}", json=fields | {"peers": False})
    assert not _hears(school, "Leo", lid, sid)


def test_leaving_closes_the_door(school):
    lid, sid = school.lesson(peers=True), school.session["Marta"]
    school.hand_in("Marta", lid)
    assert _hears(school, "Leo", lid, sid)
    with school.web.db() as db:                                                                        # retirada en revisión
        db.get(CloudSession, sid).blocked_at = utcnow()
        db.commit()
    assert not _hears(school, "Leo", lid, sid) and school.owner.get(f"/academia/leccion/{lid}/audio/{sid}").status_code == 404
    with school.web.db() as db:
        db.get(CloudSession, sid).blocked_at = None
        db.commit()
    course = f"{A}/courses/{school.course['Inicio']}"
    school.owner.post(course, json={"students": [school.ids["Leo"]]})                                  # Marta ya no está en el curso
    assert not _hears(school, "Leo", lid, sid) and school.owner.get(f"/academia/leccion/{lid}/audio/{sid}").status_code == 200
    school.owner.post(course, json={"students": [school.ids["Leo"], school.ids["Marta"]]})
    assert _hears(school, "Leo", lid, sid)
    school.people["Marta"].post(f"{A}/leave")
    assert not _hears(school, "Leo", lid, sid)
    with school.web.db() as db:
        assert not db.query(LessonSubmission).count()


def test_stopped_academy_closes_lessons(school):
    lid = school.lesson(peers=True)
    school.hand_in("Marta", lid)
    a = school.web.boss.get(ADMIN).json()["academies"][0]
    school.web.boss.post(f"{ADMIN}/{a['id']}", json={"active": False})
    assert "lessons" not in school.mine() and "lessons" not in school.mine("Marta")
    assert not _hears(school, "Leo", lid, school.session["Marta"])
    assert school.hand_in("Leo", lid).status_code == 403 and 'id="lessonForm"' not in school.owner.get("/academia").text


# ------------------------------------------------------------------ cursos
def test_courses(school):
    r = school.owner.post(f"{A}/courses", json={"name": " "})
    assert r.status_code == 400
    link = next(c for c in school.mine()["courses"] if c["name"] == "Avanzado")["invite_url"]
    assert f"codigo={school.code}&curso={school.course['Avanzado']}" in link
    nil = school.web.person("nil@example.com")
    out = nil.get(link.replace("http://testserver", ""), follow_redirects=False)
    assert out.status_code == 200
    anon = TestClient(school.web.app).get(link.replace("http://testserver", ""), follow_redirects=False).headers["location"]
    assert "curso%3D" in anon and "codigo%3D" in anon
    r = nil.post(f"{A}/join", json={"code": school.code, "name": "Nil", "course": school.course["Avanzado"]})
    assert r.json()["academy"]["courses"] == ["Avanzado"]
    eva = school.web.person("eva@example.com")                                                         # enlace de un curso borrado
    assert eva.post(f"{A}/join", json={"code": school.code, "name": "Eva", "course": "ya-no"}).json()["academy"]["courses"] == []
    lid = school.lesson()
    school.hand_in("Marta", lid)
    assert school.owner.delete(f"{A}/courses/{school.course['Inicio']}").status_code == 200
    with school.web.db() as db:
        assert (db.query(AcademyLesson).count(), db.query(LessonSubmission).count(), db.query(AcademyCourse).count()) == (0, 0, 1)
        assert db.query(AcademyCourseMember).count() == 2 and db.query(CloudSession).count() == 3        # las sesiones se quedan


# ------------------------------------------------------------------ en un navegador
def test_the_pages_work_in_a_browser(school):
    """El profesor crea una lección, una alumna entrega y su compañero la abre; sin errores ni nada fuera de la pantalla."""
    sync_api = pytest.importorskip("playwright.sync_api")
    uvicorn = pytest.importorskip("uvicorn")
    import threading
    import time
    srv = uvicorn.Server(uvicorn.Config(school.web.app, host="127.0.0.1", port=0, log_level="warning"))
    threading.Thread(target=srv.run, daemon=True).start()
    while not srv.started:
        time.sleep(0.02)
    url = "http://127.0.0.1:%d" % srv.servers[0].sockets[0].getsockname()[1]
    errors = []
    try:
        with sync_api.sync_playwright() as p:
            try:
                b = p.chromium.launch()
            except Exception as exc:  # noqa: BLE001 - sin Chromium instalado
                pytest.skip(f"sin Chromium para Playwright: {exc}")

            def visit(client, path, width=1280):
                ctx = b.new_context(viewport={"width": width, "height": 800}, locale="es-ES")
                ctx.add_cookies([{"name": k, "value": v, "url": url} for k, v in client.cookies.items()])
                page = ctx.new_page()
                page.set_default_timeout(10_000)
                page.on("pageerror", lambda e: errors.append(str(e)))
                page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
                page.on("dialog", lambda d: d.accept())
                page.goto(url + path)
                return page

            def fits(page):
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), page.url

            boss = visit(school.owner, "/academia#lecciones")
            boss.click("#lessonList [data-new-lesson]")
            boss.fill("#lessonForm [name=title]", "Semana 1 <b>")
            boss.select_option("#lessonForm [name=course]", label="Inicio")
            boss.fill("#lessonForm [name=songs]", "X - A | 128 | 8A | https://example.com/a\nY - B")
            boss.wait_for_selector("#songsPreview li >> nth=1")
            boss.check("#lessonForm [name=peers]")
            boss.click("#lessonSave")
            boss.wait_for_selector("#lRows tr >> nth=1")
            assert boss.inner_text("#lTitle") == "Semana 1 <b>" and boss.locator("#lSongs a").count() == 1

            marta = visit(school.people["Marta"], "/academia", 390)
            marta.click(".lesson form button")
            marta.wait_for_selector(".lesson .good")
            assert "Suenan 1 de 2 canciones" in marta.inner_text(".lesson")
            fits(marta)
            boss.reload()
            boss.uncheck("#lRows [data-peers]")
            boss.wait_for_selector("#lRows >> text=No")
            assert visit(school.people["Leo"], "/academia").locator("text=Escuchar a tus compañeros").count() == 0
            boss.check("#lRows [data-peers]")
            boss.wait_for_selector("#lRows >> text=Sí")
            leo = visit(school.people["Leo"], "/academia")
            leo.click("text=Escuchar a tus compañeros")
            leo.wait_for_selector("#sessions option", state="attached")
            assert "Marta" in leo.inner_text("#sessions") and not leo.is_visible("#noteBox")

            for path in ("/academia", "/en/academy"):
                for width in (1280, 390):
                    page = visit(school.owner, path, width)
                    page.wait_for_selector("#recent tr")
                    for tab in ("resumen", "alumnos", "lecciones", "cursos", "ajustes"):
                        page.click(f"#tabs a[href='#{tab}']")
                        page.wait_for_selector(f"[data-view={tab}]")
                        fits(page)
            b.close()
    finally:
        srv.should_exit = True
    assert not errors, errors
