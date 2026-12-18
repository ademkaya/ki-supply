"""Klasör seçilince sembol, footprint ve 3D yerleri kendiliğinden algılanır (07.12.2026)."""
import pytest

from ki_supply import service


def _touch(root, *rel):
    for r in rel:
        p = root / r
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("x", encoding="utf-8")


def test_own_layout_is_recognised_by_names(tmp_path):
    _touch(tmp_path, "UDMU.kicad_sym", "udmu.pretty/a.kicad_mod", "model3d/a.STEP", "lib/TEMP.pretty/b.kicad_mod",
           "sim_models/x.lib")
    (tmp_path / "lib" / "TEMP.3dshapes").mkdir()
    lay = service.project_layout(tmp_path)
    assert (lay["name"], lay["library"], lay["pretty"], lay["models"]) == (
        "UDMU", tmp_path / "UDMU.kicad_sym", tmp_path / "udmu.pretty", tmp_path / "model3d")


def test_empty_folder_gets_the_lib_layout(tmp_path):
    lay = service.project_layout(tmp_path)
    n = tmp_path.name
    assert lay["library"] == tmp_path / "lib" / f"{n}.kicad_sym"
    assert lay["pretty"] == tmp_path / "lib" / f"{n}.pretty" and lay["models"] == tmp_path / "lib" / f"{n}.3dshapes"


def test_several_libraries_need_a_name(tmp_path):
    _touch(tmp_path, "A.kicad_sym", "B.kicad_sym", "B.pretty/b.kicad_mod")
    with pytest.raises(service.ServiceError, match="A, B"):
        service.project_layout(tmp_path)
    assert service.project_layout(tmp_path, "b")["library"] == tmp_path / "B.kicad_sym"
    new = service.project_layout(tmp_path, "C")                                   # yeni ad: başkasının .pretty'si alınmaz
    assert new["library"] == tmp_path / "lib" / "C.kicad_sym" and new["pretty"] == tmp_path / "lib" / "C.pretty"


def test_default_adopts_existing_files_and_writes_full_model_paths(env, tmp_path):
    from ki_supply import core, ops
    root = tmp_path / "components"
    _touch(root, "UDMU.pretty/a.kicad_mod", "model3d/a.step")
    (root / "UDMU.kicad_sym").write_text('(kicad_symbol_lib (version 20231120))\n', encoding="utf-8")
    ops.set_default_library_path(None, str(root), trusted=True)
    saved = core.load_config()
    assert saved["library"] == str(root / "UDMU.kicad_sym") and saved["model_dir"] == str(root / "model3d")
    assert not (root / "lib").exists() and not list(root.glob("*.kicad_pro"))           # var olan düzene dosya eklenmez
    eff = ops.effective_cfg()
    assert eff["library"] == saved["library"] and not eff.get("model_ref_prefix")
