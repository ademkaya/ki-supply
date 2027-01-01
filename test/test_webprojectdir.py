"""Web arayüzü: ad verilince seçilen klasörün altında o adla klasör açılır; Masaüstü/Belgeler/ana klasör seçmek hata vermez."""
from pathlib import Path

import pytest

from ki_supply import core, service

from test_webapp import call, srv  # noqa: F401


def folder(srv, **body):
    return call(srv, "/api/folder", body)


@pytest.fixture
def desktop(tmp_path, monkeypatch):
    d = tmp_path / "ev" / "Masaüstü"
    d.mkdir(parents=True)
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: d.parent))
    monkeypatch.setattr(service, "user_desktop", lambda: d)
    return d


@pytest.mark.parametrize("kind", ["local", "default"])
def test_a_named_library_gets_its_own_folder_under_the_desktop(srv, env, desktop, kind):
    status, out = folder(srv, kind=kind, folder=str(desktop), name="TEST")
    assert status == 200, out
    library = Path(call(srv, "/api/library")[1]["library"])
    assert library == desktop / "TEST" / "lib" / "TEST.kicad_sym"
    assert (desktop / "TEST" / "TEST.kicad_pro").is_file()
    assert sorted(p.name for p in desktop.iterdir()) == ["TEST"]


@pytest.mark.parametrize("where", ["desktop", "home"])
def test_without_a_name_a_user_folder_gets_a_ki_supply_folder(srv, env, desktop, where):
    base = desktop if where == "desktop" else desktop.parent
    status, out = folder(srv, kind="default", folder=str(base), name="")
    assert status == 200, out
    assert str(base / "ki-supply") in core.load_config()["library"]


def test_the_preview_shows_the_new_folder_and_keeps_the_typed_one(srv, env, desktop):
    status, out = folder(srv, kind="detect", folder=str(desktop), name="TEST")
    assert status == 200, out
    assert out["folder"] == str(desktop) and out["name"] == "TEST" and not out["found"]
    assert out["library"]["path"] == str(desktop / "TEST" / "lib" / "TEST.kicad_sym")
    assert list(desktop.iterdir()) == []                         # önizleme bir şey yazmaz


def test_choosing_the_project_folder_again_does_not_nest_another_one(srv, env, desktop):
    for where in (desktop, desktop / "TEST"):
        assert folder(srv, kind="local", folder=str(where), name="TEST")[0] == 200
    assert not (desktop / "TEST" / "TEST").exists()


def test_characters_not_allowed_in_file_names_do_not_cause_an_error(srv, env, desktop):
    status, out = folder(srv, kind="local", folder=str(desktop), name='kart: "A/B"?')
    assert status == 200, out
    assert (desktop / "kart A B").is_dir()
