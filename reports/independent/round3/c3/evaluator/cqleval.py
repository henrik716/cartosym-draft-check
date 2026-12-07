"""Conversion of the CartoSym-CSS AST to CartoSym-JSON / CQL2-JSON, and evaluation of expressions in JSON form."""
import math
import re
import json
import os
import unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
_schema = json.load(open(os.path.join(HERE, "..", "spec", "1-core", "schemas", "CartoSym-JSON.schema.json"), encoding="utf-8"))
WEB_COLORS = set(_schema["$defs"]["webColorName"]["enum"])
ENUMS = {"left", "right", "center", "top", "middle", "bottom"}
SYS_ROOTS = {"viz", "dataLayer", "capabilities", "feature", "visualization"}


class EvalError(Exception):
    pass


# ---------------------------------------------------------------- AST -> JSON
def conv(a, style=False, key=None, system_names=()):
    k = a["k"]
    if k == "num":
        return {a["u"]: a["v"]} if a["u"] else a["v"]
    if k == "str":
        return a["v"]
    if k == "hex":
        return a["v"]
    if k == "var":
        return {"$ref": "#/$variables/" + a["v"]}
    if k == "id":
        name = a["v"]
        if a["q"]:
            return {"property": name}
        low = name.lower()
        if low == "true":
            return True
        if low == "false":
            return False
        if low == "null":
            return None
        if style and (name in WEB_COLORS or name in ENUMS):
            return name
        return {"property": name}
    if k == "group":
        return conv(a["e"], style, key, system_names)
    if k == "array":
        return [conv(x, style, None, system_names) for x in a["items"]]
    if k == "tuple":
        items = [conv(x, style, None, system_names) for x in a["items"]]
        if style and key in ("position", "hotSpot", "size") and len(items) in (2, 3):
            return dict(zip("xyz", items))
        return items
    if k == "op":
        return {"op": a["op"], "args": [conv(x, style, None, system_names) for x in a["args"]]}
    if k == "call":
        return {"op": a["name"], "args": [conv(x, style, None, system_names) for x in a["args"]]}
    if k in ("member", "index"):
        # system identifier: dotted chain of names
        chain = []
        cur = a
        while cur["k"] == "member":
            chain.append(cur["name"])
            cur = cur["base"]
        if cur["k"] == "id" and not cur["q"]:
            chain.append(cur["v"])
            dotted = ".".join(reversed(chain))
            if k == "member" and (chain[-1] in SYS_ROOTS or dotted in system_names):
                return {"sysId": dotted}
        if k == "member":
            return {"op": ".", "args": [conv(a["base"], style, None, system_names), a["name"]]}
        return {"op": "[]", "args": [conv(a["base"], style, None, system_names), conv(a["idx"], style, None, system_names)]}
    if k == "inst":
        return conv_instance(a, style, system_names)
    raise EvalError("cannot convert node " + k)


SCALAR_KEYS = {"opacity", "zOrder", "width", "dashOffset"}


def conv_instance(a, style, system_names):
    obj = {}
    cls = a["cls"]
    if cls:
        obj["type"] = cls
    for path, expr in a["members"]:
        if path is None:
            raise EvalError("positional member in instance is not supported")
        last = path[-1][1] if path[-1][0] == "m" else None
        v = conv(expr, style, last, system_names)
        if isinstance(v, (list,)) and expr["k"] == "tuple" and last in SCALAR_KEYS | {"size"} and not (cls == "Image" and last == "size"):
            raise EvalError("a tuple of %d values where a single value is expected for `%s`" % (len(v), last))
        if isinstance(v, dict) and expr["k"] == "tuple" and last == "size" and cls != "Image":
            raise EvalError("a tuple where a single value is expected for `size`")
        set_literal(obj, path, v)
    return obj


def set_literal(obj, path, v):
    cur = obj
    for i, (kind, name) in enumerate(path):
        last = i == len(path) - 1
        if kind != "m":
            raise EvalError("index inside an instance literal is not supported")
        if last:
            cur[name] = v
        else:
            nxt = cur.get(name)
            if nxt is None:
                nxt = {}
                cur[name] = nxt
            if not isinstance(nxt, dict):
                raise EvalError("cannot set a member of a non-object")
            cur = nxt


