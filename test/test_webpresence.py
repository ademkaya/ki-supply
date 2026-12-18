"""Tarayıcı kapanınca ki-supply de kapanır: sayfa varlığı (açık sayfalar) ve sunucudaki izleme."""
from ki_supply import webpresence
from test_webapp import call, srv  # noqa: F401  (srv: sınama sunucusu)


class Clock:
    now = 1000.0

    def __call__(self):
        return self.now


def make(**kw):
    c = Clock()
    return webpresence.Presence(clock=c, **kw), c


def test_never_exits_before_a_page_has_connected():
    p, c = make(grace=5, stale=180)
    c.now += 10000
    assert p.should_exit() is False                       # tarayıcı hiç açılmadıysa sunucu beklemeye devam eder


def test_exits_a_few_seconds_after_the_last_page_closes():
    p, c = make(grace=5, stale=180)
    p.opened("a")
    assert p.should_exit() is False
    p.closed("a")
    c.now += 4
    assert p.should_exit() is False                       # yenileme için kısa bekleme
    c.now += 2
    assert p.should_exit() is True


def test_reload_does_not_shut_the_server_down():
    p, c = make(grace=5, stale=180)
    p.opened("a")
    p.closed("a")                                         # yenilemede eski sayfa kapanır, yenisi hemen açılır
    c.now += 1
    p.opened("b")
    c.now += 30
    assert p.should_exit() is False


def test_one_closed_tab_keeps_the_server_while_another_is_open():
    p, c = make(grace=5, stale=180)
    p.opened("a")
    p.opened("b")
    p.closed("a")
    c.now += 60
    p.ping("b")
    assert p.should_exit() is False


def test_a_page_that_vanished_without_closing_expires_after_the_stale_time():
    p, c = make(grace=5, stale=180)
    p.opened("a")
    c.now += 170
    assert p.should_exit() is False
    c.now += 20                                           # tarayıcı olay göndermeden kapandı
    assert p.should_exit() is False                       # süre dolduğunu yeni fark etti: bekleme başlar
    c.now += 6
    assert p.should_exit() is True


def test_a_pinging_page_never_expires():
    p, c = make(grace=5, stale=180)
    p.opened("a")
    for _ in range(40):
        c.now += 60
        p.ping("a")
        assert p.should_exit() is False


def test_system_sleep_does_not_count_as_a_vanished_page():
    p, c = make(grace=5, stale=180)
    p.opened("a")
    p.tick()
    c.now += 3 * 3600                                     # bilgisayar uyudu; sayfa uyanınca tekrar ping atar
    p.tick()
    assert p.should_exit() is False
    c.now += 100
    p.ping("a")
    assert p.should_exit() is False


def test_page_endpoint_registers_and_removes_pages(srv):  # noqa: F811
    assert call(srv, "/api/page", {"id": "x1", "op": "open"})[0] == 200
    assert "x1" in srv.presence.pages
    assert call(srv, "/api/page", {"id": "x1", "op": "ping"})[0] == 200
    assert call(srv, "/api/page", {"id": "x1", "op": "close"})[0] == 200
    assert "x1" not in srv.presence.pages


def test_page_endpoint_needs_the_token_and_a_valid_operation(srv):  # noqa: F811
    assert call(srv, "/api/page", {"id": "x1", "op": "open"}, token="yanlis")[0] != 200
    assert "x1" not in srv.presence.pages
    assert call(srv, "/api/page", {"id": "x1", "op": "sil"})[0] == 400


def test_page_reports_itself_and_says_goodbye_on_close():
    html = open("ki_supply/web/index.html", encoding="utf-8").read()
    assert '"/api/page"' in html and 'op: "open"' in html and 'op: "ping"' in html
    assert "pagehide" in html and "keepalive: true" in html and 'op: "close"' in html


def raw_post(s, path, raw):
    import http.client
    c = http.client.HTTPConnection("127.0.0.1", s.server_port, timeout=30)
    c.request("POST", path, raw, {"X-Token": s.token, "Content-Type": "application/json"})
    r = c.getresponse()
    r.read()
    c.close()
    return r.status


def test_page_endpoint_survives_garbage_bodies(srv):  # noqa: F811
    for raw in (b"[1, 2]", b"null", b'"metin"', b"{bozuk", b"", b'{"op": 5, "id": {}}'):
        assert raw_post(srv, "/api/page", raw) in (200, 400), raw     # 500 ve bağlantı kopması olmaz
    assert not srv.presence.pages
    assert call(srv, "/api/library")[0] == 200                         # sunucu hâlâ ayakta


def test_page_id_is_required_and_capped(srv):  # noqa: F811
    assert call(srv, "/api/page", {"op": "open"})[0] == 400
    assert call(srv, "/api/page", {"op": "open", "id": ""})[0] == 400
    assert call(srv, "/api/page", {"op": "open", "id": "x" * 500})[0] == 200
    assert [len(k) for k in srv.presence.pages] == [64]


