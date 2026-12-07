"""Lexer for CartoSym-CSS, written from spec/1-core/schemas/CartoSymCSSLexer.g4 and clause 16."""

KEYWORDS = {"in": "IN", "not": "NOT", "is": "IS", "like": "LIKE", "between": "BETWEEN",
            "and": "AND", "or": "OR", "div": "IDIV"}
UNITS = {"px", "m", "ft", "pc", "pt", "em", "inch", "cm", "mm"}
PUNCT2 = {"<>": "NEQ", "<=": "LTEQ", ">=": "GTEQ"}
PUNCT1 = {"{": "LCBR", "}": "RCBR", ".": "DOT", ";": "SEMI", "[": "LSBR", "]": "RSBR",
          "(": "LPAR", ")": "RPAR", ",": "COMMA", "=": "EQ", "<": "LT", ">": "GT",
          "?": "QUESTION", ":": "COLON", "*": "MUL", "/": "DIV", "%": "MOD", "^": "POW",
          "-": "MINUS", "+": "PLUS", "@": "AT_SIGN"}
WS_CHARS = " \t\r\n"


class LexError(Exception):
    pass


class Tok:
    __slots__ = ("type", "text", "value", "pos")

    def __init__(self, type_, text, value=None, pos=0):
        self.type = type_
        self.text = text
        self.value = value
        self.pos = pos

    def __repr__(self):
        return f"Tok({self.type},{self.text!r})"


def _is_id_start(c):
    o = ord(c)
    return (c == "_" or "A" <= c <= "Z" or "a" <= c <= "z" or 0xC0 <= o <= 0xD6 or 0xD8 <= o <= 0xF6
            or 0xF8 <= o <= 0x2FF or 0x370 <= o <= 0x37D or 0x37F <= o <= 0x1FFE or 0x200C <= o <= 0x200D
            or 0x2070 <= o <= 0x218F or 0x2C00 <= o <= 0x2FEF or 0x3001 <= o <= 0xD7FF
            or 0xF900 <= o <= 0xFDCF or 0xFDF0 <= o <= 0xFFFD)


def _is_id_part(c):
    o = ord(c)
    return _is_id_start(c) or c.isdigit() and c.isascii() or 0x300 <= o <= 0x36F or 0x203F <= o <= 0x2040


def _scan_number(s, i):
    """Return end index of NUMERIC_LITERAL starting at i, or None."""
    n = len(s)
    j = i
    if j < n and s[j].isdigit():
        while j < n and s[j].isdigit():
            j += 1
        if j < n and s[j] == ".":
            j += 1
            while j < n and s[j].isdigit():
                j += 1
    elif j + 1 < n and s[j] == "." and s[j + 1].isdigit():
        j += 1
        while j < n and s[j].isdigit():
            j += 1
    else:
        return None
    if j < n and s[j] in "eE":
        k = j + 1
        if k < n and s[k] in "+-":
            k += 1
        if k < n and s[k].isdigit():
            while k < n and s[k].isdigit():
                k += 1
            j = k
    return j


def _num_value(text):
    if any(c in text for c in ".eE"):
        return float(text)
    return int(text)


def tokenize(s):
    toks = []
    i = 0
    n = len(s)
    while i < n:
        c = s[i]
        # Whitespace; NEGATIVE_NUMERIC_LITERAL is [ \t\r\n]+ '-' NUMERIC_LITERAL (longest match over WS)
        if c in WS_CHARS:
            j = i
            while j < n and s[j] in WS_CHARS:
                j += 1
            if j < n and s[j] == "-":
                e = _scan_number(s, j + 1)
                if e is not None:
                    text = s[j:e]
                    toks.append(Tok("NEG", text, -_num_value(text[1:]) if True else None, j))
                    i = e
                    continue
            i = j
            continue
        if s.startswith("/*", i):
            e = s.find("*/", i + 2)
            if e < 0:
                raise LexError("unterminated comment")
            i = e + 2
            continue
        if s.startswith("//", i):
            e = i
            while e < n and s[e] not in "\r\n":
                e += 1
            i = e
            continue
        if c == "'":
            # CHARACTER_LITERAL: parts separated by whitespace are joined
            parts = []
            j = i
            while True:
                j += 1
                buf = []
                while True:
                    if j >= n:
                        raise LexError("unterminated text literal")
                    if s[j] == "'" and j + 1 < n and s[j + 1] == "'":
                        buf.append("'")
                        j += 2
                        continue
                    if s[j] == "\\" and j + 1 < n and s[j + 1] == "'":
                        buf.append("'")
                        j += 2
                        continue
                    if s[j] == "'":
                        j += 1
                        break
                    buf.append(s[j])
                    j += 1
                parts.append("".join(buf))
                k = j
                while k < n and s[k] in WS_CHARS:
                    k += 1
                if k > j and k < n and s[k] == "'":
                    j = k
                    continue
                break
            toks.append(Tok("STR", s[i:j], "".join(parts), i))
            i = j
            continue
        if c == '"':
            e = s.find('"', i + 1)
            if e < 0:
                raise LexError("unterminated quoted identifier")
            toks.append(Tok("IDENT", s[i:e + 1], s[i + 1:e], i))
            i = e + 1
            continue
        if c == "#":
            j = i + 1
            while j < n and s[j] in "0123456789abcdefABCDEF":
                j += 1
            if j == i + 1:
                raise LexError("bad hex literal")
            toks.append(Tok("HEX", s[i:j], s[i:j], i))
            i = j
            continue
        e = _scan_number(s, i)
        if e is not None:
            text = s[i:e]
            toks.append(Tok("NUM", text, _num_value(text), i))
            i = e
            continue
        if _is_id_start(c):
            j = i + 1
            while j < n and _is_id_part(s[j]):
                j += 1
            text = s[i:j]
            low = text.lower()
            if low in KEYWORDS:
                toks.append(Tok(KEYWORDS[low], text, low, i))
            elif text in UNITS:
                toks.append(Tok("UNIT", text, text, i))
            else:
                toks.append(Tok("IDENT", text, text, i))
            i = j
            continue
        two = s[i:i + 2]
        if two in PUNCT2:
            toks.append(Tok(PUNCT2[two], two, two, i))
            i += 2
            continue
        if c in PUNCT1:
            toks.append(Tok(PUNCT1[c], c, c, i))
            i += 1
            continue
        raise LexError(f"unexpected character {c!r} at {i}")
    toks.append(Tok("EOF", "", None, n))
    return toks
