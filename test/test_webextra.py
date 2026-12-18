"""Diğer grubu: sürüm denetimi, BOM'dan kütüphane."""
import time

from ki_supply import ops, service

from test_webapp import call, srv  # noqa: F401


def test_version_check(srv, monkeypatch):
    monkeypatch.setattr(ops, "latest_pypi_version", lambda: "99.0.0")
    assert call(srv, "/api/version", {})[1]["update_available"] is True


def test_library_from_bom_previews_then_writes_and_can_be_cancelled(srv, env, tmp_path, monkeypatch):
    bom = tmp_path / "kart.csv"
    bom.write_text("Part;Manufacturer Part Number\n1;ABC1234\n2;DEF5678\n3;GHI9012\n", encoding="utf-8")
    added = []

    def add(cfg, q, *a, **k):
        time.sleep(0.2)
        added.append(q)
        return {"symbol_name": q, "action": "added"}
    monkeypatch.setattr(service, "add_part", add)
    key = call(srv, "/api/bom/open", {"path": str(bom)})[1]["id"]
    plan = call(srv, "/api/bom/libplan", {"id": key, "mpn": "B", "dk": ""})[1]
    assert plan.get("unique_parts") == 3 and not added, plan
    assert call(srv, "/api/bom/librun", {"id": key, "mpn": "B", "dk": ""})[0] == 200
    call(srv, "/api/bom/libstop", {})
    for _ in range(100):
        out = call(srv, "/api/bom/libstatus", {})[1]
        if not out["running"]:
            break
        time.sleep(0.05)
    assert not out["running"] and len(added) < 3 and out["lines"]
