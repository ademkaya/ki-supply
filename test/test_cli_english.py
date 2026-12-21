"""İngilizce çıktıda Türkçe kalan yazılar ve LCSC-only parçanın listede üretici numarası. Geçici klasörler."""
from ki_supply import core, ops, render
from ki_supply.localize import localize


def test_list_shows_the_part_number_even_when_only_a_later_slot_has_it(env):
    open(env["library"], "w", encoding="utf-8").write(
        '(kicad_symbol_lib (version 20231120) (generator "t")\n (symbol "R1"\n'
        '  (property "Manufacturer Product Number" "" (at 0 0 0))\n'
        '  (property "Manufacturer Product Number 3" "0603WAF1002T5E" (at 0 0 0))))\n')
    assert ops.list_parts(core.load_config())["parts"][0]["mpn"] == "0603WAF1002T5E"


def test_the_add_summary_is_translated():
    assert render.label("eklendi", "en") == "added"
    assert render.label("eklendi", "tr") == "eklendi"


def test_the_unknown_lifecycle_note_is_translated():
    note = "Yaşam döngüsü bilinmiyor · Digi-Key ve Mouser bilgi vermedi"
    assert localize({"notes": [note]}, "en") == {"notes": ["Lifecycle unknown · no data from Digi-Key and Mouser"]}
