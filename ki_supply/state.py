# -*- coding: utf-8 -*-
"""Terminalin durum dosyası (durum.json, ayar klasöründe): etkin proje klasörü, kütüphane başına parça numaraları (ID)
ve son arama listesi. KiCad dosyalarına hiçbir şey yazılmaz; ID'ler yalnızca kullanıcıya gösterilen etikettir."""
import json
import os

from . import core


def path():
    return os.path.join(core.APP_DIR, "durum.json")


def load():
    try:
        with open(path(), encoding="utf-8") as f:
            st = json.load(f)
        return st if isinstance(st, dict) else {}
    except (OSError, ValueError):
        return {}


def save(st):
    """Geçici dosyaya yazıp yerine koyar (yarıda kesilirse eski dosya bozulmaz)."""
    os.makedirs(core.APP_DIR, exist_ok=True)
    tmp = path() + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        json.dump(st, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path())


def _same_folder(a, b):
    return os.path.normcase(os.path.abspath(str(a))) == os.path.normcase(os.path.abspath(str(b)))


def _lib_key(lib_path):
    return os.path.normcase(os.path.abspath(lib_path))


def sync_ids(st, lib_path, names, reserved=()):
    """Kütüphanedeki sembol adlarıyla ID tablosunu eşler. Dosyada olan sembol kendi ID'sini korur, olmayanın ID'si boşalır,
    ID'si olmayan sembole en küçük boş ID verilir. reserved: bu komutta yeniden verilmeyecek (az önce boşalan) ID'ler.
    Dönüş: [(id, ad)] ID sırasıyla."""
    table = st.setdefault("libs", {}).setdefault(_lib_key(lib_path), {"ids": {}})
    ids = table["ids"]
    present = set(names)
    for k in [k for k, v in ids.items() if v not in present]:
        del ids[k]
    have = set(ids.values())
    used = {int(k) for k in ids} | {int(r) for r in reserved}
    nxt = 1
    for n in names:
        if n in have:
            continue
        while nxt in used:
            nxt += 1
        ids[str(nxt)] = n
        used.add(nxt)
        have.add(n)
    return sorted(((int(k), v) for k, v in ids.items()))


def drop_ids(st, lib_path, ids):
    table = st.setdefault("libs", {}).setdefault(_lib_key(lib_path), {"ids": {}})
    for i in ids:
        table["ids"].pop(str(i), None)


def resolve_ref(rows, ref):
    """ID ya da #ID verildiyse sembol adı, yoksa None. rows = sync_ids çıktısı."""
    r = (ref or "").strip().lstrip("#")
    if r.isdigit():
        for i, name in rows:
            if i == int(r):
                return name
    return None


def ordered_names(lib_path):
    """Kütüphanedeki üst düzey sembol adları, dosyadaki sırayla (dosya yoksa boş liste)."""
    if not lib_path or not os.path.exists(lib_path):
        return []
    with open(lib_path, encoding="utf-8") as f:
        return [str(s[1]) for s in core.top_symbols(core.parse_sexpr(f.read()))]


PART_MAX_AGE = 1800          # sn: son aranan parçanın sonucu bu süre içinde add için yeniden aranmadan kullanılır


def _part_path():
    return os.path.join(core.APP_DIR, "son_parca.json")


STAGED_LIMIT = 20             # bellekte tutulan aranmış parça sayısı (add yalnız bunları ekler)


def _load_parts():
    """Bellekteki aranmış parçalar: {norm(mpn): {"mpn", "time", "res"}}. Eski tek kayıtlı biçim de okunur."""
    try:
        with open(_part_path(), encoding="utf-8") as f:
            d = json.load(f)
    except (OSError, ValueError, TypeError):
        return {}
    if isinstance(d, dict) and isinstance(d.get("parts"), dict):
        return d["parts"]
    if isinstance(d, dict) and d.get("mpn"):
        return {core.norm(d["mpn"]): d}
    return {}


def save_part(mpn, res):
    """Aranan/seçilen parçanın arama sonucunu belleğe alır (add bunu ekler, yeniden aramaz); en yeni STAGED_LIMIT parça tutulur."""
    import time
    os.makedirs(core.APP_DIR, exist_ok=True)
    parts = _load_parts()
    newest = max((float(d.get("time", 0) or 0) for d in parts.values() if isinstance(d, dict)), default=0.0)
    now = max(time.time(), newest + 1e-6)      # Windows'ta art arda iki kayıt aynı saati okuyabilir; sıra bozulmasın
    parts[core.norm(mpn)] = {"mpn": mpn, "time": now, "res": res}
    keep = sorted(parts, key=lambda k: float(parts[k].get("time", 0)), reverse=True)[:STAGED_LIMIT]
    tmp = _part_path() + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        json.dump({"parts": {k: parts[k] for k in keep}}, f, ensure_ascii=False, default=str)
    os.replace(tmp, _part_path())


def staged_parts():
    """Bellekteki aranmış parçalar, en yenisi başta: [{"mpn", "time", "found_in"}]."""
    out = []
    for d in _load_parts().values():
        if isinstance(d, dict) and d.get("mpn"):
            res = d.get("res") if isinstance(d.get("res"), dict) else {}
            found = [n for k, n in (("dk", "Digi-Key"), ("mouser", "Mouser"), ("farnell", "Farnell"), ("lcsc", "LCSC")) if res.get(k)]
            out.append({"mpn": d["mpn"], "time": float(d.get("time", 0) or 0), "found_in": found})
    return sorted(out, key=lambda x: -x["time"])


def drop_part(mpn):
    """Parçayı bellekten çıkarır (kütüphaneye eklendikten sonra); son gösterilen parça buysa o da bırakılır."""
    parts = _load_parts()
    if parts.pop(core.norm(mpn), None) is not None:
        os.makedirs(core.APP_DIR, exist_ok=True)
        tmp = _part_path() + ".tmp"
        with open(tmp, "w", encoding="utf-8", newline="\n") as f:
            json.dump({"parts": parts}, f, ensure_ascii=False, default=str)
        os.replace(tmp, _part_path())
    st = load()
    if core.norm((st.get("last_part") or {}).get("mpn")) == core.norm(mpn):
        st.pop("last_part", None)
        save(st)


def load_part(mpn, max_age=PART_MAX_AGE):
    """mpn için bellekteki arama sonucu (max_age=None: yaşına bakılmaz), yoksa None."""
    import time
    d = _load_parts().get(core.norm(mpn))
    if not isinstance(d, dict):
        return None
    try:
        if max_age is not None and time.time() - float(d.get("time", 0)) > max_age:
            return None
    except (TypeError, ValueError):
        return None
    res = d.get("res")
    return res if isinstance(res, dict) else None
