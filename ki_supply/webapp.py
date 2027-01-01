# -*- coding: utf-8 -*-
"""Tarayıcı arayüzü: yalnız bu bilgisayardan erişilen küçük bir sunucu. İşler CLI ve MCP'nin kullandığı `service` katmanında.

Güvenlik: 127.0.0.1'e bağlanır; her API isteği açılışta üretilen oturum anahtarını ve yerel Host adını ister (başka web
sayfaları istek atamasın); tek statik dosya sunulur; ayar dosyasındaki API anahtarları hiçbir yanıta konmaz."""
import base64
import copy
import datetime
import io
import json
import os
import secrets
import shutil
import socketserver
import sys
import threading
import time
import urllib.parse
import warnings
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import core, gui_args, ops, service, symbol_preview, webbom, webinstance, webpresence, webupdate, webbrowsers, webdata, webfootprint, weblib

PAGE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "web", "index.html")
COLORS = {"fab": "#8d8d8d", "dwgs": "#a05a2c", "hole": "#ffffff", "pad": "#c83c3c", "cmts": "#3a5a9a", "body": "#6eaaff",
          "silk": "#d8c800", "crt_old": "#c00000", "crt_new": "#c000c0"}
KEEP = 20                       # bellekte tutulan arama sayısı


def _text(path):
    try:
        return service._read_library(path)
    except service.ServiceError:
        return ""


def _effective():
    """(etkin ayar, hedef bilgisi): pencere ve CLI ile aynı varsayılan/yerel seçimi. Hedef bozuksa sessizce varsayılana dönülmez."""
    info = ops.target_info(core.load_config())
    if info["error"]:
        raise service.ServiceError("Yerel kütüphane kullanılamıyor: " + info["error"])
    return info["cfg"], info


def library(cfg):
    base = core.load_config()
    info = ops.target_info(base)
    slot = ops.local_slot()
    targets = [{"kind": "default", "label": "Varsayılan: " + (os.path.splitext(os.path.basename(base.get("library") or ""))[0] or "-")}]
    if slot:
        targets.append({"kind": "local", "label": f"Yerel: {slot['name']} ({slot['folder']})"})
    path = "" if info["error"] else (info["cfg"].get("library") or "").strip()
    parts = []
    text = _text(path) if path else ""
    if text:
        for sym in core.top_symbols(core.parse_sexpr(text)):
            props = core._prop_nodes(sym)
            mpn = next((str(props[f][2]).strip() for f in core.PART_NUMBER_FIELDS
                        if props.get(f) is not None and str(props[f][2]).strip()), "")
            parts.append({"name": str(sym[1]), "mpn": mpn})
    return {"library": path, "parts": sorted(parts, key=lambda p: p["name"].lower()), "targets": targets,
            "target": "local" if info["kind"] == "yerel" else "default", "error": info["error"],
            "home": os.path.expanduser("~"),                 # ilk kurulum penceresi klasör seçmeye buradan başlar
            "unset": info["kind"] != "yerel" and not (base.get("library") or "").strip()}


def set_target(cfg, kind):
    if kind not in ("default", "local"):
        raise service.ServiceError("Hedef 'default' ya da 'local' olmalı.")
    ops.select_active_library(cfg, kind)
    return {"target": kind}


def _symbol(text, name):
    node = symbol_preview.symbol_node(text, name)
    parent = node and symbol_preview._kid(node, "extends")
    if parent:
        node = symbol_preview.symbol_node(text, str(parent[1]))
    return symbol_preview.shapes(node) if node else []


def _footprint(cfg, ref):
    name = (ref or "").split(":")[-1].strip()
    pdir = (cfg.get("pretty_dir") or "").strip()
    if not name or not pdir or os.path.basename(name) != name:
        return None
    paths = {k: (cfg.get(k) or "").strip() for k in ("pretty_dir", "model_dir", "model_var")}
    paths["project_root"] = ""
    try:
        r = core.analyze_footprint_file(pdir, name, paths)[3]
        prims = core.preview_primitives(r, "incoming")
        return {"name": name, "bounds": list(core.preview_bounds(r)), "colors": COLORS,
                **{k: prims.get(k, []) for k in ("polys", "lines", "circles", "pins")}}
    except Exception:  # noqa  (yok ya da bozuk footprint: çizim boş kalır)
        return None


