"""Lexer for CartoSym-CSS, written from spec/1-core/schemas/CartoSymCSSLexer.g4.

Tokens are (type, value, pos). Whitespace and comments are dropped, except that
NEGATIVE_NUMERIC_LITERAL (whitespace + '-' + number) is its own token, as in the grammar.
"""
import re


class CssSyntaxError(Exception):
    pass


KEYWORDS = {
    'in': 'IN', 'not': 'NOT', 'is': 'IS', 'like': 'LIKE', 'between': 'BETWEEN',
    'and': 'AND', 'or': 'OR', 'div': 'IDIV',
}
UNITS = {'px', 'm', 'ft', 'pc', 'pt', 'em', 'inch', 'cm', 'mm'}

PUNCT = [
    ('<>', 'NEQ'), ('<=', 'LTEQ'), ('>=', 'GTEQ'),
    ('{', 'LCBR'), ('}', 'RCBR'), ('.', 'DOT'), (';', 'SEMI'), ('[', 'LSBR'), (']', 'RSBR'),
    ('(', 'LPAR'), (')', 'RPAR'), (',', 'COMMA'), ('=', 'EQ'), ('<', 'LT'), ('>', 'GT'),
    ('?', 'QUESTION'), (':', 'COLON'), ('*', 'MUL'), ('/', 'DIV'), ('%', 'MOD'), ('^', 'POW'),
    ('-', 'MINUS'), ('+', 'PLUS'), ('@', 'AT_SIGN'),
]

NUM_RE = re.compile(r'(?:[0-9]+(?:\.(?:[0-9]+)?)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?')
NEG_RE = re.compile(r'[ \t\r\n]+-((?:[0-9]+(?:\.(?:[0-9]+)?)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?)')
WS_RE = re.compile(r'[ \t\r\n]+')
HEX_RE = re.compile(r'#[0-9a-fA-F]+')
CHARPART_RE = re.compile(r"'(?:''|\\'|[^'])*'")


def _id_start(c):
    o = ord(c)
    return (c == '_' or 'A' <= c <= 'Z' or 'a' <= c <= 'z' or 0xC0 <= o <= 0xD6 or 0xD8 <= o <= 0xF6
            or 0xF8 <= o <= 0x2FF or 0x370 <= o <= 0x37D or 0x37F <= o <= 0x1FFE or 0x200C <= o <= 0x200D
            or 0x2070 <= o <= 0x218F or 0x2C00 <= o <= 0x2FEF or 0x3001 <= o <= 0xD7FF
            or 0xF900 <= o <= 0xFDCF or 0xFDF0 <= o <= 0xFFFD)


def _id_part(c):
    o = ord(c)
    return _id_start(c) or '0' <= c <= '9' or 0x300 <= o <= 0x36F or 0x203F <= o <= 0x2040


def parse_number(text):
    if '.' in text or 'e' in text or 'E' in text:
        return float(text), True
    return int(text), False


def _char_value(part):
    inner = part[1:-1]
    out = []
    i = 0
    while i < len(inner):
        if inner[i] == "'" and i + 1 < len(inner) and inner[i + 1] == "'":
            out.append("'"); i += 2
        elif inner[i] == '\\' and i + 1 < len(inner) and inner[i + 1] == "'":
            out.append("'"); i += 2
        else:
            out.append(inner[i]); i += 1
    return ''.join(out)


def tokenize(src):
    toks = []
    i = 0
    n = len(src)
    while i < n:
        c = src[i]
        # comments
        if src.startswith('/*', i):
            j = src.find('*/', i + 2)
            if j < 0:
                raise CssSyntaxError('unterminated comment')
            i = j + 2
            continue
        if src.startswith('//', i):
            j = src.find('\n', i)
            i = n if j < 0 else j
            continue
        if c in ' \t\r\n':
            m = NEG_RE.match(src, i)
            w = WS_RE.match(src, i)
            if m and m.end() > w.end():
                val, real = parse_number(m.group(1))
                toks.append(('NEGNUM', (-val, real), i))
                i = m.end()
            else:
                i = w.end()
            continue
        if c == "'":
            m = CHARPART_RE.match(src, i)
            if not m:
                raise CssSyntaxError('unterminated text literal at %d' % i)
            parts = [_char_value(m.group(0))]
            j = m.end()
            while True:
                w = WS_RE.match(src, j)
                if w and w.end() < n and src[w.end()] == "'":
                    m2 = CHARPART_RE.match(src, w.end())
                    if not m2:
                        break
                    parts.append(_char_value(m2.group(0)))
                    j = m2.end()
                else:
                    break
            toks.append(('STRING', ''.join(parts), i))
            i = j
            continue
        if c == '"':
            j = src.find('"', i + 1)
            if j < 0:
                raise CssSyntaxError('unterminated quoted identifier')
            toks.append(('IDENT', src[i + 1:j], i, 'quoted'))
            i = j + 1
            continue
        if c == '#':
            m = HEX_RE.match(src, i)
            if not m:
                raise CssSyntaxError('bad hex literal at %d' % i)
            toks.append(('HEX', m.group(0)[1:], i))
            i = m.end()
            continue
        m = NUM_RE.match(src, i)
        if m and (c.isdigit() or c == '.' and m.end() > i + 1):
            val, real = parse_number(m.group(0))
            toks.append(('NUM', (val, real), i))
            i = m.end()
            continue
        if _id_start(c):
            j = i + 1
            while j < n and _id_part(src[j]):
                j += 1
            word = src[i:j]
            if word.lower() in KEYWORDS:
                toks.append((KEYWORDS[word.lower()], word, i))
            elif word in UNITS:
                toks.append(('UNIT', word, i))
            else:
                toks.append(('IDENT', word, i, 'plain'))
            i = j
            continue
        for p, t in PUNCT:
            if src.startswith(p, i):
                toks.append((t, p, i))
                i += len(p)
                break
        else:
            raise CssSyntaxError('unexpected character %r at %d' % (c, i))
    toks.append(('EOF', None, n))
    return toks
