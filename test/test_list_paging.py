import pytest

from ki_supply import cli, core, ops, service


@pytest.fixture
def library(env, monkeypatch):
    monkeypatch.setattr(service, "_part_image", lambda res, order: None)
    for n in range(7):
        res = {"mpn": f"PART{n}", "mouser": None, "dk": {"ManufacturerProductNumber": f"PART{n}", "Manufacturer": {"Name": "M"},
                                                       "ProductVariations": [{"DigiKeyProductNumber": f"DK{n}"}]}, "farnell": None, "lcsc": None, "tme": None, "notes": []}
        service.add_part(env, f"PART{n}", confirm=True, res=res)
    return env


def test_pages_move_with_next_and_previous_and_reset_on_a_new_filter(library):
    first = ops.list_parts(library, limit=3)
    assert [p["symbol"][-5:] for p in first["parts"]] == ["PART0", "PART1", "PART2"] and first["total"] == 7 and first["has_next"] and not first["has_previous"]
    second = ops.list_parts(library, limit=3, page="next")
    assert [p["symbol"][-5:] for p in second["parts"]] == ["PART3", "PART4", "PART5"] and second["has_previous"]
    last = ops.list_parts(library, limit=3, page="next")
    assert [p["symbol"][-5:] for p in last["parts"]] == ["PART6"] and not last["has_next"]
    assert ops.list_parts(library, limit=3, page="next")["offset"] == 6                      # sondan öteye geçmez
    assert [p["symbol"][-5:] for p in ops.list_parts(library, limit=3, page="previous")["parts"]] == ["PART3", "PART4", "PART5"]
    assert ops.list_parts(library, limit=3)["offset"] == 0                                    # page yok: hep ilk sayfa
    ops.list_parts(library, limit=3, page="next")
    assert ops.list_parts(library, "PART", limit=3, page="next")["offset"] == 0               # süzgeç değişti: başa döner
    with pytest.raises(ops.ServiceError):
        ops.list_parts(library, page="sideways")


def test_terminal_menu_walks_the_pages(library, monkeypatch, capsys):
    answers = iter(["s", "ö", ""])
    monkeypatch.setattr(cli.menu, "is_interactive", lambda: True)
    monkeypatch.setattr(cli, "_input", lambda q, info=None: next(answers))
    assert cli.main(["list", "--limit", "3"]) == 0
    out = capsys.readouterr().out
    assert out.count('"mpn": "PART0"') == 2 and "PART3" in out and core
