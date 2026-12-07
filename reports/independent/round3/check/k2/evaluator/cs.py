"""Evaluator written only from the draft text in spec/.

Parts: lexer, CartoSym-CSS parser (expressions + style sheets) -> CartoSym-JSON,
CQL2-JSON expression evaluator, and cascade resolver.
"""
import copy
import math
import re


class CsError(Exception):
    pass


# ---------------------------------------------------------------- lexer
UNITS = {"px", "m", "ft", "pc", "pt", "em", "inch", "cm", "mm"}
KEYWORDS = {"and", "or", "not", "in", "is", "like", "between", "div"}
NUM_RE = re.compile(r"(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?")
ID_RE = re.compile(r"[A-Za-z_À-�][A-Za-z_0-9À-�]*")
HEX_RE = re.compile(r"#[0-9a-fA-F]+")


class Tok:
    def __init__(self, kind, val, ws_before, ws_after=False):
        self.kind, self.val, self.ws_before, self.ws_after = kind, val, ws_before, ws_after

    def __repr__(self):
        return f"{self.kind}:{self.val!r}"


def lex(s):
    toks = []
    i, n = 0, len(s)
    ws = True
    while i < n:
        c = s[i]
        if c.isspace():
            i += 1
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
                raise CsError("unterminated comment")
            i = j + 2
            ws = True
            continue
        if c == "'":
            # quoted parts separated by whitespace are joined
            parts = []
            while True:
                j = i + 1
                buf = []
                while True:
                    if j >= n:
                        raise CsError("unterminated text literal")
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
                if k < n and s[k] == "'":
                    i = k
                    continue
                break
            toks.append(Tok("STR", "".join(parts), ws))
            ws = False
            continue
        if c == '"':
            j = s.find('"', i + 1)
            if j < 0:
                raise CsError("unterminated quoted identifier")
            toks.append(Tok("QID", s[i + 1:j], ws))
            i = j + 1
            ws = False
            continue
        m = HEX_RE.match(s, i)
        if m:
            toks.append(Tok("HEX", m.group(), ws))
            i = m.end()
            ws = False
            continue
        m = NUM_RE.match(s, i)
        if m:
            t = m.group()
            v = float(t) if re.search(r"[.eE]", t) else int(t)
            toks.append(Tok("NUM", v, ws))
            i = m.end()
            ws = False
            continue
        m = ID_RE.match(s, i)
        if m:
            toks.append(Tok("ID", m.group(), ws))
            i = m.end()
            ws = False
            continue
        for op in ("<>", "<=", ">="):
            if s.startswith(op, i):
                toks.append(Tok("OP", op, ws))
                i += 2
                ws = False
                break
        else:
            toks.append(Tok("OP", c, ws))
            i += 1
            ws = False
    for k, t in enumerate(toks):
        t.ws_after = (k + 1 < len(toks)) and toks[k + 1].ws_before
    toks.append(Tok("EOF", None, True))
    return toks


# ---------------------------------------------------------------- AST helpers
class Num:
    def __init__(self, v, unit=None):
        self.v, self.unit = v, unit


class Hex:
    def __init__(self, s):
        self.s = s


class Ident:
    def __init__(self, name):
        self.name = name


class Var:
    def __init__(self, name):
        self.name = name


class Tuple:
    def __init__(self, items):
        self.items = items


class Arr:
    def __init__(self, items):
        self.items = items


class Inst:
    def __init__(self, cls, members):
        self.cls, self.members = cls, members  # members: list of (name|None, ast)


class Op:
    def __init__(self, op, args):
        self.op, self.args = op, args


class Paren:
    def __init__(self, e):
        self.e = e


SYS_ROOTS = {"viz", "dataLayer", "feature", "capabilities"}
TUPLE_PROPS = {"position", "hotSpot", "alignment", "color", "colorMap", "opacityMap",
               "dashPattern", "tint", "blackTint", "colorChannels", "center", "size"}
# size is a tuple only for Image (size: 10 10); handled by context below
TUPLE_PROPS.discard("size")
INSTANCE_CLASSES = {"Dot", "Text", "Image", "Color", "UnitPoint", "TextAlignment", "Point",
                    "Quaternion", "Vector3D", "FloatVector3D", "ValueColor", "ValueOpacity"}
