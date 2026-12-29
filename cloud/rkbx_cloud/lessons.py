"""Cursos, lecciones y entregas de una academia (pedido del usuario, 28 diciembre 2026).

- Un profesor reparte a sus alumnos en **cursos** y publica **lecciones** para un curso o para toda la academia: qué hay
  que hacer, las canciones que hay que usar (si las hay), una fecha y si los compañeros pueden escuchar lo entregado.
- **Canciones: una lista con enlace, nunca los archivos** (decisión del usuario): la web no distribuye música.
  :func:`parse_songs` entiende una lista pegada y :func:`songs_used` mira cuáles suenan en la sesión entregada.
- El alumno **entrega** una de las sesiones que ha subido desde que entró. Una por lección; puede cambiarla o retirarla.
- **Compañeros:** lo decide el profesor en cada lección (apagado de primeras) y puede cambiarlo en una entrega suelta.
  Solo alumnos del mismo curso, solo el nombre (no el correo), sin notas, sin descargar ni compartir.

Quién puede abrir qué está en :func:`playable`, que usan la lista, el audio y las notas de ``/academia/leccion/<id>/``;
parte de ``academies.visible`` (subidas desde que entró el alumno y sin retirada en marcha).
"""

from __future__ import annotations

import json
import re
import unicodedata
from datetime import datetime, timedelta, timezone
from html import escape
from typing import Callable

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, RedirectResponse
from sqlalchemy import delete, select
from sqlalchemy.orm import Session
from starlette.background import BackgroundTask

from . import academies, i18n, mail, service
from .db import (Academy, AcademyCourse, AcademyCourseMember, AcademyLesson, AcademyMember, CloudSession,
                 LessonSubmission, SessionNote, User, aware, utcnow)
from .mixlight_stages import text, text_block
from .service import ServiceError

MAX_COURSES, MAX_LESSONS, MAX_SONGS = 60, 400, 60
TEXT_CHARS = 4000
RECENT = 25                      # subidas que enseña el resumen del profesor
QUIET_DAYS = 14                  # sin subir nada en este tiempo: sale en el resumen

EN = {
    "Escribe el nombre del curso": "Enter the course name",
    "Tu academia ya tiene {n} cursos, el máximo": "Your academy already has {n} courses, the maximum",
    "Tu academia ya tiene {n} lecciones, el máximo: borra alguna antigua": "Your academy already has {n} lessons, the maximum: delete an old one",
    "Escribe el título de la lección": "Enter the lesson title",
    "Esa fecha no es válida": "That date isn't valid",
    "Una lección admite {n} canciones como mucho": "A lesson can have at most {n} songs",
    "Elige una sesión que hayas subido desde que entraste en la academia": "Choose a session you've uploaded since you joined the academy",
    "Todavía no has entregado nada en esta lección": "You haven't handed anything in for this lesson yet",
    "Solo un alumno puede entregar en una lección": "Only a student can hand in for a lesson",
    "Lección nueva: {title}": "New lesson: {title}",
    "{academy} ha publicado la lección «{title}». Ábrela para ver qué hay que hacer:\n\n{url}":
        "{academy} has published the lesson “{title}”. Open it to see what to do:\n\n{url}",
    "Lección: {title}": "Lesson: {title}",
}
i18n.EN.update(EN)
t = i18n.t


# ------------------------------------------------------------------ canciones
_URL = re.compile(r"https?://[\w.-]+(?::\d{1,5})?(?:[/?#][^\s|<>\"']*)?", re.I)
_BPM = re.compile(r"^(\d{2,3}(?:[.,]\d{1,2})?)(?:\s*bpm)?$", re.I)
_KEY = re.compile(r"^(?:(?:1[0-2]|[1-9])[ABab]|[A-G][#b♯♭]?(?:m|min|maj)?)$")
_INDEX = re.compile(r"^(?:\[?\d{1,2}(?::\d{2}){1,2}\]?|\d{1,3}[.)])\s+")          # «01:30 …», «3. …»
_HEADERS = {"title": re.compile(r"t[ií]t(?:le|ulo)|nombre", re.I), "artist": re.compile(r"artist", re.I),
            "bpm": re.compile(r"bpm", re.I), "key": re.compile(r"\bkey\b|tonalidad", re.I)}


