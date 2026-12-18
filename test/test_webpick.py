"""Web arayüzünde aday listesi ve 'Model indir'. Ağ yok."""
from ki_supply import core, service

from test_webapp import call, srv  # noqa: F401
from test_webbom import upload  # noqa: F401

ITEMS = [{"manufacturer": "TI", "mpn": "LM711CN", "stock": 4, "description": "comparator", "ref": "296-1-ND"},
         {"manufacturer": "Bivar", "mpn": "ELM 7-110", "stock": 0, "description": "holder"}]


def not_exact(monkeypatch, calls):
    def search(cfg, q, d=None, lcsc=True):
        raise service.ChoiceError(f"'{q}' ile birebir eşleşen ürün yok")

    def candidates(cfg, text, offset=0, distributor=None):
        calls.append((text, offset, distributor))
        return {"source": distributor or "Digi-Key", "items": ITEMS, "total": 7, "has_more": True}
    monkeypatch.setattr(service, "_search", search)
    monkeypatch.setattr(service, "search_candidates", candidates)


def test_no_exact_match_gives_a_candidate_list(srv, monkeypatch):
    calls = []
    not_exact(monkeypatch, calls)
    status, out = call(srv, "/api/search", {"query": "LM711", "picked": True})      # doğrudan arama birebir bulamazsa
    assert status == 200 and "id" not in out
    c = out["candidates"]
    assert [i["mpn"] for i in c["items"]] == ["LM711CN", "ELM 7-110"] and c["source"] == "Digi-Key"
    assert c["next"] == 2 and "birebir" in c["reason"]


def test_list_can_be_continued_or_asked_from_another_distributor(srv, monkeypatch):
    calls = []
    not_exact(monkeypatch, calls)
    out = call(srv, "/api/search", {"query": "LM711", "list": True, "distributor": "mouser", "offset": 2})[1]
    assert calls[-1] == ("LM711", 2, "mouser") and out["candidates"]["next"] == 4


def test_if_the_list_is_empty_the_original_reason_is_shown(srv, monkeypatch):
    not_exact(monkeypatch, [])
    monkeypatch.setattr(service, "search_candidates",
                        lambda *a, **k: {"source": "", "items": [], "total": 0, "has_more": False})
    status, out = call(srv, "/api/search", {"query": "LM711", "picked": True})      # doğrudan arama birebir bulamazsa
    assert status == 400 and "birebir" in out["error"]


def test_model_download_asks_for_a_plan_then_writes(srv, monkeypatch):
    calls = []

    def fetch(cfg, query, library=None, items=None, confirm=False, overwrite=()):
        calls.append((query, confirm))
        return {"symbol": query, "wanted": ["footprint"], "written": confirm, "lcsc": "C1", "notes": []}
    monkeypatch.setattr(service, "fetch_files", fetch)
    assert call(srv, "/api/model", {"name": "X"})[1]["wanted"] == ["footprint"]
    assert call(srv, "/api/model", {"name": "X", "confirm": True})[1]["written"] is True
    assert calls == [("X", False), ("X", True)]


def test_page_learns_whether_saving_downloads_files(srv):
    cfg = core.load_config()
    cfg["easyeda_enabled"] = False
    core.save_config(cfg)
    assert call(srv, "/api/library")[1]["auto_model"] is False
