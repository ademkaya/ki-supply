# -*- coding: utf-8 -*-
"""ki-supply-cli: terminalden kullanım (pencere açmaz). Komutlar service katmanını kullanır."""
import argparse
import getpass
import json
import os
import re
import sys
from pathlib import Path

from . import __version__, core, helptext, menu, ops, render, service, spinner, state
from .translate import resolve_lang
from .ops import _ver, doctor_checks, linux_desktop_entry, list_backups, windows_shortcut_script  # noqa: F401  (testler ve eski içe aktarmalar)
from .localize import localize

SECRET_KEYS = ("mouser_key", "dk_id", "dk_secret", "farnell_key")
LANGS = ("tr", "en", "de")


class CliError(Exception):
    """Kullanıcıya tek cümleyle gösterilecek hata (çıkış kodu 1)."""


def _lang(args):
    return resolve_lang(getattr(args, "lang", None))


def show(make, args, colorizer=None):
    """Okunur (JSON olmayan) çıktının ortak çıkışı: tüm komutlar buradan geçer. make() metni üretir (çerçeve açıkken tablolar kenar
    payı kadar daralmış olarak); colorizer terminalde renk ekler; terminalde (renk açıkken) çıktı beyaz çerçeveye alınır.
    Boruya/dosyaya giderken düz metin: renk de çerçeve de yok. KI_SUPPLY_FRAME=0 çerçeveyi kapatır."""
    framed = use_color() and use_frame()
    render.FRAME_PAD = 4 if framed else 0
    try:
        text = make()
        if framed:                                     # çerçeveden taşacak uzun satırlar (örn. yol) girintiyle bölünür
            import textwrap
            w = render.term_width()
            text = "\n".join(ln if len(ln) <= w else textwrap.fill(ln, width=w, subsequent_indent="  ", break_long_words=True,
                                                                     break_on_hyphens=False)
                             for ln in text.split("\n"))
    finally:
        render.FRAME_PAD = 0
    if use_color():
        if os.name == "nt":
            os.system("")                             # eski Windows konsolunda ANSI kaçış dizilerini açar
        if colorizer:
            text = colorizer(text)
    if framed:
        text = render.frame(text, True, _can_encode("┌─│"))
    print(text)


def out(obj, args):
    """Sonucu yazar. Varsayılan: kullanıcı için okunur metin (render.py). --json: makine okur tek satır JSON;
    KI_SUPPLY_JSON=1 ortam değişkeni: varsayılanı girintili JSON yapar (betikler için)."""
    lang = _lang(args)
    obj = localize(obj if getattr(args, "cmd", "") in ("config", "doctor") else ops.annotate_target(obj), lang)   # config/doctor: library bir ayar değeri, hedef değil
    if getattr(args, "json", False):
        print(json.dumps(obj, ensure_ascii=False))
    elif os.environ.get("KI_SUPPLY_JSON"):
        print(json.dumps(obj, ensure_ascii=False, indent=2))
    else:
        show(lambda: render.render(getattr(args, "cmd", "") or "", obj, lang), args, render.colorize)


def say(text, args):
    """Kısa mesaj: diğer çıktılar gibi beyaz çerçevede (terminalde; boruda düz)."""
    msg = localize(text, _lang(args))
    show(lambda: msg, args, render.colorize)


def _input(q, info=None):
    """Soru: terminalde (çerçeve açıkken) bilgi satırları ve soru AYNI beyaz çerçevede, seçenek harfleri renkli; yanıt altta '> ' ile.
    Boruda/betikte düz input(q)."""
    if not (use_color() and use_frame()):
        if info:
            print("\n".join(info))
        return input(q)
    import re
    plain = re.sub(r"\x1b\[[0-9;]*m", "", q)
    question, opts = menu.parse_options(plain)
    if opts and menu.is_interactive():                 # harfli seçenekler: ← → ile gezilir, Enter seçer, harf doğrudan seçer
        dup = next((o for o in opts if o[0] and any(p[0] == "" and p[2] == o[2] for p in opts)), None)
        if dup:                                        # 'Enter = indir' gibi tekrar: Enter satırı düşer, imleç o seçenekte başlar
            opts = [o for o in opts if o[0] != ""]
            opts.insert(0, opts.pop(opts.index(dup)))
        return menu.inline_choice(question, opts, info or (), render.colorize, KEY_COLORS)
    lines = list(info or []) + [q.rstrip().rstrip(":").rstrip()]
    show(lambda: "\n".join(lines), None, lambda t: render.colorize(_color_keys(t)))
    return input("> ")


def box(lines, args):
    """Sorulardan önceki bilgi blokları ve diğer düz çıktılar beyaz çerçevede (soru satırı çerçevenin altında kalır).
    Satır başı işaretleri renklenir: [+] başarı (yeşil), [?] bilgi (camgöbeği), [!] uyarı (sarı), [!!] risk (mor), [x] hata (kırmızı)."""
    text = "\n".join(str(x) for x in lines).strip("\n")
    if text:
        show(lambda: text, args, render.colorize)


def common(p):
    p.add_argument("--json", action="store_true", help="makine okur tek satır JSON çıktı")
    p.add_argument("--lang", choices=LANGS, help="çıktı dili")
    p.add_argument("--config-dir", help="başka bir ayar klasörü (profil)")
    p.add_argument("--debug", action="store_true", help="ayrıntı satırlarını terminale yaz (hata.log'a da yazılır)")
    p.add_argument("--only", metavar="DİST", help="yalnız bu distribütörler (örn. digikey,mouser); yalnız bu işlem için")
    p.add_argument("--skip", metavar="DİST", help="bu distribütörleri sorgulama/ekleme (örn. mouser,lcsc); yalnız bu işlem için")
    return p


# ---------------------------------------------------------------------------
# help
# ---------------------------------------------------------------------------
GROUP_COLORS = {"1": "1;4;36", "2": "1;4;32", "3": "1;4;33", "4": "1;4;34", "5": "1;4;35", "6": "1;4;90"}


def use_frame():
    """Beyaz çerçeve: terminalde varsayılan açık; KI_SUPPLY_FRAME=0 ile kapanır."""
    return os.environ.get("KI_SUPPLY_FRAME", "1") not in ("0", "no", "false")


def _can_encode(text):
    try:
        text.encode(getattr(sys.stdout, "encoding", None) or "ascii")
        return True
    except (UnicodeEncodeError, LookupError):
        return False


def use_color():
    """Renk: yalnız gerçek terminalde; NO_COLOR ortam değişkeni varsa kapalı."""
    try:
        return sys.stdout.isatty() and not os.environ.get("NO_COLOR")
    except (AttributeError, ValueError):
        return False


def colorize_overview(text):
    """Yardımın gruplu görünümünü renklendirir: grup başlıkları grup rengiyle, komut adları kalın, * kırmızı."""
    import re
    if os.name == "nt":
        os.system("")                                 # eski Windows konsolunda ANSI kaçış dizilerini açar
    out, color = [], None
    for line in text.split("\n"):
        m = re.match(r"^(\d)\. ", line)
        if m:
            color = GROUP_COLORS.get(m.group(1), "1")
            out.append(f"\x1b[{color}m{line}\x1b[0m")
            continue
        if color and set(line) == {"-"}:
            out.append(f"\x1b[{color}m{line}\x1b[0m")
            continue
        if line.startswith("  ") and not line.startswith("   "):
            m = re.match(r"^  (\S.*?)(\s{2,})(.*)$", line)
            if m and color:
                rest = re.sub(r"\s\*$", " \x1b[31m*\x1b[0m", m.group(3))
                line = f"  \x1b[1m{m.group(1)}\x1b[0m{m.group(2)}{rest}"
        elif line.startswith("* ="):
            line = "\x1b[31m*\x1b[0m" + line[1:]
        elif not line.strip():
            pass
        out.append(line)
    return "\n".join(out)


def cmd_help(args):
    topic = (args.topic or "").strip()
    if topic in COMMANDS and topic not in helptext_topics():
        fn, kw = COMMANDS[topic]
        sp = common(argparse.ArgumentParser(prog=f"ki-supply-cli {topic}", description=kw.get("help") if not kw.get("hidden") else None))
        kw.get("setup", lambda s: None)(sp)
        show(lambda: sp.format_help().rstrip(), args)
        return 0
    o = ops.help_text(None, args.topic, _lang(args))
    text = o["text"]
    show(lambda: text, args, colorize_overview if o["topic"] == "overview" else None)
    return 0


def helptext_topics():
    return set(helptext.TOPICS) | set(helptext.TOPIC_ALIASES)


def _early_help(argv):
    """Komut adı olmadan -h / --help (yanında --lang olabilir): genel yardım. Dönüş: (True, dil) ya da None."""
    toks, lang, i = [], None, 0
    while i < len(argv):
        a = argv[i]
        if a in ("--lang", "--config-dir") and i + 1 < len(argv):
            if a == "--lang":
                lang = argv[i + 1]
            i += 2
            continue
        if a.startswith("--lang="):
            lang = a.split("=", 1)[1]
        elif not (a.startswith("--config-dir=") or a == "--json"):
            toks.append(a)
        i += 1
    return (True, lang) if len(toks) == 1 and toks[0] in ("-h", "--help") else None


# ---------------------------------------------------------------------------
# config
# ---------------------------------------------------------------------------




def cmd_config(args):
    act, value = args.action, args.value
    if act == "set" and value == "-":                          # gizli giriş
        value = getpass.getpass(f"{args.key}: ") if args.key in ops.SECRET_KEYS else sys.stdin.readline().strip()
    res = ops.config(None, act, args.key or "", value, allow_secrets=True)
    if act == "path":
        box([res["settings_file"]], args)
    elif act in ("show", "get"):
        out(res, args)
    elif act == "unset":
        say(f"'{args.key}' ayardan kaldırıldı.", args)
    else:
        say(f"'{args.key}' kaydedildi.", args)
    return 0


# ---------------------------------------------------------------------------
# doctor
# ---------------------------------------------------------------------------




def cmd_doctor(args):
    o = ops.doctor(None, online=args.online)
    if args.json:
        out(o, args)
    else:
        sym = {"ok": "[ok]    ", "uyarı": "[uyarı] ", "hata": "[HATA]  "}
        if _lang(args) != "tr":
            sym = {"ok": "[ok]    ", "uyarı": "[warn]  ", "hata": "[ERROR] "}
        show(lambda: "\n".join(sym[r["status"]] + localize(r["check"], _lang(args)).ljust(26) + localize(r["detail"], _lang(args))
                               for r in o["checks"]), args)
    return 0 if o["ok"] else 1


# ---------------------------------------------------------------------------
# ayrıştırıcı ve ana işlev
# ---------------------------------------------------------------------------
COMMANDS = {}


def command(name, **kw):
    def deco(fn):
        COMMANDS[name] = (fn, kw)
        return fn
    return deco




def result(obj, args):
    out(obj, args)


def _write_flags(p):
    """Yazan komutlar onay istemez. --dry-run yalnız önizler; --yes eski betikler için kabul edilir (etkisi yok)."""
    p.add_argument("--dry-run", action="store_true", help="yazmadan yalnız önizle")
    p.add_argument("--yes", action="store_true", help=argparse.SUPPRESS)


def _writes(args):
    """Yazılsın mı? (--dry-run yoksa evet.)"""
    return not getattr(args, "dry_run", False)


def _lib_args(p, write=False):
    p.add_argument("--library", help="sembol kütüphanesi adı ya da yolu (boşsa etkin proje ya da ayardaki)")
    if "--project-dir" not in p._option_string_actions:        # _fp_arg önce eklemiş olabilir
        p.add_argument("--project-dir", help="add'in project_dir ile yazdığı proje klasörü (örn. Desktop/Projem); verilirse o projenin kütüphanesi kullanılır, etkin kütüphane değişmez")
    if write:
        _write_flags(p)


def _fp_arg(p):
    p.add_argument("--footprint-library", help="ayrı footprint kütüphanesi adı (.pretty)")
    if "--project-dir" in p._option_string_actions:           # _lib_args zaten ekledi
        return
    p.add_argument("--project-dir", help="kullanıcı klasöründe proje klasörü (örn. Desktop/Projem); sembol, footprint ve 3D orada oluşturulur")


