"""Lexer, parser (CartoSym-CSS / CQL2-Text expressions -> CQL2-JSON-like AST)
and evaluator. Written from the draft text only (clauses 13-17, requirements).

AST: Python literals (None, bool, int, float, str, list) stand for themselves.
Dicts:
  {"property": n}, {"sysId": n}, {"$ref": "#/$variables/n"}, {"op": o, "args": [...]}
  internal: {"$num": n, "unit": u}, {"$tuple": [...]}, {"$hex": "#rrggbb"},
            {"$index": [a, i]}, {"$inst": cls|None, "members": [(path, node)]}
"""
import math
import re
import hashlib
import random as _random
import unicodedata
from decimal import Decimal, ROUND_HALF_UP


class ParseError(Exception):
    pass


class EvalError(Exception):
    pass


UNITS = {"px", "m", "ft", "pc", "pt", "em", "inch", "cm", "mm"}
KEYWORDS = {"in": "IN", "not": "NOT", "is": "IS", "like": "LIKE", "between": "BETWEEN",
            "and": "AND", "or": "OR", "div": "IDIV"}
SYSROOTS = {"viz", "dataLayer", "feature", "capabilities", "vendor"}

NUM_RE = re.compile(r"(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?")


class Tok:
    __slots__ = ("kind", "val", "pos", "ws")

    def __init__(self, kind, val, pos, ws):
        self.kind, self.val, self.pos, self.ws = kind, val, pos, ws

    def __repr__(self):
        return "Tok(%s,%r)" % (self.kind, self.val)


def _is_id_start(c):
    return c == "_" or c.isalpha() or (ord(c) > 0x7F and unicodedata.category(c)[0] in "LN" and not c.isdigit())


def _is_id_part(c):
    return _is_id_start(c) or c.isdigit() or unicodedata.category(c).startswith("M") or c in "‿⁀"


def lex(s):
    toks = []
    i, n = 0, len(s)
    ws = True
    while i < n:
        c = s[i]
        # whitespace
        if c.isspace():
            j = i
            while j < n and s[j].isspace():
                j += 1
            # NEGATIVE_NUMERIC_LITERAL: ws '-' NUMERIC
            if j < n and s[j] == "-":
                m = NUM_RE.match(s, j + 1)
                if m:
                    toks.append(Tok("NEG", s[j:m.end()], i, True))
                    i = m.end()
                    ws = False
                    continue
            i = j
            ws = True
            continue
        if s.startswith("//", i):
            j = s.find("\n", i)
            i = n if j < 0 else j
            ws = True
            continue
        if s.startswith("/*", i):
            j = s.find("*/", i + 2)
            if j < 0:
                raise ParseError("unterminated comment")
            i = j + 2
            ws = True
            continue
        start = i
        if c == "'":
            parts = []
            while True:
                # one quoted part
                j = i + 1
                buf = []
                while True:
                    if j >= n:
                        raise ParseError("unterminated text literal")
                    if s[j] == "'":
                        if j + 1 < n and s[j + 1] == "'":
                            buf.append("'")
                            j += 2
                            continue
                        break
                    if s[j] == "\\" and j + 1 < n and s[j + 1] == "'":
                        buf.append("'")
                        j += 2
                        continue
                    buf.append(s[j])
                    j += 1
                parts.append("".join(buf))
                i = j + 1
                k = i
                while k < n and s[k].isspace():
                    k += 1
                if k > i and k < n and s[k] == "'":
                    i = k
                    continue
                break
            toks.append(Tok("STR", "".join(parts), start, ws))
            ws = False
            continue
        if c == '"':
            j = s.find('"', i + 1)
            if j < 0:
                raise ParseError("unterminated quoted identifier")
            toks.append(Tok("QID", s[i + 1:j], start, ws))
            i = j + 1
            ws = False
            continue
        m = NUM_RE.match(s, i)
        if m and not (c == "." and False):
            toks.append(Tok("NUM", m.group(0), start, ws))
            i = m.end()
            ws = False
            continue
        if c == "#":
            m = re.compile(r"#[0-9a-fA-F]+").match(s, i)
            if not m:
                raise ParseError("bad hex literal")
            toks.append(Tok("HEX", m.group(0), start, ws))
            i = m.end()
            ws = False
            continue
        if _is_id_start(c):
            j = i + 1
            while j < n and _is_id_part(s[j]):
                j += 1
            word = s[i:j]
            low = word.lower()
            if low in KEYWORDS:
                toks.append(Tok(KEYWORDS[low], word, start, ws))
            elif word in UNITS:
                toks.append(Tok("UNIT", word, start, ws))
            else:
                toks.append(Tok("ID", word, start, ws))
            i = j
            ws = False
            continue
        for op in ("<>", "<=", ">="):
            if s.startswith(op, i):
                toks.append(Tok(op, op, start, ws))
                i += 2
                ws = False
                break
        else:
            if c in "{}.;[](),=<>?:*/%^-+@":
                toks.append(Tok(c, c, start, ws))
                i += 1
                ws = False
            else:
                raise ParseError("unexpected character %r at %d" % (c, i))
            continue
        continue
    toks.append(Tok("EOF", "", n, True))
    return toks