def _image(cfg, name):
    path = ops.part_image_path(cfg.get("model_dir"), name)
    if not path:
        return ""
    with open(path, "rb") as f:
        return "data:image/jpeg;base64," + base64.b64encode(f.read()).decode("ascii")


def _modes():
    """[[dağıtıcı anahtarı, ad]] — pencere programındaki arama seçenekleri (yalnız anahtarı olan dağıtıcılar)."""
    cfg = core.load_config()
    return [[core._MODE_KEY.get(m, ""), m] for m in core.available_search_modes(cfg)]


def _remote_image(cfg, res):
    """(PIL resmi, data: adresi) — dağıtıcı resmi; yoksa (None, ''). Sayfa dış adresten resim yüklemez."""
    picture = service._part_image(res, core.dist_order(cfg))
    if picture is None:
        return None, ""
    small = picture.convert("RGB")
    small.thumbnail((400, 400))
    out = io.BytesIO()
    small.save(out, "JPEG", quality=85)
    return picture, "data:image/jpeg;base64," + base64.b64encode(out.getvalue()).decode("ascii")


def part(cfg, name):
    r = service.read_symbol(cfg, name)
    name = r["symbol"]
    try:
        shapes = _symbol(_text(r["library"]), name)
    except Exception:  # noqa
        shapes = []
    info = ops.load_part_info(cfg.get("model_dir"), name) or ""
    return {"name": name, "fields": r["fields"], "custom": {k: v for k, v in (r.get("custom_fields") or {}).items() if not core.is_mfr_field(k)}, "distributors": r["distributors"],
            "info": info, "saved": webdata.saved_status(info), "record": webdata.load_record(cfg.get("model_dir"), name), "image": _image(cfg, name),
            "symbol": shapes, "footprint": _footprint(cfg, r["fields"].get("Footprint"))}


def _now():
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M")


def live(cfg, mpn, name=""):
    """Güncel stok, fiyat ve muadiller. Kütüphanedeki parça için CSV'ye de yazılır; kütüphane ve bilgi metni değişmez."""
    res = service._search(cfg, mpn)
    currency = (cfg.get("currency") or "").strip()
    found, note = webdata.alternatives(core.Api(cfg), res, mpn)
    offers, at, saved = webdata.offers(res, currency), _now(), ""
    picture, image = _remote_image(cfg, res)
    if name and offers:                                # boş yanıt eski kaydı silmesin
        try:
            real = service.read_symbol(cfg, name)["symbol"]
            if real == name:
                saved = webdata.save_record(cfg.get("model_dir"), name, offers, found, at)
                if picture is not None:
                    service.save_part_photo(cfg, cfg.get("model_dir"), name, res)
        except service.ServiceError:
            pass
    return {"offers": offers, "info": core.info_text(res, currency), "alternatives": found, "note": note, "at": at, "saved": saved, "image": image}


def candidates(cfg, text, offset=0, distributor=None, reason=""):
    """Pencere programındaki seçim listesi (service.search_candidates). Boşsa None."""
    found = service.search_candidates(cfg, text, offset, distributor or None)
    items = (found or {}).get("items") or []
    if not items:
        return None
    step = core.LCSC_PAGE_SIZE if found.get("source") == "LCSC" else len(items)
    return {"candidates": {"query": text, "source": found.get("source", ""), "items": items, "total": found.get("total"),
                           "has_more": bool(found.get("has_more")), "next": offset + step, "reason": reason}}


def _drop_files(entry):
    """Aramaya bağlı indirilmiş dosyalar."""
    held = entry and entry["res"].get("_easyeda")
    if held:
        shutil.rmtree(held["dir"], ignore_errors=True)


