"""Ayar dosyasının adı settings.json; eski ayar.json bir kez kopyalanır. Geçici klasörler."""
import json
import os

from ki_supply import core


def test_the_settings_file_is_called_settings_json():
    assert core.CONFIG_NAME == "settings.json"


def test_an_old_ayar_json_is_copied_once_and_left_in_place(env):
    folder = os.path.dirname(core.CONFIG_PATH)
    old = os.path.join(folder, "ayar.json")
    if os.path.exists(core.CONFIG_PATH):
        os.remove(core.CONFIG_PATH)
    with open(old, "w", encoding="utf-8") as f:
        json.dump({"currency": "USD"}, f)
    assert core.load_config()["currency"] == "USD"
    assert os.path.isfile(core.CONFIG_PATH) and os.path.isfile(old)
    core.save_config(dict(core.load_config(), currency="EUR"))
    assert core.load_config()["currency"] == "EUR"          # eski dosya yeni ayarı ezmez


def test_a_portable_folder_with_only_the_old_file_is_still_used(tmp_path, monkeypatch):
    monkeypatch.delenv("KI_SUPPLY_CONFIG_DIR", raising=False)
    monkeypatch.setattr(core, "program_dir", lambda: tmp_path)
    (tmp_path / "ayar.json").write_text("{}", encoding="utf-8")
    assert core.config_dir() == tmp_path
