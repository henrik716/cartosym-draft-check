"""Conversion of parsed CartoSym-CSS to CartoSym-JSON (clause 17 and the JSON Schema),
following the encodings shown in the examples (spec/1-core/examples/*.cs.json)."""
from lexer import CssSyntaxError

SYSID_ROOTS = {'viz', 'dataLayer', 'capabilities', 'feature', 'vendor'}

WEB_COLORS = {
    'black', 'dimGray', 'dimGrey', 'gray', 'grey', 'darkGray', 'darkGrey', 'silver', 'lightGray', 'lightGrey',
    'gainsboro', 'whiteSmoke', 'white', 'rosyBrown', 'indianRed', 'brown', 'fireBrick', 'lightCoral', 'maroon',
    'darkRed', 'red', 'snow', 'mistyRose', 'salmon', 'tomato', 'darkSalmon', 'coral', 'orangeRed', 'lightSalmon',
    'sienna', 'seaShell', 'chocolate', 'saddleBrown', 'sandyBrown', 'peachPuff', 'peru', 'linen', 'bisque',
    'darkOrange', 'burlyWood', 'tan', 'antiqueWhite', 'navajoWhite', 'blanchedAlmond', 'papayaWhip', 'moccasin',
    'orange', 'wheat', 'oldLace', 'floralWhite', 'darkGoldenrod', 'goldenrod', 'cornsilk', 'gold', 'khaki',
    'lemonChiffon', 'paleGoldenrod', 'darkKhaki', 'beige', 'lightGoldenRodYellow', 'olive', 'yellow',
    'lightYellow', 'ivory', 'oliveDrab', 'yellowGreen', 'darkOliveGreen', 'greenYellow', 'chartreuse',
    'lawnGreen', 'darkSeaGreen', 'forestGreen', 'limeGreen', 'lightGreen', 'paleGreen', 'darkGreen', 'green',
    'lime', 'honeyDew', 'seaGreen', 'mediumSeaGreen', 'springGreen', 'mintCream', 'mediumSpringGreen',
    'mediumAquaMarine', 'aquamarine', 'turquoise', 'lightSeaGreen', 'mediumTurquoise', 'darkSlateGray',
    'darkSlateGrey', 'paleTurquoise', 'teal', 'darkCyan', 'aqua', 'cyan', 'lightCyan', 'azure', 'darkTurquoise',
    'cadetBlue', 'powderBlue', 'lightBlue', 'deepSkyBlue', 'skyBlue', 'lightSkyBlue', 'steelBlue', 'aliceBlue',
    'dodgerBlue', 'slateGray', 'slateGrey', 'lightSlateGray', 'lightSlateGrey', 'lightSteelBlue',
    'cornflowerBlue', 'royalBlue', 'midnightBlue', 'lavender', 'navy', 'darkBlue', 'mediumBlue', 'blue',
    'ghostWhite', 'slateBlue', 'darkSlateBlue', 'mediumSlateBlue', 'mediumPurple', 'blueViolet', 'indigo',
    'darkOrchid', 'darkViolet', 'mediumOrchid', 'thistle', 'plum', 'violet', 'purple', 'darkMagenta', 'magenta',
    'fuchsia', 'orchid', 'mediumVioletRed', 'deepPink', 'hotPink', 'lavenderBlush', 'paleVioletRed', 'crimson',
    'pink', 'lightPink',
}
ENUM_WORDS = {'left', 'right', 'center', 'top', 'middle', 'bottom', 'vector', 'coverage', 'map',
              'butt', 'round', 'square'}

# Properties whose value is a UnitPoint. Tuple encoding follows the examples:
# `position` as {x, y} (all examples), `hotSpot` as an array (vector-image, 2-vector-polygon).
POINT_AS_OBJECT = {'position'}
POINT_AS_ARRAY = {'hotSpot'}


def sysid_chain(node):
    names = []
    while node[0] == 'member':
        names.append(node[2])
        node = node[1]
    if node[0] == 'ident' and not node[2] and node[1] in SYSID_ROOTS:
        names.append(node[1])
        return '.'.join(reversed(names))
    return None


