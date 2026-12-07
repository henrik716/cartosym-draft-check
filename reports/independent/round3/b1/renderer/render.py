"""CartoSym-JSON renderer written from spec/1-core only.

Usage: python renderer/render.py [case-01 case-02 ...]
Writes out/<case>-1.png. See notes.md for every reading that had to be chosen.
"""
import copy
import json
import math
import os
import sys

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from expr import Ctx, ev, is_expr, deep_eval, collect_pass_exprs  # noqa: E402
import raster  # noqa: E402
from raster import Layer  # noqa: E402
import text as textmod  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CASES = os.path.join(ROOT, "cases")
OUT = os.path.join(ROOT, "out")

MISSING = object()

WEB_COLORS = {
    "white": (255, 255, 255), "black": (0, 0, 0), "red": (255, 0, 0),
    "green": (0, 128, 0), "lime": (0, 255, 0), "blue": (0, 0, 255),
    "yellow": (255, 255, 0), "orange": (255, 165, 0), "gray": (128, 128, 128),
    "grey": (128, 128, 128), "silver": (192, 192, 192), "maroon": (128, 0, 0),
    "purple": (128, 0, 128), "fuchsia": (255, 0, 255), "navy": (0, 0, 128),
    "teal": (0, 128, 128), "aqua": (0, 255, 255), "olive": (128, 128, 0),
    "brown": (165, 42, 42), "darkGray": (169, 169, 169), "lightGray": (211, 211, 211),
}

CAPABILITIES = ["vector", "coverage", "labels", "fontoutlines", "randomdots", "stipples",
                "dashes", "casing", "parametervalues", "functions", "arithmetic",
                "conditional", "righthand", "textmanipulation"]


# ---------------------------------------------------------------- values

def color_rgb(v):
    """Color -> (r, g, b) in 0..1. NULL -> black (/req/parameter-values/null)."""
    if v is None:
        return (0.0, 0.0, 0.0)
    if isinstance(v, str):
        if v.startswith("#") and len(v) == 7:
            return tuple(int(v[i:i + 2], 16) / 255.0 for i in (1, 3, 5))
        c = WEB_COLORS.get(v) or WEB_COLORS.get(v.lower())
        if c is None:
            raise ValueError("unknown color %r" % v)
        return tuple(x / 255.0 for x in c)
    if isinstance(v, (list, tuple)):
        return tuple(float(x) / 255.0 for x in v[:3])
    if isinstance(v, dict):
        return tuple(float(v.get(k, 0)) / 255.0 for k in ("r", "g", "b"))
    raise ValueError("bad color %r" % (v,))


class Units:
    def __init__(self, sd, pixel_mm):
        self.sd = sd
        self.pmm = pixel_mm

    def px(self, v, default=None, em=None):
        """uom-qualified length -> pixels. A bare number is in pixels
        (clause 8: 'The portrayal unit pixel is the default unit of measure')."""
        if v is None:
            return default
        if isinstance(v, bool):
            return default
        if isinstance(v, (int, float)):
            return float(v)
        if isinstance(v, dict):
            for unit, val in v.items():
                if unit == "alter":
                    continue
                val = 0.0 if val is None else float(val)
                if unit == "px":
                    return val
                if unit == "mm":
                    return val / self.pmm
                if unit == "cm":
                    return val * 10.0 / self.pmm
                if unit == "inch":
                    return val * 25.4 / self.pmm
                if unit == "pt":
                    return val * 25.4 / 72.0 / self.pmm
                if unit == "em":
                    return val * (em if em is not None else self.px({"pt": 12}))
                if unit == "m":
                    return val * 1000.0 / (self.sd * self.pmm)
                if unit == "ft":
                    return val * 0.3048 * 1000.0 / (self.sd * self.pmm)
        return default


def num(v, default):
    if v is None:
        return default
    if isinstance(v, bool):
        return default
    return float(v)


# ---------------------------------------------------------------- cascade

def _is_update_array(v):
    return (isinstance(v, list) and len(v) > 0 and
            all(isinstance(x, dict) and set(x.keys()) == {"index", "value"} for x in v))


def merge_value(old, v, ctx):
    """Apply one Symbolizer property value over the value set so far.
    Objects with "alter": true update members (/req/json/partial-update),
    arrays of {index, value} update elements (/req/json/array-element-update),
    anything else replaces the property (/req/core/rules)."""
    if is_expr(v):
        return ev(v, ctx)
    if isinstance(v, dict):
        if v.get("alter") is True:
            if isinstance(old, dict):
                base = dict(old)
            elif isinstance(old, (list, str)) and any(k in v for k in ("r", "g", "b")):
                rgb = color_rgb(old)
                base = {"r": rgb[0] * 255, "g": rgb[1] * 255, "b": rgb[2] * 255}
            else:
                base = {}
            for k, x in v.items():
                if k == "alter":
                    continue
                base[k] = merge_value(base.get(k, MISSING), x, ctx)
            return base
        return deep_eval(v, ctx)
    if _is_update_array(v):
        base = list(old) if isinstance(old, list) else []
        for u in v:
            i = int(u["index"])
            while len(base) <= i:
                base.append(None)
            base[i] = merge_value(base[i] if base[i] is not None else MISSING, u["value"], ctx)
        return base
    if isinstance(v, list):
        return deep_eval(v, ctx)
    return v


def apply_rules(rules, ctx, target):
    """/req/core/rules, /req/core/selector, /req/core/nested."""
    for r in rules:
        sel = r.get("selector")
        if sel is not None and ev(sel, ctx) is not True:
            continue
        sym = r.get("symbolizer")
        if sym:
            for k, v in sym.items():
                if k in ("$comment", "alter"):
                    continue
                target[k] = merge_value(target.get(k, MISSING), v, ctx)
        if r.get("nestedRules"):
            apply_rules(r["nestedRules"], ctx, target)
    return target