# ---------------------------------------------------------------- evaluation
def is_num(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def is_int(x):
    return isinstance(x, int) and not isinstance(x, bool)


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
    if isinstance(e, dict):
        if "property" in e:
            return ctx.properties.get(e["property"])
        if "sysId" in e:
            return ctx.system.get(e["sysId"])
        if "$ref" in e:
            name = e["$ref"].rsplit("/", 1)[-1]
            if name in ctx.variables:
                return ev_value(ctx.variables[name], ctx)
            if name in ctx.definitions:
                return ev_value(ctx.definitions[name], ctx)
            raise EvalError("undefined variable " + name)
        if "op" in e:
            return ev_op(e["op"], e.get("args", []), ctx)
    raise EvalError("cannot evaluate " + json.dumps(e))


def ev_value(v, ctx):
    return ev(v, ctx)


def kleene_and(vals):
    if any(v is False for v in vals):
        return False
    if any(v is None for v in vals):
        return None
    return True


def kleene_or(vals):
    if any(v is True for v in vals):
        return True
    if any(v is None for v in vals):
        return None
    return False


def cmp_vals(a, b):
    """return -1/0/1 or None when not comparable"""
    if a is None or b is None:
        return None
    if is_num(a) and is_num(b):
        return (a > b) - (a < b)
    if isinstance(a, str) and isinstance(b, str):
        return (a > b) - (a < b)
    if isinstance(a, bool) and isinstance(b, bool):
        return (a > b) - (a < b)
    return None


def vals_equal(a, b):
    if is_num(a) and is_num(b):
        return a == b
    if type(a) != type(b):
        return False
    if isinstance(a, list):
        return len(a) == len(b) and all(vals_equal(x, y) for x, y in zip(a, b))
    return a == b


def trunc_div(a, b):
    if is_int(a) and is_int(b):
        q = abs(a) // abs(b)
        return q if (a >= 0) == (b >= 0) else -q
    return int(math.trunc(a / b))


def like_to_regex(p):
    out = []
    i = 0
    while i < len(p):
        c = p[i]
        if c == "\\" and i + 1 < len(p):
            out.append(re.escape(p[i + 1]))
            i += 2
            continue
        if c == "%":
            out.append(".*")
        elif c == "_":
            out.append(".")
        else:
            out.append(re.escape(c))
        i += 1
    return re.compile("".join(out), re.S)


def accenti(s):
    out = []
    for ch in s:
        cp = ord(ch)
        if 0x3040 <= cp <= 0x30FF:  # kana: dakuten/handakuten are not removed
            out.append(ch)
            continue
        dec = unicodedata.normalize("NFD", ch)
        base = [c for c in dec if not unicodedata.combining(c)]
        if len(base) == 1:
            ch2 = base[0]
        else:
            ch2 = ch
        name = unicodedata.name(ch2, "")
        if " WITH " in name:
            try:
                ch2 = unicodedata.lookup(name.split(" WITH ")[0])
            except KeyError:
                pass
        elif "KHAKASSIAN CHE" in name:
            try:
                ch2 = unicodedata.lookup(name.replace("KHAKASSIAN ", ""))
            except KeyError:
                pass
        out.append(ch2)
    return "".join(out)


def splitmix64(x):
    M = (1 << 64) - 1
    x = (x + 0x9E3779B97F4A7C15) & M
    z = x
    z = ((z ^ (z >> 30)) * 0xBF58476D1CE4E5B9) & M
    z = ((z ^ (z >> 27)) * 0x94D049BB133111EB) & M
    return z ^ (z >> 31)


def seeded_random(seed, n):
    M = (1 << 64) - 1
    h = splitmix64((seed & M) ^ splitmix64(n & M))
    return (h >> 11) / float(1 << 53)


FMT_RE = re.compile(r"%([-+ #0]*)(\d+)?(?:\.(\d+))?(hh|h|ll|l|L|z|j|t)?([diouxXeEfFgGcsp%])")


def c_format(f, args):
    out = []
    pos = 0
    ai = 0
    for m in FMT_RE.finditer(f):
        out.append(f[pos:m.start()])
        pos = m.end()
        conv_ = m.group(5)
        if conv_ == "%":
            out.append("%")
            continue
        if ai >= len(args):
            return None
        a = args[ai]
        ai += 1
        spec = "%" + (m.group(1) or "") + (m.group(2) or "") + ("." + m.group(3) if m.group(3) is not None else "") + conv_
        if conv_ in "diouxX":
            if not is_int(a):
                return None
            out.append((spec.replace("u", "d").replace("i", "d")) % a)
        elif conv_ in "eEfFgG":
            if not is_num(a):
                return None
            out.append(spec % a)
        elif conv_ == "s":
            if not isinstance(a, str):
                return None
            out.append(spec % a)
        elif conv_ == "c":
            if isinstance(a, str) and len(a) == 1:
                out.append(a)
            elif is_int(a):
                out.append(chr(a))
            else:
                return None
        else:
            return None
    out.append(f[pos:])
    if ai != len(args):
        return None
    return "".join(out)


def round_half_away(x):
    if math.isnan(x) or math.isinf(x):
        return None
    a = abs(x)
    r = math.floor(a)
    if a - r >= 0.5:
        r += 1
    return int(r) if x >= 0 else -int(r)


def to_int_result(v):
    if v is None:
        return None
    if abs(v) >= 2 ** 63:
        return None
    return v


NUM1 = {"abs", "acos", "asin", "atan", "ceil", "cos", "cosh", "exp", "floor", "log", "log10", "round", "sin",
        "sinh", "sqrt", "tan", "tanh"}


def fn1(name, x):
    if name == "abs":
        return abs(x)
    if name == "acos":
        return math.acos(x) if -1 <= x <= 1 else None
    if name == "asin":
        return math.asin(x) if -1 <= x <= 1 else None
    if name == "atan":
        return math.atan(x)
    if name == "ceil":
        if isinstance(x, float) and (math.isnan(x) or math.isinf(x)):
            return None
        return to_int_result(math.ceil(x))
    if name == "floor":
        if isinstance(x, float) and (math.isnan(x) or math.isinf(x)):
            return None
        return to_int_result(math.floor(x))
    if name == "round":
        if isinstance(x, float):
            return to_int_result(round_half_away(x))
        return x
    if name == "cos":
        return math.cos(x)
    if name == "cosh":
        return math.cosh(x)
    if name == "exp":
        return math.exp(x)
    if name == "log":
        return math.log(x) if x > 0 else None
    if name == "log10":
        return math.log10(x) if x > 0 else None
    if name == "sin":
        return math.sin(x)
    if name == "sinh":
        return math.sinh(x)
    if name == "sqrt":
        return math.sqrt(x) if x >= 0 else None
    if name == "tan":
        return math.tan(x)
    if name == "tanh":
        return math.tanh(x)


def power(a, b):
    if a == 0 and b < 0:
        return None
    if a < 0 and not float(b).is_integer():
        return None
    try:
        if is_int(a) and is_int(b) and b >= 0:
            r = a ** b
            return r
        return float(a) ** float(b)
    except (OverflowError, ZeroDivisionError):
        return None


def ev_op(op, args, ctx):
    # --- logic (lazy not needed)
    if op == "and":
        return kleene_and([ev(a, ctx) for a in args])
    if op == "or":
        return kleene_or([ev(a, ctx) for a in args])
    if op == "not":
        v = ev(args[0], ctx)
        return None if v is None else (not v)
    if op == "isNull":
        return ev(args[0], ctx) is None
    if op == "?:":
        c = ev(args[0], ctx)
        return ev(args[1], ctx) if c is True else ev(args[2], ctx)
    if op in ("=", "<>", "<", ">", "<=", ">="):
        a, b = ev(args[0], ctx), ev(args[1], ctx)
        if a is None or b is None:
            return None
        if op == "=":
            return vals_equal(a, b)
        if op == "<>":
            return not vals_equal(a, b)
        c = cmp_vals(a, b)
        if c is None:
            return None
        return {"<": c < 0, ">": c > 0, "<=": c <= 0, ">=": c >= 0}[op]
    if op == "between":
        x, lo, hi = (ev(a, ctx) for a in args)
        c1, c2 = cmp_vals(x, lo), cmp_vals(x, hi)
        if c1 is None or c2 is None:
            return None
        return c1 >= 0 and c2 <= 0
    if op == "in":
        x = ev(args[0], ctx)
        lst = ev(args[1], ctx)
        if not isinstance(lst, list):
            return None
        if len(lst) == 0:
            return False
        if x is None:
            return None
        found_null = False
        for y in lst:
            if y is None:
                found_null = True
            elif vals_equal(x, y):
                return True
        return None if found_null else False
    if op == "like":
        a, b = ev(args[0], ctx), ev(args[1], ctx)
        if not isinstance(a, str) or not isinstance(b, str):
            return None
        return like_to_regex(b).fullmatch(a) is not None
    if op == "[]":
        a, i = ev(args[0], ctx), ev(args[1], ctx)
        if isinstance(a, list) and is_int(i) and 0 <= i < len(a):
            return a[i]
        return None
    if op == ".":
        a = ev(args[0], ctx)
        return a.get(args[1]) if isinstance(a, dict) else None
    # --- arithmetic
    if op in ("+", "-", "*", "/", "%", "div", "^"):
        vals = [ev(a, ctx) for a in args]
        if op == "-" and len(vals) == 1:
            v = vals[0]
            return None if (v is None or not is_num(v)) else -v
        if len(vals) != 2:
            raise EvalError("operator %s needs two operands" % op)
        a, b = vals
        if a is None or b is None or not is_num(a) or not is_num(b):
            return None
        if op == "+":
            return a + b
        if op == "-":
            return a - b
        if op == "*":
            return a * b
        if op == "/":
            return None if b == 0 else a / b
        if op == "div":
            return None if b == 0 else trunc_div(a, b)
        if op == "%":
            if b == 0:
                return None
            if is_int(a) and is_int(b):
                return a - b * trunc_div(a, b)
            return math.fmod(a, b)
        if op == "^":
            return power(a, b)
    # --- functions
    return ev_function(op, [ev(a, ctx) for a in args])


def ev_function(name, a):
    n = len(a)
    if name in NUM1:
        if n != 1 or not is_num(a[0]):
            return None
        try:
            return fn1(name, a[0])
        except (OverflowError, ValueError):
            return None
    if name == "atan2":
        if n != 2 or not all(is_num(x) for x in a):
            return None
        return math.atan2(a[0], a[1])
    if name == "pow":
        if n != 2 or not all(is_num(x) for x in a):
            return None
        return power(a[0], a[1])
    if name in ("max", "min"):
        if n < 1 or not all(is_num(x) for x in a):
            return None
        return max(a) if name == "max" else min(a)
    if name == "random":
        if n != 0:
            return None
        import random
        return random.random()
    if name == "seededRandom":
        if n != 2 or not all(is_int(x) for x in a):
            return None
        return seeded_random(a[0], a[1])
    if name in ("contains", "startsWith", "endsWith"):
        if n != 2 or not all(isinstance(x, str) for x in a):
            return None
        return {"contains": a[1] in a[0], "startsWith": a[0].startswith(a[1]), "endsWith": a[0].endswith(a[1])}[name]
    if name in ("a_containedBy", "a_contains", "a_equals", "a_overlaps"):
        if n != 2 or not all(isinstance(x, list) for x in a):
            return None
        x, y = a
        inn = lambda e, arr: any(vals_equal(e, z) for z in arr)
        if name == "a_containedBy":
            return all(inn(e, y) for e in x)
        if name == "a_contains":
            return all(inn(e, x) for e in y)
        if name == "a_equals":
            return len(x) == len(y) and all(vals_equal(p, q) for p, q in zip(x, y))
        return any(inn(e, y) for e in x)
    if name in ("casei", "accenti", "lowerCase", "upperCase"):
        if n != 1 or not isinstance(a[0], str):
            return None
        s = a[0]
        return {"casei": lambda: s.casefold(), "accenti": lambda: accenti(s), "lowerCase": lambda: s.lower(),
                "upperCase": lambda: s.upper()}[name]()
    if name == "concatenate":
        if n != 2 or not all(isinstance(x, str) for x in a):
            return None
        return a[0] + a[1]
    if name == "substitute":
        if n != 3 or not all(isinstance(x, str) for x in a):
            return None
        return a[0] if a[1] == "" else a[0].replace(a[1], a[2])
    if name == "format":
        if n < 1 or not isinstance(a[0], str):
            return None
        return c_format(a[0], a[1:])
    raise EvalError("unknown function " + name)
