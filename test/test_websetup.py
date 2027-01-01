"""İlk açılış: sembol kütüphanesi ayarlı değilse sayfa bunu pencereyle bildirir ve klasör seçtirir."""
from pathlib import Path

from ki_supply import core

from test_webapp import call, srv  # noqa: F401

PAGE = (Path(__file__).parent.parent / "ki_supply" / "web" / "index.html").read_text(encoding="utf-8")


def test_library_reply_says_when_no_library_is_set(srv, env, tmp_path):
    assert call(srv, "/api/library")[1]["unset"] is False
    cfg = core.load_config()
    cfg.update(library="", pretty_dir="", model_dir="")
    core.save_config(cfg)
    assert call(srv, "/api/library")[1]["unset"] is True
    assert call(srv, "/api/folder", {"kind": "default", "folder": str(tmp_path), "name": ""})[0] == 200
    assert call(srv, "/api/library")[1]["unset"] is False


def test_the_setup_window_starts_browsing_at_the_home_folder(srv, env):
    import os
    assert call(srv, "/api/library")[1]["home"] == os.path.expanduser("~")
    assert "folders({path: homeFolder}" in PAGE


def test_page_opens_a_setup_window_for_an_unset_library():
    assert '<dialog id="setup">' in PAGE and "lib.unset" in PAGE


def test_saving_settings_also_applies_the_typed_project_folder():
    submit = PAGE[PAGE.index('$("#prefform").onsubmit'):PAGE.index("let bom = null")]
    assert "localChange" in submit
