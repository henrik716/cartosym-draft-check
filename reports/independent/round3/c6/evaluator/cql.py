"""Tokenizer, parser and evaluator for CartoSym-CSS / CQL2-Text expressions.

The parser turns a CartoSym-CSS expression into the CQL2-JSON shape
(operations as {"op", "args"}, {"property"}, {"sysId"}, {"$ref"}, JSON
literals and lists). The evaluator works on that shape only.
"""
import math
import random
import re
import unicodedata


class EvalError(Exception):
    """The expression is invalid or cannot be evaluated (result: error)."""


class Lit:
    """A numeric literal before finalisation (keeps sign and unit)."""

    def __init__(self, v, signed=False, unit=None):
        self.v = v
        self.signed = signed
        self.unit = unit


KEYWORDS = {"and", "or", "not", "in", "like", "between", "is", "div",
            "true", "false", "null"}
UNITS = {"px", "m", "ft", "pc", "pt", "em", "inch", "cm", "mm"}
SYSID_ROOTS = {"viz", "dataLayer", "capabilities", "feature", "visualization"}
# identifiers of the schema's knownSysId (Part 1); used only for the
# "known but not provided" case.
KNOWN_SYSIDS = {
    "dataLayer", "dataLayer.id", "dataLayer.type", "dataLayer.features",
    "dataLayer.featuresGeometry", "dataLayer.featuresGeometryDimension",
    "feature", "feature.id", "feature.geometry", "feature.geometryDimension",
    "feature.pass", "viz", "viz.sd", "viz.pass", "viz.date", "viz.date.day",
    "viz.date.month", "viz.date.year", "viz.dateTime", "viz.timeInterval",
}


class Tok:
    __slots__ = ("kind", "val", "ws", "pos")

    def __init__(self, kind, val, ws, pos):
        self.kind, self.val, self.ws, self.pos = kind, val, ws, pos

    def __repr__(self):
        return f"Tok({self.kind},{self.val!r},ws={self.ws})"


NUM_RE = re.compile(r"(\d+\.\d*|\.\d+|\d+)([eE][+-]?\d+)?")
IDENT_RE = re.compile(r"[A-Za-z_À-￿][A-Za-z0-9_̀-ͯÀ-￿]*")
HEX_RE = re.compile(r"#[0-9a-fA-F]+")


def tokenize(text):
    toks = []
    i = 0
    n = len(text)
    ws = False
    while i < n:
        c = text[i]
        if c in " \t\r\n":
            ws = True
            i += 1
            continue
        if text.startswith("/*", i):
            j = text.find("*/", i + 2)
            if j < 0:
                raise EvalError("unterminated comment")
            i = j + 2
            ws = True
            continue
        if text.startswith("//", i):
            j = text.find("\n", i)
            i = n if j < 0 else j
            ws = True
            continue
        if c == "'":
            j = i + 1
            buf = []
            while True:
                if j >= n:
                    raise EvalError("unterminated text literal")
                if text[j] == "'":
                    if j + 1 < n and text[j + 1] == "'":
                        buf.append("'")
                        j += 2
                        continue
                    break
                if text[j] == "\\" and j + 1 < n and text[j + 1] == "'":
                    buf.append("'")
                    j += 2
                    continue
                buf.append(text[j])
                j += 1
            toks.append(Tok("STR", "".join(buf), ws, i))
            i = j + 1
            ws = False
            continue
        if c == '"':
            j = text.find('"', i + 1)
            if j < 0:
                raise EvalError("unterminated quoted identifier")
            toks.append(Tok("QIDENT", text[i + 1:j], ws, i))
            i = j + 1
            ws = False
            continue
        if c == "#":
            m = HEX_RE.match(text, i)
            if m:
                toks.append(Tok("HEX", m.group(0), ws, i))
                i = m.end()
                ws = False
                continue
        if c == "-" and i + 1 < n and (text[i + 1].isdigit() or
                                       (text[i + 1] == "." and i + 2 < n and text[i + 2].isdigit())):
            m = NUM_RE.match(text, i + 1)
            if ws:
                # a '-' after whitespace and right before a number is the sign
                # of that number (grammar token NEGATIVE_NUMERIC_LITERAL)
                toks.append(Tok("NEG", -_num(m.group(0)), ws, i))
                i = m.end()
                ws = False
                continue
            toks.append(Tok("OP", "-", ws, i))
            i += 1
            ws = False
            continue
        if c.isdigit() or (c == "." and i + 1 < n and text[i + 1].isdigit()):
            m = NUM_RE.match(text, i)
            toks.append(Tok("NUM", _num(m.group(0)), ws, i))
            i = m.end()
            ws = False
            continue
        if c == "@":
            toks.append(Tok("AT", "@", ws, i))
            i += 1
            ws = False
            continue
        m = IDENT_RE.match(text, i)
        if m:
            toks.append(Tok("IDENT", m.group(0), ws, i))
            i = m.end()
            ws = False
            continue
        two = text[i:i + 2]
        if two in ("<>", "<=", ">="):
            toks.append(Tok("OP", two, ws, i))
            i += 2
            ws = False
            continue
        if c in "()[]{},;:?=<>+-*/%^.":
            toks.append(Tok("OP", c, ws, i))
            i += 1
            ws = False
            continue
        raise EvalError(f"unexpected character {c!r} at {i}")
    toks.append(Tok("EOF", None, True, n))
    return toks


