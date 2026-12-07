"""Independent renderer for the closed test (run b5).

Written from the draft requirement text only. Supports the subset of
CartoSym-JSON used by cases 01 to 21: vector fill, stroke (dashes, casing,
caps), Dot markers, labels on lines (Text and Dot elements), visibility,
opacity, zOrder, nested rules, alter, conditional expressions, visualization
passes and feature passes, coverage singleChannel with colorMap, randomDots
and stipple fills.
"""
import glob
import json
import math
import operator
import os
import sys
from collections import OrderedDict

import numpy as np
from PIL import Image, ImageColor, ImageDraw, ImageFont
from shapely import affinity
from shapely.geometry import (GeometryCollection, LineString, MultiLineString,
                              MultiPolygon, Point, Polygon, shape)
from shapely.ops import linemerge

HERE = os.path.dirname(os.path.abspath(__file__))
RUN = os.path.dirname(HERE)
CASES = os.path.join(RUN, 'cases')
OUT = os.path.join(RUN, 'out')
os.makedirs(OUT, exist_ok=True)

PX_MM = 0.28                       # standard pixel (view-1.json pixelSize_mm)
PT_PX = (25.4 / 72) / PX_MM        # 1 pt in pixels
EM_DEFAULT = 12 * PT_PX            # default font size 12 pt
SS = 4                             # supersampling for polygon coverage
WHITE = (1.0, 1.0, 1.0)
BLACK = (0.0, 0.0, 0.0)
CAPS = {'butt': 2, 'round': 1, 'square': 3}   # shapely cap styles
FONT_DIR = 'C:/Windows/Fonts'

WARN = []


def warn(msg):
    if msg not in WARN:
        WARN.append(msg)


# ---------------------------------------------------------------- values

def uval(x):
    """A uom-qualified value to pixels (number without unit = px)."""
    if x is None or isinstance(x, bool):
        return 0.0
    if isinstance(x, (int, float)):
        return float(x)
    if isinstance(x, dict):
        for k, v in x.items():
            if k == 'px':
                return float(v)
            if k == 'mm':
                return float(v) / PX_MM
            if k == 'cm':
                return float(v) * 10 / PX_MM
            if k == 'inch':
                return float(v) * 25.4 / PX_MM
            if k == 'pt':
                return float(v) * PT_PX
            if k == 'em':
                warn('em used: taken as 12 pt (no font context)')
                return float(v) * EM_DEFAULT
            warn('unit not supported by this renderer: ' + k)
            return 0.0
    return 0.0


def to_color(x, default=BLACK):
    if x is None:
        return BLACK
    if isinstance(x, dict) and 'r' in x:
        return (x['r'] / 255.0, x['g'] / 255.0, x['b'] / 255.0)
    if isinstance(x, (list, tuple)) and len(x) == 3:
        return tuple(float(c) / 255.0 for c in x)
    if isinstance(x, str):
        r, g, b = ImageColor.getrgb(x)[:3]
        return (r / 255.0, g / 255.0, b / 255.0)
    return default


# ------------------------------------------------------------ expressions

CMP = {'=': operator.eq, '<>': operator.ne, '<': operator.lt,
       '>': operator.gt, '<=': operator.le, '>=': operator.ge}


def eval_expr(e, ctx):
    if e is None or isinstance(e, (bool, int, float, str)):
        return e
    if isinstance(e, list):
        return [eval_expr(x, ctx) for x in e]
    if 'property' in e:
        return ctx['props'].get(e['property'])
    if 'sysId' in e:
        name = e['sysId']
        if name == 'dataLayer.id':
            return ctx['layer']
        if name == 'dataLayer.type':
            return ctx['ltype']
        if name == 'viz.pass':
            return ctx['viz']
        if name == 'feature.pass':
            return ctx['feat']
        warn('system identifier not supported: ' + name)
        return None
    if 'op' in e:
        return op_eval(e['op'], e.get('args', []), ctx)
    return {k: eval_expr(v, ctx) for k, v in e.items()}


def fmt_text(v):
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v)


