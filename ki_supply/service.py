# -*- coding: utf-8 -*-
"""MCP sunucusunun kullandığı arayüzsüz işlevler: arama, önizleme, yazma.

Hatalar `ServiceError` ile tek cümle olarak döner (yerel modeller için kısa tutulur).
Pencere açılmaz: seçim gereken yerlerde varsayılan seçim uygulanır, farklar önizlemede bilgi olarak döner."""

import contextlib
import functools
import concurrent.futures
import json
import os
import re
import shutil
import sys
import tempfile
import time
import traceback
from pathlib import Path

from . import core


class ServiceError(Exception):
    pass


class ChoiceNeeded(ServiceError, core.PassThrough):
    """LCSC'de birden çok ürün eşleşti ve kullanıcıya sorulamadı (MCP, betik): adaylar `candidates` içinde."""

    def __init__(self, candidates, wanted=""):
        def mark(c):
            return " [numara farklı]" if wanted and _strict_mpn(c["mpn"]) != _strict_mpn(wanted) else ""
        codes = "; ".join(f"{c['lcsc']} ({c['manufacturer']} {c['mpn']}){mark(c)}" for c in candidates[:6])
        super().__init__(f"LCSC'de birden çok ürün eşleşti; birini lcsc=KOD ile belirt: {codes}. "
                         "Seçimi kullanıcıya sor; hiçbiri istenen parça değilse LCSC'yi atla: skip=lcsc.")
        self.candidates = candidates


class ChoiceError(ServiceError, core.PassThrough):
    """Seçim iptal edildi ya da verilen LCSC kodu listede yok: arama hata yakalayıcılarından geçer."""


def _lcsc_candidate(line):
    f = [x.strip() for x in str(line).split("|")]
    f += [""] * (5 - len(f))
    return {"lcsc": f[2], "manufacturer": f[0], "mpn": f[1], "stock": f[3].replace("stok", "").strip(), "description": f[4]}


_DIST_MODE = {"mouser": "Mouser no", "digikey": "Digi-Key no", "farnell": "Farnell no", "lcsc": "LCSC no", "tme": "Otomatik"}
_DIST_ONLY = {"mouser": "mouser", "digikey": "dk", "farnell": "farnell", "lcsc": "lcsc", "tme": "tme"}   # core.search_part(only=...) anahtarı
_DIST_LABEL = {"mouser": "Mouser", "digikey": "Digi-Key", "farnell": "Farnell", "lcsc": "LCSC", "tme": "TME"}


OVERWRITE_KINDS = ("symbol", "footprint", "model")


def parse_overwrite(value):
    """Üstüne yazılacak dosya türleri: 'symbol', 'footprint', 'model' ya da 'all' (liste ya da virgüllü metin).
    Dönüş: küme. Boş = var olan dosyalar korunur."""
    if not value:
        return frozenset()
    items = value.replace(";", ",").split(",") if isinstance(value, str) else list(value)
    out = set()
    for v in items:
        v = str(v).strip().lower()
        if not v:
            continue
        if v == "all":
            out |= set(OVERWRITE_KINDS)
        elif v in OVERWRITE_KINDS:
            out.add(v)
        else:
            raise ServiceError("overwrite şunlardan biri olmalı: symbol, footprint, model, all.")
    return frozenset(out)


def dist_key(distributor):
    """Distribütör adını ('Digi-Key', 'digikey', 'Mouser'...) mouser/digikey/farnell/lcsc/tme anahtarına çevirir."""
    key = (distributor or "").lower().replace("-", "").replace(" ", "")
    if distributor and key not in _DIST_MODE:
        raise ServiceError("distributor şunlardan biri olmalı: mouser, digikey, farnell, lcsc, tme.")
    return key
# only / skip: tek işlem için distribütör seçimi. Dışarıda kalanın anahtarı bu çağrının ayarından düşülür, böylece hiçbir yolda sorgulanmaz.
_DIST_OFF = {"mouser": {"mouser_key": ""}, "digikey": {"dk_id": "", "dk_secret": ""}, "farnell": {"farnell_key": ""},
             "lcsc": {"lcsc_enabled": False}, "tme": {"tme_token": "", "tme_secret": ""}}


def select_dists(cfg, only=None, skip=None):
    """only/skip: 'digikey,mouser' gibi. Dönüş: yalnız izin verilen distribütörleri sorgulayan ayar (kayda yazılmaz)."""
    def keys(text):
        return {dist_key(x) for x in re.split(r"[,; ]+", str(text or "")) if x}
    only, skip = keys(only), keys(skip)
    if not only and not skip:
        return cfg
    allow = (only or set(_DIST_OFF)) - skip
    if not allow:
        raise ServiceError("Seçime göre sorgulanacak distribütör kalmadı (only / skip).")
    out = dict(cfg, _allow=sorted(allow))
    for k, off in _DIST_OFF.items():
        if k not in allow:
            out.update(off)
    return out


def strip_excluded(cfg, res):
    """Bellekteki arama sonucundan bu işlemde dışarıda bırakılan distribütörleri çıkarır."""
    if not res or not cfg.get("_allow"):
        return res
    out = dict(res)
    for k in _DIST_OFF:
        if k not in cfg["_allow"]:
            out["dk" if k == "digikey" else k] = None
    if not any(out.get(k) for k in ("mouser", "dk", "farnell", "lcsc", "tme")):
        raise ServiceError("Bellekteki parçada seçilen distribütörlerin verisi yok; aynı seçimle yeniden ara.")
    return out


# ---------------------------------------------------------------------------
# Parça belgeleri: GUI'deki "Kütüphaneye kaydet" ile aynı iki dosya (<model klasörü>/<sembol>.txt ve .jpg)
# ---------------------------------------------------------------------------
IMAGES = {}                                 # adres -> (zaman, içerik ya da None): aramada indirilen resim kayıtta yeniden istenmez
IMAGE_KEEP, IMAGE_SECONDS = 40, 600


def _image_bytes(url):
    held = IMAGES.get(url)
    if held and time.monotonic() - held[0] < IMAGE_SECONDS:
        return held[1]
    data = None
    try:
        r = core.requests.get(url, timeout=15, headers={"User-Agent": core.HTTP_UA, "Accept": core.IMAGE_ACCEPT})
        if r.status_code == 200 and r.content:
            data = r.content
    except Exception:  # noqa
        core.log_error(f"Resim alınamadı: {url}\n" + traceback.format_exc())
    IMAGES[url] = (time.monotonic(), data)          # alınamayan da hatırlanır: her adımda 15 sn beklenmez
    for old in list(IMAGES)[:-IMAGE_KEEP]:
        IMAGES.pop(old, None)
    return data


def _part_image(res, order):
    """İlk indirilebilen parça resmi (PIL.Image) ya da None."""
    cands = core.image_candidates(res, order)
    if not cands:
        return None
    try:
        import io
        from PIL import Image
    except ImportError:
        return None
    for _small, url, _src in cands:
        data = _image_bytes(url)
        if data is None:
            continue
        try:
            im = Image.open(io.BytesIO(data))
            im.load()
            return im
        except Exception:  # noqa
            core.log_error(f"Resim alınamadı: {url}\n" + traceback.format_exc())
    return None


def docs_note(cfg, res):
    """GUI'deki panelin başına eklenen footprint satırı; kayıttan ÖNCE hesaplanır (GUI'de de arama anındadır)."""
    try:
        pdir = (cfg.get("pretty_dir") or "").strip()
        tkey = core.build_values(res, core.dist_order(cfg), core.name_source(cfg))[2]
        ranked, sure = core.match_footprints(res, tkey, core.list_footprints(pdir))
        return core.footprint_note(pdir, sure, ranked)
    except Exception:  # noqa
        return ""


def save_part_photo(cfg, mdir, symbol, res):
    """Parça resmini yazar. Kayıtlı resmin üzerine yalnız ilk sıradaki distribütörün resmi yazılır. Yazıldıysa True."""
    from . import ops
    order = core.dist_order(cfg)
    if ops.part_image_path(mdir, symbol):
        first = core.IMAGE_KEYS[next(n for n in order if n != "LCSC")]
        res = {first: (res or {}).get(first)}
    img = _part_image(res, order)
    return bool(img is not None and ops.save_part_image(mdir, symbol, img))


def save_part_docs(cfg, symbol, res, note=None):
    """Dönüş: çıktıya eklenecek satırlar. Yazılamaması parçanın eklenmesini bozmaz."""
    from . import ops
    mdir = (cfg.get("model_dir") or "").strip()
    if not mdir or not symbol or not res:
        return []
    try:
        done = []
        note = docs_note(cfg, res) if note is None else note
        shown = dict(res, notes=([note] if note else []) + list(res.get("notes") or []))
        if ops.save_part_info(mdir, symbol, core.info_text(shown, (cfg.get("currency") or "").strip())):
            done.append("Stok ve teknik bilgi kaydedildi.")
        kept = bool(ops.part_image_path(mdir, symbol))
        if save_part_photo(cfg, mdir, symbol, res):
            done.append("Parça resmi kaydedildi.")
        else:
            done.append("Kayıtlı parça resmi korundu." if kept else "Parça resmi kaydedilemedi.")
        return done
    except Exception:  # noqa
        core.log_error("Parça belgeleri yazılamadı:\n" + traceback.format_exc())
        return ["Parça bilgisi dosyası yazılamadı."]


def refresh_part_docs(cfg, symbol, library):
    """Var olan sembole yuva eklendi: belgeler parçanın üretici numarasıyla yeniden aranıp yazılır."""
    try:
        fields = read_symbol(cfg, symbol, library)["fields"]
        mpn = next((fields[sl[2]] for sl in core.DIST_SLOTS if fields.get(sl[2])), "")
        return save_part_docs(cfg, symbol, _search(cfg, mpn)) if mpn else []
    except ServiceError as e:
        return [f"Parça bilgisi dosyası yazılamadı: {e}"]


EASYEDA_TIMEOUT = 90


last_result = None         # son arama sonucu (terminal, add için yeniden aramamak üzere saklar)
status_hook = None         # ki-supply-cli: çalışan adımın adını dönen göstergeye iletir (metin) -> None
confirm_handler = None      # ki-supply-cli add: (başlık, metin, distribütör ayrıntıları) -> True ise kullanıcı onayladı
merge_handler = None        # ki-supply-cli: (ekrandaki parça no, yeni parça no) -> True (birleştir) | False (yeni parça başlasın). None: farklı numarada birleştirme yok
easyeda_handler = None      # ki-supply-cli add: (LCSC no, sembol adı) -> True (indir) | False (yalnız metin alanları) | None (iptal)
rename_handler = None       # ki-supply-cli: (eski ad, yeni ad, varsayılan) -> True (sembolü yeniden adlandır) | False; None: sorulamaz (MCP, betik) = adlandırılmaz
name_handler = None         # ki-supply-cli: (önerilen ad) -> kullanıcının yazdığı sembol adı (name_source = Custom iken yeni parçada sorulur)
lcsc_slot_handler = None    # ki-supply-cli: (LCSC no, sembol adı) -> True (LCSC verisi distribütör yuvasına da girilsin) | False | None (iptal = False)
lcsc_search_handler = None  # ki-supply-cli: (sembol adı, üretici no) -> hiç distribütörü olmayan sembolde model için LCSC araması:
                            #   True (ara, LCSC yuvasına da ekle) | False (ara, yalnız model) | None (iptal)
choose_handler = None       # ki-supply-cli: (başlık, satırlar) -> seçilen sıra ya da None (iptal); LCSC'de çok eşleşmede sorar


class HeadlessUI:
    """core.SaveFlow'un beklediği arayüz; diyalog yerine varsayılan seçimler."""

    def __init__(self, cfg, tkey="", duplicate="skip", overwrite=()):
        self.cfg, self.tkey, self.duplicate = cfg, tkey, duplicate
        self.overwrite = frozenset(overwrite or ())      # dosya bazında: symbol / footprint / model
        self.kept = {}                      # üstüne yazılmadan korunan dosyalar: tür -> açıklama
        self.warnings, self.log, self.body_ref = [], [], None
        self.details = []
        self.mismatch_ok = False            # on_mismatch="add": numara/pin farkı sorusuna önceden "evet"

    def log_write(self, text, tag=None):
        self.log.append(str(text))

    def set_status(self, text):
        self.log.append(str(text))
        if status_hook is not None:
            status_hook(str(text))

    def conflict_dialog(self, rows):
        """Çakışmalarda varsayılan seçim; sembol çakışması için `duplicate` ilkesi: skip | new_name | overwrite."""
        out = {}
        for r in rows:
            choice = r["default"]
            if r["key"] == "sym":
                want = {"skip": "Atla (kaydetme)", "overwrite": "Üzerine yaz", "new_name": "Yeni adla ekle"}.get(
                    self.duplicate, "Atla (kaydetme)")
                if "symbol" in self.overwrite:
                    want = "Üzerine yaz"
                choice = want if want in r["options"] else "Atla (kaydetme)"
            elif r["key"] == "fp":
                # Dosya bazında karar: istenmedikçe var olan footprint korunur (yeni adla kopya açılmaz)
                choice = "Üzerine yaz" if "footprint" in self.overwrite else "Mevcut olanı kullan"
                if choice != "Üzerine yaz":
                    self.kept["footprint"] = r["old"]
            elif r["key"] == "3d":
                choice = "Üzerine yaz" if "model" in self.overwrite else "Mevcut olanı kullan"
                if choice != "Üzerine yaz":
                    self.kept["model"] = r["old"]
            out[r["key"]] = choice
        return out

    def fp_match_dialog(self, new_name, new_text, cands, dl_dims=None):
        return None             # indirilen footprint kullanılır; ad çakışması conflict_dialog varsayılanına kalır

    def courtyard_dialog(self, fp_name, r):
        d = self.cfg.get("crt_density", "orta")
        d = d if d in core.DENSITY_KEYS else "orta"
        return {"density": None if r["status"] == "ok" else d, "attr": bool(r["attr_new"])}

    def silk_dialog(self, fp_name, r, sk, default):
        """Silkscreen sorunu: terminalde/MCP'de sorulmaz, güvenli varsayılan uygulanır (gelen silk korunur, pad'e değen çizgiler kesilir)."""
        return default if self.cfg.get("silk_auto", True) else None

    def need_shapely(self):
        return bool(core._shapely())

    def current_gfx(self):
        core.ensure_templates()
        return core.load_template_gfx(self.tkey)

    def fp_paths(self):
        return {k: (self.cfg.get(k) or "").strip() for k in ("pretty_dir", "model_dir", "model_var", "project_root")}

    def confirm(self, title, text):
        """Riskli adım: terminalde kullanıcıya sorulur (confirm_handler); sorulamazsa (MCP, betik) eklenmez ve nedeni
        tam metinle (numaralar dahil) bildirilir."""
        if confirm_handler is not None and confirm_handler(title, text, self.details) is True:
            return True
        if self.mismatch_ok:
            return True
        lines = [ln.strip() for ln in (text or "").splitlines()
                 if ln.strip() and not ln.strip().endswith(("Kaydedilsin mi?", "kaydedilsin mi?"))]
        msg = f"{title}: " + " | ".join(lines)
        if msg not in self.warnings:
            self.warnings.append(msg)
        return False

    def error(self, title, text):
        self.warnings.append(f"{title}: {text}")

    def set_footprint(self, value):
        pass

    def set_name(self, name):
        pass


# ---------------------------------------------------------------------------
# Arama
# ---------------------------------------------------------------------------
def _api(cfg):
    return core.Api(cfg)


def res_api_ok(cfg, name):
    """Bu distribütör ayarlı (anahtar/bilgi var) mı? Eklenirken sorgulanmış sayılır."""
    return bool(getattr(_api(cfg), name)())


def _status(text):
    if status_hook is not None:
        status_hook(str(text))


# ---------------------------------------------------------------------------
# Tek sembole yalnız AYNI numara (+ gibi ekler dahil). Üretici farkı engel değildir (Adem kararı, 08.12.2026): yazılır ve uyarılır
# ---------------------------------------------------------------------------
_MFR_GROUPS = (("ti", "texasinstruments"), ("st", "stmicroelectronics"), ("onsemi", "onsemiconductor", "on", "fairchild"),
               ("analogdevices", "adi", "analog", "maxim", "maximintegrated", "linear", "lineartechnology"), ("microchip", "atmel"),
               ("nxp", "philips", "freescale"), ("infineon", "cypress", "internationalrectifier"), ("renesas", "intersil", "idt"),
               ("tdk", "invensense", "tdkinvensense"), ("diodes", "diodesincorporated", "diodesinc"))
_LABEL_OF = {"mouser": "Mouser", "dk": "Digi-Key", "farnell": "Farnell", "lcsc": "LCSC", "tme": "TME"}


def _mfr_ids(name):
    words = [w for w in re.split(r"[^a-z0-9]+", str(name or "").lower()) if w not in ("", "inc", "co", "ltd", "corp", "corporation")]
    ids = set()
    if words:
        ids |= {"".join(words), words[0]}
        if len(words) > 1:
            ids.add("".join(w[0] for w in words))
    for part in str(name or "").lower().split("/"):
        ids.add(re.sub(r"[^a-z0-9]", "", part))
    ids |= set(words) & {g for grp in _MFR_GROUPS for g in grp if len(g) > 3}
    for n, group in enumerate(_MFR_GROUPS):
        if ids & set(group):
            ids.add(f"#{n}")
    return ids - {""}


def same_maker(a, b):
    """Üretici adları aynı firma mı (biri bilinmiyorsa engel sayılmaz)."""
    return not a or not b or core.mfr_match(a, b) or bool(_mfr_ids(a) & _mfr_ids(b))


def _strict_mpn(s):
    return re.sub(r"[\s\-_./]", "", str(s or "").upper())              # '+' ve '#' parçanın bir parçasıdır


MAKER_NOTE = "UYARI, üretici farklı: {} kaydı {}, {} kaydı {}. Numara aynı; datasheet ve bacak düzenini kontrol et."


def pick_lcsc_candidate(res, cands, query=""):
    """Numarası birebir LCSC adayları içinden: üreticisi diğer distribütörlerde de olanlar öne, aralarında en stoklusu. Yoksa en stoklusu
    (uyarıyla yazılır; Adem kararı 08.12.2026). Birebir numara yoksa None."""
    others = [core.candidate_info(_LABEL_OF[k], res[k]) for k in _LABEL_OF if k != "lcsc" and res.get(k)]
    # ölçüt: sorgulanan sipariş numarasının ürünü (seçilen satır); o yoksa aranan numara. Başka distribütörün '+' varyantı ölçüt olamaz
    mpn = next((o["mpn"] for o in others if query and _strict_mpn(o["order"]) == _strict_mpn(query)), None) or res.get("mpn")
    exact = [c for c in cands if _strict_mpn(c["mpn"]) == _strict_mpn(mpn)]
    if not exact:
        return None
    known = [c for c in exact if any(o["mfr"] and same_maker(c["manufacturer"], o["mfr"]) for o in others)]
    return max(known or exact, key=lambda c: int(re.sub(r"\D", "", str(c.get("stock"))) or 0))


def drop_other_parts(cfg, res, query):
    """Seçilen parçadan farklı NUMARA getiren distribütörleri onay bekleyenlere alır; farklı üretici yazılır ve uyarılır."""
    infos = {k: core.candidate_info(_LABEL_OF[k], res[k]) for k in _LABEL_OF if res.get(k)}
    if len(infos) < 2:
        res["_maker"] = next((i["mfr"] for i in infos.values()), "")
        return res
    order = [_RES_KEY.get(dist_key(d), "") for d in core.dist_order(cfg)]
    ranked = sorted(infos, key=lambda k: (k == "lcsc", order.index(k) if k in order else 9))
    q = _strict_mpn(query)
    ref = next((k for k in ranked if _strict_mpn(infos[k]["order"]) == q), None) or \
        next((k for k in ranked if _strict_mpn(infos[k]["mpn"]) == q), ranked[0])
    for k, info in infos.items():                            # verilen LCSC kodu onay sayılmaz: ajan kodu kendisi seçebiliyor
        if k == ref:
            continue
        why = "üretici numarası farklı" if info["mpn"] and _strict_mpn(info["mpn"]) != _strict_mpn(infos[ref]["mpn"]) else ""
        if not why:
            if not same_maker(info["mfr"], infos[ref]["mfr"]):
                res.setdefault("notes", []).insert(0, MAKER_NOTE.format(_LABEL_OF[k], info["mfr"], _LABEL_OF[ref], infos[ref]["mfr"]))
            continue
        res[k] = None
        res.setdefault("_pending", []).append({"distributor": _LABEL_OF[k], "reason": why, "candidates": [
            {"manufacturer": info["mfr"], "mpn": info["mpn"], "order_no": info["order"]}]})
        res.setdefault("notes", []).insert(0, f"{_LABEL_OF[k]} yazılmadı ({why}): {info['mfr']} {info['mpn']}, no {info['order']}. "
                                             "Kullanıcı onaylarsa add_distributor ile eklenir.")
    res["_maker"] = infos[ref]["mfr"]
    return res


def lcsc_other_part(cfg, res):
    """Model için alınan LCSC ürünü sembolün parçasından farklıysa nedeni, aynıysa boş (yalnız sorulamayan kullanımda)."""
    p = res.get("lcsc")
    if not p or choose_handler is not None or lcsc_slot_handler is not None:
        return ""
    others = [core.candidate_info(_LABEL_OF[k], res[k]) for k in _LABEL_OF if k != "lcsc" and res.get(k)]
    mpn = next((o["mpn"] for o in others if o["mpn"]), res.get("mpn"))
    return "üretici numarası farklı" if mpn and _strict_mpn(p.get("productModel")) != _strict_mpn(mpn) else ""


def _lcsc_differs_from_symbol(cfg, mpn, code):
    """Var olan sembole LCSC yuvası yazılmadan önce: kod, sembolün parçasıyla aynı numara ve üretici mi?"""
    if choose_handler is not None or lcsc_slot_handler is not None or not mpn:
        return ""
    try:
        res = _search(select_dists(cfg, skip="lcsc"), mpn)
        res["lcsc"] = _api(cfg).lcsc_detail(code)
        res["mpn"] = mpn
        return lcsc_other_part(cfg, res)
    except (ServiceError, core.ApiError, core.requests.RequestException):
        return "doğrulanamadı"


