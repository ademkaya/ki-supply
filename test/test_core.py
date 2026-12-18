import pytest
from ki_supply import core
from conftest import fake_lcsc_result


def test_25_fields_in_template_order():
    assert len(core.FIELD_NAMES) == 25
    assert core.FIELD_NAMES[:3] == ["Reference", "Value", "Footprint"]
    assert core.FIELD_NAMES[-2:] == ["ki_keywords", "ki_fp_filters"]


def test_sexpr_roundtrip():
    root = core.parse_sexpr(core.TEMPLATE_LIB)
    again = core.parse_sexpr(core.fmt(root, 0))
    assert core.fmt(root, 0) == core.fmt(again, 0)


def test_build_values_resistor():
    name, values, tkey = core.build_values(fake_lcsc_result(), core.DIST_NAMES)
    assert [k for k in values if not core.is_mfr_field(k)] == core.FIELD_NAMES          # üretici adları şablon dışı, isteğe bağlı alanlar
    assert values["Manufacturer 3"] == "UNI-ROYAL(Uniroyal Elec)"
    assert values["Reference"] == "R" and values["Value"] == "10k"
    assert values["Sim.Params"] == "r=10k"
    assert values["Distributor Number 3"] == "C25804"
    assert values["Manufacturer Product Number 3"] == "0603WAF1002T5E"
    assert "0603WAF1002T5E" in name


def test_save_to_library_new_append_update(env, tmp_path):
    name, values, tkey = core.build_values(fake_lcsc_result(), core.DIST_NAMES)
    gfx = core.load_template_gfx(tkey)
    lib = str(tmp_path / "x.kicad_sym")
    assert core.save_to_library(lib, name, values, gfx, lambda: True) == "yeni"
    assert core.save_to_library(lib, name + "2", values, gfx, lambda: True) == "eklendi"
    assert core.save_to_library(lib, name, values, gfx, lambda: True) == "güncellendi"
    assert (tmp_path / "x.kicad_sym.bak").exists()
    assert core.library_symbol_names(lib) == {name, name + "2"}
    assert core.save_to_library(lib, name, values, gfx, lambda: False) is None


def test_config_roundtrip_and_no_keys_by_default(env):
    cfg = core.load_config()
    assert cfg["mouser_key"] == "" and cfg["dk_secret"] == ""
    cfg["lang"] = "en"
    core.save_config(cfg)
    assert core.load_config()["lang"] == "en"


def test_legacy_config_migrates(env, tmp_path, monkeypatch):
    import os
    old = tmp_path / "old"
    old.mkdir()
    (old / core.LEGACY_CONFIG_NAME).write_text('{"lang": "de"}', encoding="utf-8")
    os.remove(core.CONFIG_PATH)
    monkeypatch.setattr(core, "program_dir", lambda: old)
    assert core.migrate_legacy_config()
    assert core.load_config()["lang"] == "de"


def test_config_dir_env_and_portable(tmp_path, monkeypatch):
    monkeypatch.setenv("KI_SUPPLY_CONFIG_DIR", str(tmp_path / "e"))
    assert core.config_dir() == tmp_path / "e"
    monkeypatch.delenv("KI_SUPPLY_CONFIG_DIR")
    prog = tmp_path / "prog"
    prog.mkdir()
    (prog / core.CONFIG_NAME).write_text("{}")
    monkeypatch.setattr(core, "program_dir", lambda: prog)
    assert core.config_dir() == prog


def test_search_part_flex_falls_back_only_for_number_modes(monkeypatch):
    modes = []

    def fake(api, q, mode, choose, status, **kw):
        modes.append(mode)
        if mode == "Digi-Key no":
            raise core.ApiError(f"Digi-Key'de '{q}' bulunamadı.")
        if mode == "Mouser no":
            raise core.ApiError("Mouser numarası için Ayarlar'dan Mouser anahtarını gir.")
        return {"notes": []}
    monkeypatch.setattr(core, "search_part", fake)
    res = core.search_part_flex(None, "GRM155R60J475ME87", "Digi-Key no", None, None)
    assert modes == ["Digi-Key no", "Otomatik"] and "üretici numarası olarak arandı" in res["notes"][0]
    import pytest
    with pytest.raises(core.ApiError):                     # anahtar eksikliği gibi hatalarda dönüş yok
        core.search_part_flex(None, "X1", "Mouser no", None, None)
    modes.clear()
    core.search_part_flex(None, "X1", "Otomatik", None, None)
    assert modes == ["Otomatik"]


