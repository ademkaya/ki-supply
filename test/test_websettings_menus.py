"""Ayarlar: site, mağaza ve para birimi serbest metin değil menüdür; LCSC arayüzde kapatılamaz (anahtarsız kullanıcı yalnız onu kullanır)."""
import re
from pathlib import Path

from ki_supply import core, webdata

from test_webapp import call, srv  # noqa: F401

MENU_FIELDS = ("currency", "dk_site", "mouser_site", "farnell_store", "tme_country")
PAGE = Path(__file__).resolve().parent.parent / "ki_supply" / "web" / "index.html"


def values(options):
    return [v for v, _ in options]


def test_settings_offer_a_menu_for_every_site_store_and_currency_field(srv):
    s = call(srv, "/api/settings")[1]
    assert set(MENU_FIELDS) <= set(s["choices"])
    for field in MENU_FIELDS:
        assert len(s["choices"][field]) >= 5 and all(len(o) == 2 and o[1] for o in s["choices"][field]), field
    assert "EUR" in values(s["choices"]["currency"]) and "DE" in values(s["choices"]["dk_site"])
    assert "www.mouser.de" in values(s["choices"]["mouser_site"]) and "de.farnell.com" in values(s["choices"]["farnell_store"])
    assert values(s["choices"]["tme_country"])[0] == ""                   # boş = Digi-Key sitesiyle aynı ülke (eski davranış)


def test_menu_labels_have_translations(srv):
    from ki_supply import translate
    texts = {t[0] for t in translate.I18N_ROWS}
    assert "TME mağazası" in texts and "Digi-Key sitesiyle aynı" in texts


def test_every_menu_value_is_accepted_when_saved(srv):
    s = call(srv, "/api/settings")[1]
    for field in MENU_FIELDS:
        for value in values(s["choices"][field]):
            assert call(srv, "/api/settings", {"values": {field: value}})[0] == 200, (field, value)


def test_a_value_already_in_the_settings_stays_selectable(srv):
    cfg = core.load_config()
    cfg["mouser_site"] = "www.mouser.example"                             # menüde olmayan, elle girilmiş eski değer
    core.save_config(cfg)
    s = call(srv, "/api/settings")[1]
    assert "www.mouser.example" in values(s["choices"]["mouser_site"]) and s["values"]["mouser_site"] == "www.mouser.example"


def test_invalid_values_are_still_rejected(srv):
    for field, bad in (("currency", "euro"), ("dk_site", "Germany"), ("mouser_site", "https://x"), ("tme_country", "pl")):
        assert call(srv, "/api/settings", {"values": {field: bad}})[0] == 400, field


def test_lcsc_cannot_be_switched_off_from_the_browser(srv):
    s = call(srv, "/api/settings")[1]
    assert "lcsc_enabled" not in s["values"]
    assert call(srv, "/api/settings", {"values": {"lcsc_enabled": False}})[0] == 400


def test_lcsc_stays_on_for_browser_requests_even_if_an_old_setting_turned_it_off(srv, monkeypatch):
    cfg = core.load_config()
    cfg["lcsc_enabled"] = False
    core.save_config(cfg)
    seen = []
    real = webdata.settings
    monkeypatch.setattr(webdata, "settings", lambda c: seen.append(c.get("lcsc_enabled")) or real(c))
    assert call(srv, "/api/settings")[0] == 200 and seen == [True]


def test_page_builds_these_fields_as_menus_and_has_no_lcsc_checkbox():
    page = PAGE.read_text(encoding="utf-8")
    assert "lcsc_enabled" not in page and "LCSC kullan" not in page
    assert "s.choices" in page and re.search(r"tme_country", page)


def test_missing_library_message_points_to_the_settings_screen_not_the_file():
    import pytest
    from ki_supply import service, translate
    with pytest.raises(service.ServiceError) as e:
        service.resolve_library({"library": ""}, "")
    text = str(e.value)
    assert "Kütüphane sekmesi" in text and "ki-supply-cli set-default-library-path" in text and "ayar dosyasında" not in text
    assert "Settings" in translate.tr_to(text, "en") and "settings file" not in translate.tr_to(text, "en")


def test_no_digikey_substitutes_query_without_digikey_keys(env, monkeypatch):
    from ki_supply import webdata

    class NoNetwork:
        def get(self, *a, **kw):
            raise AssertionError("anahtarsız Digi-Key'e sorgu gitmemeli")
    monkeypatch.setattr(core.Api, "http", property(lambda self: NoNetwork()))
    api = core.Api(core.load_config() | {"dk_id": "", "dk_secret": ""})
    found, note = webdata.alternatives(api, {}, "GRM155R60J475ME87")
    assert found == [] and note == ""


def test_browser_tab_shows_the_app_icon(srv):
    import http.client
    c = http.client.HTTPConnection("127.0.0.1", srv.server_port, timeout=10)
    c.request("GET", "/favicon.ico")
    r = c.getresponse()
    data = r.read()
    assert r.status == 200 and r.getheader("Content-Type") == "image/x-icon" and data[:4] == b"\x00\x00\x01\x00"
    assert "img-src 'self'" in r.getheader("Content-Security-Policy")
    c.close()
    page = PAGE.read_text(encoding="utf-8")
    assert re.search(r'<link rel="icon"[^>]*href="/favicon.ico"', page)
    assert (PAGE.parent / "favicon.ico").read_bytes() == (PAGE.parent.parent.parent / "packaging" / "ki-supply.ico").read_bytes()


def test_page_closes_itself_when_the_server_is_gone():
    page = PAGE.read_text(encoding="utf-8")
    assert "window.close()" in page and "serverGone" in page
    assert re.search(r'visibilitychange', page)                      # sekmeye dönülünce hemen yoklanır
    assert 'ping"' in page and "failed" in page                      # üst üste başarısız ping sayılır


def test_page_is_greyed_out_and_disabled_when_it_cannot_close_itself():
    page = PAGE.read_text(encoding="utf-8")
    assert "grayscale" in page and "pointer-events" in page and "inert" in page