class Server(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, port):
        super().__init__(("127.0.0.1", port), Handler)
        self.token = secrets.token_urlsafe(24)
        self.searches = {}                      # kimlik -> (sorgu, arama sonucu); kaydetme yalnız bunlardan yapılır
        self.write_lock = threading.Lock()
        self.boms = webbom.Boms()
        self.presence = webpresence.Presence()        # açık tarayıcı sayfaları: hepsi kapanınca program kapanır
        self.alive_slots = threading.BoundedSemaphore(3)   # tarayıcı sunucu başına en çok 6 bağlantı açar
        self.update = webupdate.Update(self.write_lock)
        self.originals = {}                                    # footprint: oturumdaki ilk hâller (geri al)
        self.link_browser = None                # yalnız pencere modunda: dış bağlantıların açılacağı tarayıcı

    def open_link(self, cfg, url):
        """Pencere modunda dış bağlantı; Ayarlar'daki seçim varsa o, yoksa açılışta verilen yanıt."""
        if self.link_browser is None:
            return None
        if not url.startswith(("https://", "http://")):
            raise service.ServiceError("Yalnız web adresi açılabilir.")
        webbrowsers.open_with(webbrowsers.saved(cfg) or self.link_browser, url)
        return {"ok": True}

    def server_bind(self):                      # HTTPServer burada socket.getfqdn() çağırır; macOS'ta yarım dakikadan fazla sürebiliyor
        socketserver.TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address[:2]

    @property
    def url(self):
        return f"http://127.0.0.1:{self.server_port}/?t={self.token}"

    def search(self, cfg, query, distributor=""):
        res = service._search(cfg, query, distributor or None)
        preview = service.preview_add(cfg, query, res=copy.deepcopy(res))
        choices = []
        if not preview["will_write"]:                  # kütüphanede varsa: programın izin verdiği seçenekler
            for choice in ("new_name", "overwrite"):
                again = service.preview_add(cfg, query, res=copy.deepcopy(res), duplicate=choice)
                if again.get("will_write"):
                    choices.append(choice)
                    preview = again if len(choices) == 1 else preview
        key = secrets.token_hex(8)
        self.searches[key] = {"query": query, "res": res, "target": cfg.get("library"), "model": False, "lock": threading.Lock(),
                              "mpn": next((d["mpn"] for d in preview.get("distributors") or [] if d.get("mpn")), query)}
        for old in list(self.searches)[:-KEEP]:
            _drop_files(self.searches.pop(old, None))
        preview.pop("next", None)
        return {"id": key, "preview": preview, "can_save": preview["will_write"], "choices": choices, "ask_name": core.name_source(cfg) == core.CUSTOM_NAME, "image": _remote_image(cfg, res)[1], "info": core.info_text(res, (cfg.get("currency") or "").strip()),
                "footprint": _footprint(cfg, (preview.get("footprint") or "")),
                "offers": webdata.offers(res, (cfg.get("currency") or "").strip()), "at": _now()}

    def alternatives(self, cfg, key):
        """Aranan parçanın muadilleri (arama yanıtından; yeniden arama yapılmaz). Kayıtta yazılmak üzere aramada saklanır."""
        entry = self.searches.get(key)
        if not entry:
            return None
        found, note = self._alternatives(cfg, entry)
        return {"alternatives": found, "note": note}

    def _alternatives(self, cfg, entry):
        with entry["lock"]:                               # sayfanın isteği sürerken kayıt: ikinci sorgu yapılmaz, beklenir
            if "alternatives" not in entry:
                entry["alternatives"] = webdata.alternatives(core.Api(cfg), entry["res"], entry["mpn"])
            return entry["alternatives"]

    def _keep_record(self, cfg, entry, symbol):
        """Yeni eklenen parça: stok, fiyat ve muadiller parçayla saklanır (düğmeye basmak gerekmez)."""
        offers = webdata.offers(entry["res"], (cfg.get("currency") or "").strip())
        if offers and symbol:
            try:
                webdata.save_record(cfg.get("model_dir"), symbol, offers, self._alternatives(cfg, entry)[0], _now())
            except Exception as e:  # noqa  (parça zaten yazıldı; ek bilgi kaydı onu başarısız göstermez)
                core.log_error("Muadil kaydı yazılamadı: " + repr(e))

    def fetch_model(self, cfg, key):
        """'Model indir' (kaydetmeden): EasyEDA'dan geçici klasöre indirip ne bulunduğunu gösterir; kütüphaneye yazmaz.
        Kayıtta aynı LCSC parçasının dosyaları yazılır."""
        entry = self.searches.get(key)
        if not entry:
            return None
        res = copy.deepcopy(entry["res"])
        product = service._ensure_lcsc(cfg, res)
        lcsc = core.clean(product.get("productCode"))
        ui = service.HeadlessUI(cfg, "", "skip", frozenset())
        ee, tmp = service._download_easyeda(lcsc, ui)
        held = False
        try:
            if not ee:
                raise service.ServiceError("EasyEDA'dan indirilemedi: " + " ".join(ui.warnings))
            files = [t for k, t in (("sym", "sembol çizimi"), ("fp", "footprint"), ("model", "3D model")) if ee.get(k)]
            if not files:
                raise service.ServiceError(ee.get("reason") or f"EasyEDA'da {lcsc} için çizim yok.")
            drawing = ee.get("fp") and _footprint(dict(cfg, pretty_dir=os.path.dirname(ee["fp"])), ee["fp_name"])
            gfx = ee.get("gfx")                             # indirilen sembol çizimi kaydetmeden de gösterilir
            shapes = symbol_preview.shapes(gfx["subs"]) if gfx else []
            have = os.path.join((cfg.get("pretty_dir") or "").strip(), ee.get("fp_name", "") + ".kicad_mod")
            if ee.get("fp") and os.path.isfile(have) and core.original_footprint(have) is None:
                core.keep_original_footprint(ee["fp"], have)     # parça zaten kayıtlıysa asıl çizim kaydetmeden gelir
            _drop_files(entry)                              # önceki indirme
            res["_easyeda"], held = {"lcsc": lcsc, "dir": tmp, "ee": ee}, True     # kayıt aynı dosyaları kullanır
        finally:
            if tmp and not held:
                shutil.rmtree(tmp, ignore_errors=True)
        entry.update(res=res, model=True)
        return {"lcsc": lcsc, "files": files, "symbol": shapes, "footprint": drawing or None}

    def save(self, cfg, key, duplicate="skip", name=""):
        if duplicate not in ("skip", "new_name", "overwrite"):
            raise service.ServiceError("Aynı parça seçimi geçersiz.")
        with self.write_lock:
            entry = self.searches.get(key)
            if not entry:
                return None
            if cfg.get("library") != entry["target"]:
                raise service.ServiceError("Hedef kütüphane aramadan sonra değişti; yazılmadı. Yeniden ara.")
            if entry["model"]:
                cfg = dict(cfg, easyeda_enabled=True)          # düğmeyle istenen dosyalar, otomatik indirme kapalı olsa da yazılır
            out = service.add_part(cfg, entry["query"], confirm=True, res=copy.deepcopy(entry["res"]), duplicate=duplicate,
                                   symbol_name=name.strip() or None)
            del self.searches[key]
            _drop_files(entry)
        if out.get("written"):
            self._keep_record(cfg, entry, out.get("symbol_name"))
        return out


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):                # adres satırındaki oturum anahtarı günlüğe düşmesin
        pass

    def _send(self, status, body, kind="application/json; charset=utf-8"):
        data = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False, default=str).encode("utf-8")
        self.send_response(status)
        for k, v in (("Content-Type", kind), ("Content-Length", str(len(data))), ("Cache-Control", "no-store"),
                     ("X-Content-Type-Options", "nosniff"), ("Referrer-Policy", "no-referrer"),
                     ("Content-Security-Policy", "default-src 'self'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; "
                                                 "img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'")):
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(data)

    def _allowed(self):
        port = self.server.server_port
        return (self.headers.get("Host") in (f"127.0.0.1:{port}", f"localhost:{port}")
                and secrets.compare_digest(self.headers.get("X-Token") or "", self.server.token))

    def _api(self, fn):
        if not self._allowed():
            return self._send(403, {"error": "Yetkisiz istek."})
        try:
            cfg = core.load_config()
            cfg["lcsc_enabled"] = True                      # LCSC tarayıcıda kapatılamaz; eski ayar kapatmış olsa da açık sayılır
            out = fn(cfg)
        except service.ServiceError as e:
            return self._send(400, {"error": str(e)})
        except Exception as e:  # noqa  (sayfaya iz dökülmez)
            core.log_error("Web arayüzü isteği başarısız: " + repr(e))
            return self._send(500, {"error": f"{type(e).__name__}: {e}"})
        if out is None:
            return self._send(404, {"error": "Bulunamadı; yeniden ara."})
        self._send(200, out)

    def _alive(self, page):
        """Sayfa açık kaldıkça süren yanıt. Sekme ya da tarayıcı nasıl kapanırsa kapansın bağlantı kopar ve yazma hata verir;
        sunucu kapanınca da sayfa akışın bittiğini görür. Kapanış bildirimine güvenilmez: tarayıcı onu göndermeyebiliyor."""
        if not self._allowed():
            return self._send(403, {"error": "İzin yok."})
        slots, presence = self.server.alive_slots, self.server.presence
        if not page or not slots.acquire(blocking=False):
            self.send_response(204)                    # fazladan sekmeler düzenli ping ile izlenir
            self.end_headers()
            return
        try:
            self.close_connection = True
            self.send_response(200)
            self.send_header("Content-Type", "text/plain")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            while True:
                presence.ping(page)
                self.wfile.write(b".\n")
                self.wfile.flush()
                time.sleep(1)
        except OSError:                                # sayfa gitti
            presence.closed(page)
        finally:
            slots.release()

    def do_GET(self):
        url = urllib.parse.urlsplit(self.path)
        if url.path == "/":
            with open(PAGE, "rb") as f:
                return self._send(200, f.read(), "text/html; charset=utf-8")
        if url.path == "/favicon.ico":                 # sekme simgesi: uygulama simgesi
            with open(os.path.join(os.path.dirname(PAGE), "favicon.ico"), "rb") as f:
                return self._send(200, f.read(), "image/x-icon")
        if url.path == "/bom-help":                    # BOM biçimi açıklaması: seçili dilde (yoksa İngilizce)
            lang = str(core.load_config().get("lang") or "en")
            lang = lang if lang in ("tr", "en", "de") else "en"
            with open(os.path.join(os.path.dirname(PAGE), f"bom-help.{lang}.html"), "rb") as f:
                return self._send(200, f.read(), "text/html; charset=utf-8")
        if url.path == "/api/i18n":
            return self._api(lambda cfg: webdata.translations(core.load_config()))
        if url.path == "/api/settings":
            return self._api(webdata.settings)
        if url.path == "/api/library":
            return self._api(lambda cfg: {**library(cfg), "modes": _modes(), "window": self.server.link_browser is not None,
                                           "auto_model": bool(cfg.get("easyeda_enabled", True)),
                                           "theme": str(core.load_config().get("web_theme") or "")})
        if url.path == "/api/part":
            name = urllib.parse.parse_qs(url.query).get("name", [""])[0]
            return self._api(lambda cfg: part(_effective()[0], name))
        self._send(404, {"error": "Yok."})

    def do_POST(self):
        limit = 65536
        if self.path == "/api/bom/open" and self._allowed():      # büyük gövde yalnız yetkili dosya yüklemesinde
            limit = webbom.MAX_BYTES * 2
        try:
            body = json.loads(self.rfile.read(min(int(self.headers.get("Content-Length") or 0), limit)) or b"{}")
        except ValueError:
            body = {}
        if not isinstance(body, dict):                          # [1], null, "metin": nesne olmayan gövde boş sayılır
            body = {}
        if self.path == "/api/page":
            op, page = str(body.get("op") or ""), str(body.get("id") or "")[:64]
            if not self._allowed():
                return self._send(403, {"error": "İzin yok."})
            if op not in ("open", "ping", "close") or not page:
                return self._send(400, {"error": "Geçersiz sayfa bildirimi."})
            getattr(self.server.presence, {"open": "opened", "ping": "ping", "close": "closed"}[op])(page)
            return self._send(200, {"ok": True})
        if self.path == "/api/alive":
            return self._alive(str(body.get("id") or "")[:64])
        if self.path == "/api/search":
            def search(cfg):
                cfg, query = _effective()[0], str(body.get("query") or "")
                distributor, offset = str(body.get("distributor") or ""), int(body.get("offset") or 0)
                if body.get("list"):
                    found = candidates(cfg, query, offset, distributor)
                    if not found:
                        raise service.ServiceError(f"'{query}' için listelenecek ürün yok.")
                    return found
                if not body.get("picked") and not service.is_direct_number(query.strip()):
                    try:                                      # serbest metin: pencere programı gibi önce seçim listesi
                        found = candidates(cfg, query, distributor=distributor)
                    except service.ServiceError:
                        found = None                          # liste alınamadı: doğrudan arama kendi hatasını bildirir
                    listed = (found or {}).get("candidates") or {}
                    if len(listed.get("items") or []) > 1 or (listed.get("items") and listed.get("source") == "Digi-Key"):
                        return found
                try:
                    return self.server.search(cfg, query, distributor)
                except service.ServiceError as e:          # birebir eşleşme yok / bulunamadı: seçtir
                    found = candidates(cfg, query, distributor=distributor, reason=str(e))
                    if not found:
                        raise
                    return found
            return self._api(search)
        if self.path == "/api/lib":
            def operate(cfg):
                with self.server.write_lock:
                    return weblib.run(_effective()[0], body)
            return self._api(operate)
        if self.path == "/api/model":
            def model(cfg):
                with self.server.write_lock:
                    return service.fetch_files(_effective()[0], str(body.get("name") or ""), confirm=body.get("confirm") is True)
            return self._api(model)
        if self.path == "/api/save":
            return self._api(lambda cfg: self.server.save(_effective()[0], str(body.get("id") or ""),
                                                             str(body.get("duplicate") or "skip"), str(body.get("name") or "")))
        if self.path == "/api/alternatives":
            return self._api(lambda cfg: self.server.alternatives(_effective()[0], str(body.get("id") or "")))
        if self.path == "/api/folder":
            def folder(cfg):
                with self.server.write_lock:
                    return webdata.set_folder(body)
            return self._api(folder)
        if self.path == "/api/model_preview":
            return self._api(lambda cfg: self.server.fetch_model(_effective()[0], str(body.get("id") or "")))
        if self.path == "/api/live":
            return self._api(lambda cfg: live(_effective()[0], str(body.get("mpn") or ""), str(body.get("name") or "")))
        if self.path == "/api/settings":
            return self._api(lambda cfg: webdata.save_settings(body.get("values")))
        if self.path == "/api/open":
            return self._api(lambda cfg: self.server.open_link(cfg, str(body.get("url") or "")))
        boms = self.server.boms
        if self.path == "/api/bom/open":
            return self._api(lambda cfg: boms.open(cfg, body))
        for action, fn in (("preview", boms.preview), ("run", boms.start)):
            if self.path == "/api/bom/" + action:
                return self._api(lambda cfg, fn=fn: fn(cfg, body))
        if self.path == "/api/bom/status":
            return self._api(lambda cfg: boms.status(body))
        if self.path == "/api/bom/stop":
            return self._api(lambda cfg: boms.stop(body))
        if self.path == "/api/bom/result":
            return self._api(lambda cfg: boms.result(body))
        if self.path in ("/api/update/plan", "/api/update/run", "/api/update/status", "/api/update/stop", "/api/update/next"):
            job, action = self.server.update, self.path.rsplit("/", 1)[1]
            return self._api(lambda cfg: job.plan(_effective()[0]) if action == "plan" else job.run(_effective()[0], body.get("overwrite") is True, body.get("follow") is True)
                             if action == "run" else getattr(job, action)())
        if self.path == "/api/version":
            return self._api(lambda cfg: ops.check_update(cfg))
        if self.path == "/api/dirs":
            return self._api(lambda cfg: webdata.browse(core.APP_DIR if body.get("program") else body.get("path")))
        if self.path == "/api/fp/list":
            return self._api(lambda cfg: webfootprint.names(_effective()[0]))
        if self.path == "/api/fp/wrl":
            return self._api(lambda cfg: webfootprint.wrl(_effective()[0], body))
        if self.path == "/api/fp/check":
            return self._api(lambda cfg: webfootprint.check(_effective()[0], body))
        if self.path == "/api/fp/show":
            return self._api(lambda cfg: webfootprint.show(_effective()[0], body, COLORS, self.server.originals))
        if self.path in ("/api/fp/save", "/api/fp/undo", "/api/fp/delete"):
            def change(cfg):
                fn = getattr(webfootprint, self.path.rsplit("/", 1)[1])
                with self.server.write_lock:
                    return fn(_effective()[0], body, self.server.originals)
            return self._api(change)
        for action, fn in (("libplan", "library_plan"), ("librun", "library_start"), ("libstatus", "library_status"),
                           ("libstop", "library_stop")):
            if self.path == "/api/bom/" + action:
                if action in ("libstatus", "libstop"):
                    return self._api(lambda cfg, fn=fn: getattr(boms, fn)(body))
                return self._api(lambda cfg, fn=fn: getattr(boms, fn)(_effective()[0], body))
        if self.path == "/api/target":
            return self._api(lambda cfg: set_target(cfg, str(body.get("kind") or "")))
        self._send(404, {"error": "Yok."})


