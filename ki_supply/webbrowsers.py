# -*- coding: utf-8 -*-
"""Web arayüzünü hangi tarayıcının açacağı. Ayarda yalnız tarayıcının ADI durur; program yolu her seferinde kayıt defterinden okunur."""
import os
import subprocess
import webbrowser

from . import core, winstore

DEFAULT = "default"          # "Windows varsayılanı" seçimi; boş ayar = henüz sorulmadı
_KEY = r"SOFTWARE\Clients\StartMenuInternet"
REG_KEY = winstore.REG_KEY   # seçilen tarayıcı kayıt defterinde durur; MSI kaldırılırken silinir, ayar dosyasına dokunulmaz
_REG_VALUE = "web_browser"


def _use_registry():
    return winstore.enabled()


def _reg_read():
    return winstore.get(_REG_VALUE)


def _reg_write(name):
    return winstore.put(_REG_VALUE, name)


def saved(cfg=None):
    """Kayıtlı tarayıcı adı ('' = açılışta sor). Kayıt defterinde yoksa eski sürümün ayar dosyasındaki değeri okunur."""
    if _use_registry():
        name = _reg_read()
        if name:
            return name
    cfg = core.load_config() if cfg is None else cfg
    return str(cfg.get(_REG_VALUE) or "")


def remember(name):
    """Seçimi saklar; kayıt defterine yazılamazsa ayar dosyasına yazar. Kayıt defterine yazılınca eski ayar alanı silinir."""
    cfg = core.load_config()
    if _use_registry() and _reg_write(name):
        if _REG_VALUE in cfg:
            del cfg[_REG_VALUE]
            core.save_config(cfg)
        return
    cfg[_REG_VALUE] = name
    core.save_config(cfg)


def _executable(command):
    command = (command or "").strip()
    if command.startswith('"'):
        return command[1:].split('"', 1)[0]
    end = command.lower().find(".exe")
    return command[:end + 4] if end >= 0 else ""


def installed():
    """{ad: program yolu}. Windows'ta kayıtlı tarayıcılar; başka sistemde boş."""
    try:
        import winreg
    except ImportError:
        return {}
    found = {}
    for root in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        try:
            with winreg.OpenKey(root, _KEY) as key:
                entries = [winreg.EnumKey(key, i) for i in range(winreg.QueryInfoKey(key)[0])]
        except OSError:
            continue
        for entry in entries:
            try:
                name = winreg.QueryValue(root, f"{_KEY}\\{entry}") or entry
                exe = _executable(winreg.QueryValue(root, f"{_KEY}\\{entry}\\shell\\open\\command"))
            except OSError:
                continue
            if exe and os.path.isfile(exe) and os.path.basename(exe).lower() != "iexplore.exe":
                found.setdefault(name, exe)
    return dict(sorted(found.items()))


def ask(names, question="Arayüz hangi tarayıcıda açılsın?"):
    """Küçük "Şununla aç" penceresi: (ad, hatırla) ya da vazgeçilirse None."""
    try:
        import tkinter as tk
        from tkinter import ttk
        root = tk.Tk()
    except Exception:  # noqa  (ekran ya da tkinter yok)
        return None
    picked = []
    root.title("ki-supply")
    root.resizable(False, False)
    root.attributes("-topmost", True)
    frame = ttk.Frame(root, padding=16)
    frame.pack()
    ttk.Label(frame, text=question).pack(anchor="w", pady=(0, 8))
    keep = tk.BooleanVar(value=True)

    def choose(name):
        picked.append((name, keep.get()))
        root.destroy()

    for label, name in [(n, n) for n in names] + [("Windows varsayılanı", DEFAULT)]:
        ttk.Button(frame, text=label, command=lambda n=name: choose(n)).pack(fill="x", pady=2)
    ttk.Checkbutton(frame, text="Bir daha sorma (Ayarlar'dan değiştirilir)", variable=keep).pack(anchor="w", pady=(8, 0))
    root.mainloop()
    return picked[0] if picked else None


def choose(question="Arayüz hangi tarayıcıda açılsın?"):
    """Ayardaki tarayıcının adı; henüz seçilmemişse sorar. Soru penceresi ana iş parçacığından çağrılmalı."""
    found = installed()
    name = saved()
    if name != DEFAULT and name not in found and len(found) > 1:
        answer = ask(list(found), question)
        name = answer[0] if answer else DEFAULT
        if answer and answer[1]:
            remember(name)
    return name


def open_with(name, url):
    found = installed()
    if name in found:
        try:
            subprocess.Popen([found[name], url])
            return
        except OSError as e:
            core.log_error("Tarayıcı açılamadı: " + repr(e))
    webbrowser.open(url)


def open_url(url):
    open_with(choose(), url)