def num_value(text):
    if re.fullmatch(r"\d+", text):
        return int(text)
    return float(text)


class Parser:
    def __init__(self, toks):
        self.t = toks
        self.i = 0

    # --- helpers
    @property
    def cur(self):
        return self.t[self.i]

    def peek(self, k=1):
        j = min(self.i + k, len(self.t) - 1)
        return self.t[j]

    def next(self):
        tok = self.t[self.i]
        if tok.kind != "EOF":
            self.i += 1
        return tok

    def accept(self, kind):
        if self.cur.kind == kind:
            return self.next()
        return None

    def expect(self, kind):
        if self.cur.kind != kind:
            raise ParseError("expected %s but found %r at %d" % (kind, self.cur.val, self.cur.pos))
        return self.next()

    def is_ident(self, tok=None):
        tok = tok or self.cur
        return tok.kind in ("ID", "UNIT", "QID")

    # --- expression grammar
    def parse_expression(self):
        return self.parse_cond()

    def parse_cond(self):
        c = self.parse_or()
        if self.cur.kind == "?":
            self.next()
            a = self.parse_cond()
            self.expect(":")
            b = self.parse_cond()
            return {"op": "?:", "args": [c, a, b]}
        return c

    def parse_or(self):
        l = self.parse_and()
        while self.cur.kind == "OR":
            self.next()
            r = self.parse_and()
            l = {"op": "or", "args": [l, r]}
        return l

    def parse_and(self):
        l = self.parse_not()
        while self.cur.kind == "AND":
            self.next()
            r = self.parse_not()
            l = {"op": "and", "args": [l, r]}
        return l

    def parse_not(self):
        if self.cur.kind == "NOT":
            self.next()
            return {"op": "not", "args": [self.parse_not()]}
        return self.parse_between()

    def parse_between(self):
        l = self.parse_rel()
        neg = False
        if self.cur.kind == "BETWEEN":
            self.next()
        elif self.cur.kind == "NOT" and self.peek().kind == "BETWEEN":
            self.next()
            self.next()
            neg = True
        else:
            return l
        lo = self.parse_add()
        self.expect("AND")
        hi = self.parse_add()
        node = {"op": "between", "args": [l, lo, hi]}
        if neg:
            node = {"op": "not", "args": [node]}
        return node

    def parse_rel(self):
        l = self.parse_add()
        while True:
            k = self.cur.kind
            if k in ("=", "<>", "<", "<=", ">", ">="):
                self.next()
                r = self.parse_add()
                l = {"op": k, "args": [l, r]}
            elif k == "IN":
                self.next()
                l = {"op": "in", "args": [l, self.parse_in_rhs()]}
            elif k == "NOT" and self.peek().kind == "IN":
                self.next()
                self.next()
                l = {"op": "not", "args": [{"op": "in", "args": [l, self.parse_in_rhs()]}]}
            elif k == "IS":
                self.next()
                neg = bool(self.accept("NOT"))
                r = self.parse_add()
                if not (r is None):
                    raise ParseError("`is` is only used with a null second operand")
                node = {"op": "isNull", "args": [l]}
                l = {"op": "not", "args": [node]} if neg else node
            elif k == "LIKE":
                self.next()
                r = self.parse_add()
                l = {"op": "like", "args": [l, r]}
            elif k == "NOT" and self.peek().kind == "LIKE":
                self.next()
                self.next()
                r = self.parse_add()
                l = {"op": "not", "args": [{"op": "like", "args": [l, r]}]}
            else:
                return l

    def parse_in_rhs(self):
        if self.cur.kind == "(":
            save = self.i
            self.next()
            if self.accept(")"):
                return []
            items = [self.parse_expression()]
            comma = False
            while self.accept(","):
                comma = True
                items.append(self.parse_expression())
            self.expect(")")
            return items
        return self.parse_add()

    def parse_add(self):
        l = self.parse_mul()
        while self.cur.kind in ("-", "+"):
            op = self.next().kind
            r = self.parse_mul()
            l = {"op": op, "args": [l, r]}
        return l

    def parse_mul(self):
        l = self.parse_neg()
        while self.cur.kind in ("*", "/", "IDIV", "%"):
            k = self.next().kind
            op = {"IDIV": "div"}.get(k, k)
            r = self.parse_neg()
            l = {"op": op, "args": [l, r]}
        return l

    def parse_neg(self):
        k = self.cur.kind
        if k == "-":
            if self.peek().kind == "NUM":
                return self.parse_pow()
            self.next()
            return {"op": "-", "args": [self.parse_neg()]}
        if k == "+":
            if self.peek().kind == "NUM":
                return self.parse_pow()
            raise ParseError("`+` is only allowed as the sign of a number")
        return self.parse_pow()

    def parse_pow(self):
        base, negconst = self.parse_postfix_flag()
        first = True
        while self.cur.kind == "^":
            self.next()
            rhs = self.parse_pow_operand()
            if first and negconst:
                base = {"op": "-", "args": [{"op": "^", "args": [_neg_const(base), rhs]}]}
            else:
                base = {"op": "^", "args": [base, rhs]}
            first = False
        return base

    def parse_pow_operand(self):
        if self.cur.kind == "-" and self.peek().kind != "NUM":
            self.next()
            return {"op": "-", "args": [self.parse_pow_operand()]}
        node, _ = self.parse_postfix_flag()
        return node

    def parse_postfix_flag(self):
        tok = self.cur
        negconst = tok.kind == "NEG" or (tok.kind == "-" and self.peek().kind == "NUM")
        node = self.parse_primary()
        if negconst and not _is_const(node):
            negconst = False
        while True:
            if self.cur.kind == "[" :
                self.next()
                idx = self.parse_expression()
                self.expect("]")
                node = {"$index": [node, idx]}
                negconst = False
            elif self.cur.kind == "." and self.is_ident(self.peek()):
                self.next()
                name = self.next().val
                node = {"$member": [node, name]}
                negconst = False
            else:
                break
        return node, negconst

    # --- primary
    def tuple_element_start(self):
        k = self.cur.kind
        return k in ("NUM", "NEG", "HEX", "@", "ID", "UNIT", "QID")

    def parse_tuple_element(self):
        tok = self.cur
        if tok.kind in ("NUM", "NEG") or (tok.kind in ("-", "+") and self.peek().kind == "NUM"):
            return self.parse_number()
        if tok.kind == "HEX":
            self.next()
            return {"$hex": tok.val}
        if tok.kind == "@":
            return self.parse_variable()
        if tok.kind in ("ID", "UNIT", "QID"):
            self.next()
            return self.ident_node(tok.val, tok.kind == "QID")
        raise ParseError("bad tuple element")

    def ident_node(self, name, quoted=False):
        if not quoted:
            low = name.lower()
            if low == "true":
                return True
            if low == "false":
                return False
            if low == "null":
                return None
        if "." in name and not quoted:
            root = name.split(".")[0]
            if root in SYSROOTS:
                return {"sysId": name}
        return {"property": name}

    def parse_number(self):
        tok = self.next()
        sign = 1
        if tok.kind == "NEG":
            sign = -1
            text = tok.val.lstrip().lstrip("-")
            text = tok.val.strip()[1:]
        elif tok.kind in ("-", "+"):
            sign = -1 if tok.kind == "-" else 1
            t2 = self.expect("NUM")
            text = t2.val
        else:
            text = tok.val
        v = num_value(text)
        if sign < 0:
            v = -v
        if self.cur.kind == "UNIT":
            u = self.next().val
            return {"$num": v, "unit": u}
        return v

    def parse_variable(self):
        self.expect("@")
        if not self.is_ident():
            raise ParseError("variable name expected")
        name = self.next().val
        return {"$ref": "#/$variables/" + name}

    def gather_tuple(self, first):
        if not self.tuple_element_start():
            return first
        els = [first]
        while self.tuple_element_start():
            els.append(self.parse_tuple_element())
        return {"$tuple": els}

    def parse_primary(self):
        tok = self.cur
        k = tok.kind
        if k in ("NUM", "NEG"):
            return self.gather_tuple(self.parse_number())
        if k in ("-", "+"):
            if self.peek().kind == "NUM":
                return self.gather_tuple(self.parse_number())
            raise ParseError("unexpected %r at %d" % (tok.val, tok.pos))
        if k == "HEX":
            self.next()
            return self.gather_tuple({"$hex": tok.val})
        if k == "@":
            return self.gather_tuple(self.parse_variable())
        if k == "STR":
            self.next()
            return tok.val
        if k == "QID":
            self.next()
            return self.gather_tuple({"property": tok.val})
        if k in ("ID", "UNIT"):
            self.next()
            name = tok.val
            nk = self.cur.kind
            if nk == "(":
                if self.looks_like_instance_paren():
                    return self.parse_instance(name, ")")
                return self.parse_call(name)
            if nk == "{":
                return self.parse_instance(name, "}")
            # dotted chain
            while self.cur.kind == "." and self.is_ident(self.peek()) and self.peek().kind != "QID":
                self.next()
                name += "." + self.next().val
            return self.gather_tuple(self.ident_node(name))
        if k == "(":
            self.next()
            if self.accept(")"):
                return []
            first = self.parse_expression()
            if self.cur.kind == ",":
                items = [first]
                while self.accept(","):
                    items.append(self.parse_expression())
                self.expect(")")
                return items
            self.expect(")")
            return first
        if k == "[":
            self.next()
            items = []
            if not self.accept("]"):
                items.append(self.parse_expression())
                while self.accept(","):
                    items.append(self.parse_expression())
                self.expect("]")
            return items
        if k == "{":
            return self.parse_instance(None, "}")
        raise ParseError("unexpected %r at %d" % (tok.val, tok.pos))

    def parse_call(self, name):
        self.expect("(")
        args = []
        if not self.accept(")"):
            args.append(self.parse_expression())
            while self.accept(","):
                args.append(self.parse_expression())
            self.expect(")")
        return {"op": name, "args": args}

    def looks_like_instance_paren(self):
        # `Name(` followed by `member:` or `member.x:` means an instance
        save = self.i
        try:
            self.next()  # (
            if not self.is_ident():
                return False
            self.parse_lhvalue()
            return self.cur.kind == ":"
        except ParseError:
            return False
        finally:
            self.i = save

    def parse_lhvalue(self):
        if not self.is_ident():
            raise ParseError("member name expected")
        path = [("k", self.next().val)]
        while True:
            if self.cur.kind == "." and self.is_ident(self.peek()):
                self.next()
                path.append(("k", self.next().val))
            elif self.cur.kind == "[" and self.peek().kind in ("NUM", "NEG", "-"):
                self.next()
                n = self.parse_number()
                if not isinstance(n, int):
                    raise ParseError("array index must be an integer constant")
                self.expect("]")
                path.append(("i", n))
            else:
                return path

    def parse_instance(self, cls, close):
        self.next()  # { or (
        members = []
        while True:
            while self.cur.kind in (";", ","):
                self.next()
            if self.cur.kind == close:
                self.next()
                break
            if self.cur.kind == "EOF":
                raise ParseError("unterminated instance")
            save = self.i
            path = None
            if self.is_ident():
                try:
                    path = self.parse_lhvalue()
                    if self.cur.kind != ":":
                        path = None
                except ParseError:
                    path = None
            if path is not None:
                self.expect(":")
                members.append((path, self.parse_expression()))
            else:
                self.i = save
                members.append((None, self.parse_expression()))
            if self.cur.kind not in (";", ",", close):
                raise ParseError("unexpected %r at %d in instance" % (self.cur.val, self.cur.pos))
        return {"$inst": cls, "members": members}