def _song(title: str, artist: str = "", bpm=None, key: str = "", url: str = "") -> dict | None:
    title = text(title, 160)
    if not title:
        return None
    out: dict = {"title": title}
    if artist := text(artist, 160):
        out["artist"] = artist
    m = _BPM.match(str(bpm or "").strip())
    if m and 40 <= (v := float(m[1].replace(",", "."))) <= 250:
        out["bpm"] = round(v, 1)
    if _KEY.match(key := text(key, 8)):
        out["key"] = key.upper() if key[0].isdigit() else key
    if _URL.fullmatch(url := text(url, 500)):
        out["url"] = url
    return out


def parse_songs(raw) -> list[dict]:
    """Una canción por línea: «Artista - Título», y detrás, separados por ``|``, BPM, tonalidad y enlace en cualquier
    orden. También vale lo copiado del .txt que exporta Rekordbox (columnas con tabuladores y su cabecera) y un
    tracklist con tiempos."""
    out: list[dict] = []
    cols: dict[str, int] | None = None
    for line in str(raw or "")[:60_000].replace("\ufeff", "").splitlines():
        if not line.strip():
            continue
        cells = [c.strip() for c in line.split("\t")]
        if len(cells) > 2 and cols is None:
            found = {k: next((i for i, c in enumerate(cells) if rx.search(c)), None) for k, rx in _HEADERS.items()}
            if found["title"] is not None and found["artist"] is not None:
                cols = {k: i for k, i in found.items() if i is not None}
                continue
        if cols and len(cells) > max(cols["title"], cols["artist"]):
            song = _song(*(cells[cols[k]] if k in cols and cols[k] < len(cells) else "" for k in ("title", "artist", "bpm", "key")))
        else:
            url = m[0] if (m := _URL.search(line)) else ""
            parts = [p.strip() for p in re.split(r"[|\t]", line.replace(url, " ") if url else line) if p.strip()]
            bpm = key = ""
            rest = parts[:1]
            for p in parts[1:]:
                if not bpm and _BPM.match(p):
                    bpm = p
                elif not key and _KEY.match(p):
                    key = p
                else:
                    rest.append(p)
            name = _INDEX.sub("", " - ".join(rest)).strip(" -–—")
            artist, sep, title = (re.split(r"(\s[-–—]\s)", name, maxsplit=1) + ["", ""])[:3]
            song = _song(title, artist, bpm, key, url) if sep else _song(name or url, "", bpm, key, url)
        if song and song not in out:
            out.append(song)
    if len(out) > MAX_SONGS:
        raise ServiceError(400, "Una lección admite {n} canciones como mucho", params={"n": MAX_SONGS})
    return out


def songs_text(songs: list[dict]) -> str:
    """La lista tal como se escribe (:func:`parse_songs` la deja igual)."""
    return "\n".join(" | ".join(str(x) for x in (
        f"{s['artist']} - {s['title']}" if s.get("artist") else s["title"],
        f"{s['bpm']:g}" if s.get("bpm") else None, s.get("key"), s.get("url")) if x) for s in songs or [])


def _plain(value) -> str:
    v = unicodedata.normalize("NFKD", str(value or "").casefold())
    return "".join(c for c in v if not unicodedata.combining(c))


def _title_key(title) -> str:
    """Título para comparar: sin acentos ni signos, sin «feat. …» y sin «(Original Mix)»; un remix sigue siendo otro tema."""
    v = re.sub(r"[(\[]\s*(?:original|extended)(?:\s+(?:mix|version))?\s*[)\]]", " ", _plain(title))
    v = re.sub(r"[(\[]?\s*\b(?:feat|ft|featuring)\b\.?[^)\]]*[)\]]?", " ", v)
    return " ".join(re.findall(r"\w+", v))


def _played(data: dict) -> list[tuple[str, str]]:
    """(título, artista) de lo que suena en una sesión: lo que entra y sale en sus transiciones; sin ninguna, lo cargado."""
    trs = [x for x in data.get("transitions") or [] if isinstance(x, dict)]
    rows = [x.get(side) for x in trs for side in ("out", "in")] or data.get("tracks") or []
    return [(str(x["title"]), str(x.get("artist") or "")) for x in rows if isinstance(x, dict) and x.get("title")]


