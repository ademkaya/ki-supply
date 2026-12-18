"""Çok çekirdekli hesap (08.12.2026)."""
from ki_supply import core, pool


def _faces(n=60):
    return [[(i * 0.1, j * 0.1), (i * 0.1 + 0.12, j * 0.1), (i * 0.1, j * 0.1 + 0.12)] for i in range(n) for j in range(n)]


def test_parallel_silhouette_equals_the_single_core_one(monkeypatch):
    import shapely.geometry as G
    faces = _faces()
    monkeypatch.setenv("KI_SUPPLY_WORKERS", "1")
    single = core._faces_silhouette(G, faces)
    monkeypatch.setenv("KI_SUPPLY_WORKERS", "2")
    monkeypatch.setattr(core, "PARALLEL_FACES", 100)
    try:
        assert core._union_parallel(faces) is not None
        assert core._faces_silhouette(G, faces).symmetric_difference(single).area < 1e-9
    finally:
        pool.shutdown()


def test_one_worker_means_no_processes(monkeypatch):
    monkeypatch.setenv("KI_SUPPLY_WORKERS", "1")
    assert pool.workers() == 1 and pool.get() is None and core._union_parallel(_faces(3)) is None


def test_footprint_checker_checks_a_folder_in_parallel(tmp_path, monkeypatch):
    import time
    from ki_supply import gui_footprint
    d = tmp_path / "x.pretty"
    d.mkdir()
    names = [f"f{i}" for i in range(8)]
    for n in names:
        (d / f"{n}.kicad_mod").write_text(f'(footprint "{n}" (layer "F.Cu")\n  (pad "1" smd rect (at 0 0) (size 1 1) (layers "F.Cu")))\n',
                                          encoding="utf-8")
    monkeypatch.setenv("KI_SUPPLY_WORKERS", "2")
    paths = {"model_dir": "", "model_var": "", "project_root": ""}
    local = []
    try:
        checker = gui_footprint.FootprintChecker(names, lambda n: local.append(n) or core.analyze_footprint_file(str(d), n, paths), (str(d), paths))
        checker.thread.join(90)
        assert not checker.thread.is_alive() and sorted(checker.results) == names
        assert local == ["f0"] and all(isinstance(v, tuple) and v[3]["status"] == "yok" for v in checker.results.values())
    finally:
        pool.shutdown()


def test_worker_processes_never_write_to_stdout(tmp_path):
    """MCP stdio bağlantısı alt işlemin tek bir çıktı satırıyla bozulur."""
    import os
    import subprocess
    import sys
    script = tmp_path / "s.py"
    script.write_text("import os\nfrom ki_supply import pool\n"
                      "if __name__ == '__main__':\n"
                      "    pool.get().submit(os.write, 1, b'SIZINTI').result()\n"
                      "    pool.shutdown()\n"
                      "    print('ana')\n", encoding="utf-8")
    env = dict(os.environ, KI_SUPPLY_WORKERS="2", PYTHONPATH=os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    run = subprocess.run([sys.executable, str(script)], capture_output=True, text=True, timeout=90, env=env)
    assert run.stdout.strip() == "ana", (run.stdout, run.stderr[-500:])


def test_numpy_thread_buffers_are_limited():
    import os
    assert os.environ["OPENBLAS_NUM_THREADS"] == "1"


def test_only_the_images_of_the_part_on_screen_are_kept(env):
    import tkinter as tk

    import pytest
    from ki_supply import gui
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("ekran yok")
    root.withdraw()
    app = gui.App(root)
    app._img_shown = {"u1": object(), "u2": object()}
    app.set_part_image(("u2", "u3", "LCSC"), load=False)
    kept = list(app._img_shown)
    root.destroy()
    assert kept == ["u2"] and not hasattr(gui, "IMAGE_CACHE")


def test_image_is_offered_before_the_other_distributors_are_queried():
    from ki_supply import core
    order = []

    class Api:
        def __getattr__(self, name):
            if name.endswith("_ok"):
                return lambda: name in ("mouser_ok", "lcsc_ok")
            raise AttributeError(name)

        def mouser_search(self, q, *a, **k):
            order.append("mouser")
            return [{"ManufacturerPartNumber": "ABC1", "MouserPartNumber": "1-ABC1", "Manufacturer": "m", "Description": "x"}]

        def lcsc_search(self, q, *a, **k):
            order.append("lcsc")
            return []
    api = Api()
    api.on_primary = lambda res: order.append(("resim", res["mpn"]))
    core.search_part(api, "ABC1", "Otomatik", lambda *a: 0, lambda s: None, primary_order=["Mouser", "LCSC"])
    assert order.index(("resim", "ABC1")) < order.index("lcsc") and order[0] == "mouser"
