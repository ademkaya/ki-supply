# -*- coding: utf-8 -*-
"""ki-supply masaüstü arayüzü (tkinter)."""

import csv
import io
import json
import logging
import math
import os
import queue
import re
import shutil
import sys
import threading
import time
import traceback
import webbrowser
from pathlib import Path
from urllib.parse import quote

import requests
import tkinter as tk
from tkinter import ttk

from . import __version__, candidates, i18n, ops, service
from . import step2wrl
from .gui_footprint import FootprintChecker, FootprintReview, PREVIEW_RGB, draw_preview  # noqa: F401
from .browser import merge_results, same_folder, target_items
from .i18n import tr, tr_to, tr_widgets, messagebox, filedialog, center_on, LANGS, _tk_messagebox
from .core import (
    easyeda_availability,
    dk_list_with_exact,
    SaveFlow,
    APP_DIR,
    Api,
    ApiError,
    BOM_HEADERS,
    BOM_KEYS,
    BOM_OUT,
    LIFE_LABELS,
    lifecycle_text,
    footprint_note,
    part_lifecycle,
    BUILTIN_TEMPLATES,
    BomTable,
    CONFIG_PATH,
    DENSITIES,
    preview_bounds,
    preview_primitives,
    DENSITY_KEYS,
    DIST_LABEL,
    DIST_NAMES,
    DIST_SLOTS,
    FARNELL_NO_RE,
    FIELD_NAMES,
    HTTP_UA,
    KEEP_TEMPLATE_VALUE,
    LOG_PATH,
    MOUSER_NO_RE,
    PART_NUMBER_FIELDS,
    PKG_DIR,
    ONLY_MODES,
    SEARCH_MODES,
    available_search_modes,
    SearchCancelled,
    TEMPLATE_DIR,
    TEMPLATE_VALUES,
    _LogList,
    _bbox,
    _bunion,
    _f2,
    _model_xf,
    _set_prop_values,
    add_hidden_properties,
    is_mfr_field,
    _shapely,
    analyze_courtyard,
    footprint_view,
    footprint_issues,
    selectable_shapes,
    shape_hit,
    shapes_in_box,
    copy_shapes,
    silk_outside_courtyard,
    shape_key,
    delete_shapes,
    COPY_LAYERS,
    footprint_model_analysis,
    apply_footprint_changes,
    compose_attr,
    read_marks,
    set_marks,
    strip_marks,
    mark_polygon,
    marks_touch_pads,
    MARK_KINDS,
    ATTR_TYPES,
    ATTR_FLAG_NAMES,
    apply_courtyard,
    apply_template_from_library,
    IMAGE_ACCEPT,
    best_image,
    image_candidates,
    body_dims,
    body_fits,
    bom_part_rows,
    build_values,
    cell_text,
    clean,
    col_index,
    compare_signatures,
    complete_library,
    dims_text,
    candidate_info,
    canon_dist,
    dist_order,
    mpn_key,
    name_source,
    primary_dist,
    dk_category_names,
    dk_manufacturer,
    dk_open_url,
    dk_params,
    dk_variation_numbers,
    easyeda_fetch,
    easyeda_gfx,
    ensure_templates,
    fill_missing_fields,
    find_existing,
    find_lcsc,
    footprint_pads,
    force_ipv4,
    fp_geometry,
    free_name,
    info_text,
    is_node,
    lcsc_more_loader,
    library_symbol_names,
    list_footprints,
    list_templates,
    load_config,
    load_template_gfx,
    log_error,
    looks_like_part,
    make_variant,
    match_footprints,
    model_bbox3,
    model_points,
    model_ref,
    mpn_mismatches,
    name_has_mpn,
    name_mpn,
    name_with_mpn,
    norm,
    pad_signature,
    parse_sexpr,
    part_body_ref,
    part_image_urls,
    plan_dist_order,
    plan_fill_dists,
    plan_rename_mpn,
    plan_sch_rename,
    plan_sim_fill,
    pick_lcsc,
    pretty_nickname,
    propose_placement,
    propose_templates_from_library,
    sanitize_name,
    save_config,
    save_to_library,
    scan_bom,
    search_part,
    set_model_xf,
    symbol_pins,
    top_symbols,
    write_footprint,
    wrl_shapes,
)


def draw_courtyard(cv, r, W, H, sel=None, pad=16, fit=None):
    """analyze_courtyard sonucunu tk.Canvas'a çizer (footprint koordinatı, y aşağı). sel: gösterilecek öneri.
    fit: çizim alanına sığdırılacak kutu (verilmezse içerikten hesaplanır; iki çizimi aynı ölçekte göstermek için)."""
    g = r["geo"]
    prop = r.get("props", {}).get(sel) if sel else None
    boxes = [r.get("old"), r.get("pads_bb"), r.get("body_bb"), prop["bbox"] if prop else None,
             r["props"]["seyrek"]["bbox"] if "seyrek" in r.get("props", {}) else None,
             r["model_bb"] if r.get("model_bb") else None]
    bb = fit or _bunion(*boxes)
    if not bb:
        cv.create_text(W / 2, H / 2, text=tr("Çizilecek bir şey yok"))
        return
    sc = min((W - 2 * pad) / max(bb[2] - bb[0], 1e-3), (H - 2 * pad) / max(bb[3] - bb[1], 1e-3))
    ox = pad + ((W - 2 * pad) - (bb[2] - bb[0]) * sc) / 2 - bb[0] * sc
    oy = pad + ((H - 2 * pad) - (bb[3] - bb[1]) * sc) / 2 - bb[1] * sc
    P = lambda p: (ox + p[0] * sc, oy + p[1] * sc)              # noqa: E731
    for pts in g["pads"]:
        cv.create_polygon(*[c for p in pts[:4] for c in P(p)], fill="#c8c8c8", outline="#888888")
    col = {"body": "#3b6fb6", "silk": "#c9a400", "crt": "#d03030"}
    for cls, kind, pts, closed in g["shapes"]:
        if kind == "oval" and len(pts) == 2:
            cv.create_oval(*P(pts[0]), *P(pts[1]), outline=col[cls], width=2 if cls == "crt" else 1)
        elif len(pts) > 1:
            q = [c for p in (pts + [pts[0]] if closed else pts) for c in P(p)]
            cv.create_line(*q, fill=col[cls], width=2 if cls == "crt" else 1)
    if r.get("model_bb"):
        b = r["model_bb"]
        cv.create_rectangle(*P((b[0], b[1])), *P((b[2], b[3])),
                            outline="#e08000" if r["model_ok"] else "#999999", dash=(4, 3))
    if prop:
        q = [c for p in prop["pts"] + prop["pts"][:1] for c in P(p)]
        cv.create_line(*q, fill="#1a9a3a", width=2)
    cv.create_oval(*P((-0.15, -0.15)), *P((0.15, 0.15)), outline="#444444")      # orijin
    return P

class ImageTip:
    """Fareyle üstüne gelince imlecin yanında açılan küçük resim penceresi."""
    SIZE = 300

    def __init__(self, app):
        self.app, self.win, self.job, self.key = app, None, None, None

    def schedule(self, key, url, x, y, delay=400, left_of=None):
        """left_of: verilirse pencere bu bileşenin soluna, üst kenarı hizalı açılır."""
        if key == self.key and (self.win or self.job):
            return      # aynı satır: açık kalsın
        self.hide()
        self.key = key
        self.job = self.app.root.after(delay, lambda: self._show(key, url, x, y, left_of))

    def _place(self, w, x, y, left_of):
        if left_of is None:
            w.geometry(f"+{x + 18}+{y + 14}")
            return
        w.update_idletasks()
        gx = max(0, left_of.winfo_rootx() - w.winfo_reqwidth() - 8)
        w.geometry(f"+{gx}+{left_of.winfo_rooty()}")

    def _show(self, key, url, x, y, left_of=None):
        self.job = None
        if key != self.key:
            return
        w = tk.Toplevel(self.app.root)
        w.overrideredirect(True)
        try:
            w.attributes("-topmost", True)
        except tk.TclError:
            pass
        lab = tk.Label(w, text=tr("yükleniyor…" if url else "resim yok"), bg="white",
                       relief="solid", bd=1, padx=4, pady=4)
        lab.pack()
        self._place(w, x, y, left_of)
        self.win = w
        if not url:
            return

        def got(photo):
            if self.win is not w:
                return
            if photo:
                lab.configure(image=photo, text="")
                lab.image = photo
            else:
                lab.configure(text=tr("resim alınamadı"))
            self._place(w, x, y, left_of)     # boyut değişti: yeniden hizala
        self.app.load_image(url, self.SIZE, got)

    def hide(self):
        if self.job:
            try:
                self.app.root.after_cancel(self.job)
            except tk.TclError:
                pass
            self.job = None
        if self.win:
            try:
                self.win.destroy()
            except tk.TclError:
                pass
            self.win = None
        self.key = None


