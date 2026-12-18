"""Yerel proje klasörü seçilince içindeki kütüphane algılanır; hiçbir şey yazılmaz."""
import pytest

from ki_supply import core, state, webdata

LIB = '(kicad_symbol_lib (version 20231120) (generator "x"))'


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setattr(state, "load", lambda: {})


def test_existing_library_is_described(tmp_path):
    (tmp_path / "lib").mkdir()
    (tmp_path / "lib" / "parca.kicad_sym").write_text(LIB)
    (tmp_path / "lib" / "parca.pretty").mkdir()
    out = webdata.detect_folder(str(tmp_path))
    assert out["found"] and out["name"] == "parca"
    assert out["pretty"]["exists"] and not out["models"]["exists"]
    assert out["library"]["path"].endswith("parca.kicad_sym")


def test_empty_folder_lists_what_would_be_created_and_writes_nothing(tmp_path):
    out = webdata.detect_folder(str(tmp_path))
    assert not out["found"] and out["name"] == tmp_path.name and not out["library"]["exists"]
    assert list(tmp_path.iterdir()) == []


def test_several_libraries_ask_for_the_name(tmp_path):
    for n in ("a", "b"):
        (tmp_path / f"{n}.kicad_sym").write_text(LIB)
    out = webdata.detect_folder(str(tmp_path))
    assert out["names"] == ["a", "b"] and out["name"] == ""
    assert webdata.detect_folder(str(tmp_path), "b")["name"] == "b"


def test_no_folder_returns_the_current_local_library(tmp_path, monkeypatch):
    assert webdata.detect_folder("") == {}
    monkeypatch.setattr(state, "load", lambda: {"active_project": str(tmp_path), "active_project_name": "x"})
    out = webdata.detect_folder("")
    assert out["folder"] == str(tmp_path) and out["name"] == "x"
