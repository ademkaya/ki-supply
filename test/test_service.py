import re

import pytest

from ki_supply import core, service
from conftest import fake_lcsc_result


@pytest.fixture
def fake(env, monkeypatch):
    monkeypatch.setattr(service, "_search", lambda cfg, mpn, d=None: fake_lcsc_result())
    return env


def test_preview_does_not_write(fake):
    out = service.preview_add(fake, "C25804")
    assert out["will_write"] and out["action"] == "yeni"
    import os
    assert not os.path.exists(fake["library"])


def test_add_part_needs_confirm(fake):
    with pytest.raises(service.ServiceError):
        service.add_part(fake, "C25804")
    with pytest.raises(service.ServiceError):
        service.add_part(fake, "C25804", confirm=False)
    import os
    assert not os.path.exists(fake["library"])


def test_add_part_writes_and_backs_up(fake):
    first = service.add_part(fake, "C25804", confirm=True)
    assert first["action"] == "yeni" and first["backups"] == []
    # aynı parça yeniden: sembol çakışması, varsayılan 'Atla' -> yazılmaz
    with pytest.raises(service.ServiceError):
        service.add_part(fake, "C25804", confirm=True)
    names = core.library_symbol_names(fake["library"])
    assert len(names) == 1


def test_second_part_gets_backup(fake, monkeypatch):
    service.add_part(fake, "C25804", confirm=True)
    res2 = fake_lcsc_result()
    res2["lcsc"] = dict(res2["lcsc"], productCode="C99999", productModel="0603WAF2002T5E")
    res2["mpn"] = "0603WAF2002T5E"
    monkeypatch.setattr(service, "_search", lambda cfg, mpn, d=None: res2)
    out = service.add_part(fake, "C99999", confirm=True)
    assert out["backups"] and out["backups"][0].endswith(".bak")
    assert len(core.library_symbol_names(fake["library"])) == 2


def test_library_restricted(fake, tmp_path):
    with pytest.raises(service.ServiceError):
        service.resolve_library(fake, "/etc/passwd")
    with pytest.raises(service.ServiceError):
        service.resolve_library(fake, str(tmp_path / "other" / "x.kicad_sym"))
    assert service.resolve_library(fake, "yeni").endswith("yeni.kicad_sym")


def test_list_libraries(fake):
    out = service.list_libraries(fake)
    assert out["symbol_library"] == fake["library"]


def test_get_part_fields(fake):
    out = service.get_part(fake, "C25804")
    assert out["fields"]["Reference"] == "R"
    assert "LCSC" in out["found_in"]


def test_read_symbol_lists_all_25_and_missing(fake):
    service.add_part(fake, "C25804", confirm=True)
    out = service.read_symbol(fake, "C25804")          # distribütör numarasıyla bulunur
    assert list(out["fields"]) == core.FIELD_NAMES and len(out["fields"]) == 25
    assert out["missing_distributors"] == ["Mouser", "Digikey", "Farnell"]
    assert "Footprint" in out["empty_fields"]
    assert service.read_symbol(fake, "0603WAF1002T5E")["symbol"] == out["symbol"]
    with pytest.raises(service.ServiceError):
        service.read_symbol(fake, "YOK-123")


def test_fill_distributors_preview_then_write(fake, monkeypatch):
    service.add_part(fake, "C25804", confirm=True)
    fake["mouser_key"] = "x"
    monkeypatch.setattr(core, "find_at", lambda api, d, mpn: (f"{d}-NO", mpn, 100, "UNI-ROYAL"))
    before = open(fake["library"], encoding="utf-8").read()
    prev = service.fill_distributors(fake, "C25804")
    assert prev["written"] is False and prev["added"]
    assert open(fake["library"], encoding="utf-8").read() == before      # önizleme yazmaz
    done = service.fill_distributors(fake, "C25804", confirm=True)
    assert done["written"] and done["backup"].endswith(".bak")
    out = service.read_symbol(fake, "C25804")
    assert out["missing_distributors"] == []
    assert out["fields"]["Distributor Number 3"] == "C25804"             # dolu alan değişmedi


def test_fill_distributors_needs_keys(fake):
    service.add_part(fake, "C25804", confirm=True)
    fake["lcsc_enabled"] = False
    with pytest.raises(service.ServiceError):
        service.fill_distributors(fake, "C25804")


def test_add_parts_preview_then_write_and_skip_errors(fake, monkeypatch):
    def search(cfg, mpn, d=None):
        if mpn == "YOK":
            raise service.ServiceError(f"'{mpn}' hiçbir distribütörde bulunamadı.")
        res = fake_lcsc_result()
        res["lcsc"] = dict(res["lcsc"], productCode=mpn, productModel=mpn + "-M")
        res["mpn"] = mpn + "-M"
        return res
    monkeypatch.setattr(service, "_search", search)
    prev = service.add_parts(fake, ["C1", "YOK", "C2", "C1"])        # tekrar eden elenir
    assert [r["status"] for r in prev["results"]] == ["yazılabilir", "atlandı", "yazılabilir"]
    import os
    assert not os.path.exists(fake["library"])                       # önizleme yazmaz
    done = service.add_parts(fake, ["C1", "YOK", "C2"], confirm=True)
    assert done["summary"] == {"eklendi": 2, "atlandı": 1}
    assert len(core.library_symbol_names(fake["library"])) == 2


def test_add_parts_limits(fake):
    with pytest.raises(service.ServiceError):
        service.add_parts(fake, [])
    with pytest.raises(service.ServiceError):
        service.add_parts(fake, [f"C{i}" for i in range(service.MAX_BATCH + 1)])


def test_find_in_library(fake):
    service.add_part(fake, "C25804", confirm=True)
    out = service.find_in_library(fake, "0603waf1002")                 # büyük/küçük harf fark etmez
    assert out["total_matches"] == 1 and out["shown"][0]["mpn"] == "0603WAF1002T5E"
    assert service.find_in_library(fake, "resistor")["total_matches"] == 1
    assert service.find_in_library(fake, "yok-yok")["shown"] == []
    with pytest.raises(service.ServiceError):
        service.find_in_library(fake, "  ")


def test_scan_bom_gating_and_chunking(env, tmp_path, monkeypatch):
    import openpyxl, os
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["MPN"])
    for i in range(5):
        ws.append([f"PART{i}"])
    f = tmp_path / "bom.xlsx"
    wb.save(f)

    class StubApi:
        def mouser_ok(self): return True
        def dk_ok(self): return False
        def farnell_ok(self): return False
        def lcsc_ok(self): return False
    seen = []
    monkeypatch.setattr(service, "_api", lambda cfg: StubApi())
    monkeypatch.setattr(core, "_scan_rows", lambda api, tbl, rows, *a, **k: seen.append([r[0] for r in rows]))
    before = f.read_bytes()
    prev = service.scan_bom(env, str(f), "A", max_rows=2)                # confirm yok: dosyaya dokunmaz
    assert prev["rows_found"] == 5 and f.read_bytes() == before and not os.path.exists(str(f) + ".bak")
    out = service.scan_bom(env, str(f), "A", max_rows=2, confirm=True)
    assert seen == [[2, 3]] and out["next"].endswith("first_row=4 ile tekrar çağır.")
    stock = f.with_name(f.stem + "_stock" + f.suffix)
    assert out["output"] == str(stock) and stock.exists() and f.read_bytes() == before      # özgün BOM değişmez
    assert not os.path.exists(str(f) + ".bak") and not os.path.exists(str(stock) + ".bak")
    service.scan_bom(env, str(f), "A", first_row=4, max_rows=2, confirm=True)
    assert seen[1] == [4, 5]
    other = tmp_path / "sonuc.xlsx"
    assert service.scan_bom(env, str(f), "A", max_rows=2, confirm=True, output=str(other))["output"] == str(other) and other.exists()
    with pytest.raises(service.ServiceError):
        service.scan_bom(env, str(f), "A", confirm=True, output=str(f))                  # özgünün üstüne yazılmaz
    with pytest.raises(service.ServiceError):
        service.scan_bom(env, str(f), "A", distributor="yok")
    for bad in ("/etc/passwd", str(tmp_path / "yok.xlsx")):
        with pytest.raises(service.ServiceError):
            service.scan_bom(env, bad, "A")
    with pytest.raises(service.ServiceError):
        service.scan_bom(env, str(f), "")                                # sütun verilmedi


def test_add_parts_makes_one_backup(fake, monkeypatch):
    def search(cfg, mpn, d=None):
        res = fake_lcsc_result()
        res["lcsc"] = dict(res["lcsc"], productCode=mpn, productModel=mpn + "-M")
        res["mpn"] = mpn + "-M"
        return res
    monkeypatch.setattr(service, "_search", search)
    first = service.add_parts(fake, ["C1"], confirm=True)
    assert "backup_all" not in first                                  # kütüphane yoktu: yedek yok
    out = service.add_parts(fake, ["C2", "C3"], confirm=True)
    import os, re
    assert out["backup_all"].endswith(".kicad_sym.bak") and os.path.exists(out["backup_all"])
    assert len(core.library_symbol_names(out["backup_all"])) == 1


def _bom(tmp_path, rows, header=True, sheet="BOM"):
    import openpyxl
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Kapak"
    ws.append(["bu sayfa BOM değil"])
    ws2 = wb.create_sheet(sheet)
    if header:
        ws2.append(["Ref", "Adet", "MPN"])
    for r in rows:
        ws2.append(r)
    f = tmp_path / "Proje A.xlsx"
    wb.save(f)
    return f


@pytest.fixture
def bom_search(fake, monkeypatch):
    def search(cfg, mpn, d=None):
        res = fake_lcsc_result()
        res["lcsc"] = dict(res["lcsc"], productCode="C" + mpn[-3:], productModel=mpn)
        res["mpn"] = mpn
        return res
    monkeypatch.setattr(service, "_search", search)
    return fake


def test_add_from_bom_preview_dedup_and_defaults(bom_search, tmp_path):
    import os
    f = _bom(tmp_path, [["R1", 1, "PART001"], ["R2", 1, "PART002"], ["R3", 1, "PART001"], ["R4", 1, "toplam"], ["R5", 1, None]])
    prev = service.add_from_bom(bom_search, str(f), mpn_column="C", sheet="BOM")
    assert prev["unique_parts"] == 2 and prev["skipped_rows"] == 2          # mükerrer + parça gibi olmayan
    assert prev["library"].endswith("Proje A.kicad_sym")                    # adı BOM'dan türetildi
    assert "Kapak" in prev["sheets"] and not os.path.exists(prev["library"])  # önizleme yazmaz
    with pytest.raises(service.ServiceError):
        service.add_from_bom(bom_search, str(f), mpn_column="C", sheet="YOK")
    with pytest.raises(service.ServiceError):
        service.add_from_bom(bom_search, str(f), mpn_column="")


def test_add_from_bom_writes_chunks_report_and_resume(bom_search, tmp_path):
    import os
    f = _bom(tmp_path, [["R", 1, f"PART{i:03d}"] for i in range(1, 6)])
    out = service.add_from_bom(bom_search, str(f), mpn_column="C", sheet="BOM", library="deneme", max_rows=3, confirm=True)
    assert out["summary"] == {"eklendi": 3} and out["next"].endswith("first_row=5 ile aynı çağrıyı tekrarla.")
    assert os.path.exists(out["report_file"]) and "backup_all" not in out   # ilk yazım: eski dosya yoktu
    out2 = service.add_from_bom(bom_search, str(f), mpn_column="C", sheet="BOM", library="deneme", first_row=5,
                                max_rows=3, confirm=True)
    assert out2["summary"] == {"eklendi": 2} and os.path.exists(out2["backup_all"])
    assert len(core.library_symbol_names(out2["library"])) == 5


def test_add_from_bom_duplicate_policy_and_easyeda_flag(bom_search, tmp_path, monkeypatch):
    f = _bom(tmp_path, [["R", 1, "PART001"]])
    kw = dict(mpn_column="C", sheet="BOM", library="dup", confirm=True)
    service.add_from_bom(bom_search, str(f), **kw)
    assert service.add_from_bom(bom_search, str(f), **kw)["summary"] == {"atlandı": 1}       # varsayılan: atla
    out = service.add_from_bom(bom_search, str(f), on_duplicate="overwrite", **kw)
    assert out["summary"] == {"eklendi": 1}
    calls = []
    monkeypatch.setattr(service, "_download_easyeda", lambda lcsc, ui: calls.append(lcsc) or (None, None))
    bom_search["easyeda_enabled"] = True
    g = _bom(tmp_path, [["R", 1, "PART009"]])
    service.add_from_bom(bom_search, str(g), mpn_column="C", sheet="BOM", library="hizli", easyeda=False, confirm=True)
    assert calls == []                                                   # hızlı mod: EasyEDA yok
    service.add_from_bom(bom_search, str(g), mpn_column="C", sheet="BOM", library="yavas", easyeda=True, confirm=True)
    assert calls == ["C009"]


def test_add_from_bom_header_off_and_second_column(bom_search, tmp_path):
    import openpyxl
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["", "C555"])            # üretici no boş: ikinci sütundaki distribütör numarası kullanılır
    ws.append(["PART777", ""])
    f = tmp_path / "x.csv.xlsx"
    wb.save(f)
    prev = service.add_from_bom(bom_search, str(f), mpn_column="A", number_column="B", header=False)
    assert [s["part"] for s in prev["sample"]] == ["C555", "PART777"]


def test_remove_symbol_preview_confirm_and_backup(fake, monkeypatch):
    def search(cfg, mpn, d=None):
        res = fake_lcsc_result()
        res["lcsc"] = dict(res["lcsc"], productCode="C" + mpn[-3:], productModel=mpn)
        res["mpn"] = mpn
        return res
    monkeypatch.setattr(service, "_search", search)
    service.add_parts(fake, ["PART001", "PART002"], confirm=True)
    names = core.library_symbol_names(fake["library"])
    assert len(names) == 2
    before = open(fake["library"], encoding="utf-8").read()
    prev = service.remove_symbol(fake, "PART001")
    assert prev["removed"] is False and open(fake["library"], encoding="utf-8").read() == before
    done = service.remove_symbol(fake, "PART001", confirm=True)
    assert done["removed"] and done["backup"]
    left = core.library_symbol_names(fake["library"])
    assert len(left) == 1 and done["symbol"] not in left
    assert core.library_symbol_names(done["backup"]) == names                 # yedekte ikisi de var
    core.parse_sexpr(open(fake["library"], encoding="utf-8").read())          # dosya hâlâ geçerli
    service.remove_symbol(fake, "PART002", confirm=True)                       # sonuncuyu da silebilir
    assert core.library_symbol_names(fake["library"]) == set()
    with pytest.raises(service.ServiceError):
        service.remove_symbol(fake, "PART001", confirm=True)                   # artık yok
    with pytest.raises(service.ServiceError):
        service.remove_symbol(fake, "x", library="/etc/passwd")


FP_TEXT = ('(footprint "TESTFP"\n\t(version 20240108)\n\t(layer "F.Cu")\n'
           '\t(pad "1" smd rect (at -0.8 0) (size 0.9 0.9) (layers "F.Cu" "F.Paste" "F.Mask"))\n'
           '\t(pad "2" smd rect (at 0.8 0) (size 0.9 0.9) (layers "F.Cu" "F.Paste" "F.Mask"))\n)\n')


def test_resolve_footprint_library_rules(fake, tmp_path):
    base = tmp_path                                            # ayardaki udmu.pretty ile aynı üst klasör
    assert service.resolve_footprint_library(fake, "") == fake["pretty_dir"]
    assert service.resolve_footprint_library(fake, "projem") == str(base / "projem.pretty")
    assert service.resolve_footprint_library(fake, "projem.pretty") == str(base / "projem.pretty")
    assert service.resolve_footprint_library(fake, str(base / "baska.pretty")) == str(base / "baska.pretty")
    for bad in ("/etc/x.pretty", str(tmp_path / "alt" / "x.pretty"), ".gizli", "../disari"):
        with pytest.raises(service.ServiceError):
            service.resolve_footprint_library(fake, bad)


def test_list_libraries_shows_other_pretty(fake, tmp_path):
    (tmp_path / "ikinci.pretty").mkdir()
    assert service.list_libraries(fake)["other_footprint_libraries_same_parent"] == ["ikinci.pretty"]


def test_footprint_goes_to_requested_pretty_and_symbol_points_to_it(fake, tmp_path, monkeypatch):
    import os
    dl = tmp_path / "dl"
    dl.mkdir()
    (dl / "TESTFP.kicad_mod").write_text(FP_TEXT, encoding="utf-8")
    ee = {"sym": "", "fp": str(dl / "TESTFP.kicad_mod"), "fp_name": "TESTFP", "model": "", "gfx": None}
    monkeypatch.setattr(service, "_download_easyeda", lambda lcsc, ui: (ee, None))
    fake["easyeda_enabled"] = True
    prev = service.preview_add(fake, "C25804", library="sym2", footprint_library="projem")
    assert prev["footprint"] == "projem:TESTFP" and prev["footprint_library"].endswith("projem.pretty")
    assert not os.path.exists(tmp_path / "projem.pretty")                # önizleme klasör oluşturmaz
    out = service.add_part(fake, "C25804", library="sym2", confirm=True, footprint_library="projem")
    assert (tmp_path / "projem.pretty" / "TESTFP.kicad_mod").exists()    # yeni klasör, footprint oraya yazıldı
    assert not (tmp_path / "udmu.pretty" / "TESTFP.kicad_mod").exists()  # ayardaki klasöre yazılmadı
    sym = service.read_symbol(fake, "C25804", library="sym2")
    assert sym["fields"]["Footprint"] == "projem:TESTFP"
    assert out["footprint_library"].endswith("projem.pretty")


