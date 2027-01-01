# -*- coding: utf-8 -*-
"""ki-supply çekirdeği: distribütör araması, alan üretimi, KiCad kütüphane yazımı. Arayüz kodu içermez."""

import functools
import contextlib
import csv
import io
import json
import logging
import math
import os
import queue
import re
import shutil
import zipfile
import sys
import tempfile
import threading
import time
import uuid
import traceback
import webbrowser
from pathlib import Path
from urllib.parse import quote

import platformdirs
import requests

from . import pool, winstore

# ---------------------------------------------------------------------------
# Yollar ve ayar dosyası (Windows: AppData, Linux: ~/.config). Taşınabilir mod:
# programın yanında settings.json (ya da eski ayar.json) varsa o kullanılır. KI_SUPPLY_CONFIG_DIR ile değiştirilebilir.
# ---------------------------------------------------------------------------
APP_NAME = "ki-supply"
CONFIG_NAME = "settings.json"
OLD_CONFIG_NAME = "ayar.json"              # 1.3.0 ve öncesi
LEGACY_CONFIG_NAME = "kicad_parca_ekleyici_ayar.json"


def program_dir():
    """Programın yanındaki klasör (hazır dosyada exe'nin, aksi hâlde çalıştırılan betiğin klasörü)."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    try:
        return Path(sys.argv[0]).resolve().parent
    except (OSError, IndexError):
        return Path.cwd()


def config_dir():
    env = os.environ.get("KI_SUPPLY_CONFIG_DIR")
    if env:
        return Path(env)
    if (program_dir() / CONFIG_NAME).is_file() or (program_dir() / OLD_CONFIG_NAME).is_file():
        return program_dir()
    return Path(platformdirs.user_config_dir(APP_NAME, appauthor=False))


APP_DIR = str(config_dir())
CONFIG_PATH = os.path.join(APP_DIR, CONFIG_NAME)
# Ek Python paketleri (yalnız .pyw olarak çalıştırmada eksik paket kurulumu için)
PKG_DIR = os.path.join(APP_DIR, "python_paketleri")
LOG_PATH = os.path.join(APP_DIR, "hata.log")


TEMPLATE_LIB = r'''
(kicad_symbol_lib
    (version 20251024)
    (generator "kicad_symbol_editor")
    (generator_version "10.0")
    (symbol "RES THICK  0 OHM JUMPER 1/8W 0805"
        (pin_numbers (hide yes))
        (pin_names (offset 0))
        (exclude_from_sim no)
        (in_bom yes)
        (on_board yes)
        (in_pos_files yes)
        (duplicate_pin_numbers_are_jumpers no)
        (property "Reference" "R" (at -12.954 -7.874 0) (show_name no) (do_not_autoplace no)
            (effects (font (size 1.27 1.27))))
        (property "Value" "0 OHM Jumper" (at 1.27 -10.414 0) (show_name no) (do_not_autoplace no)
            (effects (font (size 1.27 1.27))))
        (property "Footprint" "udmu:R_0805_2012Metric" (at 3.81 -7.62 0) (show_name no) (do_not_autoplace no) (hide yes)
            (effects (font (size 1.27 1.27))))
        (property "Datasheet" "https://www.vishay.com/doc?20037" (at 3.048 -14.986 0) (show_name no) (do_not_autoplace no) (hide yes)
            (effects (font (size 1.27 1.27))))
        (property "Description" "Resistor" (at 0 0 0) (show_name no) (do_not_autoplace no) (hide yes)
            (effects (font (size 1.27 1.27))))
        (property "Distributor" "Mouser" (at 0.508 -19.558 0) (show_name no) (do_not_autoplace no) (hide yes)
            (effects (font (size 1.27 1.27))))
        (property "Distributor Number" "71-RCA08050000ZSEA" (at 1.778 -17.526 0) (show_name no) (do_not_autoplace no) (hide yes)
            (effects (font (size 1.27 1.27))))
        (property "Manufacturer Product Number" "RCA08050000ZSEA" (at 1.778 -12.954 0) (show_name no) (do_not_autoplace no) (hide yes)
            (effects (font (size 1.27 1.27))))
        (property "Distributor 2" "Digikey" (at 0 0 0) (show_name no) (do_not_autoplace no) (hide yes)
            (effects (font (size 1.27 1.27))))
        (property "Distributor Number 2" "" (at 0 0 0) (show_name no) (do_not_autoplace no) (hide yes)
            (effects (font (size 1.27 1.27))))
        (property "Manufacturer Product Number 2" "" (at 0 0 0) (show_name no) (do_not_autoplace no) (hide yes)
            (effects (font (size 1.27 1.27))))
        (property "Distributor 3" "LCSC" (at 0 0 0) (show_name no) (do_not_autoplace no) (hide yes)
            (effects (font (size 1.27 1.27))))
        (property "Distributor Number 3" "" (at 0 0 0) (show_name no) (do_not_autoplace no) (hide yes)
            (effects (font (size 1.27 1.27))))
        (property "Manufacturer Product Number 3" "" (at 0 0 0) (show_name no) (do_not_autoplace no) (hide yes)
            (effects (font (size 1.27 1.27))))
        (property "Distributor 4" "Farnell" (at 0 0 0) (show_name no) (do_not_autoplace no) (hide yes)
            (effects (font (size 1.27 1.27))))
        (property "Distributor Number 4" "" (at 0 0 0) (show_name no) (do_not_autoplace no) (hide yes)
            (effects (font (size 1.27 1.27))))
        (property "Manufacturer Product Number 4" "" (at 0 0 0) (show_name no) (do_not_autoplace no) (hide yes)
            (effects (font (size 1.27 1.27))))
        (property "Distributor 5" "TME" (at 0 0 0) (show_name no) (do_not_autoplace no) (hide yes)
            (effects (font (size 1.27 1.27))))
        (property "Distributor Number 5" "" (at 0 0 0) (show_name no) (do_not_autoplace no) (hide yes)
            (effects (font (size 1.27 1.27))))
        (property "Manufacturer Product Number 5" "" (at 0 0 0) (show_name no) (do_not_autoplace no) (hide yes)
            (effects (font (size 1.27 1.27))))
        (property "Sim.Device" "R" (at 0 0 0) (show_name no) (do_not_autoplace no) (hide yes)
            (effects (font (size 1.27 1.27))))
        (property "Sim.Params" "r=0" (at 0 0 0) (show_name no) (do_not_autoplace no) (hide yes)
            (effects (font (size 1.27 1.27))))
        (property "Sim.Pins" "1=+ 2=-" (at 0 0 0) (show_name no) (do_not_autoplace no) (hide yes)
            (effects (font (size 1.27 1.27))))
        (property "ki_keywords" "R res resistor" (at 0 0 0) (show_name no) (do_not_autoplace no) (hide yes)
            (effects (font (size 1.27 1.27))))
        (property "ki_fp_filters" "R_*" (at 0 0 0) (show_name no) (do_not_autoplace no) (hide yes)
            (effects (font (size 1.27 1.27))))
        (symbol "RES THICK  0 OHM JUMPER 1/8W 0805_0_1"
            (rectangle (start -1.016 -2.54) (end 1.016 2.54)
                (stroke (width 0.254) (type default))
                (fill (type none))))
        (symbol "RES THICK  0 OHM JUMPER 1/8W 0805_1_1"
            (pin passive line (at 0 3.81 270) (length 1.27)
                (name "" (effects (font (size 1.27 1.27))))
                (number "1" (effects (font (size 1.27 1.27)))))
            (pin passive line (at 0 -3.81 90) (length 1.27)
                (name "" (effects (font (size 1.27 1.27))))
                (number "2" (effects (font (size 1.27 1.27))))))
        (embedded_fonts no)
    )
)
'''

# Her yeni parçada değeri korunan alanlar (distribütör adları)
KEEP_TEMPLATE_VALUE = ("Distributor", "Distributor 2", "Distributor 3", "Distributor 4", "Distributor 5")

REF_KEYWORDS = {
    "R": "R res resistor", "C": "C cap capacitor", "L": "L inductor",
    "D": "D diode", "Q": "Q transistor", "U": "U ic", "J": "J connector",
    "Y": "Y crystal oscillator", "F": "F fuse", "FB": "FB ferrite bead", "SW": "SW switch", "K": "K relay",
}
REF_FP_FILTERS = {"R": "R_*", "C": "C_*", "L": "L_*", "D": "D_*"}


# ---------------------------------------------------------------------------
# S-ifadesi (KiCad dosya biçimi) okuma / yazma
# ---------------------------------------------------------------------------
class QStr(str):
    """Tırnaklı metin."""


class SList(list):
    """Liste düğümü; dosyadaki başlangıç/bitiş karakter konumlarını tutar."""
    start = 0
    end = 0


_SEXPR = re.compile(r'[()]|"((?:[^"\\]+|\\.|\\$)*)"?|[^\s()"]+', re.S)     # parantez | tırnaklı metin | düz sözcük
_ESCAPE = re.compile(r"\\(.)", re.S)


def _unescape(m):
    return {"n": "\n", "t": "\t"}.get(m.group(1), m.group(1))


def parse_sexpr(text):
    """Kütüphane dosyaları birkaç MB olabilir ve bir kayıtta birkaç kez okunur: karakter karakter değil, sözcük sözcük taranır."""
    stack, root = [], None
    for m in _SEXPR.finditer(text):
        token = m.group()
        if token == "(":
            node = SList()
            node.start = m.start()
            if stack:
                stack[-1].append(node)
            stack.append(node)
        elif token == ")":
            if not stack:
                raise ValueError("Dosya yapısı bozuk: fazladan ')'.")
            node = stack.pop()
            node.end = m.start()
            if not stack and root is None:
                root = node
        elif stack:
            if token[0] == '"':
                body = m.group(1)
                stack[-1].append(QStr(_ESCAPE.sub(_unescape, body) if "\\" in body else body))
            else:
                stack[-1].append(token)
    if stack or root is None:
        raise ValueError("Dosya yapısı bozuk: parantezler dengesiz.")
    return root


HELD_BACKUPS = {}                           # toplu iş süren dosyalar: yedek işin BAŞINDAKİ hâlde kalır


def backup_file(path):
    """Dosyanın tek yedeği <dosya>.bak: her seferinde üstüne yazılır. Dönüş: yedek yolu."""
    dst = str(path) + ".bak"
    if not HELD_BACKUPS.get(os.path.normcase(str(path))):
        shutil.copy2(path, dst)
    return dst


class LibraryBusy(ValueError):
    """Kütüphane başka bir ki-supply (ya da kişi) tarafından yazılıyor; süre dolana kadar beklendi."""


_LIB_GUARD = threading.Lock()
_LIB_THREAD_LOCKS = {}
_LIB_DEPTH = threading.local()
LIB_LOCK_WAIT = 30.0            # saniye: başka bir program yazıyorsa en fazla bu kadar beklenir


def _busy_error():
    return LibraryBusy("Kütüphane şu an başka bir ki-supply tarafından kullanılıyor; birkaç saniye sonra yeniden dene.")


def _file_lock(lock_path, deadline):
    """Kilit dosyasında işletim sistemi kilidi alır. Dönüş: (dosya tanıtıcısı, bırakma işlevi) ya da None (kilit dosyası açılamadı:
    salt okunur klasör gibi; bu durumda yalnız aynı programdaki iş parçacıkları arasında kilit olur)."""
    try:
        fd = os.open(lock_path, os.O_RDWR | os.O_CREAT)
    except OSError:
        return None
    try:
        while True:
            try:
                if os.name == "nt":
                    import msvcrt
                    msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
                    def release(fd=fd):
                        os.lseek(fd, 0, os.SEEK_SET)
                        msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    def release(fd=fd):
                        fcntl.flock(fd, fcntl.LOCK_UN)
                return fd, release
            except OSError:
                if time.monotonic() >= deadline:
                    raise _busy_error()
                time.sleep(0.05)
    except BaseException:
        os.close(fd)
        raise


@contextlib.contextmanager
def library_lock(path, timeout=None):
    """Kütüphaneyi okuyup yazan kısa işlemi, aynı dosyaya yazan başka ki-supply programlarına (ya da başka kişilere) karşı korur:
    <kütüphane>.lock dosyasında işletim sistemi kilidi. Aynı iş parçacığında iç içe alınabilir. Program ölürse kilit kendiliğinden kalkar."""
    key = os.path.normcase(os.path.abspath(str(path)))
    wait = LIB_LOCK_WAIT if timeout is None else timeout
    deadline = time.monotonic() + wait
    with _LIB_GUARD:
        thread_lock = _LIB_THREAD_LOCKS.setdefault(key, threading.RLock())
    if not thread_lock.acquire(timeout=wait):
        raise _busy_error()
    held = None
    try:
        depth = _LIB_DEPTH.__dict__.setdefault("d", {})
        if not depth.get(key):
            held = _file_lock(str(path) + ".lock", deadline)
        depth[key] = depth.get(key, 0) + 1
        try:
            yield
        finally:
            depth[key] -= 1
            if held and not depth[key]:
                try:
                    held[1]()
                finally:
                    os.close(held[0])
    finally:
        thread_lock.release()


def _fp_backups(path):
    """(yedek dosyası, {ad: (tarih, içerik)}) — path: bir .kicad_mod. Yedek dosyası <klasör>.bak (zip)."""
    target = os.path.dirname(os.path.abspath(path)) + ".bak"
    saved = {}
    if os.path.exists(target):
        try:
            with zipfile.ZipFile(target) as z:
                saved = {i.filename: (i.date_time, z.read(i)) for i in z.infolist()}
        except zipfile.BadZipFile:
            raise OSError(f"{target} ki-supply yedeği değil; üstüne yazılmadı.")
    return target, saved


def _entry(path):
    with open(path, "rb") as f:
        return time.localtime(max(os.path.getmtime(path), 315532800))[:6], f.read()      # zip 1980 öncesi tarih tutmaz


def _write_fp_backups(target, saved):
    with zipfile.ZipFile(target + ".tmp", "w", zipfile.ZIP_DEFLATED) as z:
        for name, (when, data) in sorted(saved.items()):
            z.writestr(zipfile.ZipInfo(name, when), data, zipfile.ZIP_DEFLATED)
    for attempt in range(5):                # Windows: virüs tarayıcısı ya da bulut eşitlemesi dosyayı anlık kilitleyebilir
        try:
            return os.replace(target + ".tmp", target)
        except PermissionError:
            if attempt == 4:
                raise
            time.sleep(0.2)


def backup_footprint(path):
    """Footprint'in şimdiki hâlini klasörün TEK yedek dosyasına koyar (aynı adın eski yedeğinin üstüne). Klasörde kalmış
    eski <ad>.kicad_mod.bak dosyaları da içine taşınır. Dönüş: yedek dosyasının yolu."""
    target, saved = _fp_backups(path)
    folder = os.path.dirname(os.path.abspath(path))
    old = [os.path.join(folder, n) for n in os.listdir(folder) if n.lower().endswith(".kicad_mod.bak")]
    for stray in old:
        saved.setdefault(os.path.basename(stray)[:-len(".bak")], _entry(stray))
    saved[os.path.basename(path)] = _entry(path)
    _write_fp_backups(target, saved)
    for stray in old:                                   # yedek dosyası yazıldıktan SONRA
        os.remove(stray)
    return target


def restore_footprint(path):
    """Footprint yedekteki hâline döner; şimdiki hâl yedeğe geçer (yeniden geri yüklemek eski hâline döndürür)."""
    target, saved = _fp_backups(path)
    name = os.path.basename(path)
    if name not in saved:
        raise ValueError("Bu footprint'in yedeği yok.")
    data = saved[name][1]
    if os.path.exists(path):
        saved[name] = _entry(path)
        _write_fp_backups(target, saved)
    with open(path, "wb") as f:
        f.write(data)
    return target


def q(s):
    s = str(s).replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")
    return '"' + s + '"'


def atom_str(a):
    return q(a) if isinstance(a, QStr) else str(a)


def fmt(node, ind=0):
    """KiCad 10 düzeninde yazar: atomlar aynı satırda, alt listeler alt satırda."""
    if not isinstance(node, list):
        return atom_str(node)
    head, i = [], 0
    while i < len(node) and not isinstance(node[i], list):
        head.append(atom_str(node[i]))
        i += 1
    rest = node[i:]
    if not rest:
        return "(" + " ".join(head) + ")"
    out = "(" + " ".join(head)
    for child in rest:
        out += "\n" + "\t" * (ind + 1) + fmt(child, ind + 1)
    out += "\n" + "\t" * ind + ")"
    return out


def is_node(x, name):
    return isinstance(x, list) and len(x) > 0 and x[0] == name


def top_symbols(root):
    return [c for c in root if is_node(c, "symbol") and len(c) > 1]


# ---------------------------------------------------------------------------
# Şablon ve çizim
# ---------------------------------------------------------------------------
TEMPLATE_ROOT = parse_sexpr(TEMPLATE_LIB)
TEMPLATE_SYM = top_symbols(TEMPLATE_ROOT)[0]
FIELD_NAMES = [str(c[1]) for c in TEMPLATE_SYM if is_node(c, "property")]
TEMPLATE_VALUES = {str(c[1]): str(c[2]) for c in TEMPLATE_SYM if is_node(c, "property")}


def resolve_field(ref):
    """Alan adını ya da alan NUMARASINI (1..25, FIELD_NAMES sırası) alan adına çevirir; büyük/küçük harf farkı yok. Bulunamazsa ValueError."""
    r = str(ref if ref is not None else "").strip().lstrip("#")
    if r.isdigit():
        n = int(r)
        if 1 <= n <= len(FIELD_NAMES):
            return FIELD_NAMES[n - 1]
        raise ValueError(f"{n} numaralı alan yok; alan numaraları 1-{len(FIELD_NAMES)} arasıdır.")
    keys = {k.lower(): k for k in FIELD_NAMES}
    if r.lower() in keys:
        return keys[r.lower()]
    raise ValueError(f"'{ref}' diye bir alan yok. Alanlar (numara: ad): " + ", ".join(f"{i}: {k}" for i, k in enumerate(FIELD_NAMES, 1)))


def gfx_from_symbol(sym, label):
    if any(is_node(c, "extends") for c in sym):
        raise ValueError("Bu sembol başka bir sembolden türetilmiş (extends); "
                         "kendi çizimi yok. Ana sembolü seç.")
    subs = [c for c in sym if is_node(c, "symbol")]
    if not subs:
        raise ValueError("Seçilen sembolde çizim bulunamadı.")
    return {
        "pin_numbers": next((c for c in sym if is_node(c, "pin_numbers")), None),
        "pin_names": next((c for c in sym if is_node(c, "pin_names")), None),
        "subs": subs,
        "label": label,
    }


# ---------------------------------------------------------------------------
# Çizim şablonları (her parça türü için ayrı .kicad_sym dosyası)
# ---------------------------------------------------------------------------
TEMPLATE_DIR = os.path.join(APP_DIR, "sembol_sablonlari")


def _num(x):
    s = f"{round(x, 4):g}"
    return "0" if s == "-0" else s


def _n(*a):
    return SList(a)


def _font():
    return _n("effects", _n("font", _n("size", "1.27", "1.27")))


def _stroke(w):
    return _n("stroke", _n("width", _num(w)), _n("type", "default"))


def _fill(t):
    return _n("fill", _n("type", t))


def poly(pts, w=0.254, fill="none"):
    return _n("polyline", _n("pts", *[_n("xy", _num(x), _num(y)) for x, y in pts]),
              _stroke(w), _fill(fill))


def rect(x1, y1, x2, y2, w=0.254, fill="none"):
    return _n("rectangle", _n("start", _num(x1), _num(y1)), _n("end", _num(x2), _num(y2)),
              _stroke(w), _fill(fill))


def arc(s, m, e, w=0.254):
    return _n("arc", _n("start", _num(s[0]), _num(s[1])), _n("mid", _num(m[0]), _num(m[1])),
              _n("end", _num(e[0]), _num(e[1])), _stroke(w), _fill("none"))


def pin(number, name, x, y, ang, length=2.54, etype="passive", hide=False):
    items = ["pin", etype, "line", _n("at", _num(x), _num(y), str(ang)), _n("length", _num(length))]
    if hide:
        items.append(_n("hide", "yes"))
    items += [_n("name", QStr(name), _font()), _n("number", QStr(number), _font())]
    return SList(items)


def _vpins(length, n1="1", n2="2", name1="", name2=""):
    """Dikey iki pin: 1 üstte, 2 altta (pin uçları ±3.81)."""
    return [pin(n1, name1, 0, 3.81, 270, length), pin(n2, name2, 0, -3.81, 90, length)]


def _diode_pins():
    """KiCad kuralı: 1 = Katot (sağ), 2 = Anot (sol)."""
    return [pin("1", "K", 3.81, 0, 180), pin("2", "A", -3.81, 0, 0)]


_TRI = [(-1.27, 1.27), (-1.27, -1.27), (1.27, 0), (-1.27, 1.27)]


def _mos_body(p_channel):
    g = [poly([(-2.54, 0), (-1.778, 0)]), poly([(-1.778, 1.778), (-1.778, -1.778)])]
    for y1, y2 in ((1.905, 1.143), (0.381, -0.381), (-1.143, -1.905)):
        g.append(poly([(-1.27, y1), (-1.27, y2)]))
    g.append(poly([(-1.27, 1.524), (0, 1.524), (0, 2.54)]))
    g.append(poly([(-1.27, -1.524), (0, -1.524), (0, -2.54)]))
    if p_channel:   # kaynak üstte, ok dışarı
        g.append(poly([(-1.27, 0), (0, 0), (0, 1.524)]))
        g.append(poly([(-0.381, 0), (-1.016, 0.381), (-1.016, -0.381), (-0.381, 0)], fill="outline"))
    else:           # kaynak altta, ok içeri
        g.append(poly([(-1.27, 0), (0, 0), (0, -1.524)]))
        g.append(poly([(-1.27, 0), (-0.635, 0.381), (-0.635, -0.381), (-1.27, 0)], fill="outline"))
    return g


def _mos_pins(p_channel, g, s, d, d_extra=None):
    top, bot = (s, "S"), (d, "D")
    if not p_channel:
        top, bot = (d, "D"), (s, "S")
    pins = [pin(g, "G", -5.08, 0, 0), pin(top[0], top[1], 0, 5.08, 270), pin(bot[0], bot[1], 0, -5.08, 90)]
    if d_extra:   # aynı yere yığılmış ikinci dren pini (gizli)
        y, ang = (5.08, 270) if not p_channel else (-5.08, 90)
        pins.append(pin(d_extra, "D", 0, y, ang, hide=True))
    return pins


def _bjt(pnp):
    g = [poly([(-2.54, 0), (-1.27, 0)]), poly([(-1.27, 1.905), (-1.27, -1.905)], w=0.508)]
    if not pnp:     # NPN: kollektör üstte, emiter altta, ok dışarı
        g += [poly([(-1.27, 0.635), (0, 1.905), (0, 2.54)]),
              poly([(-1.27, -0.635), (0, -1.905), (0, -2.54)]),
              poly([(-0.127, -1.778), (-0.62, -0.747), (-1.158, -1.285), (-0.127, -1.778)], fill="outline")]
        pins = [pin("1", "B", -5.08, 0, 0), pin("3", "C", 0, 5.08, 270), pin("2", "E", 0, -5.08, 90)]
    else:           # PNP: emiter üstte, kollektör altta, ok içeri
        g += [poly([(-1.27, 0.635), (0, 1.905), (0, 2.54)]),
              poly([(-1.27, -0.635), (0, -1.905), (0, -2.54)]),
              poly([(-0.889, 1.016), (0.142, 1.509), (-0.396, 2.047), (-0.889, 1.016)], fill="outline")]
        pins = [pin("1", "B", -5.08, 0, 0), pin("2", "E", 0, 5.08, 270), pin("3", "C", 0, -5.08, 90)]
    return {0: g, 1: pins}


def _builtin_templates():
    """anahtar: (etiket, Reference, ki_fp_filters, açıklama, {birim: [çizim/pin]})"""
    t = {}
    t["direnc"] = ("Direnç", "R", "R_*", "Direnç. 1-2 dikey.",
                   {0: [rect(-1.016, -2.54, 1.016, 2.54)], 1: _vpins(1.27)})
    t["kondansator"] = ("Kondansatör", "C", "C_*", "Kutupsuz kondansatör. 1-2 dikey.",
                        {0: [poly([(-2.032, 0.762), (2.032, 0.762)], w=0.508),
                             poly([(-2.032, -0.762), (2.032, -0.762)], w=0.508)],
                         1: _vpins(3.048)})
    t["kondansator_kutuplu"] = ("Kondansatör (kutuplu)", "C", "CP_* C_*",
                                "Elektrolitik/polimer/tantal. 1 = +, 2 = -.",
                                {0: [rect(-2.286, 1.016, 2.286, 0.508),
                                     rect(-2.286, -0.508, 2.286, -1.016, fill="outline"),
                                     poly([(-1.778, 2.286), (-0.762, 2.286)]),
                                     poly([(-1.27, 2.794), (-1.27, 1.778)])],
                                 1: _vpins(2.794, name1="+", name2="-")})
    t["bobin"] = ("Bobin", "L", "L_*", "Bobin. 1-2 dikey.",
                  {0: [arc((0, 2.54 - 1.27 * i), (0.635, 1.905 - 1.27 * i), (0, 1.27 - 1.27 * i))
                       for i in range(4)],
                   1: _vpins(1.27)})
    t["ferrit"] = ("Ferrit boncuk", "FB", "L_* R_*", "Ferrit boncuk. 1-2 dikey.",
                   {0: [rect(-1.016, -2.54, 1.016, 2.54, fill="outline")], 1: _vpins(1.27)})
    t["sigorta"] = ("Sigorta", "F", "Fuse*", "Sigorta. 1-2 dikey.",
                    {0: [rect(-0.762, -2.54, 0.762, 2.54), poly([(0, 2.54), (0, -2.54)])],
                     1: _vpins(1.27)})
    t["diyot"] = ("Diyot", "D", "D_*", "Diyot. 1 = Katot, 2 = Anot.",
                  {0: [poly(_TRI), poly([(1.27, 1.27), (1.27, -1.27)])], 1: _diode_pins()})
    t["schottky"] = ("Schottky diyot", "D", "D_*", "Schottky. 1 = Katot, 2 = Anot.",
                     {0: [poly(_TRI), poly([(0.635, 0.762), (0.635, 1.27), (1.27, 1.27),
                                            (1.27, -1.27), (1.905, -1.27), (1.905, -0.762)])],
                      1: _diode_pins()})
    t["zener"] = ("Zener / tek yönlü TVS", "D", "D_*", "Zener veya tek yönlü TVS. 1 = Katot, 2 = Anot.",
                  {0: [poly(_TRI), poly([(0.762, 1.778), (1.27, 1.27), (1.27, -1.27), (1.778, -1.778)])],
                   1: _diode_pins()})
    t["tvs_cift_yonlu"] = ("TVS (çift yönlü)", "D", "D_*", "Çift yönlü TVS. Pinler 1-2 simetrik.",
                           {0: [poly([(-2.54, 1.27), (-2.54, -1.27), (0, 0), (-2.54, 1.27)]),
                                poly([(2.54, 1.27), (2.54, -1.27), (0, 0), (2.54, 1.27)]),
                                poly([(-0.508, 1.778), (0, 1.27), (0, -1.27), (0.508, -1.778)])],
                            1: [pin("1", "", -5.08, 0, 0), pin("2", "", 5.08, 0, 180)]})
    t["led"] = ("LED", "D", "LED_*", "LED. 1 = Katot, 2 = Anot.",
                {0: [poly(_TRI), poly([(1.27, 1.27), (1.27, -1.27)]),
                     poly([(-0.508, 1.778), (0.762, 3.048)]), poly([(0.254, 3.048), (0.762, 3.048), (0.762, 2.54)]),
                     poly([(0.508, 1.778), (1.778, 3.048)]), poly([(1.27, 3.048), (1.778, 3.048), (1.778, 2.54)])],
                 1: _diode_pins()})
    t["nmos"] = ("N-MOSFET", "Q", "SOT?23* TO?252* TO?220* SOT?223*",
                 "N-kanal MOSFET. SOT-23 düzeni: 1 = G, 2 = S, 3 = D. Kılıfa göre değişir!",
                 {0: _mos_body(False), 1: _mos_pins(False, "1", "2", "3")})
    t["pmos"] = ("P-MOSFET", "Q", "SOT?23* TO?252* TO?220* SOT?223*",
                 "P-kanal MOSFET. SOT-23 düzeni: 1 = G, 2 = S, 3 = D. Kılıfa göre değişir!",
                 {0: _mos_body(True), 1: _mos_pins(True, "1", "2", "3")})
    t["cift_nmos"] = ("Çift N-MOSFET", "Q", "SOIC*8* SO*8* TSSOP*8* DFN*",
                      "Çift N-kanal, 2 birim (A/B). SO-8 düzeni: 1 = S1, 2 = G1, 3 = S2, 4 = G2, "
                      "5,6 = D2, 7,8 = D1. Kılıfa göre değişir!",
                      {0: _mos_body(False), 1: _mos_pins(False, "2", "1", "8", "7"),
                       2: _mos_pins(False, "4", "3", "5", "6")})
    t["cift_pmos"] = ("Çift P-MOSFET", "Q", "SOIC*8* SO*8* TSSOP*8* DFN*",
                      "Çift P-kanal, 2 birim (A/B). SO-8 düzeni: 1 = S1, 2 = G1, 3 = S2, 4 = G2, "
                      "5,6 = D2, 7,8 = D1. Kılıfa göre değişir!",
                      {0: _mos_body(True), 1: _mos_pins(True, "2", "1", "8", "7"),
                       2: _mos_pins(True, "4", "3", "5", "6")})
    t["npn"] = ("NPN transistör", "Q", "SOT?23* TO?92* SOT?223*",
                "NPN. SOT-23 düzeni: 1 = B, 2 = E, 3 = C. Kılıfa göre değişir!", _bjt(False))
    t["pnp"] = ("PNP transistör", "Q", "SOT?23* TO?92* SOT?223*",
                "PNP. SOT-23 düzeni: 1 = B, 2 = E, 3 = C. Kılıfa göre değişir!", _bjt(True))
    t["kristal"] = ("Kristal (2 pin)", "Y", "Crystal*", "2 pinli kristal. 1-2 yatay.",
                    {0: [rect(-0.635, 1.778, 0.635, -1.778),
                         poly([(-1.27, 1.27), (-1.27, -1.27)], w=0.508),
                         poly([(1.27, 1.27), (1.27, -1.27)], w=0.508)],
                     1: [pin("1", "1", -3.81, 0, 0), pin("2", "2", 3.81, 0, 180)]})
    t["genel"] = ("Genel (pinsiz kutu)", "U", "",
                  "Pinsiz kutu. Entegreler için 'Seç...' ile kendi çizimini kullan veya pin ekle.",
                  {0: [rect(-5.08, 5.08, 5.08, -5.08, fill="background")]})
    return t


BUILTIN_TEMPLATES = _builtin_templates()


def template_root(key, spec):
    label, ref, _fp, desc, units = spec
    sym = SList(["symbol", QStr(key)])
    sym.append(_n("pin_numbers", _n("hide", "yes")))
    sym.append(_n("pin_names", _n("offset", "0"), _n("hide", "yes")))
    sym += [_n("exclude_from_sim", "no"), _n("in_bom", "yes"), _n("on_board", "yes")]
    for name, val, hide in (("Reference", ref, False), ("Value", label, False),
                            ("Footprint", "", True), ("Datasheet", "", True),
                            ("Description", desc, True)):
        p = _n("property", QStr(name), QStr(val), _n("at", "0", "0", "0"))
        if hide:
            p.append(_n("hide", "yes"))
        p.append(_font())
        sym.append(p)
    for unit in sorted(units):
        sym.append(SList(["symbol", QStr(f"{key}_{unit}_1")] + units[unit]))
    sym.append(_n("embedded_fonts", "no"))
    return SList([c for c in TEMPLATE_ROOT if not is_node(c, "symbol")] + [sym])


README_TEXT = """ki-supply - çizim şablonları
=======================================
Her .kicad_sym dosyası bir parça türünün çizimidir. Program kayıt sırasında
çizimi (gövde + pinler) buradan okur; alanlar (Reference, Value, ...) her zaman
ana şablondaki 19 alan yapısıyla yazılır.

- Bir dosyayı KiCad Sembol Düzenleyici'de açıp değiştirebilirsin.
- Kendi çiziminle değiştirmek için aynı dosya adıyla üzerine kaydet.
  Dosyada birden fazla sembol varsa ilki kullanılır.
- Yeni bir .kicad_sym eklersen listede dosya adıyla görünür.
- Bir dosyayı silersen program bir sonraki açılışta varsayılanını yeniden yazar.

DİKKAT: Pin numaraları footprint ile eşleşmelidir. Transistör ve MOSFET
şablonları SOT-23 (çiftler SO-8) düzenine göredir; kılıf farklıysa
(ör. TO-252'de 1 = G, 2 = D, 3 = S) şablonu düzelt veya kendi çizimini seç.
"""


def ensure_templates():
    os.makedirs(TEMPLATE_DIR, exist_ok=True)
    for key, spec in BUILTIN_TEMPLATES.items():
        path = os.path.join(TEMPLATE_DIR, key + ".kicad_sym")
        if not os.path.exists(path):
            with open(path, "w", encoding="utf-8", newline="\n") as f:
                f.write(fmt(template_root(key, spec), 0) + "\n")
    readme = os.path.join(TEMPLATE_DIR, "BENIOKU.txt")
    if not os.path.exists(readme):
        with open(readme, "w", encoding="utf-8") as f:
            f.write(README_TEXT)


def list_templates():
    """[(anahtar, etiket)] — önce yerleşikler, sonra klasöre eklenen diğer dosyalar."""
    files = []
    if os.path.isdir(TEMPLATE_DIR):
        files = sorted(f[:-len(".kicad_sym")] for f in os.listdir(TEMPLATE_DIR)
                       if f.lower().endswith(".kicad_sym"))
    out = [(k, BUILTIN_TEMPLATES[k][0]) for k in BUILTIN_TEMPLATES if k in files]
    out += [(k, k) for k in files if k not in BUILTIN_TEMPLATES]
    return out


def load_template_gfx(key):
    path = os.path.join(TEMPLATE_DIR, key + ".kicad_sym")
    names = list_gfx_symbols(path)
    if not names:
        raise ValueError(f"'{key}' şablon dosyasında çizimi olan sembol yok.")
    label = BUILTIN_TEMPLATES[key][0] if key in BUILTIN_TEMPLATES else key
    return load_gfx(path, names[0], label=f"Şablon: {label}")


def tme_params(p):
    """TME ürününde teknik tablo yoktur; açıklama metninden ("Capacitor: ceramic; MLCC; 100pF; 50V; ...") değer ve voltaj çıkarılır.
    Dönüş: {"Capacitance"|"Resistance"|"Inductance": metin, "Voltage - Rated": metin} (bulunanlar)."""
    t = clean((p or {}).get("description"))
    out = {}
    if not t:
        return out
    num = r"(?<![\w.])(\d+(?:[.,]\d+)?)\s*"
    m = re.search(num + r"([pnuµm]?)F(?![A-Za-z])", t)
    if m:
        out["Capacitance"] = f"{m.group(1)}{m.group(2)}F".replace("u", "µ")
    m = re.search(num + r"([mkMG]?)\s*(?:Ω|ohm)", t, re.I)
    if m:
        out["Resistance"] = f"{m.group(1)}{m.group(2)}Ω"
    m = re.search(num + r"([nuµm]?)H(?![A-Za-z])", t)
    if m:
        out["Inductance"] = f"{m.group(1)}{m.group(2)}H".replace("u", "µ")
    m = re.search(num + r"V(?![A-Za-z])", t)
    if m:
        out["Voltage - Rated"] = f"{m.group(1)}V"
    return out


def select_template(res):
    """API sonucundan parça türünü tahmin eder; şablon anahtarı döndürür."""
    d, m, l = (res.get("dk") or {}, res.get("mouser") or {},
               res.get("lcsc") or {})
    tm = res.get("tme") or {}
    params = lcsc_params(l)
    params.update(dk_params(d))   # aynı ad varsa Digi-Key değeri öncelikli
    for k, val in tme_params(tm).items():          # yalnız TME varsa değer/voltaj açıklamasından
        params.setdefault(k, val)
    cats = " ".join(dk_category_names(d) + [
        clean(l.get("parentCatalogName")), clean(l.get("catalogName")),
        clean(l.get("wmCatalogNameEn")), clean((tm.get("category") or {}).get("name"))]).lower()
    desc = (clean((d.get("Description") or {}).get("ProductDescription")) + " "
            + clean(m.get("Description")) + " "
            + clean(l.get("productNameEn")) + " "
            + clean(l.get("productDescEn")) + " " + clean(tm.get("description"))).lower()
    text = " ".join([cats, desc, clean(m.get("Category")).lower(),
                     " ".join(f"{k} {v}" for k, v in params.items()).lower()])

    def has(*words, where=None):
        src = text if where is None else where
        return any(re.search(r"\b" + re.escape(w), src) for w in words)

    if "integrated circuit" in cats or desc.startswith("ic "):
        return "genel"
    if has("mosfet", "fet"):
        fet = (params.get("FET Type", "") + " " + desc + " " + cats).lower()
        if re.search(r"\bn\s*(/|and|&|\+)\s*p\b|complementary", fet):
            return "genel"   # N+P tamamlayıcı çift: hazır şablon yok
        dual = bool(re.search(r"\b(dual|array)|\b2\s*[np]-ch", fet))
        has_p = bool(re.search(r"(?<![a-z])p-?ch", fet))
        has_n = bool(re.search(r"(?<![a-z])n-?ch", fet))
        p = has_p and not has_n
        return ("cift_pmos" if p else "cift_nmos") if dual else ("pmos" if p else "nmos")
    if has("bipolar", "bjt", "npn", "pnp") or params.get("Transistor Type"):
        return "pnp" if has("pnp") else "npn"
    if has("tvs"):
        bi = params.get("Bidirectional Channels", "")
        return "tvs_cift_yonlu" if (bi not in ("", "-", "0") or has("bidir")) else "zener"
    if has("zener"):
        return "zener"
    if has("led"):
        return "led"
    if has("schottky"):
        return "schottky"
    if has("diode", "rectifier"):
        return "diyot"
    if has("ferrite"):
        return "ferrit"
    if has("inductor", "choke"):
        return "bobin"
    if has("capacitor") or desc.startswith("cap "):
        return ("kondansator_kutuplu" if has("electrolytic", "tant", "polymer", "alum")
                else "kondansator")
    if has("resistor", "jumper") or desc.startswith("res "):
        return "direnc"
    if has("crystal", "resonator"):
        return "kristal"
    if has("fuse"):
        return "sigorta"
    return "genel"


# ---------------------------------------------------------------------------
# Footprint klasörü (.pretty): eşleştirme ve pin/pad kontrolü
# ---------------------------------------------------------------------------
def pretty_nickname(pretty_dir):
    base = os.path.basename(os.path.normpath(pretty_dir))
    return base[:-len(".pretty")] if base.lower().endswith(".pretty") else base


def list_footprints(pretty_dir):
    if not pretty_dir or not os.path.isdir(pretty_dir):
        return []
    return sorted(f[:-len(".kicad_mod")] for f in os.listdir(pretty_dir)
                  if f.lower().endswith(".kicad_mod"))


def footprint_pads(pretty_dir, fp_name):
    """Footprint'teki elektriksel pad numaraları (mekanik/NPTH hariç)."""
    path = os.path.join(pretty_dir, fp_name + ".kicad_mod")
    with open(path, encoding="utf-8") as f:
        root = parse_sexpr(f.read())
    return {str(c[1]) for c in root if is_node(c, "pad") and len(c) > 2
            and str(c[1]) != "" and str(c[2]) != "np_thru_hole"}


def symbol_pins(gfx):
    return {str(x[1]) for sub in gfx["subs"] for c in sub if is_node(c, "pin")
            for x in c if is_node(x, "number")}


def _fp_norm(s):
    return re.sub(r"[^A-Z0-9]", "", str(s).upper())


SIZE_RE = re.compile(r"(?<!\d)(0201|0402|0603|0805|1206|1210|1806|1812|2010|2512|2816)(?!\d)")
PKG_RE = re.compile(r"(?<![A-Z])((?:SOT|SOD|SOIC|SOP|SO|SC|TSOT|QFN|VQFN|WQFN|UQFN|UFQFPN|DFN|WSON|SON|"
                    r"X2SON|TO|SMA|SMB|SMC|MSOP|TSSOP|SSOP|DPAK|PowerPAK)[- ]?\d+[A-Z]?(?:-\d+[A-Z]?)?)",
                    re.I)
SIZE_PREFIX = {"direnc": "R_", "kondansator": "C_", "bobin": "L_", "ferrit": "L_",
               "led": "LED_", "sigorta": "Fuse_"}


def footprint_note(pretty_dir, sure, ranked):
    """Bilgi panelinin footprint eşleşme satırı (GUI, terminal ve MCP aynı metni yazar)."""
    if not pretty_dir:
        return "Footprint klasörü seçilmemiş (Ayarlar), footprint eşleştirilmedi."
    if sure:
        return f"Footprint eşleşti: {sure}"
    if ranked:
        return "Footprint için kesin eşleşme yok; adaylar listenin başında: " + ", ".join(ranked[:4])
    return "Kütüphanende uygun footprint bulunamadı, alan boş bırakıldı."


def match_footprints(res, tkey, fps):
    """En iyi eşleşmeden başlayan aday listesi ve tek kesin eşleşme (yoksa '')."""
    if not fps:
        return [], ""
    d, m, l = (res.get("dk") or {}, res.get("mouser") or {},
               res.get("lcsc") or {})
    params = dk_params(d)
    lp = lcsc_params(l)
    texts = [params.get("Package / Case", ""), params.get("Supplier Device Package", ""),
             lp.get("Package / Case", ""), clean(l.get("encapStandard")),
             clean((d.get("Description") or {}).get("ProductDescription")),
             clean(m.get("Description")), clean(l.get("productNameEn"))]
    text = " ".join(texts)
    scored = {}
    # 1) Pasifler: boyut kodu + önek (R_0805..., C_0402...)
    prefix = SIZE_PREFIX.get(tkey)
    sizes = SIZE_RE.findall(params.get("Package / Case", "")) or SIZE_RE.findall(text)
    if prefix and sizes:
        for fp in fps:
            if fp.upper().startswith((prefix + sizes[0]).upper()):
                scored[fp] = 100
    # 2) Kılıf adı (SOT-23-3, SOIC-8, SOD-123, ...); "8-SOIC" gibi ters yazımları da çevir
    keys = set()
    for t in texts:
        for a, b in re.findall(r"(\d+)-(SOIC|SOP|TSSOP|MSOP|SSOP|QFN|VQFN|DFN|SON)", t, re.I):
            keys.add(_fp_norm(b + a))
            if b.upper() == "SOP":      # LCSC'de SOP-8, KiCad'de çoğunlukla SOIC-8
                keys.add(_fp_norm("SOIC" + a))
        for k in PKG_RE.findall(t):
            keys.add(_fp_norm(k))
        # Diyot kılıfları: DO-214AC = SMA, DO-214AA = SMB, DO-214AB = SMC (KiCad: D_SMA, D_SMB, D_SMC)
        for a, b in re.findall(r"\bDO-?214A([ABC])\b|\bSM([ABC])\b", t, re.I):
            keys.add("DSM" + ({"C": "A", "A": "B", "B": "C"}[a.upper()] if a else b.upper()))
    # Parçada açıkta pad (EP) yoksa EP'li footprint kesin eşleşme sayılmaz
    has_ep = bool(re.search(r"exposed|thermal pad|powerpad|\bEP\b|-1EP", text, re.I))
    ep_mismatch = set()
    for fp in fps:
        nf = _fp_norm(fp)
        best = max((len(k) for k in keys if k and k in nf), default=0)
        if best >= 4:
            if re.search(r"1EP|_EP\d", fp) and not has_ep:
                ep_mismatch.add(fp)
                best -= 0.5
            scored[fp] = max(scored.get(fp, 0), best)
    if not scored:
        return [], ""
    ranked = sorted(scored, key=lambda f: (-scored[f], len(f)))
    top = scored[ranked[0]]
    sure = ranked[0] if [f for f in ranked if scored[f] == top] == [ranked[0]] else ""
    if sure in ep_mismatch:
        sure = ""
    return ranked, sure


# ---------------------------------------------------------------------------
# Mevcut kütüphane: aynı parça kontrolü ve şablon alma
# ---------------------------------------------------------------------------
PART_NUMBER_FIELDS = ("Manufacturer Product Number", "Manufacturer Product Number 2",
                      "Manufacturer Product Number 3", "Manufacturer Product Number 4", "Manufacturer Product Number 5",
                      "Distributor Number", "Distributor Number 2", "Distributor Number 3",
                      "Distributor Number 4", "Distributor Number 5")


def find_existing(lib_path, numbers):
    """Kütüphanede bu numaralardan birini taşıyan sembollerin adları."""
    wanted = {norm(n) for n in numbers if clean(n)}
    if not wanted or not lib_path or not os.path.exists(lib_path):
        return []
    with open(lib_path, encoding="utf-8") as f:
        root = parse_sexpr(f.read())
    hits = []
    for s in top_symbols(root):
        vals = {norm(c[2]) for c in s if is_node(c, "property") and len(c) > 2
                and str(c[1]) in PART_NUMBER_FIELDS}
        if vals & wanted:
            hits.append(str(s[1]))
    return hits


def fill_missing_fields(text):
    """Kütüphanedeki her sembole eksik alanları (şablondaki sırayla, boş ve gizli)
    ekler. Dosyanın geri kalanına dokunmaz; yalnızca araya metin yerleştirir.
    Dönüş: (yeni_metin, {sembol_adı: [eklenen alanlar]})."""
    root = parse_sexpr(text)
    tmpl = {str(c[1]): c for c in TEMPLATE_SYM if is_node(c, "property")}
    default = {"Distributor 3": "LCSC", "Distributor 4": "Farnell", "Distributor 5": "TME"}
    inserts, report = [], {}
    for s in top_symbols(root):
        props = [c for c in s if is_node(c, "property") and len(c) > 1]
        if not props:
            continue
        have = {str(c[1]): c for c in props}
        missing = [f for f in FIELD_NAMES if f not in have]
        if not missing:
            continue
        report[str(s[1])] = missing
        groups = {}   # bağlantı alanı -> arkasına eklenecek alanlar (sırayla)
        for f in missing:
            prev = next((g for g in reversed(FIELD_NAMES[:FIELD_NAMES.index(f)]) if g in have), None)
            groups.setdefault(prev, []).append(f)
        for prev, fields in groups.items():
            anchor = have[prev] if prev else props[0]
            line0 = text.rfind("\n", 0, anchor.start) + 1
            indent = text[line0:anchor.start]
            if indent.strip():          # alan satır başında değilse
                indent = "\t\t"
            blocks = []
            for f in fields:
                node = SList(tmpl[f])
                node[2] = QStr(default.get(f, ""))
                blocks.append(fmt(node, 0).replace("\n", "\n" + indent))
            if prev:
                inserts.append((anchor.end + 1, "".join("\n" + indent + b for b in blocks)))
            else:
                inserts.append((anchor.start, "".join(b + "\n" + indent for b in blocks)))
    for pos, add in sorted(inserts, key=lambda x: -x[0]):
        text = text[:pos] + add + text[pos:]
    return text, report


def complete_library(path):
    """fill_missing_fields uygulanmış metni yazar (önce .bak yedeği, sonra doğrulama)."""
    with library_lock(path):
        with open(path, encoding="utf-8") as f:
            text = f.read()
        new_text, report = fill_missing_fields(text)
        if not report:
            return report
        root = parse_sexpr(new_text)        # yapı sağlam mı?
        for s in top_symbols(root):
            names = [str(c[1]) for c in s if is_node(c, "property") and len(c) > 1]
            if names and set(FIELD_NAMES) - set(names):
                raise ValueError(f"'{s[1]}' tamamlanamadı; dosyaya yazılmadı.")
        backup_file(path)
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(new_text)
        return report


def classify_library_symbol(sym):
    props = {str(c[1]): str(c[2]) for c in sym if is_node(c, "property") and len(c) > 2}
    text = " ".join([str(sym[1]), props.get("Description", ""), props.get("Value", "")])
    key = select_template({"dk": {"Description": {"ProductDescription": text}}})
    # Kanal tipi yazmayan MOSFET'te N/P ayrımı tahmin olur; şablon için kullanma
    if key in ("nmos", "pmos", "cift_nmos", "cift_pmos") and \
            not re.search(r"(?<![a-z])[np]-?ch", text.lower()):
        return "genel"
    return key


def _gfx_signature(sym):
    subs = []
    for sub in sym:
        if is_node(sub, "symbol"):
            m = re.search(r"_(\d+_\d+)$", str(sub[1]))
            subs.append((m.group(1) if m else "") + fmt(SList(list(sub[2:])), 0))
    return "\n".join(sorted(subs))


def propose_templates_from_library(lib_path):
    """Her şablon türü için kütüphanedeki en sık kullanılan, pin numaraları
    yerleşik şablonla aynı olan çizimi önerir: {anahtar: (sembol_adı, adet)}."""
    with open(lib_path, encoding="utf-8") as f:
        root = parse_sexpr(f.read())
    groups = {}
    for s in top_symbols(root):
        if any(is_node(c, "extends") for c in s):
            continue
        key = classify_library_symbol(s)
        if key == "genel" or key not in BUILTIN_TEMPLATES:
            continue
        try:
            want_g = gfx_from_symbol(template_root(key, BUILTIN_TEMPLATES[key])[-1], "")
            have_g = gfx_from_symbol(s, "")
        except ValueError:
            continue
        # Pin numaraları ve pin sayısı aynı olmalı (gizli fazladan pinli çizimler alınmaz)
        count = lambda g: sum(1 for sub in g["subs"] for c in sub if is_node(c, "pin"))
        if symbol_pins(have_g) != symbol_pins(want_g) or count(have_g) != count(want_g):
            continue
        groups.setdefault(key, {}).setdefault(_gfx_signature(s), []).append(str(s[1]))
    out = {}
    for key, sigs in groups.items():
        names = max(sigs.values(), key=len)
        out[key] = (names[0], len(names))
    return out


def apply_template_from_library(lib_path, sym_name, key):
    """Kütüphanedeki sembolün çizimini şablon dosyasına yazar (eskisini .bak yapar)."""
    with open(lib_path, encoding="utf-8") as f:
        root = parse_sexpr(f.read())
    src = next(s for s in top_symbols(root) if str(s[1]) == sym_name)
    sym = SList(["symbol", QStr(key)])
    for c in src[2:]:
        if is_node(c, "symbol"):
            m = re.search(r"_(\d+_\d+)$", str(c[1]))
            sym.append(SList([c[0], QStr(f"{key}_{m.group(1) if m else '0_1'}")] + list(c[2:])))
        else:
            sym.append(c)
    new_root = SList([c for c in TEMPLATE_ROOT if not is_node(c, "symbol")] + [sym])
    path = os.path.join(TEMPLATE_DIR, key + ".kicad_sym")
    if os.path.exists(path):
        backup_file(path)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(fmt(new_root, 0) + "\n")


# ---------------------------------------------------------------------------
# EasyEDA (JLC2KiCadLib): LCSC numarasıyla sembol çizimi, footprint, 3D model
# ---------------------------------------------------------------------------
LCSC_NO_RE = re.compile(r"^C\d{2,}$")


def find_lcsc(values):
    """LCSC numarasını, hangi distribütör yuvasında olursa olsun bulur.
    Dönüş: (numara, yuva_no) ya da ("", 0). Distribütör adı LCSC olan yuva önceliklidir."""
    cands = []
    for i, (dn, nn, _m) in enumerate(DIST_SLOTS, start=1):
        num = re.sub(r"\s+", "", str(values.get(nn, "") or "")).upper()
        if LCSC_NO_RE.match(num):
            cands.append((0 if canon_dist(values.get(dn)) == "LCSC" else 1, i, num))
    if not cands:
        return "", 0
    cands.sort()
    return cands[0][2], cands[0][1]


class _LogHandler(logging.Handler):
    """logging kayıtlarını bir geri çağırmaya (ekrandaki günlük paneline) yollar."""
    def __init__(self, cb):
        super().__init__(logging.INFO)
        self.cb = cb
        self.setFormatter(logging.Formatter("%(message)s"))

    def emit(self, record):
        try:
            self.cb(self.format(record))
        except Exception:  # noqa
            pass


class _LogStream(io.TextIOBase):
    """print() / stderr çıktısını satır satır geri çağırmaya yollar."""
    def __init__(self, cb):
        self.cb, self.buf = cb, ""

    def writable(self):
        return True

    def write(self, s):
        self.buf += str(s).replace("\r", "\n")
        while "\n" in self.buf:
            line, self.buf = self.buf.split("\n", 1)
            if line.strip():
                self.cb(line.rstrip())
        return len(s)

    def flush(self):
        if self.buf.strip():
            self.cb(self.buf.rstrip())
        self.buf = ""


def easyeda_availability(lcsc):
    """EasyEDA bu LCSC kodu için çizim yayınlıyor mu? (True, '') | (False, açıklama) | (None, '') = kontrol edilemedi (ağ vb.).
    JLC2KiCadLib bunun cevabını 'failed to get component uuid / numara yanlış olabilir' diye yanıltıcı yazar; gerçekte çoğu zaman numara
    doğrudur ve EasyEDA o parça için sembol/footprint/3D çizilmemiştir (yanıt kodu 422, '原理图未绘制' = şema çizilmemiş)."""
    try:
        import requests
        from JLC2KiCadLib import helper
        r = requests.get(f"https://easyeda.com/api/products/{lcsc}/svgs", headers={"User-Agent": helper.get_user_agent()}, timeout=20)
        j = r.json()
    except Exception:  # noqa
        return None, ""
    if j.get("success"):
        return True, ""
    if j.get("code") == 422:
        return False, (f"EasyEDA'da {lcsc} için çizim yok (yanıt: 422 '{j.get('message', '')}' = şema çizilmemiş). Numara doğru; parçanın EasyEDA/JLCPCB "
                       "kütüphanesinde sembol, footprint ve 3D modeli henüz yayınlanmamış. Çözüm: aynı parçanın başka bir LCSC kodu varsa onu dene, "
                       "ya da çizimi elle ekle ('Dosyadan seç').")
    return False, f"EasyEDA {lcsc} için yanıt vermedi (kod {j.get('code')}: {j.get('message', '')})."


def easyeda_fetch(lcsc, tmpdir, log=None):
    """JLC2KiCadLib ile geçici klasöre indirir. log: satır alan geri çağırma (canlı günlük).
    Dönüş: {"sym": dosya, "fp": dosya, "fp_name": ad, "model": dosya} (olmayan '')."""
    import argparse
    import glob
    from JLC2KiCadLib.JLC2KiCadLib import add_component
    log = log or (lambda s: None)
    args = argparse.Namespace(
        output_dir=tmpdir, footprint_creation=True, symbol_creation=True,
        symbol_lib="easyeda", symbol_lib_dir="symbol", footprint_lib="fp",
        models=["STEP", "WRL"], model_dir="packages3d", skip_existing=False, model_base_variable="")   # WRL yalnız courtyard ölçüsü için (V7.8)
    ok, why = easyeda_availability(lcsc)
    if ok is False:                                      # EasyEDA'da bu parça için çizim yok: kütüphaneyi hiç çalıştırma, nedenini açık yaz
        log(why)
        return {"sym": "", "fp": "", "fp_name": "", "model": "", "reason": why}
    root_log = logging.getLogger()
    handler, old_level = _LogHandler(log), root_log.level
    root_log.addHandler(handler)
    root_log.setLevel(logging.INFO)
    try:
        with contextlib.redirect_stdout(_LogStream(log)), contextlib.redirect_stderr(_LogStream(log)):
            add_component(lcsc, args)
    finally:
        root_log.removeHandler(handler)
        root_log.setLevel(old_level)
    sym = os.path.join(tmpdir, "symbol", "easyeda.kicad_sym")
    fps = sorted(glob.glob(os.path.join(tmpdir, "fp", "*.kicad_mod")))
    models = sorted(glob.glob(os.path.join(tmpdir, "fp", "packages3d", "*.step")))
    return {"sym": sym if os.path.exists(sym) else "",
            "fp": fps[0] if fps else "",
            "fp_name": os.path.basename(fps[0])[:-len(".kicad_mod")] if fps else "",
            "model": models[0] if models else ""}


class _LogList(list):
    """report listesi: eklenen her satır aynı zamanda günlük paneline de yazılır."""
    def __init__(self, cb):
        super().__init__()
        self.cb = cb

    def append(self, x):
        super().append(x)
        self.cb(x)


def _norm_hide(node):
    """Eski biçim '(pin_names hide)' -> KiCad 10 biçimi '(pin_names (hide yes))'."""
    if node is None:
        return None
    out = SList([x for x in node if x != "hide"])
    if "hide" in node:
        out.append(_n("hide", "yes"))
    return out


def easyeda_gfx(sym_path, lcsc):
    names = list_gfx_symbols(sym_path)
    if not names:
        return None
    g = load_gfx(sym_path, names[0], label=f"EasyEDA: {lcsc}")
    g["pin_numbers"], g["pin_names"] = _norm_hide(g["pin_numbers"]), _norm_hide(g["pin_names"])
    return g


def model_ref(model_dir, model_var, fname, ref_prefix=""):
    """Footprint'e yazılacak 3D model yolu: ref_prefix (proje modu: ${KIPRJMOD}/lib/Ad.3dshapes), değişkenli
    (${X}/a.step) veya tam yol."""
    if (ref_prefix or "").strip():
        return ref_prefix.strip().rstrip("/") + "/" + fname
    var = re.sub(r"^\$\{?|\}$", "", (model_var or "").strip())
    if var:
        return "${" + var + "}/" + fname
    return os.path.join(model_dir, fname).replace("\\", "/")


ORIGINALS_DIR = ".ki-supply-original"     # .pretty içinde alt klasör: KiCad ve listeler buraya bakmaz


def _original_path(footprint):
    folder, name = os.path.split(footprint)
    return os.path.join(folder, ORIGINALS_DIR, os.path.splitext(name)[0] + ".orig")


def keep_original_footprint(src, footprint):
    """İndirilen asıl çizimi saklar: inceleme penceresinde solda o durur. Yazılamazsa kayıt yine sürer."""
    try:
        dst = _original_path(footprint)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copyfile(src, dst)
    except OSError as e:
        log_error("Asıl footprint saklanamadı: " + repr(e))


def original_footprint(footprint):
    """Saklanan asıl çizimin metni; yoksa ya da bozuksa None."""
    try:
        with open(_original_path(footprint), encoding="utf-8") as f:
            text = f.read()
        parse_sexpr(text)
        return text
    except Exception:  # noqa
        return None


def write_footprint(src, dst, new_name, model, fix=None):
    """EasyEDA footprint'ini hedefe yazar: modül adı ve 3D model yolu güncellenir.
    model=None ise model satırı silinir. fix: {"density": yoğunluk | None, "attr": bool, "bb3": 3D sınır, "desc": metin}
    (V7.8: courtyard / attr düzeltmesi). Dönüş: uygulanan analiz sonucu (fix yoksa None)."""
    with open(src, encoding="utf-8") as f:
        text = f.read()
    text = re.sub(r'^\((module|footprint)\s+"?[^"\s]+"?', lambda m: f'({m.group(1)} "{new_name}"', text, count=1)
    if model is None:
        text = re.sub(r"\n\s*\(model\s[^\n]*(?:\n\s+[^\n]*)*?\n\s*\)", "", text)
    else:
        text = re.sub(r"\(model\s+(\"[^\"]*\"|\S+)", lambda m: '(model "' + model + '"', text, count=1)
    r = None
    if fix and fix.get("model_xf") and model is not None:
        text = set_model_xf(text, *fix["model_xf"])          # V7.9: 3D yerleşimi
    if fix and (fix.get("density") or fix.get("attr") or fix.get("silk") or fix.get("model_only")):
        r = analyze_courtyard(text, fix.get("bb3"), fix.get("desc", ""), new_name, model_pts=fix.get("model_pts"),
                              model_only=bool(fix.get("model_only")))
        text = apply_courtyard(text, r, fix.get("density"), fix.get("attr"))
        if fix.get("model_only"):
            text = apply_model_drawings(text, r)
        elif fix.get("silk"):
            r2 = analyze_courtyard(text, fix.get("bb3"), fix.get("desc", ""), new_name, model_pts=fix.get("model_pts"))
            text = apply_silk(text, r2, fix["silk"])
    parse_sexpr(text)          # yapı sağlam mı
    with open(dst, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    return r


# ---------------------------------------------------------------------------
# Footprint courtyard ve attr denetimi (V7.8)
# ---------------------------------------------------------------------------
# Courtyard = pad'ler + gövde çizgileri (F.Fab, Cmts.User; EasyEDA gövdeyi Cmts.User'a çizer) + silkscreen çizgileri
# + (doğrulanırsa) 3D model sınırı; dikdörtgen, payı KLC F5.3'e göre. Yazılar (fp_text) hariç.
CRT_LAYERS = {"F.CrtYd", "F.Courtyard"}
BODY_LAYERS = {"F.Fab", "Cmts.User", "Dwgs.User"}
SILK_LAYERS = {"F.SilkS", "F.Silkscreen"}
CRT_WIDTH = 0.05


def _xy(node, key):
    c = next((x for x in node if is_node(x, key) and len(x) > 2), None)
    return (float(c[1]), float(c[2])) if c else None


def _layer(node):
    c = next((x for x in node if is_node(x, "layer") and len(x) > 1), None)
    return str(c[1]) if c else ""


def _rot(pt, deg, about=(0.0, 0.0)):
    if not deg:
        return pt
    a = math.radians(-deg)                 # KiCad: y aşağı, pozitif açı saat yönünün tersi (ekranda)
    x, y = pt[0] - about[0], pt[1] - about[1]
    return (about[0] + x * math.cos(a) - y * math.sin(a), about[1] + x * math.sin(a) + y * math.cos(a))


def _arc_pts(c, p0, sweep, n=24):
    r = math.hypot(p0[0] - c[0], p0[1] - c[1])
    a0 = math.atan2(p0[1] - c[1], p0[0] - c[0])
    return [(c[0] + r * math.cos(a0 + math.radians(sweep) * i / n),
             c[1] + r * math.sin(a0 + math.radians(sweep) * i / n)) for i in range(n + 1)]


def _arc3_pts(p0, pm, p1):
    """Başlangıç-orta-bitiş noktalarından yay noktaları."""
    ax, ay = p0
    bx, by = pm
    cx, cy = p1
    d = 2 * (ax * (by - cy) + bx * (cy - ay) + cx * (ay - by))
    if abs(d) < 1e-12:
        return [p0, pm, p1]
    ux = ((ax * ax + ay * ay) * (by - cy) + (bx * bx + by * by) * (cy - ay) + (cx * cx + cy * cy) * (ay - by)) / d
    uy = ((ax * ax + ay * ay) * (cx - bx) + (bx * bx + by * by) * (ax - cx) + (cx * cx + cy * cy) * (bx - ax)) / d
    ang = lambda p: math.atan2(p[1] - uy, p[0] - ux)            # noqa: E731
    a0, am, a1 = ang(p0), ang(pm), ang(p1)
    s = (a1 - a0) % (2 * math.pi)
    if (am - a0) % (2 * math.pi) > s:                         # orta nokta diğer yönde
        s -= 2 * math.pi
    return _arc_pts((ux, uy), p0, math.degrees(s))


def _shape_pts(node):
    """fp_line/rect/circle/arc/poly/curve düğümünün sınır noktaları (footprint koordinatı, mm)."""
    k = node[0]
    if k in ("fp_line", "fp_rect"):
        a, b = _xy(node, "start"), _xy(node, "end")
        if not (a and b):
            return []
        return [a, b] if k == "fp_line" else [a, b, (a[0], b[1]), (b[0], a[1])]
    if k == "fp_circle":
        c, e = _xy(node, "center"), _xy(node, "end")
        if not (c and e):
            return []
        r = math.hypot(e[0] - c[0], e[1] - c[1])
        return [(c[0] - r, c[1] - r), (c[0] + r, c[1] + r)]
    if k == "fp_arc":
        s, m, e = _xy(node, "start"), _xy(node, "mid"), _xy(node, "end")
        if s and m and e:                                     # KiCad 6+: başlangıç, orta, bitiş
            return _arc3_pts(s, m, e)
        ang = next((float(x[1]) for x in node if is_node(x, "angle") and len(x) > 1), None)
        if s and e and ang is not None:                       # KiCad 5: start = merkez, end = başlangıç noktası
            return _arc_pts(s, e, ang)
        return [p for p in (s, e) if p]
    if k in ("fp_poly", "fp_curve"):
        pts = next((x for x in node if is_node(x, "pts")), [])
        return [(float(p[1]), float(p[2])) for p in pts if is_node(p, "xy") and len(p) > 2]
    return []


def _pad_pts(pad):
    """Pad'in köşe noktaları (döndürme dahil); özel (custom) pad'lerde ilkel şekiller de."""
    at = next((x for x in pad if is_node(x, "at") and len(x) > 2), None)
    size = next((x for x in pad if is_node(x, "size") and len(x) > 2), None)
    if not at or not size:
        return []
    cx, cy = float(at[1]), float(at[2])
    rot = float(at[3]) if len(at) > 3 else 0.0
    w, h = float(size[1]) / 2, float(size[2]) / 2
    pts = [(cx - w, cy - h), (cx + w, cy - h), (cx + w, cy + h), (cx - w, cy + h)]
    prim = next((x for x in pad if is_node(x, "primitives")), None)
    for g in (prim or []):
        if isinstance(g, list) and g:
            k = str(g[0]).replace("gr_", "fp_")
            pts += [(cx + x, cy + y) for x, y in _shape_pts(SList([k] + list(g[1:])))]
    return [_rot(p, rot, (cx, cy)) for p in pts]


def _bbox(pts):
    if not pts:
        return None
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    return (min(xs), min(ys), max(xs), max(ys))


def _bunion(*boxes):
    boxes = [b for b in boxes if b]
    if not boxes:
        return None
    return (min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes))


def wrl_bbox(path):
    """VRML (.wrl) köşe noktalarının sınır kutusu (mm; KiCad VRML birimi 0,1 inç = 2,54 mm)."""
    shapes = wrl_shapes(path)
    if not shapes:
        return None
    axes = [[p[k] for shp in shapes for p in shp] for k in range(3)]
    return tuple(min(a) for a in axes) + tuple(max(a) for a in axes)


def _occ_bbox(path):
    """STEP sınır kutusu; yalnız OpenCascade (cadquery-ocp) kuruluysa. Yoksa None."""
    try:
        from OCP.STEPControl import STEPControl_Reader
        from OCP.Bnd import Bnd_Box
        from OCP.BRepBndLib import BRepBndLib
    except Exception:  # noqa
        return None
    r = STEPControl_Reader()
    if r.ReadFile(path) != 1:
        return None
    r.TransferRoots()
    b = Bnd_Box()
    BRepBndLib.Add_s(r.OneShape(), b, True)
    lo, hi = b.CornerMin(), b.CornerMax()
    return (lo.X(), lo.Y(), lo.Z(), hi.X(), hi.Y(), hi.Z())


def model_bbox3(path):
    """3D modelin kendi koordinatında sınır kutusu (mm): aynı adlı .wrl varsa ondan (hızlı, tam),
    yoksa STEP'ten OpenCascade ile (kuruluysa). STEP'i ham okumak güvenilmez: eğri kontrol noktaları gövde dışına taşar."""
    if not path:
        return None
    stem = os.path.splitext(path)[0]
    for wrl in (stem + ".wrl", stem + ".WRL", wrl_of(path)):
        if os.path.exists(wrl):
            try:
                return wrl_bbox(wrl)
            except Exception:  # noqa
                pass
    if path.lower().endswith((".wrl", ".vrml")) and os.path.exists(path):
        return wrl_bbox(path)
    if path.lower().endswith((".step", ".stp")) and os.path.exists(path):
        try:
            return _occ_bbox(path)
        except Exception:  # noqa
            return None
    return None


def _model_xf(model):
    """(model ...) düğümünden ölçek, döndürme, kaydırma (mm). KiCad 5 '(at (xyz))' inç, KiCad 6+ '(offset (xyz))' mm."""
    def xyz(key):
        n = next((x for x in model if is_node(x, key)), None)
        p = next((x for x in (n or []) if is_node(x, "xyz") and len(x) > 3), None)
        return tuple(float(v) for v in p[1:4]) if p else None
    off = xyz("offset")
    if off is None:
        at = xyz("at")
        off = tuple(v * 25.4 for v in at) if at else (0.0, 0.0, 0.0)
    return xyz("scale") or (1.0, 1.0, 1.0), xyz("rotate") or (0.0, 0.0, 0.0), off


def model_footprint_bbox(model, bb3):
    """STEP sınır kutusunu footprint düzlemine taşır (KiCad 3D görüntüleyicinin sırası: ölçek, X, Y, Z döndürme
    (eksi açıyla), kaydırma; 3D'de y yukarı, footprint'te aşağı). Dönüş: (x0, y0, x1, y1)."""
    (sx, sy, sz), (rx, ry, rz), (ox, oy, oz) = _model_xf(model)
    out = []
    for x in (bb3[0], bb3[3]):
        for y in (bb3[1], bb3[4]):
            for z in (bb3[2], bb3[5]):
                p = [x * sx, y * sy, z * sz]
                for ax, deg in ((0, rx), (1, ry), (2, rz)):
                    a = math.radians(-deg)
                    c, s = math.cos(a), math.sin(a)
                    i, j = [(1, 2), (2, 0), (0, 1)][ax]
                    p[i], p[j] = p[i] * c - p[j] * s, p[i] * s + p[j] * c
                out.append((p[0] + ox, -(p[1] + oy)))
    return _bbox(out)


def _turns(rx, ry, rz):
    """Model döndürmesi: sıfır olmayan eksenler için (i, j, cos, sin)."""
    out = []
    for ax, deg in ((0, rx), (1, ry), (2, rz)):
        if deg % 360:
            a = math.radians(-deg)
            i, j = [(1, 2), (2, 0), (0, 1)][ax]
            out.append((i, j, math.cos(a), math.sin(a)))
    return out


def model_footprint_groups(model, wrl_path, min_z=0.05):
    """model_footprint_pts ile aynı dönüşüm; ama VRML şekli (Shape) başına ayrı liste: [[(x, y), ...], ...]. Silüet şekil şekil
    dışbükey örtülerin birleşimiyle çıkar (silindir gibi köşe noktaları yalnız uçlarda olan gövdelerde örtü, noktaların arasını doldurur)."""
    (sx, sy, sz), (rx, ry, rz), (ox, oy, oz) = _model_xf(model)
    groups, turns = [], _turns(rx, ry, rz)
    for shp in wrl_shapes(wrl_path):
        out = []
        for x, y, z in shp:
            p = [x * sx, y * sy, z * sz]
            for i, j, c, s in turns:
                p[i], p[j] = p[i] * c - p[j] * s, p[i] * s + p[j] * c
            if p[2] + oz > min_z:
                out.append((p[0] + ox, -(p[1] + oy)))
        if len(out) >= 3:
            groups.append(out)
    return groups


def model_footprint_faces(model, wrl_path, min_z=0.05):
    """model_footprint_groups ile aynı dönüşüm; ama köşe noktaları değil YÜZ çokgenleri: [[(x, y), ...], ...] (en az bir köşesi kart
    üstünde olan yüzler). Birleşimi modelin gerçek izdüşümüdür; delikler (ör. montaj deliği) boşluk olarak kalır."""
    (sx, sy, sz), (rx, ry, rz), (ox, oy, oz) = _model_xf(model)
    faces, turns = [], _turns(rx, ry, rz)
    for pts, fcs in wrl_face_shapes(wrl_path):
        tp = []
        for x, y, z in pts:
            p = [x * sx, y * sy, z * sz]
            for i, j, c, s in turns:
                p[i], p[j] = p[i] * c - p[j] * s, p[i] * s + p[j] * c
            tp.append((p[0] + ox, -(p[1] + oy), p[2] + oz))
        for f in fcs:
            vs = [tp[i] for i in f if i < len(tp)]
            if len(vs) >= 3 and max(v[2] for v in vs) > min_z:
                faces.append([(v[0], v[1]) for v in vs])
    return faces


def model_footprint_pts(model, wrl_path, min_z=0.05):
    """3D modelin KART ÜSTÜNDE kalan köşe noktalarının footprint düzlemindeki izdüşümü (model_footprint_bbox ile aynı dönüşüm; yalnız
    sınır kutusu değil gerçek silüet için). Kart altında kalan bacak uçları alınmaz. Dönüş: [(x, y), ...]."""
    (sx, sy, sz), (rx, ry, rz), (ox, oy, oz) = _model_xf(model)
    out = []
    for shp in wrl_shapes(wrl_path):
        for x, y, z in shp:
            p = [x * sx, y * sy, z * sz]
            for ax, deg in ((0, rx), (1, ry), (2, rz)):
                a = math.radians(-deg)
                c, s = math.cos(a), math.sin(a)
                i, j = [(1, 2), (2, 0), (0, 1)][ax]
                p[i], p[j] = p[i] * c - p[j] * s, p[i] * s + p[j] * c
            if p[2] + oz > min_z:
                out.append((p[0] + ox, -(p[1] + oy)))
    return out


BIG_MODEL_FACES = 100_000        # bundan ayrıntılı modellerde silüetten önce yinelenen / alansız yüzler atılır


def _slim_faces(faces, grid=0.01):
    """İzdüşümü aynı olan (üst-alt) ve 0,01 mm ızgarada alanı sıfır kalan (dikey) yüzleri atar. 208 bacaklı LQFP'de yüzlerin
    altıda beşi böyleydi; silüet farkı en çok 0,01 mm kalınlığında."""
    seen, out = set(), []
    for f in faces:
        q = [(round(x / grid), round(y / grid)) for x, y in f]
        key = frozenset(q)
        if len(key) < 3 or key in seen:
            continue
        seen.add(key)
        if sum(q[i - 1][0] * q[i][1] - q[i][0] * q[i - 1][1] for i in range(len(q))):
            out.append(f)
    return out


PARALLEL_FACES = 20_000          # bundan ayrıntılı modelde silüet çekirdeklere bölünür


def _union_parallel(faces):
    """Yüzleri konuma göre dilimleyip alt işlemlerde birleştirir; havuz yoksa ya da bozulursa None."""
    executor = pool.get()
    if executor is None:
        return None
    ordered = sorted(faces, key=lambda f: (round(f[0][0]), f[0][1]))           # komşu yüzler aynı dilime
    size = len(ordered) // (2 * pool.workers()) + 1
    try:
        parts = executor.map(pool.union_faces, [ordered[i:i + size] for i in range(0, len(ordered), size)], timeout=pool.TIMEOUT)
        return [p for p in parts if not p.is_empty]
    except Exception:  # noqa
        log_error(traceback.format_exc())
        pool.fail()
        return None


def _faces_silhouette(G, faces):
    """Yüz çokgenlerinin birleşimi: modelin gerçek izdüşümü (iç delikler boşluk kalır). Çok yüz olduğundan shapely 2'nin toplu birleşimi
    kullanılır; dikişler 0,02 mm kapatılır. Dönüş: Polygon (delikli olabilir) ya da None."""
    import shapely
    if len(faces) > BIG_MODEL_FACES:
        faces = _slim_faces(faces)
    parts = _union_parallel(faces) if len(faces) >= PARALLEL_FACES else None
    if parts is None:
        polys = []
        for f in faces:
            p = G.Polygon(f)
            if not p.is_valid:
                p = p.buffer(0)
            if p.area > 1e-9:
                polys.append(p)
        parts = polys
    if not parts:
        return None
    u = shapely.union_all(parts).buffer(0.02, join_style=2).buffer(-0.02, join_style=2)
    if u.geom_type == "MultiPolygon":
        u = max(u.geoms, key=lambda x: x.area) if sum(x.area for x in u.geoms) < 1.05 * max(x.area for x in u.geoms) \
            else u.buffer(0.3, join_style=2).buffer(-0.3, join_style=2)
    return u if u.geom_type == "Polygon" and u.area > 1e-6 else None


SIL_SIMPLIFY = 0.005            # mm: daha büyüğü küçük basamakların tek köşesini atıp düz kenarı eğriltiyordu (C_0805, 0,04 mm)
MODEL_HOLE_MIN_AREA = 3.0       # mm²: bundan büyük iç boşluklar delik sayılır (montaj deliği); küçük terminal delikleri silk'e girmez


def _model_holes(G, sil):
    """Silüetin iç boşlukları (modelin içinden geçen delikler): [Polygon, ...]."""
    if sil is None or sil.geom_type != "Polygon":
        return []
    holes = [G.Polygon(r) for r in sil.interiors]
    return [h for h in holes if h.area >= MODEL_HOLE_MIN_AREA]


def _model_silhouette(G, pts):
    """Model silüeti: pts düz nokta listesi, şekil başına nokta listeleri ya da {"groups": ..., "faces": ...} olabilir (faces varsa
    yüz tabanlı, delikli silüet; yoksa ya da başarısızsa gruplardan). Şekil başına dışbükey örtülerin birleşimi alınır
    (tek bir konkav örtü, noktaları seyrek silindirik gövdelerde 'kum saati' çıkarıyordu); küçük boşluklar kapatılır."""
    if isinstance(pts, dict):
        faces = pts.get("faces")
        if faces:
            try:
                u = _faces_silhouette(G, faces)
            except Exception:  # noqa
                log_error(traceback.format_exc())
                u = None
            if u is not None:
                return u
        pts = pts.get("groups")
    if not pts:
        return None
    groups = pts if isinstance(pts[0], (list, tuple)) and pts[0] and isinstance(pts[0][0], (list, tuple)) else [pts]
    hulls = []
    for grp in groups:
        if len(grp) >= 3:
            h = G.MultiPoint(grp).convex_hull
            if h.geom_type == "Polygon" and h.area > 1e-6:
                hulls.append(h)
    if not hulls:
        return None
    from shapely.ops import unary_union
    u = unary_union(hulls)
    u = u.buffer(0.05, join_style=2).buffer(-0.05, join_style=2)
    if u.geom_type == "MultiPolygon":                      # kopuk parçalar (örn. yalnız bacaklar): dışbükey örtüyle birleştirilir
        u = u.convex_hull
    return u if u.geom_type == "Polygon" and u.area > 1e-6 else None


def fp_geometry(text):
    """Footprint metninden: pad kutuları, gövde/silkscreen/courtyard şekilleri, attr, model düğümleri."""
    root = parse_sexpr(text)
    g = {"root": root, "pads": [], "pad_types": [], "body": [], "silk": [], "crt": [], "crt_nodes": [], "silk_nodes": [], "body_nodes": [],
         "attr": None, "attr_node": None, "models": [], "shapes": [], "pad_nodes": []}
    for c in root:
        if not isinstance(c, list) or not c:
            continue
        k = c[0]
        if k == "pad" and len(c) > 2:
            g["pad_nodes"].append(c)
            pts = _pad_outline(c)
            if pts:
                g["pads"].append(pts)
            g["pad_types"].append(str(c[2]))
        elif k in ("fp_line", "fp_rect", "fp_circle", "fp_arc", "fp_poly", "fp_curve"):
            lay, pts = _layer(c), _shape_pts(c)
            cls = "crt" if lay in CRT_LAYERS else "body" if lay in BODY_LAYERS else "silk" if lay in SILK_LAYERS else ""
            if cls and pts:
                closed = k in ("fp_rect", "fp_poly")
                if k == "fp_rect":
                    a, b = pts[0], pts[1]
                    pts = [a, (b[0], a[1]), b, (a[0], b[1])]
                g["shapes"].append((cls, "oval" if k == "fp_circle" else "line", pts, closed))
            if lay in CRT_LAYERS:
                g["crt"] += pts
                g["crt_nodes"].append(c)
            elif lay in BODY_LAYERS:
                g["body"] += pts
                g["body_nodes"].append(c)
            elif lay in SILK_LAYERS:
                g["silk"] += pts
                g["silk_nodes"].append(c)
        elif k == "attr":
            g["attr"], g["attr_node"] = [str(x) for x in c[1:]], c
        elif k == "model" and len(c) > 1:
            g["models"].append(c)
    return g


ATTR_TYPES = ("smd", "through_hole")
ATTR_FLAG_NAMES = ("board_only", "exclude_from_pos_files", "exclude_from_bom", "allow_missing_courtyard", "dnp")


def compose_attr(kind, flags, current):
    """(attr ...) içeriği: tür ('smd' | 'through_hole' | ''), istenen bayraklar; tanınmayan sözcükler (ör. allow_soldermask_bridges)
    korunur. flags=ATTR_FLAG_NAMES verilirse mevcut bayraklar olduğu gibi kalır, yalnız tür değişir."""
    current = list(current or [])
    if flags is ATTR_FLAG_NAMES:
        flags = [f for f in current if f in ATTR_FLAG_NAMES]
    other = [x for x in current if x not in ATTR_TYPES and x not in ATTR_FLAG_NAMES and not (x == "virtual" and kind)]
    return " ".join(([kind] if kind else []) + [f for f in ATTR_FLAG_NAMES if f in flags] + other)


def expected_attr(pad_types):
    """Pad türlerinden beklenen attr: delikli pad varsa through_hole, yalnız smd varsa smd."""
    if "thru_hole" in pad_types:
        return "through_hole"
    if "smd" in pad_types:
        return "smd"
    return ""


def _round_out(b, grid=0.01):
    f = lambda v, up: (math.ceil if up else math.floor)(round(v / grid, 6)) * grid   # noqa: E731
    return (round(f(b[0], False), 2), round(f(b[1], False), 2), round(f(b[2], True), 2), round(f(b[3], True), 2))


# Kart yoğunluğu profilleri (V7.8): IPC-7351 yoğunluk seviyelerine yakın paylar (mm).
# pay = (küçük: en büyük kenar < 1,6 mm, normal, büyük: konnektör / kutu kondansatör / kristal / BGA / kenar ≥ 10 mm)
DENSITIES = [
    ("seyrek", "Seyrek – el dizgisi", "rect", (0.25, 0.50, 1.00)),
    ("orta", "Orta", "contour", (0.15, 0.25, 0.50)),
    ("siki", "Sıkı – makine dizgisi", "contour", (0.10, 0.15, 0.25)),
]
DENSITY_KEYS = [d[0] for d in DENSITIES]


def part_class(fp_name, desc, size):
    """'kucuk' | 'normal' | 'buyuk' (pay tablosundaki sütun)."""
    t = f"{fp_name} {desc}".upper()
    if re.search(r"BGA|CONN|USB|HDR|HEADER|PINHEADER|JST|TERMINAL|SOCKET|CRYSTAL|XTAL|OSC|CP_ELEC|CAP[-_ ]SMD_BD|"
                 r"CAP[-_ ]TH_BD|ELEC|ALUM", t) or (size and max(size) >= 10):
        return "buyuk"
    if size and max(size) < 1.6:
        return "kucuk"
    return "normal"


def density_clearance(key, cls):
    d = next(x for x in DENSITIES if x[0] == key)
    return d[3][("kucuk", "normal", "buyuk").index(cls)]


def _shapely():
    try:
        from shapely import geometry, ops
        return geometry, ops
    except Exception:  # noqa
        return None


def _ring_gaps(segs):
    """Courtyard çizgilerinde her uç noktanın en yakın başka uca uzaklığından en büyüğü (mm)."""
    ends = [(i, p) for i, s in enumerate(segs) for p in s]
    gap = 0.0
    for i, p in ends:
        d = min((math.dist(p, q) for j, q in ends if j != i), default=0.0)
        gap = max(gap, d)
    return gap


def _old_polygon(G, O, g, join=0.01):
    """Mevcut courtyard şekillerinden kapalı alan (uçları 'join' mm'ye kadar birleştirerek). Yoksa None."""
    polys, lines = [], []
    for cls, kind, pts, closed in g["shapes"]:
        if cls != "crt":
            continue
        if kind == "oval":
            c = ((pts[0][0] + pts[1][0]) / 2, (pts[0][1] + pts[1][1]) / 2)
            polys.append(G.Point(c).buffer((pts[1][0] - pts[0][0]) / 2))
        elif closed and len(pts) > 2:
            polys.append(G.Polygon(pts).buffer(0))
        elif len(pts) > 1:
            lines.append(G.LineString(pts))
    if lines:
        merged = O.unary_union([ln.buffer(join, cap_style=1) for ln in lines])
        for part in getattr(merged, "geoms", [merged]):
            for ring in part.interiors:
                polys.append(G.Polygon(ring).buffer(join))         # çizgi merkezine geri büyüt
    polys = [p for p in polys if p.area > 1e-6]
    if not polys:
        return None
    u = O.unary_union(polys)
    return max(getattr(u, "geoms", [u]), key=lambda p: p.area)


def _body_geometry(G, O, g, model_bb=None):
    """Yüzeye değen gövde: gövde katmanlarındaki kapalı şekiller + kapalı alan oluşturan çizgiler;
    bunların dışında kalan gövde noktaları varsa dışbükey örtü eklenir. Gövde çizimi yoksa silkscreen, o da
    yoksa hizalı 3D modelin izdüşümü kullanılır."""
    from shapely.prepared import prep

    def collect(cls):
        polys, lines, pts_all = [], [], []
        for c, kind, pts, closed in g["shapes"]:
            if c != cls:
                continue
            pts_all += pts
            if kind == "oval":
                rad = (pts[1][0] - pts[0][0]) / 2
                if rad < 0.3:                                # küçük işaret daireleri (kutup / pin 1) gövde değil
                    pts_all = pts_all[:-len(pts)]
                    continue
                ctr = ((pts[0][0] + pts[1][0]) / 2, (pts[0][1] + pts[1][1]) / 2)
                polys.append(G.Point(ctr).buffer(rad))
            elif closed and len(pts) > 2:
                polys.append(G.Polygon(pts).buffer(0))
            elif len(pts) > 1:
                lines.append(G.LineString(pts))
        if lines:
            polys += list(O.polygonize(O.unary_union(lines)))
        polys = [p for p in polys if p.area > 1e-6]
        geo = O.unary_union(polys) if polys else None
        if pts_all:
            if geo is None:
                outside = len(pts_all)
            else:                          # büyütme BİR kez (her noktada yeniden yapmak 144 pad'li parçada saniyeler yiyordu)
                grown = prep(geo.buffer(0.02))
                outside = sum(not grown.contains(G.Point(p)) for p in pts_all)
            if outside >= 3:
                hull = G.MultiPoint(pts_all).convex_hull
                geo = hull if geo is None else O.unary_union([geo, hull])
        return geo if geo is not None and geo.area > 1e-6 else None
    body = collect("body")
    src = "gövde"
    if body is None:
        body, src = collect("silk"), "silkscreen"
    if model_bb is not None and (hasattr(model_bb, "bounds") or model_bb):
        mb = model_bb if hasattr(model_bb, "bounds") else G.box(*model_bb)
        if body is None:
            body, src = mb, "3D model"
        elif any(d > 0.3 for d in (body.bounds[0] - mb.bounds[0], body.bounds[1] - mb.bounds[1],
                                    mb.bounds[2] - body.bounds[2], mb.bounds[3] - body.bounds[3])):
            body = O.unary_union([body, mb])                 # model gövde çiziminden belirgin büyük: model de eklenir
            src += " + 3D model"
    return body, src


def _snap_ring(G, poly, grid=0.01, simplify=0.005):
    """Çokgeni sadeleştirip 0,01 mm ızgaraya oturtur, gereksiz noktaları atar. Dönüş: nokta listesi (kapalı değil)."""
    poly = G.Polygon(poly.exterior).simplify(simplify, preserve_topology=True)
    pts, out = [(round(x / grid) * grid, round(y / grid) * grid) for x, y in poly.exterior.coords[:-1]], []
    for p in pts:
        p = (round(p[0], 2), round(p[1], 2))
        if not out or p != out[-1]:
            out.append(p)
    if len(out) > 1 and out[0] == out[-1]:
        out.pop()
    clean = []                                               # aynı doğru üzerindeki ara noktalar
    n = len(out)
    for i in range(n):
        a, b, c = out[i - 1], out[i], out[(i + 1) % n]
        if abs((b[0] - a[0]) * (c[1] - b[1]) - (b[1] - a[1]) * (c[0] - b[0])) > 1e-9:
            clean.append(b)
    return clean


def _rect_ring(b):
    return [(b[0], b[1]), (b[2], b[1]), (b[2], b[3]), (b[0], b[3])]


def _model_matches_drawing(model_bb, silk_bb, pads_bb, tol=0.5):
    """Gövdesi pad'lerin yanına taşan parçalar (yan yatan LED, kondansatör, konnektör): model, silkscreen çizimi + pad'lerin içinde
    kalıyor ve çizimin her iki yönde en az %70'ini kaplıyorsa hizalıdır."""
    if not silk_bb:
        return False
    if not _contains(_grow(_bunion(silk_bb, pads_bb), tol), model_bb):
        return False
    for lo, hi in ((0, 2), (1, 3)):
        overlap = min(model_bb[hi], silk_bb[hi]) - max(model_bb[lo], silk_bb[lo])
        if overlap < 0.7 * (silk_bb[hi] - silk_bb[lo]):
            return False
    return True


CRT_FLATTEN = 0.35          # mm: dikdörtgene bundan sığ girintisi olan kontur düz dikdörtgen yazılır


def _flatten_small_steps(G, u):
    """Kontur neredeyse dikdörtgense (alanın %90'ı ve her girinti CRT_FLATTEN'den sığ) sınır dikdörtgeni; değilse aynen.
    Daire ve L/T biçimleri bu koşula girmez."""
    box = G.box(*u.bounds)
    if u.area >= 0.9 * box.area and box.difference(u.buffer(CRT_FLATTEN)).is_empty:
        return box
    return u


def model_alignment(g, model_bbox3):
    """3D model footprint'in üstünde mi: (model kutusu, hizalı mı, not). Courtyard hesabı gerektirmez."""
    pads_bb = _bbox([p for pad in g["pads"] for p in pad])
    body_bb, silk_bb = _bbox(g["body"]), _bbox(g["silk"])
    ref = _bunion(pads_bb, body_bb)
    model_bb, model_ok, note = None, False, ""
    if model_bbox3 and g["models"] and ref:
        model_bb = model_footprint_bbox(g["models"][0], model_bbox3)
        mw, mh = model_bb[2] - model_bb[0], model_bb[3] - model_bb[1]
        rw, rh = ref[2] - ref[0], ref[3] - ref[1]
        mcx, mcy = (model_bb[0] + model_bb[2]) / 2, (model_bb[1] + model_bb[3]) / 2
        # Hizalı sayılır: merkez pad+gövde merkezine yakın (kenarın %15'i, en az 0,3 mm) ve ölçü makul
        inside = (abs(mcx - (ref[0] + ref[2]) / 2) <= max(0.3, 0.15 * rw) and
                  abs(mcy - (ref[1] + ref[3]) / 2) <= max(0.3, 0.15 * rh))
        sane = mw <= 2 * rw + 2 and mh <= 2 * rh + 2
        model_ok = (inside and sane) or _model_matches_drawing(model_bb, silk_bb, pads_bb)
        if not model_ok:
            note = ("3D model pad'lerin üzerinde değil (hizasız)" if not inside
                    else "3D model pad/gövde ölçüsünden çok büyük")
    elif model_bbox3 is None and g["models"]:
        note = "3D model okunamadı"
    return model_bb, model_ok, note


def pad_shapes(g):
    """(pad örtüleri, birleşimleri): footprint başına BİR kez kurulur (900 pad'de her adımda baştan kurmak saniyeler yiyordu)."""
    if "_pad_shapes" not in g:
        import shapely
        hulls = [shapely.convex_hull(shapely.multipoints(p)) for p in g["pads"] if len(p) > 2]
        g["_pad_shapes"] = (hulls, shapely.union_all(hulls) if hulls else None)
    return g["_pad_shapes"]


def analyze_courtyard(text, model_bbox3=None, desc="", fp_name="", model_pts=None, model_only=False):
    """Gelen courtyard'ı değerlendirir ve üç kart yoğunluğu için öneri üretir (V7.8).
    Önerinin temeli yüzeye değen yapı: pad'ler (gerçek şekliyle) + gövde tabanı (gövde katmanları; bacaklar dahil)
    + gerekirse hizalı 3D model. Seyrek = dikdörtgen, orta/sıkı = kontur (shapely gerekir; yoksa dikdörtgen).
    Dönüş: status ('ok' | 'yok' | 'açık' | 'küçük' | 'büyük'), props {yoğunluk: öneri}, old, new, clearance, ..."""
    g = fp_geometry(text)
    pads_bb = _bbox([p for pad in g["pads"] for p in pad])
    body_bb, silk_bb, old = _bbox(g["body"]), _bbox(g["silk"]), _bbox(g["crt"])
    ref = _bunion(pads_bb, body_bb)
    model_bb, model_ok, note = model_alignment(g, model_bbox3)
    r = {"old": old, "new": None, "clearance": 0.0, "pads_bb": pads_bb, "body_bb": body_bb, "silk_bb": silk_bb,
         "model_bb": model_bb, "model_ok": model_ok, "model_note": note, "status": "ok", "props": {},
         "attr_old": " ".join(g["attr"]) if g["attr"] else "", "attr_new": "", "geo": g, "gap": 0.0,
         "min_pay": None, "contour": False, "body_src": "", "cls": "normal"}
    exp = expected_attr(g["pad_types"])
    cur = (g["attr"] or [""])[0]
    if exp and cur != exp and cur != "virtual":
        r["attr_new"] = compose_attr(exp, ATTR_FLAG_NAMES, g["attr"])
    crt_segs = [s[2] for s in g["shapes"] if s[0] == "crt" and s[1] == "line" and not s[3] and len(s[2]) == 2]
    r["gap"] = _ring_gaps(crt_segs) if crt_segs else 0.0
    mb = model_bb if model_ok else None
    sh = _shapely()
    if sh:
        G, O = sh
        # Pad'ler dikdörtgen sınırlarıyla (döndürme dahil): oval/daire uçlarının yuvarlağı konturu tırtıklı yapmasın
        pads = list(pad_shapes(g)[0])
        sil = _model_silhouette(G, model_pts) if (mb and model_pts) else None      # hizalı model: kutu değil gerçek silüeti
        if sil is not None:
            sil = sil.simplify(SIL_SIMPLIFY, preserve_topology=True)  # silüet düğüm sayısı courtyard'ı gürültülü yapmasın
        r["model_geo"] = sil
        r["model_holes"] = _model_holes(G, sil)
        drawing_body, _src = _body_geometry(G, O, g, None)          # footprint'in KENDİ gövde/silk çizimi (modelsiz)
        if sil is not None:
            body, r["body_src"] = sil, "3D model" + (" (yalnız)" if model_only else "")     # courtyard yalnız fiziksel modelden: çizim/yorum katmanları girmez
        else:
            body, r["body_src"] = _body_geometry(G, O, g, sil if sil is not None else mb)
        r["body_poly"] = body
        r["model_diff"] = _model_vs_drawing(G, O, pads, sil, drawing_body) if (sil is not None and drawing_body is not None) else None
        parts = [x for x in pads + [body] if x is not None and x.area > 1e-6]
        if not parts:
            return r
        phys = O.unary_union(parts)
        # Kapama: pin araları gibi 1 mm'den dar girintiler doldurulur (courtyard her pine girmesin)
        closed = phys.buffer(0.5, join_style=2, mitre_limit=2.0).buffer(-0.5, join_style=2, mitre_limit=2.0)
        closed = O.unary_union([closed, phys])
        bx0, by0, bx1, by1 = (body or phys).bounds
        r["cls"] = cls = part_class(fp_name, desc, (bx1 - bx0, by1 - by0))
        for key, label, kind, _ in DENSITIES:
            cl = density_clearance(key, cls)
            if kind == "rect":
                b = _round_out(_grow(phys.bounds, cl))
                ring = _rect_ring(b)
            else:
                u = closed.buffer(cl + 0.02, join_style=2, mitre_limit=2.0)
                if u.geom_type != "Polygon":
                    u = u.convex_hull
                if key != "siki":                    # küçük girinti çıkıntılar yalnız sıkı yerleşimde korunur
                    u = _flatten_small_steps(G, u)
                ring = _snap_ring(G, u, simplify=0.015)
            poly = G.Polygon(ring)
            r["props"][key] = {"label": label, "kind": kind, "cl": cl, "pts": ring, "bbox": poly.bounds,
                               "area": poly.area}
        r["contour"] = True
        oldp = _old_polygon(G, O, g, join=0.02) if g["crt"] else None
        if oldp is not None:
            r["min_pay"] = oldp.exterior.distance(phys) if oldp.buffer(0.01).contains(phys) else -1.0
        tight = density_clearance("siki", cls)
        if not g["crt"]:
            r["status"] = "yok"
        elif oldp is None or r["gap"] > 0.02:
            r["status"] = "açık"
        elif r["min_pay"] < tight - 0.02:
            r["status"] = "küçük"
        elif any(abs(a - b) > 1.0 for a, b in zip(oldp.bounds, r["props"]["seyrek"]["bbox"])) and \
                (oldp.bounds[2] - oldp.bounds[0]) * (oldp.bounds[3] - oldp.bounds[1]) > \
                1.3 * r["props"]["seyrek"]["area"]:
            r["status"] = "büyük"
    else:                                                    # shapely yok: dikdörtgen kutularla
        phys_bb = _bunion(ref, mb)
        if not phys_bb:
            return r
        size = (phys_bb[2] - phys_bb[0], phys_bb[3] - phys_bb[1])
        r["cls"] = cls = part_class(fp_name, desc, size if not body_bb else
                                    (body_bb[2] - body_bb[0], body_bb[3] - body_bb[1]))
        for key, label, kind, _ in DENSITIES:
            cl = density_clearance(key, cls)
            b = _round_out(_grow(phys_bb, cl))
            r["props"][key] = {"label": label, "kind": "rect", "cl": cl, "pts": _rect_ring(b), "bbox": b,
                               "area": (b[2] - b[0]) * (b[3] - b[1])}
        tight = density_clearance("siki", cls)
        if not old:
            r["status"] = "yok"
        elif r["gap"] > 0.02:
            r["status"] = "açık"
        elif not _contains(old, _grow(phys_bb, tight - 0.02)):
            r["status"] = "küçük"
        elif max(abs(n - o) for n, o in zip(r["props"]["seyrek"]["bbox"], old)) > 1.0 and \
                (old[2] - old[0]) * (old[3] - old[1]) > 1.3 * r["props"]["seyrek"]["area"]:
            r["status"] = "büyük"
    d = r["props"]["orta"]
    r["new"], r["clearance"] = _round_out(d["bbox"]), d["cl"]
    try:
        r["silk"] = analyze_silk(g, r)
        r["silk_prop"] = propose_silk_outline(g, r)
    except Exception:  # noqa  (silk denetimi courtyard sonucunu bozmasın)
        log_error(traceback.format_exc())
    return r


SILK_WIDTH = 0.12        # önerilen silkscreen çizgi kalınlığı (mm)
SILK_MIN_GAP = 0.10      # silkscreen kenarı ile pad bakırı arası: bunun altı sorun sayılır
SILK_GAP = 0.15          # temizlerken / önerirken hedef boşluk


def _silk_geom(G, node):
    """Silk düğümünün çizgi geometrisi (kapalı şekillerde dış hat) ve kalınlığı."""
    k = node[0]
    w = next((float(x[1]) for x in node if is_node(x, "width") and len(x) > 1), None)
    if w is None:
        st = next((x for x in node if is_node(x, "stroke")), None)
        w = next((float(x[1]) for x in (st or []) if is_node(x, "width") and len(x) > 1), 0.12)
    if k == "fp_circle":
        c, e = _xy(node, "center"), _xy(node, "end")
        if c and e:
            return G.Point(c).buffer(math.hypot(e[0] - c[0], e[1] - c[1])).exterior, w
        return None, w
    pts = _shape_pts(node)
    if k == "fp_line" and len(pts) >= 2:
        return G.LineString(pts[:2]), w
    if k in ("fp_rect", "fp_poly") and len(pts) >= 3:
        return G.Polygon(pts).buffer(0).exterior, w
    if len(pts) >= 2:
        return G.LineString(pts), w
    return None, w


MODEL_DIFF_TOL = 0.30        # mm: modelle çizim arasında bu kadar fark normal sayılır
MODEL_DIFF_RATIO = 0.10      # tolerans dışında kalan alan, ilgili şeklin alanının bu oranını geçerse çelişki


def _model_vs_drawing(G, O, pads, sil, drawing_body):
    """3D modelin kart üstündeki silüeti ile footprint'in kendi gövde çizimi uyuşuyor mu? Pad'ler iki tarafa da eklenir (bacaklar pad'e
    iner). Çelişki: model çizimin dışına (ya da çizim modelin dışına) tolerans ötesinde ve belirgin alanda taşıyorsa.
    Dönüş: {"differs", "model_out", "drawing_out", "model_bbox", "drawing_bbox"}."""
    padu = O.unary_union(pads) if pads else None
    m_ref = O.unary_union([sil, padu]) if padu is not None else sil
    d_ref = O.unary_union([drawing_body, padu]) if padu is not None else drawing_body
    m_out = sil.difference(d_ref.buffer(MODEL_DIFF_TOL, join_style=2)).area
    d_out = drawing_body.difference(m_ref.buffer(MODEL_DIFF_TOL, join_style=2)).area
    ratio_m, ratio_d = m_out / max(sil.area, 1e-6), d_out / max(drawing_body.area, 1e-6)
    return {"differs": ratio_m > MODEL_DIFF_RATIO or ratio_d > MODEL_DIFF_RATIO, "model_out": ratio_m, "drawing_out": ratio_d,
            "model_bbox": sil.bounds, "drawing_bbox": drawing_body.bounds}


FAB_WIDTH = 0.1             # F.Fab çizgi kalınlığı (mm)


def _pin1_chamfer(G, g, ring):
    """F.Fab dış hattının pad 1'e en yakın köşesine pah (KLC: 1 mm ya da gövdenin %25'i, küçük olan). Yönsüz çip R/C/L'de,
    pad 1 yoksa ya da o köşede gövde yoksa (yuvarlak gövde) hat aynen döner. ring: kapalı nokta dizisi."""
    name = str(g["root"][1]).split(":")[-1] if len(g["root"]) > 1 else ""
    if len(g["pads"]) == 2 and re.match(r"[RCL]_?\d{4}(?!\d)", name):
        return ring
    pad = next((p for p in g["pad_nodes"] if str(p[1]).strip('"') == "1"), None)
    at = next((x for x in (pad or []) if is_node(x, "at") and len(x) > 2), None)
    if at is None:
        return ring
    body = G.Polygon(ring).buffer(0)
    x0, y0, x1, y1 = body.bounds
    px, py = float(at[1]), float(at[2])
    cx, cy = min(((x, y) for x in (x0, x1) for y in (y0, y1)), key=lambda c: math.hypot(c[0] - px, c[1] - py))
    size = min(1.0, 0.25 * min(x1 - x0, y1 - y0))
    cut = G.Polygon([(cx, cy), (cx + (size if cx == x0 else -size), cy), (cx, cy + (size if cy == y0 else -size))])
    new = body.difference(cut)
    if new.geom_type != "Polygon" or body.area - new.area < 0.3 * cut.area:
        return ring
    return list(new.simplify(SIL_SIMPLIFY).exterior.coords)


REF_TEXT_MIN, REF_TEXT_MAX = 0.25, 1.0       # mm: KiCad'in resmî footprint'lerindeki sınırlar


def fab_reference_layout(bounds):
    """F.Fab'daki ${REFERENCE} yazısı: (x, y, açı, boy, kalınlık). Gövdeye göre boy (0402: 0,25; 0603: 0,4; 0805: 0,5; en çok 1);
    0,25 mm'de sığmıyorsa (0201, 01005) gövdenin üstüne yazılır. bounds: gövde sınır kutusu."""
    x0, y0, x1, y1 = bounds
    w, h = x1 - x0, y1 - y0
    long_side, short_side = max(w, h), min(w, h)
    size = math.floor(min(REF_TEXT_MAX, short_side / 2, long_side / 4) / 0.05 + 1e-6) * 0.05
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    if size >= REF_TEXT_MIN - 1e-9:
        angle = 90 if h > w else 0
    else:
        size, angle, cy = REF_TEXT_MIN, 0, y0 - (REF_TEXT_MIN / 2 + 0.4)
    return round(cx, 3), round(cy, 3), angle, round(size, 2), round(size * 0.15 + 1e-9, 2)


def _fab_reference_nodes(root):
    return [n for n in root if is_node(n, "fp_text") and len(n) > 2 and "${REFERENCE}" in str(n[2]) and _layer(n) == "F.Fab"]


def set_fab_reference(text, bounds):
    """F.Fab'daki ${REFERENCE} yazısını gövdeye göre yeniden yazar; yoksa ekler. Diğer yazılara dokunmaz."""
    root = parse_sexpr(text)
    old5 = str(root[0]) == "module"
    nodes = _fab_reference_nodes(root)
    if nodes:
        text = _cut_spans(text, nodes)
    x, y, angle, size, thick = fab_reference_layout(bounds)
    at = f"{_fmt(x)} {_fmt(y)}" + (f" {angle}" if angle else "")
    name, layer = ("${REFERENCE}", "F.Fab") if old5 else ('"${REFERENCE}"', '"F.Fab"')
    node = (f"  (fp_text user {name} (at {at}) (layer {layer})\n"
            f"    (effects (font (size {size:g} {size:g}) (thickness {thick:g})))\n  )\n")
    end = text.rstrip().rfind(")")
    text = text[:end].rstrip() + "\n" + node + text[end:]
    parse_sexpr(text)
    return text


def apply_model_drawings(text, r):
    """Modele göre yenileme (kullanıcı onayıyla): courtyard apply_courtyard ile yazıldıktan SONRA çağrılır. Gelen gövde/yorum
    (F.Fab, Cmts.User, Dwgs.User) ve silkscreen şekilleri silinir (yazılar kalır); yerine modelden F.Fab dış hattı, pad'lerden uzak
    silkscreen dış hattı yazılır."""
    sh = _shapely()
    sil = r.get("model_geo")
    if not sh or sil is None:
        return text
    G, O = sh
    g = fp_geometry(text)
    old5 = str(g["root"][0]) == "module"
    cut = list(g["body_nodes"]) + list(g["silk_nodes"])
    layer_silk = _layer(g["silk_nodes"][0]) if g["silk_nodes"] else "F.SilkS"
    layer_fab = "F.Fab"
    r2 = dict(r, geo=g, body_poly=sil)
    prop = propose_silk_outline(g, r2)
    add = []
    ring = list(G.Polygon(sil.exterior).simplify(SIL_SIMPLIFY, preserve_topology=True).exterior.coords)
    xy =" ".join(f"(xy {_fmt(x)} {_fmt(y)})" for x, y in ring[:-1])                   # yorum katmanı: EasyEDA'daki gibi İÇİ DOLU gövde çokgeni
    if old5:
        add.append(f"  (fp_poly (pts {xy}) (layer Cmts.User) (width 0.15))\n")
    else:
        add.append(f'  (fp_poly (pts {xy}) (stroke (width 0.15) (type solid)) (fill solid) (layer "Cmts.User"))\n')
    ftail = _silk_tail(old5, layer_fab, _fmt(FAB_WIDTH))              # montaj çizimi: modelin dış hattı (KLC F5.2)
    fab = _pin1_chamfer(G, g, ring)
    for a, b in zip(fab[:-1], fab[1:]):
        add.append(f"  (fp_line (start {_fmt(a[0])} {_fmt(a[1])}) (end {_fmt(b[0])} {_fmt(b[1])}) {ftail})\n")
    if prop:
        stail = _silk_tail(old5, layer_silk, _fmt(SILK_WIDTH))
        for a, b in prop["segs"]:
            add.append(f"  (fp_line (start {_fmt(a[0])} {_fmt(a[1])}) (end {_fmt(b[0])} {_fmt(b[1])}) {stail})\n")
        for c, rad in prop["circles"]:
            add.append(f"  (fp_circle (center {_fmt(c[0])} {_fmt(c[1])}) (end {_fmt(c[0] + rad)} {_fmt(c[1])}) {stail})\n")
    text = _cut_spans(text, cut) if cut else text
    end = text.rstrip().rfind(")")
    text = text[:end].rstrip() + "\n" + "".join(add) + text[end:]
    parse_sexpr(text)
    return set_fab_reference(text, sil.bounds)


def preview_primitives(r, mode, density="orta"):
    """İki çizimi (EasyEDA'dan GELEN / ki-supply ÖNERİSİ) yan yana göstermek için çizim ilkelleri (footprint koordinatı, y aşağı).
    mode: 'incoming' (gelen gövde/yorum, silk, courtyard) | 'proposal' (modelden: içi dolu yorum, silk, seçili yoğunluk courtyard'ı).
    Dönüş: {"polys": [(nokta listesi, dolgu rengi adı | None, çizgi rengi adı | None)], "lines": [(a, b, renk adı)],
    "circles": [(merkez, yarıçap, renk adı)]}. Renk adları: pad, cmts, body, silk, crt_old, crt_new. Çizim sırası: polys, lines, circles."""
    g = r["geo"]
    out = {"polys": [], "lines": [], "circles": []}
    tags = {"polys": [], "lines": [], "circles": []}               # her ilkelin katmanı (gösterip gizlemek için), aynı sırada
    colours = {"F.Fab": "fab", "Cmts.User": "body", "Dwgs.User": "dwgs"}

    def tag(layer):
        for key in tags:
            tags[key] += [layer] * (len(out[key]) - len(tags[key]))

    def add(node, color):
        pts = _shape_pts(node)
        k = node[0]
        if k == "fp_line" and len(pts) >= 2:
            out["lines"].append((pts[0], pts[1], color))
        elif k == "fp_circle" and len(pts) == 2:
            c = ((pts[0][0] + pts[1][0]) / 2, (pts[0][1] + pts[1][1]) / 2)
            out["circles"].append((c, (pts[1][0] - pts[0][0]) / 2, color))
        elif k in ("fp_poly", "fp_rect") and len(pts) > 2:
            out["polys"].append((pts, "cmts" if color == "body" else None, color))
        elif len(pts) >= 2:
            out["lines"] += [(a, b, color) for a, b in zip(pts[:-1], pts[1:])]
    if mode == "incoming":
        for n in g["body_nodes"]:
            add(n, colours.get(_layer(n), "body"))
            tag(_layer(n))
        for n in g["silk_nodes"]:
            add(n, "silk")
            tag("F.SilkS")
        for n in g["crt_nodes"]:
            add(n, "crt_old")
            tag("F.CrtYd")
    else:
        sil = r.get("model_geo")
        if sil is not None:
            out["polys"].append((list(sil.exterior.coords)[:-1], "cmts", "body"))
            tag("Cmts.User")
        prop = r.get("silk_prop") or {}
        out["lines"] += [(a, b, "silk") for a, b in prop.get("segs", [])]
        out["circles"] += [(c, rad, "silk") for c, rad in prop.get("circles", [])]
        tag("F.SilkS")
        pr = (r.get("props") or {}).get(density)
        if pr:
            ring = pr["pts"]
            out["lines"] += [(a, b, "crt_new") for a, b in zip(ring, ring[1:] + ring[:1])]
    tag("F.CrtYd")
    pads = [(pts, "pad", None) for pts in (_pad_outline(n) for n in g["pad_nodes"]) if pts]
    holes = [h for h in (_pad_hole(n) for n in g["pad_nodes"]) if h]
    pads += [(ring, "hole", "pad") for ring, _label, _c in holes]
    under = [k for k, x in enumerate(out["polys"]) if x[1] == "cmts"]
    over = [k for k, x in enumerate(out["polys"]) if x[1] != "cmts"]
    names = [tags["polys"][k] for k in under] + ["pads"] * len(pads) + [tags["polys"][k] for k in over]
    out["polys"] = [out["polys"][k] for k in under] + pads + [out["polys"][k] for k in over]
    tags["polys"] = names
    out["layers"] = tags
    first = {}
    for _ring, label, centre in holes:                 # her delik ölçüsü bir kez yazılır
        first.setdefault(label, centre)
    out["texts"] = [(centre, label) for label, centre in first.items()]
    out["pins"] = []
    for node in g["pad_nodes"]:
        pts = _pad_pts(node)
        number = str(node[1]).strip('"') if len(node) > 1 else ""
        if number and len(pts) >= 4:
            b = _bbox(pts[:4])
            at = next(x for x in node if is_node(x, "at"))
            out["pins"].append(((float(at[1]), float(at[2])), number, min(b[2] - b[0], b[3] - b[1])))
    return out


def _pad_outline(pad):
    """Önizleme için pad'in gerçek dış hattı: yuvarlak ve oval pad'ler yuvarlak çizilir, diğerleri köşe noktalarıyla."""
    pts = _pad_pts(pad)
    shape = str(pad[3]) if len(pad) > 3 else ""
    if shape not in ("circle", "oval") or len(pts) != 4:
        return _bbox_ring(pts) if len(pts) > 4 else pts
    (ax, ay), (bx, by), (cx, cy), _ = pts
    mx, my = (ax + cx) / 2, (ay + cy) / 2
    w, h = math.hypot(bx - ax, by - ay), math.hypot(cx - bx, cy - by)
    ux, uy = (bx - ax) / (w or 1), (by - ay) / (w or 1)
    rad = min(w, h) / 2
    out = []
    for i in range(48):
        a = 2 * math.pi * i / 48
        x = rad * math.cos(a) + math.copysign(w / 2 - rad, math.cos(a))
        y = rad * math.sin(a) + math.copysign(h / 2 - rad, math.sin(a))
        out.append((mx + x * ux - y * uy, my + x * uy + y * ux))
    return out


def _pad_hole(pad):
    """Delikli pad'in deliği: (dış hat, yazı, merkez) ya da None."""
    drill = next((x for x in pad if is_node(x, "drill")), None)
    at = next((x for x in pad if is_node(x, "at") and len(x) > 2), None)
    if drill is None or at is None:
        return None
    words = [str(x) for x in drill[1:] if not isinstance(x, list)]
    oval = bool(words) and words[0] == "oval"
    nums = [float(x) for x in words[1 if oval else 0:]]
    if not nums or nums[0] <= 0:
        return None
    w, h = nums[0], nums[1] if len(nums) > 1 else nums[0]
    cx, cy = float(at[1]), float(at[2])
    rot = float(at[3]) if len(at) > 3 else 0.0
    rad = min(w, h) / 2
    ring = []
    for i in range(48):
        t = 2 * math.pi * i / 48
        p = (cx + rad * math.cos(t) + math.copysign(w / 2 - rad, math.cos(t)),
             cy + rad * math.sin(t) + math.copysign(h / 2 - rad, math.sin(t)))
        ring.append(_rot(p, rot, (cx, cy)))
    label = f"Ø{w:g}" if abs(w - h) < 1e-6 else f"{w:g}×{h:g}"
    return ring, label, (cx, max(y for _x, y in ring))           # yazı deliğin altına: ortada pin numarası var


def _bbox_ring(pts):
    b = _bbox(pts)
    return [(b[0], b[1]), (b[2], b[1]), (b[2], b[3]), (b[0], b[3])]


def preview_bounds(r, density="orta"):
    """İki önizlemeyi aynı ölçekte göstermek için ortak sınır kutusu."""
    pts = []
    for mode in ("incoming", "proposal"):
        pr = preview_primitives(r, mode, density)
        pts += [p for poly in pr["polys"] for p in poly[0]]
        pts += [p for ln in pr["lines"] for p in ln[:2]]
        pts += [(c[0] + k * rad, c[1] + k * rad) for c, rad, _ in pr["circles"] for k in (-1, 1)]
    return _bbox(pts)


def analyze_silk(g, r=None):
    """Silkscreen denetimi: pad bakırına değen ya da SILK_MIN_GAP'ten yakın çizgiler, silk var mı. Dönüş sözlüğü:
    present, bad (sorunlu düğümler), min_gap, fixable (düz çizgi olduğu için kesilebilenler)."""
    out = {"present": bool(g["silk_nodes"]), "bad": [], "fixable": [], "min_gap": None, "ok": True}
    sh = _shapely()
    if not sh:
        return out
    G, O = sh
    pads, padu = pad_shapes(g)
    if not pads:
        return out
    gaps = []
    for node in g["silk_nodes"]:
        geom, w = _silk_geom(G, node)
        if geom is None:
            continue
        gap = geom.distance(padu) - w / 2
        gaps.append(gap)
        if gap < SILK_MIN_GAP:
            out["bad"].append(node)
            if node[0] == "fp_line":
                out["fixable"].append(node)
    out["min_gap"] = min(gaps) if gaps else None
    out["ok"] = not out["bad"]
    return out


def _silk_tail(old5, layer, width):
    return f"(layer {layer}) (width {width})" if old5 else f'(stroke (width {width}) (type solid)) (layer "{layer}")'


def _fmt(v):
    return f"{v:.2f}".rstrip("0").rstrip(".") if abs(v) >= 0.005 else "0"


def _segments_from(geom):
    """LineString / MultiLineString / GeometryCollection -> [(a, b), ...] çift listesi (ardışık noktalar)."""
    segs = []
    parts = list(geom.geoms) if hasattr(geom, "geoms") else [geom]
    for p in parts:
        if p.geom_type != "LineString" or p.length < 0.05:
            continue
        c = list(p.coords)
        segs += list(zip(c[:-1], c[1:]))
    return segs


def propose_silk_outline(g, r):
    """Önerilen silkscreen: gövde dış hattı (gövde çizimi, yoksa model silüeti, yoksa pad'ler + pay), pad'lerden SILK_GAP uzak kesilmiş
    çizgiler (1. pin işareti eklenmez). Dönüş: {"segs": [(a, b)], "circles": [(c, r)]} ya da None (shapely yok / gövde yok)."""
    sh = _shapely()
    if not sh:
        return None
    G, O = sh
    pads, padu = pad_shapes(g)
    if not pads:
        return None
    body = (r or {}).get("body_poly")
    if body is None:
        body = padu.buffer(0.6, join_style=2)
    body = body.buffer(0.05, join_style=2, mitre_limit=2.0)
    if body.geom_type != "Polygon":                      # ayrık pad'ler, gövde çizimi yok: hepsini saran hat
        body = body.convex_hull
    ring = G.Polygon(body.exterior).simplify(0.02, preserve_topology=True).exterior
    keep = ring.difference(padu.buffer(SILK_GAP + SILK_WIDTH / 2, join_style=2))
    segs = _segments_from(keep)
    circles = []
    for h in (r or {}).get("model_holes") or []:                  # modelin içinden geçen delikler (montaj deliği) silkscreen'de gösterilir
        hc, per = h.centroid, h.length
        rad = math.sqrt(h.area / math.pi)
        if abs(per - 2 * math.pi * rad) / per < 0.03 and h.exterior.distance(padu) >= SILK_GAP + SILK_WIDTH / 2:
            circles.append(((hc.x, hc.y), rad))                  # düzgün daire ve pad'lerden uzak: tek daire
        else:
            segs += _segments_from(G.Polygon(h.exterior.coords).exterior.difference(padu.buffer(SILK_GAP + SILK_WIDTH / 2, join_style=2)))
    return {"segs": segs, "circles": circles} if segs else None


def apply_silk(text, r, mode):
    """mode: 'temiz' (gelen silk korunur, pad'e değen DÜZ çizgiler kesilir) | 'oneri' (gelen silk çizgileri silinir, önerilen dış hat eklenir) | None (dokunma). Yazılar (fp_text) ve diğer katmanlar etkilenmez."""
    if not mode:
        return text
    g = r["geo"]
    sk = r.get("silk") or analyze_silk(g, r)
    sh = _shapely()
    if not sh:
        return text
    G, O = sh
    old5 = str(g["root"][0]) == "module"
    width = _fmt(SILK_WIDTH)
    layer = _layer(g["silk_nodes"][0]) if g["silk_nodes"] else "F.SilkS"
    add = []
    cut = []
    if mode == "temiz":
        pads, padu = pad_shapes(g)
        for node in sk["fixable"]:
            geom, w = _silk_geom(G, node)
            if geom is None or padu is None:
                continue
            tail = _silk_tail(old5, _layer(node), _fmt(w))
            cut.append(node)
            for a, b in _segments_from(geom.difference(padu.buffer(SILK_GAP + w / 2, join_style=2))):
                add.append(f"  (fp_line (start {_fmt(a[0])} {_fmt(a[1])}) (end {_fmt(b[0])} {_fmt(b[1])}) {tail})\n")
    elif mode == "oneri":
        prop = r.get("silk_prop") or propose_silk_outline(g, r)
        if not prop:
            return text
        cut = list(g["silk_nodes"])
        tail = _silk_tail(old5, layer, width)
        for a, b in prop["segs"]:
            add.append(f"  (fp_line (start {_fmt(a[0])} {_fmt(a[1])}) (end {_fmt(b[0])} {_fmt(b[1])}) {tail})\n")
        for c, rad in prop["circles"]:
            add.append(f"  (fp_circle (center {_fmt(c[0])} {_fmt(c[1])}) (end {_fmt(c[0] + rad)} {_fmt(c[1])}) {tail})\n")
    text = _cut_spans(text, cut) if cut else text
    if add:
        end = text.rstrip().rfind(")")
        text = text[:end].rstrip() + "\n" + "".join(add) + text[end:]
    parse_sexpr(text)
    return text


def _grow(b, d):
    return (b[0] - d, b[1] - d, b[2] + d, b[3] + d) if b else None


def _contains(outer, inner, tol=0.01):
    return not inner or (outer[0] <= inner[0] + tol and outer[1] <= inner[1] + tol and
                         outer[2] >= inner[2] - tol and outer[3] >= inner[3] - tol)



# ---------------------------------------------------------------------------
# 3D model yerleşimi: bacak–pad eşleştirmesi ve Z oturtma (V7.9)
# ---------------------------------------------------------------------------
# KiCad 3D dönüşümü (3d_math.cpp CalcModelMatrix): M = kaydırma · Rz(−z) · Ry(−y) · Rx(−x) · ölçek;
# 3D'de y yukarı, footprint'te aşağı. Kart üst yüzeyi z = 0, kalınlık varsayımı 1,6 mm.
BOARD_T = 1.6
_NUM_RX = re.compile(r"[-+]?\d*\.?\d+(?:[eE][-+]?\d+)?")


@functools.lru_cache(maxsize=2)
def _wrl_parsed(path, _mtime, _size):
    """WRL'nin bir kerelik okunuşu: (şekil noktaları, yüz kümeleri). Büyük kart modelinde aynı dosya dört kez okunuyordu."""
    with open(path, encoding="latin-1", errors="replace") as f:
        t = f.read()

    def points(text):
        v = [float(x) for x in _NUM_RX.findall(text)]
        return [(v[i] * 2.54, v[i + 1] * 2.54, v[i + 2] * 2.54) for i in range(0, len(v) - 2, 3)]
    shapes, parsed = [], {}
    for m in re.finditer(r"\bpoint\s*\[([^\]]*)\]", t):
        pts = parsed[m.start()] = points(m.group(1))
        if pts:
            shapes.append(pts)
    faces_sets, offset = [], 0
    blocks = t.split("IndexedFaceSet")
    offset = len(blocks[0])
    for blk in blocks[1:]:
        offset += len("IndexedFaceSet")
        m = re.search(r"\bpoint\s*\[([^\]]*)\]", blk)
        ci = re.search(r"coordIndex\s*\[([^\]]*)\]", blk)
        start, offset = offset, offset + len(blk)
        if not m or not ci:
            continue
        pts = parsed.get(start + m.start())
        if pts is None:
            pts = points(m.group(1))
        faces, cur = [], []
        for tok in re.findall(r"-?\d+", ci.group(1)):
            i = int(tok)
            if i < 0:
                if len(cur) >= 3:
                    faces.append(cur)
                cur = []
            else:
                cur.append(i)
        if len(cur) >= 3:
            faces.append(cur)
        if pts and faces:
            faces_sets.append((pts, faces))
    return shapes, faces_sets


def _wrl(path):
    st = os.stat(path)
    return _wrl_parsed(os.path.abspath(path), st.st_mtime_ns, st.st_size)


def wrl_shapes(path):
    """VRML dosyasındaki her şeklin köşe noktaları (mm, modelin kendi koordinatı)."""
    return _wrl(path)[0]


def wrl_face_shapes(path):
    """VRML IndexedFaceSet'leri: [(noktalar [(x, y, z) mm], yüzler [[indeks, ...], ...]), ...]. Yüzler gerçek izdüşüm (delikler dahil)
    için gerekir; noktalar KiCad VRML birimi (0,1 inç = 2,54 mm) çarpanıyla mm'ye çevrilir."""
    return _wrl(path)[1]


def _rotmat(rx, ry, rz):
    def R(ax, deg):
        a = math.radians(-deg)
        c, s = round(math.cos(a), 12), round(math.sin(a), 12)
        if ax == 0:
            return [[1, 0, 0], [0, c, -s], [0, s, c]]
        if ax == 1:
            return [[c, 0, s], [0, 1, 0], [-s, 0, c]]
        return [[c, -s, 0], [s, c, 0], [0, 0, 1]]

    def mul(a, b):
        return [[sum(a[i][k] * b[k][j] for k in range(3)) for j in range(3)] for i in range(3)]
    return mul(R(2, rz), mul(R(1, ry), R(0, rx)))


def xf_points(pts, rot, off=(0.0, 0.0, 0.0), scale=(1.0, 1.0, 1.0)):
    """Model noktalarını footprint düzlemine taşır: (x, y aşağı, z yukarı)."""
    M = _rotmat(*rot)
    (a, b, c), (d, e, f), (g, h, i) = M
    sx, sy, sz = scale
    ox, oy, oz = off
    out = []
    for x, y, z in pts:
        x, y, z = x * sx, y * sy, z * sz
        out.append((a * x + b * y + c * z + ox, -(d * x + e * y + f * z + oy), g * x + h * y + i * z + oz))
    return out


def _clusters(pts, link=0.25):
    """Düzlemdeki noktaları 'link' mm komşulukla gruplar. Dönüş: [(merkez x, merkez y, x0, y0, x1, y1)]."""
    cells = {}
    for p in pts:
        cells.setdefault((math.floor(p[0] / link), math.floor(p[1] / link)), []).append(p)
    seen, out = set(), []
    for c0 in cells:
        if c0 in seen:
            continue
        seen.add(c0)
        stack, grp = [c0], []
        while stack:
            c = stack.pop()
            grp += cells[c]
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    n = (c[0] + dx, c[1] + dy)
                    if n in cells and n not in seen:
                        seen.add(n)
                        stack.append(n)
        xs, ys = [p[0] for p in grp], [p[1] for p in grp]
        out.append(((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2, min(xs), min(ys), max(xs), max(ys)))
    return out


def _register(targets, clusters, tol=0.3, anchors=4):
    """Hedef (pad merkezleri) ile küme merkezlerini en çok eşleştiren kaydırma. Dönüş: (eşleşen, en büyük hata, tx, ty).
    Aday kaydırmalar yalnız birkaç hedeften üretilir ve en yakın küme ızgarayla aranır (eski dörtlü döngü 256 pad'de bitmiyordu)."""
    cell = {}
    for c in clusters:
        cell.setdefault((int(c[0] // tol), int(c[1] // tol)), []).append((c[0], c[1]))

    def nearest(x, y):
        """tol içindeki en yakın küme: (uzaklık, merkez) ya da None."""
        i, j = int(x // tol), int(y // tol)
        found = [(math.hypot(x - cx, y - cy), (cx, cy)) for a in (i - 1, i, i + 1) for b in (j - 1, j, j + 1)
                 for cx, cy in cell.get((a, b), ())]
        best = min(found, default=None)
        return best if best and best[0] <= tol else None

    best, seen = (0, 1e9, 0.0, 0.0), set()
    spread = targets[::max(1, len(targets) // anchors)][:anchors]
    for px, py in spread:
        for c in clusters:
            tx, ty = px - c[0], py - c[1]
            key = (round(tx, 1), round(ty, 1))
            if key in seen:
                continue
            seen.add(key)
            hits = [(qx, qy, hit[1]) for qx, qy in targets for hit in [nearest(qx - tx, qy - ty)] if hit]
            n = len(hits)
            if not n or n < best[0]:
                continue
            rx = sum(qx - k[0] for qx, _, k in hits) / n             # eşleşenlerle kaydırmayı inceltir
            ry = sum(qy - k[1] for _, qy, k in hits) / n
            err = max(math.hypot(qx - k[0] - rx, qy - k[1] - ry) for qx, qy, k in hits)
            if n > best[0] or err < best[1]:
                best = (n, err, rx, ry)
    return best


def _pad_centers(g, kinds):
    out = []
    for p in g["pad_nodes"]:
        if len(p) > 2 and str(p[2]) in kinds:
            at = next((x for x in p if is_node(x, "at") and len(x) > 2), None)
            if at:
                out.append((float(at[1]), float(at[2])))
    return out


def _rot_candidates():
    """90°'nin katı 24 farklı duruş; her biri için en küçük açılı (rx, ry, rz) temsilcisi."""
    seen, out = set(), []
    angs = (0, 90, 180, 270)
    for rx in angs:
        for ry in angs:
            for rz in angs:
                key = tuple(round(v, 6) for row in _rotmat(rx, ry, rz) for v in row)
                if key not in seen:
                    seen.add(key)
                    out.append((rx, ry, rz))
    return out


def _rot_distance(a, b):
    """İki duruş arasındaki fark (0 = aynı): değişen eksen sayısı."""
    return sum(1 for x, y in zip(a, b) if (x - y) % 360)


def placement_metrics(pts, g, off, tht):
    """Verilen (döndürülmüş, kaydırılmış) model noktaları için ölçüler: bacak–pad sapması, gövde tabanı, alt nokta."""
    if not pts:
        return {}
    zmin = min(p[2] for p in pts)
    low = [(p[0], p[1]) for p in pts if p[2] <= zmin + (0.8 if tht else 0.15)]
    cl = _clusters(low)
    targets = _pad_centers(g, ("thru_hole",) if tht else ("smd",))
    errs = [min((math.hypot(t[0] - c[0], t[1] - c[1]) for c in cl), default=1e9) for t in targets]
    m = {"zmin": zmin, "pads": len(targets), "matched": sum(1 for e in errs if e <= 0.3),
         "pin_err": max((e for e in errs if e <= 0.3), default=None), "body_bottom": zmin}
    if tht and cl:
        pins = [c for c in cl if c[4] - c[2] <= 2.0 and c[5] - c[3] <= 2.0]
        body = [p[2] for p in pts if not any(c[2] - 0.3 <= p[0] <= c[4] + 0.3 and c[3] - 0.3 <= p[1] <= c[5] + 0.3
                                             for c in pins)]
        m["body_bottom"] = min(body) if body else zmin
    return m


def _same_size_body(g, size, tol=0.2):
    """Gelen gövde/yorum çiziminde modelle aynı ölçüde (± tol) olan kutu; yoksa None. 1. pin daireleri hesaba girmez."""
    nodes = [n for n in g["body_nodes"] if str(n[0]) != "fp_circle"]
    boxes = [_bbox(_shape_pts(n)) for n in nodes if str(n[0]) in ("fp_poly", "fp_rect")]
    boxes.append(_bbox([q for n in nodes for q in _shape_pts(n)]))
    fits = [b for b in boxes if b and abs(b[2] - b[0] - size[0]) <= tol and abs(b[3] - b[1] - size[1]) <= tol]
    return min(fits, key=lambda b: abs(b[2] - b[0] - size[0]) + abs(b[3] - b[1] - size[1])) if fits else None


def _pins_already_seated(low, targets, off, reach=0.8, tol=0.15):
    """Verilen kaydırmayla her delikli pad'in çevresindeki alt noktaların KUTU merkezi pad'e oturuyor mu? Köşeleri ayrı küme
    sayılan kare bacaklarda (yan yatan LED) eşleştirme yarım bacak kayık sonuç veriyordu."""
    for px, py in targets:
        near = [(x + off[0], y - off[1]) for x, y in low]
        near = [(x, y) for x, y in near if abs(x - px) <= reach and abs(y - py) <= reach]
        if not near:
            return False
        xs, ys = [p[0] for p in near], [p[1] for p in near]
        if math.hypot((min(xs) + max(xs)) / 2 - px, (min(ys) + max(ys)) / 2 - py) > tol:
            return False
    return bool(targets)


def propose_placement(shapes, g, model):
    """Modelin footprint'e oturması için döndürme ve kaydırma önerir.
    THT: 24 duruş denenir; bacak uçları (en alttaki ince kümeler) delikli pad merkezlerine oturan ve gelen
    duruşa en yakın olan seçilir; gövde tabanı z = 0'a. SMD: gelen duruş korunur; X/Y yalnız aynı ölçüdeki gövde
    çizimine göre düzeltilir, model alt noktası z = 0'a. Dönüş sözlüğü: rot, off (KiCad offset, mm), metrikler,
    notlar; 'changed' = gelen değerlerden belirgin farklı mı."""
    scale, rot0, off0 = _model_xf(model)
    pts = [p for s in shapes for p in s]
    step = max(1, len(pts) // 20000)                        # çok büyük modellerde hız için seyrekleştir
    pts = pts[::step]
    tht = bool(_pad_centers(g, ("thru_hole",)))
    notes = []

    def score_rot(rot):
        P = xf_points(pts, rot, (0, 0, 0), scale)
        zmin = min(p[2] for p in P)
        if tht:
            low = [(p[0], p[1]) for p in P if p[2] <= zmin + 0.8]
            cl = [c for c in _clusters(low) if c[4] - c[2] <= 2.0 and c[5] - c[3] <= 2.0]
            targets = _pad_centers(g, ("thru_hole",))
        else:
            low = [(p[0], p[1]) for p in P if p[2] <= zmin + 0.15]
            cl = _clusters(low)
            targets = _pad_centers(g, ("smd",))
        # SMD'de eşleştirme sonucu kullanılmaz (X/Y yalnız gövde çiziminden): boşuna hesaplanmaz
        n, err, tx, ty = _register(targets, cl) if (tht and targets and cl) else (0, 1e9, 0.0, 0.0)
        ok = 1
        if tht and cl:                                       # bacaklar gövdenin altından en az 0,5 mm çıkmalı
            body = [p[2] for p in P if not any(c[2] - 0.3 <= p[0] <= c[4] + 0.3 and c[3] - 0.3 <= p[1] <= c[5] + 0.3
                                               for c in cl)]
            ok = int(bool(body) and min(body) - zmin >= 0.5)
        return P, zmin, n * ok, len(targets), err, tx, ty
    cands = _rot_candidates() if tht else [rot0]
    results = []
    for rot in cands:
        P, zmin, n, nt, err, tx, ty = score_rot(rot)
        results.append((n, -_rot_distance(rot, rot0), -err, rot, P, zmin, nt, tx, ty))
    results.sort(key=lambda r: (r[0], r[1], r[2]), reverse=True)
    n, _, nerr, rot, P, zmin, nt, tx, ty = results[0]
    full = nt and n == nt
    if not full:
        if tht:
            notes.append(f"Bacaklar delikli pad'lere tam oturtulamadı ({n}/{nt}); duruş ve X/Y gelen hâliyle bırakıldı.")
            rot = rot0
            P = xf_points(pts, rot, (0, 0, 0), scale)
            zmin = min(p[2] for p in P)
        tx = ty = None
    if not tht:
        # SMD: alt yüzeydeki kümeler belirsiz olabilir; X/Y yalnız model pad+gövde merkezinden belirgin saparsa düzeltilir
        cur = _bbox([(p[0] + off0[0], p[1] - off0[1]) for p in P])
        drawn = _same_size_body(g, (cur[2] - cur[0], cur[3] - cur[1])) if cur else None
        if drawn:                    # gelen gövde çizimi modelle aynı ölçüde: model tam onun yerine oturmalı
            dx = (drawn[0] + drawn[2]) / 2 - (cur[0] + cur[2]) / 2
            dy = (drawn[1] + drawn[3]) / 2 - (cur[1] + cur[3]) / 2
            if abs(dx) > 0.1 or abs(dy) > 0.1:
                tx, ty = off0[0] + dx, -off0[1] + dy
                notes.append("3D model gövde çizimine göre kaymıştı; çizime hizalandı.")
            else:
                tx = ty = None
        else:
            tx = ty = None           # güvenilir ölçü yok: X/Y'ye dokunulmaz (pad ortasına çekme tahmini yan yatan parçaları bozuyordu)
    if tht and tx is not None and _rot_distance(rot, rot0) == 0:
        low = [(p[0], p[1]) for p in P if p[2] <= zmin + 0.8]
        if _pins_already_seated(low, _pad_centers(g, ("thru_hole",)), off0):
            tx = ty = None                                  # bacaklar zaten pad'lerde: X/Y'ye dokunma
    # X/Y: eşleşme yoksa gelen kaydırma korunur
    if tx is None:
        ox, oy = off0[0], off0[1]
        P2 = xf_points(pts, rot, (ox, oy, 0), scale)
    else:
        ox, oy = tx, -ty                                    # footprint +y = 3D −y
        P2 = [(p[0] + tx, p[1] + ty, p[2]) for p in P]
    m = placement_metrics(P2, g, (ox, oy, 0), tht)
    oz = -(m["body_bottom"] if tht else m["zmin"])          # THT: gövde tabanı, SMD: alt nokta z = 0
    if abs(oz - off0[2]) <= 0.05 and not (tht and full):
        oz = off0[2]                                        # küçük farkları değiştirme
    if tht and full and m["zmin"] + oz > -1.0:
        notes.append("Bacaklar kartın altına 1 mm'den az iniyor; model bacakları kısa olabilir.")
    if _rot_distance(rot, rot0) == 0:
        rot = rot0                                          # aynı duruş: gelen yazımı koru (−180 = 180)
    off = (round(ox, 4) + 0.0, round(oy, 4) + 0.0, round(oz, 4) + 0.0)   # + 0.0: eksi sıfır yazılmasın
    rot = tuple(float(r) + 0.0 for r in rot)
    changed = _rot_distance(rot, rot0) != 0 or any(abs(a - b) > 0.05 for a, b in zip(off, off0))
    return {"rot": rot, "off": off, "rot0": tuple(float(r) for r in rot0), "off0": tuple(off0), "scale": scale,
            "tht": tht, "matched": n, "pads": nt, "changed": changed, "notes": notes}


def _f2(v):
    """İki ondalık; −0,00 yerine 0,00."""
    return "0.00" if abs(v) < 0.005 else f"{v:.2f}"

def _hull2(pts):
    """2B dışbükey örtü (monotone chain). Dönüş: nokta listesi."""
    pts = sorted(set((round(p[0], 4), round(p[1], 4)) for p in pts))
    if len(pts) < 3:
        return pts

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
    lo, hi = [], []
    for p in pts:
        while len(lo) >= 2 and cross(lo[-2], lo[-1], p) <= 0:
            lo.pop()
        lo.append(p)
    for p in reversed(pts):
        while len(hi) >= 2 and cross(hi[-2], hi[-1], p) <= 0:
            hi.pop()
        hi.append(p)
    return lo[:-1] + hi[:-1]

def set_model_xf(text, off, rot):
    """İlk (model ...) düğümünün kaydırma ve döndürmesini yazar. Kaydırma her zaman '(offset (xyz ...))' mm
    olarak yazılır (KiCad 5'in '(at ...)' inç etiketi de okunur ama yazılmaz)."""
    root = parse_sexpr(text)
    model = next((c for c in root if is_node(c, "model")), None)
    if model is None:
        return text
    f = lambda v: f"{v:.4f}".rstrip("0").rstrip(".") if abs(v) > 1e-9 else "0"     # noqa: E731
    new_off = f"(offset (xyz {f(off[0])} {f(off[1])} {f(off[2])}))"
    new_rot = f"(rotate (xyz {f(rot[0])} {f(rot[1])} {f(rot[2])}))"
    edits = []
    o = next((c for c in model if is_node(c, "offset") or is_node(c, "at")), None)
    r = next((c for c in model if is_node(c, "rotate")), None)
    if o is not None:
        edits.append((o.start, o.end + 1, new_off))
    if r is not None:
        edits.append((r.start, r.end + 1, new_rot))
    add = " ".join(x for x, n in ((new_off, o), (new_rot, r)) if n is None)
    if add:
        edits.append((model.end, model.end, " " + add + " "))
    for a, b, s in sorted(edits, key=lambda e: -e[0]):
        text = text[:a] + s + text[b:]
    parse_sexpr(text)
    return text


# ---------------------------------------------------------------------------
# Footprint pad imzası ve kütüphanedekilerle karşılaştırma (V7.9)
# ---------------------------------------------------------------------------
def pad_signature(text):
    """[(numara, tür, x, y, genişlik, yükseklik, delik)] — pad merkezlerinin ortası (0, 0) olacak şekilde."""
    root = parse_sexpr(text)
    pads = []
    for p in root:
        if not (is_node(p, "pad") and len(p) > 2):
            continue
        at = next((x for x in p if is_node(x, "at") and len(x) > 2), None)
        size = next((x for x in p if is_node(x, "size") and len(x) > 2), None)
        if not at or not size:
            continue
        rot = float(at[3]) if len(at) > 3 else 0.0
        w, h = float(size[1]), float(size[2])
        if rot % 180 == 90:
            w, h = h, w
        elif rot % 90:
            b = _bbox([_rot(q, rot) for q in ((-w / 2, -h / 2), (w / 2, -h / 2), (w / 2, h / 2), (-w / 2, h / 2))])
            w, h = b[2] - b[0], b[3] - b[1]
        dr = next((x for x in p if is_node(x, "drill") and len(x) > 1), None)
        try:
            drill = float(dr[2] if str(dr[1]) == "oval" else dr[1]) if dr is not None else 0.0
        except (ValueError, IndexError):
            drill = 0.0
        pads.append((str(p[1]), str(p[2]), float(at[1]), float(at[2]), w, h, drill))
    if pads:
        b = _bbox([(q[2], q[3]) for q in pads])
        cx, cy = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
        pads = [(n, t, x - cx, y - cy, w, h, d) for n, t, x, y, w, h, d in pads]
    return pads


def compare_signatures(a, b, tol=0.25, max_size=0.35):
    """İki pad imzasını karşılaştırır (b, 0/90/180/270° döndürülerek). Aynı: pad merkezleri ≤ 0,1 mm, ölçü farkı ≤ %10,
    delik farkı ≤ 0,05 mm. Benzer (ör. farklı yoğunluk seviyesi): merkezler ≤ 0,25 mm, ölçü farkı ≤ %35 (0603 ile 0805
    bu yüzden eşleşmez). Dönüş: None ya da {"kind": 'aynı' | 'benzer' | 'numara farklı', "rot": derece,
    "size": en büyük pad ölçüsü farkı (%), "pos": en büyük merkez farkı (mm), "drill": mm}."""
    if len(a) != len(b) or not a:
        return None
    best = None
    for k in range(4):
        bb = []
        for n, t, x, y, w, h, d in b:
            for _ in range(k):                               # 90° döndür
                x, y, w, h = y, -x, h, w
            bb.append((n, t, x, y, w, h, d))
        for use_num in (True, False):
            used, diff, ddiff, pos, ok = set(), 0.0, 0.0, 0.0, True
            for n, t, x, y, w, h, d in a:
                js = [j for j, q in enumerate(bb) if j not in used and q[1] == t and (q[0] == n or not use_num)
                      and math.hypot(q[2] - x, q[3] - y) <= tol]
                if not js:
                    ok = False
                    break
                j = min(js, key=lambda j: math.hypot(bb[j][2] - x, bb[j][3] - y))
                used.add(j)
                q = bb[j]
                pos = max(pos, math.hypot(q[2] - x, q[3] - y))
                diff = max(diff, abs(q[4] - w) / max(w, 1e-6), abs(q[5] - h) / max(h, 1e-6))
                ddiff = max(ddiff, abs(q[6] - d))
            if ok and diff <= max_size:
                if not use_num:
                    kind = "numara farklı"
                elif pos <= 0.1 and diff <= 0.10 and ddiff <= 0.05:
                    kind = "aynı"
                else:
                    kind = "benzer"
                cand = {"kind": kind, "rot": k * 90, "size": round(diff * 100), "pos": round(pos, 2),
                        "drill": round(ddiff, 2)}
                rank = (("aynı", "benzer", "numara farklı").index(kind), k != 0, pos)
                if best is None or rank < best[0]:
                    best = (rank, cand)
                break
    return best[1] if best else None

def _cut_spans(text, nodes):
    """Düğümleri metinden siler; düğüm satırda yalnızsa satırı da siler."""
    for n in sorted(nodes, key=lambda x: -x.start):
        a, b = n.start, n.end + 1
        ls = text.rfind("\n", 0, a) + 1
        le = text.find("\n", b)
        le = len(text) if le < 0 else le
        if not text[ls:a].strip() and not text[b:le].strip():
            a, b = ls, min(le + 1, len(text))
        text = text[:a] + text[b:]
    return text


# ---------------------------------------------------------------------------
# Gövde (3D) ölçüsü karşılaştırması ve footprint kopyası (V7.10)
# ---------------------------------------------------------------------------
def model_points(path):
    """3D modelin noktaları (mm, modelin kendi koordinatı): aynı adlı .wrl varsa şekil noktaları,
    yoksa STEP sınır kutusunun 8 köşesi (OpenCascade kuruluysa). Bulunamazsa []."""
    if not path:
        return []
    stem = os.path.splitext(path)[0]
    for w in (stem + ".wrl", stem + ".WRL", wrl_of(path), path if path.lower().endswith(".wrl") else ""):
        if w and os.path.exists(w):
            try:
                return [p for s in wrl_shapes(w) for p in s]
            except Exception:  # noqa
                pass
    b = model_bbox3(path)
    if not b:
        return []
    return [(x, y, z) for x in (b[0], b[3]) for y in (b[1], b[4]) for z in (b[2], b[5])]


def body_dims(pts, rot, off, scale=(1.0, 1.0, 1.0)):
    """Footprint düzlemine taşınmış modelin ölçüsü: (genişlik X, uzunluk Y, kartın üstündeki yükseklik)."""
    if not pts:
        return None
    P = xf_points(pts, rot, off, scale)
    xs, ys, zs = [p[0] for p in P], [p[1] for p in P], [p[2] for p in P]
    return (max(xs) - min(xs), max(ys) - min(ys), max(zs))


def same_body(a, b, rot=0):
    """Gövde ölçüleri aynı mı (±0,2 mm ya da %3). rot: footprint'ler arası 90/270° fark varsa X–Y yer değiştirir."""
    if not a or not b:
        return None
    if rot % 180 == 90:
        b = (b[1], b[0], b[2])
    return all(abs(x - y) <= max(0.2, 0.03 * max(x, y)) for x, y in zip(a, b))


def part_body_ref(params):
    """Digi-Key parametrelerinden gövde: 'Size / Dimension' (ör. 0.394" Dia (10.00mm) ya da (6.60mm x 6.60mm)) ve
    'Height - Seated (Max)' (ör. 0.866" (22.00mm)). Dönüş: (en, boy, en büyük yükseklik) — bilinmeyen None; hiçbiri yoksa None."""
    p = params or {}
    size = [float(x) for x in re.findall(r"(\d+(?:\.\d+)?)\s*mm", str(p.get("Size / Dimension", "")))]
    hmax = [float(x) for x in re.findall(r"(\d+(?:\.\d+)?)\s*mm", str(p.get("Height - Seated (Max)", "")))]
    w = l = None
    if size:
        w, l = (size[0], size[0]) if ("Dia" in str(p.get("Size / Dimension")) or len(size) == 1) else size[:2]
    h = hmax[0] if hmax else None
    return (w, l, h) if (w or h) else None


def body_fits(cand, ref, ref_is_max=False, rot=0):
    """Kütüphanedeki modelin gövdesi parçaya uyuyor mu. X–Y: her kenar ±1,5 mm ya da %15 (kılıf/tolerans payı; yatay
    duran gövde elenir). Yükseklik: referans Digi-Key en büyük yükseklikse en büyük −3 mm … +0,5 mm (16 mm'lik gövde
    22 mm'lik yerine geçmez), referans model yüksekliğiyse ±1 mm ya da %8. Dönüş: True / False / None (bilinmiyor)."""
    if not cand or not ref:
        return None
    cw, cl, ch = cand
    if rot % 180 == 90:
        cw, cl = cl, cw
    rw, rl, rh = ref
    if rw and rl:
        a, b = sorted((cw, cl)), sorted((rw, rl))
        if any(abs(x - y) > max(1.5, 0.15 * y) for x, y in zip(a, b)):
            return False
    if rh:
        if ref_is_max:
            if not (rh - 3.0 <= ch <= rh + 0.5):
                return False
        elif abs(ch - rh) > max(1.0, 0.08 * rh):
            return False
    return True


def dims_text(d):
    return "?" if not d else f"{d[0]:.1f} × {d[1]:.1f} × {d[2]:.1f} mm"


def _pad_center(text):
    pads = []
    for p in parse_sexpr(text):
        if is_node(p, "pad") and len(p) > 2:
            at = next((x for x in p if is_node(x, "at") and len(x) > 2), None)
            if at:
                pads.append((float(at[1]), float(at[2])))
    b = _bbox(pads)
    return ((b[0] + b[2]) / 2, (b[1] + b[3]) / 2) if b else (0.0, 0.0)


def make_variant(lib_text, new_name, dl_text, model_ref, rot, off):
    """Kütüphanedeki footprint'in kopyası: ad yeni, 3D model indirilen parçanınki. Model, indirilen footprint'te bulunduğu
    yerden kütüphanedekinin pad düzenine taşınır (pad merkezleri ortası + 0/90/180/270° fark, pad numaralarına göre)."""
    sa, sb = pad_signature(dl_text), pad_signature(lib_text)
    extra = 0
    for e in (0, 90, 180, 270):                             # indirilen pad'ler e° döndürülünce kütüphanedekine oturuyor mu
        R = _rotmat(0, 0, e)
        ok = True
        for n, t, x, y, *_ in sa:
            X, Y = R[0][0] * x + R[0][1] * -y, -(R[1][0] * x + R[1][1] * -y)
            if not any(q[0] == n and math.hypot(q[2] - X, q[3] - Y) <= 0.25 for q in sb):
                ok = False
                break
        if ok:
            extra = e
            break
    cd, cl = _pad_center(dl_text), _pad_center(lib_text)
    R = _rotmat(0, 0, extra)
    ox, oy = off[0] - cd[0], off[1] + cd[1]                 # 3D koordinatı (y yukarı)
    nx, ny = R[0][0] * ox + R[0][1] * oy, R[1][0] * ox + R[1][1] * oy
    new_off = (nx + cl[0], ny - cl[1], off[2])
    new_rot = (rot[0], rot[1], (rot[2] + extra + 180) % 360 - 180)
    text = re.sub(r'^\((module|footprint)\s+"?[^"\s]+"?', lambda m: f'({m.group(1)} "{new_name}"', lib_text, count=1)
    root = parse_sexpr(text)
    for mnode in sorted([c for c in root if is_node(c, "model")], key=lambda c: -c.start):
        text = _cut_spans(text, [mnode])
        root = parse_sexpr(text)
    end = text.rstrip().rfind(")")
    text = text[:end].rstrip() + f'\n  (model "{model_ref}" (offset (xyz 0 0 0)) (scale (xyz 1 1 1)) (rotate (xyz 0 0 0)))\n' \
        + text[end:]
    text = set_model_xf(text, new_off, new_rot)
    parse_sexpr(text)
    return text

def model_shift(text, wrl):
    """3D model gövdeye / pad'lere göre kaymışsa (X/Y 0,1 mm'den fazla ya da duruş farklı) düzeltme önerisi; değilse None."""
    g = fp_geometry(text)
    if not g["models"] or not g["pads"]:
        return None
    prop = propose_placement(wrl_shapes(wrl), g, g["models"][0])
    dx, dy = prop["off"][0] - prop["off0"][0], prop["off"][1] - prop["off0"][1]
    turned = _rot_distance(prop["rot"], prop["rot0"]) != 0
    if abs(dx) <= 0.1 and abs(dy) <= 0.1 and not turned:
        return None
    # yalnız güvenilir kanıt: aynı ölçüdeki gövde çizimiyle uyumsuzluk ya da THT bacaklarının tümünün pad'lere oturması.
    # "pad merkezine çek" tahmini kullanılmaz (yan yatan LED ve konnektörlerde yanlış alarm veriyordu).
    by_drawing = any("gövde çizimine" in n for n in prop["notes"])
    by_pins = prop["tht"] and prop["pads"] and prop["matched"] == prop["pads"]
    if not (by_drawing or by_pins):
        return None
    return {"off": prop["off"], "rot": prop["rot"], "dx": dx, "dy": dy, "turned": turned}


def footprint_model_analysis(text, model_file, fp_name="", check_shift=True):
    """Footprint denetimi (_analyse_footprint). Okunan WRL verisi analiz bitince bırakılır: büyük modelin milyonlarca noktası
    bellekte kalınca bellek temizleyicisi sonraki parçaları üç kata kadar yavaşlatıyordu."""
    try:
        return _analyse_footprint(text, model_file, fp_name, check_shift)
    finally:
        if check_shift:
            _wrl_parsed.cache_clear()


def _analyse_footprint(text, model_file, fp_name, check_shift):
    """Footprint denetimi: 3D modelin WRL'si varsa courtyard, silkscreen ve yorum önerisi modelin izdüşümünden (kayıttaki gibi).
    r["draw_why"]: modelden çizim yenilemeyi önermenin nedenleri; boşsa mevcut çizim yeterli sayılır."""
    bb3 = model_bbox3(model_file) if model_file else None
    pts, g = None, fp_geometry(text)
    wrl = wrl_of(model_file) if model_file else ""
    # yüzleri okumak pahalı (büyük kart modelinde saniyeler): önce yalnız sınır kutusuyla hizaya bakılır
    if g["models"] and wrl and os.path.exists(wrl) and model_alignment(g, bb3)[1]:
        try:
            pts = {"groups": model_footprint_groups(g["models"][0], wrl), "faces": model_footprint_faces(g["models"][0], wrl)}
        except Exception:  # noqa
            log_error(traceback.format_exc())
    r = analyze_courtyard(text, bb3, "", fp_name, model_pts=pts, model_only=pts is not None)
    why = []
    if r.get("model_geo") is not None:
        if not any(n[0] == "fp_poly" and _layer(n) == "Cmts.User" for n in g["body_nodes"]):
            why.append("yorum katmanında gövde yok")
        silk = r.get("silk") or {}
        if not silk.get("present") and r.get("silk_prop"):
            why.append("silkscreen yok")
        elif not silk.get("ok", True):
            why.append("silkscreen pad'e değiyor")
    if (r.get("silk") or {}).get("present") and not r.get("silk_prop"):
        why = []                         # öneri silkscreen çizemiyor: yenileme mevcut çizgileri silerdi, önerilmez
    r["draw_why"] = why
    r["shift"] = None
    if check_shift and wrl and os.path.exists(wrl):
        try:
            shift = model_shift(text, wrl)
            if shift:                      # düzeltilmiş yerleşimle ikinci analiz: öneri buna göre çizilir
                moved = set_model_xf(text, shift["off"], shift["rot"])
                shift["text"], shift["r"] = moved, footprint_model_analysis(moved, model_file, fp_name, check_shift=False)
                r["shift"] = shift
        except Exception:  # noqa
            log_error(traceback.format_exc())
    return r


def chip_silk_segments(text, gap=SILK_MIN_GAP, min_length=0.1):
    """İki pad'li küçük parçalar: gövde hattına yer yoksa pad'lerin ARASINA, KiCad'deki gibi iki kısa çizgi. Pad bakırından `gap`
    uzak ve courtyard'ın içinde kalır; en az min_length uzunluk sığmıyorsa []."""
    g = fp_geometry(text)
    boxes = [_bbox(p) for p in g["pads"] if p]
    if len(boxes) != 2:
        return []
    swap = abs((boxes[0][1] + boxes[0][3]) - (boxes[1][1] + boxes[1][3])) > abs((boxes[0][0] + boxes[0][2]) - (boxes[1][0] + boxes[1][2]))
    turn = lambda b: (b[1], b[0], b[3], b[2]) if swap else b          # dikey dizilmiş pad'ler: x ile y yer değiştirir
    low, high = sorted((turn(b) for b in boxes), key=lambda b: b[0])
    cx, cy = (low[2] + high[0]) / 2, (low[1] + low[3] + high[1] + high[3]) / 4
    inner, half = (high[0] - low[2]) / 2, max(low[3] - low[1], high[3] - high[1]) / 2
    if inner <= 0:
        return []
    clear = gap + SILK_WIDTH / 2
    offset = half + clear                                             # pad hizasının üstü: aranın tamamı kullanılabilir
    crt = [p for s in selectable_shapes(text) if s["layer"] == "F.CrtYd" for p in s["pts"]]
    if crt:
        box = turn(_bbox(crt))
        offset = min(offset, min(box[3] - cy, cy - box[1]) - SILK_WIDTH / 2)
    if offset <= half:
        return []
    dy = offset - half
    length = inner - (math.sqrt(clear * clear - dy * dy) if dy < clear else 0.0)     # pad köşesine uzaklık >= clear
    if 2 * length < min_length:
        return []
    point = lambda x, y: (round(y, 3), round(x, 3)) if swap else (round(x, 3), round(y, 3))
    return [(point(cx - length, cy + side * offset), point(cx + length, cy + side * offset)) for side in (-1, 1)]


def add_chip_silk(text):
    """Silkscreen hiç kalmadıysa iki pad'li parçaya kısa çizgileri ekler."""
    if any(s["layer"] == "F.SilkS" for s in selectable_shapes(text)):
        return text
    segs = chip_silk_segments(text)
    if not segs:
        return text
    old5 = str(parse_sexpr(text)[0]) == "module"
    tail = _silk_tail(old5, "F.SilkS", _fmt(SILK_WIDTH))
    add = "".join(f"  (fp_line (start {_fmt(a[0])} {_fmt(a[1])}) (end {_fmt(b[0])} {_fmt(b[1])}) {tail})\n" for a, b in segs)
    end = text.rstrip().rfind(")")
    text = text[:end].rstrip() + "\n" + add + text[end:]
    parse_sexpr(text)
    return text


def apply_footprint_changes(text, r, density=None, attr=True, drawings=False):
    """Onaylanan değişiklikler: courtyard ve montaj türü; drawings=True ise silkscreen ve yorum katmanı modelden yenilenir."""
    if isinstance(attr, str):                    # penceredeki seçim: attr satırının yeni içeriği
        current = r["geo"]["attr"] or []
        if set(attr.split()) == set(current):
            attr = False
        else:
            r, attr = dict(r, attr_new=attr, attr_clear=not attr), True
    new = apply_courtyard(text, r, density, attr)
    if drawings and r.get("model_geo") is not None:
        new = apply_model_drawings(new, r)
    elif drawings and r.get("silk_prop"):                # model yok: yalnız silkscreen gövdeye göre yeniden çizilir
        new = apply_silk(new, analyze_courtyard(new, None, "", ""), "oneri")
    return add_chip_silk(new) if drawings else new


# --- kullanıcının eklediği silkscreen işaretleri -------------------------------------------------
# Her işaret tek bir dolu fp_poly'dir. uuid'si "6b697375-<tür>-<boy×100>-<açı>-<rastgele>" biçimindedir: yalnız bunlar tanınır,
# yeniden taşınabilir ve silinir; elle çizilenlere dokunulmaz.
MARK_PREFIX = "6b697375"
MARK_KINDS = ("dot", "plus", "minus", "triangle", "arrow")
FAB_MARK_PREFIX = "6b697376"          # 1. pin işaretinin F.Fab kopyası (program yazar, silkscreen'dekini izler)
PIN1_KINDS = ("dot", "triangle", "arrow")      # + ve − kutup işaretidir, 1. pin sayılmaz


def pin1_mark(text, marks, geo=None):
    """1. pin işareti: nokta / üçgen / oklardan pad 1'e en yakın olanı; pad 1 ya da böyle bir işaret yoksa None."""
    cands = [m for m in marks if m["kind"] in PIN1_KINDS]
    if not cands:
        return None
    pad = next((p for p in (geo or fp_geometry(text))["pad_nodes"] if str(p[1]).strip('"') == "1"), None)
    at = next((x for x in (pad or []) if is_node(x, "at") and len(x) > 2), None)
    if at is None:
        return None
    return min(cands, key=lambda m: math.hypot(m["x"] - float(at[1]), m["y"] - float(at[2])))


def _mark_local(kind, size):
    """İşaretin merkez çevresindeki köşeleri (mm, açı 0; y aşağı). size: dıştan dışa genişlik."""
    h = size / 2
    t = size * 0.11                                      # çizgi yarı kalınlığı
    if kind == "dot":
        return [(h * math.cos(2 * math.pi * i / 24), h * math.sin(2 * math.pi * i / 24)) for i in range(24)]
    if kind == "plus":
        return [(-t, -h), (t, -h), (t, -t), (h, -t), (h, t), (t, t), (t, h), (-t, h), (-t, t), (-h, t), (-h, -t), (-t, -t)]
    if kind == "minus":
        return [(-h, -t), (h, -t), (h, t), (-h, t)]
    if kind == "triangle":
        return [(-h, -h), (h, 0.0), (-h, h)]
    return [(-h, -t), (0.0, -t), (0.0, -h * 0.7), (h, 0.0), (0.0, h * 0.7), (0.0, t), (-h, t)]       # ok


def mark_polygon(m):
    a = math.radians(m["angle"])
    c, s = math.cos(a), math.sin(a)
    return [(m["x"] + x * c - y * s, m["y"] + x * s + y * c) for x, y in _mark_local(m["kind"], m["size"])]


def _mark_nodes(root, prefix=MARK_PREFIX):
    out = []
    for n in root:
        if is_node(n, "fp_poly"):
            uid = next((str(x[1]) for x in n if (is_node(x, "uuid") or is_node(x, "tstamp")) and len(x) > 1), "")
            if uid.lower().startswith(prefix):
                out.append((n, uid))
    return out


def read_marks(text):
    """Dosyadaki ki-supply işaretleri: [{"kind", "x", "y", "size", "angle"}]. Aynı yerdeki aynı işaret birden çok katmandaysa tek
    kayıttır; "layers" yalnız katmanlar F.SilkS'ten farklıysa bulunur."""
    marks, layers = [], []
    for node, uid in _mark_nodes(parse_sexpr(text)):
        try:
            _, k, size, angle, _ = uid.split("-")
            m = {"kind": MARK_KINDS[int(k, 16)], "size": int(size, 16) / 100, "angle": int(angle, 16), "x": 0.0, "y": 0.0}
            pts, ref = _shape_pts(node), mark_polygon(m)
            m["x"] = round(sum(p[0] for p in pts) / len(pts) - sum(p[0] for p in ref) / len(ref), 3)
            m["y"] = round(sum(p[1] for p in pts) / len(pts) - sum(p[1] for p in ref) / len(ref), 3)
            layer = next((str(x[1]).strip('"') for x in node if is_node(x, "layer") and len(x) > 1), "F.SilkS")
            if m in marks:
                layers[marks.index(m)].add(layer)
            else:
                marks.append(m)
                layers.append({layer})
        except (ValueError, IndexError, ZeroDivisionError):
            continue
    for m, used in zip(marks, layers):
        if used != {"F.SilkS"}:
            m["layers"] = [x for x in COPY_LAYERS if x in used]
    return marks


def strip_marks(text):
    root = parse_sexpr(text)
    nodes = [n for prefix in (MARK_PREFIX, FAB_MARK_PREFIX) for n, _ in _mark_nodes(root, prefix)]
    return _cut_spans(text, nodes) if nodes else text


def _fab_matches(text, pin1):
    """Dosyadaki F.Fab kopyası verilen işaretle aynı mı (işaret yoksa kopya da olmamalı)."""
    nodes = _mark_nodes(parse_sexpr(text), FAB_MARK_PREFIX)
    if pin1 is None or str(parse_sexpr(text)[0]) == "module":
        return not nodes
    if len(nodes) != 1:
        return False
    have, want = _shape_pts(nodes[0][0]), mark_polygon(pin1)
    return len(have) == len(want) and all(abs(a[0] - b[0]) < 0.001 and abs(a[1] - b[1]) < 0.001 for a, b in zip(have, want))


def _mark_layers(m):
    return [x for x in COPY_LAYERS if x in (m.get("layers") or ())] or ["F.SilkS"]


def _silk_pin1(text, marks):
    """F.Fab kopyası gereken 1. pin işareti: silkscreen'deki, F.Fab'da zaten olmayan."""
    pin1 = pin1_mark(text, [m for m in marks if "F.SilkS" in _mark_layers(m)])
    return None if pin1 is None or "F.Fab" in _mark_layers(pin1) else pin1


def set_marks(text, marks):
    """Dosyadaki ki-supply işaretlerini verilen listeyle değiştirir; 1. pin işareti F.Fab'a da kopyalanır.
    Hiçbir şey değişmeyecekse metne dokunmaz."""
    marks = [{k: v for k, v in m.items() if k != "layers"} | ({} if _mark_layers(m) == ["F.SilkS"] else {"layers": _mark_layers(m)})
             for m in marks]
    pin1 = _silk_pin1(text, marks)
    if marks == read_marks(text) and _fab_matches(text, pin1):
        return text
    text = strip_marks(text)
    old5 = str(parse_sexpr(text)[0]) == "module"
    add = []
    todo = [(m, layer, MARK_PREFIX) for m in marks for layer in _mark_layers(m)] + ([(pin1, "F.Fab", FAB_MARK_PREFIX)] if pin1 and not old5 else [])
    for m, layer, prefix in todo:
        xy = " ".join(f"(xy {x:.4f} {y:.4f})" for x, y in mark_polygon(m))
        uid = (f"{prefix}-{MARK_KINDS.index(m['kind']):04x}-{round(m['size'] * 100):04x}-{int(m['angle']) % 360:04x}-"
               f"{os.urandom(6).hex()}")
        if old5:                                         # KiCad 5 biçiminde uuid yok: eklenir ama sonradan tanınmaz
            add.append(f"  (fp_poly (pts {xy}) (layer {layer}) (width 0))\n")
        else:
            add.append(f'  (fp_poly (pts {xy}) (stroke (width 0) (type solid)) (fill solid) (layer "{layer}") (uuid "{uid}"))\n')
    end = text.rstrip().rfind(")")
    text = text[:end].rstrip() + "\n" + "".join(add) + text[end:]
    parse_sexpr(text)
    return text


def marks_touch_pads(text, marks):
    """Pad'e SILK_GAP'ten yakın işaretlerin sıraları."""
    sh = _shapely()
    if not sh or not marks:
        return []
    G, O = sh
    pads = [G.MultiPoint(p).convex_hull for p in fp_geometry(text)["pads"] if len(p) > 2]
    if not pads:
        return []
    padu = O.unary_union(pads)
    return [i for i, m in enumerate(marks) if G.Polygon(mark_polygon(m)).distance(padu) < SILK_GAP]


HEAVY_STATUS = {"yok": "Courtyard yok", "açık": "Courtyard kapalı değil", "küçük": "Courtyard yetersiz"}


def footprint_issues(r):
    """Analiz sonucundaki sorunlar: [(düzey, metin)]; düzey 'agir' (courtyard yok / açık / yetersiz) | 'uyari' | 'bilgi'."""
    out = []
    exempt = "allow_missing_courtyard" in ((r.get("geo") or {}).get("attr") or [])
    if exempt and r["status"] == "yok":                 # dosyada 'courtyard zorunluluğu yok': eksikliği hata değil
        pass
    elif r["status"] in HEAVY_STATUS:
        out.append(("agir", HEAVY_STATUS[r["status"]]))
    elif r["status"] == "büyük":
        out.append(("uyari", "Courtyard gereğinden büyük"))
    elif r.get("gap", 0) > 0.001:
        out.append(("bilgi", "Courtyard çizgilerinde uç boşluğu"))
    if r.get("shift"):
        out.insert(0, ("agir", "3D model gövdeye göre kaymış"))
    if r.get("attr_new"):
        out.append(("uyari", "Montaj türü eksik / yanlış"))
    for why in r.get("draw_why") or []:
        out.append(("uyari" if why == "silkscreen pad'e değiyor" else "bilgi", why))
    if r.get("model_note"):
        out.append(("uyari", r["model_note"]))
    if r.get("model_outside"):
        out.append(("bilgi", "3D model, model klasörü dışında"))
    return out


# --- eski çizimden şekil seçip öneriye kopyalama ------------------------------------------------
COPY_LAYERS = ("F.SilkS", "F.Fab", "Cmts.User", "Dwgs.User")


def selectable_shapes(text):
    """Footprint'teki seçilebilir çizim şekilleri (kullanıcı işaretleri hariç): [{"node", "pts", "layer"}]; pts çizgi dizisidir."""
    g = fp_geometry(text)
    own = {n.start for prefix in (MARK_PREFIX, FAB_MARK_PREFIX) for n, _ in _mark_nodes(g["root"], prefix)}
    out = []
    for node in g["root"]:
        if not (isinstance(node, list) and node and str(node[0]) in ("fp_line", "fp_rect", "fp_circle", "fp_arc", "fp_poly", "fp_curve")):
            continue
        pts = _shape_pts(node)
        if node.start in own or len(pts) < 2:
            continue
        kind = str(node[0])
        if kind == "fp_rect":
            (ax, ay), (bx, by) = pts[0], pts[1]
            pts = [(ax, ay), (bx, ay), (bx, by), (ax, by), (ax, ay)]
        elif kind == "fp_circle":
            cx, cy, rad = (pts[0][0] + pts[1][0]) / 2, (pts[0][1] + pts[1][1]) / 2, (pts[1][0] - pts[0][0]) / 2
            pts = [(cx + rad * math.cos(2 * math.pi * i / 48), cy + rad * math.sin(2 * math.pi * i / 48)) for i in range(49)]
        elif kind == "fp_poly":
            pts = pts + pts[:1]
        out.append({"node": node, "pts": pts, "layer": _layer(node)})
    return out


def shape_hit(shapes, x, y, reach):
    """(x, y) noktasına reach mm'den yakın şeklin sırası ya da None. Birbirine yakın birkaç şekil varsa en KÜÇÜĞÜ seçilir
    (büyük bir çizginin üstünde duran küçük daire de seçilebilsin)."""
    near = []
    for k, sh in enumerate(shapes):
        best = None
        for (ax, ay), (bx, by) in zip(sh["pts"], sh["pts"][1:]):
            dx, dy = bx - ax, by - ay
            t = max(0.0, min(1.0, ((x - ax) * dx + (y - ay) * dy) / (dx * dx + dy * dy or 1.0)))
            dist = math.hypot(x - ax - t * dx, y - ay - t * dy)
            best = dist if best is None else min(best, dist)
        if best is not None and best <= reach:
            xs, ys = [p[0] for p in sh["pts"]], [p[1] for p in sh["pts"]]
            near.append((best, max(xs) - min(xs) + max(ys) - min(ys), k))
    if not near:
        return None
    closest = min(n[0] for n in near)
    return min((n for n in near if n[0] <= closest + reach / 2), key=lambda n: n[1])[2]


def shapes_in_box(shapes, x0, y0, x1, y1):
    """Tamamı kutunun içinde kalan şekillerin sıraları."""
    x0, x1, y0, y1 = min(x0, x1), max(x0, x1), min(y0, y1), max(y0, y1)
    return [k for k, sh in enumerate(shapes) if all(x0 <= x <= x1 and y0 <= y <= y1 for x, y in sh["pts"])]


def move_points(pts, move):
    """Kopya dönüşümü: move=(dx, dy, ölçek, açı°, merkez x, merkez y). Merkez çevresinde döndür-ölçekle, sonra kaydır."""
    if not move:
        return list(pts)
    dx, dy, scale, angle, cx, cy = move
    a = math.radians(angle)
    c, s = math.cos(a), math.sin(a)
    return [(cx + dx + scale * ((x - cx) * c - (y - cy) * s), cy + dy + scale * ((x - cx) * s + (y - cy) * c)) for x, y in pts]


def _move_node_text(body, move):
    """Şekil düğümünün metnindeki koordinatlara (start, end, center, mid, xy) kopya dönüşümünü uygular."""
    def swap(m):
        x, y = move_points([(float(m.group(2)), float(m.group(3)))], move)[0]
        return f"({m.group(1)} {_fmt(x)} {_fmt(y)}"
    return re.sub(r"\((start|end|center|mid|xy)\s+(-?[\d.]+)\s+(-?[\d.]+)", swap, body)


def shape_snapshot(text, shape):
    """Şeklin metinden bağımsız kopyası (pano): düğüm metni, noktalar, katman."""
    node = shape["node"]
    return {"body": text[node.start:node.end + 1], "pts": list(shape["pts"]), "layer": shape["layer"]}


def copy_shapes(new_text, text, copies, moves=None, sources=None):
    """Özgün metindeki (text) seçili şekilleri istenen katmanla new_text'e ekler. copies: {şekil sırası: katman}.
    Şekil zaten aynı katmanda duruyorsa (yenileme yapılmadı) ikinci kez eklenmez.
    sources verilirse copies ve moves anahtarları kopya numarasıdır ve sources[numara] şekil sırasıdır (aynı şekil birden çok kez)."""
    if not copies:
        return new_text
    shapes = selectable_shapes(text)
    present = {new_text[sh["node"].start:sh["node"].end + 1] for sh in selectable_shapes(new_text)}
    old5 = str(parse_sexpr(new_text)[0]) == "module"
    add = []
    for key, layer in sorted(copies.items()):
        k = sources[key] if sources else key
        if isinstance(k, dict):                      # pano görüntüsü (shape_snapshot): öneri çizimindeki şekil de olabilir
            body, own = k["body"], k["layer"]
        else:
            node, own = shapes[k]["node"], shapes[k]["layer"]
            body = text[node.start:node.end + 1]
        move = (moves or {}).get(key)
        if move and (move[0] or move[1] or move[2] != 1 or move[3]):
            body = _move_node_text(body, move)
        elif layer == own and body in present:
            continue
        body = re.sub(r'\(layer\s+("[^"]*"|[^\s)]+)\)', f"(layer {layer})" if old5 else f'(layer "{layer}")', body, count=1)
        body = re.sub(r'\((uuid|tstamp)\s+("[^"]*"|[^\s)]+)\)',
                      lambda m: f'({m.group(1)} "{uuid.uuid4()}")', body)
        add.append("  " + body + "\n")
    if not add:
        return new_text
    end = new_text.rstrip().rfind(")")
    new_text = new_text[:end].rstrip() + "\n" + "".join(add) + new_text[end:]
    parse_sexpr(new_text)
    return new_text


def silk_outside_courtyard(text, tol=0.02):
    """Silkscreen çizgisi (kullanıcı işaretleri hariç) courtyard'ın dışına taşıyor mu?"""
    sh = _shapely()
    shapes = selectable_shapes(text)
    crt = [s["pts"] for s in shapes if s["layer"] == "F.CrtYd"]
    silk = [s["pts"] for s in shapes if s["layer"] == "F.SilkS"]
    if not sh or not crt or not silk:
        return False
    G, O = sh
    lines = O.unary_union([G.LineString(p) for p in crt])
    areas = list(O.polygonize(lines))
    area = O.unary_union(areas) if areas else G.MultiPoint([p for c in crt for p in c]).convex_hull
    area = area.buffer(tol)
    return any(not area.contains(G.LineString(p)) for p in silk)


def shape_key(shape):
    """Şeklin kimliği: katman ve yuvarlanmış noktalar (seçenek değişip metin yeniden üretilse de aynı kalır)."""
    return shape["layer"], tuple((round(x, 3), round(y, 3)) for x, y in shape["pts"])


def delete_shapes(text, keys):
    """Kimliği verilen çizim şekillerini siler."""
    nodes = [s["node"] for s in selectable_shapes(text) if shape_key(s) in keys] if keys else []
    return _cut_spans(text, nodes) if nodes else text


def _fab_reference_view(text):
    """Önizleme için F.Fab referans yazıları: [(merkez, boy mm, açı)]."""
    out = []
    for n in _fab_reference_nodes(parse_sexpr(text)):
        at = next((x for x in n if is_node(x, "at") and len(x) > 2), None)
        body = text[n.start:n.end + 1]
        size = re.search(r"\(size\s+([\d.]+)", body)
        if at is not None and size:
            out.append(((float(at[1]), float(at[2])), float(size.group(1)), float(at[3]) if len(at) > 3 else 0.0))
    return out


def copies_near_pads(text, lines):
    """Verilen çizgi dizilerinden pad'e SILK_MIN_GAP'ten yakın olanların sayısı."""
    sh = _shapely()
    if not sh or not lines:
        return 0
    G, O = sh
    pads = [G.MultiPoint(p).convex_hull for p in fp_geometry(text)["pads"] if len(p) > 2]
    if not pads:
        return 0
    padu = O.unary_union(pads)
    return sum(G.LineString(p).distance(padu) < SILK_MIN_GAP + SILK_WIDTH / 2 for p in lines if len(p) > 1)


def footprint_view(text, new=False):
    """Footprint metninin o hâlinin çizim ilkelleri (öncesi / sonrası yan yana). new: courtyard 'öneri' renginde."""
    prims = preview_primitives({"geo": fp_geometry(text)}, "incoming")
    if new:
        prims["lines"] = [(a, b, "crt_new" if c == "crt_old" else c) for a, b, c in prims["lines"]]
    prims["refs"] = _fab_reference_view(text)
    return prims


def apply_courtyard(text, r, density=None, attr=True):
    """analyze_courtyard sonucunu footprint metnine uygular: density ('seyrek' | 'orta' | 'siki') verilirse eski
    F.CrtYd şekilleri silinir, o yoğunluğun önerisi kapalı çizgi olarak eklenir; attr düzeltilir.
    Dosya biçimi korunur (KiCad 5 'module' / KiCad 6+ 'footprint')."""
    g = r["geo"]
    old5 = str(g["root"][0]) == "module"
    prop = r["props"].get(density) if density else None
    remove_attr = bool(attr) and r.get("attr_new") == "" and g["attr_node"] is not None and bool(r.get("attr_clear"))
    attr = attr and r.get("attr_new")
    cut = list(g["crt_nodes"]) if prop else []
    if (attr or remove_attr) and g["attr_node"] is not None:
        cut.append(g["attr_node"])
    text = _cut_spans(text, cut)
    if attr:
        line = f"  (attr {r['attr_new']})\n"
        lay = next((c for c in parse_sexpr(text) if is_node(c, "layer")), None)   # kök (layer ...) satırından sonra
        nl = text.find("\n", lay.end if lay is not None else 0) + 1
        text = text[:nl] + line + text[nl:]
    if prop:
        pts = prop["pts"]
        f = lambda v: f"{v:.2f}".rstrip("0").rstrip(".")           # noqa: E731
        if old5:
            tail = f"(layer F.CrtYd) (width {CRT_WIDTH})"
        else:
            tail = f'(stroke (width {CRT_WIDTH}) (type solid)) (layer "F.CrtYd")'
        lines = "".join(f"  (fp_line (start {f(a[0])} {f(a[1])}) (end {f(b[0])} {f(b[1])}) {tail})\n"
                        for a, b in zip(pts, pts[1:] + pts[:1]))
        end = text.rstrip().rfind(")")
        text = text[:end].rstrip() + "\n" + lines + text[end:]
    parse_sexpr(text)                     # yapı sağlam mı
    return text
def free_name(folder, stem, ext, suffix):
    """Klasörde olmayan ad: stem_suffix, gerekirse stem_suffix_2 ..."""
    base = f"{stem}_{suffix}" if suffix else stem
    name, i = base, 2
    while os.path.exists(os.path.join(folder, name + ext)):
        name, i = f"{base}_{i}", i + 1
    return name


def library_symbol_names(path):
    """Kütüphanedeki sembol adları (dosya yoksa boş küme)."""
    if not path or not os.path.exists(path):
        return set()
    with open(path, encoding="utf-8") as f:
        return {str(s[1]) for s in top_symbols(parse_sexpr(f.read()))}


def list_gfx_symbols(path):
    with open(path, encoding="utf-8") as f:
        root = parse_sexpr(f.read())
    return [str(s[1]) for s in top_symbols(root) if not any(is_node(c, "extends") for c in s)]


def load_gfx(path, sym_name, label=None):
    with open(path, encoding="utf-8") as f:
        root = parse_sexpr(f.read())
    for s in top_symbols(root):
        if str(s[1]) == sym_name:
            return gfx_from_symbol(s, label or f"Dosyadan: {os.path.basename(path)} → {sym_name}")
    raise ValueError(f"'{sym_name}' sembolü dosyada bulunamadı.")


def sanitize_name(name):
    name = (name or "").replace(":", "-").replace("\n", " ").strip()
    return name


def build_symbol_node(name, values, gfx):
    """Şablonun yapısını aynen kopyalar; sadece değerleri ve çizimi değiştirir."""
    sym = SList(["symbol", QStr(name)])
    subs_done = False
    for child in TEMPLATE_SYM[2:]:
        if is_node(child, "property"):
            new = SList(child)
            new[2] = QStr(values.get(str(child[1]), ""))
            sym.append(new)
        elif is_node(child, "pin_numbers") or is_node(child, "pin_names"):
            repl = gfx.get(child[0])
            if repl is not None:
                sym.append(repl)
        elif is_node(child, "symbol"):
            if not subs_done:
                for sub in gfx["subs"]:
                    old = str(sub[1])
                    m = re.search(r"_(\d+_\d+)$", old)
                    suffix = m.group(1) if m else "0_1"
                    sym.append(SList([sub[0], QStr(f"{name}_{suffix}")] + list(sub[2:])))
                subs_done = True
        else:
            sym.append(child)
    template_names = {str(c[1]) for c in TEMPLATE_SYM if is_node(c, "property")}
    extra = [(f, v) for f, v in values.items() if is_mfr_field(f) and f not in template_names and str(v or "").strip()]
    if extra:                                        # üretici adları: şablonda yok, bilgi varsa gizli alan olarak son alandan sonra
        model = next(c for c in TEMPLATE_SYM if is_node(c, "property") and str(c[1]) == "Manufacturer Product Number")
        at = max(i for i, c in enumerate(sym) if is_node(c, "property")) + 1
        for f, v in sorted(extra, key=lambda x: (len(x[0]), x[0])):
            new = SList(model)
            new[1], new[2] = QStr(f), QStr(str(v))
            sym.insert(at, new)
            at += 1
    return sym


def save_to_library(path, name, values, gfx, ask_overwrite):
    """Kütüphaneye ekler. Dönüş: 'yeni', 'eklendi', 'güncellendi' veya None (iptal)."""
    name = sanitize_name(name)
    sym = build_symbol_node(name, values, gfx)
    with library_lock(path):
        if not os.path.exists(path):
            root = SList([c for c in TEMPLATE_ROOT if not is_node(c, "symbol")] + [sym])
            with open(path, "w", encoding="utf-8", newline="\n") as f:
                f.write(fmt(root, 0) + "\n")
            return "yeni"

        with open(path, encoding="utf-8") as f:
            text = f.read()
        root = parse_sexpr(text)
        if not root or root[0] != "kicad_symbol_lib":
            raise ValueError("Seçilen dosya bir KiCad sembol kütüphanesi değil.")
        sym_text = fmt(sym, 1)
        existing = [s for s in top_symbols(root) if str(s[1]) == name]
        if existing:
            if not ask_overwrite():
                return None
            s = existing[0]
            new = build_symbol_node(name, _keep_custom(text, s, values), gfx)
            old = _prop_nodes(s)
            last = max(i for i, c in enumerate(new) if is_node(c, "property"))
            have = {str(values.get(sl[0], "")).lower() for sl in DIST_SLOTS} - {""}
            new[last + 1:last + 1] = [old[f] for sl in extra_slots(old) if str(old[sl[0]][2]).lower() not in have
                                      for f in (*sl, *([mfr_field(sl[2])] if mfr_field(sl[2]) in old else []))]   # ek dağıtıcılar (üreticileriyle) korunur
            sym_text = fmt(new, 1)
            new_text = text[:s.start] + sym_text + text[s.end + 1:]
            result = "güncellendi"
        else:
            before = text[:root.end].rstrip()
            new_text = before + "\n\t" + sym_text + "\n" + text[root.end:]
            result = "eklendi"
        parse_sexpr(new_text)  # yazmadan önce yapının sağlam olduğunu kontrol et
        backup_file(path)
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(new_text)
        return result


# ---------------------------------------------------------------------------
# API
# ---------------------------------------------------------------------------
def rank_by_query(products, term):
    """LCSC anahtar sözcüğü gevşek eşleştirir (1pF 0402 aramasında 10uF/100nF gelebilir). Sayı içeren sorgu sözcüklerinden (1pF, 0402)
    ürün metninde (üretici no, açıklama, kılıf...) kelime sınırıyla bulunanların sayısına göre eşleşenleri öne alır; eşit olanların sırası bozulmaz."""
    toks = [t for t in re.split(r"[\s,;]+", str(term or "").strip()) if t and any(ch.isdigit() for ch in t)]
    if not toks or len(products) < 2:
        return products
    pats = [re.compile(r"(?<![0-9A-Za-z.])" + re.escape(t) + r"(?![0-9A-Za-z])", re.I) for t in toks]

    def score(p):
        vals = []
        for v in p.values():                           # iç içe alanlar da (Digi-Key: Description.ProductDescription)
            if isinstance(v, (str, int, float)):
                vals.append(str(v))
            elif isinstance(v, dict):                    # ayrıntılı açıklama alınmaz: "0201 (0603 Metric)" 0603 aramasını yanıltır
                vals += [str(x) for k, x in v.items() if isinstance(x, (str, int, float)) and "Detailed" not in str(k)]
        text = " ".join(vals)
        return sum(1 for rx in pats if rx.search(text))
    return sorted(products, key=lambda p: -score(p))


DK_MAX_RESULTS = 300     # Digi-Key API v4 KeywordSearch: Offset + Limit <= 300 (ProductsCount daha büyük olsa da)


HTTP_TIMEOUT = 15          # saniye: tek bir distribütör isteği (ilk, yani beklenmek zorunda olan sorgu dahil)
SLOW_SECONDS = 10          # parça belli olduktan sonraki paralel sorgularda yanıt için beklenen en uzun süre
SLOW_COOLDOWN = 120        # yanıt vermeyen / sunucu hatası veren distribütör bu kadar süre atlanır
_SLOW_UNTIL = {}           # distribütör anahtarı -> atlanacağı an (süreç genelinde)


class ApiError(Exception):
    pass


class NoMpnFound(ApiError):
    """Hiçbir distribütörde birebir eşleşen ürün bulunamadı. near: birebir olmadığı için atlanan en yakın adaylar ("DFRobot TEL0070")."""

    def __init__(self, msg, near=()):
        super().__init__(msg)
        self.near = list(near)


class PassThrough(Exception):
    """Arama içindeki genel hata yakalayıcıların yutmaması gereken istisnalar (kullanıcı seçimi gerekli / iptal)."""


class SearchCancelled(Exception):
    """Kullanıcı, hassas parça seçimi penceresini iptal etti."""
    pass


LCSC_PAGE_SIZE = 50      # LCSC arama sayfası başına ürün


def _product_lists(node, depth=0):
    """Yanıt ağacındaki ürün listeleri (her öğe productCode taşıyan sözlük)."""
    if depth > 4:
        return
    if isinstance(node, list):
        if node and all(isinstance(x, dict) and "productCode" in x for x in node):
            yield node
    elif isinstance(node, dict):
        for v in node.values():
            yield from _product_lists(v, depth + 1)


class Api:
    MOUSER_URL = "https://api.mouser.com/api/v1.0/search/partnumber"
    DK_TOKEN_URL = "https://api.digikey.com/v1/oauth2/token"
    DK_BASE = "https://api.digikey.com/products/v4/search"

    FARNELL_URL = "https://api.element14.com/catalog/products"

    # LCSC: anahtar gerekmez, LCSC'nin web arayüzünün kullandığı genel uç noktalar.
    LCSC_DETAIL_URL = "https://wmsc.lcsc.com/ftps/wm/product/detail"
    LCSC_SEARCH_URL = "https://wmsc.lcsc.com/ftps/wm/search/v3/global"
    LCSC_LIST_URL = "https://wmsc.lcsc.com/ftps/wm/product/query/list"
    LCSC_HEADERS = {
        "User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                       "(KHTML, like Gecko) Chrome/131.0 Safari/537.36"),
        "Accept": "application/json, text/plain, */*",
        "Accept-Language": "en-US,en;q=0.9",
        "Content-Type": "application/json",
        "Origin": "https://www.lcsc.com",
        "Referer": "https://www.lcsc.com/",
    }

    MOUSER_GAP = 2.0   # Mouser: dakikada en fazla 30 istek
    DK_GAP = 0.5       # Digi-Key: dakikada en fazla 120 istek
    FARNELL_GAP = 0.25  # Farnell: saniyede en fazla 5 istek (hesabındaki plan)
    LCSC_GAP = 0.5      # LCSC: belgelenmiş sınır yok; en fazla saniyede 2 istek (Adem kararı, 02.12.2026; kötüye kullanılmasın)

    def __init__(self, cfg):
        self.cfg = cfg
        self._tok = None
        self._tok_exp = 0
        self._lock = threading.Lock()
        self._last = self._SHARED_LAST        # tüm Api nesneleri aynı hız sınırı kaydını paylaşır (yeni nesne sınırı sıfırlamaz)
        self._local = threading.local()

    @property
    def http(self):
        """İş parçacığı başına bir oturum: bağlantı (TLS) her sorguda yeniden kurulmaz."""
        s = getattr(self._local, "s", None)
        if s is None:
            s = self._local.s = requests.Session()
        return s

    _SHARED_LOCK = threading.Lock()
    _LOCKS = {}
    _SHARED_LAST = {"mouser": 0.0, "dk": 0.0, "farnell": 0.0, "lcsc": 0.0, "tme": 0.0}

    def _throttle(self, which, gap):
        """İki istek arasında en az 'gap' saniye bırakır (hız sınırı). Süreç genelinde ortaktır: farklı Api nesneleri ve iş
        parçacıkları aynı kaydı kullanır. LCSC: saniyede en fazla 2 istek (LCSC_GAP=0.5), arama, liste ve ayrıntı dahil."""
        with self._SHARED_LOCK:
            lock = self._LOCKS.setdefault(which, threading.Lock())
        with lock:                      # yalnız bu distribütör bekler
            wait = self._last[which] + gap - time.time()
            if wait > 0:
                time.sleep(wait)
            self._last[which] = time.time()

    def mouser_ok(self):
        return bool(self.cfg.get("mouser_key"))

    def dk_ok(self):
        return bool(self.cfg.get("dk_id") and self.cfg.get("dk_secret"))

    def farnell_ok(self):
        return bool(self.cfg.get("farnell_key"))

    def tme_ok(self):
        return bool(self.cfg.get("tme_token") and self.cfg.get("tme_secret"))

    # --- TME (API v2, OAuth 2.0 client credentials; 14.05.2026'dan sonra açılan uygulamalar yalnız v2 ile çalışır) ---
    TME_BASE = "https://api.tme.eu"
    TME_GAP = 0.3

    def _tme_headers(self, force=False):
        """Bearer erişim anahtarı (token:secret ile Basic kimlik doğrulamasıyla alınır, ~5 dk geçerli; süresi dolmadan yenilenir)."""
        tok = getattr(self, "_tme_tok", None)
        if force or not tok or tok[1] < time.time() + 20:
            self._throttle("tme", self.TME_GAP)
            r = self.http.post(f"{self.TME_BASE}/auth/token", data={"grant_type": "client_credentials"},
                               auth=(self.cfg["tme_token"], self.cfg["tme_secret"]), timeout=HTTP_TIMEOUT)
            if r.status_code != 200:
                raise ApiError(f"TME girişi başarısız (HTTP {r.status_code}): {r.text[:150]}")
            j = r.json()
            tok = self._tme_tok = (j["access_token"], time.time() + int(j.get("expires_in") or 300))
        return {"Authorization": "Bearer " + tok[0], "Accept": "application/json"}

    def _tme_get(self, path, params):
        for attempt in (0, 1):
            self._throttle("tme", self.TME_GAP)
            r = self.http.get(f"{self.TME_BASE}{path}", headers=self._tme_headers(force=attempt == 1), params=params, timeout=HTTP_TIMEOUT)
            if r.status_code != 401 or attempt:
                break
        if r.status_code != 200:
            raise ApiError(f"TME HTTP {r.status_code}: {r.text[:200]}")
        return r.json()

    def tme_country(self):
        c = (self.cfg.get("tme_country") or self.cfg.get("dk_site") or "DE").strip().upper()
        return "GB" if c == "UK" else c

    def tme_by_mpn(self, mpn):
        """Üretici numarasıyla TME ürünü (birebir eşleşen; yoksa None). Stok ve fiyat kademeleri eklenir: _stock, _prices
        [{amount, price}], _currency, _price_type (TME'de GROSS = KDV dahil olabilir)."""
        c = self.tme_country()
        j = self._tme_get("/products", [("country", c), ("mpns[]", mpn)])
        els = (j.get("data") or {}).get("elements") or []
        nm = norm(mpn)
        p = next((x for x in els if nm in {norm(s) for s in x.get("manufacturer_symbols") or []} or norm(x.get("symbol")) == nm), None)
        if not p:
            return None
        self._tme_attach([p])
        p.setdefault("_prices", [])
        return p

    tme_total = 0

    def tme_search(self, phrase, page=1, limit=50):
        """TME anahtar sözcük araması (sayfalı). Her ürüne stok ve fiyat kademeleri tek istekte eklenir (_stock, _prices, _currency,
        _price_type). Gerçek toplam self.tme_total'da. phrase en az 2, en çok 40 karakter (TME sınırı)."""
        phrase = str(phrase or "").strip()[:40]
        if len(phrase) < 2:
            return []
        c = self.tme_country()
        j = self._tme_get("/products/search", [("country", c), ("phrase", phrase), ("scope[]", "products"), ("scope[]", "counters"),
                                               ("limit", limit), ("page", page)])
        data = j.get("data") or {}
        prods = (data.get("products") or {}).get("elements") or []
        cnt = data.get("counters") or {}
        self.tme_total = _to_int(cnt.get("count") if isinstance(cnt, dict) else None) or (len(prods) if page == 1 else self.tme_total)
        if prods:
            self._tme_attach(prods)
        return prods

    def _tme_attach(self, prods):
        """Ürünlere toplu (50'şer) stok ve fiyat bilgisi ekler; hata olursa ürünler bilgisiz kalır."""
        cur = (self.cfg.get("currency") or "EUR").strip().upper()
        for i in range(0, len(prods), 50):
            chunk = prods[i:i + 50]
            try:
                d = self._tme_get("/products/data", [("country", self.tme_country()), ("currency", cur)]
                                  + [("symbols[]", p["symbol"]) for p in chunk] + [("scope[]", "prices"), ("scope[]", "stock")])
            except ApiError:
                continue
            by = {e.get("symbol"): e for e in (d.get("data") or {}).get("elements") or []}
            for p in chunk:
                e = by.get(p["symbol"]) or {}
                pr = e.get("prices") or {}
                p["_stock"] = e.get("stock_quantity")
                p["_prices"] = [{"amount": x.get("amount"), "price": x.get("price")} for x in pr.get("elements") or []]
                p["_currency"], p["_price_type"] = pr.get("currency") or cur, pr.get("type") or ""

    def lcsc_ok(self):
        """LCSC anahtarsız çalışır; yalnızca ayarlardan kapatılabilir."""
        return bool(self.cfg.get("lcsc_enabled", True))

    def lcsc_detail(self, code):
        """LCSC ürün ayrıntısı. code: 'C25804' gibi LCSC numarası.
        Ürün yoksa None döner."""
        if not self.lcsc_ok():
            return None
        self._throttle("lcsc", self.LCSC_GAP)
        r = self.http.get(self.LCSC_DETAIL_URL, params={"productCode": code},
                          headers=self.LCSC_HEADERS, timeout=HTTP_TIMEOUT)
        if r.status_code != 200:
            raise ApiError(f"LCSC HTTP {r.status_code}: {r.text[:200]}")
        try:
            d = r.json()
        except ValueError:
            raise ApiError("LCSC: JSON olmayan yanıt (bot koruması olabilir).")
        if d.get("code") != 200:
            if d.get("code") == 404:
                return None
            raise ApiError(f"LCSC: {d.get('msg') or d.get('code')}")
        return d.get("result")

    LCSC_PAGE = LCSC_PAGE_SIZE
    lcsc_total = 0          # son lcsc_search_page çağrısındaki toplam ürün sayısı

    def lcsc_search(self, term, page=1):
        """LCSC'de anahtar kelime/üretici no araması. Ürün listesi döner. page: 1'den başlar ("daha fazla" için 2, 3 ...)."""
        return self.lcsc_search_page(term, page)[0]

    def _lcsc_fetch(self, term, page):
        """Tek LCSC arama isteği. Dönüş: (tam eşleşenler, ürün listesi, diğer listeler, ham result)."""
        body = {"keyword": term, "currentPage": int(page), "pageSize": self.LCSC_PAGE}
        self._throttle("lcsc", self.LCSC_GAP)
        r = self.http.post(self.LCSC_SEARCH_URL, json=body,
                           headers=self.LCSC_HEADERS, timeout=HTTP_TIMEOUT)
        if r.status_code != 200:
            raise ApiError(f"LCSC HTTP {r.status_code}: {r.text[:200]}")
        try:
            d = r.json()
        except ValueError:
            raise ApiError("LCSC: JSON olmayan yanıt (bot koruması olabilir).")
        if d.get("code") != 200:
            raise ApiError(f"LCSC: {d.get('msg') or d.get('code')}")
        rr = d.get("result") or {}
        exact = list(rr.get("exactMatchResult") or [])
        vo = rr.get("productSearchResultVO") or {}
        plist = list(vo.get("productList") or [])
        others = [x for lst in _product_lists(rr) for x in lst if x not in exact and x not in plist]
        if os.environ.get("KI_SUPPLY_DEBUG"):
            log_error(f"LCSC search '{term}' page {page}: exact={len(exact)} list={len(plist)} other={len(others)} "
                      f"totalCount={rr.get('totalCount')} totalPage={rr.get('productTotalPage')} "
                      f"vo_keys={ {k: (len(v) if isinstance(v, (list, dict)) else v) for k, v in vo.items()} } "
                      f"topResults={type(rr.get('topResults')).__name__}:{len(rr.get('topResults') or [])} "
                      f"first={[clean(x.get('productCode')) for x in (exact + plist + others)[:4]]}")
            shape = {}
            for k, v in rr.items():
                if isinstance(v, list):
                    shape[k] = f"list[{len(v)}]" + (f" item_keys={list(v[0])[:12]}" if v and isinstance(v[0], dict) else f" first={str(v[:2])[:80]}")
                elif isinstance(v, dict):
                    shape[k] = f"dict keys={list(v)[:12]}"
                else:
                    shape[k] = str(v)[:40]
            log_error(f"LCSC search result shape: {shape}")
        return exact, plist, others, rr

    def _lcsc_list(self, term, page, cid=None):
        """Sayfalı ürün listesi (LCSC'nin ürün listesi sayfasının kullandığı uç nokta): (ürünler, gerçek toplam).
        cid verilirse sitenin kategori sayfasının gövdesi kullanılır (globalKeyword + scene=FULL_MATCH + wmCatalogId; 02.12.2026
        sitenin betiklerinden okundu ve canlı doğrulandı): '1pF capacitor 0402' için 57 alakalı ürün. cid yoksa düz `keyword`
        gövdesi: sözcüklerden herhangi biriyle eşleşeni popülerlik sırasıyla verir (çok sözcüklü metinde alakasız sonuç)."""
        body = {"keyword": term, "currentPage": int(page), "pageSize": self.LCSC_PAGE}
        if cid:
            body = {"keyword": "", "globalKeyword": term, "scene": "FULL_MATCH", "wmCatalogId": cid, "brandIdList": [],
                    "encapValueList": [], "isStock": False, "isOtherSuppliers": False, "isAsianBrand": False, "isDeals": False,
                    "isRohsCert": False, "wmParamNameValueMap": {}, "currentPage": int(page), "pageSize": self.LCSC_PAGE,
                    "sortField": "stock", "sortType": "desc"}      # sitenin 'Availability' sıralaması (canlı doğrulandı 02.12.2026)
        self._throttle("lcsc", self.LCSC_GAP)
        r = self.http.post(self.LCSC_LIST_URL, json=body, headers=self.LCSC_HEADERS, timeout=HTTP_TIMEOUT)
        if r.status_code != 200:
            raise ApiError(f"LCSC HTTP {r.status_code}: {r.text[:200]}")
        try:
            d = r.json()
        except ValueError:
            raise ApiError("LCSC: JSON olmayan yanıt (bot koruması olabilir).")
        if d.get("code") != 200:
            raise ApiError(f"LCSC: {d.get('msg') or d.get('code')}")
        rr = d.get("result") or {}
        items = list(rr.get("dataList") or [])
        total = _to_int(rr.get("actualTotalRow")) or _to_int(rr.get("totalRow"))
        if os.environ.get("KI_SUPPLY_DEBUG"):
            log_error(f"LCSC list '{term}' page {page}: dataList={len(items)} actualTotalRow={rr.get('actualTotalRow')} "
                      f"totalRow={rr.get('totalRow')} keys={list(rr)} first={[clean(x.get('productCode')) for x in items[:4]]}")
        return items, total

    @staticmethod
    def _lcsc_category(rr):
        """Genel arama 'FULL_MATCH' (kategoriye yönlendirme) dediyse sitenin açtığı kategorinin kimliği, yoksa None."""
        if (rr or {}).get("scene") != "FULL_MATCH":
            return None
        for c in rr.get("topResults") or []:
            if isinstance(c, dict) and c.get("catalogId") and not c.get("productCode"):
                return c["catalogId"]
        node = ((rr.get("catalogVOS") or [None])[0]) or {}
        while node.get("childCatelogs"):
            node = node["childCatelogs"][0]
        return node.get("catalogId")

    def lcsc_search_page(self, term, page=1):
        """Dönüş: (ürün listesi, sayfa dolu mu); toplam sayı self.lcsc_total'da.
        1. sayfada önce genel arama (search/v3/global): tam eşleşenler başa eklenir; site metni bir kategoriye yönlendiriyorsa
        (FULL_MATCH, örn. '1pF capacitor 0402' -> Ceramic Capacitors) liste o kategoriyle istenir ve sitedeki sonuçlar gelir. Kategori
        yoksa düz anahtar sözcük listesi (product/query/list). Liste hata verirse genel aramanın sonucuna düşülür.
        KI_SUPPLY_DEBUG=1: yanıt özetleri hata.log'a (ve terminale) yazılır."""
        if not self.lcsc_ok():
            return [], False
        key = (term or "").strip().lower()
        cats = self.__dict__.setdefault("_lcsc_cats", {})
        exact, plist, others, rr = [], [], [], {}
        if int(page) == 1 or key not in cats:
            try:
                exact, plist, others, rr = self._lcsc_fetch(term, 1)
            except ApiError:
                if int(page) == 1:
                    raise                                  # genel arama çalışmıyorsa eskisi gibi hata ver
            cid = self._lcsc_category(rr)
            # Üç durum (canlı gözlem 02.12.2026): PARTIAL_MATCH -> genel aramanın kendi sayfalı ürün listesi (site de bunu gösterir);
            # FULL_MATCH + kategori -> kategori listesi; diğerleri (tam eşleşme) -> düz anahtar sözcük listesi.
            cats[key] = {"mode": "global" if plist else ("cat" if cid else "list"), "cid": cid}
        mode, cid = cats[key]["mode"], cats[key]["cid"]
        items, total, listed = [], 0, False
        if mode == "global":
            if int(page) > 1:
                _e, plist, others, rr = self._lcsc_fetch(term, page)
            items = plist + [x for x in others if x not in plist]
            total = _to_int(rr.get("totalCount")) or len(items)
            listed = True
        else:
            try:
                items, total = self._lcsc_list(term, page, cid if mode == "cat" else None)
                listed = True
            except ApiError as e:
                if os.environ.get("KI_SUPPLY_DEBUG"):
                    log_error(f"LCSC list endpoint failed, falling back: {str(e)[:150]}")
            if not listed and int(page) == 1:
                items, total = plist + others, _to_int(rr.get("totalCount"))
        seen, out = set(), []
        for p in (exact if int(page) == 1 else []) + items:
            code = clean(p.get("productCode"))
            if code and code not in seen:
                seen.add(code)
                out.append(p)
        self.lcsc_total = max(total, len(out))
        return rank_by_query(out, term), len(items) >= self.LCSC_PAGE

    farnell_total = 0

    def farnell_search(self, term, offset=0, n=10):
        """term: 'manuPartNum:XXX' (üretici no) veya 'id:1234567' (Farnell no) ya da 'any:metin'.
        Ürün listesi döner (stok bilgisiyle); gerçek toplam self.farnell_total'da. offset/n: sayfalama (n en çok 50)."""
        store = self.cfg.get("farnell_store") or "de.farnell.com"
        params = {"term": term, "storeInfo.id": store,
                  "resultsSettings.offset": int(offset), "resultsSettings.numberOfResults": int(n),
                  "resultsSettings.responseGroup": "large",
                  "callInfo.responseDataFormat": "JSON", "callInfo.omitXmlSchema": "true",
                  "callInfo.apiKey": self.cfg["farnell_key"]}
        self._throttle("farnell", self.FARNELL_GAP)
        r = self.http.get(self.FARNELL_URL, params=params, timeout=HTTP_TIMEOUT)
        if r.status_code != 200:
            raise ApiError(f"Farnell HTTP {r.status_code}: {r.text[:200]}")
        d = r.json()
        if d.get("Fault") or d.get("fault"):
            raise ApiError("Farnell: " + str(d.get("Fault") or d.get("fault"))[:200])
        # sarmalayıcı adı arama türüne göre değişir (keywordSearchReturn,
        # manufacturerPartNumberSearchReturn, premierFarnellPartNumberReturn)
        for v in d.values():
            if isinstance(v, dict) and "products" in v:
                prods = v.get("products") or []
                self.farnell_total = _to_int(v.get("numberOfResults")) or len(prods)
                for pr in prods:
                    if isinstance(pr, dict):
                        pr["_store"] = store
                return prods
        return []

    def reset(self):
        self._tok = None

    MOUSER_KEYWORD_URL = "https://api.mouser.com/api/v1.0/search/keyword"

    def _mouser_post(self, url, body):
        self._throttle("mouser", self.MOUSER_GAP)
        r = self.http.post(url, params={"apiKey": self.cfg["mouser_key"]}, json=body, timeout=HTTP_TIMEOUT)
        if r.status_code != 200:
            raise ApiError(f"Mouser HTTP {r.status_code}: {r.text[:200]}")
        d = r.json()
        errs = d.get("Errors") or []
        if errs:
            raise ApiError("Mouser: " + "; ".join(str(e.get("Message", e)) for e in errs))
        sr = d.get("SearchResults") or {}
        self.mouser_total = _to_int(sr.get("NumberOfResult"))        # gerçek toplam (50'lik sayfalar halinde gelir)
        return sr.get("Parts") or []

    mouser_total = 0

    def mouser_search(self, pn, start=0):
        """Mouser parça numarası araması; sonuç yoksa ve metin boşluk içeriyorsa (örn. '1pF 0402': parça numarası değil, metin)
        anahtar sözcük araması denenir (v1 /search/keyword, en çok 50 sonuç). Boşluksuz numaralarda yedek arama yapılmaz:
        bilinmeyen üretici numarası 'bulunamadı' kalmalı."""
        parts = [] if start else self._mouser_post(self.MOUSER_URL, {"SearchByPartRequest": {"mouserPartNumber": pn, "partSearchOptions": "None"}})
        if not parts and (start or len(str(pn).split()) > 1):
            parts = self._mouser_post(self.MOUSER_KEYWORD_URL, {"SearchByKeywordRequest": {
                "keyword": " ".join(str(pn).split()), "records": 50, "startingRecord": int(start), "searchOptions": "None"}})
        return parts

    def _dk_headers(self):
        if not self._tok or time.time() > self._tok_exp - 30:
            r = self.http.post(self.DK_TOKEN_URL, data={
                "client_id": self.cfg["dk_id"],
                "client_secret": self.cfg["dk_secret"],
                "grant_type": "client_credentials",
            }, timeout=HTTP_TIMEOUT)
            if r.status_code != 200:
                raise ApiError(f"Digi-Key token alınamadı (HTTP {r.status_code}): {r.text[:200]}")
            j = r.json()
            self._tok = j["access_token"]
            self._tok_exp = time.time() + int(j.get("expires_in", 600))
        return {
            "Authorization": "Bearer " + self._tok,
            "X-DIGIKEY-Client-Id": self.cfg["dk_id"],
            "Content-Type": "application/json",
            # Site ve para birimi Ayarlar'dan (stok, fiyat ve ürün sayfası bu siteye göre)
            "X-DIGIKEY-Locale-Site": self.cfg.get("dk_site") or "DE",
            "X-DIGIKEY-Locale-Currency": self.cfg.get("currency") or "EUR",
            "X-DIGIKEY-Locale-Language": "en",
        }

    def dk_details(self, pn):
        url = f"{self.DK_BASE}/{quote(pn, safe='')}/productdetails"
        headers = self._dk_headers()
        self._throttle("dk", self.DK_GAP)
        r = self.http.get(url, headers=headers, timeout=HTTP_TIMEOUT)
        if r.status_code == 404:
            return None
        if r.status_code != 200:
            raise ApiError(f"Digi-Key HTTP {r.status_code}: {r.text[:200]}")
        d = r.json()
        if d.get("Product"):
            return d["Product"]
        prods = d.get("Products") or []
        return prods[0] if prods else None

    def dk_keyword(self, kw):
        headers = self._dk_headers()
        body = {"Keywords": kw, "Limit": 10,
                "FilterOptionsRequest": {"MarketPlaceFilter": "ExcludeMarketPlace"}}
        self._throttle("dk", self.DK_GAP)
        r = self.http.post(f"{self.DK_BASE}/keyword", headers=headers, json=body, timeout=HTTP_TIMEOUT)
        if r.status_code == 400:      # filtre kabul edilmezse filtresiz tekrar dene
            body.pop("FilterOptionsRequest")
            self._throttle("dk", self.DK_GAP)
            r = self.http.post(f"{self.DK_BASE}/keyword", headers=headers, json=body, timeout=HTTP_TIMEOUT)
        if r.status_code != 200:
            raise ApiError(f"Digi-Key HTTP {r.status_code}: {r.text[:200]}")
        d = r.json()
        seen, out = set(), []
        for p in (d.get("ExactMatches") or []) + (d.get("Products") or []):
            if dk_is_marketplace(p):
                continue
            key = norm(p.get("ManufacturerProductNumber")) + "|" + dk_manufacturer(p)
            if key not in seen:
                seen.add(key)
                out.append(p)
        return out


    DK_PAGE = 50     # Digi-Key v4 KeywordSearch tek istekte en çok 50 ürün döndürür
    DK_MAX = 300     # = DK_MAX_RESULTS (canlı doğrulandı 05.12.2026)

    def dk_list(self, kw, offset=0):
        """Liste araması: stoktaki ürünler, Digi-Key'in KENDİ ilgi sırasıyla (sitede görülen sıra; stoğa göre zorla sıralanmaz: 1pF 0603
        aramasında stok sırası 0201 kılıfları ve TVS diyotları başa getiriyordu), 50'lik sayfa; yüklenen sayfada sorgudaki sayılı sözcükler
        (1pF, 0603, 50V) tam geçenler öne alınır. Digi-Key API en çok 300 ürün verir. Dönüş: (ürünler, toplam, Digi-Key sıraladı mı, tam eşleşen)."""
        if offset >= self.DK_MAX:
            raise ApiError(f"Digi-Key en çok {self.DK_MAX} sonuç verir; aramayı daralt (örn. '{kw} NP0 50V' gibi değer, kılıf, malzeme ekle).")
        headers = self._dk_headers()
        base = {"Keywords": kw, "Limit": min(self.DK_PAGE, self.DK_MAX - offset), "Offset": offset}
        filt = {"MarketPlaceFilter": "ExcludeMarketPlace", "MinimumQuantityAvailable": 1,
                "SearchOptions": ["InStock"]}
        tries = [dict(base, FilterOptionsRequest=filt),
                 dict(base)]
        r, used = None, 0
        for used, body in enumerate(tries):
            self._throttle("dk", self.DK_GAP)
            r = self.http.post(f"{self.DK_BASE}/keyword", headers=headers, json=body, timeout=HTTP_TIMEOUT)
            if r.status_code != 400:    # 400: alan kabul edilmedi, daha sade dene
                break
        if r.status_code != 200:
            raise ApiError(f"Digi-Key HTTP {r.status_code}: {r.text[:200]}")
        d = r.json()
        seen, out = set(), []
        for p in (d.get("ExactMatches") or []) + (d.get("Products") or []):
            if dk_is_marketplace(p):
                continue
            key = norm(p.get("ManufacturerProductNumber")) + "|" + dk_manufacturer(p)
            if key not in seen:
                seen.add(key)
                out.append(p)
        n_exact = len(d.get("ExactMatches") or [])
        if re.search(r"[\s,;]", str(kw).strip()):         # metin araması: sayılı sözcükleri tam geçenler öne (tam eşleşenler en başta kalır)
            out = out[:n_exact] + rank_by_query(out[n_exact:], kw)
        total = d.get("ProductsCount") or len(out)
        return out, total, used == 0, n_exact


def dk_list_with_exact(api, kw, offset=0):
    """dk_list + tam üretici numarası stokta değilse (dk_list yalnız stoktakileri getirir) filtresiz sorgudan listenin BAŞINA eklenir; yoksa
    arama sonuçsuz kalır ya da başka bir ürünü (modül, değerlendirme kartı) gösterir. Tek sözcüklü (numara) aramada ve ilk sayfada çalışır.
    CLI (Otomatik / Yalnız Digi-Key) ve arayüzün ürün seçim listeleri aynı kuralı kullanır. Dönüş: dk_list ile aynı dörtlü."""
    prods, total, srt, n_exact = api.dk_list(kw, offset)
    if not offset and not re.search(r"\s", str(kw).strip()) and hasattr(api, "dk_keyword"):
        nt = norm(kw)

        def same_part(p):
            """Aynı parça: numara birebir ya da yalnız ambalaj sonekiyle farklı (FT232RL-REEL, LM7805CT/NOPB); FT232RLX gibi başka parça değil."""
            m = norm(p.get("ManufacturerProductNumber"))
            return m == nt or (m.startswith(nt) and m[len(nt)] in "-/+#.")
        if not any(norm(p.get("ManufacturerProductNumber")) == nt for p in prods):
            have = {(norm(p.get("ManufacturerProductNumber")), dk_manufacturer(p)) for p in prods}
            extra = [p for p in api.dk_keyword(kw) if same_part(p)
                     and (norm(p.get("ManufacturerProductNumber")), dk_manufacturer(p)) not in have]
            prods, total, n_exact = extra + list(prods), (total or len(prods)) + len(extra), n_exact + len(extra)
    return prods, total, srt, n_exact


Api.dk_list_with_exact = dk_list_with_exact


def mouser_search_url(mfr, mpn, cfg=None):
    """Mouser'ın kendi arama adresi: üretici ve parça numarası '/' (%2F) ile birleşik, üretici adında boşluk '-' olur
    (örn. https://www.mouser.de/en/c/?q=KYOCERA-AVX%2F12065A1R0BAT2A). Adres yanlışsa Mouser bot koruması uyarısı verir.
    mouser.com dışındaki sitelerde yol '/en/c/' ile başlar (mouser.com'da '/c/')."""
    site = ((cfg or {}).get("mouser_site") or "www.mouser.de").strip("/ ")
    m = re.sub(r"\s*/\s*", "-", str(mfr or "").strip())          # 'Vishay / Vitramon' -> 'Vishay-Vitramon'
    m = re.sub(r"\s+", "-", m)
    q = quote((m + "/" if m else "") + str(mpn or "").strip(), safe="-")
    prefix = "" if site.lower().endswith(".com") else "/en"
    return f"https://{site}{prefix}/c/?q={q}"


def dk_open_url(kind, mpn, cfg=None, mfr=""):
    """Tarayıcıda arama adresi (TEST). Farnell çıkarıldı: bot koruması 403 veriyor."""
    return {"mouser": mouser_search_url(mfr, mpn, cfg),
            "lcsc": f"https://www.lcsc.com/search?q={quote(mpn, safe='')}"}[kind]


# ---------------------------------------------------------------------------
# Arama ve alan doldurma
# ---------------------------------------------------------------------------
def norm(s):
    return re.sub(r"\s", "", str(s or "")).upper()


def clean(v):
    v = "" if v is None else str(v).strip()
    return "" if v.upper() == "N/A" else v


def dk_manufacturer(p):
    return clean((p.get("Manufacturer") or {}).get("Name"))


def dk_is_marketplace(p):
    """Marketplace ürünü mü? (Digi-Key'in değil, üçüncü bir satıcının stoğu.)
    Ürünün tüm ambalajları Marketplace işaretliyse True."""
    vs = p.get("ProductVariations") or []
    if p.get("MarketPlace") is True or p.get("Marketplace") is True:
        return True
    return bool(vs) and all(v.get("MarketPlace") is True or v.get("Marketplace") is True for v in vs)


def _dk_vars(p):
    """Marketplace olmayan ambalajlar (hepsi Marketplace ise hepsi)."""
    vs = p.get("ProductVariations") or []
    own = [v for v in vs if not (v.get("MarketPlace") is True or v.get("Marketplace") is True)]
    return own or vs


def dk_variation_numbers(p):
    return [clean(v.get("DigiKeyProductNumber")) for v in _dk_vars(p)
            if clean(v.get("DigiKeyProductNumber"))]


def mfr_match(a, b):
    wa = re.sub(r"[^a-z0-9]", "", (str(a or "").lower().split() or [""])[0])
    wb = re.sub(r"[^a-z0-9]", "", (str(b or "").lower().split() or [""])[0])
    return bool(wa and wb and (wa in wb or wb in wa))


# ---------------------------------------------------------------------------
# Ürün resimleri
# ---------------------------------------------------------------------------
HTTP_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
           "(KHTML, like Gecko) Chrome/120.0 Safari/537.36")
FARNELL_LOCALE = {"de.farnell.com": "de_DE", "uk.farnell.com": "en_GB", "at.farnell.com": "de_AT",
                  "ch.farnell.com": "de_CH", "nl.farnell.com": "nl_NL", "fr.farnell.com": "fr_FR"}


class OptList(list):
    """Seçim penceresi seçenekleri; .images = her satırın resim adresi (yoksa None); .products = satırlara karşılık gelen ham ürün
    kayıtları (daha fazla yüklenince uzar), .dist = distribütör adı: arayüz Digi-Key benzeri tablo ve özellikler paneli çizebilsin."""
    images = None
    products = None
    dist = ""
    no_exact = False     # sorguyla birebir eşleşen ürün yok (adaylar yalnız benzer)
    primary = False      # üretici numarasının ilk çözüldüğü sorgu (diğer distribütörleri yalnız çözülmüş numarayla sorgulayan adım değil)
    total = 0           # distribütörün bildirdiği gerçek toplam (0: bilinmiyor)
    query = ""          # pencerenin arama kutusunda başlangıç metni
    research = None     # pencerede yeni metin aranınca listeyi yerinde yeniler: research(metin) -> None (products/images/more/total güncellenir)


def _abs_url(u):
    u = clean(u)
    if u.startswith("//"):
        u = "https:" + u
    return u if re.match(r"https?://", u, re.I) else ""


def part_image_urls(kind, p):
    """Bir distribütör kaydından (küçük, büyük) resim adresi. Yoksa ('', '')."""
    if not p:
        return "", ""
    if kind == "dk":
        u = _abs_url(p.get("PhotoUrl"))
        return u, u
    if kind == "mouser":
        u = _abs_url(p.get("ImagePath"))
        return u, u
    if kind == "farnell":
        img = p.get("image") or {}
        big, small = _abs_url(img.get("mainImageURL")), _abs_url(img.get("thumbNailImageURL"))
        base = clean(img.get("baseName"))
        if not big and base:      # Farnell'in tarifiyle adres kur
            store = clean(p.get("_store")) or "de.farnell.com"
            loc = "en_US" if clean(img.get("vrntPath")) == "nio/" else FARNELL_LOCALE.get(store, "en_GB")
            big = f"https://{store}/productimages/standard/{loc}/{base.lstrip('/')}"
        if not small and big:
            small = big.replace("/productimages/standard/", "/productimages/thumbnail/")
        return small or big, big or small
    if kind == "tme":
        ph = ((p.get("assets") or {}).get("primary_photo") or {})
        big = _abs_url(ph.get("high_resolution") or ph.get("prime"))
        small = _abs_url(ph.get("thumbnail")) or big
        return small or big, big or small
    if kind == "lcsc":
        imgs = [_abs_url(u) for u in (p.get("productImages") or [])]
        imgs = [u for u in imgs if u]
        big = imgs[0] if imgs else _abs_url(p.get("productImageUrlBig")
                                            or p.get("productImageUrl"))
        small = _abs_url(p.get("productImageUrl")) or big
        return small or big, big or small
    return "", ""


IMAGE_KEYS = {"Digikey": "dk", "LCSC": "lcsc", "Mouser": "mouser", "Farnell": "farnell", "TME": "tme"}


def image_candidates(res, order=None):
    """Resmi olan tüm distribütörler, kullanıcının öncelik sırasıyla; LCSC her zaman en sonda: [(küçük, büyük, kaynak), ...]."""
    names = [n for n in (order or DIST_NAMES) if n in IMAGE_KEYS]
    names += [n for n in DIST_NAMES if n not in names and n in IMAGE_KEYS]
    names = [n for n in names if n != "LCSC"] + ["LCSC"]       # LCSC'nin önceliği her zaman en düşük
    out = []
    for name in names:
        small, big = part_image_urls(IMAGE_KEYS[name], (res or {}).get(IMAGE_KEYS[name]))
        if small or big:
            out.append((small or big, big or small, "Digi-Key" if name == "Digikey" else name))
    return out


def best_image(res, order=None):
    """Gösterilecek resim: kullanıcının distribütör öncelik sırasındaki (ayarda dist_order) ilk resim; LCSC en son denenir.
    order verilmezse varsayılan sıra kullanılır. (küçük, büyük, kaynak)"""
    c = image_candidates(res, order)
    return c[0] if c else ("", "", "")


# Resim isteği: yalnız JPEG/PNG/GIF/WebP istenir; '*/*' düşük öncelikli. 'image/*' ile bazı CDN'ler AVIF gibi
# Pillow'un okuyamadığı biçimi gönderebilir.
IMAGE_ACCEPT = "image/jpeg,image/png,image/gif;q=0.9,image/webp;q=0.8,*/*;q=0.1"


def mouser_orderable(p):
    """Mouser'ın sattığı kayıt mı? Satılmayan kayıtlarda Mouser numarası 'N/A' gelir."""
    return bool(clean(p.get("MouserPartNumber")))


def _price_text(v):
    return f"{v:.4f}" if isinstance(v, (int, float)) and v else ""


# ---------------------------------------------------------------------------
# Yaşam döngüsü (üretimden kalkma). Yalnız Digi-Key ve Mouser güvenilir veri verir; ek sorgu yapılmaz.
# ---------------------------------------------------------------------------
LIFE_LABELS = {"obsolete": "Üretimden kalktı", "nrnd": "Yeni tasarıma önerilmiyor", "active": "Aktif", "unknown": "Bilinmiyor"}


def _life_state(status):
    t = clean(status).lower()
    if not t:
        return "unknown"
    if "obsolete" in t or "discontinued" in t:
        return "obsolete"
    if any(x in t for x in ("not for new", "not recommended", "last time buy", "end of life")):
        return "nrnd"
    return "active"


def dist_lifecycle(dist, p):
    """Tek ürünün durumu: obsolete / nrnd / active / unknown (Digi-Key ve Mouser dışında hep unknown)."""
    p = p or {}
    if dist in ("Digi-Key", "Digikey"):
        if p.get("Discontinued"):
            return "obsolete"
        state = _life_state((p.get("ProductStatus") or {}).get("Status"))
        return "nrnd" if p.get("EndOfLife") and state != "obsolete" else state
    return _life_state(p.get("LifecycleStatus")) if dist == "Mouser" else "unknown"


def part_lifecycle(res):
    """{state, sources, last_buy, replacement}: en kötü durum geçerlidir. Hiç ürün yoksa None."""
    res = res or {}
    if not any(res.get(k) for k in ("dk", "mouser", "farnell", "lcsc", "tme")):
        return None
    dk, mo = res.get("dk") or {}, res.get("mouser") or {}
    found = [(n, dist_lifecycle(n, p)) for n, p in (("Digi-Key", dk), ("Mouser", mo)) if p]
    state = next((x for x in ("obsolete", "nrnd", "active") if any(st == x for _n, st in found)), "unknown")
    out = {"state": state, "sources": [n for n, st in found if st == state], "last_buy": "", "replacement": ""}
    if state in ("obsolete", "nrnd"):
        m = re.match(r"(\d{4})-(\d\d)-(\d\d)", clean(dk.get("DateLastBuyChance")))
        if m:
            out["last_buy"] = f"{m[3]}.{m[2]}.{m[1]}"
        out["replacement"] = clean(mo.get("SuggestedReplacement"))
    return out


def lifecycle_text(life, tr=lambda s: s):
    """Tek satırlık uyarı; aktif parçada boş."""
    if not life or life["state"] == "active":
        return ""
    if life["state"] == "unknown":
        return tr("Yaşam döngüsü bilinmiyor") + " · " + tr("Digi-Key ve Mouser bilgi vermedi")
    bits = [tr(LIFE_LABELS[life["state"]]), ", ".join(life["sources"])]
    if life["last_buy"]:
        bits.append(tr("son sipariş") + " " + life["last_buy"])
    if life["replacement"]:
        bits.append(tr("muadil (Mouser)") + ": " + life["replacement"])
    return " · ".join(bits)


def candidate_info(dist, p):
    """Seçim listesi satırı: Digi-Key liste penceresiyle aynı sütunlar (mfr, mpn, stock, price, desc) ve 'Özellikler' paneli satırları.
    dist: Mouser, Farnell, LCSC. fillable: özellikler listede yok ama ürün ayrıntısı çağrısıyla doldurulabilir (yalnız LCSC)."""
    p = p or {}
    if dist in ("Digi-Key", "Digikey"):
        nums = dk_variation_numbers(p)
        dd = clean((p.get("Description") or {}).get("DetailedDescription"))
        lines = [f"Üretici    : {dk_manufacturer(p)}", f"Üretici no : {clean(p.get('ManufacturerProductNumber'))}",
                 f"Digi-Key no: {', '.join(nums)}", f"Stok       : {p.get('QuantityAvailable') or 0}",
                 f"Durum      : {clean((p.get('ProductStatus') or {}).get('Status'))}",
                 f"Kategori   : {' > '.join(dk_category_names(p))}", ""]
        lines += [f"{k}: {v}" for k, v in dk_params(p).items()]
        if dd:
            lines += ["", dd]
        info = {"mfr": dk_manufacturer(p), "mpn": clean(p.get("ManufacturerProductNumber")), "stock": _to_int(p.get("QuantityAvailable")),
                "price": _price_text(p.get("UnitPrice")), "desc": clean((p.get("Description") or {}).get("ProductDescription")),
                "order": choose_variation(p) or (nums[0] if nums else ""), "url": clean(p.get("ProductUrl")), "datasheet": clean(p.get("DatasheetUrl")),
                "lines": lines, "fillable": False, "life": dist_lifecycle(dist, p)}
        return info
    if dist == "TME":
        pr = (p.get("_prices") or [{}])[0]
        sym = clean(p.get("symbol"))
        lines = [f"Üretici    : {tme_mfr(p)}", f"Üretici no : {tme_mpn(p)}", f"TME no     : {sym}",
                 f"Stok       : {p.get('_stock') if p.get('_stock') is not None else '-'}",
                 f"Durum      : {', '.join(p.get('product_status') or []) or '-'}",
                 f"Kategori   : {clean((p.get('category') or {}).get('name'))}", f"Açıklama   : {clean(p.get('description'))}"]
        return {"mfr": tme_mfr(p), "mpn": tme_mpn(p), "stock": _to_int(p.get("_stock")),
                "price": (f"{pr.get('price')} {p.get('_currency') or ''}".strip() if pr else ""), "desc": clean(p.get("description")),
                "order": tme_mpn(p) or sym, "url": f"https://www.tme.eu/en/details/{sym.lower()}/" if sym else "", "datasheet": "",
                "lines": lines, "fillable": False}
    if dist == "Mouser":
        pb = (p.get("PriceBreaks") or [{}])[0]
        lines = [f"Üretici    : {clean(p.get('Manufacturer'))}", f"Üretici no : {clean(p.get('ManufacturerPartNumber'))}",
                 f"Mouser no  : {clean(p.get('MouserPartNumber')) or 'satılmıyor (N/A)'}",
                 f"Stok       : {_to_int(p.get('AvailabilityInStock'))}", f"Kategori   : {clean(p.get('Category'))}"]
        if clean(p.get("LeadTime")):
            lines.append(f"Temin      : {clean(p.get('LeadTime'))}")
        if clean(p.get("LifecycleStatus")):
            lines.append(f"Durum      : {clean(p.get('LifecycleStatus'))}")
        attrs = [(clean(a.get("AttributeName")), clean(a.get("AttributeValue"))) for a in p.get("ProductAttributes") or []]
        info = {"mfr": clean(p.get("Manufacturer")), "mpn": clean(p.get("ManufacturerPartNumber")),
                "stock": _to_int(p.get("AvailabilityInStock")), "price": clean(pb.get("Price")), "desc": clean(p.get("Description")),
                "order": clean(p.get("MouserPartNumber")), "url": clean(p.get("ProductDetailUrl")),
                # datasheet bağlantısı varsa o (PDF ya da web sayfası fark etmez, süzülmez); yoksa Mouser ürün sayfası
                "datasheet": clean(p.get("DataSheetUrl")) or clean(p.get("ProductDetailUrl")), "life": dist_lifecycle(dist, p)}
        fillable = False
    elif dist == "Farnell":
        pr = (p.get("prices") or [{}])[0]
        lines = [f"Üretici    : {farnell_mfr(p)}", f"Üretici no : {clean(p.get('translatedManufacturerPartNumber'))}",
                 f"Farnell no : {clean(p.get('sku'))}" + (" (makara)" if farnell_is_reel(p) else ""),
                 f"Stok       : {farnell_stock(p)}"]
        attrs = []
        for a in p.get("attributes") or []:
            unit = clean(a.get("attributeUnit"))
            attrs.append((clean(a.get("attributeLabel")), (clean(a.get("attributeValue")) + (" " + unit if unit else "")).strip()))
        ds = next((clean(x.get("url")) for x in p.get("datasheets") or [] if clean(x.get("url"))), "")
        info = {"mfr": farnell_mfr(p), "mpn": clean(p.get("translatedManufacturerPartNumber")), "stock": farnell_stock(p),
                "price": _price_text(pr.get("cost")), "desc": clean(p.get("displayName")), "order": clean(p.get("sku")),
                "url": "", "datasheet": ds}
        fillable = False
    else:                                   # LCSC
        pl = (p.get("productPriceList") or [{}])[0]
        usd = pl.get("usdPrice")
        lines = [f"Üretici    : {lcsc_manufacturer(p)}", f"Üretici no : {clean(p.get('productModel'))}",
                 f"LCSC no    : {clean(p.get('productCode'))}", f"Stok       : {_to_int(p.get('stockNumber'))}",
                 f"Kılıf      : {clean(p.get('encapStandard'))}"]
        attrs = list(lcsc_params(p).items())
        info = {"mfr": lcsc_manufacturer(p), "mpn": clean(p.get("productModel")), "stock": _to_int(p.get("stockNumber")),
                "price": (_price_text(usd) + " USD") if _price_text(usd) else "", "desc": clean(p.get("productIntroEn")) or clean(p.get("productNameEn")),
                "order": clean(p.get("productCode")), "url": lcsc_url(p), "datasheet": clean(p.get("pdfUrl"))}
        fillable = not attrs and bool(clean(p.get("productCode")))
    if attrs:
        lines += [""] + [f"{k}: {v}" for k, v in attrs if k and v]
    if info["desc"]:
        lines += ["", info["desc"]]
    info.update(lines=lines, fillable=fillable)
    return info


def _exact_first(prods, q, keys):
    """Tam eşleşenler (üretici no / sipariş no) başa; sıra korunur."""
    nk = norm(q)
    ex = [p for p in prods if any(norm(p.get(k)) == nk for k in keys)]
    return ex + [p for p in prods if p not in ex]


def _opts_more(opts, cands, more_raw, keyf, linef, imgf, accept=lambda p: True):
    """'Daha fazla yükle': more_raw() ham ürünleri verir; yenileri (tekrarsız) cands'e eklenir, yeni satırlar döner."""
    def load_more():
        have = {keyf(p) for p in cands}
        new = [p for p in more_raw() if accept(p) and keyf(p) not in have]
        cands.extend(new)
        opts.images.extend(imgf(p) for p in new)
        return [linef(p) for p in new]
    return load_more


def _opts_research(opts, cands, search_fn, keyf, linef, imgf, accept=lambda p: True):
    """Seçim penceresindeki arama kutusu: search_fn(metin) -> (ürünler, toplam, daha_fazla_yükleyici | None). Liste yerinde değişir
    (cands, pencerenin döndüreceği ürünle aynı listedir)."""
    def research(q):
        prods, total, more_raw = search_fn(q)
        cands[:] = [p for p in prods if accept(p)][:50]
        opts[:] = [linef(p) for p in cands]
        opts.images[:] = [imgf(p) for p in cands]
        opts.total = total
        opts.more = _opts_more(opts, cands, more_raw, keyf, linef, imgf, accept) if more_raw else None
    return research


def pick_mouser(parts, key, mfr_hint, choose, notes, show_all=False, more=None, total=0, research=None):
    if not parts:
        notes.append("Mouser: sonuç bulunamadı.")
        return None
    # Mouser'ın satmadığı (numarası N/A) kayıtları, satılan alternatif varsa ele
    sold = [p for p in parts if mouser_orderable(p)]
    if sold and len(sold) < len(parts):
        notes.append(f"Mouser: satılmayan (N/A) {len(parts) - len(sold)} kayıt elendi.")
        parts = sold
    elif not sold:
        notes.append("Mouser: bulunan kayıtların hiçbiri Mouser'da satılmıyor (numara N/A).")
    nk = norm(key)
    exact = [p for p in parts if nk in (norm(p.get("MouserPartNumber")),
                                        norm(p.get("ManufacturerPartNumber")))]
    no_exact = not exact
    if show_all:        # bireysel metin araması: hepsi listelenir (tam eşleşenler başta, stoksuzlar dahil); otomatik seçim yok
        parts = exact + [p for p in parts if p not in exact]
        exact, mfr_hint = [], None
    cands = exact or parts
    if mfr_hint and len(cands) > 1:
        same = [p for p in cands if mfr_match(p.get("Manufacturer"), mfr_hint)]
        if len(same) == 1:
            return same[0]
        cands = same or cands
    if len(cands) == 1 and exact:
        return cands[0]
    cands = cands[:50 if show_all else 20]

    def line(p):
        return " | ".join([clean(p.get("Manufacturer")), clean(p.get("ManufacturerPartNumber")),
                           clean(p.get("MouserPartNumber")) or "satılmıyor (N/A)",
                           f"stok {_to_int(p.get('AvailabilityInStock')):,}".replace(",", "."), clean(p.get("Description"))])

    def keyf(p):
        return clean(p.get("MouserPartNumber")) + "|" + clean(p.get("ManufacturerPartNumber"))

    def img(p):
        return part_image_urls("mouser", p)[1]
    opts = OptList(line(p) for p in cands)
    opts.images = [img(p) for p in cands]
    opts.products, opts.dist, opts.total, opts.query = cands, "Mouser", total, key
    if more is not None:
        opts.more = _opts_more(opts, cands, more, keyf, line, img, mouser_orderable)
    if research is not None:
        opts.research = _opts_research(opts, cands, research, keyf, line, img, mouser_orderable)
    opts.no_exact = no_exact
    i = choose("Mouser: doğru parçayı seç", opts)
    if i is None:
        notes.append("Mouser: seçim yapılmadı.")
        return None
    return cands[i]


def pick_dk(prods, key, mfr_hint, choose, notes, show_all=False):
    if not prods:
        notes.append("Digi-Key: sonuç bulunamadı.")
        return None
    nk = norm(key)
    exact = [p for p in prods if norm(p.get("ManufacturerProductNumber")) == nk
             or nk in [norm(x) for x in dk_variation_numbers(p)]]
    no_exact = not exact
    if show_all:        # metin araması: hepsi listelenir (tam eşleşenler başta); otomatik seçim yok
        prods = exact + [p for p in prods if p not in exact]
        exact, mfr_hint = [], None
    if len(exact) > 1 and len({norm(p.get("ManufacturerProductNumber")) for p in exact}) == 1:
        if mfr_hint:
            same = [p for p in exact if mfr_match(dk_manufacturer(p), mfr_hint)]
            if len(same) >= 1:
                exact = same
        if len(exact) > 1:
            # Aynı parça farklı kayıtlarda: biri CT/Digi-Reel sunarken diğeri yalnızca
            # yüksek asgari adetli tam makara olabilir. Digi-Reel > Cut Tape > ilk çıkan.
            def rank(p):
                packs = [clean((v.get("PackageType") or {}).get("Name")).lower()
                         for v in _dk_vars(p)]
                return (0 if any(x.startswith("digi-reel") for x in packs) else
                        1 if any(x.startswith("cut tape") for x in packs) else 2)
            best = min(exact, key=rank)     # eşitlikte ilk çıkan kalır
            why = {0: "Digi-Reel sunan", 1: "Cut Tape sunan", 2: "ilk çıkan"}[rank(best)]
            notes.append(f"Digi-Key: aynı üretici no {len(exact)} kayıtta "
                         f"({', '.join(dk_manufacturer(p) for p in exact)}); {why} kayıt "
                         f"({dk_manufacturer(best)}) seçildi.")
            return best
        return exact[0]
    cands = exact or prods
    if mfr_hint and len(cands) > 1:
        same = [p for p in cands if mfr_match(dk_manufacturer(p), mfr_hint)]
        if len(same) == 1:
            return same[0]
        cands = same or cands
    if len(cands) == 1 and exact:
        return cands[0]
    cands = cands[:50 if show_all else 20]
    opts = OptList(" | ".join([dk_manufacturer(p), clean(p.get("ManufacturerProductNumber")),
                               f"stok {_to_int(p.get('QuantityAvailable')):,}".replace(",", "."),
                               clean((p.get("Description") or {}).get("ProductDescription"))])
                   for p in cands)
    opts.images = [part_image_urls("dk", p)[1] for p in cands]
    opts.no_exact = no_exact              # sorguyla birebir eşleşen yok: otomatik ilk adayı seçmek yanlış parça yazdırır
    i = choose("Digi-Key: doğru parçayı seç", opts)
    if i is None:
        notes.append("Digi-Key: seçim yapılmadı.")
        return None
    return cands[i]


def farnell_mfr(p):
    return clean(p.get("brandName")) or clean(p.get("vendorName"))


def farnell_stock(p):
    return _to_int((p.get("stock") or {}).get("level"))


def farnell_is_reel(p):
    """Farnell makara (re-reel) numarası mı? Sipariş kodu 'RL' ile biter; API'de
    'reeling' / 'packageName' alanları da bunu söyler."""
    return (norm(p.get("sku")).endswith("RL") or p.get("reeling") is True
            or "reel" in clean(p.get("packageName")).lower())


def pick_farnell(prods, key, mfr_hint, choose, notes, show_all=False, more=None, total=0, research=None):
    if not prods:
        notes.append("Farnell: sonuç bulunamadı.")
        return None
    nk = norm(key)
    exact = [p for p in prods if nk in (norm(p.get("translatedManufacturerPartNumber")),
                                        norm(p.get("sku")))]
    no_exact = not exact
    if show_all:        # bireysel metin araması: hepsi listelenir (tam eşleşenler başta, stoksuzlar dahil); otomatik seçim yok
        prods = exact + [p for p in prods if p not in exact]
        exact, mfr_hint = [], None
    if exact:
        # Makara (RL) kayıtlarını ele: kesik bant tercih edilir (makara asgari adet istiyor)
        cut = [p for p in exact if not farnell_is_reel(p)]
        if cut and len(cut) < len(exact):
            notes.append("Farnell: makara (RL) numarası elendi, kesik bant seçildi.")
            exact = cut
        if len(exact) > 1 and all(norm(p.get("translatedManufacturerPartNumber")) == nk for p in exact):
            best = max(exact, key=farnell_stock)
            notes.append(f"Farnell: aynı üretici no ile {len(exact)} kayıt "
                         f"({', '.join(clean(p.get('sku')) for p in exact)}); "
                         f"en yüksek stoklu {clean(best.get('sku'))} seçildi.")
            return best
    cands = exact or prods
    if mfr_hint and len(cands) > 1:
        same = [p for p in cands if mfr_match(farnell_mfr(p), mfr_hint)]
        if len(same) == 1:
            return same[0]
        cands = same or cands
    if len(cands) == 1 and exact:
        return cands[0]
    cands = cands[:50 if show_all else 20]

    def line(p):
        return " | ".join([farnell_mfr(p), clean(p.get("translatedManufacturerPartNumber")),
                           clean(p.get("sku")) + (" (makara)" if farnell_is_reel(p) else ""),
                           f"stok {farnell_stock(p):,}".replace(",", "."), clean(p.get("displayName"))])

    def keyf(p):
        return clean(p.get("sku"))

    def img(p):
        return part_image_urls("farnell", p)[1]
    opts = OptList(line(p) for p in cands)
    opts.images = [img(p) for p in cands]
    opts.products, opts.dist, opts.total, opts.query = cands, "Farnell", total, key
    if more is not None:
        opts.more = _opts_more(opts, cands, more, keyf, line, img)
    if research is not None:
        opts.research = _opts_research(opts, cands, research, keyf, line, img)
    opts.no_exact = no_exact
    i = choose("Farnell: doğru parçayı seç", opts)
    if i is None:
        notes.append("Farnell: seçim yapılmadı.")
        return None
    return cands[i]


def tme_mfr(p):
    return clean((p.get("manufacturer") or {}).get("name"))


def tme_mpn(p):
    return clean((p.get("manufacturer_symbols") or [""])[0])


def pick_tme(prods, key, mfr_hint, choose, notes, show_all=False, more=None, total=0, research=None):
    """TME listesinden ürün seçimi (pick_farnell ile aynı kurallar): birebir eşleşen tek ürün otomatik, aksi halde kullanıcıya sorulur."""
    if not prods:
        notes.append("TME: sonuç bulunamadı.")
        return None
    nk = norm(key)
    exact = [p for p in prods if nk in {norm(s) for s in p.get("manufacturer_symbols") or []} or nk == norm(p.get("symbol"))]
    no_exact = not exact
    if show_all:
        prods = exact + [p for p in prods if p not in exact]
        exact, mfr_hint = [], None
    cands = exact or prods
    if mfr_hint and len(cands) > 1:
        same = [p for p in cands if mfr_match(tme_mfr(p), mfr_hint)]
        if len(same) == 1:
            return same[0]
        cands = same or cands
    if len(cands) == 1 and exact:
        return cands[0]
    cands = cands[:50 if show_all else 20]

    def line(p):
        st = p.get("_stock")
        return " | ".join([tme_mfr(p), tme_mpn(p), clean(p.get("symbol")),
                           "stok " + (f"{st:,}".replace(",", ".") if isinstance(st, int) else "?"), clean(p.get("description"))])

    def keyf(p):
        return clean(p.get("symbol"))

    def img(p):
        return part_image_urls("tme", p)[1]
    opts = OptList(line(p) for p in cands)
    opts.images = [img(p) for p in cands]
    opts.products, opts.dist, opts.total, opts.query = cands, "TME", total, key
    if more is not None:
        opts.more = _opts_more(opts, cands, more, keyf, line, img)
    if research is not None:
        opts.research = _opts_research(opts, cands, research, keyf, line, img)
    opts.no_exact = no_exact
    i = choose("TME: doğru parçayı seç", opts)
    if i is None:
        notes.append("TME: seçim yapılmadı.")
        return None
    return cands[i]


def tme_more_loader(api, term):
    """"Daha fazla yükle": her çağrıda TME aramasının sonraki sayfası; bitince []."""
    state = {"page": 1, "n": 0}

    def more():
        state["page"] += 1
        if (state["page"] - 1) * 50 >= (api.tme_total or 0):
            return []
        return api.tme_search(term, state["page"], 50)
    return more


def mouser_more_loader(api, term):
    """"Daha fazla yükle" için: her çağrıda Mouser anahtar sözcük aramasının sonraki 50 kaydı (startingRecord); bitince []."""
    state = {"start": 0}

    def more():
        state["start"] += 50
        if state["start"] >= (api.mouser_total or 0):
            return []
        return api.mouser_search(term, state["start"])
    return more


def farnell_more_loader(api, term, n=50):
    """"Daha fazla yükle" için: her çağrıda Farnell aramasının sonraki sayfası (offset); bitince []."""
    state = {"off": 0}

    def more():
        state["off"] += n
        if state["off"] >= (api.farnell_total or 0):
            return []
        return api.farnell_search(term, state["off"], n)
    return more


def lcsc_more_loader(api, term):
    """"Daha fazla yükle" için: her çağrıda LCSC'nin sonraki sayfasının ürünleri. Sayfa dolu değilse ya da ürün gelmezse []."""
    state = {"page": 1, "more": True}

    def more():
        if not state["more"]:
            return []
        state["page"] += 1
        prods, full = api.lcsc_search_page(term, state["page"])
        state["more"] = bool(full)
        return prods
    return more


def pick_lcsc(prods, key, mfr_hint, choose, notes, more=None, show_all=False, research=None):
    if not prods:
        notes.append("LCSC: sonuç bulunamadı.")
        return None
    nk = norm(key)
    exact = [p for p in prods if nk in (norm(p.get("productModel")),
                                        norm(p.get("productCode")))]
    no_exact = not exact
    if show_all:        # bireysel metin araması: hepsi listelenir (tam eşleşenler başta, stoksuzlar dahil); otomatik seçim yok
        prods = exact + [p for p in prods if p not in exact]
        exact, mfr_hint = [], None
    if exact:
        # Stoklu kayıt varsa stoksuzları ele
        stocked = [p for p in exact if _to_int(p.get("stockNumber")) > 0]
        if stocked:
            exact = stocked
        if mfr_hint:
            same = [p for p in exact if mfr_match(lcsc_manufacturer(p), mfr_hint)]
            if same:
                exact = same
        if len(exact) == 1:
            return exact[0]
    cands = exact or prods
    if mfr_hint and len(cands) > 1:
        same = [p for p in cands if mfr_match(lcsc_manufacturer(p), mfr_hint)]
        if len(same) == 1:
            return same[0]
        cands = same or cands
    cands = list(cands)[:LCSC_PAGE_SIZE]

    def line(p):
        return " | ".join([lcsc_manufacturer(p), clean(p.get("productModel")), clean(p.get("productCode")),
                           f"stok {_to_int(p.get('stockNumber')):,}".replace(",", "."), clean(p.get("productNameEn"))])

    def keyf(p):
        return clean(p.get("productCode"))

    def img(p):
        return part_image_urls("lcsc", p)[1]
    opts = OptList(line(p) for p in cands)
    opts.images = [img(p) for p in cands]
    opts.products, opts.dist, opts.query = cands, "LCSC", key
    if more is not None:
        opts.more = _opts_more(opts, cands, more, keyf, line, img)
    if research is not None:
        opts.research = _opts_research(opts, cands, research, keyf, line, img)
    opts.no_exact = no_exact
    i = choose("LCSC: doğru parçayı seç", opts)
    if i is None:
        notes.append("LCSC: seçim yapılmadı.")
        return None
    return cands[i]


FARNELL_NO_RE = re.compile(r"^\d{5,8}(RL)?$")
MOUSER_NO_RE = re.compile(r"^\d{2,4}-\S+$")     # Mouser numarası: 595-NE555P, 603-RC0603...


ONLY_KEYS = ("mouser", "dk", "farnell", "lcsc", "tme")
ONLY_NAMES = {"dk": "Digi-Key", "mouser": "Mouser", "farnell": "Farnell", "lcsc": "LCSC", "tme": "TME"}


_FOLLOW_UPS = (("mouser", "Mouser"), ("dk", "Digi-Key"), ("farnell", "Farnell"), ("tme", "TME"), ("lcsc", "LCSC"))
_TOLERANT = ("farnell", "tme", "lcsc")       # bunların hatası aramayı durdurmaz (Mouser / Digi-Key hatası eskisi gibi yükselir)


class _NeedsChoice(Exception):
    pass


def _server_trouble(error):
    t = f"{type(error).__name__} {error}".lower()
    return any(x in t for x in ("timeout", "timed out", "connection", "http 500", "http 502", "http 503", "http 504"))


def _query_together(api, res, mpn, mfr_hint, choose, status, jobs):
    """Parça belli olduktan sonraki distribütör sorguları aynı anda. Yanıt geldikçe işlenir (api.on_partial); birden çok aday
    çıkanların seçimi sonda, sabit sırayla tek tek sorulur. SLOW_SECONDS içinde yanıt vermeyen atlanır ve bir süre sorulmaz."""
    import queue
    labels, notes = dict(_FOLLOW_UPS), {}
    now = time.time()
    for key in list(jobs):
        if _SLOW_UNTIL.get(key, 0) > now:
            del jobs[key]
            notes[key] = [f"{labels[key]}: son sorguda yanıt vermedi, bir süre atlanıyor."]
            res[f"{key}_error"] = "atlandı"
    answers = queue.Queue()

    def run(key, job):
        try:
            answers.put((key, job(), None))
        except Exception as e:  # noqa
            answers.put((key, None, e))
    if jobs:
        status(", ".join(labels[k] for k in jobs) + " sorgulanıyor...")
    for key, job in jobs.items():
        threading.Thread(target=run, args=(key, job), daemon=True).start()      # yanıtsız istek programı bekletmez

    def apply(key, found, chooser):
        own = []
        if key == "mouser":
            res["mouser"] = pick_mouser(found, mpn, mfr_hint, chooser, own)
        elif key == "dk":
            p = pick_dk(found, mpn, mfr_hint, chooser, own)
            if p:
                res["dk"] = p
        elif key == "farnell":
            res["farnell"] = pick_farnell(found, mpn, mfr_hint, chooser, own)
        elif key == "tme":
            res["tme"] = found
            if not found:
                own.append("TME: sonuç bulunamadı.")
        else:
            picked = pick_lcsc(found, mpn, mfr_hint, chooser, own, lcsc_more_loader(api, mpn))
            if picked:
                try:                       # arama sonucu teknik parametrelerin tamamını içermeyebilir
                    full = api.lcsc_detail(clean(picked.get("productCode")))
                except Exception:   # noqa
                    full = None
                res["lcsc"] = full or picked
        notes[key] = own

    def failed(key, e):
        if key not in _TOLERANT or isinstance(e, PassThrough) or _rate_limited(str(e)):
            raise e
        res[f"{key}_error"] = str(e)[:150]
        notes[key] = [f"{labels[key]} hatası: {str(e)[:150]}"]
        if _server_trouble(e):
            _SLOW_UNTIL[key] = time.time() + SLOW_COOLDOWN

    def later(*_):
        raise _NeedsChoice()
    waiting, undecided, deadline = set(jobs), {}, time.time() + SLOW_SECONDS
    while waiting:
        try:
            key, found, error = answers.get(timeout=max(0.0, deadline - time.time()))
        except queue.Empty:
            break
        waiting.discard(key)
        try:
            if error is not None:
                failed(key, error)
            else:
                apply(key, found, later)
        except _NeedsChoice:
            undecided[key] = found
            continue
        except PassThrough:
            raise
        except Exception as e:  # noqa
            failed(key, e)
        hook = getattr(api, "on_partial", None)
        if hook:
            hook(dict(res, notes=res["notes"] + [n for k, _ in _FOLLOW_UPS for n in notes.get(k, [])]))
    for key in waiting:
        notes[key] = [f"{labels[key]}: {SLOW_SECONDS} sn içinde yanıt vermedi, atlandı."]
        res[f"{key}_error"] = "zaman aşımı"
        _SLOW_UNTIL[key] = time.time() + SLOW_COOLDOWN
    for key, _label in _FOLLOW_UPS:
        if key in undecided:
            try:
                apply(key, undecided[key], choose)
            except PassThrough:
                raise
            except SearchCancelled:
                raise
            except Exception as e:  # noqa
                failed(key, e)
    for key, _label in _FOLLOW_UPS:                 # notlar yanıt sırasından bağımsız, hep aynı sırada
        res["notes"].extend(notes.get(key, []))


def search_part(api, query, mode, choose, status, dk_product=None,
                abort_on_cancel=False, only=None, with_lcsc=True, name_dist=None, primary_order=None, always_ask=False):
    """Girilen numarayla (üretici / Mouser / Digi-Key / Farnell / LCSC) arar.

    Akış:
      1) Numara modları (Digi-Key no / Mouser no / Farnell no / LCSC no):
         numara kendi distribütöründe çözülür, üretici numarası oradan alınır.
      2) Anahtar kelime / üretici no: üretici numarası TEK kaynaktan alınır.
         Önce Digi-Key; birden çok sonuç varsa kullanıcı hassas seçim yapar.
         Digi-Key yoksa veya sonuç vermezse sırasıyla LCSC ve Mouser denenir.
      3) Üretici numarası netleşince diğer distribütörler yalnızca bu numarayla
         sorgulanır; hiçbirinde yeniden anahtar kelime araması yapılmaz.

    dk_product: Digi-Key ayrıntısı önceden çekildiyse (BOM taraması) onun sonucu.
    abort_on_cancel: Seçim penceresi iptal edilirse aramayı durdur (arayüz).
                     BOM taramasında False: belirsizlik not olarak geçilir.
    only: bireysel arama; yalnız bu distribütörler ("mouser", "dk", "farnell", "lcsc") sorgulanır, LCSC ise her zaman
          (sembol çizimi, footprint, 3D ve yedek resim için). Sorgulanmayan distribütörün yuvalarına hiçbir şey yazılmaz.
    with_lcsc: False ise (yalnız `only` ile) LCSC de sorgulanmaz; sembol çizimi, footprint ve 3D zaten varsa.
    name_dist: bireysel aramada sembol adının alınacağı distribütör ("Digikey", "Mouser", ...). Sorgulanmadıysa yalnız ad için
          üretici numarasıyla çekilir (res["_name_src"]); o distribütörün yuvaları doldurulmaz.
    primary_order: metin/üretici no aramasında distribütörlerin sorgulanma sırası (ayardaki dist_order: ["Digikey", "Mouser", ...]).
          İlk bulunanda durulur, birden çok ürün çıkarsa hemen sorulur. None: eski sıra (Digi-Key, LCSC, Mouser).
    always_ask: metin araması (arayüz): ilk sorgulanan distribütörde sonuç kesin tek olsa bile seçim penceresi gösterilir
          (tam eşleşenler başta, hepsi listelenir). Distribütör sipariş numarası girişleri (adım 1) etkilenmez."""
    only = {k for k in (only or ()) if k in ONLY_KEYS}

    def want(k):
        # with_lcsc: bool ya da çağrılabilir (seçimden sonra değerlendirilir: GUI'deki EasyEDA sorusu, ekrandaki LCSC verisi).
        # Çağrılabilir arama sonucunu (res) alır; parametresizse (eski kullanım) onsuz çağrılır.
        if k != "lcsc" or not callable(with_lcsc):
            return not only or k in only or (k == "lcsc" and bool(with_lcsc))
        try:
            gate = with_lcsc(res)
        except TypeError:
            gate = with_lcsc()
        return not only or k in only or bool(gate)
    res = {"query": query, "mouser": None, "dk": None, "farnell": None,
           "lcsc": None, "tme": None, "mpn": "", "mpn_source": "", "notes": []}
    notes = res["notes"]
    nq = norm(query)
    mfr_hint = None
    cancelled = []

    def pick_primary(title, opts):
        if getattr(opts, "no_exact", False) and not always_ask and len(opts) == 1:
            # Tek aday ve birebir eşleşen yok (örn. Digi-Key'de CH340G çipi yok, tek sonuç TEL0070 değerlendirme kartı): onu seçmek yanlış
            # parça yazdırır; sıradaki distribütöre geçilir. Hiçbirinde birebir yoksa hata mesajı en yakın adayı söyler.
            first = " ".join(x.strip() for x in str(opts[0]).split("|")[:2]) if len(opts) else "-"
            res.setdefault("_near", []).append(f"{title.split(':')[0]}: {first}")
            notes.append(f"{title.split(':')[0]}: '{query}' ile birebir eşleşen ürün yok (en yakın aday: {first}); sıradaki distribütöre geçildi.")
            return None
        opts.primary = True                  # adım 2: üretici numarası ilk kez burada çözülür (adım 3'te değil)
        i = choose(title, opts)
        if i is None and abort_on_cancel:
            cancelled.append(title)
        return i

    if not api.mouser_ok():
        notes.append("Mouser anahtarı girilmemiş, Mouser atlandı.")
    if not api.dk_ok():
        notes.append("Digi-Key bilgileri girilmemiş, Digi-Key atlandı.")
    if not api.farnell_ok():
        notes.append("Farnell anahtarı girilmemiş, Farnell atlandı.")
    if not api.lcsc_ok():
        notes.append("LCSC kapalı, LCSC atlandı.")

    is_lcsc = mode == "LCSC no" or (mode == "Otomatik"
                                    and re.match(r"^C\d{2,}$", nq))
    is_dk = mode == "Digi-Key no" or (mode == "Otomatik" and nq.endswith("-ND"))
    is_mouser = (mode == "Mouser no" or
                 (mode == "Otomatik" and bool(MOUSER_NO_RE.match(query.strip()))))
    is_farnell = mode == "Farnell no" or (mode == "Otomatik" and FARNELL_NO_RE.match(nq))

    # --- 1) Numara modları: numarayı kendi distribütöründe çöz --------------
    if is_lcsc:
        if not api.lcsc_ok():
            raise ApiError("LCSC kapalı. Ayarlar'dan 'LCSC'yi de sorgula' seçeneğini aç.")
        status("LCSC sorgulanıyor...")
        p = api.lcsc_detail(query.strip().upper())
        if not p:
            raise ApiError(f"LCSC'de '{query}' bulunamadı.")
        res["lcsc"] = p
        res["mpn"] = clean(p.get("productModel")) or query
        res["mpn_source"] = "lcsc"
        mfr_hint = lcsc_manufacturer(p)
    elif is_dk:
        if not api.dk_ok():
            raise ApiError("Digi-Key numarası için Ayarlar'dan Digi-Key bilgilerini gir.")
        status("Digi-Key sorgulanıyor...")
        p = dk_product if dk_product is not None else api.dk_details(query)
        if not p:
            raise ApiError(f"Digi-Key'de '{query}' bulunamadı.")
        res["dk"] = p
        res["mpn"] = clean(p.get("ManufacturerProductNumber")) or query
        res["mpn_source"] = "dk"
        mfr_hint = dk_manufacturer(p)
        if dk_is_marketplace(p):
            notes.append("DİKKAT: Girilen Digi-Key numarası bir Marketplace ürünü "
                         "(Digi-Key'in değil, üçüncü satıcının stoğu).")
    elif is_mouser:
        if not api.mouser_ok():
            raise ApiError("Mouser numarası için Ayarlar'dan Mouser anahtarını gir.")
        status("Mouser sorgulanıyor...")
        m = pick_mouser(api.mouser_search(query), query, None, pick_primary, notes)
        if m:
            res["mouser"] = m
            res["mpn"] = clean(m.get("ManufacturerPartNumber")) or query
            res["mpn_source"] = "mouser"
            mfr_hint = clean(m.get("Manufacturer")) or None
        elif cancelled:
            raise SearchCancelled()
        elif mode == "Mouser no":
            raise ApiError(f"Mouser'da '{query}' bulunamadı.")
    elif is_farnell:
        if api.farnell_ok():
            status("Farnell sorgulanıyor...")
            f = pick_farnell(api.farnell_search("id:" + query), query, None,
                             pick_primary, notes)
            if f:
                res["farnell"] = f
                res["mpn"] = clean(f.get("translatedManufacturerPartNumber")) or query
                res["mpn_source"] = "farnell"
                mfr_hint = farnell_mfr(f)
            elif cancelled:
                raise SearchCancelled()
            elif mode == "Farnell no":
                raise ApiError(f"Farnell'de '{query}' bulunamadı.")
        elif mode == "Farnell no":
            raise ApiError("Farnell numarası için Ayarlar'dan Farnell API anahtarını gir.")

    # --- 2) Üretici numarası: tek kaynak. Sıra: primary_order (kullanıcının distribütör önceliği) ya da eski sıra
    #        (Digi-Key -> LCSC -> Mouser). İlk bulunanda durulur; birden çok ürün çıkarsa HEMEN kullanıcıya sorulur (pick_*),
    #        seçilen ürünün üretici numarasıyla diğer distribütörler sorgulanır (adım 3). -----------------------------
    if not res["mpn"] and only:
        names = ONLY_NAMES
        for k in ONLY_KEYS:
            if k in only and not getattr(api, k + "_ok", lambda: False)():
                raise ApiError(f"{names[k]} için Ayarlar'dan anahtar/bilgi gir ya da etkinleştir.")
    asked = set()           # adım 2'de metinle sorgulanan distribütörler (Digi-Key aynı metinle ikinci kez sorulmaz)
    if not res["mpn"]:
        legacy = ["Digikey", "LCSC", "Mouser", "TME"]       # TME en sonda: yalnız TME anahtarı olan kullanıcı da (BOM taraması dahil) üretici numarasını TME'den çözebilir
        order = [d for d in (primary_order or legacy) if d in NAME_KEYS]
        if only:
            order = [d for d in ("Digikey", "Mouser", "Farnell", "LCSC", "TME") if NAME_KEYS[d] in only]
        avail = {"Digikey": api.dk_ok, "Mouser": api.mouser_ok, "Farnell": api.farnell_ok, "LCSC": api.lcsc_ok,
                 "TME": getattr(api, "tme_ok", lambda: False)}
        order = [d for d in order if avail[d]()]
        say = {("Digikey", True): "Digi-Key sorgulanıyor (birincil)...", ("Digikey", False): "Digi-Key sorgulanıyor (yedek)...",
               ("Mouser", True): "Mouser sorgulanıyor (birincil)...", ("Mouser", False): "Mouser sorgulanıyor (yedek)...",
               ("Farnell", True): "Farnell sorgulanıyor (birincil)...", ("Farnell", False): "Farnell sorgulanıyor (yedek)...",
               ("LCSC", True): "LCSC sorgulanıyor (birincil)...", ("LCSC", False): "LCSC sorgulanıyor (yedek)...",
               ("TME", True): "TME sorgulanıyor (birincil)...", ("TME", False): "TME sorgulanıyor (yedek)..."}
        for n, dist in enumerate(order):
            if res["mpn"]:
                break
            asked.add(dist)
            status(say[(dist, n == 0)])
            if dist == "Digikey":
                p = pick_dk(api.dk_keyword(query), query, mfr_hint, pick_primary, notes,
                            show_all=always_ask or "dk" in only)
                if p:
                    res["dk"] = p
                    res["mpn"] = clean(p.get("ManufacturerProductNumber")) or query
                    res["mpn_source"] = "dk"
                    mfr_hint = dk_manufacturer(p)
                    notes.append(f"Üretici numarası Digi-Key'den alındı: {res['mpn']}")
            elif dist == "TME":
                try:
                    lst = always_ask or "tme" in only
                    found = api.tme_search(query)
                    t = pick_tme(found, query, mfr_hint, pick_primary, notes, show_all=lst, more=tme_more_loader(api, query) if lst else None,
                                 total=getattr(api, "tme_total", 0),
                                 research=(lambda q: (_exact_first(api.tme_search(q), q, ("symbol",)), getattr(api, "tme_total", 0),
                                                      tme_more_loader(api, q))) if lst else None)
                except Exception as e:  # noqa
                    if isinstance(e, PassThrough) or _rate_limited(str(e)):
                        raise
                    t = None
                    notes.append(f"TME hatası: {str(e)[:150]}")
                if t:
                    res["tme"] = t
                    res["mpn"] = tme_mpn(t) or query
                    res["mpn_source"] = "tme"
                    mfr_hint = tme_mfr(t)
                    notes.append(f"Üretici numarası TME'den alındı: {res['mpn']}")
            elif dist == "LCSC":
                picked = None
                try:
                    lst = always_ask or "lcsc" in only
                    picked = pick_lcsc(api.lcsc_search(query), query, mfr_hint, pick_primary, notes,
                                       lcsc_more_loader(api, query), show_all=lst,
                                       research=(lambda q: (_exact_first(api.lcsc_search(q), q, ("productModel", "productCode")),
                                                            getattr(api, "lcsc_total", 0), lcsc_more_loader(api, q))) if lst else None)
                except Exception as e:  # noqa
                    if isinstance(e, PassThrough) or _rate_limited(str(e)):
                        raise
                    notes.append(f"LCSC hatası: {str(e)[:150]}")
                if picked:
                    try:
                        full = api.lcsc_detail(clean(picked.get("productCode")))
                    except Exception:   # noqa
                        full = None
                    res["lcsc"] = full or picked
                    res["mpn"] = clean(picked.get("productModel")) or query
                    res["mpn_source"] = "lcsc"
                    mfr_hint = lcsc_manufacturer(picked)
                    notes.append(f"Üretici numarası LCSC'den alındı: {res['mpn']}")
            elif dist == "Mouser":
                lst = always_ask or "mouser" in only
                m = pick_mouser(api.mouser_search(query), query, mfr_hint, pick_primary, notes, show_all=lst,
                                more=mouser_more_loader(api, query) if lst else None, total=getattr(api, "mouser_total", 0),
                                research=(lambda q: (_exact_first(api.mouser_search(q), q, ("MouserPartNumber", "ManufacturerPartNumber")),
                                                     getattr(api, "mouser_total", 0), mouser_more_loader(api, q))) if lst else None)
                if m:
                    res["mouser"] = m
                    res["mpn"] = clean(m.get("ManufacturerPartNumber")) or query
                    res["mpn_source"] = "mouser"
                    mfr_hint = clean(m.get("Manufacturer")) or None
                    notes.append(f"Üretici numarası Mouser'dan alındı: {res['mpn']}")
            else:
                lst = always_ask or "farnell" in only
                try:
                    found = api.farnell_search("any:" + query, 0, 50) if lst else api.farnell_search("any:" + query)
                except TypeError:                       # eski/sahte arayüz: tek parametre
                    found = api.farnell_search("any:" + query)
                f = pick_farnell(found, query, mfr_hint, pick_primary, notes, show_all=lst,
                                 more=farnell_more_loader(api, "any:" + query) if lst else None, total=getattr(api, "farnell_total", 0),
                                 research=(lambda q: (_exact_first(api.farnell_search("any:" + q, 0, 50), q, ("translatedManufacturerPartNumber", "sku")),
                                                      getattr(api, "farnell_total", 0), farnell_more_loader(api, "any:" + q))) if lst else None)
                if f:
                    res["farnell"] = f
                    res["mpn"] = clean(f.get("translatedManufacturerPartNumber")) or query
                    res["mpn_source"] = "farnell"
                    mfr_hint = farnell_mfr(f)
                    notes.append(f"Üretici numarası Farnell'den alındı: {res['mpn']}")
            if cancelled:
                raise SearchCancelled()
        if not res["mpn"]:
            raise NoMpnFound(f"'{query}' için üretici numarası bulunamadı; "
                             "diğer distribütörler sorgulanmadı.\n" + "\n".join(notes), res.get("_near") or [])

    mpn = res["mpn"]
    hook = getattr(api, "on_primary", None)          # parça belli oldu: arayüz resmi diğer sorguları beklemeden gösterir
    if hook:
        try:
            hook(dict(res))
        except Exception:  # noqa
            log_error(traceback.format_exc())

    # --- 3) Diğer distribütörler: yalnızca üretici numarası ile, AYNI ANDA ----
    jobs = {}
    if api.mouser_ok() and not res["mouser"] and want("mouser"):
        jobs["mouser"] = lambda: api.mouser_search(mpn)
    if api.dk_ok() and not res["dk"] and (norm(mpn) != nq or "Digikey" not in asked) and want("dk"):
        jobs["dk"] = lambda: api.dk_keyword(mpn)
    if api.farnell_ok() and not res["farnell"] and want("farnell"):
        jobs["farnell"] = lambda: api.farnell_search("manuPartNum:" + mpn)
    if getattr(api, "tme_ok", lambda: False)() and not res["tme"] and want("tme"):
        jobs["tme"] = lambda: api.tme_by_mpn(mpn)
    if api.lcsc_ok() and not res["lcsc"] and want("lcsc"):
        jobs["lcsc"] = lambda: api.lcsc_search(mpn)
    _query_together(api, res, mpn, mfr_hint, choose, status, jobs)

    if not (res["mouser"] or res["dk"] or res["farnell"] or res["lcsc"] or res["tme"]):
        raise ApiError(f"'{query}' hiçbir distribütörde bulunamadı.\n" + "\n".join(notes))
    if only and name_dist in NAME_KEYS and not res.get(NAME_KEYS[name_dist]):
        res["_name_src"] = lookup_name_source(api, name_dist, mpn, mfr_hint, notes)
    return res

NUMBER_MODES = ("Digi-Key no", "Mouser no", "Farnell no", "LCSC no")


def search_part_flex(api, query, mode, choose, status, **kw):
    """search_part; distribütör numarası modunda numara bulunamazsa otomatik (üretici numarası) aramaya döner.
    Girilen şey aslında üretici numarasıysa kullanıcı ya da yapay zeka yanlış mod seçmiş olsa da parça bulunur."""
    def warned(res):
        if (getattr(api, "cfg", None) or {}).get("_allow"):          # kullanıcı dışarıda bıraktı: "anahtar girilmemiş / kapalı" notu yanıltır
            res["notes"] = [n for n in res.get("notes") or [] if not ("girilmemiş" in n or "kapalı," in n)]
        line = lifecycle_text(part_lifecycle(res))
        if line:
            res["notes"] = [line] + list(res.get("notes") or [])
        return res
    try:
        return warned(search_part(api, query, mode, choose, status, **kw))
    except ApiError as e:
        if mode not in NUMBER_MODES or "bulunamadı" not in str(e):
            raise
        res = search_part(api, query, "Otomatik", choose, status, **kw)
        res.setdefault("notes", []).append(
            f"'{query}' {mode.replace(' no', '')} numarası olarak bulunamadı; üretici numarası olarak arandı.")
        return warned(res)


def dk_category_names(p):
    names, c = [], p.get("Category") or {}
    while c:
        if c.get("Name"):
            names.append(c["Name"])
        ch = c.get("ChildCategories") or []
        c = ch[0] if ch else None
    return names


def dk_params(p):
    return {clean(x.get("ParameterText")): clean(x.get("ValueText"))
            for x in (p or {}).get("Parameters") or [] if x.get("ParameterText")}


def lcsc_params(p):
    """LCSC paramVOList -> {İngilizce parametre adı: değer}."""
    raw = (p or {}).get("paramVOList") or []
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except ValueError:
            raw = []
    out = {}
    for x in raw:
        k = clean(x.get("paramNameEn"))
        v = clean(x.get("paramValueEn"))
        if k and v and v != "-":
            out[k] = v
    return out


def lcsc_manufacturer(p):
    return clean((p or {}).get("brandNameEn"))


def lcsc_url(p):
    code = clean((p or {}).get("productCode"))
    return clean((p or {}).get("url")) or (
        f"https://www.lcsc.com/product-detail/{code}.html" if code else "")


def guess_ref(text):
    t = text.lower()
    rules = [
        ("U", ("timer",)),      # 555 gibi zamanlayıcı IC'ler: Digi-Key kategorisi "Programmable Timers and Oscillators" osilatör sanılmasın
        ("SW", ("switch",)), ("K", ("relay",)), ("F", ("fuse",)),
        ("Y", ("crystal", "oscillator", "resonator")),
        ("J", ("connector", "header", "terminal block", "socket")),
        ("R", ("resistor", "jumper")), ("C", ("capacitor",)),
        ("L", ("inductor", "ferrite", "choke")),
        ("D", ("diode", "led", "rectifier", "zener", "tvs")),
        ("Q", ("transistor", "mosfet", "fet", "bjt", "igbt")),
    ]
    for ref, words in rules:
        if any(re.search(r"\b" + re.escape(w) + r"s?\b", t) for w in words):
            return ref
    return "U"


def si_value(s):
    m = re.match(r"\s*([\d.]+)\s*([pnuµμmkKMG]?)", s or "")
    if not m:
        return ""
    num, pre = m.groups()
    return num + {"µ": "u", "μ": "u", "K": "k"}.get(pre, pre)


_VOLT_RX = re.compile(r"(?<![\w.])(\d+(?:\.\d+)?)\s*(k?)V(AC|DC)?(?![A-Za-z])", re.I)


def volt_text(s):
    """'25 V' -> '25V', '1 kV' -> '1kV', '275VAC' -> '275VAC' (DC eki yazılmaz). Bulunamazsa ''."""
    m = _VOLT_RX.search(str(s or ""))
    if not m:
        return ""
    num, k, ac = m.groups()
    return f"{num}{'k' if k else ''}V{'AC' if (ac or '').upper() == 'AC' else ''}"


def cap_value(cap, params, desc=""):
    """Kondansatör Value'su: kapasite + birim F + boşluk + anma voltajı ('100uF 25V').
    Voltaj: parametrelerde adı 'voltage' + 'rated' içeren alan (Digi-Key 'Voltage - Rated'), yoksa açıklamadan."""
    v = cap if cap.upper().endswith("F") else cap + "F"
    volt = next((volt_text(val) for k, val in params.items()
                 if re.search(r"voltage", k, re.I) and re.search(r"rated|working", k, re.I) and volt_text(val)), "")
    volt = volt or volt_text(desc)
    return f"{v} {volt}" if volt else v


# Distribütör yuvaları: (ad, numara, üretici no) üçlüsü hiç ayrılmadan taşınır
DIST_NAMES = ("Mouser", "Digikey", "LCSC", "Farnell", "TME")      # kodun ürettiği varsayılan sıra (yuva 1-5)
DIST_SLOTS = [("Distributor" + s, "Distributor Number" + s, "Manufacturer Product Number" + s)
              for s in ("", " 2", " 3", " 4", " 5")]


def mfr_field(mpn_field):
    """Yuvanın üretici ADI alanı: 'Manufacturer Product Number 3' -> 'Manufacturer 3' (ilki 'Manufacturer'). Şablonda yoktur;
    gizli alan olarak yalnız bilgi geldiğinde eklenir. Tanınmayan alan adı için ''."""
    m = re.fullmatch(r"Manufacturer Product Number( \d+)?", str(mpn_field))
    return "Manufacturer" + (m.group(1) or "") if m else ""


MFR_FIELDS = [mfr_field(sl[2]) for sl in DIST_SLOTS]


def is_mfr_field(field):
    return bool(re.fullmatch(r"Manufacturer( \d+)?", str(field)))


def add_hidden_properties(text, wanted, replace=False):
    """wanted: {sembol adı: {alan: değer}}. Alan sembolde yoksa GİZLİ olarak eklenir; varsa yalnız boşsa doldurulur (replace=True: dolunun da
    üstüne yazılır). Boş değer yazılmaz. Dosyanın geri kalanına dokunulmaz."""
    wanted = {k: {f: v for f, v in fv.items() if str(v or "").strip()} for k, fv in (wanted or {}).items()}
    wanted = {k: fv for k, fv in wanted.items() if fv}
    if not wanted:
        return text
    edits = []
    for sym in top_symbols(parse_sexpr(text)):
        props = _prop_nodes(sym)
        for f, v in wanted.get(str(sym[1]), {}).items():
            if f in props and (replace or not str(props[f][2]).strip()) and str(props[f][2]) != str(v):
                edits.append((props[f], str(v)))
    text = _set_prop_values(text, edits) if edits else text
    inserts = []
    for sym in top_symbols(parse_sexpr(text)):
        props = _prop_nodes(sym)
        new = [(f, v) for f, v in wanted.get(str(sym[1]), {}).items() if f not in props]
        if not new:
            continue
        last = [c for c in sym if is_node(c, "property")][-1]
        indent = text[text.rfind("\n", 0, last.start) + 1:last.start]
        block = "".join(f"\n{indent}(property {q(f)} {q(str(v))} (at 0 0 0) (show_name no) (do_not_autoplace no) (hide yes)"
                        f"\n{indent}\t(effects (font (size 1.27 1.27))))" for f, v in new)
        inserts.append((last.end + 1, block))
    for pos, block in sorted(inserts, reverse=True):
        text = text[:pos] + block + text[pos:]
    return text


def extra_slots(props):
    """Kullanıcının kendi dağıtıcıları için şablonun beş yuvasından SONRAKİ alan üçlüleri (Distributor 6, 7 ...)."""
    out = []
    for f in props:
        m = re.fullmatch(r"Distributor (\d+)", str(f))
        if m and int(m.group(1)) > len(DIST_SLOTS):
            sl = (f, f"Distributor Number {m.group(1)}", f"Manufacturer Product Number {m.group(1)}")
            if all(x in props for x in sl):
                out.append((int(m.group(1)), sl))
    return [sl for _n, sl in sorted(out)]


def is_custom_dist(name):
    """Kullanıcının elle eklediği dağıtıcı adı (programın tanıdığı beşinden biri değil)."""
    return bool(str(name or "").strip()) and canon_dist(name) is None


def _keep_custom(text, sym, values):
    """Üzerine yazılan sembolün özel dağıtıcı yuvaları yeni değerlere taşınır (yeni verinin boş bıraktığı bir yuvaya)."""
    props = _prop_nodes(sym)
    values = dict(values)
    for sl in DIST_SLOTS:
        if not all(f in props for f in sl) or not is_custom_dist(str(props[sl[0]][2])):
            continue
        if any(str(values.get(s[0], "")).lower() == str(props[sl[0]][2]).lower() for s in DIST_SLOTS):
            continue                                    # yeni değerlerde zaten var
        free = [s for s in [sl, *reversed(DIST_SLOTS)]
                if not is_custom_dist(values.get(s[0], "")) and not values.get(s[1]) and not values.get(s[2])]
        if free:
            values.update({new: str(props[old][2]) for new, old in zip(free[0], sl)})
    return values


def canon_dist(name):
    """Yazım farklarını tek biçime çevirir (Digi-Key / DigiKey / Digi Key -> Digikey). Bilinmiyorsa None."""
    k = re.sub(r"[^a-z0-9]", "", str(name or "").lower())
    return {"mouser": "Mouser", "digikey": "Digikey", "lcsc": "LCSC", "jlcpcb": "LCSC",
            "farnell": "Farnell", "element14": "Farnell", "tme": "TME"}.get(k)


def dist_by_number(num):
    """Numaranın biçiminden distribütör tahmini (yalnızca uyarı için)."""
    n = norm(num)
    if not n:
        return None
    if n.endswith("-ND"):
        return "Digikey"
    if re.match(r"^C\d{2,}$", n):
        return "LCSC"
    if MOUSER_NO_RE.match(n):
        return "Mouser"
    if FARNELL_NO_RE.match(n):
        return "Farnell"
    return None


def dist_order(cfg):
    o = cfg.get("dist_order")
    if isinstance(o, list) and sorted(o) == sorted(DIST_NAMES):
        return list(o)
    if isinstance(o, list) and sorted(o) == sorted(n for n in DIST_NAMES if n != "TME"):     # 4 distribütörlü eski ayar: TME sona
        return list(o) + ["TME"]
    if cfg.get("dist_first") == "Digikey":          # eski ayardan geçiş
        return ["Digikey", "Mouser", "LCSC", "Farnell", "TME"]
    return list(DIST_NAMES)


NAME_KEYS = {"Mouser": "mouser", "Digikey": "dk", "Farnell": "farnell", "LCSC": "lcsc", "TME": "tme"}   # distribütör -> arama sonucu anahtarı


CUSTOM_NAME = "Custom"      # name_source: sembol adı bir distribütörden alınmaz; kullanıcı girer (varsayılan öneri: üretici numarası)


def name_source(cfg):
    """Sembol adının alındığı distribütör (ayar name_source; geçersizse Digi-Key) ya da "Custom" (kullanıcı girer: öneri üretici numarası).
    Ad yalnız buradan gelir, başka distribütörlerle yapılan aramalar adı değiştirmez."""
    if str(cfg.get("name_source") or "").strip().lower() in ("custom", "ozel", "\u00f6zel"):
        return CUSTOM_NAME
    return canon_dist(cfg.get("name_source")) or "Digikey"


def name_fields(kind, p):
    """Bir distribütör kaydından sembol adı için (kısa açıklama, üretici no). kind: mouser | dk | farnell | lcsc."""
    p = p or {}
    if kind == "dk":
        return clean((p.get("Description") or {}).get("ProductDescription")), clean(p.get("ManufacturerProductNumber"))
    if kind == "mouser":
        return clean(p.get("Description")), clean(p.get("ManufacturerPartNumber"))
    if kind == "farnell":
        return clean(p.get("displayName")), clean(p.get("translatedManufacturerPartNumber"))
    if kind == "tme":
        return clean(p.get("description")), clean((p.get("manufacturer_symbols") or [""])[0])
    return (clean(p.get("productNameEn")) or clean(p.get("productDescEn")), clean(p.get("productModel")))


def lookup_name_source(api, dist, mpn, mfr_hint, notes):
    """Sorgulanmamış distribütörden YALNIZ sembol adı için kayıt çeker (diğer verileri doldurulmaz).
    Dönüş: {"dist", "desc", "mpn"} ya da None (distribütör kullanılamıyor / bulunamadı: not düşülür)."""
    names = {"Mouser": "Mouser", "Digikey": "Digi-Key", "Farnell": "Farnell", "LCSC": "LCSC", "TME": "TME"}
    def first(t, o):                # ad için en uygun ilk aday; kullanıcıyı rahatsız etmez. Birebir eşleşen yoksa kullanılmaz
        return None if getattr(o, "no_exact", False) else 0
    ok = {"Mouser": api.mouser_ok, "Digikey": api.dk_ok, "Farnell": api.farnell_ok, "LCSC": api.lcsc_ok, "TME": getattr(api, "tme_ok", lambda: False)}[dist]()
    if not ok:
        notes.append(f"Sembol adı için {names[dist]} sorgulanamadı (bilgi girilmemiş); ad eldeki verilerden üretildi.")
        return None
    sub = []
    try:
        if dist == "Digikey":
            p = pick_dk(api.dk_keyword(mpn), mpn, mfr_hint, first, sub)
        elif dist == "Mouser":
            p = pick_mouser(api.mouser_search(mpn), mpn, mfr_hint, first, sub)
        elif dist == "Farnell":
            p = pick_farnell(api.farnell_search("manuPartNum:" + mpn), mpn, mfr_hint, first, sub)
        elif dist == "TME":
            p = api.tme_by_mpn(mpn)
        else:
            p = pick_lcsc(api.lcsc_search(mpn), mpn, mfr_hint, first, sub)
    except Exception as e:  # noqa
        if isinstance(e, PassThrough) or _rate_limited(str(e)):
            raise
        notes.append(f"Sembol adı için {names[dist]} sorgulanamadı: {str(e)[:100]}")
        return None
    if not p:
        notes.append(f"Sembol adı için {names[dist]}'de '{mpn}' bulunamadı; ad eldeki verilerden üretildi.")
        return None
    desc, nmpn = name_fields(NAME_KEYS[dist], p)
    notes.append(f"Sembol adı {names[dist]} kaydından alındı (diğer alanlar o distribütörden doldurulmadı).")
    return {"dist": dist, "desc": desc, "mpn": nmpn}


def primary_dist(api, order):
    """Metin/üretici no aramasının ilk sorgulanacağı distribütör: öncelik sırasındaki (ayardaki dist_order) kullanılabilir ilk
    distribütör ("Digikey", "Mouser", "Farnell", "LCSC") ya da None."""
    avail = {"Digikey": api.dk_ok, "Mouser": api.mouser_ok, "Farnell": api.farnell_ok, "LCSC": api.lcsc_ok,
             "TME": getattr(api, "tme_ok", lambda: False)}
    return next((d for d in order if d in avail and avail[d]()), None)


def place_dists(v, order):
    """v: build_values çıktısı (yuvalar DIST_NAMES sırasında). Yuvaları 'order' sırasına dizer."""
    order = list(order) + [n for n in DIST_NAMES if n not in order]          # eksik adlar (örn. 4'lü eski sıra) sona
    data = {DIST_NAMES[i]: (v[s[1]], v[s[2]], v.get(MFR_FIELDS[i], "")) for i, s in enumerate(DIST_SLOTS)}
    for i, s in enumerate(DIST_SLOTS):
        name = order[i]
        v[s[0]], (v[s[1]], v[s[2]], mf) = name, data[name]
        if mf or MFR_FIELDS[i] in v:
            v[MFR_FIELDS[i]] = mf                    # üretici adı da yuvasıyla birlikte yer değiştirir
    return v


# ---------------------------------------------------------------------------
# Sembol adına üretici numarası (V7.7)
# ---------------------------------------------------------------------------
MPN_SOURCE = ("Digikey", "LCSC", "Mouser", "Farnell")     # ada eklenecek numaranın kaynak sırası
DIST_LABEL = {"Digikey": "Digi-Key"}                       # ekranda gösterilen yazım


def mpn_key(s):
    """Karşılaştırma için: yalnız harf ve rakam, büyük harf (EEE-FK1E101P = eeefk1e101p)."""
    return re.sub(r"[^0-9A-Z]", "", str(s or "").upper())


def slot_mpns(values):
    """{distribütör: üretici no} — yuva sırasından bağımsız, yuvanın adına göre."""
    out = {}
    for sl in DIST_SLOTS:
        c, mpn = canon_dist(values.get(sl[0], "")), clean(values.get(sl[2], ""))
        if c and mpn and c not in out:
            out[c] = mpn
    return out


def name_mpn(values, fallback=""):
    """Ada eklenecek numara ve kaynağı: Digi-Key > (arama sonucu) > LCSC > Mouser > Farnell."""
    m = slot_mpns(values)
    if m.get("Digikey"):
        return m["Digikey"], "Digikey"
    if clean(fallback):
        return clean(fallback), next((d for d in MPN_SOURCE if mpn_key(m.get(d)) == mpn_key(fallback)), "")
    return next(((m[d], d) for d in MPN_SOURCE if m.get(d)), ("", ""))


def name_has_mpn(name, mpn):
    k = mpn_key(mpn)
    return bool(k) and (any(mpn_key(t) == k for t in str(name).split())
                        or mpn_key(name).endswith(k))


def name_with_mpn(name, mpn):
    """'CAP ALUM 100UF 20% 25V SMD' + 'EEE-FK1E101P' -> 'CAP ALUM 100UF 20% 25V SMD EEE-FK1E101P'.
    Numara adda zaten varsa ad değişmez."""
    name, mpn = sanitize_name(name), sanitize_name(mpn)
    if not mpn or name_has_mpn(name, mpn):
        return name or mpn
    return f"{name} {mpn}".strip()


def mpn_mismatches(values, ref):
    """Numarası 'ref'ten farklı yuvalar: [(distribütör, üretici no)]."""
    k = mpn_key(ref)
    return [(d, n) for d, n in slot_mpns(values).items() if k and mpn_key(n) != k]


def spice_value(s, ref="R"):
    """Value alanından SPICE değeri. Büyük/küçük harf yazımları tanınır (0.1UF, 22NF, 1000PF, 4.7UH).
    R: M = mega -> bin katı 'k' yazılır (SPICE'ta M = mili). C/L: M = mili (1MH = 1 mH).
    C ve L'de önek yoksa (0.1, 10F) '' döner: birimsiz değer farad/henry sayılacağı için yazılmaz."""
    m = re.match(r"\s*(\d+(?:\.\d+)?|\.\d+)\s*([A-Za-zµμΩ]*)", s or "")
    if not m:
        return ""
    num, word = m.groups()
    p = word[:1]
    ref = (ref or "R").upper()
    if ref == "R":
        if p == "M":                      # büyük M = mega (miliohm küçük m ile yazılır)
            return f"{float(num) * 1000:g}k"
        if p in ("k", "K"):
            return num + "k"
        if p == "m":
            return num + "m"
        if p in ("G", "g"):
            return num + "G"
        if p in ("", "R", "r", "Ω", "o", "O"):
            return num
        return ""
    # C, L
    pre = {"p": "p", "n": "n", "u": "u", "µ": "u", "μ": "u", "m": "m"}.get(p.lower() if p not in "µμ" else p)
    if not pre:
        return ""
    return num + pre


def _prop_nodes(sym):
    return {str(c[1]): c for c in sym if is_node(c, "property") and len(c) > 2}


def _set_prop_values(text, edits):
    """edits: [(property düğümü, yeni değer)]. Yalnızca değer metni değişir; biçim korunur."""
    rx = re.compile(r'^(\(property\s+"(?:[^"\\]|\\.)*"\s+)"(?:[^"\\]|\\.)*"')
    for node, val in sorted(edits, key=lambda x: -x[0].start):
        seg = text[node.start:node.end + 1]
        new = rx.sub(lambda m: m.group(1) + q(val), seg, count=1)
        text = text[:node.start] + new + text[node.end + 1:]
    return text


def plan_dist_order(text, order):
    """Kütüphanedeki her sembolde 5 distribütör yuvasını 'order' sırasına dizer.
    Dönüş: (yeni metin, rapor sözlüğü)."""
    root = parse_sexpr(text)
    rep = {"ok": [], "changed": [], "missing": [], "dup": [], "unknown": [], "mismatch": []}
    edits = []
    for s in top_symbols(root):
        name = str(s[1])
        props = _prop_nodes(s)
        need = [f for sl in DIST_SLOTS for f in sl]
        if any(f not in props for f in need):
            if any(is_node(c, "property") for c in s):
                rep["missing"].append(name)
            continue
        trip = [tuple(str(props[f][2]) for f in sl) for sl in DIST_SLOTS]
        data, bad = {}, None
        for nm, num, mpn in trip:
            c = canon_dist(nm)
            if is_custom_dist(nm):
                continue
            if not c:
                if nm.strip() or num.strip() or mpn.strip():
                    bad = ("unknown", f"{name}: '{nm or '(ad boş)'}' {num}")
                    break
                continue
            if c in data and (num.strip() or mpn.strip()) and any(data[c]):
                bad = ("dup", f"{name}: {c} iki yuvada ({data[c][0]} / {num})")
                break
            if c not in data or not any(data[c]):
                data[c] = (num, mpn)
            g = dist_by_number(num)
            if g and g != c:
                rep["mismatch"].append(f"{name}: adı {c}, numarası {num} ({g} biçiminde)")
        if bad:
            rep[bad[0]].append(bad[1])
            continue
        room = sum(not is_custom_dist(nm) for nm, _num, _mpn in trip)      # özel dağıtıcılar kendi yuvalarında kalır
        names = list(order)
        for o in reversed(order):
            if len(names) > room and not any(data.get(o, ())):
                names.remove(o)
        if len(names) > room:
            rep["unknown"].append(f"{name}: özel dağıtıcı yüzünden boş yuva kalmadı")
            continue
        rest = iter([(o, *data.get(o, ("", ""))) for o in names])
        new = [t if is_custom_dist(t[0]) else next(rest) for t in trip]
        if new == trip:
            rep["ok"].append(name)
            continue
        rep["changed"].append(name)
        for sl, old, nw in zip(DIST_SLOTS, trip, new):
            for f, a, b in zip(sl, old, nw):
                if a != b:
                    edits.append((props[f], b))
    return _set_prop_values(text, edits), rep


def plan_sim_fill(text):
    """R/C/L sembollerinde boş Sim alanlarını Value'dan doldurur. Dönüş: (yeni metin, rapor)."""
    root = parse_sexpr(text)
    rep = {"filled": [], "fixed": [], "has": [], "missing": [], "novalue": [], "pins": []}
    edits = []
    for s in top_symbols(root):
        name = str(s[1])
        props = _prop_nodes(s)
        ref = str(props["Reference"][2]).strip().upper() if "Reference" in props else ""
        if ref not in ("R", "C", "L"):
            continue
        if any(f not in props for f in ("Sim.Device", "Sim.Params", "Sim.Pins")):
            rep["missing"].append(name)
            continue
        val = spice_value(str(props.get("Value", ["", "", ""])[2]), ref)
        cur = str(props["Sim.Params"][2]).strip()
        if str(props["Sim.Device"][2]).strip() or cur:
            # Önceki sürümün hatası: C/L için öneksiz değer (c=0.1 = 0,1 F). Doğrusu bulunursa onar.
            if ref in ("C", "L") and re.fullmatch(r"[cl]=[\d.]+", cur.lower()) and val \
                    and cur.lower() != f"{ref.lower()}={val}":
                edits.append((props["Sim.Params"], f"{ref.lower()}={val}"))
                rep["fixed"].append(f"{name}: {cur} → {ref.lower()}={val}")
            else:
                rep["has"].append(name)
            continue
        if not val:
            rep["novalue"].append(f"{name}: Value = '{props.get('Value', ['', '', ''])[2]}' "
                                  "(önek yok veya okunamadı)")
            continue
        try:
            pins = symbol_pins(gfx_from_symbol(s, ""))
        except ValueError:
            pins = set()
        if pins != {"1", "2"}:
            rep["pins"].append(f"{name}: pinler {', '.join(sorted(pins)) or 'yok'}")
            continue
        edits += [(props["Sim.Device"], ref), (props["Sim.Params"], f"{ref.lower()}={val}"),
                  (props["Sim.Pins"], "1=+ 2=-")]
        rep["filled"].append(f"{name}: {ref.lower()}={val}")
    return _set_prop_values(text, edits), rep


# ---------------------------------------------------------------------------
# Kütüphane bakımı: eski sembollerin adına üretici no ekleme (V7.7)
# ---------------------------------------------------------------------------
_HEAD_RX = re.compile(r'\((symbol|extends|lib_id)\s+"(?:[^"\\]|\\.)*"')


def _rename_heads(text, edits):
    """edits: [(düğüm, yeni ad)]. Yalnız düğümün başındaki adı değiştirir; geri kalan biçim aynen kalır."""
    for node, new in sorted(edits, key=lambda x: -x[0].start):
        m = _HEAD_RX.match(text, node.start)
        if not m:
            raise ValueError(f"Beklenmeyen yapı (konum {node.start}).")
        text = text[:node.start] + f"({m.group(1)} {q(new)}" + text[m.end():]
    return text


def _sub_renames(sym, old, new):
    """Sembolün çizim alt birimleri (ESKİ_0_1 -> YENİ_0_1)."""
    out = []
    for c in sym:
        if is_node(c, "symbol") and len(c) > 1:
            sub = str(c[1])
            m = re.search(r"_(\d+_\d+)$", sub)
            if sub.startswith(old + "_") or m:
                out.append((c, new + (sub[len(old):] if sub.startswith(old + "_") else "_" + m.group(1))))
    return out


def rename_symbol_text(text, old, new):
    """Tek sembolü (ve alt birimleri, ona bağlı extends'leri) yeniden adlandırır. Şemalardaki 'KÜTÜPHANE:ESKİ' bağlantılarına DOKUNMAZ."""
    syms = top_symbols(parse_sexpr(text))
    if not any(str(s[1]) == old for s in syms):
        raise ValueError(f"'{old}' sembolü yok.")
    if any(str(s[1]) == new for s in syms):
        raise ValueError(f"'{new}' adlı sembol zaten var.")
    edits = []
    for s in syms:
        if str(s[1]) == old:
            edits.append((s, new))
            edits += _sub_renames(s, old, new)
        for c in s:
            if is_node(c, "extends") and len(c) > 1 and str(c[1]) == old:
                edits.append((c, new))
    return _rename_heads(text, edits)


def plan_rename_mpn(text):
    """Adında üretici no olmayan sembollerin sonuna ekler. Numara: Digi-Key > LCSC > Mouser > Farnell
    yuvası (yoksa ilk dolu üretici no alanı). Dönüş: (yeni metin, rapor, {eski ad: yeni ad})."""
    root = parse_sexpr(text)
    syms = top_symbols(root)
    taken = {str(s[1]) for s in syms}
    rep = {"renamed": [], "has": [], "nompn": [], "clash": [], "mismatch": []}
    plan = {}
    for s in syms:
        name = str(s[1])
        props = {k: str(v[2]) for k, v in _prop_nodes(s).items()}
        mpn, src = name_mpn(props)
        if not mpn:
            mpn = next((clean(props.get(sl[2])) for sl in DIST_SLOTS if clean(props.get(sl[2]))), "")
        if not mpn:
            rep["nompn"].append(name)
            continue
        for d, n in mpn_mismatches(props, mpn):
            rep["mismatch"].append(f"{name}: {DIST_LABEL.get(src, src or '?')} {mpn} ≠ {DIST_LABEL.get(d, d)} {n}")
        if name_has_mpn(name, mpn):
            rep["has"].append(name)
            continue
        new = name_with_mpn(name, mpn)
        if new in taken:
            rep["clash"].append(f"{name} → {new} (bu ad zaten var)")
            continue
        taken.add(new)
        plan[name] = new
        rep["renamed"].append(f"{name}  →  {new}")
    edits = []
    for s in syms:
        name = str(s[1])
        if name in plan:
            edits.append((s, plan[name]))
            edits += _sub_renames(s, name, plan[name])
        for c in s:                                   # türetilmiş semboller: (extends "ESKİ")
            if is_node(c, "extends") and len(c) > 1 and str(c[1]) in plan:
                edits.append((c, plan[str(c[1])]))
    return _rename_heads(text, edits), rep, plan


def plan_sch_rename(text, nick, plan):
    """Şema dosyasında 'TAKMA_AD:ESKİ' bağlantılarını ve şema içindeki sembol kopyalarını yeni ada çevirir.
    Dönüş: (yeni metin, değişen yerleşik sembol sayısı, başka takma adla bulunanlar)."""
    root = parse_sexpr(text)
    edits, placed, other = [], 0, set()

    def split(lid):
        return lid.split(":", 1) if ":" in lid else ("", lid)

    def walk(node):
        nonlocal placed
        for c in node:
            if not isinstance(c, list):
                continue
            if is_node(c, "lib_id") and len(c) > 1:
                lib, nm = split(str(c[1]))
                if nm in plan:
                    if lib == nick:
                        edits.append((c, f"{nick}:{plan[nm]}"))
                        placed += 1
                    else:
                        other.add(f"{lib}:{nm}")
            elif is_node(c, "lib_symbols"):
                for s in c:
                    if is_node(s, "symbol") and len(s) > 1:
                        lib, nm = split(str(s[1]))
                        if lib == nick and nm in plan:
                            edits.append((s, f"{nick}:{plan[nm]}"))
                            edits.extend(_sub_renames(s, nm, plan[nm]))
                continue
            walk(c)
    walk(root)
    return (_rename_heads(text, edits) if edits else text), placed, sorted(other)


# ---------------------------------------------------------------------------
# Kütüphane bakımı: boş distribütör yuvalarını doldurma (V7.4)
# ---------------------------------------------------------------------------
def scan_slots(sym):
    """Sembolün 4 yuvası. Dönüş: (props, {ad: (yuva no, numara, üretici no)}, boş yuvalar, hata metni)."""
    props = _prop_nodes(sym)
    if any(f not in props for sl in DIST_SLOTS for f in sl):
        return props, None, None, "distribütör alanları eksik (önce 25 alana tamamla)"
    have, empty = {}, []
    for i, sl in enumerate(DIST_SLOTS):
        nm, num, mpn = (str(props[f][2]).strip() for f in sl)
        c = canon_dist(nm)
        if is_custom_dist(nm):
            if not (num or mpn):
                empty.append(i)
            continue
        if not c:
            if nm or num or mpn:
                return props, None, None, f"bilinmeyen distribütör adı '{nm or '(boş)'}'"
            empty.append(i)
            continue
        if not (num or mpn):          # adı yazılı ama boş yuva
            empty.append(i)
            continue
        if c in have:
            return props, None, None, f"{c} iki yuvada"
        have[c] = (i, num, mpn)
    return props, have, empty, ""


def _best(cands, stock):
    return max(cands, key=stock) if cands else None


def find_at(api, dist, mpn, maker_ok=None):
    """Tam üretici numarasıyla bir distribütörde arar; birden fazla aday varsa en yüksek stoklu.
    maker_ok(üretici adı) -> bool: LCSC'de üreticisi diğer distribütörlerde de görünen adaylar öne alınır (hiçbiri yoksa hepsi kalır).
    Dönüş: (numara, o distribütördeki üretici no, stok, üretici) veya None."""
    nk = norm(mpn)
    if dist == "Mouser":
        if not api.mouser_ok():
            return None
        c = [x for x in api.mouser_search(mpn)
             if mouser_orderable(x) and norm(x.get("ManufacturerPartNumber")) == nk]
        b = _best(c, lambda x: _to_int(x.get("AvailabilityInStock")))
        return b and (clean(b.get("MouserPartNumber")), clean(b.get("ManufacturerPartNumber")),
                      _to_int(b.get("AvailabilityInStock")), clean(b.get("Manufacturer")))
    if dist == "Digikey":
        if not api.dk_ok():
            return None
        c = [x for x in api.dk_keyword(mpn) if norm(x.get("ManufacturerProductNumber")) == nk]
        b = _best(c, lambda x: _to_int(x.get("QuantityAvailable")))
        return b and (choose_variation(b), clean(b.get("ManufacturerProductNumber")),
                      _to_int(b.get("QuantityAvailable")), dk_manufacturer(b))
    if dist == "Farnell":
        if not api.farnell_ok():
            return None
        c = [x for x in api.farnell_search("manuPartNum:" + mpn)
             if norm(x.get("translatedManufacturerPartNumber")) == nk]
        c = [x for x in c if not farnell_is_reel(x)] or c
        b = _best(c, farnell_stock)
        return b and (clean(b.get("sku")), clean(b.get("translatedManufacturerPartNumber")),
                      farnell_stock(b), farnell_mfr(b))
    if dist == "TME":
        if not getattr(api, "tme_ok", lambda: False)():
            return None
        p = api.tme_by_mpn(mpn)
        if not p or (norm(tme_mpn(p)) != nk and nk not in {norm(x) for x in p.get("manufacturer_symbols") or []}):
            return None
        return (tme_mpn(p) or clean(p.get("symbol")), tme_mpn(p) or mpn, _to_int(p.get("_stock")), tme_mfr(p))
    if dist == "LCSC":
        if not api.lcsc_ok():
            return None
        c = [x for x in api.lcsc_search(mpn) if norm(x.get("productModel")) == nk]
        if maker_ok:
            c = [x for x in c if maker_ok(lcsc_manufacturer(x))] or c
        b = _best(c, lambda x: _to_int(x.get("stockNumber")))
        return b and (clean(b.get("productCode")), clean(b.get("productModel")),
                      _to_int(b.get("stockNumber")), lcsc_manufacturer(b))
    return None


def mpn_from_number(api, dist, num):
    """Üretici no boşsa distribütör numarasından bulur."""
    n = num.strip()
    if dist == "Digikey" and api.dk_ok():
        p = api.dk_details(n)
        return clean(p.get("ManufacturerProductNumber")) if p else ""
    if dist == "Mouser" and api.mouser_ok():
        x = [p for p in api.mouser_search(n) if norm(p.get("MouserPartNumber")) == norm(n)]
        return clean(x[0].get("ManufacturerPartNumber")) if x else ""
    if dist == "Farnell" and api.farnell_ok():
        x = api.farnell_search("id:" + n)
        return clean(x[0].get("translatedManufacturerPartNumber")) if x else ""
    if dist == "LCSC" and api.lcsc_ok():
        p = api.lcsc_detail(n)
        return clean(p.get("productModel")) if p else ""
    return ""


def is_generic_desc(s):
    """Boş veya genel yer tutucu açıklama mı? ('Resistor', 'Unpolarized capacitor', 'Ceramic Capacitors')"""
    s = (s or "").strip()
    return not s or (len(s) <= 30 and not re.search(r"\d", s))


def mpn_from_name(api, name, order):
    """Sembolün hiçbir distribütör kaydı yoksa üretici numarasını sembol adının SONUNDAN bulur: son sözcük, olmazsa son iki, son üç sözcük
    (bazı numaralar boşluk içerir, örn. 'FRC0402J103 TS'). Aday, sıradaki distribütörlerde TAM eşleşme verirse kabul edilir; böylece adın
    sonundaki rastgele bir kelime numara sayılmaz. Dönüş: (numara ya da '', ilk bulan distribütör)."""
    tokens = str(name or "").split()
    for n in (1, 2, 3):
        if len(tokens) < n:
            break
        cand = " ".join(tokens[-n:])
        for d in order:
            hit = find_at(api, d, cand)
            if hit and hit[0]:
                return cand, d
    return "", ""


def plan_fill_dists(api, text, order, progress, stop, only=None, same_maker=None):
    """Boş yuvaları diğer distribütörlerden doldurur (dolu alanlara dokunmaz).
    progress(i, n, ad); stop: threading.Event. only: yalnızca bu sembol adları (None = hepsi).
    Dönüş: (kayıt düzenlemeleri, Description önerileri, rapor)."""
    root = parse_sexpr(text)
    syms = top_symbols(root)
    rep = {"add": [], "notfound": [], "skip": [], "nompn": [], "err": [], "full": 0,
           "stopped": False, "n_add": 0, "ds": [], "desc": [], "desc_auto": [], "from_name": [], "mfr": {}}
    edits, desc_edits = [], []
    for i, s in enumerate(syms, start=1):
        name = str(s[1])
        if only is not None and name not in only:
            continue
        if not any(is_node(c, "property") for c in s):
            continue
        if stop.is_set():
            rep["stopped"] = True
            break
        props, have, empty, err = scan_slots(s)
        if err:
            rep["skip"].append(f"{name}: {err}")
            continue
        missing = [d for d in order if d not in have]
        if not missing:
            rep["full"] += 1
        progress(i, len(syms), name)
        # Üretici no: öncelik sırasındaki ilk dolu kayıttan
        mpn = next((have[d][2] for d in order if d in have and have[d][2]), "")
        from_dist = ""
        if not have:                      # hiçbir kayıt yok: numara sembol adının sonundan, distribütörlerde doğrulanarak bulunur
            try:
                mpn, first = mpn_from_name(api, name, order)
            except Exception as e:  # noqa
                if _rate_limited(str(e)):
                    rep["err"].append(f"{name}: sorgu sınırı aşıldı, tarama durdu")
                    rep["stopped"] = True
                    break
                rep["err"].append(f"{name}: numara aranırken hata: {str(e)[:120]}")
                continue
            if not mpn:
                rep["nompn"].append(f"{name}: hiçbir distribütör kaydı yok ve sembol adının sonundaki numara hiçbir distribütörde bulunamadı")
                continue
            rep["from_name"].append(f"{name}: üretici numarası sembol adından alındı: {mpn} ({first})")
        try:
            if not mpn:
                for d in order:
                    if d in have and have[d][1]:
                        mpn = mpn_from_number(api, d, have[d][1])
                        if mpn:
                            from_dist = d
                            break
        except Exception as e:  # noqa
            if _rate_limited(str(e)):
                rep["err"].append(f"{name}: sorgu sınırı aşıldı, tarama durdu")
                rep["stopped"] = True
                break
        if not mpn:
            rep["nompn"].append(f"{name}: üretici numarası bulunamadı")
            continue
        lines, nf, dk_new = [], [], ""
        known = []                                    # bu parçanın diğer distribütörlerde görünen üreticileri (LCSC adayı seçiminde)
        if same_maker and "Digikey" in have and have["Digikey"][1] and api.dk_ok():
            try:
                dk_p = api.dk_details(have["Digikey"][1])
                known += [dk_manufacturer(dk_p)] if dk_p else []
            except Exception:  # noqa
                pass
        missing = sorted(missing, key=lambda d: d == "LCSC")      # LCSC en sonda: önce diğerlerinin üreticileri bilinsin
        if from_dist:      # dolu yuvanın boş üretici no alanı, kendi numarasından bulundu
            edits.append((props[DIST_SLOTS[have[from_dist][0]][2]], mpn))
            lines.append(f"    {from_dist:<8} ← üretici no {mpn}   (kendi numarasından)")
            rep["n_add"] += 1
        for d in missing:
            if stop.is_set():
                break
            try:
                ok = (lambda m, kn=tuple(known): any(same_maker(m, k) for k in kn if k)) if (d == "LCSC" and same_maker and known) else None
                hit = find_at(api, d, mpn, maker_ok=ok) if ok else find_at(api, d, mpn)
            except Exception as e:  # noqa
                if _rate_limited(str(e)):
                    rep["err"].append(f"{name}: {d} sorgu sınırı aşıldı, tarama durdu")
                    stop.set()
                    rep["stopped"] = True
                    break
                rep["err"].append(f"{name}: {d} hatası: {str(e)[:120]}")
                continue
            if not hit or not hit[0]:
                nf.append(d)
                continue
            num, dmpn, stock, mfr = hit
            known.append(mfr)
            if d == "Digikey":
                dk_new = num
            # yuva: aynı adlı boş yuva, yoksa ilk boş yuva
            slot = next((j for j in empty if canon_dist(str(props[DIST_SLOTS[j][0]][2])) == d), None)
            if slot is None:
                slot = next((j for j in empty if not str(props[DIST_SLOTS[j][0]][2]).strip()), None)
            if slot is None:
                rep["skip"].append(f"{name}: {d} için boş yuva yok")
                continue
            empty.remove(slot)
            sl = DIST_SLOTS[slot]
            edits += [(props[sl[0]], d), (props[sl[1]], num), (props[sl[2]], dmpn)]
            if mfr:
                rep["mfr"].setdefault(name, {})[MFR_FIELDS[slot]] = mfr      # yeni yuvanın üretici adı (ek sorgu gerekmez)
            st = f"{stock:,}".replace(",", ".")
            lines.append(f"    {d:<8} ← {num}   (üretici no {dmpn}, {mfr}, stok {st})")
            rep["n_add"] += 1
        # Datasheet ve Description yalnızca Digi-Key kaydından (Footprint/Value/Reference değişmez)
        dk_num = have["Digikey"][1] if "Digikey" in have else dk_new
        if dk_num and api.dk_ok() and not stop.is_set():
            try:
                p = api.dk_details(dk_num)
            except Exception as e:  # noqa
                p = None
                rep["err"].append(f"{name}: Digi-Key ayrıntısı alınamadı: {str(e)[:100]}")
            if p:
                ds = clean(p.get("DatasheetUrl"))
                ds = "https:" + ds if ds.startswith("//") else ds
                if ds and "Datasheet" in props and str(props["Datasheet"][2]).strip() != ds:
                    edits.append((props["Datasheet"], ds))
                    old = str(props["Datasheet"][2]).strip() or "(boş)"
                    rep["ds"].append(f"{name}\n    eski: {old}\n    yeni: {ds}")
                dd = clean((p.get("Description") or {}).get("DetailedDescription"))
                old = str(props.get("Description", ["", "", ""])[2]).strip()
                if dd and "Description" in props and old != dd:
                    if is_generic_desc(old):   # boş / şablon metni: onaysız yazılır
                        edits.append((props["Description"], dd))
                        rep["desc_auto"].append(f"{name}: '{old or '(boş)'}' → {dd}")
                    else:
                        desc_edits.append((props["Description"], dd))
                        rep["desc"].append(f"{name}\n    eski: {old}\n    yeni: {dd}")
        if lines:
            rep["add"].append(f"{name}   [{mpn}]\n" + "\n".join(lines))
        if nf:
            rep["notfound"].append(f"{name}   [{mpn}]: {', '.join(nf)}")
    return edits, desc_edits, rep


def choose_variation(p):
    vs = _dk_vars(p)
    prefs = ("Digi-Reel", "Cut Tape", "Bulk", "Tube", "Tray", "Bag", "Box", "Tape & Reel")
    for pref in prefs:
        for v in vs:
            if clean((v.get("PackageType") or {}).get("Name")).startswith(pref):
                return clean(v.get("DigiKeyProductNumber"))
    return dk_variation_numbers(p)[0] if dk_variation_numbers(p) else ""


def build_values(res, order=None, name_dist=None):
    """name_dist: sembol adının alınacağı distribütör (name_source(cfg)). Verilmezse eski kural: Digi-Key > Mouser > Farnell > LCSC."""
    v = {f: "" for f in FIELD_NAMES}
    for f in KEEP_TEMPLATE_VALUE:
        v[f] = TEMPLATE_VALUES.get(f, "")
    m, d = res.get("mouser") or {}, res.get("dk") or {}
    fa = res.get("farnell") or {}
    l = res.get("lcsc") or {}
    mpn = clean(res.get("mpn"))
    tm = res.get("tme") or {}
    params = lcsc_params(l)
    params.update(dk_params(d))   # aynı ad varsa Digi-Key değeri öncelikli
    for k, val in tme_params(tm).items():          # TME teknik tablosu vermez: değer ve voltaj açıklamadan (diğerlerinde varsa onlar kalır)
        params.setdefault(k, val)
    desc = (clean((d.get("Description") or {}).get("ProductDescription")) or clean(m.get("Description"))
            or clean(fa.get("displayName")) or clean(l.get("productNameEn"))
            or clean(l.get("productDescEn")) or clean(tm.get("description")))
    tkey = select_template(res)
    if tkey == "genel":
        ref = guess_ref(" ".join(dk_category_names(d) + [
            desc, clean(m.get("Category")), clean(l.get("parentCatalogName")),
            clean(l.get("catalogName")), clean(l.get("productNameEn")), clean((tm.get("category") or {}).get("name"))]))
        if ref in ("R", "C", "L", "D", "Q"):   # tür tanınmadıysa sınıflandırmaya güvenme
            ref = "U"
    else:
        ref = BUILTIN_TEMPLATES[tkey][1]

    value = {"R": params.get("Resistance"), "C": params.get("Capacitance"),
             "L": params.get("Inductance")}.get(ref) or ""
    if ref in ("R", "C", "L") and value:
        value = si_value(value) or value      # 10kΩ -> 10k, 100nF -> 100n (KiCad değeri)
    sim = spice_value(value, ref) if ref in ("R", "C", "L") and value else ""   # Sim, Value'dan bağımsız
    if ref == "C" and value:
        value = cap_value(value, params, desc)    # 100n -> "100nF 50V" (V7.7: voltaj şemada görünsün)
    ds = (clean(d.get("DatasheetUrl")) or clean(m.get("DataSheetUrl"))
          or next((clean(x.get("url")) for x in fa.get("datasheets") or [] if clean(x.get("url"))), "")
          or clean(l.get("pdfUrl")))
    if ds.startswith("//"):
        ds = "https:" + ds

    v["Reference"] = ref
    v["Value"] = value or mpn
    v["Datasheet"] = ds
    # Description alanı: Digi-Key detaylı açıklaması > Mouser > Farnell > LCSC
    v["Description"] = (clean((d.get("Description") or {}).get("DetailedDescription"))
                        or clean(m.get("Description")) or clean(fa.get("displayName"))
                        or clean(l.get("productDescEn")) or clean(l.get("productNameEn")) or clean(tm.get("description")) or desc)
    v["Distributor Number"] = clean(m.get("MouserPartNumber"))
    v["Manufacturer Product Number"] = clean(m.get("ManufacturerPartNumber"))
    v["Distributor Number 2"] = choose_variation(d) if d else ""
    v["Manufacturer Product Number 2"] = clean(d.get("ManufacturerProductNumber"))
    v["Distributor Number 3"] = clean(l.get("productCode"))
    v["Manufacturer Product Number 3"] = clean(l.get("productModel"))
    v["Distributor Number 4"] = clean(fa.get("sku"))
    v["Manufacturer Product Number 4"] = clean(fa.get("translatedManufacturerPartNumber"))
    for i, mf in enumerate((clean(m.get("Manufacturer")), dk_manufacturer(d) if d else "", lcsc_manufacturer(l),
                            farnell_mfr(fa) if fa else "", tme_mfr(tm) if tm else "")):
        if mf:
            v[MFR_FIELDS[i]] = mf                    # her dağıtıcı yuvasının kendi üretici adı (aynı ürünün üreticileri farklı olabilir)
    v["Distributor Number 5"] = clean(tm.get("symbol"))
    v["Manufacturer Product Number 5"] = clean((tm.get("manufacturer_symbols") or [""])[0])
    if sim:
        v["Sim.Device"] = ref
        v["Sim.Params"] = f"{ref.lower()}={sim}"
        v["Sim.Pins"] = "1=+ 2=-"
    v["ki_keywords"] = (REF_KEYWORDS.get(ref, "") + " " + mpn).strip()
    v["ki_fp_filters"] = (BUILTIN_TEMPLATES[tkey][2] if tkey != "genel"
                          else REF_FP_FILTERS.get(ref, ""))
    for i, s in enumerate(DIST_SLOTS):      # kodun sırası: Mouser, Digikey, LCSC, Farnell
        v[s[0]] = DIST_NAMES[i]
    place_dists(v, order or list(DIST_NAMES))
    # Sembol adı = Digi-Key kısa açıklaması + üretici no (V7.7; numara Digi-Key'den, yoksa tek kaynaktan)
    name = name_with_mpn(desc.upper(), clean(d.get("ManufacturerProductNumber")) or mpn)
    if name_dist == CUSTOM_NAME:         # özel: ad bir distribütör açıklamasından üretilmez; öneri yalnız üretici numarası (kullanıcı değiştirir)
        name = mpn or name
    elif name_dist in NAME_KEYS:           # ad yalnız seçilen distribütörün kaydından (kaydı yoksa yalnız-ad sorgusundan)
        k = NAME_KEYS[name_dist]
        ns = res.get("_name_src") or {}
        if res.get(k):
            n_desc, n_mpn = name_fields(k, res[k])
        elif ns.get("dist") == name_dist:
            n_desc, n_mpn = clean(ns.get("desc")), clean(ns.get("mpn"))
        else:
            n_desc = n_mpn = ""
        if n_desc:
            name = name_with_mpn(n_desc.upper(), n_mpn or mpn)
    return name, v, tkey


def pin_list_text(names, limit=12):
    """Pin/pad numaraları doğal sırayla (1, 2, 10, 100; 'A1, A2' gibi harfli olanlar da), uzunsa ilk limit tanesi ve '+N daha'."""
    key = lambda t: [(0, int(x), "") if x.isdigit() else (1, 0, x) for x in re.split(r"(\d+)", str(t)) if x != ""]
    items = sorted(names, key=key)
    txt = ", ".join(str(x) for x in items[:limit])
    return txt + (f"  (+{len(items) - limit} daha)" if len(items) > limit else "")


def _break_line(pairs, unit=""):
    """Fiyat kademeleri tek satırda: [(adet, fiyat), ...] -> '1+: 0,16 €, 10+: 0,12 €, ...' (adede göre sıralı, tümü)."""
    out = []
    for q, p in sorted({(int(q), str(p)) for q, p in pairs if p not in (None, "")}, key=lambda t: t[0]):
        out.append(f"{q}+: {p}" + (f" {unit}" if unit and not any(not (c.isdigit() or c in " .,") for c in p) else ""))
    return ", ".join(out)


def _breaks(items, qkey, pkey):
    """Satırlardan (adet, fiyat) çiftleri; adedi okunamayan kademe atlanır."""
    pairs = []
    for b in items or []:
        try:
            pairs.append((int(b.get(qkey) or 0), b.get(pkey)))
        except (TypeError, ValueError):
            continue
    return pairs


def info_text(res, currency=""):
    """Stok ve teknik bilgi metni. Her distribütör için TÜM fiyat kademeleri de yazılır (Mouser, Digi-Key, Farnell, LCSC).
    currency: Digi-Key ve Farnell fiyatlarında gösterilecek para birimi (ayardaki)."""
    L = []
    m, d = res.get("mouser"), res.get("dk")
    if res.get("notes"):
        L += ["NOTLAR", "-" * 40] + res["notes"] + [""]
    if m:
        L += ["MOUSER", "-" * 40,
              f"Mouser no      : {clean(m.get('MouserPartNumber'))}",
              f"Üretici        : {clean(m.get('Manufacturer'))}",
              f"Stok           : {clean(m.get('Availability')) or '-'}",
              f"Stok (adet)    : {clean(m.get('AvailabilityInStock')) or '0'}"]
        for o in m.get("AvailabilityOnOrder") or []:
            L.append(f"Siparişte      : {o.get('Quantity')} adet / {o.get('Date', 'tarih yok')}")
        L += [f"Temin süresi   : {clean(m.get('LeadTime')) or '-'}",
              f"Min. sipariş   : {clean(m.get('Min')) or '-'}",
              f"Yaşam döngüsü  : {clean(m.get('LifecycleStatus')) or '-'}",
              f"Sayfa          : {clean(m.get('ProductDetailUrl'))}"]
        mbr = [(q, clean(b.get("Price")) + (" " + b["Currency"] if b.get("Currency") and not any(
            not (c.isdigit() or c in " .,") for c in clean(b.get("Price"))) else ""))
               for q, b in ((int(b.get("Quantity") or 0), b) for b in m.get("PriceBreaks") or [])]
        if mbr:
            L.append("Fiyat kademeleri: " + _break_line(mbr))
        L.append("")
    if d:
        L += ["DIGI-KEY", "-" * 40,
              f"Üretici        : {dk_manufacturer(d)}",
              f"Durum          : {clean((d.get('ProductStatus') or {}).get('Status')) or '-'}",
              f"Toplam stok    : {d.get('QuantityAvailable', '-')}",
              f"Kategori       : {' > '.join(dk_category_names(d)) or '-'}",
              f"Sayfa          : {clean(d.get('ProductUrl'))}"]
        for var in d.get("ProductVariations") or []:
            L.append(f"  {clean(var.get('DigiKeyProductNumber'))} | "
                     f"{clean((var.get('PackageType') or {}).get('Name'))} | "
                     f"stok {var.get('QuantityAvailableforPackageType', '?')} | "
                     f"min {var.get('MinimumOrderQuantity', '?')}")
        cv = choose_variation(d)
        var = next((v for v in _dk_vars(d) if clean(v.get("DigiKeyProductNumber")) == cv), (d.get("ProductVariations") or [{}])[0])
        dbr = _break_line(_breaks(var.get("StandardPricing"), "BreakQuantity", "UnitPrice"), currency)
        if dbr:
            L.append(f"Fiyat kademeleri ({clean(var.get('DigiKeyProductNumber'))}): " + dbr)
        params = dk_params(d)
        if params:
            L += ["", "TEKNİK ÖZELLİKLER (Digi-Key)", "-" * 40]
            L += [f"{k}: {val}" for k, val in params.items()]
        L.append("")
    fa = res.get("farnell")
    if fa:
        st = fa.get("stock") or {}
        L += ["FARNELL", "-" * 40,
              f"Farnell no     : {clean(fa.get('sku'))}",
              f"Üretici        : {farnell_mfr(fa)}",
              f"Durum          : {clean(fa.get('productStatus')) or '-'}",
              f"Stok (adet)    : {st.get('level', '-')}",
              f"Temin süresi   : {st.get('leastLeadTime', '-')} gün",
              f"Ambalaj        : {clean(fa.get('packageName')) or ('makara (RL)' if farnell_is_reel(fa) else '-')}",
              f"Ambalaj adedi  : {fa.get('packSize', '-')}",
              f"Açıklama       : {clean(fa.get('displayName'))}"]
        fbr = _break_line(_breaks(fa.get("prices"), "from", "cost"), currency)
        if fbr:
            L.append("Fiyat kademeleri: " + fbr)
        L.append("")
    tm = res.get("tme")
    if tm:
        L += ["TME", "-" * 40,
              f"TME no         : {clean(tm.get('symbol'))}",
              f"Üretici        : {clean((tm.get('manufacturer') or {}).get('name'))}",
              f"Üretici no     : {', '.join(tm.get('manufacturer_symbols') or []) or '-'}",
              f"Durum          : {', '.join(tm.get('product_status') or []) or '-'}",
              f"Stok (adet)    : {tm.get('_stock') if tm.get('_stock') is not None else '-'}",
              f"Kategori       : {clean((tm.get('category') or {}).get('name')) or '-'}",
              f"Açıklama       : {clean(tm.get('description'))}",
              f"Min. sipariş   : {tm.get('minimal_amount', '-')}"]
        tbr = _break_line([(x.get("amount"), x.get("price")) for x in tm.get("_prices") or []], tm.get("_currency") or currency)
        if tbr:
            L.append("Fiyat kademeleri: " + tbr + (f"  ({tm['_price_type']})" if tm.get("_price_type") else ""))
        L.append("")
    l = res.get("lcsc")
    if l:
        cat = " > ".join(x for x in (clean(l.get("parentCatalogName")),
                                     clean(l.get("catalogName"))) if x)
        L += ["LCSC", "-" * 40,
              f"LCSC no        : {clean(l.get('productCode'))}",
              f"Üretici        : {lcsc_manufacturer(l)}",
              f"Üretici no     : {clean(l.get('productModel'))}",
              f"Stok (adet)    : {_to_int(l.get('stockNumber')):,}".replace(",", "."),
              f"Kategori       : {cat or '-'}",
              f"Kılıf          : {clean(l.get('encapStandard')) or '-'}",
              f"Ambalaj        : {clean(l.get('productArrange')) or '-'}",
              f"Min. sipariş   : {clean(l.get('minBuyNumber')) or '-'}",
              f"Yaşam döngüsü  : {clean(l.get('productCycle')) or '-'}",
              f"Sayfa          : {lcsc_url(l)}"]
        prices = l.get("productPriceList") or []
        if prices:
            L.append("Fiyat kademeleri: " + _break_line(_breaks(prices, "ladder", "usdPrice"), "USD"))
        lp = lcsc_params(l)
        if lp:
            L += ["", "TEKNİK ÖZELLİKLER (LCSC)", "-" * 40]
            L += [f"{k}: {val}" for k, val in lp.items()]
        L.append("")
    return "\n".join(L)


# ---------------------------------------------------------------------------
# BOM: toplu stok taraması
# ---------------------------------------------------------------------------
# Sonuç sütunları (en sağdaki ilk boş sütunlara, bu sırayla). Önceki sürümlerin
# "… stok" sütunları başlıklarından tanınıp yeniden kullanılır.
BOM_OUT = (("dk_no", "Digikey no"), ("dk", "Digikey stok"),
           ("mouser_no", "Mouser no"), ("mouser", "Mouser stok"),
           ("farnell_no", "Farnell no"), ("farnell", "Farnell stok"),
           ("lcsc_no", "LCSC no"), ("lcsc", "LCSC stok"), ("tme_no", "TME no"), ("tme", "TME stok"), ("not", "Not"),
           ("durum", "Durum"), ("muadil", "Muadil"))
BOM_OUT_V7 = BOM_OUT[:-2]                                                     # Durum / Muadil'siz önceki blok
BOM_OUT_V6 = (("dk_no", "Digikey no"), ("dk", "Digikey stok"),                # TME'siz önceki blok (eski taramalar tanınır)
              ("mouser_no", "Mouser no"), ("mouser", "Mouser stok"),
              ("farnell_no", "Farnell no"), ("farnell", "Farnell stok"),
              ("lcsc_no", "LCSC no"), ("lcsc", "LCSC stok"), ("not", "Not"))
BOM_OUT_V5 = (("dk_no", "Digikey no"), ("dk", "Digikey stok"),
              ("mouser_no", "Mouser no"), ("mouser", "Mouser stok"),
              ("farnell_no", "Farnell no"), ("farnell", "Farnell stok"), ("not", "Not"))
BOM_HEADERS = ("Digikey stok", "Mouser stok", "Farnell stok", "LCSC stok", "TME stok")
PART_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9\-_./#+,() ]{1,59}$")


def col_index(s):
    """'A' -> 1, 'J' -> 10, 'AB' -> 28; '10' -> 10."""
    s = str(s or "").strip().upper()
    if s.isdigit():
        n = int(s)
    elif re.fullmatch(r"[A-Z]{1,3}", s):
        n = 0
        for ch in s:
            n = n * 26 + ord(ch) - 64
    else:
        n = 0
    if n < 1:
        raise ValueError(f"Geçersiz sütun: '{s}'. Harf (A, J, AB) veya numara gir.")
    return n


def cell_text(v):
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    return clean(v)


def looks_like_part(v):
    """Parça numarası gibi mi? En az bir rakam, 2–60 karakter, en fazla 4 parça
    (boşluklu numaralara izin verilir: 'BPW 34 FAS-Z', 'SFH 4555-CWDW')."""
    s = cell_text(v)
    return bool(PART_RE.match(s)) and any(ch.isdigit() for ch in s) and len(s.split()) <= 4


class BomTable:
    """.xlsx/.xlsm (etkin sayfa) veya .csv dosyasını satır/sütun (1'den) ile okur/yazar."""

    def __init__(self, path, sheet=None):
        self.path = path
        self.sheetnames = []
        ext = os.path.splitext(path)[1].lower()
        if ext in (".xlsx", ".xlsm"):
            self.kind = "xlsx"
            import openpyxl
            self.wb = openpyxl.load_workbook(path, keep_vba=(ext == ".xlsm"))
            self.sheetnames = list(self.wb.sheetnames)
            if sheet and sheet not in self.sheetnames:
                raise ValueError(f"'{sheet}' sayfası yok. Sayfalar: " + ", ".join(self.sheetnames))
            self.ws = self.wb[sheet] if sheet else self.wb.active
            self._keep_images()
        elif ext in (".csv", ".txt"):
            self.kind = "csv"
            with open(path, "rb") as fh:
                raw = fh.read()
            self.enc = "utf-8-sig" if raw.startswith(b"\xef\xbb\xbf") else "utf-8"
            try:
                text = raw.decode(self.enc)
            except UnicodeDecodeError:
                self.enc = "cp1254"
                text = raw.decode(self.enc, errors="replace")
            try:
                self.dialect = csv.Sniffer().sniff(text[:4096], delimiters=",;\t")
            except csv.Error:
                self.dialect = csv.excel
            self.rows = [list(r) for r in csv.reader(io.StringIO(text), self.dialect)]
        else:
            raise ValueError("Desteklenen BOM biçimleri: .xlsx, .xlsm, .csv "
                             "(eski .xls dosyasını Excel'de .xlsx olarak kaydet).")

    def max_row(self):
        return self.ws.max_row if self.kind == "xlsx" else len(self.rows)

    def get(self, r, c):
        if self.kind == "xlsx":
            return self.ws.cell(row=r, column=c).value
        row = self.rows[r - 1] if r <= len(self.rows) else []
        return row[c - 1] if c <= len(row) else None

    def set(self, r, c, v):
        if self.kind == "xlsx":
            self.ws.cell(row=r, column=c).value = v
            return
        while len(self.rows) < r:
            self.rows.append([])
        row = self.rows[r - 1]
        row += [""] * (c - len(row))
        row[c - 1] = "" if v is None else str(v)

    def warn(self, r, c, colour):
        """Uyarı rengi (yalnız Excel); colour None ise yazı rengi varsayılana döner."""
        if self.kind != "xlsx":
            return
        from copy import copy
        cell = self.ws.cell(row=r, column=c)
        font = copy(cell.font)
        font.color, font.bold = colour, bool(colour)
        cell.font = font

    def last_used_col(self):
        """İçinde değer olan en sağdaki sütun."""
        it = (self.ws.iter_rows(values_only=True) if self.kind == "xlsx" else self.rows)
        last = 0
        for row in it:
            for j, v in enumerate(row, start=1):
                if v not in (None, "") and j > last:
                    last = j
        return last

    def _keep_images(self):
        """openpyxl, resimli bir çalışma kitabını İKİNCİ kez kaydederken 'I/O operation on closed file' hatası verir
        (ilk kayıt resim akışını kapatır) ve dosyayı yarım bırakır. Resim baytları saklanır, her kayıttan önce yenilenir."""
        self._imgs = []
        for ws in self.wb.worksheets:
            for img in getattr(ws, "_images", []):
                ref = getattr(img, "ref", None)
                if hasattr(ref, "read"):
                    try:
                        ref.seek(0)
                        self._imgs.append((img, ref.read()))
                    except (OSError, ValueError):
                        pass

    def _refresh_images(self):
        import io
        for img, data in getattr(self, "_imgs", []):
            img.ref = io.BytesIO(data)

    def save(self):
        """Önce geçici dosyaya yazar, başarılı olursa asıl dosyanın yerine koyar: kayıt yarıda kesilirse asıl dosya bozulmaz."""
        tmp = self.path + ".tmp"
        try:
            if self.kind == "xlsx":
                self._refresh_images()
                self.wb.save(tmp)
            else:
                width = max((len(r) for r in self.rows), default=0)
                with open(tmp, "w", encoding=self.enc, newline="") as f:
                    w = csv.writer(f, delimiter=self.dialect.delimiter, quotechar='"', lineterminator="\r\n")
                    for r in self.rows:
                        w.writerow(r + [""] * (width - len(r)))
            for attempt in range(5):                  # Windows: antivirüs/indeksleyici dosyayı bir an tutabilir
                try:
                    os.replace(tmp, self.path)
                    break
                except PermissionError:
                    if attempt == 4:
                        raise
                    time.sleep(0.3)
        except BaseException:
            try:
                os.remove(tmp)
            except OSError:
                pass
            raise


def bom_part_rows(tbl, mpn_col, dk_col, header):
    """Taranacak satırlar: [(satır, üretici no, Digi-Key no)].
    İki hücre de boşsa satır atlanır; dolu hücre içeriği süzülmeden olduğu gibi sorgulanır."""
    out = []
    for r in range(2 if header else 1, tbl.max_row() + 1):
        m = cell_text(tbl.get(r, mpn_col)) if mpn_col else ""
        d = cell_text(tbl.get(r, dk_col)) if dk_col else ""
        if m or d:
            out.append((r, m, d))
    return out


def _to_int(v):
    digits = re.sub(r"\D", "", str(v or ""))
    return int(digits) if digits else 0


def bom_lookup(api, q_mpn, q_dk, prefetch=None):
    """Bir BOM satırı için üç distribütörde arama. Soru sormaz.
    q_dk doluysa esas odur (tek ürünü gösterir); yoksa üretici numarasıyla aranır.
    Dönüş: (değerler, sonuç, notlar)."""
    amb, notes = set(), []

    def choose(title, _opts):
        amb.add("dk" if title.startswith("Digi") else
                "farnell" if title.startswith("Farnell") else
                "lcsc" if title.startswith("LCSC") else "mouser")
        return None

    def run(q, mode, **kw):
        try:
            return search_part(api, q, mode, choose, lambda s: None, **kw)
        except ApiError as e:
            if "bulunamadı" not in str(e):
                raise
            return None

    res = None
    if q_dk and api.dk_ok():
        p = prefetch.result() if prefetch is not None else api.dk_details(q_dk)
        if p:
            res = run(q_dk, "Digi-Key no", dk_product=p)
        else:
            notes.append(f"Digi-Key no '{q_dk}' bulunamadı")
            if q_mpn:
                notes.append("üretici no ile arandı")
                res = run(q_mpn, "Üretici no")
    elif q_mpn:
        res = run(q_mpn, "Üretici no")
    elif q_dk:
        res = run(q_dk, "Otomatik")   # Digi-Key anahtarı yok: diğerlerinde dene
    if res is None:
        res = {"dk": None, "mouser": None, "farnell": None, "lcsc": None, "tme": None,
               "mpn": "", "notes": []}

    found_mpn = clean(res.get("mpn"))
    if q_mpn and q_dk and res.get("dk"):
        dk_mpn = clean(res["dk"].get("ManufacturerProductNumber"))
        if dk_mpn and norm(dk_mpn) != norm(q_mpn):
            notes.append(f"UYUŞMAZLIK: Excel'deki üretici no '{q_mpn}', "
                         f"Digi-Key'e göre '{dk_mpn}' (Digi-Key esas alındı)")
    notes += [n for n in res.get("notes") or [] if "girilmemiş" not in n]

    def val(key, ok, part, qty):
        if not ok:
            return "kapalı" if key == "lcsc" else "anahtar yok"
        if part:
            return qty
        return "birden fazla" if key in amb else "yok"

    d, m, fa, l = res.get("dk"), res.get("mouser"), res.get("farnell"), res.get("lcsc")
    tm = res.get("tme")
    tme_on = getattr(api, "tme_ok", lambda: False)()
    life = part_lifecycle(res)
    vals = {
        "durum": LIFE_LABELS[life["state"]] if life else "",
        "muadil": life["replacement"] if life else "",
        "dk_no": (choose_variation(d) or "yok") if d else val("dk", api.dk_ok(), None, 0),
        "dk": val("dk", api.dk_ok(), d, _to_int(d.get("QuantityAvailable")) if d else 0),
        "mouser_no": clean(m.get("MouserPartNumber")) if m else val("mouser", api.mouser_ok(), None, 0),
        "mouser": val("mouser", api.mouser_ok(), m, _to_int(m.get("AvailabilityInStock")) if m else 0),
        "farnell_no": (clean(fa.get("sku")) if fa else "hata" if res.get("farnell_error")
                       else val("farnell", api.farnell_ok(), None, 0)),
        "farnell": ("hata" if res.get("farnell_error") else
                    val("farnell", api.farnell_ok(), fa, farnell_stock(fa) if fa else 0)),
        "lcsc_no": (clean(l.get("productCode")) if l else "hata" if res.get("lcsc_error")
                    else val("lcsc", api.lcsc_ok(), None, 0)),
        "lcsc": ("hata" if res.get("lcsc_error") else
                 val("lcsc", api.lcsc_ok(), l, _to_int(l.get("stockNumber")) if l else 0)),
        "tme_no": (clean(tm.get("symbol")) if tm else "hata" if res.get("tme_error") else val("tme", tme_on, None, 0)),
        "tme": ("hata" if res.get("tme_error") else
                val("tme", tme_on, tm, _to_int(tm.get("_stock")) if tm else 0)),
        "not": "; ".join(dict.fromkeys(notes)),
        "_mpn": found_mpn,
    }
    res = dict(res, notes=list(dict.fromkeys(notes)))   # ekranda da aynı notlar görünsün
    return vals, res, notes


def _rate_limited(msg):
    """Yalnızca gerçek sorgu sınırı hataları (HTTP 429 / 'too many requests')."""
    m = msg.lower()
    return "http 429" in m or "too many requests" in m or "maximum calls per minute" in m


BOM_KEYS = ("dk", "mouser", "farnell", "lcsc", "tme")   # stok değerleri (BOM_HEADERS ile aynı sıra)


def _find_result_cols(tbl):
    """Daha önceki bir taramanın sonuç sütunlarını yalnızca BLOK olarak tanır; kullanıcının
    kendi 'Mouser no' gibi sütunlarını sonuç sütunu sanıp üstüne yazmamak için:
    - V6 bloğu: LCSC dahil BOM_OUT başlıkları yan yana ve aynı sırada,
    - V5 bloğu: LCSC'siz BOM_OUT başlıkları yan yana,
    - V3/V4 bloğu: 'Digikey stok', 'Mouser stok', 'Farnell stok' yan yana,
    - V2 bloğu: 'Digikey stok', 'Mouser stok' yan yana (eksik sütunlar sona eklenir)."""
    heads = [cell_text(tbl.get(1, j)).lower() for j in range(1, tbl.last_used_col() + 1)]
    blocks = (([k for k, _n in BOM_OUT], [n for _k, n in BOM_OUT]),          # V8 (Durum, Muadil)
              ([k for k, _n in BOM_OUT_V7], [n for _k, n in BOM_OUT_V7]),    # V7 (TME dahil)
              ([k for k, _n in BOM_OUT_V6], [n for _k, n in BOM_OUT_V6]),    # V6 (TME yok; TME sütunları sona eklenir)
              ([k for k, _n in BOM_OUT_V5], [n for _k, n in BOM_OUT_V5]),    # V5
              (list(BOM_KEYS[:3]), list(BOM_HEADERS[:3])),                   # V3/V4
              (["dk", "mouser"], ["Digikey stok", "Mouser stok"]))           # V2
    for keys, names in blocks:
        blk = [n.lower() for n in names]
        for j in range(len(heads) - len(blk) + 1):
            if heads[j:j + len(blk)] == blk:
                cols = {k: j + 1 + i for i, k in enumerate(keys)}
                # Eski bloğa önceki V5 taramasının sona eklediği sütunlar (bloğun sağında)
                for k, n in BOM_OUT:
                    if k not in cols:
                        for jj in range(j + len(blk), len(heads)):
                            if heads[jj] == n.lower() and (jj + 1) not in cols.values():
                                cols[k] = jj + 1
                                break
                return cols
    return {}


def scan_bom(api, path, mpn_col, dk_col, header, progress, stop, sleep=time.sleep, on_result=None,
             first_row=None, max_rows=None):
    """BOM'daki her satırı üç distribütörde arar.
    - Boş üretici no / Digi-Key no hücrelerini doldurur (dolu hücrelere dokunmaz).
    - Sonuçları en sağdaki ilk boş sütunlara yazar (BOM_OUT); daha önce taranmışsa
      başlıklardan aynı sütunları bulur.
    Dosyanın .bak yedeğini alır, 20 satırda bir kaydeder.
    on_result(i, n, satır, etiket, değerler, sonuç): her satırdan sonra çağrılır."""
    mc = col_index(mpn_col) if str(mpn_col or "").strip() else None
    dc = col_index(dk_col) if str(dk_col or "").strip() else None
    if not (mc or dc):
        raise ValueError("Üretici no veya Digi-Key no sütunundan en az birini gir.")
    if mc and mc == dc:
        raise ValueError("Üretici no ve Digi-Key no sütunu aynı olamaz.")
    try:
        open(path, "r+b").close()
    except PermissionError:
        raise ValueError("Dosya başka bir programda açık (Excel?). Kapatıp tekrar dene.")
    tbl = BomTable(path)
    rows = bom_part_rows(tbl, mc, dc, header)
    if first_row:                                  # MCP: büyük BOM parça parça taranır
        rows = [x for x in rows if x[0] >= first_row]
    next_row = None
    if max_rows and len(rows) > max_rows:
        next_row = rows[max_rows][0]
        rows = rows[:max_rows]

    cols = _find_result_cols(tbl) if header else {}
    last = tbl.last_used_col()
    for k, _ in BOM_OUT:
        if k not in cols:
            last += 1
            cols[k] = last
    if header:
        for k, name in BOM_OUT:
            tbl.set(1, cols[k], name)

    backup_file(path)
    st = {"toplam": len(rows), "tarandı": 0, "hepsinde_stokta": 0, "hata": 0, "atlanan": 0,
          "dolduruldu": 0, "uyuşmazlık": 0, "sütunlar": cols, "durdu": "", "hatalar": [],
          "sonraki_satir": next_row}
    # Digi-Key ayrıntıları arka planda önceden çekilir (Mouser'ı bekletmesin)
    from concurrent.futures import ThreadPoolExecutor
    pool = ThreadPoolExecutor(max_workers=1)
    futs = {}
    if api.dk_ok():
        futs = {r: pool.submit(api.dk_details, d) for r, _m, d in rows if d}
    try:
        _scan_rows(api, tbl, rows, futs, cols, mc, dc, st, progress, stop, sleep, on_result)
    finally:
        for f in futs.values():
            f.cancel()
        pool.shutdown(wait=False)
    tbl.save()
    return st


def _scan_rows(api, tbl, rows, futs, cols, mc, dc, st, progress, stop, sleep, on_result):
    errors_in_row = 0
    active = [k for k, ok in (("dk", api.dk_ok()), ("mouser", api.mouser_ok()),
                              ("farnell", api.farnell_ok()), ("lcsc", api.lcsc_ok()),
                              ("tme", getattr(api, "tme_ok", lambda: False)())) if ok]
    for i, (r, qm, qd) in enumerate(rows, start=1):
        if stop.is_set():
            st["durdu"] = "kullanıcı durdurdu"
            break
        label = qd or qm
        progress(i, len(rows), label, None)
        res = None
        for attempt in (1, 2):
            try:
                # ikinci denemede Digi-Key'e de yeniden sor
                vals, res, _n = bom_lookup(api, qm, qd, futs.get(r) if attempt == 1 else None)
                break
            except Exception as e:   # noqa  (bağlantı, HTTP, sınır aşımı)
                msg = str(e)
                if attempt == 1 and _rate_limited(msg):
                    progress(i, len(rows), label, "Sorgu sınırı aşıldı, 60 sn bekleniyor...")
                    sleep(60)
                    continue
                vals = {k: "hata" for k, _ in BOM_OUT}
                vals["not"] = "hata: " + msg[:150]
                st["hata"] += 1
                st["hatalar"].append(f"{label}: {msg[:150]}")
        # Boş giriş hücrelerini doldur (dolu hücrelere dokunma)
        if mc and not qm and vals.get("_mpn"):
            tbl.set(r, mc, vals["_mpn"])
            st["dolduruldu"] += 1
        if dc and not qd and isinstance(vals.get("dk"), int) and vals.get("dk_no") not in ("", "yok"):
            tbl.set(r, dc, vals["dk_no"])
            st["dolduruldu"] += 1
        if "UYUŞMAZLIK" in str(vals.get("not")):
            st["uyuşmazlık"] += 1
        for k, _ in BOM_OUT:
            tbl.set(r, cols[k], vals.get(k, ""))
        for k in ("durum", "muadil"):
            tbl.warn(r, cols[k], {LIFE_LABELS["obsolete"]: "C0392B", LIFE_LABELS["nrnd"]: "C77700"}.get(vals.get("durum")))
        st["tarandı"] += 1
        if active and all(isinstance(vals.get(k), int) and vals[k] > 0 for k in active):
            st["hepsinde_stokta"] += 1
        errors_in_row = errors_in_row + 1 if vals.get("dk") == "hata" else 0
        progress(i, len(rows), label, ", ".join(f"{n.split()[0]} {vals.get(k)}"
                                               for k, n in zip(BOM_KEYS, BOM_HEADERS)))
        if on_result:
            on_result(i, len(rows), r, label, vals, res)
        if errors_in_row >= 5:
            st["durdu"] = "art arda 5 hata (bağlantı veya günlük sorgu sınırı)"
            break
        if i % 20 == 0:
            tbl.save()
    return st


# ---------------------------------------------------------------------------
# Ayarlar
# ---------------------------------------------------------------------------
# Komut satırından verilen, yalnız bu oturum için geçerli ayarlar (ayar dosyasına yazılmaz)
OVERRIDES = {}


def migrate_legacy_config():
    """Yeni ayar dosyası yoksa, eski sürümün ayar dosyası bulunursa kopyalanır. Dönüş: taşınan yol ya da ''."""
    if os.path.exists(CONFIG_PATH):
        return ""
    olds = [Path(CONFIG_PATH).with_name(OLD_CONFIG_NAME)]
    olds += [d / LEGACY_CONFIG_NAME for d in (program_dir(), Path.cwd(), Path(__file__).resolve().parent.parent)]
    for old in olds:
        if old.is_file():
            os.makedirs(APP_DIR, exist_ok=True)
            shutil.copy2(old, CONFIG_PATH)
            return str(old)
    return ""


# API anahtarları Windows'ta kayıt defterinde (HKCU) durur; yazılamazsa ya da profil klasöründe ayar dosyasında
SECRET_FIELDS = ("mouser_key", "dk_id", "dk_secret", "farnell_key", "tme_token", "tme_secret")


def read_saved():
    """Kaydedilmiş ayarlar (komut satırı geçersiz kılmaları olmadan): ayar dosyası + kayıt defterindeki anahtarlar."""
    try:
        with open(CONFIG_PATH, encoding="utf-8") as f:
            saved = json.load(f)
    except (OSError, ValueError):
        saved = {}
    if winstore.enabled():
        for k in SECRET_FIELDS:
            if not str(saved.get(k) or "").strip():       # dosyadaki dolu değer (eski sürüm ya da yazılamayan kayıt defteri) önce gelir
                v = winstore.get(k)
                if v:
                    saved[k] = v
    return saved


def load_config():
    cfg = {"mouser_key": "", "dk_id": "", "dk_secret": "", "farnell_key": "",
           "farnell_store": "de.farnell.com", "lcsc_enabled": True,
           "dk_site": "DE", "currency": "EUR", "mouser_site": "www.mouser.de", "lang": "en",
           "model_dir": "", "model_var": "", "easyeda_enabled": False, "easyeda_ask": True, "library": "",
           "pretty_dir": "", "default_project": "", "tme_token": "", "tme_secret": "", "dist_order": ["Mouser", "Digikey", "LCSC", "Farnell", "TME"], "name_source": "Digikey", "bom_path": "", "bom_col": "",
           "bom_mpn_col": "", "bom_dk_col": ""}
    try:
        migrate_legacy_config()
    except OSError:
        pass
    cfg.update(read_saved())
    cfg.update({k: v for k, v in OVERRIDES.items() if v not in (None, "")})
    return cfg


def save_config(cfg):
    """Ayar dosyasına yazar. Komut satırı geçersiz kılmaları (OVERRIDES) değişmediyse dosyadaki değer korunur."""
    out = dict(cfg)
    if OVERRIDES:
        try:
            with open(CONFIG_PATH, encoding="utf-8") as f:
                saved = json.load(f)
        except (OSError, ValueError):
            saved = {}
        for k, v in OVERRIDES.items():
            if out.get(k) == v:
                if k in saved:
                    out[k] = saved[k]
                else:
                    out.pop(k, None)
    if winstore.enabled():
        for k in SECRET_FIELDS:                           # anahtar kayıt defterine yazılabildiyse dosyadan çıkar; yazılamadıysa dosyada kalır
            if k in out and winstore.put(k, str(out[k] or "")):
                del out[k]
    os.makedirs(os.path.dirname(CONFIG_PATH), exist_ok=True)
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(out, f, indent=2, ensure_ascii=False)


# Arayüzdeki arama kipleri: Otomatik (tüm distribütörler; numara biçimi ve metin otomatik tanınır) ve dört bireysel kip
SEARCH_MODES = ("Otomatik", "Yalnız Digi-Key", "Yalnız Mouser", "Yalnız Farnell", "Yalnız LCSC", "Yalnız TME")
_MODE_KEY = {"Yalnız Digi-Key": "digikey", "Yalnız Mouser": "mouser", "Yalnız Farnell": "farnell", "Yalnız LCSC": "lcsc", "Yalnız TME": "tme"}


def search_dist_available(cfg, key):
    """Bu distribütör kullanılabilir mi? Anahtarlı olanlar ayarda anahtarı girilmişse; LCSC anahtarsızdır, ayarda açıksa (Api.*_ok ile aynı kural)."""
    api = Api(cfg or {})
    fn = {"digikey": api.dk_ok, "mouser": api.mouser_ok, "farnell": api.farnell_ok, "lcsc": api.lcsc_ok, "tme": api.tme_ok}.get(key)
    return bool(fn and fn())


def available_search_modes(cfg):
    """Arama modu listesi: 'Otomatik' + yalnız kullanılabilir distribütörlerin 'Yalnız X' satırları. Kullanılabilir distribütör bir tane ya da
    hiç yoksa 'Yalnız X' ile 'Otomatik' aynı işi yapar: yalnız ['Otomatik'] döner (seçim kutusunun anlamı kalmaz)."""
    ok = [m for m in SEARCH_MODES[1:] if search_dist_available(cfg, _MODE_KEY[m])]
    return ["Otomatik"] + (ok if len(ok) > 1 else [])
# Bireysel metin araması: yalnız o distribütör (+ LCSC) sorgulanır, diğer yuvalara yazılmaz
ONLY_MODES = {"Yalnız Digi-Key": "dk", "Yalnız Mouser": "mouser", "Yalnız Farnell": "farnell", "Yalnız LCSC": "lcsc", "Yalnız TME": "tme"}



def log_error(text):
    """hata.log'a yazar (klasör yoksa oluşturur). Yazılamazsa geçici klasördeki hata.log'a düşer; KI_SUPPLY_DEBUG=1 iken
    satır ayrıca terminale (stderr) de yazılır."""
    line = time.strftime("%Y-%m-%d %H:%M:%S ") + text + "\n"
    for path in (LOG_PATH, os.path.join(tempfile.gettempdir(), "ki-supply-hata.log")):
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "a", encoding="utf-8") as f:
                f.write(line)
            break
        except OSError:
            continue
    if os.environ.get("KI_SUPPLY_DEBUG"):
        try:
            sys.stderr.write("[ki-supply debug] " + line)
        except (OSError, ValueError, AttributeError):
            pass



def force_ipv4():
    """Bağlantıları yalnızca IPv4 ile kur. Ağda IPv6 çalışmıyorsa Windows her
    IPv6 denemesinde ~21 sn bekleyip sonra IPv4'e geçer; bu gecikmeyi önler."""
    import socket
    try:
        import urllib3.util.connection as uc
        uc.allowed_gai_family = lambda: socket.AF_INET
    except Exception:
        log_error("IPv4 zorlaması uygulanamadı:\n" + traceback.format_exc())


force_ipv4()   # tüm giriş noktaları (arayüz, terminal, MCP) çekirdeği içe aktarır; IPv6 hiçbir yerde denenmez


_SIG_CACHE = {}


def _kicad_dirs(part):
    """Kurulu KiCad'lerin share/kicad altındaki klasörü (part="" kök): {"10.0": yol}."""
    found = {}
    for var, sub in (("ProgramFiles", ("KiCad",)), ("LOCALAPPDATA", ("Programs", "KiCad"))):
        root = os.environ.get(var)
        base = os.path.join(root, *sub) if root else ""
        if not os.path.isdir(base):
            continue
        for version in os.listdir(base):
            folder = os.path.join(base, version, "share", "kicad", part).rstrip(os.sep)
            if os.path.isdir(folder):
                found[version] = folder
    return found


def _kicad_model_dir(name):
    """KICADn_3DMODEL_DIR (ortam değişkeni yoksa): n sürümünün klasörü, o sürüm kurulu değilse en yenisininki; yoksa ''."""
    match = re.fullmatch(r"KICAD(\d+)_3DMODEL_DIR", name)
    found = _kicad_dirs("3dmodels") if match else {}
    if not found:
        return ""
    number = lambda v: tuple(int(x) if x.isdigit() else 0 for x in v.split("."))          # noqa: E731
    same = [v for v in found if number(v)[0] == int(match.group(1))]
    return found[max(same or found, key=number)]


KICAD_LOCKED = "Bu footprint KiCad'in kendi kütüphanesinde; değiştirilmez. Önce kendi kütüphanene kopyala."


def is_kicad_file(path):
    """Dosya KiCad'in kurulumundaki kütüphanelerden birinde mi (share/kicad altında)."""
    path = os.path.normcase(os.path.abspath(path))
    return any(path.startswith(os.path.normcase(os.path.abspath(d)) + os.sep) for d in _kicad_dirs("").values())


def is_kicad_model(path):
    """Dosya KiCad'in kendi kütüphanesinde mi (oraya WRL yazılmaz)."""
    path = os.path.normcase(os.path.abspath(path))
    return any(path.startswith(os.path.normcase(os.path.abspath(d)) + os.sep) for d in _kicad_dirs("3dmodels").values())


def wrl_of(model):
    """Modelin WRL'sinin yeri: yanında; KiCad kütüphanesindeki (yanında WRL'si olmayan) model için kütüphanenin
    <ad>.3dshapes klasörü (KiCad'in kurulumuna ve eski adlı model klasörlerine dosya yazılmaz), kütüphane seçilmemişse
    programın klasörü."""
    beside = os.path.splitext(model)[0] + ".wrl"
    if os.path.exists(beside) or not is_kicad_model(model):
        return beside
    path = os.path.normpath(model)
    shapes = os.path.basename(os.path.dirname(path))                    # alt klasör: aynı adlı kendi modeliyle karışmaz
    name = os.path.splitext(os.path.basename(path))[0] + ".wrl"
    pretty = (load_config().get("pretty_dir") or "").strip()
    if not pretty:
        return os.path.join(APP_DIR, "wrl_kicad", shapes, name)
    pretty = os.path.abspath(pretty)
    return os.path.join(os.path.dirname(pretty), os.path.splitext(os.path.basename(pretty))[0] + ".3dshapes", "kicad", shapes, name)


def resolve_model(ref, pdir, paths):
    """Footprint'teki model yolunu dosyaya çevirir: ${DEĞİŞKEN} (ayardaki değişken = 3D klasörü,
    yoksa ortam değişkeni), tam yol veya .pretty'ye göreli yol. Bulunamazsa ''."""
    ref = str(ref or "")
    if "KIPRJMOD" in ref and not paths.get("project_root"):     # proje kökü bilinmiyorsa .pretty'nin üstündeki .kicad_pro klasörü
        folder = os.path.dirname(os.path.abspath(pdir))
        for root in (folder, os.path.dirname(folder), os.path.dirname(os.path.dirname(folder))):
            if os.path.isdir(root) and any(f.endswith(".kicad_pro") for f in os.listdir(root)):
                paths = dict(paths, project_root=root)
                break
    var = re.sub(r"^\$\{?|\}$", "", paths.get("model_var") or "")

    def sub(m):
        name = m.group(1) or m.group(2)
        if var and name == var and paths.get("model_dir"):
            return paths["model_dir"]
        if name == "KIPRJMOD" and paths.get("project_root"):
            return paths["project_root"]
        return os.environ.get(name) or _kicad_model_dir(name) or m.group(0)
    p = re.sub(r"\$\{(\w+)\}|\$\((\w+)\)", sub, ref).replace("\\", "/")
    for c in (p, os.path.join(pdir, p), os.path.join(os.path.dirname(pdir), p)):
        if c and os.path.isfile(c):
            return c
    stem = os.path.splitext(p)[0]
    for c in (stem + ".wrl", os.path.join(pdir, stem + ".wrl")):
        if os.path.isfile(c):
            return c
    return ""


def footprint_model_file(pdir, name, paths):
    """Footprint'in 3D model dosyası ya da ""."""
    try:
        with open(os.path.join(pdir, name + ".kicad_mod"), encoding="utf-8") as f:
            g = fp_geometry(f.read())
        return resolve_model(g["models"][0][1], pdir, paths) if g["models"] else ""
    except Exception:  # noqa
        return ""


def analyze_footprint_text(text, pdir, name, paths):
    """Verilen footprint metninin analizi (3D model kütüphaneden bulunur)."""
    g = fp_geometry(text)
    mfile = resolve_model(g["models"][0][1], pdir, paths) if g["models"] else ""
    r = footprint_model_analysis(text, mfile, name)
    own = (paths.get("model_dir") or "").strip()
    if mfile and own:                                          # model, ayarlardaki 3D klasöründe (ya da altında) değil
        inside = os.path.normcase(os.path.abspath(own)) + os.sep
        if not os.path.normcase(os.path.abspath(mfile)).startswith(inside):
            r["model_outside"] = os.path.abspath(mfile)
    if g["models"] and not mfile:
        r["model_note"] = "3D model dosyası bulunamadı"
    elif g["models"] and not os.path.exists(wrl_of(mfile)) and model_bbox3(mfile) is None:
        r["model_note"] = "3D model ölçüsü okunamadı (WRL yok)"
    return r


def analyze_footprint_file(pdir, name, paths):
    """(ad, dosya, metin, analiz). Arayüzsüz: footprint penceresi bunu alt işlemlerde de çalıştırır."""
    fp = os.path.join(pdir, name + ".kicad_mod")
    with open(fp, encoding="utf-8") as f:
        text = f.read()
    return name, fp, text, analyze_footprint_text(text, pdir, name, paths)


class SaveFlow:
    """Parçayı kütüphaneye yazma akışı (arayüzsüz). Diyaloglar, günlük ve alanlar `ui` nesnesi üzerinden gelir:
    arayüzde App, MCP'de HeadlessUI (diyalog yerine varsayılan seçim). dry_run=True: hiçbir dosya yazılmaz,
    karar ve uyarılar `run` sonucunda döner (önizleme)."""

    def __init__(self, cfg, ui, last_res=None, dry_run=False):
        self.cfg, self.ui, self.last_res, self.dry_run = cfg, ui, last_res, dry_run
        self.writes, self.backups, self.rows = [], [], []
        self.update_name = ""        # dolu: bu adlı VAR OLAN sembol güncellenir (add-distributor); sembol çakışması sorulmaz

    def _fp_paths(self):
        return self.ui.fp_paths()

    def _resolve_model(self, ref, pdir, paths):
        return resolve_model(ref, pdir, paths)

    def _ret(self, status, name="", **kw):
        return dict(kw, status=status, name=name, writes=self.writes, backups=self.backups, rows=self.rows)

    def _silk_choice(self, fp_name, r, sk, report):
        """Silkscreen sorunluysa (pad'e değiyor / yakın ya da hiç yok) kullanıcıya sunulur; varsayılan: gelen silk'i koruyup temizlemek."""
        if not sk.get("present"):
            default = "oneri" if r.get("silk_prop") else None
        else:
            default = "temiz" if sk.get("fixable") else ("oneri" if r.get("silk_prop") else None)
        ask = getattr(self.ui, "silk_dialog", None)
        mode = ask(fp_name, r, sk, default) if ask else default
        if mode == "temiz" and not sk.get("fixable"):
            mode = None
        names = {"temiz": "gelen silk korundu, pad'e değen çizgiler kesildi", "oneri": "gövdeye uygun silk önerisi yazıldı"}
        if mode:
            report.append(f"Silkscreen: {names[mode]}")
        elif sk.get("bad"):
            report.append(f"Silkscreen: gelen hâliyle bırakıldı ({len(sk['bad'])} çizgi pad'e çok yakın)")
        return mode

    def _courtyard_fix(self, fp_src, fp_name, model_src, values, name, report):
        """Kayıttan önce EasyEDA footprint'i denetlenir: önce 3D model yerleşimi (V7.9: bacak–pad eşleştirmesi, Z oturtma,
        üç görünümlü ince ayar), sonra courtyard ve attr (V7.8). Dönüş: write_footprint için fix sözlüğü ya da None."""
        try:
            with open(fp_src, encoding="utf-8") as f:
                text = f.read()
        except OSError as e:
            report.append(f"Footprint okunamadı: {e}")
            return None
        xf = None
        wrl = os.path.splitext(model_src)[0] + ".wrl" if model_src else ""
        if wrl and os.path.exists(wrl):
            try:
                g = fp_geometry(text)
                if g["models"]:
                    shapes = wrl_shapes(wrl)
                    prop = propose_placement(shapes, g, g["models"][0])
                    for n in prop["notes"]:
                        self.ui.log_write(f"3D model: {n}", "warn")
                    if prop["changed"]:                      # V7.11: sormadan uygulanır, kayda yazılır
                        xf = (prop["off"], prop["rot"])
                        text = set_model_xf(text, *xf)
                        msg = "3D model yerleşimi düzeltildi: kaydırma {} mm, döndürme {}°".format(
                            " / ".join(_f2(v) for v in prop["off"]), " / ".join(f"{v:g}" for v in prop["rot"]))
                        report.append(msg)
                        self.ui.log_write(msg, "step")
                    else:
                        report.append("3D model yerleşimi: uygun")
            except Exception as e:  # noqa
                log_error(traceback.format_exc())
                report.append(f"3D model yerleşimi denetlenemedi: {e}")
        fix = {"density": None, "attr": False, "bb3": None, "desc": "", "model_xf": xf, "silk": None, "model_pts": None}
        if getattr(self.ui, "edits_drawing_later", False):     # arayüz: çizim footprint penceresinde; burada boşuna hesaplanmaz
            report.append("Footprint çizimi gelen hâliyle yazıldı; footprint penceresinde düzenlenebilir")
            return fix if xf else None
        try:
            self.ui.need_shapely()
            bb3 = model_bbox3(model_src) if model_src else None
            desc = f"{name} {values.get('Description', '')}"
            pts = None
            if wrl and os.path.exists(wrl):
                try:
                    g0 = fp_geometry(text)
                    if g0["models"]:
                        pts = {"groups": model_footprint_groups(g0["models"][0], wrl), "faces": model_footprint_faces(g0["models"][0], wrl)}
                except Exception:  # noqa
                    log_error(traceback.format_exc())
            r = analyze_courtyard(text, bb3, desc, fp_name, model_pts=pts)
            fix.update(bb3=bb3, desc=desc, model_pts=pts)
            if r.get("model_geo") is not None:
                # KARAR (Adem, 06.12.2026): model hizalıysa courtyard, silkscreen ve yorum katmanı YALNIZ modelin izdüşümünden üretilir;
                # gelen footprint çizimlerinin (silk, F.Fab, Cmts.User, courtyard) hiçbiri alınmaz. Sorulmaz.
                r = analyze_courtyard(text, bb3, desc, fp_name, model_pts=pts, model_only=True)
                fix["model_only"] = True
                md = r.get("model_diff")
                dmm = lambda b: f"{b[2] - b[0]:.2f}×{b[3] - b[1]:.2f} mm"          # noqa: E731
                report.append("Courtyard, silkscreen ve yorum katmanı 3D modelin izdüşümünden üretildi; gelen footprint çizimleri alınmadı"
                              + (f" (gelen çizim {dmm(md['drawing_bbox'])}, model {dmm(md['model_bbox'])})" if md else ""))
        except Exception as e:  # noqa
            log_error(traceback.format_exc())
            report.append(f"Courtyard denetlenemedi: {e}")
            return fix if xf else None
        dim = lambda b: f"{b[2] - b[0]:.2f}×{b[3] - b[1]:.2f} mm" if b else "yok"   # noqa: E731
        if r["model_note"]:
            self.ui.log_write(f"3D model: {r['model_note']}", "warn")
        sk = r.get("silk") or {}
        if not fix.get("model_only") and (sk.get("present") is False or sk.get("bad")):
            fix["silk"] = self._silk_choice(fp_name, r, sk, report)
        if r["status"] == "ok" and not r["attr_new"] and not fix.get("model_only"):
            report.append(f"Courtyard: uygun ({dim(r['old'])})")
            return fix if (xf or fix["silk"]) else None
        ch = self.ui.courtyard_dialog(fp_name, r)
        if fix.get("model_only") and ch.get("keep_incoming"):
            fix["model_only"] = False                               # kullanıcı yan yana önizlemede gelen çizimi tercih etti: hiçbir şey değişmez
            report.append("Gelen footprint çizimi korundu (kullanıcı tercihi); modelden üretilen öneri uygulanmadı")
            return fix if xf else None
        k = ch["density"]
        if k:
            report.append(f"Courtyard: {r['props'][k]['label']} önerisi yazıldı "
                          f"({dim(r['old'])} → {dim(r['props'][k]['bbox'])})")
        elif r["status"] != "ok":
            report.append(f"Courtyard: gelen hâliyle bırakıldı ({dim(r['old'])})")
        if r["attr_new"]:
            report.append(f"Montaj türü (attr): {r['attr_old'] or 'yok'} → {r['attr_new']}" if ch["attr"]
                          else f"Montaj türü (attr): değiştirilmedi ({r['attr_old'] or 'yok'})")
        if fix.get("model_only") and not k:
            k = "orta"                                    # modele göre yenilemede courtyard her zaman yazılır
        fix.update(density=k, attr=ch["attr"])
        return fix

    def _fp_match(self, fp_src, fp_name, pdir, report, model_src=""):
        """İndirilen footprint'in pad düzeni kütüphanedeki footprint'lerle karşılaştırılır (V7.9). Eşleşme varsa yan yana
        gösterilir; kullanıcı seçer. Dönüş: kullanılacak kütüphane footprint adı ya da None (indirileni kullan)."""
        try:
            with open(fp_src, encoding="utf-8") as f:
                new_text = f.read()
            sig = pad_signature(new_text)
        except Exception as e:  # noqa
            report.append(f"Footprint karşılaştırılamadı: {e}")
            return None
        cache = _SIG_CACHE
        cands = []
        for nm in list_footprints(pdir):
            path = os.path.join(pdir, nm + ".kicad_mod")
            try:
                mt = os.path.getmtime(path)
                if cache.get(path, (None,))[0] != mt:
                    with open(path, encoding="utf-8") as f:
                        t = f.read()
                    cache[path] = (mt, pad_signature(t), t)
                _, s2, t = cache[path]
                res = compare_signatures(sig, s2)
                if res:
                    cands.append((nm, t, res))
            except Exception:  # noqa
                continue
        if not cands:
            return None
        # V7.10: gövde (3D) ölçüsü — indirilen: yerleşim düzeltmesinden sonra; kütüphanedeki: kendi 3D modelinden
        dl_dims, dl_xf = None, None
        try:
            g0 = fp_geometry(new_text)
            pts0 = model_points(model_src) if (model_src and g0["models"]) else []
            if pts0:
                wrl = os.path.splitext(model_src)[0] + ".wrl"
                if os.path.exists(wrl):
                    pr = propose_placement(wrl_shapes(wrl), g0, g0["models"][0])
                    dl_xf = (pr["rot"], pr["off"], pr["scale"])
                else:
                    sc, ro, of = _model_xf(g0["models"][0])
                    dl_xf = (ro, of, sc)
                dl_dims = body_dims(pts0, *dl_xf)
        except Exception:  # noqa
            log_error(traceback.format_exc())
        # Referans gövde: Digi-Key (Size / Dimension, Height - Seated (Max)); yoksa EasyEDA modeli
        dk = (self.last_res or {}).get("dk")
        ref = part_body_ref(dk_params(dk)) if dk else None
        ref_is_max = bool(ref and ref[2])
        if ref and dl_dims:
            ref = (ref[0] or dl_dims[0], ref[1] or dl_dims[1], ref[2] or dl_dims[2])
            if ref_is_max and dl_dims[2] > ref[2] + 1.0:
                self.ui.log_write(f"EasyEDA 3D modeli Digi-Key yüksekliğinden uzun ({dl_dims[2]:.1f} / en çok "
                               f"{ref[2]:.1f} mm).", "warn")
                report.append(f"Uyarı: EasyEDA 3D modeli {dl_dims[2]:.1f} mm, Digi-Key en çok {ref[2]:.1f} mm")
        elif not ref:
            ref = dl_dims
        self.ui.body_ref = (ref, ref_is_max)
        paths = self._fp_paths()
        out = []
        for nm, t, res in cands:
            dims = None
            try:
                g2 = fp_geometry(t)
                if g2["models"]:
                    mf = self._resolve_model(g2["models"][0][1], pdir, paths)
                    pts2 = model_points(mf) if mf else []
                    if pts2:
                        sc, ro, of = _model_xf(g2["models"][0])
                        dims = body_dims(pts2, ro, of, sc)
            except Exception:  # noqa
                pass
            res = dict(res, dims=dims, body=body_fits(dims, ref, ref_is_max, res["rot"]))
            if res["kind"] != "numara farklı" and res["body"] is not False:      # uymayanlar gösterilmez
                out.append((nm, t, res))
        hidden = len(cands) - len(out)
        if hidden:
            self.ui.log_write(f"Pad düzeni aynı ama gövdesi uymayan {hidden} footprint gösterilmedi.", "step")
        cands = out
        self._dl_body = (dl_dims, dl_xf)
        if not cands:
            return None
        order = {"aynı": 0, "benzer": 1, "numara farklı": 2}
        cands.sort(key=lambda c: (order[c[2]["kind"]], c[2]["body"] is not True, c[2]["rot"] != 0, c[0] != fp_name,
                                  c[0]))
        self.ui.log_write(f"Kütüphanede aynı pad düzeninde {len(cands)} footprint bulundu.", "step")
        return self.ui.fp_match_dialog(fp_name, new_text, cands, dl_dims)

    def _make_variant_file(self, fp_src, lib_name, pdir, model_src):
        """Kütüphanedeki footprint'in kopyasını (indirilen 3D modelle) geçici klasöre yazar. Dönüş: (dosya, yeni ad)."""
        with open(fp_src, encoding="utf-8") as f:
            dl_text = f.read()
        with open(os.path.join(pdir, lib_name + ".kicad_mod"), encoding="utf-8") as f:
            lib_text = f.read()
        dl_dims, dl_xf = getattr(self, "_dl_body", (None, None))
        h = dl_dims[2] if dl_dims else 0
        base = re.sub(r"_H\d+(\.\d+)?$", "", lib_name) + (f"_H{h:.1f}".replace(".0", "") if h else "_3D")
        vname = free_name(pdir, base, ".kicad_mod", "") if os.path.exists(os.path.join(pdir, base + ".kicad_mod")) \
            else base
        rot, off = (dl_xf[0], dl_xf[1]) if dl_xf else ((0, 0, 0), (0, 0, 0))
        text = make_variant(lib_text, vname, dl_text, os.path.basename(model_src) if model_src else "", rot, off)
        folder = os.path.join(os.path.dirname(fp_src), "fpvar")      # EasyEDA geçici klasörünün içinde
        os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, vname + ".kicad_mod")
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        return path, vname

    def _confirm_mpns(self, name, values, lcsc):
        """Yuvalardaki üretici numaraları farklıysa hatırlatır (V7.7). Dönüş: True = devam."""
        ref, src = name_mpn(values)
        diff = mpn_mismatches(values, ref)
        if not diff:
            return True
        lines = ["Distribütörlerdeki üretici numaraları farklı:",
                 f"  {DIST_LABEL.get(src, src)}: {ref}  (sembol adında kullanılan)"]
        lines += [f"  {DIST_LABEL.get(d, d)}: {n}" for d, n in diff]
        lines += ["", f"Sembol yine de {DIST_LABEL.get(src, src)} numarasıyla kaydedilecek:", f"  {name}"]
        if not name_has_mpn(name, ref):
            lines += ["(Sembol adında bu numara yok; ad elle değiştirilmiş.)"]
        if lcsc and self.cfg.get("easyeda_enabled", True) and any(d == "LCSC" for d, _ in diff):
            lines += ["", f"DİKKAT: Sembol çizimi, footprint ve 3D model LCSC parçasından ({lcsc}) indirilecek.",
                      "Bu farklı bir parça olabilir; kılıf ve pin düzenini kontrol et."]
        lines += ["", "Kaydedilsin mi?"]
        return self.ui.confirm("Üretici numaraları farklı", "\n".join(lines))

    def run(self, name, path, values, pdir, mdir, lcsc, ee, report):
        # 2) Çizim: EasyEDA > yedek şablon > çizimsiz
        gfx = ee.get("gfx") if ee else None
        keep_gfx = None
        if self.update_name and "symbol" not in (getattr(self.ui, "overwrite", None) or ()):
            try:
                keep_gfx = load_gfx(path, self.update_name)         # var olan çizim korunur
            except (ValueError, OSError):
                keep_gfx = None                                      # çizimi yok / türetilmiş: indirilen kullanılır
            if keep_gfx and ee and ee.get("gfx") and not symbol_pins(keep_gfx):
                keep_gfx = None                                      # pini olmayan genel şablon çizim korunmaz: indirilen EasyEDA çizimi kullanılır
        if keep_gfx:
            gfx = keep_gfx
            report.append("Sembol çizimi: mevcut korundu (değiştirmek için overwrite=symbol)")
        elif gfx:
            report.append(f"Sembol çizimi: EasyEDA ({lcsc})")
        else:
            try:
                gfx = self.ui.current_gfx()
                report.append(f"Sembol çizimi: yedek şablon ({gfx.get('label', '')})")
            except Exception:  # noqa
                gfx = {"pin_numbers": None, "pin_names": None, "subs": [], "label": ""}
                report.append("Sembol çizimi: yok (çizimsiz kaydedildi)")
        fp_src = ee.get("fp") if ee else ""
        model_src = ee.get("model") if ee else ""
        if fp_src and not pdir:
            report.append("Footprint indirildi ama footprint kütüphanesi seçilmemiş; atlandı.")
            fp_src = model_src = ""
        if model_src and not mdir:
            report.append("3D model indirildi ama 3D model klasörü seçilmemiş; atlandı.")
            model_src = ""

        # 2b) Kütüphanede aynı pad düzeninde footprint var mı (V7.9): varsa yan yana gösterilir, kullanıcı seçer
        if fp_src and pdir:
            chosen = self._fp_match(fp_src, ee.get("fp_name"), pdir, report, model_src if mdir else "")
            if chosen and chosen[0] == "lib":
                values["Footprint"] = f"{pretty_nickname(pdir)}:{chosen[1]}"
                self.ui.set_footprint(values["Footprint"])
                report.append(f"Footprint: kütüphanedeki kullanıldı ({chosen[1]}); indirilen footprint ve 3D model yazılmadı")
                fp_src = model_src = ""
            elif chosen and chosen[0] == "copy":
                try:
                    fp_src, vname = self._make_variant_file(fp_src, chosen[1], pdir, model_src)
                    ee = dict(ee, fp=fp_src, fp_name=vname)
                    report.append(f"Footprint: {chosen[1]} kopyalandı ({vname}), bu parçanın 3D modeli bağlandı")
                except Exception as e:  # noqa
                    log_error(traceback.format_exc())
                    report.append(f"Footprint kopyası oluşturulamadı ({e}); indirilen kullanıldı")

        # 3) Çakışma kontrolü: sembol, footprint, 3D model
        rows = []
        try:
            existing = library_symbol_names(path)
        except Exception as e:
            self.ui.log_write(f"HATA: kütüphane okunamadı: {e}", "err")
            self.ui.error("Kütüphane okunamadı", str(e))
            return self._ret("hata", name, message=f"Kütüphane okunamadı: {e}")
        alt = ""
        if name in existing and not self.update_name:
            mpn = name_mpn(values)[0]
            alt = name_with_mpn(name, mpn) if mpn and not name_has_mpn(name, mpn) else ""
            if alt and alt not in existing:
                rows.append({"key": "sym", "label": "Sembol", "new": name,
                             "old": "Aynı adla bir sembol var.",
                             "options": ["Yeni adla ekle", "Üzerine yaz", "Atla (kaydetme)"],
                             "default": "Yeni adla ekle", "alt": alt})
            else:
                rows.append({"key": "sym", "label": "Sembol", "new": alt or name,
                             "old": ("Üretici numarası eklenmiş adı da var; büyük ihtimalle aynı parça."
                                     if alt else "Aynı adla bir sembol var."),
                             "options": ["Atla (kaydetme)", "Üzerine yaz"],
                             "default": "Atla (kaydetme)", "alt": alt})
        fp_name = ee.get("fp_name") if fp_src else ""
        fp_dst = os.path.join(pdir, fp_name + ".kicad_mod") if fp_src else ""
        if fp_src and os.path.exists(fp_dst):
            try:
                same_pads = footprint_pads(pdir, fp_name) == footprint_pads(os.path.dirname(fp_src), fp_name)
            except Exception:  # noqa
                same_pads = False
            rows.append({"key": "fp", "label": "Footprint", "new": f"{fp_name}.kicad_mod (EasyEDA)",
                         "old": f"{fp_name}.kicad_mod var; " + ("pad numaraları aynı." if same_pads
                                                                 else "PAD NUMARALARI FARKLI!"),
                         "options": ["Mevcut olanı kullan", "Üzerine yaz", "Yeni adla ekle", "Atla"],
                         "default": "Mevcut olanı kullan" if same_pads else "Yeni adla ekle"})
        m_name = os.path.basename(model_src) if model_src else ""
        m_dst = os.path.join(mdir, m_name) if model_src else ""
        if model_src and os.path.exists(m_dst):
            with open(m_dst, "rb") as fa, open(model_src, "rb") as fb:
                same = fa.read() == fb.read()
            if not same:
                rows.append({"key": "3d", "label": "3D model", "new": m_name,
                             "old": f"{m_name} var (içerik farklı).",
                             "options": ["Yeni adla ekle", "Mevcut olanı kullan", "Üzerine yaz", "Atla"],
                             "default": "Yeni adla ekle"})     # V7.10: aynı ad, farklı gövde (yükseklik) olabilir
        self.rows = rows
        choice = {}
        if rows:
            choice = self.ui.conflict_dialog(rows)
            if choice is None:
                self.ui.set_status("Kaydetme iptal edildi.")
                return self._ret("iptal", name, message="Kaydetme iptal edildi.")
        self.choice = choice
        sc = choice.get("sym")
        if sc and sc.startswith("Atla"):
            self.ui.set_status("Kaydetme iptal edildi (parça zaten var).")
            return self._ret("iptal", name, message="Parça kütüphanede zaten var; eklenmedi.")
        if sc == "Yeni adla ekle" or (sc == "Üzerine yaz" and alt and alt in existing):
            name = alt
        self.ui.set_name(name)

        # 4) 3D model: hedef ad
        m_ref, m_write = None, None
        if model_src:
            c3 = choice.get("3d")
            if c3 == "Atla":
                report.append("3D model: atlandı")
            elif c3 == "Yeni adla ekle":
                stem = free_name(mdir, m_name[:-5], ".step", lcsc)
                m_write, m_name = (model_src, os.path.join(mdir, stem + ".step")), stem + ".step"
                report.append(f"3D model: yeni adla eklendi ({m_name})")
            elif c3 == "Mevcut olanı kullan" or os.path.exists(m_dst):
                report.append(f"3D model: mevcut kullanıldı ({m_name})")
            else:
                m_write = (model_src, m_dst)
                report.append(f"3D model: {'üzerine yazıldı' if c3 else 'eklendi'} ({m_name})")
            if c3 != "Atla":
                m_ref = model_ref(mdir, self.cfg.get("model_var"), m_name, self.cfg.get("model_ref_prefix", ""))

        # 5) Footprint: hedef ad ve alan değeri
        fp_write = None
        if fp_src:
            cf = choice.get("fp")
            nick = pretty_nickname(pdir)
            if cf == "Atla":
                report.append("Footprint: atlandı (alan otomatik eşleşmeyle kaldı)")
            elif cf == "Mevcut olanı kullan":
                values["Footprint"] = f"{nick}:{fp_name}"
                report.append(f"Footprint: mevcut kullanıldı ({fp_name})")
                have = os.path.join(pdir, fp_name + ".kicad_mod")
                if not self.dry_run and os.path.exists(have) and original_footprint(have) is None:
                    keep_original_footprint(fp_src, have)            # eski kayıtlar: parça yeniden kaydedilince asıl çizim de gelir
            else:
                if cf == "Yeni adla ekle":
                    fp_name = free_name(pdir, fp_name, ".kicad_mod", lcsc)
                fp_write = (fp_src, os.path.join(pdir, fp_name + ".kicad_mod"), fp_name,
                            self._courtyard_fix(fp_src, fp_name, model_src if m_ref else "", values, name, report))
                values["Footprint"] = f"{nick}:{fp_name}"
                report.append(f"Footprint: {'üzerine yazıldı' if cf == 'Üzerine yaz' else 'eklendi'} ({fp_name})")
            self.ui.set_footprint(values["Footprint"])
        elif ee and not ee.get("fp"):
            report.append("Footprint: EasyEDA'da yok")
        else:
            warn = self.check_pins(values.get("Footprint", ""), gfx)
            if warn and not self.ui.confirm("Pin / pad uyuşmazlığı", warn + "\n\nYine de kaydedilsin mi?"):
                return self._ret("iptal", name, message=warn)

        # 6) Yaz: sembol, sonra footprint ve 3D model
        sym_backup = path + ".bak" if os.path.exists(path) else ""
        if self.dry_run:
            result = "güncellendi" if name in existing else ("eklendi" if os.path.exists(path) else "yeni")
            if fp_write:
                self.writes.append(fp_write[1])
            if m_write:
                self.writes.append(m_write[1])
            return self._ret("onizleme", name, symbol_result=result, symbol_backup=sym_backup, report=report,
                             library=path, footprint=values.get("Footprint", ""), values=values)
        try:
            self.ui.log_write(f"Sembol kütüphanesine yazılıyor: {name}", "step")
            result = save_to_library(path, name, values, gfx, lambda: True)
            self.writes.append(path)
            if sym_backup:
                self.backups.append(sym_backup)
            if fp_write:
                src, dst, nm, fix = fp_write
                self.ui.log_write(f"Footprint yazılıyor: {dst}", "step")
                if os.path.exists(dst):
                    self.backups.append(backup_footprint(dst))
                os.makedirs(os.path.dirname(dst), exist_ok=True)          # yeni .pretty klasörü
                write_footprint(src, dst, nm, m_ref, fix)
                keep_original_footprint(src, dst)
                self.writes.append(dst)
            if m_write:
                self.ui.log_write(f"3D model kopyalanıyor: {m_write[1]}", "step")
                if os.path.exists(m_write[1]):
                    shutil.copy2(m_write[1], m_write[1] + ".bak")
                    self.backups.append(m_write[1] + ".bak")
                os.makedirs(mdir, exist_ok=True)
                shutil.copy2(*m_write)
                self.writes.append(m_write[1])
                w_src, w_dst = os.path.splitext(m_write[0])[0] + ".wrl", os.path.splitext(m_write[1])[0] + ".wrl"
                if os.path.exists(w_src):                    # V7.10: WRL de (ölçü/yerleşim denetimi için)
                    shutil.copy2(w_src, w_dst)
        except Exception as e:
            log_error(traceback.format_exc())
            self.ui.log_write(f"HATA: {e}", "err")
            self.ui.error("Kaydedilemedi", str(e))
            return self._ret("hata", name, message=f"Kaydedilemedi: {e}")
        if result is None:
            self.ui.set_status("Kaydetme iptal edildi.")
            return self._ret("iptal", name, message="Kaydetme iptal edildi.")
        return self._ret("ok", name, symbol_result=result, symbol_backup=sym_backup, report=report,
                         library=path, footprint=values.get("Footprint", ""), values=values)

    def check_pins(self, footprint, gfx):
        """Footprint senin .pretty klasöründeyse sembol pinleri ile pad'leri karşılaştırır."""
        pdir = self.cfg.get("pretty_dir", "")
        if not footprint or not pdir or ":" not in footprint:
            return ""
        nick, name = footprint.split(":", 1)
        if nick != pretty_nickname(pdir):
            return ""   # başka kütüphane (ör. KiCad standart), kontrol edilemiyor
        try:
            pads = footprint_pads(pdir, name)
        except OSError:
            return f"Footprint dosyası bulunamadı: {name}.kicad_mod"
        pins = symbol_pins(gfx)
        if pins == pads or not pins:
            return ""       # çizimde hiç pin yok (genel şablon; çizim sonra gelir): karşılaştıracak bir şey yok, yanlış alarm verilmez
        only_s, only_p = pin_list_text(pins - pads), pin_list_text(pads - pins)
        txt = f"Sembol pinleri ile '{name}' pad'leri aynı değil."
        if only_s:
            txt += f"\nSadece sembolde: {only_s}"
        if only_p:
            txt += f"\nSadece footprint'te: {only_p}"
        return txt
