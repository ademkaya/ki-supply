"""GEÇİCİ: tek bir sistemde testler, gerçek EasyEDA indirmesi ve arayüzün açılışı. Sonuç 'annotation' olarak yazılır."""
import os, platform, re, shutil, subprocess, sys, tempfile, time, urllib.request

failed = []


def note(title, text, ok):
    body = text[-3500:].replace("%", "%25").replace("\r", "").replace("\n", "%0A")
    print(f"::{'notice' if ok else 'error'} title={title}::{body}", flush=True)
    if not ok:
        failed.append(title)


note("sistem", f"{platform.platform()} | {platform.machine()} | Python {platform.python_version()}", True)
os.environ["KI_SUPPLY_CONFIG_DIR"] = tempfile.mkdtemp()

r = subprocess.run([sys.executable, "-m", "pytest", "-rf", "--timeout", "120", "--timeout-method", "thread", "-p", "no:cacheprovider"],
                   capture_output=True, text=True, errors="replace")
out = r.stdout + r.stderr
print(out)
keep = [l for l in out.splitlines() if re.search(r'^FAILED|^ERROR| passed| failed|Timeout|test_\w+\.py", line|^E ', l)]
note("testler", "\n".join(keep[-45:]), r.returncode == 0)

skipped, last = [], out
for _ in range(4):                       # yalnız TANI: takılan dosya ayrılıp kalan testlerin sonucu da görülür
    m = re.findall(r'File ".*[/\\](test_\w+\.py)", line', last)
    if " passed" in last or not m:
        break
    skipped.append("--deselect=test/" + m[0])
    r = subprocess.run([sys.executable, "-m", "pytest", "-rf", "--timeout", "120", "--timeout-method", "thread", "-p", "no:cacheprovider", *skipped],
                       capture_output=True, text=True, errors="replace")
    last = r.stdout + r.stderr
    keep = [l for l in last.splitlines() if re.search(r'^FAILED|^ERROR| passed| failed|Timeout|test_\w+\.py", line|^E ', l)]
    note("kalan-testler", " ".join(skipped) + "\n" + "\n".join(keep[-30:]), r.returncode == 0)

try:
    from ki_supply import core, symbol_preview
    parts = []
    for lcsc in ("C5456169", "C5125085"):
        r = core.easyeda_fetch(lcsc, tempfile.mkdtemp())
        shapes = symbol_preview.shapes(core.easyeda_gfx(r["sym"], lcsc)["subs"]) if r["sym"] else []
        pins = sum(s[0] == "pin" for s in shapes)
        parts.append(f"{lcsc}: sembol {len(shapes)} sekil, {pins} pin; footprint {bool(r['fp'])}; 3D {bool(r['model'])} {r.get('reason', '')}")
    note("easyeda", "\n".join(parts), all(" 0 pin" not in p and "False" not in p for p in parts))
except BaseException as e:
    note("easyeda", repr(e), False)

if os.name == "nt":                          # ilk açılıştaki 'hangi tarayıcı' penceresine başsız makinede yanıt verilemez
    from ki_supply import webbrowsers
    webbrowsers.remember(webbrowsers.DEFAULT)
log = tempfile.mktemp()
with open(log, "w") as f:
    p = subprocess.Popen([shutil.which("ki-supply")], stdout=f, stderr=f, env=dict(os.environ, BROWSER="true", PYTHONUNBUFFERED="1", PYTHONFAULTHANDLER="1"))
    url = None
    started = time.time()
    for _ in range(90):
        time.sleep(1)
        m = re.search(r"http://127\.0\.0\.1:\d+/\?t=\S+", open(log, errors="replace").read())
        if m:
            url = m.group(0)
            break
    waited = round(time.time() - started)
    if not url and os.name != "nt":
        import signal
        p.send_signal(signal.SIGABRT)                # adres yazılmadıysa nerede beklediğini yığın dökümü gösterir
        time.sleep(3)
    try:
        code = urllib.request.urlopen(url, timeout=20).status
    except Exception as e:
        code = repr(e)
    p.kill()
note("arayuz", f"HTTP {code}; adres {waited} sn sonra\n" + ("" if code == 200 else open(log, errors="replace").read()[-2500:]), code == 200)
sys.exit(1 if failed else 0)
