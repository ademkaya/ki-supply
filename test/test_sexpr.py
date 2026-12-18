"""parse_sexpr davranışı: kaçışlar, konumlar, bozuk dosya."""
import pytest

from ki_supply import core


def test_atoms_strings_escapes_and_positions():
    text = '(a "x \\"y\\" \\\\ \\n\\t\\q (z)"\n\t(b -1.5 yes) "" c"d")'
    root = core.parse_sexpr(text)
    assert root == ["a", 'x "y" \\ \n\tq (z)', ["b", "-1.5", "yes"], "", "c", "d"]
    assert [isinstance(a, core.QStr) for a in root[:2]] == [False, True]
    assert (root.start, root.end) == (0, len(text) - 1)
    assert text[root[2].start:root[2].end + 1] == "(b -1.5 yes)"


def test_only_the_first_root_is_returned():
    assert core.parse_sexpr("x (a) (b)") == ["a"]


@pytest.mark.parametrize("text", ["(a", "a)", "", "atom", '(a "x)', '(a "x\\'])
def test_broken_files_are_refused(text):
    with pytest.raises(ValueError):
        core.parse_sexpr(text)


def test_the_same_library_text_is_parsed_once(monkeypatch):
    from ki_supply import service
    calls, real = [], core.parse_sexpr
    monkeypatch.setattr(core, "parse_sexpr", lambda t: calls.append(1) or real(t))
    text = '(kicad_symbol_lib (symbol "P" (property "Value" "1")))'
    service._symbols.cache_clear()
    assert service._symbol_props(text, "P")["Value"][2] == "1"
    assert service._find_symbol(text, "P")[0] == "P"
    assert calls == [1]
    service._symbol_props(text.replace('"1"', '"2"'), "P")
    assert calls == [1, 1]
