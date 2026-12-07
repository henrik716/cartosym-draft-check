"""Renderer for CartoSym-JSON styles, written from the text of the draft OGC CartoSym 2.0 Part 1.

Usage: python render.py <cases dir> <out dir> [case ...]
"""
import datetime
import glob
import json
import math
import os
import sys

import numpy as np
import shapely
from shapely.geometry import shape, LineString, Point, Polygon, box, MultiLineString
from shapely.ops import substring, linemerge, unary_union
from shapely import affinity

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from expr import Ctx, evaluate, references, to_string  # noqa: E402
from style import (load_style, cascade, val, color, Units, MISSING, DEFAULT_MARKER, DEFAULT_FILL,  # noqa: E402
                   DEFAULT_STROKE, DEFAULT_FONT_SIZE_PT, parse_color_255)
from raster import rasterize, Surface  # noqa: E402
import text as T  # noqa: E402

VIZ_PASS_RANGE = range(-16, 65)
FEATURE_PASS_RANGE = range(-16, 17)
CAPS = {'butt': 'flat', 'round': 'round', 'square': 'square'}
SUPPORTED = {'vector', 'coverage', 'labels', 'fontoutlines', 'randomdots', 'stipples', 'dashes', 'casing',
             'parametervalues', 'functions', 'math', 'textmanipulation', 'arithmetic', 'conditional'}
STAGES = ('fill', 'casing', 'stroke', 'center', 'marker')
MAX_BEND = math.radians(45)  # sharpest turn between two neighbouring glyphs of a curved label


# ----------------------------------------------------------------------------- data

class VectorLayer:
    kind = 'vector'

    def __init__(self, name, path, tf):
        self.name = name
        with open(path, encoding='utf-8') as f:
            fc = json.load(f)
        self.features = []
        dims = set()
        for i, ft in enumerate(fc['features']):
            g = shape(ft['geometry']) if ft.get('geometry') else None
            if g is None or g.is_empty:
                continue
            gp = affinity.affine_transform(g, tf)
            dim = {'Point': 0, 'MultiPoint': 0, 'LineString': 1, 'MultiLineString': 1,
                   'Polygon': 2, 'MultiPolygon': 2}.get(g.geom_type)
            dims.add(dim)
            fid = ft.get('id', i)
            self.features.append({'props': ft.get('properties') or {}, 'geom': gp, 'dim': dim, 'id': fid,
                                  'centroid': gp.centroid if dim == 2 else None})
        self.geom_dim = dims.pop() if len(dims) == 1 else None


class CoverageLayer:
    kind = 'coverage'

    def __init__(self, name, files, view):
        self.name = name
        self.bands = {}
        W, H = view['width'], view['height']
        minx, miny, maxx, maxy = view['bbox']
        # pixel centres in map coordinates
        xs = minx + (np.arange(W) + 0.5) * (maxx - minx) / W
        ys = maxy - (np.arange(H) + 0.5) * (maxy - miny) / H
        self.valid = None
        for band, path in files:
            hdr = {}
            with open(path) as f:
                for _ in range(6):
                    k, v = f.readline().split()
                    hdr[k.lower()] = float(v)
            a = np.loadtxt(path, skiprows=6, dtype=np.float64)
            nc, nr, cs = int(hdr['ncols']), int(hdr['nrows']), hdr['cellsize']
            xll = hdr.get('xllcorner', hdr.get('xllcenter', 0) - cs / 2)
            yll = hdr.get('yllcorner', hdr.get('yllcenter', 0) - cs / 2)
            ytop = yll + nr * cs
            ci = np.floor((xs - xll) / cs).astype(int)
            ri = np.floor((ytop - ys) / cs).astype(int)
            inside = (ci[None, :] >= 0) & (ci[None, :] < nc) & (ri[:, None] >= 0) & (ri[:, None] < nr)
            samp = a[np.clip(ri, 0, nr - 1)[:, None], np.clip(ci, 0, nc - 1)[None, :]]
            nd = hdr.get('nodata_value')
            ok = inside & (samp != nd) if nd is not None else inside
            self.valid = ok if self.valid is None else (self.valid & ok)
            self.bands[band] = samp


def load_layers(case_dir, view, tf):
    layers = []
    for name in view['layers']:
        gj = os.path.join(case_dir, name + '.geojson')
        if os.path.exists(gj):
            layers.append(VectorLayer(name, gj, tf))
            continue
        ascs = sorted(glob.glob(os.path.join(case_dir, name + '.*.asc')))
        if ascs:
            files = [(os.path.basename(p)[len(name) + 1:-4], p) for p in ascs]
            layers.append(CoverageLayer(name, files, view))
            continue
        print('  layer not found:', name)
    return layers


# ----------------------------------------------------------------------------- helpers

def bool_val(v, ctx, default):
    if v is MISSING:
        return default
    v = val(v, ctx)
    return v is True


def num_val(v, ctx, default):
    if v is MISSING:
        return default
    v = val(v, ctx)
    if v is None:
        return 0
    return v


def stroke_geoms(f):
    """Lines along which a stroke is drawn: line strings, and the rings of polygons."""
    g = f['geom']
    out = []

    def rec(g):
        t = g.geom_type
        if t == 'LineString':
            out.append(g)
        elif t == 'Polygon':
            out.append(LineString(g.exterior.coords))
            for r in g.interiors:
                out.append(LineString(r.coords))
        elif hasattr(g, 'geoms'):
            for x in g.geoms:
                rec(x)
    rec(g)
    return out


