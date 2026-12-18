from ki_supply import core, step2wrl


def test_nested_transforms_are_baked_into_the_points(tmp_path):
    wrl = tmp_path / "a.wrl"
    wrl.write_text("#VRML V2.0 utf8\nTransform { translation 1 0 0 children [ Transform { rotation 0 0 1 1.5707963 children [\n"
                   "Shape { geometry IndexedFaceSet { coord Coordinate { point [ 1 0 0, 2 0 0, 2 1 0 ] } coordIndex [0,1,2,-1] } } ] } ] }\n",
                   encoding="utf-8")
    wrl.write_text(step2wrl.bake_transforms(wrl.read_text(encoding="utf-8")), encoding="utf-8")
    lo_hi = [round(v / 2.54, 4) for v in core.wrl_bbox(str(wrl))]
    assert lo_hi == [0, 1, 0, 1, 2, 0]


def test_overhanging_body_is_aligned_when_it_matches_the_silkscreen():
    pads, silk = (-2.95, -1.9, 2.95, 1.9), (-0.5, -2.8, 13.2, 2.8)
    assert core._model_matches_drawing((-2.0, -2.8, 13.1, 2.8), silk, pads)
    assert not core._model_matches_drawing((5.0, -2.8, 20.0, 2.8), silk, pads)      # çizimin dışında: hizasız
    assert not core._model_matches_drawing((-1.0, -1.0, 1.0, 1.0), silk, pads)      # çizimi kaplamıyor
    assert not core._model_matches_drawing((-2.0, -2.8, 13.1, 2.8), None, pads)


def test_attr_suggestion_keeps_flags_and_the_window_value_is_written():
    text = ('(footprint "m" (layer "F.Cu")\n  (attr exclude_from_pos_files exclude_from_bom)\n'
            '  (pad "1" thru_hole circle (at 0 0) (size 4 4) (drill 2.2) (layers "*.Cu")))\n')
    r = core.analyze_courtyard(text, None, "", "m")
    assert r["attr_new"] == "through_hole exclude_from_pos_files exclude_from_bom"
    same = core.apply_footprint_changes(text, r, None, "exclude_from_bom exclude_from_pos_files")
    assert same == text
    assert "(attr through_hole dnp)" in core.apply_footprint_changes(text, r, None, "through_hole dnp")
    assert "(attr" not in core.apply_footprint_changes(text, r, None, "")
    outline = core.footprint_view(text)["polys"][0][0]
    assert len(outline) == 48 and all(abs((x * x + y * y) ** 0.5 - 2) < 1e-6 for x, y in outline)


def test_round_pads_stay_round_and_holes_are_drawn_with_their_size():
    text = ('(footprint "m" (layer "F.Cu")\n  (pad "1" thru_hole circle (at 0 0) (size 4 4) (drill 2.2) (layers "*.Cu")))\n')
    g = core.fp_geometry(text)
    assert len(g["pads"][0]) == 48
    view = core.footprint_view(text)
    assert view["texts"][0][1] == "Ø2.2" and abs(view["texts"][0][0][1] - 1.1) < 0.01 and view["polys"][-1][1] == "hole"
    assert view["pins"] == [((0.0, 0.0), "1", 4.0)]
    r = core.analyze_courtyard(text, None, "", "m")
    pts = r["props"]["orta"]["pts"]
    radii = [(x * x + y * y) ** 0.5 for x, y in pts]
    assert max(radii) - min(radii) < 0.1                      # yuvarlak pad: yuvarlak courtyard


def test_no_pin1_mark_is_added_and_small_steps_do_not_slant_edges():
    from shapely.geometry import box
    pads = ('  (pad "1" smd rect (at -2 0) (size 1 1.4) (layers "F.Cu"))\n  (pad "2" smd rect (at 2 0) (size 1 1.4) (layers "F.Cu")))\n')
    for name in ("C_0805_2012Metric", "CAP_10x16mm_Vertical", "D_SOD-123"):
        g = core.fp_geometry(f'(footprint "{name}" (layer "F.Cu")\n' + pads)
        assert core.propose_silk_outline(g, {"body_poly": box(-1.2, -0.8, 1.2, 0.8)})["circles"] == [], name
    assert core.SIL_SIMPLIFY < 0.01