LCSC_NOT_IN_SLOT = "LCSC yuvası yazılmadı ({}). Kullanıcı yine de isterse add_distributor ile eklenir."


def _search(cfg, mpn, distributor=None, lcsc=None):
    """lcsc=None: Otomatik aramada (distributor yok) LCSC de sorgulanır; bireysel aramada (distributor verilmiş) yalnız o distribütör
    sorgulanır, LCSC'ye model (çizim, footprint, 3D) istendiğinde ayrıca gidilir (_ensure_lcsc)."""
    mpn = (mpn or "").strip()
    if lcsc is None:
        lcsc = not distributor
    if not mpn:
        raise ServiceError("Parça numarası boş.")
    key = dist_key(distributor)
    mode = _DIST_MODE.get(key, "Otomatik")
    only = [_DIST_ONLY[key]] if key else None        # bireysel arama: yalnız bu distribütör ve LCSC sorgulanır
    seen = []
    near_seen = []          # birebir eşleşmediği için atlanan en yakın adaylar (hiçbirinde birebir yoksa hata mesajında söylenir)
    pending = []            # seçim yapılamadığı için (betik, MCP) boş bırakılan yuvalar: görev sonunda kullanıcıya sorulur
    waiting = []            # LCSC çok adaylı: başka distribütör sonuç verirse yuva boş kalır, vermezse kullanıcıya sorulur

    def choose(title, opts):
        rows = [str(o) for o in opts]
        seen.append(rows[:5])
        free = not str(cfg.get("_lcsc") or "").strip()
        if getattr(opts, "primary", False) and getattr(opts, "no_exact", False) and free:
            f = [x.strip() for x in rows[0].split("|")] if rows else []
            near = " ".join(f[:2]) if f else "-"
            if not title.startswith("LCSC"):
                # Üretici numarası ilk çözülürken birebir eşleşmeyen adaylar: ilkini sessizce yazmak yanlış parça ekletir (örn. CH340G -> TEL0070
                # kartı); sıradaki distribütöre geçilir (None). Hiçbirinde birebir yoksa hata en yakın adayı söyler.
                near_seen.append(f"{title.split(':')[0]}: {near}")
                return None
            nq = core.norm(mpn)
            cn = [core.norm(_lcsc_candidate(r)["mpn"]) for r in rows]
            if not any(c and (nq in c or c in nq) for c in cn):
                return None         # LCSC'nin bulanık eşleşmeleri (aranan numarayla ilgisiz ürünler): bulunamadı say, 40 alakasız aday sunma
        lcsc_title = title.startswith("LCSC")
        no_exact = getattr(opts, "no_exact", False)
        if (not lcsc_title and (no_exact or len(rows) >= 2)) or (lcsc_title and no_exact and len(rows) < 2 and free):
            # Adem kararı (05.12.2026): tüm distribütörlerde arama kullanıcı gözetiminde yürür. Birebir olmayan aday ya da birden çok eşleşme
            # SESSİZCE seçilmez: terminalde seçtirilir (son satır: bu distribütörü boş bırak); seçim yapılamıyorsa (betik, MCP) yuva boş kalır.
            dist = title.split(":")[0]
            what = (f"{dist}: '{mpn}' ile birebir eşleşme yok; en yakın adaylar" if no_exact
                    else f"{dist}: '{mpn}' için {len(rows)} eşleşme; birini seç")
            if choose_handler is not None:
                i = choose_handler(what, rows + [f"({dist} yuvasını boş bırak)"])
                if i is None:
                    raise ChoiceError("Seçim iptal edildi.")
                if i >= len(rows):
                    near_seen.append(f"{dist}: kullanıcı boş bıraktı")
                    return None
                return i
            near_seen.append(f"{dist}: {'birebir yok' if no_exact else f'{len(rows)} eşleşme'}, seçim gerekli (yuva boş bırakıldı; "
                             f"adaylar: {'; '.join(r.split(' | ')[1] if ' | ' in r else r for r in rows[:3])})")
            prods = getattr(opts, "products", None) or []
            cands = []
            for k, r in enumerate(rows[:8]):
                info = core.candidate_info(dist, prods[k]) if k < len(prods) else {}
                f = [x.strip() for x in r.split(" | ")]
                cands.append({"manufacturer": info.get("mfr") or (f[0] if f else ""), "mpn": info.get("mpn") or (f[1] if len(f) > 1 else r),
                              "order_no": info.get("order") or ""})
            pending.append({"distributor": dist, "reason": "birebir eşleşme yok" if no_exact else f"{len(rows)} eşleşme", "candidates": cands})
            return None
        if not lcsc_title or len(rows) < 2:
            return 0            # tek ve birebir aday
        cands = [_lcsc_candidate(r) for r in rows]
        want = str(cfg.get("_lcsc") or "").strip().upper()
        if want:                # lcsc=KOD ile önceden seçilmiş
            for i, c in enumerate(cands):
                if c["lcsc"].upper() == want:
                    return i
            raise ChoiceError(f"{want} listede yok; adaylar: " + ", ".join(c["lcsc"] for c in cands[:8]))
        if choose_handler is not None:
            i = choose_handler(title, rows)
            if i is None:
                raise ChoiceError("Seçim iptal edildi.")
            return i
        if not any(getattr(api, n, lambda: False)() for n in ("mouser_ok", "dk_ok", "farnell_ok", "tme_ok")) or key == "lcsc":
            raise ChoiceNeeded(cands, mpn)
        waiting.append(cands)
        return None
    api = _api(cfg)
    try:
        res = run_search(api, cfg, mpn, mode, choose, _status, only=only, with_lcsc=lcsc)
    except core.NoMpnFound as e:
        if waiting:
            raise ChoiceNeeded(waiting[0], mpn)
        near = near_seen + e.near
        if near:
            raise ChoiceError(f"'{mpn}' ile birebir eşleşen ürün yok (en yakın aday: {near[0]}); yanlış parça eklenmesin diye durduruldu. "
                              "Listeden seçmek için metinle ara ve satırı seç, ya da distribütör sipariş numarasını ver.")
        raise ServiceError(f"'{mpn}' sorgulanan distribütörlerin hiçbirinde bulunamadı (birebir ya da benzer ürün yok); numarayı kontrol et.")
    except core.ApiError as e:
        raise ServiceError(str(e))
    except core.requests.RequestException as e:
        raise ServiceError(f"Bağlantı hatası ({type(e).__name__}); internet erişimini ve distribütör ayarlarını kontrol et.")
    if not any(res.get(k) for k in ("mouser", "dk", "farnell", "lcsc", "tme")):
        if waiting:
            raise ChoiceNeeded(waiting[0], mpn)
        raise ServiceError(f"'{mpn}' hiçbir distribütörde bulunamadı. " + " ".join(res.get("notes") or []))
    if waiting and not res.get("lcsc"):
        best = pick_lcsc_candidate(res, waiting[0], mpn)
        if best:
            try:
                res["lcsc"] = api.lcsc_detail(best["lcsc"])
            except (core.ApiError, core.requests.RequestException):
                res["lcsc"] = None
        if res.get("lcsc"):
            res["notes"] = [n for n in res.get("notes") or [] if n != "LCSC: seçim yapılmadı."]
            res.setdefault("notes", []).append(f"LCSC'de {len(waiting[0])} aday vardı; {best['manufacturer']} {best['lcsc']} yazıldı.")
            waiting.clear()
    if waiting and not res.get("lcsc"):
        pending.append({"distributor": "LCSC", "reason": f"{len(waiting[0])} eşleşme", "candidates": [
            {"manufacturer": c["manufacturer"], "mpn": c["mpn"], "order_no": c["lcsc"]} for c in waiting[0][:6]]})
        res.setdefault("notes", []).append("LCSC yuvası boş bırakıldı: birden çok ürün eşleşti; adaylar onay bekleyenlerde.")
    if near_seen:
        res.setdefault("notes", []).append("Kullanıcı onayı gerektiren ya da birebir olmayan adaylar: " + "; ".join(near_seen))
    res["_candidates"] = seen
    res["_only"] = only or []
    if pending:
        res["_pending"] = pending
    if choose_handler is None:                      # MCP/betik: sorulamaz. Terminalde adayı kullanıcı kendisi seçip onaylar
        res = drop_other_parts(cfg, res, mpn)
    global last_result
    last_result = res
    return res


def _found(res):
    return [x for x, k in (("Mouser", "mouser"), ("Digi-Key", "dk"), ("Farnell", "farnell"), ("LCSC", "lcsc"), ("TME", "tme"))
            if res.get(k)]


def _fields(values):
    """25 alanın hepsi, şablon sırasıyla; boş olanlar '' (boş) olarak görünür."""
    return {k: values.get(k, "") for k in core.FIELD_NAMES}


def _slots(values):
    """Dört distribütör yuvası: ad, numara, üretici no, dolu mu."""
    out = []
    for nm, num, mpn in core.DIST_SLOTS:
        mf = core.mfr_field(mpn)
        out.append({"distributor": values.get(nm, ""), "number": values.get(num, ""), "mpn": values.get(mpn, ""),
                    "manufacturer": values.get(mf, ""), "mfr_key": mf,
                    "filled": bool(values.get(num, "") or values.get(mpn, "")), "keys": [nm, num, mpn]})
    return out


def _build(cfg, res):
    """Alanlar + footprint eşleşmesi. Dönüş: (sembol adı, alanlar, şablon anahtarı, notlar)."""
    name, values, tkey = core.build_values(res, core.dist_order(cfg), core.name_source(cfg))
    notes = []
    pdir = (cfg.get("pretty_dir") or "").strip()
    if not pdir:
        notes.append("Footprint klasörü ayarlanmamış; footprint eşleştirilmedi.")
    else:
        fps = core.list_footprints(pdir)
        ranked, sure = core.match_footprints(res, tkey, fps)
        nick = core.pretty_nickname(pdir)
        if sure:
            values["Footprint"] = f"{nick}:{sure}"
            notes.append(f"Footprint eşleşti: {sure}")
        elif ranked:
            notes.append("Footprint için kesin eşleşme yok; adaylar: " + ", ".join(ranked[:4]))
    return name, values, tkey, notes


def _num(v):
    """Fiyat sayısı: 0.1 -> '0.1' (Python gösterimi), boşsa ''."""
    if v is None or v == "":
        return ""
    if isinstance(v, float):
        return f"{v:.4f}".rstrip("0").rstrip(".")
    return core.clean(v)


def _first_break(breaks, qty_key):
    """Fiyat kademelerinden 1 adetlik ya da en küçük adetli olanı: (kademe, adet)."""
    best = None
    for b in breaks or []:
        try:
            q = int(b.get(qty_key) or 0)
        except (TypeError, ValueError):
            continue
        if best is None or q < best[1]:
            best = (b, q)
    return best


def _has_currency(price, code):
    """Fiyat metninde para birimi zaten var mı (kod ya da sembol: '2,62 €')."""
    return code in price or any(not (ch.isdigit() or ch in " .,") for ch in price)


def _break_at(breaks, qty_key, qty):
    """qty adette geçerli fiyat kademesi: adedi qty'yi geçmeyen en büyük kademe; yoksa en küçük kademe."""
    best, low = None, None
    for b in breaks or []:
        try:
            q = int(b.get(qty_key) or 0)
        except (TypeError, ValueError):
            continue
        if low is None or q < low[1]:
            low = (b, q)
        if q <= (qty or 1) and (best is None or q > best[1]):
            best = (b, q)
    return best or low


def _to_float(text):
    import re as _re
    m = _re.search(r"\d+(?:[.,]\d+)?", str(text or ""))
    return float(m.group(0).replace(",", ".")) if m else None


def _min_order(row, min_qty, price_at_min, lead):
    """Satır: minimum satın alma adedi, o adetteki birim fiyat, toplam tutar ve termin (stok sıfır olsa da gösterilir)."""
    row["min_qty"] = min_qty or 1
    row["min_unit_price"] = price_at_min
    v = _to_float(price_at_min)
    if v is not None:
        cur = " ".join(t for t in str(price_at_min).split() if not any(ch.isdigit() for ch in t))
        row["min_total"] = (f"{v * row['min_qty']:.2f}" + (f" {cur}" if cur else "")).strip()
    if lead:
        row["lead_time"] = lead
    return row


def _distributor_rows(cfg, res):
    """Her distribütör için sipariş no, stok adedi ve 1 adetlik birim fiyat (kademe yoksa en küçük adetli)."""
    cur = (cfg.get("currency") or "").strip()
    rows = []
    m = res.get("mouser")
    if m:
        fb = _first_break(m.get("PriceBreaks"), "Quantity")
        price = core.clean(fb[0].get("Price")) if fb else ""
        if price and fb and fb[0].get("Currency") and not _has_currency(price, fb[0]["Currency"]):
            price += " " + fb[0]["Currency"]
        mq = core._to_int(m.get("Min")) or 1
        mb = _break_at(m.get("PriceBreaks"), "Quantity", mq)
        mprice = core.clean(mb[0].get("Price")) if mb else ""
        if mprice and mb[0].get("Currency") and not _has_currency(mprice, mb[0]["Currency"]):
            mprice += " " + mb[0]["Currency"]
        rows.append(_min_order({"distributor": "Mouser", "number": core.clean(m.get("MouserPartNumber")),
                                "stock": core._to_int(m.get("AvailabilityInStock")), "unit_price": price,
                                "price_qty": fb[1] if fb else None}, mq, mprice, core.clean(m.get("LeadTime"))))
    d = res.get("dk")
    if d:
        chosen = core.choose_variation(d)          # sembole yazılan numarayla AYNI kural (özet ile sembol farklı numara göstermesin)
        var = next((v for v in core._dk_vars(d) if core.clean(v.get("DigiKeyProductNumber")) == chosen),
                   (d.get("ProductVariations") or [{}])[0])
        price = _num(d.get("UnitPrice"))
        qty = 1 if price else None
        if not price:
            fb = _first_break(var.get("StandardPricing"), "BreakQuantity")
            price, qty = (_num(fb[0].get("UnitPrice")), fb[1]) if fb else ("", None)
        dq = core._to_int(var.get("MinimumOrderQuantity")) or 1
        db = _break_at(var.get("StandardPricing"), "BreakQuantity", dq)
        dprice = _num(db[0].get("UnitPrice")) if db else (price if dq <= 1 else "")
        weeks = core.clean(d.get("ManufacturerLeadWeeks"))
        rows.append(_min_order({"distributor": "Digi-Key", "number": chosen or core.clean(var.get("DigiKeyProductNumber")),
                                "stock": core._to_int(d.get("QuantityAvailable")),
                                "unit_price": f"{price} {cur}".strip() if price else "", "price_qty": qty},
                               dq, f"{dprice} {cur}".strip() if dprice else "", f"{weeks} hafta" if weeks else ""))
    fa = res.get("farnell")
    if fa:
        fb = _first_break(fa.get("prices"), "from")
        fq = core._to_int(fa.get("translatedMinimumOrderQuality")) or 1
        fbm = _break_at(fa.get("prices"), "from", fq)
        flead = ((fa.get("stock") or {}).get("leastLeadTime") if isinstance(fa.get("stock"), dict) else None)
        rows.append(_min_order({"distributor": "Farnell", "number": core.clean(fa.get("sku")), "stock": core.farnell_stock(fa),
                                "unit_price": _num(fb[0].get("cost")) if fb else "", "price_qty": fb[1] if fb else None},
                               fq, _num(fbm[0].get("cost")) if fbm else "", f"{flead} gün" if flead else ""))
    tm = res.get("tme")
    if tm:
        tb = [{"a": x.get("amount"), "p": x.get("price")} for x in tm.get("_prices") or []]
        first = _first_break(tb, "a")
        tq = core._to_int(tm.get("minimal_amount")) or 1
        tbk = _break_at(tb, "a", tq)
        tcur = tm.get("_currency") or cur
        rows.append(_min_order({"distributor": "TME", "number": core.clean(tm.get("symbol")),
                                "stock": core._to_int(tm.get("_stock")),
                                "unit_price": f"{_num(first[0]['p'])} {tcur}".strip() if first else "", "price_qty": first[1] if first else None},
                               tq, f"{_num(tbk[0]['p'])} {tcur}".strip() if tbk else "", ""))
    l = res.get("lcsc")
    if l:
        fb = _first_break(l.get("productPriceList"), "ladder")
        price = _num(fb[0].get("usdPrice")) if fb else ""
        lq = core._to_int(l.get("minBuyNumber")) or 1
        lb = _break_at(l.get("productPriceList"), "ladder", lq)
        lprice = _num(lb[0].get("usdPrice")) if lb else ""
        rows.append(_min_order({"distributor": "LCSC", "number": core.clean(l.get("productCode")),
                                "stock": core._to_int(l.get("stockNumber")), "unit_price": f"{price} USD" if price else "",
                                "price_qty": fb[1] if fb else None}, lq, f"{lprice} USD" if lprice else "", ""))
    return rows


def _status_of(dist, product, state=None):
    """Liste satırına eklenecek üretim durumu: yalnız uyarılacaksa {"status": ...}."""
    state = state or core.dist_lifecycle(dist, product)
    return {"status": core.LIFE_LABELS[state]} if state in ("obsolete", "nrnd") else {}


def _summary(cfg, mpn, res):
    name, values, _, notes = _build(cfg, res)
    out = {"mpn": core.clean(res.get("mpn")) or mpn, "found_in": _found(res),
           "description": values.get("Description", ""),
           "detailed_description": core.clean(((res.get("dk") or {}).get("Description") or {}).get("DetailedDescription")),
           "datasheet": values.get("Datasheet", ""),
           "distributors": _distributor_rows(cfg, res),
           "notes": (res.get("notes") or []) + notes}
    if values.get("Footprint"):
        out["package_hint"] = values["Footprint"]
    if not out["detailed_description"]:
        out.pop("detailed_description")
    if res.get("_candidates"):
        out["other_candidates"] = res["_candidates"][0]
    if res.get("_pending"):
        out["pending_choices"] = res["_pending"]
        out["pending_note"] = ("Bu distribütörlerin yuvası seçim yapılamadığı için boş bırakıldı. Görev sonunda kullanıcıya listele; onaylarsa "
                               "eklenen sembole add_distributor(symbol, distributor, number=sipariş no ya da üretici no, on_mismatch=add) ile yaz, "
                               "onaylamazsa boş geç.")
    return out


def run_search(api, cfg, query, mode, choose, status, only=None, with_lcsc=True, always_ask=False, abort_on_cancel=False, skip_dist=()):
    """Tek metin/numara aramasının TEK çağrı noktası: GUI, terminal ve MCP aynı parametre kurallarıyla `core.search_part_flex`'i çağırır
    (ad kaynağı, distribütör önceliği, bireysel arama). skip_dist: önceliklerden çıkarılacak distribütörler (örn. stokta sonucu olmayan
    Digi-Key). always_ask ve abort_on_cancel yalnız GUI'de açıktır (tek sonuçta da seçim penceresi, iptalde arama durur)."""
    order = [d for d in core.dist_order(cfg) if d not in skip_dist]
    return core.search_part_flex(api, query, mode, choose, status, only=only, with_lcsc=with_lcsc,
                                 name_dist=None if only else core.name_source(cfg),          # bireysel: ad için başka distribütöre gidilmez
                                 primary_order=None if only else order, always_ask=always_ask, abort_on_cancel=abort_on_cancel)


def search_part(cfg, mpn, distributor=None, prev=None):
    """prev: önceki arama sonucu (state.load_part). Bireysel aramada (distributor verilmiş) sonuç ona BİRİKİR: GUI'deki gibi önceki
    distribütör verileri silinmez, yalnız aranan distribütör yenilenir; üretici numarası farklıysa merge_handler'a sorulur."""
    res = _search(cfg, mpn, distributor)           # bireysel arama yalnız o distribütörü sorgular (LCSC ayrı işlem: model isteği)
    if prev and distributor and res.get("_only"):
        from . import browser
        global last_result
        started = []

        def ask(old, new):
            ok = bool(merge_handler(old, new)) if merge_handler else False
            if not ok:
                started.append((old, new))
            return ok
        res = browser.merge_results(prev, res, set(res.get("_only")), ask)
        if started:
            res.setdefault("notes", []).append(
                f"Üretici numarası ekrandaki parçadan ({started[0][0]}) farklı olduğu için yeni parça başlatıldı ({started[0][1]}); önceki parçanın verisi eklenmedi.")
        last_result = res
    return _summary(cfg, mpn, res)


# ---------------------------------------------------------------------------
# Model (sembol çizimi, footprint, 3D): LCSC ürününü kurallı temin etme ve LCSC yuvası kararı
# ---------------------------------------------------------------------------
def _res_mfr(res):
    """Arama sonucundaki ürünün üreticisi (LCSC adaylarını ayırt etmek için ipucu)."""
    if res.get("dk"):
        return core.dk_manufacturer(res["dk"])
    if res.get("mouser"):
        return core.clean(res["mouser"].get("Manufacturer"))
    if res.get("farnell"):
        return core.farnell_mfr(res["farnell"])
    return None


