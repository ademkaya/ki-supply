# -*- coding: utf-8 -*-
"""Web arayüzünde BOM stok taraması. İş service.scan_bom'da; burada yalnız dosya alma, sütunlar ve sonuç tablosu."""
import base64
import binascii
import os
import secrets
import shutil
import tempfile
import threading
from pathlib import Path

from . import core, service

MAX_BYTES = 10 * 1024 * 1024
TABLE_ROWS = 500


def _letter(n):
    out = ""
    while n:
        n, r = divmod(n - 1, 26)
        out = chr(65 + r) + out
    return out


def _read(path, rows):
    tbl = core.BomTable(str(path))
    width = tbl.last_used_col()
    return [[core.cell_text(tbl.get(r, c)) for c in range(1, width + 1)] for r in range(1, min(tbl.max_row(), rows) + 1)]


def guess_columns(rows, cfg):
    """(üretici no, Digi-Key no) sütun harfleri; emin olunamayan boş kalır. Fiyat/tutar sütunu asla seçilmez."""
    head = [str(t).lower() for t in rows[0]]

    def first(test):
        return next((i for i, t in enumerate(head) if test(t)), None)

    mpn = None
    for word in ("mpn", "manufacturer part", "manufacturer_part", "üretici no", "part number"):
        mpn = first(lambda t: word in t and "supplier" not in t)
        if mpn is not None:
            break
    dk = first(lambda t: ("digikey" in t or "digi-key" in t) and not any(w in t for w in ("stok", "stock", "price", "fiyat")))
    if dk is None:                                  # "Supplier Part Number N", N. tedarikçi Digi-Key ise
        for i, title in enumerate(head):
            if "supplier part" not in title:
                continue
            number = "".join(c for c in title if c.isdigit())
            who = first(lambda t: t.replace(" ", "") == "supplier" + number)
            values = "" if who is None else " ".join(str(r[who]) for r in rows[1:]).lower()
            if "digikey" in values or "digi-key" in values:
                dk = i
                break

    def saved(field):                               # ayardaki harf yalnız başlığı uygunsa kullanılır
        letter = str(cfg.get(field) or "").upper()
        return next((i for i, t in enumerate(head) if _letter(i + 1) == letter and
                     any(w in t for w in ("part", "mpn", "digi", " no"))), None)

    mpn = saved("bom_mpn_col") if mpn is None else mpn
    dk = saved("bom_dk_col") if dk is None else dk
    return ("" if mpn is None else _letter(mpn + 1)), ("" if dk is None or dk == mpn else _letter(dk + 1))


