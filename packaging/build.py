"""Tek dosyalık sürümleri derler:  python packaging/build.py gui|mcp|cli  (proje kökünden)
                                 python packaging/build.py license HEDEF   (GEOS lisansını kopyalar)

numpy ve shapely pakete konmaz; yerlerine geos_shim + shapely paketindeki GEOS kitaplığı girer."""
import os
import shutil
import sys
from importlib.metadata import files

TARGETS = {                      # ad, pencere uygulaması mı, JLC2KiCadLib gerekir mi
    "gui": ("ki-supply", False, True),          # tarayıcı arayüzü: konsol açık kalır (adres ve Ctrl+C görünsün)
    "mcp": ("ki-supply-mcp", False, True),
    "cli": ("ki-supply-cli", False, True),
}
HERE = os.path.dirname(os.path.abspath(__file__))


def geos_files():
    """(GEOS kitaplık dosyaları, lisans dosyası) — kurulu shapely paketinden."""
    libs, lic = [], None
    for f in files("shapely") or []:
        name = f.name.lower()
        if ("shapely.libs" in f.parts or ".dylibs" in f.parts) and ("geos" in name or name.startswith("msvcp140")):
            libs.append(str(f.locate()))
        elif f.name == "LICENSE_GEOS":
            lic = str(f.locate())
    if not libs or not lic:
        sys.exit("GEOS dosyaları ya da LICENSE_GEOS shapely paketinde bulunamadı")
    return libs, lic


def arguments(target):
    name, windowed, jlc = TARGETS[target]
    libs, lic = geos_files()
    args = ["--noconfirm", "--onefile", "--name", name, "--paths", HERE, "--hidden-import", "geos_shim",
            "--runtime-hook", os.path.join(HERE, "rthook_geos.py"), "--exclude-module", "numpy", "--exclude-module", "shapely",
            "--add-data", lic + os.pathsep + "geos"]
    for f in libs:
        args += ["--add-binary", f + os.pathsep + "shapely.libs"]      # ayrı klasöre konursa geos DLL iki kez paketleniyor
    if target == "gui":      # tarayıcı arayüzünün sayfası paketin içine girmezse ki-supply açılır ama sayfayı bulamaz
        args += ["--add-data", os.path.join(os.path.dirname(HERE), "ki_supply", "web") + os.pathsep + "ki_supply/web"]
    if sys.platform == "win32":                                      # exe dosyasının simgesi (görev çubuğu, Başlat, masaüstü kısayolu)
        args += ["--icon", os.path.join(HERE, "ki-supply.ico")]
    if windowed:
        args.append("--windowed")
    if jlc:
        args += ["--collect-submodules", "JLC2KiCadLib", "--copy-metadata", "JLC2KiCadLib"]   # sürümünü paket bilgisinden okur
    return args + [os.path.join(HERE, target + "_entry.py")]


if __name__ == "__main__":
    if sys.argv[1] == "license":
        shutil.copyfile(geos_files()[1], sys.argv[2])
    else:
        import PyInstaller.__main__
        PyInstaller.__main__.run(arguments(sys.argv[1]))
