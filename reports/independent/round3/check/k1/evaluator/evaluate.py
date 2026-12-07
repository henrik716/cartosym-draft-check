"""Evaluate CartoSym-JSON (CQL2-JSON based) expressions, and resolve the symbolizer of a feature."""
import copy
import math
import re

from convert import expr_json, to_json, selector_json, ConvError


class EvalError(Exception):
    pass


def lookup(mapping, name):
    if name in mapping:
        return mapping[name]
    cur = mapping
    for part in name.split("."):
        if isinstance(cur, dict) and part in cur:
            cur = cur[part]
        else:
            return None
    return cur


def is_num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


class Ctx:
    def __init__(self, properties=None, system=None, definitions=None, variables=None):
        self.properties = properties or {}
        self.system = system or {}
        self.definitions = definitions or {}
        self.variables = variables or {}


def ev(e, ctx):
    if e is None or isinstance(e, (bool, int, float, str)):
        return e
    if isinstance(e, list):
        return [ev(x, ctx) for x in e]
    if not isinstance(e, dict):
        raise EvalError(f"cannot evaluate {e!r}")
    if "property" in e:
        return lookup(ctx.properties, e["property"])
    if "sysId" in e:
        return lookup(ctx.system, e["sysId"])
    if "$ref" in e:
        name = e["$ref"].split("/")[-1]
        if name in ctx.variables:
            return ctx.variables[name]
        if name in ctx.definitions:
            return ev(ctx.definitions[name], ctx)
        raise EvalError(f"undefined variable {name}")
    if "op" in e:
        return ev_op(e["op"], e.get("args", []), ctx)
    # an object value (instance, unit value): evaluate its members
    return {k: ev(v, ctx) for k, v in e.items()}


def ev_op(op, args, ctx):
    if op == "and":
        vals = [ev(a, ctx) for a in args]
        if any(v is False for v in vals):
            return False
        if any(v is None for v in vals):
            return None
        return True
    if op == "or":
        vals = [ev(a, ctx) for a in args]
        if any(v is True for v in vals):
            return True
        if any(v is None for v in vals):
            return None
        return False
    if op == "not":
        v = ev(args[0], ctx)
        return None if v is None else (not v)
    if op == "?:":
        c = ev(args[0], ctx)
        return ev(args[1], ctx) if c is True else ev(args[2], ctx)
    if op == "isNull":
        return ev(args[0], ctx) is None
    vals = [ev(a, ctx) for a in args]
    if op in ("=", "<>", "<", ">", "<=", ">="):
        a, b = vals
        if a is None or b is None:
            return None
        try:
            return {"=": a == b, "<>": a != b, "<": a < b, ">": a > b, "<=": a <= b, ">=": a >= b}[op]
        except TypeError:
            raise EvalError(f"cannot compare {a!r} and {b!r}")
    if op == "-" and len(vals) == 1:
        return None if vals[0] is None else -vals[0]
    if op in ("+", "-", "*", "/", "^", "%", "div"):
        a, b = vals
        if a is None or b is None:
            return None
        if not (is_num(a) and is_num(b)):
            raise EvalError(f"arithmetic on non-numbers {a!r} {op} {b!r}")
        if op == "+":
            return a + b
        if op == "-":
            return a - b
        if op == "*":
            return a * b
        if op == "/":
            return None if b == 0 else a / b
        if op == "div":
            return None if b == 0 else int(a / b)
        if op == "%":
            return None if b == 0 else math.fmod(a, b) if isinstance(a, float) or isinstance(b, float) else int(math.fmod(a, b))
        if op == "^":
            try:
                r = a ** b
            except ZeroDivisionError:
                return None
            return None if isinstance(r, complex) else r
    if op == "in":
        x, arr = vals
        if not isinstance(arr, list):
            raise EvalError("right operand of in is not an array")
        if not arr:
            return False
        if x is None:
            return None
        if any(v == x for v in arr if v is not None):
            return True
        return None if any(v is None for v in arr) else False
    if op == "between":
        x, lo, hi = vals
        if None in (x, lo, hi):
            return None
        return lo <= x <= hi
    if op == "like":
        s, p = vals
        if s is None or p is None:
            return None
        rx = "".join(".*" if c == "%" else "." if c == "_" else re.escape(c) for c in p)
        return re.fullmatch(rx, s, re.S) is not None
    if op in ("max", "min"):
        if not vals:
            raise EvalError(f"{op} needs at least one argument")
        if any(v is None for v in vals):
            return None
        return max(vals) if op == "max" else min(vals)
    raise EvalError(f"unsupported operation {op}")


# ---------------------------------------------------------------- resolution

DEFAULT_DOT = {"type": "Dot", "size": {"px": 10}, "color": "white"}
DEFAULTS = {"marker": {"elements": [DEFAULT_DOT]}}


class ResolveError(Exception):
    pass


def _get_child(container, key, top):
    if isinstance(container, dict):
        if key not in container:
            if top and key in DEFAULTS:
                container[key] = copy.deepcopy(DEFAULTS[key])
            else:
                container[key] = {}
        return container[key]
    raise ResolveError("not an object")


def apply_assignment(sym, path, value):
    """Apply one CartoSym-CSS property assignment (path of members and array indices)."""
    steps = [("m", path[0])] + list(path[1:])
    cur = sym
    for n, (kind, v) in enumerate(steps):
        last = n == len(steps) - 1
        where = describe(steps[: n + 1])
        if kind == "m":
            if cur is None:
                raise ResolveError(f"cannot set {where}: its parent was set to null")
            if not isinstance(cur, dict):
                raise ResolveError(f"cannot set {where}: its parent is not an object")
            if last:
                cur[v] = copy.deepcopy(value)
                return
            nxt = steps[n + 1]
            if v not in cur:
                if n == 0 and v in DEFAULTS:
                    cur[v] = copy.deepcopy(DEFAULTS[v])
                else:
                    cur[v] = [] if nxt[0] == "i" else {}
            cur = cur[v]
        else:
            if cur is None:
                raise ResolveError(f"cannot update {where}: the array (or its parent) was set to null")
            if not isinstance(cur, list):
                raise ResolveError(f"cannot update {where}: not an array")
            if v < len(cur):
                if last:
                    cur[v] = copy.deepcopy(value)
                    return
                cur = cur[v]
            elif v == len(cur):
                if last:
                    cur.append(copy.deepcopy(value))
                    return
                raise ResolveError(f"cannot update a member of {where}: the array has {len(cur)} elements, "
                                   "so this index would add an element that has no value to alter")
            else:
                raise ResolveError(f"{where}: index {v} is neither an element of the array (0..{len(cur)-1}) "
                                   f"nor its number of elements ({len(cur)})")


def describe(steps):
    s = ""
    for kind, v in steps:
        s += (("." if s else "") + v) if kind == "m" else f"[{v}]"
    return s


def resolve(sheet, layer, properties, system):
    sysvals = dict(system or {})
    sysvals["dataLayer.id"] = layer
    ctx = Ctx(properties, sysvals)
    sym = {}

    def selected(rule):
        if rule["layers"] and layer not in rule["layers"]:
            return False
        for e in rule["selectors"]:
            if ev(expr_json(e), ctx) is not True:
                return False
        return True

    def run(rules):
        for r in rules:
            if not selected(r):
                continue
            for path, node, ty in r["assignments"]:
                apply_assignment(sym, path, to_json(node, ty))
            run(r["nested"])

    run(sheet["rules"])
    return ev(sym, ctx)
