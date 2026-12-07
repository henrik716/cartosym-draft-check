"""Renderer written from the CartoSym Part 1 draft text only.

Usage: python render.py <case-folder-name> [...]    (default: all cases)
"""
import json, math, os, sys, copy, re
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from shapely.geometry import (shape, Point, LineString, Polygon, MultiPolygon, MultiLineString,
                              MultiPoint, box)
from shapely.ops import linemerge, substring, unary_union
from shapely import affinity

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CASES = os.path.join(ROOT, 'cases')
OUT = os.path.join(ROOT, 'out')

# ---------------------------------------------------------------- colors
NAMED = {
    'black': (0, 0, 0), 'white': (255, 255, 255), 'red': (255, 0, 0), 'green': (0, 128, 0),
    'blue': (0, 0, 255), 'yellow': (255, 255, 0), 'gray': (128, 128, 128), 'grey': (128, 128, 128),
    'orange': (255, 165, 0), 'silver': (192, 192, 192), 'lime': (0, 255, 0),
}


def parse_color(c, env=None):
    if c is None:
        return (0, 0, 0)
    if isinstance(c, dict):
        if 'op' in c or 'property' in c or 'sysId' in c:
            return parse_color(ev(c, env))
        return (c.get('r', 0), c.get('g', 0), c.get('b', 0))
    if isinstance(c, (list, tuple)):
        return tuple(float(x) for x in c[:3])
    if isinstance(c, str):
        if c.startswith('#'):
            return tuple(int(c[i:i + 2], 16) for i in (1, 3, 5))
        k = c.lower()
        if k in NAMED:
            return NAMED[k]
        return (0, 0, 0)
    return (0, 0, 0)


# ---------------------------------------------------------------- expressions
def tvl_and(a, b):
    if a is False or b is False:
        return False
    if a is None or b is None:
        return None
    return True


def tvl_or(a, b):
    if a is True or b is True:
        return True
    if a is None or b is None:
        return None
    return False


def to_text(v):
    if v is None:
        return ''
    if isinstance(v, bool):
        return 'true' if v else 'false'
    if isinstance(v, float) and v == int(v):
        return str(int(v))
    return str(v)


def cmp(op, a, b):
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
        if op == '>=':
            return a >= b
    except TypeError:
        return None


