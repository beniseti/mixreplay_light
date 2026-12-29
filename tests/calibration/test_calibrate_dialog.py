"""Ventana «Calibrar Rekordbox» (menú Opciones) contra el "Rekordbox" simulado del asistente."""

import json
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("numpy")
try:
    from PySide6.QtCore import QEventLoop, QTimer
    from PySide6.QtWidgets import QApplication
except ImportError:  # PySide6 sin instalar o sin las bibliotecas del sistema (libEGL…)
    pytest.skip("PySide6 no disponible", allow_module_level=True)

from rkbx_practice import paths
from rkbx_practice.config import AppConfig
from rkbx_practice.offset_detect.memscan import FakeProcessMemory
from rkbx_practice.offset_detect.tracks import ASK_PREFIX
from tests.calibration.test_offset_detect import MOD_SIZE, FakeRekordbox, ScriptedConsole

VERSION = "7.2.99"


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def env(tmp_path, monkeypatch, app):
    user_dir = tmp_path / "user_offsets"
    cfg_dir = tmp_path / "cfg_offsets"
    cfg_dir.mkdir()
    monkeypatch.setattr(paths, "user_offsets_dir", lambda: user_dir)
    cfg = AppConfig()
    cfg.rekordbox.offsets_dir = str(cfg_dir)
    rb = FakeRekordbox(seed=11)
    mem = FakeProcessMemory(rb.m, MOD_SIZE)
    mem.version = lambda: VERSION + ".0"
    return cfg, rb, mem, user_dir, cfg_dir


def _dialog(cfg, rb, mem, **kw):
    from rkbx_practice.ui.calibrate_dialog import CalibrateDialog
    return CalibrateDialog(cfg, memory_factory=lambda: mem, access_factory=lambda: rb.m, **kw)


def _drive(dlg, script, cancel_on=None):
    """Responde a cada paso como lo haría el usuario y espera a que termine."""
    seen = []

    def on_step(kind, text):
        seen.append(text)
        if cancel_on is not None and cancel_on in text:
            dlg.cancel()
            return
        if kind == "action":
            script.action(text)
            dlg.done_btn.click()
        elif text.startswith(ASK_PREFIX):
            dlg.answer_edit.setText(script.ask(text))
            dlg.accept_btn.click()
        else:
            dlg.answer_edit.setText(str(script.ask_float(text)))
            dlg.accept_btn.click()

    dlg.step_shown.connect(on_step)
    result = []
    loop = QEventLoop()
    dlg.finished_run.connect(lambda how: (result.append(how), loop.quit()))
    QTimer.singleShot(120_000, loop.quit)
    return seen, result, loop


BASIC_D1 = [("track_path", 1), ("bpm", 1), ("position", 1), ("fader", 1), ("eq_low", 1)]


