"""Özel dağıtıcı ekle/kaldır web dışında da: CLI (--custom), MCP (custom=true), masaüstü kütüphane gezgini."""

from ki_supply import browser, cli, server

from test_custom_dist import extra
from test_gui_browser import _browser, gb  # noqa: F401
from test_server import _call
from test_weblib import make


def test_cli_adds_and_removes(env):
    path = make(env)
    argv = ["add-distributor", "P1", "RB-1", "--custom", "Robotistan", "--library", path, "--json"]
    assert cli.main(argv + ["--dry-run"]) == 0 and "RB-1" not in open(path, encoding="utf-8").read()
    assert cli.main(argv + ["--yes"]) == 0 and extra(path) == [("Robotistan", "RB-1", "P1")]
    assert cli.main(["remove-distributor", "P1", "--custom", "Robotistan", "--library", path, "--yes", "--json"]) == 0
    assert extra(path)[0][1] == ""


def test_cli_still_rejects_a_mistyped_distributor(env):
    path = make(env)
    before = open(path, encoding="utf-8").read()
    for argv in (["add-distributor", "P1", "--distributor", "mouserr"], ["add-distributor", "P1"]):
        try:
            code = cli.main(argv)
        except SystemExit as e:
            code = e.code
        assert code and open(path, encoding="utf-8").read() == before


def test_mcp_adds_and_removes(env):
    path = make(env)
    mcp = server.build_server()
    args = {"symbol": "P1", "distributor": "Robotistan", "number": "RB-1", "library": path, "custom": True}
    _call(mcp, "add_distributor", args)
    assert extra(path) == [("Robotistan", "RB-1", "P1")]
    _call(mcp, "remove_distributor", {"symbol": "P1", "distributor": "Robotistan", "library": path})
    assert extra(path)[0][1] == ""


def test_library_browser_adds_lists_and_removes(gb, env, monkeypatch):
    path = make(env)
    b, _ = _browser(gb, env)
    b.refresh()
    b.tree.selection.return_value = ("0",)
    b._ask_custom = lambda: ("Robotistan", "RB-1")
    monkeypatch.setattr(gb.messagebox, "askyesno", lambda *a, **k: True)
    b.add_custom_distributor()
    assert extra(path) == [("Robotistan", "RB-1", "P1")]
    b.refresh()
    assert ("Robotistan", "Robotistan") in browser.filled_distributors(b.shown[0])
    assert browser.filter_rows(b.rows, "rb-1")
    b._ask = lambda title, values, ask_text: ("Robotistan", "")
    b.remove_distributor()
    assert extra(path)[0][1] == ""
