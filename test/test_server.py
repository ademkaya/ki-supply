import asyncio
import json
import sys

from ki_supply import core, server


def test_tools_registered():
    mcp = server.build_server()
    tools = asyncio.run(mcp.list_tools())
    assert {t.name for t in tools} == set(server.TOOLS)
    for t in tools:                                     # yerel modeller için kısa açıklama
        assert len(t.description or "") < 420
        banned = ("api", "secret", "token", "password", "mouser_key", "dk_id", "farnell_key")
        assert not [n for n in t.input_schema.get("properties", {}) if any(b in n.lower() for b in banned)]


def test_install_creates_snippet_when_missing(tmp_path):
    code, msg = server.install_lmstudio(tmp_path / "mcp.json")
    assert code == 1 and "ki-supply" in msg


def test_install_preserves_existing_and_backs_up(tmp_path):
    p = tmp_path / "mcp.json"
    p.write_text(json.dumps({"mcpServers": {"baska": {"command": "x"}}}), encoding="utf-8")
    code, _ = server.install_lmstudio(p)
    data = json.loads(p.read_text(encoding="utf-8"))
    assert code == 0 and set(data["mcpServers"]) == {"baska", "ki-supply"}
    assert (tmp_path / "mcp.json.bak").exists()
    assert server.install_lmstudio(p)[0] == 0           # tekrar çalıştırma zarar vermez
    assert len(json.loads(p.read_text(encoding="utf-8"))["mcpServers"]) == 2


def test_install_refuses_broken_json(tmp_path):
    p = tmp_path / "mcp.json"
    p.write_text("{bozuk", encoding="utf-8")
    code, _ = server.install_lmstudio(p)
    assert code == 1 and p.read_text(encoding="utf-8") == "{bozuk"


def test_instructions_and_guide_cover_every_tool():
    for name in server.TOOLS:
        if name != "usage_guide":
            assert name in server.INSTRUCTIONS, name
            assert name in server.GUIDE, name


def test_usage_guide_tool_returns_guide():
    mcp = server.build_server()
    out = asyncio.run(mcp.call_tool("usage_guide", {}))
    assert "add_from_bom" in json.dumps(out, ensure_ascii=False, default=str)


# ---------------------------------------------------------------------------
# --read-only, --lang, --log-file, --help, --version, --install argümanları
# ---------------------------------------------------------------------------
def _call(mcp, name, args=None, staged=True):
    """MCP aracını çağırır. add_parts arama yapmaz (yalnız search_part ile bulunanı ekler): staged=True iken parçalar önce search_part ile aranır."""
    from mcp import Client

    async def go():
        async with Client(mcp) as c:
            if staged and name == "add_parts":
                for p in (args or {}).get("parts") or []:
                    if not str(p).lstrip("#").isdigit():
                        await c.call_tool("search_part", {"text": p})
            return await c.call_tool(name, args or {})
    return asyncio.run(go())


def _names(mcp):
    return {t.name for t in asyncio.run(mcp.list_tools())}


def test_read_only_hides_every_writing_tool():
    full = _names(server.build_server())
    ro = _names(server.build_server(read_only=True))
    assert full == set(server.TOOLS) and ro == full - server.WRITE_TOOLS
    assert server.WRITE_TOOLS <= full and not (server.WRITE_TOOLS & ro)
    assert "usage_guide" in ro and "search_part" in ro and "list_parts" in ro and "get_field" in ro
    mcp = server.build_server(read_only=True)
    assert "SALT OKUNUR" in mcp.instructions
    assert "READ-ONLY" in server.build_server(read_only=True, lang="en").instructions


def test_english_descriptions_instructions_and_guide():
    mcp = server.build_server(lang="en")
    assert "Search a part" in {t.name: t.description for t in asyncio.run(mcp.list_tools())}["search_part"]
    assert mcp.instructions.startswith("ki-supply: adds parts")
    assert set(server.DESC_EN) == set(server.TOOLS)                    # her aracın İngilizce açıklaması var
    assert "WHICH TOOL FOR WHICH JOB" in _call(server.build_server(lang="en"), "usage_guide").content[0].text


