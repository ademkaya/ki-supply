# -*- coding: utf-8 -*-
"""Terminal çıktısını insan için okunur metne çevirir (JSON yalnız --json ya da KI_SUPPLY_JSON=1 ile). tkinter yok, yalnız standart kütüphane.
MCP aynı işlevlerin sözlüğünü doğrudan kullanır (ops); burası yalnız ki-supply-cli'nin ekran biçimidir. İşaretler ASCII'dir
(Windows konsol kod sayfalarında bozulmasın): [+] tamam, [!] uyarı, [x] hata, [?] doğrulanamadı / seçim gerekli, [-] yazılmaz."""

from .translate import tr_to

LANG_IDX = {"tr": 0, "en": 1, "de": 2}

LABELS = {
    "library": ("Kütüphane", "Library", "Bibliothek"), "symbol": ("Sembol", "Symbol", "Symbol"),
    "backup": ("Yedek", "Backup", "Sicherung"), "backups": ("Yedekler", "Backups", "Sicherungen"),
    "written": ("Yazıldı", "Written", "Geschrieben"), "removed": ("Silindi", "Removed", "Gelöscht"),
    "field": ("Alan", "Field", "Feld"), "value": ("Değer", "Value", "Wert"), "old": ("Eski", "Old", "Alt"), "new": ("Yeni", "New", "Neu"),
    "mpn": ("Üretici no", "Manufacturer no.", "Herstellernr."), "description": ("Açıklama", "Description", "Beschreibung"),
    "footprint": ("Footprint", "Footprint", "Footprint"), "distributor": ("Distribütör", "Distributor", "Distributor"),
    "filled": ("Doldurulan yuvalar", "Filled slots", "Gefüllte Plätze"), "notes": ("Notlar", "Notes", "Hinweise"),
    "files": ("Dosyalar", "Files", "Dateien"), "report": ("Rapor", "Report", "Bericht"), "summary": ("Özet", "Summary", "Übersicht"),
    "source": ("Kaynak", "Source", "Quelle"), "query": ("Sorgu", "Query", "Suche"), "list_id": ("Liste kodu", "List code", "Listencode"),
    "from_cache": ("Hafızadan", "From memory", "Aus dem Speicher"), "status": ("Durum", "Status", "Status"),
    "settings_file": ("Ayar dosyası", "Settings file", "Einstellungsdatei"), "log_file": ("Günlük dosyası", "Log file", "Protokolldatei"),
    "version": ("Sürüm", "Version", "Version"), "latest": ("En son sürüm", "Latest version", "Neueste Version"),
    "update_available": ("Güncelleme var", "Update available", "Update verfügbar"),
    "symbol_library": ("Sembol kütüphanesi", "Symbol library", "Symbolbibliothek"),
    "footprint_library": ("Footprint kütüphanesi", "Footprint library", "Footprint-Bibliothek"),
    "model_3d_dir": ("3D model klasörü", "3D model folder", "3D-Modellordner"),
    "local_library_path": ("Yerel kütüphane klasörü", "Local library folder", "Lokaler Bibliotheksordner"),
    "default_library_path": ("Varsayılan kütüphane klasörü", "Default library folder", "Standard-Bibliotheksordner"),
    "library_name": ("Kütüphane adı", "Library name", "Bibliotheksname"), "requested": ("İstenen yol", "Requested path", "Gewünschter Pfad"),
    "resolved": ("Gerçek yol", "Real path", "Echter Pfad"), "path_note": ("Yol uyarısı", "Path warning", "Pfadhinweis"),
    "removed_flag": ("Silindi", "Removed", "Gelöscht"), "files_left_on_disk": ("Diskte kalan dosyalar", "Files left on disk", "Dateien auf der Platte"),
    "total": ("Toplam", "Total", "Gesamt"), "count": ("Adet", "Count", "Anzahl"), "ok": ("Sorun yok", "No problem", "Kein Problem"),
    "project": ("Proje", "Project", "Projekt"), "folder": ("Klasör", "Folder", "Ordner"),
    "current": ("Kurulu sürüm", "Installed version", "Installierte Version"),
    "other_symbol_libraries_same_folder": ("Aynı klasördeki diğer sembol kütüphaneleri", "Other symbol libraries in the folder", "Weitere Symbolbibliotheken im Ordner"),
    "other_footprint_libraries_same_parent": ("Aynı üst klasördeki diğer footprint kütüphaneleri", "Other footprint libraries nearby", "Weitere Footprint-Bibliotheken"),
    "user_folder": ("Kullanıcı klasörü", "User folder", "Benutzerordner"), "desktop": ("Masaüstü", "Desktop", "Desktop"),
    "documents": ("Belgeler", "Documents", "Dokumente"),
    "project_dir_rule": ("Proje klasörü kuralı", "Project folder rule", "Regel für Projektordner"),
    "added": ("Eklenenler", "Added", "Hinzugefügt"), "datasheet": ("Datasheet", "Datasheet", "Datenblatt"),
    "description_auto": ("Otomatik açıklama", "Automatic description", "Automatische Beschreibung"),
    "not_found": ("Bulunamayanlar", "Not found", "Nicht gefunden"), "no_mpn": ("Üretici numarası yok", "No manufacturer number", "Keine Herstellernummer"),
    "skipped": ("Atlananlar", "Skipped", "Übersprungen"), "errors": ("Hatalar", "Errors", "Fehler"),
    "already_full": ("Zaten tam", "Already complete", "Bereits vollständig"),
    "mpn_from_name": ("Numara sembol adından", "Number from the symbol name", "Nummer aus dem Symbolnamen"),
    "restored": ("Geri yüklendi", "Restored", "Wiederhergestellt"), "previous_kept_as": ("Önceki dosya", "Previous file kept as", "Vorherige Datei"),
    "added": ("Eklenen", "Added", "Hinzugefügt"), "not_found": ("Bulunamayan", "Not found", "Nicht gefunden"),
    "skipped": ("Atlanan", "Skipped", "Übersprungen"), "errors": ("Hatalar", "Errors", "Fehler"),
    "id": ("ID", "ID", "ID"), "number": ("Numara", "Number", "Nummer"), "mpn_short": ("Üretici no", "Manufacturer no.", "Herstellernr."),
    "found_in": ("Bulunduğu yerler", "Found at", "Gefunden bei"), "distributors": ("Distribütörler", "Distributors", "Distributoren"),
    "stock": ("Stok", "Stock", "Bestand"), "unit_price": ("Birim fiyat", "Unit price", "Stückpreis"), "price_qty": ("Fiyat adedi", "Price qty", "Preismenge"), "min_qty": ("Min. adet", "Min. qty", "Mindestmenge"),
    "min_unit_price": ("Min. adette birim fiyat", "Unit price at min. qty", "Stückpreis bei Mindestmenge"),
    "min_total": ("Min. adet toplamı", "Total at min. qty", "Summe bei Mindestmenge"), "lead_time": ("Termin", "Lead time", "Lieferzeit"),
    "detailed_description": ("Ayrıntılı açıklama", "Detailed description", "Ausführliche Beschreibung"),
    "warning": ("Uyarı", "Warning", "Warnung"), "rename": ("Sembol adı", "Symbol name", "Symbolname"),
    "from": ("Eski", "Old", "Alt"), "to": ("Yeni", "New", "Neu"), "applied": ("Uygulandı", "Applied", "Angewendet"),
}
HINT_KEYS = ("next", "note", "reminder", "message", "files_note")
YES = ("evet", "yes", "ja")
NO = ("hayır", "no", "nein")
STATUS_MARK = {"eklendi": "[+]", "yazılabilir": "[+]", "tamam": "[+]", "atlandı": "[x]", "hata": "[x]", "yazılmaz": "[-]",
               "seçim gerekli": "[?]", "uyarı": "[!]", "doğrulanamadı": "[?]", "güncellendi": "[+]"}


