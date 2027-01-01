"""Gerileme (07.12.2026): listeli inceleme penceresi kendi seçim olayı yüzünden sonsuza kadar yeniden kuruluyordu."""
import _tkinter
import time
import pytest


@pytest.fixture(autouse=True)
def no_timers_left_behind(monkeypatch):
    """Her test kendi Tk örneğini açar; bekleyen `after` zamanlayıcıları test bitince iptal edilir. Yoksa sonraki testin
    update() çağrısı onlarla uğraşır ve macOS'ta dönmez."""
    try:
        import tkinter as tk
    except ImportError:
        yield
        return
    made, real = [], tk.Tk.__init__

    def init(self, *a, **k):
        real(self, *a, **k)
        made.append(self)
    monkeypatch.setattr(tk.Tk, "__init__", init)
    yield
    for root in made:
        try:
            for timer in root.tk.splitlist(root.tk.call("after", "info")):
                root.tk.call("after", "cancel", timer)
            root.destroy()
        except tk.TclError:                              # test zaten kapatmış
            pass


def pump_events(root, limit=0.5):
    """root.update() gibi bekleyen olayları işler, ama en çok `limit` saniye: macOS'ta kuyruk boşalmadığında update() dönmüyor."""
    end = time.monotonic() + limit
    while root.tk.dooneevent(_tkinter.DONT_WAIT) and time.monotonic() < end:
        pass


def test_opening_the_review_window_does_not_jump_by_itself(env, monkeypatch):
    tk = pytest.importorskip("tkinter")
    from ki_supply import core, gui
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("ekran yok")
    root.withdraw()
    monkeypatch.setattr(tk.Toplevel, "deiconify", lambda self: None)          # test ekranda pencere açmaz
    monkeypatch.setattr(tk.Toplevel, "grab_set", lambda self: None)
    app = gui.App(root)
    text = '(footprint "a" (layer "F.Cu") (attr smd) (pad "1" smd rect (at 0 0) (size 1 1) (layers "F.Cu")))\n'
    r = core.footprint_model_analysis(text, "", "a")
    jumped = []

    def wait(finished):
        for _ in range(20):
            pump_events(root)                                                     # bekleyen <<TreeviewSelect>> olayları işlensin
        jumped.append(not finished.winfo_exists())
    monkeypatch.setattr(root, "wait_window", wait)
    out = app.footprint_change_dialog("a", text, r, [("a", False), ("b", False)], 0)
    app._close_fp_window()
    root.destroy()
    assert jumped == [False] and out is None


def test_courtyard_exemption_saves_the_attribute_without_the_suggested_courtyard(env, monkeypatch):
    tk = pytest.importorskip("tkinter")
    from ki_supply import core, gui
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("ekran yok")
    root.withdraw()
    monkeypatch.setattr(tk.Toplevel, "deiconify", lambda self: None)
    monkeypatch.setattr(tk.Toplevel, "grab_set", lambda self: None)
    app = gui.App(root)
    text = '(footprint "a" (layer "F.Cu")\n  (pad "1" smd rect (at 0 0) (size 1 1) (layers "F.Cu")))\n'
    r = core.footprint_model_analysis(text, "", "a")
    assert r["status"] == "yok"

    def walk(w):
        for c in w.winfo_children():
            yield c
            yield from walk(c)

    def wait(_finished):
        body = app._fp_win["body"]
        next(c for c in walk(body) if c.winfo_class() == "TCheckbutton" and str(c.cget("text")) == "Courtyard zorunluluğu yok").invoke()
        next(c for c in walk(body) if c.winfo_class() == "TButton" and str(c.cget("text")) == "Kaydet").invoke()
    monkeypatch.setattr(root, "wait_window", wait)
    new = app.footprint_change_dialog("a", text, r)
    root.destroy()
    assert "allow_missing_courtyard" in new and "F.CrtYd" not in new
    assert not [x for x in core.footprint_issues(core.footprint_model_analysis(new, "", "a")) if x[0] == "agir"]


_OLD = ('(footprint "a" (layer "F.Cu")\n'
        '  (fp_line (start -3 -2) (end -2 -2) (stroke (width 0.12) (type solid)) (layer "F.SilkS") (uuid "11111111-1111-1111-1111-111111111111"))\n'
        '  (fp_circle (center 3 0) (end 3.3 0) (stroke (width 0.12) (type solid)) (fill none) (layer "F.SilkS"))\n'
        '  (pad "1" smd rect (at 0 0) (size 1 1) (layers "F.Cu")))\n')


def test_selected_shapes_are_copied_to_the_chosen_layer_once():
    from ki_supply import core
    shapes = core.selectable_shapes(_OLD)
    assert len(shapes) == 2 and core.shape_hit(shapes, -2.5, -1.95, 0.2) == 0 and core.shape_hit(shapes, 0, 3, 0.2) is None
    assert core.shapes_in_box(shapes, 2, -1, 4, 1) == [1]
    cleared = core._cut_spans(_OLD, [sh["node"] for sh in shapes])                 # yenileme eski çizimi sildi
    new = core.copy_shapes(cleared, _OLD, {0: "F.SilkS", 1: "Dwgs.User"})
    got = core.selectable_shapes(new)
    assert [s["layer"] for s in got] == ["F.SilkS", "Dwgs.User"] and "11111111-1111" not in new
    assert core.copy_shapes(_OLD, _OLD, {0: "F.SilkS"}) == _OLD                    # zaten duruyor: ikinci kez eklenmez


