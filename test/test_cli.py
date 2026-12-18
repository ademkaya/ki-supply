import json

import pytest

from ki_supply import cli, core, ops


def run(capsys, *argv, staged=True):
    """CLI'yı çalıştırır. add arama yapmaz (yalnız search ile belleğe alınmış parçayı ekler): staged=True iken add'deki parça numaraları
    önce gerçek kullanımdaki gibi search ile belleğe alınır (sahte API ile)."""
    argv = list(argv)
    if staged and argv[:1] == ["add"]:
        import re
        for tok in argv[1:]:
            if tok.startswith("-"):
                break
            if not re.match(r"^#?[0-9]{1,4}$", tok):
                cli.main(["search", tok, "--json"])
        capsys.readouterr()
    code = cli.main(argv)
    cap = capsys.readouterr()
    return code, cap.out, cap.err


def test_help_topics_and_languages(capsys):
    code, out, _ = run(capsys)
    assert code == 0 and "ki-supply-cli" in out and "doctor" in out
    code, out, _ = run(capsys, "--lang", "en", "help", "bom")
    assert code == 0 and "BOM file" in out
    code, out, _ = run(capsys, "help", "kısayol")                        # takma ad
    assert code == 0 and "Kısayol" in out
    code, _, err = run(capsys, "help", "yok")
    assert code == 1 and "Bilinmeyen konu" in err
    from ki_supply import helptext
    for topic in helptext.TOPICS:                                        # her konu hem Türkçe hem English var, biçim bozuk değil
        for lang in ("tr", "en"):
            assert helptext.TOPICS[topic][lang].format(version="x")
    assert cli.main(["--version"]) == 0


def test_usage_errors_return_2(capsys):
    assert run(capsys, "yok-komut")[0] == 2
    assert run(capsys, "config", "bilinmeyen")[0] == 2


def test_config_set_get_show_masks_keys(env, capsys):
    assert run(capsys, "config", "set", "library", "/x/y.kicad_sym")[0] == 0
    code, out, _ = run(capsys, "config", "get", "library")
    assert json.loads(out) == {"library": "/x/y.kicad_sym"}
    assert run(capsys, "config", "set", "mouser_key", "GIZLI-123")[0] == 0
    code, out, _ = run(capsys, "config", "show", "--json")
    assert "GIZLI-123" not in out and json.loads(out)["mouser_key"] == "(ayarlı)"
    code, out, _ = run(capsys, "config", "get", "mouser_key")
    assert "GIZLI-123" not in out
    assert run(capsys, "config", "set", "easyeda_enabled", "false")[0] == 0
    assert core.load_config()["easyeda_enabled"] is False                 # bool'a çevrildi
    assert run(capsys, "config", "set", "dist_order", "Farnell,LCSC,Mouser,Digikey")[0] == 0
    assert core.load_config()["dist_order"] == ["Farnell", "LCSC", "Mouser", "Digikey"]
    assert run(capsys, "config", "set", "yok_ayar", "1")[0] == 1
    assert run(capsys, "config", "unset", "library")[0] == 0
    assert core.load_config()["library"] == ""
    assert run(capsys, "config", "path")[1].strip() == core.CONFIG_PATH


def test_config_does_not_leak_secret_into_json_file_listing(env, capsys):
    cli.main(["config", "set", "dk_secret", "TOPSECRET"])
    capsys.readouterr()
    # ayar dosyasında düz metin durur (belgelenen davranış), ama hiçbir çıktıda görünmez
    for argv in (["config", "show"], ["doctor"], ["config", "get", "dk_secret"]):
        cli.main(argv)
        assert "TOPSECRET" not in capsys.readouterr().out


def test_doctor_reports_and_exit_code(env, capsys):
    code, out, _ = run(capsys, "doctor")
    assert code == 0 and "Sembol kütüphanesi" in out
    cfg = core.load_config()
    cfg["library"] = "/yok/olmayan/klasor/x.kicad_sym"
    core.save_config(cfg)
    code, out, _ = run(capsys, "doctor", "--json")
    assert code == 1 and any(r["status"] == "hata" for r in json.loads(out)["checks"])
    code, out, _ = run(capsys, "doctor", "--lang", "en")
    assert code == 1


def test_hoist_globals():
    assert cli.hoist_globals(["--lang", "en", "add", "A", "--json", "--library", "X"]) == \
        ["add", "A", "--library", "X", "--lang", "en", "--json"]


# ---------------------------------------------------------------------------
# Komutlar (ağ yok: arama sahte)
# ---------------------------------------------------------------------------
from conftest import fake_lcsc_result  # noqa: E402
from ki_supply import service  # noqa: E402


@pytest.fixture
def fakecli(env, monkeypatch):
    def search(cfg, mpn, d=None):
        res = fake_lcsc_result()
        res["lcsc"] = dict(res["lcsc"], productCode="C" + mpn[-3:], productModel=mpn)
        res["mpn"] = mpn
        service.last_result = res                 # gerçek _search gibi: search bu sonucu belleğe alır (add buradan ekler)
        return res
    monkeypatch.setattr(service, "_search", search)
    monkeypatch.setattr(service, "search_candidates", lambda cfg, text, offset=0: None)   # ağ yok: doğrudan arama
    return env


def test_search_part_and_json(fakecli, capsys):
    code, out, _ = run(capsys, "search", "PART001", "--json")
    assert code == 0 and json.loads(out)["found_in"] == ["LCSC"]
    code, out, _ = run(capsys, "part", "PART001")
    assert json.loads(out)["fields"]["Reference"] == "R"


def test_add_preview_then_yes_and_hints(fakecli, capsys):
    import os
    code, out, _ = run(capsys, "add", "PART001", "PART002", "PART001", "--library", "deneme", "--dry-run")
    o = json.loads(out)
    assert code == 0 and o["summary"] == {"yazılabilir": 2} and "dry-run olmadan" in o["next"] and "confirm" not in o["next"]
    assert not os.path.exists(o["library"])                              # --dry-run: yazılmadı
    code, out, _ = run(capsys, "add", "PART001", "PART002", "--library", "deneme", "--yes")
    assert code == 0 and json.loads(out)["summary"] == {"eklendi": 2}
    code, out, _ = run(capsys, "add", "PART001", "--library", "deneme", "--yes")   # zaten var: atlandı -> çıkış kodu 1
    assert code == 1 and json.loads(out)["summary"] == {"atlandı": 1}
    assert len(core.library_symbol_names(json.loads(out)["library"])) == 2


def _bom(tmp_path, n):
    import openpyxl
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["MPN"])
    for i in range(1, n + 1):
        ws.append([f"PART{i:04d}"])
    f = tmp_path / "liste.xlsx"
    wb.save(f)
    return str(f)


def test_add_bom_loops_over_chunks_with_single_backup(fakecli, tmp_path, capsys):
    f = _bom(tmp_path, 35)                                               # 30'luk dilimden büyük: 2 çağrı
    run(capsys, "add", "SEED0001", "--library", "liste", "--yes")        # yedek alınabilsin diye kütüphane var olsun
    code, out, _ = run(capsys, "create-from-bom", f, "--mpn-col", "A", "--library", "liste", "--dry-run")
    o = json.loads(out)
    assert code == 0 and o["unique_parts"] == 35 and "dry-run olmadan" in o["next"]
    code, out, err = run(capsys, "create-from-bom", f, "--mpn-col", "A", "--library", "liste", "--yes")
    o = json.loads(out)
    assert code == 0 and o["summary"] == {"eklendi": 35}
    lib = o["library"]
    assert len(core.library_symbol_names(lib)) == 36
    import glob
    assert core.os.path.exists(lib + ".bak") and not glob.glob(lib + ".*-*.bak")                         # tüm dilimler için tek zaman damgalı yedek
    assert "35 parça işlendi" in err


def test_scan_bom_loops_over_chunks(fakecli, tmp_path, capsys, monkeypatch):
    f = _bom(tmp_path, 250)

    class StubApi:
        def mouser_ok(self): return True
        def dk_ok(self): return False
        def farnell_ok(self): return False
        def lcsc_ok(self): return False
    monkeypatch.setattr(service, "_api", lambda cfg: StubApi())
    monkeypatch.setattr(core, "_scan_rows", lambda api, tbl, rows, futs, cols, mc, dc, st, *a, **k:
                        st.__setitem__("tarandı", st["tarandı"] + len(rows)))
    code, out, _ = run(capsys, "scan-bom", f, "--mpn-col", "A", "--dry-run")
    assert code == 0 and json.loads(out)["rows_found"] == 250
    code, out, err = run(capsys, "scan-bom", f, "--mpn-col", "A", "--yes")
    assert code == 0 and json.loads(out)["tarandı"] == 250               # 100+100+50


def test_library_maintenance_commands(fakecli, capsys):
    run(capsys, "add", "PART001", "--library", "k", "--yes")
    code, out, _ = run(capsys, "get", "PART001", "--library", "k")
    o = json.loads(out)
    assert set(o) == {"target", "id", "symbol", "library", "files", "fields"} and o["fields"]["Reference"] == "R"     # empty_fields/distributors yok
    assert service.read_symbol(core.load_config(), "PART001", "k")["missing_distributors"] == ["Mouser", "Digikey", "Farnell"]   # MCP çıktısı aynı
    code, out, _ = run(capsys, "find", "part001", "--library", "k")
    assert json.loads(out)["total_matches"] == 1
    code, out, _ = run(capsys, "set", "PART001", "Footprint", "udmu:X", "--library", "k", "--dry-run")
    assert json.loads(out)["written"] is False and "dry-run olmadan" in json.loads(out)["next"]
    run(capsys, "set", "PART001", "Footprint", "udmu:X", "--library", "k", "--yes")
    assert json.loads(run(capsys, "get", "PART001", "--library", "k")[1])["fields"]["Footprint"] == "udmu:X"
    code, out, _ = run(capsys, "remove", "PART001", "--library", "k", "--yes")
    assert json.loads(out)["results"][0]["removed"] is True
    code, out, _ = run(capsys, "lib-names")
    assert "symbol_library" in json.loads(out)
    code, out, _ = run(capsys, "footprints")
    assert code == 0 and json.loads(out)["total"] == 0
    assert run(capsys, "get", "YOK", "--library", "k")[0] == 1          # ServiceError -> çıkış kodu 1


def test_restore_lists_and_restores(fakecli, capsys, monkeypatch):
    import glob, time
    run(capsys, "add", "PART001", "--library", "r", "--yes")
    run(capsys, "add", "PART002", "PART003", "--library", "r", "--yes")        # toplu yedek: önceki hâl (1 sembol)
    lib = json.loads(run(capsys, "lib-names")[1])["symbol_library"].replace("udmu.kicad_sym", "r.kicad_sym")
    assert core.os.path.exists(lib + ".bak") and not glob.glob(lib + ".*-*.bak")
    code, out, _ = run(capsys, "restore", "r", "--list")
    o = json.loads(out)
    assert code == 0 and o["backups"][0]["symbols"] == 1
    code, out, _ = run(capsys, "restore", "r", "--dry-run")                   # --dry-run: yalnız plan
    assert json.loads(out)["restored"] is False and len(core.library_symbol_names(lib)) == 3
    code, out, _ = run(capsys, "restore", "r", "--yes")
    assert json.loads(out)["restored"] is True and len(core.library_symbol_names(lib)) == 1
    import os
    assert len(core.library_symbol_names(lib + ".bak")) == 3
    assert run(capsys, "restore", "r", "--backup", "/etc/passwd", "--yes")[0] == 1   # yalnız kütüphanenin yedekleri


def test_shortcut_scripts_and_linux_entry(tmp_path, monkeypatch, capsys):
    ps = cli.windows_shortcut_script("ki-supply EN", r"C:\Users\x\Scripts\ki-supply.exe", "--lang en", False)
    assert "CreateShortcut" in ps and "TargetPath='C:\\Users\\x\\Scripts\\ki-supply.exe'" in ps and "Arguments='--lang en'" in ps
    ps2 = cli.windows_shortcut_script("O'Brien", "C:\\a.exe", "--x", True)
    assert "O''Brien" in ps2 and "cmd.exe" in ps2                                 # tırnak kaçırma, --cli için cmd /k
    entry = cli.linux_desktop_entry("Proje A", "/usr/bin/ki-supply", "--lang en", False)
    assert 'Exec="/usr/bin/ki-supply" --lang en' in entry and "Terminal=false" in entry
    monkeypatch.setattr("shutil.which", lambda n: "/usr/bin/" + n)
    monkeypatch.setattr("sys.platform", "linux")
    monkeypatch.setenv("HOME", str(tmp_path))
    import pathlib
    monkeypatch.setattr(pathlib.Path, "home", classmethod(lambda cls: tmp_path))
    code, out, _ = run(capsys, "shortcut", "--name", "Proje A", "--args", "--lang en")
    f = tmp_path / ".local" / "share" / "applications" / "Proje-A.desktop"
    assert code == 0 and f.exists() and "--lang en" in f.read_text()
    code, out, _ = run(capsys, "shortcut", "--print")
    assert json.loads(out)["platform"] == "linux"
    monkeypatch.setattr("shutil.which", lambda n: None)
    assert run(capsys, "shortcut")[0] == 1


def test_check_update(monkeypatch, capsys):
    monkeypatch.setattr(ops, "latest_pypi_version", lambda: "99.0.0")
    o = json.loads(run(capsys, "check-update")[1])
    assert o["update_available"] is True and "pip install --upgrade" in o["update"]
    monkeypatch.setattr(ops, "latest_pypi_version", lambda: "0.0.1")
    assert json.loads(run(capsys, "check-update")[1])["update_available"] is False
    assert cli._ver("1.10.2") > cli._ver("1.9.9")


def test_i18n_check_command(capsys):
    code, out, _ = run(capsys, "i18n-check", "--json")
    o = json.loads(out)
    assert code == 0 and o["ok"] is True and o["gaps"] == [] and o["table"]["rows"] > 800
    code, out, _ = run(capsys, "i18n-check")
    assert code == 0 and "Çevirisi eksik metin: 0" in out


