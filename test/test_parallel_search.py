"""Parça belli olduktan sonraki distribütör sorguları aynı anda; geç yanıt veren beklenmez (08.12.2026)."""
import time

import pytest

from ki_supply import core


@pytest.fixture(autouse=True)
def fresh():
    core._SLOW_UNTIL.clear()
    yield
    core._SLOW_UNTIL.clear()


class Api:
    def __init__(self, delays=None, errors=None):
        self.delays, self.errors, self.calls = delays or {}, errors or {}, []

    def __getattr__(self, name):
        if name.endswith("_ok"):
            return lambda: True
        raise AttributeError(name)

    def _go(self, key, value):
        self.calls.append(key)
        time.sleep(self.delays.get(key, 0))
        if key in self.errors:
            raise core.ApiError(self.errors[key])
        return value

    def mouser_search(self, q, *a, **k):
        return self._go("mouser", [])

    def dk_keyword(self, q, *a, **k):
        return self._go("dk", [])

    def farnell_search(self, q, *a, **k):
        return self._go("farnell", [])

    def tme_by_mpn(self, q):
        return self._go("tme", None)

    def lcsc_search(self, q, *a, **k):
        return self._go("lcsc", [])


def run(api, jobs=("mouser", "farnell", "tme", "lcsc")):
    res = {"notes": [], "mouser": None, "dk": None, "farnell": None, "lcsc": None, "tme": None}
    calls = {"mouser": api.mouser_search, "farnell": api.farnell_search, "tme": api.tme_by_mpn, "lcsc": api.lcsc_search, "dk": api.dk_keyword}
    core._query_together(api, res, "X1", None, lambda *a: 0, lambda s: None, {k: (lambda k=k: calls[k]("X1")) for k in jobs})
    return res


def test_queries_run_together_not_one_after_another():
    api = Api(delays={k: 0.4 for k in ("mouser", "farnell", "tme", "lcsc")})
    start = time.perf_counter()
    res = run(api)
    assert time.perf_counter() - start < 1.2 and sorted(api.calls) == ["farnell", "lcsc", "mouser", "tme"]
    assert [n.split(":")[0] for n in res["notes"]] == ["Mouser", "Farnell", "TME", "LCSC"]      # sabit sıra


def test_a_slow_distributor_is_skipped_and_not_asked_again_for_a_while(monkeypatch):
    monkeypatch.setattr(core, "SLOW_SECONDS", 0.3)
    api = Api(delays={"farnell": 5, "mouser": 5})                       # yalnız Farnell değil: her distribütör için
    start = time.perf_counter()
    res = run(api)
    assert time.perf_counter() - start < 2 and sum("yanıt vermedi" in n for n in res["notes"]) == 2
    api2 = Api()
    res2 = run(api2)
    assert sorted(api2.calls) == ["lcsc", "tme"] and sum("atlanıyor" in n for n in res2["notes"]) == 2


def test_server_errors_start_the_cooldown_and_do_not_stop_the_search():
    res = run(Api(errors={"farnell": "Farnell HTTP 500: <html>"}))
    assert "farnell" in core._SLOW_UNTIL and res["farnell_error"] and any(n.startswith("TME") for n in res["notes"])


def test_mouser_errors_still_raise():
    with pytest.raises(core.ApiError):
        run(Api(errors={"mouser": "Mouser HTTP 401"}))


def test_a_throttle_wait_does_not_block_other_distributors():
    api = core.Api.__new__(core.Api)
    api._last = {"a": time.time(), "b": 0.0}
    import threading
    t = threading.Thread(target=api._throttle, args=("a", 1.0))
    t.start()
    time.sleep(0.1)
    start = time.perf_counter()
    api._throttle("b", 1.0)
    assert time.perf_counter() - start < 0.3
    t.join()


def test_list_view_opens_with_a_tme_key(env, monkeypatch):
    """Gerileme (08.12.2026): Liste görünümü TME anahtarı varken KeyError: 'tme' veriyordu."""
    tk = pytest.importorskip("tkinter")
    from ki_supply import candidates, gui
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("ekran yok")
    root.withdraw()
    app = gui.App(root)
    app.cfg.update(tme_token="t", tme_secret="s")
    app.api.cfg = app.cfg
    assert "tme" in candidates.available_keys(app.api)
    seen = []
    monkeypatch.setattr(app, "run_on_main", lambda fn, *a: seen.append(a[0].key) and None)
    app.open_last_list()
    for _ in range(50):
        root.update()
        if seen:
            break
        time.sleep(0.02)
    root.destroy()
    assert seen
