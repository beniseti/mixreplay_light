"""Multidioma de la ventana: todos los textos marcados con tr() tienen traducción al inglés."""

import ast
from pathlib import Path

from rkbx_practice.ui.i18n import EN, set_language, tr

ROOT = Path(__file__).resolve().parents[2] / "src"
DIRS = [ROOT / "rkbx_practice", ROOT / "rkbx_lights"]       # también los mensajes que no escribe la ventana
# El complemento de luces añade sus traducciones al cargarse
from rkbx_lights.i18n_en import EN as _LIGHTS_EN  # noqa: E402
for _k, _v in _LIGHTS_EN.items():
    EN.setdefault(_k, _v)


def _tr_literals():
    for path in sorted(p for d in DIRS for p in d.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and getattr(node.func, "id", None) == "tr" and node.args:
                a = node.args[0]
                options = [a] if isinstance(a, ast.Constant) else (
                    [a.body, a.orelse] if isinstance(a, ast.IfExp) else [])
                for o in options:
                    if isinstance(o, ast.Constant) and isinstance(o.value, str):
                        yield path.name, o.value


def test_every_ui_text_has_english_translation():
    missing = [(f, t) for f, t in _tr_literals() if t not in EN]
    assert not missing, missing
    assert len(list(_tr_literals())) > 80


def _strings():
    for path in (p for d in DIRS for p in d.rglob("*.py") if "i18n" not in p.name):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                yield node.value


def test_no_translation_is_left_over():
    """Al quitar o cambiar un texto se quita también su traducción."""
    assert not set(EN) - set(_strings())


def test_translations_use_english_quotes_and_no_emoji():
    import re
    emoji = re.compile("[\U0001F000-\U0001FAFF\u2600-\u26FF\u2705\u274C\u270F\u270B\u23ED\u23F1]")
    bad = [en for en in EN.values() if "«" in en or "»" in en]
    assert not bad
    assert not [t for pair in EN.items() for t in pair if emoji.search(t)]


def test_tr_switches_language_and_formats():
    try:
        set_language("en")
        assert tr("Guardar") == "Save"
        assert tr("{n} transiciones", n=3) == "3 transitions"
        assert tr("texto sin traducir") == "texto sin traducir"
        set_language("xx")                       # desconocido → español
        assert tr("Guardar") == "Guardar"
        assert tr("{n} transiciones", n=2) == "2 transiciones"
    finally:
        set_language("es")


def test_translations_keep_placeholders():
    import string
    fmt = string.Formatter()
    for es, en in EN.items():
        names_es = {f for _, f, _, _ in fmt.parse(es) if f}
        names_en = {f for _, f, _, _ in fmt.parse(en) if f}
        assert names_es == names_en, es


def test_the_key_relation_of_the_suggestion_is_translated():
    """Salen de camelot.py, no de un tr("…") de la ventana, y la búsqueda de textos no los ve."""
    from rkbx_practice.library.camelot import KeyRelation
    same = {"energy boost (+2)", "incompatible"}          # se escriben igual en los dos idiomas
    assert {r.label_es for r in KeyRelation} - same <= set(EN)
