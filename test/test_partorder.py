"""Bellekteki parçaların sırası saatin inceliğine bağlı değildir (Windows'ta iki kayıt aynı anı gösterebilir)."""
import time

from ki_supply import state


def test_the_last_saved_part_stays_first_even_at_the_same_clock_tick(env, monkeypatch):
    monkeypatch.setattr(time, "time", lambda: 1000.0)
    for mpn in ("A1", "B2", "C3"):
        state.save_part(mpn, {"mpn": mpn})
    assert [p["mpn"] for p in state.staged_parts()] == ["C3", "B2", "A1"]