def test_list_footprints(fake, tmp_path):
    (tmp_path / "udmu.pretty" / "R_0603.kicad_mod").write_text(FP_TEXT, encoding="utf-8")
    (tmp_path / "udmu.pretty" / "C_0805.kicad_mod").write_text(FP_TEXT, encoding="utf-8")
    out = service.list_footprints(fake)
    assert out["total"] == 2 and out["nickname"] == "udmu"
    assert service.list_footprints(fake, query="0603")["shown"] == ["R_0603"]
    with pytest.raises(service.ServiceError):
        service.list_footprints(fake, footprint_library="yok")                # henüz yok
    with pytest.raises(service.ServiceError):
        service.list_footprints(fake, footprint_library="/etc/x.pretty")


def test_update_symbol_field(fake, monkeypatch):
    service.add_part(fake, "C25804", confirm=True)
    before = open(fake["library"], encoding="utf-8").read()
    prev = service.update_symbol_field(fake, "C25804", "Footprint", "udmu:R_0603_1608Metric")
    assert prev["written"] is False and prev["old"] == "" and open(fake["library"], encoding="utf-8").read() == before
    done = service.update_symbol_field(fake, "C25804", "Footprint", "udmu:R_0603_1608Metric", confirm=True)
    assert done["written"] and done["backup"] and core.library_symbol_names(done["backup"])
    assert service.read_symbol(fake, "C25804")["fields"]["Footprint"] == "udmu:R_0603_1608Metric"
    assert service.update_symbol_field(fake, "C25804", "Footprint", "udmu:R_0603_1608Metric")["written"] is False
    with pytest.raises(service.ServiceError):
        service.update_symbol_field(fake, "C25804", "", "x")
    with pytest.raises(service.ServiceError):
        service.update_symbol_field(fake, "C25804", "Value", "x" * 600)
    service.update_symbol_field(fake, "C25804", "Description", 'tırnaklı "metin"\nikinci satır', confirm=True)
    core.parse_sexpr(open(fake["library"], encoding="utf-8").read())          # dosya hâlâ geçerli
    assert service.read_symbol(fake, "C25804")["fields"]["Description"] == 'tırnaklı "metin" ikinci satır'


def test_wrong_distributor_hint_falls_back_to_auto_search(env, monkeypatch):
    class StubApi:
        pass
    monkeypatch.setattr(service, "_api", lambda cfg: StubApi())
    modes = []

    def fake_search(api, q, mode, choose, status, **kw):
        modes.append(mode)
        if mode == "Digi-Key no":
            raise core.ApiError(f"Digi-Key'de '{q}' bulunamadı.")
        return fake_lcsc_result()
    monkeypatch.setattr(core, "search_part", fake_search)
    res = service._search(env, "GRM155R60J475ME87", "digikey")        # üretici numarası, yanlışlıkla digikey denmiş
    assert modes == ["Digi-Key no", "Otomatik"]
    assert any("üretici numarası olarak arandı" in n for n in res["notes"])
    modes.clear()
    with pytest.raises(service.ServiceError):                          # gerçekten yoksa hata yine döner
        monkeypatch.setattr(core, "search_part", lambda *a, **k: (_ for _ in ()).throw(core.ApiError("LCSC'de 'X' bulunamadı.")))
        service._search(env, "X", "lcsc")


# ---------------------------------------------------------------------------
# project_dir: kullanıcı klasörü kuralı
# ---------------------------------------------------------------------------
@pytest.fixture
def home(tmp_path, monkeypatch):
    import pathlib
    h = tmp_path / "kullanici"
    (h / "Desktop").mkdir(parents=True)
    (h / "Documents").mkdir()
    monkeypatch.setattr(pathlib.Path, "home", classmethod(lambda cls: h))
    monkeypatch.setattr(service, "_win_known_folder", lambda csidl: "")      # Windows'ta gerçek Masaüstü/Belgeler yolu gelmesin
    return h


def test_resolve_project_dir_rules(home, tmp_path):
    import os
    assert service.resolve_project_dir("Desktop/Projem") == (home / "Desktop" / "Projem").resolve()
    assert service.resolve_project_dir("Masaüstü/Projem") == (home / "Desktop" / "Projem").resolve()
    assert service.resolve_project_dir("Documents/KiCad/Projem") == (home / "Documents" / "KiCad" / "Projem").resolve()
    assert service.resolve_project_dir(str(home / "Desktop" / "Abs")) == (home / "Desktop" / "Abs").resolve()
    assert service.resolve_project_dir("Calisma/Projem") == (home / "Calisma" / "Projem").resolve()   # kullanıcı klasörüne göre
    for bad in ("", "/etc/x", str(home), ".ssh/x", "Desktop/.gizli/x",
                "AppData/Roaming/x", "C:\\Windows\\x", "Desktop/ka*r"):
        with pytest.raises(service.ServiceError):
            service.resolve_project_dir(bad)
    outside = tmp_path / "baska" / "x"                # kullanıcı klasörü dışı: sistem sürücüsü olmayan her yer serbest
    import sys
    if os.name == "nt" or sys.platform == "darwin":   # Windows: sistem sürücüsü; macOS: geçici klasör /private altında (sistem)
        with pytest.raises(service.ServiceError):
            service.resolve_project_dir(str(outside))
        if sys.platform == "darwin":                  # harici disk serbest (yalnız yol denetlenir, bir şey yazılmaz)
            assert str(service.resolve_project_dir("/Volumes/disk/x")) == "/Volumes/disk/x"
    else:
        assert service.resolve_project_dir(str(outside)) == outside.resolve()
        assert service.resolve_project_dir("Desktop/../../baska/x") == (home.parent / "baska" / "x").resolve()
    for bad in ("/usr/x", "/etc/projem"):
        if os.name != "nt":
            with pytest.raises(service.ServiceError):
                service.resolve_project_dir(bad)


@pytest.mark.skipif(__import__("os").name == "nt", reason="sembolik bağlantı Windows'ta ayrıcalık ister")
def test_resolve_project_dir_blocks_symlink_to_system_folder(home):
    import os
    link = home / "Desktop" / "kisayol"
    os.symlink("/etc", link, target_is_directory=True)
    with pytest.raises(service.ServiceError):
        service.resolve_project_dir("Desktop/kisayol/Projem")


def test_project_dir_preview_then_write_creates_standard_layout(fake, home):
    import os
    prev = service.preview_add(fake, "C25804", project_dir="Desktop/Projem")
    proj = prev["project"]
    assert proj["will_create"] and not os.path.exists(home / "Desktop" / "Projem")          # önizleme hiçbir şey oluşturmaz
    assert proj["symbol_library"].endswith(os.path.join("lib", "Projem.kicad_sym")) and proj["footprint_library"].endswith("Projem.pretty")
    assert proj["model_3d_dir"].endswith("Projem.3dshapes")
    out = service.add_part(fake, "C25804", confirm=True, project_dir="Desktop/Projem")
    lib = home / "Desktop" / "Projem" / "lib" / "Projem.kicad_sym"
    root = home / "Desktop" / "Projem"
    assert (root / "Projem.kicad_pro").exists()
    assert "${KIPRJMOD}/lib/Projem.pretty" in (root / "fp-lib-table").read_text(encoding="utf-8")
    assert "${KIPRJMOD}/lib/Projem.kicad_sym" in (root / "sym-lib-table").read_text(encoding="utf-8")
    assert lib.exists() and len(core.library_symbol_names(str(lib))) == 1
    assert out["library"] == str(lib.resolve()) and not os.path.exists(fake["library"])    # ayardaki kütüphaneye yazılmadı


def test_project_dir_rejects_combination_and_outside_paths(fake, home):
    with pytest.raises(service.ServiceError):
        service.add_part(fake, "C25804", confirm=True, project_dir="Desktop/P", library="x")
    with pytest.raises(service.ServiceError):
        service.add_part(fake, "C25804", confirm=True, project_dir="/etc/Projem")
    import os
    assert not os.path.exists("/etc/Projem")


def test_project_dir_with_add_parts_and_add_from_bom(bom_search, home, tmp_path):
    import os
    out = service.add_parts(bom_search, ["PART001", "PART002"], confirm=True, project_dir="Desktop/Liste")
    assert out["summary"] == {"eklendi": 2} and out["project"]["folder"].endswith("Liste")
    f = _bom(tmp_path, [["R", 1, "PART010"], ["R", 1, "PART011"]])
    prev = service.add_from_bom(bom_search, str(f), mpn_column="C", sheet="BOM", project_dir="Desktop/DosyaProje")
    assert prev["project"]["symbol_library"].endswith("DosyaProje.kicad_sym") and not os.path.exists(home / "Desktop" / "DosyaProje")
    done = service.add_from_bom(bom_search, str(f), mpn_column="C", sheet="BOM", project_dir="Desktop/DosyaProje", confirm=True)
    assert done["summary"] == {"eklendi": 2}
    assert len(core.library_symbol_names(done["library"])) == 2


def test_list_libraries_reports_user_folders(fake, home):
    out = service.list_libraries(fake)
    assert out["desktop"] == str(home / "Desktop") and out["user_folder"] == str(home) and "project_dir" in out["project_dir_rule"]


def test_redirected_desktop_outside_home_is_allowed_but_system_folders_are_not(home, tmp_path, monkeypatch):
    redirected = tmp_path / "D_diski" / "Masaustu"                  # masaüstü başka diske yönlendirilmiş
    redirected.mkdir(parents=True)
    monkeypatch.setattr(service, "user_desktop", lambda: redirected)
    assert service.resolve_project_dir("Desktop/Projem") == (redirected / "Projem").resolve()
    assert service.resolve_project_dir(str(redirected / "Alt" / "Projem")) == (redirected / "Alt" / "Projem").resolve()
    for bad in (str(redirected), "Desktop/.gizli/x"):
        with pytest.raises(service.ServiceError):
            service.resolve_project_dir(bad)


def test_project_dir_lib_tables_merge_and_model_ref_portable(tmp_path):
    folder = tmp_path / "P"
    folder.mkdir()
    (folder / "fp-lib-table").write_text('(fp_lib_table\n  (version 7)\n  (lib (name "Diger")(type "KiCad")(uri "x")(options "")(descr ""))\n)\n', encoding="utf-8")
    lay = service.project_layout(folder)
    service._write_project_files(folder, lay)
    service._write_project_files(folder, lay)                       # ikinci çağrı satır çoğaltmaz
    t = (folder / "fp-lib-table").read_text(encoding="utf-8")
    assert t.count('(name "P")') == 1 and '(name "Diger")' in t and (folder / "fp-lib-table.bak").exists()
    assert (folder / "P.kicad_pro").exists() and (folder / "lib").is_dir()
    assert core.model_ref("x", "", "a.step", "${KIPRJMOD}/lib/P.3dshapes") == "${KIPRJMOD}/lib/P.3dshapes/a.step"
    assert core.resolve_model("${KIPRJMOD}/lib/P.3dshapes/a.step", "", {"project_root": str(folder)}) == ""  # dosya yok -> ''


def test_ipv4_is_forced_for_all_entry_points():
    import socket
    import urllib3.util.connection as uc
    assert uc.allowed_gai_family() == socket.AF_INET       # çekirdek içe aktarılınca (arayüz/terminal/MCP) IPv4 zorlanır


def test_best_image_follows_user_priority_order():
    res = {"mouser": {"ImagePath": "https://m.example/a.jpg"}, "lcsc": {"productImageUrl": "https://l.example/b.jpg"}}
    assert core.best_image(res, ["Mouser", "Digikey", "LCSC", "Farnell"])[2] == "Mouser"
    assert core.best_image(res, ["LCSC", "Mouser", "Digikey", "Farnell"])[2] == "Mouser"   # LCSC'nin önceliği her zaman en düşük
    assert core.best_image({"lcsc": res["lcsc"]}, ["Mouser", "Digikey", "LCSC", "Farnell"])[2] == "LCSC"   # sıradakinde yoksa sonrakine geçer
    assert core.best_image({}, None) == ("", "", "")


def test_image_lcsc_is_always_last_even_if_user_puts_it_first():
    res = {"mouser": {"ImagePath": "https://m.example/a.jpg"}, "farnell": {"image": {"mainImageURL": "https://f.example/c.jpg"}},
           "lcsc": {"productImageUrl": "https://l.example/b.jpg"}}
    c = core.image_candidates(res, ["LCSC", "Farnell", "Mouser", "Digikey"])
    assert [x[2] for x in c] == ["Farnell", "Mouser", "LCSC"]


def test_image_candidates_keep_priority_and_skip_missing():
    res = {"mouser": {"ImagePath": "https://m.example/a.jpg"}, "lcsc": {"productImageUrl": "https://l.example/b.jpg"}}
    c = core.image_candidates(res, ["Mouser", "Digikey", "LCSC", "Farnell"])
    assert [x[2] for x in c] == ["Mouser", "LCSC"]
    assert "image/avif" not in core.IMAGE_ACCEPT and core.IMAGE_ACCEPT.startswith("image/jpeg")


def test_library_name_with_project_dir_for_mcp_tools(fake, home):
    import os
    prev = service.preview_add(fake, "C25804", project_dir="Desktop/Klasor", library_name="UDMU")
    assert prev["project"]["symbol_library"].endswith(os.path.join("lib", "UDMU.kicad_sym")) and prev["project"]["footprint_library"].endswith("UDMU.pretty")
    service.add_part(fake, "C25804", confirm=True, project_dir="Desktop/Klasor", library_name="UDMU")
    root = home / "Desktop" / "Klasor"
    assert (root / "lib" / "UDMU.kicad_sym").exists() and (root / "Klasor.kicad_pro").exists()   # .kicad_pro klasör adıyla
    assert 'name "UDMU"' in (root / "fp-lib-table").read_text(encoding="utf-8")
    with pytest.raises(service.ServiceError):                                     # library_name tek başına verilmez
        service.preview_add(fake, "C25804", library_name="UDMU")
    with pytest.raises(service.ServiceError):                                     # geçersiz ad
        service.preview_add(fake, "C25804", project_dir="Desktop/Klasor", library_name="a/b")
    out = service.add_parts(fake, ["C25804"], confirm=True, project_dir="Desktop/Klasor2", library_name="Ulmo")
    assert (home / "Desktop" / "Klasor2" / "lib" / "Ulmo.kicad_sym").exists() and out["summary"]


def _ee_footprint(tmp_path, monkeypatch, text, fake):
    dl = tmp_path / "dl"
    dl.mkdir(exist_ok=True)
    (dl / "TESTFP.kicad_mod").write_text(text, encoding="utf-8")
    ee = {"sym": "", "fp": str(dl / "TESTFP.kicad_mod"), "fp_name": "TESTFP", "model": "", "gfx": None}
    monkeypatch.setattr(service, "_download_easyeda", lambda lcsc, ui: (ee, None))
    fake["easyeda_enabled"] = True


def test_existing_footprint_is_kept_unless_overwrite_footprint(fake, tmp_path, monkeypatch):
    _ee_footprint(tmp_path, monkeypatch, FP_TEXT, fake)
    service.add_part(fake, "C25804", library="a", confirm=True)
    fp = tmp_path / "udmu.pretty" / "TESTFP.kicad_mod"
    old = fp.read_text(encoding="utf-8")
    _ee_footprint(tmp_path, monkeypatch, FP_TEXT.replace("0.9 0.9", "1.1 1.1"), fake)
    kept = service.add_part(fake, "C25804", library="b", confirm=True)          # varsayılan: koru
    assert fp.read_text(encoding="utf-8") == old
    assert "footprint" in kept["kept_files"] and "overwrite=footprint" in kept["kept_files"]["footprint"]
    prev = service.preview_add(fake, "C25804", library="c", overwrite="footprint")
    assert "kept_files" not in prev and fp.read_text(encoding="utf-8") == old   # önizleme yazmaz
    out = service.add_part(fake, "C25804", library="c", confirm=True, overwrite="footprint")
    assert "1.1 1.1" in fp.read_text(encoding="utf-8") and "kept_files" not in out
    assert fp.parent.with_name(fp.parent.name + ".bak").exists()                # klasörün tek yedek dosyası


def test_overwrite_values_are_validated_and_all_expands():
    assert service.parse_overwrite("all") == {"symbol", "footprint", "model"}
    assert service.parse_overwrite("footprint, model") == {"footprint", "model"}
    assert service.parse_overwrite(None) == frozenset()
    with pytest.raises(service.ServiceError):
        service.parse_overwrite("lcsc")


def test_overwrite_symbol_replaces_existing_symbol(fake):
    service.add_part(fake, "C25804", confirm=True)
    with pytest.raises(service.ServiceError):
        service.add_part(fake, "C25804", confirm=True)                            # varsayılan: koru
    out = service.add_part(fake, "C25804", confirm=True, overwrite="symbol")
    assert out["action"] == "güncellendi" and len(core.library_symbol_names(fake["library"])) == 1


