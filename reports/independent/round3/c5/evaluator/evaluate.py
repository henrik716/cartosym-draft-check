"""Evaluator for the c5 closed test (CartoSym 2.0 Part 1 expression requirements).

Reads only the files of this test folder: spec/1-core/ and cases.json.
Writes results.json in the test folder.

Structure:
  - tokenizer and parser shared by CQL2-Text and CartoSym-CSS
  - AST -> JSON (CQL2-JSON-like expressions, CartoSym-JSON values)
  - evaluator for expression JSON (3-valued logic, NULL rules from the spec)
  - CartoSym-CSS style -> CartoSym-JSON, and the cascade for `resolved` cases
"""
import hashlib
import json
import math
import random
import re
import sys
import unicodedata
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
SPEC = ROOT / 'spec' / '1-core'


class EvalError(Exception):
    """An expression or style that is invalid or cannot be evaluated."""


class CssError(Exception):
    """A CartoSym-CSS style sheet that is not valid."""


# ---------------------------------------------------------------------------
# Tables taken from the spec text
# ---------------------------------------------------------------------------

def load_sysids():
    schema = json.loads((SPEC / 'schemas' / 'CartoSym-JSON.schema.json').read_text(encoding='utf-8'))
    for alt in schema['$defs']['knownSysId']['anyOf']:
        if 'enum' in alt:
            return set(alt['enum'])
    raise RuntimeError('knownSysId enum not found')


def load_named_colors():
    text = (SPEC / 'sections' / 'clause_16_cscss.adoc').read_text(encoding='utf-8')
    return set(re.findall(r'([A-Za-z]+)\s*\|\s*`0x[0-9a-fA-F]{6}`', text))


SYSIDS = load_sysids()
NAMED_COLORS = load_named_colors()
UNITS = {'px', 'm', 'ft', 'pc', 'pt', 'em', 'inch', 'cm', 'mm'}

# Lexer: UNIT tokens are only units after a number (grammar comment).

# Diacritic folding for accenti(): letters that Unicode does not decompose.
# Written by hand for this evaluator (not from DiacriticFolding.txt).
FOLD = {
    0x00D8: 'O', 0x00F8: 'o',   # Ø ø
    0x0141: 'L', 0x0142: 'l',   # Ł ł
    0x0110: 'D', 0x0111: 'd',   # Đ đ
    0x0126: 'H', 0x0127: 'h',   # Ħ ħ
    0x0166: 'T', 0x0167: 't',   # Ŧ ŧ
    0x0131: 'i',                # ı
    0x04B2: 'Х', 0x04B3: 'х',   # Ҳ ҳ
    0x04B6: 'Ч', 0x04B7: 'ч',   # Ҷ ҷ
    0x04B8: 'Ч', 0x04B9: 'ч',   # Ҹ ҹ
    0x04BC: 'Ч', 0x04BD: 'ч',   # Ҽ ҽ
    0x04BE: 'Ч', 0x04BF: 'ч',   # Ҿ ҿ
    0x04CB: 'Ч', 0x04CC: 'ч',   # Ӌ ӌ
}
FOLD = {k: v for k, v in FOLD.items()}


# ---------------------------------------------------------------------------
# Tokenizer
# ---------------------------------------------------------------------------

NUM_RE = re.compile(r'(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?')
WORD_RE = re.compile(
    r"[A-Za-z_À-ÖØ-öø-�]"
    r"[A-Za-z0-9_̀-ͯÀ-ÖØ-öø-�]*")
HEX_RE = re.compile(r'#[0-9A-Fa-f]+')
KEYWORDS = {'and', 'or', 'not', 'in', 'is', 'like', 'between', 'div'}
LITERALS = {'true': True, 'false': False, 'null': None}
SYMS = ['<>', '<=', '>=', '<', '>', '=', '(', ')', '[', ']', '{', '}', ',', ';',
        ':', '?', '.', '*', '/', '%', '^', '-', '+', '@']


def isdig(c):
    return '0' <= c <= '9'


class Tok:
    def __init__(self, kind, val, ws, quoted=False):
        self.kind = kind
        self.val = val
        self.ws = ws
        self.quoted = quoted

    def __repr__(self):
        return f'Tok({self.kind},{self.val!r})'


def num_value(text):
    if re.fullmatch(r'[0-9]+', text):
        return int(text)
    return float(text)


