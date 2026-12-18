"""BOM dosyasının kaydı: resimli dosyada çoklu kayıt ve yarıda kesilen kayıtta asıl dosyanın korunması."""
import os
import zipfile

import pytest

from ki_supply import core


def _xlsx_with_image(path):
    import io

    import openpyxl
    from openpyxl.drawing.image import Image
    from PIL import Image as PILImage
    buf = io.BytesIO()
    PILImage.new("RGB", (8, 8), (200, 30, 30)).save(buf, format="PNG")
    buf.seek(0)
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["MPN"])
    ws.append(["PART001"])
    ws.add_image(Image(buf), "D2")
    wb.save(path)


def _loadable(path):
    """Dosyayı açıp kapatır (Windows açık dosyanın üzerine yazılmasına izin vermez)."""
    import openpyxl
    wb = openpyxl.load_workbook(path)
    values = {(c.row, c.column): c.value for row in wb.active.iter_rows() for c in row if c.value is not None}
    images = len(wb.active._images)
    wb.close()
    with zipfile.ZipFile(path) as z:
        names = z.namelist()
    return values, images, names


def test_repeated_saves_with_image_keep_a_valid_file(tmp_path):
    f = str(tmp_path / "bom.xlsx")
    _xlsx_with_image(f)
    t = core.BomTable(f)
    for i in range(3):                                    # tarama her 20 satırda ve sonunda kaydeder
        t.set(2, 5 + i, f"sonuc{i}")
        t.save()
        values, images, names = _loadable(f)
        assert "xl/workbook.xml" in names and "xl/media/image1.png" in names
        assert values[(2, 5 + i)] == f"sonuc{i}" and images == 1
    assert not os.path.exists(f + ".tmp")


def test_failed_save_leaves_the_original_untouched(tmp_path, monkeypatch):
    f = str(tmp_path / "bom.xlsx")
    _xlsx_with_image(f)
    before = open(f, "rb").read()
    t = core.BomTable(f)
    t.set(2, 5, "yarim")

    def broken_save(path):
        with open(path, "wb") as fh:                      # yarım dosya yazıp çöker
            fh.write(b"PK-yarim")
        raise ValueError("I/O operation on closed file.")
    monkeypatch.setattr(t.wb, "save", broken_save)
    with pytest.raises(ValueError):
        t.save()
    assert open(f, "rb").read() == before                 # asıl dosya aynen duruyor
    assert not os.path.exists(f + ".tmp")                 # artık dosya bırakılmıyor


def test_csv_save_is_atomic_too(tmp_path):
    f = str(tmp_path / "bom.csv")
    open(f, "w", encoding="utf-8", newline="").write("MPN;Not\r\nPART001;\r\n")
    t = core.BomTable(f)
    t.set(2, 2, "tamam")
    t.save()
    assert "tamam" in open(f, encoding="utf-8").read() and not os.path.exists(f + ".tmp")


def test_save_retries_when_the_file_is_briefly_locked(tmp_path, monkeypatch):
    f = str(tmp_path / "bom.xlsx")
    _xlsx_with_image(f)
    t = core.BomTable(f)
    t.set(2, 5, "tamam")
    real, calls = os.replace, []

    def flaky(src, dst):
        calls.append(1)
        if len(calls) < 3:
            raise PermissionError(5, "Access is denied")
        return real(src, dst)
    monkeypatch.setattr(os, "replace", flaky)
    monkeypatch.setattr(core.time, "sleep", lambda s: None)
    t.save()
    assert len(calls) == 3 and _loadable(f)[0][(2, 5)] == "tamam"


def test_save_gives_up_after_repeated_lock_and_keeps_original(tmp_path, monkeypatch):
    f = str(tmp_path / "bom.xlsx")
    _xlsx_with_image(f)
    before = open(f, "rb").read()
    t = core.BomTable(f)
    t.set(2, 5, "x")
    monkeypatch.setattr(os, "replace", lambda a, b: (_ for _ in ()).throw(PermissionError(5, "Access is denied")))
    monkeypatch.setattr(core.time, "sleep", lambda s: None)
    with pytest.raises(PermissionError):
        t.save()
    assert open(f, "rb").read() == before and not os.path.exists(f + ".tmp")