def songs_used(songs: list[dict], cs: CloudSession) -> dict | None:
    """→ ``{"used": n, "total": n, "missing": [título…]}``; ``None`` si la lección no pide canciones."""
    if not songs:
        return None
    try:
        data = json.loads(cs.data or "{}")
    except ValueError:
        data = {}
    heard: dict[str, list[set]] = {}
    for title, artist in _played(data):
        heard.setdefault(_title_key(title), []).append(set(re.findall(r"\w+", _plain(artist))))
    missing = []
    for song in songs:
        want = set(re.findall(r"\w+", _plain(song.get("artist"))))
        if not any(not want or not got or want & got for got in heard.get(_title_key(song["title"]), [])):
            missing.append(song["title"])
    return {"used": len(songs) - len(missing), "total": len(songs), "missing": missing}


# ------------------------------------------------------------------ consultas
def _course(db: Session, a: Academy, course_id) -> AcademyCourse:
    c = db.get(AcademyCourse, str(course_id or ""))
    if c is None or c.academy_id != a.id:
        raise ServiceError(404, "No existe")
    return c


def _students(a: Academy):
    return (AcademyMember.academy_id == a.id, AcademyMember.role == "student")


def _in_course(lesson: AcademyLesson):
    """Alumnos a los que va una lección (condición sobre ``AcademyMember``, además de :func:`_students`)."""
    if lesson.course_id is None:
        return ()
    return (AcademyMember.id.in_(select(AcademyCourseMember.member_id)
                                 .where(AcademyCourseMember.course_id == lesson.course_id)),)


def audience(db: Session, a: Academy, lesson: AcademyLesson) -> list[AcademyMember]:
    return list(db.scalars(select(AcademyMember).where(*_students(a), *_in_course(lesson)).order_by(AcademyMember.name)))


def _lesson(db: Session, a: Academy, lesson_id: str) -> AcademyLesson:
    x = db.get(AcademyLesson, lesson_id)
    if x is None or x.academy_id != a.id:
        raise ServiceError(404, "No existe")
    return x


def access(db: Session, user: User, lesson_id: str) -> tuple[AcademyMember, Academy, AcademyLesson]:
    """La lección, si ``user`` puede verla: un profesor de su academia, o un alumno a quien va y ya publicada."""
    found = academies.membership(db, user)
    if found is None:
        raise ServiceError(404, "No existe")
    me, a = found
    if not academies.is_live(a):
        raise ServiceError(403, "Esta academia no tiene la suscripción activa")
    lesson = _lesson(db, a, lesson_id)
    if me.role not in academies.TEACHERS and (
            lesson.published_at is None or
            db.scalar(select(AcademyMember.id).where(AcademyMember.id == me.id, *_in_course(lesson))) is None):
        raise ServiceError(404, "No existe")
    return me, a, lesson


def _handed_in(*where):
    """(entrega, alumno, sesión) de lo entregado que se puede ver ahora."""
    return (select(LessonSubmission, AcademyMember, CloudSession)
            .join(AcademyMember, AcademyMember.id == LessonSubmission.member_id)
            .join(CloudSession, CloudSession.id == LessonSubmission.session_id)
            .where(AcademyMember.role == "student", *academies.visible(AcademyMember), *where))


def open_to_peers(lesson: AcademyLesson, sub: LessonSubmission) -> bool:
    return lesson.peers if sub.peers is None else sub.peers


def playable(db: Session, user: User, lesson_id: str) -> tuple[AcademyMember, AcademyLesson, list]:
    """Lo que ``user`` puede escuchar en una lección: un profesor, todo; un alumno, lo de sus compañeros de curso que
    el profesor haya abierto (lo suyo lo tiene en ``/r/``)."""
    me, a, lesson = access(db, user, lesson_id)
    q = _handed_in(LessonSubmission.lesson_id == lesson.id, *_students(a)).order_by(AcademyMember.name, LessonSubmission.created_at)
    if me.role in academies.TEACHERS:
        return me, lesson, list(db.execute(q))
    rows = db.execute(q.where(AcademyMember.id != me.id, *_in_course(lesson)))
    return me, lesson, [r for r in rows if open_to_peers(lesson, r[0])]