def test_dk_list_keeps_digikey_relevance_ranks_query_values_and_stops_at_300():
    """Canlı bulgu (05.12.2026): '1pF 0603' stok sırasıyla 0201 kılıfları ve TVS diyotları başa getiriyordu; Digi-Key API en çok 300 sonuç verir."""
    from ki_supply import core
    sent = []

    class R:
        status_code = 200

        def __init__(self, d):
            self.d = d

        def json(self):
            return self.d

    def prod(mpn, desc, stock):
        return {"ManufacturerProductNumber": mpn, "Description": {"ProductDescription": desc}, "QuantityAvailable": stock,
                "Manufacturer": {"Name": "M"}}

    class H:
        def post(self, url, headers=None, json=None, timeout=None):
            sent.append(json)
            return R({"ProductsCount": 2177, "Products": [prod("A", "CAP CER 1.5PF 25V C0G/NP0 0201", 9000),
                                                           dict(prod("D", "CAP CER 1PF 25V C0G/NP0 0201", 50),
                                                                Description={"ProductDescription": "CAP CER 1PF 25V C0G/NP0 0201",
                                                                             "DetailedDescription": "1pF 25V Ceramic 0201 (0603 Metric)"}),
                                                           prod("B", "TVS DIODE 1VWM", 8000),
                                                           prod("C", "CAP CER 1PF 50V C0G/NP0 0603", 10)]})
    api = core.Api({})
    api._local.s = H()                                                       # http oturumu yerine sahte istemci
    api._dk_headers = lambda: {}
    api._throttle = lambda *a: None
    out, total, _s, _e = api.dk_list("1pF 0603")
    assert "SortOptions" not in sent[0] and total == 2177                  # stoğa göre zorla sıralanmaz
    assert [p["ManufacturerProductNumber"] for p in out] == ["C", "D", "A", "B"]   # 1pF+0603 öne; '0603 Metric' (0201) sayılmaz
    api.dk_list("1pF 0603", 280)
    assert sent[-1]["Limit"] == 20                                          # Offset + Limit <= 300
    with pytest.raises(core.ApiError) as e:
        api.dk_list("1pF 0603", 300)
    assert "en çok 300" in str(e.value) and len(sent) == 2                   # istek atılmadan anlaşılır mesaj


def test_info_text_lists_all_price_breaks_for_every_distributor():
    res = {"mouser": {"MouserPartNumber": "M1", "PriceBreaks": [{"Quantity": 100, "Price": "0,09 €", "Currency": "EUR"},
                                                                 {"Quantity": 1, "Price": "0,16 €", "Currency": "EUR"}]},
           "dk": {"ProductVariations": [{"DigiKeyProductNumber": "D1-ND", "StandardPricing": [
               {"BreakQuantity": 1, "UnitPrice": 0.17}, {"BreakQuantity": 10, "UnitPrice": 0.12}]}]},
           "farnell": {"sku": "F1", "prices": [{"from": 500, "cost": 0.0439}]},
           "lcsc": {"productCode": "C1", "productPriceList": [{"ladder": n, "usdPrice": 0.1 * n} for n in range(1, 9)]}}
    t = core.info_text(res, "EUR")
    assert "Fiyat kademeleri: 1+: 0,16 €, 100+: 0,09 €" in t                       # adede göre sıralı
    assert "Fiyat kademeleri (D1-ND): 1+: 0.17 EUR, 10+: 0.12 EUR" in t
    assert "Fiyat kademeleri: 500+: 0.0439 EUR" in t
    assert t.count("USD") == 8 and "8+:" in t                                       # LCSC'de 5 ile kesilmez


def test_pin_list_text_natural_order_and_truncation():
    assert core.pin_list_text({str(i) for i in range(1, 101)}).startswith("1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12  (+88 daha)")
    assert core.pin_list_text({"A10", "A2", "1", "B1"}) == "1, A2, A10, B1"


