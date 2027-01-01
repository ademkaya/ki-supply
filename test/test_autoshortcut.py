"""İlk açılışta kısayol program simgesiyle bir kez kendiliğinden eklenir."""
import pathlib
import sys

import pytest

from ki_supply import core, ops


@pytest.fixture
def home(tmp_path, monkeypatch):
    exe = tmp_path / "bin" / "ki-supply"
    exe.parent.mkdir()
    exe.write_text("#!/bin/sh\n")
    monkeypatch.setattr(sys, "argv", [str(exe)])
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setattr("shutil.which", lambda n: None)                 # PATH'te değil (pipx'in ilk kurulumundaki durum)
    monkeypatch.setattr(pathlib.Path, "home", classmethod(lambda cls: tmp_path))
    monkeypatch.delenv("KI_SUPPLY_CONFIG_DIR", raising=False)
    monkeypatch.setattr(core, "CONFIG_PATH", str(tmp_path / "cfg" / "settings.json"))
    return tmp_path


def entry(home):
    return home / ".local" / "share" / "applications" / "ki-supply.desktop"


def test_first_start_adds_a_menu_entry_with_the_program_icon(home):
    assert ops.first_run_shortcut() == str(entry(home))
    text = entry(home).read_text(encoding="utf-8")
    assert f'Exec="{home / "bin" / "ki-supply"}"' in text
    icon = next(line[5:] for line in text.splitlines() if line.startswith("Icon="))
    assert pathlib.Path(icon).is_file() and icon.endswith("ki-supply.svg") and icon.startswith(str(home))


def test_a_deleted_shortcut_is_not_brought_back(home):
    ops.first_run_shortcut()
    entry(home).unlink()
    assert ops.first_run_shortcut() is None and not entry(home).exists()


@pytest.mark.parametrize("change", ["profile", "python -m", "macos"])
def test_nothing_is_added_for_a_test_profile_a_module_run_or_macos(home, monkeypatch, change):
    if change == "profile":
        monkeypatch.setenv("KI_SUPPLY_CONFIG_DIR", str(home / "p"))
    elif change == "python -m":
        monkeypatch.setattr(sys, "argv", ["/x/ki_supply/__main__.py"])
    else:
        monkeypatch.setattr(sys, "platform", "darwin")
    assert ops.first_run_shortcut() is None and not entry(home).exists()


def test_a_failure_never_stops_the_program(home, monkeypatch):
    monkeypatch.setattr(ops, "_write_shortcut", lambda *a: (_ for _ in ()).throw(OSError("salt okunur")))
    assert ops.first_run_shortcut() is None


def test_the_windows_shortcut_gets_the_program_icon():
    script = ops.windows_shortcut_script("ki-supply", r"C:\a\ki-supply.exe", "", False, r"C:\b\favicon.ico")
    assert "IconLocation='C:\\b\\favicon.ico'" in script
    assert "IconLocation" not in ops.windows_shortcut_script("ki-supply", r"C:\a\ki-supply.exe", "", False)


def test_the_linux_menu_entry_is_listed_under_development_like_the_eda_tools():
    from ki_supply import ops
    text = ops.linux_desktop_entry("ki-supply", "/x/ki-supply", "", False)
    assert "\nCategories=Development;Science;Electronics;\n" in text


def test_the_menu_shows_the_name_with_a_capital_letter():
    from pathlib import Path
    from ki_supply import core, ops
    entry = ops._write_shortcut("ki-supply", "/x/ki-supply", "", False, print_only=True)
    if entry["platform"] == "linux":
        assert "\nName=Ki-Supply\n" in entry["content"] and entry["file"].endswith("ki-supply.desktop")
    wxs = (Path(core.__file__).parent.parent / "packaging" / "ki-supply.wxs").read_text(encoding="utf-8")
    assert wxs.count('Name="Ki-Supply" Description=') == 2