NO_LIBRARY_HINT = ("Kütüphane klasörü seçilmemiş. Önce kalıcı bir varsayılan belirleyin: "
                   "ki-supply-cli set-lib-path default KLASÖR (ya da yerel: set-lib-path local KLASÖR; geçiş için: select-active-lib).")


def _cfg(args, need_library=False):
    """Ayar + kullanılacak kütüphane klasörü (yerel, varsayılan ya da ayardaki); mantık ops.effective_cfg içinde (MCP ile ortak)."""
    cfg = ops.effective_cfg(need_library)
    pd = getattr(args, "project_dir", None)
    if pd and getattr(args, "cmd", "") not in ("add", "create-from-bom"):        # add komutları project_dir'i kendileri işler (oluşturur)
        cfg = ops.cfg_for_project(cfg, pd)
    return service.select_dists(cfg, getattr(args, "only", None), getattr(args, "skip", None))






def _text_summary(o, lang):
    """Parça özeti, terminalde okunur biçimde: numara, bulunduğu distribütörler, açıklamalar, stok ve fiyat tablosu."""
    def L(t):
        return localize(t, lang)
    lines = [o["mpn"], f"{L('Bulundu')}: {', '.join(o['found_in'])}", ""]
    for key, label in (("description", "Açıklama"), ("detailed_description", "Ayrıntılı açıklama (Digi-Key)"),
                       ("datasheet", "Datasheet")):
        if o.get(key):
            lines.append(f"{L(label)}: {o[key]}")
    rows = [(L("Distribütör"), L("Stok adedi"), L("Min. adet"), L("Birim fiyat (min. adette)"), L("Toplam (min. adet)"),
             L("Termin"), L("Sipariş no"))]
    for d in o.get("distributors", []):
        mq = d.get("min_qty")
        price = d.get("min_unit_price") or d.get("unit_price") or "-"
        if not mq and d.get("price_qty") and d["price_qty"] > 1 and price != "-":
            price += f" ({d['price_qty']}+)"
        rows.append((d["distributor"], f"{d['stock']:,}".replace(",", "."), f"{mq:,}".replace(",", ".") if mq else "-", price,
                     d.get("min_total") or "-", localize(d.get("lead_time") or "-", lang), d.get("number") or "-"))
    widths = [max(len(r[i]) for r in rows) for i in range(len(rows[0]))]
    lines.append("")
    for n, r in enumerate(rows):
        lines.append("  ".join(c.rjust(widths[i]) if i in (1, 2) else c.ljust(widths[i]) for i, c in enumerate(r)).rstrip())
        if n == 0:
            lines.append("  ".join("-" * w for w in widths))
    if o.get("notes"):
        lines += ["", L("Notlar") + ":"] + [f"  - {localize(n, lang)}" for n in o["notes"]]
    return "\n".join(lines)


CURRENT_SPINNER = None


class busy:
    """Uzun işlemde terminalde dönen gösterge (yalnız gerçek terminalde); çalışan adımın adı göstergede görünür."""

    def __init__(self, args, text, suffix="", hide=""):
        self.hide = hide                      # örn. "LCSC": bu sözcüğü içeren adım adları göstergede görünmez (arka plan sorgusu)
        self.lang = _lang(args)
        self.text0 = localize(text, self.lang)
        self.base = self.text0 + (f": {suffix}" if suffix else "")
        self.sp = spinner.Spinner(self.base)

    def part(self, name):
        """Hangi parçanın işlendiğini göstergeye yazar (ops.add_parts ilerleme çağrısı)."""
        self.base = f"{self.text0}: {name}"
        self.sp.update(self.base)

    def __enter__(self):
        global CURRENT_SPINNER
        self.sp.__enter__()
        CURRENT_SPINNER = self.sp
        service.status_hook = lambda t: None if (self.hide and self.hide in str(t)) else self.sp.update(f"{self.base}  -  {localize(t, self.lang)}")
        return self.sp

    def __exit__(self, *exc):
        global CURRENT_SPINNER
        service.status_hook = None
        CURRENT_SPINNER = None
        return self.sp.__exit__(*exc)




B_OPTION = {"tr": "b = seçili bileşene yaz", "en": "b = write to selected", "de": "b = in ausgewählte schreiben"}


def _b_option(q, lang):
    """Seçili bileşen yoksa 'b = seçili bileşene yaz' seçeneği soluk ve üstü çizili gösterilir (renk kapalıysa: 'b = (seçili bileşen yok)')."""
    if ops._selected():
        return q
    part = B_OPTION.get(lang, B_OPTION["en"])
    if part not in q:
        return q
    if use_color():
        if os.name == "nt":
            os.system("")                             # eski Windows konsolunda ANSI kaçış dizilerini açar
        return q.replace(part, f"[9;90m{part}[0m")
    return q.replace(part, "b = " + localize("(seçili bileşen yok)", lang))


KEY_COLORS = {"e": "1;32", "y": "1;32", "j": "1;32", "b": "1;36", "Enter": "90", "g": "1;33", "d": "1;35", "o": "1;35", "a": "1;35", "i": "1;31", "h": "1;36", "k": "1;36"}


def _color_keys(q):
    """Soru satırındaki seçenek harflerini renklendirir (terminalde): e yeşil, b camgöbeği, Enter gri, g sarı, d mor."""
    if not use_color():
        return q
    import re
    return re.sub(r"(?<![\w;])(e|y|j|b|Enter|g|d|o|a|i)( = )", lambda m: f"\x1b[{KEY_COLORS[m.group(1)]}m{m.group(1)}\x1b[0m{m.group(2)}", q)


def _ask_after_summary(args):
    """Fiyat penceresinden sonra (yalnız terminalde): Enter = tamam (parça bellekte kalır), g = geri (bu sonuç bırakılır),
    d = başka distribütörde ara (arama modu menüsü yeniden açılır). Dönüş: 'ok' | 'back' | 'other'."""
    if getattr(args, "json", False) or not menu.is_interactive():
        return "ok"
    lang = _lang(args)
    sel = ops._selected()
    if sel:     # seçim varken varsayılan iş: seçili bileşene yaz (Enter); yeni bileşen açmak (e) ayrıca onay ister
        q = localize("Enter = seçili bileşene yaz (ID {id})   e = yeni bileşen olarak ekle   d = yeni arama   g = geri: ", lang)
    else:       # seçim yok: Enter = vazgeç, parça bellekte kalır (add-from-memory ile sonra yazılabilir)
        q = localize("e = kütüphaneye ekle   Enter = vazgeç (bellekte kalır)   d = yeni arama   g = geri: ", lang)
    try:
        a = _input(q.replace("{id}", str((sel or {}).get("id")))).strip().lower()
    except EOFError:
        return "ok"
    if a in ("g", "geri", "back", "z", "zurück"):
        return "back"
    if a in ("d", "diğer", "o", "other", "a", "andere"):
        return "other"
    if a in ("e", "ekle", "add", "evet", "y", "yes", "j", "ja", "hinzufügen"):
        if sel:
            info = ["[!] " + localize("Seçili bileşen var:", lang) + f" ID {sel.get('id')} ({sel.get('symbol')})"]
            try:
                ok = _input(localize("Yine de yeni bileşen açılsın mı? (e = evet, Enter = hayır): ", lang), info).strip().lower()
            except EOFError:
                ok = ""
            if ok not in ("e", "evet", "y", "yes", "j", "ja"):
                say("[?] " + localize("Yeni bileşen açılmadı; parça bellekte.", lang), args)
                return "ok"
        return "add"
    if a in ("b", "bileşen", "bilesen", "selected", "w", "write") or (a == "" and sel):
        if not sel:
            say("[?] " + localize("Seçili bileşen yok; parça bellekte.", lang), args)
            return "ok"
        return "selected"
    return "ok"


def _after_summary(args, text):
    act = _ask_after_summary(args)
    if act == "back":
        ops.drop_staged()
        say("Sonuç bırakıldı; bellekte parça yok.", args)
    elif act == "other":                                   # yeni metin girilebilir (Enter = aynı metin); sonra arama modu menüsü
        return _new_search(args, text)
    elif act == "selected":                                # bellekteki parçayı seçili (örn. init ile açılmış) bileşene yaz
        return _write_to_selected(args)
    elif act == "add":                                     # bellekteki parçayı hemen ekle (ki-supply-cli add ile aynı)
        argv = ["add"] + (["--lang", args.lang] if getattr(args, "lang", None) else []) +                (["--config-dir", args.config_dir] if getattr(args, "config_dir", None) else [])
        add_args = build_parser().parse_args(argv)
        return add_args.func(add_args)
    return 0


def _plan_lines(plan, lang, with_changes=True):
    """b / add-from-memory onayından önce gösterilen bilgi (beyaz çerçevede): hedef, öncelik, numara farkı, yazılacaklar, dolu alanlar."""
    lines = [localize("Hedef bileşen:", lang) + f" {plan['symbol']}   " + localize("bellekteki parça:", lang) + f" {plan.get('part')}"]
    pr = plan.get("priority") or {}
    if pr.get("policy") == "keep":
        lines.append("[?] " + localize("Öncelik:", lang) + f" {pr.get('current')} > {pr.get('incoming')}: "
                     + localize("genel alanlar ve ad korunur; yalnız distribütör yuvası eklenir.", lang))
    elif pr.get("policy") == "auto" and pr.get("current"):
        lines.append("[?] " + localize("Öncelik:", lang) + f" {pr.get('incoming')} >= {pr.get('current')}: "
                     + localize("genel alanlar güncellenir.", lang))
    mm = plan.get("mpn_mismatch")
    if mm:
        lines.append("[!] " + localize("DİKKAT: üretici numaraları farklı", lang) + f": {mm['symbol']} / " + localize("bellekteki", lang)
                     + f" {mm['staged']}")
    todo = list(plan.get("fields") or []) + list(plan.get("slots") or [])
    if todo:
        lines.append(localize("Yazılacak:", lang) + " " + ", ".join(todo))
    if with_changes and plan.get("changes"):
        lines.append("[!!] " + localize("Dolu alanlar (şimdiki -> yeni):", lang))
        lines += [f"  {c['field']}: {c['old']}  ->  {c['new']}" for c in plan["changes"]]
    return lines


def _write_result(o, args):
    """b / add-from-memory (bileşene) sonucu: okunur ve beyaz çerçevede (ham alan adları yerine)."""
    if getattr(args, "json", False) or os.environ.get("KI_SUPPLY_JSON"):      # betik JSON istiyor
        result(o, args)
        return
    lang = _lang(args)
    L = lambda t: localize(t, lang)
    lines = [L("Sembol:") + f" {o['symbol']}", L("Kütüphane:") + f" {o.get('library', '')}"]
    if o.get("fields"):
        lines.append(L("Yazılan alanlar:") + " " + ", ".join(o["fields"]))
    if o.get("slots"):
        lines.append(L("Eklenen yuvalar:") + " " + ", ".join(o["slots"]))
    pr = o.get("priority") or {}
    if pr.get("policy") == "keep" and o.get("kept_by_priority"):
        lines.append("[?] " + L("Öncelik:") + f" {pr.get('current')} > {pr.get('incoming')}: " + L("korunan alanlar ve ad:") + " "
                     + ", ".join(o["kept_by_priority"]))
    if o.get("kept"):
        lines.append(L("Dokunulmayan:") + " " + ", ".join(o["kept"]))
    mm = o.get("mpn_mismatch")
    if mm:
        lines.append("[!] " + L("DİKKAT: üretici numaraları farklı") + f": {mm['symbol']} / " + L("bellekteki") + f" {mm['staged']}")
    ren = o.get("rename") or {}
    if ren.get("applied"):
        lines.append(L("Sembol adı:") + f" {ren['from']}  ->  {ren['to']}")
        if ren.get("warning"):
            lines.append("[!] " + L(ren["warning"]))
    lines.append(("[+] " + L("Yazıldı.")) if o.get("written") else ("[-] " + L(o.get("message") or "Yazılmadı.")))
    if o.get("backup"):
        lines.append(L("Yedek:") + f" {o['backup']}")
    if o.get("written") and o.get("reminder"):
        lines.append("-> " + L(o["reminder"]))
    text = "\n".join(lines)
    show(lambda: text, args, render.colorize)


