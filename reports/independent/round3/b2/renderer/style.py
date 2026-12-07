"""Cascade of CartoSym-JSON styling rules, defaults, and value resolution."""
import copy
import json
import os
from expr import evaluate, is_expr, references

WEB_COLORS = {
    'black': (0, 0, 0), 'white': (255, 255, 255), 'gray': (128, 128, 128), 'grey': (128, 128, 128),
    'red': (255, 0, 0), 'green': (0, 128, 0), 'blue': (0, 0, 255), 'yellow': (255, 255, 0),
    'orange': (255, 165, 0), 'lime': (0, 255, 0), 'navy': (0, 0, 128), 'silver': (192, 192, 192),
    'maroon': (128, 0, 0), 'purple': (128, 0, 128), 'teal': (0, 128, 128), 'olive': (128, 128, 0),
    'aqua': (0, 255, 255), 'cyan': (0, 255, 255), 'fuchsia': (255, 0, 255), 'magenta': (255, 0, 255),
    'brown': (165, 42, 42), 'darkGreen': (0, 100, 0), 'forestGreen': (34, 139, 34),
    'lightGray': (211, 211, 211), 'lightGrey': (211, 211, 211), 'darkGray': (169, 169, 169),
    'darkGrey': (169, 169, 169), 'dimGray': (105, 105, 105), 'dimGrey': (105, 105, 105),
    'lightBlue': (173, 216, 230), 'skyBlue': (135, 206, 235), 'steelBlue': (70, 130, 180),
    'tan': (210, 180, 140), 'beige': (245, 245, 220), 'khaki': (240, 230, 140), 'gold': (255, 215, 0),
    'pink': (255, 192, 203), 'coral': (255, 127, 80), 'tomato': (255, 99, 71), 'salmon': (250, 128, 114),
}

# Defaults of /req/core/default-values (clause 7, "Default class member values")
DEFAULT_FILL = {'color': 'white', 'opacity': 1}
DEFAULT_STROKE = {'color': 'black', 'width': 1, 'opacity': 1}
DEFAULT_DOT = {'type': 'Dot', 'size': {'px': 10}, 'color': 'white'}
DEFAULT_MARKER = {'elements': [DEFAULT_DOT]}
DEFAULT_FONT_SIZE_PT = 12

OBJECT_DEFAULTS = {
    'fill': DEFAULT_FILL,
    'stroke': DEFAULT_STROKE,
    'marker': DEFAULT_MARKER,
    'font': {},
    'label': {},
}

MISSING = object()


def load_style(path):
    with open(path, encoding='utf-8') as f:
        st = json.load(f)
    rules = []
    inc = st.get('$include')
    if inc:
        for p in ([inc] if isinstance(inc, str) else inc):
            sub = load_style(os.path.join(os.path.dirname(path), p))
            rules.extend(sub['stylingRules'])
    rules.extend(st.get('stylingRules', []))
    st['stylingRules'] = rules
    return st


def _is_update_array(v):
    return (isinstance(v, list) and len(v) > 0 and
            all(isinstance(x, dict) and 'index' in x and 'value' in x and len(x) == 2 for x in v))


def _color_as_dict(c):
    if isinstance(c, list) and len(c) == 3:
        return {'r': c[0], 'g': c[1], 'b': c[2]}
    if isinstance(c, str):
        r, g, b = parse_color_255(c)
        return {'r': r, 'g': g, 'b': b}
    return c


def merge_value(old, new, key=None):
    if isinstance(new, dict) and new.get('alter') is True and not is_expr(new):
        if isinstance(old, dict) and not is_expr(old):
            base = old
        elif key == 'color' or ('r' in new or 'g' in new or 'b' in new):
            base = _color_as_dict(old) if old is not MISSING and old is not None else {'r': 0, 'g': 0, 'b': 0}
        elif key in OBJECT_DEFAULTS:
            base = copy.deepcopy(OBJECT_DEFAULTS[key])
        else:
            base = {}
        res = dict(base)
        for k, v in new.items():
            if k == 'alter':
                continue
            res[k] = merge_value(base.get(k, MISSING), v, k)
        return res
    if _is_update_array(new):
        if isinstance(old, list):
            base = list(old)
        elif isinstance(old, dict) and key is None:
            base = []
        else:
            base = copy.deepcopy(OBJECT_DEFAULTS.get(key, [])) if key == 'elements' else []
            if key == 'elements' and not base:
                base = [copy.deepcopy(DEFAULT_DOT)]
        for upd in new:
            i = upd['index']
            while len(base) <= i:
                base.append(None)
            base[i] = merge_value(base[i] if base[i] is not None else MISSING, upd['value'], None)
        return base
    return copy.deepcopy(new)


