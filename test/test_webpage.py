"""Sayfada aynı kimlik ya da aynı olay iki kez tanımlanmaz (sonraki öncekini sessizce ezer)."""
import collections
import os
import re

PAGE = os.path.join(os.path.dirname(__file__), "..", "ki_supply", "web", "index.html")


def test_no_element_id_or_handler_is_defined_twice():
    html = open(PAGE, encoding="utf-8").read()
    for pattern in (r' id="([a-z]+)"', r'(?m)^(\$\("#[a-z]+"\)\.on[a-z]+) ='):
        assert [x for x, n in collections.Counter(re.findall(pattern, html)).items() if n > 1] == []
