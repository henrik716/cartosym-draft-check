"""Integer overflow in libCartoSym: the cases listed on cartographic-symbology #229 (2026-12-14), and related ones.

Usage: python harness/overflow_229.py   (CS_CANIF and CS_CANIF_LIBDIRS as for run.py)
Writes reports/overflow-229/report.md. The values are compared exactly; cs-canif doesn't print a value's type.
"""

from decimal import Decimal, InvalidOperation
import os
import re

import adapters

# (expression, expected result, expected type). Every expected `number` is one a double holds exactly.
LISTED = [
    ("9223372036854775806 + 1", "9223372036854775807", "integer"),
    ("9223372036854775807 + 1", "9223372036854775808", "number"),
    ("4611686018427387904 * 2", "9223372036854775808", "number"),
    ("-4611686018427387904 * 3", "-13835058055282163712", "number"),
    ("round(1e19)", "10000000000000000000", "number"),
]
# The sign alone, so that a difference above can't come from how the number is printed.
SIGN = [
    ("9223372036854775807 + 1 > 0", "true", "boolean"),
    ("4611686018427387904 * 2 > 0", "true", "boolean"),
    ("-4611686018427387904 * 3 < 0", "true", "boolean"),
    ("round(1e19) > 0", "true", "boolean"),
]
RELATED = [
    ("-9223372036854775807 - 2049", "-9223372036854777856", "number"),
    ("-(-9223372036854775807 - 1)", "9223372036854775808", "number"),
    ("ceil(1e19)", "10000000000000000000", "number"),
    ("floor(-1e19)", "-10000000000000000000", "number"),
    ("round(9223372036854775807)", "9223372036854775807", "integer"),
    ("round(9007199254740993)", "9007199254740993", "integer"),
]
# Literals and operations without integer overflow, to check that reading and printing are fine.
CONTROLS = [
    ("9223372036854775807", "9223372036854775807", "integer"),
    ("9223372036854775808", "9223372036854775808", "number"),
    ("1e19", "10000000000000000000", "number"),
    ("3000000000 * 3", "9000000000", "integer"),
    ("9223372036854775807.0 + 1", "9223372036854775808", "number"),
    ("4611686018427387904.0 * 2", "9223372036854775808", "number"),
]


def same(got: str, want: str) -> bool:
    if want == "true":
        return got.lower() in ("true", "1")
    try:
        return Decimal(got) == Decimal(want)
    except InvalidOperation:
        return False


def main() -> None:
    lines = [
        "# Integer overflow in libCartoSym (cartographic-symbology #229)", "",
        os.environ.get("LIBCARTOSYM_LABEL", "cs-canif from the pip package"), "",
        "Output of `cs-canif eval`, compared as exact values.", "",
    ]
    for title, cases in (("Listed on #229", LISTED), ("The sign alone", SIGN), ("Related", RELATED),
                         ("Controls", CONTROLS)):
        lines += [f"## {title}", "", "| Expression | Expected | Type | Output | Same value |", "|---|---|---|---|---|"]
        for expr, want, kind in cases:
            o = adapters.libcartosym_eval(expr)
            got = o.value if o.status == "ok" else f"{o.status}: {o.detail}"
            got = re.sub(r"\s+", " ", got or "").replace("|", "/")
            lines.append(f"| `{expr}` | {want} | {kind} | `{got}` | {'yes' if same(got, want) else 'NO'} |")
        lines.append("")
    out = adapters.ROOT / "reports" / "overflow-229" / "report.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
