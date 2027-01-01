"""Onay soruları sayfanın kendi penceresinde: tarayıcının confirm() kutusu "bir daha sorma" ile kapatılırsa her cevap "hayır" olur
ve silme bir daha yapılamazdı."""
import re
from pathlib import Path

from ki_supply import core

PAGE = (Path(core.__file__).parent / "web" / "index.html").read_text(encoding="utf-8")


def test_the_page_never_uses_browser_pop_ups():
    assert not re.findall(r"(?<![\w.])(?:confirm|alert|prompt)\s*\(|window\.(?:confirm|alert|prompt)\b", PAGE)


def test_every_question_is_awaited():
    assert 'id="confirmdlg"' in PAGE
    calls = re.findall(r"(\w+ )?askUser\(", PAGE)
    assert len(calls) >= 7 and all(c in ("await ", "function ") for c in calls), calls