def test_save_writes_only_the_open_footprint_and_undo_restores(env, tmp_path, monkeypatch):
    tk = pytest.importorskip("tkinter")
    from ki_supply import gui
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("ekran yok")
    root.withdraw()
    monkeypatch.setattr(tk.Toplevel, "deiconify", lambda self: None)
    monkeypatch.setattr(tk.Toplevel, "grab_set", lambda self: None)
    monkeypatch.setattr(gui.messagebox, "askyesnocancel", lambda *a, **k: True)          # çıkışta bekleyenler yazılsın
    d = tmp_path / "x.pretty"
    d.mkdir()
    text = '(footprint "a" (layer "F.Cu")\n  (pad "1" smd rect (at 0 0) (size 1 1) (layers "F.Cu")))\n'
    for n in "ab":
        (d / f"{n}.kicad_mod").write_text(text, encoding="utf-8")
    app = gui.App(root)
    paths = {"pretty_dir": str(d), "model_dir": "", "model_var": "", "project_root": ""}
    step = []

    def walk(w):
        for c in w.winfo_children():
            yield c
            yield from walk(c)

    def wait(finished):
        buttons = {str(c.cget("text")).split(" (")[0]: c for c in walk(app._fp_win["body"]) if c.winfo_class() == "TButton"}
        if "Kaydet" not in buttons:                                           # henüz denetleniyor
            real_wait(finished)                                               # uygulamadaki gibi gerçek olay döngüsü
            return
        body = app._fp_win["body"]
        flag = next(c for c in walk(body) if c.winfo_class() == "TCheckbutton" and str(c.cget("text")) == "Dizilmeyecek (DNP)")
        read = lambda n: (d / f"{n}.kicad_mod").read_text(encoding="utf-8")
        step.append(app._fp_win["listbox"].selection()[0])
        assert "Onayla" not in buttons
        if len(step) == 1:
            buttons["Kaydet"].invoke()                                        # yalnız a yazılır, a'da kalınır
        elif len(step) == 2:
            assert "(attr smd)" in read("a") and read("b") == text
            buttons["Geri al"].invoke()                                       # bu oturumdaki kayıt geri alınır
        elif len(step) == 3:
            assert read("a") == text and buttons["Geri al"].instate(["disabled"])
            flag.invoke()
            assert buttons["Geri al"].instate(["!disabled"])
            app._fp_win["listbox"].selection_set("1")                         # a bekler, b'ye geç
            while finished.winfo_exists():                                    # seçim olayı işlenene kadar, tek tek: update()
                root.tk.dooneevent()                                          # macOS'ta olay kuyruğu boşalmadığı için dönmüyor
        else:
            assert read("a") == text
            buttons["İşlemi bitir"].invoke()                                  # çıkışta bekleyen a yazılır; b'ye dokunulmadı
    real_wait = root.wait_window
    monkeypatch.setattr(root, "wait_window", wait)
    done, fail, _ = app._review_footprints(["a", "b"], paths, str(d))
    root.destroy()
    assert (step, done, fail) == (["0", "0", "0", "1"], 1, [])
    assert "dnp" in (d / "a.kicad_mod").read_text(encoding="utf-8") and (d / "b.kicad_mod").read_text(encoding="utf-8") == text


def test_waiting_screen_does_not_stick_when_the_result_arrived_meanwhile(env, monkeypatch):
    tk = pytest.importorskip("tkinter")
    from ki_supply import gui
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("ekran yok")
    root.withdraw()
    monkeypatch.setattr(tk.Toplevel, "deiconify", lambda self: None)
    monkeypatch.setattr(tk.Toplevel, "grab_set", lambda self: None)
    app = gui.App(root)
    app._fp_checker = gui.FootprintChecker(["a"], lambda nm: (nm, "", "", {"status": "ok", "geo": {}}))
    app._fp_checker.thread.join(5)                                            # sonuç bekleme ekranından önce hazır
    real_wait = root.wait_window
    root.after(5000, lambda: app._close_fp_window())                          # takılırsa test sonsuza kadar beklemesin
    monkeypatch.setattr(root, "wait_window", real_wait)
    out = app._fp_waiting("a", [("a", False)], 0, "", 0)
    app._close_fp_window()
    root.destroy()
    assert out == "ready"


def test_silk_outside_the_new_courtyard_is_detected_and_a_shape_can_be_deleted():
    from ki_supply import core
    line = '  (fp_line (start -2 {y}) (end 2 {y}) (stroke (width 0.1) (type solid)) (layer "{layer}"))\n'
    crt = ('  (fp_rect (start -3 -1) (end 3 1) (stroke (width 0.05) (type solid)) (layer "F.CrtYd"))\n')
    inside = '(footprint "a" (layer "F.Cu")\n' + crt + line.format(y=0.5, layer="F.SilkS") + ')\n'
    outside = '(footprint "a" (layer "F.Cu")\n' + crt + line.format(y=1.5, layer="F.SilkS") + line.format(y=0, layer="F.Fab") + ')\n'
    assert not core.silk_outside_courtyard(inside) and core.silk_outside_courtyard(outside)
    fab = next(s for s in core.selectable_shapes(outside) if s["layer"] == "F.Fab")
    new = core.delete_shapes(outside, {core.shape_key(fab)})
    assert "F.Fab" not in new and "F.SilkS" in new and core.delete_shapes(outside, set()) == outside


def test_a_small_circle_sitting_on_a_long_edge_can_be_hit():
    from ki_supply import core
    circle = {"pts": [(0.03, 0.0), (0.0, 0.03), (-0.03, 0.0), (0.0, -0.03), (0.03, 0.0)]}
    edge = {"pts": [(-0.5, 0.0), (0.5, 0.0)]}
    assert core.shape_hit([circle, edge], 0.03, 0.0, 0.05) == 0 and core.shape_hit([circle, edge], 0.4, 0.0, 0.05) == 1