def _is_const(node):
    return isinstance(node, (int, float)) and not isinstance(node, bool) or (
        isinstance(node, dict) and "$num" in node)


def _neg_const(node):
    if isinstance(node, dict):
        return {"$num": -node["$num"], "unit": node["unit"]}
    return -node


def parse_expression_text(text):
    p = Parser(lex(text))
    node = p.parse_expression()
    if p.cur.kind != "EOF":
        raise ParseError("unexpected %r at %d" % (p.cur.val, p.cur.pos))
    return node


# ----------------------------------------------------------------- evaluator

def is_num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def is_int(v):
    return isinstance(v, int) and not isinstance(v, bool)


def fin(v):
    """Result of a real operation: NaN / infinity cannot be a JSON value -> NULL."""
    if isinstance(v, float) and (math.isnan(v) or math.isinf(v)):
        return None
    return v


class Ctx:
    def __init__(self, properties=None, system=None, definitions=None, variables=None):
        self.properties = properties or {}
        self.system = system or {}
        self.definitions = definitions or {}
        self.variables = variables or {}
        self._stack = []


def seeded_random(seed, n):
    h = hashlib.sha256(("%d:%d" % (seed, n)).encode()).digest()
    return int.from_bytes(h[:8], "big") / float(1 << 64)


def like_to_regex(pat):
    out = []
    i = 0
    while i < len(pat):
        c = pat[i]
        if c == "\\" and i + 1 < len(pat):
            out.append(re.escape(pat[i + 1]))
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


