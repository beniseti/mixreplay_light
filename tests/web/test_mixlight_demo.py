"""Demo «pon luces a tu sesión»: análisis de una sesión entera (rkbx_lights.set_show) y la parte web
(/mixlight/prueba/): subida, cola, límites, privacidad y vuelta a la página tras registrarse."""

from __future__ import annotations

import io
import json
import re
import time
import wave
from datetime import timedelta

import pytest

np = pytest.importorskip("numpy")
sf = pytest.importorskip("soundfile")

from rkbx_lights import set_show  # noqa: E402

SR = 22050
H = {"X-Requested-With": "rkbx"}
API = "/mixlight/api/light-demos"


def synth_set(bpm=128.0, bars=(16, 8, 16)) -> bytes:
    """WAV: bombo y charles, un trozo sin bombo que sube, y otra vez con bombo (el drop)."""
    beat = 60 / bpm
    total = sum(bars) * 4
    x = np.zeros(int((total * beat + 1) * SR))
    rng = np.random.default_rng(1)
    tk = np.arange(int(0.18 * SR)) / SR
    kick = np.sin(2 * np.pi * (50 * tk + 6 * (1 - np.exp(-tk * 30)))) * np.exp(-tk * 18)
    th = np.arange(int(0.05 * SR)) / SR
    for b in range(total):
        bar, i = b // 4, int(b * beat * SR)
        hat = rng.normal(size=th.size) * np.exp(-th * 90)
        j = i + int(beat / 2 * SR)
        if bars[0] <= bar < bars[0] + bars[1]:
            k = (b - bars[0] * 4) / (bars[1] * 4)
            x[i:i + th.size] += hat * (0.1 + 0.5 * k)
        else:
            x[i:i + kick.size] += 0.9 * kick
            x[j:j + th.size] += 0.25 * hat
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1), w.setsampwidth(2), w.setframerate(SR)
        w.writeframes((np.clip(x, -1, 1) * 32000).astype("<i2").tobytes())
    return buf.getvalue()


@pytest.fixture(scope="module")
def audio() -> bytes:
    return synth_set()


# ------------------------------------------------------------ análisis
def test_set_show_finds_beat_and_drop(tmp_path, audio):
    (tmp_path / "a.wav").write_bytes(audio)
    out = set_show.analyze_set(tmp_path / "a.wav")
    s = out["summary"]
    assert abs(s["bpm_min"] - 128) <= 1 and abs(s["bpm_max"] - 128) <= 1 and not s["truncated"]
    assert s["drops"] >= 1 and s["events"] > 3
    tr = out["mix"]["lights"]["tracks"]["set"]
    beats = np.array(tr["analysis"]["beats_ms"]) / 1000
    off = (beats[8:-8] / (60 / 128) + 0.5) % 1 - 0.5             # el bombo cae en múltiplos exactos del beat
    assert np.abs(off).max() * 60 / 128 < 0.05
    drop_s = 24 * 4 * 60 / 128                                   # compás 25: vuelve el bombo
    starts = [beats[b - 1] for b, label in tr["analysis"]["phrases"] if label == "Drop"]
    assert min(abs(t - drop_s) for t in starts) < 1.0
    assert json.loads(json.dumps(out)) == out


def test_set_show_ambient_has_no_strobe(tmp_path, audio):
    (tmp_path / "a.wav").write_bytes(audio)
    fx = {e["fx"] for e in set_show.analyze_set(tmp_path / "a.wav", mode="ambiente")["mix"]["lights"]["tracks"]["set"]["timeline"]}
    assert fx and not fx & {"strobe", "follow", "flash"}


def test_set_show_errors(tmp_path):
    bad = tmp_path / "x.mp3"
    bad.write_bytes(b"ID3" + b"\0" * 5000)
    with pytest.raises(set_show.SetError) as e:
        set_show.analyze_set(bad)
    assert e.value.code == "unreadable"
    sf.write(tmp_path / "s.wav", np.zeros(SR * 5), SR)
    with pytest.raises(set_show.SetError) as e:
        set_show.analyze_set(tmp_path / "s.wav")
    assert e.value.code == "too_short"
    sf.write(tmp_path / "z.wav", np.zeros(SR * 60), SR)
    with pytest.raises(set_show.SetError) as e:
        set_show.analyze_set(tmp_path / "z.wav")
    assert e.value.code == "no_beat"


