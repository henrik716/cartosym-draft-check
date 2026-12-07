"""Expression evaluation for CartoSym-JSON (CQL2-JSON based) expressions.

Written from spec/1-core only (clause 7 Expressions, clause 13-15, rc-*.adoc).
NULL is represented by Python None. Logical operators follow CQL2 three-valued
logic (clause 7, Logical Operators table and the sentence after it).
"""
import math
import numpy as np

EXPR_KEYS = ("op", "property", "sysId", "$ref")


def is_expr(v):
    """$defs/isExpressionObject: an object with op, property, sysId or $ref."""
    return isinstance(v, dict) and any(k in v for k in EXPR_KEYS)


class Ctx:
    def __init__(self, props=None, sysids=None, variables=None):
        self.props = props or {}
        self.sysids = sysids or {}
        self.variables = variables or {}

    def sysid(self, name):
        if name.startswith("capabilities."):
            return self.sysids.get(name, False)
        return self.sysids.get(name)


def _is_null(v):
    return v is None


def _num(v):
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float, np.ndarray, np.floating, np.integer)):
        return v
    return None


def _cmp(op, a, b):
    if a is None or b is None:
        return None
    # booleans compare only with booleans
    try:
        if op == "=":
            return a == b
        if op == "<>":
            return a != b
        if op == "<":
            return a < b
        if op == ">":
            return a > b
        if op == "<=":
            return a <= b
        if op == ">=":
            return a >= b
    except TypeError:
        return None
    raise ValueError(op)


def _to_text(v):
    """Conversion of a value to a string for concatenate (not defined by the
    text; see notes.md: integers are written without a fractional part)."""
    if v is None:
        return None
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v)


def ev(e, ctx):
    if e is None or isinstance(e, (bool, int, float, str)):
        return e
    if isinstance(e, list):
        return [ev(x, ctx) for x in e]
    if isinstance(e, dict):
        if "property" in e and "op" not in e:
            return ctx.props.get(e["property"])
        if "sysId" in e:
            return ctx.sysid(e["sysId"])
        if "$ref" in e:
            ref = e["$ref"]
            name = ref.split("/")[-1]
            return ev(ctx.variables.get(name), ctx)
        if "op" in e:
            return ev_op(e["op"], e.get("args", []), ctx)
        if "date" in e:
            return e["date"]
        if "timestamp" in e:
            return e["timestamp"]
        # an instance / object literal: evaluate members
        return {k: ev(v, ctx) for k, v in e.items()}
    return e


def ev_op(op, args, ctx):
    if op == "and":
        vals = [ev(a, ctx) for a in args]
        if any(v is False for v in vals):
            return False
        if any(v is None for v in vals):
            return None
        return all(bool(v) for v in vals)
    if op == "or":
        vals = [ev(a, ctx) for a in args]
        if any(v is True for v in vals):
            return True
        if any(v is None for v in vals):
            return None
        return any(bool(v) for v in vals)
    if op == "not":
        v = ev(args[0], ctx)
        if v is None:
            return None
        return not v
    if op in ("=", "<>", "<", ">", "<=", ">="):
        return _cmp(op, ev(args[0], ctx), ev(args[1], ctx))
    if op == "isNull":
        return ev(args[0], ctx) is None
    if op == "between":
        v, lo, hi = (ev(a, ctx) for a in args)
        if v is None or lo is None or hi is None:
            return None
        return lo <= v <= hi
    if op == "in":
        v = ev(args[0], ctx)
        arr = ev(args[1], ctx)
        if not arr:
            return False
        if v is not None and any(x is not None and x == v for x in arr):
            return True
        if v is None or any(x is None for x in arr):
            return None
        return False
    if op == "?:":
        c = ev(args[0], ctx)
        return ev(args[1], ctx) if c is True else ev(args[2], ctx)
    if op in ("+", "-", "*", "/", "%", "^", "div"):
        vals = [ev(a, ctx) for a in args]
        if any(_num(v) is None for v in vals):
            if op == "-" and len(vals) == 1 and _num(vals[0]) is not None:
                return -vals[0]
            return None
        if op == "-" and len(vals) == 1:
            return -vals[0]
        a, b = vals[0], vals[1]
        if op == "+":
            return a + b
        if op == "-":
            return a - b
        if op == "*":
            return a * b
        if op == "/":
            if isinstance(b, np.ndarray):
                with np.errstate(divide="ignore", invalid="ignore"):
                    return np.where(b == 0, np.nan, a / np.where(b == 0, 1, b))
            if b == 0:
                return None
            return a / b
        if op == "div":
            if b == 0:
                return None
            return a // b
        if op == "%":
            if b == 0:
                return None
            return math.fmod(a, b)
        if op == "^":
            try:
                return a ** b
            except Exception:
                return None
    if op == "concatenate":
        vals = [_to_text(ev(a, ctx)) for a in args]
        if any(v is None for v in vals):
            return None
        return "".join(vals)
    if op in ("lower", "upper"):
        v = ev(args[0], ctx)
        if v is None:
            return None
        return v.lower() if op == "lower" else v.upper()
    if op in ("round", "floor", "ceil", "abs", "sqrt", "min", "max"):
        vals = [ev(a, ctx) for a in args]
        if any(_num(v) is None for v in vals):
            return None
        x = vals[0]
        if op == "round":
            return int(math.floor(x + 0.5))
        if op == "floor":
            return int(math.floor(x))
        if op == "ceil":
            return int(math.ceil(x))
        if op == "abs":
            return abs(x)
        if op == "sqrt":
            return math.sqrt(x) if x >= 0 else None
        if op == "min":
            return min(vals)
        if op == "max":
            return max(vals)
    if op == "casei" or op == "accenti":
        return ev(args[0], ctx)
    raise NotImplementedError("operator %r" % op)


def deep_eval(v, ctx):
    """Evaluate a Symbolizer value: expressions are evaluated, other objects
    and arrays are evaluated member by member."""
    if is_expr(v):
        return ev(v, ctx)
    if isinstance(v, dict):
        return {k: deep_eval(x, ctx) for k, x in v.items()}
    if isinstance(v, list):
        return [deep_eval(x, ctx) for x in v]
    return v


def collect_pass_exprs(node, name, out):
    """Find expressions compared with `=` to the System Identifier `name`
    (viz.pass or feature.pass) anywhere in a style."""
    if isinstance(node, dict):
        if node.get("op") == "=" and len(node.get("args", [])) == 2:
            a, b = node["args"]
            if isinstance(a, dict) and a.get("sysId") == name:
                out.append(b)
            elif isinstance(b, dict) and b.get("sysId") == name:
                out.append(a)
        for v in node.values():
            collect_pass_exprs(v, name, out)
    elif isinstance(node, list):
        for v in node:
            collect_pass_exprs(v, name, out)
    return out