def three_and(vals):
    if any(v is False for v in vals):
        return False
    if any(v is None or not isinstance(v, bool) for v in vals):
        return None
    return True


def three_or(vals):
    if any(v is True for v in vals):
        return True
    if any(v is None or not isinstance(v, bool) for v in vals):
        return None
    return False


def values_equal(a, b):
    """Returns True/False, or None when the types cannot be compared."""
    if a is None or b is None:
        return None
    if is_num(a) and is_num(b):
        return a == b
    if isinstance(a, bool) and isinstance(b, bool):
        return a == b
    if isinstance(a, str) and isinstance(b, str):
        return a == b
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(values_equal(x, y) is True for x, y in zip(a, b))
    return None


def order(a, b):
    if a is None or b is None:
        return None
    if is_num(a) and is_num(b) or (isinstance(a, str) and isinstance(b, str)):
        return -1 if a < b else (1 if a > b else 0)
    if isinstance(a, bool) and isinstance(b, bool):
        return int(a) - int(b)
    return None


def round_half_away(x):
    if not math.isfinite(x):
        return None
    d = Decimal(x)
    r = int(d.copy_abs().quantize(Decimal(1), rounding=ROUND_HALF_UP))
    return -r if x < 0 else r


ACCENT_EXTRA = {"Ø": "O", "ø": "o", "Ł": "L", "ł": "l", "Đ": "D", "đ": "d", "Ħ": "H", "ħ": "h",
                "Ŧ": "T", "ŧ": "t", "ı": "i"}


