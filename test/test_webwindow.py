"""pywebview penceresi. Sahte 'webview' modülüyle: gerçek pencere açılmaz."""
import sys
import types
import urllib.error
import urllib.request

from ki_supply import webapp, webbrowsers


def test_window_shows_the_local_page_and_stops_the_server_on_close(env, monkeypatch):
    seen = {}

    def start():                      # pencere açıkken sunucu yanıt vermeli
        with urllib.request.urlopen(seen["url"], timeout=10) as r:
            seen["status"] = r.status

    fake = types.SimpleNamespace(settings={}, start=start,
                                 create_window=lambda title, url, **kw: seen.update(title=title, url=url))
    monkeypatch.setitem(sys.modules, "webview", fake)
    monkeypatch.setattr(webbrowsers, "open_url", lambda url: seen.update(browser=url))
    monkeypatch.setattr(webbrowsers, "choose", lambda question="": webbrowsers.DEFAULT)   # soru penceresi açılmaz (ekranda bekler, testi asar)
    webapp.main(["--window"])
    assert seen["title"] == "ki-supply" and seen["status"] == 200 and "browser" not in seen
    assert seen["url"].startswith("http://127.0.0.1:") and fake.settings["ALLOW_DOWNLOADS"] is True


def test_without_pywebview_it_says_so_and_uses_the_browser(env, monkeypatch, capsys):
    opened = []
    monkeypatch.setitem(sys.modules, "webview", None)
    monkeypatch.setattr(webbrowsers, "open_url", opened.append)
    monkeypatch.setattr(webapp.Server, "serve_forever", lambda self: None)
    webapp.main(["--window"])
    assert opened and "pywebview" in capsys.readouterr().out


def test_links_in_the_window_open_in_the_chosen_browser(env, monkeypatch):
    import json
    ran, asked, got = [], [], {}
    monkeypatch.setattr(webbrowsers, "installed", lambda: {"Google Chrome": "c.exe", "Opera": "o.exe"})
    monkeypatch.setattr(webbrowsers, "ask", lambda names, question="": asked.append(question) or ("Opera", False))
    monkeypatch.setattr(webbrowsers.subprocess, "Popen", ran.append)

    def post(url, body):
        base, token = url.split("/?t=")
        req = urllib.request.Request(base + "/api/open", json.dumps(body).encode(), {"X-Token": token})
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                return r.status
        except urllib.error.HTTPError as e:
            return e.code

    def start():
        url = got["url"]
        got["codes"] = [post(url, {"url": "https://ti.com/a.pdf"}), post(url, {"url": "file:///C:/x.exe"}),
                        post(url, {"url": "--kotu"})]

    fake = types.SimpleNamespace(settings={}, start=start, create_window=lambda title, url, **kw: got.update(url=url))
    monkeypatch.setitem(sys.modules, "webview", fake)
    webapp.main(["--window"])
    assert got["codes"] == [200, 400, 400] and ran == [["o.exe", "https://ti.com/a.pdf"]]
    assert len(asked) == 1 and "ağlant" in asked[0]          # bir kez, pencere açılmadan önce sorulur


def test_browser_mode_has_no_open_endpoint(env):
    server = webapp.make_server()
    try:
        assert server.link_browser is None
    finally:
        server.server_close()
