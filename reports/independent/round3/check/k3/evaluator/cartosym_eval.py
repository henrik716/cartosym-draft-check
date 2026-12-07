"""Independent evaluator for the cases in ../cases.json.

Written from the draft text in ../spec/1-core only. Covers the subset of
CartoSym-CSS and CQL2-Text that the cases use (see ../notes.md for the
readings chosen where the text is open).
"""
import json
import math
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
SPEC_CLAUSE16 = ROOT / "spec" / "1-core" / "sections" / "clause_16_cscss.adoc"


class StyleError(Exception):
    """A value that cannot be evaluated, or a style that is not valid."""


def load_web_colors():
    # Named web colour enumeration in clause 16 ("Named web color enumeration").
    names = set()
    pat = re.compile(r"^\s*\|?\s*([A-Za-z][A-Za-z]*)\s*\|\s*`0x[0-9a-fA-F]{6}`")
    for line in SPEC_CLAUSE16.read_text(encoding="utf-8").splitlines():
        m = pat.match(line)
        if m:
            names.add(m.group(1))
    return names


WEB_COLORS = load_web_colors()
# Enumeration values used by the cases: alignments and line caps (clause 16 and 17).
ENUM_NAMES = {"left", "center", "right", "top", "middle", "bottom", "butt", "round", "square"}
UNITS = {"px", "m", "ft", "pc", "pt", "em", "inch", "cm", "mm"}
SYSROOTS = {"viz", "dataLayer", "feature", "capabilities", "vendor"}
# Properties whose value is a tuple in CartoSym-CSS (clause 16, "Tuples").
TUPLE_PROPS = {"position", "colorMap", "color", "hotSpot", "alignment", "dashPattern",
               "tint", "blackTint", "center"}
KEYWORDS = {"and", "or", "not", "in", "like", "between", "is", "div", "null", "true", "false"}


class Tok:
    __slots__ = ("kind", "val", "ws")

    def __init__(self, kind, val, ws):
        self.kind = kind
        self.val = val
        self.ws = ws

    def __repr__(self):
        return f"Tok({self.kind},{self.val!r})"


NUM_RE = re.compile(r"(\d+(\.\d*)?|\.\d+)([eE][+-]?\d+)?")
HEX_RE = re.compile(r"#[0-9a-fA-F]+")
ID_RE = re.compile(r"[A-Za-z_À-￿][A-Za-z0-9_À-￿]*")


def to_number(text):
    if "." in text or "e" in text or "E" in text:
        return float(text)
    return int(text)