def test_cli_project_dir(fakecli, tmp_path, monkeypatch, capsys):
    import os
    import pathlib
    h = tmp_path / "kullanici"
    (h / "Desktop").mkdir(parents=True)
    monkeypatch.setattr(pathlib.Path, "home", classmethod(lambda cls: h))
    monkeypatch.setattr(service, "_win_known_folder", lambda csidl: "")
    code, out, _ = run(capsys, "add", "PART001", "--project-dir", "Desktop/Projem", "--dry-run")
    o = json.loads(out)
    assert code == 0 and o["project"]["will_create"] and not os.path.exists(h / "Desktop" / "Projem")
    code, out, _ = run(capsys, "add", "PART001", "--project-dir", "Desktop/Projem", "--yes")
    assert code == 0 and (h / "Desktop" / "Projem" / "lib" / "Projem.kicad_sym").exists()
    code, _, err = run(capsys, "add", "PART001", "--project-dir", "/etc/Projem", "--yes")
    assert code == 1 and ("Sistem klasörlerine" in err or "Sistem sürücüsünde" in err)       # Linux: sistem klasörü; Windows: sistem sürücüsü
    code, out, _ = run(capsys, "add", "PART001", "--project-dir", "Desktop/Projem", "--lang", "en")
    assert code == 0 or code == 1
    code, _, err = run(capsys, "add", "PART001", "--project-dir", "/etc/Projem", "--lang", "en")
    assert code == 1 and ("System folders" in err or "system drive" in err)


def test_cli_survives_cp1252_pipe(monkeypatch):
    """Windows'ta çıktı boruya gidince varsayılan kodlama cp1252'dir; Türkçe harfler çökmeye yol açmamalı."""
    import io
    import sys
    raw = io.BytesIO()
    wrapper = io.TextIOWrapper(raw, encoding="cp1252", errors="strict", write_through=True)
    monkeypatch.setattr(sys, "stdout", wrapper)
    assert cli.main(["help"]) == 0
    assert cli.main(["doctor"]) in (0, 1)
    wrapper.flush()
    text = raw.getvalue().decode("utf-8")                              # UTF-8'e çevrildi, Türkçe harfler sağlam
    assert "terminalden kullanım" in text and "ı" in text


def test_ids_list_remove_gap_fill_and_get_field(fakecli, capsys):
    run(capsys, "add", "PART001", "PART002", "PART003", "--library", "k")            # --yes gerekmez: yazılır
    code, out, _ = run(capsys, "list", "--library", "k")
    parts = json.loads(out)["parts"]
    assert code == 0 and [p["id"] for p in parts] == [1, 2, 3]
    name2 = parts[1]["symbol"]
    code, out, _ = run(capsys, "remove", "2", "--library", "k", "--yes")                       # ID ile sil (betikte --yes)
    r = json.loads(out)["results"][0]
    assert code == 0 and r["id"] == 2 and r["symbol"] == name2 and r["removed"] is True
    assert [p["id"] for p in json.loads(run(capsys, "list", "--library", "k")[1])["parts"]] == [1, 3]
    code, out, _ = run(capsys, "add", "PART004", "--library", "k")                    # boşluk (2) yeni parçaya
    assert json.loads(out)["results"][0]["id"] == 2
    code, out, _ = run(capsys, "get", "3", "Footprint", "--library", "k")
    assert code == 0 and json.loads(out)["field"] == "Footprint"
    assert run(capsys, "get", "#9", "--library", "k")[0] == 1                        # olmayan ID
    assert run(capsys, "get", "1", "YokAlan", "--library", "k")[0] == 1


def test_remove_many_ids_in_one_command_and_dry_run(fakecli, capsys):
    run(capsys, "add", "PART001", "PART002", "PART003", "--library", "m")
    code, out, _ = run(capsys, "remove", "1", "3", "--library", "m", "--dry-run")
    assert code == 0 and all(not r["removed"] for r in json.loads(out)["results"])
    assert json.loads(run(capsys, "list", "--library", "m")[1])["count"] == 3     # --dry-run: silinmedi
    assert run(capsys, "remove", "1", "3", "--library", "m")[0] == 1               # betikte onaysız silinmez
    code, out, _ = run(capsys, "remove", "1", "3", "--library", "m", "--yes")
    assert code == 0 and [r["id"] for r in json.loads(out)["results"]] == [1, 3]
    assert [p["id"] for p in json.loads(run(capsys, "list", "--library", "m")[1])["parts"]] == [2]


def _fake_home(tmp_path, monkeypatch):
    import pathlib
    h = tmp_path / "kullanici"
    (h / "Desktop").mkdir(parents=True)
    monkeypatch.setattr(pathlib.Path, "home", classmethod(lambda cls: h))
    monkeypatch.setattr(service, "_win_known_folder", lambda csidl: "")
    return h


def test_local_library_path_commands(fakecli, tmp_path, monkeypatch, capsys):
    h = _fake_home(tmp_path, monkeypatch)
    assert json.loads(run(capsys, "get-local-library-path")[1])["local_library_path"] is None
    code, out, _ = run(capsys, "set-local-library-path", "Desktop/Komponentler")
    root = h / "Desktop" / "Komponentler"
    assert code == 0 and (root / "Komponentler.kicad_pro").exists() and (root / "lib" / "Komponentler.pretty").is_dir()
    code, out, _ = run(capsys, "add", "PART001")                                       # --library vermeden yerel klasöre yazar
    assert code == 0 and (root / "lib" / "Komponentler.kicad_sym").exists()
    assert json.loads(run(capsys, "list")[1])["count"] == 1
    o = json.loads(run(capsys, "get-local-library-path")[1])
    assert o["local_library_path"] == str(root.resolve()) and set(o) == {"local_library_path", "library_name", "note"}      # yalnız klasör
    assert "default" not in json.dumps(o).lower()                        # yerel çıktıda varsayılan bilgisi yok
    o = json.loads(run(capsys, "remove-local-library-path")[1])
    assert o["removed"] is True and json.loads(run(capsys, "get-local-library-path")[1])["local_library_path"] is None


def test_default_library_path_commands_and_warning(env, tmp_path, monkeypatch, capsys):
    h = _fake_home(tmp_path, monkeypatch)
    cfg = core.load_config()
    cfg.update(library="", pretty_dir="", model_dir="", default_project="")
    core.save_config(cfg)
    assert json.loads(run(capsys, "get-default-library-path")[1])["default_library"] is None
    code, _, err = run(capsys, "add", "PART001")                  # klasör seçilmemiş: yazmadan uyarır
    assert code == 1 and "libraries > DEFAULT > d" in err
    code, _, err = run(capsys, "list")
    assert code == 1 and "libraries > DEFAULT > d" in err
    code, out, _ = run(capsys, "set-default-library-path", "Desktop/Varsayilan")
    root = h / "Desktop" / "Varsayilan"
    assert code == 0 and (root / "lib").is_dir() and (root / "Varsayilan.kicad_pro").exists()
    o = json.loads(run(capsys, "get-default-library-path")[1])
    assert o["default_library_path"] == str(root.resolve()) and set(o) == {"default_library_path", "library_name", "note"}
    saved = core.load_config()
    assert saved["library"].endswith("Varsayilan.kicad_sym") and saved["default_project"] == str(root.resolve())   # arayüz ve MCP de aynı klasörü kullanır
    assert json.loads(run(capsys, "list")[1])["count"] == 0
    run(capsys, "set-local-library-path", "Desktop/Yerel")
    assert json.loads(run(capsys, "get-local-library-path")[1])["local_library_path"].endswith("Yerel")   # yerel, varsayılanın önüne geçer
    assert "varsayılan kütüphane kullanılacak" in json.loads(run(capsys, "remove-local-library-path")[1])["message"]
    assert json.loads(run(capsys, "get-local-library-path")[1])["local_library_path"] is None
    assert json.loads(run(capsys, "list")[1])["library"].endswith("Varsayilan.kicad_sym")           # yerel bırakılınca varsayılan


def _fake_res_all():
    return {"mpn": "STM32C071RBT6N", "notes": ["Üretici numarası Digi-Key'den alındı: STM32C071RBT6N"],
            "mouser": {"MouserPartNumber": "511-STM32C071RBT6N", "AvailabilityInStock": "1234",
                       "PriceBreaks": [{"Quantity": 10, "Price": "1,90 €", "Currency": "EUR"},
                                       {"Quantity": 1, "Price": "2,10 €", "Currency": "EUR"}]},
            "dk": {"QuantityAvailable": 686, "UnitPrice": 2.2, "Description": {"DetailedDescription": "ARM Cortex-M0+ MCU 64-LQFP"},
                   "ProductVariations": [{"DigiKeyProductNumber": "497-STM32C071RBT6N-ND"}]},
            "farnell": {"sku": "1234567", "stock": {"level": 50}, "prices": [{"from": 1, "to": 9, "cost": 2.31}]},
            "lcsc": {"productCode": "C123456", "stockNumber": 9000,
                     "productPriceList": [{"ladder": 5, "usdPrice": 2.0}, {"ladder": 1, "usdPrice": 2.5}]}}


def test_distributor_rows_have_stock_and_unit_price(env):
    rows = {r["distributor"]: r for r in service._distributor_rows({"currency": "EUR"}, _fake_res_all())}
    assert rows["Mouser"]["stock"] == 1234 and rows["Mouser"]["unit_price"].startswith("2,10") and rows["Mouser"]["price_qty"] == 1
    assert rows["Digi-Key"]["stock"] == 686 and rows["Digi-Key"]["unit_price"] == "2.2 EUR" and rows["Digi-Key"]["number"] == "497-STM32C071RBT6N-ND"
    assert rows["Farnell"]["stock"] == 50 and rows["Farnell"]["unit_price"] == "2.31"
    assert rows["LCSC"]["stock"] == 9000 and rows["LCSC"]["unit_price"] == "2.5 USD"
    assert service._distributor_rows({}, {}) == []                                   # hiçbirinde yoksa boş


def test_text_summary_lists_all_distributors(env):
    o = {"mpn": "X1", "found_in": ["Mouser", "LCSC"], "description": "Kısa", "detailed_description": "Uzun açıklama",
         "datasheet": "https://x/y.pdf", "notes": [],
         "distributors": [{"distributor": "Mouser", "number": "511-X1", "stock": 1234, "unit_price": "2,10 €", "price_qty": 1},
                          {"distributor": "LCSC", "number": "C1", "stock": 5, "unit_price": "", "price_qty": None}]}
    t = cli._text_summary(o, "tr")
    assert "Bulundu: Mouser, LCSC" in t and "Ayrıntılı açıklama (Digi-Key): Uzun açıklama" in t and "1.234" in t and "2,10 €" in t
    assert "Stok adedi" in t and "Min. adet" in t and "Birim fiyat (min. adette)" in t and "Termin" in t
    assert "Stock quantity" in cli._text_summary(o, "en") and "Lagerbestand" in cli._text_summary(o, "de")
    o["distributors"][0].update(stock=0, min_qty=2500, min_unit_price="2,62 €", min_total="6550.00 €", lead_time="112 Days")
    t = cli._text_summary(o, "tr")                                  # stok sıfır da olsa minimum adet, fiyat ve toplam görünür
    assert "2.500" in t and "2,62 €" in t and "6550.00 €" in t and "112 Days" in t


def test_price_window_rows_from_live_shaped_data(env):
    """Canlı biçim (S9S08SG16E1MTGR): stok 0, Mouser Min 2500; minimum adette birim fiyat ve toplam hesaplanır."""
    from ki_supply import service
    res = {"mouser": {"MouserPartNumber": "841-X", "AvailabilityInStock": "0", "Min": "2500", "LeadTime": "112 Days",
                      "PriceBreaks": [{"Quantity": 1, "Price": "3,00 €", "Currency": "EUR"}, {"Quantity": 2500, "Price": "2,62 €", "Currency": "EUR"}]},
           "lcsc": {"productCode": "C1", "stockNumber": 2485, "minBuyNumber": 1,
                    "productPriceList": [{"ladder": 1, "usdPrice": 1.4357}, {"ladder": 10, "usdPrice": 1.2}]}}
    rows = {r["distributor"]: r for r in service._distributor_rows(env, res)}
    m = rows["Mouser"]
    assert m["stock"] == 0 and m["min_qty"] == 2500 and m["min_unit_price"].startswith("2,62") and m["min_total"] == "6550.00 €"
    assert m["lead_time"] == "112 Days"
    assert rows["LCSC"]["min_qty"] == 1 and rows["LCSC"]["min_total"] == "1.44 USD"


def test_after_summary_back_drops_the_staged_part(env, monkeypatch, capsys):
    import argparse
    from ki_supply import menu, state
    st = state.load()
    st["last_part"] = {"mpn": "X1", "distributor": "mouser"}
    state.save(st)
    monkeypatch.setattr(menu, "is_interactive", lambda: True)
    monkeypatch.setattr("builtins.input", lambda q="": "g")
    assert cli._after_summary(argparse.Namespace(json=False, lang=None), "X1") == 0
    assert "last_part" not in state.load()
    monkeypatch.setattr("builtins.input", lambda q="": "")
    assert cli._ask_after_summary(argparse.Namespace(json=False, lang=None)) == "ok"