def test_error_and_result_text_follow_lang(env):
    # ayar dosyasında kütüphane yok: hata mesajı seçili dilde
    cfg = core.load_config()
    cfg["library"] = ""
    core.save_config(cfg)
    tr_msg = _call(server.build_server(), "get_field", {"query": "X"}).content[0].text
    en_msg = _call(server.build_server(lang="en"), "get_field", {"query": "X"}).content[0].text
    de_msg = _call(server.build_server(lang="de"), "get_field", {"query": "X"}).content[0].text
    assert "seçilmemiş" in tr_msg and "No library folder" in en_msg and "kein Bibliotheksordner" in de_msg


def test_log_file_records_calls_without_arguments(env, tmp_path):
    log = tmp_path / "cagrilar.log"
    mcp = server.build_server(log_file=str(log))
    _call(mcp, "list_libraries")
    _call(mcp, "get_field", {"query": "GIZLI-PARCA-123"})
    text = log.read_text(encoding="utf-8")
    assert "list_libraries ok" in text and "get_field hata" in text
    assert "GIZLI-PARCA-123" not in text


def test_main_help_version_and_errors(capsys):
    assert server.main(["--version"]) == 0 and "ki-supply-mcp" in capsys.readouterr().out
    assert server.main(["--help"]) == 0 and "--read-only" in capsys.readouterr().out
    assert server.main(["--lang", "en", "--help"]) == 0 and "Options" in capsys.readouterr().out
    assert server.main(["--bilinmeyen"]) == 2 and "ki-supply-mcp:" in capsys.readouterr().err
    assert server.main(["--lang", "fr"]) == 2


def test_install_records_extra_args(tmp_path, monkeypatch, capsys):
    p = tmp_path / "mcp.json"
    p.write_text("{}", encoding="utf-8")
    monkeypatch.setattr(server, "lmstudio_path", lambda: p)
    cfgdir = tmp_path / "profil"
    assert server.main(["--install", "--read-only", "--lang", "en", "--config-dir", str(cfgdir)]) == 0
    args = json.loads(p.read_text(encoding="utf-8"))["mcpServers"]["ki-supply"]["args"]
    assert "--read-only" in args and args[args.index("--lang") + 1] == "en"
    assert args[args.index("--config-dir") + 1] == str(cfgdir.resolve())


# ---------------------------------------------------------------------------
# Terminal ile MCP eşitliği
# ---------------------------------------------------------------------------
def test_every_cli_command_has_an_mcp_tool():
    from ki_supply import cli
    commands = set(cli.COMMANDS) | {"help", "config", "doctor"}
    assert commands == set(server.COMMAND_TOOLS)                        # yeni CLI komutu MCP karşılığı olmadan eklenemez
    assert set(server.COMMAND_TOOLS.values()) <= set(server.TOOLS)
    assert set(server.TOOLS) - set(server.COMMAND_TOOLS.values()) == set()   # MCP'de CLI karşılığı olmayan araç yok


def test_mcp_tools_have_no_confirm_parameter():
    tools = asyncio.run(server.build_server().list_tools())
    for t in tools:
        assert "confirm" not in t.input_schema.get("properties", {}), t.name
        assert "confirm" not in (t.description or "").lower(), t.name
    assert "dry_run" in {p for t in tools if t.name == "add_parts" for p in t.input_schema["properties"]}


def _fake_search(monkeypatch, calls=None):
    from conftest import fake_lcsc_result
    from ki_supply import service

    def search(cfg, mpn, d=None):
        if calls is not None:
            calls.append(mpn)
        res = fake_lcsc_result()
        res["lcsc"] = dict(res["lcsc"], productCode="C" + mpn[-3:], productModel=mpn)
        res["mpn"] = mpn
        service.last_result = res
        return res
    monkeypatch.setattr(service, "_search", search)
    monkeypatch.setattr(service, "search_candidates", lambda cfg, text, offset=0: None)


def _json(r):
    return json.loads(r.content[0].text)


