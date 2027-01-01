# -*- coding: utf-8 -*-
"""Web arayüzünün verileri: stok ve fiyat kademeleri, muadil parçalar, ayarlar. Sunucudan bağımsız."""
import csv
import os
import re
from pathlib import Path
from urllib.parse import quote

from . import core, ops, service, webbrowsers
from .translate import DEFAULT_LANG, I18N_ROWS, LANGS, load_packs, pack_rows

SECRETS = ("mouser_key", "dk_id", "dk_secret", "farnell_key", "tme_token", "tme_secret")
BOOLS = ("easyeda_enabled", "easyeda_ask")                 # LCSC tarayıcıda kapatılamaz: anahtarsız kullanıcının tek kaynağıdır
_HOST = r"[a-z0-9-]+(\.[a-z0-9-]+)+"           # adres olarak kullanılan alanlar: yalnız alan adı
TEXTS = {"currency": r"[A-Z]{3}", "dk_site": r"[A-Z]{2}", "mouser_site": _HOST, "farnell_store": _HOST, "lang": r"tr|en|de", "web_theme": r"light|dark", "tme_country": r"[A-Z]{2}|"}


def _options(*pairs):
    return [list(p) for p in pairs]


# Ayarlar'daki menüler. Liste bilinen, yaygın değerlerdir (üreticilerin resmî listesi değil); kayıtlı değer listede yoksa o da menüye eklenir.
CHOICES = {
    "currency": _options(("EUR", "Euro"), ("USD", "US dollar"), ("GBP", "Pound sterling"), ("CHF", "Swiss franc"), ("PLN", "Zloty"),
                         ("CZK", "Czech koruna"), ("SEK", "Swedish krona"), ("DKK", "Danish krone"), ("NOK", "Norwegian krone"),
                         ("HUF", "Forint"), ("CAD", "Canadian dollar"), ("AUD", "Australian dollar"), ("JPY", "Yen")),
    "dk_site": _options(("DE", "Germany"), ("US", "United States"), ("CA", "Canada"), ("AT", "Austria"), ("BE", "Belgium"),
                        ("FR", "France"), ("IT", "Italy"), ("ES", "Spain"), ("NL", "Netherlands"), ("DK", "Denmark"),
                        ("FI", "Finland"), ("SE", "Sweden"), ("NO", "Norway"), ("IE", "Ireland"), ("PL", "Poland"),
                        ("CZ", "Czechia"), ("CH", "Switzerland"), ("PT", "Portugal"), ("GR", "Greece")),
    "mouser_site": _options(("www.mouser.de", "Germany"), ("www.mouser.com", "International / United States"),
                            ("uk.mouser.com", "United Kingdom"), ("ca.mouser.com", "Canada"), ("www.mouser.at", "Austria"),
                            ("www.mouser.be", "Belgium"), ("www.mouser.fr", "France"), ("www.mouser.it", "Italy"),
                            ("www.mouser.es", "Spain"), ("www.mouser.nl", "Netherlands"), ("www.mouser.dk", "Denmark"),
                            ("www.mouser.fi", "Finland"), ("www.mouser.se", "Sweden"), ("www.mouser.ch", "Switzerland"),
                            ("www.mouser.pl", "Poland"), ("www.mouser.cz", "Czechia")),
    "farnell_store": _options(("de.farnell.com", "Germany"), ("uk.farnell.com", "United Kingdom"), ("www.farnell.com", "Europe"),
                              ("at.farnell.com", "Austria"), ("be.farnell.com", "Belgium"), ("fr.farnell.com", "France"),
                              ("it.farnell.com", "Italy"), ("es.farnell.com", "Spain"), ("nl.farnell.com", "Netherlands"),
                              ("dk.farnell.com", "Denmark"), ("fi.farnell.com", "Finland"), ("se.farnell.com", "Sweden"),
                              ("no.farnell.com", "Norway"), ("ie.farnell.com", "Ireland"), ("pl.farnell.com", "Poland"),
                              ("cz.farnell.com", "Czechia"), ("pt.farnell.com", "Portugal"), ("ch.farnell.com", "Switzerland")),
    "tme_country": _options(("", "Digi-Key sitesiyle aynı"), ("PL", "Poland"), ("DE", "Germany"), ("AT", "Austria"),
                            ("FR", "France"), ("IT", "Italy"), ("ES", "Spain"), ("NL", "Netherlands"), ("BE", "Belgium"),
                            ("CZ", "Czechia"), ("SK", "Slovakia"), ("HU", "Hungary"), ("RO", "Romania"), ("GB", "United Kingdom"),
                            ("SE", "Sweden"), ("DK", "Denmark"), ("FI", "Finland"), ("NO", "Norway"), ("IE", "Ireland"),
                            ("PT", "Portugal"), ("CH", "Switzerland"), ("US", "United States")),
}


