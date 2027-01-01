"""GEÇİCİ: macOS ve Windows'ta testler, paketleme, arayüz ve ilk açılış kısayolu. Sonuç 'annotation' olarak yazılır."""
import os, platform, re, shutil, subprocess, sys, tempfile, time, urllib.request
from pathlib import Path

failed = []


def note(title, text, ok):
    body = text[-3800:].replace("%", "%25").replace("\r", "").replace("\n", "%0A")
    print(f"::{'notice' if ok else 'error'} title={title}::{body}", flush=True)
    if not ok:
        failed.append(title)


def pytest(*args):
    r = subprocess.run([sys.executable, "-m", "pytest", "-rf", "--timeout", "90", "--timeout-method", "thread", "-p", "no:cacheprovider", *args],
                       capture_output=True, text=True, errors="replace")
    out = r.stdout + r.stderr
    print(out)
    return r.returncode, out


def brief(out):
    return "\n".join([l for l in out.splitlines() if re.search(r'^FAILED|^ERROR| passed| failed|Timeout|test_\w+\.py", line|^E |^IZ ', l)][-45:])


note("sistem", f"{platform.platform()} | {platform.machine()} | Python {platform.python_version()}", True)
profile = tempfile.mkdtemp()
os.environ["KI_SUPPLY_CONFIG_DIR"] = profile
code, out = pytest()
note("testler", brief(out), code == 0)

if code and " passed" not in out:                       # TANI: takılan test nerede bekliyor
    t = Path("test/test_fp_window.py")
    original = t.read_text(encoding="utf-8")
    t.write_text(original.replace('        if "Kaydet" not in buttons:', '        print("IZ wait", len(step), sorted(buttons), finished.winfo_exists(), flush=True)\n        if "Kaydet" not in buttons:'), encoding="utf-8")
    c2, o2 = pytest("-s", "test/test_fp_window.py")
    t.write_text(original, encoding="utf-8")
    lines = o2.splitlines()
    note("tani", "\n".join([l for l in lines if l.startswith("IZ ")][:25] + [l for l in lines if re.search(r'File "|^    |passed|failed', l)][-30:]), False)
    c3, o3 = pytest("--deselect=test/test_fp_window.py")
    note("kalan-testler", brief(o3), c3 == 0)

os.environ.pop("KI_SUPPLY_CONFIG_DIR")                  # gerçek ilk açılış: varsayılan ayar klasörü
from ki_supply import webbrowsers
if os.name == "nt":                                     # 'hangi tarayıcı' penceresine başsız makinede yanıt verilemez
    webbrowsers.remember(webbrowsers.DEFAULT)
log = tempfile.mktemp()
with open(log, "w") as f:
    p = subprocess.Popen([shutil.which("ki-supply")], stdout=f, stderr=f, env=dict(os.environ, BROWSER="true", PYTHONUNBUFFERED="1"))
    url, started = None, time.time()
    for _ in range(90):
        time.sleep(1)
        m = re.search(r"http://127\.0\.0\.1:\d+/\?t=\S+", open(log, errors="replace").read())
        if m:
            url = m.group(0)
            break
    waited = round(time.time() - started)
    try:
        http = urllib.request.urlopen(url, timeout=20).status
    except Exception as e:
        http = repr(e)
    time.sleep(12)                                       # kısayol arka planda yazılır
    p.kill()
note("arayuz", f"HTTP {http}; adres {waited} sn sonra", http == 200)
if os.name == "nt":
    q = subprocess.run(["powershell", "-NoProfile", "-Command",
                        "$p=Join-Path ([Environment]::GetFolderPath('Desktop')) 'ki-supply.lnk'; $s=(New-Object -ComObject WScript.Shell).CreateShortcut($p); "
                        "\"$(Test-Path $p)|$($s.TargetPath)|$($s.IconLocation)\""], capture_output=True, text=True)
    note("kisayol", q.stdout + q.stderr, q.stdout.startswith("True|") and "ki-supply" in q.stdout and "favicon.ico" in q.stdout)
sys.exit(1 if failed else 0)