def tokenize(s):
    toks = []
    i = 0
    n = len(s)
    ws = False
    while i < n:
        c = s[i]
        if c in ' \t\r\n':
            ws = True
            i += 1
            continue
        if s.startswith('/*', i):
            j = s.find('*/', i + 2)
            if j < 0:
                raise CssError('unterminated comment')
            i = j + 2
            ws = True
            continue
        if s.startswith('//', i):
            j = s.find('\n', i)
            i = n if j < 0 else j
            ws = True
            continue
        if c == "'":
            parts = []
            while True:
                i += 1
                buf = []
                while True:
                    if i >= n:
                        raise CssError('unterminated text literal')
                    if s[i] == "'":
                        if i + 1 < n and s[i + 1] == "'":
                            buf.append("'")
                            i += 2
                            continue
                        i += 1
                        break
                    buf.append(s[i])
                    i += 1
                parts.append(''.join(buf))
                j = i
                while j < n and s[j] in ' \t\r\n':
                    j += 1
                if j < n and s[j] == "'":
                    i = j
                    continue
                break
            toks.append(Tok('str', ''.join(parts), ws))
            ws = False
            continue
        if c == '"':
            j = s.find('"', i + 1)
            if j < 0:
                raise CssError('unterminated quoted identifier')
            toks.append(Tok('ident', s[i + 1:j], ws, quoted=True))
            i = j + 1
            ws = False
            continue
        if c == '-' and ws and i + 1 < n and (isdig(s[i + 1]) or (s[i + 1] == '.' and i + 2 < n and isdig(s[i + 2]))):
            # NEGATIVE_NUMERIC_LITERAL: whitespace, then '-' directly before a number
            m = NUM_RE.match(s, i + 1)
            toks.append(Tok('neg', -num_value(m.group(0)), ws))
            i = m.end()
            ws = False
            continue
        if isdig(c) or (c == '.' and i + 1 < n and isdig(s[i + 1])):
            m = NUM_RE.match(s, i)
            toks.append(Tok('num', num_value(m.group(0)), ws))
            i = m.end()
            ws = False
            continue
        if c == '#':
            m = HEX_RE.match(s, i)
            if not m:
                raise CssError('bad hexadecimal literal')
            toks.append(Tok('hex', m.group(0), ws))
            i = m.end()
            ws = False
            continue
        m = WORD_RE.match(s, i)
        if m:
            w = m.group(0)
            lw = w.lower()
            if lw in KEYWORDS:
                toks.append(Tok('kw', lw, ws))
            elif lw in LITERALS:
                toks.append(Tok('lit', lw, ws))
            else:
                toks.append(Tok('ident', w, ws))
            i = m.end()
            ws = False
            continue
        for sym in SYMS:
            if s.startswith(sym, i):
                toks.append(Tok('sym', sym, ws))
                i += len(sym)
                ws = False
                break
        else:
            raise CssError(f'unexpected character {c!r}')
    toks.append(Tok('end', None, ws))
    return toks


PRIO = {'^': 2, '*': 4, '/': 4, '%': 4, 'div': 4, '+': 5, '-': 5,
        '=': 6, '<>': 6, '<': 6, '<=': 6, '>': 6, '>=': 6,
        'in': 6, 'like': 6, 'is': 6, 'between': 7,
        'and': 9, 'or': 10, '?': 11}
OPNAME = {'^': '^', '*': '*', '/': '/', '%': '%', 'div': 'div', '+': '+', '-': '-',
          '=': '=', '<>': '<>', '<': '<', '<=': '<=', '>': '>', '>=': '>=',
          'and': 'and', 'or': 'or'}
LIT_VALUE = {'true': True, 'false': False, 'null': None}


# ---------------------------------------------------------------------------
# Parser (CQL2-Text with the CartoSym-CSS extensions; also the style sheet)
# ---------------------------------------------------------------------------