def tokenize(src):
    toks = []
    i = 0
    n = len(src)
    ws = False
    while i < n:
        c = src[i]
        if c.isspace():
            ws = True
            i += 1
            continue
        if src.startswith("/*", i):
            j = src.find("*/", i + 2)
            if j < 0:
                raise StyleError("unterminated comment")
            i = j + 2
            ws = True
            continue
        if src.startswith("//", i):
            j = src.find("\n", i)
            i = n if j < 0 else j
            ws = True
            continue
        if c == "'":
            parts = []
            while True:
                j = i + 1
                buf = []
                while True:
                    if j >= n:
                        raise StyleError("unterminated text literal")
                    if src[j] == "'":
                        if j + 1 < n and src[j + 1] == "'":
                            buf.append("'")
                            j += 2
                            continue
                        break
                    buf.append(src[j])
                    j += 1
                parts.append("".join(buf))
                i = j + 1
                # Adjacent quoted parts separated by whitespace are joined (clause 16, text literals).
                k = i
                while k < n and src[k].isspace():
                    k += 1
                if k > i and k < n and src[k] == "'":
                    i = k
                    continue
                break
            toks.append(Tok("str", "".join(parts), ws))
            ws = False
            continue
        if c == "#":
            m = HEX_RE.match(src, i)
            if m:
                toks.append(Tok("hex", m.group(0), ws))
                i = m.end()
                ws = False
                continue
        if c == "-" and ws and i + 1 < n and (src[i + 1].isdigit() or
                                               (src[i + 1] == "." and i + 2 < n and src[i + 2].isdigit())):
            m = NUM_RE.match(src, i + 1)
            toks.append(Tok("neg", -to_number(m.group(0)), ws))
            i = m.end()
            ws = False
            continue
        if c.isdigit() or (c == "." and i + 1 < n and src[i + 1].isdigit()):
            m = NUM_RE.match(src, i)
            toks.append(Tok("num", to_number(m.group(0)), ws))
            i = m.end()
            ws = False
            continue
        if c == '"':
            j = src.find('"', i + 1)
            if j < 0:
                raise StyleError("unterminated identifier")
            toks.append(Tok("id", src[i + 1:j], ws))
            i = j + 1
            ws = False
            continue
        if c == "@":
            m = ID_RE.match(src, i + 1)
            if not m:
                raise StyleError("'@' without identifier")
            toks.append(Tok("var", m.group(0), ws))
            i = m.end()
            ws = False
            continue
        m = ID_RE.match(src, i)
        if m:
            word = m.group(0)
            if word.lower() in KEYWORDS:
                toks.append(Tok("kw", word.lower(), ws))
            else:
                toks.append(Tok("id", word, ws))
            i = m.end()
            ws = False
            continue
        two = src[i:i + 2]
        if two in ("<>", "<=", ">="):
            toks.append(Tok("op", two, ws))
            i += 2
            ws = False
            continue
        if c in "=<>+-*/%^()[]{},;:?.":
            toks.append(Tok("op", c, ws))
            i += 1
            ws = False
            continue
        raise StyleError(f"unexpected character {c!r}")
    toks.append(Tok("eof", None, ws))
    return toks