def op_eval(op, args, ctx):
    if op == '?:':
        c = eval_expr(args[0], ctx)
        return eval_expr(args[1] if c is True else args[2], ctx)
    if op == 'and':
        vals = [eval_expr(a, ctx) for a in args]
        if any(v is False for v in vals):
            return False
        if any(v is None for v in vals):
            return None
        return True
    if op == 'or':
        vals = [eval_expr(a, ctx) for a in args]
        if any(v is True for v in vals):
            return True
        if any(v is None for v in vals):
            return None
        return False
    if op == 'not':
        v = eval_expr(args[0], ctx)
        return None if v is None else (not v)
    vals = [eval_expr(a, ctx) for a in args]
    if op in CMP:
        if vals[0] is None or vals[1] is None:
            return None
        return CMP[op](vals[0], vals[1])
    if op in ('+', '-', '*', '/'):
        if any(v is None for v in vals):
            return None
        a, b = vals[0], vals[1]
        if op == '+':
            return a + b
        if op == '-':
            return a - b
        if op == '*':
            return a * b
        return None if b == 0 else a / b
    if op == 'concatenate':
        if any(v is None for v in vals):
            return None
        return ''.join(fmt_text(v) for v in vals)
    if op == 'in':
        x, lst = vals[0], vals[1]
        if x is None:
            return None
        if x in lst:
            return True
        if None in lst:
            return None
        return False
    warn('operator not supported by this renderer: ' + op)
    return None


# --------------------------------------------------------- style cascade

def annotate(rules):
    for r in rules:
        sel = r.get('selector')
        if sel is not None:
            s = json.dumps(sel)
            r['_refV'] = '"viz.pass"' in s
            r['_refP'] = '"feature.pass"' in s
        annotate(r.get('nestedRules', []))


def merge(base, new):
    """Alter-aware merge: alter true updates the object, else replace."""
    out = dict(base)
    for k, v in new.items():
        if k == 'alter':
            continue
        if isinstance(v, dict) and v.get('alter') is True:
            cur = out.get(k)
            out[k] = merge(cur if isinstance(cur, dict) else {}, v)
        else:
            out[k] = v
    return out


def apply_rules(rules, ctx, state, flags):
    """Apply rules in document order; the returned state carries every
    change, including those of nested rules, to the following siblings."""
    for r in rules:
        sel = r.get('selector')
        if sel is not None:
            if eval_expr(sel, ctx) is not True:
                continue
            if r['_refV']:
                flags['V'] = True
            if r['_refP']:
                flags['P'] = True
        if 'symbolizer' in r:
            state = merge(state, r['symbolizer'])
        state = apply_rules(r.get('nestedRules', []), ctx, state, flags)
    return state


def gv(st, key, ctx, default, nulldef):
    if key not in st:
        return default
    raw = st[key]
    if raw is None:
        return nulldef
    v = eval_expr(raw, ctx)
    return nulldef if v is None else v


def num(x, default):
    return default if x is None or isinstance(x, bool) else float(x)


def resolve_fill(st, ctx):
    if 'fill' not in st:
        raw = {}
    elif st['fill'] is None:
        return None
    else:
        raw = eval_expr(st['fill'], ctx) or {}
    color = to_color(raw['color']) if 'color' in raw else WHITE
    rd = raw.get('randomDots')
    stip = raw.get('stipple')
    if 'hatch' in raw:
        warn('hatch fills not implemented')
    return {'color': color, 'opacity': num(raw.get('opacity'), 1.0),
            'stipple': stip if isinstance(stip, list) else None,
            'density': (num(rd.get('density'), 0.0) if isinstance(rd, dict) else None)}


def resolve_stroke(st, ctx):
    if 'stroke' not in st:
        raw = {}
    elif st['stroke'] is None:
        return None
    else:
        raw = eval_expr(st['stroke'], ctx) or {}
    cap = raw.get('cap') or 'round'
    width = uval(raw['width']) if 'width' in raw else 1.0
    dash = [uval(d) for d in raw.get('dashPattern') or []]
    casing = raw.get('casing')
    cas = None
    if isinstance(casing, dict):
        cas = {'width': uval(casing.get('width', {'px': 0})),
               'color': to_color(casing['color']) if 'color' in casing else BLACK,
               'cap': casing.get('cap') or cap,
               'opacity': num(casing.get('opacity'), 1.0)}
    return {'width': width, 'color': to_color(raw['color']) if 'color' in raw else BLACK,
            'opacity': num(raw.get('opacity'), 1.0), 'cap': cap, 'dash': dash,
            'dash_offset': uval(raw.get('dashOffset')), 'casing': cas}


def resolve_marker(st, ctx):
    if 'marker' not in st:
        return [{'kind': 'Dot', 'r': 5.0, 'color': WHITE, 'pos': (0.0, 0.0)}]
    if st['marker'] is None:
        return None
    raw = eval_expr(st['marker'], ctx) or {}
    if 'elements' not in raw:
        return [{'kind': 'Dot', 'r': 5.0, 'color': WHITE, 'pos': (0.0, 0.0)}]
    out = []
    for el in raw['elements'] or []:
        if el.get('type') == 'Dot':
            pos = el.get('position') or {}
            out.append({'kind': 'Dot', 'r': uval(el.get('size', {'px': 10})) / 2,
                        'color': to_color(el['color']) if 'color' in el else WHITE,
                        'pos': (uval(pos.get('x')), uval(pos.get('y')))})
        else:
            warn('marker element not supported by this renderer: ' + str(el.get('type')))
    return out