class Parser:
    def __init__(self, text):
        self.toks = tokenize(text)
        self.i = 0

    # token helpers
    def peek(self, k=0):
        return self.toks[min(self.i + k, len(self.toks) - 1)]

    def adv(self):
        t = self.toks[self.i]
        if t.kind != 'end':
            self.i += 1
        return t

    def is_sym(self, v, k=0):
        t = self.peek(k)
        return t.kind == 'sym' and t.val == v

    def is_kw(self, v, k=0):
        t = self.peek(k)
        return t.kind == 'kw' and t.val == v

    def expect_sym(self, v):
        if not self.is_sym(v):
            raise CssError(f'expected {v!r} but found {self.peek().val!r}')
        self.adv()

    # expressions
    def parse_expression(self):
        e = self.expr(11)
        if self.peek().kind != 'end':
            raise CssError(f'unexpected {self.peek().val!r} after expression')
        return e

    def infix_info(self):
        t = self.peek()
        if t.kind == 'sym' and t.val in ('^', '*', '/', '%', '+', '-', '=', '<>', '<', '<=', '>', '>=', '?'):
            if t.val == '?':
                return 11, '?'
            return PRIO[t.val], t.val
        if t.kind == 'kw':
            if t.val == 'div':
                return 4, 'div'
            if t.val in ('in', 'like', 'is'):
                return 6, t.val
            if t.val == 'and':
                return 9, 'and'
            if t.val == 'or':
                return 10, 'or'
            if t.val == 'between':
                return 7, 'between'
            if t.val == 'not':
                nxt = self.peek(1)
                if nxt.kind == 'kw' and nxt.val in ('in', 'like'):
                    return 6, 'not ' + nxt.val
                if nxt.kind == 'kw' and nxt.val == 'between':
                    return 7, 'not between'
        return None

    def expr(self, limit=11):
        left = self.prefix()
        while True:
            info = self.infix_info()
            if info is None or info[0] > limit:
                break
            left = self.infix(left, info[1])
        return left

    def infix(self, left, name):
        if name == '?':
            self.adv()
            then = self.expr(11)
            self.expect_sym(':')
            other = self.expr(11)
            return {'op': '?:', 'args': [left, then, other]}
        negated = False
        if name.startswith('not '):
            negated = True
            self.adv()
            name = name[4:]
        self.adv()  # the operator keyword or symbol
        if name == 'between':
            lo = self.expr(5)
            if not self.is_kw('and'):
                raise CssError('between needs and')
            self.adv()
            hi = self.expr(5)
            node = {'op': 'between', 'args': [left, lo, hi]}
        elif name == 'is':
            neg2 = False
            if self.is_kw('not'):
                self.adv()
                neg2 = True
            rhs = self.expr(5)
            if rhs is not None:
                raise CssError('is is only used with null')
            node = {'op': 'isNull', 'args': [left]}
            if neg2:
                node = {'op': 'not', 'args': [node]}
            return node
        elif name == 'in':
            if self.is_sym('('):
                rhs = self.paren_list()
            else:
                rhs = self.expr(5)
            node = {'op': 'in', 'args': [left, rhs]}
        elif name == 'like':
            node = {'op': 'like', 'args': [left, self.expr(5)]}
        else:
            rhs = self.expr(PRIO[name] - 1)
            node = {'op': OPNAME[name], 'args': [left, rhs]}
        if negated:
            node = {'op': 'not', 'args': [node]}
        return node

    def paren_list(self):
        self.expect_sym('(')
        if self.is_sym(')'):
            self.adv()
            return []
        items = [self.expr(11)]
        while self.is_sym(','):
            self.adv()
            items.append(self.expr(11))
        self.expect_sym(')')
        return items

    def call_args(self):
        self.expect_sym('(')
        args = []
        if self.is_sym(')'):
            self.adv()
            return args
        args.append(self.expr(11))
        while self.is_sym(','):
            self.adv()
            args.append(self.expr(11))
        self.expect_sym(')')
        return args

    def with_unit(self, v):
        t = self.peek()
        if t.kind == 'ident' and not t.quoted and t.val.lower() in UNITS:
            self.adv()
            return {'num': v, 'unit': t.val.lower()}
        return v

    def signed_const(self, pos, negative):
        # clause 16: the sign of a number base applies to the result of ^
        if self.is_sym('^'):
            base = self.with_unit(pos)
            while self.is_sym('^'):
                self.adv()
                rhs = self.expr(1)
                base = {'op': '^', 'args': [base, rhs]}
            return {'op': '-', 'args': [base]} if negative else base
        v = self.with_unit(pos)
        if not negative:
            return v
        if isinstance(v, dict):
            return {'num': -v['num'], 'unit': v['unit']}
        return -v

    def elem_start(self):
        t = self.peek()
        return t.kind in ('num', 'neg', 'hex', 'ident') or (t.kind == 'sym' and t.val == '@')

    def tuple_elem(self):
        t = self.adv()
        if t.kind == 'num' or t.kind == 'neg':
            return self.with_unit(t.val)
        if t.kind == 'hex':
            return t.val
        if t.kind == 'ident':
            return self.name_node(t.val)
        if t.kind == 'sym' and t.val == '@':
            nt = self.adv()
            if nt.kind != 'ident':
                raise CssError('@ needs a name')
            return {'$ref': '#/$variables/' + nt.val}
        raise CssError('bad tuple element')

    def maybe_tuple(self, first):
        if not self.elem_start():
            return first
        items = [first]
        while self.elem_start():
            items.append(self.tuple_elem())
        return {'tuple': items}

    def name_node(self, name):
        if '.' in name:
            return {'sysId': name}
        return {'property': name}

    def postfix_index(self, node):
        while self.is_sym('['):
            self.adv()
            idx = self.expr(11)
            self.expect_sym(']')
            node = {'index': node, 'at': idx}
        return node

    def prefix(self):
        t = self.peek()
        if t.kind == 'kw' and t.val == 'not':
            self.adv()
            return {'op': 'not', 'args': [self.expr(8)]}
        if t.kind == 'num':
            self.adv()
            return self.maybe_tuple(self.with_unit(t.val))
        if t.kind == 'neg':
            self.adv()
            return self.maybe_tuple(self.signed_const(-t.val, True))
        if t.kind == 'sym' and t.val == '-':
            nxt = self.peek(1)
            if nxt.kind == 'num':
                self.adv()
                self.adv()
                return self.maybe_tuple(self.signed_const(nxt.val, True))
            self.adv()
            return {'op': '-', 'args': [self.expr(2)]}
        if t.kind == 'sym' and t.val == '+':
            nxt = self.peek(1)
            if nxt.kind == 'num':
                self.adv()
                self.adv()
                return self.maybe_tuple(self.signed_const(nxt.val, False))
            raise CssError('+ is only a sign before a number')
        if t.kind == 'str':
            self.adv()
            return t.val
        if t.kind == 'hex':
            self.adv()
            return self.maybe_tuple(t.val)
        if t.kind == 'lit':
            self.adv()
            return LIT_VALUE[t.val]
        if t.kind == 'ident':
            self.adv()
            if self.is_sym('('):
                return {'op': t.val, 'args': self.call_args()}
            if self.is_sym('{'):
                return self.braces_object(t.val)
            name = t.val
            while self.is_sym('.') and self.peek(1).kind == 'ident':
                self.adv()
                name += '.' + self.adv().val
            return self.maybe_tuple(self.name_node(name))
        if t.kind == 'sym' and t.val == '(':
            self.adv()
            if self.is_sym(')'):
                self.adv()
                return self.postfix_index([])
            first = self.expr(11)
            if self.is_sym(','):
                items = [first]
                while self.is_sym(','):
                    self.adv()
                    items.append(self.expr(11))
                self.expect_sym(')')
                return self.postfix_index(items)
            self.expect_sym(')')
            return self.postfix_index(first)
        if t.kind == 'sym' and t.val == '[':
            self.adv()
            items = []
            if not self.is_sym(']'):
                items.append(self.expr(11))
                while self.is_sym(','):
                    self.adv()
                    items.append(self.expr(11))
            self.expect_sym(']')
            return items
        if t.kind == 'sym' and t.val == '{':
            return self.braces_object(None)
        if t.kind == 'sym' and t.val == '@':
            self.adv()
            nt = self.peek()
            if nt.kind != 'ident':
                raise CssError('@ needs a name')
            self.adv()
            return {'$ref': '#/$variables/' + nt.val}
        raise CssError(f'unexpected {t.val!r}')

    # objects and assignments (CartoSym-CSS)
    def braces_object(self, type_name):
        self.expect_sym('{')
        members = self.members('}')
        self.expect_sym('}')
        return {'obj': members, 'type': type_name}

    def try_path(self):
        t = self.peek()
        if t.kind != 'ident':
            return None
        self.adv()
        path = [('k', t.val)]
        while True:
            if self.is_sym('.') and self.peek(1).kind == 'ident':
                self.adv()
                path.append(('k', self.adv().val))
                continue
            if (self.is_sym('[') and self.peek(1).kind == 'num' and self.is_sym(']', 2)
                    and isinstance(self.peek(1).val, int)):
                self.adv()
                idx = self.adv().val
                self.adv()
                path.append(('i', idx))
                continue
            break
        return path

    def members(self, closing):
        out = []
        while not self.is_sym(closing):
            save = self.i
            path = self.try_path()
            if path is not None and self.is_sym(':'):
                self.adv()
                val = self.expr(11)
                out.append(('assign', path, val))
            else:
                self.i = save
                out.append(('pos', self.expr(11)))
            if self.is_sym(';') or self.is_sym(','):
                self.adv()
                continue
            break
        return out

    # style sheet
    def looks_like_assignment(self):
        save = self.i
        try:
            path = self.try_path()
            ok = path is not None and self.is_sym(':')
        except CssError:
            ok = False
        self.i = save
        return ok

    def parse_rule(self):
        sels = []
        while not self.is_sym('{'):
            t = self.peek()
            if t.kind == 'sym' and t.val == '[':
                self.adv()
                e = self.expr(11)
                self.expect_sym(']')
                sels.append(('expr', e))
            elif t.kind == 'ident':
                self.adv()
                sels.append(('layer', t.val))
            else:
                raise CssError(f'expected a selector or "{{" but found {t.val!r}')
        self.adv()  # {
        name = None
        if self.is_sym('.') and self.peek(1).kind == 'ident':
            self.adv()
            self.adv()
            t = self.adv()
            if t.kind != 'str':
                raise CssError('rule name must be a text literal')
            name = t.val
        props = []
        while not self.is_sym('}') and self.looks_like_assignment():
            path = self.try_path()
            self.expect_sym(':')
            val = self.expr(11)
            self.expect_sym(';')
            props.append((path, val))
        nested = []
        while not self.is_sym('}'):
            if self.peek().kind == 'end':
                raise CssError('missing }')
            nested.append(self.parse_rule())
        self.adv()
        return {'selectors': sels, 'name': name, 'props': props, 'nested': nested}

    def parse_style(self):
        rules = []
        variables = {}
        while self.peek().kind != 'end':
            if self.is_sym('@'):
                self.adv()
                nt = self.adv()
                if nt.kind != 'ident':
                    raise CssError('variable needs a name')
                self.expect_sym('=')
                variables[nt.val] = self.expr(11)
                self.expect_sym(';')
                continue
            rules.append(self.parse_rule())
        return rules, variables