def test_individual_search_limits_the_distributors_asked(env, monkeypatch):
    seen = []

    class Api:
        def __init__(self, cfg):
            pass

        def mouser_ok(self): return True
        def dk_ok(self): return True
        def farnell_ok(self): return True
        def lcsc_ok(self): return True

        def mouser_search(self, pn):
            seen.append("mouser")
            return [{"MouserPartNumber": "595-X", "ManufacturerPartNumber": "NE555P", "Manufacturer": "TI"}]

        def dk_keyword(self, kw):
            seen.append("dk")
            return []

        def farnell_search(self, term):
            seen.append("farnell")
            return []

        def lcsc_search(self, term):
            seen.append("lcsc")
            return [{"productCode": "C1", "productModel": "NE555P", "brandNameEn": "TI"}]

        def lcsc_detail(self, code):
            return {"productCode": code, "productModel": "NE555P", "brandNameEn": "TI"}

    monkeypatch.setattr(core, "Api", Api)
    env["name_source"] = "Mouser"                                                    # ad Mouser'dan: ek sorgu yok
    res = service._search(env, "NE555P", "mouser")
    assert res["mouser"] and not res["lcsc"] and not res["dk"] and not res["farnell"]
    assert seen == ["mouser"]                                                       # bağımsız işlem: yalnız Mouser (LCSC model isteğinde ayrıca)
    seen.clear()
    res = service._search(env, "NE555P")
    assert "dk" in seen and "farnell" in seen                                        # sınırsız arama hepsine sorar


def _mouser_res(mpn="0603WAF1002T5E", num="603-RC0603FR-0710KL"):
    res = fake_lcsc_result()
    res["mouser"] = {"MouserPartNumber": num, "ManufacturerPartNumber": mpn, "Manufacturer": "UNI-ROYAL",
                     "Description": "Thick Film Resistors 10K 1% 0603"}
    return res


def test_remove_distributor_empties_only_that_slot(fake):
    service.add_part(fake, "C25804", confirm=True)
    nm = service.read_symbol(fake, "C25804")["symbol"]
    before = service.read_symbol(fake, nm)["fields"]
    prev = service.remove_distributor(fake, nm, "lcsc")
    assert prev["written"] is False and prev["removed"]["number"] == "C25804"
    assert service.read_symbol(fake, nm)["fields"] == before            # önizleme yazmaz
    done = service.remove_distributor(fake, nm, "lcsc", confirm=True)
    assert done["written"] and done["backup"].endswith(".bak")
    after = service.read_symbol(fake, nm)["fields"]
    assert after["Distributor Number 3"] == "" and after["Manufacturer Product Number 3"] == ""
    assert after["Distributor 3"] == before["Distributor 3"]                  # yuva adı kalır, kayma yok
    assert {k: v for k, v in after.items() if "3" not in k} == {k: v for k, v in before.items() if "3" not in k}
    again = service.remove_distributor(fake, nm, "lcsc", confirm=True)
    assert again["written"] is False and "boş" in again["message"]


def test_add_distributor_fills_only_empty_slots_and_checks_the_number(fake, monkeypatch):
    service.add_part(fake, "C25804", confirm=True)
    nm = service.read_symbol(fake, "C25804")["symbol"]
    monkeypatch.setattr(service, "_search", lambda cfg, mpn, d=None, lcsc=True: _mouser_res())
    prev = service.add_distributor(fake, nm, "mouser")
    assert prev["written"] is False and [p["distributor"] for p in prev["filled"]] == ["Mouser"]
    done = service.add_distributor(fake, nm, "mouser", confirm=True)
    f = service.read_symbol(fake, nm)["fields"]
    assert f["Distributor Number"] == "603-RC0603FR-0710KL" and f["Distributor Number 3"] == "C25804"
    assert f["Distributor Number 2"] == "" and f["Distributor Number 4"] == ""      # sorgulanmayanlara yazılmadı
    assert done["written"] and done["backup"]
    again = service.add_distributor(fake, nm, "mouser", confirm=True)         # dolu yuva: dokunulmaz
    assert again["written"] is False and any("dolu" in n for n in again["notes"])
    other = _mouser_res(mpn="BAMBASKA-123", num="603-X")
    other["mpn"] = "BAMBASKA-123"
    monkeypatch.setattr(service, "_search", lambda cfg, mpn, d=None, lcsc=True: other)
    service.remove_distributor(fake, nm, "mouser", confirm=True)
    with pytest.raises(service.ServiceError) as e:                                   # numara farkı: eklenmez
        service.add_distributor(fake, nm, "mouser", confirm=True)
    assert "0603WAF1002T5E" in str(e.value) and "BAMBASKA-123" in str(e.value)
    service.add_distributor(fake, nm, "mouser", confirm=True, on_mismatch="add")
    assert service.read_symbol(fake, nm)["fields"]["Distributor Number"] == "603-X"


def test_add_distributor_skips_lcsc_when_drawing_footprint_and_model_exist(fake, tmp_path, monkeypatch):
    service.add_part(fake, "C25804", confirm=True)
    nm = service.read_symbol(fake, "C25804")["symbol"]
    (tmp_path / "3d" / "a.step").write_text("x", encoding="utf-8")
    (tmp_path / "udmu.pretty" / "FPX.kicad_mod").write_text(
        FP_TEXT.replace("(layer \"F.Cu\")", '(layer "F.Cu")\n\t(model "${KIPRJMOD}/x.step")').replace("${KIPRJMOD}/x.step", str(tmp_path / "3d" / "a.step")),
        encoding="utf-8")
    service.update_symbol_field(fake, nm, "Footprint", "udmu:FPX", confirm=True)
    ensured = []
    fake = dict(fake, easyeda_enabled=True)
    monkeypatch.setattr(service, "_download_easyeda", lambda lcsc, ui: (None, None))
    monkeypatch.setattr(service, "_search", lambda cfg, mpn, d=None, lcsc=None: _mouser_res())

    def ensure(cfg, res, mpn=None):
        ensured.append(1)
        res["lcsc"] = fake_lcsc_result()["lcsc"]
        return res["lcsc"]
    monkeypatch.setattr(service, "_ensure_lcsc", ensure)
    out = service.add_distributor(fake, nm, "mouser", confirm=True)                  # model=True (varsayılan) ama üçü de var
    assert ensured == [] and any("LCSC sorgulanmadı" in n for n in out["notes"])      # LCSC'ye gidilmedi
    (tmp_path / "3d" / "a.step").unlink()
    service.remove_distributor(fake, nm, "mouser", confirm=True)
    service.add_distributor(fake, nm, "mouser", confirm=True)
    assert ensured == [1]                                                            # 3D dosyası yok: model için LCSC ürünü temin edildi
    service.remove_distributor(fake, nm, "mouser", confirm=True)
    ensured.clear()
    out = service.add_distributor(fake, nm, "mouser", confirm=True, easyeda=False)    # model istenmedi: LCSC'ye hiç gidilmez
    assert ensured == [] and not any("zaten var" in n for n in out["notes"])


def test_add_distributor_lcsc_redownloads_files_and_asks_per_file(fake, tmp_path, monkeypatch):
    _ee_footprint(tmp_path, monkeypatch, FP_TEXT, fake)
    service.add_part(fake, "C25804", confirm=True)
    nm = service.read_symbol(fake, "C25804")["symbol"]
    fp = tmp_path / "udmu.pretty" / "TESTFP.kicad_mod"
    old = fp.read_text(encoding="utf-8")
    service.remove_distributor(fake, nm, "lcsc", confirm=True)                     # kullanıcı LCSC alanlarını siler
    assert service.read_symbol(fake, nm)["fields"]["Distributor Number 3"] == ""
    _ee_footprint(tmp_path, monkeypatch, FP_TEXT.replace("0.9 0.9", "1.3 1.3"), fake)
    out = service.add_distributor(fake, nm, "lcsc", "C25804", confirm=True)        # bireysel LCSC: dosyalar yeniden denenir
    f = service.read_symbol(fake, nm)["fields"]
    assert f["Distributor Number 3"] == "C25804" and f["Footprint"] == "udmu:TESTFP"
    assert fp.read_text(encoding="utf-8") == old and "footprint" in out["kept_files"]    # aynı dosya: uyarı, varsayılan koru
    service.remove_distributor(fake, nm, "lcsc", confirm=True)
    service.add_distributor(fake, nm, "lcsc", "C25804", confirm=True, overwrite="footprint")  # üstüne yaz denirse yazar
    assert "1.3 1.3" in fp.read_text(encoding="utf-8")
    assert len(core.library_symbol_names(fake["library"])) == 1                          # sembol çoğalmadı


def test_library_browser_rows_filter_and_flags(fake, monkeypatch):
    from ki_supply import browser
    service.add_part(fake, "C25804", confirm=True)
    monkeypatch.setattr(service, "_search", lambda cfg, mpn, d=None, lcsc=True: _mouser_res())
    nm = service.read_symbol(fake, "C25804")["symbol"]
    service.add_distributor(fake, nm, "mouser", confirm=True)
    t = browser.library_rows(fake)
    assert t["library"] == fake["library"] and len(t["rows"]) == 1
    r = t["rows"][0]
    assert r["id"] == 1 and r["symbol"] == nm and r["slots"]["mouser"] == "603-RC0603FR-0710KL" and r["slots"]["lcsc"] == "C25804"
    assert r["slots"]["digikey"] == "" and [k for k, _ in browser.filled_distributors(r)] == ["mouser", "lcsc"]
    assert r["assets"]["footprint"] is False and browser.asset_flags(r) == "✓–––"          # çizim var, footprint ve 3D yok
    assert browser.filter_rows(t["rows"], "c25804") and browser.filter_rows(t["rows"], "mouser yok") == []
    assert browser.filter_rows(t["rows"], "") == t["rows"] and browser.filter_rows(t["rows"], "1")


def _dk_product():
    return {"ManufacturerProductNumber": "NE555PWR", "Description": {"ProductDescription": "IC OSC SGL TIMER 100KHZ 8TSSOP",
            "DetailedDescription": "Timer long"}, "ProductVariations": [{"DigiKeyProductNumber": "296-NE555PWRCT-ND"}],
            "Manufacturer": {"Name": "Texas Instruments"}, "QuantityAvailable": 5}


def _farnell_product():
    return {"sku": "1234567", "translatedManufacturerPartNumber": "NE555PWR", "displayName": "TIMER, SINGLE, TSSOP-8",
            "brandName": "TI", "stock": {"level": 3}}


def test_symbol_name_comes_only_from_the_name_source_distributor():
    res = {"query": "x", "mouser": {"MouserPartNumber": "595-NE555PWR", "ManufacturerPartNumber": "NE555PWR", "Description": "Timers SGL PREC TIMER"},
           "dk": _dk_product(), "farnell": None, "lcsc": None, "mpn": "NE555PWR", "notes": []}
    n_dk = core.build_values(res, None, "Digikey")[0]
    n_mo = core.build_values(res, None, "Mouser")[0]
    assert n_dk.startswith("IC OSC SGL TIMER 100KHZ 8TSSOP") and n_dk.endswith("NE555PWR")
    assert n_mo.startswith("TIMERS SGL PREC TIMER") and n_mo != n_dk
    del res["dk"]
    assert core.build_values(dict(res, dk=None, _name_src={"dist": "Digikey", "desc": "IC OSC SGL TIMER 100KHZ 8TSSOP", "mpn": "NE555PWR"}),
                             None, "Digikey")[0] == n_dk                    # kaydı yok, yalnız-ad kaynağı var
    assert core.build_values(dict(res, dk=None), None, "Farnell")[0] == core.build_values(dict(res, dk=None), None)[0]   # kaynak yoksa eski kural


def test_individual_farnell_search_does_not_query_digikey_even_for_the_name(env, monkeypatch):
    seen = []

    class Api:
        def __init__(self, cfg): pass
        def mouser_ok(self): return False
        def dk_ok(self): return True
        def farnell_ok(self): return True
        def lcsc_ok(self): return False

        def farnell_search(self, term):
            seen.append("farnell")
            return [_farnell_product()]

        def dk_keyword(self, kw):
            seen.append("dk")
            return [_dk_product()]
    monkeypatch.setattr(core, "Api", Api)
    env["name_source"] = "Digikey"
    res = service._search(env, "NE555PWR", "farnell")
    assert res["farnell"] and res["dk"] is None and seen == ["farnell"]             # bağımsız işlem: Digi-Key ad için bile sorulmaz
    assert not res.get("_name_src")
    name, values, _t, _n = service._build(env, res)
    assert name and values["Distributor Number 2"] == ""                            # Digi-Key yuvası dolmadı
    assert values["Distributor Number 4"] == "1234567" or "1234567" in values.values()      # Farnell doldu
    from ki_supply import browser
    mo = {"mouser": {"MouserPartNumber": "595-X", "ManufacturerPartNumber": "NE555PWR", "Description": "Timers SGL"}, "dk": None,
          "farnell": None, "lcsc": None, "mpn": "NE555PWR", "notes": []}
    merged = browser.merge_results(res, mo, {"mouser"})                                      # Mouser eklenir: ad değişmez
    assert merged["farnell"] and merged["mouser"]                                            # birikim sürer (ad, yazılırken eldeki verilerden üretilir)


def service_name(cfg, res):
    return service._build(cfg, res)[0]


def test_config_name_source_is_validated(env):
    from ki_supply import ops
    assert core.load_config()["name_source"] == "Digikey"
    assert ops.config({}, "set", "name_source", "mouser") == {"saved": "name_source"} and core.load_config()["name_source"] == "Mouser"
    with pytest.raises(service.ServiceError):
        ops.config({}, "set", "name_source", "yok")


def test_gui_clear_does_not_wipe_the_accumulated_result():
    """Gerileme: clear() '_last_res'i sıfırlayınca her arama kendi birikimini siliyordu (_show_result sonucu kaydedip clear() çağırır)."""
    import ast
    from pathlib import Path
    src = (Path(__file__).resolve().parent.parent / "ki_supply" / "gui.py").read_text(encoding="utf-8")
    funcs = {n.name: ast.get_source_segment(src, n) for n in ast.walk(ast.parse(src)) if isinstance(n, ast.FunctionDef)}
    assert "_last_res" not in funcs["clear"] and "_last_res" in funcs["clear_all"]
    assert "command=self.clear_all" in src and "name_source(self.cfg)" in funcs["_show_result"]


def _lcsc_items(start, n):
    return [{"productCode": f"C{start + i}", "productModel": f"NE555-{start + i}", "brandNameEn": "X", "stockNumber": 5,
             "productNameEn": "zamanlayıcı"} for i in range(n)]


def test_lcsc_pick_list_can_load_more_pages():
    pages = {2: _lcsc_items(51, 3), 3: []}
    calls = []

    class Api:
        def lcsc_search_page(self, term, page):
            calls.append(page)
            return pages[page], page == 2 and False
    more = core.lcsc_more_loader(Api(), "ne555")
    shown = {}

    def choose(title, opts):
        shown["first"] = len(opts)
        shown["added"] = opts.more()
        shown["again"] = opts.more()                                                 # son sayfa: boş, yeni istek yok
        return 30 + len(shown["added"]) - 1                                          # sonradan yüklenen son satır
    picked = core.pick_lcsc(_lcsc_items(1, 30), "ne555", None, choose, [], more)
    assert shown["first"] == 30 and len(shown["added"]) == 3 and shown["again"] == [] and calls == [2]
    assert picked["productCode"] == "C53"                                            # sonradan yüklenen satır seçilebildi


def test_individual_lcsc_search_pages_with_more(env, monkeypatch):
    from ki_supply import ops
    asked = []

    class Api:
        def __init__(self, cfg): pass
        def mouser_ok(self): return False
        def dk_ok(self): return False
        def farnell_ok(self): return False
        def lcsc_ok(self): return True

        def lcsc_search_page(self, term, page):
            asked.append(page)
            return (_lcsc_items(1, 50), True) if page == 1 else (_lcsc_items(51, 3), False)
    monkeypatch.setattr(core, "Api", Api)
    o = ops.search(env, "ne555", "lcsc")
    assert o["count"] == 50 and "Daha fazla" in o["next"] and o["distributor"] == "lcsc"
    o = ops.search(env, "ne555", "lcsc", more=True)
    assert o["count"] == 53 and "Daha fazla" not in o["next"] and asked == [1, 2]


def test_individual_text_search_lists_everything_exact_first_including_zero_stock():
    def prod(code, model, stock):
        return {"productCode": code, "productModel": model, "brandNameEn": "X", "stockNumber": stock, "productNameEn": "n"}
    prods = [prod("C1", "NE555DR", 100), prod("C2", "NE555", 0), prod("C3", "NE555P", 5), prod("C4", "NE555", 700)]
    seen = {}

    def choose(title, opts):
        seen["rows"] = list(opts)
        return 0
    core.pick_lcsc(prods, "ne555", None, choose, [], show_all=True)
    models = [r.split(" | ")[1] for r in seen["rows"]]
    assert models == ["NE555", "NE555", "NE555DR", "NE555P"] and len(models) == 4          # tam eşleşenler başta, stoksuz da var
    one = [prod("C9", "NE555", 50)] + prods[:1]
    assert core.pick_lcsc(one, "ne555", None, choose, [])["productCode"] == "C9"             # normal arama: tek eşleşme otomatik
    seen.clear()
    core.pick_lcsc(one, "ne555", None, choose, [], show_all=True)
    assert len(seen["rows"]) == 2                                                          # bireysel arama: tek eşleşmede de liste


def test_log_error_creates_the_folder_and_echoes_in_debug_mode(tmp_path, monkeypatch, capsys):
    log = tmp_path / "yok" / "alt" / "hata.log"
    monkeypatch.setattr(core, "LOG_PATH", str(log))
    monkeypatch.setenv("KI_SUPPLY_DEBUG", "1")
    core.log_error("deneme satırı")
    assert "deneme satırı" in log.read_text(encoding="utf-8")                       # klasör yoktu, oluşturuldu
    assert "[ki-supply debug]" in capsys.readouterr().err                             # terminale de yazıldı
    monkeypatch.delenv("KI_SUPPLY_DEBUG")
    core.log_error("sessiz")
    assert capsys.readouterr().err == ""