def _i(lang):
    return LANG_IDX.get(lang, 0)


def label(key, lang="tr"):
    t = LABELS.get(key)
    return t[_i(lang)] if t else tr_to(key.replace("_", " "), lang)


def _scalar(v, lang):
    if isinstance(v, bool):
        return (YES if v else NO)[_i(lang)]
    return "-" if v is None or v == "" else str(v)


def _inline(d, lang, skip=()):
    """Küçük bir sözlüğü tek satıra yazar: k: v; k: v."""
    return "; ".join(f"{label(k, lang)}: {_scalar(v, lang)}" for k, v in d.items()
                     if k not in skip and not isinstance(v, (dict, list)) and v not in ("", None))


def generic(o, lang="tr", indent=0):
    """Her sözlüğü okunur 'etiket: değer' satırlarına çevirir (iç içe girintili); ipuçları (next, note...) sona →."""
    pad = "  " * indent
    if isinstance(o, list):
        return "\n".join(pad + "- " + (_inline(x, lang) if isinstance(x, dict) else _scalar(x, lang)) for x in o)
    if not isinstance(o, dict):
        return pad + _scalar(o, lang)
    lines, hints = [], []
    for k, v in o.items():
        if k in HINT_KEYS and isinstance(v, str):
            hints.append(v)
        elif isinstance(v, dict):
            if v:
                lines.append(f"{pad}{label(k, lang)}:")
                lines.append(generic(v, lang, indent + 1))
        elif isinstance(v, list):
            if not v:
                continue
            if all(not isinstance(x, (dict, list)) for x in v):
                lines.append(f"{pad}{label(k, lang)}: " + ", ".join(_scalar(x, lang) for x in v))
            else:
                lines.append(f"{pad}{label(k, lang)}:")
                lines.append(generic(v, lang, indent + 1))
        elif v not in ("", None):
            lines.append(f"{pad}{label(k, lang)}: {_scalar(v, lang)}")
    lines += [f"{pad}-> {h}" for h in hints]
    return "\n".join(lines)