# ------------------------------------------------------------ web
def web(tmp_path, monkeypatch, **kw):
    pytest.importorskip("fastapi"), pytest.importorskip("sqlalchemy"), pytest.importorskip("httpx")
    from fastapi.testclient import TestClient
    from rkbx_cloud import app as app_mod
    from rkbx_cloud.settings import Settings
    s = Settings(base_url="http://testserver", secret_key="k" * 32, database_url=f"sqlite:///{tmp_path}/db.sqlite",
                 local_storage_dir=str(tmp_path / "st"), cleanup_interval_h=0)
    for k, v in kw.items():
        setattr(s, k, v)
    app = app_mod.create_app(s)
    return s, app, lambda: TestClient(app)


def register(c, email="dj@example.com", **kw):
    r = c.post("/api/v1/auth/register", json={"email": email, "password": "secreto123", "accept_terms": True, **kw})
    assert r.status_code == 201, r.text


def upload(c, data, name="Mi sesión.wav", mode="energia"):
    r = c.post(API, headers=H, json={"name": name, "size": len(data), "mode": mode})
    assert r.status_code == 201, r.text
    d = r.json()
    up = d["upload"]
    assert c.put(up["url"], content=data, headers=up["headers"]).status_code < 300
    r = c.post(f"{API}/{d['id']}/complete", headers=H)
    assert r.status_code == 200, r.text
    return d["id"]


def wait(c, did):
    for _ in range(300):
        d = next(x for x in c.get(API).json()["demos"] if x["id"] == did)
        if d["status"] in ("ready", "error"):
            return d
        time.sleep(0.2)
    raise AssertionError("no acaba")


def test_upload_generate_watch_delete(tmp_path, monkeypatch, audio):
    s, app, client = web(tmp_path, monkeypatch)
    c, other = client(), client()
    assert c.get(API).json()["logged_in"] is False
    assert c.post(API, headers=H, json={"name": "a.wav", "size": 10}).status_code == 401
    register(c), register(other, "otro@example.com")
    assert c.post(API, json={"name": "a.wav", "size": 10}).status_code == 403          # sin cabecera CSRF

    did = upload(c, audio)
    d = wait(c, did)
    assert d["status"] == "ready", d
    assert d["name"] == "Mi sesión" and d["summary"]["drops"] >= 1
    assert c.get(API).json()["left"] == s.light_demo_max - 1

    # Vista previa: sale en la lista, con su audio, y solo para su dueño
    sid = d["preview"]
    assert [x["id"] for x in c.get("/mixlight/api/sessions").json()] == [sid]
    p = c.get(f"/mixlight/api/session/{sid}").json()
    assert p["own"] and p["mix"]["initial"][0]["title"] == "Mi sesión" and p["mix"]["lights"]["tracks"]["set"]["timeline"]
    assert c.get(p["audio_url"]).content == audio
    assert other.get("/mixlight/api/sessions").json() == []
    for r in (other.get(f"/mixlight/api/session/{sid}"), other.get(f"{API}/{did}/file"),
              other.delete(f"{API}/{did}", headers=H), client().get(f"/mixlight/api/session/{sid}")):
        assert r.status_code == 404
    f = c.get(f"{API}/{did}/file")
    assert "attachment" in f.headers["content-disposition"] and f.json()["title"] == "Mi sesión"
    from rkbx_lights.show import LightShow
    assert LightShow.from_dict(f.json()).events

    assert c.delete(f"{API}/{did}", headers=H).status_code == 200
    assert c.get(API).json()["demos"] == [] and not list((tmp_path / "st").rglob("audio.*"))
    assert c.get(API).json()["left"] == s.light_demo_max - 1             # borrarla no devuelve la prueba


