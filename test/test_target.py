"""Hedef kütüphane seçimi, sonuç birleştirme ve arama kipleri."""

import pytest

from ki_supply import core, service


def test_single_distributor_search_modes_exist():
    from ki_supply import gui_args
    assert set(core.ONLY_MODES) <= set(core.SEARCH_MODES) and set(core.ONLY_MODES.values()) == {"dk", "mouser", "farnell", "lcsc", "tme"}
    assert gui_args.MODES["only-lcsc"] == "Yalnız LCSC" and gui_args.parse(["--part", "NE555", "--mode", "only-mouser"])[0].mode == "only-mouser"


def test_individual_searches_accumulate_on_the_screen_part():
    from ki_supply import browser
    dk = {"dk": {"x": 1}, "lcsc": {"productCode": "C1"}, "mpn": "NE555PWR", "notes": ["a"]}
    mo = {"mouser": {"y": 2}, "lcsc": {"productCode": "C9"}, "mpn": "NE555PWR", "notes": ["a", "b"]}
    out = browser.merge_results(dk, mo, {"mouser"})
    assert out["dk"] == {"x": 1} and out["mouser"] == {"y": 2}            # Digi-Key silinmedi, Mouser eklendi
    assert out["lcsc"]["productCode"] == "C1" and out["notes"] == ["a", "b"]  # ilk LCSC kalır
    assert browser.merge_results(dk, mo, {"lcsc"})["lcsc"]["productCode"] == "C9"   # LCSC aranırsa yenilenir
    assert browser.merge_results(dk, mo, None) is mo and browser.merge_results(None, mo, {"mouser"}) is mo
    other = dict(mo, mpn="BAMBASKA")
    assert browser.merge_results(dk, other, {"mouser"}, ask=lambda a, b: False) is other   # Hayır: yeni parça tek başına
    assert "dk" in browser.merge_results(dk, other, {"mouser"}, ask=lambda a, b: True)       # Evet: birikir


def test_target_info_applies_the_local_project_without_touching_the_saved_settings(env, tmp_path, monkeypatch):
    import pathlib
    from ki_supply import ops, state
    h = tmp_path / "kullanici"
    (h / "Desktop").mkdir(parents=True)
    monkeypatch.setattr(pathlib.Path, "home", classmethod(lambda cls: h))
    monkeypatch.setattr(service, "_win_known_folder", lambda csidl: "")
    base = dict(core.load_config())
    t = ops.target_info(base)
    assert t["kind"] == "varsayılan" and t["cfg"] is base and t["error"] == ""
    ops.set_local_library_path(base, "Desktop/Projem", "Projem")
    t = ops.target_info(base)
    assert t["kind"] == "yerel" and t["name"] == "Projem" and t["cfg"]["library"].endswith("Projem.kicad_sym")
    assert t["cfg"]["pretty_dir"].endswith("Projem.pretty") and t["cfg"].get("model_ref_prefix", "").startswith("${KIPRJMOD}")
    assert base["library"] == env["library"] and core.load_config()["library"] == env["library"]   # kalıcı ayar bozulmadı
    st = state.load()
    st["active_project"] = str(h / "Desktop" / "yok-boyle-klasor")                                 # silinmiş/yanlış klasör
    state.save(st)
    t = ops.target_info(base)
    assert t["kind"] == "yerel" and t["cfg"] is base                                               # hata: etkin ayar değişmez
    ops.remove_local_library_path(base)
    assert ops.target_info(base)["kind"] == "varsayılan"


def test_target_items_are_only_default_and_one_local():
    from ki_supply import browser
    default = {"kind": "varsayılan", "name": "UDMU", "folder": "", "cfg": {}, "error": ""}
    recents = [["C:\\Users\\a\\Desktop\\Projem", "Projem"], ["D:\\x\\Test", "Test"]]
    items, cur = browser.target_items(default, "UDMU", recents)
    assert [i["label"] for i in items] == ["Varsayılan: UDMU", "Yerel: Projem (Desktop\\Projem)"] and cur == 0
    local = {"kind": "yerel", "name": "Test", "folder": "D:\\x\\Test", "cfg": {}, "error": ""}
    items, cur = browser.target_items(local, "UDMU", recents)
    assert [i["kind"] for i in items] == ["default", "local"] and items[1]["folder"] == "D:\\x\\Test" and cur == 1
    items, cur = browser.target_items(default, "UDMU", None)
    assert items[1] == {"kind": "new", "label": "Yerel: seç..."} and cur == 0