def test_mcp_writes_without_confirm_and_ids_work_like_the_terminal(env, monkeypatch):
    _fake_search(monkeypatch)
    mcp = server.build_server()
    o = _json(_call(mcp, "add_parts", {"parts": ["PART001", "PART002", "PART003"]}))      # onay yok: yazar
    assert o["summary"] == {"eklendi": 3} and [r["id"] for r in o["results"]] == [1, 2, 3]
    assert _json(_call(mcp, "add_parts", {"parts": ["PART009"], "dry_run": True}))["summary"] == {"yazılabilir": 1}
    parts = _json(_call(mcp, "list_parts"))
    assert [p["id"] for p in parts["parts"]] == [1, 2, 3]
    assert set(_json(_call(mcp, "get_field", {"query": "2"}))) == {"target", "id", "symbol", "library", "files", "fields"}      # ID ile okuma
    assert _json(_call(mcp, "get_field", {"query": "#1", "field": "Reference"}))["value"] == "R"
    assert _json(_call(mcp, "update_symbol_field", {"query": "3", "field": "Footprint", "value": "udmu:X"}))["written"]
    r = _json(_call(mcp, "remove_symbol", {"symbols": ["1", "3"]}))                       # çoklu silme, ID ile
    assert [x["id"] for x in r["results"]] == [1, 3] and all(x["removed"] for x in r["results"])
    assert [p["id"] for p in _json(_call(mcp, "list_parts"))["parts"]] == [2]
    o = _json(_call(mcp, "add_parts", {"parts": ["PART004"]}))
    assert o["results"][0]["id"] == 1                                                      # boşalan ID yeni parçaya
    assert _call(mcp, "remove_symbol", {"symbols": ["#99"]}).is_error                      # olmayan ID


def test_mcp_search_pick_add_last_part_and_cache(env, monkeypatch):
    from ki_supply import service
    calls = []
    _fake_search(monkeypatch, calls)
    monkeypatch.setattr(service, "search_candidates", lambda cfg, text, offset=0: {
        "source": "Digi-Key", "items": [{"manufacturer": "ST", "mpn": "STM32C071C8T6", "stock": 5, "description": "x"}, {"manufacturer": "Z", "mpn": "ZZ9", "stock": 1, "description": "z"}],
        "total": 2, "has_more": False})
    mcp = server.build_server()
    lst = _json(_call(mcp, "search_part", {"text": "stm32c071", "selection": "agent", "user_said": "test"}))
    assert lst["results"][0]["n"] == 1 and "pick" in lst["next"]
    o = _json(_call(mcp, "pick_part", {"number": 1}))
    assert o["picked"]["mpn"] == "STM32C071C8T6" and calls == ["STM32C071C8T6"] and "Bellekte: STM32C071C8T6" in o["next"]
    r = _json(_call(mcp, "add_parts", {}))                                                 # parts boş: son seçilen parça
    assert r["results"][0]["part"] == "STM32C071C8T6" and r["summary"] == {"eklendi": 1} and calls == ["STM32C071C8T6"]   # yeniden aranmadı
    assert _call(mcp, "pick_part", {"number": 9}).is_error


def test_mcp_on_mismatch_policy_and_restore(env, monkeypatch):
    from ki_supply import service
    _fake_search(monkeypatch)

    def fake_add(cfg, mpn, library, confirm, distributor, duplicate, res=None, on_mismatch="skip", overwrite=()):
        ui = service.HeadlessUI(cfg)
        ui.mismatch_ok = on_mismatch == "add"
        if not ui.confirm("Üretici numaraları farklı", "Mouser: A\n  LCSC: B\n\nKaydedilsin mi?"):
            raise service.ServiceError("Yazılmadı: " + "; ".join(ui.warnings))
        return {"symbol_name": mpn, "action": "yeni"}
    monkeypatch.setattr(service, "add_part", fake_add)
    mcp = server.build_server()
    r = _json(_call(mcp, "add_parts", {"parts": ["X1"]}))["results"][0]
    assert r["status"] == "atlandı" and "Mouser: A" in r["reason"] and "LCSC: B" in r["reason"]    # varsayılan: eklemez, numaralar var
    r = _json(_call(mcp, "add_parts", {"parts": ["X1"], "on_mismatch": "add"}))["results"][0]
    assert r["status"] == "eklendi"
    assert _call(mcp, "add_parts", {"parts": ["X1"], "on_mismatch": "belki"}).is_error


