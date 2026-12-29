"""Temas visuales de la ventana.

- ``neon`` (por defecto; en el menú se llama «Cabina»): el diseño de la web. Pedido del usuario: «que la
  app se parezca a la web»; en diciembre 2026 la web pasó del neón al diseño «Cabina» (skill unslop,
  decisión del usuario: también la app). Grafito neutro #0D0D0F, tarjetas #141417 con borde fino y
  esquinas de 12-16 px, un solo acento cian #22E5FF usado poco, botón principal blanco roto y las
  fuentes Geist / Geist Mono incluidas en ``ui/fonts``. Sin cuadrícula, brillos ni mayúsculas espaciadas.
  El identificador sigue siendo ``neon`` para no romper los ajustes guardados.
- ``system``: el estilo normal de Windows.

Los temas «Material Design» y «Rekordbox» se quitaron (decisión del usuario, diciembre 2026): un
valor antiguo guardado en ``ui.theme`` («material», «rekordbox» o cualquier otro) se trata como neón.

Se cambia en el menú Ver → Tema (``ui.theme``) y se aplica al momento: `apply()` actualiza los
colores de este módulo (los usan los dibujos y paneles) y devuelve la hoja de estilos;
`install(app, nombre)` además carga las fuentes y fija la paleta de la aplicación.
"""

from __future__ import annotations

import colorsys
from pathlib import Path

PALETTES = {
    # Estilo de Windows: la hoja de estilos es la del sistema; estos colores solo los usan los dibujos
    # y los paneles que se pintan desde el código (sugerencia, estado de los decks…).
    "system": {
        "BG": "#141414", "PANEL": "#1e1e1e", "PANEL_2": "#262626", "BORDER": "#333333",
        "TEXT": "#e6e6e6", "TEXT_DIM": "#8c8c8c", "ACCENT": "#2a8cff", "ON_ACCENT": "#ffffff",
        "TONAL": "#262626", "ON_TONAL": "#e6e6e6", "MASTER": "#ff8a00", "REC": "#e53935",
        "OK": "#2e7d32",
    },
    # «Cabina»: la paleta de la web (landing, revisión, «Mi cuenta», `web/style.css`). CYAN y PINK son
    # los colores de los decks 1 y 2 y del logo; en el cromo solo se usa el acento cian, y poco.
    "neon": {
        "BG": "#0D0D0F", "PANEL": "#141417", "PANEL_2": "#1A1A1E", "BORDER": "#26262B",
        "TEXT": "#F2F2F4", "TEXT_DIM": "#8A8A92", "ACCENT": "#22E5FF", "ON_ACCENT": "#0D0D0F",
        "TONAL": "#222227", "ON_TONAL": "#F2F2F4", "MASTER": "#FF2BD6", "REC": "#E5484D",
        "OK": "#4CC38A",
        "DEEP": "#0D0D0F", "LINE": "#1F1F24", "LINE3": "#34343B", "SOFT": "#A6A6AE",
        "CYAN": "#22E5FF", "PINK": "#FF2BD6", "VIOLET": "#9B7BFF", "WARN": "#E2A336", "BAD": "#E5484D",
    },
}
ROW_STYLES_BY_THEME = {
    # (fondo, texto) por estado de fila. Tonos oscuros para no deslumbrar en cabina.
    "system": {
        "loaded": ("#173a22", "#7ddc8f"),    # verde: ya cargado (tachado)
        "next": ("#4a4000", "#ffe14d"),      # amarillo: siguiente sugerencia
        "wildcard": ("#4d2c00", "#ffb04d"),  # naranja: comodín
        "skipped": ("#4a1717", "#ff8a80"),   # rojo: sugerencia saltada
    },
    "system_light": {                        # Windows en modo claro: los mismos colores, sobre fondo claro
        "loaded": ("#dcf1e1", "#1b6b33"),
        "next": ("#fff2c2", "#765000"),
        "wildcard": ("#ffe4cf", "#994300"),
        "skipped": ("#fbdcdc", "#a12020"),
    },
    "neon": {
        "loaded": ("#13261C", "#4CC38A"),
        "next": ("#2E2612", "#E2A336"),
        "wildcard": ("#2E1C12", "#E8793A"),
        "skipped": ("#2E1416", "#E5484D"),
    },
}

