"""Dağıtıcı tablosu: satır ekleme ve silme Kaydet'te tek yazışta, arama yapılmadan."""
from ki_supply import core

from test_custom_dist import extra, slots
from test_webapp import call, srv  # noqa: F401
from test_weblib import lib, make


def save(srv, **more):
    return lib(srv, op="set_many", name="P1", changes={}, confirm=True, **more)


def test_rows_are_added_by_name(srv, env):
    path = make(env)
    out = save(srv, add=[{"name": "Robotistan", "number": "RB-1", "mpn": ""}, {"name": "LCSC", "number": "C1", "mpn": "P1-L"}])
    assert out[0] == 200 and out[1]["written"] is True
    assert extra(path) == [("Robotistan", "RB-1", "P1")] and ("LCSC", "C1", "P1-L") in slots(path)


def test_rows_are_removed_and_a_known_name_keeps_its_slot(srv, env):
    path = make(env)
    save(srv, add=[{"name": "Robotistan", "number": "RB-1"}])
    mouser = next(s for s in core.DIST_SLOTS if ("Mouser", "595-X", "P1") == tuple(str(core._prop_nodes(
        core.top_symbols(core.parse_sexpr(open(path, encoding="utf-8").read()))[0])[f][2]) for f in s))
    assert save(srv, remove=[mouser[0], "Distributor 6"])[1]["written"] is True
    assert ("Mouser", "", "") in slots(path) and extra(path) == [("", "", "")]


def test_a_bad_row_writes_nothing(srv, env):
    path = make(env)
    before = open(path, encoding="utf-8").read()
    for bad in ({"name": "", "number": "1"}, {"name": "Robotistan", "number": ""}, {"name": "Mouser", "number": "2"}):
        assert save(srv, add=[{"name": "Direnc", "number": "D1"}, bad])[0] != 200
    assert save(srv, remove=["Value"])[0] != 200 and open(path, encoding="utf-8").read() == before


def test_the_search_form_is_bound_at_top_level():
    """"Ara" bağlanmazsa form sayfayı yeniler (oturum düşer). Bağlama başka bir işleyicinin içinde kalmamalı."""
    import os
    page = open(os.path.join(os.path.dirname(__file__), "..", "ki_supply", "web", "index.html"), encoding="utf-8").read()
    head = page[:page.index('$("#search").onsubmit')]
    block = head[head.index('$("#target").onchange'):]
    assert "\n  await api(\"/api/target\"" in block and block.rstrip().endswith("}); };")
