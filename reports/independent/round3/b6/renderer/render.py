"""Independent renderer for the CartoSym Part 1 closed test (round 3, run b6).

Written from the requirement text in ../spec only. See ../notes.md for choices.
Usage: python render.py [case-01 case-02 ...]   (default: all cases)
"""
import glob
import json
import math
import os
import sys
from collections import OrderedDict

import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageColor
from shapely import affinity
from shapely.geometry import (LineString, MultiLineString, MultiPoint, MultiPolygon,
                              Point, Polygon, GeometryCollection, box, shape)
from shapely.ops import linemerge, substring, unary_union

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
CASES = os.path.join(ROOT, 'cases')
OUT = os.path.join(ROOT, 'out')
SS = 4                      # supersampling factor for anti-aliasing
FONT_FILES = {False: 'C:/Windows/Fonts/arial.ttf', True: 'C:/Windows/Fonts/arialbd.ttf'}
K_FILL, K_CASING, K_STROKE, K_CENTER, K_MARKER = range(5)
CAP_MAP = {'butt': 'flat', 'round': 'round', 'square': 'square'}
DEFAULT_FONT_PT = 12.0      # Symbolizer font default size (req/vector/font-inheritance)
DEFAULT_FACE = 'Arial'      # not defined by the text; choice
PASS_RANGE = range(-16, 64)  # candidate pass values scanned for pass sets


class Ctx:
    """Units context of one view."""
    pixel_mm = 0.28
    sd = 1.0


CTX = Ctx()


# ----------------------------------------------------------------- units
def to_px(v, em=None):
    """uom-qualified value to pixels. A bare number is pixels."""
    if v is None:
        return 0.0
    if isinstance(v, bool):
        raise ValueError('boolean used as length')
    if isinstance(v, (int, float)):
        return float(v)
    if isinstance(v, dict):
        items = [(k, x) for k, x in v.items() if k != 'alter']
        if len(items) != 1:
            raise ValueError('unit value with %d members: %r' % (len(items), v))
        k, x = items[0]
        pm = CTX.pixel_mm
        if k == 'px':
            return float(x)
        if k == 'mm':
            return float(x) / pm
        if k == 'cm':
            return float(x) * 10.0 / pm
        if k == 'inch':
            return float(x) * 25.4 / pm
        if k == 'pt':
            return float(x) * (25.4 / 72.0) / pm
        if k == 'em':
            return float(x) * (em if em is not None else pt_px(DEFAULT_FONT_PT))
        if k == 'm':      # ground metres at the view scale
            return float(x) / (pm / 1000.0 * CTX.sd)
        if k == 'ft':
            return float(x) * 0.3048 / (pm / 1000.0 * CTX.sd)
        raise NotImplementedError('unit %s not implemented (pc is not used by these cases)' % k)
    raise ValueError('not a length: %r' % (v,))


def pt_px(pt):
    return pt * (25.4 / 72.0) / CTX.pixel_mm


# ----------------------------------------------------------------- colours
def parse_color(v, default=(0, 0, 0)):
    """Colour to (r,g,b) in 0..255. None (a NULL colour) is black (rc-parameter-values)."""
    if v is None:
        return (0.0, 0.0, 0.0)
    if isinstance(v, str):
        try:
            return tuple(float(c) for c in ImageColor.getrgb(v)[:3])
        except ValueError:
            raise ValueError('unknown colour name %r' % v)
    if isinstance(v, dict):
        return (float(v.get('r', 0)), float(v.get('g', 0)), float(v.get('b', 0)))
    if isinstance(v, (list, tuple)) and len(v) == 3:
        return tuple(float(c) for c in v)
    raise ValueError('bad colour %r' % (v,))


def num(v, default):
    """Parameter value to number: NULL is 0 (rc-parameter-values), absent is the default."""
    if v is None:
        return 0.0
    return float(v)


# ----------------------------------------------------------------- expressions
def tostr(v):
    if isinstance(v, bool):
        return 'true' if v else 'false'
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v)


def is_expr(v):
    return isinstance(v, dict) and ('op' in v or 'property' in v or 'sysId' in v)


def ev(e, ctx):
    """Evaluate an expression node (CQL2 null rules for logic, null propagates otherwise)."""
    if isinstance(e, list):
        return [ev(x, ctx) for x in e]
    if not isinstance(e, dict):
        return e
    if 'property' in e:
        return ctx['props'].get(e['property'])
    if 'sysId' in e:
        return ctx['sys'].get(e['sysId'])
    op = e['op']
    args = e.get('args', [])
    if op == '?:':
        c = ev(args[0], ctx)
        return ev(args[1], ctx) if c is True else ev(args[2], ctx)
    if op == 'and':
        a, b = ev(args[0], ctx), ev(args[1], ctx)
        if a is False or b is False:
            return False
        if a is None or b is None:
            return None
        return True
    if op == 'or':
        a, b = ev(args[0], ctx), ev(args[1], ctx)
        if a is True or b is True:
            return True
        if a is None or b is None:
            return None
        return False
    if op == 'not':
        a = ev(args[0], ctx)
        return None if a is None else (not a)
    if op == 'concatenate':
        vals = [ev(x, ctx) for x in args]
        if any(v is None for v in vals):
            return None
        return ''.join(tostr(v) for v in vals)
    if op == 'in':
        a, arr = ev(args[0], ctx), ev(args[1], ctx)
        if not arr:
            return False
        if a is not None and any(x == a for x in arr if x is not None):
            return True
        if a is None or any(x is None for x in arr):
            return None
        return False
    if op in ('+', '-', '*', '/'):
        a, b = ev(args[0], ctx), ev(args[1], ctx)
        if a is None or b is None:
            return None
        if op == '+':
            return a + b
        if op == '-':
            return a - b
        if op == '*':
            return a * b
        if b == 0:
            return None
        return a / b
    if op in ('=', '<>', '<', '>', '<=', '>='):
        a, b = ev(args[0], ctx), ev(args[1], ctx)
        if a is None or b is None:
            return None
        try:
            if op == '=':
                return a == b
            if op == '<>':
                return a != b
            if op == '<':
                return a < b
            if op == '>':
                return a > b
            if op == '<=':
                return a <= b
            return a >= b
        except TypeError:
            return None
    raise NotImplementedError('operator %s' % op)