# Colores que solo define el tema neón; con el estilo del sistema se usan estos (dibujos de la pantalla de inicio).
_EXTRA_DEFAULTS = {
    "DEEP": "#101010", "LINE": "#2a2a2a", "LINE3": "#444444", "SOFT": "#cfcfcf",
    "CYAN": "#2a8cff", "PINK": "#ff8a00", "VIOLET": "#9b7bff", "WARN": "#ffb300", "BAD": "#e53935",
}

# Edición «Mixlight» (instalada sola): los mismos colores que su web (`rkbx_lights/web/mixlight.css`):
# grafito igual que MixReplay y el naranja #F0632F de acento en lugar del cian.
MIXLIGHT_PALETTE = {
    "TEXT": "#EDEDEF", "TEXT_DIM": "#8A8A93", "ACCENT": "#F0632F", "ON_ACCENT": "#0D0D0F",
    "CYAN": "#F0632F", "PINK": "#FF9A6C", "MASTER": "#FF9A6C", "ON_TONAL": "#EDEDEF",
}


def _mixlight_only() -> bool:
    try:
        from ..branding import is_mixlight
        return is_mixlight()
    except Exception:
        return False


THEMES = ("neon", "system")
DEFAULT_THEME = "neon"
current = DEFAULT_THEME
light = False            # estilo del sistema con Windows en modo claro (lo mira install())

# Colores en uso (los cambia apply()).
BG = PANEL = PANEL_2 = BORDER = TEXT = TEXT_DIM = ACCENT = ON_ACCENT = TONAL = ON_TONAL = ""
MASTER = REC = OK = ""
DEEP = LINE = LINE3 = SOFT = CYAN = PINK = VIOLET = WARN = BAD = ""
ROW_STYLES: dict[str, tuple[str, str]] = {}


def is_neon() -> bool:
    return current == "neon"


def normalize(name: str | None) -> str:
    """Nombre de tema válido: los quitados («material», «rekordbox») o desconocidos → neón."""
    return name if name in THEMES else DEFAULT_THEME


def apply(name: str | None) -> str:
    """Activa un tema: actualiza los colores del módulo y devuelve la hoja de estilos ("" = sistema)."""
    global current, light, ROW_STYLES
    name = normalize(name)
    current, light = name, False
    pal = dict(_EXTRA_DEFAULTS)
    pal.update(PALETTES[name])
    if name == "neon" and _mixlight_only():
        pal.update(MIXLIGHT_PALETTE)
    globals().update(pal)
    ROW_STYLES = ROW_STYLES_BY_THEME[name]
    if name == "system":
        return ""
    pal.update(FONT_UI=FONT_UI, FONT_TITLE=FONT_TITLE, FONT_MONO=FONT_MONO, GRID=_asset_url("grid.png"),
               ARROW_DOWN=_asset_url("arrow_down.png"), SPIN_UP=_asset_url("spin_up.png"),
               SPIN_DOWN=_asset_url("spin_down.png"), CHECK=_asset_url("check.png"))
    return _NEON_QSS.format(**pal)