FRAME_PAD = 0          # çerçeve çizilecekse tabloların daralacağı pay (kenar çizgileri + boşluklar)


def term_width():
    """Çıktı genişliği: terminalin sütun sayısı (COLUMNS ile de verilebilir), en az 40; yönlendirilmiş çıktıda 100.
    Çerçeve açıksa (FRAME_PAD) kenarlar için pay düşülür."""
    import shutil
    return max(40, shutil.get_terminal_size((100, 24)).columns - 1 - FRAME_PAD)


def wrap(text, indent="  "):
    """Uzun satırı kelime ortasından kesmeden, girintili devam satırlarıyla terminal genişliğine sarar."""
    import textwrap
    return textwrap.fill(text, width=term_width(), subsequent_indent=indent, break_long_words=False, break_on_hyphens=False)


def _table(rows, header=None):
    """Hizalı tablo. Terminalden geniş olursa SON sütun terminal genişliğine sığacak kadar daraltılır ve uzun değerler alt satırlara
    sarılır (devam satırları o sütunun hizasından başlar); başlık altı çizgisi taşmaz."""
    import textwrap
    rows = [list(map(str, r)) for r in rows]
    if header:
        rows.insert(0, list(header))
    if not rows:
        return ""
    n = len(rows[0])
    w = [max(len(r[i]) for r in rows) for i in range(n)]
    sep = 2
    room = term_width() - (sum(w[:-1]) + sep * (n - 1))
    if n > 1 and w[-1] > room:
        w[-1] = max(20, room)
    out = []
    for k, r in enumerate(rows):
        # boşluklu metin hizalı alt satırlara sarılır; boşluksuz uzun değer (URL, yol) "..." ile kısaltılır (terminalin kırdığı artık
        # parça yeni bir madde gibi görünmesin); tamamı için tek alan komutu (get ID NO) kullanılır
        if " " in r[-1]:
            last = textwrap.wrap(r[-1], width=w[-1], break_long_words=False, break_on_hyphens=False) or [""]
        else:
            last = [r[-1] if len(r[-1]) <= w[-1] else r[-1][:max(1, w[-1] - 3)] + "..."]
        head = "  ".join(c.ljust(w[i]) for i, c in enumerate(r[:-1]))
        out.append((head + ("  " if n > 1 else "") + last[0]).rstrip())
        blank = " " * (len(head) + (2 if n > 1 else 0))
        out += [blank + ln for ln in last[1:]]
        if header and k == 0:
            out.append("  ".join("-" * x for x in w))
    return "\n".join(out)


