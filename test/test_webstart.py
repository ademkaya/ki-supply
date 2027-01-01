"""`ki-supply` komutu artık tarayıcı arayüzünü açar; `--window` onu kendi penceresinde açar."""
import sys

from ki_supply import core, gui_args, launch, webapp, webbrowsers


def test_ki_supply_command_opens_the_browser_ui(env, monkeypatch):
    got = {}
    monkeypatch.setattr(webapp, "main", lambda argv=None: got.update(argv=argv))
    monkeypatch.setattr(sys, "argv", ["ki-supply", "--window", "--lang", "en"])
    monkeypatch.setattr(core, "OVERRIDES", {})
    launch.gui_main()
    assert got["argv"] == ["--window", "--lang", "en"] and core.OVERRIDES.get("lang") == "en"


def test_window_flag_is_accepted_and_help_mentions_browser_and_window():
    args, _ = gui_args.parse(["--window"])
    assert args.window is True
    for lang, word in (("tr", "tarayıcı"), ("en", "browser"), ("de", "browser")):
        text = gui_args.parse(["--help", "--lang", lang])[1]
        assert word in text and "--window" in text


def test_part_and_mode_go_to_the_page_as_url_parameters(env, monkeypatch):
    opened = []
    monkeypatch.setattr(webbrowsers, "open_url", opened.append)
    monkeypatch.setattr(webapp.Server, "serve_forever", lambda self: None)
    webapp.main(["--part", "GRM155R60J475ME87", "--mode", "only-mouser"])
    assert "&part=GRM155R60J475ME87" in opened[0] and "&mode=mouser" in opened[0]


def test_the_command_is_a_console_script_not_a_gui_script():
    text = open("pyproject.toml", encoding="utf-8").read()
    scripts = text.split("[project.scripts]")[1].split("[project.urls]")[0]
    assert 'ki-supply = "ki_supply.launch:gui_main"' in scripts
    assert "gui-scripts" not in text and "ki-supply-footprint" not in text      # bağımsız footprint uygulaması kalktı