def lesson_session(db: Session, user: User, lesson_id: str, cs_id: str, notes: bool = False) -> CloudSession:
    """Una sesión entregada que ``user`` puede escuchar. ``notes``: para leer y escribir notas (solo un profesor)."""
    me, _lesson_, rows = playable(db, user, lesson_id)
    cs = next((r[2] for r in rows if r[2].id == cs_id), None)
    if cs is None or (notes and me.role not in academies.TEACHERS):
        raise ServiceError(404, "No existe")
    return cs


def _is_late(lesson: AcademyLesson, at: datetime) -> bool:
    if not lesson.due:
        return False
    end = datetime.strptime(lesson.due, "%Y-%m-%d").replace(tzinfo=timezone.utc) + timedelta(days=1)
    return aware(at) >= end


def _teacher_notes(db: Session, session_ids) -> dict[str, int]:
    from sqlalchemy import func
    ids = list(session_ids)
    return dict(db.execute(select(SessionNote.session_id, func.count())
                           .where(SessionNote.session_id.in_(ids), SessionNote.by_teacher.is_(True))
                           .group_by(SessionNote.session_id)).all()) if ids else {}


def _public(lesson: AcademyLesson, courses: dict[str, str]) -> dict:
    return {"id": lesson.id, "title": lesson.title, "text": lesson.text or "", "songs": lesson.songs or [],
            "course": lesson.course_id, "course_name": courses.get(lesson.course_id or ""), "due": lesson.due,
            "peers": lesson.peers, "published": lesson.published_at is not None,
            "at": aware(lesson.published_at or lesson.created_at).isoformat()}


def _name(cs: CloudSession) -> str:
    return service._session_name(cs) or cs.source or cs.stem


def _submission(lesson: AcademyLesson, sub: LessonSubmission, cs: CloudSession, notes: int) -> dict:
    return {"id": sub.id, "session": cs.id, "name": _name(cs), "duration_s": cs.duration_s,
            "transitions": cs.transitions, "at": aware(sub.created_at).isoformat(), "late": _is_late(lesson, sub.created_at),
            "notes": notes, "peers": open_to_peers(lesson, sub), "songs": songs_used(lesson.songs, cs)}


def teacher_overview(db: Session, a: Academy, members: list[dict]) -> dict:
    """Lo que añade ``academies.info`` para un profesor: cursos, lecciones, las últimas subidas y, en cada alumno, sus
    cursos y lo que ha entregado (``members`` se completa aquí mismo)."""
    courses = list(db.scalars(select(AcademyCourse).where(AcademyCourse.academy_id == a.id).order_by(AcademyCourse.name)))
    names = {c.id: c.name for c in courses}
    students = {m["id"]: m for m in members if m["role"] == "student"}
    inside: dict[str, list[str]] = {c.id: [] for c in courses}
    for cid, mid in db.execute(select(AcademyCourseMember.course_id, AcademyCourseMember.member_id)
                               .where(AcademyCourseMember.course_id.in_(list(inside)))):
        if mid in students:
            inside[cid].append(mid)
    for m in students.values():
        m |= {"courses": [c.id for c in courses if m["id"] in inside[c.id]], "assigned": 0, "delivered": 0}
    lessons = list(db.scalars(select(AcademyLesson).where(AcademyLesson.academy_id == a.id)
                              .order_by(AcademyLesson.created_at.desc())))
    handed: dict[str, dict[str, str]] = {}
    where: dict[str, list[dict]] = {}                       # sesión → lecciones en las que está entregada
    titles = {x.id: x.title for x in lessons}
    for sub in db.scalars(select(LessonSubmission).join(AcademyMember, AcademyMember.id == LessonSubmission.member_id)
                          .join(CloudSession, CloudSession.id == LessonSubmission.session_id)
                          .where(*_students(a), *academies.visible(AcademyMember))):
        handed.setdefault(sub.lesson_id, {})[sub.member_id] = sub.session_id
        where.setdefault(sub.session_id, []).append({"id": sub.lesson_id, "title": titles.get(sub.lesson_id, "")})
    noted = _teacher_notes(db, where)
    out = []
    for x in lessons:
        to = inside.get(x.course_id, []) if x.course_id else list(students)
        got = handed.get(x.id, {})
        if x.published_at is not None:
            for mid in to:
                students[mid]["assigned"] += 1
                students[mid]["delivered"] += mid in got
        out.append(_public(x, names) | {"songs_text": songs_text(x.songs), "students": len(to),
                                        "delivered": sum(mid in got for mid in to),
                                        "pending": sum(sid not in noted for sid in got.values()),
                                        "url": i18n.url(f"/academia/leccion/{x.id}/")})
    rows = list(db.execute(select(AcademyMember, CloudSession).join(CloudSession, CloudSession.user_id == AcademyMember.user_id)
                           .where(*_students(a), *academies.visible(AcademyMember))
                           .order_by(CloudSession.created_at.desc()).limit(RECENT)))
    seen = _teacher_notes(db, [cs.id for _, cs in rows])
    recent = [{"id": cs.id, "member": m.id, "student": m.name or "", "name": _name(cs), "at": aware(cs.created_at).isoformat(),
               "duration_s": cs.duration_s, "transitions": cs.transitions, "notes": seen.get(cs.id, 0),
               "lessons": where.get(cs.id, []), "url": i18n.url(f"/academia/alumno/{m.id}/?s={cs.id}")} for m, cs in rows]
    return {"courses": [{"id": c.id, "name": c.name, "students": inside[c.id]} for c in courses],
            "lessons": out, "recent": recent, "quiet_days": QUIET_DAYS}