class Parser:
    def __init__(self, toks):
        self.t = list(toks)
        self.i = 0
        self.tup = False  # True while parsing a value where a tuple is expected

    # --- token helpers
    def peek(self, k=0):
        j = self.i + k
        return self.t[j] if j < len(self.t) else Tok("eof", None, False)

    def adv(self):
        tk = self.peek()
        self.i += 1
        return tk

    def isop(self, v, k=0):
        tk = self.peek(k)
        return tk.kind == "op" and tk.val == v

    def iskw(self, v, k=0):
        tk = self.peek(k)
        return tk.kind == "kw" and tk.val == v

    def expect_op(self, v):
        if not self.isop(v):
            raise StyleError(f"expected '{v}', found {self.peek().val!r}")
        return self.adv()

    def starts_primary(self):
        tk = self.peek()
        if tk.kind in ("num", "neg", "hex", "str", "var", "id"):
            return True
        return tk.kind == "kw" and tk.val in ("true", "false", "null")

    def maybe_unit(self):
        tk = self.peek()
        if tk.kind == "id" and tk.val in UNITS:
            self.adv()
            return tk.val
        return None

    # --- expressions
    def expression(self, tup=False):
        saved = self.tup
        self.tup = tup
        try:
            e = self.or_expr()
            if self.isop("?"):
                self.adv()
                t = self.or_expr()
                self.expect_op(":")
                f = self.or_expr()
                e = ("op", "?:", [e, t, f])
            if tup and e[0] in ("id", "num", "hex", "str", "var", "null", "bool") and self.starts_primary():
                elems = [e]
                while self.starts_primary():
                    elems.append(self.postfix())
                e = ("tuple", elems)
            return e
        finally:
            self.tup = saved

    def or_expr(self):
        left = self.and_expr()
        while self.iskw("or"):
            self.adv()
            left = ("op", "or", [left, self.and_expr()])
        return left

    def and_expr(self):
        left = self.not_expr()
        while self.iskw("and"):
            self.adv()
            left = ("op", "and", [left, self.not_expr()])
        return left

    def not_expr(self):
        if self.iskw("not") and not (self.iskw("in", 1) or self.iskw("like", 1) or self.iskw("between", 1)):
            self.adv()
            return ("op", "not", [self.not_expr()])
        return self.cmp_expr()

    def cmp_expr(self):
        left = self.add_expr()
        while True:
            tk = self.peek()
            if tk.kind == "op" and tk.val in ("=", "<>", "<", "<=", ">", ">="):
                self.adv()
                left = ("op", tk.val, [left, self.add_expr()])
                continue
            if self.iskw("is"):
                self.adv()
                neg = False
                if self.iskw("not"):
                    self.adv()
                    neg = True
                right = self.add_expr()
                node = ("op", "is", [left, right])
                left = ("op", "not", [node]) if neg else node
                continue
            neg = False
            if self.iskw("not") and (self.iskw("in", 1) or self.iskw("like", 1) or self.iskw("between", 1)):
                self.adv()
                neg = True
            if self.iskw("in"):
                self.adv()
                right = self.add_expr()
                if right[0] == "group":
                    right = ("array", [right[1]])  # a list of one element on the right of in
                node = ("op", "in", [left, right])
            elif self.iskw("like"):
                self.adv()
                node = ("op", "like", [left, self.add_expr()])
            elif self.iskw("between"):
                self.adv()
                lo = self.add_expr()
                if not self.iskw("and"):
                    raise StyleError("expected 'and' in between")
                self.adv()
                hi = self.add_expr()
                node = ("op", "between", [left, lo, hi])
            elif neg:
                raise StyleError("expected in, like or between after not")
            else:
                break
            left = ("op", "not", [node]) if neg else node
        return left

    def add_expr(self):
        left = self.mul_expr()
        while True:
            tk = self.peek()
            if tk.kind == "op" and tk.val in ("+", "-"):
                self.adv()
                left = ("op", tk.val, [left, self.mul_expr()])
            elif tk.kind == "neg" and not self.tup:
                # "a -4" is a subtraction outside tuple contexts (clause 16). Read the
                # number as a positive operand so that "a -4 * 2" is a - (4 * 2).
                self.t[self.i] = Tok("num", -tk.val, False)
                left = ("op", "-", [left, self.mul_expr()])
            else:
                break
        return left

    def mul_expr(self):
        left = self.unary()
        while True:
            tk = self.peek()
            if tk.kind == "op" and tk.val in ("*", "/", "%"):
                self.adv()
                left = ("op", tk.val, [left, self.unary()])
            elif tk.kind == "kw" and tk.val == "div":
                self.adv()
                left = ("op", "div", [left, self.unary()])
            else:
                break
        return left

    def unary(self):
        if self.isop("-"):
            self.adv()
            return ("op", "neg", [self.unary()])
        if self.isop("+"):
            self.adv()
            return self.unary()
        return self.power()

    def power(self):
        base = self.postfix()
        if self.isop("^"):
            self.adv()
            return ("op", "^", [base, self.unary()])
        return base

    def postfix(self):
        p = self.primary()
        while True:
            if self.isop(".") and self.peek(1).kind == "id":
                self.adv()
                p = ("member", p, self.adv().val)
            elif self.isop("["):
                self.adv()
                idx = self.expression(False)
                self.expect_op("]")
                p = ("index", p, idx)
            else:
                break
        return p

    def primary(self):
        tk = self.peek()
        if tk.kind in ("num", "neg"):
            self.adv()
            return ("num", tk.val, self.maybe_unit())
        if tk.kind == "str":
            self.adv()
            return ("str", tk.val)
        if tk.kind == "hex":
            self.adv()
            return ("hex", tk.val)
        if tk.kind == "var":
            self.adv()
            return ("var", tk.val)
        if tk.kind == "kw" and tk.val in ("true", "false"):
            self.adv()
            return ("bool", tk.val == "true")
        if tk.kind == "kw" and tk.val == "null":
            self.adv()
            return ("null",)
        if tk.kind == "id":
            self.adv()
            if self.isop("("):
                self.adv()
                args = []
                if not self.isop(")"):
                    args.append(self.expression(False))
                    while self.isop(","):
                        self.adv()
                        args.append(self.expression(False))
                self.expect_op(")")
                return ("call", tk.val, args)
            if self.isop("{"):
                self.adv()
                return ("inst", tk.val, self.members("}"))
            return ("id", tk.val)
        if self.isop("{"):
            self.adv()
            return ("inst", None, self.members("}"))
        if self.isop("["):
            self.adv()
            elems = []
            while not self.isop("]"):
                elems.append(self.expression(self.tup))
                if self.isop(","):
                    self.adv()
                elif not self.isop("]"):
                    raise StyleError("expected ',' or ']' in array")
            self.adv()
            return ("array", elems)
        if self.isop("("):
            self.adv()
            if self.isop(")"):
                self.adv()
                return ("array", [])
            first = self.expression(False)
            if self.isop(","):
                elems = [first]
                while self.isop(","):
                    self.adv()
                    elems.append(self.expression(False))
                self.expect_op(")")
                return ("array", elems)
            self.expect_op(")")
            return ("group", first)
        raise StyleError(f"unexpected token {tk.val!r}")

    def members(self, close):
        out = []
        while not self.isop(close):
            if self.peek().kind == "eof":
                raise StyleError(f"missing '{close}'")
            name = None
            if self.peek().kind == "id" and self.isop(":", 1):
                name = self.adv().val
                self.adv()
                val = self.expression(name in TUPLE_PROPS)
            else:
                val = self.expression(False)
            out.append((name, val))
            if self.isop(";") or self.isop(","):
                self.adv()
            elif not self.isop(close):
                raise StyleError(f"expected ';' or '{close}' in instance")
        self.adv()
        return out

    # --- style sheet
    def try_path(self):
        if self.peek().kind != "id":
            return None
        path = [("m", self.adv().val)]
        while True:
            if self.isop(".") and self.peek(1).kind == "id":
                self.adv()
                path.append(("m", self.adv().val))
            elif self.isop("[") and self.peek(1).kind == "num" and self.isop("]", 2) \
                    and isinstance(self.peek(1).val, int):
                self.adv()
                n = self.adv()
                self.adv()
                path.append(("i", n.val))
            else:
                break
        return path

    def rule(self):
        sels = []
        while True:
            tk = self.peek()
            if tk.kind == "id":
                self.adv()
                sels.append(("layer", tk.val))
            elif self.isop("["):
                self.adv()
                e = self.expression(False)
                self.expect_op("]")
                sels.append(("expr", e))
            else:
                break
        self.expect_op("{")
        body = self.body()
        self.expect_op("}")
        return {"selectors": sels, "body": body}

    def body(self):
        items = []
        if self.isop(".") and self.peek(1).kind == "id" and self.peek(2).kind == "str":
            self.adv()
            self.adv()
            self.adv()  # the rule name (not used in the output)
        while not self.isop("}"):
            if self.peek().kind == "eof":
                raise StyleError("missing '}'")
            if self.isop("{"):
                self.adv()
                sub = self.body()
                self.expect_op("}")
                items.append(("rule", {"selectors": [], "body": sub}))
                continue
            if self.peek().kind == "id":
                save = self.i
                path = self.try_path()
                if path is not None and self.isop(":"):
                    self.adv()
                    last = [s[1] for s in path if s[0] == "m"][-1]
                    rhs = self.expression(last in TUPLE_PROPS)
                    self.expect_op(";")
                    items.append(("assign", path, rhs))
                    continue
                self.i = save
                items.append(("rule", self.rule()))
                continue
            if self.isop("["):
                items.append(("rule", self.rule()))
                continue
            raise StyleError(f"unexpected token {self.peek().val!r} in rule body")
        return items