def _write_to_selected(args):
    """Fiyat penceresinde 'b': bellekteki parçayı seçili bileşene yazar; seçim yoksa ID sorulur. Distribütöre yeniden sorulmaz."""
    cfg = _cfg(args, True)
    sel = ops._selected()                                  # seçim kendi kütüphanesiyle kayıtlı (etkin kütüphane farklı olabilir)
    sym, lib = (sel["symbol"], sel.get("library")) if sel else (None, None)
    if not sym:
        try:
            sym = _input(localize("Seçili bileşen yok. Hangi bileşene yazılsın? (ID, Enter = vazgeç): ", _lang(args))).strip()
        except EOFError:
            sym = ""
        if not sym:
            say("Vazgeçildi; parça bellekte kaldı.", args)
            return 0
    lang = _lang(args)
    plan = ops.write_staged(cfg, sym, lib, dry_run=True)       # önce plan: dolu alanlar ve numara farkı gösterilir, üstüne yazmak sorulur
    overwrite = False
    if plan.get("changes"):
        plan_text = "\n".join(_plan_lines(plan, lang))
        show(lambda: plan_text, args, render.colorize)
        try:
            a = _input(localize("Dolu alanların üstüne de yazılsın mı? (e = evet, Enter = hayır: yalnız boşlar): ", lang)).strip().lower()
        except EOFError:
            a = ""
        overwrite = a in ("e", "evet", "y", "yes", "j", "ja")
    o = ops.write_staged(cfg, sym, lib, overwrite=overwrite)
    _write_result(o, args)
    if o.get("written") and o.get("symbol"):
        _offer_model(args, cfg, {"results": [{"symbol": o["symbol"], "status": "güncellendi"}]}, lib)
    return 0


def _show_summary(o, args):
    """Parça özetini yazar ve eklemek için ne yazılacağını hatırlatır (terminalde kırmızı)."""
    if getattr(args, "json", False) or not sys.stdout.isatty():
        result(o, args)
        return
    hint = ""                                          # ekleme fiyat penceresindeki sorudan yapılır (e = kütüphaneye ekle)

    def make():
        return _text_summary(o, _lang(args)) + (("\n\n" + hint) if hint else "")

    def paint(text):                                  # ipucu satırı terminalde kırmızı
        return text[:-len(hint)] + f"\x1b[31m{hint}\x1b[0m" if hint and text.endswith(hint) else text
    show(make, args, paint)




def _setup_search(p):
    p.add_argument("text", nargs="*", metavar="METIN", help="aranacak metin ya da distribütör numarası")
    p.add_argument("--distributor", type=str.lower, choices=("all", "auto", "mouser", "digikey", "farnell", "lcsc", "tme"),
                   help="all (ya da auto): tüm distribütörler; bir ad: yalnız o distribütör. Verilmezse terminalde arama modu sorulur "
                        "(Tüm Distribütörlerde / Yalnız X)")
    p.add_argument("--more", action="store_true", help="listenin devamını getir (Digi-Key: sonraki 50 ürün)")
    p.add_argument("--refresh", action="store_true", help="son listeyi hafızadan değil, distribütörden yeniden al")
    _lcsc_flag(p)






def _menu_rows(o):
    rows = []
    for it in o["results"]:
        stock = it.get("stock")
        rows.append(" | ".join(x for x in (it["manufacturer"], it["mpn"], f"stok {stock:,}".replace(",", ".") if stock is not None else "",
                                           it.get("description", "")) if x))
    if o.get("has_more"):
        rows.append(localize("Daha fazla ürün yükle…", "tr"))
    return rows


def _choose_in_terminal(cfg, o, args):
    """Ok tuşlarıyla seçim. Dönüş: (seçilen satır (1'den) ya da None, son liste)."""
    lang = _lang(args)
    footer = localize("Yukarı/Aşağı ok: gez   Enter: seç   Esc: çık", lang)
    while True:
        rows = _menu_rows(o)
        if lang != "tr" and o.get("has_more"):
            rows[-1] = localize("Daha fazla ürün yükle…", lang)
        title = f"{o['source']}: {o['query']}  ({o['count']}/{o.get('total', o['count'])})"
        i = menu.select(rows, title=title, footer=footer)
        if i is None:
            return None, o
        if i < len(o["results"]):
            return i + 1, o
        with busy(args, "Sonraki ürünler yükleniyor…"):             # "Daha fazla" satırı
            o = ops.search(cfg, o["query"], o.get("distributor") or None, more=True)


SEARCH_MODES = (("Tüm Distribütörlerde", None), ("Yalnız Digi-Key", "digikey"), ("Yalnız Mouser", "mouser"), ("Yalnız Farnell", "farnell"),
                ("Yalnız LCSC", "lcsc"), ("Yalnız TME", "tme"))          # GUI'deki arama modlarıyla aynı; her distribütör için bir satır
_MODE_TR = {"Yalnız Digi-Key": "Yalnız Digi-Key", "Yalnız Mouser": "Yalnız Mouser", "Yalnız Farnell": "Yalnız Farnell", "Yalnız LCSC": "Yalnız LCSC", "Yalnız TME": "Yalnız TME"}


def _ask_search_mode(args, text):
    """Terminalde arama modu menüsü (ok tuşlarıyla): Otomatik ya da Yalnız X. Dönüş: (distribütör anahtarı ya da None, iptal mi).
    Son seçilen mod bir sonrakinde seçili gelir. Menü yalnız gerçek terminalde ve --distributor verilmediyse çıkar."""
    st = state.load()
    last = st.get("search_mode") or ""
    avail = set(core.available_search_modes(_cfg(args)))                  # anahtarı girilmemiş distribütörün satırı yok
    modes = [(n, k) for n, k in SEARCH_MODES if k is None or _MODE_TR.get(n) in avail]
    if len(modes) <= 1:
        return None, False                                                 # tek kullanılabilir kaynak: seçilecek bir şey yok
    start = next((i for i, (_n, k) in enumerate(modes) if (k or "") == last), 0)
    lang = _lang(args)
    rows = [localize(name, lang) for name, _k in modes]
    i = menu.select(rows, title=localize("Arama modu:", lang) + f" {text}", footer=localize("Yukarı/Aşağı ok: gez   Enter: seç   Esc: çık", lang),
                    start=start)
    if i is None:
        return None, True
    key = modes[i][1]
    st["search_mode"] = key or ""
    state.save(st)
    return key, False


@command("search", help="distribütörlerde parça ara; seçilen sonuç belleğe alınır (add ile eklenir)", setup=_setup_search)
def cmd_search(args):
    cfg = _cfg(args)
    text = " ".join(args.text).strip()
    if not text:
        raise CliError("Aranacak metni yaz (örn. ki-supply-cli search NE555).")
    dist = None if args.distributor in (None, "auto", "all") else args.distributor
    if args.distributor is None and not args.json and not args.more and menu.is_interactive() and not service.is_direct_number(text):
        try:
            dist, cancelled = _ask_search_mode(args, text)
        except (OSError, ImportError, ValueError):
            dist, cancelled = None, False                  # tuşlar okunamadı: Otomatik
        if cancelled:
            say("Vazgeçildi.", args)
            return 0
    elif dist is None and args.more:
        dist = (state.load().get("last_search") or {}).get("distributor") or None      # devamı: listenin kendi modu
    interactive = not args.json and menu.is_interactive()
    service.merge_handler = _make_merge_ask(args) if interactive else None   # numara farkı sessiz geçilmez
    service.choose_handler = _make_choose(args) if interactive and not dist else None   # LCSC'de çok aday: seçim aramada yapılır
    try:
        with busy(args, "Aranıyor…"):
            o = ops.search(cfg, text, dist, args.more, args.refresh, args.lcsc)
    except MergeAbort as e:
        return _merge_abort(args, e, text)
    finally:
        service.merge_handler = service.choose_handler = None
    if "results" in o:
        if not args.json and menu.is_interactive():
            keys_ok = True
            try:
                n, o = _choose_in_terminal(cfg, o, args)
            except (OSError, ImportError, ValueError):
                n, keys_ok = None, False                   # terminal tuşları okunamadı: numaralı listeye dön
            if n is None and keys_ok:                      # Esc: kullanıcı vazgeçti, listeyi bir daha basma
                say("Vazgeçildi. Listeyi yeniden görmek için: ki-supply-cli search METİN; numarayla seçmek için: ki-supply-cli pick NUMARA", args)
                return 0
            if n:
                single = bool(o.get("distributor"))                  # bireysel mod: LCSC arka planda sorulur (kullanıcıya gösterilmez)
                service.choose_handler = None if single else _make_choose(args)
                service.merge_handler = _make_merge_ask(args)
                try:
                    with busy(args, "Seçilen distribütörde aranıyor…" if single else "Tüm distribütörlerde aranıyor…"):
                        summary = ops.pick(cfg, n)
                except MergeAbort as e:
                    return _merge_abort(args, e, text)
                finally:
                    service.choose_handler = service.merge_handler = None
                _show_summary(summary, args)
                return _after_summary(args, text)
        result(o, args)
        return 0
    _show_summary(o, args)
    return _after_summary(args, text)


@command("pick", help=argparse.SUPPRESS, hidden=True,          # gizli: terminalde menüden seçilir; betikler ve MCP (pick_part) kullanır
         setup=lambda p: (p.add_argument("n", type=int, metavar="NUMARA"), _lcsc_flag(p),
                          p.add_argument("--list", dest="list_id", metavar="KOD",
                                         help="numaranın ait olduğu listenin kodu (search çıktısında); liste değiştiyse reddedilir")))
def cmd_pick(args):
    interactive = not args.json and menu.is_interactive()
    single = bool((state.load().get("last_search") or {}).get("distributor")) and interactive        # bireysel mod: yalnız o distribütör
    service.choose_handler = _make_choose(args) if interactive and not single else None
    service.merge_handler = _make_merge_ask(args) if interactive else None
    try:
        with busy(args, "Seçilen distribütörde aranıyor…" if single else "Tüm distribütörlerde aranıyor…"):
            o = ops.pick(_cfg(args), args.n, args.lcsc, args.list_id)
    except MergeAbort as e:
        args.more = args.refresh = False
        args.distributor = None
        return _merge_abort(args, e, (state.load().get("last_search") or {}).get("query") or "")
    finally:
        service.choose_handler = service.merge_handler = None
    _show_summary(o, args)
    return 0


@command("part", help=argparse.SUPPRESS, hidden=True, setup=lambda p: (p.add_argument("number"), p.add_argument("--distributor", choices=("mouser", "digikey", "farnell", "lcsc", "tme"))))
def cmd_part(args):
    result(service.get_part(_cfg(args), args.number, args.distributor), args)
    return 0


def _make_confirm(args):
    """Terminalde riskli adımı kullanıcıya sorar: bilgileri listeler, yalnız açık onayla (e/evet) devam eder."""
    lang = _lang(args)

    colors = {"Mouser": "1;34", "Digi-Key": "1;36", "Farnell": "1;32", "LCSC": "1;35"}

    def paint(text, code):
        return f"\x1b[{code}m{text}\x1b[0m" if use_color() else text

    def ask(title, text, details=()):
        body = "\n".join(ln for ln in (text or "").splitlines()
                         if not ln.strip().endswith(("Kaydedilsin mi?", "kaydedilsin mi?")))
        lines = ["[!] " + localize(title, lang), body.rstrip()]
        for d in details:                              # her distribütörün numarası, açıklaması ve kılıfı (paket farkı görünsün)
            lines += ["", paint(d["distributor"], colors.get(d["distributor"], "1")), f"  {localize('Numara', lang)}: {d['mpn'] or '-'}"]
            if d.get("package"):
                lines.append(f"  {localize('Kılıf', lang)}: {d['package']}")
            if d.get("description"):
                lines.append(f"  {localize('Açıklama', lang)}: {d['description']}")
        box(lines, args)
        q = localize("Eklensin mi? Onaylamak için 'e' yazıp Enter'a basın (yalnız Enter = eklenmez): ", lang)
        if CURRENT_SPINNER is not None:
            CURRENT_SPINNER.pause()
        try:
            return _input(q).strip().lower() in ("e", "evet", "y", "yes", "j", "ja")
        except EOFError:
            return False
        finally:
            if CURRENT_SPINNER is not None:
                CURRENT_SPINNER.resume()
    return ask