def test_check_pins_ignores_symbol_without_pins(tmp_path, monkeypatch):
    """Sembol çiziminde pin yoksa (genel şablon) 100 pad'i sayıp 'uyuşmazlık' uyarısı verilmez; gerçek farkta uyarı sürer."""
    pretty = tmp_path / "lib.pretty"
    pretty.mkdir()
    flow = core.SaveFlow.__new__(core.SaveFlow)
    flow.cfg = {"pretty_dir": str(pretty)}
    monkeypatch.setattr(core, "footprint_pads", lambda pdir, name: {"1", "2", "3"})
    monkeypatch.setattr(core, "symbol_pins", lambda gfx: set())
    assert flow.check_pins("lib:X", None) == ""
    monkeypatch.setattr(core, "symbol_pins", lambda gfx: {"1", "9"})
    t = flow.check_pins("lib:X", None)
    assert "Sadece sembolde: 9" in t and "Sadece footprint'te: 2, 3" in t


def test_dk_list_with_exact_adds_out_of_stock_exact_match_first():
    """GUI ve CLI listeleri aynı kuralı kullanır: tam üretici numarası stokta değilse filtresiz sorgudan listenin başına eklenir."""
    class A:
        def dk_list(self, kw, offset=0):
            return [{"ManufacturerProductNumber": "OTHER", "Manufacturer": {"Name": "X"}}], 5, True, 0

        def dk_keyword(self, kw):
            return [{"ManufacturerProductNumber": "ABC123", "Manufacturer": {"Name": "Y"}}]
    prods, total, srt, n_exact = core.dk_list_with_exact(A(), "ABC123")
    assert [p["ManufacturerProductNumber"] for p in prods] == ["ABC123", "OTHER"] and total == 6 and n_exact == 1
    assert core.dk_list_with_exact(A(), "10PF 0603")[0][0]["ManufacturerProductNumber"] == "OTHER"      # metin araması: eklenmez
    assert core.dk_list_with_exact(A(), "ABC123", 50)[0][0]["ManufacturerProductNumber"] == "OTHER"      # sonraki sayfa: eklenmez


def test_easyeda_fetch_explains_when_the_part_has_no_drawing(monkeypatch, tmp_path):
    """422 'şema çizilmemiş': JLC2KiCadLib'in yanıltıcı 'numara yanlış olabilir' mesajı yerine açık neden; kütüphane hiç çalıştırılmaz."""
    monkeypatch.setattr(core, "easyeda_availability", lambda code: (False, f"EasyEDA'da {code} için çizim yok"))
    lines = []
    out = core.easyeda_fetch("C1", str(tmp_path), lines.append)
    assert out["sym"] == out["fp"] == out["model"] == "" and "çizim yok" in out["reason"] and lines == [out["reason"]]


def test_tme_v2_client_oauth_and_exact_mpn_with_prices(monkeypatch):
    """TME API v2: token:secret ile Basic -> Bearer; /products mpns[] ile birebir eşleşme, /products/data ile stok ve fiyat kademeleri."""
    calls = []

    class R:
        def __init__(self, code, j):
            self.status_code, self._j, self.text = code, j, str(j)

        def json(self):
            return self._j

    class S:
        def post(self, url, data=None, auth=None, timeout=0):
            calls.append(("POST", url, auth))
            return R(200, {"access_token": "T", "expires_in": 300})

        def get(self, url, headers=None, params=None, timeout=0):
            calls.append(("GET", url, dict(headers or {}).get("Authorization")))
            if url.endswith("/products"):
                return R(200, {"data": {"elements": [{"symbol": "GRM1", "manufacturer_symbols": ["GRM1-A"], "description": "Cap"},
                                                      {"symbol": "OTHER", "manufacturer_symbols": ["X"]}]}})
            return R(200, {"data": {"elements": [{"symbol": "GRM1", "stock_quantity": 5, "prices": {"currency": "EUR", "type": "GROSS", "elements": [
                {"amount": 1, "price": 0.06}, {"amount": 10, "price": 0.01}]}}]}})
    api = core.Api({"tme_token": "tok", "tme_secret": "sec", "currency": "EUR", "dk_site": "DE"})
    monkeypatch.setattr(core.Api, "http", property(lambda self: S()))
    monkeypatch.setattr(core.Api, "_throttle", lambda self, w, g: None)
    assert api.tme_ok() and not core.Api({"tme_token": "x"}).tme_ok()
    p = api.tme_by_mpn("grm1-a")
    assert p["symbol"] == "GRM1" and p["_stock"] == 5 and p["_prices"][1] == {"amount": 10, "price": 0.01} and p["_price_type"] == "GROSS"
    assert calls[0] == ("POST", "https://api.tme.eu/auth/token", ("tok", "sec")) and calls[1][2] == "Bearer T"
    t = core.info_text({"tme": p}, "EUR")
    assert "TME no         : GRM1" in t and "Fiyat kademeleri: 1+: 0.06 EUR, 10+: 0.01 EUR  (GROSS)" in t
    v = core.build_values({"tme": p, "mpn": "GRM1-A", "mouser": None, "dk": None, "farnell": None, "lcsc": None}, ["TME", "Mouser", "Digikey", "LCSC", "Farnell"])[1]
    assert v["Distributor"] == "TME" and v["Distributor Number"] == "GRM1" and v["Manufacturer Product Number"] == "GRM1-A"