def lesson_detail(db: Session, a: Academy, lesson: AcademyLesson) -> dict:
    """Alumno por alumno, para su profesor: quién ha entregado y qué."""
    rows = {m.id: (sub, m, cs) for sub, m, cs in db.execute(_handed_in(LessonSubmission.lesson_id == lesson.id, *_students(a)))}
    notes = _teacher_notes(db, [r[2].id for r in rows.values()])
    people = audience(db, a, lesson)
    people += [r[1] for mid, r in rows.items() if mid not in {m.id for m in people}]          # ya no está en el curso
    url = i18n.url(f"/academia/leccion/{lesson.id}/")
    return {"id": lesson.id, "rows": [
        {"member": m.id, "name": m.name or "", "submission": None if m.id not in rows else
            _submission(lesson, rows[m.id][0], rows[m.id][2], notes.get(rows[m.id][2].id, 0)) | {"url": f"{url}?s={rows[m.id][2].id}"}}
        for m in people]}


def student_overview(db: Session, me: AcademyMember, a: Academy) -> dict:
    names = dict(db.execute(select(AcademyCourse.id, AcademyCourse.name)
                            .join(AcademyCourseMember, AcademyCourseMember.course_id == AcademyCourse.id)
                            .where(AcademyCourseMember.member_id == me.id)).all())
    lessons = [x for x in db.scalars(select(AcademyLesson).where(AcademyLesson.academy_id == a.id, AcademyLesson.published_at.is_not(None))
                                     .order_by(AcademyLesson.published_at.desc())) if x.course_id is None or x.course_id in names]
    mine = {sub.lesson_id: (sub, cs) for sub, _, cs in db.execute(_handed_in(LessonSubmission.member_id == me.id))}
    notes = _teacher_notes(db, [cs.id for _, cs in mine.values()])
    by_id = {x.id: x for x in lessons}
    mates = set(db.execute(select(AcademyCourseMember.course_id, AcademyCourseMember.member_id)
                           .where(AcademyCourseMember.course_id.in_(list(names)))).all())
    others = dict.fromkeys(by_id, 0)               # las mismas que deja oír `playable`, en una sola consulta
    for sub, m, _cs in db.execute(_handed_in(LessonSubmission.lesson_id.in_(list(by_id)), *_students(a), AcademyMember.id != me.id)):
        x = by_id[sub.lesson_id]
        others[x.id] += open_to_peers(x, sub) and (x.course_id is None or (x.course_id, m.id) in mates)
    out = []
    for x in lessons:
        got = mine.get(x.id)
        out.append(_public(x, names) | {
            "submission": _submission(x, *got, notes.get(got[1].id, 0)) | {"url": i18n.url(f"/r/?s={got[1].id}")} if got else None,
            "others": others[x.id], "url": i18n.url(f"/academia/leccion/{x.id}/")})
    own = db.scalars(select(CloudSession).where(*academies.visible(me)).order_by(CloudSession.started_at.desc(), CloudSession.created_at.desc()))
    return {"courses": sorted(names.values()), "lessons": out,
            "sessions": [{"id": cs.id, "name": _name(cs), "at": cs.started_at or aware(cs.created_at).isoformat(),
                          "duration_s": cs.duration_s} for cs in own]}


