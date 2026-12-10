"""Evaluate CQL2-JSON expressions following the draft requirements.

Covers the Part 1 operators and functions: logical, relational, arithmetic,
text relation, conditional, array relation, text manipulation and math.
Where the draft proposes a behavior the spec does not settle, the behavior is
taken from :class:`~cartosym_draft.options.Options`.
"""

from __future__ import annotations

import datetime
import hashlib
import math
import random
import re
import unicodedata
from dataclasses import dataclass, field
from typing import Any

from .options import Options


@dataclass
class Context:
    """What an expression can refer to while a feature is being portrayed."""

    properties: dict[str, Any] = field(default_factory=dict)
    system: dict[str, Any] = field(default_factory=dict)  # e.g. {"viz.sd": 50000, "dataLayer.id": "Roads"}
    options: Options = field(default_factory=Options)
    # /req/variables/definition: values the application sets at run time,
    # overriding the style's own definitions (e.g., from a slider).
    variables: dict[str, Any] = field(default_factory=dict)
    # The style's `$variables` (set by cascade.resolve).
    definitions: dict[str, Any] = field(default_factory=dict)
    # /rec/parameter-values/report-null: where to report Symbolizer properties whose expression is NULL.
    null_reports: list | None = None


_VARIABLE_REF = "#/$variables/"


class EvaluationError(Exception):
    pass


def evaluate(expr: Any, ctx: Context) -> Any:
    """Evaluate a CQL2-JSON expression (or a literal) in *ctx*."""
    if isinstance(expr, list):
        return [evaluate(e, ctx) for e in expr]
    if not isinstance(expr, dict):
        return expr
    if "property" in expr:
        return ctx.properties.get(expr["property"])
    if "sysId" in expr:
        return ctx.system.get(expr["sysId"])
    if "variable" in expr or "$ref" in expr:  # /req/variables/expression, /req/json/variables
        if "variable" in expr:
            # By name, as in spec #273 (option 2, agreed Dec 5); `$ref` is the form on main until then.
            name = expr["variable"]
            if not isinstance(name, str):
                raise EvaluationError(f"variable name {name!r} is not a string")
        else:
            ref = expr["$ref"]
            if not isinstance(ref, str) or not ref.startswith(_VARIABLE_REF):
                raise EvaluationError(f"unsupported $ref {ref!r}")
            name = ref[len(_VARIABLE_REF):]
        if name in ctx.variables:
            return ctx.variables[name]
        if name in ctx.definitions:
            # Evaluated without this definition, so a variable cannot refer to itself.
            rest = {k: v for k, v in ctx.definitions.items() if k != name}
            return evaluate(ctx.definitions[name], Context(ctx.properties, ctx.system, ctx.options, ctx.variables, rest))
        raise EvaluationError(f"undefined variable {name!r}")
    if "op" in expr:
        return _operation(expr["op"], expr.get("args", []), ctx)
    if set(expr) == {"date"} and isinstance(expr["date"], str):
        # A CQL2 date literal. Dates are Part 3 (temporal), but the Part 1 examples compare them
        # (viz.date, validDate), so they are read here as Python dates and compared as such.
        return datetime.date.fromisoformat(expr["date"])
    return expr  # an object literal, e.g. a color or unit value


def _num(v: Any) -> float | int:
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        raise EvaluationError(f"expected a number, got {v!r}")
    return v


def _like(text: str, pattern: str) -> bool:
    """CQL2 LIKE: % matches any sequence, _ one character, \\ escapes."""
    regex, i = "", 0
    while i < len(pattern):
        ch = pattern[i]
        if ch == "\\" and i + 1 < len(pattern):
            regex += re.escape(pattern[i + 1])
            i += 2
            continue
        regex += ".*" if ch == "%" else "." if ch == "_" else re.escape(ch)
        i += 1
    return re.fullmatch(regex, text, re.DOTALL) is not None


# Letters that NFKD and removing Mn leave as they are, folded one to one: the 127 entries of eC's
# diacriticFolding.txt (from Unicode TR #30) that its accenti can reach, with seven Cyrillic entries
# corrected (U+04B3, U+04B6, U+04B7, U+04B8, U+04BF, U+04CB, U+04CC; see issue #152 of the spec).
_DIACRITIC_FOLDING = str.maketrans(
    "ØøĐđĦħŁłŦŧƀƁƂƃƇƈƊƋƌƑƒƓƗƘƙƚƝƞƟƤƥƫƬƭƮƲƳƴƵƶƺǤǥȠȡȤȥȴȵȶɓɕɖɗɚɠɦɨɫɬɭɱɲɳɼɽʂʆʈʋʐʑʓʝʠѼѽҊҋҎ"
    "ҏҐґҒғҔҕҖҗҘҙҚқҜҝҞҟҢңҦҧҪҫҬҭҰұҲҳҶҷҸҹҾҿӃӄӅӆӇӈӉӊӋӌӍӎ",
    "OoDdHhLlTtbBBbCcDDdFfGIKklNnOPptTtTVYyZzʒGgNdZzlntbcddəghilllmnnrrsʃtvzzʒjqѠѡЙйР"
    "рГгГгГгЖжЗзКкКкКкНнПпСсТтҮүХхЧчЧчҼҽКкЛлНнНнЧчМм",
)


