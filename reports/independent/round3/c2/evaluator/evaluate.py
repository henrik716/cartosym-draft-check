"""Evaluation of CartoSym-JSON expressions (CQL2-JSON based), from clauses 7, 13, 14, 15 and the
requirement classes in spec/1-core/requirements."""
import hashlib
import math
import random
import re
import unicodedata


class EvalError(Exception):
    """The expression is invalid or cannot be evaluated."""


NULL = None

KNOWN_SYSIDS = {
    "dataLayer", "dataLayer.id", "dataLayer.type", "dataLayer.features", "dataLayer.featuresGeometry",
    "dataLayer.featuresGeometryDimension", "feature", "feature.id", "feature.geometry",
    "feature.geometryDimension", "feature.pass", "viz", "viz.sd", "viz.pass", "viz.date", "viz.date.day",
    "viz.date.month", "viz.date.year", "viz.dateTime", "viz.dateTime.date", "viz.dateTime.date.day",
    "viz.dateTime.date.month", "viz.dateTime.date.year", "viz.dateTime.time", "viz.dateTime.time.hour",
    "viz.dateTime.time.minutes", "viz.dateTime.time.seconds", "viz.timeInterval", "viz.timeInterval.start",
    "viz.timeInterval.start.date", "viz.timeInterval.start.date.day", "viz.timeInterval.start.date.month",
    "viz.timeInterval.start.date.year", "viz.timeInterval.start.time", "viz.timeInterval.start.time.hour",
    "viz.timeInterval.start.time.minutes", "viz.timeInterval.start.time.seconds", "viz.timeInterval.end",
    "viz.timeInterval.end.date", "viz.timeInterval.end.date.day", "viz.timeInterval.end.date.month",
    "viz.timeInterval.end.date.year", "viz.timeInterval.end.time", "viz.timeInterval.end.time.hour",
    "viz.timeInterval.end.time.minutes", "viz.timeInterval.end.time.seconds", "viz.timeOfDay",
    "viz.timeOfDay.hour", "viz.timeOfDay.minutes", "viz.timeOfDay.seconds", "capabilities", "vendor",
    "capabilities.vector", "capabilities.coverage", "capabilities.labels", "capabilities.hillshading",
    "capabilities.fontoutlines", "capabilities.hatches", "capabilities.randomdots", "capabilities.stipples",
    "capabilities.dashes", "capabilities.casing", "capabilities.parametervalues", "capabilities.functions",
    "capabilities.math", "capabilities.arrayrelations", "capabilities.textmanipulation",
    "capabilities.arithmetic", "capabilities.textrelation", "capabilities.righthand",
    "capabilities.conditional", "capabilities.variables",
}
VENDOR_SYSID = re.compile(r'^(capabilities\.)?vendor\.[^.]+\..+$')


def is_num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def is_int(v):
    return isinstance(v, int) and not isinstance(v, bool)


def values_equal(a, b):
    if is_num(a) and is_num(b):
        return a == b
    if isinstance(a, bool) and isinstance(b, bool):
        return a == b
    if isinstance(a, str) and isinstance(b, str):
        return a == b
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(values_equal(x, y) is True for x, y in zip(a, b))
    if isinstance(a, dict) and isinstance(b, dict):
        return a == b
    return False


def compare(op, a, b):
    if a is NULL or b is NULL:
        return NULL
    if op == '=':
        return values_equal(a, b)
    if op == '<>':
        return not values_equal(a, b)
    if is_num(a) and is_num(b) or isinstance(a, str) and isinstance(b, str):
        return {'<': a < b, '<=': a <= b, '>': a > b, '>=': a >= b}[op]
    raise EvalError('operands of %s cannot be ordered: %r, %r' % (op, a, b))


# ---------------------------------------------------------------- text helpers
def like_match(text, pattern):
    rx = []
    i = 0
    while i < len(pattern):
        c = pattern[i]
        if c == '\\' and i + 1 < len(pattern):
            rx.append(re.escape(pattern[i + 1]))
            i += 2
            continue
        if c == '%':
            rx.append('.*')
        elif c == '_':
            rx.append('.')
        else:
            rx.append(re.escape(c))
        i += 1
    return re.fullmatch(''.join(rx), text, re.S) is not None


KEEP_MARKS = {'゙', '゚'}  # Japanese dakuten / handakuten are not removed (/req/text-manipulation note)


