"""Web arayüzünde footprint inceleme: courtyard, montaj türü ve çizim önerisi sayfanın içinde gösterilir ve uygulanır.
Analiz ve değişiklik işlevleri pencere programıyla aynıdır."""
import concurrent.futures
import os
import pickle
import traceback
from concurrent.futures import BrokenExecutor
from pathlib import Path

from . import __version__, core, pool, service, step2wrl


def _folder(cfg):
    folder = (cfg.get("pretty_dir") or "").strip()
    if not folder or not os.path.isdir(folder):
        raise service.ServiceError("Footprint klasörü bulunamadı.")
    return folder


def names(cfg):
    folder = _folder(cfg)
    return {"folder": folder, "names": core.list_footprints(folder), "densities": core.DENSITY_KEYS, "density_labels": [[d[0], d[1]] for d in core.DENSITIES],
            "flags": list(core.ATTR_FLAG_NAMES),
            "density": cfg.get("crt_density") if cfg.get("crt_density") in core.DENSITY_KEYS else "orta"}


def _paths(cfg):
    return {**{k: (cfg.get(k) or "").strip() for k in ("pretty_dir", "model_dir", "model_var")}, "project_root": ""}


CACHE = {}                                  # (dosya, değişme zamanı, boy, model ayarları) -> (metin, analiz)
LOADED = set()                              # diskteki önbellek bu süreçte okundu mu
STORE = "footprint_onbellek.pkl"            # ayar klasöründe; program yeniden açılınca değişmeyen dosya hesaplanmaz


def _stamp():
    """Analiz kodu değişince (güncelleme) saklanan sonuçlar geçersiz olur."""
    stat = os.stat(core.__file__) if os.path.isfile(core.__file__) else None
    return __version__, stat and (stat.st_mtime_ns, stat.st_size)


def _load():
    if LOADED:
        return
    LOADED.add(True)
    try:
        with open(os.path.join(core.APP_DIR, STORE), "rb") as f:
            saved = pickle.load(f)                          # programın kendi yazdığı dosya
        if saved["stamp"] == _stamp():
            for key, value in saved["items"].items():
                CACHE.setdefault(key, value)
    except Exception:  # noqa  (yok ya da bozuk: baştan hesaplanır)
        pass


def _save_cache():
    latest = {key[0]: (key, value) for key, value in CACHE.items()}          # dosya başına son hâl
    path = os.path.join(core.APP_DIR, STORE)
    try:
        with open(path + ".tmp", "wb") as f:
            pickle.dump({"stamp": _stamp(), "items": dict(latest.values())}, f)
        os.replace(path + ".tmp", path)
    except Exception:  # noqa  (yazılamazsa yalnız hız kaybı)
        pass


def forget():
    """Saklanan bütün sonuçlar atılır ("Yeniden denetle", WRL üretimi)."""
    CACHE.clear()
    LOADED.add(True)
    try:
        os.remove(os.path.join(core.APP_DIR, STORE))
    except OSError:
        pass


def _stats(folder):
    """{ad: (değişme zamanı, boy)} tek klasör okumasıyla (ağ / bulut sürücüsünde dosya başına sorgu yavaş)."""
    out = {}
    with os.scandir(folder) as found:
        for e in found:
            if e.name.endswith(".kicad_mod"):
                stat = e.stat()
                out[e.name[:-len(".kicad_mod")]] = (stat.st_mtime_ns, stat.st_size)
    return out


def _key(folder, name, paths, stats):
    return (os.path.join(folder, name), *stats[name], tuple(sorted(paths.items())))


def _analyze(cfg, name, stats=None):
    folder, paths = _folder(cfg), _paths(cfg)
    stats = _stats(folder) if stats is None else stats
    if name not in stats:
        raise service.ServiceError("Footprint bulunamadı: " + name)
    _load()
    try:
        key = _key(folder, name, paths, stats)
        if key not in CACHE:
            CACHE[key] = core.analyze_footprint_file(folder, name, paths)[2:]
        return (os.path.join(folder, name + ".kicad_mod"), *CACHE[key])
    except Exception as e:  # noqa  (bozuk dosya)
        raise service.ServiceError(f"Footprint okunamadı ({type(e).__name__}).")