def resolve_label(st, ctx):
    if 'label' not in st or st['label'] is None:
        return None
    raw = eval_expr(st['label'], ctx) or {}
    sym_font = eval_expr(st.get('font'), ctx) or {}
    pl = raw.get('placement') or {}
    els = []
    for el in raw.get('elements') or []:
        pos = el.get('position') or {}
        px = (uval(pos.get('x')), uval(pos.get('y')))
        if el.get('type') == 'Dot':
            els.append({'kind': 'Dot', 'r': uval(el.get('size', {'px': 10})) / 2,
                        'color': to_color(el['color']) if 'color' in el else WHITE,
                        'pos': px, 'opacity': 1.0})
        elif el.get('type') == 'Text':
            f = dict(sym_font)
            f.update(el.get('font') or {})
            al = el.get('alignment') or ['left', 'top']
            if isinstance(al, dict):
                al = [al.get('horizontal', al.get('horzAlignment', 'left')),
                      al.get('vertical', al.get('vertAlignment', 'top'))]
            outl = f.get('outline')
            els.append({'kind': 'Text', 'pos': px,
                        'text': '' if el.get('text') is None else fmt_text(el['text']),
                        'face': f.get('face') or 'Arial',
                        'size': uval(f['size']) if 'size' in f else EM_DEFAULT,
                        'bold': bool(f.get('bold')), 'italic': bool(f.get('italic')),
                        'color': to_color(f['color']) if 'color' in f else BLACK,
                        'outline': ({'size': uval(outl.get('size')),
                                     'color': to_color(outl.get('color'))}
                                    if isinstance(outl, dict) else None),
                        'halign': al[0], 'valign': al[1]})
        else:
            warn('label element not supported by this renderer: ' + str(el.get('type')))
    return {'elements': els,
            'gap': uval(pl.get('minSpacing', 0)),
            'curves': pl.get('curvesWithLine', True) is not False,
            'alt': pl.get('alternate') is True,
            'texts': tuple(e['text'] for e in els if e['kind'] == 'Text')}


def resolve(st, ctx):
    S = {}
    S['visible'] = gv(st, 'visibility', ctx, True, False) is True
    S['opacity'] = min(1.0, max(0.0, num(gv(st, 'opacity', ctx, 1.0, 0.0), 1.0)))
    S['z'] = int(round(num(gv(st, 'zOrder', ctx, 1, 0), 1)))
    S['fill'] = resolve_fill(st, ctx)
    S['stroke'] = resolve_stroke(st, ctx)
    S['marker'] = resolve_marker(st, ctx)
    S['label'] = resolve_label(st, ctx)
    return S


# ---------------------------------------------------------------- raster

def polys_of(g):
    if g is None or g.is_empty:
        return []
    if isinstance(g, Polygon):
        return [g]
    if isinstance(g, (MultiPolygon, GeometryCollection)):
        out = []
        for x in g.geoms:
            out += polys_of(x)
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
        return lines_of(g.boundary)
    if isinstance(g, (MultiPolygon, GeometryCollection)):
        out = []
        for x in g.geoms:
            out += lines_of(x)
        return out
    return []


def region_of(g, W, H):
    minx, miny, maxx, maxy = g.bounds
    x0 = max(0, int(math.floor(minx)))
    y0 = max(0, int(math.floor(miny)))
    x1 = min(W, int(math.ceil(maxx)) + 1)
    y1 = min(H, int(math.ceil(maxy)) + 1)
    if x1 <= x0 or y1 <= y0:
        return None
    return (x0, y0, x1, y1)


def rasterize(g, reg):
    x0, y0, x1, y1 = reg
    w, h = x1 - x0, y1 - y0
    img = Image.new('L', (w * SS, h * SS), 0)
    d = ImageDraw.Draw(img)
    for p in polys_of(g):
        d.polygon([((x - x0) * SS, (y - y0) * SS) for x, y in p.exterior.coords], fill=255)
        for ring in p.interiors:
            d.polygon([((x - x0) * SS, (y - y0) * SS) for x, y in ring.coords], fill=0)
    arr = np.asarray(img, dtype=np.float32) / 255.0
    return arr.reshape(h, SS, w, SS).mean(axis=(1, 3))