def _make_choose(args):
    """Terminalde LCSC'de birden çok eşleşme varsa ok tuşlu listeden seçtirir (iptal: None)."""
    lang = _lang(args)

    def choose(title, rows):
        if CURRENT_SPINNER is not None:
            CURRENT_SPINNER.pause()
        try:
            t = title if not str(title).startswith("LCSC: doğru") else "LCSC'de birden çok ürün eşleşti; birini seç"
            return menu.select([localize(r, lang) for r in rows], title=localize(t, lang),
                               footer=localize("Yukarı/Aşağı ok: gez   Enter: seç   Esc: çık", lang))
        finally:
            if CURRENT_SPINNER is not None:
                CURRENT_SPINNER.resume()
    return choose


class MergeAbort(Exception):
    """Çakışma sorusunda 'a' (yeni arama) ya da 'i' (iptal): seçim yapılmadan aramadan çıkılır; bellekteki parça değişmez."""

    def __init__(self, action, text=None):
        super().__init__(action)
        self.action, self.text = action, text


def _merge_abort(args, e, text):
    """MergeAbort sonrası: iptalde hiçbir şey değişmez; yeni aramada metin sorulur (Enter = aynı metin) ve arama modu menüsü açılır."""
    if e.action == "cancel":
        say("Vazgeçildi; bellekteki parça değişmedi.", args)
        return 0
    return _new_search(args, text, e.text)


def _new_search(args, text, new=None):
    """Ana menüye çıkmadan yeni arama: metin sorulur (Enter = aynı metin; new verilmişse sorulmaz), sonra arama modu menüsüyle search yeniden başlar."""
    if new is None:
        try:
            new = _input(localize("Yeni arama metni (Enter = aynı metin)", _lang(args)) + f" [{text}]: ").strip()
        except EOFError:
            new = ""
    args.text = (new or text).split()
    args.distributor, args.refresh, args.more = None, True, False
    return cmd_search(args)


def _make_merge_ask(args):
    """Terminalde: ekrandaki parçadan farklı bir parça bulunduğunda sorar (GUI'deki 'Üretici numaraları farklı' sorusu)."""
    lang = _lang(args)

    def ask(old, new):
        if CURRENT_SPINNER is not None:
            CURRENT_SPINNER.pause()
        try:
            box(["[!] " + localize("Ekrandaki parça:", lang) + f" {old}", "    " + localize("Bu aramanın parçası:", lang) + f" {new}"], args)
            q = localize("Üretici numaraları farklı. e = ekrandakine ekle, Enter = yeni parça başlasın, a = yeni arama, i = iptal: ", lang)
            try:
                a = _input(q).strip().lower()
            except EOFError:
                return False
            if a in ("a", "ara", "yeni arama", "s", "search", "suche"):
                raise MergeAbort("new")
            if a in ("i", "iptal", "c", "cancel", "abbrechen"):
                raise MergeAbort("cancel")
            return a in ("e", "evet", "y", "yes", "j", "ja")
        finally:
            if CURRENT_SPINNER is not None:
                CURRENT_SPINNER.resume()
    return ask


def _make_easyeda_ask(args):
    """Terminalde LCSC'den sembol çizimi, footprint ve 3D indirmeden önce sorar (e = indir, h = yalnız metin alanları, i = iptal)."""
    lang = _lang(args)

    def ask(lcsc, name):
        if CURRENT_SPINNER is not None:
            CURRENT_SPINNER.pause()
        try:
            box(["[?] " + localize("LCSC", lang) + f" {lcsc}: " + localize("sembol çizimi, footprint ve 3D model indirilsin mi?", lang)], args)
            q = localize("e = indir, h = yalnız metin alanları, i = iptal (Enter = indir): ", lang)
            try:
                a = _input(q).strip().lower()
            except EOFError:
                return True
            if a in ("i", "iptal", "c", "cancel", "a", "abbrechen"):
                return None
            return a not in ("h", "hayır", "hayir", "n", "no", "nein")
        finally:
            if CURRENT_SPINNER is not None:
                CURRENT_SPINNER.resume()
    return ask


def _model_flags(p, slot=True):
    p.add_argument("--model", action=argparse.BooleanOptionalAction, default=None,
                   help="sembol çizimi, footprint ve 3D model (LCSC/EasyEDA) indir; --no-model indirme. Verilmezse inmez: "
                        "terminalde ekleme bittikten sonra sorulur (Enter = indirme)")
    if slot:
        p.add_argument("--lcsc-slot", action=argparse.BooleanOptionalAction, default=None,
                       help="--model için bulunan LCSC verisi distribütör yuvasına da girsin mi (verilmezse terminalde sorulur, betikte girmez)")


def _rename_flag(p):
    p.add_argument("--rename-symbol", action=argparse.BooleanOptionalAction, default=None,
                   help="yuva doldurulunca sembol adı bu distribütörün kaydına göre değişsin mi (verilmezse terminalde sorulur, betikte değişmez). "
                        "Şemalardaki bağlantılar güncellenmez")


def _make_rename_ask(args):
    """Terminalde: sembol adı bu distribütörün kaydına göre güncellensin mi? Varsayılan cevap (Enter): bu distribütör ayardaki ad kaynağıysa evet."""
    lang = _lang(args)

    def ask(old, new, default):
        if CURRENT_SPINNER is not None:
            CURRENT_SPINNER.pause()
        try:
            box(["[!!] " + localize("Sembol adı güncellensin mi?", lang), f"  {localize('şimdiki', lang)}: {old}",
                 f"  {localize('yeni', lang)}   : {new}", "[!] " + localize("Şemalardaki 'KÜTÜPHANE:ESKİ' bağlantıları güncellenmez.", lang)], args)
            q = localize("e = değiştir, h = değiştirme", lang) + (" (Enter = " + localize("değiştir", lang) + "): " if default
                                                                  else " (Enter = " + localize("değiştirme", lang) + "): ")
            try:
                a = _input(q).strip().lower()
            except EOFError:
                return False
            if not a:
                return bool(default)
            return a in ("e", "evet", "y", "yes", "j", "ja")
        finally:
            if CURRENT_SPINNER is not None:
                CURRENT_SPINNER.resume()
    return ask


def _make_name_ask(args):
    """Terminalde, ad kaynağı 'Custom' iken yeni parçanın sembol adını sorar (Enter = öneri: üretici numarası)."""
    lang = _lang(args)

    def ask(default):
        if CURRENT_SPINNER is not None:
            CURRENT_SPINNER.pause()
        try:
            try:
                a = _input(localize("Sembol adı", lang) + f" [{default}]: ").strip()
            except EOFError:
                return default
            return a if a else default
        finally:
            if CURRENT_SPINNER is not None:
                CURRENT_SPINNER.resume()
    return ask


def _make_slot_ask(args):
    """Terminalde: model için temin edilen LCSC verisi LCSC distribütör yuvasına da girilsin mi? (e = gir, Enter = girme)."""
    lang = _lang(args)

    def ask(code, name):
        if CURRENT_SPINNER is not None:
            CURRENT_SPINNER.pause()
        try:
            box(["[?] " + localize("LCSC", lang) + f" {code}: " + localize("LCSC verisi (numara, stok, fiyat) distribütör yuvasına da girilsin mi?", lang)], args)
            try:
                a = _input(localize("e = gir, h = girme (Enter = girme): ", lang)).strip().lower()
            except EOFError:
                return False
            return a in ("e", "evet", "y", "yes", "j", "ja")
        finally:
            if CURRENT_SPINNER is not None:
                CURRENT_SPINNER.resume()
    return ask


def _make_lcsc_search_ask(args):
    """Terminalde: hiç distribütörü olmayan sembolde model istenince LCSC'de aranmadan önce sorar. Dönüş: True (ara + LCSC yuvasına ekle),
    False (ara, yalnız model), None (iptal: Enter)."""
    lang = _lang(args)

    def ask(name, mpn):
        if CURRENT_SPINNER is not None:
            CURRENT_SPINNER.pause()
        try:
            box(["[!] " + localize("Sembolde hiç distribütör yok:", lang) + f" {name} ({mpn or '-'})"], args)
            try:
                a = _input(localize("EasyEDA, LCSC ürün kodu ile aranır. LCSC distribütör olarak da eklensin mi? "
                                   "(e = evet, h = hayır: yalnız model, Enter = iptal): ", lang)).strip().lower()
            except EOFError:
                return None
            if a in ("e", "evet", "y", "yes", "j", "ja"):
                return True
            if a in ("h", "hayır", "hayir", "n", "no", "nein"):
                return False
            return None
        finally:
            if CURRENT_SPINNER is not None:
                CURRENT_SPINNER.resume()
    return ask


def _lcsc_flag(p):
    p.add_argument("--lcsc", metavar="KOD", help="LCSC'de birden çok ürün eşleşirse seçilecek LCSC kodu (örn. C25804); verilmezse terminalde listeden seçilir")


def _setup_add(p):
    p.add_argument("numbers", nargs="*", metavar="NUMARA",
                   help="search ile belleğe alınmış parça numaraları (boşsa en son aranan); add distribütöre sormaz")
    _lib_args(p, True)
    _fp_arg(p)
    p.add_argument("--library-name", metavar="AD", help="kütüphane adı (--project-dir ile)")
    p.add_argument("--on-duplicate", choices=("skip", "new_name", "overwrite"), default="skip")
    p.add_argument("--on-mismatch", choices=("skip", "add"),
                   help="distribütör numaraları farklıysa: skip (ekleme) ya da add (yine de ekle); verilmezse terminalde sorulur")
    _model_flags(p)
    p.add_argument("--name", metavar="AD", help="sembol adı (yalnız tek parça eklerken); verilmezse ayardaki ad kaynağına göre üretilir "
                                                  "(name_source=Custom ise terminalde sorulur)")
    p.add_argument("--overwrite", metavar="TÜR", nargs="?", const="all", default="",
                   help="var olanın üstüne yaz: tek başına = hepsi (aynı numaralı sembol dahil); ya da symbol, footprint, model (virgülle)")
    _lcsc_flag(p)


@command("add", help=argparse.SUPPRESS, hidden=True,   # gizli: kullanıcı fiyat penceresinde 'e' ile ekler; betikler ve MCP (add_parts) kullanır
         setup=_setup_add)
def cmd_add(args):
    write = _writes(args)
    cfg = _cfg(args, True)
    interactive = not args.json and menu.is_interactive()
    ids_cfg = ops.cfg_for_project(cfg, args.project_dir) if args.project_dir and args.numbers else cfg
    ids = [n for n in args.numbers if ops._ID_RE.match(str(n))]
    if ids:                                                # add ID kaldırıldı (Adem kararı, 05.12.2026)
        raise CliError(f"add ID almaz. Model için: add_model {ids[0]}; bileşene veri için: select {ids[0]}, search NUMARA, b = seçili bileşene yaz; "
                       f"boş bileşen: init {ids[0]}")
    asking = write and args.on_mismatch is None and interactive
    service.confirm_handler = _make_confirm(args) if asking else None      # terminalde numara farkı kullanıcıya sorulur
    service.choose_handler = _make_choose(args) if interactive else None
    service.easyeda_handler = None             # model ekleme sırasında kendiliğinden inmez; --model verilirse iner, yoksa sonra sorulur
    service.lcsc_slot_handler = _make_slot_ask(args) if write and interactive and args.lcsc_slot is None else None
    service.name_handler = _make_name_ask(args) if write and interactive and not args.name else None
    service.lcsc_search_handler = _make_lcsc_search_ask(args) if write and interactive else None
    bz = busy(args, "Parça ekleniyor" if write else "Önizleniyor…")
    try:
        with bz:
            o = ops.add_parts(cfg, args.numbers, args.library, dry_run=not write, distributor=None,
                              on_duplicate="overwrite" if args.overwrite == "all" else args.on_duplicate, on_mismatch=args.on_mismatch or "skip",
                              model=args.model, footprint_library=args.footprint_library,
                              project_dir=args.project_dir, library_name=args.library_name, max_items=None,
                              progress=bz.part, overwrite=args.overwrite, lcsc=args.lcsc, lcsc_slot=args.lcsc_slot,
                              symbol_name=args.name, staged_only=True)
    finally:
        service.confirm_handler = service.choose_handler = service.easyeda_handler = service.lcsc_slot_handler = None
        service.name_handler = service.lcsc_search_handler = None
    result(o, args)
    count = o["summary"]
    code = 1 if write and (count.get("atlandı") or count.get("hata") or count.get("seçim gerekli")) else 0
    if write and interactive and args.model is None:
        _offer_model(args, ids_cfg if args.project_dir else cfg, o)
    return code


