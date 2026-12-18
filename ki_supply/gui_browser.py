# -*- coding: utf-8 -*-
"""Kütüphane gezgini penceresi: kütüphanedeki parçaları tablo hâlinde gösterir (inceleme). Çift tık: parçayı ana ekrana yükler
(orası kütüphane yöneticisi). Sağ tık menüsü: distribütör kaldır, sembolü sil. Gezginde ekleme yapılmaz; distribütör eklemek
için ana ekrandaki aramalar (Yalnız ...) ya da terminal/MCP `add-distributor` kullanılır.
Veri browser.py'den, değişiklikler service/ops işlevlerinden gelir (terminal ve MCP ile aynı)."""
import threading
import tkinter as tk
from tkinter import ttk

from . import browser, ops, service
from .i18n import center_on, messagebox, tr, tr_widgets

COLS = (("id", "ID", 40), ("symbol", "Sembol", 300), ("mpn", "Üretici no", 150), ("mouser", "Mouser", 130),
        ("digikey", "Digi-Key", 130), ("farnell", "Farnell", 110), ("lcsc", "LCSC", 90), ("tme", "TME", 110),
        ("files", "Çizim/FP/3D/Resim", 120), ("footprint", "Footprint", 200))


class LibraryBrowser:
    def __init__(self, app):
        self.app, self.root = app, app.root
        self.rows, self.shown = [], []
        d = self.win = tk.Toplevel(self.root)
        d.title("Kütüphane gezgini")
        d.geometry("1300x560")
        d.transient(self.root)
        top = ttk.Frame(d, padding=6)
        top.pack(fill="x")
        ttk.Label(top, text="Ara:").pack(side="left")
        self.q = tk.StringVar()
        e = ttk.Entry(top, textvariable=self.q, width=40)
        e.pack(side="left", padx=4)
        self.q.trace_add("write", lambda *_: self.fill())
        ttk.Button(top, text="Yenile", command=self.refresh).pack(side="left", padx=4)
        self.info = tk.StringVar()
        ttk.Label(top, textvariable=self.info, foreground="#555555").pack(side="left", padx=8)
        mid = ttk.Frame(d, padding=(6, 0))
        mid.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(mid, columns=[c[0] for c in COLS], show="headings", selectmode="browse")
        for key, title, w in COLS:
            self.tree.heading(key, text=tr(title))
            self.tree.column(key, width=w, anchor="w", stretch=key in ("symbol", "footprint"))
        sb = ttk.Scrollbar(mid, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        bot = ttk.Frame(d, padding=6)
        bot.pack(fill="x")
        ttk.Button(bot, text="Kapat", command=d.destroy).pack(side="right")
        ttk.Label(bot, text="Çift tık: ana ekrana yükle. Sağ tık: işlemler. Çizim/FP/3D/Resim: ✓ var, – yok (diskteki dosyaya bakar).",
                  foreground="#555555").pack(side="left")
        self.menu = tk.Menu(d, tearoff=0)
        self.menu.add_command(label=tr("Ana ekrana yükle"), command=self.load_to_main)
        self.menu.add_separator()
        self.menu.add_command(label=tr("Özel dağıtıcı ekle..."), command=self.add_custom_distributor)
        self.menu.add_command(label=tr("Distribütör kaldır..."), command=self.remove_distributor)
        self.menu.add_command(label=tr("Sembolü sil..."), command=self.remove_symbol)
        for ev in ("<Button-3>", "<Button-2>"):          # Windows/Linux sağ tık, macOS
            self.tree.bind(ev, self.popup)
        self.tree.bind("<Delete>", lambda ev: self.remove_symbol())
        self.tree.bind("<Double-Button-1>", lambda ev: self.load_to_main())
        d.bind("<Escape>", lambda ev: d.destroy())
        tr_widgets(d)
        center_on(d, self.root)
        e.focus_set()
        self.refresh()

    # ----------------------------------------------------------------- tablo
    def refresh(self):
        try:
            t = browser.library_rows(self.app.eff)
        except service.ServiceError as ex:
            self.rows, self.shown = [], []
            self.tree.delete(*self.tree.get_children())
            self.info.set(str(ex))
            return
        self.rows = t["rows"]
        self.fill()

    def fill(self):
        self.shown = browser.filter_rows(self.rows, self.q.get())
        self.tree.delete(*self.tree.get_children())
        for i, r in enumerate(self.shown):
            vals = [r["id"], r["symbol"], r["mpn"]] + [r["slots"][k] for k, _ in browser.DISTRIBUTORS] \
                + [browser.asset_flags(r), r["footprint"]]
            self.tree.insert("", "end", iid=str(i), values=vals)
        self.info.set(f"{len(self.shown)} / {len(self.rows)}")

    def current(self):
        sel = self.tree.selection()
        if not sel:
            messagebox.showinfo("Parça seç", "Önce tablodan bir parça seç.")
            return None
        return self.shown[int(sel[0])]

    # ------------------------------------------------------------- işlemler
    def _thread(self, work):
        """İşi arka planda çalıştırır; hata tek cümleyle gösterilir; bitince tablo yenilenir."""
        def run():
            try:
                work()
            except service.ServiceError as ex:
                self.root.after(0, lambda m=str(ex): messagebox.showwarning("Yapılamadı", m))
            except Exception as ex:  # noqa
                self.root.after(0, lambda m=f"{type(ex).__name__}: {ex}": messagebox.showerror("Beklenmeyen hata", m))
            finally:
                service.confirm_handler = None
                self.root.after(0, self.refresh)
                self.root.after(0, lambda: self.app.set_status("Hazır."))
        threading.Thread(target=run, daemon=True).start()

    def _ask(self, title, values, ask_text=False):
        """Distribütör seçimi (+ isteğe bağlı numara/metin). Dönüş: (anahtar, metin) ya da None."""
        d = tk.Toplevel(self.win)
        d.title(title)
        d.transient(self.win)
        out = {}
        f = ttk.Frame(d, padding=10)
        f.pack(fill="both", expand=True)
        ttk.Label(f, text="Distribütör:").grid(row=0, column=0, sticky="w")
        names = [n for _, n in values]
        cb = ttk.Combobox(f, values=names, state="readonly", width=20)
        cb.current(0)
        cb.grid(row=0, column=1, sticky="w", padx=6, pady=2)
        txt = tk.StringVar()
        if ask_text:
            ttk.Label(f, text="Numara ya da metin:").grid(row=1, column=0, sticky="w")
            ent = ttk.Entry(f, textvariable=txt, width=40)
            ent.grid(row=1, column=1, padx=6, pady=2)
            ttk.Label(f, text="Boşsa sembolün üretici numarası aranır.", foreground="gray").grid(
                row=2, column=0, columnspan=2, sticky="w")
            ent.focus_set()

        def ok(*_):
            out["v"] = (values[cb.current()][0], txt.get().strip())
            d.destroy()
        bf = ttk.Frame(f)
        bf.grid(row=3, column=0, columnspan=2, sticky="e", pady=(8, 0))
        ttk.Button(bf, text="Tamam", command=ok).pack(side="right")
        ttk.Button(bf, text="Vazgeç", command=d.destroy).pack(side="right", padx=4)
        d.bind("<Return>", ok)
        d.bind("<Escape>", lambda e: d.destroy())
        tr_widgets(d)
        center_on(d, self.win)
        d.grab_set()
        self.win.wait_window(d)
        return out.get("v")

    def popup(self, ev):
        """Sağ tık: satırı seçer, işlem menüsünü açar."""
        iid = self.tree.identify_row(ev.y)
        if not iid:
            return
        self.tree.selection_set(iid)
        try:
            self.menu.tk_popup(ev.x_root, ev.y_root)
        finally:
            self.menu.grab_release()

    def load_to_main(self):
        """Seçili parçanın tüm alanlarını ana ekrana (kütüphane yöneticisi) yükler ve gezgini kapatır."""
        row = self.current()
        if not row:
            return
        try:
            r = service.read_symbol(self.app.eff, row["symbol"])
        except service.ServiceError as ex:
            messagebox.showwarning("Yapılamadı", str(ex))
            return
        app = self.app
        app.clear_all()
        for f, v in r["fields"].items():
            if f in app.vars:
                app.vars[f].set(v)
        app.name_var.set(r["symbol"])
        img = ops.part_image_path(app.eff.get("model_dir"), r["symbol"])          # kayıtlı yerel resim kopyası
        app.set_part_image((img, img, "kayıtlı kopya") if img else ("", "", ""))
        info = ops.load_part_info(app.eff.get("model_dir"), r["symbol"])        # kayıtlı stok ve teknik bilgi (son güncelleme tarihiyle)
        app.set_info(info or "")
        app.set_status(tr("Kütüphaneden yüklendi:") + " " + r["symbol"])
        self.win.destroy()
        app.root.lift()
        app.root.focus_force()

    def _ask_custom(self):
        """Ad ve sipariş numarası. Dönüş: (ad, numara) ya da None."""
        d = tk.Toplevel(self.win)
        d.title("Özel dağıtıcı ekle")
        d.transient(self.win)
        out = {}
        f = ttk.Frame(d, padding=10)
        f.pack(fill="both", expand=True)
        name, number = tk.StringVar(), tk.StringVar()
        for row, (label, var) in enumerate((("Dağıtıcı adı", name), ("Sipariş no", number))):
            ttk.Label(f, text=label).grid(row=row, column=0, sticky="w")
            e = ttk.Entry(f, textvariable=var, width=36)
            e.grid(row=row, column=1, padx=6, pady=2)
            if not row:
                e.focus_set()

        def ok(*_):
            out["v"] = (name.get().strip(), number.get().strip())
            d.destroy()
        bf = ttk.Frame(f)
        bf.grid(row=2, column=0, columnspan=2, sticky="e", pady=(8, 0))
        ttk.Button(bf, text="Tamam", command=ok).pack(side="right")
        ttk.Button(bf, text="Vazgeç", command=d.destroy).pack(side="right", padx=4)
        d.bind("<Return>", ok)
        d.bind("<Escape>", lambda e: d.destroy())
        tr_widgets(d)
        center_on(d, self.win)
        d.grab_set()
        self.win.wait_window(d)
        return out.get("v")

    def add_custom_distributor(self):
        row = self.current()
        if not row:
            return
        got = self._ask_custom()
        if not got:
            return
        cfg, symbol = self.app.eff, row["symbol"]
        self._thread(lambda: ops.add_custom_distributor(cfg, symbol, got[0], got[1], None, False))

    def remove_distributor(self):
        row = self.current()
        if not row:
            return
        filled = browser.filled_distributors(row)
        if not filled:
            messagebox.showinfo("Distribütör kaldır", "Bu parçada dolu distribütör yuvası yok.")
            return
        got = self._ask("Distribütör kaldır", filled, False)
        if not got:
            return
        dkey = got[0]
        label = dict(browser.DISTRIBUTORS).get(dkey, dkey)
        if not messagebox.askyesno("Distribütör kaldır", label + ": " + row["slots"][dkey] + "\n\n"
                                   + tr("Yuva boşaltılacak, diğer yuvalar kaymaz. Devam edilsin mi?")):
            return
        cfg, name = self.app.eff, row["symbol"]
        self._thread(lambda: ops.remove_distributor(cfg, name, dkey, None, False))

    def remove_symbol(self):
        row = self.current()
        if not row:
            return
        if not messagebox.askyesno("Sembolü sil", row["symbol"] + "\n\n"
                                   + tr("Sembol silinecek (yedek alınır). Footprint ve 3D dosyalarına dokunulmaz. Devam edilsin mi?")):
            return
        cfg, name = self.app.eff, row["symbol"]
        self._thread(lambda: ops.remove_symbol(cfg, [name], None, False))