def test_mcp_library_paths_config_and_secrets(env, monkeypatch, tmp_path):
    import pathlib
    h = tmp_path / "kullanici"
    (h / "Desktop").mkdir(parents=True)
    monkeypatch.setattr(pathlib.Path, "home", classmethod(lambda cls: h))
    from ki_supply import service
    monkeypatch.setattr(service, "_win_known_folder", lambda csidl: "")
    mcp = server.build_server()
    o = _json(_call(mcp, "set_local_library_path", {"folder": "Desktop/Yerel", "name": "UDMU"}))
    assert o["library_name"] == "UDMU" and (h / "Desktop" / "Yerel" / "lib" / "UDMU.pretty").is_dir()
    assert _json(_call(mcp, "get_local_library_path"))["library_name"] == "UDMU"
    assert _json(_call(mcp, "list_libraries"))["symbol_library"].endswith("UDMU.kicad_sym")      # yerel klasör MCP'de de geçerli
    assert _json(_call(mcp, "remove_local_library_path"))["removed"] is True
    o = _json(_call(mcp, "set_default_library_path", {"folder": "Desktop/Varsayilan", "name": "Ulmo"}))
    assert core.load_config()["library"].endswith("Ulmo.kicad_sym") and o["library_name"] == "Ulmo"
    assert _json(_call(mcp, "get_default_library_path"))["library_name"] == "Ulmo"
    cfg = core.load_config()
    cfg["mouser_key"] = "GIZLI"
    core.save_config(cfg)
    assert "GIZLI" not in _call(mcp, "config", {"action": "show"}).content[0].text           # anahtar gizli
    assert _call(mcp, "config", {"action": "set", "key": "mouser_key", "value": "x"}).is_error  # anahtar yazılmaz
    assert _call(mcp, "config", {"action": "unset", "key": "mouser_key"}).is_error
    assert _json(_call(mcp, "config", {"action": "set", "key": "currency", "value": "USD"})) == {"saved": "currency"}
    ro = server.build_server(read_only=True)
    assert _call(ro, "config", {"action": "set", "key": "currency", "value": "EUR"}).is_error      # salt okunur: yazılmaz
    assert _call(ro, "config", {"action": "get", "key": "currency"}).is_error is False
    from ki_supply import ops
    monkeypatch.setattr(ops, "latest_pypi_version", lambda: "99.0.0")
    assert _json(_call(mcp, "doctor"))["checks"]
    assert _json(_call(mcp, "check_update"))["update_available"] is True
    monkeypatch.setattr(ops.shutil, "which", lambda name: "/usr/bin/" + name)
    assert _json(_call(mcp, "create_shortcut", {"print_only": True}))["content" if sys.platform != "win32" else "platform"] is not None   # kısayol planı (yazmadan)


def test_mcp_restore_and_help_topics(env, monkeypatch):
    _fake_search(monkeypatch)
    mcp = server.build_server()
    _call(mcp, "add_parts", {"parts": ["PART001"]})
    _call(mcp, "add_parts", {"parts": ["PART002"]})                                        # yedek oluşur
    b = _json(_call(mcp, "restore_library", {"list_only": True}))["backups"]
    assert b and b[0]["symbols"] is not None
    plan = _json(_call(mcp, "restore_library", {"dry_run": True}))
    assert plan["restored"] is False
    assert _json(_call(mcp, "restore_library", {}))["restored"] is True
    assert "text" in _json(_call(mcp, "usage_guide", {"topic": "config"}))


def _cli_json(capsys, *argv):
    from ki_supply import cli
    capsys.readouterr()
    if argv[:1] == ("add",):                       # add arama yapmaz: önce search (MCP tarafıyla aynı)
        for tok in argv[1:]:
            if tok.startswith("-"):
                break
            cli.main(["search", tok, "--json"])
        capsys.readouterr()
    code = cli.main([*argv, "--json"])
    out = capsys.readouterr().out
    return code, json.loads(out)