def pending(db: Session, user: User) -> list[dict]:
    """Lecciones que un alumno tiene sin entregar (la app las avisa al abrirse), la que antes vence primero."""
    found = academies.membership(db, user)
    if found is None or found[0].role != "student" or not academies.is_live(found[1]):
        return []
    rows = [{"id": x["id"], "title": x["title"], "due": x["due"]}
            for x in student_overview(db, *found)["lessons"] if not x["submission"]]
    return sorted(rows, key=lambda x: x["due"] or "9999")


# ------------------------------------------------------------------ cambios
def _set_students(db: Session, a: Academy, course: AcademyCourse, ids) -> None:
    ids = {str(x) for x in ids} if isinstance(ids, list) else set()
    known = set(db.scalars(select(AcademyMember.id).where(*_students(a), AcademyMember.id.in_(list(ids)))))
    db.execute(delete(AcademyCourseMember).where(AcademyCourseMember.course_id == course.id))
    db.add_all(AcademyCourseMember(course_id=course.id, member_id=x) for x in known)


def save_course(db: Session, a: Academy, data: dict, course: AcademyCourse | None = None) -> None:
    if course is None or "name" in data:
        name = text(data.get("name"), 80)
        if not name:
            raise ServiceError(400, "Escribe el nombre del curso")
    if course is None:
        n = len(db.scalars(select(AcademyCourse.id).where(AcademyCourse.academy_id == a.id)).all())
        if n >= MAX_COURSES:
            raise ServiceError(409, "Tu academia ya tiene {n} cursos, el máximo", params={"n": MAX_COURSES})
        course = AcademyCourse(academy_id=a.id, name=name)
        db.add(course)
        db.flush()
    elif "name" in data:
        course.name = name
    if "students" in data:
        _set_students(db, a, course, data["students"])
    db.commit()


def save_lesson(db: Session, a: Academy, data: dict, lesson: AcademyLesson | None = None) -> tuple[AcademyLesson, bool]:
    """→ (lección, si se acaba de publicar). Publicada una vez, no vuelve a borrador (sus alumnos ya la han visto)."""
    title = text(data.get("title"), 120)
    if not title:
        raise ServiceError(400, "Escribe el título de la lección")
    due = text(data.get("due"), 10) or None
    if due:
        try:
            due = datetime.strptime(due, "%Y-%m-%d").date().isoformat()
        except ValueError:
            raise ServiceError(400, "Esa fecha no es válida")
    course = _course(db, a, data["course"]).id if data.get("course") else None
    songs = parse_songs(data.get("songs"))
    if lesson is None:
        n = len(db.scalars(select(AcademyLesson.id).where(AcademyLesson.academy_id == a.id)).all())
        if n >= MAX_LESSONS:
            raise ServiceError(409, "Tu academia ya tiene {n} lecciones, el máximo: borra alguna antigua", params={"n": MAX_LESSONS})
        lesson = AcademyLesson(academy_id=a.id)
        db.add(lesson)
    lesson.title, lesson.text, lesson.songs, lesson.due = title, text_block(data.get("text"), TEXT_CHARS), songs, due
    if lesson.peers and not data.get("peers"):     # cerrarla cierra también lo que estuviera abierto suelto
        for x in db.scalars(select(LessonSubmission).where(LessonSubmission.lesson_id == lesson.id)):
            x.peers = None
    lesson.course_id, lesson.peers = course, bool(data.get("peers"))
    fresh = lesson.published_at is None and bool(data.get("published"))
    if fresh:
        lesson.published_at = utcnow()
    db.commit()
    return lesson, fresh