def choices(cfg):
    """Ayar alanlarının menü seçenekleri; ayarda kayıtlı değer listede yoksa sona eklenir (eski değer kaybolmaz)."""
    out = {}
    for key, options in CHOICES.items():
        current = str(cfg.get(key) or "")
        out[key] = options + ([[current, current]] if current and current not in {o[0] for o in options} else [])
    return out


def _number(value):
    try:
        return int(float(str(value).replace(",", "")))
    except (TypeError, ValueError):
        return None


def _rows(items, qkey, pkey, unit=""):
    out = {}
    for q, p in core._breaks(items, qkey, pkey):
        text = core.clean(str(p)) if p not in (None, "") else ""
        if text:
            out[q] = text + (f" {unit}" if unit and not any(not (c.isdigit() or c in " .,") for c in text) else "")
    return [[q, out[q]] for q in sorted(out)]


def offers(res, currency):
    """{dağıtıcı: {stock, breaks, status}} — arama yanıtından; yanıt vermeyen dağıtıcı listede yok."""
    out = {}
    m, d, fa, tm, lc = (res.get(k) for k in ("mouser", "dk", "farnell", "tme", "lcsc"))
    if m:
        out["Mouser"] = {"stock": _number(m.get("AvailabilityInStock") or 0), "breaks": _rows(m.get("PriceBreaks"), "Quantity", "Price"),
                         "status": core.clean(m.get("LifecycleStatus"))}
    if d:
        chosen = core.choose_variation(d)
        variations = d.get("ProductVariations") or [{}]
        var = next((v for v in variations if core.clean(v.get("DigiKeyProductNumber")) == chosen), variations[0])
        out["Digikey"] = {"stock": _number(d.get("QuantityAvailable")),
                          "breaks": _rows(var.get("StandardPricing"), "BreakQuantity", "UnitPrice", currency),
                          "status": core.clean((d.get("ProductStatus") or {}).get("Status"))}
    if fa:
        out["Farnell"] = {"stock": _number((fa.get("stock") or {}).get("level")), "breaks": _rows(fa.get("prices"), "from", "cost", currency),
                          "status": core.clean(fa.get("productStatus"))}
    if tm:
        out["TME"] = {"stock": _number(tm.get("_stock")), "breaks": _rows(tm.get("_prices"), "amount", "price", tm.get("_currency") or currency),
                      "status": ", ".join(tm.get("product_status") or [])}
    if lc:
        out["LCSC"] = {"stock": _number(lc.get("stockNumber")), "breaks": _rows(lc.get("productPriceList"), "ladder", "usdPrice", "USD"),
                       "status": core.clean(lc.get("productCycle"))}
    return out


_SECTIONS = {"MOUSER": "Mouser", "DIGI-KEY": "Digikey", "FARNELL": "Farnell", "TME": "TME", "LCSC": "LCSC"}


def saved_status(text):
    """Kayıtlı 'stok ve teknik bilgi' metninden verinin tarihi ve dağıtıcı başına yaşam döngüsü durumu."""
    at = re.search(r"^Son güncelleme:\s*(.+)$", text or "", re.M)
    status, dist = {}, None
    for line in (text or "").splitlines():
        dist = _SECTIONS.get(line.strip(), dist)
        found = re.match(r"(Yaşam döngüsü|Durum)\s*:\s*(.+)$", line)
        if found and dist and found.group(2).strip() != "-":
            status[dist] = found.group(2).strip()
    return {"at": at.group(1).strip() if at else "", "status": status}


def _link(url):
    url = str(url or "").strip()
    url = "https:" + url if url.startswith("//") else url
    return url if url.startswith(("https://", "http://")) else ""


