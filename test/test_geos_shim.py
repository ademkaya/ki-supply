"""packaging/geos_shim.py (exe sürümündeki numpy'siz geometri) gerçek shapely ile birebir aynı sonucu vermeli."""
import json
import pytest
import os
import pickle
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

SCRIPT = r'''
import json, pickle, random, sys
sys.path.insert(0, sys.argv[2])
if sys.argv[1] == "geos":
    import geos_shim
    geos_shim.install()
from shapely import geometry as G, ops as O


def d(g):
    if g.is_empty:
        return [g.geom_type]
    if g.geom_type == "Polygon":
        return ["Polygon", list(g.exterior.coords), [list(i.coords) for i in g.interiors]]
    if hasattr(g, "geoms"):
        return [g.geom_type, [d(x) for x in g.geoms]]
    return [g.geom_type, list(g.coords)]


R, out = random.Random(7), []
point = lambda: (round(R.uniform(-5, 5), 3), round(R.uniform(-5, 5), 3))
for _ in range(60):
    boxes = [G.box(x, y, x + R.choice([.25, 1, 1.5]), y + R.choice([.4, 1, 2])) for x, y in (point() for _ in range(5))]
    u = O.unary_union(boxes + [G.Point(point()).buffer(R.choice([.1, 1.2]))])
    pts = [point() for _ in range(6)]
    lines = [G.LineString([a, b]) for a, b in zip(pts, pts[1:] + pts[:1])]
    big = max(getattr(u, "geoms", [u]), key=lambda p: p.area)
    out.append([d(u), d(u.buffer(.25, join_style=2)), d(u.buffer(.2)), d(lines[0].buffer(.1, cap_style=1)), d(G.MultiPoint(pts).convex_hull),
                d(lines[1].difference(u)), [d(p) for p in O.polygonize(O.unary_union(lines))], d(big.exterior.simplify(.02)),
                lines[2].distance(u), u.area, lines[3].length, u.bounds, [u.contains(G.Point(p)) for p in pts]])
# bozuk girdiler: shapely'nin kabul ettiği / reddettiği halkalar ve boş geometri
for ring in ([(0, 0), (1, 0), (0, 0)], [(0, 0), (1, 0), (1, 1)], [(0, 0), (1, 0)], [(0, 0)]):
    try:
        out.append(d(G.Polygon(ring)))
    except ValueError:
        out.append("ValueError")
empty = G.Polygon()
out.append([str(G.Point(0, 0).distance(empty)), d(empty), d(O.unary_union([]))[0]])
out.append(d(pickle.loads(pickle.dumps(G.box(0, 0, 2, 1).buffer(.1)))))
print(json.dumps({"out": out, "numpy": "numpy" in sys.modules}))
'''


def _run(backend):
    r = subprocess.run([sys.executable, "-W", "ignore", "-c", SCRIPT, backend, str(ROOT / "packaging")], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[-2000:]
    return json.loads(r.stdout)


def test_geos_shim_matches_shapely_without_numpy():
    real, shim = _run("shapely"), _run("geos")
    assert shim["numpy"] is False
    assert len(shim["out"]) == len(real["out"])
    for i, (a, b) in enumerate(zip(real["out"], shim["out"])):
        assert a == b, i


def test_build_arguments_leave_out_numpy():
    sys.path.insert(0, str(ROOT / "packaging"))
    try:
        import build
        args = build.arguments("cli")
    finally:
        sys.path.pop(0)
    assert args.count("--exclude-module") == 2 and "numpy" in args and "--add-binary" in args
    assert not any("collect-submodules" == a.strip("-") and b == "shapely" for a, b in zip(args, args[1:]))


def test_gui_build_bundles_the_web_page():
    sys.path.insert(0, str(ROOT / "packaging"))
    try:
        import build
        args = build.arguments("gui")
    finally:
        sys.path.pop(0)
    data = [b for a, b in zip(args, args[1:]) if a == "--add-data"]
    web = [d for d in data if d.replace("\\", "/").endswith("ki_supply/web")]
    assert len(web) == 1, data
    src = web[0].split(os.pathsep)[0]
    assert os.path.isfile(os.path.join(src, "index.html"))


@pytest.mark.parametrize("target", ["gui", "cli", "mcp"])
def test_builds_use_the_app_icon(target):
    sys.path.insert(0, str(ROOT / "packaging"))
    try:
        import build
        args = build.arguments(target)
    finally:
        sys.path.pop(0)
    icon = [b for a, b in zip(args, args[1:]) if a == "--icon"]
    if sys.platform != "win32":
        assert icon == []                                       # Linux'ta PyInstaller .ico simgesini kullanmaz
        return
    assert len(icon) == 1 and icon[0].replace("\\", "/").endswith("packaging/ki-supply.ico")
    assert Path(icon[0]).read_bytes()[:4] == b"\x00\x00\x01\x00"      # geçerli .ico başlığı