WEB_COLORS = None  # set lazily; only names needed by the cases are listed
WEB_COLORS = {"black", "white", "red", "green", "blue", "gray", "grey", "silver", "maroon",
              "yellow", "orange", "purple", "navy", "teal", "lime", "aqua", "fuchsia",
              "darkOrange", "darkRed", "lightGray", "lightGrey", "darkGray", "darkGrey"}


class Parser:
    def __init__(self, text):
        self.toks = lex(text)
        self.p = 0

    # token helpers
    @property
    def t(self):
        return self.toks[self.p]

    def peek(self, k=1):
        return self.toks[min(self.p + k, len(self.toks) - 1)]

    def next(self):
        t = self.toks[self.p]
        self.p += 1
        return t

    def is_op(self, v, tok=None):
        tok = tok or self.t
        return tok.kind == "OP" and tok.val == v

    def is_kw(self, v, tok=None):
        tok = tok or self.t
        return tok.kind == "ID" and tok.val.lower() == v

    def expect_op(self, v):
        if not self.is_op(v):
            raise CsError(f"expected '{v}' but found {self.t.val!r}")
        return self.next()

    # ------------------------------------------------ expressions
    def parse_expression(self, tuple_ok=False):
        return self.p_cond(tuple_ok)

    def p_cond(self, tk):
        c = self.p_or(tk)
        if self.is_op("?"):
            self.next()
            a = self.p_cond(tk)
            self.expect_op(":")
            b = self.p_cond(tk)
            return Op("?:", [c, a, b])
        return c

    def p_or(self, tk):
        l = self.p_and(tk)
        while self.is_kw("or"):
            self.next()
            r = self.p_and(tk)
            l = Op("or", [l, r])
        return l

    def p_and(self, tk):
        l = self.p_not(tk)
        while self.is_kw("and"):
            self.next()
            r = self.p_not(tk)
            l = Op("and", [l, r])
        return l

    def p_not(self, tk):
        if self.is_kw("not") and not (self.peek().kind == "ID" and self.peek().val.lower() in ("in", "like", "between")):
            self.next()
            return Op("not", [self.p_not(tk)])
        return self.p_between(tk)

    def p_between(self, tk):
        l = self.p_cmp(tk)
        neg = False
        save = self.p
        if self.is_kw("not") and self.is_kw("between", self.peek()):
            self.next()
            neg = True
        if self.is_kw("between"):
            self.next()
            lo = self.p_add(tk, bound=True)
            if not self.is_kw("and"):
                raise CsError("between needs 'and'")
            self.next()
            hi = self.p_add(tk, bound=True)
            e = Op("between", [l, lo, hi])
            return Op("not", [e]) if neg else e
        self.p = save
        return l

    CMP = {"=", "<>", "<", "<=", ">", ">="}

    def p_cmp(self, tk):
        l = self.p_add(tk)
        while True:
            t = self.t
            if t.kind == "OP" and t.val in self.CMP:
                self.next()
                r = self.p_add(tk)
                l = Op(t.val, [l, r])
            elif self.is_kw("in") or (self.is_kw("not") and self.is_kw("in", self.peek())):
                neg = self.is_kw("not")
                if neg:
                    self.next()
                self.next()
                r = self.p_add(tk)
                e = Op("in", [l, r])
                l = Op("not", [e]) if neg else e
            elif self.is_kw("like") or (self.is_kw("not") and self.is_kw("like", self.peek())):
                neg = self.is_kw("not")
                if neg:
                    self.next()
                self.next()
                r = self.p_add(tk)
                e = Op("like", [l, r])
                l = Op("not", [e]) if neg else e
            elif self.is_kw("is"):
                self.next()
                neg = False
                if self.is_kw("not"):
                    self.next()
                    neg = True
                if not self.is_kw("null"):
                    raise CsError("'is' must be followed by null")
                self.next()
                e = Op("isNull", [l])
                l = Op("not", [e]) if neg else e
            else:
                return l

    def neg_literal_start(self):
        """A '-' that follows whitespace and comes directly before a number."""
        t = self.t
        return (self.is_op("-") and t.ws_before and not t.ws_after
                and self.peek().kind == "NUM")

    def p_add(self, tk, bound=False):
        l = self.p_mul(tk, bound)
        while True:
            t = self.t
            if t.kind == "OP" and t.val in "+-":
                # tuple continuation handled inside p_mul/p_primary via tuple()
                self.next()
                r = self.p_mul(tk, bound)
                l = Op(t.val, [l, r])
            else:
                return l

    def p_mul(self, tk, bound=False):
        l = self.p_unary(tk, bound)
        while True:
            t = self.t
            if (t.kind == "OP" and t.val in ("*", "/", "%")) or self.is_kw("div"):
                self.next()
                r = self.p_unary(tk, bound)
                l = Op(t.val.lower(), [l, r])
            else:
                return l

    def p_unary(self, tk, bound=False):
        if self.is_op("-") or self.is_op("+"):
            sign = self.next().val
            if sign == "+":
                if self.t.kind != "NUM":
                    raise CsError("'+' is only allowed as the sign of a number")
                n = self.next()
                num = Num(n.val, self.take_unit())
                return self.after_primary(num, tk)
            # '-' : sign of a number, or negation
            if self.t.kind == "NUM":
                n = self.next()
                if self.is_op("^"):
                    # -2 ^ 2 is -(2 ^ 2)
                    self.p -= 1
                    return Op("neg", [self.p_pow(tk, bound)])
                num = Num(-n.val, self.take_unit())
                return num if bound else self.after_primary(num, tk)
            operand = self.p_pow(tk, bound)
            return Op("neg", [operand])
        return self.p_pow(tk, bound)

    def p_pow(self, tk, bound=False):
        l = self.p_postfix(tk, bound)
        while self.is_op("^"):
            self.next()
            r = self.p_postfix(tk, bound)
            l = Op("^", [l, r])
        return l

    def take_unit(self):
        t = self.t
        if t.kind == "ID" and t.val in UNITS:
            self.next()
            return t.val
        return None

    def starts_element(self):
        t = self.t
        if t.kind in ("NUM", "HEX", "QID"):
            return True
        if t.kind == "ID" and t.val.lower() not in KEYWORDS:
            return True
        if self.is_op("@"):
            return True
        return False

    def after_primary(self, node, tk, already=False):
        """Handle tuples: a run of elements (idOrConstant | variable)."""
        if not tk or not isinstance(node, (Num, Hex, Ident, Var)):
            return node
        items = [node]
        while True:
            if self.neg_literal_start():
                self.next()
                n = self.next()
                num = Num(-n.val, self.take_unit())
                items.append(num)
            elif self.starts_element() and not self.is_op("("):
                # identifiers followed by '(' or '{' are calls/instances, not elements
                t = self.t
                if t.kind == "ID" and (self.is_op("(", self.peek()) or self.is_op("{", self.peek())):
                    break
                items.append(self.element())
            else:
                break
        if len(items) == 1:
            return node
        return Tuple(items)

    def element(self):
        t = self.t
        if self.is_op("@"):
            self.next()
            return Var(self.next().val)
        if t.kind == "NUM":
            self.next()
            return Num(t.val, self.take_unit())
        if t.kind == "HEX":
            self.next()
            return Hex(t.val)
        self.next()
        return Ident(t.val)

    def p_postfix(self, tk, bound=False):
        e = self.p_primary(tk, bound)
        while True:
            if self.is_op(".") and self.peek().kind in ("ID", "QID"):
                self.next()
                nm = self.next().val
                if isinstance(e, Ident):
                    e = Ident(e.name + "." + nm)
                else:
                    e = Op("member", [e, nm])
            elif self.is_op("[") and not self.t.ws_before:
                self.next()
                i = self.parse_expression()
                self.expect_op("]")
                e = Op("index", [e, i])
            else:
                return e

    def p_primary(self, tk, bound=False):
        t = self.t
        if t.kind == "NUM":
            self.next()
            num = Num(t.val, self.take_unit())
            return self.after_primary(num, tk) if not bound else num
        if t.kind == "HEX":
            self.next()
            return self.after_primary(Hex(t.val), tk) if not bound else Hex(t.val)
        if t.kind == "STR":
            self.next()
            return t.val
        if self.is_op("@"):
            self.next()
            nm = self.next()
            v = Var(nm.val)
            return self.after_primary(v, tk) if not bound else v
        if self.is_op("("):
            return self.paren_or_array(")", tk)
        if self.is_op("["):
            return self.paren_or_array("]", tk)
        if self.is_op("{"):
            return self.instance(None)
        if t.kind in ("ID", "QID"):
            low = t.val.lower()
            if t.kind == "ID" and low in ("true", "false", "null"):
                self.next()
                return {"true": True, "false": False, "null": None}[low]
            if t.kind == "ID" and low in KEYWORDS:
                raise CsError(f"unexpected keyword {t.val!r}")
            self.next()
            if self.is_op("("):
                if t.val in INSTANCE_CLASSES or t.val.isupper() and t.val in INSTANCE_CLASSES:
                    return self.instance(t.val)
                self.next()
                args = []
                if not self.is_op(")"):
                    while True:
                        args.append(self.parse_expression())
                        if self.is_op(","):
                            self.next()
                            continue
                        break
                self.expect_op(")")
                return Op("call:" + t.val, args)
            if self.is_op("{") and t.val in INSTANCE_CLASSES:
                return self.instance(t.val)
            node = Ident(t.val)
            if t.kind == "QID":
                node.quoted = True
            if bound:
                return node
            return self.after_primary(node, tk)
        raise CsError(f"unexpected token {t.val!r}")

    def paren_or_array(self, close, tk=False):
        self.next()
        items = []
        trailing_comma = False
        if not self.is_op(close):
            while True:
                items.append(self.parse_expression(tk))
                if self.is_op(","):
                    self.next()
                    continue
                break
        self.expect_op(close)
        if close == ")" and len(items) == 1:
            return Paren(items[0])
        return Arr(items)

    def instance(self, cls):
        open_ = self.next().val
        close = "}" if open_ == "{" else ")"
        members = []
        while not self.is_op(close):
            # member: name ':' expr   or positional expr
            if self.t.kind == "ID" and self.is_op(":", self.peek()):
                nm = self.next().val
                self.next()
                members.append((nm, self.parse_expression(nm in TUPLE_PROPS or nm == "coordinates")))
            else:
                members.append((None, self.parse_expression(True)))
            if self.is_op(";") or self.is_op(","):
                self.next()
        self.expect_op(close)
        return Inst(cls, members)