def is_closed(ls):
    c = ls.coords
    return len(c) > 2 and c[0] == c[-1]


def buffer_line(ls, width, cap):
    if width <= 0:
        return None
    if is_closed(ls):
        from shapely.geometry import LinearRing
        return LinearRing(ls.coords).buffer(width / 2, join_style='round', quad_segs=8)
    return ls.buffer(width / 2, cap_style=CAPS.get(cap, 'round'), join_style='round', quad_segs=8)


def dashed_pieces(ls, pattern, offset):
    total = sum(pattern)
    if total <= 0:
        return [ls]
    L = ls.length
    pieces = []
    pos = -(offset % total)
    i = 0
    while pos < L:
        seg = pattern[i % len(pattern)]
        if i % 2 == 0:
            a, b = max(pos, 0), min(pos + seg, L)
            if b > a:
                pieces.append(substring(ls, a, b))
        pos += seg
        i += 1
    return pieces


class View:
    def __init__(self, case_dir, view):
        self.case_dir = case_dir
        self.W, self.H = view['width'], view['height']
        minx, miny, maxx, maxy = view['bbox']
        self.rx = (maxx - minx) / self.W
        self.ry = (maxy - miny) / self.H
        self.tf = [1 / self.rx, 0, 0, -1 / self.ry, -minx / self.rx, maxy / self.ry]
        self.units = Units(view.get('pixelSize_mm', 0.28), self.rx)
        self.clip = box(-60, -60, self.W + 60, self.H + 60)
        self.frame = box(0, 0, self.W, self.H)


# ----------------------------------------------------------------------------- symbolizer resolution

def resolve_fill(sym, ctx):
    f = sym.get('fill', MISSING)
    if f is MISSING:
        f = DEFAULT_FILL
    f = val(f, ctx)
    if f is None:
        return None
    return f


def resolve_stroke(sym, ctx):
    s = sym.get('stroke', MISSING)
    if s is MISSING:
        s = DEFAULT_STROKE
    s = val(s, ctx)
    return s


def styling_width(st, ctx, units):
    w = st.get('width', MISSING)
    if w is MISSING:
        return None
    return units.px(w, ctx)


# ----------------------------------------------------------------------------- drawing

def draw_fill(surf, view, f, fill, ctx):
    g = f['geom']
    if f['dim'] != 2 or fill is None:
        return
    gc = g.intersection(view.clip) if not view.clip.contains(g) else g
    r = rasterize(gc, view.W, view.H)
    if r is None:
        return
    cov, x0, y0 = r
    rgb = color(fill.get('color', 'white'), ctx)
    op = num_val(fill.get('opacity', MISSING), ctx, 1)
    rd = val(fill.get('randomDots', None), ctx)
    st = val(fill.get('stipple', None), ctx)
    h, w = cov.shape
    if rd is not None:
        density = num_val(rd.get('density', MISSING), ctx, 0)
        dots = random_dot_tile(density)
        cov = cov * tile_window(dots, x0, y0, w, h)
    elif st is not None:
        bits = stipple_tile([val(x, ctx) or 0 for x in st])
        cov = cov * tile_window(bits, x0, y0, w, h)
    elif fill.get('hatch') is not None:
        print('  hatch fills not implemented; drawing the plain fill')
    surf.paint(cov, x0, y0, rgb, op)


_dot_tiles = {}


def random_dot_tile(density):
    """A 256 x 256 tile of one-pixel dots, fixed seed, each pixel set with probability `density`."""
    if density not in _dot_tiles:
        rng = np.random.default_rng(20261114)
        _dot_tiles[density] = (rng.random((256, 256)) < density).astype(np.float32)
    return _dot_tiles[density]


def stipple_tile(rows):
    m = np.zeros((32, 32), dtype=np.float32)
    for r, v in enumerate(rows[:32]):
        v = int(v) & 0xFFFFFFFF
        for c in range(32):
            if v & (1 << (31 - c)):
                m[r, c] = 1
    return m


def tile_window(tile, x0, y0, w, h):
    th, tw = tile.shape
    ys = (np.arange(y0, y0 + h) % th)
    xs = (np.arange(x0, x0 + w) % tw)
    return tile[ys[:, None], xs[None, :]]


