"""Nombre del producto en un solo sitio (ventana, carpetas de usuario, instalador).

Decisión del usuario (diciembre 2026): «MixReplay» (mixreplay.com estaba libre en el registro de
.com al elegirlo). Al cambiarlo aquí cambian las carpetas de usuario y el instalador (packaging/ lee
estos valores); la web usa BRAND_NAME (cloud/rkbx_cloud/settings.py).

**Ediciones** (decisión del usuario, 15 diciembre 2026: tres instaladores). La variable de entorno
``RKBX_EDITION`` (la pone el lanzador de cada instalador antes de importar nada) elige:

- ``full`` (por defecto): MixReplay + Mixlight.
- ``mixreplay``: solo MixReplay (el instalador no lleva el complemento de luces).
- ``mixlight``: solo Mixlight: su nombre, icono, carpetas (``%APPDATA%\\Mixlight``) y ventana, sin
  práctica, grabación ni nube de MixReplay (salvo la cuenta, que es la misma).
"""

import os

EDITIONS = ("full", "mixreplay", "mixlight")
EDITION = os.environ.get("RKBX_EDITION", "full").strip().lower()
if EDITION not in EDITIONS:
    EDITION = "full"

APP_VERSION = "0.1.0"

if EDITION == "mixlight":
    APP_NAME = "Mixlight"
    APP_ID = "Mixlight"
    APP_PUBLISHER = "Mixlight"
    ICON_FILE = "app_icon_mixlight.png"      # en ui/assets
else:
    APP_NAME = "MixReplay"            # nombre visible
    APP_ID = "MixReplay"              # carpetas (%APPDATA%\\<APP_ID>) y claves del instalador
    APP_PUBLISHER = "MixReplay"
    ICON_FILE = "app_icon.png"


def is_mixlight() -> bool:
    """Edición «solo Mixlight»: la ventana es solo el módulo de luces."""
    return EDITION == "mixlight"
