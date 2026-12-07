"""Evaluation of CartoSym-JSON expressions (CQL2-JSON based)."""
import datetime
import math
import re
import numpy as np

EXPR_KEYS = ('op', 'property', 'sysId', '$ref')


def is_expr(v):
    return isinstance(v, dict) and any(k in v for k in EXPR_KEYS)


class Ctx:
    def __init__(self, props, sysids, variables=None):
        self.props = props
        self.sysids = sysids
        self.variables = variables or {}


def _is_num(v):
    return (isinstance(v, (int, float, np.ndarray, np.floating, np.integer))
            and not isinstance(v, bool))


def _tri_not(v):
    if v is None:
        return None
    return not v


def _cmp(op, a, b):
    if a is None or b is None:
        return None
    if isinstance(a, np.ndarray) or isinstance(b, np.ndarray):
        return {'=': np.equal, '<>': np.not_equal, '<': np.less, '>': np.greater,
                '<=': np.less_equal, '>=': np.greater_equal}[op](a, b)
    comparable = ((_is_num(a) and _is_num(b)) or
                  (isinstance(a, bool) and isinstance(b, bool)) or
                  (isinstance(a, str) and isinstance(b, str)) or
                  (isinstance(a, datetime.date) and isinstance(b, datetime.date)))
    if not comparable:
        if op == '=':
            return False
        if op == '<>':
            return True
        return None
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
    raise ValueError(op)


def to_string(v):
    if v is None:
        return None
    if isinstance(v, bool):
        return 'true' if v else 'false'
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v)


def evaluate(e, ctx):
    if e is None or isinstance(e, (bool, int, float, str)):
        return e
    if isinstance(e, list):
        return [evaluate(x, ctx) for x in e]
    if not isinstance(e, dict):
        return e
    if 'property' in e:
        return ctx.props.get(e['property'])
    if 'sysId' in e:
        return ctx.sysids.get(e['sysId'])
    if '$ref' in e:
        name = e['$ref'].split('/')[-1]
        return evaluate(ctx.variables.get(name), ctx)
    if 'date' in e and len(e) == 1:
        return datetime.date.fromisoformat(e['date'])
    if 'timestamp' in e and len(e) == 1:
        return datetime.datetime.fromisoformat(e['timestamp'].replace('Z', '+00:00'))
    if 'op' not in e:
        return e  # an object literal (instance)
    op = e['op']
    args = e.get('args', [])
    if op == 'and':
        res = True
        for a in args:
            v = evaluate(a, ctx)
            if v is False:
                return False
            if v is None:
                res = None
        return res
    if op == 'or':
        res = False
        for a in args:
            v = evaluate(a, ctx)
            if v is True:
                return True
            if v is None:
                res = None
        return res
    if op == 'not':
        return _tri_not(evaluate(args[0], ctx))
    if op in ('=', '<>', '<', '>', '<=', '>='):
        return _cmp(op, evaluate(args[0], ctx), evaluate(args[1], ctx))
    if op == 'isNull':
        return evaluate(args[0], ctx) is None
    if op == 'between':
        v, lo, hi = (evaluate(a, ctx) for a in args)
        r1, r2 = _cmp('>=', v, lo), _cmp('<=', v, hi)
        return evaluate({'op': 'and', 'args': [r1, r2]}, ctx)
    if op == 'in':
        v = evaluate(args[0], ctx)
        arr = evaluate(args[1], ctx)
        if not arr:
            return False
        has_null = False
        for x in arr:
            if x is None:
                has_null = True
            elif v is not None and _cmp('=', v, x):
                return True
        if v is None or has_null:
            return None
        return False
    if op == 'like':
        v = evaluate(args[0], ctx)
        p = evaluate(args[1], ctx)
        if v is None or p is None:
            return None
        rx = '^' + ''.join('.*' if c == '%' else '.' if c == '_' else re.escape(c) for c in p) + '$'
        return re.match(rx, v, re.S) is not None
    if op == '?:':
        c = evaluate(args[0], ctx)
        if isinstance(c, np.ndarray):
            return np.where(c, evaluate(args[1], ctx), evaluate(args[2], ctx))
        return evaluate(args[1], ctx) if c is True else evaluate(args[2], ctx)
    if op in ('+', '-', '*', '/', '%', '^', 'div'):
        vals = [evaluate(a, ctx) for a in args]
        if any(v is None for v in vals):
            return None
        if op == '-' and len(vals) == 1:
            return -vals[0]
        a, b = vals
        if op == '+':
            return a + b
        if op == '-':
            return a - b
        if op == '*':
            return a * b
        if op == '/':
            if not isinstance(b, np.ndarray) and b == 0:
                return None
            return a / b
        if op == 'div':
            if b == 0:
                return None
            q = abs(a) // abs(b)
            return int(q if (a >= 0) == (b >= 0) else -q)
        if op == '%':
            if b == 0:
                return None
            return math.fmod(a, b)
        if op == '^':
            if (a == 0 and b < 0) or (a < 0 and not float(b).is_integer()):
                return None
            return a ** b
    if op == 'concatenate':
        parts = [to_string(evaluate(a, ctx)) for a in args]
        if any(p is None for p in parts):
            return None
        return ''.join(parts)
    if op in ('lowerCase', 'casei'):
        v = evaluate(args[0], ctx)
        return None if v is None else str(v).lower()
    if op == 'upperCase':
        v = evaluate(args[0], ctx)
        return None if v is None else str(v).upper()
    if op == 'substitute':
        s, a, b = (evaluate(x, ctx) for x in args)
        if s is None or a is None or b is None:
            return None
        return s.replace(a, b)
    if op == 'format':
        vals = [evaluate(a, ctx) for a in args]
        try:
            return vals[0] % tuple(vals[1:])
        except Exception:
            return None
    mathf = {'abs': abs, 'sqrt': math.sqrt, 'sin': math.sin, 'cos': math.cos, 'tan': math.tan,
             'floor': math.floor, 'ceil': math.ceil, 'round': lambda x: int(math.floor(x + 0.5)),
             'log': math.log, 'log10': math.log10, 'exp': math.exp, 'atan': math.atan,
             'atan2': math.atan2, 'min': min, 'max': max, 'pow': pow}
    if op in mathf:
        vals = [evaluate(a, ctx) for a in args]
        if any(v is None for v in vals):
            return None
        try:
            return mathf[op](*vals)
        except (ValueError, ZeroDivisionError, OverflowError):
            return None
    raise NotImplementedError('operator ' + str(op))


def references(e, sysid):
    """True if expression e refers to the given system identifier."""
    if isinstance(e, dict):
        if e.get('sysId') == sysid:
            return True
        return any(references(v, sysid) for v in e.values())
    if isinstance(e, list):
        return any(references(v, sysid) for v in e)
    return False