def _num(s):
    if "." in s or "e" in s or "E" in s:
        return float(s)
    return int(s)


# binding powers: higher binds tighter (CartoSym-CSS clause 16 priority table)
BP_OR, BP_AND, BP_NOT, BP_BETWEEN, BP_CMP = 10, 20, 30, 40, 50
BP_ADD, BP_MUL, BP_UNARY, BP_POW, BP_POST = 60, 70, 80, 90, 100


class Parser:
    def __init__(self, toks, css=False):
        self.t = toks
        self.i = 0
        self.css = css

    def peek(self, k=0):
        j = self.i + k
        return self.t[j] if j < len(self.t) else self.t[-1]

    def next(self):
        tok = self.peek()
        self.i += 1
        return tok

    def op(self, tok, v):
        return tok.kind == "OP" and tok.val == v

    def kw(self, tok, *vs):
        return tok.kind == "IDENT" and tok.val.lower() in vs

    def expect_op(self, v):
        tok = self.next()
        if not self.op(tok, v):
            raise EvalError(f"expected '{v}' but found {tok.val!r}")
        return tok

    def parse_top(self):
        e = self.parse_expr(0)
        if self.peek().kind != "EOF":
            raise EvalError(f"unexpected token {self.peek().val!r}")
        return e

    def infix_info(self, t):
        if t.kind == "OP":
            v = t.val
            if v == "?":
                return (5, "cond", 1)
            if v == ".":
                return (BP_POST, "member", 1)
            if v == "[":
                return (BP_POST, "index", 1)
            if v == "^":
                return (BP_POW, "bin", 1)
            if v in ("*", "/", "%"):
                return (BP_MUL, "bin", 1)
            if v in ("+", "-"):
                return (BP_ADD, "bin", 1)
            if v in ("=", "<>", "<", "<=", ">", ">="):
                return (BP_CMP, "bin", 1)
            return None
        if t.kind == "IDENT":
            lw = t.val.lower()
            if lw == "or":
                return (BP_OR, "bin", 1)
            if lw == "and":
                return (BP_AND, "bin", 1)
            if lw == "div":
                return (BP_MUL, "bin", 1)
            if lw in ("in", "like", "is"):
                return (BP_CMP, "bin", 1)
            if lw == "between":
                return (BP_BETWEEN, "between", 1)
            if lw == "not":
                nxt = self.peek(1)
                if nxt.kind == "IDENT" and nxt.val.lower() in ("in", "like"):
                    return (BP_CMP, "notcmp", 2)
                if nxt.kind == "IDENT" and nxt.val.lower() == "between":
                    return (BP_BETWEEN, "notbetween", 2)
        return None

    def parse_expr(self, min_bp):
        left = self.prefix()
        while True:
            t = self.peek()
            info = self.infix_info(t)
            if info is None or info[0] <= min_bp:
                break
            bp, kind, width = info
            if kind == "cond":
                self.next()
                then = self.parse_expr(0)
                self.expect_op(":")
                els = self.parse_expr(4)
                left = {"op": "?:", "args": [left, then, els]}
            elif kind == "member":
                self.next()
                name = self.next()
                if name.kind != "IDENT":
                    raise EvalError("member name expected")
                base = _unwrap_group(left)
                if isinstance(base, dict) and "property" in base:
                    left = {"sysId": base["property"] + "." + name.val}
                elif isinstance(base, dict) and "sysId" in base:
                    left = {"sysId": base["sysId"] + "." + name.val}
                else:
                    raise EvalError("member access on a non-identifier")
            elif kind == "index":
                self.next()
                idx = self.parse_expr(0)
                self.expect_op("]")
                left = {"op": "index", "args": [left, idx]}
            elif kind == "bin":
                opTok = self.next()
                op = opTok.val if opTok.kind == "OP" else opTok.val.lower()
                if op == "is":
                    if self.kw(self.peek(), "not"):
                        self.next()
                        rhs = self.parse_expr(bp)
                        left = {"op": "not", "args": [{"op": "isNull", "args": [left, ]}]} \
                            if _is_null_lit(rhs) else _bad_is()
                    else:
                        rhs = self.parse_expr(bp)
                        left = {"op": "isNull", "args": [left]} if _is_null_lit(rhs) else _bad_is()
                    continue
                if op == "in":
                    rhs = _in_rhs(self.parse_expr(bp))
                    left = {"op": "in", "args": [left, rhs]}
                    continue
                if op == "like":
                    rhs = self.parse_expr(bp)
                    left = {"op": "like", "args": [left, rhs]}
                    continue
                rhs = self.parse_expr(bp)
                left = self.make_bin(op, left, rhs, bp)
            elif kind == "notcmp":
                self.next()
                opw = self.next().val.lower()
                rhs = self.parse_expr(bp)
                if opw == "in":
                    rhs = _in_rhs(rhs)
                inner = {"op": opw, "args": [left, rhs]}
                left = {"op": "not", "args": [inner]}
            elif kind == "between":
                self.next()
                lo = self.parse_expr(BP_ADD - 5)
                if not self.kw(self.next(), "and"):
                    raise EvalError("'and' expected in between")
                hi = self.parse_expr(BP_ADD - 5)
                left = {"op": "between", "args": [left, lo, hi]}
            elif kind == "notbetween":
                self.next()
                self.next()
                lo = self.parse_expr(BP_ADD - 5)
                if not self.kw(self.next(), "and"):
                    raise EvalError("'and' expected in between")
                hi = self.parse_expr(BP_ADD - 5)
                left = {"op": "not", "args": [{"op": "between", "args": [left, lo, hi]}]}
        return left

    def make_bin(self, op, left, rhs, bp):
        if op == "^" and isinstance(left, Lit) and left.signed:
            # -2 ^ 2 is -(2 ^ 2) (clause 16, operator priority)
            pos = Lit(-left.v, False, left.unit)
            return {"op": "-", "args": [{"op": "^", "args": [pos, rhs]}]}
        if op == "=":
            return {"op": "=", "args": [left, rhs]}
        if op == "<>":
            return {"op": "<>", "args": [left, rhs]}
        if op in ("<", "<=", ">", ">="):
            return {"op": op, "args": [left, rhs]}
        if op in ("and", "or"):
            return {"op": op, "args": [left, rhs]}
        if op == "div":
            return {"op": "div", "args": [left, rhs]}
        return {"op": op, "args": [left, rhs]}

    def prefix(self):
        t = self.next()
        if t.kind == "NUM":
            return self.tuple_tail(self.postfix(self.num_unit(t.val)))
        if t.kind == "NEG":
            return self.tuple_tail(self.postfix(Lit(t.val, True)))
        if t.kind == "STR":
            s = t.val
            while self.peek().kind == "STR":
                s += self.next().val
            return s
        if t.kind == "HEX":
            return t.val
        if t.kind == "AT":
            name = self.next()
            if name.kind != "IDENT":
                raise EvalError("variable name expected")
            return self.tuple_tail(self.postfix({"$ref": "#/$variables/" + name.val}))
        if t.kind == "OP":
            v = t.val
            if v == "-":
                nxt = self.peek()
                if nxt.kind == "NUM":
                    self.next()
                    return self.tuple_tail(self.postfix(Lit(-nxt.val, True, self.unit_after())))
                return {"op": "-", "args": [self.parse_expr(BP_UNARY)]}
            if v == "+":
                nxt = self.peek()
                if nxt.kind == "NUM":
                    self.next()
                    return self.tuple_tail(self.postfix(self.num_unit(nxt.val)))
                raise EvalError("'+' is only allowed as the sign of a number")
            if v == "(":
                if self.op(self.peek(), ")"):
                    self.next()
                    return []
                first = self.parse_expr(0)
                if self.op(self.peek(), ","):
                    items = [first]
                    while self.op(self.peek(), ","):
                        self.next()
                        items.append(self.parse_expr(0))
                    self.expect_op(")")
                    return self.postfix(items)
                self.expect_op(")")
                return self.postfix({"_group": first})
            if v == "[":
                items = []
                if self.op(self.peek(), "]"):
                    self.next()
                    return []
                while True:
                    items.append(self.parse_expr(0))
                    if self.op(self.peek(), ","):
                        self.next()
                        continue
                    self.expect_op("]")
                    break
                return self.postfix(items)
            if v == "{" and self.css:
                members = self.members("}")
                return {"_obj": members}
        if t.kind in ("IDENT", "QIDENT"):
            if t.kind == "IDENT":
                lw = t.val.lower()
                if lw == "not":
                    return {"op": "not", "args": [self.parse_expr(BP_NOT)]}
                if lw == "true":
                    return self.tuple_tail(self.postfix(True))
                if lw == "false":
                    return self.tuple_tail(self.postfix(False))
                if lw == "null":
                    return self.postfix(None)
                if lw in KEYWORDS:
                    raise EvalError(f"unexpected keyword {t.val!r}")
            nxt = self.peek()
            if t.kind == "IDENT" and self.op(nxt, "("):
                self.next()
                args = []
                if self.op(self.peek(), ")"):
                    self.next()
                    return {"op": t.val, "args": args}
                while True:
                    args.append(self.parse_expr(0))
                    if self.op(self.peek(), ","):
                        self.next()
                        continue
                    self.expect_op(")")
                    break
                return self.postfix({"op": t.val, "args": args})
            if t.kind == "IDENT" and self.op(nxt, "{") and self.css:
                self.next()
                members = self.members("}")
                return {"_inst": t.val, "members": members}
            return self.tuple_tail(self.postfix({"property": t.val}))
        raise EvalError(f"unexpected token {t.val!r}")

    def postfix(self, node):
        # member access and indexing are handled by the infix loop; keep
        # the node as it is so that '.' can build a sysId from a property.
        return node

    def num_unit(self, v):
        nxt = self.peek()
        if nxt.kind == "IDENT" and nxt.val in UNITS:
            self.next()
            return Lit(v, False, nxt.val)
        return Lit(v, False)

    def unit_after(self):
        nxt = self.peek()
        if nxt.kind == "IDENT" and nxt.val in UNITS:
            self.next()
            return nxt.val
        return None

    def simple_element(self):
        t = self.peek()
        if t.kind == "NUM":
            self.next()
            return self.num_unit(t.val)
        if t.kind == "NEG":
            self.next()
            return Lit(t.val, True, self.unit_after())
        if t.kind == "HEX":
            self.next()
            return t.val
        if t.kind == "AT":
            self.next()
            name = self.next()
            return {"$ref": "#/$variables/" + name.val}
        if t.kind == "IDENT" and t.val.lower() not in KEYWORDS:
            self.next()
            return {"property": t.val}
        if t.kind == "QIDENT":
            self.next()
            return {"property": t.val}
        return None

    def tuple_tail(self, node):
        # a tuple is a sequence of elements without operators between them
        # (clause 16, "Tuples"): `10 -4` is (10, -4), `10 - 4` is 6.
        if isinstance(node, dict) and ("op" in node or "_group" in node or "_inst" in node
                                       or "_obj" in node):
            return node
        if isinstance(node, list):
            return node
        elems = []
        while True:
            el = self.simple_element()
            if el is None:
                break
            elems.append(el)
        if not elems:
            return node
        return {"_tuple": [node] + elems}

    def members(self, end):
        out = []
        while True:
            t = self.peek()
            if self.op(t, end):
                self.next()
                break
            path = None
            if t.kind in ("IDENT", "QIDENT") and (self.op(self.peek(1), ":") or
                                                 self.op(self.peek(1), ".") or
                                                 self.op(self.peek(1), "[")):
                self.next()
                path = [("key", t.val)]
                while True:
                    if self.op(self.peek(), "."):
                        self.next()
                        path.append(("key", self.next().val))
                    elif self.op(self.peek(), "["):
                        self.next()
                        idx = self.next()
                        if idx.kind != "NUM" or not isinstance(idx.val, int):
                            raise EvalError("array index must be an integer")
                        self.expect_op("]")
                        path.append(("idx", idx.val))
                    else:
                        break
                self.expect_op(":")
            value = self.parse_expr(0)
            out.append((path, value))
            if self.op(self.peek(), ";") or self.op(self.peek(), ","):
                self.next()
            elif not self.op(self.peek(), end):
                raise EvalError(f"unexpected {self.peek().val!r} in member list")
        return out