def num_json(node):
    val = node[1]
    if node[3]:
        return {node[3]: val}
    return val


def to_json(node, ctx=None):
    """ctx: dict with 'prop' (name of the property being assigned), 'cls' (class of the enclosing instance),
    'style' (True when converting a style sheet, where bare enumeration words are enumeration values)."""
    ctx = ctx or {}
    k = node[0]
    if k == 'num':
        return num_json(node)
    if k == 'hex':
        h = node[1]
        if len(h) == 6:
            return [int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)]
        if len(h) == 3:
            return [int(c * 2, 16) for c in h]
        return int(h, 16)
    if k == 'str':
        return node[1]
    if k == 'ident':
        name, quoted = node[1], node[2]
        if not quoted:
            low = name.lower()
            if low == 'true':
                return True
            if low == 'false':
                return False
            if low == 'null':
                return None
            if ctx.get('style') and (name in WEB_COLORS or name in ENUM_WORDS):
                return name
            if name in SYSID_ROOTS:
                return {'sysId': name}
        return {'property': name}
    if k == 'var':
        return {'$ref': '#/$variables/' + node[1]}
    if k == 'member':
        chain = sysid_chain(node)
        if chain is not None:
            return {'sysId': chain}
        return {'op': '_member', 'args': [to_json(node[1], ctx), node[2]]}
    if k == 'index':
        return {'op': '_index', 'args': [to_json(node[1], ctx), to_json(node[2], ctx)]}
    if k == 'group':
        return to_json(node[1], ctx)
    if k == 'array':
        sub = dict(ctx); sub['prop'] = None
        return [to_json(e, sub) for e in node[1]]
    if k == 'tuple':
        sub = dict(ctx); sub['prop'] = None
        elems = [to_json(e, sub) for e in node[1]]
        prop, cls = ctx.get('prop'), ctx.get('cls')
        if prop in POINT_AS_OBJECT or (prop == 'size' and cls == 'Image'):
            if len(elems) not in (2, 3):
                raise CssSyntaxError('a UnitPoint has 2 or 3 coordinates')
            return dict(zip(('x', 'y', 'z'), elems))
        if prop == 'size' and cls == 'Dot':
            raise CssSyntaxError('a tuple is not a valid Dot size (a single uom-qualified number is expected)')
        return elems
    if k == 'call':
        return {'op': node[1], 'args': [to_json(a, dict(ctx, prop=None)) for a in node[2]]}
    if k == 'neg':
        return {'op': '-', 'args': [to_json(node[1], ctx)]}
    if k == 'not':
        return {'op': 'not', 'args': [to_json(node[1], ctx)]}
    if k == 'bin':
        return {'op': node[1], 'args': [to_json(node[2], ctx), to_json(node[3], ctx)]}
    if k == 'cond':
        return {'op': '?:', 'args': [to_json(node[1], ctx), to_json(node[2], ctx), to_json(node[3], ctx)]}
    if k == 'like':
        e = {'op': 'like', 'args': [to_json(node[2], ctx), to_json(node[3], ctx)]}
        return {'op': 'not', 'args': [e]} if node[1] else e
    if k == 'isnull':
        e = {'op': 'isNull', 'args': [to_json(node[2], ctx)]}
        return {'op': 'not', 'args': [e]} if node[1] else e
    if k == 'between':
        e = {'op': 'between', 'args': [to_json(node[2], ctx), to_json(node[3], ctx), to_json(node[4], ctx)]}
        return {'op': 'not', 'args': [e]} if node[1] else e
    if k == 'in':
        e = {'op': 'in', 'args': [to_json(node[2], ctx), to_json(node[3], ctx)]}
        return {'op': 'not', 'args': [e]} if node[1] else e
    if k == 'inst':
        return instance_json(node, ctx)
    raise CssSyntaxError('cannot convert %r' % (k,))