def test_limits_and_bad_files(tmp_path, monkeypatch, audio):
    pytest.importorskip("fastapi")
    from rkbx_cloud import mixlight_demo as md
    from rkbx_cloud.db import LightDemo, User, utcnow
    s, app, client = web(tmp_path, monkeypatch, light_demo_max=1, light_demo_max_bytes=len(audio))
    c = client()
    register(c)
    assert c.post(API, headers=H, json={"name": "a.exe", "size": 10}).status_code == 400
    assert c.post(API, headers=H, json={"name": "a.wav", "size": True}).status_code == 400
    r = c.post(API, headers=H | {"X-Lang": "en"}, json={"name": "a.wav", "size": len(audio) + 1})
    assert r.status_code == 413 and "too big" in r.json()["error"]
    r = c.post(API, headers=H, json={"name": "a.wav", "size": 100}).json()
    assert c.post(f"{API}/{r['id']}/complete", headers=H).status_code == 409       # sin subir nada

    did = upload(c, b"MZ" + b"\0" * 100)                                           # no es audio
    assert wait(c, did)["error"].startswith("No hemos podido leer")
    did = upload(c, b"RIFF\0\0\0\0WAVE" + b"\0" * 100)                             # lo parece, pero no se abre
    assert wait(c, did)["status"] == "error"
    assert c.get(API).json()["left"] == 1                                          # las que fallan no cuentan
    assert not list((tmp_path / "st").rglob("audio.*"))

    with app.state.sessionmaker() as db:
        u = db.query(User).one()
        db.add(LightDemo(user_id=u.id, name="Vieja", key="u/x/a.wav", content_type="audio/wav", size=1, status="ready",
                         generated=True, summary={}, result="{}", created_at=utcnow() - timedelta(minutes=121)))
        db.commit()
        r = c.post(API, headers=H, json={"name": "a.wav", "size": 100})
        assert r.status_code == 409 and r.json()["code"] == "demo_limit"
        md.cleanup(s, db, app.state.storage)
        db.commit()
        old = db.query(LightDemo).filter_by(generated=True).one()
        assert (old.status, old.name, old.result) == ("expired", "", None)


def test_long_recording_keeps_only_the_end(tmp_path, monkeypatch, audio):
    """De una grabación larga se usan y se guardan los últimos minutos (se recorta por delante)."""
    s, app, client = web(tmp_path, monkeypatch, light_demo_minutes=0.75)
    c = client()
    register(c)
    d = wait(c, upload(c, audio))
    assert d["status"] == "ready" and d["summary"]["truncated"] and d["summary"]["duration_s"] == 45
    files = [p for p in (tmp_path / "st").rglob("*") if p.is_file()]
    assert [p.name for p in files] == ["recorte.flac"]                             # el original no se conserva
    kept, _ = sf.read(files[0])
    whole, _ = sf.read(io.BytesIO(audio))
    assert len(kept) == 45 * SR and np.abs(kept - whole[-len(kept):]).max() < 1e-3
    p = c.get(f"/mixlight/api/session/{d['preview']}").json()
    assert p["session"]["audio"]["duration_s"] == 45 and c.get(p["audio_url"]).content[:4] == b"fLaC"


def test_gone_after_two_hours(tmp_path, monkeypatch, audio):
    pytest.importorskip("fastapi")
    from rkbx_cloud import mixlight_demo as md
    from rkbx_cloud.db import LightDemo, utcnow
    s, app, client = web(tmp_path, monkeypatch)
    assert (s.light_demo_minutes, s.light_demo_hours) == (15, 2)
    c = client()
    register(c)
    d = wait(c, upload(c, audio))
    with app.state.sessionmaker() as db:
        assert md.cleanup(s, db, app.state.storage, utcnow() + timedelta(minutes=115)) == 0
        db.query(LightDemo).one().created_at = utcnow() - timedelta(hours=2, seconds=1)
        db.commit()
        # Antes de que pase la limpieza ya no se puede ver
        assert c.get(API).json()["demos"] == [] and c.get("/mixlight/api/sessions").json() == []
        assert c.get(f"/mixlight/api/session/{d['preview']}").status_code == 404
        assert c.get(f"{API}/{d['id']}/file").status_code == 404
        assert md.cleanup(s, db, app.state.storage) == 1
    assert not [p for p in (tmp_path / "st").rglob("*") if p.is_file()]


