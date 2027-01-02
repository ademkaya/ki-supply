"""Dar pencerede ana sayfanın sütunları küçülür ya da alt alta dizilir; Kaydet ekran dışında kalmaz."""
from pathlib import Path

PAGE = (Path(__file__).parent.parent / "ki_supply" / "web" / "index.html").read_text(encoding="utf-8")


def test_the_columns_can_shrink_and_stack_on_a_narrow_window():
    assert "minmax(420px" not in PAGE                      # sabit alt sınır sağ sütunu ekran dışına itiyordu
    assert "@media (max-width:820px){main{display:flex;flex-direction:column" in PAGE
