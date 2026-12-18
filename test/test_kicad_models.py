"""${KICADn_3DMODEL_DIR} KiCad dışında tanımlı değildir: kurulu KiCad'in model klasörüne bakılır."""
from ki_supply import core


def install(root, version):
    folder = root / "Programs" / "KiCad" / version / "share" / "kicad" / "3dmodels" / "D.3dshapes"
    folder.mkdir(parents=True)
    (folder / "a.step").write_text("x")
    return folder / "a.step"


def resolve(tmp_path, var):
    return core.resolve_model("${%s}/D.3dshapes/a.step" % var, str(tmp_path / "x.pretty"), {})


def test_kicads_own_model_folder_is_found_without_the_variable(tmp_path, monkeypatch):
    for name in ("KICAD8_3DMODEL_DIR", "KICAD9_3DMODEL_DIR", "KICAD10_3DMODEL_DIR"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setenv("ProgramFiles", str(tmp_path / "yok"))
    nine, ten = install(tmp_path, "9.0"), install(tmp_path, "10.0")
    assert resolve(tmp_path, "KICAD9_3DMODEL_DIR").replace("\\", "/") == nine.as_posix()      # aynı sürüm varsa o
    assert resolve(tmp_path, "KICAD10_3DMODEL_DIR").replace("\\", "/") == ten.as_posix()
    assert resolve(tmp_path, "KICAD8_3DMODEL_DIR").replace("\\", "/") == ten.as_posix()       # yoksa en yenisi
    assert core.is_kicad_model(str(ten)) and not core.is_kicad_model(str(tmp_path / "model3d" / "a.step"))


def test_the_wrl_of_a_kicad_model_lives_in_the_programs_folder(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setenv("ProgramFiles", str(tmp_path / "yok"))
    monkeypatch.setattr(core, "APP_DIR", str(tmp_path / "app"))
    step = install(tmp_path, "10.0")
    monkeypatch.setattr(core, "load_config", lambda: {"model_dir": str(tmp_path / "model3d"), "pretty_dir": str(tmp_path / "udmu.pretty")})
    wrl = core.wrl_of(str(step))
    assert wrl == str(tmp_path / "udmu.3dshapes" / "kicad" / "D.3dshapes" / "a.wrl")      # <kütüphane>.3dshapes; eski klasöre yazılmaz
    own = tmp_path / "model3d" / "b.step"
    assert core.wrl_of(str(own)) == str(tmp_path / "model3d" / "b.wrl")                 # kendi modeli: yanında
    (tmp_path / "udmu.3dshapes" / "kicad" / "D.3dshapes").mkdir(parents=True)
    with open(wrl, "w", encoding="utf-8") as f:
        f.write("#VRML V2.0 utf8\nShape { geometry IndexedFaceSet { coordIndex [0,1,2,-1] coord Coordinate { point [0 0 0, 1 0 0, 0 1 1] } } }\n")
    assert core.model_bbox3(str(step)) is not None                                      # ölçü oradan okunur
    monkeypatch.setattr(core, "load_config", lambda: {"model_dir": str(tmp_path / "model3d"), "pretty_dir": ""})
    assert core.wrl_of(str(step)) == str(tmp_path / "app" / "wrl_kicad" / "D.3dshapes" / "a.wrl")   # kütüphane seçilmemişse


def test_a_model_outside_the_model_folder_is_reported(tmp_path):
    from conftest import fake_lcsc_result  # noqa: F401
    from test_webapp import MOD
    own, other = tmp_path / "model3d", tmp_path / "baska"
    own.mkdir(); other.mkdir()
    for folder in (own, other):
        (folder / "a.step").write_text("x")

    def notes(folder, model_dir):
        text = MOD.rstrip()[:-1] + '  (model "%s")\n)\n' % (folder / "a.step").as_posix()
        r = core.analyze_footprint_text(text, str(tmp_path / "x.pretty"), "R1", {"model_dir": str(model_dir), "model_var": ""})
        return [t for level, t in core.footprint_issues(r) if level == "bilgi" and "klasörü dışında" in t]

    assert notes(other, own) and not notes(own, own) and not notes(other, "")


def test_footprints_inside_kicads_own_library_are_not_written(tmp_path, monkeypatch):
    import pytest

    from ki_supply import service, webfootprint
    from test_webapp import MOD
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setenv("ProgramFiles", str(tmp_path / "yok"))
    folder = tmp_path / "Programs" / "KiCad" / "10.0" / "share" / "kicad" / "footprints" / "R.pretty"
    folder.mkdir(parents=True)
    path = folder / "R1.kicad_mod"
    path.write_text(MOD, encoding="utf-8")
    webfootprint.CACHE.clear()
    with pytest.raises(service.ServiceError, match="KiCad"):
        webfootprint.save({"pretty_dir": str(folder)}, {"name": "R1", "density": "orta"}, {})
    assert path.read_text(encoding="utf-8") == MOD and not (folder / "R1.kicad_mod.bak").exists()
