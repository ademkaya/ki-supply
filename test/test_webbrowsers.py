"""Web arayüzünün hangi tarayıcıda açılacağı. Gerçek tarayıcı ve pencere açılmaz."""
import json

from ki_supply import core, webbrowsers

from test_webapp import call, srv  # noqa: F401

FOUND = {"Google Chrome": r"C:\c\chrome.exe", "Opera": r"C:\o\opera.exe"}


def spy(monkeypatch, found=FOUND, answer=("Opera", True)):
    log = {"run": [], "default": [], "asked": 0}
    monkeypatch.setattr(webbrowsers, "installed", lambda: dict(found))
    monkeypatch.setattr(webbrowsers.subprocess, "Popen", lambda args: log["run"].append(args))
    monkeypatch.setattr(webbrowsers.webbrowser, "open", lambda url: log["default"].append(url))

    def ask(names, question=""):
        log["asked"] += 1
        return answer
    monkeypatch.setattr(webbrowsers, "ask", ask)
    return log


def test_first_start_asks_and_remembers_the_choice(env, monkeypatch):
    log = spy(monkeypatch)
    webbrowsers.open_url("http://x/?t=1")
    webbrowsers.open_url("http://x/?t=2")
    assert log["asked"] == 1 and log["run"] == [[FOUND["Opera"], "http://x/?t=1"], [FOUND["Opera"], "http://x/?t=2"]]
    assert core.load_config()["web_browser"] == "Opera"


def test_without_remember_it_asks_again_and_cancel_uses_the_default(env, monkeypatch):
    log = spy(monkeypatch, answer=("Opera", False))
    webbrowsers.open_url("u")
    webbrowsers.open_url("u")
    assert log["asked"] == 2
    log = spy(monkeypatch, answer=None)
    webbrowsers.open_url("u")
    assert log["default"] == ["u"] and log["run"] == []


def test_saved_default_or_removed_browser_or_single_browser(env, monkeypatch):
    cfg = core.load_config()
    cfg["web_browser"] = webbrowsers.DEFAULT
    core.save_config(cfg)
    log = spy(monkeypatch)
    webbrowsers.open_url("u")
    assert log["asked"] == 0 and log["default"] == ["u"]
    cfg["web_browser"] = "Silinmiş"
    core.save_config(cfg)
    log = spy(monkeypatch)
    webbrowsers.open_url("u")
    assert log["asked"] == 1
    log = spy(monkeypatch, found={"Opera": "o"})
    cfg["web_browser"] = ""
    core.save_config(cfg)
    webbrowsers.open_url("u")
    assert log["asked"] == 0 and log["default"] == ["u"]


def test_executable_is_read_from_the_registry_command():
    assert webbrowsers._executable('"C:\\Program Files\\O\\opera.exe" --x') == "C:\\Program Files\\O\\opera.exe"
    assert webbrowsers._executable("C:\\a b\\f.exe -url") == "C:\\a b\\f.exe"
    assert webbrowsers._executable("") == ""


def test_settings_offer_installed_names_only(srv, monkeypatch):
    spy(monkeypatch)
    s = call(srv, "/api/settings")[1]
    assert s["browsers"] == ["Google Chrome", "Opera"] and s["values"]["web_browser"] == ""
    assert call(srv, "/api/settings", {"values": {"web_browser": "Opera"}})[0] == 200
    assert call(srv, "/api/settings", {"values": {"web_browser": r"C:\kotu.exe"}})[0] == 400
    assert core.load_config()["web_browser"] == "Opera" and "exe" not in json.dumps(s)
