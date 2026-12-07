"""Runs every case of cases.json and writes results.json.

Usage: uv run --no-project python evaluator/run.py <folder>
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from lexer import SyntaxErr  # noqa: E402
from parser import parse_expression, parse_stylesheet  # noqa: E402
from convert import conv, stylesheet_json, ConvertErr  # noqa: E402
from evaluate import evaluate, Context, EvalError  # noqa: E402
from resolve import resolve, ResolveError  # noqa: E402

MISSING = object()


def pointer(doc, ptr):
    if ptr in (None, ""):
        return doc
    cur = doc
    for part in ptr.split("/")[1:]:
        part = part.replace("~1", "/").replace("~0", "~")
        if isinstance(cur, dict):
            if part not in cur:
                return MISSING
            cur = cur[part]
        elif isinstance(cur, list):
            if not part.isdigit() or int(part) >= len(cur):
                return MISSING
            cur = cur[int(part)]
        else:
            return MISSING
    return cur


def run_expression(case):
    ctx = Context(case.get("properties"), case.get("system"), case.get("definitions"), case.get("variables"))
    if "cql2_json" in case:
        expr = case["cql2_json"]
    else:
        expr = conv(parse_expression(case["cql2_text"]))
    return evaluate(expr, ctx)


def run_style(case):
    doc = stylesheet_json(parse_stylesheet(case["style"]))
    v = pointer(doc, case.get("at"))
    if v is MISSING:
        return {"error": f"nothing at {case.get('at')}"}
    return v


def run_resolved(case):
    doc = stylesheet_json(parse_stylesheet(case["style"]))
    sym = resolve(doc, case["layer"], case.get("properties", {}))
    v = pointer(sym, case.get("at"))
    if v is MISSING:
        return None
    return v


def main(folder):
    cases = json.load(open(os.path.join(folder, "cases.json"), encoding="utf-8"))
    results = {}
    for c in cases:
        try:
            if c["kind"] == "expression":
                r = run_expression(c)
            elif c["kind"] == "style":
                r = run_style(c)
            else:
                r = run_resolved(c)
        except SyntaxErr as e:
            r = {"error": f"not valid CartoSym-CSS: {e}"}
        except (ConvertErr, EvalError, ResolveError) as e:
            r = {"error": str(e)}
        results[c["id"]] = r
    with open(os.path.join(folder, "results.json"), "w", encoding="utf-8") as f:
        json.dump(results, f, indent=1, ensure_ascii=False)
    return cases, results


if __name__ == "__main__":
    folder = sys.argv[1] if len(sys.argv) > 1 else os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    cases, results = main(folder)
    for c in cases:
        print(c["id"], "=>", json.dumps(results[c["id"]], ensure_ascii=False))