def resolve(v, ctx):
    """Evaluate every expression inside a symbolizer value."""
    if isinstance(v, dict):
        if is_expr(v):
            return ev(v, ctx)
        return {k: resolve(x, ctx) for k, x in v.items() if k != 'alter'}
    if isinstance(v, list):
        return [resolve(x, ctx) for x in v]
    return v


# ----------------------------------------------------------------- cascade
def merge_obj(base, upd):
    """Cascade of one symbolizer over another (req/json/partial-update, req/core/nested)."""
    out = dict(base)
    for k, v in upd.items():
        if k == 'alter':
            continue
        if isinstance(v, dict) and v.get('alter') is True:
            b = out.get(k)
            if isinstance(b, (list, tuple)) and len(b) == 3:
                b = {'r': b[0], 'g': b[1], 'b': b[2]}
            if not isinstance(b, dict):
                b = {}
            out[k] = merge_obj(b, v)
        elif isinstance(v, dict):
            out[k] = merge_obj({}, v)
        else:
            out[k] = v
    return out


def apply_rules(rules, ctx, sym):
    for r in rules:
        sel = r.get('selector')
        if sel is not None and ev(sel, ctx) is not True:
            continue
        if r.get('symbolizer') is not None:
            sym = merge_obj(sym, r['symbolizer'])
        if r.get('nestedRules'):
            sym = apply_rules(r['nestedRules'], ctx, sym)
    return sym


# ----------------------------------------------------------------- interpretation
def parse_pos(p):
    if p is None:
        return (0.0, 0.0)
    if isinstance(p, list):
        return (to_px(p[0]), to_px(p[1]))
    return (to_px(p.get('x', 0)), to_px(p.get('y', 0)))


def parse_align(a):
    if a is None:
        return ('left', 'top')
    if isinstance(a, list):
        return (a[0], a[1])
    return (a.get('horizontal', 'left'), a.get('vertical', 'top'))


def parse_font(f, parent):
    """Font inheritance property by property (req/vector/font-inheritance)."""
    out = dict(parent)
    if f is None:
        return out
    if 'face' in f and f['face'] is not None:
        out['face'] = f['face']
    if 'size' in f and f['size'] is not None:
        out['size_px'] = to_px(f['size'], em=parent['size_px'])
    if 'bold' in f and f['bold'] is not None:
        out['bold'] = bool(f['bold'])
    if 'color' in f and f['color'] is not None:
        out['color'] = parse_color(f['color'])
    if 'opacity' in f and f['opacity'] is not None:
        out['opacity'] = float(f['opacity'])
    if 'outline' in f and f['outline'] is not None:
        o = f['outline']
        out['outline'] = {'size': to_px(o.get('size', 0)), 'color': parse_color(o.get('color', 'black')),
                          'opacity': float(o.get('opacity', 1)) if o.get('opacity') is not None else 1.0}
    return out


_font_cache = {}


def get_font(bold, size_px):
    key = (bold, round(size_px * SS))
    if key not in _font_cache:
        _font_cache[key] = ImageFont.truetype(FONT_FILES[bool(bold)], max(1, int(round(size_px * SS))))
    return _font_cache[key]


def default_font():
    return {'face': DEFAULT_FACE, 'size_px': pt_px(DEFAULT_FONT_PT), 'bold': False,
            'color': (0.0, 0.0, 0.0), 'opacity': 1.0, 'outline': None}


def interpret(rv, geom_dim):
    """Resolved symbolizer (plain values) to the drawing parameters, with the core defaults."""
    S = {}
    vis = rv.get('visibility', True) if 'visibility' in rv else True
    S['vis'] = bool(vis) if vis is not None else False
    op = rv.get('opacity', 1.0) if 'opacity' in rv else 1.0
    S['opacity'] = 0.0 if op is None else min(1.0, max(0.0, float(op)))
    z = rv.get('zOrder', 1) if 'zOrder' in rv else 1
    S['z'] = 0 if z is None else int(z)
    sym_font = parse_font(rv.get('font'), default_font())
    S['font'] = sym_font

    # fill
    if 'fill' not in rv:
        S['fill'] = {'color': (255.0, 255.0, 255.0), 'opacity': 1.0, 'randomDots': None, 'stipple': None}
    elif rv['fill'] is None:
        S['fill'] = None
    else:
        f = rv['fill']
        S['fill'] = {'color': parse_color(f.get('color', 'white') if 'color' in f else 'white'),
                     'opacity': float(f['opacity']) if f.get('opacity') is not None else 1.0,
                     'randomDots': f.get('randomDots'), 'stipple': f.get('stipple')}
        if 'color' in f and f['color'] is None:
            S['fill']['color'] = (0.0, 0.0, 0.0)

    # stroke
    def stroke_style(s, main_cap, default_width_px, default_color):
        if 'width' not in s:
            width = default_width_px
        else:
            width = to_px(s['width'], em=sym_font['size_px']) if s['width'] is not None else 0.0
        if 'color' not in s:
            col = parse_color(default_color)
        else:
            col = parse_color(s['color'])     # None -> black (NULL colour)
        return {'width': width, 'color': col,
                'opacity': float(s['opacity']) if s.get('opacity') is not None else 1.0,
                'cap': s.get('cap') or main_cap}

    if 'stroke' not in rv:
        S['stroke'] = {'width': 1.0, 'color': (0.0, 0.0, 0.0), 'opacity': 1.0, 'cap': 'round',
                       'casing': None, 'center': None, 'dash': None, 'dashOffset': 0.0}
    elif rv['stroke'] is None:
        S['stroke'] = None
    else:
        s = rv['stroke']
        cap = s.get('cap') or 'round'
        st = stroke_style(s, cap, 1.0, 'black')
        st['casing'] = None
        st['center'] = None
        if s.get('casing') is not None:
            c = stroke_style(s['casing'], cap, 0.0, 'black')
            st['casing'] = c if c['width'] > 0 else None
        if s.get('center') is not None:
            c = stroke_style(s['center'], cap, 0.0, 'black')
            st['center'] = c if c['width'] > 0 else None
        dp = s.get('dashPattern')
        st['dash'] = [to_px(d, em=sym_font['size_px']) for d in dp] if dp else None
        st['dashOffset'] = to_px(s.get('dashOffset'), em=sym_font['size_px']) if s.get('dashOffset') is not None else 0.0
        S['stroke'] = st

    # marker
    if 'marker' not in rv:
        S['marker'] = [{'type': 'Dot', 'size': 10.0, 'color': (255.0, 255.0, 255.0), 'opacity': 1.0,
                        'position': (0.0, 0.0)}]
    elif rv['marker'] is None:
        S['marker'] = None
    else:
        m = rv['marker']
        els = m.get('elements') if isinstance(m, dict) else None
        S['marker'] = [] if els is None else [parse_graphic(e, sym_font) for e in els]
        if isinstance(m, dict) and els is None and not m.get('elements'):
            S['marker'] = None

    S['label'] = rv.get('label')
    S['geom_dim'] = geom_dim
    return S


