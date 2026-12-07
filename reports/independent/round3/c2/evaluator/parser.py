"""Parser for CartoSym-CSS expressions and style sheets.

Written from CartoSymCSSParser.g4 and clause 16 (operator priority table, tuples, signs).
Precedence (binding power, higher binds tighter), following the table in clause 16:
  1 ?: (right)   2 or   3 and   4 not (prefix)   5 between   6 relational
  7 + -   8 * / div %   9 negation (prefix)   10 ^ (left to right)   11 . and [ ]
"""
from lexer import tokenize, CssSyntaxError

REL_OPS = {'EQ': '=', 'NEQ': '<>', 'LT': '<', 'LTEQ': '<=', 'GT': '>', 'GTEQ': '>='}
MUL_OPS = {'MUL': '*', 'DIV': '/', 'IDIV': 'div', 'MOD': '%'}
ADD_OPS = {'PLUS': '+', 'MINUS': '-'}
TUPLE_START = {'NUM', 'NEGNUM', 'HEX', 'IDENT', 'UNIT', 'AT_SIGN'}


class Parser:
    def __init__(self, src):
        self.toks = tokenize(src)
        self.i = 0

    # --- token helpers
    def peek(self, k=0):
        return self.toks[min(self.i + k, len(self.toks) - 1)]

    def t(self, k=0):
        return self.peek(k)[0]

    def next(self):
        tok = self.toks[self.i]
        self.i += 1
        return tok

    def expect(self, typ):
        tok = self.next()
        if tok[0] != typ:
            raise CssSyntaxError('expected %s, got %s %r at %d' % (typ, tok[0], tok[1], tok[2]))
        return tok

    def is_identifier(self, k=0):
        return self.t(k) in ('IDENT', 'UNIT')

    # --- expressions
    def parse_expression(self, min_bp=0):
        left = self.parse_prefix()
        while True:
            t = self.t()
            if t in ('DOT', 'LSBR'):
                bp = 11
                if bp < min_bp:
                    break
                if t == 'DOT':
                    self.next()
                    if not self.is_identifier():
                        raise CssSyntaxError('expected identifier after "."')
                    left = ('member', left, self.next()[1])
                else:
                    self.next()
                    idx = self.parse_expression(0)
                    self.expect('RSBR')
                    left = ('index', left, idx)
                continue
            if t == 'POW':
                if 10 < min_bp:
                    break
                self.next()
                right = self.parse_expression(11)
                # clause 16: when the base of ^ is a number with a '-' sign, the sign applies to the result
                if left[0] == 'num' and left[4] and left[1] < 0 and left[3] is None:
                    left = ('neg', ('bin', '^', ('num', -left[1], left[2], None, False), right))
                else:
                    left = ('bin', '^', left, right)
                continue
            if t in MUL_OPS:
                if 8 < min_bp:
                    break
                self.next()
                left = ('bin', MUL_OPS[t], left, self.parse_expression(9))
                continue
            if t in ADD_OPS:
                if 7 < min_bp:
                    break
                self.next()
                left = ('bin', ADD_OPS[t], left, self.parse_expression(8))
                continue
            # relational (6)
            rel = self.peek_relational()
            if rel is not None:
                if 6 < min_bp:
                    break
                op, ntoks = rel
                for _ in range(ntoks):
                    self.next()
                if op in ('in', 'notIn'):
                    lst = self.parse_in_list()
                    left = ('in', op == 'notIn', left, lst)
                elif op in ('is', 'isNot'):
                    right = self.parse_expression(7)
                    if not (right[0] == 'ident' and not right[2] and right[1].lower() == 'null'):
                        raise CssSyntaxError('"is" / "is not" is only used with the null literal')
                    left = ('isnull', op == 'isNot', left)
                elif op in ('like', 'notLike'):
                    left = ('like', op == 'notLike', left, self.parse_expression(7))
                else:
                    left = ('bin', op, left, self.parse_expression(7))
                continue
            # between (5)
            if t == 'BETWEEN' or (t == 'NOT' and self.t(1) == 'BETWEEN'):
                if 5 < min_bp:
                    break
                neg = t == 'NOT'
                self.next()
                if neg:
                    self.next()
                lo = self.parse_expression(7)
                self.expect('AND')
                hi = self.parse_expression(7)
                left = ('between', neg, left, lo, hi)
                continue
            if t == 'AND':
                if 3 < min_bp:
                    break
                self.next()
                left = ('bin', 'and', left, self.parse_expression(4))
                continue
            if t == 'OR':
                if 2 < min_bp:
                    break
                self.next()
                left = ('bin', 'or', left, self.parse_expression(3))
                continue
            if t == 'QUESTION':
                if 1 < min_bp:
                    break
                self.next()
                then = self.parse_expression(0)
                self.expect('COLON')
                els = self.parse_expression(1)
                left = ('cond', left, then, els)
                continue
            break
        return left

    def peek_relational(self):
        t = self.t()
        if t in REL_OPS:
            return REL_OPS[t], 1
        if t == 'IN':
            return 'in', 1
        if t == 'LIKE':
            return 'like', 1
        if t == 'IS':
            if self.t(1) == 'NOT':
                return 'isNot', 2
            return 'is', 1
        if t == 'NOT' and self.t(1) == 'IN':
            return 'notIn', 2
        if t == 'NOT' and self.t(1) == 'LIKE':
            return 'notLike', 2
        return None

    def parse_in_list(self):
        # clause 16: on the right of in / not in, an expression in parentheses is a list
        if self.t() == 'LPAR':
            self.next()
            elems = []
            if self.t() != 'RPAR':
                elems.append(self.parse_expression(0))
                while self.t() == 'COMMA':
                    self.next()
                    elems.append(self.parse_expression(0))
            self.expect('RPAR')
            return ('array', elems)
        return self.parse_expression(7)

    def parse_constant(self):
        """expConstant: (PLUS|MINUS)? NUMERIC_LITERAL UNIT? | NEGATIVE_NUMERIC_LITERAL UNIT? | HEX_LITERAL"""
        t = self.t()
        if t == 'HEX':
            return ('hex', self.next()[1])
        signed = False
        sign = 1
        if t in ('PLUS', 'MINUS'):
            signed = True
            sign = -1 if t == 'MINUS' else 1
            self.next()
            tok = self.expect('NUM')
            val, real = tok[1]
            val = sign * val
        elif t == 'NEGNUM':
            signed = True
            val, real = self.next()[1]
        else:
            val, real = self.expect('NUM')[1]
        unit = None
        if self.t() == 'UNIT':
            unit = self.next()[1]
        return ('num', val, real, unit, signed)

    def starts_constant(self):
        t = self.t()
        return t in ('NUM', 'NEGNUM', 'HEX') or (t in ('PLUS', 'MINUS') and self.t(1) == 'NUM')

    def parse_tuple_element(self):
        if self.starts_constant():
            return self.parse_constant()
        if self.t() == 'AT_SIGN':
            self.next()
            if not self.is_identifier():
                raise CssSyntaxError('expected identifier after @')
            return ('var', self.next()[1])
        if self.is_identifier():
            tok = self.next()
            return ('ident', tok[1], len(tok) > 3 and tok[3] == 'quoted')
        raise CssSyntaxError('bad tuple element')

    def maybe_tuple(self, first):
        """Tuples: tupleElement tupleElement+, above the unary operator.
        A token that can only start a new element (number, negative number, hex, identifier, variable)
        after an element makes a tuple; '+'/'-' followed by a number stays a binary operator
        (the grammar's first alternative wins when both readings are possible)."""
        elems = [first]
        while self.t() in TUPLE_START:
            # identifier followed by '(' or '{' would be a call or instance, not an idOrConstant
            if self.is_identifier() and self.t(1) in ('LPAR', 'LCBR'):
                break
            elems.append(self.parse_tuple_element())
        if len(elems) == 1:
            return first
        return ('tuple', elems)

    def parse_prefix(self):
        t = self.t()
        if t == 'PLUS':
            if self.t(1) != 'NUM':
                raise CssSyntaxError('"+" is only allowed as the sign of a number')
            return self.maybe_tuple(self.parse_constant())
        if t == 'MINUS':
            if self.t(1) == 'NUM':
                return self.maybe_tuple(self.parse_constant())
            self.next()
            return ('neg', self.parse_expression(9))
        if t == 'NOT':
            self.next()
            return ('not', self.parse_expression(5))
        if t in ('NUM', 'NEGNUM', 'HEX'):
            return self.maybe_tuple(self.parse_constant())
        if t == 'STRING':
            return ('str', self.next()[1])
        if t == 'AT_SIGN':
            self.next()
            if not self.is_identifier():
                raise CssSyntaxError('expected identifier after @')
            return self.maybe_tuple(('var', self.next()[1]))
        if t == 'LPAR':
            self.next()
            if self.t() == 'RPAR':
                self.next()
                return ('array', [])
            first = self.parse_expression(0)
            if self.t() == 'COMMA':
                elems = [first]
                while self.t() == 'COMMA':
                    self.next()
                    elems.append(self.parse_expression(0))
                self.expect('RPAR')
                return ('array', elems)
            self.expect('RPAR')
            return ('group', first)
        if t == 'LSBR':
            self.next()
            elems = []
            if self.t() != 'RSBR':
                elems.append(self.parse_expression(0))
                while self.t() == 'COMMA':
                    self.next()
                    elems.append(self.parse_expression(0))
            self.expect('RSBR')
            return ('array', elems)
        if t == 'LCBR':
            return self.parse_instance(None)
        if self.is_identifier():
            tok = self.peek()
            quoted = len(tok) > 3 and tok[3] == 'quoted'
            if not quoted and self.t(1) == 'LCBR':
                self.next()
                return self.parse_instance(tok[1])
            if not quoted and self.t(1) == 'LPAR':
                if self.paren_is_instance():
                    self.next()
                    return self.parse_instance(tok[1], paren=True)
                self.next()
                self.next()
                args = []
                if self.t() != 'RPAR':
                    args.append(self.parse_expression(0))
                    while self.t() == 'COMMA':
                        self.next()
                        args.append(self.parse_expression(0))
                self.expect('RPAR')
                return ('call', tok[1], args)
            self.next()
            return self.maybe_tuple(('ident', tok[1], quoted))
        tok = self.peek()
        raise CssSyntaxError('unexpected %s %r at %d' % (tok[0], tok[1], tok[2]))

    def paren_is_instance(self):
        """identifier '(' ... ')' is a call unless it has member assignments (':' or ';' at its top level)."""
        depth = 0
        k = 1
        while True:
            t = self.t(k)
            if t == 'EOF':
                return False
            if t in ('LPAR', 'LSBR', 'LCBR'):
                depth += 1
            elif t in ('RPAR', 'RSBR', 'RCBR'):
                depth -= 1
                if depth == 0:
                    return False
            elif depth == 1 and t in ('COLON', 'SEMI'):
                # a ':' could also be part of a conditional; check there is no '?' before it
                return True
            elif depth == 1 and t == 'QUESTION':
                return False
            k += 1

    # --- instances and assignments
    def lhvalue_length(self, k=0):
        """Length in tokens of an lhValue followed by ':' starting at offset k, or 0."""
        if self.t(k) not in ('IDENT', 'UNIT'):
            return 0
        tok = self.peek(k)
        if len(tok) > 3 and tok[3] == 'quoted':
            return 0
        j = k + 1
        while True:
            if self.t(j) == 'DOT' and self.t(j + 1) in ('IDENT', 'UNIT'):
                j += 2
            elif self.t(j) == 'LSBR' and self.t(j + 1) == 'NUM' and self.t(j + 2) == 'RSBR':
                j += 3
            else:
                break
        if self.t(j) == 'COLON':
            return j - k
        return 0

    def parse_lhvalue(self):
        path = [self.next()[1]]
        while self.t() in ('DOT', 'LSBR'):
            if self.t() == 'DOT':
                self.next()
                path.append(self.next()[1])
            else:
                self.next()
                val, real = self.expect('NUM')[1]
                if real:
                    raise CssSyntaxError('array index must be an integer')
                path.append(int(val))
                self.expect('RSBR')
        self.expect('COLON')
        return path

    def parse_instance(self, cls, paren=False):
        close = 'RPAR' if paren else 'RCBR'
        self.expect('LPAR' if paren else 'LCBR')
        members = []
        while self.t() != close:
            if self.lhvalue_length():
                path = self.parse_lhvalue()
                members.append((path, self.parse_expression(0)))
            else:
                members.append((None, self.parse_expression(0)))
            if self.t() in ('SEMI', 'COMMA'):
                self.next()
            elif self.t() != close:
                tok = self.peek()
                raise CssSyntaxError('unexpected %s %r in instance at %d' % (tok[0], tok[1], tok[2]))
        self.expect(close)
        return ('inst', cls, members)

    # --- style sheets
    def parse_style(self):
        meta = []
        variables = []
        rules = []
        while self.t() == 'DOT' and self.t(1) == 'IDENT' and self.t(2) == 'STRING':
            self.next()
            meta.append((self.next()[1], self.next()[1]))
        while self.t() == 'AT_SIGN':
            self.next()
            name = self.next()[1]
            self.expect('EQ')
            variables.append((name, self.parse_expression(0)))
            self.expect('SEMI')
        while self.t() != 'EOF':
            rules.append(self.parse_rule())
        return {'meta': meta, 'variables': variables, 'rules': rules}

    def parse_rule(self):
        selectors = []
        while self.t() != 'LCBR':
            if self.is_identifier():
                selectors.append(('layer', self.next()[1]))
            elif self.t() == 'LSBR':
                self.next()
                selectors.append(('expr', self.parse_expression(0)))
                self.expect('RSBR')
            else:
                tok = self.peek()
                raise CssSyntaxError('unexpected %s %r in selector at %d' % (tok[0], tok[1], tok[2]))
        self.expect('LCBR')
        name = None
        if self.t() == 'DOT' and self.t(1) == 'IDENT' and self.peek(1)[1] == 'name' and self.t(2) == 'STRING':
            self.next(); self.next()
            name = self.next()[1]
        assignments = []
        while self.lhvalue_length():
            path = self.parse_lhvalue()
            value = self.parse_expression(0)
            assignments.append((path, value))
            # grammar: (propertyAssignmentList SEMI)? -- every assignment ends with ';'
            self.expect('SEMI')
        nested = []
        while self.t() != 'RCBR':
            nested.append(self.parse_rule())
        self.expect('RCBR')
        return {'selectors': selectors, 'name': name, 'assignments': assignments, 'nested': nested}


def parse_expression_text(src):
    p = Parser(src)
    node = p.parse_expression(0)
    if p.t() != 'EOF':
        tok = p.peek()
        raise CssSyntaxError('unexpected %s %r at %d after expression' % (tok[0], tok[1], tok[2]))
    return node


def parse_style_text(src):
    return Parser(src).parse_style()
