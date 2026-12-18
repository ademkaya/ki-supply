"""Web arayüzünde kütüphane işlemleri. Geçici kütüphane; ağ yok."""
import os

from ki_supply import core, service

from test_webapp import call, srv  # noqa: F401

LIB = '''(kicad_symbol_lib (version 20231120) (generator "t")
  (symbol "P1" (property "Reference" "U" (at 0 0 0)) (property "Value" "P1" (at 0 0 0)) (property "Footprint" "" (at 0 0 0))
    (property "Datasheet" "" (at 0 0 0)) (property "Description" "eski" (at 0 0 0))
    (property "Distributor" "Mouser" (at 0 0 0)) (property "Distributor Number" "595-X" (at 0 0 0))
    (property "Manufacturer Product Number" "P1" (at 0 0 0)))
  (symbol "P2" (property "Value" "P2" (at 0 0 0)))
)
'''


def make(env):
    have = {str(c[1]) for c in core._prop_nodes(core.top_symbols(core.parse_sexpr(LIB))[0]).values()}
    rest = "".join(f' (property "{f}" "" (at 0 0 0))' for f in core.FIELD_NAMES if f not in have)
    open(env["library"], "w", encoding="utf-8").write(LIB.replace('(symbol "P1"', '(symbol "P1"' + rest, 1))
    return env["library"]


def names(env):
    return [str(s[1]) for s in core.top_symbols(core.parse_sexpr(open(env["library"], encoding="utf-8").read()))]


def lib(srv, **body):
    return call(srv, "/api/lib", body)


def test_delete_shows_the_plan_first(srv, env):
    make(env)
    assert lib(srv, op="remove", name="P1")[0] == 200 and names(env) == ["P1", "P2"]
    assert lib(srv, op="remove", name="P1", confirm=True)[0] == 200 and names(env) == ["P2"]


def test_field_is_changed_only_when_confirmed(srv, env):
    path = make(env)
    out = lib(srv, op="set", name="P1", field="Description", value="yeni")[1]
    assert out["old"] == "eski" and "yeni" not in open(path, encoding="utf-8").read()
    assert lib(srv, op="set", name="P1", field="Description", value="yeni", confirm=True)[0] == 200
    assert '"yeni"' in open(path, encoding="utf-8").read()


def test_distributor_is_removed_and_check_and_verify_report(srv, env):
    path = make(env)
    assert lib(srv, op="remove_dist", name="P1", distributor="mouser", confirm=True)[0] == 200
    assert "595-X" not in open(path, encoding="utf-8").read()
    assert "checks" in lib(srv, op="verify", name="P1")[1]
    assert lib(srv, op="validate")[1]["symbols"] == 2


def test_add_and_fill_pass_the_target_library_and_confirmation(srv, env, monkeypatch):
    make(env)
    seen = []
    monkeypatch.setattr(service, "add_distributor", lambda cfg, q, d, n=None, library=None, confirm=False:
                        seen.append(("add", q, d, n, library, confirm)) or {"symbol": q})
    monkeypatch.setattr(service, "fill_distributors", lambda cfg, q, library=None, confirm=False:
                        seen.append(("fill", q, library, confirm)) or {"symbol": q})
    lib(srv, op="add_dist", name="P1", distributor="lcsc", number=" ")
    lib(srv, op="fill", name="P2", confirm=True)
    assert seen == [("add", "P1", "lcsc", None, env["library"], False), ("fill", "P2", env["library"], True)]


def test_backup_is_listed_and_restored(srv, env):
    make(env)
    lib(srv, op="remove", name="P1", confirm=True)
    backups = lib(srv, op="backups")[1]["backups"]
    assert backups and backups[0]["symbols"] == 2
    plan = lib(srv, op="restore", backup=backups[0]["file"])[1]
    assert plan["restored"] is False and names(env) == ["P2"]
    assert lib(srv, op="restore", backup=backups[0]["file"], confirm=True)[1]["restored"] and names(env) == ["P1", "P2"]


def test_refuses_unknown_operations_and_foreign_backup_files(srv, env, tmp_path):
    make(env)
    lib(srv, op="remove", name="P2", confirm=True)
    other = tmp_path / "x.kicad_sym"
    other.write_text("x")
    assert lib(srv, op="restore", backup=str(other), confirm=True)[0] == 400
    assert lib(srv, op="format_disk", name="P1")[0] == 400
    assert lib(srv, op="remove", name="P1", confirm="yes")[0] == 200 and "P1" in names(env)
    assert call(srv, "/api/lib", {"op": "remove", "name": "P1", "confirm": True}, token="x")[0] == 403 and "P1" in names(env)


def test_several_fields_are_written_at_once_with_one_backup(srv, env):
    path = make(env)
    changes = {"Description": "yeni", "Reference": "SW", "Not": "özel"}
    out = lib(srv, op="set_many", name="P1", changes=changes)[1]
    assert [c["field"] for c in out["changes"]] == ["Description", "Reference", "Not"] and "yeni" not in open(path, encoding="utf-8").read()
    before = set(os.listdir(os.path.dirname(path)))
    assert lib(srv, op="set_many", name="P1", changes=changes, confirm=True)[1]["written"] is True
    text = open(path, encoding="utf-8").read()
    assert '"yeni"' in text and '"SW"' in text and '"özel"' in text
    assert len([f for f in set(os.listdir(os.path.dirname(path))) - before if f.endswith(".bak")]) == 1
    assert lib(srv, op="set_many", name="P1", changes=changes, confirm=True)[1]["written"] is False
