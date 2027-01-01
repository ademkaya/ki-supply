"""Footprint inceleme: solda indirilen ASIL çizim durur, sağda öneri; asıldaki şekil sağa kopyalanabilir."""
import os
import tempfile
from pathlib import Path

from ki_supply import core, service

from test_webapp import call, srv  # noqa: F401

PADS = ('  (pad "1" thru_hole circle (at -1.75 0) (size 1.2 1.2) (drill 0.6) (layers "*.Cu"))\n'
        '  (pad "2" thru_hole circle (at 1.75 0) (size 1.2 1.2) (drill 0.6) (layers "*.Cu"))\n')
PLUS = '  (fp_line (start -3.6 -1.5) (end -2.6 -1.5) (stroke (width 0.15) (type solid)) (layer "F.SilkS"))\n'
ORIGINAL = f'(footprint "C1" (layer "F.Cu")\n{PADS}{PLUS})\n'
REDRAWN = f'(footprint "C1" (layer "F.Cu")\n{PADS})\n'          # modelden yenilenince '+' gitmiş hâli


def save_part(srv, monkeypatch):
    def download(lcsc, ui):
        tmp = tempfile.mkdtemp()
        path = os.path.join(tmp, "C1.kicad_mod")
        Path(path).write_text(ORIGINAL, encoding="utf-8")
        return {"sym": "", "fp": path, "fp_name": "C1", "model": "", "gfx": None}, tmp
    monkeypatch.setattr(service, "_download_easyeda", download)
    cfg = core.load_config()
    cfg["easyeda_enabled"] = True
    core.save_config(cfg)
    found = call(srv, "/api/search", {"query": "C25804"})[1]
    status, out = call(srv, "/api/save", {"id": found["id"]})
    assert status == 200, out


def saved(env):
    return Path(env["pretty_dir"]) / "C1.kicad_mod"


def silk(shapes):
    return [s for s in shapes if s["layer"] == "F.SilkS" and s["pts"][0][0] < -2.5]


def test_saving_keeps_the_downloaded_drawing_aside_without_adding_a_footprint(srv, env, monkeypatch):
    save_part(srv, monkeypatch)
    assert core.original_footprint(str(saved(env))) == ORIGINAL
    assert core.list_footprints(env["pretty_dir"]) == ["C1"]


def test_the_left_side_shows_the_download_and_its_shapes_can_be_copied_right(srv, env, monkeypatch):
    save_part(srv, monkeypatch)
    saved(env).write_text(REDRAWN, encoding="utf-8")
    status, out = call(srv, "/api/fp/show", {"name": "C1", "drawings": False})
    assert status == 200, out
    assert out["original"] and silk(out["before_shapes"]) and not silk(out["after_shapes"])
    src = out["before_shapes"].index(silk(out["before_shapes"])[0])
    copy = {"src": src, "layer": "F.SilkS", "group": 1, "dx": 0, "dy": 0, "scale": 1, "angle": 0}
    status, out = call(srv, "/api/fp/save", {"name": "C1", "drawings": False, "copies": [copy]})
    assert status == 200 and out["written"], out
    assert "(start -3.6 -1.5)" in saved(env).read_text(encoding="utf-8")


def test_without_a_kept_download_the_left_side_is_the_current_file(srv, env, monkeypatch):
    save_part(srv, monkeypatch)
    import shutil
    shutil.rmtree(Path(env["pretty_dir"]) / core.ORIGINALS_DIR)
    out = call(srv, "/api/fp/show", {"name": "C1", "drawings": False})[1]
    assert out["original"] is False


def test_the_left_caption_says_which_drawing_it_is():
    page = (Path(core.__file__).parent / "web" / "index.html").read_text(encoding="utf-8")
    assert 'id="fpbeforecap"' in page and 'fpData.original ? "Asıl (indirilen)" : "Şimdiki"' in page


def test_download_model_brings_the_original_for_a_part_saved_earlier(srv, env, monkeypatch):
    save_part(srv, monkeypatch)
    import shutil
    shutil.rmtree(Path(env["pretty_dir"]) / core.ORIGINALS_DIR)          # eski sürümle kaydedilmiş parça
    saved(env).write_text(REDRAWN, encoding="utf-8")
    found = call(srv, "/api/search", {"query": "C25804"})[1]
    status, out = call(srv, "/api/model_preview", {"id": found["id"]})
    assert status == 200, out
    assert core.original_footprint(str(saved(env))) == ORIGINAL          # kaydetmeye gerek yok
    assert saved(env).read_text(encoding="utf-8") == REDRAWN             # kütüphanedeki footprint değişmez
