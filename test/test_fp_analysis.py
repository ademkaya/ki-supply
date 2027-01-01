"""Footprint çözümleme ve courtyard önerisi (arayüzden bağımsız)."""
import pytest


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


def test_small_steps_are_flattened_except_for_the_tight_courtyard():
    from ki_supply import core
    pads = "".join(f'  (pad "{i}" smd rect (at {x} {y}) (size 0.9 0.3) (layers "F.Cu"))\n'
                   for i, (x, y) in enumerate([(-1.5, y / 2) for y in range(-3, 4)] + [(1.5, y / 2) for y in range(-3, 4)], 1))
    text = '(footprint "L" (layer "F.Cu")\n  (fp_rect (start -1.7 -2.2) (end 1.7 2.2) (layer "F.Fab"))\n' + pads + ')\n'
    props = core.analyze_courtyard(text, None, "", "L")["props"]
    assert len(props["orta"]["pts"]) == 4 and len(props["siki"]["pts"]) > 4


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


def test_move_points_rotates_and_scales_about_the_centre():
    from ki_supply import core
    got = core.move_points([(2.0, 0.0)], (1.0, 1.0, 2.0, 90, 1.0, 0.0))[0]
    assert abs(got[0] - 2.0) < 1e-9 and abs(got[1] - 3.0) < 1e-9