def draw_stroke_stage(surf, view, f, stroke, ctx, stage):
    if stroke is None or f['dim'] == 0:
        return
    units = view.units
    main_w = styling_width(stroke, ctx, units)
    if main_w is None:
        main_w = 1.0
    main_cap = val(stroke.get('cap', 'round'), ctx) or 'round'
    lines = stroke_geoms(f)
    lines = [ls for ls in lines if ls.intersects(view.clip.buffer(max(main_w, 10)))]
    if not lines:
        return
    if stage == 'casing':
        cs = val(stroke.get('casing', None), ctx)
        if not cs:
            return
        cw = styling_width(cs, ctx, units) or 0
        if cw <= 0 or main_w <= 0:
            pass
        if cw <= 0:
            return
        cap = val(cs.get('cap', MISSING), ctx) if 'cap' in cs else main_cap
        total = max(main_w, 0) + 2 * cw
        geoms = [buffer_line(ls, total, cap) for ls in lines]
        rgb = color(cs.get('color', 'black'), ctx)
        op = num_val(cs.get('opacity', MISSING), ctx, 1)
    elif stage == 'stroke':
        if main_w <= 0:
            return
        dp = stroke.get('dashPattern', None)
        geoms = []
        if dp:
            pattern = [units.px(x, ctx) for x in val(dp, ctx)]
            offset = units.px(stroke.get('dashOffset', 0), ctx)
            for ls in lines:
                for piece in dashed_pieces(ls, pattern, offset):
                    if piece.length > 0:
                        geoms.append(piece.buffer(main_w / 2, cap_style=CAPS.get(main_cap, 'round'),
                                                  join_style='round', quad_segs=8))
        else:
            geoms = [buffer_line(ls, main_w, main_cap) for ls in lines]
        rgb = color(stroke.get('color', 'black'), ctx)
        op = num_val(stroke.get('opacity', MISSING), ctx, 1)
    elif stage == 'center':
        cs = val(stroke.get('center', None), ctx)
        if not cs:
            return
        cw = styling_width(cs, ctx, units) or 0
        if cw <= 0:
            return
        cap = val(cs.get('cap'), ctx) if 'cap' in cs else main_cap
        geoms = [buffer_line(ls, cw, cap) for ls in lines]
        rgb = color(cs.get('color', 'black'), ctx)
        op = num_val(cs.get('opacity', MISSING), ctx, 1)
    else:
        return
    geoms = [g for g in geoms if g is not None and not g.is_empty]
    if not geoms:
        return
    g = unary_union(geoms) if len(geoms) > 1 else geoms[0]
    r = rasterize(g, view.W, view.H)
    if r is not None:
        surf.paint(r[0], r[1], r[2], rgb, op)


def marker_points(f):
    g = f['geom']
    if f['dim'] == 0:
        return [(p.x, p.y) for p in (g.geoms if hasattr(g, 'geoms') else [g])]
    if f['dim'] == 1:
        pts = []
        for ls in (g.geoms if hasattr(g, 'geoms') else [g]):
            pts.extend(ls.coords)
        return pts
    c = f['centroid']
    return [(c.x, c.y)]


def resolve_font(*levels, ctx, units):
    """Font inheritance (/req/vector/font-inheritance): first level is the most specific."""
    props = {}
    em = DEFAULT_FONT_SIZE_PT * 25.4 / 72 / units.pixel_mm
    # resolve from the most general to the most specific, so that em refers to the inherited size
    size = em
    for lv in reversed(levels):
        lv = val(lv, ctx) if lv is not None else None
        if not isinstance(lv, dict):
            continue
        for k, v in lv.items():
            if k == 'alter':
                continue
            if k == 'size':
                size = units.px(v, ctx, em=size)
            elif k == 'outline':
                o = val(v, ctx)
                if isinstance(o, dict) and isinstance(props.get('outline'), dict) and o.get('alter'):
                    merged = dict(props['outline'])
                    merged.update({kk: vv for kk, vv in o.items() if kk != 'alter'})
                    props['outline'] = merged
                else:
                    props['outline'] = o
            else:
                props[k] = v
    props['size'] = size
    return props


def element_desc(el, mg_font, sym_font, ctx, units):
    """Resolve a Graphic element into a plain description used for drawing / placement."""
    el = val(el, ctx)
    if el is None:
        return None
    typ = el.get('type', 'Dot')
    pos = val(el.get('position', None), ctx)
    px = py = 0.0
    if isinstance(pos, list):
        px, py = units.px(pos[0], ctx), units.px(pos[1], ctx)
    elif isinstance(pos, dict):
        px, py = units.px(pos.get('x', 0), ctx), units.px(pos.get('y', 0), ctx)
    op = num_val(el.get('opacity', MISSING), ctx, 1)
    d = {'type': typ, 'x': px, 'y': py, 'opacity': op}
    if typ == 'Dot':
        st = val(el.get('stroke', None), ctx) or {}
        size = el.get('size', st.get('width', MISSING) if isinstance(st, dict) else MISSING)
        d['size'] = units.px(size, ctx) if size is not MISSING else 10.0
        c = el.get('color', st.get('color', MISSING) if isinstance(st, dict) else MISSING)
        d['color'] = color(c, ctx) if c is not MISSING else (1.0, 1.0, 1.0)
    elif typ == 'Text':
        s = to_string(val(el.get('text', ''), ctx))
        d['text'] = s or ''
        fp = resolve_font(el.get('font'), mg_font, sym_font, ctx=ctx, units=units)
        d['font'] = T.Font(val(fp.get('face', None), ctx), fp['size'],
                           bool_val(fp.get('bold', MISSING), ctx, False),
                           bool_val(fp.get('italic', MISSING), ctx, False))
        d['color'] = color(fp['color'], ctx) if 'color' in fp else (0.0, 0.0, 0.0)
        d['fopacity'] = num_val(fp.get('opacity', MISSING), ctx, 1)
        o = fp.get('outline')
        if isinstance(o, dict):
            d['outline'] = (num_val(o.get('size', MISSING), ctx, 1),
                            color(o['color'], ctx) if 'color' in o else (1.0, 1.0, 1.0),
                            num_val(o.get('opacity', MISSING), ctx, 1))
        else:
            d['outline'] = None
        al = val(el.get('alignment', None), ctx)
        h, v = 'left', 'top'
        if isinstance(al, list):
            h, v = val(al[0], ctx), val(al[1], ctx)
        elif isinstance(al, dict):
            h = val(al.get('horizontal', 'left'), ctx)
            v = val(al.get('vertical', 'top'), ctx)
        d['h'], d['v'] = h, v
    elif typ == 'Image':
        d['image'] = val(el.get('image'), ctx)
        d['raw'] = el
    return d