def _setup_add_from_memory(p):
    p.add_argument("symbol", nargs="?", metavar="ID|SEMBOL", help="yazılacak bileşen (boşsa seçili bileşen; o da yoksa yeni bileşen)")
    p.add_argument("--part", metavar="NUMARA|SIRA", help="bellekteki hangi parça (boşsa en son aranan; birden çoksa terminalde sorulur)")
    p.add_argument("--list", action="store_true", help="bellekte biriken parçaları göster")
    p.add_argument("--overwrite", action="store_true", help="dolu alanların da üstüne yaz (verilmezse terminalde sorulur)")
    p.add_argument("--yes", action="store_true", help="onay sorma (betik)")
    p.add_argument("--dry-run", action="store_true", help="yazmadan yalnız önizle")
    p.add_argument("--on-mismatch", choices=("skip", "add"),
                   help="yeni bileşende distribütör numaraları farklıysa: skip (ekleme) ya da add; verilmezse terminalde sorulur")
    _lib_args(p)


@command("add-from-memory", help="bellekte biriken parçayı onayla yaz: ID ya da seçili (init) bileşene, yoksa yeni bileşen olarak",
         setup=_setup_add_from_memory)
def cmd_add_from_memory(args):
    lang = _lang(args)
    if args.list:
        result(ops.list_memory(None), args)
        return 0
    cfg = _cfg(args, True)
    interactive = not args.json and menu.is_interactive()
    part = args.part
    mem = ops.list_memory(None)["parts"]
    if not part and interactive and len(mem) > 1:            # birden çok parça birikmiş: hangisi?
        rows = [f"{r['mpn']}  ({', '.join(r['found_in']) or '-'})" for r in mem]
        i = menu.select(rows, title=localize("Bellekteki hangi parça yazılsın?", lang),
                        footer=localize("Yukarı/Aşağı ok: gez   Enter: seç   Esc: çık", lang))
        if i is None:
            say("Vazgeçildi.", args)
            return 0
        part = mem[i]["mpn"]
    if args.symbol and not _is_symbol(cfg, args.library, args.symbol):
        raise CliError(f"'{args.symbol}' kütüphanede yok. Boş bileşen için: init {args.symbol}")
    plan = ops.add_from_memory(cfg, args.symbol, part, args.library, dry_run=True, overwrite=args.overwrite)
    if args.dry_run:
        result(plan, args)
        return 0
    overwrite = args.overwrite
    if not args.yes:
        if not interactive:
            raise CliError("add-from-memory onay ister: terminalde sorulur; betikte --yes ver (önizleme: --dry-run).")
        if plan.get("mode") == "bileşene":
            plan_text = "\n".join(_plan_lines(plan, lang, with_changes=not overwrite))
        else:
            plan_text = localize("Bileşen seçili değil; parça kütüphaneye yeni bileşen olarak eklenecek:", lang) + f" {plan.get('part')}"
        show(lambda: plan_text, args, render.colorize)
        if plan.get("mode") == "bileşene" and plan.get("changes") and not overwrite:
            try:                                           # tek soru: üstüne yazma kararı ve onay birlikte
                a = _input(localize("Yazılsın mı? e = evet (dolu alanların da üstüne), b = yalnız boş alanlar, Enter = vazgeç: ", lang)).strip().lower()
            except EOFError:
                a = ""
            if a in ("e", "evet", "y", "yes", "j", "ja"):
                overwrite = True
            elif a not in ("b", "boş", "bos", "empty", "leer"):
                say("Vazgeçildi; parça bellekte kaldı.", args)
                return 0
        elif not _ask_yes(args, localize("Yazılsın mı?", lang)):
            say("Vazgeçildi; parça bellekte kaldı.", args)
            return 0
    service.confirm_handler = _make_confirm(args) if interactive and args.on_mismatch is None else None   # numara farkı sorulur
    try:
        o = ops.add_from_memory(cfg, args.symbol, part, args.library, overwrite=overwrite, on_mismatch=args.on_mismatch or "skip")
    finally:
        service.confirm_handler = None
    _write_result(o, args) if o.get("mode") == "bileşene" else result(o, args)
    count = o.get("summary") or {}
    if count.get("atlandı") or count.get("hata") or count.get("seçim gerekli"):
        return 1
    if interactive:
        if o.get("mode") == "bileşene" and (o.get("written") or (o.get("rename") or {}).get("applied")):
            _offer_model(args, cfg, {"results": [{"symbol": o["symbol"], "status": "güncellendi"}]}, o.get("library"))
        elif o.get("mode") == "yeni bileşen":
            _offer_model(args, cfg, o)
    return 0


def _setup_add_model(p):
    p.add_argument("symbol", nargs="?", metavar="ID|SEMBOL", help="var olan bileşen (boşsa select ile seçilen)")
    _lib_args(p, True)
    p.add_argument("--overwrite", metavar="TÜR", nargs="?", const="all", default="",
                   help="diskte var olanın üstüne yaz: tek başına = hepsi; ya da symbol, footprint, model (virgülle)")
    _lcsc_flag(p)
    p.add_argument("--lcsc-slot", action=argparse.BooleanOptionalAction, default=None,
                   help="LCSC yuvası boşsa bulunan LCSC verisi yuvaya da girsin mi (verilmezse terminalde sorulur, betikte girmez)")


@command("add_model", help="var olan bileşene sembol çizimi, footprint ve 3D (EasyEDA) indir (ID yoksa seçili bileşen)", setup=_setup_add_model)
def cmd_add_model(args):
    write = _writes(args)
    cfg = _cfg(args, True)
    interactive = not args.json and menu.is_interactive()
    symbol = args.symbol or _need_selected(cfg, args.library)
    if not args.project_dir and not _is_symbol(cfg, args.library, symbol):
        raise CliError(f"'{symbol}' kütüphanede yok. Boş bileşen için: init")
    service.choose_handler = _make_choose(args) if interactive else None
    service.lcsc_slot_handler = _make_slot_ask(args) if write and interactive and args.lcsc_slot is None else None
    service.lcsc_search_handler = _make_lcsc_search_ask(args) if write and interactive else None
    try:
        with busy(args, "Dosyalar indiriliyor…" if write else "Plan hazırlanıyor…"):
            o = ops.add_to_symbols(cfg, [symbol], None, True, args.library, dry_run=not write, overwrite=args.overwrite,
                                   lcsc=args.lcsc, lcsc_slot=args.lcsc_slot)
    finally:
        service.choose_handler = service.lcsc_slot_handler = service.lcsc_search_handler = None
    result(o, args)
    count = o["summary"]
    return 1 if write and (count.get("atlandı") or count.get("seçim gerekli")) else 0


def _offer_model(args, cfg, o, library=None):
    """Ekleme ya da yuva doldurma bittikten sonra (yalnız terminalde): sembol çizimi, footprint ve 3D'si eksik olan semboller için
    EasyEDA indirmesi SORULUR (Enter = indirme). Evet: add_model ID ile aynı iş."""
    syms = []
    for r in o.get("results") or []:
        if r.get("symbol") and r.get("status") in ("eklendi", "güncellendi") and r["symbol"] not in syms:
            try:
                files = ops.get_field(cfg, r["symbol"], None, library or getattr(args, "library", None)).get("files") or {}
            except (service.ServiceError, OSError, ValueError):
                continue
            if any((f or {}).get("exists") is False for f in files.values()):
                syms.append(r["symbol"])
    if not syms:
        return
    lang = _lang(args)
    info = localize("Sembol çizimi, footprint ve 3D (EasyEDA) eksik:", lang) + " " + ", ".join(syms)
    try:
        a = _input(localize("İndirilsin mi? (e = indir, Enter = indirme): ", lang), [info]).strip().lower()
    except EOFError:
        a = ""
    if a not in ("e", "evet", "y", "yes", "j", "ja"):
        say("[?] " + localize("İndirilmedi. Sonra indirmek için: add_model ID", _lang(args)), args)
        return
    service.choose_handler = _make_choose(args)
    service.lcsc_slot_handler = _make_slot_ask(args) if getattr(args, "lcsc_slot", None) is None else None
    service.lcsc_search_handler = _make_lcsc_search_ask(args)
    try:
        with busy(args, "Dosyalar indiriliyor…"):
            o2 = ops.add_to_symbols(cfg, syms, None, True, library or getattr(args, "library", None), lcsc=getattr(args, "lcsc", None),
                                    lcsc_slot=getattr(args, "lcsc_slot", None))
    finally:
        service.choose_handler = service.lcsc_slot_handler = service.lcsc_search_handler = None
    result(o2, args)


def _setup_bom(p, scan=False):
    p.add_argument("file", metavar="DOSYA")
    p.add_argument("--mpn-col", dest="column", default="", metavar="SÜTUN",
                   help="üretici numarası sütunu: harf (H) ya da başlık adı (MPN); boşsa başlıktan bulunur")
    p.add_argument("--no-header", action="store_true", help="BOM'da başlık satırı yok")
    p.add_argument("--first-row", type=int)
    _write_flags(p)
    if scan:
        p.add_argument("--digikey-column", default="", help="isteğe bağlı Digi-Key numarası sütunu")
        p.add_argument("--output", default="", metavar="DOSYA", help="sonuç dosyası (boşsa <ad>_stock.<uzantı>; özgün BOM değişmez)")
        p.add_argument("--distributor", choices=("all", "mouser", "digikey", "farnell", "lcsc", "tme"), default="all")
    else:
        p.add_argument("--number-column", default="", help="isteğe bağlı ikinci sütun (distribütör numarası)")
        p.add_argument("--sheet", default="", help="Excel sayfası adı")
        p.add_argument("--last-row", type=int)
        _lib_args(p)
        _fp_arg(p)
        p.add_argument("--library-name", metavar="AD", help="kütüphane adı (--project-dir ile)")
        p.add_argument("--on-duplicate", choices=("skip", "new_name", "overwrite"), default="skip")
        _model_flags(p, slot=False)


@command("create-from-bom", help="BOM dosyasındaki numaralardan toplu kütüphane oluştur", setup=_setup_bom)
def cmd_add_bom(args):
    args.yes = _writes(args)
    cfg = _cfg(args, True)
    args.column = service.resolve_bom_column(args.file, args.column, args.sheet)
    first, first_call, total, failures = args.first_row, True, {}, []
    last_out = {}
    while True:
        with busy(args, "BOM işleniyor…"):
            o = service.add_from_bom(cfg, args.file, args.column, args.number_column, args.library, args.sheet,
                                     not args.no_header, first, args.last_row, service.ADD_BOM_MAX_ROWS, args.on_duplicate,
                                     bool(args.model), args.yes, args.footprint_library, backup=first_call,
                                     project_dir=args.project_dir, library_name=args.library_name)
        if not args.yes:
            result(o, args)
            return 0
        for k, v in o["summary"].items():
            total[k] = total.get(k, 0) + v
        failures += o["failures"]
        if first_call:
            last_out = dict(o)
        first_call = False
        print(f"  ... {sum(total.values())} parça işlendi", file=sys.stderr)
        first = o.get("next_row")
        if not first:
            break
    last_out.update(summary=total, failures=failures[:20])
    last_out.pop("next", None)
    last_out.pop("next_row", None)
    result(last_out, args)
    return 1 if total.get("hata") else 0


@command("scan-bom", help="BOM'daki parçaların stok sütunlarını ayrı dosyaya yaz (özgün BOM değişmez)", setup=lambda p: _setup_bom(p, scan=True))
def cmd_scan_bom(args):
    args.yes = _writes(args)
    cfg = _cfg(args)
    if not args.digikey_column or args.column:
        args.column = service.resolve_bom_column(args.file, args.column)
    first, total, o = args.first_row, {}, {}
    while True:
        with busy(args, "BOM taranıyor…"):
            o = service.scan_bom(cfg, args.file, args.column, args.digikey_column, not args.no_header, first,
                                 service.BOM_MAX_ROWS, args.yes, args.output, args.distributor)
        if not args.yes:
            result(o, args)
            return 0
        for k in ("tarandı", "hepsinde_stokta", "hata", "atlanan", "dolduruldu", "uyuşmazlık"):
            total[k] = total.get(k, 0) + o.get(k, 0)
        print(f"  ... {total['tarandı']} satır tarandı", file=sys.stderr)
        first = o.get("next_row")
        if not first:
            break
    result(dict(o, **total), args)
    return 0


