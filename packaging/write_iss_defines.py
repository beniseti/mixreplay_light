"""Escribe packaging/build/defines-<edición>.iss con el nombre y la versión de branding.py (para Inno Setup).

    python packaging/write_iss_defines.py full|mixreplay|mixlight

La edición se pasa como argumento (o en RKBX_EDITION): branding.py da otro nombre a Mixlight."""

import os
import pathlib
import sys

edition = (sys.argv[1] if len(sys.argv) > 1 else os.environ.get("RKBX_EDITION", "full")).lower()
os.environ["RKBX_EDITION"] = edition
ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from rkbx_practice.branding import APP_ID, APP_NAME, APP_PUBLISHER, APP_VERSION, EDITION  # noqa: E402

if EDITION != edition:
    raise SystemExit(f"Edición desconocida: {edition} (full, mixreplay o mixlight)")
out = ROOT / "packaging" / "build" / f"defines-{edition}.iss"
out.parent.mkdir(parents=True, exist_ok=True)
out.write_text(
    f'#define AppName "{APP_NAME}"\n#define AppId "{APP_ID}"\n'
    f'#define AppVersion "{APP_VERSION}"\n#define AppPublisher "{APP_PUBLISHER}"\n',
    encoding="utf-8-sig")
print(out)