def alternatives(api, res, mpn):
    """(liste, uyarı). Mouser'ın "önerilen yedek" alanı ve Digi-Key'in muadil sorgusu. Bulunamayan hata değildir."""
    out, note = [], ""
    suggested = core.clean((res.get("mouser") or {}).get("SuggestedReplacement"))
    if suggested:
        out.append({"source": "Mouser", "mpn": suggested, "type": "Önerilen yedek", "maker": "", "description": "",
                    "stock": None, "price": "", "url": ""})
    if api.dk_ok() and mpn:
        try:
            headers = api._dk_headers()
            api._throttle("dk", api.DK_GAP)
            r = api.http.get(f"{api.DK_BASE}/{quote(mpn, safe='')}/substitutions", headers=headers, timeout=core.HTTP_TIMEOUT)
            if r.status_code == 200:
                for s in (r.json().get("ProductSubstitutes") or [])[:30]:
                    out.append({"source": "Digi-Key", "mpn": core.clean(s.get("ManufacturerProductNumber")),
                                "type": core.clean(s.get("SubstituteType")), "maker": core.clean((s.get("Manufacturer") or {}).get("Name")),
                                "description": core.clean(s.get("Description")), "stock": _number(s.get("QuantityAvailable")),
                                "price": core.clean(str(s.get("UnitPrice") or "")), "url": _link(s.get("ProductUrl"))})
            elif r.status_code != 404:
                note = f"Digi-Key muadil sorgusu başarısız (HTTP {r.status_code})."
        except Exception as e:  # noqa  (muadil listesi ek bilgidir: stok/fiyat yine gösterilir)
            note = f"Digi-Key muadil sorgusu başarısız: {type(e).__name__}"
    unique = {}
    for a in out:                               # aynı parçanın farklı ambalajları tek satır; stoku bilinen tutulur
        key = a["mpn"].upper()
        if key not in unique or (unique[key]["stock"] is None and a["stock"] is not None):
            unique[key] = a
    return list(unique.values()), note


RECORD = ("tur", "kaynak", "parca", "uretici", "tip", "stok", "fiyat", "durum", "aciklama", "url", "tarih")


def _safe(value):
    """Dağıtıcıdan gelen metin Excel'de formül olarak çalışmasın."""
    text = "" if value is None else str(value)
    return "'" + text if text[:1] in ("=", "+", "-", "@", "'") else text