def submit(db: Session, user: User, lesson_id: str, cs_id) -> None:
    me, _a, lesson = access(db, user, lesson_id)
    if me.role != "student":
        raise ServiceError(403, "Solo un alumno puede entregar en una lección")
    cs = db.scalar(select(CloudSession).where(CloudSession.id == str(cs_id or ""), *academies.visible(me)))
    if cs is None:
        raise ServiceError(400, "Elige una sesión que hayas subido desde que entraste en la academia")
    sub = db.scalar(select(LessonSubmission).where(LessonSubmission.lesson_id == lesson.id, LessonSubmission.member_id == me.id))
    if sub is None:
        db.add(LessonSubmission(lesson_id=lesson.id, member_id=me.id, session_id=cs.id))
    elif sub.session_id != cs.id:                  # otra mezcla: lo que se dijera de la anterior ya no vale
        sub.session_id, sub.created_at, sub.peers = cs.id, utcnow(), None
    db.commit()


def withdraw(db: Session, user: User, lesson_id: str) -> None:
    me, _a, lesson = access(db, user, lesson_id)
    n = db.execute(delete(LessonSubmission).where(LessonSubmission.lesson_id == lesson.id, LessonSubmission.member_id == me.id)).rowcount
    if not n:
        raise ServiceError(404, "Todavía no has entregado nada en esta lección")
    db.commit()


def export(db: Session, user: User) -> list[dict]:
    """Entregas de una cuenta (copia de los datos, RGPD)."""
    rows = db.execute(select(LessonSubmission, AcademyLesson.title)
                      .join(AcademyLesson, AcademyLesson.id == LessonSubmission.lesson_id)
                      .join(AcademyMember, AcademyMember.id == LessonSubmission.member_id).where(AcademyMember.user_id == user.id))
    return [{"lesson": title, "session": x.session_id, "at": aware(x.created_at).isoformat()} for x, title in rows]