def parse_cql2(text):
    return Parser(text).parse_expression()


# ---------------------------------------------------------------------------
# AST -> JSON
# ---------------------------------------------------------------------------

def to_json(node, ctx='value'):
    """ctx 'value': CartoSym-CSS value (bare named colours are strings);
    ctx 'expr': expression (bare words are properties)."""
    if node is None or isinstance(node, (bool, int, float, str)):
        return node
    if isinstance(node, list):
        return [to_json(x, ctx) for x in node]
    if 'num' in node:
        if node.get('unit') is None:
            return node['num']
        return {node['unit']: node['num']}
    if 'tuple' in node:
        items = node['tuple']
        vals = [to_json(x, ctx) for x in items]
        if ctx == 'value' and 2 <= len(items) <= 3 and all(is_numeric_node(x) for x in items):
            return dict(zip(['x', 'y', 'z'], vals))
        return vals
    if 'obj' in node:
        return members_to_dict(node['obj'], node.get('type'), ctx)
    if 'property' in node:
        name = node['property']
        if ctx == 'value' and name in NAMED_COLORS:
            return name
        return {'property': name}
    if 'sysId' in node:
        return {'sysId': node['sysId']}
    if '$ref' in node:
        return {'$ref': node['$ref']}
    if 'op' in node:
        return {'op': node['op'], 'args': [to_json(a, ctx) for a in node['args']]}
    if 'index' in node:
        return {'op': 'index', 'args': [to_json(node['index'], ctx), to_json(node['at'], ctx)]}
    raise CssError(f'cannot encode {node!r}')