def composite(canvas, reg, alpha, color):
    x0, y0, x1, y1 = reg
    v = canvas[y0:y1, x0:x1]
    a = alpha[..., None].astype(np.float32)
    v *= (1.0 - a)
    v += a * np.array(color, dtype=np.float32)


def draw_geom(canvas, g, color, alpha, W, H):
    if alpha <= 0:
        return
    reg = region_of(g, W, H)
    if reg is None:
        return
    composite(canvas, reg, rasterize(g, reg) * alpha, color)


def stipple_tile(stip):
    tile = np.zeros((32, 32), dtype=np.float32)
    for r, val in enumerate(stip[:32]):
        for j in range(32):
            tile[r, j] = (int(val) >> (31 - j)) & 1
    return tile


_RAND = np.random.default_rng(20261207).random((256, 256))


def fill_pattern(F, reg):
    x0, y0, x1, y1 = reg
    ys, xs = np.arange(y0, y1), np.arange(x0, x1)
    if F['stipple'] is not None:
        return stipple_tile(F['stipple'])[np.ix_(ys % 32, xs % 32)]
    if F['density'] is not None:
        return (_RAND[np.ix_(ys % 256, xs % 256)] < F['density']).astype(np.float32)
    return None


# ------------------------------------------------------------- strokes

def dash_split(line, pattern, offset):
    pat = [max(p, 1e-6) for p in pattern]
    if len(pat) % 2:
        pat = pat * 2
    total = sum(pat)
    coords = list(line.coords)
    idx, rem = 0, pat[0]
    p = offset % total
    while p > 1e-12:
        s = min(p, rem)
        p -= s
        rem -= s
        if rem <= 1e-12:
            idx = (idx + 1) % len(pat)
            rem = pat[idx]
    on = idx % 2 == 0
    out = []
    cur = [coords[0]] if on else None
    for (ax, ay), (bx, by) in zip(coords[:-1], coords[1:]):
        L = math.hypot(bx - ax, by - ay)
        if L == 0:
            continue
        t = 0.0
        while L - t > 1e-12:
            s = min(rem, L - t)
            t += s
            rem -= s
            f = t / L
            pt = (ax + (bx - ax) * f, ay + (by - ay) * f)
            if on:
                cur.append(pt)
            if rem <= 1e-12:
                if on:
                    if len(cur) >= 2:
                        out.append(LineString(cur))
                    cur = None
                    on = False
                else:
                    cur = [pt]
                    on = True
                idx = (idx + 1) % len(pat)
                rem = pat[idx]
    if on and cur and len(cur) >= 2:
        out.append(LineString(cur))
    return out


def stroke_geom(lines, radius, cap, dash=None, dash_offset=0.0):
    parts = []
    for ln in lines:
        if dash and sum(dash) > 0:
            parts += dash_split(ln, dash, dash_offset)
        else:
            parts.append(ln)
    bufs = [p.buffer(radius, cap_style=CAPS.get(cap, 1), join_style=1, quad_segs=8)
            for p in parts if not p.is_empty]
    if not bufs:
        return None
    from shapely.ops import unary_union
    return unary_union(bufs)


# ---------------------------------------------------------------- fonts

_FONTS = {}


def get_font(face, bold, italic, px):
    if face.lower() not in ('arial', 'helvetica'):
        warn('font face %r not available, Arial used' % face)
    name = 'arial'
    if bold and italic:
        name += 'bi'
    elif bold:
        name += 'bd'
    elif italic:
        name += 'i'
    key = (name, round(px, 3))
    if key not in _FONTS:
        _FONTS[key] = ImageFont.truetype(os.path.join(FONT_DIR, name + '.ttf'), size=px)
    return _FONTS[key]


_GLYPHS = {}


def glyph_masks(ch, font, outline):
    key = (ch, font.path, font.size, outline)
    if key in _GLYPHS:
        return _GLYPHS[key]
    S = int(math.ceil(font.size * 3)) // 2 * 2 + 4
    c = S // 2
    tm = Image.new('L', (S, S), 0)
    ImageDraw.Draw(tm).text((c, c), ch, font=font, fill=255, anchor='ls')
    if outline > 0:
        om = Image.new('L', (S, S), 0)
        ImageDraw.Draw(om).text((c, c), ch, font=font, fill=255, anchor='ls',
                                stroke_width=int(round(outline)), stroke_fill=255)
    else:
        om = tm
    _GLYPHS[key] = (om, tm, c)
    return _GLYPHS[key]


