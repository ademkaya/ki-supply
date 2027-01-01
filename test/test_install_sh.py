"""Linux kurulum betiği (install.sh): indirmeden önce sorar; hayır denirse hiçbir şey indirmez ve yazmaz."""
import os
import shutil
import subprocess
import sys

import pytest

SCRIPT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "install.sh")
pytestmark = pytest.mark.skipif(not sys.platform.startswith("linux"), reason="Linux kurulum betiği")


def run(tmp_path, answer, with_python, lang="en_US.UTF-8"):
    """Yalnız gereken araçların bulunduğu bir PATH ile çalıştırır; ağ araçları hata veren sahteleridir."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    for tool in ("sh", "dirname", "uname", "grep", "mkdir", "rm", "ln", "readlink", "mktemp", "tar", "sha256sum"):
        os.symlink(shutil.which(tool), bin_dir / tool)
    if with_python:
        os.symlink(sys.executable, bin_dir / "python3")
    for tool in ("curl", "wget"):
        fake = bin_dir / tool
        fake.write_text("#!/bin/sh\necho NETWORK >&2\nexit 9\n")
        fake.chmod(0o755)
    home = tmp_path / "home"
    home.mkdir()
    out = subprocess.run([shutil.which("sh"), SCRIPT], input=answer, capture_output=True, text=True, timeout=60,
                         env={"PATH": str(bin_dir), "HOME": str(home), "LANG": lang})
    return out, home


@pytest.mark.parametrize("answer", ["n\n", "\n", ""])
def test_without_python_it_asks_and_no_downloads_nothing(tmp_path, answer):
    out, home = run(tmp_path, answer, with_python=False)
    assert out.returncode == 1
    assert "Python 3.10" in out.stdout and "[y/N]" in out.stdout
    assert "NETWORK" not in out.stderr and not list(home.iterdir())


def test_with_python_it_still_asks_before_downloading_packages(tmp_path):
    out, home = run(tmp_path, "n\n", with_python=True)
    assert out.returncode == 1 and "[y/N]" in out.stdout
    assert not list(home.iterdir())


def test_turkish_system_is_asked_in_turkish(tmp_path):
    out, _home = run(tmp_path, "h\n", with_python=False, lang="tr_TR.UTF-8")
    assert "indirilsin mi" in out.stdout and "[e/H]" in out.stdout


def test_yes_without_python_goes_to_download(tmp_path):
    out, _home = run(tmp_path, "y\n", with_python=False)
    assert out.returncode != 0 and "NETWORK" in out.stderr