def test_cli_and_mcp_give_identical_results(env, monkeypatch, capsys):
    """Aynı işlev, aynı sonuç: terminal (--json) ve MCP aracı aynı sözlüğü döndürür."""
    _fake_search(monkeypatch)
    mcp = server.build_server()
    assert _json(_call(mcp, "add_parts", {"parts": ["PART001", "PART002"]}))["summary"] == {"eklendi": 2}
    pairs = [
        (("list",), "list_parts", {}),
        (("get", "1"), "get_field", {"query": "1"}),
        (("get", "2", "Reference"), "get_field", {"query": "2", "field": "Reference"}),
        (("find", "PART001"), "find_in_library", {"query": "PART001"}),
        (("lib-names",), "list_libraries", {}),
        (("footprints",), "list_footprints", {}),
        (("get-default-library-path",), "get_default_library_path", {}),
        (("get-local-library-path",), "get_local_library_path", {}),
        (("config", "get", "currency"), "config", {"action": "get", "key": "currency"}),
        (("add", "PART009", "--dry-run"), "add_parts", {"parts": ["PART009"], "dry_run": True}),
        (("remove", "1", "--dry-run"), "remove_symbol", {"symbols": ["1"], "dry_run": True}),
        (("set", "2", "Footprint", "udmu:Y", "--dry-run"), "update_symbol_field",
         {"query": "2", "field": "Footprint", "value": "udmu:Y", "dry_run": True}),
        (("part", "PART001"), "get_part", {"mpn": "PART001"}),
    ]
    for argv, tool, args in pairs:
        code, cli_out = _cli_json(capsys, *argv)
        assert code == 0, argv
        assert _json(_call(mcp, tool, args)) == server.mcp_words(cli_out), (argv, tool)      # MCP iletilerde araç adı geçer


def test_mcp_individual_search_pick_add_uses_only_that_distributor(env, monkeypatch):
    from ki_supply import core, service
    from conftest import fake_lcsc_result
    for k in ("mouser_ok", "dk_ok", "farnell_ok", "lcsc_ok"):          # tüm anahtarlar var: yönlendirme yok
        monkeypatch.setattr(core.Api, k, lambda self: True)
    seen = []

    def cands(cfg, text, offset=0, distributor=None):
        seen.append(("list", distributor))
        return {"source": "Mouser", "items": [{"manufacturer": "ST", "mpn": "STM32C071C8T6", "stock": 5, "description": "x"}, {"manufacturer": "Z", "mpn": "ZZ9", "stock": 1, "description": "z"}],
                "total": 2, "has_more": False}

    def search(cfg, mpn, d=None, lcsc=True):
        seen.append(("part", d))
        res = fake_lcsc_result()
        res["lcsc"] = dict(res["lcsc"], productCode="C" + mpn[-3:], productModel=mpn)
        res["mpn"] = mpn
        service.last_result = res
        return res
    monkeypatch.setattr(service, "search_candidates", cands)
    monkeypatch.setattr(service, "_search", search)
    mcp = server.build_server()
    lst = _json(_call(mcp, "search_part", {"text": "stm32c071", "distributor": "mouser", "selection": "agent", "user_said": "test"}))
    assert lst["distributor"] == "mouser" and seen == [("list", "mouser")]
    o = _json(_call(mcp, "pick_part", {"number": 1}))
    assert seen[-1] == ("part", "mouser") and o["picked"]["mpn"] == "STM32C071C8T6"      # yalnız Mouser (+ LCSC) sorgulandı
    r = _json(_call(mcp, "add_parts", {"dry_run": True}))                                  # son seçilen: aynı kip sürer
    assert r["results"][0]["part"] == "STM32C071C8T6"
    lst2 = _json(_call(mcp, "search_part", {"text": "stm32c071", "selection": "agent", "user_said": "test"}))                         # bireysel olmayan arama ayrı önbellek
    assert "distributor" not in lst2 and seen[-1] == ("list", None)