def test_standalone_app_reviews_a_given_folder_without_the_main_window(env, tmp_path, monkeypatch):
    tk = pytest.importorskip("tkinter")
    from ki_supply import gui_footprint
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("ekran yok")
    root.withdraw()
    monkeypatch.setattr(tk.Toplevel, "deiconify", lambda self: None)
    monkeypatch.setattr(tk.Toplevel, "grab_set", lambda self: None)
    d = tmp_path / "x.pretty"
    d.mkdir()
    (d / "a.kicad_mod").write_text('(footprint "a" (layer "F.Cu")\n  (pad "1" smd rect (at 0 0) (size 1 1) (layers "F.Cu")))\n', encoding="utf-8")
    app = gui_footprint.FootprintApp(root, str(d))
    real_wait, seen = root.wait_window, []

    def walk(w):
        for c in w.winfo_children():
            yield c
            yield from walk(c)

    def wait(finished):
        buttons = {str(c.cget("text")): c for c in walk(app._fp_win["body"]) if c.winfo_class() == "TButton"}
        if "Kaydet" not in buttons:
            real_wait(finished)
            return
        seen.append((app._fp_win["folder"] is not None, list(app._fp_win["listbox"].get_children())))
        buttons["İşlemi bitir"].invoke()
    monkeypatch.setattr(root, "wait_window", wait)
    app.run()
    root.destroy()
    assert seen == [(True, ["0"])]


def test_chip_gets_short_silk_lines_between_the_pads_only_when_they_fit():
    from ki_supply import core
    pads = ('  (pad "1" smd rect (at -0.42 0) (size 0.5 0.54) (layers "F.Cu"))\n'
            '  (pad "2" smd rect (at 0.42 0) (size 0.5 0.54) (layers "F.Cu"))\n')
    crt = '  (fp_rect (start -0.93 -{h}) (end 0.93 {h}) (stroke (width 0.05) (type solid)) (layer "F.CrtYd"))\n'
    fp = lambda h: '(footprint "C0402" (layer "F.Cu")\n' + pads + crt.format(h=h) + ')\n'
    wide, medium = core.chip_silk_segments(fp(0.53)), core.chip_silk_segments(fp(0.44))
    assert len(wide) == 2 and wide[1] == ((-0.17, 0.43), (0.17, 0.43))
    assert len(medium) == 2 and 0.1 <= medium[1][1][0] - medium[1][0][0] < 0.2 and medium[1][0][1] <= 0.38
    assert core.chip_silk_segments(fp(0.39)) == []                      # sığmıyor: çizilmez
    assert not core.silk_outside_courtyard(core.add_chip_silk(fp(0.44)))


def test_standalone_with_an_empty_folder_still_opens_the_window_and_can_switch(env, tmp_path, monkeypatch):
    tk = pytest.importorskip("tkinter")
    from ki_supply import gui_footprint
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("ekran yok")
    root.withdraw()
    monkeypatch.setattr(tk.Toplevel, "deiconify", lambda self: None)
    monkeypatch.setattr(tk.Toplevel, "grab_set", lambda self: None)
    empty, full = tmp_path / "e.pretty", tmp_path / "f.pretty"
    empty.mkdir()
    full.mkdir()
    (full / "a.kicad_mod").write_text('(footprint "a" (layer "F.Cu"))\n', encoding="utf-8")
    app = gui_footprint.FootprintApp(root, str(empty))
    shown, opened = [], []

    def walk(w):
        for c in w.winfo_children():
            yield c
            yield from walk(c)

    def wait(_finished):
        texts = [str(c.cget("text")) for c in walk(app._fp_win["body"]) if "text" in c.keys()]
        shown.append(str(empty) in texts)
        next(c for c in walk(app._fp_win["body"]) if c.winfo_class() == "TButton" and str(c.cget("text")) == "Klasör...").invoke()
    monkeypatch.setattr(root, "wait_window", wait)
    monkeypatch.setattr(gui_footprint.filedialog, "askdirectory", lambda **k: str(full))
    monkeypatch.setattr(app, "_review_footprints", lambda names, paths, pdir, *a: opened.append((names, pdir)) or (0, [], False))
    app.run()
    root.destroy()
    assert shown == [True] and opened == [(["a"], str(full))]


def test_model_button_shows_only_when_automatic_download_is_off(env, monkeypatch):
    tk = pytest.importorskip("tkinter")
    from ki_supply import gui
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("ekran yok")
    root.withdraw()
    app = gui.App(root)
    states = []
    for on in (True, False, True):
        app.cfg["easyeda_enabled"] = on
        app.show_model_button()
        states.append(bool(app.model_btn.winfo_manager()))
    root.destroy()
    assert states == [False, True, False]



