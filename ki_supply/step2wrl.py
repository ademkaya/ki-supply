"""3D model klasörünü inceler ve WRL'si olmayan STEP dosyalarından KiCad (kicad-cli) ile WRL üretir.

Tek başına da çalışır; yalnız Python standart kütüphanesi ve kurulu KiCad gerekir.
Üretilen WRL'de iç içe dönüşümler noktalara işlenir (ki-supply'ın okuyucusu dönüşüm uygulamaz).

    python -m ki_supply.step2wrl KLASÖR              yalnız inceler, hiçbir şey yazmaz
    python -m ki_supply.step2wrl KLASÖR --yaz        eksik WRL'leri STEP'in yanına yazar
    python -m ki_supply.step2wrl KLASÖR --yaz --cikti BAŞKA_KLASÖR   özgün klasöre dokunmadan dener

Var olan WRL'nin üstüne yazılmaz; STEP dosyaları ve footprint'ler değişmez.
"""
import argparse
import glob
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

STEP_EXT = (".step", ".stp")

BOARD = """(kicad_pcb (version 20240108) (generator "pcbnew") (general (thickness 1.6)) (paper "A4")
 (layers (0 "F.Cu" signal) (31 "B.Cu" signal) (44 "Edge.Cuts" user))
 (footprint "x:x" (layer "F.Cu") (at 100 100)
  (model "{model}" (offset (xyz 0 0 0)) (scale (xyz 1 1 1)) (rotate (xyz 0 0 0)))))
"""


def find_kicad_cli():
    """kicad-cli yolu: PATH, sonra Windows kurulum klasörleri (en yeni sürüm)."""
    found = shutil.which("kicad-cli")
    if found:
        return found
    roots = [os.environ.get(v) for v in ("LOCALAPPDATA", "ProgramFiles")]
    hits = []
    for root, sub in zip(roots, (("Programs", "KiCad"), ("KiCad",))):
        if root:
            hits += glob.glob(os.path.join(root, *sub, "*", "bin", "kicad-cli.exe"))

    def version(p):
        return tuple(int(x) if x.isdigit() else 0 for x in Path(p).parent.parent.name.split("."))
    return max(hits, key=version) if hits else None


_TOKEN = re.compile(r'#[^\n]*|"[^"]*"|[\[\]{}]|[^\s,\[\]{}]+')


def _rotate(v, rotation):
    x, y, z, a = rotation
    n = math.sqrt(x * x + y * y + z * z) or 1.0
    k = (x / n, y / n, z / n)
    c, s = math.cos(a), math.sin(a)
    d = sum(k[i] * v[i] for i in range(3))
    cross = (k[1] * v[2] - k[2] * v[1], k[2] * v[0] - k[0] * v[2], k[0] * v[1] - k[1] * v[0])
    return tuple(v[i] * c + cross[i] * s + k[i] * d * (1 - c) for i in range(3))


def bake_transforms(text):
    """VRML'deki Transform'ları (translation, rotation, scale) köşe ve normal vektörlerine işler, Transform'ları birim yapar.
    kicad-cli çıktısı içindir: şekiller USE ile tekrarlanmaz (USE yalnız görünüm için kullanılır)."""
    tok = [m for m in _TOKEN.finditer(text) if not m.group().startswith("#")]
    stack, edits, i = [], [], 0
    identity = {"translation": "0 0 0", "rotation": "0 0 1 0", "scale": "1 1 1"}
    while i < len(tok):
        t = tok[i].group()
        if t == "Transform":
            stack.append({"depth": 0, "translation": (0, 0, 0), "rotation": (0, 0, 1, 0), "scale": (1, 1, 1)})
        elif t == "{" and stack:
            stack[-1]["depth"] += 1
        elif t == "}" and stack:
            stack[-1]["depth"] -= 1
            if stack[-1]["depth"] == 0:
                stack.pop()
        elif t in identity and stack:
            n = 4 if t == "rotation" else 3
            stack[-1][t] = tuple(float(tok[i + k].group()) for k in range(1, n + 1))
            edits.append((tok[i + 1].start(), tok[i + n].end(), identity[t]))
            i += n
        elif t in ("point", "vector") and i + 1 < len(tok) and tok[i + 1].group() == "[":
            j = i + 2
            while tok[j].group() != "]":
                j += 1
            nums = [float(tok[k].group()) for k in range(i + 2, j)]
            out = []
            for q in range(0, len(nums) - 2, 3):
                p = tuple(nums[q:q + 3])
                for f in reversed(stack):
                    if t == "point":
                        p = _rotate(tuple(p[a] * f["scale"][a] for a in range(3)), f["rotation"])
                        p = tuple(p[a] + f["translation"][a] for a in range(3))
                    else:
                        p = _rotate(p, f["rotation"])
                out.append(" ".join(f"{c:.7g}" for c in p))
            edits.append((tok[i + 1].end(), tok[j].start(), ",\n".join(out)))
            i = j
        i += 1
    parts, last = [], 0
    for start, end, new in edits:
        parts += [text[last:start], new]
        last = end
    return "".join(parts) + text[last:]


