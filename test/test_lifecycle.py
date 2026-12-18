from ki_supply import core

DK = {"ProductStatus": {"Status": "Obsolete"}, "DateLastBuyChance": "2018-06-22T00:00:00"}


def test_worst_state_wins_with_date_and_replacement():
    life = core.part_lifecycle({"dk": DK, "mouser": {"LifecycleStatus": "Obsolete", "SuggestedReplacement": "863-X"}})
    assert life == {"state": "obsolete", "sources": ["Digi-Key", "Mouser"], "last_buy": "22.06.2018", "replacement": "863-X"}
    assert core.lifecycle_text(life) == "Üretimden kalktı · Digi-Key, Mouser · son sipariş 22.06.2018 · muadil (Mouser): 863-X"


def test_active_is_silent_even_with_suggested_replacement():
    life = core.part_lifecycle({"dk": {"ProductStatus": {"Status": "Active"}}, "mouser": {"SuggestedReplacement": "Y"}})
    assert life["state"] == "active" and not life["replacement"] and core.lifecycle_text(life) == ""


def test_nrnd_unknown_and_nothing_found():
    assert core.part_lifecycle({"dk": {"ProductStatus": {"Status": "Not For New Designs"}}})["state"] == "nrnd"
    assert core.part_lifecycle({"mouser": {"LifecycleStatus": None}, "lcsc": {"productCycle": "normal"}})["state"] == "unknown"
    assert core.part_lifecycle({"dk": None}) is None


def test_scan_blocks_from_before_are_recognised():
    class T:
        heads = [n for _k, n in core.BOM_OUT_V7]

        def last_used_col(self):
            return len(self.heads)

        def get(self, _r, c):
            return self.heads[c - 1]
    cols = core._find_result_cols(T())
    assert cols["dk_no"] == 1 and "durum" not in cols


def test_main_screen_banner_follows_the_part(env):
    import pytest
    tk = pytest.importorskip("tkinter")
    from ki_supply import gui
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("ekran yok")
    root.withdraw()
    app = gui.App(root)
    app.show_lifecycle(core.part_lifecycle({"dk": DK}))
    assert app.life_label.winfo_manager() == "pack" and "22.06.2018" in app.life_label.cget("text")
    app.clear()
    assert not app.life_label.winfo_manager() and app._life is None
    root.destroy()


def test_terminal_and_mcp_lists_show_the_status():
    from ki_supply import ops, render
    assert core.candidate_info("Mouser", {"LifecycleStatus": "Obsolete"})["life"] == "obsolete"
    last = {"source": "Digi-Key", "query": "X", "total": 2,
            "items": [{"manufacturer": "M", "mpn": "A", "stock": 0, "status": "Üretimden kalktı"}, {"manufacturer": "M", "mpn": "B", "stock": 5}]}
    o = ops._list_view(last, False)
    assert o["results"][0]["status"] == "Üretimden kalktı" and "status" not in o["results"][1]
    text = render.r_search(o, "tr")
    assert "Durum" in text and "Üretimden kalktı" in text