def test_folder_button_keeps_the_same_window_open(env, tmp_path, monkeypatch):
    """Gerileme (07.12.2026): 'Klasör...' pencereyi kapatıp seçtiriyordu. Pencere ekran dışında gerçekten çizilir."""
    tk = pytest.importorskip("tkinter")
    from ki_supply import gui_footprint
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("ekran yok")
    root.withdraw()
    monkeypatch.setattr(tk.Toplevel, "grab_set", lambda self: None)
    empty, one, two = (tmp_path / n for n in ("e.pretty", "one.pretty", "two.pretty"))
    for d, names in ((empty, ""), (one, "a"), (two, "bc")):
        d.mkdir()
        for n in names:
            (d / f"{n}.kicad_mod").write_text(f'(footprint "{n}" (layer "F.Cu")\n  (pad "1" smd rect (at 0 0) (size 1 1) (layers "F.Cu")))\n',
                                              encoding="utf-8")
    app = gui_footprint.FootprintApp(root, str(empty))
    monkeypatch.setattr(app, "_place", lambda d: d.geometry("+-5000+-5000"))
    answers = iter([str(one), "", str(two)])
    seen, real_wait = [], root.wait_window

    def walk(w):
        for c in w.winfo_children():
            yield c
            yield from walk(c)

    def choose(**_kw):
        win = app._fp_win
        assert win["d"].winfo_exists() and win["d"].winfo_ismapped()          # seçim sırasında pencere açık
        return next(answers)
    monkeypatch.setattr(gui_footprint.filedialog, "askdirectory", choose)

    def wait(finished):
        win = app._fp_win
        buttons = {str(c.cget("text")): c for c in walk(win["body"]) if c.winfo_class() == "TButton"}
        if "İşlemi bitir" in buttons and "Kaydet" not in buttons:             # henüz denetleniyor
            real_wait(finished)
            return
        pump_events(root)
        seen.append((str(win["d"]), [win["listbox"].item(i, "text") for i in win["listbox"].get_children()]))
        if len(seen) == 1:
            win["folder"].invoke()                                            # boş klasör -> one
        elif len(seen) == 2:
            win["folder"].invoke()                                            # vazgeç: hiçbir şey değişmez
            assert finished.winfo_exists()
            win["folder"].invoke()                                            # -> two
        else:
            buttons["İşlemi bitir"].invoke()
    monkeypatch.setattr(root, "wait_window", wait)
    app.run()
    root.destroy()
    assert [x[1] for x in seen] == [[], ["a"], ["b", "c"]] and len({x[0] for x in seen}) == 1 and app._fp_win is None


def test_maintenance_tools_follow_the_local_library(env, monkeypatch, tmp_path):
    """Gerileme (07.12.2026): yerel kütüphane seçiliyken Ayarlar'daki araçlar varsayılanı açıyordu."""
    tk = pytest.importorskip("tkinter")
    from ki_supply import core, gui, ops
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("ekran yok")
    root.withdraw()
    ops.set_default_library_path(None, str(tmp_path / "varsayilan"), trusted=True)
    ops.set_local_library_path(core.load_config(), str(tmp_path / "yerel"), trusted=True)
    app = gui.App(root)
    paths = app._fp_paths()
    root.destroy()
    assert paths["pretty_dir"] == str(tmp_path / "yerel" / "lib" / "yerel.pretty")


def test_shifted_model_is_a_serious_problem_and_saving_fixes_it(env, tmp_path, monkeypatch):
    tk = pytest.importorskip("tkinter")
    from ki_supply import core, gui
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("ekran yok")
    root.withdraw()
    monkeypatch.setattr(tk.Toplevel, "deiconify", lambda self: None)
    monkeypatch.setattr(tk.Toplevel, "grab_set", lambda self: None)
    pts = [(x, y, z) for x in (-2.5, 2.5) for y in (-1.5, 1.5) for z in (0.0, 1.0)]
    faces = "0,1,3,2,-1,4,5,7,6,-1,1,3,7,5,-1"
    (tmp_path / "m.wrl").write_text("Shape { geometry IndexedFaceSet { coord Coordinate { point [ "
                                    + ", ".join(f"{x / 2.54} {y / 2.54} {z / 2.54}" for x, y, z in pts)
                                    + f" ] }} coordIndex [ {faces} ] }} }}\n", encoding="latin-1")
    text = ('(footprint "L" (layer "F.Cu")\n'
            '  (fp_rect (start -2.5 -1.5) (end 2.5 1.5) (stroke (width 0.1) (type solid)) (layer "F.Fab"))\n'
            '  (pad "1" smd rect (at -2.7 0) (size 0.8 4.6) (layers "F.Cu"))\n  (pad "2" smd rect (at 2.7 0) (size 0.8 4.6) (layers "F.Cu"))\n'
            '  (model "m.step" (offset (xyz 0.27 -0.5 0)) (scale (xyz 1 1 1)) (rotate (xyz 0 0 0))))\n')
    r = core.footprint_model_analysis(text, str(tmp_path / "m.wrl"), "L")
    assert r["shift"] and core.footprint_issues(r)[0] == ("agir", "3D model gövdeye göre kaymış")
    app = gui.App(root)

    def walk(w):
        for c in w.winfo_children():
            yield c
            yield from walk(c)

    def wait(_f):
        next(c for c in walk(app._fp_win["body"]) if c.winfo_class() == "TButton" and str(c.cget("text")) == "Kaydet").invoke()
    monkeypatch.setattr(root, "wait_window", wait)
    new = app.footprint_change_dialog("L", text, r)
    root.destroy()
    g = core.fp_geometry(new)
    assert [round(v, 2) for v in core._model_xf(g["models"][0])[2][:2]] == [0.0, 0.0]
    assert not core.footprint_model_analysis(new, str(tmp_path / "m.wrl"), "L")["shift"]


def test_download_uses_the_footprint_window_instead_of_its_own_dialog(env, tmp_path, monkeypatch):
    tk = pytest.importorskip("tkinter")
    from ki_supply import gui
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("ekran yok")
    root.withdraw()
    app = gui.App(root)
    assert app.edits_drawing_later and not hasattr(app, "model_preview_dialog") and not hasattr(app, "courtyard_dialog")
    d = tmp_path / "x.pretty"
    d.mkdir()
    (d / "old.kicad_mod").write_text("(footprint \"old\")\n", encoding="utf-8")
    before = app._footprint_times(str(d))
    (d / "new.kicad_mod").write_text("(footprint \"new\")\n", encoding="utf-8")
    opened = []
    monkeypatch.setattr(app, "_review_footprints", lambda names, *a: opened.append(names) or (0, [], False))
    app.open_saved_footprints(before, str(d))
    root.destroy()
    assert opened == [["new"]]


