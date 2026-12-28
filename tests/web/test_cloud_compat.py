"""Versiones que la app no sabe leer (rkbx_cloud.compat): aviso sin cuenta y panel."""

from __future__ import annotations

from datetime import timedelta

import pytest

pytest.importorskip("fastapi")

from rkbx_cloud import compat, mail  # noqa: E402
from rkbx_cloud.compat import CompatReport  # noqa: E402
from rkbx_cloud.db import User, utcnow  # noqa: E402
from test_mixlight_web import CSRF, login, make_client  # noqa: E402

API, ADMIN = "/api/v1/compat", "/api/v1/admin/compat"
DATA = {"software": "Serato DJ", "version": "6.0.0.1", "missing": ["faltan controles"], "source": "", "app": "0.2.2",
        "edition": "checker"}


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(mail, "send", lambda *a, **k: pytest.fail("solo al panel, sin correo"))
    return make_client(tmp_path)


def rows(client):
    with client.app.state.sessionmaker() as db:
        return db.query(CompatReport).all()


def test_one_row_per_version(client):
    for d in (DATA, DATA, {**DATA, "version": "6.0.1"}, {**DATA, "app": "0.2.1", "missing": ["viejo"]}):
        assert client.post(API, json=d).json() == {"ok": True}
    got = {r.version: (r.count, r.missing) for r in rows(client)}
    assert got == {"6.0.0.1": (3, '["faltan controles"]'), "6.0.1": (1, '["faltan controles"]')}


@pytest.mark.parametrize("bad", [{"software": "Otro"}, {"version": "<b>"}, {"app": "x"}, {"edition": "?"},
                                 {"missing": []}, {"missing": "x"}, {"missing": [None, " "]}])
def test_bad_reports(client, bad):
    assert client.post(API, json={**DATA, **bad}).status_code == 400
    assert client.post(API, content=b"[" * 20).status_code == 400
    assert not rows(client)


def test_limits(client, monkeypatch):
    monkeypatch.setattr(compat, "MAX_ROWS", 3)
    codes = [client.post(API, json={**DATA, "version": f"6.0.{i}"}).status_code for i in range(21)]
    assert codes == [200] * 20 + [429] and len(rows(client)) == 3


def test_admin(client):
    client.post(API, json=DATA)
    assert client.get(ADMIN).status_code == 401
    login(client)
    assert client.get(ADMIN).status_code == 403
    with client.app.state.sessionmaker() as db:
        db.query(User).one().is_admin = True
        db.commit()
    r, = client.get(ADMIN).json()["reports"]
    assert (r["software"], r["version"], r["count"], r["missing"], r["status"]) == \
        ("Serato DJ", "6.0.0.1", 1, ["faltan controles"], "open")
    assert client.get("/api/v1/admin/metrics").json()["open_versions"] == 1
    url = f"{ADMIN}/{r['id']}"
    status = lambda: rows(client)[0].status      # noqa: E731
    assert client.post(url, json={"status": "done"}, headers=CSRF).status_code == 200 and status() == "done"
    client.post(API, json=DATA, headers=CSRF)
    assert status() == "done"                                   # la misma app: ya se sabía
    client.post(API, json={**DATA, "app": "0.2.10"}, headers=CSRF)
    assert status() == "open"                                   # una app más nueva sigue fallando
    assert client.delete(url, headers=CSRF).status_code == 200 and not rows(client)


def test_old_ones_are_deleted(client):
    client.post(API, json=DATA)
    with client.app.state.sessionmaker() as db:
        assert compat.cleanup(db, utcnow() + timedelta(days=360)) == 0
        assert compat.cleanup(db, utcnow() + timedelta(days=370)) == 1
