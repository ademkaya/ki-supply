"""Yeni aranan parçanın muadilleri kendiliğinden alınır ve kayıtla birlikte saklanır."""
import urllib.parse

from ki_supply import webdata

from test_webapp import call, srv  # noqa: F401

ALT = {"source": "Digi-Key", "mpn": "ALT-1", "type": "Direct", "maker": "M", "description": "", "stock": 5, "price": "1", "url": ""}


def fake(monkeypatch):
    calls = []
    monkeypatch.setattr(webdata, "alternatives", lambda api, res, mpn: calls.append(mpn) or ([dict(ALT)], ""))
    return calls


def saved_record(srv, saved):
    part = call(srv, "/api/part?name=" + urllib.parse.quote(saved["symbol_name"]))[1]
    return part.get("record")


def test_alternatives_of_a_search_are_fetched_once_and_saved_with_the_part(srv, env, monkeypatch):
    calls = fake(monkeypatch)
    found = call(srv, "/api/search", {"query": "C25804"})[1]
    status, out = call(srv, "/api/alternatives", {"id": found["id"]})
    assert status == 200 and out["alternatives"] == [ALT] and calls
    saved = call(srv, "/api/save", {"id": found["id"]})[1]
    assert saved_record(srv, saved)["alternatives"][0]["mpn"] == "ALT-1" and len(calls) == 1


def test_saving_before_they_arrive_still_stores_them(srv, env, monkeypatch):
    fake(monkeypatch)
    found = call(srv, "/api/search", {"query": "C25804"})[1]
    saved = call(srv, "/api/save", {"id": found["id"]})[1]
    assert saved_record(srv, saved)["alternatives"][0]["mpn"] == "ALT-1"


def test_unknown_search_id(srv, env):
    assert call(srv, "/api/alternatives", {"id": "yok"})[0] == 404