def check(cfg, body):
    """Listenin durum renkleri: verilen footprint'ler aynı anda çekirdeklere dağıtılır (pencere programındaki havuz)."""
    folder, paths = _folder(cfg), _paths(cfg)
    names = [str(n) for n in body.get("names") or []]
    if body.get("force"):                                   # "Yeniden denetle": saklanan sonuçlar kullanılmaz
        forget()
    _load()
    stats, before = _stats(folder), len(CACHE)
    todo = [n for n in names if n in stats and _key(folder, n, paths, stats) not in CACHE]
    executor = pool.get() if len(todo) > 3 and pool.workers() > 1 else None
    if executor:
        try:
            flying = {executor.submit(core.analyze_footprint_file, folder, n, paths): (n, _key(folder, n, paths, stats)) for n in todo}
            for future, (_name, key) in flying.items():
                try:
                    CACHE[key] = future.result(timeout=pool.TIMEOUT)[2:]
                except (BrokenExecutor, concurrent.futures.TimeoutError):
                    raise
                except Exception:  # noqa  (bozuk dosya: aşağıda tek tek denenir ve bildirilir)
                    continue
        except Exception:  # noqa  (havuz bozuldu: kalanlar sırayla)
            core.log_error(traceback.format_exc())
            pool.fail()
    issues = {}
    for name in names:
        try:
            issues[name] = core.footprint_issues(_analyze(cfg, name, stats)[2])
        except service.ServiceError as e:
            issues[name] = [["agir", str(e)]]
    if len(CACHE) != before:
        _save_cache()
    return {"issues": issues}


def _change(text, r, body):
    density = body.get("density")
    drawings = body.get("drawings")
    attr = body.get("attr") is not False
    if "kind" in body:                                             # pencere programındaki "Öznitelikler" seçimi
        kind = body["kind"] if body["kind"] in core.ATTR_TYPES else ""
        attr = core.compose_attr(kind, [f for f in body.get("flags") or [] if f in core.ATTR_FLAG_NAMES], r["geo"]["attr"] or [])
    return core.apply_footprint_changes(text, r, density if density in core.DENSITY_KEYS else None, attr,
                                        bool(r.get("draw_why")) if drawings is None else bool(drawings))


def _edit(text, r, body, source=None):
    """source: kopyalanan şekillerin alındığı (solda görünen) metin; yoksa dosyanın kendisi.
    Seçenekler ve elle yapılanlar uygulanır. Dönüş: (yeni metin, işaretler, sonrası şekilleri, kopyaların noktaları)."""
    if body.get("shift") is not False and r.get("shift"):
        text, r = r["shift"]["text"], r["shift"]["r"]
    new = _change(text, r, body)
    source = source or text
    before = core.selectable_shapes(source)
    after = core.selectable_shapes(core.strip_marks(new))
    keys = {core.shape_key(after[i]) for i in body.get("deleted") or [] if 0 <= int(i) < len(after)}
    out = core.delete_shapes(new, keys)
    items = [c for c in body.get("copies") or [] if 0 <= int(c["src"]) < len(before) and c["layer"] in core.COPY_LAYERS]
    groups = {}                                                     # birlikte yapıştırılanlar ortak merkezle döner/ölçeklenir
    for c in items:
        groups.setdefault(c.get("group"), []).extend(before[int(c["src"])]["pts"])
    copies, moves, sources, points = {}, {}, {}, []
    for cid, c in enumerate(items):
        pts = groups[c.get("group")]
        centre = [(min(p[i] for p in pts) + max(p[i] for p in pts)) / 2 for i in (0, 1)]
        move = (float(c.get("dx") or 0), float(c.get("dy") or 0), min(20.0, max(0.05, float(c.get("scale") or 1))),
                int(c.get("angle") or 0), *centre)
        copies[cid], moves[cid], sources[cid] = c["layer"], move, int(c["src"])
        points.append(core.move_points(before[int(c["src"])]["pts"], move))
    out = core.copy_shapes(out, source, copies, moves, sources)
    marks = body.get("marks")
    if marks is None:
        marks = core.read_marks(text)
    else:
        marks = [{"kind": m["kind"], "x": float(m["x"]), "y": float(m["y"]), "size": min(20.0, max(0.2, float(m["size"]))),
                  "angle": int(m["angle"]) % 360, "layers": [x for x in m.get("layers") or [] if x in core.COPY_LAYERS]}
                 for m in marks if m.get("kind") in core.MARK_KINDS]
        out = core.set_marks(out, marks)
    return out, marks, after, points