class _LcscHttp:
    """URL'ye göre yanıt veren sahte oturum: liste uç noktası (dataList) ve genel arama (exactMatchResult)."""

    def __init__(self, list_status=200):
        self.sent, self.list_status = [], list_status

    def post(self, url, json=None, headers=None, timeout=None):
        self.sent.append((url.rsplit("/", 2)[-2] + "/" + url.rsplit("/", 1)[-1], dict(json)))
        outer = self

        class R:
            status_code = 200

            def json(self):
                if url.endswith("/product/query/list"):
                    if outer.list_status != 200:
                        return {"code": outer.list_status, "msg": "yok"}
                    page = json["currentPage"]
                    items = _lcsc_items(1, 50) if page == 1 else _lcsc_items(51, 3)
                    return {"code": 200, "result": {"dataList": items, "actualTotalRow": 53, "totalRow": 53, "currPage": page}}
                return {"code": 200, "result": {"totalCount": 54, "exactMatchResult": _lcsc_items(1, 4),
                                                 "productSearchResultVO": {}, "topResults": _lcsc_items(1, 4)}}
        return R()


def test_lcsc_list_endpoint_pages_and_puts_exact_matches_first(monkeypatch):
    """Canlı gözlem (30.11.2026): search/v3/global 'NE555' için yalnız 4 tam eşleşme verip sayfalamayı yok sayıyor (totalCount=54,
    productSearchResultVO boş). Sayfalı liste product/query/list'ten (result.dataList, actualTotalRow) alınır."""
    h = _LcscHttp()
    api = core.Api({"lcsc_enabled": True})
    monkeypatch.setattr(core.Api, "http", property(lambda self: h))
    monkeypatch.setattr(api, "_throttle", lambda *a: None)
    p1, full1 = api.lcsc_search_page("NE555", 1)
    assert [x[0] for x in h.sent] == ["v3/global", "query/list"]                   # önce genel arama (kategori/tam eşleşen), sonra liste
    assert h.sent[1][1] == {"keyword": "NE555", "currentPage": 1, "pageSize": 50}  # kategori yok: düz anahtar sözcük gövdesi
    assert [p["productCode"] for p in p1[:4]] == ["C1", "C2", "C3", "C4"] and len(p1) == 50 and full1 is True   # tam eşleşenler başta, tekrar yok
    assert api.lcsc_total == 53
    h.sent.clear()
    p2, full2 = api.lcsc_search_page("NE555", 2)
    assert len(h.sent) == 1 and h.sent[0][1]["currentPage"] == 2                    # 2. sayfada genel aramaya gidilmez
    assert [p["productCode"] for p in p2][0] == "C51" and len(p2) == 3 and full2 is False


def test_lcsc_falls_back_to_the_global_search_when_the_list_endpoint_fails(monkeypatch):
    h = _LcscHttp(list_status=404)
    api = core.Api({"lcsc_enabled": True})
    monkeypatch.setattr(core.Api, "http", property(lambda self: h))
    monkeypatch.setattr(api, "_throttle", lambda *a: None)
    prods, full = api.lcsc_search_page("NE555", 1)
    assert [p["productCode"] for p in prods] == ["C1", "C2", "C3", "C4"] and full is False       # eski davranış: yalnız tam eşleşenler



class _PrioApi:
    """Her distribütör açık; sorgu sırasını kaydeder. Mouser/Farnell'de 'NE555' metni birden çok ürün verir, üretici no tekil."""

    def __init__(self, log):
        self.log = log

    def mouser_ok(self): return True
    def dk_ok(self): return True
    def farnell_ok(self): return True
    def lcsc_ok(self): return True

    def mouser_search(self, pn):
        self.log.append(("mouser", pn))
        if pn == "NE555":
            return [{"MouserPartNumber": "595-A", "ManufacturerPartNumber": "NE555P", "Manufacturer": "TI", "Description": "a"},
                    {"MouserPartNumber": "595-B", "ManufacturerPartNumber": "NE555DR", "Manufacturer": "TI", "Description": "b"}]
        return [{"MouserPartNumber": "595-" + pn, "ManufacturerPartNumber": pn, "Manufacturer": "TI", "Description": "x"}]

    def dk_list(self, kw, offset=0):
        self.log.append(("dk", kw))
        return [], 0, True, 0                                                      # Digi-Key listesinde 'NE555' yok

    def dk_keyword(self, kw):
        self.log.append(("dk", kw))
        return [] if kw == "NE555" else [{"ManufacturerProductNumber": kw, "Description": {"ProductDescription": "d"},
                                          "ProductVariations": [{"DigiKeyProductNumber": kw + "-ND"}], "Manufacturer": {"Name": "TI"}}]

    def farnell_search(self, term):
        self.log.append(("farnell", term))
        return [{"sku": "111", "translatedManufacturerPartNumber": "NE555P", "displayName": "f", "brandName": "TI", "stock": {"level": 1}},
                {"sku": "222", "translatedManufacturerPartNumber": "NE555DR", "displayName": "g", "brandName": "TI", "stock": {"level": 2}}] \
            if "NE555" == term.split(":", 1)[-1] else [{"sku": "111", "translatedManufacturerPartNumber": term.split(":", 1)[-1],
                                                        "displayName": "f", "brandName": "TI", "stock": {"level": 1}}]

    def lcsc_search(self, term):
        self.log.append(("lcsc", term))
        return []

    def lcsc_detail(self, code):
        return None


def test_automatic_search_starts_at_the_priority_distributor_and_asks_immediately():
    log, asked = [], []

    def choose(title, opts):
        asked.append((title, len(opts), list(log)))
        return 1                                                                    # kullanıcı 2. ürünü (NE555DR) seçti
    res = core.search_part(_PrioApi(log), "NE555", "Otomatik", choose, lambda s: None, primary_order=["Mouser", "Digikey", "Farnell", "LCSC"],
                           abort_on_cancel=True)
    assert asked[0][0].startswith("Mouser") and asked[0][2] == [("mouser", "NE555")]            # ilk soru: Mouser, başka distribütör sorulmadan
    assert res["mpn"] == "NE555DR" and res["mpn_source"] == "mouser"                              # seçilen ürünün numarası
    assert ("dk", "NE555DR") in log and ("farnell", "manuPartNum:NE555DR") in log               # diğerleri o numarayla soruldu


def test_automatic_search_uses_farnell_first_when_it_is_priority_one_and_falls_through_when_empty():
    log = []
    res = core.search_part(_PrioApi(log), "NE555", "Otomatik", lambda t, o: 0, lambda s: None,
                           primary_order=["Farnell", "Mouser", "Digikey", "LCSC"], abort_on_cancel=True)
    assert log[0][0] == "farnell" and res["mpn_source"] == "farnell" and res["mpn"] == "NE555P"
    log.clear()
    res = core.search_part(_PrioApi(log), "NE555", "Otomatik", lambda t, o: 0, lambda s: None,
                           primary_order=["Digikey", "Mouser", "Farnell", "LCSC"], abort_on_cancel=True)
    assert [l[0] for l in log[:2]] == ["dk", "mouser"] and res["mpn_source"] == "mouser"        # Digi-Key'de yok: sıradaki Mouser


def test_cancelling_the_priority_choice_stops_the_search():
    log = []
    with pytest.raises(core.SearchCancelled):
        core.search_part(_PrioApi(log), "NE555", "Otomatik", lambda t, o: None, lambda s: None,
                         primary_order=["Mouser", "Digikey", "Farnell", "LCSC"], abort_on_cancel=True)
    assert [l[0] for l in log] == ["mouser"]                                                      # iptalde başka distribütöre geçilmez


def test_terminal_and_mcp_text_search_lists_the_priority_distributor_first(env, monkeypatch):
    log = []
    monkeypatch.setattr(core, "Api", lambda cfg: _PrioApi(log))
    env["dist_order"] = ["Mouser", "Digikey", "LCSC", "Farnell"]
    cand = service.search_candidates(env, "NE555")
    assert cand["source"] == "Mouser" and [i["mpn"] for i in cand["items"]] == ["NE555P", "NE555DR"] and [l[0] for l in log] == ["mouser"]
    log.clear()
    env["dist_order"] = ["Digikey", "Mouser", "LCSC", "Farnell"]                       # Digi-Key birinci ama bulamadı: Mouser listesi
    cand = service.search_candidates(env, "NE555")
    assert cand["source"] == "Mouser" and log[0][0] == "dk"


def test_text_search_always_shows_the_selection_window_even_for_a_single_certain_result():
    log, rows = [], []

    def choose(title, opts):
        rows.append((title, list(opts)))
        return 0
    api = _PrioApi(log)
    for first in ("Mouser", "Farnell", "Digikey", "LCSC"):
        rows.clear()
        order = [first] + [d for d in ("Mouser", "Farnell", "Digikey", "LCSC") if d != first]
        monkey_log = []
        api.log = monkey_log
        try:
            core.search_part(api, "NE555PWR", "Otomatik", choose, lambda s: None, primary_order=order, always_ask=True,
                             abort_on_cancel=True)
        except core.ApiError:
            pass                                                                  # LCSC sahtesi ürün vermiyor; burada yalnız soru denetlenir
        if first != "LCSC":
            assert rows and rows[0][0].startswith({"Mouser": "Mouser", "Farnell": "Farnell", "Digikey": "Digi-Key"}[first])   # kesin tek sonuç: yine soruldu
            assert len(rows[0][1]) == 1
    rows.clear()
    api.log = []
    core.search_part(api, "NE555PWR", "Otomatik", choose, lambda s: None, primary_order=["Mouser", "Digikey", "Farnell", "LCSC"],
                     abort_on_cancel=True)
    assert rows == []                                                             # terminal/MCP gibi sessiz çağrılarda tek sonuç otomatik kalır



def test_timer_ic_gets_reference_u_not_y_and_the_summary_shows_the_number_written_to_the_symbol():
    assert core.guess_ref("Integrated Circuits (ICs) Clock/Timing Programmable Timers and Oscillators IC OSC SINGLE TIMER") == "U"
    assert core.guess_ref("Crystals, Oscillators, Resonators Oscillators XO 8MHz") == "Y"            # gerçek osilatör hâlâ Y
    d = {"ManufacturerProductNumber": "NE555P", "QuantityAvailable": 5,
         "ProductVariations": [{"DigiKeyProductNumber": "296-NE555P-REEL", "PackageType": {"Name": "Tape & Reel (TR)"}},
                               {"DigiKeyProductNumber": "296-NE555P-ND", "PackageType": {"Name": "Tube"}}]}
    res = {"dk": d, "mpn": "NE555P"}
    row = [r for r in service._distributor_rows({}, res) if r["distributor"] == "Digi-Key"][0]
    sym = core.build_values(res)[1]["Distributor Number 2"]
    assert row["number"] == sym == "296-NE555P-ND"                                                  # özet = sembol


def _symbol_with_files(fake, tmp_path):
    """Sembol + bu sembolün footprint'i (2 pad) ve 3D dosyası diskte."""
    service.add_part(fake, "C25804", confirm=True)
    nm = service.read_symbol(fake, "C25804")["symbol"]
    step = tmp_path / "3d" / "a.step"
    step.write_text("x" * 40, encoding="utf-8")
    fp = FP_TEXT.replace('(layer "F.Cu")', '(layer "F.Cu")\n\t(descr "NE555 timer test")\n\t(model "' + str(step).replace("\\", "/") + '")')
    (tmp_path / "udmu.pretty" / "TESTFP.kicad_mod").write_text(fp, encoding="utf-8")
    service.update_symbol_field(fake, nm, "Footprint", "udmu:TESTFP", confirm=True)
    return nm, step


def test_verify_symbol_reads_back_and_reports_verified_and_unverifiable(fake, tmp_path):
    nm, step = _symbol_with_files(fake, tmp_path)
    v = service.verify_symbol(fake, nm)
    by = {c["check"]: c for c in v["checks"]}
    assert v["ok"] and by["Footprint dosyası"]["status"] == "tamam" and by["3D model dosyası"]["status"] == "tamam"
    assert "40 bayt" in by["3D model dosyası"]["detail"] and by["Pin / pad uyumu"]["status"] == "tamam"
    assert by["Reference"]["detail"] == "'R'" and v["not_verified"]                           # doğrulanamayanlar ayrıca yazılı
    step.unlink()                                                                              # 3D dosyası kaybolursa hata, "tamam" denmez
    v = service.verify_symbol(fake, nm)
    assert not v["ok"] and {c["check"]: c["status"] for c in v["checks"]}["3D model dosyası"] == "hata" and any("3D" in p for p in v["problems"])
    service.update_symbol_field(fake, nm, "Footprint", "baska:Kutuphane_Footprint", confirm=True)
    st = {c["check"]: c["status"] for c in service.verify_symbol(fake, nm)["checks"]}
    assert st["Footprint dosyası"] == "doğrulanamadı"                                           # başka kütüphane: doğrulanamadı, tamam değil


def test_remove_symbol_reports_files_left_on_disk_and_who_else_uses_them(fake, tmp_path):
    nm, step = _symbol_with_files(fake, tmp_path)
    (tmp_path / "udmu.pretty" / "BASKA.kicad_mod").write_text(
        FP_TEXT.replace("TESTFP", "BASKA").replace('(layer "F.Cu")', '(layer "F.Cu")\n\t(model "' + str(step).replace("\\", "/") + '")'), encoding="utf-8")
    prev = service.remove_symbol(fake, nm)
    assert [f["kind"] for f in prev["files_left_on_disk"]] == ["footprint", "3d_model"] and prev["removed"] is False
    done = service.remove_symbol(fake, nm, confirm=True)
    kinds = {f["kind"]: f for f in done["files_left_on_disk"]}
    assert (tmp_path / "udmu.pretty" / "TESTFP.kicad_mod").exists() and step.exists()          # dosyalara dokunulmadı
    assert kinds["3d_model"]["also_used_by_footprints"] == ["BASKA"] and kinds["footprint"]["also_used_by_symbols"] == []


def test_list_footprints_explains_an_empty_filter_and_finds_by_description(fake, tmp_path):
    _symbol_with_files(fake, tmp_path)
    (tmp_path / "udmu.pretty" / "SOIC-8.kicad_mod").write_text(FP_TEXT.replace("TESTFP", "SOIC-8"), encoding="utf-8")
    plain = service.list_footprints(fake, query="soic")
    assert plain["shown"] == ["SOIC-8"] and plain["filter"]["matched_in"] == "ad"
    desc = service.list_footprints(fake, query="NE555")                                         # adda yok, açıklamada var
    assert desc["shown"] == ["TESTFP"] and "açıklama" in desc["filter"]["matched_in"]
    none = service.list_footprints(fake, query="yok-boyle-bir-sey")
    assert none["total"] == 0 and none["of_all"] == 2 and "paket adıyla" in none["note"]        # neden boş olduğunu söyler


def test_ops_footprints_for_a_symbol_and_add_parts_read_back(fake, tmp_path, monkeypatch):
    from ki_supply import ops
    nm, step = _symbol_with_files(fake, tmp_path)
    o = ops.list_footprints(fake, symbol=nm)
    assert o["footprint"]["exists"] is True and o["model"]["exists"] is True and o["model"]["file"].endswith("a.step")
    fake["library"] = str(tmp_path / "yeni.kicad_sym")
    added = ops.add_parts(fake, ["C25804"])
    r = added["results"][0]
    assert r["status"] == "eklendi" and r["verify"]["ok"] is True                           # yazılan geri okundu
    assert any("Footprint" in p for p in r["verify"]["problems"]) and r["verify"]["not_verified"]   # footprint boş: uyarı; bakılamayan belirtildi


def test_download_question_is_asked_before_the_download_and_the_answer_is_respected(fake, tmp_path, monkeypatch):
    _ee_footprint(tmp_path, monkeypatch, FP_TEXT, fake)
    calls = []
    monkeypatch.setattr(service, "_download_easyeda", lambda lcsc, ui: calls.append(lcsc) or (None, None))
    asked = []
    for answer, expect_download in ((True, True), (False, False)):
        calls.clear()
        monkeypatch.setattr(service, "easyeda_handler", lambda lcsc, name, a=answer: asked.append((lcsc, name)) or a)
        out = service.add_part(fake, "C25804", library=f"lib{answer}", confirm=True)
        assert bool(calls) is expect_download                                              # Hayır: LCSC'den hiçbir şey indirilmedi
        if not expect_download:
            assert any("istemedi" in r for r in out["report"]) and service.read_symbol(fake, "C25804", f"lib{answer}")["fields"]["Distributor Number 3"] == "C25804"
    assert asked[0][0] == "C25804" and asked[0][1]                                          # soru LCSC numarasını ve sembol adını verir
    monkeypatch.setattr(service, "easyeda_handler", lambda lcsc, name: None)               # İptal: hiçbir şey yazılmaz
    with pytest.raises(service.ServiceError) as e:
        service.add_part(fake, "C25804", library="libiptal", confirm=True)
    assert "iptal" in str(e.value) and not (tmp_path / "libiptal.kicad_sym").exists()
    calls.clear()
    monkeypatch.setattr(service, "easyeda_handler", None)                                  # soru sorulamıyorsa (MCP/betik) eski davranış: indirilir
    service.add_part(fake, "C25804", library="libmcp", confirm=True)
    assert calls == ["C25804"]
    fake["easyeda_ask"] = False                                                             # ayarda soru kapalıysa sorulmaz
    monkeypatch.setattr(service, "easyeda_handler", lambda lcsc, name: pytest.fail("sorulmamalıydı"))
    service.add_part(fake, "C25804", library="libsorma", confirm=True)


