"""Windows MSI üretir:  python packaging/msi.py [--wix YOL] [--skip-build]   (proje kökünden)

Gerekenler: PyInstaller, WiX 6 (dotnet tool install --global wix --version 6.0.2) ve
WixToolset.UI.wixext and WixToolset.Util.wixext (wix extension add --global WixToolset.UI.wixext/6.0.2, same for Util).
Çıktı: dist/ki-supply-<sürüm>-x64.msi (yanında dist/ki-supply klasörü: üç program)."""
import argparse
import os
import re
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)


def msi_version():
    text = open(os.path.join(ROOT, "ki_supply", "__init__.py"), encoding="utf-8").read()
    return re.search(r'__version__\s*=\s*"([^"]+)"', text).group(1)


def license_rtf(text):
    """Kurulum sihirbazının lisans ekranı RTF ister; ASCII dışı harfler \\uN? olarak yazılır."""
    out = []
    for c in text:
        if c in "\\{}":
            out.append("\\" + c)
        elif c == "\n":
            out.append("\\par\n")
        elif c == "\r":
            continue
        elif ord(c) < 128:
            out.append(c)
        else:
            out.append("\\u%d?" % ord(c))
    return "{\\rtf1\\ansi\\deff0{\\fonttbl{\\f0 Arial;}}\\f0\\fs20 " + "".join(out) + "}"


def install_size_mb(folder):
    """Kurulacak dosyaların toplam boyutu (MB, yukarı yuvarlanır)."""
    total = sum(os.path.getsize(os.path.join(d, f)) for d, _dirs, files in os.walk(folder) for f in files)
    return -(-total // (1024 * 1024))


def wix_args(wix, app_dir, version, rtf, icon, wxs, out):
    return [wix, "build", "-arch", "x64", "-culture", "en-US", "-ext", "WixToolset.UI.wixext", "-ext", "WixToolset.Util.wixext",
            "-loc", os.path.join(os.path.dirname(os.path.abspath(__file__)), "ki-supply.en-us.wxl"),
            "-bindpath", f"app={app_dir}", "-d", f"Version={version}", "-d", f"LicenseRtf={rtf}", "-d", f"IconFile={icon}",
            "-d", f"InstallSizeMB={install_size_mb(app_dir)}",
            "-o", out, wxs]


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--wix", default=shutil.which("wix") or "wix", help="wix.exe yolu")
    ap.add_argument("--skip-build", action="store_true", help="PyInstaller derlemesini atla (dist/ki-supply hazırsa)")
    args = ap.parse_args()
    dist, work = os.path.join(ROOT, "dist"), os.path.join(ROOT, "build")
    app = os.path.join(dist, "ki-supply")
    if not args.skip_build:
        subprocess.run([sys.executable, "-m", "PyInstaller", "--noconfirm", "--distpath", dist, "--workpath", work,
                        os.path.join(HERE, "ki-supply.spec")], check=True, cwd=ROOT)
    rtf = os.path.join(work, "license.rtf")
    os.makedirs(work, exist_ok=True)
    with open(rtf, "w", encoding="ascii") as f:
        f.write(license_rtf(open(os.path.join(ROOT, "LICENSE"), encoding="utf-8").read()))
    out = os.path.join(dist, f"ki-supply-{msi_version()}-x64.msi")
    subprocess.run(wix_args(args.wix, app, msi_version(), rtf, os.path.join(HERE, "ki-supply.ico"),
                            os.path.join(HERE, "ki-supply.wxs"), out), check=True, cwd=ROOT)
    print(out)


if __name__ == "__main__":
    main()