def text_box(d):
    """Horizontal extent [x0, x0+adv] of a Text relative to its position, and baseline offset."""
    f = d['font']
    adv = f.advance(d['text'])
    x0 = {'left': 0, 'center': -adv / 2, 'right': -adv}.get(d['h'], 0)
    base = {'top': f.ascent, 'middle': (f.ascent - f.descent) / 2, 'bottom': -f.descent}.get(d['v'], f.ascent)
    return x0, adv, base


def draw_text_straight(surf, d, origin, angle, phase):
    """Draw text with its baseline-left at origin along direction angle."""
    f = d['font']
    s = d['text']
    ca, sa = math.cos(angle), math.sin(angle)
    ol = d['outline']
    for i, ch in enumerate(s):
        if ch.isspace():
            continue
        pen = f.advance(s[:i])
        pos = (origin[0] + pen * ca, origin[1] + pen * sa)
        fill, outl, o = T.glyph_masks(f, ch, ol[0] if ol else 0)
        if phase == 'outline' and ol:
            T.draw_glyph_mask(surf, outl, o, pos, angle, ol[1], ol[2] * d['opacity'])
        elif phase == 'fill':
            T.draw_glyph_mask(surf, fill, o, pos, angle, d['color'], d['fopacity'] * d['opacity'])


def draw_dot(surf, view, center, d, alpha=1.0):
    if d['size'] <= 0:
        return
    c = Point(center).buffer(d['size'] / 2, quad_segs=16)
    r = rasterize(c, view.W, view.H)
    if r is not None:
        surf.paint(r[0], r[1], r[2], d['color'], d['opacity'] * alpha)


def draw_image(surf, view, center, d, ctx):
    from PIL import Image
    res = d['image'] or {}
    path = val(res.get('path'), ctx) if isinstance(res, dict) else None
    if not path:
        print('  image without path: not drawn')
        return
    full = os.path.normpath(os.path.join(view.case_dir, path))
    if not os.path.exists(full):
        print('  image not found:', path)
        return
    im = Image.open(full).convert('RGBA')
    el = d['raw']
    iw, ih = im.size
    size = val(el.get('size', None), ctx)
    w, h = float(iw), float(ih)
    if size is not None:
        if isinstance(size, (list, dict)):
            sx = size[0] if isinstance(size, list) else size.get('x')
            sy = size[1] if isinstance(size, list) else size.get('y')
            if sx is not None and sy is not None:
                w, h = view.units.px(sx, ctx), view.units.px(sy, ctx)
            elif sx is not None:
                w = view.units.px(sx, ctx)
                h = w * ih / iw
            elif sy is not None:
                h = view.units.px(sy, ctx)
                w = h * iw / ih
        else:
            w = h = view.units.px(size, ctx)
    arr = np.asarray(im, dtype=np.float32) / 255
    tint = color(el['tint'], ctx) if 'tint' in el else (1, 1, 1)
    btint = color(el['blackTint'], ctx) if 'blackTint' in el else (0, 0, 0)
    for k in range(3):
        arr[..., k] = tint[k] * arr[..., k] + btint[k] * (1 - arr[..., k])
    hs = val(el.get('hotSpot', None), ctx)
    hx, hy = w / 2, h / 2
    if hs is not None:
        comps = hs if isinstance(hs, list) else [hs.get('x'), hs.get('y')]
        out = []
        for c, full_len, own in zip(comps, (w, h), (iw, ih)):
            c = val(c, ctx)
            if isinstance(c, dict) and 'pc' in c:
                out.append(c['pc'] / 100 * full_len)
            elif isinstance(c, (int, float)):
                out.append(c * full_len / own)
            else:
                out.append(view.units.px(c, ctx))
        hx, hy = out
    x0 = center[0] - hx
    y0 = center[1] - hy
    # resample at integer-aligned grid
    ix0, iy0 = int(math.floor(x0)), int(math.floor(y0))
    W2, H2 = int(math.ceil(x0 + w)) - ix0, int(math.ceil(y0 + h)) - iy0
    img = Image.fromarray((np.clip(arr, 0, 1) * 255).astype(np.uint8), 'RGBA')
    big = img.resize((max(1, int(round(w * 4))), max(1, int(round(h * 4)))), Image.LANCZOS)
    canvas = Image.new('RGBA', (W2 * 4, H2 * 4), (0, 0, 0, 0))
    canvas.paste(big, (int(round((x0 - ix0) * 4)), int(round((y0 - iy0) * 4))))
    a = np.asarray(canvas, dtype=np.float32) / 255
    a[..., :3] *= a[..., 3:4]
    a = a.reshape(H2, 4, W2, 4, 4).mean(axis=(1, 3))
    surf.paint_rgba(a.astype(np.float32), ix0, iy0, d['opacity'])