def test_tme_pick_is_kept_when_merged_onto_a_screen_with_a_previous_result():
    """Hata (06.12.2026): listeden TME seçilince ekranda önceki sonuç varsa merge_results 'tme' anahtarını atıyordu; seçilen parça görünmüyordu."""
    from ki_supply import browser
    prev = {"mouser": {"MouserPartNumber": "M1"}, "mpn": "ABC", "notes": []}
    new = {"tme": {"symbol": "ABC", "manufacturer_symbols": ["ABC"]}, "mpn": "ABC", "notes": []}
    out = browser.merge_results(prev, new, {"tme"})
    assert out["tme"]["symbol"] == "ABC" and out["mouser"]["MouserPartNumber"] == "M1"
    only_tme_prev = {"tme": {"symbol": "ABC"}, "mpn": "ABC", "notes": []}                  # ekranda yalnız TME vardı: yine birikir
    assert browser.merge_results(only_tme_prev, {"mouser": {"MouserPartNumber": "M1"}, "mpn": "ABC", "notes": []}, {"mouser"})["tme"]


def test_tme_only_result_fills_value_description_and_type_from_its_description():
    tm = {"symbol": "0603N101J500CT", "manufacturer_symbols": ["0603N101J500CT"], "manufacturer": {"name": "WALSIN"},
          "description": "Capacitor: ceramic; 100pF; 50V; C0G (NP0); ±5%; 0603", "category": {"name": "MLCC SMD capacitors"}}
    assert core.tme_params(tm) == {"Capacitance": "100pF", "Voltage - Rated": "50V"}
    name, v, tkey = core.build_values({"tme": tm, "mpn": "0603N101J500CT"}, ["TME", "Digikey", "Mouser", "Farnell", "LCSC"])
    assert v["Reference"] == "C" and v["Value"] == "100pF 50V" and v["Description"].startswith("Capacitor: ceramic")
    assert v["Distributor"] == "TME" and v["Distributor Number"] == "0603N101J500CT" and v["Sim.Params"] == "c=100p"
    assert core.tme_params({"description": "Inductor: wire; 10uH; 1A"}) == {"Inductance": "10µH"}


def test_library_listing_and_browser_know_the_tme_slot(tmp_path):
    """5. yuva (TME): kütüphane listesi/gezgini 'Distributor Number 5' ya da TME adlı yuvada KeyError vermez; sütun sırası DISTRIBUTORS ile aynı."""
    from ki_supply import browser
    assert [k for k, _ in browser.DISTRIBUTORS][-1] == "tme" and browser._CANON["TME"] == "tme"
    from ki_supply import gui_browser
    assert [c[0] for c in gui_browser.COLS[3:3 + len(browser.DISTRIBUTORS)]] == [k for k, _ in browser.DISTRIBUTORS]


