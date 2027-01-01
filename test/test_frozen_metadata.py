"""Hazır dosyalar (PyInstaller): JLC2KiCadLib içe aktarılırken kendi sürümünü paket bilgisinden (metadata) okur;
paket bilgisi derlemeye girmezse EasyEDA footprint/3D indirmesi çalışmaz."""
import os
import sys

import pytest

PACKAGING = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "packaging")


@pytest.mark.parametrize("target", ["gui", "mcp", "cli"])
def test_single_file_builds_copy_the_jlc2kicadlib_metadata(target, monkeypatch):
    monkeypatch.syspath_prepend(PACKAGING)
    sys.modules.pop("build", None)
    import build
    args = build.arguments(target)
    assert ("--copy-metadata", "JLC2KiCadLib") in list(zip(args, args[1:]))


def test_msi_spec_copies_the_jlc2kicadlib_metadata():
    with open(os.path.join(PACKAGING, "ki-supply.spec"), encoding="utf-8") as f:
        assert 'copy_metadata("JLC2KiCadLib")' in f.read()