def test_calibrate_saves_each_step_and_probe(env):
    cfg, rb, mem, user_dir, cfg_dir = env
    # Offsets anteriores (configurados) con campos que no se calibran ahora: deben conservarse.
    (cfg_dir / f"{VERSION}.json").write_text(json.dumps({
        "version": VERSION, "module": "rekordbox.exe", "pointer_size": 8,
        "decks": {"2": {"bpm": {"chain": ["0x5000", "0x20", "0x20"], "type": "f32"}}},
        "global": {"crossfader": {"chain": ["0x1234"], "type": "f32"}},
        "_source": "signatures"}), encoding="utf-8")
    saved = []
    dlg = _dialog(cfg, rb, mem, on_saved=saved.append)
    assert dlg.version == VERSION and dlg.start_btn.isEnabled()
    assert not hasattr(dlg, "save_btn")                       # ya no hay «Guardar»: se guarda al momento
    # La tabla sabe qué hay: el BPM del deck 2 está; al abrir se marca lo básico que falta (decks 1-2)
    assert dlg._cell("bpm", 2).text().startswith("✓") and not dlg._cell("fader", 1).text().startswith("✓")
    plan = dlg.selected_plan()
    assert ("fader", 1) in plan and ("bpm", 2) not in plan and ("crossfader", None) not in plan
    dlg.mark_missing()                                        # botón «Marcar lo que falta»: todo
    assert ("eq_high", 2) in dlg.selected_plan() and ("crossfader", None) not in dlg.selected_plan()

    dlg.set_selection(BASIC_D1)                               # solo lo básico del deck 1
    seen, result, loop = _drive(dlg, ScriptedConsole(rb))
    dlg.start()
    loop.exec()
    assert result == ["done"], dlg.log_view.toPlainText()[-2000:]
    assert any("fader" in s for s in seen)

    dest = user_dir / f"{VERSION}.json"
    out = json.loads(dest.read_text())
    assert out["decks"]["1"]["bpm"]["chain"] == ["0x5000", "0x10", "0x20"]
    assert out["decks"]["1"]["fader"]["chain"] == ["0x5000", "0x10", "0x30"]
    assert out["decks"]["2"]["bpm"]["chain"] == ["0x5000", "0x20", "0x20"]      # se conserva
    # Pedido del usuario: tras el deck 1, se intentan los demás decks (deducidos y comprobados)
    assert out["decks"]["2"]["fader"]["chain"] == ["0x5000", "0x20", "0x30"]
    assert "encontrada por deducción" in dlg.log_view.toPlainText()
    assert out["global"]["crossfader"]["chain"] == ["0x1234"]
    assert out["_source"] == "calibrated"            # ya no cuenta como hallado con firmas
    assert (user_dir / f"{VERSION}.candidates.json").exists()
    assert saved == [dest]                            # reconecta una vez, al terminar
    assert dlg._cell("fader", 1).text().startswith("✓") and dlg.probe_btn.isEnabled() and dlg.recheck_btn.isEnabled()

    # «Probar»: la tabla muestra los valores en vivo y cambian al mover el fader.
    dlg.toggle_probe()
    rows = [dlg.probe_table.verticalHeaderItem(r).text() for r in range(dlg.probe_table.rowCount())]
    fader_row = rows.index("Fader")
    rb.state[1]["fader"] = 0.8
    rb.flush()
    dlg._probe_tick()
    assert dlg.probe_table.item(fader_row, 0).text() == "80 %"
    bpm_row = rows.index("BPM")
    assert dlg.probe_table.item(bpm_row, 0).text() == f"{rb.state[1]['bpm']:.2f}"
    assert "Crossfader" in rows
    # Sale todo lo que la app sabe leer, también lo que falta por calibrar; y nada más estorba en la ventana
    assert dlg.probe_table.item(rows.index("TRIM"), 0).text() == "sin calibrar"
    assert dlg.probe_table.item(rows.index("Beat FX (canal)"), 0).text() == "sin calibrar"
    assert "SYNC" not in rows                         # esta versión no tiene la lista de botones
    assert dlg._grid_box.isHidden() and not dlg.probe_tabs.isHidden() and not dlg.start_btn.isEnabled()
    dlg.toggle_probe()
    assert not dlg._grid_box.isHidden() and dlg.probe_tabs.isHidden() and dlg.start_btn.isEnabled()

    # «Comprobar tras reiniciar»: repite acciones con lo guardado y escribe al momento.
    seen, result, loop = _drive(dlg, ScriptedConsole(rb))
    dlg.set_selection(BASIC_D1)
    dlg.start_recheck()
    loop.exec()
    assert result == ["done"]
    assert any("cadenas estables" in line for line in dlg.log_view.toPlainText().splitlines())
    assert json.loads(dest.read_text())["decks"]["1"]["fader"]["chain"] == ["0x5000", "0x10", "0x30"]
    assert len(saved) == 2
    dlg.done(0)


def test_cancel_keeps_finished_steps(env):
    """Decisión del usuario: lo que ya terminó se guarda aunque se cancele después."""
    cfg, rb, mem, user_dir, _cfg_dir = env
    saved = []
    dlg = _dialog(cfg, rb, mem, on_saved=saved.append)
    seen, result, loop = _drive(dlg, ScriptedConsole(rb), cancel_on="fader")
    dlg.set_selection(BASIC_D1)
    dlg.start()
    loop.exec()
    assert result == ["cancelled"]
    assert dlg.start_btn.isEnabled()
    out = json.loads((user_dir / f"{VERSION}.json").read_text())
    assert set(out["decks"]["1"]) == {"track_path", "bpm", "position"}        # antes del fader
    assert saved == [user_dir / f"{VERSION}.json"]
    assert "guardado" in dlg.step_label.text()
    dlg.done(0)