def test_small_steps_are_flattened_except_for_the_tight_courtyard():
    from ki_supply import core
    pads = "".join(f'  (pad "{i}" smd rect (at {x} {y}) (size 0.9 0.3) (layers "F.Cu"))\n'
                   for i, (x, y) in enumerate([(-1.5, y / 2) for y in range(-3, 4)] + [(1.5, y / 2) for y in range(-3, 4)], 1))
    text = '(footprint "L" (layer "F.Cu")\n  (fp_rect (start -1.7 -2.2) (end 1.7 2.2) (layer "F.Fab"))\n' + pads + ')\n'
    props = core.analyze_courtyard(text, None, "", "L")["props"]
    assert len(props["orta"]["pts"]) == 4 and len(props["siki"]["pts"]) > 4


def test_model_paths_with_kiprjmod_are_found(env, tmp_path):
    """Gerileme (07.12.2026): yerel kütüphanede ${KIPRJMOD} yolu çözülemeyip '3D model dosyası bulunamadı' deniyordu."""
    from ki_supply import gui_footprint
    (tmp_path / "p.kicad_pro").write_text("{}", encoding="utf-8")
    pretty, shapes = tmp_path / "lib" / "p.pretty", tmp_path / "lib" / "p.3dshapes"
    pretty.mkdir(parents=True)
    shapes.mkdir()
    (shapes / "m.step").write_text("x", encoding="utf-8")
    ref = "${KIPRJMOD}/lib/p.3dshapes/m.step"
    review = gui_footprint.FootprintReview()
    for root in (str(tmp_path), ""):                    # proje kökü verilmişse de verilmemişse de (başka klasör seçildi)
        paths = {"model_dir": "", "model_var": "", "project_root": root}
        assert review._resolve_model(ref, str(pretty), paths).endswith("m.step")


def test_pin1_mark_is_copied_to_fab_and_follows_the_silk_mark():
    from ki_supply import core
    text = ('(footprint "x" (layer "F.Cu")\n  (pad "1" smd rect (at -2 0) (size 1 1) (layers "F.Cu"))\n'
            '  (pad "2" smd rect (at 2 0) (size 1 1) (layers "F.Cu")))\n')
    dot = {"kind": "dot", "x": -3.5, "y": 0.0, "size": 0.5, "angle": 0}
    plus = {"kind": "plus", "x": -3.0, "y": 0.0, "size": 0.5, "angle": 0}
    fab = lambda t: [core._shape_pts(n) for n, _ in core._mark_nodes(core.parse_sexpr(t), core.FAB_MARK_PREFIX)]
    new = core.set_marks(text, [dot, plus])
    assert len(fab(new)) == 1 and fab(new)[0][0] == (-3.25, 0.0) and core.read_marks(new) == [dot, plus]
    assert core.set_marks(new, [dot, plus]) == new
    moved = core.set_marks(new, [dict(dot, x=-3.0, y=1.0)])
    assert len(fab(moved)) == 1 and fab(moved)[0][0] == (-2.75, 1.0)
    assert fab(core.set_marks(moved, [])) == [] and fab(core.set_marks(text, [plus])) == []
    assert all(s["layer"] != "F.Fab" for s in core.selectable_shapes(new))


def test_fab_outline_gets_a_pin1_chamfer_except_on_unpolarized_chips():
    import shapely.geometry as G
    from ki_supply import core
    ring = [(-2, -1), (2, -1), (2, 1), (-2, 1), (-2, -1)]
    pads = '  (pad "1" smd rect (at -2 0.5) (size 1 1) (layers "F.Cu"))\n  (pad "2" smd rect (at 2 0.5) (size 1 1) (layers "F.Cu")))\n'
    fab = lambda name: core._pin1_chamfer(G, core.fp_geometry(f'(footprint "{name}" (layer "F.Cu")\n' + pads), ring)
    cut = fab("SOT-23")
    assert (-2.0, 1.0) not in cut and (-1.5, 1.0) in cut and (-2.0, 0.5) in cut     # sol alt köşe, %25 = 0,5 mm
    assert fab("R_0603_1608Metric") == ring


def test_fab_reference_size_follows_kicad_and_moves_outside_for_tiny_parts():
    from ki_supply import core
    box = lambda w, h: (-w / 2, -h / 2, w / 2, h / 2)
    assert core.fab_reference_layout(box(1.0, 0.5)) == (0.0, 0.0, 0, 0.25, 0.04)
    assert core.fab_reference_layout(box(1.6, 0.8))[3:] == (0.4, 0.06)
    assert core.fab_reference_layout(box(2.0, 1.25))[3:] == (0.5, 0.08)
    assert core.fab_reference_layout(box(3.0, 8.0))[2:4] == (90, 1.0) and core.fab_reference_layout(box(10, 8))[3] == 1.0
    x, y, angle, size, _ = core.fab_reference_layout(box(0.6, 0.3))
    assert size == 0.25 and y < -0.15 and abs(y + 0.675) < 0.01
    text = ('(footprint "c" (layer "F.Cu")\n  (fp_text user "${REFERENCE}" (at 0 3) (layer "F.Fab")\n'
            '    (effects (font (size 1 1) (thickness 0.15)))\n  )\n  (fp_text value "c" (at 0 2) (layer "F.Fab"))\n)\n')
    new = core.set_fab_reference(text, box(1.0, 0.5))
    assert new.count("${REFERENCE}") == 1 and "(size 0.25 0.25)" in new and "fp_text value" in new
    assert core.footprint_view(new)["refs"] == [((0.0, 0.0), 0.25, 0.0)]


