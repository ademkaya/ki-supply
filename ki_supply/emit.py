# -*- coding: utf-8 -*-
"""Metni kullanıcıya gösterir: konsola yazar; konsolsuz Windows uygulamasında önce başlatan konsola bağlanmayı dener,
olmazsa pencerede gösterir (tkinter yalnız o zaman içe aktarılır)."""
import sys


def safe_streams():
    """Çıktı boruya ya da dosyaya gidiyorsa (Windows'ta cp1252 gibi yerel kodlama Türkçe harfleri yazamaz) UTF-8 kullanılır;
    konsolda kodlama değişmez. Hiçbir durumda UnicodeEncodeError ile çökmesin diye hatalı karakterler değiştirilir."""
    for name in ("stdout", "stderr"):
        stream = getattr(sys, name, None)
        if stream is None or not hasattr(stream, "reconfigure"):
            continue
        try:
            if stream.isatty():
                stream.reconfigure(errors="replace")
            else:
                stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:  # noqa
            pass


def emit(text, title="ki-supply"):
    safe_streams()
    if sys.platform.startswith("win") and sys.stdout is None:
        try:
            import ctypes
            if ctypes.windll.kernel32.AttachConsole(-1):
                sys.stdout = open("CONOUT$", "w", encoding="utf-8")
        except Exception:  # noqa
            pass
    if sys.stdout is not None:
        try:
            print(text)
            return
        except Exception:  # noqa
            pass
    try:
        import tkinter as tk
        from tkinter import messagebox
        r = tk.Tk()
        r.withdraw()
        messagebox.showinfo(title, text)
        r.destroy()
    except Exception:  # noqa
        pass
