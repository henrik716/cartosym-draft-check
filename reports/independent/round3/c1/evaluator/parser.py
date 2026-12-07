"""Pratt parser for CartoSym-CSS expressions and style sheets (clause 16, CartoSymCSSParser.g4).

Expressions are parsed into a small internal AST (tuples), which convert.py turns into CartoSym-JSON.
Operator priority follows the table of clause 16 "Operator priority".
"""
from lexer import tokenize, SyntaxErr, UNITS

# binding powers (higher binds tighter); clause 16 table, priority 1 (highest) .. 11 (lowest)
BP_COND = 1      # ? :   (priority 11, groups to the right)
BP_OR = 2        # or    (10)
BP_AND = 3       # and   (9)
BP_NOT = 4       # not   (8, prefix)
BP_BETWEEN = 5   # between, not between (7)
BP_CMP = 6       # = <> < <= > >= in not in like not like is is not (6)
BP_ADD = 7       # + -   (5)
BP_MUL = 8       # * / div %  (4)
BP_NEG = 9       # negation - (3, prefix)
BP_POW = 10      # ^     (2)
BP_POST = 11     # . [ ] (1)

CMP_OPS = {"=", "<>", "<", "<=", ">", ">="}
LITERAL_WORDS = {"null", "true", "false"}
INSTANCE_CLASSES = {"Dot", "Image", "Text", "Color", "UnitPoint", "TextAlignment", "Marker", "Label",
                    "Fill", "Stroke", "Font", "POINT", "Point", "POLYGON", "INTERVAL", "DateTime",
                    "ValueColor", "ValueOpacity", "Quaternion", "Vector3D", "FloatVector3D"}


