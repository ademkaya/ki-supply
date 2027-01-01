# -*- coding: utf-8 -*-
"""Kullanıcı işlevleri. Terminal (ki-supply-cli) ve MCP sunucusu AYNI işlevleri çağırır; cli.py ve server.py yalnız
bağımsız değişkenleri alıp çıktıyı biçimler (menü, renk, gösterge, soru gibi ekran işleri CLI'da kalır).
Her işlev `cfg` ile başlar (MCP korumasının uyumu için) ve düz bir sözlük döndürür. Yazan işlevler onay istemez;
`dry_run=True` yalnız önizler."""
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import time
from pathlib import Path

from . import __version__, core, service, state
from .service import ServiceError

SECRET_KEYS = ("mouser_key", "dk_id", "dk_secret", "farnell_key", "tme_token", "tme_secret")
NO_LIBRARY_HINT = ("Kütüphane klasörü seçilmemiş. Önce kalıcı bir varsayılan belirleyin: "
                   "ki-supply-cli libraries > DEFAULT > d (ya da yerel: libraries > LOCAL > d; geçiş için: libraries > e).")
MISMATCH_POLICIES = ("skip", "add")
MODEL_HINT = ("Sembol çizimi, footprint ve 3D indirilmedi (LCSC sorgulanmadı). İndirmek için: "
              "add_model ID (MCP: fetch_files).")
MODEL_HINT_OFF = ("Sembol çizimi, footprint ve 3D indirilmedi (model istenmedi). İndirmek için: "
                  "add_model ID (MCP: fetch_files).")


def lenient(fn):
    """Kütüphane klasörü seçili olmasa da (ya da bozuksa) çalışır: ayar, tanı, klasör seçme işlevleri."""
    fn.lenient = True
    return fn


def cfg_for_project(cfg, project_dir):
    """Açıkça verilen proje klasörünün (add_parts'ın project_dir ile yazdığı, örn. Desktop/Projem) kütüphanesini kullanan ayar. Etkin yerel/varsayılan
    kütüphane ayarını değiştirmez; yalnız bu çağrı için geçerlidir."""
    cfg2, _info = service._apply_project(cfg, project_dir, None, None, create=False)
    return cfg2


def needs_library(fn):
    """Bir sembol kütüphanesi gerektirir; yoksa yazmadan uyarır."""
    fn.needs_library = True
    return fn


def effective_cfg(need_library=False, strict=True):
    """Ayar + kullanılacak kütüphane klasörü. Sıra: yerel klasör (set-local-library-path), varsayılan klasör
    (set-default-library-path), ayardaki library. Açıkça verilen library/project_dir işlevin kendisinde işlenir."""
    cfg = core.load_config()
    st = state.load()
    local = st.get("active_project")
    default = (cfg.get("default_project") or "").strip()
    if local:
        folder, kind, name = local, "yerel", st.get("active_project_name")
    elif default:
        folder, kind, name = default, "varsayılan", Path(cfg.get("library") or "").stem or None
    else:
        folder = kind = name = ""
    if folder and not (kind == "varsayılan" and (cfg.get("library") or "").strip()):    # varsayılan: kayıtlı yollar, 3D tam yol
        try:
            cfg, _ = service._apply_project(cfg, folder, None, None, create=False, name=name or None,
                                            trusted=bool(local and st.get("active_project_trusted")))
        except ServiceError as e:
            if strict:
                raise ServiceError(f"Seçili {kind} kütüphane klasörü kullanılamıyor ({e}). "
                                   "libraries > d ya da libraries > DEFAULT > e ile düzeltin.")
    elif need_library and not (cfg.get("library") or "").strip():
        raise ServiceError(NO_LIBRARY_HINT)
    return cfg


def target_info(cfg):
    """Kayıt hedefi (arayüz): yerel klasör seçiliyse (set-local-library-path) onun yolları, değilse verilen ayar (varsayılan).
    Dönüş: {"kind": "yerel"|"varsayılan", "name", "folder", "cfg": etkin ayar, "error": ""}. `cfg` kopyadır; verilen ayara dokunulmaz."""
    st = state.load()
    local = st.get("active_project")
    if not local:
        return {"kind": "varsayılan", "name": Path(cfg.get("library") or "").stem, "folder": "", "cfg": cfg, "error": ""}
    name = st.get("active_project_name") or ""
    if not Path(local).is_dir():
        return {"kind": "yerel", "name": name or Path(local).name, "folder": local, "cfg": cfg,
                "error": f"Yerel kütüphane klasörü bulunamadı: {local}"}
    try:
        cfg2, _ = service._apply_project(dict(cfg), local, None, None, create=False, name=name or None,
                                         trusted=bool(st.get("active_project_trusted")))
        return {"kind": "yerel", "name": Path(cfg2["library"]).stem, "folder": local, "cfg": cfg2, "error": ""}
    except ServiceError as e:
        return {"kind": "yerel", "name": name or Path(local).name, "folder": local, "cfg": cfg, "error": str(e)}


# ---------------------------------------------------------------------------
# ID'ler ve sembol işlemleri
# ---------------------------------------------------------------------------
def _rows(cfg, library, st):
    path = service.resolve_library(cfg, library)
    return path, state.sync_ids(st, path, state.ordered_names(path))


def resolve_ref(cfg, library, ref):
    """ID (3 ya da #3) verildiyse sembol adını, değilse verilen metni döndürür."""
    st = state.load()
    path, rows = _rows(cfg, library, st)
    name = state.resolve_ref(rows, ref)
    r = str(ref or "").strip()
    if name is None and r.startswith("#") and r.lstrip("#").isdigit():
        raise ServiceError(f"{ref} numaralı ID yok; list ile görünenlerden birini ver.")
    state.save(st)
    return name or ref


LIST_PAGE, LIST_PAGE_MAX = 50, 200


