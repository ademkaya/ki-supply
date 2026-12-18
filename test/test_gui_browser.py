"""Kütüphane gezgini penceresinin akış mantığı. tkinter bu ortamda olmayabilir: yerine sahte modül konur, pencere
bileşenleri sahte; denenen şey akış (hangi service çağrısı, hangi soru, hangi sırayla)."""
import sys
import types
from unittest.mock import MagicMock

import pytest

from ki_supply import core, service
from conftest import fake_lcsc_result


@pytest.fixture
def gb(monkeypatch):
    tk = types.ModuleType("tkinter")
    for name in ("Tk", "Toplevel", "StringVar", "Listbox", "Canvas", "Text", "Frame", "Label", "Entry", "Menu", "Scrollbar",
                 "Button", "Checkbutton", "IntVar", "BooleanVar", "PhotoImage", "TclError"):
        setattr(tk, name, MagicMock(name=name))
    tk.TclError = type("TclError", (Exception,), {})
    tk.ttk, tk.messagebox, tk.filedialog = MagicMock(), MagicMock(), MagicMock()
    monkeypatch.setitem(sys.modules, "tkinter", tk)
    monkeypatch.setitem(sys.modules, "tkinter.ttk", tk.ttk)
    monkeypatch.setitem(sys.modules, "tkinter.messagebox", tk.messagebox)
    monkeypatch.setitem(sys.modules, "tkinter.filedialog", tk.filedialog)
    for m in ("ki_supply.i18n", "ki_supply.gui_browser"):
        monkeypatch.delitem(sys.modules, m, raising=False)
    import ki_supply.gui_browser as g
    yield g
    service.confirm_handler = None
    for m in ("ki_supply.i18n", "ki_supply.gui_browser"):
        sys.modules.pop(m, None)


def _browser(gb, fake):
    app = MagicMock()
    app.cfg = app.eff = fake
    app.run_on_main = lambda f, *a: f(*a)
    b = gb.LibraryBrowser.__new__(gb.LibraryBrowser)
    b.app, b.root, b.win = app, app.root, MagicMock()
    b.root.after = lambda ms, f=None, *a: f(*a) if f else None
    b.tree, b.q, b.info = MagicMock(), MagicMock(), MagicMock()
    b.q.get.return_value = ""
    b._thread = lambda work: work()                       # arka plan yerine hemen
    return b, app


def test_browser_shows_rows_and_flags(gb, env, monkeypatch):
    monkeypatch.setattr(service, "_search", lambda cfg, q, d=None, lcsc=True: fake_lcsc_result())
    service.add_part(env, "C25804", confirm=True)
    b, _ = _browser(gb, env)
    b.refresh()
    assert len(b.rows) == 1 and b.shown == b.rows
    vals = b.tree.insert.call_args.kwargs["values"]
    assert vals[0] == 1 and vals[6] == "C25804" and vals[8] == "✓–––" and vals[7] == ""      # ID, LCSC numarası, çizim var / footprint yok / 3D yok
    b.q.get.return_value = "yok-böyle-bir-şey"
    b.fill()
    assert b.shown == []


def test_remove_distributor_and_symbol_from_the_browser(gb, env, monkeypatch):
    monkeypatch.setattr(service, "_search", lambda cfg, q, d=None, lcsc=True: fake_lcsc_result())
    service.add_part(env, "C25804", confirm=True)
    b, _ = _browser(gb, env)
    b.refresh()
    b.tree.selection.return_value = ("0",)
    b._ask = lambda title, values, ask_text: (values[0][0], "")
    monkeypatch.setattr(gb.messagebox, "askyesno", lambda *a, **k: True)
    b.remove_distributor()
    assert service.read_symbol(env, b.shown[0]["symbol"])["fields"]["Distributor Number 3"] == ""
    b.remove_symbol()
    assert not core.library_symbol_names(env["library"])


def test_gui_sources_compile_and_new_search_modes_exist():
    import py_compile
    from pathlib import Path
    from ki_supply import gui_args
    root = Path(__file__).resolve().parent.parent / "ki_supply"
    for f in ("gui.py", "gui_browser.py", "browser.py"):
        py_compile.compile(str(root / f), doraise=True)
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


def test_double_click_loads_all_fields_into_the_main_screen_and_closes_the_browser(gb, env, monkeypatch):
    monkeypatch.setattr(service, "_search", lambda cfg, q, d=None, lcsc=True: fake_lcsc_result())
    service.add_part(env, "C25804", confirm=True)
    b, app = _browser(gb, env)
    b.refresh()
    b.tree.selection.return_value = ("0",)
    app.vars = {f: MagicMock() for f in core.FIELD_NAMES}
    b.load_to_main()
    app.clear_all.assert_called_once()                                             # eski ekran ve birikim sıfırlanır
    app.vars["Distributor Number 3"].set.assert_called_with("C25804")                # alanlar ana ekrana yazıldı
    app.vars["Reference"].set.assert_called_with("R")
    app.name_var.set.assert_called_with(b.shown[0]["symbol"])
    b.win.destroy.assert_called_once() and app.root.lift.assert_called_once()        # gezgin kapanır, ana ekran öne gelir


