"""Her dosyanın TEK yedeği vardır (<dosya>.bak), her seferinde üstüne yazılır; toplu işlemde başlangıç hâli korunur."""
import os

from ki_supply import core, ops, service


def read(p):
    return open(p, encoding="utf-8").read()


def put(p, text):
    p.write_text(text, encoding="utf-8")


def test_every_backup_goes_to_the_same_file(tmp_path):
    lib = tmp_path / "a.kicad_sym"
    for text in ("1", "2", "3"):
        put(lib, text)
        assert service.stamped_backup(str(lib)) == service.batch_backup(str(lib)) == str(lib) + ".bak"
    assert read(str(lib) + ".bak") == "3" and sorted(os.listdir(tmp_path)) == ["a.kicad_sym", "a.kicad_sym.bak"]


def test_a_batch_keeps_the_state_it_started_from(tmp_path):
    lib = tmp_path / "a.kicad_sym"
    put(lib, "başlangıç")
    with service.one_backup(str(lib)) as backup:
        put(lib, "ara")
        service.stamped_backup(str(lib))
        core.backup_file(str(lib))
    assert read(backup) == "başlangıç"
    core.backup_file(str(lib))
    assert read(backup) == "ara"


def test_restore_swaps_with_the_single_backup(env):
    path = env["library"]
    one = '(kicad_symbol_lib (version 20231120) (generator "x"))'
    two = '(kicad_symbol_lib (version 20231120) (generator "x") (symbol "P"))'
    open(path, "w", encoding="utf-8").write(one)
    core.backup_file(path)
    open(path, "w", encoding="utf-8").write(two)
    out = ops.restore_library(env)
    assert read(path) == one and read(path + ".bak") == two and out["previous_kept_as"] == path + ".bak"
    assert sorted(f for f in os.listdir(os.path.dirname(path)) if f.endswith(".bak")) == [os.path.basename(path) + ".bak"]