# ---------------------------------------------------------------------------
# Komuta özel biçimler
# ---------------------------------------------------------------------------
def r_add(o, lang):
    lines = [f"{label('library', lang)}: {o['library']}"] if o.get("library") else []
    proj = o.get("project")
    if proj and proj.get("folder"):
        lines.append(f"{label('project', lang)}: {proj['folder']}")
    for r in o.get("results", []):
        st = r.get("status", "")
        mark = STATUS_MARK.get(st, "[ ]")
        head = f"  {mark} {r.get('part', '')}"
        if r.get("symbol"):
            ident = f"ID {r['id']}, " if r.get("id") else ""
            head += f" -> {r['symbol']}  ({ident}{st if st == 'yazılabilir' else (r.get('action') or st)})"
        else:
            head += f"  ({st})"
        lines.append(head)
        if r.get("reason"):
            lines.append(f"      {r['reason']}")
        if r.get("hint"):
            lines.append(f"      -> {r['hint']}")
        ren = r.get("rename")
        if ren:
            lines.append(f"      {label('rename', lang)}: {ren.get('from')}  ->  {ren.get('to')}  ("
                         + (_scalar(True, lang) + ")" if ren.get("applied") else _scalar(False, lang) + ")"))
            for k in ("warning", "hint", "reason"):
                if ren.get(k):
                    lines.append(f"      -> {ren[k]}")
        for c in r.get("candidates", []) or []:
            lines.append(f"      {c.get('lcsc', '')}  {c.get('manufacturer', '')} {c.get('mpn', '')}  {c.get('stock', '')}")
        v = r.get("verify")
        if v:
            for p in v.get("problems") or []:
                lines.append(f"      [!] {p}")
            if v.get("ok") is False:
                lines.append("      [x] verify: " + label("ok", lang) + ": " + _scalar(False, lang))
        for k, msg in (r.get("kept_files") or {}).items():
            lines.append(f"      [!] {msg}")
        for c in r.get("conflicts") or []:
            lines.append(f"      [!] {c}")
        if r.get("footprint"):
            lines.append(f"      {label('footprint', lang)}: {r['footprint']}")
    if o.get("summary"):
        lines.append(f"{label('summary', lang)}: " + ", ".join(f"{n} {s}" for s, n in o["summary"].items()))
    if o.get("backup_all"):
        lines.append(f"{label('backup', lang)}: {o['backup_all']}")
    if o.get("next"):
        lines.append(f"-> {o['next']}")
    return "\n".join(lines)


def r_list_parts(o, lang):
    shown = f"{o['offset'] + 1}-{o['offset'] + o['count']}/{o['total']}" if o.get("total", o["count"]) > o["count"] else f"{o['count']}"
    head = f"{label('library', lang)}: {o['library']}  ({shown})"
    rows = [(p["id"], p["symbol"], p.get("mpn") or "-", ", ".join(p.get("distributors") or []) or "-") for p in o.get("parts", [])]
    i = LANG_IDX[lang if lang in LANG_IDX else "tr"]
    if o.get("filter"):
        head += "  " + ("süzgeç", "filter", "Filter")[i] + f": {o['filter']} ({o['count']}/{o.get('of_all', o['count'])})"
    hint = "" if not rows else "\n\n-> " + ("Alanlar: get ID  |  yuva: select ID + search (b)  |  çizim, footprint, 3D: add_model ID",
                                          "Fields: get ID  |  slot: select ID + search (b)  |  drawing, footprint, 3D: add_model ID",
                                          "Felder: get ID  |  Platz: select ID + search (b)  |  Zeichnung, Footprint, 3D: add_model ID")[i]
    cols = ("ID", label("symbol", lang), "MPN", ("Distribütörler", "Distributors", "Distributoren")[i])
    if any(p.get("status") for p in o.get("parts", [])):
        rows = [row + (p.get("status", ""),) for row, p in zip(rows, o["parts"])]
        cols += (("Durum", "Status", "Status")[i],)
    return head + ("\n\n" + _table(rows, cols) if rows else "") + hint


def _field_no(name):
    from . import core
    return core.FIELD_NAMES.index(name) + 1 if name in core.FIELD_NAMES else ""


def _empty_slot_names(f):
    """Boş distribütör yuvalarının komut adları (mouser, digikey, farnell, lcsc); yuva adı bilinmiyorsa atlanır."""
    from . import core
    out = []
    for nm, num, mpn in core.DIST_SLOTS:
        canon = core.canon_dist(f.get(nm, ""))
        if canon and not (f.get(num) or f.get(mpn)):
            out.append(canon.lower())
    return out


def _next_hints(f, files, lang, ident):
    """get çıktısının mavi '->' satırları: alan okuma/yazma, eksik model dosyaları (add ID --model), boş distribütör yuvaları (add ID --distributor X)."""
    i = LANG_IDX[lang if lang in LANG_IDX else "tr"]
    out = ["-> " + (f"Bir alan: get {ident} NO (ya da alan adı); değiştirmek: set {ident} NO DEĞER",
                    f"One field: get {ident} NO (or the field name); change: set {ident} NO VALUE",
                    f"Ein Feld: get {ident} NR (oder Feldname); ändern: set {ident} NR WERT")[i]]
    missing = [k for k in ("drawing", "footprint", "model")
               if ((files or {}).get(k) if isinstance((files or {}).get(k), bool) else ((files or {}).get(k) or {}).get("exists")) is False]
    if missing:
        out.append("-> " + (f"Model eksik (çizim, footprint, 3D): add_model {ident}",
                            f"Model missing (drawing, footprint, 3D): add_model {ident}",
                            f"Modell fehlt (Zeichnung, Footprint, 3D): add_model {ident}")[i])
    slots = _empty_slot_names(f)
    if slots:
        out.append("-> " + (f"Boş distribütör yuvası ({', '.join(slots)}): select {ident}, search NUMARA (Yalnız X), b = seçili bileşene yaz",
                            f"Empty distributor slot ({', '.join(slots)}): select {ident}, search NUMBER (only X), b = write to selected",
                            f"Leerer Distributor-Platz ({', '.join(slots)}): select {ident}, search NUMMER (nur X), b = in ausgewählte schreiben")[i])
    return out


