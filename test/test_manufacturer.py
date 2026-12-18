"""Her dağıtıcı satırının kendi üretici adı alanı: Manufacturer, Manufacturer 2 ... Şablonda yok; bilgi geldiğinde gizli alan olarak eklenir."""
from ki_supply import core, service
from test_webapp import MOD, call, srv  # noqa: F401

SYM = '''(kicad_symbol_lib (version 20231120) (generator "t")
  (symbol "P" (property "Reference" "U" (at 0 0 0)) (property "Footprint" "" (at 0 0 0))
    (property "Distributor" "Mouser" (at 0 0 0)) (property "Distributor Number" "M1" (at 0 0 0)) (property "Manufacturer Product Number" "X1" (at 0 0 0))
    (property "Manufacturer" "Acme" (at 0 0 0))))
'''


def test_mfr_field_names_follow_the_mpn_field():
    assert core.MFR_FIELDS == ["Manufacturer", "Manufacturer 2", "Manufacturer 3", "Manufacturer 4", "Manufacturer 5"]
    assert core.mfr_field("Manufacturer Product Number 7") == "Manufacturer 7" and core.mfr_field("Value") == ""
    assert core.is_mfr_field("Manufacturer 3") and not core.is_mfr_field("Manufacturer Product Number")


def test_hidden_properties_are_added_or_filled_but_a_filled_one_is_kept():
    out = core.add_hidden_properties(SYM, {"P": {"Manufacturer": "Other", "Manufacturer 2": "Beta", "Manufacturer 3": ""}})
    props = {str(c[1]): str(c[2]) for s in core.top_symbols(core.parse_sexpr(out)) for c in s if core.is_node(c, "property")}
    assert props["Manufacturer"] == "Acme" and props["Manufacturer 2"] == "Beta" and "Manufacturer 3" not in props
    assert "(hide yes)" in out.split('"Manufacturer 2"')[1].split("\n")[0]
    forced = core.add_hidden_properties(SYM, {"P": {"Manufacturer": "Other"}}, replace=True)
    assert '"Manufacturer" "Other"' in forced


def test_build_values_gives_each_slot_its_own_manufacturer():
    res = {"mouser": {"Manufacturer": "Murata", "ManufacturerPartNumber": "GRM1", "MouserPartNumber": "81-GRM1"},
           "lcsc": {"brandNameEn": "Samsung", "productModel": "GRM1", "productCode": "C1"}, "mpn": "GRM1"}
    _name, values, _t = core.build_values(res, ["LCSC", "Mouser"])
    assert values["Distributor"] == "LCSC" and values["Manufacturer"] == "Samsung"          # sıra değişince üretici de yuvasıyla gider
    assert values["Distributor 2"] == "Mouser" and values["Manufacturer 2"] == "Murata"


def test_new_symbol_text_carries_the_manufacturers_as_hidden_fields():
    sym = core.build_symbol_node("P", {"Reference": "U", "Manufacturer": "Murata", "Manufacturer 3": ""}, {"subs": [], })
    names = [str(c[1]) for c in sym if core.is_node(c, "property")]
    assert "Manufacturer" in names and "Manufacturer 3" not in names
    assert names.index("Manufacturer") > names.index("Manufacturer Product Number 5")


import pytest  # noqa: E402
from conftest import fake_lcsc_result  # noqa: E402


@pytest.fixture
def fake(env, monkeypatch):
    monkeypatch.setattr(service, "_search", lambda cfg, mpn, d=None: fake_lcsc_result())
    return env


def _slot(cfg, name=None):
    name = name or next(iter(core.library_symbol_names(cfg["library"])))
    return name, [s for s in service.read_symbol(cfg, name)["distributors"] if s["filled"]]


def test_adding_a_part_stores_its_manufacturer_and_the_table_reads_it(fake):
    service.add_part(fake, "C25804", confirm=True)
    _name, slots = _slot(fake)
    assert slots[0]["distributor"] == "LCSC" and slots[0]["manufacturer"] == "UNI-ROYAL(Uniroyal Elec)"
    assert slots[0]["mfr_key"] == "Manufacturer 3"      # LCSC varsayılan olarak 3. yuvada


def test_fill_empty_manufacturer_of_an_old_library_entry_and_keep_a_filled_one(fake):
    service.add_part(fake, "C25804", confirm=True)
    name, slots = _slot(fake)
    key = slots[0]["mfr_key"]
    service.remove_field(fake, name, key, confirm=True)                      # eski kütüphane: alan hiç yok
    assert _slot(fake, name)[1][0]["manufacturer"] == ""
    out = service.write_res_to_symbol(fake, name, fake_lcsc_result(), None, True)
    assert out["written"] and key in out["fields"]
    assert _slot(fake, name)[1][0]["manufacturer"] == "UNI-ROYAL(Uniroyal Elec)"
    service.update_symbol_field(fake, name, key, "Elle yazıldı", confirm=True)  # kullanıcı değiştirdi: toplu tamamlama dokunmaz
    service.write_res_to_symbol(fake, name, fake_lcsc_result(), None, True)
    assert _slot(fake, name)[1][0]["manufacturer"] == "Elle yazıldı"


def test_removing_a_distributor_row_clears_its_manufacturer(fake):
    service.add_part(fake, "C25804", confirm=True)
    name, _ = _slot(fake)
    service.update_symbol_fields(fake, name, {}, confirm=True, remove=["Distributor 3"])
    assert not _slot(fake, name)[1]
    assert service.read_symbol(fake, name)["distributors"][2]["manufacturer"] == ""


def test_a_hand_added_row_can_carry_a_manufacturer(fake):
    service.add_part(fake, "C25804", confirm=True)
    name, _ = _slot(fake)
    service.update_symbol_fields(fake, name, {}, confirm=True, add=[{"name": "Kendi", "number": "K-1", "mpn": "X", "maker": "Acme"}])
    row = next(s for s in service.read_symbol(fake, name)["distributors"] if s["distributor"] == "Kendi")
    assert row["manufacturer"] == "Acme" and row["mfr_key"] == "Manufacturer 6"