def parse_stylesheet(src):
    p = Parser(tokenize(src))
    style = {"metadata": [], "vars": [], "rules": []}
    while p.peek().kind != "eof":
        if p.isop(".") and p.peek(1).kind == "id" and p.peek(2).kind == "str":
            p.adv()
            name = p.adv().val
            style["metadata"].append((name, p.adv().val))
            continue
        if p.peek().kind == "var" and p.isop("=", 1):
            name = p.adv().val
            p.adv()
            e = p.expression(False)
            p.expect_op(";")
            style["vars"].append((name, e))
            continue
        style["rules"].append(p.rule())
    return style


def parse_expression_text(text):
    p = Parser(tokenize(text))
    ast = p.expression(False)
    if p.peek().kind != "eof":
        raise StyleError(f"unexpected {p.peek().val!r} after the expression")
    return ast


# ----------------------------------------------------------------- evaluation

def flat_name(node):
    if node[0] == "id":
        return node[1]
    if node[0] == "member":
        base = flat_name(node[1])
        return None if base is None else f"{base}.{node[2]}"
    return None


def make_ctx(case, style=None):
    system = dict(case.get("system") or {})
    variables = {}
    for k, v in (case.get("definitions") or {}).items():
        variables[k] = ("json", v)
    for k, v in (case.get("variables") or {}).items():
        variables[k] = ("json", v)
    if style is not None:
        for name, ast in style["vars"]:
            variables[name] = ast
    if case.get("layer") is not None:
        system["dataLayer.id"] = case["layer"]
    return {"props": dict(case.get("properties") or {}), "system": system, "vars": variables}


