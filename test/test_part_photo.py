"""Kayıtlı parça resmi, daha düşük öncelikli bir dağıtıcının resmiyle ezilmez. Geçici klasörler, ağ yok."""
import io

import pytest
from PIL import Image

from ki_supply import core, ops, service, webapp

DK = {"PhotoUrl": "https://x.test/dk.jpg"}
LCSC = {"productImages": ["https://x.test/lcsc.jpg"]}
COLORS = {"dk": (255, 0, 0), "lcsc": (0, 0, 255)}


def picture(color):
    out = io.BytesIO()
    Image.new("RGB", (8, 8), color).save(out, "PNG")
    return out.getvalue()


def saved_color(cfg):
    r, _g, b = Image.open(ops.part_image_path(cfg["model_dir"], "U1")).convert("RGB").getpixel((4, 4))
    return "dk" if r > b else "lcsc"


@pytest.fixture
def cfg(env, tmp_path, monkeypatch):
    down = set()
    monkeypatch.setattr(service, "_image_bytes", lambda url: None if url.split("/")[-1][:-4] in down
                        else picture(COLORS[url.split("/")[-1][:-4]]))
    return dict(env, model_dir=str(tmp_path / "m"), dist_order=["Digikey", "Mouser", "TME", "Farnell", "LCSC"], down=down)


def test_without_a_saved_photo_any_distributor_is_used(cfg):
    service.save_part_docs(cfg, "U1", {"lcsc": LCSC})
    assert saved_color(cfg) == "lcsc"


def test_the_first_distributor_replaces_a_saved_lower_one(cfg):
    service.save_part_docs(cfg, "U1", {"lcsc": LCSC})
    service.save_part_docs(cfg, "U1", {"dk": DK, "lcsc": LCSC})
    assert saved_color(cfg) == "dk"


@pytest.mark.parametrize("why", ["only LCSC was queried", "the first distributor's photo could not be downloaded"])
def test_a_saved_photo_is_not_replaced_by_a_lower_distributor(cfg, why):
    service.save_part_docs(cfg, "U1", {"dk": DK})
    if why.startswith("only"):
        done = service.save_part_docs(cfg, "U1", {"lcsc": LCSC})
    else:
        cfg["down"].add("dk")
        done = service.save_part_docs(cfg, "U1", {"dk": DK, "lcsc": LCSC})
    assert saved_color(cfg) == "dk" and "Kayıtlı parça resmi korundu." in done


def test_the_update_button_replaces_a_saved_lower_photo_with_the_first_distributors(cfg, monkeypatch):
    service.save_part_docs(cfg, "U1", {"lcsc": LCSC})
    monkeypatch.setattr(service, "_search", lambda c, mpn, **k: {"dk": DK, "lcsc": LCSC})
    monkeypatch.setattr(service, "read_symbol", lambda c, name, *a, **k: {"symbol": name})
    monkeypatch.setattr(webapp.webdata, "offers", lambda res, cur: {"LCSC": {"stock": 1, "breaks": [], "status": ""}})
    monkeypatch.setattr(webapp.webdata, "alternatives", lambda api, res, mpn: ([], ""))
    monkeypatch.setattr(core, "info_text", lambda res, cur: "")
    webapp.live(cfg, "X", "U1")
    assert saved_color(cfg) == "dk"