def test_lcsc_category_redirect_uses_the_site_list_body(monkeypatch):
    """Canlı doğrulama (02.12.2026): '1pF capacitor 0402' -> genel arama scene=FULL_MATCH + topResults'ta kategori (1142 Ceramic Capacitors).
    Sitenin kategori sayfası listeyi {globalKeyword, scene, wmCatalogId} gövdesiyle ister; düz `keyword` alakasız sonuç verir."""
    sent = []

    class H:
        def post(self, url, json=None, headers=None, timeout=None):
            sent.append((url.rsplit("/", 2)[-2] + "/" + url.rsplit("/", 1)[-1], json))

            class R:
                status_code = 200

                def json(self_):
                    if url.endswith("/product/query/list"):
                        return {"code": 200, "result": {"dataList": _lcsc_items(1, 5), "actualTotalRow": 57}}
                    return {"code": 200, "result": {"scene": "FULL_MATCH", "totalCount": 57, "exactMatchResult": None,
                                                     "catalogVOS": [{"catalogId": 30, "childCatelogs": []}],
                                                     "topResults": [{"catalogId": 1142, "catalogNameEn": "Ceramic Capacitors"}]}}
            return R()
    api = core.Api({"lcsc_enabled": True})
    monkeypatch.setattr(core.Api, "http", property(lambda self: H()))
    monkeypatch.setattr(api, "_throttle", lambda *a: None)
    prods, _ = api.lcsc_search_page("1pF capacitor 0402", 1)
    body = sent[1][1]
    assert body["globalKeyword"] == "1pF capacitor 0402" and body["scene"] == "FULL_MATCH" and body["wmCatalogId"] == 1142 and body["keyword"] == ""
    assert len(prods) == 5 and api.lcsc_total == 57
    sent.clear()
    api.lcsc_search_page("1pF capacitor 0402", 2)
    assert len(sent) == 1 and sent[0][1]["wmCatalogId"] == 1142 and sent[0][1]["currentPage"] == 2     # 2. sayfa: kategori hatırlanır


def test_fetch_files_downloads_missing_footprint_later_and_keeps_existing(fake, tmp_path, monkeypatch):
    import os
    dl = tmp_path / "dl"
    dl.mkdir()
    (dl / "TESTFP.kicad_mod").write_text(FP_TEXT, encoding="utf-8")
    ee = {"sym": "", "fp": str(dl / "TESTFP.kicad_mod"), "fp_name": "TESTFP", "model": "", "gfx": None}
    calls = []
    monkeypatch.setattr(service, "_download_easyeda", lambda lcsc, ui: calls.append(lcsc) or (ee, None))
    fake["easyeda_enabled"] = False
    service.add_part(fake, "C25804", library="sym3", confirm=True)                       # önce dosyasız eklendi
    fake["easyeda_enabled"] = True
    plan = service.fetch_files(fake, "C25804", "sym3", None, False)
    assert plan["written"] is False and "footprint" in plan["wanted"] and plan["lcsc"].startswith("C") and not calls      # dry-run indirmez
    out = service.fetch_files(fake, "C25804", "sym3", ["footprint"], True)
    assert out["written"] is True and calls and (tmp_path / "udmu.pretty" / "TESTFP.kicad_mod").exists()
    assert out["assets"]["footprint"] is True
    assert service.read_symbol(fake, "C25804", library="sym3")["fields"]["Footprint"] == "udmu:TESTFP"
    again = service.fetch_files(fake, "C25804", "sym3", ["footprint"], True)              # var: dokunmaz, indirmez
    assert again["written"] is False and "zaten var" in again["notes"][0] and len(calls) == 1
    with pytest.raises(service.ServiceError):
        service.fetch_files(fake, "C25804", "sym3", ["bogus"], False)


def test_lcsc_partial_match_uses_the_global_search_product_list_and_pages_it(monkeypatch):
    """Canlı (02.12.2026): 'CAP CER 1PF 50V NP0 0402' -> scene=PARTIAL_MATCH, productSearchResultVO.productList (sayfalı, currentPage/pageSize
    çalışır; site de bunu gösterir). Düz keyword liste uç noktası burada alakasız sonuç verir, kullanılmaz."""
    sent = []

    class H:
        def post(self, url, json=None, headers=None, timeout=None):
            sent.append((url.rsplit("/", 1)[-1], json))

            class R:
                status_code = 200

                def json(self_):
                    page = json["currentPage"]
                    return {"code": 200, "result": {"scene": "PARTIAL_MATCH", "totalCount": 120, "exactMatchResult": None,
                                                     "topResults": [], "productSearchResultVO": {
                                                         "totalCount": 120, "currentPage": page,
                                                         "productList": _lcsc_items(1 + 50 * (page - 1), 50 if page < 3 else 20)}}}
            return R()
    api = core.Api({"lcsc_enabled": True})
    monkeypatch.setattr(core.Api, "http", property(lambda self: H()))
    monkeypatch.setattr(api, "_throttle", lambda *a: None)
    p1, full1 = api.lcsc_search_page("CAP CER 1PF 50V NP0 0402", 1)
    assert [x[0] for x in sent] == ["global"] and len(p1) == 50 and full1 is True and api.lcsc_total == 120    # liste uç noktasına gidilmedi
    p3, full3 = api.lcsc_search_page("CAP CER 1PF 50V NP0 0402", 3)
    assert sent[-1][1]["currentPage"] == 3 and len(p3) == 20 and full3 is False and p3[0]["productCode"] == "C101"


def test_run_search_is_the_single_call_point_for_gui_cli_and_mcp(monkeypatch):
    seen = []
    monkeypatch.setattr(core, "search_part_flex", lambda api, q, mode, choose, status, **kw: seen.append((q, mode, kw)) or {"ok": 1})
    cfg = {"name_source": "Mouser"}
    service.run_search("API", cfg, "NE555", "Otomatik", None, None, always_ask=True, abort_on_cancel=True, skip_dist=("Digikey",))
    q, mode, kw = seen[-1]
    assert "Digikey" not in kw["primary_order"] and kw["always_ask"] and kw["abort_on_cancel"] and kw["name_dist"] == "Mouser"
    service.run_search("API", cfg, "NE555", "Otomatik", None, None, only={"lcsc"})
    assert seen[-1][2]["primary_order"] is None and seen[-1][2]["only"] == {"lcsc"}          # bireysel: öncelik sırası kullanılmaz
    import ast
    import pathlib
    gui = pathlib.Path(service.__file__).with_name("gui.py").read_text(encoding="utf-8")
    assert "search_part_flex(" not in gui and "service.run_search(" in gui                      # GUI doğrudan çekirdeği çağırmaz


def test_mouser_text_search_falls_back_to_keyword_endpoint_but_numbers_do_not(monkeypatch):
    sent = []

    class H:
        def post(self, url, params=None, json=None, timeout=None):
            sent.append((url.rsplit("/", 1)[-1], json))

            class R:
                status_code = 200

                def json(self_):
                    if url.endswith("/keyword"):
                        return {"SearchResults": {"Parts": [{"ManufacturerPartNumber": "X1"}]}}
                    return {"SearchResults": {"Parts": []}}
            return R()
    api = core.Api(dict(mouser_key="k"))
    monkeypatch.setattr(core.Api, "http", property(lambda self: H()))
    monkeypatch.setattr(api, "_throttle", lambda *a: None)
    assert api.mouser_search("1pF  0402")[0]["ManufacturerPartNumber"] == "X1"
    assert [x[0] for x in sent] == ["partnumber", "keyword"] and sent[1][1]["SearchByKeywordRequest"]["keyword"] == "1pF 0402"
    sent.clear()
    assert api.mouser_search("NE555XYZ") == [] and [x[0] for x in sent] == ["partnumber"]      # tek sözcük: yedek arama yok


def test_candidate_info_gives_digikey_like_rows_for_mouser_farnell_and_lcsc():
    m = core.candidate_info("Mouser", {"Manufacturer": "KEMET", "ManufacturerPartNumber": "C0402", "MouserPartNumber": "80-C0402",
                                       "AvailabilityInStock": "9.975", "Description": "CAP", "PriceBreaks": [{"Price": "0,10 €"}],
                                       "ProductAttributes": [{"AttributeName": "Voltage", "AttributeValue": "25 V"}]})
    assert (m["mfr"], m["mpn"], m["price"], m["order"]) == ("KEMET", "C0402", "0,10 €", "80-C0402") and "Voltage: 25 V" in m["lines"]
    assert m["fillable"] is False
    f = core.candidate_info("Farnell", {"brandName": "VISHAY", "translatedManufacturerPartNumber": "VJ0402", "sku": "2133992", "stock": {"level": 707},
                                        "displayName": "HF-Kondensator", "prices": [{"cost": 0.4}],
                                        "attributes": [{"attributeLabel": "Kapazität", "attributeValue": "1", "attributeUnit": "pF"}]})
    assert f["stock"] == 707 and f["price"] == "0.4000" and "Kapazität: 1 pF" in f["lines"]
    l = core.candidate_info("LCSC", {"productCode": "C1", "productModel": "M", "brandNameEn": "B", "stockNumber": 5})
    assert l["fillable"] is True                                   # özellik yok ama LCSC ayrıntısıyla doldurulabilir
    l2 = core.candidate_info("LCSC", {"productCode": "C1", "paramVOList": [{"paramNameEn": "Voltage", "paramValueEn": "50V"}]})
    assert l2["fillable"] is False and "Voltage: 50V" in l2["lines"]
    opts = core.OptList(["a"])
    assert opts.products is None and opts.dist == ""
    import pathlib
    gui = pathlib.Path(core.__file__).with_name("gui.py").read_text(encoding="utf-8")
    assert "_choose_via_window(" in gui and "getattr(options, \"products\", None)" in gui        # üç distribütör tek ürün penceresine yönlenir


def test_lcsc_requests_are_limited_to_two_per_second_across_api_instances(monkeypatch):
    clock = {"t": 1000.0, "slept": 0.0}
    monkeypatch.setattr(core.time, "time", lambda: clock["t"])
    monkeypatch.setattr(core.time, "sleep", lambda s: clock.update(t=clock["t"] + s, slept=clock["slept"] + s))
    core.Api._SHARED_LAST["lcsc"] = 0.0
    a, b = core.Api({}), core.Api({})
    a._throttle("lcsc", a.LCSC_GAP)
    b._throttle("lcsc", b.LCSC_GAP)                       # ikinci nesne de beklemeli
    a._throttle("lcsc", a.LCSC_GAP)
    assert core.Api.LCSC_GAP == 0.5 and clock["slept"] >= 1.0 - 1e-9


def test_mouser_and_farnell_lists_report_the_real_total_and_page(monkeypatch):
    class H:
        def __init__(self):
            self.sent = []

        def post(self, url, params=None, json=None, timeout=None):
            self.sent.append(json)

            class R:
                status_code = 200

                def json(self_):
                    start = (json.get("SearchByKeywordRequest") or {}).get("startingRecord", 0)
                    if "SearchByKeywordRequest" not in json:
                        return {"SearchResults": {"NumberOfResult": 0, "Parts": []}}
                    return {"SearchResults": {"NumberOfResult": 435, "Parts": [{"ManufacturerPartNumber": f"P{start + i}", "MouserPartNumber": f"M{start + i}",
                                                                              "AvailabilityInStock": str(i)} for i in range(50)]}}
            return R()
    h = H()
    api = core.Api(dict(mouser_key="k"))
    monkeypatch.setattr(core.Api, "http", property(lambda self: h))
    monkeypatch.setattr(api, "_throttle", lambda *a: None)
    p1 = api.mouser_search("1pF 0402")
    assert len(p1) == 50 and api.mouser_total == 435
    more = core.mouser_more_loader(api, "1pF 0402")
    p2 = more()
    assert p2[0]["ManufacturerPartNumber"] == "P50" and h.sent[-1]["SearchByKeywordRequest"]["startingRecord"] == 50
    api.mouser_total = 60
    assert more() == []                                                                    # toplamı aşınca istek atılmaz (başlangıç 100 >= 60)
    # Farnell: toplam ve sayfa
    got = []

    class G:
        def get(self, url, params=None, timeout=None):
            got.append(params)

            class R:
                status_code = 200

                def json(self_):
                    off = params["resultsSettings.offset"]
                    return {"keywordSearchReturn": {"numberOfResults": 232, "products": [{"sku": str(off + i)} for i in range(params["resultsSettings.numberOfResults"])]}}
            return R()
    monkeypatch.setattr(core.Api, "http", property(lambda self: G()))
    api2 = core.Api(dict(farnell_key="k"))
    monkeypatch.setattr(api2, "_throttle", lambda *a: None)
    assert len(api2.farnell_search("any:x", 0, 50)) == 50 and api2.farnell_total == 232
    nxt = core.farnell_more_loader(api2, "any:x")()
    assert got[-1]["resultsSettings.offset"] == 50 and nxt[0]["sku"] == "50"


def test_add_shows_the_lcsc_warning_in_the_confirmation_when_no_lcsc_number(fake, monkeypatch):
    import copy
    from conftest import fake_lcsc_result
    res = copy.deepcopy(fake_lcsc_result())
    res.pop("lcsc", None)                                  # LCSC'de bulunamadı
    res["mouser"] = {"ManufacturerPartNumber": "AB1", "MouserPartNumber": "81-AB1", "Manufacturer": "X", "Description": "d", "AvailabilityInStock": "5"}
    res["mpn"] = "AB1"
    fake["easyeda_enabled"] = True
    asked = []
    monkeypatch.setattr(service, "confirm_handler", lambda title, text, details: asked.append((title, text)) or False)
    out = service.preview_add(fake, "AB1", res=res)             # önizleme (dry_run) uyarı sormaz
    assert not asked
    try:
        refused = service.add_part(fake, "AB1", confirm=True, res=res)
    except service.ServiceError:
        refused = None
    assert asked and asked[0][0] == "LCSC uyarısı" and "bulunamadı" in asked[0][1]
    assert refused is None or refused.get("status") == "iptal" or not refused.get("written", True)
    monkeypatch.setattr(service, "confirm_handler", lambda title, text, details: True)           # kullanıcı kabul etti: eklenir
    r = service.add_part(fake, "AB1", confirm=True, res=res)
    assert r["symbol_name"]


def test_selection_list_can_be_researched_in_place_for_mouser_farnell_and_lcsc():
    """Pencerenin arama kutusu: opts.research(metin) listeyi (pencerenin döndüreceği ürün listesiyle aynı nesne) yerinde yeniler."""
    asked = []

    def run(pick, prods, research, dist_key, first_key):
        def choose(title, opts):
            assert opts.query == "ilk" and opts.research is not None and opts.products is not None
            before = opts.products
            opts.research("ikinci")
            assert opts.products is before and len(before) == 2 and before[0][first_key] == "YENI1" and len(opts) == 2
            asked.append(dist_key)
            return 1
        return pick(prods, "ilk", None, choose, [], show_all=True, research=research)
    mk = lambda key, n: [{key: f"{n}{i}", "stockNumber": 5, "AvailabilityInStock": "5", "MouserPartNumber": f"M{n}{i}", "sku": f"S{n}{i}",
                           "stock": {"level": 5}, "productCode": f"C{n}{i}"} for i in range(3)]
    new_m = [{"ManufacturerPartNumber": "YENI1", "MouserPartNumber": "M-1"}, {"ManufacturerPartNumber": "YENI2", "MouserPartNumber": "M-2"}]
    got = run(core.pick_mouser, mk("ManufacturerPartNumber", "a"), lambda q: (new_m, 99, None), "m", "ManufacturerPartNumber")
    assert got["ManufacturerPartNumber"] == "YENI2"
    new_f = [{"sku": "YENI1"}, {"sku": "YENI2"}]
    got = run(core.pick_farnell, mk("sku", "a"), lambda q: (new_f, 50, None), "f", "sku")
    assert got["sku"] == "YENI2"
    new_l = [{"productCode": "YENI1"}, {"productCode": "YENI2"}]
    got = run(core.pick_lcsc, mk("productCode", "a"), lambda q: (new_l, 7, None), "l", "productCode")
    assert got["productCode"] == "YENI2" and asked == ["m", "f", "l"]


def test_with_lcsc_can_be_a_callable_evaluated_after_the_choice():
    """GUI'de seçimden sonra 'EasyEDA dosyaları indirilsin mi?' cevabı Hayır ise LCSC'ye hiç bakılmaz: with_lcsc çağrılabilir."""
    class Api:
        def __init__(self):
            self.log = []

        def mouser_ok(self): return True
        def dk_ok(self): return False
        def farnell_ok(self): return False
        def lcsc_ok(self): return True

        def mouser_search(self, q, start=0):
            self.log.append("mouser")
            return [{"ManufacturerPartNumber": "AB1", "MouserPartNumber": "81-AB1", "Manufacturer": "X", "AvailabilityInStock": "5", "Description": "d"},
                    {"ManufacturerPartNumber": "AB2", "MouserPartNumber": "81-AB2", "Manufacturer": "X", "AvailabilityInStock": "5", "Description": "d"}]

        def lcsc_search(self, q):
            self.log.append("lcsc")
            return []
        mouser_total = 2
    choice = {"files": None}
    api = Api()
    res = core.search_part(api, "ab", "Otomatik", lambda t, o: 0, lambda s: None, only={"mouser"}, always_ask=True, abort_on_cancel=True,
                           with_lcsc=lambda: choice["files"] is not False)
    assert api.log == ["mouser", "lcsc"]                                  # cevap yok (None): LCSC de sorgulanır
    api2 = Api()

    def pick_no(title, opts):
        choice["files"] = False                                            # kullanıcı "Hayır" dedi
        return 0
    res = core.search_part(api2, "ab", "Otomatik", pick_no, lambda s: None, only={"mouser"}, always_ask=True, abort_on_cancel=True,
                           with_lcsc=lambda: choice["files"] is not False)
    assert api2.log == ["mouser"] and res["mouser"]                       # LCSC'ye hiç bakılmadı
    import pathlib
    gui = pathlib.Path(core.__file__).with_name("gui.py").read_text(encoding="utf-8")
    assert gui.count("_ask_files_after_pick(d)") == 1 and gui.count("_files_checkbox(bf)") == 1          # tek ürün penceresi
    assert 'get("_files")' in gui                                                                      # kayıtta cevap tekrar sorulmaz


