"""Buscadores: cada página pública se puede indexar (título, descripción, H1, canónica, idiomas, tarjeta) y lo
privado no. Una página nueva entra sola si está en ``seo.PAGES`` o es una guía."""

import json
import re
from html import unescape

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("sqlalchemy")
pytest.importorskip("httpx")

from fastapi.testclient import TestClient  # noqa: E402

from rkbx_cloud import guides, i18n, seo  # noqa: E402
from rkbx_cloud.app import create_app  # noqa: E402
from rkbx_cloud.settings import Settings  # noqa: E402

BASE = "https://example.test"
PAGES = [(p, lang) for p in seo.all_pages() for lang in ("es", "en")]


@pytest.fixture(scope="module")
def web(tmp_path_factory):
    d = tmp_path_factory.mktemp("seo")
    s = Settings(base_url=BASE, secret_key="k" * 32, database_url=f"sqlite:///{d / 'db.sqlite'}",
                 local_storage_dir=str(d / "files"), cleanup_interval_h=0)
    return TestClient(create_app(s), base_url=BASE, follow_redirects=False)


def get(web, path):
    return web.get(path, headers={"Accept-Language": "es"})


def one(pattern, html):
    found = re.findall(pattern, html, re.S)
    assert len(found) == 1, (pattern, found)
    return unescape(found[0])


@pytest.mark.parametrize("path,lang", PAGES)
def test_public_page(web, path, lang):
    url = i18n.url(path, lang)
    r = get(web, url)
    assert r.status_code == 200, url
    html = r.text
    assert "noindex" not in html and "noindex" not in r.headers.get("x-robots-tag", "")
    title, desc = one(r"<title>(.*?)</title>", html), one(r'<meta name="description" content="([^"]*)">', html)
    assert 25 <= len(title) <= 70, (len(title), title)
    assert 90 <= len(desc) <= 165, (len(desc), desc)
    assert len(re.findall(r"<h1[ >]", html)) == 1, url
    assert "{{" not in title + desc
    assert one(r'<link rel="canonical" href="([^"]*)">', html) == BASE + url
    langs = dict(re.findall(r'<link rel="alternate" hreflang="([^"]+)" href="([^"]+)">', html))
    assert langs["es"] == BASE + i18n.url(path, "es") and langs["en"] == BASE + i18n.url(path, "en")
    assert langs["x-default"] in (langs["es"], langs["en"])
    assert re.search(rf'<html[^>]* lang="{lang}', html)
    image = one(r'<meta property="og:image" content="([^"]*)">', html)
    r = get(web, image.removeprefix(BASE))
    assert r.status_code == 200 and r.headers["content-type"] == "image/jpeg"
    for block in re.findall(r'<script type="application/ld\+json">(.*?)</script>', html, re.S):
        assert json.loads(block)["@context"] == "https://schema.org"


def test_titles_and_descriptions_are_unique(web):
    seen = {}
    for path, lang in PAGES:
        html = get(web, i18n.url(path, lang)).text
        for x in re.search(r"<title>(.*?)</title>", html, re.S).groups() + \
                re.search(r'<meta name="description" content="([^"]*)">', html).groups():
            assert x not in seen, (x, path, lang, seen[x])
            seen[x] = (path, lang)


def test_sitemap_and_robots(web):
    r = get(web, "/sitemap.xml")
    assert r.status_code == 200 and "xml" in r.headers["content-type"]
    locs = set(re.findall(r"<loc>(.*?)</loc>", r.text))
    assert locs == {BASE + i18n.url(p, lang) for p, lang in PAGES}
    robots = get(web, "/robots.txt").text
    assert f"Sitemap: {BASE}/sitemap.xml" in robots
    blocked = [ln.split(":", 1)[1].strip() for ln in robots.splitlines() if ln.startswith("Disallow:")]
    for loc in locs:
        assert not any(b and loc.removeprefix(BASE).startswith(b) for b in blocked), loc


@pytest.mark.parametrize("url", ["/terminos", "/privacidad", "/en/terms", "/en/privacy", "/entrar", "/cuenta",
                                 "/mixlight/escenario/?s=abc", "/mixlight/vista-previa/?session=luz-1"])
def test_private_pages_stay_out(web, url):
    r = get(web, url)
    assert "noindex" in r.text or "noindex" in r.headers.get("x-robots-tag", "") or r.status_code in (302, 303, 307, 404)
    assert url not in get(web, "/sitemap.xml").text


def test_campaign_links_keep_the_canonical(web):
    html = get(web, "/mixlight/?utm_source=ig").text
    assert f'<link rel="canonical" href="{BASE}/mixlight/">' in html
    assert f'<link rel="canonical" href="{BASE}/">' in get(web, "/?web=1").text


@pytest.mark.parametrize("path", guides.paths())
def test_guide_languages_and_links(web, path):
    es, en = i18n.url(path, "es"), i18n.url(path, "en")
    assert en.startswith("/en/")
    if es != "/guias/" and not es.endswith("/guias/"):
        assert es.rstrip("/").split("/")[-1] != en.rstrip("/").split("/")[-1]           # dirección traducida
        r = get(web, "/en" + es)
        assert r.status_code in (301, 302, 307, 308) and r.headers["location"].endswith(en)
    for url, lang in ((es, "es"), (en, "en")):
        html = get(web, url).text
        body = re.search(r"<main.*?</main>", html, re.S).group()
        for href in set(re.findall(r'href="(/[^"#]*)', body)):
            r = get(web, href)
            assert r.status_code == 200, (url, href, r.status_code)
            assert href.startswith("/en/") == (lang == "en"), (url, href)


def test_no_spanish_left_in_english_guides(web):
    words = re.compile(r"\b(?:los|las|que|con|para|una|tus|más|también|según|desde)\b", re.I)
    for path in guides.paths():
        body = re.search(r"<main.*?</main>", get(web, i18n.url(path, "en")).text, re.S).group()
        text = re.sub(r"<[^>]+>", " ", body)
        assert not words.findall(text), (path, words.findall(text)[:5])


def test_text_is_compressed_but_ranges_are_not(web):
    r = web.get("/mixlight/", headers={"Accept-Encoding": "gzip"})
    assert r.headers.get("content-encoding") == "gzip" and "Accept-Encoding" in r.headers["vary"]
    assert web.get("/mixlight/", headers={"Accept-Encoding": "identity"}).headers.get("content-encoding") is None
    r = web.get("/static/social-mixlight.es.jpg", headers={"Accept-Encoding": "gzip"})
    assert r.headers.get("content-encoding") is None
