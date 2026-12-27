# -*- mode: python ; coding: utf-8 -*-
# PyInstaller: el programa en una CARPETA (no un único .exe): la LGPL de Qt/PySide6 exige que sus
# bibliotecas se puedan sustituir. Se ejecuta con packaging\build.bat, una vez por edición:
#
#   set RKBX_EDITION=full       → MixReplay + Mixlight          (dist\MixReplay-full)
#   set RKBX_EDITION=mixreplay  → solo MixReplay                (dist\MixReplay-mixreplay)
#   set RKBX_EDITION=mixlight   → solo Mixlight (otro nombre)   (dist\Mixlight-mixlight)
#
# La edición se graba en el programa con un «runtime hook» (pone RKBX_EDITION antes de arrancar):
# branding.py elige entonces nombre, icono y carpetas.
import ast
import os
import pathlib
import re
import sys

from PyInstaller.utils.hooks import collect_data_files, collect_submodules

EDITION = os.environ.get("RKBX_EDITION", "full").strip().lower()
assert EDITION in ("full", "mixreplay", "mixlight"), EDITION
ROOT = pathlib.Path(SPECPATH).resolve().parent
sys.path.insert(0, str(ROOT / "src"))
from rkbx_practice.branding import APP_ID, APP_NAME, ICON_FILE  # noqa: E402

WITH_LIGHTS = EDITION in ("full", "mixlight")
WITH_PRACTICE = EDITION in ("full", "mixreplay")
SRC = ROOT / "src"

# Runtime hook con la edición
hook = ROOT / "packaging" / "build" / f"edition_{EDITION}.py"
hook.parent.mkdir(parents=True, exist_ok=True)
hook.write_text(f"import os\nos.environ['RKBX_EDITION'] = {EDITION!r}\n", encoding="utf-8")

datas = [(str(ROOT / "config" / "config.json"), "config")]
datas += [(str(p), "rkbx_practice/ui/fonts") for p in (SRC / "rkbx_practice/ui/fonts").iterdir() if p.is_file()]
# Iconos y dibujos de la ventana: solo el icono de la edición
for p in (SRC / "rkbx_practice/ui/assets").iterdir():
    if p.name.startswith("app_icon") and p.name != ICON_FILE:
        continue
    datas.append((str(p), "rkbx_practice/ui/assets"))
if WITH_PRACTICE:
    datas += [
        (str(ROOT / "data" / "demo_library.json"), "data"),
        (str(SRC / "rkbx_practice/review/review.html"), "rkbx_practice/review"),
        (str(SRC / "rkbx_practice/review/review.en.json"), "rkbx_practice/review"),
        (str(SRC / "rkbx_practice/review/booth.js"), "rkbx_practice/review"),
        (str(SRC / "rkbx_practice/review/summary.js"), "rkbx_practice/review"),
        (str(SRC / "rkbx_practice/review/video.js"), "rkbx_practice/review"),
    ]
datas += collect_data_files("pyrekordbox")
# Mapeo de Mixxx (lo copia «dj mixxx-install»)
_mx = SRC / "rkbx_practice/dj/mixxx_mapping"
if _mx.is_dir():
    datas += [(str(p), "rkbx_practice/dj/mixxx_mapping") for p in _mx.iterdir() if p.is_file()]
# Offsets: solo las tablas por versión y las firmas (nunca los *.candidates.json, que pesan decenas
# de MB). Son el punto de partida sin internet; el programa instalado pide antes los del servidor.
for sub in ("", "serato"):
    d = ROOT / "data" / "offsets" / sub
    for p in sorted(d.glob("*.json")) if d.is_dir() else []:
        if re.match(r"^(\d+(?:\.\d+){1,3}|signatures)\.json$", p.name):
            datas.append((str(p), ("data/offsets/" + sub).rstrip("/")))

hiddenimports = collect_submodules("pyrekordbox") + collect_submodules("rkbx_practice.dj")
if WITH_LIGHTS:
    # Mixlight va dentro del programa (ya no es un complemento aparte): sus módulos y sus páginas web
    hiddenimports += collect_submodules("rkbx_lights")
    for p in (SRC / "rkbx_lights").rglob("*"):
        if p.is_file() and p.suffix not in (".py", ".pyc") and "__pycache__" not in p.parts:
            datas.append((str(p), str(p.parent.relative_to(SRC)).replace("\\", "/")))

optional = ["pymem", "numpy", "soundfile", "mido", "rtmidi"]
if WITH_PRACTICE:
    optional.append("soundcard")                     # grabación del audio de la sesión
for name in optional:
    try:
        __import__(name)
        hiddenimports.append(name)
    except ImportError:
        print(f"Aviso: {name} no está instalado; el programa funcionará sin él")

excludes = ["PySide6.Qt3DCore", "PySide6.QtQuick3D", "PySide6.QtMultimedia", "PySide6.QtCharts",
            "PySide6.QtDataVisualization", "PySide6.QtPdf", "PySide6.QtBluetooth", "PySide6.QtSql",
            "tkinter", "pytest", "PIL"]
if not WITH_LIGHTS:
    # Solo MixReplay: sin Mixlight ni el navegador integrado de Qt (~150 MB, solo lo usa Mixlight)
    excludes += ["rkbx_lights", "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets",
                 "PySide6.QtWebEngineQuick", "PySide6.QtWebChannel", "PySide6.QtQuick", "PySide6.QtQml",
                 "PySide6.QtPositioning"]
if not WITH_PRACTICE:
    # Solo Mixlight: sin la grabación del audio de la sesión
    excludes += ["soundcard"]

icon = ROOT / "packaging" / ("app_mixlight.ico" if EDITION == "mixlight" else "app.ico")
a = Analysis(
    [str(ROOT / "packaging" / "launcher.py")],
    pathex=[str(SRC)],
    datas=datas,
    hiddenimports=hiddenimports,
    excludes=excludes,
    runtime_hooks=[str(hook)],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, [],
    exclude_binaries=True,
    name=APP_NAME,
    console=False,                                   # ventana, sin consola
    icon=str(icon) if icon.exists() else None,
)
coll = COLLECT(exe, a.binaries, a.datas, name=f"{APP_ID}-{EDITION}")
