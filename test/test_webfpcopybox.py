"""Footprint incelemede 'Kopyala / yapıştır' kutusu yok; Ctrl+C / Ctrl+V kısayolları kalır."""
from pathlib import Path

PAGE = (Path(__file__).parent.parent / "ki_supply" / "web" / "index.html").read_text(encoding="utf-8")


def test_the_copy_paste_box_is_gone_but_the_shortcuts_stay():
    assert 'id="fpcopy"' not in PAGE and 'id="fplayer"' not in PAGE and "Seçileni öneriye kopyala" not in PAGE
    assert 'toLowerCase() === "v") { e.preventDefault(); fpCopy(); }' in PAGE