def test_help_groups_early_help_with_lang_and_colors(capsys, monkeypatch):
    from ki_supply import helptext
    for lang in ("tr", "en"):
        t = helptext.pick(helptext.TOPICS["overview"], lang)
        assert max(len(l) for l in t.split("\n")) <= 100
        for cmd in ("search", "add_model", "init", "list", "status", "select", "get", "set", "clear-stage", "libraries", "scan-bom",
                    "create-from-bom", "remove", "validate-lib", "list-distributors",
                    "configure", "doctor", "help"):
            assert f"\n  {cmd} " in t, cmd
        for hidden in ("add", "pick", "part", "find", "use", "fetch", "verify", "restore", "config", "set-default-library-path", "select-active-lib", "get-lib-path", "set-lib-path", "lib-names"):
            assert f"\n  {hidden} " not in t, hidden                    # Excel listesinde olmayan komutlar yardımda yok (çalışmaya devam eder)
        assert "\n1. " in t and "\n5. " in t and "\n6. " not in t
    assert cli.main(["-h", "--lang", "en"]) == 0 and "DAILY WORKFLOW" in capsys.readouterr().out      # -h ile --lang
    assert cli.main(["--lang", "en", "--help"]) == 0 and "Details: ki-supply-cli help" in capsys.readouterr().out
    assert cli.main(["-h"]) == 0 and "GÜNLÜK İŞ AKIŞI" in capsys.readouterr().out
    monkeypatch.setattr(cli, "use_color", lambda: True)                                 # terminalde renkli
    cli.main(["help"])
    out = capsys.readouterr().out
    assert "\x1b[1;4;36m1. GÜNLÜK İŞ AKIŞI" in out and "\x1b[31m*\x1b[0m" in out
    monkeypatch.setattr(cli, "use_color", lambda: False)
    cli.main(["help"])
    assert "\x1b[" not in capsys.readouterr().out                                        # yönlendirilmiş çıktıda düz metin
    monkeypatch.setenv("NO_COLOR", "1")
    monkeypatch.undo()
    assert cli.use_color() is False                                                      # pytest'te çıktı terminal değil


def test_gui_window_title_uses_new_name_and_real_version():
    import re
    from pathlib import Path
    src = (Path(__file__).resolve().parent.parent / "ki_supply" / "gui.py").read_text(encoding="utf-8")
    assert 'r.title(tr("ki-supply Kütüphane Yöneticisi") + " " + __version__)' in src and "V7.11\"" not in src.split("def _build_ui")[1][:400]
    from ki_supply import translate
    row = next(r for r in translate.I18N_ROWS if r[0] == "ki-supply Kütüphane Yöneticisi")
    assert "Library Manager" in row[1] and "Bibliotheksverwaltung" in row[2]


def test_default_folder_view_for_old_settings_with_separate_footprint_folder(env, tmp_path, capsys):
    cfg = core.load_config()                                        # eski ayar: sembol bir klasörde, footprint ve 3D başka yerde
    o = json.loads(run(capsys, "get-default-library-path")[1])
    assert o["default_library_path"] == str(tmp_path) and set(o) == {"default_library_path", "library_name", "note"}   # üçü aynı klasörde
    cfg.update(pretty_dir=str(tmp_path.parent / "baska.pretty"))
    core.save_config(cfg)
    o = json.loads(run(capsys, "get-default-library-path")[1])
    assert "footprint_library" in o and "model_3d_dir" not in o and "yukarıdaki" in o["note"]


def test_library_name_is_chosen_by_the_user(fakecli, tmp_path, monkeypatch, capsys):
    from ki_supply import menu
    h = _fake_home(tmp_path, monkeypatch)
    code, out, _ = run(capsys, "set-local-library-path", "Desktop/Klasor1", "--name", "UDMU")
    root = h / "Desktop" / "Klasor1"
    assert code == 0 and json.loads(out)["library_name"] == "UDMU"
    assert (root / "Klasor1.kicad_pro").exists()                                   # proje dosyası klasör adıyla
    assert 'name "UDMU"' in (root / "sym-lib-table").read_text(encoding="utf-8")
    assert run(capsys, "add", "PART001")[0] == 0
    assert (root / "lib" / "UDMU.kicad_sym").exists() and (root / "lib" / "UDMU.pretty").is_dir() and (root / "lib" / "UDMU.3dshapes").is_dir()
    assert json.loads(run(capsys, "get-local-library-path")[1])["library_name"] == "UDMU"
    run(capsys, "remove-local-library-path")
    assert run(capsys, "set-local-library-path", "Desktop/Klasor2", "--name", "a/b")[0] == 1   # geçersiz ad
    monkeypatch.setattr(menu, "is_interactive", lambda: True)                      # terminalde ad sorulur
    monkeypatch.setattr("builtins.input", lambda prompt="": "Ulmo")
    code, out, _ = run(capsys, "set-default-library-path", "Desktop/Klasor3")
    assert code == 0 and json.loads(out)["library_name"] == "Ulmo" and (h / "Desktop" / "Klasor3" / "lib" / "Ulmo.pretty").is_dir()
    assert core.load_config()["library"].endswith("Ulmo.kicad_sym")
    monkeypatch.setattr("builtins.input", lambda prompt="": "")                    # Enter: klasör adı
    code, out, _ = run(capsys, "set-local-library-path", "Desktop/Klasor4")
    assert json.loads(out)["library_name"] == "Klasor4"
    monkeypatch.setattr(menu, "is_interactive", lambda: False)                     # betikte sorulmaz, klasör adı
    assert json.loads(run(capsys, "set-local-library-path", "Desktop/Klasor5")[1])["library_name"] == "Klasor5"


def test_add_without_number_adds_last_picked_part_and_shows_hint(fakecli, monkeypatch, capsys):
    assert run(capsys, "add", "--library", "k")[0] == 1                      # henüz seçilmiş parça yok
    monkeypatch.setattr(service, "search_candidates", lambda cfg, text, offset=0: {
        "source": "Digi-Key", "items": [{"manufacturer": "ST", "mpn": "STM32C071C8T6", "stock": 5, "description": "x"}, {"manufacturer": "Z", "mpn": "ZZ9", "stock": 1, "description": "z"}],
        "total": 2, "has_more": False})
    run(capsys, "search", "stm32c071")
    code, out, _ = run(capsys, "pick", "1")
    assert code == 0 and "Bellekte: STM32C071C8T6" in json.loads(out)["next"]       # --json/yönlendirilmiş çıktıda ipucu
    code, out, _ = run(capsys, "add", "--library", "k")                       # numara yok: seçilen parçayı ekler
    o = json.loads(out)
    assert code == 0 and o["results"][0]["part"] == "STM32C071C8T6" and o["summary"] == {"eklendi": 1}
    monkeypatch.setattr(cli, "use_color", lambda: True)                       # terminalde ipucu kırmızı
    monkeypatch.setattr(cli.sys.stdout, "isatty", lambda: True, raising=False)
    cli._show_summary({"mpn": "X1", "found_in": ["LCSC"], "description": "d", "distributors": [], "notes": []}, argparse_ns())
    out = capsys.readouterr().out
    assert "ki-supply-cli add" not in out                                   # add yardımda yok: ekleme fiyat penceresinden (e)


def argparse_ns():
    import argparse
    return argparse.Namespace(json=False, lang="tr")


def test_add_asks_the_user_when_manufacturer_numbers_differ(fakecli, monkeypatch, capsys):
    from ki_supply import menu

    def fake_add(cfg, mpn, library, confirm, distributor, duplicate, res=None, on_mismatch="skip", overwrite=()):
        ui = service.HeadlessUI(cfg)
        ui.details = service.distributor_details({
            "mouser": {"ManufacturerPartNumber": "STM32C071R8T6N", "Description": "ARM MCU 64KB"},
            "lcsc": {"productModel": "STM32C071R8T6", "productIntroEn": "ARM Cortex-M0+ 32-Bit MCU", "encapStandard": "LQFP-64"}})
        text = "Distribütörlerdeki üretici numaraları farklı:\n  Mouser: STM32C071R8T6N\n  LCSC: STM32C071R8T6\n\nKaydedilsin mi?"
        if not ui.confirm("Üretici numaraları farklı", text):
            raise service.ServiceError("Yazılmadı: " + "; ".join(ui.warnings))
        return {"symbol_name": mpn, "action": "yeni"}
    monkeypatch.setattr(service, "add_part", fake_add)
    code, out, _ = run(capsys, "add", "STM32C071R8T6N", "--library", "k")            # terminal yok: eklenmez, nedeni numaralarla
    r = json.loads(out)["results"][0]
    assert code == 1 and r["status"] == "atlandı" and "Mouser: STM32C071R8T6N" in r["reason"] and "LCSC: STM32C071R8T6" in r["reason"]
    assert r["reason"].count("Üretici numaraları farklı") == 1 and "Kaydedilsin" not in r["reason"]     # tekrar yok
    monkeypatch.setattr(menu, "is_interactive", lambda: True)                       # terminalde kullanıcıya sorulur
    monkeypatch.setattr("builtins.input", lambda q="": "e")
    code, out, _ = run(capsys, "add", "STM32C071R8T6N", "--library", "k")
    printed = out
    assert code == 0 and "Mouser: STM32C071R8T6N" in printed and "LCSC: STM32C071R8T6" in printed and "eklendi" in printed
    assert "Kılıf: LQFP-64" in printed and "Açıklama: ARM Cortex-M0+ 32-Bit MCU" in printed and "Numara: STM32C071R8T6\n" in printed
    monkeypatch.setattr("builtins.input", lambda q="": "")                          # yalnız Enter: eklenmez
    code, out, _ = run(capsys, "add", "STM32C071R8T6N", "--library", "k")
    assert code == 1 and "atlandı" in out
    assert service.confirm_handler is None                                          # işlem bitince bırakılır


class _TtyStream:
    def __init__(self, tty=True):
        self.buf, self.tty = [], tty

    def isatty(self):
        return self.tty

    def write(self, t):
        self.buf.append(t)

    def flush(self):
        pass


def test_spinner_runs_only_in_a_terminal_and_clears_its_line():
    import time
    from ki_supply import spinner
    off = _TtyStream(False)
    with spinner.Spinner("x", stream=off, interval=0.01):
        time.sleep(0.05)
    assert off.buf == []                                              # terminal değil: hiçbir şey yazmaz
    tty = _TtyStream()
    with spinner.Spinner("Parça ekleniyor: X1", stream=tty, interval=0.01) as sp:
        time.sleep(0.08)
        sp.update("Parça ekleniyor: X1  -  LCSC sorgulanıyor")
        time.sleep(0.05)
        sp.pause()                                                    # soru sorulurken satır silinir
        n = len(tty.buf)
        time.sleep(0.05)
        assert len(tty.buf) == n                                      # duraklatılmışken yazılmaz
        sp.resume()
        time.sleep(0.05)
    out = "".join(tty.buf)
    assert "| Parça ekleniyor: X1" in out and "/ " in out and "LCSC sorgulanıyor" in out
    assert out.endswith("\r")                                         # satır silinerek bırakılır


def test_busy_sets_and_clears_status_hook(fakecli):
    args = argparse_ns()
    assert service.status_hook is None
    with cli.busy(args, "Aranıyor…"):
        assert service.status_hook is not None and cli.CURRENT_SPINNER is not None
        service.status_hook("Digi-Key sorgulanıyor...")
    assert service.status_hook is None and cli.CURRENT_SPINNER is None


def test_add_reuses_the_search_result_of_pick(env, monkeypatch, capsys):
    from conftest import fake_lcsc_result
    calls = []

    def search(cfg, mpn, d=None):
        calls.append(mpn)
        res = fake_lcsc_result()
        res["lcsc"] = dict(res["lcsc"], productCode="C" + mpn[-3:], productModel=mpn)
        res["mpn"] = mpn
        service.last_result = res
        return res
    monkeypatch.setattr(service, "_search", search)
    monkeypatch.setattr(service, "search_candidates", lambda cfg, text, offset=0: None)
    assert run(capsys, "search", "C25804")[0] == 0 and calls == ["C25804"]            # arama: 1 kez
    code, out, _ = run(capsys, "add", "--library", "k")                               # numarasız add: yeniden aranmaz
    assert code == 0 and json.loads(out)["summary"] == {"eklendi": 1} and calls == ["C25804"]
    code, out, _ = run(capsys, "add", "BASKA001", "--library", "k")                    # başka parça: aranır
    assert code == 0 and calls == ["C25804", "BASKA001"]
    assert run(capsys, "add", "C25804", "--library", "k2", "--distributor", "lcsc")[0] == 2   # add --distributor kaldırıldı (05.12.2026)
    assert calls[-1] == "C25804" and len(calls) == 3
    from ki_supply import state
    assert state.load_part("C25804", max_age=-1) is None                              # süresi dolmuş sonuç kullanılmaz


def test_default_cli_output_is_human_readable_and_json_only_on_request(fakecli, capsys, monkeypatch):
    monkeypatch.delenv("KI_SUPPLY_JSON", raising=False)

    def text(*a):
        code, out, _ = run(capsys, *a)
        assert code == 0, a
        assert not out.lstrip().startswith(("{", "[")) and '": ' not in out.split("\n")[0], (a, out)          # ham JSON değil
        return out
    t = text("add", "PART001", "PART002", "--library", "deneme", "--yes")
    assert "Kütüphane:" in t and "[+] PART001 ->" in t and "ID 1" in t and "Özet: 2 eklendi" in t
    t = text("add", "PART003", "--library", "deneme", "--dry-run")
    assert "[+] PART003" in t and "dry-run olmadan" in t
    assert "[-] PART001" in text("add", "PART001", "--library", "deneme", "--dry-run")                 # var olan: yazılmaz
    t = text("list", "--library", "deneme")
    assert "ID" in t and "Sembol" in t and "PART001" in t and "PART002" in t
    t = text("get", "1", "--library", "deneme")
    assert "Reference" in t and "Boş alanlar:" in t and "Footprint" in t
    assert text("get", "1", "Reference", "--library", "deneme").rstrip().endswith("Reference: R")
    assert "PART001" in text("find", "PART001", "--library", "deneme")
    v = text("verify", "1", "--library", "deneme")
    assert "[+] Reference" in v and "[!] Footprint" in v and "Doğrulanamayanlar:" in v
    assert "Alan: Value" in text("set", "1", "Value", "42k", "--library", "deneme", "--dry-run")
    r = text("remove", "2", "--library", "deneme", "--yes")
    assert "[+] ID 2" in r and "silindi" in r and "ID 2 boşaldı" in r
    assert "Sembol kütüphanesi:" in text("lib-names")
    en = text("list", "--library", "deneme", "--lang", "en")
    assert "Library:" in en and "Symbol" in en
    code, out, _ = run(capsys, "list", "--library", "deneme", "--json")                       # --json: tek satır makine okur
    assert json.loads(out)["count"] == 1 and out.count("\n") == 1
    monkeypatch.setenv("KI_SUPPLY_JSON", "1")                                                        # ortam değişkeni: girintili JSON
    code, out, _ = run(capsys, "list", "--library", "deneme")
    assert json.loads(out)["count"] == 1 and out.count("\n") > 3