def load_style(path):
    with open(path, encoding="utf-8") as f:
        st = json.load(f)
    rules = []
    inc = st.get("$include")
    if inc:
        for p in ([inc] if isinstance(inc, str) else inc):
            rules += load_style(os.path.join(os.path.dirname(path), p))["stylingRules"]
    rules += st.get("stylingRules", [])
    return {"stylingRules": rules, "variables": st.get("$variables", {})}


# ---------------------------------------------------------------- data

class VectorLayer:
    def __init__(self, lid, path, view):
        self.id = lid
        self.type = "vector"
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        self.features = d["features"]
        dims = set()
        for ft in self.features:
            dims.add(geom_dim(ft["geometry"]))
        self.dim = dims.pop() if len(dims) == 1 else None


class CoverageLayer:
    def __init__(self, lid, bands):
        self.id = lid
        self.type = "coverage"
        self.bands = {}
        self.header = None
        for band, path in bands:
            hdr = {}
            with open(path) as f:
                for _ in range(6):
                    k, v = f.readline().split()
                    hdr[k.lower()] = float(v)
            arr = np.loadtxt(path, skiprows=6)
            nod = hdr.get("nodata_value")
            if nod is not None:
                arr = np.where(arr == nod, np.nan, arr)
            self.bands[band] = arr
            self.header = hdr


def geom_dim(g):
    t = g["type"]
    if t in ("Point", "MultiPoint"):
        return 0
    if t in ("LineString", "MultiLineString"):
        return 1
    if t in ("Polygon", "MultiPolygon"):
        return 2
    return None


def load_layers(case_dir, view):
    layers = []
    files = os.listdir(case_dir)
    for lid in view.layers:
        if lid + ".geojson" in files:
            layers.append(VectorLayer(lid, os.path.join(case_dir, lid + ".geojson"), view))
        else:
            bands = [(f[len(lid) + 1:-4], os.path.join(case_dir, f)) for f in sorted(files)
                     if f.startswith(lid + ".") and f.endswith(".asc")]
            layers.append(CoverageLayer(lid, bands))
    return layers


class View:
    def __init__(self, v):
        self.minx, self.miny, self.maxx, self.maxy = v["bbox"]
        self.W, self.H = int(v["width"]), int(v["height"])
        self.rx = (self.maxx - self.minx) / self.W
        self.ry = (self.maxy - self.miny) / self.H
        self.sd = float(v["scaleDenominator"])
        self.pmm = float(v.get("pixelSize_mm", 0.28))
        self.vis = v.get("visualization", {})
        self.background = v.get("background", "white")
        self.layers = v["layers"]

    def to_px(self, coords):
        a = np.asarray(coords, np.float64)[:, :2]
        return np.stack([(a[:, 0] - self.minx) / self.rx, (self.maxy - a[:, 1]) / self.ry], axis=1)


def geom_parts(g, view):
    """-> dict with lists of point, line and polygon parts in pixel coords."""
    t = g["type"]
    c = g["coordinates"]
    pts, lines, polys = [], [], []
    if t == "Point":
        pts.append(view.to_px([c])[0])
    elif t == "MultiPoint":
        pts += list(view.to_px(c))
    elif t == "LineString":
        lines.append(view.to_px(c))
    elif t == "MultiLineString":
        lines += [view.to_px(x) for x in c]
    elif t == "Polygon":
        polys.append([view.to_px(r) for r in c])
    elif t == "MultiPolygon":
        polys += [[view.to_px(r) for r in p] for p in c]
    return pts, lines, polys


def polygon_centroid(rings):
    """Area centroid of a polygon (exterior minus holes)."""
    A = 0.0
    cx = cy = 0.0
    for r in rings:
        r = np.asarray(r)
        x, y = r[:, 0], r[:, 1]
        x1, y1 = np.roll(x, -1), np.roll(y, -1)
        cr = x * y1 - x1 * y
        a = cr.sum() / 2.0
        if r is not rings[0]:
            # holes: subtract, whatever their orientation
            a_sign = -abs(a)
        else:
            a_sign = abs(a)
        if a == 0:
            continue
        cxr = ((x + x1) * cr).sum() / (6 * a)
        cyr = ((y + y1) * cr).sum() / (6 * a)
        A += a_sign
        cx += cxr * a_sign
        cy += cyr * a_sign
    if A == 0:
        r = np.asarray(rings[0])
        return r[:, 0].mean(), r[:, 1].mean()
    return cx / A, cy / A


# ---------------------------------------------------------------- symbolizer access

DEFAULT_DOT = {"type": "Dot", "size": {"px": 10}, "color": "white"}


def sym_get(sym, key, default):
    """Value of a Symbolizer property: default when not set by any selected
    rule; the NULL table of /req/parameter-values/null when set to NULL."""
    if key not in sym:
        return default
    return sym[key]


def resolved_visibility(sym):
    v = sym_get(sym, "visibility", True)
    return v is True


def resolved_opacity(sym):
    v = sym_get(sym, "opacity", 1.0)
    return 0.0 if v is None else max(0.0, min(1.0, float(v)))


def resolved_zorder(sym):
    v = sym_get(sym, "zOrder", 1)
    return 0 if v is None else v


def norm_strokestyling(s, units):
    return {
        "color": color_rgb(s.get("color", "black")) if s.get("color", "black") is not None else (0, 0, 0),
        "opacity": num(s.get("opacity", 1.0), 0.0),
        "width": units.px(s.get("width", {"px": 1}), 0.0) if s.get("width", 1) is not None else 0.0,
        "cap": s.get("cap"),
    }