def _fold_letter(ch):
    """Diacritic folding for a letter that Unicode does not decompose: a letter named
    '<base> WITH <diacritic>' folds to '<base>' when that letter exists (e.g. O WITH STROKE -> O)."""
    try:
        name = unicodedata.name(ch)
    except ValueError:
        return ch
    if ' WITH ' not in name:
        return ch
    base = name.split(' WITH ')[0]
    try:
        return unicodedata.lookup(base)
    except KeyError:
        return ch


def accenti(s):
    out = []
    for ch in unicodedata.normalize('NFD', s):
        if unicodedata.category(ch) == 'Mn' and ch not in KEEP_MARKS:
            continue
        if unicodedata.category(ch).startswith('L'):
            f = _fold_letter(ch)
            # the folded letter may itself decompose
            f = ''.join(c for c in unicodedata.normalize('NFD', f)
                        if unicodedata.category(c) != 'Mn' or c in KEEP_MARKS)
            out.append(f)
        else:
            out.append(ch)
    return unicodedata.normalize('NFC', ''.join(out))


PRINTF_RE = re.compile(r'%([-+ #0]*)(\d+|\*)?(?:\.(\d+|\*))?(hh|h|ll|l|L|z|j|t)?([diouxXeEfFgGcsaAp%])')


def c_format(fmt, args):
    """printf-style formatting; returns NULL if the arguments do not match the conversion specifiers."""
    out = []
    pos = 0
    ai = 0
    for m in PRINTF_RE.finditer(fmt):
        out.append(fmt[pos:m.start()])
        pos = m.end()
        flags, width, prec, _len, conv = m.groups()
        if conv == '%':
            out.append('%')
            continue
        if width == '*' or prec == '*':
            return NULL
        if ai >= len(args):
            return NULL
        a = args[ai]
        ai += 1
        spec = '%' + (flags or '') + (width or '') + ('.' + prec if prec is not None else '')
        if conv in 'diouxX':
            if not is_int(a):
                return NULL
            if conv in 'iu':
                conv = 'd'
            out.append((spec + conv) % a)
        elif conv in 'eEfFgGaA':
            if not is_num(a):
                return NULL
            if conv in 'aA':
                out.append(float(a).hex())
            else:
                out.append((spec + conv) % float(a))
        elif conv == 'c':
            if is_int(a):
                out.append(chr(a))
            elif isinstance(a, str) and len(a) == 1:
                out.append(a)
            else:
                return NULL
        elif conv == 's':
            if not isinstance(a, str):
                return NULL
            out.append((spec + 's') % a)
        else:
            return NULL
    out.append(fmt[pos:])
    if ai != len(args):
        return NULL
    return ''.join(out)


# ---------------------------------------------------------------- functions
def _seeded_random(seed, n):
    h = hashlib.sha256(('%d:%d' % (seed, n)).encode()).digest()
    return int.from_bytes(h[:8], 'big') / 2.0 ** 64


def _round_away(x):
    if not math.isfinite(x):
        return NULL
    r = math.floor(abs(x) + 0.5)
    return int(r if x >= 0 else -r)


def _to_int(x):
    if not math.isfinite(x):
        return NULL
    v = int(x)
    if not -2 ** 63 <= v < 2 ** 63:
        return NULL
    return v


def _pow(x, y):
    if x == 0 and y < 0:
        return NULL
    if x < 0 and not float(y).is_integer():
        return NULL
    try:
        if is_int(x) and is_int(y) and y >= 0:
            return x ** y
        r = float(x) ** float(y)
    except OverflowError:
        return NULL
    return r


def _domain(lo, hi, f):
    return lambda x: NULL if x < lo or x > hi else f(x)


N, S, A, I = 'number', 'string', 'array', 'integer'

