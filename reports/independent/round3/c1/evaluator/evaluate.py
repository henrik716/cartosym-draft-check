"""Evaluation of CartoSym-JSON (CQL2-JSON based) expressions, written from clauses 7, 13, 14, 15."""
import hashlib
import math
import random as _random
import struct
import unicodedata

KNOWN_SYSIDS_PREFIXES = ("viz", "dataLayer", "feature", "capabilities", "vendor")


class EvalError(Exception):
    pass


def is_num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def is_int(v):
    return isinstance(v, int) and not isinstance(v, bool)


def values_equal(a, b):
    """Equality without NULL handling: numbers compare by value, booleans only with booleans."""
    if is_num(a) and is_num(b):
        return a == b
    if isinstance(a, bool) and isinstance(b, bool):
        return a == b
    if isinstance(a, str) and isinstance(b, str):
        return a == b
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(values_equal(x, y) for x, y in zip(a, b))
    if isinstance(a, dict) and isinstance(b, dict):
        return a == b
    return False


def num_result(x):
    """Return NULL for results that are not finite numbers."""
    if isinstance(x, float) and (math.isnan(x) or math.isinf(x)):
        return None
    return x


def to_integer(x):
    if isinstance(x, float) and (math.isnan(x) or math.isinf(x)):
        return None
    v = int(x)
    if not (-2 ** 63 <= v < 2 ** 63):
        return None
    return v


# ---------------------------------------------------------------- accenti
NO_STRIP = {"゙", "゚"}  # Japanese dakuten and handakuten are not removed (clause 15 NOTE)


def _fold_char(ch):
    """Fold a letter that Unicode does not decompose, e.g. O WITH STROKE -> O (clause 15 NOTE)."""
    try:
        name = unicodedata.name(ch)
    except ValueError:
        return ch
    if " WITH " in name:
        base_name = name.split(" WITH ")[0]
        try:
            base = unicodedata.lookup(base_name)
            if len(base) == 1:
                return base
        except KeyError:
            pass
    return ch


def accenti(s):
    out = []
    for ch in unicodedata.normalize("NFD", s):
        if unicodedata.combining(ch) and ch not in NO_STRIP:
            continue
        out.append(_fold_char(ch))
    return unicodedata.normalize("NFC", "".join(out))


def casei(s):
    return s.casefold()


# ---------------------------------------------------------------- like
def like(text, pattern):
    """`%` any sequence, `_` one character, backslash makes the next character match only itself."""
    toks = []
    i = 0
    while i < len(pattern):
        c = pattern[i]
        if c == "\\" and i + 1 < len(pattern):
            toks.append(("lit", pattern[i + 1]))
            i += 2
            continue
        if c == "%":
            toks.append(("any",))
        elif c == "_":
            toks.append(("one",))
        else:
            toks.append(("lit", c))
        i += 1
    # dynamic programming match
    n = len(text)
    dp = [False] * (n + 1)
    dp[0] = True
    for tk in toks:
        nd = [False] * (n + 1)
        if tk[0] == "any":
            acc = False
            for j in range(n + 1):
                acc = acc or dp[j]
                nd[j] = acc
        else:
            for j in range(n):
                if dp[j] and (tk[0] == "one" or text[j] == tk[1]):
                    nd[j + 1] = True
        dp = nd
    return dp[n]