def test_user_marks_round_trip_and_leave_hand_drawn_silk_alone():
    hand = '  (fp_line (start -1 -1) (end 1 -1) (stroke (width 0.12) (type solid)) (layer "F.SilkS"))\n'
    text = ('(footprint "x" (layer "F.Cu")\n' + hand + '  (pad "1" smd rect (at -2 0) (size 1 1) (layers "F.Cu")))\n')
    marks = [{"kind": k, "x": 1.5 + i, "y": -2.25, "size": 1.2, "angle": 90 * (i % 4)} for i, k in enumerate(core.MARK_KINDS)]
    new = core.set_marks(text, marks)
    assert core.read_marks(new) == marks and core.set_marks(new, marks) == new
    cleared = core.set_marks(new, [])
    assert core.read_marks(cleared) == [] and "fp_line" in cleared and "fp_poly" not in cleared
    assert core.marks_touch_pads(text, [dict(marks[0], x=-2.0, y=0.0)]) == [0] and core.marks_touch_pads(text, marks) == []


def test_faces_are_not_read_for_a_model_that_is_not_on_the_pads(tmp_path, monkeypatch):
    wrl = tmp_path / "m.wrl"
    wrl.write_text("point [ 0 0 0, 20 0 0, 20 20 1 ]", encoding="latin-1")
    text = '(footprint "r" (layer "F.Cu")\n  (model "m.step" (offset (xyz 0 0 0)) (scale (xyz 1 1 1)) (rotate (xyz 0 0 0))))\n'
    read = []
    monkeypatch.setattr(core, "model_footprint_faces", lambda *a: read.append(a) or [])
    core.footprint_model_analysis(text, str(wrl), "r")
    assert read == []


def test_smd_model_is_moved_onto_a_body_drawing_of_the_same_size():
    text = ('(footprint "L" (layer "F.Cu")\n'
            '  (fp_rect (start -2.5 -1.5) (end 2.5 1.5) (stroke (width 0.1) (type solid)) (layer "F.Fab"))\n'
            '  (fp_circle (center -2 1.8) (end -1.85 1.8) (stroke (width 0.1) (type solid)) (layer "F.Fab"))\n'
            '  (pad "1" smd rect (at -2.7 0) (size 0.8 4.6) (layers "F.Cu"))\n  (pad "2" smd rect (at 2.7 0) (size 0.8 4.6) (layers "F.Cu"))\n'
            '  (model "m.step" (offset (xyz 0.27 -0.5 0)) (scale (xyz 1 1 1)) (rotate (xyz 0 0 0))))\n')
    box = [(x, y, z) for x in (-2.5, 2.5) for y in (-1.5, 1.5) for z in (0.0, 1.0)]
    g = core.fp_geometry(text)
    prop = core.propose_placement([box], g, g["models"][0])
    assert prop["changed"] and abs(prop["off"][0]) < 0.01 and abs(prop["off"][1]) < 0.01


def test_smd_model_is_not_moved_without_a_body_drawing_of_its_size():
    text = ('(footprint "LED" (layer "F.Cu")\n'
            '  (pad "1" smd rect (at -1 0) (size 2 1) (layers "F.Cu"))\n  (pad "2" smd rect (at 1 0) (size 2 1) (layers "F.Cu"))\n'
            '  (model "m.step" (offset (xyz 6 0 0)) (scale (xyz 1 1 1)) (rotate (xyz 0 0 0))))\n')
    box = [(x, y, z) for x in (-3, 3) for y in (-2.5, 2.5) for z in (0.0, 1.0)]
    g = core.fp_geometry(text)
    assert core.propose_placement([box], g, g["models"][0])["off"][:2] == (6.0, 0.0)
