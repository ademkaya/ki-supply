# -*- coding: utf-8 -*-
"""Çeviri denetimi (geliştirici aracı): kodda yazılı Türkçe arayüz metinlerinden English/Deutsch çevirisi olmayanları ve
çeviri tablosunun sağlığını (çelişkili tekrar, {} sayısı, boş çeviri) bulur.

Sınır: yalnız kodda düz metin ya da f-string olarak yazılmış iletileri görür. Koşullu ifadelerle (a if x else b) parça parça
kurulan ve dışarıdan gelen iletiler görünmez; onlar için tabloya elle bakmak gerekir."""
import ast
import collections
import re
from pathlib import Path

from . import translate as T

TR_LETTERS = re.compile(r"[çğıöşüÇĞİÖŞÜ]")
KEYWORD = re.compile(r"[a-zçğıöşü_ ]{1,14}")
SKIP_ASSIGN = {"README_TEXT", "TEMPLATE_LIB"}            # diske yazılan sabit belgeler: bilerek Türkçe
SKIP_TEXTS = {"Türkçe",                                   # dil adı kendi dilinde yazılır
              "Masaüstü",                                 # Türkçe Windows'ta gerçek klasör adı (yol, arayüz metni değil)
              "üzerine yazıldı"}                          # koşullu ifadenin parçası; tam satırlar tabloda ("3D model: üzerine yazıldı ({})" ...)
SKIP_PREFIXES = ("satır {}",                              # rapor-<ad>.txt dosyasına yazılan satırlar: dosya Türkçe yazılır
                 "IPv4 zorlaması")                        # yalnız hata.log
CHECKED_FILES = ("gui.py", "gui_browser.py", "browser.py", "core.py", "service.py", "ops.py")


def _template(node):
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.JoinedStr):
        return "".join(v.value if isinstance(v, ast.Constant) else "{}" for v in node.values)
    return None


def _strings(path):
    """Dosyadaki (docstring olmayan) metinler: {metin: ilk satır}."""
    tree = ast.parse(Path(path).read_text(encoding="utf-8"))
    skip = set()
    for n in ast.walk(tree):                                  # f-string içindeki parçalar ayrı metin sayılmaz
        if isinstance(n, ast.JoinedStr):
            skip.update(id(v) for v in n.values if isinstance(v, ast.Constant))
    for n in ast.walk(tree):
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Module)) and n.body \
                and isinstance(n.body[0], ast.Expr) and isinstance(getattr(n.body[0], "value", None), ast.Constant):
            skip.add(id(n.body[0].value))
        if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id in SKIP_ASSIGN for t in n.targets):
            skip.update(id(x) for x in ast.walk(n.value))
    out = {}
    for n in ast.walk(tree):
        if isinstance(n, (ast.Constant, ast.JoinedStr)) and id(n) not in skip:
            t = _template(n)
            if t and TR_LETTERS.search(t):
                out.setdefault(t, n.lineno)
    return out


def source_files():
    here = Path(__file__).parent
    return [here / f for f in CHECKED_FILES if (here / f).is_file()]


def find_gaps(files=None, langs=("en", "de")):
    """Çevirisi eksik satırlar: [{"file", "line", "text", "missing": [diller]}]."""
    files = list(files) if files is not None else source_files()
    gaps, seen = [], set()
    for f in files:
        texts = _strings(f)
        singles = [t for t in texts if "\n" not in t]
        for t, line in texts.items():
            for ln in t.split("\n"):
                s = ln.strip()
                if len(s) < 4 or not TR_LETTERS.search(s) or s in SKIP_TEXTS or s.startswith(SKIP_PREFIXES) or s in seen or KEYWORD.fullmatch(s):
                    continue
                miss = [lg for lg in langs if T.tr_to(s, lg) == s]
                if not miss:
                    continue
                if any(s != o and s in o for o in singles):          # başka bir metnin parçası (birleştirme)
                    continue
                seen.add(s)
                gaps.append({"file": Path(f).name, "line": line, "text": s, "missing": miss})
    return sorted(gaps, key=lambda g: (g["file"], g["line"]))


def table_problems():
    """Çeviri tablosunun sağlığı: çelişkili tekrar, {} sayısı uyuşmazlığı, boş çeviri."""
    d = collections.defaultdict(list)
    for src, rows in T.ALL_SOURCES:
        for r in rows:
            d[r[0]].append((src, r))
    conflicts = [k for k, v in d.items() if len({(x[1][1], x[1][2]) for x in v}) > 1]
    rows = T.I18N_ROWS
    return {
        "conflicts": conflicts,
        "empty": [r[0] for r in rows if not str(r[1]).strip() or not str(r[2]).strip()],
        "placeholders": [r[0] for r in rows
                         if not (r[0].count("{}") == r[1].count("{}") == r[2].count("{}"))
                         and not re.search(r"\{\d\}", r[1] + r[2])],      # {0},{1} ile yeniden sıralananlar bilerek
        "rows": len(rows),
    }