def is_num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def evaluate(node, ctx):
    k = node[0]
    if k == "num":
        return node[1]
    if k in ("str", "hex", "bool"):
        return node[1]
    if k == "null":
        return None
    if k == "json":
        return node[1]
    if k == "group":
        return evaluate(node[1], ctx)
    if k == "id":
        name = node[1]
        if name in ctx["props"]:
            return ctx["props"][name]
        if name in WEB_COLORS or name in ENUM_NAMES:
            return name
        return None  # not a property of the feature: NULL
    if k == "member":
        flat = flat_name(node)
        if flat is not None and flat.split(".")[0] in SYSROOTS:
            return ctx["system"].get(flat)
        base = evaluate(node[1], ctx)
        if isinstance(base, dict):
            return base.get(node[2])
        return None
    if k == "op":
        return eval_op(node, ctx)
    if k == "call":
        return eval_call(node, ctx)
    if k in ("tuple", "array"):
        return [evaluate(e, ctx) for e in node[1]]
    if k == "var":
        if node[1] not in ctx["vars"]:
            raise StyleError(f"undefined variable @{node[1]}")
        return evaluate(ctx["vars"][node[1]], ctx)
    if k == "index":
        base = evaluate(node[1], ctx)
        idx = evaluate(node[2], ctx)
        if isinstance(base, list) and isinstance(idx, int) and 0 <= idx < len(base):
            return base[idx]
        return None
    if k == "inst":
        return {name: evaluate(v, ctx) for name, v in node[2] if name is not None}
    raise StyleError(f"cannot evaluate {k}")


def like_to_regex(pattern):
    out = []
    for ch in pattern:
        if ch == "%":
            out.append(".*")
        elif ch == "_":
            out.append(".")
        else:
            out.append(re.escape(ch))
    return re.compile("".join(out) + r"\Z", re.DOTALL)