def install(app, name: str | None) -> None:
    """Aplica el tema a toda la aplicación: fuentes incluidas, hoja de estilos y paleta.

    La paleta hace falta además de la hoja de estilos: las ventanas sin hoja propia (y lo que Qt
    dibuja sin pasar por ella) toman de ahí el fondo y el texto."""
    from PySide6.QtGui import QColor, QFont, QPalette
    load_fonts()
    global light, ROW_STYLES
    qss = apply(name)
    if current == "system":
        app.setPalette(app.style().standardPalette())
        light = app.palette().color(QPalette.Window).lightness() > 128
        if light:
            ROW_STYLES = ROW_STYLES_BY_THEME["system_light"]
        app.setFont(QFont())
        app.setStyleSheet("")
        return
    pal = QPalette()
    for role, color in ((QPalette.Window, BG), (QPalette.Base, DEEP), (QPalette.AlternateBase, PANEL),
                        (QPalette.WindowText, TEXT), (QPalette.Text, TEXT), (QPalette.ButtonText, TEXT),
                        (QPalette.Button, PANEL_2), (QPalette.ToolTipBase, PANEL_2),
                        (QPalette.ToolTipText, TEXT), (QPalette.Highlight, ACCENT),
                        (QPalette.HighlightedText, ON_ACCENT), (QPalette.Link, CYAN),
                        (QPalette.PlaceholderText, TEXT_DIM)):
        pal.setColor(role, QColor(color))
    app.setPalette(pal)
    f = QFont(ui_family())
    f.setPointSizeF(10)
    app.setFont(f)
    app.setStyleSheet(qss)


# ---------------------------------------------------------------------------
# Fuentes de la web incluidas en la app (SIL OFL 1.1, ver ui/fonts/OFL.txt)
# ---------------------------------------------------------------------------
FONTS_DIR = Path(__file__).resolve().parent / "fonts"
ASSETS_DIR = Path(__file__).resolve().parent / "assets"
FONT_UI = '"Geist", "Segoe UI Variable Text", "Segoe UI", Arial, sans-serif'
FONT_TITLE = FONT_UI
FONT_MONO = '"Geist Mono", "Cascadia Mono", Consolas, "DejaVu Sans Mono", monospace'
_loaded_families: set[str] | None = None


def load_fonts() -> set[str]:
    """Registra las fuentes de ``ui/fonts`` (una vez). Sin ellas se usan Segoe UI / Consolas."""
    global _loaded_families
    if _loaded_families is not None:
        return _loaded_families
    _loaded_families = set()
    try:
        from PySide6.QtGui import QFontDatabase
    except ImportError:
        return _loaded_families
    for path in sorted(FONTS_DIR.glob("*.ttf")) + sorted(FONTS_DIR.glob("*.otf")):
        fid = QFontDatabase.addApplicationFont(str(path))
        if fid >= 0:
            _loaded_families.update(QFontDatabase.applicationFontFamilies(fid))
    return _loaded_families


def _family(preferred: str, fallbacks: tuple[str, ...]) -> str:
    try:
        from PySide6.QtGui import QFontDatabase
        have = set(QFontDatabase.families())
    except Exception:  # noqa: BLE001  (sin Qt o sin aplicación)
        return preferred
    for f in (preferred,) + fallbacks:
        if f in have:
            return f
    return preferred


def ui_family() -> str:
    return _family("Geist", ("Segoe UI Variable Text", "Segoe UI"))


def title_family() -> str:
    return _family("Geist", ("Segoe UI Variable Display", "Segoe UI"))


def mono_family() -> str:
    return _family("Geist Mono", ("Cascadia Mono", "Consolas", "DejaVu Sans Mono"))


def _asset_url(name: str) -> str:
    """Imagen de ``ui/assets`` para la hoja de estilos (cuadrícula de 56 px del fondo, flechas, ✓)."""
    p = ASSETS_DIR / name
    return f'url("{p.as_posix()}")' if p.is_file() else "none"