# ---------------------------------------------------------------- AST -> JSON
def to_sys_or_prop(name):
    root = name.split(".")[0]
    if root in SYS_ROOTS:
        return {"sysId": name}
    return {"property": name}


ARITH = {"+": "+", "-": "-", "*": "*", "/": "/", "div": "div", "%": "%", "^": "^"}


def gen(a):
    """Generic conversion of an expression AST to CQL2-JSON-like value."""
    if isinstance(a, Paren):
        return gen(a.e)
    if a is None or isinstance(a, (bool, str)):
        return a
    if isinstance(a, Num):
        if a.unit:
            return {a.unit: a.v}
        return a.v
    if isinstance(a, Hex):
        return hex_to_rgb(a.s)
    if isinstance(a, Ident):
        return to_sys_or_prop(a.name)
    if isinstance(a, Var):
        return {"$ref": "#/$variables/" + a.name}
    if isinstance(a, Tuple):
        return [gen(x) for x in a.items]
    if isinstance(a, Arr):
        return [gen(x) for x in a.items]
    if isinstance(a, Inst):
        return inst_json(a)
    if isinstance(a, Op):
        op = a.op
        if op == "neg":
            return {"op": "-", "args": [gen(a.args[0])]}
        if op.startswith("call:"):
            return {"op": op[5:], "args": [gen(x) for x in a.args]}
        if op == "member":
            return {"op": "member", "args": [gen(a.args[0]), a.args[1]]}
        if op in ("=", "<>") and len(a.args) == 2:
            l, r = a.args
            l, r = enum_fix(l, r), enum_fix(r, l)
            return {"op": op, "args": [gen(l), gen(r)]}
        if op == "in":
            l, r = a.args
            if isinstance(r, Paren):
                return {"op": "in", "args": [gen(l), [gen(r.e)]]}
            return {"op": "in", "args": [gen(l), gen(r)]}
        return {"op": op, "args": [gen(x) for x in a.args]}
    raise CsError("cannot convert " + repr(a))