def watch_until_stopped(server, seconds):
    """Kendi serve_forever döngüsünü ve izleyiciyi başlatır; sunucu `seconds` içinde durduysa True."""
    import threading
    from ki_supply import webapp
    done = threading.Event()

    def serve():
        server.serve_forever()
        done.set()
    threading.Thread(target=serve, daemon=True).start()
    threading.Thread(target=webapp._watch, args=(server,), daemon=True).start()
    stopped = done.wait(seconds)
    if not stopped:
        server.shutdown()
        done.wait(5)
    server.server_close()
    return stopped


def fresh_server(grace=0.3):
    from ki_supply import webapp
    server = webapp.make_server(port=0)
    server.presence = webpresence.Presence(grace=grace, stale=60)
    return server


def test_server_stops_itself_after_the_last_page_closes(env):
    server = fresh_server()
    server.presence.opened("a")
    server.presence.closed("a")
    assert watch_until_stopped(server, 6) is True


def test_server_keeps_running_while_a_page_is_open(env):
    server = fresh_server()
    server.presence.opened("a")
    assert watch_until_stopped(server, 3) is False


def test_server_does_not_stop_during_a_library_write(env):
    server = fresh_server()
    server.boms.lib_job = {"running": True}
    server.presence.opened("a")
    server.presence.closed("a")
    assert watch_until_stopped(server, 3.5) is False                    # BOM'dan kütüphane yazımı sürerken kapanmaz


def test_server_stops_once_the_library_write_is_finished(env):
    import threading
    server = fresh_server()
    server.boms.lib_job = {"running": True}
    server.presence.opened("a")
    server.presence.closed("a")
    threading.Timer(1.5, lambda: server.boms.lib_job.update(running=False)).start()
    assert watch_until_stopped(server, 8) is True                       # iş bitince bir sonraki yoklamada kapanır


def test_busy_covers_writes_updates_and_library_builds(env):
    from ki_supply import webapp
    server = fresh_server()
    try:
        assert webapp._busy(server) is False
        with server.write_lock:
            assert webapp._busy(server) is True
        server.update.state["running"] = True
        assert webapp._busy(server) is True
        server.update.state["running"] = False
        server.boms.lib_job = {"running": True}
        assert webapp._busy(server) is True
        server.boms.lib_job["running"] = False
        assert webapp._busy(server) is False
    finally:
        server.server_close()


def test_server_stops_even_when_the_console_cannot_print_turkish_letters(env, monkeypatch):
    """Yönlendirilmiş çıktıda ya da eski kod sayfalı konsolda (cp1252) 'ı' yazılamaz; izleyici bu yüzden ölmemeli."""
    import io
    import sys
    monkeypatch.setattr(sys, "stdout", io.TextIOWrapper(io.BytesIO(), encoding="cp1252", errors="strict"))
    server = fresh_server()
    server.presence.opened("a")
    server.presence.closed("a")
    assert watch_until_stopped(server, 6) is True


def test_main_makes_the_console_streams_safe_before_printing(env, monkeypatch):
    import io
    import sys
    from ki_supply import webapp, webbrowsers
    out = io.TextIOWrapper(io.BytesIO(), encoding="cp1252", errors="strict")
    monkeypatch.setattr(sys, "stdout", out)
    monkeypatch.setattr(webbrowsers, "open_url", lambda url: None)
    monkeypatch.setattr(webapp.Server, "serve_forever", lambda self: None)
    webapp.main([])                                       # 'ü' cp1252'de var ama 'ı' yok: yazdırma çökmemeli
    assert out.encoding.lower().replace("-", "") == "utf8"


def test_window_mode_does_not_start_the_page_watcher(env, monkeypatch):
    """--window: pencere kapanınca program zaten biter; sayfa izleyicisi yalnız tarayıcı modunda çalışır."""
    from ki_supply import webapp, webbrowsers
    started = []
    monkeypatch.setattr(webapp, "_window", lambda server, url=None: True)
    monkeypatch.setattr(webapp, "_watch", lambda server: started.append(1))
    monkeypatch.setattr(webbrowsers, "open_url", lambda url: None)
    webapp.main(["--window"])
    assert started == []


def test_browser_mode_starts_the_page_watcher(env, monkeypatch):
    from ki_supply import webapp, webbrowsers
    started = []
    monkeypatch.setattr(webapp, "_watch", lambda server: started.append(1))
    monkeypatch.setattr(webbrowsers, "open_url", lambda url: None)
    monkeypatch.setattr(webapp.Server, "serve_forever", lambda self: None)
    webapp.main([])
    import time
    time.sleep(0.3)
    assert started == [1]