def is_numeric_node(x):
    if isinstance(x, bool):
        return False
    if isinstance(x, (int, float)):
        return True
    return isinstance(x, dict) and 'num' in x


def members_to_dict(members, type_name, ctx):
    out = {}
    positional = []
    for m in members:
        if m[0] == 'assign':
            apply_assign(out, m[1], m[2], ctx)
        else:
            positional.append(m[1])
    if positional:
        if out:
            raise CssError('positional and named members mixed')
        return [to_json(p, ctx) for p in positional]
    if type_name:
        return dict([('type', type_name)] + list(out.items()))
    return out


def apply_assign(target, path, node, ctx):
    """Write one symbolizer assignment into target, in CartoSym-JSON form.
    Dotted members and element updates become `alter` objects and
    index/value update arrays (clause 17, /req/json/partial-update and
    /req/json/array-element-update)."""
    if len(path) == 1:
        target[path[0][1]] = to_json(node, ctx)
        return
    idx = next((j for j, (k, _) in enumerate(path) if k == 'i'), None)
    if idx is None:
        cur = target
        for _, name in path[:-1]:
            nxt = cur.get(name)
            if not isinstance(nxt, dict):
                nxt = {'alter': True}
                cur[name] = nxt
            cur = nxt
        cur[path[-1][1]] = to_json(node, ctx)
        return
    if idx < 1 or path[idx - 1][0] != 'k':
        raise CssError('an index must follow a member name')
    cur = target
    for _, name in path[:idx - 1]:
        nxt = cur.get(name)
        if not isinstance(nxt, dict):
            nxt = {'alter': True}
            cur[name] = nxt
        cur = nxt
    arrkey = path[idx - 1][1]
    updates = cur.setdefault(arrkey, [])
    rest = path[idx + 1:]
    if any(k == 'i' for k, _ in rest):
        raise CssError('nested index not supported in this evaluator')
    updates.append({'index': path[idx][1], 'value': build_value(rest, node, ctx)})


def build_value(rest, node, ctx):
    if not rest:
        return to_json(node, ctx)
    obj = {'alter': True}
    cur = obj
    for _, name in rest[:-1]:
        cur[name] = {'alter': True}
        cur = cur[name]
    cur[rest[-1][1]] = to_json(node, ctx)
    return obj


def selector_json(sels):
    parts = []
    layers = []
    for kind, v in sels:
        if kind == 'layer':
            layers.append({'op': '=', 'args': [{'sysId': 'dataLayer.id'}, v]})
        else:
            parts.append(to_json(v, 'expr'))
    if layers:
        parts.insert(0, layers[0] if len(layers) == 1 else {'op': 'or', 'args': layers})
    if not parts:
        return None
    node = parts[0]
    for p in parts[1:]:
        node = {'op': 'and', 'args': [node, p]}
    return node


def rule_json(rule):
    out = {}
    sel = selector_json(rule['selectors'])
    if sel is not None:
        out['selector'] = sel
    if rule['name']:
        out['name'] = rule['name']
    if rule['props']:
        sym = {}
        for path, node in rule['props']:
            apply_assign(sym, path, node, 'value')
        out['symbolizer'] = sym
    if rule['nested']:
        out['nestedRules'] = [rule_json(r) for r in rule['nested']]
    return out


def style_json(rules):
    return {'stylingRules': [rule_json(r) for r in rules]}


# ---------------------------------------------------------------------------
# Evaluator for expression JSON
# ---------------------------------------------------------------------------

def is_num(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def is_int(x):
    return isinstance(x, int) and not isinstance(x, bool)


def b3(x):
    """A logical operand: boolean or NULL; anything else is a type error, i.e. NULL."""
    return x if (x is None or isinstance(x, bool)) else None


def and3(a, b):
    a, b = b3(a), b3(b)
    if a is False or b is False:
        return False
    if a is None or b is None:
        return None
    return True


def or3(a, b):
    a, b = b3(a), b3(b)
    if a is True or b is True:
        return True
    if a is None or b is None:
        return None
    return False


def not3(a):
    a = b3(a)
    return None if a is None else (not a)


def equal(a, b):
    if a is None or b is None:
        return None
    if is_num(a) and is_num(b):
        return a == b
    if isinstance(a, str) and isinstance(b, str):
        return a == b
    if isinstance(a, bool) and isinstance(b, bool):
        return a == b
    if isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b):
            return False
        res = True
        for x, y in zip(a, b):
            e = equal(x, y)
            if e is False:
                return False
            if e is None:
                res = None
        return res
    return None


def compare(op, a, b):
    if a is None or b is None:
        return None
    if op in ('=', '<>'):
        e = equal(a, b)
        if e is None:
            return None
        return e if op == '=' else (not e)
    if (is_num(a) and is_num(b)) or (isinstance(a, str) and isinstance(b, str)):
        return {'<': a < b, '<=': a <= b, '>': a > b, '>=': a >= b}[op]
    return None