FUNCTIONS = {
    # math (rc-math)
    'abs': ([N], lambda x: abs(x)),
    'acos': ([N], _domain(-1, 1, math.acos)),
    'asin': ([N], _domain(-1, 1, math.asin)),
    'atan': ([N], math.atan),
    'atan2': ([N, N], math.atan2),
    'ceil': ([N], lambda x: _to_int(math.ceil(x)) if math.isfinite(x) else NULL),
    'cos': ([N], math.cos),
    'cosh': ([N], math.cosh),
    'exp': ([N], math.exp),
    'floor': ([N], lambda x: _to_int(math.floor(x)) if math.isfinite(x) else NULL),
    'log': ([N], lambda x: NULL if x <= 0 else math.log(x)),
    'log10': ([N], lambda x: NULL if x <= 0 else math.log10(x)),
    'max': ('numbers1', lambda *xs: max(xs)),
    'min': ('numbers1', lambda *xs: min(xs)),
    'pow': ([N, N], _pow),
    'random': ([], lambda: random.random()),
    'round': ([N], _round_away),
    'seededRandom': ([I, I], _seeded_random),
    'sin': ([N], math.sin),
    'sinh': ([N], math.sinh),
    'sqrt': ([N], lambda x: NULL if x < 0 else math.sqrt(x)),
    'tan': ([N], math.tan),
    'tanh': ([N], math.tanh),
    # text relation (rc-text-relation)
    'contains': ([S, S], lambda a, b: b in a),
    'startsWith': ([S, S], lambda a, b: a.startswith(b)),
    'endsWith': ([S, S], lambda a, b: a.endswith(b)),
    # text manipulation (rc-text-manipulation)
    'casei': ([S], lambda s: s.casefold()),
    'accenti': ([S], accenti),
    'lowerCase': ([S], lambda s: s.lower()),
    'upperCase': ([S], lambda s: s.upper()),
    'concatenate': ([S, S], lambda a, b: a + b),
    'substitute': ([S, S, S], lambda s, a, b: s.replace(a, b) if a != '' else s),
    'format': ('format', None),
    # array relations (rc-array-relations)
    'a_containedBy': ([A, A], lambda a, b: all(any(values_equal(x, y) for y in b) for x in a)),
    'a_contains': ([A, A], lambda a, b: all(any(values_equal(y, x) for x in a) for y in b)),
    'a_equals': ([A, A], lambda a, b: len(a) == len(b) and all(values_equal(x, y) for x, y in zip(a, b))),
    'a_overlaps': ([A, A], lambda a, b: any(values_equal(x, y) for x in a for y in b)),
}


def _matches(kind, v):
    if kind == N:
        return is_num(v)
    if kind == I:
        return is_int(v) or (isinstance(v, float) and False)
    if kind == S:
        return isinstance(v, str)
    if kind == A:
        return isinstance(v, list)
    return False


def call_function(name, args):
    if name not in FUNCTIONS:
        raise EvalError('unknown function %s' % name)
    params, fn = FUNCTIONS[name]
    if params == 'format':
        if not args or not isinstance(args[0], str):
            return NULL
        return c_format(args[0], args[1:])
    if params == 'numbers1':
        if len(args) < 1 or not all(is_num(a) for a in args):
            return NULL
        return fn(*args)
    if len(args) != len(params) or not all(_matches(k, a) for k, a in zip(params, args)):
        return NULL  # /req/functions/call-expressions: mismatch in number or type -> NULL
    try:
        r = fn(*args)
    except (OverflowError, ValueError):
        return NULL
    if isinstance(r, float) and not math.isfinite(r):
        return NULL
    return r


# ---------------------------------------------------------------- evaluator
class Context:
    def __init__(self, properties=None, system=None, definitions=None, variables=None):
        self.properties = properties or {}
        self.system = system or {}
        self.definitions = definitions or {}
        self.variables = variables or {}
        self._resolving = set()

    def variable(self, name):
        if name in self.variables:
            return self.variables[name]
        if name not in self.definitions:
            raise EvalError('undefined variable %s' % name)
        if name in self._resolving:
            raise EvalError('circular variable %s' % name)
        self._resolving.add(name)
        try:
            return evaluate(self.definitions[name], self)
        finally:
            self._resolving.discard(name)


def truth(v):
    if v is NULL or isinstance(v, bool):
        return v
    raise EvalError('not a boolean: %r' % (v,))


ARITH = {'+', '-', '*', '/', '^', '%', 'div'}


def arith(op, a, b):
    if a is NULL or b is NULL:
        return NULL
    if not (is_num(a) and is_num(b)):
        raise EvalError('operands of %s must be numbers: %r, %r' % (op, a, b))
    if op == '+':
        return a + b
    if op == '-':
        return a - b
    if op == '*':
        return a * b
    if op == '/':
        if b == 0:
            return NULL
        return a / b
    if op == 'div':
        if b == 0:
            return NULL
        if is_int(a) and is_int(b):
            q = abs(a) // abs(b)
            return q if (a >= 0) == (b >= 0) else -q
        return _to_int(math.trunc(a / b))
    if op == '%':
        if b == 0:
            return NULL
        if is_int(a) and is_int(b):
            q = abs(a) // abs(b)
            q = q if (a >= 0) == (b >= 0) else -q
            return a - b * q
        return math.fmod(a, b)
    if op == '^':
        r = _pow(a, b)
        if isinstance(r, float) and not math.isfinite(r):
            return NULL
        return r
    raise EvalError(op)


