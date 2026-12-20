"""Web arayüzünün hangi tarayıcıda açılacağı. Gerçek tarayıcı ve pencere açılmaz."""
import json
import os

from ki_supply import core, webbrowsers

from test_webapp import call, srv  # noqa: F401

def chosen_file():
    path = webbrowsers.choice_file()
    return json.load(open(path, encoding="utf-8")).get("web_browser") if os.path.isfile(path) else None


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
    assert chosen_file() == "Opera" and "web_browser" not in core.load_config()      # ayar dosyasına değil, ayrı dosyaya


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
    webbrowsers.remember("")                                  # ikinci adımda sorulup hatırlanan seçim temizlenir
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
    assert webbrowsers.saved() == "Opera" and "exe" not in json.dumps(s)


class FakeRegistry:
    """Windows kayıt defteri yerine: gerçek kayıt defterine hiçbir testte dokunulmaz."""
    def __init__(self, value=""):
        self.value = value

    def install(self, monkeypatch):
        monkeypatch.setattr(webbrowsers, "_use_registry", lambda: True)
        monkeypatch.setattr(webbrowsers, "_reg_read", lambda: self.value)
        monkeypatch.setattr(webbrowsers, "_reg_write", lambda name: setattr(self, "value", name) or True)
        return self


def test_choice_is_kept_in_the_registry_not_in_the_settings_file(env, monkeypatch):
    reg = FakeRegistry().install(monkeypatch)
    log = spy(monkeypatch)
    webbrowsers.open_url("u1")
    webbrowsers.open_url("u2")
    assert log["asked"] == 1 and reg.value == "Opera"
    assert "web_browser" not in core.load_config()


def test_an_old_choice_in_the_settings_file_is_used_and_moved(env, monkeypatch):
    reg = FakeRegistry().install(monkeypatch)
    cfg = core.load_config()
    cfg["web_browser"] = "Google Chrome"
    core.save_config(cfg)
    log = spy(monkeypatch)
    webbrowsers.open_url("u")
    assert log["asked"] == 0 and log["run"] == [[FOUND["Google Chrome"], "u"]]       # eski ayar okunur
    webbrowsers.remember("Opera")
    assert reg.value == "Opera" and "web_browser" not in core.load_config()           # yazınca kayıt defterine taşınır
    assert webbrowsers.saved() == "Opera"


def test_settings_screen_reads_and_writes_the_registry(env, monkeypatch):
    from ki_supply import webdata
    reg = FakeRegistry("Opera").install(monkeypatch)
    monkeypatch.setattr(webbrowsers, "installed", lambda: dict(FOUND))
    assert webdata.settings(core.load_config())["values"]["web_browser"] == "Opera"
    out = webdata.save_settings({"web_browser": "Google Chrome"})
    assert reg.value == "Google Chrome" and out["values"]["web_browser"] == "Google Chrome"
    assert "web_browser" not in core.load_config()
    webdata.save_settings({"web_browser": ""})
    assert reg.value == "" and webdata.settings(core.load_config())["values"]["web_browser"] == ""


def test_a_failing_registry_falls_back_to_a_separate_file(env, monkeypatch):
    monkeypatch.setattr(webbrowsers, "_use_registry", lambda: True)
    monkeypatch.setattr(webbrowsers, "_reg_read", lambda: "")
    monkeypatch.setattr(webbrowsers, "_reg_write", lambda name: False)
    webbrowsers.remember("Opera")
    assert chosen_file() == "Opera" and webbrowsers.saved() == "Opera" and "web_browser" not in core.load_config()
    assert os.path.basename(webbrowsers.choice_file()) == "tarayici.json"


def test_a_custom_config_folder_keeps_its_own_choice_file(env):
    assert webbrowsers._use_registry() is False              # KI_SUPPLY_CONFIG_DIR (profil/test): kayıt defteri kullanılmaz
    webbrowsers.remember("Opera")
    assert os.path.dirname(webbrowsers.choice_file()) == os.path.dirname(core.CONFIG_PATH) and chosen_file() == "Opera"


def test_writing_the_registry_removes_the_fallback_file(env, monkeypatch):
    webbrowsers.remember("Opera")                            # kayıt defteri yok: dosyaya yazılır
    assert os.path.isfile(webbrowsers.choice_file())
    FakeRegistry().install(monkeypatch)
    webbrowsers.remember("Google Chrome")
    assert not os.path.exists(webbrowsers.choice_file()) and webbrowsers.saved() == "Google Chrome"