def eval_op(node, ctx):
    op, args = node[1], node[2]
    if op == "and":
        a, b = evaluate(args[0], ctx), evaluate(args[1], ctx)
        if a is False or b is False:
            return False
        if a is None or b is None:
            return None
        return True
    if op == "or":
        a, b = evaluate(args[0], ctx), evaluate(args[1], ctx)
        if a is True or b is True:
            return True
        if a is None or b is None:
            return None
        return False
    if op == "?:":
        c = evaluate(args[0], ctx)
        return evaluate(args[1], ctx) if c is True else evaluate(args[2], ctx)
    if op == "is":
        return evaluate(args[0], ctx) is None
    if op == "not":
        a = evaluate(args[0], ctx)
        return None if a is None else (not a)
    vals = [evaluate(a, ctx) for a in args]
    if op == "neg":
        return None if vals[0] is None else -vals[0]
    if op == "in":
        left, right = vals
        if not isinstance(right, list):
            right = [right]
        if left is None:
            return False if len(right) == 0 else None
        if left in [r for r in right if r is not None]:
            return True
        if any(r is None for r in right):
            return None
        return False
    if op == "between":
        v, lo, hi = vals
        if None in (v, lo, hi):
            return None
        return lo <= v <= hi
    if op == "like":
        a, b = vals
        if a is None or b is None:
            return None
        return like_to_regex(b).match(str(a)) is not None
    if None in vals:
        return None
    if op in ("=", "<>", "<", "<=", ">", ">="):
        a, b = vals
        if is_num(a) != is_num(b) or (isinstance(a, bool) != isinstance(b, bool)):
            return None
        return {"=": a == b, "<>": a != b, "<": a < b, "<=": a <= b, ">": a > b, ">=": a >= b}[op]
    a, b = vals[0], vals[1] if len(vals) > 1 else None
    if not is_num(a) or (b is not None and not is_num(b)):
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
        if b == 0:
            return None
        return int(math.trunc(a / b)) if isinstance(a, int) and isinstance(b, int) else float(math.trunc(a / b))
    if op == "%":
        if b == 0:
            return None
        r = math.fmod(a, b)  # sign of the first operand (clause 14, mod)
        return int(r) if isinstance(a, int) and isinstance(b, int) else r
    if op == "^":
        if a == 0 and b < 0:
            return None
        if a < 0 and b != int(b):
            return None
        return a ** b
    raise StyleError(f"operator {op} is not supported by this evaluator")


def eval_call(node, ctx):
    name, args = node[1], node[2]
    vals = [evaluate(a, ctx) for a in args]
    if name in ("max", "min"):
        if not vals or None in vals:
            return None
        return max(vals) if name == "max" else min(vals)
    if name == "abs" and len(vals) == 1:
        return None if vals[0] is None else abs(vals[0])
    raise StyleError(f"function {name} is not supported by this evaluator")


# ------------------------------------------------- style structure and JSON

def norm(node):
    """Turn instance and array literals into plain dicts and lists; leaves stay AST tuples."""
    if node[0] == "inst":
        d = {}
        if node[1] is not None:
            d["type"] = node[1]
        for name, val in node[2]:
            if name is None:
                raise StyleError("positional member in an instance is not supported")
            d[name] = norm(val)
        return d
    if node[0] == "array":
        return [norm(e) for e in node[1]]
    if node[0] == "group":
        return norm(node[1])
    return node


DEFAULT_MARKER = {"elements": [{"type": "Dot", "size": ("num", 10, "px"), "color": ("id", "white")}]}


def apply_assign(root, path, value):
    cur = root
    for k, (kind, key) in enumerate(path):
        last = k == len(path) - 1
        next_is_index = (not last) and path[k + 1][0] == "i"
        if kind == "m":
            if not isinstance(cur, dict):
                raise StyleError(f"cannot set member {key} of a non-object")
            if last:
                cur[key] = value
                return
            child = cur.get(key)
            if child is None or isinstance(child, tuple):  # missing, or null / a leaf
                child = [] if next_is_index else {}
                cur[key] = child
            cur = child
        else:
            if not isinstance(cur, list):
                raise StyleError("index applied to a value that is not an array")
            n = len(cur)
            if last:
                if key < n:
                    cur[key] = value
                elif key == n:
                    cur.append(value)  # index = number of elements: add at the end
                else:
                    raise StyleError(f"array index {key} is neither an element (length {n}) nor the end")
                return
            if key < n:
                child = cur[key]
            elif key == n:
                child = {}
                cur.append(child)
            else:
                raise StyleError(f"array index {key} is neither an element (length {n}) nor the end")
            if not isinstance(child, dict):
                raise StyleError("partial update of an array element that is not an object")
            cur = child