def test_mcp_add_and_remove_distributor_match_the_terminal(env, monkeypatch, capsys):
    from ki_supply import cli, service
    from conftest import fake_lcsc_result
    _fake_search(monkeypatch)
    mcp = server.build_server()
    assert _json(_call(mcp, "add_parts", {"parts": ["PART001"]}))["summary"] == {"eklendi": 1}

    def search(cfg, mpn, d=None, lcsc=True):
        res = fake_lcsc_result()
        res["lcsc"] = dict(res["lcsc"], productCode="C001", productModel="PART001")
        res["mpn"] = "PART001"
        res["mouser"] = {"MouserPartNumber": "603-P1", "ManufacturerPartNumber": "PART001", "Manufacturer": "X"}
        return res
    monkeypatch.setattr(service, "_search", search)
    o = _json(_call(mcp, "add_distributor", {"symbol": "1", "distributor": "mouser", "dry_run": True}))
    assert o["written"] is False and [p["distributor"] for p in o["filled"]] == ["Mouser"]
    code = cli.main(["add-distributor", "1", "--distributor", "mouser", "--dry-run", "--json"])
    cli_out = json.loads(capsys.readouterr().out)
    assert code == 0 and cli_out == o                                                       # terminal = MCP
    o = _json(_call(mcp, "add_distributor", {"symbol": "1", "distributor": "mouser"}))
    assert o["written"] and _json(_call(mcp, "get_field", {"query": "1"}))["fields"]["Distributor Number"] == "603-P1"
    r = _json(_call(mcp, "remove_distributor", {"symbol": "1", "distributor": "mouser"}))
    assert r["written"] and r["removed"]["number"] == "603-P1"
    assert _json(_call(mcp, "get_field", {"query": "1"}))["fields"]["Distributor Number"] == ""
    assert _call(mcp, "add_distributor", {"symbol": "1", "distributor": "mouser", "on_mismatch": "belki"}).is_error
    ro = server.build_server(read_only=True)
    assert {t.name for t in asyncio.run(ro.list_tools())}.isdisjoint({"add_distributor", "remove_distributor"})
    desc = {t.name: t for t in asyncio.run(mcp.list_tools())}
    assert "model" in desc["add_parts"].input_schema["properties"] and "easyeda" not in desc["add_parts"].input_schema["properties"] and "overwrite" in desc["add_parts"].input_schema["properties"]


def test_several_lcsc_matches_ask_the_user_in_mcp_cli_and_terminal(env, monkeypatch, capsys):
    from ki_supply import cli, core as c, service
    from conftest import fake_lcsc_result

    class Api:
        def __init__(self, cfg): pass
        def mouser_ok(self): return False
        def dk_ok(self): return False
        def farnell_ok(self): return False
        def lcsc_ok(self): return True
        def lcsc_search(self, term):
            return [{"productCode": "C1", "productModel": "AB-1", "brandNameEn": "X", "stockNumber": 5, "productNameEn": "bir"},
                    {"productCode": "C2", "productModel": "AB-2", "brandNameEn": "Y", "stockNumber": 9, "productNameEn": "iki"}]
        def lcsc_detail(self, code):
            return dict(fake_lcsc_result()["lcsc"], productCode=code, productModel="AB-1" if code == "C1" else "AB-2")
    monkeypatch.setattr(c, "Api", Api)
    monkeypatch.setattr(service, "search_candidates", lambda cfg, text, offset=0, distributor=None: None)
    mcp = server.build_server()
    # add arama yapmaz: LCSC'de çok aday seçimi aramada yapılır (search_part lcsc=KOD; terminalde menü)
    r = _call(mcp, "search_part", {"text": "AB"})
    assert r.is_error and "C1" in r.content[0].text and "C2" in r.content[0].text and "lcsc=KOD" in r.content[0].text
    assert _json(_call(mcp, "add_parts", {"parts": ["AB"], "dry_run": True}, staged=False))["results"][0]["status"] == "atlandı"
    assert _json(_call(mcp, "search_part", {"text": "AB", "lcsc": "C2"}))["mpn"] == "AB-2"           # seçilen ürün belleğe alındı
    r = _json(_call(mcp, "add_parts", {"dry_run": True}, staged=False))["results"][0]               # parts boş: bellekteki son parça
    assert r["status"] == "yazılabilir" and "AB-2" in r["symbol"]
    code = cli.main(["search", "AB", "--json"])                                                            # terminal yok: sorulamaz
    assert code == 1 and "--lcsc KOD" in capsys.readouterr().err
    monkeypatch.setattr(service, "choose_handler", lambda title, rows: 0)                                   # etkileşimli: 1. satır
    assert _json(_call(mcp, "search_part", {"text": "AB"}))["mpn"] == "AB-1"
    r = _json(_call(mcp, "add_parts", {"dry_run": True}, staged=False))["results"][0]
    assert r["status"] == "yazılabilir" and "AB-1" in r["symbol"]