class Parser:
    def __init__(self, text):
        self.toks = tokenize(text)
        self.i = 0

    # -- token helpers
    def peek(self, k=0):
        return self.toks[min(self.i + k, len(self.toks) - 1)]

    def next(self):
        t = self.toks[self.i]
        self.i += 1
        return t

    def at_p(self, v, k=0):
        t = self.peek(k)
        return t.kind == "P" and t.value == v

    def at_kw(self, v, k=0):
        t = self.peek(k)
        return t.kind == "KW" and t.value == v

    def expect_p(self, v):
        t = self.next()
        if not (t.kind == "P" and t.value == v):
            raise SyntaxErr(f"expected {v!r}, found {t.kind} {t.value!r} at {t.start}")
        return t

    # -- expressions
    def expression(self, rbp=0):
        left = self.nud()
        while True:
            lbp = self.lbp()
            if lbp <= rbp:
                break
            left = self.led(left, lbp)
        return left

    def lbp(self):
        t = self.peek()
        if t.kind == "P":
            v = t.value
            if v in (".", "["):
                return BP_POST
            if v == "^":
                return BP_POW
            if v in ("*", "/", "%"):
                return BP_MUL
            if v in ("+", "-"):
                return BP_ADD
            if v in CMP_OPS:
                return BP_CMP
            if v == "?":
                return BP_COND
            return 0
        if t.kind == "KW":
            v = t.value
            if v == "div":
                return BP_MUL
            if v in ("in", "like", "is"):
                return BP_CMP
            if v == "not":
                n = self.peek(1)
                if n.kind == "KW" and n.value in ("in", "like"):
                    return BP_CMP
                if n.kind == "KW" and n.value == "between":
                    return BP_BETWEEN
                return 0
            if v == "between":
                return BP_BETWEEN
            if v == "and":
                return BP_AND
            if v == "or":
                return BP_OR
        return 0

    def number_after(self, num_tok, sign, signed):
        v, isint = num_tok.value
        if sign == "-":
            v = -v
        unit = None
        t = self.peek()
        if t.kind == "ID" and t.value in UNITS:
            unit = t.value
            self.next()
        return ("num", v, isint, unit, signed)

    def is_tuple_element_start(self):
        t = self.peek()
        if t.kind in ("NUM", "NEG", "HEX"):
            return True
        if t.kind == "AT":
            return True
        if t.kind == "ID" and t.value.lower() not in LITERAL_WORDS:
            # an identifier, but not a call, a member access or an instance
            n = self.peek(1)
            if n.kind == "P" and n.value in ("(", "{", "."):
                return False
            return True
        return False

    def tuple_element(self):
        t = self.next()
        if t.kind == "NUM":
            return self.number_after(t, None, False)
        if t.kind == "NEG":
            v, isint = t.value
            unit = None
            if self.peek().kind == "ID" and self.peek().value in UNITS:
                unit = self.next().value
            return ("num", v, isint, unit, True)
        if t.kind == "HEX":
            return ("hex", t.value)
        if t.kind == "AT":
            n = self.next()
            if n.kind not in ("ID",):
                raise SyntaxErr("expected identifier after @")
            return ("var", n.value)
        if t.kind == "ID":
            return ("id", t.value, False)
        raise SyntaxErr(f"bad tuple element {t}")

    def maybe_tuple(self, first):
        elems = [first]
        while self.is_tuple_element_start():
            elems.append(self.tuple_element())
        if len(elems) == 1:
            return first
        return ("tuple", elems)

    def nud(self):
        t = self.next()
        k = t.kind
        if k == "NUM":
            return self.maybe_tuple(self.number_after(t, None, False))
        if k == "NEG":
            self.i -= 1
            return self.maybe_tuple(self.tuple_element())
        if k == "P" and t.value in ("-", "+"):
            n = self.peek()
            if n.kind == "NUM":
                # a sign before a number is the sign of that number, with or without whitespace (clause 16)
                self.next()
                return self.maybe_tuple(self.number_after(n, t.value, t.value == "-"))
            if t.value == "+":
                raise SyntaxErr("'+' is only allowed as the sign of a number")
            operand = self.expression(BP_NEG)
            return ("neg", operand)
        if k == "STR":
            return ("str", t.value)
        if k == "HEX":
            return self.maybe_tuple(("hex", t.value))
        if k == "AT":
            n = self.next()
            if n.kind != "ID":
                raise SyntaxErr("expected identifier after @")
            return self.maybe_tuple(("var", n.value))
        if k == "QID":
            return ("id", t.value, True)
        if k == "ID":
            name = t.value
            if self.at_p("("):
                if name in INSTANCE_CLASSES:
                    self.next()
                    members = self.instance_body(")")
                    return ("instance", name, members)
                self.next()
                args = []
                if not self.at_p(")"):
                    args.append(self.expression(0))
                    while self.at_p(","):
                        self.next()
                        args.append(self.expression(0))
                self.expect_p(")")
                return ("call", name, args)
            if self.at_p("{"):
                self.next()
                members = self.instance_body("}")
                return ("instance", name, members)
            low = name.lower()
            if low == "null":
                return ("null",)
            if low in ("true", "false"):
                return ("bool", low == "true")
            return self.maybe_tuple(("id", name, False))
        if k == "P" and t.value == "(":
            if self.at_p(")"):
                self.next()
                return ("array", [])
            first = self.expression(0)
            if self.at_p(","):
                elems = [first]
                while self.at_p(","):
                    self.next()
                    elems.append(self.expression(0))
                self.expect_p(")")
                return ("array", elems)
            self.expect_p(")")
            return ("group", first)
        if k == "P" and t.value == "[":
            elems = []
            if not self.at_p("]"):
                elems.append(self.expression(0))
                while self.at_p(","):
                    self.next()
                    elems.append(self.expression(0))
            self.expect_p("]")
            return ("array", elems)
        if k == "P" and t.value == "{":
            members = self.instance_body("}")
            return ("instance", None, members)
        if k == "KW" and t.value == "not":
            return ("not", self.expression(BP_NOT))
        raise SyntaxErr(f"unexpected token {t.kind} {t.value!r} at {t.start}")

    def led(self, left, lbp):
        t = self.next()
        if t.kind == "P":
            v = t.value
            if v == ".":
                n = self.next()
                if n.kind not in ("ID",):
                    raise SyntaxErr("expected member name after '.'")
                return ("member", left, n.value)
            if v == "[":
                idx = self.expression(0)
                self.expect_p("]")
                return ("index", left, idx)
            if v == "^":
                right = self.expression(BP_POW)  # left to right
                if left[0] == "num" and left[4] and left[1] < 0:
                    # clause 16: when the base of ^ is a number with a - sign, the sign applies to the result
                    base = ("num", -left[1], left[2], left[3], False)
                    return ("neg", ("bin", "^", base, right))
                return ("bin", "^", left, right)
            if v in ("*", "/", "%"):
                return ("bin", v, left, self.expression(BP_MUL))
            if v in ("+", "-"):
                return ("bin", v, left, self.expression(BP_ADD))
            if v in CMP_OPS:
                return ("bin", v, left, self.expression(BP_CMP))
            if v == "?":
                then = self.expression(0)
                self.expect_p(":")
                els = self.expression(BP_COND - 1)
                return ("cond", left, then, els)
        if t.kind == "KW":
            v = t.value
            if v == "div":
                return ("bin", "div", left, self.expression(BP_MUL))
            if v == "and":
                return ("bin", "and", left, self.expression(BP_AND))
            if v == "or":
                return ("bin", "or", left, self.expression(BP_OR))
            if v == "in":
                return ("in", left, self.in_list(), False)
            if v == "like":
                return ("bin", "like", left, self.expression(BP_CMP))
            if v == "is":
                neg = False
                if self.at_kw("not"):
                    self.next()
                    neg = True
                n = self.next()
                if not (n.kind == "ID" and n.value.lower() == "null"):
                    raise SyntaxErr("'is' / 'is not' only used with the null literal")
                return ("isnull", left, neg)
            if v == "between":
                return self.between(left, False)
            if v == "not":
                n = self.next()
                if n.value == "in":
                    return ("in", left, self.in_list(), True)
                if n.value == "like":
                    return ("not", ("bin", "like", left, self.expression(BP_CMP)))
                if n.value == "between":
                    return self.between(left, True)
        raise SyntaxErr(f"unexpected operator {t.kind} {t.value!r}")

    def between(self, left, negated):
        lo = self.expression(BP_CMP)
        if not self.at_kw("and"):
            raise SyntaxErr("expected 'and' in between")
        self.next()
        hi = self.expression(BP_CMP)
        node = ("between", left, lo, hi)
        return ("not", node) if negated else node

    def in_list(self):
        # clause 16: on the right of in, an expression in parentheses is a list (of one element without comma)
        if self.at_p("("):
            self.next()
            elems = []
            if not self.at_p(")"):
                elems.append(self.expression(0))
                while self.at_p(","):
                    self.next()
                    elems.append(self.expression(0))
            self.expect_p(")")
            return ("array", elems)
        return self.expression(BP_CMP)

    # -- instances / assignments
    def try_lhvalue(self):
        """lhValue: identifier ('.' identifier | '[' expConstant ']')* followed by ':'; returns path or None."""
        save = self.i
        t = self.peek()
        if t.kind != "ID":
            return None
        self.next()
        path = [t.value]
        while True:
            if self.at_p(".") and self.peek(1).kind == "ID":
                self.next()
                path.append(self.next().value)
                continue
            if self.at_p("[") and self.peek(1).kind == "NUM" and self.at_p("]", 2):
                self.next()
                v, isint = self.next().value
                self.next()
                if not isint:
                    raise SyntaxErr("array index must be an integer")
                path.append(("idx", v))
                continue
            break
        if self.at_p(":"):
            self.next()
            return path
        self.i = save
        return None

    def instance_body(self, close):
        members = []
        while not self.at_p(close):
            path = self.try_lhvalue()
            val = self.expression(0)
            members.append((path, val))
            if self.at_p(";") or self.at_p(","):
                self.next()
                continue
            if not self.at_p(close):
                t = self.peek()
                raise SyntaxErr(f"expected ';', ',' or {close!r}, found {t.kind} {t.value!r} at {t.start}")
        self.expect_p(close)
        return members

    # -- style sheets
    def stylesheet(self):
        metadata = []
        variables = []
        while self.at_p(".") and self.peek(1).kind == "ID" and self.peek(2).kind == "STR":
            self.next()
            name = self.next().value
            metadata.append((name, self.next().value))
        while self.peek().kind == "AT":
            self.next()
            name = self.next().value
            self.expect_p("=")
            variables.append((name, self.expression(0)))
            self.expect_p(";")
        rules = []
        while self.peek().kind != "EOF":
            rules.append(self.styling_rule())
        return {"metadata": metadata, "variables": variables, "rules": rules}

    def styling_rule(self):
        layers = []
        exprs = []
        while not self.at_p("{"):
            t = self.peek()
            if t.kind == "ID":
                self.next()
                layers.append(t.value)
            elif t.kind == "P" and t.value == "[":
                self.next()
                exprs.append(self.expression(0))
                self.expect_p("]")
            else:
                raise SyntaxErr(f"unexpected token in selector: {t.kind} {t.value!r} at {t.start}")
        self.expect_p("{")
        name = None
        assignments = []
        nested = []
        if self.at_p(".") and self.peek(1).kind == "ID" and self.peek(1).value == "name":
            self.next(); self.next()
            t = self.next()
            if t.kind != "STR":
                raise SyntaxErr("expected text after .name")
            name = t.value
        while not self.at_p("}"):
            path = self.try_lhvalue()
            if path is not None:
                if nested:
                    # grammar: (propertyAssignmentList SEMI)? stylingRuleList? -- assignments come first
                    raise SyntaxErr("property assignment after a nested rule")
                val = self.expression(0)
                self.expect_p(";")
                assignments.append((path, val))
            else:
                nested.append(self.styling_rule())
        self.expect_p("}")
        return {"layers": layers, "exprs": exprs, "name": name, "assignments": assignments, "nested": nested}


def parse_expression(text):
    p = Parser(text)
    e = p.expression(0)
    if p.peek().kind != "EOF":
        t = p.peek()
        raise SyntaxErr(f"unexpected {t.kind} {t.value!r} at {t.start} after the expression")
    return e


def parse_stylesheet(text):
    return Parser(text).stylesheet()