def _fields_block(f, lang, extra="", ident="ID", files=None, symbol=None):
    """25 alanın numaralı listesi: numara, alan, değer (dolular); boş alanlar numaralarıyla altta. Numara da ad da kullanılabilir.
    symbol verilirse en üstte 0 numaralı sembol adı (set ID 0 YENİ_AD ile değişir)."""
    no = {"tr": "No", "en": "No.", "de": "Nr."}[lang if lang in LANG_IDX else "tr"]
    rows = ([(0, SYMBOL_NAME_LABEL[LANG_IDX[lang if lang in LANG_IDX else "tr"]], symbol)] if symbol else []) + \
        [(_field_no(k), k, v) for k, v in f.items() if v]
    table = _table(rows, (no, label("field", lang), label("value", lang)))
    out = [table]
    if "..." in table:
        out += ["", {"tr": f"Kısaltılan değerin tamamı için: get {ident} NO", "en": f"For the full value of a shortened entry: get {ident} NO",
                     "de": f"Den vollständigen Wert eines gekürzten Eintrags zeigt: get {ident} NR"}[lang if lang in LANG_IDX else "tr"]]
    empty = [f"{_field_no(k)} {k}" for k, v in f.items() if not v]
    if empty:
        out += ["", wrap(("Boş alanlar" if lang == "tr" else "Empty fields" if lang == "en" else "Leere Felder") + ": " + ", ".join(empty))]
    if extra:
        out += ["", extra]
    out += [""] + _next_hints(f, files, lang, ident)
    return "\n".join(out)


SYMBOL_NAME_LABEL = ("Sembol adı", "Symbol name", "Symbolname")


def r_get_field(o, lang):
    """get: alan verildiyse tek alan, değilse numaralı 25 alan."""
    if "field" in o:
        no = o.get("number", _field_no(o["field"]))
        return f"{o['symbol']}\n{str(no) + '. ' if no else ''}{o['field']}: {_scalar(o.get('value'), lang)}"
    lines = [f"{label('symbol', lang)}: {o['symbol']}", f"{label('library', lang)}: {o.get('library', '')}", ""]
    ident = str(o["id"]) if o.get("id") is not None else "ID"          # sorgunun kendi ID'si: kullanıcı yeniden aramasın
    return "\n".join(lines) + "\n" + _fields_block(o.get("fields", {}), lang, _files_block(o["files"], lang, ident) if o.get("files") else "", ident,
                                                o.get("files"), o["symbol"])


def _files_block(files, lang, ident="ID"):
    """Sembol çizimi, footprint ve 3D model dosyaları var mı; numaraları (23-25) alan numaralarının devamıdır, fetch ile indirilir.
    exists None: bu araçla doğrulanamıyor."""
    i = LANG_IDX[lang if lang in LANG_IDX else "tr"]
    title = ("Dosyalar", "Files", "Dateien")[i]
    names = {"drawing": ("Sembol çizimi", "Symbol drawing", "Symbolzeichnung")[i], "footprint": "Footprint",
             "model": ("3D model", "3D model", "3D-Modell")[i]}
    word = {True: ("var", "present", "vorhanden")[i], False: ("YOK", "MISSING", "FEHLT")[i], None: ("doğrulanamadı", "not verifiable", "nicht prüfbar")[i]}
    rows, missing = [], []
    for n, k in ((26, "drawing"), (27, "footprint"), (28, "model")):
        v = files.get(k)
        ex = v if isinstance(v, bool) else (v or {}).get("exists")
        extra = "" if isinstance(v, bool) else (v or {}).get("note") or (v or {}).get("reference") or ""
        mark = {True: "[+]", False: "[x]", None: "[?]"}[ex]
        if ex is False:
            missing.append(str(n))
        rows.append((n, mark, names[k], word[ex] + (f"  ({extra})" if extra and ex is not True else "")))
    text = title + ":\n" + _table(rows)
    if missing:
        text += "\n" + (f"İndirmek için: add_model {ident}  (eksik: " + ", ".join(missing) + ")",
                        f"To download: add_model {ident}  (missing: " + ", ".join(missing) + ")",
                        f"Herunterladen: add_model {ident}  (fehlt: " + ", ".join(missing) + ")")[i]
    return text


