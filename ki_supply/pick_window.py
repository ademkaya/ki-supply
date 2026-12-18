# -*- coding: utf-8 -*-
"""Aday seçim penceresi: MCP sunucusu birden çok aday çıktığında bunu AYRI bir işlemde açar (tkinter ana iş parçacığı ister; sunucu
stdio'yu JSON-RPC için kullanır). Girdi stdin'den tek JSON: {"title", "prompt", "headers", "rows", "ok", "cancel"}.
Çıktı stdout'a tek satır: seçilen satırın sırası (0'dan) ya da -1 (iptal / kapatıldı). Çıkış kodu 0."""
import json
import sys


def ask(spec):
    import tkinter as tk
    from tkinter import ttk
    root = tk.Tk()
    root.title(spec.get("title") or "ki-supply")
    root.attributes("-topmost", True)
    root.geometry("820x420")
    result = {"index": -1}
    ttk.Label(root, text=spec.get("prompt") or "", wraplength=780, justify="left").pack(anchor="w", padx=10, pady=(10, 4))
    headers = spec.get("headers") or []
    tv = ttk.Treeview(root, columns=list(range(len(headers))), show="headings", selectmode="browse")
    for i, h in enumerate(headers):
        tv.heading(i, text=h)
        tv.column(i, width=90 if i not in (1, len(headers) - 1) else 200, anchor="w", stretch=(i == len(headers) - 1))
    for i, row in enumerate(spec.get("rows") or []):
        tv.insert("", "end", iid=str(i), values=row)
    tv.pack(fill="both", expand=True, padx=10, pady=4)
    if tv.get_children():
        tv.selection_set(tv.get_children()[0])
        tv.focus(tv.get_children()[0])

    def done(ok):
        sel = tv.selection()
        result["index"] = int(sel[0]) if ok and sel else -1
        root.destroy()
    bar = ttk.Frame(root)
    bar.pack(fill="x", padx=10, pady=8)
    ttk.Button(bar, text=spec.get("ok") or "OK", command=lambda: done(True)).pack(side="right")
    ttk.Button(bar, text=spec.get("cancel") or "Cancel", command=lambda: done(False)).pack(side="right", padx=6)
    tv.bind("<Double-1>", lambda e: done(True))
    root.bind("<Return>", lambda e: done(True))
    root.bind("<Escape>", lambda e: done(False))
    root.protocol("WM_DELETE_WINDOW", lambda: done(False))
    root.lift()
    root.focus_force()
    root.mainloop()
    return result["index"]


def main():
    spec = json.loads(sys.stdin.read() or "{}")
    try:
        index = ask(spec)
    except Exception:  # noqa  (ekran yok vb.: sunucu 'kullanılamıyor' sayar)
        return 3
    sys.stdout.write(str(index) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
