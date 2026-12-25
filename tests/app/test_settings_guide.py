"""La guía de ajustes (docs/app/ajustes.md, Next Step 7) nombra cada clave de config.json."""

from __future__ import annotations

import dataclasses
from pathlib import Path

from rkbx_practice.config import AppConfig

GUIDE = Path(__file__).resolve().parents[2] / "docs" / "app" / "ajustes.md"
SKIP = {"base_dir", "source_path", "extra"}


def _keys(obj, prefix=""):
    for f in dataclasses.fields(obj):
        if f.name in SKIP:
            continue
        value = getattr(obj, f.name)
        if dataclasses.is_dataclass(value):
            yield from _keys(value, f"{prefix}{f.name}.")
        else:
            yield prefix, f.name


def test_guide_names_every_setting():
    text = GUIDE.read_text(encoding="utf-8")
    keys = list(_keys(AppConfig()))
    try:
        from rkbx_lights.config import LightsConfig
        keys += [("lights.", f.name) for f in dataclasses.fields(LightsConfig)]
    except ImportError:
        pass
    missing = [p + k for p, k in keys if f"`{k}`" not in text and f"`{p}{k}`" not in text
               and f"`{p.split('.')[-2] + '.' if p else ''}{k}`" not in text
               and not (p and f"`{p}*`" in text)]          # «`dj.mixxx.*`» = todo el apartado
    assert not missing, f"Ajustes sin explicar en docs/app/ajustes.md: {missing}"
