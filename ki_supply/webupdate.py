"""Web arayüzü "Toplu güncelleme": eski sembollere eksik alanlar eklenir, boş bilgiler dağıtıcılardan doldurulur,
güncel stok/fiyat/durum parçanın CSV'sine yazılır. Dolu alanlar yalnız kullanıcı isterse değişir."""
import os
import threading

from . import core, service, webdata


def _symbols(path):
    """[(ad, üretici no, eksik alanı var mı)]"""
    out = []
    for s in core.top_symbols(core.parse_sexpr(service._read_library(path))):
        props = core._prop_nodes(s)
        mpn = next((core.clean(props[sl[2]][2]) for sl in core.DIST_SLOTS if sl[2] in props and core.clean(props[sl[2]][2])), "")
        out.append((str(s[1]), mpn, any(f not in props for f in core.FIELD_NAMES)))
    return out


class Update:
    def __init__(self, write_lock):
        self.write_lock = write_lock
        self.lock = threading.Lock()
        self.stop_flag = threading.Event()
        self.shown = threading.Event()                  # sayfa sonucu gösterdi; sıradakine geçilebilir
        self.state = {"running": False, "done": 0, "total": 0, "current": "", "lines": [], "backup": ""}

    def plan(self, cfg):
        parts = _symbols(service.resolve_library(cfg, cfg["library"]))
        return {"library": cfg["library"], "symbols": len(parts), "old": sum(p[2] for p in parts),
                "no_mpn": sum(not p[1] for p in parts)}

    def run(self, cfg, overwrite, follow=False):
        path = service.resolve_library(cfg, cfg["library"])
        with self.lock:
            if self.state["running"]:
                raise service.ServiceError("Toplu güncelleme zaten sürüyor.")
            self.stop_flag.clear()
            self.shown.clear()
            self.state = {"running": True, "done": 0, "total": 0, "current": "", "lines": [], "backup": "", "last": ""}
        try:
            with self.write_lock:
                self.state["backup"] = service.batch_backup(path)
                core.complete_library(path)
            parts = _symbols(path)
        except Exception as e:
            self.state["running"] = False
            raise service.ServiceError(f"Kütüphane güncellenemedi: {e}")
        self.state["total"] = len(parts)
        threading.Thread(target=self._work, args=(cfg, path, parts, overwrite, follow), daemon=True).start()
        return self.status()

    def _work(self, cfg, path, parts, overwrite, follow):
        held = os.path.normcase(str(path))
        core.HELD_BACKUPS[held] = core.HELD_BACKUPS.get(held, 0) + 1          # yedek, güncellemenin başındaki hâlde kalır
        try:
            for name, mpn, _old in parts:
                if self.stop_flag.is_set():
                    self.state["lines"].append("Durduruldu; kalan parçalara dokunulmadı.")
                    break
                self.state["current"] = name
                if follow:
                    self._wait_page()                          # sayfa parçanın eski hâlini yükledi
                try:
                    line = self._one(cfg, path, name, mpn, overwrite)
                except Exception as e:  # noqa - bir parçanın hatası diğerlerini durdurmaz
                    core.log_error(f"Toplu güncelleme: {name}: {e!r}")
                    line = str(e)
                self.state["lines"].append(f"{name}: {line}")
                self.state["last"] = name
                self.state["done"] += 1
                if follow:
                    self._wait_page()
        finally:
            core.HELD_BACKUPS[held] -= 1
            self.state.update(running=False, current="")

    def _wait_page(self):
        self.shown.wait(15)                                    # sayfa kapandıysa en çok bu kadar beklenir
        self.shown.clear()

    def _one(self, cfg, path, name, mpn, overwrite):
        if not mpn:
            return "üretici numarası yok, atlandı"
        res = service._search(cfg, mpn)
        plan = service.write_res_to_symbol(cfg, name, res, path, False, overwrite, protect=not overwrite)
        if plan.get("mpn_mismatch"):
            return "bulunan parçanın üretici numarası farklı, atlandı"
        with self.write_lock:
            out = service.write_res_to_symbol(cfg, name, res, path, True, overwrite, protect=not overwrite)
            if not out.get("written"):
                service.save_part_docs(cfg, name, res)                 # alanlar dolu olsa da güncel bilgi kaydedilir
        currency = (cfg.get("currency") or "").strip()
        alternatives, _note = webdata.alternatives(service._api(cfg), res, mpn)
        offers = webdata.offers(res, currency)
        if offers:
            webdata.save_record(cfg.get("model_dir"), name, offers, alternatives, core.time.strftime("%Y-%m-%d %H:%M"))
        changed = len(out.get("fields") or []) + len(out.get("slots") or [])
        kept = 0 if overwrite else len(out.get("changes") or []) + len(out.get("kept_by_priority") or [])
        return (f"{changed} alan/yuva yazıldı" if out.get("written") else "alanlar tam") + (
            f", {kept} farklı değer korundu" if kept else "") + ", güncel bilgi kaydedildi"

    def status(self, _body=None):
        return dict(self.state, lines=list(self.state["lines"]))

    def next(self, _body=None):
        self.shown.set()
        return {"ok": True}

    def stop(self, _body=None):
        self.stop_flag.set()
        self.shown.set()
        return self.status()