def _accenti(s: str) -> str:
    """Accent stripping and diacritic folding, as libCartoSym, keeping the dakuten and handakuten (CQL2 Rec. 2)."""
    kept = (c for c in unicodedata.normalize("NFKD", s) if unicodedata.category(c) != "Mn" or c in "\u3099\u309a")
    return "".join(kept).translate(_DIACRITIC_FOLDING)


def _power(a, b):
    """/req/arithmetic/pow, /req/math/pow: NULL for 0 to a negative power, or a negative number to a power that
    is not an integer (#216)."""
    if (a == 0 and b < 0) or (a < 0 and not float(b).is_integer()):
        return None
    return a ** b


def _divide(a, b, opts: Options):
    a, b = _num(a), _num(b)
    if b == 0:  # /req/arithmetic/div: NULL (#155)
        return None
    if opts.division == "integer-if-both-integers" and isinstance(a, int) and isinstance(b, int):
        return int(a / b)  # truncates toward zero, as C does
    return a / b


# Number of arguments of each standard function and fixed-arity operator.
_ARITY = {
    "not": 1, "isnull": 1, "between": 3, "like": 2, "in": 2,
    "contains": 2, "startswith": 2, "endswith": 2,
    "notlike": 2,
    "a_contains": 2, "a_containedby": 2, "a_equals": 2, "a_overlaps": 2,
    "casei": 1, "caseinsensitize": 1, "accenti": 1, "accentinsensitize": 1,
    "lowercase": 1, "lower": 1, "uppercase": 1, "upper": 1, "substitute": 3, "replace": 3,
    "abs": 1, "acos": 1, "asin": 1, "atan": 1, "ceil": 1, "cos": 1, "cosh": 1, "exp": 1, "floor": 1,
    "log": 1, "log10": 1, "sin": 1, "sinh": 1, "sqrt": 1, "tan": 1, "tanh": 1, "round": 1,
    "atan2": 2, "pow": 2, "^": 2, "random": 0, "seededrandom": 2, "*": 2, "/": 2, "div": 2, "//": 2, "%": 2, "mod": 2,
    "+": 2, "=": 2, "eq": 2, "<>": 2, "!=": 2, "ne": 2, "<": 2, ">": 2, "<=": 2, ">=": 2,
    "?:": 3, "if": 3,
}

# The standard functions (clause 15, and the text relation functions since #133 at 6da77bf).
# /req/functions/call-expressions: a call whose arguments do not match the
# function's parameters, in number or type, evaluates to NULL. An operator
# with the wrong number of operands is still invalid. Integer arguments convert
# to real numbers, as Python numbers do (#133 at 69e2c96). Text converts to an
# enumeration value, but no standard function here takes an enumeration. The
# draft renderer does not use /per/functions/type-casts.
_FUNCTIONS = {
    "abs", "acos", "asin", "atan", "atan2", "ceil", "cos", "cosh", "exp", "floor", "log", "log10", "max", "min",
    "pow", "random", "round", "seededrandom", "sin", "sinh", "sqrt", "tan", "tanh",
    "casei", "caseinsensitize", "accenti", "accentinsensitize", "lowercase", "lower", "uppercase", "upper",
    "concatenate", "concat", "substitute", "replace", "format", "contains", "startswith", "endswith",
}

# The functions whose parameters are all `string` (clause 15); with text_values "as-text" (#267) their
# arguments are converted by to_text. `lower`, `upper`, `concat` and `replace` are the #255 names.
_TEXT_PARAMETERS = {
    "casei", "caseinsensitize", "accenti", "accentinsensitize", "lowercase", "lower", "uppercase", "upper",
    "concatenate", "concat", "substitute", "replace", "contains", "startswith", "endswith",
}


def _text(v: Any) -> str:
    if not isinstance(v, str):
        raise EvaluationError(f"expected text, got {v!r}")
    return v


def _is_geometry(v: Any) -> bool:
    return hasattr(v, "__geo_interface__") or (
        isinstance(v, dict) and isinstance(v.get("type"), str) and ("coordinates" in v or "geometries" in v))


