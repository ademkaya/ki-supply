"""shapely'nin ki-supply'ın kullandığı kısmı, numpy olmadan GEOS C API (ctypes) ile. Yalnız tek dosyalık (exe) sürümde kullanılır:
rthook_geos.py bu modülü sys.modules'a 'shapely' adıyla koyar; pip kurulumu gerçek shapely'yi kullanmaya devam eder.
GEOS kitaplığı (LGPL 2.1) derlemede shapely paketinden alınır (build.py)."""
import ctypes as C
import glob
import importlib.util
import os
import sys
import types
from ctypes import c_void_p as P, c_int, c_uint, c_double, c_size_t


def libs_dir():
    """GEOS dosyalarının klasörü (shapely.libs): exe içindeki, yoksa kurulu shapely'nin yanındaki (testler için)."""
    if getattr(sys, "frozen", False):
        return os.path.join(sys._MEIPASS, "shapely.libs")         # PyInstaller bağımlılıkları da buraya koyar: tek kopya
    spec = importlib.util.find_spec("shapely")                # içe aktarmaz
    if sys.platform == "darwin":                              # macOS paketinde kitaplıklar shapely/.dylibs içinde
        return os.path.join(os.path.dirname(spec.origin), ".dylibs")
    return os.path.join(os.path.dirname(os.path.dirname(spec.origin)), "shapely.libs")


def _load():
    d = libs_dir()
    if hasattr(os, "add_dll_directory"):
        os.add_dll_directory(os.path.abspath(d))
    for pat in ("msvcp140*.dll", "geos-*.dll", "libgeos-*.so*", "geos_c*.dll", "libgeos_c*.so*", "libgeos.*.dylib", "libgeos_c*.dylib"):   # sıra: bağımlılıklar önce
        for f in sorted(glob.glob(os.path.join(d, pat))):
            lib = C.CDLL(f)
            if "geos_c" in os.path.basename(f):
                return lib
    raise ImportError(f"GEOS kitaplığı bulunamadı: {d}")


L = _load()


def fn(name, res, *args):
    f = getattr(L, name); f.restype = res; f.argtypes = list(args); return f

H = fn("GEOS_init_r", P)()
_err = []
HANDLER = C.CFUNCTYPE(None, C.c_char_p, P)
_on_error = HANDLER(lambda msg, _: _err.append(msg.decode(errors="replace")))
fn("GEOSContext_setErrorMessageHandler_r", P, P, HANDLER, P)(H, _on_error, None)

class GEOSException(Exception): pass

D_, I_ = C.POINTER(c_double), C.POINTER(c_uint)
cs_new = fn("GEOSCoordSeq_create_r", P, P, c_uint, c_uint)
cs_set = fn("GEOSCoordSeq_setXY_r", c_int, P, P, c_uint, c_double, c_double)
cs_get = fn("GEOSCoordSeq_getXY_r", c_int, P, P, c_uint, D_, D_)
cs_len = fn("GEOSCoordSeq_getSize_r", c_int, P, P, I_)
mk_point = fn("GEOSGeom_createPoint_r", P, P, P)
mk_line = fn("GEOSGeom_createLineString_r", P, P, P)
mk_ring = fn("GEOSGeom_createLinearRing_r", P, P, P)
mk_poly = fn("GEOSGeom_createPolygon_r", P, P, P, C.POINTER(P), c_uint)
mk_coll = fn("GEOSGeom_createCollection_r", P, P, c_int, C.POINTER(P), c_uint)
mk_empty_poly = fn("GEOSGeom_createEmptyPolygon_r", P, P)
clone = fn("GEOSGeom_clone_r", P, P, P)
destroy = fn("GEOSGeom_destroy_r", None, P, P)
type_id = fn("GEOSGeomTypeId_r", c_int, P, P)
n_geoms = fn("GEOSGetNumGeometries_r", c_int, P, P)
geom_n = fn("GEOSGetGeometryN_r", P, P, P, c_int)
ext_ring = fn("GEOSGetExteriorRing_r", P, P, P)
n_int = fn("GEOSGetNumInteriorRings_r", c_int, P, P)
int_n = fn("GEOSGetInteriorRingN_r", P, P, P, c_int)
seq_of = fn("GEOSGeom_getCoordSeq_r", P, P, P)
is_empty = fn("GEOSisEmpty_r", C.c_char, P, P)
is_valid = fn("GEOSisValid_r", C.c_char, P, P)
g_area = fn("GEOSArea_r", c_int, P, P, D_)
g_len = fn("GEOSLength_r", c_int, P, P, D_)
g_dist = fn("GEOSDistance_r", c_int, P, P, P, D_)
g_contains = fn("GEOSContains_r", C.c_char, P, P, P)
g_diff = fn("GEOSDifference_r", P, P, P, P)
g_uunion = fn("GEOSUnaryUnion_r", P, P, P)
g_hull = fn("GEOSConvexHull_r", P, P, P)
g_simpt = fn("GEOSTopologyPreserveSimplify_r", P, P, P, c_double)
g_simp = fn("GEOSSimplify_r", P, P, P, c_double)
g_centroid = fn("GEOSGetCentroid_r", P, P, P)
g_polyz = fn("GEOSPolygonize_r", P, P, C.POINTER(P), c_uint)
g_buf = fn("GEOSBufferWithStyle_r", P, P, P, c_double, c_int, c_int, c_int, c_double)

