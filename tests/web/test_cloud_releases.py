"""Último instalador publicado (rkbx_cloud.releases) y la dirección de descarga de la web."""
import hashlib

import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient  # noqa: E402

from rkbx_cloud.app import create_app  # noqa: E402
from test_cloud import make_settings  # noqa: E402


def put(d, name, data=b"MZ", sha=None):
    (d / name).write_bytes(data)
    (d / f"{name}.sha256.txt").write_text(f"{sha or hashlib.sha256(data).hexdigest()}  {name}\n", encoding="ascii")


def test_latest_release(tmp_path):
    d = tmp_path / "dl"
    d.mkdir()
    old = "MixReplay-Completo-Setup-0.1.0.exe"
    s = make_settings(tmp_path, downloads_dir=str(d))
    s.download_url = f"{s.base_url}/descargas/{old}"
    c = TestClient(create_app(s))
    latest = lambda e="full": c.get(f"/api/v1/app/latest?edition={e}").json()["latest"]  # noqa: E731
    assert latest() is None and c.get("/descargar", follow_redirects=False).headers["location"].endswith(old)
    put(d, old)
    put(d, "MixReplay-Completo-Setup-0.10.0.exe", b"MZ nuevo")
    put(d, "MixReplay-Completo-Setup-0.9.0.exe")
    put(d, "MixReplay-Setup-0.3.0.exe")
    put(d, "MixReplay-Completo-Setup-0.11.0.exe", b"MZ a medias", sha="0" * 64)       # aún copiándose
    (d / "MixReplay-Completo-Setup-0.12.0.exe").write_bytes(b"MZ")                     # sin su suma
    up = latest()
    assert up == {"version": "0.10.0", "name": "MixReplay-Completo-Setup-0.10.0.exe", "size": 8, "sha256": hashlib.sha256(b"MZ nuevo").hexdigest(),
                  "url": f"{s.base_url}/descargas/MixReplay-Completo-Setup-0.10.0.exe"}
    assert latest("mixreplay")["version"] == "0.3.0" and latest("mixlight") is None and latest("../x") is None
    # la web también ofrece el último, sin tocar .env; una dirección de fuera se respeta
    assert c.get("/descargar", follow_redirects=False).headers["location"] == up["url"]
    assert c.get("/api/v1/plans").json()["download_url"] == up["url"]
    s.download_url = "https://dl.example.com/setup.exe"
    assert c.get("/descargar", follow_redirects=False).headers["location"] == s.download_url