def ev(x, env):
    """Evaluate a CartoSym-JSON expression. env: dict with 'props' and 'sys'."""
    if isinstance(x, dict):
        if 'op' in x:
            op = x['op']
            args = x.get('args', [])
            if op == 'and':
                r = True
                for a in args:
                    r = tvl_and(r, ev(a, env))
                return r
            if op == 'or':
                r = False
                for a in args:
                    r = tvl_or(r, ev(a, env))
                return r
            if op == 'not':
                v = ev(args[0], env)
                return None if v is None else (not v)
            if op in ('=', '<>', '<', '>', '<=', '>='):
                return cmp(op, ev(args[0], env), ev(args[1], env))
            if op == 'isNull':
                return ev(args[0], env) is None
            if op == 'in':
                v = ev(args[0], env)
                lst = ev(args[1], env) if not isinstance(args[1], list) else [ev(a, env) for a in args[1]]
                if not lst:
                    return False
                if v is None:
                    return None
                if v in lst:
                    return True
                return None if None in lst else False
            if op == 'between':
                v, lo, hi = [ev(a, env) for a in args[:3]]
                if v is None or lo is None or hi is None:
                    return None
                return lo <= v <= hi
            if op == '?:':
                c = ev(args[0], env)
                return ev(args[1], env) if c is True else ev(args[2], env)
            if op in ('+', '-', '*', '/', '%', 'div'):
                vals = [ev(a, env) for a in args]
                if any(v is None for v in vals):
                    return None
                if len(vals) == 1:
                    return -vals[0] if op == '-' else vals[0]
                a, b = vals[0], vals[1]
                if op == '+':
                    return a + b
                if op == '-':
                    return a - b
                if op == '*':
                    return a * b
                if b == 0:
                    return None
                if op == '/':
                    return a / b
                if op == 'div':
                    return int(a // b)
                return a % b
            if op == 'concatenate':
                vals = [ev(a, env) for a in args]
                return ''.join(to_text(v) for v in vals)
            raise NotImplementedError('op ' + op)
        if 'property' in x:
            p = env['props']
            return p.get(x['property'])
        if 'sysId' in x:
            return env['sys'].get(x['sysId'])
        return x
    return x


def refs(x, name):
    """does expression x reference system identifier name?"""
    if isinstance(x, dict):
        if x.get('sysId') == name:
            return True
        return any(refs(v, name) for v in x.values())
    if isinstance(x, list):
        return any(refs(v, name) for v in x)
    return False


def collect_literals(x, name, out):
    """collect integer literals compared against sysId name (feature.pass)."""
    if isinstance(x, dict):
        if 'op' in x and x['op'] in ('=', '<>', '<', '>', '<=', '>=', 'in', 'between'):
            args = x['args']
            if any(isinstance(a, dict) and a.get('sysId') == name for a in args):
                for a in args:
                    if isinstance(a, (int, float)) and not isinstance(a, bool):
                        out.add(int(a))
        for v in x.values():
            collect_literals(v, name, out)
    elif isinstance(x, list):
        for v in x:
            collect_literals(v, name, out)


# ---------------------------------------------------------------- cascade
def merge_sym(base, new):
    res = dict(base)
    for k, v in new.items():
        if isinstance(v, dict) and v.get('alter') and isinstance(res.get(k), dict):
            res[k] = merge_obj(res[k], v)
        elif isinstance(v, dict) and v.get('alter'):
            res[k] = {kk: vv for kk, vv in v.items() if kk != 'alter'}
        else:
            res[k] = v
    return res


def merge_obj(a, b):
    r = dict(a)
    for k, v in b.items():
        if k == 'alter':
            continue
        if isinstance(v, dict) and v.get('alter') and isinstance(r.get(k), dict):
            r[k] = merge_obj(r[k], v)
        elif isinstance(v, list) and v and all(isinstance(e, dict) and 'index' in e and 'value' in e for e in v) \
                and isinstance(r.get(k), list):
            lst = list(r[k])
            for e in v:
                lst[e['index']] = merge_obj(lst[e['index']], e['value']) if isinstance(e['value'], dict) and e['value'].get('alter') else e['value']
            r[k] = lst
        else:
            r[k] = v
    return r


def resolve(rules, env):
    """apply rules in order; returns (symbolizer dict, flags)"""
    sym = {}
    flags = {'viz': False, 'feat': False}

    def walk(rs, inherited_dep):
        nonlocal sym
        for r in rs:
            sel = r.get('selector')
            if sel is not None:
                ok = ev(sel, env) is True
            else:
                ok = True
            if not ok:
                continue
            dep_v = inherited_dep[0] or (sel is not None and refs(sel, 'viz.pass'))
            dep_f = inherited_dep[1] or (sel is not None and refs(sel, 'feature.pass'))
            if dep_v:
                flags['viz'] = True
            if dep_f:
                flags['feat'] = True
            if r.get('symbolizer'):
                sym = merge_sym(sym, r['symbolizer'])
            if r.get('nestedRules'):
                walk(r['nestedRules'], (dep_v, dep_f))
    walk(rules, (False, False))
    return sym, flags


# ---------------------------------------------------------------- context
class Ctx:
    pass


def unit_px(v, ctx, env=None, em=None):
    """convert a uom-qualified number to pixels."""
    if v is None:
        return 0.0
    if isinstance(v, dict) and not ('op' in v or 'property' in v or 'sysId' in v):
        (u, val), = v.items()
        val = ev(val, env) if env else val
        if val is None:
            return 0.0
        val = float(val)
        mm = ctx.px_mm
        if u == 'px':
            return val
        if u == 'mm':
            return val / mm
        if u == 'cm':
            return val * 10 / mm
        if u == 'inch':
            return val * 25.4 / mm
        if u == 'pt':
            return val * 25.4 / 72 / mm
        if u == 'em':
            return val * (em if em else 12 * 25.4 / 72 / mm)
        if u == 'm':
            return val / ctx.mpp
        if u == 'ft':
            return val * 0.3048 / ctx.mpp
        if u == 'pc':
            return val  # caller handles percentages
        return val
    val = ev(v, env) if env else v
    if val is None:
        return 0.0
    return float(val)


# ---------------------------------------------------------------- raster helpers
class Canvas:
    def __init__(self, w, h):
        self.w, self.h = w, h
        self.a = np.ones((h, w, 3), np.float32)  # white

    def paint(self, cov, x0, y0, color, alpha=1.0):
        """cov: float array (h,w) of coverage 0..1 placed at (x0,y0); color 0..255 tuple; alpha scalar or array."""
        h, w = cov.shape
        xa, ya = max(x0, 0), max(y0, 0)
        xb, yb = min(x0 + w, self.w), min(y0 + h, self.h)
        if xb <= xa or yb <= ya:
            return
        c = cov[ya - y0:yb - y0, xa - x0:xb - x0]
        al = c * (alpha[ya - y0:yb - y0, xa - x0:xb - x0] if isinstance(alpha, np.ndarray) else alpha)
        col = np.array(color, np.float32) / 255.0
        reg = self.a[ya:yb, xa:xb]
        if col.ndim == 3:
            colr = col[ya - y0:yb - y0, xa - x0:xb - x0]
        else:
            colr = col
        reg[:] = reg * (1 - al[..., None]) + colr * al[..., None]

    def image(self):
        return Image.fromarray(np.clip(self.a * 255 + 0.5, 0, 255).astype(np.uint8), 'RGB')


def poly_parts(g):
    if g.is_empty:
        return []
    if g.geom_type == 'Polygon':
        return [g]
    if g.geom_type in ('MultiPolygon', 'GeometryCollection'):
        out = []
        for p in g.geoms:
            out += poly_parts(p)
        return out
    return []


def rasterize(g, W, H):
    """coverage mask of a polygonal shapely geometry in pixel coordinates. returns (cov, x0, y0) or None"""
    parts = poly_parts(g)
    if not parts:
        return None
    minx, miny, maxx, maxy = g.bounds
    x0, y0 = max(int(math.floor(minx)), 0), max(int(math.floor(miny)), 0)
    x1, y1 = min(int(math.ceil(maxx)), W), min(int(math.ceil(maxy)), H)
    w, h = x1 - x0, y1 - y0
    if w <= 0 or h <= 0:
        return None
    S = 8 if w * h <= 250000 else 4
    im = Image.new('L', (w * S, h * S), 0)
    d = ImageDraw.Draw(im)

    def tr(coords):
        return [((x - x0) * S - 0.5, (y - y0) * S - 0.5) for x, y in coords]
    for p in parts:
        d.polygon(tr(p.exterior.coords), fill=255)
        for r in p.interiors:
            d.polygon(tr(r.coords), fill=0)
    cov = np.asarray(im.resize((w, h), Image.BOX), np.float32) / 255.0
    return cov, x0, y0


# ---------------------------------------------------------------- stroke geometry
CAPS = {'round': 1, 'butt': 2, 'flat': 2, 'square': 3}


def dash_lines(line, pattern, offset):
    L = line.length
    if L == 0 or not pattern:
        return [line]
    pat = list(pattern)
    if len(pat) % 2:
        pat = pat * 2
    tot = sum(pat)
    if tot <= 0:
        return [line]
    # starting state from offset
    off = offset % tot
    idx = 0
    while off >= pat[idx]:
        off -= pat[idx]
        idx = (idx + 1) % len(pat)
    pos = 0.0
    remain = pat[idx] - off
    on = (idx % 2 == 0)
    out = []
    while pos < L:
        end = min(pos + remain, L)
        if on and end > pos:
            out.append(substring(line, pos, end))
        pos = end
        idx = (idx + 1) % len(pat)
        remain = pat[idx]
        on = (idx % 2 == 0)
        if remain <= 0:
            remain = 1e-6
    return out


def boundary_lines(g):
    """list of LineStrings of a pixel-space geometry"""
    t = g.geom_type
    if t == 'LineString':
        return [g]
    if t == 'MultiLineString':
        return list(g.geoms)
    if t == 'Polygon':
        return [LineString(g.exterior.coords)] + [LineString(r.coords) for r in g.interiors]
    if t == 'MultiPolygon':
        out = []
        for p in g.geoms:
            out += boundary_lines(p)
        return out
    return []


def stroke_geom(g, width, cap, dashes=None, offset=0.0):
    if width <= 0:
        return None
    lines = boundary_lines(g)
    if not lines:
        return None
    pieces = []
    for ln in lines:
        if dashes:
            pieces += dash_lines(ln, dashes, offset)
        else:
            pieces.append(ln)
    if not pieces:
        return None
    geoms = []
    for p in pieces:
        if p.length == 0:
            continue
        geoms.append(p.buffer(width / 2.0, cap_style=CAPS.get(cap, 1), join_style=1, quad_segs=8))
    if not geoms:
        return None
    return unary_union(geoms)


# ---------------------------------------------------------------- fonts
FONTDIR = 'C:/Windows/Fonts/'
FONT_FILES = {
    'arial': ('arial.ttf', 'arialbd.ttf', 'ariali.ttf', 'arialbi.ttf'),
    'times new roman': ('times.ttf', 'timesbd.ttf', 'timesi.ttf', 'timesbi.ttf'),
    'courier new': ('cour.ttf', 'courbd.ttf', 'couri.ttf', 'courbi.ttf'),
    'verdana': ('verdana.ttf', 'verdanab.ttf', 'verdanai.ttf', 'verdanaz.ttf'),
}
_font_cache = {}


def get_font(face, bold, italic, size_px):
    fam = FONT_FILES.get((face or 'arial').lower(), FONT_FILES['arial'])
    f = fam[(1 if bold else 0) + (2 if italic else 0)]
    key = (f, round(size_px, 3))
    if key not in _font_cache:
        _font_cache[key] = ImageFont.truetype(FONTDIR + f, size_px)
    return _font_cache[key]


# ---------------------------------------------------------------- data
def load_layers(case_dir, names):
    layers = []
    for n in names:
        gj = os.path.join(case_dir, n + '.geojson')
        if os.path.exists(gj):
            d = json.load(open(gj, encoding='utf-8'))
            feats = [(shape(f['geometry']), f.get('properties') or {}) for f in d['features']]
            layers.append({'id': n, 'type': 'vector', 'features': feats})
            continue
        bands = {}
        for fn in os.listdir(case_dir):
            if fn.startswith(n + '.') and fn.endswith('.asc'):
                band = fn[len(n) + 1:-4]
                with open(os.path.join(case_dir, fn)) as fh:
                    hdr = {}
                    for _ in range(6):
                        k, v = fh.readline().split()
                        hdr[k.lower()] = float(v)
                    arr = np.array(fh.read().split(), dtype=np.float64).reshape(int(hdr['nrows']), int(hdr['ncols']))
                bands[band] = (hdr, arr)
        layers.append({'id': n, 'type': 'coverage', 'bands': bands})
    return layers


# ---------------------------------------------------------------- the renderer
def render_case(name):
    cdir = os.path.join(CASES, name)
    style = json.load(open(os.path.join(cdir, 'style.cs.json'), encoding='utf-8'))
    view = json.load(open(os.path.join(cdir, 'view-1.json')))
    rules = style.get('stylingRules', [])
    W, H = view['width'], view['height']
    minx, miny, maxx, maxy = view['bbox']
    ctx = Ctx()
    ctx.px_mm = view['pixelSize_mm']
    ctx.mpp = view['scaleDenominator'] * view['pixelSize_mm'] / 1000.0
    sx, sy = W / (maxx - minx), H / (maxy - miny)
    aff = [sx, 0, 0, -sy, -minx * sx, maxy * sy]
    sd = view['scaleDenominator']
    layers = load_layers(cdir, view['layers'])
    canvas = Canvas(W, H)

    uses_viz = any(refs(r, 'viz.pass') for r in rules)
    fp_vals = {0}
    for r in rules:
        collect_literals(r, 'feature.pass', fp_vals)
    uses_fp = any(refs(r, 'feature.pass') for r in rules)
    viz_passes = range(-16, 64) if uses_viz else [0]
    feat_passes = sorted(fp_vals) if uses_fp else [0]

    items = []   # (sortkey, kind, payload)
    labels = []  # collected label specs

    def base_sys(layer, p, fp):
        return {'viz.sd': sd, 'viz.pass': p, 'dataLayer.id': layer['id'], 'dataLayer.type': layer['type'],
                'feature.pass': fp, 'viz.date': view['visualization']['date'],
                'viz.timeInterval': view['visualization']['timeInterval']}

    for li, layer in enumerate(layers):
        if layer['type'] == 'vector':
            gdims = set()
            for g, _ in layer['features']:
                gdims.add({'Point': 0, 'MultiPoint': 0, 'LineString': 1, 'MultiLineString': 1,
                           'Polygon': 2, 'MultiPolygon': 2}[g.geom_type])
            for fi, (g, props) in enumerate(layer['features']):
                gpx = affinity.affine_transform(g, aff)
                if gpx.is_empty:
                    continue
                gdim = {'Point': 0, 'MultiPoint': 0, 'LineString': 1, 'MultiLineString': 1,
                        'Polygon': 2, 'MultiPolygon': 2}[g.geom_type]
                for p in viz_passes:
                    for fp in feat_passes:
                        sysd = base_sys(layer, p, fp)
                        sysd['feature.id'] = fi
                        sysd['feature.geometryDimension'] = gdim
                        sysd['dataLayer.featuresGeometryDimension'] = (list(gdims)[0] if len(gdims) == 1 else None)
                        env = {'props': props, 'sys': sysd}
                        sym, flags = resolve(rules, env)
                        if p != 0 and not flags['viz']:
                            continue
                        if fp != 0 and not flags['feat']:
                            continue
                        vis = sym.get('visibility', True)
                        vis = ev(vis, env)
                        if vis is None:
                            vis = False
                        if not vis:
                            continue
                        z = ev(sym.get('zOrder', 1), env)
                        z = 0 if z is None else int(z)
                        op = ev(sym.get('opacity', 1), env)
                        op = 0.0 if op is None else float(op)
                        for phase in ('fill', 'casing', 'stroke', 'center', 'marker'):
                            items.append(((p, z, ['fill', 'casing', 'stroke', 'center', 'marker'].index(phase),
                                           li, fi, fp), phase, (gpx, gdim, sym, op, env)))
                        if sym.get('label'):
                            labels.append((li, fi, p, fp, gpx, gdim, sym, op, env, props))
        else:
            for p in viz_passes:
                sysd = base_sys(layer, p, 0)
                env = {'props': {}, 'sys': sysd}
                sym, flags = resolve(rules, env)
                if p != 0 and not flags['viz']:
                    continue
                if not ev(sym.get('visibility', True), env):
                    continue
                z = ev(sym.get('zOrder', 1), env) or 0
                items.append(((p, int(z), 0, li, 0, 0), 'coverage', (layer, sym, float(ev(sym.get('opacity', 1), env) or 0), env)))

    items.sort(key=lambda t: t[0])

    rng = np.random.RandomState(12345)
    unif = rng.random_sample((H, W)).astype(np.float32)
    yy, xx = np.mgrid[0:H, 0:W]

    for key, phase, payload in items:
        if phase == 'coverage':
            draw_coverage(canvas, payload, view, W, H, ctx)
            continue
        gpx, gdim, sym, op, env = payload
        if phase == 'fill':
            if gdim < 2:
                continue
            fill = sym.get('fill')
            if fill is None:
                continue
            col = parse_color(fill.get('color', 'white'), env)
            fo = ev(fill.get('opacity', 1), env)
            fo = 1.0 if fo is None else float(fo)
            r = rasterize(gpx, W, H)
            if r is None:
                continue
            cov, x0, y0 = r
            h, w = cov.shape
            alpha = fo * op
            if fill.get('stipple') is not None:
                rows = fill['stipple']
                sub_y, sub_x = yy[y0:y0 + h, x0:x0 + w], xx[y0:y0 + h, x0:x0 + w]
                bits = np.zeros((h, w), np.float32)
                arr = np.array([int(v) for v in rows], dtype=np.uint64)
                rv = arr[sub_y % 32]
                bits = ((rv >> (31 - (sub_x % 32)).astype(np.uint64)) & np.uint64(1)).astype(np.float32)
                canvas.paint(cov * bits, x0, y0, col, alpha)
            elif fill.get('randomDots') is not None:
                dens = float(ev(fill['randomDots'].get('density', 0), env) or 0)
                dots = (unif[y0:y0 + h, x0:x0 + w] < dens).astype(np.float32)
                canvas.paint(cov * dots, x0, y0, col, alpha)
            elif fill.get('hatch') is not None:
                canvas.paint(cov * hatch_mask(fill['hatch'], ctx, env, x0, y0, w, h), x0, y0, col, alpha)
            else:
                canvas.paint(cov, x0, y0, col, alpha)
        elif phase in ('casing', 'stroke', 'center'):
            stroke = sym.get('stroke')
            if stroke is None:
                continue
            main_w = unit_px(stroke.get('width', {'px': 1}), ctx, env)
            main_cap = stroke.get('cap', 'round')
            dash = stroke.get('dashPattern')
            dashes = [unit_px(d, ctx, env) for d in dash] if dash else None
            doff = unit_px(stroke.get('dashOffset'), ctx, env) if stroke.get('dashOffset') is not None else 0.0
            if phase == 'stroke':
                width, color, o, cap = main_w, parse_color(stroke.get('color', 'black'), env), stroke.get('opacity', 1), main_cap
                dd = dashes
            else:
                sub = stroke.get(phase)
                if not sub:
                    continue
                cw = unit_px(sub.get('width', 0), ctx, env)
                if cw <= 0:
                    continue
                if phase == 'casing':
                    width = max(main_w, 0) + 2 * cw
                else:
                    width = cw
                color, o, cap = parse_color(sub.get('color', 'black'), env), sub.get('opacity', 1), sub.get('cap', main_cap)
                dd = None
            o = ev(o, env)
            o = 1.0 if o is None else float(o)
            if phase != 'stroke' and phase == 'casing' and main_w <= 0 and False:
                continue
            sg = stroke_geom(gpx, width, cap, dd, doff)
            if sg is None:
                continue
            r = rasterize(sg, W, H)
            if r is None:
                continue
            cov, x0, y0 = r
            canvas.paint(cov, x0, y0, color, o * op)
        elif phase == 'marker':
            marker = sym.get('marker', DEFAULT_MARKER)
            if marker is None:
                continue
            draw_marker(canvas, marker, gpx, gdim, op, env, ctx, sym, W, H)

    # labels last
    if labels:
        draw_labels(canvas, labels, ctx, W, H)

    os.makedirs(OUT, exist_ok=True)
    img = canvas.image()
    assert img.size == (W, H)
    img.save(os.path.join(OUT, name + '-1.png'))
    return img


DEFAULT_MARKER = {'elements': [{'type': 'Dot'}]}


def hatch_mask(h, ctx, env, x0, y0, w, hh):
    width = unit_px(h.get('width', {'px': 1}), ctx, env)
    dist = unit_px(h.get('distance', {'px': 10}), ctx, env)
    ang = math.radians(float(h.get('angle', 45)))
    # lines through the top left corner of the map, direction angle ccw as seen on the map
    yy, xx = np.mgrid[y0:y0 + hh, x0:x0 + w]
    px, py = xx + 0.5, yy + 0.5
    # normal of lines in screen coords: direction d=(cos a, -sin a) ; n=(sin a, cos a)
    nd = px * math.sin(ang) + py * math.cos(ang)
    dd = np.abs(((nd + dist / 2) % dist) - dist / 2)
    return np.clip(width / 2 + 0.5 - dd, 0, 1).astype(np.float32)


def draw_dot(canvas, c, size, color, alpha, W, H):
    if size <= 0:
        return
    r = rasterize(Point(c).buffer(size / 2.0, quad_segs=16), W, H)
    if r is None:
        return
    cov, x0, y0 = r
    canvas.paint(cov, x0, y0, color, alpha)


def marker_points(gpx, gdim):
    t = gpx.geom_type
    pts = []
    if t == 'Point':
        pts = [(gpx.x, gpx.y)]
    elif t == 'MultiPoint':
        pts = [(p.x, p.y) for p in gpx.geoms]
    elif t in ('LineString', 'MultiLineString'):
        for ln in boundary_lines(gpx):
            pts += list(ln.coords)
    elif t in ('Polygon', 'MultiPolygon'):
        c = gpx.centroid
        pts = [(c.x, c.y)]
    return pts


def draw_marker(canvas, marker, gpx, gdim, op, env, ctx, sym, W, H):
    els = marker.get('elements')
    if els is None:
        els = DEFAULT_MARKER['elements']
    pts = marker_points(gpx, gdim)
    for (px, py) in pts:
        for e in els:
            pos = e.get('position') or {}
            ox = unit_px(pos.get('x', 0), ctx, env) if pos else 0
            oy = unit_px(pos.get('y', 0), ctx, env) if pos else 0
            if e.get('type', 'Dot') == 'Dot':
                size = unit_px(e.get('size', {'px': 10}), ctx, env)
                col = parse_color(e.get('color', 'white'), env)
                eo = e.get('opacity', 1)
                draw_dot(canvas, (px + ox, py + oy), size, col, float(eo) * op, W, H)
            # Image and Text markers: not needed by the cases


# ---------------------------------------------------------------- coverage
def draw_coverage(canvas, payload, view, W, H, ctx):
    layer, sym, op, env = payload
    sc = sym.get('singleChannel')
    cmap = sym.get('colorMap')
    if sc is None or not cmap:
        return
    band = sc.get('property')
    hdr, arr = layer['bands'][band]
    cs = hdr['cellsize']
    nrows, ncols = arr.shape
    xll, yll = hdr['xllcorner'], hdr['yllcorner']
    nod = hdr.get('nodata_value', -9999)
    minx, miny, maxx, maxy = view['bbox']
    xs = np.array([float(e[0]) for e in cmap])
    cols = np.array([parse_color(e[1]) for e in cmap], np.float64)
    N = 3
    acc = np.zeros((H, W, 3))
    cnt = np.zeros((H, W))
    for i in range(N):
        for j in range(N):
            px = minx + (np.arange(W) + (i + 0.5) / N) * (maxx - minx) / W
            py = maxy - (np.arange(H) + (j + 0.5) / N) * (maxy - miny) / H
            c = np.floor((px - xll) / cs).astype(int)
            r = np.floor((yll + nrows * cs - py) / cs).astype(int)
            C, R = np.meshgrid(c, r)
            ok = (C >= 0) & (C < ncols) & (R >= 0) & (R < nrows)
            v = np.full((H, W), np.nan)
            v[ok] = arr[R[ok], C[ok]]
            ok &= (v != nod) & ~np.isnan(v)
            col = map_color(np.where(ok, v, 0.0), xs, cols)
            acc += col * ok[..., None]
            cnt += ok
    cov = cnt / (N * N)
    colavg = acc / np.maximum(cnt, 1)[..., None]
    reg = canvas.a
    al = (cov * op)[..., None]
    reg[:] = reg * (1 - al) + (colavg / 255.0) * al


def map_color(v, xs, cols):
    n = len(xs)
    idx = np.searchsorted(xs, v, side='right') - 1
    out = np.zeros(v.shape + (3,))
    lo = idx < 0
    hi = idx >= n - 1
    mid = ~lo & ~hi
    out[lo] = cols[0]
    out[hi] = cols[-1]
    i = idx[mid]
    t = (v[mid] - xs[i]) / (xs[i + 1] - xs[i])
    out[mid] = cols[i] * (1 - t)[:, None] + cols[i + 1] * t[:, None]
    return out


# ---------------------------------------------------------------- labels
def font_for(text_el, label, sym, ctx, env):
    base = {'size': {'pt': 12}}
    for f in (sym.get('font'), label.get('font'), text_el.get('font')):
        if isinstance(f, dict):
            for k, v in f.items():
                if k != 'alter':
                    base[k] = v
    size = unit_px(base.get('size', {'pt': 12}), ctx, env)
    face = ev(base.get('face', 'Arial'), env)
    bold = bool(ev(base.get('bold', False), env))
    italic = bool(ev(base.get('italic', False), env))
    return {'face': face, 'bold': bold, 'italic': italic, 'size': size,
            'color': parse_color(base.get('color', 'black'), env), 'opacity': float(base.get('opacity', 1)),
            'outline': base.get('outline')}


S_LAB = 4
MAX_BEND = 0.30   # radians between the tangents of two successive glyphs


class PathPos:
    """position / tangent along a polyline in reading direction"""
    def __init__(self, line):
        self.line = line
        self.L = line.length

    def pt(self, s):
        s = min(max(s, 0), self.L)
        p = self.line.interpolate(s)
        return p.x, p.y

    def tang(self, s, half=1.0):
        a = self.pt(s - half)
        b = self.pt(s + half)
        return math.atan2(b[1] - a[1], b[0] - a[0])


def text_metrics(el, label, sym, ctx, env):
    f = font_for(el, label, sym, ctx, env)
    fnt = get_font(f['face'], f['bold'], f['italic'], f['size'] * S_LAB)
    txt = to_text(ev(el.get('text', ''), env))
    adv = [fnt.getlength(ch) / S_LAB for ch in txt]
    asc, desc = fnt.getmetrics()
    return f, fnt, txt, adv, asc / S_LAB, desc / S_LAB


def align_of(el):
    a = el.get('alignment') or ['left', 'top']
    if isinstance(a, dict):
        return a.get('horizontal', 'left'), a.get('vertical', 'top')
    return a[0], a[1]


def element_extent(el, label, sym, ctx, env):
    """extent along the reading direction relative to the element's origin: (xmin, xmax)"""
    pos = el.get('position') or {}
    ox = unit_px(pos.get('x', 0), ctx, env) if pos else 0.0
    if el.get('type', 'Dot') == 'Text':
        f, fnt, txt, adv, asc, desc = text_metrics(el, label, sym, ctx, env)
        ln = sum(adv)
        h, v = align_of(el)
        x0 = {'left': 0, 'center': -ln / 2, 'right': -ln}[h]
        return ox + x0, ox + x0 + ln
    else:
        size = unit_px(el.get('size', {'px': 10}), ctx, env)
        return ox - size / 2, ox + size / 2


def draw_labels(canvas, labels, ctx, W, H):
    # group line features by (layer, label text signature) and join before placing
    placed = []   # list of (polygon, content_key, priority)
    jobs = []
    groups = {}
    for (li, fi, p, fp, gpx, gdim, sym, op, env, props) in labels:
        label = sym['label']
        els = label.get('elements') or []
        if not els:
            continue
        sig = tuple(to_text(ev(e.get('text'), env)) if e.get('type') == 'Text' else e.get('type', 'Dot') for e in els)
        pr = ev((label.get('placement') or {}).get('priority', 0), env) or 0
        key = (li, sig, id(label))
        groups.setdefault(key, []).append((gpx, gdim, sym, op, env, pr))
    order = sorted(groups.items(), key=lambda kv: -kv[1][0][5])
    for key, members in order:
        gpx0, gdim, sym, op, env, pr = members[0]
        label = sym['label']
        els = label['elements']
        pl = label.get('placement') or {}
        if gdim == 1:
            lines = []
            for m in members:
                lines += boundary_lines(m[0])
            merged = linemerge(lines) if len(lines) > 1 else lines[0]
            mlines = list(merged.geoms) if merged.geom_type == 'MultiLineString' else [merged]
            clipbox = box(0, 0, W, H)
            pieces = []
            for ml in mlines:
                c = ml.intersection(clipbox)
                if c.is_empty:
                    continue
                if c.geom_type == 'LineString':
                    pieces.append(c)
                elif c.geom_type in ('MultiLineString', 'GeometryCollection'):
                    pieces += [g for g in c.geoms if g.geom_type == 'LineString']
            for pc in pieces:
                place_on_line(canvas, pc, label, pl, sym, op, env, ctx, placed, key, W, H)
        else:
            for m in members:
                g = m[0]
                pt = g.centroid if gdim == 2 else g
                pts = [(pt.x, pt.y)] if g.geom_type in ('Point', 'Polygon', 'MultiPolygon') else []
                for (x, y) in pts:
                    place_at_point(canvas, (x, y), label, sym, op, env, ctx, placed, key, W, H)


def element_polys_and_draw(canvas, els, origin_fn, label, sym, op, env, ctx, W, H, draw):
    """compute collision polygon and optionally draw. origin_fn(el, adv_list or None) gives geometry."""
    pass


def place_group(canvas, els, label, sym, op, env, ctx, mapper, placed, key, W, H, x_shift_for, pl_min=0):
    """mapper(x, y) -> (px,py, angle) position along the label reading frame; returns True if placed."""
    return False


def build_label_geometry(els, label, sym, env, ctx, frame, shift, curves):
    """frame: object with .at(x) -> (px,py,angle) for reading-frame coordinate x (along), and normal offset y handled by caller.
    returns list of draw-commands and a collision polygon."""
    cmds = []
    polys = []
    for el in els:
        pos = el.get('position') or {}
        ox = unit_px(pos.get('x', 0), ctx, env) if pos else 0.0
        oy = unit_px(pos.get('y', 0), ctx, env) if pos else 0.0
        t = el.get('type', 'Dot')
        if t == 'Dot':
            size = unit_px(el.get('size', {'px': 10}), ctx, env)
            if size <= 0:
                continue
            px, py, ang = frame(shift + ox)
            nx, ny = -math.sin(ang), math.cos(ang)
            cx, cy = px + nx * oy, py + ny * oy
            cmds.append(('dot', (cx, cy), size, parse_color(el.get('color', 'white'), env), float(el.get('opacity', 1)) * (1.0)))
            polys.append(Point(cx, cy).buffer(size / 2))
        elif t == 'Text':
            f, fnt, txt, adv, asc, desc = text_metrics(el, label, sym, ctx, env)
            ln = sum(adv)
            h, v = align_of(el)
            x_start = shift + ox + {'left': 0, 'center': -ln / 2, 'right': -ln}[h]
            base_off = {'top': asc, 'middle': (asc - desc) / 2, 'bottom': -desc}[v] + oy
            glyphs = []
            s = x_start
            if not curves:
                # straight along the tangent at the middle of the text
                mx = x_start + ln / 2
                pxm, pym, angm = frame(mx)
            for ch, a in zip(txt, adv):
                if curves:
                    gx, gy, ang = frame(s + a / 2)
                    # tangent from chord over the glyph
                    p0 = frame(s)
                    p1 = frame(s + a)
                    ang = math.atan2(p1[1] - p0[1], p1[0] - p0[0]) if (p1[0], p1[1]) != (p0[0], p0[1]) else ang
                else:
                    gx = pxm + math.cos(angm) * (s + a / 2 - mx)
                    gy = pym + math.sin(angm) * (s + a / 2 - mx)
                    ang = angm
                nx, ny = -math.sin(ang), math.cos(ang)
                bx, by = gx + nx * base_off, gy + ny * base_off
                glyphs.append((ch, a, bx, by, ang))
                s += a
                # box of glyph: from baseline -asc to +desc
                dx, dy = math.cos(ang), math.sin(ang)
                corners = []
                for (u, w_) in ((-a / 2, -asc), (a / 2, -asc), (a / 2, desc), (-a / 2, desc)):
                    corners.append((bx + dx * u + nx * w_, by + dy * u + ny * w_))
                polys.append(Polygon(corners))
            for g in glyphs:
                an = (g[4] + math.pi) % (2 * math.pi) - math.pi
                if abs(an) > math.pi / 2 + 0.1:
                    return None, None   # would be upside down
            if curves and len(glyphs) > 1:
                for g1, g2 in zip(glyphs, glyphs[1:]):
                    d = (g2[4] - g1[4] + math.pi) % (2 * math.pi) - math.pi
                    if abs(d) > MAX_BEND:
                        return None, None
            cmds.append(('text', f, fnt, glyphs, asc, desc))
    if not polys:
        return None, None
    return cmds, unary_union(polys)


def draw_cmds(canvas, cmds, op, W, H):
    for c in cmds:
        if c[0] == 'dot':
            _, ctr, size, col, o = c
            draw_dot(canvas, ctr, size, col, o * op, W, H)
        else:
            _, f, fnt, glyphs, asc, desc = c
            outline = f['outline']
            S = S_LAB
            masks = []
            if outline:
                osz = float(outline.get('size', 0))
                om = np.zeros((H * S, W * S), np.uint8)
                glyph_mask(om, fnt, glyphs, asc, desc, S, int(round(osz * S)))
                ocov = np.asarray(Image.fromarray(om).resize((W, H), Image.BOX), np.float32) / 255.0
                canvas.paint(ocov, 0, 0, parse_color(outline.get('color', 'black')), float(outline.get('opacity', 1)))
            gm = np.zeros((H * S, W * S), np.uint8)
            glyph_mask(gm, fnt, glyphs, asc, desc, S, 0)
            gcov = np.asarray(Image.fromarray(gm).resize((W, H), Image.BOX), np.float32) / 255.0
            canvas.paint(gcov, 0, 0, f['color'], f['opacity'])


def glyph_mask(mask, fnt, glyphs, asc, desc, S, stroke):
    H, W = mask.shape
    m = int(stroke + 4)
    for ch, a, bx, by, ang in glyphs:
        if ch.isspace():
            continue
        gw = int(a * S + 2 * m + 8)
        gh = int((asc + desc) * S + 2 * m + 8)
        tmp = Image.new('L', (gw, gh), 0)
        d = ImageDraw.Draw(tmp)
        pivx, pivy = gw / 2.0, m + 4 + asc * S
        d.text((pivx - a * S / 2.0, pivy), ch, font=fnt, fill=255, anchor='ls', stroke_width=stroke, stroke_fill=255)
        deg = math.degrees(-ang)
        if abs(deg) > 1e-6:
            tmp = tmp.rotate(deg, resample=Image.BICUBIC, center=(pivx, pivy))
        arr = np.asarray(tmp)
        x = int(round(bx * S - pivx))
        y = int(round(by * S - pivy))
        xa, ya = max(x, 0), max(y, 0)
        xb, yb = min(x + gw, W), min(y + gh, H)
        if xb <= xa or yb <= ya:
            continue
        sub = arr[ya - y:yb - y, xa - x:xb - x]
        mask[ya:yb, xa:xb] = np.maximum(mask[ya:yb, xa:xb], sub)


def inside_canvas(poly, W, H):
    return box(0, 0, W, H).buffer(0.01).contains(poly)


def collides(poly, placed, key, min_gap):
    for (pp, pk) in placed:
        if poly.intersects(pp):
            return True
        if pk == key and min_gap > 0 and poly.distance(pp) < min_gap:
            return True
    return False


def place_at_point(canvas, xy, label, sym, op, env, ctx, placed, key, W, H):
    els = label['elements']
    ex = [element_extent(e, label, sym, ctx, env) for e in els]

    def frame(x):
        return xy[0] + x, xy[1], 0.0
    cmds, poly = build_label_geometry(els, label, sym, env, ctx, frame, 0.0, True)
    if cmds is None:
        return
    if not inside_canvas(poly, W, H) or collides(poly, placed, key, 0):
        return
    placed.append((poly, key))
    draw_cmds(canvas, cmds, op, W, H)


def place_on_line(canvas, line, label, pl, sym, op, env, ctx, placed, key, W, H):
    els = label['elements']
    curves = bool(ev(pl.get('curvesWithLine', True), env))
    alt = bool(ev(pl.get('alternate', False), env))
    mn = unit_px(pl.get('minSpacing', 0), ctx, env) if pl.get('minSpacing') is not None else 0.0
    L = line.length
    if L <= 0:
        return
    extents = [element_extent(e, label, sym, ctx, env) for e in els]
    if alt and len(els) > 1:
        unit_len = max(b - a for a, b in extents)
    else:
        unit_len = max(b for a, b in extents) - min(a for a, b in extents)
    if L < unit_len:
        return  # /rec/labels/line
    n = max(1, int(math.floor(L / (unit_len + mn)))) if mn > 0 else 1
    pp = PathPos(line)
    for i in range(n):
        c0 = L * (i + 0.5) / n
        half_slot = L / n / 2.0
        offs = [0.0]
        step = 3.0
        k = 1
        while k * step <= max(half_slot - unit_len / 2, 0) + 1e-9:
            offs += [k * step, -k * step]
            k += 1
        done = False
        for off in offs:
            c = c0 + off
            if c - unit_len / 2 < 0 or c + unit_len / 2 > L:
                continue
            if try_place(canvas, pp, c, els, extents, alt, i, unit_len, curves, label, sym, op, env, ctx, placed, key, mn, W, H):
                done = True
                break


def try_place(canvas, pp, c, els, extents, alt, i, unit_len, curves, label, sym, op, env, ctx, placed, key, mn, W, H):
    if alt and len(els) > 1:
        k = i % len(els)
        use = [els[k]]
        a, b = extents[k]
    else:
        use = els
        a = min(e[0] for e in extents)
        b = max(e[1] for e in extents)
    shift_center = (a + b) / 2.0
    p0 = pp.pt(c - unit_len / 2)
    p1 = pp.pt(c + unit_len / 2)
    t0 = pp.pt(c - 2.0)
    t1 = pp.pt(c + 2.0)
    tx, ty = t1[0] - t0[0], t1[1] - t0[1]
    if abs(tx) > 1e-6:
        rev = tx < 0
    else:
        rev = ty > 0   # vertical: read from bottom to top

    def frame(x):
        s_rel = x - shift_center
        s = c - s_rel if rev else c + s_rel
        px, py = pp.pt(s)
        a1 = pp.pt(s - 0.5)
        a2 = pp.pt(s + 0.5)
        ang = math.atan2(a2[1] - a1[1], a2[0] - a1[0])
        if rev:
            ang += math.pi
        return px, py, ang
    cmds, poly = build_label_geometry(use, label, sym, env, ctx, frame, 0.0, curves)
    if cmds is None:
        return False
    if not inside_canvas(poly, W, H) or collides(poly, placed, key, mn):
        return False
    placed.append((poly, key))
    draw_cmds(canvas, cmds, op, W, H)
    return True


if __name__ == '__main__':
    names = sys.argv[1:] or sorted(d for d in os.listdir(CASES) if d.startswith('case-'))
    for n in names:
        print('rendering', n, flush=True)
        render_case(n)
