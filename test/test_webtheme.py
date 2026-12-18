"""Tema seçimi ayarda saklanır: program her açılışta başka bir porttan yayın yaptığı için tarayıcı belleği tutmaz."""
from test_webapp import call, srv  # noqa: F401


def test_the_theme_is_remembered(srv, env):
    assert call(srv, "/api/library")[1]["theme"] == ""
    assert call(srv, "/api/settings", {"values": {"web_theme": "dark"}})[0] == 200
    assert call(srv, "/api/library")[1]["theme"] == "dark"
    assert call(srv, "/api/settings", {"values": {"web_theme": "pembe"}})[0] != 200
