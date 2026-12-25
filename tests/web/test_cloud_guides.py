"""Guía de montaje de Mixlight: animaciones por pasos, imágenes y cómo se sirven."""
from __future__ import annotations

import re

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")

from fastapi.testclient import TestClient  # noqa: E402

from rkbx_cloud import guides  # noqa: E402
from rkbx_cloud.app import create_app  # noqa: E402
from rkbx_cloud.settings import Settings  # noqa: E402

ES, EN = "/mixlight/guias/montar-barras-led/", "/en/mixlight/guides/build-led-bars/"
MEDIA = guides.FOLDER / "media"


@pytest.fixture(scope="module")
def client(tmp_path_factory) -> TestClient:
    d = tmp_path_factory.mktemp("guides")
    s = Settings(base_url="https://example.test", secret_key="k" * 32, database_url=f"sqlite:///{d / 'db.sqlite'}",
                 local_storage_dir=str(d / "files"), cleanup_interval_h=0)
    return TestClient(create_app(s), base_url="https://example.test", headers={"Accept-Language": "es"})


def media_urls(html: str) -> list[str]:
    return re.findall(r'(?:src|poster)="(/static/guides/[^"]+)"', html)


@pytest.mark.parametrize("url", [ES, EN])
def test_every_video_and_image_of_the_guide_is_served(client, url):
    html = client.get(url).text
    urls = media_urls(html)
    assert len(urls) == 16                                   # 7 vídeos con su imagen y 2 imágenes con números
    for u in urls:
        r = client.get(u)
        assert r.status_code == 200, u
        assert r.headers["content-type"] == ("video/mp4" if ".mp4" in u else "image/jpeg")
        assert "max-age" in r.headers["cache-control"]
        assert len(r.content) < 4_000_000, u                 # se ven también con datos del móvil


def test_both_languages_show_the_same_steps(client):
    es, en = client.get(ES).text, client.get(EN).text
    assert media_urls(es) == media_urls(en)
    steps = [re.findall(r'data-t="([\d.]+)"', h) for h in (es, en)]
    assert steps[0] == steps[1] and len(steps[0]) == 21
    assert client.get("/static/guide-steps.js").status_code == 200
    for link in ("/mixlight/", "/mixlight/tienda/", "/mixlight/guias/"):
        assert ES in client.get(link).text, link


def test_videos_are_served_by_ranges_and_nothing_else_is_reachable(client):
    """Safari (iPhone) no reproduce un vídeo que no se sirva por rangos."""
    r = client.get("/static/guides/union.mp4", headers={"Range": "bytes=0-99"})
    assert r.status_code == 206 and len(r.content) == 100 and r.content[4:8] == b"ftyp"
    for bad in ("no-existe.mp4", "..%2Fbuild.es.html", "build.es.html"):
        assert client.get(f"/static/guides/{bad}").status_code == 404, bad


def test_no_media_is_left_unused():
    used = {u.rsplit("/", 1)[1].split("?")[0] for f in guides.WEB.rglob("*.html")
            for u in media_urls(f.read_text(encoding="utf-8"))}
    assert {f.name for f in MEDIA.iterdir()} == used


def test_check_guide_steps_match_its_video():
    """Los pasos de «Comprobar mi equipo» son los del guion del vídeo (cloud/tools/make_check_video.py)."""
    import re
    es, en = ((guides.FOLDER / f"check.{lang}.html").read_text(encoding="utf-8") for lang in ("es", "en"))
    steps = [re.findall(r'data-t="([\d.]+)"', h) for h in (es, en)]
    assert steps[0] == steps[1] == ["0", "2.5", "8.5", "11.8", "22.3", "32.7"]
    assert "comprobar-es.mp4" in es and "comprobar-en.mp4" in en
    for f in guides.FOLDER.glob("*.html"):                       # sin el script, el vídeo no arranca ni marca pasos
        html = f.read_text(encoding="utf-8")
        assert ('class="anim' in html) == ("/static/guide-steps.js" in html), f.name