def _ensure_lcsc(cfg, res, mpn=None):
    """Model dosyaları için LCSC ürününü temin eder (res["lcsc"] doldurulur). Kurallar: lcsc=KOD verilmişse o; yoksa üretici numarasıyla aranır
    ve birebir eşleşen TEK ürün (üretici ipucuyla) kullanılır. Birden çok ya da birebir olmayan aday varsa SESSİZCE SEÇİLMEZ: terminalde menü,
    aksi hâlde ChoiceNeeded (adaylar lcsc=KOD ile belirtilir). Dönüş: LCSC ürünü."""
    if res.get("lcsc"):
        return res["lcsc"]
    api = _api(cfg)
    if not api.lcsc_ok():
        raise ServiceError("Model dosyaları (çizim, footprint, 3D) LCSC'den iner; LCSC bu işlemde dışarıda bırakıldı." if cfg.get("_allow")
                           else "Model dosyaları (çizim, footprint, 3D) LCSC'den iner; LCSC ayarda kapalı.")
    mpn = (mpn or res.get("mpn") or "").strip()
    notes = res.setdefault("notes", [])
    want = str(cfg.get("_lcsc") or "").strip().upper()
    try:
        if want:
            p = api.lcsc_detail(want)
            if not p:
                raise ServiceError(f"LCSC'de {want} bulunamadı.")
            if mpn and core.mpn_key(p.get("productModel")) != core.mpn_key(mpn):
                notes.append(f"LCSC {want} ürününün üretici numarası ({core.clean(p.get('productModel'))}) '{mpn}' ile aynı değil; seçtiğin kod kullanıldı.")
        else:
            if not mpn:
                raise ServiceError("LCSC'de aranacak üretici numarası yok.")

            def choose(title, opts):
                rows = [str(o) for o in opts]
                cands = [_lcsc_candidate(r) for r in rows]
                nq = core.norm(mpn)
                if not any(c["mpn"] and (nq in core.norm(c["mpn"]) or core.norm(c["mpn"]) in nq) for c in cands):
                    return None             # hiçbiri aranan numarayla ilgili değil (LCSC bulanık eşleşmesi): bulunamadı
                if choose_handler is not None:
                    i = choose_handler(title, rows)
                    if i is None:
                        raise ChoiceError("Seçim iptal edildi.")
                    return i
                raise ChoiceNeeded(cands)
            _status("LCSC'de model dosyaları için ürün aranıyor...")
            picked = core.pick_lcsc(api.lcsc_search(mpn), mpn, _res_mfr(res), choose, notes, core.lcsc_more_loader(api, mpn))
            if not picked:
                raise ServiceError(f"LCSC'de '{mpn}' bulunamadı; model dosyaları indirilemez.")
            try:
                p = api.lcsc_detail(core.clean(picked.get("productCode"))) or picked
            except Exception:  # noqa
                p = picked
            if not same_maker(core.lcsc_manufacturer(p), res.get("_maker")):        # çizim başka üreticiden geliyor: söylenir
                notes.append(MAKER_NOTE.format("LCSC", core.lcsc_manufacturer(p), "seçilen parça", res.get("_maker")))
    except core.ApiError as e:
        raise ServiceError(str(e))
    except core.requests.RequestException as e:
        raise ServiceError(f"Bağlantı hatası ({type(e).__name__}); LCSC'ye ulaşılamadı.")
    res["lcsc"] = p
    return p


def _lcsc_slot_wanted(cfg, code, name, ask=True):
    """Model için temin edilen LCSC verisi distribütör yuvasına da girilsin mi? cfg['_lcsc_slot'] (True/False) verilmişse o; yoksa terminalde
    sorulur (ask ve lcsc_slot_handler); soru sorulamıyorsa (MCP, betik, önizleme) hayır: yuva boş kalır, ipucu çıktıda."""
    v = cfg.get("_lcsc_slot")
    if v is not None:
        return bool(v)
    if ask and lcsc_slot_handler is not None:
        return bool(lcsc_slot_handler(code, name))
    return False


def _blank_lcsc_slot(values, slot):
    """LCSC yuvasının numara ve üretici no alanlarını boşaltır (LCSC kodu yalnız indirme için kullanıldı)."""
    if slot:
        sl = core.DIST_SLOTS[slot - 1]
        values = dict(values)
        values[sl[1]] = values[sl[2]] = ""
    return values



class _ListCaptured(core.PassThrough):
    """Seçim listesi yakalandı (arama durdurulur). raw: seçim penceresinin aldığı OptList (ham ürünler, toplam, daha fazla)."""

    def __init__(self, title, opts, raw=None):
        super().__init__(title)
        self.title, self.opts, self.raw = title, opts, raw


def is_direct_number(text):
    """Distribütör sipariş numarasına benziyor mu (LCSC C12345, Digi-Key ...-ND, Mouser 595-..., Farnell 1234567)."""
    t = (text or "").strip()
    n = core.norm(t)
    return bool(re.match(r"^C\d{2,}$", n) or n.endswith("-ND") or core.MOUSER_NO_RE.match(t) or core.FARNELL_NO_RE.match(n))


def _option_stock(fields):
    for f in fields:
        if f.startswith("stok "):
            digits = "".join(ch for ch in f[5:] if ch.isdigit())
            return int(digits) if digits else 0
    return None


def _dk_list_with_exact(api, text, offset):
    """Digi-Key listesi: stoksuz tam eşleşme listenin başına eklenir (kural core.Api.dk_list_with_exact'ta; arayüz de aynısını kullanır).
    Dönüş: (ürünler, toplam)."""
    prods, total, _sorted, _exact = core.dk_list_with_exact(api, text, offset)
    return prods, total


