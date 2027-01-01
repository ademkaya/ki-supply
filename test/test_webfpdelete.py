"""Footprint inceleme listesindeki ✕: önce plan ve onay; silmeden önce footprint yedek dosyasına alınır."""
import zipfile
from pathlib import Path

from ki_supply import core

from test_webapp import call, srv  # noqa: F401

FP = '(footprint "{0}" (layer "F.Cu")\n  (pad "1" smd rect (at 0 0) (size 1 1) (layers "F.Cu")))\n'


def make(env):
    pretty = Path(env["pretty_dir"])
    pretty.mkdir(parents=True, exist_ok=True)
    for name in ("A", "B"):
        (pretty / f"{name}.kicad_mod").write_text(FP.format(name), encoding="utf-8")
    Path(env["library"]).write_text('(kicad_symbol_lib (version 20231120) (generator "t")\n'
                                    ' (symbol "P1" (property "Footprint" "lib:A" (at 0 0 0))))\n', encoding="utf-8")
    return pretty


def test_the_first_call_only_plans_and_names_the_symbols_using_it(srv, env):
    pretty = make(env)
    status, out = call(srv, "/api/fp/delete", {"name": "A"})
    assert status == 200 and out["used_by"] == ["P1"] and out["backup"].endswith(".bak"), out
    assert (pretty / "A.kicad_mod").exists()


def test_confirmed_delete_removes_only_that_file_and_keeps_a_backup(srv, env):
    pretty = make(env)
    core.keep_original_footprint(str(pretty / "A.kicad_mod"), str(pretty / "A.kicad_mod"))
    status, out = call(srv, "/api/fp/delete", {"name": "A", "confirm": True})
    assert status == 200 and out["deleted"], out
    assert not (pretty / "A.kicad_mod").exists() and (pretty / "B.kicad_mod").exists()
    assert core.original_footprint(str(pretty / "A.kicad_mod")) is None
    with zipfile.ZipFile(out["backup"]) as z:
        assert z.read("A.kicad_mod").decode().replace("\r\n", "\n") == FP.format("A")      # Windows dosyayı CRLF yazar
    assert call(srv, "/api/fp/list", {})[1]["names"] == ["B"]


def test_a_name_outside_the_library_is_refused(srv, env):
    make(env)
    for name in ("yok", "../x", "A/../B"):
        assert call(srv, "/api/fp/delete", {"name": name, "confirm": True})[0] == 400, name


def test_the_list_has_a_delete_button_that_asks_first():
    page = (Path(core.__file__).parent / "web" / "index.html").read_text(encoding="utf-8")
    assert "function fpItem(" in page and "async function fpDelete(" in page and "/api/fp/delete" in page