def test_matching_many_pads_is_fast_and_finds_the_shift():
    """Gerileme (07.12.2026): 256 pad'li BGA'da bacak-pad eşleştirmesi dakikalarca sürüyordu."""
    import time
    from ki_supply import core
    targets = [(i * 1.0, j * 1.0) for i in range(16) for j in range(16)]
    clusters = [(x - 0.4, y + 0.2, 0, 0, 0, 0) for x, y in targets]
    start = time.perf_counter()
    n, err, tx, ty = core._register(targets, clusters)
    assert time.perf_counter() - start < 5 and n == 256 and err < 1e-6 and abs(tx - 0.4) < 1e-6 and abs(ty + 0.2) < 1e-6


def test_slim_faces_drops_only_duplicates_and_flat_ones():
    from ki_supply import core
    tri = [(0, 0), (1, 0), (0, 1)]
    assert core._slim_faces([tri, list(reversed(tri)), [(0, 0), (1, 0), (2, 0)], [(0, 0), (0.001, 0), (0, 0.001)]]) == [tri]


def test_square_pins_that_already_sit_on_their_pads_are_not_reported_as_shifted():
    from ki_supply import core
    text = ('(footprint "LED" (layer "F.Cu")\n  (pad "1" thru_hole circle (at 0 -1.27) (size 1.2 1.2) (drill 0.8) (layers "*.Cu"))\n'
            '  (pad "2" thru_hole circle (at 0 1.27) (size 1.2 1.2) (drill 0.8) (layers "*.Cu"))\n'
            '  (model "m.step" (offset (xyz 0 0 0)) (scale (xyz 1 1 1)) (rotate (xyz 0 0 0))))\n')
    pins = [(x, y + dy, z) for y in (-1.27, 1.27) for x in (-0.25, 0.25) for dy in (-0.25, 0.25) for z in (-3.0, 0.0)]
    body = [(x, y, z) for x in (-2, 2) for y in (-2.5, 2.5) for z in (0.5, 4.0)]
    g = core.fp_geometry(text)
    assert core.propose_placement([pins, body], g, g["models"][0])["off"][:2] == (0.0, 0.0)


def test_gui_save_does_not_compute_the_drawing(tmp_path, monkeypatch):
    from ki_supply import core

    class UI:
        edits_drawing_later = True

        def log_write(self, *a, **k):
            pass
    monkeypatch.setattr(core, "analyze_courtyard", lambda *a, **k: pytest.fail("kayıtta courtyard hesaplanmamalı"))
    (tmp_path / "t.kicad_mod").write_text('(footprint "t" (layer "F.Cu"))\n', encoding="utf-8")
    flow = core.SaveFlow.__new__(core.SaveFlow)
    flow.ui = UI()
    report = []
    assert flow._courtyard_fix(str(tmp_path / "t.kicad_mod"), "t", "", {}, "t", report) is None and report


def test_copied_shapes_move_scale_and_rotate_as_a_group_in_the_window(env, monkeypatch):
    tk = pytest.importorskip("tkinter")
    from ki_supply import core, gui
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("ekran yok")
    root.withdraw()
    monkeypatch.setattr(tk.Toplevel, "grab_set", lambda self: None)
    app = gui.App(root)
    monkeypatch.setattr(app, "_place", lambda d: d.geometry("+-5000+-5000"))
    r = core.footprint_model_analysis(_OLD, "", "a")

    def walk(w):
        for c in w.winfo_children():
            yield c
            yield from walk(c)

    def wait(_f):
        for _ in range(6):
            pump_events(root)
        body = app._fp_win["body"]
        left, right = [c for c in walk(body) if c.winfo_class() == "Canvas"]
        buttons = {str(c.cget("text")): c for c in walk(body) if c.winfo_class() == "TButton"}
        left.event_generate("<ButtonPress-1>", x=1, y=1)
        left.event_generate("<ButtonRelease-1>", x=left.winfo_width() - 1, y=left.winfo_height() - 1)
        pump_events(root)
        fields = [c for c in walk(body) if c.winfo_class() == "TEntry"][:3]
        assert all(f.winfo_manager() and f.instate(["disabled"]) for f in fields)     # görünür ama gri
        assert "Öneriye kopyala" not in buttons

        def menu_choose(menu, x, y):
            labels = {menu.entrycget(i, "label").split("   (")[0]: i for i in range(menu.index("end") + 1)}
            if "Kopyala" in labels and menu.entrycget(labels["Kopyala"], "state") != "disabled" and not chosen:
                chosen.append("kopya")
                menu.invoke(labels["Kopyala"])
            else:
                sub_menu = menu.nametowidget(menu.entrycget(labels["Yapıştır"], "menu"))
                sub_menu.invoke(next(i for i in range(sub_menu.index("end") + 1) if sub_menu.entrycget(i, "label") == "Dwgs.User"))
        chosen = []
        monkeypatch.setattr(tk.Menu, "tk_popup", menu_choose)
        for _ in range(2):                                                    # sağ tık: kopyala, sonra yapıştır > Dwgs.User
            left.event_generate("<ButtonPress-3>", x=3, y=3)
            left.event_generate("<ButtonRelease-3>", x=3, y=3)
            pump_events(root)
        assert all(f.instate(["!disabled"]) for f in fields)
        gx, gy, pct = [c for c in walk(body) if c.winfo_class() == "TEntry"][:3]
        for entry, value in ((gx, "5"), (gy, "-4"), (pct, "50")):
            entry.delete(0, "end")
            entry.insert(0, value)
        pump_events(root)
        handle = [right.coords(i) for i in right.find_all() if right.type(i) == "rectangle" and right.itemcget(i, "fill") == "#000000"][-1]
        assert handle                                                       # köşe tutamacı çizildi
        buttons["Kaydet"].invoke()
    monkeypatch.setattr(root, "wait_window", wait)
    new = app.footprint_change_dialog("a", _OLD, r)
    root.destroy()
    got = [sh for sh in core.selectable_shapes(new) if sh["layer"] == "Dwgs.User"]
    xs = [x for sh in got for x, _ in sh["pts"]]
    ys = [y for sh in got for _, y in sh["pts"]]
    assert len(got) == 2 and abs((min(xs) + max(xs)) / 2 - 5) < 0.01 and abs((min(ys) + max(ys)) / 2 + 4) < 0.01
    assert abs((max(xs) - min(xs)) - 0.5 * 6.3) < 0.05                      # özgün genişlik 6,3 mm, %50