def accenti(s):
    out = []
    for ch in unicodedata.normalize("NFD", s):
        if ch in ("゙", "゚"):
            out.append(ch)  # dakuten / handakuten are not removed
            continue
        if unicodedata.category(ch) == "Mn":
            continue
        out.append(ACCENT_EXTRA.get(ch, ch))
    return unicodedata.normalize("NFC", "".join(out))


FMT_RE = re.compile(r"%([-+ #0]*)(\d+)?(?:\.(\d+))?(hh|h|ll|l|L|z|j|t)?([diouxXeEfFgGcs%])")


def c_format(f, args):
    res = []
    pos = 0
    ai = 0
    for m in FMT_RE.finditer(f):
        res.append(f[pos:m.start()])
        pos = m.end()
        flags, width, prec, _, conv = m.groups()
        if conv == "%":
            res.append("%")
            continue
        if ai >= len(args):
            return None
        a = args[ai]
        ai += 1
        if conv in "diouxX":
            if not is_int(a):
                return None
        elif conv in "eEfFgG":
            if not is_num(a):
                return None
            a = float(a)
        elif conv == "c":
            if not (is_int(a) or (isinstance(a, str) and len(a) == 1)):
                return None
        elif conv == "s":
            if not isinstance(a, str):
                return None
        spec = "%" + (flags or "") + (width or "") + ("." + prec if prec is not None else "") + conv
        try:
            res.append(spec % a)
        except Exception:
            return None
    rest = f[pos:]
    if "%" in rest:
        return None  # invalid conversion specifier
    res.append(rest)
    if ai != len(args):
        return None
    return "".join(res)