# ---------------------------------------------------------------- printf
def c_format(fmt, args):
    """format(f, ...): conversion specifiers of C printf; NULL if the arguments do not match."""
    out = []
    i = 0
    ai = 0
    while i < len(fmt):
        c = fmt[i]
        if c != "%":
            out.append(c)
            i += 1
            continue
        j = i + 1
        if j < len(fmt) and fmt[j] == "%":
            out.append("%")
            i = j + 1
            continue
        while j < len(fmt) and fmt[j] in "-+ #0":
            j += 1
        while j < len(fmt) and fmt[j].isdigit():
            j += 1
        if j < len(fmt) and fmt[j] == ".":
            j += 1
            while j < len(fmt) and fmt[j].isdigit():
                j += 1
        while j < len(fmt) and fmt[j] in "hlLqjzt":
            j += 1
        if j >= len(fmt):
            return None
        conv = fmt[j]
        spec = "".join(ch for ch in fmt[i:j] if ch not in "hlLqjzt") + conv
        if ai >= len(args):
            return None
        a = args[ai]
        ai += 1
        if conv in "di":
            if not is_int(a):
                return None
            out.append((spec[:-1] + "d") % a)
        elif conv in "uxXo":
            if not is_int(a):
                return None
            out.append((spec[:-1] + ("d" if conv == "u" else conv)) % a)
        elif conv in "feEgGaA":
            if not is_num(a):
                return None
            if conv in "aA":
                out.append(float(a).hex())
            else:
                out.append(spec % float(a))
        elif conv == "s":
            if not isinstance(a, str):
                return None
            out.append(spec % a)
        elif conv == "c":
            if isinstance(a, str) and len(a) == 1:
                out.append(a)
            elif is_int(a):
                out.append(chr(a))
            else:
                return None
        else:
            return None
        i = j + 1
    if ai != len(args):
        return None
    return "".join(out)


# ---------------------------------------------------------------- functions
def _seeded_random(seed, n):
    h = hashlib.sha256(struct.pack(">qq", seed, n)).digest()
    return int.from_bytes(h[:8], "big") / 2.0 ** 64


def _round_half_away(x):
    r = math.floor(abs(x) + 0.5)
    return to_integer(r if x >= 0 else -r)


def _math1(f, domain=None):
    def fn(args):
        if len(args) != 1 or not is_num(args[0]):
            return None
        x = args[0]
        if domain is not None and not domain(x):
            return None
        try:
            return num_result(f(x))
        except (ValueError, OverflowError):
            return None
    return fn


def _pow_values(x, y):
    if x == 0 and y < 0:
        return None
    if x < 0 and not (is_int(y) or float(y).is_integer()):
        return None
    try:
        if is_int(x) and is_int(y) and y >= 0:
            return x ** y
        return num_result(math.pow(x, y))
    except (OverflowError, ValueError, ZeroDivisionError):
        return None


def _fn_pow(args):
    if len(args) != 2 or not all(is_num(a) for a in args):
        return None
    return _pow_values(args[0], args[1])


def _fn_minmax(f):
    def fn(args):
        if len(args) < 1 or not all(is_num(a) for a in args):
            return None
        return f(args)
    return fn


def _fn_atan2(args):
    if len(args) != 2 or not all(is_num(a) for a in args):
        return None
    return math.atan2(args[0], args[1])


def _fn_int1(f):
    def fn(args):
        if len(args) != 1 or not is_num(args[0]):
            return None
        x = args[0]
        if isinstance(x, float) and (math.isnan(x) or math.isinf(x)):
            return None
        return f(x)
    return fn


def _fn_random(args):
    if len(args) != 0:
        return None
    return _random.random()


def _fn_seeded(args):
    if len(args) != 2 or not all(is_int(a) for a in args):
        return None
    return _seeded_random(args[0], args[1])


def _text_fn(n, f):
    def fn(args):
        if len(args) != n or not all(isinstance(a, str) for a in args):
            return None
        return f(*args)
    return fn


def _array_fn(f):
    def fn(args):
        if len(args) != 2 or not all(isinstance(a, list) for a in args):
            return None
        return f(args[0], args[1])
    return fn


def _elem_in(x, arr):
    return any(values_equal(x, y) for y in arr)


def _fn_format(args):
    if len(args) < 1 or not isinstance(args[0], str):
        return None
    return c_format(args[0], args[1:])


