"""Arama seçeneği: Otomatik ya da yalnız bir dağıtıcı (pencere programındaki gibi)."""
import copy

from conftest import fake_lcsc_result

from ki_supply import core, service

from test_webapp import call, srv  # noqa: F401


def test_the_page_gets_the_available_modes(srv, env, monkeypatch):
    monkeypatch.setattr(core, "search_dist_available", lambda cfg, key: key in ("digikey", "mouser"))
    assert call(srv, "/api/library")[1]["modes"] == [["", "Otomatik"], ["digikey", "Yalnız Digi-Key"], ["mouser", "Yalnız Mouser"]]


def test_the_chosen_distributor_reaches_the_search_and_the_list(srv, env, monkeypatch):
    from ki_supply import webapp
    asked = []

    def search(cfg, mpn, distributor=None, lcsc=None):
        asked.append(distributor)
        if mpn == "yok":
            raise service.ServiceError("bulunamadı")
        return copy.deepcopy(fake_lcsc_result())
    monkeypatch.setattr(service, "_search", search)
    monkeypatch.setattr(webapp, "candidates", lambda cfg, q, offset=0, distributor="", reason="": asked.append(distributor) or {"candidates": {}})
    assert call(srv, "/api/search", {"query": "C25804", "distributor": "mouser"})[0] == 200
    call(srv, "/api/search", {"query": "yok", "distributor": "lcsc"})
    assert asked == ["mouser", "lcsc", "lcsc", "lcsc"]                 # metin: önce liste, sonra arama, bulunamazsa yine liste
    call(srv, "/api/search", {"query": "C25804"})
    assert asked[-1] is None


def test_free_text_offers_the_list_and_a_picked_row_goes_straight(srv, env, monkeypatch):
    from ki_supply import webapp
    monkeypatch.setattr(service, "_search", lambda cfg, mpn, distributor=None, lcsc=None: copy.deepcopy(fake_lcsc_result()))

    def found(items, source):
        return lambda cfg, q, offset=0, distributor="", reason="": {"candidates": {"items": [{}] * items, "source": source}}
    for items, source, listed in ((2, "Mouser", True), (1, "Mouser", False), (1, "Digi-Key", True)):
        monkeypatch.setattr(webapp, "candidates", found(items, source))
        assert ("candidates" in call(srv, "/api/search", {"query": "tsc"})[1]) is listed, (items, source)
    monkeypatch.setattr(webapp, "candidates", found(5, "Digi-Key"))
    assert "id" in call(srv, "/api/search", {"query": "tsc", "picked": True})[1]      # listeden seçilen yeniden listelenmez
    assert "id" in call(srv, "/api/search", {"query": "C25804"})[1]                    # sipariş numarası doğrudan