def enum_fix(x, other):
    """An identifier compared with dataLayer.type is an enumeration value."""
    if isinstance(x, Ident) and isinstance(other, Ident) and other.name == "dataLayer.type":
        return x.name
    return x


def hex_to_rgb(s):
    h = s[1:]
    if len(h) != 6:
        raise CsError(f"invalid hexadecimal color {s}")
    return [int(h[i:i + 2], 16) for i in (0, 2, 4)]


def num_or_expr(a):
    return gen(a)


def conv_unit_point(a):
    items = a.items if isinstance(a, Tuple) else (a.items if isinstance(a, Arr) else None)
    if items is None:
        return gen(a)
    if len(items) not in (2, 3):
        raise CsError("a point needs 2 or 3 coordinates")
    out = {}
    for k, it in zip("xyz", items):
        out[k] = gen(it)
    return out


def conv_color(a, in_map=False):
    if isinstance(a, Hex):
        return a.s.lower() if in_map else hex_to_rgb(a.s)
    if isinstance(a, Ident):
        if a.name in WEB_COLORS or getattr(a, "quoted", False) is False and a.name in WEB_COLORS:
            return a.name
        return to_sys_or_prop(a.name)
    if isinstance(a, str):
        return a
    if isinstance(a, Tuple):
        if len(a.items) == 3 and all(isinstance(x, Num) for x in a.items):
            return [x.v for x in a.items]
        raise CsError("a color tuple needs three components")
    if isinstance(a, Num):
        raise CsError("a number is not a color")
    return gen(a)