def _individual_candidates(cfg, text, key, offset):
    """Bireysel arama: yalnız seçilen distribütörün listesi (numaralı seçim için)."""
    api = _api(cfg)
    label = _DIST_LABEL[key]
    ok = {"mouser": api.mouser_ok, "digikey": api.dk_ok, "farnell": api.farnell_ok, "lcsc": api.lcsc_ok,
          "tme": getattr(api, "tme_ok", lambda: False)}[key]
    if not ok():
        raise ServiceError(f"{label} için ayar dosyasında anahtar/bilgi yok ya da kapalı.")
    try:
        if key == "digikey":
            prods, total = _dk_list_with_exact(api, text, offset)
            items = [{"manufacturer": core.dk_manufacturer(p), "mpn": core.clean(p.get("ManufacturerProductNumber")),
                      "stock": core._to_int(p.get("QuantityAvailable")),
                      "description": core.clean((p.get("Description") or {}).get("ProductDescription")),
                      "ref": core.choose_variation(p), **_status_of("Digi-Key", p)} for p in prods]
            return {"source": label, "items": items, "total": total,
                    "has_more": bool(prods) and offset + len(prods) < min(total, core.DK_MAX_RESULTS)}
        if key == "lcsc":                    # sayfalı: offset = o ana kadar yüklenen sayfa sayısı * sayfa boyu
            page = offset // core.LCSC_PAGE_SIZE + 1
            prods, full = api.lcsc_search_page(text, page)
            items = [{"manufacturer": core.lcsc_manufacturer(p), "mpn": core.clean(p.get("productModel")),
                      "stock": core._to_int(p.get("stockNumber")), "lcsc": core.clean(p.get("productCode")),
                      "description": core.clean(p.get("productNameEn")), "ref": core.clean(p.get("productCode"))} for p in prods]
            return {"source": label, "items": items, "total": getattr(api, "lcsc_total", 0), "has_more": bool(full), "page": page}
        if key == "mouser":                  # sayfalı: offset = yüklenen kayıt sayısı (startingRecord); toplam NumberOfResult
            found = api.mouser_search(text, offset) if offset else api.mouser_search(text)
            parts = [p for p in found if core.mouser_orderable(p)] or found
            items = [{"manufacturer": core.clean(p.get("Manufacturer")), "mpn": core.clean(p.get("ManufacturerPartNumber")),
                      "stock": core._to_int(p.get("AvailabilityInStock")), "description": core.clean(p.get("Description")),
                      "ref": core.clean(p.get("MouserPartNumber")) if core.mouser_orderable(p) else "", **_status_of("Mouser", p)}
                     for p in parts[:50]]
            total = getattr(api, "mouser_total", 0) or len(items)
            return {"source": label, "items": items, "total": total, "has_more": bool(found) and offset + len(found) < total}
        if key == "farnell":                 # sayfalı: offset; toplam numberOfResults
            try:
                prods = api.farnell_search("any:" + text, offset, 50)
            except TypeError:                         # tek parametreli (sahte/eski) arayüz
                prods = api.farnell_search("any:" + text)
            items = [{"manufacturer": core.farnell_mfr(p), "mpn": core.clean(p.get("translatedManufacturerPartNumber")),
                      "stock": core.farnell_stock(p), "description": core.clean(p.get("displayName")),
                      "ref": core.clean(p.get("sku"))} for p in prods]
            total = getattr(api, "farnell_total", 0) or len(items)
            return {"source": label, "items": items, "total": total, "has_more": bool(prods) and offset + len(prods) < total}
        if key == "tme":                     # sayfalı: offset = yüklenen ürün sayısı; sayfa 50'lik
            prods = api.tme_search(text, offset // 50 + 1, 50)
            items = [{"manufacturer": core.tme_mfr(p), "mpn": core.tme_mpn(p), "stock": core._to_int(p.get("_stock")),
                      "description": core.clean(p.get("description")), "ref": core.tme_mpn(p) or core.clean(p.get("symbol"))} for p in prods]
            total = getattr(api, "tme_total", 0) or len(items)
            return {"source": label, "items": items, "total": total, "has_more": bool(prods) and offset + len(prods) < total}
        if offset:
            return {"source": label, "items": [], "total": 0, "has_more": False}
    except core.ApiError as e:
        raise ServiceError(str(e))
    except core.requests.RequestException as e:
        raise ServiceError(f"Bağlantı hatası ({type(e).__name__}); internet erişimini ve distribütör ayarlarını kontrol et.")
    return {"source": label, "items": items, "total": len(items), "has_more": False}


def search_candidates(cfg, text, offset=0, distributor=None):
    """Metin araması için numaralı seçim listesi. İlk sorgulanan, kullanıcının distribütör önceliğindeki (dist_order) ilk
    kullanılabilir distribütördür: Digi-Key ise stoktaki ürünlerin hepsi (50'lik sayfa, offset ile devamı), değilse o distribütörün
    adayları; bulunamazsa sıradaki distribütör. Dönüş: None (sipariş numarası: doğrudan ara), {"summary": ...} (tek sonuç)
    ya da {"source", "items", "total", "has_more"}."""
    text = (text or "").strip()
    if not text:
        raise ServiceError("Arama metni boş.")
    if is_direct_number(text):
        return None
    if distributor:
        return _individual_candidates(cfg, text, dist_key(distributor), offset)
    api = _api(cfg)
    order = core.dist_order(cfg)
    dk_near = None          # Digi-Key'in tek ama birebir olmayan sonucu: başka distribütörde birebir eşleşen çıkmazsa yine gösterilir
    try:
        if core.primary_dist(api, order) == "Digikey":
            prods, total = _dk_list_with_exact(api, text, offset)
            if prods or offset:
                items = [{"manufacturer": core.dk_manufacturer(p),
                          "mpn": core.clean(p.get("ManufacturerProductNumber")),
                          "stock": core._to_int(p.get("QuantityAvailable")),
                          "description": core.clean((p.get("Description") or {}).get("ProductDescription")),
                      "ref": core.choose_variation(p), **_status_of("Digi-Key", p)} for p in prods]
                near = {"source": "Digi-Key", "items": items, "total": total,
                    "has_more": bool(prods) and offset + len(prods) < min(total, core.DK_MAX_RESULTS)}
                if (not offset and " " not in text and len(items) == 1 and not near["has_more"]
                        and core.norm(items[0]["mpn"]) != core.norm(text) and core.norm(items[0]["ref"]) != core.norm(text)):
                    dk_near = near      # tek sonuç aranan numara değil (örn. CH340G aranıp TEL0070 kartı): önce diğer distribütörlerde birebir eşleşen aranır
                else:
                    return near
        if offset:
            return {"source": "", "items": [], "total": 0, "has_more": False}

        def choose(title, opts):
            raise _ListCaptured(title, [str(o) for o in opts], opts)
        try:
            res = run_search(api, cfg, text, "Otomatik", choose, _status)
        except _ListCaptured as c:
            raw = c.raw
            if getattr(raw, "products", None):            # ham ürünlerden (ikinci sorgu yok): GUI ile aynı satırlar, toplam ve ürün kodu
                dist = c.title.split(":")[0]
                rows = [core.candidate_info(dist, p) for p in raw.products]
                items = [{"manufacturer": r["mfr"], "mpn": r["mpn"], "stock": r["stock"], "description": r["desc"], "ref": r["order"],
                          **_status_of("", None, r.get("life")),
                          **({"lcsc": r["order"]} if dist == "LCSC" else {})} for r in rows]
                total = (getattr(raw, "total", 0) or (getattr(api, "lcsc_total", 0) if dist == "LCSC" else 0)) or len(items)
                return {"source": dist, "items": items, "total": max(total, len(items)),
                        "has_more": total > len(items) and (dist != "LCSC" or bool(getattr(raw, "more", None))), "page": 1}
            items = []
            for line in c.opts:
                f = line.split(" | ")
                items.append({"manufacturer": f[0], "mpn": f[1] if len(f) > 1 else "", "stock": _option_stock(f),
                              "description": f[-1] if len(f) > 2 else ""})
            return {"source": c.title.split(":")[0], "items": items, "total": len(items), "has_more": False}
    except core.ApiError as e:
        if dk_near:
            return dk_near
        raise ServiceError(str(e))
    except core.requests.RequestException as e:
        if dk_near:
            return dk_near
        raise ServiceError(f"Bağlantı hatası ({type(e).__name__}); internet erişimini ve distribütör ayarlarını kontrol et.")
    if not any(res.get(k) for k in ("mouser", "dk", "farnell", "lcsc")):
        if dk_near:
            return dk_near
        raise ServiceError(f"'{text}' hiçbir distribütörde bulunamadı. " + " ".join(res.get("notes") or []))
    res["_candidates"] = []
    global last_result
    last_result = res
    return {"summary": _summary(cfg, text, res)}


def get_part(cfg, mpn, distributor=None):
    res = _search(cfg, mpn, distributor)
    name, values, tkey, notes = _build(cfg, res)
    return {"symbol_name": name, "fields": _fields(values), "distributors": _slots(values),
            "empty_fields": [k for k, v in _fields(values).items() if not v], "found_in": _found(res),
            "notes": (res.get("notes") or []) + notes}


# ---------------------------------------------------------------------------
# Kütüphaneler
# ---------------------------------------------------------------------------
def list_libraries(cfg):
    lib = (cfg.get("library") or "").strip()
    pdir = (cfg.get("pretty_dir") or "").strip()
    others = []
    if lib and os.path.isdir(os.path.dirname(lib)):
        others = sorted(p.name for p in Path(lib).parent.glob("*.kicad_sym") if str(p) != lib)
    fps = []
    if pdir and os.path.isdir(os.path.dirname(pdir)):
        fps = sorted(p.name for p in Path(pdir).parent.glob("*.pretty") if p.is_dir() and str(p) != pdir)
    return {"symbol_library": lib or "(ayarlanmamış)", "other_symbol_libraries_same_folder": others,
            "footprint_library": pdir or "(ayarlanmamış)", "other_footprint_libraries_same_parent": fps, "model_3d_dir": (cfg.get("model_dir") or "") or "(ayarlanmamış)",
            "settings_file": core.CONFIG_PATH,
            "user_folder": str(Path.home()), "desktop": str(user_desktop()), "documents": str(user_documents()),
            "project_dir_rule": "project_dir bir klasör yolu olabilir (örn. Desktop/Projem ya da D:/KiCad/Projem); sistem sürücüsünde (C:) yalnızca kullanıcı klasörü, Windows/Program Files/gizli klasörler hariç; "
                                "o klasörde <ad>.kicad_pro, sym-lib-table, fp-lib-table ve lib/ altında <ad>.kicad_sym, <ad>.pretty, <ad>.3dshapes oluşturulur."}


def resolve_library(cfg, library):
    """Yalnızca ayardaki kütüphane ya da aynı klasördeki .kicad_sym dosyaları kabul edilir."""
    lib = (cfg.get("library") or "").strip()
    if not lib:
        raise ServiceError("Sembol kütüphanesi ayarlanmamış; Ayarlar'daki Kütüphane sekmesinden seç (terminalde: ki-supply-cli set-default-library-path KLASÖR).")
    library = (library or "").strip()
    if not library or library == lib:
        return lib
    folder = Path(lib).parent
    for cand in (Path(library), folder / library, folder / (library + ".kicad_sym")):
        try:
            if cand.resolve().parent == folder.resolve() and cand.suffix == ".kicad_sym":
                return str(cand.resolve())
        except OSError:
            continue
    raise ServiceError("Bu kütüphaneye izin yok; list_libraries ile görünenlerden birini ver ya da proje kütüphanesi için project_dir ver.")


def resolve_footprint_library(cfg, value):
    """İstekte verilen footprint kütüphanesi (ad ya da .pretty yolu). Boşsa ayardaki. Yeni klasör, ayardaki
    footprint klasörüyle aynı üst klasörde oluşturulabilir; başka bir yere izin verilmez."""
    value = (value or "").strip()
    pdir = (cfg.get("pretty_dir") or "").strip()
    if not value:
        return pdir
    if pdir:
        base = Path(pdir).parent
    elif (cfg.get("library") or "").strip():
        base = Path(cfg["library"]).parent
    else:
        raise ServiceError("Footprint klasörü için ayar yok; ayar dosyasında pretty_dir ya da library gir.")
    v = Path(value)
    if v.name != value:                                   # yol verildi: üst klasörü ayardakiyle aynı olmalı
        try:
            same = v.resolve().parent == base.resolve()
        except OSError:
            same = False
        if not same:
            raise ServiceError("Bu footprint klasörüne izin yok; ayardaki footprint klasörüyle aynı üst klasörde olmalı.")
    name = v.name
    if not name or name.startswith("."):
        raise ServiceError("Geçersiz footprint kütüphanesi adı.")
    if not name.lower().endswith(".pretty"):
        name += ".pretty"
    return str(base / name)


# ---------------------------------------------------------------------------
# Proje klasörü (kullanıcı klasörü kuralı): istekte verilen yol yalnızca kullanıcının kendi klasörü içinde olabilir
# ---------------------------------------------------------------------------
DESKTOP_ALIASES = ("desktop", "masaüstü", "masaustu")
DOCUMENTS_ALIASES = ("documents", "belgeler")


def _win_known_folder(csidl):
    """Windows'ta gerçek Masaüstü/Belgeler yolu (OneDrive'a yönlendirilmiş olabilir); başka sistemde ''."""
    if not sys.platform.startswith("win"):
        return ""
    try:
        import ctypes
        buf = ctypes.create_unicode_buffer(1024)
        if ctypes.windll.shell32.SHGetFolderPathW(None, csidl, None, 0, buf) == 0:
            return buf.value
    except Exception:  # noqa
        pass
    return ""


def user_desktop():
    real = _win_known_folder(0x0010)                         # CSIDL_DESKTOPDIRECTORY
    if real:
        return Path(real)
    home = Path.home()
    for cand in (home / "Desktop", home / "OneDrive" / "Desktop", home / "Masaüstü"):
        if cand.is_dir():
            return cand
    return home / "Desktop"


def user_documents():
    real = _win_known_folder(0x0005)                         # CSIDL_PERSONAL
    if real:
        return Path(real)
    home = Path.home()
    for cand in (home / "Documents", home / "OneDrive" / "Documents", home / "Belgeler"):
        if cand.is_dir():
            return cand
    return home / "Documents"


_SYSTEM_PARTS = {"$recycle.bin", "system volume information", "windows", "program files", "program files (x86)",
                 "programdata", "recovery"}
_POSIX_SYSTEM_DIRS = ("/etc", "/usr", "/bin", "/sbin", "/lib", "/lib32", "/lib64", "/boot", "/dev", "/proc", "/sys",
                      "/var", "/root", "/snap", "/srv", "/opt", "/run/user", "/System", "/Library", "/private")


def _system_reason(p, roots):
    """Yolu reddetme nedeni ya da ''. Kullanıcı klasörü (Masaüstü, Belgeler dahil) dışında: Windows'ta sistem sürücüsü
    (C:) reddedilir, diğer sürücüler (D:, harici diskler, ağ) serbesttir; Linux/macOS'ta sistem klasörleri reddedilir."""
    n_p = os.path.normcase(str(p))
    inside = next((r for r in roots if n_p.startswith(os.path.normcase(str(r)) + os.sep)), None)
    if inside is not None:
        rel = p.relative_to(inside) if p.is_relative_to(inside) else Path(os.path.relpath(p, inside))
        if any(part.startswith(".") or part.lower() == "appdata" for part in rel.parts):
            return "Gizli ve uygulama verisi klasörlerine (AppData, .ssh ...) izin yok."
        return ""
    if os.name == "nt":
        sysdrive = (os.environ.get("SystemDrive") or "C:").upper()
        if p.drive.upper() == sysdrive:
            return f"Sistem sürücüsünde ({sysdrive}) yalnızca kullanıcı klasörünün ({roots[0]}) içine yazılır; başka sürücüleri (D:, harici disk) kullanabilirsiniz."
        parts = [x.lower() for x in p.parts[1:]]
    else:
        if any(n_p == q.lower() or n_p.startswith(q.lower() + "/") for q in _POSIX_SYSTEM_DIRS) or str(p) == "/":
            return "Sistem klasörlerine yazılmaz."
        parts = [x.lower() for x in p.parts[1:]]
    if any(x.startswith(".") or x in _SYSTEM_PARTS for x in parts):
        return "Gizli ve sistem klasörlerine (Windows, Program Files, .ssh ...) izin yok."
    return ""


def resolve_project_dir(value, trusted=False):
    """İstekte verilen proje klasörü. Göreli yol (Desktop/Projem, Masaüstü/Projem, Documents/KiCad/Projem) kullanıcı klasörüne
    göre çözülür. Kullanıcı klasörü dışında Windows'ta başka sürücüler (D:, harici diskler) serbesttir; sistem sürücüsünde
    (C:) kullanıcı klasörü dışına, ayrıca Windows, Program Files, gizli klasörler ve AppData'ya yazılmaz.
    trusted=True: klasörü bir KİŞİ seçti (arayüzün klasör penceresi); sistem klasörü kuralı uygulanmaz, Windows'un kendi
    yetkileri geçerlidir. Otomatik çağrılarda (MCP, betik) hep False: modelin ya da betiğin yolu sınırlıdır."""
    v = os.path.expandvars(os.path.expanduser(str(value or "").strip().strip('"').strip("'")))
    if not v:
        raise ServiceError("Proje klasörü boş.")
    home = Path.home().resolve()
    p = Path(v)
    if not p.is_absolute():
        parts = p.parts
        first = parts[0].lower() if parts else ""
        base = user_desktop() if first in DESKTOP_ALIASES else user_documents() if first in DOCUMENTS_ALIASES else None
        p = (base.joinpath(*parts[1:]) if base else home / p)
    shown = Path(os.path.abspath(p))                          # kullanıcının yazdığı yol (.. çözülür; sürücü harfi/bağlantı KORUNUR)
    try:
        p = p.resolve()                                       # güvenlik denetimi için: bağlantılar ve eşlenmiş ağ sürücüleri çözülür
    except (OSError, RuntimeError):
        raise ServiceError("Proje klasörü çözülemedi.")
    roots = [home]                                            # kullanıcı klasörü, Masaüstü ve Belgeler (başka diske/OneDrive'a yönlendirilmiş olabilir)
    for known in (user_desktop(), user_documents()):
        try:
            r = known.resolve()
        except (OSError, RuntimeError):
            continue
        if r not in roots:
            roots.append(r)
    if any(os.path.normcase(str(p)) == os.path.normcase(str(r)) for r in roots):
        raise ServiceError("Proje klasörü, kullanıcı klasörünün kendisi olamaz; altında bir klasör adı verin.")
    why = "" if trusted else _system_reason(p, roots)
    if why:
        raise ServiceError(why)
    name = p.name
    if not name or any(ch in name for ch in '<>:"|?*'):
        raise ServiceError("Geçersiz proje klasörü adı.")
    if p.exists() and not p.is_dir():
        raise ServiceError("Bu yolda bir dosya var, klasör değil.")
    return shown


def path_report(requested, stored, trusted=False):
    """Kullanıcının verdiği yol ile kaydedilen yol arasındaki farkı bildirir: {"requested", "folder"} ve gerçek yol farklıysa
    "resolved" + "note" (örn. D: bir ağ paylaşımıysa \\\\sunucu\\paylaşım). Arayüz/ajan bunu kullanıcıya hemen söylemeli."""
    out = {"requested": str(requested or ""), "folder": str(stored)}
    try:
        real = Path(stored).resolve()
    except (OSError, RuntimeError):
        return out
    if os.path.normcase(os.path.normpath(str(real))) != os.path.normcase(os.path.normpath(str(stored))):
        out["resolved"] = str(real)
        out["note"] = (f"Yol bir bağlantı ya da eşlenmiş ağ sürücüsü: {stored} gerçekte {real} konumuna gidiyor. "
                       "Dosyalar orada oluşur; bu doğru yer mi diye kullanıcıya sor.")
    return out


def clean_library_name(value):
    """Kullanıcının verdiği kütüphane adı (boşsa ''). Dosya adı olarak geçerli olmalı."""
    v = (value or "").strip()
    if not v:
        return ""
    if any(ch in v for ch in '<>:"/\\|?*') or v in (".", ".."):
        raise ServiceError("Geçersiz kütüphane adı; < > : \" / \\ | ? * karakterleri kullanılamaz.")
    return v[:60]


def library_names(folder):
    """Klasörde (kendisi ve lib/) bulunan sembol kütüphaneleri: {ad: dosya}."""
    out = {}
    for d in (folder, folder / "lib"):
        if d.is_dir():
            for f in sorted(d.glob("*.kicad_sym")):
                out.setdefault(f.stem, f)
    return out


def _subdirs(places):
    return [p for d in dict.fromkeys(places) if d.is_dir() for p in sorted(d.iterdir()) if p.is_dir()]


def _has_models(d):
    return any(f.suffix.lower() in (".step", ".stp", ".wrl") for f in d.iterdir())


def project_layout(folder, name=None):
    """Klasördeki düzeni adlardan algılar: <ad>.kicad_sym (klasörde ya da lib/ altında), aynı adlı .pretty ve .3dshapes ya da
    STEP/WRL içeren klasör. Bulunmayan parça için taşınabilir düzen önerilir: lib/<ad>.kicad_sym, <ad>.pretty, <ad>.3dshapes.
    Ad verilmezse tek kütüphanenin (ya da klasör adlı olanın) adı, hiç yoksa klasör adı kullanılır."""
    proj = folder.name.strip()
    name = clean_library_name(name)
    libs = library_names(folder)
    if not name and libs:
        same = [n for n in libs if n.lower() == proj.lower()]
        if len(libs) > 1 and not same:
            raise ServiceError(f"Klasörde birden çok sembol kütüphanesi var: {', '.join(libs)}. Kütüphane adını ver.")
        name = same[0] if same else next(iter(libs))
    name = name or proj
    found = next((f for n, f in libs.items() if n.lower() == name.lower()), None)
    if found:
        name = found.stem
    base = found.parent if found else folder / "lib"
    places = (base, folder, folder / "lib")
    dirs = _subdirs(places)
    pretties = [d for d in dirs if d.suffix.lower() == ".pretty"]
    pretty = next((d for d in pretties if d.stem.lower() == name.lower()), None)
    if not pretty and found and len(pretties) == 1:
        pretty = pretties[0]
    models = next((d for d in dirs if d.name.lower() == f"{name}.3dshapes".lower()), None)
    if not models and found:
        with_files = [d for d in dirs if d.suffix.lower() != ".pretty" and _has_models(d)]
        usual = [d for d in with_files if d.name.lower() in ("model3d", "3d", "models", "3dmodels", "3dshapes", "packages3d")]
        pick = usual if len(usual) == 1 else with_files
        models = pick[0] if len(pick) == 1 else None
    return {"lib": base, "library": found or base / f"{name}.kicad_sym", "pretty": pretty or base / f"{name}.pretty",
            "models": models or base / f"{name}.3dshapes", "name": name, "project_file": folder / f"{proj}.kicad_pro"}


def _lib_table_add(path, kind, name, uri):
    """Proje yerel kütüphane tablosuna (sym-lib-table / fp-lib-table) satır ekler; yoksa oluşturur.
    Varsa yedek alır, aynı adlı satır varsa dokunmaz."""
    entry = f'  (lib (name "{name}")(type "KiCad")(uri "{uri}")(options "")(descr ""))\n'
    if not path.exists():
        path.write_text(f"({kind}\n  (version 7)\n{entry})\n", encoding="utf-8")
        return
    text = path.read_text(encoding="utf-8")
    if f'(name "{name}")' in text:
        return
    end = text.rstrip().rfind(")")
    if end < 0:
        raise ServiceError(f"{path.name} okunamadı; elle düzeltin.")
    shutil.copy2(path, str(path) + ".bak")
    path.write_text(text[:end].rstrip() + "\n" + entry + text[end:], encoding="utf-8")


def _write_project_files(folder, lay):
    """KiCad'in projeyi ve kütüphaneleri tanıması için dosyalar. Var olan dosyayı ezmez."""
    name = lay["name"]
    folder.mkdir(parents=True, exist_ok=True)
    lay["lib"].mkdir(parents=True, exist_ok=True)
    if not lay["project_file"].exists():
        lay["project_file"].write_text(
            json.dumps({"meta": {"filename": lay["project_file"].name, "version": 1}}, indent=2) + "\n", encoding="utf-8")
    rel = lambda p: p.relative_to(folder).as_posix()
    _lib_table_add(folder / "sym-lib-table", "sym_lib_table", name, f"${{KIPRJMOD}}/{rel(lay['library'])}")
    _lib_table_add(folder / "fp-lib-table", "fp_lib_table", lay["pretty"].stem, f"${{KIPRJMOD}}/{rel(lay['pretty'])}")


def _apply_project(cfg, project_dir, library, footprint_library, create, name=None, trusted=False):
    """project_dir verildiyse isteğe özel ayar döndürür (sembol kütüphanesi, footprint ve 3D <klasör>/lib altında).
    create=True ise klasörü, .kicad_pro ve kütüphane tablolarını oluşturur. Dönüş: (cfg, project bilgisi | None)."""
    if not (project_dir or "").strip():
        if (name or "").strip():
            raise ServiceError("library_name yalnız project_dir ile birlikte verilir.")
        return cfg, None
    if (library or "").strip() or (footprint_library or "").strip():
        raise ServiceError("project_dir ile library ya da footprint_library birlikte verilmez; proje klasörü üçünü de belirler.")
    folder = resolve_project_dir(project_dir, trusted)
    lay = project_layout(folder, name)
    files = [folder, lay["project_file"], folder / "sym-lib-table", folder / "fp-lib-table",
             lay["lib"], lay["library"], lay["pretty"], lay["models"]]
    will_create = [str(x) for x in files if not x.exists()]
    if create:
        _write_project_files(folder, lay)
    cfg2 = dict(cfg, library=str(lay["library"]), pretty_dir=str(lay["pretty"]), model_dir=str(lay["models"]), model_var="",
                model_ref_prefix=f"${{KIPRJMOD}}/{lay['models'].relative_to(folder).as_posix()}", project_root=str(folder))
    info = {"folder": str(folder), "project_file": str(lay["project_file"]), "symbol_library": str(lay["library"]),
            "footprint_library": str(lay["pretty"]), "model_3d_dir": str(lay["models"]),
            # önizlemede oluşturulacaklar, yazarken az önce oluşturulanlar (eskiden yazdıktan sonra da 'will_create' kalıyordu)
            ("created" if create else "will_create"): will_create,
            **({"use_with_read_tools": f"list_parts, get_field, fetch_files gibi araçlarda project_dir=\"{project_dir}\" ver; projeyi etkin kütüphane yapmak için: set_local_library_path(folder=\"{folder}\", name=\"{lay['name']}\")."}
               if create else {}),
            "note": "Yollar ${KIPRJMOD} ile yazılır; klasör taşınabilir. KiCad'de projeyi bu klasördeki .kicad_pro ile açın "
                    "(yoksa ${KIPRJMOD} başka bir klasörü gösterir)."}
    rep = path_report(project_dir, folder)
    for k in ("requested", "resolved"):
        if k in rep:
            info[k] = rep[k]
    if "note" in rep:
        info["path_note"] = rep["note"]
    return cfg2, info


def _fp_cfg(cfg, footprint_library):
    """Bu isteğe özel ayar: footprint kütüphanesi verildiyse pretty_dir onunla değişir."""
    if not (footprint_library or "").strip():
        return cfg
    return dict(cfg, pretty_dir=resolve_footprint_library(cfg, footprint_library))


# ---------------------------------------------------------------------------
# Önizleme ve yazma
# ---------------------------------------------------------------------------
def _ask_download(cfg, lcsc, name):
    """LCSC'den sembol çizimi, footprint ve 3D indirmeden önce kullanıcıya sorulur (kullanıcı istemeyebilir). Soru sorulamıyorsa
    (MCP, betik) ya da ayarda easyeda_ask kapalıysa True: indirilir (MCP'de karar `easyeda` parametresiyle verilir)."""
    if easyeda_handler is None or not cfg.get("easyeda_ask", True):
        return True
    return easyeda_handler(lcsc, name)


def _download_easyeda(lcsc, ui):
    """EasyEDA'dan geçici klasöre indirir. Dönüş: (sonuç, tmpdir) ya da (None, None) + uyarı."""
    try:
        import JLC2KiCadLib  # noqa: F401
    except ImportError:
        ui.warnings.append("JLC2KiCadLib yok; EasyEDA atlandı, yedek şablon kullanılacak.")
        return None, None
    tmp = tempfile.mkdtemp(prefix="easyeda_")
    ex = concurrent.futures.ThreadPoolExecutor(max_workers=1)
    fut = ex.submit(core.easyeda_fetch, lcsc, tmp, ui.log_write)
    try:
        r = fut.result(timeout=EASYEDA_TIMEOUT)
        try:
            r["gfx"] = core.easyeda_gfx(r["sym"], lcsc) if r["sym"] else None
        except Exception:  # noqa
            r["gfx"] = None
        return r, tmp
    except BaseException as e:  # noqa  (SystemExit dahil)
        shutil.rmtree(tmp, ignore_errors=True)
        ui.warnings.append(f"EasyEDA'dan alınamadı ({lcsc}): {e}; yedek şablon kullanılacak.")
        return None, None
    finally:
        ex.shutdown(wait=False)


def _reuse_easyeda(held, lcsc):
    """'Model indir' ile az önce indirilen dosyalar: kayıtta yeniden indirilmez. Kayıt bir KOPYA üzerinde çalışır."""
    if not held or held["lcsc"] != lcsc or not os.path.isdir(held["dir"]):
        return None
    tmp = tempfile.mkdtemp(prefix="easyeda_")
    shutil.copytree(held["dir"], tmp, dirs_exist_ok=True)
    move = lambda v: tmp + v[len(held["dir"]):] if isinstance(v, str) and v.startswith(held["dir"]) else v      # noqa: E731
    return {k: move(v) for k, v in held["ee"].items()}, tmp


def distributor_details(res):
    """Bulunan her distribütör için numara, açıklama (varsa ayrıntılı) ve kılıf: paket farklarını kullanıcıya göstermek için."""
    out = []
    m = res.get("mouser")
    if m:
        out.append({"distributor": "Mouser", "mpn": core.clean(m.get("ManufacturerPartNumber")),
                    "description": core.clean(m.get("Description")), "package": ""})
    d = res.get("dk")
    if d:
        desc = d.get("Description") or {}
        params = core.dk_params(d)
        out.append({"distributor": "Digi-Key", "mpn": core.clean(d.get("ManufacturerProductNumber")),
                    "description": core.clean(desc.get("DetailedDescription")) or core.clean(desc.get("ProductDescription")),
                    "package": " / ".join(x for x in (params.get("Package / Case"), params.get("Supplier Device Package")) if x)})
    fa = res.get("farnell")
    if fa:
        out.append({"distributor": "Farnell", "mpn": core.clean(fa.get("translatedManufacturerPartNumber")),
                    "description": core.clean(fa.get("displayName")), "package": ""})
    tm = res.get("tme")
    if tm:
        out.append({"distributor": "TME", "mpn": core.clean((tm.get("manufacturer_symbols") or [""])[0]),
                    "description": core.clean(tm.get("description")), "package": ""})
    l = res.get("lcsc")
    if l:
        out.append({"distributor": "LCSC", "mpn": core.clean(l.get("productModel")),
                    "description": core.clean(l.get("productIntroEn")) or core.clean(l.get("productDescEn"))
                    or core.clean(l.get("productNameEn")),
                    "package": core.clean(l.get("encapStandard"))})
    return out


def _run(cfg, mpn, library, distributor, dry_run, duplicate="skip", res=None, on_mismatch="skip", overwrite=(), symbol_name=None):
    path = resolve_library(cfg, library)
    if res is None:                       # terminal: az önce search/pick ile bulunan sonuç verilmişse yeniden aranmaz
        res = _search(cfg, mpn, distributor)
    only = res.get("_only") or []         # bireysel arama sonucu: LCSC yalnız model (çizim, footprint, 3D) istenirse ve kurallı temin edilir
    if only and "lcsc" not in only and cfg.get("easyeda_enabled", True):
        try:
            _ensure_lcsc(cfg, res)
        except (ChoiceNeeded, ChoiceError):
            raise
        except ServiceError as e:
            res.setdefault("notes", []).append(str(e))
    name, values, tkey, notes = _build(cfg, res)
    if symbol_name:                                   # kullanıcı adı verdi (--name / symbol_name)
        name = symbol_name
    elif core.name_source(cfg) == core.CUSTOM_NAME and name_handler is not None and not dry_run:
        name = name_handler(name) or name             # name_source=Custom: terminalde sorulur (öneri: üretici numarası)
    name = core.sanitize_name(name)
    if not name:
        raise ServiceError("Sembol adı üretilemedi.")
    ui = HeadlessUI(cfg, tkey, duplicate, parse_overwrite(overwrite))
    ui.mismatch_ok = on_mismatch == "add"
    ui.details = distributor_details(res)
    flow = core.SaveFlow(cfg, ui, res, dry_run=dry_run)
    pdir = (cfg.get("pretty_dir") or "").strip()
    mdir = (cfg.get("model_dir") or "").strip()
    report = []
    lcsc, _slot = core.find_lcsc(values)
    existing = []
    try:
        existing = core.find_existing(path, [values[f] for f in core.PART_NUMBER_FIELDS])
    except Exception:  # noqa
        pass
    if not flow._confirm_mpns(name, values, lcsc):
        return {"status": "iptal", "message": "; ".join(ui.warnings) or "Üretici numaraları farklı."}, ui, notes, existing
    if lcsc and only and "lcsc" not in only and not _lcsc_slot_wanted(cfg, lcsc, name, ask=not dry_run):
        values = _blank_lcsc_slot(values, _slot)       # LCSC kodu yalnız indirme için kullanılır; yuvaya yazılmaz
    why = lcsc_other_part(cfg, res) if lcsc else ""
    if why:
        values = _blank_lcsc_slot(values, _slot)
        res.setdefault("notes", []).append(LCSC_NOT_IN_SLOT.format(why))
        ui.warnings.append(LCSC_NOT_IN_SLOT.format(why))
    ee, tmp = None, None
    want_ee = True
    if cfg.get("easyeda_enabled", True) and confirm_handler is not None and not dry_run and not lcsc:
        # Terminalde, ekleme onayı penceresinde: arka plandaki LCSC sorgusunun sorunları burada gösterilir (kullanıcı kabul edip ekleyebilir)
        msg = ("LCSC'de bu parça bulunamadı; sembol çizimi, footprint ve 3D model indirilmeyecek (metin alanları yazılır)."
               if not lcsc else "LCSC'de birden çok ürün eşleşti; ilki seçildi (" + lcsc + "); sembol çizimi, footprint ve 3D bu ürüne göre inecek.")
        if not ui.confirm("LCSC uyarısı", msg + "\n\nYine de eklensin mi?"):
            return {"status": "iptal", "message": "; ".join(ui.warnings) or "LCSC uyarısı kabul edilmedi."}, ui, notes, existing
    if lcsc and cfg.get("easyeda_enabled", True) and not only:       # bireysel arama: model açıkça istendi, sorulmaz
        want_ee = _ask_download(cfg, lcsc, name)
        if want_ee is None:
            return {"status": "iptal", "message": "İndirme sorusunda iptal edildi; hiçbir şey yazılmadı."}, ui, notes, existing
    try:
        if not want_ee:
            report.append("EasyEDA: kullanıcı sembol çizimi, footprint ve 3D indirmesini istemedi; yalnız metin alanları yazıldı.")
        elif cfg.get("easyeda_enabled", True):
            if lcsc:
                ui.set_status("EasyEDA'dan sembol çizimi, footprint ve 3D indiriliyor...")
                ee, tmp = _reuse_easyeda(res.get("_easyeda"), lcsc) or _download_easyeda(lcsc, ui)
            else:
                report.append("EasyEDA: LCSC numarası bulunamadı; sembol/footprint/3D indirilmedi.")
        ui.set_status("Kütüphaneye yazılıyor..." if not dry_run else "Önizleme hazırlanıyor...")
        out = flow.run(name, path, values, pdir, mdir, lcsc, ee, report)
        out["lcsc"] = lcsc or ""                       # LCSC numarası bulundu mu (boşsa LCSC yuvası boş kalır)
        ok = {"Mouser": res_api_ok(cfg, "mouser_ok"), "Digikey": res_api_ok(cfg, "dk_ok"), "Farnell": res_api_ok(cfg, "farnell_ok"),
              "LCSC": res_api_ok(cfg, "lcsc_ok")}
        only = res.get("_only") or []                  # bireysel arama sonucuysa yalnız o distribütör ve LCSC sorgulanmıştır: gerisi 'bulunamadı' sayılmaz
        if only:
            queried = {{"dk": "Digikey", "mouser": "Mouser", "farnell": "Farnell", "lcsc": "LCSC"}[k] for k in only if k in ("dk", "mouser", "farnell", "lcsc")}
            ok = {d: v and d in queried for d, v in ok.items()}
        out["missing_distributors"] = [d for d in (core.canon_dist(values.get(sl[0], "")) for sl in core.DIST_SLOTS)
                                       if d and ok.get(d) and not any(values.get(x[1]) for x in core.DIST_SLOTS
                                                                      if core.canon_dist(values.get(x[0], "")) == d)]
    finally:
        if tmp:
            shutil.rmtree(tmp, ignore_errors=True)
    return out, ui, notes, existing


def preview_add(cfg, mpn, library=None, distributor=None, footprint_library=None, project_dir=None, res=None,
                library_name=None, on_mismatch="skip", overwrite=(), symbol_name=None, duplicate="skip"):
    cfg, project = _apply_project(cfg, project_dir, library, footprint_library, create=False, name=library_name)
    if project:
        library = None
    cfg = _fp_cfg(cfg, footprint_library)
    out, ui, notes, existing = _run(cfg, mpn, library, distributor, dry_run=True, res=res, on_mismatch=on_mismatch,
                                    overwrite=overwrite, symbol_name=symbol_name, duplicate=duplicate)
    if out["status"] == "iptal":
        return {"will_write": False, "reason": out.get("message", ""), "warnings": ui.warnings}
    if out["status"] == "hata":
        raise ServiceError(out["message"])
    conflicts = [f"{r['label']}: {r['old']} Varsayılan: {r['default']}" for r in out["rows"]]
    return {"will_write": True, "symbol_name": out["name"], "library": out["library"],
            "action": out["symbol_result"], "footprint": out["footprint"],
            "footprint_library": (cfg.get("pretty_dir") or ""), "files_to_write": out["writes"], "backup": out["symbol_backup"],
            "conflicts": conflicts, "already_in_library": existing,
            "fields": _fields(out["values"]), "distributors": _slots(out["values"]),
            "report": out["report"], "notes": notes + ui.warnings,
            **_kept(ui),
            "next": "Yazmak için aynı komutu dry-run olmadan tekrarla.",
            **({"project": project} if project else {})}


def _kept(ui):
    """Üstüne yazılmayıp korunan dosyalar: çıktıda ne korunduğu ve hangi bayrakla yazılacağı."""
    if not ui.kept:
        return {}
    flag = {"footprint": "footprint", "model": "model"}
    return {"kept_files": {k: f"{v} Korundu; üstüne yazmak için overwrite={flag[k]} kullan." for k, v in ui.kept.items()}}


def add_part(cfg, mpn, library=None, confirm=False, distributor=None, duplicate="skip", footprint_library=None,
             project_dir=None, res=None, library_name=None, on_mismatch="skip", overwrite=(), symbol_name=None):
    if confirm is True:
        cfg, project = _apply_project(cfg, project_dir, library, footprint_library, create=True, name=library_name)
    else:
        cfg, project = _apply_project(cfg, project_dir, library, footprint_library, create=False, name=library_name)
    if project:
        library = None
    cfg = _fp_cfg(cfg, footprint_library)
    if confirm is not True:
        raise ServiceError("Yazılmadı: önizleme kipinde. Yazmak için dry-run olmadan çağır.")
    if res is None:
        res = _search(cfg, mpn, distributor)
    note = docs_note(cfg, res)
    res_notes = list(res.get("notes") or [])             # kayıt sırasında eklenen notlar panele girmez (GUI ile aynı)
    out, ui, notes, existing = _run(cfg, mpn, library, distributor, dry_run=False, duplicate=duplicate, res=res,
                                    on_mismatch=on_mismatch, overwrite=overwrite, symbol_name=symbol_name)
    if out["status"] == "iptal":
        msg = out.get("message") or "iptal edildi"
        extra = " ".join(w for w in ui.warnings if w not in msg)
        raise ServiceError("Yazılmadı: " + msg + (" " + extra if extra else ""))
    if out["status"] == "hata":
        raise ServiceError(out["message"])
    docs = save_part_docs(cfg, out["name"], dict(res, notes=res_notes), note)
    return {"written": True, "symbol_name": out["name"], "action": out["symbol_result"], "library": out["library"],
            "files_written": out["writes"], "backups": out["backups"], "report": out["report"] + docs, "lcsc": out.get("lcsc", ""),
            "missing_distributors": out.get("missing_distributors", []),
            "footprint_library": (cfg.get("pretty_dir") or ""), **_kept(ui),
            "reminder": "KiCad açıksa kütüphaneyi yeniden yükle (Sembol Düzenleyici'yi kapatıp aç)."}


# ---------------------------------------------------------------------------
# Kütüphanedeki sembolü okuma ve eksik distribütörleri doldurma
# ---------------------------------------------------------------------------
def _read_library(path):
    try:
        with open(path, encoding="utf-8") as f:
            return f.read()
    except OSError:
        raise ServiceError("Kütüphane dosyası okunamadı; henüz oluşturulmamış olabilir.")


def _find_symbol(text, query):
    """Ad ya da herhangi bir parça/distribütör numarasıyla sembol bulur. Dönüş: (ad, alanlar sözlüğü)."""
    q = core.norm(query)
    if not q:
        raise ServiceError("Sembol adı ya da parça numarası boş.")
    hits = []
    for sym in _symbols(text):
        props = {str(c[1]): str(c[2]) for c in sym if core.is_node(c, "property") and len(c) > 2}
        keys = {core.norm(str(sym[1]))}
        for f, v in props.items():
            if f in core.PART_NUMBER_FIELDS or f.startswith("Distributor Number"):
                if v.strip():
                    keys.add(core.norm(v))
        if q in keys:
            hits.append((str(sym[1]), props))
    if not hits:
        raise ServiceError(f"'{query}' kütüphanede bulunamadı.")
    if len(hits) > 1:
        raise ServiceError("Birden fazla sembol eşleşti: " + "; ".join(h[0] for h in hits[:5]))
    return hits[0]


def read_symbol(cfg, query, library=None):
    path = resolve_library(cfg, library)
    name, props = _find_symbol(_read_library(path), query)
    values = {f: props.get(f, "") for f in core.FIELD_NAMES}
    slots = _slots(values)
    slots += [{"distributor": props.get(nm, ""), "number": props.get(num, ""), "mpn": props.get(mpn, ""), "filled": True, "keys": [nm, num, mpn]}
              for nm, num, mpn in core.extra_slots(props) if props.get(num) or props.get(mpn)]
    for sl in slots:
        sl["mfr_key"] = core.mfr_field(sl["keys"][2])
        sl["manufacturer"] = props.get(sl["mfr_key"], "")
    custom = {k: v for k, v in props.items() if k not in core.FIELD_NAMES and not core.is_mfr_field(k)}   # üretici adları yuva satırlarında
    return {"symbol": name, "library": path, "fields": values, **({"custom_fields": custom} if custom else {}),
            "empty_fields": [k for k, v in values.items() if not v], "distributors": slots,
            "missing_distributors": [s["distributor"] for s in slots if not s["filled"] and s["distributor"] != "TME"]}   # TME: arama entegrasyonu yok, eksik sayılmaz


def near_candidates(cfg, text, name, filled, limit=3):
    """Boş kalan distribütörlerde numarası yakın ürünler: [{distributor, manufacturer, mpn, order_no}]. Hiçbiri yazılmaz."""
    sym = next(sy for sy in _symbols(text) if str(sy[1]) == name)
    props = core._prop_nodes(sym)
    mpn = next((_prop_text(props, sl[2]) for sl in core.DIST_SLOTS if _prop_text(props, sl[2])), "")
    if not mpn:
        return []
    have = {core.canon_dist(_prop_text(props, sl[0])) for sl in core.DIST_SLOTS if _prop_text(props, sl[1]) or _prop_text(props, sl[2])}
    have |= set(filled)
    api, want, out = _api(cfg), core.mpn_key(mpn), []
    for canon, key, ok in (("Digikey", "digikey", "dk_ok"), ("Mouser", "mouser", "mouser_ok"), ("Farnell", "farnell", "farnell_ok"),
                           ("TME", "tme", "tme_ok"), ("LCSC", "lcsc", "lcsc_ok")):
        if canon in have or not getattr(api, ok, lambda: False)():
            continue
        try:
            items = _individual_candidates(cfg, mpn, key, 0).get("items") or []
        except Exception:  # noqa  (aday listesi bilgi içindir: hata asıl işi bozmaz)
            continue
        near = [i for i in items if core.mpn_key(i.get("mpn")) and (want in core.mpn_key(i["mpn"]) or core.mpn_key(i["mpn"]) in want)]
        out += [{"distributor": _DIST_LABEL[key], "manufacturer": i.get("manufacturer", ""), "mpn": i["mpn"], "order_no": i.get("ref", "")}
                for i in near[:limit]]
    return out


NEAR_NOTE = "Adaylar yazılmadı; kullanıcı birini onaylarsa add_distributor(number=sipariş no, on_mismatch=add) ile eklenir."


def fill_distributors(cfg, query, library=None, confirm=False):
    """Sembolün boş distribütör yuvalarını üretici numarasıyla doldurur. confirm=true değilse yalnız önizler."""
    import threading
    path = resolve_library(cfg, library)
    text = _read_library(path)
    name, _ = _find_symbol(text, query)
    api = _api(cfg)
    if not (api.mouser_ok() or api.dk_ok() or api.farnell_ok() or api.lcsc_ok() or getattr(api, "tme_ok", lambda: False)()):
        raise ServiceError("API anahtarı yok; ayar dosyasına anahtarları gir.")
    try:
        edits, _desc, r = core.plan_fill_dists(api, text, core.dist_order(cfg), lambda i, n, nm: None,
                                              threading.Event(), only={name}, same_maker=same_maker)
    except core.requests.RequestException as e:
        raise ServiceError(f"Bağlantı hatası ({type(e).__name__}); internet erişimini kontrol et.")
    out = {"symbol": name, "library": path, "added": r["add"], "datasheet": r["ds"],
           "description_auto": r["desc_auto"], "not_found": r["notfound"], "no_mpn": r["nompn"],
           "skipped": r["skip"], "errors": r["err"], "already_full": bool(r["full"]),
           **({"mpn_from_name": r["from_name"]} if r["from_name"] else {})}
    made = []
    for line in r["add"]:                                 # "    Mouser ← no   (üretici no X, ÜRETİCİ, stok N)"
        try:
            if "(üretici no " in line and ", stok" in line:
                made.append((line.split()[0], line.rsplit(", stok", 1)[0].split(", ", 1)[1]))
        except IndexError:
            continue
    ref = made[0] if made else None
    try:                                                  # referans: sembolde zaten olan Digi-Key kaydının üreticisi
        sym = next(sy for sy in _symbols(text) if str(sy[1]) == name)
        props = core._prop_nodes(sym)
        num = next((_prop_text(props, sl[1]) for sl in core.DIST_SLOTS if core.canon_dist(_prop_text(props, sl[0])) == "Digikey"), "")
        found = api.dk_details(num) if made and num and api.dk_ok() else None
        ref = ("Digi-Key", core.dk_manufacturer(found)) if found else ref
    except Exception:  # noqa
        pass
    warnings = [MAKER_NOTE.format(d, m, ref[0], ref[1]) for d, m in made if not same_maker(m, ref[1])]
    if warnings:
        out["warnings"] = warnings
    near = near_candidates(cfg, text, name, [a for a in ("Digikey", "Mouser", "Farnell", "TME", "LCSC")
                                              if any(f"    {a:<8} ←" in line for line in r["add"])])
    if near:
        out["candidates"], out["candidates_note"] = near, NEAR_NOTE
    if not edits and not r.get("mfr"):
        out.update(written=False, message="Yazılacak bir değişiklik yok (eksikler bulunamadı ya da zaten tam).")
        return out
    if confirm is not True:
        out.update(written=False, next="Yazmak için aynı komutu dry-run olmadan tekrarla. Dolu alanlara dokunulmaz.")
        return out
    with core.library_lock(path):
        if _read_library(path) != text:
            raise ServiceError("Kütüphane işlem sırasında değişti; yazılmadı. Yeniden dene.")
        new = core.add_hidden_properties(core._set_prop_values(text, edits), r.get("mfr"))
        core.parse_sexpr(new)                                   # yapı sağlam mı
        backup = stamped_backup(path)
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(new)
    out.update(written=True, backup=backup,
               reminder="KiCad açıksa kütüphaneyi yeniden yükle (Sembol Düzenleyici'yi kapatıp aç).")
    out["notes"] = refresh_part_docs(cfg, name, library)
    return out


# ---------------------------------------------------------------------------
# Var olan sembole distribütör ekleme / kaldırma
# ---------------------------------------------------------------------------
_RES_KEY = {"mouser": "mouser", "digikey": "dk", "farnell": "farnell", "lcsc": "lcsc", "tme": "tme"}
_CANON = {"mouser": "Mouser", "digikey": "Digikey", "farnell": "Farnell", "lcsc": "LCSC", "tme": "TME"}


def _prop_text(props, field):
    node = props.get(field)
    return str(node[2]).strip() if node is not None and len(node) > 2 else ""


def _slot_index(props, canon, empty_only=False):
    """Sembolde bu distribütöre ayrılmış yuva (adı eşleşen); yoksa ilk adsız boş yuva. Bulunamazsa None."""
    for i, sl in enumerate(core.DIST_SLOTS):
        if core.canon_dist(_prop_text(props, sl[0])) == canon:
            return i
    for i, sl in enumerate(core.DIST_SLOTS):
        if not _prop_text(props, sl[0]) and not _prop_text(props, sl[1]) and not _prop_text(props, sl[2]):
            return i
    return None


def symbol_assets(cfg, props, drawing=True):
    """Sembolün çizimi, footprint'i ve 3D modeli diskte var mı (alan metnine değil dosyaya bakar). Dönüş: {drawing, footprint, model}."""
    pdir = (cfg.get("pretty_dir") or "").strip()
    fp_ref = _prop_text(props, "Footprint")
    out = {"drawing": bool(drawing), "footprint": False, "model": False}
    if not fp_ref or ":" not in fp_ref:
        return out
    nick, fname = fp_ref.split(":", 1)
    if not pdir or nick != core.pretty_nickname(pdir):
        out["footprint"] = out["model"] = True          # başka kütüphanenin footprint'i: bizim indireceğimiz bir şey yok
        return out
    path = os.path.join(pdir, fname + ".kicad_mod")
    if not os.path.isfile(path):
        return out
    out["footprint"] = True
    try:
        with open(path, encoding="utf-8") as f:
            m = re.search(r'\(model\s+"((?:[^"\\]|\\.)*)"', f.read())
    except OSError:
        m = None
    if m:
        paths = {k: (cfg.get(k) or "").strip() for k in ("model_dir", "model_var", "project_root")}
        out["model"] = bool(core.resolve_model(m.group(1), pdir, paths))
    return out


def _symbol_has_drawing(text, name):
    try:
        for s in _symbols(text):
            if str(s[1]) == name:
                gfx = core.gfx_from_symbol(s, "")
                return bool(core.symbol_pins(gfx))          # pini olmayan (genel şablon) çizim, EasyEDA çizimi sayılmaz: model indirilince yenilenir
    except ValueError:
        return False
    return False


def _write_text_edits(path, text, edits, mfr=None, replace=False):
    """mfr: {sembol: {üretici alanı: ad}} — gizli alan olarak eklenir ya da boşsa doldurulur (replace: doluyu da değiştirir)."""
    with core.library_lock(path):
        if _read_library(path) != text:
            raise ServiceError("Kütüphane işlem sırasında değişti; yazılmadı. Yeniden dene.")
        new = core.add_hidden_properties(core._set_prop_values(text, edits), mfr, replace)
        core.parse_sexpr(new)
        backup = stamped_backup(path)
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(new)
    return backup


def write_res_to_symbol(cfg, query, res, library=None, confirm=False, overwrite=False, protect=False):
    """Bellekteki arama sonucunu (res) VAR OLAN bir sembole yazar; distribütöre yeniden sorulmaz. Yalnız BOŞ alanlar doldurulur:
    25 alanın boş olanları ve dolu distribütör yuvaları (aynı distribütörün yuvası ya da ilk boş yuva). Dolu alana dokunulmaz,
    sembol adı değişmez. init ile açılan boş bileşen ya da 'Yalnız X' aramasıyla tek yuva doldurma için.
    overwrite=True: dolu alanların ve aynı distribütörün dolu yuvasının üstüne de yazılır. 'changes': dolu olup farklı olanlar (alan, eski, yeni)."""
    path = resolve_library(cfg, library)
    text = _read_library(path)
    name, _p = _find_symbol(text, query)
    node = next(sy for sy in _symbols(text) if str(sy[1]) == name)
    props = core._prop_nodes(node)
    _n, values, _t, notes = _build(cfg, res)
    slot_fields = {f for sl in core.DIST_SLOTS for f in sl}
    edits, fields, slots, skipped, changes, kept_prio = [], [], [], [], [], []
    # Öncelik (Adem kararı 05.12.2026): genel alanlar (Value, Datasheet, Description ...) ve ad distribütör sırasına (dist_order) göre ezilir.
    order = core.dist_order(cfg)
    rank = {d: i for i, d in enumerate(order)}
    have = [core.canon_dist(_prop_text(props, sl[0])) for sl in core.DIST_SLOTS
            if _prop_text(props, sl[0]) and (_prop_text(props, sl[1]) or _prop_text(props, sl[2]))]
    incoming = [d for d, k in (("Mouser", "mouser"), ("Digikey", "dk"), ("Farnell", "farnell"), ("LCSC", "lcsc"), ("TME", "tme")) if res.get(k)]
    cur_best = min((rank.get(d, 99) for d in have), default=None)
    new_best = min((rank.get(d, 99) for d in incoming), default=99)
    sym_mpn0 = next((_prop_text(props, sl[2]) for sl in core.DIST_SLOTS if _prop_text(props, sl[2])), "")
    differs = bool(sym_mpn0 and core.clean(res.get("mpn")) and core.mpn_key(sym_mpn0) != core.mpn_key(core.clean(res.get("mpn"))))
    if cur_best is None or new_best < cur_best:
        policy = "auto"                                                    # daha yüksek öncelik: düşük önceliklinin alanlarını HER ZAMAN ezer
    elif new_best == cur_best:
        policy = "ask" if differs else "auto"                              # eşit öncelik: aynı parça güncellenir, farklı parçaysa sorulur
    else:
        policy = "keep"                                                    # daha düşük öncelik: genel alanlara dokunulmaz, sorulmaz
    if protect:
        policy = "keep"                                                    # toplu güncellemede "eskiyi koru": dolu alan ezilmez
    for f in core.FIELD_NAMES:
        if f in slot_fields or not values.get(f) or f not in props:
            continue
        if _prop_text(props, f):
            if _prop_text(props, f) != values[f]:
                if policy == "keep":
                    kept_prio.append(f)
                    continue
                if policy == "auto":
                    edits.append((props[f], values[f]))
                    fields.append(f)
                    continue
                changes.append({"field": f, "old": _prop_text(props, f), "new": values[f]})
                if overwrite:
                    edits.append((props[f], values[f]))
                    fields.append(f)
                else:
                    skipped.append(f)
            continue
        edits.append((props[f], values[f]))
        fields.append(f)
    used, mfr = set(), {}
    for src_i, (nm, num, mpn) in enumerate(core.DIST_SLOTS):
        if not (values.get(num) or values.get(mpn)):
            continue
        canon = core.canon_dist(values.get(nm, ""))
        idx = next((i for i, sl in enumerate(core.DIST_SLOTS) if i not in used and canon
                    and core.canon_dist(_prop_text(props, sl[0])) == canon), None)
        if idx is None:
            idx = next((i for i, sl in enumerate(core.DIST_SLOTS) if i not in used
                        and not any(_prop_text(props, f) for f in sl)), None)
        label = values.get(nm, "") or "?"
        if idx is None:
            skipped.append(f"{label} (boş yuva yok)")
            continue
        used.add(idx)
        tgt = core.DIST_SLOTS[idx]
        if values.get(core.MFR_FIELDS[src_i]):             # bu yuvanın üretici adı: boşsa (eski kütüphane) doldurulur
            mfr[core.MFR_FIELDS[idx]] = values[core.MFR_FIELDS[src_i]]
        if _prop_text(props, tgt[1]) or _prop_text(props, tgt[2]):
            old_no = _prop_text(props, tgt[1]) or _prop_text(props, tgt[2])
            new_no = values.get(num) or values.get(mpn)
            if old_no == new_no and _prop_text(props, tgt[2]) == values.get(mpn, ""):
                continue                                   # aynı kayıt: değişiklik yok
            changes.append({"field": f"{label} ({tgt[1]})", "old": old_no, "new": new_no})
            if not overwrite:
                skipped.append(f"{label} (yuva dolu)")
                continue
            for src, dst in zip((nm, num, mpn), tgt):
                if dst in props and _prop_text(props, dst) != values.get(src, ""):
                    edits.append((props[dst], values.get(src, "")))
            slots.append(f"{label} {new_no}")
            continue
        for src, dst in zip((nm, num, mpn), tgt):
            if values.get(src) and dst in props and not _prop_text(props, dst):
                edits.append((props[dst], values[src]))
        slots.append(f"{label} {values.get(num) or values.get(mpn)}")
    main = "Manufacturer Product Number"                  # ana üretici no: 1. yuvanın alanı; veri başka yuvadan geldiyse de yazılır
    sym_mpn = next((_prop_text(props, sl[2]) for sl in core.DIST_SLOTS if _prop_text(props, sl[2])), "")   # sembolün kendi numarası
    if main in props and not _prop_text(props, main) and not any(nd is props[main] for nd, _v in edits) and (overwrite or not sym_mpn):
        mpn_value = core.clean(res.get("mpn")) or next((values.get(sl[2]) for sl in core.DIST_SLOTS if values.get(sl[2])), "")
        if mpn_value:
            edits.append((props[main], mpn_value))
            fields.append(main)
    out = {"symbol": name, "library": path, "fields": fields, "slots": slots, "notes": notes,
           "priority": {"policy": policy, "current": order[cur_best] if cur_best is not None and cur_best < len(order) else None,
                        "incoming": order[new_best] if new_best < len(order) else None}}
    if kept_prio:
        out["kept_by_priority"] = kept_prio
    if skipped:
        out["kept"] = skipped
    if changes:
        out["changes"] = changes
    new_mpn = core.clean(res.get("mpn"))
    if sym_mpn and new_mpn and core.mpn_key(sym_mpn) != core.mpn_key(new_mpn):
        out["mpn_mismatch"] = {"symbol": sym_mpn, "staged": new_mpn}
    mfr = {f: v for f, v in mfr.items() if v and (overwrite or not _prop_text(props, f))}     # dolu üretici adına dokunulmaz
    fields += list(mfr)
    if not edits and not mfr:
        return dict(out, written=False, message="Yazılacak boş alan ya da yuva yok; dolu alanlara dokunulmadı.")
    if confirm is not True:
        return dict(out, written=False, next="Yazmak için aynı işlemi dry-run olmadan tekrarla.")
    backup = _write_text_edits(path, text, edits, {name: mfr}, overwrite)
    out["notes"] = list(out.get("notes") or []) + save_part_docs(cfg, name, res)
    return dict(out, written=True, backup=backup, reminder="KiCad açıksa kütüphaneyi yeniden yükle (Sembol Düzenleyici'yi kapatıp aç).")


@functools.lru_cache(maxsize=2)
def _symbols(text):
    """Kütüphane metnindeki semboller. Bir kayıt ve ardından ekranın yenilenmesi aynı metni defalarca okur; ağaç yalnız OKUNUR
    (yazma, metin üzerinde konumlarla yapılır)."""
    return tuple(core.top_symbols(core.parse_sexpr(text)))


def _symbol_props(text, symbol):
    return core._prop_nodes(next(s for s in _symbols(text) if str(s[1]) == symbol))


def _set_row(text, symbol, path, fields, values):
    for field, value in zip(fields, values):
        text = _set_field(text, symbol, path, field, value)[1] or text
    return text


def _put_row(text, symbol, path, row):
    """Elle yazılan bir dağıtıcı satırı (arama yok). Tanınan ad kendi yuvasına, diğerleri 6. yuvadan sonrasına."""
    clean = lambda v: str(v or "").replace("\r", " ").replace("\n", " ").strip()           # noqa: E731
    name, number, mpn = (clean((row or {}).get(k)) for k in ("name", "number", "mpn"))
    if not name or len(name) > 40 or '"' in name:
        raise ServiceError("Dağıtıcı adı boş, çok uzun ya da geçersiz.")
    if not number or len(number) > 200:
        raise ServiceError("Sipariş numarası gerekli.")
    props = _symbol_props(text, symbol)
    if any(f not in props for sl in core.DIST_SLOTS for f in sl):
        raise ServiceError("Sembolde distribütör alanları eksik (önce 25 alana tamamla).")
    extras, canon = core.extra_slots(props), core.canon_dist(name)
    filled = lambda sl: _prop_text(props, sl[1]) or _prop_text(props, sl[2])                  # noqa: E731
    same = lambda sl: (core.canon_dist(_prop_text(props, sl[0])) == canon if canon            # noqa: E731
                       else _prop_text(props, sl[0]).lower() == name.lower())
    if any(same(sl) and filled(sl) for sl in [*core.DIST_SLOTS, *extras]):
        raise ServiceError(f"'{name}' bu sembolde zaten var.")
    mpn = mpn or next((_prop_text(props, x[2]) for x in core.DIST_SLOTS if _prop_text(props, x[2])), "")
    if canon:
        sl = next((x for x in core.DIST_SLOTS if same(x)), None) or next(
            (x for x in core.DIST_SLOTS if not _prop_text(props, x[0]) and not filled(x)), None)
        if sl is None:
            raise ServiceError("Sembolde boş dağıtıcı yuvası yok; önce birini kaldır.")
        name = _prop_text(props, sl[0]) or canon
    else:
        sl = next((x for x in extras if not filled(x)), None)
        if sl is None:                                   # beş yuvaya dokunulmaz: sıradaki numarayla yeni alanlar açılır
            n = max([len(core.DIST_SLOTS), *(int(x[0].split()[-1]) for x in extras)]) + 1
            sl = (f"Distributor {n}", f"Distributor Number {n}", f"Manufacturer Product Number {n}")
    text = _set_row(text, symbol, path, sl, (name, number, mpn))
    maker = clean((row or {}).get("maker"))
    return _set_field(text, symbol, path, core.mfr_field(sl[2]), maker)[1] or text if maker else text


def _drop_row(text, symbol, path, name_field):
    props = _symbol_props(text, symbol)
    extras = core.extra_slots(props)
    sl = next((x for x in [*core.DIST_SLOTS, *extras] if x[0] == name_field and x[0] in props), None)
    if sl is None:
        raise ServiceError("Silinecek dağıtıcı satırı bulunamadı.")
    name = _prop_text(props, sl[0])
    if sl in extras:
        name = ""
    elif core.is_custom_dist(name):                      # beşli yuva yeniden kullanılabilsin
        used = {core.canon_dist(_prop_text(props, x[0])) for x in core.DIST_SLOTS}
        name = next((n for n in core.DIST_NAMES if n not in used), "")
    text = _set_row(text, symbol, path, sl, (name, "", ""))
    mf = core.mfr_field(sl[2])
    return _set_field(text, symbol, path, mf, "")[1] or text if mf in props else text          # satırın üretici adı da gider


def add_custom_distributor(cfg, query, name, number, mpn=None, library=None, confirm=False):
    """Kullanıcının kendi dağıtıcısını sembolün boş bir yuvasına yazar (son boş yuva: tanınan dağıtıcıların önceliği bozulmaz).
    Arama yapılmaz; stok ve fiyat bilgisi gelmez. mpn boşsa sembolün üretici numarası yazılır."""
    clean = lambda v: str(v or "").replace("\r", " ").replace("\n", " ").strip()           # noqa: E731
    name, number, mpn = clean(name), clean(number), clean(mpn)
    if not name or len(name) > 40 or '"' in name:
        raise ServiceError("Dağıtıcı adı boş, çok uzun ya da geçersiz.")
    if core.canon_dist(name):
        raise ServiceError("Bu dağıtıcı listede var; listeden seç.")
    if not number or len(number) > 200:
        raise ServiceError("Sipariş numarası gerekli.")
    path = resolve_library(cfg, library)
    text = _read_library(path)
    symbol, _ = _find_symbol(text, query)
    props = core._prop_nodes(next(s for s in _symbols(text) if str(s[1]) == symbol))
    if any(f not in props for sl in core.DIST_SLOTS for f in sl):
        raise ServiceError("Sembolde distribütör alanları eksik (önce 25 alana tamamla).")
    mpn = mpn or next((_prop_text(props, x[2]) for x in core.DIST_SLOTS if _prop_text(props, x[2])), "")
    new_text = _put_row(text, symbol, path, {"name": name, "number": number, "mpn": mpn})
    result = {"symbol": symbol, "library": path, "distributor": name, "number": number, "mpn": mpn, "written": False}
    if confirm is not True:
        return result
    return dict(result, **_write_checked(path, text, new_text))


def _remove_custom(cfg, query, distributor, library, confirm):
    path = resolve_library(cfg, library)
    text = _read_library(path)
    name, _ = _find_symbol(text, query)
    props = core._prop_nodes(next(s for s in _symbols(text) if str(s[1]) == name))
    want = distributor.strip().lower()
    extras = core.extra_slots(props)
    sl = next((x for x in [*core.DIST_SLOTS, *extras] if x[0] in props and _prop_text(props, x[0]).lower() == want), None)
    if sl is None:
        raise ServiceError("distributor şunlardan biri olmalı: mouser, digikey, farnell, lcsc, tme.")
    used = {core.canon_dist(_prop_text(props, x[0])) for x in core.DIST_SLOTS}
    back = "" if sl in extras else next((n for n in core.DIST_NAMES if n not in used), "")   # beşli yuva yeniden kullanılabilsin
    out = {"symbol": name, "library": path, "distributor": _prop_text(props, sl[0]),
           "removed": {"number": _prop_text(props, sl[1]), "mpn": _prop_text(props, sl[2])}, "written": False}
    if confirm is not True:
        return out
    mf = core.mfr_field(sl[2])
    new_text = core._set_prop_values(text, [(props[sl[0]], back), (props[sl[1]], ""), (props[sl[2]], ""),
                                            *([(props[mf], "")] if mf in props else [])])
    return dict(out, **_write_checked(path, text, new_text))


def remove_distributor(cfg, query, distributor, library=None, confirm=False):
    """Sembolün bir distribütör yuvasını boşaltır: numara ve üretici no silinir, yuva adı kalır, diğer yuvalar kaymaz."""
    if core.is_custom_dist(distributor):
        return _remove_custom(cfg, query, distributor, library, confirm)
    dkey = dist_key(distributor)
    if not dkey:
        raise ServiceError("distributor şunlardan biri olmalı: mouser, digikey, farnell, lcsc, tme.")
    path = resolve_library(cfg, library)
    text = _read_library(path)
    name, _ = _find_symbol(text, query)
    sym = next(s for s in _symbols(text) if str(s[1]) == name)
    props = core._prop_nodes(sym)
    if any(f not in props for sl in core.DIST_SLOTS for f in sl):
        raise ServiceError("Sembolde distribütör alanları eksik (önce 25 alana tamamla).")
    canon = _CANON[dkey]
    idx = next((i for i, sl in enumerate(core.DIST_SLOTS) if core.canon_dist(_prop_text(props, sl[0])) == canon
                and (_prop_text(props, sl[1]) or _prop_text(props, sl[2]))), None)
    label = _DIST_LABEL[dkey]
    if idx is None:
        return {"symbol": name, "library": path, "distributor": label, "removed": {}, "written": False,
                "message": f"{label} yuvası zaten boş."}
    sl = core.DIST_SLOTS[idx]
    removed = {"number": _prop_text(props, sl[1]), "mpn": _prop_text(props, sl[2])}
    out = {"symbol": name, "library": path, "distributor": label, "removed": removed, "written": False}
    if confirm is not True:
        out["next"] = "Silmek için aynı komutu dry-run olmadan tekrarla. Diğer yuvalar değişmez."
        return out
    mf = core.mfr_field(sl[2])
    out.update(written=True, backup=_write_text_edits(path, text, [(props[sl[1]], ""), (props[sl[2]], ""),
                                                                   *([(props[mf], "")] if mf in props else [])]),
               reminder="KiCad açıksa kütüphaneyi yeniden yükle (Sembol Düzenleyici'yi kapatıp aç).")
    return out


def add_distributor(cfg, query, distributor, number=None, library=None, confirm=False, res=None,
                    on_mismatch="skip", overwrite=(), easyeda=True, rename=None):
    """Bkz. _add_distributor. rename: True/False/None. Yuva dolunca, aynı distribütörün kaydından üretilen sembol adı mevcut adla farklıysa:
    True yeniden adlandırır; None terminalde sorulur (varsayılan cevap: bu distribütör name_source ise evet), sorulamıyorsa adlandırılmaz.
    Şemalardaki 'KÜTÜPHANE:ESKİ' bağlantıları GÜNCELLENMEZ (çıktıda uyarı)."""
    out = _add_distributor(cfg, query, distributor, number, library, confirm, res, on_mismatch, overwrite, easyeda)
    sug = out.pop("_name_suggest", None)
    if not sug or sug["old"] == sug["new"]:
        if out.get("written"):
            out["notes"] = list(out.get("notes") or []) + refresh_part_docs(cfg, out["symbol"], library)
        return out
    old, new = sug["old"], sug["new"]
    path = out["library"]
    info = {"from": old, "to": new}
    if new in core.library_symbol_names(path):
        info["applied"] = False
        info["reason"] = f"'{new}' adlı sembol zaten var."
    else:
        want = rename
        if want is None and confirm is True and rename_handler is not None:
            want = bool(rename_handler(old, new, sug["default"]))
        if want and confirm is True and out.get("written"):
            with core.library_lock(path):
                text = _read_library(path)
                new_text = core.rename_symbol_text(text, old, new)
                core.parse_sexpr(new_text)
                bk = stamped_backup(path)
                with open(path, "w", encoding="utf-8", newline="\n") as fh:
                    fh.write(new_text)
            info.update(applied=True, backup=bk, warning="Şemalardaki 'KÜTÜPHANE:ESKİ' bağlantıları güncellenmedi; şemada sembolü yeniden seç ya da Araçlar > Kütüphane bakımı'nı kullan.")
            out["symbol"] = new
        else:
            info["applied"] = False
            info["hint"] = "Sembol adını bu distribütörün kaydına göre değiştirmek için: --rename-symbol (MCP: rename_symbol=true)."
    out["rename"] = info
    if out.get("written"):
        out["notes"] = list(out.get("notes") or []) + refresh_part_docs(cfg, out["symbol"], library)
    return out


def _add_distributor(cfg, query, distributor, number=None, library=None, confirm=False, res=None,
                     on_mismatch="skip", overwrite=(), easyeda=True):
    """Var olan sembolün BOŞ yuvasına distribütör kaydı ekler (dolu alanlara dokunmaz). Yalnız seçilen distribütör ve LCSC
    sorgulanır. LCSC bulunursa (sembol çizimi, footprint ve 3D zaten varsa sorgulanmaz) boş LCSC yuvası da dolar ve
    EasyEDA verisi indirilir; diskte var olan dosyanın üstüne yalnız `overwrite` ile yazılır, aksi hâlde korunur.
    number: aranacak numara ya da metin (boşsa sembolün üretici numarası); res: önceden aranmış sonuç."""
    dkey = dist_key(distributor)
    if not dkey:
        raise ServiceError("distributor şunlardan biri olmalı: mouser, digikey, farnell, lcsc, tme.")
    overwrite = parse_overwrite(overwrite)
    label, canon = _DIST_LABEL[dkey], _CANON[dkey]
    path = resolve_library(cfg, library)
    text = _read_library(path)
    name, _ = _find_symbol(text, query)
    sym = next(s for s in _symbols(text) if str(s[1]) == name)
    props = core._prop_nodes(sym)
    if any(f not in props for sl in core.DIST_SLOTS for f in sl):
        raise ServiceError("Sembolde distribütör alanları eksik (önce 25 alana tamamla).")
    sym_mpn = next((_prop_text(props, f) for f in core.PART_NUMBER_FIELDS if _prop_text(props, f)), "")
    assets = symbol_assets(cfg, props, _symbol_has_drawing(text, name))
    skip_lcsc = dkey != "lcsc" and (not easyeda or all(assets.values()))   # model istenmediyse ya da üçü de varsa LCSC'ye gidilmez
    if res is None:
        q = " ".join(str(number or sym_mpn or "").split())
        if not q:
            raise ServiceError("Aranacak numara yok; numara ver.")
        res = _search(cfg, q, dkey)                     # yalnız seçilen distribütör sorgulanır
        global last_result
        last_result = res                               # arayüz: önizlemeden sonra yazarken yeniden sorgulamasın
    found = res.get(_RES_KEY[dkey])
    if not found:
        raise ServiceError(f"{label}'de bulunamadı.")
    if dkey != "lcsc" and not skip_lcsc and cfg.get("easyeda_enabled", True):
        try:
            _ensure_lcsc(cfg, res, sym_mpn or None)      # model istendi: LCSC ürünü kurallı temin edilir (sessiz seçim yok)
        except (ChoiceNeeded, ChoiceError):
            raise
        except ServiceError as e:
            res.setdefault("notes", []).append(str(e))
    new_mpn = core.clean(res.get("mpn"))
    ui = HeadlessUI(cfg, "", "skip", overwrite)
    ui.mismatch_ok = on_mismatch == "add"
    ui.details = distributor_details(res)
    if sym_mpn and new_mpn and core.mpn_key(sym_mpn) != core.mpn_key(new_mpn):
        if not ui.confirm("Üretici numaraları farklı",
                          f"Sembolün üretici numarası: {sym_mpn}\n{label} ürünü: {new_mpn}\n\nYine de eklensin mi?"):
            raise ServiceError("Yazılmadı: " + "; ".join(ui.warnings))
    _n, values, _t = core.build_values(res, core.dist_order(cfg))
    new_slots, new_mfr = {}, {}
    for src_i, sl in enumerate(core.DIST_SLOTS):
        c = core.canon_dist(values.get(sl[0], ""))
        if c and (values.get(sl[1]) or values.get(sl[2])):
            new_slots[c] = (values[sl[1]], values[sl[2]])
            new_mfr[c] = core.clean(values.get(core.MFR_FIELDS[src_i]))      # bu kaydın üretici adı
    plan, notes, edits, mfr = [], [], [], {}
    slot_cands = [canon]
    if dkey != "lcsc" and res.get("lcsc") and not skip_lcsc:       # model için temin edilen LCSC verisi: yuvaya yalnız kullanıcı isterse girer
        _lc, _s0 = core.find_lcsc(values)
        why = lcsc_other_part(cfg, dict(res, mpn=sym_mpn or res.get("mpn")))
        if why:
            notes.append(LCSC_NOT_IN_SLOT.format(why))
        elif _lcsc_slot_wanted(cfg, _lc, name, ask=confirm is True):
            slot_cands.append("LCSC")
        else:
            notes.append("LCSC yuvası boş bırakıldı; doldurmak için: select ID, search NUMARA (Yalnız LCSC), b.")
    for c in dict.fromkeys(slot_cands):
        if c not in new_slots:
            continue
        i = _slot_index(props, c)
        if i is None:
            notes.append(f"{c} için boş yuva yok.")
            continue
        sl = core.DIST_SLOTS[i]
        num, mpn = new_slots[c]
        cur = (_prop_text(props, sl[1]), _prop_text(props, sl[2]))
        if cur[0] or cur[1]:
            notes.append(f"{c} yuvası dolu ({cur[0] or cur[1]}); dokunulmadı. Değiştirmek için önce remove-distributor.")
            continue
        edits += [(props[sl[0]], c), (props[sl[1]], num), (props[sl[2]], mpn)]
        if new_mfr.get(c) and not _prop_text(props, core.MFR_FIELDS[i]):          # dolu üretici adına dokunulmaz
            mfr[core.MFR_FIELDS[i]] = new_mfr[c]
        plan.append({"distributor": c, "number": num, "mpn": mpn, "slot": i + 1})
    out = {"symbol": name, "library": path, "distributor": label, "filled": plan, "notes": notes + (res.get("notes") or [])}
    if plan:                                           # bu distribütörün kaydından üretilecek ad (varsayılan cevap: name_source bu distribütörse evet)
        try:
            nm_new = core.sanitize_name(core.build_values(res, core.dist_order(cfg), canon)[0])
        except Exception:  # noqa
            nm_new = ""
        if nm_new:
            out["_name_suggest"] = {"old": name, "new": nm_new, "default": core.name_source(cfg) == canon}
    lcsc_found = res.get("lcsc") and not skip_lcsc
    if skip_lcsc and easyeda:
        out["notes"].append("Sembol çizimi, footprint ve 3D zaten var; LCSC sorgulanmadı.")
    use_ee = bool(lcsc_found and easyeda and cfg.get("easyeda_enabled", True))      # model açıkça istendi: indirme sorulmaz
    if not use_ee:
        if not edits:
            out.update(written=False, message="Yazılacak bir değişiklik yok.")
            return out
        if confirm is not True:
            out.update(written=False, next="Yazmak için aynı komutu dry-run olmadan tekrarla.")
            return out
        out.update(written=True, backup=_write_text_edits(path, text, edits, {name: mfr}),
                   reminder="KiCad açıksa kütüphaneyi yeniden yükle (Sembol Düzenleyici'yi kapatıp aç).")
        return out
    # EasyEDA: var olan sembol güncellenir; çizim/footprint/3D için dosya bazında karar (varsayılan: koru)
    merged = {f: _prop_text(props, f) for f in core.FIELD_NAMES}
    for node, val in edits:
        merged[str(node[1])] = val
    merged.update(mfr)                                 # doldurulan yuvanın üretici adı (gizli alan)
    lcsc, _slot = core.find_lcsc(merged)
    lcsc = lcsc or core.find_lcsc(values)[0]            # LCSC yuvası boş bırakıldıysa kod arama sonucundan
    pdir, mdir = (cfg.get("pretty_dir") or "").strip(), (cfg.get("model_dir") or "").strip()
    flow = core.SaveFlow(cfg, ui, res, dry_run=confirm is not True)
    flow.update_name = name
    ee, tmp, report = None, None, []
    try:
        if lcsc:
            ui.set_status("EasyEDA'dan sembol çizimi, footprint ve 3D indiriliyor...")
            ee, tmp = _download_easyeda(lcsc, ui)
        r = flow.run(name, path, merged, pdir, mdir, lcsc, ee, report)
    finally:
        if tmp:
            shutil.rmtree(tmp, ignore_errors=True)
    if r["status"] == "hata":
        raise ServiceError(r["message"])
    if r["status"] == "iptal":
        raise ServiceError("Yazılmadı: " + (r.get("message") or "iptal edildi"))
    out.update(written=confirm is True, report=report, files=r.get("writes") or flow.writes, **_kept(ui))
    if confirm is not True:
        out["next"] = "Yazmak için aynı komutu dry-run olmadan tekrarla."
    else:
        out.update(backups=flow.backups, reminder="KiCad açıksa kütüphaneyi yeniden yükle (Sembol Düzenleyici'yi kapatıp aç).")
    return out


# Sembolün sonradan indirilebilen üç dosyası; numaralar alan numaralarının (1-25) devamıdır (get çıktısı, fetch komutu)
FILE_KINDS = ("drawing", "footprint", "model")
_FILE_OVERWRITE = {"drawing": "symbol", "footprint": "footprint", "model": "model"}


def fetch_files(cfg, query, library=None, items=None, confirm=False, overwrite=()):
    """Var olan sembole sonradan sembol çizimi, footprint ve 3D model indirir (LCSC numarası üzerinden EasyEDA). items: FILE_KINDS'ten
    istenenler; boşsa eksik olanların hepsi. Var olan dosyanın üstüne yalnız `overwrite` ile yazılır. confirm=False: indirmeden yalnız plan."""
    overwrite = parse_overwrite(overwrite)
    path = resolve_library(cfg, library)
    text = _read_library(path)
    name, _ = _find_symbol(text, query)
    sym = next(s for s in _symbols(text) if str(s[1]) == name)
    props = core._prop_nodes(sym)
    assets = symbol_assets(cfg, props, _symbol_has_drawing(text, name))
    asked = list(items or [])
    want, notes = [], []
    for k in (asked or FILE_KINDS):
        if k not in FILE_KINDS:
            raise ServiceError("Dosya türü: drawing (26), footprint (27) ya da model (28).")
        if assets[k] and _FILE_OVERWRITE[k] not in overwrite:
            if asked:
                notes.append(f"{k} zaten var; üstüne yazmak için overwrite={_FILE_OVERWRITE[k]}.")
            continue
        want.append(k)
    out = {"symbol": name, "library": path, "assets": assets, "wanted": want, "written": False, "notes": notes}
    if not want:
        out["message"] = "İndirilecek eksik dosya yok." if not notes else "Hiçbir dosya indirilmedi: " + " ".join(notes)
        return out
    if "model" in want and "footprint" not in want:          # 3D model footprint'e bağlanır: tek başına (footprint yokken de) istenemez
        raise ServiceError("3D model footprint'e bağlanır; footprint (27) ile birlikte iste ya da 27 için overwrite=footprint ver.")
    # 'easyeda_enabled' yalnız KAYDEDERKEN kendiliğinden indirmeyi yönetir; burada indirme açıkça istendi (arayüzdeki 'Model indir' gibi)
    merged = {f: _prop_text(props, f) for f in core.FIELD_NAMES}
    from_slot = core.find_lcsc(merged)[0]
    lcsc = str(cfg.get("_lcsc") or "").strip().upper() or from_slot
    if not lcsc:             # LCSC yuvası boş: kod sembolün üretici numarasıyla kurallı temin edilir (birebir tek ürün; belirsizse sorulur)
        sym_mpn = next((_prop_text(props, f) for f in core.PART_NUMBER_FIELDS if _prop_text(props, f)), "")
        if not any(_prop_text(props, sl[1]) for sl in core.DIST_SLOTS):
            # Sembolde hiç distribütör yok: LCSC'de kendiliğinden aranmaz; kullanıcıdan LCSC araması istenir (terminalde sorulur)
            hint = ("Sembolde hiç distribütör yok; model için önce LCSC araması gerekir: select ID, search NUMARA (Yalnız LCSC), b "
                    "(MCP: add_distributor distributor=lcsc) ya da LCSC kodunu ver (--lcsc KOD / lcsc=KOD).")
            if lcsc_search_handler is None or confirm is not True:
                raise ServiceError(hint)
            slot = lcsc_search_handler(name, sym_mpn)
            if slot is None:
                raise ServiceError("LCSC araması yapılmadı; model indirilmedi. " + hint)
            if cfg.get("_lcsc_slot") is None:          # yuva kararı bu soruda verildi: ayrıca sorulmaz
                cfg = dict(cfg, _lcsc_slot=bool(slot))
        tmp_res = {"mpn": sym_mpn, "notes": []}
        lcsc = core.clean(_ensure_lcsc(cfg, tmp_res, sym_mpn).get("productCode"))
        notes.extend(tmp_res["notes"])
        notes.append(f"LCSC ürünü bulundu: {lcsc}.")
    pdir, mdir = (cfg.get("pretty_dir") or "").strip(), (cfg.get("model_dir") or "").strip()
    if "footprint" in want and not pdir:
        raise ServiceError("Footprint kütüphanesi seçilmemiş (ayarda pretty_dir).")
    if "model" in want and not mdir:
        raise ServiceError("3D model klasörü seçilmemiş (ayarda model_dir).")
    out["lcsc"] = lcsc
    if confirm is not True:
        out["next"] = "İndirmek için aynı komutu dry-run olmadan tekrarla."
        return out
    ui = HeadlessUI(cfg, "", "skip", frozenset(_FILE_OVERWRITE[k] for k in want if assets[k]))
    flow = core.SaveFlow(cfg, ui, None, dry_run=False)
    flow.update_name = name
    ee, tmp, report = None, None, []
    try:
        ui.set_status("EasyEDA'dan sembol çizimi, footprint ve 3D indiriliyor...")
        ee, tmp = _download_easyeda(lcsc, ui)
        if ee is None:
            raise ServiceError("EasyEDA'dan indirilemedi: " + " ".join(ui.warnings))
        if "footprint" not in want:
            ee["fp"], ee["model"] = "", ""
        elif "model" not in want:
            ee["model"] = ""
        r = flow.run(name, path, merged, pdir, mdir, lcsc, ee, report)
    finally:
        if tmp:
            shutil.rmtree(tmp, ignore_errors=True)
    if r["status"] == "hata":
        raise ServiceError(r["message"])
    if r["status"] == "iptal":
        raise ServiceError("Yazılmadı: " + (r.get("message") or "iptal edildi"))
    text2 = _read_library(path)
    sym2 = next(s for s in core.top_symbols(core.parse_sexpr(text2)) if str(s[1]) == name)
    out.update(written=True, report=report, files=r.get("writes") or flow.writes, backups=flow.backups,
               assets=symbol_assets(cfg, core._prop_nodes(sym2), _symbol_has_drawing(text2, name)),
               reminder="KiCad açıksa kütüphaneyi yeniden yükle (Sembol Düzenleyici'yi kapatıp aç).", **_kept(ui))
    try:                                             # indirilenleri geri oku; yalnız sorun varsa dikkat çek
        v = verify_symbol(cfg, name, library)
        out["verify"] = {"ok": v["ok"], "problems": v["problems"], "not_verified": v["not_verified"][:1]}
    except (ServiceError, OSError, ValueError):
        out["verify"] = {"ok": None, "problems": ["İndirilen dosyalar geri okunamadı; verify_symbol ile kontrol et."]}
    if not from_slot:                                # LCSC yuvası boştu: LCSC verisi yuvaya da girilsin mi?
        wanted = _lcsc_slot_wanted(cfg, lcsc, name)
        sym_part = next((_prop_text(core._prop_nodes(sym2), sl[2]) for sl in core.DIST_SLOTS
                         if _prop_text(core._prop_nodes(sym2), sl[2])), "")
        why = _lcsc_differs_from_symbol(cfg, sym_part, lcsc) if wanted else ""
        if why:
            out["notes"].append(LCSC_NOT_IN_SLOT.format(why))
        elif wanted:
            try:
                r2 = add_distributor(cfg, name, "lcsc", lcsc, library, True, None, "skip", (), False)
                out["lcsc_slot"] = r2.get("filled") or r2.get("notes")
            except ServiceError as e:
                out["notes"].append(f"LCSC yuvası doldurulamadı: {e}")
        else:
            out["next"] = f"LCSC yuvası boş ({lcsc}); doldurmak için: select ID, search NUMARA (Yalnız LCSC), b."
    return out


# ---------------------------------------------------------------------------
# Sembolün dosyaları: footprint ve 3D model (var mı, hangi yolda) + doğrulama
# ---------------------------------------------------------------------------
def _file_state(path):
    try:
        return os.path.isfile(path), (os.path.getsize(path) if os.path.isfile(path) else None)
    except OSError:
        return False, None


def footprint_files(cfg, fp_ref):
    """Bir 'kütüphane:ad' footprint alanından, footprint dosyası ve onun işaret ettiği 3D model dosyası: yol, var mı (None = bu araçla
    doğrulanamaz), boyut. Footprint başka bir kütüphanedeyse (KiCad standart gibi) dosyası kontrol edilemez ve bu açıkça yazılır."""
    out = {"footprint": {"reference": fp_ref or "", "file": "", "exists": None, "size": None, "note": ""},
           "model": {"reference": "", "file": "", "exists": None, "size": None, "note": ""}}
    fp_ref = (fp_ref or "").strip()
    if not fp_ref:
        out["footprint"]["note"] = "Footprint alanı boş."
        return out
    pdir = (cfg.get("pretty_dir") or "").strip()
    nick, sep, fname = fp_ref.partition(":")
    if not sep:
        nick, fname = "", fp_ref
    if not pdir or (nick and nick != core.pretty_nickname(pdir)):
        out["footprint"]["note"] = ("Footprint başka bir kütüphanede (ayardaki .pretty değil); dosyası bu araçla doğrulanamaz.")
        return out
    path = os.path.join(pdir, fname + ".kicad_mod")
    exists, size = _file_state(path)
    out["footprint"].update(file=path, exists=exists, size=size)
    if not exists:
        out["footprint"]["note"] = "Footprint dosyası diskte yok."
        return out
    try:
        with open(path, encoding="utf-8") as f:
            m = re.search(r'\(model\s+"((?:[^"\\]|\\.)*)"', f.read())
    except OSError:
        m = None
    if not m:
        out["model"]["note"] = "Footprint bir 3D model işaret etmiyor."
        return out
    ref = m.group(1)
    paths = {k: (cfg.get(k) or "").strip() for k in ("model_dir", "model_var", "project_root")}
    real = core.resolve_model(ref, pdir, paths)
    out["model"].update(reference=ref, file=real or ref)
    if real:
        exists, size = _file_state(real)
        out["model"].update(exists=exists, size=size)
    else:
        out["model"].update(exists=False, note="3D model dosyası işaret edilen yolda bulunamadı.")
    return out


def _footprint_users(text, fp_ref, exclude=""):
    """Kütüphanedeki diğer sembollerden bu footprint'i kullananlar (adlar)."""
    out = []
    for sym in _symbols(text):
        if str(sym[1]) == exclude:
            continue
        if _prop_text(core._prop_nodes(sym), "Footprint") == fp_ref:
            out.append(str(sym[1]))
    return out


def _model_users(cfg, model_ref, exclude_fp=""):
    """Aynı 3D model dosyasını gösteren (başka) footprint dosyaları."""
    pdir = (cfg.get("pretty_dir") or "").strip()
    base = os.path.basename((model_ref or "").replace("\\", "/"))
    if not pdir or not base or not os.path.isdir(pdir):
        return []
    out = []
    for fn in sorted(os.listdir(pdir))[:3000]:
        if not fn.endswith(".kicad_mod") or fn[:-10] == exclude_fp:
            continue
        try:
            with open(os.path.join(pdir, fn), encoding="utf-8") as f:
                if base in f.read():
                    out.append(fn[:-10])
        except OSError:
            continue
    return out


def verify_symbol(cfg, query, library=None):
    """Kütüphanede yazılan sembolü GERİ OKUYUP denetler: alanlar, çizim, footprint ve 3D dosyaları (diskte var mı, boyut), pin/pad uyumu.
    Her denetim 'tamam', 'uyarı', 'hata' ya da 'doğrulanamadı' olur; araçla doğrulanamayanlar `not_verified` altında ayrıca yazılır."""
    path = resolve_library(cfg, library)
    text = _read_library(path)
    name, _ = _find_symbol(text, query)
    sym = next(sy for sy in _symbols(text) if str(sy[1]) == name)
    props = core._prop_nodes(sym)
    checks = []

    def add(check, status, detail=""):
        checks.append({"check": check, "status": status, "detail": detail})
    ref, value = _prop_text(props, "Reference"), _prop_text(props, "Value")
    add("Reference", "tamam" if ref else "hata", f"'{ref}'" if ref else "Reference boş.")
    add("Value", "tamam" if value else "uyarı", f"'{value}'" if value else "Value boş.")
    mpn = next((_prop_text(props, f) for f in core.PART_NUMBER_FIELDS if _prop_text(props, f)), "")
    add("Üretici numarası", "tamam" if mpn else "uyarı", mpn or "Hiçbir üretici numarası alanı dolu değil.")
    filled = [i for i, (_nm, num, _mp) in enumerate(core.DIST_SLOTS, 1) if _prop_text(props, num)]
    add("Distribütör numaraları", "tamam" if filled else "uyarı", f"{len(filled)} yuva dolu" if filled else "Hiçbir distribütör numarası yok.")
    gfx = None
    try:
        gfx = core.gfx_from_symbol(sym, "")
        n_pins = len(core.symbol_pins(gfx))
        add("Sembol çizimi", "tamam" if n_pins else "uyarı", f"{n_pins} pin" if n_pins else "Sembol çizimi indirilmemiş (genel şablon).")
    except ValueError as e:
        add("Sembol çizimi", "hata", str(e))
    files = footprint_files(cfg, _prop_text(props, "Footprint"))
    fp, md = files["footprint"], files["model"]
    if not fp["reference"]:
        add("Footprint", "uyarı", "Footprint alanı boş.")
    elif fp["exists"] is None:
        add("Footprint dosyası", "doğrulanamadı", fp["note"])
    elif fp["exists"]:
        add("Footprint dosyası", "tamam", f"{fp['file']} ({fp['size']} bayt)")
    else:
        add("Footprint dosyası", "hata", f"{fp['file']}: {fp['note']}")
    if fp["exists"] and gfx is not None:
        pdir = (cfg.get("pretty_dir") or "").strip()
        try:
            pads, pins = core.footprint_pads(pdir, fp["reference"].partition(":")[2] or fp["reference"]), core.symbol_pins(gfx)
            if pads == pins:
                add("Pin / pad uyumu", "tamam", f"{len(pins)} pin = {len(pads)} pad")
            elif not pins:
                add("Pin / pad uyumu", "doğrulanamadı", f"Sembol çiziminde pin yok (genel şablon); footprint'te {len(pads)} pad var.")
            else:
                add("Pin / pad uyumu", "uyarı", f"Yalnız sembolde: {core.pin_list_text(pins - pads)}; "
                                                f"yalnız footprint'te: {core.pin_list_text(pads - pins)}")
        except OSError as e:
            add("Pin / pad uyumu", "doğrulanamadı", str(e))
    if fp["exists"]:
        if md["exists"]:
            add("3D model dosyası", "tamam", f"{md['file']} ({md['size']} bayt)")
        elif md["reference"]:
            add("3D model dosyası", "hata", f"{md['reference']}: {md['note']}")
        else:
            add("3D model dosyası", "uyarı", md["note"])
    bad = [c for c in checks if c["status"] == "hata"]
    return {"symbol": name, "library": path, "ok": not bad, "checks": checks,
            "problems": [f"{c['check']}: {c['detail']}" for c in checks if c["status"] in ("hata", "uyarı")],
            "not_verified": ["3D modelin KiCad'de footprint üzerinde doğru oturup oturmadığı (dönüş, ölçek, yükseklik)",
                             "Pad geometrisi ve courtyard (yalnız pin numaraları karşılaştırıldı)",
                             "Distribütör numaralarının şu anda geçerli olduğu (ağ gerekir; fill/part ile sorulur)"]}


# ---------------------------------------------------------------------------
# Toplu ekleme
# ---------------------------------------------------------------------------
MAX_BATCH = 15


def stamped_backup(path):
    """Yazmadan önceki hâl: <dosya>.bak (tek yedek, üstüne yazılır). Dönüş: yedek yolu."""
    return core.backup_file(path)


def batch_backup(path):
    """Toplu işlem başındaki yedek. Kütüphane yoksa '' döner."""
    return core.backup_file(path) if os.path.exists(path) else ""


@contextlib.contextmanager
def one_backup(path, write=True):
    """Toplu işlem: yedek bir kez alınır; iş sürerken parça parça yazımlar onun üstüne yazmaz. Verilen: yedek yolu ya da ''."""
    backup = batch_backup(path) if write else ""
    key = os.path.normcase(str(path))
    held = bool(backup)
    if held:
        core.HELD_BACKUPS[key] = core.HELD_BACKUPS.get(key, 0) + 1
    try:
        yield backup
    finally:
        if held:
            core.HELD_BACKUPS[key] -= 1


def add_parts(cfg, parts, library=None, confirm=False, distributor=None, footprint_library=None, project_dir=None,
              library_name=None):
    """Parça listesini sırayla işler; biri başarısız olursa diğerlerine devam eder.
    confirm=true değilse her parça için yalnız önizleme yapar, hiçbir şey yazmaz."""
    cfg, project = _apply_project(cfg, project_dir, library, footprint_library, create=confirm is True, name=library_name)
    if project:
        library = None
    cfg = _fp_cfg(cfg, footprint_library)
    items = []
    for p in parts or []:
        p = (p or "").strip()
        if p and p not in items:
            items.append(p)
    if not items:
        raise ServiceError("Parça listesi boş.")
    if len(items) > MAX_BATCH:
        raise ServiceError(f"Tek çağrıda en fazla {MAX_BATCH} parça işlenir; listeyi bölüp tekrar çağır.")
    path = resolve_library(cfg, library)                # yol hatası baştan görünsün
    with one_backup(path, confirm is True) as backup_all:
        results = []
        for mpn in items:
            try:
                if confirm is True:
                    r = add_part(cfg, mpn, library, True, distributor)
                    results.append({"part": mpn, "status": "eklendi", "symbol": r["symbol_name"], "action": r["action"]})
                else:
                    r = preview_add(cfg, mpn, library, distributor)
                    if r["will_write"]:
                        results.append({"part": mpn, "status": "yazılabilir", "symbol": r["symbol_name"],
                                        "action": r["action"], "conflicts": r["conflicts"],
                                        "already_in_library": r["already_in_library"]})
                    else:
                        results.append({"part": mpn, "status": "yazılmaz", "reason": r.get("reason", "")})
            except ServiceError as e:
                results.append({"part": mpn, "status": "atlandı", "reason": str(e)[:300]})
            except Exception as e:  # noqa
                core.log_error(f"add_parts {mpn}:\n{traceback.format_exc()}")
                results.append({"part": mpn, "status": "hata", "reason": f"Beklenmeyen hata ({type(e).__name__})"})
    count = {}
    for r in results:
        count[r["status"]] = count.get(r["status"], 0) + 1
    out = {"results": results, "summary": count}
    if project:
        out["project"] = project
    if backup_all:
        out["backup_all"] = backup_all
    if confirm is not True:
        out["next"] = "Yazmak için aynı komutu dry-run olmadan tekrarla."
    return out


# ---------------------------------------------------------------------------
# Kütüphanede arama
# ---------------------------------------------------------------------------
def find_in_library(cfg, query, library=None, limit=20):
    """Sembol adı, Value, Description, Footprint, ki_keywords ve tüm parça/distribütör numaralarında ara (okur)."""
    path = resolve_library(cfg, library)
    text = _read_library(path)
    q = (query or "").strip().lower()
    if not q:
        raise ServiceError("Aranacak metin boş.")
    limit = max(1, min(int(limit or 20), 50))
    hits = []
    for sym in _symbols(text):
        props = {str(c[1]): str(c[2]) for c in sym if core.is_node(c, "property") and len(c) > 2}
        hay = " ".join([str(sym[1])] + [props.get(f, "") for f in ("Value", "Description", "Footprint", "ki_keywords")]
                       + [v for f, v in props.items() if f in core.PART_NUMBER_FIELDS or f.startswith("Distributor Number")])
        if q in hay.lower():
            hits.append({"symbol": str(sym[1]), "value": props.get("Value", ""),
                         "description": props.get("Description", ""), "footprint": props.get("Footprint", ""),
                         "mpn": props.get("Manufacturer Product Number", "")
                         or next((props.get(f, "") for f in core.PART_NUMBER_FIELDS if props.get(f, "")), "")})
    return {"library": path, "total_matches": len(hits), "shown": hits[:limit]}


# ---------------------------------------------------------------------------
# BOM stok taraması
# ---------------------------------------------------------------------------
BOM_EXT = (".xlsx", ".xlsm", ".csv", ".txt")
BOM_MAX_ROWS = 100


SCAN_DISTRIBUTORS = {"mouser": ("mouser_key",), "digikey": ("dk_id", "dk_secret"), "farnell": ("farnell_key",), "lcsc": (), "tme": ("tme_token", "tme_secret")}


def bom_output_path(f, output=""):
    """scan-bom çıktısı: verilen yol ya da <ad>_stock<uzantı> (özgün BOM değişmez)."""
    if str(output or "").strip():
        return Path(str(output).strip())
    return f.with_name(f.stem + "_stock" + f.suffix)


def scan_bom(cfg, path, mpn_column="", digikey_column="", header=True, first_row=None, max_rows=30, confirm=False,
             output="", distributor="", progress=None, on_row=None, stop=None):
    """BOM dosyasındaki parçaları distribütörlerde arar. confirm=true olmadan dosyaya dokunmaz, yalnız ne yapılacağını söyler.
    confirm=true: özgün BOM'un kopyasına (output; boşsa <ad>_stock<uzantı>) stok sütunları eklenir, boş numara hücreleri doldurulur;
    özgün dosya değişmez. distributor: yalnız bu distribütör (mouser, digikey, farnell, lcsc, tme; boş ya da all: hepsi)."""
    import threading
    f = Path(str(path or "").strip())
    if f.suffix.lower() not in BOM_EXT or not f.is_file():
        raise ServiceError("BOM dosyası bulunamadı ya da türü desteklenmiyor (.xlsx, .xlsm, .csv, .txt).")
    dsel = str(distributor or "").strip().lower().replace("-", "")
    if dsel and dsel != "all":
        if dsel not in SCAN_DISTRIBUTORS:
            raise ServiceError("distributor: mouser, digikey, farnell, lcsc, tme ya da all.")
        cfg = dict(cfg)
        for d, keys in SCAN_DISTRIBUTORS.items():
            if d != dsel:
                for k in keys:
                    cfg[k] = ""
        if dsel != "lcsc":
            cfg["lcsc_enabled"] = False
    out_path = bom_output_path(f, output)
    if out_path.suffix.lower() != f.suffix.lower():
        raise ServiceError(f"Çıktı dosyasının uzantısı BOM ile aynı olmalı ({f.suffix}).")
    if os.path.normcase(os.path.abspath(out_path)) == os.path.normcase(os.path.abspath(f)):
        raise ServiceError("Çıktı dosyası özgün BOM ile aynı olamaz.")
    api = _api(cfg)
    if not (api.mouser_ok() or api.dk_ok() or api.farnell_ok() or api.lcsc_ok() or getattr(api, "tme_ok", lambda: False)()):
        raise ServiceError("API anahtarı yok; ayar dosyasına anahtarları gir.")
    max_rows = max(1, min(int(max_rows or 30), BOM_MAX_ROWS))
    try:
        mc = core.col_index(mpn_column) if str(mpn_column or "").strip() else None
        dc = core.col_index(digikey_column) if str(digikey_column or "").strip() else None
        if not (mc or dc):
            raise ValueError("Üretici no ya da Digi-Key no sütunundan en az birini ver (örn. B).")
        if confirm is not True:
            tbl = core.BomTable(str(f))
            rows = [x for x in core.bom_part_rows(tbl, mc, dc, header) if x[0] >= (first_row or 1)]
            return {"file": str(f), "output": str(out_path), "rows_found": len(rows), "per_call_limit": max_rows,
                    "sample": [{"row": r, "mpn": m, "digikey_no": d} for r, m, d in rows[:5]],
                    "will_do": "Özgün BOM'un kopyasına distribütör numarası ve stok sütunları eklenir, boş numara hücreleri doldurulur; özgün dosya değişmez.",
                    "estimated_seconds": len(rows[:max_rows]) * 3,
                    "next": "Başlatmak için aynı komutu dry-run olmadan tekrarla."}
        if not (first_row and first_row > 1 and out_path.exists()):      # devam çağrısı: aynı çıktı dosyasına yazılmaya devam edilir
            os.makedirs(out_path.parent, exist_ok=True)
            shutil.copy2(f, out_path)
        st = core.scan_bom(api, str(out_path), mc and mpn_column, dc and digikey_column, header,
                           progress or (lambda *a: None), stop or threading.Event(), first_row=first_row, max_rows=max_rows,
                           on_result=on_row and (lambda i, n, row, label, vals, res: on_row(
                               row, {name: vals.get(key, "") for key, name in core.BOM_OUT})))
    except ValueError as e:
        raise ServiceError(str(e))
    except core.requests.RequestException as e:
        raise ServiceError(f"Bağlantı hatası ({type(e).__name__}); internet erişimini kontrol et.")
    for leftover in (str(out_path) + ".bak",):                     # kopya üzerinde çalışıldı: yedeğe gerek yok
        try:
            os.remove(leftover)
        except OSError:
            pass
    out = {"file": str(f), "output": str(out_path), **{k: st[k] for k in (
        "toplam", "tarandı", "hepsinde_stokta", "hata", "atlanan", "dolduruldu", "uyuşmazlık", "durdu")},
        "errors": st["hatalar"][:5]}
    if st.get("sonraki_satir"):
        out["next"] = f"Kalan parçalar için first_row={st['sonraki_satir']} ile tekrar çağır."
        out["next_row"] = st["sonraki_satir"]
    return out


# ---------------------------------------------------------------------------
# BOM dosyasından kütüphane oluşturma
# ---------------------------------------------------------------------------
ADD_BOM_DEFAULT_ROWS = 15
ADD_BOM_MAX_ROWS = 30


def _bom_file(path):
    f = Path(str(path or "").strip())
    if f.suffix.lower() not in BOM_EXT or not f.is_file():
        raise ServiceError("BOM dosyası bulunamadı ya da türü desteklenmiyor (.xlsx, .xlsm, .csv, .txt).")
    return f


def _library_numbers(path):
    """Kütüphanedeki tüm parça ve distribütör numaraları (karşılaştırma için normalize)."""
    if not os.path.exists(path):
        return set()
    out = set()
    for sym in core.top_symbols(core.parse_sexpr(_read_library(path))):
        for c in sym:
            if core.is_node(c, "property") and len(c) > 2 and (
                    str(c[1]) in core.PART_NUMBER_FIELDS or str(c[1]).startswith("Distributor Number")):
                if str(c[2]).strip():
                    out.add(core.norm(str(c[2])))
    return out


def _bom_items(f, mpn_column, number_column, sheet, header, first_row, last_row):
    """BOM'daki benzersiz sorgular: [(satır, sorgu)], atlananlar [(satır, sebep)], sayfa adları."""
    try:
        mc = core.col_index(mpn_column) if str(mpn_column or "").strip() else None
        nc = core.col_index(number_column) if str(number_column or "").strip() else None
        if not (mc or nc):
            raise ValueError("Üretici no sütununu ver (örn. H).")
        if mc and mc == nc:
            raise ValueError("Üretici no ve distribütör no sütunu aynı olamaz.")
        tbl = core.BomTable(str(f), sheet or None)
    except ValueError as e:
        raise ServiceError(str(e))
    items, skipped, seen = [], [], set()
    for r in range(2 if header else 1, tbl.max_row() + 1):
        if r < (first_row or 1) or (last_row and r > last_row):
            continue
        m = core.cell_text(tbl.get(r, mc)) if mc else ""
        n = core.cell_text(tbl.get(r, nc)) if nc else ""
        if not (m or n):
            continue
        q = m if (m and core.looks_like_part(m)) else (n if core.looks_like_part(n) else "")
        if not q:
            skipped.append((r, f"'{(m or n)[:30]}' parça numarasına benzemiyor"))
            continue
        key = core.norm(q)
        if key in seen:
            skipped.append((r, f"{q}: mükerrer satır"))
            continue
        seen.add(key)
        items.append((r, q))
    return items, skipped, tbl.sheetnames


MPN_HEADERS = ("mpn", "manufacturer part number", "manufacturer product number", "mfr part number", "mfr. part number", "mfr part #",
               "mfg part number", "manufacturer pn", "üretici no", "üretici numarası", "üretici parça no", "part number", "partnumber")


def _col_letter(n):
    out = ""
    while n:
        n, r = divmod(n - 1, 26)
        out = chr(65 + r) + out
    return out


def detect_mpn_column(path, sheet=""):
    """BOM'un başlık satırında üretici numarası sütununu bulur (MPN, Manufacturer Part Number ...). Dönüş: sütun harfi; yoksa ServiceError."""
    f = _bom_file(path)
    try:
        tbl = core.BomTable(str(f), sheet or None)
    except ValueError as e:
        raise ServiceError(str(e))
    heads = {core.cell_text(tbl.get(1, j)).strip().lower(): j for j in range(1, tbl.last_used_col() + 1)}
    for h in MPN_HEADERS:
        if h in heads:
            return _col_letter(heads[h])
    raise ServiceError("Üretici numarası sütunu başlıktan bulunamadı; --mpn-col ile ver (örn. H ya da başlık adı).")


def resolve_bom_column(path, column, sheet=""):
    """Sütun: harf (H) ya da başlık adı ("MPN"); boşsa başlıktan bulunur."""
    c = str(column or "").strip()
    if not c:
        return detect_mpn_column(path, sheet)
    if c.isalpha() and len(c) <= 3:
        return c.upper()
    f = _bom_file(path)
    try:
        tbl = core.BomTable(str(f), sheet or None)
    except ValueError as e:
        raise ServiceError(str(e))
    for j in range(1, tbl.last_used_col() + 1):
        if core.cell_text(tbl.get(1, j)).strip().lower() == c.lower():
            return _col_letter(j)
    raise ServiceError(f"'{c}' başlıklı sütun bulunamadı.")


def _library_for_bom(cfg, library, f):
    if (library or "").strip():
        return resolve_library(cfg, library)
    stem = "".join(ch for ch in f.stem if ch.isalnum() or ch in " -_.").strip() or "bom"
    return resolve_library(cfg, stem)


def add_from_bom(cfg, path, mpn_column="", number_column="", library=None, sheet="", header=True,
                 first_row=None, last_row=None, max_rows=ADD_BOM_DEFAULT_ROWS, on_duplicate="skip",
                 easyeda=True, confirm=False, footprint_library=None, backup=True, project_dir=None, library_name=None,
                 progress=None, stop=None):
    """BOM dosyasındaki numaralardan sembol kütüphanesi oluşturur. confirm=true olmadan hiçbir şey yazmaz."""
    if on_duplicate not in ("skip", "new_name", "overwrite"):
        raise ServiceError("on_duplicate: skip, new_name ya da overwrite olmalı.")
    cfg, project = _apply_project(cfg, project_dir, library, footprint_library, create=confirm is True, name=library_name)
    if project:
        library = cfg["library"]
    cfg = _fp_cfg(cfg, footprint_library)
    f = _bom_file(path)
    lib_path = _library_for_bom(cfg, library, f)
    items, skipped, sheets = _bom_items(f, mpn_column, number_column, sheet, header, first_row, last_row)
    if not items:
        raise ServiceError("İşlenecek parça numarası bulunamadı; sütun, sayfa ve başlık ayarını kontrol et.")
    max_rows = max(1, min(int(max_rows or ADD_BOM_DEFAULT_ROWS), ADD_BOM_MAX_ROWS))
    have = _library_numbers(lib_path)
    already = [q for _r, q in items if core.norm(q) in have]
    batch = items[:max_rows]
    nxt = items[max_rows][0] if len(items) > max_rows else None
    if confirm is not True:
        return {"file": str(f), "sheet": sheet or "(etkin sayfa)", "sheets": sheets, "library": lib_path,
                "unique_parts": len(items), "skipped_rows": len(skipped), "skipped_examples": [s for _r, s in skipped[:5]],
                "already_in_library": len(already), "this_call_would_process": len(batch),
                "sample": [{"row": r, "part": q} for r, q in items[:5]],
                "estimated_seconds": len(batch) * (5 if easyeda else 3),
                "on_duplicate": on_duplicate, "easyeda": bool(easyeda),
                "next": "Başlatmak için aynı komutu dry-run olmadan tekrarla.",
                **({"project": project} if project else {})}
    cfg2 = dict(cfg, easyeda_enabled=bool(easyeda) and cfg.get("easyeda_enabled", True))
    with one_backup(lib_path, bool(backup)) as backup_all:
        results = []
        for i, (row, q) in enumerate(batch):
            if stop is not None and stop.is_set():
                break
            if progress:
                progress(i, len(batch), q)
            try:
                r = add_part(cfg2, q, lib_path, True, None, duplicate=on_duplicate)
                results.append({"row": row, "part": q, "status": "eklendi", "symbol": r["symbol_name"],
                                "action": r["action"]})
            except ServiceError as e:
                results.append({"row": row, "part": q, "status": "atlandı", "reason": str(e)[:300]})
            except Exception as e:  # noqa
                core.log_error(f"add_from_bom {q}:\n{traceback.format_exc()}")
                results.append({"row": row, "part": q, "status": "hata", "reason": f"Beklenmeyen hata ({type(e).__name__})"})
    count = {}
    for r in results:
        count[r["status"]] = count.get(r["status"], 0) + 1
    report = Path(lib_path).with_name(f"rapor-{Path(lib_path).stem}.txt")
    with open(report, "a", encoding="utf-8") as fh:
        fh.write(f"\n== {time.strftime('%Y-%m-%d %H:%M:%S')}  {f.name}  ->  {Path(lib_path).name} ==\n")
        for r in results:
            fh.write(f"satır {r['row']}: {r['part']}: {r['status']}" + (f" ({r['reason']})" if r.get("reason") else "")
                     + (f" -> {r['symbol']}" if r.get("symbol") else "") + "\n")
        for r, why in skipped:
            fh.write(f"satır {r}: atlandı ({why})\n")
    out = {"library": lib_path, "summary": count, "skipped_rows": len(skipped), "report_file": str(report),
           "failures": [r for r in results if r["status"] != "eklendi"][:5]}
    if backup_all:
        out["backup_all"] = backup_all
    if nxt:
        out["next"] = f"Kalan parçalar için first_row={nxt} ile aynı çağrıyı tekrarla."
        out["next_row"] = nxt
    return out


# ---------------------------------------------------------------------------
# Sembol silme
# ---------------------------------------------------------------------------
def remove_symbol(cfg, query, library=None, confirm=False):
    """Kütüphaneden tek bir sembolü siler. confirm=true olmadan yalnız ne silineceğini gösterir.
    Footprint ve 3D model dosyalarına dokunulmaz. Silmeden önce zaman damgalı yedek alınır."""
    path = resolve_library(cfg, library)
    text = _read_library(path)
    name, props = _find_symbol(text, query)
    syms = _symbols(text)
    node = next(sy for sy in syms if str(sy[1]) == name)
    users = [str(sy[1]) for sy in syms if sy is not node and any(
        core.is_node(c, "extends") and len(c) > 1 and str(c[1]) == name for c in sy)]
    if users:
        raise ServiceError(f"Silinmedi: '{', '.join(users[:3])}' sembolü bunu temel alıyor (extends).")
    info = {"symbol": name, "library": path, "value": props.get("Value", ""), "description": props.get("Description", ""),
            "footprint": props.get("Footprint", ""), "mpn": props.get("Manufacturer Product Number", "")}
    files = footprint_files(cfg, info["footprint"])
    left = []
    if files["footprint"]["file"] and files["footprint"]["exists"]:
        left.append({"kind": "footprint", "file": files["footprint"]["file"],
                     "also_used_by_symbols": _footprint_users(text, info["footprint"], exclude=name)[:5]})
    if files["model"]["file"] and files["model"]["exists"]:
        left.append({"kind": "3d_model", "file": files["model"]["file"],
                     "also_used_by_footprints": _model_users(cfg, files["model"]["reference"], files["footprint"]["reference"].partition(":")[2])[:5]})
    note = "Footprint ve 3D model dosyalarına dokunulmaz; silinmedi, diskte kalırlar."
    if confirm is not True:
        return dict(info, removed=False, files_left_on_disk=left, note=note,
                    next="Silmek için aynı komutu dry-run olmadan tekrarla.")
    with core.library_lock(path):
        if _read_library(path) != text:
            raise ServiceError("Kütüphane işlem sırasında değişti; silinmedi. Yeniden dene.")
        before = text[:node.start].rstrip(" \t")
        after = text[node.end + 1:]
        if after.startswith("\n"):
            after = after[1:]
        new = before + after
        core.parse_sexpr(new)                                   # yapı sağlam mı
        backup = batch_backup(path)
        with open(path, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(new)
    return dict(info, removed=True, backup=backup, files_left_on_disk=left, files_note=note,
                reminder="KiCad açıksa kütüphaneyi yeniden yükle (Sembol Düzenleyici'yi kapatıp aç).")


# ---------------------------------------------------------------------------
# Footprint kütüphanesini listeleme
# ---------------------------------------------------------------------------
def list_footprints(cfg, footprint_library=None, query="", limit=50):
    """Footprint kütüphanesindeki (.pretty) footprint adları (okur)."""
    pdir = resolve_footprint_library(cfg, footprint_library)
    if not pdir:
        raise ServiceError("Footprint klasörü ayarlanmamış; ayar dosyasında pretty_dir değerini doldur.")
    if not os.path.isdir(pdir):
        raise ServiceError("Bu footprint kütüphanesi henüz yok; ilk parça eklenince oluşur.")
    q = (query or "").strip().lower()
    every = core.list_footprints(pdir)
    names = [n for n in every if q in n.lower()]
    matched = "ad"
    if q and not names:                 # ad paket adıyla başlar (SOIC-8...): üretici adı/açıklama dosya içinde aranır
        for n in every[:3000]:
            try:
                with open(os.path.join(pdir, n + ".kicad_mod"), encoding="utf-8") as f:
                    head = f.read(4000).lower()
            except OSError:
                continue
            if q in head:
                names.append(n)
        matched = "dosya içeriği (açıklama/etiket)" if names else "ad"
    limit = max(1, min(int(limit or 50), 200))
    nick = core.pretty_nickname(pdir)
    out = {"footprint_library": pdir, "nickname": nick, "total": len(names), "of_all": len(every), "shown": names[:limit],
           "filter": {"query": query or "", "matched_in": matched},
           "field_format": f"Footprint alanı '{nick}:<ad>' biçimindedir."}
    if q and not names:
        out["note"] = (f"'{query}' hiçbir footprint adında ya da açıklamasında geçmiyor (kütüphanede {len(every)} footprint var). Adlar "
                       "genelde paket adıyla başlar (SOIC-8, DIP-8, 0603); bir sembolün footprint'ini görmek için symbol verin.")
    return out


# ---------------------------------------------------------------------------
# Sembol alanını düzenleme
# ---------------------------------------------------------------------------
def _set_visibility(seg, visible):
    """Bir property düğümünün metninde görünürlüğü ayarlar: visible=False -> (hide yes), True -> gizleme kaldırılır."""
    if visible:
        seg = re.sub(r"\s*\(hide\s+yes\)", "", seg)
        return re.sub(r"(\(effects\b[^\n]*?)\s+hide(?=[\s)])", r"\1", seg)
    if re.search(r"\(hide\s+yes\)", seg) or re.search(r"\(effects\b[^\n]*?\shide(?=[\s)])", seg):
        return seg
    i = seg.find("(effects")
    if i < 0:
        return seg[:-1].rstrip() + " (hide yes))"
    j = i
    while j > 0 and seg[j - 1] in " \t\r\n":
        j -= 1
    return seg[:j] + " (hide yes)" + seg[j:]


def _custom_key(props, field):
    """Sembolde var olan alan adını (büyük/küçük harf farkı gözetmeden) bulur; yoksa verilen ad."""
    if field in props:
        return field
    low = {k.lower(): k for k in props}
    return low.get(field.lower(), field)


def _set_field(text, name, path, field, value, visible=None):
    """Tek alanın yeni hâli: (bilgi, yeni kütüphane metni ya da değişiklik yoksa None)."""
    field = str(field or "").strip()
    if not field or '"' in field or "\n" in field:
        raise ServiceError("Alan adı boş ya da geçersiz.")
    value = str(value if value is not None else "").replace("\r", " ").replace("\n", " ").strip()
    if len(value) > 500:
        raise ServiceError("Değer çok uzun (en çok 500 karakter).")
    node = next(sy for sy in _symbols(text) if str(sy[1]) == name)
    props = core._prop_nodes(node)
    standard = field in core.FIELD_NAMES
    if standard and field not in props:
        raise ServiceError(f"'{name}' sembolünde '{field}' alanı yok (önce 25 alana tamamla).")
    key = field if standard else _custom_key(props, field)
    created = key not in props
    old = "" if created else str(props[key][2])
    out = {"symbol": name, "library": path, "field": key, "old": old, "new": value}
    if created:
        out["created"] = True
    if visible is not None:
        out["visible"] = bool(visible)
    if created:
        hide = visible is not True
        last = [c for c in node if core.is_node(c, "property")][-1]
        line_start = text.rfind("\n", 0, last.start) + 1
        indent = text[line_start:last.start]
        new_prop = (f"(property {core.q(key)} {core.q(value)} (at 0 0 0) (show_name no) (do_not_autoplace no)"
                    + (" (hide yes)" if hide else "") + f"\n{indent}\t(effects (font (size 1.27 1.27))))")
        new_text = text[:last.end + 1] + "\n" + indent + new_prop + text[last.end + 1:]
    else:
        seg = text[props[key].start:props[key].end + 1]
        seg2 = core._set_prop_values(seg, [(_Rel(props[key]), value)]) if old != value else seg
        if visible is not None:
            seg2 = _set_visibility(seg2, bool(visible))
        if seg2 == seg:
            return out, None
        new_text = text[:props[key].start] + seg2 + text[props[key].end + 1:]
    return out, new_text


def _write_checked(path, text, new_text):
    with core.library_lock(path):
        if _read_library(path) != text:
            raise ServiceError("Kütüphane işlem sırasında değişti; yazılmadı. Yeniden dene.")
        core.parse_sexpr(new_text)                              # yapı sağlam mı
        backup = batch_backup(path)
        with open(path, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(new_text)
    return {"written": True, "backup": backup, "reminder": "KiCad açıksa kütüphaneyi yeniden yükle (Sembol Düzenleyici'yi kapatıp aç)."}


def update_symbol_field(cfg, query, field, value, library=None, confirm=False, visible=None):
    """Kütüphanedeki bir sembolün tek alanını değiştirir (Value, Footprint, Datasheet, Description ...); 25 alanın dışındaki ad verilirse
    özel alan olarak oluşturulur ya da güncellenir. visible: True görünür, False gizli (None: değişmez; yeni özel alan gizli başlar).
    confirm=true olmadan yalnız eski ve yeni değeri gösterir; yazmadan önce zaman damgalı yedek alınır."""
    path = resolve_library(cfg, library)
    text = _read_library(path)
    name, _props = _find_symbol(text, query)
    out, new_text = _set_field(text, name, path, field, value, visible)
    if new_text is None:
        return dict(out, written=False, message="Değer zaten aynı; değişiklik yok.")
    if confirm is not True:
        return dict(out, written=False, next="Yazmak için aynı komutu dry-run olmadan tekrarla.")
    return dict(out, **_write_checked(path, text, new_text))


def update_symbol_fields(cfg, query, changes, library=None, confirm=False, add=(), remove=()):
    """Bir sembolün birden çok alanını tek yazışta ve tek yedekle değiştirir; confirm=true olmadan yalnız eski/yeni değerler."""
    path = resolve_library(cfg, library)
    text = _read_library(path)
    name, _props = _find_symbol(text, query)
    new_text, done = text, []
    for name_field in remove or ():                          # dağıtıcı satırı silme: ad alanının adıyla
        new_text = _drop_row(new_text, name, path, str(name_field))
        done.append({"field": str(name_field), "old": "", "new": None})
    for field, value in (changes or {}).items():
        if value is None:                                   # None: özel alanı sil
            out, new_text = _cut_field(new_text, name, field)
            done.append({"field": out["field"], "old": out["old"], "new": None})
            continue
        out, changed = _set_field(new_text, name, path, field, value)
        if changed is not None:
            new_text = changed
            done.append({k: out[k] for k in ("field", "old", "new")})
    for row in add or ():
        new_text = _put_row(new_text, name, path, row)
        done.append({"field": str(row.get("name")), "old": "", "new": str(row.get("number"))})
    result = {"symbol": name, "library": path, "changes": done}
    if not done or confirm is not True:
        return dict(result, written=False)
    return dict(result, **_write_checked(path, text, new_text))


class _Rel:
    """_set_prop_values'a property düğümünün kendi metni verildiğinde konum 0'dan başlar."""
    def __init__(self, node):
        self.start, self.end = 0, node.end - node.start


PROTECTED_FIELDS = ("Reference", "Value", "Footprint", "Datasheet")


def remove_field(cfg, query, field, library=None, confirm=False):
    """Sembolden özel bir alanı siler. KiCad zorunlu alanları ve ki-supply'ın 25 alanı korunur (boşaltmak için set)."""
    field = str(field or "").strip()
    path = resolve_library(cfg, library)
    text = _read_library(path)
    name, _p = _find_symbol(text, query)
    out, new_text = _cut_field(text, name, field)
    if confirm is not True:
        return dict(out, library=path, removed=False, next="Silmek için aynı komutu dry-run olmadan tekrarla.")
    with core.library_lock(path):
        if _read_library(path) != text:
            raise ServiceError("Kütüphane işlem sırasında değişti; silinmedi. Yeniden dene.")
        core.parse_sexpr(new_text)
        backup = batch_backup(path)
        with open(path, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(new_text)
    return dict(out, library=path, removed=True, backup=backup)


def _cut_field(text, name, field):
    """Özel alanı metinden çıkarır. Dönüş: (bilgi, yeni metin)."""
    node = next(sy for sy in _symbols(text) if str(sy[1]) == name)
    props = core._prop_nodes(node)
    key = _custom_key(props, str(field or "").strip())
    if key in PROTECTED_FIELDS or key in core.FIELD_NAMES or key.startswith(("Distributor", "Manufacturer Product Number")):
        raise ServiceError(f"'{key}' korunan bir alan (KiCad zorunlu alanı ya da ki-supply'ın 25 alanından biri); silinmez. "
                           "Boşaltmak için: set ID ALAN \"\"")
    if key not in props:
        raise ServiceError(f"'{name}' sembolünde '{field}' alanı yok.")
    pn = props[key]
    out = {"symbol": name, "field": key, "old": str(pn[2])}
    line_start = text.rfind("\n", 0, pn.start) + 1
    start = line_start if not text[line_start:pn.start].strip() else pn.start
    end = pn.end + 1
    if text[end:end + 1] == "\n" and start == line_start:
        end += 1
    return out, text[:start] + text[end:]
