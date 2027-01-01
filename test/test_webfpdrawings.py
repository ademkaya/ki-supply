"""İnceleme penceresinde "3D modelden yenile" her zaman işaretsiz gelir: mevcut çizgiler kişi istemeden silinmez."""
from pathlib import Path

from ki_supply import core, webfootprint

PAGE = (Path(core.__file__).parent / "web" / "index.html").read_text(encoding="utf-8")


def test_the_page_opens_every_footprint_with_the_box_unticked():
    assert '$("#fpdrawings").checked = r.drawings' not in PAGE
    assert 'if (fresh) $("#fpdrawings").checked = false;' in PAGE


def test_without_a_choice_the_existing_lines_are_not_redrawn(monkeypatch):
    seen = []
    monkeypatch.setattr(core, "apply_footprint_changes", lambda text, r, density, attr, drawings: seen.append(drawings) or text)
    webfootprint._change("", {"draw_why": ["silkscreen pad'e değiyor"], "geo": {"attr": []}}, {})
    webfootprint._change("", {"draw_why": [], "geo": {"attr": []}}, {"drawings": True})
    assert seen == [False, True]