def paste_mask(canvas, arr, X, Y, color, op):
    H, W = canvas.shape[:2]
    h, w = arr.shape
    x0, y0 = max(0, X), max(0, Y)
    x1, y1 = min(W, X + w), min(H, Y + h)
    if x1 <= x0 or y1 <= y0:
        return
    sub = arr[y0 - Y:y1 - Y, x0 - X:x1 - X] * op
    composite(canvas, (x0, y0, x1, y1), sub, color)


def draw_glyph(canvas, ch, font, outline, ox, oy, angle, color, out_col, out_op, layer):
    """layer 'outline' paints the halo, layer 'text' the glyph itself, so
    that the halo of one glyph never covers the glyph next to it."""
    om, tm, c = glyph_masks(ch, font, outline)
    deg = -math.degrees(angle)
    src = om if layer == 'outline' else tm
    if abs(deg) > 1e-6:
        src = src.rotate(deg, resample=Image.BILINEAR, center=(c, c))
    arr = np.asarray(src, dtype=np.float32) / 255.0
    X, Y = int(round(ox)) - c, int(round(oy)) - c
    if layer == 'outline':
        if outline > 0 and out_op > 0:
            paste_mask(canvas, arr, X, Y, out_col, out_op)
    else:
        paste_mask(canvas, arr, X, Y, color, 1.0)


# ----------------------------------------------------- label placement

def pt_at(line, d):
    d = min(max(d, 0.0), line.length)
    p = line.interpolate(d)
    return (p.x, p.y)


def dir_at(line, d):
    T = line.length
    e = 1.0
    d1, d2 = max(0.0, d - e), min(T, d + e)
    if d2 - d1 < 1e-9:
        return (1.0, 0.0)
    x1, y1 = pt_at(line, d1)
    x2, y2 = pt_at(line, d2)
    vx, vy = x2 - x1, y2 - y1
    n = math.hypot(vx, vy)
    return (1.0, 0.0) if n == 0 else (vx / n, vy / n)


def label_ops(part, o, item):
    """Primitive drawing operations of one repetition, and their points."""
    ops, pts = [], []
    for m in item:
        d_a = o + m['pos'][0]
        yy = m['pos'][1]
        t = dir_at(part, d_a)
        nrm = (-t[1], t[0])
        if m['kind'] == 'Dot':
            c = pt_at(part, d_a)
            cx, cy = c[0] + nrm[0] * yy, c[1] + nrm[1] * yy
            ops.append(('dot', cx, cy, m['r'], m['color'], m['opacity']))
            pts += [(cx - m['r'], cy - m['r']), (cx + m['r'], cy + m['r'])]
            continue
        font = get_font(m['face'], m['bold'], m['italic'], m['size'])
        asc, desc = font.getmetrics()
        vb = {'top': asc, 'middle': (asc - desc) / 2.0, 'bottom': -desc}.get(m['valign'], 0)
        W_t = font.getlength(m['text'])
        shift = {'left': 0.0, 'center': -W_t / 2.0, 'right': -W_t}.get(m['halign'], 0.0)
        d_left = d_a + shift
        outl = m['outline']
        osz = outl['size'] if outl else 0
        ocol = outl['color'] if outl else BLACK
        if m['text'] == '':
            continue
        if alt_curves(m):
            u = 0.0
            for ch in m['text']:
                wch = font.getlength(ch)
                p0 = pt_at(part, d_left + u)
                tg = dir_at(part, d_left + u + wch / 2.0)
                nn = (-tg[1], tg[0])
                ox = p0[0] + nn[0] * (yy + vb)
                oy = p0[1] + nn[1] * (yy + vb)
                ang = math.atan2(tg[1], tg[0])
                ops.append(('glyph', ch, font, osz, ox, oy, ang, m['color'], ocol, 1.0))
                pts.append((ox, oy))
                u += wch
        else:
            mid = d_left + W_t / 2.0
            tg = dir_at(part, mid)
            nn = (-tg[1], tg[0])
            ang = math.atan2(tg[1], tg[0])
            base = pt_at(part, d_left)
            u = 0.0
            for ch in m['text']:
                ox = base[0] + tg[0] * u + nn[0] * (yy + vb)
                oy = base[1] + tg[1] * u + nn[1] * (yy + vb)
                ops.append(('glyph', ch, font, osz, ox, oy, ang, m['color'], ocol, 1.0))
                pts.append((ox, oy))
                u += font.getlength(ch)
    return ops, pts


def alt_curves(m):
    return m.get('curves', True)