def test_browser_has_no_add_distributor_and_only_remove_actions_in_the_menu(gb):
    assert not hasattr(gb.LibraryBrowser, "add_distributor")                          # gezgin yalnız inceler; ekleme ana ekranda
    import inspect
    src = inspect.getsource(gb)
    assert "Distribütör ekle" not in src and "Distribütör kaldır" in src and "Sembolü sil" in src and "<Button-3>" in src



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


def test_gui_save_and_footprint_matching_use_the_effective_settings_not_the_saved_ones():
    import ast
    from pathlib import Path
    src = (Path(__file__).resolve().parent.parent / "ki_supply" / "gui.py").read_text(encoding="utf-8")
    funcs = {n.name: ast.get_source_segment(src, n) for n in ast.walk(ast.parse(src)) if isinstance(n, ast.FunctionDef)}
    assert "SaveFlow(eff," in funcs["save"] and 'eff.get("library")' in funcs["save"] and "_target[\"error\"]" in funcs["save"]
    assert "self.eff" in funcs["fp_list"] and "self.eff" in funcs["fp_values"] and "self.eff" in funcs["_update_lib_info"]
    assert "project_root" in funcs["_fp_paths"]                                                  # ${KIPRJMOD} çözümü
    assert "self.cfg[" not in funcs["refresh_target"] and "self.cfg[" not in funcs["on_target_selected"]   # yerel yollar kalıcı ayara yazılmaz


def test_gui_sources_have_no_undefined_names():
    """tkinter bu ortamda yok: arayüz kodu çalıştırılamadığı için tanımsız ad (NameError) hatası pyflakes ile yakalanır."""
    pyflakes_api = pytest.importorskip("pyflakes.api")
    from pyflakes import messages
    from pathlib import Path
    root = Path(__file__).resolve().parent.parent / "ki_supply"
    found = []

    class Rep:
        def unexpectedError(self, filename, msg):
            found.append(f"{filename}: {msg}")

        def syntaxError(self, filename, msg, lineno, offset, text):
            found.append(f"{filename}:{lineno}: {msg}")

        def flake(self, m):
            if isinstance(m, messages.UndefinedName):
                found.append(f"{m.filename}:{m.lineno}: tanımsız ad {m.message_args[0]}")
    for f in ("gui.py", "gui_browser.py", "browser.py"):
        pyflakes_api.check((root / f).read_text(encoding="utf-8"), str(root / f), Rep())
    assert not found, "\n".join(found)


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


def test_gui_target_block_lives_in_the_right_pane_below_the_info_box_with_the_save_button():
    from pathlib import Path
    src = (Path(__file__).resolve().parent.parent / "ki_supply" / "gui.py").read_text(encoding="utf-8")
    assert "tgt = ttk.Frame(right)" in src and "self.save_btn = ttk.Button(tgt," in src          # bilgi kutusuyla aynı sol kenar
    assert 'tgt.pack(side="bottom", fill="x"' in src and src.index("tgt = ttk.Frame(right)") < src.index("tf = ttk.Frame(right)")
    assert "self.log_frame = ttk.Frame(left)" in src and "left.rowconfigure(self.log_row, weight=1)" in src      # günlük: formun altındaki boşlukta
    assert "_restore_after_log" in src
    assert "tgt = ttk.Frame(bottom)" not in src


def test_gui_shows_a_moving_indicator_while_searching_and_pauses_it_in_selection_windows():
    import ast
    from pathlib import Path
    src = (Path(__file__).resolve().parent.parent / "ki_supply" / "gui.py").read_text(encoding="utf-8")
    f = {n.name: ast.get_source_segment(src, n) for n in ast.walk(ast.parse(src)) if isinstance(n, ast.FunctionDef)}
    assert 'ttk.Progressbar(sbar, mode="indeterminate"' in src
    assert "_spin(True)" in f["search"] and "_spin(True)" in f["open_last_list"]                     # arama başlayınca döner
    for end in ("_apply", "_fail", "_cancelled"):
        assert "_spin(False)" in f[end], end                                                          # her bitişte (başarı/hata/iptal) durur
    for dlg in ("choose_dialog", "_product_window"):
        assert "_spin(False)" in f[dlg] and "_spin_resume()" in f[dlg], dlg                           # kullanıcı seçerken durur, dönünce sürer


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


def test_gui_save_asks_before_downloading_from_lcsc_and_the_terminal_prompt_maps_answers(monkeypatch):
    import ast
    from pathlib import Path
    from ki_supply import cli
    src = (Path(__file__).resolve().parent.parent / "ki_supply" / "gui.py").read_text(encoding="utf-8")
    f = {n.name: ast.get_source_segment(src, n) for n in ast.walk(ast.parse(src)) if isinstance(n, ast.FunctionDef)}
    save = f["save"]
    assert "askyesnocancel" in save and save.index("askyesnocancel") < save.index("self._easyeda(lcsc)")      # önce sor, sonra indir
    assert '"easyeda_ask"' in src and "want_ee" in save
    class A:
        lang = "tr"
        json = False
    ask = cli._make_easyeda_ask(A())
    for typed, expected in (("", True), ("e", True), ("h", False), ("H", False), ("i", None), ("iptal", None)):
        monkeypatch.setattr("builtins.input", lambda q, t=typed: t)
        assert ask("C25804", "ad") is expected, typed
