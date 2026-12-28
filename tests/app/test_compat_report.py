"""Aviso de versiones en las que no se encuentran los controles (rkbx_practice.compat_report)."""

from types import SimpleNamespace

import pytest

from rkbx_practice import compat_report
from rkbx_practice.compat_report import CONFIRM_S, RETRY_S, Reporter
from rkbx_practice.config import AppConfig
from rkbx_practice.dj.mixxx_memory import MixxxMemorySource
from rkbx_practice.dj.serato_memory import SeratoMemory
from rkbx_practice.live.sources import MemorySource, SourceError


class Box:
    def __init__(self, tmp_path, url="https://x.test", **cloud):
        self.cfg = AppConfig()
        self.cfg.cloud.url = url
        for k, v in cloud.items():
            setattr(self.cfg.cloud, k, v)
        self.t, self.sent, self.fail, self.path = 0.0, [], False, tmp_path / "sent.json"
        self.new()

    def new(self, checker=False):
        self.r = Reporter(self.cfg, checker, clock=lambda: self.t, post=self.post, path=self.path, sync=True)

    def post(self, url, data):
        if self.fail:
            raise OSError("sin red")
        self.sent.append((url, data))

    def see(self, seconds, what=("x",), version="9.0", step=10):
        for _ in range(int(seconds / step) + 1):
            self.r.missing("Serato DJ", version, what)
            self.t += step


def test_sent_once_and_only_after_a_while(tmp_path):
    b = Box(tmp_path)
    b.see(CONFIRM_S - 10)
    assert not b.sent
    b.see(120)
    (url, d), = b.sent
    assert url == "https://x.test/api/v1/compat"
    assert set(d) == {"software", "version", "missing", "source", "app", "edition"}      # nada del usuario
    assert (d["software"], d["version"], d["missing"]) == ("Serato DJ", "9.0", ["x"])
    b.new()                                                       # al abrir otra vez la app no se repite
    b.see(120)
    assert len(b.sent) == 1
    b.see(120, version="9.1")
    assert len(b.sent) == 2


def test_program_still_starting_is_not_reported(tmp_path):
    b = Box(tmp_path)
    b.see(30)
    b.r.ok("Serato DJ")
    b.see(30)
    assert not b.sent


def test_without_network_it_tries_again_later(tmp_path):
    b = Box(tmp_path)
    b.fail = True
    b.see(100)
    b.fail = False
    b.see(100)
    assert not b.sent
    b.see(RETRY_S)
    assert len(b.sent) == 1


@pytest.mark.parametrize("kw", [{"url": None}, {"url": "http://x.test"}, {"report_versions": False}])
def test_nothing_is_sent(tmp_path, kw):
    b = Box(tmp_path, **kw)
    b.see(300)
    assert not b.sent


# --- quién avisa ---------------------------------------------------------------
class Empty:
    """Un programa abierto sin ninguno de los controles que se buscan."""
    pointer_size, module_base, module_size = 8, 0x140000000, 0x1000

    def regions(self):
        return [(0x200000, 0x1000)]

    def read_bytes(self, addr, size):
        from rkbx_practice.memory.reader import MemoryReadError
        if 0x200000 <= addr and addr + size <= 0x201000:
            return bytes(size)
        raise MemoryReadError("fuera")


@pytest.fixture
def calls(monkeypatch):
    out = []
    monkeypatch.setattr(compat_report, "missing", lambda sw, v, what, source="": out.append((sw, v, list(what))))
    monkeypatch.setattr(compat_report, "ok", lambda sw: out.append((sw, "ok")))
    return out


def attach(name="", **_):
    return SimpleNamespace(version="9.9.9", access=Empty(), close=lambda: None, is_alive=lambda: True)


def test_each_program_reports(tmp_path, calls):
    cfg = AppConfig()
    cfg.base_dir = tmp_path
    cfg.rekordbox.offsets_dir = str(tmp_path)
    cfg.rekordbox.download_offsets = False
    assert SeratoMemory(("serato.exe",), 2, attach=attach).connect() is False
    with pytest.raises(SourceError):
        MixxxMemorySource(cfg, None, attach=attach).connect()
    assert [c[:2] for c in calls] == [("Serato DJ", "9.9.9"), ("Mixxx", "9.9.9")]
    calls.clear()
    MemorySource(cfg, attach=attach).connect()
    assert calls == [("Rekordbox", "9.9.9", ["todos los controles"])]


def test_rekordbox_reports_what_is_missing(calls):
    src = MemorySource(AppConfig())
    src.version, src._lacking = "7.9.0", ("deck 2: fader",)
    src._reader = SimpleNamespace(not_found=lambda: ["deck 1: eq_low"])
    src._controls = SimpleNamespace(missing=True)
    src._report_missing(SimpleNamespace(disabled=("deck1.bpm",)))
    (_, v, what), = calls
    assert v == "7.9.0" and what == ["deck 2: fader", "deck1.bpm (valores imposibles)", "deck 1: eq_low",
                                     "lista de controles por nombre"]
    calls.clear()
    src._lacking, src._reader.not_found, src._controls.missing = (), list, False
    src._report_missing(SimpleNamespace(disabled=()))
    assert calls == [("Rekordbox", "7.9.0", [])]                  # nada que falte: se olvida lo anterior
