"""Footprint denetimi penceresi: ana programdaki Ayarlar düğmesi ve bağımsız ki-supply-footprint uygulaması ortak kullanır."""
import math
import os
import shutil
import sys
import threading
import tkinter as tk
import traceback
from concurrent.futures import FIRST_COMPLETED, BrokenExecutor, wait

from . import i18n, ops, pool, step2wrl
from .core import (
    backup_footprint,
    shape_snapshot,
    analyze_footprint_text,
    save_config,
    copies_near_pads,
    move_points,
    analyze_footprint_file,
    footprint_model_file,
    pin1_mark,
    wrl_of,
    is_kicad_file,
    KICAD_LOCKED,
    resolve_model,
    load_config,
    ATTR_FLAG_NAMES,
    ATTR_TYPES,
    COPY_LAYERS,
    DENSITIES,
    DENSITY_KEYS,
    MARK_KINDS,
    PKG_DIR,
    _shapely,
    apply_footprint_changes,
    compose_attr,
    copy_shapes,
    delete_shapes,
    footprint_issues,
    footprint_view,
    fp_geometry,
    list_footprints,
    log_error,
    mark_polygon,
    marks_touch_pads,
    read_marks,
    selectable_shapes,
    set_marks,
    shape_hit,
    shape_key,
    shapes_in_box,
    silk_outside_courtyard,
    strip_marks,
)
from .i18n import (
    LANGS,
    filedialog,
    center_on,
    messagebox,
    tr,
)
from pathlib import (
    Path,
)
from tkinter import (
    ttk,
)


# (anahtar, ad, renk): katman listesi; anahtar önizleme ilkellerinin katman adıdır
PREVIEW_LAYERS = (("pads", "Pad ve delikler", "#c83c3c"), ("pins", "Pin numaraları", "#444444"), ("F.SilkS", "F.SilkS", "#d8c800"),
                  ("F.Fab", "F.Fab", "#8d8d8d"), ("Cmts.User", "Cmts.User", "#3a5a9a"), ("Dwgs.User", "Dwgs.User", "#a05a2c"),
                  ("F.CrtYd", "Courtyard", "#c000c0"), ("ref", "Referans yazısı", "#00838f"), ("model", "3D model sınırı", "#ef6c00"))
LAYER_COLOUR = {key: colour for key, _label, colour in PREVIEW_LAYERS}
PREVIEW_RGB = {"fab": "#8d8d8d", "dwgs": "#a05a2c", "hole": "#ffffff", "pad": "#c83c3c", "cmts": "#3a5a9a", "body": "#6eaaff", "silk": "#d8c800", "crt_old": "#c00000", "crt_new": "#c000c0"}