def r_find(o, lang):
    head = f"{label('library', lang)}: {o.get('library', '')}  ({o.get('total_matches', 0)})"
    rows = [(h.get("id") if h.get("id") is not None else "-", h["symbol"], h.get("mpn", ""), h.get("value", ""), h.get("footprint", ""))
            for h in o.get("shown", [])]
    return head + ("\n\n" + _table(rows, ("ID", label("symbol", lang), label("mpn", lang), label("value", lang), label("footprint", lang))) if rows else "")


def r_part(o, lang):
    lines = [o.get("symbol_name", ""), f"{label('source', lang)}: {', '.join(o.get('found_in', []))}", ""]
    lines.append(_table([(_field_no(k), k, v) for k, v in o.get("fields", {}).items() if v], ("No", label("field", lang), label("value", lang))))
    slots = [(s["distributor"], s["number"], s["mpn"]) for s in o.get("distributors", [])]
    lines += ["", _table(slots, (label("distributor", lang), "No", label("mpn", lang)))]
    if o.get("notes"):
        lines += ["", label("notes", lang) + ":"] + [f"  - {n}" for n in o["notes"]]
    return "\n".join(lines)


def r_verify(o, lang):
    lines = [f"{label('symbol', lang)}: {o['symbol']}  ({label('ok', lang)}: {_scalar(o['ok'], lang)})", ""]
    for c in o.get("checks", []):
        lines.append(f"  {STATUS_MARK.get(c['status'], '[ ]')} {c['check']}: {c['detail']}  ({c['status']})")
    if o.get("not_verified"):
        lines += ["", ("Doğrulanamayanlar" if lang == "tr" else "Not verified" if lang == "en" else "Nicht geprüft") + ":"]
        lines += [f"  [?] {x}" for x in o["not_verified"]]
    return "\n".join(lines)


def r_doctor(o, lang):
    lines = []
    for c in o.get("checks", []):
        lines.append(f"  {STATUS_MARK.get(c.get('status'), '[ ]')} {c.get('name', '')}" + (f": {c['detail']}" if c.get("detail") else ""))
    lines.append("")
    lines.append(label("ok", lang) + ": " + _scalar(o.get("ok"), lang))
    return "\n".join(lines)


def _exists(v, lang):
    t = {True: ("var", "exists", "vorhanden"), False: ("YOK", "MISSING", "FEHLT"), None: ("doğrulanamadı", "not verifiable", "nicht prüfbar")}[v]
    return t[_i(lang)]


def r_footprints(o, lang):
    if "symbol" in o:
        fp, md = o.get("footprint", {}), o.get("model", {})
        lines = [f"{label('symbol', lang)}: {o['symbol']}", "", f"Footprint: {fp.get('reference') or '-'}"]
        lines.append(f"  {fp.get('file') or ''}  [{_exists(fp.get('exists'), lang)}]" + (f"  {fp['note']}" if fp.get("note") else ""))
        lines.append(f"3D: {md.get('reference') or '-'}")
        lines.append(f"  {md.get('file') or ''}  [{_exists(md.get('exists'), lang)}]" + (f"  {md['note']}" if md.get("note") else ""))
        return "\n".join(lines)
    lines = [f"{label('footprint_library', lang)}: {o['footprint_library']}  ({o['total']}/{o.get('of_all', o['total'])})"]
    lines += ["", "  " + ", ".join(o.get("shown", []))] if o.get("shown") else []
    if o.get("note"):
        lines += ["", f"-> {o['note']}"]
    return "\n".join(lines)


def r_remove(o, lang):
    lines = [f"{label('library', lang)}: {o.get('library', '')}"]
    for r in o.get("results", []):
        done = r.get("removed")
        lines.append(f"  {'[+]' if done else '[-]'} ID {r.get('id') if r.get('id') is not None else '-'}  {r.get('symbol', '')}  "
                     + (("silindi" if lang == "tr" else "removed" if lang == "en" else "gelöscht") if done else
                        ("silinmedi (önizleme)" if lang == "tr" else "not removed (preview)" if lang == "en" else "nicht gelöscht (Vorschau)")))
        if r.get("backup"):
            lines.append(f"      {label('backup', lang)}: {r['backup']}")
        for f in r.get("files_left_on_disk") or []:
            users = f.get("also_used_by_symbols") or f.get("also_used_by_footprints") or []
            lines.append(f"      [!] {f['kind']}: {f['file']}" + (f"  (+{len(users)}: {', '.join(users[:3])})" if users else ""))
        if r.get("next"):
            lines.append(f"      -> {r['next']}")
    for k in ("files_note", "note"):
        if o.get(k):
            lines.append(f"-> {o[k]}")
    return "\n".join(lines)