def selected(rule, layer, ctx):
    layers = [s[1] for s in rule["selectors"] if s[0] == "layer"]
    exprs = [s[1] for s in rule["selectors"] if s[0] == "expr"]
    if layers and layer not in layers:
        return False
    for e in exprs:
        if evaluate(e, ctx) is not True:
            return False
    return True


def apply_body(sym, body, layer, ctx):
    for item in body:
        if item[0] == "assign":
            apply_assign(sym, item[1], norm(item[2]))
        else:
            sub = item[1]
            if selected(sub, layer, ctx):
                apply_body(sym, sub["body"], layer, ctx)


def selector_ast(rule):
    layers = [s[1] for s in rule["selectors"] if s[0] == "layer"]
    exprs = [s[1] for s in rule["selectors"] if s[0] == "expr"]
    parts = []
    if layers:
        eqs = [("op", "=", [("member", ("id", "dataLayer"), "id"), ("str", name)]) for name in layers]
        parts.append(eqs[0] if len(eqs) == 1 else ("op", "or", eqs))
    parts += exprs
    if not parts:
        return None
    return parts[0] if len(parts) == 1 else ("op", "and", parts)


def rule_raw(rule):
    d = {}
    sel = selector_ast(rule)
    if sel is not None:
        d["selector"] = sel
    sym = {}
    nested = []
    for item in rule["body"]:
        if item[0] == "assign":
            apply_assign(sym, item[1], norm(item[2]))
        else:
            nested.append(rule_raw(item[1]))
    d["symbolizer"] = sym
    if nested:
        d["nestedRules"] = nested
    return d


def style_expr(node):
    k = node[0]
    if k == "id":
        return {"property": node[1]}
    if k == "member":
        flat = flat_name(node)
        if flat is None:
            raise StyleError("unsupported member expression")
        if flat.split(".")[0] in SYSROOTS:
            return {"sysId": flat}
        return {"property": flat}
    if k == "var":
        return {"$ref": f"#/$variables/{node[1]}"}
    if k == "call":
        return {"op": node[1], "args": [encode(a, "style", None) for a in node[2]]}
    if k == "op":
        op, args = node[1], node[2]
        if op == "neg":
            return {"op": "-", "args": [encode(args[0], "style", None)]}
        if op == "is":
            if args[1][0] != "null":
                raise StyleError("'is' is only defined with null")
            return {"op": "isNull", "args": [encode(args[0], "style", None)]}
        if op == "?:":
            return {"op": "?:", "args": [encode(a, "style", None) for a in args]}
        return {"op": op, "args": [encode(a, "style", None) for a in args]}
    raise StyleError(f"no CartoSym-JSON form for {k} in this evaluator")


def valid_color(c):
    if isinstance(c, str):
        return bool(re.fullmatch(r"#[0-9a-fA-F]{6}", c)) or c in WEB_COLORS
    if isinstance(c, list):
        return len(c) == 3 and all(is_num(x) and 0 <= x <= 255 for x in c)
    if isinstance(c, dict):
        return True
    return False