def resolved_stroke(sym, units):
    s = sym_get(sym, "stroke", {})
    if s is None:
        return None
    st = norm_strokestyling(s, units)
    cas = s.get("casing")
    st["casing"] = None
    if isinstance(cas, dict):
        c = norm_strokestyling(cas, units)
        if "width" not in cas:
            c["width"] = 0.0      # default casing width 0 (Stroke class default values)
        st["casing"] = c
    cen = s.get("center")
    st["center"] = None
    if isinstance(cen, dict):
        c = norm_strokestyling(cen, units)
        if "width" not in cen:
            c["width"] = 0.0
        st["center"] = c
    dp = s.get("dashPattern")
    st["dash"] = [units.px(x, 0.0) for x in dp] if dp else None
    st["dashOffset"] = units.px(s.get("dashOffset"), 0.0)
    return st


def resolved_fill(sym):
    f = sym_get(sym, "fill", {})
    if f is None:
        return None
    out = {"color": color_rgb(f.get("color", "white")) if f.get("color", "white") is not None else (0, 0, 0),
           "opacity": num(f.get("opacity", 1.0), 0.0),
           "stipple": f.get("stipple"), "randomDots": f.get("randomDots")}
    return out


def resolved_marker(sym):
    m = sym_get(sym, "marker", {"elements": [DEFAULT_DOT]})
    if m is None:
        return None
    if isinstance(m, dict):
        els = m.get("elements")
        if els is None:
            # a marker object without elements still yields the default Dot
            # (clause 7 NOTE after /req/core/default-values)
            m = dict(m)
            m["elements"] = [DEFAULT_DOT]
        return m
    return None


def font_resolve(units, *fonts):
    """/req/vector/font-inheritance: property by property, innermost first;
    default font size 12 pt."""
    out = {"face": "Arial", "size": units.px({"pt": 12}), "bold": False, "italic": False,
           "color": (0.0, 0.0, 0.0), "opacity": 1.0, "outline": None}
    # outermost first so that inner fonts override
    for f in reversed([f for f in fonts if isinstance(f, dict)]):
        for k, v in f.items():
            if k == "alter":
                continue
            if k == "size":
                out["size"] = units.px(v, out["size"], em=out["size"])
            elif k == "color":
                out["color"] = color_rgb(v)
            elif k == "outline":
                out["outline"] = v
            elif k == "opacity":
                out["opacity"] = num(v, 0.0)
            else:
                out[k] = v
    return out


def alignment(v):
    h, va = "left", "top"
    if isinstance(v, (list, tuple)) and len(v) == 2:
        h, va = v
    elif isinstance(v, dict):
        h = v.get("horizontal", v.get("horzAlignment", h))
        va = v.get("vertical", v.get("vertAlignment", va))
    return h, va


def position(v, units):
    if v is None:
        return 0.0, 0.0
    if isinstance(v, (list, tuple)):
        return units.px(v[0], 0.0), units.px(v[1], 0.0)
    if isinstance(v, dict):
        return units.px(v.get("x", 0), 0.0), units.px(v.get("y", 0), 0.0)
    return 0.0, 0.0


# ---------------------------------------------------------------- patterns

_dot_tiles = {}