def evaluate(node, ctx):
    if node is None or isinstance(node, (bool, int, float, str)):
        return node
    if isinstance(node, list):
        return [evaluate(e, ctx) for e in node]
    if not isinstance(node, dict):
        raise EvalError("bad node %r" % (node,))
    if "property" in node and len(node) == 1:
        v = ctx.properties.get(node["property"]) if isinstance(ctx.properties, dict) else None
        return v
    if "sysId" in node:
        return ctx.system.get(node["sysId"])
    if "$ref" in node:
        ref = node["$ref"]
        m = re.fullmatch(r"[^#]*#/\$variables/([^/]+)", ref)
        if not m:
            raise EvalError("bad variable reference %r" % ref)
        name = m.group(1)
        if name in ctx.variables:
            v = ctx.variables[name]
            return evaluate(v, ctx) if isinstance(v, (dict, list)) else v
        if name in ctx.definitions:
            if name in ctx._stack:
                raise EvalError("variable %s is defined in terms of itself" % name)
            ctx._stack.append(name)
            try:
                return evaluate(ctx.definitions[name], ctx)
            finally:
                ctx._stack.pop()
        return None
    if "$num" in node:
        return node["$num"]
    if "$tuple" in node:
        return [evaluate(e, ctx) for e in node["$tuple"]]
    if "$hex" in node:
        h = node["$hex"][1:]
        if len(h) != 6:
            return None
        return [int(h[i:i + 2], 16) for i in (0, 2, 4)]
    if "$index" in node:
        a = evaluate(node["$index"][0], ctx)
        i = evaluate(node["$index"][1], ctx)
        if not isinstance(a, list) or not is_int(i) or i < 0 or i >= len(a):
            return None
        return a[i]
    if "$member" in node:
        return None
    if "$inst" in node:
        raise EvalError("instance expressions are not evaluated here")
    if "op" in node:
        return eval_op(node["op"], node.get("args", []), ctx)
    raise EvalError("bad node %r" % (node,))


def eval_op(op, args, ctx):
    ev = lambda a: evaluate(a, ctx)
    if op == "and":
        return three_and([ev(a) for a in args])
    if op == "or":
        return three_or([ev(a) for a in args])
    if op == "not":
        v = ev(args[0])
        return (not v) if isinstance(v, bool) else None
    if op == "?:":
        c = ev(args[0])
        return ev(args[1]) if c is True else ev(args[2])
    if op == "isNull":
        return ev(args[0]) is None
    if op in ("=", "<>"):
        r = values_equal(ev(args[0]), ev(args[1]))
        return None if r is None else (r if op == "=" else not r)
    if op in ("<", "<=", ">", ">="):
        c = order(ev(args[0]), ev(args[1]))
        if c is None:
            return None
        return {"<": c < 0, "<=": c <= 0, ">": c > 0, ">=": c >= 0}[op]
    if op == "in":
        x = ev(args[0])
        lst = ev(args[1])
        if not isinstance(lst, list):
            return None
        if len(lst) == 0:
            return False
        if x is None:
            return None
        res = False
        for e in lst:
            r = values_equal(x, e)
            if r is True:
                return True
            if r is None:
                res = None
        return res
    if op == "between":
        x, lo, hi = ev(args[0]), ev(args[1]), ev(args[2])
        a, b = order(x, lo), order(x, hi)
        return three_and([None if a is None else a >= 0, None if b is None else b <= 0])
    if op == "like":
        a, p = ev(args[0]), ev(args[1])
        if not isinstance(a, str) or not isinstance(p, str):
            return None
        return like_to_regex(p).fullmatch(a) is not None
    if op == "notLike":
        r = eval_op("like", args, ctx)
        return None if r is None else not r
    # arithmetic
    if op in ("+", "-", "*", "/", "div", "%", "^"):
        vals = [ev(a) for a in args]
        if op == "-" and len(vals) == 1:
            v = vals[0]
            return -v if is_num(v) else None
        if len(vals) != 2 or not all(is_num(v) for v in vals):
            return None
        a, b = vals
        if op == "+":
            return fin(a + b)
        if op == "-":
            return fin(a - b)
        if op == "*":
            return fin(a * b)
        if op == "/":
            return None if b == 0 else fin(a / b)
        if op == "div":
            if b == 0:
                return None
            if is_int(a) and is_int(b):
                q = abs(a) // abs(b)
                return q if (a >= 0) == (b >= 0) else -q
            return int(math.trunc(a / b))
        if op == "%":
            if b == 0:
                return None
            if is_int(a) and is_int(b):
                r = abs(a) % abs(b)
                return r if a >= 0 else -r
            return fin(math.fmod(a, b))
        if op == "^":
            return power(a, b)
    return call_function(op, [ev(a) for a in args])