def merge_symbolizer(acc, sym):
    for k, v in sym.items():
        if k == '$comment':
            continue
        if k == 'marker' and isinstance(v, dict) and v.get('alter') and 'elements' in v and _is_update_array(v['elements']):
            old = acc.get('marker', MISSING)
            if old is MISSING:
                old = copy.deepcopy(DEFAULT_MARKER)
            acc[k] = merge_value(old, v, k)
            continue
        acc[k] = merge_value(acc.get(k, MISSING), v, k)


class Refs:
    def __init__(self):
        self.viz = False
        self.feat = False


def cascade(rules, ctx, acc=None, refs=None):
    """Apply selected rules in order (with nested rules); return (symbolizer dict, refs)."""
    if acc is None:
        acc = {}
    if refs is None:
        refs = Refs()
    for rule in rules:
        sel = rule.get('selector')
        if sel is not None:
            v = evaluate(sel, ctx)
            if v is not True:
                continue
            if references(sel, 'viz.pass'):
                refs.viz = True
            if references(sel, 'feature.pass'):
                refs.feat = True
        if rule.get('symbolizer'):
            merge_symbolizer(acc, rule['symbolizer'])
        if rule.get('nestedRules'):
            cascade(rule['nestedRules'], ctx, acc, refs)
    return acc, refs


# ---------------------------------------------------------------- value resolution

def val(v, ctx):
    if is_expr(v):
        return evaluate(v, ctx)
    return v


def parse_color_255(c):
    if isinstance(c, str):
        if c.startswith('#') and len(c) == 7:
            return tuple(int(c[i:i + 2], 16) for i in (1, 3, 5))
        if c in WEB_COLORS:
            return WEB_COLORS[c]
        low = {k.lower(): v for k, v in WEB_COLORS.items()}
        if c.lower() in low:
            return low[c.lower()]
        raise ValueError('unknown colour ' + c)
    raise ValueError(repr(c))


def color(c, ctx, default=(0, 0, 0)):
    """Resolve a Color value to an (r, g, b) tuple in 0..1. NULL -> black (/req/parameter-values/null)."""
    c = val(c, ctx)
    if c is MISSING:
        c = None
        return tuple(x / 255 for x in default)
    if c is None:
        return (0.0, 0.0, 0.0)
    if isinstance(c, str):
        return tuple(x / 255 for x in parse_color_255(c))
    if isinstance(c, list):
        comps = [val(x, ctx) for x in c]
        return tuple((x or 0) / 255 for x in comps)
    if isinstance(c, dict):
        return tuple((val(c.get(k, 0), ctx) or 0) / 255 for k in ('r', 'g', 'b'))
    raise ValueError(repr(c))


class Units:
    def __init__(self, pixel_mm, ground_m_per_px):
        self.pixel_mm = pixel_mm
        self.m_per_px = ground_m_per_px

    def px(self, v, ctx, em=None, pc_base=None):
        """Resolve a uom-qualified value to pixels (a bare number is in pixels)."""
        v = val(v, ctx)
        if v is None:
            return 0.0
        if isinstance(v, (int, float)):
            return float(v)
        if isinstance(v, dict):
            (u, x), = [(k, val(x, ctx)) for k, x in v.items() if k != 'alter']
            if x is None:
                return 0.0
            if u == 'px':
                return float(x)
            if u == 'mm':
                return x / self.pixel_mm
            if u == 'cm':
                return 10 * x / self.pixel_mm
            if u == 'inch':
                return 25.4 * x / self.pixel_mm
            if u == 'pt':
                return x * 25.4 / 72 / self.pixel_mm
            if u == 'm':
                return x / self.m_per_px
            if u == 'ft':
                return 0.3048 * x / self.m_per_px
            if u == 'em':
                return x * (em if em is not None else DEFAULT_FONT_SIZE_PT * 25.4 / 72 / self.pixel_mm)
            if u == 'pc':
                return x / 100 * (pc_base or 0)
        raise ValueError(repr(v))