def run_label_ops(canvas, ops, W, H):
    glyphs = [op for op in ops if op[0] == 'glyph']
    dots = [op for op in ops if op[0] == 'dot']
    for op in glyphs:                       # halos first, for the whole label
        _, ch, font, osz, ox, oy, ang, col, ocol, oop = op
        draw_glyph(canvas, ch, font, osz, ox, oy, ang, col, ocol, oop, 'outline')
    for op in dots:
        _, cx, cy, r, col, opa = op
        geom = Point(cx, cy).buffer(r, quad_segs=8)
        draw_geom(canvas, geom, col, opa, W, H)
    for op in glyphs:                       # then the glyphs
        _, ch, font, osz, ox, oy, ang, col, ocol, oop = op
        draw_glyph(canvas, ch, font, osz, ox, oy, ang, col, ocol, oop, 'text')


def draw_label_line(canvas, merged, label, occupied, W, H):
    gap = label['gap']
    curves = label['curves']
    for m in label['elements']:
        m['curves'] = curves
    els = label['elements']
    if not els:
        return
    # extents along the line, relative to the element's anchor
    metrics = []
    for m in els:
        if m['kind'] == 'Dot':
            ext = (m['pos'][0] - m['r'], m['pos'][0] + m['r'])
        else:
            font = get_font(m['face'], m['bold'], m['italic'], m['size'])
            wt = font.getlength(m['text'])
            sh = {'left': 0.0, 'center': -wt / 2.0, 'right': -wt}.get(m['halign'], 0.0)
            ext = (m['pos'][0] + sh, m['pos'][0] + sh + wt)
        metrics.append((m, ext))
    if label['alt']:
        items = [[mm] for mm, _ in metrics]
        item_ext = [(e[0], e[1]) for _, e in metrics]
    else:
        items = [[mm for mm, _ in metrics]]
        item_ext = [(min(e[0] for _, e in metrics), max(e[1] for _, e in metrics))]
    for part in lines_of(merged):
        if part.length <= 0:
            continue
        T = part.length
        tm = dir_at(part, T / 2.0)
        if tm[0] < 0:
            part = LineString(list(part.coords)[::-1])
        seq = []
        if not label['alt']:
            L = item_ext[0][1] - item_ext[0][0]
            if L > T:
                continue
            n = max(1, int(math.floor((T + gap) / (L + gap)))) if L + gap > 0 else 1
            total = n * L + (n - 1) * gap
            start = (T - total) / 2.0
            for j in range(n):
                seq.append((0, start + j * (L + gap)))
        else:
            lens = [e[1] - e[0] for e in item_ext]
            k = len(items)
            total, j = 0.0, 0
            while j < 100000:
                L = lens[j % k]
                add = L if j == 0 else gap + L
                if total + add > T:
                    break
                total += add
                j += 1
            if j == 0:
                continue
            pos = (T - total) / 2.0
            for j in range(j):
                i = j % k
                seq.append((i, pos))
                pos += lens[i] + gap
        for i, b in seq:
            o = b - item_ext[i][0]
            ops, pts = label_ops(part, o, items[i])
            if not pts:
                continue
            fpx = max([m['size'] for m in els if m['kind'] == 'Text'] or [8])
            xs = [p[0] for p in pts]
            ys = [p[1] for p in pts]
            box = (min(xs) - fpx / 2, min(ys) - fpx / 2, max(xs) + fpx / 2, max(ys) + fpx / 2)
            if any(not (box[2] < o2[0] or box[0] > o2[2] or box[3] < o2[1] or box[1] > o2[3])
                   for o2 in occupied):
                continue
            occupied.append(box)
            run_label_ops(canvas, ops, W, H)


# --------------------------------------------------------------- coverage

def load_asc(path):
    with open(path, encoding='ascii') as f:
        hdr = {}
        for _ in range(6):
            k, v = f.readline().split()
            hdr[k.lower()] = float(v)
        data = np.array(f.read().split(), dtype=np.float64)
    nc, nr = int(hdr['ncols']), int(hdr['nrows'])
    return {'ncols': nc, 'nrows': nr, 'xll': hdr['xllcorner'], 'yll': hdr['yllcorner'],
            'cell': hdr['cellsize'], 'nodata': hdr['nodata_value']}, data.reshape(nr, nc)


