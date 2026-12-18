"""Footprint yedekleri klasörün yanındaki TEK dosyada (<klasör>.bak, zip): her footprint'in son yedeği."""
import os
import zipfile

import pytest

from ki_supply import core


def lib(tmp_path):
    folder = tmp_path / "u.pretty"
    folder.mkdir()
    for n in ("A", "B"):
        (folder / f"{n}.kicad_mod").write_text(n + "1", encoding="utf-8")
    return folder


def entries(tmp_path):
    with zipfile.ZipFile(tmp_path / "u.pretty.bak") as z:
        return {n: z.read(n).decode() for n in z.namelist()}


def test_all_footprint_backups_share_one_file_and_overwrite(tmp_path):
    folder = lib(tmp_path)
    a, b = str(folder / "A.kicad_mod"), str(folder / "B.kicad_mod")
    core.backup_footprint(a)
    core.backup_footprint(b)
    (folder / "A.kicad_mod").write_text("A2", encoding="utf-8")
    assert core.backup_footprint(a) == str(folder) + ".bak"
    assert entries(tmp_path) == {"A.kicad_mod": "A2", "B.kicad_mod": "B1"}
    assert sorted(os.listdir(folder)) == ["A.kicad_mod", "B.kicad_mod"]


def test_old_per_file_backups_are_moved_into_it(tmp_path):
    folder = lib(tmp_path)
    (folder / "B.kicad_mod.bak").write_text("B-eski", encoding="utf-8")
    core.backup_footprint(str(folder / "A.kicad_mod"))
    assert entries(tmp_path)["B.kicad_mod"] == "B-eski" and not (folder / "B.kicad_mod.bak").exists()


def test_restore_swaps_the_footprint_with_its_backup(tmp_path):
    folder = lib(tmp_path)
    a = folder / "A.kicad_mod"
    core.backup_footprint(str(a))
    a.write_text("A2", encoding="utf-8")
    core.restore_footprint(str(a))
    assert a.read_text(encoding="utf-8") == "A1" and entries(tmp_path)["A.kicad_mod"] == "A2"
    with pytest.raises(ValueError):
        core.restore_footprint(str(folder / "B.kicad_mod"))


def test_a_foreign_file_with_that_name_is_not_overwritten(tmp_path):
    folder = lib(tmp_path)
    (tmp_path / "u.pretty.bak").write_text("başka", encoding="utf-8")
    with pytest.raises(OSError):
        core.backup_footprint(str(folder / "A.kicad_mod"))
    assert (tmp_path / "u.pretty.bak").read_text(encoding="utf-8") == "başka"


def test_the_single_undo_button_falls_back_to_the_backup(tmp_path):
    from ki_supply import webfootprint
    from test_webapp import MOD
    folder = lib(tmp_path)
    a = folder / "A.kicad_mod"
    a.write_text(MOD, encoding="utf-8")
    core.backup_footprint(str(a))
    a.write_text(MOD.replace("-1 0", "-2 0"), encoding="utf-8")
    webfootprint.forget()
    webfootprint.undo({"pretty_dir": str(folder)}, {"name": "A"}, {})          # program yeniden açılmış: oturum kaydı yok
    assert a.read_text(encoding="utf-8") == MOD


def test_a_briefly_locked_backup_file_is_retried(tmp_path, monkeypatch):
    folder = lib(tmp_path)
    real, fails = core.os.replace, [1, 1]

    def locked(a, b):
        if fails:
            fails.pop()
            raise PermissionError("kilitli")
        real(a, b)

    monkeypatch.setattr(core.os, "replace", locked)
    core.backup_footprint(str(folder / "A.kicad_mod"))
    assert entries(tmp_path)["A.kicad_mod"] == "A1"
