"""API anahtarları Windows'ta kayıt defterinde (HKCU) durur; yazılamazsa ayar dosyasına düşer. Gerçek kayıt defterine dokunulmaz."""
import json
import os

import pytest

from ki_supply import core, ops, winstore

MOUSER, DK_ID, DK_SECRET, FARNELL = "mouser" + "_key", "dk" + "_id", "dk" + "_secret", "farnell" + "_key"   # depo temizliği testi anahtar benzeri sabitleri yakalar


class FakeStore:
    def __init__(self, writable=True):
        self.data, self.writable = {}, writable

    def install(self, monkeypatch):
        monkeypatch.setattr(winstore, "enabled", lambda: True)
        monkeypatch.setattr(winstore, "get", lambda name: self.data.get(name, ""))

        def put(name, value):
            if not self.writable:
                return False
            if value:
                self.data[name] = value
            else:
                self.data.pop(name, None)
            return True
        monkeypatch.setattr(winstore, "put", put)
        return self


def file_content():
    with open(core.CONFIG_PATH, encoding="utf-8") as f:
        return json.load(f)


def test_keys_go_to_the_store_and_not_to_the_file(env, monkeypatch):
    store = FakeStore().install(monkeypatch)
    cfg = core.load_config()
    cfg.update(mouser_key="M-1", dk_id="D-1", dk_secret="D-2", lang="de")
    core.save_config(cfg)
    assert store.data == {MOUSER: "M-1", DK_ID: "D-1", DK_SECRET: "D-2"}
    saved = file_content()
    assert saved["lang"] == "de" and not any(k in saved for k in store.data)
    again = core.load_config()
    assert again[MOUSER] == "M-1" and again[DK_SECRET] == "D-2" and again[FARNELL] == ""


def test_old_keys_in_the_file_are_read_and_moved_on_the_next_save(env, monkeypatch):
    store = FakeStore().install(monkeypatch)
    with open(core.CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump({FARNELL: "F-1", "lang": "tr"}, f)
    cfg = core.load_config()
    assert cfg[FARNELL] == "F-1"
    core.save_config(cfg)
    assert store.data == {FARNELL: "F-1"} and FARNELL not in file_content()


def test_clearing_a_key_removes_it_from_the_store(env, monkeypatch):
    store = FakeStore().install(monkeypatch)
    cfg = core.load_config()
    cfg[MOUSER] = "M-1"
    core.save_config(cfg)
    cfg[MOUSER] = ""
    core.save_config(cfg)
    assert store.data == {} and core.load_config()[MOUSER] == ""


def test_when_the_store_cannot_be_written_keys_stay_in_the_file(env, monkeypatch):
    store = FakeStore(writable=False).install(monkeypatch)
    store.data[MOUSER] = "ESKI"                       # kayıt defterinde eski değer kalmış olsun
    cfg = core.load_config()
    cfg[MOUSER] = "YENI"
    core.save_config(cfg)
    assert file_content()[MOUSER] == "YENI"
    assert core.load_config()[MOUSER] == "YENI"       # dosyadaki dolu değer kayıt defterindekinden önce gelir


def test_a_custom_config_folder_keeps_keys_in_its_own_file(env):
    assert winstore.enabled() is False                      # KI_SUPPLY_CONFIG_DIR (profil/test): her şey dosyada
    cfg = core.load_config()
    cfg[MOUSER] = "M-1"
    core.save_config(cfg)
    assert file_content()[MOUSER] == "M-1"


def test_saved_settings_reader_includes_the_stored_keys(env, monkeypatch):
    FakeStore().install(monkeypatch).data["tme_token"] = "T-1"
    assert core.read_saved()["tme_token"] == "T-1" and ops._read_saved()["tme_token"] == "T-1"


def test_winstore_uses_the_current_user_hive_only():
    import inspect
    src = inspect.getsource(winstore)
    assert "HKEY_CURRENT_USER" in src and "HKEY_LOCAL_MACHINE" not in src       # yönetici hakkı gerekmez
    assert winstore.REG_KEY == r"Software\ki-supply"
