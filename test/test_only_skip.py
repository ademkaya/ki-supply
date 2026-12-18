import asyncio

import pytest

from ki_supply import server, service

# Sahte değerler: yalnız "ayarlı mı" sorusunu yanıtlar
CFG = dict.fromkeys(("mouser_key", "dk_id", "dk_secret", "farnell_key", "tme_token", "tme_secret"), "x")


def _ok(cfg):
    api = service._api(cfg)
    return [n for n in ("mouser", "dk", "farnell", "lcsc", "tme") if getattr(api, n + "_ok")()]


def test_only_and_skip_decide_who_is_queried():
    assert _ok(service.select_dists(CFG, only="digikey,mouser")) == ["mouser", "dk"]
    assert _ok(service.select_dists(CFG, skip="Mouser lcsc")) == ["dk", "farnell", "tme"]
    assert service.select_dists(CFG) is CFG and CFG["mouser_key"] == "x"
    for bad in ({"only": "x"}, {"only": "lcsc", "skip": "lcsc"}):
        with pytest.raises(service.ServiceError):
            service.select_dists(CFG, **bad)


def test_excluded_data_is_not_written_from_memory():
    cfg = service.select_dists(CFG, skip="mouser")
    assert service.strip_excluded(cfg, {"mouser": {"a": 1}, "dk": {"b": 2}}) is not None
    assert service.strip_excluded(cfg, {"mouser": {"a": 1}, "dk": {"b": 2}})["mouser"] is None


def test_mcp_tools_offer_only_and_skip():
    tools = {t.name: t.input_schema["properties"] for t in asyncio.run(server.build_server().list_tools())}
    for name in ("search_part", "pick_part", "get_part", "add_parts", "add_from_bom", "fill_distributors", "add_from_memory"):
        assert {"only", "skip"} <= set(tools[name]), name
