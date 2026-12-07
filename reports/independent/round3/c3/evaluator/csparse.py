"""Lexer and parser for CartoSym-CSS (written from clause 16 and the ANTLR grammar in spec/1-core/schemas).

AST nodes are dicts with a key "k":
  num {v, u}, str {v}, id {v, q}, var {v}, hex {v}, tuple {items}, array {items},
  group {e}, inst {cls, members:[(path|None, expr)]}, op {op, args}, call {name, args},
  member {base, name}, index {base, idx}
"""
import re


class CssError(Exception):
    pass


KEYWORDS = {"in": "IN", "not": "NOT", "is": "IS", "like": "LIKE", "between": "BETWEEN",
            "and": "AND", "or": "OR", "div": "IDIV"}
UNITS = {"px", "m", "ft", "pc", "pt", "em", "inch", "cm", "mm"}

_ID_START = ("A-Za-z_À-ÖØ-öø-˿Ͱ-ͽͿ-῾‌‍"
             "⁰-↏Ⰰ-⿯、-퟿豈-﷏ﷰ-�")
_ID_PART = _ID_START + "0-9̀-ͯ‿⁀"
RE_ID = re.compile("[" + _ID_START + "][" + _ID_PART + "]*")
RE_QID = re.compile(r'"[^"]*"')
RE_NUM = re.compile(r"(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?")
RE_NEG = re.compile(r"[ \t\r\n]+-((?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?)")
RE_HEX = re.compile(r"#[0-9a-fA-F]+")
_PART = r"'(?:''|\\\\|\\'|[^'\\]|\\)*'"
RE_STR = re.compile(_PART + r"(?:[ \t\r\n]+" + _PART + r")*")
RE_STRPART = re.compile(_PART)
OPS = [("<>", "NEQ"), ("<=", "LTEQ"), (">=", "GTEQ"), ("{", "LCBR"), ("}", "RCBR"), (".", "DOT"),
       (";", "SEMI"), ("[", "LSBR"), ("]", "RSBR"), ("(", "LPAR"), (")", "RPAR"), (",", "COMMA"),
       ("=", "EQ"), ("<", "LT"), (">", "GT"), ("?", "QUESTION"), (":", "COLON"), ("*", "MUL"),
       ("/", "DIV"), ("%", "MOD"), ("^", "POW"), ("-", "MINUS"), ("+", "PLUS"), ("@", "AT")]


def num_value(text):
    if re.fullmatch(r"[0-9]+", text):
        return int(text)
    return float(text)


def unescape_str(lit):
    parts = RE_STRPART.findall(lit)
    out = []
    for p in parts:
        body = p[1:-1]
        body = body.replace("''", "'").replace("\\'", "'")
        out.append(body)
    return "".join(out)


def lex(src):
    toks = []
    i = 0
    n = len(src)
    while i < n:
        c = src[i]
        if c in " \t\r\n ":
            m = RE_NEG.match(src, i)
            if m:
                toks.append(("NEG", "-" + m.group(1), i))
                i = m.end()
            else:
                i += 1
            continue
        if src.startswith("/*", i):
            j = src.find("*/", i + 2)
            if j < 0:
                raise CssError("unterminated comment")
            i = j + 2
            continue
        if src.startswith("//", i):
            j = src.find("\n", i)
            i = n if j < 0 else j
            continue
        if c == "'":
            m = RE_STR.match(src, i)
            if not m:
                raise CssError("bad text literal at %d" % i)
            toks.append(("STR", unescape_str(m.group(0)), i))
            i = m.end()
            continue
        m = RE_NUM.match(src, i)
        if m:
            toks.append(("NUM", m.group(0), i))
            i = m.end()
            continue
        if c == "#":
            m = RE_HEX.match(src, i)
            if not m:
                raise CssError("bad hex literal")
            toks.append(("HEX", m.group(0), i))
            i = m.end()
            continue
        if c == '"':
            m = RE_QID.match(src, i)
            if not m:
                raise CssError("bad quoted identifier")
            toks.append(("QID", m.group(0)[1:-1], i))
            i = m.end()
            continue
        m = RE_ID.match(src, i)
        if m:
            w = m.group(0)
            if w.lower() in KEYWORDS:
                toks.append((KEYWORDS[w.lower()], w, i))
            elif w in UNITS:
                toks.append(("UNIT", w, i))
            else:
                toks.append(("ID", w, i))
            i = m.end()
            continue
        for s, name in OPS:
            if src.startswith(s, i):
                toks.append((name, s, i))
                i += len(s)
                break
        else:
            raise CssError("unexpected character %r at %d" % (c, i))
    toks.append(("EOF", "", n))
    return toks