def test_generic_renderer_never_prints_raw_json_and_hints_come_last():
    from ki_supply import render
    o = {"library": "L", "written": True, "backup": "B", "next": "devam et", "files_left_on_disk": [{"kind": "footprint", "file": "f"}],
         "nested": {"a": 1, "b": ["x", "y"]}, "empty": "", "none": None}
    t = render.render("add-distributors", o, "tr")
    assert "{" not in t and "Yazıldı: evet" in t and "Kütüphane: L" in t and t.rstrip().endswith("-> devam et")
    assert "Written: yes" in render.render("add-distributors", o, "en") and "Geschrieben: ja" in render.render("add-distributors", o, "de")
    assert "empty" not in t and "none" not in t                                                      # boş değerler gösterilmez
    assert render.render("verify", {"symbol": "S"}, "tr")                                            # eksik anahtar: genel biçime düşer, çökmez


def test_human_output_is_colored_like_the_help_only_on_a_terminal(fakecli, capsys, monkeypatch):
    from ki_supply import render
    monkeypatch.delenv("KI_SUPPLY_JSON", raising=False)
    code, out, _ = run(capsys, "add", "PART001", "--library", "deneme", "--yes")
    assert "\x1b[" not in out                                                            # pipe/test: renk yok
    t = render.colorize("Kütüphane: L\n  [+] A -> B  (ID 1)\n      [!] uyarı\n  [x] hata\nID  Sembol\n--  -------\n1   S\n-> devam")
    assert "\x1b[1mKütüphane:\x1b[0m L" in t and "\x1b[1;32m[+]\x1b[0m" in t and "\x1b[1;33m[!]\x1b[0m" in t and "\x1b[1;31m[x]\x1b[0m" in t
    assert "\x1b[1mID  Sembol\x1b[0m" in t and "\x1b[1;4m" not in t and "\x1b[90m--  -------\x1b[0m" in t and "\x1b[36m-> devam\x1b[0m" in t
    import re
    assert re.sub(r"\x1b\[[0-9;]*m", "", t) == "Kütüphane: L\n  [+] A -> B  (ID 1)\n      [!] uyarı\n  [x] hata\nID  Sembol\n--  -------\n1   S\n-> devam"   # metin aynı
    monkeypatch.setattr(cli, "use_color", lambda: True)
    code, out, _ = run(capsys, "list", "--library", "deneme")
    assert "\x1b[1m" in out


def test_fields_are_numbered_and_the_number_or_the_name_works(fakecli, capsys, monkeypatch):
    from ki_supply import core
    run(capsys, "add", "PART001", "--library", "deneme", "--yes")
    assert core.FIELD_NAMES[3] == "Datasheet" and core.resolve_field("4") == "Datasheet" and core.resolve_field("#4") == "Datasheet"
    assert core.resolve_field("datasheet") == "Datasheet"
    for bad in ("0", "26", "yok"):
        with pytest.raises(ValueError):
            core.resolve_field(bad)
    code, out, _ = run(capsys, "get", "1", "4", "--library", "deneme")                          # get 1 4 -> Datasheet
    o = json.loads(out)
    assert code == 0 and o["field"] == "Datasheet" and o["number"] == 4 and o["value"].startswith("https://")
    assert json.loads(run(capsys, "get", "1", "datasheet", "--library", "deneme")[1])["value"] == o["value"]    # ad da çalışır
    assert json.loads(run(capsys, "set", "1", "2", "42k", "--library", "deneme", "--dry-run")[1])["field"] == "Value"   # numarayla düzelt
    assert run(capsys, "get", "1", "99", "--library", "deneme")[0] == 1                          # olmayan numara: hata
    monkeypatch.delenv("KI_SUPPLY_JSON", raising=False)
    t = run(capsys, "get", "1", "--library", "deneme")[1]
    import re
    assert "No" in t and re.search(r"\n4\s+Datasheet\s+https://", t) and "Boş alanlar: 3 Footprint" in t and "get 1 NO" in t and "set 1 NO DEĞER" in t     # ipuçları sorgunun kendi ID'sini taşır
    assert "4. Datasheet: https://" in run(capsys, "get", "1", "4", "--library", "deneme")[1]
    f = run(capsys, "find", "PART001", "--library", "deneme")[1]
    assert re.search(r"ID\s+Sembol", f) and re.search(r"\n1\s+10K", f)                                     # find çıktısında ID sütunu
    import asyncio
    from ki_supply import server
    mcp = server.build_server()
    r = asyncio.run(mcp.call_tool("get_field", {"query": "1", "field": "4", "library": "deneme"}))
    assert json.loads(r.content[0].text)["field"] == "Datasheet"                                      # MCP de numarayı kabul eder
    hits = json.loads(asyncio.run(mcp.call_tool("find_in_library", {"query": "PART001", "library": "deneme"})).content[0].text)["shown"]
    assert hits[0]["id"] == 1


def test_old_command_names_are_not_kept(fakecli, capsys):
    from ki_supply import server
    assert all(c not in cli.COMMANDS for c in ("read", "get-field", "set-field", "list-parts"))
    assert {"get", "set", "list"} <= set(cli.COMMANDS) and "read_symbol" not in server.TOOLS and len(server.TOOLS) == 42
    run(capsys, "add", "PART001", "--library", "deneme", "--yes")
    new = json.loads(run(capsys, "get", "1", "--library", "deneme")[1])
    assert set(new) == {"target", "id", "symbol", "library", "files", "fields"}
    assert json.loads(run(capsys, "--lang", "en", "get", "1", "4", "--library", "deneme")[1])["field"] == "Datasheet"
    for old in ("read", "get-field", "set-field", "list-parts"):
        assert run(capsys, old, "1", "--library", "deneme")[0] != 0
    from ki_supply import helptext
    assert "\n  read " not in helptext.pick(helptext.TOPICS["overview"], "tr")                # yardımda yalnız get


def test_tables_fit_the_terminal_width_and_shorten_urls(monkeypatch):
    import re
    from ki_supply import render
    monkeypatch.setenv("COLUMNS", "80")
    url = "https://datasheet.lcsc.com/datasheet/pdf/e9493c53ea71c523359aed2b3e8071a4.pdf?productCode=C2862740"
    f = {"Reference": "U", "Value": "TPS7A2033PDBVR", "Datasheet": url,
         "Description": "Linear Voltage Regulator IC Positive Fixed 1 Output 300mA SOT-23-5 with a very long marketing text that must wrap",
         "Sim.Device": ""}
    t = render.render("get", {"symbol": "S", "library": "L", "fields": f}, "tr")
    lines = t.split("\n")
    dash = [ln for ln in lines if re.fullmatch(r"-+  -+  -+", ln)]
    assert dash and len(dash[0]) <= 79                                                    # başlık altı çizgisi terminale sığar
    assert url not in t and "https://datasheet.lcsc.com/datasheet/pdf/e94" in t and "..." in t       # URL kısaltıldı: artık parça başka satıra taşmaz
    assert "Kısaltılan değerin tamamı için: get ID NO" in t
    assert all(len(ln) <= 79 for ln in lines if "https://" in ln)                          # hiçbir satır terminalden geniş değil (artık "0" gibi taşan parça yok)
    desc_lines = [ln for ln in lines if "Linear Voltage" in ln or "marketing" in ln or "must wrap" in ln]
    assert len(desc_lines) >= 2 and all(len(ln) <= 79 for ln in desc_lines)               # boşluklu metin satırlara sarıldı
    desc = [i for i, ln in enumerate(lines) if "Linear Voltage" in ln][0]
    col = lines[desc].index("Linear")
    assert lines[desc + 1].startswith(" " * col) and not lines[desc + 1].startswith(" " * (col + 1))     # devam satırı değer sütununun hizasında
    assert "\nKütüphane: L\n\nNo" in t                                                    # başlıkla tablo arasında boş satır


def test_esc_in_terminal_menu_does_not_print_the_list_again(fakecli, monkeypatch, capsys):
    from ki_supply import menu
    monkeypatch.setattr(service, "search_candidates", lambda cfg, text, offset=0: {
        "source": "LCSC", "items": [{"manufacturer": "ST", "mpn": "AB1", "stock": 5, "description": "x"}, {"manufacturer": "Z", "mpn": "ZZ9", "stock": 1, "description": "z"}], "total": 2, "has_more": False})
    monkeypatch.setattr(menu, "is_interactive", lambda: True)
    monkeypatch.setattr(menu, "select", lambda rows, title="", footer="", start=0: 0 if len(rows) == 5 else None)   # mod: Otomatik; liste: Esc
    code = cli.main(["search", "ab"])
    out = capsys.readouterr().out
    assert code == 0 and "Vazgeçildi" in out and "AB1" not in out


def test_distributor_fields_are_grouped_together_before_the_sim_fields():
    n = core.FIELD_NAMES
    assert n[5:20] == ["Distributor", "Distributor Number", "Manufacturer Product Number"] + [
        f"{b}{s}" for k in (2, 3, 4, 5) for s in (f" {k}",) for b in ("Distributor", "Distributor Number", "Manufacturer Product Number")]
    assert n[20:] == ["Sim.Device", "Sim.Params", "Sim.Pins", "ki_keywords", "ki_fp_filters"] and len(n) == 25


def test_get_lists_drawing_footprint_and_model_with_numbers_26_to_28(fakecli, capsys, monkeypatch):
    from ki_supply import render
    run(capsys, "add", "PART001", "--library", "deneme", "--yes")
    o = json.loads(run(capsys, "get", "1", "--library", "deneme")[1])
    assert set(o["files"]) == {"drawing", "footprint", "model"} and [o["files"][k]["number"] for k in ("drawing", "footprint", "model")] == [26, 27, 28]
    assert set(o["files"]["footprint"]) == {"number", "exists", "reference", "file", "note"}
    t = render.render("get", {"symbol": "S", "library": "L", "fields": {"Reference": "C"},
                              "files": {"drawing": {"number": 26, "exists": True},
                                        "footprint": {"number": 27, "exists": True, "reference": "x:C0402", "file": "f", "note": ""},
                                        "model": {"number": 28, "exists": False, "reference": "", "file": "", "note": "3D model dosyası diskte yok."}}}, "tr")
    assert "Dosyalar:" in t and "26  [+]  Sembol çizimi" in t and "27  [+]  Footprint" in t and "28  [x]  3D model" in t and "YOK" in t
    assert t.index("Dosyalar:") < t.index("-> Bir alan") and "add_model ID" in t
    assert "[?]" in render.render("get", {"symbol": "S", "library": "L", "fields": {}, "files": {
        "drawing": {"number": 26, "exists": True}, "footprint": {"number": 27, "exists": None, "reference": "a:B", "file": "", "note": "başka kütüphane"},
        "model": {"number": 28, "exists": None, "reference": "", "file": "", "note": ""}}}, "tr")



def test_output_is_framed_in_white_only_on_a_terminal_and_can_be_switched_off(fakecli, capsys, monkeypatch):
    from ki_supply import render
    t = render.frame("ab\nabcd", True, True)
    lines = t.split("\n")
    assert len(lines) == 4 and "┌" in lines[0] and "└" in lines[-1] and lines[1].count("│") == 2
    import re
    assert len({len(re.sub(r"\x1b\[[0-9;]*m", "", ln)) for ln in lines}) == 1          # hepsi aynı genişlikte
    assert render.frame("x", False, False) == "+---+\n| x |\n+---+"
    run(capsys, "add", "PART001", "--library", "deneme", "--yes")
    monkeypatch.delenv("KI_SUPPLY_JSON", raising=False)
    monkeypatch.setattr(cli, "use_color", lambda: True)
    monkeypatch.setenv("COLUMNS", "80")
    cli.main(["get", "1", "--library", "deneme"])
    out = capsys.readouterr().out
    assert "┌" in out and "┘" in out and all(len(re.sub(r"\x1b\[[0-9;]*m", "", ln)) <= 80 for ln in out.split("\n"))
    monkeypatch.setenv("KI_SUPPLY_FRAME", "0")
    cli.main(["get", "1", "--library", "deneme"])
    assert "┌" not in capsys.readouterr().out


def test_every_human_output_goes_through_the_same_frame(fakecli, capsys, monkeypatch):
    import re
    monkeypatch.delenv("KI_SUPPLY_JSON", raising=False)
    monkeypatch.setattr(cli, "use_color", lambda: True)
    monkeypatch.setenv("COLUMNS", "100")
    for argv in (["help"], ["help", "library"], ["list", "--library", "deneme"], ["doctor"]):
        cli.main(argv)
        o = capsys.readouterr().out
        plain = [re.sub(r"\x1b\[[0-9;]*m", "", ln) for ln in o.rstrip("\n").split("\n")]
        assert plain[0].startswith("┌") and plain[-1].startswith("└"), argv
        assert len({len(ln) for ln in plain}) == 1 and len(plain[0]) <= 100, argv
    monkeypatch.setattr(cli.sys.stdout, "isatty", lambda: True, raising=False)
    cli._show_summary({"mpn": "X1", "found_in": ["LCSC"], "description": "d", "distributors": [], "notes": []}, argparse_ns())
    o = capsys.readouterr().out
    assert "┌" in o and "ki-supply-cli add" not in o


