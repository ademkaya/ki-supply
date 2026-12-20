# -*- coding: utf-8 -*-
"""Tek kopya: çalışan ki-supply oturumunun adresi ayar klasöründeki calisan.json dosyasında durur. Program aynı ayar klasörüyle
ikinci kez başlatılırsa yeni sunucu açmaz, bu oturumu tarayıcıda açar; böylece kütüphaneye tek program yazar."""
import json
import os
import urllib.parse
import urllib.request

from . import core

FILE = "calisan.json"
TITLE = "ki-supply – KiCad part adder"        # sekme başlığı: tarayıcı penceresinin başlığında aranır (VS Code gibi başka pencerelerden ayırt edilir)
BROWSER_CLASSES = ("Chrome_WidgetWin_1", "MozillaWindowClass")      # Chrome, Edge, Opera, Brave / Firefox


def path():
    return os.path.join(os.path.dirname(core.CONFIG_PATH), FILE)


def _read():
    try:
        with open(path(), encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _remove():
    try:
        os.remove(path())
    except OSError:
        pass


def running_url(timeout=2.0):
    """Çalışan oturumun adresi; yoksa ya da yanıt vermiyorsa None (eski kayıt silinir). Dosyadaki adres yalnız yerel adres olabilir."""
    url = str(_read().get("url") or "")
    parts = urllib.parse.urlsplit(url)
    if parts.scheme != "http" or parts.hostname != "127.0.0.1" or not parts.port:
        if url:
            _remove()
        return None
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{parts.port}/", timeout=timeout) as r:
            if r.status == 200:
                return url
    except OSError:
        pass
    _remove()
    return None


def register(url):
    os.makedirs(os.path.dirname(path()), exist_ok=True)
    with open(path(), "w", encoding="utf-8") as f:
        json.dump({"url": url, "pid": os.getpid()}, f)


def unregister(url):
    if _read().get("url") == url:
        _remove()


def _windows():
    """Görünen üst düzey pencereler: [(tanıtıcı, başlık, sınıf adı)] (yalnız Windows)."""
    import ctypes
    from ctypes import wintypes
    user32, found = ctypes.windll.user32, []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def visit(hwnd, _):
        if user32.IsWindowVisible(hwnd):
            title, cls = ctypes.create_unicode_buffer(512), ctypes.create_unicode_buffer(256)
            user32.GetWindowTextW(hwnd, title, 512)
            user32.GetClassNameW(hwnd, cls, 256)
            found.append((hwnd, title.value, cls.value))
        return True
    user32.EnumWindows(visit, 0)
    return found


def _restore(hwnd):
    import ctypes
    if ctypes.windll.user32.IsIconic(hwnd):
        ctypes.windll.user32.ShowWindow(hwnd, 9)                  # SW_RESTORE


def _foreground(hwnd):
    import ctypes
    return bool(ctypes.windll.user32.SetForegroundWindow(hwnd))


def focus_browser(windows=None, restore=None, foreground=None):
    """ki-supply sekmesi açık olan tarayıcı penceresini öne getirir. Bulunamazsa ya da Windows dışındaysa False (çağıran yeni sekme açar).
    Pencere başlığında yalnız etkin sekme görünür; ki-supply başka bir sekmenin arkasındaysa bulunamaz."""
    if windows is None:
        if os.name != "nt":
            return False
        windows, restore, foreground = _windows, _restore, _foreground
    try:
        for hwnd, title, cls in windows():
            if cls in BROWSER_CLASSES and TITLE in title:
                restore(hwnd)
                return bool(foreground(hwnd))
    except Exception:  # noqa  (pencere işlemi başarısız olsa da program sekme açarak devam eder)
        return False
    return False