@command("add-distributors", help=argparse.SUPPRESS, hidden=True,
         setup=lambda p: (p.add_argument("symbol", metavar="ID|SEMBOL"), _lib_args(p, True)))
def cmd_add_distributors(args):
    cfg = _cfg(args, True)
    with busy(args, "Distribütörlerde aranıyor…"):
        o = ops.fill_distributors(cfg, args.symbol, args.library, dry_run=not _writes(args))
    result(o, args)
    return 0


def _dist_args(p):
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--distributor", choices=("mouser", "digikey", "farnell", "lcsc", "tme"))
    g.add_argument("--custom", metavar="AD", help="kendi dağıtıcın: arama yapılmaz, numara olduğu gibi yazılır")


def _setup_add_distributor(p):
    p.add_argument("symbol", metavar="ID|SEMBOL")
    p.add_argument("number", nargs="?", metavar="NUMARA",
                   help="distribütörde aranacak numara (boşsa: son seçilen parça, o da yoksa sembolün üretici numarası)")
    _dist_args(p)
    _lib_args(p, True)
    p.add_argument("--on-mismatch", choices=("skip", "add"),
                   help="üretici numarası sembolünkinden farklıysa: skip (ekleme) ya da add; verilmezse terminalde sorulur")
    p.add_argument("--model", action="store_true", help="sembol çizimi, footprint ve 3D de indir (LCSC ürünü kurallı temin edilir; varsayılan: indirme)")
    p.add_argument("--lcsc-slot", action=argparse.BooleanOptionalAction, default=None,
                   help="--model için bulunan LCSC verisi distribütör yuvasına da girsin mi (verilmezse terminalde sorulur, betikte girmez)")
    _rename_flag(p)
    p.add_argument("--overwrite", metavar="TÜR", default="",
                   help="diskte var olan dosyanın üstüne yaz: symbol, footprint, model (virgülle) ya da all; varsayılan: koru")
    _lcsc_flag(p)


@command("add-distributor", help=argparse.SUPPRESS, hidden=True,
         setup=_setup_add_distributor)
def cmd_add_distributor(args):
    write = _writes(args)
    cfg = _cfg(args, True)
    if args.custom:
        result(ops.add_custom_distributor(cfg, args.symbol, args.custom, args.number, args.library, dry_run=not write), args)
        return 0
    asking = write and args.on_mismatch is None and not args.json and menu.is_interactive()
    service.confirm_handler = _make_confirm(args) if asking else None
    service.choose_handler = _make_choose(args) if not args.json and menu.is_interactive() else None
    service.lcsc_slot_handler = (_make_slot_ask(args) if write and args.model and args.lcsc_slot is None and not args.json
                                 and menu.is_interactive() else None)
    service.rename_handler = (_make_rename_ask(args) if write and args.rename_symbol is None and not args.json
                              and menu.is_interactive() else None)
    bz = busy(args, "Yuva dolduruluyor" if write else "Önizleniyor…")
    try:
        with bz:
            o = ops.add_distributor(cfg, args.symbol, args.distributor, args.number, args.library, dry_run=not write,
                                    on_mismatch=args.on_mismatch or "skip", overwrite=args.overwrite,
                                    model=args.model, progress=bz.part, lcsc=args.lcsc, lcsc_slot=args.lcsc_slot,
                                    rename=args.rename_symbol)
    finally:
        service.confirm_handler = service.choose_handler = service.lcsc_slot_handler = service.rename_handler = None
    result(o, args)
    return 0


def _setup_fetch(p):
    p.add_argument("symbol", metavar="ID|SEMBOL")
    p.add_argument("files", nargs="*", metavar="DOSYA",
                   help="26 sembol çizimi, 27 footprint, 28 3D model (ad da olur: drawing, footprint, model); boşsa eksik olanların hepsi")
    _lib_args(p, True)
    p.add_argument("--overwrite", metavar="TÜR", default="",
                   help="diskte var olan dosyanın üstüne yaz: symbol, footprint, model (virgülle) ya da all; varsayılan: koru")
    p.add_argument("--lcsc", metavar="KOD", help="sembolde LCSC numarası yoksa ya da başkası istenirse kullanılacak LCSC kodu (örn. C25804)")
    p.add_argument("--lcsc-slot", action=argparse.BooleanOptionalAction, default=None,
                   help="LCSC yuvası boşsa bulunan LCSC verisi yuvaya da girsin mi (verilmezse terminalde sorulur, betikte girmez)")


@command("fetch", help=argparse.SUPPRESS, hidden=True,          # gizli: add_model ile aynı iş; betikler ve MCP (fetch_files) kullanır
         setup=_setup_fetch)
def cmd_fetch(args):
    write = _writes(args)
    cfg = _cfg(args, True)
    interactive = not args.json and menu.is_interactive()
    service.choose_handler = _make_choose(args) if interactive else None
    service.lcsc_slot_handler = _make_slot_ask(args) if write and interactive and args.lcsc_slot is None else None
    service.lcsc_search_handler = _make_lcsc_search_ask(args) if write and interactive else None
    try:
        with busy(args, "Dosyalar indiriliyor…" if write else "Plan hazırlanıyor…"):
            o = ops.fetch_files(cfg, args.symbol, args.files, args.library, dry_run=not write, overwrite=args.overwrite, lcsc=args.lcsc,
                                lcsc_slot=args.lcsc_slot)
    finally:
        service.choose_handler = service.lcsc_slot_handler = service.lcsc_search_handler = None
    result(o, args)
    return 0


@command("remove-distributor", help=argparse.SUPPRESS, hidden=True,
         setup=lambda p: (p.add_argument("symbol", metavar="ID|SEMBOL"),
                          _dist_args(p),
                          _lib_args(p, True)))
def cmd_remove_distributor(args):
    result(ops.remove_distributor(_cfg(args, True), args.symbol, args.custom or args.distributor, args.library,
                                  dry_run=not _writes(args)), args)
    return 0


@command("find", help=argparse.SUPPRESS, hidden=True, setup=lambda p: (p.add_argument("text", metavar="METIN"), _lib_args(p), p.add_argument("--limit", type=int, default=20)))
def cmd_find(args):
    result(ops.find_in_library(_cfg(args, True), args.text, args.library, args.limit), args)
    return 0


def _is_symbol(cfg, library, ref):
    """ref kütüphanede bir sembol mü (ID, ad ya da numara)?"""
    try:
        service.read_symbol(cfg, ops.resolve_ref(cfg, library, ref), library)
        return True
    except service.ServiceError:
        return False


def _need_selected(cfg, library):
    sel = ops.selected_ref(cfg, library)
    if not sel:
        raise CliError("Bileşen verilmedi ve seçili bileşen yok: ID yaz ya da önce select ID.")
    return sel


def _set_flags(p):
    g = p.add_mutually_exclusive_group()
    g.add_argument("--hide", dest="visible", action="store_false", default=None, help="alan metnini gizle (özel alanlar için önerilir)")
    g.add_argument("--show", dest="visible", action="store_true", help="alan metnini göster")


@command("set", help="alanı güncelle ya da yeni özel alan oluştur (ID yoksa seçili bileşen)",
         setup=lambda p: (p.add_argument("items", nargs="+", metavar="[ID|SEMBOL] ALAN DEĞER"), _set_flags(p), _lib_args(p, True)))
def cmd_set_field(args):
    cfg = _cfg(args, True)
    if len(args.items) == 3:
        symbol, field, value = args.items
    elif len(args.items) == 2:
        symbol, (field, value) = _need_selected(cfg, args.library), args.items
    else:
        raise CliError("Kullanım: set [ID|SEMBOL] ALAN DEĞER [--hide|--show]")
    result(ops.update_symbol_field(cfg, symbol, field, value, args.library, dry_run=not _writes(args),
                                   visible=args.visible), args)
    return 0


def _ask_yes(args, text):
    q = text + " " + localize("(e = evet, Enter = hayır): ", _lang(args))
    try:
        return _input(q).strip().lower() in ("e", "evet", "y", "yes", "j", "ja")
    except EOFError:
        return False


def _remove_each(cfg, args):
    """remove --all: bileşenleri sırayla, her biri için onay sorarak siler."""
    lang, done = _lang(args), 0
    total = len(args.symbols)
    for k, name in enumerate(args.symbols, 1):
        info = [f"[!!] ({k}/{total}) " + localize("Silinecek:", lang) + f" {name}",
                "     " + localize("Footprint ve 3D dosyaları silinmez; önce yedek alınır.", lang)]
        try:
            a = _input(localize("Silinsin mi? e = evet, Enter = atla, i = dur: ", lang), info).strip().lower()
        except EOFError:
            a = "i"
        if a in ("i", "iptal", "q"):
            break
        if a in ("e", "evet", "y", "yes", "j", "ja"):
            ops.remove_symbol(cfg, [name], args.library)
            done += 1
    say(f"[+] {done}/{total} " + localize("bileşen silindi.", lang), args)
    return 0


@command("remove", help="bileşeni onayla sil ya da bileşenin özel alanını sil (zorunlu KiCad alanları korunur)",
         setup=lambda p: (p.add_argument("symbols", nargs="*", metavar="ID|SEMBOL [ALAN]"),
                          p.add_argument("--all", action="store_true", help="kütüphanedeki TÜM bileşenleri sil (onay ister)"),
                          p.add_argument("--dry-run", action="store_true", help="yazmadan yalnız önizle"),
                          p.add_argument("--yes", action="store_true", help="onay sorma"), _lib_args(p)))
def cmd_remove(args):
    cfg = _cfg(args, True)
    write = _writes(args)
    if args.all:
        if args.symbols:
            raise CliError("--all ile ID ya da ad verilmez.")
        args.symbols = list(state.ordered_names(service.resolve_library(cfg, args.library)))
        if not args.symbols:
            say("Kütüphane boş: silinecek bileşen yok.", args)
            return 0
    elif not args.symbols:
        raise CliError("Kullanım: remove ID|SEMBOL [ALAN]  ya da  remove --all")
    if len(args.symbols) == 2 and not args.all and _is_symbol(cfg, args.library, args.symbols[0]) and not _is_symbol(cfg, args.library, args.symbols[1]):
        result(ops.remove_field(cfg, args.symbols[0], args.symbols[1], args.library, dry_run=not write), args)
        return 0
    if write and not args.yes:
        if args.json or not menu.is_interactive():
            raise CliError("Silme onay ister: terminalde sorulur; betikte --yes ver (önizleme: --dry-run).")
        if args.all:
            return _remove_each(cfg, args)
        preview = ops.remove_symbol(cfg, args.symbols, args.library, dry_run=True)
        names = ", ".join(r["symbol"] for r in preview["results"])
        if args.all:
            names = localize("TÜM bileşenler", _lang(args)) + f" ({len(preview['results'])}): {names}"
        box(["[!!] " + localize("Silinecek:", _lang(args)) + f" {names}",
             "     " + localize("Footprint ve 3D dosyaları silinmez; önce yedek alınır.", _lang(args))], args)
        if not _ask_yes(args, localize("Silinsin mi?", _lang(args))):
            say("Vazgeçildi.", args)
            return 0
    result(ops.remove_symbol(cfg, args.symbols, args.library, dry_run=not write), args)
    return 0


@command("list", help="etkin kütüphanedeki bileşenleri listele: ID, sembol, MPN, dolu distribütör yuvaları",
         setup=lambda p: (p.add_argument("--filter", default="", metavar="SÖZCÜK", help="ad, MPN ya da alanlarda geçen sözcük"),
                          p.add_argument("--limit", type=int, default=None, help=f"sayfa boyu (varsayılan {ops.LIST_PAGE}, en çok {ops.LIST_PAGE_MAX})"),
                          p.add_argument("--offset", type=int, default=None, help="kaçıncı parçadan başlansın"),
                          p.add_argument("--page", choices=("first", "next", "previous"), help="son sayfanın yerinden ilerle"),
                          _lib_args(p)))