def test_fetch_command_maps_file_numbers_and_plans_without_downloading(fakecli, capsys):
    assert ops.file_kinds(["26", "27,28", "model"]) == ["drawing", "footprint", "model"]
    with pytest.raises(ops.ServiceError):
        ops.file_kinds(["29"])
    run(capsys, "add", "PART001", "--library", "deneme", "--yes")
    code, out, _ = run(capsys, "fetch", "1", "27", "--library", "deneme", "--dry-run")
    assert code in (0, 1)                          # sahte ortamda LCSC numarası/klasör olmayabilir: çökmeden tek cümle hata ya da plan


def test_search_list_reports_has_more_and_the_terminal_menu_offers_loading_more(fakecli, monkeypatch, capsys):
    calls = []

    def cands(cfg, text, offset=0, distributor=None):
        calls.append(offset)
        n = 2 if offset == 0 else 1
        return {"source": "LCSC", "items": [{"manufacturer": "M", "mpn": f"P{offset}{i}", "stock": 1, "description": "d"} for i in range(n)],
                "total": 3, "has_more": offset == 0}
    monkeypatch.setattr(service, "search_candidates", cands)
    o = json.loads(run(capsys, "search", "abc", "--refresh")[1])
    assert o["has_more"] is True and o["count"] == 2 and o["total"] == 3 and "--more" in o["next"]
    assert cli._menu_rows(o)[-1].startswith("Daha fazla")                                  # menüde "Daha fazla ürün yükle…" satırı
    o2 = json.loads(run(capsys, "search", "abc", "--more")[1])
    assert o2["has_more"] is False and o2["count"] == 3


def test_terminal_menu_stops_at_both_ends_instead_of_wrapping(capsys):
    import io
    from ki_supply import menu
    keys = iter(["down"] * 6 + ["enter"])
    got = menu.select(["a", "b", "c"], read=lambda: next(keys), out=io.StringIO(), height=10, width=40)
    assert got == 2                                                  # basılı tutulan aşağı ok sonda kalır, başa dönmez
    keys = iter(["up", "up", "enter"])
    assert menu.select(["a", "b", "c"], read=lambda: next(keys), out=io.StringIO(), height=10, width=40) == 0


def test_pick_resolves_the_chosen_row_by_its_order_number_like_the_gui(fakecli, monkeypatch, capsys):
    """Satır seçimi sipariş numarasıyla (LCSC kodu...) çözülür: seçilen ürün doğrudan birincil kaynak olur (GUI'de satır seçmekle aynı);
    LCSC'de ikinci kez çoklu eşleşme sorusu çıkmaz. Sipariş numarası yoksa üretici numarası aranır."""
    asked = []

    def cands(cfg, text, offset=0, distributor=None):
        return {"source": "LCSC", "items": [{"manufacturer": "YAGEO", "mpn": "CC0402", "stock": 5, "description": "d", "ref": "C309455"},
                                            {"manufacturer": "X", "mpn": "NOREF", "stock": 1, "description": "d"}],
                "total": 2, "has_more": False}
    monkeypatch.setattr(service, "search_candidates", cands)
    monkeypatch.setattr(service, "search_part", lambda cfg, q, dist=None: asked.append(q) or {"mpn": "CC0402", "found_in": ["LCSC"]})
    o = json.loads(run(capsys, "search", "1pF", "--refresh")[1])
    assert o["results"][0]["order_no"] == "C309455" and "order_no" not in o["results"][1]
    run(capsys, "pick", "1")
    run(capsys, "pick", "2")
    assert asked == ["C309455", "NOREF"]


def test_search_asks_for_the_mode_in_a_terminal_and_remembers_the_last_choice(fakecli, monkeypatch, capsys):
    from ki_supply import menu, state
    for k in ("mouser_ok", "dk_ok", "farnell_ok", "lcsc_ok"):          # tüm anahtarlar var: yönlendirme yok
        monkeypatch.setattr(core.Api, k, lambda self: True)
    seen = {}

    def cands(cfg, text, offset=0, distributor=None):
        seen["dist"] = distributor
        return {"source": "Mouser", "items": [{"manufacturer": "M", "mpn": "P1", "stock": 1, "description": "d"}, {"manufacturer": "Z", "mpn": "ZZ9", "stock": 1, "description": "z"}], "total": 2, "has_more": False}
    monkeypatch.setattr(service, "search_candidates", cands)
    monkeypatch.setattr(menu, "is_interactive", lambda: True)
    picks = iter([2, None, 0])                                        # Yalnız Mouser, sonra Esc, sonra Otomatik; satır menüsünde Esc
    calls = []

    def select(rows, title="", footer="", start=0, **kw):
        calls.append((rows, start))
        if rows[0].startswith(("Tüm Distribütörlerde", "All distributors")) and len(rows) == 5:
            return next(picks)
        return None                                                    # sonuç listesi menüsünde Esc
    monkeypatch.setattr(menu, "select", select)
    cli.main(["search", "1pF", "0402", "--refresh"])
    assert seen["dist"] == "mouser" and len(calls[0][0]) == 5                                # beş seçenek: Otomatik + 4 distribütör
    assert state.load()["search_mode"] == "mouser"
    cli.main(["search", "1pF", "0402", "--refresh"])                                         # Esc: arama yapılmaz
    assert "Vazgeçildi" in capsys.readouterr().out
    seen.clear()
    cli.main(["search", "1pF", "0402", "--refresh"])
    assert calls[-2][1] == 2 and seen["dist"] is None                                         # son mod (Mouser) seçili geldi; Otomatik seçildi
    seen.clear()
    cli.main(["search", "1pF", "--distributor", "farnell", "--refresh"])                     # bayrak verilince menü yok
    assert seen["dist"] == "farnell"
    seen.clear()
    for flag in ("auto", "all", "ALL"):                                                       # all/auto: menü yok, tüm distribütörler
        seen.clear()
        cli.main(["search", "1pF", "--distributor", flag, "--refresh"])
        assert seen["dist"] is None


def test_individual_searches_accumulate_on_the_current_part_and_add_writes_all(fakecli, monkeypatch, capsys):
    from ki_supply import state
    base = {"mpn": "AB1", "mouser": {"ManufacturerPartNumber": "AB1", "MouserPartNumber": "M-AB1"}, "notes": [], "_only": ["mouser"]}
    new = {"mpn": "AB1", "farnell": {"translatedManufacturerPartNumber": "AB1", "sku": "123456"}, "notes": [], "_only": ["farnell"]}
    other = {"mpn": "ZZ9", "farnell": {"sku": "999999"}, "notes": [], "_only": ["farnell"]}
    out = iter([base, new, other])

    def fake_search(cfg, mpn, distributor=None, lcsc=True):
        r = dict(next(out))
        service.last_result = r
        return r
    monkeypatch.setattr(service, "_search", fake_search)
    monkeypatch.setattr(service, "_summary", lambda cfg, mpn, res: {"mpn": res["mpn"], "found_in": sorted(k for k in ("mouser", "dk", "farnell", "lcsc") if res.get(k))})
    o1 = ops.pick if False else None
    r1 = service.search_part({}, "AB1", "mouser", None)
    state.save_part("AB1", service.last_result)
    r2 = service.search_part({}, "AB1", "farnell", state.load_part("AB1"))
    assert r1["found_in"] == ["mouser"] and r2["found_in"] == ["farnell", "mouser"]                  # önceki Mouser verisi silinmedi
    assert service.last_result["mouser"]["MouserPartNumber"] == "M-AB1" and service.last_result["farnell"]["sku"] == "123456"
    state.save_part("AB1", service.last_result)
    r3 = service.search_part({}, "ZZ9", "farnell", state.load_part("AB1"))                            # numara farklı, handler yok: yeni parça
    assert r3["found_in"] == ["farnell"] and r3["mpn"] == "ZZ9"


def test_pick_is_hidden_from_the_command_help_but_still_works(fakecli, capsys):
    cli.main(["--help"])
    assert "pick" not in capsys.readouterr().out.replace("pick_part", "")
    assert "son arama listesinden" not in cli.build_parser().format_help()          # argparse açıklaması gizli
    assert "pick" in cli.COMMANDS                                       # komut durur (betikler, --json)


def test_search_without_api_key_is_redirected_to_lcsc_with_a_short_warning(fakecli, monkeypatch, capsys):
    seen = {}

    def cands(cfg, text, offset=0, distributor=None):
        seen["dist"] = distributor
        return {"source": "LCSC", "items": [{"manufacturer": "M", "mpn": "P1", "stock": 1, "description": "d"}, {"manufacturer": "Z", "mpn": "ZZ9", "stock": 1, "description": "z"}], "total": 2, "has_more": False}
    monkeypatch.setattr(service, "search_candidates", cands)
    monkeypatch.setattr(core.Api, "lcsc_ok", lambda self: True)
    for k in ("mouser_ok", "dk_ok", "farnell_ok"):
        monkeypatch.setattr(core.Api, k, lambda self: False)
    o = json.loads(run(capsys, "search", "1pF", "--distributor", "mouser", "--refresh")[1])
    assert seen["dist"] == "lcsc" and "Mouser için API anahtarınız olmadığından arama LCSC'de yapılıyor." in o["warning"]
    o = json.loads(run(capsys, "search", "1pF", "--refresh")[1])                                            # otomatik: hiç anahtar yok
    assert seen["dist"] is None and o["warning"].startswith("Mouser, Digi-Key ve Farnell için API anahtarınız olmadığından")
    monkeypatch.setattr(core.Api, "mouser_ok", lambda self: True)
    o = json.loads(run(capsys, "search", "1pF", "--distributor", "mouser", "--refresh")[1])                  # anahtar var: yönlendirme yok
    assert seen["dist"] == "mouser" and "warning" not in o


def test_hints_use_the_real_id_of_the_queried_symbol(fakecli, capsys, monkeypatch):
    from ki_supply import render
    t = render.render("get", {"id": 6, "symbol": "S", "library": "L", "fields": {"Reference": "C", "Footprint": ""},
                              "files": {"drawing": {"number": 23, "exists": True}, "footprint": {"number": 24, "exists": False, "reference": "", "file": "", "note": ""},
                                        "model": {"number": 25, "exists": False, "reference": "", "file": "", "note": ""}}}, "tr")
    assert "add_model 6" in t and "get 6 NO" in t and "set 6 NO DEĞER" in t and "ID" not in t.replace("ID'", "")
    t2 = render.render("get", {"symbol": "S", "library": "L", "fields": {"Reference": "C"}}, "tr")             # ID bilinmiyorsa eski gösterim
    assert "get ID NO" in t2


def test_target_line_and_use_command(env, tmp_path, monkeypatch, capsys):
    """Her çıktı hangi kütüphaneye gidildiğini söyler (yerel/varsayılan/belirtilen); use ile geçiş yapılır ve seçim kalıcıdır."""
    h = _fake_home(tmp_path, monkeypatch)
    cfg = core.load_config()
    cfg.update(library="", pretty_dir="", model_dir="", default_project="")
    core.save_config(cfg)
    run(capsys, "set-default-library-path", "Desktop/Varsayilan", "--name", "Varsayilan")
    o = json.loads(run(capsys, "list")[1])
    assert o["target"]["kind"] == "varsayılan" and o["target"]["name"] == "Varsayilan"
    o = json.loads(run(capsys, "use")[1])                                   # seçenek listesi: yalnız varsayılan var, değişiklik yok
    assert o["active"]["kind"] == "varsayılan" and [r["kind"] for r in o["choices"]] == ["varsayılan"]
    code, out, _ = run(capsys, "use", "Desktop/ProjeA", "--name", "ProjeA")
    assert code == 0 and json.loads(out)["active"]["kind"] == "yerel"
    assert json.loads(run(capsys, "list")[1])["target"] == {"kind": "yerel", "name": "ProjeA", "folder": str((h / "Desktop" / "ProjeA").resolve())}
    o = json.loads(run(capsys, "use")[1])                                   # son kullanılanlar: 1 varsayılan, 2 ProjeA (etkin)
    assert [(r["no"], r["name"], r["active"]) for r in o["choices"]] == [(1, "Varsayilan", False), (2, "ProjeA", True)]
    assert json.loads(run(capsys, "list", "--project-dir", "Desktop/Varsayilan")[1])["target"]["kind"] == "varsayılan"   # açık proje_dir de doğru etiketlenir
    code, out, _ = run(capsys, "use", "1")                                  # 1 = varsayılan: yerel seçim bırakılır
    assert code == 0 and json.loads(out)["active"]["kind"] == "varsayılan"
    assert json.loads(run(capsys, "list")[1])["target"]["kind"] == "varsayılan"
    code, out, _ = run(capsys, "use", "2")                                  # son kullanılandan geri geçiş
    assert json.loads(out)["active"]["name"] == "ProjeA"
    code, _, err = run(capsys, "use", "9")
    assert code == 1 and "9" in err
    monkeypatch.delenv("KI_SUPPLY_JSON")
    code, out, _ = run(capsys, "list")                                      # okunur çıktının ilk satırı hedef
    assert out.split("\n")[0].startswith("Hedef kütüphane: ProjeA (yerel)")


def test_search_single_inexact_result_warns(fakecli, monkeypatch, capsys):
    """CH340G aranıp tek sonuç TEL0070 (değerlendirme kartı) gelirse özetin yanında açık uyarı çıkar; birebir eşleşmede uyarı yok."""
    def cand(cfg, text, offset=0, distributor=None):
        mpn = "TEL0070" if text == "CH340G" else text
        return {"source": "Digi-Key", "items": [{"manufacturer": "DFRobot", "mpn": mpn, "stock": 11, "description": "d", "ref": mpn}],
                "total": 1, "has_more": False}
    monkeypatch.setattr(service, "search_candidates", cand)
    monkeypatch.setattr(service, "search_part", lambda cfg, q, *a, **k: {"mpn": q, "notes": [], "found_in": ["Digi-Key"]})
    code, out, err = run(capsys, "search", "CH340G", "--distributor", "digikey")     # Yalnız X: özet açılmaz, bellekteki parça değişmez
    assert code == 1 and "birebir eşleşen ürün yok" in err and "TEL0070" in err and "değişmedi" in err
    code, out, _ = run(capsys, "search", "CH340G", "--distributor", "auto")
    o = json.loads(out)
    assert code == 0 and "birebir eşleşen ürün yok" in o["warning"] and "TEL0070" in o["warning"]       # Otomatik: uyarılı özet
    code, out, _ = run(capsys, "search", "PART001", "--distributor", "digikey")
    assert "birebir" not in json.loads(out).get("warning", "")                 # (anahtarsız ortam: yönlendirme uyarısı olabilir)