def to_text(v: Any, nested: bool = False) -> str:
    """A value as text, as proposed for #267 (table-values-as-text, /req/core/text-conversion).

    Not for a NULL value as a whole: the caller decides that (`<null>` for a Text's `text`, NULL for a
    function). Inside an array or an instance, NULL is `<null>`.
    """
    if v is None:
        return "<null>"
    if isinstance(v, str):
        return v
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, int):
        return str(v)
    if isinstance(v, float):
        if math.isfinite(v) and v.is_integer() and -2 ** 63 <= v < 2 ** 63:  # in the range of an `integer`
            return str(int(v))
        return repr(v)  # the shortest form that reads back as the same double
    if _is_geometry(v):
        return "<geometry>"
    if isinstance(v, (list, tuple)):
        inner = ", ".join(to_text(x, True) for x in v)
        return f"[ {inner} ]" if nested else inner
    if isinstance(v, dict):
        inner = ", ".join(f"{k}: {to_text(v[k], True)}" for k in sorted(v))
        return f"{{ {inner} }}" if nested else inner
    return str(v)


# A printf conversion specifier: flags, width, precision, length, conversion.
_PRINTF = re.compile(r"%[-+ #0]*(?:\*|\d+)?(?:\.(?:\*|\d+))?(?:hh|h|ll|l|L|q|j|z|t)?([diouxXeEfFgGaAcspn%])")


def _format(fmt: str, args: list, as_text: bool) -> str:
    """`format`; with as_text (#267), a `%s` argument that is not a string is converted by to_text."""
    if as_text:
        args = list(args)
        i = 0
        for m in _PRINTF.finditer(fmt):
            if m.group(1) == "%":
                continue
            if m.group(1) == "s" and i < len(args) and not isinstance(args[i], str):
                args[i] = to_text(args[i])
            i += 1
    return fmt % tuple(args)


def _operation(op: str, args: list, ctx: Context) -> Any:
    op_l = op.lower()
    expected = _ARITY.get(op_l)
    if expected is not None and len(args) != expected:
        if op_l in _FUNCTIONS:
            return None
        raise EvaluationError(f"{op} takes {expected} argument(s), got {len(args)}")
    if op_l == "random":  # /req/math/random
        return random.random()

    # Conditional: only the selected branch is evaluated (/req/conditional/*).
    if op_l in ("?:", "if"):
        cond = evaluate(args[0], ctx)
        return evaluate(args[1] if cond is True else args[2], ctx)

    # Three-valued logic, as CQL2 (/req/core/logical, /req/core/operations).
    if op_l == "and":
        values = [evaluate(a, ctx) for a in args]
        if any(x is False for x in values):
            return False
        return None if any(x is None for x in values) else all(x is True for x in values)
    if op_l == "or":
        values = [evaluate(a, ctx) for a in args]
        if any(x is True for x in values):
            return True
        return None if any(x is None for x in values) else False

    v = [evaluate(a, ctx) for a in args]

    if op_l == "isnull":
        return v[0] is None

    # /req/core/relational (#155): an empty list gives false, even for NULL; a NULL element makes a value not
    # found among the others NULL, as in SQL.
    if op_l == "in":
        items = v[1]
        if items is None:
            return None
        if not items:
            return False
        if v[0] is None:
            return None
        if any(x is not None and x == v[0] for x in items):
            return True
        return None if any(x is None for x in items) else False

    # A null operand gives null, as CQL2 (/req/core/operations).
    if any(x is None for x in v):
        return None

    if op_l in _FUNCTIONS:
        as_text = ctx.options.text_values == "as-text"
        if as_text and op_l in _TEXT_PARAMETERS:
            v = [to_text(x) for x in v]  # #267: string parameters take any value, as text
        try:
            if op_l == "format":
                return _format(_text(v[0]), v[1:], as_text)
            return _call_function(op_l, v)
        except (EvaluationError, TypeError):  # arguments of the wrong type
            return None

    if op_l == "not":
        return not v[0]

    # Relational (/req/core/relational)
    if op_l in ("=", "eq"):
        return v[0] == v[1]
    if op_l in ("<>", "!=", "ne"):
        return v[0] != v[1]
    if op_l in ("<", ">", "<=", ">="):
        return {"<": v[0] < v[1], ">": v[0] > v[1], "<=": v[0] <= v[1], ">=": v[0] >= v[1]}[op_l]
    if op_l == "between":
        return v[1] <= v[0] <= v[2]

    # Arithmetic (/req/arithmetic/*); a division by zero gives NULL (#155, #216).
    if op_l == "+":
        return _num(v[0]) + _num(v[1])
    if op_l == "-":
        return -_num(v[0]) if len(v) == 1 else _num(v[0]) - _num(v[1])
    if op_l == "*":
        return _num(v[0]) * _num(v[1])
    if op_l == "/":
        return _divide(v[0], v[1], ctx.options)
    if op_l in ("div", "//"):
        if _num(v[1]) == 0:
            return None
        return int(_num(v[0]) / _num(v[1]))  # truncation toward zero
    if op_l in ("%", "mod"):
        if _num(v[1]) == 0:
            return None
        return math.fmod(_num(v[0]), _num(v[1])) if isinstance(v[0], float) or isinstance(v[1], float) \
            else int(math.fmod(v[0], v[1]))  # sign of the first operand
    if op_l == "^":
        return _power(_num(v[0]), _num(v[1]))

    # Text relation (/req/text-relation/*)
    if op_l == "like":
        return _like(str(v[0]), str(v[1]))
    if op_l == "notlike":
        return not _like(str(v[0]), str(v[1]))

    # Array relations (/req/array-relations/*)
    if op_l == "a_contains":
        return all(x in v[0] for x in v[1])
    if op_l == "a_containedby":
        return all(x in v[1] for x in v[0])
    if op_l == "a_equals":
        return list(v[0]) == list(v[1])
    if op_l == "a_overlaps":
        return any(x in v[1] for x in v[0])

    raise EvaluationError(f"unsupported operator or function {op!r}")


