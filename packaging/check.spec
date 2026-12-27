# -*- mode: python ; coding: utf-8 -*-
# Comprobador del equipo en UN SOLO .exe que no se instala (packaging\build_check.bat → packaging\Output).
# Solo la ventana «Comprobar mi equipo»: sin luces, navegador integrado, audio ni calibración.
# Qt es LGPL: va dentro del .exe y quien quiera cambiarlo puede volver a generarlo con este archivo (código público).
import os
import pathlib
import re
import sys

from PyInstaller.utils.hooks import collect_data_files, collect_submodules
from PyInstaller.utils.win32.versioninfo import (FixedFileInfo, StringFileInfo, StringStruct, StringTable, VarFileInfo,
                                                 VarStruct, VSVersionInfo)

ROOT = pathlib.Path(SPECPATH).resolve().parent
SRC = ROOT / "src"
os.environ["RKBX_EDITION"] = "mixlight"
sys.path.insert(0, str(SRC))
from rkbx_practice.branding import APP_VERSION, ICON_FILE  # noqa: E402

NAME = "Mixlight-Comprobar-mi-equipo"
datas = [(str(ROOT / "config" / "config.json"), "config")]
datas += [(str(p), "rkbx_practice/ui/fonts") for p in (SRC / "rkbx_practice/ui/fonts").iterdir() if p.is_file()]
datas += [(str(p), "rkbx_practice/ui/assets") for p in (SRC / "rkbx_practice/ui/assets").iterdir()
          if not p.name.startswith("app_icon") or p.name == ICON_FILE]
datas += collect_data_files("pyrekordbox")
for sub in ("", "serato"):                          # sin internet valen estas; con internet, las del servidor
    for p in sorted((ROOT / "data" / "offsets" / sub).glob("*.json")):
        if re.match(r"^(\d+(?:\.\d+){1,3}|signatures)\.json$", p.name):
            datas.append((str(p), ("data/offsets/" + sub).rstrip("/")))

a = Analysis(
    [str(ROOT / "packaging" / "check_launcher.py")],
    pathex=[str(SRC)],
    datas=datas,
    hiddenimports=(collect_submodules("pyrekordbox") + collect_submodules("rkbx_practice.dj")
                   + ["pymem", "numpy", "mido", "mido.backends.rtmidi", "rtmidi"]),
    excludes=["rkbx_lights", "rkbx_practice.offset_detect", "tkinter", "pytest", "PIL", "soundcard", "soundfile",
              "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "PySide6.QtQml", "PySide6.QtQuick",
              "PySide6.QtPdf", "PySide6.QtSql", "PySide6.QtMultimedia", "PySide6.QtNetwork"],
)
# La ventana se dibuja sin OpenGL ni páginas QML, y los textos de Qt no se usan: ~30 MB menos
drop = re.compile(r"(opengl32sw|d3dcompiler_\d+|Qt6(Quick|Qml|Pdf|VirtualKeyboard|OpenGL)\w*|qpdf|qtvirtualkeyboardplugin)\.dll$", re.I)
a.binaries = [b for b in a.binaries if not drop.search(b[0].replace("\\", "/").split("/")[-1])]
a.datas = [d for d in a.datas if "PySide6/translations" not in d[0].replace("\\", "/")]

nums = tuple(int(x) for x in APP_VERSION.split("."))
nums += (0,) * (4 - len(nums))
info = VSVersionInfo(
    ffi=FixedFileInfo(filevers=nums, prodvers=nums),
    kids=[StringFileInfo([StringTable("0c0a04b0", [
        StringStruct("CompanyName", "Mixlight"), StringStruct("FileDescription", "Mixlight · Comprobar mi equipo"),
        StringStruct("FileVersion", APP_VERSION), StringStruct("ProductName", "Mixlight"),
        StringStruct("ProductVersion", APP_VERSION), StringStruct("OriginalFilename", NAME + ".exe")])]),
        VarFileInfo([VarStruct("Translation", [0x0C0A, 1200])])])
exe = EXE(PYZ(a.pure), a.scripts, a.binaries, a.datas, [], name=NAME, console=False, upx=False,
          icon=str(ROOT / "packaging" / "app_mixlight.ico"), version=info)