def test_add_takes_no_id_and_add_model_works_on_existing_symbols(fakecli, capsys):
    """Adem kararı (05.12.2026): add ID ve add --distributor kalktı; var olan bileşenin dosyaları add_model ile iner."""
    run(capsys, "add", "PART001")
    cfg = core.load_config()
    cfg["easyeda_enabled"] = True
    core.save_config(cfg)
    code, out, _ = run(capsys, "add_model", "1", "--dry-run")
    o = json.loads(out)
    assert code == 0 and o["results"][0]["part"] == "1" and o["results"][0]["action"].startswith("dosyalar:")
    assert o["target"]["kind"] in ("varsayılan", "belirtilen")
    code, _, err = run(capsys, "add", "1")
    assert code == 1 and "add_model 1" in err and "init 1" in err                       # add ID yok: yol gösterilir
    assert run(capsys, "add", "PART009", "--distributor", "mouser", "--dry-run")[0] == 2      # bayrak yok
    assert run(capsys, "add", "1", "--model")[0] == 1
    code, _, err = run(capsys, "add_model", "99")
    assert code == 1 and "init" in err


def test_add_with_project_dir_then_symbol_id_operations(fakecli, tmp_path, monkeypatch, capsys):
    """Gerçek ağ senaryosunun izlediği akış: search sonrası yeni proje klasörüne ekleme, sonra aynı projede ID ile işlem ve restore --project-dir."""
    h = _fake_home(tmp_path, monkeypatch)
    code, out, _ = run(capsys, "add", "PART001", "--project-dir", "Desktop/KiTest", "--dry-run")
    o = json.loads(out)
    assert code == 0 and o["results"][0]["status"] == "yazılabilir" and "hint" in o["results"][0]
    assert not (h / "Desktop" / "KiTest").exists()                                  # önizleme klasör oluşturmaz
    code, out, _ = run(capsys, "add", "PART001", "--project-dir", "Desktop/KiTest")
    assert code == 0 and (h / "Desktop" / "KiTest" / "lib" / "KiTest.kicad_sym").exists()
    assert json.loads(run(capsys, "list", "--project-dir", "Desktop/KiTest")[1])["count"] == 1
    code, out, _ = run(capsys, "add_model", "1", "--project-dir", "Desktop/KiTest", "--dry-run")
    o = json.loads(out)
    assert o["results"][0]["part"] == "1" and o["results"][0]["status"] in ("yazılabilir", "yazılmaz", "atlandı")
    code, out, _ = run(capsys, "remove", "1", "--project-dir", "Desktop/KiTest", "--yes")
    assert code == 0 and json.loads(out)["results"][0]["backup"].endswith(".bak")           # silme çıktısında yedek yolu
    b = json.loads(run(capsys, "restore", "--list", "--project-dir", "Desktop/KiTest")[1])
    assert b["backups"] and b["library"].endswith("KiTest.kicad_sym")


def test_individual_search_then_add_fills_only_that_slot_of_an_existing_part(fakecli, capsys, monkeypatch):
    """Yalnız X araması + ekleme: parça kütüphanede varsa yeni sembol açılmaz, bellekteki veriyle yalnız X yuvası dolar (yeniden sorgu yok)."""
    run(capsys, "add", "PART001", "--library", "tek", "--yes")
    real = service._search

    def only(cfg, mpn, d=None, lcsc=True):
        res = real(cfg, mpn, d)
        if d:
            res["_only"] = [{"digikey": "dk"}.get(d, d)]
        return res
    monkeypatch.setattr(service, "_search", only)
    monkeypatch.setattr(service, "search_candidates", lambda *a, **k: None)
    monkeypatch.setattr(core.Api, "mouser_ok", lambda self: True)                  # anahtar var: LCSC'ye yönlendirilmez
    calls = []

    def fake_add_distributor(cfg, symbol, distributor, number=None, library=None, dry_run=False, **kw):
        calls.append((symbol, distributor, number, dry_run, bool(kw.get("res"))))
        return {"symbol": symbol, "filled": [("Distributor Number", "M-1")], "written": not dry_run}
    monkeypatch.setattr(ops, "add_distributor", fake_add_distributor)
    assert run(capsys, "search", "PART001", "--distributor", "mouser")[0] == 0
    code, out, _ = run(capsys, "add", "--library", "tek", "--yes", staged=False)
    o = json.loads(out)
    assert code == 0 and o["results"][0]["status"] == "eklendi" and o["results"][0]["slots"] == ["mouser"]
    names = core.library_symbol_names(o["library"])
    assert calls == [(next(iter(names)), "mouser", "PART001", False, True)] and len(names) == 1   # bellekteki veri kullanıldı


def test_merge_question_offers_new_search_and_cancel(env, monkeypatch, capsys):
    import argparse
    ask = cli._make_merge_ask(argparse.Namespace(lang=None))
    for answer, action in (("a", "new"), ("i", "cancel")):
        monkeypatch.setattr("builtins.input", lambda q="", a=answer: a)
        with pytest.raises(cli.MergeAbort) as e:
            ask("STM32C071G8U6N", "STM32C071G8U6")
        assert e.value.action == action
    monkeypatch.setattr("builtins.input", lambda q="": "e")
    assert ask("A", "B") is True
    monkeypatch.setattr("builtins.input", lambda q="": "")
    assert ask("A", "B") is False
    seen = {}
    monkeypatch.setattr(cli, "cmd_search", lambda a: seen.update(text=a.text, dist=a.distributor) or 0)
    monkeypatch.setattr("builtins.input", lambda q="": "STM32C071K8T3")
    args = argparse.Namespace(lang=None, json=False, text=["eski"], distributor="mouser", refresh=False, more=False)
    assert cli._merge_abort(args, cli.MergeAbort("new"), "eski") == 0 and seen == {"text": ["STM32C071K8T3"], "dist": None}
    assert cli._merge_abort(args, cli.MergeAbort("cancel"), "eski") == 0 and "Vazgeçildi" in capsys.readouterr().out


def test_after_summary_add_answer_adds_the_staged_part(env, monkeypatch):
    import argparse
    from ki_supply import menu
    monkeypatch.setattr(menu, "is_interactive", lambda: True)
    called = []
    monkeypatch.setitem(cli.COMMANDS, "add", (lambda a: called.append(a.numbers) or 0, cli.COMMANDS["add"][1]))
    for answer in ("e", "add", "ADD"):
        monkeypatch.setattr("builtins.input", lambda q="", a=answer: a)
        assert cli._ask_after_summary(argparse.Namespace(json=False, lang=None)) == "add"
    monkeypatch.setattr("builtins.input", lambda q="": "add")
    assert cli._after_summary(argparse.Namespace(json=False, lang=None, config_dir=None), "X1") == 0 and called == [[]]


def test_model_is_never_downloaded_by_itself_only_offered_after_add(fakecli, capsys, monkeypatch):
    import argparse
    from ki_supply import service
    called = []
    monkeypatch.setattr(service, "_download_easyeda", lambda *a, **k: called.append("indirildi") or (None, None))
    code, out, _ = run(capsys, "add", "PART001", "--library", "mdl", "--yes")                 # Otomatik: model kendiliğinden inmez
    assert code == 0 and called == [] and "add_model ID" in json.loads(out)["results"][0]["hint"]
    sym = json.loads(out)["results"][0]["symbol"]
    o = {"results": [{"symbol": sym, "status": "eklendi"}]}
    got = []
    monkeypatch.setattr(ops, "add_to_symbols", lambda cfg, syms, d, model, lib, **kw: got.append((syms, model)) or {"results": [], "summary": {}})
    a = argparse.Namespace(json=False, lang=None, library="mdl", lcsc=None, lcsc_slot=False)
    monkeypatch.setattr("builtins.input", lambda q="": "")                                   # Enter = indirme
    cli._offer_model(a, core.load_config(), o)
    assert got == [] and "add_model ID" in capsys.readouterr().out
    monkeypatch.setattr("builtins.input", lambda q="": "e")
    cli._offer_model(a, core.load_config(), o)
    assert got == [([sym], True)]


def test_other_distributor_answer_asks_for_a_new_text(env, monkeypatch):
    import argparse
    from ki_supply import menu
    monkeypatch.setattr(menu, "is_interactive", lambda: True)
    seen = []
    monkeypatch.setattr(cli, "cmd_search", lambda a: seen.append((a.text, a.distributor, a.refresh)) or 0)
    answers = iter(["d", "STM32C071K8T6"])
    monkeypatch.setattr("builtins.input", lambda q="": next(answers))
    a = argparse.Namespace(json=False, lang=None, text=["STM32C071RBT6"], distributor="mouser", refresh=False, more=False)
    assert cli._after_summary(a, "STM32C071RBT6") == 0 and seen[-1] == (["STM32C071K8T6"], None, True)
    answers = iter(["d", ""])                                                      # Enter = aynı metin
    assert cli._after_summary(a, "STM32C071RBT6") == 0 and seen[-1][0] == ["STM32C071RBT6"]


def test_new_search_asks_the_text_first_then_the_mode_menu(env, monkeypatch):
    """'d = yeni arama': önce 'Yeni arama metni (Enter = aynı metin)' sorulur, distribütör (arama modu) menüsü ancak ondan sonra açılır.
    Soruya d dışında yazılan metin yeni arama sayılmaz (Adem kararı, 04.12.2026)."""
    import argparse
    from ki_supply import menu
    monkeypatch.setattr(menu, "is_interactive", lambda: True)
    order = []
    monkeypatch.setattr(cli, "cmd_search", lambda a: order.append(("menü", a.text, a.distributor)) or 0)
    answers = iter(["d", "STM32C071RBT6N"])
    monkeypatch.setattr("builtins.input", lambda q="": order.append(("soru", q)) or next(answers))
    a = argparse.Namespace(json=False, lang=None, text=["STM32C071RBT6"], distributor="mouser", refresh=False, more=False)
    assert cli._after_summary(a, "STM32C071RBT6") == 0
    assert [x[0] for x in order] == ["soru", "soru", "menü"] and "Yeni arama metni" in order[1][1]
    assert order[2] == ("menü", ["STM32C071RBT6N"], None)
    order.clear()
    monkeypatch.setattr("builtins.input", lambda q="": "STM32C071RBT6N")                # d yazılmadı: arama başlamaz
    assert cli._after_summary(a, "STM32C071RBT6") == 0 and order == []


def test_add_never_queries_and_init_opens_an_empty_component(fakecli, capsys, monkeypatch):
    """Adem kararı (04.12.2026): add yalnız search ile belleğe alınan parçayı ekler, kendisi distribütöre gitmez (tek bileşenli kütüphanede
    'add 2' tüm distribütörlerde '2' arıyordu). Boş bileşen 'init' ile açılır."""
    run(capsys, "add", "PART001", "--library", "bos", "--yes")
    queried = []
    monkeypatch.setattr(service, "_search", lambda *a, **k: queried.append(a) or pytest.fail("add distribütöre sormamalı"))
    code, out, _ = run(capsys, "add", "NEVERSEEN1", "--library", "bos", staged=False)       # aranmamış numara: eklenmez, aranmaz
    r = json.loads(out)["results"][0]
    assert code == 1 and r["status"] == "atlandı" and "search NEVERSEEN1" in r["reason"] and queried == []
    code, out, _ = run(capsys, "add", "2", "--library", "bos", staged=False)                 # olmayan ID: arama yok
    assert code == 1 and queried == []
    code, _, err = run(capsys, "add", "7", "--library", "bos")                              # add ID almaz: init önerilir
    assert code == 1 and "init 7" in err and queried == []
    code, out, _ = run(capsys, "init", "5", "--library", "bos", "--dry-run")
    assert code == 0 and json.loads(out)["results"][0]["status"] == "yazılabilir"
    code, out, _ = run(capsys, "init", "5", "--library", "bos")
    r = json.loads(out)["results"][0]
    assert code == 0 and r["status"] == "eklendi" and r["id"] == 5 and r["symbol"] == "Yeni_Bilesen_5" and queried == []
    code, out, _ = run(capsys, "init", "--library", "bos", "--name", "Bos2")                 # ID verilmezse ilk boş ID
    assert json.loads(out)["results"][0]["id"] == 2 and json.loads(out)["results"][0]["symbol"] == "Bos2"
    parts = {p["id"]: p for p in json.loads(run(capsys, "list", "--library", "bos")[1])["parts"]}
    assert parts[5]["symbol"] == "Yeni_Bilesen_5" and parts[5]["mpn"] == "" and parts[5]["distributors"] == []
    f = json.loads(run(capsys, "get", "5", "--library", "bos")[1])["fields"]
    assert f["Reference"] == "U" and not any(v for k, v in f.items() if k != "Reference")
    assert json.loads(run(capsys, "validate-lib", "--library", "bos")[1])["ok"]
    assert run(capsys, "init", "5", "--library", "bos")[0] == 1                               # ID dolu


def test_add_model_uses_the_selected_component(fakecli, capsys, monkeypatch):
    run(capsys, "add", "PART001", "--library", "dol", "--yes")
    got = []
    monkeypatch.setattr(ops, "add_to_symbols", lambda cfg, syms, d, model, lib, **kw: got.append((syms, d, model))
                        or {"library": "x", "results": [{"part": syms[0], "status": "güncellendi"}], "summary": {"güncellendi": 1}})
    assert run(capsys, "add_model", "--library", "dol")[0] == 1                              # seçim yok
    run(capsys, "select", "1", "--library", "dol")
    assert run(capsys, "add_model", "--library", "dol")[0] == 0
    assert got and got[-1][1] is None and got[-1][2] is True                                 # distribütör sorgusu yok, yalnız model