def test_nothing_selected_does_not_start(env, monkeypatch):
    cfg, rb, mem, user_dir, _cfg_dir = env
    dlg = _dialog(cfg, rb, mem)
    from rkbx_practice.ui import calibrate_dialog
    shown = []
    monkeypatch.setattr(calibrate_dialog.QMessageBox, "information", lambda *a: shown.append(a))
    dlg.clear_marks()
    dlg.start()
    assert shown and not dlg.running()
    dlg.done(0)


def test_unavailable_disables_start(env):
    from rkbx_practice.ui.calibrate_dialog import CalibrateDialog, CalibrationUnavailable
    cfg, *_ = env

    def no_rekordbox():
        raise CalibrationUnavailable("Rekordbox no está abierto")
    dlg = CalibrateDialog(cfg, memory_factory=no_rekordbox)
    assert not dlg.start_btn.isEnabled() and not dlg.recheck_btn.isEnabled()
    assert "Rekordbox no está abierto" in dlg.version_label.text()
    dlg.done(0)


def test_main_window_has_options_menu(env, library):
    from rkbx_practice.app import PracticeController
    from rkbx_practice.ui.main_window import MainWindow
    cfg, *_ = env
    ctl = PracticeController(cfg, library)
    win = MainWindow(cfg, library, ctl)
    titles = [a.text() for a in win.menuBar().actions()]
    assert "&Opciones" in titles
    assert titles.index("&Ver") < titles.index("&Opciones") < titles.index("&Idioma")
    menu = next(a.menu() for a in win.menuBar().actions() if a.text() == "&Opciones")
    assert [a.text() for a in menu.actions()] == ["&Calibrar o probar el programa de DJ…"]
    win._handover = True
    win.close()


def test_poller_reconnect_reloads_source():
    from rkbx_practice.live.enrich import SnapshotEnricher  # noqa: F401  (solo para el tipo)
    from rkbx_practice.live.poller import LivePoller
    from rkbx_practice.live.sources import ScriptedSource
    from rkbx_practice.state import DeckState, MixerState

    made = []

    def factory():
        src = ScriptedSource([((DeckState(1), DeckState(2)), MixerState())])
        made.append(src)
        return src

    class Nop:
        def __getattr__(self, name):
            return lambda *a, **k: []

    statuses = []

    class L:
        def on_status(self, s):
            statuses.append(s.message)

        def on_snapshot(self, s):
            pass

        def on_events(self, e):
            pass

    p = LivePoller(AppConfig(), factory, Nop(), Nop(), L(), sleep=lambda s: None)
    p.step()
    assert len(made) == 1 and made[0].connected
    p.reconnect()
    p.step()                     # cierra la fuente y vuelve a conectar (offsets recargados)
    assert not made[0].connected and "Recargando offsets…" in statuses
    assert len(made) == 2 and made[1].connected


def test_step_picture_follows_the_wizard(env):
    """Pedido del usuario: el paso se ve dibujado (el control en la posición pedida), no solo en texto."""
    cfg, rb, mem, _user_dir, _cfg_dir = env
    dlg = _dialog(cfg, rb, mem)
    pictures = []
    dlg.step_shown.connect(lambda kind, text: pictures.append(dlg.picture.visual))
    seen, result, loop = _drive(dlg, ScriptedConsole(rb))
    dlg.set_selection([("fader", 1)])
    dlg.start()
    loop.exec()
    assert result == ["done"]
    assert pictures and all(v is not None for v in pictures)
    assert {(v.kind, v.target) for v in pictures} >= {("fader", 1.0), ("fader", 0.0), ("fader", 0.5)}
    assert dlg.picture.visual is None             # al terminar, dibujo en reposo
    from rkbx_practice.ui.step_picture import caption
    assert pictures[0].kind == "shuffle"          # antes, mandos en posiciones al azar
    faders = [v for v in pictures if v.kind == "fader"]
    assert caption(faders[0]).startswith("Fader del deck")      # varios decks a la vez: «Fader del deck 2 · …»
    assert any(len(v.pairs) == 2 for v in faders)
    for v in (pictures[0], faders[0]):
        dlg.picture.show_step(v)
        dlg.picture.grab()                        # se pinta sin errores
    dlg.picture.show_step(pictures[0])
    dlg.picture.grab()                            # se pinta sin errores
    dlg.done(0)