def parse_graphic(e, font):
    t = e.get('type')
    op = e.get('opacity')
    op = 1.0 if op is None else float(op)
    pos = parse_pos(e.get('position'))
    if t == 'Dot':
        size = to_px(e['size'], em=font['size_px']) if e.get('size') is not None else 10.0
        col = parse_color(e['color']) if e.get('color') is not None else (255.0, 255.0, 255.0)
        return {'type': 'Dot', 'size': size, 'color': col, 'opacity': op, 'position': pos}
    raise NotImplementedError('marker graphic type %s not implemented' % t)


# ----------------------------------------------------------------- geometry helpers
def polys_of(g):
    if g is None or g.is_empty:
        return []
    if isinstance(g, Polygon):
        return [g]
    if isinstance(g, (MultiPolygon, GeometryCollection)):
        out = []
        for p in g.geoms:
            out.extend(polys_of(p))
        return out
    return []


def lines_of(g):
    if g is None or g.is_empty:
        return []
    if isinstance(g, LineString):
        return [g]
    if isinstance(g, MultiLineString):
        return list(g.geoms)
    if isinstance(g, Polygon):
        out = [LineString(g.exterior.coords)]
        out += [LineString(r.coords) for r in g.interiors]
        return out
    if isinstance(g, (MultiPolygon, GeometryCollection)):
        out = []
        for p in g.geoms:
            out.extend(lines_of(p))
        return out
    return []


def marker_points(g):
    """Points where markers go: points, line vertices, polygon centroids (req/vector/marker)."""
    if g is None or g.is_empty:
        return []
    if isinstance(g, Point):
        return [(g.x, g.y)]
    if isinstance(g, MultiPoint):
        return [(p.x, p.y) for p in g.geoms]
    if isinstance(g, LineString):
        return [tuple(c[:2]) for c in g.coords]
    if isinstance(g, MultiLineString):
        out = []
        for l in g.geoms:
            out += [tuple(c[:2]) for c in l.coords]
        return out
    if isinstance(g, (Polygon, MultiPolygon)):
        c = g.centroid
        return [(c.x, c.y)]
    if isinstance(g, GeometryCollection):
        out = []
        for p in g.geoms:
            out += marker_points(p)
        return out
    return []


def dash_lines(line, pattern, offset):
    """Split a line into dashes (req/dashes/dash-pattern, dash-offset). Pattern restarts per line."""
    pat = [max(0.0, float(p)) for p in pattern]
    if len(pat) % 2 == 1:
        pat = pat * 2
    total = sum(pat)
    L = line.length
    if total <= 0 or L <= 0:
        return [line]
    t = offset % total
    i = 0
    while t >= pat[i]:
        t -= pat[i]
        i = (i + 1) % len(pat)
    rem = pat[i] - t
    pos = 0.0
    on = (i % 2 == 0)
    segs = []
    guard = 0
    while pos < L and guard < 10 ** 6:
        guard += 1
        seg = min(rem, L - pos)
        if on and seg > 0:
            segs.append((pos, pos + seg))
        pos += seg
        rem -= seg
        if rem <= 1e-9:
            i = (i + 1) % len(pat)
            rem = pat[i]
            on = (i % 2 == 0)
    out = []
    for a, b in segs:
        if b - a > 1e-6:
            out.append(substring(line, a, b))
    return out


def stroke_polys(lines, width, cap, dash=None, dash_offset=0.0, radius_add=0.0):
    r = width / 2.0 + radius_add
    if r <= 0:
        return []
    polys = []
    for l in lines:
        parts = [l]
        if dash:
            parts = dash_lines(l, dash, dash_offset)
        for p in parts:
            if p.is_empty:
                continue
            if isinstance(p, LineString) and len(p.coords) == 2 and p.coords[0] == p.coords[-1]:
                continue
            b = p.buffer(r, cap_style=CAP_MAP[cap], join_style='round', quad_segs=8)
            polys.extend(polys_of(b))
    return polys