def r_search(o, lang):
    from .localize import localize
    if "results" not in o:
        return None
    head = f"{o['source']}: {o['query']}  ({o['count']}/{o.get('total', o['count'])})"
    if o.get("warning"):
        head += f"\n[!] {o['warning']}"
    if o.get("from_cache") and o.get("note"):
        head += f"\n[!] {o['note']}"
    rows = [(r["n"], r.get("manufacturer", ""), r.get("mpn", ""), "" if r.get("stock") is None else f"{r['stock']:,}".replace(",", "."),
             (r.get("description") or "")[:60]) for r in o["results"]]
    mfr = {"tr": "Üretici", "en": "Manufacturer", "de": "Hersteller"}[lang if lang in LANG_IDX else "tr"]
    stock = {"tr": "Stok", "en": "Stock", "de": "Bestand"}[lang if lang in LANG_IDX else "tr"]
    cols = ["#", mfr, label("mpn", lang), stock, label("description", lang)]
    if any(r.get("status") for r in o["results"]):                    # üretim durumu sütunu yalnız uyarılacak satır varsa
        cols.insert(3, {"tr": "Durum", "en": "Status", "de": "Status"}.get(lang, "Durum"))
        rows = [row[:3] + (localize(r.get("status", ""), lang),) + row[3:] for row, r in zip(rows, o["results"])]
    out = head + "\n\n" + _table(rows, tuple(cols))
    if o.get("next"):
        out += f"\n\n-> {o['next']}"
    return out


def r_config(o, lang):
    if len(o) == 1 and not isinstance(next(iter(o.values())), (dict, list)):
        k, v = next(iter(o.items()))
        return f"{k}: {_scalar(v, lang)}"
    return "\n".join(f"{k}: {v if not isinstance(v, (dict, list)) else ', '.join(map(str, v)) if isinstance(v, list) else v}"
                     for k, v in o.items())


def r_use(o, lang):
    lines = []
    cur = o.get("active")
    if cur:
        lines.append(f"{('Etkin', 'Active', 'Aktiv')[_i(lang)]}: {cur['name']} ({cur['kind']}) - {cur['folder']}")
    elif "choices" in o:
        lines.append(("Etkin kütüphane yok.", "No active library.", "Keine aktive Bibliothek.")[_i(lang)])
    for r in o.get("choices") or []:
        lines.append(f"{'*' if r['active'] else ' '} {r['no']}. {r['name']} [{r['kind']}] {r['folder']}"
                     + ("" if r["exists"] else "  (" + ("klasör yok", "folder missing", "Ordner fehlt")[_i(lang)] + ")"))
    for k in ("message", "note"):
        if o.get(k):
            lines.append("-> " + o[k])
    return "\n".join(lines)


def r_init(o, lang):
    """init: boş bileşen açıldı (ham alan adları yerine okunur, işaretli)."""
    from .localize import localize
    i = _i(lang)
    out = []
    for r in o.get("results", []):
        if r.get("status") == "eklendi":
            out.append("[+] " + (f"ID {r.get('id')} açıldı: {r.get('symbol')} (boş bileşen)", f"ID {r.get('id')} opened: {r.get('symbol')} (empty component)",
                                 f"ID {r.get('id')} angelegt: {r.get('symbol')} (leere Komponente)")[i])
        else:
            out.append("[-] " + (f"ID {r.get('id')} açılabilir: {r.get('symbol')} (önizleme)", f"ID {r.get('id')} can be opened: {r.get('symbol')} (preview)",
                                 f"ID {r.get('id')} kann angelegt werden: {r.get('symbol')} (Vorschau)")[i])
        if r.get("hint"):
            out.append("[?] " + localize(r["hint"], lang))
    if o.get("backup"):
        out.append(("Yedek", "Backup", "Sicherung")[i] + f": {o['backup']}")
    return "\n".join(out)


RENDERERS = {"init": r_init, "use": r_use, "remove": r_remove, "add": r_add, "list": r_list_parts, "get": r_get_field, "find": r_find, "part": r_part,
             "verify": r_verify, "doctor": r_doctor, "footprints": r_footprints, "search": r_search, "pick": None,
             "config": r_config}