def missing_wrl(cfg):
    """Footprint'lerin kullandığı, WRL'si olmayan STEP modelleri."""
    folder = _folder(cfg)
    paths = {k: (cfg.get(k) or "").strip() for k in ("pretty_dir", "model_dir", "model_var")}
    paths["project_root"] = ""
    todo = {}
    _load()
    stats = _stats(folder)
    for name in sorted(stats):
        try:
            known = CACHE.get(_key(folder, name, paths, stats))
            if known:
                geo = known[1]["geo"]
            else:
                with open(os.path.join(folder, name + ".kicad_mod"), encoding="utf-8") as f:
                    geo = core.fp_geometry(f.read())
            model = core.resolve_model(geo["models"][0][1], folder, paths) if geo["models"] else ""
        except Exception:  # noqa
            continue
        stem, ext = os.path.splitext(model)
        if ext.lower() in step2wrl.STEP_EXT and not os.path.exists(core.wrl_of(model)):
            todo[os.path.normcase(model)] = (model, core.wrl_of(model))
    return list(todo.values())


def wrl(cfg, body):
    """Boş gövde: üretilecekler. {"step": yol}: o model için WRL üretir (yalnız listedekiler)."""
    todo = missing_wrl(cfg)
    step = body.get("step")
    if not step:
        return {"todo": [s for s, _t in todo], "cli": bool(todo and step2wrl.find_kicad_cli())}
    target = next((t for s, t in todo if s == step), None)
    cli = step2wrl.find_kicad_cli()
    if not target or not cli:
        raise service.ServiceError("WRL üretilemedi: model listede yok ya da kicad-cli bulunamadı.")
    error = step2wrl.convert(Path(step), Path(target), cli)
    forget()                                          # model ölçüsü artık okunabilir
    if error:
        raise service.ServiceError(str(error))
    return {"written": target}


def delete(cfg, body, originals):
    """Listedeki ✕: onaysız çağrı yalnız planı döndürür. Silmeden önce dosya klasörün yedek dosyasına alınır."""
    folder, name = _folder(cfg), str(body.get("name") or "")
    if name not in core.list_footprints(folder):
        raise service.ServiceError("Footprint bulunamadı: " + name)
    path = os.path.join(folder, name + ".kicad_mod")
    if core.is_kicad_file(path):
        raise service.ServiceError(core.KICAD_LOCKED)
    if body.get("confirm") is not True:
        return {"deleted": False, "used_by": _users(cfg, name), "backup": core._fp_backups(path)[0]}
    backup = core.backup_footprint(path)
    os.remove(path)
    try:
        os.remove(core._original_path(path))                   # saklanan asıl çizim yeni bir aynı adlı parçaya kalmasın
    except OSError:
        pass
    originals.pop(path, None)
    SPENT.discard(path)
    return {"deleted": True, "backup": backup}


def _users(cfg, name):
    """Sembol kütüphanesinde bu footprint'i kullanan semboller (onay sorusunda gösterilir)."""
    try:
        with open((cfg.get("library") or "").strip(), encoding="utf-8") as f:
            symbols = core.top_symbols(core.parse_sexpr(f.read()))
        return [str(s[1]) for s in symbols if service._prop_text(core._prop_nodes(s), "Footprint").split(":")[-1] == name]
    except Exception:  # noqa  (kütüphane yok ya da okunamıyor: silme yine sorulur)
        return []