def test_gui_can_pick_any_folder_but_cli_and_mcp_keep_the_system_folder_rule(env, tmp_path, monkeypatch):
    import pathlib
    from ki_supply import ops, state, server
    import asyncio
    h = tmp_path / "kullanici"
    (h / "Desktop").mkdir(parents=True)
    monkeypatch.setattr(pathlib.Path, "home", classmethod(lambda cls: h))
    monkeypatch.setattr(service, "_win_known_folder", lambda csidl: "")
    monkeypatch.setattr(service, "_system_reason", lambda p, roots: "Sistem sürücüsünde yasak.")   # kuralın reddettiği yer
    folder = str(tmp_path / "baska" / "Projem")
    with pytest.raises(service.ServiceError):
        ops.set_local_library_path(core.load_config(), folder, "Projem")                           # terminal/MCP yolu: reddedilir
    out = ops.set_local_library_path(core.load_config(), folder, "Projem", trusted=True)           # arayüz: kişi seçti
    assert out["local_library_path"] and state.load()["active_project_trusted"] is True
    t = ops.target_info(core.load_config())
    assert t["kind"] == "yerel" and t["error"] == "" and t["cfg"]["library"].endswith("Projem.kicad_sym")
    assert ops.effective_cfg(True)["library"].endswith("Projem.kicad_sym")                         # terminal/MCP de bu klasörü kullanır
    assert ops.get_local_library_path({})["local_library_path"]
    mcp = server.build_server()
    with pytest.raises(Exception) as e:
        asyncio.run(mcp.call_tool("set_local_library_path", {"folder": str(tmp_path / "baska" / "Baska")}))
    assert "yasak" in str(e.value)                                                                 # MCP yeni klasör seçemez
    assert state.load()["active_project_trusted"] is True and state.load()["active_project"].endswith("Projem")
    ops.remove_local_library_path({})
    assert "active_project_trusted" not in state.load()


def test_path_given_by_the_user_is_kept_and_a_link_or_mapped_drive_is_reported(env, tmp_path, monkeypatch):
    """Gerileme: Windows'ta D: eşlenmiş ağ sürücüsüyse Path.resolve() yolu sessizce \\\\sunucu\\paylaşım'a çeviriyordu."""
    import os
    import pathlib
    from ki_supply import ops
    h = tmp_path / "kullanici"
    (h / "Desktop").mkdir(parents=True)
    real = tmp_path / "gercek_yer"
    real.mkdir()
    link = h / "Desktop" / "Baglanti"
    try:
        os.symlink(real, link, target_is_directory=True)                   # sürücü eşlemesinin Linux karşılığı
    except (OSError, NotImplementedError):
        pytest.skip("sembolik bağlantı oluşturulamıyor")
    monkeypatch.setattr(pathlib.Path, "home", classmethod(lambda cls: h))
    monkeypatch.setattr(service, "_win_known_folder", lambda csidl: "")
    monkeypatch.setattr(service, "_system_reason", lambda p, roots: "")
    folder = service.resolve_project_dir(str(link / "Proje"))
    assert str(folder) == str(link / "Proje")                              # kullanıcının yazdığı yol korunur, çözülmez
    out = ops.set_local_library_path(core.load_config(), str(link / "Proje"), "Proje", trusted=True)
    assert out["local_library_path"] == str(link / "Proje")
    assert out["resolved"] == str(real / "Proje") and "doğru yer mi" in out["path_note"] and out["requested"] == str(link / "Proje")
    plain = ops.set_local_library_path(core.load_config(), str(h / "Desktop" / "Duz"), "Duz", trusted=True)
    assert "resolved" not in plain and "path_note" not in plain             # fark yoksa ek alan yok


def test_terminal_download_prompt_maps_answers(monkeypatch):
    from ki_supply import cli

    class A:
        lang = "tr"
        json = False
    ask = cli._make_easyeda_ask(A())
    for typed, expected in (("", True), ("e", True), ("h", False), ("H", False), ("i", None), ("iptal", None)):
        monkeypatch.setattr("builtins.input", lambda q, t=typed: t)
        assert ask("C25804", "ad") is expected, typed