def in_op(x, lst):
    if not isinstance(lst, list):
        raise EvalError('the right operand of in must be an array')
    if not lst:
        return False
    if x is None:
        return None
    found = False
    unknown = False
    for e in lst:
        if e is None:
            unknown = True
            continue
        r = equal(x, e)
        if r is True:
            found = True
        elif r is None:
            unknown = True
    if found:
        return True
    return None if unknown else False


def between(x, lo, hi):
    if x is None or lo is None or hi is None:
        return None
    return and3(compare('>=', x, lo), compare('<=', x, hi))


def like(s, pat):
    if s is None or pat is None:
        return None
    if not (isinstance(s, str) and isinstance(pat, str)):
        return None
    rx = []
    i = 0
    while i < len(pat):
        c = pat[i]
        if c == '\\' and i + 1 < len(pat):
            rx.append(re.escape(pat[i + 1]))
            i += 2
            continue
        if c == '%':
            rx.append('.*')
        elif c == '_':
            rx.append('.')
        else:
            rx.append(re.escape(c))
        i += 1
    return re.fullmatch(''.join(rx), s, re.DOTALL) is not None


def arith(op, a, b):
    if a is None or b is None or not (is_num(a) and is_num(b)):
        return None
    if op == '+':
        return a + b
    if op == '-':
        return a - b
    if op == '*':
        return a * b
    if op == '/':
        return None if b == 0 else a / b
    if op == 'div':
        if b == 0:
            return None
        if is_int(a) and is_int(b):
            q = abs(a) // abs(b)
            return q if (a >= 0) == (b >= 0) else -q
        return math.trunc(a / b)
    if op == '%':
        if b == 0:
            return None
        if is_int(a) and is_int(b):
            r = abs(a) % abs(b)
            return r if a >= 0 else -r
        return math.fmod(a, b)
    if op == '^':
        return power(a, b)
    raise EvalError(f'unknown arithmetic operator {op}')


def power(a, b):
    if not (is_num(a) and is_num(b)):
        return None
    if a == 0 and b < 0:
        return None
    if a < 0 and not float(b).is_integer():
        return None
    try:
        return a ** b
    except (OverflowError, ZeroDivisionError):
        return None


def accenti(s):
    t = ''.join(FOLD.get(ord(ch), ch) for ch in s)
    d = unicodedata.normalize('NFD', t)
    kept = [c for c in d if not (unicodedata.category(c) == 'Mn' and ord(c) not in (0x3099, 0x309A))]
    return unicodedata.normalize('NFC', ''.join(kept))


def arr_contains(a, b):
    if not (isinstance(a, list) and isinstance(b, list)):
        return None
    return all(any(equal(x, y) is True for x in a) for y in b)


def arr_equals(a, b):
    if not (isinstance(a, list) and isinstance(b, list)):
        return None
    return equal(a, b)


def arr_overlaps(a, b):
    if not (isinstance(a, list) and isinstance(b, list)):
        return None
    return any(equal(x, y) is True for x in a for y in b)


# arity (min, max) of the standard functions; None max = unbounded
FUNCS = {
    'abs': (1, 1), 'acos': (1, 1), 'asin': (1, 1), 'atan': (1, 1), 'atan2': (2, 2),
    'ceil': (1, 1), 'cos': (1, 1), 'cosh': (1, 1), 'exp': (1, 1), 'floor': (1, 1),
    'log': (1, 1), 'log10': (1, 1), 'max': (1, None), 'min': (1, None), 'pow': (2, 2),
    'random': (0, 0), 'round': (1, 1), 'seededRandom': (2, 2), 'sin': (1, 1),
    'sinh': (1, 1), 'sqrt': (1, 1), 'tan': (1, 1), 'tanh': (1, 1),
    'casei': (1, 1), 'accenti': (1, 1), 'lowerCase': (1, 1), 'upperCase': (1, 1),
    'concatenate': (2, 2), 'substitute': (3, 3), 'format': (1, None),
    'contains': (2, 2), 'startsWith': (2, 2), 'endsWith': (2, 2),
    'a_containedBy': (2, 2), 'a_contains': (2, 2), 'a_equals': (2, 2), 'a_overlaps': (2, 2),
}