def test_move_points_rotates_and_scales_about_the_centre():
    from ki_supply import core
    got = core.move_points([(2.0, 0.0)], (1.0, 1.0, 2.0, 90, 1.0, 0.0))[0]
    assert abs(got[0] - 2.0) < 1e-9 and abs(got[1] - 3.0) < 1e-9


def test_layer_legend_hides_only_the_view_and_is_remembered(env, monkeypatch):
    tk = pytest.importorskip("tkinter")
    from ki_supply import core, gui
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("ekran yok")
    root.withdraw()
    monkeypatch.setattr(tk.Toplevel, "grab_set", lambda self: None)
    app = gui.App(root)
    monkeypatch.setattr(app, "_place", lambda d: d.geometry("+-5000+-5000"))
    r = core.footprint_model_analysis(_OLD, "", "a")
    view = core.footprint_view(_OLD)
    assert all(len(view["layers"][k]) == len(view[k]) for k in ("polys", "lines", "circles")) and "pads" in view["layers"]["polys"]
    counts = []

    def walk(w):
        for c in w.winfo_children():
            yield c
            yield from walk(c)

    def wait(_f):
        for _ in range(6):
            pump_events(root)
        body = app._fp_win["body"]
        left = [c for c in walk(body) if c.winfo_class() == "Canvas"][0]
        box = {str(c.cget("text")): c for c in walk(body) if c.winfo_class() in ("TCheckbutton", "TButton")}
        red = lambda: sum(left.type(i) == "polygon" and left.itemcget(i, "fill") == "#c83c3c" for i in left.find_all())
        counts.append(red())
        box["Pad ve delikler"].invoke()
        pump_events(root)
        counts.append(red())
        left.event_generate("<ButtonPress-1>", x=1, y=1)
        box["F.SilkS"].invoke()                                               # gizli katman kutuyla da seçilemez
        left.event_generate("<ButtonPress-1>", x=1, y=1)
        left.event_generate("<ButtonRelease-1>", x=left.winfo_width() - 1, y=left.winfo_height() - 1)
        pump_events(root)
        counts.append(next(str(c.cget("text")) for c in walk(body) if c.winfo_class() == "TLabel" and "yapıştırıldı" in str(c.cget("text"))))
        box["Atla"].invoke()
    monkeypatch.setattr(root, "wait_window", wait)
    assert app.footprint_change_dialog("a", _OLD, r) == _OLD
    root.destroy()
    assert counts[0] == 1 and counts[1] == 0 and counts[2].startswith("0 ")
    assert core.load_config()["fp_hidden_layers"] == ["F.SilkS", "pads"]


def test_panning_and_zooming_do_not_rebuild_or_reread_the_footprint(env, monkeypatch):
    """Gerileme (08.12.2026): 900 pad'li BGA'da her fare adımı dosyayı yeniden okuyup çizimi baştan kuruyordu (~1 sn)."""
    tk = pytest.importorskip("tkinter")
    from ki_supply import core, gui, gui_footprint
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("ekran yok")
    root.withdraw()
    monkeypatch.setattr(tk.Toplevel, "grab_set", lambda self: None)
    app = gui.App(root)
    monkeypatch.setattr(app, "_place", lambda d: d.geometry("+-5000+-5000"))
    r = core.footprint_model_analysis(_OLD, "", "a")
    calls = []

    def walk(w):
        for c in w.winfo_children():
            yield c
            yield from walk(c)

    def wait(_f):
        for _ in range(8):
            pump_events(root)
        body = app._fp_win["body"]
        left = [c for c in walk(body) if c.winfo_class() == "Canvas"][0]
        for name in ("draw_preview", "set_marks", "selectable_shapes"):
            real = getattr(gui_footprint, name)
            monkeypatch.setattr(gui_footprint, name, lambda *a, _n=name, _f=real, **k: calls.append(_n) or _f(*a, **k))
        before = left.coords(left.find_all()[0])
        left.event_generate("<ButtonPress-3>", x=100, y=100)
        for i in range(1, 6):
            left.event_generate("<B3-Motion>", x=100 + 10 * i, y=100, state=1024)
            left.event_generate("<MouseWheel>", x=150, y=100, delta=120)
        pump_events(root)
        assert calls == [] and left.coords(left.find_all()[0]) != before       # öğeler taşındı, hiçbir şey yeniden okunmadı
        next(c for c in walk(body) if c.winfo_class() == "TButton" and str(c.cget("text")) == "Atla").invoke()
    monkeypatch.setattr(root, "wait_window", wait)
    app.footprint_change_dialog("a", _OLD, r)
    root.destroy()


