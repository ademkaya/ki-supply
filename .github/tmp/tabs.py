import os, re, subprocess, sys, tempfile, threading, time
from playwright.sync_api import sync_playwright

SERVER = ("import sys; from ki_supply import webbrowsers, ops; webbrowsers.open_url=lambda *a,**k: None; ops.first_run_shortcut=lambda: None; "
          "sys.argv=['ki-supply']; from ki_supply.launch import gui_main; gui_main()")

def start():
    env = dict(os.environ, KI_SUPPLY_CONFIG_DIR=tempfile.mkdtemp(), PYTHONUNBUFFERED="1", PYTHONIOENCODING="utf-8")
    p = subprocess.Popen([sys.executable, "-c", SERVER], env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
    url, lines = None, []
    while url is None:
        line = p.stdout.readline()
        if not line:
            raise RuntimeError("server did not start: " + " ".join(lines)[-200:])
        lines.append(line)
        m = re.search(r"http://127\.0\.0\.1:\d+/\?t=\S+", line)
        url = m and m.group(0)
    threading.Thread(target=p.stdout.read, daemon=True).start()
    return p, url

def exits(p, seconds=30):
    t = time.time()
    try:
        p.wait(seconds)
        return f"yes {time.time() - t:.0f}s"
    except subprocess.TimeoutExpired:
        p.kill()
        return "NO"

results = []
with sync_playwright() as pw:
    for name in ("firefox",):
        try:
            for how in ("server-killed",):
                p, url = start()
                b = getattr(pw, name).launch()
                page = b.new_page()
                page.goto(url)
                page.wait_for_timeout(4000)
                if how == "close-tab":
                    page.close(run_before_unload=True); r = exits(p)
                elif how == "close-browser":
                    b.close(); r = exits(p)
                elif how == "reload-then-close":
                    page.reload(); page.wait_for_timeout(10000)
                    alive = p.poll() is None
                    page.close(run_before_unload=True); r = f"alive after reload={alive}, then {exits(p)}"
                elif how == "server-killed":
                    p.kill(); p.wait()
                    t, r = time.time(), "page did NOT notice"
                    while time.time() - t < 60:
                        if page.is_closed():
                            r = f"tab closed itself after {time.time() - t:.1f}s"; break
                        try:
                            if page.query_selector("#gone"):
                                r = f"page shows closed message after {time.time() - t:.1f}s"; break
                            page.wait_for_timeout(200)
                        except Exception as e:
                            r = f"tab closed itself after {time.time() - t:.1f}s" if page.is_closed() else f"error {str(e)[:100]}"; break
                else:
                    bad = []
                    for w in (1366, 900, 800, 640, 480):
                        page.set_viewport_size({"width": w, "height": 700}); page.wait_for_timeout(300)
                        ok = page.evaluate("()=>{const b=document.querySelector('#save'); b.scrollIntoView({block:'nearest'}); const r=b.getBoundingClientRect(); return r.right<=innerWidth && r.left>=0 && r.bottom<=innerHeight && r.top>=0}")
                        if not ok: bad.append(w)
                    r = f"save unreachable at {bad}" if bad else "save reachable at all widths"
                    p.kill()
                results.append(f"{name} {how}: {r}")
                b.close()
        except Exception as e:
            results.append(f"{name}: ERROR {type(e).__name__} {str(e)[:150]}")
print("::notice title=sonuc::" + "%0A".join(results))