def power(a, b):
    if a == 0 and b < 0:
        return None
    if a < 0 and float(b) != math.floor(b):
        return None
    if is_int(a) and is_int(b) and b >= 0:
        return a ** b
    try:
        return fin(math.pow(a, b))
    except (OverflowError, ValueError):
        return None


def call_function(name, a):
    n = len(a)

    def nums(k):
        return n == k and all(is_num(x) for x in a)

    def strs(k):
        return n == k and all(isinstance(x, str) for x in a)

    def lists(k):
        return n == k and all(isinstance(x, list) for x in a)

    def real(fn, domain=None):
        if not nums(1):
            return None
        x = a[0]
        if domain is not None and not domain(x):
            return None
        try:
            return fin(fn(x))
        except (OverflowError, ValueError):
            return None

    if name == "abs":
        return abs(a[0]) if nums(1) else None
    if name == "acos":
        return real(math.acos, lambda x: -1 <= x <= 1)
    if name == "asin":
        return real(math.asin, lambda x: -1 <= x <= 1)
    if name == "atan":
        return real(math.atan)
    if name == "atan2":
        return fin(math.atan2(a[0], a[1])) if nums(2) else None
    if name == "ceil":
        return real(lambda x: math.ceil(x))
    if name == "floor":
        return real(lambda x: math.floor(x))
    if name == "round":
        return round_half_away(a[0]) if nums(1) else None
    if name == "cos":
        return real(math.cos)
    if name == "cosh":
        return real(math.cosh)
    if name == "sin":
        return real(math.sin)
    if name == "sinh":
        return real(math.sinh)
    if name == "tan":
        return real(math.tan)
    if name == "tanh":
        return real(math.tanh)
    if name == "exp":
        return real(math.exp)
    if name == "log":
        return real(math.log, lambda x: x > 0)
    if name == "log10":
        return real(math.log10, lambda x: x > 0)
    if name == "sqrt":
        return real(math.sqrt, lambda x: x >= 0)
    if name == "max":
        return max(a) if n >= 1 and all(is_num(x) for x in a) else None
    if name == "min":
        return min(a) if n >= 1 and all(is_num(x) for x in a) else None
    if name == "pow":
        return power(a[0], a[1]) if nums(2) else None
    if name == "random":
        return _random.random() if n == 0 else None
    if name == "seededRandom":
        return seeded_random(a[0], a[1]) if n == 2 and all(is_int(x) for x in a) else None
    if name == "contains":
        return (a[1] in a[0]) if strs(2) else None
    if name == "startsWith":
        return a[0].startswith(a[1]) if strs(2) else None
    if name == "endsWith":
        return a[0].endswith(a[1]) if strs(2) else None
    if name == "casei":
        return a[0].casefold() if strs(1) else None
    if name == "accenti":
        return accenti(a[0]) if strs(1) else None
    if name == "lowerCase":
        return a[0].lower() if strs(1) else None
    if name == "upperCase":
        return a[0].upper() if strs(1) else None
    if name == "concatenate":
        return a[0] + a[1] if strs(2) else None
    if name == "substitute":
        return a[0].replace(a[1], a[2]) if strs(3) and a[1] != "" else (None if strs(3) else None)
    if name == "format":
        if n >= 1 and isinstance(a[0], str):
            return c_format(a[0], a[1:])
        return None
    if name in ("a_contains", "a_containedBy", "a_equals", "a_overlaps"):
        if not lists(2):
            return None
        x, y = a
        inn = lambda e, arr: any(values_equal(e, f) is True for f in arr)
        if name == "a_contains":
            return all(inn(e, x) for e in y)
        if name == "a_containedBy":
            return all(inn(e, y) for e in x)
        if name == "a_equals":
            return len(x) == len(y) and all(values_equal(e, f) is True for e, f in zip(x, y))
        return any(inn(e, y) for e in x)
    raise EvalError("unknown function %r" % name)
