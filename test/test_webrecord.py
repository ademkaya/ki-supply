"""Güncel stok, fiyat, durum ve muadiller parçayla birlikte 3D klasöründe CSV olarak saklanır."""
from ki_supply import core, webdata

from test_webapp import call, srv  # noqa: F401
from test_weblib import make

OFFERS = {"Mouser": {"stock": 12, "breaks": [[1, "0,10 €"], [10, "0,08 €"]], "status": "New Product"},
          "LCSC": {"stock": 0, "breaks": [], "status": ""}}
ALTS = [{"source": "Digi-Key", "mpn": "Y9", "maker": "ACME; Inc", "type": "Similar", "stock": 5, "price": "0.3",
         "description": "=HYPERLINK(1)", "url": "https://x/y"}]


def test_record_is_written_and_read_back_unchanged(tmp_path):
    path = webdata.save_record(str(tmp_path), 'CAP 1/2"', OFFERS, ALTS, "2026-12-13 15:27")
    assert path.endswith("CAP 1_2_.csv")
    back = webdata.load_record(str(tmp_path), 'CAP 1/2"')
    assert back == {"at": "2026-12-13 15:27", "offers": OFFERS, "alternatives": ALTS}
    text = open(path, encoding="utf-8-sig").read()
    assert ";=HYPERLINK" not in text                      # Excel formül olarak çalıştırmaz
    assert webdata.load_record(str(tmp_path), "yok") is None and webdata.save_record("", "a", OFFERS, ALTS, "t") == ""


def test_refresh_saves_for_a_library_part_and_the_part_shows_it(srv, env, monkeypatch):
    from ki_supply import webapp
    make(env)
    monkeypatch.setattr(webapp.webdata, "offers", lambda res, cur: OFFERS)
    monkeypatch.setattr(webapp.webdata, "alternatives", lambda api, res, mpn: (ALTS, ""))
    out = call(srv, "/api/live", {"mpn": "P1", "name": "P1"})[1]
    assert out["saved"].endswith("P1.csv") and env["model_dir"].replace("\\", "/") in out["saved"].replace("\\", "/")
    assert call(srv, "/api/part?name=P1")[1]["record"]["alternatives"] == ALTS
    assert call(srv, "/api/live", {"mpn": "P1", "name": "yok"})[1]["saved"] == ""      # kütüphanede olmayan ada yazılmaz


def test_an_empty_answer_does_not_erase_the_record(srv, env, monkeypatch):
    from ki_supply import webapp
    make(env)
    webdata.save_record(env["model_dir"], "P1", OFFERS, ALTS, "eski")
    monkeypatch.setattr(webapp.webdata, "offers", lambda res, cur: {})
    monkeypatch.setattr(webapp.webdata, "alternatives", lambda api, res, mpn: ([], "bağlantı yok"))
    assert call(srv, "/api/live", {"mpn": "P1", "name": "P1"})[1]["saved"] == ""
    assert webdata.load_record(env["model_dir"], "P1")["at"] == "eski"


def test_search_and_refresh_show_the_part_picture(srv, env, monkeypatch):
    from PIL import Image

    from ki_supply import ops, service, webapp
    make(env)
    monkeypatch.setattr(service, "_part_image", lambda res, order: Image.new("RGB", (900, 600), "red"))
    found = call(srv, "/api/search", {"query": "C25804"})[1]
    assert found["image"].startswith("data:image/jpeg;base64,")
    assert ops.part_image_path(env["model_dir"], "P1") is None                     # arama hiçbir şey yazmaz
    monkeypatch.setattr(webapp.webdata, "offers", lambda res, cur: OFFERS)
    monkeypatch.setattr(webapp.webdata, "alternatives", lambda api, res, mpn: ([], ""))
    out = call(srv, "/api/live", {"mpn": "P1", "name": "P1"})[1]
    assert out["image"] and ops.part_image_path(env["model_dir"], "P1")             # resmi olmayan parçaya güncellemede eklenir
