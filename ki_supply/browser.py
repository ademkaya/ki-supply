# -*- coding: utf-8 -*-
"""Kütüphane gezgini verisi (arayüzsüz, test edilebilir): kütüphanedeki her sembolün ID'si, numaraları, distribütör yuvaları
ve dosya durumu. Arayüz (gui_browser.py) yalnız bu tabloyu gösterir; değişiklikler service işlevleriyle yapılır."""
import os
import re

from . import core, service, state

DISTRIBUTORS = (("mouser", "Mouser"), ("digikey", "Digi-Key"), ("farnell", "Farnell"), ("lcsc", "LCSC"), ("tme", "TME"))
_CANON = {"Mouser": "mouser", "Digikey": "digikey", "Farnell": "farnell", "LCSC": "lcsc", "TME": "tme"}


def _text(props, field):
    node = props.get(field)
    return str(node[2]).strip() if node is not None and len(node) > 2 else ""


def _has_drawing(sym):
    try:
        core.gfx_from_symbol(sym, "")
        return True
    except ValueError:
        return False


def library_rows(cfg, library=None):
    """Kütüphanedeki sembollerin tablosu (dosya sırasıyla, ID'lerle). Her satır:
    id, symbol, reference, value, mpn, footprint, slots ({mouser|digikey|farnell|lcsc: numara}), assets
    ({drawing, footprint, model}: diskte var mı)."""
    path = service.resolve_library(cfg, library)
    text = service._read_library(path)
    syms = core.top_symbols(core.parse_sexpr(text))
    st = state.load()
    ids = {name: i for i, name in state.sync_ids(st, path, [str(s[1]) for s in syms])}
    state.save(st)
    rows = []
    for sym in syms:
        props = core._prop_nodes(sym)
        slots = {k: "" for k, _ in DISTRIBUTORS}
        for sl in [*core.DIST_SLOTS, *core.extra_slots(props)]:
            canon = core.canon_dist(_text(props, sl[0]))
            if canon and _text(props, sl[1]):
                slots[_CANON[canon]] = _text(props, sl[1])
            elif core.is_custom_dist(_text(props, sl[0])) and _text(props, sl[1]):
                slots[_text(props, sl[0])] = _text(props, sl[1])           # kullanıcının kendi dağıtıcısı: anahtar adıdır
        rows.append({"id": ids.get(str(sym[1])), "symbol": str(sym[1]), "reference": _text(props, "Reference"),
                     "value": _text(props, "Value"),
                     "mpn": next((_text(props, f) for f in core.PART_NUMBER_FIELDS if _text(props, f)), ""),
                     "footprint": _text(props, "Footprint"), "slots": slots,
                     "assets": {**service.symbol_assets(cfg, props, _has_drawing(sym)),
                                "image": bool(_part_image(cfg, str(sym[1])))}})
    return {"library": path, "rows": rows}


def _part_image(cfg, symbol):
    from . import ops
    return ops.part_image_path(cfg.get("model_dir"), symbol)


def filter_rows(rows, query):
    """Arama kutusu: sembol adı, değer, üretici no, tüm distribütör numaraları ve footprint içinde, büyük/küçük harf farksız."""
    q = " ".join(str(query or "").lower().split())
    if not q:
        return list(rows)
    out = []
    for r in rows:
        hay = " ".join([r["symbol"], r["value"], r["mpn"], r["footprint"], str(r["id"] or "")] + list(r["slots"].values())).lower()
        if all(w in hay for w in q.split()):
            out.append(r)
    return out


def filled_distributors(row):
    """Dolu yuvası olan distribütörler: [(anahtar, ad), ...] (kaldırma menüsü için)."""
    known = dict(DISTRIBUTORS)
    return [(k, n) for k, n in DISTRIBUTORS if row["slots"].get(k)] + [(k, k) for k in row["slots"] if k not in known and row["slots"][k]]