class Boms:
    """Bu oturumda açılan BOM dosyaları. Bırakılan dosyanın kopyası geçici klasörde durur, sunucu kapanınca silinir."""

    def __init__(self):
        self.files = {}
        self.jobs = {}
        self.folder = None

    def open(self, cfg, body):
        typed = str(body.get("path") or "").strip().strip('"')
        if typed:
            path = Path(typed)
        else:
            name = os.path.basename(str(body.get("name") or "").replace("\\", "/"))
            if Path(name).suffix.lower() not in service.BOM_EXT:
                raise service.ServiceError("BOM dosyası .xlsx, .xlsm, .csv ya da .txt olmalı.")
            try:
                data = base64.b64decode(str(body.get("data") or ""), validate=True)
            except binascii.Error:
                raise service.ServiceError("Dosya okunamadı.")
            if len(data) > MAX_BYTES:
                raise service.ServiceError("Dosya 10 MB'tan büyük; dosya yolunu yazarak tara.")
            self.folder = self.folder or tempfile.mkdtemp(prefix="ki-supply-bom-")
            path = Path(tempfile.mkdtemp(dir=self.folder)) / name
            path.write_bytes(data)
        if path.suffix.lower() not in service.BOM_EXT or not path.is_file():
            raise service.ServiceError("BOM dosyası bulunamadı ya da türü desteklenmiyor (.xlsx, .xlsm, .csv, .txt).")
        try:
            head = (_read(path, 1) or [[]])[0]
        except Exception as e:  # noqa  (bozuk dosya)
            raise service.ServiceError(f"BOM dosyası okunamadı ({type(e).__name__}).")
        key = secrets.token_urlsafe(9)
        self.files[key] = (path, not typed)
        mpn, dk = guess_columns(_read(path, 20) or [head], cfg)
        out = {"id": key, "name": path.name, "uploaded": not typed, "columns": [[_letter(i), t] for i, t in enumerate(head, 1)],
               "output": str(service.bom_output_path(path)), "mpn": mpn, "dk": dk, "table": _read(path, TABLE_ROWS)}
        return out

    def preview(self, cfg, body):
        entry = self.files.get(str(body.get("id") or ""))
        if not entry:
            return None
        return service.scan_bom(cfg, str(entry[0]), str(body.get("mpn") or ""), str(body.get("dk") or ""), header=True)

    def start(self, cfg, body):
        """Taramayı arka planda başlatır; sayfa status ile her satırı izler."""
        key = str(body.get("id") or "")
        plan = self.preview(cfg, body)                          # hatalar (sütun, anahtar) hemen görünür
        if plan is None:
            return None
        if any(job["running"] for job in self.jobs.values()):
            raise service.ServiceError("Zaten bir tarama sürüyor.")
        job = self.jobs[key] = {"running": True, "stop": threading.Event(), "total": plan["rows_found"], "rows": [],
                                "current": "", "error": "", "output": plan["output"], "table": None}
        threading.Thread(target=self._scan, args=(cfg, self.files[key][0], body, job), daemon=True).start()
        return {"total": job["total"]}

    def _scan(self, cfg, path, body, job):
        def progress(i, n, label, text):
            job["current"] = str(label)

        first = None
        try:
            while True:
                out = service.scan_bom(cfg, str(path), str(body.get("mpn") or ""), str(body.get("dk") or ""), header=True,
                                       first_row=first, max_rows=service.BOM_MAX_ROWS, confirm=True, progress=progress,
                                       on_row=lambda row, values: job["rows"].append([row, values]), stop=job["stop"])
                first = out.get("next_row")
                if out.get("errors"):
                    job["error"] = "; ".join(out["errors"])
                if not first or out.get("durdu") or job["stop"].is_set():
                    break
            job["table"] = _read(job["output"], TABLE_ROWS)
        except service.ServiceError as e:
            job["error"] = str(e)
        except Exception as e:  # noqa
            core.log_error("Web arayüzü BOM taraması başarısız: " + repr(e))
            job["error"] = f"{type(e).__name__}: {e}"
        finally:
            job["running"] = False

    def status(self, body):
        job = self.jobs.get(str(body.get("id") or ""))
        if not job:
            return None
        running = job["running"]                                # önce okunur: bittiyse satırlar ve tablo tamamdır
        rows = list(job["rows"])
        return {"running": running, "total": job["total"], "done": len(rows), "rows": rows[int(body.get("seen") or 0):],
                "current": job["current"], "error": job["error"], "output": job["output"],
                "table": None if running else job["table"]}

    def stop(self, body):
        job = self.jobs.get(str(body.get("id") or ""))
        if not job:
            return None
        job["stop"].set()
        return {"ok": True}

    def result(self, body):
        entry = self.files.get(str(body.get("id") or ""))
        path = entry and service.bom_output_path(entry[0])
        if not path or not path.is_file():
            return None
        return {"name": path.name, "data": base64.b64encode(path.read_bytes()).decode("ascii")}

    def _library_args(self, body):
        entry = self.files.get(str(body.get("id") or ""))
        if not entry:
            raise service.ServiceError("Önce BOM dosyasını aç.")
        return str(entry[0]), str(body.get("mpn") or ""), str(body.get("dk") or "")

    def library_plan(self, cfg, body):
        path, mpn, dk = self._library_args(body)
        return service.add_from_bom(cfg, path, mpn, dk, library=cfg["library"], max_rows=service.ADD_BOM_MAX_ROWS)

    def library_start(self, cfg, body):
        """BOM'daki parçaları kütüphaneye arka planda ekler; library_status ile izlenir, library_stop ile iptal edilir."""
        path, mpn, dk = self._library_args(body)
        if getattr(self, "lib_job", None) and self.lib_job["running"]:
            raise service.ServiceError("Zaten bir kütüphane oluşturma işi sürüyor.")
        self.library_plan(cfg, body)                            # hatalar hemen görünür
        job = self.lib_job = {"running": True, "stop": threading.Event(), "done": 0, "total": 0, "current": "", "lines": []}

        def progress(i, n, part):
            job.update(done=i, total=n, current=str(part))

        def work():
            try:
                out = service.add_from_bom(cfg, path, mpn, dk, library=cfg["library"], max_rows=service.ADD_BOM_MAX_ROWS,
                                           confirm=True, easyeda=bool(cfg.get("easyeda_enabled", True)),
                                           progress=progress, stop=job["stop"])
                job["lines"] = [", ".join(f"{k}: {v}" for k, v in out["summary"].items()) or "Hiçbir parça eklenmedi."]
                job["lines"] += [f"{r['part']}: {r['status']} ({r.get('reason', '')})" for r in out["failures"]]
                if job["stop"].is_set():
                    job["lines"].append("Durduruldu; kalan parçalara dokunulmadı.")
                job["lines"].append("Rapor: " + out["report_file"])
            except Exception as e:  # noqa
                core.log_error("Web arayüzü: BOM'dan kütüphane: " + repr(e))
                job["lines"] = [str(e)]
            finally:
                job["running"] = False

        threading.Thread(target=work, daemon=True).start()
        return {"ok": True}

    def library_status(self, _body=None):
        job = getattr(self, "lib_job", None) or {"running": False, "done": 0, "total": 0, "current": "", "lines": []}
        return {k: job[k] for k in ("running", "done", "total", "current", "lines")}

    def library_stop(self, _body=None):
        if getattr(self, "lib_job", None):
            self.lib_job["stop"].set()
        return {"ok": True}

    def close(self):
        self.library_stop()
        for job in self.jobs.values():
            job["stop"].set()
        if self.folder:
            shutil.rmtree(self.folder, ignore_errors=True)
