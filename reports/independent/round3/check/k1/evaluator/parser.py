"""Parser for CartoSym-CSS style sheets and expressions (spec/1-core/schemas/CartoSymCSSParser.g4, clause 16).

The parser is typed: where a property expects a class that can be encoded as a tuple (clause 16,
"Tuples and related implications"), a '-' that follows whitespace and directly precedes a number
(token NEG) starts a new tuple element. Anywhere else it is a subtraction.
"""
from lexer import tokenize, Tok

TUPLE_TYPES = {"unitPoint", "color", "valueColor", "valueOpacity", "textAlignment", "dashPattern", "point"}

# Member types of the classes used here (from the JSON Schema and clauses 7-9).
CLASSES = {
    "Symbolizer": {"visibility": "bool", "opacity": "number", "zOrder": "number", "fill": ("class", "Fill"),
                   "stroke": ("class", "Stroke"), "marker": ("class", "Marker"), "label": ("class", "Label"),
                   "font": ("class", "Font"), "colorChannels": "color", "alphaChannel": "number",
                   "singleChannel": "any", "colorMap": ("array", "valueColor"),
                   "opacityMap": ("array", "valueOpacity"), "hillShading": ("class", "HillShading")},
    "Marker": {"elements": ("array", "graphic"), "position": "unitPoint", "opacity": "number",
               "font": ("class", "Font")},
    "Label": {"elements": ("array", "graphic"), "position": "unitPoint", "opacity": "number",
              "font": ("class", "Font"), "placement": "any"},
    "Dot": {"size": "unitValue", "color": "color", "position": "unitPoint", "opacity": "number",
            "stroke": ("class", "Stroke")},
    "Text": {"text": "string", "position": "unitPoint", "alignment": "textAlignment", "font": ("class", "Font"),
             "opacity": "number"},
    "Image": {"image": "any", "hotSpot": "unitPoint", "size": "unitValue", "tint": "color", "blackTint": "color",
              "alphaThreshold": "number", "position": "unitPoint", "opacity": "number"},
    "Font": {"face": "string", "size": "unitValue", "bold": "bool", "italic": "bool", "opacity": "number",
             "color": "color", "outline": "any"},
    "Stroke": {"color": "color", "opacity": "number", "width": "unitValue", "cap": "enum",
               "casing": ("class", "StrokeStyling"), "center": ("class", "StrokeStyling"),
               "dashPattern": "dashPattern", "dashOffset": "unitValue", "pattern": "graphic"},
    "StrokeStyling": {"color": "color", "opacity": "number", "width": "unitValue", "cap": "enum"},
    "Fill": {"color": "color", "opacity": "number", "pattern": "graphic", "hatch": "any", "randomDots": "any",
             "stipple": "any"},
    "HillShading": {"factor": "number", "sun": "any", "colorMap": ("array", "valueColor"),
                    "opacityMap": ("array", "valueOpacity")},
    "Color": {"r": "number", "g": "number", "b": "number"},
    "UnitPoint": {"x": "unitValue", "y": "unitValue", "z": "unitValue"},
    "TextAlignment": {"horizontal": "enum", "vertical": "enum"},
}
POSITIONAL = {"Color": ["r", "g", "b"], "UnitPoint": ["x", "y", "z"], "TextAlignment": ["horizontal", "vertical"],
              "Stroke": ["color"], "Fill": ["color"]}
GRAPHIC_CLASSES = {"Dot", "Text", "Image"}
INSTANCE_CLASSES = set(CLASSES) | {"POINT", "POLYGON", "LINESTRING", "INTERVAL", "DATE", "TIMESTAMP"}


def member_type(cls, name):
    if cls == "graphic":
        for c in ("Dot", "Text", "Image"):
            if name in CLASSES[c]:
                return CLASSES[c][name]
        return "any"
    return CLASSES.get(cls, {}).get(name, "any")


def class_of(ty):
    if isinstance(ty, tuple) and ty[0] == "class":
        return ty[1]
    if ty == "graphic":
        return "graphic"
    if ty == "color":
        return "Color"
    if ty == "unitPoint":
        return "UnitPoint"
    if ty == "textAlignment":
        return "TextAlignment"
    return None


class ParseError(Exception):
    pass