def test_mouser_search_url_joins_manufacturer_and_part_number_with_an_encoded_slash():
    assert core.mouser_search_url("KYOCERA AVX", "12065A1R0BAT2A") == "https://www.mouser.de/en/c/?q=KYOCERA-AVX%2F12065A1R0BAT2A"
    assert core.mouser_search_url("Vishay / Vitramon", "VJ0402D1R0BXCAJ", {"mouser_site": "www.mouser.com/"}) == \
        "https://www.mouser.com/c/?q=Vishay-Vitramon%2FVJ0402D1R0BXCAJ"
    assert core.mouser_search_url("", "NE555") == "https://www.mouser.de/en/c/?q=NE555"
    assert core.dk_open_url("mouser", "12065A1R0BAT2A", None, "KYOCERA AVX").endswith("KYOCERA-AVX%2F12065A1R0BAT2A")


def test_candidate_model_keeps_each_source_list_separate_and_binds_a_pick_to_its_own_source():
    from ki_supply import candidates

    class Api:
        def dk_ok(self): return True
        def mouser_ok(self): return True
        def farnell_ok(self): return False
        def lcsc_ok(self): return True

        def dk_list(self, q, offset=0):
            return ([{"ManufacturerProductNumber": f"DK{offset + i}", "Manufacturer": {"Name": "M"}, "QuantityAvailable": 9 - i,
                      "ProductVariations": [{"DigiKeyProductNumber": f"DK{offset + i}-ND"}]} for i in range(2)], 4, True, [])

        def mouser_search(self, q, start=0):
            return [{"ManufacturerPartNumber": f"MO{start + i}", "MouserPartNumber": f"81-MO{start + i}", "Manufacturer": "X", "AvailabilityInStock": "5"}
                    for i in range(2)]
        mouser_total = 2
    api = Api()
    m = candidates.CandidateModel(api, "mouser", "1pF")
    m.search("1pF")
    assert [p["MouserPartNumber"] for p in m.state.products] == ["81-MO0", "81-MO1"]
    m.switch("digikey")                                                    # Mouser listesi kendi durumunda kalır
    assert m.state.products == [] and m.state.query == "1pF"                # yeni kaynakta aynı metin önerilir, liste boş
    m.search("1pF")
    assert m.pick(1).key == "digikey" and m.pick(1).ref == "DK1-ND"        # satır Digi-Key listesinden: kaynak Digi-Key
    assert m.load_more() == 2 and len(m.state.products) == 4                # Digi-Key ikinci sayfa
    m.switch("mouser")                                                      # Mouser'a dönünce eski liste kayıttan
    assert len(m.state.products) == 2 and m.pick(0).key == "mouser" and m.pick(0).ref == "81-MO0"
    assert len(m.states["digikey"].products) == 4                           # birbirini ezmedi
    locked = candidates.CandidateModel(api, "mouser", "x", locked=True)
    with pytest.raises(ValueError):
        locked.switch("digikey")
    assert locked.switch("mouser").key == "mouser" and not locked.available("farnell")


def test_mouser_datasheet_entry_opens_whatever_link_comes_pdf_or_web_page():
    m = {"ManufacturerPartNumber": "A", "MouserPartNumber": "81-A", "ProductDetailUrl": "https://www.mouser.de/ProductDetail/81-A",
         "DataSheetUrl": "https://www.mouser.de/datasheet/2/x.pdf"}
    assert core.candidate_info("Mouser", m)["datasheet"].endswith("x.pdf")
    m2 = dict(m, DataSheetUrl="")                                       # datasheet alanı boşsa ürün sayfası (web sayfası) açılır, gri kalmaz
    assert core.candidate_info("Mouser", m2)["datasheet"] == "https://www.mouser.de/ProductDetail/81-A"
    assert core.candidate_info("Mouser", dict(m, DataSheetUrl="https://x/y.html"))["datasheet"] == "https://x/y.html"          # süzme yok


def test_product_window_is_wired_to_the_list_button_and_individual_picks_keep_their_own_source():
    import pathlib
    gui = pathlib.Path(core.__file__).with_name("gui.py").read_text(encoding="utf-8")
    assert "self._product_window, model" in gui and "_finish_individual(" in gui and "candidates.CandidateModel(" in gui
    assert "res[\"pick\"] = model.pick(i)" in gui                                       # seçimin kaynağı satırın listesinden


def test_every_selection_flow_uses_the_single_product_window_with_a_locked_source_menu():
    import pathlib
    gui = pathlib.Path(core.__file__).with_name("gui.py").read_text(encoding="utf-8")
    assert "def _table_choose" not in gui and "tk.Listbox" in gui                       # eski ikinci pencere gitti (düz liste yalnız ürün olmayan sorular için)
    assert gui.count("def list_dialog") == 1 and "self._product_window(model, \"Ürün seçimi\")" in gui
    assert gui.count("candidates.CandidateModel(") == 3                                 # Liste görünümü (aktif), Digi-Key listesi ve Mouser/Farnell/LCSC (kilitli)
    assert gui.count("True, states=self._list_states_get()") == 2 and "False, states=self._list_states_get()" in gui


def test_list_view_does_not_search_by_itself():
    import pathlib
    gui = pathlib.Path(core.__file__).with_name("gui.py").read_text(encoding="utf-8")
    assert "d.after(50, do_search)" not in gui                  # açılışta kendiliğinden arama yok
    assert "else:\n                do_search()" not in gui          # kaynak değişince de kendiliğinden arama yok


def test_product_window_shows_a_moving_bar_while_searching():
    import pathlib
    gui = pathlib.Path(core.__file__).with_name("gui.py").read_text(encoding="utf-8")
    assert "wait_bar = ttk.Progressbar(head, mode=\"indeterminate\"" in gui and "wait_bar.start(12)" in gui
    assert "wait_bar.stop()" in gui and "wait_bar.pack_forget()" in gui


def test_same_product_does_not_query_lcsc_again_but_a_different_one_asks_in_the_gui():
    import pathlib
    gui = pathlib.Path(core.__file__).with_name("gui.py").read_text(encoding="utf-8")
    assert "def _lcsc_gate(self, res)" in gui and "mpn_key(prev.get(\"mpn\")) == mpn_key(res.get(\"mpn\"))" in gui
    assert gui.count("with_lcsc=self._lcsc_gate") == 3 and "replace_lcsc" not in gui or "_refresh_lcsc" in gui
    from ki_supply import browser
    prev = {"mpn": "AB1", "mouser": {"x": 1}, "lcsc": {"productCode": "C1"}, "notes": []}
    new = {"mpn": "AB2", "dk": {"y": 2}, "lcsc": {"productCode": "C2"}, "notes": []}
    kept = browser.merge_results(prev, new, {"dk"}, lambda a, b: True)
    assert kept["lcsc"]["productCode"] == "C1"                                                   # varsayılan: ekrandaki LCSC verisi kalır
    swapped = browser.merge_results(prev, new, {"dk"}, lambda a, b: True, replace_lcsc=True)
    assert swapped["lcsc"]["productCode"] == "C2"                                                # kullanıcı 'yenilensin' dedi


def test_a_different_part_asks_only_one_question_in_the_gui():
    import pathlib
    gui = pathlib.Path(core.__file__).with_name("gui.py").read_text(encoding="utf-8")
    assert "def _ask_choice(self, title, text, labels)" in gui and "self._mismatch_choice = (\"keep\", \"refresh\", \"new\")[i]" in gui
    assert "return choice != \"new\"" in gui                                      # birleştirme sorusu, kapıda verilen cevabı kullanır


def test_mpn_from_name_takes_the_end_of_the_symbol_name_and_verifies_it_at_a_distributor():
    class Api:
        def __init__(self):
            self.log = []

        def mouser_ok(self): return False
        def farnell_ok(self): return False
        def lcsc_ok(self): return False
        def dk_ok(self): return True

        def dk_keyword(self, q):
            self.log.append(q)
            known = {"FRC0402J103 TS": "FRC0402J103 TS", "VJ0402D1R0BXCAJ": "VJ0402D1R0BXCAJ"}
            return [{"ManufacturerProductNumber": known[q], "Manufacturer": {"Name": "X"}, "QuantityAvailable": 5,
                     "ProductVariations": [{"DigiKeyProductNumber": "1-ND"}]}] if q in known else []
    api = Api()
    assert core.mpn_from_name(api, "CAP CER 1PF 200V C0G/NP0 0402 VJ0402D1R0BXCAJ", ["Digikey"]) == ("VJ0402D1R0BXCAJ", "Digikey")
    assert api.log == ["VJ0402D1R0BXCAJ"]                                         # ilk aday (son sözcük) tuttu: başka sorgu yok
    api2 = Api()
    assert core.mpn_from_name(api2, "RES 10K 0402 FRC0402J103 TS", ["Digikey"]) == ("FRC0402J103 TS", "Digikey")      # boşluklu numara: son iki sözcük
    assert api2.log == ["TS", "FRC0402J103 TS"]
    assert core.mpn_from_name(Api(), "ADI BIR SEMBOL", ["Digikey"]) == ("", "")                                        # hiçbir aday doğrulanmadı


def test_command_is_called_add_distributors_and_fill_is_gone():
    from ki_supply import cli
    assert "add-distributors" in cli.COMMANDS and "fill" not in cli.COMMANDS


def test_mcp_report_fixes_single_result_cache_backups_and_fetch_rules(env, monkeypatch):
    """Ajan raporundan (02.12.2026): tek sonuç özet verir, aynı arama araya başka aramalar girse de kayıttan gelir, yuva araçlarının
    yedekleri zaman damgalıdır, 3D model tek başına istenemez, Digi-Key sipariş numarası liste ve özette aynıdır."""
    from ki_supply import ops, state
    items = {"a": [{"manufacturer": "X", "mpn": "P1", "stock": 5, "description": "d", "ref": "R1"}],
             "b": [{"manufacturer": "X", "mpn": "P2", "stock": 5, "description": "d", "ref": "R2"},
                   {"manufacturer": "Y", "mpn": "P3", "stock": 5, "description": "d", "ref": "R3"}]}
    calls = []

    def cands(cfg, text, offset=0, distributor=None):
        calls.append(text)
        return {"source": "LCSC", "items": list(items[text]), "total": len(items[text]), "has_more": False}
    monkeypatch.setattr(service, "search_candidates", cands)
    monkeypatch.setattr(service, "search_part", lambda cfg, q, d=None, prev=None: {"mpn": q, "found_in": ["LCSC"]})
    monkeypatch.setattr(core.Api, "lcsc_ok", lambda self: True)
    one = ops.search(env, "a")
    assert one["mpn"] == "R1" and "results" not in one                       # tek sonuç: özet (sipariş numarasıyla çözüldü)
    first = ops.search(env, "b")
    assert first["count"] == 2 and not first["from_cache"]
    ops.search(env, "c" if False else "a")
    again = ops.search(env, "b")                                             # önbellek yok: yeniden sorulur (Adem kararı)
    assert again["from_cache"] is False and calls == ["a", "b", "a", "b"]
    assert len(state.load().get("search_cache", {})) <= 5
    with pytest.raises(service.ServiceError):
        service.fetch_files(dict(env, easyeda_enabled=True), "ID9", None, ["model"], False)
    import time as _t
    p = env["library"] + ".test"
    open(p, "w").write("x")
    b1, b2 = service.stamped_backup(p), service.stamped_backup(p)
    assert b1 == b2 == str(p) + ".bak"                                     # tek yedek, üstüne yazılır
    pk = {"ManufacturerProductNumber": "M", "Manufacturer": {"Name": "X"}, "QuantityAvailable": 1,
          "ProductVariations": [{"DigiKeyProductNumber": "1-ND", "PackageType": {"Name": "Tape & Reel"}},
                                {"DigiKeyProductNumber": "2-ND", "PackageType": {"Name": "Cut Tape"}}]}
    assert core.candidate_info("Digi-Key", pk)["order"] == core.choose_variation(pk) == "2-ND"        # liste ve özet aynı numara


def test_project_write_reports_created_files_and_how_to_use_the_project_with_read_tools(fake, home):
    from ki_supply import ops
    prev = ops.add_parts(dict(fake), ["C25804"], dry_run=True, project_dir="Desktop/Rapor")
    assert prev["project"]["will_create"] and "created" not in prev["project"] and "use_with_read_tools" not in prev["project"]
    o = ops.add_parts(dict(fake), ["C25804"], project_dir="Desktop/Rapor")
    assert o["project"]["created"] and "will_create" not in o["project"]                      # yazdıktan sonra 'oluşturulacak' denmez
    assert "set_local_library_path" in o["project"]["use_with_read_tools"] and "Rapor" in o["project"]["use_with_read_tools"]


def test_add_parts_warns_when_lcsc_was_not_found(fake, monkeypatch):
    import copy
    from ki_supply import ops
    from conftest import fake_lcsc_result
    res = copy.deepcopy(fake_lcsc_result())
    res.pop("lcsc", None)
    res["mouser"] = {"ManufacturerPartNumber": "AB1", "MouserPartNumber": "81-AB1", "Manufacturer": "X", "Description": "d", "AvailabilityInStock": "5"}
    res["mpn"] = "AB1"
    monkeypatch.setattr(service, "_search", lambda cfg, mpn, d=None, lcsc=True: copy.deepcopy(res))
    fake["easyeda_enabled"] = False                                   # dosya indirme kapalı olsa da LCSC'nin bulunamadığı bildirilir
    o = ops.add_parts(fake, ["AB1"], model=True)                     # model artık kendiliğinden inmez: açıkça istendi
    assert o["results"][0]["status"] == "eklendi" and any("LCSC" in w for w in o["results"][0]["warnings"])


def test_a_single_item_list_returns_the_summary(env, monkeypatch):
    from ki_supply import ops
    monkeypatch.setattr(core.Api, "lcsc_ok", lambda self: True)
    monkeypatch.setattr(service, "search_candidates", lambda cfg, text, offset=0, distributor=None: {
        "source": "Digi-Key", "items": [{"manufacturer": "X", "mpn": "P1", "stock": 1, "description": "d", "ref": "R1"}],
        "total": 1, "has_more": False})
    monkeypatch.setattr(service, "search_part", lambda cfg, q, d=None, prev=None: {"mpn": q, "found_in": ["LCSC"]})
    assert ops.search(env, "tek")["mpn"] == "R1"                  # tek ürünlük liste: doğrudan özet


def test_read_tools_can_use_a_project_directory_without_changing_the_active_library(fake, home):
    from ki_supply import ops
    ops.add_parts(dict(fake), ["C25804"], project_dir="Desktop/OkuProje")
    cfg = ops.cfg_for_project(dict(fake), "Desktop/OkuProje")
    assert cfg["library"].endswith("OkuProje.kicad_sym") and cfg["library"] != fake["library"]
    listed = ops.list_parts(cfg)
    assert listed["count"] == 1 and listed["library"].endswith("OkuProje.kicad_sym")
    g = ops.get_field(cfg, "1")
    assert g["id"] == 1 and "OkuProje" in g["library"]
    # proje yokken ayardaki kütüphane etkilenmez: ayrı bir çağrıda eski ayar kalır
    assert not ops.list_parts(dict(fake)).get("count")


def test_mcp_tools_and_cli_accept_project_dir():
    import pathlib
    srv = pathlib.Path(core.__file__).with_name("server.py").read_text(encoding="utf-8")
    for tool in ("list_parts", "get_field", "fetch_files", "verify_symbol", "find_in_library", "remove_symbol", "list_footprints"):
        seg = srv[srv.index(f"def {tool}("):]
        assert "project_dir: str" in seg.split("\n")[0] or "project_dir: str" in seg.split('"""')[0], tool
    cli_src = pathlib.Path(core.__file__).with_name("cli.py").read_text(encoding="utf-8")
    assert "def cfg_for_project" not in cli_src and "ops.cfg_for_project(cfg, pd)" in cli_src


def test_add_parts_reports_every_configured_distributor_that_did_not_have_the_part(fake, monkeypatch):
    import copy
    from ki_supply import ops
    from conftest import fake_lcsc_result
    res = copy.deepcopy(fake_lcsc_result())
    monkeypatch.setattr(service, "_search", lambda cfg, mpn, d=None, lcsc=True: copy.deepcopy(res))
    for k in ("mouser_ok", "dk_ok", "farnell_ok", "lcsc_ok"):
        monkeypatch.setattr(core.Api, k, lambda self: True)
    fake["easyeda_enabled"] = False
    o = ops.add_parts(fake, ["C25804"])
    r = o["results"][0]
    assert r["status"] == "eklendi" and "missing_distributors" not in r
    assert any("bulunamadı; yuva" in w for w in r.get("warnings", []))             # Mouser/Digi-Key/Farnell sonuçta yok: uyarı