@needs_library
def list_parts(cfg, library=None, filter_text=None, limit=None, offset=None, page=None):
    """Parçalar: ID, sembol adı, üretici numarası (MPN) ve dolu distribütör yuvaları. filter_text: ad, MPN ya da herhangi bir alanda geçen sözcük.
    Sayfalı: limit (varsayılan LIST_PAGE, en çok LIST_PAGE_MAX), offset ya da page ('first', 'next', 'previous': son sayfanın yeri durum
    dosyasında tutulur; kütüphane ya da süzgeç değişince başa döner). page ve offset yoksa hep ilk sayfa."""
    st = state.load()
    path, rows = _rows(cfg, library, st)
    state.save(st)
    info = {}
    if os.path.exists(path):
        for sym in core.top_symbols(core.parse_sexpr(service._read_library(path))):
            props = {str(c[1]): str(c[2]) for c in sym if core.is_node(c, "property") and len(c) > 2}
            dists = [props.get(sl[0], "") for sl in core.DIST_SLOTS if props.get(sl[1], "").strip() or props.get(sl[2], "").strip()]
            mpn = next((props[f].strip() for f in core.PART_NUMBER_FIELDS if props.get(f, "").strip()), "")
            info[str(sym[1])] = (mpn, [d for d in dists if d], props)
    q = str(filter_text or "").strip().lower()
    matched = []
    for i, n in rows:
        mpn, dists, props = info.get(n, ("", [], {}))
        if q and q not in n.lower() and not any(q in str(v).lower() for v in props.values()):
            continue
        matched.append((i, n, mpn, dists, props))
    try:
        size = max(1, min(int(limit or LIST_PAGE), LIST_PAGE_MAX))
    except (TypeError, ValueError):
        raise ServiceError("limit bir sayı olmalı.")
    page = str(page or "").strip().lower()
    if page and page not in ("first", "next", "previous"):
        raise ServiceError("page: first, next ya da previous olmalı.")
    st = state.load()
    here = st.get("list_page") if isinstance(st.get("list_page"), dict) else {}
    if not (here.get("library") == path and here.get("filter") == q):
        here = {"offset": 0}                                            # başka kütüphane ya da süzgeç: başa dön
    if offset is not None:
        start = int(offset)
    elif page == "next":
        start = here.get("offset", 0) + size
    elif page == "previous":
        start = here.get("offset", 0) - size
    else:
        start = 0
    start = max(0, min(start, max(0, len(matched) - 1) // size * size if matched else 0))
    st["list_page"] = {"library": path, "filter": q, "offset": start}
    state.save(st)
    parts = []
    for i, n, mpn, dists, props in matched[start:start + size]:
        saved = load_part_info((cfg.get("model_dir") or "").strip(), n) or ""        # durum, kayıtlı bilgi dosyasından
        life = next((x for x in saved.splitlines() if x.startswith((core.LIFE_LABELS["obsolete"], core.LIFE_LABELS["nrnd"]))), "")
        parts.append({"id": i, "symbol": n, "mpn": mpn, "distributors": dists,
                      **({"status": life.split(" · ")[0]} if life else {}), **({} if saved else {"status_unknown": True})})
    o = {"library": path, "count": len(parts), "total": len(matched), "offset": start, "limit": size, "parts": parts,
         "has_next": start + size < len(matched), "has_previous": start > 0}
    if o["has_next"]:
        o["next"] = f"{len(matched) - start - size} parça daha var: list_parts(page=\"next\")."
    if q:
        o["filter"] = filter_text
        o["of_all"] = len(rows)
    return o


_IMG_EXTS = (".jpg", ".png", ".webp")


def part_image_path(model_dir, symbol):
    """Parçanın yerel resim kopyasının yolu: <model klasörü>/<sembol>.jpg (.3dshapes klasöründe 3D dosyalarının yanında).
    Dosya yoksa None. model_dir boşsa None."""
    d = (model_dir or "").strip()
    if not d or not symbol:
        return None
    base = re.sub(r'[\\/:*?"<>|]', "_", str(symbol)).strip()
    for ext in _IMG_EXTS:
        p = os.path.join(d, base + ext)
        if os.path.isfile(p):
            return p
    return None


def save_part_image(model_dir, symbol, image):
    """Parça resmini (PIL.Image) <model klasörü>/<sembol>.jpg olarak yazar; yazılan yolu döndürür (yazılamazsa None).
    Var olan kopya ezilir. Resim her zaman JPEG'dir (saydam alan beyaza döner)."""
    d = (model_dir or "").strip()
    if not d or not symbol or image is None:
        return None
    base = re.sub(r'[\\/:*?"<>|]', "_", str(symbol)).strip()
    try:
        os.makedirs(d, exist_ok=True)
        im = image
        if im.mode in ("RGBA", "LA", "P"):
            from PIL import Image
            im = im.convert("RGBA")
            bg = Image.new("RGB", im.size, (255, 255, 255))
            bg.paste(im, mask=im.split()[-1])
            im = bg
        elif im.mode != "RGB":
            im = im.convert("RGB")
        path = os.path.join(d, base + ".jpg")
        im.save(path, "JPEG", quality=90)
        return path
    except (OSError, ValueError, ImportError):
        return None


INFO_STAMP = "Son güncelleme:"


def _part_file(model_dir, symbol, ext):
    d = (model_dir or "").strip()
    if not d or not symbol:
        return None
    return os.path.join(d, re.sub(r'[\\/:*?"<>|]', "_", str(symbol)).strip() + ext)


def save_part_info(model_dir, symbol, text, now=None):
    """'Stok ve teknik bilgi' metnini parçaya özel <model klasörü>/<sembol>.txt olarak yazar (resim kopyasının yanında). Metin zaten
    'Son güncelleme: ...' ile başlıyorsa (kayıttan yüklenmiş, yeniden aranmamış) tarih KORUNUR; yoksa şimdiki tarih eklenir.
    Yazılan yolu döndürür; boş metin ya da yazılamıyorsa None."""
    p = _part_file(model_dir, symbol, ".txt")
    text = (text or "").strip()
    if not p or not text:
        return None
    if not text.startswith(INFO_STAMP):
        import datetime
        stamp = (now or datetime.datetime.now()).strftime("%Y-%m-%d %H:%M")
        text = f"{INFO_STAMP} {stamp}\n\n{text}"
    try:
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8", newline="\n") as f:
            f.write(text + "\n")
        return p
    except OSError:
        return None


def load_part_info(model_dir, symbol):
    """Kayıtlı bilgi metnini döndürür (yoksa None)."""
    p = _part_file(model_dir, symbol, ".txt")
    if not p or not os.path.isfile(p):
        return None
    try:
        with open(p, encoding="utf-8") as f:
            return f.read().strip() or None
    except OSError:
        return None


def model_files(cfg, symbol, footprint_ref, library_path=None):
    """Sembol çizimi (26), footprint (27) ve 3D model (28) dosyalarının durumu: {'drawing'|'footprint'|'model': {number, exists, ...}}.
    exists: True / False / None (doğrulanamaz). Kütüphane yolu verilmezse ayardaki sembol kütüphanesi kullanılır; sembol orada yoksa
    drawing.exists = None. get_field ve arayüzün model durum paneli ortak kullanır."""
    fp = service.footprint_files(cfg, footprint_ref or "")
    path = library_path or (cfg.get("library") or "")
    text = ""
    if path and os.path.isfile(path):
        try:
            text = service._read_library(path)
        except (OSError, ValueError):
            text = ""
    if not (footprint_ref or "").strip():                       # alan boş: footprint ve model de yok (fetch ile gelir)
        fp["footprint"]["exists"] = fp["model"]["exists"] = False
    elif fp["footprint"]["exists"] and fp["model"]["exists"] is None:   # footprint var ama 3D model işaret etmiyor
        fp["model"]["exists"] = False
    in_lib = bool(text) and f'(symbol "{symbol}"' in text
    return {"drawing": {"number": FILE_BASE + 1, "exists": service._symbol_has_drawing(text, symbol) if in_lib else None, "note": ""},
            **{k: {"number": n, "exists": fp[k]["exists"], "reference": fp[k]["reference"], "file": fp[k]["file"],
                   "note": fp[k]["note"]} for n, k in ((FILE_BASE + 2, "footprint"), (FILE_BASE + 3, "model"))}}


@needs_library
def get_field(cfg, query, field=None, library=None, info=False):
    """Sembolün alanları: field verilmezse 25 alanın hepsi (numaralı), verilirse yalnız o alan (ad ya da numara 1-25)."""
    r = service.read_symbol(cfg, resolve_ref(cfg, library, query), library)
    st = state.load()
    ident = next((i for i, n in _rows(cfg, library, st)[1] if n == r["symbol"]), None)     # sorgunun kendi ID'si: ipuçlarında kullanılır
    state.save(st)
    if info:                                      # kayıtlı parça belgeleri (GUI'deki "Stok ve teknik bilgi" ve resim)
        mdir = (cfg.get("model_dir") or "").strip()
        text = load_part_info(mdir, r["symbol"])
        return {"id": ident, "symbol": r["symbol"], "library": r["library"], "info": text or "Bu parça için kayıtlı bilgi dosyası yok.",
                "image_file": part_image_path(mdir, r["symbol"]) or ""}
    if not field:
        files = model_files(cfg, r["symbol"], r["fields"].get("Footprint", ""), r.get("library"))
        o = {"id": ident, "symbol": r["symbol"], "library": r["library"], "files": files, "fields": r["fields"]}
        if r.get("custom_fields"):
            o["custom_fields"] = r["custom_fields"]
        return o
    if _is_name_field(field):                              # 0 = sembol adı
        return {"id": ident, "symbol": r["symbol"], "library": r["library"], "field": "Sembol adı", "number": 0, "value": r["symbol"]}
    k = _field_name(field)                                # alan adı ya da numarası (1-25) ya da özel alan
    if k not in core.FIELD_NAMES:
        custom = r.get("custom_fields") or {}
        key = next((c for c in custom if c.lower() == k.lower()), None)
        if key is None:
            raise ServiceError(f"'{r['symbol']}' sembolünde '{k}' alanı yok.")
        return {"id": ident, "symbol": r["symbol"], "library": r["library"], "field": key, "value": custom[key]}
    return {"id": ident, "symbol": r["symbol"], "library": r["library"], "field": k, "number": core.FIELD_NAMES.index(k) + 1, "value": r["fields"][k]}


@needs_library
def _field_name(field):
    """Alan adı ya da numarası (1-25) -> 25 alandan biri; başka bir ad özel alan olarak olduğu gibi döner."""
    try:
        return core.resolve_field(field)
    except ValueError as e:
        if str(field or "").strip().lstrip("#").isdigit() or not str(field or "").strip():
            raise ServiceError(str(e))
        return str(field).strip()


SYMBOL_NAME_FIELDS = ("0", "#0", "sembol adı", "sembol adi", "symbol name", "symbolname", "name", "ad")


def _is_name_field(field):
    return str(field or "").strip().lower() in SYMBOL_NAME_FIELDS


def _rename_keep_id(path, old, new):
    """Yeniden adlandırılan sembol ID'sini ve seçimini korur (durum dosyası)."""
    st = state.load()
    ids = st.setdefault("libs", {}).setdefault(state._lib_key(path), {"ids": {}})["ids"]
    for k, v in list(ids.items()):
        if v == old:
            ids[k] = new
    sel = st.get("selected_component")
    if isinstance(sel, dict) and sel.get("symbol") == old and state._same_folder(sel.get("library") or "", path):
        sel["symbol"] = new
    state.save(st)


@needs_library
def rename_symbol(cfg, query, new, library=None, dry_run=False):
    """Sembolün adını değiştirir (get ID'deki 0 numaralı alan; set ID 0 YENİ_AD). ID ve seçim korunur. Şemalardaki 'KÜTÜPHANE:ESKİ'
    bağlantıları güncellenmez. Yedek alınır."""
    path = service.resolve_library(cfg, library)
    old = service.read_symbol(cfg, resolve_ref(cfg, library, query), library)["symbol"]
    new = core.sanitize_name(str(new or "").strip())
    if not new:
        raise ServiceError("Yeni sembol adı boş.")
    out = {"symbol": old, "library": path, "field": "Sembol adı", "number": 0, "old": old, "new": new}
    if new == old:
        return dict(out, written=False, message="Ad zaten aynı; değişiklik yok.")
    if new in core.library_symbol_names(path):
        raise ServiceError(f"'{new}' adlı sembol zaten var; başka bir ad ver.")
    if dry_run:
        return dict(out, written=False, next="Yazmak için aynı komutu dry-run olmadan tekrarla.")
    text = service._read_library(path)
    try:
        new_text = core.rename_symbol_text(text, old, new)
    except ValueError as e:
        raise ServiceError(str(e))
    core.parse_sexpr(new_text)
    backup = service.stamped_backup(path)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(new_text)
    _rename_keep_id(path, old, new)
    return dict(out, symbol=new, written=True, backup=backup,
                warning="Şemalardaki 'KÜTÜPHANE:ESKİ' bağlantıları güncellenmedi; şemada sembolü yeniden seç.")


def update_symbol_field(cfg, query, field, value, library=None, dry_run=False, visible=None):
    """field: alan adı ya da alan numarası (1-25, get çıktısındaki numara); başka bir ad verilirse özel alan oluşturulur/güncellenir.
    visible: True (--show) / False (--hide) / None (değişmez)."""
    if _is_name_field(field):                              # 0 = sembol adı
        return rename_symbol(cfg, query, value, library, dry_run)
    return service.update_symbol_field(cfg, resolve_ref(cfg, library, query), _field_name(field), value, library, not dry_run, visible)


@needs_library
def find_in_library(cfg, query, library=None, limit=20):
    """Kütüphanede arar; her eşleşmeye ID eklenir (get, remove ... ID ya da adla çalışır)."""
    o = service.find_in_library(cfg, query, library, limit)
    st = state.load()
    path, rows = _rows(cfg, library, st)
    state.save(st)
    ids = {n: i for i, n in rows}
    for h in o.get("shown", []):
        h["id"] = ids.get(h["symbol"])
    return o


@needs_library
def fill_distributors(cfg, query, library=None, dry_run=False):
    return service.fill_distributors(cfg, resolve_ref(cfg, library, query), library, not dry_run)


@needs_library
def add_distributor(cfg, symbol, distributor, number=None, library=None, dry_run=False, on_mismatch="skip",
                    overwrite=(), model=False, progress=None, lcsc=None, lcsc_slot=None, use_last=True, rename=None, res=None):
    """Var olan sembolün BOŞ distribütör yuvasını doldurur. YALNIZ seçilen distribütör sorgulanır (LCSC'ye gidilmez); dolu alanlara
    dokunulmaz. number verilmezse: son search/pick ile seçilen parça (aynı distribütördeyse), o da yoksa sembolün üretici numarası.
    model=True: sembol çizimi, footprint ve 3D de indirilir (LCSC ürünü kurallı temin edilir; diskte varsa korunur, üstüne yazmak için
    overwrite); LCSC verisi distribütör yuvasına yalnız lcsc_slot=True ise (terminalde sorulur) girer."""
    if on_mismatch not in MISMATCH_POLICIES:
        raise ServiceError("on_mismatch: skip ya da add olmalı.")
    if lcsc:
        cfg = dict(cfg, _lcsc=str(lcsc).strip())
    if lcsc_slot is not None:
        cfg = dict(cfg, _lcsc_slot=bool(lcsc_slot))
    dkey = service.dist_key(distributor)
    if not dkey:
        raise ServiceError("distributor şunlardan biri olmalı: mouser, digikey, farnell, lcsc, tme.")
    number = " ".join(str(number or "").split()) or None     # res: bellekteki arama sonucu (verilmişse distribütöre yeniden sorulmaz)
    if number is None and dkey == "lcsc" and lcsc:
        number = str(lcsc).strip()                  # --lcsc KOD verildiyse aranan o koddur
    lp = state.load().get("last_part") or {}
    if number is None and use_last and lp.get("mpn") and (lp.get("distributor") or "") == dkey:
        number = lp["mpn"]                          # search --distributor X + pick ile seçilen parça
        res = state.load_part(number)
    if progress:
        progress(number or symbol)
    return service.add_distributor(cfg, resolve_ref(cfg, library, symbol), dkey, number, library, not dry_run, res,
                                   on_mismatch, overwrite, bool(model), rename)


def _fill_existing(cfg, symbol, keys, number, library, write, on_mismatch, overwrite, res=None):
    """Bireysel aramadan gelen parça kütüphanede zaten varsa: yalnız o distribütör(ler)in yuvası doldurulur; dolu yuvaya dokunulmaz."""
    filled, notes = [], []
    for k in keys:
        try:
            r = add_distributor(cfg, symbol, k, number, library, dry_run=not write, on_mismatch=on_mismatch, overwrite=overwrite, res=res)
        except ServiceError as e:
            notes.append(f"{k}: {e}")
            continue
        if r.get("filled"):
            filled.append(k)
        else:
            notes.append(f"{k}: {r.get('message') or 'yuva dolu ya da yazılacak bir şey yok'}")
    status = ("eklendi" if write else "yazılabilir") if filled else "atlandı"
    o = {"part": number, "status": status, "symbol": symbol, "action": "yuva", "slots": filled,
         "message": f"Parça kütüphanede var ({symbol}); yalnız seçilen distribütörün yuvası işlendi, diğer yuvalara dokunulmadı."}
    if notes:
        o["notes"] = notes
    return o


_ID_RE = re.compile(r"^#?\d{1,4}$")


def is_symbol_id(cfg, library, token):
    """Verilen şey kütüphanedeki bir sembolün ID'si mi (list'in gösterdiği numara)? Yalnız 1-4 haneli sayılar ve kütüphanede o ID varsa;
    7 haneli Farnell siparişi gibi sayılar parça numarası olarak kalır."""
    t = str(token or "").strip()
    if not _ID_RE.match(t):
        return False
    try:
        st = state.load()
        _path, rows = _rows(cfg, library, st)
    except (ServiceError, OSError):
        return False
    return state.resolve_ref(rows, t) is not None


EMPTY_NAME = "Yeni_Bilesen_{}"


@needs_library
def init_component(cfg, ident=None, library=None, dry_run=False, name=None):
    """init: BOŞ bileşen açar (distribütöre sorulmaz): 25 alan boş (Reference U), şablon çizim. ident: istenen ID (1-4 haneli; boşsa ilk boş ID).
    Alanlar sonra set ile, distribütör yuvası üretici numarası yazıldıktan sonra add ID --distributor X ile doldurulur. Yedek alınır."""
    path = service.resolve_library(cfg, library)
    st = state.load()
    _p, rows = _rows(cfg, library, st)
    if ident in (None, ""):
        used = {i for i, _x in rows}
        n = next(k for k in range(1, 10000) if k not in used)
    else:
        if not _ID_RE.match(str(ident).strip()):
            raise ServiceError("ID 1-4 haneli bir sayı olmalı.")
        n = int(str(ident).strip().lstrip("#"))
    if state.resolve_ref(rows, str(n)) is not None:
        raise ServiceError(f"ID {n} kütüphanede zaten var.")
    nm = core.sanitize_name(name or EMPTY_NAME.format(n))
    if nm in {x for _i, x in rows}:
        raise ServiceError(f"'{nm}' adlı sembol zaten var; başka bir ad ver.")
    item = {"part": str(ident), "id": n, "symbol": nm, "action": "boş bileşen"}
    nxt = (f"Doldurmak için: select {n}, sonra search NUMARA ve fiyat penceresinde b = seçili bileşene yaz "
           f"(ya da elle: set {n} ALAN DEĞER)")
    if dry_run:
        return {"library": path, "results": [dict(item, status="yazılabilir", hint=nxt)], "summary": {"yazılabilir": 1}}
    values = {f: "" for f in core.FIELD_NAMES}
    values["Reference"] = "U"
    gfx = core.gfx_from_symbol(core.TEMPLATE_SYM, "")
    backup = service.batch_backup(path) if os.path.exists(path) else ""
    if not backup:
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    try:
        core.save_to_library(path, nm, values, gfx, lambda: False)
    except ValueError as e:
        raise ServiceError(str(e))
    table = st.setdefault("libs", {}).setdefault(state._lib_key(path), {"ids": {}})
    table["ids"][str(n)] = nm                              # istenen ID bu sembole verilir
    state.sync_ids(st, path, state.ordered_names(path))
    state.save(st)
    return {"library": path, "results": [dict(item, status="eklendi", hint=nxt)], "summary": {"eklendi": 1},
            **({"backup": backup} if backup else {})}


@needs_library
def add_to_symbols(cfg, refs, distributor=None, model=None, library=None, dry_run=False, on_mismatch="skip", overwrite=(),
                   lcsc=None, lcsc_slot=None, progress=None, rename=None):
    """`add ID...`: var olan sembollere işlem: distributor verilmişse o distribütörün boş yuvasını doldurur (model de verilmişse çizim,
    footprint ve 3D de iner); yalnız model verilmişse eksik dosyaları indirir (fetch_files ile aynı iş). Her işlem bağımsızdır."""
    if not distributor and not model:
        raise ServiceError("Var olan sembol için ne yapılsın? --distributor X (o distribütörün yuvasını doldur) ve/veya --model "
                           "(sembol çizimi, footprint, 3D indir) ekle.")
    path = service.resolve_library(cfg, library)
    results = []
    for ref in refs:
        if progress:
            progress(ref)
        item = {"part": str(ref)}
        try:
            if distributor:
                r = add_distributor(cfg, ref, distributor, None, library, dry_run, on_mismatch, overwrite, model=bool(model),
                                    lcsc=lcsc, lcsc_slot=lcsc_slot, use_last=False, rename=rename)     # ID verildi: aranan, sembolün KENDİ üretici numarası
                what = "yuva: " + (", ".join(f"{p['distributor']} {p['number']}" for p in r.get("filled", [])) or "-")
            else:
                r = fetch_files(cfg, ref, [], library, dry_run, overwrite, lcsc=lcsc, lcsc_slot=lcsc_slot)
                what = "dosyalar: " + (", ".join(r.get("wanted") or []) or "-")
            wrote = bool(r.get("written"))
            item.update(status=("güncellendi" if wrote else "yazılabilir") if (r.get("filled") or r.get("wanted")) and (wrote or dry_run)
                        else "yazılmaz", symbol=r.get("symbol"), action=what)
            reason = " ".join(x for x in ([r.get("message")] if r.get("message") else []) + list(r.get("notes") or []) if x)
            if reason:
                item["reason"] = reason[:400]
            for k in ("verify", "kept_files"):
                if r.get(k):
                    item[k] = r[k]
            if r.get("lcsc_slot"):
                item["lcsc_slot"] = r["lcsc_slot"]
            if r.get("rename"):
                ren = r["rename"]
                item["rename"] = ren
                if ren.get("applied"):
                    item["symbol"] = ren["to"]
                    item["action"] += f"; ad: {ren['from']} -> {ren['to']}"
            if r.get("next"):
                item["hint"] = r["next"]
        except service.ChoiceNeeded as e:
            item.update(status="seçim gerekli", reason=str(e)[:300], candidates=e.candidates)
        except ServiceError as e:
            item.update(status="atlandı", reason=str(e)[:300])
        results.append(item)
    count = {}
    for r in results:
        count[r["status"]] = count.get(r["status"], 0) + 1
    return {"library": path, "results": results, "summary": count}


FILE_BASE = len(core.FIELD_NAMES)                                  # alan numaraları 1..FILE_BASE; dosyalar devamında
FILE_NUMBERS = {FILE_BASE + 1: "drawing", FILE_BASE + 2: "footprint", FILE_BASE + 3: "model"}
_FILE_WORDS = {"drawing": "drawing", "symbol": "drawing", "cizim": "drawing", "çizim": "drawing", "footprint": "footprint", "fp": "footprint",
               "model": "model", "3d": "model"}


def file_kinds(refs):
    """Dosya numaralarını (alan sayısından sonraki 3 numara) ya da adlarını (drawing, footprint, model) dosya türlerine çevirir."""
    out = []
    for r in refs or []:
        for part in str(r).replace(";", ",").split(","):
            part = part.strip().lower()
            if not part:
                continue
            k = FILE_NUMBERS.get(int(part)) if part.isdigit() else _FILE_WORDS.get(part)
            if not k:
                raise ServiceError(f"'{part}' bir dosya değil. Dosyalar: {FILE_BASE + 1} drawing (sembol çizimi), {FILE_BASE + 2} footprint, {FILE_BASE + 3} model (3D).")
            if k not in out:
                out.append(k)
    return out


@needs_library
def fetch_files(cfg, symbol, files=None, library=None, dry_run=False, overwrite=(), lcsc=None, lcsc_slot=None):
    """Var olan sembole sonradan sembol çizimi (26), footprint (27) ve 3D model (28) indirir (LCSC/EasyEDA). LCSC kodu sembolün LCSC yuvasından;
    yuva boşsa üretici numarasıyla LCSC'de aranır: birebir tek ürün kullanılır, belirsizse sorulur (sessiz seçim yok). Sonunda indirilenler geri
    okunur (verify); LCSC yuvası boşsa LCSC verisi yuvaya da girilsin mi (lcsc_slot, terminalde sorulur).
    files boşsa eksik olanların hepsi; var olan dosyanın üstüne yalnız overwrite ile yazılır. dry_run yalnız planı gösterir."""
    if lcsc:
        cfg = dict(cfg, _lcsc=str(lcsc).strip())
    if lcsc_slot is not None:
        cfg = dict(cfg, _lcsc_slot=bool(lcsc_slot))
    return service.fetch_files(cfg, resolve_ref(cfg, library, symbol), library, file_kinds(files), not dry_run, overwrite)


@needs_library
def add_custom_distributor(cfg, symbol, name, number, library=None, dry_run=False):
    """Kullanıcının kendi dağıtıcısını boş bir yuvaya yazar (arama yok; stok ve fiyat gelmez)."""
    return service.add_custom_distributor(cfg, resolve_ref(cfg, library, symbol), name, number, None, library, not dry_run)


@needs_library
def remove_distributor(cfg, symbol, distributor, library=None, dry_run=False):
    """Sembolün bir distribütör yuvasını boşaltır (numara ve üretici no); yuva adı kalır, diğer yuvalar kaymaz."""
    return service.remove_distributor(cfg, resolve_ref(cfg, library, symbol), distributor, library, not dry_run)


@needs_library
def verify_symbol(cfg, symbol, library=None):
    """Yazılan sembolü geri okuyup denetler: alanlar, çizim, footprint ve 3D dosyaları (diskte var mı), pin/pad uyumu. Doğrulanamayanlar ayrı yazılır."""
    return service.verify_symbol(cfg, resolve_ref(cfg, library, symbol), library)


def list_footprints(cfg, footprint_library=None, query="", limit=50, symbol=None, library=None):
    """Footprint adlarını listeler (ad içinde ara; bulunamazsa dosya içeriğinde). symbol (ID ya da ad) verilirse o sembolün footprint'ini ve
    3D modelini (dosya var mı, yol) gösterir."""
    if symbol:
        cfg = service._fp_cfg(cfg, footprint_library)
        path = service.resolve_library(cfg, library)
        text = service._read_library(path)
        name, props = service._find_symbol(text, resolve_ref(cfg, library, symbol))
        files = service.footprint_files(cfg, props.get("Footprint", ""))
        return {"symbol": name, "footprint": files["footprint"], "model": files["model"]}
    return service.list_footprints(cfg, footprint_library, query, limit)


@needs_library
def remove_symbol(cfg, symbols, library=None, dry_run=False):
    """Bir ya da birden çok sembolü (ID ya da ad) siler; önce hepsi çözülür, sonra silinir."""
    refs = [symbols] if isinstance(symbols, str) else list(symbols or [])
    if not refs:
        raise ServiceError("Silinecek sembol (ID ya da ad) verilmedi.")
    write = not dry_run
    st = state.load()
    path, rows = _rows(cfg, library, st)
    id_by_name = {n: i for i, n in rows}
    targets = []
    for ref in refs:
        name = state.resolve_ref(rows, ref)
        r = str(ref).strip()
        if name is None and r.startswith("#") and r.lstrip("#").isdigit():
            raise ServiceError(f"{ref} numaralı ID yok; list ile görünenlerden birini ver.")
        targets.append(name or ref)
    removed, freed = [], []
    for name in targets:
        r = service.remove_symbol(cfg, name, library, write)
        sym = r["symbol"]
        item = {"id": id_by_name.get(sym), "symbol": sym, "removed": bool(r.get("removed", False)),
                "files_left_on_disk": r.get("files_left_on_disk", []),
                **({"backup": r["backup"]} if write and r.get("backup") else {}),
                **({"next": r["next"]} if not write and r.get("next") else {})}
        removed.append(item)
        if write and item["removed"] and item["id"] is not None:
            freed.append(item["id"])
    state.drop_ids(st, path, freed)
    state.save(st)
    o = {"library": path, "results": removed}
    left = [f for it in removed for f in it.get("files_left_on_disk", [])]
    if left:
        o["files_note"] = ("Footprint ve 3D model dosyaları silinmedi, diskte kaldı (başka sembol ya da footprint kullanmıyorsa yetim olurlar); "
                           "kimlerin kullandığı her dosyanın 'also_used_by_*' alanında.")
    if write and freed:
        o["note"] = (f"ID {', '.join(str(i) for i in freed)} boşaldı; sonraki ekleme en küçük boş ID'yi verir, yani eski ID başka bir parçaya "
                     "geçebilir. Silmeden/eklemeden sonra list ile ID'yi yeniden doğrula.")
    return o


# ---------------------------------------------------------------------------
# Arama ve seçim
# ---------------------------------------------------------------------------
def _remember(o, dkey=""):
    """Son gösterilen parça: add numara verilmeden çalışınca bu parçayı ekler; aramanın sonucu saklanır (yeniden aranmaz).
    dkey: bireysel aramada seçilen distribütör (add yalnız onun yuvasını ve LCSC'yi doldurur)."""
    mpn = o.get("mpn") or ""
    if not mpn:
        return o
    st = state.load()
    st["last_part"] = {"mpn": mpn, "distributor": dkey}
    state.save(st)
    if service.last_result:
        try:
            state.save_part(mpn, service.last_result)
        except (OSError, TypeError, ValueError):
            pass
    o["next"] = f"Bellekte: {mpn}. Terminalde fiyat penceresinde e = kütüphaneye ekle, b = seçili bileşene yaz (MCP: add_parts)."
    return o


def _list_view(last, cached):
    """Arama listesi. Önce hangi listenin olduğu söylenir (kaynak, sorgu, liste kimliği, hafızadan mı); numaralar o listeye aittir."""
    rows = [{"n": i, "manufacturer": it["manufacturer"], "mpn": it["mpn"], "stock": it.get("stock"),
             "description": it.get("description", ""), **({"order_no": it["ref"]} if it.get("ref") else {}),
             **({"status": it["status"]} if it.get("status") else {})}
            for i, it in enumerate(last["items"], 1)]
    o = {"source": last["source"], "query": last["query"], "list_id": last.get("list_id", ""), "from_cache": bool(cached)}
    if cached:
        age = int(max(0, time.time() - float(last.get("saved_at") or time.time())))
        o["age_seconds"] = age
        o["note"] = (f"Liste hafızadan gösterildi ({age} sn önce, {last['source']}); distribütöre sorulmadı. "
                     "Yenilemek için refresh=true (terminalde --refresh).")
    if last.get("distributor"):
        o["distributor"] = last["distributor"]
    o.update(count=len(rows), total=last.get("total", len(rows)), has_more=bool(last.get("has_more")), results=rows)
    nxt = f"Seçmek için: pick NUMARA --list {last.get('list_id', '')}  (numaralar bu listeye aittir: {last['source']}, '{last['query']}')."
    if last.get("has_more"):
        nxt += " Daha fazla ürün için: search METİN --more"
    o["next"] = nxt
    return o


LIST_CACHE_VERSION = 2       # 2: Digi-Key ilgi sırası (05.12.2026); eski sürümle kaydedilen listeler yok sayılır
LIST_CACHE_MAX_AGE = 1800    # sn: arama listesi en çok bu kadar süre hafızadan gösterilir, sonra yeniden aranır


def _fresh_list(entry):
    """Hafızadaki liste kullanılabilir mi: güncel sürüm ve yeni (eski sıralama ya da bayat stok gösterilmez)."""
    try:
        return (bool(entry) and bool(entry.get("items")) and entry.get("v") == LIST_CACHE_VERSION
                and time.time() - float(entry.get("saved_at") or 0) <= LIST_CACHE_MAX_AGE)
    except (TypeError, ValueError):
        return False


@lenient
def search(cfg, text, distributor=None, more=False, refresh=False, lcsc=None):
    """Metin ya da numara arar. Sipariş numarası ya da tek sonuç: parça özeti; çok sonuç: numaralı liste (pick ile seçilir).
    lcsc: LCSC'de birden çok aday eşleşince seçilen LCSC kodu (add arama yapmadığı için seçim aramada yapılır)."""
    if lcsc:
        cfg = dict(cfg, _lcsc=str(lcsc).strip())
    text = " ".join(str(text or "").split())
    if not text:
        raise ServiceError("Arama metni boş.")
    dkey = service.dist_key(distributor) if distributor else ""
    redirect = ""
    api = service._api(cfg)
    if api.lcsc_ok():       # API anahtarı olmayan distribütör için arama LCSC'de yapılır (kullanıcıya kısa uyarı)
        if dkey in ("mouser", "digikey", "farnell") and not {"mouser": api.mouser_ok, "digikey": api.dk_ok, "farnell": api.farnell_ok}[dkey]():
            redirect = f"{ {'mouser': 'Mouser', 'digikey': 'Digi-Key', 'farnell': 'Farnell'}[dkey] } için API anahtarınız olmadığından arama LCSC'de yapılıyor."
            dkey = "lcsc"
        elif not dkey and not (api.mouser_ok() or api.dk_ok() or api.farnell_ok()):
            redirect = "Mouser, Digi-Key ve Farnell için API anahtarınız olmadığından arama LCSC'de yapılıyor."
    st = state.load()
    last = st.get("last_search") or {}
    ckey = f"{text.lower()}|{dkey}"
    # Adem kararı (05.12.2026): önbellek yok; her arama distribütöre yeniden sorulur. Son liste yalnız pick NUMARA ve --more için saklanır.
    same = ((last.get("query") or "").lower() == text.lower() and (last.get("distributor") or "") == dkey
            and _fresh_list(last))
    cached = False
    if not cached:
        offset = len(last["items"]) if same and more else 0
        src = {"LCSC": "lcsc", "Mouser": "mouser", "Farnell": "farnell"}.get((last.get("source") or "") if not dkey else "", "")
        lcsc_list = dkey == "lcsc" or src == "lcsc"                                           # LCSC listesi (bireysel ya da otomatik)
        if lcsc_list and offset:
            offset = int(last.get("pages") or 1) * core.LCSC_PAGE_SIZE       # LCSC sayfalı: sonraki sayfa
        fetch_key = dkey or (src if offset else "")
        cand = service.search_candidates(cfg, text, offset, fetch_key) if fetch_key else service.search_candidates(cfg, text, offset)
        if cand is None:
            return _with_redirect(_remember(service.search_part(cfg, text, dkey, _prev_part()) if dkey else service.search_part(cfg, text), dkey), redirect)
        if "summary" in cand:
            return _with_redirect(_remember(cand["summary"], dkey), redirect)
        items = list(last["items"]) if offset else []
        have = {(i["manufacturer"], i["mpn"]) for i in items}
        items += [i for i in cand["items"] if (i["manufacturer"], i["mpn"]) not in have]
        if not items:
            raise ServiceError(f"'{text}' için sonuç yok.")
        if len(items) == 1 and not cand["has_more"] and not more and (cand["total"] or 1) <= 1:
            one = items[0]                                  # tek sonuç: liste yerine doğrudan parça özeti
            if dkey and " " not in text and core.norm(text) not in {core.norm(one.get("mpn")), core.norm(one.get("ref"))}:
                # Yalnız X: tek sonuç aranan numara değil (örn. STM32C071G8U6N aranıp LCSC'de STM32G071G8U6N): özet açılmaz, bellekteki parça değişmez
                raise ServiceError(f"{cand['source']}'de '{text}' ile birebir eşleşen ürün yok; en yakın aday: {one.get('mpn')} "
                                   f"({one.get('manufacturer', '')}). Bellekteki parça değişmedi.")
            q = one.get("ref") or one["mpn"]
            o = _remember(service.search_part(cfg, q, dkey, _prev_part()) if dkey else service.search_part(cfg, q), dkey)
            return _with_redirect(_warn_inexact(o, text, one), redirect)
        last = {"query": text, "source": cand["source"] or last.get("source", ""), "items": items,
                "list_id": (last.get("list_id") if offset and last.get("list_id") else
                            secrets.token_hex(3)),      # saatten üretilmez: Windows'ta iki arama aynı anı gösterebilir
                "saved_at": time.time(), "v": LIST_CACHE_VERSION,
                "total": cand["total"] or (last.get("total", len(items)) if same else len(items)), "has_more": cand["has_more"],
                "distributor": dkey, "pages": (int(last.get("pages") or 1) + 1) if lcsc_list and offset else 1}
        st["last_search"] = last
        cache = st.setdefault("search_cache", {})
        cache[ckey] = last
        for k in sorted(cache, key=lambda k: cache[k].get("saved_at", 0), reverse=True)[5:]:
            cache.pop(k, None)                              # en yeni 5 liste kalır
        state.save(st)
    one = _single_item(cfg, last, dkey) if cached else None
    return _with_redirect(one if one is not None else _list_view(last, cached), redirect)


def _single_item(cfg, last, dkey):
    """Kayıtlı liste tek ürünse (eski sürümde kaydedilmiş olabilir) liste yerine parça özeti: tek sonuç kuralı. Değilse None."""
    items = last.get("items") or []
    if len(items) != 1 or last.get("has_more") or (last.get("total") or 1) > 1:
        return None
    one = items[0]
    q = one.get("ref") or one["mpn"]
    o = _remember(service.search_part(cfg, q, dkey, _prev_part()) if dkey else service.search_part(cfg, q), dkey)
    return _warn_inexact(o, last.get("query"), one)


def _with_redirect(o, redirect):
    """API anahtarı olmayan distribütör LCSC'ye yönlendirildiyse kısa uyarı: çıktıda 'warning' alanı (ve notlar)."""
    if redirect:
        o["warning"] = (o["warning"] + " " + redirect) if o.get("warning") else redirect
        if isinstance(o.get("notes"), list):
            o["notes"] = [redirect] + o["notes"]
    return o


def _warn_inexact(o, text, one):
    """Tek sonuç aranan numarayla aynı değilse (örn. CH340G aranıp TEL0070 değerlendirme kartı bulundu) açık uyarı."""
    t = str(text or "")
    if " " in t.strip() or not isinstance(o, dict):          # metin açıklaması aramasında tek sonuç doğaldır
        return o
    if core.norm(t) not in {core.norm(one.get("mpn")), core.norm(one.get("ref"))}:
        msg = (f"Aranan '{t}' ile birebir eşleşen ürün yok; tek sonuç '{one.get('mpn')}' ({one.get('manufacturer', '')}) en yakın aday. "
               "Aranan parça bu olmayabilir (örn. değerlendirme kartı ya da modül); eklemeden önce kontrol et.")
        o["warning"] = (o["warning"] + " " + msg) if o.get("warning") else msg
        if isinstance(o.get("notes"), list):
            o["notes"] = [msg] + o["notes"]
    return o


def _prev_part():
    """Ekrandaki (son seçilen) parçanın saklanan arama sonucu: bireysel aramalar ona birikir."""
    lp = state.load().get("last_part") or {}
    return state.load_part(lp["mpn"]) if lp.get("mpn") else None


@lenient
def pick(cfg, n, lcsc=None, list_id=None):
    """Son listeden n numaralı satırı seçer ve tüm distribütörlerde arar. lcsc: LCSC'de çok eşleşmede seçilen ürün kodu.
    list_id: numaranın ait olduğu listenin kimliği (search çıktısında); liste bu arada değiştiyse reddedilir."""
    if lcsc:
        cfg = dict(cfg, _lcsc=str(lcsc).strip())
    cur = (state.load().get("last_search") or {})
    if list_id and cur.get("list_id") and str(list_id).strip() != cur["list_id"]:
        raise ServiceError(f"Liste değişti: şu an '{cur.get('query', '')}' ({cur.get('source', '')}, kod {cur['list_id']}) listesi var, "
                           f"sen {str(list_id).strip()} kodlu listeden seçiyorsun. Yeniden search yap ve numarayı yeni listeden seç.")
    try:
        n = int(n)
    except (TypeError, ValueError):
        raise ServiceError("Satır numarası bir sayı olmalı.")
    items = (state.load().get("last_search") or {}).get("items") or []
    if not items:
        raise ServiceError("Önce 'search METİN' ile bir liste al.")
    if not 1 <= n <= len(items):
        raise ServiceError(f"{n} numaralı satır yok; listede 1-{len(items)} arası var.")
    it = items[n - 1]
    if not (it.get("mpn") or it.get("ref")):
        raise ServiceError("Bu satırın numarası yok; başka bir satır seç.")
    dkey = (state.load().get("last_search") or {}).get("distributor") or ""
    # Satırın sipariş numarası (ref: LCSC kodu, Mouser/Farnell/Digi-Key numarası) varsa o aranır: numara kipi seçilen ürünü doğrudan çözer
    # (GUI'de listeden satır seçmekle aynı yol: seçilen ürün birincil kaynak olur, diğerleri onun üretici numarasıyla sorgulanır).
    # Yoksa üretici numarası.
    q = it.get("ref") or it["mpn"]
    if cfg.get("_allow"):                      # seçim verildi: aramadaki tek distribütör kipi yerine bu seçim geçerli
        src = (cur.get("source") or "").lower().replace("-", "")
        q, dkey = (q if src in cfg["_allow"] else it["mpn"] or q), ""
    o = service.search_part(cfg, q, dkey, _prev_part()) if dkey else service.search_part(cfg, q)   # bireysel: o distribütör + LCSC (öncekine birikir)
    return _remember(dict(o, picked={"n": n, "manufacturer": it["manufacturer"], "mpn": it["mpn"],
                                      "list_id": cur.get("list_id", ""), "source": cur.get("source", "")}), dkey)


# ---------------------------------------------------------------------------
# Ekleme
# ---------------------------------------------------------------------------
@needs_library
def add_parts(cfg, parts=None, library=None, dry_run=False, distributor=None, on_duplicate="skip", on_mismatch="skip",
              model=None, footprint_library=None, project_dir=None, library_name=None,
              max_items=service.MAX_BATCH, progress=None, overwrite=(), lcsc=None, lcsc_slot=None, symbol_name=None, staged_only=False):
    """Parçaları kütüphaneye ekler. parts boşsa en son search/pick ile gösterilen parça eklenir.
    on_mismatch: distribütör numaraları farklıysa 'skip' (eklemez, numaraları bildirir) ya da 'add' (yine de ekler).
    progress(mpn): her parçadan önce çağrılır (terminaldeki gösterge için).
    overwrite: diskte var olan dosyalardan hangilerinin üstüne yazılsın: "symbol", "footprint", "model" ya da "all".
    Varsayılan boş: var olan dosya korunur, atlananlar çıktıda bildirilir.
    model: sembol çizimi, footprint ve 3D indirilsin mi. None: Otomatik aramada evet (sorulur), bireysel aramada (distributor verilmiş) hayır:
    her işlem bağımsızdır, yalnız o distribütör sorgulanır. Bireysel aramada model=True: LCSC ürünü kurallı temin edilir (birebir tek ürün;
    belirsizse sorulur/ChoiceNeeded) ve LCSC verisi distribütör yuvasına yalnız lcsc_slot=True ise girer."""
    if on_duplicate not in ("skip", "new_name", "overwrite"):
        raise ServiceError("on_duplicate: skip, new_name ya da overwrite olmalı.")
    if on_mismatch not in MISMATCH_POLICIES:
        raise ServiceError("on_mismatch: skip ya da add olmalı.")
    overwrite = service.parse_overwrite(overwrite)
    if lcsc:
        cfg = dict(cfg, _lcsc=str(lcsc).strip())          # LCSC'de çok eşleşmede seçilen ürün kodu
    if lcsc_slot is not None:
        cfg = dict(cfg, _lcsc_slot=bool(lcsc_slot))
    write = not dry_run
    cfg, project = service._apply_project(cfg, project_dir, library, footprint_library, create=write, name=library_name)
    if project:
        library = None
    cfg = service._fp_cfg(cfg, footprint_library)
    if model is None:
        model = False               # model (EasyEDA) kendiliğinden inmez: açıkça istenir (model=true / add ID --model) ya da terminalde sorulur
    cfg = dict(cfg, easyeda_enabled=bool(model))      # açıkça istenen indirme, 'kaydederken indir' ayarı kapalı olsa da yapılır
    numbers = []
    for n in (parts or []):
        n = str(n or "").strip()
        if n and n not in numbers:
            numbers.append(n)
    if not numbers:
        lp = state.load().get("last_part") or {}
        last = lp.get("mpn")
        if not last:
            raise ServiceError("Eklenecek parça yok. Önce 'search METİN' ile bir parça seçin ya da 'add NUMARA' yazın.")
        numbers = [last]
        if not staged_only and not state.load_part(last):                                    # saklanan (birikmiş) sonuç süresi dolduysa yeniden aranır:
            distributor = distributor or lp.get("distributor") or None   # bireysel aramadan gelen parça: yalnız o distribütör (+ LCSC)
    if max_items and len(numbers) > max_items:
        raise ServiceError(f"Tek çağrıda en fazla {max_items} parça işlenir; listeyi bölüp tekrar çağır.")
    symbol_name = " ".join(str(symbol_name or "").split()) or None
    if symbol_name and len(numbers) != 1:
        raise ServiceError("Sembol adı (--name / symbol_name) yalnız tek parça eklenirken verilebilir.")
    name_kw = {"symbol_name": symbol_name} if symbol_name else {}
    path = service.resolve_library(cfg, library)
    with service.one_backup(path, bool(write)) as backup:
        results = []
        for n in numbers:
            if progress:
                progress(n)
            if staged_only:                        # terminal add: yalnız search ile belleğe alınmış parça eklenir; distribütöre gidilmez
                cached = state.load_part(n, max_age=None)
                if not cached:
                    results.append({"part": n, "status": "atlandı",
                                    "reason": f"Bellekte '{n}' yok; add arama yapmaz. Önce: search {n}"})
                    continue
            else:
                cached = None if distributor else state.load_part(n)
            cached = service.strip_excluded(cfg, cached)
            only_keys = ([service.dist_key(distributor)] if distributor else
                         [{"dk": "digikey"}.get(k, k) for k in ((cached or {}).get("_only") or [])])
            hits = core.find_existing(path, [n]) if only_keys and on_duplicate == "skip" else []
            if len(hits) == 1:                     # bireysel arama ("Yalnız X"): parça zaten varsa yalnız X yuvası doldurulur, başka yuva ezilmez
                results.append(_fill_existing(cfg, hits[0], only_keys, n, library, write, on_mismatch, overwrite,
                                              cached if staged_only else None))
                continue
            try:
                if write:
                    r = service.add_part(cfg, n, library, True, distributor, on_duplicate, res=cached, on_mismatch=on_mismatch,
                                         overwrite=overwrite, **name_kw)
                    results.append({"part": n, "status": "eklendi", "symbol": r["symbol_name"], "action": r["action"]})
                    if (cached or {}).get("_pending"):           # seçim gerektiren, boş bırakılmış yuvalar: kullanıcıya sorulacak
                        results[-1]["pending_choices"] = cached["_pending"]
                    warn = [x for x in (r.get("report") or []) if "LCSC" in x and ("bulunamadı" in x or "indirilmedi" in x or "istemedi" in x)]
                    if not model:                      # bağımsız işlem: LCSC sorgulanmadı, model istenmedi; bu bir uyarı değil, ipucu
                        warn = []
                        results[-1]["hint"] = MODEL_HINT if distributor else MODEL_HINT_OFF
                    elif not r.get("lcsc") and not warn:
                        warn = ["LCSC'de bu parça bulunamadı; sembol çizimi/footprint/3D indirilemez "
                                "(LCSC kodunu biliyorsan lcsc=KOD ile ver)."]
                    names = {"Digikey": "Digi-Key"}
                    others = [names.get(d, d) for d in r.get("missing_distributors", []) if d != "LCSC"]
                    if others:                     # ayarlı ama parçayı bulamayan distribütörler: yuvaları boş kaldı
                        warn = warn + [f"{', '.join(others)}'de bu parça bulunamadı; yuva(lar) boş kaldı."]
                    if warn:                       # örn. LCSC'de bulunamadı: sembol çizimi/footprint/3D inmedi (kullanıcı bilsin)
                        results[-1]["warnings"] = warn
                    try:                    # "eklendi" dosyanın iyi olduğunu göstermez: yazılanı geri oku
                        v = service.verify_symbol(cfg, r["symbol_name"], library)
                        results[-1]["verify"] = {"ok": v["ok"], "problems": v["problems"], "not_verified": v["not_verified"][:1]}
                    except (ServiceError, OSError, ValueError):
                        results[-1]["verify"] = {"ok": None, "problems": ["Yazılan sembol geri okunamadı; verify_symbol ile kontrol et."]}
                    if r.get("kept_files"):
                        results[-1]["kept_files"] = r["kept_files"]
                else:
                    r = service.preview_add(cfg, n, library, distributor, res=cached, on_mismatch=on_mismatch,
                                            overwrite=overwrite, **name_kw)
                    if r["will_write"]:
                        results.append({"part": n, "status": "yazılabilir", "symbol": r["symbol_name"], "action": r["action"],
                                        "footprint": r["footprint"], "conflicts": r["conflicts"]})
                        if not model:
                            results[-1]["hint"] = MODEL_HINT if distributor else MODEL_HINT_OFF
                    else:
                        results.append({"part": n, "status": "yazılmaz", "reason": r.get("reason", "")})
            except service.ChoiceNeeded as e:
                results.append({"part": n, "status": "seçim gerekli", "reason": str(e)[:300], "candidates": e.candidates})
            except ServiceError as e:
                results.append({"part": n, "status": "atlandı", "reason": str(e)[:300]})
            except Exception as e:  # noqa
                core.log_error(f"add_parts {n}:\n" + __import__("traceback").format_exc())
                results.append({"part": n, "status": "hata", "reason": f"Beklenmeyen hata ({type(e).__name__})"})
    count = {}
    for r in results:
        count[r["status"]] = count.get(r["status"], 0) + 1
    if write:                                  # eklenen parça bellekten çıkar (status'ta 'staged' olarak kalmasın)
        for r in results:
            if r.get("status") == "eklendi":
                state.drop_part(r["part"])
    o = {"library": path, "results": results, "summary": count}
    if backup and not count.get("eklendi"):             # hiçbir şey yazılmadı: işlem başındaki yedek gereksiz, kaldır (yedek yolu da bildirilmez)
        try:
            os.remove(backup)
        except OSError:
            pass
        backup = ""
    if write and count.get("eklendi"):
        st = state.load()
        ids = {n: i for i, n in state.sync_ids(st, path, state.ordered_names(path))}
        state.save(st)
        for r in results:
            if r.get("symbol") in ids and r["status"] == "eklendi":
                r["id"] = ids[r["symbol"]]
    if project:
        o["project"] = project
    if backup:
        o["backup_all"] = backup
    if dry_run:
        o["next"] = "Yazmak için aynı komutu dry-run olmadan tekrarla."
    return o


# ---------------------------------------------------------------------------
# Yedek
# ---------------------------------------------------------------------------
@needs_library
def restore_library(cfg, library=None, backup=None, list_only=False, dry_run=False):
    path = service.resolve_library(cfg, library)
    backups = list_backups(path)
    info = [{"file": b, "symbols": _symbol_count(b),
             "modified": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(os.path.getmtime(b)))} for b in backups]
    if list_only:
        return {"library": path, "backups": info}
    if not backups:
        raise ServiceError("Bu kütüphane için yedek bulunamadı.")
    chosen = backups[0]
    if backup:
        chosen = str(Path(backup))
        if chosen not in backups:
            raise ServiceError("Bu dosya kütüphanenin yedeklerinden biri değil; list_only ile görünenlerden birini ver.")
    plan = {"library": path, "restore_from": chosen, "backup_symbols": _symbol_count(chosen),
            "current_symbols": _symbol_count(path) if os.path.exists(path) else 0}
    if dry_run:
        return dict(plan, restored=False, next="Geri yüklemek için aynı komutu dry-run olmadan tekrarla.")
    with core.library_lock(path):
        with open(chosen, "rb") as f:
            data = f.read()                                  # önce oku: geri yüklenen dosya .bak'ın kendisi olabilir
        kept = ""
        if os.path.exists(path):
            kept = core.backup_file(path)                    # şimdiki hâl tek yedeğe: geri yükleme de geri alınabilir
        with open(path, "wb") as f:
            f.write(data)
    return dict(plan, restored=True, previous_kept_as=kept)


# ---------------------------------------------------------------------------
# Kütüphane klasörü (varsayılan ve yerel)
# ---------------------------------------------------------------------------
FOLDER_NOTE = "Sembol kütüphanesi, footprint ve 3D bu klasörün altında tutulur."


def _under(folder, path):
    try:
        return Path(path).resolve().is_relative_to(Path(folder).resolve())
    except (OSError, ValueError):
        return False


def _folder_view(key, folder, cfg, requested=None):
    """Yalnız klasörü gösterir; footprint ya da 3D klasörü bu klasörün dışındaysa onları da ekler (yanlış bilgi vermemek için).
    requested: kullanıcının yazdığı yol; gerçek yol farklıysa (bağlantı, eşlenmiş ağ sürücüsü) `resolved` ve uyarı eklenir."""
    o = {key: str(folder), "library_name": Path(cfg.get("library") or "").stem}
    rep = service.path_report(requested if requested is not None else folder, folder)
    if "resolved" in rep:
        o["requested"], o["resolved"], o["path_note"] = rep["requested"], rep["resolved"], rep["note"]
    extra = {k: cfg.get(c) for k, c in (("footprint_library", "pretty_dir"), ("model_3d_dir", "model_dir"))
             if (cfg.get(c) or "").strip() and not _under(folder, cfg[c])}
    if extra:
        o.update(extra)
        o["note"] = "Sembol kütüphanesi bu klasörde; footprint ve 3D yukarıdaki klasörlerde."
    else:
        o["note"] = FOLDER_NOTE
    return o


def _make_layout(folder, name=None, trusted=False):
    """Klasörde lib/ düzenini, .kicad_pro ve kütüphane tablolarını oluşturur. Dönüş: (cfg, bilgi)."""
    cfg, info = service._apply_project(core.load_config(), folder, None, None, create=True, name=name, trusted=trusted)
    for d in (cfg["pretty_dir"], cfg["model_dir"]):
        os.makedirs(d, exist_ok=True)
    return cfg, info


def _read_saved():
    return core.read_saved()


@lenient
def set_default_library_path(cfg, folder, name=None, trusted=False):
    """Var olan kütüphane algılanırsa klasöre proje dosyası eklenmez; yoksa lib/ düzeni kurulur."""
    name = service.clean_library_name(name) or None
    root = service.resolve_project_dir(folder, trusted)
    found = service.project_layout(root, name)["library"].exists()
    cfg2, info = service._apply_project(core.load_config(), folder, None, None, create=not found, name=name, trusted=trusted)
    for d in (cfg2["pretty_dir"], cfg2["model_dir"]):
        os.makedirs(d, exist_ok=True)
    saved = _read_saved()
    var = saved.get("model_var", "") if saved.get("model_dir") == cfg2["model_dir"] else ""
    saved.update(default_project=info["folder"], library=cfg2["library"], pretty_dir=cfg2["pretty_dir"],
                 model_dir=cfg2["model_dir"], model_var=var)
    core.save_config(dict(saved))
    return _folder_view("default_library_path", info["folder"], cfg2, folder)


@lenient
def get_default_library_path(cfg):
    cfg = core.load_config()
    lib = (cfg.get("library") or "").strip()
    if not lib:
        return {"default_library": None,
                "note": "Varsayılan kütüphane yok. Seçmek için: ki-supply-cli libraries > DEFAULT > d"}
    folder = (cfg.get("default_project") or "").strip() or str(Path(lib).parent)
    return _folder_view("default_library_path", folder, cfg)


@lenient
def set_local_library_path(cfg, folder, name=None, trusted=False):
    """trusted=True yalnız arayüzde (klasörü kişi seçti): sistem klasörü kuralı uygulanmaz. Seçim durum dosyasında işaretlenir;
    terminal ve MCP aynı klasörü kullanır ama yeni klasörü yalnız kurala uyuyorsa seçebilir."""
    cfg2, info = _make_layout(folder, service.clean_library_name(name) or None, trusted)
    st = state.load()
    st["active_project"] = info["folder"]
    st["active_project_name"] = Path(cfg2["library"]).stem
    st["active_project_trusted"] = bool(trusted)
    st.pop("saved_local_project", None)                      # tek bir yerel vardır: yenisi eskisinin yerini alır
    st.pop("recent_projects", None)
    state.save(st)
    return _folder_view("local_library_path", info["folder"], cfg2, folder)


@lenient
def get_local_library_path(cfg):
    local = state.load().get("active_project")
    if not local:
        return {"local_library_path": None, "note": "Yerel klasör seçilmemiş; varsayılan kütüphane kullanılıyor."}
    cfg2, _ = service._apply_project(core.load_config(), local, None, None, create=False,
                                     name=state.load().get("active_project_name"),
                                     trusted=bool(state.load().get("active_project_trusted")))
    return _folder_view("local_library_path", local, cfg2)


@lenient
def remove_local_library_path(cfg):
    st = state.load()
    had = st.pop("active_project", None)
    st.pop("active_project_name", None)
    st.pop("active_project_trusted", None)
    st.pop("saved_local_project", None)
    st.pop("recent_projects", None)
    state.save(st)
    return {"removed": bool(had), "message": "Yerel klasör bırakıldı; varsayılan kütüphane kullanılacak." if had
            else "Yerel klasör seçilmemişti; varsayılan kütüphane kullanılıyor."}


# ---------------------------------------------------------------------------
# Hedef kütüphane: hangi kütüphaneye yazılıyor/okunuyor (her çıktıda gösterilir) ve use ile geçiş
# ---------------------------------------------------------------------------
KIND_LOCAL, KIND_DEFAULT, KIND_EXPLICIT = "yerel", "varsayılan", "belirtilen"


def target_of(lib_path):
    """Bir kütüphane dosyasının hangi seçimden geldiği: yerel klasör (durum dosyası), varsayılan klasör (ayar) ya da çağrıda belirtilen.
    Dönüş: {"kind", "name", "folder"}. Yola bakar: açıkça verilen library/project_dir da doğru etiketlenir."""
    st, cfg = state.load(), core.load_config()
    local, default = (st.get("active_project") or "").strip(), (cfg.get("default_project") or "").strip()
    if local and _under(local, lib_path):
        kind, folder = KIND_LOCAL, local
    elif default and _under(default, lib_path):
        kind, folder = KIND_DEFAULT, default
    else:
        kind, folder = KIND_EXPLICIT, str(Path(lib_path).parent)
    return {"kind": kind, "name": Path(lib_path).stem, "folder": folder}


def annotate_target(obj):
    """Çıktıda `library` yolu varsa en başa `target` ekler (terminal ve MCP aynı yerden geçirir). Yoksa nesneye dokunmaz."""
    try:
        lib = obj.get("library") if isinstance(obj, dict) else None
        if isinstance(lib, str) and lib.strip() and "target" not in obj:
            return {"target": target_of(lib), **obj}
    except (OSError, ValueError):
        pass
    return obj


def current_target():
    """Şu an etkin hedef (çağrıda hiçbir şey verilmezse kullanılacak): yerel > varsayılan > ayardaki library. Yoksa None."""
    st, cfg = state.load(), core.load_config()
    local, default = (st.get("active_project") or "").strip(), (cfg.get("default_project") or "").strip()
    if local:
        return {"kind": KIND_LOCAL, "name": st.get("active_project_name") or Path(local).name, "folder": local}
    if default:
        lib = (cfg.get("library") or "").strip()
        return {"kind": KIND_DEFAULT, "name": Path(lib).stem if lib else Path(default).name, "folder": default}
    lib = (cfg.get("library") or "").strip()
    return {"kind": KIND_DEFAULT, "name": Path(lib).stem, "folder": str(Path(lib).parent)} if lib else None


def local_slot():
    """Tek yerel kütüphane: etkin olan ya da varsayılana geçerken saklanan. {"folder", "name", "trusted"} ya da None."""
    st = state.load()
    if (st.get("active_project") or "").strip():
        return {"folder": st["active_project"].strip(), "name": st.get("active_project_name") or "",
                "trusted": bool(st.get("active_project_trusted"))}
    saved = st.get("saved_local_project")
    return saved if isinstance(saved, dict) and saved.get("folder") else None


def library_choices():
    """use menüsü: yalnız iki kütüphane vardır, varsayılan ve yerel.
    Satır: {"no", "kind", "name", "folder", "exists", "active", "trusted"}."""
    cfg = core.load_config()
    default = (cfg.get("default_project") or "").strip()
    cur = current_target()
    rows = []
    if default:
        lib = (cfg.get("library") or "").strip()
        rows.append({"kind": KIND_DEFAULT, "name": Path(lib).stem if lib else Path(default).name, "folder": default, "trusted": False})
    for r in [r for r in [local_slot()] if r]:
        if not (default and state._same_folder(r["folder"], default)):
            rows.append({"kind": KIND_LOCAL, "name": r.get("name") or Path(r["folder"]).name, "folder": r["folder"],
                         "trusted": bool(r.get("trusted"))})
    for n, r in enumerate(rows, 1):
        r["no"] = n
        r["exists"] = Path(r["folder"]).is_dir()
        r["active"] = bool(cur and state._same_folder(cur["folder"], r["folder"]))
    return rows


@lenient
def use_library(cfg, choice=None, name=None):
    """Kütüphaneler arası geçiş. choice boşsa seçenekleri ve etkin hedefi listeler (hiçbir şeyi değiştirmez). choice: seçenek numarası,
    'default' (yerel seçimi bırakır) ya da bir klasör yolu (yerel olarak seçer; yoksa kural dahilinde oluşturur)."""
    ch = str(choice or "").strip()
    rows = library_choices()
    if not ch or ch.lower() in ("list", "liste"):
        return {"active": current_target(), "choices": rows,
                "note": "Geçmek için: ki-supply-cli use NO (varsayılana dönmek için: use default; yeni klasör için: use KLASÖR --name AD)."
                        if rows else "Kayıtlı proje yok. Klasörle seç: ki-supply-cli use KLASÖR --name AD (ya da set-default-library-path KLASÖR)."}
    if ch.lower() in ("default", "varsayılan", "varsayilan"):
        r = select_active_library(None, "default")           # yerel unutulmaz: 'use 2' ile geri dönülür
        return {"active": current_target(), "message": r["message"]}
    pick = None
    if ch.isdigit():
        n = int(ch)
        pick = next((r for r in rows if r["no"] == n), None)
        if pick is None:
            raise ServiceError(f"{n} numaralı seçenek yok; use ile görünenlerden birini ver.")
        if pick["kind"] == KIND_DEFAULT:
            r = select_active_library(None, "default")
            return {"active": current_target(), "message": r["message"]}
        if not pick["exists"]:
            raise ServiceError(f"Klasör bulunamadı: {pick['folder']}")
    folder, nm, trusted = (pick["folder"], pick["name"], pick["trusted"]) if pick else (ch, name, False)
    set_local_library_path(None, folder, nm or None, trusted)
    return {"active": current_target(), "message": "Yerel klasör seçildi; bundan sonraki işlemler bu kütüphaneye gider. Varsayılana dönmek için: use default."}


# ---------------------------------------------------------------------------
# Ayar, tanı, güncelleme, kısayol, çeviri denetimi, yardım
# ---------------------------------------------------------------------------
@lenient
def config(cfg, action, key="", value=None, allow_secrets=False):
    """Ayarlar: path | show | get | set | unset. API anahtarları gizli gösterilir; allow_secrets=False iken (MCP) yazılmaz."""
    cfg = core.load_config()
    if action == "path":
        return {"settings_file": core.CONFIG_PATH, "log_file": core.LOG_PATH}
    if action == "show":
        return {k: _mask(k, v) for k, v in cfg.items()}
    if action not in ("get", "set", "unset"):
        raise ServiceError("action: path, show, get, set ya da unset olmalı.")
    if not key:
        raise ServiceError("Anahtar adı gerekli (örn. library). Liste için: config show")
    if action == "get":
        if key not in cfg:
            raise ServiceError(f"'{key}' ayarı yok. Liste için: config show")
        return {key: _mask(key, cfg[key])}
    if key in SECRET_KEYS and not allow_secrets:
        raise ServiceError("API anahtarları bu yoldan yazılmaz; terminalde 'ki-supply-cli config set' ile ya da ayar dosyasından girin.")
    saved = _read_saved()
    if action == "unset":
        if key not in saved:
            raise ServiceError(f"'{key}' ayar dosyasında yok.")
        del saved[key]
        core.save_config(dict(saved))
        return {"unset": key}
    if key not in cfg:
        raise ServiceError(f"Bilinmeyen ayar '{key}'. Liste için: config show")
    if value is None:
        raise ServiceError("Değer gerekli.")
    val = _coerce(cfg, key, str(value))
    if key == "name_source":
        val = core.CUSTOM_NAME if core.name_source({"name_source": val}) == core.CUSTOM_NAME else core.canon_dist(val)
        if not val:
            raise ServiceError("name_source şunlardan biri olmalı: Digikey, Mouser, Farnell, LCSC, TME ya da Custom (adı kendin girersin).")
    saved[key] = val
    core.save_config(saved)
    return {"saved": key}


@lenient
def doctor(cfg, online=False):
    res = doctor_checks(core.load_config(), online=online)
    return {"checks": res, "ok": not any(r["status"] == "hata" for r in res)}


@lenient
def check_update(cfg):
    latest = latest_pypi_version()
    newer = _ver(latest) > _ver(__version__)
    o = {"current": __version__, "latest": latest, "update_available": newer}
    if newer:
        o["update"] = "pip install --upgrade ki-supply   (uv ile kurduysanız: uv tool upgrade ki-supply)"
    return o


def _own_program(exe_name):
    """Çalışmakta olan programın yolu: PATH'te olmasa da bulunur (pipx'in ilk kurulumunda ~/.local/bin PATH'te olmayabiliyor)."""
    if getattr(sys, "frozen", False):
        return sys.executable
    run = Path(sys.argv[0] if sys.argv else "")
    for cand in (run, run.with_name(run.name + ".exe")):
        if cand.name.lower() in (exe_name, exe_name + ".exe") and cand.is_file():
            return os.path.abspath(cand)
    return ""


def _linux_icon():
    """Simge kullanıcı klasörüne kopyalanır: paket güncellenince ya da taşınınca menüdeki simge kaybolmaz."""
    dst = Path.home() / ".local" / "share" / "icons" / "hicolor" / "scalable" / "apps" / "ki-supply.svg"
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(Path(__file__).parent / "web" / "ki-supply.svg", dst)
    return str(dst)


def _write_shortcut(name, target, args, cli, print_only=False):
    label = "Ki-supply" if name == "ki-supply" else name      # menüde görünen ad; dosya adı küçük harfli kalır
    if sys.platform.startswith("win"):
        script = windows_shortcut_script(label, target, args, cli, str(Path(__file__).parent / "web" / "favicon.ico"))
        if print_only:
            return {"platform": "windows", "powershell": script}
        r = subprocess.run(["powershell", "-NoProfile", "-Command", script], capture_output=True, text=True)
        if r.returncode:
            raise ServiceError("Kısayol oluşturulamadı: " + (r.stderr.strip() or "PowerShell hatası"))
        return {"shortcut": r.stdout.strip(), "target": target, "arguments": args}
    dst = Path.home() / ".local" / "share" / "applications" / (name.replace(" ", "-") + ".desktop")
    if print_only:
        return {"platform": "linux", "file": str(dst), "content": linux_desktop_entry(label, target, args, cli)}
    entry = linux_desktop_entry(label, target, args, cli, _linux_icon())
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text(entry, encoding="utf-8")
    return {"shortcut": str(dst), "target": target, "arguments": args}


def first_run_shortcut():
    """Arayüz ilk kez açılırken kısayolu bir kez ekler (pip/pipx/uv kurulum sırasında kod çalıştırmaz). Kullanıcı silerse geri
    gelmez. MSI kendi kısayolunu kurar; ayrı ayar klasörü (--config-dir, deneme) ve macOS dışarıda. Hata programı durdurmaz.
    Dönüş: kısayolun yolu ya da None."""
    try:
        windows = sys.platform.startswith("win")
        if os.environ.get("KI_SUPPLY_CONFIG_DIR") or not (windows or sys.platform.startswith("linux")):
            return None
        if windows and getattr(sys, "frozen", False):
            return None
        target = _own_program("ki-supply")
        done = Path(core.CONFIG_PATH).with_name("shortcut_added")
        if not target or done.exists():
            return None
        path = _write_shortcut("ki-supply", target, "", False)["shortcut"]
        done.parent.mkdir(parents=True, exist_ok=True)
        done.write_text(path + "\n", encoding="utf-8")
        return path
    except Exception as e:  # noqa  (kısayol yan iştir)
        core.log_error("Kısayol eklenemedi: " + repr(e))
        return None


@lenient
def create_shortcut(cfg, name="ki-supply", args="", cli=False, print_only=False):
    exe_name = "ki-supply-cli" if cli else "ki-supply"
    target = shutil.which(exe_name) or _own_program(exe_name)
    if not target:
        raise ServiceError(f"'{exe_name}' komutu PATH'te bulunamadı; paketi kurduğunuz ortamdan çalıştırın.")
    name = "".join(ch for ch in str(name) if ch not in '\\/:*?"<>|').strip() or "ki-supply"
    return _write_shortcut(name, target, args, cli, print_only)


@lenient
def i18n_check(cfg):
    from . import i18n_check as chk
    files = chk.source_files()
    if not files:
        raise ServiceError("Kaynak dosyalar bulunamadı; bu komut kaynak kurulumunda (pip install -e .) çalışır.")
    gaps, problems = chk.find_gaps(files), chk.table_problems()
    bad = bool(gaps or problems["conflicts"] or problems["empty"] or problems["placeholders"])
    return {"gaps": gaps, "table": problems, "ok": not bad}


@lenient
def help_text(cfg, topic=None, lang="tr"):
    from . import helptext
    t = helptext.TOPIC_ALIASES.get((topic or "overview").lower(), (topic or "overview").lower())
    if t not in helptext.TOPICS:
        raise ServiceError("Bilinmeyen konu '" + t + "'. Konular: " + ", ".join(helptext.TOPICS))
    return {"topic": t, "text": helptext.pick(helptext.TOPICS[t], lang).format(version=__version__)}


# ---------------------------------------------------------------------------
# Yardımcılar (terminalden taşındı)
# ---------------------------------------------------------------------------
def _mask(key, value):
    if key in SECRET_KEYS:
        return "(ayarlı)" if value else "(boş)"
    return value


def _coerce(cfg, key, raw):
    cur = cfg.get(key)
    if isinstance(cur, bool):
        if raw.lower() in ("1", "true", "evet", "yes", "açık", "on"):
            return True
        if raw.lower() in ("0", "false", "hayır", "no", "kapalı", "off"):
            return False
        raise ServiceError(f"'{key}' için true ya da false ver.")
    if isinstance(cur, list):
        try:
            val = json.loads(raw)
        except ValueError:
            val = [x.strip() for x in raw.split(",") if x.strip()]
        if not isinstance(val, list):
            raise ServiceError(f"'{key}' bir liste olmalı (örn. Mouser,Digikey,LCSC,Farnell,TME).")
        return val
    return raw


def _writable_dir(path):
    p = Path(path)
    return p.is_dir() and os.access(p, os.W_OK)


def _code_info():
    """Çalışan paketin konumu ve (git deposundaysa) son commit: 'git pull'dan sonra sunucunun yeni kodu kullandığını doğrulamak için."""
    here = Path(__file__).resolve().parent
    commit = ""
    try:
        r = subprocess.run(["git", "-C", str(here), "log", "-1", "--format=%h %cd %s", "--date=short"], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=4)
        if r.returncode == 0 and r.stdout.strip():
            commit = "; commit: " + r.stdout.strip()[:100]
    except (OSError, subprocess.SubprocessError):
        pass
    editable = "" if (here.parent / ".git").exists() else " (git deposu değil: 'pip install .' kopyası olabilir; güncellemek için yeniden kur ya da 'pip install -e .')"
    return f"{here}{commit}{editable}"


def doctor_checks(cfg, online=False):
    """Kurulum denetimi: [{"check", "status": ok|uyarı|hata, "detail"}]."""
    import platform
    res = []

    def add(name, status, detail=""):
        res.append({"check": name, "status": status, "detail": detail})
    add("Sürüm", "ok", f"ki-supply {__version__}, Python {platform.python_version()}, {platform.system()}")
    add("Çalışan kod", "ok", _code_info())          # güncelleme sonrası eski kodun çalışıp çalışmadığı buradan anlaşılır
    cp = Path(core.CONFIG_PATH)
    if not cp.exists():
        add("Ayar dosyası", "uyarı", f"yok ({cp}); arayüzde Ayarlar'dan ya da 'ki-supply-cli config set' ile oluştur")
    else:
        try:
            json.loads(cp.read_text(encoding="utf-8"))
            add("Ayar dosyası", "ok", str(cp))
        except (OSError, ValueError) as e:
            add("Ayar dosyası", "hata", f"okunamadı ({cp}): {e}")
    lib = (cfg.get("library") or "").strip()
    if not lib:
        add("Sembol kütüphanesi", "uyarı", "ayarlanmamış (library)")
    elif Path(lib).exists():
        add("Sembol kütüphanesi", "ok", lib)
    elif _writable_dir(Path(lib).parent):
        add("Sembol kütüphanesi", "ok", f"{lib} (henüz yok, ilk parça eklenince oluşur)")
    else:
        add("Sembol kütüphanesi", "hata", f"klasörü yok ya da yazılamıyor: {lib}")
    for key, label in (("pretty_dir", "Footprint klasörü"), ("model_dir", "3D model klasörü")):
        v = (cfg.get(key) or "").strip()
        if not v:
            add(label, "uyarı", f"ayarlanmamış ({key})")
        elif _writable_dir(v):
            add(label, "ok", v)
        else:
            add(label, "hata" if Path(v).exists() else "uyarı", f"yok ya da yazılamıyor: {v}")
    for key, label in (("mouser_key", "Mouser anahtarı"), ("farnell_key", "Farnell anahtarı")):
        add(label, "ok" if cfg.get(key) else "uyarı", "ayarlı" if cfg.get(key) else "boş; bu distribütör atlanır")
    dk = bool(cfg.get("dk_id") and cfg.get("dk_secret"))
    add("Digi-Key anahtarı", "ok" if dk else "uyarı", "ayarlı" if dk else "boş (dk_id, dk_secret); bu distribütör atlanır")
    add("LCSC", "ok" if cfg.get("lcsc_enabled", True) else "uyarı", "açık (anahtar gerekmez)" if cfg.get("lcsc_enabled", True) else "kapalı")
    for mod, why in (("tkinter", "seçim pencereleri için"), ("openpyxl", "BOM dosyaları için"), ("PIL", "parça resimleri için"),
                     ("JLC2KiCadLib.JLC2KiCadLib", "EasyEDA footprint/3D indirme için"), ("shapely", "courtyard önerileri için"),
                     ("mcp", "MCP sunucusu için")):
        try:
            __import__(mod)
            add(f"Paket {mod.split('.')[0]}", "ok", why)
        except ImportError:
            add(f"Paket {mod.split('.')[0]}", "uyarı", f"yüklü değil ({why})")
    lm = Path.home() / ".lmstudio" / "mcp.json"
    if lm.exists():
        try:
            reg = "ki-supply" in (json.loads(lm.read_text(encoding="utf-8")).get("mcpServers") or {})
            add("LM Studio kaydı", "ok" if reg else "uyarı", "ki-supply kayıtlı" if reg else "kayıtlı değil: ki-supply-mcp --install")
        except (OSError, ValueError):
            add("LM Studio kaydı", "uyarı", f"{lm} okunamadı")
    else:
        add("LM Studio kaydı", "uyarı", "mcp.json bulunamadı (LM Studio yok ya da farklı uygulama)")
    if online:
        import requests
        for name, url in (("Mouser", "https://api.mouser.com"), ("Digi-Key", "https://api.digikey.com"),
                          ("Farnell", "https://api.element14.com"), ("LCSC", "https://wmsc.lcsc.com"),
                          ("PyPI", "https://pypi.org")):
            try:
                r = requests.get(url, timeout=6)
                add(f"Ağ {name}", "ok", f"ulaşıldı (HTTP {r.status_code})")
            except requests.RequestException as e:
                add(f"Ağ {name}", "hata", f"ulaşılamadı ({type(e).__name__})")
    return res


def list_backups(path):
    """Kütüphanenin yedekleri, yeniden eskiye: tek .bak (eski sürümlerden kalan zaman damgalılar da listelenir)."""
    import glob
    stamped = sorted(glob.glob(path + ".????????-??????.bak"), reverse=True)
    plain = [path + ".bak"] if os.path.exists(path + ".bak") else []
    return sorted(plain + stamped, key=os.path.getmtime, reverse=True)


def _symbol_count(p):
    try:
        return len(core.library_symbol_names(p))
    except Exception:  # noqa
        return None


def windows_shortcut_script(name, target, arguments, cli, icon=""):
    """PowerShell betiği: masaüstüne .lnk oluşturur (--cli: pencere açık kalsın diye cmd /k)."""
    def q(x):
        return x.replace("'", "''")
    if cli:
        tgt, arg = "cmd.exe", f'/k ""{target}" {arguments}"'.strip()
    else:
        tgt, arg = target, arguments
    return ("$d=[Environment]::GetFolderPath('Desktop'); "
            f"$s=(New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path $d '{q(name)}.lnk')); "
            f"$s.TargetPath='{q(tgt)}'; $s.Arguments='{q(arg)}'; $s.WorkingDirectory=$env:USERPROFILE; "
            + (f"$s.IconLocation='{q(icon)}'; " if icon else "") + "$s.Save(); "
            "Write-Output (Join-Path $d '" + q(name) + ".lnk')")


def linux_desktop_entry(name, target, arguments, cli, icon=""):
    exec_line = f'"{target}" {arguments}'.strip()
    return ("[Desktop Entry]\nType=Application\n" f"Name={name}\nExec={exec_line}\n"
            f"Terminal={'true' if cli else 'false'}\nCategories=Development;Science;Electronics;\n" + (f"Icon={icon}\n" if icon else ""))


def latest_pypi_version():
    import requests
    try:
        return requests.get("https://pypi.org/pypi/ki-supply/json", timeout=8).json()["info"]["version"]
    except (requests.RequestException, ValueError, KeyError) as e:
        raise ServiceError(f"PyPI'a ulaşılamadı ({type(e).__name__}); internet erişimini kontrol et.")


def _ver(v):
    out = []
    for part in v.split("."):
        digits = "".join(ch for ch in part if ch.isdigit())
        out.append(int(digits) if digits else 0)
    return tuple(out)


# ---------------------------------------------------------------------------
# Excel komut seti (04.12.2026): status, clear-stage, select, list-distributors, select-active-lib,
# get-lib-path, set-lib-path, configure, validate-lib, alan silme ve görünürlük
# ---------------------------------------------------------------------------
DISTRIBUTOR_KEYS = (("Mouser", ("mouser_key",)), ("Digi-Key", ("dk_id", "dk_secret")), ("Farnell", ("farnell_key",)),
                    ("TME", ("tme_token", "tme_secret")))
KICAD_CORE_FIELDS = ("Reference", "Value", "Footprint", "Datasheet")


def _mode():
    """Etkin kütüphane modu: yerel klasör seçiliyse LOCAL, değilse DEFAULT."""
    return "LOCAL" if (state.load().get("active_project") or "").strip() else "DEFAULT"


@lenient
def list_distributors(cfg):
    """Distribütörler ve API durumu (anahtar değerleri gösterilmez): Configured / Unconfigured. LCSC anahtarsız çalışır."""
    cfg = core.load_config()
    rows = []
    for name, keys in DISTRIBUTOR_KEYS:
        have = [k for k in keys if (cfg.get(k) or "").strip()]
        status = "Configured" if len(have) == len(keys) else "Unconfigured"
        row = {"distributor": name, "status": status, "keys": list(keys)}
        if have and len(have) != len(keys):
            missing = ", ".join(k for k in keys if k not in have)
            row["note"] = f"Eksik anahtar: {missing}"
        rows.append(row)
    rows.append({"distributor": "LCSC", "status": "Configured" if cfg.get("lcsc_enabled", True) else "Disabled", "keys": [],
                 "note": "Anahtar gerekmez (web araması)."})
    return {"distributors": rows,
            "note": "Kimlik doğrulama hatası ancak gerçek sorguda görülür (doctor --online). Anahtarları girmek için: configure"}


def _selected(st=None):
    st = st if st is not None else state.load()
    sel = st.get("selected_component")
    return sel if isinstance(sel, dict) and sel.get("symbol") else None


@lenient
def status(cfg):
    """Oturum durumu: etkin kütüphane (LOCAL/DEFAULT, yol), bellekteki parça (staged_item), seçili bileşen, distribütörler."""
    st = state.load()
    try:
        lib = service.resolve_library(effective_cfg(False, strict=False), None)
    except ServiceError:
        lib = ""
    staged = st.get("last_part") if isinstance(st.get("last_part"), dict) and st["last_part"].get("mpn") else None
    o = {"library_mode": _mode(), "library": lib or None, "active": current_target(),
         "staged_item": staged, "selected_component": _selected(st),
         "distributors": [{"distributor": r["distributor"], "status": r["status"]} for r in list_distributors(None)["distributors"]]}
    if not lib:
        o["note"] = "Kütüphane yolu atanmamış: libraries > DEFAULT > d"
    return o


def drop_staged():
    """Bellekteki aranan parçayı bırakır (seçili bileşene dokunmaz)."""
    st = state.load()
    st.pop("last_part", None)
    state.save(st)
    try:
        os.remove(state._part_path())
    except OSError:
        pass


@needs_library
def write_staged(cfg, symbol, library=None, dry_run=False, mpn=None, overwrite=False):
    """Bellekteki aranan parçayı (staged; mpn verilmezse sonuncusu) VAR OLAN bir sembole yazar (search sonrası 'b = seçili bileşene yaz').
    Distribütöre yeniden sorulmaz; yalnız boş alanlar ve yuvalar dolar. Yazılınca parça bellekten çıkar."""
    mpn = mpn or (state.load().get("last_part") or {}).get("mpn")
    res = state.load_part(mpn, max_age=None) if mpn else None
    if not res:
        raise ServiceError("Bellekte parça yok; önce search ile ara.")
    res = service.strip_excluded(cfg, res)
    ref = resolve_ref(cfg, library, symbol)
    before = service.read_symbol(cfg, ref, library)
    r = service.write_res_to_symbol(cfg, ref, res, library, not dry_run, overwrite)
    new_name = _staged_name(cfg, res, before)
    if (r.get("priority") or {}).get("policy") == "keep":
        new_name = None                                    # daha düşük öncelikli distribütör: ad da değişmez
    if r.get("mpn_mismatch") and not overwrite:
        new_name = None                                    # başka bir parça: üstüne yazma onaylanmadan ad da değişmez
    if new_name and new_name != r["symbol"]:
        info = {"from": r["symbol"], "to": new_name}
        if dry_run:
            info["applied"] = False
        else:
            try:
                rn = rename_symbol(cfg, r["symbol"], new_name, library)
                info.update(applied=True, warning=rn.get("warning"))
                r["symbol"] = new_name
            except ServiceError as e:
                info.update(applied=False, reason=str(e))
        r["rename"] = info
    if r.get("written") or (r.get("rename") or {}).get("applied"):
        state.drop_part(mpn)
    return dict(r, part=mpn)


@lenient
def list_memory(cfg):
    """Bellekte biriken (search ile bulunmuş, henüz yazılmamış) parçalar, en yenisi başta."""
    rows = state.staged_parts()
    return {"count": len(rows), "parts": [{"n": i, "mpn": r["mpn"], "found_in": r["found_in"],
                                             "age_minutes": int(max(0, time.time() - r["time"]) // 60)} for i, r in enumerate(rows, 1)],
            **({"note": "Bellek boş; önce search."} if not rows else {})}


def _memory_part(part):
    """part: bellekteki parça numarası ya da list_memory sıra numarası; boşsa en son aranan."""
    rows = state.staged_parts()
    if not rows:
        raise ServiceError("Bellek boş; önce search ile ara.")
    p = str(part or "").strip()
    if not p:
        lp = (state.load().get("last_part") or {}).get("mpn")
        return lp if lp and any(core.norm(r["mpn"]) == core.norm(lp) for r in rows) else rows[0]["mpn"]
    if p.isdigit() and 1 <= int(p) <= len(rows) and not any(core.norm(r["mpn"]) == core.norm(p) for r in rows):
        return rows[int(p) - 1]["mpn"]
    hit = next((r["mpn"] for r in rows if core.norm(r["mpn"]) == core.norm(p)), None)
    if not hit:
        raise ServiceError(f"Bellekte '{p}' yok. Bellektekiler için: add-from-memory --list")
    return hit


@needs_library
def add_from_memory(cfg, symbol=None, part=None, library=None, dry_run=False, overwrite=False, on_mismatch="skip"):
    """Bellekte biriken parçayı yazar: symbol (ID/ad) verilmişse o bileşene (boş alanlar; overwrite=True: dolu alanlar da), verilmemişse
    seçili bileşene (select/init), o da yoksa yeni bileşen olarak kütüphaneye. Distribütöre sorulmaz."""
    mpn = _memory_part(part)
    target, skipped = symbol, ""
    if not target:
        sel = _selected()
        if sel:
            try:                                            # seçim başka bir kütüphanede kalmış olabilir (kütüphane değiştirilmiş)
                service.resolve_library(cfg, sel.get("library"))
                target, library = sel["symbol"], library or sel.get("library")
            except ServiceError:
                skipped = f"Seçili bileşen ({sel['symbol']}) başka bir kütüphanede olduğu için kullanılmadı."
    if target:
        return dict(write_staged(cfg, target, library, dry_run, mpn, overwrite), mode="bileşene")
    o = add_parts(cfg, [mpn], library, dry_run=dry_run, staged_only=True, on_mismatch=on_mismatch)
    if skipped:
        o = dict(o, notes=[skipped] + list(o.get("notes") or []))
    return dict(o, mode="yeni bileşen", part=mpn)


_RES_KEY = {"Mouser": "mouser", "Digikey": "dk", "Farnell": "farnell", "LCSC": "lcsc", "TME": "tme"}


def _staged_name(cfg, res, before):
    """b ile yazarken sembol adı: ad kaynağı (name_source, en yüksek öncelik) distribütörün verisi geldiyse ad HER ZAMAN ondan (önceki adı ezer).
    Gelmediyse: bileşende o distribütörün yuvası doluysa ad sabit kalır; değilse ad gelen (bireysel) distribütörün kaydından. Custom: değişmez."""
    high = core.name_source(cfg)
    if high == core.CUSTOM_NAME:
        return None
    order = core.dist_order(cfg)
    if res.get(_RES_KEY.get(high, "")):
        return core.sanitize_name(core.build_values(res, order, high)[0]) or None
    f = before.get("fields") or {}
    if any(core.canon_dist(f.get(sl[0], "")) == high and (f.get(sl[1]) or f.get(sl[2])) for sl in core.DIST_SLOTS):
        return None                                       # ad öncelikli distribütörden gelmiş: sabit
    src = next((d for d in order if res.get(_RES_KEY.get(d, ""))), None)
    return core.sanitize_name(core.build_values(res, order, src)[0]) if src else None


@lenient
def clear_stage(cfg):
    """Bellekteki aramayı (staged_item) ve seçili bileşeni temizler; kütüphane dosyalarına dokunmaz."""
    st = state.load()
    had = {"staged_item": bool(st.pop("last_part", None)), "selected_component": bool(st.pop("selected_component", None))}
    state.save(st)
    try:
        os.remove(state._part_path())
    except OSError:
        pass
    return {"cleared": had, "message": "Bellek temizlendi; kütüphane dosyalarına dokunulmadı."}


@needs_library
def select_symbol(cfg, query=None, library=None):
    """Kütüphanedeki bir bileşeni seçer (selected_component): sonraki add --distributor, add --model, get, set ID'siz çalışır.
    query boşsa seçili bileşeni gösterir."""
    if not str(query or "").strip():
        return {"selected_component": _selected()}
    r = service.read_symbol(cfg, resolve_ref(cfg, library, query), library)
    st = state.load()
    ident = next((i for i, n in _rows(cfg, library, st)[1] if n == r["symbol"]), None)
    st["selected_component"] = {"id": ident, "symbol": r["symbol"], "library": r["library"]}
    state.save(st)
    return {"library": r["library"], "selected_component": st["selected_component"],
            "next": "Bundan sonra ID yazmadan: get, set ALAN DEĞER, add_model; search sonrası b = bu bileşene yaz. Bırakmak için: clear-stage"}


def selected_ref(cfg, library=None):
    """Seçili bileşenin adı (etkin kütüphanedeyse); yoksa None."""
    sel = _selected()
    if not sel:
        return None
    try:
        path = service.resolve_library(cfg, library)
    except ServiceError:
        return None
    return sel["symbol"] if state._same_folder(path, sel.get("library") or "") else None


@lenient
def select_active_library(cfg, mode=None, path=None, name=None):
    """Etkin kütüphaneyi LOCAL ya da DEFAULT yapar. Yolu tanımlı olanın yolunu EZMEZ; tanımsızsa path gerekir.
    DEFAULT'a geçince yerel yol unutulmaz (sonra local ile geri dönülür)."""
    m = str(mode or "").strip().lower()
    if not m:
        return {"library_mode": _mode(), "active": current_target(),
                "local_library_path": _local_folder(), "default_library_path": (core.load_config().get("default_project") or "").strip() or None,
                "note": "Geçmek için: libraries > e"}
    if m not in ("local", "default", "yerel", "varsayılan", "varsayilan"):
        raise ServiceError("Kütüphane modu 'local' ya da 'default' olmalı.")
    st = state.load()
    if m in ("default", "varsayılan", "varsayilan"):
        if not (core.load_config().get("default_project") or core.load_config().get("library") or "").strip() and not path:
            raise ServiceError("DEFAULT kütüphane yolu tanımlı değil: libraries > DEFAULT > d")
        if path:
            set_default_library_path(None, path, name)
        local = (st.get("active_project") or "").strip()
        if local:
            st["saved_local_project"] = {"folder": local, "name": st.get("active_project_name") or "",
                                         "trusted": bool(st.get("active_project_trusted"))}
            for k in ("active_project", "active_project_name", "active_project_trusted"):
                st.pop(k, None)
            state.save(st)
        return {"library_mode": "DEFAULT", "active": current_target(), "message": "Etkin kütüphane: DEFAULT."}
    if (st.get("active_project") or "").strip():
        return {"library_mode": "LOCAL", "active": current_target(), "message": "Etkin kütüphane zaten LOCAL."}
    saved = st.get("saved_local_project") if isinstance(st.get("saved_local_project"), dict) else None
    if saved and saved.get("folder") and not path:
        set_local_library_path(None, saved["folder"], saved.get("name") or None, bool(saved.get("trusted")))
    elif path:
        set_local_library_path(None, path, name)
    else:
        raise ServiceError("LOCAL kütüphane yolu tanımlı değil: libraries > LOCAL > d")
    return {"library_mode": "LOCAL", "active": current_target(), "message": "Etkin kütüphane: LOCAL."}


def _local_folder():
    st = state.load()
    local = (st.get("active_project") or "").strip()
    if local:
        return local
    saved = st.get("saved_local_project")
    return (saved.get("folder") or None) if isinstance(saved, dict) else None


@lenient
def get_library_path(cfg, which="all"):
    """LOCAL ve/veya DEFAULT kütüphane yolları."""
    w = str(which or "all").strip().lower()
    if w not in ("all", "local", "default"):
        raise ServiceError("Seçenek: local, default ya da all.")
    o = {"library_mode": _mode()}
    if w in ("all", "default"):
        d = get_default_library_path(None)
        o["default"] = d.get("default_library_path")
    if w in ("all", "local"):
        o["local"] = _local_folder()
    if w == "local" and not o.get("local"):
        o["note"] = "LOCAL yol tanımlı değil: libraries > LOCAL > d"
    return o


@lenient
def set_library_path(cfg, which, folder, name=None, overwrite=False):
    """LOCAL ya da DEFAULT kütüphane yolunu atar. Yol zaten tanımlıysa overwrite=True olmadan değiştirmez."""
    w = str(which or "").strip().lower()
    if w not in ("local", "default"):
        raise ServiceError("İlk değer 'local' ya da 'default' olmalı.")
    if not str(folder or "").strip():
        raise ServiceError("Klasör yolu gerekli.")
    current = _local_folder() if w == "local" else (core.load_config().get("default_project") or "").strip() or None
    if current and not state._same_folder(current, folder) and not overwrite:
        raise ServiceError(f"{w.upper()} yolu zaten tanımlı ({current}). Değiştirmek için --overwrite (MCP: overwrite=true).")
    if w == "default":
        return dict(set_default_library_path(None, folder, name), library_mode=_mode())
    st = state.load()
    st.pop("saved_local_project", None)
    state.save(st)
    return dict(set_local_library_path(None, folder, name), library_mode=_mode())


CONFIGURE_FIELDS = (                           # configure: terminalde sorulan ayarlar (sıra = soru sırası)
    ("mouser_key", "Mouser API anahtarı", True), ("dk_id", "Digi-Key client_id", True), ("dk_secret", "Digi-Key client_secret", True),
    ("farnell_key", "Farnell API anahtarı", True), ("farnell_store", "Farnell mağazası (örn. de.farnell.com)", False),
    ("tme_token", "TME API token", True), ("tme_secret", "TME app secret", True),
    ("dk_site", "Digi-Key ülke kodu (örn. DE)", False), ("mouser_site", "Mouser sitesi (örn. www.mouser.de)", False),
    ("currency", "Para birimi (örn. EUR)", False), ("dist_order", "Distribütör öncelik sırası (virgülle, 5'i de)", False),
    ("name_source", "Sembol adı kaynağı (Digikey, Mouser, Farnell, LCSC, TME ya da Custom)", False), ("lang", "Dil (tr, en, de)", False))
PLACEHOLDER = "XXXXX"


@lenient
def configure_distributors(cfg, distributor=None):
    """configure: ayarların durumu (anahtar değerleri GÖSTERİLMEZ: '(ayarlı)' ya da 'XXXXX' = eksik). Değerler terminalde sorulur
    (configure_save); MCP'de anahtar istenmez ve yazılmaz."""
    cfg = core.load_config()
    rows = []
    for key, label, secret in CONFIGURE_FIELDS:
        v = cfg.get(key)
        missing = not (", ".join(v) if isinstance(v, list) else str(v or "")).strip()
        shown = PLACEHOLDER if missing else ("(ayarlı)" if secret else (", ".join(v) if isinstance(v, list) else str(v)))
        rows.append({"key": key, "label": label, "secret": secret, "missing": missing, "value": shown})
    return {"settings_file": core.CONFIG_PATH, "fields": rows, "missing": [r["key"] for r in rows if r["missing"]],
            "distributors": list_distributors(None)["distributors"],
            "note": "Eksik (XXXXX) ayarları girmek için terminalde: ki-supply-cli configure (ok tuşlarıyla seç, Enter ile gir). API anahtarlarını sohbette ya da MCP'de paylaşma."}


def configure_check(key, raw):
    """configure'da girilen değeri denetleyip kaydedilecek biçime çevirir; geçersizse ServiceError."""
    raw = str(raw or "").strip()
    if key == "dist_order":
        names = [core.canon_dist(x) for x in re.split(r"[\s,;]+", raw) if x.strip()]
        if None in names or sorted(set(names)) != sorted(core.DIST_NAMES) or len(names) != len(core.DIST_NAMES):
            raise ServiceError("Sıra beş distribütörü birer kez içermeli: Digikey, Mouser, Farnell, LCSC, TME (virgülle).")
        return names
    if key == "name_source":
        if raw.lower() in ("custom", "özel", "ozel"):
            return core.CUSTOM_NAME
        n = core.canon_dist(raw)
        if not n:
            raise ServiceError("Ad kaynağı: Digikey, Mouser, Farnell, LCSC, TME ya da Custom.")
        return n
    if key == "lang" and raw not in ("tr", "en", "de"):
        raise ServiceError("Dil: tr, en ya da de.")
    if raw.upper() == PLACEHOLDER:
        raise ServiceError("XXXXX bir değer değil; boş bırakmak için Enter.")
    return raw


@lenient
def configure_save(cfg, changes):
    """configure: denetlenmiş değişiklikleri ayar dosyasına yazar. Digi-Key için client_id ve client_secret birlikte gerekir.
    Dönüş: değişen anahtarlar (gizli olanların değeri gösterilmez)."""
    saved = _read_saved()
    merged = dict(core.load_config(), **changes)
    if bool(str(merged.get("dk_id") or "").strip()) != bool(str(merged.get("dk_secret") or "").strip()):
        raise ServiceError("Digi-Key için client_id ve client_secret birlikte gerekir; hiçbir şey kaydedilmedi.")
    if not changes:
        return {"changed": [], "message": "Değişiklik yok."}
    saved.update(changes)
    core.save_config(saved)
    secret = {k for k, _l, s in CONFIGURE_FIELDS if s}
    return {"changed": [{"key": k, "value": "(ayarlı)" if k in secret else (", ".join(v) if isinstance(v, list) else v)}
                        for k, v in changes.items()], "settings_file": core.CONFIG_PATH, "distributors": list_distributors(None)["distributors"]}


@needs_library
def validate_library(cfg, library=None):
    """Kütüphane dosyasını denetler: S-ifadesi yapısı, aynı adlı sembol, zorunlu KiCad alanları, extends hedefi."""
    path = service.resolve_library(cfg, library)
    text = service._read_library(path)
    errors, warnings = [], []
    try:
        root = core.parse_sexpr(text)
    except ValueError as e:
        return {"library": path, "ok": False, "errors": [f"Sözdizimi: {e}"], "warnings": [], "symbols": 0}
    if not core.is_node(root, "kicad_symbol_lib"):
        errors.append("Kök düğüm kicad_symbol_lib değil.")
    syms = core.top_symbols(root)
    names = [str(s[1]) for s in syms]
    seen = set()
    for n in names:
        if n in seen:
            errors.append(f"Aynı adlı sembol birden çok kez: {n}")
        seen.add(n)
    for s in syms:
        n = str(s[1])
        props = core._prop_nodes(s)
        miss = [f for f in KICAD_CORE_FIELDS if f not in props]
        if miss and not any(core.is_node(c, "extends") for c in s):
            errors.append(f"{n}: zorunlu alan yok: {', '.join(miss)}")
        for c in s:
            if core.is_node(c, "extends") and len(c) > 1 and str(c[1]) not in seen | set(names):
                errors.append(f"{n}: extends hedefi yok: {c[1]}")
        if "Footprint" in props and not str(props["Footprint"][2]).strip():
            warnings.append(f"{n}: Footprint alanı boş")
    return {"library": path, "ok": not errors, "symbols": len(syms), "errors": errors, "warnings": warnings}


@needs_library
def remove_field(cfg, query, field, library=None, dry_run=False):
    """Sembolden özel (kullanıcının eklediği) bir alanı siler. KiCad zorunlu alanları ve ki-supply'ın 25 alanı silinmez
    (boşaltmak için: set ... \"\")."""
    return service.remove_field(cfg, resolve_ref(cfg, library, query), field, library, not dry_run)