def draw_marker(surf, view, f, sym, ctx):
    m = sym.get('marker', MISSING)
    if m is MISSING:
        m = DEFAULT_MARKER
    m = val(m, ctx)
    if m is None:
        return
    els = m.get('elements', DEFAULT_MARKER['elements']) if isinstance(m, dict) else None
    if not els:
        return
    mpos = val(m.get('position', None), ctx)
    mx = my = 0.0
    if isinstance(mpos, list):
        mx, my = view.units.px(mpos[0], ctx), view.units.px(mpos[1], ctx)
    elif isinstance(mpos, dict):
        mx, my = view.units.px(mpos.get('x', 0), ctx), view.units.px(mpos.get('y', 0), ctx)
    mop = num_val(m.get('opacity', MISSING), ctx, 1)
    descs = [element_desc(e, m.get('font'), sym.get('font'), ctx, view.units) for e in els]
    for (x, y) in marker_points(f):
        if not (-50 <= x <= view.W + 50 and -50 <= y <= view.H + 50):
            continue
        for d in descs:
            if d is None:
                continue
            c = (x + mx + d['x'], y + my + d['y'])
            if d['type'] == 'Dot':
                draw_dot(surf, view, c, d, mop)
            elif d['type'] == 'Text':
                x0, adv, base = text_box(d)
                o = (c[0] + x0, c[1] + base)
                draw_text_straight(surf, d, o, 0.0, 'outline')
                draw_text_straight(surf, d, o, 0.0, 'fill')
            elif d['type'] == 'Image':
                draw_image(surf, view, c, d, ctx)


def draw_coverage(surf, layer, sym, ctx):
    sc = sym.get('singleChannel', MISSING)
    first = next(iter(layer.bands.values()))
    v = first if sc is MISSING else val(sc, ctx)
    H, W = first.shape
    alpha = np.ones((H, W), dtype=np.float64)
    if 'colorChannels' in sym:
        cc = val(sym['colorChannels'], ctx)
        if isinstance(cc, dict):
            comps = [val(cc.get(k, 0), ctx) for k in ('r', 'g', 'b')]
        else:
            comps = [val(x, ctx) for x in cc]
        rgb = np.stack([np.broadcast_to(np.asarray(c, dtype=np.float64), (H, W)) for c in comps], -1)
    elif 'colorMap' in sym:
        cm = val(sym['colorMap'], ctx)
        vals = np.array([float(val(e[0], ctx)) for e in cm])
        cols = np.array([color(e[1], ctx) for e in cm])
        rgb = apply_map(np.asarray(v, dtype=np.float64), vals, cols)
    else:
        g = np.clip(np.asarray(v, dtype=np.float64), 0, 1)
        rgb = np.stack([g, g, g], -1)
    if 'opacityMap' in sym:
        om = val(sym['opacityMap'], ctx)
        vals = np.array([float(val(e[0], ctx)) for e in om])
        ops = np.array([[float(val(e[1], ctx))] for e in om])
        alpha = alpha * apply_map(np.asarray(v, dtype=np.float64), vals, ops)[..., 0]
    if 'alphaChannel' in sym:
        alpha = alpha * np.clip(np.asarray(val(sym['alphaChannel'], ctx), dtype=np.float64), 0, 1)
    alpha = alpha * layer.valid
    rgb = np.clip(rgb, 0, 1)
    a = alpha[..., None].astype(np.float32)
    src = np.concatenate([rgb.astype(np.float32) * a, a], -1)
    surf.a[...] = src + surf.a * (1 - a)


def apply_map(v, vals, cols):
    """Colour / opacity map of /req/coverage/color-map, linear interpolation, clamped at the ends."""
    out = np.empty(v.shape + (cols.shape[1],), dtype=np.float64)
    i = np.searchsorted(vals, v, side='right') - 1
    below = i < 0
    above = i >= len(vals) - 1
    ii = np.clip(i, 0, len(vals) - 2) if len(vals) > 1 else np.zeros_like(i)
    if len(vals) == 1:
        out[...] = cols[0]
        return out
    v0, v1 = vals[ii], vals[ii + 1]
    span = np.where(v1 > v0, v1 - v0, 1)
    t = np.clip((v - v0) / span, 0, 1)[..., None]
    out[...] = cols[ii] * (1 - t) + cols[ii + 1] * t
    out[below] = cols[0]
    out[above] = cols[-1]
    return out


# ----------------------------------------------------------------------------- labels

class PolyPath:
    def __init__(self, coords):
        self.p = np.asarray(coords, dtype=np.float64)
        seg = np.diff(self.p, axis=0)
        self.seglen = np.hypot(seg[:, 0], seg[:, 1])
        self.cum = np.concatenate([[0], np.cumsum(self.seglen)])
        self.L = self.cum[-1]

    def at(self, s):
        s = min(max(s, 0), self.L)
        i = int(np.searchsorted(self.cum, s, side='right') - 1)
        i = min(max(i, 0), len(self.seglen) - 1)
        while self.seglen[i] == 0 and i < len(self.seglen) - 1:
            i += 1
        t = (s - self.cum[i]) / self.seglen[i] if self.seglen[i] > 0 else 0
        a, b = self.p[i], self.p[i + 1]
        ang = math.atan2(b[1] - a[1], b[0] - a[0])
        return (a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1])), ang


def item_extent(descs):
    lo, hi = math.inf, -math.inf
    for d in descs:
        if d['type'] == 'Dot':
            lo, hi = min(lo, d['x'] - d['size'] / 2), max(hi, d['x'] + d['size'] / 2)
        elif d['type'] == 'Text':
            x0, adv, base = text_box(d)
            o = d['outline'][0] if d['outline'] else 0
            lo, hi = min(lo, d['x'] + x0 - o), max(hi, d['x'] + x0 + adv + o)
    return lo, hi


