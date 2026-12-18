import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_no_api_keys_in_repo():
    files = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True).stdout.split("\n")
    rx = re.compile(r'"(mouser_key|dk_id|dk_secret|farnell_key)"\s*:\s*"[^"]+"')
    for f in files:
        p = ROOT / f
        if f and p.is_file() and p.suffix in {".json", ".py", ".md", ".toml", ".yml"}:
            assert not rx.search(p.read_text(encoding="utf-8", errors="ignore")), f
    assert "ayar.json" not in files


def test_no_python_312_only_fstrings():
    """Python 3.10 (CI matrisinde) f-string ifadesinde ters bölü, aynı tırnak ve yorum kabul etmez; 3.12'de yazılınca gözden kaçar."""
    import io
    import sys
    import tokenize
    from pathlib import Path
    if sys.version_info < (3, 12):
        return                                           # 3.10/3.11'de bu dosyalar zaten içe aktarılamazdı
    bad = []
    root = Path(__file__).resolve().parent.parent
    for path in [*(root / "ki_supply").glob("*.py"), *(root / "test").glob("*.py"), *(root / "tools").glob("*.py"), *(root / "packaging").glob("*.py")]:
        quotes = []
        for t in tokenize.generate_tokens(io.StringIO(path.read_text(encoding="utf-8")).readline):
            name = tokenize.tok_name[t.type]
            if name == "FSTRING_START":
                quotes.append(t.string.lstrip("rbfRBF")[:1])
            elif name == "FSTRING_END":
                quotes.pop()
            elif quotes and name == "STRING" and ("\\" in t.string or t.string.lstrip("rbfRBF")[:1] == quotes[-1]):
                bad.append(f"{path.name}:{t.start[0]}")
            elif quotes and name in ("COMMENT",) or (quotes and name == "OP" and t.string == "\\"):
                bad.append(f"{path.name}:{t.start[0]}")
    assert not bad, bad