class Parser:
    def __init__(self, src):
        self.t = lex(src)
        self.p = 0

    # --- token helpers
    def peek(self, k=0):
        return self.t[min(self.p + k, len(self.t) - 1)]

    def tt(self, k=0):
        return self.peek(k)[0]

    def next(self):
        tok = self.t[self.p]
        self.p += 1
        return tok

    def expect(self, kind):
        tok = self.next()
        if tok[0] != kind:
            raise CssError("expected %s but found %s %r at %d" % (kind, tok[0], tok[1], tok[2]))
        return tok

    def is_name(self, k=0):
        return self.tt(k) in ("ID", "UNIT", "QID")

    # --- expressions
    def parse_expression_all(self):
        e = self.parse_ternary()
        self.expect("EOF")
        return e

    def parse_ternary(self):
        c = self.parse_or()
        if self.tt() == "QUESTION":
            self.next()
            a = self.parse_ternary()
            self.expect("COLON")
            b = self.parse_ternary()
            return {"k": "op", "op": "?:", "args": [c, a, b]}
        return c

    def parse_or(self):
        left = self.parse_and()
        while self.tt() == "OR":
            self.next()
            right = self.parse_and()
            left = {"k": "op", "op": "or", "args": [left, right]}
        return left

    def parse_and(self):
        left = self.parse_not()
        while self.tt() == "AND":
            self.next()
            right = self.parse_not()
            left = {"k": "op", "op": "and", "args": [left, right]}
        return left

    def parse_not(self):
        if self.tt() == "NOT":
            self.next()
            return {"k": "op", "op": "not", "args": [self.parse_not()]}
        return self.parse_between()

    def parse_between(self):
        left = self.parse_rel()
        neg = False
        if self.tt() == "BETWEEN" or (self.tt() == "NOT" and self.tt(1) == "BETWEEN"):
            if self.tt() == "NOT":
                self.next()
                neg = True
            self.next()
            lo = self.parse_add()
            self.expect("AND")
            hi = self.parse_add()
            node = {"k": "op", "op": "between", "args": [left, lo, hi]}
            if neg:
                node = {"k": "op", "op": "not", "args": [node]}
            return node
        return left

    REL = {"EQ": "=", "NEQ": "<>", "LT": "<", "LTEQ": "<=", "GT": ">", "GTEQ": ">="}

    def parse_rel(self):
        left = self.parse_add()
        while True:
            t = self.tt()
            if t in self.REL:
                self.next()
                right = self.parse_add()
                left = {"k": "op", "op": self.REL[t], "args": [left, right]}
            elif t == "IN" or (t == "NOT" and self.tt(1) == "IN"):
                neg = t == "NOT"
                if neg:
                    self.next()
                self.next()
                right = self.parse_in_rhs()
                node = {"k": "op", "op": "in", "args": [left, right]}
                left = {"k": "op", "op": "not", "args": [node]} if neg else node
            elif t == "LIKE" or (t == "NOT" and self.tt(1) == "LIKE"):
                neg = t == "NOT"
                if neg:
                    self.next()
                self.next()
                right = self.parse_add()
                node = {"k": "op", "op": "like", "args": [left, right]}
                left = {"k": "op", "op": "not", "args": [node]} if neg else node
            elif t == "IS":
                self.next()
                neg = False
                if self.tt() == "NOT":
                    self.next()
                    neg = True
                right = self.parse_add()
                if not (right["k"] == "id" and not right["q"] and right["v"].lower() == "null"):
                    raise CssError("`is` is only used with the null literal")
                node = {"k": "op", "op": "isNull", "args": [left]}
                left = {"k": "op", "op": "not", "args": [node]} if neg else node
            else:
                return left

    def parse_in_rhs(self):
        if self.tt() == "LPAR":
            save = self.p
            self.next()
            if self.tt() == "RPAR":
                self.next()
                return {"k": "array", "items": []}
            first = self.parse_ternary()
            if self.tt() == "RPAR":
                self.next()
                return {"k": "array", "items": [first]}
            if self.tt() == "COMMA":
                items = [first]
                while self.tt() == "COMMA":
                    self.next()
                    items.append(self.parse_ternary())
                self.expect("RPAR")
                return {"k": "array", "items": items}
            raise CssError("bad list after in")
        return self.parse_add()

    def parse_add(self):
        left = self.parse_mul()
        while self.tt() in ("PLUS", "MINUS"):
            op = "+" if self.next()[0] == "PLUS" else "-"
            right = self.parse_mul()
            left = {"k": "op", "op": op, "args": [left, right]}
        return left

    def parse_mul(self):
        left = self.parse_unary()
        while self.tt() in ("MUL", "DIV", "IDIV", "MOD"):
            t = self.next()[0]
            op = {"MUL": "*", "DIV": "/", "IDIV": "div", "MOD": "%"}[t]
            right = self.parse_unary()
            left = {"k": "op", "op": op, "args": [left, right]}
        return left

    def parse_unary(self):
        if self.tt() == "MINUS" and self.tt(1) != "NUM":
            self.next()
            return {"k": "op", "op": "-", "args": [self.parse_unary()]}
        if self.tt() == "PLUS" and self.tt(1) != "NUM":
            raise CssError("`+` is only allowed as the sign of a number")
        return self.parse_pow()

    def parse_pow(self):
        left = self.parse_postfix()
        signed_neg = (left["k"] == "num" and left.get("signed") and left["v"] < 0)
        if self.tt() == "POW" and signed_neg:
            left = dict(left)
            left["v"] = -left["v"]
            left.pop("signed", None)
            chain = left
            while self.tt() == "POW":
                self.next()
                chain = {"k": "op", "op": "^", "args": [chain, self.parse_pow_rhs()]}
            return {"k": "op", "op": "-", "args": [chain]}
        while self.tt() == "POW":
            self.next()
            left = {"k": "op", "op": "^", "args": [left, self.parse_pow_rhs()]}
        return left

    def parse_pow_rhs(self):
        if self.tt() == "MINUS" and self.tt(1) != "NUM":
            self.next()
            return {"k": "op", "op": "-", "args": [self.parse_postfix()]}
        return self.parse_postfix()

    def parse_postfix(self):
        base = self.parse_atom()
        while True:
            if self.tt() == "DOT" and self.is_name(1):
                self.next()
                base = {"k": "member", "base": base, "name": self.next()[1]}
            elif self.tt() == "LSBR":
                self.next()
                idx = self.parse_ternary()
                self.expect("RSBR")
                base = {"k": "index", "base": base, "idx": idx}
            else:
                return base

    def parse_constant(self):
        t = self.tt()
        signed = False
        if t == "NEG":
            text = self.next()[1]
            signed = True
        elif t in ("MINUS", "PLUS") and self.tt(1) == "NUM":
            sign = self.next()[0]
            text = self.next()[1]
            if sign == "MINUS":
                text = "-" + text
            signed = True
        else:
            text = self.next()[1]
        v = num_value(text.lstrip("-")) if True else None
        if text.startswith("-"):
            v = -v
        node = {"k": "num", "v": v, "u": None}
        if signed:
            node["signed"] = True
        if self.tt() == "UNIT":
            node["u"] = self.next()[1]
        return node

    def starts_tuple_element(self):
        t = self.tt()
        return t in ("NUM", "NEG", "HEX", "ID", "UNIT", "QID", "AT")

    def parse_atom(self):
        t = self.tt()
        if t in ("NUM", "NEG") or (t in ("MINUS", "PLUS") and self.tt(1) == "NUM"):
            first = self.parse_constant()
            return self.maybe_tuple(first)
        if t == "HEX":
            return self.maybe_tuple({"k": "hex", "v": self.next()[1]})
        if t == "STR":
            return {"k": "str", "v": self.next()[1]}
        if t == "AT":
            self.next()
            if not self.is_name():
                raise CssError("variable name expected")
            return self.maybe_tuple({"k": "var", "v": self.next()[1]})
        if t in ("ID", "UNIT", "QID"):
            name = self.next()
            if name[0] != "QID" and self.tt() == "LPAR":
                return self.parse_call_or_instance(name[1])
            if name[0] != "QID" and self.tt() == "LCBR":
                return self.parse_instance(name[1])
            return self.maybe_tuple({"k": "id", "v": name[1], "q": name[0] == "QID"})
        if t == "LCBR":
            return self.parse_instance(None)
        if t == "LPAR":
            self.next()
            if self.tt() == "RPAR":
                self.next()
                return {"k": "array", "items": []}
            first = self.parse_ternary()
            if self.tt() == "RPAR":
                self.next()
                return {"k": "group", "e": first}
            if self.tt() == "COMMA":
                items = [first]
                while self.tt() == "COMMA":
                    self.next()
                    items.append(self.parse_ternary())
                self.expect("RPAR")
                return {"k": "array", "items": items}
            tok = self.peek()
            raise CssError("unexpected %s at %d" % (tok[0], tok[2]))
        if t == "LSBR":
            self.next()
            items = []
            if self.tt() != "RSBR":
                items.append(self.parse_ternary())
                while self.tt() == "COMMA":
                    self.next()
                    items.append(self.parse_ternary())
            self.expect("RSBR")
            return {"k": "array", "items": items}
        tok = self.peek()
        raise CssError("unexpected %s %r at %d" % (tok[0], tok[1], tok[2]))

    def parse_tuple_element(self):
        t = self.tt()
        if t in ("NUM", "NEG") or (t in ("MINUS", "PLUS") and self.tt(1) == "NUM"):
            return self.parse_constant()
        if t == "HEX":
            return {"k": "hex", "v": self.next()[1]}
        if t == "AT":
            self.next()
            return {"k": "var", "v": self.next()[1]}
        name = self.next()
        return {"k": "id", "v": name[1], "q": name[0] == "QID"}

    def maybe_tuple(self, first):
        if not self.starts_tuple_element():
            return first
        # an identifier followed by '(' or '{' is not a tuple element (call / instance), keep simple
        items = [first]
        while self.starts_tuple_element():
            if self.tt() in ("ID", "UNIT") and self.tt(1) in ("LPAR", "LCBR"):
                break
            items.append(self.parse_tuple_element())
        if len(items) == 1:
            return first
        return {"k": "tuple", "items": items}

    # --- instances and calls
    def try_lhvalue(self):
        """Parse lhValue followed by ':' ; return path or None (restoring position)."""
        save = self.p
        if not self.is_name():
            return None
        path = [("m", self.next()[1])]
        while True:
            if self.tt() == "DOT" and self.is_name(1):
                self.next()
                path.append(("m", self.next()[1]))
            elif self.tt() == "LSBR" and self.tt(1) in ("NUM", "MINUS", "NEG", "PLUS", "HEX") :
                self.next()
                c = self.parse_constant()
                if self.tt() != "RSBR":
                    self.p = save
                    return None
                self.next()
                if c["u"] is not None or not isinstance(c["v"], int):
                    raise CssError("array index must be an integer")
                path.append(("i", c["v"]))
            else:
                break
        if self.tt() == "COLON":
            self.next()
            return path
        self.p = save
        return None

    def parse_members(self, closer):
        members = []
        while self.tt() != closer:
            path = self.try_lhvalue()
            if path is not None:
                members.append((path, self.parse_ternary()))
            else:
                members.append((None, self.parse_ternary()))
            if self.tt() in ("COMMA", "SEMI"):
                self.next()
            elif self.tt() != closer:
                tok = self.peek()
                raise CssError("unexpected %s %r at %d" % (tok[0], tok[1], tok[2]))
        return members

    def parse_instance(self, cls):
        self.expect("LCBR")
        members = self.parse_members("RCBR")
        self.expect("RCBR")
        return {"k": "inst", "cls": cls, "members": members}

    def parse_call_or_instance(self, name):
        self.expect("LPAR")
        members = self.parse_members("RPAR")
        self.expect("RPAR")
        if any(m[0] is not None for m in members):
            return {"k": "inst", "cls": name, "members": members}
        return {"k": "call", "name": name, "args": [m[1] for m in members]}

    # --- style sheet
    def parse_stylesheet(self):
        meta = {}
        while self.tt() == "DOT" and self.tt(1) == "ID" and self.tt(2) == "STR":
            self.next()
            key = self.next()[1]
            val = self.next()[1]
            meta.setdefault(key, []).append(val)
        defs = []
        while self.tt() == "AT":
            self.next()
            nm = self.next()[1]
            self.expect("EQ")
            e = self.parse_ternary()
            self.expect("SEMI")
            defs.append((nm, e))
        rules = []
        while self.tt() != "EOF":
            rules.append(self.parse_rule())
        return {"meta": meta, "defs": defs, "rules": rules}

    def parse_rule(self):
        layers = []
        exprs = []
        while self.tt() != "LCBR":
            if self.is_name():
                layers.append(self.next()[1])
            elif self.tt() == "LSBR":
                self.next()
                exprs.append(self.parse_ternary())
                self.expect("RSBR")
            else:
                tok = self.peek()
                raise CssError("unexpected %s %r at %d in selector" % (tok[0], tok[1], tok[2]))
        self.expect("LCBR")
        rule = {"layers": layers, "exprs": exprs, "name": None, "assign": [], "nested": []}
        if self.tt() == "DOT" and self.tt(1) == "ID" and self.peek(1)[1] == "name" and self.tt(2) == "STR":
            self.next()
            self.next()
            rule["name"] = self.next()[1]
        while self.tt() != "RCBR":
            path = self.try_lhvalue()
            if path is not None:
                e = self.parse_ternary()
                self.expect("SEMI")
                if rule["nested"]:
                    raise CssError("property assignment after a nested rule")
                rule["assign"].append((path, e))
            elif self.tt() in ("LCBR", "LSBR") or self.is_name():
                rule["nested"].append(self.parse_rule())
            else:
                tok = self.peek()
                raise CssError("unexpected %s %r at %d" % (tok[0], tok[1], tok[2]))
        self.expect("RCBR")
        return rule


def parse_expression(src):
    return Parser(src).parse_expression_all()


def parse_stylesheet(src):
    p = Parser(src)
    s = p.parse_stylesheet()
    return s