def render(kind, o, lang="tr"):
    """kind: komut adı. Özel biçim yoksa ya da bir hata olursa genel okunur biçim kullanılır; hiçbir zaman ham JSON basılmaz."""
    fn = RENDERERS.get(kind)
    text = None
    head = ""
    if isinstance(o, dict) and isinstance(o.get("target"), dict):          # hedef kütüphane: her çıktının ilk satırı
        o = dict(o)
        head = _target_line(o.pop("target"), lang) + "\n"
    if fn is not None and isinstance(o, dict):
        try:
            text = fn(o, lang)
        except (KeyError, TypeError, ValueError, IndexError):
            text = None
    return head + (text if text is not None else generic(o, lang))


def _target_line(t, lang):
    """'Hedef kütüphane: projeA (yerel) - D:\\...' ya da kind belirtilen ise '(çağrıda belirtildi)'."""
    kinds = {"yerel": ("yerel", "local", "lokal"), "varsayılan": ("varsayılan", "default", "Standard"),
             "belirtilen": ("çağrıda belirtildi", "given in the call", "im Aufruf angegeben")}
    k = kinds.get(t.get("kind"), (t.get("kind") or "-",) * 3)[_i(lang)]
    head = ("Hedef kütüphane", "Target library", "Zielbibliothek")[_i(lang)]
    return f"{head}: {t.get('name') or '-'} ({k}) - {t.get('folder') or '-'}"


# ---------------------------------------------------------------------------
# Renk (yardım çıktısıyla aynı üslup; yalnız gerçek terminalde, NO_COLOR ile kapalı)
# ---------------------------------------------------------------------------
_MARKS = {"[+]": "1;32", "[!]": "1;33", "[!!]": "1;35", "[x]": "1;31", "[?]": "1;36", "[-]": "90"}   # başarı, uyarı, RİSK, hata, bilgi, pasif


def colorize(text):
    """Okunur çıktıyı renklendirir: [+] yeşil, [!] sarı, [x] kırmızı, [?] camgöbeği, [-] gri; 'Etiket:' kalın; -> ipuçları camgöbeği;
    tablo başlığının altındaki çizgi gri. Metnin kendisi değişmez (renk kaçış dizileri eklenir)."""
    import re
    out, prev = [], ""
    for line in text.split("\n"):
        stripped = line.strip()
        if stripped and set(stripped) <= {"-", " "} and len(stripped) > 3 and prev.strip():
            out.append(f"\x1b[90m{line}\x1b[0m")
            out[-2] = f"\x1b[1m{out[-2]}\x1b[0m" if "\x1b[" not in out[-2] else out[-2]       # tablo başlığı: kalın (altı çizili değil: çizgi satırıyla çift çizgi olmasın)
        elif stripped.startswith("->"):
            out.append(f"\x1b[36m{line}\x1b[0m")
        else:
            m = re.match(r"^(\s*)(\[(?:!!|[+!x?-])\])(.*)$", line)
            if m:
                out.append(f"{m.group(1)}\x1b[{_MARKS[m.group(2)]}m{m.group(2)}\x1b[0m{m.group(3)}")
            else:
                m = re.match(r"^(\S[^:]{0,40}?):( .*)?$", line)
                if m and not line.startswith(("http", "/", "\\")) and " -> " not in line:
                    out.append(f"\x1b[1m{m.group(1)}:\x1b[0m{m.group(2) or ''}")
                else:
                    out.append(line)
        prev = line
    return "\n".join(out)


def frame(text, color=True, unicode_ok=True):
    """Çıktıyı beyaz çerçeveye alır (ekran görüntüsünde okunaklı olsun diye). Genişlik renk kaçış dizileri sayılmadan hesaplanır.
    unicode_ok False ise ASCII (+-|) çizilir."""
    import re
    ansi = re.compile(r"\x1b\[[0-9;]*m")
    lines = text.split("\n")
    w = max([len(ansi.sub("", ln)) for ln in lines] + [1])
    h, v, c = ("─", "│", ("┌", "┐", "└", "┘")) if unicode_ok else ("-", "|", ("+", "+", "+", "+"))
    paint = (lambda t: f"\x1b[97m{t}\x1b[0m") if color else (lambda t: t)
    out = [paint(c[0] + h * (w + 2) + c[1])]
    for ln in lines:
        out.append(paint(v) + " " + ln + " " * (w - len(ansi.sub("", ln))) + " " + paint(v))
    out.append(paint(c[2] + h * (w + 2) + c[3]))
    return "\n".join(out)