def test_calibration_asks_which_track_was_loaded(env):
    """Pedido del usuario (sustituye a «Elegir temas»): al cargar un tema se dice cuál es (con
    sugerencias de la biblioteca) y no hay que escribir el BPM."""
    from rkbx_practice.library.memory_library import InMemoryLibrary
    from rkbx_practice.library.models import Track
    from tests.calibration.test_offset_detect import SET, TrackConsole
    cfg, rb, mem, user_dir, _cfg_dir = env
    lib = InMemoryLibrary([Track.build(id=t.id, title=t.title, artist=t.artist, bpm=t.bpm,
                                       analysis_path="/" + t.anlz.upper() + "/ANLZ0000.DAT") for t in SET], [], {})
    dlg = _dialog(cfg, rb, mem, library=lib)
    assert not hasattr(dlg, "tracks_btn")                          # ya no hay «Elegir temas»
    script = TrackConsole(rb)
    seen, result, loop = _drive(dlg, script)
    dlg.set_selection([("track_path", 1), ("bpm", 1)])
    dlg.start()
    assert "Alpha — DJ A" in dlg._track_model.stringList()
    loop.exec()
    assert result == ["done"], dlg.log_view.toPlainText()[-2000:]
    out = json.loads((user_dir / f"{VERSION}.json").read_text())
    assert out["decks"]["1"]["bpm"]["chain"] == ["0x5000", "0x10", "0x20"]
    assert script.named and not script.asked                       # se dijo el tema, no el BPM
    dlg.done(0)


def _wait(cond, seconds=5.0):
    import time
    end = time.monotonic() + seconds
    while not cond() and time.monotonic() < end:
        QApplication.processEvents()
        time.sleep(0.01)
    assert cond()


def test_simple_mode_rekordbox_closed(env):
    cfg, rb, mem, user_dir, cfg_dir = env
    from rkbx_practice.ui.calibrate_dialog import CalibrateDialog

    def closed():
        raise RuntimeError("no está abierto")
    dlg = CalibrateDialog(cfg, memory_factory=closed, access_factory=lambda: rb.m, simple=True,
                          controller_detector=lambda: ["DDJ-400"])
    _wait(lambda: dlg._ctl_checked)
    assert "✗" in dlg.rb_check.text() and not dlg.start_btn.isEnabled()
    dlg.close()


def test_simple_mode_for_calibrators(env):
    cfg, rb, mem, user_dir, cfg_dir = env
    found = []
    dlg = _dialog(cfg, rb, mem, simple=True, controller_detector=lambda: list(found))
    assert dlg.simple and dlg.simple_intro.isVisibleTo(dlg) and not dlg._grid_box.isVisibleTo(dlg)
    assert not dlg.log_view.isVisibleTo(dlg) and not dlg.recheck_btn.isVisibleTo(dlg)
    _wait(lambda: dlg._ctl_checked)
    assert not dlg.start_btn.isEnabled() and "✗" in dlg.ctl_check.text()     # sin controladora no se empieza
    found.append("DDJ-FLX4")
    dlg._ctl_checked = False
    dlg._check_controllers()
    _wait(lambda: dlg._ctl_checked)
    assert "DDJ-FLX4" in dlg.ctl_check.text() and "✓" in dlg.rb_check.text()
    assert dlg.start_btn.isEnabled() and len(dlg.selected_plan()) > 5          # todo lo que falta
    dlg.details_btn.setChecked(True)
    assert dlg.log_view.isVisibleTo(dlg)
    dlg.advanced_cb.setChecked(True)
    assert not dlg.simple and dlg._grid_box.isVisibleTo(dlg)
    dlg.close()
    # versión ya publicada (offsets incluidos o descargados): un calibrador no la vuelve a calibrar
    (cfg_dir / f"{VERSION}.json").write_text(json.dumps({"version": VERSION, "decks": {}}), encoding="utf-8")
    dlg = _dialog(cfg, rb, mem, simple=True, controller_detector=lambda: None)
    assert dlg.published and not dlg.start_btn.isEnabled() and "ya funciona" in dlg.version_label.text()
    dlg.close()