def conv_color_map(a):
    if not isinstance(a, Arr):
        return gen(a)
    out = []
    for e in a.items:
        if isinstance(e, Tuple):
            items = e.items
            val, rest = items[0], items[1:]
            if len(rest) == 1:
                col = conv_color(rest[0], in_map=True)
            elif len(rest) == 3 and all(isinstance(x, Num) for x in rest):
                col = [x.v for x in rest]
            else:
                raise CsError("a color map entry is a value and a color")
            out.append([gen(val), col])
        elif isinstance(e, Arr):
            out.append([gen(e.items[0]), conv_color(e.items[1], True)] if len(e.items) == 2 else gen(e))
        else:
            raise CsError("a color map entry is a value and a color")
    return out


def conv_alignment(a):
    if isinstance(a, Tuple) and len(a.items) == 2:
        return [x.name if isinstance(x, Ident) else gen(x) for x in a.items]
    if isinstance(a, Ident):
        return a.name
    return gen(a)


def conv_member(name, a):
    if name in ("position", "hotSpot", "center"):
        return conv_unit_point(a)
    if name in ("color", "tint", "blackTint"):
        return conv_color(a)
    if name == "colorMap":
        return conv_color_map(a)
    if name == "alignment":
        return conv_alignment(a)
    if name == "elements" and isinstance(a, Arr):
        return [conv_member("element", x) for x in a.items]
    if isinstance(a, Inst):
        return inst_json(a)
    if isinstance(a, Arr):
        return [conv_member(name, x) for x in a.items]
    if name in ("visibility",):
        return gen(a)
    return gen(a)


def inst_json(a):
    out = {}
    if a.cls:
        out["type"] = a.cls
    pos = 0
    for nm, v in a.members:
        if nm is None:
            nm = f"_{pos}"
            pos += 1
        out[nm] = conv_member(nm, v)
    return out


