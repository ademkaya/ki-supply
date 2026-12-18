"""Footprint inceleme sayfanın içinde: ayrı pencere açılmaz. Klasörler de sayfada gezilir."""
import os

import concurrent.futures
import os
import shutil

from ki_supply import core
from test_webapp import MOD, call, srv  # noqa: F401


def put(env):
    os.makedirs(env["pretty_dir"], exist_ok=True)
    path = os.path.join(env["pretty_dir"], "R1.kicad_mod")
    open(path, "w", encoding="utf-8").write(MOD)
    return path


def test_footprints_are_listed_shown_saved_and_undone(srv, env):
    path = put(env)
    assert call(srv, "/api/fp/list", {})[1]["names"] == ["R1"]
    out = call(srv, "/api/fp/show", {"name": "R1", "density": "orta"})[1]
    assert out["changed"] and out["before"]["bounds"] and out["after"]["lines"]
    assert any("Courtyard" in text for _level, text in out["issues"])
    assert open(path, encoding="utf-8").read() == MOD                  # göstermek yazmaz
    assert call(srv, "/api/fp/save", {"name": "R1", "density": "orta"})[0] == 200
    assert "F.CrtYd" in open(path, encoding="utf-8").read() and os.path.isfile(env["pretty_dir"] + ".bak")
    assert call(srv, "/api/fp/undo", {"name": "R1"})[0] == 200
    assert open(path, encoding="utf-8").read() == MOD


def test_a_name_outside_the_library_is_refused(srv, env):
    put(env)
    assert call(srv, "/api/fp/show", {"name": "../R1"})[0] == 400


def test_folders_are_browsed_in_the_page(srv, env, tmp_path):
    (tmp_path / "alt").mkdir()
    (tmp_path / "a.txt").write_text("x")
    out = call(srv, "/api/dirs", {"path": str(tmp_path)})[1]
    assert "alt" in out["dirs"] and "a.txt" in out["files"] and out["parent"]
    assert call(srv, "/api/dirs", {"path": str(tmp_path / "yok")})[0] == 400


LINE = '  (fp_line (start -2 -1) (end 2 -1) (stroke (width 0.1) (type solid)) (layer "F.Fab"))\n'


def put_line(env):
    path = put(env)
    text = MOD.rstrip()
    open(path, "w", encoding="utf-8").write(text[:-1] + LINE + ")\n")
    return path


def show(srv, **body):
    status, out = call(srv, "/api/fp/show", {"name": "R1", "density": "", "attr": False, **body})
    assert status == 200, out
    return out


def test_marks_copies_and_deletions_are_previewed_then_saved(srv, env):
    path = put_line(env)
    before = open(path, encoding="utf-8").read()
    first = show(srv)
    assert first["marks"] == [] and len(first["before_shapes"]) == 1 and first["before_shapes"][0]["layer"] == "F.Fab"
    mark = {"kind": "dot", "x": 0, "y": 2, "size": 1, "angle": 0}
    copy = {"src": 0, "layer": "F.SilkS", "group": 1, "dx": 0, "dy": 2.5, "scale": 1, "angle": 0}
    out = show(srv, marks=[mark], copies=[copy], deleted=[0])
    assert out["changed"] and out["copy_points"][0][0][1] == 1.5 and "F.SilkS" in out["after"]["layers"]["lines"]
    assert open(path, encoding="utf-8").read() == before
    assert call(srv, "/api/fp/save", {"name": "R1", "density": "", "attr": False, "marks": [mark], "copies": [copy], "deleted": [0]})[0] == 200
    text = open(path, encoding="utf-8").read()
    assert "1.5" in text and "F.SilkS" in text and "(start -2 -1)" not in text
    assert show(srv)["marks"][0]["kind"] == "dot"                      # işaret dosyadan geri okunur


def test_wrl_list_is_empty_without_step_models(srv, env):
    put(env)
    assert call(srv, "/api/fp/wrl", {})[1]["todo"] == []