class App(FootprintReview):
    def __init__(self, root):
        self.root = root
        self.cfg = load_config()                       # kalıcı ayar (Ayarlar penceresi bunu yazar); yerel proje yolları BURAYA girmez
        self._target = ops.target_info(self.cfg)       # kayıt hedefi: varsayılan ya da yerel (etkin ayar _target["cfg"])
        self.api = Api(self.cfg)
        self.api.on_primary = lambda res: self.root.after(0, self._early_image, res)      # arama iş parçacığından
        self.api.on_partial = lambda res: self.root.after(0, self._partial_info, res)
        self.busy = False
        self.vars = {}
        self.combos = {}
        self.custom_gfx = None      # "Dosyadan seç" ile seçilen çizim (bu parça için)
        try:
            ensure_templates()
        except OSError as e:
            messagebox.showwarning("Şablon klasörü", f"Şablon klasörü oluşturulamadı:\n{e}")
        self._img_shown, self._img_waiting, self._pil = {}, {}, None       # yalnız EKRANDAKİ parçanın resimleri tutulur
        self._img_urls = ("", "", "")      # (küçük, büyük, kaynak) — ekrandaki parçanın
        self.img_tip = ImageTip(self)
        self._build_ui()
        tr_widgets(self.root)
        self._install_context_menu()
        self.clear()
        self.root.after(300, self.check_missing_keys)

    def check_missing_keys(self):
        """Kayıtlı anahtarlara dokunmaz; yalnızca eksik olanı sorar."""
        missing = [n for n, ok in (("Mouser", self.api.mouser_ok()), ("Digi-Key", self.api.dk_ok()),
                                   ("Farnell", self.api.farnell_ok())) if not ok]
        if not missing:
            return
        if len(missing) == 3:
            if self.api.lcsc_ok():
                return      # LCSC anahtarsız çalışıyor; yine de kullanılabilir
            self.open_settings()
            return
        if self.cfg.get("skip_missing_prompt") == ",".join(missing):
            return      # kullanıcı bu eksikler için "bir daha sorma" dedi
        ans = messagebox.askyesnocancel(
            "Eksik API bilgisi",
            "Kayıtlı anahtarların korunuyor. Şu distribütörün bilgisi eksik:\n\n  "
            + ", ".join(missing)
            + "\n\nŞimdi Ayarlar'dan girmek ister misin?\n\n"
              "Evet: Ayarlar açılır (diğer alanlar dolu gelir)\n"
              "Hayır: şimdilik geç\nİptal: bunun için bir daha sorma")
        if ans:
            self.open_settings()
        elif ans is None:
            self.cfg["skip_missing_prompt"] = ",".join(missing)
            save_config(self.cfg)

    # --- düzen ---
    def _build_ui(self):
        r = self.root
        r.title(tr("ki-supply Kütüphane Yöneticisi") + " " + __version__)
        r.geometry("1200x820")
        r.minsize(950, 620)

        top = ttk.Frame(r, padding=8)
        top.pack(side="top", fill="x")
        self._top = top
        ttk.Label(top, text="Parça no / arama:").pack(side="left")
        self.q_var = tk.StringVar()
        L = self.lockables = []      # BOM taraması sırasında kilitlenen kutular/düğmeler
        e = ttk.Entry(top, textvariable=self.q_var, width=42)
        e.pack(side="left", padx=4)
        e.bind("<Return>", lambda ev: self.search())
        e.focus_set()
        self.mode_var = tk.StringVar(value=tr("Otomatik"))
        mc = ttk.Combobox(top, textvariable=self.mode_var, state="readonly", width=14,
                          values=[tr(x) for x in available_search_modes(self.cfg)])
        mc.pack(side="left", padx=4)
        self.mode_combo = mc
        self.search_btn = ttk.Button(top, text="Ara", command=self.search)
        self.search_btn.pack(side="left", padx=4)
        b_clear = ttk.Button(top, text="Temizle", command=self.clear_all)
        b_clear.pack(side="left")
        self.list_btn = ttk.Button(top, text="Liste görünümü", command=self.open_last_list)
        self.list_btn.pack(side="left", padx=4)
        b_set = ttk.Button(top, text="Ayarlar", command=self.open_settings)
        b_set.pack(side="right")
        b_lib = ttk.Button(top, text="Kütüphane gezgini", command=self.open_browser)
        b_lib.pack(side="right", padx=4)
        L += [e, mc, b_clear, b_set, b_lib, self.list_btn]
        # BOM sonuçları arasında gezinme (tarama bitince görünür)
        self.nav = ttk.Frame(r, padding=(8, 0, 8, 4))   # üst satırın altında, kendi satırı
        ttk.Button(self.nav, text="◀ Önceki", command=lambda: self.nav_go(-1)).pack(side="left")
        self.nav_var = tk.StringVar()
        ttk.Button(self.nav, text="Sonraki ▶", command=lambda: self.nav_go(1)).pack(side="left", padx=(4, 0))
        ttk.Label(self.nav, textvariable=self.nav_var, anchor="w").pack(side="left", padx=8)
        self.bom_items, self.bom_idx = [], -1

        self.status_var = tk.StringVar(value="Hazır.")
        sbar = ttk.Frame(r, relief="sunken")
        sbar.pack(side="bottom", fill="x")
        # Arama sürerken dönen/kayan gösterge (arka planda distribütör verileri çekilirken); iş bitince gizlenir
        self.spinner = ttk.Progressbar(sbar, mode="indeterminate", length=140)
        ttk.Label(sbar, textvariable=self.status_var, anchor="w", padding=(6, 2)).pack(side="left", fill="x", expand=True)

        bottom = ttk.Frame(r, padding=8)
        bottom.pack(side="bottom", fill="x")
        # V7.0: kütüphane yolları sadece bilgi (gri); Ayarlar'dan atanır
        self.lib_var = tk.StringVar(value=self.eff.get("library", ""))
        self.lib_info = {}
        self._target_widgets = []          # yerel hedefte turuncuya dönen etiketler
        # Çizim şablonu artık ekranda yok; LCSC'den çizim gelmezse yedek olarak kullanılır
        self.tpl_var = tk.StringVar()
        self.tpl_combo = ttk.Combobox(bottom, textvariable=self.tpl_var, state="readonly")
        self.refresh_templates()
        self.set_template("direnc")

        # BOM stok taraması
        ttk.Label(bottom, text="BOM:").grid(row=4, column=0, sticky="w", pady=(4, 0))
        bomf = ttk.Frame(bottom)
        bomf.grid(row=4, column=1, sticky="ew", padx=4, pady=(4, 0))
        self.bom_var = tk.StringVar(value=self.cfg.get("bom_path", ""))
        w5 = ttk.Entry(bomf, textvariable=self.bom_var)
        w5.pack(side="left", fill="x", expand=True)
        ttk.Label(bomf, text="Üretici no sütunu:").pack(side="left", padx=(8, 2))
        self.bom_mpn_var = tk.StringVar(value=self.cfg.get("bom_mpn_col", ""))
        w6 = ttk.Entry(bomf, textvariable=self.bom_mpn_var, width=4)
        w6.pack(side="left")
        ttk.Label(bomf, text="Digi-Key no sütunu:").pack(side="left", padx=(8, 2))
        self.bom_dk_var = tk.StringVar(value=self.cfg.get("bom_dk_col") or self.cfg.get("bom_col", ""))
        w6b = ttk.Entry(bomf, textvariable=self.bom_dk_var, width=4)
        w6b.pack(side="left")
        L.append(w6b)
        bomb = ttk.Frame(bottom)
        bomb.grid(row=4, column=2, sticky="w", pady=(4, 0))
        w7 = ttk.Button(bomb, text="Seç...", command=self.pick_bom)
        w7.pack(side="left")
        L += [w5, w6, w7]
        self.bom_btn = ttk.Button(bomb, text="Stok tara", command=self.bom_toggle)
        self.bom_btn.pack(side="left")
        self.bom_stop = None
        bottom.columnconfigure(1, weight=1)

        pw = ttk.Panedwindow(r, orient="horizontal")
        pw.pack(side="top", fill="both", expand=True, padx=8)
        left = ttk.Frame(pw, padding=(0, 0, 8, 0))
        right = ttk.Frame(pw)
        pw.add(left, weight=3)
        pw.add(right, weight=2)
        self.pw, self.left = pw, left

        ttk.Label(left, text="Sembol adı", font=("TkDefaultFont", 9, "bold")
                  ).grid(row=0, column=0, sticky="w", pady=2)
        self.name_var = tk.StringVar()
        name_cell = ttk.Frame(left)
        name_cell.grid(row=0, column=1, sticky="ew", pady=2)
        w8 = ttk.Entry(name_cell, textvariable=self.name_var)
        w8.pack(fill="x")
        self.life_label = tk.Label(name_cell, fg="#ffffff", font=("TkDefaultFont", 9, "bold"), anchor="w", justify="left", padx=6, pady=2)
        name_cell.bind("<Configure>", lambda e: self.life_label.configure(wraplength=max(e.width - 12, 100)))
        self._life, self._life_ok = None, False
        L.append(w8)
        IMG_ROWS = 7     # resmin yanındaki satırlar kısa; altındakiler resim sütununa da uzanır
        for i, f in enumerate(FIELD_NAMES, start=1):
            span = 1 if i < IMG_ROWS else 2
            ttk.Label(left, text=f).grid(row=i, column=0, sticky="w", padx=(0, 8))
            v = tk.StringVar()
            self.vars[f] = v
            if f in ("Footprint", "Distributor Number", "Distributor Number 2"):
                w = ttk.Combobox(left, textvariable=v)
                self.combos[f] = w
                w.grid(row=i, column=1, columnspan=span, sticky="ew", pady=1)
            elif f == "Datasheet":
                # KiCad'deki gibi: kutunun sağında tıklanınca bağlantıyı açan dünya ikonu
                cell = ttk.Frame(left)
                cell.grid(row=i, column=1, columnspan=span, sticky="ew", pady=1)
                self._globe = self._globe_icon(cell)
                self._globe.pack(side="right", padx=(4, 0))
                w = ttk.Entry(cell, textvariable=v)
                w.pack(side="left", fill="x", expand=True)
            else:
                w = ttk.Entry(left, textvariable=v)
                w.grid(row=i, column=1, columnspan=span, sticky="ew", pady=1)
            L.append(w)
        left.columnconfigure(1, weight=1)

        # Kaydederken açılan "terminal" paneli (son alanın altı); işlem bitince kaybolur
        self._log_q = queue.Queue()
        self._log_on, self._log_has_err, self._log_last = False, False, None
        self.log_frame = ttk.Frame(left)        # form alanlarının altındaki boş yerde (BOM satırına kadar) açılır, iş bitince kaybolur
        self.log_row = len(FIELD_NAMES) + 1
        self.log_frame.grid(row=self.log_row, column=0, columnspan=3, sticky="nsew", pady=(10, 0))
        left.rowconfigure(self.log_row, weight=1)        # panel, alanların altındaki boşluğun tamamını doldurur
        hdr = ttk.Frame(self.log_frame)
        hdr.pack(fill="x")
        self.log_title = tk.StringVar(value="")
        ttk.Label(hdr, textvariable=self.log_title, font=("TkDefaultFont", 9, "bold")).pack(side="left")
        ttk.Button(hdr, text="✕", width=3, command=self.log_close).pack(side="right")
        lf = ttk.Frame(self.log_frame)
        lf.pack(fill="both", expand=True)
        self.log_text = tk.Text(lf, height=7, width=20, wrap="word", bg="#1e1e1e", fg="#d4d4d4",
                                insertbackground="#d4d4d4", font=("Consolas", 9), relief="flat",
                                state="disabled", padx=6, pady=4)
        lsb = ttk.Scrollbar(lf, command=self.log_text.yview)
        self.log_text.configure(yscrollcommand=lsb.set)
        lsb.pack(side="right", fill="y")
        self.log_text.pack(side="left", fill="both", expand=True)
        self.log_text.tag_configure("step", foreground="#4fc1ff")
        self.log_text.tag_configure("ok", foreground="#89d185")
        self.log_text.tag_configure("err", foreground="#f48771")
        self.log_text.tag_configure("warn", foreground="#e5c07b")
        self.log_frame.grid_remove()

        # Model durum alanı (log kapalıyken aynı yerde): sembol çizimi, footprint ve 3D dosyası için küçük durum ikonları
        self.model_frame = ttk.Frame(left)
        self.model_frame.grid(row=self.log_row, column=0, columnspan=3, sticky="new", pady=(12, 0))
        ttk.Label(self.model_frame, text="Modeller", font=("TkDefaultFont", 9, "bold")).pack(side="left", padx=(0, 12))
        self._model_icons = {}
        for key, label in (("drawing", "Sembol çizimi"), ("footprint", "Footprint"), ("model", "3D model"), ("image", "Resim")):
            cell = ttk.Frame(self.model_frame)
            cell.pack(side="left", padx=(0, 14))
            cv = tk.Canvas(cell, width=18, height=18, highlightthickness=0, bd=0)
            cv.pack(side="left")
            ttk.Label(cell, text=label).pack(side="left", padx=(4, 0))
            self._model_icons[key] = cv
            for w in (cv, cell):
                w.bind("<Enter>", lambda e, k=key: self._model_hint_show(k, e))
                w.bind("<Leave>", lambda e: self._model_hint_hide())
        self._model_tip = None
        self._model_texts, self._model_job = {}, None
        self.name_var.trace_add("write", lambda *a: self.model_status_soon())
        self.vars["Footprint"].trace_add("write", lambda *a: self.model_status_soon())

        # Parça resmi: alanların sağında, üstte. Üstüne gelince büyür, tıklayınca tarayıcıda açılır
        imgcol = ttk.Frame(left)
        imgcol.grid(row=0, column=2, rowspan=IMG_ROWS, sticky="n", padx=(10, 0), pady=2)
        box = tk.Frame(imgcol, width=132, height=132, bg="white", highlightthickness=1,
                       highlightbackground="#b0b0b0")
        box.pack()
        box.pack_propagate(False)
        self.img_label = tk.Label(box, text="(resim yok)", bg="white", fg="gray", cursor="hand2")
        self.img_label.pack(fill="both", expand=True)
        self.img_src_var = tk.StringVar(value="")
        ttk.Label(imgcol, textvariable=self.img_src_var, foreground="gray", justify="center",
                  wraplength=135).pack(pady=(4, 0))
        self.img_label.bind("<Button-1>", lambda e: self._open_part_image())
        self.img_label.bind("<Enter>", lambda e: (
            self.set_status("Resim: üstünde dur = büyüt, tıkla = tarayıcıda aç"),
            self.img_tip.schedule("panel", self._img_urls[1], e.x_root, e.y_root, delay=250)
            if self._img_urls[1] else None))
        self.img_label.bind("<Leave>", lambda e: self.img_tip.hide())

        ttk.Label(right, text="Stok ve teknik bilgi (parçaya özel .txt olarak kaydedilir)").pack(anchor="w")
        # Hedef + yol satırları + kaydet düğmesi: sağ panelin altında, bilgi kutusuyla aynı sol kenardan başlar (panel ayracı
        # kaydırılınca birlikte hareket eder). Önce paketlenir ki bilgi kutusu kalan yeri alsın.
        tgt = ttk.Frame(right)
        tgt.pack(side="bottom", fill="x", pady=(8, 0))
        self._tgt_frame = tgt
        lbl = ttk.Label(tgt, text="Hedef:", foreground="#555555", font=("Segoe UI", 9, "bold"))
        lbl.grid(row=0, column=0, sticky="w")
        self._target_widgets.append(lbl)
        pick = ttk.Frame(tgt)
        pick.grid(row=0, column=1, sticky="ew", padx=4, pady=(0, 2))
        change_btn = ttk.Button(pick, text="Değiştir...", command=self.change_target)
        change_btn.pack(side="right", padx=(4, 0))
        self.target_combo = ttk.Combobox(pick, state="readonly", width=40)
        self.target_combo.pack(side="left", fill="x", expand=True)
        self.target_combo.bind("<<ComboboxSelected>>", self.on_target_selected)
        self._target_items = []
        for i, (key, label) in enumerate((("library", "Sembol kütüphanesi:"),
                                          ("pretty_dir", "Footprint kütüphanesi:"),
                                          ("model_dir", "3D model klasörü:")), start=1):
            l1 = ttk.Label(tgt, text=label, foreground="#555555")
            l1.grid(row=i, column=0, sticky="w")
            v = tk.StringVar()
            l2 = ttk.Label(tgt, textvariable=v, foreground="#555555", font=("Consolas", 9))
            l2.grid(row=i, column=1, sticky="w", padx=4)
            self._target_widgets += [l1, l2]
            self.lib_info[key] = v
        tgt.columnconfigure(1, weight=1)
        self.save_btn = ttk.Button(tgt, text="Kütüphaneye kaydet", command=self.save)
        self.save_btn.grid(row=0, column=2, rowspan=3, sticky="nsew", padx=(12, 0))
        self.model_btn = ttk.Button(tgt, text="Model indir (çizim, footprint, 3D)", command=self.download_model)
        self.model_btn.grid(row=3, column=2, sticky="ew", padx=(12, 0), pady=(4, 0))
        L += [self.save_btn, self.model_btn, self.target_combo, change_btn]
        self.show_model_button()
        self.refresh_target()
        tf = ttk.Frame(right)
        tf.pack(fill="both", expand=True)
        self.info = tk.Text(tf, wrap="word", font=("Consolas", 9))
        sb = ttk.Scrollbar(tf, command=self.info.yview)
        self.info.configure(yscrollcommand=sb.set, state="disabled")
        sb.pack(side="right", fill="y")
        self.info.pack(side="left", fill="both", expand=True)

    # --- ürün resimleri ---
    def _need_pil(self):
        """JPG resimler için Pillow gerekir; yoksa bir kez yüklemeyi önerir."""
        if self._pil is None:
            mod = ensure_package("PIL", "pillow", "\n(Parça resimlerini göstermek için gerekiyor.)")
            if mod is None:
                self._pil = False
            else:
                from PIL import Image, ImageTk
                self._pil = (Image, ImageTk)
        return self._pil or None

    def load_image(self, url, size, cb):
        """Resmi (önbellekten ya da arka planda indirerek) size×size içine sığdırır;
        cb(PhotoImage veya None) ana iş parçacığında çağrılır."""
        if not url or not self._need_pil():
            cb(None)
            return
        Image, ImageTk = self._pil

        def deliver(img):
            if img is None:
                cb(None)
                return
            im = img.copy()
            im.thumbnail((size, size))
            cb(ImageTk.PhotoImage(im))

        img = self._read_image(url)
        if img is not None:
            deliver(img)
            return
        waiting = self._img_waiting.setdefault(url, [])
        waiting.append(deliver)
        if len(waiting) > 1:
            return      # aynı resim zaten iniyor

        def work():
            img = None
            try:
                r = self.api.http.get(url, timeout=15, headers={"User-Agent": HTTP_UA,
                                                               "Accept": IMAGE_ACCEPT})
                if r.status_code == 200 and r.content:
                    try:
                        im = Image.open(io.BytesIO(r.content))
                        im.load()
                    except Exception:  # noqa
                        log_error(f"Resim decode edilemedi (not an image): {url}  HTTP {r.status_code}, {r.headers.get('Content-Type', '?')}, "
                                  f"{r.headers.get('Content-Encoding', '-')}, {len(r.content)} bytes, first bytes: "
                                  f"{r.content[:60]!r}")
                        raise
                    img = im if im.mode in ("RGB", "RGBA") else im.convert("RGBA")
                else:
                    log_error(f"Resim alınamadı: {url}  HTTP {r.status_code}, "
                              f"{r.headers.get('Content-Type', '?')}, {len(r.content or b'')} bayt")
            except Exception:  # noqa
                log_error(f"Resim alınamadı: {url}\n" + traceback.format_exc())

            def done():
                if img is not None and url in self._img_urls[:2]:
                    self._img_shown[url] = img      # kayıtta ve büyütmede yeniden indirilmesin
                for fn in self._img_waiting.pop(url, []):
                    try:
                        fn(img)
                    except Exception:  # noqa
                        log_error(traceback.format_exc())
            self.root.after(0, done)
        threading.Thread(target=work, daemon=True).start()

    def _read_image(self, url):
        """Ekrandaki parçanın az önce inen resmi ya da kayıtlı yerel kopya; yoksa None (internetten indirilir)."""
        if url in self._img_shown:
            return self._img_shown[url]
        if not url or not self._need_pil() or not os.path.isfile(url):
            return None
        try:
            with self._pil[0].open(url) as im:
                im.load()
                return im.copy() if im.mode in ("RGB", "RGBA") else im.convert("RGBA")
        except Exception:  # noqa
            log_error(traceback.format_exc())
            return None

    def _partial_info(self, res):
        """Yanıt veren distribütörlerin bilgisi diğerleri beklenmeden panele yazılır (alanlar arama bitince dolar)."""
        if self.busy and not self.bom_stop:
            self.set_info(info_text(res, (self.cfg.get("currency") or "").strip()))

    def _early_image(self, res):
        """Parça belli olur olmaz resmi indirip gösterir; diğer distribütör sorguları arkada sürer."""
        if self.bom_stop:                                    # BOM taraması sürerken resim indirilmez
            return
        cands = image_candidates(res, dist_order(self.cfg))
        if cands:
            self.set_part_image(cands[0], alts=cands[1:])

    def set_part_image(self, urls, load=True, alts=()):
        """Ana paneldeki resmi ayarlar. urls = (küçük, büyük, kaynak). Resim inmezse alts'taki sıradakine geçilir."""
        self._img_urls = urls
        self._img_shown = {u: i for u, i in self._img_shown.items() if u in urls[:2]}      # önceki parçanınkiler bırakılır
        small, big, src = urls
        self.img_label.configure(image="", text=tr("(resim yok)" if not big else
                                 ("yükleniyor…" if load else "(gezinmede yüklenir)")))
        self.img_label.image = None
        self.img_src_var.set(tr(f"{src} resmi (temsilî)") if big else "")
        if not big or not load:
            return

        def got(photo):
            if self._img_urls is not urls:
                return      # bu arada başka parçaya geçildi
            if photo:
                self.img_label.configure(image=photo, text="")
                self.img_label.image = photo
            elif alts and self._pil is not False:
                self.set_part_image(alts[0], load, alts[1:])      # öncelik sırasındaki sonraki distribütör
            else:
                self.img_label.configure(text=tr("resim alınamadı" if self._pil is not False
                                         else "Pillow yüklü değil"))
        self.load_image(big, 124, got)

    def _open_part_image(self):
        if self._img_urls[1]:
            if os.path.isfile(self._img_urls[1]):
                open_folder(self._img_urls[1])
            else:
                webbrowser.open(self._img_urls[1])

    # --- fare: sağ tık menüsü, datasheet bağlantısı ---
    def _globe_icon(self, parent, size=18):
        """Küçük dünya ikonu (çizim; emoji Windows'taki Tk'de düzgün görünmeyebilir)."""
        try:
            bg = ttk.Style().lookup("TFrame", "background") or parent.winfo_toplevel().cget("bg")
        except tk.TclError:
            bg = None
        c = tk.Canvas(parent, width=size, height=size, highlightthickness=0, bd=0,
                      cursor="hand2", **({"bg": bg} if bg else {}))
        p, e = 2, size - 2                     # dış daire sınırı
        mid, col = size / 2, "#1a5fb4"
        c.create_oval(p, p, e, e, outline=col, width=1.5)                       # dünya
        c.create_oval(mid - 3.5, p, mid + 3.5, e, outline=col, width=1)          # boylam
        c.create_line(mid, p, mid, e, fill=col)                                  # başlangıç meridyeni
        c.create_line(p, mid, e, mid, fill=col)                                  # ekvator
        c.create_line(p + 1.6, mid - 4, e - 1.6, mid - 4, fill=col)              # enlemler
        c.create_line(p + 1.6, mid + 4, e - 1.6, mid + 4, fill=col)
        c.bind("<Button-1>", lambda ev: self.open_datasheet())
        c.bind("<Enter>", lambda ev: self.set_status("Datasheet bağlantısını tarayıcıda aç"))
        return c

    def open_datasheet(self):
        url = self.vars["Datasheet"].get().strip()
        if url.startswith("//"):
            url = "https:" + url
        if not re.match(r"https?://", url, re.I):
            messagebox.showinfo("Datasheet", "Datasheet alanında açılabilecek bir bağlantı yok "
                                             "(http:// veya https:// ile başlamalı).")
            return
        webbrowser.open(url)

    def _install_context_menu(self):
        """Tüm metin kutularında sağ tık: Kes / Kopyala / Yapıştır / Tümünü seç."""
        self._ctx = tk.Menu(self.root, tearoff=0)
        for cls in ("TEntry", "TCombobox", "Text"):
            self.root.bind_class(cls, "<Button-3>", self._show_ctx, add="+")
        for cls in ("TEntry", "TCombobox"):
            self.root.bind_class(cls, "<Control-a>", self._select_all_event, add="+")

    @staticmethod
    def _select_all_event(e):
        try:
            e.widget.select_range(0, "end")
            e.widget.icursor("end")
        except tk.TclError:
            pass
        return "break"

    def _show_ctx(self, e):
        w = e.widget
        is_text = isinstance(w, tk.Text)

        def selected():
            try:
                if is_text:
                    return w.get("sel.first", "sel.last")
                if w.selection_present():
                    return w.selection_get()
            except tk.TclError:
                pass
            return ""

        def whole():
            try:
                return w.get("1.0", "end-1c") if is_text else w.get()
            except tk.TclError:
                return ""

        def editable():
            try:
                if is_text:
                    return str(w.cget("state")) == "normal"
                return not (w.instate(["disabled"]) or w.instate(["readonly"]))
            except tk.TclError:
                return False

        def copy():
            txt = selected() or whole()     # seçim yoksa kutunun tamamı
            if txt:
                self.root.clipboard_clear()
                self.root.clipboard_append(txt)

        def select_all():
            try:
                if is_text:
                    w.tag_add("sel", "1.0", "end-1c")
                else:
                    w.select_range(0, "end")
                    w.icursor("end")
            except tk.TclError:
                pass

        try:
            has_clip = bool(self.root.clipboard_get())
        except tk.TclError:
            has_clip = False
        can_edit, sel = editable(), selected()
        m = self._ctx
        m.delete(0, "end")
        m.add_command(label=tr("Kes"), command=lambda: w.event_generate("<<Cut>>"),
                      state="normal" if (can_edit and sel) else "disabled")
        m.add_command(label=tr("Kopyala" if sel else "Tümünü kopyala"), command=copy,
                      state="normal" if (sel or whole()) else "disabled")
        m.add_command(label=tr("Yapıştır"), command=lambda: w.event_generate("<<Paste>>"),
                      state="normal" if (can_edit and has_clip) else "disabled")
        m.add_separator()
        m.add_command(label=tr("Tümünü seç"), command=select_all)
        if w is getattr(self, "_ds_widget", None) or (not is_text and re.match(r"(https?:)?//", whole())):
            m.add_separator()
            m.add_command(label=tr("Bağlantıyı tarayıcıda aç"),
                          command=lambda: webbrowser.open(("https:" + whole()) if whole().startswith("//")
                                                          else whole()))
        try:
            w.focus_set()
        except tk.TclError:
            pass
        try:
            m.tk_popup(e.x_root, e.y_root)
        finally:
            m.grab_release()

    # --- yardımcılar ---
    def set_status(self, text):
        self.status_var.set(tr(text))

    def set_info(self, text):
        self.info.configure(state="normal")
        self.info.delete("1.0", "end")
        self.info.insert("1.0", tr(text))
        self.info.configure(state="disabled")

    def run_on_main(self, func, *args):
        """İş parçacığından ana pencerede bir işlem çalıştırıp sonucunu bekler."""
        ev, box = threading.Event(), {}

        def runner():
            try:
                box["r"] = func(*args)
            finally:
                ev.set()
        self.root.after(0, runner)
        ev.wait()
        return box.get("r")

    def _files_checkbox(self, parent):
        """Eskiden 'sormadan indir' kutusuydu. Otomatik indirme KALDIRILDI (Adem, 06.12.2026): dosyalar her seferinde sorulur ya da
        'Model indir' düğmesiyle indirilir. Çağıranlar için her zaman işaretsiz bir değişken döner; ekranda kutu yoktur."""
        self.cfg["easyeda_ask"] = True
        return tk.BooleanVar(value=False)

    def _ask_choice(self, title, text, labels):
        """Düğme sayısı serbest küçük soru penceresi (ana iş parçacığında). Seçilen düğmenin sırası, Esc/kapatma: None."""
        d = tk.Toplevel(self.root)
        d.title(tr(title))
        d.transient(self.root)
        out = {"i": None}
        ttk.Label(d, text=tr(text), justify="left", padding=12, wraplength=520).pack(anchor="w")
        bf = ttk.Frame(d, padding=(12, 0, 12, 12))
        bf.pack(fill="x")

        def pick(i):
            out["i"] = i
            d.destroy()
        for i, lab in enumerate(labels):
            ttk.Button(bf, text=tr(lab), command=lambda i=i: pick(i)).pack(fill="x", pady=2)
        d.bind("<Escape>", lambda e: d.destroy())
        tr_widgets(d)
        center_on(d, self.root)
        d.grab_set()
        self.root.wait_window(d)
        return out["i"]

    def _lcsc_gate(self, res):
        """Bireysel aramada seçimden sonra LCSC'ye gidilsin mi? Hayır: kullanıcı EasyEDA dosyalarını istemedi; ekrandaki parçanın LCSC verisi
        varsa ve yeni ürünün üretici numarası AYNIysa tekrar sorgulanmaz; numara FARKLIysa TEK soru sorulur (ekle ve ekrandaki
        LCSC/EasyEDA verisi kalsın / ekle ve yenile / yeni parça başlat); cevap birleştirme sorusunda da kullanılır (ikinci uyarı yok)."""
        self._refresh_lcsc, self._mismatch_choice = False, None
        if self._files_choice is False:
            return False
        prev = getattr(self, "_last_res", None)
        if not (getattr(self, "_ask_files", False) and prev and prev.get("lcsc")):
            return True
        if mpn_key(prev.get("mpn")) == mpn_key(res.get("mpn")):
            return False                                   # aynı ürün: LCSC/EasyEDA verisi zaten ekranda
        text = (f"Ekrandaki parça: {prev.get('mpn')}\nBu ürün: {res.get('mpn')}\n\n"
                "Üretici numaraları farklı. Ekrandaki parçanın LCSC / EasyEDA verisi (footprint, 3D) var. Ne yapılsın?")
        i = self.run_on_main(self._ask_choice, "Üretici numaraları farklı", text,
                             ["Ekle: ekrandaki LCSC / EasyEDA verisi kalsın", "Ekle ve LCSC / EasyEDA verisini bu ürüne göre yenile",
                              "Yeni parça başlat (ekran bu parçayla değişir)"])
        if i is None:
            raise SearchCancelled()
        self._mismatch_choice = ("keep", "refresh", "new")[i]
        self._refresh_lcsc = i == 1
        return i != 0                                      # kalsın: LCSC'ye gidilmez; yenile ve yeni parça: LCSC sorgulanır

    def _ask_files_after_pick(self, parent):
        """Bireysel aramada seçimden sonra: EasyEDA dosyaları indirilsin mi? Cevap self._files_choice'e yazılır: True (LCSC de sorgulanır,
        dosyalar iner) / False (LCSC'ye hiç bakılmaz). Kutu işaretliyse sorulmadan True."""
        if not getattr(self, "_ask_files", False):
            return
        self._files_choice = False          # bireysel arama bağımsızdır: LCSC'ye gidilmez, dosya inmez (model: 'Model indir' düğmesi)

    def show_model_button(self):
        """'Model indir' yalnız kaydederken otomatik indirme KAPALIYSA görünür; açıksa dosyalar kayıtla iner."""
        if self.cfg.get("easyeda_enabled", True):
            self.model_btn.grid_remove()
        else:
            self.model_btn.grid()

    def download_model(self):
        """'Model indir': ekrandaki parça için sembol çizimi, footprint ve 3D model indirilip kütüphaneye yazılır (kayıt, dosyalarla).
        LCSC kodu alanlarda varsa o kullanılır; yoksa üretici numarasıyla LCSC'de aranır: birebir tek ürünse otomatik, belirsizse LCSC seçim
        penceresi açılır (sessiz seçim yok). İndirmeden önce LCSC verisinin distribütör yuvasına da girip girmeyeceği sorulur."""
        if self.busy or getattr(self, "_saving", False):
            return
        if not sanitize_name(self.name_var.get()):
            messagebox.showwarning("Eksik", "Sembol adı boş olamaz.")
            return
        values = {f: self.vars[f].get().strip() for f in FIELD_NAMES}
        if find_lcsc(values)[0]:                      # LCSC kodu zaten bir yuvada: doğrudan indir (hafızaya; kütüphaneye yazılmaz)
            self._stage_model(find_lcsc(values)[0])
            return
        mpn = next((values[f] for f in PART_NUMBER_FIELDS if values.get(f)), "")
        if not mpn:
            messagebox.showwarning("Eksik", "LCSC'de aranacak üretici numarası yok; önce parçayı ara ya da numarayı alana yaz.")
            return
        if not self.api.lcsc_ok():
            messagebox.showwarning("Ayar eksik", "Model dosyaları LCSC'den iner; LCSC ayarlarda kapalı.")
            return
        self.busy = True
        self._spin(True)
        self.set_status("LCSC'de model dosyaları için ürün aranıyor...")
        threading.Thread(target=self._model_worker, args=(mpn,), daemon=True).start()

    def _model_worker(self, mpn):
        try:
            self._ask_files = True                    # seçim penceresinde dosya kutusu görünmesin
            notes = []
            picked = pick_lcsc(self.api.lcsc_search(mpn), mpn, None, lambda t, o: self.run_on_main(self.choose_dialog, t, o), notes,
                               lcsc_more_loader(self.api, mpn))
            if not picked:
                raise SearchCancelled()
            self.root.after(0, self._model_ready, clean(picked.get("productCode")), picked)
        except SearchCancelled:
            self.root.after(0, self._cancelled)
        except Exception as e:  # noqa
            msg = str(e) if isinstance(e, ApiError) else f"{type(e).__name__}: {e}"
            self.root.after(0, self._fail, msg)

    def _model_ready(self, code, picked):
        """LCSC ürünü belli: LCSC verisi yuvaya da girsin mi diye sorar, sonra dosyaları indirip kaydeder."""
        self.busy = False
        self._spin(False)
        ans = messagebox.askyesnocancel(
            "LCSC yuvası",
            f"LCSC {code} ({clean(picked.get('productModel'))}) bulundu.\n\n"
            "LCSC verisi (numara, stok, fiyat) distribütör yuvasına da girilsin mi?\n\n"
            "Evet: LCSC yuvası doldurulur.\nHayır: yalnız sembol çizimi, footprint ve 3D indirilir; yuva boş kalır.\nİptal: hiçbir şey yapılmaz.")
        if ans is None:
            self.set_status("Model indirme iptal edildi.")
            return
        if ans:
            self._fill_lcsc_slot(code, picked)
        self._stage_model(code)

    @property
    def _ee_failed(self):
        """LCSC kodu -> EasyEDA indirmesinin neden başarısız olduğu (bu oturumda; aynı kod için yeniden sorulmaz ya da denenmez)."""
        if not hasattr(self, "_ee_failed_map"):
            self._ee_failed_map = {}
        return self._ee_failed_map

    @property
    def _ee_declined(self):
        if not hasattr(self, "_ee_declined_set"):
            self._ee_declined_set = set()
        return self._ee_declined_set

    def _ee_probe(self, lcsc):
        """EasyEDA bu LCSC kodu için çizim yayınlıyor mu? Hayırsa nedeni kaydedilir; kontrol edilemezse (ağ vb.) True (sorulur)."""
        ok, why = easyeda_availability(lcsc)
        if ok is False:
            self._ee_failed[lcsc] = why
            return False
        return True

    def _discard_staged(self):
        """Hafızadaki (indirilmiş ama kaydedilmemiş) model dosyalarını atar."""
        st, self._staged = getattr(self, "_staged", None), None
        if st:
            shutil.rmtree(st.get("tmp") or "", ignore_errors=True)

    def _stage_model(self, lcsc):
        """'Model indir': EasyEDA'dan sembol çizimi, footprint ve 3D modeli indirir ve geçici klasörde HAFIZADA tutar; kütüphaneye hiçbir şey
        yazmaz (Adem, 06.12.2026: indirme ile kayıt ayrı düğmelerdir). 'Kütüphaneye kaydet' bunları yazar ve ayrıca indirme sormaz."""
        self._discard_staged()
        self.log_open("EasyEDA indirme")
        try:
            ee, tmp = self._easyeda(lcsc)
        finally:
            if not self._log_has_err:
                self.log_close()
        if not ee:
            self._ee_failed[lcsc] = "EasyEDA'dan alınamadı"
            return
        if not (ee.get("sym") or ee.get("fp") or ee.get("model")):
            self._ee_failed[lcsc] = ee.get("reason") or "EasyEDA'da çizim yok"
            shutil.rmtree(tmp or "", ignore_errors=True)
            self.set_status(f"EasyEDA'da {lcsc} için sembol çizimi, footprint ve 3D model yok.")
            messagebox.showwarning("EasyEDA", ee.get("reason") or f"EasyEDA'da {lcsc} için sembol çizimi, footprint ve 3D model bulunamadı.")
            return
        self._staged = {"lcsc": lcsc, "ee": ee, "tmp": tmp}
        got = [n for n, k in (("sembol çizimi", "sym"), ("footprint", "fp"), ("3D model", "model")) if ee.get(k)]
        self.set_status(f"İndirildi ({', '.join(got)}): henüz kütüphaneye yazılmadı; 'Kütüphaneye kaydet' ile yazılır.")
        self.model_status_refresh()

    def _fill_lcsc_slot(self, code, picked):
        """LCSC verisini LCSC yuvasına yazar: adı LCSC olan yuva, yoksa ilk boş yuva."""
        slot = next((s for s in DIST_SLOTS if canon_dist(self.vars[s[0]].get()) == "LCSC"), None)
        if slot is None:
            slot = next((s for s in DIST_SLOTS if not self.vars[s[1]].get().strip() and not self.vars[s[2]].get().strip()), None)
        if slot is None:
            return
        self.vars[slot[0]].set("LCSC")
        self.vars[slot[1]].set(code)
        self.vars[slot[2]].set(clean(picked.get("productModel")))

    def choose_dialog(self, title, options):
        if getattr(options, "products", None) and getattr(options, "dist", ""):
            return self._choose_via_window(title, options)  # Mouser/Farnell/LCSC: tek ürün seçim penceresi (kaynak menüsü kilitli)
        self._spin(False)           # kullanıcı seçerken gösterge durur
        d = tk.Toplevel(self.root)
        d.title(title)
        d.transient(self.root)
        ttk.Label(d, text=title + " (çift tıkla veya Seç)", padding=6).pack(anchor="w")
        lb = tk.Listbox(d, width=110, height=min(15, max(3, len(options))))
        for o in options:
            lb.insert("end", o)
        lb.pack(fill="both", expand=True, padx=6)
        lb.selection_set(0)
        res = {"i": None}
        imgs = getattr(options, "images", None)
        if imgs:
            ttk.Label(d, text="Fareyle bir satırın üstünde durunca parçanın resmi görünür "
                              "(distribütör resmi, temsilî olabilir).",
                      foreground="gray", padding=(6, 2)).pack(anchor="w")

            def motion(e):
                i = lb.nearest(e.y)
                bb = lb.bbox(i)
                if bb and bb[1] <= e.y <= bb[1] + bb[3] and i < len(imgs):
                    self.img_tip.schedule(("liste", i), imgs[i] or "", e.x_root, e.y_root)
                else:
                    self.img_tip.hide()
            lb.bind("<Motion>", motion)
            lb.bind("<Leave>", lambda e: self.img_tip.hide())
            d.bind("<Destroy>", lambda e: self.img_tip.hide() if e.widget is d else None, add="+")

        def ok(*_):
            sel = lb.curselection()
            res["i"] = sel[0] if sel else None
            d.destroy()
        bf = ttk.Frame(d, padding=6)
        bf.pack(fill="x")
        count_var = tk.StringVar()
        ttk.Label(bf, textvariable=count_var, foreground="#555555").pack(side="left", padx=(0, 10))

        def show_count():
            count_var.set(tr("Listelenen ürün:") + f" {lb.size()}")
        show_count()
        loader = getattr(options, "more", None)        # örn. LCSC: sonraki sayfa (core.lcsc_more_loader)
        if loader:
            more_btn = ttk.Button(bf, text="Daha fazla yükle")

            def load_more():
                more_btn.state(["disabled"])
                self.set_status("Daha fazla ürün yükleniyor...")

                def work():
                    try:
                        rows = loader()
                    except Exception as e:  # noqa
                        rows = []
                        self.root.after(0, self.set_status, f"Daha fazla yüklenemedi: {str(e)[:120]}")

                    def done():
                        if not d.winfo_exists():
                            return
                        for r_ in rows:
                            lb.insert("end", r_)
                        if rows:
                            lb.configure(height=min(15, lb.size()))
                            show_count()
                            self.set_status(f"{len(rows)} ürün eklendi (toplam {lb.size()}).")
                            more_btn.state(["!disabled"])
                        else:
                            self.set_status("Başka ürün yok.")
                    self.root.after(0, done)
                threading.Thread(target=work, daemon=True).start()
            more_btn.configure(command=load_more)
            more_btn.pack(side="left")
        ttk.Button(bf, text="Seç", command=ok).pack(side="right")
        ttk.Button(bf, text="Vazgeç", command=d.destroy).pack(side="right", padx=4)
        lb.bind("<Double-Button-1>", ok)
        d.bind("<Return>", ok)
        d.bind("<Escape>", lambda e: d.destroy())
        tr_widgets(d)
        center_on(d, self.root)
        d.grab_set()
        lb.focus_set()
        self.root.wait_window(d)
        self._spin_resume()
        return res["i"]

    def _product_window(self, model, title="Ürün seçimi"):
        """Tek ürün seçim penceresi: dört kaynak (Digi-Key, Mouser, Farnell, LCSC), üstte kaynak menüsü ve arama kutusu, tablo, sağda
        Özellikler, 'Daha fazla yükle', EasyEDA kutusu. model: candidates.CandidateModel (kaynak başına ayrı liste; model.locked ise kaynak menüsü
        gri). Seçilen satırı candidates.Pick olarak döndürür; Pick.key satırın bulunduğu listenin kaynağıdır (menü değerinden bağımsız)."""
        self._spin(False)
        d = tk.Toplevel(self.root)
        d.title(tr(title) + " - " + candidates.LABELS[model.key])
        d.withdraw()
        d.transient(self.root)
        self.root.update_idletasks()
        W, H = 1250, 620
        x = min(max(0, self.root.winfo_rootx() + (self.root.winfo_width() - W) // 2), max(0, self.root.winfo_screenwidth() - W))
        y = min(max(0, self.root.winfo_rooty() + (self.root.winfo_height() - H) // 3), max(0, self.root.winfo_screenheight() - H - 40))
        d.geometry(f"{W}x{H}+{x}+{y}")
        res = {"pick": None, "busy": False}
        sort = {"col": "stock", "rev": True}
        asked = set()
        cache = {"infos": []}
        by_label = {candidates.LABELS[k]: k for k in candidates.KEYS}

        sbar = ttk.Frame(d, padding=(6, 6, 6, 0))
        sbar.pack(fill="x")
        ttk.Label(sbar, text="Kaynak:").pack(side="left")
        avail = [k for k in candidates.KEYS if model.available(k)] or [model.key]
        src_var = tk.StringVar(value=candidates.LABELS[model.key])
        src_cb = ttk.Combobox(sbar, textvariable=src_var, values=[candidates.LABELS[k] for k in avail], width=12,
                              state="disabled" if model.locked else "readonly")      # 'Yalnız X' ile açıldıysa kilitli
        src_cb.pack(side="left", padx=(4, 12))
        ttk.Label(sbar, text="Parça no:").pack(side="left")
        q_var = tk.StringVar(value=model.state.query)
        q_ent = ttk.Entry(sbar, textvariable=q_var, width=42)
        q_ent.pack(side="left", padx=4)
        s_btn = ttk.Button(sbar, text="Ara")
        s_btn.pack(side="left", padx=4)
        head = ttk.Frame(d, padding=6)
        head.pack(fill="x")
        info_var = tk.StringVar()
        ttk.Label(head, textvariable=info_var).pack(side="left")
        wait_bar = ttk.Progressbar(head, mode="indeterminate", length=120)     # arama sürerken dönen küçük animasyon (gizli başlar)
        ttk.Label(d, text="Çift tıkla / Enter = seç.  Sağ tık = kopyala / tarayıcıda aç.  Fareyle satırın üstünde dur = resim ve özellikler.",
                  foreground="gray", padding=(6, 0)).pack(anchor="w")
        pw = ttk.Panedwindow(d, orient="horizontal")
        pw.pack(fill="both", expand=True, padx=6, pady=4)
        lf, rf = ttk.Frame(pw), ttk.Frame(pw)
        pw.add(lf, weight=3)
        pw.add(rf, weight=1)
        tv = ttk.Treeview(lf, columns=[c[0] for c in self.LIST_COLS], show="headings", selectmode="browse")
        sb = ttk.Scrollbar(lf, command=tv.yview)
        tv.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        tv.pack(side="left", fill="both", expand=True)
        ttk.Label(rf, text="Özellikler").pack(anchor="w")
        props = tk.Text(rf, wrap="word", font=("Consolas", 9), width=44, state="disabled")
        props.pack(fill="both", expand=True)
        bf = ttk.Frame(d, padding=6)
        bf.pack(fill="x")
        more_btn = ttk.Button(bf, text="Daha fazla yükle")
        more_btn.pack(side="left")
        if not getattr(self, "_ask_files", False):          # bireysel aramada dosya kutusu yok: her işlem bağımsız, model 'Model indir' düğmesiyle istenir
            self._files_checkbox(bf)

        def fmt_stock(n):
            return f"{n or 0:,}".replace(",", ".")

        def sort_by(col):
            if col == "price":
                return
            sort["rev"] = not sort["rev"] if sort["col"] == col else (col == "stock")
            sort["col"] = col
            refill()
        cur_code = self.cfg.get("currency") or "EUR"
        for c, label, w in self.LIST_COLS:
            tv.heading(c, text=tr(label), command=lambda c=c: sort_by(c))
            tv.column(c, width=w, anchor="e" if c in ("stock", "price") else "w", stretch=(c == "desc"))

        def refill():
            st = model.state
            infos = cache["infos"] = model.infos()
            keep = tv.selection()
            tv.delete(*tv.get_children())
            tv.tag_configure("obsolete", foreground="#c0392b")
            tv.tag_configure("nrnd", foreground="#c77700")
            col = sort["col"]
            keyf = {"life": lambda i: infos[i].get("life", ""),
                    "stock": lambda i: infos[i]["stock"] or 0, "mfr": lambda i: infos[i]["mfr"].lower(),
                    "mpn": lambda i: infos[i]["mpn"].lower(), "desc": lambda i: infos[i]["desc"].lower()}.get(col, lambda i: i)
            for i in sorted(range(len(infos)), key=keyf, reverse=sort["rev"]):
                inf = infos[i]
                tv.insert("", "end", iid=str(i), tags=(inf.get("life", ""),),
                          values=(inf["mfr"], inf["mpn"], tr(LIFE_LABELS[inf["life"]]) if inf.get("life") in ("active", "obsolete", "nrnd") else "",
                                  fmt_stock(inf["stock"]), inf["price"], inf["desc"]))
            tv.heading("price", text=tr(f"Birim fiyat ({cur_code})") if model.key == "digikey" else tr("Birim fiyat"))
            note = tr("yüklenen satırlar sıralı; başlığa tıklayınca sıralama değişir")
            if model.key == "digikey" and st.loaded:                                # Digi-Key'e özgü: sıralamayı kim yaptı
                note = tr("Digi-Key ilgi sırası; aranan değerler öne alındı (Digi-Key en çok 300 sonuç verir)")
            tot = st.total
            info_var.set(tr("Listelenen ürün:") + f" {len(infos)}" + (f" / {tot}" if tot > len(infos) else "") + f"  ({note})"
                         if st.loaded else tr("Aramak için metin yaz ve Ara'ya bas."))
            more_btn.state(["!disabled"] if st.more and (not tot or len(infos) < tot) else ["disabled"])
            first = keep[0] if keep and tv.exists(keep[0]) else (tv.get_children() or [None])[0]
            if first is not None:
                tv.selection_set(first)
                tv.focus(first)
            else:
                show_props(None)

        def cur():
            sel = tv.selection()
            return int(sel[0]) if sel else None

        def show_props(i):
            infos = cache["infos"]
            props.configure(state="normal")
            props.delete("1.0", "end")
            if i is None or i >= len(infos):
                props.configure(state="disabled")
                return
            inf = infos[i]
            lines = list(inf["lines"])
            fill_it = inf["fillable"] and (model.key, inf["order"]) not in asked
            if fill_it:
                lines += ["", tr("Özellikler yükleniyor...")]
            props.insert("1.0", "\n".join(lines))
            props.configure(state="disabled")
            if fill_it:                                   # LCSC: özellikler listede yok, ayrıntıdan doldurulabilir
                asked.add((model.key, inf["order"]))
                key, code = model.key, inf["order"]

                def work():
                    try:
                        full = self.api.lcsc_detail(code)
                    except Exception:  # noqa
                        full = None

                    def done():
                        if not d.winfo_exists():
                            return
                        st = model.states[key]
                        if full and full.get("paramVOList") and i < len(st.products):
                            st.products[i]["paramVOList"] = full["paramVOList"]
                        if model.key == key:
                            cache["infos"] = model.infos()
                            if cur() == i:
                                show_props(i)
                    self.root.after(0, done)
                threading.Thread(target=work, daemon=True).start()
        tv.bind("<<TreeviewSelect>>", lambda e: show_props(cur()))

        hover = {"iid": None}

        def motion(e):
            iid = tv.identify_row(e.y)
            if not iid:
                self.img_tip.hide()
                return
            if hover["iid"] != iid:
                hover["iid"] = iid
                show_props(int(iid))
            st = model.state
            if int(iid) < len(st.products):
                self.img_tip.schedule(("urun", model.key, iid), part_image_urls(candidates.SHORT[model.key], st.products[int(iid)])[1],
                                      e.x_root, e.y_root)
        tv.bind("<Motion>", motion)
        tv.bind("<Leave>", lambda e: (self.img_tip.hide(), hover.update(iid=None), show_props(cur())))

        def busy_on(text):
            res["busy"] = True
            s_btn.state(["disabled"])
            more_btn.state(["disabled"])
            src_cb.state(["disabled"])
            info_var.set(text)
            wait_bar.pack(side="left", padx=10)
            wait_bar.start(12)

        def busy_off():
            res["busy"] = False
            if not d.winfo_exists():
                return False
            wait_bar.stop()
            wait_bar.pack_forget()
            s_btn.state(["!disabled"])
            if not model.locked:
                src_cb.state(["!disabled"])
            return True

        def do_search(*_):
            text = q_var.get().strip()
            if not text or res["busy"]:
                return "break"
            key = model.key
            busy_on(tr(f"{candidates.LABELS[key]}: '{text}' aranıyor..."))

            def work():
                err = None
                try:
                    model.search(text)
                except Exception as e:  # noqa
                    err = e

                def done():
                    if not busy_off():
                        return
                    if err is not None:
                        messagebox.showerror(candidates.LABELS[key], str(err)[:300], parent=d)
                    tv.selection_remove(tv.selection())
                    refill()
                    tv.yview_moveto(0)
                self.root.after(0, done)
            threading.Thread(target=work, daemon=True).start()
            return "break"          # Enter, pencerenin "seç" kısayolunu tetiklemesin
        s_btn.configure(command=do_search)
        q_ent.bind("<Return>", do_search)

        def on_source(*_):
            key = by_label.get(src_var.get())
            if not key or key == model.key or res["busy"]:
                return
            try:
                model.switch(key)
            except ValueError:
                src_var.set(candidates.LABELS[model.key])
                return
            q_var.set(model.state.query)
            d.title(tr(title) + " - " + candidates.LABELS[key])
            tv.selection_remove(tv.selection())
            refill()                                       # kaynağın önceki listesi kayıttan gelir (sorgu harcanmaz); yoksa boş, kullanıcı Ara'ya basar
        src_cb.bind("<<ComboboxSelected>>", on_source)

        def load_more():
            if res["busy"] or not model.state.more:
                return
            busy_on(tr("Daha fazla ürün yükleniyor..."))

            def work():
                try:
                    model.load_more()
                except Exception as e:  # noqa
                    self.root.after(0, self.set_status, f"Daha fazla yüklenemedi: {str(e)[:120]}")

                def done():
                    if busy_off():
                        refill()
                self.root.after(0, done)
            threading.Thread(target=work, daemon=True).start()
        more_btn.configure(command=load_more)

        # sağ tık menüsü
        ctx = tk.Menu(d, tearoff=0)

        def copy_text(t):
            if t:
                d.clipboard_clear()
                d.clipboard_append(t)
                self.set_status(f"Kopyalandı: {t}")

        def open_url(u):
            if u:
                webbrowser.open(u)

        def popup(e):
            iid = tv.identify_row(e.y)
            if not iid:
                return
            tv.selection_set(iid)
            inf = cache["infos"][int(iid)]
            name = candidates.LABELS[model.key]
            ctx.delete(0, "end")
            ctx.add_command(label=tr("Üretici numarasını kopyala"), command=lambda: copy_text(inf["mpn"]))
            ctx.add_command(label=tr(f"{name} numarasını kopyala"), command=lambda: copy_text(inf["order"]),
                            state="normal" if inf["order"] else "disabled")
            ctx.add_command(label=tr("Satırı kopyala"),
                            command=lambda: copy_text("\t".join(str(x) for x in (inf["mfr"], inf["mpn"], inf["stock"], inf["price"], inf["desc"]))))
            ctx.add_separator()
            ctx.add_command(label=tr(f"{name} sayfasını tarayıcıda aç"), command=lambda: open_url(inf["url"]),
                            state="normal" if inf["url"] else "disabled")
            ctx.add_command(label=tr("Datasheet'i aç"), command=lambda: open_url(inf["datasheet"]),
                            state="normal" if inf["datasheet"] else "disabled")
            ctx.add_separator()
            for kind, nm in (("mouser", "Mouser"), ("lcsc", "LCSC")):
                ctx.add_command(label=tr(f"{nm}'da tarayıcıda aç (test)"),
                                command=lambda k=kind: open_url(dk_open_url(k, inf["mpn"], self.cfg, inf["mfr"])))
            ctx.tk_popup(e.x_root, e.y_root)
        tv.bind("<Button-3>", popup)
        tv.bind("<Control-c>", lambda e: cur() is not None and copy_text(cache["infos"][cur()]["mpn"]))

        def ok(*_):
            i = cur()
            if i is None or res["busy"]:
                return
            res["pick"] = model.pick(i)                       # kaynak: satırın bulunduğu listenin kaynağı
            self._ask_files_after_pick(d)
            d.destroy()
        ttk.Button(bf, text="Seç", command=ok).pack(side="right")
        ttk.Button(bf, text="Vazgeç", command=d.destroy).pack(side="right", padx=4)
        tv.bind("<Double-Button-1>", lambda e: tv.identify_row(e.y) and ok())
        tv.bind("<Return>", ok)
        d.bind("<Escape>", lambda e: d.destroy())
        d.bind("<Destroy>", lambda e: self.img_tip.hide() if e.widget is d else None, add="+")
        refill()
        tr_widgets(d)
        d.deiconify()
        center_on(d, self.root)
        d.grab_set()
        q_ent.focus_set() if not model.state.loaded else tv.focus_set()      # Liste görünümü kendiliğinden aramaz: kullanıcı seçer
        self.root.wait_window(d)
        self._spin_resume()
        return res["pick"]

    LIST_COLS = (("mfr", "Üretici", 130), ("mpn", "Üretici no", 170), ("life", "Durum", 120),
                 ("stock", "Stok", 80), ("price", "Birim fiyat", 80),
                 ("desc", "Açıklama", 330))

    def list_dialog(self, query, prods, total, dk_sorted):
        """Digi-Key listesi (otomatik arama ve 'Yalnız Digi-Key'): tek ürün seçim penceresi, kaynak menüsü kilitli (Digi-Key).
        Seçilen Digi-Key ürününü (dict) ya da None döndürür."""
        model = candidates.CandidateModel(self.api, "digikey", query, True, states=self._list_states_get())
        model.prefill("digikey", query, list(prods), total, {"sorted": dk_sorted})
        pick = self._product_window(model, "Ürün seçimi")
        return pick.product if pick else None

    def _list_states_get(self):
        """Pencereler arası ortak kaynak başına liste kayıtları (Liste görünümü ve 'Yalnız X' pencereleri aynı listeleri görür)."""
        if getattr(self, "_list_states", None) is None:
            self._list_states = candidates.new_states()
        return self._list_states

    def _choose_via_window(self, title, options):
        """Mouser/Farnell/LCSC seçimi (core.pick_*): aynı ürün seçim penceresi, kaynak menüsü kilitli. Seçilen ürünün options.products'taki
        sırasını döndürür (arama kutusuyla liste değiştiyse yeni ürün listenin sonuna eklenir; pick_* aynı listeden okur)."""
        key = {v: k for k, v in candidates.LABELS.items()}[options.dist]
        api = self.api
        total = options.total or getattr(api, {"mouser": "mouser_total", "farnell": "farnell_total", "lcsc": "lcsc_total", "tme": "tme_total"}.get(key, ""), 0)
        model = candidates.CandidateModel(api, key, options.query or "", True, states=self._list_states_get())
        model.prefill(key, options.query or "", options.products, total)
        pick = self._product_window(model, "Ürün seçimi")
        if pick is None:
            return None
        prods = options.products
        for j, p in enumerate(prods):
            if p is pick.product:
                return j
        prods.append(pick.product)
        return len(prods) - 1

    def _spin(self, on):
        """Durum çubuğundaki hareketli göstergeyi açar/kapatır."""
        try:
            if on:
                if not self.spinner.winfo_ismapped():
                    self.spinner.pack(side="right", padx=8, pady=2)
                self.spinner.start(12)
            else:
                self.spinner.stop()
                self.spinner.pack_forget()
        except tk.TclError:
            pass

    def _spin_resume(self):
        """Kullanıcı bir pencereden döndü: arama hâlâ sürüyorsa gösterge yeniden başlar."""
        if self.busy and not getattr(self, "bom_stop", None):
            self._spin(True)

    def show_lifecycle(self, life):
        """Sembol adının altındaki üretim durumu şeridi (aktif parçada görünmez)."""
        self._life, self._life_ok = life, False
        line = lifecycle_text(life, tr)
        if not line:
            self.life_label.pack_forget()
            return
        colour = {"obsolete": "#c0392b", "nrnd": "#c77700"}.get(life["state"], "#777777")
        self.life_label.configure(text=line, bg=colour)
        self.life_label.pack(fill="x", pady=(2, 0))

    def clear(self):
        self.show_lifecycle(None)
        for f in FIELD_NAMES:
            self.vars[f].set(TEMPLATE_VALUES[f] if f in KEEP_TEMPLATE_VALUE else "")
        for i, nm in enumerate(dist_order(self.cfg)):
            self.vars[DIST_SLOTS[i][0]].set(nm)
        self.name_var.set("")
        self.combos["Distributor Number"]["values"] = []
        self.combos["Distributor Number 2"]["values"] = []
        self.combos["Footprint"]["values"] = self.fp_values(self.fp_list())
        self.set_info("")
        self.set_part_image(("", "", ""))
        self.set_status("Hazır.")

    def clear_all(self):
        """Temizle düğmesi: alanlar ve bireysel aramaların birikimi (self._last_res) sıfırlanır; hafızadaki model indirmesi de atılır.
        DİKKAT: clear() birikimi SIFIRLAMAZ; _show_result sonucu kaydedip hemen clear() çağırır."""
        self._discard_staged()
        self.clear()
        self._last_res = None

    @property
    def eff(self):
        """Kayıt, footprint eşleştirme ve gezgin için etkin ayar: yerel proje seçiliyse onun yolları, değilse self.cfg."""
        return self._target["cfg"]

    def apply_dist_order(self):
        """Ayarlardaki distribütör önceliği değişince soldaki formdaki yuva üçlüleri (ad, numara, üretici no) yeni sıraya dizilir.
        Her üçlü adına göre taşınır: veri kaybolmaz; adı tanınmayan (elle yazılmış) dolu yuva yerinde bırakılır."""
        order = dist_order(self.cfg)
        slots = {}
        for s in DIST_SLOTS:
            name = canon_dist(self.vars[s[0]].get())
            if name and name not in slots:
                slots[name] = tuple(self.vars[x].get() for x in s)
            elif self.vars[s[1]].get().strip() or self.vars[s[2]].get().strip():
                if not name:
                    return                          # tanınmayan adlı dolu yuva: sıra karışmasın diye hiçbir şey değiştirilmez
        for i, s in enumerate(DIST_SLOTS):
            name = order[i]
            _n, num, mpn = (slots.get(name) or (name, "", ""))[:3]
            self.vars[s[0]].set(name)
            self.vars[s[1]].set(num)
            self.vars[s[2]].set(mpn)
        res = getattr(self, "_last_res", None) or {}
        dk_field = DIST_SLOTS[order.index("Digikey")][1]
        for f, w in self.combos.items():          # Digi-Key ambalaj numarası listesi artık hangi yuvadaysa ona bağlanır
            if f in (s[1] for s in DIST_SLOTS):
                w["values"] = dk_variation_numbers(res["dk"]) if (f == dk_field and res.get("dk")) else []

    def refresh_search_modes(self):
        """Arama modu listesini ayardaki anahtarlara göre yeniler; seçili mod artık yoksa Otomatik'e döner."""
        modes = [tr(x) for x in available_search_modes(self.cfg)]
        self.mode_combo["values"] = modes
        if self.mode_var.get() not in modes:
            self.mode_var.set(tr("Otomatik"))

    def refresh_target(self):
        """Hedef satırını, yol satırlarını ve kaydet düğmesini etkin hedefe göre yeniler."""
        self._target = ops.target_info(self.cfg)
        info = self._target
        slot = ops.local_slot()                         # terminal ve MCP ile aynı tek yerel kütüphane
        self._target_items, cur = target_items(info, Path(self.cfg.get("library") or "").stem,
                                               [[slot["folder"], slot["name"]]] if slot else [])
        labels = [tr(it["label"]) for it in self._target_items]
        self.target_combo["values"] = labels
        self.target_combo.current(cur)
        local = info["kind"] == "yerel"
        color = "#c2410c" if local else "#555555"
        for w in self._target_widgets:
            w.configure(foreground=color)
        self.save_btn.configure(text=(tr("Yerel kütüphaneye kaydet") + f" ({info['name']})") if local else tr("Kütüphaneye kaydet"))
        self._update_lib_info()
        if info["error"]:
            self.set_status(tr("Yerel kütüphane kullanılamıyor:") + " " + info["error"])
        try:
            self.combos["Footprint"]["values"] = self.fp_values(self.fp_list())
        except (KeyError, tk.TclError):
            pass

    def on_target_selected(self, _ev=None):
        i = self.target_combo.current()
        it = self._target_items[i] if 0 <= i < len(self._target_items) else None
        if not it:
            return
        try:
            if it["kind"] == "default":
                if self._target["kind"] == "yerel":
                    ops.select_active_library(self.cfg, "default")      # yerel saklanır
            elif it["kind"] == "local":
                if not (self._target["kind"] == "yerel" and same_folder(self._target["folder"], it["folder"])):
                    self._use_local(it["folder"], it["name"])
            elif it["kind"] == "new":
                self.local_dialog()
        except service.ServiceError as e:
            messagebox.showwarning("Yerel kütüphane", str(e))
        self.refresh_target()

    def change_target(self):
        """Seçili satırın (varsayılan ya da yerel) klasörünü değiştirir."""
        self.folder_dialog(default=self._target["kind"] != "yerel")
        self.refresh_target()

    def _use_local(self, folder, name):
        """Yerel kütüphaneyi etkinleştirir (yoksa CLI'daki set-local-library-path gibi kurar)."""
        ops.set_local_library_path(self.cfg, folder, name or None, trusted=True)     # klasörü kişi seçti: sistem klasörü kuralı yok

    def local_dialog(self):
        self.folder_dialog(default=False)

    def folder_dialog(self, default):
        """Varsayılan ya da yerel kütüphane: yalnız klasör seçilir, sembol/footprint/3D yerleri algılanıp gösterilir."""
        d = tk.Toplevel(self.root)
        d.title(tr("Varsayılan kütüphane" if default else "Yerel kütüphane"))
        d.transient(self.root)
        f = ttk.Frame(d, padding=12)
        f.pack(fill="both", expand=True)
        start = (self.cfg.get("default_project") or "") if default else ""
        folder_var = tk.StringVar(value=start)
        name_var = tk.StringVar(value=Path(self.cfg.get("library") or "").stem if start else "")
        ttk.Label(f, text=tr("Klasör:")).grid(row=0, column=0, sticky="w")
        ttk.Entry(f, textvariable=folder_var, width=56).grid(row=0, column=1, padx=6, pady=3)
        ttk.Label(f, text=tr("Kütüphane adı:")).grid(row=1, column=0, sticky="w")
        names = ttk.Combobox(f, textvariable=name_var, width=30)
        names.grid(row=1, column=1, sticky="w", padx=6, pady=3)
        found = ttk.Label(f, foreground="#6b7280", justify="left")
        found.grid(row=2, column=0, columnspan=3, sticky="w", pady=(6, 0))

        def show(*_):
            raw = folder_var.get().strip()
            root = Path(raw)
            if not raw or not root.is_dir():
                names["values"], found["text"] = [], ""
                return
            try:
                names["values"] = list(service.library_names(root))
                lay = service.project_layout(root, name_var.get().strip() or None)
            except (service.ServiceError, OSError) as e:
                found["text"] = str(e)
                return
            lines = []
            for label, key in (("Sembol", "library"), ("Footprint", "pretty"), ("3D model", "models")):
                p = lay[key]
                lines.append(f"{tr(label)}: {p.relative_to(root)}  ({tr('bulundu' if p.exists() else 'oluşturulacak')})")
            found["text"] = "\n".join(lines)

        def browse():
            p = filedialog.askdirectory(parent=d, title=tr("Kütüphane klasörü"))
            if p:
                name_var.set("")
                folder_var.set(p)
        ttk.Button(f, text=tr("Gözat..."), command=browse).grid(row=0, column=2)
        folder_var.trace_add("write", show)
        name_var.trace_add("write", show)
        show()
        out = {}

        def ok(*_):
            if not folder_var.get().strip():
                messagebox.showwarning("Eksik", "Klasör seç.", parent=d)
                return
            out["v"] = (folder_var.get().strip(), name_var.get().strip())
            d.destroy()
        bf = ttk.Frame(f)
        bf.grid(row=3, column=0, columnspan=3, sticky="e", pady=(10, 0))
        ttk.Button(bf, text=tr("Tamam"), command=ok).pack(side="right")
        ttk.Button(bf, text=tr("Vazgeç"), command=d.destroy).pack(side="right", padx=4)
        d.bind("<Return>", ok)
        d.bind("<Escape>", lambda e: d.destroy())
        center_on(d, self.root)
        d.grab_set()
        self.root.wait_window(d)
        if out.get("v"):
            try:
                if default:
                    self._use_default(*out["v"])
                else:
                    self._use_local(*out["v"])
            except (service.ServiceError, OSError) as e:
                messagebox.showwarning("Kütüphane", out["v"][0] + "\n\n" + str(e))

    def _use_default(self, folder, name):
        ops.set_default_library_path(self.cfg, folder, name or None, trusted=True)
        saved = load_config()
        for k in ("default_project", "library", "pretty_dir", "model_dir", "model_var"):
            self.cfg[k] = saved.get(k, "")

    def fp_list(self):
        return list_footprints(self.eff.get("pretty_dir", ""))

    def fp_values(self, names):
        nick = pretty_nickname(self.eff.get("pretty_dir", "")) if self.eff.get("pretty_dir") else ""
        return [f"{nick}:{n}" for n in names]

    def search(self):
        query = self.q_var.get().strip()
        if not query or self.busy:
            return
        if not candidates.available_keys(self.api):
            messagebox.showwarning("Ayar eksik", "Önce Ayarlar'dan API bilgilerini gir.")
            return
        self.busy = True
        self.search_btn.state(["disabled"])
        self._spin(True)
        self.set_status("Aranıyor...")
        threading.Thread(target=self._worker, args=(query, {tr(x): x for x in SEARCH_MODES}.get(self.mode_var.get(), "Otomatik")),
                         daemon=True).start()

    def _finish_pick(self, p, only=None):
        """Listeden seçilen Digi-Key ürününü ana ekrana aktarır (diğerleri üretici no ile; only: bireysel arama)."""
        dkno = (dk_variation_numbers(p) or [clean(p.get("ManufacturerProductNumber"))])[0]
        res = search_part(
            self.api, dkno, "Digi-Key no",
            lambda t, o: self.run_on_main(self.choose_dialog, t, o),
            lambda s: self.root.after(0, self.set_status, s), dk_product=p, only=only,
            name_dist=None if only else name_source(self.cfg), with_lcsc=self._lcsc_gate)
        if self._files_choice is not None:
            res["_files"] = self._files_choice
        self.root.after(0, self._apply, self._merge_individual(res, only))

    def open_browser(self):
        """Kütüphane gezgini: kütüphanedeki parçalar, distribütör ekle/kaldır, sembol sil."""
        from .gui_browser import LibraryBrowser
        if not (self.eff.get("library") or "").strip():
            messagebox.showwarning("Ayar eksik", "Önce Ayarlar'dan sembol kütüphanesini seç.")
            return
        LibraryBrowser(self)

    def open_last_list(self):
        """Liste görünümü: tek ürün seçim penceresi, kaynak menüsü AKTİF (Digi-Key, Mouser, Farnell, LCSC). Her kaynağın son listesi oturum
        boyunca saklanır; Liste görünümü her açılışta yeniden sorgular. Seçilen ürün 'Yalnız X' gibi işlenir: o kaynağın verisi ekrandaki parçaya birikir."""
        if self.busy:
            return
        keys = candidates.available_keys(self.api)
        if not keys:
            messagebox.showwarning("Ayar eksik", "Liste görünümü için Ayarlar'dan en az bir distribütör bilgisini gir.")
            return
        start = getattr(self, "_list_key", None)
        start = start if start in keys else ("digikey" if "digikey" in keys else keys[0])
        self._list_states = None                                  # önbellek yok: Liste görünümü her açılışta distribütörü yeniden sorgular (CLI ile aynı)
        model = candidates.CandidateModel(self.api, start, "", False, states=self._list_states_get())
        q = self.q_var.get().strip()
        if q and not model.state.loaded:
            model.state.query = q
        self._list_key = model.key
        self.busy = True
        self.search_btn.state(["disabled"])
        self._spin(True)
        self._t0 = time.time()

        def work():
            try:
                self._ask_files, self._files_choice, self._refresh_lcsc, self._mismatch_choice = True, None, False, None   # seçimden sonra EasyEDA sorusu (kutu işaretli değilse)
                pick = self.run_on_main(self._product_window, model, "Liste görünümü")
                if pick is None:
                    raise SearchCancelled()
                self._finish_individual(pick)
            except SearchCancelled:
                self.root.after(0, self._cancelled)
            except Exception as e:  # noqa
                msg = str(e) if isinstance(e, ApiError) else f"{type(e).__name__}: {e}"
                self.root.after(0, self._fail, msg)
        threading.Thread(target=work, daemon=True).start()

    def _finish_individual(self, pick):
        """Pencerede seçilen ürün (Pick) 'Yalnız X' gibi işlenir: seçilen ürün o kaynağın birincil sonucu olur, LCSC yalnız kullanıcı
        EasyEDA dosyalarını istediyse sorgulanır, sonuç ekrandaki parçaya birikir. Kaynak, satırın bulunduğu listeden gelir."""
        only = {candidates.SHORT[pick.key]}
        if pick.key == "digikey":
            self._finish_pick(pick.product, only)
            return
        info = candidate_info(candidates.LABELS[pick.key], pick.product)
        q = pick.ref or info["mpn"]                          # sipariş numarası seçilen ürünü doğrudan çözer
        res = service.run_search(self.api, self.cfg, q, "Otomatik", lambda t, o: self.run_on_main(self.choose_dialog, t, o),
                                 lambda s: self.root.after(0, self.set_status, s), only=only, abort_on_cancel=True,
                                 with_lcsc=self._lcsc_gate)
        if self._files_choice is not None:
            res["_files"] = self._files_choice
        self.root.after(0, self._apply, self._merge_individual(res, only))

    def _wants_list(self, query, mode):
        """Liste penceresi açılsın mı? Numara biçimindeki girişler doğrudan aranır."""
        if not self.api.dk_ok():
            return False
        if mode == "Yalnız Digi-Key":
            return True
        if mode != "Otomatik":
            return False
        if primary_dist(self.api, dist_order(self.cfg)) != "Digikey":
            return False            # öncelik 1 başka distribütör: arama ondan başlar (aşağıda search_part)
        nq = norm(query)
        return not (re.match(r"^C\d{2,}$", nq) or nq.endswith("-ND")
                    or MOUSER_NO_RE.match(query.strip()) or FARNELL_NO_RE.match(nq))

    def _merge_individual(self, res, only):
        """Bireysel aramalar ekrandaki parçaya birikir (browser.merge_results); farklı numarada kullanıcıya sorulur."""
        def ask(old, new):
            choice = getattr(self, "_mismatch_choice", None)
            if choice:                                     # aynı soru LCSC kapısında zaten soruldu: ikinci uyarı yok
                return choice != "new"
            q = (f"Ekrandaki parça: {old}\nBu aramanın parçası: {new}\n\n"
                 "Üretici numaraları farklı. Bu sonuç ekrandakine eklensin mi? (Hayır: ekran bu parçayla değişir.)")
            return self.run_on_main(messagebox.askyesno, "Üretici numaraları farklı", q)
        return merge_results(getattr(self, "_last_res", None), res, only, ask, getattr(self, "_refresh_lcsc", False))

    def _worker(self, query, mode):
        self._t0 = time.time()
        only = {ONLY_MODES[mode]} if mode in ONLY_MODES else None        # bireysel arama: o distribütör + LCSC
        self._ask_files, self._files_choice, self._refresh_lcsc, self._mismatch_choice = bool(only), None, False, None   # bireysel aramada seçimden sonra EasyEDA sorusu
        try:
            skip_dk = False
            if self._wants_list(query, mode):
                self.root.after(0, self.set_status, "Digi-Key liste araması...")
                prods, total, dk_sorted, exact = dk_list_with_exact(self.api, query)
                if not prods:
                    if mode != "Otomatik":
                        raise ApiError(f"Digi-Key'de stokta '{query}' için sonuç yok.")
                    skip_dk = True              # Otomatik: Digi-Key'de yok, öncelikteki sıradaki distribütörden devam
                else:
                    # Girdi artık metin araması: sonuç kesin tek olsa bile seçim penceresi HER ZAMAN gösterilir
                    p = self.run_on_main(self.list_dialog, query, prods, total, dk_sorted)
                    if p is None:
                        raise SearchCancelled()
                    self._finish_pick(p, only)
                    return
            res = service.run_search(                      # terminal/MCP ile aynı çağrı noktası (parametre kuralları tek yerde)
                self.api, self.cfg, query, "Otomatik" if only else mode,
                lambda t, o: self.run_on_main(self.choose_dialog, t, o),
                lambda s: self.root.after(0, self.set_status, s), only=only,
                skip_dist=("Digikey",) if skip_dk else (), abort_on_cancel=True, always_ask=True,
                with_lcsc=self._lcsc_gate)          # "Hayır" denince LCSC'ye hiç bakılmaz; aynı ürün tekrar sorgulanmaz
            if self._files_choice is not None:
                res["_files"] = self._files_choice
            self.root.after(0, self._apply, self._merge_individual(res, only))
        except SearchCancelled:
            self.root.after(0, self._cancelled)
        except Exception as e:  # noqa
            msg = str(e) if isinstance(e, ApiError) else f"{type(e).__name__}: {e}"
            if requests and isinstance(e, requests.RequestException):
                msg = "Bağlantı hatası: " + str(e)
            self.root.after(0, self._fail, msg)

    def _cancelled(self):
        self.busy = False
        self._spin(False)
        self.search_btn.state(["!disabled"])
        self.set_status("Seçim iptal edildi.")

    def _apply(self, res):
        self.busy = False
        self._spin(False)
        self.search_btn.state(["!disabled"])
        self.nav_hide()            # yeni tek arama: BOM gezinmesi kapanır
        existing = self._show_result(res)
        found = [x for x, k in (("Mouser", "mouser"), ("Digi-Key", "dk"),
                                ("Farnell", "farnell"), ("LCSC", "lcsc"), ("TME", "tme"))
                 if res.get(k)]
        msg = f"Bulundu: {', '.join(found)}.  ({time.time() - getattr(self, '_t0', time.time()):.1f} sn)"
        if existing:
            msg += "  UYARI: kütüphanede zaten var!"
            messagebox.showwarning("Parça zaten var",
                                   "Bu parça kütüphanende zaten kayıtlı:\n" + "\n".join(existing))
        self.set_status(msg)

    def _show_result(self, res):
        """Arama sonucunu ekrandaki kutulara ve bilgi paneline yazar.
        Kütüphanede aynı parça varsa sembol adlarını döndürür (uyarı penceresi açmaz)."""
        order = dist_order(self.cfg)
        name, values, tkey = build_values(res, order, name_source(self.cfg))
        self._last_res = res                     # V7.11: kayıtta Digi-Key gövde ölçüleri için
        self.clear()
        self.refresh_templates()
        self.set_template(tkey)
        self.name_var.set(name)
        self.show_lifecycle(part_lifecycle(res))

        # Footprint: .pretty klasöründen eşleştir; tek kesin eşleşme varsa doldur
        fps = self.fp_list()
        ranked, sure = match_footprints(res, tkey, fps)
        if sure:
            values["Footprint"] = self.fp_values([sure])[0]
        self.combos["Footprint"]["values"] = self.fp_values(ranked + [f for f in fps if f not in ranked])

        self._mfr = {f: v for f, v in values.items() if is_mfr_field(f)}     # yuvaların üretici adları: ekranda alan yok, kayıtta eklenir
        for f, val in values.items():
            if f in self.vars:
                self.vars[f].set(val)
        dk_field = DIST_SLOTS[order.index("Digikey")][1]
        if dk_field in self.combos:
            self.combos[dk_field]["values"] = dk_variation_numbers(res["dk"]) if res.get("dk") else []

        notes = [footprint_note(self.eff.get("pretty_dir"), sure, ranked)]
        try:
            existing = find_existing(self.lib_var.get().strip(),
                                     [values[f] for f in PART_NUMBER_FIELDS])
        except Exception:
            existing = []
        if existing:
            notes.append("DİKKAT: Bu parça kütüphanende zaten var: " + "; ".join(existing))
        self.set_info(info_text(dict(res, notes=notes + list(res.get("notes") or [])), (self.cfg.get("currency") or "").strip()))
        # Resim: BOM taraması sürerken indirilmez (gezinirken yüklenir)
        cands = image_candidates(res, dist_order(self.cfg))
        self.set_part_image(cands[0] if cands else ("", "", ""), load=not self.bom_stop, alts=cands[1:])
        return existing

    # --- BOM sonuçları: ekran durumu, kilitleme, gezinme ---
    def _snapshot(self):
        return {"name": self.name_var.get(), "life": self._life,
                "values": {f: self.vars[f].get() for f in FIELD_NAMES},
                "tpl_key": self.tpl_key, "custom_gfx": self.custom_gfx,
                "tpl_label": self.tpl_var.get(),
                "combo_values": {f: list(w["values"] or []) for f, w in self.combos.items()},
                "info": self.info.get("1.0", "end-1c"),
                "img": self._img_urls}

    def _restore(self, snap):
        self.refresh_templates()
        self.set_template(snap["tpl_key"])
        self.custom_gfx = snap["custom_gfx"]
        self.tpl_var.set(snap["tpl_label"])
        self.name_var.set(snap["name"])
        self.show_lifecycle(snap.get("life"))
        for f, v in snap["values"].items():
            self.vars[f].set(v)
        for f, vals in snap["combo_values"].items():
            self.combos[f]["values"] = vals
        self.set_info(snap["info"])
        self.set_part_image(snap.get("img") or ("", "", ""), load=not self.bom_stop)

    def set_locked(self, locked):
        for w in self.lockables:
            try:
                w.state(["disabled"] if locked else ["!disabled"])
            except tk.TclError:
                pass
        self.search_btn.state(["disabled"] if locked else ["!disabled"])

    def nav_hide(self):
        self.bom_items, self.bom_idx = [], -1
        self.nav.pack_forget()

    def nav_update(self):
        if not self.bom_items:
            self.nav.pack_forget()
            return
        it = self.bom_items[self.bom_idx]
        self.nav_var.set(tr(f"BOM parçası {self.bom_idx + 1}/{len(self.bom_items)}  —  Excel satırı {it['row']}: {it['q']}"))
        if not self.nav.winfo_ismapped():
            self.nav.pack(side="top", fill="x", after=self._top)

    def nav_go(self, step):
        if not self.bom_items or self.busy:
            return
        # o anki düzenlemeleri sakla
        self.bom_items[self.bom_idx]["snap"] = self._snapshot()
        self.bom_idx = (self.bom_idx + step) % len(self.bom_items)
        it = self.bom_items[self.bom_idx]
        self._restore(it["snap"])
        self.nav_update()
        stok = ", ".join(f"{n.split()[0]} {it['vals'][k]}" for k, n in zip(BOM_KEYS, BOM_HEADERS))
        self.set_status(f"BOM parça {self.bom_idx + 1}/{len(self.bom_items)}: {it['q']} → {stok}")

    def _bom_show(self, i, n, row, q, vals, res):
        """Tarama sırasında: her parça bulunduğunda ekranı günceller (kutular kilitli)."""
        if not res or not any(res.get(k) for k in ("dk", "mouser", "farnell", "lcsc", "tme")):
            return
        try:
            self._show_result(res)
        except Exception:
            log_error(traceback.format_exc())
            return
        self.bom_items.append({"row": row, "q": q, "vals": vals, "snap": self._snapshot()})
        self.bom_idx = len(self.bom_items) - 1

    def _fail(self, msg):
        self.busy = False
        self._spin(False)
        self.search_btn.state(["!disabled"])
        self.set_status("Hata.")
        self.info.configure(state="normal")
        self.info.insert("1.0", tr("NOTLAR") + "\n" + "-" * 40 + "\n" + tr(msg) + "\n\n")     # pencere kapanınca da görünsün
        self.info.see("1.0")
        self.info.configure(state="disabled")
        messagebox.showerror("Arama hatası", msg)

    # --- BOM stok taraması ---
    def pick_bom(self):
        path = filedialog.askopenfilename(
            title="BOM dosyası",
            filetypes=[("Excel / CSV", "*.xlsx *.xlsm *.csv"), ("Tümü", "*.*")])
        if path:
            self.bom_var.set(path)

    def bom_toggle(self):
        if self.bom_stop:   # tarama sürüyor: durdur
            self.bom_stop.set()
            self.set_status("BOM: durduruluyor (sürmekte olan satır bitince)...")
            return
        if self.busy:
            return
        path = self.bom_var.get().strip()
        mcol, dcol = self.bom_mpn_var.get().strip().upper(), self.bom_dk_var.get().strip().upper()
        if not path or not os.path.exists(path):
            messagebox.showwarning("BOM", "Önce BOM dosyasını seç.")
            return
        if not (mcol or dcol):
            messagebox.showwarning("BOM", "Üretici no veya Digi-Key no sütunundan en az birini gir "
                                          "(ör. A, J). Diğeri boş kalabilir.")
            return
        try:
            mc = col_index(mcol) if mcol else None
            dc = col_index(dcol) if dcol else None
        except ValueError as e:
            messagebox.showwarning("BOM", str(e))
            return
        if mc and mc == dc:
            messagebox.showwarning("BOM", "Üretici no ve Digi-Key no sütunu aynı olamaz.")
            return
        if not candidates.available_keys(self.api):
            messagebox.showwarning("Ayar eksik", "Önce Ayarlar'dan API bilgilerini gir.")
            return
        if path.lower().endswith((".xlsx", ".xlsm")) and ensure_package("openpyxl") is None:
            return
        self.cfg.update({"bom_path": path, "bom_mpn_col": mcol, "bom_dk_col": dcol})
        save_config(self.cfg)
        try:
            tbl = BomTable(path)
        except Exception as e:
            messagebox.showerror("BOM okunamadı", str(e))
            return

        # 1. satır başlık mı? Tahmin et, kullanıcıya onaylat
        firsts = [(c, cell_text(tbl.get(1, n))) for c, n in ((mcol, mc), (dcol, dc)) if n]
        shown = ", ".join(f"{c}: '{v or '(boş)'}'" for c, v in firsts)
        guess = any(v and not looks_like_part(v) for _c, v in firsts)
        ans = messagebox.askyesnocancel(
            "Başlık satırı",
            f"1. satır → {shown}\n\n"
            f"Bu satır başlık mı?  (Tahminim: {'evet' if guess else 'hayır'})\n\n"
            "Evet: 1. satır atlanır, yeni sütunların adları buraya yazılır.\n"
            "Hayır: 1. satırdan itibaren taranır, sütun adı yazılmaz.",
            default="yes" if guess else "no")
        if ans is None:
            return
        rows = bom_part_rows(tbl, mc, dc, ans)
        if not rows:
            messagebox.showinfo("BOM", "Seçilen sütunlarda dolu hücre bulunamadı.")
            return
        per_row = max(Api.MOUSER_GAP if self.api.mouser_ok() else 0,
                      Api.DK_GAP * 2 if self.api.dk_ok() else 0,
                      Api.LCSC_GAP if self.api.lcsc_ok() else 0)
        mins = max(1, round(len(rows) * per_row / 60))
        fill = []
        if mc and dc:
            fill.append("Boş üretici no ve Digi-Key no hücreleri doldurulur (dolu hücrelere dokunulmaz).")
        msg = (f"{len(rows)} satır taranacak (iki hücresi de boş olan satırlar atlanır).\n"
               f"Tahmini süre: en az ~{mins} dk (Mouser sınırı: dakikada 30 sorgu).\n"
               "Günlük sınır: Mouser ve Digi-Key ~1000, Farnell planına göre, LCSC belgelenmemiş.\n\n"
               "Sonuçlar en sağdaki ilk boş sütunlara yazılır:\n  "
               + " | ".join(n for _k, n in BOM_OUT) + "\n"
               + "".join(f + "\n" for f in fill)
               + "Digi-Key no: Digi-Reel öncelikli; Farnell no: kesik bant öncelikli.\n"
               "Önce .bak yedeği alınır. Dosya Excel'de açıksa kapat.\n"
               "Tarama sırasında ekran her parçayla güncellenir, kutular kilitli kalır; "
               "bitince Önceki/Sonraki ile gezebilirsin.")
        if tbl.kind == "xlsx":
            msg += ("\n\nNot: Excel dosyasındaki resim ve grafikler kaydederken kaybolabilir "
                    "(.bak yedeğinde kalır).")
        if not messagebox.askyesno("BOM taraması", msg + "\n\nBaşlatılsın mı?"):
            return
        del tbl

        self.busy = True
        self.nav_hide()
        self.set_locked(True)
        self.bom_btn.configure(text="Durdur")
        self.bom_stop = threading.Event()
        threading.Thread(target=self._bom_worker, args=(path, mcol, dcol, ans, self.bom_stop),
                         daemon=True).start()

    def _bom_worker(self, path, mcol, dcol, header, stop):
        t0 = time.time()

        def progress(i, n, q, result):
            left = (time.time() - t0) / max(i - 1, 1) * (n - i + 1) / 60 if i > 1 else 0
            txt = f"BOM {i}/{n}: {q}" + (f" → {result}" if result else " ...")
            if i > 1:
                txt += f"   (kalan ~{left:.0f} dk)"
            self.root.after(0, self.set_status, txt)
        try:
            st = scan_bom(self.api, path, mcol, dcol, header, progress, stop,
                          on_result=lambda *a: self.root.after(0, self._bom_show, *a))
            self.root.after(0, self._bom_done, path, st, None, time.time() - t0)
        except Exception as e:  # noqa
            log_error(traceback.format_exc())
            self.root.after(0, self._bom_done, path, None, str(e), time.time() - t0)

    def _bom_done(self, path, st, err, secs):
        self.busy = False
        self.bom_stop = None
        self.set_locked(False)
        self.bom_btn.configure(text="Stok tara")
        if self.bom_items:            # ilk bulunan parçadan gezinmeye başla
            self.bom_items[self.bom_idx]["snap"] = self._snapshot()
            self.bom_idx = 0
            self._restore(self.bom_items[0]["snap"])
            self.nav_update()
        if err:
            self.set_status("BOM: hata.")
            messagebox.showerror("BOM taraması", err)
            return
        letter = lambda n: (letter((n - 1) // 26) if n > 26 else "") + chr(65 + (n - 1) % 26)
        lines = [f"Taranan: {st['tarandı']} / {st['toplam']}  ({secs / 60:.1f} dk)",
                 f"Tüm distribütörlerde stokta: {st['hepsinde_stokta']}",
                 f"Doldurulan boş hücre (üretici no / Digi-Key no): {st['dolduruldu']}",
                 f"Üretici no uyuşmazlığı (Not sütununa bak): {st['uyuşmazlık']}",
                 f"Hata: {st['hata']}",
                 "Sütunlar: " + ", ".join(f"{letter(st['sütunlar'][k])} = {n}" for k, n in BOM_OUT),
                 f"Ekranda gezilebilecek parça: {len(self.bom_items)} (Önceki / Sonraki)",
                 f"Dosya: {path}  (yedek: .bak)"]
        if st["durdu"]:
            lines.insert(0, f"Yarıda kaldı: {st['durdu']}")
        if st["hatalar"]:
            lines += ["", "İlk hatalar:"] + st["hatalar"][:5]
        self.set_status(f"BOM bitti: {st['tarandı']}/{st['toplam']} satır.")
        messagebox.showinfo("BOM taraması", "\n".join(lines))

    # --- çizim şablonu ---
    def refresh_templates(self):
        self.tpl_list = list_templates()
        self.tpl_combo["values"] = [label for _, label in self.tpl_list]

    def set_template(self, key):
        self.custom_gfx = None
        self.tpl_key = key
        label = next((lb for k, lb in self.tpl_list if k == key), key)
        self.tpl_var.set(label)

    def current_gfx(self):
        if self.custom_gfx:
            return self.custom_gfx
        try:
            return load_template_gfx(self.tpl_key)
        except FileNotFoundError:
            ensure_templates()   # silinmişse varsayılanı yeniden yaz
            self.refresh_templates()
            return load_template_gfx(self.tpl_key)

    def open_template_dir(self):
        ensure_templates()
        open_folder(TEMPLATE_DIR)

    def _update_lib_info(self):
        for key, v in self.lib_info.items():
            v.set(self.eff.get(key) or tr("(Ayarlar'dan seçilmemiş)"))
        lib = self.eff.get("library") or ""
        self.lib_var.set(lib)
        try:
            self.save_btn.state(["!disabled"] if lib else ["disabled"])
            self.model_btn.state(["!disabled"] if lib else ["disabled"])
        except tk.TclError:
            pass

    # --- Kaydetme günlüğü ("terminal" paneli) ---
    def log_open(self, title="İşlem kaydı"):
        self._log_on, self._log_has_err, self._log_last = True, False, None
        while not self._log_q.empty():
            try:
                self._log_q.get_nowait()
            except queue.Empty:
                break
        self.log_title.set(tr(title))
        self.log_text.configure(state="normal")
        self.log_text.delete("1.0", "end")
        self.log_text.configure(state="disabled")
        self._log_h0 = self.root.winfo_height()
        self.model_frame.grid_remove()
        self.log_frame.grid()
        self._fit_for_log()
        self.root.update_idletasks()

    def log_close(self):
        self._log_on = False
        try:
            self.log_frame.grid_remove()
            self.model_frame.grid()
            self.model_status_soon()
            self._restore_after_log()
        except tk.TclError:
            pass

    def model_status_soon(self):
        """Ad ya da Footprint değişince (yazarken art arda tetiklenmesin diye 0,4 sn sonra) model durumunu yeniler."""
        if self._model_job:
            try:
                self.root.after_cancel(self._model_job)
            except (tk.TclError, ValueError):
                pass
        self._model_job = self.root.after(400, self.model_status_refresh)

    def model_status_refresh(self):
        self._model_job = None
        name = sanitize_name(self.name_var.get())
        lines = model_status_lines(self.eff, name, self.vars["Footprint"].get().strip(),
                                   (getattr(self, "_staged", None) or {}).get("ee"))
        for key, (tag, label, text) in zip(("drawing", "footprint", "model", "image"), lines):
            self._model_texts[key] = tr(label) + ": " + tr(text)
            draw_status_icon(self._model_icons[key], tag)

    def _model_hint_show(self, key, event):
        """İkonun üstüne gelince imlecin altında küçük bilgi balonu (pencere genişliğinden bağımsız, kesilmez)."""
        self._model_hint_hide()
        text = self._model_texts.get(key, "")
        if not text:
            return
        tip = tk.Toplevel(self.root)
        tip.wm_overrideredirect(True)
        tip.wm_geometry(f"+{event.x_root + 12}+{event.y_root + 18}")
        tk.Label(tip, text=text, bg="#ffffe1", fg="#202020", relief="solid", borderwidth=1, padx=6, pady=3,
                 justify="left", wraplength=480).pack()
        self._model_tip = tip

    def _model_hint_hide(self):
        tip, self._model_tip = getattr(self, "_model_tip", None), None
        if tip is not None:
            try:
                tip.destroy()
            except tk.TclError:
                pass

    def _fit_for_log(self):
        """Günlük paneli (formun altındaki boşlukta) sığsın diye gerekirse pencereyi yalnızca aşağı doğru büyütür."""
        try:
            self.root.update_idletasks()
            self._log_grown = 0
            if self.root.state() == "zoomed":
                return
            need = self.left.winfo_reqheight() - self.pw.winfo_height()       # boşluğa sığmıyorsa pencere aşağı büyür
            if need > 0:
                h = min(self.root.winfo_height() + need + 4, self.root.winfo_screenheight() - 80)
                self._log_grown = h - self.root.winfo_height()
                self.root.geometry(f"{self.root.winfo_width()}x{h}")
        except tk.TclError:
            pass

    def _restore_after_log(self):
        """Panel kapanınca, yalnız bizim büyüttüğümüz kadar (kullanıcı yeniden boyutlamadıysa) pencereyi eski yüksekliğine getirir."""
        grown = getattr(self, "_log_grown", 0)
        if grown > 0 and getattr(self, "_log_h0", 0) and self.root.winfo_height() == self._log_h0 + grown:
            self.root.geometry(f"{self.root.winfo_width()}x{self._log_h0}")
        self._log_grown = 0

    def log_write(self, text, tag=None):
        """Her iş parçacığından çağrılabilir. Panel açık değilse yok sayılır."""
        if not self._log_on:
            return
        for line in str(text).splitlines():
            if line.strip():
                self._log_q.put((line.rstrip(), tag))
        if threading.current_thread() is threading.main_thread():
            self._log_drain()

    def _log_drain(self):
        """Kuyruktaki satırları panele yazar (yalnızca ana iş parçacığında)."""
        try:
            while True:
                line, tag = self._log_q.get_nowait()
                if line == self._log_last:
                    continue
                self._log_last = line
                if tag == "err":
                    self._log_has_err = True
                self.log_text.configure(state="normal")
                self.log_text.insert("end", "> " + tr(line) + "\n", tag or "")
                self.log_text.see("end")
                self.log_text.configure(state="disabled")
        except queue.Empty:
            pass
        except tk.TclError:
            pass

    def _easyeda(self, lcsc):
        """EasyEDA'dan indirir (geçici klasör). Dönüş: (sonuç sözlüğü, tmpdir) veya (None, None)."""
        self.log_write("JLC2KiCadLib paketi kontrol ediliyor ...", "step")
        if ensure_package("JLC2KiCadLib", "JLC2KiCadLib",
                          "\n(LCSC numarasıyla sembol, footprint ve 3D model indirmek için.)") is None:
            self.log_write("JLC2KiCadLib yok; EasyEDA indirmesi atlandı.", "err")
            return None, None
        import tempfile
        tmp = tempfile.mkdtemp(prefix="easyeda_")
        self.set_status(f"EasyEDA'dan indiriliyor: {lcsc} ...")
        self.log_write(f"EasyEDA'dan indiriliyor: {lcsc} (sembol, footprint, 3D model)", "step")
        self.root.config(cursor="watch")
        box = {}

        def work():
            try:
                box["r"] = easyeda_fetch(lcsc, tmp, self.log_write)
            except BaseException as ex:  # noqa  (SystemExit dahil: iş parçacığı sessizce ölmesin)
                box["e"] = ex
                box["tb"] = traceback.format_exc()
        th = threading.Thread(target=work, daemon=True)
        th.start()
        try:
            if not wait_responsive(lambda: (self._log_drain(), not th.is_alive())[1], timeout=90):
                raise TimeoutError("90 sn içinde cevap gelmedi")
            self._log_drain()
            if "e" in box:
                log_error("EasyEDA:\n" + box.get("tb", ""))
                ex = box["e"]
                raise ex if isinstance(ex, Exception) else RuntimeError(f"indirme kütüphanesi çıktı ({ex!r})")
            r = box["r"]
        except Exception as e:  # noqa
            shutil.rmtree(tmp, ignore_errors=True)
            self.log_write(f"HATA: {e}", "err")
            self.log_write("Yedek şablonla devam ediliyor.", "step")
            messagebox.showwarning("EasyEDA", f"EasyEDA'dan alınamadı ({lcsc}):\n{e}\n\n"
                                              "Yedek şablonla devam ediliyor.")
            return None, None
        finally:
            self.root.config(cursor="")
        self.log_write("İndirme tamamlandı:", "ok")
        self.log_write("  Sembol    : " + ("indirildi" if r["sym"] else "EasyEDA'da yok"))
        self.log_write("  Footprint : " + (r["fp_name"] if r["fp"] else "EasyEDA'da yok"))
        self.log_write("  3D model  : " + (os.path.basename(r["model"]) if r["model"] else "EasyEDA'da yok"))
        try:
            r["gfx"] = easyeda_gfx(r["sym"], lcsc) if r["sym"] else None
            if r["gfx"]:
                self.log_write("Sembol çizimi okundu.")
        except Exception:  # noqa
            log_error("EasyEDA sembolü okunamadı:\n" + traceback.format_exc())
            self.log_write("Sembol çizimi okunamadı; yedek şablon kullanılacak.", "err")
            r["gfx"] = None
        return r, tmp

    def conflict_dialog(self, rows):
        """rows: [{"key","label","new","old","options":[...], "default"}]. Dönüş: {key: seçim} / None."""
        d = tk.Toplevel(self.root)
        d.withdraw()
        d.title(tr("Kütüphanede çakışma var"))
        d.transient(self.root)
        frm = ttk.Frame(d, padding=12)
        frm.pack(fill="both", expand=True)
        ttk.Label(frm, text=tr("Kaydetmeden önce üç yer kontrol edildi. Her satır için ne yapılacağını seç:")
                  ).grid(row=0, column=0, columnspan=4, sticky="w", pady=(0, 8))
        for j, h in enumerate(("Parça", "Eklenecek", "Kütüphanede olan", "Ne yapılsın?")):
            ttk.Label(frm, text=tr(h), font=("TkDefaultFont", 9, "bold")).grid(row=1, column=j, sticky="w", padx=4)
        vars_ = {}
        for i, r in enumerate(rows, start=2):
            ttk.Label(frm, text=tr(r["label"])).grid(row=i, column=0, sticky="nw", padx=4, pady=4)
            ttk.Label(frm, text=r["new"], wraplength=260).grid(row=i, column=1, sticky="nw", padx=4, pady=4)
            ttk.Label(frm, text=tr(r["old"]), wraplength=300, foreground="#8a4b00"
                      ).grid(row=i, column=2, sticky="nw", padx=4, pady=4)
            labels = [tr(o) for o in r["options"]]
            v = tk.StringVar(value=tr(r["default"]))
            ttk.Combobox(frm, textvariable=v, values=labels, state="readonly", width=34
                         ).grid(row=i, column=3, sticky="nw", padx=4, pady=4)
            vars_[r["key"]] = (v, dict(zip(labels, r["options"])))
        ttk.Label(frm, foreground="#555555", justify="left", text=tr(
            "Mevcut olanı kullan: dosyaya dokunulmaz.  Üzerine yaz: eskisi .bak olarak yedeklenir.\n"
            "Yeni adla ekle: sembolde sona üretici no, footprint ve 3D'de LCSC no eklenir.  "
            "Atla: eklenmez.")).grid(row=len(rows) + 2, column=0, columnspan=4, sticky="w", pady=(8, 0))
        res = {"v": None}

        def ok():
            res["v"] = {k: m[v.get()] for k, (v, m) in vars_.items()}
            d.destroy()
        bf = ttk.Frame(frm)
        bf.grid(row=len(rows) + 3, column=0, columnspan=4, sticky="e", pady=(10, 0))
        ttk.Button(bf, text=tr("İptal"), command=d.destroy).pack(side="right")
        ttk.Button(bf, text=tr("Kaydet"), command=ok).pack(side="right", padx=4)
        d.bind("<Escape>", lambda e: d.destroy())
        center_on(d, self.root)
        d.deiconify()
        d.grab_set()
        self.root.wait_window(d)
        return res["v"]

    def fp_match_dialog(self, new_name, new_text, cands, dl_dims=None):
        """İndirilen footprint ile kütüphanede pad düzeni ve gövdesi uyanları yan yana gösterir.
        Dönüş: ("lib", ad), ("copy", ad) ya da None (indirileni kullan)."""
        d = tk.Toplevel(self.root)
        d.withdraw()
        d.title(tr("Kütüphanede uygun footprint var"))
        d.transient(self.root)
        frm = ttk.Frame(d, padding=10)
        frm.pack(fill="both", expand=True)
        row = ttk.Frame(frm)
        row.pack()
        W, H = 300, 270
        left, right, lst_f = ttk.Frame(row), ttk.Frame(row), ttk.Frame(row)
        left.grid(row=0, column=0, padx=(0, 8), sticky="n")
        right.grid(row=0, column=1, sticky="n")
        lst_f.grid(row=0, column=2, padx=(8, 0), sticky="ns")
        ttk.Label(left, text=tr("İndirilen") + f": {new_name}", font=("TkDefaultFont", 9, "bold")).pack(anchor="w")
        cv1 = tk.Canvas(left, width=W, height=H, background="white", highlightthickness=1,
                        highlightbackground="#bbbbbb")
        cv1.pack()
        i1 = ttk.Label(left, justify="left")
        i1.pack(anchor="w")
        t2 = ttk.Label(right, font=("TkDefaultFont", 9, "bold"))
        t2.pack(anchor="w")
        cv2 = tk.Canvas(right, width=W, height=H, background="white", highlightthickness=1,
                        highlightbackground="#bbbbbb")
        cv2.pack()
        i2 = ttk.Label(right, justify="left")
        i2.pack(anchor="w")
        lb = tk.Listbox(lst_f, width=34, height=14, exportselection=False)
        lb.pack(fill="y", expand=True)
        for nm, _, res in cands:
            lb.insert("end", nm + ("" if res["body"] else "  (3D ?)"))
        ref, ref_is_max = getattr(self, "body_ref", (None, False))

        def extent(g):
            pb = _bbox([q for p in g["pads"] for q in p]) or (0, 0, 0, 0)
            cx, cy = (pb[0] + pb[2]) / 2, (pb[1] + pb[3]) / 2
            b = _bunion(pb, _bbox(g["crt"]), _bbox(g["body"]), _bbox(g["silk"])) or pb
            return cx, cy, max(abs(b[0] - cx), abs(b[2] - cx), abs(b[1] - cy), abs(b[3] - cy), 0.5)

        def draw(cv, g, E):
            cv.delete("all")
            r = {"geo": g, "props": {}, "old": _bbox(g["crt"]), "pads_bb": _bbox([q for p in g["pads"] for q in p]),
                 "body_bb": _bbox(g["body"]), "model_bb": None, "model_ok": False}
            cx, cy, _ = extent(g)
            P = draw_courtyard(cv, r, W, H, fit=(cx - E, cy - E, cx + E, cy + E))
            if P:
                for pn in g["pad_nodes"]:
                    at = next((x for x in pn if is_node(x, "at") and len(x) > 2), None)
                    if at and str(pn[1]):
                        cv.create_text(*P((float(at[1]), float(at[2]))), text=str(pn[1]), fill="#1a3d8f",
                                       font=("TkDefaultFont", 8, "bold"))
        g1 = fp_geometry(new_text)
        line1 = f"3D: {dims_text(dl_dims)}"
        if ref and ref_is_max:
            size = (f"Ø{ref[0]:.1f}" if ref[0] == ref[1] else f"{ref[0]:.1f} × {ref[1]:.1f}") if ref[0] else "?"
            line1 += "\n" + tr("Digi-Key: {}, en çok {} mm").format(size, f"{ref[2]:.1f}")
        i1.configure(text=line1)
        warn = ttk.Label(frm, foreground="#b00020", justify="left")
        warn.pack(anchor="w", pady=(6, 0))
        res_v = {"v": None}

        def show(*_):
            sel = lb.curselection()
            if not sel:
                return
            nm, text, res = cands[sel[0]]
            g2 = fp_geometry(text)
            E = max(extent(g1)[2], extent(g2)[2])
            draw(cv1, g1, E)
            draw(cv2, g2, E)
            t2.configure(text=tr("Kütüphanende") + f": {nm}")
            i2.configure(text=f"3D: {dims_text(res.get('dims'))}")
            w = []
            if res["kind"] == "benzer":
                w.append(tr("Pad ölçüsü %{} farklı.").format(res["size"]))
            if res["rot"]:
                w.append(tr("{}° dönük (dizgi açısı farkı).").format(res["rot"]))
            if res["drill"]:
                w.append(tr("Delik çapı {} mm farklı.").format(res["drill"]))
            if res["body"] is None:
                w.append(tr("3D ölçüsü karşılaştırılamadı."))
            warn.configure(text="  ".join(w))
            if res["body"] is None and dl_dims:
                b_copy.pack(side="right", padx=4)
            else:
                b_copy.pack_forget()

        def pick(mode):
            sel = lb.curselection()
            if sel:
                res_v["v"] = (mode, cands[sel[0]][0])
            d.destroy()
        bf = ttk.Frame(frm)
        bf.pack(fill="x", pady=(10, 0))
        ttk.Button(bf, text=tr("İndirileni kullan"), command=d.destroy).pack(side="right")
        b_copy = ttk.Button(bf, text=tr("Kopyala, bu parçanın 3D'siyle"), command=lambda: pick("copy"))
        ttk.Button(bf, text=tr("Bunu kullan"), command=lambda: pick("lib")).pack(side="right", padx=4)
        lb.bind("<<ListboxSelect>>", show)
        lb.selection_set(0)
        show()
        d.bind("<Escape>", lambda e: d.destroy())
        center_on(d, self.root)
        d.deiconify()
        d.grab_set()
        self.root.wait_window(d)
        return res_v["v"]

    edits_drawing_later = True       # kayıtta çizim sorulmaz ve hesaplanmaz: footprint penceresinde (open_saved_footprints)

    def _footprint_times(self, pdir):
        out = {}
        for nm in list_footprints(pdir) if pdir and os.path.isdir(pdir) else []:
            try:
                out[nm] = os.path.getmtime(os.path.join(pdir, nm + ".kicad_mod"))
            except OSError:
                pass
        return out

    def open_saved_footprints(self, before, pdir):
        """Kayıtta yeni yazılan / değişen footprint'i, kütüphane denetimiyle AYNI pencerede açar."""
        names = [nm for nm, t in self._footprint_times(pdir).items() if before.get(nm) != t]
        if not names:
            return
        self._need_shapely()
        done, fail, _ = self._review_footprints(names, self._fp_paths(), pdir)
        if fail:
            messagebox.showwarning("Footprint courtyard ve montaj türü", "\n".join(fail))
        elif done:
            self.set_status(tr("{} footprint güncellendi (yedekler: .bak).").format(done))

    def save(self):
        forced = bool(getattr(self, "_model_forced", False))                 # 'Model indir' düğmesi: dosyalar kesin indirilir
        model_lcsc = getattr(self, "_model_lcsc", "") or ""
        self._model_forced, self._model_lcsc = False, ""                     # bir sonraki normal kayıt etkilenmesin
        name = sanitize_name(self.name_var.get())
        if not name:
            messagebox.showwarning("Eksik", "Sembol adı boş olamaz.")
            return
        if self._target["error"]:
            messagebox.showwarning("Yerel kütüphane kullanılamıyor",
                                   self._target["error"] + "\n\n" + tr("Hedef listesinden varsayılana dön ya da yereli yeniden seç."))
            return
        eff = self.eff
        path = (eff.get("library") or "").strip()
        if not path:
            messagebox.showwarning("Kütüphane seçilmemiş",
                                   "Sembol kütüphanesi seçilmemiş. Hedef yanındaki 'Değiştir...' ile seç; boşken kayıt yapılmaz.")
            return
        values = {f: self.vars[f].get().strip() for f in FIELD_NAMES}
        values.update(getattr(self, "_mfr", None) or {})
        pdir = (eff.get("pretty_dir") or "").strip()
        mdir = (eff.get("model_dir") or "").strip()
        report = _LogList(self.log_write)
        if getattr(self, "_saving", False):
            return              # indirme sürerken ikinci kez basıldı

        # 1) EasyEDA (LCSC numarası hangi distribütör yuvasında olursa olsun)
        lcsc, lcsc_slot = find_lcsc(values)
        if forced and not lcsc:
            lcsc = model_lcsc                                                # LCSC yuvasına girilmeyen kod yalnız indirme için kullanılır
        staged = getattr(self, "_staged", None)
        if staged and not lcsc:
            lcsc = staged["lcsc"]                                            # 'Model indir' LCSC yuvasına girmeden indirdiyse kod oradan
        if staged and staged["lcsc"] != lcsc:
            self._discard_staged()                                           # ekrandaki parça değişti: eski indirme geçersiz
            staged = None
        life = self._life
        if life and life["state"] == "obsolete" and not self._life_ok:
            if not messagebox.askyesno("Üretimden kalktı", f"{name}\n{lifecycle_text(life, tr)}\n\n" + tr("Yine de kütüphaneye eklensin mi?"),
                                       icon="warning", default="no"):
                self.set_status("Kaydetme iptal edildi.")
                return
            self._life_ok = True
        flow = SaveFlow(eff, self, getattr(self, "_last_res", None))
        if not flow._confirm_mpns(name, values, lcsc):
            self.set_status("Kaydetme iptal edildi.")
            return
        if not staged and not forced and self._already_saved_unchanged(name, values, lcsc):
            self.set_status(f"Bu parça kütüphanede zaten kayıtlı ve alanlar aynı; yapılacak bir şey yok: {name}")
            return
        ee, tmp = None, None
        want_ee = True
        skipped_files_note = False
        failed_why = ""
        chosen = (getattr(self, "_last_res", None) or {}).get("_files")       # seçimde verilen cevap: kayıtta tekrar sorulmaz
        if staged:
            want_ee = True                                             # 'Model indir' ile hafızada: indirme sorulmaz, yazılır
        elif forced:
            want_ee = True
        elif chosen is not None:
            want_ee = bool(chosen)
        elif not lcsc or not self.cfg.get("easyeda_enabled", True):
            want_ee = False                                            # LCSC numarası yok ya da ayar kapalı: dosya indirilmez
        elif self._files_already_present(name, values, lcsc):
            want_ee = False                                            # model az önce indirildi / dosyalar zaten kütüphanede: tekrar sorulmaz
            skipped_files_note = True
        elif lcsc in self._ee_failed:
            want_ee = False                                            # bu kod için indirme daha önce başarısız oldu: tekrar sorulmaz
            failed_why = self._ee_failed[lcsc]
        elif lcsc in self._ee_declined:
            want_ee = False                                            # bu kod için daha önce 'Hayır' denildi: tekrar sorulmaz
        elif not self._ee_probe(lcsc):
            want_ee = False                                            # EasyEDA'da bu parça için çizim yok: indirilsin mi diye sorulmaz
            failed_why = self._ee_failed.get(lcsc, "")
        else:
            ans = messagebox.askyesnocancel(
                "LCSC indirmesi",
                f"LCSC {lcsc} için sembol çizimi, footprint ve 3D model indirilsin mi?\n\n"
                "Evet: indirilir ve kütüphaneye yazılır.\n"
                "Hayır: yalnız metin alanları kaydedilir (çizim, footprint ve 3D'yi sonra kendin eklersin).\n"
                "İptal: kaydedilmez.\n\n"
                "(Sonra indirmek için 'Model indir' düğmesini kullanabilirsin.)", default="no")
            if ans is None:
                self.set_status("Kaydetme iptal edildi.")
                return
            want_ee = bool(ans)
            if not want_ee:
                self._ee_declined.add(lcsc)
        self._saving = True
        self.save_btn.state(["disabled"])
        res = None
        try:
            if not want_ee and skipped_files_note:
                pass                                                  # dosyalar zaten kütüphanede: ayrıca bir not gerekmez
            elif not want_ee and failed_why:
                report.append(f"Sembol çizimi, footprint ve 3D indirilemedi: {failed_why}; yalnız metin alanları yazıldı.")
            elif not want_ee:
                report.append("Sembol çizimi, footprint ve 3D indirilmedi (istenmedi); yalnız metin alanları yazıldı. "
                              "İndirmek için 'Model indir' düğmesini kullan.")
            elif staged:
                self.log_open("Kütüphaneye yazılıyor")
                ee, tmp = staged["ee"], staged["tmp"]                  # hafızadaki indirme; tmp kayıttan sonra silinir
            elif self.cfg.get("easyeda_enabled", True):
                if lcsc:
                    self.log_open("EasyEDA indirme ve kayıt")
                    self.log_write(f"LCSC numarası: {lcsc}  (alan: Distributor Number"
                                   f"{'' if lcsc_slot == 1 else ' ' + str(lcsc_slot)})", "step")
                    ee, tmp = self._easyeda(lcsc)
                    if not ee or not (ee.get("sym") or ee.get("fp") or ee.get("model")):
                        self._ee_failed[lcsc] = (ee or {}).get("reason") or "EasyEDA'dan alınamadı"
                        report.append(f"EasyEDA: sembol çizimi, footprint ve 3D alınamadı ({self._ee_failed[lcsc]})")
                else:
                    report.append("EasyEDA: LCSC numarası bulunamadı; sembol/footprint/3D indirilmedi.")
            before = self._footprint_times(pdir) if ee else {}
            res = flow.run(name, path, values, pdir, mdir, lcsc, ee, report)
            if res["status"] == "ok":
                if ee:
                    self._ee_done = getattr(self, "_ee_done", set()) | {lcsc}
                self._save_part_image(res["name"], mdir, report)
            self._after_save(res, path)
            if ee and ee.get("fp") and res["status"] == "ok":
                self.open_saved_footprints(before, pdir)
        finally:
            self._saving = False
            self._update_lib_info()
            if staged and not (res and res.get("status") == "ok"):
                pass                                                   # iptal/hata: hafızadaki indirme korunur, tekrar kaydedilebilir
            else:
                if tmp:
                    shutil.rmtree(tmp, ignore_errors=True)
                if staged:
                    self._staged = None
            if not self._log_has_err:       # hata varsa panel okunsun diye açık kalır (✕ ile kapanır)
                self.log_close()

    def _already_saved_unchanged(self, name, values, lcsc=""):
        """Aynı adlı sembol kütüphanede var ve ekrandaki alanların hepsi onunkiyle aynı mı? Evetse kaydetmenin anlamı yok: çakışma
        penceresi ya da başka soru açılmaz, durum çubuğunda söylenir. Yeni bir şey (çizim, footprint, 3D) eksikse kayda izin verilir."""
        try:
            cur = service.read_symbol(self.eff, name)["fields"]
        except Exception:  # noqa
            return False
        if any((cur.get(f) or "").strip() != (values.get(f) or "").strip() for f in FIELD_NAMES):
            return False
        if lcsc and (lcsc in self._ee_failed or lcsc in self._ee_declined):
            return True                                      # dosyalar alınamadı / istenmedi: alanlar aynıysa yeniden kaydetmenin anlamı yok
        try:
            f = ops.model_files(self.eff, name, values.get("Footprint", ""))
        except Exception:  # noqa
            return False
        return all(f[k]["exists"] for k in ("drawing", "footprint", "model"))

    def _files_already_present(self, name, values, lcsc):
        """Sembol çizimi, footprint ve 3D model bu parça için zaten kütüphanede mi (ya da bu LCSC kodu bu oturumda indirildi mi)?
        Evetse kaydederken 'indirilsin mi?' sorulmaz ve yeniden indirilmez."""
        if lcsc and lcsc in getattr(self, "_ee_done", set()):
            return True
        try:
            f = ops.model_files(self.eff, name, values.get("Footprint", ""))
        except Exception:  # noqa
            return False
        return all(f[k]["exists"] for k in ("drawing", "footprint", "model"))

    def _save_part_image(self, name, mdir, report):
        """Ekrandaki parça resmini (distribütör önceliğine göre seçilen) <model klasörü>/<sembol>.jpg olarak saklar (yerel kopya)."""
        big = self._img_urls[1]
        img = self._read_image(big) if big and not os.path.isfile(big) else None
        if img is None:                                     # resim yok / henüz inmedi / zaten yerel kopya: yalnız bilgi metni yazılır
            info = self.info.get("1.0", "end-1c").strip()
            if info and ops.save_part_info(mdir, name, info):
                report.append("Stok ve teknik bilgi kaydedildi.")
            return
        info = self.info.get("1.0", "end-1c").strip()
        if info and ops.save_part_info(mdir, name, info):
            report.append("Stok ve teknik bilgi kaydedildi.")
        p = ops.save_part_image(mdir, name, img)
        report.append(f"Parça resmi kaydedildi: {os.path.basename(p)}" if p else "Parça resmi kaydedilemedi (model klasörü yazılamıyor).")

    def _after_save(self, res, path):
        """Kayıt sonucunu ekranda gösterir (durum çubuğu, günlük paneli, özet penceresi)."""
        if res["status"] != "ok":
            return                      # iptal ve hata iletileri akış içinde gösterildi
        name, report = res["name"], res["report"]
        text = {"yeni": "Yeni kütüphane oluşturuldu ve parça eklendi",
                "eklendi": "Parça kütüphaneye eklendi",
                "güncellendi": "Parça güncellendi"}[res["symbol_result"]]
        self.set_status(f"{text}: {name}  →  {path}")
        if self._log_on:
            self.log_write("Tamamlandı.", "ok")
            t_end = time.time() + 0.8              # kullanıcı son satırı görsün, sonra panel kaybolsun
            wait_responsive(lambda: time.time() > t_end)
            self.log_close()
        messagebox.showinfo("Kaydedildi",
                            tr(f"{text}.") + "\n\n" + "\n".join(tr(x) for x in report) + "\n\n"
                            + tr("KiCad açıksa kütüphaneyi yeniden yükle "
                                 "(Sembol Düzenleyici'yi kapatıp aç)."))

    # --- SaveFlow arayüzü (core.SaveFlow bu yöntemleri çağırır) ---
    def fp_paths(self):
        return self._fp_paths()

    def need_shapely(self):
        return self._need_shapely()

    def confirm(self, title, text):
        return messagebox.askyesno(title, text)

    def error(self, title, text):
        messagebox.showerror(title, text)

    def set_footprint(self, value):
        self.vars["Footprint"].set(value)

    def set_name(self, name):
        self.name_var.set(name)

    def import_templates(self):
        lib = self._lib_path()
        if not lib:
            return
        try:
            props = propose_templates_from_library(lib)
        except Exception as e:
            messagebox.showerror("Okunamadı", str(e))
            return
        if not props:
            messagebox.showinfo("Şablon", "Kütüphanede şablona uygun çizim bulunamadı.")
            return
        lines = [f"{BUILTIN_TEMPLATES[k][0]}  ←  {n}  ({c} sembol bu çizimi kullanıyor)"
                 for k, (n, c) in sorted(props.items(), key=lambda x: list(BUILTIN_TEMPLATES).index(x[0]))]
        missing = [BUILTIN_TEMPLATES[k][0] for k in BUILTIN_TEMPLATES if k not in props and k != "genel"]
        msg = ("Şu şablonlar senin kütüphanendeki çizimlerle değiştirilecek:\n\n" + "\n".join(lines)
               + "\n\nDeğişmeyecekler (uygun çizim yok): " + ", ".join(missing)
               + "\n\nEski dosyalar .bak olarak saklanır. Devam edilsin mi?")
        if not messagebox.askyesno("Şablonları kütüphaneden al", msg):
            return
        for k, (n, _) in props.items():
            apply_template_from_library(lib, n, k)
        self.refresh_templates()
        self.set_status(f"{len(props)} şablon kütüphanenden güncellendi.")

    def open_settings(self):
        d = tk.Toplevel(self.root)
        d.withdraw()
        d.title("Ayarlar")
        d.transient(self.root)
        d.resizable(False, False)
        nb = ttk.Notebook(d)
        nb.pack(fill="both", expand=True, padx=10, pady=(10, 0))
        vs = {}

        def tab(title):
            f = ttk.Frame(nb, padding=10)
            nb.add(f, text=tr(title))
            return f

        def group(parent, title):
            g = ttk.LabelFrame(parent, text=title, padding=(10, 6))
            g.pack(fill="x", pady=(0, 10))
            g.columnconfigure(1, weight=1)
            return g

        def row(g, r, label, key, kind="entry", values=None, width=46, show="", browse=None):
            ttk.Label(g, text=label).grid(row=r, column=0, sticky="w", pady=3, padx=(0, 10))
            if kind == "check":
                vs[key] = tk.BooleanVar(value=bool(self.cfg.get(key, True)))
                ttk.Checkbutton(g, variable=vs[key]).grid(row=r, column=1, sticky="w")
                return
            vs[key] = tk.StringVar(value=self.cfg.get(key) or (values[0] if values else ""))
            if kind == "combo":
                ttk.Combobox(g, textvariable=vs[key], values=values, width=width,
                             state="readonly" if kind == "combo" and browse != "free" else "normal"
                             ).grid(row=r, column=1, sticky="w", pady=3)
                return
            cell = ttk.Frame(g)
            cell.grid(row=r, column=1, sticky="ew", pady=3)
            ttk.Entry(cell, textvariable=vs[key], width=width, show=show).pack(side="left", fill="x", expand=True)
            if browse:
                ttk.Button(cell, text="Seç...", command=lambda: browse(vs[key])).pack(side="left", padx=(4, 0))

        def note(g, r, text):
            ttk.Label(g, text=text, foreground="gray", wraplength=520, justify="left"
                      ).grid(row=r, column=0, columnspan=2, sticky="w", pady=(0, 3))

        # --- Sekme 1: Distribütörler
        t1 = tab("Distribütörler")
        g = group(t1, "Mouser")
        row(g, 0, "Search API anahtarı", "mouser_key")
        row(g, 1, "Mouser sitesi", "mouser_site", "combo", width=20, browse="free",
            values=["www.mouser.de", "www.mouser.at", "www.mouser.ch", "www.mouser.co.uk",
                    "www.mouser.fr", "www.mouser.com.tr", "www.mouser.com"])
        note(g, 2, "Site yalnızca tarayıcıda açma bağlantısı içindir.")
        g = group(t1, "Digi-Key")
        row(g, 0, "Client ID", "dk_id")
        row(g, 1, "Client Secret", "dk_secret", show="*")
        row(g, 2, "Site", "dk_site", "combo", width=6,
            values=["DE", "AT", "CH", "NL", "FR", "IT", "ES", "PL", "UK", "US"])
        row(g, 3, "Para birimi", "currency", "combo", width=6, values=["EUR", "USD", "GBP", "CHF", "PLN"])
        note(g, 4, "Stok, fiyat ve ürün sayfası bu siteye göre gelir; site para birimini desteklemiyorsa "
                   "Digi-Key hata verir.")
        g = group(t1, "Farnell (element14)")
        row(g, 0, "API anahtarı", "farnell_key")
        row(g, 1, "Mağaza", "farnell_store", "combo", width=20, browse="free",
            values=["de.farnell.com", "uk.farnell.com", "at.farnell.com", "ch.farnell.com",
                    "nl.farnell.com", "fr.farnell.com"])
        g = group(t1, "TME")
        row(g, 0, "API token", "tme_token")
        row(g, 1, "App secret", "tme_secret", show="*")
        note(g, 2, "TME'nin API anahtarı. Sembolde 5. distribütör yuvası (Distributor 5) bu distribütöre ayrılmıştır.")
        g = group(t1, "LCSC")
        row(g, 0, "LCSC'yi de sorgula", "lcsc_enabled", "check")
        note(g, 1, "Anahtar gerekmez; resmî olmayan uç noktalar kullanılır.")

        # --- Sekme 2: Kütüphaneler
        t2 = tab("Kütüphaneler")
        g = group(t2, "EasyEDA (JLC2KiCadLib)")
        row(g, 0, "Kaydederken sembol, footprint ve 3D modeli indir", "easyeda_enabled", "check")
        note(g, 1, "LCSC numarası olan parçalarda çalışır. Kaynak resmî değildir; indirilen çizimleri "
                   "KiCad'de kontrol et.")
        g = group(t2, "Distribütör önceliği (sembol alanlarının sırası)")
        cur = dist_order(self.cfg)
        ord_vars = []
        name_idx = tk.IntVar(value=cur.index(name_source(self.cfg)) if name_source(self.cfg) in cur else len(DIST_NAMES))   # sembol adının alınacağı satır (son: özel)
        for i in range(len(DIST_NAMES)):
            ttk.Label(g, text=tr(f"{i + 1}. distribütör")).grid(row=i, column=0, sticky="w", pady=2, padx=(0, 10))
            v = tk.StringVar(value=cur[i])
            ttk.Combobox(g, textvariable=v, values=list(DIST_NAMES), state="readonly", width=12
                         ).grid(row=i, column=1, sticky="w", pady=2)
            ttk.Radiobutton(g, text=tr("Sembol adı bu distribütörden"), variable=name_idx, value=i
                            ).grid(row=i, column=2, sticky="w", pady=2, padx=(10, 0))
            ord_vars.append(v)
        g.columnconfigure(1, weight=0)                  # açılır kutunun hemen yanı (Adem: dar boşluk); seçenekler ve 'Özel' tek sütunda hizalı
        g.columnconfigure(2, weight=1)
        ttk.Radiobutton(g, text=tr("Özel: sembol adını ben girerim (öneri: üretici numarası)"), variable=name_idx, value=len(DIST_NAMES)
                        ).grid(row=len(DIST_NAMES), column=2, sticky="w", pady=(6, 2), padx=(10, 0))     # seçenek sütununun 6. satırı (Adem'in çizimi)
        pnote = lambda r, text: ttk.Label(g, text=tr(text), foreground="gray", wraplength=520, justify="left"
                                          ).grid(row=r, column=0, columnspan=3, sticky="w", pady=(0, 3))      # 3 sütuna yayılır: sütun genişlikleri bozulmaz
        pnote(len(DIST_NAMES) + 1, "Yeni kaydedilen parçalar bu sırayla yazılır. Kütüphanedeki mevcut semboller için: "
                   "Araçlar → Kütüphane bakımı → Distribütör sırasını düzenle.")
        pnote(len(DIST_NAMES) + 2, "Sembol adı yalnız işaretli distribütörün kaydından gelir; başka distribütörle arama adı değiştirmez. "
                   "'Özel' seçilirse ad hiçbir distribütörden alınmaz: üretici numarasıyla başlar, Sembol adı alanına istediğini yazarsın.")

        # --- Sekme 3: Genel
        t3 = tab("Genel")
        g = group(t3, "Dil / Language / Sprache")
        ttk.Label(g, text="Dil").grid(row=0, column=0, sticky="w", padx=(0, 10))
        lang_var = tk.StringVar(value=LANGS.get(self.cfg.get("lang") or "tr", "Türkçe"))
        ttk.Combobox(g, textvariable=lang_var, values=list(LANGS.values()), state="readonly",
                     width=12).grid(row=0, column=1, sticky="w", pady=3)
        note(g, 1, "Program yeniden başlatılınca geçerli olur.")
        g = group(t3, "Dosyalar")
        note(g, 0, f"Ayarlar (API anahtarları düz metin): {CONFIG_PATH}")
        note(g, 1, f"Ek Python paketleri: {PKG_DIR}")
        note(g, 2, f"Hata kaydı: {LOG_PATH}")
        ttk.Button(g, text="Program klasörünü aç", command=lambda: open_folder(APP_DIR)
                   ).grid(row=3, column=0, sticky="w", pady=(4, 0))

        # --- Sekme 4: Araçlar
        t4 = tab("Araçlar")

        def tool(g, r, text, cmd, desc):
            ttk.Button(g, text=tr(text), command=cmd, width=40).grid(
                row=r, column=0, sticky="w", pady=4, padx=(0, 12))
            ttk.Label(g, text=tr(desc), foreground="#555555", wraplength=330, justify="left"
                      ).grid(row=r, column=1, sticky="w")

        g = group(t4, "Çizim şablonları (LCSC'den çizim gelmezse yedek)")
        tool(g, 0, "Şablonları kütüphanemden al...", self.import_templates,
             "Her parça türü için kütüphanendeki en sık kullanılan çizimi şablon yapar.")
        tool(g, 1, "Şablon klasörünü aç", self.open_template_dir, "Şablon dosyalarını KiCad'de düzenlemek için.")
        g = group(t4, "Kütüphane bakımı")
        ttk.Label(g, text=tr("Kütüphane: ") + (self.eff.get("library") or "-"), foreground="#555555",
                  font=("Consolas", 8)).grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 4))
        tool(g, 1, f"Tüm sembolleri {len(FIELD_NAMES)} alana tamamla...", self.complete_fields,
             "Eksik alanları boş ve gizli ekler; mevcut değerlere dokunmaz.")
        ttk.Separator(g).grid(row=2, column=0, columnspan=2, sticky="ew", pady=2)
        tool(g, 3, "Distribütör sırasını düzenle...",
             lambda: self.maint_dist_order([v.get() for v in ord_vars]),
             "Dört yuvayı Kütüphaneler sekmesindeki önceliğe göre dizer; yazımları birleştirir.")
        ttk.Separator(g).grid(row=4, column=0, columnspan=2, sticky="ew", pady=2)
        tool(g, 5, "Boş distribütör kayıtlarını doldur...",
             lambda: (d.grab_release(), self.maint_fill_dists()),
             "Boş yuvaları üretici numarasıyla diğer distribütörlerde arar; Datasheet ve Description'ı "
             "Digi-Key'den günceller (internet, birkaç dakika).")
        ttk.Separator(g).grid(row=6, column=0, columnspan=2, sticky="ew", pady=2)
        tool(g, 7, "Simülasyon bilgilerini tamamla (R, C, L)...", self.maint_sim,
             "Boş Sim alanlarını Value'dan doldurur; önceki hatalı değerleri onarır.")
        ttk.Separator(g).grid(row=8, column=0, columnspan=2, sticky="ew", pady=2)
        tool(g, 9, "Sembol adlarına üretici no ekle...", self.maint_rename_mpn,
             "Adında üretici numarası olmayan sembollerin sonuna ekler (Digi-Key numarası, yoksa "
             "LCSC, Mouser, Farnell). İstersen şemalardaki bağlantıları da yeni ada çevirir.")
        tool(g, 10, "Footprint courtyard ve montaj türünü denetle...", self.maint_courtyard,
             "Footprint kütüphanesindeki eksik, açık ya da yetersiz courtyard'lar için kart yoğunluğuna göre "
             "(seyrek / orta / sıkı) öneri getirir; eksik/yanlış montaj türünü (attr smd / through_hole) düzeltir.")
        note(g, 11, "Her işlem önce önizleme gösterir; onaylarsan .bak yedeği alınıp yazılır. "
                   "KiCad'de kütüphane açıksa önce kapat.")

        def ok():
            order = [v.get() for v in ord_vars]
            if sorted(order) != sorted(DIST_NAMES):
                nb.select(1)
                messagebox.showwarning("Distribütör önceliği",
                                       "Her distribütör bir kez seçilmeli (Mouser, Digikey, LCSC, Farnell, TME).",
                                       parent=d)
                return
            self.cfg["dist_order"] = order
            self.cfg["name_source"] = order[name_idx.get()] if name_idx.get() < len(DIST_NAMES) else "Custom"
            self.cfg.pop("dist_first", None)
            for k, v in vs.items():
                val = v.get()
                self.cfg[k] = val.strip() if isinstance(val, str) else bool(val)
            new_lang = {v: k for k, v in LANGS.items()}.get(lang_var.get(), "tr")
            changed = new_lang != (self.cfg.get("lang") or "tr")
            self.cfg["lang"] = new_lang
            save_config(self.cfg)
            self.api.reset()
            self.show_model_button()
            self.apply_dist_order()                      # soldaki yuva sırası (Distributor, Distributor 2 ...) yeni önceliğe göre dizilir
            self.refresh_search_modes()                 # anahtarı girilmeyen distribütörler arama modu listesinden çıkar
            d.destroy()
            self.refresh_target()                       # varsayılan kütüphane değişmiş olabilir
            self.set_status("Ayarlar kaydedildi.")
            if changed and _tk_messagebox.askyesno(
                    tr_to("Dil", new_lang),
                    tr_to("Dil değişikliği program yeniden başlatılınca geçerli olur. "
                          "Şimdi yeniden başlatılsın mı?", new_lang)):
                self.restart()
        bf = ttk.Frame(d, padding=10)
        bf.pack(fill="x")
        ttk.Button(bf, text="Vazgeç", command=d.destroy).pack(side="right")
        ttk.Button(bf, text="Kaydet", command=ok).pack(side="right", padx=4)
        tr_widgets(d)
        center_on(d, self.root)
        d.deiconify()
        d.grab_set()

    def restart(self):
        """Programı yeniden başlatır (dil değişikliği için)."""
        import subprocess
        try:
            cmd = [sys.executable] if getattr(sys, "frozen", False) else [sys.executable, "-m", "ki_supply.gui"]
            subprocess.Popen(cmd, cwd=APP_DIR)
        except Exception as e:  # noqa
            messagebox.showerror("Beklenmeyen hata", str(e))
            return
        self.root.destroy()


    def _lib_path(self):
        """Bakım araçlarının kütüphanesi: etkin hedef (yerel seçiliyse o, değilse varsayılan)."""
        return (self.eff.get("library") or "").strip()

    def _maint_lib(self):
        lib = self._lib_path()
        if not lib:
            return None, None
        with open(lib, encoding="utf-8") as f:
            return lib, f.read()

    def _maint_preview(self, title, summary, sections, apply_label, can_apply, check=None):
        """Önizleme penceresi. Dönüş: True = uygula."""
        d = tk.Toplevel(self.root)
        d.withdraw()
        d.title(tr(title))
        d.transient(self.root)
        d.geometry("820x560")
        ttk.Label(d, text=tr(summary), padding=(10, 10, 10, 4), justify="left").pack(anchor="w")
        tf = ttk.Frame(d, padding=(10, 0))
        tf.pack(fill="both", expand=True)
        tx = tk.Text(tf, wrap="none", font=("Consolas", 9))
        sb = ttk.Scrollbar(tf, command=tx.yview)
        tx.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        tx.pack(side="left", fill="both", expand=True)
        for head, items in sections:
            if items:
                tx.insert("end", f"{tr(head)} ({len(items)})\n" + "-" * 60 + "\n")
                tx.insert("end", "\n".join("  " + x for x in items) + "\n\n")
        tx.configure(state="disabled")
        res = {"ok": False}
        bf = ttk.Frame(d, padding=10)
        bf.pack(fill="x")
        if check:
            ttk.Checkbutton(bf, text=tr(check[0]), variable=check[1]).pack(side="left")

        def ok():
            res["ok"] = True
            d.destroy()
        close_btn = ttk.Button(bf, text=tr("Kapat" if not can_apply else "Vazgeç"), command=d.destroy)
        close_btn.pack(side="right")
        buttons = [close_btn]
        if can_apply:
            buttons.append(ttk.Button(bf, text=tr(apply_label), command=ok))
            buttons[-1].pack(side="right", padx=4)
        center_on(d, self.root)
        d.deiconify()
        d.grab_set()
        self.root.wait_window(d)
        return res["ok"]

    def _maint_write(self, lib, new_text, msg):
        try:
            parse_sexpr(new_text)
            shutil.copy2(lib, lib + ".bak")
            with open(lib, "w", encoding="utf-8", newline="\n") as f:
                f.write(new_text)
        except Exception as e:  # noqa
            log_error(traceback.format_exc())
            messagebox.showerror("Yazılamadı", str(e))
            return False
        self.set_status(msg)
        messagebox.showinfo("Tamamlandı", tr(msg) + "\n" + tr(f"Yedek: {lib}.bak") + "\n\n"
                            + tr("KiCad açıksa kütüphaneyi yeniden yükle "
                                 "(Sembol Düzenleyici'yi kapatıp aç)."))
        return True

    def maint_dist_order(self, order):
        if sorted(order) != sorted(DIST_NAMES):
            messagebox.showwarning("Distribütör önceliği",
                                   "Her distribütör bir kez seçilmeli (Mouser, Digikey, LCSC, Farnell, TME).")
            return
        lib, text = self._maint_lib()
        if not lib:
            return
        try:
            new, r = plan_dist_order(text, order)
        except Exception as e:  # noqa
            messagebox.showerror("Okunamadı", str(e))
            return
        summary = (f"Sıra: {' → '.join(order)}\n"
                   f"Değişecek: {len(r['changed'])}   Zaten doğru: {len(r['ok'])}   "
                   f"Atlanan: {len(r['dup']) + len(r['unknown']) + len(r['missing'])}   "
                   f"Dikkat (ad/numara uyuşmazlığı): {len(r['mismatch'])}\n"
                   "Üçlüler (ad, numara, üretici no) birlikte taşınır; ad yazımları tek biçime çevrilir.")
        secs = [("ATLANDI – aynı distribütör iki yuvada (elle düzelt)", r["dup"]),
                ("ATLANDI – bilinmeyen veya boş distribütör adı (elle düzelt)", r["unknown"]),
                ("ATLANDI – distribütör alanları eksik (önce 25 alana tamamla)", r["missing"]),
                ("DİKKAT – ad ile numara uyuşmuyor (düzeltilmedi, kontrol et)", r["mismatch"]),
                ("Değişecek", r["changed"])]
        if self._maint_preview("Distribütör sırasını düzenle", summary, secs, "Uygula", bool(r["changed"])):
            self.cfg["dist_order"] = list(order)
            save_config(self.cfg)
            self._maint_write(lib, new, f"{len(r['changed'])} sembolün distribütör sırası düzenlendi.")

    def maint_sim(self):
        lib, text = self._maint_lib()
        if not lib:
            return
        try:
            new, r = plan_sim_fill(text)
        except Exception as e:  # noqa
            messagebox.showerror("Okunamadı", str(e))
            return
        summary = (f"R, C, L sembolleri: doldurulacak {len(r['filled'])}, onarılacak {len(r['fixed'])}, "
                   f"zaten dolu {len(r['has'])}, "
                   f"atlanan {len(r['missing']) + len(r['novalue']) + len(r['pins'])}\n"
                   "Sim.Device = R/C/L, Sim.Params = Value'dan (0.1UF → 0.1u, dirençte 1M → 1000k), Sim.Pins = 1=+ 2=-. "
                   "Dolu alanlara dokunulmaz.")
        secs = [("ATLANDI – Value okunamadı (elle gir)", r["novalue"]),
                ("ATLANDI – pinler 1 ve 2 değil (ör. direnç dizisi)", r["pins"]),
                ("ATLANDI – Sim alanları eksik (önce 25 alana tamamla)", r["missing"]),
                ("ONARILACAK – önceki sürüm birim önekini yazmamış (c=0.1 = 0,1 F)", r["fixed"]),
                ("Doldurulacak", r["filled"])]
        if self._maint_preview("Simülasyon bilgilerini tamamla", summary, secs, "Uygula",
                               bool(r["filled"] or r["fixed"])):
            self._maint_write(lib, new, f"{len(r['filled'])} sembol tamamlandı, "
                                        f"{len(r['fixed'])} sembol onarıldı.")

    def _fp_paths(self):
        """Footprint klasörü, 3D klasörü, 3D değişkeni: etkin hedefinki (yerel seçiliyse yerel)."""
        out = {k: (self.eff.get(k) or "").strip() for k in ("pretty_dir", "model_dir", "model_var")}
        out["project_root"] = (self.eff.get("project_root") or "").strip()       # yerel proje: ${KIPRJMOD} çözümü
        return out

    def maint_rename_mpn(self):
        lib, text = self._maint_lib()
        if not lib:
            return
        try:
            new, r, plan = plan_rename_mpn(text)
        except Exception as e:  # noqa
            messagebox.showerror("Okunamadı", str(e))
            return
        summary = (f"Yeniden adlandırılacak: {len(r['renamed'])}   Adında zaten var: {len(r['has'])}   "
                   f"Atlanan: {len(r['nompn']) + len(r['clash'])}   "
                   f"Dikkat (numaralar farklı): {len(r['mismatch'])}\n"
                   "Numara: Digi-Key yuvası, yoksa LCSC, Mouser, Farnell. Alanlar ve çizim değişmez.\n"
                   "DİKKAT: Bu sembolleri kullanan şemalar eski adı arar. Uygulamadan sonra şema klasörünü "
                   "seçersen bağlantılar da çevrilir.")
        secs = [("ATLANDI – üretici numarası yok", r["nompn"]),
                ("ATLANDI – yeni ad kütüphanede zaten var (elle düzelt)", r["clash"]),
                ("DİKKAT – yuvalardaki üretici numaraları farklı (adda ilk numara kullanıldı)", r["mismatch"]),
                ("Yeniden adlandırılacak", r["renamed"])]
        if not self._maint_preview("Sembol adlarına üretici no ekle", summary, secs, "Uygula", bool(plan)):
            return
        stamp = time.strftime("%Y%m%d-%H%M")
        csv_path = os.path.splitext(lib)[0] + f"_ad_degisiklikleri_{stamp}.csv"
        try:
            with open(csv_path, "w", encoding="utf-8-sig", newline="") as f:
                w = csv.writer(f, delimiter=";")
                w.writerow(["Eski ad", "Yeni ad"])
                w.writerows(sorted(plan.items()))
        except OSError as e:
            log_error(f"Ad listesi yazılamadı: {e}")
            csv_path = ""
        if not self._maint_write(lib, new, f"{len(plan)} sembol yeniden adlandırıldı."):
            return
        nick = os.path.splitext(os.path.basename(lib))[0]
        q_text = (f"Şemalardaki '{nick}:...' bağlantıları da yeni adlara çevrilsin mi?\n"
                  "Proje klasörünü seç; alt klasörlerdeki tüm .kicad_sch dosyaları taranır.\n"
                  "KiCad'de proje açıksa önce kapat.")
        if csv_path:
            q_text += f"\nAd listesi: {csv_path}"
        while messagebox.askyesno("Şemaları güncelle", q_text):
            folder = filedialog.askdirectory(title="Proje klasörünü seç")
            if not folder:
                break
            self._maint_sch(folder, nick, plan)
            q_text = "Başka bir proje klasörü de güncellensin mi?"

    def _maint_sch(self, folder, nick, plan):
        files = [os.path.join(dp, f) for dp, _, fs in os.walk(folder) for f in fs if f.endswith(".kicad_sch")]
        out, other, errs = {}, set(), []
        for fp in files:
            try:
                with open(fp, encoding="utf-8") as f:
                    t = f.read()
                nt, n, ot = plan_sch_rename(t, nick, plan)
                other.update(ot)
                if nt != t:
                    out[fp] = (nt, n)
            except Exception as e:  # noqa
                errs.append(f"{os.path.relpath(fp, folder)}: {e}")
        rel = lambda fp: os.path.relpath(fp, folder)   # noqa: E731
        summary = (f"Klasör: {folder}\nŞema dosyası: {len(files)}   Değişecek: {len(out)}   "
                   f"Yerleşik sembol: {sum(n for _, n in out.values())}\n"
                   f"Takma ad: {nick} (kütüphane dosyasının adı)")
        secs = [("OKUNAMADI", errs),
                ("DEĞİŞTİRİLMEDİ – başka takma adla bağlı (sym-lib-table'daki adı kontrol et)", sorted(other)),
                ("Değişecek", [f"{rel(fp)}: {n} sembol" for fp, (_, n) in sorted(out.items())])]
        if not self._maint_preview("Şemaları güncelle", summary, secs, "Uygula", bool(out)):
            return
        done, fail = 0, []
        for fp, (nt, _) in out.items():
            try:
                parse_sexpr(nt)
                shutil.copy2(fp, fp + ".bak")
                with open(fp, "w", encoding="utf-8", newline="\n") as f:
                    f.write(nt)
                done += 1
            except Exception as e:  # noqa
                log_error(traceback.format_exc())
                fail.append(f"{rel(fp)}: {e}")
        msg = f"{done} şema dosyası güncellendi (yedekler: .bak)."
        self.set_status(msg)
        if fail:
            messagebox.showwarning("Şemaları güncelle", msg + "\n\n" + "\n".join(fail))
        else:
            messagebox.showinfo("Tamamlandı", msg)

    def maint_fill_dists(self):
        if self.busy:
            return
        lib, text = self._maint_lib()
        if not lib:
            return
        if not candidates.available_keys(self.api):
            messagebox.showwarning("Ayar eksik", "Önce Ayarlar'dan API bilgilerini gir.")
            return
        if not messagebox.askyesno(
                "Boş distribütör kayıtlarını doldur",
                "Kütüphanedeki her sembolde boş distribütör yuvaları, dolu kayıttaki üretici numarasıyla "
                "diğer distribütörlerde aranacak.\n\n"
                "• Dolu alanlara dokunulmaz.\n"
                "• Birden fazla aday varsa en yüksek stoklu alınır.\n"
                "• Bulunamayan yuva boş kalır.\n"
                "• Önce taranır; yazmadan önce sonuçları gösterip onay istenir.\n\n"
                "Mouser'da iki sorgu arası 2 sn; günlük sınır Mouser ve Digi-Key için ~1000 sorgu.\n"
                "Başlatılsın mı?"):
            return
        order = dist_order(self.cfg)
        stop = threading.Event()
        box = {}
        # İlerleme penceresi (program donmaz; Durdur = o ana kadar bulunanlar gösterilir)
        pw = tk.Toplevel(self.root)
        pw.withdraw()
        pw.title(tr("Boş distribütör kayıtları taranıyor"))
        pw.transient(self.root)
        pv = tk.StringVar(value=tr("Başlıyor..."))
        ttk.Label(pw, textvariable=pv, padding=(14, 12), width=70).pack(anchor="w")
        bar = ttk.Progressbar(pw, length=480, mode="determinate")
        bar.pack(padx=14)
        ttk.Button(pw, text=tr("Durdur"), command=stop.set).pack(pady=10)
        pw.protocol("WM_DELETE_WINDOW", stop.set)
        center_on(pw, self.root)
        pw.deiconify()
        t0 = time.time()

        def progress(i, n, name):
            def ui():
                left = (time.time() - t0) / max(i - 1, 1) * (n - i) / 60 if i > 1 else 0
                bar.configure(maximum=n, value=i)
                pv.set(tr(f"{i}/{n}: {name}") + (f"   (~{left:.0f} dk)" if i > 1 else ""))
            self.root.after(0, ui)

        def work():
            try:
                box["r"] = plan_fill_dists(self.api, text, order, progress, stop)
            except Exception as e:  # noqa
                log_error(traceback.format_exc())
                box["e"] = e
        self.busy = True
        th = threading.Thread(target=work, daemon=True)
        th.start()
        wait_responsive(lambda: not th.is_alive())
        self.busy = False
        try:
            pw.destroy()
        except tk.TclError:
            pass
        if "e" in box:
            messagebox.showerror("Kütüphane bakımı", str(box["e"]))
            return
        edits, desc_edits, r = box["r"]
        mins = (time.time() - t0) / 60
        summary = (("YARIDA KESİLDİ – yalnızca taranan semboller gösteriliyor.\n" if r["stopped"] else "")
                   + f"Eklenecek kayıt: {r['n_add']} ({len(r['add'])} sembolde)   "
                   f"Zaten tam: {r['full']}   Datasheet: {len(r['ds'])}   "
                   f"Description: {len(r['desc_auto'])} genel → yazılacak, {len(r['desc'])} farklı → onayına   "
                   f"Süre: {mins:.1f} dk\n"
                   "Aşağıdakileri inceleyip 'Ekle' dersen önce .bak yedeği alınır, sonra yazılır. "
                   "Dolu alanlara dokunulmaz.")
        secs = [("EKLENECEK", r["add"]),
                ("DATASHEET – Digi-Key bağlantısı yazılacak", r["ds"]),
                ("DESCRIPTION – boş veya genel metin, Digi-Key açıklamasıyla değiştirilecek", r["desc_auto"]),
                ("DESCRIPTION – Digi-Key detaylı açıklaması farklı (alttaki kutu işaretliyse yazılır)",
                 r["desc"]),
                ("BULUNAMADI – bu distribütörlerde yok, yuva boş kalır", r["notfound"]),
                ("ÜRETİCİ NUMARASI YOK – aranamadı", r["nompn"]),
                ("ATLANDI", r["skip"]),
                ("HATA", r["err"])]
        desc_ok = tk.BooleanVar(value=False)
        if not self._maint_preview("Boş distribütör kayıtlarını doldur", summary, secs, "Ekle",
                                   bool(edits or desc_edits or r.get("mfr")),
                                   check=(f"Description değişikliklerini de uygula ({len(desc_edits)})",
                                          desc_ok) if desc_edits else None):
            return
        new = add_hidden_properties(_set_prop_values(text, edits + (desc_edits if desc_ok.get() else [])), r.get("mfr"))
        try:
            with open(lib, encoding="utf-8") as f:
                if f.read() != text:
                    messagebox.showwarning("Kütüphane bakımı", "Kütüphane tarama sırasında değişmiş; "
                                           "yazılmadı. Taramayı yeniden başlat.")
                    return
        except OSError as e:
            messagebox.showerror("Kütüphane bakımı", str(e))
            return
        self._maint_write(lib, new, f"{r['n_add']} distribütör kaydı eklendi, {len(r['ds'])} Datasheet, "
                                    f"{len(r['desc_auto']) + (len(desc_edits) if desc_ok.get() else 0)} Description güncellendi.")

    def complete_fields(self):
        """Kütüphanedeki tüm sembollere eksik alanları (boş, gizli, şablon sırasıyla) ekler."""
        lib = self._lib_path()
        if not lib:
            return
        try:
            with open(lib, encoding="utf-8") as f:
                text = f.read()
            _, report = fill_missing_fields(text)
            total = len(top_symbols(parse_sexpr(text)))
        except Exception as e:
            messagebox.showerror("Okunamadı", str(e))
            return
        if not report:
            messagebox.showinfo("Kütüphane alanları",
                                f"{total} sembolün hepsinde {len(FIELD_NAMES)} alan zaten var.")
            return
        counts = {}
        for fields in report.values():
            for f in fields:
                counts[f] = counts.get(f, 0) + 1
        lines = [f"  {f}: {n} sembol" for f, n in sorted(counts.items(),
                                                       key=lambda x: FIELD_NAMES.index(x[0]))]
        msg = (f"{total} sembolden {len(report)} tanesine eksik alan eklenecek:\n\n"
               + "\n".join(lines)
               + "\n\nAlanlar boş ve gizli eklenir (Distributor 3 = LCSC, Distributor 4 = Farnell). "
                 "Mevcut değerlere ve çizimlere dokunulmaz.\n"
                 f"Önce yedek alınır: {os.path.basename(lib)}.bak\n"
                 "KiCad'de bu kütüphane açıksa önce kapat.\n\nDevam edilsin mi?")
        if not messagebox.askyesno("Kütüphane alanlarını tamamla", msg):
            return
        try:
            report = complete_library(lib)
        except Exception as e:
            messagebox.showerror("Yazılamadı", str(e))
            return
        self.set_status(f"{len(report)} sembol {len(FIELD_NAMES)} alana tamamlandı: {lib}")
        messagebox.showinfo("Tamamlandı", f"{len(report)} sembol güncellendi.\nYedek: {lib}.bak")


# ---------------------------------------------------------------------------
# Başlatma
# ---------------------------------------------------------------------------


STATUS_ICONS = {"staged": ("#2d7ff9", "down"), "ok": ("#2e9e4f", "check"), "err": ("#d64545", "cross"), "warn": ("#e0a100", "question"), "info": ("#9aa0a6", "dash")}


def draw_status_icon(cv, tag):
    """18x18 yuvarlak durum ikonu: yeşil tik (var), kırmızı çarpı (yok), sarı ? (doğrulanamaz), gri tire (henüz yok / bilgi yok)."""
    color, shape = STATUS_ICONS.get(tag, STATUS_ICONS["info"])
    cv.delete("all")
    cv.create_oval(1, 1, 17, 17, fill=color, outline=color)
    kw = dict(fill="white", width=2, capstyle="round", joinstyle="round")
    if shape == "check":
        cv.create_line(5, 9, 8, 12, 13, 6, **kw)
    elif shape == "cross":
        cv.create_line(6, 6, 12, 12, **kw)
        cv.create_line(12, 6, 6, 12, **kw)
    elif shape == "down":
        cv.create_line(9, 4, 9, 12, **kw)
        cv.create_line(5, 9, 9, 13, 13, 9, **kw)
    elif shape == "question":
        cv.create_text(9, 9, text="?", fill="white", font=("TkDefaultFont", 10, "bold"))
    else:
        cv.create_line(5, 9, 13, 9, **kw)


def model_status_lines(eff, name, footprint, staged=None):
    """Model durum panelinin satırları: [(etiket rengi, ad, metin)]. Dosya kontrolü ops.model_files ile (CLI get ile aynı kurallar)."""
    f = ops.model_files(eff, name, footprint) if name or footprint else {}
    if not f:
        return [("info", "Sembol çizimi", "[-] ad yok"), ("info", "Footprint", "[-] alan boş"), ("info", "3D model", "[-] alan boş"),
                ("info", "Resim", "[-] ad yok")]
    out = []
    d = f["drawing"]["exists"]
    out.append(("ok", "Sembol çizimi", "[+] var") if d else
               ("info", "Sembol çizimi", "[-] kütüphanede yok (kaydedilince eklenir)") if d is None else
               ("err", "Sembol çizimi", "[x] yok (add_model ya da EasyEDA ile indirilir)"))
    for key, label in (("footprint", "Footprint"), ("model", "3D model")):
        e, ref, note = f[key]["exists"], f[key]["reference"], f[key]["note"]
        shown = (os.path.basename(f[key]["file"]) or ref) if f[key]["file"] else ref
        out.append(("ok", label, f"[+] {shown}") if e else
                   ("warn", label, "[?] " + ("başka kütüphanede, doğrulanamaz" if key == "footprint" else "footprint'e bağlı, doğrulanamaz")) if e is None else
                   ("err", label, f"[x] {note or 'yok'}"))
    img = ops.part_image_path(eff.get("model_dir"), name)
    out.append(("ok", "Resim", f"[+] {os.path.basename(img)}") if img else ("err", "Resim", "[x] kayıtlı kopya yok"))
    if staged:                      # 'Model indir' ile hafızaya indirilmiş ama kütüphaneye yazılmamış olanlar
        have = (bool(staged.get("gfx") or staged.get("sym")), bool(staged.get("fp")), bool(staged.get("model")))
        for i, ok in enumerate(have):
            if ok and out[i][0] != "ok":
                out[i] = ("staged", out[i][1], "[↓] indirildi; 'Kütüphaneye kaydet' ile yazılır")
    return out


def open_folder(path):
    try:
        if sys.platform.startswith("win"):
            os.startfile(path)
        else:
            import subprocess
            subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", path])
    except Exception as e:  # noqa
        messagebox.showinfo("Klasör", f"Klasör: {path}\n({e})")


def wait_responsive(is_done, timeout=None, step=0.05):
    """Bir işin bitmesini beklerken pencereyi canlı tutar (donma / 'yanıt vermiyor' olmaz).
    Süre dolarsa False döner."""
    root = tk._default_root
    t0 = time.time()
    while not is_done():
        if timeout and time.time() - t0 > timeout:
            return False
        try:
            if root is not None:
                root.update()
        except tk.TclError:
            pass
        time.sleep(step)
    return True


def ensure_package(name, pip_name=None, why=""):
    """Paketi içe aktarır; yoksa program klasöründeki python_paketleri/ içine kurmayı önerir.
    Kurulum ayrı bir konsol penceresinde görünür; program bu sırada donmaz. Modül veya None döner."""
    import importlib
    try:
        return importlib.import_module(name)
    except ImportError:
        pass
    pip_name = pip_name or name
    if getattr(sys, "frozen", False) or os.environ.get("KI_SUPPLY_NO_INSTALL"):
        messagebox.showerror("Eksik paket", f"'{pip_name}' bu sürümde bulunamadı. Programı yeniden indir.")
        return None
    if not messagebox.askyesno(
            "Eksik paket",
            f"'{pip_name}' paketi yüklü değil.{why}\n\nŞimdi kurulsun mu?\n"
            f"Kurulum yeri: {PKG_DIR}\n"
            "İlerlemeyi açılan siyah pencerede görebilirsin; bitince kendiliğinden kapanır."):
        return None
    import subprocess
    exe = sys.executable
    if exe.lower().endswith("pythonw.exe"):
        exe = exe[:-len("pythonw.exe")] + "python.exe"
    os.makedirs(PKG_DIR, exist_ok=True)
    cmd = [exe, "-m", "pip", "install", "--upgrade", "--target", PKG_DIR, pip_name]
    log_path = os.path.join(PKG_DIR, "kurulum.log")
    try:
        if sys.platform.startswith("win"):
            proc = subprocess.Popen(cmd, creationflags=getattr(subprocess, "CREATE_NEW_CONSOLE", 0))
        else:
            with open(log_path, "w") as log_file:                       # çocuk işlem kendi kopyasını alır; tutamaç burada kapanır
                proc = subprocess.Popen(cmd, stdout=log_file, stderr=subprocess.STDOUT)
        root = tk._default_root
        old = None
        try:
            if root is not None and root.winfo_viewable():
                old = root.title()
                root.title(tr("Paket kuruluyor: {}...").replace("{}", pip_name))
        except tk.TclError:
            pass
        wait_responsive(lambda: proc.poll() is not None)
        if old is not None:
            try:
                root.title(old)
            except tk.TclError:
                pass
        if proc.returncode != 0:
            raise RuntimeError(f"pip çıkış kodu {proc.returncode}")
        if PKG_DIR not in sys.path:
            sys.path.append(PKG_DIR)
        importlib.invalidate_caches()
        mod = importlib.import_module(name)
        messagebox.showinfo("Kuruldu", f"{pip_name} kuruldu.\nYer: {PKG_DIR}")
        return mod
    except Exception as e:
        log_error(f"Paket kurulamadı ({pip_name}):\n" + traceback.format_exc())
        messagebox.showerror("Yüklenemedi",
                             f"{pip_name} yüklenemedi:\n{e}\n\nTerminalde şunu çalıştır:\n"
                             f'"{exe}" -m pip install --target "{PKG_DIR}" {pip_name}')
        return None



def main(argv=None):
    from . import core as _core, gui_args
    from .emit import emit as _emit
    argv = sys.argv[1:] if argv is None else list(argv)
    try:
        args, text = gui_args.parse(argv, _core.CONFIG_PATH)
    except gui_args.ArgsError as e:
        _emit(f"ki-supply: {e}\n\nYardım / help: ki-supply --help")
        return 2
    if text:
        _emit(text)
        return 0
    ov = gui_args.overrides(args)
    if not ov["lang"] and os.environ.get("KI_SUPPLY_LANG") in LANGS:
        ov["lang"] = os.environ["KI_SUPPLY_LANG"]
    _core.OVERRIDES.update({k: v for k, v in ov.items() if v})
    i18n.LANG = load_config().get("lang") or "tr"
    if i18n.LANG not in LANGS:
        i18n.LANG = "tr"
    root = tk.Tk()
    root.withdraw()

    def report(exc, val, tb):
        text = "".join(traceback.format_exception(exc, val, tb))
        log_error(text)
        messagebox.showerror("Beklenmeyen hata", f"{val}\n\nAyrıntı: {LOG_PATH}")
    root.report_callback_exception = report

    force_ipv4()
    try:
        ttk.Style().theme_use("clam" if sys.platform.startswith("linux") else ttk.Style().theme_use())
    except tk.TclError:
        pass
    app = App(root)
    if args.bom:
        app.bom_var.set(args.bom)
        if args.column:
            app.bom_mpn_var.set(args.column)
    if args.part:
        app.q_var.set(args.part)
        if args.mode:
            app.mode_var.set(tr(gui_args.MODES[args.mode]))
        root.after(700, app.search)
    root.deiconify()
    root.mainloop()
    return 0


if __name__ == "__main__":
    try:
        main()
    except Exception:
        log_error(traceback.format_exc())
        raise
