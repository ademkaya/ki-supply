"""Ayarlar > Kütüphane: sembol dosyası doğrudan seçilir ya da yeni adla oluşturulur."""
from ki_supply import core

from test_webapp import call, srv  # noqa: F401


def save(srv, **values):
    return call(srv, "/api/settings", {"values": values})


def test_a_new_library_file_is_created_with_its_folders(srv, env, tmp_path):
    lib = tmp_path / "yeni.kicad_sym"
    status, out = save(srv, library=str(lib), pretty_dir=str(tmp_path / "yeni.pretty"), model_dir=str(tmp_path / "yeni.3dshapes"))
    assert status == 200 and out["paths"]["library"] == str(lib)
    assert not core.library_symbol_names(str(lib))
    assert (tmp_path / "yeni.pretty").is_dir() and (tmp_path / "yeni.3dshapes").is_dir()
    assert core.load_config()["default_project"] == str(tmp_path)


def test_an_existing_file_is_selected_and_left_as_it_is(srv, env, tmp_path):
    lib = tmp_path / "var.kicad_sym"
    lib.write_text('(kicad_symbol_lib (version 20231120) (symbol "X"))', encoding="utf-8")
    before = lib.read_bytes()
    assert save(srv, library=str(lib))[0] == 200 and core.load_config()["library"] == str(lib)
    assert lib.read_bytes() == before


def test_a_wrong_choice_changes_nothing(srv, env, tmp_path):
    old = core.load_config().get("library")
    for bad in (str(tmp_path / "not.txt"), str(tmp_path / "yok" / "a.kicad_sym")):
        assert save(srv, library=bad)[0] != 200
    assert save(srv, library=str(tmp_path / "a.kicad_sym"), pretty_dir=str(tmp_path / "baska" / "x"))[0] != 200
    assert core.load_config().get("library") == old and not (tmp_path / "a.kicad_sym").exists()