FUNCTIONS = {
    "abs": _fn_int1(lambda x: abs(x)),
    "acos": _math1(math.acos, lambda x: -1 <= x <= 1),
    "asin": _math1(math.asin, lambda x: -1 <= x <= 1),
    "atan": _math1(math.atan),
    "atan2": _fn_atan2,
    "ceil": _fn_int1(lambda x: to_integer(math.ceil(x))),
    "cos": _math1(math.cos),
    "cosh": _math1(math.cosh),
    "exp": _math1(math.exp),
    "floor": _fn_int1(lambda x: to_integer(math.floor(x))),
    "log": _math1(math.log, lambda x: x > 0),
    "log10": _math1(math.log10, lambda x: x > 0),
    "max": _fn_minmax(max),
    "min": _fn_minmax(min),
    "pow": _fn_pow,
    "random": _fn_random,
    "round": _fn_int1(_round_half_away),
    "seededRandom": _fn_seeded,
    "sin": _math1(math.sin),
    "sinh": _math1(math.sinh),
    "sqrt": _math1(math.sqrt, lambda x: x >= 0),
    "tan": _math1(math.tan),
    "tanh": _math1(math.tanh),
    "contains": _text_fn(2, lambda a, b: b in a),
    "startsWith": _text_fn(2, lambda a, b: a.startswith(b)),
    "endsWith": _text_fn(2, lambda a, b: a.endswith(b)),
    "casei": _text_fn(1, casei),
    "accenti": _text_fn(1, accenti),
    "lowerCase": _text_fn(1, lambda s: s.lower()),
    "upperCase": _text_fn(1, lambda s: s.upper()),
    "concatenate": _text_fn(2, lambda a, b: a + b),
    "substitute": _text_fn(3, lambda s, a, b: s.replace(a, b) if a else s),
    "format": _fn_format,
    "a_containedBy": _array_fn(lambda a, b: all(_elem_in(x, b) for x in a)),
    "a_contains": _array_fn(lambda a, b: all(_elem_in(x, a) for x in b)),
    "a_equals": _array_fn(lambda a, b: values_equal(a, b)),
    "a_overlaps": _array_fn(lambda a, b: any(_elem_in(x, b) for x in a)),
}


# ---------------------------------------------------------------- evaluator
class Context:
    def __init__(self, properties=None, system=None, definitions=None, variables=None):
        self.properties = properties or {}
        self.system = system or {}
        self.definitions = definitions or {}
        self.variables = variables or {}
        self._resolving = set()


def _compare(op, a, b):
    if a is None or b is None:
        return None
    if op == "=":
        return values_equal(a, b)
    if op == "<>":
        return not values_equal(a, b)
    if is_num(a) and is_num(b) or isinstance(a, str) and isinstance(b, str):
        return {"<": a < b, ">": a > b, "<=": a <= b, ">=": a >= b}[op]
    raise EvalError(f"operands of {op} cannot be ordered: {type(a).__name__} and {type(b).__name__}")


def _as_bool(v, op):
    if v is None or isinstance(v, bool):
        return v
    raise EvalError(f"operand of {op} is not a boolean")