def layout_item(path, descs, anchor, curves):
    """Compute drawing instructions and the footprint of one label item placed with its local
    x = 0 at distance `anchor` along `path` (path already oriented in reading direction)."""
    ops = []
    shapes = []
    for d in descs:
        if d['type'] == 'Dot':
            (x, y), ang = path.at(anchor + d['x'])
            nx, ny = -math.sin(ang), math.cos(ang)
            c = (x + nx * d['y'], y + ny * d['y'])
            ops.append(('dot', d, c))
            shapes.append(Point(c).buffer(d['size'] / 2, quad_segs=8))
        elif d['type'] == 'Text':
            f = d['font']
            x0, adv, base = text_box(d)
            o = d['outline'][0] if d['outline'] else 0
            left = anchor + d['x'] + x0
            yoff = d['y'] + base
            glyphs = []
            s = d['text']
            if curves:
                for i, ch in enumerate(s):
                    pen = f.advance(s[:i])
                    ga = f.advance(s[:i + 1]) - pen
                    (px, py), _ = path.at(left + pen + ga / 2)
                    # direction of the chord under the glyph, smoother than the segment direction
                    (ax, ay), _ = path.at(left + pen)
                    (bx, by), _ = path.at(left + pen + ga)
                    ang = math.atan2(by - ay, bx - ax) if (bx, by) != (ax, ay) else path.at(left + pen)[1]
                    ca, sa = math.cos(ang), math.sin(ang)
                    nx, ny = -sa, ca
                    org = (px - ga / 2 * ca + yoff * nx, py - ga / 2 * sa + yoff * ny)
                    glyphs.append((ch, org, ang, ga))
            else:
                (px, py), ang = path.at(left + adv / 2)
                ca, sa = math.cos(ang), math.sin(ang)
                nx, ny = -sa, ca
                for i, ch in enumerate(s):
                    pen = f.advance(s[:i])
                    ga = f.advance(s[:i + 1]) - pen
                    org = (px + (pen - adv / 2) * ca + yoff * nx, py + (pen - adv / 2) * sa + yoff * ny)
                    glyphs.append((ch, org, ang, ga))
            for j in range(1, len(glyphs)):
                da = abs((glyphs[j][2] - glyphs[j - 1][2] + math.pi) % (2 * math.pi) - math.pi)
                if da > MAX_BEND:
                    return ops, None  # bend too sharp for this text: the item is not placed
            for ch, org, ang, ga in glyphs:
                ca, sa = math.cos(ang), math.sin(ang)
                nx, ny = -sa, ca
                corners = []
                for (u, w) in ((-o, -f.ascent - o), (ga + o, -f.ascent - o), (ga + o, f.descent + o),
                               (-o, f.descent + o)):
                    corners.append((org[0] + u * ca + w * nx, org[1] + u * sa + w * ny))
                shapes.append(Polygon(corners))
            ops.append(('text', d, glyphs))
    return ops, unary_union(shapes) if shapes else None


def draw_label_ops(surf, view, ops):
    for kind, d, data in ops:
        if kind == 'dot':
            draw_dot(surf, view, data, d)
    for kind, d, data in ops:
        if kind == 'text':
            ol = d['outline']
            if ol:
                for ch, org, ang, ga in data:
                    if ch.isspace():
                        continue
                    fm, om, o = T.glyph_masks(d['font'], ch, ol[0])
                    T.draw_glyph_mask(surf, om, o, org, ang, ol[1], ol[2] * d['opacity'])
            for ch, org, ang, ga in data:
                if ch.isspace():
                    continue
                fm, om, o = T.glyph_masks(d['font'], ch, ol[0] if ol else 0)
                T.draw_glyph_mask(surf, fm, o, org, ang, d['color'], d['fopacity'] * d['opacity'])


def place_labels(surf, view, requests, log):
    """requests: list of dicts (layer, feature, descs, placement, key)."""
    placed = []  # (geom, key)
    frame = view.frame
    # group line requests by layer and content
    groups = {}
    order = []
    for rq in requests:
        k = (rq['layer'], rq['key'])
        if k not in groups:
            groups[k] = []
            order.append(k)
        groups[k].append(rq)
    # stable order by priority (higher first), then first appearance
    order.sort(key=lambda k: -groups[k][0]['placement']['priority'])
    for k in order:
        rqs = groups[k]
        pl = rqs[0]['placement']
        descs = rqs[0]['descs']
        lines = []
        others = []
        for rq in rqs:
            g = rq['feature']['geom']
            if rq['feature']['dim'] == 1:
                lines.extend(g.geoms if hasattr(g, 'geoms') else [g])
            else:
                others.append(rq)
        same_key_items = []
        if lines:
            merged = linemerge(MultiLineString(lines)) if len(lines) > 1 else lines[0]
            mlist = list(merged.geoms) if hasattr(merged, 'geoms') else [merged]
            pieces = []
            for ml in mlist:
                c = ml.intersection(frame)
                if c.is_empty:
                    continue
                if c.geom_type == 'LineString':
                    pieces.append(c)
                elif hasattr(c, 'geoms'):
                    pieces.extend(x for x in c.geoms if x.geom_type == 'LineString')
            pieces.sort(key=lambda p: -p.length)
            for pc in pieces:
                place_on_line(surf, view, pc, descs, pl, placed, k, log)
        for rq in others:
            f = rq['feature']
            pts = marker_points(f) if f['dim'] == 2 else marker_points(f)
            for (x, y) in pts:
                ops = []
                shapes = []
                for d in descs:
                    if d['type'] == 'Dot':
                        c = (x + d['x'], y + d['y'])
                        ops.append(('dot', d, c))
                        shapes.append(Point(c).buffer(d['size'] / 2))
                    elif d['type'] == 'Text':
                        x0, adv, base = text_box(d)
                        org = (x + d['x'] + x0, y + d['y'] + base)
                        gl = []
                        for i, ch in enumerate(d['text']):
                            pen = d['font'].advance(d['text'][:i])
                            ga = d['font'].advance(d['text'][:i + 1]) - pen
                            gl.append((ch, (org[0] + pen, org[1]), 0.0, ga))
                        o = d['outline'][0] if d['outline'] else 0
                        shapes.append(box(org[0] - o, org[1] - d['font'].ascent - o, org[0] + adv + o,
                                          org[1] + d['font'].descent + o))
                        ops.append(('text', d, gl))
                fp = unary_union(shapes)
                if accept(fp, k, pl, placed, frame, None):
                    placed.append((fp, k, None))
                    draw_label_ops(surf, view, ops)