def cmd_list_parts(args):
    cfg, lang = _cfg(args, True), _lang(args)
    o = ops.list_parts(cfg, args.library, args.filter or None, args.limit, args.offset, args.page)
    while True:
        result(o, args)
        if not (o.get("has_next") or o.get("has_previous")):
            return 0
        if args.json or not menu.is_interactive():                      # etkileşim yok: yalnız devam notu
            if not args.json:
                say(localize(f"{o['offset'] + 1}-{o['offset'] + o['count']} / {o['total']} gösterildi; devamı için: list --page next (ya da --offset N)", lang), args)
            return 0
        question = localize("Sayfa: s = sonraki, ö = önceki, Enter = çık: ", lang)
        try:
            a = _input(question).strip().lower()
        except EOFError:
            return 0
        if a in ("s", "n", "w", "sonraki", "next", "weiter") and o["has_next"]:
            page = "next"
        elif a in ("ö", "o", "p", "z", "önceki", "previous", "zurück") and o["has_previous"]:
            page = "previous"
        else:
            return 0
        o = ops.list_parts(cfg, args.library, args.filter or None, args.limit, None, page)


@command("get", help="bileşenin tüm alanlarını ya da tek alanını göster (ID yoksa seçili bileşen)",
         setup=lambda p: (p.add_argument("symbol", nargs="?", metavar="ID|SEMBOL"), p.add_argument("field", nargs="?", metavar="ALAN|NO"),
                          p.add_argument("--info", action="store_true", help="kayıtlı stok/teknik bilgi metni ve resim dosyası"),
                          _lib_args(p)))
def cmd_get_field(args):
    cfg = _cfg(args, True)
    symbol, field = args.symbol, args.field
    if symbol is None:
        symbol = _need_selected(cfg, args.library)
    elif field is None and ops.selected_ref(cfg, args.library) and not _is_symbol(cfg, args.library, symbol):
        symbol, field = ops.selected_ref(cfg, args.library), symbol            # get ALAN: seçili bileşenin alanı
    o = ops.get_field(cfg, symbol, field, args.library, info=args.info)
    if args.info and not args.json:
        print(f"{o['symbol']}\n\n{o['info']}\n" + (f"\nResim: {o['image_file']}" if o["image_file"] else ""))
        return 0
    result(o, args)
    return 0


# ---------------------------------------------------------------------------
# Oturum ve kütüphane seçimi (Excel komut seti)
# ---------------------------------------------------------------------------
@command("init", help="boş bileşen aç (distribütöre sorulmaz); ID verilmezse ilk boş ID",
         setup=lambda p: (p.add_argument("id", nargs="?", metavar="ID"), p.add_argument("--name", metavar="AD", help="sembol adı (boşsa Yeni_Bilesen_ID)"),
                          _lib_args(p, True)))
def cmd_init(args):
    result(ops.init_component(_cfg(args, True), args.id, args.library, dry_run=not _writes(args), name=args.name), args)
    return 0


@command("status", help="etkin kütüphane, bellekteki arama, seçili bileşen ve distribütör durumu")
def cmd_status(args):
    result(ops.status(None), args)
    return 0


@command("clear-stage", help="bellekteki aramayı ve seçili bileşeni temizle (dosyalara dokunmaz)")
def cmd_clear_stage(args):
    result(ops.clear_stage(None), args)
    return 0


@command("select", help="kütüphaneden bir bileşeni seç: sonraki add --distributor/--model, get, set ID'siz çalışır",
         setup=lambda p: (p.add_argument("symbol", nargs="?", metavar="ID|SEMBOL"), _lib_args(p)))
def cmd_select(args):
    result(ops.select_symbol(_cfg(args, True), args.symbol, args.library), args)
    return 0


@command("list-distributors", help="distribütörleri ve API anahtar durumlarını listele (anahtar gösterilmez)")
def cmd_list_distributors(args):
    result(ops.list_distributors(None), args)
    return 0


def _ask_path(args, mode):
    if args.json or not menu.is_interactive():
        return None
    try:
        p = _input(mode.upper() + " " + localize("kütüphane klasörü", _lang(args)) + ": ").strip().strip('"')
    except EOFError:
        return None
    return p or None


@command("select-active-lib", help=argparse.SUPPRESS, hidden=True,      # gizli: libraries menüsünde e = etkin yap; betikler kullanır
         setup=lambda p: (p.add_argument("mode", nargs="?", choices=("local", "default"))))
def cmd_select_active_lib(args):
    mode = args.mode
    if not mode and not args.json and menu.is_interactive():
        cur = ops.select_active_library(None)
        rows = [f"LOCAL    {cur.get('local_library_path') or '(' + localize('tanımsız', _lang(args)) + ')'}",
                f"DEFAULT  {cur.get('default_library_path') or '(' + localize('tanımsız', _lang(args)) + ')'}"]
        i = menu.select(rows, title=localize("Etkin kütüphane", _lang(args)) + f": {cur['library_mode']}",
                        footer=localize("Yukarı/Aşağı ok: gez   Enter: seç   Esc: çık", _lang(args)),
                        start=0 if cur["library_mode"] == "LOCAL" else 1)
        if i is None:
            say("Vazgeçildi.", args)
            return 0
        mode = ("local", "default")[i]
    if not mode:
        result(ops.select_active_library(None), args)
        return 0
    try:
        o = ops.select_active_library(None, mode)
    except service.ServiceError:
        path = _ask_path(args, mode)                       # yol tanımsız: terminalde sorulur
        if not path:
            raise
        o = ops.select_active_library(None, mode, path, _ask_name(args, path) or None)
    result(o, args)
    return 0


_LIB_SETUP = lambda p: p.add_argument("which", nargs="?", default=None, type=str.lower, choices=("local", "default", "all"))


@command("get-lib-path", help=argparse.SUPPRESS, hidden=True, setup=_LIB_SETUP)      # eski adı; libraries ile aynı
@command("libraries", help="kütüphaneler: LOCAL/DEFAULT yolu; menüden etkin yap, yolu değiştir, klasörü aç", setup=_LIB_SETUP)
def cmd_get_lib_path(args):
    """Terminalde KOMUT tek başına: LOCAL / DEFAULT ok tuşlu menüden seçilir, seçilenin yolu gösterilir.
    Her satırda hangisinin etkin (yazmaların gittiği) kütüphane olduğu yazar."""
    which = args.which
    o = ops.get_library_path(None, "all")
    if args.json:
        result(ops.get_library_path(None, which or "all"), args)
        return 0
    lang = _lang(args)
    active = str(o.get("library_mode") or "").upper()
    tag = lambda m: "  " + localize("(etkin)", lang) if m == active else ""
    path = lambda m: o.get(m.lower()) or localize("(tanımlı değil)", lang)
    if which is None and menu.is_interactive():
        rows = [f"{m:<8} {path(m)}{tag(m)}" for m in ("LOCAL", "DEFAULT")]
        k = menu.select(rows, title=localize("Hangi kütüphane yolu?", lang), start=0 if active == "LOCAL" else 1)
        if k is None:
            return 0
        return _lib_path_actions(args, ("LOCAL", "DEFAULT")[k], o)
    modes = ("LOCAL", "DEFAULT") if which in (None, "all") else (which.upper(),)
    lines = []
    for m in modes:
        lines.append(("[+] " if m == active else "[?] ") + f"{m}{tag(m).rstrip().replace('  ', ' ')}: {path(m)}")
    if len(modes) == 1 and not o.get(modes[0].lower()):
        lines.append("-> " + localize("Tanımlamak için:", lang) + f" libraries > {modes[0]} > d")
    if active not in modes:
        lines.append("-> " + localize("Etkin kütüphane:", lang) + f" {active}  (" + localize("değiştirmek için:", lang) + " libraries > e)")
    box(lines, args)
    return 0


def _open_folder(path):
    import subprocess
    if os.name == "nt":
        os.startfile(path)
    else:
        subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", path])


def _lib_path_actions(args, mode, o):
    """get-lib-path menüsünde seçilen kütüphane için iş: etkin yap, yolu değiştir, klasörü aç (Enter = kapat)."""
    lang = _lang(args)
    path, active = o.get(mode.lower()), str(o.get("library_mode") or "").upper() == mode
    info = [("[+] " if active else "[?] ") + mode + ("  " + localize("(etkin)", lang) if active else "") + ": "
            + (path or localize("(tanımlı değil)", lang))]
    opts = []
    if path and not active:
        opts.append(localize("e = etkin yap", lang))
    opts.append(localize("d = yolu değiştir", lang) if path else localize("d = yol tanımla", lang))
    if path:
        opts.append(localize("k = klasörü aç", lang))
    opts.append(localize("Enter = kapat", lang))
    a = _input("   ".join(opts) + ": ", info).strip().lower()
    if a == "e" and path and not active:
        ops.select_active_library(None, mode.lower())
        say("[+] " + localize("Etkin kütüphane:", lang) + f" {mode} ({path})", args)
    elif a == "d":
        new = _input(localize("Yeni klasör (Enter = vazgeç)", lang) + ": ").strip().strip('"')
        if not new:
            say("Vazgeçildi.", args)
            return 0
        result(ops.set_library_path(None, mode.lower(), new, overwrite=True), args)
    elif a == "k" and path:
        _open_folder(path)
        say("[+] " + localize("Klasör açıldı:", lang) + f" {path}", args)
    return 0


@command("set-lib-path", help=argparse.SUPPRESS, hidden=True,      # gizli: libraries menüsünde d = yolu değiştir; betikler kullanır
         setup=lambda p: (p.add_argument("which", choices=("local", "default")), p.add_argument("folder", metavar="KLASÖR"),
                          p.add_argument("--name", metavar="AD", help="kütüphane adı (boşsa klasör adı)"),
                          p.add_argument("--overwrite", action="store_true", help="tanımlı yolu değiştir")))
def cmd_set_lib_path(args):
    overwrite = args.overwrite
    if not overwrite and not args.json and menu.is_interactive():
        cur = ops.get_library_path(None, args.which).get(args.which)
        if cur and not state._same_folder(cur, args.folder):
            if not _ask_yes(args, args.which.upper() + " " + localize("yolu zaten tanımlı", _lang(args)) + f" ({cur}). "
                            + localize("Değiştirilsin mi?", _lang(args))):
                say("Vazgeçildi.", args)
                return 0
            overwrite = True
    result(ops.set_library_path(None, args.which, args.folder, args.name or None, overwrite), args)
    return 0


@command("configure", help="API anahtarlarını ve ayarları terminalde düzenle: ok tuşlarıyla seç, Enter ile gir (XXXXX = eksik)")
def cmd_configure(args):
    """Ayarlar terminalde, ok tuşlu menüden düzenlenir (dışarıdan düzenleyici açılmaz; Windows ve Linux'ta aynı). Enter ile seçilen ayarın
    değeri girilir; API anahtarları gizli yazılır ve hiçbir yerde gösterilmez. Son satır: Kaydet ve çık. Esc: kaydetmeden çık."""
    lang = _lang(args)
    st = ops.configure_distributors(None)
    if args.json or not menu.is_interactive():
        result(st, args)
        return 0
    fields, changes, pos = st["fields"], {}, 0
    shown_key = {"name_source": "Symbol Name Source"}                           # menüde görünen ad (ayar anahtarı değişmez)
    width = max(len(shown_key.get(f["key"], f["key"])) for f in fields) + 2
    footer = localize("Yukarı/Aşağı ok: gez   Enter: değiştir   Esc: kaydetmeden çık", lang)
    while True:
        rows = []
        for f in fields:
            if f["key"] in changes:
                shown = "(" + localize("değişti", lang) + ")" if f["secret"] else (
                    ", ".join(changes[f["key"]]) if isinstance(changes[f["key"]], list) else str(changes[f["key"]]))
            else:
                shown = f["value"]
            rows.append(f"{shown_key.get(f['key'], f['key']):{width}}{shown}")
        rows.append(localize("Kaydet ve çık", lang) + (f"  ({len(changes)} " + localize("değişiklik", lang) + ")" if changes else ""))
        i = menu.select(rows, title=localize("Ayarlar", lang) + f": {st['settings_file']}", footer=footer, start=pos)
        if i is None:                                          # Esc
            if changes and not _ask_yes(args, localize("Değişiklikler kaydedilmeden çıkılsın mı?", lang)):
                continue
            say("Kaydedilmedi." if changes else "Değişiklik yok.", args)
            return 0
        if i == len(fields):                                   # Kaydet ve çık
            try:
                o = ops.configure_save(None, changes)
            except service.ServiceError as e:
                box(["[x] " + localize(str(e), lang)], args)
                pos = i
                continue
            result(o, args)
            return 0
        f, pos = fields[i], i
        q = f"{localize(f['label'], lang)} [{f['value']}] (" + localize("Enter = değiştirme", lang) + "): "
        while True:
            try:
                raw = getpass.getpass(q) if f["secret"] else _input(q)
            except EOFError:
                raw = ""
            if not raw.strip():
                break
            try:
                changes[f["key"]] = ops.configure_check(f["key"], raw)
                break
            except service.ServiceError as e:
                box(["[x] " + localize(str(e), lang)], args)


