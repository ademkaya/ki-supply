# -*- coding: utf-8 -*-
"""Arayüz dili (Türkçe / English / Deutsch) ve ortak tkinter yardımcıları."""
import re
import tkinter as tk
from tkinter import messagebox as _tk_messagebox, filedialog as _tk_filedialog

from .translate import LANGS, I18N_ROWS, tr_to  # noqa: F401

LANG = "tr"


def tr(text):
    return tr_to(text, LANG)


class _TrProxy:
    """messagebox / filedialog çağrılarındaki başlık ve metinleri çevirir."""
    def __init__(self, mod):
        self._mod = mod

    def __getattr__(self, name):
        f = getattr(self._mod, name)
        if not callable(f):
            return f

        def wrapped(*a, **k):
            a = [tr(x) if isinstance(x, str) else x for x in a]
            for key in ("title", "message", "detail"):
                if isinstance(k.get(key), str):
                    k[key] = tr(k[key])
            if k.get("filetypes"):
                k["filetypes"] = [(tr(d), pat) for d, pat in k["filetypes"]]
            return f(*a, **k)
        return wrapped


messagebox = _TrProxy(_tk_messagebox)
filedialog = _TrProxy(_tk_filedialog)


def tr_widgets(w):
    """Bir pencere ve alt bileşenlerinin yazılarını (text) ve başlığını çevirir."""
    if LANG == "tr":
        return
    try:
        if isinstance(w, (tk.Tk, tk.Toplevel)):
            w.title(tr(w.title()))
    except tk.TclError:
        pass
    try:
        t = w.cget("text")
        if isinstance(t, str) and t:
            w.configure(text=tr(t))
    except (tk.TclError, AttributeError):
        pass
    for c in w.winfo_children():
        tr_widgets(c)


def center_on(win, parent):
    """Pencereyi ana pencerenin ortasına (biraz yukarı) yerleştirir."""
    try:
        win.update_idletasks()
        pw, ph = parent.winfo_width(), parent.winfo_height()
        ww, wh = win.winfo_reqwidth(), win.winfo_reqheight()
        x = parent.winfo_rootx() + max(0, (pw - ww) // 2)
        y = parent.winfo_rooty() + max(0, (ph - wh) // 3)
        win.geometry(f"+{max(0, x)}+{max(0, y)}")
    except tk.TclError:
        pass