def _unwrap_group(n):
    while isinstance(n, dict) and "_group" in n:
        n = n["_group"]
    return n


def _in_rhs(rhs):
    # `a in (x)` is a list of one element; `a in (x, y)` and `a in ()` are
    # arrays (clause 16, "Expressions"); other expressions give the array.
    if isinstance(rhs, dict) and "_group" in rhs:
        return [rhs["_group"]]
    return rhs


def _is_null_lit(n):
    return n is None


def _bad_is():
    raise EvalError("'is' must be followed by null")


def finalize(n):
    """Turn parser output into CQL2-JSON (no Lit, no _group, no _tuple)."""
    if isinstance(n, Lit):
        return n.v
    if isinstance(n, dict):
        if "_group" in n:
            return finalize(n["_group"])
        if "_tuple" in n:
            return [finalize(x) for x in n["_tuple"]]
        if "op" in n:
            return {"op": n["op"], "args": [finalize(a) for a in n["args"]]}
        return n
    if isinstance(n, list):
        return [finalize(x) for x in n]
    return n


def parse_text(text):
    """CartoSym-CSS / CQL2-Text expression -> CQL2-JSON shape."""
    toks = tokenize(text)
    p = Parser(toks, css=False)
    return finalize(p.parse_top())


# ---------------------------------------------------------------- evaluation