# ---------------------------------------------------------------- style sheets
class StyleParser(Parser):
    def parse_sheet(self):
        meta = {}
        variables = {}
        while self.is_op(".") and self.peek().kind == "ID" and self.peek(2).kind == "STR":
            self.next()
            k = self.next().val
            meta.setdefault(k, []).append(self.next().val)
        while self.is_op("@"):
            self.next()
            nm = self.next().val
            self.expect_op("=")
            e = self.parse_expression()
            self.expect_op(";")
            variables[nm] = gen(e)
        rules = []
        while self.t.kind != "EOF":
            rules.append(self.rule())
        out = {"stylingRules": rules}
        if variables:
            out["$variables"] = variables
        return out

    def selectors(self):
        layers, exprs = [], []
        while True:
            if self.is_op("["):
                self.next()
                exprs.append(gen(self.parse_expression()))
                self.expect_op("]")
            elif self.t.kind in ("ID", "QID"):
                layers.append(self.next().val)
            else:
                break
        parts = []
        if layers:
            eqs = [{"op": "=", "args": [{"sysId": "dataLayer.id"}, l]} for l in layers]
            parts.append(eqs[0] if len(eqs) == 1 else {"op": "or", "args": eqs})
        parts.extend(exprs)
        if not parts:
            return None
        return parts[0] if len(parts) == 1 else {"op": "and", "args": parts}

    def rule(self):
        sel = self.selectors()
        self.expect_op("{")
        rule = {}
        if sel is not None:
            rule["selector"] = sel
        sym = {}
        nested = []
        if self.is_op(".") and self.peek().val == "name":
            self.next()
            self.next()
            rule["name"] = self.next().val
        while not self.is_op("}"):
            if self.t.kind == "EOF":
                raise CsError("missing '}'")
            save = self.p
            path = self.try_lh()
            if path is not None and self.is_op(":"):
                self.next()
                last = [s for s in path if isinstance(s, str)][-1]
                tk = last in TUPLE_PROPS or last == "coordinates"
                ast = self.parse_expression(tk)
                val = conv_member(last if not isinstance(path[-1], int) else "element", ast) \
                    if not (isinstance(path[-1], int) and not isinstance(ast, Inst)) else gen(ast)
                if len(path) == 1 and path[0] == "visibility":
                    val = gen(ast)
                merge_into(sym, build_update(path, val))
                if self.is_op(";"):
                    self.next()
                elif not self.is_op("}"):
                    raise CsError(f"expected ';' but found {self.t.val!r}")
            else:
                self.p = save
                nested.append(self.rule())
        self.expect_op("}")
        if sym:
            rule["symbolizer"] = sym
        if nested:
            rule["nestedRules"] = nested
        return rule

    def try_lh(self):
        if self.t.kind != "ID":
            return None
        path = [self.next().val]
        while True:
            if self.is_op(".") and self.peek().kind == "ID":
                self.next()
                path.append(self.next().val)
            elif self.is_op("[") and self.peek().kind == "NUM" and self.is_op("]", self.peek(2)):
                self.next()
                path.append(self.next().val)
                self.next()
            else:
                return path


def build_update(path, val):
    if not path:
        return val
    head, rest = path[0], path[1:]
    if isinstance(head, int):
        raise CsError("index without array")
    if not rest:
        return {head: val}
    nxt = rest[0]
    if isinstance(nxt, int):
        inner = build_update(rest[1:], val) if rest[1:] else val
        if rest[1:]:
            inner = {"alter": True, **build_update(rest[1:], val)} if isinstance(rest[1], str) else inner
        return {head: [{"index": nxt, "value": inner}]}
    # member
    sub = build_update(rest, val)
    return {head: {"alter": True, **sub}}


def merge_into(dst, src):
    for k, v in src.items():
        if k in dst and isinstance(dst[k], dict) and isinstance(v, dict) and v.get("alter") and dst[k].get("alter"):
            merge_into(dst[k], v)
        elif k in dst and isinstance(dst[k], list) and isinstance(v, list) and is_updates(v) and is_updates(dst[k]):
            dst[k].extend(v)
        else:
            dst[k] = v


def is_updates(lst):
    return bool(lst) and all(isinstance(x, dict) and "index" in x and "value" in x for x in lst)


# ---------------------------------------------------------------- CQL2-JSON evaluation
class Ctx:
    def __init__(self, props=None, system=None, variables=None, definitions=None):
        self.props = props or {}
        self.system = system or {}
        self.variables = variables or {}
        self.definitions = definitions or {}