def encode(node, mode, ctx, prop=None):
    """Write a node as CartoSym-JSON. mode 'style' keeps expressions; 'resolved' evaluates them."""
    if node is None:
        return None
    if isinstance(node, dict):
        out = {}
        for key, val in node.items():
            out[key] = val if key == "type" else encode(val, mode, ctx, key)
        return out
    if isinstance(node, list):
        if prop == "colorMap":
            for entry in node:
                ok = (isinstance(entry, tuple) and entry[0] == "tuple" and len(entry[1]) in (2, 3)) or \
                     (isinstance(entry, list) and len(entry) in (2, 3))
                if not ok:
                    raise StyleError("colorMap entry is not a value and a colour")
                parts = entry[1] if isinstance(entry, tuple) else entry
                color = encode(parts[1], mode, ctx, "color")
                if not valid_color(color):
                    raise StyleError(f"colorMap colour {color!r} is not a Color")
        out = []
        for e in node:
            if prop == "elements" and not (isinstance(e, dict) and "type" in e):
                raise StyleError("a graphic in elements has no type")
            out.append(encode(e, mode, ctx, prop))
        return out
    k = node[0]
    if k == "null":
        return None
    if k in ("bool", "str", "hex"):
        return node[1]
    if k == "num":
        return {node[2]: node[1]} if node[2] else node[1]
    if k == "group":
        return encode(node[1], mode, ctx, prop)
    if k in ("tuple", "array"):
        return [encode(e, mode, ctx, prop) for e in node[1]]
    if k == "id":
        if node[1] in WEB_COLORS or node[1] in ENUM_NAMES:
            return node[1]
        if mode == "style":
            return {"property": node[1]}
        return evaluate(node, ctx)
    if k == "inst":
        raise StyleError("instance literal outside a class is not supported")
    if mode == "style":
        return style_expr(node)
    return evaluate(node, ctx)


def navigate(root, pointer):
    cur = root
    for seg in [s for s in pointer.split("/") if s != ""]:
        if isinstance(cur, list):
            if not seg.isdigit() or int(seg) >= len(cur):
                return None
            cur = cur[int(seg)]
        elif isinstance(cur, dict):
            if seg not in cur:
                return None
            cur = cur[seg]
        else:
            return None
    return cur


def last_segment(pointer):
    segs = [s for s in pointer.split("/") if s != ""]
    return segs[-1] if segs else None


# ------------------------------------------------------------ case runners

def run_expression(case):
    ast = parse_expression_text(case["cql2_text"])
    return evaluate(ast, make_ctx(case))


def run_style(case):
    style = parse_stylesheet(case["style"])
    raw = {"stylingRules": [rule_raw(r) for r in style["rules"]]}
    node = navigate(raw, case["at"])
    return encode(node, "style", None, last_segment(case["at"]))


def run_resolved(case):
    style = parse_stylesheet(case["style"])
    ctx = make_ctx(case, style)
    sym = {"marker": {"elements": [{"type": "Dot", "size": ("num", 10, "px"), "color": ("id", "white")}]}}
    for rule in style["rules"]:
        if selected(rule, case["layer"], ctx):
            apply_body(sym, rule["body"], case["layer"], ctx)
    node = navigate(sym, case["at"])
    return encode(node, "resolved", ctx, last_segment(case["at"]))


def run_case(case):
    kind = case["kind"]
    if kind == "expression":
        return run_expression(case)
    if kind == "style":
        return run_style(case)
    if kind == "resolved":
        return run_resolved(case)
    raise StyleError(f"unknown kind {kind}")


def main():
    cases = json.loads((ROOT / "cases.json").read_text(encoding="utf-8"))
    results = {}
    for case in cases:
        try:
            value = run_case(case)
            json.dumps(value)
            results[case["id"]] = value
        except StyleError as exc:
            results[case["id"]] = {"error": str(exc)}
        except Exception as exc:  # a bug in this evaluator: report it, do not hide it
            print(f"BUG in {case['id']}: {exc!r}", file=sys.stderr)
            results[case["id"]] = {"error": f"evaluator bug: {exc!r}"}
    (ROOT / "results.json").write_text(json.dumps(results, indent=2, ensure_ascii=False) + "\n",
                                       encoding="utf-8")
    for cid, val in results.items():
        print(cid, json.dumps(val, ensure_ascii=False))
    print(f"web colour names read from clause 16: {len(WEB_COLORS)}")


if __name__ == "__main__":
    main()
