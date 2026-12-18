"""Kayıt, daha önce indirilenleri yeniden indirmez (EasyEDA dosyaları, parça resmi)."""
import io

from ki_supply import core, service

from test_webapp import MOD, call, srv  # noqa: F401


def test_a_manually_downloaded_model_is_not_downloaded_again_on_save(srv, env, monkeypatch):
    calls = []

    def fetch(lcsc, tmp, log=None):
        calls.append(lcsc)
        path = f"{tmp}/R0603_TEST.kicad_mod"
        open(path, "w", encoding="utf-8").write(MOD)
        return {"sym": "", "fp": path, "fp_name": "R0603_TEST", "model": ""}

    monkeypatch.setattr(core, "easyeda_fetch", fetch)
    found = call(srv, "/api/search", {"query": "C25804"})[1]
    assert call(srv, "/api/model_preview", {"id": found["id"]})[0] == 200
    status, saved = call(srv, "/api/save", {"id": found["id"]})
    assert status == 200 and saved["written"], saved
    assert len(calls) == 1 and any("R0603_TEST" in str(f) for f in saved["files_written"]), saved


def test_the_part_image_is_downloaded_once(monkeypatch):
    from PIL import Image
    data = io.BytesIO()
    Image.new("RGB", (2, 2)).save(data, "PNG")
    calls = []

    class Reply:
        status_code, content = 200, data.getvalue()

    monkeypatch.setattr(core, "image_candidates", lambda res, order: [("", "http://x/a.png", "M")])
    monkeypatch.setattr(core.requests, "get", lambda url, **k: calls.append(url) or Reply())
    service.IMAGES.clear()
    assert service._part_image({}, []).size == (2, 2) and service._part_image({}, []).size == (2, 2)
    assert len(calls) == 1