def asset_flags(row):
    """Ekranda gösterilecek dört işaret: çizim, footprint, 3D model, parça resmi (yerel kopya)."""
    a = row["assets"]
    return "".join("✓" if a.get(k) else "–" for k in ("drawing", "footprint", "model", "image"))


def merge_results(prev, res, only, ask=None, replace_lcsc=False):
    """Bireysel ("Yalnız X") aramalar ekrandaki parçaya BİRİKİR: önceki distribütör verileri silinmez, yalnız aranan
    distribütörün verisi yenilenir. Üretici numarası farklıysa ask(önceki, yeni) -> bool sorulur (Hayır: yeni sonuç tek başına).
    only boşsa (normal arama) ya da önceki sonuç yoksa res aynen döner."""
    if not only or not prev or not any(prev.get(k) for k in ("mouser", "dk", "farnell", "lcsc", "tme")):
        return res
    a, b = core.mpn_key(prev.get("mpn")), core.mpn_key(res.get("mpn"))
    if a and b and a != b and ask is not None and not ask(prev.get("mpn"), res.get("mpn")):
        return res
    out = dict(prev)
    for k in ("mouser", "dk", "farnell", "tme"):
        if res.get(k):
            out[k] = res[k]
    if res.get("lcsc") and (not prev.get("lcsc") or "lcsc" in only or replace_lcsc):    # replace_lcsc: kullanıcı LCSC/EasyEDA verisinin yenilenmesini istedi
        out["lcsc"] = res["lcsc"]
    if res.get("_name_src") and not prev.get("_name_src"):
        out["_name_src"] = res["_name_src"]               # sembol adı kaynağı sabit kalır: önceki varsa o korunur
    old = list(prev.get("notes") or [])
    out["notes"] = old + [n for n in (res.get("notes") or []) if n not in old]
    out["mpn"] = prev.get("mpn") or res.get("mpn")
    if prev.get("_only"):                                # sorgulanan distribütörler birleşir; önceki otomatik (hepsi sorgulanmış) ise hepsi kalır
        out["_only"] = sorted(set(prev["_only"]) | set(res.get("_only") or []))
    if res.get("_files") is not None:
        out["_files"] = res["_files"]                    # son seçimdeki EasyEDA cevabı (kayıtta tekrar sorulmaz)
    return out


# ---------------------------------------------------------------------------
# Kayıt hedefi (ana ekran): varsayılan kütüphane ya da yerel kütüphane
# ---------------------------------------------------------------------------


def short_path(folder):
    """Klasörün son iki parçası (ekranda sığsın diye): C:\\Users\\x\\Desktop\\Projem -> Desktop\\Projem."""
    parts = [p for p in re.split(r"[\\/]+", str(folder or "")) if p]
    return "\\".join(parts[-2:])


def same_folder(a, b):
    """İki klasör yolu aynı mı? '/' ile '\\' farkı ve (Windows'ta) büyük/küçük harf yok sayılır: pencere 'C:/X/Y', durum dosyası
    'C:\\X\\Y' verebilir."""
    def norm(p):
        n = re.sub(r"[\\/]+", "/", str(p or "")).rstrip("/")
        return n.lower() if os.name == "nt" else n
    return norm(a) == norm(b)


def target_items(info, default_name, recents):
    """Hedef listesinin iki satırı (varsayılan ve yerel) ve aktif olanın sırası. info: ops.target_info().
    Her satır {kind, label[, folder, name]}; kind: default | local | new (henüz yerel seçilmemiş)."""
    active = info["kind"] == "yerel"
    last = [info["folder"], info["name"]] if active else (recents[0] if recents else None)
    local = {"kind": "local", "folder": last[0], "name": last[1], "label": f"Yerel: {last[1]} ({short_path(last[0])})"}         if last else {"kind": "new", "label": "Yerel: seç..."}
    return [{"kind": "default", "label": f"Varsayılan: {default_name or '-'}"}, local], 1 if active else 0
