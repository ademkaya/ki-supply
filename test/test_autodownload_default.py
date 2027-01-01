"""İlk kurulumda "Kaydederken indir" kapalı: 'Model indir' düğmesi görünür. Kayıtlı tercih korunur."""
from ki_supply import core


def test_new_install_has_automatic_download_off(tmp_path, monkeypatch):
    monkeypatch.setattr(core, "CONFIG_PATH", str(tmp_path / "settings.json"))
    assert core.load_config()["easyeda_enabled"] is False


def test_a_saved_choice_is_kept(tmp_path, monkeypatch):
    monkeypatch.setattr(core, "CONFIG_PATH", str(tmp_path / "settings.json"))
    (tmp_path / "settings.json").write_text('{"easyeda_enabled": true}', encoding="utf-8")
    assert core.load_config()["easyeda_enabled"] is True
