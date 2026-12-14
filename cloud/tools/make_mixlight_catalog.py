"""Genera `rkbx_cloud/web/mixlight_catalog.json` (capacidades de Mixlight para su web) con los datos
reales del complemento de luces (`rkbx_lights.catalog.build_catalog`). El servidor no importa
`rkbx_lights`: lee este JSON. Un test comprueba que coincide.

    python cloud/tools/make_mixlight_catalog.py      (desde la raíz del repositorio)
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from rkbx_lights.catalog import build_catalog  # noqa: E402

OUT = ROOT / "cloud" / "rkbx_cloud" / "web" / "mixlight_catalog.json"


def render() -> str:
    return json.dumps(build_catalog(), ensure_ascii=False, indent=1) + "\n"


def main() -> None:
    OUT.write_text(render(), encoding="utf-8")
    print(f"Escrito {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