# ------------------------------------------------------------------ rutas
def register(app: FastAPI, auth: Callable, limit: Callable, body_json: Callable, review_page: Callable,
             serve_asset: Callable, public_json: Callable, notes_routes: Callable) -> None:
    s = app.state.settings
    Session_ = app.state.sessionmaker
    api, page = "/api/v1/academy", "/academia/leccion/{lesson_id}"

    def mine(db: Session, user: User) -> dict:
        return {"academy": academies.info(s, db, user)}

    # -------------------------------------------------------- escuchar lo entregado (rutas relativas de review.html)
    @app.get(page + "/")
    def lesson_page(request: Request, lesson_id: str):
        with Session_() as db:
            user = auth(request, db, required=False)
            if user is None:
                return RedirectResponse(i18n.login_url(request), status_code=303)
            title = access(db, user, lesson_id)[2].title
        return review_page(request, f'<b>{escape(t("Lección: {title}", title=title))}</b>'
                                    f'<a href="{i18n.url("/academia")}#leccion-{escape(lesson_id)}" style="color:#A6A6AE;text-decoration:none">{t("Academia")}</a>')

    @app.get(page + "/api/sessions")
    def lesson_list(request: Request, lesson_id: str):
        with Session_() as db:
            me, _x, rows = playable(db, auth(request, db), lesson_id)
            extra = {"notes": True} if me.role in academies.TEACHERS else {}
            return JSONResponse([service.review_list_item(cs) | {"name": f"{m.name} · {_name(cs)}"} | extra for _, m, cs in rows])

    @app.get(page + "/api/session/{cs_id}")
    def lesson_one(request: Request, lesson_id: str, cs_id: str):
        with Session_() as db:
            return public_json(service.session_json_for_review(lesson_session(db, auth(request, db), lesson_id, cs_id)))

    notes_routes(page, lambda request, db, user, cs_id:
                 lesson_session(db, user, request.path_params["lesson_id"], cs_id, notes=True))

    @app.get(page + "/{kind}/{cs_id}")
    def lesson_asset(request: Request, lesson_id: str, kind: str, cs_id: str):
        if kind not in ("audio", "peaks", "mixer"):
            raise ServiceError(404, "No existe")
        with Session_() as db:
            return serve_asset(lesson_session(db, auth(request, db), lesson_id, cs_id), kind, public=True)

    # -------------------------------------------------------- cursos (profesor)
    @app.post(api + "/courses")
    async def course_new(request: Request):
        data = await body_json(request)
        with Session_() as db:
            user = auth(request, db)
            save_course(db, academies.teacher_of(db, user)[1], data)
            return mine(db, user)

    @app.post(api + "/courses/{course_id}")
    async def course_edit(request: Request, course_id: str):
        data = await body_json(request)
        with Session_() as db:
            user = auth(request, db)
            a = academies.teacher_of(db, user)[1]
            save_course(db, a, data, _course(db, a, course_id))
            return mine(db, user)

    @app.delete(api + "/courses/{course_id}")
    def course_delete(request: Request, course_id: str):
        """Con sus lecciones y entregas; las sesiones siguen siendo de cada alumno."""
        with Session_() as db:
            user = auth(request, db)
            db.delete(_course(db, academies.teacher_of(db, user)[1], course_id))
            db.commit()
            return mine(db, user)

    # -------------------------------------------------------- lecciones (profesor)
    @app.post(api + "/songs")
    async def songs_preview(request: Request):
        """Cómo se entiende la lista de canciones, mientras se escribe."""
        data = await body_json(request)
        with Session_() as db:
            academies.teacher_of(db, auth(request, db))
        return {"songs": parse_songs(data.get("songs"))}

    def notify(mails: list[tuple[str, str]], subject: str) -> None:
        for to, body in mails:
            mail.send(s, to, subject, body)

    async def _save(request: Request, lesson_id: str | None) -> JSONResponse:
        limit(request, "lessons", 60, 600)
        data = await body_json(request)
        with Session_() as db:
            user = auth(request, db)
            a = academies.teacher_of(db, user)[1]
            x, fresh = save_lesson(db, a, data, _lesson(db, a, lesson_id) if lesson_id else None)
            task = None
            if fresh and data.get("notify"):
                link = s.base_url.rstrip("/") + i18n.url(f"/academia?leccion={x.id}")
                body = t("{academy} ha publicado la lección «{title}». Ábrela para ver qué hay que hacer:\n\n{url}",
                         academy=a.name, title=x.title, url=link)
                to = db.scalars(select(User.email).join(AcademyMember, AcademyMember.user_id == User.id).where(*_students(a), *_in_course(x)))
                task = BackgroundTask(notify, [(e, body) for e in to], f"[{s.brand_name}] {t('Lección nueva: {title}', title=x.title)}")
            return JSONResponse(mine(db, user) | {"id": x.id}, background=task)

    @app.post(api + "/lessons")
    async def lesson_new(request: Request):
        return await _save(request, None)

    @app.get(api + "/lessons/{lesson_id}")
    def lesson_rows(request: Request, lesson_id: str):
        with Session_() as db:
            a = academies.teacher_of(db, auth(request, db))[1]
            return lesson_detail(db, a, _lesson(db, a, lesson_id))

    @app.post(api + "/lessons/{lesson_id}")
    async def lesson_edit(request: Request, lesson_id: str):
        return await _save(request, lesson_id)

    @app.delete(api + "/lessons/{lesson_id}")
    def lesson_delete(request: Request, lesson_id: str):
        with Session_() as db:
            user = auth(request, db)
            db.delete(_lesson(db, academies.teacher_of(db, user)[1], lesson_id))
            db.commit()
            return mine(db, user)

    @app.post(api + "/lessons/{lesson_id}/submissions/{sub_id}")
    async def submission_edit(request: Request, lesson_id: str, sub_id: str):
        """Abrir o cerrar a los compañeros una entrega suelta."""
        data = await body_json(request)
        with Session_() as db:
            a = academies.teacher_of(db, auth(request, db))[1]
            x, sub = _lesson(db, a, lesson_id), db.get(LessonSubmission, sub_id)
            if sub is None or sub.lesson_id != x.id:
                raise ServiceError(404, "No existe")
            if not isinstance(data.get("peers"), bool):
                raise ServiceError(400, "Acción no válida")
            sub.peers = None if data["peers"] == x.peers else data["peers"]
            db.commit()
            return lesson_detail(db, a, x)

    # -------------------------------------------------------- entregar (alumno)
    @app.post(api + "/lessons/{lesson_id}/submission")
    async def hand_in(request: Request, lesson_id: str):
        data = await body_json(request)
        with Session_() as db:
            user = auth(request, db)
            submit(db, user, lesson_id, data.get("session"))
            return mine(db, user)

    @app.delete(api + "/lessons/{lesson_id}/submission")
    def take_back(request: Request, lesson_id: str):
        with Session_() as db:
            user = auth(request, db)
            withdraw(db, user, lesson_id)
            return mine(db, user)