NAMES = ["Point", "LineString", "LinearRing", "Polygon", "MultiPoint", "MultiLineString", "MultiPolygon", "GeometryCollection"]

def check(p):
    if not p: raise GEOSException(_err[-1] if _err else "GEOS hatası")
    return p

def seq(pts):
    s = check(cs_new(H, len(pts), 2))
    for i, p in enumerate(pts): cs_set(H, s, i, float(p[0]), float(p[1]))
    return s

def coords_of(ptr):
    if is_empty(H, ptr) == b"\x01": return []
    s = check(seq_of(H, ptr)); n = c_uint(); cs_len(H, s, C.byref(n))
    out, x, y = [], c_double(), c_double()
    for i in range(n.value):
        cs_get(H, s, i, C.byref(x), C.byref(y)); out.append((x.value, y.value))
    return out

def arr(ptrs): return (P * len(ptrs))(*ptrs)

w_new = fn("GEOSWKBWriter_create_r", P, P)
w_write = fn("GEOSWKBWriter_write_r", P, P, P, P, C.POINTER(c_size_t))
w_free = fn("GEOSWKBWriter_destroy_r", None, P, P)
r_new = fn("GEOSWKBReader_create_r", P, P)
r_read = fn("GEOSWKBReader_read_r", P, P, P, C.c_char_p, c_size_t)
r_free = fn("GEOSWKBReader_destroy_r", None, P, P)
g_free = fn("GEOSFree_r", None, P, P)

def from_wkb(data):
    r = r_new(H)
    try: return wrap(r_read(H, r, data, len(data)))
    finally: r_free(H, r)

class Geom:
    def __init__(self, ptr): self._p = check(ptr)
    def __reduce__(self):
        w, n = w_new(H), c_size_t()
        try:
            buf = check(w_write(H, w, self._p, C.byref(n)))
            data = C.string_at(buf, n.value); g_free(H, buf)
        finally: w_free(H, w)
        return (from_wkb, (data,))
    def __del__(self):
        if getattr(self, "_p", None) and destroy: destroy(H, self._p)
    geom_type = property(lambda s: NAMES[type_id(H, s._p)])
    is_empty = property(lambda s: is_empty(H, s._p) == b"\x01")
    is_valid = property(lambda s: is_valid(H, s._p) == b"\x01")
    def _num(self, f):
        v = c_double(); f(H, self._p, C.byref(v)); return v.value
    area = property(lambda s: s._num(g_area))
    length = property(lambda s: s._num(g_len))
    def _all_coords(self):
        t = type_id(H, self._p)
        if t < 3: return coords_of(self._p)
        if t == 3: return [] if self.is_empty else coords_of(ext_ring(H, self._p))
        return [c for g in self.geoms for c in g._all_coords()]
    @property
    def bounds(self):
        c = self._all_coords()
        if not c: return (float("nan"),) * 4
        xs, ys = [p[0] for p in c], [p[1] for p in c]
        return (min(xs), min(ys), max(xs), max(ys))
    def buffer(self, distance, quad_segs=16, cap_style="round", join_style="round", mitre_limit=5.0):
        cap = cap_style if isinstance(cap_style, int) else {"round": 1, "flat": 2, "square": 3}[cap_style]
        join = join_style if isinstance(join_style, int) else {"round": 1, "mitre": 2, "bevel": 3}[join_style]
        return wrap(g_buf(H, self._p, float(distance), quad_segs, cap, join, mitre_limit))
    def simplify(self, tolerance, preserve_topology=True):
        return wrap((g_simpt if preserve_topology else g_simp)(H, self._p, float(tolerance)))
    convex_hull = property(lambda s: wrap(g_hull(H, s._p)))
    centroid = property(lambda s: wrap(g_centroid(H, s._p)))
    def difference(self, other): return wrap(g_diff(H, self._p, other._p))
    def contains(self, other): return g_contains(H, self._p, other._p) == b"\x01"
    def distance(self, other):
        if self.is_empty or other.is_empty: return float("nan")
        v = c_double(); g_dist(H, self._p, other._p, C.byref(v)); return v.value