def test_dialog_picks_the_open_program(env, tmp_path, monkeypatch):
    """Pedido del usuario: la ventana elige qué programa calibra (Serato: sus datos, su carpeta,
    con la controladora); con varios abiertos, desplegable; Mixxx no necesita calibrarse."""
    from rkbx_practice.dj import memory_position as mpmod
    from rkbx_practice.ui.calibrate_dialog import CalibrateDialog
    cfg, rb, mem, user_dir, _ = env
    serato_dir = tmp_path / "serato"
    monkeypatch.setattr(mpmod, "offsets_dir", lambda sid: serato_dir)
    dlg = CalibrateDialog(cfg, memory_factory=lambda: mem, access_factory=lambda: rb.m,
                          software_detector=lambda: (["serato"], ["mixxx"]))
    assert dlg.software_id == "serato" and "Serato" in dlg.windowTitle()
    assert dlg.work_dir == serato_dir and not dlg.program_combo.isVisible()
    dlg.mark_missing(all_fields=True)
    fields = set(dlg.selected_fields())
    assert {"fader", "eq_low", "position"} <= fields
    assert not fields & {"track_path", "color_fx", "crossfader"}
    assert "Serato" in dlg.recheck_btn.text()
    # Dos programas abiertos: se puede elegir
    dlg2 = CalibrateDialog(cfg, memory_factory=lambda: mem, access_factory=lambda: rb.m,
                           software_detector=lambda: (["rekordbox", "serato"], []))
    assert dlg2.software_id == "rekordbox" and dlg2.program_combo.count() == 2
    dlg2.program_combo.setCurrentIndex(1)
    assert dlg2.software_id == "serato" and dlg2.work_dir == serato_dir

    # Solo Mixxx abierto: no hace falta calibrar
    def closed():
        from rkbx_practice.ui.calibrate_dialog import CalibrationUnavailable
        raise CalibrationUnavailable("cerrado")
    dlg3 = CalibrateDialog(cfg, memory_factory=closed, access_factory=lambda: rb.m,
                           software_detector=lambda: ([], ["mixxx"]))
    assert "No hace falta calibrar Mixxx" in dlg3.version_label.text()
    assert not dlg3.start_btn.isEnabled() and dlg3.probe_btn.isEnabled() and dlg3._grid_box.isHidden()
    for d in (dlg, dlg2, dlg3):
        d.close()


def test_probe_shows_every_button_rekordbox_lists(env):
    """Pedido del usuario: «no se muestran todos los botones que estamos analizando»."""
    from rkbx_practice.memory.controls import DECK_CONTROLS, ControlReader, ControlsLayout
    from rkbx_practice.ui.calibrate_dialog import CONTROL_ROWS
    from tests.app.test_controls import LAYOUT, Heap
    cfg, rb, mem, _user, cfg_dir = env
    (cfg_dir / f"{VERSION}.json").write_text(json.dumps({
        "version": VERSION, "module": "rekordbox.exe", "pointer_size": 8,
        "decks": {n: {"bpm": {"chain": ["0x5000", c, "0x20"], "type": "f32"}} for n, c in (("1", "0x10"), ("2", "0x20"))}}))
    heap = Heap().basics()
    assert "Slip" in DECK_CONTROLS
    heap.add("Slip", 1, light=0)
    heap.add("HeadphoneCue", 2, light=0)
    pad = heap.add("PAD3_PadFx1", 2, value=0x45)
    heap.add("FX1-1", 0, value=127)
    for name in ("FX1-1On", "FX1-3On", "FX1Assign2"):
        heap.add(name, 0, light=0)
    heap.add("@FX1-3Select", 0, value=3)
    dlg = _dialog(cfg, rb, mem)
    dlg._control_reader = lambda access, table: ControlReader(heap.mem, ControlsLayout.from_dict(LAYOUT), sync=True)
    dlg.toggle_probe()                                # la primera lectura busca los botones
    dlg._probe_tick()
    heap.set(pad, value=0x05)                         # se pulsa el pad
    dlg._probe_tick()
    t = dlg.probe_table
    rows = [t.verticalHeaderItem(r).text() for r in range(t.rowCount())]
    assert all(label in rows for attr, label in CONTROL_ROWS if attr != "hot_pad")      # los hot cues, en Mixxx y Serato
    got = {name: [t.item(r, c).text() for c in range(2)] for r, name in enumerate(rows)}
    assert got["Estado del deck"] == ["sonando", "sonando"] and got["Tempo"] == ["+4.30 %", "+4.30 %"]
    assert got["SYNC"] == ["no", "no"] and got["MASTER"] == ["sí", "no"]
    assert got["SLIP"] == ["sí", "—"] and got["Cascos (CUE del canal)"] == ["—", "sí"]
    assert got["Pad de Pad FX pulsado"] == ["—", "3"]
    assert got["Beat FX (nivel)"][0] == "100 %"       # sin calibrar, de la lista de botones
    assert got["FX1-3"] == ["Reverb · encendido", "2"] and got["FX2-1"][0] == "—"
    assert dlg.probe_mixer.deck_vals[1]["controls"].pad_fx == 3
    dlg.probe_mixer.resize(700, 420)
    assert not dlg.probe_mixer.grab().isNull()        # se dibuja
    dlg.done(0)


