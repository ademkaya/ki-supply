# -*- coding: utf-8 -*-
"""Sembolün küçük önizlemesi. Yalnız okur; kütüphanenin tamamını değil, istenen sembolün bloğunu çözümler."""
import math
import re

from . import core

_TOKEN = re.compile(r'"(?:\\.|[^"\\])*"|[()]')
BODY, PIN, FILL = "#840000", "#006464", "#ffffc2"


def symbol_node(text, name):
    """Adı verilen sembolün düğümü; yoksa None."""
    quoted = re.escape(name.replace("\\", "\\\\").replace('"', '\\"'))
    m = re.search(r'\(symbol\s+"' + quoted + '"', text)
    if not m:
        return None
    depth = 0
    for t in _TOKEN.finditer(text, m.start()):
        if t.group() == "(":
            depth += 1
        elif t.group() == ")":
            depth -= 1
            if not depth:
                return core.parse_sexpr(text[m.start():t.end()])
    return None


def _kid(node, name):
    return next((c for c in node if core.is_node(c, name)), None)


def _xy(node):
    return float(node[1]), float(node[2])


def _arc(a, b, c):
    """Üç noktadan geçen yayın noktaları (başlangıç, orta, bitiş)."""
    d = 2 * (a[0] * (b[1] - c[1]) + b[0] * (c[1] - a[1]) + c[0] * (a[1] - b[1]))
    if abs(d) < 1e-9:
        return [a, b, c]
    sq = [p[0] ** 2 + p[1] ** 2 for p in (a, b, c)]
    x = (sq[0] * (b[1] - c[1]) + sq[1] * (c[1] - a[1]) + sq[2] * (a[1] - b[1])) / d
    y = (sq[0] * (c[0] - b[0]) + sq[1] * (a[0] - c[0]) + sq[2] * (b[0] - a[0])) / d
    r = math.hypot(a[0] - x, a[1] - y)
    t0, tm, t1 = (math.atan2(p[1] - y, p[0] - x) for p in (a, b, c))
    full = 2 * math.pi
    sweep = (t1 - t0) % full
    if (tm - t0) % full > sweep:
        sweep -= full
    return [(x + r * math.cos(t0 + sweep * i / 16), y + r * math.sin(t0 + sweep * i / 16)) for i in range(17)]


def shapes(sym):
    """[(tür, noktalar, ek)] — ilk birim ve ortak çizim; diğer birimler üst üste binmesin diye alınmaz."""
    out = []
    for sub in (c for c in sym if core.is_node(c, "symbol")):
        m = re.search(r"_(\d+)_(\d+)$", str(sub[1]))
        if m and (int(m.group(1)) > 1 or int(m.group(2)) > 1):
            continue
        for g in (c for c in sub if isinstance(c, list)):
            kind, filled = str(g[0]), "background" in str(_kid(g, "fill"))
            if kind == "rectangle":
                out.append(("rect", [_xy(_kid(g, "start")), _xy(_kid(g, "end"))], filled))
            elif kind == "polyline":
                out.append(("line", [_xy(p) for p in _kid(g, "pts")[1:]], filled))
            elif kind == "circle":
                out.append(("circle", [_xy(_kid(g, "center"))], float(_kid(g, "radius")[1])))
            elif kind == "arc":
                out.append(("line", _arc(*(_xy(_kid(g, k)) for k in ("start", "mid", "end"))), False))
            elif kind == "pin":
                at = _kid(g, "at")
                x, y = _xy(at)
                angle = math.radians(float(at[3]) if len(at) > 3 else 0)
                length = float(_kid(g, "length")[1])
                end = (x + length * math.cos(angle), y + length * math.sin(angle))
                label = tuple(str((_kid(g, k) or [k, ""])[1]) for k in ("name", "number"))
                out.append(("pin", [(x, y), end], label))
    return out


def draw(canvas, items, width, height, pad=14):
    points = []
    for kind, pts, extra in items:
        if kind == "circle":
            (x, y), r = pts[0], extra
            points += [(x - r, y - r), (x + r, y + r)]
        else:
            points += pts
    if not points:
        return
    xs, ys = [p[0] for p in points], [p[1] for p in points]
    scale = min((width - 2 * pad) / max(max(xs) - min(xs), 1e-3), (height - 2 * pad) / max(max(ys) - min(ys), 1e-3))
    ox = width / 2 - scale * (min(xs) + max(xs)) / 2
    oy = height / 2 + scale * (min(ys) + max(ys)) / 2            # sembolde y yukarı, tuvalde aşağı

    def at(p):
        return ox + p[0] * scale, oy - p[1] * scale

    size = min(11, int(scale * 1.27))
    for kind, pts, extra in items:
        if kind == "rect":
            canvas.create_rectangle(*at(pts[0]), *at(pts[1]), outline=BODY, fill=FILL if extra else "", width=2)
        elif kind == "line" and len(pts) > 1:
            flat = [v for p in pts for v in at(p)]
            if extra:
                canvas.create_polygon(*flat, outline=BODY, fill=FILL, width=2)
            else:
                canvas.create_line(*flat, fill=BODY, width=2)
        elif kind == "circle":
            (x, y), r = at(pts[0]), extra * scale
            canvas.create_oval(x - r, y - r, x + r, y + r, outline=BODY, width=2)
        elif kind == "pin":
            (x0, y0), (x1, y1) = at(pts[0]), at(pts[1])
            canvas.create_line(x0, y0, x1, y1, fill=PIN)
            if size < 6 or len(items) > 150:                     # çok bacaklı ya da çok küçük: yazı okunmaz
                continue
            font = ("Segoe UI", -size)
            dx, dy = (x1 - x0, y1 - y0)
            norm = math.hypot(dx, dy) or 1
            canvas.create_text((x0 + x1) / 2, (y0 + y1) / 2 - size / 2 - 1, text=extra[1], fill=PIN, font=font)
            if extra[0] not in ("", "~"):
                anchor = ("w" if dx > 0 else "e") if abs(dx) >= abs(dy) else ("s" if dy < 0 else "n")
                canvas.create_text(x1 + 3 * dx / norm, y1 + 3 * dy / norm, text=extra[0], fill="#000000",
                                   font=font, anchor=anchor)