def test_missing_distributor_warning_only_covers_distributors_that_were_actually_queried(fake, monkeypatch):
    """Ajan testi: distributor=lcsc bireysel aramasından kalan sonuçla add_parts, hiç sorgulanmayan Mouser/Digi-Key/Farnell için 'bulunamadı' diyordu."""
    import copy
    from ki_supply import browser, ops
    from conftest import fake_lcsc_result
    res = copy.deepcopy(fake_lcsc_result())
    res["_only"] = ["lcsc"]                                             # bireysel LCSC araması: yalnız LCSC sorgulandı
    monkeypatch.setattr(service, "_search", lambda cfg, mpn, d=None, lcsc=True: copy.deepcopy(res))
    for k in ("mouser_ok", "dk_ok", "farnell_ok", "lcsc_ok"):
        monkeypatch.setattr(core.Api, k, lambda self: True)
    fake["easyeda_enabled"] = False
    o = ops.add_parts(fake, ["C25804"])
    assert not any("bulunamadı; yuva" in w for w in o["results"][0].get("warnings", []))        # sorgulanmayanlar için uyarı yok
    prev = {"mpn": "A", "mouser": {"x": 1}, "notes": [], "_only": ["mouser"]}
    new = {"mpn": "A", "farnell": {"y": 1}, "notes": [], "_only": ["farnell"]}
    assert browser.merge_results(prev, new, {"farnell"}, None)["_only"] == ["farnell", "mouser"]  # sorgulananlar birleşir
    auto = {"mpn": "A", "mouser": {"x": 1}, "notes": [], "_only": []}
    assert not browser.merge_results(auto, new, {"farnell"}, None).get("_only")                 # önceki otomatikse hepsi sorgulanmıştı


class _EvalBoardApi(_PrioApi):
    """Digi-Key'de 'CH340G' için birebir eşleşme yok; tek sonuç bir değerlendirme kartı (TEL0070)."""

    def dk_keyword(self, kw):
        self.log.append(("dk", kw))
        if kw == "CH340G":
            return [{"ManufacturerProductNumber": "TEL0070", "Description": {"ProductDescription": "CH340G eval board"},
                     "ProductVariations": [{"DigiKeyProductNumber": "1738-1062-ND"}], "Manufacturer": {"Name": "DFRobot"}}]
        return super().dk_keyword(kw)

    def mouser_search(self, pn):
        return [] if pn == "CH340G" else super().mouser_search(pn)

    def farnell_search(self, term):
        return [] if term.endswith("CH340G") else super().farnell_search(term)


def test_search_skips_inexact_single_candidate_and_finds_exact_chip_at_lcsc(env, monkeypatch):
    """Canlı bulgu: 'add CH340G' Digi-Key'in tek (birebir olmayan) sonucunu, TEL0070 değerlendirme kartını, yazacaktı. Artık sıradaki
    distribütöre geçer; LCSC'de birebir eşleşen çip varsa onu kullanır, hiçbirinde yoksa en yakın adayı söyleyerek durur."""
    log = []

    class Api(_EvalBoardApi):
        def lcsc_search(self, term):
            return [{"productCode": "C14267", "productModel": "CH340G", "brandNameEn": "WCH", "stockNumber": 30118,
                     "productIntroEn": "USB to Serial Chip CH340"}] if term == "CH340G" else []
    monkeypatch.setattr(service, "_api", lambda cfg: Api(log))
    env["dist_order"] = ["Digikey", "Mouser", "Farnell", "LCSC"]
    res = service._search(env, "CH340G")
    assert res["mpn"] == "CH340G" and res["lcsc"]["productCode"] == "C14267" and not res.get("dk")
    assert any("TEL0070" in n and "birebir" in n for n in res["notes"])         # atlanan aday notlarda
    monkeypatch.setattr(service, "_api", lambda cfg: _EvalBoardApi(log))          # hiçbirinde birebir yok
    with pytest.raises(service.ServiceError) as e:
        service._search(env, "CH340G")
    assert "TEL0070" in str(e.value) and "birebir" in str(e.value)
    assert service._search(env, "NE555DR")["mpn"] == "NE555DR"                    # birebir eşleşen aramalar eskisi gibi çalışır


class _OutOfStockApi(_PrioApi):
    """BME280: Digi-Key'in stok listesinde yalnız bir modül var; tam eşleşen çip stokta değil (yalnız filtresiz sorguda çıkar)."""

    def dk_list(self, kw, offset=0):
        self.log.append(("dk_list", kw))
        mod = {"ManufacturerProductNumber": "2652", "Description": {"ProductDescription": "BME280 eval board"},
               "ProductVariations": [{"DigiKeyProductNumber": "1528-2652-ND"}], "Manufacturer": {"Name": "Adafruit"}, "QuantityAvailable": 3161}
        return [mod], 1, True, 0

    def dk_keyword(self, kw):
        self.log.append(("dk", kw))
        return [{"ManufacturerProductNumber": "BME280", "Description": {"ProductDescription": "SENSOR"}, "QuantityAvailable": 0,
                 "ProductVariations": [{"DigiKeyProductNumber": "828-1063-1-ND"}], "Manufacturer": {"Name": "Bosch Sensortec"}}]


def test_text_search_lists_exact_mpn_even_when_out_of_stock(env, monkeypatch):
    """Canlı bulgu: 'search BME280' yalnız stoktaki modülü (2652) gösteriyordu; stoksuz BME280 çipi listeye hiç girmiyordu."""
    log = []
    monkeypatch.setattr(core, "Api", lambda cfg: _OutOfStockApi(log))
    env["dist_order"] = ["Digikey", "Mouser", "LCSC", "Farnell"]
    cand = service.search_candidates(env, "BME280")
    assert [i["mpn"] for i in cand["items"]] == ["BME280", "2652"] and cand["items"][0]["stock"] == 0 and cand["total"] == 2
    cand = service.search_candidates(env, "BME280 sensor")                          # boşluklu metinde ek sorgu yok
    assert [i["mpn"] for i in cand["items"]] == ["2652"]
    cand = service.search_candidates(env, "BME280", distributor="digikey")           # Yalnız Digi-Key: aynı kural
    assert [i["mpn"] for i in cand["items"]] == ["BME280", "2652"] and cand["source"] == "Digi-Key"


def test_only_digikey_search_finds_exact_mpn_with_no_stock_at_all(env, monkeypatch):
    """Canlı bulgu: 'search S9S08SG16E1MTGR' + Yalnız Digi-Key 'sonuç yok' diyordu; stok filtreli liste boş, filtresiz sorguda birebir eşleşme var."""
    log = []

    class Api(_OutOfStockApi):
        def dk_list(self, kw, offset=0):
            return [], 0, True, 0

        def dk_keyword(self, kw):
            return [{"ManufacturerProductNumber": "S9S08SG16E1MTGR", "Description": {"ProductDescription": "IC MCU 8BIT"},
                     "QuantityAvailable": None, "ProductVariations": [{"DigiKeyProductNumber": "S9S08SG16E1MTGR-ND"}],
                     "Manufacturer": {"Name": "NXP USA Inc."}}]
    monkeypatch.setattr(core, "Api", lambda cfg: Api(log))
    cand = service.search_candidates(env, "S9S08SG16E1MTGR", distributor="digikey")
    assert [i["mpn"] for i in cand["items"]] == ["S9S08SG16E1MTGR"] and cand["total"] == 1


def test_text_search_inexact_digikey_single_result_falls_through_to_lcsc_chip(env, monkeypatch):
    """'search CH340G' (otomatik): Digi-Key'in tek sonucu TEL0070 kartı; birebir eşleşen CH340G çipi LCSC'de varsa özet o çip olur,
    hiçbirinde yoksa Digi-Key'in en yakın adayı yine gösterilir."""
    log = []

    class Api(_EvalBoardApi):
        chip = True

        def dk_list(self, kw, offset=0):
            self.log.append(("dk_list", kw))
            return [{"ManufacturerProductNumber": "TEL0070", "Description": {"ProductDescription": "CH340G eval board"},
                     "ProductVariations": [{"DigiKeyProductNumber": "1738-1062-ND"}], "Manufacturer": {"Name": "DFRobot"},
                     "QuantityAvailable": 11}], 1, True, 0

        def lcsc_search(self, term):
            return [{"productCode": "C14267", "productModel": "CH340G", "brandNameEn": "WCH", "stockNumber": 30118,
                     "productIntroEn": "USB to Serial Chip CH340"}] if self.chip and term == "CH340G" else []
    api = Api(log)
    monkeypatch.setattr(core, "Api", lambda cfg: api)
    env["dist_order"] = ["Digikey", "Mouser", "Farnell", "LCSC"]
    cand = service.search_candidates(env, "CH340G")
    assert "summary" in cand and cand["summary"]["found_in"] == ["LCSC"]
    api.chip = False
    cand = service.search_candidates(env, "CH340G")
    assert cand["source"] == "Digi-Key" and [i["mpn"] for i in cand["items"]] == ["TEL0070"]


def test_symbol_name_is_not_taken_from_an_inexact_digikey_record():
    """Canlı bulgu: 'Yalnız LCSC' aramasında sembol adı Digi-Key kaydından alınıyordu; CH340G için bu TEL0070 değerlendirme kartının adıydı."""
    notes = []
    got = core.lookup_name_source(_EvalBoardApi([]), "Digikey", "CH340G", None, notes)
    assert got is None and any("bulunamadı" in n and "Digi-Key" in n for n in notes)


class _IndepApi:
    """Mouser'da NE555P var; LCSC'de iki birebir aday (TI ve başka üretici) ya da tek aday olabilir."""
    lcsc_two = True

    def __init__(self, log):
        self.log = log

    def mouser_ok(self): return True
    def dk_ok(self): return True
    def farnell_ok(self): return True
    def lcsc_ok(self): return True

    def mouser_search(self, pn):
        self.log.append("mouser")
        return [{"MouserPartNumber": "595-NE555P", "ManufacturerPartNumber": "NE555P", "Manufacturer": "Texas Instruments", "Description": "Timer"}]

    def dk_keyword(self, kw):
        self.log.append("dk")
        return []

    def farnell_search(self, term):
        self.log.append("farnell")
        return []

    def lcsc_search(self, term):
        self.log.append("lcsc")
        a = {"productCode": "C100", "productModel": "NE555P", "brandNameEn": "Texas Instruments", "stockNumber": 10,
             "productIntroEn": "Timer"}
        b = {"productCode": "C200", "productModel": "NE555P", "brandNameEn": "Other Maker", "stockNumber": 20, "productIntroEn": "Timer"}
        return [a, b] if self.lcsc_two else [a]

    def lcsc_detail(self, code):
        self.log.append("lcsc_detail")
        return {"productCode": code, "productModel": "NE555P", "brandNameEn": "Texas Instruments", "stockNumber": 10, "productIntroEn": "Timer",
                "productNameEn": "Timer"}


def test_individual_add_is_independent_and_model_finds_lcsc_by_rule(env, monkeypatch):
    """add --distributor mouser yalnız Mouser'ı doldurur (LCSC'ye gidilmez, dosya inmez); --model istenince LCSC ürünü kurallı temin edilir:
    üretici ipucuyla tek eşleşme otomatik, belirsizse seçim gerekir; LCSC verisi yuvaya yalnız istenirse girer."""
    from ki_supply import ops
    log = []
    api = _IndepApi(log)
    monkeypatch.setattr(core, "Api", lambda cfg: api)
    monkeypatch.setattr(service, "_download_easyeda", lambda lcsc, ui: (None, None))
    cfg = dict(env, easyeda_enabled=True)
    o = ops.add_parts(cfg, ["NE555P"], distributor="mouser", dry_run=True)
    assert log == ["mouser"] and o["results"][0]["status"] == "yazılabilir"              # LCSC'ye gidilmedi
    assert "add_model ID" in o["results"][0]["hint"] and not o["results"][0].get("warnings")
    log.clear()
    o = ops.add_parts(cfg, ["NE555P"], distributor="mouser", dry_run=True, model=True)   # iki LCSC adayı, üretici ipucu TI'yi ayırır
    assert "lcsc" in log and o["results"][0]["status"] == "yazılabilir"
    api.lcsc_two = False
    log.clear()
    o = ops.add_parts(cfg, ["NE555P"], distributor="mouser", dry_run=False, model=True, library=None, lcsc_slot=False)
    assert o["results"][0]["status"] == "eklendi"
    text = open(cfg["library"], encoding="utf-8").read()
    assert "595-NE555P" in text and "C100" not in text                                   # LCSC kodu yuvaya yazılmadı (yalnız indirme için)
    ops.add_parts(cfg, ["NE555P"], distributor="mouser", dry_run=False, model=True, on_duplicate="overwrite", lcsc_slot=True)
    assert "C100" in open(cfg["library"], encoding="utf-8").read()                       # lcsc_slot=True: LCSC verisi yuvaya girdi


def test_model_with_several_exact_lcsc_candidates_needs_a_choice(env, monkeypatch):
    from ki_supply import ops
    log = []
    api = _IndepApi(log)
    api.lcsc_two = True
    api.lcsc_search = lambda term: [  # iki üretici, ipucu (Mouser: Texas Instruments) ikisini de eşleştirmez -> belirsiz
        {"productCode": "C300", "productModel": "NE555P", "brandNameEn": "Maker A", "stockNumber": 10, "productIntroEn": "Timer"},
        {"productCode": "C400", "productModel": "NE555P", "brandNameEn": "Maker B", "stockNumber": 20, "productIntroEn": "Timer"}]
    monkeypatch.setattr(core, "Api", lambda cfg: api)
    monkeypatch.setattr(service, "_download_easyeda", lambda lcsc, ui: (None, None))
    cfg = dict(env, easyeda_enabled=True)
    o = ops.add_parts(cfg, ["NE555P"], distributor="mouser", dry_run=True, model=True)
    r = o["results"][0]
    assert r["status"] == "seçim gerekli" and [c["lcsc"] for c in r["candidates"]] == ["C300", "C400"]     # sessiz seçim yok
    o = ops.add_parts(cfg, ["NE555P"], distributor="mouser", dry_run=True, model=True, lcsc="C400")
    assert o["results"][0]["status"] == "yazılabilir"


class _BoardEverywhereApi(_EvalBoardApi):
    """Canlı log (CH340G): Digi-Key'de tek kart, Mouser'da da birden çok birebir olmayan kart; çip yalnız LCSC'de."""
    chip = True

    def mouser_search(self, pn):
        if pn == "CH340G":
            return [{"MouserPartNumber": "426-TEL0070", "ManufacturerPartNumber": "TEL0070", "Manufacturer": "DFRobot", "Description": "board"},
                    {"MouserPartNumber": "485-2652", "ManufacturerPartNumber": "2652", "Manufacturer": "Adafruit", "Description": "board"}]
        return super().mouser_search(pn)

    def lcsc_search(self, term):
        return [{"productCode": "C14267", "productModel": "CH340G", "brandNameEn": "WCH", "stockNumber": 30118,
                 "productIntroEn": "USB to Serial Chip CH340"}] if self.chip and term == "CH340G" else []


def test_inexact_candidates_at_several_distributors_are_skipped_until_lcsc_exact_chip(env, monkeypatch):
    log = []
    api = _BoardEverywhereApi(log)
    monkeypatch.setattr(service, "_api", lambda cfg: api)
    env["dist_order"] = ["Digikey", "Mouser", "Farnell", "LCSC"]
    res = service._search(env, "CH340G")
    assert res["mpn"] == "CH340G" and res["lcsc"]["productCode"] == "C14267" and not res.get("mouser") and not res.get("dk")
    assert any("onayı gerektiren ya da birebir olmayan adaylar" in n for n in res["notes"])
    api.chip = False                                    # çip hiçbir yerde yok: en yakın aday söylenerek durur
    with pytest.raises(service.ChoiceError) as e:
        service._search(env, "CH340G")
    assert "birebir" in str(e.value) and "TEL0070" in str(e.value)


def test_unrelated_lcsc_fuzzy_matches_count_as_not_found(env, monkeypatch):
    """Canlı log: uydurma numara için LCSC 40+ alakasız ürün (Molex, Seiko) listeliyordu; artık 'bulunamadı'."""
    log = []

    class Api(_PrioApi):
        def mouser_search(self, pn): return []
        def dk_keyword(self, kw): return []
        def farnell_search(self, term): return []
        def lcsc_search(self, term):
            return [{"productCode": "C1", "productModel": "99990987", "brandNameEn": "MOLEX", "stockNumber": 1},
                    {"productCode": "C2", "productModel": "SG-8101CB", "brandNameEn": "Seiko", "stockNumber": 0}]
    monkeypatch.setattr(service, "_api", lambda cfg: Api(log))
    with pytest.raises(service.ServiceError) as e:
        service._search(env, "XQZ-NOTAPART-9999")
    assert not isinstance(e.value, service.ChoiceNeeded)
    assert "bulunamadı" in str(e.value)


def test_add_to_symbol_id_searches_the_symbols_own_number_not_a_stale_last_part(env, monkeypatch):
    """Canlı log: add 1 --distributor lcsc --lcsc C7593, günler önceki son seçilen parçayı (kondansatör) aradı ve numara farkından düştü."""
    from ki_supply import ops, state
    st = state.load()
    st["last_part"] = {"mpn": "STALE_CAP_PART", "distributor": "lcsc"}
    state.save(st)
    seen = []
    monkeypatch.setattr(service, "add_distributor", lambda cfg, q, dkey, number, *a, **k: seen.append(number) or {"filled": [], "notes": [], "written": False})
    ops.add_to_symbols(env, ["1"], "lcsc", False, dry_run=True, lcsc="C7593")
    ops.add_to_symbols(env, ["1"], "lcsc", False, dry_run=True)
    ops.add_distributor(env, "1", "lcsc", dry_run=True)                                # plain add-distributor: belgelenmiş son-parça kuralı sürer
    assert seen == ["C7593", None, "STALE_CAP_PART"]


