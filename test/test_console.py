"""Konsolsuz Windows derlemesi: terminalden açılınca çıktı o terminale bağlanır; kısayoldan açılınca hiçbir şey yapılmaz."""
import sys

from ki_supply import console


class Kernel32:
    def __init__(self, ok):
        self.ok, self.calls = ok, []

    def AttachConsole(self, pid):
        self.calls.append(pid)
        return self.ok


def test_attaches_to_the_parent_terminal_when_there_is_no_console(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "stdout", None)
    monkeypatch.setattr(sys, "stderr", None)
    k = Kernel32(True)
    assert console.attach_parent_console(kernel32=k, opener=lambda *a, **kw: open(tmp_path / "out.txt", "w", encoding="utf-8")) is True
    assert k.calls == [-1]
    print("Çıktı görünür", file=sys.stdout)
    sys.stdout.flush()
    assert "Çıktı görünür" in (tmp_path / "out.txt").read_text(encoding="utf-8")


def test_nothing_changes_when_launched_from_a_shortcut(monkeypatch):
    monkeypatch.setattr(sys, "stdout", None)
    monkeypatch.setattr(sys, "stderr", None)
    assert console.attach_parent_console(kernel32=Kernel32(False)) is False
    assert sys.stdout is None and sys.stderr is None


def test_an_existing_console_is_left_alone(monkeypatch):
    k = Kernel32(True)
    assert console.attach_parent_console(kernel32=k) is False and k.calls == []


def test_an_error_while_attaching_never_stops_the_program(monkeypatch):
    monkeypatch.setattr(sys, "stdout", None)
    monkeypatch.setattr(sys, "stderr", None)

    class Broken:
        def AttachConsole(self, pid):
            raise OSError("yok")
    assert console.attach_parent_console(kernel32=Broken()) is False