def test_b_writes_the_staged_part_into_the_selected_init_component(fakecli, capsys, monkeypatch):
    """search sonrası 'b = seçili bileşene yaz': init ile açılan bileşene bellekteki veri yazılır; distribütöre yeniden sorulmaz."""
    import argparse
    from ki_supply import menu, state
    run(capsys, "init", "4", "--library", "bb", "--name", "Bos4")
    run(capsys, "select", "4", "--library", "bb")
    run(capsys, "search", "PART002")
    monkeypatch.setattr(service, "_search", lambda *a, **k: pytest.fail("yeniden sorulmamalı"))
    monkeypatch.setattr(menu, "is_interactive", lambda: True)
    answers = iter(["b"])                                                              # b; üstüne yazma ve model sorularına Enter
    monkeypatch.setattr("builtins.input", lambda q="": next(answers, ""))
    cfg_args = argparse.Namespace(json=False, lang=None, config_dir=None, library="bb", project_dir=None, cmd="search")
    assert cli._after_summary(cfg_args, "PART002") == 0
    capsys.readouterr()
    f = json.loads(run(capsys, "get", "4", "--library", "bb")[1])["fields"]
    assert f["Manufacturer Product Number"] == "PART002" and "LCSC" in (f["Distributor"], f["Distributor 2"], f["Distributor 3"])
    assert f["Reference"] != "U"                                                            # init bileşeni: distribütör verisi yok, genel alanlar güncellenir
    assert json.loads(run(capsys, "list", "--library", "bb")[1])["count"] == 1               # yeni sembol açılmadı
    assert state.load_part("PART002", max_age=None) is None                                 # bellekten çıktı
    names = core.library_symbol_names(service.resolve_library(core.load_config(), "bb"))
    assert "Bos4" not in names and any("PART002" in x for x in names)                       # ad öncelikli distribütör yoksa gelen kayıttan
    assert json.loads(run(capsys, "get", "4", "0", "--library", "bb")[1])["value"] in names   # ID 4 ve seçim korundu
    assert json.loads(run(capsys, "status")[1])["selected_component"]["symbol"] in names


def test_added_part_leaves_the_memory_but_the_selection_stays(fakecli, capsys):
    """Canlı bulgu: eklenen parça status'ta hâlâ 'staged item' görünüyordu. Eklenince bellekten çıkar; select ile seçilen bileşen kalır."""
    from ki_supply import state
    run(capsys, "add", "PART001", "--library", "stg", "--yes")
    run(capsys, "select", "1", "--library", "stg")
    run(capsys, "search", "PART002")
    assert json.loads(run(capsys, "status")[1])["staged_item"]["mpn"] == "PART002"
    code, out, _ = run(capsys, "add", "--library", "stg", staged=False)                      # numarasız add: bellekteki parça
    assert code == 0 and json.loads(out)["summary"] == {"eklendi": 1}
    o = json.loads(run(capsys, "status")[1])
    assert o["staged_item"] is None and o["selected_component"]["id"] == 1 and state.load_part("PART002", max_age=None) is None
    code, out, _ = run(capsys, "add", "PART002", "--library", "stg", "--dry-run", staged=False)  # bir daha eklemek için yeniden search
    assert json.loads(out)["results"][0]["status"] == "atlandı"


def test_after_summary_b_is_write_to_selected_not_back(env, monkeypatch):
    """Canlı bulgu (test): 'b' geri seçeneğinin İngilizce kısaltmasıyla çakışıp sonucu siliyordu."""
    import argparse
    from ki_supply import menu
    monkeypatch.setattr(menu, "is_interactive", lambda: True)
    for answer, act in (("b", "ok"), ("g", "back"), ("geri", "back"), ("e", "add"), ("d", "other"), ("", "ok")):
        monkeypatch.setattr("builtins.input", lambda q="", a=answer: a)
        assert cli._ask_after_summary(argparse.Namespace(json=False, lang=None)) == act, answer


def test_after_summary_enter_writes_to_selected_and_e_asks_first(env, monkeypatch):
    """Adem kararı (05.12.2026): seçim varken Enter = seçili bileşene yaz; e yeni bileşen açmadan önce sorar."""
    import argparse
    from ki_supply import menu, state
    monkeypatch.setattr(menu, "is_interactive", lambda: True)
    st = state.load()
    st["selected_component"] = {"id": 1, "symbol": "X", "library": "L"}
    state.save(st)
    monkeypatch.setattr(cli, "say", lambda *a, **k: None)
    for answers, act in ((("",), "selected"), (("b",), "selected"), (("e", ""), "ok"), (("e", "e"), "add"), (("g",), "back")):
        it = iter(answers)
        monkeypatch.setattr("builtins.input", lambda q="", it=it: next(it))
        assert cli._ask_after_summary(argparse.Namespace(json=False, lang=None)) == act, answers


def test_symbol_name_is_field_0_and_can_be_renamed_keeping_the_id(fakecli, capsys):
    run(capsys, "add", "PART001", "--library", "ad", "--yes")
    run(capsys, "select", "1", "--library", "ad")
    o = json.loads(run(capsys, "get", "1", "0", "--library", "ad")[1])
    assert o["number"] == 0 and o["value"] == o["symbol"]
    code, out, _ = run(capsys, "set", "1", "0", "R_YENI", "--library", "ad", "--dry-run")
    assert code == 0 and json.loads(out)["written"] is False
    code, out, _ = run(capsys, "set", "1", "Sembol adı", "R_YENI", "--library", "ad")
    o = json.loads(out)
    assert code == 0 and o["written"] and o["new"] == "R_YENI" and "KÜTÜPHANE:ESKİ" in o["warning"]
    parts = json.loads(run(capsys, "list", "--library", "ad")[1])["parts"]
    assert parts == [dict(parts[0], id=1, symbol="R_YENI")]                                   # ID korundu
    assert json.loads(run(capsys, "status")[1])["selected_component"]["symbol"] == "R_YENI"  # seçim de
    assert json.loads(run(capsys, "validate-lib", "--library", "ad")[1])["ok"]
    assert run(capsys, "set", "1", "0", "", "--library", "ad")[0] == 1                        # boş ad olmaz


def test_staged_name_rule_high_priority_always_wins(env):
    """Adem kararı (05.12.2026): ad kaynağı (öncelikli) distribütörün verisi adı her zaman ezer; öncelikli yuva doluysa başkası adı değiştirmez;
    öncelikli yuva boşsa bireysel gelen distribütörün adı atanır; Custom'da ad değişmez."""
    from ki_supply import ops
    cfg = dict(env, name_source="Digikey")
    dk = {"mpn": "X1", "dk": {"ManufacturerProductNumber": "X1", "Description": {"ProductDescription": "DK DESC"}}}
    mo = {"mpn": "X1", "mouser": {"ManufacturerPartNumber": "X1", "Description": "MOUSER DESC"}}
    empty = {"fields": {}}
    with_dk = {"fields": {"Distributor": "Digikey", "Distributor Number": "X1-ND"}}
    assert "DK DESC" in ops._staged_name(cfg, dk, with_dk)                                   # öncelikli: her zaman
    assert ops._staged_name(cfg, mo, with_dk) is None                                         # öncelikli dolu: sabit
    assert "MOUSER DESC" in (ops._staged_name(cfg, mo, empty) or "")                          # öncelikli boş: bireysel ad
    assert ops._staged_name(dict(cfg, name_source="Custom"), dk, empty) is None


def test_b_option_is_struck_through_when_nothing_is_selected(env, monkeypatch):
    from ki_supply import state
    q = "e = kütüphaneye ekle   b = seçili bileşene yaz   Enter = bellekte kalsın   g = geri   d = yeni arama: "
    monkeypatch.setattr(cli, "use_color", lambda: True)
    assert "[9;90mb = seçili bileşene yaz[0m" in cli._b_option(q, "tr")              # seçim yok: soluk, üstü çizili
    monkeypatch.setattr(cli, "use_color", lambda: False)
    assert "b = (seçili bileşen yok)" in cli._b_option(q, "tr")
    st = state.load()
    st["selected_component"] = {"id": 1, "symbol": "X", "library": "L"}
    state.save(st)
    assert cli._b_option(q, "tr") == q                                                       # seçim var: normal
    en = "y = add to the library   b = write to selected   Enter = keep in memory   g = back   o = new search: "
    st.pop("selected_component"); state.save(st)
    assert "b = (no component selected)" in cli._b_option(en, "en")


def test_b_asks_before_overwriting_filled_fields_and_warns_on_a_different_part(fakecli, capsys, monkeypatch):
    """Canlı bulgu: seçili STM32H753ZIT6 doluyken bellekteki STM32H725ZET6 için b 'yazılacak boş alan yok' deyip duruyordu."""
    import argparse
    from ki_supply import menu
    run(capsys, "add", "PART001", "--library", "ow", "--yes")
    run(capsys, "select", "1", "--library", "ow")
    run(capsys, "search", "PART002")
    capsys.readouterr()
    monkeypatch.setattr(menu, "is_interactive", lambda: True)
    asked = []
    answers = iter(["b", ""])                                                         # b, üstüne yazma: hayır
    monkeypatch.setattr("builtins.input", lambda q="": asked.append(q) or next(answers, ""))
    a = argparse.Namespace(json=False, lang=None, config_dir=None, library="ow", project_dir=None, cmd="search")
    cli._after_summary(a, "PART002")
    out = capsys.readouterr().out
    assert "DİKKAT: üretici numaraları farklı" in out and "PART001" in out and "PART002" in out
    assert any("üstüne de yazılsın" in q for q in asked)
    o = json.loads(run(capsys, "get", "1", "--library", "ow")[1])
    assert "PART002" not in json.dumps(o)                                                    # hayır: başka parçanın numarası ve adı yazılmadı
    monkeypatch.setattr(menu, "is_interactive", lambda: False)
    run(capsys, "search", "PART002")
    monkeypatch.setattr(menu, "is_interactive", lambda: True)
    answers = iter(["b", "e"])                                                        # b, üstüne yazma: evet
    asked.clear()
    cli._after_summary(a, "PART002")
    capsys.readouterr()
    f = json.loads(run(capsys, "get", "1", "--library", "ow")[1])["fields"]
    assert "PART002" in json.dumps(f) and "PART001" not in f.get("ki_keywords", "")          # evet: üstüne yazıldı
    assert json.loads(run(capsys, "list", "--library", "ow")[1])["count"] == 1               # yeni sembol yok


def test_add_from_memory_writes_into_id_selected_or_new_with_confirmation(fakecli, capsys, monkeypatch):
    """Adem kararı (05.12.2026): add-from-memory bellekte biriken parçayı ID'ye ya da seçili (init) bileşene, yoksa yeni bileşen olarak
    yazar; onay ister (betikte --yes); distribütöre sormaz."""
    from ki_supply import menu, state
    run(capsys, "init", "3", "--library", "mem", "--name", "Bos3")
    run(capsys, "search", "PART005")
    run(capsys, "search", "PART006")
    o = json.loads(run(capsys, "add-from-memory", "--list")[1])
    assert [p["mpn"] for p in o["parts"]] == ["PART006", "PART005"]
    monkeypatch.setattr(service, "_search", lambda *a, **k: pytest.fail("distribütöre sorulmamalı"))
    assert run(capsys, "add-from-memory", "3", "--library", "mem")[0] == 1                 # betikte onaysız yazılmaz
    code, out, _ = run(capsys, "add-from-memory", "3", "--part", "PART005", "--library", "mem", "--dry-run")
    assert code == 0 and json.loads(out)["written"] is False
    code, out, _ = run(capsys, "add-from-memory", "3", "--part", "PART005", "--library", "mem", "--yes")
    o = json.loads(out)
    assert code == 0 and o["written"] and o["mode"] == "bileşene" and o["part"] == "PART005"
    assert state.load_part("PART005", max_age=None) is None and state.load_part("PART006", max_age=None)   # yalnız yazılan çıktı
    assert json.loads(run(capsys, "list", "--library", "mem")[1])["count"] == 1               # yeni sembol yok
    code, out, _ = run(capsys, "add-from-memory", "--library", "mem", "--yes")               # seçim yok: yeni bileşen
    o = json.loads(out)
    assert code == 0 and o["mode"] == "yeni bileşen" and o["summary"] == {"eklendi": 1}
    assert json.loads(run(capsys, "add-from-memory", "--list")[1])["count"] == 0
    assert run(capsys, "add-from-memory", "--library", "mem", "--yes")[0] == 1               # bellek boş
    monkeypatch.setattr(service, "_search", lambda cfg, mpn, d=None, **k: _fake_res(mpn))
    run(capsys, "search", "PART007")
    monkeypatch.setattr(menu, "is_interactive", lambda: True)                               # terminal: onay sorulur
    monkeypatch.setattr(menu, "select", lambda rows, **kw: 0)
    monkeypatch.setattr("builtins.input", lambda q="": "")                                  # Enter = hayır
    code, out, _ = run(capsys, "add-from-memory", "3", "--library", "mem", staged=False)
    assert code == 0 and "Vazgeçildi" in out and state.load_part("PART007", max_age=None)



def _fake_res(mpn):
    from conftest import fake_lcsc_result
    res = fake_lcsc_result()
    res["lcsc"] = dict(res["lcsc"], productCode="C" + mpn[-3:], productModel=mpn)
    res["mpn"] = mpn
    service.last_result = res
    return res


def test_add_from_memory_new_component_reports_a_skip_with_exit_1(fakecli, capsys, monkeypatch):
    """Canlı bulgu: Farnell'in numarası farklıyken (HSMC-C190 / APT1608SURCK) yeni bileşen atlandı ama komut 0 dönüyordu."""
    run(capsys, "search", "PART008")
    monkeypatch.setattr(ops, "add_parts", lambda *a, **k: {"library": "x", "results": [{"part": "PART008", "status": "atlandı"}],
                                                             "summary": {"atlandı": 1}, "seen": k.get("on_mismatch")})
    assert run(capsys, "add-from-memory", "--yes")[0] == 1
    code, out, _ = run(capsys, "add-from-memory", "--yes", "--on-mismatch", "add")
    assert json.loads(out)["seen"] == "add"


