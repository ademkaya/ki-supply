"""Toplu güncelleme: eksik alanlar, boş bilgiler ve güncel veri tek işte. Geçici klasörler."""
import copy
import os
import time

import pytest
from conftest import fake_lcsc_result

from ki_supply import core, service, webapp, webdata

from test_webapp import call, srv, use_local  # noqa: F401

OLD = ('(kicad_symbol_lib (version 20231120) (generator "t")\n'
       ' (symbol "R1"\n  (property "Reference" "R" (at 0 0 0))\n  (property "Value" "benim" (at 0 0 0))\n'
       '  (property "Manufacturer Product Number" "0603WAF1002T5E" (at 0 0 0)))\n'
       ' (symbol "NOMPN"\n  (property "Reference" "U" (at 0 0 0))\n  (property "Value" "x" (at 0 0 0))))\n')


def setup(env, monkeypatch, overwrite_value="10k"):
    open(env["library"], "w", encoding="utf-8").write(OLD)
    res = fake_lcsc_result()
    monkeypatch.setattr(service, "_search", lambda cfg, mpn, **k: copy.deepcopy(res))
    monkeypatch.setattr(service, "_part_image", lambda res, order: None)
    monkeypatch.setattr(webapp.webdata, "offers", lambda res, cur: {"LCSC": {"stock": 3, "breaks": [], "status": ""}})
    monkeypatch.setattr(webapp.webdata, "alternatives", lambda api, res, mpn: ([], ""))


def run(srv, **body):
    status, out = call(srv, "/api/update/run", body)
    assert status == 200, out
    for _ in range(200):
        out = call(srv, "/api/update/status", {})[1]
        if not out["running"]:
            return out
        time.sleep(0.05)
    raise AssertionError("bitmedi")


def fields(env, name):
    root = core.parse_sexpr(open(env["library"], encoding="utf-8").read())
    node = next(s for s in core.top_symbols(root) if str(s[1]) == name)
    return {str(c[1]): str(c[2]) for c in node if core.is_node(c, "property")}


def test_the_plan_counts_old_parts_and_writes_nothing(srv, env, monkeypatch):
    setup(env, monkeypatch)
    out = call(srv, "/api/update/plan", {})[1]
    assert (out["symbols"], out["old"], out["no_mpn"]) == (2, 2, 1)
    assert open(env["library"], encoding="utf-8").read() == OLD


def test_missing_fields_and_data_are_completed_and_old_values_kept(srv, env, monkeypatch):
    setup(env, monkeypatch)
    out = run(srv)
    got = fields(env, "R1")
    assert set(core.FIELD_NAMES) <= set(got) and set(core.FIELD_NAMES) <= set(fields(env, "NOMPN"))
    assert got["Value"] == "benim"                                                  # dolu alan korunur
    assert any(got.get(s[1]) for s in core.DIST_SLOTS)                              # boş yuva dolar
    assert webdata.load_record(env["model_dir"], "R1")["offers"]["LCSC"]["stock"] == 3
    assert any(line.startswith("NOMPN: ") for line in out["lines"]) and out["done"] == 2
    first = out["backup"]                                                          # aynı saniyedeki ara yedekler ad sırasını bozar
    assert open(first, encoding="utf-8").read() == OLD                              # başlangıç hâli yedekte


def test_overwrite_replaces_filled_values_only_when_asked(srv, env, monkeypatch):
    setup(env, monkeypatch)
    run(srv, overwrite=True)
    assert fields(env, "R1")["Value"] != "benim"


def test_the_job_waits_until_the_page_has_shown_each_part(srv, env, monkeypatch):
    setup(env, monkeypatch)
    assert call(srv, "/api/update/run", {"follow": True})[0] == 200
    time.sleep(0.3)
    out = call(srv, "/api/update/status", {})[1]
    assert out["done"] == 0 and out["current"] == "R1"        # sayfa eski hâli yüklemeden yazılmaz
    call(srv, "/api/update/next", {})
    time.sleep(0.5)
    out = call(srv, "/api/update/status", {})[1]
    assert out["running"] and out["done"] == 1 and out["last"] == "R1"
    call(srv, "/api/update/next", {})
    time.sleep(0.3)
    call(srv, "/api/update/next", {})
    time.sleep(0.5)
    assert call(srv, "/api/update/status", {})[1]["done"] == 2
    call(srv, "/api/update/next", {})


@pytest.mark.parametrize("default_library", ["kept", "not set"])
def test_update_all_works_on_the_local_library_when_it_is_the_target(srv, env, monkeypatch, tmp_path, default_library):
    setup(env, monkeypatch)
    folder = use_local(env, tmp_path)
    local = call(srv, "/api/library")[1]["library"]
    os.makedirs(os.path.dirname(local), exist_ok=True)
    open(local, "w", encoding="utf-8").write(OLD)
    if default_library == "not set":                     # eski ayar dosyası: varsayılan kütüphane hiç yazılmamış
        core.save_config(dict(core.load_config(), library=""))
    status, out = call(srv, "/api/update/plan", {})
    assert status == 200, out
    assert str(folder) in out["library"] and out["symbols"] == 2
    assert run(srv)["total"] == 2
    assert "Datasheet" in open(local, encoding="utf-8").read()
    assert open(env["library"], encoding="utf-8").read() == OLD          # varsayılana dokunulmadı