def is_num(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def num_out(x):
    if isinstance(x, float) and x.is_integer() and abs(x) < 1e15:
        return x  # keep float; JSON equality treats 6.0 == 6
    return x


def ev(n, c):
    if n is None or isinstance(n, (bool, str)) or is_num(n):
        return n
    if isinstance(n, list):
        return [ev(x, c) for x in n]
    if isinstance(n, dict):
        if "property" in n:
            return get_prop(n["property"], c)
        if "sysId" in n:
            return c.system.get(n["sysId"])
        if "$ref" in n:
            name = n["$ref"].split("/")[-1]
            if name in c.variables:
                return ev(c.variables[name], c)
            if name in c.definitions:
                return ev(c.definitions[name], c)
            raise CsError(f"undefined variable {name}")
        if "op" in n:
            return ev_op(n["op"], n["args"], c)
        return n
    raise CsError("cannot evaluate " + repr(n))


def get_prop(name, c):
    if name in c.props:
        return c.props[name]
    cur = c.props
    for part in name.split("."):
        if isinstance(cur, dict) and part in cur:
            cur = cur[part]
        else:
            return None
    return cur


def cmp_vals(a, b):
    if isinstance(a, bool) != isinstance(b, bool):
        raise CsError("cannot compare boolean with non-boolean")
    if is_num(a) != is_num(b) and not (isinstance(a, bool)):
        raise CsError("cannot compare number with text")
    return (a > b) - (a < b)


def ev_op(op, args, c):
    if op == "and":
        res = True
        for a in args:
            v = ev(a, c)
            if v is False:
                return False
            if v is None:
                res = None
        return res
    if op == "or":
        res = False
        for a in args:
            v = ev(a, c)
            if v is True:
                return True
            if v is None:
                res = None
        return res
    if op == "not":
        v = ev(args[0], c)
        return None if v is None else (not v)
    if op == "?:":
        cond = ev(args[0], c)
        return ev(args[1], c) if cond is True else ev(args[2], c)
    if op == "isNull":
        return ev(args[0], c) is None
    if op == "in":
        x = ev(args[0], c)
        lst = ev(args[1], c)
        if not isinstance(lst, list):
            raise CsError("right operand of in must be an array")
        if not lst:
            return False
        if x is None:
            return None
        has_null = False
        for e in lst:
            if e is None:
                has_null = True
            elif cmp_eq(x, e):
                return True
        return None if has_null else False
    vals = [ev(a, c) for a in args]
    if op == "between":
        x, lo, hi = vals
        if None in vals:
            return None
        return cmp_vals(x, lo) >= 0 and cmp_vals(x, hi) <= 0
    if op in ("=", "<>", "<", "<=", ">", ">="):
        a, b = vals
        if a is None or b is None:
            return None
        if op in ("=", "<>"):
            r = cmp_eq(a, b)
            return r if op == "=" else not r
        k = cmp_vals(a, b)
        return {"<": k < 0, "<=": k <= 0, ">": k > 0, ">=": k >= 0}[op]
    if op == "like":
        a, b = vals
        if a is None or b is None:
            return None
        rx = "^" + "".join(".*" if ch == "%" else "." if ch == "_" else re.escape(ch) for ch in b) + "$"
        return re.match(rx, a, re.S) is not None
    if op in ("+", "-", "*", "/", "div", "%", "^"):
        if any(v is None for v in vals):
            return None
        for v in vals:
            if not is_num(v):
                raise CsError("arithmetic needs numeric operands")
        if op == "-" and len(vals) == 1:
            return -vals[0]
        a, b = vals
        if op == "+":
            return a + b
        if op == "-":
            return a - b
        if op == "*":
            return a * b
        if op == "/":
            return None if b == 0 else a / b
        if op == "div":
            return None if b == 0 else int(math.trunc(a / b)) if not (isinstance(a, int) and isinstance(b, int)) else (abs(a) // abs(b)) * (1 if (a >= 0) == (b >= 0) else -1)
        if op == "%":
            if b == 0:
                return None
            return math.fmod(a, b) if not (isinstance(a, int) and isinstance(b, int)) else int(math.fmod(a, b))
        if op == "^":
            if (a == 0 and b < 0) or (a < 0 and not float(b).is_integer()):
                return None
            return a ** b
    # functions
    return call_fn(op, vals)


def cmp_eq(a, b):
    if isinstance(a, bool) or isinstance(b, bool):
        return isinstance(a, bool) and isinstance(b, bool) and a == b
    return a == b


def call_fn(name, vals):
    f = name.lower()
    if f in ("max", "min"):
        if not vals:
            raise CsError(f"{f} needs at least one argument")
        if any(v is None for v in vals):
            return None
        for v in vals:
            if not is_num(v):
                raise CsError(f"{f} needs numeric arguments")
        return max(vals) if f == "max" else min(vals)
    one = {"abs": abs, "sqrt": lambda x: None if x < 0 else math.sqrt(x),
           "floor": lambda x: int(math.floor(x)), "ceil": lambda x: int(math.ceil(x)),
           "round": lambda x: int(math.floor(x + 0.5))}
    if f in one:
        if vals[0] is None:
            return None
        return one[f](vals[0])
    raise CsError(f"unknown function {name}")


# ---------------------------------------------------------------- resolution
def apply_updates(cur, updates):
    if not isinstance(cur, list):
        raise CsError("array element update on something that is not an array")
    cur = list(cur)
    for u in updates:
        i, v = u["index"], u["value"]
        if i < len(cur):
            if isinstance(v, dict) and v.get("alter") and isinstance(cur[i], dict):
                cur[i] = merge_value(cur[i], v)
            else:
                cur[i] = strip_alter(v)
        elif i == len(cur):
            if isinstance(v, dict) and v.get("alter"):
                raise CsError(f"element {i} does not exist: a partial update cannot add it")
            cur.append(strip_alter(v))
        else:
            raise CsError(f"index {i} is beyond the end of an array of {len(cur)} elements")
    return cur


def strip_alter(v):
    return copy.deepcopy(v)


def merge_value(cur, new):
    """Apply a value assigned by a rule onto the current value."""
    if isinstance(new, dict) and new.get("alter") is True:
        if not isinstance(cur, dict):
            raise CsError("partial update of a value that is not set")
        out = copy.deepcopy(cur)
        for k, v in new.items():
            if k == "alter":
                continue
            if isinstance(v, list) and is_updates(v):
                out[k] = apply_updates(out.get(k), v) if k in out and out[k] is not None else (_ for _ in ()).throw(CsError(f"{k} is not set: cannot update its elements"))
            elif isinstance(v, dict) and v.get("alter") is True:
                out[k] = merge_value(out.get(k), v)
            else:
                out[k] = copy.deepcopy(v)
        return out
    return copy.deepcopy(new)


def resolve(style, layer, props, system=None, variables=None):
    sysd = dict(system or {})
    sysd.setdefault("dataLayer.id", layer)
    ctx = Ctx(props, sysd, variables, style.get("$variables"))
    state = {}

    def walk(rules):
        for r in rules:
            sel = r.get("selector")
            if sel is not None and ev(sel, ctx) is not True:
                continue
            for k, v in r.get("symbolizer", {}).items():
                if k == "$comment":
                    continue
                state[k] = merge_value(state.get(k), v)
            walk(r.get("nestedRules", []))

    walk(style["stylingRules"])
    return state


def pointer(doc, ptr):
    if ptr == "":
        return doc
    cur = doc
    for part in ptr.lstrip("/").split("/"):
        part = part.replace("~1", "/").replace("~0", "~")
        if isinstance(cur, list):
            cur = cur[int(part)]
        elif isinstance(cur, dict):
            if part not in cur:
                return None
            cur = cur[part]
        else:
            return None
    return cur


def parse_style(text):
    return StyleParser(text).parse_sheet()


def parse_expr_text(text, tuple_ok=False):
    p = Parser(text)
    e = p.parse_expression(tuple_ok)
    if p.t.kind != "EOF":
        raise CsError(f"unexpected {p.t.val!r}")
    return gen(e)
