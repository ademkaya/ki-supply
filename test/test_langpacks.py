"""Kullanıcının kendi dil dosyaları: <ayar klasörü>/languages/<kod>.json — İngilizce metin -> çeviri."""
import json

import pytest

from ki_supply import core, service, translate, webdata


@pytest.fixture
def cfgdir(tmp_path, monkeypatch):
    monkeypatch.setenv("KI_SUPPLY_CONFIG_DIR", str(tmp_path))
    return tmp_path


def put(cfgdir, name, data):
    folder = cfgdir / "languages"
    folder.mkdir(exist_ok=True)
    (folder / name).write_text(data if isinstance(data, str) else json.dumps(data), encoding="utf-8")


def test_pack_is_loaded_with_its_name_and_texts(cfgdir):
    put(cfgdir, "es.json", {"name": "Español", "texts": {"Library": "Biblioteca"}})
    packs = translate.load_packs(cfgdir / "languages")
    assert packs["es"]["name"] == "Español" and packs["es"]["texts"] == {"Library": "Biblioteca"}


def test_pack_without_name_uses_its_code(cfgdir):
    put(cfgdir, "fr.json", {"texts": {}})
    assert translate.load_packs(cfgdir / "languages")["fr"]["name"] == "fr"


@pytest.mark.parametrize("name, data", [("bozuk.json", "{ bu json değil"), ("es.json", ["liste"]), ("es.json", {"texts": ["x"]}),
                                        ("tr.json", {"texts": {}}), ("en.json", {"texts": {}}), ("Español.json", {"texts": {}}),
                                        ("xx.txt", {"texts": {}})])
def test_bad_or_reserved_packs_are_skipped(cfgdir, name, data):
    put(cfgdir, name, data)
    assert translate.load_packs(cfgdir / "languages") == {}


def test_missing_folder_means_no_packs(cfgdir):
    assert translate.load_packs(cfgdir / "languages") == {}


def test_non_text_values_in_a_pack_are_ignored(cfgdir):
    put(cfgdir, "es.json", {"texts": {"Library": "Biblioteca", "Dark theme": 5, "Light theme": ""}})
    assert translate.load_packs(cfgdir / "languages")["es"]["texts"] == {"Library": "Biblioteca"}


def test_web_rows_use_the_pack_and_fall_back_to_english(cfgdir):
    put(cfgdir, "es.json", {"name": "Español", "texts": {"Library": "Biblioteca"}})
    out = webdata.translations({"lang": "es"})
    rows = {r[0]: r[1] for r in out["rows"]}
    assert out["lang"] == "es" and rows["Kütüphane"] == "Biblioteca" and rows["Koyu tema"] == "Dark theme"


def test_language_without_a_pack_falls_back_to_english(cfgdir):
    out = webdata.translations({"lang": "fr"})
    assert out["lang"] == "en" and out["rows"]


def test_default_language_is_english(cfgdir, monkeypatch):
    monkeypatch.delenv("KI_SUPPLY_LANG", raising=False)
    assert translate.resolve_lang(None) == "en"
    assert core.load_config()["lang"] == "en"
    assert webdata.translations({})["lang"] == "en" and webdata.translations({})["rows"]


def test_explicit_language_beats_the_environment_and_the_default(monkeypatch):
    monkeypatch.setenv("KI_SUPPLY_LANG", "de")
    assert translate.resolve_lang(None) == "de" and translate.resolve_lang("tr") == "tr"
    monkeypatch.setenv("KI_SUPPLY_LANG", "xx")
    assert translate.resolve_lang(None) == "en" and translate.resolve_lang("zz") == "en"


def test_settings_list_built_in_and_pack_languages(cfgdir):
    put(cfgdir, "es.json", {"name": "Español", "texts": {}})
    assert webdata.settings({})["languages"] == {"tr": "Türkçe", "en": "English", "de": "Deutsch", "es": "Español"}


def test_a_pack_language_can_be_saved_but_an_unknown_one_cannot(cfgdir):
    put(cfgdir, "es.json", {"name": "Español", "texts": {}})
    webdata.save_settings({"lang": "es"})
    assert core.load_config()["lang"] == "es"
    with pytest.raises(service.ServiceError):
        webdata.save_settings({"lang": "fr"})


def test_browser_command_help_defaults_to_english(monkeypatch):
    from ki_supply import gui_args
    monkeypatch.delenv("KI_SUPPLY_LANG", raising=False)
    text = gui_args.parse(["--help"], "ayar.json")[1]
    assert "Adds electronic parts" in text and "elektronik parça ekler" not in text
    assert "elektronik parça ekler" in gui_args.parse(["--help", "--lang", "tr"], "ayar.json")[1]


def test_repo_ships_a_language_template_with_every_interface_text():
    from pathlib import Path
    f = Path(__file__).resolve().parent.parent / "languages" / "template.json"
    data = json.loads(f.read_text(encoding="utf-8"))
    assert data["name"] == "" or isinstance(data["name"], str)
    wanted = {row[1].strip() for row in translate.I18N_ROWS}
    assert set(data["texts"]) == wanted                          # eksik ya da fazla anahtar yok; şablon güncel tutulur
    assert all(v == "" for v in data["texts"].values())          # çeviriler boş: doldurulmayan metin İngilizce kalır


def test_template_file_is_not_loaded_as_a_language(cfgdir):
    from pathlib import Path
    src = Path(__file__).resolve().parent.parent / "languages" / "template.json"
    put(cfgdir, "template.json", src.read_text(encoding="utf-8"))
    assert translate.load_packs(str(cfgdir / "languages")) == {}


def test_language_template_is_not_git_ignored():
    import subprocess
    from pathlib import Path
    root = Path(__file__).resolve().parent.parent
    r = subprocess.run(["git", "check-ignore", "languages/template.json"], cwd=root, capture_output=True)
    assert r.returncode == 1                                     # 1: yok sayılmıyor (commit'e girer)