def test_needs_confirmed_email_and_comes_back(tmp_path, monkeypatch):
    pytest.importorskip("fastapi")
    from rkbx_cloud import mail
    sent = []
    s, app, client = web(tmp_path, monkeypatch, smtp_host="smtp.test", smtp_from="no-reply@test")
    monkeypatch.setattr(mail, "send", lambda s, to, subject, body: sent.append((to, subject, body)) or True)
    c = client()
    register(c, next="/mixlight/prueba/")
    assert "&next=/mixlight/prueba/" in sent[-1][-1]
    assert c.get(API).json()["email_confirmed"] is False
    r = c.post(API, headers=H, json={"name": "a.wav", "size": 100})
    assert r.status_code == 403 and r.json()["code"] == "email_unconfirmed"
    assert c.post("/api/v1/auth/confirm/resend?next=//malo.example/", headers=H).status_code == 200
    assert "next" not in sent[-1][-1] and "malo" not in sent[-1][-1]               # solo páginas de esta web
    tok = re.search(r"confirm=([\w-]+)", sent[-1][-1]).group(1)
    c.post("/api/v1/auth/confirm", json={"token": tok})
    assert c.get(API).json()["email_confirmed"] is True


def test_interrupted_analysis_resumes(tmp_path, monkeypatch, audio):
    pytest.importorskip("fastapi")
    from rkbx_cloud.db import LightDemo, User
    from fastapi.testclient import TestClient
    s, app, client = web(tmp_path, monkeypatch)
    c = client()
    register(c)
    with app.state.sessionmaker() as db:
        d = LightDemo(user_id=db.query(User).one().id, name="x", key="", content_type="audio/wav", size=1, status="working")
        db.add(d)
        db.flush()
        d.key = f"u/{d.user_id}/luces/{d.id}/audio.wav"
        dest = app.state.storage.path(d.key)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(audio)
        did = d.id
        db.commit()
    with TestClient(app):                                                            # el servidor vuelve a arrancar
        assert wait(c, did)["status"] == "ready"


def test_pages_and_admin(tmp_path, monkeypatch):
    s, app, client = web(tmp_path, monkeypatch)
    c = client()
    for path, text in (("/mixlight/prueba/", "Pon luces a tu sesión"), ("/en/mixlight/prueba/", "Put lights on your set")):
        r = c.get(path)
        assert r.status_code == 200 and text in r.text and "{{" not in r.text
    assert '"/en/mixlight/prueba/"' in r.text and "/en/login" in r.text
    assert 'href="/mixlight/vista-previa/"' in c.get("/mixlight/").text
    register(c)
    from rkbx_cloud.db import User
    with app.state.sessionmaker() as db:
        db.query(User).one().is_admin = True
        db.commit()
    m = c.get("/api/v1/admin/metrics").json()
    assert m["light_demos"] == 0 and m["light_demo_users"] == 0
    assert c.get("/api/v1/admin/users?role=lights").json()["users"] == []


def test_s3_cors_keeps_other_rules(monkeypatch):
    from rkbx_cloud.storage import S3Storage

    class S3:
        rules = [{"AllowedOrigins": ["https://otra"], "AllowedMethods": ["GET"]}]

        def get_bucket_cors(self, Bucket):
            return {"CORSRules": self.rules}

        def put_bucket_cors(self, Bucket, CORSConfiguration):
            self.rules = CORSConfiguration["CORSRules"]
    st = S3Storage.__new__(S3Storage)
    st.s3, st.bucket = S3(), "b"
    assert st.allow_browser_uploads("https://mixreplay.com") is True
    assert len(st.s3.rules) == 2 and st.allow_browser_uploads("https://mixreplay.com") is False