@command("validate-lib", help="etkin .kicad_sym dosyasının sözdizimini, tekrarlanan sembolleri ve zorunlu alanları denetle",
         setup=lambda p: _lib_args(p))
def cmd_validate_lib(args):
    o = ops.validate_library(_cfg(args, True), args.library)
    result(o, args)
    return 0 if o["ok"] else 1


def _ask_name(args, folder):
    """Kütüphane adı: --name verilmişse o; terminalde soruluyor (Enter = klasör adı); betikte klasör adı."""
    name = service.clean_library_name(getattr(args, "name", None))
    if name:
        return name
    default = Path(str(folder).rstrip("\\/")).name
    found = list(service.library_names(Path(folder).expanduser()))
    if len(found) == 1:
        default = found[0]                              # var olan kütüphane algılanır
    if not getattr(args, "json", False) and menu.is_interactive():
        q = localize("Kütüphane adı (Enter: bulunan kütüphane)" if found else "Kütüphane adı (Enter: klasör adı kullanılır)", _lang(args))
        name = service.clean_library_name(_input(f"{q} [{default}]: "))
    return name or ""






FOLDER_NOTE = "Sembol kütüphanesi, footprint ve 3D bu klasörün altında tutulur."






@command("set-default-library-path", help=argparse.SUPPRESS, hidden=True,
         setup=lambda p: (p.add_argument("folder", metavar="KLASÖR"), p.add_argument("--name", metavar="AD", help="kütüphane adı (boşsa sorulur)")))
def cmd_set_default_library_path(args):
    result(ops.set_default_library_path(None, args.folder, _ask_name(args, args.folder) or None), args)
    return 0


@command("get-default-library-path", help=argparse.SUPPRESS, hidden=True)
def cmd_get_default_library_path(args):
    result(ops.get_default_library_path(None), args)
    return 0


@command("set-local-library-path", help=argparse.SUPPRESS, hidden=True,
         setup=lambda p: (p.add_argument("folder", metavar="KLASÖR"), p.add_argument("--name", metavar="AD", help="kütüphane adı (boşsa sorulur)")))
def cmd_set_local_library_path(args):
    result(ops.set_local_library_path(None, args.folder, _ask_name(args, args.folder) or None), args)
    return 0


@command("get-local-library-path", help=argparse.SUPPRESS, hidden=True)
def cmd_get_local_library_path(args):
    result(ops.get_local_library_path(None), args)
    return 0


@command("remove-local-library-path", help=argparse.SUPPRESS, hidden=True)
def cmd_remove_local_library_path(args):
    result(ops.remove_local_library_path(None), args)
    return 0


def _use_rows(o, lang):
    kinds = {"yerel": ("yerel", "local", "lokal"), "varsayılan": ("varsayılan", "default", "Standard")}
    i = {"tr": 0, "en": 1, "de": 2}.get(lang, 0)
    rows = []
    for r in o["choices"]:
        mark = "*" if r["active"] else " "
        miss = "" if r["exists"] else "  (" + localize("klasör yok", lang) + ")"
        rows.append(f"{mark} {r['no']}. {r['name']}  [{kinds.get(r['kind'], (r['kind'],) * 3)[i]}]  {r['folder']}{miss}")
    return rows


@command("use", help=argparse.SUPPRESS, hidden=True,
         setup=lambda p: (p.add_argument("choice", nargs="?", metavar="NO|default|KLASÖR"),
                          p.add_argument("--name", metavar="AD", help="yeni klasör için kütüphane adı")))
def cmd_use(args):
    lang = _lang(args)
    choice = args.choice
    if not choice and not args.json and menu.is_interactive():
        o = ops.use_library(None)
        if o["choices"]:
            cur = o.get("active") or {}
            title = localize("Hangi kütüphane kullanılsın?", lang) + (f"  ({localize('etkin', lang)}: {cur['name']})" if cur else "")
            rows = _use_rows(o, lang)
            start = next((k for k, r in enumerate(o["choices"]) if r["active"]), 0)
            i = menu.select(rows, title=title, footer=localize("Yukarı/Aşağı ok: gez   Enter: seç   Esc: çık", lang), start=start)
            if i is None:
                say("Vazgeçildi.", args)
                return 0
            choice = str(o["choices"][i]["no"])
    result(ops.use_library(None, choice, _ask_name(args, choice) if choice and not str(choice).isdigit()
                           and str(choice).lower() not in ("default", "varsayılan", "varsayilan", "list", "liste") else None), args)
    return 0


@command("lib-names", help=argparse.SUPPRESS, hidden=True)      # eski adı: libraries (ad yeni komuta geçti)
def cmd_lib_names(args):
    result(service.list_libraries(_cfg(args)), args)
    return 0


@command("footprints", help=argparse.SUPPRESS, hidden=True,
         setup=lambda p: (_fp_arg(p), p.add_argument("--query", default=""), p.add_argument("--limit", type=int, default=50),
                          p.add_argument("--symbol", metavar="ID|SEMBOL", help="bu sembolün footprint'ini ve 3D modelini göster (dosya var mı, yol)"),
                          _lib_args(p)))
def cmd_footprints(args):
    result(ops.list_footprints(_cfg(args), args.footprint_library, args.query, args.limit, args.symbol, args.library), args)
    return 0


@command("verify", help=argparse.SUPPRESS, hidden=True,
         setup=lambda p: (p.add_argument("symbol", metavar="ID|SEMBOL"), _lib_args(p)))
def cmd_verify(args):
    result(ops.verify_symbol(_cfg(args, True), args.symbol, args.library), args)
    return 0


# ---------------------------------------------------------------------------
# restore, shortcut, check-update
# ---------------------------------------------------------------------------




@command("restore", help=argparse.SUPPRESS, hidden=True,
         setup=lambda p: (p.add_argument("library", nargs="?", metavar="KÜTÜPHANE"), p.add_argument("--list", action="store_true"),
                          p.add_argument("--backup", metavar="DOSYA"),
                          p.add_argument("--project-dir", help="bir proje klasörünün kütüphanesi (örn. Desktop/Projem); etkin kütüphane değişmez"), _write_flags(p)))
def cmd_restore(args):
    result(ops.restore_library(_cfg(args, True), args.library, args.backup, args.list, dry_run=not _writes(args)), args)
    return 0






@command("shortcut", help=argparse.SUPPRESS, hidden=True,
         setup=lambda p: (p.add_argument("--name", default="ki-supply"), p.add_argument("--args", default="", dest="shortcut_args",
                          help='arayüz argümanları, örn. "--lang en"'), p.add_argument("--cli", action="store_true",
                          help="ki-supply-cli için kısayol"), p.add_argument("--print", action="store_true", dest="dry",
                          help="oluşturmadan ne yapacağını göster")))
def cmd_shortcut(args):
    result(ops.create_shortcut(None, args.name, args.shortcut_args, args.cli, args.dry), args)
    return 0






@command("check-update", help=argparse.SUPPRESS, hidden=True)
def cmd_check_update(args):
    result(ops.check_update(None), args)
    return 0


@command("i18n-check", help=argparse.SUPPRESS, hidden=True)
def cmd_i18n_check(args):
    o = ops.i18n_check(None)
    gaps, problems = o["gaps"], o["table"]
    if args.json:
        out(o, args)
    else:
        lines = [f"Çeviri tablosu: {problems['rows']} satır; çelişkili tekrar {len(problems['conflicts'])}, boş {len(problems['empty'])}, "
                 f"{{}} uyuşmayan {len(problems['placeholders'])}",
                 ("[!] " if gaps else "[+] ") + f"Çevirisi eksik metin: {len(gaps)}"]
        lines += [f"  {g['file']}:{g['line']}  {g['text']!r}  eksik: {', '.join(g['missing'])}" for g in gaps]
        if gaps:
            lines.append("Eksikleri ki_supply/messages_ui.py içine (Türkçe, English, Deutsch) olarak ekleyin.")
        box(lines, args)
    return 0 if o["ok"] else 1


def build_parser():
    p = argparse.ArgumentParser(prog="ki-supply-cli", add_help=False)
    p.add_argument("-h", "--help", action="store_true")
    p.add_argument("--version", action="store_true")
    sub = p.add_subparsers(dest="cmd")
    h = common(sub.add_parser("help", add_help=True))
    h.add_argument("topic", nargs="?")
    h.set_defaults(func=cmd_help)
    c = common(sub.add_parser("config", add_help=True))
    c.add_argument("action", choices=("path", "show", "get", "set", "unset"))
    c.add_argument("key", nargs="?")
    c.add_argument("value", nargs="?")
    c.set_defaults(func=cmd_config)
    d = common(sub.add_parser("doctor", add_help=True, help="kurulumu denetle"))
    d.add_argument("--online", action="store_true", help="distribütör ve PyPI erişimini de dene")
    d.set_defaults(func=cmd_doctor)
    for name, (fn, kw) in COMMANDS.items():
        sp = common(sub.add_parser(name, add_help=True, help=kw.get("help")))
        kw.get("setup", lambda s: None)(sp)
        sp.set_defaults(func=fn)
    return p


COMMAND_ALIASES = {}        # eski komut adları korunmaz (Adem kararı, 01.12.2026)


def resolve_alias(argv):
    """İlk konumsal bağımsız değişken eski bir komut adıysa yenisiyle değiştirir (read -> get)."""
    out, done = [], False
    skip = 0
    for a in argv:
        if skip:
            skip -= 1
            out.append(a)
            continue
        if a in ("--lang", "--config-dir"):
            skip = 1
        elif not done and not a.startswith("-"):
            a, done = COMMAND_ALIASES.get(a, a), True
        out.append(a)
    return out


def hoist_globals(argv):
    """--json, --lang X, --config-dir X her yerde verilebilsin: komutun sonuna taşınır."""
    rest, glob, i = [], [], 0
    while i < len(argv):
        a = argv[i]
        if a in ("--json", "--debug"):
            glob.append(a)
        elif a in ("--lang", "--config-dir") and i + 1 < len(argv):
            glob += [a, argv[i + 1]]
            i += 1
        elif a.startswith(("--lang=", "--config-dir=")):
            glob.append(a)
        else:
            rest.append(a)
        i += 1
    return rest + glob


def main(argv=None):
    from .emit import safe_streams
    safe_streams()
    argv = resolve_alias(hoist_globals(sys.argv[1:] if argv is None else list(argv)))
    try:
        return _main(argv)
    except BrokenPipeError:                     # ... | head gibi kullanımda sessizce çık
        try:
            sys.stdout = None
        except Exception:  # noqa
            pass
        return 0


def _main(argv):
    early = _early_help(argv)
    if early:
        return cmd_help(argparse.Namespace(topic=None, lang=early[1] if early[1] in LANGS else None, json=False))
    parser = build_parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as e:
        return 2 if e.code else 0
    if args.version:
        print(f"ki-supply-cli {__version__}")
        return 0
    if args.help or not args.cmd:
        args.topic, args.lang, args.json = None, None, False
        return cmd_help(args)
    if getattr(args, "debug", False):
        os.environ["KI_SUPPLY_DEBUG"] = "1"
    try:
        return args.func(args)
    except (CliError, service.ServiceError) as e:
        msg = f"ki-supply-cli: {localize(str(e), _lang(args))}"
        msg = re.sub(r"(?<!/ )\blcsc=(KOD|CODE)", r"--lcsc \1", msg).replace("skip=lcsc", "--skip lcsc")           # ortak ileti MCP yazımıyla gelir; terminalde bayrak
        if use_color() and use_frame() and not getattr(args, "json", False):          # terminalde hata: [x] kırmızı, beyaz çerçevede
            import textwrap
            w = render.term_width() - 8
            body = "\n".join(textwrap.fill(ln, width=w, subsequent_indent="    ") for ln in ("[x] " + msg).split("\n"))
            msg = render.frame(render.colorize(body), True, _can_encode("┌─│"))
        print(msg, file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("ki-supply-cli: iptal edildi.", file=sys.stderr)
        return 130


if __name__ == "__main__":
    sys.exit(main())