# ----------------------------------------------------------------- rasterising
def coverage_alpha(polys, W, H, ss=SS):
    """Anti-aliased coverage of polygons on the W x H canvas. Returns (x0, y0, alpha array) or None."""
    if not polys:
        return None
    minx = min(p.bounds[0] for p in polys)
    miny = min(p.bounds[1] for p in polys)
    maxx = max(p.bounds[2] for p in polys)
    maxy = max(p.bounds[3] for p in polys)
    x0 = max(0, int(math.floor(minx)) - 1)
    y0 = max(0, int(math.floor(miny)) - 1)
    x1 = min(W, int(math.ceil(maxx)) + 2)
    y1 = min(H, int(math.ceil(maxy)) + 2)
    if x1 <= x0 or y1 <= y0:
        return None
    w, h = x1 - x0, y1 - y0
    img = Image.new('L', (w * ss, h * ss), 0)
    d = ImageDraw.Draw(img)
    for p in polys:
        ext = [((x - x0) * ss, (y - y0) * ss) for x, y in p.exterior.coords]
        if len(ext) >= 3:
            d.polygon(ext, fill=255)
        for r in p.interiors:
            hole = [((x - x0) * ss, (y - y0) * ss) for x, y in r.coords]
            if len(hole) >= 3:
                d.polygon(hole, fill=0)
    a = np.asarray(img, dtype=np.float32) / 255.0
    a = a.reshape(h, ss, w, ss).mean(axis=(1, 3))
    return x0, y0, a


def paint(canvas, polys, color, alpha):
    if alpha <= 0:
        return
    res = coverage_alpha(polys, canvas.shape[1], canvas.shape[0])
    if res is None:
        return
    x0, y0, a = res
    a = a * alpha
    h, w = a.shape
    reg = canvas[y0:y0 + h, x0:x0 + w]
    c = np.array(color, dtype=np.float32)
    reg[...] = reg * (1 - a[..., None]) + c * a[..., None]


def paint_mask(canvas, mask_full, color, alpha):
    """Composite a full-canvas boolean/float mask."""
    if alpha <= 0:
        return
    a = (mask_full.astype(np.float32) * alpha)[..., None]
    c = np.array(color, dtype=np.float32)
    canvas[...] = canvas * (1 - a) + c * a


def circle(x, y, r):
    return Point(x, y).buffer(r, quad_segs=16)


# ----------------------------------------------------------------- operations
def op_fill(canvas, polys, fill, sym_opacity):
    paint(canvas, polys, fill['color'], sym_opacity * fill['opacity'])


