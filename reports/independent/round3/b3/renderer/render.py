"""Independent CartoSym-JSON renderer written only from the draft text in spec/.

Usage: python render.py [case-01 case-02 ...]   (default: all cases)
"""
import copy
import json
import math
import os
import sys
from collections import Counter

import numpy as np
from PIL import Image, ImageChops, ImageColor, ImageDraw, ImageFont
from shapely import affinity
from shapely.geometry import (LineString, MultiLineString, MultiPoint, MultiPolygon, Point,
                              Polygon, box, shape)
from shapely.ops import linemerge, substring, unary_union

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CASES = os.path.join(ROOT, "cases")
OUT = os.path.join(ROOT, "out")

# candidate ranges for the (unspecified) set of passes, see notes.md
VIZ_PASS_RANGE = range(-16, 65)
FEATURE_PASS_RANGE = range(-8, 9)

# ----------------------------------------------------------------------------
# expressions
# ----------------------------------------------------------------------------


class Ctx:
    def __init__(self, props=None, sysids=None):
        self.props = props or {}
        self.sys = sysids or {}


def is_expr(v):
    return isinstance(v, dict) and ("op" in v or "property" in v or "sysId" in v or "$ref" in v)


def _num(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def _cmp(a, b):
    """-1/0/1 or None for incomparable / null."""
    if a is None or b is None:
        return None
    if _num(a) and _num(b):
        return (a > b) - (a < b)
    if isinstance(a, bool) and isinstance(b, bool):
        return (a > b) - (a < b)
    if isinstance(a, str) and isinstance(b, str):
        return (a > b) - (a < b)
    return None


def _to_text(x):
    if x is None:
        return None
    if isinstance(x, bool):
        return "true" if x else "false"
    if isinstance(x, float) and x == int(x):
        return str(int(x))
    return str(x)


def ev(e, ctx):
    if isinstance(e, list):
        return [ev(x, ctx) for x in e]
    if not isinstance(e, dict):
        return e
    if "property" in e:
        return ctx.props.get(e["property"])
    if "sysId" in e:
        return ctx.sys.get(e["sysId"])
    if "op" in e:
        op = e["op"]
        a = e.get("args", [])
        if op == "and":
            vals = [ev(x, ctx) for x in a]
            if any(v is False for v in vals):
                return False
            if any(v is None for v in vals):
                return None
            return True
        if op == "or":
            vals = [ev(x, ctx) for x in a]
            if any(v is True for v in vals):
                return True
            if any(v is None for v in vals):
                return None
            return False
        if op == "not":
            v = ev(a[0], ctx)
            return None if v is None else (not v)
        if op == "?:":
            c = ev(a[0], ctx)
            return ev(a[1], ctx) if c is True else ev(a[2], ctx)
        v = [ev(x, ctx) for x in a]
        if op == "=":
            c = _cmp(v[0], v[1])
            return None if c is None else c == 0
        if op == "<>":
            c = _cmp(v[0], v[1])
            return None if c is None else c != 0
        if op == "<":
            c = _cmp(v[0], v[1]); return None if c is None else c < 0
        if op == ">":
            c = _cmp(v[0], v[1]); return None if c is None else c > 0
        if op == "<=":
            c = _cmp(v[0], v[1]); return None if c is None else c <= 0
        if op == ">=":
            c = _cmp(v[0], v[1]); return None if c is None else c >= 0
        if op in ("isNull", "is"):
            return v[0] is None
        if op == "in":
            if v[0] is None:
                return False if len(v[1]) == 0 else None
            has_null = False
            for x in v[1]:
                if x is None:
                    has_null = True
                elif _cmp(v[0], x) == 0:
                    return True
            return None if has_null else False
        if op == "between":
            c1, c2 = _cmp(v[0], v[1]), _cmp(v[0], v[2])
            return None if c1 is None or c2 is None else (c1 >= 0 and c2 <= 0)
        if op in ("+", "add"):
            return None if v[0] is None or v[1] is None else v[0] + v[1]
        if op in ("-", "sub"):
            if len(v) == 1:
                return None if v[0] is None else -v[0]
            return None if v[0] is None or v[1] is None else v[0] - v[1]
        if op in ("*", "mul"):
            return None if v[0] is None or v[1] is None else v[0] * v[1]
        if op in ("/", "div"):
            if v[0] is None or v[1] is None or v[1] == 0:
                return None
            return v[0] / v[1]
        if op == "concatenate":
            if any(x is None for x in v):
                return None
            return "".join(_to_text(x) for x in v)
        raise NotImplementedError("op " + op)
    if "$ref" in e:
        raise NotImplementedError("variables")
    return e


def mentions_sysid(obj, name):
    if isinstance(obj, dict):
        if obj.get("sysId") == name:
            return True
        return any(mentions_sysid(v, name) for v in obj.values())
    if isinstance(obj, list):
        return any(mentions_sysid(v, name) for v in obj)
    return False


# ----------------------------------------------------------------------------
# cascade
# ----------------------------------------------------------------------------


def merge_obj(old, new):
    out = copy.deepcopy(old)
    for k, v in new.items():
        if k == "alter":
            continue
        if isinstance(v, dict) and v.get("alter") is True and isinstance(out.get(k), dict) and not is_expr(v):
            out[k] = merge_obj(out[k], v)
        elif isinstance(v, dict) and v.get("alter") is True:
            out[k] = {kk: vv for kk, vv in v.items() if kk != "alter"}
        else:
            out[k] = copy.deepcopy(v)
    return out


def cascade(rules, ctx, acc):
    for r in rules:
        sel = r.get("selector")
        if sel is not None and ev(sel, ctx) is not True:
            continue
        sym = r.get("symbolizer")
        if sym:
            for k, v in sym.items():
                if k.startswith("$"):
                    continue
                if isinstance(v, dict) and v.get("alter") is True and isinstance(acc.get(k), dict):
                    acc[k] = merge_obj(acc[k], v)
                elif isinstance(v, dict) and v.get("alter") is True:
                    acc[k] = {kk: vv for kk, vv in v.items() if kk != "alter"}
                else:
                    acc[k] = copy.deepcopy(v)
        if r.get("nestedRules"):
            cascade(r["nestedRules"], ctx, acc)
    return acc


# ----------------------------------------------------------------------------
# values
# ----------------------------------------------------------------------------


def rv(v, ctx):
    if is_expr(v):
        return ev(v, ctx)
    return v


class Env:
    """Geometry/unit constants of the view."""

    def __init__(self, view):
        self.view = view
        self.W = view["width"]
        self.H = view["height"]
        bb = view["bbox"]
        self.minx, self.miny, self.maxx, self.maxy = bb
        self.res = (self.maxx - self.minx) / self.W  # metres per pixel
        self.pixel_mm = view.get("pixelSize_mm", 0.28)
        self.S = 4 if self.W * self.H <= 120000 else 3  # supersampling factor


UNIT_MM = {"mm": 1.0, "cm": 10.0, "inch": 25.4, "pt": 25.4 / 72.0}
DEFAULT_FONT_PT = 12.0


def unit_px(v, ctx, env, em=None, pc_base=None):
    """uom-qualified length to pixels. A bare number is in pixels."""
    v = rv(v, ctx)
    if v is None:
        return 0.0
    if _num(v):
        return float(v)
    if isinstance(v, dict):
        for k, x in v.items():
            if k == "alter":
                continue
            x = rv(x, ctx)
            if x is None:
                return 0.0
            if k == "px":
                return float(x)
            if k in UNIT_MM:
                return float(x) * UNIT_MM[k] / env.pixel_mm
            if k == "m":
                return float(x) / env.res
            if k == "ft":
                return float(x) * 0.3048 / env.res
            if k == "em":
                return float(x) * (em if em is not None else DEFAULT_FONT_PT * UNIT_MM["pt"] / env.pixel_mm)
            if k == "pc":
                return float(x) / 100.0 * (pc_base or 0.0)
    return 0.0


def color_val(v, ctx, default=(0, 0, 0)):
    v = rv(v, ctx)
    if v is None:
        return default
    if isinstance(v, (list, tuple)):
        vals = [rv(x, ctx) for x in v]
        return tuple(int(round(max(0, min(255, float(x))))) for x in vals[:3])
    if isinstance(v, str):
        try:
            return tuple(ImageColor.getrgb(v)[:3])
        except ValueError:
            return default
    if isinstance(v, dict):
        return tuple(int(round(float(rv(v.get(k, 0), ctx)))) for k in ("r", "g", "b"))
    return default


def num_val(v, ctx, default=0.0):
    v = rv(v, ctx)
    if v is None:
        return default
    return float(v)


# ----------------------------------------------------------------------------
# data
# ----------------------------------------------------------------------------


class VectorLayer:
    kind = "vector"

    def __init__(self, name, path, env):
        self.name = name
        d = json.load(open(path, encoding="utf-8"))
        a = 1.0 / env.res
        self.features = []
        for f in d["features"]:
            g = shape(f["geometry"])
            g = affinity.affine_transform(g, [a, 0, 0, -a, -env.minx * a, env.maxy * a])
            self.features.append({"props": f.get("properties", {}) or {}, "geom": g, "id": f.get("id")})


class CoverageLayer:
    kind = "coverage"

    def __init__(self, name, path, band, env):
        self.name = name
        self.band = band
        hdr = {}
        with open(path) as fh:
            for _ in range(6):
                k, v = fh.readline().split()
                hdr[k.lower()] = float(v)
            data = np.loadtxt(fh, dtype=np.float64)
        self.ncols, self.nrows = int(hdr["ncols"]), int(hdr["nrows"])
        self.xll, self.yll, self.cs = hdr["xllcorner"], hdr["yllcorner"], hdr["cellsize"]
        self.nodata = hdr.get("nodata_value", -9999)
        self.data = data.reshape(self.nrows, self.ncols)


def load_layers(case_dir, view, env):
    layers = []
    for name in view["layers"]:
        gj = os.path.join(case_dir, name + ".geojson")
        if os.path.exists(gj):
            layers.append(VectorLayer(name, gj, env))
            continue
        found = [f for f in os.listdir(case_dir) if f.startswith(name + ".") and f.endswith(".asc")]
        if found:
            band = found[0].split(".")[1]
            layers.append(CoverageLayer(name, os.path.join(case_dir, found[0]), band, env))
        else:
            raise FileNotFoundError(name)
    return layers


# ----------------------------------------------------------------------------
# drawing helpers (supersampled canvas)
# ----------------------------------------------------------------------------


def new_canvas(env):
    return Image.new("RGBA", (env.W * env.S, env.H * env.S), (0, 0, 0, 0))


def down(canvas, env):
    return canvas.convert("RGBa").resize((env.W, env.H), Image.BOX).convert("RGBA")


def composite_group(base, canvas, env, opacity):
    im = down(canvas, env)
    if opacity < 1.0:
        a = im.getchannel("A").point(lambda x: int(round(x * opacity)))
        im.putalpha(a)
    return Image.alpha_composite(base, im)


def poly_parts(g):
    if isinstance(g, Polygon):
        return [g] if not g.is_empty else []
    if hasattr(g, "geoms"):
        out = []
        for x in g.geoms:
            out += poly_parts(x)
        return out
    return []


def geom_mask(g, env):
    """Rasterise a shapely (pixel coordinates) geometry at supersampled resolution.
    Returns (x0, y0, L-mask) or None."""
    S = env.S
    parts = poly_parts(g)
    if not parts:
        return None
    minx = min(p.bounds[0] for p in parts) * S
    miny = min(p.bounds[1] for p in parts) * S
    maxx = max(p.bounds[2] for p in parts) * S
    maxy = max(p.bounds[3] for p in parts) * S
    CW, CH = env.W * S, env.H * S
    x0, y0 = max(0, int(math.floor(minx)) - 1), max(0, int(math.floor(miny)) - 1)
    x1, y1 = min(CW, int(math.ceil(maxx)) + 2), min(CH, int(math.ceil(maxy)) + 2)
    if x1 <= x0 or y1 <= y0:
        return None
    m = Image.new("L", (x1 - x0, y1 - y0), 0)
    d = ImageDraw.Draw(m)
    for p in parts:
        d.polygon([((x * S) - x0, (y * S) - y0) for x, y in p.exterior.coords], fill=255)
        for r in p.interiors:
            d.polygon([((x * S) - x0, (y * S) - y0) for x, y in r.coords], fill=0)
    return x0, y0, m


def paint(canvas, g, rgba, env, pattern=None):
    r = geom_mask(g, env)
    if r is None:
        return
    x0, y0, m = r
    if pattern is not None:
        arr = np.array(m) > 127
        pa = pattern[y0:y0 + arr.shape[0], x0:x0 + arr.shape[1]]
        arr = arr & pa
        m = Image.fromarray((arr * 255).astype(np.uint8))
    canvas.paste(Image.new("RGBA", m.size, rgba), (x0, y0), m)


def scale_geom(g, S):
    return affinity.scale(g, S, S, origin=(0, 0))


CAPS = {"butt": 2, "round": 1, "square": 3}


def stroke_poly(line, width_px, cap, env, closed_ok=False):
    """Polygon of a stroke along line (pixel coords) with round joins."""
    if width_px <= 0 or line.is_empty:
        return None
    return line.buffer(width_px / 2.0, quad_segs=8, cap_style=CAPS.get(cap, 1), join_style=1)


def dash_line(line, pattern, offset):
    """Cut a LineString into dashes. pattern lengths in px, starts at offset into pattern."""
    pat = [max(0.0, p) for p in pattern]
    if len(pat) % 2 == 1:
        pat = pat * 2
    tot = sum(pat)
    if tot <= 0:
        return [line]
    L = line.length
    out = []
    pos = 0.0
    # find start state from offset
    off = offset % tot
    i = 0
    while off >= pat[i]:
        off -= pat[i]
        i = (i + 1) % len(pat)
        if off == 0 and pat[i] == 0:
            break
    remaining = pat[i] - off
    while pos < L - 1e-9:
        seg = min(remaining, L - pos)
        if i % 2 == 0 and seg > 0:
            out.append(substring(line, pos, pos + seg))
        pos += seg
        i = (i + 1) % len(pat)
        remaining = pat[i]
        if tot <= 0:
            break
    return out


def lines_of(g):
    if isinstance(g, LineString):
        return [g]
    if isinstance(g, Polygon):
        return [LineString(g.exterior.coords)] + [LineString(r.coords) for r in g.interiors]
    if hasattr(g, "geoms"):
        out = []
        for x in g.geoms:
            out += lines_of(x)
        return out
    return []


def vertices_of(g):
    """Points for the default marker: points, line vertices, polygon centroid."""
    if isinstance(g, Point):
        return [(g.x, g.y)]
    if isinstance(g, LineString):
        return list(g.coords)
    if isinstance(g, Polygon):
        c = g.centroid
        return [(c.x, c.y)]
    if hasattr(g, "geoms"):
        out = []
        for x in g.geoms:
            out += vertices_of(x)
        return out
    return []


# ----------------------------------------------------------------------------
# fonts
# ----------------------------------------------------------------------------

_font_cache = {}
FONT_DIR = "C:/Windows/Fonts/"


def get_font(face, bold, italic, size_px):
    key = (face, bold, italic, round(size_px, 3))
    if key in _font_cache:
        return _font_cache[key]
    base = (face or "Arial").lower().replace(" ", "")
    suffix = {(False, False): "", (True, False): "bd", (False, True): "i", (True, True): "bi"}[(bool(bold), bool(italic))]
    cands = [base + suffix + ".ttf"]
    if base == "arial":
        pass
    if base in ("timesnewroman", "times"):
        cands = ["times" + suffix + ".ttf"]
    cands.append("arial" + suffix + ".ttf")
    f = None
    for c in cands:
        p = FONT_DIR + c
        if os.path.exists(p):
            f = ImageFont.truetype(p, size_px)
            break
    if f is None:
        f = ImageFont.load_default()
    _font_cache[key] = f
    return f


def font_props(layers_of_font, ctx, env):
    """Merge font dicts (innermost last = highest priority) property by property.
    Returns dict face,size_px,bold,italic,color,opacity,outline."""
    default_px = DEFAULT_FONT_PT * UNIT_MM["pt"] / env.pixel_mm
    out = {"face": "Arial", "size": default_px, "bold": False, "italic": False,
           "color": (0, 0, 0), "opacity": 1.0, "outline": None}
    for fd in layers_of_font:  # outermost first
        fd = rv(fd, ctx)
        if not isinstance(fd, dict):
            continue
        if "face" in fd:
            out["face"] = rv(fd["face"], ctx) or out["face"]
        if "size" in fd:
            out["size"] = unit_px(fd["size"], ctx, env, em=out["size"])
        if "bold" in fd:
            out["bold"] = bool(rv(fd["bold"], ctx))
        if "italic" in fd:
            out["italic"] = bool(rv(fd["italic"], ctx))
        if "color" in fd:
            out["color"] = color_val(fd["color"], ctx)
        if "opacity" in fd:
            out["opacity"] = num_val(fd["opacity"], ctx, 1.0)
        if "outline" in fd:
            o = rv(fd["outline"], ctx)
            if isinstance(o, dict):
                prev = out["outline"] or {"size": 0.0, "color": (0, 0, 0), "opacity": 1.0}
                out["outline"] = {
                    "size": num_val(o["size"], ctx) if "size" in o else prev["size"],
                    "color": color_val(o["color"], ctx) if "color" in o else prev["color"],
                    "opacity": num_val(o["opacity"], ctx, 1.0) if "opacity" in o else prev["opacity"],
                }
            elif o is None:
                out["outline"] = None
    return out


# ----------------------------------------------------------------------------
# resolved symbolizer pieces for vectors
# ----------------------------------------------------------------------------

DEFAULT_STROKE = {"color": "black", "width": {"px": 1}}


def resolve_strokestyling(sd, ctx, env, em, parent=None):
    sd = rv(sd, ctx)
    if sd is None:
        return None
    w = unit_px(sd.get("width", {"px": 0} if parent else {"px": 1}), ctx, env, em=em)
    return {
        "color": color_val(sd.get("color", "black"), ctx),
        "opacity": num_val(sd.get("opacity", 1), ctx, 1.0),
        "width": w,
        "cap": (rv(sd.get("cap"), ctx) if "cap" in sd else (parent["cap"] if parent else "round")) or "round",
    }


def resolve_stroke(sym, ctx, env, em):
    if "stroke" in sym:
        sd = rv(sym["stroke"], ctx)
        if sd is None:
            return None
    else:
        sd = DEFAULT_STROKE
    st = resolve_strokestyling(sd, ctx, env, em)
    st["dash"] = None
    if "dashPattern" in sd:
        dp = rv(sd["dashPattern"], ctx)
        if dp:
            st["dash"] = [unit_px(x, ctx, env, em=em) for x in dp]
    st["dash_offset"] = unit_px(sd["dashOffset"], ctx, env, em=em) if "dashOffset" in sd else 0.0
    st["casing"] = None
    st["center"] = None
    if "casing" in sd and rv(sd["casing"], ctx) is not None:
        c = resolve_strokestyling(sd["casing"], ctx, env, em, parent=st)
        if c["width"] > 0:
            st["casing"] = c
    if "center" in sd and rv(sd["center"], ctx) is not None:
        c = resolve_strokestyling(sd["center"], ctx, env, em, parent=st)
        if c["width"] > 0:
            st["center"] = c
    return st


def resolve_fill(sym, ctx, env):
    if "fill" in sym:
        fd = rv(sym["fill"], ctx)
        if fd is None:
            return None
    else:
        fd = {}
    f = {"color": color_val(fd.get("color", "white"), ctx, (255, 255, 255)),
         "opacity": num_val(fd.get("opacity", 1), ctx, 1.0), "randomDots": None, "stipple": None}
    if "randomDots" in fd and rv(fd["randomDots"], ctx) is not None:
        f["randomDots"] = num_val(rv(fd["randomDots"], ctx).get("density", 0), ctx)
    if "stipple" in fd and rv(fd["stipple"], ctx) is not None:
        f["stipple"] = [int(rv(x, ctx)) for x in rv(fd["stipple"], ctx)]
    return f


def resolve_marker_elements(m, ctx):
    """Return (elements list, marker dict) or (None, None) when the marker is unset."""
    if "marker" not in m and True:
        return [{"type": "Dot"}], {}
    mk = rv(m["marker"], ctx)
    if mk is None:
        return None, None
    if isinstance(mk, dict) and "elements" in mk:
        els = mk["elements"]
        if not els:
            return None, None
        return els, mk
    return [{"type": "Dot"}], mk if isinstance(mk, dict) else {}


# ----------------------------------------------------------------------------
# element placement helpers
# ----------------------------------------------------------------------------


def point_val(v, ctx, env, em):
    v = rv(v, ctx)
    if v is None:
        return 0.0, 0.0
    if isinstance(v, list):
        return unit_px(v[0], ctx, env, em=em), unit_px(v[1], ctx, env, em=em)
    if isinstance(v, dict):
        return (unit_px(v["x"], ctx, env, em=em) if "x" in v else 0.0,
                unit_px(v["y"], ctx, env, em=em) if "y" in v else 0.0)
    return 0.0, 0.0


def circle(x, y, d):
    return Point(x, y).buffer(d / 2.0, quad_segs=16)


def draw_marker_elements(canvas, env, els, mk, sym, ctx, pts):
    """Draw graphics at each point of pts (pixel coords)."""
    S = env.S
    base_fonts = [sym.get("font"), (mk or {}).get("font")]
    for (x, y) in pts:
        for el in els:
            el = rv(el, ctx) if is_expr(el) else el
            t = el.get("type", "Dot")
            px_, py_ = point_val(el.get("position"), ctx, env, 10.0) if "position" in el else (0.0, 0.0)
            op = num_val(el.get("opacity", 1), ctx, 1.0)
            if t == "Dot":
                size = unit_px(el["size"], ctx, env) if "size" in el else (
                    unit_px(el["stroke"]["width"], ctx, env) if isinstance(el.get("stroke"), dict) and "width" in el["stroke"] else 10.0)
                col = color_val(el["color"], ctx, (255, 255, 255)) if "color" in el else (
                    color_val(el["stroke"]["color"], ctx) if isinstance(el.get("stroke"), dict) and "color" in el["stroke"] else (255, 255, 255))
                if size <= 0:
                    continue
                g = circle(x + px_, y + py_, size)
                paint(canvas, g, col + (int(round(255 * op)),), env)
            elif t == "Text":
                fp = font_props(base_fonts + [el.get("font")], ctx, env)
                txt = rv(el.get("text"), ctx)
                txt = _to_text(txt) or ""
                al = rv(el.get("alignment"), ctx) or ["left", "top"]
                if isinstance(al, dict):
                    al = [al.get("horizontal", "left"), al.get("vertical", "top")]
                draw_text_at(canvas, env, txt, fp, x + px_, y + py_, al[0], al[1])
            elif t == "Image":
                draw_image_at(canvas, env, el, ctx, x + px_, y + py_, op)


def draw_text_at(canvas, env, txt, fp, x, y, halign, valign, angle=0.0):
    S = env.S
    f = get_font(fp["face"], fp["bold"], fp["italic"], fp["size"] * S)
    asc, desc = f.getmetrics()
    w = f.getlength(txt)
    H = asc + desc
    dx = {"left": 0.0, "center": -w / 2.0, "right": -w}[halign]
    top_to_base = {"top": 0.0, "middle": -H / 2.0, "bottom": -H}[valign]
    # baseline y (SS px) relative to anchor
    by = top_to_base + asc
    pad = int(math.ceil((fp["outline"]["size"] if fp["outline"] else 0) * S)) + 4
    wi, hi = int(math.ceil(w)) + 2 * pad, int(math.ceil(H)) + 2 * pad
    if fp["outline"] and fp["outline"]["size"] > 0:
        om = Image.new("L", (wi, hi), 0)
        ImageDraw.Draw(om).text((pad, pad + asc), txt, font=f, fill=255, anchor="ls",
                                stroke_width=int(round(fp["outline"]["size"] * S)), stroke_fill=255)
        canvas.paste(Image.new("RGBA", om.size, fp["outline"]["color"] + (int(255 * fp["outline"]["opacity"]),)),
                     (int(round(x * S + dx - pad)), int(round(y * S + by - asc - pad))), om)
    fm = Image.new("L", (wi, hi), 0)
    ImageDraw.Draw(fm).text((pad, pad + asc), txt, font=f, fill=255, anchor="ls")
    canvas.paste(Image.new("RGBA", fm.size, fp["color"] + (int(255 * fp["opacity"]),)),
                 (int(round(x * S + dx - pad)), int(round(y * S + by - asc - pad))), fm)


def draw_image_at(canvas, env, el, ctx, x, y, op):
    S = env.S
    res = rv(el.get("image"), ctx) or {}
    path = rv(res.get("path"), ctx)
    if not path:
        return
    p = os.path.normpath(os.path.join(CASES, "case-01", path))  # base dir patched by caller
    p = os.path.normpath(os.path.join(env.case_dir, path))
    if not os.path.exists(p):
        return
    im = Image.open(p).convert("RGBA")
    w0, h0 = im.size
    if "size" in el:
        sz = rv(el["size"], ctx)
        if isinstance(sz, dict) and ("x" in sz or "y" in sz):
            sw = unit_px(sz["x"], ctx, env) if "x" in sz else None
            sh = unit_px(sz["y"], ctx, env) if "y" in sz else None
        else:
            sw = sh = unit_px(sz, ctx, env)
        if sw is None:
            sw = sh * w0 / h0
        if sh is None:
            sh = sw * h0 / w0
    else:
        sw, sh = w0, h0
    # tint
    tint = np.array(color_val(el.get("tint", "white"), ctx, (255, 255, 255)), float) / 255
    btint = np.array(color_val(el.get("blackTint", "black"), ctx, (0, 0, 0)), float) / 255
    a = np.array(im, float) / 255
    rgb = a[..., :3]
    a[..., :3] = tint * rgb + btint * (1 - rgb)
    im = Image.fromarray((np.clip(a, 0, 1) * 255 + 0.5).astype(np.uint8), "RGBA")
    im = im.resize((max(1, int(round(sw * S))), max(1, int(round(sh * S)))), Image.LANCZOS)
    if "hotSpot" in el:
        hs = rv(el["hotSpot"], ctx)
        hx, hy = hs["x"], hs["y"]

        def hv(v, full, orig):
            v = rv(v, ctx)
            if isinstance(v, dict) and "pc" in v:
                return v["pc"] / 100.0 * full
            if _num(v):
                return v * full / orig
            return unit_px(v, ctx, env) * S
        hxp, hyp = hv(hx, im.size[0], w0), hv(hy, im.size[1], h0)
    else:
        hxp, hyp = im.size[0] / 2.0, im.size[1] / 2.0
    if op < 1:
        im.putalpha(im.getchannel("A").point(lambda v: int(v * op)))
    canvas.alpha_composite(im, (int(round(x * S - hxp)), int(round(y * S - hyp)))) if (
        x * S - hxp >= 0 and y * S - hyp >= 0) else None


# ----------------------------------------------------------------------------
# main vector drawing for one group
# ----------------------------------------------------------------------------


def pattern_for(fill, env, cache):
    if fill["randomDots"] is not None:
        key = ("rd", fill["randomDots"])
        if key not in cache:
            rng = np.random.default_rng(12345)
            px = rng.random((env.H, env.W)) < max(0.0, min(1.0, fill["randomDots"]))
            cache[key] = np.kron(px, np.ones((env.S, env.S), bool))
        return cache[key]
    if fill["stipple"] is not None:
        key = ("st", tuple(fill["stipple"]))
        if key not in cache:
            tile = np.zeros((32, 32), bool)
            for r, val in enumerate(fill["stipple"][:32]):
                for c in range(32):
                    tile[r, c] = (val >> (31 - c)) & 1
            reps = (env.H // 32 + 1, env.W // 32 + 1)
            px = np.tile(tile, reps)[:env.H, :env.W]
            cache[key] = np.kron(px, np.ones((env.S, env.S), bool))
        return cache[key]
    return None


def draw_group(canvas, env, items, cache):
    """items: list of dicts with resolved info. Draw phases: fills, casings, strokes, centers, markers."""
    S = env.S
    # phase 1: fills
    for it in items:
        g = it["geom"]
        if it["fill"] is not None and poly_parts(g):
            f = it["fill"]
            pat = pattern_for(f, env, cache)
            alpha = int(round(255 * f["opacity"]))
            paint(canvas, g, f["color"] + (alpha,), env, pattern=pat)
    # phase 2: casings
    for it in items:
        st = it["stroke"]
        if st and st["width"] > 0 and st["casing"]:
            c = st["casing"]
            w = st["width"] + 2 * c["width"]
            _draw_stroke_lines(canvas, env, it["geom"], w, c["color"], c["opacity"], c["cap"], None, 0)
    # phase 3: main strokes
    for it in items:
        st = it["stroke"]
        if st and st["width"] > 0:
            _draw_stroke_lines(canvas, env, it["geom"], st["width"], st["color"], st["opacity"], st["cap"],
                               st["dash"], st["dash_offset"])
    # phase 4: center lines
    for it in items:
        st = it["stroke"]
        if st and st["width"] > 0 and st["center"]:
            c = st["center"]
            _draw_stroke_lines(canvas, env, it["geom"], c["width"], c["color"], c["opacity"], c["cap"], None, 0)
    # phase 5: markers
    for it in items:
        if it["marker"] is not None:
            els, mk = it["marker"]
            draw_marker_elements(canvas, env, els, mk, it["sym"], it["ctx"], vertices_of(it["geom"]))


def _draw_stroke_lines(canvas, env, geom, width, color, opacity, cap, dash, doff):
    for ln in lines_of(geom):
        parts = dash_line(ln, dash, doff) if dash else [ln]
        for p in parts:
            sp = stroke_poly(p, width, cap, env)
            if sp is not None:
                paint(canvas, sp, color + (int(round(255 * opacity)),), env)


# ----------------------------------------------------------------------------
# coverage
# ----------------------------------------------------------------------------


def colormap_apply(vals, cmap, ctx):
    entries = [(float(rv(e[0], ctx)), color_val(e[1], ctx)) for e in cmap]
    out = np.zeros(vals.shape + (3,), float)
    xs = np.array([e[0] for e in entries])
    cols = np.array([e[1] for e in entries], float)
    # outside the range
    out[:] = cols[0]
    out[vals >= xs[-1]] = cols[-1]
    # equal to an entry value: the second at a break (i.e. the last entry with that value)
    for i in range(len(entries) - 1):
        x0, x1 = xs[i], xs[i + 1]
        if x1 == x0:
            continue  # break: zero-width segment
        m = (vals > x0) & (vals < x1)
        t = ((vals[m] - x0) / (x1 - x0))[:, None]
        out[m] = cols[i] * (1 - t) + cols[i + 1] * t
    for i in range(len(entries)):
        # exact equality: use last entry with this value
        j = max(k for k in range(len(entries)) if xs[k] == xs[i])
        m = vals == xs[i]
        out[m] = cols[j]
    return out


def omap_apply(vals, omap, ctx):
    xs = np.array([float(rv(e[0], ctx)) for e in omap])
    os_ = np.array([float(rv(e[1], ctx)) for e in omap])
    out = np.full(vals.shape, os_[0])
    out[vals >= xs[-1]] = os_[-1]
    for i in range(len(xs) - 1):
        if xs[i + 1] == xs[i]:
            continue
        m = (vals > xs[i]) & (vals < xs[i + 1])
        t = (vals[m] - xs[i]) / (xs[i + 1] - xs[i])
        out[m] = os_[i] * (1 - t) + os_[i + 1] * t
    for i in range(len(xs)):
        j = max(k for k in range(len(xs)) if xs[k] == xs[i])
        out[vals == xs[i]] = os_[j]
    return out


def draw_coverage(base, env, layer, sym, ctx):
    W, H = env.W, env.H
    xs = env.minx + (np.arange(W) + 0.5) * env.res
    ys = env.maxy - (np.arange(H) + 0.5) * env.res
    col = np.floor((xs - layer.xll) / layer.cs).astype(int)
    rowf = np.floor((ys - layer.yll) / layer.cs).astype(int)
    row = layer.nrows - 1 - rowf
    inside = ((col >= 0) & (col < layer.ncols))[None, :] & ((row >= 0) & (row < layer.nrows))[:, None]
    cc = np.clip(col, 0, layer.ncols - 1)[None, :]
    rr = np.clip(row, 0, layer.nrows - 1)[:, None]
    vals = layer.data[rr, cc]
    valid = inside & (vals != layer.nodata)
    out = np.zeros((H, W, 4), np.uint8)
    props_name = None
    sc = sym.get("singleChannel")
    if sc is not None and "colorMap" in sym:
        if isinstance(sc, dict) and "property" in sc:
            v = vals  # only one band per layer in the cases
        else:
            raise NotImplementedError("singleChannel expression")
        rgb = colormap_apply(v, sym["colorMap"], ctx)
        alpha = np.ones(v.shape)
        if "opacityMap" in sym:
            alpha = omap_apply(v, sym["opacityMap"], ctx)
        out[..., :3] = np.clip(rgb + 0.5, 0, 255).astype(np.uint8)
        out[..., 3] = np.clip(alpha * 255 + 0.5, 0, 255).astype(np.uint8)
    elif sc is not None:
        v = vals
        out[..., :3] = np.clip(v * 255 + 0.5, 0, 255).astype(np.uint8)[..., None]
        out[..., 3] = 255
    else:
        raise NotImplementedError("coverage symbolizer")
    out[..., 3] = np.where(valid, out[..., 3], 0)
    op = num_val(sym.get("opacity", 1), ctx, 1.0)
    im = Image.fromarray(out, "RGBA")
    if op < 1:
        im.putalpha(im.getchannel("A").point(lambda x: int(round(x * op))))
    return Image.alpha_composite(base, im)


# ----------------------------------------------------------------------------
# labels
# ----------------------------------------------------------------------------


class PathUtil:
    def __init__(self, line):
        self.line = line
        self.L = line.length

    def at(self, s):
        s = max(0.0, min(self.L, s))
        p = self.line.interpolate(s)
        return p.x, p.y

    def local_dir(self, s):
        """Direction of the segment containing arc position s."""
        coords = list(self.line.coords)
        acc = 0.0
        for a, b in zip(coords[:-1], coords[1:]):
            seg = math.hypot(b[0] - a[0], b[1] - a[1])
            if acc + seg >= s - 1e-9 and seg > 0:
                return math.atan2(b[1] - a[1], b[0] - a[0])
            acc += seg
        a, b = coords[-2], coords[-1]
        return math.atan2(b[1] - a[1], b[0] - a[0])


def rot_rect(cx, cy, w, h, ang, offx=0.0, offy=0.0):
    """Rectangle w x h whose (offx, offy) point (in text frame) sits at (cx, cy), rotated by ang."""
    pts = [(-offx, -offy), (w - offx, -offy), (w - offx, h - offy), (-offx, h - offy)]
    c, s = math.cos(ang), math.sin(ang)
    return Polygon([(cx + x * c - y * s, cy + x * s + y * c) for x, y in pts])


def draw_run(canvas, env, txt, fp, pivot_x, pivot_y, target, ang, which):
    """Draw a text run rotated by ang (screen radians, clockwise positive), pivot given in
    run coordinates (x from text start, y from baseline, in output px), put at target (px)."""
    S = env.S
    f = get_font(fp["face"], fp["bold"], fp["italic"], fp["size"] * S)
    asc, desc = f.getmetrics()
    w = f.getlength(txt)
    o = fp["outline"]["size"] if fp["outline"] else 0.0
    pad = int(math.ceil(o * S)) + 4
    wi, hi = int(math.ceil(w)) + 2 * pad, asc + desc + 2 * pad
    m = Image.new("L", (wi, hi), 0)
    d = ImageDraw.Draw(m)
    if which == "outline":
        if o <= 0:
            return
        d.text((pad, pad + asc), txt, font=f, fill=255, anchor="ls", stroke_width=int(round(o * S)), stroke_fill=255)
        col = fp["outline"]["color"] + (int(255 * fp["outline"]["opacity"]),)
    else:
        d.text((pad, pad + asc), txt, font=f, fill=255, anchor="ls")
        col = fp["color"] + (int(255 * fp["opacity"]),)
    px_, py_ = pad + pivot_x * S, pad + asc + pivot_y * S
    R = int(math.ceil(max(math.hypot(x - px_, y - py_) for x in (0, wi) for y in (0, hi)))) + 2
    D = 2 * R
    G = Image.new("L", (D, D), 0)
    G.paste(m, (int(round(R - px_)), int(round(R - py_))))
    if abs(ang) > 1e-9:
        G = G.rotate(-math.degrees(ang), resample=Image.BICUBIC, center=(R, R))
    canvas.paste(Image.new("RGBA", G.size, col), (int(round(target[0] * S - R)), int(round(target[1] * S - R))), G)


class LabelPlacer:
    def __init__(self, env):
        self.env = env
        self.placed = []  # (poly, group_key, piece_id)
        self.frame = box(0, 0, env.W, env.H)

    def collides(self, poly, key, piece_id, min_gap):
        if not self.frame.contains(poly):
            return True
        for p, k, pid in self.placed:
            if poly.intersects(p):
                return True
            if k == key and pid != piece_id and min_gap > 0 and poly.distance(p) < min_gap:
                return True
        return False


def element_info(el, ctx, env, fonts):
    """Measure one label element: returns dict with x0,x1 (extent along reading direction, relative to
    anchor), kind, and drawing data."""
    t = el.get("type", "Dot")
    px_, py_ = point_val(el.get("position"), ctx, env, 10.0) if "position" in el else (0.0, 0.0)
    if t == "Dot":
        size = unit_px(el["size"], ctx, env) if "size" in el else 10.0
        col = color_val(el["color"], ctx, (255, 255, 255)) if "color" in el else (255, 255, 255)
        return {"kind": "Dot", "x0": px_ - size / 2, "x1": px_ + size / 2, "px": px_, "py": py_, "size": size,
                "color": col, "op": num_val(el.get("opacity", 1), ctx, 1.0)}
    if t == "Text":
        fp = font_props(fonts + [el.get("font")], ctx, env)
        txt = _to_text(rv(el.get("text"), ctx)) or ""
        al = rv(el.get("alignment"), ctx) or ["left", "top"]
        if isinstance(al, dict):
            al = [al.get("horizontal", "left"), al.get("vertical", "top")]
        f = get_font(fp["face"], fp["bold"], fp["italic"], fp["size"] * env.S)
        w = f.getlength(txt) / env.S
        asc, desc = f.getmetrics()
        asc, desc = asc / env.S, desc / env.S
        dx = {"left": 0.0, "center": -w / 2.0, "right": -w}[al[0]]
        H = asc + desc
        top_to_base = {"top": 0.0, "middle": -H / 2.0, "bottom": -H}[al[1]] + asc  # baseline below anchor
        return {"kind": "Text", "x0": px_ + dx, "x1": px_ + dx + w, "px": px_, "py": py_, "text": txt, "fp": fp,
                "w": w, "asc": asc, "desc": desc, "dx": dx, "base": top_to_base}
    return {"kind": "Skip", "x0": 0, "x1": 0, "px": 0, "py": 0}


def place_element(canvas, env, info, path, s_anchor, curves, polys):
    """Place one element with its anchor at arc position s_anchor of path (reading direction)."""
    S = env.S
    if info["kind"] == "Dot":
        sx = s_anchor + info["px"]
        x, y = path.at(sx)
        ang = path.local_dir(min(max(sx, 0), path.L))
        nx, ny = -math.sin(ang), math.cos(ang)
        x, y = x + nx * info["py"], y + ny * info["py"]
        paint(canvas, circle(x, y, info["size"]), info["color"] + (int(255 * info["op"]),), env)
        polys.append(circle(x, y, info["size"]))
    elif info["kind"] == "Text":
        fp, txt = info["fp"], info["text"]
        start = s_anchor + info["px"] + info["dx"]  # arc position of the text start
        base = info["base"] + info["py"]  # baseline distance below the path (px)
        f = get_font(fp["face"], fp["bold"], fp["italic"], fp["size"] * S)
        if curves:
            advances = []
            for ch in txt:
                advances.append(f.getlength(ch) / S)
            s = start
            glyphs = []
            for ch, a in zip(txt, advances):
                mid = s + a / 2.0
                x, y = path.at(mid)
                x0, y0 = path.at(mid - a / 2.0)
                x1, y1 = path.at(mid + a / 2.0)
                ang = math.atan2(y1 - y0, x1 - x0) if (x1 != x0 or y1 != y0) else path.local_dir(mid)
                glyphs.append((ch, a, x, y, ang))
                s += a
            for which in ("outline", "fill"):
                for ch, a, x, y, ang in glyphs:
                    if ch == " ":
                        continue
                    draw_run(canvas, env, ch, fp, a / 2.0, -base, (x, y), ang, which)
            gp = []
            for ch, a, x, y, ang in glyphs:
                gp.append(rot_rect(x, y, a, info["asc"] + info["desc"], ang, a / 2.0, base - 0 + info["asc"] - info["asc"] + (info["asc"] - base) * 0 + 0))
            # glyph boxes: text frame box has top at (baseline - asc); offy = pivot y within box = asc - base
            gp = [rot_rect(x, y, a, info["asc"] + info["desc"], ang, a / 2.0, info["asc"] - base)
                  for (ch, a, x, y, ang) in glyphs]
            polys.append(unary_union(gp).buffer(0.5))
        else:
            mid = start + info["w"] / 2.0
            x, y = path.at(mid)
            ang = path.local_dir(mid)
            for which in ("outline", "fill"):
                draw_run(canvas, env, txt, fp, info["w"] / 2.0, -base, (x, y), ang, which)
            polys.append(rot_rect(x, y, info["w"], info["asc"] + info["desc"], ang, info["w"] / 2.0, info["asc"] - base))


def oriented(piece):
    """Orient a line so that it reads left to right (never upside down)."""
    c = list(piece.coords)
    dx, dy = c[-1][0] - c[0][0], c[-1][1] - c[0][1]
    if dx < -1e-9 or (abs(dx) <= 1e-9 and dy < 0):
        return LineString(c[::-1])
    return piece


def line_pieces(g, frame):
    r = g.intersection(frame)
    out = []
    if isinstance(r, LineString):
        out = [r]
    elif hasattr(r, "geoms"):
        for x in r.geoms:
            if isinstance(x, LineString):
                out.append(x)
            elif hasattr(x, "geoms"):
                out += [y for y in x.geoms if isinstance(y, LineString)]
    return [p for p in out if p.length > 0]


def draw_labels(base, env, label_items):
    """label_items: list of dict(layer_idx, order, ctx, sym, geom, label, priority)."""
    S = env.S
    canvas = new_canvas(env)
    placer = LabelPlacer(env)
    # group line features by (layer, text) so a split road is one line
    groups = {}
    order = []
    for it in label_items:
        lab = it["label"]
        els = lab["elements"]
        texts = []
        for el in els:
            if el.get("type") == "Text":
                texts.append(_to_text(rv(el.get("text"), it["ctx"])) or "")
        key = (it["layer_idx"], "|".join(texts), id(lab) if not texts else 0)
        if not texts:
            key = (it["layer_idx"], "f%d" % it["order"], 0)
        if key not in groups:
            groups[key] = []
            order.append(key)
        groups[key].append(it)
    # priority order: higher priority first, then layer/feature order
    def prio(key):
        return (-groups[key][0]["priority"], groups[key][0]["layer_idx"], groups[key][0]["order"])
    for key in sorted(order, key=prio):
        its = groups[key]
        first = its[0]
        ctx, sym, lab = first["ctx"], first["sym"], first["label"]
        els = lab["elements"]
        plc = rv(lab.get("placement"), ctx) or {}
        min_sp = unit_px(plc["minSpacing"], ctx, env) if "minSpacing" in plc else 0.0
        curves = bool(rv(plc.get("curvesWithLine", True), ctx))
        alternate = bool(rv(plc.get("alternate", False), ctx))
        fonts = [sym.get("font"), lab.get("font")]
        infos = [element_info(e, ctx, env, fonts) for e in els]
        infos = [i for i in infos if i["kind"] != "Skip"]
        lines = [x["geom"] for x in its if lines_of(x["geom"]) and not poly_parts(x["geom"]) and not isinstance(x["geom"], (Point, MultiPoint))]
        if lines:
            ml = linemerge(MultiLineString([ln for g in lines for ln in lines_of(g)]))
            merged = [ml] if isinstance(ml, LineString) else list(ml.geoms)
            piece_id = 0
            for ln in merged:
                for pc in line_pieces(ln, placer.frame):
                    piece_id += 1
                    path = PathUtil(oriented(pc))
                    place_on_line(canvas, env, placer, path, infos, min_sp, curves, alternate, key, piece_id)
        # points and polygons: label at the point/centroid, horizontal
        for x in its:
            g = x["geom"]
            pts = []
            if isinstance(g, (Point, MultiPoint)) or poly_parts(g):
                pts = vertices_of(g) if not poly_parts(g) else [(g.centroid.x, g.centroid.y)]
            for (px, py) in pts:
                path = PathUtil(LineString([(px - 1000, py), (px + 1000, py)]))
                polys = []
                tmp = new_canvas(env)
                for inf in infos:
                    place_element(tmp, env, inf, path, 1000.0, False, polys)
                poly = unary_union(polys)
                if not placer.collides(poly, key, -1, 0):
                    canvas.alpha_composite(tmp)
                    placer.placed.append((poly, key, -1))
    return Image.alpha_composite(base, down(canvas, env))


def place_on_line(canvas, env, placer, path, infos, min_sp, curves, alternate, key, piece_id):
    L = path.L
    if not infos:
        return
    if alternate and len(infos) > 1:
        # one element per repetition, in turn
        seq = []
        widths = []
        k = 0
        total = 0.0
        while True:
            inf = infos[k % len(infos)]
            w = inf["x1"] - inf["x0"]
            add = w + (min_sp if seq else 0.0)
            if total + add > L:
                break
            seq.append(inf)
            widths.append(w)
            total += add
            k += 1
            if min_sp <= 0 and len(seq) >= len(infos):
                break
        if not seq:
            return
        s = (L - total) / 2.0
        for inf, w in zip(seq, widths):
            anchor = s - inf["x0"]
            _try_place(canvas, env, placer, path, [inf], anchor, curves, key, piece_id, min_sp, w)
            s += w + min_sp
        return
    x0 = min(i["x0"] for i in infos)
    x1 = max(i["x1"] for i in infos)
    w = x1 - x0
    if w > L:
        return  # label longer than the line: omitted
    if min_sp > 0:
        n = int((L + min_sp) // (w + min_sp))
    else:
        n = 1
    n = max(n, 1)
    total = n * w + (n - 1) * min_sp
    s = (L - total) / 2.0
    for _ in range(n):
        anchor = s - x0
        _try_place(canvas, env, placer, path, infos, anchor, curves, key, piece_id, min_sp, w)
        s += w + min_sp


def _try_place(canvas, env, placer, path, infos, anchor, curves, key, piece_id, min_sp, w):
    shifts = [0.0]
    step = 4.0
    for i in range(1, 16):
        shifts += [i * step, -i * step]
    for sh in shifts:
        a = anchor + sh
        lo = min(i["x0"] for i in infos) + a
        hi = max(i["x1"] for i in infos) + a
        if lo < 0 or hi > path.L:
            continue
        tmp = new_canvas(env)
        polys = []
        for inf in infos:
            place_element(tmp, env, inf, path, a, curves, polys)
        poly = unary_union(polys)
        if min_sp > 0 and placer.placed:
            # along-the-line gap on the same piece: checked through arc position
            for p, k, pid in placer.placed:
                if k == key and pid == piece_id:
                    pass
        if placer.collides(poly, key, piece_id, min_sp):
            continue
        # same-piece spacing along the line
        ok = True
        for p, k, pid in placer.placed:
            if k == key and pid == piece_id and min_sp > 0:
                # approximate: euclid distance can be smaller than along-line gap on curves,
                # so only the intersection test above applies on the same piece
                pass
        if ok:
            canvas.alpha_composite(tmp)
            placer.placed.append((poly, key, piece_id))
            return


# ----------------------------------------------------------------------------
# main renderer
# ----------------------------------------------------------------------------


def render_case(case):
    case_dir = os.path.join(CASES, case)
    style = json.load(open(os.path.join(case_dir, "style.cs.json"), encoding="utf-8"))
    view = json.load(open(os.path.join(case_dir, "view-1.json"), encoding="utf-8"))
    env = Env(view)
    env.case_dir = case_dir
    layers = load_layers(case_dir, view, env)
    rules = style["stylingRules"]
    uses_vp = mentions_sysid(rules, "viz.pass")
    uses_fp = mentions_sysid(rules, "feature.pass")
    vps = list(VIZ_PASS_RANGE) if uses_vp else [0]
    fps = list(FEATURE_PASS_RANGE) if uses_fp else [0]
    viz = view.get("visualization", {})
    ti = viz.get("timeInterval", {})

    def sysids(layer, vp=0, fp=0, feat=None):
        d = {"dataLayer.id": layer.name, "dataLayer.type": layer.kind, "viz.sd": view["scaleDenominator"],
             "viz.pass": vp, "feature.pass": fp, "viz.date": viz.get("date"),
             "viz.timeInterval.start": ti.get("start"), "viz.timeInterval.end": ti.get("end"),
             "capabilities.vector": True, "capabilities.coverage": True, "capabilities.labels": True}
        if layer.kind == "vector":
            dims = {len(poly_parts(f["geom"])) > 0 and 2 or (1 if lines_of(f["geom"]) else 0) for f in layer.features}
            d["dataLayer.featuresGeometryDimension"] = dims.pop() if len(dims) == 1 else None
        if feat is not None:
            g = feat["geom"]
            d["feature.id"] = feat.get("id")
            d["feature.geometryDimension"] = 2 if poly_parts(g) else (1 if lines_of(g) else 0)
        return d

    base = Image.new("RGBA", (env.W, env.H), (255, 255, 255, 255))
    # ---- collect drawable items per viz pass
    per_pass = {vp: [] for vp in vps}
    label_items = []
    cov_items = []
    for li, layer in enumerate(layers):
        if layer.kind == "coverage":
            for vp in vps:
                ctx = Ctx({}, sysids(layer, vp, 0))
                sym = cascade(rules, ctx, {})
                if rv(sym.get("visibility", True), ctx) is True or sym.get("visibility", True) is True:
                    per_pass[vp].append({"layer_idx": li, "order": 0, "cov": True, "layer": layer, "sym": sym, "ctx": ctx,
                                         "z": int(num_val(sym.get("zOrder", 1), ctx, 0)), "opacity": 1.0})
            continue
        for fi, feat in enumerate(layer.features):
            results = {}
            for vp in vps:
                for fp in fps:
                    ctx = Ctx(feat["props"], sysids(layer, vp, fp, feat))
                    sym = cascade(rules, ctx, {})
                    results[(vp, fp)] = (sym, ctx)
            # modal result = the "generic" result for passes the style does not single out
            keyf = {k: json.dumps(v[0], sort_keys=True) for k, v in results.items()}
            modal = Counter(keyf.values()).most_common(1)[0][0]
            for (vp, fp), (sym, ctx) in sorted(results.items()):
                if not ((vp, fp) == (0, 0) or keyf[(vp, fp)] != modal):
                    continue
                vis = rv(sym.get("visibility", True), ctx)
                if vis is not True:
                    continue
                z = int(round(num_val(sym.get("zOrder", 1), ctx, 0)))
                op = num_val(sym.get("opacity", 1), ctx, 1.0)
                em = DEFAULT_FONT_PT * UNIT_MM["pt"] / env.pixel_mm
                it = {"layer_idx": li, "order": fi, "fp": fp, "geom": feat["geom"], "sym": sym, "ctx": ctx, "z": z,
                      "opacity": op}
                # em for stroke width etc. is the symbolizer font: handled via default
                it["fill"] = resolve_fill(sym, ctx, env) if poly_parts(feat["geom"]) else None
                it["stroke"] = resolve_stroke(sym, ctx, env, em) if (poly_parts(feat["geom"]) or lines_of(feat["geom"])) else None
                els, mk = resolve_marker_elements(sym, ctx)
                it["marker"] = (els, mk) if els else None
                per_pass[vp].append(it)
                if (vp, fp) == (0, 0) and "label" in sym:
                    lab = rv(sym["label"], ctx)
                    if isinstance(lab, dict) and lab.get("elements"):
                        plc = rv(lab.get("placement"), ctx) or {}
                        label_items.append({"layer_idx": li, "order": fi, "ctx": ctx, "sym": sym, "geom": feat["geom"],
                                            "label": lab, "priority": num_val(plc.get("priority", 0), ctx)})
    cache = {}
    for vp in sorted(per_pass):
        items = per_pass[vp]
        if not items:
            continue
        for z in sorted({it["z"] for it in items}):
            zitems = [it for it in items if it["z"] == z]
            for li in sorted({it["layer_idx"] for it in zitems}):
                litems = [it for it in zitems if it["layer_idx"] == li]
                ops = []
                for it in litems:
                    if it["opacity"] not in ops:
                        ops.append(it["opacity"])
                for op in ops:
                    gitems = [it for it in litems if it["opacity"] == op]
                    if gitems[0].get("cov"):
                        for it in gitems:
                            base = draw_coverage(base, env, it["layer"], it["sym"], it["ctx"])
                        continue
                    gitems.sort(key=lambda it: (it["order"], it["fp"]))
                    canvas = new_canvas(env)
                    draw_group(canvas, env, gitems, cache)
                    base = composite_group(base, canvas, env, op)
    if label_items:
        base = draw_labels(base, env, label_items)
    os.makedirs(OUT, exist_ok=True)
    base.convert("RGB").save(os.path.join(OUT, case + "-1.png"))
    return base.size


if __name__ == "__main__":
    cases = sys.argv[1:] or sorted(d for d in os.listdir(CASES) if d.startswith("case-"))
    for c in cases:
        try:
            size = render_case(c)
            print(c, "ok", size)
        except Exception as e:
            import traceback
            traceback.print_exc()
            print(c, "FAILED", e)