def draw_preview(cv, prims, bb, W, H, pad=14, hidden=()):
    """core.preview_primitives çıktısını tk.Canvas'a çizer (ortak sınır kutusu bb ile iki panel aynı ölçekte olur)."""
    sc = min((W - 2 * pad) / max(bb[2] - bb[0], 1e-3), (H - 2 * pad) / max(bb[3] - bb[1], 1e-3))
    ox, oy = W / 2 - sc * (bb[0] + bb[2]) / 2, H / 2 - sc * (bb[1] + bb[3]) / 2
    P = lambda p: (ox + p[0] * sc, oy + p[1] * sc)                                   # noqa: E731
    tags = prims.get("layers") or {}
    shown = lambda key: [x for x, layer in zip(prims[key], tags.get(key) or [""] * len(prims[key])) if layer not in hidden]
    heavy = len(prims.get("pins", [])) > 150                     # çok bacaklı parça: akıcılık için sade çizim
    for pts, fill, line in shown("polys"):
        if len(pts) > 20:                                        # yuvarlak pad/delik: ekrandaki boyuna yetecek köşe sayısı
            span = (max(x for x, _ in pts) - min(x for x, _ in pts)) * sc
            if heavy or span < 24:
                pts = pts[::max(1, len(pts) // (8 if span < 12 else 16))]
        flat = [c for p in pts for c in P(p)]
        cv.create_polygon(*flat, fill=PREVIEW_RGB.get(fill, "") if fill else "", outline=PREVIEW_RGB.get(line or fill, "#000000"), width=1)
    for a, b, col in shown("lines"):
        cv.create_line(*P(a), *P(b), fill=PREVIEW_RGB[col], width=2)
    for c, rad, col in shown("circles"):
        x, y = P(c)
        cv.create_oval(x - rad * sc, y - rad * sc, x + rad * sc, y + rad * sc, outline=PREVIEW_RGB[col], width=2)
    for centre, size, angle in () if "ref" in hidden else prims.get("refs", []):         # F.Fab referans yazısı, gerçek boyuna göre
        px = int(size * sc)
        if px >= 5:
            cv.create_text(*P(centre), text="REF", fill="#00838f", font=("Segoe UI", -px), angle=angle)
    for centre, label in () if "pads" in hidden else prims.get("texts", []):
        cv.create_text(*P(centre), text=label, fill="#000000", font=("Segoe UI", 8), anchor="n")
    for centre, number, room in () if "pins" in hidden else prims.get("pins", []):
        px = min(24, int(room * sc * 0.6))                      # pad'e sığacak yazı boyu (piksel)
        if px >= 6:
            x, y = P(centre)
            if not (-20 <= x <= W + 20 and -20 <= y <= H + 20):   # görünmeyen numara çizilmez
                continue
            for dx, dy in () if heavy else ((-1, 0), (1, 0), (0, -1), (0, 1)):  # siyah kenar: kırmızı pad ve beyaz delik üstünde okunur
                cv.create_text(x + dx, y + dy, text=number, fill="#000000", font=("Segoe UI", -px, "bold"))
            cv.create_text(x, y, text=number, fill="#ffffff", font=("Segoe UI", -px, "bold"))
    return sc, ox, oy


BIG_WRL = 3_000_000          # bayt: bundan büyük model ana işlemde denetlenir ki silüeti çekirdeklere bölünebilsin


class FootprintChecker:
    """Footprint'leri arka planda denetler; istenen öne alınır. results[ad] = (ad, dosya, metin, analiz) ya da hata metni.
    job=(pdir, paths) verilirse küçükler çekirdeklere dağıtılır (aynı anda birkaç footprint)."""

    def __init__(self, names, analyze, job=None):
        self.names, self.analyze, self.job = list(names), analyze, job
        self.results, self.first, self.stopped = {}, None, False
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    def _next(self, skip=()):
        if self.first is not None and self.first not in self.results and self.first not in skip:
            return self.first
        return next((n for n in self.names if n not in self.results and n not in skip), None)

    def _big(self, name):
        pdir, paths = self.job
        model = footprint_model_file(pdir, name, paths)
        wrl = wrl_of(model) if model else ""
        return bool(wrl) and os.path.isfile(wrl) and os.path.getsize(wrl) > BIG_WRL

    def _run(self):
        if self.job and len(self.names) > 3 and pool.workers() > 1:
            try:
                self._run_parallel()
            except Exception:  # noqa  (havuz bozulursa kalanlar sırayla)
                if self.stopped:                       # pencere kapandı, havuz kapatıldı: hata değil
                    return
                log_error(traceback.format_exc())
                pool.fail()
        while not self.stopped:
            name = self._next()
            if name is None:
                return
            self.check(name)

    def _run_parallel(self):
        self.check(self._next())                       # ilk gösterilecek olan: havuzun açılmasını beklemez
        executor, flying, big = pool.get(), {}, set()
        if executor is None:
            return
        pdir, paths = self.job
        while not self.stopped:
            while len(flying) < pool.workers():
                name = self._next(skip=set(flying.values()) | big)
                if name is None:
                    break
                if self._big(name):
                    big.add(name)
                    continue
                flying[executor.submit(analyze_footprint_file, pdir, name, paths)] = name
            wanted = self.first if self.first in big and self.first not in self.results else None
            local = wanted or (None if flying else next((n for n in self.names if n in big and n not in self.results), None))
            if local:
                self.check(local)
                continue
            if not flying:
                return
            ready, _ = wait(flying, timeout=0.1, return_when=FIRST_COMPLETED)
            for future in ready:
                name = flying.pop(future)
                try:
                    self.results[name] = future.result()
                except BrokenExecutor:
                    raise
                except Exception as e:  # noqa
                    log_error(traceback.format_exc())
                    self.results[name] = f"{name}: {e}"
        for future in flying:
            future.cancel()

    def check(self, name):
        try:
            self.results[name] = self.analyze(name)
        except Exception as e:  # noqa
            log_error(traceback.format_exc())
            self.results[name] = f"{name}: {e}"

    def problem(self, name):
        """None: henüz denetlenmedi; 'agir' | 'uyari' (okunamayan da) | ''."""
        res = self.results.get(name)
        if res is None:
            return None
        if isinstance(res, str):
            return "uyari"
        levels = {lv for lv, _ in footprint_issues(res[3])}
        return "agir" if "agir" in levels else "uyari" if "uyari" in levels else ""


class FootprintReview:
    """Ana pencere ve bağımsız uygulama için ortak davranış. Kullanan sınıf: root, cfg, _fp_paths(), set_status()."""

    folder_button = False                    # bağımsız uygulamada klasör değiştirme düğmesi

    def _place(self, d):
        """Ana pencerenin ortasına; ana pencere gizliyse ekranın ortasına."""
        if self.root.winfo_viewable():
            center_on(d, self.root)
            return
        d.update_idletasks()
        w, h = d.winfo_reqwidth(), d.winfo_reqheight()
        d.geometry(f"+{max(0, (d.winfo_screenwidth() - w) // 2)}+{max(0, (d.winfo_screenheight() - h) // 3)}")

    def _need_shapely(self):
        """Konturlu öneri için shapely; yoksa bir kez kurmayı sorar (oturum başına). Dönüş: var mı."""
        if _shapely():
            return True
        if getattr(self, "_shapely_asked", False):
            return False
        self._shapely_asked = True
        from .gui import ensure_package             # döngüsel içe aktarma olmasın
        ensure_package("shapely", "shapely", "\n(Konturlu courtyard önerileri için. Kurulmazsa öneriler "
                                             "dikdörtgen olur.)")
        if PKG_DIR not in sys.path and os.path.isdir(PKG_DIR):
            sys.path.insert(0, PKG_DIR)
        return bool(_shapely())

    def _density_default(self):
        d = self.cfg.get("crt_density", "orta")
        return d if d in DENSITY_KEYS else "orta"

    def _resolve_model(self, ref, pdir, paths):
        """Kayıt akışıyla aynı çözümleyici."""
        return resolve_model(ref, pdir, paths)

    def maint_courtyard(self, wrl_errors=()):
        paths = self._fp_paths()
        pdir = paths["pretty_dir"]
        if (not pdir or not os.path.isdir(pdir)) and not self.folder_button:
            messagebox.showwarning("Kütüphane bakımı", "Önce Ayarlar → Kütüphaneler'den footprint kütüphanesini seç.")
            return
        self._need_shapely()
        names = list_footprints(pdir) if os.path.isdir(pdir or "") else []
        if not names:
            if not self.folder_button:
                messagebox.showinfo("Footprint denetimi", tr("Footprint bulunamadı.") + "\n" + pdir)
            elif self._fp_empty(pdir) == "folder":              # bağımsız uygulama: ekran yine açılır, durum görünür
                self.change_folder()
            return
        missing = self._missing_wrl(pdir, names, paths)
        cli = step2wrl.find_kicad_cli() if missing else None
        note = "\n".join([tr("WRL üretilemedi:")] + list(wrl_errors)) if wrl_errors else ""
        done, fail, make_wrl = self._review_footprints(names, paths, pdir, len(missing) if cli else 0, note)
        if done or fail:
            msg = tr("{} footprint güncellendi (yedekler: .bak).").format(done)
            self.set_status(msg)
            if fail:
                messagebox.showwarning("Footprint courtyard ve montaj türü", msg + "\n\n" + "\n".join(fail))
            elif not make_wrl:
                messagebox.showinfo("Tamamlandı", msg + "\n\n" + tr("KiCad açıksa footprint kütüphanesini yeniden yükle."))
        if make_wrl == "folder":
            self.change_folder()
        elif make_wrl:
            failed = self._progress_window(
                "3D model", tr("{} STEP modelinden WRL üretiliyor; dosyalar STEP'lerin yanına eklenir.").format(len(missing)),
                "Üret", "WRL üretiliyor", lambda report, stopped: self._make_wrl(missing, cli, report, stopped), True)
            if failed is not None:
                self.maint_courtyard(failed)                    # yeni WRL'lerle yeniden denetle

    def _analyze_footprint(self, pdir, nm, paths):
        """(ad, dosya, metin, analiz)."""
        return analyze_footprint_file(pdir, nm, paths)

    def _review_footprints(self, names, paths, pdir, wrl_count=0, note=""):
        """İnceleme hemen açılır; diğerleri arka planda denetlenir. Değişiklikler hafızada bekler, dosyalara tek seferde yazılır.
        Dönüş: (yazılan, hatalar, WRL üretimi istendi mi)."""
        self._close_fp_window()
        checker = self._fp_checker = FootprintChecker(names, lambda nm: self._analyze_footprint(pdir, nm, paths), (pdir, paths))
        pending = self._fp_pending = {}                         # ad -> (dosya, özgün metin, yeni metin, penceredeki seçimler)
        i, done, fail, make_wrl = 0, 0, [], False
        written = self._fp_written = {}                         # bu oturumda yazılanlar: ad -> yazmadan önceki metin

        def read(fp):
            try:
                with open(fp, encoding="utf-8") as f:
                    return f.read()
            except OSError:
                return None

        def write(name, fp, content):
            if is_kicad_file(fp):
                raise OSError(tr(KICAD_LOCKED))
            backup_footprint(fp)
            with open(fp, "w", encoding="utf-8", newline="\n") as f:
                f.write(content)
        try:
            while True:
                nm = names[i]
                res = checker.results.get(nm)
                if isinstance(res, tuple) and read(res[1]) != res[2]:    # dosya dışarıda (örn. KiCad'de) değişti: yeniden denetle
                    pending.pop(nm, None)                                # eski hâline göre yapılan seçimler geçersiz
                    written.pop(nm, None)
                    checker.check(nm)
                    res = checker.results.get(nm)
                items = [self._fp_item(n) for n in names]
                self._fp_last = None
                if isinstance(res, tuple):
                    _, fp, text, r = res
                    new = self.footprint_change_dialog(
                        f"{nm}  ({i + 1}/{len(names)})", text, r, items, i, note, wrl_count, saved=pending[nm][3] if nm in pending else None,
                        can_undo=nm in pending or nm in written,
                        recheck=lambda t, n=nm: footprint_issues(analyze_footprint_text(t, pdir, n, paths)))
                else:
                    checker.first = nm
                    new = self._fp_waiting(nm, items, i, note, wrl_count)
                if new == "ready":
                    continue
                if self._fp_last:                               # seçimlere dokunulduysa hafızada bekler
                    touched, changed, ui = self._fp_last
                    if touched:
                        if changed != text:
                            pending[nm] = (fp, text, changed, ui)
                        else:
                            pending.pop(nm, None)               # özgün hâline döndürüldü
                if new == "write":                              # Kaydet: yalnız ekrandaki footprint yazılır, yerinde kalınır
                    try:
                        if changed != text:
                            write(nm, fp, changed)
                            written.setdefault(nm, text)
                            done += 1
                            checker.check(nm)
                        pending.pop(nm, None)
                    except Exception as e:  # noqa
                        log_error(traceback.format_exc())
                        messagebox.showwarning("Footprint courtyard ve montaj türü", f"{nm}: {e}", parent=self._fp_win["d"])
                    continue
                if new == "undo":                               # bekleyen seçimler atılır; yoksa bu oturumdaki kayıt geri alınır
                    try:
                        if pending.pop(nm, None) is None and nm in written:
                            write(nm, fp, written.pop(nm))
                            done -= 1
                            checker.check(nm)
                    except Exception as e:  # noqa
                        log_error(traceback.format_exc())
                        messagebox.showwarning("Footprint courtyard ve montaj türü", f"{nm}: {e}", parent=self._fp_win["d"])
                    continue
                if isinstance(new, int):                        # listeden başka footprint seçildi
                    i = new
                    continue
                if new is None or new in ("wrl", "folder"):     # bitir / pencere kapatıldı / WRL / klasör
                    if pending:
                        answer = messagebox.askyesnocancel(
                            "Footprint courtyard ve montaj türü",
                            tr("{} footprint'te kaydedilmemiş değişiklik var. Kaydedilsin mi?").format(len(pending)),
                            parent=self._fp_win["d"] if getattr(self, "_fp_win", None) else self.root)
                        if answer is None:
                            if getattr(self, "_fp_win", None):
                                self._fp_win.pop("stale", None)
                            continue
                        if not answer:
                            pending.clear()
                    make_wrl = new or False                     # istenen sonraki iş: "wrl" | "folder"
                    break
                following = self._fp_next(i, len(names))        # onayla / atla: sıradakine; sonda yerinde kal
                if following is not None:
                    i = following
            for nm, (fp, original, changed, _ui) in pending.items():       # çıkarken "Evet" denen bekleyenler
                if read(fp) != original:
                    fail.append(f"{nm}: " + tr("dosya bu arada dışarıda değişti; üstüne yazılmadı."))
                    continue
                try:
                    write(nm, fp, changed)
                    done += 1
                except Exception as e:  # noqa
                    log_error(traceback.format_exc())
                    fail.append(f"{nm}: {e}")
        finally:
            checker.stopped = True
            self._close_fp_window()
            self._fp_checker = None
            checker.thread.join(2)
            if not getattr(self, "_fp_win", None):              # pencere gerçekten kapandı: alt işlemlerin belleği bırakılır
                pool.shutdown()
        return done, fail, make_wrl

    def _fp_item(self, name):
        """Listedeki satır: (yazı, durum). durum: True ağır, False değil, None henüz denetlenmedi."""
        checker = getattr(self, "_fp_checker", None)
        level = checker.problem(name) if checker else ""
        mark = "● " if name in getattr(self, "_fp_pending", ()) else "✓ " if name in getattr(self, "_fp_written", ()) else \
            "✗ " if checker and isinstance(checker.results.get(name), str) else ""
        return mark + name, None if level is None else level == "agir"

    def _fp_next(self, i, count):
        """Süzgeçte görünen bir sonraki footprint'in sırası."""
        win = getattr(self, "_fp_win", None)
        shown = [int(k) for k in win["listbox"].get_children()] if win else range(count)
        return next((k for k in shown if k > i), None)

    def _fp_visible(self, index, name):
        win = self._fp_win
        query = win["query"].get().strip().lower()
        if query and query not in name.lower():
            return False
        checker = getattr(self, "_fp_checker", None)
        return not (win["only"].get() and checker and checker.problem(name) not in ("agir", "uyari"))

    def _fp_refresh(self):
        """Listeyi denetim durumuna, aramaya ve süzgece göre günceller (arka plan denetimi sürerken de)."""
        win = getattr(self, "_fp_win", None)
        checker = getattr(self, "_fp_checker", None)
        if not win or not checker or not win["d"].winfo_exists():
            return
        tree = win["listbox"]
        shown = []
        for k, name in enumerate(checker.names):
            if tree.exists(str(k)):
                label, heavy = self._fp_item(name)
                tree.item(str(k), text=label, tags=("bekliyor",) if heavy is None else ("agir",) if heavy else ())
                if self._fp_visible(k, name):
                    shown.append(str(k))
        if list(tree.get_children()) != shown:
            tree.set_children("", *shown)
        heavy = sum(checker.problem(n) == "agir" for n in checker.names)
        win["count"].configure(text=tr("{}/{} denetlendi, {} ağır sorunlu").format(len(checker.results), len(checker.names), heavy))

    def _fp_poll(self):
        win = getattr(self, "_fp_win", None)
        checker = getattr(self, "_fp_checker", None)
        if not win or not checker or not win["d"].winfo_exists():
            return
        self._fp_refresh()
        if len(checker.results) < len(checker.names):
            win["d"].after(250, self._fp_poll)

    def _fp_waiting(self, name, items, current, note, wrl_count):
        """Henüz denetlenmemiş (ya da okunamayan) footprint. Dönüş: "ready", int (başka seçim), "wrl" ya da None."""
        win = self._fp_window(items)
        self._fp_fill(win, items, current, note, wrl_count)
        previous = win["body"]
        frm = win["body"] = ttk.Frame(win["holder"], padding=12)
        frm.grid(row=0, column=0, sticky="nsew")
        finished = tk.Frame(frm)
        state = {"out": None}
        ttk.Label(frm, text=name, font=("TkDefaultFont", 10, "bold")).pack(anchor="w")
        checker = self._fp_checker
        res = checker.results.get(name)                       # sonuç bu arada gelmiş olabilir: yalnız metin hatadır
        failed = res if isinstance(res, str) else None
        ttk.Label(frm, text=failed if failed else tr("Denetleniyor…"), foreground="#c00000" if failed else "#555555").pack(anchor="w", pady=8)
        bf = ttk.Frame(frm)
        bf.pack(side="bottom", anchor="e")

        def done(value):
            state["out"] = value
            finished.destroy()
        ttk.Button(bf, text=tr("İşlemi bitir"), command=lambda: done(None)).pack(side="right")
        if failed:
            ttk.Button(bf, text=tr("Atla"), command=lambda: done(self._fp_next(current, len(checker.names)))).pack(side="right", padx=4)
        self._fp_bind(win, current, done, lambda: True)

        def wait_result():
            if not finished.winfo_exists():
                return
            if name in checker.results:
                done("ready")
            else:
                win["d"].after(60, wait_result)
        if not failed:
            win["d"].after(60, wait_result)
        self._fp_show(win, previous)
        self.root.wait_window(finished)
        return state["out"]

    def _fp_pick_folder(self, win, done):
        """Klasör seçimi pencere AÇIKKEN yapılır; vazgeçilirse hiçbir şey değişmez."""
        chosen = filedialog.askdirectory(parent=win["d"], title=tr("Footprint klasörü (.pretty)"), initialdir=self.folder or None)
        if chosen:
            self.folder = chosen
            win["stale"] = True                                 # pencere kapatılmaz, içi yeni klasörle dolar
            done("folder")

    def _fp_empty(self, pdir):
        """Footprint'i olmayan klasör: pencere yine açılır ve nedenini söyler. Dönüş: "folder" (klasör değiştir) ya da None."""
        self._close_fp_window()
        win = self._fp_window([("", False)])
        previous = win["body"]
        frm = win["body"] = ttk.Frame(win["holder"], padding=24)
        frm.grid(row=0, column=0, sticky="nsew")
        finished = tk.Frame(frm)
        state = {"out": None}

        def done(value):
            state["out"] = value
            finished.destroy()
        ttk.Label(frm, text=tr("Bu klasörde footprint yok:"), font=("TkDefaultFont", 11, "bold")).pack(anchor="w")
        ttk.Label(frm, text=pdir or "-", font=("Consolas", 10)).pack(anchor="w", pady=(6, 12))
        ttk.Label(frm, text=tr("Etkin kütüphane henüz boş olabilir. Soldaki 'Klasör...' ile başka bir .pretty klasörü seç."),
                  foreground="#555555").pack(anchor="w")
        bf = ttk.Frame(frm)
        bf.pack(side="bottom", anchor="e")
        ttk.Button(bf, text=tr("Kapat"), command=lambda: done(None)).pack(side="right")
        ttk.Button(bf, text=tr("Klasör..."), command=lambda: self._fp_pick_folder(win, done)).pack(side="right", padx=4)
        if win.get("folder"):
            win["folder"].configure(command=lambda: self._fp_pick_folder(win, done))
        win["d"].protocol("WM_DELETE_WINDOW", lambda: done(None))
        self._fp_show(win, previous)
        self.root.wait_window(finished)
        self._close_fp_window()
        return state["out"]

    def _fp_fill(self, win, items, current, note, wrl_count):
        listbox = win["listbox"]
        if not items:
            return
        for k, (label, heavy) in enumerate(items):              # satırlar yerinde güncellenir: kaydırma konumu korunur
            tags = ("bekliyor",) if heavy is None else ("agir",) if heavy else ()
            if listbox.exists(str(k)):
                listbox.item(str(k), text=label, tags=tags)
            else:
                listbox.insert("", "end", iid=str(k), text=label, tags=tags)
        self._fp_refresh()
        listbox.selection_set(str(current))
        listbox.focus(str(current))                             # ok tuşları buradan devam eder
        if str(current) in listbox.get_children():
            listbox.see(str(current))
        win["note"].configure(text=note)
        if wrl_count:
            win["wrl"].configure(text=tr("Eksik WRL'leri üret ({})").format(wrl_count))
            win["wrl"].pack(side="bottom", fill="x", pady=(6, 0), before=win["tree_box"])

    def _fp_bind(self, win, current, done, may_leave):
        listbox = win["listbox"]

        def jump(_event=None):
            picked = [int(x) for x in listbox.selection()]
            if not picked or picked[0] == current:
                return
            if not may_leave():
                listbox.selection_set(str(current))
                listbox.focus(str(current))
                return
            done(picked[0])
        listbox.bind("<<TreeviewSelect>>", jump)
        win["wrl"].configure(command=lambda: (win.update(stale=True), done("wrl")))      # pencere açık kalır
        if win.get("folder"):
            win["folder"].configure(command=lambda: self._fp_pick_folder(win, done))
        win["d"].bind("<Escape>", lambda e: done(None))
        win["d"].protocol("WM_DELETE_WINDOW", lambda: done(None))

    def _fp_show(self, win, previous):
        d = win["d"]
        if self.folder_button:
            d.title(tr("Footprint courtyard ve montaj türü") + " — " + self.folder)     # hangi kütüphane açık
        if not d.winfo_ismapped():
            self._place(d)
            d.deiconify()
            d.grab_set()
            win["listbox"].focus_set()
        else:
            d.update_idletasks()
            d.grab_set()
        if previous is not None and previous.winfo_exists():
            previous.destroy()
        checker = getattr(self, "_fp_checker", None)
        if win.get("polled") is not checker:
            win["polled"] = checker
            self._fp_poll()

    def _missing_wrl(self, pdir, names, paths):
        """Footprint'lerin kullandığı, WRL'si olmayan STEP modelleri: [(step, hedef wrl)]."""
        todo = {}
        for nm in names:
            try:
                with open(os.path.join(pdir, nm + ".kicad_mod"), encoding="utf-8") as f:
                    g = fp_geometry(f.read())
                m = self._resolve_model(g["models"][0][1], pdir, paths) if g["models"] else ""
            except Exception:  # noqa
                continue
            stem, ext = os.path.splitext(m)
            if ext.lower() in step2wrl.STEP_EXT and not os.path.exists(wrl_of(m)):
                todo[os.path.normcase(m)] = (m, wrl_of(m))
        return list(todo.values())

    def _make_wrl(self, todo, cli, report, stopped):
        """Onaylanan WRL'leri üretir (arka planda çağrılır). Dönüş: hata satırları."""
        failed = []
        for n, (step, target) in enumerate(todo, 1):
            if stopped():
                break
            report(n, len(todo), os.path.basename(step))
            try:
                err = step2wrl.convert(Path(step), Path(target), cli)
            except Exception as e:  # noqa
                err = str(e)
            if err:
                failed.append(f"{os.path.basename(step)}: {err}")
        return failed

    def _progress_widgets(self, parent, verb):
        """Sayaç, dosya adı ve ilerleme çubuğu; dönen show(sıra, toplam, ad) her çağrıda dönen işareti de ilerletir."""
        box = ttk.Frame(parent)
        head = ttk.Label(box)
        head.pack(anchor="w")
        item = ttk.Label(box, foreground="#555555")
        item.pack(anchor="w", pady=(2, 4))
        bar = ttk.Progressbar(box, mode="determinate", length=420)
        bar.pack(fill="x")
        tick = {"n": 0}

        def show(n, total, name):
            tick["n"] += 1
            spin = "|/-\\"[(tick["n"] // 3) % 4]                     # f-string ifadesinde ters bölü Python 3.12'den önce yazılamaz
            head.configure(text=f"{spin}  {tr(verb)}: {n}/{total}")
            item.configure(text=name)
            bar.configure(maximum=max(total, 1), value=n)
        return box, show

    def _progress_window(self, title, intro, start_label, verb, job, autostart=False):
        """Önce açıklama penceresi; başlatınca job(report, stopped) arka planda çalışır, durum aynı pencerede.
        Dönüş: job'un sonucu; vazgeçildi ya da durdurulduysa None."""
        d = tk.Toplevel(self.root)
        d.withdraw()
        d.title(tr(title))
        win = getattr(self, "_fp_win", None)
        if win and win["d"].winfo_exists():
            d.transient(win["d"])
        elif self.root.winfo_viewable():               # bağımsız uygulamada ana pencere gizli: bağlanırsa görünmez
            d.transient(self.root)
        frm = ttk.Frame(d, padding=14)
        frm.pack(fill="both", expand=True)
        ttk.Label(frm, text=intro, justify="left").pack(anchor="w")
        box, show = self._progress_widgets(frm, verb)
        bf = ttk.Frame(frm)
        bf.pack(side="bottom", anchor="e", pady=(12, 0))
        state = {"stop": False, "result": None, "error": None, "at": (0, 0, ""), "thread": None}

        def cancel():
            state["stop"] = True
            d.destroy()

        def work():
            try:
                state["result"] = job(lambda *at: state.update(at=at), lambda: state["stop"])
            except Exception as e:  # noqa
                log_error(traceback.format_exc())
                state["error"] = e

        def poll():
            if state["stop"]:
                return
            show(*state["at"])
            if state["thread"].is_alive():
                d.after(60, poll)
            else:
                d.destroy()

        def start():
            start_btn.pack_forget()
            stop_btn.configure(text=tr("Durdur"))
            box.pack(fill="x", pady=(10, 0))
            state["thread"] = threading.Thread(target=work, daemon=True)
            state["thread"].start()
            poll()
        stop_btn = ttk.Button(bf, text=tr("Vazgeç"), command=cancel)
        stop_btn.pack(side="right")
        start_btn = ttk.Button(bf, text=tr(start_label), command=start)
        start_btn.pack(side="right", padx=4)
        d.protocol("WM_DELETE_WINDOW", cancel)
        d.bind("<Escape>", lambda e: cancel())
        self._place(d)
        d.deiconify()
        d.grab_set()
        if autostart:
            start()
        self.root.wait_window(d)
        if state["error"] is not None:
            messagebox.showwarning(title, str(state["error"]))
            return None
        return None if state["stop"] else state["result"]

    def footprint_change_dialog(self, title, text, r, items=(), current=0, note="", wrl_count=0, saved=None, can_undo=False, recheck=None):
        """Bir footprint'in şimdiki hâli ve önerilen hâli yan yana. Dönüş: yeni metin (onay), aynı metin (atla), None (işlemi bitir), int (items listesinden seçilen sıra)."""
        win = self._fp_window(items)
        d, listbox = win["d"], win["listbox"]
        self._fp_fill(win, items, current, note, wrl_count)
        previous = win["body"]
        frm = win["body"] = ttk.Frame(win["holder"], padding=12)   # yenisi eskisinin üstünde kurulur: boş kare görünmez
        frm.grid(row=0, column=0, sticky="nsew")
        finished = tk.Frame(frm)                                    # yok edilince bu footprint'in işi biter
        head = ttk.Frame(frm)
        head.grid(row=0, column=0, columnspan=2, sticky="w")
        ttk.Label(head, text=title, font=("TkDefaultFont", 10, "bold")).pack(side="left", padx=(0, 10))
        colours = {"agir": "#c62828", "uyari": "#e07b00", "bilgi": "#2f6db5", "ok": "#2e7d32"}
        for level, issue in footprint_issues(r) or [("ok", "Sorun yok")]:       # başlıkla aynı satır: çizimlere yer kalsın
            tk.Label(head, text=tr(issue), bg=colours[level], fg="#ffffff", font=("Segoe UI", 8), padx=6).pack(side="left", padx=2)
        W, H = 420, 340
        frm.columnconfigure(0, weight=1)
        frm.columnconfigure(1, weight=1)
        frm.rowconfigure(2, weight=1)
        canvases = []
        for col, head in enumerate(("Şimdiki", "Öneri")):
            title_row = ttk.Frame(frm)
            title_row.grid(row=1, column=col, sticky="w", pady=(6, 2))
            ttk.Label(title_row, text=tr(head)).pack(side="left")
            if col:
                after_box = ttk.Frame(title_row)                    # öneri uygulanırsa kalan sorunlar
                after_box.pack(side="left", padx=(8, 0))
            if col:
                ttk.Label(frm, text=tr("Tekerlek: yakınlaştır, sağ tuşla sürükle: kaydır, sağ tık: sil, çift tık: sığdır"), foreground="#777777",
                          font=("Segoe UI", 8)).grid(row=1, column=1, sticky="e", padx=(0, 8), pady=(6, 2))
            cv = tk.Canvas(frm, width=W, height=H, background="white", highlightthickness=1, highlightbackground="#bbbbbb")
            cv.grid(row=2, column=col, padx=(0, 8), sticky="nsew")
            canvases.append(cv)
        opts = ttk.Frame(frm)
        opts.grid(row=3, column=0, columnspan=2, sticky="w", pady=(6, 0))
        has_prop = bool(r.get("props"))                         # yoğunluk her footprint'te seçilebilir
        density_radios = []
        sel = tk.StringVar(value=self._density_default() if has_prop and r["status"] != "ok" else "")     # courtyard yeterliyse varsayılan: koru
        if has_prop:
            ttk.Label(opts, text=tr("Kart yoğunluğu")).pack(side="left", padx=(0, 10))
            ttk.Radiobutton(opts, text=tr("Mevcut courtyard'ı koru"), value="", variable=sel).pack(side="left")
            for key, label, _kind, _ in DENSITIES:
                if key in r["props"]:
                    density_radios.append(ttk.Radiobutton(opts, text=tr(label), value=key, variable=sel))
                    density_radios[-1].pack(side="left", padx=(10, 0))
        file_attr = r["geo"]["attr"] or []
        chosen = (r["attr_new"].split() if r["attr_new"] else file_attr)
        box = ttk.LabelFrame(frm, text=tr("Öznitelikler"), padding=(10, 4))
        box.grid(row=5, column=0, columnspan=2, sticky="ew", pady=(8, 0))
        kinds = {tr("SMD"): "smd", tr("Through hole"): "through_hole", tr("Belirtilmemiş"): ""}
        kind_now = next((x for x in chosen if x in ATTR_TYPES), "")
        v_kind = tk.StringVar(value=next(k for k, v in kinds.items() if v == kind_now))
        ttk.Label(box, text=tr("Bileşen türü:")).grid(row=0, column=0, sticky="w")
        ttk.Combobox(box, textvariable=v_kind, values=list(kinds), state="readonly", width=16).grid(row=0, column=1, sticky="w", padx=6)
        note = tr("Dosyada: {}").format(" ".join(file_attr) or tr("yok"))
        ttk.Label(box, text=note, foreground="#555555").grid(row=0, column=2, sticky="w", padx=(10, 0))
        v_flags = {}
        for i, (name, label) in enumerate(zip(ATTR_FLAG_NAMES, (
                "Yalnız kartta (şemada yok)", "Konum dosyasına alma", "BOM'a alma", "Courtyard zorunluluğu yok", "Dizilmeyecek (DNP)"))):
            v_flags[name] = tk.BooleanVar(value=name in file_attr)
            ttk.Checkbutton(box, text=tr(label), variable=v_flags[name]).grid(row=1 + i // 3, column=i % 3, sticky="w", padx=(0, 12))

        def attr_value():
            return compose_attr(kinds[v_kind.get()], [n for n, v in v_flags.items() if v.get()], file_attr)
        v_draw = tk.BooleanVar(value=bool(r.get("draw_why")))
        if r.get("model_geo") is not None:
            ttk.Checkbutton(frm, variable=v_draw, command=lambda: state.update(draw_user=True), text=tr("Silkscreen ve yorum katmanını 3D modelden yenile (mevcut çizgiler silinir)")
                            ).grid(row=6, column=0, columnspan=2, sticky="w", pady=(4, 0))
        elif r.get("silk_prop"):
            ttk.Checkbutton(frm, variable=v_draw, command=lambda: state.update(draw_user=True), text=tr("Silkscreen'i yeniden çiz (mevcut çizgiler silinir)")
                            ).grid(row=6, column=0, columnspan=2, sticky="w", pady=(4, 0))
        else:                                                   # öneri yoksa nedeni yazılır; kutu sessizce kaybolmaz
            why = tr(r.get("model_note") or "3D model tanımlı değil")
            ttk.Label(frm, foreground="#8a4b00", text=tr("Silkscreen ve yorum katmanı önerisi yok: {}").format(why)
                      ).grid(row=6, column=0, columnspan=2, sticky="w", pady=(4, 0))
        shift = r.get("shift")
        v_shift = tk.BooleanVar(value=bool(shift))
        if shift:
            what = tr("kaydırma {} / {} mm").format(f"{shift['dx']:+.2f}", f"{shift['dy']:+.2f}") + (", " + tr("döndürme") if shift["turned"] else "")
            ttk.Checkbutton(frm, variable=v_shift, text=tr("3D model yerleşimini düzelt") + f" ({what}); " + tr("turuncu kesik çizgi modelin yeri")
                            ).grid(row=9, column=0, columnspan=2, sticky="w", pady=(4, 0))

        def base():
            """Önerinin üzerine kurulduğu metin ve analiz: yerleşim düzeltmesi işaretliyse düzeltilmiş olanlar."""
            return (shift["text"], shift["r"]) if shift and v_shift.get() else (text, r)
        original = read_marks(text)
        marks = [dict(m) for m in original]
        state = {"new": text, "out": None, "sel": None, "armed": None, "drag": None, "view": None, "base_view": None, "tf": None, "zoom": None, "tfs": {}}
        tools = ttk.LabelFrame(frm, text=tr("Silkscreen işaretleri (sağdaki çizime tıkla, sürükle; köşesinden boyutlandır)"), padding=(10, 4))
        tools.grid(row=7, column=0, columnspan=2, sticky="ew", pady=(8, 0))
        v_tool, v_size, v_angle = tk.StringVar(value=""), tk.StringVar(value="1.0"), tk.StringVar(value="0")
        ttk.Label(tools, text=tr("Ekle:")).pack(side="left")
        for kind, label in zip(MARK_KINDS, ("●", "+", "−", "▶", "➜")):
            ttk.Radiobutton(tools, text=label, value=kind, variable=v_tool, style="Toolbutton", width=3).pack(side="left", padx=1)
        ttk.Label(tools, text=tr("Genişlik (mm):")).pack(side="left", padx=(12, 2))
        size_box = ttk.Spinbox(tools, textvariable=v_size, from_=0.2, to=20, increment=0.1, width=6)
        size_box.pack(side="left")
        ttk.Label(tools, text=tr("Döndür:")).pack(side="left", padx=(10, 2))
        ttk.Combobox(tools, textvariable=v_angle, values=("0", "90", "180", "270"), width=4, state="readonly").pack(side="left")
        ttk.Button(tools, text=tr("Sil"), command=lambda: remove()).pack(side="left", padx=(10, 2))
        ttk.Button(tools, text=tr("Hepsini temizle"), command=lambda: clear()).pack(side="left")
        warn = ttk.Label(frm, foreground="#c00000")
        warn.grid(row=8, column=0, columnspan=2, sticky="w")

        hidden = {k for k in self.cfg.get("fp_hidden_layers", []) if k in LAYER_COLOUR}
        legend = ttk.Frame(frm)
        legend.grid(row=2, column=2, sticky="n", padx=(4, 0))
        ttk.Label(legend, text=tr("Katmanlar"), font=("TkDefaultFont", 9, "bold")).grid(row=0, column=0, columnspan=2, sticky="w")
        v_layers = {}

        def layers_changed():
            hidden.clear()
            hidden.update(k for k, v in v_layers.items() if not v.get())
            self.cfg["fp_hidden_layers"] = sorted(hidden)
            try:
                save_config(self.cfg)
            except OSError:
                pass
            paint()

        def show_layers(visible):
            for k, v in v_layers.items():
                v.set(k in visible)
            layers_changed()

        def solo(key):
            """Renge tık: yalnız o katman; yeniden tıklanınca hepsi."""
            alone = [k for k, v in v_layers.items() if v.get()] == [key]
            show_layers(set(v_layers) if alone else {key})
        for row, (key, label, colour) in enumerate(PREVIEW_LAYERS, 1):
            v_layers[key] = tk.BooleanVar(value=key not in hidden)
            swatch = tk.Frame(legend, width=14, height=14, background=colour, cursor="hand2")
            swatch.grid(row=row, column=0, padx=(0, 4))
            swatch.bind("<Button-1>", lambda _e, k=key: solo(k))
            ttk.Checkbutton(legend, text=tr(label), variable=v_layers[key], command=layers_changed).grid(row=row, column=1, sticky="w")
        ttk.Button(legend, text=tr("Hepsi"), command=lambda: show_layers(set(v_layers))).grid(row=len(PREVIEW_LAYERS) + 1, column=0, columnspan=2,
                                                                                         sticky="ew", pady=(6, 2))
        ttk.Button(legend, text=tr("Hiçbiri"), command=lambda: show_layers(set())).grid(row=len(PREVIEW_LAYERS) + 2, column=0, columnspan=2, sticky="ew")
        shapes = selectable_shapes(text)

        def visible(items):
            """Gizli katmandaki şekiller seçilemez."""
            return [sh for sh in items if sh.get("layer") not in hidden]
        picked, copies = set(), {}                              # soldaki seçim; öneriye kopyalanacaklar {şekil: katman}
        pick_bar = ttk.LabelFrame(frm, text=tr("Kopyala / yapıştır: sağ tık ya da Ctrl+C, Ctrl+V; soldan seç (tık, Shift+tık, kutu)"), padding=(10, 4))
        pick_bar.grid(row=4, column=0, columnspan=2, sticky="ew", pady=(6, 0))
        pick_count = ttk.Label(pick_bar, width=26)
        pick_count.pack(side="left")
        drag_box = {"start": None}
        group_of, moved = {}, {}                                # kopya -> grup; grup -> [dx, dy, ölçek, açı]
        mover = ttk.Frame(pick_bar)
        v_gx, v_gy, v_gs, v_ga = tk.StringVar(), tk.StringVar(), tk.StringVar(), tk.StringVar()

        clip = []                                               # panodaki şekiller (shape_snapshot)
        source = {}                                             # kopya numarası -> panodan alınan şekil
        rpick = set()                                           # sağdaki çizimde seçili dosya şekilleri (shape_key)
        shown = {"key": None, "text": "", "shapes": []}

        def right_shapes():
            """Öneri çizimindeki seçilebilir şekiller (içerik değişmedikçe yeniden okunmaz)."""
            key = (id(state["new"]), frozenset(deleted))
            if shown["key"] != key:
                t = strip_marks(delete_shapes(state["new"], deleted))
                shown.update(key=key, text=t, shapes=selectable_shapes(t))
            return [sh for sh in shown["shapes"] if sh["layer"] not in hidden]

        def right_hit(x, y, reach):
            items = right_shapes()
            hit = shape_hit(items, x, y, reach)
            return None if hit is None else items[hit]

        def delete_picked():
            deleted.update(rpick)
            rpick.clear()
            redraw()

        def copy_selected():
            """Soldaki seçimi, yoksa sağda seçili şekilleri ya da yapıştırılmış grubu panoya alır."""
            if picked:
                got = [shape_snapshot(text, shapes[k]) for k in sorted(picked)]
            elif rpick:
                got = [shape_snapshot(shown["text"], sh) for sh in right_shapes() if shape_key(sh) in rpick]
            else:
                got = [source[c] for c, g in sorted(group_of.items()) if g == state.get("grp")]
            if got:
                clip[:] = got
                paint()

        def paste(layer=None, at=None):
            """Panodakileri öneriye koyar. layer yoksa özgün katman; at (mm) verilirse grubun merkezi oraya, yoksa aynı yere."""
            if not clip:
                return
            gid = max(group_of.values(), default=0) + 1
            for item in clip:                                   # birlikte yapıştırılanlar birlikte taşınır
                cid = max(source, default=0) + 1
                source[cid] = item
                own = item["layer"]
                copies[cid] = layer or (own if own in COPY_LAYERS else COPY_LAYERS[0])
                group_of[cid] = gid
            moved[gid] = [0.0, 0.0, 1.0, 0]
            if at:
                cx, cy = centre(gid)
                moved[gid][0], moved[gid][1] = round(at[0] - cx, 3), round(at[1] - cy, 3)
            picked.clear()
            rpick.clear()
            select(None)
            select_group(gid)
            paint()

        def paste_menu(menu, at=None):
            sub_menu = tk.Menu(menu, tearoff=0)
            for layer in COPY_LAYERS:
                sub_menu.add_command(label=layer, command=lambda l=layer: paste(l, at))
            menu.add_cascade(label=tr("Yapıştır"), menu=sub_menu, state="normal" if clip else "disabled")

        def pointer_mm():
            """İmleç sağdaki çizimin üstündeyse footprint koordinatı, değilse None."""
            cv = canvases[1]
            x, y = cv.winfo_pointerx() - cv.winfo_rootx(), cv.winfo_pointery() - cv.winfo_rooty()
            if not (0 <= x < cv.winfo_width() and 0 <= y < cv.winfo_height()):
                return None
            sc, ox, oy = state["tfs"][str(cv)]
            return (x - ox) / sc, (y - oy) / sc

        def key_copy(event):
            if event.widget.winfo_class() not in ("TEntry", "TSpinbox", "Entry"):
                copy_selected()

        def key_paste(event):
            if event.widget.winfo_class() not in ("TEntry", "TSpinbox", "Entry"):
                paste(at=pointer_mm())
        for sequence, handler in (("<Control-c>", key_copy), ("<Control-C>", key_copy), ("<Control-v>", key_paste), ("<Control-V>", key_paste)):
            d.bind(sequence, handler)

        def centre(gid):
            """Grubun özgün yerindeki merkezi."""
            pts = [p for c, g in group_of.items() if g == gid for p in source[c]["pts"]]
            return ((min(x for x, _ in pts) + max(x for x, _ in pts)) / 2, (min(y for _, y in pts) + max(y for _, y in pts)) / 2)

        def move_of(k):
            gid = group_of.get(k)
            return None if gid is None else (*moved[gid], *centre(gid))

        def all_moves():
            return {k: move_of(k) for k in copies}

        def group_box(gid):
            pts = [p for c, g in group_of.items() if g == gid for p in move_points(source[c]["pts"], move_of(c))]
            return min(x for x, _ in pts), min(y for _, y in pts), max(x for x, _ in pts), max(y for _, y in pts)

        def select_group(gid):
            state["grp"] = None                                 # alanlar doldurulurken geri yazılmasın
            if gid is not None:
                (cx, cy), (dx, dy, sc_, ang) = centre(gid), moved[gid]
                v_gx.set(f"{cx + dx:.2f}")
                v_gy.set(f"{cy + dy:.2f}")
                v_gs.set(f"{sc_ * 100:.0f}")
                v_ga.set(str(ang))
                state["sel"] = None
            else:
                for var in (v_gx, v_gy, v_gs, v_ga):
                    var.set("")
            enable_mover(gid is not None)
            state["grp"] = gid

        def enable_mover(on):
            """Alanlar hep görünür; seçili kopya yokken gri."""
            for w in mover.winfo_children():
                if w.winfo_class() in ("TEntry", "TButton"):
                    w.state(["!disabled"] if on else ["disabled"])
                elif w.winfo_class() == "TCombobox":
                    w.state(["!disabled", "readonly"] if on else ["disabled"])
                else:
                    w.configure(foreground="" if on else "#999999")

        def typed(*_):
            gid = state.get("grp")
            if gid is None or state["drag"]:
                return
            try:
                x, y, pct = (float(v.get().replace(",", ".")) for v in (v_gx, v_gy, v_gs))
            except ValueError:
                return
            cx, cy = centre(gid)
            new = [round(x - cx, 3), round(y - cy, 3), min(20.0, max(0.05, pct / 100)), int(v_ga.get())]
            if new != moved[gid]:
                moved[gid] = new
                paint()

        def drop_group(gid):
            for k in [k for k, g in group_of.items() if g == gid]:
                copies.pop(k, None)
                group_of.pop(k)
                source.pop(k, None)
            moved.pop(gid, None)
            select_group(None)
            paint()

        def drop_copies():
            copies.clear()
            source.clear()
            group_of.clear()
            moved.clear()
            select_group(None)
            paint()
        ttk.Label(mover, text=tr("Seçili kopya:")).pack(side="left")
        for label, var, width in (("X", v_gx, 7), ("Y", v_gy, 7), (tr("Ölçek %"), v_gs, 5)):
            ttk.Label(mover, text=label).pack(side="left", padx=(8, 2))
            ttk.Entry(mover, textvariable=var, width=width).pack(side="left")
            var.trace_add("write", typed)
        ttk.Label(mover, text=tr("Döndür:")).pack(side="left", padx=(8, 2))
        ttk.Combobox(mover, textvariable=v_ga, values=("0", "90", "180", "270"), width=4, state="readonly").pack(side="left")
        v_ga.trace_add("write", typed)
        ttk.Button(mover, text=tr("Sil"), command=lambda: drop_group(state["grp"])).pack(side="left", padx=(10, 0))
        mover.pack(side="bottom", anchor="w", pady=(4, 0), before=pick_count)
        enable_mover(False)

        def copy_hit(x, y, reach):
            """Sağdaki çizimde (x, y) altındaki kopyanın grubu ya da None."""
            keys = list(copies)
            now = [{"pts": move_points(source[k]["pts"], move_of(k))} for k in keys]
            hit = shape_hit(now, x, y, reach)
            return None if hit is None else group_of[keys[hit]]

        def left_press(event):
            drag_box["start"] = (event.x, event.y)

        def left_motion(event):
            if drag_box["start"]:
                canvases[0].delete("box")
                canvases[0].create_rectangle(*drag_box["start"], event.x, event.y, outline="#1565c0", dash=(3, 2), tags="box")

        def left_release(event):
            start, drag_box["start"] = drag_box["start"], None
            if not start or not state["tf"]:
                return
            sc, ox, oy = state["tfs"][str(canvases[0])]
            to_mm = lambda x, y: ((x - ox) / sc, (y - oy) / sc)
            rpick.clear()
            if abs(event.x - start[0]) + abs(event.y - start[1]) < 6:         # tık: şekli seç / seçimden çıkar
                keys = [k for k, sh in enumerate(shapes) if sh["layer"] not in hidden]
                k = shape_hit([shapes[i] for i in keys], *to_mm(event.x, event.y), 6 / sc)
                if k is not None:
                    if event.state & 0x0001:                              # Shift: seçime ekle / çıkar
                        picked.symmetric_difference_update({keys[k]})
                    else:
                        picked.clear()
                        picked.add(keys[k])
                elif not event.state & 0x0001:
                    picked.clear()
            else:
                picked.update(k for k in shapes_in_box(shapes, *to_mm(*start), *to_mm(event.x, event.y)) if shapes[k]["layer"] not in hidden)
            paint()
        canvases[0].bind("<ButtonPress-1>", left_press)
        canvases[0].bind("<B1-Motion>", left_motion)
        canvases[0].bind("<ButtonRelease-1>", left_release)

        def left_context(event):
            start = pan.pop("from", None)
            if not start or abs(event.x - start[0]) + abs(event.y - start[1]) > 4:
                return                                          # sağ tuşla sürükleme kaydırmadır
            sc, ox, oy = state["tfs"][str(canvases[0])]
            keys = [k for k, sh in enumerate(shapes) if sh["layer"] not in hidden]
            hit = shape_hit([shapes[i] for i in keys], (event.x - ox) / sc, (event.y - oy) / sc, 6 / sc)
            if hit is not None and keys[hit] not in picked:
                picked.clear()
                picked.add(keys[hit])
                paint()
            menu = tk.Menu(d, tearoff=0)
            menu.add_command(label=tr("Kopyala") + "   (Ctrl+C)", command=copy_selected, state="normal" if picked else "disabled")
            paste_menu(menu)                                    # sol dosyanın şimdiki hâli: yapışan şekil sağda, aynı yere gelir
            menu.tk_popup(event.x_root, event.y_root)
        canvases[0].bind("<ButtonRelease-3>", left_context)

        pan = {"at": None}

        def settle():
            """Hareket durunca bir kez keskin yeniden çizim (yazılar ve çizgiler yeni ölçeğe göre)."""
            if state.get("settle"):
                d.after_cancel(state["settle"])

            def sharp():
                state["settle"] = None
                if canvases[0].winfo_exists():
                    paint()
            state["settle"] = d.after(250, sharp)

        def zoom(event, factor):
            """İmlecin altındaki nokta yerinde kalır; iki çizim birlikte yakınlaşır (işaretler aynı ölçekle)."""
            if not state["tf"]:
                return "break"
            sc, ox, oy = state["tfs"][str(event.widget)]
            x, y = (event.x - ox) / sc, (event.y - oy) / sc
            b = state["zoom"] or state["view"]
            new = (x + (b[0] - x) * factor, y + (b[1] - y) * factor, x + (b[2] - x) * factor, y + (b[3] - y) * factor)
            if 0.5 <= max(new[2] - new[0], new[3] - new[1]) <= 2000:
                state["zoom"] = new
                k = 1 / factor
                for cv in canvases:
                    csc, cox, coy = state["tfs"][str(cv)]
                    cv.scale("all", event.x, event.y, k, k)
                    state["tfs"][str(cv)] = (csc * k, event.x + (cox - event.x) * k, event.y + (coy - event.y) * k)
                state["tf"] = state["tfs"][str(canvases[1])]
                settle()
            return "break"

        def pan_start(event):
            pan["at"] = pan["from"] = (event.x, event.y)

        def context(event):
            """Sağdaki çizimde şekle ya da işarete sağ tık (sürüklemeden): Sil."""
            start = pan.pop("from", None)
            if not start or abs(event.x - start[0]) + abs(event.y - start[1]) > 4:
                return
            sc, ox, oy = state["tfs"][str(canvases[1])]
            x, y = (event.x - ox) / sc, (event.y - oy) / sc
            mark = next((k for k in range(len(marks) - 1, -1, -1)
                         if abs(x - marks[k]["x"]) <= marks[k]["size"] / 2 and abs(y - marks[k]["y"]) <= marks[k]["size"] / 2), None)
            group = None if mark is not None else copy_hit(x, y, 6 / sc)
            shape = None if mark is not None or group is not None else right_hit(x, y, 6 / sc)
            menu = tk.Menu(d, tearoff=0)
            if mark is not None:
                menu.add_command(label=tr("Sil"), command=lambda: (marks.pop(mark), select(None), paint()))
            elif group is not None:
                select(None)
                select_group(group)
                paint()
                menu.add_command(label=tr("Kopyala") + "   (Ctrl+C)", command=copy_selected)
                menu.add_command(label=tr("Sil") + "   (Del)", command=lambda: drop_group(group))
            elif shape is not None or rpick:
                if shape is not None and shape_key(shape) not in rpick:
                    rpick.clear()
                    rpick.add(shape_key(shape))
                picked.clear()
                select(None)
                select_group(None)
                paint()
                menu.add_command(label=tr("Kopyala") + "   (Ctrl+C)", command=copy_selected)
                menu.add_command(label=tr("Sil") + "   (Del)", command=delete_picked)
            if deleted:
                menu.add_command(label=tr("Silinenleri geri getir"), command=lambda: (deleted.clear(), redraw()))
            paste_menu(menu, (x, y))
            menu.tk_popup(event.x_root, event.y_root)

        def pan_move(event):
            if not pan["at"] or not state["tf"]:
                return
            sc = state["tf"][0]
            dx, dy = (event.x - pan["at"][0]) / sc, (event.y - pan["at"][1]) / sc
            b = state["zoom"] or state["view"]
            state["zoom"] = (b[0] - dx, b[1] - dy, b[2] - dx, b[3] - dy)
            px, py = event.x - pan["at"][0], event.y - pan["at"][1]
            pan["at"] = (event.x, event.y)
            for cv in canvases:
                csc, cox, coy = state["tfs"][str(cv)]
                cv.move("all", px, py)
                state["tfs"][str(cv)] = (csc, cox + px, coy + py)
            state["tf"] = state["tfs"][str(canvases[1])]
            settle()

        def fit(_event=None):
            state["zoom"] = None
            paint()
        for cv in canvases:
            cv.bind("<MouseWheel>", lambda e: zoom(e, 0.8 if e.delta > 0 else 1.25))
            cv.bind("<Button-4>", lambda e: zoom(e, 0.8))                # Linux tekerleği
            cv.bind("<Button-5>", lambda e: zoom(e, 1.25))
            for button in (2, 3):
                cv.bind(f"<ButtonPress-{button}>", pan_start)
                cv.bind(f"<B{button}-Motion>", pan_move)
            cv.bind("<Double-Button-1>", fit, add="+")
        canvases[1].bind("<ButtonRelease-3>", context)

        def size_value():
            try:
                return min(20.0, max(0.2, float(v_size.get().replace(",", "."))))
            except ValueError:
                return 1.0

        deleted = set()                                         # sağ tıkla silinen şekiller

        def result():
            return set_marks(copy_shapes(delete_shapes(state["new"], deleted), text, copies, all_moves(), source), marks)

        def review_silk(*_):
            """Courtyard değişti: silkscreen yeni courtyard'ın dışında kalıyorsa yeniden çizim işaretlenir. Kullanıcı kutuya bir kez
            dokunduysa seçimi değiştirilmez."""
            if state.get("draw_user") or not (r.get("model_geo") is not None or r.get("silk_prop")):
                return
            outside = bool(sel.get()) and silk_outside_courtyard(apply_footprint_changes(text, r, sel.get(), attr_value(), False))
            want = bool(r.get("draw_why")) or outside
            if v_draw.get() != want:
                v_draw.set(want)

        def paint():
            """Yalnız çizim (sürüklerken hızlı): iki görünüm aynı ölçekte, sağda işaretler üstte."""
            if state.get("left_view") is None:
                state["left_view"] = footprint_view(text)         # dosya değişmez: bir kez okunur
            left, right = state["left_view"], state["base_view"]
            views = (left, right)
            pts = [p for v in views for poly in v["polys"] for p in poly[0]]
            pts += [p for v in views for ln in v["lines"] for p in ln[:2]]
            pts += [(c[0] + k * rad, c[1] + k * rad) for v in views for c, rad, _ in v["circles"] for k in (-1, 1)]
            if not pts:
                return
            xs, ys = [p[0] for p in pts], [p[1] for p in pts]
            if state["drag"] is None or state["view"] is None:          # sürüklerken ölçek sabit kalır
                state["view"] = (min(xs) - 1, min(ys) - 1, max(xs) + 1, max(ys) + 1)
            sizes = tuple((max(cv.winfo_width(), W), max(cv.winfo_height(), H)) for cv in canvases)
            key = (id(right), frozenset(hidden), state["zoom"] or state["view"], sizes)
            if key != state.get("drawn"):                         # çizim ancak içerik, görünüm ya da boyut değişince yeniden kurulur
                for cv, view, (w, h) in zip(canvases, views, sizes):
                    cv.delete("all")
                    state["tfs"][str(cv)] = draw_preview(cv, view, state["zoom"] or state["view"], w, h, hidden=hidden)
                state["drawn"] = key
            for cv in canvases:
                cv.delete("ov")                                  # üstteki seçim, kopya ve işaretler her seferinde
            state["tf"] = sc, ox, oy = state["tfs"][str(canvases[1])]
            line = lambda cv, pts, **kw: cv.create_line(*[c for x, y in pts for c in (ox + x * sc, oy + y * sc)], tags="ov", **kw)
            lsc, lox, loy = state["tfs"][str(canvases[0])]
            left_line = lambda pts, **kw: canvases[0].create_line(*[c for x, y in pts for c in (lox + x * lsc, loy + y * lsc)], tags="ov", **kw)
            for k in picked:
                left_line(shapes[k]["pts"], fill="#1565c0", width=3, dash=(4, 2))
            if rpick:
                for sh in right_shapes():
                    if shape_key(sh) in rpick:
                        line(canvases[1], sh["pts"], fill="#1565c0", width=3, dash=(4, 2))
            for k, layer in copies.items():                      # yapıştırılanlar öneride, hedef katmanın renginde
                if layer not in hidden:
                    line(canvases[1], move_points(source[k]["pts"], move_of(k)), fill=LAYER_COLOUR.get(layer, "#808080"), width=2)
            if state.get("grp") is not None:                     # seçili kopya grubu: çerçeve ve köşe tutamacı
                x0, y0, x1, y1 = group_box(state["grp"])
                canvases[1].create_rectangle(ox + x0 * sc - 3, oy + y0 * sc - 3, ox + x1 * sc + 3, oy + y1 * sc + 3, outline="#000000", dash=(3, 2), tags="ov")
                hx, hy = ox + x1 * sc + 3, oy + y1 * sc + 3
                canvases[1].create_rectangle(hx - 4, hy - 4, hx + 4, hy + 4, fill="#000000", tags="ov")
            pick_count.configure(text=tr("{} seçili, {} yapıştırıldı").format(len(picked) + len(rpick), len(copies)))
            cv = canvases[1]
            pin1 = pin1_mark(text, marks, r["geo"])
            if pin1 and "F.Fab" not in hidden:                   # F.Fab kopyası: silkscreen işaretinin altında mavi kenar
                flat = [c for x, y in mark_polygon(pin1) for c in (ox + x * sc, oy + y * sc)]
                cv.create_polygon(*flat, fill="", outline=PREVIEW_RGB["body"], width=5, tags="ov")
            for i, m in enumerate(marks if "F.SilkS" not in hidden else ()):
                flat = [c for x, y in mark_polygon(m) for c in (ox + x * sc, oy + y * sc)]
                cv.create_polygon(*flat, fill=PREVIEW_RGB["silk"], outline="#000000" if i == state["sel"] else PREVIEW_RGB["silk"], tags="ov")
            if state["sel"] is not None:
                m = marks[state["sel"]]
                x0, y0 = ox + (m["x"] - m["size"] / 2) * sc, oy + (m["y"] - m["size"] / 2) * sc
                x1, y1 = ox + (m["x"] + m["size"] / 2) * sc, oy + (m["y"] + m["size"] / 2) * sc
                cv.create_rectangle(x0, y0, x1, y1, outline="#000000", dash=(3, 2), tags="ov")
                cv.create_rectangle(x1 - 4, y1 - 4, x1 + 4, y1 + 4, fill="#000000", tags="ov")
            if shift and "model" not in hidden:                  # modelin yeri: solda dosyadaki, sağda seçilen
                for cv, box in ((canvases[0], r.get("model_bb")), (canvases[1], base()[1].get("model_bb"))):
                    if box:
                        csc, cox, coy = state["tfs"][str(cv)]
                        cv.create_rectangle(cox + box[0] * csc, coy + box[1] * csc, cox + box[2] * csc, coy + box[3] * csc,
                                            outline="#ef6c00", width=2, dash=(5, 3), tags="ov")
            if not state["drag"]:
                status()

        later = {"timer": None, "wanted": None, "running": False, "done": {}}

        def chips(issues):
            for w in after_box.winfo_children():
                w.destroy()
            if issues is None:
                ttk.Label(after_box, text=tr("denetleniyor…"), foreground="#777777", font=("Segoe UI", 8)).pack(side="left")
                return
            for level, issue in issues or [("ok", "Sorun yok")]:
                tk.Label(after_box, text=tr(issue), bg=colours[level], fg="#ffffff", font=("Segoe UI", 8), padx=6).pack(side="left", padx=2)

        def check_after():
            """Öneri metnini arka planda yeniden denetler (büyük modelde saniyeler sürebilir; pencere beklemez)."""
            later["timer"] = None
            if not after_box.winfo_exists() or later["running"]:
                return
            wanted = later["wanted"]
            if wanted == text:
                chips(footprint_issues(r))
                return
            if wanted in later["done"]:
                chips(later["done"][wanted])
                return
            later["running"] = True
            box = []

            def work():
                try:
                    box.append(recheck(wanted))
                except Exception:  # noqa
                    log_error(traceback.format_exc())
                    box.append([("uyari", "denetlenemedi")])
            thread = threading.Thread(target=work, daemon=True)
            thread.start()

            def wait_result():
                if not after_box.winfo_exists():
                    return
                if thread.is_alive():
                    d.after(80, wait_result)
                    return
                later["running"] = False
                later["done"][wanted] = box[0]
                check_after()
            wait_result()

        def schedule_after(new_text):
            if recheck is None:
                return
            later["wanted"] = new_text
            chips(None)
            if later["timer"]:
                d.after_cancel(later["timer"])
            later["timer"] = d.after(500, check_after)                 # art arda değişiklikte yalnız sonuncusu

        def status():
            """Uyarılar ve düğme durumları. Dosyayı okuyan hesaplar yalnız içerik değişince (kaydırma ve yakınlaştırmada değil)."""
            key = repr((id(state["base_view"]), marks, sorted(copies.items()), sorted(moved.items()), sorted(deleted), v_draw.get()))
            if key == state.get("status_key"):
                return
            state["status_key"] = key
            schedule_after(result())
            bad = marks_touch_pads(text, marks)
            notes = [tr("{} işaret pad'in üzerinde ya da çok yakınında; silkscreen pad'e basılmamalı.").format(len(bad))] if bad else []
            near = copies_near_pads(text, [move_points(source[k]["pts"], move_of(k)) for k, layer in copies.items() if layer == "F.SilkS"])
            if near:
                notes.append(tr("{} kopya pad'in üzerinde ya da çok yakınında.").format(near))
            had = any(sh["layer"] == "F.SilkS" for sh in selectable_shapes(text))
            if had and v_draw.get() and not any(sh["layer"] == "F.SilkS" for sh in selectable_shapes(result())):
                notes.append(tr("Bu parçada pad'lerin çevresinde silkscreen'e yer yok: yenileme eski çizgileri siler, yenisini çizmez. "
                                "Korumak için kutuyu kaldır ya da soldan kopyala."))
            warn.configure(text="\n".join(notes), wraplength=800)
            apply_btn.state(["disabled"] if result() == text else ["!disabled"])
            if state.get("start") is not None:
                touched = (state["new"], marks, copies, deleted, moved) != state["start"]
                undo_btn.state(["!disabled"] if can_undo or touched else ["disabled"])

        def redraw(*_):
            """Seçenek değişti: yeni metin ve sağ görünüm yeniden hesaplanır."""
            state["new"] = apply_footprint_changes(*base(), sel.get() or None, attr_value(), v_draw.get())
            state["base_view"] = footprint_view(strip_marks(delete_shapes(state["new"], deleted)), new=True)     # işaretler üstte ayrıca
            state["view"] = None
            paint()

        def mm(event):
            sc, ox, oy = state["tf"]
            return (event.x - ox) / sc, (event.y - oy) / sc

        def snap(v):
            return round(round(v / 0.05) * 0.05, 3)

        def select(i):
            state["sel"] = i
            if i is not None:
                v_size.set(f"{marks[i]['size']:g}")
                v_angle.set(str(marks[i]["angle"]))

        def press(event):
            if not state["tf"]:
                return
            x, y = mm(event)
            i = state["sel"]
            gid = state.get("grp")
            if gid is not None:                                          # kopya grubunun köşe tutamacı
                x0, y0, x1, y1 = group_box(gid)
                if abs(x - x1) <= 9 / state["tf"][0] and abs(y - y1) <= 9 / state["tf"][0]:
                    gx, gy = (x0 + x1) / 2, (y0 + y1) / 2
                    state["drag"] = ("gsize", math.hypot(x - gx, y - gy) or 1e-6, moved[gid][2])
                    return
            if i is not None:                                            # köşe tutamacı: boyutlandır
                m, reach = marks[i], 7 / state["tf"][0]
                if abs(x - m["x"] - m["size"] / 2) <= reach and abs(y - m["y"] - m["size"] / 2) <= reach:
                    state["drag"] = ("size", 0, 0)
                    return
            hit = next((k for k in range(len(marks) - 1, -1, -1)
                        if abs(x - marks[k]["x"]) <= marks[k]["size"] / 2 and abs(y - marks[k]["y"]) <= marks[k]["size"] / 2), None)
            if hit is None and not v_tool.get():
                gid = copy_hit(x, y, 6 / state["tf"][0])
                if gid is not None:
                    select(None)
                    select_group(gid)
                    state["drag"] = ("gmove", moved[gid][0] - x, moved[gid][1] - y)
                    paint()
                    return
            select_group(None)
            if hit is None and not v_tool.get():                         # dosyadaki şekil: seç (Shift: ekle)
                shape = right_hit(x, y, 6 / state["tf"][0])
                if not event.state & 0x0001:
                    rpick.clear()
                if shape is not None:
                    rpick.symmetric_difference_update({shape_key(shape)})
                    picked.clear()
            else:
                rpick.clear()
            if hit is None and v_tool.get():
                marks.append({"kind": v_tool.get(), "x": snap(x), "y": snap(y), "size": size_value(), "angle": int(v_angle.get())})
                hit = len(marks) - 1
                v_tool.set("")                                           # bir tık bir işaret: yanlışlıkla çoğalmasın
            select(hit)
            if hit is not None:
                state["drag"] = ("move", marks[hit]["x"] - x, marks[hit]["y"] - y)
            paint()

        def motion(event):
            if not state["drag"]:
                return
            x, y = mm(event)
            if state["drag"][0] in ("gmove", "gsize"):
                gid, (mode, a, b) = state["grp"], state["drag"]
                if mode == "gmove":
                    moved[gid][0], moved[gid][1] = snap(x + a), snap(y + b)
                else:                                                    # merkeze uzaklık oranında büyür, en-boy korunur
                    x0, y0, x1, y1 = group_box(gid)
                    moved[gid][2] = min(20.0, max(0.05, round(b * math.hypot(x - (x0 + x1) / 2, y - (y0 + y1) / 2) / a, 3)))
                paint()
                return
            if state["sel"] is None:
                return
            m, (mode, dx, dy) = marks[state["sel"]], state["drag"]
            if mode == "move":
                m["x"], m["y"] = snap(x + dx), snap(y + dy)
            else:
                m["size"] = min(20.0, max(0.2, snap(2 * max(x - m["x"], y - m["y"]))))
                v_size.set(f"{m['size']:g}")
            paint()

        def release(_event):
            state["drag"] = None
            if state.get("grp") is not None:
                select_group(state["grp"])                               # sayı alanları güncellensin
            paint()

        def edited(*_):
            i = state["sel"]
            if i is not None and not state["drag"]:
                new = dict(marks[i], size=size_value(), angle=int(v_angle.get()))
                if new != marks[i]:
                    marks[i] = new
                    paint()

        def remove():
            if rpick:
                delete_picked()
            elif state.get("grp") is not None:
                drop_group(state["grp"])
            elif state["sel"] is not None:
                del marks[state["sel"]]
                select(None)
                paint()

        def clear():
            marks.clear()
            select(None)
            paint()
        canvases[1].bind("<ButtonPress-1>", press)
        canvases[1].bind("<B1-Motion>", motion)
        canvases[1].bind("<ButtonRelease-1>", release)
        for cv in canvases:                                     # yerleşim oturunca iki çizim de yeni boya göre çizilir
            cv.bind("<Configure>", lambda e: paint() if state["base_view"] else None)
        d.bind("<Delete>", lambda e: remove())
        v_size.trace_add("write", edited)
        v_angle.trace_add("write", edited)
        def done(value):
            state["out"] = value
            if value not in (text, "undo") or not items:        # "Atla" ve "Geri al" seçimleri hafızaya almaz
                ui = {"density": sel.get(), "kind": v_kind.get(), "flags": {n: v.get() for n, v in v_flags.items()},
                      "draw": v_draw.get(), "marks": [dict(m) for m in marks], "copies": dict(copies), "deleted": set(deleted), "shift": v_shift.get(),
                      "sources": dict(source), "groups": dict(group_of), "moved": {g: list(v) for g, v in moved.items()}}
                self._fp_last = ((state["new"], marks, copies, deleted, moved) != start, result(), ui)
            finished.destroy()
        bf = ttk.Frame(frm)
        bf.grid(row=10, column=0, columnspan=2, sticky="e", pady=(10, 0))
        apply_btn = ttk.Button(bf, text=tr("Kaydet"), command=lambda: done("write" if items else result()))
        apply_btn.grid(row=0, column=0, sticky="ew")
        undo_btn = ttk.Button(bf, text=tr("Geri al"), command=lambda: done("undo"))
        if items:
            undo_btn.grid(row=1, column=0, sticky="ew", pady=(4, 0))
            undo_btn.state(["!disabled"] if can_undo else ["disabled"])
        ttk.Button(bf, text=tr("Atla"), command=lambda: done(text)).grid(row=0, column=1, padx=4)
        ttk.Button(bf, text=tr("İşlemi bitir"), command=lambda: done(None)).grid(row=0, column=2)
        if saved:                                               # bu footprint'te bekleyen değişiklik: seçimler geri gelir
            v_kind.set(saved["kind"])
            for name, value in saved["flags"].items():
                v_flags[name].set(value)
            sel.set(saved["density"])
            v_draw.set(saved["draw"])
            state["draw_user"] = True                           # bekleyen seçim korunur
            marks[:] = [dict(m) for m in saved["marks"]]
            deleted.update(saved.get("deleted", ()))
            v_shift.set(saved.get("shift", v_shift.get()))
        sel.trace_add("write", review_silk)
        sel.trace_add("write", redraw)
        for v in (v_kind, *v_flags.values()):
            v.trace_add("write", redraw)
        v_draw.trace_add("write", redraw)
        v_shift.trace_add("write", redraw)
        if not saved:
            review_silk()                                       # önerilen yoğunluk seçili geldiyse
        redraw()
        kept = {"density": sel.get()}

        def exempt_changed(*_):
            """'Courtyard zorunluluğu yok': önerilen courtyard eklenmez; işaret kaldırılırsa önceki seçim geri gelir."""
            exempt = v_flags["allow_missing_courtyard"].get()
            if exempt:
                kept["density"] = sel.get() or kept["density"]
                sel.set("")
            else:
                sel.set(kept["density"])
            for radio in density_radios:
                radio.state(["disabled"] if exempt else ["!disabled"])
        v_flags["allow_missing_courtyard"].trace_add("write", exempt_changed)
        if v_flags["allow_missing_courtyard"].get():
            exempt_changed()
        if saved:
            copies.update(saved["copies"])
            source.update(saved.get("sources", {}))
            group_of.update(saved.get("groups", {}))
            moved.update({g: list(v) for g, v in saved.get("moved", {}).items()})
            paint()
        start = state["start"] = (state["new"], [dict(m) for m in marks], dict(copies), set(deleted), {g: list(v) for g, v in moved.items()})

        def may_leave():                                        # seçimler hafızada bekler: sormaya gerek yok
            return True
        self._fp_bind(win, current, done, may_leave)
        self._fp_show(win, previous)
        self.root.wait_window(finished)
        if not items:
            self._close_fp_window()
        return state["out"]

    def _fp_window(self, items):
        """İnceleme penceresi (solda liste, sağda içerik); inceleme boyunca aynı pencere kalır."""
        win = getattr(self, "_fp_win", None)
        if win and win["d"].winfo_exists():
            if win.pop("stale", False):                         # yeni klasör / yeni WRL: liste ve süzgeçler sıfırlanır
                tree, k = win["listbox"], 0
                while tree.exists(str(k)):
                    tree.delete(str(k))
                    k += 1
                win["query"].set("")
                win["only"].set(False)
                win["note"].configure(text="")
                win["count"].configure(text="")
                win["wrl"].pack_forget()
            return win
        d = tk.Toplevel(self.root)
        d.withdraw()
        d.title(tr("Footprint courtyard ve montaj türü"))
        # transient yapılmaz: Windows'ta büyüt düğmesi kalkar, başlık çubuğuna çift tık tam ekran yapmazdı
        d.resizable(True, True)
        d.minsize(1300 if items else 1040, 700)
        side = ttk.Frame(d, padding=(10, 12, 0, 12))
        folder = None
        if self.folder_button:
            folder = ttk.Button(side, text=tr("Klasör..."))
        query, only = tk.StringVar(), tk.BooleanVar(value=False)
        top = ttk.Frame(side)
        ttk.Label(top, text=tr("Ara:")).pack(side="left")
        ttk.Entry(top, textvariable=query).pack(side="left", fill="x", expand=True, padx=(4, 0))
        only_box = ttk.Checkbutton(side, text=tr("Yalnız sorunlular"), variable=only)
        count = ttk.Label(side, foreground="#555555")
        query.trace_add("write", lambda *_: self._fp_refresh())
        only.trace_add("write", lambda *_: self._fp_refresh())
        tree_box = ttk.Frame(side)
        listbox = ttk.Treeview(tree_box, show="tree", selectmode="browse")
        listbox.column("#0", width=250)
        listbox.tag_configure("agir", font=("Segoe UI", 9, "bold"))
        listbox.tag_configure("bekliyor", foreground="#999999")
        note = ttk.Label(side, foreground="#c00000", wraplength=260, justify="left")
        wrl = ttk.Button(side)
        if items:
            side.pack(side="left", fill="y")
            if folder:
                folder.pack(side="top", fill="x", pady=(0, 6))
            top.pack(side="top", fill="x")
            only_box.pack(side="top", anchor="w", pady=(2, 4))
            note.pack(side="bottom", anchor="w")
            count.pack(side="bottom", anchor="w", pady=(4, 0))
            tree_box.pack(side="top", fill="both", expand=True)
            sb = ttk.Scrollbar(tree_box, command=listbox.yview)
            listbox.configure(yscrollcommand=sb.set)
            listbox.pack(side="left", fill="y")
            sb.pack(side="left", fill="y")
        holder = ttk.Frame(d)
        holder.pack(side="left", fill="both", expand=True)
        holder.columnconfigure(0, weight=1)
        holder.rowconfigure(0, weight=1)
        self._fp_win = {"d": d, "listbox": listbox, "holder": holder, "body": None, "note": note, "wrl": wrl, "tree_box": tree_box,
                        "query": query, "only": only, "count": count, "folder": folder}
        return self._fp_win

    def _close_fp_window(self):
        win = getattr(self, "_fp_win", None)
        if win and win.get("stale") and win["d"].winfo_exists():
            return
        self._fp_win = None
        if win and win["d"].winfo_exists():
            win["d"].destroy()


class FootprintApp(FootprintReview):
    """Bağımsız footprint denetimi (ki-supply-footprint): distribütör ve ana pencere gerekmez; ayar ve dil ortaktır."""

    folder_button = True

    def __init__(self, root, folder=""):
        self.root = root
        self.cfg = load_config()
        self.eff = ops.target_info(self.cfg)["cfg"]
        self.folder = folder or (self.eff.get("pretty_dir") or "").strip()

    def _fp_paths(self):
        configured = (self.eff.get("pretty_dir") or "").strip()
        same = bool(configured and self.folder) and os.path.normcase(os.path.abspath(configured)) == os.path.normcase(os.path.abspath(self.folder))
        out = {k: (self.eff.get(k) or "").strip() if same else "" for k in ("model_dir", "model_var", "project_root")}
        out["pretty_dir"] = self.folder
        return out

    def set_status(self, text):
        pass                                                    # durum çubuğu yok: sonuç iletişim kutusunda söylenir

    def change_folder(self):
        self.maint_courtyard()                                  # klasör pencerede seçildi (_fp_pick_folder)

    def run(self):
        self.maint_courtyard()


def main(argv=None):
    argv = sys.argv[1:] if argv is None else list(argv)
    args, skip = [], False
    for a in argv:
        if skip or a.startswith("--config-dir="):
            skip = False
        elif a == "--config-dir":
            skip = True
        else:
            args.append(a)
    i18n.LANG = load_config().get("lang") or "tr"
    if i18n.LANG not in LANGS:
        i18n.LANG = "tr"
    root = tk.Tk()
    root.withdraw()

    def report(exc, val, tb):
        log_error("".join(traceback.format_exception(exc, val, tb)))
        messagebox.showerror("Beklenmeyen hata", str(val))
    root.report_callback_exception = report
    try:
        FootprintApp(root, args[0] if args else "").run()
    finally:
        root.destroy()
    return 0


if __name__ == "__main__":
    sys.exit(main())