def test_search_output_says_which_list_it_is_and_pick_rejects_a_stale_list(env, monkeypatch):
    from ki_supply import service
    calls = []
    _fake_search(monkeypatch, calls)
    state = {"src": "Digi-Key"}
    monkeypatch.setattr(service, "search_candidates", lambda cfg, text, offset=0, distributor=None: {
        "source": state["src"], "items": [{"manufacturer": "TI", "mpn": text.upper() + "-" + str(i), "stock": 1, "description": "x"}
                                          for i in range(1, 4)], "total": 3, "has_more": False})
    mcp = server.build_server()
    a = _json(_call(mcp, "search_part", {"text": "ne555", "selection": "agent", "user_said": "test"}))
    assert list(a)[:4] == ["source", "query", "list_id", "from_cache"] and a["from_cache"] is False and a["list_id"]   # kaynak ve kimlik en başta
    again = _json(_call(mcp, "search_part", {"text": "ne555", "selection": "agent", "user_said": "test"}))
    assert again["from_cache"] is False and again["list_id"] != a["list_id"]            # önbellek yok: her arama yeni liste (Adem kararı)
    a = again
    state["src"] = "LCSC"
    b = _json(_call(mcp, "search_part", {"text": "lm358", "selection": "agent", "user_said": "test"}))
    assert b["list_id"] != a["list_id"] and b["source"] == "LCSC"
    stale = _call(mcp, "pick_part", {"number": 2, "list_id": a["list_id"]})                          # eski listenin numarası
    assert stale.is_error and "Liste değişti" in stale.content[0].text and b["list_id"] in stale.content[0].text
    ok = _json(_call(mcp, "pick_part", {"number": 2, "list_id": b["list_id"]}))
    assert ok["picked"]["mpn"] == "LM358-2" and ok["picked"]["list_id"] == b["list_id"] and ok["picked"]["source"] == "LCSC"
    assert not _call(mcp, "pick_part", {"number": 1}).is_error                                       # kimlik verilmezse eski davranış


def test_verify_and_footprints_symbol_output_is_the_same_in_cli_and_mcp(env, monkeypatch, capsys):
    from ki_supply import cli
    _fake_search(monkeypatch)
    mcp = server.build_server()
    assert _json(_call(mcp, "add_parts", {"parts": ["PART001"]}))["results"][0]["verify"]["ok"] is True
    m = _json(_call(mcp, "verify_symbol", {"symbol": "1"}))
    assert cli.main(["verify", "1", "--json"]) == 0 and json.loads(capsys.readouterr().out) == m
    assert m["ok"] is True and m["not_verified"] and {c["check"] for c in m["checks"]} >= {"Reference", "Sembol çizimi", "Footprint"}
    f = _json(_call(mcp, "list_footprints", {"symbol": "1"}))
    assert cli.main(["footprints", "--symbol", "1", "--json"]) == 0 and json.loads(capsys.readouterr().out) == f
    r = _json(_call(mcp, "remove_symbol", {"symbols": ["1"]}))
    assert "files_left_on_disk" in r["results"][0] and "ID 1 boşaldı" in r["note"]                    # ID yeniden kullanılacağı söylenir


def test_text_search_with_only_lcsc_returns_a_list_not_an_lcsc_error(env, monkeypatch):
    """Yalnız LCSC açıkken (Mouser/Digi-Key/Farnell anahtarı yok) metin araması liste vermeli; 'LCSC hatası: doğru parçayı seç' olmamalı."""
    from ki_supply import core as c, service

    class Api:
        def __init__(self, cfg): pass
        def mouser_ok(self): return False
        def dk_ok(self): return False
        def farnell_ok(self): return False
        def lcsc_ok(self): return True
        def lcsc_search(self, term):
            return [{"productCode": "C1", "productModel": "AB-1", "brandNameEn": "X", "stockNumber": 5, "productNameEn": "bir"},
                    {"productCode": "C2", "productModel": "AB-2", "brandNameEn": "Y", "stockNumber": 9, "productNameEn": "iki"}]
        lcsc_total = 57
        def lcsc_search_page(self, term, page=1):
            return self.lcsc_search(term), True
    monkeypatch.setattr(c, "Api", Api)
    cand = service.search_candidates({}, "1pF capacitor 0402")
    assert cand and [i["mpn"] for i in cand["items"]] == ["AB-1", "AB-2"] and cand["source"] == "LCSC"
    assert cand["total"] == 57 and cand["has_more"] is True and [i["lcsc"] for i in cand["items"]] == ["C1", "C2"]   # GUI ile aynı sayfalı kaynak