def test_component_type_and_flags_are_written_like_in_the_program(srv, env):
    path = put(env)
    names = call(srv, "/api/fp/list", {})[1]
    assert [d[1] for d in names["density_labels"]] and len(names["flags"]) == 5
    out = show(srv, kind="through_hole", flags=["exclude_from_bom"])
    assert out["file_attr"] == [] and out["changed"] and isinstance(out["after_issues"], list)
    assert call(srv, "/api/fp/save", {"name": "R1", "density": "", "kind": "through_hole", "flags": ["exclude_from_bom"]})[0] == 200
    assert "(attr through_hole exclude_from_bom)" in open(path, encoding="utf-8").read()


def test_an_added_mark_goes_to_the_chosen_layers_and_reads_back_as_one(srv, env):
    path = put(env)
    mark = {"kind": "plus", "x": 3, "y": 2, "size": 1, "angle": 0, "layers": ["F.Fab", "Cmts.User"]}
    assert call(srv, "/api/fp/save", {"name": "R1", "density": "", "marks": [mark]})[0] == 200
    text = open(path, encoding="utf-8").read()
    assert [l.count("(fp_poly") for l in text.splitlines() if "6b697375" in l] == [1, 1]
    assert '(layer "F.Fab")' in text and '(layer "Cmts.User")' in text and '(layer "F.SilkS") (uuid "6b697375' not in text
    assert core.read_marks(text) == [mark]
    assert core.set_marks(text, [mark]) == text                                       # aynı seçim: dosyaya dokunulmaz
    plain = core.set_marks(text, [dict(mark, layers=["F.SilkS"])])
    assert core.read_marks(plain) == [{k: v for k, v in mark.items() if k != "layers"}]


def test_the_list_is_checked_in_batches_across_processes(srv, env, monkeypatch):
    from ki_supply import pool, webfootprint
    put(env)
    path = os.path.join(env["pretty_dir"], "R1.kicad_mod")
    for name in ("R2", "R3", "R4", "R5"):
        shutil.copy(path, os.path.join(env["pretty_dir"], name + ".kicad_mod"))
    sent = []

    class Executor:                                                  # alt işlem yerine: gönderilen işler kaydedilir
        def submit(self, fn, *args):
            sent.append(args[1])
            future = concurrent.futures.Future()
            future.set_result(fn(*args))
            return future
    monkeypatch.setattr(pool, "workers", lambda: 4)
    monkeypatch.setattr(pool, "get", lambda: Executor())
    webfootprint.CACHE.clear()
    status, out = call(srv, "/api/fp/check", {"names": ["R1", "R2", "R3", "R4", "R5", "yok"]})
    assert status == 200 and sorted(sent) == ["R1", "R2", "R3", "R4", "R5"]
    assert out["issues"]["R2"] == show(srv)["issues"] and out["issues"]["yok"][0][0] == "agir"
    del sent[:]
    call(srv, "/api/fp/check", {"names": ["R1", "R2", "R3", "R4", "R5"]})
    assert sent == []                                                # değişmeyen dosya yeniden denetlenmez


def test_a_forced_check_analyses_unchanged_files_again(srv, env, monkeypatch):
    put(env)
    seen = []
    real = core.analyze_footprint_file
    monkeypatch.setattr(core, "analyze_footprint_file", lambda *a: seen.append(a[1]) or real(*a))
    for force in (False, False, True):
        assert call(srv, "/api/fp/check", {"names": ["R1"], "force": force})[0] == 200
    assert len(seen) == 2


def test_undo_is_offered_only_when_there_is_something_to_undo(srv, env):
    put(env)
    show = lambda: call(srv, "/api/fp/show", {"name": "R1", "density": "orta"})[1]["can_undo"]   # noqa: E731
    assert show() is False                                             # hiç kaydedilmedi, yedek yok
    call(srv, "/api/fp/save", {"name": "R1", "density": "orta"})
    assert show() is True
    call(srv, "/api/fp/undo", {"name": "R1"})
    assert show() is False                                             # geri alındı: yeniden geri al, değişikliği döndürmez
    call(srv, "/api/fp/save", {"name": "R1", "density": "orta"})
    assert show() is True

