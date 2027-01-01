"""BOM penceresinin altındaki bağlantı, beklenen BOM biçimini seçili dilde anlatan sayfayı açar."""
import urllib.request
from pathlib import Path

import pytest

from ki_supply import core, webbom

from test_webapp import srv  # noqa: F401

WEB = Path(core.__file__).parent / "web"


def test_the_bom_window_links_to_the_help_page_in_a_new_tab():
    page = (WEB / "index.html").read_text(encoding="utf-8")
    dialog = page[page.index('<dialog id="bom">'):page.index('<dialog id="opdlg">')]
    assert 'href="/bom-help" target="_blank"' in dialog


@pytest.mark.parametrize("lang,title", [("tr", "BOM dosyası nasıl olmalı"), ("en", "What the BOM file should look like"),
                                        ("de", "So sollte die BOM-Datei aussehen"), ("es", "What the BOM file should look like")])
def test_the_page_is_served_in_the_selected_language(srv, env, lang, title):
    cfg = core.load_config()
    cfg["lang"] = lang
    core.save_config(cfg)
    port = srv.server_address[1]
    with urllib.request.urlopen(f"http://127.0.0.1:{port}/bom-help") as r:
        assert r.headers["Content-Type"].startswith("text/html") and title in r.read().decode("utf-8")


def test_the_example_in_the_page_is_read_as_described(tmp_path):
    for lang in ("tr", "en", "de"):
        text = (WEB / f"bom-help.{lang}.html").read_text(encoding="utf-8")
        example = text[text.index('<pre id="example">') + len('<pre id="example">'):text.index("</pre>")].strip()
        f = tmp_path / f"{lang}.csv"
        f.write_text(example + "\n", encoding="utf-8")
        rows = webbom._read(f, 20)
        assert webbom.guess_columns(rows, {}) == ("C", "D"), lang
        assert len(core.bom_part_rows(core.BomTable(str(f)), 3, 4, True)) == 3, lang