# «Cabina» (id ``neon``, por defecto): la web en la ventana. Contenedores transparentes sobre el fondo
# grafito; las tarjetas (`QFrame#card`, `#deckPanel`, `#suggestionPanel`) tienen el panel #141417 con
# borde fino y esquinas de 14 px, como `.card` de la web. Un solo acento (cian), sin degradados ni brillos.
_NEON_QSS = """
QWidget {{
    background: transparent; color: {TEXT};
    font-family: {FONT_UI}; font-size: 10pt;
}}
QMainWindow, QDialog, QMessageBox {{
    background-color: {BG};
}}
QToolTip {{ background: {PANEL_2}; color: {TEXT}; border: 1px solid {LINE3}; border-radius: 6px; padding: 6px 9px; }}
QLabel {{ background: transparent; }}
QLabel[role="dim"] {{ color: {TEXT_DIM}; }}
QLabel[role="soft"] {{ color: {SOFT}; }}
QLabel[role="kicker"] {{ color: {TEXT_DIM}; font-size: 9pt; font-weight: 500; }}
QLabel[role="kickerCyan"] {{ color: {TEXT_DIM}; font-size: 9pt; font-weight: 500; }}
QLabel[role="title"] {{ font-family: {FONT_TITLE}; font-size: 16pt; font-weight: 500; color: {TEXT}; }}
QLabel[role="subtitle"] {{ font-family: {FONT_TITLE}; font-size: 11pt; font-weight: 500; color: {TEXT}; }}
QLabel[role="brand"] {{ font-family: {FONT_TITLE}; font-size: 12pt; font-weight: 600; color: {TEXT}; }}
QLabel[role="error"] {{ color: {BAD}; }}
QLabel[role="ok"] {{ color: {OK}; }}
QLabel[role="warn"] {{ color: {WARN}; }}
QLabel[role="pill"] {{
    background: {PANEL}; border: 1px solid {BORDER}; border-radius: 8px; padding: 4px 10px;
    color: {SOFT}; font-size: 9pt;
}}
QLabel[role="deckNum"] {{
    background: {TONAL}; color: {TEXT}; font-weight: 500;
    border: 1px solid {LINE3}; border-radius: 6px; padding: 1px 8px;
}}
QLabel[role="master"] {{
    background: transparent; color: {TEXT}; font-weight: 500; font-size: 9pt;
    border: 1px solid {LINE3}; border-radius: 6px; padding: 2px 8px; min-height: 12px;
}}
QLabel[role="bpm"] {{ color: {TEXT}; font-family: {FONT_MONO}; font-size: 20pt; font-weight: 500; }}
QLabel[role="value"] {{ font-weight: 500; font-size: 11pt; }}
QLabel[role="mono"] {{ font-family: {FONT_MONO}; color: {TEXT}; font-weight: 500; }}

QFrame#card, QFrame#deckPanel, QFrame#suggestionPanel, QGroupBox {{
    background: {PANEL}; border: 1px solid {BORDER}; border-radius: 14px;
}}
QFrame#loginCard {{ background: {PANEL}; border: 1px solid {LINE3}; border-radius: 16px; }}
QFrame#segmented {{ background: {DEEP}; border: 1px solid {LINE}; border-radius: 10px; }}
QFrame#header {{ background: transparent; border: none; border-bottom: 1px solid {LINE}; }}
QGroupBox {{ margin-top: 14px; padding: 14px 10px 10px 10px; }}
QGroupBox::title {{ subcontrol-origin: margin; left: 16px; padding: 0 6px; color: {TEXT_DIM};
                    font-size: 9pt; }}

QPushButton {{
    background: {PANEL_2}; color: {TEXT}; border: 1px solid {LINE3};
    border-radius: 9px; padding: 7px 16px; min-height: 20px; font-weight: 500;
}}
QPushButton:hover {{ background: {TONAL}; }}
QPushButton:pressed {{ background: #2A2A30; }}
QPushButton:disabled {{ background: {PANEL}; color: #5A5A62; border-color: {BORDER}; }}
QPushButton:checked {{ background: {TONAL}; color: {TEXT}; border-color: {SOFT}; }}
QPushButton:focus {{ outline: none; }}
QPushButton[role="primary"], QPushButton[role="cyan"] {{ background: {TEXT}; color: {BG}; border: 1px solid {TEXT}; }}
QPushButton[role="primary"]:hover, QPushButton[role="cyan"]:hover {{ background: #FFFFFF; border-color: #FFFFFF; }}
QPushButton[role="primary"]:disabled, QPushButton[role="cyan"]:disabled {{ background: #3A3A40; border-color: #3A3A40; color: #1A1A1E; }}
QPushButton[role="big"] {{ min-height: 30px; border-radius: 10px; font-size: 11pt; padding: 8px 20px; }}
QPushButton[role="link"] {{ background: transparent; border: none; color: {SOFT}; padding: 4px 0; text-align: left; text-decoration: underline; }}
QPushButton[role="link"]:hover {{ color: {TEXT}; }}
QPushButton[role="rec"] {{ background: transparent; color: {REC}; border: 1px solid #5A2A2D; }}
QPushButton[role="rec"]:hover {{ background: #24161A; }}
QPushButton[role="rec"]:checked {{ background: {REC}; color: {TEXT}; border-color: {REC}; }}
QPushButton[role="chip"] {{
    background: {PANEL}; color: {SOFT}; border: 1px solid {BORDER}; border-radius: 8px;
    padding: 3px 10px; min-height: 18px; font-size: 9pt;
}}
QPushButton[role="chip"]:hover {{ background: {TONAL}; color: {TEXT}; }}
QPushButton[role="chip"]:checked {{ background: {TONAL}; color: {TEXT}; border-color: {SOFT}; }}
QPushButton[role="chip"][offline="true"] {{ color: {WARN}; border-color: #5A4A10; }}
QPushButton[role="seg"] {{
    background: transparent; border: 1px solid transparent; border-radius: 7px; color: {SOFT};
    padding: 6px 14px; min-height: 22px; font-weight: 500;
}}
QPushButton[role="seg"]:hover {{ color: {TEXT}; }}
QPushButton[role="seg"]:checked {{ background: {TONAL}; color: {TEXT}; border-color: {LINE3}; }}
QPushButton[role="tile"] {{
    text-align: left; padding: 14px 18px; font-size: 10pt; border-radius: 12px;
    background: {PANEL}; color: {TEXT}; border: 1px solid {BORDER};
}}
QPushButton[role="tile"]:hover {{ background: {PANEL_2}; border-color: {LINE3}; }}
QPushButton[role="bigToggle"] {{
    font-size: 11pt; font-weight: 500; padding: 14px; min-height: 26px;
    border-radius: 12px; background: {PANEL_2}; color: {TEXT}; border: 1px solid {LINE3};
}}
QPushButton[role="bigToggle"]:checked {{ background: {TEXT}; color: {BG}; border-color: {TEXT}; }}
QToolButton {{ background: {PANEL_2}; color: {TEXT}; border: 1px solid {LINE3}; border-radius: 8px; padding: 4px; }}
QToolButton:hover {{ background: {TONAL}; }}
QToolButton:checked {{ background: {TONAL}; color: {TEXT}; border-color: {SOFT}; }}
QToolButton:disabled {{ color: #5A5A62; border-color: {BORDER}; }}

QLineEdit, QComboBox, QDoubleSpinBox, QSpinBox, QTimeEdit {{
    background: {DEEP}; color: {TEXT}; border: 1px solid {LINE3}; border-radius: 9px;
    padding: 7px 12px; min-height: 18px;
    selection-background-color: {TONAL}; selection-color: {TEXT};
}}
QLineEdit[role="big"] {{ padding: 10px 14px; font-size: 11pt; }}
QLineEdit:hover, QComboBox:hover, QDoubleSpinBox:hover, QSpinBox:hover {{ border-color: #4A4A52; }}
QLineEdit:focus, QComboBox:focus, QDoubleSpinBox:focus, QSpinBox:focus {{ border: 1px solid {CYAN}; }}
QLineEdit:disabled, QComboBox:disabled, QDoubleSpinBox:disabled, QSpinBox:disabled {{ color: #5A5A62; border-color: {BORDER}; }}
QComboBox::drop-down {{ border: none; width: 26px; }}
QComboBox::down-arrow {{ image: {ARROW_DOWN}; width: 10px; height: 6px; margin-right: 10px; }}
QDoubleSpinBox::up-button, QSpinBox::up-button, QDoubleSpinBox::down-button, QSpinBox::down-button {{
    background: transparent; border: none; width: 18px;
}}
QDoubleSpinBox::up-arrow, QSpinBox::up-arrow {{ image: {SPIN_UP}; width: 8px; height: 5px; }}
QDoubleSpinBox::down-arrow, QSpinBox::down-arrow {{ image: {SPIN_DOWN}; width: 8px; height: 5px; }}
QDoubleSpinBox::up-button, QSpinBox::up-button {{ subcontrol-position: top right; margin: 4px 8px 0 0; }}
QDoubleSpinBox::down-button, QSpinBox::down-button {{ subcontrol-position: bottom right; margin: 0 8px 4px 0; }}
QComboBox QAbstractItemView {{
    background: {PANEL_2}; color: {TEXT}; border: 1px solid {LINE3}; border-radius: 10px; padding: 4px;
    selection-background-color: {TONAL}; selection-color: {TEXT}; outline: none;
}}
QCheckBox, QRadioButton {{ background: transparent; spacing: 8px; }}
QCheckBox::indicator {{ width: 16px; height: 16px; border-radius: 5px; border: 1px solid {LINE3}; background: {DEEP}; }}
QCheckBox::indicator:hover {{ border-color: {SOFT}; }}
QCheckBox::indicator:checked {{ background: {ACCENT}; border-color: {ACCENT}; image: {CHECK}; }}
QTableView::indicator {{ width: 16px; height: 16px; border-radius: 5px; border: 1px solid {LINE3}; background: {DEEP}; }}
QTableView::indicator:hover {{ border-color: {SOFT}; }}
QTableView::indicator:checked {{ background: {ACCENT}; border-color: {ACCENT}; image: {CHECK}; }}
QRadioButton::indicator {{ width: 14px; height: 14px; border-radius: 8px; border: 1px solid {LINE3}; background: {DEEP}; }}
QRadioButton::indicator:checked {{ background: {CYAN}; border: 3px solid {DEEP}; }}

QTableWidget, QTableView {{
    background: transparent; alternate-background-color: #111114;
    gridline-color: transparent; border: none;
    selection-background-color: {TONAL}; selection-color: {TEXT};
}}
QTableCornerButton::section {{ background: transparent; border: none; }}
QHeaderView {{ background: transparent; }}
QHeaderView::section {{
    background: transparent; color: {TEXT_DIM}; border: none; border-bottom: 1px solid {BORDER};
    padding: 6px 8px; font-size: 9pt; font-weight: 500;
}}
QTableWidget::item {{ padding: 3px 6px; }}
QListWidget, QListView, QPlainTextEdit, QTextEdit, QTreeView, QTreeWidget, QScrollArea[role="card"] {{
    background: {DEEP}; color: {TEXT}; border: 1px solid {BORDER}; border-radius: 12px;
    selection-background-color: {TONAL}; selection-color: {TEXT};
}}
QPlainTextEdit, QTextEdit {{ padding: 6px; }}
QPlainTextEdit {{ font-family: {FONT_MONO}; font-size: 9pt; }}
QListWidget::item {{ padding: 8px 10px; border-radius: 8px; margin: 1px 4px; }}
QListWidget::item:hover {{ background: {PANEL_2}; }}
QListWidget::item:selected {{ background: {TONAL}; color: {TEXT}; }}
QScrollArea {{ border: none; }}
QScrollBar:vertical {{ background: transparent; width: 8px; margin: 6px 1px; }}
QScrollBar::handle:vertical {{ background: {LINE3}; min-height: 28px; border-radius: 3px; }}
QScrollBar::handle:vertical:hover {{ background: {SOFT}; }}
QScrollBar:horizontal {{ background: transparent; height: 8px; margin: 1px 6px; }}
QScrollBar::handle:horizontal {{ background: {LINE3}; min-width: 28px; border-radius: 3px; }}
QScrollBar::handle:horizontal:hover {{ background: {SOFT}; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
QProgressBar {{ background: {DEEP}; border: none; border-radius: 4px; color: transparent; }}
QProgressBar::chunk {{ border-radius: 4px; background: {ACCENT}; }}
QSlider::groove:horizontal {{ height: 6px; background: {DEEP}; border-radius: 3px; }}
QSlider::sub-page:horizontal {{ border-radius: 3px; background: {ACCENT}; }}
QSlider::handle:horizontal {{ background: {TEXT}; border: 3px solid {PANEL}; width: 12px; height: 12px;
                              margin: -6px 0; border-radius: 9px; }}
QSlider::groove:vertical {{ width: 6px; background: {DEEP}; border-radius: 3px; }}
QSlider::handle:vertical {{ background: {TEXT}; border: 3px solid {PANEL}; width: 12px; height: 12px;
                            margin: 0 -6px; border-radius: 9px; }}
QSplitter::handle {{ background: transparent; }}

QStatusBar {{ background: {PANEL}; color: {TEXT_DIM}; border-top: 1px solid {BORDER}; }}
QStatusBar QLabel {{ color: {TEXT_DIM}; }}
QMenuBar {{ background: transparent; padding: 2px 6px; }}
QMenuBar::item {{ padding: 5px 11px; background: transparent; border-radius: 6px; color: {SOFT}; }}
QMenuBar::item:selected {{ background: {PANEL_2}; color: {TEXT}; }}
QMenu {{ background: {PANEL}; border: 1px solid {LINE3}; border-radius: 10px; padding: 6px; }}
QMenu::item {{ padding: 7px 26px 7px 14px; border-radius: 6px; background: transparent; }}
QMenu::item:selected {{ background: {TONAL}; color: {TEXT}; }}
QMenu::item:disabled {{ color: #5A5A62; }}
QMenu::item:checked {{ color: {ACCENT}; }}
QMenu::separator {{ height: 1px; background: {BORDER}; margin: 6px 8px; }}
QTabWidget::pane {{ border: none; top: 0; }}
QTabWidget::tab-bar {{ alignment: left; }}
QTabBar {{ qproperty-drawBase: 0; }}
QTabBar::tab {{
    background: transparent; color: {SOFT}; border: 1px solid transparent; border-radius: 8px;
    padding: 7px 16px; margin: 0 4px 8px 0; font-weight: 500;
}}
QTabBar::tab:hover {{ color: {TEXT}; }}
QTabBar::tab:selected {{ background: {TONAL}; color: {TEXT}; border-color: {LINE3}; }}
QDockWidget {{ color: {TEXT_DIM}; }}
QDockWidget::title {{ background: {PANEL}; padding: 8px 12px; border-bottom: 1px solid {BORDER}; }}
QDialogButtonBox QPushButton {{ min-width: 70px; }}
"""


def camelot_color(code: str) -> str | None:
    """Color de la rueda Camelot (1 = rojizo … 12, como un círculo de tonos). None si no aplica."""
    try:
        n = int(code[:-1])
        minor = code[-1].upper() == "A"
    except (ValueError, IndexError):
        return None
    hue = ((n - 1) / 12.0 + 0.95) % 1.0
    if light:                            # sobre blanco, tonos oscuros (los claros no se leían)
        r, g, b = colorsys.hsv_to_rgb(hue, 1.0 if minor else 0.75, 0.50 if minor else 0.62)
    else:
        r, g, b = colorsys.hsv_to_rgb(hue, 0.55 if minor else 0.40, 0.95)
    return "#{:02x}{:02x}{:02x}".format(int(r * 255), int(g * 255), int(b * 255))


QSS = apply(DEFAULT_THEME)    # compatibilidad: hoja de estilos por defecto (y colores iniciales)
