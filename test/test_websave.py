"""Web arayüzünde kaydetme seçenekleri ve kaydetmeden model indirme. Ağ yok."""
import os

from ki_supply import core, service

from test_webapp import call, srv  # noqa: F401


def save_once(srv, **extra):
    found = call(srv, "/api/search", {"query": "C25804"})[1]
    return found, call(srv, "/api/save", dict(id=found["id"], **extra))


def symbols(env):
    return [str(s[1]) for s in core.top_symbols(core.parse_sexpr(open(env["library"], encoding="utf-8").read()))]


def test_existing_part_offers_only_what_the_program_allows(srv, env):
    found, (status, _) = save_once(srv)
    assert status == 200 and found["choices"] == []
    again = call(srv, "/api/search", {"query": "C25804"})[1]
    assert again["can_save"] and again["choices"] == ["overwrite"]          # ad üretici numarasını zaten içeriyor
    assert call(srv, "/api/save", {"id": again["id"]})[0] == 400             # seçim verilmeden yazılmaz
    assert call(srv, "/api/save", {"id": again["id"], "duplicate": "overwrite"})[0] == 200 and len(symbols(env)) == 1


def test_unknown_duplicate_choice_is_refused(srv, env):
    assert save_once(srv, duplicate="sil")[1][0] == 400 and not os.path.exists(env["library"])


def test_model_can_be_fetched_before_saving(srv, env, monkeypatch):
    seen = []

    def download(lcsc, ui):
        import tempfile
        tmp = tempfile.mkdtemp()
        seen.append(lcsc)
        return {"sym": "x", "fp": "", "fp_name": "", "model": "m.step"}, tmp
    monkeypatch.setattr(service, "_download_easyeda", download)
    real = service.add_part
    monkeypatch.setattr(service, "add_part", lambda cfg, *a, **k: seen.append(cfg["easyeda_enabled"])
                        or real(dict(cfg, easyeda_enabled=False), *a, **k))
    found = call(srv, "/api/search", {"query": "C25804"})[1]
    out = call(srv, "/api/model_preview", {"id": found["id"]})[1]
    assert out["files"] == ["sembol çizimi", "3D model"] and not os.path.exists(env["library"])
    assert call(srv, "/api/save", {"id": found["id"]})[0] == 200
    assert seen[-1] is True                        # indirilen dosyalar kayıtta yazılır


def test_downloaded_footprint_is_written_on_save(srv, env, monkeypatch):
    import tempfile
    from test_webapp import MOD

    def download(lcsc, ui):
        tmp = tempfile.mkdtemp()
        path = os.path.join(tmp, "R1.kicad_mod")
        open(path, "w", encoding="utf-8").write(MOD)
        return {"sym": "", "fp": path, "fp_name": "R1", "model": "", "gfx": None}, tmp
    monkeypatch.setattr(service, "_download_easyeda", download)
    cfg = core.load_config()
    cfg["easyeda_enabled"] = False
    core.save_config(cfg)
    found = call(srv, "/api/search", {"query": "C25804"})[1]
    shown = call(srv, "/api/model_preview", {"id": found["id"]})[1]
    assert shown["footprint"]["name"] == "R1"
    status, out = call(srv, "/api/save", {"id": found["id"]})
    assert status == 200, out
    assert os.path.isfile(os.path.join(env["pretty_dir"], "R1.kicad_mod"))


DRAWING = """(kicad_symbol_lib (version 20210201) (generator t)
  (symbol "NE555" (symbol "NE555_1_1"
      (rectangle (start -5 5) (end 5 -5) (fill (type background)))
      (pin input line (at -7.54 0 0) (length 2.54) (name "GND") (number "1")))))"""


def test_downloaded_symbol_drawing_is_shown_before_saving(srv, env, monkeypatch):
    import tempfile
    from pathlib import Path

    def download(lcsc, ui):
        tmp = tempfile.mkdtemp()
        path = os.path.join(tmp, "easyeda.kicad_sym")
        open(path, "w", encoding="utf-8").write(DRAWING)
        return {"sym": path, "fp": "", "fp_name": "", "model": "", "gfx": core.easyeda_gfx(path, lcsc)}, tmp
    monkeypatch.setattr(service, "_download_easyeda", download)
    found = call(srv, "/api/search", {"query": "C25804"})[1]
    status, out = call(srv, "/api/model_preview", {"id": found["id"]})
    assert status == 200, out
    kinds = [s[0] for s in out["symbol"]]
    assert kinds == ["rect", "pin"] and out["symbol"][1][2][1] == "1"
    page = (Path(core.__file__).parent / "web" / "index.html").read_text(encoding="utf-8")
    assert "symbol(r.symbol)" in page