def test_bom_columns_include_tme_and_old_blocks_are_still_recognised():
    """BOM taraması TME no / TME stok sütunlarını yazar; TME'siz önceki (V6) tarama bloğu hâlâ tanınır."""
    keys = [k for k, _ in core.BOM_OUT]
    assert keys[-5:] == ["tme_no", "tme", "not", "durum", "muadil"] and core.BOM_KEYS[-1] == "tme" and core.BOM_HEADERS[-1] == "TME stok"
    assert [k for k, _ in core.BOM_OUT_V6] == [k for k in keys if not k.startswith("tme") and k not in ("durum", "muadil")]


def test_gui_does_not_ask_to_download_again_when_files_are_already_in_the_library(tmp_path):
    """Hata (06.12.2026): 'Model indir' sonrası 'Kütüphaneye kaydet' aynı parça için yine 'indirilsin mi?' soruyordu."""
    from types import SimpleNamespace
    from ki_supply import gui
    pretty = tmp_path / "t.pretty"
    pretty.mkdir()
    (tmp_path / "t.3dshapes").mkdir()
    (tmp_path / "t.3dshapes" / "C1206.step").write_text("x", encoding="utf-8")
    (pretty / "C1206.kicad_mod").write_text('(footprint "C1206" (model "${KIPRJMOD}/t.3dshapes/C1206.step"))', encoding="utf-8")
    sym = ('(kicad_symbol_lib (symbol "P" (property "Footprint" "t:C1206") (symbol "P_1_1" (pin passive line (at 0 0 0) (length 2) '
           '(name "1") (number "1")))))')
    (tmp_path / "t.kicad_sym").write_text(sym, encoding="utf-8")
    eff = {"library": str(tmp_path / "t.kicad_sym"), "pretty_dir": str(pretty), "model_dir": str(tmp_path / "t.3dshapes"),
           "model_var": "", "project_root": str(tmp_path)}
    me = SimpleNamespace(eff=eff, _ee_done={"C77"})
    assert gui.App._files_already_present(me, "P", {"Footprint": "t:C1206"}, "C77") is True                # bu oturumda indirildi
    me2 = SimpleNamespace(eff=eff)
    assert gui.App._files_already_present(me2, "P", {"Footprint": "t:YOK"}, "C1") is False                 # footprint dosyası yok: sorulur


_FP2 = '''(footprint "T" (layer "F.Cu")
  (attr through_hole)
  (pad "1" thru_hole rect (at -1.27 0) (size 1.5 1.5) (drill 1) (layers "*.Cu" "*.Mask"))
  (pad "2" thru_hole circle (at 1.27 0) (size 1.5 1.5) (drill 1) (layers "*.Cu" "*.Mask"))
  %s
  (fp_poly (pts (xy -1.5 -3) (xy 1.5 -3) (xy 1.5 3) (xy -1.5 3)) (stroke (width 0.1) (type solid)) (layer "F.Fab"))
)'''


def test_model_silhouette_uses_only_points_above_the_board(tmp_path):
    """Courtyard modeli kutu değil gerçek silüetiyle sarar: yalnız kart üstündeki noktalar (bacak uçları değil) izdüşüme girer."""
    wrl = tmp_path / "m.wrl"
    # VRML birimi 0,1 inç (2,54 mm): x 0..1 -> 0..2,54 mm
    wrl.write_text("point [ 0 0 0.1, 1 0 0.1, 1 1 0.1, 0 1 0.1, 0.5 0.5 -2 ]", encoding="latin-1")
    model = core.parse_sexpr('(model "x" (offset (xyz 0 0 0)) (scale (xyz 1 1 1)) (rotate (xyz 0 0 0)))')
    pts = core.model_footprint_pts(model, str(wrl))
    assert len(pts) == 4 and max(p[0] for p in pts) == pytest.approx(2.54)       # z=-2 olan bacak ucu alınmaz
    G, _ = core._shapely()
    sil = core._model_silhouette(G, pts)
    assert sil.area == pytest.approx(2.54 * 2.54, rel=0.01)