def _seeded_random(seed: Any, n: Any) -> float:
    """/req/math/seeded-random: the *n*-th value of the sequence for *seed*, in [0, 1). Counter-based, as the
    NOTE suggests: a hash of the two integers, so it keeps no state and gives the same value in every evaluation."""
    if any(isinstance(x, bool) or not isinstance(x, int) for x in (seed, n)):
        raise EvaluationError(f"seededRandom takes two integers, got {seed!r}, {n!r}")
    digest = hashlib.blake2b(f"{seed}:{n}".encode(), digest_size=8).digest()
    return (int.from_bytes(digest, "big") >> 11) / 2 ** 53


def _call_function(op_l: str, v: list) -> Any:
    """A standard function, with arguments already evaluated and not null."""
    if op_l == "seededrandom":
        return _seeded_random(v[0], v[1])
    # Text relation functions (/req/text-relation/contains, starts-with, ends-with).
    # Their negations are written with `not`, as the NOTE in rc-text-relation says.
    if op_l in ("contains", "startswith", "endswith"):
        a, b = _text(v[0]), _text(v[1])
        return {"contains": b in a, "startswith": a.startswith(b), "endswith": a.endswith(b)}[op_l]

    # Text manipulation (/req/text-manipulation/*)
    if op_l in ("casei", "caseinsensitize"):
        return _text(v[0]).casefold()
    if op_l in ("accenti", "accentinsensitize"):
        return _accenti(_text(v[0]))
    if op_l in ("lowercase", "lower"):
        return _text(v[0]).lower()
    if op_l in ("uppercase", "upper"):
        return _text(v[0]).upper()
    if op_l in ("concatenate", "concat"):
        return "".join(str(x) for x in v)  # with text_values "as-text", already converted by to_text
    if op_l in ("substitute", "replace"):
        return _text(v[0]).replace(_text(v[1]), _text(v[2]))

    # Math (/req/math/*)
    unary = {
        "abs": abs, "acos": math.acos, "asin": math.asin, "atan": math.atan, "ceil": math.ceil,
        "cos": math.cos, "cosh": math.cosh, "exp": math.exp, "floor": math.floor, "log": math.log,
        "log10": math.log10, "sin": math.sin, "sinh": math.sinh, "sqrt": math.sqrt, "tan": math.tan,
        "tanh": math.tanh,
        # Halfway cases away from zero, as C round() (#162).
        "round": lambda x: int(math.copysign(math.floor(abs(x) + 0.5), x)),
    }
    if op_l in unary:
        try:
            return unary[op_l](_num(v[0]))
        except ValueError:  # outside the domain: sqrt, log and log10, acos and asin (#216)
            return None
    if op_l == "atan2":
        return math.atan2(_num(v[0]), _num(v[1]))
    if op_l == "pow":
        return _power(_num(v[0]), _num(v[1]))
    if op_l in ("max", "min"):
        # /req/math/max, /req/math/min: one or more arguments (#192); none is a wrong call, so NULL.
        if not v:
            raise EvaluationError(f"{op_l} needs at least one argument")
        return max(v) if op_l == "max" else min(v)

    raise EvaluationError(f"unsupported function {op_l!r}")


def matches_selector(selector: Any, ctx: Context) -> bool:
    """A rule applies if it has no selector or its selector evaluates to true.

    With selector_values "falsy" (#267): to any value other than NULL, false, 0, '' and an empty array.
    """
    if selector is None:
        return True
    try:
        value = evaluate(selector, ctx)
    except EvaluationError:
        return False
    if ctx.options.selector_values != "falsy":
        return value is True
    if value is None or isinstance(value, bool):
        return value is True
    if isinstance(value, (int, float)):
        return value != 0
    if isinstance(value, (str, list, tuple)):
        return len(value) > 0
    return True


__all__ = ["Context", "EvaluationError", "evaluate", "matches_selector", "to_text"]