def test_nul_device_is_not_an_interactive_terminal():
    """Canlı bulgu: Windows'ta >NUL / <NUL isatty() için True döner; menü açılıp betik konsoldan tuş beklerken takılıyordu."""
    import os
    from ki_supply import menu
    if os.name != "nt":
        pytest.skip("Windows NUL aygıtı")
    with open("NUL", "r") as nul:
        assert nul.isatty() and menu._real_console(nul) is False


def test_add_from_memory_asks_once_when_fields_are_filled(fakecli, capsys, monkeypatch):
    """Canlı bulgu: dolu alan varken 'üstüne yazılsın mı?' ve 'Yazılsın mı?' iki ayrı soru soruluyordu; artık tek soru.
    Soru yalnız aynı/yüksek öncelikli distribütörden FARKLI bir parça yazılırken çıkar."""
    from ki_supply import menu
    run(capsys, "add", "PART001", "--library", "tek1", "--yes")                             # LCSC verili bileşen (ID 1)
    for answer, keeps in (("", True), ("b", True), ("e", False)):
        run(capsys, "search", "PART006")                                                    # aynı öncelik (LCSC), farklı parça
        monkeypatch.setattr(menu, "is_interactive", lambda: True)
        asked = []
        monkeypatch.setattr("builtins.input", lambda q="", a=answer: asked.append(q) or a)
        run(capsys, "add-from-memory", "1", "--library", "tek1", staged=False)
        monkeypatch.setattr(menu, "is_interactive", lambda: False)
        writes = [q for q in asked if "Yazılsın mı" in q or "üstüne de" in q]
        assert len(writes) == 1 and "b = yalnız boş alanlar" in writes[0], (answer, asked)
        kw = json.loads(run(capsys, "get", "1", "ki_keywords", "--library", "tek1")[1])["value"]
        assert ("PART001" in kw) == keeps, (answer, kw)


def test_general_fields_follow_distributor_priority(env):
    """Adem kararı (05.12.2026): Value, Datasheet, Description ... ve ad distribütör önceliğine (dist_order) göre ezilir: Digi-Key verili
    bileşene Mouser eklenirken bunlara dokunulmaz ve sorulmaz; yalnız Mouser yuvası eklenir. Daha öncelikli kaynak sorulmadan günceller."""
    from ki_supply import ops, state
    cfg = dict(env, dist_order=["Digikey", "Mouser", "Farnell", "LCSC"], name_source="Digikey")
    service.add_part(cfg, "C25804", library="prio", confirm=True)                         # LCSC verili (en düşük öncelik)
    name = next(iter(core.library_symbol_names(service.resolve_library(cfg, "prio"))))
    for sl in core.DIST_SLOTS:                                                              # yalnız Digi-Key verisi olsun
        service.update_symbol_field(cfg, name, sl[1], "", "prio", confirm=True)
    service.update_symbol_field(cfg, name, "Distributor", "Digikey", "prio", confirm=True)
    service.update_symbol_field(cfg, name, "Distributor Number", "DK-1", "prio", confirm=True)
    service.update_symbol_field(cfg, name, "Value", "DK DEGER", "prio", confirm=True)
    mouser = {"mpn": "0603WAF1002T5E", "mouser": {"ManufacturerPartNumber": "0603WAF1002T5E", "MouserPartNumber": "M-1",
                                                   "Description": "MOUSER ACIKLAMA", "Manufacturer": "UNI"}, "notes": []}
    plan = service.write_res_to_symbol(cfg, name, mouser, "prio", confirm=False)
    assert plan["priority"]["policy"] == "keep" and "Value" in plan.get("kept_by_priority", []) and not plan.get("changes")
    service.write_res_to_symbol(cfg, name, mouser, "prio", confirm=True)
    f = service.read_symbol(cfg, name, "prio")["fields"]
    assert f["Value"] == "DK DEGER" and "Mouser" in (f["Distributor 2"], f["Distributor 3"], f["Distributor 4"])


def test_higher_priority_always_overwrites_lower_priority_general_fields(env):
    """Adem kararı (05.12.2026): yüksek öncelikli distribütör, düşük öncelikli birinin doldurduğu genel alanları her zaman (sorulmadan) ezer."""
    cfg = dict(env, dist_order=["Digikey", "Mouser", "Farnell", "LCSC"], name_source="Digikey")
    service.add_part(cfg, "C25804", library="prio2", confirm=True)                        # yalnız LCSC verili (en düşük)
    name = next(iter(core.library_symbol_names(service.resolve_library(cfg, "prio2"))))
    dk = {"mpn": "BASKA-PARCA", "dk": {"ManufacturerProductNumber": "BASKA-PARCA", "Description": {"ProductDescription": "DK ACIKLAMA"},
                                         "Manufacturer": {"Name": "X"}}, "notes": []}
    plan = service.write_res_to_symbol(cfg, name, dk, "prio2", confirm=False)
    assert plan["priority"]["policy"] == "auto" and not plan.get("changes")             # farklı parça da olsa sorulmaz
    service.write_res_to_symbol(cfg, name, dk, "prio2", confirm=True)
    assert service.read_symbol(cfg, name, "prio2")["fields"]["Description"] == "DK ACIKLAMA"


def test_configure_asks_only_missing_settings_in_the_terminal_and_hides_keys(env, monkeypatch, capsys):
    """Adem kararı (05.12.2026): configure-distributors -> configure; ayarlar terminalde sorulur (dışarıdan düzenleyici açılmaz),
    yalnız eksikler (XXXXX); API anahtarları gizli girilir ve hiçbir çıktıda görünmez."""
    from ki_supply import menu
    cfg = core.load_config()
    for k in ("mouser_key", "dk_id", "dk_secret", "farnell_key"):
        cfg[k] = ""
    cfg["farnell_key"] = "VAR-OLAN"
    core.save_config(cfg)
    o = json.loads(run(capsys, "configure")[1])                                          # betik: yalnız durum
    assert set(o["missing"]) >= {"mouser_key", "dk_id", "dk_secret"} and "farnell_key" not in o["missing"]
    assert "VAR-OLAN" not in json.dumps(o)
    monkeypatch.setattr(menu, "is_interactive", lambda: True)
    monkeypatch.setenv("KI_SUPPLY_JSON", "")
    keys = [f["key"] for f in ops.configure_distributors(None)["fields"]]
    picks = iter([keys.index("mouser_key"), keys.index("dk_id"), keys.index("dk_secret"), len(keys)])   # ok tuşlarıyla seç, son: Kaydet
    menus = []
    monkeypatch.setattr(menu, "select", lambda rows, **kw: menus.append(rows) or next(picks))
    secrets = iter(["GIZLI-MOUSER", "DKID", "DKSECRET"])
    asked = []
    monkeypatch.setattr(cli.getpass, "getpass", lambda q="": asked.append(q) or next(secrets))
    monkeypatch.setattr("builtins.input", lambda q="": asked.append(q) or "")
    code, out, _ = run(capsys, "configure")
    assert code == 0 and len(asked) == 3 and all("[XXXXX]" in q for q in asked)
    assert any("XXXXX" in r for r in menus[0]) and any("(ayarlı)" in r for r in menus[0]) and "Kaydet ve çık" in menus[0][-1]
    assert any("(değişti)" in r for r in menus[-1]) and not any("GIZLI" in r for m in menus for r in m)   # anahtar menüde görünmez
    assert "GIZLI-MOUSER" not in out and "DKSECRET" not in out
    c = core.load_config()
    assert c["mouser_key"] == "GIZLI-MOUSER" and c["dk_id"] == "DKID" and c["farnell_key"] == "VAR-OLAN"
    with pytest.raises(service.ServiceError):
        ops.configure_check("dist_order", "Digikey, Mouser, Mouser, LCSC")                    # tekrar
    assert ops.configure_check("dist_order", "digi-key mouser farnell lcsc tme") == ["Digikey", "Mouser", "Farnell", "LCSC", "TME"]
    with pytest.raises(service.ServiceError):
        ops.configure_save(None, dict(zip(("dk_id", "dk_secret"), ("", "S"))))                 # Digi-Key ikisi birlikte
    with pytest.raises(service.ServiceError):
        ops.configure_check("mouser_key", "XXXXX")


def test_configure_esc_does_not_save(env, monkeypatch, capsys):
    from ki_supply import menu
    before = core.load_config().get("currency")
    keys = [f["key"] for f in ops.configure_distributors(None)["fields"]]
    picks = iter([keys.index("currency"), None])
    monkeypatch.setattr(menu, "is_interactive", lambda: True)
    monkeypatch.setattr(menu, "select", lambda rows, **kw: next(picks))
    answers = iter(["USD", "e"])                                                          # değer, sonra 'kaydetmeden çık: evet'
    monkeypatch.setattr("builtins.input", lambda q="": next(answers))
    assert cli.main(["configure"]) == 0 and core.load_config().get("currency") == before


def test_model_status_lines_for_gui_panel(tmp_path):
    """GUI'deki model durum paneli: sembol çizimi / footprint / 3D, CLI get ile aynı kurallar (ops.model_files)."""
    from ki_supply import gui, ops
    pretty = tmp_path / "lib.pretty"
    pretty.mkdir()
    (pretty / "C_0805.kicad_mod").write_text('(footprint "C_0805" (model "${KIPRJMOD}/x.step"))', encoding="utf-8")
    eff = {"library": str(tmp_path / "lib.kicad_sym"), "pretty_dir": str(pretty), "model_dir": str(tmp_path)}
    lines = gui.model_status_lines(eff, "", "")
    assert [l[2] for l in lines][:3] == ["[-] ad yok", "[-] alan boş", "[-] alan boş"]
    lines = gui.model_status_lines(eff, "X", "lib:C_0805")
    assert lines[0][0] == "info" and "kütüphanede yok" in lines[0][2]        # sembol henüz kütüphanede değil
    assert lines[1][:2] == ("ok", "Footprint") and "C_0805.kicad_mod" in lines[1][2]
    assert lines[2][0] == "err" and "[x]" in lines[2][2]                      # 3D dosyası yok
    assert gui.model_status_lines(eff, "X", "")[1][0] == "err"                # footprint alanı boş
    assert ops.model_files(eff, "X", "lib:C_0805")["footprint"]["exists"] is True


def test_part_image_local_copy_saved_next_to_3d_models(tmp_path):
    """Parça resmi <model klasörü>/<sembol>.jpg olarak saklanır; sembol adındaki yasak karakterler değişir; yoksa None."""
    from PIL import Image
    from ki_supply import ops
    mdir = tmp_path / "lib.3dshapes"
    assert ops.part_image_path(str(mdir), "CAP/1") is None and ops.save_part_image("", "X", Image.new("RGB", (4, 4))) is None
    p = ops.save_part_image(str(mdir), "CAP/1", Image.new("RGBA", (8, 8), (255, 0, 0, 0)))      # klasör yoksa açılır, saydam -> beyaz
    assert p and p.endswith("CAP_1.jpg") and ops.part_image_path(str(mdir), "CAP/1") == p
    assert Image.open(p).getpixel((0, 0))[0] > 240


def test_part_info_text_saved_with_last_update_stamp(tmp_path):
    """Stok ve teknik bilgi metni <model klasörü>/<sembol>.txt: ilk satır 'Son güncelleme', yeniden kayıtta eski tarih korunur."""
    import datetime
    from ki_supply import ops
    d = str(tmp_path / "x.3dshapes")
    assert ops.load_part_info(d, "A") is None and ops.save_part_info(d, "A", "  ") is None
    p = ops.save_part_info(d, "A/1", "Mouser stok 5", now=datetime.datetime(2026, 12, 6, 9, 30))
    assert p.endswith("A_1.txt")
    t = ops.load_part_info(d, "A/1")
    assert t.startswith("Son güncelleme: 2026-12-06 09:30") and t.endswith("Mouser stok 5")
    ops.save_part_info(d, "A/1", t, now=datetime.datetime(2030, 1, 1))              # kayıttan yüklenen metin: tarih değişmez
    assert ops.load_part_info(d, "A/1").startswith("Son güncelleme: 2026-12-06 09:30")


def test_model_status_shows_staged_downloads_that_are_not_in_the_library_yet(tmp_path):
    """'Model indir' yalnız indirir: kütüphanede olmayanlar 'staged' (indirildi, kaydedilince yazılır) görünür; kütüphanede olanlar 'ok' kalır."""
    from ki_supply import gui
    eff = {"library": str(tmp_path / "t.kicad_sym"), "pretty_dir": str(tmp_path / "t.pretty"), "model_dir": str(tmp_path / "m")}
    lines = gui.model_status_lines(eff, "X", "", {"gfx": object(), "fp": "/tmp/a.kicad_mod", "model": "/tmp/a.step"})
    assert [l[0] for l in lines[:3]] == ["staged", "staged", "staged"] and "Kütüphaneye kaydet" in lines[0][2]
    assert [l[0] for l in gui.model_status_lines(eff, "X", "", {"fp": "/tmp/a.kicad_mod"})[:3]] == ["info", "staged", "err"]
    assert gui.STATUS_ICONS["staged"][1] == "down"


def test_only_two_libraries_are_ever_offered(env, tmp_path, monkeypatch):
    from ki_supply import ops
    for n in ("A", "B"):
        ops.set_local_library_path(None, str(tmp_path / n), n, trusted=True)
    assert [r["name"] for r in ops.library_choices() if r["kind"] == "yerel"] == ["B"]
    ops.use_library(None, "default")
    assert ops.local_slot()["name"] == "B" and len(ops.library_choices()) <= 2
    ops.remove_local_library_path(None)
    assert ops.local_slot() is None