def quiet_geometry_warnings():
    """Footprint ölçüm hesabındaki zararsız Shapely uyarıları terminali doldurmasın."""
    warnings.filterwarnings("ignore", category=RuntimeWarning, module=r"shapely\.")


def make_server(port=0):
    return Server(port)


def _window(server, url=None):
    """Arayüzü tarayıcı yerine kendi penceresinde açar (pywebview). Pencere kapanınca döner; pywebview yoksa False."""
    try:
        import webview
    except ImportError:
        print("Pencere modu için pywebview gerekli (pip install pywebview); tarayıcıda açılıyor.")
        return False
    server.link_browser = webbrowsers.choose("Bağlantılar hangi tarayıcıda açılsın?")
    threading.Thread(target=server.serve_forever, daemon=True).start()
    webview.settings["ALLOW_DOWNLOADS"] = True          # BOM sonucu indirilebilsin
    webview.create_window("ki-supply", url or server.url, width=1320, height=860, min_size=(900, 600))
    try:
        webview.start()
    finally:
        server.shutdown()
    return True


def _busy(server):
    """Kütüphaneye yazan bir iş sürüyor mu? (kayıt, güncelleme, BOM'dan kütüphane oluşturma)"""
    lib = getattr(server.boms, "lib_job", None) or {}
    return bool(server.write_lock.locked() or server.update.state.get("running") or lib.get("running"))