def call_function(name, v):
    """Value of a standard function; NULL for a wrong type (clause 15)."""
    if name == 'random':
        return random.random()
    if name == 'seededRandom':
        seed, n = v
        if not (is_int(seed) and is_int(n)):
            return None
        digest = hashlib.sha256(f'{seed}:{n}'.encode('utf-8')).digest()
        return int.from_bytes(digest[:8], 'big') / 2 ** 64
    if name in ('max', 'min'):
        if not all(is_num(x) for x in v):
            return None
        return max(v) if name == 'max' else min(v)
    if name == 'atan2':
        y, x = v
        if not (is_num(y) and is_num(x)):
            return None
        return math.atan2(y, x)
    if name == 'pow':
        return power(v[0], v[1])
    if name in ('contains', 'startsWith', 'endsWith'):
        a, b = v
        if not (isinstance(a, str) and isinstance(b, str)):
            return None
        if name == 'contains':
            return b in a
        return a.startswith(b) if name == 'startsWith' else a.endswith(b)
    if name == 'casei':
        return v[0].casefold() if isinstance(v[0], str) else None
    if name == 'accenti':
        return accenti(v[0]) if isinstance(v[0], str) else None
    if name in ('lowerCase', 'upperCase'):
        if not isinstance(v[0], str):
            return None
        return v[0].lower() if name == 'lowerCase' else v[0].upper()
    if name == 'concatenate':
        a, b = v
        return a + b if isinstance(a, str) and isinstance(b, str) else None
    if name == 'substitute':
        s, a, b = v
        if not all(isinstance(x, str) for x in (s, a, b)):
            return None
        return s.replace(a, b)
    if name == 'format':
        if not isinstance(v[0], str):
            return None
        try:
            return v[0] % tuple(v[1:])
        except (TypeError, ValueError):
            return None
    if name == 'a_containedBy':
        return arr_contains(v[1], v[0])
    if name == 'a_contains':
        return arr_contains(v[0], v[1])
    if name == 'a_equals':
        return arr_equals(v[0], v[1])
    if name == 'a_overlaps':
        return arr_overlaps(v[0], v[1])
    # remaining: one numeric argument
    x = v[0]
    if not is_num(x):
        return None
    if name == 'abs':
        return abs(x)
    if name == 'acos':
        return math.acos(x) if -1 <= x <= 1 else None
    if name == 'asin':
        return math.asin(x) if -1 <= x <= 1 else None
    if name == 'atan':
        return math.atan(x)
    if name == 'ceil':
        return math.ceil(x)
    if name == 'floor':
        return math.floor(x)
    if name == 'round':
        r = math.floor(abs(x) + 0.5)
        return int(r) if x >= 0 else -int(r)
    if name == 'cos':
        return math.cos(x)
    if name == 'cosh':
        return math.cosh(x)
    if name == 'exp':
        return math.exp(x)
    if name == 'log':
        return math.log(x) if x > 0 else None
    if name == 'log10':
        return math.log10(x) if x > 0 else None
    if name == 'sin':
        return math.sin(x)
    if name == 'sinh':
        return math.sinh(x)
    if name == 'sqrt':
        return math.sqrt(x) if x >= 0 else None
    if name == 'tan':
        return math.tan(x)
    if name == 'tanh':
        return math.tanh(x)
    raise EvalError(f'no implementation of {name}')


def sys_value(name, env):
    if name.startswith('vendor.') or name.startswith('capabilities.vendor.'):
        return env['system'].get(name)
    if name not in SYSIDS:
        raise EvalError(f'unknown System Identifier {name!r}')
    return env['system'].get(name)


def var_value(ref, env):
    m = re.fullmatch(r'#/\$variables/([^/]+)', ref)
    if not m:
        raise EvalError(f'bad variable reference {ref!r}')
    name = m.group(1)
    if name in env['variables']:
        return ev(env['variables'][name], env)
    if name in env['definitions']:
        return ev(env['definitions'][name], env)
    raise EvalError(f'undefined variable {name!r}')


OPERATORS = {'and', 'or', 'not', 'isNull', '=', '<>', '<', '<=', '>', '>=', 'like', 'in',
             'between', '+', '-', '*', '/', '%', '^', 'div', '?:'}


def apply_op(op, args, env):
    if op == '?:':
        if len(args) != 3:
            raise EvalError('?: needs three operands')
        return ev(args[1], env) if ev(args[0], env) is True else ev(args[2], env)
    if op in FUNCS:
        lo, hi = FUNCS[op]
        if len(args) < lo or (hi is not None and len(args) > hi):
            return None   # clause 15: arguments that do not match the parameters give NULL
        vals = [ev(a, env) for a in args]
        if op not in ('format', 'a_containedBy', 'a_contains', 'a_equals', 'a_overlaps', 'random'):
            if any(v is None for v in vals):
                return None
        return call_function(op, vals)
    if op not in OPERATORS:
        raise EvalError(f'unknown operator or function {op!r}')
    if op == 'not':
        if len(args) != 1:
            raise EvalError('not needs one operand')
        return not3(ev(args[0], env))
    if op == 'isNull':
        if len(args) != 1:
            raise EvalError('isNull needs one operand')
        return ev(args[0], env) is None
    if op == '-' and len(args) == 1:
        v = ev(args[0], env)
        return -v if is_num(v) else None
    if len(args) != 2:
        raise EvalError(f'{op} needs two operands')
    a = ev(args[0], env)
    if op == 'and':
        return and3(a, ev(args[1], env))
    if op == 'or':
        return or3(a, ev(args[1], env))
    if op == 'in':
        return in_op(a, ev(args[1], env))
    if op == 'like':
        return like(a, ev(args[1], env))
    if op == 'between':
        raise EvalError('between needs three operands')
    b = ev(args[1], env)
    if op in ('=', '<>', '<', '<=', '>', '>='):
        return compare(op, a, b)
    return arith(op, a, b)