def test_symbol_without_pins_does_not_count_as_a_drawing():
    pinless = '(kicad_symbol_lib (symbol "X" (symbol "X_0_1" (rectangle (start 0 0) (end 1 1)))))'
    pinned = '(kicad_symbol_lib (symbol "X" (symbol "X_1_1" (pin passive line (at 0 0 0) (length 2) (name "A") (number "1")))))'
    assert service._symbol_has_drawing(pinless, "X") is False and service._symbol_has_drawing(pinned, "X") is True


def test_custom_name_source_uses_only_the_manufacturer_number():
    res = fake_lcsc_result()
    res["mpn"] = "0603WAF1002T5E"
    name, _v, _t = core.build_values(res, None, core.CUSTOM_NAME)
    assert name == "0603WAF1002T5E"                                           # ad hiçbir distribütör açıklamasından üretilmez
    assert core.name_source({"name_source": "custom"}) == core.CUSTOM_NAME and core.name_source({"name_source": "Özel"}) == core.CUSTOM_NAME
    assert core.name_source({"name_source": "mouser"}) == "Mouser" and core.name_source({}) == "Digikey"


def test_add_distributor_offers_symbol_rename_and_applies_it_only_when_asked(fake, monkeypatch):
    """CLI isteği: yuva doldurulunca sembol adı o distribütörün kaydına göre güncellensin mi? Varsayılan cevap, o distribütör ad kaynağıysa evet;
    sorulamıyorsa (betik, MCP) değişmez. Şema bağlantıları güncellenmediği için çıktı bunu söyler."""
    service.add_part(fake, "C25804", confirm=True)
    nm = service.read_symbol(fake, "C25804")["symbol"]
    monkeypatch.setattr(service, "_search", lambda cfg, mpn, d=None, lcsc=None: _mouser_res())
    out = service.add_distributor(fake, nm, "mouser", confirm=True, easyeda=False)                 # sorulamıyor: değişmez
    assert out["rename"]["applied"] is False and "--rename-symbol" in out["rename"]["hint"] and out["symbol"] == nm
    new = out["rename"]["to"]
    assert new != nm and "0603WAF1002T5E" in new
    service.remove_distributor(fake, nm, "mouser", confirm=True)
    asked = []
    monkeypatch.setattr(service, "rename_handler", lambda old, newn, default: asked.append((old, newn, default)) or False)
    out = service.add_distributor(fake, nm, "mouser", confirm=True, easyeda=False)                 # terminalde sorulur, hayır denir
    assert asked == [(nm, new, False)] and out["rename"]["applied"] is False                       # ad kaynağı Mouser değil: varsayılan hayır
    service.remove_distributor(fake, nm, "mouser", confirm=True)
    fake["name_source"] = "Mouser"
    asked.clear()
    monkeypatch.setattr(service, "rename_handler", lambda old, newn, default: asked.append(default) or default)   # Enter = varsayılan
    out = service.add_distributor(fake, nm, "mouser", confirm=True, easyeda=False)
    assert asked == [True] and out["rename"]["applied"] is True and out["symbol"] == new and "bağlantıları" in out["rename"]["warning"]
    names = core.library_symbol_names(fake["library"])
    assert new in names and nm not in names                                                         # eski ad gitti, sembol çoğalmadı
    service.remove_distributor(fake, new, "mouser", confirm=True)
    out = service.add_distributor(fake, new, "mouser", confirm=True, easyeda=False, rename=True)    # açık bayrak: sormadan
    assert "rename" not in out                                                                       # ad zaten bu kayda göre: öneri yok


def test_custom_field_create_visibility_and_remove(fake):
    service.add_part(fake, "C25804", confirm=True)
    o = service.update_symbol_field(fake, "C25804", "Notlar", "deneme", confirm=True)
    assert o["written"] and o["created"]
    text = open(fake["library"], encoding="utf-8").read()
    assert '(property "Notlar" "deneme"' in text and core.parse_sexpr(text)
    assert service.read_symbol(fake, "C25804")["custom_fields"] == {"Notlar": "deneme"}
    seg = text[text.index('(property "Notlar"'):]
    assert "(hide yes)" in seg.split("(effects")[0]                                   # yeni özel alan gizli başlar
    service.update_symbol_field(fake, "C25804", "notlar", "deneme", confirm=True, visible=True)
    seg = open(fake["library"], encoding="utf-8").read()
    seg = seg[seg.index('(property "Notlar"'):]
    assert "(hide yes)" not in seg.split("(effects")[0]
    service.update_symbol_field(fake, "C25804", "Notlar", "deneme", confirm=True, visible=False)
    seg = open(fake["library"], encoding="utf-8").read()
    assert "(hide yes)" in seg[seg.index('(property "Notlar"'):].split("(effects")[0]
    for protected in ("Reference", "Value", "Footprint", "Datasheet", "Description"):
        with pytest.raises(service.ServiceError):
            service.remove_field(fake, "C25804", protected, confirm=True)
    assert service.remove_field(fake, "C25804", "Notlar")["removed"] is False
    assert service.remove_field(fake, "C25804", "Notlar", confirm=True)["removed"]
    text = open(fake["library"], encoding="utf-8").read()
    assert "Notlar" not in text and core.parse_sexpr(text)
    with pytest.raises(service.ServiceError):
        service.remove_field(fake, "C25804", "Notlar", confirm=True)


def test_only_x_search_with_a_single_inexact_result_keeps_the_staged_part(env, monkeypatch):
    """Canlı bulgu: STM32C071G8U6N bellekteyken 'Yalnız LCSC' tek sonuç olarak STM32G071G8U6N getirdi; özet açılıp yeni parça başlıyordu."""
    from ki_supply import ops, state
    st = state.load()
    st["last_part"] = {"mpn": "STM32C071G8U6N", "distributor": ""}
    state.save(st)
    monkeypatch.setattr(service, "search_candidates", lambda cfg, text, offset=0, distributor=None: {
        "source": "LCSC", "items": [{"manufacturer": "ST", "mpn": "STM32G071G8U6N", "stock": 2093, "description": "MCU", "ref": "C707495"}],
        "total": 1, "has_more": False})
    called = []
    monkeypatch.setattr(service, "search_part", lambda *a, **k: called.append(a) or {"mpn": "x"})
    with pytest.raises(service.ServiceError) as e:
        ops.search(env, "STM32C071G8U6N", "lcsc", refresh=True)
    assert "birebir" in str(e.value) and "STM32G071G8U6N" in str(e.value) and called == []
    assert state.load()["last_part"]["mpn"] == "STM32C071G8U6N"


def test_model_for_a_symbol_without_distributors_needs_an_lcsc_search_first(fake, tmp_path, monkeypatch):
    """Adem kararı (04.12.2026): sembolde hiç distribütör yoksa model için LCSC'de kendiliğinden aranmaz. Terminalde tek soru:
    'EasyEDA, LCSC ürün kodu ile aranır. LCSC distribütör olarak da eklensin mi?' e = ara + yuva, h = ara, yalnız model, Enter = iptal."""
    fake["easyeda_enabled"] = False
    service.add_part(fake, "C25804", library="nod", confirm=True)
    fake["easyeda_enabled"] = True
    name = next(iter(core.library_symbol_names(service.resolve_library(fake, "nod"))))
    for sl in core.DIST_SLOTS:
        service.update_symbol_field(fake, name, sl[1], "", "nod", confirm=True)
    dl = tmp_path / "dl"
    dl.mkdir()
    (dl / "TESTFP.kicad_mod").write_text(FP_TEXT, encoding="utf-8")
    ee = {"sym": "", "fp": str(dl / "TESTFP.kicad_mod"), "fp_name": "TESTFP", "model": "", "gfx": None}
    searched, slots = [], []
    monkeypatch.setattr(service, "_ensure_lcsc", lambda cfg, res, mpn=None: searched.append(mpn) or {"productCode": "C25804"})
    monkeypatch.setattr(service, "_download_easyeda", lambda lcsc, ui: (ee, None))
    monkeypatch.setattr(service, "add_distributor", lambda cfg, nm, d, num, *a, **k: slots.append((d, num)) or {"filled": [d]})
    monkeypatch.setattr(service, "lcsc_search_handler", None)
    with pytest.raises(service.ServiceError) as e:                                     # betik/MCP: aranmaz, yol gösterilir
        service.fetch_files(fake, name, "nod", None, True)
    assert "hiç distribütör yok" in str(e.value) and "Yalnız LCSC" in str(e.value) and searched == []
    monkeypatch.setattr(service, "lcsc_search_handler", lambda n, m: None)             # Enter = iptal
    with pytest.raises(service.ServiceError):
        service.fetch_files(fake, name, "nod", None, True)
    assert searched == []
    monkeypatch.setattr(service, "lcsc_search_handler", lambda n, m: False)            # h: aranır, yalnız model; yuva sorulmaz, girmez
    o = service.fetch_files(fake, name, "nod", ["footprint"], True)
    assert o["written"] and len(searched) == 1 and slots == [] and "Yalnız LCSC" in o["next"]
    monkeypatch.setattr(service, "lcsc_search_handler", lambda n, m: True)             # e: aranır, LCSC yuvasına da girer
    o = service.fetch_files(fake, name, "nod", ["footprint"], True, overwrite="footprint")
    assert len(searched) == 2 and slots == [("lcsc", "C25804")] and o["lcsc_slot"] == ["lcsc"]
    monkeypatch.setattr(service, "lcsc_search_handler", lambda n, m: pytest.fail("LCSC kodu verildiyse sorulmamalı"))
    o = service.fetch_files(dict(fake, _lcsc="C25804"), name, "nod", ["footprint"], False, overwrite="footprint")
    assert o["lcsc"] == "C25804"


class _Opts(list):
    no_exact, primary = True, False


def test_all_distributor_search_never_chooses_an_inexact_or_ambiguous_record_silently(env, monkeypatch):
    """Adem kararı (05.12.2026): tüm distribütörlerde arama kullanıcı gözetiminde. Canlı bulgu: AO3401A için Farnell'in ZXMP3A17E6TA'sı
    sessizce sonuca giriyor, numara denetimi de parçayı reddediyordu."""
    farnell = {"sku": "123", "translatedManufacturerPartNumber": "ZXMP3A17E6TA"}

    def fake_run(api, cfg, mpn, mode, choose, status, **kw):
        i = choose("Farnell: aday seç", _Opts(["DIODES | ZXMP3A17E6TA | stok 5 | mosfet"]))
        return {"mpn": mpn, "dk": {"ManufacturerProductNumber": mpn}, "farnell": farnell if i is not None else None, "notes": []}
    monkeypatch.setattr(service, "run_search", fake_run)
    asked = []
    monkeypatch.setattr(service, "choose_handler", lambda title, rows: asked.append((title, rows)) or 0)       # terminal: aday seçildi
    assert service._search(env, "AO3401A")["farnell"] and "birebir eşleşme yok" in asked[0][0] and "boş bırak" in asked[0][1][-1]
    monkeypatch.setattr(service, "choose_handler", lambda title, rows: len(rows) - 1)                          # terminal: boş bırak
    res = service._search(env, "AO3401A")
    assert not res["farnell"] and "_pending" not in res and any("kullanıcı boş bıraktı" in n for n in res["notes"])
    monkeypatch.setattr(service, "choose_handler", lambda title, rows: None)                                   # Esc: arama iptal
    with pytest.raises(service.ServiceError):
        service._search(env, "AO3401A")
    monkeypatch.setattr(service, "choose_handler", None)                                                       # MCP/betik: sessiz seçim yok
    res = service._search(env, "AO3401A")
    assert not res["farnell"] and res["_pending"][0]["distributor"] == "Farnell"
    assert res["_pending"][0]["candidates"][0]["mpn"] == "ZXMP3A17E6TA"
    o = service._summary(env, "AO3401A", res)
    assert o["pending_choices"][0]["distributor"] == "Farnell" and "add_distributor" in o["pending_note"]


def test_old_or_stale_search_lists_are_searched_again(env, monkeypatch):
    """Canlı bulgu (05.12.2026): Digi-Key düzeltmesinden önce kaydedilen liste (stok sırası) süresiz önbellekten geliyordu; 'hızlı ve yanlış'."""
    import time as _t
    from ki_supply import ops, state
    calls = []

    def cand(cfg, text, offset=0, distributor=None):
        calls.append(text)
        return {"source": "Digi-Key", "items": [{"manufacturer": "M", "mpn": "NEW1", "stock": 1, "description": "d"},
                                                {"manufacturer": "M", "mpn": "NEW2", "stock": 1, "description": "d"}],
                "total": 2, "has_more": False}
    monkeypatch.setattr(service, "search_candidates", cand)
    monkeypatch.setattr(core.Api, "lcsc_ok", lambda self: False)
    old = {"query": "1pF 0603", "source": "Digi-Key", "items": [{"manufacturer": "M", "mpn": "OLD", "stock": 9, "description": "d"},
                                                                 {"manufacturer": "M", "mpn": "OLD2", "stock": 9, "description": "d"}],
           "list_id": "aaaaaa", "saved_at": _t.time(), "total": 2, "has_more": False, "distributor": "", "pages": 1}
    st = state.load()
    st["search_cache"] = {"1pf 0603|": old}                                  # sürümsüz (eski sıralama)
    st["last_search"] = old
    state.save(st)
    o = ops.search(env, "1pF 0603")
    assert calls == ["1pF 0603"] and o["results"][0]["mpn"] == "NEW1" and not o["from_cache"]
    o = ops.search(env, "1pF 0603")                                           # önbellek yok: her arama yeniden sorulur (Adem kararı)
    assert calls == ["1pF 0603", "1pF 0603"] and not o["from_cache"]
    o = ops.search(env, "1pF 0603", more=True)                                 # --more: saklanan listenin devamı
    assert calls[-1] == "1pF 0603" and len(calls) == 3
    assert [p["ManufacturerProductNumber"] for p in core.rank_by_query(
        [{"ManufacturerProductNumber": "A", "Description": {"ProductDescription": "1.5PF 0201"}},
         {"ManufacturerProductNumber": "B", "Description": {"ProductDescription": "1PF 0603"}}], "1pF,0603")] == ["B", "A"]   # virgül de ayırır


def test_tme_slot_can_be_added_and_removed(fake, monkeypatch):
    service.add_part(fake, "C25804", confirm=True)
    nm = service.read_symbol(fake, "C25804")["symbol"]
    res = {"tme": {"symbol": "0603WAF1002T5E", "manufacturer_symbols": ["0603WAF1002T5E"]}, "mpn": "0603WAF1002T5E", "notes": []}
    monkeypatch.setattr(service, "_search", lambda cfg, mpn, d=None, lcsc=True: res)
    done = service.add_distributor(fake, nm, "tme", confirm=True, easyeda=False)
    assert done["written"] and [p["distributor"] for p in done["filled"]] == ["TME"]
    assert service.remove_distributor(fake, nm, "tme", confirm=True)["removed"]["number"] == "0603WAF1002T5E"


def test_tme_is_named_wherever_distributors_are_listed(env):
    from ki_supply import helptext, ops, server
    assert ops._RES_KEY["TME"] == "tme"
    src = open(server.__file__, encoding="utf-8").read()
    assert not re.search(r"farnell, lcsc[.)]|farnell/lcsc/all", src)
    assert all("tme" in server.DESC_EN[n] for n in ("search_part", "add_distributor", "remove_distributor", "scan_bom"))


def test_add_distributor_also_writes_the_manufacturer_name_of_the_filled_slot(fake, monkeypatch):
    service.add_part(fake, "C25804", confirm=True)
    nm = service.read_symbol(fake, "C25804")["symbol"]
    monkeypatch.setattr(service, "_search", lambda cfg, mpn, d=None, lcsc=True: _mouser_res())

    def maker_fields():
        text = service._read_library(service.resolve_library(fake, None))
        sym = next(s for s in service._symbols(text) if str(s[1]) == nm)
        props = core._prop_nodes(sym)
        return {f: service._prop_text(props, f) for f in ("Manufacturer", "Manufacturer 3") if f in props}
    before = maker_fields()
    service.add_distributor(fake, nm, "mouser", confirm=True)
    after = maker_fields()
    assert after.get("Manufacturer") == "UNI-ROYAL"                       # Mouser'ın doldurduğu ilk yuvanın üretici adı
    assert after.get("Manufacturer 3") == before.get("Manufacturer 3")    # öteki yuvanın adına dokunulmadı


def test_add_distributor_with_easyeda_files_also_writes_the_manufacturer_name(fake, tmp_path, monkeypatch):
    _ee_footprint(tmp_path, monkeypatch, FP_TEXT, fake)
    service.add_part(fake, "C25804", confirm=True)
    nm = service.read_symbol(fake, "C25804")["symbol"]
    service.remove_distributor(fake, nm, "lcsc", confirm=True)
    text = service._read_library(service.resolve_library(fake, None))
    props = core._prop_nodes(next(s for s in service._symbols(text) if str(s[1]) == nm))
    assert not service._prop_text(props, "Manufacturer 3")                # LCSC yuvasının üretici adı silinmiş sayılır
    service.add_distributor(fake, nm, "lcsc", "C25804", confirm=True)
    text = service._read_library(service.resolve_library(fake, None))
    props = core._prop_nodes(next(s for s in service._symbols(text) if str(s[1]) == nm))
    assert service._prop_text(props, "Manufacturer 3")