def _watch(server):
    """Tarayıcı sayfaları kapanınca sunucuyu durdurur; böylece konsol penceresi açık kalmaz.
    Yazma sürerken beklenir: sekme kapansa da yarım kalan bir kütüphane dosyası bırakılmaz."""
    while True:
        time.sleep(1)
        try:
            server.presence.tick()
            if not (server.presence.should_exit() and not _busy(server)):
                continue
        except Exception as e:  # noqa  (tek bir hata izleyiciyi öldürmesin; bir sonraki saniyede yeniden denenir)
            core.log_error("Sayfa izleyici hatası: " + repr(e))
            continue
        try:
            print("Tarayıcı kapandı, ki-supply kapanıyor.")
        except Exception:  # noqa  (konsol kodlaması Türkçe harfi yazamasa da sunucu kapanmalı)
            pass
        server.shutdown()
        return


def _add_shortcut():
    path = ops.first_run_shortcut()
    if path:
        print("Program kısayolu eklendi:", path)


def main(argv=None):
    from .emit import safe_streams
    safe_streams()                                      # yönlendirilmiş çıktıda Türkçe harf yazdırmak çökertmesin
    quiet_geometry_warnings()
    core.force_ipv4()
    args = sys.argv[1:] if argv is None else argv
    try:                                                   # --part / --mode: sayfa açılınca o parçayı arar
        opts = gui_args.parse(args)[0]
    except gui_args.ArgsError:
        opts = None
    extra = ""
    if opts and opts.part:
        extra = "&part=" + urllib.parse.quote(opts.part, safe="")
        if opts.mode and opts.mode.startswith("only-"):
            extra += "&mode=" + opts.mode[5:]
    with core.library_lock(webinstance.path()):             # iki başlatma aynı anda gelirse yalnız biri sunucu açar
        running = webinstance.running_url()
        server = None if running else make_server()
        if server:
            webinstance.register(server.url)
    if running:                                            # aynı ayar klasörüyle çalışan oturum var: yenisi açılmaz
        print("ki-supply zaten çalışıyor; yeni program açılmadı.")
        if extra or not webinstance.focus_browser():       # pencere öne getirilebildiyse yeterli; yoksa (kapanmış) aynı sunucu açılır
            webbrowsers.open_url(running + extra)
        return
    url = server.url + extra
    try:
        if "--window" in args and _window(server, url):
            return
        print("ki-supply web arayüzü:", url)
        print("Kapatmak için Ctrl+C.")
        threading.Thread(target=_add_shortcut, daemon=True).start()     # ilk açılışta; PowerShell yavaş, arayüz beklemez
        webbrowsers.open_url(url)
        threading.Thread(target=_watch, args=(server,), daemon=True).start()
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        webinstance.unregister(server.url)
        server.server_close()
        server.boms.close()


if __name__ == "__main__":
    main()