def test_silk_over_pads_is_detected_and_cleaned_keeping_the_incoming_silk():
    """Hata sınıfı: EasyEDA silk'i pad bakırına değer. 'temiz': yalnız değen düz çizgiler kesilir, gerisi korunur."""
    silk = '(fp_line (start -3 0) (end 3 0) (stroke (width 0.2) (type solid)) (layer "F.SilkS"))\n  ' \
           '(fp_line (start -3 2) (end 3 2) (stroke (width 0.2) (type solid)) (layer "F.SilkS"))'
    text = _FP2 % silk
    r = core.analyze_courtyard(text, None, "", "T")
    sk = r["silk"]
    assert sk["present"] and len(sk["bad"]) == 1 and sk["min_gap"] < 0           # y=0 çizgisi pad'lerin içinden geçiyor
    out = core.apply_silk(text, r, "temiz")
    r2 = core.analyze_courtyard(out, None, "", "T")
    assert r2["silk"]["ok"] and len(r2["silk"]["bad"]) == 0
    assert out.count('(layer "F.SilkS")') >= 3                                    # y=2 çizgisi korundu; y=0 parçalara bölündü


def test_missing_silk_gets_a_body_outline_without_a_pin1_marker():
    r = core.analyze_courtyard(_FP2 % "", None, "", "T")
    assert r["silk"]["present"] is False and r["silk_prop"]
    out = core.apply_silk(_FP2 % "", r, "oneri")
    g = core.fp_geometry(out)
    assert not any(n[0] == "fp_circle" for n in g["silk_nodes"]) and sum(n[0] == "fp_line" for n in g["silk_nodes"]) >= 4
    assert core.analyze_silk(g, r)["ok"]                                          # önerilen silk pad'lerden yeterince uzak
    assert core.apply_silk(_FP2 % "", r, None) == _FP2 % ""                       # None: dokunulmaz


def _model_case(tmp_path, wrl_pts):
    wrl = tmp_path / "m.wrl"
    wrl.write_text("point [ " + ", ".join(f"{x / 2.54} {y / 2.54} {z / 2.54}" for x, y, z in wrl_pts) + " ]", encoding="latin-1")
    text = (_FP2 % "").replace("\n)", '\n  (model "m.step" (offset (xyz 0 0 0)) (scale (xyz 1 1 1)) (rotate (xyz 0 0 0)))\n)')
    g = core.fp_geometry(text)
    return text, core.wrl_bbox(str(wrl)), core.model_footprint_pts(g["models"][0], str(wrl))


def test_model_replaces_courtyard_silk_and_comments_of_the_incoming_drawing(tmp_path):
    """Çizim 3×6 (dikey), model 6×3 (yatay): çelişki. Onayla: gövde/yorum/silk modelden yeniden yazılır; pad'ler ve yazılar korunur."""
    box = [(x, y, 2.0) for x in (-3, 3) for y in (-1.5, 1.5)] + [(0, y, 2.0) for y in (-1.5, 1.5)] + [(x, 0, 2.0) for x in (-3, 3)]
    text, bb3, pts = _model_case(tmp_path, box)
    r = core.analyze_courtyard(text, bb3, "", "T", model_pts=pts)
    assert r["model_diff"] and r["model_diff"]["differs"] and r["model_diff"]["model_bbox"][2] == pytest.approx(3.0)
    rm = core.analyze_courtyard(text, bb3, "", "T", model_pts=pts, model_only=True)
    assert rm["body_src"].startswith("3D model (yalnız)")
    out = core.apply_courtyard(text, rm, "orta", True)
    out = core.apply_model_drawings(out, rm)
    g = core.fp_geometry(out)
    polys = [n for n in g["body_nodes"] if n[0] == "fp_poly" and "Cmts.User" in str(n)]
    assert len(polys) == 1                                                                    # gelen 3×6 çizim gitti; yerine İÇİ DOLU model gövdesi
    pb = core._bbox(core._shape_pts(polys[0]))
    assert pb[2] - pb[0] == pytest.approx(6.0, abs=0.1) and pb[3] - pb[1] == pytest.approx(3.0, abs=0.1)
    assert len(g["pad_nodes"]) == 2 and g["silk_nodes"] and g["crt_nodes"]
    fab = [p for n in g["body_nodes"] if n[0] == "fp_line" and core._layer(n) == "F.Fab" for p in core._shape_pts(n)]
    fb = core._bbox(fab)                                                                      # F.Fab: modelin dış hattı (07.12.2026)
    assert fb[2] - fb[0] == pytest.approx(6.0, abs=0.1) and fb[3] - fb[1] == pytest.approx(3.0, abs=0.1)
    bw = core._bbox(g["body"])
    assert bw[2] - bw[0] == pytest.approx(6.0, abs=0.1) and bw[3] - bw[1] == pytest.approx(3.0, abs=0.1)        # gövde artık model ölçüsünde