def instance_json(node, ctx):
    cls, members = node[1], node[2]
    obj = {}
    if cls is not None:
        obj['type'] = cls
    for path, value in members:
        if path is None:
            raise CssSyntaxError('member implied by order (inferred member) is not supported here')
        sub = dict(ctx, prop=path[-1] if isinstance(path[-1], str) else None, cls=cls)
        v = to_json(value, sub)
        set_member_path(obj, path, v, partial=False)
    return obj


def set_member_path(container, path, value, partial=True):
    """Write an assignment `a.b[i].c: value` into a CartoSym-JSON object.
    partial=True (symbolizer properties of a rule): an object reached through a member is a partial update
    ("alter": true) and an array reached through an index is an array of updates ({index, value}).
    partial=False (members of a new instance): nested objects are created plainly."""
    key = path[0]
    rest = path[1:]
    if not rest:
        container[key] = value
        return
    nxt = rest[0]
    if isinstance(nxt, str):
        obj = container.get(key)
        if not isinstance(obj, dict):
            obj = {'alter': True} if partial else {}
            container[key] = obj
        set_member_path(obj, rest, value, partial)
        return
    # index
    arr = container.get(key)
    if not isinstance(arr, list):
        arr = []
        container[key] = arr
    is_updates = all(isinstance(e, dict) and set(e) == {'index', 'value'} for e in arr)
    if is_updates and (partial or not arr):
        if len(rest) == 1:
            arr.append({'index': nxt, 'value': value})
        else:
            v = {'alter': True}
            set_member_path(v, rest[1:], value, partial)
            arr.append({'index': nxt, 'value': v})
    else:
        if nxt > len(arr):
            raise CssSyntaxError('index %d beyond the end of the array' % nxt)
        if len(rest) == 1:
            if nxt == len(arr):
                arr.append(value)
            else:
                arr[nxt] = value
        else:
            set_member_path(arr[nxt], rest[1:], value, partial)


def selector_json(selectors, eval_ctx=None):
    layers = [s[1] for s in selectors if s[0] == 'layer']
    exprs = [to_json(s[1], {'style': True}) for s in selectors if s[0] == 'expr']
    parts = []
    if layers:
        lj = [{'op': '=', 'args': [{'sysId': 'dataLayer.id'}, n]} for n in layers]
        e = lj[0]
        for x in lj[1:]:
            e = {'op': 'or', 'args': [e, x]}
        parts.append(e)
    parts.extend(exprs)
    if not parts:
        return None
    e = parts[0]
    for x in parts[1:]:
        e = {'op': 'and', 'args': [e, x]}
    return e


def rule_json(rule):
    out = {}
    if rule['name'] is not None:
        out['name'] = rule['name']
    sel = selector_json(rule['selectors'])
    if sel is not None:
        out['selector'] = sel
    if rule['assignments']:
        sym = {}
        for path, value in rule['assignments']:
            v = to_json(value, {'style': True, 'prop': path[-1] if isinstance(path[-1], str) else None})
            set_member_path(sym, path, v, partial=True)
        out['symbolizer'] = sym
    if rule['nested']:
        out['nestedRules'] = [rule_json(r) for r in rule['nested']]
    return out


META_MAP = {'id': ('id', False), 'title': ('title', False), 'description': ('description', False),
            'author': ('authors', True), 'keyword': ('keywords', True), 'geoDataClass': ('geoDataClasses', True)}


def style_json(style):
    doc = {}
    if style['meta']:
        md = {}
        for name, val in style['meta']:
            if name not in META_MAP:
                raise CssSyntaxError('unknown metadata line .%s' % name)
            key, multi = META_MAP[name]
            if multi:
                md.setdefault(key, []).append(val)
            else:
                md[key] = val
        doc['metadata'] = md
    doc['stylingRules'] = [rule_json(r) for r in style['rules']]
    if style['variables']:
        doc['$variables'] = {n: to_json(v, {'style': True}) for n, v in style['variables']}
    return doc
