from rkbx_practice import devices


def test_controllers_from_device_names():
    names = ["Altavoces (DDJ-FLX4)", "DDJ-FLX4", "USB Root Hub", "Realtek High Definition Audio",
             "Pioneer DJ DDJ-400 (USB Audio)", "Logitech USB Receiver", "DJControl Inpulse 200 MK2"]
    assert devices.controllers_from_names(names) == ["DDJ-FLX4", "Pioneer DJ DDJ-400", "DJControl Inpulse 200 MK2"]


def test_mixers_are_equipment_too():
    assert devices.controllers_from_names(["XONE:96", "DJM-A9 Audio", "Teclado"]) == ["XONE:96", "DJM-A9 Audio"]


def test_the_session_keeps_what_was_connected(tmp_path):
    import json
    from rkbx_practice.config import SessionConfig
    from rkbx_practice.history import SessionRecorder
    rec = SessionRecorder(tmp_path, None, SessionConfig())
    rec.set_gear(["DDJ-FLX4"])                                   # sin grabar no hay dónde apuntarlo
    for names, want in ((["DDJ-FLX4"], ["DDJ-FLX4"]), (None, None), ([], None)):
        rec.start("Prueba")
        rec.set_gear(names)
        assert json.loads(rec.stop().read_text(encoding="utf-8")).get("gear") == want


def test_detect_unknown_or_none():
    assert devices.detect_controllers(runner=lambda: ["HD Audio"]) == []
    assert devices.detect_controllers(runner=lambda: (_ for _ in ()).throw(OSError("x"))) is None