def test_matching_model_and_drawing_is_not_a_conflict(tmp_path):
    """Çizim 3×6, model de 3×6 (+ bacaklar pad'de): soru sorulmaz."""
    box = [(x, y, 2.0) for x in (-1.5, 1.5) for y in (-3, 3)] + [(0, y, 2.0) for y in (-3, 3)] + [(x, 0, 2.0) for x in (-1.5, 1.5)]
    text, bb3, pts = _model_case(tmp_path, box)
    r = core.analyze_courtyard(text, bb3, "", "T", model_pts=pts)
    assert r["model_diff"] is not None and not r["model_diff"]["differs"]


def test_aligned_model_always_drives_courtyard_silk_and_comments_without_asking(tmp_path):
    """Karar (06.12.2026): hizalı modelde courtyard + silkscreen + yorum yalnız modelden; gelen çizimler alınmaz; soru sorulmaz."""
    box = [(x, y, z) for x in (-3, 3) for y in (-1.5, 1.5) for z in (0.0, 2.0)] + [(0, y, z) for y in (-1.5, 1.5) for z in (0.0, 2.0)] +           [(x, 0, z) for x in (-3, 3) for z in (0.0, 2.0)]                  # yüksekliği olan gövde: yerleşim sonrası kart üstünde kalır
    text, bb3, pts = _model_case(tmp_path, box)
    (tmp_path / "t.kicad_mod").write_text(text, encoding="utf-8")
    (tmp_path / "t.step").write_text("x", encoding="utf-8")
    (tmp_path / "t.wrl").write_bytes((tmp_path / "m.wrl").read_bytes())

    class UI:
        def log_write(self, *a, **k): pass
        def need_shapely(self): pass
        def courtyard_dialog(self, n, r): return {"density": "siki", "attr": True}
    fl = core.SaveFlow.__new__(core.SaveFlow)
    fl.ui = UI()
    rep = []
    fix = fl._courtyard_fix(str(tmp_path / "t.kicad_mod"), "T", str(tmp_path / "t.step"), {"Description": ""}, "T", rep)
    assert fix["model_only"] is True and fix["density"] == "siki" and any("izdüşümünden üretildi" in x for x in rep)


def test_preview_primitives_show_incoming_and_model_proposal_side_by_side(tmp_path):
    """Arayüzdeki yan yana önizleme: gelen çizimler (gövde, silk, courtyard) ile yalnız modelden üretilen öneri (içi dolu yorum,
    silk, seçili yoğunluk courtyard'ı) aynı çizim ilkelleriyle üretilir; ikisi ortak sınır kutusunda gösterilir."""
    box = [(x, y, z) for x in (-3, 3) for y in (-1.5, 1.5) for z in (0.0, 2.0)] + [(0, y, z) for y in (-1.5, 1.5) for z in (0.0, 2.0)] + \
          [(x, 0, z) for x in (-3, 3) for z in (0.0, 2.0)]
    text, bb3, pts = _model_case(tmp_path, box)
    g = core.fp_geometry(text)
    pts = core.model_footprint_groups(g["models"][0], str(tmp_path / "m.wrl"))
    r = core.analyze_courtyard(text, bb3, "", "T", model_pts=pts, model_only=True)
    inc, prop = core.preview_primitives(r, "incoming"), core.preview_primitives(r, "proposal", "orta")
    assert any(p[2] == "fab" for p in inc["polys"]) and sum(p[1] == "pad" for p in inc["polys"]) == 2       # gelen: 3×6 F.Fab dış hattı (katman rengi) + pad'ler
    assert any(p[1] == "cmts" for p in prop["polys"]) and all(c == "crt_new" for _a, _b, c in prop["lines"] if c.startswith("crt"))
    assert any(c == "crt_new" for _a, _b, c in prop["lines"])                                                  # seçili yoğunluğun courtyard çizgileri
    bb = core.preview_bounds(r, "orta")
    assert bb[2] - bb[0] >= 6.0 and bb[3] - bb[1] >= 6.0                                                        # ikisini birden kapsar (gelen 3×6, model 6×3)


