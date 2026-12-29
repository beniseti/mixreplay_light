"""Web de Mixlight en el servidor (/mixlight): catálogo automático, planos DIY, estáticos, editores y
montaje guardado en la cuenta (CLAUDE.md §19)."""

from __future__ import annotations

import importlib.util
import json
import math
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
WEB = ROOT / "cloud" / "rkbx_cloud" / "web"


def _tool(name: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / "cloud" / "tools" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# ------------------------------------------------------------ catálogo (sin servidor)
def test_catalog_json_is_generated_from_the_addon():
    """`mixlight_catalog.json` coincide con `rkbx_lights.catalog.build_catalog()` (si falla:
    `python cloud/tools/make_mixlight_catalog.py`)."""
    from rkbx_lights.catalog import build_catalog
    saved = json.loads((WEB / "mixlight_catalog.json").read_text(encoding="utf-8"))
    assert saved == json.loads(json.dumps(build_catalog())), "Regenera: python cloud/tools/make_mixlight_catalog.py"
    assert _tool("make_mixlight_catalog").render() == (WEB / "mixlight_catalog.json").read_text(encoding="utf-8")


def test_everything_in_the_catalog_has_a_description():
    """Un efecto, papel, regla o forma nuevos sin descripción hacen fallar este test."""
    from rkbx_lights import catalog as c
    from rkbx_lights.layout import SHAPES
    from rkbx_lights.show import DEFAULT_RULES
    from rkbx_lights.structure import ROLES
    for fx in c.effect_ids():
        info = c.EFFECTS.get(fx)
        assert info and all(info.get(k) for k in ("name_es", "name_en", "es", "en")), f"Falta la descripción de «{fx}»"
    for role in ROLES:
        assert role in c.ROLE_INFO and role in c.ROLE_RULES, f"Falta el papel «{role}» en catalog.py"
    covered = {k for rules in c.ROLE_RULES.values() for k in rules} | {k for m in c.MOMENTS.values() for k in m["rules"]}
    assert set(DEFAULT_RULES) <= covered, f"Reglas sin papel: {set(DEFAULT_RULES) - covered}"
    assert set(DEFAULT_RULES) <= set(c.RULES), f"Reglas sin nombre: {set(DEFAULT_RULES) - set(c.RULES)}"
    for s in SHAPES:
        assert s in c.SHAPES, f"Falta la forma «{s}»"
    used = {k for e in c.build_catalog()["effects"] for k in e["params"]}
    used |= {k for v in DEFAULT_RULES.values() for x in (v if isinstance(v, list) else [v]) for k in x.get("params", {})}
    assert used <= set(c.PARAMS), f"Parámetros sin nombre: {used - set(c.PARAMS)}"


def test_catalog_contents():
    from rkbx_lights.catalog import build_catalog
    from rkbx_lights.engine import BACKGROUND_FX, BEAT_FX
    cat = build_catalog()
    ids = {e["id"] for e in cat["effects"]}
    assert {"wave", "chase", "build", "prebuild", "off"} <= ids
    for e in cat["effects"]:
        assert e["background"] == (e["id"] in BACKGROUND_FX) and e["beat"] == (e["id"] in BEAT_FX)
    assert cat["limits"]["strips_per_board"] == 4 and cat["limits"]["boards"] >= 64
    assert [r["id"] for r in cat["roles"]][0] == "intro"
    assert cat["default_layout"]["strips"]


# ------------------------------------------------------------ planos DIY
def test_diy_json_is_generated_from_the_docs():
    mod = _tool("make_mixlight_diy")
    assert mod.render() == (WEB / "mixlight_diy.json").read_text(encoding="utf-8"), \
        "Regenera: python cloud/tools/make_mixlight_diy.py"


@pytest.mark.parametrize("name", ["placa_luces", "pcb_luces"])
def test_diy_english_docs_match_the_spanish_structure(name):
    """La traducción (docs/<nombre>.en.md) tiene los mismos apartados, tablas e imágenes."""
    es = (ROOT / "docs" / "luces" / f"{name}.md").read_text(encoding="utf-8")
    en = (ROOT / "docs" / "luces" / f"{name}.en.md").read_text(encoding="utf-8")

    def shape(md):
        return (len(re.findall(r"^#+ ", md, re.M)), len(re.findall(r"^\|", md, re.M)),
                sorted(re.findall(r"\]\(([^)]+)\)", md)), md.count("```"))
    assert shape(es) == shape(en)


def test_diy_converter():
    mod = _tool("make_mixlight_diy")
    title, html, files = mod.convert("# T\n\nHola **x** `a<b` [z](pcb/a.zip) ![i](b.png)\n\n- uno\n  sigue\n  - dos\n- tres\n\n"
                                     "| A | B |\n|---|---|\n| 1 | 2 |\n", "d")
    assert title == "T"
    assert "<strong>x</strong>" in html and "<code>a&lt;b</code>" in html
    assert 'href="files/pcb/a.zip" download' in html and 'src="files/b.png"' in html
    assert "<li>uno sigue\n<ul>\n<li>dos" in html and "<td>2</td>" in html
    assert sorted(files) == ["b.png", "pcb/a.zip"]


def test_dockerfile_copies_mixlight_files():
    docker = (ROOT / "cloud" / "Dockerfile").read_text(encoding="utf-8")
    assert "COPY src/rkbx_lights/web" in docker and "MIXLIGHT_WEB_DIR" in docker and "MIXLIGHT_DOCS_DIR" in docker
    for f in json.loads((WEB / "mixlight_diy.json").read_text(encoding="utf-8"))["files"]:
        assert f"docs/luces/{f}" in docker, f"El Dockerfile no copia docs/luces/{f}"
        assert (ROOT / "docs" / "luces" / f).is_file()


def test_fonts_are_included():
    fonts = ROOT / "src" / "rkbx_lights" / "web" / "fonts"
    assert (fonts / "OFL.txt").is_file()
    css = (ROOT / "src" / "rkbx_lights" / "web" / "mixlight.css").read_text(encoding="utf-8")
    for url in re.findall(r'url\("((?!data:)[^"]+)"\)', css):
        assert (fonts.parent / url).is_file(), url


def test_every_icon_is_drawn():
    """Los iconos van por CSS (data-icon): uno sin dibujo dejaría el botón vacío."""
    web = ROOT / "src" / "rkbx_lights" / "web"
    drawn = set(re.findall(r'\[data-icon="([\w-]+)"\]', (web / "mixlight.css").read_text(encoding="utf-8")))
    used = {"s-" + s for s in ("line", "arc", "circle", "corner", "rect", "vline", "zigzag", "text")}
    for f in [*web.glob("*.html"), *web.glob("*.js"), *WEB.glob("*.html"), *WEB.glob("*.js")]:
        used |= set(re.findall(r'(?:data-icon=|"data-icon": |dataset\.icon = )"([\w-]+)"', f.read_text(encoding="utf-8")))
    assert len(used) > 20 and used <= drawn, used - drawn


# ------------------------------------------------------------ servidor
pytest.importorskip("fastapi")
pytest.importorskip("sqlalchemy")
pytest.importorskip("httpx")

from fastapi.testclient import TestClient  # noqa: E402

from rkbx_cloud import mixlight  # noqa: E402
from rkbx_cloud.app import create_app  # noqa: E402
from rkbx_cloud.settings import Settings  # noqa: E402

CSRF = {"X-Requested-With": "rkbx"}


def make_client(tmp_path, **kw):
    s = Settings(base_url="http://testserver", secret_key="k" * 32,
                 database_url=f"sqlite:///{tmp_path / 'db.sqlite'}", local_storage_dir=str(tmp_path / "files"),
                 cleanup_interval_h=0, **kw)
    return TestClient(create_app(s), follow_redirects=False)


@pytest.fixture
def client(tmp_path):
    return make_client(tmp_path)


def login(c, email="dj@example.com"):
    r = c.post("/api/v1/auth/register", json={"email": email, "password": "secreto123", "accept_terms": True})
    assert r.status_code == 201, r.text


def test_landing_in_both_languages(client):
    r = client.get("/mixlight/")
    assert r.status_code == 200 and '<html lang="es">' in r.text and r.headers["content-language"] == "es"
    assert "{{" not in r.text and "Próximamente" in r.text
    assert 'href="/mixlight/static/mixlight.css"' in r.text and 'hreflang="en"' in r.text
    assert 'class="ml-langs"' in r.text
    en = client.get("/en/mixlight/")
    assert en.status_code == 200 and '<html lang="en">' in en.text and "Coming soon" in en.text
    assert 'href="/en/mixlight/diy/"' in en.text and 'href="/en/login"' in en.text
    assert client.get("/mixlight").headers["location"] == "/mixlight/"
    assert client.get("/en/mixlight").headers["location"] == "/en/mixlight/"
    # quien eligió inglés en el selector va a la versión en inglés
    client.cookies.set("lang", "en")
    assert client.get("/mixlight/").headers["location"] == "/en/mixlight/"


def test_landing_download_buttons(tmp_path):
    c = make_client(tmp_path, mixlight_download_url="https://dl.example.com/ml.exe",
                    download_url="https://dl.example.com/mr.exe")
    r = c.get("/mixlight/")
    assert 'href="/mixlight/descargar"' in r.text
    assert "https://dl.example.com/mr.exe" not in r.text      # Mixlight es independiente: no pide instalar MixReplay
    assert "btn-off" not in r.text


def test_mixreplay_landing_links_to_mixlight(client):
    assert 'href="/mixlight/"' in client.get("/", headers={"accept-language": "es"}).text
    assert 'href="/en/mixlight/"' in client.get("/en/").text


def test_diy_page_and_files(client):
    r = client.get("/mixlight/diy/")
    assert r.status_code == 200 and "74AHCT125" in r.text and 'id="placa"' in r.text and 'id="pcb"' in r.text
    assert 'src="files/esquema_luces.png"' in r.text
    en = client.get("/en/mixlight/diy/")
    assert "Parts list" in en.text and "Lista de material" not in en.text
    z = client.get("/en/mixlight/diy/files/pcb/mixreplay_luces_gerbers.zip")
    assert z.status_code == 200 and z.headers["content-type"] == "application/zip"
    assert "attachment" in z.headers["content-disposition"]
    assert client.get("/mixlight/diy/files/esquema_luces.png").headers["content-type"] == "image/png"
    for bad in ("placa_luces.md", "esquema_luces.svg", "../CLAUDE.md", "src/placa_luces.py"):
        assert client.get(f"/mixlight/diy/files/{bad}").status_code == 404, bad


def test_static_files_only_allowed(client):
    assert client.get("/mixlight/static/mixlight.css").headers["content-type"].startswith("text/css")
    assert client.get("/mixlight/static/fx-preview.js").headers["content-type"].startswith("text/javascript")
    assert client.get("/mixlight/static/fonts/Archivo-Variable.woff2").headers["content-type"] == "font/woff2"
    assert client.get("/mixlight/static/vendor/three/three.module.min.js").status_code == 200
    for bad in ("../catalog.py", "..%2Fcatalog.py", "vendor/three/LICENSE", ".hidden.css", "", "nope.css",
                "fonts/../../layout.py"):
        assert client.get(f"/mixlight/static/{bad}").status_code in (404, 405), bad


def test_every_page_has_the_logo_and_a_way_home(client):
    """Pedido del usuario: desde cualquier página se vuelve a la portada (logo) y a MixReplay."""
    pages = {"": "", "escenario/": "escenario/", "vista-previa/": "vista-previa/", "prueba/": "prueba/", "tienda/": "tienda/", "clubs/": "clubs/",
             "perfiles/": None,
             "diy/": None}
    for pre in ("", "/en"):
        for p, current in pages.items():
            html = client.get(f"{pre}/mixlight/{p}").text
            assert html.count('class="ml-bar') == 1 and "{{" not in html, (pre, p)
            assert f'<a class="ml-logo" href="{pre}/mixlight/"' in html, (pre, p)
            assert html.count('href="/mixlight/static/mixlight-icon.svg"') == 1, (pre, p)     # su icono, no el de MixReplay
            assert 'href="/favicon.ico"' not in html, (pre, p)
            assert f'<a class="other" href="{pre}/?web=1">' in html, (pre, p)       # con sesión, «/» lleva a /r/
            if current is not None:
                assert f'href="{pre}/mixlight/{current}" aria-current="page"' in html, (pre, p)


def test_editor_pages(tmp_path):
    web = tmp_path / "web"
    (web / "i18n").mkdir(parents=True)
    (web / "escenario.html").write_text('<!doctype html><html lang="es"><body>{{LANGS}} Escenario '
                                        '<script src="../static/x.js"></script></body></html>', encoding="utf-8")
    (web / "i18n" / "escenario.en.json").write_text('{" Escenario ": " Stage "}', encoding="utf-8")
    c = make_client(tmp_path, mixlight_web_dir=str(web))
    r = c.get("/mixlight/escenario/")
    assert r.status_code == 200 and "Escenario" in r.text and 'class="ml-langs"' in r.text
    en = c.get("/en/mixlight/escenario/")
    assert "Stage" in en.text and '<html lang="en">' in en.text
    assert c.get("/mixlight/escenario").headers["location"] == "/mixlight/escenario/"
    assert c.get("/mixlight/vista-previa/").status_code == 404
    assert c.get("/mixlight/api/info").json()["pages"] == ["escenario"]


def test_info_catalog_and_demo_api(client):
    info = client.get("/mixlight/api/info").json()
    assert info["mode"] == "cloud" and info["logged_in"] is False and info["can_send"] is False and info["lang"] == "es"
    assert client.get("/en/mixlight/api/info").json()["lang"] == "en"
    assert client.get("/mixlight/api/catalog").json() == mixlight.catalog()
    assert client.get("/mixlight/api/tracks").json() == []
    assert client.get("/mixlight/api/show/1").status_code == 404
    assert client.get("/mixlight/api/analysis/1").status_code == 404
    login(client)
    assert client.get("/mixlight/api/info").json()["logged_in"] is True


def test_web_starts_from_the_example_stage(client):
    """La web es para toquetear: todos empiezan en el mismo escenario (guardar y compartir: test_mixlight_stages)."""
    from rkbx_lights.layout import normalize_layout
    example = mixlight.catalog()["default_layout"]
    login(client)
    assert client.put("/mixlight/api/layout", json=example, headers=CSRF).status_code == 405
    assert client.get("/mixlight/api/layout").json() == {"layout": example, "saved": False}
    assert len(normalize_layout(example)) == len(example["strips"])      # la app lo entiende entero
    for page in ("tiras", "efectos"):                                   # solo en el PC
        assert client.get(f"/mixlight/{page}/").headers["location"] == "/mixlight/escenario/"
        assert client.get(f"/en/mixlight/{page}").headers["location"] == "/en/mixlight/escenario/"
    assert client.get("/mixlight/api/info").json()["pages"] == ["escenario", "vista-previa"]


def test_preview_serves_the_demo_session_with_lights(tmp_path):
    from tests.web.test_cloud import app_token, register, upload, H
    from rkbx_cloud.db import User
    c = make_client(tmp_path)
    app = c.app
    assert c.get("/mixlight/api/sessions").json() == []
    assert c.get("/mixlight/api/session/demo").status_code == 404
    register(c)
    sid = upload(c, app_token(c)).json()["id"]
    with app.state.sessionmaker() as db:
        db.query(User).one().is_admin = True
        db.commit()
    assert c.post(f"/api/v1/sessions/{sid}/demo", headers=H).status_code == 200
    guest = type(c)(app)
    lst = guest.get("/mixlight/api/sessions").json()
    assert lst[0]["id"] == "demo" and lst[0]["has_audio"]
    d = guest.get("/mixlight/api/session/demo").json()
    assert d["mix"]["decks"] == 2 and d["audio_url"] == f"/demo/audio/{sid}"
    assert guest.get("/en/mixlight/api/sessions").json()[0]["title"] == "Example session"
    assert guest.get("/mixlight/api/session/otra").status_code == 404


def test_own_uploaded_sessions_in_the_preview(tmp_path):
    """Las sesiones grabadas con Mixlight y subidas a la cuenta se ven con luces, solo por su dueño."""
    from tests.web.test_cloud import app_token, register, upload
    from rkbx_cloud import service
    from rkbx_cloud.db import CloudSession
    c = make_client(tmp_path)
    app, store = c.app, c.app.state.storage
    register(c)
    auth = app_token(c)
    plain = upload(c, auth)
    assert plain.json()["has_lights"] is False
    sid = plain.json()["id"]
    assert c.get("/mixlight/api/sessions").json() == []              # sin luces: no sale
    assert c.get(f"/mixlight/api/session/{sid}").status_code == 404
    assert "lights_url" not in c.get("/r/api/sessions").json()[0]

    # Una subida antes de este cambio: se mira al arrancar el servidor
    mix = {"decks": 2, "columns": ["t"], "samples": [[0]], "waves": {"x": 1},
           "lights": {"tracks": {"a": {"timeline": [{"beat": 1, "fx": "wave", "params": {}}]}}}}
    with app.state.sessionmaker() as db:
        cs = db.get(CloudSession, sid)
        cs.has_lights = None
        db.commit()
        real = store.read
        store.read = lambda *a, **k: json.dumps(mix).encode()
        assert service.fill_lights(db, store) == 1 and service.fill_lights(db, store) == 0
    lst = c.get("/mixlight/api/sessions").json()
    assert [(x["id"], x["title"], x["has_audio"]) for x in lst] == [(sid, "Techno", True)]
    d = c.get(f"/mixlight/api/session/{sid}").json()
    assert d["mine"] and "own" not in d and d["audio_url"] == f"/r/audio/{sid}"
    assert d["mix"]["lights"] == mix["lights"] and "waves" not in d["mix"]
    assert c.get("/r/api/sessions").json()[0]["lights_url"] == f"/mixlight/vista-previa/?session={sid}"
    assert c.get("/en/r/api/sessions").json()[0]["lights_url"] == f"/en/mixlight/vista-previa/?session={sid}"
    assert c.get("/api/v1/sessions").json()["sessions"][0]["has_lights"] is True

    other = type(c)(app)                                              # ni sin cuenta ni con otra
    assert other.get("/mixlight/api/sessions").json() == []
    assert other.get(f"/mixlight/api/session/{sid}").status_code == 404
    register(other, "otra@example.com")
    assert other.get("/mixlight/api/sessions").json() == []
    assert other.get(f"/mixlight/api/session/{sid}").status_code == 404
    store.read = real


def test_lights_check_never_breaks_an_upload(tmp_path, monkeypatch):
    from tests.web.test_cloud import app_token, register, upload
    from rkbx_cloud.db import CloudSession
    c = make_client(tmp_path)
    register(c)
    store, real = c.app.state.storage, c.app.state.storage.read

    def read(key, *a):
        if "mixer" in key:
            raise OSError("almacenamiento caído")
        return real(key, *a)
    monkeypatch.setattr(store, "read", read)
    assert upload(c, app_token(c)).status_code == 200
    with c.app.state.sessionmaker() as db:
        assert db.query(CloudSession).one().has_lights is None        # se vuelve a mirar al arrancar


def _wav(seconds=30, rate=8000):
    """Un tono que sube: cada segundo vale 1000 más que el anterior (se sabe de qué parte es un trozo)."""
    import io
    import numpy as np
    sf = pytest.importorskip("soundfile")
    f = io.BytesIO()
    sf.write(f, np.repeat(np.arange(seconds, dtype="int16") * 1000, rate), rate, format="FLAC", subtype="PCM_16")
    return f.getvalue()


def _read_wav(data):
    import io
    import soundfile as sf
    return sf.read(io.BytesIO(data), dtype="int16")


def _lit_session(tmp_path, monkeypatch):
    """Dueño con correo de prueba y una sesión con luces y un audio de verdad."""
    from tests.web.test_cloud import _confirm_token, _set_plan, app_token, register, upload
    from rkbx_cloud import mail
    from rkbx_cloud.db import CloudSession
    sent = []
    monkeypatch.setattr(mail, "send", lambda s, to, subject, body: sent.append((to, subject, body)) or True)
    c = make_client(tmp_path, smtp_host="smtp.example", smtp_from="no-reply@example.com")
    register(c)
    c.post("/api/v1/auth/confirm", json={"token": _confirm_token(sent)})
    _set_plan(c.app, "dj@example.com", "normal")
    sid = upload(c, app_token(c), seconds=30).json()["id"]
    store = c.app.state.storage
    mix = {"decks": 2, "columns": ["t", "d1_fader", "d1_playing", "d1_pos", "d1_bpm"], "waves": {"x": 1},
           "samples": [[i, 1, 1, i, 120] for i in range(31)], "initial": [{"t": 0, "deck": 1, "anlz_path": "a", "title": "Tema"}],
           "lights": {"tracks": {"a": {"timeline": [{"beat": 1, "fx": "wave", "params": {"beats": 4}}, {"beat": 33, "fx": "pulse", "params": {"bpm": "live"}}],
                                       "analysis": {"beats_ms": [500 * i for i in range(64)], "phrases": [[1, "Up"], [33, "Chorus"]]}}}}}
    with c.app.state.sessionmaker() as db:
        cs = db.get(CloudSession, sid)
        cs.has_lights = True
        akey, mkey = cs.files["audio"]["key"], cs.files["mixer"]["key"]
        db.commit()
    real, audio = store.read, _wav()
    blobs = {mkey: json.dumps(mix).encode(), akey: audio}

    def read(key, start=None, end=None):
        data = blobs.get(key)
        return real(key, start, end) if data is None else data if start is None else data[start:end + 1]
    size = store.size
    monkeypatch.setattr(store, "read", read)
    monkeypatch.setattr(store, "size", lambda key: len(blobs[key]) if key in blobs else size(key))
    return c, sid, sent


def test_clip_of_a_session_for_the_video(tmp_path, monkeypatch):
    """El vídeo pide al servidor solo el tramo elegido; únicamente de sesiones propias."""
    c, sid, _ = _lit_session(tmp_path, monkeypatch)
    r = c.get(f"/mixlight/api/session/{sid}/clip?start=10.5&length=5")
    assert r.status_code == 200 and r.headers["content-type"] == "audio/wav"
    data, rate = _read_wav(r.content)
    assert rate == 8000 and len(data) == 5 * rate and data[0] == 10000 and data[-1] == 15000
    assert len(_read_wav(c.get(f"/mixlight/api/session/{sid}/clip?start=-3&length=900").content)[0]) == 30 * 8000   # lo que haya
    for q in ("start=100&length=5", "start=0&length=0", "start=nan&length=5"):
        assert c.get(f"/mixlight/api/session/{sid}/clip?{q}").status_code == 422
    from tests.web.test_cloud import register
    other = type(c)(c.app)
    assert other.get(f"/mixlight/api/session/{sid}/clip").status_code == 404
    assert other.get("/mixlight/api/session/demo/clip").status_code == 404
    register(other, "otra@example.com")
    assert other.get(f"/mixlight/api/session/{sid}/clip").status_code == 404


def test_shared_link_opens_the_session_with_its_lights(tmp_path, monkeypatch):
    from tests.web.test_cloud import share_link
    c, sid, _ = _lit_session(tmp_path, monkeypatch)
    link = share_link(c, sid)
    url, token = link["url"][link["url"].index("/s/"):], link["url"].rstrip("/").split("/")[-1]
    anyone = type(c)(c.app)                                             # sin cuenta ni contraseña
    r = anyone.get(url + "?luces=1&stage=rave", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == f"/mixlight/vista-previa/?enlace={token}&stage=rave"
    r = anyone.get(url + "?luces=1&stage=//mal.example", follow_redirects=False)
    assert r.headers["location"] == f"/mixlight/vista-previa/?enlace={token}"
    assert "noindex" in anyone.get(f"/mixlight/vista-previa/?enlace={token}").text
    assert anyone.get(f"{url}api/sessions").json()[0]["lights_url"].endswith(f"?enlace={token}")
    d = anyone.get(f"{url}api/lights").json()
    assert d["shared"] and "mine" not in d and "waves" not in d["mix"] and d["audio_url"] == f"/s/{token}/audio/{sid}"
    assert c.get(f"/api/v1/sessions/{sid}/share").json()["share"]["views"] == 1
    assert anyone.get(d["audio_url"], follow_redirects=False).status_code == 302
    assert anyone.get(f"/mixlight/api/session/{sid}/clip").status_code == 404          # el vídeo lo hace su dueño
    c.delete(f"/api/v1/sessions/{sid}/share", headers={"X-Requested-With": "rkbx"})
    assert anyone.get(f"{url}api/lights").status_code == 410


def test_video_and_share_dialogs(tmp_path, monkeypatch):
    """Elegir tramo, escenario y forma; el MP4 sale entero (o, sin H.264 en ese navegador, lo dice)."""
    sync_api = pytest.importorskip("playwright.sync_api")
    c, sid, _ = _lit_session(tmp_path, monkeypatch)

    def relay(route, who=c):
        req = route.request
        r = who.request(req.method, req.url.replace("https://mix.test", ""), content=req.post_data_buffer,
                      headers={k: v for k, v in req.headers.items() if k in ("content-type", "x-requested-with")})
        route.fulfill(status=r.status_code, body=r.content, content_type=r.headers.get("content-type", ""))

    with sync_api.sync_playwright() as p:
        b = None
        for channel in ("chrome", "msedge", None):                    # el Chromium de Playwright no lleva H.264
            try:
                b = p.chromium.launch(**({"channel": channel} if channel else {}))
                break
            except Exception:  # noqa: BLE001
                continue
        if b is None:
            pytest.skip("sin navegador para Playwright")
        page = b.new_page(viewport={"width": 1200, "height": 760})
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.route("**/*", lambda route: relay(route))
        page.goto(f"https://mix.test/mixlight/vista-previa/?session={sid}")
        page.wait_for_function("!document.querySelector('#play').disabled")
        assert page.is_visible("#doShare")
        page.click("#doVideo")
        page.wait_for_function("document.querySelector('#vRange').textContent")
        before = page.inner_text("#vRange")
        assert before == "0:11 – 0:26"                                # 5 s antes del drop (compás 9)
        page.click("#vFwd")
        assert page.inner_text("#vRange") == "0:12 – 0:27"
        page.check('[name=vLen][value="60"]', force=True)
        assert page.inner_text("#vRange") == "0:00 – 0:30"            # no más de lo que dura
        page.check('[name=vLen][value="15"]', force=True)
        page.check("[name=vShape][value=square]", force=True)
        page.select_option("#vStage", "habitacion")
        assert page.eval_on_selector("#vCanvas", "c => [c.width, c.height]") == [540, 540]
        # El contenedor MP4, con muestras de mentira: cajas en orden y posiciones que apuntan a su sitio
        got = page.evaluate("""async () => {
          const { mp4 } = await import("../static/video.js");
          const S = (n, d, k) => Array.from({ length: n }, (_, i) => ({ data: new Uint8Array(10 + i % 5).fill(k), key: i % 60 === 0, ts: Math.round(i * d * 1e6) }));
          const blob = mp4({ w: 1080, h: 1920, fps: 30, seconds: 3, V: { samples: S(90, 1 / 30, 7), desc: new Uint8Array([1, 2, 3]) }, A: { samples: S(141, 1024 / 48000, 9), desc: null } });
          const b = new Uint8Array(await blob.arrayBuffer()), v = new DataView(b.buffer), top = [], stco = [];
          const walk = (at, end, deep) => { while (at < end) { const n = v.getUint32(at), t = String.fromCharCode(...b.slice(at + 4, at + 8)); if (!deep) top.push(t);
            if (["moov", "trak", "mdia", "minf", "stbl"].includes(t)) walk(at + 8, at + n, true);
            if (t === "stco") stco.push(Array.from({ length: v.getUint32(at + 12) }, (_, i) => b[v.getUint32(at + 16 + 4 * i)])); at += n; } return at; };
          return [top, stco, walk(0, b.length, false) === b.length]; }""")
        assert got == [["ftyp", "moov", "mdat"], [[7, 7, 7], [9, 9, 9]], True]
        # Chrome no comparte más de 50 MB: los vídeos largos llevan menos datos por segundo
        sizes = page.evaluate("""async () => { const { videoBits, SHARE_MAX } = await import("../static/video.js");
          return [15, 30, 60].map((s) => [videoBits(s), s * (videoBits(s) + 192000) / 8 / SHARE_MAX]); }""")
        assert sizes[0][0] == sizes[1][0] == 10_000_000 and all(part < 0.85 for _, part in sizes), sizes
        page.evaluate("""() => { navigator.canShare = () => true; navigator.share = async (d) => { window.shared = d; throw window.shareError; };
          window.shareError = new DOMException("Permission denied", "NotAllowedError"); }""")
        page.click("#vMake")
        page.wait_for_function("!document.querySelector('#vResult').hidden || !document.querySelector('#vMsg').hidden", timeout=120000)
        assert page.is_visible("#vResult") or "Chrome" in page.inner_text("#vMsg")
        if page.is_visible("#vResult"):
            assert page.inner_text("#vSize").startswith("MP4 · 1080 × 1080 · 15 s")
            # Junto al vídeo, el enlace público de la sesión entera, listo para copiar
            assert page.is_visible("#vNoLink") and not page.is_visible("#vHasLink")
            page.click("#vLinkNew")
            page.wait_for_selector("#vHasLink:visible")
            assert page.is_visible("#vOut") and not page.is_visible("#vNoLink")
            url = page.input_value("#vUrl")
            assert "/s/" in url and url.endswith("?luces=1&stage=habitacion")
            page.evaluate("Object.defineProperty(navigator, 'clipboard', { value: { writeText: async (x) => { window.copied = x; } } })")
            page.click("#vCopy")
            page.wait_for_function("window.copied")
            assert page.evaluate("window.copied") == url
            # Compartir el vídeo: va con el enlace y, si el navegador no quiere, se dice por qué
            page.click("#vShare")
            page.wait_for_selector("#vMsg:visible")
            assert page.evaluate("[shared.files[0].type, shared.text]") == ["video/mp4", url]
            assert "Permission denied" in page.inner_text("#vMsg")
            page.evaluate("window.shareError = new DOMException('x', 'AbortError')")            # cerrar el menú no es un error
            page.click("#vShare")
            page.wait_for_function("document.querySelector('#vMsg').hidden")
        page.click("#vClose")
        page.click("#doShare")
        page.wait_for_selector("#lOff:visible, #lOn:visible")
        if page.is_visible("#lOff"):                                  # sin H.264 aún no se había compartido
            page.click("#lCreate")
            page.wait_for_selector("#lOn:visible")
        assert "?luces=1&stage=habitacion" in page.input_value("#lUrl")
        assert page.get_attribute("#lWa", "href").startswith("https://wa.me/?text=")
        shared = page.input_value("#lUrl")
        shared = shared[shared.index("/s/"):].split("?")[0]
        visitor = b.new_context().new_page()                          # otra persona, sin cuenta
        plain = type(c)(c.app)
        visitor.on("pageerror", lambda e: errors.append(str(e)))
        visitor.route("**/*", lambda route: relay(route, plain))
        visitor.goto(f"https://mix.test/mixlight/vista-previa/?enlace={shared.strip('/').split('/')[-1]}&stage=habitacion")
        visitor.wait_for_function("!document.querySelector('#play').disabled")
        assert "Sesión compartida" in visitor.inner_text("#inviteTitle")
        assert not visitor.is_visible("#doShare") and not visitor.is_visible("#doVideo")
        page.on("dialog", lambda d: d.accept())
        page.click("#lStop")
        page.wait_for_selector("#lOff:visible")
        assert plain.get(shared).status_code == 410
        b.close()
    assert not errors


def test_dj_and_crowd_views_only_turn_the_camera(client):
    """«Ver como DJ» / «Ver como espectador»: los ojos no se mueven del sitio, solo gira la mirada."""
    sync_api = pytest.importorskip("playwright.sync_api")

    def relay(route):
        req = route.request
        r = client.request(req.method, req.url.replace("http://mix.test", ""), content=req.post_data_buffer)
        route.fulfill(status=r.status_code, body=r.content, content_type=r.headers.get("content-type", ""))

    with sync_api.sync_playwright() as p:
        try:
            b = p.chromium.launch()
        except Exception as exc:  # noqa: BLE001 - sin Chromium instalado
            pytest.skip(f"sin Chromium para Playwright: {exc}")
        page = b.new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.route("**/*", relay)
        page.goto("http://mix.test/mixlight/escenario/")
        page.wait_for_function("window.mixlightStage !== undefined")
        layout = "JSON.stringify(window.mixlightStage.getLayout())"
        before = page.evaluate(layout)
        box = page.locator("#view canvas").bounding_box()
        cx, cy = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
        eye = lambda: page.evaluate("window.mixlightStage.eye")  # noqa: E731
        for name in ("dj", "crowd"):
            page.click(f'[data-pov="{name}"]')
            assert page.evaluate("window.mixlightStage.pov") == name
            a = eye()
            page.mouse.move(cx, cy)
            page.mouse.down()
            page.mouse.move(cx + 120, cy + 40, steps=4)
            page.mouse.up()
            page.mouse.wheel(0, 400)
            page.evaluate("window.mixlightStage.zoomBy(2)")
            page.wait_for_timeout(150)
            z = eye()
            assert (a["x"], a["y"], a["z"]) == (z["x"], z["y"], z["z"])
            assert z["yaw"] != a["yaw"] and z["pitch"] != a["pitch"]
            page.click('[data-pov="exit"]')
            assert page.evaluate("window.mixlightStage.pov") is None
        assert page.evaluate(layout) == before          # arrastrar no ha movido ninguna tira
        page.click("#vtop")
        page.wait_for_timeout(150)
        assert page.locator(".stage-pov:visible").count() == 0
        # en la web: sin «Mis tiras», «Efectos» ni «Guardar» del PC; el botón del ejemplo vuelve a él
        assert page.locator(".ml-nav a").all_inner_texts() == ["Inicio", "Vista previa", "Configurador", "Con tu sesión",
                                                               "Controlador", "Clubs", "MixReplay"]
        assert not page.locator("#save").is_visible() and not page.locator("#cancel").is_visible()
        page.on("dialog", lambda d: d.accept())
        page.fill("#length", "100")
        page.dispatch_event("#length", "change")
        assert page.evaluate(layout) != before
        page.click('[data-stage="discoteca"]')
        page.wait_for_function("n => window.mixlightStage.getLayout().strips[0].length_cm === n", arg=json.loads(before)["strips"][0]["length_cm"])
        assert page.evaluate(layout) == before
        assert not errors
        b.close()


def test_every_strip_of_the_example_stages_lights_up():
    """`fx.js` se quedaba con las 32 primeras tiras: las demás no se encendían nunca en la web."""
    import shutil
    import subprocess
    if not shutil.which("node"):
        pytest.skip("hace falta node")
    web = ROOT / "src" / "rkbx_lights" / "web"
    stages = {f.stem: json.loads(f.read_text(encoding="utf-8"))["strips"] for f in web.glob("example_*.json")}
    js = f"""import {{ readFileSync }} from "node:fs";
import {{ LightFx }} from {json.dumps((web / "fx.js").as_uri())};
const out = {{}};
for (const [name, strips] of Object.entries(JSON.parse(readFileSync(0, "utf8")))) {{
  const f = new LightFx(); f.setLayout(strips, 1); f.apply({{ fx: "color", color: "#ffffff" }}, 0);
  const lit = new Set(); f.forEachLed(1000, (s, i, z, c) => {{ if (c[0] > 200) lit.add(s); }});
  out[name] = lit.size;
}}
console.log(JSON.stringify(out));"""
    r = subprocess.run(["node", "--input-type=module", "-e", js], input=json.dumps(stages), capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    assert max(map(len, stages.values())) > 32
    assert json.loads(r.stdout) == {name: len(strips) for name, strips in stages.items()}


def test_example_stages_fit_the_limits():
    """Discoteca, club grande (dos plantas) y rave: dentro de los límites y la app entiende sus tiras."""
    from collections import Counter
    from rkbx_lights import layout as LY
    from rkbx_lights.layout import SAFE_PINS, normalize_layout
    from rkbx_cloud.mixlight_stages import OUTFITS, POSES
    wear = {}
    web = ROOT / "src" / "rkbx_lights" / "web"
    js = (web / "layout.js").read_text(encoding="utf-8")
    kinds = {}
    for name in ("example_layout.json", "example_club.json", "example_rave.json", "example_room.json",
                 "example_christmas.json", "example_halloween.json"):
        assert f'"{name}"' in js
        lay = json.loads((web / name).read_text(encoding="utf-8"))
        strips = lay["strips"]
        assert len(normalize_layout(lay)) == len(strips) and len(lay["objects"]) <= 100
        assert max(Counter(s.get("controller", 0) for s in strips).values()) <= 4 == LY.MAX_STRIPS
        assert {s.get("controller", 0) for s in strips} == set(range(len(lay["controllers"])))
        assert len({(s.get("controller", 0), s["pin"]) for s in strips}) == len(strips)
        assert all(s["pin"] in SAFE_PINS and s["leds"] <= 1000 for s in strips)
        kinds[name] = Counter(o["kind"] for o in lay["objects"])
        # la gente: su ropa y su postura existen, y siempre hay alguien pinchando en la cabina
        people = [o for o in lay["objects"] if o["kind"] == "person"]
        assert all(o["outfit"] in OUTFITS and o["pose"] in POSES for o in people), name
        assert [o["pose"] for o in people].count("dj") == 1 and len({o["look"] for o in people}) == len(people), name
        wear[name] = {o["outfit"] for o in people}
    assert kinds["example_room.json"]["person"] == 1 and kinds["example_layout.json"]["person"] >= 12
    assert kinds["example_club.json"]["person"] > kinds["example_layout.json"]["person"]
    kings = {"melchor", "gaspar", "baltasar"}
    assert wear["example_christmas.json"] <= {"jumper", "elf", "reindeer", "gift", "tree", "santa"} | kings      # todos disfrazados
    crowd = [o for o in json.loads((web / "example_christmas.json").read_text(encoding="utf-8"))["objects"] if o["kind"] == "person"]
    assert [o["pose"] for o in crowd if o["outfit"] == "santa"] == ["dj"]                         # Papá Noel pincha, y solo hay uno
    assert Counter(o["outfit"] for o in crowd if o["outfit"] in kings) == dict.fromkeys(kings, 1)
    assert sum(o["outfit"] == "elf" for o in crowd) >= 3
    assert wear["example_halloween.json"] <= {"witch", "vampire", "mummy", "pumpkin", "zombie", "devil", "reaper", "sheet", "jack"}
    js = (web / "people.js").read_text(encoding="utf-8")
    assert all(f'"{o}"' in js for o in OUTFITS) and all(f" {k}: [" in js.split("export const POSES")[1].split("};")[0] for k in POSES)
    assert kinds["example_club.json"]["stairs"] == 2 and kinds["example_club.json"]["platform"] >= 3
    assert kinds["example_rave.json"]["stack"] >= 4 and not kinds["example_rave.json"]["platform"]      # torres, sin escenario
    assert kinds["example_rave.json"]["tree"] and kinds["example_rave.json"]["plant"]
    assert kinds["example_room.json"]["booth"] == 1 and kinds["example_room.json"]["speaker"] == 2 and kinds["example_room.json"]["shelf"] and kinds["example_room.json"]["bed"] and kinds["example_room.json"]["poster"]
    assert kinds["example_layout.json"]["platform"] and kinds["example_layout.json"]["plant"]
    assert {"xmastree", "gift", "snowman", "candycane", "stall", "sleigh", "reindeer"} <= set(kinds["example_christmas.json"])
    assert "santa" not in kinds["example_christmas.json"]
    assert {"house", "pumpkin", "tomb", "ghost", "skeleton", "deadtree", "cobweb", "cauldron"} <= set(kinds["example_halloween.json"])


def test_phones_load_the_light_models(tmp_path):
    """Los modelos detallados solo se bajan en el ordenador; en el móvil, los ligeros de siempre."""
    sync_api = pytest.importorskip("playwright.sync_api")
    import http.server
    import threading
    web = ROOT / "src" / "rkbx_lights" / "web"

    class Web(http.server.SimpleHTTPRequestHandler):
        extensions_map = {**http.server.SimpleHTTPRequestHandler.extensions_map, ".js": "text/javascript"}

        def __init__(self, *a):
            super().__init__(*a, directory=str(web))

        def do_GET(self):
            if self.path != "/":
                return super().do_GET()
            body = (b'<!doctype html><script type="importmap">{"imports":{"three":"/vendor/three/three.module.min.js",'
                    b'"three/addons/":"/vendor/three/"}}</script><div id="c" style="width:360px;height:300px"></div>')
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *a):
            pass

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Web)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    draw = """async () => {
      const m = await import("/stage3d.js"), lay = await (await fetch("/example_christmas.json")).json();
      const s = m.createStage(document.getElementById("c"), lay, {});
      await new Promise((r) => setTimeout(r, 300));
      s.dispose(); return true; }"""
    try:
        with sync_api.sync_playwright() as p:
            try:
                b = p.chromium.launch(args=["--use-angle=swiftshader", "--enable-unsafe-swiftshader"])
            except Exception:
                pytest.skip("sin navegador para Playwright")
            got = {}
            for name, opts in (("pc", {"viewport": {"width": 1280, "height": 800}}),
                               ("movil", {"viewport": {"width": 390, "height": 664}, "is_mobile": True, "has_touch": True})):
                page = b.new_page(**opts)
                files, errors = set(), []
                page.on("request", lambda r, files=files: files.add(r.url.rsplit("/", 1)[-1]))
                page.on("pageerror", lambda e, errors=errors: errors.append(str(e)))
                page.goto(f"http://127.0.0.1:{srv.server_port}/")
                assert page.evaluate(draw) and not errors, errors
                got[name] = {f for f in files if f.endswith("-hd.js")}
                page.close()
            b.close()
    finally:
        srv.shutdown()
    assert got["movil"] == set()
    assert got["pc"] == {f.name for f in web.glob("*-hd.js")}


def test_seasonal_scenery_is_known_everywhere():
    """Cada pieza de temporada tiene tamaño, nombre en el Configurador y permiso para guardarse."""
    import re
    from rkbx_cloud.mixlight_stages import OBJECT_KINDS
    web = ROOT / "src" / "rkbx_lights" / "web"
    block = (web / "seasonal.js").read_text(encoding="utf-8").split("export const SEASONAL = {")[1].split("\n};")[0]
    kinds = re.findall(r"(\w+): \[[\d.]+, ", block)
    assert len(kinds) == 18
    sizes = (web / "layout.js").read_text(encoding="utf-8")
    names = (web / "escenario.html").read_text(encoding="utf-8").split("function objectName")[1].split("\n}")[0]
    for k in kinds:
        assert k in OBJECT_KINDS and f"{k}: [" in sizes and f"{k}: t(" in names, k


def test_seasonal_stages_only_show_up_in_their_dates(client):
    """Navidad y Halloween: desde un mes antes; el resto del año ni salen ni se abren con ?stage=."""
    sync_api = pytest.importorskip("playwright.sync_api")

    def relay(route):
        req = route.request
        r = client.request(req.method, req.url.replace("http://mix.test", ""), content=req.post_data_buffer)
        route.fulfill(status=r.status_code, body=r.content, content_type=r.headers.get("content-type", ""))

    with sync_api.sync_playwright() as p:
        try:
            b = p.chromium.launch()
        except Exception as exc:  # noqa: BLE001 - sin Chromium instalado
            pytest.skip(f"sin Chromium para Playwright: {exc}")
        errors = []

        def visit(day, url):
            for old in b.contexts:                                # una escena 3D abierta cada vez
                old.close()
            page = b.new_context().new_page()                     # sin el escenario recordado de la visita anterior
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.clock.set_fixed_time(day + "T12:00:00")
            page.route("**/*", relay)
            page.goto("http://mix.test" + url)
            return page
        page = visit("2026-07-15", "/mixlight/escenario/")
        page.wait_for_function("window.mixlightStage !== undefined")
        got = page.evaluate("""async () => {
          const { inSeason, SEASONS } = await import("../static/layout.js"), out = {};
          for (const id of Object.keys(SEASONS)) out[id] = ["2026-09-30", "2026-10-01", "2026-10-31", "2026-11-01", "2026-11-02",
            "2026-11-24", "2026-11-25", "2026-12-31", "2027-01-01", "2027-01-06", "2027-01-07"].filter((d) => inSeason(id, new Date(d + "T12:00:00")));
          return [out, inSeason("rave", new Date())];
        }""")
        assert got == [{"navidad": ["2026-11-25", "2026-12-31", "2027-01-01", "2027-01-06"],
                        "halloween": ["2026-10-01", "2026-10-31", "2026-11-01"]}, True]
        assert page.locator("#stages [data-stage]").count() == 5
        for day, stage, name, look in (("2026-12-24", "navidad", "Christmas", "snow"), ("2026-10-20", "halloween", "Halloween", "halloween")):
            page = visit(day, f"/en/mixlight/escenario/?stage={stage}")
            page.wait_for_function("window.mixlightStage !== undefined")
            assert page.evaluate("window.mixlightStage.getLayout().stage.look") == look
            assert page.locator("#stages [data-stage]").all_inner_texts()[5:] == [name]
            page = visit(day, f"/en/mixlight/vista-previa/?stage={stage}")
            page.wait_for_function(f"document.querySelector('#stages').value === '{stage}'")
            page = visit("2026-07-15", f"/mixlight/vista-previa/?stage={stage}")
            page.wait_for_function("document.querySelector('#stages').value === 'discoteca'")
            assert page.locator("#stages option").count() == 4
        # con la cuenta de un administrador, todo el año; una cuenta normal, no (decisión del usuario)
        login(client)
        for admin in (False, True):
            with client.app.state.sessionmaker() as db:
                from rkbx_cloud.db import User
                db.query(User).one().is_admin = admin
                db.commit()
            page = visit("2026-07-15", "/mixlight/escenario/?stage=halloween")
            page.wait_for_function("window.mixlightStage !== undefined")
            assert page.locator("#stages [data-stage]").count() == (7 if admin else 5)
            assert page.evaluate("window.mixlightStage.getLayout().stage.look === 'halloween'") is admin
        page = visit("2026-07-15", "/mixlight/vista-previa/?stage=navidad")
        page.wait_for_function("document.querySelector('#stages').value === 'navidad'")
        b.close()
    assert not errors


def test_pick_an_example_stage(client):
    """Selector de la web: cambia de escenario, su botón vuelve al elegido y Vista previa lo recuerda."""
    sync_api = pytest.importorskip("playwright.sync_api")

    def relay(route):
        req = route.request
        r = client.request(req.method, req.url.replace("http://mix.test", ""), content=req.post_data_buffer)
        route.fulfill(status=r.status_code, body=r.content, content_type=r.headers.get("content-type", ""))

    with sync_api.sync_playwright() as p:
        try:
            b = p.chromium.launch()
        except Exception as exc:  # noqa: BLE001 - sin Chromium instalado
            pytest.skip(f"sin Chromium para Playwright: {exc}")
        page = b.new_page()
        page.clock.set_fixed_time("2026-07-15T12:00:00")              # fuera de temporada: sin Navidad ni Halloween
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("dialog", lambda d: d.accept())
        page.route("**/*", relay)
        page.goto("http://mix.test/mixlight/escenario/")
        page.wait_for_function("window.mixlightStage !== undefined")
        lay = lambda: page.evaluate("window.mixlightStage.getLayout()")  # noqa: E731
        assert lay()["stage"]["width_m"] == 14
        for name, width in (("club", 22), ("rave", 26)):
            page.click(f'[data-stage="{name}"]')
            page.wait_for_function(f"window.mixlightStage.getLayout().stage.width_m === {width}")
            fresh = lay()
            page.click('[data-pov="dj"]')
            assert (page.evaluate("window.mixlightStage.eye.y") > 2) == (name == "club")     # sobre la tarima; en la rave, en el suelo
            page.click('[data-pov="exit"]')
            page.click("#addSpeaker")                                         # nada se sale: la sala no crece
            assert lay()["stage"] == fresh["stage"] and len(lay()["objects"]) == len(fresh["objects"]) + 1
            page.click(f'[data-stage="{name}"]')
            page.wait_for_function("n => window.mixlightStage.getLayout().objects.length === n", arg=len(fresh["objects"]))
            assert lay() == fresh
        page.goto("http://mix.test/en/mixlight/vista-previa/")
        page.wait_for_function("document.querySelector('#stages').value === 'rave'")
        assert page.locator("#stages option").all_inner_texts() == ["Club", "Big club", "Rave", "Bedroom"]
        page.select_option("#stages", "club")
        page.wait_for_timeout(500)
        b.close()
    assert not errors


def test_design_from_an_empty_room_and_see_its_price(client):
    """Sala vacía (mesa y dos altavoces) → una tira → su precio, el mismo en la tienda → y vuelta sin perder nada."""
    sync_api = pytest.importorskip("playwright.sync_api")

    def relay(route):
        req = route.request
        r = client.request(req.method, req.url.replace("http://mix.test", ""), content=req.post_data_buffer, headers=req.headers)
        route.fulfill(status=r.status_code, body=r.content, content_type=r.headers.get("content-type", ""))

    with sync_api.sync_playwright() as p:
        try:
            b = p.chromium.launch()
        except Exception as exc:  # noqa: BLE001 - sin Chromium instalado
            pytest.skip(f"sin Chromium para Playwright: {exc}")
        page = b.new_page(device_scale_factor=0.25)              # sin tarjeta gráfica, dibujar la sala entera tarda demasiado
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.route("**/*", relay)
        page.goto("http://mix.test/mixlight/escenario/?stage=vacia")
        page.wait_for_function("window.mixlightStage !== undefined")
        assert page.locator('[data-stage="vacia"][aria-pressed="true"]').count() == 1
        lay = lambda: page.evaluate("window.mixlightStage.getLayout()")  # noqa: E731
        assert sorted(o["kind"] for o in lay()["objects"]) == ["booth", "speaker", "speaker"]
        assert page.inner_text("#price") == "–" and page.is_disabled("#toShop")
        page.click("#addStrip")
        price = "document.querySelector('#price').textContent.includes('€') && !document.querySelector('#priceBox').classList.contains('old')"
        page.wait_for_function(price)
        one = page.inner_text("#price")
        page.click('#shapes [data-shape="circle"]')
        page.wait_for_function(price)
        assert page.inner_text("#price") != one
        page.click("#addStrip")
        page.wait_for_function(price)
        before = page.inner_text("#price")
        page.click('#shapes [data-shape="zigzag"]')                         # un zigzag con ganchos también cuenta
        page.wait_for_function(price)
        wave = page.inner_text("#price")
        page.select_option("#mount", "tilt30")
        page.wait_for_function(price)
        assert len({before, wave, page.inner_text("#price")}) == 3
        design, total = lay(), page.inner_text("#price")
        assert [(s["shape"], s.get("mount")) for s in design["strips"]][-1] == ("zigzag", "tilt30")
        page.click('.ml-bar a[href$="/mixlight/tienda/"]')                  # el enlace del menú, igual que el botón
        page.wait_for_function("document.querySelector('#total')?.textContent.includes('€')")
        assert page.inner_text("#total") == total and page.inner_text("#srcTag") == "Del Configurador"
        # el cable, según dónde están la placa y la tira: por paredes y techo, hasta donde entra
        cart = page.evaluate("JSON.parse(sessionStorage.getItem('mixlight.cart_layout')).strips.map((s) => s.wire_cm)")
        want = page.evaluate("""async (l) => { const LY = await import("../static/layout.js");
          const one = (s) => LY.wireCm({stage: {width_m: 4, depth_m: 3}, controllers: [{x: .1, y: .1}],
                                        strips: [{x: .5, y: .5, z: 2, length_cm: 100, leds: 20, segments: 1, ...s}]}, 0);
          return [l.strips.map((_, i) => LY.wireCm(l, i)), one({shape: "line"}), one({shape: "line", reverse: true}),
                  one({shape: "vline"}), one({shape: "vline", reverse: true})]; }""", design)
        assert want == [cart, 430, 530, 480, 580] and all(c > 0 for c in cart)
        assert "de cable del controlador a sus tiras" in page.inner_text("#lines")
        assert page.locator("#builder .strip").count() == 2
        assert page.locator('#builder [data-f="shape"]').last.input_value() == "zigzag"
        assert page.locator('#builder [data-f="mount"]').last.input_value() == "tilt30"
        assert "× Gancho inclinado 30°" in page.inner_text("#lines")
        page.click('label:has(input[name=what][value=profiles])')                 # y al comprar solo los perfiles
        page.wait_for_function("document.querySelector('#lines').textContent.includes('Perfiles impresos en 3D')")
        assert "× Gancho inclinado 30°" in page.inner_text("#lines") and page.inner_text("#total") != total
        page.click('label:has(input[name=what][value=full])')
        page.wait_for_function("document.querySelector('#lines').textContent.includes('Fuente de')")
        assert page.inner_text("#total") == total
        page.click("#backLink")
        page.wait_for_function("window.mixlightStage !== undefined")
        assert lay() == design and "volver" not in page.url
        page.click("#toShop")
        page.wait_for_function("document.querySelector('#total')?.textContent.includes('€')")
        page.go_back()                                                    # «Atrás» tampoco lo pierde
        page.wait_for_function("window.mixlightStage !== undefined")
        assert lay() == design
        got = page.evaluate("""async () => { const LY = await import("../static/layout.js");
          return [LY.pickedStage(), LY.pickedStage(LY.LIT_STAGES), LY.LIT_STAGES.map(([id]) => id)]; }""")
        assert got[:2] == ["vacia", "discoteca"] and "vacia" not in got[2]      # sin luces no hay vista previa
        # el cable de cada tira, 5 m como mucho: si no llega, lo dice y acerca el controlador (o lo cuelga)
        assert not page.is_visible("#farInfo") and not page.is_visible("#bringBoards")
        page.evaluate("""() => { const l = window.mixlightStage.getLayout(); Object.assign(l.controllers[0], {x: 0, y: 0});
          Object.assign(l.strips[0], {x: .9, y: .9}); Object.assign(l.strips[1], {x: .8, y: .9});
          document.querySelector("#roomW").dispatchEvent(new Event("change")); }""")
        page.wait_for_function("!document.querySelector('#farInfo').hidden")
        assert "2 tiras pasan de los 5 m" in page.inner_text("#farInfo")
        page.click("#bringBoards")
        page.wait_for_function("document.querySelector('#farInfo').hidden")
        got = page.evaluate("""async () => { const LY = await import("../static/layout.js");
          const make = (strips) => ({stage: {width_m: 20, depth_m: 10}, controllers: [{x: 0, y: 0}],
            strips: strips.map((s) => ({leds: 20, segments: 1, length_cm: 100, shape: "vline", controller: 0, ...s}))});
          const out = [[{x: .5, y: .5, z: 1}], [{x: .5, y: .5, z: 6}], [{x: .1, y: .5, z: 0}, {x: .9, y: .5, z: 0}]].map((s) => {
            const l = make(s), ok = LY.bringBoard(l, 0); return [ok, LY.farStrips(l).length, l.controllers[0].z || 0, l.controllers[0].x]; });
          // el cable entre partes cuenta dentro de los 5 m, también al acercar la placa
          const cut = (gap) => { const l = {stage: {width_m: 20, depth_m: 10}, controllers: [{x: .1, y: .5}], strips: [{x: .5, y: .5, z: 0,
            length_cm: 100, leds: 20, segments: 3, gap_cm: gap, shape: "line", controller: 0}]};
            const ok = LY.bringBoard(l, 0); return [ok, LY.farStrips(l).length, LY.needM(l, 0) <= 5]; };
          window.cuts = [cut(150), cut(300)];
          return [LY.farStrips(window.mixlightStage.getLayout()), ...out]; }""")
        assert page.evaluate("window.cuts") == [[True, 0, True], [False, 1, False]]
        assert got[:3] == [[], [True, 0, 0, got[1][3]], [True, 0, 6, got[2][3]]] and got[1][3] > 0
        assert got[3] == [False, 2, 0, 0]                                 # no hay sitio que llegue a las dos: no se mueve
        b.close()
    assert not errors


def test_landing_shows_no_configuration():
    """La portada no enseña parámetros de los efectos, sus nombres internos ni pines (pedido del usuario)."""
    from pathlib import Path
    html = (Path(__file__).parents[2] / "cloud/rkbx_cloud/web/mixlight.html").read_text(encoding="utf-8")
    for bad in ("ESP32", "cat.pins", "paramsText", "esc(e.id)"):
        assert bad not in html


def test_logout_button_everywhere(client):
    """El botón «Cerrar sesión» (logout.js) va en todas las páginas de la web."""
    for path in ("/", "/entrar", "/terminos", "/mixlight/", "/mixlight/escenario/", "/mixlight/vista-previa/",
                 "/mixlight/prueba/", "/mixlight/tienda/", "/en/mixlight/"):
        assert client.get(path).text.count("/static/logout.js") == 1, path
    assert "/api/v1/auth/logout" in client.get("/static/logout.js").text


# ------------------------------------------------------------------ descargas por origen
def _clicks(c):
    from rkbx_cloud.db import DownloadClick
    with c.app.state.sessionmaker() as db:
        return [(d.product, d.source, d.campaign, d.content) for d in db.query(DownloadClick).order_by(DownloadClick.id)]


def test_download_counts_origin(tmp_path):
    c = make_client(tmp_path, mixlight_download_url="https://dl.example.com/ml.exe",
                    download_url="https://dl.example.com/mr.exe")
    # Enlace corto de Instagram → portada con UTM, en el idioma del navegador
    r = c.get("/mixlight/ig/reel1", headers={"Accept-Language": "en-GB"}, follow_redirects=False)
    assert r.status_code == 302
    assert r.headers["location"] == "/en/mixlight/?utm_source=mixlight_ig&utm_campaign=lanzamiento&utm_content=reel1"
    assert c.get(r.headers["location"]).status_code == 200
    r = c.get("/mixlight/descargar", follow_redirects=False)
    assert r.status_code == 302 and r.headers["location"] == "https://dl.example.com/ml.exe"
    # Cualquier página de Mixlight recoge el origen; la descarga de MixReplay también lo lleva
    c.get("/mixlight/prueba/?utm_source=mixlight_ig&utm_campaign=lanzamiento&utm_content=story-prueba")
    c.get("/descargar", follow_redirects=False)
    # Los UTM no se pierden sin la barra final
    r = c.get("/mixlight?utm_source=x1", follow_redirects=False)
    assert r.headers["location"] == "/mixlight/?utm_source=x1"
    # Ni bots ni comprobadores de enlaces cuentan
    c.get("/mixlight/descargar", headers={"User-Agent": "facebookexternalhit/1.1"}, follow_redirects=False)
    c.head("/mixlight/descargar", follow_redirects=False)
    assert _clicks(c) == [("mixlight", "mixlight_ig", "lanzamiento", "reel1"),
                          ("mixreplay", "mixlight_ig", "lanzamiento", "story-prueba")]


def test_download_uses_account_origin_on_another_device(tmp_path):
    from rkbx_cloud.db import User
    c = make_client(tmp_path, mixlight_download_url="https://dl.example.com/ml.exe")
    c.get(c.get("/mixlight/ig", headers={"Accept-Language": "es"}).headers["location"])     # biografía, en el móvil
    r = c.post("/api/v1/auth/register", json={"email": "dj@example.com", "password": "contraseña-1", "accept_terms": True},
               headers={"X-Requested-With": "rkbx"})
    assert r.status_code == 201
    for name in ("rkbx_src", "rkbx_last"):                      # en el PC no hay cookies de origen, pero entra
        c.cookies.delete(name)
    c.get("/mixlight/descargar", follow_redirects=False)
    assert _clicks(c) == [("mixlight", "mixlight_ig", "lanzamiento", "bio")]
    with c.app.state.sessionmaker() as db:
        db.query(User).one().is_admin = True
        db.commit()
    m = c.get("/api/v1/admin/metrics").json()
    row = next(x for x in m["campaigns"] if x["content"] == "bio")
    assert row["downloads_mixlight"] == 1 and row["downloads_check"] == 0 and row["signups"] == 1 and row["campaign"] == "lanzamiento"


def test_download_without_installer(tmp_path):
    c = make_client(tmp_path)
    r = c.get("/mixlight/descargar", follow_redirects=False)
    assert r.status_code == 302 and r.headers["location"] == "/mixlight/" and _clicks(c) == []


def test_gear_checker_download(tmp_path):
    """El comprobador se ofrece en cuanto su .exe está en la carpeta de descargas, sin reiniciar el servidor."""
    from rkbx_cloud.settings import CHECK_TOOL
    spec = (Path(__file__).parents[2] / "packaging/check.spec").read_text(encoding="utf-8")
    assert f'NAME = "{CHECK_TOOL.removesuffix(".exe")}"' in spec
    folder = tmp_path / "descargas"
    folder.mkdir()
    c = make_client(tmp_path, downloads_dir=str(folder))
    guide, link = "/mixlight/guias/comprobar-mi-equipo/", 'href="/mixlight/comprobador"'
    r = c.get("/mixlight/comprobador", follow_redirects=False)
    assert r.status_code == 302 and r.headers["location"] == guide and _clicks(c) == []
    page = c.get(guide).text
    assert link not in page and "Próximamente" in page and "{{" not in page
    assert c.get("/mixlight/api/shop/options").json()["check_tool"] is False
    (folder / CHECK_TOOL).write_bytes(b"MZ-prueba")
    assert link in c.get(guide).text and "Download the checker" in c.get("/en/mixlight/guides/check-your-gear/").text
    opts = c.get("/mixlight/api/shop/options").json()
    assert opts["check_tool"] is True and opts["must_check"] is True        # la casilla pasa a ser obligatoria
    r = c.get("/mixlight/comprobador?utm_source=mixlight_ig", follow_redirects=True)
    assert r.content == b"MZ-prueba" and CHECK_TOOL in r.headers["content-disposition"]
    assert _clicks(c) == [("mixlight_check", "mixlight_ig", None, None)]


def test_preview_controls_fit_on_a_phone(tmp_path):
    """El play y la barra de tiempo se ven sin desplazar en el móvil, también con la barra del navegador (dvh)."""
    from tests.web.test_cloud import app_token, register, upload, H
    from rkbx_cloud.db import User
    from pathlib import Path
    web = Path(__file__).parents[2] / "src/rkbx_lights/web"
    sync_api = pytest.importorskip("playwright.sync_api")
    for name in ("vista-previa", "escenario"):      # 100vh cuenta el alto SIN la barra de Chrome: tapa lo de abajo
        assert "height: 100vh; height: 100dvh;" in (web / f"{name}.html").read_text(encoding="utf-8")
    c = make_client(tmp_path)
    register(c)
    sid = upload(c, app_token(c)).json()["id"]
    with c.app.state.sessionmaker() as db:
        db.query(User).one().is_admin = True
        db.commit()
    assert c.post(f"/api/v1/sessions/{sid}/demo", headers=H).status_code == 200
    guest = type(c)(c.app)

    def relay(route):
        req = route.request
        r = guest.request(req.method, req.url.replace("http://mix.test", ""), content=req.post_data_buffer)
        route.fulfill(status=r.status_code, body=r.content, content_type=r.headers.get("content-type", ""))

    with sync_api.sync_playwright() as p:
        try:
            b = p.chromium.launch()
        except Exception as exc:  # noqa: BLE001 - sin Chromium instalado
            pytest.skip(f"sin Chromium para Playwright: {exc}")
        page = b.new_page(viewport={"width": 390, "height": 664}, has_touch=True, is_mobile=True)
        page.route("**/*", relay)
        page.goto("http://mix.test/mixlight/vista-previa/")
        page.wait_for_selector("#invite:not([hidden])")
        for w, h in ((390, 664), (360, 560), (320, 480), (740, 320), (1280, 720)):
            page.set_viewport_size({"width": w, "height": h})
            page.wait_for_timeout(200)
            if w < 1000:                              # encima de la escena: abajo los tapa la barra del navegador
                assert page.locator("#play").bounding_box()["y"] < page.locator("#stage").bounding_box()["y"], (w, h)
            for sel in ("#play", "#scrub", "#clock"):
                box = page.locator(sel).bounding_box()
                assert box["y"] >= 0 and box["y"] + box["height"] <= h, (w, h, sel, box)
                assert box["x"] >= 0 and box["x"] + box["width"] <= w, (w, h, sel, box)
            assert page.locator("#stage").bounding_box()["height"] >= 110, (w, h)
        # Revisión de la sesión: el play arriba, y sigue a la vista al bajar hasta el final (visto por el usuario)
        for w, h in ((390, 664), (360, 560), (800, 1000)):
            page.set_viewport_size({"width": w, "height": h})
            page.goto("http://mix.test/demo/")
            page.wait_for_selector("#player:not([hidden]) #play", state="visible")
            for y in (0, 99999):
                page.evaluate("y => scrollTo(0, y)", y)
                page.wait_for_timeout(100)
                box = page.locator("#play").bounding_box()
                assert box["y"] >= 0 and box["y"] + box["height"] < h * 0.7, (w, h, y, box)
                assert page.evaluate("document.documentElement.scrollWidth") <= w
        # «Ver como DJ» con el dedo: la cámara sigue todo el arrastre y la página no se mueve (visto por el usuario)
        page.set_viewport_size({"width": 390, "height": 664})
        page.goto("http://mix.test/mixlight/escenario/")
        page.wait_for_function("window.mixlightStage !== undefined")
        cdp = page.context.new_cdp_session(page)
        for pov in ("dj", "crowd"):
            page.evaluate("p => { mixlightStage.setPov(null); mixlightStage.setPov(p); mixlightStage.canvas.scrollIntoView({ block: 'center' }); }", pov)
            box = page.locator("canvas").first.bounding_box()
            x, y = box["x"] + box["width"] * 0.8, box["y"] + box["height"] * 0.7
            for dx, dy in ((-160, 0), (0, -90)):
                was, top = page.evaluate("mixlightStage.eye"), page.evaluate("scrollY")
                cdp.send("Input.dispatchTouchEvent", {"type": "touchStart", "touchPoints": [{"x": x, "y": y}]})
                for i in range(1, 9):
                    cdp.send("Input.dispatchTouchEvent", {"type": "touchMove", "touchPoints": [{"x": x + dx * i / 8, "y": y + dy * i / 8}]})
                cdp.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})
                now, k = page.evaluate("mixlightStage.eye"), math.radians(70) / box["height"]
                assert abs(now["yaw"] - was["yaw"] - dx * k) < 0.06 and abs(now["pitch"] - was["pitch"] - dy * k) < 0.06, (pov, dx, dy, was, now)
                assert page.evaluate("scrollY") == top
        b.close()


def test_supported_versions_open_below_and_do_not_leave_the_page():
    """«Versiones compatibles» es un desplegable con las versiones de cada programa, no un enlace (usuario)."""
    html = (ROOT / "cloud/rkbx_cloud/web/mixlight.html").read_text(encoding="utf-8")
    box = re.search(r'<details class="vers".*?</details>', html, re.S).group(0)
    assert "<summary>Versiones compatibles</summary>" in box and "href" not in box
    assert all(f"<dt>{name}</dt>" in box for name in ("Rekordbox", "Serato DJ", "Mixxx", "VirtualDJ"))
