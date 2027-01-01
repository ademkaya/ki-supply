"""Liste kodu saate bağlı değildir: Windows'ta saat art arda iki aramada aynı değeri verebilir."""
import time

from ki_supply import server

from test_server import _call, _fake_search, _json, env  # noqa: F401


def test_two_lists_made_at_the_same_clock_tick_get_different_ids(env, monkeypatch):
    from ki_supply import service
    _fake_search(monkeypatch, [])
    monkeypatch.setattr(service, "search_candidates", lambda cfg, text, offset=0, distributor=None: {
        "source": "LCSC", "items": [{"manufacturer": "TI", "mpn": text.upper() + "-" + str(i), "stock": 1, "description": "x"}
                                    for i in range(1, 4)], "total": 3, "has_more": False})
    monkeypatch.setattr(time, "time", lambda: 1000.0)
    mcp = server.build_server()
    ids = [_json(_call(mcp, "search_part", {"text": "ne555", "selection": "agent", "user_said": "t"}))["list_id"] for _ in range(2)]
    assert ids[0] != ids[1]