def _view(text, new=False):
    view = core.footprint_view(text, new)
    points = [p for poly in view["polys"] for p in poly[0]] + [p for line in view["lines"] for p in line[:2]]
    points += [(c[0] + k * rad, c[1] + k * rad) for c, rad, _ in view["circles"] for k in (-1, 1)]
    xs, ys = [p[0] for p in points] or [0], [p[1] for p in points] or [0]
    return {"bounds": [min(xs), min(ys), max(xs), max(ys)], "pins": view.get("pins", []), "layers": view["layers"],
            **{k: view[k] for k in ("polys", "lines", "circles")}}


SPENT = set()      # geri alınmış ve sonra yeniden kaydedilmemiş footprint dosyaları: yedek duruyor ama "Geri al" yeniden değişiklik getirirdi


def can_undo(path, originals):
    """"Geri al" yalnız geri alınacak bir şey varsa açık: bu oturumda kaydedildi ya da yedekte son hâli var (ve o az önce geri alınmadı)."""
    if path in originals:
        return True
    if path in SPENT:
        return False
    try:
        return os.path.basename(path) in core._fp_backups(path)[1]
    except OSError:
        return False


def show(cfg, body, colors, originals=None):
    _path, text, r = _analyze(cfg, str(body.get("name") or ""))
    original = core.original_footprint(_path)
    left = original or text
    new, marks, after, points = _edit(text, r, body, left)
    shape = lambda sh: {"pts": sh["pts"], "layer": sh["layer"]}                      # noqa: E731
    shift = r.get("shift")
    return {"issues": core.footprint_issues(r), "changed": new != text, "drawings": bool(r.get("draw_why")),
            "attr": r.get("attr_new") or "", "file_attr": r["geo"]["attr"] or [], "outside": r.get("model_outside") or "",
            "chosen_attr": r["attr_new"].split() if r.get("attr_new") else r["geo"]["attr"] or [],
            "after_issues": core.footprint_issues(r if new == text else core.analyze_footprint_text(new, _folder(cfg), str(body.get("name")), _paths(cfg))),
            "shift": f"{shift['dx']:+.2f} / {shift['dy']:+.2f} mm" if shift else "",
            "can_undo": can_undo(_path, originals if originals is not None else {}), "colors": colors, "before": _view(left), "after": _view(new, True), "original": original is not None,
            "before_shapes": [shape(x) for x in core.selectable_shapes(left)], "after_shapes": [shape(x) for x in after],
            "marks": marks, "mark_points": [core.mark_polygon(m) for m in marks], "copy_points": points,
            "copy_layers": list(core.COPY_LAYERS)}


def save(cfg, body, originals):
    path, text, r = _analyze(cfg, str(body.get("name") or ""))
    new = _edit(text, r, body, core.original_footprint(path))[0]
    if new == text:
        return {"written": False}
    if core.is_kicad_file(path):
        raise service.ServiceError(core.KICAD_LOCKED)
    backup = core.backup_footprint(path)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(new)
    originals.setdefault(path, text)
    SPENT.discard(path)
    return {"written": True, "backup": backup}


def undo(cfg, body, originals):
    """Tek "Geri al": bu oturumda kaydedildiyse ilk hâline, değilse yedek dosyasındaki son hâline. Kullanıcı yedek seçmez."""
    path = _analyze(cfg, str(body.get("name") or ""))[0]
    if core.is_kicad_file(path):
        raise service.ServiceError(core.KICAD_LOCKED)
    if path in originals:
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(originals.pop(path))
    else:
        try:
            core.restore_footprint(path)
        except (ValueError, OSError):
            raise service.ServiceError("Geri alınacak bir kayıt yok.")
    SPENT.add(path)
    return {"written": True}
