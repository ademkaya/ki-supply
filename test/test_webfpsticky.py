"""Footprint incelemede Geri al / Kaydet / Önceki / Sonraki / Kapat satırı küçük ekranda da görünür: kaydırırken altta durur."""
import re
from pathlib import Path

PAGE = (Path(__file__).parent.parent / "ki_supply" / "web" / "index.html").read_text(encoding="utf-8")


def test_the_footprint_button_row_sticks_to_the_bottom():
    rule = re.search(r"\.fpmain \.fpbuttons\{([^}]*)\}", PAGE)
    assert rule, "kural yok"
    for part in ("position:sticky", "bottom:0", "flex-wrap:wrap", "background:var(--panel)"):
        assert part in rule.group(1)
