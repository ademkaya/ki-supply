"""Kullanıcının kendi dağıtıcısı: bir yuvaya yazılır; doldurma, sıralama, üzerine yazma onu bozmaz."""
from ki_supply import core

from test_webapp import call, srv  # noqa: F401
from test_weblib import lib, make


def slots(path):
    sym = core.top_symbols(core.parse_sexpr(open(path, encoding="utf-8").read()))[0]
    props = core._prop_nodes(sym)
    return [tuple(str(props[f][2]) for f in sl) for sl in core.DIST_SLOTS]


def add(srv, **more):
    return lib(srv, op="add_custom", name="P1", distributor="Robotistan", number="RB-1", mpn="P1", **more)


def test_it_goes_into_its_own_slot_after_confirmation(srv, env):
    path = make(env)
    assert add(srv)[0] == 200 and "RB-1" not in open(path, encoding="utf-8").read()
    assert add(srv, confirm=True)[1]["written"] is True
    assert extra(path) == [("Robotistan", "RB-1", "P1")] and not any(s[1] == "RB-1" for s in slots(path))
    assert add(srv, confirm=True)[0] != 200                                         # ikinci kez eklenmez
    assert lib(srv, op="add_custom", name="P1", distributor="Digi Key", number="1", confirm=True)[0] != 200
    assert lib(srv, op="remove_dist", name="P1", distributor="Robotistan", confirm=True)[0] == 200
    assert extra(path) == [("", "", "")]
    assert add(srv, confirm=True)[1]["written"] is True and extra(path) == [("Robotistan", "RB-1", "P1")]   # boşalan yer kullanılır


def test_filling_and_reordering_leave_it_alone(srv, env):
    path = make(env)
    add(srv, confirm=True)
    text = open(path, encoding="utf-8").read()
    assert core.scan_slots(core.top_symbols(core.parse_sexpr(text))[0])[3] == ""
    new, rep = core.plan_dist_order(text, ["TME", "LCSC", "Farnell", "Mouser", "Digikey"])
    assert not rep["unknown"] and "P1" in rep["changed"]
    open(path, "w", encoding="utf-8").write(new)
    assert extra(path) == [("Robotistan", "RB-1", "P1")] and ("Mouser", "595-X", "P1") in slots(path)


def test_overwriting_the_symbol_keeps_it(srv, env):
    path = make(env)
    add(srv, confirm=True)
    values = dict(core.TEMPLATE_VALUES, **{f: "" for sl in core.DIST_SLOTS for f in sl})
    values.update({sl[0]: n for sl, n in zip(core.DIST_SLOTS, ("Digikey", "Mouser", "LCSC", "Farnell", "TME"))})
    core.save_to_library(path, "P1", values, {"pin_numbers": None, "pin_names": None, "subs": [], "label": ""}, lambda: True)
    assert extra(path) == [("Robotistan", "RB-1", "P1")]


def test_overwriting_with_values_that_already_carry_it_does_not_duplicate(srv, env):
    path = make(env)
    add(srv, confirm=True)
    values = dict(core.TEMPLATE_VALUES, **{f: "" for sl in core.DIST_SLOTS for f in sl})
    values.update({sl[0]: n for sl, n in zip(core.DIST_SLOTS, ("Digikey", "Mouser", "LCSC", "Farnell", "Robotistan"))})
    values.update({core.DIST_SLOTS[4][1]: "RB-1", core.DIST_SLOTS[4][2]: "P1"})
    core.save_to_library(path, "P1", values, {"pin_numbers": None, "pin_names": None, "subs": [], "label": ""}, lambda: True)
    assert [s[0] for s in slots(path) + extra(path)].count("Robotistan") == 1


def extra(path):
    sym = core.top_symbols(core.parse_sexpr(open(path, encoding="utf-8").read()))[0]
    props = core._prop_nodes(sym)
    return [tuple(str(props[f][2]) for f in sl) for sl in core.extra_slots(props)]


def test_a_full_symbol_still_takes_more_without_removing_any(srv, env):
    path = make(env)
    text = open(path, encoding="utf-8").read()
    props = core._prop_nodes(core.top_symbols(core.parse_sexpr(text))[0])
    names = ("Digikey", "Mouser", "LCSC", "Farnell", "TME")
    full = core._set_prop_values(text, [(props[sl[i]], v) for n, sl in zip(names, core.DIST_SLOTS) for i, v in ((0, n), (1, n + "-1"), (2, "P1"))])
    open(path, "w", encoding="utf-8").write(full)
    assert add(srv, confirm=True)[1]["written"] is True
    assert lib(srv, op="add_custom", name="P1", distributor="Direnc.net", number="D-2", confirm=True)[1]["written"] is True
    assert extra(path) == [("Robotistan", "RB-1", "P1"), ("Direnc.net", "D-2", "P1")]
    assert [s[1] for s in slots(path)] == [n + "-1" for n in names]                 # beşine dokunulmadı
    shown = call(srv, "/api/part?name=P1")[1]["distributors"]
    assert [d["distributor"] for d in shown if d["filled"]][-2:] == ["Robotistan", "Direnc.net"]
