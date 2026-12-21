"""ki-supply --help: bir insan okuyacak; ne işe yaradığını, nasıl başlatılacağını söyler, en çok kullanılan seçenekler önce gelir."""
import pytest

from ki_supply import gui_args, helptext


def help_text(lang):
    return gui_args.parse(["--help", "--lang", lang], "AYAR")[1]


@pytest.mark.parametrize("lang,intro,start", [("en", "Adds electronic parts to your KiCad library", "To start"),
                                                ("tr", "KiCad kütüphanenize elektronik parça ekler", "Başlatmak için")])
def test_help_explains_what_it_is_and_how_to_start(lang, intro, start):
    text = help_text(lang)
    assert intro in text and start in text
    assert text.index(start) < text.index("--part") < text.index("--library")     # önce başlatma, sonra seçenekler
    from ki_supply import __version__
    assert "AYAR" in text and __version__ in text


@pytest.mark.parametrize("lang", ["en", "tr"])
def test_help_lists_every_working_option_but_not_hidden_ones(lang):
    text = help_text(lang)
    for opt in ("--part", "--lang", "--window", "--library", "--footprint-library", "--models-dir", "--config-dir", "--mode", "--version"):
        assert opt in text, opt
    assert "--bom" not in text and "--column" not in text        # tarayıcı arayüzünde işe yaramayan seçenekler yardımda yok
    assert max(len(line) for line in text.splitlines()) <= 78    # açılan pencerede satırlar bölünmesin


def test_languages_help_points_to_the_template_file():
    for lang in ("tr", "en"):
        text = helptext.pick(helptext.TOPICS["languages"], lang)
        assert "languages/template.json" in text