class Env:
    def __init__(self, properties=None, system=None, definitions=None, variables=None):
        self.props = properties or {}
        self.system = system or {}
        self.defs = definitions or {}
        self.vars = variables or {}
        self.depth = 0


def _is_num(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def _finite(x):
    if isinstance(x, float) and (math.isnan(x) or math.isinf(x)):
        return None
    return x


def ev(n, env):
    if n is None or isinstance(n, (bool, str, int, float)):
        return n
    if isinstance(n, list):
        return [ev(x, env) for x in n]
    if isinstance(n, dict):
        if "property" in n:
            return env.props.get(n["property"])
        if "sysId" in n:
            sid = n["sysId"]
            if sid not in KNOWN_SYSIDS and not sid.startswith("vendor."):
                # only identifiers of Part 1 (req/core/expressions-system-identifiers)
                raise EvalError(f"unknown system identifier {sid!r}")
            if sid in env.system:
                return env.system[sid]
            return None
        if "$ref" in n:
            ref = n["$ref"]
            m = re.match(r"^[^#]*#/\$variables/([^/]+)$", ref)
            if not m:
                raise EvalError(f"bad variable reference {ref!r}")
            name = m.group(1)
            if name in env.vars:
                return env.vars[name]
            if name in env.defs:
                env.depth += 1
                if env.depth > 50:
                    raise EvalError("variable cycle")
                try:
                    return ev(env.defs[name], env)
                finally:
                    env.depth -= 1
            raise EvalError(f"undefined variable {name!r}")
        if "op" in n:
            return apply_op(n["op"], n.get("args", []), env)
    raise EvalError(f"cannot evaluate {n!r}")


def _tri_and(a, b):
    if a is False or b is False:
        return False
    if a is True and b is True:
        return True
    if (a is None or a is True) and (b is None or b is True):
        return None
    raise _Mismatch()


def _tri_or(a, b):
    if a is True or b is True:
        return True
    if a is False and b is False:
        return False
    if (a is None or a is False) and (b is None or b is False):
        return None
    raise _Mismatch()


class _Mismatch(Exception):
    """A type mismatch: the operation gives NULL (CQL2 type rules)."""


def _as_bool(x):
    if x is None or isinstance(x, bool):
        return x
    raise _Mismatch()


def _sign_mod(a, b):
    if isinstance(a, int) and isinstance(b, int):
        r = abs(a) % abs(b)
        return r if a >= 0 else -r
    return math.fmod(a, b)


def _pow(a, b):
    if a == 0 and b < 0:
        return None
    if a < 0 and not float(b).is_integer():
        return None
    if isinstance(a, int) and isinstance(b, int) and b >= 0:
        return a ** b
    try:
        r = float(a) ** float(b)
    except (OverflowError, ZeroDivisionError):
        return None
    if isinstance(r, complex):
        return None
    return _finite(r)


def _like_regex(pattern):
    out = []
    i = 0
    while i < len(pattern):
        c = pattern[i]
        if c == "\\" and i + 1 < len(pattern):
            out.append(re.escape(pattern[i + 1]))
            i += 2
            continue
        if c == "%":
            out.append(".*")
        elif c == "_":
            out.append(".")
        else:
            out.append(re.escape(c))
        i += 1
    return re.compile("".join(out) + r"\Z", re.DOTALL)


# Folding for accenti(): NFKD and combining marks removed, plus the letters
# that do not decompose (as libCartoSym does, per Part 1 req/text-manipulation
# NOTE). Table entries for Cyrillic descender letters are my best reading, not
# checked against DiacriticFolding.txt (see notes).
FOLD = {
    "Ø": "O", "ø": "o", "Ł": "L", "ł": "l",
    "Đ": "D", "đ": "d", "Ħ": "H", "ħ": "h",
    "Ŧ": "T", "ŧ": "t", "ı": "i",
    "Ҷ": "Ч", "ҷ": "ч", "Ҹ": "Ч", "ҹ": "ч",
    "Ҳ": "Х", "ҳ": "х", "Ҽ": "Ч", "ҽ": "ч",
    "Ӌ": "Ч", "ӌ": "ч", "Ҿ": "Х", "ҿ": "х",
}
KEEP_MARKS = {"゙", "゚"}  # Japanese dakuten and handakuten stay


def accenti(s):
    out = []
    for ch in s:
        if ch in FOLD:
            out.append(FOLD[ch])
            continue
        for d in unicodedata.normalize("NFKD", ch):
            if unicodedata.category(d) == "Mn" and d not in KEEP_MARKS:
                continue
            out.append(d)
    return "".join(out)


def _seeded(seed, n):
    mask = (1 << 64) - 1
    x = (seed * 0x9E3779B97F4A7C15 + n * 0xBF58476D1CE4E5B9 + 0x94D049BB133111EB) & mask
    x ^= x >> 30
    x = (x * 0xBF58476D1CE4E5B9) & mask
    x ^= x >> 27
    x = (x * 0x94D049BB133111EB) & mask
    x ^= x >> 31
    return (x >> 11) / float(1 << 53)


def _round_half_away(x):
    r = math.floor(abs(x) + 0.5)
    return int(r) if x >= 0 else -int(r)


def _int_result(x):
    if not math.isfinite(x) or x < -(2 ** 63) or x >= 2 ** 63:
        return None
    return int(x)


def _num1(f, x):
    if not _is_num(x):
        raise _Mismatch()
    try:
        return _finite(f(x))
    except (ValueError, OverflowError, ZeroDivisionError):
        return None


def _str_args(args, n):
    if len(args) != n or not all(isinstance(a, str) for a in args):
        raise _Mismatch()
    return args


def _call_function(name, vals):
    """Standard functions; arity or type mismatch gives NULL (req/functions)."""
    if name in ("abs",):
        if len(vals) != 1:
            return None
        return None if vals[0] is None else abs(vals[0]) if _is_num(vals[0]) else _mis()
    simple1 = {
        "acos": lambda x: math.acos(x) if -1 <= x <= 1 else None,
        "asin": lambda x: math.asin(x) if -1 <= x <= 1 else None,
        "atan": math.atan, "cos": math.cos, "cosh": math.cosh,
        "exp": math.exp, "sin": math.sin, "sinh": math.sinh,
        "tan": math.tan, "tanh": math.tanh,
        "log": lambda x: math.log(x) if x > 0 else None,
        "log10": lambda x: math.log10(x) if x > 0 else None,
        "sqrt": lambda x: math.sqrt(x) if x >= 0 else None,
    }
    if name in simple1:
        if len(vals) != 1:
            return None
        if vals[0] is None:
            return None
        if not _is_num(vals[0]):
            return None
        r = simple1[name](vals[0])
        return None if r is None else _finite(r)
    if name in ("ceil", "floor", "round"):
        if len(vals) != 1:
            return None
        if vals[0] is None:
            return None
        if not _is_num(vals[0]):
            return None
        x = float(vals[0])
        if not math.isfinite(x):
            return None
        if name == "ceil":
            return _int_result(float(math.ceil(x)))
        if name == "floor":
            return _int_result(float(math.floor(x)))
        return _int_result(float(_round_half_away(x)))
    if name == "atan2":
        if len(vals) != 2:
            return None
        if any(v is None for v in vals):
            return None
        if not all(_is_num(v) for v in vals):
            return None
        return _finite(math.atan2(vals[0], vals[1]))
    if name == "pow":
        if len(vals) != 2:
            return None
        if any(v is None for v in vals):
            return None
        if not all(_is_num(v) for v in vals):
            return None
        return _pow(vals[0], vals[1])
    if name in ("max", "min"):
        if len(vals) < 1:
            return None
        if any(v is None for v in vals):
            return None
        if not all(_is_num(v) for v in vals):
            return None
        return max(vals) if name == "max" else min(vals)
    if name == "random":
        if len(vals) != 0:
            return None
        return random.random()
    if name == "seededRandom":
        if len(vals) != 2:
            return None
        if any(v is None for v in vals):
            return None
        if not all(isinstance(v, int) and not isinstance(v, bool) for v in vals):
            return None
        return _seeded(vals[0], vals[1])
    if name in ("contains", "startsWith", "endsWith"):
        if len(vals) != 2:
            return None
        if any(v is None for v in vals):
            return None
        if not all(isinstance(v, str) for v in vals):
            return None
        a, b = vals
        return {"contains": b in a, "startsWith": a.startswith(b),
                "endsWith": a.endswith(b)}[name]
    if name == "casei":
        if len(vals) != 1:
            return None
        if vals[0] is None:
            return None
        return vals[0].casefold() if isinstance(vals[0], str) else None
    if name == "accenti":
        if len(vals) != 1:
            return None
        if vals[0] is None:
            return None
        return accenti(vals[0]) if isinstance(vals[0], str) else None
    if name in ("lowerCase", "upperCase"):
        if len(vals) != 1:
            return None
        if vals[0] is None:
            return None
        if not isinstance(vals[0], str):
            return None
        return vals[0].lower() if name == "lowerCase" else vals[0].upper()
    if name == "concatenate":
        if len(vals) != 2:
            return None
        if any(v is None for v in vals):
            return None
        if not all(isinstance(v, str) for v in vals):
            return None
        return vals[0] + vals[1]
    if name == "substitute":
        if len(vals) != 3:
            return None
        if any(v is None for v in vals):
            return None
        if not all(isinstance(v, str) for v in vals):
            return None
        s, a, b = vals
        return s.replace(a, b) if a != "" else s
    if name == "format":
        if len(vals) < 1:
            return None
        if any(v is None for v in vals):
            return None
        if not isinstance(vals[0], str):
            return None
        try:
            return vals[0] % tuple(vals[1:])
        except (TypeError, ValueError):
            return None
    if name in ("a_containedBy", "a_contains", "a_equals", "a_overlaps"):
        if len(vals) != 2:
            return None
        if any(v is None for v in vals):
            return None
        if not all(isinstance(v, list) for v in vals):
            return None
        a, b = vals
        if name == "a_containedBy":
            return all(x in b for x in a)
        if name == "a_contains":
            return all(x in a for x in b)
        if name == "a_equals":
            return len(a) == len(b) and all(x == y for x, y in zip(a, b))
        return any(x in b for x in a)
    raise EvalError(f"unknown function {name!r}")


def _mis():
    raise _Mismatch()


ARITH = {"+", "-", "*", "/", "^", "%", "div"}
CMP = {"=", "<>", "<", "<=", ">", ">="}


def apply_op(op, argnodes, env):
    # special forms first: they do not evaluate every argument alike
    if op == "?:":
        if len(argnodes) != 3:
            raise EvalError("'?:' needs three arguments")
        c = ev(argnodes[0], env)
        if c is True:
            return ev(argnodes[1], env)
        if c is False or c is None:
            return ev(argnodes[2], env)
        return None
    if op == "index":
        lst = ev(argnodes[0], env)
        i = ev(argnodes[1], env)
        if lst is None or i is None:
            return None
        if not isinstance(lst, list) or not isinstance(i, int) or isinstance(i, bool):
            return None
        return lst[i] if 0 <= i < len(lst) else None
    if op == "in":
        if len(argnodes) != 2:
            raise EvalError("'in' needs two arguments")
        x = ev(argnodes[0], env)
        arr = ev(argnodes[1], env)
        if not isinstance(arr, list):
            return None
        if len(arr) == 0:
            return False
        if any(e is not None and x is not None and e == x for e in arr):
            return True
        if x is None or any(e is None for e in arr):
            return None
        return False
    if op == "isNull":
        if len(argnodes) != 1:
            raise EvalError("'isNull' needs one argument")
        return ev(argnodes[0], env) is None
    vals = [ev(a, env) for a in argnodes]
    try:
        return _apply_values(op, vals)
    except _Mismatch:
        return None


def _apply_values(op, vals):
    if op == "-" and len(vals) == 1:
        # arithmetic negation (req/arithmetic/neg), not subtraction
        if vals[0] is None:
            return None
        return -vals[0] if _is_num(vals[0]) else None
    if op == "not":
        if len(vals) != 1:
            return None
        v = _as_bool(vals[0])
        return None if v is None else (not v)
    if op in ("and", "or"):
        if len(vals) != 2:
            return None
        return _tri_and(vals[0], vals[1]) if op == "and" else _tri_or(vals[0], vals[1])
    if op == "between":
        if len(vals) != 3:
            return None
        if any(v is None for v in vals):
            return None
        x, lo, hi = vals
        if _is_num(x) and _is_num(lo) and _is_num(hi):
            return lo <= x <= hi
        if isinstance(x, str) and isinstance(lo, str) and isinstance(hi, str):
            return lo <= x <= hi
        return None
    if op == "like":
        if len(vals) != 2:
            return None
        if any(v is None for v in vals):
            return None
        if not all(isinstance(v, str) for v in vals):
            return None
        return _like_regex(vals[1]).match(vals[0]) is not None
    if op in CMP:
        if len(vals) != 2:
            return None
        a, b = vals
        if a is None or b is None:
            return None
        if _is_num(a) and _is_num(b):
            pass
        elif isinstance(a, str) and isinstance(b, str):
            pass
        elif isinstance(a, bool) and isinstance(b, bool):
            if op not in ("=", "<>"):
                return None
        elif isinstance(a, list) and isinstance(b, list):
            if op not in ("=", "<>"):
                return None
        else:
            return None
        if op == "=":
            return a == b
        if op == "<>":
            return a != b
        if op == "<":
            return a < b
        if op == "<=":
            return a <= b
        if op == ">":
            return a > b
        return a >= b
    if op in ARITH:
        if len(vals) != 2:
            return None
        a, b = vals
        if a is None or b is None:
            return None
        if not (_is_num(a) and _is_num(b)):
            return None
        if op == "+":
            return _finite(a + b)
        if op == "-":
            return _finite(a - b)
        if op == "*":
            return _finite(a * b)
        if op == "/":
            if b == 0:
                return None
            return _finite(a / b)
        if op == "div":
            if b == 0:
                return None
            q = abs(a) // abs(b) if isinstance(a, int) and isinstance(b, int) else math.trunc(a / b)
            if isinstance(a, int) and isinstance(b, int):
                return q if (a >= 0) == (b >= 0) else -q
            return float(q) if (a >= 0) == (b >= 0) else -float(q)
        if op == "%":
            if b == 0:
                return None
            return _sign_mod(a, b)
        if op == "^":
            return _pow(a, b)
    if op == "-" and len(vals) == 1:
        if vals[0] is None:
            return None
        return -vals[0] if _is_num(vals[0]) else None
    return _call_function(op, vals)
