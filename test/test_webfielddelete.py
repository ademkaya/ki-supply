"""Panelden ✕ ile silinen özel alan Kaydet'te tek yazışta kalkar; standart ve dağıtıcı alanları silinmez."""
from ki_supply import core

from test_webapp import call, srv  # noqa: F401
from test_weblib import lib, make


def props(path):
    return core._prop_nodes(core.top_symbols(core.parse_sexpr(open(path, encoding="utf-8").read()))[0])


def test_a_custom_field_is_removed_with_the_other_changes(srv, env):
    path = make(env)
    lib(srv, op="set_many", name="P1", changes={"Raf": "A3"}, confirm=True)
    assert lib(srv, op="set_many", name="P1", changes={"Raf": None, "Description": "yeni"}, confirm=True)[0] == 200
    now = props(path)
    assert "Raf" not in now and str(now["Description"][2]) == "yeni"


def test_protected_fields_are_not_removed(srv, env):
    path = make(env)
    before = open(path, encoding="utf-8").read()
    for field in ("Value", "Description", "Distributor", "Distributor Number 6"):
        assert lib(srv, op="set_many", name="P1", changes={field: None}, confirm=True)[0] != 200
    assert open(path, encoding="utf-8").read() == before


def test_distributor_rows_say_which_fields_they_are(srv, env):
    path = make(env)
    rows = call(srv, "/api/part?name=P1")[1]["distributors"]
    mouser = next(d for d in rows if d["number"] == "595-X")
    assert mouser["keys"] == ["Distributor", "Distributor Number", "Manufacturer Product Number"] or mouser["keys"][1].startswith("Distributor Number")
    assert lib(srv, op="set_many", name="P1", changes={mouser["keys"][1]: "595-Y"}, confirm=True)[0] == 200
    assert str(props(path)[mouser["keys"][1]][2]) == "595-Y"
