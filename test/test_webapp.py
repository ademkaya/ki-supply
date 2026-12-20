"""Web arayüzünün yerel sunucusu: güvenlik, okuma, yazmadan önizleme, kaydetme."""
import http.client
import json
import os
import threading
import urllib.parse

import pytest

from ki_supply import core, ops, service, webapp

from conftest import fake_lcsc_result

MOD = ('(footprint "R1" (layer "F.Cu")\n (pad "1" smd rect (at -1 0) (size 1 1.2) (layers "F.Cu"))\n'
       ' (pad "2" smd rect (at 1 0) (size 1 1.2) (layers "F.Cu"))\n)\n')


@pytest.fixture
def srv(env, monkeypatch):
    monkeypatch.setattr(service, "_search", lambda cfg, q, d=None, lcsc=True: fake_lcsc_result())
    s = webapp.make_server(port=0)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    yield s
    s.shutdown()
    s.server_close()


def call(s, path, body=None, token=None, host=None):
    c = http.client.HTTPConnection("127.0.0.1", s.server_port, timeout=30)
    headers = {"X-Token": s.token if token is None else token, "Content-Type": "application/json"}
    if host:
        headers["Host"] = host
    c.request("GET" if body is None else "POST", path, None if body is None else json.dumps(body), headers)
    r = c.getresponse()
    raw = r.read()
    c.close()
    return r.status, (json.loads(raw) if r.getheader("Content-Type", "").startswith("application/json") else raw.decode())


def test_listens_only_on_the_local_machine_and_serves_the_page(srv):
    assert srv.server_address[0] == "127.0.0.1"
    status, page = call(srv, "/", token="")
    assert status == 200 and "<title>ki-supply – KiCad part adder</title>" in page


def test_api_needs_the_session_token_and_a_local_host_name(srv):
    assert call(srv, "/api/library", token="")[0] == 403
    assert call(srv, "/api/library", token="x")[0] == 403
    assert call(srv, "/api/library", host="kotu.example")[0] == 403
    assert call(srv, "/api/save", body={"id": "1"}, token="x")[0] == 403


def test_no_file_outside_the_page_is_served(srv):
    for path in ("/../core.py", "/..%2fcore.py", "/web/index.html", "/ayar.json"):
        assert call(srv, path)[0] == 404, path


def test_search_previews_without_writing_then_save_writes(srv, env):
    status, found = call(srv, "/api/search", {"query": "C25804"})
    assert status == 200 and found["preview"]["will_write"], found
    assert not os.path.exists(env["library"])                        # arama ve önizleme hiçbir şey yazmaz
    assert found["info"] and found["preview"]["fields"]
    assert call(srv, "/api/save", {"id": "yok"})[0] == 404
    status, saved = call(srv, "/api/save", {"id": found["id"]})
    assert status == 200 and saved["written"], saved
    assert os.path.exists(env["library"])
    assert call(srv, "/api/save", {"id": found["id"]})[0] == 404     # aynı önizleme iki kez yazılmaz
    name = saved["symbol_name"]
    status, lib = call(srv, "/api/library")
    assert [p["name"] for p in lib["parts"]] == [name] and lib["library"] == env["library"]
    status, part = call(srv, "/api/part?name=" + urllib.parse.quote(name))
    assert part["fields"]["Value"] and part["info"] and part["symbol"]


def test_part_has_footprint_drawing_and_saved_info(srv, env):
    with open(os.path.join(env["pretty_dir"], "R1.kicad_mod"), "w", encoding="utf-8") as f:
        f.write(MOD)
    with open(env["library"], "w", encoding="utf-8") as f:
        f.write('(kicad_symbol_lib (version 20231120) (generator "t")\n (symbol "A" (property "Footprint" "udmu:R1" (at 0 0 0))\n'
                '  (symbol "A_0_1" (rectangle (start -1 1) (end 1 -1)))))\n')
    ops.save_part_info(env["model_dir"], "A", "Stok (adet) : 42")
    part = call(srv, "/api/part?name=A")[1]
    assert "42" in part["info"] and part["symbol"][0][0] == "rect"
    assert part["footprint"]["name"] == "R1" and part["footprint"]["pins"] and len(part["footprint"]["bounds"]) == 4
    assert call(srv, "/api/part?name=YOK")[0] == 400


def test_api_keys_never_reach_the_page(srv, env):
    cfg = core.load_config()
    cfg.update(mouser_key="GIZLI-ANAHTAR-1", dk_secret="GIZLI-ANAHTAR-2")
    core.save_config(cfg)
    texts = [json.dumps(call(srv, p)[1]) for p in ("/api/library",)]
    texts.append(json.dumps(call(srv, "/api/search", {"query": "C25804"})[1]))
    assert not any("GIZLI" in t for t in texts)


def use_local(env, tmp_path, name="proje"):
    folder = tmp_path / name
    folder.mkdir()
    ops.set_local_library_path(env, str(folder), None, trusted=True)
    return folder


def test_follows_the_same_local_library_as_the_window(srv, env, tmp_path):
    folder = use_local(env, tmp_path)
    lib = call(srv, "/api/library")[1]
    assert lib["target"] == "local" and str(folder) in lib["library"]
    assert [t["kind"] for t in lib["targets"]] == ["default", "local"]
    found = call(srv, "/api/search", {"query": "C25804"})[1]
    assert str(folder) in found["preview"]["library"]
    assert call(srv, "/api/save", {"id": found["id"]})[0] == 200
    assert not os.path.exists(env["library"])                       # varsayılana yazılmadı
    assert len(call(srv, "/api/library")[1]["parts"]) == 1


def test_target_can_be_switched(srv, env, tmp_path):
    use_local(env, tmp_path)
    assert call(srv, "/api/target", {"kind": "default"})[0] == 200
    assert call(srv, "/api/library")[1]["library"] == env["library"]
    assert call(srv, "/api/target", {"kind": "local"})[0] == 200
    assert call(srv, "/api/library")[1]["target"] == "local"
    assert call(srv, "/api/target", {"kind": "baska"})[0] == 400


def test_save_is_refused_when_the_target_changed_after_the_search(srv, env, tmp_path):
    found = call(srv, "/api/search", {"query": "C25804"})[1]
    folder = use_local(env, tmp_path)                               # başka yerden (pencere, CLI) hedef değişti
    status, out = call(srv, "/api/save", {"id": found["id"]})
    assert status == 400 and "Hedef" in out["error"]
    assert not os.path.exists(env["library"]) and not list(folder.rglob("*.kicad_sym"))[1:]


def test_missing_local_folder_never_falls_back_to_the_default(srv, env, tmp_path):
    import shutil
    shutil.rmtree(use_local(env, tmp_path))
    lib = call(srv, "/api/library")[1]
    assert lib["error"] and lib["parts"] == []
    assert call(srv, "/api/search", {"query": "C25804"})[0] == 400


def test_geometry_warnings_do_not_reach_the_terminal():
    import warnings
    with warnings.catch_warnings(record=True) as seen:
        warnings.simplefilter("always")
        webapp.quiet_geometry_warnings()
        warnings.warn_explicit("divide by zero encountered in buffer", RuntimeWarning, "constructive.py", 1,
                               module="shapely.constructive")
    assert seen == []