def ev(node, env):
    if node is None or isinstance(node, (bool, int, float, str)):
        return node
    if isinstance(node, list):
        return [ev(x, env) for x in node]
    if not isinstance(node, dict):
        raise EvalError('bad node')
    if 'num' in node:
        return node['num']
    if 'property' in node:
        return env['props'].get(node['property'])
    if 'sysId' in node:
        return sys_value(node['sysId'], env)
    if '$ref' in node:
        return var_value(node['$ref'], env)
    if 'op' in node:
        if node['op'] == 'between' and len(node['args']) == 3:
            x, lo, hi = (ev(a, env) for a in node['args'])
            return between(x, lo, hi)
        return apply_op(node['op'], node.get('args', []), env)
    if 'tuple' in node:
        return [ev(x, env) for x in node['tuple']]
    if 'index' in node:
        lst = ev(node['index'], env)
        i = ev(node['at'], env)
        if not isinstance(lst, list) or not is_int(i) or i < 0 or i >= len(lst):
            return None
        return lst[i]
    raise EvalError('unknown node')


def run_expression(node, case):
    env = {
        'props': case.get('properties', {}),
        'system': case.get('system', {}),
        'variables': case.get('variables', {}),
        'definitions': case.get('definitions', {}),
    }
    return ev(node, env)


def ev_json_deep(v, env):
    if isinstance(v, list):
        return [ev_json_deep(x, env) for x in v]
    if isinstance(v, dict):
        if any(k in v for k in ('op', 'property', 'sysId', '$ref')):
            return ev(v, env)
        return {k: ev_json_deep(x, env) for k, x in v.items()}
    return v


# ---------------------------------------------------------------------------
# Style cases and the cascade for resolved cases
# ---------------------------------------------------------------------------

def pointer(doc, ptr):
    if ptr == '':
        return doc
    if not ptr.startswith('/'):
        raise EvalError(f'bad JSON pointer {ptr!r}')
    cur = doc
    for raw in ptr[1:].split('/'):
        key = raw.replace('~1', '/').replace('~0', '~')
        if isinstance(cur, list):
            if not key.isdigit() or int(key) >= len(cur):
                return None
            cur = cur[int(key)]
        elif isinstance(cur, dict):
            if key not in cur:
                return None
            cur = cur[key]
        else:
            return None
    return cur


def set_path(root, path, val):
    cur = root
    for j, (k, key) in enumerate(path):
        last = j == len(path) - 1
        if k == 'k':
            if not isinstance(cur, dict):
                raise EvalError(f'cannot resolve member {key!r} of a non-object')
            if last:
                cur[key] = val
                return
            if cur.get(key) is None:
                raise EvalError(f'cannot update {key!r}: it is not set')
            cur = cur[key]
        else:
            if not isinstance(cur, list):
                raise EvalError('cannot index a value that is not an array')
            if not (0 <= key < len(cur)):
                raise EvalError(f'index {key} is outside the array of {len(cur)} elements')
            if last:
                cur[key] = val
                return
            cur = cur[key]


def apply_rule_resolved(rule, env, state):
    sel = selector_json(rule['selectors'])
    if sel is not None and ev(sel, env) is not True:
        return
    for path, node in rule['props']:
        value = ev_json_deep(to_json(node, 'value'), env)
        set_path(state, path, value)
    for sub in rule['nested']:
        apply_rule_resolved(sub, env, state)


def run_style(case):
    rules, variables = Parser(case['style']).parse_style()
    root = style_json(rules)
    if variables:
        root['$variables'] = {k: to_json(v, 'expr') for k, v in variables.items()}
    if 'at' not in case:
        return root
    return pointer(root, case['at'])


def run_resolved(case):
    rules, variables = Parser(case['style']).parse_style()
    env = {
        'props': case.get('properties', {}),
        'system': {'dataLayer.id': case['layer']},
        'variables': {},
        'definitions': {k: to_json(v, 'expr') for k, v in variables.items()},
    }
    state = {}
    for rule in rules:
        apply_rule_resolved(rule, env, state)
    return pointer(state, case['at'])


def run_case(case):
    kind = case['kind']
    if kind == 'expression':
        node = case['cql2_json'] if 'cql2_json' in case else parse_cql2(case['cql2_text'])
        return run_expression(node, case)
    if kind == 'style':
        return run_style(case)
    if kind == 'resolved':
        return run_resolved(case)
    raise EvalError(f'unknown kind {kind!r}')


def check_text_against_json(cases):
    """Self-check: our parse of cql2_text should give the cql2_json of the same case."""
    mismatches = []
    for c in cases:
        if c.get('kind') == 'expression' and 'cql2_json' in c and 'cql2_text' in c:
            try:
                ours = to_json(parse_cql2(c['cql2_text']), 'expr')
            except (CssError, EvalError) as e:
                ours = f'ERROR {e}'
            if ours != c['cql2_json']:
                mismatches.append((c['id'], ours, c['cql2_json']))
    return mismatches


def main():
    cases = json.loads((ROOT / 'cases.json').read_text(encoding='utf-8'))
    results = {}
    for c in cases:
        try:
            results[c['id']] = run_case(c)
        except (EvalError, CssError) as e:
            results[c['id']] = {'error': str(e)}
    for cid, ours, theirs in check_text_against_json(cases):
        print('SELF-CHECK mismatch', cid, '\n   text ->', json.dumps(ours), '\n   json ->', json.dumps(theirs),
              file=sys.stderr)
    (ROOT / 'results.json').write_text(json.dumps(results, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(f'{len(results)} results written')


if __name__ == '__main__':
    main()