def evaluate(e, ctx):
    if e is None or isinstance(e, (bool, int, float, str)):
        return e
    if isinstance(e, list):
        return [evaluate(x, ctx) for x in e]
    if not isinstance(e, dict):
        raise EvalError('bad expression %r' % (e,))
    if 'property' in e and 'op' not in e:
        return ctx.properties.get(e['property'], NULL)
    if 'sysId' in e:
        sid = e['sysId']
        if sid not in KNOWN_SYSIDS and not VENDOR_SYSID.match(sid):
            raise EvalError('unknown System Identifier %s' % sid)
        return ctx.system.get(sid, NULL)
    if '$ref' in e:
        ref = e['$ref']
        m = re.match(r'^#/\$variables/([^/]+)$', ref)
        if not m:
            raise EvalError('bad variable reference %s' % ref)
        return ctx.variable(m.group(1))
    if 'op' not in e:
        raise EvalError('object is not an expression: %r' % (e,))
    op = e['op']
    args = e.get('args', [])
    if op == 'and' or op == 'or':
        vals = [truth(evaluate(a, ctx)) for a in args]
        if op == 'and':
            if any(v is False for v in vals):
                return False
            if any(v is NULL for v in vals):
                return NULL
            return True
        if any(v is True for v in vals):
            return True
        if any(v is NULL for v in vals):
            return NULL
        return False
    if op == 'not':
        if len(args) != 1:
            raise EvalError('not takes one argument')
        v = truth(evaluate(args[0], ctx))
        return NULL if v is NULL else not v
    if op in ('=', '<>', '<', '<=', '>', '>='):
        if len(args) != 2:
            raise EvalError('%s takes two arguments' % op)
        return compare(op, evaluate(args[0], ctx), evaluate(args[1], ctx))
    if op == 'isNull':
        if len(args) != 1:
            raise EvalError('isNull takes one argument')
        return evaluate(args[0], ctx) is NULL
    if op == 'like':
        a, p = evaluate(args[0], ctx), evaluate(args[1], ctx)
        if a is NULL or p is NULL:
            return NULL
        if not (isinstance(a, str) and isinstance(p, str)):
            raise EvalError('like takes text operands')
        return like_match(a, p)
    if op == 'between':
        v, lo, hi = (evaluate(a, ctx) for a in args)
        if v is NULL or lo is NULL or hi is NULL:
            return NULL
        if not all(is_num(x) for x in (v, lo, hi)):
            raise EvalError('between takes numeric operands')
        return lo <= v <= hi
    if op == 'in':
        v = evaluate(args[0], ctx)
        lst = evaluate(args[1], ctx)
        if lst is NULL:
            return NULL
        if not isinstance(lst, list):
            raise EvalError('the right operand of in must be an array')
        if not lst:
            return False  # /req/core/relational: empty array -> false, even for NULL
        if v is NULL:
            return NULL
        if any(x is not NULL and values_equal(v, x) for x in lst):
            return True
        if any(x is NULL for x in lst):
            return NULL
        return False
    if op == '?:':
        if len(args) != 3:
            raise EvalError('?: takes three arguments')
        c = truth(evaluate(args[0], ctx))
        return evaluate(args[1], ctx) if c is True else evaluate(args[2], ctx)
    if op == '-' and len(args) == 1:
        v = evaluate(args[0], ctx)
        if v is NULL:
            return NULL
        if not is_num(v):
            raise EvalError('negation of a non-number')
        return -v
    if op in ARITH:
        if len(args) != 2:
            raise EvalError('%s takes two operands' % op)
        return arith(op, evaluate(args[0], ctx), evaluate(args[1], ctx))
    if op == '_member':
        obj = evaluate(args[0], ctx)
        if obj is NULL:
            return NULL
        if isinstance(obj, dict):
            return obj.get(args[1], NULL)
        raise EvalError('member access on a non-object')
    if op == '_index':
        arr = evaluate(args[0], ctx)
        idx = evaluate(args[1], ctx)
        if arr is NULL or idx is NULL:
            return NULL
        if not isinstance(arr, list) or not is_int(idx):
            raise EvalError('indexing needs an array and an integer')
        return arr[idx] if 0 <= idx < len(arr) else NULL
    # function call
    vals = [evaluate(a, ctx) for a in args]
    return call_function(op, vals)