def random_dot_mask(density, W, H):
    """One 256 x 256 tile with round(density * 65536) dots placed at random
    with a fixed seed, repeated from the top left corner of the map."""
    d = max(0.0, min(1.0, float(density)))
    n = int(round(d * 65536))
    if n not in _dot_tiles:
        rng = np.random.default_rng(20261114)
        idx = rng.choice(65536, size=n, replace=False)
        tile = np.zeros(65536, bool)
        tile[idx] = True
        _dot_tiles[n] = tile.reshape(256, 256)
    tile = _dot_tiles[n]
    reps = (H // 256 + 1, W // 256 + 1)
    return np.tile(tile, reps)[:H, :W].astype(np.float64)


def stipple_mask(rows, W, H):
    """/req/stipple-fills/stipple: top row first, MSB leftmost; anchored to the
    top left pixel of the map."""
    bits = np.zeros((32, 32), np.float64)
    for r in range(32):
        v = int(rows[r]) if r < len(rows) and rows[r] is not None else 0
        for c in range(32):
            bits[r, c] = (v >> (31 - c)) & 1
    reps = (H // 32 + 1, W // 32 + 1)
    return np.tile(bits, reps)[:H, :W]


# ---------------------------------------------------------------- drawing

class Item:
    __slots__ = ("layer", "li", "fi", "fpass", "sym", "pts", "lines", "polys", "z", "opacity", "cov")


def draw_fill(target, it, units, W, H):
    if not it.polys:
        return
    f = resolved_fill(it.sym)
    if f is None:
        return
    for rings in it.polys:
        cov = raster.polygon_coverage(rings, W, H)
        if cov is None:
            continue
        x0, y0, c = cov
        h, w = c.shape
        if f["stipple"]:
            c = c * stipple_mask(f["stipple"], W, H)[y0:y0 + h, x0:x0 + w]
        elif f["randomDots"]:
            dens = f["randomDots"].get("density", 0.0) if isinstance(f["randomDots"], dict) else 0.0
            c = c * random_dot_mask(dens if dens is not None else 0.0, W, H)[y0:y0 + h, x0:x0 + w]
        target.paint(x0, y0, c, f["color"], f["opacity"])


def stroke_cov(pts, width, cap, closed, dash, dash_offset, W, H):
    if width <= 0:
        return None
    if dash:
        parts = []
        for sub in raster.dash_split(pts, dash, dash_offset):
            parts.append(raster.polyline_coverage(sub, width, cap, W, H, closed=False))
        return raster.union_coverage(parts, W, H)
    return raster.polyline_coverage(pts, width, cap, W, H, closed=closed)


def geometry_paths(it):
    paths = [(l, False) for l in it.lines]
    for rings in it.polys:
        for r in rings:
            r = np.asarray(r)
            if len(r) and (r[0] != r[-1]).any():
                r = np.vstack([r, r[:1]])
            paths.append((r, True))
    return paths


def draw_stroke_part(target, it, units, W, H, part):
    st = resolved_stroke(it.sym, units)
    if st is None:
        return
    main_cap = st["cap"] or "round"
    if part == "casing":
        cs = st["casing"]
        if not cs or cs["width"] <= 0 or st["width"] < 0:
            return
        width = st["width"] + 2 * cs["width"]
        cap = cs["cap"] or main_cap
        color, op = cs["color"], cs["opacity"]
        dash = None
    elif part == "stroke":
        width, cap, color, op = st["width"], main_cap, st["color"], st["opacity"]
        dash = st["dash"]
    else:
        cs = st["center"]
        if not cs or cs["width"] <= 0:
            return
        width, cap, color, op = cs["width"], cs["cap"] or main_cap, cs["color"], cs["opacity"]
        dash = None
    if width <= 0:
        return
    parts = []
    for pts, closed in geometry_paths(it):
        parts.append(stroke_cov(pts, width, cap, closed, dash, st["dashOffset"], W, H))
    cov = raster.union_coverage(parts, W, H)
    if cov is not None:
        target.paint(cov[0], cov[1], cov[2], color, op)


def marker_points(it):
    out = list(it.pts)
    for l in it.lines:
        out += list(l)
    for rings in it.polys:
        out.append(np.asarray(polygon_centroid(rings)))
    return out


def draw_marker(target, it, units, W, H):
    m = resolved_marker(it.sym)
    if m is None:
        return
    els = m.get("elements") or []
    mopacity = num(m.get("opacity", 1.0), 0.0)
    mpos = position(m.get("position"), units)
    sym_font = it.sym.get("font")
    for p in marker_points(it):
        for el in els:
            if not isinstance(el, dict):
                continue
            draw_graphic_at(target, el, (p[0] + mpos[0], p[1] + mpos[1]), 0.0, units, W, H,
                            mopacity, [m.get("font"), sym_font])


def dot_params(el, units):
    st = el.get("stroke") if isinstance(el.get("stroke"), dict) else {}
    size = el.get("size", st.get("width", {"px": 10}))
    color = el.get("color", st.get("color", "white"))
    return units.px(size, 0.0) if size is not None else 0.0, color_rgb(color)


def draw_graphic_at(target, el, P, theta, units, W, H, parent_opacity, fonts):
    t = el.get("type")
    op = num(el.get("opacity", 1.0), 0.0) * parent_opacity
    dx, dy = position(el.get("position"), units)
    c, s = math.cos(theta), math.sin(theta)
    Q = (P[0] + dx * c - dy * s, P[1] + dx * s + dy * c)
    if t == "Dot":
        size, color = dot_params(el, units)
        cov = raster.disc_coverage(Q[0], Q[1], size, W, H)
        if cov is not None:
            target.paint(cov[0], cov[1], cov[2], color, op)
    elif t == "Text":
        font = font_resolve(units, el.get("font"), *fonts)
        txt = el.get("text")
        if txt is None:
            return
        txt = str(txt)
        sh = textmod.Shaper(font["face"], font.get("bold"), font.get("italic"), font["size"])
        h, v = alignment(el.get("alignment"))
        wdt = sh.length(txt)
        xstart = {"left": 0.0, "center": -wdt / 2.0, "right": -wdt}.get(h, 0.0)
        bshift = baseline_shift(sh, v)
        ol = font["outline"]
        olw = units.px((ol or {}).get("size", 0), 0.0) if isinstance(ol, dict) else 0.0
        fill, outline, anc, adv = sh.piece_masks(txt, olw)
        cx = xstart + wdt / 2.0
        A = (Q[0] + cx * c - bshift * s, Q[1] + cx * s + bshift * c)
        if outline is not None:
            cov = textmod.place_mask(outline, anc, A, theta, W, H)
            if cov is not None:
                target.paint(cov[0], cov[1], cov[2], color_rgb(ol.get("color", "white")),
                             num(ol.get("opacity", 1.0), 0.0) * op)
        cov = textmod.place_mask(fill, anc, A, theta, W, H)
        if cov is not None:
            target.paint(cov[0], cov[1], cov[2], font["color"], font["opacity"] * op)
    # Image graphics: no case uses them (and there is no icons folder)


def baseline_shift(sh, valign):
    """/req/vector/text: top = top of ascent, bottom = bottom of descent,
    middle = halfway; returns the baseline's offset from the position (down +)."""
    if valign == "top":
        return sh.ascent
    if valign == "bottom":
        return -sh.descent
    return (sh.ascent - sh.descent) / 2.0


def draw_coverage(target, layer, sym, view):
    W, H = view.W, view.H
    hdr = layer.header
    cs = hdr["cellsize"]
    xll = hdr["xllcorner"]
    yll = hdr["yllcorner"]
    nrows, ncols = int(hdr["nrows"]), int(hdr["ncols"])
    ytop = yll + nrows * cs
    X = view.minx + (np.arange(W) + 0.5) * view.rx
    Y = view.maxy - (np.arange(H) + 0.5) * view.ry
    col = np.floor((X - xll) / cs).astype(int)
    row = np.floor((ytop - Y) / cs).astype(int)
    vc = (col >= 0) & (col < ncols)
    vr = (row >= 0) & (row < nrows)
    C, R = np.meshgrid(np.clip(col, 0, ncols - 1), np.clip(row, 0, nrows - 1))
    valid = vc[None, :] & vr[:, None]
    vals = {b: a[R, C] for b, a in layer.bands.items()}
    for a in vals.values():
        valid = valid & ~np.isnan(a)
    ctx = sym["__ctx__"]
    ctx.props = vals
    raw = sym["__raw__"]
    band0 = list(layer.bands)[0]
    single = ev(raw["singleChannel"], ctx) if "singleChannel" in raw else vals[band0]
    if single is None:
        single = np.zeros((H, W))
    single = np.broadcast_to(np.asarray(single, np.float64), (H, W))
    cmap = sym.get("colorMap")
    if cmap:
        rgb = apply_color_map(single, cmap)
    elif "colorChannels" in raw:
        cc = raw["colorChannels"]
        rgb = np.stack([np.broadcast_to(np.asarray(ev(cc[k], ctx), np.float64), (H, W))
                        for k in ("r", "g", "b")], axis=-1)
        rgb = np.clip(rgb, 0, 1)
    else:
        g = np.clip(single, 0, 1)
        rgb = np.stack([g, g, g], axis=-1)
    alpha = valid.astype(np.float64)
    omap = sym.get("opacityMap")
    if omap:
        alpha = alpha * apply_opacity_map(single, omap)
    if "alphaChannel" in raw:
        ac = ev(raw["alphaChannel"], ctx)
        alpha = alpha * np.clip(np.broadcast_to(np.asarray(ac, np.float64), (H, W)), 0, 1)
    target.rgb *= (1.0 - alpha)[..., None]
    target.rgb += rgb * alpha[..., None]
    target.a *= (1.0 - alpha)
    target.a += alpha


def apply_color_map(v, cmap):
    """/req/coverage/color-map: linear interpolation in sRGB; at a break the
    second entry; outside the range the first / last entry."""
    vals = np.array([float(e[0]) for e in cmap])
    cols = np.array([color_rgb(e[1]) for e in cmap])
    idx = np.searchsorted(vals, v, side="right")
    n = len(vals)
    lo = np.clip(idx - 1, 0, n - 1)
    hi = np.clip(idx, 0, n - 1)
    span = vals[hi] - vals[lo]
    t = np.where(span > 0, (v - vals[lo]) / np.where(span > 0, span, 1), 0.0)
    t = np.clip(t, 0, 1)
    out = cols[lo] * (1 - t)[..., None] + cols[hi] * t[..., None]
    return out


def apply_opacity_map(v, omap):
    vals = np.array([float(e[0]) for e in omap])
    ops = np.array([float(e[1]) for e in omap])
    idx = np.searchsorted(vals, v, side="right")
    n = len(vals)
    lo = np.clip(idx - 1, 0, n - 1)
    hi = np.clip(idx, 0, n - 1)
    span = vals[hi] - vals[lo]
    t = np.clip(np.where(span > 0, (v - vals[lo]) / np.where(span > 0, span, 1), 0.0), 0, 1)
    return ops[lo] * (1 - t) + ops[hi] * t


# ---------------------------------------------------------------- labels

class Poly:
    def __init__(self, pts):
        self.pts = raster._dedupe(np.asarray(pts, np.float64))
        seg = np.hypot(*(self.pts[1:] - self.pts[:-1]).T) if len(self.pts) > 1 else np.zeros(0)
        self.cum = np.concatenate([[0.0], np.cumsum(seg)])
        self.L = self.cum[-1]

    def at(self, s):
        """Point and direction (radians) at arc length s, extrapolated past the ends."""
        p = self.pts
        i = int(np.searchsorted(self.cum, s, side="right")) - 1
        i = min(max(i, 0), len(p) - 2)
        d = p[i + 1] - p[i]
        L = self.cum[i + 1] - self.cum[i]
        t = (s - self.cum[i]) / L if L > 0 else 0.0
        return p[i] + d * t, math.atan2(d[1], d[0])

    def chord_dir(self, s, h):
        a, _ = self.at(s - h)
        b, _ = self.at(s + h)
        d = b - a
        if abs(d[0]) + abs(d[1]) < 1e-9:
            return self.at(s)[1]
        return math.atan2(d[1], d[0])

    def reversed(self):
        return Poly(self.pts[::-1])


def join_lines(lines, tol=1e-6):
    """/req/labels/line: join lines that meet at their end points (greedy)."""
    chains = [np.asarray(l) for l in lines if len(l) >= 2]
    changed = True
    while changed:
        changed = False
        for i in range(len(chains)):
            for j in range(i + 1, len(chains)):
                a, b = chains[i], chains[j]
                m = None
                if np.allclose(a[-1], b[0], atol=tol):
                    m = np.vstack([a, b[1:]])
                elif np.allclose(a[-1], b[-1], atol=tol):
                    m = np.vstack([a, b[::-1][1:]])
                elif np.allclose(a[0], b[-1], atol=tol):
                    m = np.vstack([b, a[1:]])
                elif np.allclose(a[0], b[0], atol=tol):
                    m = np.vstack([b[::-1], a[1:]])
                if m is not None:
                    chains[i] = m
                    del chains[j]
                    changed = True
                    break
            if changed:
                break
    return chains


class LabelEl:
    pass


def build_label_elements(label, sym, units):
    els = []
    for el in label.get("elements") or []:
        if not isinstance(el, dict):
            continue
        e = LabelEl()
        e.src = el
        e.type = el.get("type")
        e.x, e.y = position(el.get("position"), units)
        e.opacity = num(el.get("opacity", 1.0), 0.0) * num(label.get("opacity", 1.0), 0.0)
        if e.type == "Dot":
            e.size, e.color = dot_params(el, units)
            e.x0, e.x1 = e.x - e.size / 2, e.x + e.size / 2
            e.y0, e.y1 = e.y - e.size / 2, e.y + e.size / 2
        elif e.type == "Text":
            font = font_resolve(units, el.get("font"), label.get("font"), sym.get("font"))
            e.font = font
            e.text = "" if el.get("text") is None else str(el.get("text"))
            e.sh = textmod.Shaper(font["face"], font.get("bold"), font.get("italic"), font["size"])
            h, v = alignment(el.get("alignment"))
            e.w = e.sh.length(e.text)
            e.xs = e.x + {"left": 0.0, "center": -e.w / 2.0, "right": -e.w}.get(h, 0.0)
            e.bshift = baseline_shift(e.sh, v)
            ol = font["outline"]
            e.ol = ol if isinstance(ol, dict) else None
            e.olw = units.px(e.ol.get("size", 0), 0.0) if e.ol else 0.0
            e.x0, e.x1 = e.xs - e.olw, e.xs + e.w + e.olw
            base = e.y + e.bshift
            e.y0, e.y1 = base - e.sh.ascent - e.olw, base + e.sh.descent + e.olw
        else:
            continue
        els.append(e)
    return els


def unit_geometry(els, poly, s_anchor, curves):
    """Placed parts of a label unit: list of (kind, data, quad corners)."""
    parts = []
    for e in els:
        if e.type == "Dot":
            P, th = poly.at(s_anchor + e.x)
            n = (-math.sin(th), math.cos(th))
            C = (P[0] + n[0] * e.y, P[1] + n[1] * e.y)
            r = e.size / 2
            quad = [(C[0] - r, C[1] - r), (C[0] + r, C[1] - r), (C[0] + r, C[1] + r), (C[0] - r, C[1] + r)]
            parts.append(("dot", (e, C), quad))
        else:
            pieces = []
            if curves:
                for ch, gx, adv in e.sh.glyph_positions(e.text):
                    pieces.append((ch, e.xs + gx, adv))
            else:
                pieces.append((e.text, e.xs + e.w / 2.0, e.w))
            placed = []
            for ch, cx, adv in pieces:
                s = s_anchor + cx
                if curves:
                    P, _ = poly.at(s)
                    th = poly.chord_dir(s, max(adv / 2.0, 1.0))
                else:
                    P, th = poly.at(s)
                v = e.y + e.bshift
                c, sn = math.cos(th), math.sin(th)
                A = (P[0] - sn * v, P[1] + c * v)
                u0, u1 = -adv / 2 - e.olw, adv / 2 + e.olw
                v0, v1 = -e.sh.ascent - e.olw, e.sh.descent + e.olw
                quad = [(A[0] + u * c - w * sn, A[1] + u * sn + w * c) for u, w in
                        ((u0, v0), (u1, v0), (u1, v1), (u0, v1))]
                placed.append((ch, A, th, quad))
            parts.append(("text", (e, placed), [q for p in placed for q in p[3]]))
    return parts


MAX_BEND = math.radians(45.0)


def too_sharp(parts):
    """A label along a line is not placed where two neighbouring glyphs turn by
    more than MAX_BEND (how sharp a bend may be followed is left to the
    Renderer, NOTE after /rec/labels/line)."""
    for kind, data, _ in parts:
        if kind != "text":
            continue
        placed = data[1]
        for p, q in zip(placed, placed[1:]):
            d = (q[2] - p[2] + math.pi) % (2 * math.pi) - math.pi
            if abs(d) > MAX_BEND:
                return True
    return False


def quads_of(parts):
    out = []
    for kind, data, quad in parts:
        if kind == "dot":
            out.append(quad)
        else:
            for p in data[1]:
                out.append(p[3])
    return out


def draw_label_parts(target, parts, W, H):
    for kind, data, _ in parts:
        if kind == "dot":
            e, C = data
            cov = raster.disc_coverage(C[0], C[1], e.size, W, H)
            if cov is not None:
                target.paint(cov[0], cov[1], cov[2], e.color, e.opacity)
        else:
            e, placed = data
            masks = [e.sh.piece_masks(ch, e.olw) + (A, th) for ch, A, th, _ in placed]
            if e.ol:
                ocol = color_rgb(e.ol.get("color", "white"))
                oop = num(e.ol.get("opacity", 1.0), 0.0) * e.opacity
                for fill, outline, anc, adv, A, th in masks:
                    cov = textmod.place_mask(outline, anc, A, th, W, H)
                    if cov is not None:
                        target.paint(cov[0], cov[1], cov[2], ocol, oop)
            for fill, outline, anc, adv, A, th in masks:
                cov = textmod.place_mask(fill, anc, A, th, W, H)
                if cov is not None:
                    target.paint(cov[0], cov[1], cov[2], e.font["color"], e.font["opacity"] * e.opacity)


def quads_mask(quads, W, H):
    img = Image.new("L", (W, H), 0)
    d = ImageDraw.Draw(img)
    for q in quads:
        d.polygon([(x - 0.5, y - 0.5) for x, y in q], fill=255)
    return np.asarray(img) > 0


def quads_inside(quads, W, H):
    return all(0 <= x <= W and 0 <= y <= H for q in quads for x, y in q)


def min_quad_distance(qa, qb):
    pa = np.asarray([p for q in qa for p in q])
    pb = np.asarray([p for q in qb for p in q])
    d = np.hypot(pa[:, None, 0] - pb[None, :, 0], pa[:, None, 1] - pb[None, :, 1])
    return d.min()


def place_labels(target, cands, units, view):
    """Basic Labeling: labels on lines along the lines, other labels at the
    point / centroid. Labels that would overlap a placed label or extend beyond
    the map are left out."""
    W, H = view.W, view.H
    occupied = np.zeros((H, W), bool)
    groups = {}
    order = []
    for c in cands:
        key = (c["li"], c["key"])
        if key not in groups:
            groups[key] = {"label": c["label"], "sym": c["sym"], "lines": [], "points": []}
            order.append(key)
        groups[key]["lines"] += c["lines"]
        groups[key]["points"] += c["points"]
    # priority: higher first (/req/labels/placement); stable otherwise
    def prio(k):
        pl = groups[k]["label"].get("placement") or {}
        p = pl.get("priority")
        return -(float(p) if p is not None else 0.0)
    order.sort(key=prio)
    for key in order:
        g = groups[key]
        label = g["label"]
        pl = label.get("placement") or {}
        gap = units.px(pl.get("minSpacing"), 0.0) or 0.0
        curves = pl.get("curvesWithLine", True) is not False
        alternate = pl.get("alternate", False) is True
        els = build_label_elements(label, g["sym"], units)
        if not els:
            continue
        units_list = [[e] for e in els] if alternate else [els]
        placed_same = []   # quads of placed repetitions of this label
        for chain in join_lines(g["lines"]):
            poly = Poly(chain)
            if poly.L <= 0:
                continue
            rpoly = poly.reversed()
            # runs of the line inside the map
            ss = np.arange(0.0, poly.L + 0.5, 1.0)
            inside = np.array([0 <= poly.at(s)[0][0] <= W and 0 <= poly.at(s)[0][1] <= H for s in ss])
            runs = []
            i = 0
            while i < len(ss):
                if inside[i]:
                    j = i
                    while j + 1 < len(ss) and inside[j + 1]:
                        j += 1
                    runs.append((ss[i], ss[j]))
                    i = j + 1
                else:
                    i += 1
            for a, b in runs:
                Lr = b - a
                seq = []
                if alternate:
                    s = 0.0
                    k = 0
                    while True:
                        u = units_list[k % len(units_list)]
                        ul = max(e.x1 for e in u) - min(e.x0 for e in u)
                        if s + ul > Lr:
                            break
                        seq.append((u, s))
                        s += ul + gap
                        k += 1
                    total = s - gap if seq else 0
                else:
                    u = units_list[0]
                    ul = max(e.x1 for e in u) - min(e.x0 for e in u)
                    n = int(math.floor((Lr + gap) / (ul + gap))) if ul + gap > 0 else 0
                    for k in range(n):
                        seq.append((u, k * (ul + gap)))
                    total = n * ul + (n - 1) * gap if n else 0
                shift = a + (Lr - total) / 2.0
                last_end = -1e18
                for u, s0 in seq:
                    ux0 = min(e.x0 for e in u)
                    ul = max(e.x1 for e in u) - ux0
                    nominal = shift + s0
                    slide = max(gap / 2.0, 10.0)
                    offsets = [0.0]
                    k = 1
                    while k <= slide:
                        offsets += [float(k), float(-k)]
                        k += 1
                    for off in offsets:
                        s_start = nominal + off
                        if s_start < a - 1e-6 or s_start + ul > b + 1e-6:
                            continue
                        if s_start < last_end + gap - 1e-6:
                            continue
                        # reading direction: the chord from the start to the end
                        # of the label (for straight text, the line at its middle)
                        if curves:
                            pa, _ = poly.at(s_start)
                            pb, _ = poly.at(s_start + ul)
                            dx, dy = pb[0] - pa[0], pb[1] - pa[1]
                        else:
                            _, th = poly.at(s_start + ul / 2.0)
                            dx, dy = math.cos(th), math.sin(th)
                        if dx < -1e-9 or (abs(dx) <= 1e-9 and dy > 0):
                            P, s_st = rpoly, poly.L - s_start - ul
                        else:
                            P, s_st = poly, s_start
                        parts = unit_geometry(u, P, s_st - ux0, curves)
                        if too_sharp(parts):
                            continue
                        quads = quads_of(parts)
                        if not quads_inside(quads, W, H):
                            continue
                        m = quads_mask(quads, W, H)
                        if (m & occupied).any():
                            continue
                        # repetitions on other lines: shortest distance on the map
                        if gap > 0 and any(min_quad_distance(quads, q) < gap for q, ch in placed_same
                                           if ch is not chain):
                            continue
                        occupied |= m
                        placed_same.append((quads, chain))
                        draw_label_parts(target, parts, W, H)
                        last_end = s_start + ul
                        break
        # labels on points and polygons: at the point / centroid, not turned
        for p in g["points"]:
            parts = []
            for e in els:
                poly = Poly(np.array([[p[0] - 1.0, p[1]], [p[0] + 1.0, p[1]]]))
                parts += unit_geometry([e], poly, 1.0, False)
            quads = quads_of(parts)
            if not quads_inside(quads, W, H):
                continue
            m = quads_mask(quads, W, H)
            if (m & occupied).any():
                continue
            occupied |= m
            draw_label_parts(target, parts, W, H)


# ---------------------------------------------------------------- main loop

def sys_ids(view, layer, vpass, fpass, feature=None, fi=None):
    d = {
        "viz.sd": view.sd, "viz.pass": vpass,
        "viz.date": view.vis.get("date"), "viz.dateTime": view.vis.get("date"),
        "viz.timeInterval": view.vis.get("timeInterval"),
        "dataLayer.id": layer.id, "dataLayer.type": layer.type,
    }
    for cap in CAPABILITIES:
        d["capabilities." + cap] = True
    if layer.type == "vector":
        d["dataLayer.featuresGeometryDimension"] = layer.dim
        d["feature.pass"] = fpass
        if feature is not None:
            d["feature.id"] = feature.get("id", fi)
            d["feature.geometryDimension"] = geom_dim(feature["geometry"])
    return d


def int_or_none(v):
    try:
        if v is None or isinstance(v, bool):
            return None
        f = float(v)
        return int(f) if f.is_integer() else None
    except Exception:
        return None


def discover_passes(style, layers, view, name):
    """Pass numbers to render: 0, plus every value of the expressions that the
    style compares with `=` to viz.pass / feature.pass, for any feature."""
    exprs = collect_pass_exprs(style["stylingRules"], name, [])
    passes = {0}
    for layer in layers:
        feats = layer.features if layer.type == "vector" else [None]
        for fi, ft in enumerate(feats):
            ctx = Ctx(ft["properties"] if ft else {}, sys_ids(view, layer, None, None, ft, fi),
                      style["variables"])
            for e in exprs:
                v = int_or_none(ev(e, ctx))
                if v is not None:
                    passes.add(v)
    return sorted(passes)


def render_case(case):
    cdir = os.path.join(CASES, case)
    with open(os.path.join(cdir, "view-1.json"), encoding="utf-8") as f:
        view = View(json.load(f))
    style = load_style(os.path.join(cdir, "style.cs.json"))
    layers = load_layers(cdir, view)
    units = Units(view.sd, view.pmm)
    W, H = view.W, view.H
    canvas = Layer(W, H, rgb=np.ones((H, W, 3)) * np.asarray(color_rgb(view.background)), opaque=True)
    vpasses = discover_passes(style, layers, view, "viz.pass")
    fpasses = discover_passes(style, [l for l in layers if l.type == "vector"], view, "feature.pass")
    label_cands = []
    label_seen = set()
    stats = {"vpasses": vpasses, "fpasses": fpasses, "items": 0}
    for vp in vpasses:
        items = []
        for li, layer in enumerate(layers):
            if layer.type == "coverage":
                ctx = Ctx({}, sys_ids(view, layer, vp, None), style["variables"])
                raw = {}
                # symbolizer properties of coverages are kept raw for per-cell evaluation
                sym = apply_rules(style["stylingRules"], ctx, {})
                raw = collect_raw(style["stylingRules"], ctx, {})
                if not resolved_visibility(sym):
                    continue
                sym["__ctx__"] = ctx
                sym["__raw__"] = raw
                it = Item()
                it.layer, it.li, it.fi, it.fpass, it.sym = layer, li, 0, 0, sym
                it.pts, it.lines, it.polys = [], [], []
                it.z, it.opacity = resolved_zorder(sym), resolved_opacity(sym)
                it.cov = True
                items.append(it)
                continue
            for fi, ft in enumerate(layer.features):
                geo = None
                seen_syms = []
                for fp in fpasses:
                    ctx = Ctx(ft["properties"], sys_ids(view, layer, vp, fp, ft, fi), style["variables"])
                    sym = apply_rules(style["stylingRules"], ctx, {})
                    if not resolved_visibility(sym):
                        continue
                    key = json.dumps(sym, sort_keys=True, default=str)
                    if key in seen_syms:
                        continue      # same feature, same symbolizer: drawn once
                    seen_syms.append(key)
                    if geo is None:
                        geo = geom_parts(ft["geometry"], view)
                    it = Item()
                    it.layer, it.li, it.fi, it.fpass, it.sym = layer, li, fi, fp, sym
                    it.pts, it.lines, it.polys = geo
                    it.z, it.opacity = resolved_zorder(sym), resolved_opacity(sym)
                    it.cov = False
                    items.append(it)
                    lab = sym.get("label")
                    if isinstance(lab, dict) and lab.get("elements"):
                        lk = json.dumps(lab, sort_keys=True, default=str)
                        if (li, fi, lk) not in label_seen:
                            label_seen.add((li, fi, lk))
                            pts = list(geo[0]) + [np.asarray(polygon_centroid(r)) for r in geo[2]]
                            label_cands.append({"li": li, "key": lk, "label": lab, "sym": sym,
                                                "lines": [ft_line_px for ft_line_px in geo[1]],
                                                "points": pts})
        stats["items"] += len(items)
        draw_items(canvas, items, units, view)
    place_labels(canvas, label_cands, units, view)
    img = np.clip(canvas.rgb * 255.0 + 0.5, 0, 255).astype(np.uint8)
    os.makedirs(OUT, exist_ok=True)
    Image.fromarray(img, "RGB").save(os.path.join(OUT, case + "-1.png"))
    return stats


def collect_raw(rules, ctx, target):
    """Raw (unevaluated) symbolizer values of the selected rules, for coverage
    properties that are evaluated per cell."""
    for r in rules:
        sel = r.get("selector")
        if sel is not None and ev(sel, ctx) is not True:
            continue
        for k, v in (r.get("symbolizer") or {}).items():
            target[k] = v
        if r.get("nestedRules"):
            collect_raw(r["nestedRules"], ctx, target)
    return target


STAGES = ("coverage", "fill", "casing", "stroke", "center", "marker")


def draw_items(canvas, items, units, view):
    """Rendering order (clause 7 Rendering Order, /req/core/z-order,
    /req/vector/stroke, /req/vector/marker, /req/casing/*): within a
    visualization pass, by increasing zOrder; within one zOrder, the fills of
    all features, then casings, main strokes, center lines and markers; items
    in layer order, then feature order, then feature pass. Symbolizer opacity
    is applied to all items of one zOrder with the same opacity at once."""
    W, H = view.W, view.H
    zs = sorted(set(it.z for it in items))
    for z in zs:
        zitems = [it for it in items if it.z == z]
        zitems.sort(key=lambda it: (it.li, it.fi, it.fpass))
        ops = []
        for it in zitems:
            if it.opacity not in ops:
                ops.append(it.opacity)
        for op in ops:
            group = [it for it in zitems if it.opacity == op]
            if op >= 1.0:
                target = canvas
            else:
                target = Layer(W, H)
            for stage in STAGES:
                for it in group:
                    if stage == "coverage":
                        if it.cov:
                            draw_coverage(target, it.layer, it.sym, view)
                        continue
                    if it.cov:
                        continue
                    if stage == "fill":
                        draw_fill(target, it, units, W, H)
                    elif stage in ("casing", "stroke", "center"):
                        draw_stroke_part(target, it, units, W, H, stage)
                    elif stage == "marker":
                        draw_marker(target, it, units, W, H)
            if target is not canvas:
                canvas.composite(target, op)


def main(argv):
    cases = argv or sorted(d for d in os.listdir(CASES) if d.startswith("case-"))
    for c in cases:
        st = render_case(c)
        print(c, "viz passes", st["vpasses"], "feature passes", st["fpasses"], "items", st["items"])


if __name__ == "__main__":
    main(sys.argv[1:])
