"""Arayüz sunucusu açılırken ağ adı sorgusu yapmaz (macOS'ta ilk açılışı yarım dakikadan fazla bekletiyordu)."""
import socket

from ki_supply import webapp


def test_the_local_server_starts_without_a_host_name_lookup(monkeypatch):
    def lookup(*_a):
        raise AssertionError("ad sorgusu yapıldı")
    monkeypatch.setattr(socket, "getfqdn", lookup)
    server = webapp.make_server()
    try:
        assert server.server_name == "127.0.0.1" and server.server_port > 0
    finally:
        server.server_close()
        server.boms.close()
