"""Web arayüzünde klasörler, dağıtıcı sırası ve ad kaynağı. Geçici klasörler."""
import os

from ki_supply import core, ops

from test_webapp import call, srv  # noqa: F401


def folder(srv, **body):
    return call(srv, "/api/folder", body)


def test_a_new_local_folder_can_be_chosen_and_dropped(srv, env, tmp_path):
    new = tmp_path / "kart"
    new.mkdir()
    status, out = folder(srv, kind="local", folder=str(new), name="kartLib")
    assert status == 200, out
    lib = call(srv, "/api/library")[1]
    assert lib["target"] == "local" and str(new) in lib["library"] and lib["library"].endswith("kartLib.kicad_sym")
    assert folder(srv, kind="drop_local")[0] == 200 and call(srv, "/api/library")[1]["target"] == "default"


def test_default_library_folder_can_be_changed(srv, env, tmp_path):
    new = tmp_path / "ana"
    new.mkdir()
    assert folder(srv, kind="default", folder=f'"{new}"', name="")[0] == 200
    assert str(new) in core.load_config()["library"]


def test_a_missing_or_empty_folder_is_refused(srv, env, tmp_path):
    before = core.load_config()
    assert folder(srv, kind="default", folder=str(tmp_path / "yok"))[0] == 400
    assert folder(srv, kind="local", folder="")[0] == 400
    assert folder(srv, kind="baska", folder=str(tmp_path))[0] == 400
    assert core.load_config() == before and ops.local_slot() is None


def test_footprint_and_model_folders_order_and_name_source(srv, env, tmp_path):
    values = {"pretty_dir": str(tmp_path), "model_dir": str(tmp_path), "name_source": "Custom",
              "dist_order": ["LCSC", "Digikey", "Mouser", "Farnell", "TME"]}
    assert call(srv, "/api/settings", {"values": values})[0] == 200
    cfg = core.load_config()
    assert [cfg[k] for k in values] == list(values.values())
    shown = call(srv, "/api/settings")[1]
    assert shown["values"]["dist_order"] == values["dist_order"] and shown["values"]["name_source"] == "Custom"
    for bad in ({"pretty_dir": str(tmp_path / "yok")}, {"name_source": "Baska"}, {"dist_order": ["LCSC", "LCSC"]}):
        assert call(srv, "/api/settings", {"values": bad})[0] == 400


def test_custom_name_is_used_when_saving(srv, env):
    found = call(srv, "/api/search", {"query": "C25804"})[1]
    status, out = call(srv, "/api/save", {"id": found["id"], "name": "Benim direnç"})
    assert status == 200 and out["symbol_name"] == "Benim direnç"


def test_an_unchanged_missing_folder_does_not_block_other_settings(srv, env, tmp_path):
    cfg = core.load_config()
    cfg["model_dir"] = str(tmp_path / "silinmis")
    core.save_config(cfg)
    status, out = call(srv, "/api/settings", {"values": {"model_dir": cfg["model_dir"], "currency": "EUR"}})
    assert status == 200, out
    assert core.load_config()["currency"] == "EUR"