def _arith(op, a, b):
    if a is None or b is None:
        return None
    if not (is_num(a) and is_num(b)):
        raise EvalError(f"operands of {op} are not numbers")
    if op == "+":
        return num_result(a + b)
    if op == "-":
        return num_result(a - b)
    if op == "*":
        return num_result(a * b)
    if op == "/":
        if b == 0:
            return None
        return num_result(a / b) if not (is_int(a) and is_int(b)) else num_result(a / b)
    if op == "div":
        if b == 0:
            return None
        q = a / b
        q = math.trunc(q) if not (is_int(a) and is_int(b)) else (abs(a) // abs(b)) * (1 if (a >= 0) == (b >= 0) else -1)
        return to_integer(q)
    if op == "%":
        if b == 0:
            return None
        if is_int(a) and is_int(b):
            q = (abs(a) // abs(b)) * (1 if (a >= 0) == (b >= 0) else -1)
            return a - b * q
        return num_result(math.fmod(a, b))
    if op == "^":
        return _pow_values(a, b)
    raise EvalError(f"unknown arithmetic operator {op}")


def evaluate(e, ctx):
    if e is None or isinstance(e, (bool, int, float, str)):
        return e
    if isinstance(e, list):
        return [evaluate(x, ctx) for x in e]
    if not isinstance(e, dict):
        raise EvalError(f"cannot evaluate {e!r}")
    if "op" in e:
        return _op(e["op"], e.get("args", []), ctx)
    if "property" in e:
        return ctx.properties.get(e["property"])
    if "sysId" in e:
        sid = e["sysId"]
        if sid.split(".")[0] not in KNOWN_SYSIDS_PREFIXES:
            raise EvalError(f"unknown System Identifier {sid!r}")
        if sid not in ctx.system:
            raise EvalError(f"no value for System Identifier {sid!r}")
        return ctx.system[sid]
    if "$ref" in e:
        ref = e["$ref"]
        prefix = "#/$variables/"
        if not ref.startswith(prefix):
            raise EvalError(f"unsupported reference {ref}")
        name = ref[len(prefix):]
        if name in ctx.variables:
            return ctx.variables[name]
        if name in ctx.definitions:
            if name in ctx._resolving:
                raise EvalError(f"variable {name} is defined in terms of itself")
            ctx._resolving.add(name)
            try:
                return evaluate(ctx.definitions[name], ctx)
            finally:
                ctx._resolving.discard(name)
        raise EvalError(f"undefined variable {name}")
    # instance literal / unit value: its members are evaluated
    return {k: evaluate(v, ctx) if k != "type" else v for k, v in e.items()}


def _op(op, args, ctx):
    if op in ("and", "or"):
        vals = [_as_bool(evaluate(a, ctx), op) for a in args]
        if op == "and":
            if any(v is False for v in vals):
                return False
            if any(v is None for v in vals):
                return None
            return True
        if any(v is True for v in vals):
            return True
        if any(v is None for v in vals):
            return None
        return False
    if op == "not":
        if len(args) != 1:
            raise EvalError("not takes one argument")
        v = _as_bool(evaluate(args[0], ctx), op)
        return None if v is None else not v
    if op == "?:":
        if len(args) != 3:
            raise EvalError("?: takes three arguments")
        c = evaluate(args[0], ctx)
        return evaluate(args[1], ctx) if c is True else evaluate(args[2], ctx)
    if op in ("=", "<>", "<", ">", "<=", ">="):
        if len(args) != 2:
            raise EvalError(f"{op} takes two arguments")
        return _compare(op, evaluate(args[0], ctx), evaluate(args[1], ctx))
    if op == "isNull":
        return evaluate(args[0], ctx) is None
    if op == "like":
        a, p = evaluate(args[0], ctx), evaluate(args[1], ctx)
        if a is None or p is None:
            return None
        if not (isinstance(a, str) and isinstance(p, str)):
            raise EvalError("like needs text operands")
        return like(a, p)
    if op == "between":
        x, lo, hi = (evaluate(a, ctx) for a in args)
        if x is None or lo is None or hi is None:
            return None
        if not all(is_num(v) for v in (x, lo, hi)):
            raise EvalError("between needs numeric operands")
        return lo <= x <= hi
    if op == "in":
        x = evaluate(args[0], ctx)
        arr = evaluate(args[1], ctx)
        if not isinstance(arr, list):
            raise EvalError("the right operand of in is not an array")
        if len(arr) == 0:
            return False
        if x is None:
            return None
        if any(y is not None and values_equal(x, y) for y in arr):
            return True
        if any(y is None for y in arr):
            return None
        return False
    if op == "-" and len(args) == 1:
        v = evaluate(args[0], ctx)
        if v is None:
            return None
        if not is_num(v):
            raise EvalError("operand of negation is not a number")
        return -v
    if op in ("+", "-", "*", "/", "div", "%", "^"):
        if len(args) != 2:
            raise EvalError(f"{op} takes two arguments")
        return _arith(op, evaluate(args[0], ctx), evaluate(args[1], ctx))
    if op == "[]":
        base, idx = evaluate(args[0], ctx), evaluate(args[1], ctx)
        if base is None or idx is None:
            return None
        if not isinstance(base, list) or not is_int(idx):
            raise EvalError("indexing needs an array and an integer")
        if 0 <= idx < len(base):
            return base[idx]
        return None
    if op in FUNCTIONS:
        vals = [evaluate(a, ctx) for a in args]
        return FUNCTIONS[op](vals)
    raise EvalError(f"unknown function or operator {op!r}")