class Parser:
    def __init__(self, text):
        self.toks = tokenize(text)
        self.i = 0

    # -- token helpers
    def peek(self, k=0):
        return self.toks[min(self.i + k, len(self.toks) - 1)]

    def at(self, *types):
        return self.peek().type in types

    def next(self):
        t = self.toks[self.i]
        self.i += 1
        return t

    def expect(self, type_):
        t = self.next()
        if t.type != type_:
            raise ParseError(f"expected {type_}, found {t.type} {t.text!r} at {t.pos}")
        return t

    # -- style sheet
    def parse_stylesheet(self):
        metadata = []
        variables = []
        while self.at("DOT") and self.peek(1).type == "IDENT" and self.peek(2).type == "STR":
            self.next()
            name = self.next().value
            metadata.append((name, self.next().value))
        while self.at("AT_SIGN"):
            self.next()
            name = self.next().text
            self.expect("EQ")
            e = self.parse_expr("any")
            self.expect("SEMI")
            variables.append((name, e))
        rules = []
        while not self.at("EOF"):
            rules.append(self.parse_rule())
        return {"metadata": metadata, "variables": variables, "rules": rules}

    def parse_rule(self):
        layers, exprs = [], []
        while not self.at("LCBR"):
            if self.at("IDENT", "UNIT"):
                layers.append(self.next().value)
            elif self.at("LSBR"):
                self.next()
                exprs.append(self.parse_expr("bool"))
                self.expect("RSBR")
            else:
                t = self.peek()
                raise ParseError(f"unexpected {t.type} {t.text!r} at {t.pos} in selector")
        self.expect("LCBR")
        rule = {"layers": layers, "selectors": exprs, "name": None, "assignments": [], "nested": []}
        if self.at("DOT") and self.peek(1).type == "IDENT" and self.peek(1).value == "name":
            self.next(); self.next()
            rule["name"] = self.expect("STR").value
        while not self.at("RCBR"):
            if self.at("EOF"):
                raise ParseError("unterminated styling rule")
            path = self.try_lhvalue()
            if path is not None:
                ty = self.path_type(path)
                value = self.parse_expr(ty)
                rule["assignments"].append((path, value, ty))
                if self.at("SEMI"):
                    self.next()
                elif not self.at("RCBR"):
                    t = self.peek()
                    raise ParseError(f"expected ';' after property assignment, found {t.text!r} at {t.pos}")
            elif self.at("SEMI"):
                self.next()
            else:
                rule["nested"].append(self.parse_rule())
        self.expect("RCBR")
        return rule

    def try_lhvalue(self):
        save = self.i
        if not self.at("IDENT", "UNIT"):
            return None
        path = [self.next().value]
        while True:
            if self.at("DOT") and self.peek(1).type in ("IDENT", "UNIT"):
                self.next()
                path.append(("m", self.next().value))
            elif self.at("LSBR") and self.peek(1).type == "NUM" and self.peek(2).type == "RSBR":
                self.next()
                path.append(("i", self.next().value))
                self.next()
            else:
                break
        if self.at("COLON"):
            self.next()
            return path
        self.i = save
        return None

    @staticmethod
    def path_type(path):
        ty = CLASSES["Symbolizer"].get(path[0], "any")
        for kind, v in path[1:]:
            if kind == "m":
                ty = member_type(class_of(ty) or "", v)
            else:
                ty = ty[1] if isinstance(ty, tuple) and ty[0] == "array" else "any"
        return ty

    # -- expressions
    def parse_expr(self, ty="any"):
        return self.p_cond(ty)

    def p_cond(self, ty):
        c = self.p_or(ty)
        if self.at("QUESTION"):
            self.next()
            t = self.p_cond(ty)
            self.expect("COLON")
            e = self.p_cond(ty)
            return ("cond", c, t, e)
        return c

    def p_or(self, ty):
        a = self.p_and(ty)
        while self.at("OR"):
            self.next()
            a = ("bin", "or", a, self.p_and(ty))
        return a

    def p_and(self, ty):
        a = self.p_not(ty)
        while self.at("AND"):
            self.next()
            a = ("bin", "and", a, self.p_not(ty))
        return a

    def p_not(self, ty):
        if self.at("NOT"):
            self.next()
            return ("un", "not", self.p_not(ty))
        return self.p_between(ty)

    def p_between(self, ty):
        a = self.p_cmp(ty)
        neg = False
        if self.at("NOT") and self.peek(1).type == "BETWEEN":
            self.next()
            neg = True
        if self.at("BETWEEN"):
            self.next()
            lo = self.p_add(ty)
            self.expect("AND")
            hi = self.p_add(ty)
            node = ("between", a, lo, hi)
            return ("un", "not", node) if neg else node
        if neg:
            raise ParseError("'not' must be followed by 'between' here")
        return a

    def p_cmp(self, ty):
        a = self.p_add(ty)
        while True:
            t = self.peek()
            if t.type in ("EQ", "NEQ", "LT", "LTEQ", "GT", "GTEQ"):
                self.next()
                a = ("bin", t.text, a, self.p_add(ty))
            elif t.type == "LIKE" or (t.type == "NOT" and self.peek(1).type == "LIKE"):
                neg = t.type == "NOT"
                if neg:
                    self.next()
                self.next()
                node = ("bin", "like", a, self.p_add(ty))
                a = ("un", "not", node) if neg else node
            elif t.type == "IN" or (t.type == "NOT" and self.peek(1).type == "IN"):
                neg = t.type == "NOT"
                if neg:
                    self.next()
                self.next()
                rhs = self.p_add("any")
                if rhs[0] == "group":
                    rhs = ("array", [rhs[1]])
                node = ("in", a, rhs)
                a = ("un", "not", node) if neg else node
            elif t.type == "IS":
                self.next()
                neg = False
                if self.at("NOT"):
                    self.next()
                    neg = True
                n = self.next()
                if not (n.type == "IDENT" and n.value.lower() == "null"):
                    raise ParseError("'is' / 'is not' only take null")
                node = ("isnull", a)
                a = ("un", "not", node) if neg else node
            else:
                return a

    def p_add(self, ty):
        a = self.p_mul(ty)
        while True:
            t = self.peek()
            if t.type in ("PLUS", "MINUS"):
                self.next()
                a = ("bin", t.text, a, self.p_mul(ty))
            elif t.type == "NEG" and ty not in TUPLE_TYPES:
                # clause 16: where no tuple is expected, `a -4` is the subtraction `a - 4`
                self.toks[self.i] = Tok("NUM", t.text[1:], -t.value, t.pos + 1)
                a = ("bin", "-", a, self.p_mul(ty))
            else:
                return a

    def p_mul(self, ty):
        a = self.p_unary(ty)
        while self.at("MUL", "DIV", "IDIV", "MOD"):
            t = self.next()
            op = {"MUL": "*", "DIV": "/", "IDIV": "div", "MOD": "%"}[t.type]
            a = ("bin", op, a, self.p_unary(ty))
        return a

    def p_unary(self, ty):
        t = self.peek()
        if t.type in ("MINUS", "NEG", "PLUS"):
            # A sign before a number is part of the constant (clause 16)
            if t.type == "NEG":
                num_val, unit_idx = t.value, 1
                self.next()
                const = self.finish_const(num_val)
            elif self.peek(1).type == "NUM":
                self.next()
                n = self.next()
                const = self.finish_const(-n.value if t.type == "MINUS" else n.value)
            elif t.type == "MINUS":
                self.next()
                return ("un", "-", self.p_unary(ty))
            else:
                raise ParseError("'+' is only allowed as the sign of a number")
            # -2 ^ 2 is -(2 ^ 2)
            if self.at("POW") and const[1] < 0:
                self.next()
                rhs = self.p_unary(ty)
                return ("un", "-", ("bin", "^", ("num", -const[1], const[2]), rhs))
            return self.maybe_tuple(const, ty)
        return self.p_pow(ty)

    def finish_const(self, v):
        unit = None
        if self.at("UNIT"):
            unit = self.next().value
        return ("num", v, unit)

    def p_pow(self, ty):
        a = self.p_postfix(ty)
        while self.at("POW"):
            self.next()
            a = ("bin", "^", a, self.p_unary_operand(ty))
        return a

    def p_unary_operand(self, ty):
        if self.at("MINUS", "NEG", "PLUS"):
            return self.p_unary(ty)
        return self.p_postfix(ty)

    def p_postfix(self, ty):
        a = self.p_primary(ty)
        while True:
            if self.at("DOT") and self.peek(1).type in ("IDENT", "UNIT"):
                self.next()
                a = ("member", a, self.next().value)
            elif self.at("LSBR") and a[0] in ("id", "member", "index", "call", "var", "group"):
                self.next()
                idx = self.parse_expr("any")
                self.expect("RSBR")
                a = ("index", a, idx)
            else:
                return a

    TUPLE_START = ("IDENT", "UNIT", "NUM", "NEG", "HEX", "AT_SIGN")

    def maybe_tuple(self, first, ty):
        """Grammar: tuple of idOrConstant / variable elements, juxtaposed."""
        elems = [first]
        while self.at(*self.TUPLE_START):
            if self.at("NEG") and ty not in TUPLE_TYPES:
                break
            if self.at("IDENT", "UNIT") and self.peek(1).type in ("LPAR", "LCBR"):
                break
            elems.append(self.p_tuple_element())
        if len(elems) == 1:
            return first
        return ("tuple", elems)

    def p_tuple_element(self):
        t = self.next()
        if t.type == "NUM":
            return self.finish_const(t.value)
        if t.type == "NEG":
            return self.finish_const(t.value)
        if t.type == "HEX":
            return ("hex", t.value)
        if t.type in ("IDENT", "UNIT"):
            return ("id", t.value)
        if t.type == "AT_SIGN":
            return ("var", self.next().text)
        raise ParseError(f"bad tuple element {t.text!r}")

    def p_primary(self, ty):
        t = self.peek()
        if t.type == "NUM":
            self.next()
            return self.maybe_tuple(self.finish_const(t.value), ty)
        if t.type == "HEX":
            self.next()
            return self.maybe_tuple(("hex", t.value), ty)
        if t.type == "STR":
            self.next()
            return ("str", t.value)
        if t.type == "AT_SIGN":
            self.next()
            return self.maybe_tuple(("var", self.next().text), ty)
        if t.type in ("IDENT", "UNIT"):
            self.next()
            name = t.value
            if self.at("LCBR"):
                return self.p_instance(name, "LCBR", ty)
            if self.at("LPAR"):
                if name in INSTANCE_CLASSES:
                    return self.p_instance(name, "LPAR", ty)
                self.next()
                args = []
                if not self.at("RPAR"):
                    args.append(self.parse_expr("any"))
                    while self.at("COMMA"):
                        self.next()
                        args.append(self.parse_expr("any"))
                self.expect("RPAR")
                return ("call", name, args)
            return self.maybe_tuple(("id", name), ty)
        if t.type == "LCBR":
            return self.p_instance(None, "LCBR", ty)
        if t.type == "LSBR":
            self.next()
            ety = ty[1] if isinstance(ty, tuple) and ty[0] == "array" else ("number" if ty == "dashPattern" else "any")
            elems = []
            if not self.at("RSBR"):
                elems.append(self.parse_expr(ety))
                while self.at("COMMA"):
                    self.next()
                    elems.append(self.parse_expr(ety))
            self.expect("RSBR")
            return ("array", elems)
        if t.type == "LPAR":
            self.next()
            if self.at("RPAR"):
                self.next()
                return ("array", [])
            ety = ty[1] if isinstance(ty, tuple) and ty[0] == "array" else ty
            first = self.parse_expr(ety)
            if self.at("COMMA"):
                elems = [first]
                while self.at("COMMA"):
                    self.next()
                    elems.append(self.parse_expr(ety))
                self.expect("RPAR")
                return ("array", elems)
            self.expect("RPAR")
            return ("group", first)
        raise ParseError(f"unexpected {t.type} {t.text!r} at {t.pos}")

    def p_instance(self, cls, open_type, ty):
        close = "RCBR" if open_type == "LCBR" else "RPAR"
        self.expect(open_type)
        icls = cls if cls is not None else class_of(ty)
        positional = POSITIONAL.get(icls or "", [])
        members = []
        pos = 0
        while not self.at(close):
            if (self.at("IDENT", "UNIT") and self.peek(1).type == "COLON"):
                name = self.next().value
                self.next()
                mty = member_type(icls or "", name)
                members.append((name, self.parse_expr(mty)))
            else:
                mty = member_type(icls or "", positional[pos]) if pos < len(positional) else "any"
                if icls == "Color" and cls is None and ty == "color":
                    mty = "number"
                members.append((None, self.parse_expr(mty)))
                pos += 1
            if self.at("COMMA", "SEMI"):
                self.next()
            elif not self.at(close):
                t = self.peek()
                raise ParseError(f"expected ',' ';' or end of instance, found {t.text!r} at {t.pos}")
        self.expect(close)
        return ("inst", cls, members)


def parse_stylesheet(text):
    return Parser(text).parse_stylesheet()


def parse_expression(text, ty="any"):
    p = Parser(text)
    e = p.parse_expr(ty)
    if not p.at("EOF"):
        t = p.peek()
        raise ParseError(f"unexpected {t.type} {t.text!r} at {t.pos} after expression")
    return e