def op_random_dots(canvas, polys, density, color, alpha):
    """One-pixel dots at random, one per pixel with probability density (req/random-dot-fills).
    Dots come from a fixed 256 x 256 tile of random numbers repeated over the map (rec/same-dots)."""
    H, W = canvas.shape[:2]
    res = coverage_alpha(polys, W, H, ss=1)
    if res is None:
        return
    x0, y0, a = res
    inside = a >= 0.5
    rng = np.random.default_rng(20261207)
    tile = rng.random((256, 256))
    full = np.tile(tile, (H // 256 + 1, W // 256 + 1))[:H, :W]
    mask = np.zeros((H, W), dtype=bool)
    h, w = inside.shape
    mask[y0:y0 + h, x0:x0 + w] = inside & (full[y0:y0 + h, x0:x0 + w] < density)
    paint_mask(canvas, mask, color, alpha)


def op_stipple(canvas, polys, stipple, color, alpha):
    """32 x 32 bitmask repeated from the map origin (req/stipple-fills); rows top first, MSB left."""
    H, W = canvas.shape[:2]
    res = coverage_alpha(polys, W, H, ss=1)
    if res is None:
        return
    x0, y0, a = res
    inside = np.zeros((H, W), dtype=bool)
    h, w = a.shape
    inside[y0:y0 + h, x0:x0 + w] = a >= 0.5
    rows = np.array([int(v) for v in stipple], dtype=np.uint64)
    ys = np.arange(H) % 32
    xs = np.arange(W) % 32
    bits = (rows[ys][:, None] >> (np.uint64(31) - xs[None, :].astype(np.uint64))) & np.uint64(1)
    paint_mask(canvas, inside & (bits == 1), color, alpha)


def op_stroke(canvas, lines, st, sym_opacity, kind):
    if kind == 'casing':
        polys = stroke_polys(lines, st['width'], st['cap'], None, 0.0, radius_add=st['_cw'])
        paint(canvas, polys, st['color'], sym_opacity * st['opacity'])
    elif kind == 'stroke':
        polys = stroke_polys(lines, st['width'], st['cap'], st.get('dash'), st.get('dashOffset', 0.0))
        paint(canvas, polys, st['color'], sym_opacity * st['opacity'])
    else:  # center line
        polys = stroke_polys(lines, st['width'], st['cap'])
        paint(canvas, polys, st['color'], sym_opacity * st['opacity'])


def op_markers(canvas, pts, elements, sym_opacity):
    for (px, py) in pts:
        for e in elements:
            if e['type'] != 'Dot':
                continue
            x = px + e['position'][0]
            y = py + e['position'][1]
            polys = [circle(x, y, e['size'] / 2.0)] if e['size'] > 0 else []
            paint(canvas, polys, e['color'], sym_opacity * e['opacity'])


# ----------------------------------------------------------------- coverage
def colormap_lookup(vals, entries):
    """colorMap lookup with interpolation, breaks, and end clamping (req/coverage/color-map)."""
    xp = np.array([e[0] for e in entries], dtype=np.float64)
    cols = np.array([e[1] for e in entries], dtype=np.float64)
    out = np.zeros(vals.shape + (3,), dtype=np.float64)
    below = vals <= xp[0]
    above = vals >= xp[-1]
    out[below] = cols[0]
    out[above] = cols[-1]
    mid = ~(below | above)
    if mid.any():
        v = vals[mid]
        i = np.searchsorted(xp, v, side='right')
        lo = i - 1
        hi = i
        t = (v - xp[lo]) / (xp[hi] - xp[lo])
        out[mid] = cols[lo] * (1 - t)[:, None] + cols[hi] * t[:, None]
    return out


def op_coverage(canvas, grid, geo, colormap, sym_opacity):
    """Each cell is portrayed over its area (4x4 sub-samples per pixel, averaged)."""
    H, W = canvas.shape[:2]
    arr, xll, yll, cs, nodata = grid
    nrows, ncols = arr.shape
    x0, y1 = geo[0], geo[3]
    minx, miny, maxx, maxy = geo
    S = SS
    xs = minx + (np.arange(W * S) + 0.5) / (W * S) * (maxx - minx)
    ys = maxy - (np.arange(H * S) + 0.5) / (H * S) * (maxy - miny)
    cols = np.floor((xs - xll) / cs).astype(np.int64)
    rows = np.floor((yll + nrows * cs - ys) / cs).astype(np.int64)
    cv = (cols >= 0) & (cols < ncols)
    rv = (rows >= 0) & (rows < nrows)
    cc = np.clip(cols, 0, ncols - 1)
    rr = np.clip(rows, 0, nrows - 1)
    vals = arr[np.ix_(rr, cc)].astype(np.float64)
    valid = rv[:, None] & cv[None, :]
    valid &= ~(vals == nodata)
    valid &= np.isfinite(vals)
    vals = np.where(valid, vals, 0.0)
    rgb = colormap_lookup(vals, colormap)
    rgb = rgb.reshape(H, S, W, S, 3).mean(axis=(1, 3))
    alpha = valid.astype(np.float32).reshape(H, S, W, S).mean(axis=(1, 3))
    a = (alpha * sym_opacity)[..., None]
    canvas[...] = canvas * (1 - a) + rgb * a


# ----------------------------------------------------------------- text and labels
def text_patch(text, font, asc, desc, w, dxl, dyt, color, alpha, outline, angle_deg):
    """Render one text string (or glyph) with its box at (dxl, dyt) from the anchor, then rotate it
    about the anchor. Returns (patch at SS scale, anchor offset in patch px at SS scale)."""
    ow = outline['size'] if outline else 0.0
    R = int(math.ceil(math.hypot(w, asc + desc) + ow + 4))
    n = 2 * R * SS
    img = Image.new('RGBA', (n, n), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    x = (R + dxl) * SS
    y = (R + dyt) * SS
    fill = (int(round(color[0])), int(round(color[1])), int(round(color[2])), int(round(255 * alpha)))
    if outline and ow > 0:
        oc = outline['color']
        ocol = (int(round(oc[0])), int(round(oc[1])), int(round(oc[2])), int(round(255 * outline['opacity'])))
        d.text((x, y), text, font=font, fill=fill, anchor='la', stroke_width=int(round(ow * SS)),
               stroke_fill=ocol)
    else:
        d.text((x, y), text, font=font, fill=fill, anchor='la')
    if angle_deg:
        img = img.rotate(angle_deg, resample=Image.BICUBIC, center=(R * SS, R * SS))
    return img, R * SS


def paste_clip(overlay, patch, x, y):
    W, H = overlay.size
    pw, ph = patch.size
    sx0 = max(0, -x)
    sy0 = max(0, -y)
    sx1 = min(pw, W - x)
    sy1 = min(ph, H - y)
    if sx1 <= sx0 or sy1 <= sy0:
        return
    part = patch.crop((sx0, sy0, sx1, sy1))
    overlay.alpha_composite(part, dest=(x + sx0, y + sy0))


def dot_patch(r, color, alpha):
    n = int(math.ceil(2 * r + 4)) * 2
    img = Image.new('RGBA', (n * SS, n * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    c = n * SS / 2.0
    rr = r * SS
    d.ellipse((c - rr, c - rr, c + rr, c + rr), fill=(int(round(color[0])), int(round(color[1])),
                                                      int(round(color[2])), int(round(255 * alpha))))
    return img, n * SS / 2.0


def text_extent(e):
    return e['lo'], e['hi']


def measure_elements(label, sym_font):
    elems = []
    for e in label.get('elements') or []:
        t = e.get('type')
        pos = parse_pos(e.get('position'))
        if t == 'Dot':
            size = to_px(e['size'], em=sym_font['size_px']) if e.get('size') is not None else 10.0
            col = parse_color(e['color']) if e.get('color') is not None else (255.0, 255.0, 255.0)
            op = float(e['opacity']) if e.get('opacity') is not None else 1.0
            r = size / 2.0
            elems.append({'kind': 'dot', 'x': pos[0], 'y': pos[1], 'r': r, 'color': col, 'opacity': op,
                          'lo': pos[0] - r, 'hi': pos[0] + r, 'dxl': -r, 'dyt': -r})
        elif t == 'Text':
            if e.get('text') is None:
                continue
            font = parse_font(e.get('font'), sym_font)
            text = str(e['text'])
            ha, va = parse_align(e.get('alignment'))
            fo = get_font(font['bold'], font['size_px'])
            w = fo.getlength(text) / SS
            asc, desc = [m / SS for m in fo.getmetrics()]
            dxl = {'left': 0.0, 'center': -w / 2.0, 'right': -w}[ha]
            dyt = {'top': 0.0, 'middle': -(asc + desc) / 2.0, 'bottom': -(asc + desc)}[va]
            elems.append({'kind': 'text', 'x': pos[0], 'y': pos[1], 'text': text, 'font': font, 'fo': fo,
                          'w': w, 'asc': asc, 'desc': desc, 'dxl': dxl, 'dyt': dyt,
                          'color': font['color'], 'opacity': font['opacity'], 'outline': font['outline'],
                          'lo': pos[0] + dxl, 'hi': pos[0] + dxl + w})
    return elems


def extent_of(elems):
    lo = min(e['lo'] for e in elems)
    hi = max(e['hi'] for e in elems)
    return lo, hi


def P(line, s):
    s = min(max(s, 0.0), line.length)
    p = line.interpolate(s)
    return (p.x, p.y)


def theta_at(line, s):
    a = P(line, s - 0.5)
    b = P(line, s + 0.5)
    ux, uy = b[0] - a[0], b[1] - a[1]
    if ux == 0 and uy == 0:
        return 0.0
    return math.atan2(uy, ux)


def vec_v(th):
    # perpendicular, positive towards the bottom of the label (req/labels/line)
    return (-math.sin(th), math.cos(th))


def element_boxes_and_draws(elems, line, s_o, curves, ms_unused=0):
    """Return (list of draw specs, union box geometry) for one repetition of a label."""
    specs = []
    boxes = []
    if line is None:
        # point or polygon anchor: label coordinates are screen coordinates
        ax, ay = s_o  # anchor point
        for e in elems:
            if e['kind'] == 'dot':
                cx, cy = ax + e['x'], ay + e['y']
                specs.append(('dot', cx, cy, e))
                boxes.append(circle(cx, cy, e['r']))
            else:
                cx, cy = ax + e['x'], ay + e['y']
                specs.append(('text', cx, cy, 0.0, e))
                x0 = cx + e['dxl']
                y0 = cy + e['dyt']
                boxes.append(box(x0, y0, x0 + e['w'], y0 + e['asc'] + e['desc']))
        return specs, unary_union(boxes)
    for e in elems:
        s_e = s_o + e['x']
        if e['kind'] == 'dot':
            px, py = P(line, s_e)
            th = theta_at(line, s_e)
            vx, vy = vec_v(th)
            cx = px + e['y'] * vx
            cy = py + e['y'] * vy
            specs.append(('dot', cx, cy, e))
            boxes.append(circle(cx, cy, e['r']))
            continue
        if curves:
            # each glyph on the curve, centred on its advance
            text = e['text']
            base = s_o + e['x'] + e['dxl']
            prev = 0.0
            for i, ch in enumerate(text):
                adv_end = e['fo'].getlength(text[:i + 1]) / SS
                adv_start = e['fo'].getlength(text[:i]) / SS
                adv = adv_end - adv_start
                sc = base + adv_start + adv / 2.0
                px, py = P(line, sc)
                th = theta_at(line, sc)
                vx, vy = vec_v(th)
                cx = px + e['y'] * vx
                cy = py + e['y'] * vy
                specs.append(('glyph', cx, cy, th, e, ch, adv, sc))
            a = P(line, base)
            b = P(line, base + e['w'])
            boxes.append(LineString([a, b]).buffer(max(1.0, (e['asc'] + e['desc']) / 2.0), cap_style='flat'))
        else:
            px, py = P(line, s_e)
            th = theta_at(line, s_e)
            vx, vy = vec_v(th)
            cx = px + e['y'] * vx
            cy = py + e['y'] * vy
            specs.append(('text', cx, cy, th, e))
            ux, uy = math.cos(th), math.sin(th)
            corners = []
            for (a_, b_) in [(e['dxl'], e['dyt']), (e['dxl'] + e['w'], e['dyt']),
                             (e['dxl'] + e['w'], e['dyt'] + e['asc'] + e['desc']),
                             (e['dxl'], e['dyt'] + e['asc'] + e['desc'])]:
                corners.append((cx + a_ * ux + b_ * vx, cy + a_ * uy + b_ * vy))
            boxes.append(Polygon(corners))
    if not boxes:
        return specs, None
    return specs, unary_union(boxes)


def draw_specs(overlay, specs):
    for sp in specs:
        kind = sp[0]
        if kind == 'dot':
            _, cx, cy, e = sp
            patch, c = dot_patch(e['r'], e['color'], e['opacity'])
            paste_clip(overlay, patch, int(round(cx * SS - c)), int(round(cy * SS - c)))
        elif kind == 'text':
            _, cx, cy, th, e = sp
            patch, c = text_patch(e['text'], e['fo'], e['asc'], e['desc'], e['w'], e['dxl'], e['dyt'],
                                  e['color'], e['opacity'], e['outline'], -math.degrees(th))
            paste_clip(overlay, patch, int(round(cx * SS - c)), int(round(cy * SS - c)))
        else:  # glyph
            _, cx, cy, th, e, ch, adv, sc = sp
            patch, c = text_patch(ch, e['fo'], e['asc'], e['desc'], adv, -adv / 2.0, e['dyt'],
                                  e['color'], e['opacity'], e['outline'], -math.degrees(th))
            paste_clip(overlay, patch, int(round(cx * SS - c)), int(round(cy * SS - c)))


def place_labels(items, W, H):
    """items: dicts with layer, sig, label, geom (pixel space). Returns list of draw spec lists."""
    groups = OrderedDict()
    for it in items:
        key = (it['layer'], it['sig'])
        groups.setdefault(key, {'label': it['label'], 'sym_font': it['sym_font'], 'geoms': []})
        groups[key]['geoms'].append(it['geom'])
    placed_all = []
    canvas_box = box(0, 0, W, H)
    all_specs = []
    for key, grp in groups.items():
        label = grp['label']
        pl = label.get('placement') or {}
        ms = to_px(pl.get('minSpacing')) if pl.get('minSpacing') is not None else 0.0
        curves = bool(pl.get('curvesWithLine')) if pl.get('curvesWithLine') is not None else True
        alt = bool(pl.get('alternate')) if pl.get('alternate') is not None else False
        elems = measure_elements(label, grp['sym_font'])
        if not elems:
            continue
        line_parts = []
        points = []
        for g in grp['geoms']:
            if isinstance(g, (LineString, MultiLineString)):
                line_parts += list(g.geoms) if isinstance(g, MultiLineString) else [g]
            elif isinstance(g, Point):
                points.append((g.x, g.y))
            elif isinstance(g, (Polygon, MultiPolygon)):
                c = g.centroid
                points.append((c.x, c.y))
        reps = []   # (line or None, s_o or anchor, elems subset)
        if line_parts:
            merged = linemerge(MultiLineString(line_parts)) if len(line_parts) > 1 else line_parts[0]
            parts = list(merged.geoms) if isinstance(merged, MultiLineString) else [merged]
            for part in parts:
                if part.length <= 0:
                    continue
                # reads left to right: reverse lines that run right to left overall
                if part.coords[-1][0] < part.coords[0][0]:
                    part = LineString(list(part.coords)[::-1])
                reps += layout_line(part, elems, ms, alt)
        group_boxes = []
        for (line, s_o, sub) in reps:
            specs, bx = element_boxes_and_draws(sub, line, s_o, curves)
            if bx is None or bx.is_empty:
                continue
            if not bx.intersects(canvas_box):
                continue
            if any(bx.intersects(p) for p in placed_all):
                continue
            if any(bx.distance(g) < ms - 1.0 for g in group_boxes):
                continue
            placed_all.append(bx)
            group_boxes.append(bx)
            all_specs.append(specs)
        for (px, py) in points:
            specs, bx = element_boxes_and_draws(elems, None, (px, py), curves)
            if bx is None or any(bx.intersects(p) for p in placed_all):
                continue
            placed_all.append(bx)
            all_specs.append(specs)
    return all_specs


def layout_line(line, elems, ms, alt):
    Ll = line.length
    reps = []
    if not alt:
        lo, hi = extent_of(elems)
        L = hi - lo
        if Ll < L:
            return []
        n = int(math.floor((Ll + ms) / (L + ms))) if (L + ms) > 0 else 1
        n = max(1, n)
        total = n * L + (n - 1) * ms
        start = (Ll - total) / 2.0
        for k in range(n):
            s_start = start + k * (L + ms)
            reps.append((line, s_start - lo, elems))
        return reps
    # alternate: one element per repetition, in order, starting again after the last one
    k = len(elems)
    seq = []
    total = 0.0
    j = 0
    while j < 100000:
        e = elems[j % k]
        Le = e['hi'] - e['lo']
        add = Le if not seq else Le + ms
        if total + add > Ll:
            break
        total += add
        seq.append(j % k)
        j += 1
    if not seq:
        return []
    s = (Ll - total) / 2.0
    for idx in seq:
        e = elems[idx]
        Le = e['hi'] - e['lo']
        reps.append((line, s - e['lo'], [e]))
        s += Le + ms
    return reps


# ----------------------------------------------------------------- case rendering
def load_view(case_dir):
    v = json.load(open(os.path.join(case_dir, 'view-1.json'), encoding='utf-8'))
    return v


def load_layers(case_dir, view, W, H):
    x0, y0, x1, y1 = view['bbox']
    sx = W / (x1 - x0)
    sy = H / (y1 - y0)
    aff = [sx, 0, 0, -sy, -x0 * sx, y1 * sy]
    layers = []
    for lid in view['layers']:
        gj = os.path.join(case_dir, lid + '.geojson')
        if os.path.exists(gj):
            d = json.load(open(gj, encoding='utf-8'))
            feats = []
            for f in d['features']:
                g = shape(f['geometry'])
                feats.append({'props': f.get('properties') or {},
                              'geom': affinity.affine_transform(g, aff)})
            layers.append({'id': lid, 'type': 'vector', 'features': feats})
            continue
        ascs = sorted(glob.glob(os.path.join(case_dir, lid + '.*.asc')))
        if ascs:
            path = ascs[0]
            band = os.path.basename(path)[len(lid) + 1:-4]
            with open(path, encoding='ascii') as fh:
                hdr = {}
                for _ in range(6):
                    k, v = fh.readline().split()
                    hdr[k.lower()] = float(v)
            arr = np.loadtxt(path, skiprows=6, dtype=np.float64)
            grid = (arr, hdr['xllcorner'], hdr['yllcorner'], hdr['cellsize'], hdr['nodata_value'])
            layers.append({'id': lid, 'type': 'coverage', 'band': band, 'grid': grid})
            continue
        raise FileNotFoundError('no data for layer ' + lid)
    return layers, aff


def pass_candidates(rules, layers, key, base_sys_fn):
    """Pass values p (0 always included) for which some selector mentioning `key` is true for some
    feature or coverage, with `key` set to p. These are the passes the style asks for."""
    sels = []

    def collect(rs):
        for r in rs:
            sel = r.get('selector')
            if sel is not None and ('"%s"' % key) in json.dumps(sel):
                sels.append(sel)
            if r.get('nestedRules'):
                collect(r['nestedRules'])

    collect(rules)
    found = {0}
    if not sels:
        return sorted(found)
    for layer in layers:
        feats = layer['features'] if layer['type'] == 'vector' else [None]
        for feat in feats:
            props = feat['props'] if feat else {}
            for sel in sels:
                for p in PASS_RANGE:
                    sys = dict(base_sys_fn(layer))
                    sys[key] = p
                    if ev(sel, {'props': props, 'sys': sys}) is True:
                        found.add(p)
    return sorted(found)


def render_case(case_dir, out_path):
    view = load_view(case_dir)
    W, H = int(view['width']), int(view['height'])
    CTX.pixel_mm = float(view.get('pixelSize_mm', 0.28))
    CTX.sd = float(view['scaleDenominator'])
    x0, y0, x1, y1 = view['bbox']
    ratio_bbox = (x1 - x0) / (y1 - y0)
    ratio_px = W / H
    notes = []
    if abs(ratio_bbox - ratio_px) > 1e-6:
        notes.append('bbox aspect %.4f differs from pixel aspect %.4f' % (ratio_bbox, ratio_px))
    style = json.load(open(os.path.join(case_dir, 'style.cs.json'), encoding='utf-8'))
    rules = style.get('stylingRules', [])
    layers, aff = load_layers(case_dir, view, W, H)
    vis_date = view.get('visualization', {}).get('date')

    def base_sys(layer):
        s = {'dataLayer.id': layer['id'],
             'dataLayer.type': layer['type'] if layer['type'] == 'coverage' else 'vector',
             'viz.sd': CTX.sd, 'viz.date': vis_date}
        return s

    # pass sets (core: viz.pass, vector: feature.pass)
    def ctx_for(layer, feat, p, fp):
        sys = base_sys(layer)
        sys['viz.pass'] = p
        sys['feature.pass'] = fp
        sys['feature.geometryDimension'] = None
        props = feat['props'] if feat else {}
        if feat is not None:
            g = feat['geom']
            sys['feature.geometryDimension'] = 0 if isinstance(g, (Point, MultiPoint)) else (
                1 if isinstance(g, (LineString, MultiLineString)) else 2)
        return {'props': props, 'sys': sys}

    vpasses = pass_candidates(rules, layers, 'viz.pass', base_sys)
    fpasses = pass_candidates(rules, layers, 'feature.pass', base_sys)

    canvas = np.full((H, W, 3), 255.0, dtype=np.float32)
    ops = []
    label_items = []
    seen_labels = set()
    for p in vpasses:
        for li, layer in enumerate(layers):
            if layer['type'] == 'coverage':
                ctx = ctx_for(layer, None, p, 0)
                raw = apply_rules(rules, ctx, {})
                rv = resolve(raw, ctx)
                S = interpret(rv, None)
                if not S['vis']:
                    continue
                sc_expr = raw.get('singleChannel')
                if not (isinstance(sc_expr, dict) and 'property' in sc_expr and sc_expr['property'] == layer['band']):
                    notes.append('coverage singleChannel not a band reference in layer %s' % layer['id'])
                    continue
                cmap = rv.get('colorMap')
                if not cmap:
                    continue
                entries = sorted([(float(v), parse_color(c)) for v, c, *_ in cmap], key=lambda e: e[0])
                op_opac = S['opacity']
                ops.append((p, S['z'], K_FILL, 0, li, 0,
                            (lambda L=layer, E=entries, O=op_opac: op_coverage(
                                canvas, L['grid'], (x0, y0, x1, y1), E, O))))
                continue
            for fp in fpasses:
                for fi, feat in enumerate(layer['features']):
                    ctx = ctx_for(layer, feat, p, fp)
                    raw = apply_rules(rules, ctx, {})
                    rv = resolve(raw, ctx)
                    S = interpret(rv, feat['geom'])
                    if not S['vis']:
                        continue
                    g = feat['geom']
                    z = S['z']
                    op = S['opacity']
                    polys = polys_of(g)
                    lines = lines_of(g)
                    pts = marker_points(g)
                    if S['fill'] is not None and polys:
                        f = S['fill']
                        if f.get('randomDots') is not None and f['randomDots'] is not None:
                            dens = float(f['randomDots'].get('density', 0) or 0)
                            ops.append((p, z, K_FILL, fp, li, fi,
                                        (lambda P_=polys, d=dens, c=f['color'], a=op * f['opacity']:
                                         op_random_dots(canvas, P_, d, c, a))))
                        elif f.get('stipple') is not None:
                            ops.append((p, z, K_FILL, fp, li, fi,
                                        (lambda P_=polys, s=f['stipple'], c=f['color'], a=op * f['opacity']:
                                         op_stipple(canvas, P_, s, c, a))))
                        else:
                            ops.append((p, z, K_FILL, fp, li, fi,
                                        (lambda P_=polys, f_=f, o=op: op_fill(canvas, P_, f_, o))))
                    st = S['stroke']
                    if st is not None and lines:
                        if st['casing'] is not None:
                            cs = dict(st)
                            cs = {'width': st['width'], 'cap': st['casing']['cap'], 'color': st['casing']['color'],
                                  'opacity': st['casing']['opacity'], '_cw': st['casing']['width'] / 2.0}
                            ops.append((p, z, K_CASING, fp, li, fi,
                                        (lambda L_=lines, c_=cs, o=op: op_stroke(canvas, L_, c_, o, 'casing'))))
                        ops.append((p, z, K_STROKE, fp, li, fi,
                                    (lambda L_=lines, s_=st, o=op: op_stroke(canvas, L_, s_, o, 'stroke'))))
                        if st['center'] is not None:
                            cc = {'width': st['center']['width'], 'cap': st['cap'], 'color': st['center']['color'],
                                  'opacity': st['center']['opacity']}
                            ops.append((p, z, K_CENTER, fp, li, fi,
                                        (lambda L_=lines, c_=cc, o=op: op_stroke(canvas, L_, c_, o, 'center'))))
                    if S['marker'] is not None and pts:
                        ops.append((p, z, K_MARKER, fp, li, fi,
                                    (lambda P_=pts, els=S['marker'], o=op: op_markers(canvas, P_, els, o))))
                    lab = S['label']
                    if lab is not None and lab.get('elements'):
                        sig = json.dumps([li, lab], sort_keys=True, default=str)
                        if (li, fi) not in seen_labels:   # once per feature, not per pass
                            seen_labels.add((li, fi))
                            label_items.append({'layer': li, 'sig': sig, 'label': lab, 'sym_font': S['font'],
                                                'geom': g, 'opacity': op})

    ops.sort(key=lambda t: (t[0], t[1], t[2], t[3], t[4], t[5]))
    for t in ops:
        t[6]()

    # labels: a separate pass on top of all vector features and coverages
    overlay = None
    if label_items:
        all_specs = place_labels(label_items, W, H)
        overlay = Image.new('RGBA', (W * SS, H * SS), (0, 0, 0, 0))
        for specs in all_specs:
            draw_specs(overlay, specs)
        notes.append('labels placed: %d of %d candidate label features' % (len(all_specs), len(label_items)))

    out8 = np.clip(np.rint(canvas), 0, 255).astype(np.uint8)
    img = Image.fromarray(out8, 'RGB').convert('RGBA')
    if overlay is not None:
        small = overlay.resize((W, H), Image.BOX)
        img = Image.alpha_composite(img, small)
    img.convert('RGB').save(out_path)
    return {'size': (W, H), 'passes_viz': vpasses, 'passes_feature': fpasses, 'ops': len(ops),
            'label_items': len(label_items), 'notes': notes}


def main(argv):
    os.makedirs(OUT, exist_ok=True)
    names = argv or sorted(os.path.basename(p) for p in glob.glob(os.path.join(CASES, 'case-*')))
    for name in names:
        d = os.path.join(CASES, name)
        out = os.path.join(OUT, '%s-1.png' % name)
        info = render_case(d, out)
        print(name, info)


if __name__ == '__main__':
    main(sys.argv[1:])
