import asyncio

from conftest import fake_lcsc_result

from ki_supply import core, server, service


class _Rows(list):
    primary = no_exact = False


def test_ambiguous_lcsc_does_not_stop_the_other_distributors(env, monkeypatch):
    def fake_run(api, cfg, mpn, mode, choose, status, **kw):
        picked = choose("LCSC: aday seç", _Rows(["X | AB | C1 | stok 1 | a", "Y | AB | C2 | stok 2 | b"]))
        return {"mpn": mpn, "dk": {"ManufacturerProductNumber": mpn}, "lcsc": None if picked is None else {}, "notes": []}
    monkeypatch.setattr(service, "run_search", fake_run)
    monkeypatch.setattr(core.Api, "dk_ok", lambda self: True)
    monkeypatch.setattr(core.Api, "lcsc_detail", lambda self, code: {"productCode": code, "productModel": "AB", "brandNameEn": "Y"})
    res = service._search(env, "AB")
    assert res["dk"] and res["lcsc"]["productCode"] == "C2"                      # tanıdık üretici yok: en stoklu yazılır


def test_messages_sent_to_mcp_name_tools_not_terminal_commands():
    text = {"next": "Bellekte: X. Terminalde fiyat penceresinde e = kütüphaneye ekle, b = seçili bileşene yaz (MCP: add_parts).",
            "message": "Seçildi. Varsayılana dönmek için: use default.", "notes": ["İndirmek için: add_model ID (MCP: fetch_files)."]}
    out = server.mcp_words(text)
    assert out["next"] == "Bellekte: X. Eklemek için add_parts."
    assert "use_library(choice='default')" in out["message"] and out["notes"] == ["İndirmek için: fetch_files."]


def test_symbol_without_drawing_is_a_warning(env, monkeypatch):
    monkeypatch.setattr(service, "_part_image", lambda res, order: None)
    res = fake_lcsc_result()
    name = service.add_part(env, res["mpn"], confirm=True, res=res)["symbol_name"]
    monkeypatch.setattr(core, "symbol_pins", lambda gfx: [])
    check = next(c for c in service.verify_symbol(env, name)["checks"] if c["check"] == "Sembol çizimi")
    assert check["status"] == "uyarı"


def test_bom_without_a_target_goes_to_the_active_library(env, tmp_path):
    bom = tmp_path / "liste.csv"
    bom.write_text("MPN\nAB123\n", encoding="utf-8")
    r = asyncio.run(server.build_server().call_tool("add_from_bom", {"path": str(bom), "dry_run": True}))
    assert "udmu.kicad_sym" in str(r) and "liste.kicad_sym" not in str(r)


def test_fill_lists_near_candidates_without_writing_them(env, monkeypatch):
    monkeypatch.setattr(service, "_part_image", lambda res, order: None)
    res = fake_lcsc_result()
    name = service.add_part(env, res["mpn"], confirm=True, res=res)["symbol_name"]
    for ok in ("dk_ok", "mouser_ok", "farnell_ok", "tme_ok"):
        monkeypatch.setattr(core.Api, ok, lambda self, ok=ok: ok == "farnell_ok")
    monkeypatch.setattr(service, "_individual_candidates", lambda cfg, text, key, offset: {"items": [
        {"manufacturer": "M", "mpn": res["mpn"] + "G", "ref": "123"}, {"manufacturer": "Z", "mpn": "ALAKASIZ", "ref": "9"}]})
    monkeypatch.setattr(core, "plan_fill_dists", lambda *a, **k: ([], [], {"add": [], "ds": [], "desc_auto": [], "notfound": [], "nompn": [],
                                                                            "skip": [], "err": [], "full": 0, "from_name": []}))
    out = service.fill_distributors(env, name)
    assert out["candidates"] == [{"distributor": "Farnell", "manufacturer": "M", "mpn": res["mpn"] + "G", "order_no": "123"}]
    assert not out["written"] and "add_distributor" in out["candidates_note"]


def test_lcsc_choice_prefers_a_maker_sold_elsewhere_then_stock():
    cands = [{"lcsc": "C1", "manufacturer": "HGSEMI", "mpn": "AB", "stock": "20.000"},
             {"lcsc": "C2", "manufacturer": "onsemi", "mpn": "AB", "stock": "5"},
             {"lcsc": "C3", "manufacturer": "onsemi", "mpn": "AB+", "stock": "99"}]
    dk = {"ManufacturerProductNumber": "AB", "Manufacturer": {"Name": "ON Semiconductor"}}
    assert service.pick_lcsc_candidate({"dk": dk, "mpn": "AB"}, cands)["lcsc"] == "C2"
    assert service.pick_lcsc_candidate({"mpn": "AB"}, cands)["lcsc"] == "C1"
    assert service.pick_lcsc_candidate({"mpn": "ZZ"}, cands) is None


def test_fill_prefers_a_known_maker_at_lcsc_but_never_skips_lcsc():
    class Api:
        def __init__(self, items):
            self.items = items

        def lcsc_ok(self):
            return True

        def lcsc_search(self, term):
            return self.items
    items = [{"productCode": "C1", "productModel": "AB", "brandNameEn": "HGSEMI", "stockNumber": 20000},
             {"productCode": "C2", "productModel": "AB", "brandNameEn": "onsemi", "stockNumber": 5}]
    known = lambda m: service.same_maker(m, "ON Semiconductor")
    assert core.find_at(Api(items), "LCSC", "AB", maker_ok=known)[0] == "C2"             # tanıdık üretici az stoklu olsa da öne geçer
    assert core.find_at(Api(items), "LCSC", "AB")[0] == "C1"                              # kural yoksa en stoklu
    only_clone = items[:1]
    assert core.find_at(Api(only_clone), "LCSC", "AB", maker_ok=known)[0] == "C1"        # hiçbiri tanıdık değil: en stoklu yine yazılır


def test_fill_can_find_the_part_at_tme_too():
    class Api:
        def tme_ok(self):
            return True

        def tme_by_mpn(self, mpn):
            return {"symbol": "LM358P-TME", "manufacturer_symbols": ["LM358P"], "manufacturer": {"name": "TEXAS INSTRUMENTS"}, "_stock": 120}
    assert core.find_at(Api(), "TME", "LM358P") == ("LM358P", "LM358P", 120, "TEXAS INSTRUMENTS")
    assert core.find_at(Api(), "TME", "OTHER") is None


def test_digikey_list_shows_out_of_stock_packaging_variants_of_the_searched_part():
    class Api:
        def dk_list(self, kw, offset=0):
            return [{"ManufacturerProductNumber": "USB-CABLE", "Manufacturer": {"Name": "Cable Co"}}], 1, True, 0

        def dk_keyword(self, kw):
            return [{"ManufacturerProductNumber": m, "Manufacturer": {"Name": "FTDI"}} for m in ("FT232RL-REEL", "FT232RL-TUBE", "FT232RLX", "XFT232RL")]
    prods = core.dk_list_with_exact(Api(), "FT232RL")[0]
    assert [p["ManufacturerProductNumber"] for p in prods] == ["FT232RL-REEL", "FT232RL-TUBE", "USB-CABLE"]