def colormap(vals, xp, cc):
    n = len(xp)
    idx = np.searchsorted(xp, vals, side='right') - 1
    ic = np.clip(idx, 0, n - 1)
    nx = np.clip(idx + 1, 0, n - 1)
    x0, x1 = xp[ic], xp[nx]
    den = x1 - x0
    t = np.where(den > 0, (vals - x0) / np.where(den > 0, den, 1.0), 0.0)
    t = np.clip(t, 0, 1)
    t = np.where((idx < 0) | (idx >= n - 1), 0.0, t)
    return cc[ic] + (cc[nx] - cc[ic]) * t[:, None]


def draw_coverage(canvas, u, W, H, affine_res):
    xmin, ymax, res = affine_res
    cov = u['cov']
    hdr, data = cov['hdr'], cov['data']
    if cov['band'] != cov['sc']:
        return
    xs = xmin + (np.arange(W) + 0.5) * res
    ys = ymax - (np.arange(H) + 0.5) * res
    col = np.floor((xs - hdr['xll']) / hdr['cell']).astype(int)
    ytop = hdr['yll'] + hdr['nrows'] * hdr['cell']
    row = np.floor((ytop - ys) / hdr['cell']).astype(int)
    cv = (col >= 0) & (col < hdr['ncols'])
    rv = (row >= 0) & (row < hdr['nrows'])
    vals = data[np.ix_(np.clip(row, 0, hdr['nrows'] - 1), np.clip(col, 0, hdr['ncols'] - 1))]
    valid = rv[:, None] & cv[None, :] & (vals != hdr['nodata']) & np.isfinite(vals)
    xp = np.array([float(p[0]) for p in cov['cm']])
    cc = np.array([to_color(p[1]) for p in cov['cm']], dtype=np.float32)
    colors = colormap(vals.ravel().astype(np.float64), xp, cc).reshape(H, W, 3)
    alpha = valid.astype(np.float32) * u['S']['opacity']
    canvas *= (1 - alpha[..., None])
    canvas += colors * alpha[..., None]


# ------------------------------------------------------------- the case

def line_geoms(g):
    return lines_of(g)


def render_case(case):
    WARN.clear()
    _FONTS.clear()
    _GLYPHS.clear()
    cdir = os.path.join(CASES, case)
    style = json.load(open(os.path.join(cdir, 'style.cs.json'), encoding='utf-8'))
    view = json.load(open(os.path.join(cdir, 'view-1.json'), encoding='utf-8'))
    W, H = int(view['width']), int(view['height'])
    xmin, ymin, xmax, ymax = view['bbox']
    res = (xmax - xmin) / W
    if abs((ymax - ymin) / H - res) > 1e-9:
        warn('non-square pixels in view')
    affine = [1 / res, 0, 0, -1 / res, -xmin / res, ymax / res]
    rules = style['stylingRules']
    annotate(rules)
    text = json.dumps(style)
    uses_viz = '"viz.pass"' in text
    uses_feat = '"feature.pass"' in text
    VIZ = range(-2, 16) if uses_viz else [0]
    FEAT = range(-2, 4) if uses_feat else [0]
    canvas = np.ones((H, W, 3), dtype=np.float32)

    units = []
    for li, lid in enumerate(view['layers']):
        gj = os.path.join(cdir, lid + '.geojson')
        if os.path.exists(gj):
            d = json.load(open(gj, encoding='utf-8'))
            for f in d['features']:
                g = f.get('geometry')
                if not g:
                    continue
                geom = affinity.affine_transform(shape(g), affine)
                props = f.get('properties') or {}
                for v in VIZ:
                    for p in FEAT:
                        ctx = {'props': props, 'layer': lid, 'ltype': 'vector', 'viz': v, 'feat': p}
                        flags = {'V': False, 'P': False}
                        st = apply_rules(rules, ctx, {}, flags)
                        if v != 0 and not flags['V']:
                            continue
                        if p != 0 and not flags['P']:
                            continue
                        S = resolve(st, ctx)
                        if not S['visible']:
                            continue
                        units.append({'v': v, 'z': S['z'], 'p': p, 'li': li, 'kind': 'vector',
                                      'geom': geom, 'S': S})
        for asc in sorted(glob.glob(os.path.join(cdir, lid + '.*.asc'))):
            band = os.path.basename(asc)[len(lid) + 1:-4]
            hdr, data = load_asc(asc)
            ctx = {'props': {}, 'layer': lid, 'ltype': 'coverage', 'viz': 0, 'feat': 0}
            st = apply_rules(rules, ctx, {}, {'V': False, 'P': False})
            S = resolve(st, ctx)
            if not S['visible']:
                continue
            sc = st.get('singleChannel')
            scname = sc['property'] if isinstance(sc, dict) and 'property' in sc else None
            if scname is None:
                warn('coverage singleChannel not a property: not implemented')
            cm = eval_expr(st.get('colorMap'), ctx) or []
            units.append({'v': 0, 'z': S['z'], 'p': 0, 'li': li, 'kind': 'coverage',
                          'S': S, 'cov': {'hdr': hdr, 'data': data, 'band': band,
                                          'sc': scname, 'cm': cm}})

    groups = OrderedDict()
    for u in sorted(units, key=lambda u: (u['v'], u['z'])):
        groups.setdefault((u['v'], u['z']), []).append(u)

    for key in sorted(groups):
        us = groups[key]
        for p in sorted(set(u['p'] for u in us)):
            ups = sorted([u for u in us if u['p'] == p], key=lambda u: u['li'])
            for u in ups:
                if u['kind'] == 'coverage':
                    draw_coverage(canvas, u, W, H, (xmin, ymax, res))
            for u in ups:
                if u['kind'] == 'vector' and u['S']['fill'] is not None:
                    draw_fill(canvas, u, W, H)
            for u in ups:
                if u['kind'] == 'vector':
                    draw_casing(canvas, u, W, H)
            for u in ups:
                if u['kind'] == 'vector':
                    draw_stroke(canvas, u, W, H)
            for u in ups:
                if u['kind'] == 'vector':
                    draw_markers(canvas, u, W, H)

    # labels: a separate pass on top of all styled features
    lab = OrderedDict()
    for u in sorted([u for u in units if u['kind'] == 'vector' and u['S']['label'] is not None],
                    key=lambda u: (u['v'], u['z'], u['li'])):
        L = u['S']['label']
        k = (u['li'], L['texts'])
        lab.setdefault(k, {'lines': [], 'label': L})['lines'] += line_geoms(u['geom'])
    occupied = []
    for k, item in lab.items():
        merged = linemerge(item['lines']) if item['lines'] else None
        if merged is None:
            continue
        draw_label_line(canvas, merged, item['label'], occupied, W, H)

    arr = np.clip(canvas * 255.0 + 0.5, 0, 255).astype(np.uint8)
    out = os.path.join(OUT, case + '-1.png')
    Image.fromarray(arr, 'RGB').save(out)
    return out, W, H, WARN[:]