def test_every_button_the_app_reads_is_in_the_probe():
    """Un botón nuevo en `DeckControls` tiene que salir también en «Probar»."""
    from dataclasses import fields

    from rkbx_practice.state import DeckControls
    from rkbx_practice.ui.calibrate_dialog import CONTROL_ROWS
    internal = {"loop_in_s", "loop_out_s", "last_cue_s", "last_cue_is_hot", "slip_s"}     # para saber de dónde sale un salto
    assert {f.name for f in fields(DeckControls)} == {a for a, _l in CONTROL_ROWS} | internal


@pytest.mark.parametrize("sid", ["mixxx", "serato"])
def test_probe_shows_everything_mixxx_and_serato_give(env, tmp_path, monkeypatch, sid):
    """Pedido del usuario: «Muestra en Mixxx/Serato todo lo disponible», sin calibrar nada."""
    from rkbx_practice.dj import memory_position as mpmod
    from rkbx_practice.memory.deck_reader import ReadResult
    from rkbx_practice.state import DeckControls, DeckState, FxSlot, MixerState
    from rkbx_practice.ui.calibrate_dialog import CONTROL_ROWS, NOT_GIVEN, CalibrateDialog
    monkeypatch.setattr(mpmod, "offsets_dir", lambda _sid: tmp_path / "sin_offsets")
    cfg, rb, mem, *_ = env

    class Live:
        live, decks, globals, closed = True, 4, {"crossfader", "color_fx_type"}, False
        slots = (FxSlot(1, 1, True, "Reverb", "1/2", 0.6, (2,), True),)

        def deck_fields(self, n):
            return ("track_path", "bpm", "position", "fader", "eq_low", "eq_mid", "eq_high", "gain", "color_fx")

        def title(self, deck):
            return "Ana - Uno" if deck.track_id else None

        def read(self):
            on = DeckControls(1, 2.5, 0, sync=True, slip=False, quantize=True, phones=True, loop=True, hot_pad=3)
            d2 = DeckState(2, "x", "t1", 128.0, 61.0, fader=0.5, eq_low=0.5, eq_mid=0.5, eq_high=0.5, gain=0.5,
                           color_fx=0.8, playing=True, controls=on)
            empty = [DeckState(n, controls=DeckControls(0)) for n in (1, 3, 4)]
            return ReadResult((empty[0], d2, *empty[1:]), MixerState(crossfader=0.25, color_fx_type="Filter",
                                                                      fx_slots=self.slots), [], 9)

        def close(self):
            self.closed = True

    live = Live()
    dlg = CalibrateDialog(cfg, memory_factory=lambda: mem, access_factory=lambda: rb.m, source_factory=lambda s: live,
                          software_detector=lambda: (["serato"], []) if sid == "serato" else ([], ["mixxx"]))
    assert dlg.software_id == sid and "No hace falta calibrar" in dlg.version_label.text()
    dlg.toggle_probe()
    dlg._on_source(live)                              # el hilo avisa con una señal: aquí, a mano
    t = dlg.probe_table
    rows = [t.verticalHeaderItem(r).text() for r in range(t.rowCount())]
    got = {name: [c.text() if (c := t.item(r, i)) else "" for i in range(4)] for r, name in enumerate(rows)}
    assert all((label in rows) == (attr not in NOT_GIVEN[sid]) for attr, label in CONTROL_ROWS)
    assert got["Tema cargado"][1] == "Ana - Uno" and got["COLOR"][1] == "80 %" and got["Tempo"][1] == "+2.50 %"
    assert got["SYNC"][1] == "sí" and got["SLIP"][1] == "no" and got["Hot cue pulsado"][1] == "3"
    assert got["Crossfader"][0] == "25 %" and got["Tipo de Color FX"][0] == "Filter"
    assert got["FX1-1"][:2] == ["Reverb · encendido", "beat 1/2 · 60 % · 2+M"]
    Live.slots += (FxSlot(3, 4, False, "Echo", None, 0.2),)                  # se añade un efecto con la prueba en marcha
    dlg._probe_tick()
    assert "FX3-4" in [t.verticalHeaderItem(r).text() for r in range(t.rowCount())]
    dlg.probe_mixer.resize(700, 420)
    assert not dlg.probe_mixer.grab().isNull()
    dlg.done(0)
    assert live.closed
    from rkbx_practice.ui.live_mixer import clock_text
    assert [clock_text(x) for x in (0.0, -0.02, -1.5, 59.96, 61.04)] == ["0:00.0", "0:00.0", "-0:01.5", "1:00.0", "1:01.0"]


