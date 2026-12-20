import json
import pytest

from ki_supply import core, gui_args, launch


def test_help_version_and_lang():
    args, text = gui_args.parse(["--help"], "C:/x/ayar.json")
    assert "--config-dir" in text and "C:/x/ayar.json" in text and "Başlatmak için" in text
    _, en = gui_args.parse(["--lang", "en", "--help"])
    assert "To start, just run" in en
    _, de = gui_args.parse(["--lang", "de", "--help"])
    assert "To start, just run" in de                                   # Deutsch yok: English gösterilir
    assert gui_args.parse(["--version"])[1].startswith("ki-supply ")


def test_validation():
    for bad in (["--lang", "fr"], ["--mode", "xx", "--part", "A1"], ["--mode", "mpn"], ["--column", "H"], ["--bilinmeyen"]):
        with pytest.raises(gui_args.ArgsError):
            gui_args.parse(bad)
    args, text = gui_args.parse(["--part", "GRM155", "--mode", "mpn", "--bom", "a.xlsx", "--column", "H", "--lang", "en"])
    assert text is None and gui_args.MODES[args.mode] == "Otomatik"            # eski --mode mpn hata vermez, Otomatik olur
    assert gui_args.overrides(args) == {"lang": "en", "library": None, "pretty_dir": None, "model_dir": None}


def test_early_config_dir(monkeypatch):
    monkeypatch.delenv("KI_SUPPLY_CONFIG_DIR", raising=False)
    launch.early_config_dir(["--config-dir", "/tmp/a"])
    import os
    assert os.environ["KI_SUPPLY_CONFIG_DIR"] == "/tmp/a"
    launch.early_config_dir(["--config-dir=/tmp/b"])
    assert os.environ["KI_SUPPLY_CONFIG_DIR"] == "/tmp/b"
    monkeypatch.delenv("KI_SUPPLY_CONFIG_DIR")


def test_overrides_apply_but_are_not_persisted(env, monkeypatch):
    saved = core.load_config()
    saved.update(library="/dosya/gercek.kicad_sym", lang="tr")
    core.save_config(saved)
    monkeypatch.setattr(core, "OVERRIDES", {"library": "/gecici/oturum.kicad_sym", "lang": "en"})
    cfg = core.load_config()
    assert cfg["library"] == "/gecici/oturum.kicad_sym" and cfg["lang"] == "en"
    cfg["currency"] = "USD"                                  # arayüz bir ayarı değiştirip kaydeder
    core.save_config(cfg)
    on_disk = json.load(open(core.CONFIG_PATH, encoding="utf-8"))
    assert on_disk["library"] == "/dosya/gercek.kicad_sym" and on_disk["lang"] == "tr" and on_disk["currency"] == "USD"
    cfg["lang"] = "de"                                       # kullanıcı oturumda dili bilerek değiştirirse kalıcı olur
    core.save_config(cfg)
    assert json.load(open(core.CONFIG_PATH, encoding="utf-8"))["lang"] == "de"


def test_search_mode_menu_is_auto_plus_four_individual():
    assert core.SEARCH_MODES == ("Otomatik", "Yalnız Digi-Key", "Yalnız Mouser", "Yalnız Farnell", "Yalnız LCSC", "Yalnız TME")
    assert gui_args.parse(["--part", "NE555", "--mode", "only-lcsc"])[0].mode == "only-lcsc"


def test_gui_independent_individual_search_and_model_button_source_level():
    """GUI bu ortamda çalıştırılamaz (tkinter yok): kaynak düzeyinde. Bireysel arama LCSC'ye gitmez ve soru sormaz; 'Model indir' düğmesi var."""
    import pathlib
    src = (pathlib.Path(__file__).resolve().parent.parent / "ki_supply" / "gui.py").read_text(encoding="utf-8")
    assert "def download_model" in src and "self.model_btn" in src and "def _model_ready" in src and "def _fill_lcsc_slot" in src
    body = src[src.index("def _ask_files_after_pick"):src.index("def download_model")]
    assert "askyesno" not in body and "self._files_choice = False" in body            # bireysel arama: soru yok, LCSC'ye gidilmez
    assert "name_dist=None if only else name_source(self.cfg)" in src                  # ad için de başka distribütöre gidilmez
    assert 'if not getattr(self, "_ask_files", False):' in src                         # dosya kutusu yalnız Otomatik aramada
    assert "pick_lcsc(self.api.lcsc_search(mpn)" in src                                # LCSC kodu kurallı temin edilir (sessiz seçim yok)