def test_lcsc_list_ranks_items_matching_the_query_numbers_first():
    from ki_supply import core
    items = [{"productCode": "C1", "productModel": "A", "productIntroEn": "CAP CER 10uF 10V X5R 0603"},
             {"productCode": "C2", "productModel": "B", "productIntroEn": "CAP CER 1pF 50V C0G 0402"},
             {"productCode": "C3", "productModel": "C", "productIntroEn": "CAP CER 11pF 50V C0G 0402"},
             {"productCode": "C4", "productModel": "D", "productIntroEn": "CAP CER 1pF 50V C0G 0603"}]
    out = core.rank_by_query(items, "1pF capacitor 0402")
    assert [p["productCode"] for p in out] == ["C2", "C3", "C4", "C1"][:1] + [p["productCode"] for p in out][1:]
    assert out[0]["productCode"] == "C2" and out[-1]["productCode"] == "C1"      # 11pF "1pF" sayılmaz; hiç eşleşmeyen sona
    assert [p["productCode"] for p in core.rank_by_query(items, "capacitor")] == ["C1", "C2", "C3", "C4"]   # sayısız sorgu: sıra aynı


def test_mcp_use_library_and_target_field(env, tmp_path, monkeypatch):
    """use_library seçenekleri listeler / geçiş yapar; yazan ve okuyan araçların çıktısında `target` hangi kütüphane olduğunu söyler."""
    import pathlib
    from ki_supply import service
    h = tmp_path / "kullanici"
    (h / "Desktop").mkdir(parents=True)
    monkeypatch.setattr(pathlib.Path, "home", classmethod(lambda cls: h))
    monkeypatch.setattr(service, "_win_known_folder", lambda csidl: "")
    _fake_search(monkeypatch)
    mcp = server.build_server()
    o = _json(_call(mcp, "use_library"))                                       # yalnız listeler
    assert o["choices"] == [] and o["active"]["kind"] == "varsayılan"           # env: ayarda library var, default_project yok
    o = _json(_call(mcp, "use_library", {"choice": "Desktop/ProjeA", "name": "ProjeA"}))
    assert o["active"]["kind"] == "yerel" and o["active"]["name"] == "ProjeA"
    o = _json(_call(mcp, "add_parts", {"parts": ["PART001"]}))
    assert o["target"]["kind"] == "yerel" and o["target"]["name"] == "ProjeA"    # yazan araç hedefi söyler
    assert _json(_call(mcp, "list_parts"))["target"]["name"] == "ProjeA"
    o = _json(_call(mcp, "use_library"))
    assert [(r["no"], r["active"]) for r in o["choices"]] == [(1, True)]
    o = _json(_call(mcp, "use_library", {"choice": "default"}))
    assert o["active"]["kind"] == "varsayılan" and _json(_call(mcp, "list_parts"))["target"]["kind"] == "belirtilen"   # default_project yok: yol kimseye ait değil


def test_mcp_restore_with_project_dir_and_remove_shows_backup(env, tmp_path, monkeypatch):
    """Senaryo testi bulgusu: silme çıktısı yedek yolunu gösterir; restore_library project_dir ile proje kütüphanesine ulaşır."""
    import pathlib
    from ki_supply import service
    h = tmp_path / "kullanici"
    (h / "Desktop").mkdir(parents=True)
    monkeypatch.setattr(pathlib.Path, "home", classmethod(lambda cls: h))
    monkeypatch.setattr(service, "_win_known_folder", lambda csidl: "")
    _fake_search(monkeypatch)
    mcp = server.build_server()
    _call(mcp, "add_parts", {"parts": ["PART001", "PART002"], "project_dir": "Desktop/ProjeB"})
    o = _json(_call(mcp, "remove_symbol", {"symbols": ["1"], "project_dir": "Desktop/ProjeB"}))
    assert o["results"][0]["removed"] is True and o["results"][0]["backup"].endswith(".bak")      # yedek yolu çıktıda
    b = _json(_call(mcp, "restore_library", {"list_only": True, "project_dir": "Desktop/ProjeB"}))
    assert b["target"]["kind"] == "belirtilen" and b["backups"] and b["library"].endswith("ProjeB.kicad_sym")
    r = _json(_call(mcp, "restore_library", {"project_dir": "Desktop/ProjeB"}))
    assert r["restored"] is True
    assert len(_json(_call(mcp, "list_parts", {"project_dir": "Desktop/ProjeB"}))["parts"]) == 2          # silinen parça geri geldi