class Simple(Geom):
    coords = property(lambda s: coords_of(s._p))
    x = property(lambda s: coords_of(s._p)[0][0])
    y = property(lambda s: coords_of(s._p)[0][1])

class PolygonG(Geom):
    exterior = property(lambda s: wrap(mk_empty_ring() if s.is_empty else clone(H, ext_ring(H, s._p))))
    interiors = property(lambda s: [] if s.is_empty else [wrap(clone(H, int_n(H, s._p, i))) for i in range(n_int(H, s._p))])

class Multi(Geom):
    geoms = property(lambda s: [wrap(clone(H, geom_n(H, s._p, i))) for i in range(n_geoms(H, s._p))])

def mk_empty_ring(): return mk_ring(H, cs_new(H, 0, 2))

def wrap(ptr):
    check(ptr); t = type_id(H, ptr)
    return (Simple if t < 3 else PolygonG if t == 3 else Multi)(ptr)

def _pts(x): return list(x.coords) if isinstance(x, Geom) else list(x)

def Point(*a):
    p = a[0] if len(a) == 1 else a
    p = _pts(p)[0] if isinstance(p, Geom) else p
    return wrap(mk_point(H, seq([p])))

def LineString(c):
    return wrap(mk_line(H, seq(_pts(c))))

def _ring(c):
    pts = [(float(p[0]), float(p[1])) for p in _pts(c)]
    if pts and (pts[0] != pts[-1] or len(pts) == 3): pts.append(pts[0])
    if pts and len(pts) < 4: raise ValueError("A linearring requires at least 4 coordinates.")
    return check(mk_ring(H, seq(pts)))

def Polygon(shell=None, holes=None):
    if shell is None or not len(_pts(shell)): return wrap(mk_empty_poly(H))
    hs = [_ring(h) for h in (holes or [])]
    return wrap(mk_poly(H, _ring(shell), arr(hs), len(hs)))

def _collection(kind, geoms):
    return wrap(mk_coll(H, kind, arr([check(clone(H, g._p)) for g in geoms]), len(geoms)))

def MultiPoint(points): return _collection(4, [Point(p) for p in points])
def box(a, b, c, d): return Polygon([(c, b), (c, d), (a, d), (a, b)])
def union_all(geoms):
    gs = list(geoms.geoms) if isinstance(geoms, Multi) else [geoms] if isinstance(geoms, Geom) else list(geoms)
    coll = _collection(7, gs)
    return wrap(g_uunion(H, coll._p))
def convex_hull(g): return g.convex_hull
def polygonize(lines):
    src = lines.geoms if isinstance(lines, Multi) else [lines] if isinstance(lines, Geom) else list(lines)
    src = list(src)
    r = wrap(g_polyz(H, arr([g._p for g in src]), len(src)))
    return r.geoms
class Prepared:
    def __init__(self, g): self.g = g
    def contains(self, o): return self.g.contains(o)

def install():
    top, geo, ops, prepared = (types.ModuleType(n) for n in ("shapely", "shapely.geometry", "shapely.ops", "shapely.prepared"))
    for f in (Point, LineString, Polygon, MultiPoint, box): setattr(geo, f.__name__, f)
    ops.unary_union, ops.polygonize = union_all, polygonize
    prepared.prep = Prepared
    top.union_all, top.convex_hull, top.multipoints = union_all, convex_hull, MultiPoint
    top.geometry, top.ops, top.prepared, top.__path__ = geo, ops, prepared, []
    sys.modules.update({"shapely": top, "shapely.geometry": geo, "shapely.ops": ops, "shapely.prepared": prepared})
