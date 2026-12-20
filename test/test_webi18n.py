"""Web sayfasının dili ayardaki "lang" ile gelir."""
from ki_supply import core

from test_webapp import call, srv  # noqa: F401


def test_the_page_gets_the_table_of_the_chosen_language(srv, env):
    first = call(srv, "/api/i18n")[1]
    assert first["lang"] == "en" and ["Koyu tema", "Dark theme"] in first["rows"]      # varsayılan dil İngilizce
    cfg = core.load_config()
    cfg["lang"] = "tr"
    core.save_config(cfg)
    assert call(srv, "/api/i18n")[1] == {"lang": "tr", "rows": []}
    cfg["lang"] = "de"
    core.save_config(cfg)
    out = call(srv, "/api/i18n")[1]
    assert out["lang"] == "de" and ["Koyu tema", "Dunkles Design"] in out["rows"]