def save_record(model_dir, symbol, offers_, alternatives_, at):
    """Güncel stok, fiyat, durum ve muadilleri <3D klasörü>/<sembol>.csv olarak yazar. Yol, yazılamadıysa ''."""
    path = ops._part_file(model_dir, symbol, ".csv")
    if not path:
        return ""
    rows = [{"tur": "dagitici", "kaynak": name, "stok": o["stock"], "durum": o["status"],
             "fiyat": " | ".join(f"{q}+: {p}" for q, p in o["breaks"]), "tarih": at} for name, o in offers_.items()]
    rows += [{"tur": "muadil", "kaynak": a["source"], "parca": a["mpn"], "uretici": a["maker"], "tip": a["type"],
              "stok": a["stock"], "fiyat": a["price"], "aciklama": a["description"], "url": a["url"], "tarih": at}
             for a in alternatives_]
    try:
        core.os.makedirs(core.os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8-sig", newline="") as f:
            w = csv.DictWriter(f, RECORD, delimiter=";")
            w.writeheader()
            w.writerows({k: _safe(v) for k, v in row.items()} for row in rows)
        return path
    except OSError:
        return ""


def load_record(model_dir, symbol):
    path = ops._part_file(model_dir, symbol, ".csv")
    if not path or not core.os.path.isfile(path):
        return None
    out = {"at": "", "offers": {}, "alternatives": []}
    try:
        with open(path, encoding="utf-8-sig", newline="") as f:
            for row in csv.DictReader(f, delimiter=";"):
                r = {k: (v or "")[1:] if (v or "").startswith("'") else (v or "") for k, v in row.items()}
                out["at"] = r.get("tarih", "")
                if r.get("tur") == "dagitici":
                    breaks = [[int(q), p] for q, sep, p in (x.partition("+: ") for x in r["fiyat"].split(" | ")) if sep]
                    out["offers"][r["kaynak"]] = {"stock": _number(r["stok"]), "breaks": breaks, "status": r["durum"]}
                elif r.get("tur") == "muadil":
                    out["alternatives"].append({"source": r["kaynak"], "mpn": r["parca"], "maker": r["uretici"], "type": r["tip"],
                                                "description": r["aciklama"], "stock": _number(r["stok"]), "price": r["fiyat"],
                                                "url": _link(r["url"])})
    except (OSError, ValueError, KeyError, csv.Error):
        return None
    return out


FOLDERS = ("pretty_dir", "model_dir")

def browse(path):
    """Klasör gezgini sayfanın içinde: alt klasörler ve dosya adları. path boşsa sürücüler (Windows) ya da kök."""
    path = str(path or "").strip().strip('"')
    if not path:
        drives = [f"{c}:\\" for c in "ABCDEFGHIJKLMNOPQRSTUVWXYZ" if os.path.isdir(f"{c}:\\")]
        return {"path": "", "parent": "", "dirs": drives or ["/"], "files": []}
    try:
        with os.scandir(path) as found:
            entries = sorted(found, key=lambda e: e.name.lower())
        dirs = [e.name for e in entries if e.is_dir() and not e.name.startswith((".", "$"))]
        files = [e.name for e in entries if e.is_file()]
    except OSError:
        raise service.ServiceError("Klasör bulunamadı: " + path)
    full = os.path.abspath(path)
    up = os.path.dirname(full)
    return {"path": full, "parent": "" if up == full else up, "dirs": dirs[:500], "files": files[:500]}


APP_FOLDER = "ki-supply"                    # ad verilmeden Masaüstü/Belgeler/ana klasör seçilirse açılan klasör


def _safe_name(name):
    """Klasör ve dosya adında kullanılamayan karakterler hata yerine boşluk olur."""
    return " ".join(re.sub(r'[<>:"/\\|?*\x00-\x1f]', " ", str(name or "")).split()).strip(". ")[:60]


def _project_folder(folder, name):
    """Web arayüzünde dosyaların yazılacağı klasör: ad verildiyse seçilen klasörün altında o adla; klasörün adı zaten oysa ya da
    o adlı kütüphane içindeyse klasörün kendisi. Ad yoksa ve kullanıcının kendi klasörü seçildiyse altında ki-supply."""
    root = Path(os.path.abspath(os.path.expanduser(folder)))
    if name:
        if root.name.lower() == name.lower() or name.lower() in (n.lower() for n in service.library_names(root)):
            return str(root)
        return str(root / name)
    own = (Path.home(), service.user_desktop(), service.user_documents())
    if any(os.path.normcase(str(root.resolve())) == os.path.normcase(str(p.resolve())) for p in own):
        return str(root / APP_FOLDER)
    return str(root)


def detect_folder(folder, name=""):
    """Seçilen proje klasöründe ne var? Yalnız OKUR. Klasör boşsa etkin yerel kütüphane anlatılır (yoksa {})."""
    folder = str(folder or "").strip().strip('"')
    if not folder:
        slot = ops.local_slot()
        if not slot:
            return {}
        folder, name = slot["folder"], name or slot["name"]
    if not os.path.isdir(folder):
        raise service.ServiceError("Klasör bulunamadı: " + folder)
    name = _safe_name(name)
    root = service.resolve_project_dir(_project_folder(folder, name), True)
    names = sorted(service.library_names(root))
    if not name and len(names) > 1 and root.name.lower() not in (n.lower() for n in names):
        return {"folder": folder, "found": True, "names": names, "name": ""}
    lay = service.project_layout(root, name or None)
    part = lambda p: {"path": str(p), "exists": p.exists()}                      # noqa: E731
    return {"folder": folder, "found": lay["library"].exists(), "names": names, "name": lay["name"],
            **{k: part(lay[k]) for k in ("library", "pretty", "models")}}


def set_folder(body):
    """Yerel ya da varsayılan kütüphane klasörü (pencere programı, CLI ve MCP ile aynı işlem)."""
    kind = str(body.get("kind") or "")
    if kind == "detect":
        return detect_folder(body.get("folder"), body.get("name"))
    if kind == "drop_local":
        return ops.remove_local_library_path(core.load_config())
    folder = str(body.get("folder") or "").strip().strip('"')
    if kind not in ("local", "default"):
        raise service.ServiceError("Bilinmeyen klasör işlemi.")
    if not folder or not os.path.isdir(folder):
        raise service.ServiceError("Klasör bulunamadı: " + (folder or "(boş)"))
    change = ops.set_local_library_path if kind == "local" else ops.set_default_library_path
    name = _safe_name(body.get("name"))
    out = change(core.load_config(), _project_folder(folder, name), name or None, trusted=True)
    if isinstance(out, dict) and out.get("error"):
        raise service.ServiceError(str(out["error"]))
    return out


def packs():
    """Kullanıcının <ayar klasörü>/languages içindeki dil dosyaları."""
    return load_packs(os.path.join(core.config_dir(), "languages"))


def languages():
    return {**LANGS, **{code: pack["name"] for code, pack in packs().items()}}


def translations(cfg):
    lang = cfg.get("lang") or DEFAULT_LANG
    if lang == "tr":
        return {"lang": "tr", "rows": []}
    if lang in ("en", "de"):
        return {"lang": lang, "rows": [[row[0], row[1 if lang == "en" else 2]] for row in I18N_ROWS]}
    pack = packs().get(lang)
    return {"lang": lang, "rows": pack_rows(pack)} if pack else translations({"lang": DEFAULT_LANG})


def settings(cfg):
    """Anahtarların DEĞERİ verilmez, yalnız girilmiş olup olmadığı."""
    return {"keys": {k: bool(str(cfg.get(k) or "").strip()) for k in SECRETS},
            "values": {**{k: bool(cfg.get(k)) for k in BOOLS}, **{k: str(cfg.get(k) or "") for k in TEXTS},
                       "web_browser": webbrowsers.saved(cfg), "dist_order": core.dist_order(cfg),
                       "name_source": core.name_source(cfg)},
            "choices": choices(cfg), "languages": languages(), "browsers": list(webbrowsers.installed()),
            "paths": {k: str(cfg.get(k) or "") for k in ("library", "pretty_dir", "model_dir")}}


def save_settings(values):
    """Yalnız izinli alanlar; boş anahtar eskisini korur. Hepsi geçerli değilse hiçbiri yazılmaz."""
    if not isinstance(values, dict):
        raise service.ServiceError("Ayar verisi okunamadı.")
    change = {}
    values = dict(values)
    library = str(values.pop("library", "") or "").strip().strip('"')
    if library == str(core.load_config().get("library") or ""):
        library = ""
    if library:
        library = os.path.abspath(library)
        if not library.lower().endswith(".kicad_sym") or not os.path.isdir(os.path.dirname(library)):
            raise service.ServiceError("Sembol dosyası: var olan bir klasörde .kicad_sym dosyası olmalı.")
        if core.is_kicad_file(library):
            raise service.ServiceError("KiCad'in kendi kütüphanesi seçilemez; kendi dosyanı kullan.")
    stem = os.path.splitext(library)[0]
    fresh = {stem + ".pretty", stem + ".3dshapes"} if library else set()     # yeni kütüphanenin klasörleri kayıtta açılır
    for key, value in values.items():
        if key in SECRETS and isinstance(value, str):
            if value.strip():
                change[key] = value.strip()
        elif key in BOOLS and isinstance(value, bool):
            change[key] = value
        elif key == "lang" and isinstance(value, str) and value.strip() in languages():
            change[key] = value.strip()
        elif key in TEXTS and key != "lang" and isinstance(value, str) and re.fullmatch(TEXTS[key], value.strip()):
            change[key] = value.strip()
        elif key == "web_browser" and value in ("", webbrowsers.DEFAULT, *webbrowsers.installed()):
            change[key] = value
        elif key == "dist_order" and isinstance(value, list) and sorted(map(str, value)) == sorted(core.DIST_NAMES):
            change[key] = value
        elif key == "name_source" and value in (*core.DIST_NAMES, core.CUSTOM_NAME):
            change[key] = value
        elif key in FOLDERS and isinstance(value, str) and (not value.strip() or os.path.isdir(value.strip())
                                                            or os.path.abspath(value.strip()) in fresh
                                                            or value == core.load_config().get(key)):
            change[key] = value.strip()
        else:
            raise service.ServiceError(f"Geçersiz ayar: {key}")
    if "web_browser" in change:
        webbrowsers.remember(change.pop("web_browser"))
    cfg = core.load_config()
    if "model_dir" in change and change["model_dir"] != cfg.get("model_dir"):
        cfg["model_var"] = ""                              # eski klasörün KiCad değişkeni yeni klasöre uymaz
    for key in FOLDERS:
        if change.get(key) and os.path.abspath(change[key]) in fresh:
            os.makedirs(change[key], exist_ok=True)
    if library:
        if not os.path.exists(library):
            root = core.SList([c for c in core.TEMPLATE_ROOT if not core.is_node(c, "symbol")])
            with open(library, "x", encoding="utf-8", newline="\n") as f:
                f.write(core.fmt(root, 0) + "\n")
        change.update(library=library, default_project=os.path.dirname(library))
    cfg.update(change)
    core.save_config(cfg)
    return settings(cfg)
