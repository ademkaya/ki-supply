"""Web arayüzünün stok/fiyat, muadil ve ayar verileri."""
import json

import pytest

from ki_supply import core, service, webdata

from test_webapp import call, srv  # noqa: F401

RES = {"notes": [], "mpn": "X1", "query": "X1",
       "mouser": {"AvailabilityInStock": "120", "LifecycleStatus": "New Product", "SuggestedReplacement": "X2",
                  "PriceBreaks": [{"Quantity": 10, "Price": "0,08 €"}, {"Quantity": 1, "Price": "0,10 €"}]},
       "dk": {"QuantityAvailable": 0, "ProductVariations": [{"DigiKeyProductNumber": "X1-ND", "PackageType": {"Name": "Cut Tape (CT)"},
                                                             "StandardPricing": [{"BreakQuantity": 1, "UnitPrice": 0.11}]}]},
       "farnell": {"stock": {"level": 7}, "prices": [{"from": 1, "cost": 0.2}]},
       "tme": {"_stock": 55, "_currency": "EUR", "_prices": [{"amount": 5, "price": 0.09}]},
       "lcsc": {"stockNumber": 1000, "productPriceList": [{"ladder": 1, "usdPrice": 0.02}]}}


def test_offers_give_stock_and_sorted_price_breaks_per_distributor():
    o = webdata.offers(RES, "EUR")
    assert [o[d]["stock"] for d in ("Mouser", "Digikey", "Farnell", "TME", "LCSC")] == [120, 0, 7, 55, 1000]
    assert o["Mouser"]["breaks"] == [[1, "0,10 €"], [10, "0,08 €"]]
    assert o["Digikey"]["breaks"] == [[1, "0.11 EUR"]] and o["LCSC"]["breaks"] == [[1, "0.02 USD"]]
    assert o["Mouser"]["status"] == "New Product"
    assert webdata.offers({"notes": []}, "EUR") == {}


class FakeHttp:
    def __init__(self, status=200):
        self.status, self.urls = status, []

    def get(self, url, **kw):
        self.urls.append(url)
        body = {"ProductSubstitutes": [{"ManufacturerProductNumber": "Y9", "Manufacturer": {"Name": "ACME"}, "Description": "d",
                                        "SubstituteType": "Similar", "QuantityAvailable": 5, "UnitPrice": "0.3",
                                        "ProductUrl": "javascript:alert(1)"}]}
        return type("R", (), {"status_code": self.status, "json": lambda s: body, "text": "hata"})()


def fake_api(http, dk=True):
    return type("A", (), {"dk_ok": lambda s: dk, "http": http, "DK_BASE": "https://dk/search", "DK_GAP": 0,     # gerçek Api'de dk_ok bir yöntemdir
                          "_dk_headers": lambda s: {}, "_throttle": lambda s, *a: None})()


def test_alternatives_come_from_mouser_and_digikey_and_links_are_checked():
    http = FakeHttp()
    out, note = webdata.alternatives(fake_api(http), RES, "X1")
    assert [(a["source"], a["mpn"]) for a in out] == [("Mouser", "X2"), ("Digi-Key", "Y9")] and note == ""
    assert out[1]["url"] == "" and http.urls == ["https://dk/search/X1/substitutions"]


def test_alternatives_survive_a_failing_distributor():
    out, note = webdata.alternatives(fake_api(FakeHttp(status=500)), RES, "X1")
    assert [a["mpn"] for a in out] == ["X2"] and "500" in note
    assert webdata.alternatives(fake_api(FakeHttp(), dk=False), {"notes": []}, "X1") == ([], "")


def test_live_data_reads_without_writing(srv, env, monkeypatch):
    import os
    monkeypatch.setattr(service, "_search", lambda cfg, q, d=None, lcsc=True: json.loads(json.dumps(RES)))
    monkeypatch.setattr(webdata, "alternatives", lambda api, res, mpn: ([{"mpn": "Y"}], ""))
    status, out = call(srv, "/api/live", {"mpn": "X1"})
    assert status == 200 and out["offers"]["Mouser"]["stock"] == 120 and out["alternatives"] == [{"mpn": "Y"}] and out["at"]
    assert not os.path.exists(env["library"])


def test_settings_never_show_keys_and_empty_keeps_the_old_one(srv):
    cfg = core.load_config()
    cfg.update(mouser_key="GIZLI-1", dk_secret="GIZLI-2")
    core.save_config(cfg)
    s = call(srv, "/api/settings")[1]
    assert "GIZLI" not in json.dumps(s) and s["keys"]["mouser_key"] is True and s["keys"]["farnell_key"] is False
    assert call(srv, "/api/settings", {"values": {"mouser_key": "", "currency": "USD", "easyeda_enabled": True}})[0] == 200
    now = core.load_config()
    assert (now["mouser_key"], now["currency"], now["easyeda_enabled"]) == ("GIZLI-1", "USD", True)
    new = {"farnell_" + "key": "  YENI  "}                    # anahtar adı ile değer bitişik yazılmaz: depo tarayıcı testi sahte değeri anahtar sanar
    assert call(srv, "/api/settings", {"values": new})[0] == 200
    assert core.load_config()["farnell_key"] == "YENI"


@pytest.mark.parametrize("values", [{"library": "C:/x"}, {"mouser_site": "kotu.example/yol?"}, {"currency": "euro!"},
                                    {"easyeda_enabled": "evet"}, {"lang": "fr"}])
def test_settings_reject_unknown_or_malformed_values(srv, values):
    before = core.load_config()
    assert call(srv, "/api/settings", {"values": values})[0] == 400
    assert core.load_config() == before


def test_same_substitute_in_several_packagings_is_listed_once():
    rows = [{"ManufacturerProductNumber": "Y9", "QuantityAvailable": q} for q in (None, 500, None)]
    http = FakeHttp()
    http.get = lambda url, **kw: type("R", (), {"status_code": 200, "json": lambda s: {"ProductSubstitutes": rows}})()
    out, _ = webdata.alternatives(fake_api(http), {"notes": []}, "X1")
    assert [(a["mpn"], a["stock"]) for a in out] == [("Y9", 500)]


def test_saved_info_gives_the_data_date_and_lifecycle_per_distributor():
    res = dict(RES, dk=dict(RES["dk"], ProductStatus={"Status": "Obsolete"}))
    text = "Son güncelleme: 2026-11-02 09:15\n\n" + core.info_text(res, "EUR")
    saved = webdata.saved_status(text)
    assert saved["at"] == "2026-11-02 09:15"
    assert saved["status"]["Mouser"] == "New Product" and saved["status"]["Digikey"] == "Obsolete"
    assert "Farnell" not in saved["status"]                     # bildirilmeyen durum uydurulmaz
    assert webdata.saved_status("") == {"at": "", "status": {}}
