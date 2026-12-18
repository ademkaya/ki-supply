import asyncio

import pytest

from ki_supply import server, service


def _res(**kw):
    return dict({"dk": None, "mouser": None, "farnell": None, "lcsc": None, "tme": None, "notes": []}, **kw)


DK = {"ManufacturerProductNumber": "MAX485CPA", "Manufacturer": {"Name": "Analog Devices Inc./Maxim Integrated"}}


def test_plus_variant_is_not_written_other_maker_is_written_with_a_warning():
    res = service.drop_other_parts({}, _res(dk=DK, mouser={"ManufacturerPartNumber": "MAX485CPA+", "Manufacturer": "Analog Devices"},
                                            lcsc={"productModel": "MAX485CPA", "brandNameEn": "HGSEMI", "productCode": "C1"}), "MAX485CPA")
    assert res["dk"] and not res["mouser"] and res["lcsc"]
    assert [p["reason"] for p in res["_pending"]] == ["üretici numarası farklı"]
    assert any(n.startswith("UYARI, üretici farklı: LCSC kaydı HGSEMI") for n in res["notes"])


def test_a_given_lcsc_code_is_not_an_approval():
    clone = {"productModel": "MAX485CPA+", "brandNameEn": "MAXIM", "productCode": "C77792"}
    res = service.drop_other_parts({"_lcsc": "C77792"}, _res(dk=DK, lcsc=clone), "MAX485CPA")
    assert not res["lcsc"] and res["_pending"][0]["distributor"] == "LCSC"
    assert service.lcsc_other_part({}, {"dk": DK, "lcsc": clone}) == "üretici numarası farklı"


def test_candidate_error_marks_other_numbers_and_offers_skipping():
    text = str(service.ChoiceNeeded([{"lcsc": "C1", "manufacturer": "M", "mpn": "AB+"}, {"lcsc": "C2", "manufacturer": "N", "mpn": "AB"}], "AB"))
    assert "(M AB+) [numara farklı]" in text and "(N AB)." in text and "skip=lcsc" in text


@pytest.mark.parametrize("a,b", [("Texas Instruments", "TI"), ("STMicroelectronics", "ST"), ("onsemi", "ON Semiconductor"),
                                 ("Analog Devices Inc./Maxim Integrated", "Maxim"), ("Microchip Technology", "Atmel"),
                                 ("TDK InvenSense", "InvenSense")])
def test_same_company_under_different_names(a, b):
    assert service.same_maker(a, b)


def test_different_companies():
    for a, b in (("STMicroelectronics", "HGSEMI"), ("Diotec Semiconductor", "onsemi"), ("Texas Instruments", "UMW")):
        assert not service.same_maker(a, b), (a, b)


def test_default_server_offers_18_tools_and_all_offers_everything():
    assert {t.name for t in asyncio.run(server.build_server(core_only=True).list_tools())} == set(server.CORE_TOOLS)
    assert len(server.CORE_TOOLS) == 18 and len(asyncio.run(server.build_server().list_tools())) > 18


def test_model_download_needs_a_second_yes_when_the_setting_is_off(env):
    assert server.model_needs_approval(True, False) and not server.model_needs_approval(True, True)
    with pytest.raises(service.ServiceError):
        server.run_cli("add_model 1")
