"""Footprint analizi diske saklanır: program yeniden açılınca değişmeyen dosya baştan hesaplanmaz."""
from ki_supply import core, webfootprint

PAD = '(pad "{n}" smd rect (at {x} 0) (size 1 1) (layers "F.Cu" "F.Paste" "F.Mask"))'
FP = '(footprint "A" (version 20240108) (generator "x") (layer "F.Cu") (attr smd) ' + PAD.format(n=1, x=-1) + PAD.format(n=2, x=1) + ")"


def setup(tmp_path, monkeypatch):
    monkeypatch.setattr(core, "APP_DIR", str(tmp_path))
    monkeypatch.setenv("KI_SUPPLY_WORKERS", "1")
    folder = tmp_path / "a.pretty"
    folder.mkdir()
    (folder / "A.kicad_mod").write_text(FP, encoding="utf-8")
    calls, real = [], core.analyze_footprint_file
    monkeypatch.setattr(core, "analyze_footprint_file", lambda *a: calls.append(a[1]) or real(*a))
    webfootprint.forget()
    return {"pretty_dir": str(folder)}, folder, calls


def restart():
    webfootprint.CACHE.clear()
    webfootprint.LOADED.clear()


def test_an_unchanged_footprint_is_not_analysed_again(tmp_path, monkeypatch):
    cfg, folder, calls = setup(tmp_path, monkeypatch)
    first = webfootprint.check(cfg, {"names": ["A"]})
    restart()
    assert webfootprint.check(cfg, {"names": ["A"]}) == first and calls == ["A"]


def test_a_changed_file_or_recheck_analyses_again(tmp_path, monkeypatch):
    cfg, folder, calls = setup(tmp_path, monkeypatch)
    webfootprint.check(cfg, {"names": ["A"]})
    (folder / "A.kicad_mod").write_text(FP.replace("(at 1 0)", "(at 1.5 0)"), encoding="utf-8")
    restart()
    webfootprint.check(cfg, {"names": ["A"]})
    webfootprint.check(cfg, {"names": ["A"], "force": True})
    assert calls == ["A", "A", "A"]


def test_a_broken_cache_file_is_ignored(tmp_path, monkeypatch):
    cfg, folder, calls = setup(tmp_path, monkeypatch)
    (tmp_path / webfootprint.STORE).write_bytes(b"bozuk")
    assert webfootprint.check(cfg, {"names": ["A"]})["issues"]["A"] is not None and calls == ["A"]
