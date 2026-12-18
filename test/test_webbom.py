"""Web arayüzünde BOM stok taraması: bırakılan dosya ya da yazılan yol."""
import base64
import http.client
import json

from ki_supply import core

from test_webapp import call, srv  # noqa: F401

CSV = "Ref;MPN\r\nR1;RC0402\r\nC1;CL05\r\nU1;NE555\r\n"


def upload(srv, name="kart.csv", text=CSV):
    return call(srv, "/api/bom/open", {"name": name, "data": base64.b64encode(text.encode()).decode()})


def fake_scan(api, path, mpn_col, dk_col, header, progress, stop, first_row=None, max_rows=30, on_result=None, **kw):
    """Her satırda bildirim yapar, stoğu 3. sütuna yazar."""
    tbl = core.BomTable(path)
    rows = list(range(first_row or 2, tbl.max_row() + 1))
    tbl.set(1, 3, "Mouser stok")
    for i, r in enumerate(rows[:2], 1):
        progress(i, len(rows), tbl.get(r, 2), None)
        tbl.set(r, 3, 100 + r)
        on_result(i, len(rows), r, tbl.get(r, 2), {"mouser": 100 + r}, None)
    tbl.save()
    out = dict(toplam=3, tarandı=len(rows[:2]), hepsinde_stokta=len(rows[:2]), hata=0, atlanan=0, dolduruldu=0,
               uyuşmazlık=0, durdu=False, hatalar=[])
    if len(rows) > 2:
        out["sonraki_satir"] = rows[2]
    return out


def finish(srv, bom, **columns):
    import time
    assert call(srv, "/api/bom/run", {"id": bom, **columns})[0] == 200
    for _ in range(200):
        state = call(srv, "/api/bom/status", {"id": bom})[1]
        if not state["running"]:
            return state
        time.sleep(0.05)
    raise AssertionError("tarama bitmedi")


def test_dropped_file_shows_its_columns_and_previews_without_scanning(srv, monkeypatch):
    monkeypatch.setattr(core, "scan_bom", lambda *a, **k: (_ for _ in ()).throw(AssertionError("tarandı")))
    status, out = upload(srv)
    assert status == 200 and out["columns"] == [["A", "Ref"], ["B", "MPN"]] and out["mpn"] == "B"
    status, plan = call(srv, "/api/bom/preview", {"id": out["id"], "mpn": "B"})
    assert status == 200 and plan["rows_found"] == 3


def test_scan_reports_every_row_and_runs_to_the_end(srv, monkeypatch):
    monkeypatch.setattr(core, "scan_bom", fake_scan)
    bom = upload(srv)[1]["id"]
    state = finish(srv, bom, mpn="B")                       # sunucu parçaları kendisi sürdürür
    assert state["done"] == state["total"] == 3 and state["error"] == ""
    assert [(r, v["Mouser stok"]) for r, v in state["rows"]] == [(2, 102), (3, 103), (4, 104)]
    assert [row[2] for row in state["table"][1:]] == ["102", "103", "104"]
    assert call(srv, "/api/bom/status", {"id": bom, "seen": 2})[1]["rows"] == state["rows"][2:]
    got = call(srv, "/api/bom/result", {"id": bom})[1]
    assert got["name"] == "kart_stock.csv" and "104" in base64.b64decode(got["data"]).decode("utf-8-sig")


def test_a_failing_scan_is_reported(srv, monkeypatch):
    def boom(*a, **k):
        raise ValueError("Dosya başka bir programda açık")
    monkeypatch.setattr(core, "scan_bom", boom)
    assert "açık" in finish(srv, upload(srv)[1]["id"], mpn="B")["error"]


def test_column_guess_never_takes_a_price_column_for_digikey(srv, env):
    cfg = core.load_config()
    cfg.update(bom_dk_col="D", bom_mpn_col="D")             # başka bir BOM'dan kalan sütun harfleri
    core.save_config(cfg)
    head = "Ref;Supplier 1;Supplier Part Number 1;Supplier Subtotal 1;Manufacturer Part Number 1\r\n"
    out = upload(srv, text=head + "R1;DigiKey;311-X-ND;0.09;RC0402\r\n")[1]
    assert (out["mpn"], out["dk"]) == ("E", "C")
    out = upload(srv, text=head + "R1;Mouser;603-X;0.09;RC0402\r\n")[1]
    assert out["dk"] == ""


def test_typed_path_writes_next_to_the_original_only(srv, tmp_path, monkeypatch):
    monkeypatch.setattr(core, "scan_bom", fake_scan)
    original = tmp_path / "kart.csv"
    original.write_bytes(CSV.encode())
    status, out = call(srv, "/api/bom/open", {"path": f'"{original}"'})
    assert status == 200 and finish(srv, out["id"], mpn="B")["error"] == ""
    assert original.read_bytes() == CSV.encode() and (tmp_path / "kart_stock.csv").is_file()


def test_bad_files_are_refused(srv):
    assert upload(srv, "kotu.exe")[0] == 400
    assert call(srv, "/api/bom/open", {"path": "yok.csv"})[0] == 400
    assert call(srv, "/api/bom/run", {"id": "uydurma", "mpn": "B"})[0] == 404
    name = upload(srv, "..\\..\\disari.csv")[1]["name"]      # dosya adındaki klasör yok sayılır
    assert name == "disari.csv"


def test_large_upload_needs_the_token_and_is_read_whole(srv):
    big = "Ref;MPN\r\n" + "R1;X\r\n" * 30000
    assert upload(srv, "buyuk.csv", big)[0] == 200
    assert call(srv, "/api/bom/open", {"name": "a.csv", "data": ""}, token="yanlis")[0] == 403


def test_opening_a_file_returns_its_rows_for_the_table(srv):
    assert upload(srv)[1]["table"][:2] == [["Ref", "MPN"], ["R1", "RC0402"]]