def draw_fill(canvas, u, W, H):
    S = u['S']
    F = S['fill']
    g = u['geom']
    reg = region_of(g, W, H)
    if reg is None or not polys_of(g):
        return
    cov = rasterize(g, reg)
    pat = fill_pattern(F, reg)
    if pat is not None:
        cov = cov * pat
    composite(canvas, reg, cov * F['opacity'] * S['opacity'], F['color'])


def draw_casing(canvas, u, W, H):
    S = u['S']
    st = S['stroke']
    if st is None or st['casing'] is None or st['casing']['width'] <= 0:
        return
    lines = line_geoms(u['geom'])
    if not lines:
        return
    c = st['casing']
    g = stroke_geom(lines, st['width'] / 2.0 + c['width'], c['cap'])
    if g is not None:
        draw_geom(canvas, g, c['color'], c['opacity'] * S['opacity'], W, H)


def draw_stroke(canvas, u, W, H):
    S = u['S']
    st = S['stroke']
    if st is None or st['width'] <= 0:
        return
    lines = line_geoms(u['geom'])
    if not lines:
        return
    g = stroke_geom(lines, st['width'] / 2.0, st['cap'], st['dash'], st['dash_offset'])
    if g is not None:
        draw_geom(canvas, g, st['color'], st['opacity'] * S['opacity'], W, H)


def draw_markers(canvas, u, W, H):
    S = u['S']
    M = S['marker']
    if not M:
        return
    g = u['geom']
    pts = []
    if isinstance(g, Point):
        pts = [(g.x, g.y)]
    elif g.geom_type in ('LineString', 'MultiLineString'):
        for ln in lines_of(g):
            pts += list(ln.coords)
    elif g.geom_type in ('Polygon', 'MultiPolygon'):
        c = g.centroid
        pts = [(c.x, c.y)]
    for m in M:
        for x, y in pts:
            geom = Point(x + m['pos'][0], y + m['pos'][1]).buffer(m['r'], quad_segs=8)
            draw_geom(canvas, geom, m['color'], S['opacity'], W, H)


if __name__ == '__main__':
    cases = sys.argv[1:] or sorted(os.path.basename(p) for p in glob.glob(os.path.join(CASES, 'case-*')))
    for c in cases:
        out, w, h, warns = render_case(c)
        print(c, out, '%dx%d' % (w, h), 'warnings:', warns if warns else 'none', flush=True)
