import asyncio

from conftest import fake_lcsc_result

from ki_supply import core, ops, server, service


def test_adding_writes_the_same_two_files_as_the_app_and_they_can_be_read_back(env, monkeypatch):
    from PIL import Image
    monkeypatch.setattr(service, "_part_image", lambda res, order: Image.new("RGB", (4, 4)))
    res = fake_lcsc_result()
    out = service.add_part(env, res["mpn"], confirm=True, res=res)
    got = ops.get_field(env, out["symbol_name"], info=True)
    assert got["info"].startswith("Son güncelleme:") and got["image_file"].endswith(".jpg")
    assert "Stok ve teknik bilgi kaydedildi." in out["report"]
    blocks = asyncio.run(server.build_server().call_tool("get_field", {"query": out["symbol_name"], "info": True}))
    assert "image" in str(blocks)


def test_missing_picture_does_not_stop_the_add(env, monkeypatch):
    monkeypatch.setattr(service, "_part_image", lambda res, order: None)
    res = fake_lcsc_result()
    out = service.add_part(env, res["mpn"], confirm=True, res=res)
    assert out["written"] and "Parça resmi kaydedilemedi." in out["report"] and core