def analyze(folder, out=None):
    """(çevrilecekler [(step, hedef wrl)], WRL'si olanlar, aynı hedefe düşen fazla STEP'ler). Alt klasörler dahil."""
    folder = Path(folder)
    todo, have, clash, seen = [], [], [], set()
    for step in sorted(p for p in folder.rglob("*") if p.is_file() and p.suffix.lower() in STEP_EXT):
        target = (Path(out) / step.relative_to(folder) if out else step).with_suffix(".wrl")
        key = str(target).lower()
        if target.exists() or step.with_suffix(".wrl").exists():
            have.append(step)
        elif key in seen:
            clash.append(step)
        else:
            seen.add(key)
            todo.append((step, target))
    return todo, have, clash


def convert(step, target, cli):
    """Tek STEP'i WRL'ye çevirir. Hata metni döndürür; başarılıysa ''."""
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        shutil.copy2(step, tmp / "in.step")          # boşluk / Türkçe karakterli adlar board dosyasına girmesin
        (tmp / "models").mkdir()
        (tmp / "b.kicad_pcb").write_text(BOARD.format(model=(tmp / "in.step").as_posix()), encoding="utf-8")
        try:
            run = subprocess.run([cli, "pcb", "export", "vrml", "-f", "-o", str(tmp / "board.wrl"),
                                  "--models-dir", "models", "--models-relative", str(tmp / "b.kicad_pcb")],
                                 capture_output=True, text=True, errors="replace", timeout=180, cwd=tmp,
                                 creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))      # arayüzden konsol penceresi açılmasın
        except subprocess.TimeoutExpired:
            return "180 saniyede bitmedi"
        wrl = tmp / "models" / "in.wrl"
        body = wrl.read_text(encoding="utf-8", errors="replace") if wrl.is_file() else ""
        if "IndexedFaceSet" not in body:
            lines = (run.stderr or run.stdout or "").strip().splitlines()
            return "WRL üretilmedi" + (f": {lines[-1]}" if lines else "")
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists():
            return "hedef dosya zaten var"
        target.write_text(bake_transforms(body), encoding="utf-8", newline="\n")
    return ""


def main(argv=None):
    ap = argparse.ArgumentParser(description="STEP modellerinden KiCad ile WRL üretir.")
    ap.add_argument("folder", help="3D model klasörü")
    ap.add_argument("--yaz", action="store_true", help="WRL'leri üret (verilmezse yalnız inceler)")
    ap.add_argument("--cikti", help="WRL'ler bu klasöre yazılır (verilmezse STEP'in yanına)")
    ap.add_argument("--kicad-cli", help="kicad-cli yolu (bulunamazsa)")
    args = ap.parse_args(argv)
    folder = Path(args.folder)
    if not folder.is_dir():
        print(f"Klasör yok: {folder}")
        return 2
    todo, have, clash = analyze(folder, args.cikti)
    print(f"Klasör: {folder}")
    print(f"STEP: {len(todo) + len(have) + len(clash)}   WRL'si olan: {len(have)}   çevrilecek: {len(todo)}")
    for step in clash:
        print(f"  atlandı (aynı adlı başka STEP var): {step.relative_to(folder)}")
    if not args.yaz:
        for step, _ in todo:
            print(f"  {step.relative_to(folder)}")
        print("Hiçbir şey yazılmadı. Üretmek için --yaz ekle.")
        return 0
    cli = args.kicad_cli or find_kicad_cli()
    if not cli:
        print("kicad-cli bulunamadı; --kicad-cli ile yolunu ver.")
        return 2
    failed = 0
    for n, (step, target) in enumerate(todo, 1):
        error = convert(step, target, cli)
        failed += bool(error)
        print(f"[{n}/{len(todo)}] {step.relative_to(folder)}: {error or 'tamam'}", flush=True)
    print(f"Üretilen: {len(todo) - failed}   başarısız: {failed}")
    return 1 if failed else 0


def run():
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(errors="replace")
    return main()


if __name__ == "__main__":
    sys.exit(run())
