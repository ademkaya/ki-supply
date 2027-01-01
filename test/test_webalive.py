"""Sayfa ile sunucu arasında açık duran bağlantı: sekme kapanınca kopar, sunucu bunu bildirim beklemeden anlar."""
import json
import socket
import time

from test_webapp import srv  # noqa: F401


def connect(srv, page, token=None):
    port = srv.server_address[1]
    body = json.dumps({"id": page}).encode()
    s = socket.create_connection(("127.0.0.1", port), timeout=5)
    s.sendall((f"POST /api/alive HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nX-Token: {token or srv.token}\r\n"
               f"Content-Type: application/json\r\nContent-Length: {len(body)}\r\n\r\n").encode() + body)
    return s


def gone(srv, page, seconds=6):
    end = time.time() + seconds
    while time.time() < end:
        if page not in srv.presence.pages:
            return True
        time.sleep(0.1)
    return False


def test_a_dropped_connection_counts_as_a_closed_page(srv):
    s = connect(srv, "p1")
    assert b" 200 " in s.recv(200)
    assert "p1" in srv.presence.pages
    s.close()
    assert gone(srv, "p1")


def test_only_a_few_connections_are_held_so_the_browser_is_not_starved(srv):
    held = [connect(srv, f"p{i}") for i in range(3)]
    assert all(b" 200 " in s.recv(200) for s in held)
    assert b" 204 " in connect(srv, "p9").recv(200)
    for s in held:
        s.close()


def test_the_connection_needs_the_token(srv):
    assert b" 403 " in connect(srv, "p1", token="x").recv(200)