def test_remaining_issues_follow_the_choices_and_external_edits_are_noticed(env, tmp_path, monkeypatch):
    tk = pytest.importorskip("tkinter")
    from ki_supply import gui
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("ekran yok")
    root.withdraw()
    monkeypatch.setattr(tk.Toplevel, "deiconify", lambda self: None)
    monkeypatch.setattr(tk.Toplevel, "grab_set", lambda self: None)
    text = '(footprint "a" (layer "F.Cu")\n  (pad "1" smd rect (at 0 0) (size 1 1) (layers "F.Cu")))\n'
    for n in "ab":
        (tmp_path / f"{n}.kicad_mod").write_text(text, encoding="utf-8")
    app = gui.App(root)
    paths = {"pretty_dir": str(tmp_path), "model_dir": "", "model_var": "", "project_root": ""}
    real_wait, seen = root.wait_window, []

    def walk(w):
        for c in w.winfo_children():
            yield c
            yield from walk(c)

    def labels():
        return {str(c.cget("text")) for c in walk(app._fp_win["body"]) if c.winfo_class() == "Label"}

    def pump(seconds=1.5):
        end = time.time() + seconds
        while time.time() < end:
            pump_events(root)
            time.sleep(0.02)

    def wait(finished):
        buttons = {str(c.cget("text")): c for c in walk(app._fp_win["body"]) if c.winfo_class() == "TButton"}
        if "Kaydet" not in buttons:
            real_wait(finished)
            return
        seen.append(1)
        if len(seen) == 1:
            pump()
            after = [str(c.cget("text")) for c in walk(app._fp_win["body"]) if c.winfo_class() == "Label"]
            assert after.count("Courtyard yok") == 1                      # başlıkta var; önerilen courtyard ile öneride yok
            app._fp_win["listbox"].selection_set("1")
            pump_events(root)
        elif len(seen) == 2:
            (tmp_path / "a.kicad_mod").write_text(text.replace('"a"', '"a" (attr smd)'), encoding="utf-8")
            app._fp_win["listbox"].selection_set("0")                     # a'ya dön: dosya değişmiş
            pump_events(root)
        else:
            assert "Montaj türü eksik / yanlış" not in labels()
            buttons["İşlemi bitir"].invoke()
    import time
    monkeypatch.setattr(gui.messagebox, "askyesnocancel", lambda *a, **k: False)
    monkeypatch.setattr(root, "wait_window", wait)
    app._review_footprints(["a", "b"], paths, str(tmp_path))
    root.destroy()
    assert len(seen) == 3


def test_right_drawing_shapes_are_selected_by_click_then_copied_or_deleted(env, monkeypatch):
    tk = pytest.importorskip("tkinter")
    from ki_supply import core, gui
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("ekran yok")
    root.withdraw()
    monkeypatch.setattr(tk.Toplevel, "grab_set", lambda self: None)
    app = gui.App(root)
    monkeypatch.setattr(app, "_place", lambda d: d.geometry("+-5000+-5000"))
    sample = _OLD.replace('(fill none) (layer "F.SilkS")', '(fill none) (layer "F.Fab")')
    r = core.footprint_model_analysis(sample, "", "a")
    menus = []

    def walk(w):
        for c in w.winfo_children():
            yield c
            yield from walk(c)

    def wait(_f):
        for _ in range(8):
            pump_events(root)
        body = app._fp_win["body"]
        right = [c for c in walk(body) if c.winfo_class() == "Canvas"][1]
        circle = next(right.coords(i) for i in right.find_all() if right.type(i) == "oval")
        x, y = round(circle[2]), round((circle[1] + circle[3]) / 2)

        def popup(menu, *_a):
            labels = {menu.entrycget(i, "label").split("   (")[0]: i for i in range(menu.index("end") + 1)}
            menus.append(sorted(labels))
            menu.invoke(labels["Kopyala" if len(menus) == 1 else "Sil"])
        monkeypatch.setattr(tk.Menu, "tk_popup", popup)
        right.event_generate("<ButtonPress-1>", x=x, y=y)                     # sol tık: seç
        right.event_generate("<ButtonRelease-1>", x=x, y=y)
        for _ in range(2):                                                    # sağ tık: önce Kopyala, sonra Sil
            right.event_generate("<ButtonPress-3>", x=x, y=y)
            right.event_generate("<ButtonRelease-3>", x=x, y=y)
            pump_events(root)
        next(c for c in walk(body) if c.winfo_class() == "TButton" and str(c.cget("text")) == "Kaydet").invoke()
    monkeypatch.setattr(root, "wait_window", wait)
    new = app.footprint_change_dialog("a", sample, r)
    root.destroy()
    assert all({"Kopyala", "Sil", "Yapıştır"} <= set(m) for m in menus) and len(menus) == 2
    assert not any(str(sh["node"][0]) == "fp_circle" for sh in core.selectable_shapes(new))


@pytest.mark.parametrize("on", [False, True])
def test_save_and_model_button_follow_the_auto_download_setting(env, monkeypatch, on):
    """Kapalıyken: 'Model indir' görünür, Kaydet indirmez. Açıkken: düğme gizli, Kaydet indirir."""
    tk = pytest.importorskip("tkinter")
    from ki_supply import gui
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("ekran yok")
    root.withdraw()
    app = gui.App(root)
    app.cfg["easyeda_enabled"] = on
    app.show_model_button()
    downloads, staged = [], []
    monkeypatch.setattr(app, "_easyeda", lambda code: (downloads.append(code), (None, None))[1])
    monkeypatch.setattr(app, "_ee_probe", lambda code: True)
    monkeypatch.setattr(app, "_stage_model", staged.append)
    for name in ("showinfo", "showwarning", "showerror"):
        monkeypatch.setattr(gui.messagebox, name, lambda *a, **k: None)
    monkeypatch.setattr(gui.messagebox, "askyesnocancel", lambda *a, **k: True)
    monkeypatch.setattr(gui.messagebox, "askyesno", lambda *a, **k: True)
    app.name_var.set("X1")
    app.vars["Distributor"].set("LCSC")
    app.vars["Distributor Number"].set("C25804")
    assert bool(app.model_btn.winfo_manager()) is (not on)
    app.save()
    assert downloads == (["C25804"] if on else [])
    if not on:
        app.download_model()
        assert staged == ["C25804"]
    root.destroy()
