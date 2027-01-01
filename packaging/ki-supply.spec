# -*- mode: python ; coding: utf-8 -*-
"""Windows MSI için: ki-supply (konsolsuz), ki-supply-cli ve ki-supply-mcp tek klasörde; ortak dosyalar bir kez bulunur.
Derleme: python packaging/msi.py   (ya da: pyinstaller --noconfirm packaging/ki-supply.spec)"""
import os
import sys

HERE = SPECPATH                                  # PyInstaller bu değişkeni verir: .spec dosyasının klasörü
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import build                                     # noqa: E402  (geos_files)
from PyInstaller.utils.hooks import collect_submodules, copy_metadata  # noqa: E402

libs, lic = build.geos_files()
common = dict(
    pathex=[HERE, ROOT],                                                       # kurulu eski kopya değil, bu klasördeki kaynak alınır
    binaries=[(f, "shapely.libs") for f in libs],                              # numpy ve shapely yerine geos_shim + GEOS kitaplığı
    datas=[(lic, "geos"), (os.path.join(ROOT, "ki_supply", "web"), "ki_supply/web"),   # tarayıcı arayüzünün sayfası
           (os.path.join(ROOT, "languages", "template.json"), "languages")]    # dil şablonu: kuruluma da girer
          + copy_metadata("JLC2KiCadLib"),           # içe aktarılırken kendi sürümünü okur; olmazsa EasyEDA indirmesi çalışmaz
    hiddenimports=["geos_shim"] + collect_submodules("JLC2KiCadLib"),
    runtime_hooks=[os.path.join(HERE, "rthook_geos.py")],
    excludes=["numpy", "shapely"],
)
ICON = os.path.join(HERE, "ki-supply.ico")
PROGRAMS = (("ki-supply", "gui_entry.py", False),                              # konsolsuz: kısayoldan siyah pencere açılmaz
            ("ki-supply-cli", "cli_entry.py", True),
            ("ki-supply-mcp", "mcp_entry.py", True))

analyses = [Analysis([os.path.join(HERE, entry)], **common) for _, entry, _ in PROGRAMS]
MERGE(*[(a, os.path.splitext(entry)[0], name) for a, (name, entry, _) in zip(analyses, PROGRAMS)])

parts = []
for a, (name, _, console) in zip(analyses, PROGRAMS):
    parts += [EXE(PYZ(a.pure), a.scripts, [], exclude_binaries=True, name=name, console=console, icon=ICON), a.binaries, a.datas]
COLLECT(*parts, strip=False, upx=False, name="ki-supply")
