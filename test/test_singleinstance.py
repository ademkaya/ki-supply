"""ki-supply aynı ayar klasörüyle ikinci kez başlatılınca yeni sunucu açmaz; çalışan oturumun adresini tarayıcıda açar."""
import json
import os
import threading

from ki_supply import core, webapp, webbrowsers, webinstance


import pytest

REAL_FOCUS = webinstance.focus_browser                      # öteki testler gerçek pencerelere dokunmasın diye değiştirilir


@pytest.fixture(autouse=True)
def no_real_windows(monkeypatch):
    monkeypatch.setattr(webinstance, "focus_browser", lambda *a, **k: False)


def start_running_instance():
    s = webapp.make_server(port=0)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    webinstance.register(s.url)
    return s


def test_register_and_find_a_running_session(env):
    s = start_running_instance()
    try:
        assert webinstance.running_url() == s.url
    finally:
        s.shutdown(); s.server_close()


def test_a_dead_session_is_ignored_and_its_file_removed(env):
    s = start_running_instance()
    s.shutdown(); s.server_close()                          # sunucu kapandı, dosya kaldı (program öldürüldü)
    assert webinstance.running_url() is None
    assert not os.path.exists(webinstance.path())


def test_only_a_loopback_address_from_the_file_is_ever_opened(env):
    with open(webinstance.path(), "w", encoding="utf-8") as f:
        json.dump({"url": "http://example.com/?t=x", "pid": 1}, f)
    assert webinstance.running_url() is None
    with open(webinstance.path(), "w", encoding="utf-8") as f:
        f.write("bozuk")
    assert webinstance.running_url() is None


def test_unregister_only_removes_its_own_entry(env):
    webinstance.register("http://127.0.0.1:1/?t=a")
    webinstance.unregister("http://127.0.0.1:2/?t=b")
    assert os.path.exists(webinstance.path())
    webinstance.unregister("http://127.0.0.1:1/?t=a")
    assert not os.path.exists(webinstance.path())


def test_second_start_neither_starts_a_server_nor_opens_a_tab(env, monkeypatch):
    s = start_running_instance()
    monkeypatch.setattr(webinstance, "focus_browser", lambda *a, **k: True)     # pencere bulundu
    opened, made = [], []
    monkeypatch.setattr(webbrowsers, "open_url", lambda url: opened.append(url))
    real = webapp.make_server
    monkeypatch.setattr(webapp, "make_server", lambda *a, **k: made.append(1) or real(*a, **k))
    try:
        webapp.main([])
    finally:
        s.shutdown(); s.server_close()
    assert opened == [] and made == []                       # çalışan sunucu varsa ne yeni sunucu ne yeni sekme açılır


def test_second_start_passes_the_part_number_to_the_running_session(env, monkeypatch):
    s = start_running_instance()
    opened = []
    monkeypatch.setattr(webbrowsers, "open_url", lambda url: opened.append(url))
    try:
        webapp.main(["--part", "GRM155R60J475ME87"])
    finally:
        s.shutdown(); s.server_close()
    assert opened == [s.url + "&part=GRM155R60J475ME87"]


def test_first_start_registers_itself_and_removes_the_entry_on_exit(env, monkeypatch):
    seen = {}
    monkeypatch.setattr(webbrowsers, "open_url", lambda url: seen.setdefault("url", url))
    monkeypatch.setattr(webapp.Server, "serve_forever", lambda self, *a, **k: seen.setdefault("file", os.path.exists(webinstance.path())) and (_ for _ in ()).throw(KeyboardInterrupt()))
    webapp.main([])
    assert seen["file"] is True and not os.path.exists(webinstance.path())


def test_each_config_folder_has_its_own_session(env, monkeypatch, tmp_path):
    s = start_running_instance()
    try:
        other = tmp_path / "baska"
        other.mkdir()
        monkeypatch.setattr(core, "CONFIG_PATH", str(other / "settings.json"))
        assert webinstance.running_url() is None            # başka ayar klasörü (profil) ayrı oturumdur
    finally:
        s.shutdown(); s.server_close()


def test_second_start_brings_the_open_tab_forward_instead_of_opening_another(env, monkeypatch):
    s = start_running_instance()
    opened, focused = [], []
    monkeypatch.setattr(webbrowsers, "open_url", lambda url: opened.append(url))
    monkeypatch.setattr(webinstance, "focus_browser", lambda *a, **k: focused.append(1) or True)
    try:
        webapp.main([])
    finally:
        s.shutdown(); s.server_close()
    assert focused == [1] and opened == []


def test_part_number_still_opens_a_tab_because_the_page_must_load_it(env, monkeypatch):
    s = start_running_instance()
    opened = []
    monkeypatch.setattr(webbrowsers, "open_url", lambda url: opened.append(url))
    monkeypatch.setattr(webinstance, "focus_browser", lambda *a, **k: True)
    try:
        webapp.main(["--part", "X1"])
    finally:
        s.shutdown(); s.server_close()
    assert opened == [s.url + "&part=X1"]


def test_focus_picks_only_browser_windows_that_show_the_ki_supply_tab():
    shown = []
    windows = [(1, "ki-supply - Visual Studio Code", "Chrome_WidgetWin_1"),                 # başlıkta yalnız klasör adı
               (2, webinstance.TITLE + " - Google Chrome", "Chrome_WidgetWin_1"),
               (3, webinstance.TITLE, "CabinetWClass")]                                     # tarayıcı olmayan pencere
    ok = REAL_FOCUS(windows=lambda: windows, restore=lambda h: shown.append(("restore", h)),
                                   foreground=lambda h: shown.append(("front", h)) or True)
    assert ok is True and shown == [("restore", 2), ("front", 2)]


def test_focus_reports_failure_when_no_window_matches():
    assert REAL_FOCUS(windows=lambda: [(1, "baska", "Chrome_WidgetWin_1")], restore=lambda h: None,
                                     foreground=lambda h: True) is False


def test_page_title_is_distinct_enough_to_find():
    page = (os.path.join(os.path.dirname(core.__file__), "web", "index.html"))
    assert "<title>" + webinstance.TITLE + "</title>" in open(page, encoding="utf-8").read()


def test_window_closed_but_server_alive_opens_that_same_server_without_starting_another(env, monkeypatch):
    s = start_running_instance()
    opened, made = [], []
    monkeypatch.setattr(webbrowsers, "open_url", lambda url: opened.append(url))
    real = webapp.make_server
    monkeypatch.setattr(webapp, "make_server", lambda *a, **k: made.append(1) or real(*a, **k))
    try:
        webapp.main([])                                     # odak işlevi otomatik olarak False döner: pencere yok
    finally:
        s.shutdown(); s.server_close()
    assert opened == [s.url] and made == []


def test_the_brand_is_written_with_capitals_on_the_page():
    from pathlib import Path
    page = (Path(webinstance.__file__).parent / "web" / "index.html").read_text(encoding="utf-8")
    assert "<b>Ki-Supply</b>" in page and "<b>ki-supply</b>" not in page and webinstance.TITLE.startswith("Ki-Supply ")