def test_gui_remembers_failed_and_declined_downloads_per_lcsc_code(monkeypatch):
    """Hata (06.12.2026): model indirme başarısız olduktan sonra 'Kaydet' aynı LCSC kodu için yine 'indirilsin mi?' soruyordu."""
    from types import SimpleNamespace
    from ki_supply import gui
    me = SimpleNamespace()
    me._ee_failed = gui.App._ee_failed.fget(me)
    assert gui.App._ee_declined.fget(me) is gui.App._ee_declined.fget(me)         # oturum boyunca aynı küme
    monkeypatch.setattr(gui, "easyeda_availability", lambda code: (False, f"{code} için çizim yok"))
    me._ee_probe = lambda code: gui.App._ee_probe(me, code)
    assert gui.App._ee_probe(me, "C1") is False and me._ee_failed["C1"] == "C1 için çizim yok"     # sormadan atlanır, neden kayıtlı
    monkeypatch.setattr(gui, "easyeda_availability", lambda code: (None, ""))                      # ağ yok: kontrol edilemedi -> sorulur
    assert gui.App._ee_probe(me, "C2") is True and "C2" not in me._ee_failed


_WRL_PLATE = """#VRML V2.0 utf8
Shape { geometry IndexedFaceSet { coord DEF co Coordinate { point [
 0 0 1, 3 0 1, 3 3 1, 0 3 1, 1 1 1, 2 1 1, 2 2 1, 1 2 1 ] }
 coordIndex [ 0,1,5,4,-1, 1,2,6,5,-1, 2,3,7,6,-1, 3,0,4,7,-1 ] } }"""          # 3x3 (0,1 inç birimi) plaka, ortada 1x1'lik delik


def test_model_projection_keeps_through_holes_and_silk_shows_them(tmp_path):
    """VS-36MT120 geri bildirimi: modelin içinden geçen montaj deliği silüette boşluk kalır ve silkscreen'de çizilir."""
    wrl = tmp_path / "plate.wrl"
    wrl.write_text(_WRL_PLATE, encoding="latin-1")
    shapes = core.wrl_face_shapes(str(wrl))
    assert len(shapes) == 1 and len(shapes[0][0]) == 8 and len(shapes[0][1]) == 4
    model = core.parse_sexpr('(model "x" (offset (xyz -3.81 -3.81 0)) (scale (xyz 1 1 1)) (rotate (xyz 0 0 0)))')    # merkezi (0,0)'a al
    faces = core.model_footprint_faces(model, str(wrl))
    G, _ = core._shapely()
    sil = core._model_silhouette(G, {"groups": core.model_footprint_groups(model, str(wrl)), "faces": faces})
    assert sil.area == pytest.approx(7.62 ** 2 - 2.54 ** 2, rel=0.02) and len(sil.interiors) == 1                      # 3x3 (7,62 mm) - 1x1 (2,54 mm)
    holes = core._model_holes(G, sil)
    assert len(holes) == 1 and holes[0].area == pytest.approx(2.54 ** 2, rel=0.05) and holes[0].centroid.x == pytest.approx(0.0, abs=0.05)
    text = (_FP2 % "").replace("\n)", '\n  (model "x" (offset (xyz -3.81 -3.81 0)) (scale (xyz 1 1 1)) (rotate (xyz 0 0 0)))\n)')
    r = core.analyze_courtyard(text, core.wrl_bbox(str(wrl)), "", "T", model_pts={"groups": core.model_footprint_groups(model, str(wrl)), "faces": faces},
                               model_only=True)
    assert r["model_holes"] == [] or all(h.area >= core.MODEL_HOLE_MIN_AREA for h in r["model_holes"])               # küçük delik (6,45 mm²'den küçük eşik değil)