def accept(fp, key, pl, placed, frame, piece_id):
    if fp is None or not frame.contains(fp):
        return False
    for g, k2, pid in placed:
        if g.intersects(fp):
            return False
        if k2 == key and pid != piece_id and pl['minSpacing'] > 0 and g.distance(fp) < pl['minSpacing']:
            return False
    return True


_piece_counter = [0]


def place_on_line(surf, view, piece, descs, pl, placed, key, log):
    _piece_counter[0] += 1
    pid = _piece_counter[0]
    path = PolyPath(piece.coords)
    rev = PolyPath(piece.coords[::-1])
    L = path.L
    if pl['alternate']:
        cycle = [[d] for d in descs]
    else:
        cycle = [descs]
    ext = [item_extent(c) for c in cycle]
    widths = [b - a for a, b in ext]
    ms = pl['minSpacing']
    best = 0
    n = 1
    while True:
        S = sum(widths[i % len(cycle)] for i in range(n))
        gap = (L - S) / n
        ok = gap >= 0 if n == 1 else (gap >= ms)
        if not ok:
            break
        best = n
        if pl['maxSpacing'] is None and ms <= 0:
            break  # without spacing, a single label
        n += 1
        if n > 10000:
            break
    if best == 0:
        return
    n = best
    S = sum(widths[i % len(cycle)] for i in range(n))
    gap = (L - S) / n
    s = gap / 2
    for i in range(n):
        ci = i % len(cycle)
        a, b = ext[ci]
        w = widths[ci]
        slot0 = s
        s = s + w + gap
        # the item may slide within its slot, keeping at least minSpacing to its neighbours
        slack = gap / 2 if n == 1 else max(0.0, (gap - ms) / 2)
        shifts = [0.0]
        k = 1
        while k * 2.0 <= slack:
            shifts += [k * 2.0, -k * 2.0]
            k += 1
        done = False
        for sh in shifts:
            s0, s1 = slot0 + sh, slot0 + sh + w
            p0, _ = path.at(s0)
            p1, _ = path.at(s1)
            use, start = path, s0
            if p1[0] < p0[0] - 1e-9:
                use, start = rev, L - s1
            ops, fp = layout_item(use, cycle[ci], start - a, pl['curvesWithLine'])
            if accept(fp, key, pl, placed, view.frame, pid):
                placed.append((fp, key, pid))
                log.append('placed ' + ', '.join(d['type'] + (':' + d['text'] if d['type'] == 'Text' else '') for d in cycle[ci]))
                draw_label_ops(surf, view, ops)
                done = True
                break
        if not done:
            log.append('label item dropped (overlap, bend or outside map)')


# ----------------------------------------------------------------------------- main