def test_probe_without_a_table_reads_like_the_app(env):
    """Visto por el usuario con la 7.2.0: «No deja probar, dice que no hay offsets»."""
    from rkbx_practice.live.sources import MemorySource
    from rkbx_practice.memory.deck_reader import ReadResult
    from rkbx_practice.state import DeckState, MixerState
    from rkbx_practice.ui.calibrate_dialog import CalibrateDialog, _LiveSource
    cfg, rb, mem, *_ = env

    class Live:
        live, decks, globals = True, 4, {"crossfader"}
        deck_fields = staticmethod(lambda n: ("fader",))
        title = staticmethod(lambda deck: None)
        close = staticmethod(lambda: None)

        def read(self):
            return ReadResult(tuple(DeckState(n, fader=0.25 * n) for n in (1, 2, 3, 4)), MixerState(), [], 4)

    asked = []
    dlg = CalibrateDialog(cfg, memory_factory=lambda: mem, access_factory=lambda: rb.m,
                          source_factory=lambda sid: asked.append(sid) or Live())
    assert dlg.saved_file() is None and dlg.probe_btn.isEnabled() and "por su nombre" in dlg.version_label.text()
    loop = QEventLoop()
    dlg.source_ready.connect(lambda _found: loop.quit())
    QTimer.singleShot(5000, loop.quit)
    dlg.toggle_probe()
    loop.exec()
    rows = [dlg.probe_table.verticalHeaderItem(r).text() for r in range(dlg.probe_table.rowCount())]
    assert asked == ["rekordbox"] and dlg.probe_table.item(rows.index("Fader"), 1).text() == "50 %"
    dlg.done(0)

    # Si tampoco se encuentra por nombre, se dice; no se queda leyendo nada
    cfg.rekordbox.download_offsets = False
    from types import SimpleNamespace

    from rkbx_practice.memory import FakeMemory
    proc = SimpleNamespace(version="7.9.99.0", access=FakeMemory(module_size=0x1000), is_alive=lambda: True, close=lambda: None)
    backend = SimpleNamespace(name="Rekordbox", make_source=lambda c, lib: MemorySource(c, attach=lambda name: proc),
                              open_library=lambda c: None)
    import rkbx_practice.dj as dj
    old, dj.get_backend = dj.get_backend, lambda sid: backend
    try:
        with pytest.raises(RuntimeError, match="7.9.99"):
            _LiveSource(cfg, "rekordbox")
    finally:
        dj.get_backend = old
