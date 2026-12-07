"""Tokenizer for CartoSym-CSS / CQL2-Text, written from CartoSymCSSLexer.g4 and clause 16."""

KEYWORDS = {"in", "not", "is", "like", "between", "and", "or", "div"}
UNITS = {"px", "m", "ft", "pc", "pt", "em", "inch", "cm", "mm"}
PUNCT2 = ["<>", "<=", ">="]
PUNCT1 = "{}.;[](),=<>?:*/%^-+"
WS_CHARS = set("\t\n\x0b\x0c\r \x85\xa0        "
               "        　")


class SyntaxErr(Exception):
    pass


class Tok:
    def __init__(self, kind, value, start, end, ws_before, text=None):
        self.kind = kind          # NUM, NEG, STR, ID, QID, HEX, AT, KW, P (punct), EOF
        self.value = value
        self.start = start
        self.end = end
        self.ws_before = ws_before
        self.text = text

    def __repr__(self):
        return f"Tok({self.kind},{self.value!r})"


def _id_start(c):
    o = ord(c)
    return (c == "_" or "A" <= c <= "Z" or "a" <= c <= "z" or 0xC0 <= o <= 0xD6 or 0xD8 <= o <= 0xF6
            or 0xF8 <= o <= 0x2FF or 0x370 <= o <= 0x37D or 0x37F <= o <= 0x1FFE or 0x200C <= o <= 0x200D
            or 0x2070 <= o <= 0x218F or 0x2C00 <= o <= 0x2FEF or 0x3001 <= o <= 0xD7FF
            or 0xF900 <= o <= 0xFDCF or 0xFDF0 <= o <= 0xFFFD)


def _id_part(c):
    o = ord(c)
    return _id_start(c) or c.isdigit() and c in "0123456789" or 0x300 <= o <= 0x36F or 0x203F <= o <= 0x2040


def _scan_number(s, i):
    """NUMERIC_LITERAL: ([0-9]+ ('.' [0-9]*)? | '.' [0-9]+) ([eE] [+-]? [0-9]+)?"""
    n = len(s)
    j = i
    if j < n and s[j].isdigit():
        while j < n and s[j] in "0123456789":
            j += 1
        if j < n and s[j] == ".":
            j += 1
            while j < n and s[j] in "0123456789":
                j += 1
    elif j < n and s[j] == "." and j + 1 < n and s[j + 1] in "0123456789":
        j += 1
        while j < n and s[j] in "0123456789":
            j += 1
    else:
        return None
    if j < n and s[j] in "eE":
        k = j + 1
        if k < n and s[k] in "+-":
            k += 1
        if k < n and s[k] in "0123456789":
            while k < n and s[k] in "0123456789":
                k += 1
            j = k
    return j


def _num_value(txt):
    if any(c in txt for c in ".eE"):
        return float(txt), False
    return int(txt), True


def tokenize(s):
    toks = []
    i = 0
    n = len(s)
    ws = True  # start of input counts as "after whitespace" only for NEG purposes? No: see below
    ws = False
    while i < n:
        c = s[i]
        if c in WS_CHARS:
            # NEGATIVE_NUMERIC_LITERAL : [ \t\r\n]+ '-' NUMERIC_LITERAL  (whitespace is part of the token)
            j = i
            while j < n and s[j] in WS_CHARS:
                j += 1
            if j < n and s[j] == "-" and all(ch in " \t\r\n" for ch in s[i:j]):
                e = _scan_number(s, j + 1)
                if e is not None:
                    v, isint = _num_value(s[j + 1:e])
                    toks.append(Tok("NEG", (-v, isint), j, e, True, s[j:e]))
                    i = e
                    ws = False
                    continue
            i = j
            ws = True
            continue
        if s.startswith("/*", i):
            j = s.find("*/", i + 2)
            if j < 0:
                raise SyntaxErr("unterminated comment")
            i = j + 2
            ws = True
            continue
        if s.startswith("//", i):
            j = i
            while j < n and s[j] not in "\r\n":
                j += 1
            i = j
            ws = True
            continue
        start = i
        e = _scan_number(s, i)
        if e is not None:
            v, isint = _num_value(s[i:e])
            toks.append(Tok("NUM", (v, isint), i, e, ws, s[i:e]))
            i = e
            ws = False
            continue
        if c == "'":
            # CHARACTER_LITERAL : PART (WS+ PART)* ; escapes '' and \'
            parts = []
            j = i
            while True:
                j += 1
                buf = []
                while True:
                    if j >= n:
                        raise SyntaxErr("unterminated text literal")
                    ch = s[j]
                    if ch == "'" and j + 1 < n and s[j + 1] == "'":
                        buf.append("'")
                        j += 2
                        continue
                    if ch == "\\" and j + 1 < n and s[j + 1] == "'":
                        buf.append("'")
                        j += 2
                        continue
                    if ch == "'":
                        j += 1
                        break
                    buf.append(ch)
                    j += 1
                parts.append("".join(buf))
                k = j
                while k < n and s[k] in WS_CHARS:
                    k += 1
                if k > j and k < n and s[k] == "'":
                    j = k
                    continue
                break
            toks.append(Tok("STR", "".join(parts), start, j, ws))
            i = j
            ws = False
            continue
        if c == '"':
            j = s.find('"', i + 1)
            if j < 0:
                raise SyntaxErr("unterminated quoted identifier")
            toks.append(Tok("QID", s[i + 1:j], start, j + 1, ws))
            i = j + 1
            ws = False
            continue
        if c == "#":
            j = i + 1
            while j < n and s[j] in "0123456789abcdefABCDEF":
                j += 1
            if j == i + 1:
                raise SyntaxErr("bad hex literal")
            toks.append(Tok("HEX", s[i + 1:j], start, j, ws))
            i = j
            ws = False
            continue
        if c == "@":
            toks.append(Tok("AT", "@", i, i + 1, ws))
            i += 1
            ws = False
            continue
        if _id_start(c):
            j = i + 1
            while j < n and _id_part(s[j]):
                j += 1
            word = s[i:j]
            if word.lower() in KEYWORDS:
                toks.append(Tok("KW", word.lower(), start, j, ws, word))
            else:
                toks.append(Tok("ID", word, start, j, ws))
            i = j
            ws = False
            continue
        two = s[i:i + 2]
        if two in PUNCT2:
            toks.append(Tok("P", two, i, i + 2, ws))
            i += 2
            ws = False
            continue
        if c in PUNCT1:
            toks.append(Tok("P", c, i, i + 1, ws))
            i += 1
            ws = False
            continue
        raise SyntaxErr(f"unexpected character {c!r} at {i}")
    toks.append(Tok("EOF", None, n, n, ws))
    return toks
