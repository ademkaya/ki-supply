import asyncio
import json

import pytest
from mcp.server.mcpserver.exceptions import ToolError

from ki_supply import ops, server

LIST = {"source": "Digi-Key", "query": "X", "list_id": "abc123", "results": [
    {"n": 1, "manufacturer": "A", "mpn": "X1", "stock": 5}, {"n": 2, "manufacturer": "B", "mpn": "X2", "stock": 0, "status": "Üretimden kalktı"}]}


def _call(mcp, args):
    return asyncio.run(mcp.call_tool("search_part", args))


@pytest.fixture
def fake(monkeypatch):
    calls = []
    monkeypatch.setattr(ops, "search", lambda *a, **k: dict(LIST))
    monkeypatch.setattr(ops, "pick", lambda cfg, n, lcsc=None, list_id=None: calls.append(n) or {"mpn": f"X{n}", "picked": {"n": n}})
    return calls


def test_the_user_chooses_when_several_candidates_come_up(env, fake, monkeypatch):
    monkeypatch.setattr(server, "ask_user", lambda *a: 1)
    out = json.loads(_call(server.build_server(), {"text": "X"}).content[0].text)
    assert fake == [2] and out["picked_by"] == "user" and out["mpn"] == "X2"


def test_closing_the_window_picks_nothing(env, fake, monkeypatch):
    monkeypatch.setattr(server, "ask_user", lambda *a: None)
    with pytest.raises(ToolError):
        _call(server.build_server(), {"text": "X"})
    assert fake == []


def test_no_window_available_returns_the_list_with_a_marker(env, fake, monkeypatch):
    monkeypatch.setattr(server, "ask_user", lambda *a: "yok")
    out = json.loads(_call(server.build_server(), {"text": "X"}).content[0].text)
    assert "needs_user_choice" in out and fake == []


def test_agent_selection_needs_the_users_words_and_skips_the_window(env, fake, monkeypatch):
    monkeypatch.setattr(server, "ask_user", lambda *a: pytest.fail("pencere açılmamalı"))
    with pytest.raises(ToolError):
        _call(server.build_server(), {"text": "X", "selection": "agent"})
    out = json.loads(_call(server.build_server(), {"text": "X", "selection": "agent", "user_said": "sen seç"}).content[0].text)
    assert out["results"] and fake == []