def render_case(case_dir, out_path):
    with open(os.path.join(case_dir, 'view-1.json'), encoding='utf-8') as f:
        view_j = json.load(f)
    style = load_style(os.path.join(case_dir, 'style.cs.json'))
    rules = style['stylingRules']
    view = View(case_dir, view_j)
    layers = load_layers(case_dir, view_j, view.tf)
    vz = view_j.get('visualization', {})
    vdate = datetime.date.fromisoformat(vz['date']) if 'date' in vz else None
    ti = vz.get('timeInterval', {})
    sys_base = {
        'viz.sd': view_j['scaleDenominator'],
        'viz.date': vdate,
        'viz.dateTime': datetime.datetime.combine(vdate, datetime.time()) if vdate else None,
        'viz.timeOfDay': datetime.time(),
        'viz.timeInterval': (ti.get('start'), ti.get('end')),
    }
    for c in ('vector', 'coverage', 'labels', 'hillshading', 'fontoutlines', 'hatches', 'randomdots',
              'stipples', 'dashes', 'casing', 'parametervalues', 'functions', 'math', 'arrayrelations',
              'textmanipulation', 'arithmetic', 'textrelation', 'righthand', 'conditional', 'variables'):
        sys_base['capabilities.' + c] = c in SUPPORTED
    variables = style.get('$variables', {})
    uses_viz = references(rules, 'viz.pass')
    uses_feat = references(rules, 'feature.pass')
    vpasses = list(VIZ_PASS_RANGE) if uses_viz else [0]
    fpasses = list(FEATURE_PASS_RANGE) if uses_feat else [0]
    surf = Surface(view.W, view.H, background=(1.0, 1.0, 1.0))
    label_reqs = []
    label_seen = set()
    log = []
    stats = {}
    for p in vpasses:
        drawables = []
        for li, layer in enumerate(layers):
            if layer.kind == 'vector':
                for fi, f in enumerate(layer.features):
                    for fp in fpasses:
                        sysids = dict(sys_base)
                        sysids.update({'viz.pass': p, 'feature.pass': fp, 'dataLayer.id': layer.name,
                                       'dataLayer.type': 'vector',
                                       'dataLayer.featuresGeometryDimension': layer.geom_dim,
                                       'feature.id': f['id'], 'feature.geometryDimension': f['dim']})
                        ctx = Ctx(f['props'], sysids, variables)
                        sym, refs = cascade(rules, ctx)
                        if p != 0 and not refs.viz:
                            continue
                        if fp != 0 and not refs.feat:
                            continue
                        if not bool_val(sym.get('visibility', MISSING), ctx, True):
                            continue
                        z = num_val(sym.get('zOrder', MISSING), ctx, 1)
                        op = num_val(sym.get('opacity', MISSING), ctx, 1)
                        drawables.append({'li': li, 'f': f, 'fi': fi, 'fp': fp, 'sym': sym, 'ctx': ctx,
                                          'z': int(round(z)), 'op': float(op), 'layer': layer})
                        stats[(p, fp)] = stats.get((p, fp), 0) + 1
            else:
                sysids = dict(sys_base)
                sysids.update({'viz.pass': p, 'feature.pass': 0, 'dataLayer.id': layer.name,
                               'dataLayer.type': 'coverage'})
                ctx = Ctx(layer.bands, sysids, variables)
                sym, refs = cascade(rules, ctx)
                if p != 0 and not refs.viz:
                    continue
                if not bool_val(sym.get('visibility', MISSING), ctx, True):
                    continue
                z = num_val(sym.get('zOrder', MISSING), ctx, 1)
                op = num_val(sym.get('opacity', MISSING), ctx, 1)
                drawables.append({'li': li, 'f': None, 'fi': 0, 'fp': 0, 'sym': sym, 'ctx': ctx,
                                  'z': int(round(z)), 'op': float(op), 'layer': layer})
        if not drawables:
            continue
        for z in sorted(set(d['z'] for d in drawables)):
            bucket = [d for d in drawables if d['z'] == z]
            bucket.sort(key=lambda d: (d['li'], d['fi'], d['fp']))
            opgroups = []
            for d in bucket:
                if d['op'] not in opgroups:
                    opgroups.append(d['op'])
            for opv in opgroups:
                grp = [d for d in bucket if d['op'] == opv]
                if opv <= 0:
                    continue
                target = surf if opv >= 1 else Surface(view.W, view.H)
                for stage in STAGES:
                    for d in grp:
                        draw_drawable(target, view, d, stage)
                if target is not surf:
                    target.composite_onto(surf, opv)
        # collect labels
        for d in drawables:
            if d['f'] is None:
                continue
            lab = d['sym'].get('label', None)
            lab = val(lab, d['ctx']) if lab is not None else None
            if not isinstance(lab, dict) or not lab.get('elements'):
                continue
            descs = [element_desc(e, lab.get('font'), d['sym'].get('font'), d['ctx'], view.units)
                     for e in lab['elements']]
            descs = [x for x in descs if x is not None and not (x['type'] == 'Text' and not x['text'])]
            if not descs:
                continue
            plj = val(lab.get('placement', {}), d['ctx']) or {}
            ctx = d['ctx']
            pl = {
                'priority': num_val(plj.get('priority', MISSING), ctx, 0),
                'minSpacing': view.units.px(plj['minSpacing'], ctx) if 'minSpacing' in plj else 0.0,
                'maxSpacing': view.units.px(plj['maxSpacing'], ctx) if 'maxSpacing' in plj else None,
                'curvesWithLine': bool_val(plj.get('curvesWithLine', MISSING), ctx, True),
                'alternate': bool_val(plj.get('alternate', MISSING), ctx, False),
            }
            key = repr([(x['type'], x.get('text'), round(x['x'], 3), round(x['y'], 3)) for x in descs])
            seen = (d['li'], d['fi'], key)
            if seen in label_seen:
                continue
            label_seen.add(seen)
            label_reqs.append({'layer': d['li'], 'feature': d['f'], 'descs': descs, 'placement': pl,
                               'key': key})
    if label_reqs:
        place_labels(surf, view, label_reqs, log)
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    surf.to_image().save(out_path)
    return stats, log


def draw_drawable(surf, view, d, stage):
    layer = d['layer']
    sym, ctx = d['sym'], d['ctx']
    if layer.kind == 'coverage':
        if stage == 'fill':
            draw_coverage(surf, layer, sym, ctx)
        return
    f = d['f']
    if stage == 'fill':
        if f['dim'] == 2:
            draw_fill(surf, view, f, resolve_fill(sym, ctx), ctx)
    elif stage in ('casing', 'stroke', 'center'):
        draw_stroke_stage(surf, view, f, resolve_stroke(sym, ctx), ctx, stage)
    elif stage == 'marker':
        draw_marker(surf, view, f, sym, ctx)


def main():
    cases_dir = sys.argv[1]
    out_dir = sys.argv[2]
    names = sys.argv[3:] or sorted(n for n in os.listdir(cases_dir) if n.startswith('case-'))
    for n in names:
        print(n)
        stats, log = render_case(os.path.join(cases_dir, n), os.path.join(out_dir, n + '-1.png'))
        passes = sorted(set(k[0] for k in stats))
        fps = sorted(set(k[1] for k in stats))
        print('  viz passes drawn:', passes, ' feature passes:', fps, ' drawables:', sum(stats.values()))
        if log:
            placed = [x for x in log if x.startswith('placed')]
            print('   label items placed:', len(placed), ' dropped:', len(log) - len(placed))
            for x in sorted(set(placed)):
                print('    ', x, placed.count(x))


if __name__ == '__main__':
    main()
